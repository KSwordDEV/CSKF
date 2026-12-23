# 拆解注释 05：钩子、凭据、HTTP 与边界

本篇围绕 git 标签 `v2.98.0`（annotated tag 对象 `b60b2389f55791d8feaca2ecfc362d3a745eb110`，解引用提交 `dec13ab65fd1479d0d70a320aeac692fd289dcf2`，提交日期 2026-12-21）的 `hook.c`、`run-command.c`、`credential.c`、`http.c`、`http-backend.c`、`promisor-remote.c`、`bundle.c`、`shallow.c`，围绕钩子发现与并行执行、子进程命令准备、凭据读写与 helper、HTTP 脱敏/重定向/限流重试与下载、后端服务选择与请求读取、promisor 远端接受策略、bundle 解包与 shallow 写回，节选 24 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/git-v2.98.0/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；归档文件无 CR、行尾为 LF。全部内容为静态阅读，未安装、未编译、未启动或执行 git、git-upload-pack、git-receive-pack 或任何测试，结论未执行、未实测。

## 一、钩子发现、执行与子进程命令准备

### 1. hook_exists 对禁用与配置开关的跳过

原文件 `hook.c` L559-576：
```c
int hook_exists(struct repository *r, const char *name)
{
	struct string_list *hooks = list_hooks(r, name, NULL);
	int exists = 0;

	for (size_t i = 0; i < hooks->nr; i++) {
		struct hook *h = hooks->items[i].util;
		if (!h->event_disabled &&
		    (h->kind == HOOK_TRADITIONAL ||
		     !h->u.configured.disabled)) {
			exists = 1;
			break;
		}
	}
	string_list_clear_func(hooks, hook_free);
	free(hooks);
	return exists;
}
```

`hook_exists` 把钩子名映射到配置键与路径，先跳过事件级禁用和配置禁用，再检查文件是否存在并返回结果；它决定钩子是否进入后续执行链。

### 2. pick_next_hook 的子进程装配与注入

原文件 `hook.c` L578-641：
```c
static int pick_next_hook(struct child_process *cp,
			  struct strbuf *out UNUSED,
			  void *pp_cb,
			  void **pp_task_cb)
{
	struct hook_cb_data *hook_cb = pp_cb;
	struct string_list *hook_list = hook_cb->hook_command_list;
	struct hook *h;

	do {
		if (hook_cb->hook_to_run_index >= hook_list->nr)
			return 0;
		h = hook_list->items[hook_cb->hook_to_run_index++].util;
	} while (h->event_disabled ||
		 (h->kind == HOOK_CONFIGURED && h->u.configured.disabled));

	cp->no_stdin = 1;
	strvec_pushv(&cp->env, hook_cb->options->env.v);

	if (hook_cb->options->path_to_stdin && hook_cb->options->feed_pipe)
		BUG("options path_to_stdin and feed_pipe are mutually exclusive");

	/* reopen the file for stdin; run_command closes it. */
	if (hook_cb->options->path_to_stdin) {
		cp->no_stdin = 0;
		cp->in = xopen(hook_cb->options->path_to_stdin, O_RDONLY);
	}

	if (hook_cb->options->feed_pipe) {
		cp->no_stdin = 0;
		/* start_command() will allocate a pipe / stdin fd for us */
		cp->in = -1;
	}

	cp->stdout_to_stderr = hook_cb->options->stdout_to_stderr;
	cp->trace2_hook_name = hook_cb->hook_name;
	cp->dir = hook_cb->options->dir;

	/* Add hook exec paths or commands */
	if (h->kind == HOOK_TRADITIONAL) {
		strvec_push(&cp->args, h->u.traditional.path);
	} else if (h->kind == HOOK_CONFIGURED) {
		/* to enable oneliners, let config-specified hooks run in shell. */
		cp->use_shell = true;
		if (!h->u.configured.command)
			BUG("non-disabled HOOK_CONFIGURED hook has no command");
		strvec_push(&cp->args, h->u.configured.command);
	} else {
		BUG("unknown hook kind");
	}

	if (!cp->args.nr)
		BUG("hook must have at least one command or exec path");

	strvec_pushv(&cp->args, hook_cb->options->args.v);

	/*
	 * Provide per-hook internal state via task_cb for easy access, so
	 * hook callbacks don't have to go through hook_cb->options.
	 */
	*pp_task_cb = h->feed_pipe_cb_data;

	return 1;
}
```

`pick_next_hook` 为每个待执行钩子构造子进程：传统钩子直接以路径与参数作为 argv，配置化钩子改用 shell 执行，并注入环境变量、标准输入路径与数据管道，同时设置并行任务标识。

### 3. run_hooks_opt 的并行调度与缺失处理

原文件 `hook.c` L788-844：
```c
int run_hooks_opt(struct repository *r, const char *hook_name,
		  struct run_hooks_opt *options)
{
	struct string_list *hook_list = list_hooks(r, hook_name, options);
	struct hook_cb_data cb_data = {
		.rc = 0,
		.hook_name = hook_name,
		.hook_command_list = hook_list,
		.options = options,
	};
	int ret = 0;
	unsigned int jobs = get_hook_jobs(r, options, hook_name, hook_list);
	const struct run_process_parallel_opts opts = {
		.tr2_category = "hook",
		.tr2_label = hook_name,

		.processes = jobs,
		.ungroup = jobs == 1,

		.get_next_task = pick_next_hook,
		.start_failure = notify_start_failure,
		.feed_pipe = options->feed_pipe,
		.task_finished = notify_hook_finished,

		.data = &cb_data,
	};

	if (!options)
		BUG("a struct run_hooks_opt must be provided to run_hooks");

	if (options->path_to_stdin && options->feed_pipe)
		BUG("options path_to_stdin and feed_pipe are mutually exclusive");

	/*
	 * Ensure cb_data copy and free functions are either provided together,
	 * or neither one is provided.
	 */
	if (!options->feed_pipe_cb_data_alloc != !options->feed_pipe_cb_data_free)
		BUG("feed_pipe_cb_data_alloc and feed_pipe_cb_data_free must be set together");

	if (options->invoked_hook)
		*options->invoked_hook = 0;

	if (!cb_data.hook_command_list->nr) {
		if (options->error_if_missing)
			ret = error("cannot find a hook named %s", hook_name);
		goto cleanup;
	}

	run_processes_parallel(&opts);
	ret = cb_data.rc;
cleanup:
	string_list_clear_func(cb_data.hook_command_list, hook_free);
	free(cb_data.hook_command_list);
	run_hooks_opt_clear(options);
	return ret;
}
```

