# 拆解注释 01：CLI 入口与文档载入校验

本注释围绕 OpenSCAP 1.4.6 的命令行分发、输入文档识别、Schema 与 Schematron 校验、XML 签名验证以及 XCCDF 会话准备，按执行顺序节选 28 处上游源码与手册片段并逐段说明。所有行号均对应固定提交 `af8cd99abf97f9f2c3b44378e144e88df634f56d`（标签 `1.4.6`）的仓库相对路径，代码块由构建脚本从 Git blob 原文按闭区间抽取。内容均为静态阅读，未安装、编译或执行 `oscap` 及其依赖，结论未经运行验证。

## 一、命令行入口、模块分发与退出码

### 1. 统一退出码定义

**节选位置：`utils/oscap-tool.h:72-84`**

```c
// standard oscap CLI exit statuses
enum oscap_exitcode {
    OSCAP_OK             =   0, // successful exit
    OSCAP_ERROR          =   1, // an error occurred
    OSCAP_FAIL           =   2, // a process (e.g. scan or validation) failed
    OSCAP_ERR_FETCH      =   1, // cold not fetch input file (same as error for now)
    OSCAP_BADARGS        = 100, // bad commandline arguments
    OSCAP_BADMODULE      = 101, // unrecognized module
    OSCAP_UNIMPL_MOD     = 110, // module functionality not implemented
    OSCAP_UNIMPL         = 111, // functionality not implemented
    // end of list
    OSCAP_EXITCODES_END_ = 120  // any code returned shall not be higher than this
};
```

`enum oscap_exitcode` 把 `oscap` 的返回码分成三层：`OSCAP_OK=0` 表示成功，`OSCAP_ERROR=1` 表示一般错误（`OSCAP_ERR_FETCH` 也映射到 1），`OSCAP_FAIL=2` 表示扫描或验证流程判定失败；100、101、110、111 分别对应参数错误、模块不存在、模块未实现和功能未实现。上限常量 `OSCAP_EXITCODES_END_=120` 只作为边界约束，并不直接返回。后续 XCCDF 评估把“存在失败规则结果”映射到 2，把手动校验失败也映射到 2，而底层调用失败多为 1，这是脚本判断扫描结论时的第一层语义。

### 2. 主函数与根选项解析

**节选位置：`utils/oscap.c:82-111`**

```c
int main(int argc, char **argv)
{
    oscap_init();
    int ret = oscap_module_process(&OSCAP_ROOT_MODULE, argc, argv);
    oscap_cleanup();
    return ret;
}

bool getopt_root(int argc, char **argv, struct oscap_action *action)
{
	while (1) {
		static struct option long_options[] = {
			{"quiet", 0, 0, 'q'},
			{"version", 0, 0, 'V'},
			{0, 0, 0, 0}
		};

		int c = getopt_long(argc, argv, "+qV", long_options, NULL);
		if (c == -1) break;

		switch (c) {
		case 'q':
			printf("Warning: '-q' is obsoleted option, please use '#oscap ... >/dev/null 2>&1' instead\n");
		break;
		case 'V': action->module = &OSCAP_VERSION_MODULE; break;
        case '?': return oscap_module_usage(action->module, stderr, NULL);
		}
	}
    return true;
}
```

`main` 只做三件事：调用 `oscap_init()` 初始化全局状态，把参数交给 `oscap_module_process(&OSCAP_ROOT_MODULE, argc, argv)` 完成多级模块分发，再调用 `oscap_cleanup()` 并返回分发结果。根选项解析器 `getopt_root` 仅处理过时的 `-q`（提示改用重定向）和 `-V`（切换到隐藏的版本模块）；遇到未知选项立刻打印用法并返回，随后分发层会把错误转成 `OSCAP_BADARGS`。根模块本身没有执行函数，真正的动作由各子模块的 `func` 承担。

### 3. 环境变量注入的 OVAL 选项

**节选位置：`utils/oscap-tool.c:283-329`**

```c
static void getopt_parse_env(struct oscap_module *module, int *argc, char ***argv)
{
	int ofs, nargc, eargc;
	char *opt, *opts, *state, **nargv, **eargv;
	const char *delim = ",";

	if (!module->parent
	    || strcmp(module->parent->name, "oval"))
		return;

	opts = getenv("OSCAP_OVAL_COMMAND_OPTIONS");
	if (opts == NULL)
		return;

	/* parse the args supplied from the env var */
	eargv = NULL;
	eargc = 0;
	opts = strdup(opts);
	opt = oscap_strtok_r(opts, delim, &state);
	while (opt != NULL) {
		eargc++;
		void *new_eargv = realloc(eargv, eargc * sizeof(char *));
		if (new_eargv == NULL)
			goto exit;
		eargv = new_eargv;
		eargv[eargc - 1] = strdup(opt);
		opt = oscap_strtok_r(NULL, delim, &state);
	}

	nargc = *argc + eargc;
	nargv = malloc((nargc + 1) * sizeof(char *));
	/* copy main args up to the command name */
	for (ofs = 0; strcmp((*argv)[ofs], OSCAP_OVAL_MODULE.name); ofs++);
	ofs += 2;
	memcpy(nargv, *argv, ofs * sizeof(char *));
	/* copy env args */
	memcpy(nargv + ofs, eargv, eargc * sizeof(char *));
	/* copy rest of the main args */
	memcpy(nargv + ofs + eargc, *argv + ofs, (*argc - ofs) * sizeof(char *));
	nargv[nargc] = NULL;

	*argc = nargc;
	*argv = nargv;
exit:
	free(opts);
	free(eargv);
}
```

`getopt_parse_env` 只在当前模块的父模块名为 `oval` 时读取环境变量 `OSCAP_OVAL_COMMAND_OPTIONS`，按逗号切分后把额外参数插入到 `oval` 子命令之后、原始参数之前。它先复制从 `argv[0]` 到 `oval` 子命令名之后的位置，再拼接环境参数与剩余参数，并更新 `argc`、`argv`。这条路径会扩大实际生效的 OVAL 参数集合，也意味着包装脚本或环境中的 OVAL 选项可以影响收集、校验和远程资源行为，属于检测时应留意的配置放大面。

### 4. 多级模块分发主循环

**节选位置：`utils/oscap-tool.c:331-396`**

```c
int oscap_module_process(struct oscap_module *module, int argc, char **argv)
{
    assert(module != NULL);
    assert(argv != NULL);

    int ret = OSCAP_OK;
    struct oscap_action action;
    oscap_action_init(&action);
    optind = 0;

    while (module) {
        check_module(module);

        ++optind; // skip current module key index
        action.module = module; // update current module

	getopt_parse_env(module, &argc, &argv);

        switch (oscap_parse_common_opts(argc, argv, &action)) {
            case OPT_HELP: oscap_module_print_help(module, stdout); goto cleanup;
            case OPT_LISTMODS: oscap_print_submodules(module, stdout, "\n", false); goto cleanup;
            case OPT_LISTALLMODS: oscap_print_submodules(module, stdout, "\n", true); goto cleanup;
            case OPT_MODTREE: oscap_module_tree(module, stdout, 0); goto cleanup;
            default: break;
        }

        if (module->opt_parser) {
            if (!module->opt_parser(argc, argv, &action)) {
                ret = OSCAP_BADARGS;
                goto cleanup;
            }
            module = action.module; // module might have changed
        }

        if (module->func) {
			if (!check_verbose_options(&action)) {
				goto cleanup;
			}
			if (!oscap_set_verbose(action.verbosity_level, action.f_verbose_log)) {
				goto cleanup;
			}
            oscap_print_env_vars();
            ret = oscap_module_call(&action);
            goto cleanup;
        }
        else if (module->submodules) {
            struct oscap_module *old_mod = module;
            module = oscap_module_find(module->submodules, argv[optind]);
            if (module == NULL) {
                if (argv[optind] != NULL)
                    fprintf(stderr, "No such module: %s\n", argv[optind]);
                else oscap_module_usage(old_mod, stderr, NULL);
                ret = OSCAP_BADMODULE;
            }
        }
        else {
            fprintf(stderr, "Module %s does not do anything\n", module->name);
            ret = OSCAP_UNIMPL_MOD;
            goto cleanup;
        }
    }

cleanup:
    oscap_action_release(&action);
    return ret;
}
```

`oscap_module_process` 从 `OSCAP_ROOT_MODULE` 开始按 `module` 链逐级下沉：每次跳过当前模块占用的参数位置，解析通用选项（`--help`、模块列表、模块树），调用当前模块自己的 `opt_parser`，后者可以把 `action.module` 改成另一个模块；若模块有 `func`，则检查日志选项、设置冗长级别并调用 `oscap_module_call`；若只有 `submodules`，则用 `oscap_module_find` 匹配下一个子模块。未知子模块返回 `OSCAP_BADMODULE`，没有任何执行函数的模块返回 `OSCAP_UNIMPL_MOD`，选项解析失败返回 `OSCAP_BADARGS`。整个分发没有递归调用，而是依靠循环与模块指针推进。

