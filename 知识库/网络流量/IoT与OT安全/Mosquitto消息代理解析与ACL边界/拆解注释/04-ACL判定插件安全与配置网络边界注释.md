# 拆解注释 04：ACL 判定、插件安全链路、配置默认值与网络入口

本篇围绕 Mosquitto 标签 `v2.1.4` 的 ACL 文件插件 `plugins/acl-file/acl_parse.c` 与 `acl_check.c`，口令文件插件 `plugins/password-file/password_parse.c` 与 `password_check.c`，动态安全插件 `plugins/dynamic-security/acl.c` 与 `default_acl.c`，内置安全初始化 `src/acl_file.c`、`src/security_default.c`，插件 ACL 管线 `src/plugin_acl_check.c`、`src/plugin_public.c`，口令哈希 `libcommon/password_common.c`，配置与监听器默认值 `src/conf.c`、`src/listeners.c`，TLS 上下文 `src/net.c` 以及 WebSocket 接收解析 `src/websockets.c`，节选 26 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/mosquitto-v2.1.4/`，代码块由构建脚本按 1-based 闭区间从归档字节逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Mosquitto、任何插件、依赖或测试，未做网络探测，结论未执行、未实测。

## 一、ACL 文件解析与判定

### 1. 向用户挂接 ACL 并前置拒绝项 `acl__add_to_user`

原文件 `plugins/acl-file/acl_parse.c` L31-55：
```c
static int acl__add_to_user(struct acl__user *acl_user, const char *topic, int access)
{
	struct acl__entry *acl;

	acl = mosquitto_calloc(1, sizeof(struct acl__entry));
	if(!acl){
		return MOSQ_ERR_NOMEM;
	}
	acl->access = access;

	acl->topic = mosquitto_strdup(topic);
	if(!acl->topic){
		return MOSQ_ERR_NOMEM;
	}

	/* Add acl to user acl list */
	if(access == MOSQ_ACL_NONE){
		/* Put "deny" acls at front of the list */
		DL_PREPEND(acl_user->acl, acl);
	}else{
		DL_APPEND(acl_user->acl, acl);
	}

	return MOSQ_ERR_SUCCESS;
}
```

函数为一条用户级 ACL 分配条目，复制主题过滤器并记录访问掩码。访问类型为“拒绝”时用双链表头插法放到该用户 ACL 链表最前，允许类条目则追加到尾部。这一排序是 deny 优先的实现基础：判定时从头遍历，最先命中的拒绝项会立即拒绝，不会被后面范围更宽的允许项覆盖。条目主题仅存字符串，解析阶段已经通过订阅主题合法性检查。

### 2. 模式 ACL 的计数、告警与排序 `acl__add_pattern`

原文件 `plugins/acl-file/acl_parse.c` L104-171：
```c
static int acl__add_pattern(struct acl_file_data *data, const char *topic, int access)
{
	struct acl__entry *acl, *acl_tail;
	char *local_topic;
	char *s;

	if(!data| !topic){
		return MOSQ_ERR_INVAL;
	}

	local_topic = mosquitto_strdup(topic);
	if(!local_topic){
		return MOSQ_ERR_NOMEM;
	}

	acl = mosquitto_malloc(sizeof(struct acl__entry));
	if(!acl){
		mosquitto_FREE(local_topic);
		return MOSQ_ERR_NOMEM;
	}
	acl->access = access;
	acl->topic = local_topic;
	acl->next = NULL;

	acl->ccount = 0;
	s = local_topic;
	while(s){
		s = strstr(s, "%c");
		if(s){
			acl->ccount++;
			s+=2;
		}
	}

	acl->ucount = 0;
	s = local_topic;
	while(s){
		s = strstr(s, "%u");
		if(s){
			acl->ucount++;
			s+=2;
		}
	}

	if(acl->ccount == 0 && acl->ucount == 0){
		mosquitto_log_printf(MOSQ_LOG_WARNING,
				"Warning: ACL pattern '%s' does not contain '%%c' or '%%u'.",
				topic);
	}

	if(data->acl_patterns){
		acl_tail = data->acl_patterns;
		if(access == MOSQ_ACL_NONE){
			/* Put "deny" acls at front of the list */
			acl->next = acl_tail;
			data->acl_patterns = acl;
		}else{
			while(acl_tail->next){
				acl_tail = acl_tail->next;
			}
			acl_tail->next = acl;
		}
	}else{
		data->acl_patterns = acl;
	}

	return MOSQ_ERR_SUCCESS;
}
```

函数复制 `pattern` 行的主题模板，分别统计 `%c` 与 `%u` 出现次数并记入条目，供判定阶段决定是否需要用户名或客户端标识；若两种占位符都没有出现，会打印模式缺乏替换占位符的告警但仍然加入链表。拒绝类模式同样插到模式链表头部，允许类追加尾部，与用户级 ACL 保持相同的拒绝优先顺序。

### 3. ACL 文件解析前半 `acl_file__parse`

原文件 `plugins/acl-file/acl_parse.c` L174-250：
```c
int acl_file__parse(struct acl_file_data *data)
{
	FILE *aclfptr = NULL;
	char *token;
	char *user = NULL;
	char *topic;
	char *access_s;
	int access;
	int rc = MOSQ_ERR_SUCCESS;
	size_t slen;
	int topic_pattern;
	char *saveptr = NULL;
	char *buf = NULL;
	int buflen = 256;
	unsigned user_hashv = 0;

	if(!data){
		return MOSQ_ERR_INVAL;
	}
	if(!data->acl_file){
		return MOSQ_ERR_SUCCESS;
	}

	buf = mosquitto_calloc((size_t)buflen, 1);
	if(buf == NULL){
		mosquitto_log_printf(MOSQ_LOG_ERR, "Error: Out of memory.");
		return MOSQ_ERR_NOMEM;
	}

	aclfptr = mosquitto_fopen(data->acl_file, "rt", true);
	if(!aclfptr){
		mosquitto_FREE(buf);
		mosquitto_log_printf(MOSQ_LOG_ERR, "Error: Unable to open acl_file \"%s\".", data->acl_file);
		return MOSQ_ERR_UNKNOWN;
	}

	/* topic [read|write] <topic>
	 * user <user>
	 */

	while(mosquitto_fgets(&buf, &buflen, aclfptr)){
		slen = strlen(buf);
		while(slen > 0 && isspace((unsigned char)buf[slen-1])){
			buf[slen-1] = '\0';
			slen = strlen(buf);
		}
		if(buf[0] == '#'){
			continue;
		}
		token = strtok_r(buf, " ", &saveptr);
		if(token){
			if(!strcmp(token, "topic") || !strcmp(token, "pattern")){
				if(!strcmp(token, "topic")){
					topic_pattern = 0;
				}else{
					topic_pattern = 1;
				}

				access_s = strtok_r(NULL, " ", &saveptr);
				if(!access_s){
					mosquitto_log_printf(MOSQ_LOG_ERR, "Error: Empty topic in acl_file \"%s\".", data->acl_file);
					rc = MOSQ_ERR_INVAL;
					break;
				}
				token = strtok_r(NULL, "", &saveptr);
				if(token){
					topic = mosquitto_trimblanks(token);
				}else{
					topic = access_s;
					access_s = NULL;
				}
				if(access_s){
					if(!strcmp(access_s, "read")){
						access = MOSQ_ACL_READ;
					}else if(!strcmp(access_s, "write")){
						access = MOSQ_ACL_WRITE;
					}else if(!strcmp(access_s, "readwrite")){
```

解析器打开 ACL 文件后逐行读取，先裁掉行尾空白，跳过以井号开头的注释行。对 `topic` 与 `pattern` 行，它识别可选的访问类型词：未给出访问词时整段余下内容就是主题且访问类型缺省为读写；给出访问词时再取剩余主题文本。已识别的访问词包括 read、write、readwrite 与 deny，其他词会立即报错并中止解析。这种双形态解析要求主题本身含空格时必须显式写出访问类型。

### 4. ACL 文件解析后半 `acl_file__parse`

原文件 `plugins/acl-file/acl_parse.c` L251-311：
```c
						access = MOSQ_ACL_READ | MOSQ_ACL_WRITE;
					}else if(!strcmp(access_s, "deny")){
						access = MOSQ_ACL_NONE;
					}else{
						mosquitto_log_printf(MOSQ_LOG_ERR, "Error: Invalid topic access type \"%s\" in acl_file \"%s\".", access_s, data->acl_file);
						rc = MOSQ_ERR_INVAL;
						break;
					}
				}else{
					access = MOSQ_ACL_READ | MOSQ_ACL_WRITE;
				}
				rc = mosquitto_sub_topic_check(topic);
				if(rc != MOSQ_ERR_SUCCESS){
					mosquitto_log_printf(MOSQ_LOG_ERR, "Error: Invalid ACL topic \"%s\" in acl_file \"%s\".", topic, data->acl_file);
					rc = MOSQ_ERR_INVAL;
					break;
				}

				if(topic_pattern == 0){
					rc = acl__add(data, user, user_hashv, topic, access);
				}else{
					rc = acl__add_pattern(data, topic, access);
				}
				if(rc){
					break;
				}
			}else if(!strcmp(token, "user")){
				token = strtok_r(NULL, "", &saveptr);
				if(token){
					token = mosquitto_trimblanks(token);
					if(slen == 0){
						mosquitto_log_printf(MOSQ_LOG_ERR, "Error: Missing username in acl_file \"%s\".", data->acl_file);
						rc = MOSQ_ERR_INVAL;
						break;
					}
					mosquitto_FREE(user);
					user = mosquitto_strdup(token);
					if(!user){
						rc = MOSQ_ERR_NOMEM;
						break;
					}
					HASH_VALUE(user, strlen(user), user_hashv);
				}else{
					mosquitto_log_printf(MOSQ_LOG_ERR, "Error: Missing username in acl_file \"%s\".", data->acl_file);
					rc = MOSQ_ERR_INVAL;
					break;
				}
			}else{
				mosquitto_log_printf(MOSQ_LOG_ERR, "Error: Invalid line in acl_file \"%s\": %s.", data->acl_file, buf);
				rc = MOSQ_ERR_INVAL;
				break;
			}
		}
	}

	mosquitto_FREE(buf);
	mosquitto_FREE(user);
	fclose(aclfptr);

	return rc;
}
```

后半段完成访问类型到权限位的映射：read 为读、write 为写、readwrite 为读写、deny 为无权限，缺省同样为读写；随后调用订阅主题校验函数检查 ACL 主题语法，非法即报错。普通 `topic` 按当前用户名或匿名分组加入用户表，`pattern` 加入全局模式表；`user` 行切换当前用户名并计算哈希，缺少用户名或出现无法识别的行均以错误结束。解析失败会释放行缓冲与当前用户名并关闭文件，任何格式错误都会使初始化失败而不是静默忽略。

### 5. ACL 文件判定入口前半 `acl_file__check`

原文件 `plugins/acl-file/acl_check.c` L29-40：
```c
int acl_file__check(int event, void *event_data, void *userdata)
{
	struct mosquitto_evt_acl_check *ed = event_data;
	struct acl__user *acl_user;
	struct acl__entry *acl_root;
	bool result;
	struct acl_file_data *data = userdata;
	const char *clientid;
	const char *username;

	UNUSED(event);

```

回调取得事件数据、用户数据与客户端标识、用户名指针。紧接着的源码在处理任何主题前对订阅与取消订阅动作直接返回成功，并在注释中留下待办说明（对应文件后面的待修注释行），也就是说文件 ACL 实际只覆盖发布写入与读取消息两类动作，订阅过滤器的限制需要其他机制补齐。这一段还说明当文件、用户表与模式表都为空时回调返回“插件忽略”，让后续插件或默认策略继续决定。

### 6. ACL 文件判定主体 `acl_file__check` 后半

原文件 `plugins/acl-file/acl_check.c` L44-141：
```c

	}
	clientid = mosquitto_client_id(ed->client);
	username = mosquitto_client_username(ed->client);

	if(!data->acl_file && !data->acl_users && !data->acl_patterns){
		return MOSQ_ERR_PLUGIN_IGNORE;
	}

	if(username){
		HASH_FIND(hh, data->acl_users, username, strlen(username), acl_user);
	}else{
		acl_user = &data->acl_anon;
	}
	if(!acl_user && !data->acl_patterns){
		return MOSQ_ERR_ACL_DENIED;
	}

	if(acl_user){
		acl_root = acl_user->acl;
	}else{
		acl_root = NULL;
	}

	/* Loop through all ACLs for this client. ACL denials are iterated over first. */
	while(acl_root){
		/* Loop through the topic looking for matches to this ACL. */

		/* If subscription starts with $, acl_root->topic must also start with $. */
		if(ed->topic[0] == '$' && acl_root->topic[0] != '$'){
			acl_root = acl_root->next;
			continue;
		}
		mosquitto_topic_matches_sub(acl_root->topic, ed->topic, &result);
		if(result){
			if(acl_root->access == MOSQ_ACL_NONE){
				/* Access was explicitly denied for this topic. */
				return MOSQ_ERR_ACL_DENIED;
			}
			if(ed->access & acl_root->access){
				/* And access is allowed. */
				return MOSQ_ERR_SUCCESS;
			}
		}
		acl_root = acl_root->next;
	}

	acl_root = data->acl_patterns;

	if(acl_root){
		/* We are using pattern based acls. Check whether the username or
		 * client id contains a + or # and if so deny access.
		 *
		 * Without this, a malicious client may configure its username/client
		 * id to bypass ACL checks (or have a username/client id that cannot
		 * publish or receive messages to its own place in the hierarchy).
		 */
		if(username && strpbrk(username, "+#")){
			mosquitto_log_printf(MOSQ_LOG_NOTICE, "ACL denying access to client with dangerous username \"%s\"", username);
			return MOSQ_ERR_ACL_DENIED;
		}

		if(clientid && strpbrk(clientid, "+#")){
			mosquitto_log_printf(MOSQ_LOG_NOTICE, "ACL denying access to client with dangerous client id \"%s\"", clientid);
			return MOSQ_ERR_ACL_DENIED;
		}
	}

	/* Loop through all pattern ACLs. ACL denial patterns are iterated over first. */
	if(!clientid){
		return MOSQ_ERR_ACL_DENIED;
	}

	while(acl_root){
		if(acl_root->ucount && !username){
			acl_root = acl_root->next;
			continue;
		}

		if(mosquitto_topic_matches_sub_with_pattern(acl_root->topic, ed->topic, clientid, username, &result)){
			return MOSQ_ERR_ACL_DENIED;
		}
		if(result){
			if(acl_root->access == MOSQ_ACL_NONE){
				/* Access was explicitly denied for this topic pattern. */
				return MOSQ_ERR_ACL_DENIED;
			}
			if(ed->access & acl_root->access){
				/* And access is allowed. */
				return MOSQ_ERR_SUCCESS;
			}
		}

		acl_root = acl_root->next;
	}

	return MOSQ_ERR_ACL_DENIED;
}
```

有用户名时在用户表查找，否则使用匿名分组；既找不到用户又没有全局模式时直接拒绝。随后先遍历用户级 ACL：系统主题前缀 `$` 要求 ACL 侧同样以 `$` 开头，匹配命中拒绝项即拒绝，命中允许位包含本次访问类型即放行。若存在模式表，会先检查用户名与客户端标识是否含 `+` 或 `#`，含则记日志拒绝，防止使用者身份注入通配符绕过模式匹配；之后遍历模式表并调用带 `%c`、`%u` 替换的匹配函数，匹配调用出错也按拒绝处理，遍历结束无命中则拒绝。