`run_hooks_opt` 计算并行任务数，先按选项处理缺失钩子（可报错或忽略），再调用并行进程运行器执行所有钩子并汇总退出状态；它把钩子集合交给统一的子进程调度层。

### 4. prepare_cmd 的 shell 与 PATH 查找

原文件 `run-command.c` L410-448：
```c
static int prepare_cmd(struct strvec *out, const struct child_process *cmd)
{
	if (!cmd->args.v[0])
		BUG("command is empty");

	/*
	 * Add SHELL_PATH so in the event exec fails with ENOEXEC we can
	 * attempt to interpret the command with 'sh'.
	 */
	strvec_push(out, SHELL_PATH);

	if (cmd->git_cmd) {
		prepare_git_cmd(out, cmd->args.v);
	} else if (cmd->use_shell) {
		prepare_shell_cmd(out, cmd->args.v);
	} else {
		strvec_pushv(out, cmd->args.v);
	}

	/*
	 * If there are no dir separator characters in the command then perform
	 * a path lookup and use the resolved path as the command to exec. If
	 * there are dir separator characters, we have exec attempt to invoke
	 * the command directly.
	 */
	if (!has_dir_sep(out->v[1])) {
		char *program = locate_in_PATH(out->v[1]);
		if (program) {
			free((char *)out->v[1]);
			out->v[1] = program;
		} else {
			strvec_clear(out);
			errno = ENOENT;
			return -1;
		}
	}

	return 0;
}
```

`prepare_cmd` 决定是否给命令加 `SHELL_PATH` 前缀、是否为 git 内建命令，以及普通可执行文件是否通过 `PATH` 查找；拒绝不合适的 shell 用法，是子进程命令构造的第一层。

## 二、凭据匹配、协议读写与 helper

### 5. credential_announce_capabilities 与 credential_match

原文件 `credential.c` L83-100：
```c
void credential_announce_capabilities(struct credential *c, FILE *fp) {
	fprintf(fp, "version 0\n");
	announce_one(&c->capa_authtype, "authtype", fp);
	announce_one(&c->capa_state, "state", fp);
}

int credential_match(const struct credential *want,
		     const struct credential *have, int match_password)
{
#define CHECK(x) (!want->x || (have->x && !strcmp(want->x, have->x)))
	return CHECK(protocol) &&
	       CHECK(host) &&
	       CHECK(path) &&
	       CHECK(username) &&
	       (!match_password || CHECK(password)) &&
	       (!match_password || CHECK(credential));
#undef CHECK
}
```

`credential_announce_capabilities` 输出版本与能力声明；`credential_match` 按协议、主机、路径与用户名比较两个凭据，是否要求匹配密码或凭据自身由标志位决定。

### 6. credential_read 的键值解析与未知键忽略

原文件 `credential.c` L314-390：
```c
int credential_read(struct credential *c, FILE *fp,
		    enum credential_op_type op_type)
{
	struct strbuf line = STRBUF_INIT;

	while (strbuf_getline(&line, fp) != EOF) {
		char *key = line.buf;
		char *value = strchr(key, '=');

		if (!line.len)
			break;

		if (!value) {
			warning("invalid credential line: %s", key);
			strbuf_release(&line);
			return -1;
		}
		*value++ = '\0';

		if (!strcmp(key, "username")) {
			free(c->username);
			c->username = xstrdup(value);
			c->username_from_proto = 1;
		} else if (!strcmp(key, "password")) {
			free(c->password);
			c->password = xstrdup(value);
		} else if (!strcmp(key, "credential")) {
			free(c->credential);
			c->credential = xstrdup(value);
		} else if (!strcmp(key, "protocol")) {
			free(c->protocol);
			c->protocol = xstrdup(value);
		} else if (!strcmp(key, "host")) {
			free(c->host);
			c->host = xstrdup(value);
		} else if (!strcmp(key, "path")) {
			free(c->path);
			c->path = xstrdup(value);
		} else if (!strcmp(key, "ephemeral")) {
			c->ephemeral = !!git_config_bool("ephemeral", value);
		} else if (!strcmp(key, "wwwauth[]")) {
			strvec_push(&c->wwwauth_headers, value);
		} else if (!strcmp(key, "state[]")) {
			strvec_push(&c->state_headers, value);
		} else if (!strcmp(key, "capability[]")) {
			if (!strcmp(value, "authtype"))
				credential_set_capability(&c->capa_authtype, op_type);
			else if (!strcmp(value, "state"))
				credential_set_capability(&c->capa_state, op_type);
		} else if (!strcmp(key, "continue")) {
			c->multistage = !!git_config_bool("continue", value);
		} else if (!strcmp(key, "password_expiry_utc")) {
			errno = 0;
			c->password_expiry_utc = parse_timestamp(value, NULL, 10);
			if (c->password_expiry_utc == 0 || errno == ERANGE)
				c->password_expiry_utc = TIME_MAX;
		} else if (!strcmp(key, "oauth_refresh_token")) {
			free(c->oauth_refresh_token);
			c->oauth_refresh_token = xstrdup(value);
		} else if (!strcmp(key, "authtype")) {
			free(c->authtype);
			c->authtype = xstrdup(value);
		} else if (!strcmp(key, "url")) {
			credential_from_url(c, value);
		} else if (!strcmp(key, "quit")) {
			c->quit = !!git_config_bool("quit", value);
		}
		/*
		 * Ignore other lines; we don't know what they mean, but
		 * this future-proofs us when later versions of git do
		 * learn new lines, and the helpers are updated to match.
		 */
	}

	strbuf_release(&line);
	return 0;
}
```