### 5. 日志级别与日志文件组合约束

**节选位置：`utils/oscap-tool.c:407-420`**

```c
bool check_verbose_options(struct oscap_action *action)
{
	if (action->verbosity_level == NULL && action->f_verbose_log != NULL) {
		oscap_module_usage(action->module, stderr,
			"Verbosity level is not specified! Please provide --verbose VERBOSITY_LEVEL option together with --verbose-log-file.");
		return false;
	}
	if (action->verbosity_level != NULL && oscap_verbosity_level_from_cstr(action->verbosity_level) == -1) {
		oscap_module_usage(action->module, stderr,
			"Invalid verbosity level! Verbosity level must be one of: DEVEL, INFO, WARNING, ERROR.");
		return false;
	}
	return true;
}
```

`check_verbose_options` 要求 `--verbose-log-file` 必须与 `--verbose VERBOSITY_LEVEL` 同时出现，且级别只能取 `DEVEL`、`INFO`、`WARNING`、`ERROR` 之一。该检查在模块真正执行前进行，校验失败时打印用法并返回 `false`，分发层随即结束并返回先前的 `ret`（通常仍为 `OSCAP_OK`），因此错误参数提示并不总是对应非零退出码，这一点与参数解析函数显式返回 `OSCAP_BADARGS` 的路径不同。

## 二、XCCDF、OVAL 与数据流子命令入口

### 6. XCCDF 评估的会话配置

**节选位置：`utils/oscap-xccdf.c:694-743`**

```c
int app_evaluate_xccdf(const struct oscap_action *action)
{
	struct xccdf_session *session = NULL;

	int result = OSCAP_ERROR;

	if (action->remediate && _system_is_in_bootc_mode()) {
		fprintf(stderr,
			"Detected running Image Mode operating system. OpenSCAP can't "
			"perform remediation of this system because majority of the "
			"system is read-only. Please apply remediation during bootable "
			"container image build using 'oscap-im' instead.\n");
		return result;
	}

#if defined(HAVE_SYSLOG_H)
	int priority = LOG_NOTICE;

	/* syslog message */
	syslog(priority, "Evaluation started. Content: %s, Profile: %s.", action->f_xccdf, action->profile);
#endif
	session = xccdf_session_new(action->f_xccdf);
	if (session == NULL)
		goto cleanup;
	xccdf_session_set_validation(session, action->validate, getenv("OSCAP_FULL_VALIDATION") != NULL);
	xccdf_session_set_signature_validation(session, action->validate_signature);
	xccdf_session_set_signature_enforcement(session, action->enforce_signature);
	if (action->thin_results) {
		xccdf_session_set_thin_results(session, true);
		xccdf_session_set_without_sys_chars_export(session, true);
	}
	if (xccdf_session_is_sds(session)) {
		xccdf_session_set_datastream_id(session, action->f_datastream_id);
		xccdf_session_set_component_id(session, action->f_xccdf_id);
		xccdf_session_set_benchmark_id(session, action->f_benchmark_id);
	}
	xccdf_session_set_user_cpe(session, action->cpe);
	// The tailoring_file may be NULL but the tailoring file may have been
	// autonegotiated from the input file, we don't want to lose that.
	if (action->tailoring_file != NULL)
		xccdf_session_set_user_tailoring_file(session, action->tailoring_file);
	xccdf_session_set_user_tailoring_cid(session, action->tailoring_id);
	xccdf_session_configure_remote_resources(session, action->remote_resources, action->local_files, download_reporting_callback);
	xccdf_session_set_custom_oval_files(session, action->f_ovals);
	xccdf_session_set_product_cpe(session, OSCAP_PRODUCTNAME);
	struct oscap_string_iterator *it = oscap_stringlist_get_strings(action->rules);
	while (oscap_string_iterator_has_more(it)) {
		const char *rid = oscap_string_iterator_next(it);
		xccdf_session_add_rule(session, rid);
	}
```

`app_evaluate_xccdf` 首先在 bootc 模式下拦截 `--remediate`，因为镜像模式系统大部分只读，提示改用 `oscap-im`；随后创建 `xccdf_session`，把 `--skip-validation`、`OSCAP_FULL_VALIDATION`、签名校验与强制签名、`--thin-results`、数据流/组件/基准 ID、用户 CPE、tailoring 文件与 ID、远程资源与本地文件目录、自定义 OVAL、产品 CPE、规则与跳过规则都写入会话。`--reference` 必须包含冒号，否则直接报错退出。这里体现的是“所有选项先写入会话，载入阶段再统一消费”的组织方式。

### 7. XCCDF 评估、导出与返回码

**节选位置：`utils/oscap-xccdf.c:786-843`**

```c
	/* Perform evaluation */
	if (xccdf_session_evaluate(session) != 0)
		goto cleanup;

	xccdf_session_set_without_sys_chars_export(session, action->without_sys_chars);
	xccdf_session_set_oval_results_export(session, action->oval_results);
	xccdf_session_set_oval_variables_export(session, action->export_variables);
	xccdf_session_set_arf_export(session, action->f_results_arf);

	if (xccdf_session_export_oval(session) != 0)
		goto cleanup;
	else if (action->validate && getenv("OSCAP_FULL_VALIDATION") != NULL &&
		(action->oval_results == true || action->f_results_arf))
		fprintf(stdout, "OVAL Results are exported correctly.\n");

	xccdf_session_set_check_engine_plugins_results_export(session, action->check_engine_results);
	if (xccdf_session_export_check_engine_plugins(session) != 0)
		goto cleanup;

	if (action->remediate) {
		if (action->progress == PROGRESS_OPT_SPARSE) {
			// Don't pronounce phases in this mode
		} else if (action->progress == PROGRESS_OPT_FULL) {
			printf("---remediation\n");
		} else {
			printf("\n--- Starting Remediation ---\n\n");
		}
		xccdf_session_remediate(session);
	}

	/* Get the result from TestResult model and decide if end with error or with correct return code */
	int evaluation_result = xccdf_session_contains_fail_result(session) ? OSCAP_FAIL : OSCAP_OK;

	/* syslog message */
#if defined(HAVE_SYSLOG_H)
	syslog(priority, "Evaluation finished. Return code: %d, Base score %f.", evaluation_result, xccdf_session_get_base_score(session));
#endif

	xccdf_session_set_xccdf_export(session, action->f_results);
	xccdf_session_set_xccdf_stig_viewer_export(session, action->f_results_stig);
	xccdf_session_set_report_export(session, action->f_report);
	if (xccdf_session_export_all(session) != 0)
		goto cleanup;

	if (action->validate && getenv("OSCAP_FULL_VALIDATION") != NULL &&
		(action->f_results || action->f_report || action->f_results_arf || action->f_results_stig))
		fprintf(stdout, "XCCDF Results are exported correctly.\n");

	if (action->f_results_arf && getenv("OSCAP_FULL_VALIDATION") != NULL)
		fprintf(stdout, "Result data stream exported correctly.\n");

	result = evaluation_result;

cleanup:
	xccdf_session_free(session);
	oscap_print_error();
	return result;
}
```

会话载入后选择 profile，注册进度回调并调用 `xccdf_session_evaluate` 执行评估；接着按开关导出 OVAL 结果与变量、ARF、检查引擎结果，必要时执行修复，再设置 XCCDF 结果、STIG 视图与报告导出。最终返回码由 `xccdf_session_contains_fail_result(session) ? OSCAP_FAIL : OSCAP_OK` 决定，即使导出或修复中出现普通错误，也会先走 `goto cleanup` 返回初始的 `OSCAP_ERROR`。注意该函数会在结束时调用 `oscap_print_error()` 输出全局错误缓冲，便于调用方在日志中看到失败原因。

### 8. OVAL 评估选项集

**节选位置：`utils/oscap-oval.c:522-574`**