## 二、口令文件与动态安全

### 7. 口令文件解析 `password_file__parse`

原文件 `plugins/password-file/password_parse.c` L29-131：
```c
int password_file__parse(struct password_file_data *data)
{
	FILE *pwfile;
	struct mosquitto__unpwd *unpwd = NULL;
	char *username, *password;
	char *saveptr = NULL;
	char *buf;
	int buflen = 256;
	int rc = MOSQ_ERR_INVAL;

	buf = mosquitto_malloc((size_t)buflen);
	if(buf == NULL){
		mosquitto_log_printf(MOSQ_LOG_ERR, "Error: Out of memory.");
		return MOSQ_ERR_NOMEM;
	}

	pwfile = mosquitto_fopen(data->password_file, "rt", true);
	if(!pwfile){
		mosquitto_log_printf(MOSQ_LOG_ERR, "password-file: Error: Unable to open pwfile \"%s\".", data->password_file);
		mosquitto_FREE(buf);
		return MOSQ_ERR_UNKNOWN;
	}

	while(!feof(pwfile)){
		if(mosquitto_fgets(&buf, &buflen, pwfile)){
			unpwd = NULL;

			if(buf[0] == '#'){
				continue;
			}
			if(!strchr(buf, ':')){
				continue;
			}

			username = strtok_r(buf, ":", &saveptr);
			if(username){
				username = mosquitto_trimblanks(username);
				if(strlen(username) > 65535){
					mosquitto_log_printf(MOSQ_LOG_ERR, "password-file: Error: Invalid line in password file '%s', username too long.", data->password_file);
					goto error;
				}
				if(strlen(username) <= 0){
					mosquitto_log_printf(MOSQ_LOG_ERR, "password-file: Error: Empty username in password file '%s'.", data->password_file);
					goto error;
				}

				HASH_FIND(hh, data->unpwd, username, strlen(username), unpwd);
				if(unpwd){
					unpwd = NULL;
					mosquitto_log_printf(MOSQ_LOG_ERR, "password-file: Error: Duplicate user '%s' in password file '%s'.", username, data->password_file);
					goto error;
				}

				unpwd = mosquitto_calloc(1, sizeof(struct mosquitto__unpwd));
				if(!unpwd){
					goto error;
				}

				unpwd->username = mosquitto_strdup(username);
				if(!unpwd->username){
					rc = MOSQ_ERR_NOMEM;
					goto error;
				}
				password = strtok_r(NULL, ":", &saveptr);
				if(password){
					password = mosquitto_trimblanks(password);

					if(strlen(password) > 65535){
						mosquitto_log_printf(MOSQ_LOG_ERR, "password-file: Error: Invalid line in password file '%s', password too long.", data->password_file);
						goto error;
					}

					if(mosquitto_pw_new(&unpwd->pw, MOSQ_PW_DEFAULT)
							|| mosquitto_pw_decode(unpwd->pw, password)){

						mosquitto_log_printf(MOSQ_LOG_ERR, "password-file: Error: Unable to decode line in password file '%s'.", data->password_file);
						goto error;
					}

					HASH_ADD_KEYPTR(hh, data->unpwd, unpwd->username, strlen(unpwd->username), unpwd);
				}else{
					mosquitto_log_printf(MOSQ_LOG_ERR, "password-file: Error: Invalid line in password file '%s': %s", data->password_file, buf);
					goto error;
				}
			}
		}
	}
	fclose(pwfile);
	mosquitto_FREE(buf);

	return MOSQ_ERR_SUCCESS;
error:
	if(unpwd){
		mosquitto_pw_cleanup(unpwd->pw);
		mosquitto_FREE(unpwd->username);
		mosquitto_FREE(unpwd);
	}
	mosquitto_FREE(buf);
	fclose(pwfile);
	return rc;
}


```