`credential_read` 从输入流逐行读取 `key=value`，识别协议、主机、路径、用户名、密码、可用能力等键，未知键被静默忽略，缺行尾或格式异常按空值处理。

### 7. credential_write_item 的换行与回车拒绝

原文件 `credential.c` L392-407：
```c
static void credential_write_item(const struct credential *c,
				  FILE *fp, const char *key, const char *value,
				  int required)
{
	if (!value && required)
		BUG("credential value for %s is missing", key);
	if (!value)
		return;
	if (strchr(value, '\n'))
		die("credential value for %s contains newline", key);
	if (c->protect_protocol && strchr(value, '\r'))
		die("credential value for %s contains carriage return\n"
		    "If this is intended, set `credential.protectProtocol=false`",
		    key);
	fprintf(fp, "%s=%s\n", key, value);
}
```

`credential_write_item` 写出单个键值时检查内容：含换行符直接终止；当启用协议保护时，含回车也会终止，避免通过值内容向 helper 协议注入额外字段或行。

### 8. run_credential_helper 与 credential_do 的外部命令执行

原文件 `credential.c` L444-502：
```c
static int run_credential_helper(struct credential *c,
				 const char *cmd,
				 int want_output)
{
	struct child_process helper = CHILD_PROCESS_INIT;
	FILE *fp;

	strvec_push(&helper.args, cmd);
	helper.use_shell = 1;
	helper.in = -1;
	if (want_output)
		helper.out = -1;
	else
		helper.no_stdout = 1;

	if (start_command(&helper) < 0)
		return -1;

	fp = xfdopen(helper.in, "w");
	sigchain_push(SIGPIPE, SIG_IGN);
	credential_write(c, fp, want_output ? CREDENTIAL_OP_HELPER : CREDENTIAL_OP_RESPONSE);
	fclose(fp);
	sigchain_pop(SIGPIPE);

	if (want_output) {
		int r;
		fp = xfdopen(helper.out, "r");
		r = credential_read(c, fp, CREDENTIAL_OP_HELPER);
		fclose(fp);
		if (r < 0) {
			finish_command(&helper);
			return -1;
		}
	}

	if (finish_command(&helper))
		return -1;
	return 0;
}

static int credential_do(struct credential *c, const char *helper,
			 const char *operation)
{
	struct strbuf cmd = STRBUF_INIT;
	int r;

	if (helper[0] == '!')
		strbuf_addstr(&cmd, helper + 1);
	else if (is_absolute_path(helper))
		strbuf_addstr(&cmd, helper);
	else
		strbuf_addf(&cmd, "git credential-%s", helper);

	strbuf_addf(&cmd, " %s", operation);
	r = run_credential_helper(c, cmd.buf, !strcmp(operation, "get"));

	strbuf_release(&cmd);
	return r;
}
```

`run_credential_helper` 通过 shell 或直接命令启动凭据 helper，把当前凭据写入子进程标准输入并读取响应；`credential_do` 支持 `!` 开头的 shell 命令与 `git credential-<helper>` 两种形式。

### 9. credential_fill 的过期处理、quit 与交互回退

原文件 `credential.c` L504-545：
```c
void credential_fill(struct repository *r,
		     struct credential *c, int all_capabilities)
{
	int i;

	if ((c->username && c->password) || c->credential)
		return;

	credential_next_state(c);
	c->multistage = 0;

	credential_apply_config(r, c);
	if (all_capabilities)
		credential_set_all_capabilities(c, CREDENTIAL_OP_INITIAL);

	for (i = 0; i < c->helpers.nr; i++) {
		credential_do(c, c->helpers.items[i].string, "get");

		if (c->password_expiry_utc < time(NULL)) {
			/*
			 * Don't use credential_clear() here: callers such as
			 * cmd_credential() expect to still be able to call
			 * credential_write() on a struct credential whose
			 * secrets have expired.
			 */
			credential_clear_secrets(c);
			/* Reset expiry to maintain consistency */
			c->password_expiry_utc = TIME_MAX;
		}
		if ((c->username && c->password) || c->credential) {
			strvec_clear(&c->wwwauth_headers);
			return;
		}
		if (c->quit)
			die("credential helper '%s' told us to quit",
			    c->helpers.items[i].string);
	}

	if (credential_getpass(r, c) ||
	    (!c->username && !c->password && !c->credential))
		die("unable to get password from user");
}
```

`credential_fill` 在已有凭据被判为过期时清除密码，逐次尝试配置的 helper；helper 返回 `quit` 时终止，所有 helper 都未提供凭据时回退到终端交互，读取失败也终止。

### 10. credential_from_url_1 的 URL 拆分与换行警告