```c
bool getopt_oval_eval(int argc, char **argv, struct oscap_action *action)
{
	action->doctype = OSCAP_DOCUMENT_OVAL_DEFINITIONS;

	/* Command-options */
	struct option long_options[] = {
		{ "results", 	required_argument, NULL, OVAL_OPT_RESULT_FILE  },
		{ "report",  	required_argument, NULL, OVAL_OPT_REPORT_FILE  },
		{ "id",        	required_argument, NULL, OVAL_OPT_ID           },
		{ "variables",	required_argument, NULL, OVAL_OPT_VARIABLES    },
		{ "directives",	required_argument, NULL, OVAL_OPT_DIRECTIVES   },
		{ "without-syschar",	no_argument, &action->without_sys_chars, 1},
		{ "datastream-id",required_argument, NULL, OVAL_OPT_DATASTREAM_ID},
		{ "oval-id",    required_argument, NULL, OVAL_OPT_OVAL_ID},
		{ "skip-validation",	no_argument, &action->validate, 0 },
		{ "fetch-remote-resources", no_argument, &action->remote_resources, 1},
		{ "local-files", required_argument, NULL, OVAL_OPT_LOCAL_FILES},
		{ "verbose", required_argument, NULL, OVAL_OPT_VERBOSE},
		{ "verbose-log-file", required_argument, NULL, OVAL_OPT_VERBOSE_LOG_FILE},
		{ 0, 0, 0, 0 }
	};

	int c;
	while ((c = getopt_long(argc, argv, "o:", long_options, NULL)) != -1) {
		switch (c) {
		case OVAL_OPT_RESULT_FILE: action->f_results = optarg; break;
		case OVAL_OPT_REPORT_FILE: action->f_report  = optarg; break;
		case OVAL_OPT_ID: action->id = optarg; break;
		case OVAL_OPT_VARIABLES: action->f_variables = optarg; break;
		case OVAL_OPT_DIRECTIVES: action->f_directives = optarg; break;
		case OVAL_OPT_DATASTREAM_ID: action->f_datastream_id = optarg;	break;
		case OVAL_OPT_OVAL_ID: action->f_oval_id = optarg;	break;
		case OVAL_OPT_LOCAL_FILES:
			action->local_files = optarg;
			break;
		case OVAL_OPT_VERBOSE:
			action->verbosity_level = optarg;
			break;
		case OVAL_OPT_VERBOSE_LOG_FILE:
			action->f_verbose_log = optarg;
			break;
		case 0: break;
		default: return oscap_module_usage(action->module, stderr, NULL);
		}
	}

	/* We should have Definitions file here */
	if (optind >= argc)
		return oscap_module_usage(action->module, stderr, "Definitions file is not specified!");
	action->f_oval = argv[optind];

	return true;
}
```

`getopt_oval_eval` 把 OVAL 评估对外暴露的开关集中到 `struct oscap_action`：结果文件、报告、定义 ID、变量文件、directives、是否导出系统特征、数据流 ID 与 OVAL 组件 ID、是否跳过校验、是否拉取远程资源、本地文件目录、冗长级别和日志文件。默认 `f_results` 为 `-`（标准输出），`validate` 为 true；支持长选项缩写匹配与缺失参数诊断。这里可见 OVAL 既可以单独评估，也可以在数据流中按组件 ID 评估，两者共用同一套载入与导出入口。

### 9. 数据流 SDS 校验入口

**节选位置：`utils/oscap-ds.c:318-333`**

```c
int app_ds_sds_validate(const struct oscap_action *action) {
	int ret = OSCAP_ERROR;
	struct oscap_source *source = oscap_source_new_from_file(action->ds_action->file);
	if (oscap_source_validate(source, reporter, (void*) action) != 0) {
		goto cleanup;
	}

	ret = OSCAP_OK;

cleanup:
	oscap_print_error();

	free(action->ds_action);
	oscap_source_free(source);
	return ret;
}
```

`app_ds_sds_validate` 依据 `action->validate` 决定是否执行 Schema 校验，关闭校验时只载入文档，开启时调用 `oscap_source_validate`，并通过错误打印与返回码区分“校验失败”和“内部错误”。配合 `DS_SUBMODULES_NUM` 与子模块表看，这个文件还包含 split、compose、add 等命令的入口实现；校验命令只做文档结构验证，不触发评估，也不执行修复。

## 三、文档抽象、解析与版本识别

### 10. 文档来源与内部字段

**节选位置：`src/source/oscap_source.c:66-78`**

```c
struct oscap_source {
	oscap_document_type_t scap_type;                ///< Type of SCAP document (XCCDF, OVAL, ...)
	struct {
		oscap_source_type_t type;               ///< Internal type of the oscap_source
		char *version;                          ///< Version of the particular document type
		char *filepath;                         ///< Filepath (if originated from file)
		char *memory;                           ///< Memory buffer (if originated from memory)
		size_t memory_size;                     ///< Size of the memory buffer (if originated from memory)
	} origin;                                       ///
	struct {
		xmlDoc *doc;                            /// DOM
	} xml;
};
```

`struct oscap_source` 把一份 SCAP 文档抽象为类型、来源信息和 XML DOM 三部分：`scap_type` 是延迟识别的文档类型；`origin.type` 区分用户 XML 文件、用户内存和 XML DOM（数据流内组件常用），`version` 缓存版本，`filepath` 与 `memory/memory_size` 分别保存输入来源；`xml.doc` 保存解析后的 DOM。文件路径和内存可以同时存在，文件路径此时充当来源提示，后续读取优先使用内存。该结构是文件、内存和数据流内嵌组件能够共用同一套校验、签名、XSLT 接口的基础。

### 11. 可执行文件的 shebang 识别

**节选位置：`src/source/oscap_source.c:225-261`**

```c
static bool fd_file_is_executable(int fd)
{
	int fd_dup = dup(fd);
	if (fd_dup == -1) {
		return false;
	}
	lseek(fd_dup, 0, SEEK_SET);
	FILE* file = fdopen(fd_dup, "r");

	if (file == NULL) {
		// Cannot determine type of file we cannot open
		return false;
	}

	// Check SHEBANG
	// When we read after end of file, we get EOF (-1),
	// So we don't have to do any special check
	bool is_exec = true;
	if ( fgetc(file) != (int)'#' ) is_exec = false;
	if ( fgetc(file) != (int)'!' ) is_exec = false;

	fclose(file);
	lseek(fd, 0, SEEK_SET);
	return is_exec;
}

static bool memory_file_is_executable(const char* memory, const size_t size)
{
	if (size < 2){
		return false; // Cannot read SHEBANG
	}

	// Check that file in memory starts with SHEBANG
	if ( memory[0] != '#' ) return false;
	if ( memory[1] != '!' ) return false;
	return true;
}
```

两个辅助函数分别从文件描述符和内存缓冲区检查前两个字节是否为 `#!`：文件版本先 `dup` 并保留当前位置，读取后把原 fd 重置到开头；内存版本要求至少 2 字节。它们的作用不是直接执行文件，而是当 XML 解析失败时区分“普通非法 XML”和“SCE 脚本等可执行内容”，从而对后者跳过 XML 解析而不制造额外解析错误。这个判断只看 shebang，不检查可执行权限位，也不验证脚本内容。

### 12. 获取 XML DOM 的优先顺序与错误处理

**节选位置：`src/source/oscap_source.c:263-336`**

```c
xmlDoc *oscap_source_get_xmlDoc(struct oscap_source *source)
{
	// We check origin.memory first because even with it being non-NULL
	// filepath will be non-NULL, it will contain the filepath hint.
	struct oscap_string *xml_error_string = oscap_string_new();
	xmlSetGenericErrorFunc(xml_error_string, (xmlGenericErrorFunc)xmlErrorCb);

	if (source->xml.doc == NULL) {
		if (source->origin.memory != NULL) {
			if (bz2_memory_is_bzip(source->origin.memory, source->origin.memory_size)) {
#ifdef BZIP2_FOUND
				source->xml.doc = bz2_mem_read_doc(source->origin.memory, source->origin.memory_size);
#else
				oscap_seterr(OSCAP_EFAMILY_OSCAP, "Unable to unpack bz2 from buffer memory '%s'. Please compile OpenSCAP with bz2 support.", oscap_source_readable_origin(source));
#endif
			} else
			{
				source->xml.doc = xmlReadMemory(source->origin.memory, source->origin.memory_size, NULL, NULL, 0);
				if (source->xml.doc == NULL) {
					if (memory_file_is_executable(source->origin.memory, source->origin.memory_size)) {
						dI("oscap-source in memory was detected as executable file '%s'. Skipped XML parsing", oscap_source_readable_origin(source));
						oscap_string_clear(xml_error_string);
					} else {
						oscap_setxmlerr(xmlGetLastError());
						const char *error_msg = oscap_string_get_cstr(xml_error_string);
						oscap_seterr(OSCAP_EFAMILY_XML, "%sUnable to parse XML from user memory buffer", error_msg);
						oscap_string_clear(xml_error_string);
					}
				}
			}
		}
		else {
			int fd = open(source->origin.filepath, O_RDONLY);
			if ( fd == -1 ){
				source->xml.doc = NULL;
				oscap_seterr(OSCAP_EFAMILY_GLIBC, "Unable to open file: '%s'", oscap_source_readable_origin(source));
			} else {
				if (bz2_fd_is_bzip(fd)) {
#ifdef BZIP2_FOUND
					source->xml.doc = bz2_fd_read_doc(fd);
#else
					source->xml.doc = NULL;
					oscap_seterr(OSCAP_EFAMILY_OSCAP, "Unable to unpack bz2 file '%s'. Please compile OpenSCAP with bz2 support.", oscap_source_readable_origin(source));
#endif
				} else
				{
					source->xml.doc = xmlReadFd(fd, NULL, NULL, 0);
					if (source->xml.doc == NULL) {
						if (fd_file_is_executable(fd)) {
							dI("oscap-source file was detected as executable file '%s'. Skipped XML parsing", oscap_source_readable_origin(source));
							oscap_string_clear(xml_error_string);
						} else {
							oscap_setxmlerr(xmlGetLastError());
							const char *error_msg = oscap_string_get_cstr(xml_error_string);
							oscap_seterr(OSCAP_EFAMILY_XML, "%sUnable to parse XML at: '%s'", error_msg, oscap_source_readable_origin(source));
							oscap_string_clear(xml_error_string);
						}
					}
				}
				close(fd);
			}
		}
	}

	xmlSetGenericErrorFunc(stderr, NULL);

	if (!oscap_string_empty(xml_error_string)) {
		const char *error_msg = oscap_string_get_cstr(xml_error_string);
		oscap_seterr(OSCAP_EFAMILY_XML, "%sFound xml error.", error_msg);
	}

	oscap_string_free(xml_error_string);
	return source->xml.doc;
}
```