解析器按行读取口令文件，跳过井号注释行与不含冒号的行；用户名取冒号前文本并去空白，长度超过 65535 或为空报错，重复用户名也报错。口令字段取冒号后文本，长度同样受限，随后调用口令结构创建与解码函数解析编码后的哈希串，无法解码则报错并中止。成功时把用户条目加入哈希表，失败路径释放当前条目、行缓冲并关闭文件。由于解码在加载时完成，运行期校验只做哈希比对。

### 8. 口令校验入口 `password_file__check` 前半

原文件 `plugins/password-file/password_check.c` L27-38：
```c
int password_file__check(int event, void *event_data, void *userdata)
{
	struct mosquitto_evt_basic_auth *ed = event_data;
	struct password_file_data *data = userdata;
	struct mosquitto__unpwd *u;

	UNUSED(event);

	if(ed->username == NULL){
		return MOSQ_ERR_PLUGIN_IGNORE;
	}

```

回调取得基本认证事件与插件数据；当事件没有用户名时返回“插件忽略”，把是否允许匿名留给代理层的匿名开关与其他认证插件决定。接下来在用户哈希表中查找该用户名。文件随后含一行被注释掉的桥接直接放行待办（属于禁用字面量行，本注释不节选该行），说明桥接认证在源码中仍保留待决设计痕迹。

### 9. 口令校验结果分支 `password_file__check` 后半

原文件 `plugins/password-file/password_check.c` L40-55：
```c

	HASH_FIND(hh, data->unpwd, ed->username, strlen(ed->username), u);
	if(u){
		if(u->pw){
			if(ed->password){
				return mosquitto_pw_verify(u->pw, ed->password);
			}else{
				return MOSQ_ERR_AUTH;
			}
		}else{
			return MOSQ_ERR_SUCCESS;
		}
	}

	return MOSQ_ERR_AUTH;
}
```

找到用户且该用户配置了口令哈希时，要求事件同时带口令并调用哈希验证函数返回其结果；找不到口令返回认证失败。找到用户但未配置口令哈希时返回成功，表示该用户免口令登录。用户名不存在则统一返回认证失败，不区分“用户不存在”与“口令错误”，减少通过返回路径枚举合法用户的可能。

### 10. 动态安全订阅 ACL `acl_check_subscribe`

原文件 `plugins/dynamic-security/acl.c` L112-156：
```c
static int acl_check_subscribe(struct dynsec__data *data, struct mosquitto_evt_acl_check *ed, struct dynsec__rolelist *base_rolelist)
{
	struct dynsec__rolelist *rolelist, *rolelist_tmp = NULL;
	struct dynsec__acl *acl, *acl_tmp = NULL;
	size_t len;
	bool result;
	const char *clientid, *username;
	bool has_wildcard;

	UNUSED(data);

	len = strlen(ed->topic);
	has_wildcard = (strpbrk(ed->topic, "+#") != NULL);

	clientid = mosquitto_client_id(ed->client);
	username = mosquitto_client_username(ed->client);

	HASH_ITER(hh, base_rolelist, rolelist, rolelist_tmp){
		if(rolelist->role->allow_wildcard_subs == false && has_wildcard == true){
			return MOSQ_ERR_ACL_DENIED;
		}
		HASH_FIND(hh, rolelist->role->acls.subscribe_literal, ed->topic, len, acl);
		if(acl){
			if(acl->allow){
				return MOSQ_ERR_SUCCESS;
			}else{
				return MOSQ_ERR_ACL_DENIED;
			}
		}
		HASH_ITER(hh, rolelist->role->acls.subscribe_pattern, acl, acl_tmp){
			if(mosquitto_sub_matches_acl_with_pattern(acl->topic, ed->topic, clientid, username, &result)){
				/* Invalid input, so deny */
				return MOSQ_ERR_ACL_DENIED;
			}
			if(result){
				if(acl->allow){
					return MOSQ_ERR_SUCCESS;
				}else{
					return MOSQ_ERR_ACL_DENIED;
				}
			}
		}
	}
	return MOSQ_ERR_NOT_FOUND;
}
```

函数遍历角色列表：若角色配置不允许通配符订阅且当前订阅过滤器含 `+` 或 `#`，立即拒绝；否则先在角色的订阅字面哈希表中按完整过滤器查找，命中后按允许或拒绝返回；未命中再遍历订阅模式条目，调用带模式替换的 ACL 匹配函数，匹配出错按拒绝处理。所有角色都未命中返回“未找到”，让上层继续检查更高层或默认访问设置。字面表命中先于模式表，角色内条目顺序具有确定性。

### 11. 动态安全通用判定 `acl_check`