原文件 `credential.c` L620-693：
```c
static int credential_from_url_1(struct credential *c, const char *url,
				 int allow_partial_url, int quiet)
{
	const char *at, *colon, *cp, *slash, *host, *proto_end;

	credential_clear(c);

	/*
	 * Match one of:
	 *   (1) proto://<host>/...
	 *   (2) proto://<user>@<host>/...
	 *   (3) proto://<user>:<pass>@<host>/...
	 */
	proto_end = strstr(url, "://");
	if (!allow_partial_url && (!proto_end || proto_end == url)) {
		if (!quiet)
			warning(_("url has no scheme: %s"), url);
		return -1;
	}
	cp = proto_end ? proto_end + 3 : url;
	at = strchr(cp, '@');
	colon = strchr(cp, ':');

	/*
	 * A query or fragment marker before the slash ends the host portion.
	 * We'll just continue to call this "slash" for simplicity. Notably our
	 * "trim leading slashes" part won't skip over this part of the path,
	 * but that's what we'd want.
	 */
	slash = cp + strcspn(cp, "/?#");

	if (!at || slash <= at) {
		/* Case (1) */
		host = cp;
	}
	else if (!colon || at <= colon) {
		/* Case (2) */
		c->username = url_decode_mem(cp, at - cp);
		if (c->username && *c->username)
			c->username_from_proto = 1;
		host = at + 1;
	} else {
		/* Case (3) */
		c->username = url_decode_mem(cp, colon - cp);
		if (c->username && *c->username)
			c->username_from_proto = 1;
		c->password = url_decode_mem(colon + 1, at - (colon + 1));
		host = at + 1;
	}

	if (proto_end && proto_end - url > 0)
		c->protocol = xmemdupz(url, proto_end - url);
	if (!allow_partial_url || slash - host > 0)
		c->host = url_decode_mem(host, slash - host);
	/* Trim leading and trailing slashes from path */
	while (*slash == '/')
		slash++;
	if (*slash) {
		char *p;
		c->path = url_decode(slash);
		p = c->path + strlen(c->path) - 1;
		while (p > c->path && *p == '/')
			*p-- = '\0';
	}

	if (check_url_component(url, quiet, "username", c->username) < 0 ||
	    check_url_component(url, quiet, "password", c->password) < 0 ||
	    check_url_component(url, quiet, "protocol", c->protocol) < 0 ||
	    check_url_component(url, quiet, "host", c->host) < 0 ||
	    check_url_component(url, quiet, "path", c->path) < 0)
		return -1;

	return 0;
}
```

`credential_from_url_1` 从 URL 中依次拆出协议、用户名、密码、主机与路径；缺少协议时给出警告，对用户名、密码和路径中的换行符调用组件检查并警告，防止 URL 中的隐藏换行进入凭据字段。

## 三、HTTP 脱敏、重定向、限流重试与后端服务

### 11. redact_sensitive_header 对认证与 Cookie 头的脱敏

原文件 `http.c` L885-943：
```c
static int redact_sensitive_header(struct strbuf *header, size_t offset)
{
	int ret = 0;
	char *sensitive_header;

	if (trace_curl_redact &&
	    (skip_iprefix(header->buf + offset, "Authorization:", &sensitive_header) ||
	     skip_iprefix(header->buf + offset, "Proxy-Authorization:", &sensitive_header))) {
		/* The first token is the type, which is OK to log */
		while (isspace(*sensitive_header))
			sensitive_header++;
		while (*sensitive_header && !isspace(*sensitive_header))
			sensitive_header++;
		/* Everything else is opaque and possibly sensitive */
		strbuf_setlen(header,  sensitive_header - header->buf);
		strbuf_addstr(header, " <redacted>");
		ret = 1;
	} else if (trace_curl_redact &&
		   skip_iprefix(header->buf + offset, "Cookie:", &sensitive_header)) {
		struct strbuf redacted_header = STRBUF_INIT;
		char *cookie;

		while (isspace(*sensitive_header))
			sensitive_header++;

		cookie = sensitive_header;

		while (cookie) {
			char *equals;
			char *semicolon = strstr(cookie, "; ");
			if (semicolon)
				*semicolon = 0;
			equals = strchrnul(cookie, '=');
			if (!equals) {
				/* invalid cookie, just append and continue */
				strbuf_addstr(&redacted_header, cookie);
				continue;
			}
			strbuf_add(&redacted_header, cookie, equals - cookie);
			strbuf_addstr(&redacted_header, "=<redacted>");
			if (semicolon) {
				/*
				 * There are more cookies. (Or, for some
				 * reason, the input string ends in "; ".)
				 */
				strbuf_addstr(&redacted_header, "; ");
				cookie = semicolon + strlen("; ");
			} else {
				cookie = NULL;
			}
		}

		strbuf_setlen(header, sensitive_header - header->buf);
		strbuf_addbuf(header, &redacted_header);
		strbuf_release(&redacted_header);
		ret = 1;
	}
	return ret;
}
```

`redact_sensitive_header` 识别 Authorization、Proxy-Authorization、Cookie 等敏感头，把值替换为脱敏文本后再交给跟踪输出，避免凭据与 Cookie 进入日志或 trace。

### 12. is_retryable_http_code 与 handle_curl_result 的结果分派