`oscap_source_get_xmlDoc` 在 `xml.doc` 为空时先走内存来源，再走文件来源：若内容以 bzip2 magic 开头，则在编译时启用 bz2 支持的情况下调用 `bz2_mem_read_doc` 或 `bz2_fd_read_doc`；否则用 `xmlReadMemory` 或 `xmlReadFd` 解析。解析失败时，如果来源被 `memory_file_is_executable` 或 `fd_file_is_executable` 判定为 shebang 内容，则只记录调试信息并清空 XML 错误字符串；否则把 libxml2 的错误回调内容与“无法解析”消息写入全局错误。函数最后在错误缓存非空时统一补写“Found xml error.”，并恢复 libxml2 的通用错误回调。bzip2 支持未编译时，对已识别为 bz2 的输入会报编译期能力缺失。

### 13. 文档版本识别分派

**节选位置：`src/source/oscap_source.c:385-432`**

```c
const char *oscap_source_get_schema_version(struct oscap_source *source)
{
	if (source->origin.version == NULL) {
		xmlTextReader *reader = oscap_source_get_xmlTextReader(source);
		if (reader == NULL) {
			return NULL;
		}
		switch (oscap_source_get_scap_type(source)) {
			case OSCAP_DOCUMENT_SDS:
				source->origin.version = ds_sds_detect_version(reader);
				break;
			case OSCAP_DOCUMENT_ARF:
				source->origin.version = oscap_strdup("1.1");
				break;
			case OSCAP_DOCUMENT_OVAL_DEFINITIONS:
			case OSCAP_DOCUMENT_OVAL_VARIABLES:
			case OSCAP_DOCUMENT_OVAL_DIRECTIVES:
			case OSCAP_DOCUMENT_OVAL_SYSCHAR:
			case OSCAP_DOCUMENT_OVAL_RESULTS:
				source->origin.version = oval_determine_document_schema_version_priv(
					reader, oscap_source_get_scap_type(source));
				break;
			case OSCAP_DOCUMENT_XCCDF:
			case OSCAP_DOCUMENT_XCCDF_TAILORING:
				source->origin.version = xccdf_detect_version_priv(reader);
				break;
			case OSCAP_DOCUMENT_CPE_DICTIONARY:
				source->origin.version = cpe_dict_detect_version_priv(reader);
				break;
			case OSCAP_DOCUMENT_CPE_LANGUAGE:
				source->origin.version = cpe_lang_model_detect_version_priv(reader);
				break;
			case OSCAP_DOCUMENT_SCE_RESULT:
				source->origin.version = oscap_strdup("1.0");
				break;
			case OSCAP_DOCUMENT_OCIL:
				source->origin.version = oscap_strdup("2.0");
				break;
			default:
				oscap_seterr(OSCAP_EFAMILY_OSCAP, "Could not determine origin.version for document %s: Unknown type: %s",
					oscap_source_readable_origin(source),
					oscap_document_type_to_string(oscap_source_get_scap_type(source)));
				break;
		}
		xmlFreeTextReader(reader);
	}
	return source->origin.version;
}
```

`oscap_source_get_schema_version` 以 `origin.version` 作为缓存，首次调用时获取 `xmlTextReader`，按 `scap_type` 分派：SDS 调 `ds_sds_detect_version`，ARF 固定为 `1.1`，五种 OVAL 文档调 `oval_determine_document_schema_version_priv`，XCCDF 与 Tailoring 调 `xccdf_detect_version_priv`，CPE 字典与语言分别调各自的检测函数，SCE 结果固定为 `1.0`，OCIL 固定为 `2.0`；未知类型写入错误并返回空。版本一旦识别便写回源对象，后续 Schema 查表直接复用。

### 14. 按根元素本地名判定文档类型

**节选位置：`src/source/doc_type.c:34-93`**

```c
int oscap_determine_document_type_reader(xmlTextReader *reader, oscap_document_type_t *doc_type)
{
        const char* elm_name = NULL;
        *doc_type = 0;

        /* find root element */
        while (xmlTextReaderRead(reader) == 1
               && xmlTextReaderNodeType(reader) != XML_READER_TYPE_ELEMENT);

        /* identify document type */
        elm_name = (const char *) xmlTextReaderConstLocalName(reader);
        if (!elm_name) {
                oscap_setxmlerr(xmlGetLastError());
                return -1;
        }
        else if (!strcmp("oval_definitions", elm_name)) {
                *doc_type = OSCAP_DOCUMENT_OVAL_DEFINITIONS;
        }
        else if (!strcmp("oval_directives", elm_name)) {
                *doc_type = OSCAP_DOCUMENT_OVAL_DIRECTIVES;
        }
        else if (!strcmp("oval_results", elm_name)) {
                *doc_type = OSCAP_DOCUMENT_OVAL_RESULTS;
        }
        else if (!strcmp("oval_system_characteristics", elm_name)) {
                *doc_type = OSCAP_DOCUMENT_OVAL_SYSCHAR;
        }
        else if (!strcmp("oval_variables", elm_name)) {
                *doc_type = OSCAP_DOCUMENT_OVAL_VARIABLES;
        }
	else if (oscap_streq("Benchmark", elm_name) || oscap_streq("TestResult", elm_name)) {
                *doc_type = OSCAP_DOCUMENT_XCCDF;
        }
		else if (!strcmp("Tailoring", elm_name)) {
			*doc_type = OSCAP_DOCUMENT_XCCDF_TAILORING;
		}
        else if (!strcmp("cpe-list", elm_name)) {
                *doc_type = OSCAP_DOCUMENT_CPE_DICTIONARY;
        }
        else if (!strcmp("platform-specification", elm_name)) {
                *doc_type = OSCAP_DOCUMENT_CPE_LANGUAGE;
        }
        else if (!strcmp("data-stream-collection", elm_name)) {
                *doc_type = OSCAP_DOCUMENT_SDS;
        }
        else if (!strcmp("asset-report-collection", elm_name)) {
                *doc_type = OSCAP_DOCUMENT_ARF;
	}
	else if (!strcmp("sce_results", elm_name)) {
                *doc_type = OSCAP_DOCUMENT_SCE_RESULT;
	} else if (!strcmp("ocil", elm_name)) {
		*doc_type = OSCAP_DOCUMENT_OCIL;
	} else {
                return -1;
        }

        dI("Identified document type: %s", elm_name);

        return 0;
}
```

`oscap_determine_document_type_reader` 先用 `xmlTextReaderRead` 找到首个元素节点，再取 `xmlTextReaderConstLocalName`（不包含命名空间前缀）与固定根元素名逐一比较：`oval_definitions`、`oval_directives`、`oval_results`、`oval_system_characteristics`、`oval_variables` 归入 OVAL 各子类型，`Benchmark` 与 `TestResult` 归入 XCCDF，`Tailoring` 单列，`cpe-list`、`platform-specification`、`data-stream-collection`、`asset-report-collection`、`sce_results`、`ocil` 各有对应枚举。无法匹配时返回 -1。由于只比较本地名，不同命名空间但同名的恶意或误写根元素也会被归到同一类型，随后仍需由 XSD 校验把关命名空间与结构。

## 四、Schema、Schematron 与 XML 签名校验

### 15. XSD 校验路径组装与结果归一

**节选位置：`src/source/validate.c:86-158`**