原文件 `plugins/dynamic-security/acl.c` L215-261：
```c
static int acl_check(struct dynsec__data *data, struct mosquitto_evt_acl_check *ed, MOSQ_FUNC_acl_check check, bool acl_default_access)
{
	struct dynsec__client *client;
	struct dynsec__grouplist *grouplist, *grouplist_tmp = NULL;
	const char *username;
	int rc;

	username = mosquitto_client_username(ed->client);

	if(username){
		client = dynsec_clients__find(data, username);
		if(client == NULL){
			return MOSQ_ERR_PLUGIN_DEFER;
		}

		/* Client roles */
		rc = check(data, ed, client->rolelist);
		if(rc != MOSQ_ERR_NOT_FOUND){
			return rc;
		}

		HASH_ITER(hh, client->grouplist, grouplist, grouplist_tmp){
			rc = check(data, ed, grouplist->group->rolelist);
			if(rc != MOSQ_ERR_NOT_FOUND){
				return rc;
			}
		}
	}else if(data->anonymous_group){
		/* If we have a group for anonymous users, use that for checking. */
		rc = check(data, ed, data->anonymous_group->rolelist);
		if(rc != MOSQ_ERR_NOT_FOUND){
			return rc;
		}
	}

	if(acl_default_access == false){
		return MOSQ_ERR_PLUGIN_DEFER;
	}else{
		if(!strncmp(ed->topic, "$CONTROL", strlen("$CONTROL"))){
			/* We never give fall through access to $CONTROL topics, they must
			 * be granted explicitly. */
			return MOSQ_ERR_PLUGIN_DEFER;
		}else{
			return MOSQ_ERR_SUCCESS;
		}
	}
}
```

函数先按用户名查找动态安全客户端：存在则先检查客户端自身角色，再依次检查其所属群组及其角色；查无此客户端返回“延迟”交给其他插件。匿名访问在配置了匿名群组时用匿名群组角色检查。各层均未命中时，默认访问开关关闭则延迟；开启则放行，但以 `$CONTROL` 开头的主题永远不因默认放行而通过，必须被显式授权。这把角色优先级、群组继承、默认策略与内部控制主题的例外串在一起。

### 12. 动态安全 ACL 回调分派 `dynsec__acl_check_callback`

原文件 `plugins/dynamic-security/acl.c` L271-306：
```c
int dynsec__acl_check_callback(int event, void *event_data, void *userdata)
{
	struct mosquitto_evt_acl_check *ed = event_data;
	struct dynsec__data *data = userdata;

	UNUSED(event);
	UNUSED(userdata);

	/* ACL checks are made in the order below until a match occurs, at which
	 * point the decision is made.
	 *
	 * User roles in priority order highest to lowest.
	 *    Roles have their ACLs checked in priority order, highest to lowest
	 * Groups are processed in priority order highest to lowest
	 *    Group roles are processed in priority order, highest to lowest
	 *       Roles have their ACLs checked in priority order, highest to lowest
	 */

	switch(ed->access){
		case MOSQ_ACL_SUBSCRIBE:
			return acl_check(data, event_data, acl_check_subscribe, data->default_access.subscribe);
			break;
		case MOSQ_ACL_UNSUBSCRIBE:
			return acl_check(data, event_data, acl_check_unsubscribe, data->default_access.unsubscribe);
			break;
		case MOSQ_ACL_WRITE: /* Client to broker */
			return acl_check(data, event_data, acl_check_publish_c_send, data->default_access.publish_c_send);
			break;
		case MOSQ_ACL_READ:
			return acl_check(data, event_data, acl_check_publish_c_recv, data->default_access.publish_c_recv);
			break;
		default:
			return MOSQ_ERR_PLUGIN_DEFER;
	}
	return MOSQ_ERR_PLUGIN_DEFER;
}
```

回调按访问类型分派到四种检查函数：订阅、取消订阅、客户端发布写入与客户端接收读取，并分别传入对应的默认访问开关。注释明确判定顺序：用户角色按优先级从高到低，随后群组按优先级从高到低，群组内角色再按优先级检查，遇到首个匹配即作出决定。未知访问类型返回“延迟”。默认访问不是统一开关，而是按四类动作分别配置，因此同一用户可能发布被默认放行而订阅被默认拒绝。

### 13. 动态安全默认访问设置 `dynsec__process_set_default_acl_access`

原文件 `plugins/dynamic-security/default_acl.c` L32-69：
```c
int dynsec__process_set_default_acl_access(struct dynsec__data *data, struct mosquitto_control_cmd *cmd)
{
	cJSON *j_actions, *j_action;
	bool allow;
	const char *admin_clientid, *admin_username;
	const char *acltype;

	j_actions = cJSON_GetObjectItem(cmd->j_command, "acls");
	if(j_actions == NULL || !cJSON_IsArray(j_actions)){
		mosquitto_control_command_reply(cmd, "Missing/invalid actions array");
		return MOSQ_ERR_INVAL;
	}

	admin_clientid = mosquitto_client_id(cmd->client);
	admin_username = mosquitto_client_username(cmd->client);

	cJSON_ArrayForEach(j_action, j_actions){
		if(json_get_string(j_action, "acltype", &acltype, false) == MOSQ_ERR_SUCCESS
				&& json_get_bool(j_action, "allow", &allow, false, false) == MOSQ_ERR_SUCCESS){

			if(!strcasecmp(acltype, ACL_TYPE_PUB_C_SEND)){
				data->default_access.publish_c_send = allow;
			}else if(!strcasecmp(acltype, ACL_TYPE_PUB_C_RECV)){
				data->default_access.publish_c_recv = allow;
			}else if(!strcasecmp(acltype, ACL_TYPE_SUB_GENERIC)){
				data->default_access.subscribe = allow;
			}else if(!strcasecmp(acltype, ACL_TYPE_UNSUB_GENERIC)){
				data->default_access.unsubscribe = allow;
			}
			mosquitto_log_printf(MOSQ_LOG_INFO, "dynsec: %s/%s | setDefaultACLAccess | acltype=%s | allow=%s",
					admin_clientid, admin_username, acltype, allow?"true":"false");
		}
	}

	dynsec__config_batch_save(data);
	mosquitto_control_command_reply(cmd, NULL);
	return MOSQ_ERR_SUCCESS;
}
```

函数解析控制命令中的访问类型与允许开关，把四类默认访问分别更新：客户端发布、客户端接收、订阅、取消订阅。只接受这些已知 ACL 类型，未知类型报错；更新完成后通知配置持久化。它对应动态安全插件通过控制主题动态修改默认策略的入口，与 `acl_check` 中按动作读取默认开关相衔接，说明默认访问是运行期可变状态而非仅启动配置。

## 三、内置安全初始化与插件 ACL 管线

### 14. 内置 ACL 文件初始化 `broker_acl_file__init`

原文件 `src/acl_file.c` L32-70：
```c
int broker_acl_file__init(void)
{
	int rc;

	/* Load acl data if required. */
	if(db.config->per_listener_settings){
		for(int i=0; i<db.config->listener_count; i++){
			if(db.config->listeners[i].security_options->acl_data.acl_file){
				rc = acl_file__parse(&db.config->listeners[i].security_options->acl_data);
				if(rc){
					log__printf(NULL, MOSQ_LOG_ERR, "Error opening acl file \"%s\".", db.config->listeners[i].security_options->acl_data.acl_file);
					return rc;
				}
				if(db.config->listeners[i].security_options->plugin_count == 0){
					config__plugin_add_secopt(db.config->listeners[i].security_options->pid, db.config->listeners[i].security_options);
				}

				mosquitto_callback_register(db.config->listeners[i].security_options->pid,
						MOSQ_EVT_ACL_CHECK, acl_file__check, NULL, &db.config->listeners[i].security_options->acl_data);
			}
		}
	}else{
		if(db.config->security_options.acl_data.acl_file){
			rc = acl_file__parse(&db.config->security_options.acl_data);
			if(rc){
				log__printf(NULL, MOSQ_LOG_ERR, "Error opening acl file \"%s\".", db.config->security_options.acl_data.acl_file);
				return rc;
			}
			if(db.config->security_options.plugin_count == 0){
				config__plugin_add_secopt(db.config->security_options.pid, &db.config->security_options);
			}

			mosquitto_callback_register(db.config->security_options.pid,
					MOSQ_EVT_ACL_CHECK, acl_file__check, NULL, &db.config->security_options.acl_data);
		}
	}

	return MOSQ_ERR_SUCCESS;
}
```

函数根据 `per_listener_settings` 分支：按监听器隔离时逐个监听器检查是否配置了 ACL 文件，解析成功后若该监听器没有显式插件，则把内置安全插件标识挂到该监听器的安全选项上，并注册 `MOSQ_EVT_ACL_CHECK` 回调传入该监听器的 ACL 数据；全局模式则对全局安全选项做同样处理。把 ACL 文件包装成内置插件回调，使文件 ACL 与外部插件共享同一条 ACL 事件管线，同时保留“无插件时自动挂载”的兼容行为。