原文件 `http.c` L1979-2065：
```c
static int is_retryable_http_code(long code)
{
	const char *p = http_retry_status_codes ? http_retry_status_codes : "429";
	char *end;

	if (code < 400 || code >= 600)
		return 0;

	for (; *p; p = end) {
		while (*p == ',' || isspace(*p))
			p++;
		if (strtol(p, &end, 10) == code && end > p &&
		    (!*end || *end == ',' || isspace(*end)))
			return 1;
		while (*end && *end != ',' && !isspace(*end))
			end++;
	}
	return 0;
}

static int handle_curl_result(struct slot_results *results)
{
	normalize_curl_result(&results->curl_result, results->http_code,
			      curl_errorstr, sizeof(curl_errorstr));

	if (results->curl_result == CURLE_OK) {
		credential_approve(the_repository, &http_auth);
		credential_approve(the_repository, &proxy_auth);
		credential_approve(the_repository, &cert_auth);
		return HTTP_OK;
	} else if (results->curl_result == CURLE_SSL_CERTPROBLEM) {
		/*
		 * We can't tell from here whether it's a bad path, bad
		 * certificate, bad password, or something else wrong
		 * with the certificate.  So we reject the credential to
		 * avoid caching or saving a bad password.
		 */
		credential_reject(the_repository, &cert_auth);
		return HTTP_NOAUTH;
	} else if (results->curl_result == CURLE_SSL_PINNEDPUBKEYNOTMATCH) {
		return HTTP_NOMATCHPUBLICKEY;
	} else if (missing_target(results))
		return HTTP_MISSING_TARGET;
	else if (results->http_code == 401) {
		if ((http_auth.username && http_auth.password) ||\
		    (http_auth.authtype && http_auth.credential)) {
			if (http_auth.multistage) {
				credential_clear_secrets(&http_auth);
				return HTTP_REAUTH;
			}
			credential_reject(the_repository, &http_auth);
			if (always_auth_proactively())
				http_proactive_auth = PROACTIVE_AUTH_NONE;
			return HTTP_NOAUTH;
		} else {
			if (curl_empty_auth == -1 &&
			    !empty_auth_try_negotiate &&
			    (results->auth_avail & CURLAUTH_GSSNEGOTIATE)) {
				/*
				 * In auto mode, give Negotiate a chance via
				 * empty auth before stripping it. If it fails,
				 * we will strip it on the next 401.
				 */
				empty_auth_try_negotiate = 1;
			} else {
				http_auth_methods &= ~CURLAUTH_GSSNEGOTIATE;
			}
			if (results->auth_avail) {
				http_auth_methods &= results->auth_avail;
				http_auth_methods_restricted = 1;
			}
			return HTTP_REAUTH;
		}
	} else if (is_retryable_http_code(results->http_code)) {
		trace2_data_intmax("http", the_repository, "http/429-retry-after",
			results->retry_after);
		return HTTP_RATE_LIMITED;
	} else {
		if (results->http_connectcode == 407)
			credential_reject(the_repository, &proxy_auth);
		if (!curl_errorstr[0])
			strlcpy(curl_errorstr,
				curl_easy_strerror(results->curl_result),
				sizeof(curl_errorstr));
		return HTTP_ERROR;
	}
}
```

`is_retryable_http_code` 把 429 与配置指定的 400 至 599 状态视为可重试；`handle_curl_result` 在成功时认可凭据，证书错误时拒绝，401 区分多阶段认证与认证失败，407 处理代理认证，可重试状态进入限流等待。

### 13. update_url_from_redirect 的同源尾部约束

原文件 `http.c` L2451-2476：
```c
static int update_url_from_redirect(struct strbuf *base,
				    const char *asked,
				    const struct strbuf *got)
{
	const char *tail;
	size_t new_len;

	if (match_effective_url(asked, got->buf))
		return 0;

	if (!skip_prefix(asked, base->buf, &tail))
		BUG("update_url_from_redirect: %s is not a superset of %s",
		    asked, base->buf);

	new_len = got->len;
	if (!strip_suffix_mem(got->buf, &new_len, tail))
		die(_("unable to update url base from redirection:\n"
		      "  asked for: %s\n"
		      "   redirect: %s"),
		    asked, got->buf);

	strbuf_reset(base);
	strbuf_add(base, got->buf, new_len);

	return 1;
}
```

`update_url_from_redirect` 要求重定向目标 URL 在长度允许的范围内以原 URL 的尾部匹配，否则直接终止；该约束限制重定向把请求改写到无关路径。

### 14. handle_rate_limit_retry 与 http_retry_wait 的等待决策

原文件 `http.c` L2483-2548：
```c
static long handle_rate_limit_retry(long slot_retry_after, size_t attempt)
{
	/* Use the slot-specific retry_after value or configured default */
	if (slot_retry_after >= 0) {
		/* Check if retry delay exceeds maximum allowed */
		if (slot_retry_after > http_max_retry_time) {
			error(_("response requested a delay greater than http.maxRetryTime (%ld > %ld seconds)"),
			      slot_retry_after, http_max_retry_time);
			trace2_data_string("http", the_repository,
				  "http/429-error", "exceeds-max-retry-time");
			trace2_data_intmax("http", the_repository,
				  "http/429-requested-delay", slot_retry_after);
			return -1;
		}
		return slot_retry_after;
	} else {
		long delay = http_retry_after;

		/* No Retry-After header provided, use configured default */
		if (http_retry_after > http_max_retry_time) {
			error(_("http.retryAfter exceeds http.maxRetryTime (%ld > %ld seconds)"),
			      http_retry_after, http_max_retry_time);
			trace2_data_string("http", the_repository,
					"http/429-error", "config-exceeds-max-retry-time");
			return -1;
		}
		trace2_data_string("http", the_repository,
			"http/429-retry-source", "config-default");
		for (size_t a = 1; a < attempt && delay > 0; a++) {
			if (delay >= http_max_retry_time - delay) {
				delay = http_max_retry_time;
				break;
			}
			delay *= 2;
		}
		return delay;
	}
}

int http_retry_wait(long http_code, long slot_retry_after, size_t attempt)
{
	long retry_delay;

	if (http_max_retries <= 0)
		return -1;
	if (attempt > (size_t)http_max_retries) {
		trace2_data_string("http", the_repository,
				   "http/429-error", "retries-exhausted");
		return -1;
	}
	retry_delay = handle_rate_limit_retry(slot_retry_after, attempt);
	if (retry_delay < 0)
		return -1;
	if (retry_delay > 0) {
		if (http_code == 429)
			warning(_("rate limited, waiting %ld seconds before retry"),
				retry_delay);
		else
			warning(_("HTTP %ld, waiting %ld seconds before retry"),
				http_code, retry_delay);
		trace2_data_intmax("http", the_repository,
				   "http/retry-sleep-seconds", retry_delay);
		sleep(retry_delay);
	}
	return 0;
}
```