```c
static inline int oscap_validate_xml(struct oscap_source *source, const char *schemafile, xml_reporter reporter, void *arg)
{
	int result = -1;
	xmlSchemaParserCtxtPtr parser_ctxt = NULL;
	xmlSchemaPtr schema = NULL;
	xmlSchemaValidCtxtPtr ctxt = NULL;
	xmlDocPtr doc = NULL;

	struct ctxt context = { reporter, arg, (void*) oscap_source_readable_origin(source)};

	if (schemafile == NULL) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "'schemafile' == NULL");
		return -1;
	}

	char * schemapath = oscap_sprintf("%s%s%s", oscap_path_to_schemas(), "/", schemafile);
	if (access(schemapath, R_OK)) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Schema file '%s' not found in path '%s' when trying to validate '%s'",
				schemafile, oscap_path_to_schemas(), oscap_source_readable_origin(source));
		goto cleanup;
	}

	parser_ctxt = xmlSchemaNewParserCtxt(schemapath);
	if (parser_ctxt == NULL) {
		oscap_seterr(OSCAP_EFAMILY_XML, "Could not create parser context for validation");
		goto cleanup;
	}

	xmlSchemaSetParserStructuredErrors(parser_ctxt, (xmlStructuredErrorFunc) oscap_xml_validity_handler, &context);

	schema = xmlSchemaParse(parser_ctxt);
	if (schema == NULL) {
		oscap_seterr(OSCAP_EFAMILY_XML, "Could not parse XML schema");
		goto cleanup;
	}

	ctxt = xmlSchemaNewValidCtxt(schema);
	if (ctxt == NULL) {
		oscap_seterr(OSCAP_EFAMILY_XML, "Could not create validation context");
		goto cleanup;
	}

	xmlSchemaSetValidStructuredErrors(ctxt, (xmlStructuredErrorFunc) oscap_xml_validity_handler, &context);

	doc = oscap_source_get_xmlDoc(source);
	if (!doc)
		goto cleanup;

	result = xmlSchemaValidateDoc(ctxt, doc);

	/*
	 * xmlSchemaValidateFile() returns "-1" if document is not well formed
	 * thefore we ignore libxml internal errors here and map return code to
	 * either pass or fail.
	 */
	if (result != 0)
		result = 1;
	/* This would be nicer
	 * if (result ==  -1)
	 *	oscap_setxmlerr(xmlGetLastError());
	*/

cleanup:
	if (ctxt)
		xmlSchemaFreeValidCtxt(ctxt);
	if (schema)
		xmlSchemaFree(schema);
	if (parser_ctxt)
		xmlSchemaFreeParserCtxt(parser_ctxt);
	free(schemapath);

	return result;
}
```

`oscap_validate_xml` 把 `oscap_path_to_schemas()`、斜杠与 schema 相对路径拼成完整路径，先检查可读性，再构造 libxml2 的 `xmlSchemaParserCtxt` 与 `xmlSchemaValidCtxt`，注册结构错误处理器；取得文档 DOM 后调用 `xmlSchemaValidateDoc`。无论底层返回 -1（例如文档非良构）还是其他非零值，最终都归一为 1，成功为 0，内部错误（如 schema 文件缺失、DOM 不可得）返回 -1。`cleanup` 统一释放验证上下文、schema、解析上下文和路径缓冲区。这种三段式结果（0/1/-1）决定调用方如何区分“内容不合规”与“无法校验”。

### 16. Schema 映射表中的可见细节

**节选位置：`src/source/validate.c:214-240`**

```c
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.3",	"oval/5.3/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.4",	"oval/5.4/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.5",	"oval/5.5/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.6",	"oval/5.6/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.7",	"oval/5.7/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.8",	"oval/5.8/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.9",	"oval/5.9/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.10",	"oval/5.10/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.10.1","oval/5.10.1/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.11", "oval/5.10.1/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.11.1", "oval/5.11.1/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.11.2", "oval/5.11.2/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_OVAL_VARIABLES,		"5.11.3", "oval/5.11.3/oval-variables-schema.xsd"},
	{OSCAP_DOCUMENT_SCE_RESULT,		"1.0",	"sce/1.0/sce-result-schema.xsd"},
	{OSCAP_DOCUMENT_XCCDF,			"1.2",	"xccdf/1.2/xccdf_1.2.xsd"},
	{OSCAP_DOCUMENT_XCCDF,			"1.1",	"xccdf/1.1/xccdf-schema.xsd"},
	{OSCAP_DOCUMENT_XCCDF_TAILORING,	"1.2",	"xccdf/1.2/xccdf_1.2.xsd"},
	{OSCAP_DOCUMENT_XCCDF_TAILORING,	"1.1",	"xccdf/1.1-tailoring/xccdf-1.1-tailoring.xsd"}, // unofficial openscap extension!
	{OSCAP_DOCUMENT_SDS,                "1.2",  "sds/1.2/scap-source-data-stream_1.2.xsd"},
	{OSCAP_DOCUMENT_SDS,                "1.3",  "sds/1.3/scap-source-data-stream_1.3.xsd"},
	{OSCAP_DOCUMENT_ARF,                "1.1",  "arf/1.1/asset-reporting-format_1.1.0.xsd"},
	{OSCAP_DOCUMENT_CPE_DICTIONARY,		"2.0", "cpe/2.0/cpe-dictionary_2.0.xsd"},
	{OSCAP_DOCUMENT_CPE_DICTIONARY,		"2.1", "cpe/2.1/cpe-dictionary_2.1.xsd"},
	{OSCAP_DOCUMENT_CPE_DICTIONARY,		"2.2", "cpe/2.2/cpe-dictionary_2.2.xsd"},
	{OSCAP_DOCUMENT_CPE_DICTIONARY,		"2.3", "cpe/2.3/cpe-dictionary_2.3.xsd"},
	{OSCAP_DOCUMENT_CPE_LANGUAGE,		"2.3", "cpe/2.3/cpe-language_2.3.xsd"},
	{0, NULL, NULL }
```

`OSCAP_SCHEMAS_TABLE` 按“文档类型 + 版本 + 相对路径”列出可用 XSD，覆盖 OVAL 变量 5.3 至 5.11.3、SCE 1.0、XCCDF 1.2 与 1.1、非官方扩展的 1.1 Tailoring、SDS 1.2 与 1.3、ARF 1.1、CPE 字典 2.0 至 2.3 与 CPE 语言 2.3。静态阅读可直接看到一行异常：`OSCAP_DOCUMENT_OVAL_VARIABLES` 的 `"5.11"` 项指向 `oval/5.10.1/oval-variables-schema.xsd`，而非 `oval/5.11/` 目录；这会影响版本号为 5.11 的变量文档校验，但本专题未运行验证其实际后果。

### 17. 按类型与版本查找 Schema

**节选位置：`src/source/validate.c:243-260`**

```c
int oscap_source_validate_priv(struct oscap_source *source, oscap_document_type_t doc_type, const char *version, xml_reporter reporter, void *user)
{
	if (version == NULL) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Could not determine version for file: %s", oscap_source_readable_origin(source));
		return -1;
	}

	/* find a right schema file */
	for (struct oscap_schema_table_entry *entry = OSCAP_SCHEMAS_TABLE; entry->doc_type != 0; ++entry) {
		if (entry->doc_type != doc_type || strcmp(entry->schema_version, version))
			continue;

		return oscap_validate_xml(source, entry->schema_path, reporter, user);
	}

	oscap_seterr(OSCAP_EFAMILY_OSCAP, "Schema file not found when trying to validate '%s'", oscap_source_readable_origin(source));
	return -1;
}
```

`oscap_source_validate_priv` 在版本缺失时直接返回 -1 并写入错误；随后线性遍历 `OSCAP_SCHEMAS_TABLE`，只有文档类型与版本字符串都匹配时才调用 `oscap_validate_xml`。未命中条目时返回 -1 并记录“找不到 schema 文件”。该函数把 Schema 查找与路径校验连接起来，但不自行做 Schematron 检查；需要 Schematron 的调用方必须再显式调用对应接口。

### 18. 数据流组件级 Schematron 校验

**节选位置：`src/source/schematron.c:114-142`**

```c
static int _validate_sds_components(struct oscap_source *source)
{
	int ret = 0;
	struct ds_sds_session *session = ds_sds_session_new_from_source(source);
	if (ds_sds_session_register_component_with_dependencies(session, "checklists", NULL, NULL) != 0) {
		return -1;
	}
	if (ds_sds_session_register_component_with_dependencies(session, "checks", NULL, NULL) != 0) {
		return -1;
	}
	struct oscap_htable *component_sources = ds_sds_session_get_component_sources(session);
	struct oscap_htable_iterator *it = oscap_htable_iterator_new(component_sources);
	while (oscap_htable_iterator_has_more(it)) {
		struct oscap_source *cs = oscap_htable_iterator_next_value(it);
		const char *type = oscap_document_type_to_string(oscap_source_get_scap_type(cs));
		const char *origin = oscap_source_readable_origin(cs);
		printf("Starting schematron validation of %s component '%s':\n", type, origin);
		int component_result = oscap_source_validate_schematron_priv(cs,
			oscap_source_get_scap_type(cs),
			oscap_source_get_schema_version(cs));
		printf("Schematron validation of %s component '%s': %s\n\n", type, origin, component_result == 0 ? "PASS" : "FAIL");
		if (component_result != 0) {
			ret = component_result;
		}
	}
	oscap_htable_iterator_free(it);
	ds_sds_session_free(session);
	return ret;
}
```