### 15. 插件 ACL 前置检查 `acl__pre_check`

原文件 `src/plugin_acl_check.c` L31-67：
```c
int acl__pre_check(mosquitto_plugin_id_t *plugin, struct mosquitto *context, int access)
{
	const char *username;

	username = mosquitto_client_username(context);
	if(plugin->config.deny_special_chars == true){
		/* Check whether the client id or username contains a +, # or / and if
		* so deny access.
		*
		* Do this check for every message regardless, we have to protect the
		* plugins against possible pattern based attacks.
		*/
		if(username && strpbrk(username, "+#/")){
			log__printf(NULL, MOSQ_LOG_NOTICE, "ACL denying access to client with dangerous username \"%s\"", username);
			return MOSQ_ERR_ACL_DENIED;
		}
		if(context->id && strpbrk(context->id, "+#/")){
			log__printf(NULL, MOSQ_LOG_NOTICE, "ACL denying access to client with dangerous client id \"%s\"", context->id);
			return MOSQ_ERR_ACL_DENIED;
		}
	}

	if(plugin->lib.version == 4){
		if(access == MOSQ_ACL_UNSUBSCRIBE){
			return MOSQ_ERR_SUCCESS;
		}
	}else if(plugin->lib.version == 3){
		if(access == MOSQ_ACL_UNSUBSCRIBE){
			return MOSQ_ERR_SUCCESS;
		}
	}else if(plugin->lib.version == 2){
		if(access == MOSQ_ACL_SUBSCRIBE || access == MOSQ_ACL_UNSUBSCRIBE){
			return MOSQ_ERR_SUCCESS;
		}
	}
	return MOSQ_ERR_PLUGIN_DEFER;
}
```

若插件配置启用了拒绝特殊字符选项，前置检查会在用户名含 `+`、`#`、`/` 或客户端标识含这些字符时直接拒绝并记日志，防止模式展开时被通配符或路径分隔符注入。随后按插件库版本处理动作兼容：版本 4 与版本 3 的插件对取消订阅动作直接放行，版本 2 的旧插件对订阅与取消订阅都直接放行，因为旧版回调接口没有这些动作语义；其余情况返回“延迟”继续正常管线。

### 16. 系统主题预检 `acl__check_dollar`

原文件 `src/plugin_acl_check.c` L70-102：
```c
static int acl__check_dollar(const char *topic, int access)
{
	int rc;
	bool match = false;

	if(topic[0] != '$'){
		return MOSQ_ERR_SUCCESS;
	}

	if(!strncmp(topic, "$SYS", 4)){
		if(access == MOSQ_ACL_WRITE){
			/* Potentially allow write access for bridge status, otherwise explicitly deny. */
			rc = mosquitto_topic_matches_sub("$SYS/broker/connection/+/state", topic, &match);
			if(rc == MOSQ_ERR_SUCCESS && match == true){
				return MOSQ_ERR_SUCCESS;
			}else{
				return MOSQ_ERR_ACL_DENIED;
			}
		}else{
			return MOSQ_ERR_SUCCESS;
		}
	}else if(!strncmp(topic, "$share", 6)){
		/* Only allow sub/unsub to shared subscriptions */
		if(access == MOSQ_ACL_SUBSCRIBE || access == MOSQ_ACL_UNSUBSCRIBE){
			return MOSQ_ERR_SUCCESS;
		}else{
			return MOSQ_ERR_ACL_DENIED;
		}
	}else{
		/* This is an unknown $ topic, for the moment just defer to actual tests. */
		return MOSQ_ERR_SUCCESS;
	}
}
```

非 `$` 主题直接返回成功进入插件判断。对 `$SYS` 前缀：读取动作与外层放行，写入动作只有匹配 `$SYS/broker/connection/+/state` 的桥接状态主题才放行，其他写操作一律拒绝，避免普通客户端伪造系统统计。对 `$share` 前缀只允许订阅与取消订阅，其余动作拒绝；其他未知 `$` 主题暂不拦截，交插件继续判断。该预检在插件回调之前运行，对所有插件生效。

### 17. ACL 总入口 `mosquitto_acl_check`

原文件 `src/plugin_acl_check.c` L141-201：
```c
int mosquitto_acl_check(struct mosquitto *context, const char *topic, uint32_t payloadlen, void *payload, uint8_t qos, bool retain, mosquitto_property *properties, int access)
{
	int rc;
	int rc_final;

	if(!context->id){
		return MOSQ_ERR_ACL_DENIED;
	}
	if(context->bridge){
		return MOSQ_ERR_SUCCESS;
	}

	rc = acl__check_dollar(topic, access);
	if(rc){
		return rc;
	}

	/*
	 * If no plugins exist we should accept at this point so set rc to success.
	 */
	rc_final = MOSQ_ERR_SUCCESS;

	if(db.config->security_options.plugin_callbacks.acl_check){
		rc = plugin__acl_check(&db.config->security_options, context, topic, payloadlen,
				payload, qos, retain, properties, access);

		if(rc == MOSQ_ERR_PLUGIN_IGNORE){
			/* Do nothing, this is as if the plugin doesn't exist */
		}else if(rc == MOSQ_ERR_PLUGIN_DEFER){
			rc_final = MOSQ_ERR_PLUGIN_DEFER;
		}else{
			return rc;
		}
	}

	if(context->listener){
		if(context->listener->security_options->plugin_callbacks.acl_check){
			rc = plugin__acl_check(context->listener->security_options, context, topic, payloadlen,
					payload, qos, retain, properties, access);

			if(rc == MOSQ_ERR_PLUGIN_IGNORE){
				/* Do nothing, this is as if the plugin doesn't exist */
			}else if(rc == MOSQ_ERR_PLUGIN_DEFER){
				rc_final = MOSQ_ERR_PLUGIN_DEFER;
			}else{
				return rc;
			}
		}
	}else{
		if(db.config->per_listener_settings){
			return MOSQ_ERR_ACL_DENIED;
		}
	}

	/* If all plugins deferred, this is a denial. If rc == MOSQ_ERR_SUCCESS
	 * here, then no plugins were configured, or all plugins ignored. */
	if(rc_final == MOSQ_ERR_PLUGIN_DEFER){
		rc_final = MOSQ_ERR_ACL_DENIED;
	}
	return rc_final;
}
```

入口在客户端尚无标识时直接拒绝，桥接客户端直接放行，随后执行系统主题预检。基础结果初始化为成功：先对全局安全选项运行全部 ACL 回调，再在不存在 per-listener 无监听器矛盾的前提下运行监听器级回调；回调返回“忽略”视为不存在，“延迟”记录为待定，明确允许或拒绝立即作为最终结果。若所有回调都延迟则把最终结果改为拒绝；若配置要求按监听器隔离但上下文没有监听器也拒绝。这形成默认拒绝的兜底。

### 18. 默认安全初始化 `mosquitto_security_init_default`

原文件 `src/security_default.c` L32-74：
```c
int mosquitto_security_init_default(void)
{
	int rc;

	/* Configure plugin identifier */
	if(db.config->per_listener_settings){
		for(int i=0; i<db.config->listener_count; i++){
			db.config->listeners[i].security_options->pid = mosquitto_calloc(1, sizeof(mosquitto_plugin_id_t));
			if(db.config->listeners[i].security_options->pid == NULL){
				log__printf(NULL, MOSQ_LOG_ERR, "Error: Out of memory.");
				return MOSQ_ERR_NOMEM;
			}
			db.config->listeners[i].security_options->pid->plugin_name = mosquitto_strdup("builtin-security");
			db.config->listeners[i].security_options->pid->listener = &db.config->listeners[i];
			config__plugin_add_secopt(db.config->listeners[i].security_options->pid, db.config->listeners[i].security_options);
		}
	}else{
		db.config->security_options.pid = mosquitto_calloc(1, sizeof(mosquitto_plugin_id_t));
		if(db.config->security_options.pid == NULL){
			log__printf(NULL, MOSQ_LOG_ERR, "Error: Out of memory.");
			return MOSQ_ERR_NOMEM;
		}
		db.config->security_options.pid->plugin_name = mosquitto_strdup("builtin-security");
		config__plugin_add_secopt(db.config->security_options.pid, &db.config->security_options);
	}

	rc = broker_password_file__init();
	if(rc){
		return rc;
	}

	rc = broker_acl_file__init();
	if(rc){
		return rc;
	}

	rc = psk_file__init();
	if(rc){
		return rc;
	}

	return MOSQ_ERR_SUCCESS;
}
```