`handle_rate_limit_retry` 与 `http_retry_wait` 根据响应码、`Retry-After`、重试配置与环境变量计算等待时间，记录 trace2 事件并睡眠；超过最大重试次数后返回失败。

### 15. http_get_info_packs 解析 dumb HTTP 的 pack 列表

原文件 `http.c` L2761-2797：
```c
int http_get_info_packs(const char *base_url, struct packfile_list *packs)
{
	struct http_get_options options = {0};
	int ret = 0;
	char *url;
	const char *data;
	struct strbuf buf = STRBUF_INIT;
	struct object_id oid;

	end_url_with_slash(&buf, base_url);
	strbuf_addstr(&buf, "objects/info/packs");
	url = strbuf_detach(&buf, NULL);

	options.no_cache = 1;
	ret = http_get_strbuf(url, &buf, &options);
	if (ret != HTTP_OK)
		goto cleanup;

	data = buf.buf;
	while (*data) {
		if (skip_prefix(data, "P pack-", &data) &&
		    !parse_oid_hex(data, &oid, &data) &&
		    skip_prefix(data, ".pack", &data) &&
		    (*data == '\n' || *data == '\0')) {
			fetch_and_setup_pack_index(packs, oid.hash, base_url);
		} else {
			data = strchrnul(data, '\n');
		}
		if (*data)
			data++; /* skip past newline */
	}

cleanup:
	free(url);
	strbuf_release(&buf);
	return ret;
}
```

`http_get_info_packs` 逐行解析 `objects/info/packs` 内容，匹配 `P pack-<十六进制>.pack` 形式并校验哈希长度，生成可供后续下载的 pack 列表。

### 16. finish_http_pack_request 的索引建立与临时文件清理

原文件 `http.c` L2815-2844：
```c
int finish_http_pack_request(struct http_pack_request *preq)
{
	struct child_process ip = CHILD_PROCESS_INIT;
	int tmpfile_fd;
	int ret = 0;

	/* Another downloader may unlink the staging path while we index it. */
	tmpfile_fd = xdup(fileno(preq->packfile));
	fclose(preq->packfile);
	preq->packfile = NULL;
	if (lseek(tmpfile_fd, 0, SEEK_SET) < 0)
		die_errno("unable to seek local file %s for pack",
			  preq->tmpfile.buf);

	ip.git_cmd = 1;
	ip.in = tmpfile_fd;
	strvec_pushv(&ip.args, preq->index_pack_args ?
		     preq->index_pack_args :
		     default_index_pack_args);

	if (preq->preserve_index_pack_stdout)
		ip.out = 0;
	else
		ip.no_stdout = 1;

	if (run_command(&ip))
		ret = -1;
	unlink(preq->tmpfile.buf);
	return ret;
}
```

`finish_http_pack_request` 在 pack 下载完成后调用 `index-pack --stdin` 建立索引并接收其输出，随后清理临时文件；索引失败时终止，确保下载结果真正进入对象库。

### 17. select_service 的前缀、已知性与启用开关检查

原文件 `http-backend.c` L268-295：
```c
static struct rpc_service *select_service(struct strbuf *hdr, const char *name)
{
	const char *svc_name;
	struct rpc_service *svc = NULL;
	int i;

	if (!skip_prefix(name, "git-", &svc_name))
		forbidden(hdr, "Unsupported service: '%s'", name);

	for (i = 0; i < ARRAY_SIZE(rpc_service); i++) {
		struct rpc_service *s = &rpc_service[i];
		if (!strcmp(s->name, svc_name)) {
			svc = s;
			break;
		}
	}

	if (!svc)
		forbidden(hdr, "Unsupported service: '%s'", name);

	if (svc->enabled < 0) {
		const char *user = getenv("REMOTE_USER");
		svc->enabled = (user && *user) ? 1 : 0;
	}
	if (!svc->enabled)
		forbidden(hdr, "Service not enabled: '%s'", svc->name);
	return svc;
}
```

`select_service` 要求服务名以 `git-` 开头、在服务表中存在且处于启用状态，否则返回 403；receive-pack 与 upload-archive 的启用还依赖 `REMOTE_USER` 等环境。

### 18. read_request_eof 的最大请求缓冲阈值

原文件 `http-backend.c` L308-343：
```c
static ssize_t read_request_eof(int fd, unsigned char **out)
{
	size_t len = 0, alloc = 8192;
	unsigned char *buf = xmalloc(alloc);

	if (max_request_buffer < alloc)
		max_request_buffer = alloc;

	while (1) {
		ssize_t cnt;

		cnt = read_in_full(fd, buf + len, alloc - len);
		if (cnt < 0) {
			free(buf);
			return -1;
		}

		/* partial read from read_in_full means we hit EOF */
		len += cnt;
		if (len < alloc) {
			*out = buf;
			return len;
		}

		/* otherwise, grow and try again (if we can) */
		if (alloc == max_request_buffer)
			die("request was larger than our maximum size (%lu);"
			    " try setting GIT_HTTP_MAX_REQUEST_BUFFER",
			    max_request_buffer);

		alloc = alloc_nr(alloc);
		if (alloc > max_request_buffer)
			alloc = max_request_buffer;
		REALLOC_ARRAY(buf, alloc);
	}
}
```

`read_request_eof` 读取长度未知或 chunked 的请求体，持续累积直到 EOF；若超过最大缓冲阈值则终止并提示可通过环境变量调整。该阈值限制内存中聚合的请求体大小。

### 19. run_service 的解压与输入路径选择