`_validate_sds_components` 从 SDS 源创建会话，注册 `checklists` 与 `checks` 两个容器的全部组件依赖，然后遍历组件源哈希表：对每个组件调用 `oscap_source_validate_schematron_priv`，打印组件类型、来源与 PASS/FAIL，并取非零结果的并集作为整体返回值。通过组件级遍历，数据流内嵌的 XCCDF、OVAL 等文档可以分别套用各自 Schematron 规则；函数随后释放迭代器与会话。

### 19. Schematron 入口的类型分派与跳过规则

**节选位置：`src/source/schematron.c:684-740`**

```c
int oscap_source_validate_schematron_priv(struct oscap_source *source, oscap_document_type_t scap_type, const char *version)
{
	const char *origin = oscap_source_readable_origin(source);
	if (version == NULL) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Could not determine document version for %s",
			origin);
		return -1;
	}

	/* Skip document types that don't have a schematron available */
	if (scap_type == OSCAP_DOCUMENT_CPE_LANGUAGE ||
			scap_type == OSCAP_DOCUMENT_CPE_DICTIONARY ||
			scap_type == OSCAP_DOCUMENT_SCE_RESULT ||
			scap_type == OSCAP_DOCUMENT_OCIL) {
		printf("Skipped\n");
		return 0;
	}
	if (scap_type == OSCAP_DOCUMENT_XCCDF && !strcmp(version, "1.1")) {
		printf("Skipped\n");
		return 0;
	}

	/* find a right schematron file */
	const char *schematron_path = NULL;
	for (struct oscap_schema_table_entry *entry = OSCAP_SCHEMATRON_TABLE; entry->doc_type != 0; ++entry) {
		if (entry->doc_type == scap_type && !strcmp(entry->schema_version, version)) {
			schematron_path = entry->schema_path;
			break;
		}
	}
	if (schematron_path == NULL) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Schematron rules not found when trying to validate '%s'", origin);
		return -1;
	}

	/* validate */
	int ret = 0;
	if (scap_type == OSCAP_DOCUMENT_SDS) {
		int component_validity = _validate_sds_components(source);
		int global_validity = _sds_schematron_validation(source, schematron_path);
		if (component_validity != 0 || global_validity != 0) {
			ret = 1;
		}
		printf("Complete result of schematron validation of '%s': %s\n", origin, ret == 0 ? "PASS" : "FAIL");
	} else if (scap_type == OSCAP_DOCUMENT_XCCDF) {
		ret = _run_schematron_with_warnings_and_errors(source, schematron_path);
	} else {
		const char *params[] = { NULL };
		char *xslt_output = oscap_source_apply_xslt_path_mem(source, schematron_path, params, oscap_path_to_schemas());
		if (xslt_output != NULL) {
			ret = 1;
			puts(xslt_output);
		}
		free(xslt_output);
	}
	return ret;
}
```

`oscap_source_validate_schematron_priv` 先对没有可用 Schematron 规则的类型（CPE 语言、CPE 字典、SCE 结果、OCIL）以及 XCCDF 1.1 直接打印 `Skipped` 并返回 0；版本为空或查不到规则时返回 -1。对 SDS，它同时执行组件校验与全局 Schematron 校验，任一失败即返回 1；对 XCCDF，它调用带警告和错误检测的包装函数；对其他类型（典型为 OVAL），它直接对 XSLT 输出做判断，只要输出指针非空就置 `ret=1` 并打印输出。按静态控制流，这一分支会把“产生了任何输出”视为校验失败，是否导致所有此类文档恒定报错取决于实际 Schematron 输出，本专题未执行验证。

### 20. SDS 中 `id` 属性的 XML ID 注册

**节选位置：`src/source/signature.c:121-156`**

```c
static int _mark_sds_id_elements(xmlDocPtr doc)
{
	/* Adds id attibutes of ds:component and ds:data-stream to the list
	 * of globally known id attributes.
	 */
	xmlNodePtr root = xmlDocGetRootElement(doc);
	xmlNodePtr node = root->children;
	for (; node != NULL; node = node->next) {
		if (node->type != XML_ELEMENT_NODE)
			continue;
		const char *name = (const char *)node->name;
		if (strcmp(name, "component") && strcmp(name, "data-stream"))
			continue;
		xmlAttrPtr id_attr = xmlHasProp(node, BAD_CAST "id");
		if (id_attr == NULL || id_attr->children == NULL) {
			oscap_seterr(OSCAP_EFAMILY_XML, "Element \"%s\" doesn't have an id attribute\n", name);
			return -1;
		}
		xmlChar *id_attr_value = xmlNodeListGetString(node->doc, id_attr->children, 1);
		if (id_attr_value == NULL) {
			oscap_seterr(OSCAP_EFAMILY_XML, "Attribute \"id\" in element \"%s\" has no value\n", name);
			return -1;
		}
		/* check that we don't have same ID already */
		xmlAttrPtr tmp_attr = xmlGetID(node->doc, id_attr_value);
		if (tmp_attr == NULL) {
			xmlAddID(NULL, node->doc, id_attr_value, id_attr);
		} else if (tmp_attr != id_attr) {
			oscap_seterr(OSCAP_EFAMILY_XML, "Duplicate ID attribute \"%s\"\n", id_attr_value);
			xmlFree(id_attr_value);
			return -1;
		}
		xmlFree(id_attr_value);
	}
	return 0;
}
```

`_mark_sds_id_elements` 遍历根元素下所有 `component` 与 `data-stream` 直接子元素，要求它们都带非空 `id` 属性，并把这些属性注册到 libxml2 的文档 ID 表；若相同 `id` 已绑定到另一个属性节点，则报重复 ID 并失败。XML 签名引用常用 `#id` 形式定位数据流组件，而 XSD 默认不一定把 `id` 声明为 `xs:ID`，因此签名验证前需要手动注册；同时这里也顺带承担了重复 ID 检测。

### 21. 签名验证前的安全限制与节点查找

**节选位置：`src/source/signature.c:158-206`**

```c
static int _oscap_signature_validate_doc(xmlDocPtr doc, oscap_document_type_t scap_type, struct oscap_signature_ctx *ctx, bool enforce_signature)
{
	int res = -1;
	xmlNodePtr node = NULL;
	xmlSecDSigCtxPtr dsigCtx = NULL;
	xmlSecKeysMngrPtr mngr = NULL;
	xsltSecurityPrefsPtr xsltSecPrefs = NULL;

	dI("Validating XML signature.");

	/* Init libxslt */
	/* disable everything */
	xsltSecPrefs = xsltNewSecurityPrefs();
	xsltSetSecurityPrefs(xsltSecPrefs, XSLT_SECPREF_READ_FILE, xsltSecurityForbid);
	xsltSetSecurityPrefs(xsltSecPrefs, XSLT_SECPREF_WRITE_FILE, xsltSecurityForbid);
	xsltSetSecurityPrefs(xsltSecPrefs, XSLT_SECPREF_CREATE_DIRECTORY, xsltSecurityForbid);
	xsltSetSecurityPrefs(xsltSecPrefs, XSLT_SECPREF_READ_NETWORK, xsltSecurityForbid);
	xsltSetSecurityPrefs(xsltSecPrefs, XSLT_SECPREF_WRITE_NETWORK, xsltSecurityForbid);
	xsltSetDefaultSecurityPrefs(xsltSecPrefs);

	/* Initialize xmlsec and crypto libraries once per process.
	 *
	 * xmlSecCryptoAppShutdown() calls OPENSSL_cleanup() which is
	 * irreversible and destroys all process-global OpenSSL state
	 * including threading locks. Other libraries in the same process
	 * (e.g. librpm) continue to use OpenSSL after signature validation
	 * completes. Calling OPENSSL_cleanup() while they are active causes
	 * a segfault in CRYPTO_THREAD_write_lock.
	 *
	 * The xmlsec/OpenSSL libraries are designed to be initialized once
	 * and remain active for the process lifetime. Treat them as such.
	 */
	if (_xmlsec_ensure_init() < 0) {
		goto cleanup;
	}

	/* find Signature node */
	xmlNodePtr root = xmlDocGetRootElement(doc);
	node = xmlSecFindNode(root, xmlSecNodeSignature, xmlSecDSigNs);
	if (node == NULL) {
		if (enforce_signature) {
			oscap_seterr(OSCAP_EFAMILY_XML, "Signature not found");
			goto cleanup;
		}
		/* Non-fatal error, datastreams without signatures are accepted */
		dI("Signature node not found");
		res = 0;
		goto cleanup;
	}
```

`_oscap_signature_validate_doc` 先创建 libxslt 安全偏好对象，把文件读写、目录创建、网络读写全部设为 `xsltSecurityForbid` 并安装为默认值，防止签名验证期间或后续 XSLT 中发生外部访问；随后通过 `_xmlsec_ensure_init` 保证 xmlsec 与加密库只初始化一次。它在文档根下用 `xmlSecFindNode` 查找 `ds:Signature`：找不到时，若 `enforce_signature` 为真则报错失败，否则返回 0 接受无签名文档；只有 SDS 才执行前述 ID 注册。这里的“无签名可通过”是默认非强制模式的关键语义。