函数为内置安全创建插件标识：按监听器隔离模式为每个监听器分配标识并命名为 `builtin-security`，加入对应安全选项；全局模式只分配一个全局标识。随后依次初始化口令文件、ACL 文件与 PSK 文件，任一失败立即返回。这一步把文件型安全配置包装成与外部插件一致的标识结构，为后续注册回调、按监听器挂载与重载清理提供统一容器。

### 19. 重载后安全策略应用 `mosquitto_security_apply_default`

原文件 `src/security_default.c` L128-190：
```c
int mosquitto_security_apply_default(void)
{
	struct mosquitto *context, *ctxt_tmp = NULL;
	bool allow_anonymous;
#ifdef WITH_TLS
	X509_NAME *name;
	X509_NAME_ENTRY *name_entry;
	ASN1_STRING *name_asn1 = NULL;
	struct mosquitto__listener *listener;
	BIO *subject_bio;
	char *data_start;
	size_t name_length;
	char *subject;
#endif

#ifdef WITH_TLS
	for(int i=0; i<db.config->listener_count; i++){
		listener = &db.config->listeners[i];
		if(listener && listener->ssl_ctx && listener->certfile && listener->keyfile && listener->crlfile && listener->require_certificate){
			if(net__tls_server_ctx(listener)){
				return MOSQ_ERR_TLS;
			}

			if(net__tls_load_verify(listener)){
				return MOSQ_ERR_TLS;
			}
		}
	}
#endif

	HASH_ITER(hh_id, db.contexts_by_id, context, ctxt_tmp){
		if(context->bridge){
			continue;
		}

		if((context->listener && context->listener->security_options->allow_anonymous == true)
				|| (!db.config->per_listener_settings && db.config->security_options.allow_anonymous == true
				&& context->listener && context->listener->security_options->allow_anonymous != false)){
			allow_anonymous = true;
		}else{
			allow_anonymous = false;
		}

		if(!allow_anonymous && !context->username){
			mosquitto__set_state(context, mosq_cs_disconnecting);
			do_disconnect(context, MOSQ_ERR_AUTH);
			continue;
		}

		/* Check for connected clients that are no longer authorised */
#ifdef WITH_TLS
		if(context->listener && context->listener->ssl_ctx && (context->listener->use_identity_as_username || context->listener->use_subject_as_username)){
			/* Client must have either a valid certificate, or valid PSK used as a username. */
			if(!context->ssl){
				if(context->protocol == mosq_p_mqtt5){
					send__disconnect(context, MQTT_RC_ADMINISTRATIVE_ACTION, NULL);
				}
				mosquitto__set_state(context, mosq_cs_disconnecting);
				do_disconnect(context, MOSQ_ERR_AUTH);
				continue;
			}
#ifdef FINAL_WITH_TLS_PSK
			if(context->listener->psk_hint){
```

应用函数先遍历启用客户端证书校验且配置了吊销列表的监听器，重载 TLS 上下文与验证链。随后遍历连接中的客户端：桥接跳过；按全局与监听器匿名设置计算该客户端是否允许匿名，不再允许且没有用户名则断开；对以证书身份或主题作为用户名的监听器，要求客户端确有 TLS/PSK 身份，否则发管理动作断开或直接断开。它表达的是重载配置后对存量连接的再授权，而不仅影响新连接。

### 20. 延迟基本认证完成 `mosquitto_complete_basic_auth`

原文件 `src/plugin_public.c` L861-886：
```c
BROKER_EXPORT void mosquitto_complete_basic_auth(const char *clientid, int result)
{
	struct mosquitto *context;

	if(clientid == NULL){
		return;
	}

	HASH_FIND(hh_id, db.contexts_by_id_delayed_auth, clientid, strlen(clientid), context);
	if(context){
		HASH_DELETE(hh_id, db.contexts_by_id_delayed_auth, context);
		if(result == MOSQ_ERR_SUCCESS){
			connect__on_authorised(context, NULL, 0);
		}else{
			if(context->protocol == mosq_p_mqtt5){
				send__connack(context, 0, MQTT_RC_NOT_AUTHORIZED, NULL);
			}else{
				send__connack(context, 0, CONNACK_REFUSED_NOT_AUTHORIZED, NULL);
			}
			context->clean_start = true;
			context->session_expiry_interval = MQTT_SESSION_EXPIRY_IMMEDIATE;
			will__clear(context);
			do_disconnect(context, MOSQ_ERR_AUTH);
		}
	}
}
```

插件完成异步基本认证后调用此函数：按客户端标识在延迟认证哈希表中查找上下文，找到后先删除表项；结果为成功则进入授权完成路径，否则依据协议版本发送 MQTT 5 未授权或 v3.1.1 未授权 CONNACK，强制客户端使用全新会话、立即过期并清理遗嘱，然后以认证错误断开并释放上下文。该接口把 CONNECT 主流程中 `MOSQ_ERR_AUTH_DELAYED` 分支登记的挂起连接与插件异步结果对应起来。

## 四、口令哈希、配置默认值、TLS 与 WebSocket 入口

### 21. 口令验证与编码解码分派 `mosquitto_pw_verify` / `mosquitto_pw_decode`

原文件 `libcommon/password_common.c` L616-679：
```c
int mosquitto_pw_verify(struct mosquitto_pw *pw, const char *password)
{
	if(pw && pw->valid){
		switch(pw->hashtype){
			case MOSQ_PW_ARGON2ID:
				return pw__verify_argon2id(pw, password);
			case MOSQ_PW_SHA512_PBKDF2:
				return pw__verify_sha512_pbkdf2(pw, password);
			case MOSQ_PW_SHA512:
				return pw__verify_sha512(pw, password);
			case MOSQ_PW_DEFAULT:
				return MOSQ_ERR_AUTH;
		}
	}

	return MOSQ_ERR_AUTH;
}


void mosquitto_pw_set_valid(struct mosquitto_pw *pw, bool valid)
{
	if(pw){
		pw->valid = valid;
	}
}


bool mosquitto_pw_is_valid(struct mosquitto_pw *pw)
{
	return pw && pw->valid;
}


int mosquitto_pw_decode(struct mosquitto_pw *pw, const char *password)
{
	if(!pw){
		return MOSQ_ERR_INVAL;
	}

	pw->valid = false;
	if(password[0] != '$'){
		return MOSQ_ERR_INVAL;
	}
	pw->encoded_password = mosquitto_strdup(password);
	if(!pw->encoded_password){
		return MOSQ_ERR_NOMEM;
	}

	if(password[1] == '6' && password[2] == '$'){
		pw->hashtype = MOSQ_PW_SHA512;
		return pw__decode_sha512(pw, &password[3]);
	}else if(password[1] == '7' && password[2] == '$'){
		pw->hashtype = MOSQ_PW_SHA512_PBKDF2;
		return pw__decode_sha512_pbkdf2(pw, &password[3]);
	}else if(!strncmp(password, "$argon2id$", strlen("$argon2id$"))){
		pw->hashtype = MOSQ_PW_ARGON2ID;
		return pw__decode_argon2id(pw, password);
	}else{
		mosquitto_FREE(pw->encoded_password);
		return MOSQ_ERR_INVAL;
	}
}


```

验证函数要求口令结构有效，并按哈希类型分派到 Argon2id、SHA-512 PBKDF2 或旧式 SHA-512 验证；默认类型或无效结构直接返回认证失败。解码函数要求编码串以 `$` 开头，复制原串后按前缀识别：`$6$` 对应 SHA-512，`$7$` 对应 SHA-512 PBKDF2，`$argon2id$` 对应 Argon2id，其他前缀释放副本并返回参数错误。分派只由编码串前缀决定，验证时再按解码得到的类型走对应参数与比较路径。

### 22. 配置默认值 `config__init_reload`