原文件 `http-backend.c` L475-519：
```c
static void run_service(const char **argv, int buffer_input)
{
	const char *encoding = getenv("HTTP_CONTENT_ENCODING");
	const char *user = getenv("REMOTE_USER");
	const char *host = getenv("REMOTE_ADDR");
	int gzipped_request = 0;
	struct child_process cld = CHILD_PROCESS_INIT;
	ssize_t req_len = get_content_length();

	if (encoding && (!strcmp(encoding, "gzip") || !strcmp(encoding, "x-gzip")))
		gzipped_request = 1;

	if (!user || !*user)
		user = "anonymous";
	if (!host || !*host)
		host = "(none)";

	if (!getenv("GIT_COMMITTER_NAME"))
		strvec_pushf(&cld.env, "GIT_COMMITTER_NAME=%s", user);
	if (!getenv("GIT_COMMITTER_EMAIL"))
		strvec_pushf(&cld.env,
			     "GIT_COMMITTER_EMAIL=%s@http.%s", user, host);

	strvec_pushv(&cld.args, argv);
	if (buffer_input || gzipped_request || req_len >= 0)
		cld.in = -1;
	cld.git_cmd = 1;
	cld.clean_on_exit = 1;
	cld.wait_after_clean = 1;
	if (start_command(&cld))
		exit(1);

	close(1);
	if (gzipped_request)
		inflate_request(argv[0], cld.in, buffer_input, req_len);
	else if (buffer_input)
		copy_request(argv[0], cld.in, req_len);
	else if (req_len >= 0)
		pipe_fixed_length(argv[0], cld.in, req_len);
	else
		close(0);

	if (finish_command(&cld))
		exit(1);
}
```

`run_service` 根据 `Content-Encoding` 处理 gzip 请求体，设置匿名用户与提交者环境变量，再按请求是否定长决定走定长读取还是完整缓冲，最后以管道或文件作为子进程输入运行服务。

### 20. getdir 的 PATH_INFO 与别名检测

原文件 `http-backend.c` L696-718：
```c
static char* getdir(void)
{
	struct strbuf buf = STRBUF_INIT;
	char *pathinfo = getenv("PATH_INFO");
	char *root = getenv("GIT_PROJECT_ROOT");
	char *path = getenv("PATH_TRANSLATED");

	if (root && *root) {
		if (!pathinfo || !*pathinfo)
			die("GIT_PROJECT_ROOT is set but PATH_INFO is not");
		if (daemon_avoid_alias(pathinfo))
			die("'%s': aliased", pathinfo);
		end_url_with_slash(&buf, root);
		if (pathinfo[0] == '/')
			pathinfo++;
		strbuf_addstr(&buf, pathinfo);
		return strbuf_detach(&buf, NULL);
	} else if (path && *path) {
		return xstrdup(path);
	} else
		die("No GIT_PROJECT_ROOT or PATH_TRANSLATED from server");
	return NULL;
}
```

`getdir` 从 `PATH_INFO` 推导仓库路径，跳过前导斜杠并检测路径别名冲突，完成路径规范化后返回仓库目录字符串，供后续服务进程进入仓库。

### 21. cmd_main 的方法路由、导出开关与环境传递

原文件 `http-backend.c` L757-822：
```c
int cmd_main(int argc UNUSED, const char **argv UNUSED)
{
	const char *method = getenv("REQUEST_METHOD");
	const char *proto_header;
	char *dir;
	struct service_cmd *cmd = NULL;
	char *cmd_arg = NULL;
	int i;
	struct strbuf hdr = STRBUF_INIT;

	set_die_routine(die_webcgi);
	set_die_is_recursing_routine(die_webcgi_recursing);

	if (!method)
		die("No REQUEST_METHOD from server");
	if (!strcmp(method, "HEAD"))
		method = "GET";
	dir = getdir();

	for (i = 0; i < ARRAY_SIZE(services); i++) {
		struct service_cmd *c = &services[i];
		regex_t re;
		regmatch_t out[1];
		int ret;

		if (regcomp(&re, c->pattern, REG_EXTENDED))
			die("Bogus regex in service table: %s", c->pattern);
		ret = regexec(&re, dir, 1, out, 0);
		regfree(&re);

		if (!ret) {
			size_t n;

			if (strcmp(method, c->method))
				return bad_request(&hdr, c);

			cmd = c;
			n = out[0].rm_eo - out[0].rm_so;
			cmd_arg = xmemdupz(dir + out[0].rm_so + 1, n - 1);
			dir[out[0].rm_so] = 0;
			break;
		}
	}

	if (!cmd)
		not_found(&hdr, "Request not supported: '%s'", dir);

	setup_path();
	if (!enter_repo(the_repository, dir, 0))
		not_found(&hdr, "Not a git repository: '%s'", dir);
	if (!getenv("GIT_HTTP_EXPORT_ALL") &&
	    access("git-daemon-export-ok", F_OK) )
		not_found(&hdr, "Repository not exported: '%s'", dir);
	free(dir);

	http_config();
	max_request_buffer = git_env_ulong("GIT_HTTP_MAX_REQUEST_BUFFER",
					   max_request_buffer);
	proto_header = getenv("HTTP_GIT_PROTOCOL");
	if (proto_header)
		setenv(GIT_PROTOCOL_ENVIRONMENT, proto_header, 0);

	cmd->imp(&hdr, cmd_arg);
	free(cmd_arg);
	return 0;
}
```

`cmd_main` 解析请求方法并匹配 GET 与 POST 服务表，处理坏请求，进入仓库后检查 `git-daemon-export-ok`，并把 `GIT_HTTP_MAX_REQUEST_BUFFER` 与 `HTTP_GIT_PROTOCOL` 写入环境后启动对应服务。