### 22. 签名验证、引用比对与整体结果

**节选位置：`src/source/signature.c:233-297`**

```c
	/* XMLSec 1.3 API Change: Enable KeyValue reading in the signature context */
	xmlSecKeyDataId kv_data_id = xmlSecKeyDataIdListFindByName(xmlSecKeyDataIdsGet(), BAD_CAST "key-value", xmlSecKeyDataUsageAny);
	xmlSecKeyDataId rsa_data_id = xmlSecKeyDataIdListFindByName(xmlSecKeyDataIdsGet(), BAD_CAST "rsa", xmlSecKeyDataUsageAny);

	res = xmlSecPtrListAdd(&(dsigCtx->keyInfoReadCtx.enabledKeyData), (const xmlSecPtr)kv_data_id);
	if (res < 0) {
		oscap_seterr(OSCAP_EFAMILY_XML, "failed to enable key data: key-value");
		goto cleanup;
	}
	res = xmlSecPtrListAdd(&(dsigCtx->keyInfoReadCtx.enabledKeyData), (const xmlSecPtr)rsa_data_id);
	if (res < 0) {
		oscap_seterr(OSCAP_EFAMILY_XML, "failed to enable key data: rsa");
		goto cleanup;
	}

	/* Verify signature */
	if (xmlSecDSigCtxVerify(dsigCtx, node) < 0) {
		oscap_seterr(OSCAP_EFAMILY_XML, "Signature verification failed");
		goto cleanup;
	}

	if (dsigCtx->status == xmlSecDSigStatusSucceeded) {
		dI("Signature is OK");
		res = 0;
	} else {
		dI("Signature is invalid.");
		res = 1;
	}

	/* compare good/bad references */
	int good = 0;
	xmlSecDSigReferenceCtxPtr dsigRefCtx;
	int size = xmlSecPtrListGetSize(&(dsigCtx->signedInfoReferences));
	for (int i = good = 0; i < size; i++) {
		dsigRefCtx = (xmlSecDSigReferenceCtxPtr)xmlSecPtrListGetItem(&(dsigCtx->signedInfoReferences), i);
		if(dsigRefCtx == NULL) {
			oscap_seterr(OSCAP_EFAMILY_XML, "Reference ctx is null");
			goto cleanup;
		}
		if (dsigRefCtx->status == xmlSecDSigStatusSucceeded)
			good++;
	}
	dI("SignedInfo references (ok/all): %d/%d", good, size);
	if (good != size) {
		res = 1;
	}

	/* compare good/bad manifests */
	size = xmlSecPtrListGetSize(&(dsigCtx->manifestReferences));
	for (int i = good = 0; i < size; i++) {
		dsigRefCtx = (xmlSecDSigReferenceCtxPtr)xmlSecPtrListGetItem(&(dsigCtx->manifestReferences), i);
		if (dsigRefCtx == NULL) {
			oscap_seterr(OSCAP_EFAMILY_XML, "Reference ctx is null");
			goto cleanup;
		}
		if (dsigRefCtx->status == xmlSecDSigStatusSucceeded)
			good++;
	}
	dI("Manifests references (ok/all): %d/%d", good, size);
	if (good != size) {
		res = 1;
	}
	if (res == 0) {
		printf("XML signature is valid.\n");
	}
```

代码查找 `key-value` 与 `rsa` 两种 KeyData 并加入 `keyInfoReadCtx.enabledKeyData`，然后调用 `xmlSecDSigCtxVerify` 校验签名，先把 `dsigCtx->status` 映射为 0 或 1；接着分别遍历 `signedInfoReferences` 与 `manifestReferences`，统计成功引用数量，只要任一列表中的成功数不等于总数，就再次把结果置 1。全部通过时打印 `XML signature is valid.`。静态可见验证上下文并未接收外部公钥参数，签名验证依赖文档 `KeyInfo` 内的密钥数据；`ctx` 参数在该函数中未被使用。

### 23. 仅接受 SDS 的签名验证入口

**节选位置：`src/source/signature.c:324-342`**

```c
int oscap_signature_validate(struct oscap_source *source, struct oscap_signature_ctx *ctx, bool enforce_signature)
{
	int ret = 0;
	oscap_document_type_t scap_type = oscap_source_get_scap_type(source);
	const char *origin = oscap_source_readable_origin(source);

	if (scap_type == OSCAP_DOCUMENT_UNKNOWN) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Unrecognized document type for: %s", origin);
		ret = -1;
	} else if (scap_type == OSCAP_DOCUMENT_SDS) {
		xmlDocPtr doc = oscap_source_get_xmlDoc(source);
		ret = _oscap_signature_validate_doc(doc, scap_type, ctx, enforce_signature);
	} else {
		const char *type_name = oscap_document_type_to_string(scap_type);
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Unsupported document type %s for XML signature validation: %s", type_name, origin);
		ret = -1;
	}
	return ret;
}
```

`oscap_signature_validate` 先按文档类型分派：未知类型记录错误并返回 -1；只有 SDS 会调用内部验证函数；其他类型全部以“Unsupported document type ... for XML signature validation”报错并返回 -1。也就是说，独立的 XCCDF、OVAL 或 Tailoring 文件不受此入口签名保护，实际签名验证对象只能是数据流集合。

## 五、XCCDF 会话载入、评估与结果判定

### 24. 会话载入阶段顺序

**节选位置：`src/XCCDF/xccdf_session.c:733-764`**

```c
int xccdf_session_load(struct xccdf_session *session)
{
	int ret = 0;

	if (session->ds.session) {
		ds_sds_session_reset(session->ds.session);
	}

	const xccdf_session_loading_flags_t flags = session->loading_flags;
	if (flags & XCCDF_SESSION_LOAD_XCCDF) {
		if ((ret = xccdf_session_load_xccdf(session)) != 0)
			return ret;
	}
	if (flags & XCCDF_SESSION_LOAD_CPE) {
		if ((ret = xccdf_session_load_cpe(session)) != 0) {
			return ret;
		}
	}
	if (flags & XCCDF_SESSION_LOAD_OVAL) {
		if ((ret = xccdf_session_load_oval(session)) != 0) {
			return ret;
		}
	}
	if (flags & XCCDF_SESSION_LOAD_CHECK_ENGINE_PLUGINS) {
		if ((ret = xccdf_session_load_check_engine_plugins(session)) != 0) {
			return ret;
		}
	}
	ret = xccdf_session_load_tailoring(session);
	oscap_source_free_xmlDoc(session->source);
	return ret;
}
```

`xccdf_session_load` 先重置已有的数据流会话，再按 `loading_flags` 依次载入 XCCDF、CPE、OVAL 与检查引擎插件，最后载入 Tailoring，并释放 XCCDF 源的 DOM 以控制内存占用。各阶段失败会立即返回，意味着后续阶段不会执行；Tailoring 位于基础文档、CPE 与 OVAL 之后，是因为定制内容需要与已载入的基准和策略模型合并。

### 25. SDS 校验、签名与清单选择

**节选位置：`src/XCCDF/xccdf_session.c:875-922`**

```c
int xccdf_session_load_xccdf(struct xccdf_session *session)
{
	session->xccdf.source = NULL;

	if (xccdf_session_is_sds(session)) {
		if (session->validate) {
			if (oscap_source_validate(session->source, _reporter, NULL)) {
				oscap_seterr(OSCAP_EFAMILY_OSCAP, "Invalid %s (%s) content in %s",
						oscap_document_type_to_string(oscap_source_get_scap_type(session->source)),
						oscap_source_get_schema_version(session->source),
						oscap_source_readable_origin(session->source));
				return 1;
			}
		}
		if (session->validate_signature || session->enforce_signature) {
			if (oscap_signature_validate(session->source, session->signature_ctx, session->enforce_signature)) {
				oscap_seterr(OSCAP_EFAMILY_OSCAP, "Invalid signature in %s (%s) content in %s",
						oscap_document_type_to_string(oscap_source_get_scap_type(session->source)),
						oscap_source_get_schema_version(session->source),
						oscap_source_readable_origin(session->source));
				return 1;
			}
		}
		session->xccdf.source = ds_sds_session_select_checklist(xccdf_session_get_ds_sds_session(session), session->ds.user_datastream_id,
				session->ds.user_component_id, session->ds.user_benchmark_id);
		if (session->xccdf.source == NULL) {
			return 1;
		}
		if (oscap_source_get_scap_type(session->xccdf.source) == OSCAP_DOCUMENT_XCCDF_TAILORING) {
			if (_acquire_xccdf_checklist_from_tailoring(session)) {
				oscap_seterr(OSCAP_EFAMILY_OSCAP,
						"Could not find appropriate checklist to tailor.");
				return 1;
			}
		}
		if (oscap_source_get_scap_type(session->xccdf.source) != OSCAP_DOCUMENT_XCCDF) {
			oscap_seterr(OSCAP_EFAMILY_OSCAP, "The selected checklist document is not '%s', but '%s'.",
					oscap_document_type_to_string(OSCAP_DOCUMENT_XCCDF),
					oscap_document_type_to_string(oscap_source_get_scap_type(session->xccdf.source)));
			return 1;
		}
	}
	else {
		session->xccdf.source = session->source;
	}

	return _xccdf_session_load_xccdf_benchmark(session);
}
```