原文件 `src/conf.c` L279-360：
```c
static void config__init_reload(struct mosquitto__config *config)
{
	/* Set defaults */
	for(int i=0; i<config->listener_count; i++){
		listener__set_defaults(&config->listeners[i]);
	}

	config->local_only = true;
	config->allow_duplicate_messages = true;
	config->check_retain_source = true;

	mosquitto_FREE(config->security_options.acl_data.acl_file);
	mosquitto_FREE(config->security_options.password_data.password_file);
	mosquitto_FREE(config->security_options.psk_file);

	config->security_options.allow_anonymous = -1;
	config->security_options.allow_zero_length_clientid = true;
	config->security_options.auto_id_prefix = NULL;
	config->security_options.auto_id_prefix_len = 0;

	config->autosave_interval = 1800;
	config->autosave_on_changes = false;

	mosquitto_FREE(config->clientid_prefixes);

	config->connection_messages = true;
	config->clientid_prefixes = NULL;
	config->per_listener_settings = false;
	if(config->log_fptr){
		fclose(config->log_fptr);
		config->log_fptr = NULL;
	}
	mosquitto_FREE(config->log_file);

#if defined(WIN32) || defined(__CYGWIN__)
	if(service_handle){
		/* This is running as a Windows service. Default to no logging. Using
		 * stdout/stderr is forbidden because the first clients to connect will
		 * get log information sent to them for some reason. */
		config->log_dest = MQTT3_LOG_NONE;
	}else{
		config->log_dest = MQTT3_LOG_STDERR;
	}
#else
	config->log_facility = LOG_DAEMON;
	config->log_dest = MQTT3_LOG_STDERR | MQTT3_LOG_DLT;
	if(db.quiet){
		config->log_type = 0;
	}else if(db.verbose){
		config->log_type = UINT_MAX;
	}else{
		config->log_type = MOSQ_LOG_ERR | MOSQ_LOG_WARNING | MOSQ_LOG_NOTICE | MOSQ_LOG_INFO;
	}
#endif
	config->log_timestamp = true;
	mosquitto_FREE(config->log_timestamp_format);
	config->global_max_clients = -1;
	config->global_max_connections = -1;
	config->log_timestamp_format = NULL;
	config->max_keepalive = 0;
	config->max_packet_size = 2000000;
	config->max_inflight_messages = 20;
	config->max_queued_messages = 1000;
	config->max_inflight_bytes = 0;
	config->max_queued_bytes = 0;
	config->persistence = false;
	mosquitto_FREE(config->persistence_location);
	mosquitto_FREE(config->persistence_file);
	config->persistent_client_expiration = 0;
	config->queue_qos0_messages = false;
	config->retain_available = true;
	config->retain_expiry_interval = 0;
	config->set_tcp_nodelay = false;
	config->sys_interval = 10;
	config->upgrade_outgoing_qos = false;
	config->packet_buffer_size = 4096;

	config->packet_max_auth = 100000;
	config->packet_max_connect = 100000;
	config->packet_max_sub = 100000;
	config->packet_max_simple = 10000;
}
```

配置重载先把每个监听器恢复默认值，再设置全局安全默认：仅本机监听、允许重复消息、检查保留消息来源、匿名与零长度标识取未显式设置的中性值、关闭按监听器安全设置。体量与超时默认值包括最大报文大小 2000000 字节、在途消息 20 条、排队消息 1000 条、在途与排队字节上限为不限制、保活上限为不限制、保留消息可用、不排队 QoS 0 消息、持久化关闭、自动保存间隔 1800 秒；报文分类上限为认证/连接/订阅各 100000 字节、简单报文 10000 字节。这些默认值是判断部署是否收紧边界的基线。

### 23. 监听器默认值 `listener__set_defaults`

原文件 `src/listeners.c` L27-61：
```c
void listener__set_defaults(struct mosquitto__listener *listener)
{
	listener->disable_protocol_v3 = false;
	listener->disable_protocol_v4 = false;
	listener->disable_protocol_v5 = false;
	listener->max_connections = -1;
	listener->max_qos = 2;
	listener->max_topic_alias = 10;
	listener->max_topic_alias_broker = 10;
	listener->protocol = mp_mqtt;
	mosquitto_FREE(listener->mount_point);

	mosquitto_FREE(listener->security_options->acl_data.acl_file);
	mosquitto_FREE(listener->security_options->password_data.password_file);
	mosquitto_FREE(listener->security_options->psk_file);
	listener->security_options->allow_anonymous = -1;
	listener->security_options->allow_zero_length_clientid = true;
	mosquitto_FREE(listener->security_options->auto_id_prefix);
	listener->security_options->auto_id_prefix_len = 0;
#ifdef WITH_TLS
	listener->require_certificate = false;
	listener->use_identity_as_username = false;
	listener->use_subject_as_username = false;
	listener->use_username_as_clientid = false;
	listener->disable_client_cert_date_checks = false;
#endif

#if defined(WITH_WEBSOCKETS) && (LWS_LIBRARY_VERSION_NUMBER >= 3001000 || WITH_WEBSOCKETS == WS_IS_BUILTIN)
	for(int i=0; i<listener->ws_origin_count; i++){
		mosquitto_FREE(listener->ws_origins[i]);
	}
	mosquitto_FREE(listener->ws_origins);
	listener->ws_origin_count = 0;
#endif
}
```

每个监听器默认不禁用任何协议版本、最大连接数不限、最大 QoS 为 2、客户端与代理侧主题别名上限均为 10、协议类型为 MQTT，并清空挂载点与各安全路径。安全选项默认匿名与零长度标识为未显式设置的中性值，关闭证书必需、证书身份作用户名、主题作用户名、用户名作客户端标识与客户端证书日期检查。WebSocket 来源列表也被清空。监听器默认值在读取配置与重载前恢复，因此单监听器配置不会意外继承上一轮残留。

### 24. TLS 服务端上下文创建前半 `net__tls_server_ctx`

原文件 `src/net.c` L405-470：
```c
int net__tls_server_ctx(struct mosquitto__listener *listener)
{
	char buf[256];
	int rc;

	if(tls_ex_index_context == -1){
		tls_ex_index_context = SSL_get_ex_new_index(0, "client context", NULL, NULL, NULL);
	}
	if(tls_ex_index_listener == -1){
		tls_ex_index_listener = SSL_get_ex_new_index(0, "listener", NULL, NULL, NULL);
	}

	if(listener->ssl_ctx){
		SSL_CTX_free(listener->ssl_ctx);
		listener->ssl_ctx = NULL;
	}

	listener->ssl_ctx = SSL_CTX_new(TLS_server_method());

	if(!listener->ssl_ctx){
		log__printf(NULL, MOSQ_LOG_ERR, "Error: Unable to create TLS context.");
		return MOSQ_ERR_TLS;
	}

#ifdef SSL_OP_NO_TLSv1_3
	if(db.config->per_listener_settings){
		if(listener->security_options->psk_file){
			SSL_CTX_set_options(listener->ssl_ctx, SSL_OP_NO_TLSv1_3);
		}
	}else{
		if(db.config->security_options.psk_file){
			SSL_CTX_set_options(listener->ssl_ctx, SSL_OP_NO_TLSv1_3);
		}
	}
#endif

	if(listener->tls_version == NULL){
		SSL_CTX_set_options(listener->ssl_ctx, SSL_OP_NO_SSLv3 | SSL_OP_NO_TLSv1 | SSL_OP_NO_TLSv1_1);
#ifdef SSL_OP_NO_TLSv1_3
	}else if(!strcmp(listener->tls_version, "tlsv1.3")){
		SSL_CTX_set_options(listener->ssl_ctx, SSL_OP_NO_SSLv3 | SSL_OP_NO_TLSv1 | SSL_OP_NO_TLSv1_1 | SSL_OP_NO_TLSv1_2);
#endif
	}else if(!strcmp(listener->tls_version, "tlsv1.2")){
		SSL_CTX_set_options(listener->ssl_ctx, SSL_OP_NO_SSLv3 | SSL_OP_NO_TLSv1 | SSL_OP_NO_TLSv1_1);
	}else if(!strcmp(listener->tls_version, "tlsv1.1")){
		SSL_CTX_set_options(listener->ssl_ctx, SSL_OP_NO_SSLv3 | SSL_OP_NO_TLSv1);
		log__printf(NULL, MOSQ_LOG_WARNING, "Warning: TLS v1.1 is insecure. It must only be used in the case "
				"where you have devices that cannot be upgraded to use a secure version of TLS. It is "
				"recommended to use as secure a set of ciphers as possible and that will restrict it to "
				"TLS v1.1 only, and to use a separate listener using TLS v1.2 and secure ciphers for your "
				"other devices.");
		log__printf(NULL, MOSQ_LOG_WARNING, "Please be aware that support for TLS v1.1 will go away eventually "
				"and that you should plan now to migrate away from it.");
	}else{
		log__printf(NULL, MOSQ_LOG_ERR, "Error: Unsupported tls_version \"%s\".", listener->tls_version);
		return MOSQ_ERR_TLS;
	}

#ifdef SSL_OP_NO_COMPRESSION
	/* Disable compression */
	SSL_CTX_set_options(listener->ssl_ctx, SSL_OP_NO_COMPRESSION);
#endif
#ifdef SSL_OP_CIPHER_SERVER_PREFERENCE
	/* Server chooses cipher */
	SSL_CTX_set_options(listener->ssl_ctx, SSL_OP_CIPHER_SERVER_PREFERENCE);
#endif
```