## 四、promisor 远端、bundle 解包与 shallow 输出

### 22. promisor 远端的接受策略与 URL 白名单

原文件 `promisor-remote.c` L1029-1110：
```c
static int should_accept_new_remote_url(struct repository *repo,
					struct string_list *accept_urls,
					struct promisor_info *advertised)
{
	struct allowed_url *allowed = url_matches_accept_list(accept_urls,
							     advertised->url);
	if (allowed) {
		char *name = handle_matching_allowed_url(repo,
							 allowed->remote_name,
							 advertised->url,
							 advertised->name);
		if (name) {
			free((char *)advertised->local_name);
			advertised->local_name = name;
			return 1;
		}
	}

	return 0;
}

static int should_accept_remote(struct repository *repo,
				enum accept_promisor accept,
				struct promisor_info *advertised,
				struct string_list *accept_urls,
				struct string_list *config_info,
				bool *reload_config)
{
	struct promisor_info *p;
	struct string_list_item *item;
	const char *remote_name = advertised->name;
	const char *remote_url = advertised->url;

	if (!remote_url || !*remote_url)
		BUG("no or empty URL advertised for remote '%s'; "
		    "this remote should have been rejected earlier",
		    remote_name);

	/* Get config info for that promisor remote */
	item = string_list_lookup(config_info, remote_name);

	if (!item) {
		/* We don't know about that remote */

		int res = should_accept_new_remote_url(repo, accept_urls, advertised);
		if (res) {
			*reload_config = true;
			return res;
		}

		if (accept == ACCEPT_ALL)
			return all_fields_match(advertised, config_info, NULL);
		return 0;
	}

	p = item->util;

	/* Known remote in the allowlist? */
	if (!strcmp(p->url, remote_url) && url_matches_accept_list(accept_urls, remote_url))
		return all_fields_match(advertised, config_info, p);

	if (accept == ACCEPT_ALL)
		return all_fields_match(advertised, config_info, NULL);

	if (accept == ACCEPT_KNOWN_NAME)
		return all_fields_match(advertised, config_info, p);

	if (strcmp(p->url, remote_url)) {
		warning(_("known remote named '%s' but with URL '%s' instead of '%s', "
			  "ignoring this remote"),
			remote_name, p->url, remote_url);
		return 0;
	}

	if (accept == ACCEPT_KNOWN_URL)
		return all_fields_match(advertised, config_info, p);

	if (accept != ACCEPT_NONE)
		BUG("Unhandled 'enum accept_promisor' value '%d'", accept);

	return 0;
}
```

`should_accept_new_remote_url` 按允许的 URL 列表匹配新地址；`should_accept_remote` 对未知远端要求策略允许或地址在白名单内，已知远端名但 URL 不一致时给出警告，最终决定是否接受该 promisor 远端。

### 23. unbundle 通过 index-pack 导入 pack

原文件 `bundle.c` L617-651：
```c
int unbundle(struct repository *r, struct bundle_header *header,
	     int bundle_fd, struct strvec *extra_index_pack_args,
	     struct unbundle_opts *opts)
{
	struct child_process ip = CHILD_PROCESS_INIT;
	struct unbundle_opts opts_fallback = { 0 };

	if (!opts)
		opts = &opts_fallback;

	if (verify_bundle(r, header, opts->flags)) {
		close(bundle_fd);
		return -1;
	}

	strvec_pushl(&ip.args, "index-pack", "--fix-thin", "--stdin", NULL);

	/* If there is a filter, then we need to create the promisor pack. */
	if (header->filter.choice)
		strvec_push(&ip.args, "--promisor=from-bundle");

	if (opts->flags & VERIFY_BUNDLE_FSCK)
		strvec_pushf(&ip.args, "--fsck-objects%s",
			     opts->fsck_msg_types ? opts->fsck_msg_types : "");

	if (extra_index_pack_args)
		strvec_pushv(&ip.args, extra_index_pack_args->v);

	ip.in = bundle_fd;
	ip.no_stdout = 1;
	ip.git_cmd = 1;
	if (run_command(&ip))
		return error(_("index-pack died"));
	return 0;
}
```

`unbundle` 构造 `index-pack --fix-thin --stdin` 参数并启动子进程，带 filter 能力时附加 promisor 选项，按配置可附加 fsck 检查；把 bundle 中的 pack 流送入索引器并等待结果。

### 24. write_one_shallow 的两种浅边界输出格式

原文件 `shallow.c` L357-385：
```c
static int write_one_shallow(const struct commit_graft *graft, void *cb_data)
{
	struct write_shallow_data *data = cb_data;
	char hex[GIT_MAX_HEXSZ + 1];

	oid_to_hex_r(hex, &graft->oid);
	if (graft->nr_parent != -1)
		return 0;
	if (data->flags & QUICK) {
		if (!odb_has_object(the_repository->objects, &graft->oid,
				    ODB_HAS_OBJECT_RECHECK_PACKED | ODB_HAS_OBJECT_FETCH_PROMISOR))
			return 0;
	} else if (data->flags & SEEN_ONLY) {
		struct commit *c = lookup_commit(the_repository, &graft->oid);
		if (!c || !(c->object.flags & SEEN)) {
			if (data->flags & VERBOSE)
				printf("Removing %s from .git/shallow\n", hex);
			return 0;
		}
	}
	data->count++;
	if (data->use_pack_protocol)
		packet_buf_write(data->out, "shallow %s", hex);
	else {
		strbuf_addstr(data->out, hex);
		strbuf_addch(data->out, '\n');
	}
	return 0;
}
```

`write_one_shallow` 遍历 graft 表项：在打包协议模式下输出 `shallow <十六进制>` 行，否则只输出十六进制对象 ID 与换行；两种格式分别用于线协议与 shallow 文件。