`xccdf_session_load_xccdf` 在 SDS 路径下先按 `session->validate` 校验整个数据流，再按签名校验或强制签名标志调用签名验证；两者都通过后才用 `ds_sds_session_select_checklist` 按数据流 ID、组件 ID 和基准 ID 选择 XCCDF 清单。如果选中的是 Tailoring 文档，会继续寻找被定制的基础清单；最终要求选中的文档类型为普通 XCCDF，否则报错。非 SDS 路径直接把源作为 XCCDF，最后统一调用 `_xccdf_session_load_xccdf_benchmark` 建立基准模型。校验、签名、选择清单的先后顺序限制了对未可信数据流的内容解析。

### 26. 评估入口与结果元数据填充

**节选位置：`src/XCCDF/xccdf_session.c:1376-1427`**

```c
int xccdf_session_evaluate(struct xccdf_session *session)
{
	struct xccdf_policy *policy = xccdf_session_get_xccdf_policy(session);
	if (policy == NULL) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Cannot build xccdf_policy.");
		return 1;
	}
	struct oscap_iterator *it = oscap_iterator_new(session->rules);
	while (oscap_iterator_has_more(it)) {
		const char *rule_id = oscap_iterator_next(it);
		oscap_htable_add(policy->rules, rule_id, (void *)true);
	}
	oscap_iterator_free(it);
	struct oscap_iterator *sit = oscap_iterator_new(session->skip_rules);
	while (oscap_iterator_has_more(sit)) {
		const char *rule_id = oscap_iterator_next(sit);
		oscap_htable_add(policy->skip_rules, rule_id, (void *)true);
	}
	oscap_iterator_free(sit);

	if (session->reference_parameter) {
		xccdf_policy_set_reference_filter(policy, session->reference_parameter);
	}
	session->xccdf.result = xccdf_policy_evaluate(policy);
	if (session->xccdf.result == NULL)
		return 1;

	/* Write results into XCCDF Test Result model */
	xccdf_result_set_benchmark_uri(session->xccdf.result, oscap_source_readable_origin(session->source));
	struct oscap_text *title = oscap_text_new();
	oscap_text_set_text(title, "OSCAP Scan Result");
	xccdf_result_add_title(session->xccdf.result, title);
	struct xccdf_benchmark *benchmark = xccdf_policy_get_benchmark(policy);
	xccdf_result_set_version(session->xccdf.result,
			benchmark != NULL ? xccdf_benchmark_get_version(benchmark) : NULL);

	xccdf_result_fill_sysinfo(session->xccdf.result);

	struct xccdf_model_iterator *model_it = xccdf_benchmark_get_models(xccdf_policy_model_get_benchmark(session->xccdf.policy_model));
	while (xccdf_model_iterator_has_more(model_it)) {
		struct xccdf_model *model = xccdf_model_iterator_next(model_it);
		const char *score_model = xccdf_model_get_system(model);
		struct xccdf_score *score = xccdf_policy_get_score(policy, session->xccdf.result, score_model);
		xccdf_result_add_score(session->xccdf.result, score);

		/* record default base score for later use */
		if (!strcmp(score_model, "urn:xccdf:scoring:default"))
			session->xccdf.base_score = xccdf_score_get_score(score);
	}
	xccdf_model_iterator_free(model_it);
	return 0;
}
```

`xccdf_session_evaluate` 取得会话策略对象后，把 `--rule` 指定的规则写入 `policy->rules`，把 `--skip-rule` 写入 `policy->skip_rules`，并设置引用过滤参数，然后调用 `xccdf_policy_evaluate` 生成 `TestResult`。结果对象被填入基准 URI、固定标题“OSCAP Scan Result”、基准版本和系统信息，并遍历基准声明的评分模型逐个计算分数；默认评分模型 `urn:xccdf:scoring:default` 的分数被额外缓存到 `session->xccdf.base_score`。结果为空即返回 1，表示评估未产出可用结果。

### 27. “存在失败结果”的判定范围

**节选位置：`src/XCCDF/xccdf_session.c:1895-1910`**

```c
bool xccdf_session_contains_fail_result(const struct xccdf_session *session)
{
	struct xccdf_rule_result_iterator *res_it = xccdf_result_get_rule_results(session->xccdf.result);
	while (xccdf_rule_result_iterator_has_more(res_it)) {
		struct xccdf_rule_result *res = xccdf_rule_result_iterator_next(res_it);
		xccdf_test_result_type_t rule_result = xccdf_rule_result_get_result(res);
		if (rule_result == XCCDF_RESULT_FAIL ||
				rule_result == XCCDF_RESULT_UNKNOWN ||
				rule_result == XCCDF_RESULT_ERROR) {
			xccdf_rule_result_iterator_free(res_it);
			return true;
		}
	}
	xccdf_rule_result_iterator_free(res_it);
	return false;
}
```

`xccdf_session_contains_fail_result` 遍历全部 rule-result，只要任一条结果为 `FAIL`、`UNKNOWN` 或 `ERROR` 就立即返回 true，否则 false。因此 `oscap xccdf eval` 的退出码 2 不仅覆盖明确不通过，也覆盖无法判定和评估错误；`NOTAPPLICABLE`、`NOTCHECKED`、`NOTSELECTED`、`INFORMATIONAL`、`PASS` 与 `FIXED` 都不会触发 2。该语义与手册中“至少一条规则失败或未知返回 2”的描述方向一致，但源码把 `ERROR` 也纳入了同一条件。

### 28. 修复前的离线模式拦截

**节选位置：`src/XCCDF/xccdf_session.c:1917-1941`**

```c
int xccdf_session_remediate(struct xccdf_session *session)
{
	int res = 0;
	if (session == NULL || session->xccdf.policy_model == NULL ||
			xccdf_session_get_xccdf_policy(session) == NULL ||
			session->xccdf.result == NULL)
		return 1;
	if(getenv("OSCAP_PROBE_ROOT") != NULL) {
		oscap_seterr(OSCAP_EFAMILY_OSCAP, "Can't perform remediation in offline mode: not implemented");
		return 1;
	}
	xccdf_policy_model_unregister_engines(session->xccdf.policy_model, oval_sysname);
	if ((res = xccdf_session_load_oval(session)) != 0)
		return res;
	struct xccdf_benchmark *benchmark = xccdf_policy_get_benchmark(xccdf_session_get_xccdf_policy(session));
	xccdf_result_set_version(session->xccdf.result,
			benchmark != NULL ? xccdf_benchmark_get_version(benchmark) : NULL);
	xccdf_result_fill_sysinfo(session->xccdf.result);

	if ((res = xccdf_policy_remediate(xccdf_session_get_xccdf_policy(session), session->xccdf.result)) != 0)
		return res;

	xccdf_result_set_start_time_current(session->xccdf.result);
	return xccdf_policy_recalculate_score(xccdf_session_get_xccdf_policy(session), session->xccdf.result);
}
```

`xccdf_session_remediate` 先要求会话、策略模型、当前策略和结果对象都有效，然后检查环境变量 `OSCAP_PROBE_ROOT`：只要该变量存在，就直接报“离线模式无法执行修复，尚未实现”并返回 1。在线模式下，它先注销旧的 OVAL 引擎、重新载入 OVAL、刷新结果中的基准版本与系统信息，再调用 `xccdf_policy_remediate` 执行修复、更新开始时间并重新计算分数。这里明确区分了“离线扫描支持”与“离线修复未实现”两层能力边界。

## 静态观察与未执行声明

- 本注释所有行为、默认值、分支与错误码均来自固定提交源码和 `utils/oscap.8` 手册的静态阅读，没有运行 `oscap`、libxml2、xmlsec 或任何校验命令。
- 静态可见的边界包括：`validate.c` 中 OVAL 变量 5.11 的 schema 路径指向 5.10.1 目录；`schematron.c` 对其他类型以 XSLT 输出非空作为失败条件；`signature.c` 的 `ctx` 参数未参与验证且仅支持 SDS；`getopt_parse_env` 会向 OVAL 子命令注入环境变量参数；`check_verbose_options` 失败路径未改动 `ret`。这些均未在运行环境复现，未实测。
- 需要核对原文时，按每节题注的 `路径:起-止` 打开 [上游原文说明](../上游原文/README.md) 所列归档目录中的对应文件；完整性校验见 [SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