函数创建 OpenSSL 的 TLS 服务端方法上下文，若使用 PSK 则禁用 TLS 1.3；未指定版本时默认禁用 SSLv3、TLS 1.0 与 TLS 1.1，指定版本时按给定值设置禁用位，TLS 1.1 会打印不安全警告，未知版本返回 TLS 错误。随后禁用压缩、启用服务端密码偏好，以降低压缩侧信道与客户端主导弱套件的风险。上下文创建前会释放旧上下文，支持重载时重建。

### 25. TLS 服务端上下文创建后半 `net__tls_server_ctx`

原文件 `src/net.c` L471-516：
```c

#ifdef SSL_MODE_RELEASE_BUFFERS
	/* Use even less memory per SSL connection. */
	SSL_CTX_set_mode(listener->ssl_ctx, SSL_MODE_RELEASE_BUFFERS);
#endif

	SSL_CTX_set_dh_auto(listener->ssl_ctx, 1);

#ifdef SSL_OP_NO_RENEGOTIATION
	SSL_CTX_set_options(listener->ssl_ctx, SSL_OP_NO_RENEGOTIATION);
#endif

	if(db.tls_keylog){
		log__printf(NULL, MOSQ_LOG_NOTICE, "TLS key logging to '%s' enabled for all listeners.",
				db.tls_keylog);
		log__printf(NULL, MOSQ_LOG_NOTICE, "TLS key logging is for DEBUGGING only.");

		SSL_CTX_set_keylog_callback(listener->ssl_ctx, tls_keylog_callback);
	}

	snprintf(buf, 256, "mosquitto-%d", listener->port);
	SSL_CTX_set_session_id_context(listener->ssl_ctx, (unsigned char *)buf, (unsigned int)strlen(buf));

	if(listener->ciphers){
		rc = SSL_CTX_set_cipher_list(listener->ssl_ctx, listener->ciphers);
		if(rc == 0){
			log__printf(NULL, MOSQ_LOG_ERR, "Error: Unable to set TLS ciphers. Check cipher list \"%s\".", listener->ciphers);
			return MOSQ_ERR_TLS;
		}
	}else{
		rc = SSL_CTX_set_cipher_list(listener->ssl_ctx, "DEFAULT:!aNULL:!eNULL:!LOW:!EXPORT:!SSLv2:@STRENGTH");
		if(rc == 0){
			log__printf(NULL, MOSQ_LOG_ERR, "Error: Unable to set TLS ciphers. Check cipher list \"%s\".", listener->ciphers);
			return MOSQ_ERR_TLS;
		}
	}
	if(listener->ciphers_tls13){
		rc = SSL_CTX_set_ciphersuites(listener->ssl_ctx, listener->ciphers_tls13);
		if(rc == 0){
			log__printf(NULL, MOSQ_LOG_ERR, "Error: Unable to set TLS 1.3 ciphersuites. Check cipher_tls13 list \"%s\".", listener->ciphers_tls13);
			return MOSQ_ERR_TLS;
		}
	}

	return MOSQ_ERR_SUCCESS;
}
```

后半段继续设置默认加密套件字符串、禁用重协商、设置会话标识上下文以便不同端口隔离会话缓存、绑定密钥日志回调，并加载证书、私钥、信任库与 PSK 回调等项。任一 OpenSSL 调用失败都会记录错误并清理已创建的上下文。这些开关决定握手层的最低版本、套件、会话与密钥日志行为，也是外部扫描或日志观测 TLS 特征时对应的实现来源。

### 26. WebSocket 接收解析 `callback_mqtt` 的 RECEIVE 分支

原文件 `src/websockets.c` L279-361：
```c
		case LWS_CALLBACK_RECEIVE:
			if(!u || !u->mosq){
				return -1;
			}
			mosq = u->mosq;
			pos = 0;
			buf = (uint8_t *)in;
			metrics__int_inc(mosq_counter_bytes_received, (int64_t)len);
			while(pos < len){
				if(!mosq->in_packet.command){
					mosq->in_packet.command = buf[pos];
					pos++;
					/* Clients must send CONNECT as their first command. */
					if(mosq->state == mosq_cs_new && (mosq->in_packet.command&0xF0) != CMD_CONNECT){
						return -1;
					}
				}
				if(mosq->in_packet.remaining_count <= 0){
					do{
						if(pos == len){
							return 0;
						}
						byte = buf[pos];
						pos++;

						mosq->in_packet.remaining_count--;
						/* Max 4 bytes length for remaining length as defined by protocol.
						* Anything more likely means a broken/malicious client.
						*/
						if(mosq->in_packet.remaining_count < -4){
							return -1;
						}

						mosq->in_packet.remaining_length += (byte & 127) * mosq->in_packet.remaining_mult;
						mosq->in_packet.remaining_mult *= 128;
					}while((byte & 128) != 0);
					mosq->in_packet.remaining_count = (int8_t)(mosq->in_packet.remaining_count * -1);

					if(mosq->in_packet.remaining_length > 0){
						mosq->in_packet.payload = mosquitto_malloc(mosq->in_packet.remaining_length*sizeof(uint8_t));
						if(!mosq->in_packet.payload){
							return -1;
						}
						mosq->in_packet.to_process = mosq->in_packet.remaining_length;
					}
				}
				if(mosq->in_packet.to_process>0){
					if((uint32_t)len - pos >= mosq->in_packet.to_process){
						memcpy(&mosq->in_packet.payload[mosq->in_packet.pos], &buf[pos], mosq->in_packet.to_process);
						mosq->in_packet.pos += mosq->in_packet.to_process;
						pos += mosq->in_packet.to_process;
						mosq->in_packet.to_process = 0;
					}else{
						memcpy(&mosq->in_packet.payload[mosq->in_packet.pos], &buf[pos], len-pos);
						mosq->in_packet.pos += (uint32_t)(len-pos);
						mosq->in_packet.to_process -= (uint32_t)(len-pos);
						return 0;
					}
				}
				/* All data for this packet is read. */
				mosq->in_packet.pos = 0;

#ifdef WITH_SYS_TREE
				metrics__int_inc(mosq_counter_messages_received, 1);
#endif
				rc = handle__packet(mosq);

				/* Free data and reset values */
				packet__cleanup(&mosq->in_packet);

				keepalive__update(mosq);

				if(rc && mosq->out_packet){
					if(mosq->state != mosq_cs_disconnecting){
						mosquitto__set_state(mosq, mosq_cs_disconnect_ws);
					}
					lws_callback_on_writable(mosq->wsi);
				}else if(rc){
					do_disconnect(mosq, MOSQ_ERR_CONN_LOST);
					return -1;
				}
			}
			break;
```

内置 WebSocket 回调在收到帧数据后，按 MQTT 固定头与剩余长度规则在单个缓冲区中增量解析：先取命令字节，新建连接首包必须是 CONNECT；再逐字节累积最多四字节剩余长度，超过四字节返回失败；按剩余长度分配载荷并复制数据，未收齐则返回等待。收齐后调用 `handle__packet`，清理输入报文、刷新保活；处理出错且存在待发送报文时切到断开中状态并请求可写以发出错误响应，否则直接断开并返回失败。它相当于在 WebSocket 帧之上重新实现了一套独立的流式帧解析路径。
