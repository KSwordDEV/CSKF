# launchd `core.c` 注释：plist 导入与启动链

本文对归档的 Apple launchd 源文件 [`上游原文/launchd/src/core.c`](../上游原文/launchd/src/core.c) 作逐函数中文注释，绑定固定提交 `d448a1c8f70a61202f8705f94337f686b87c30c4`（提交信息 `launchd-842.1.4`）的实际行号。功能说明是源码静态阅读结论；未编译、未运行。源码头部的 Apache-2.0 声明与许可全文见 [LICENSE-APACHE-2.0.txt](../上游原文/launchd/LICENSE-APACHE-2.0.txt)。

## 1. 总调用链

```text
XPC/launchctl 收到 plist（已在调用方转为 launch_data_t）
  └─ job_import(pload)                          core.c:2250–2274
       ├─ jobmgr_import2(root_jobmgr, pload)     core.c:3077–3243
       │    ├─ 校验 Label / Program / ProgramArguments / 会话 / 重名
       │    ├─ job_new(jm, label, prog, argv)    core.c:3229
       │    └─ launch_data_dict_iterate(pload, job_import_keys, j)  3233
       │         └─ job_import_keys              core.c:3039–3074 按值类型分发
       │              ├─ job_import_bool          core.c:2379–2586
       │              ├─ job_import_string        core.c:2589–2735
       │              ├─ job_import_integer       core.c:2738 起
       │              ├─ job_import_dictionary    core.c:2897–2988
       │              │    └─ KeepAlive 字典 → semaphoreitem_setup  7549–7592
       │              ├─ job_import_array         core.c:2991–3036
       │              └─ job_import_opaque
       ├─ job_dispatch_curious_jobs(j)           core.c:2272
       └─ job_dispatch(j, false)                 core.c:2273

job_dispatch 条件满足 → job_start(j)              core.c:4367–4541
  ├─ 活动检查、限流、socketpair、runtime_fork
  ├─ 父进程：记录 start_time、清 start_pending、注册 EVFILT_PROC
  └─ 子进程：job_start_child(j)                   core.c:4543–4747
       ├─ posix_spawnattr 与 job_setup_attributes
       ├─ 选择 xpcproxy / glob / 普通参数布局（launchproxy 仅在 inetcompat 保留为执行体）
       ├─ posix_spawn 或 posix_spawnp，POSIX_SPAWN_SETEXEC
       └─ 失败 _exit(errno)
```

## 2. `job_import`（2250–2274 行）

源码片段（2261–2273 行）：

```c
job_t j = jobmgr_import2(root_jobmgr, pload);

if (unlikely(j == NULL)) {
	return NULL;
}

/* Since jobs are effectively stalled until they get security sessions
 * assigned to them, ... */
job_dispatch_curious_jobs(j);
return job_dispatch(j, false);
```

注释：

- 这是 launchd 内部导入单个作业的入口。返回值不是布尔值而是 `job_t`：导入失败返回 NULL；成功后还要经 `job_dispatch` 决定是否立即具备启动条件，后者的注释写明“成功返回 j，作业被移除则返回 NULL”（`core.h` 46 行）。
- 第二参数 `false` 表示不是显式 kickstart；调用方不能把 `job_import` 返回非空简单理解成“进程已经运行”。
- 2299 行之前的 `#if TARGET_OS_EMBEDDED` 分支处理 defaults 特殊负载，不属于本专题的 macOS plist 路径，故不在这里展开。

## 3. `jobmgr_import2`（3077–3243 行）

### 3.1 顶层校验（3084–3176 行）

按顺序执行，任意失败都提前返回 `NULL` 并设置 `errno`：

1. **3084–3092**：`jm` 非空且 `pload` 的 `launch_data_get_type` 必须是 `LAUNCH_DATA_DICTIONARY`，否则 `EINVAL`。
2. **3094–3107**：查 `LAUNCH_JOBKEY_LABEL`；缺失、非 `LAUNCH_DATA_STRING` 或 `launch_data_get_string` 为空均 `EINVAL`。此分支没有日志，排障时只能看到导入失败。
3. **3139–3142**：取出可选的 `Program`，只有类型为字符串时才赋给 `prog`。
4. **3144–3170**：`ProgramArguments` 若存在，必须是数组；用 `alloca` 分配 `(c + 1) * sizeof(char *)`，逐元素检查必须为字符串，最后补 NULL 并记录 `argc`。任一项类型不是字符串即返回 `EINVAL`。
5. **3172–3176**：若 `prog` 为空且 `argc == 0`，写日志 `Job specifies neither Program nor ProgramArguments: %s` 并 `EINVAL`。

因此，`Program` 键写成整数、而只有 `ProgramArguments` 时不会在步骤 3 报错（`prog` 维持 NULL）；若两者都无效，才在步骤 5 报“两者都没有”。这是该快照实际的分层行为。

### 3.2 会话选择（3181–3199 行）

源码片段：

```c
launch_data_t session = launch_data_dict_lookup(pload, LAUNCH_JOBKEY_LIMITLOADTOSESSIONTYPE);
if (session) {
	jobmgr_t jmt = NULL;
	if (launch_data_get_type(session) == LAUNCH_DATA_STRING) {
		jmt = jobmgr_find_by_name(jm, launch_data_get_string(session));
		if (!jmt) {
			jobmgr_log(jm, LOG_ERR, "Could not find requested session: %s", launch_data_get_string(session));
		} else {
			jm = jmt;
		}
	} else {
		jobmgr_log(jm, LOG_ERR, "Session type is not a string.");
	}
	if (!jmt) {
		errno = EINVAL;
		return NULL;
	}
}
```

注释：`LimitLoadToSessionType` 的作用是改变后续作业所属的 `jobmgr_t`（`jm = jmt`），而不是只作为元数据保存。因此同名标签的查找域、`job_new` 传入的 manager、后续运行所在会话都随它变化。传入未知会话名、或非字符串值都会直接拒绝。注意：`job_import_array`（3008–3010 行）会记录提示 `launchctl should have transformed the "..." array to a string` 并直接返回；也就是说数组形式不被导入器接受，转换责任在 launchctl 一侧。

### 3.3 标签去重与导入（3201–3243 行）

- **3206**：`where2look = (jm->properties & BOOTSTRAP_PROPERTY_XPC_DOMAIN) ? jm : root_jobmgr`。普通域在根管理器的全局标签哈希中查重；XPC 域则在本域查重（呼应 `struct jobmgr_s` 388–392 行注释）。
- **3207–3222**：若已存在同名：`jm->xpc_singleton` 为真时返回既有 job，否则 NULL；两条路径都设 `EEXIST`。返回既有作业时上层若只看错误码可能误以为导入失败，但返回值非 NULL 实际上会继续走 `job_dispatch`。
- **3223–3226**：标签格式检查 `jobmgr_label_test` 失败设 `EINVAL`。
- **3227**：成功前写 `Importing %s.`。
- **3229**：`job_new(jm, label, prog, argv)` 建立 `job_s`；仅当返回非空时继续。
- **3233**：按字典项遍历，每项经 `job_import_keys` 填入状态。
- **3234–3243**：若 `expected_audit_uuid` 非空，挂入 `s_needing_sessions` 并设 `errno = ENEEDAUTH`；否则记 `No security session specified.`、`asport = MACH_PORT_NULL`。**注意此处即使 `errno = ENEEDAUTH`，函数仍返回 `j`（非 NULL）**，不是导入失败。

## 4. `job_import_keys`（3039–3074 行）：按值类型分发

```c
kind = launch_data_get_type(obj);

switch (kind) {
case LAUNCH_DATA_BOOL:
	job_import_bool(j, key, launch_data_get_bool(obj));
	break;
case LAUNCH_DATA_STRING:
	job_import_string(j, key, launch_data_get_string(obj));
	break;
case LAUNCH_DATA_INTEGER:
	job_import_integer(j, key, launch_data_get_integer(obj));
	break;
case LAUNCH_DATA_DICTIONARY:
	job_import_dictionary(j, key, obj);
	break;
case LAUNCH_DATA_ARRAY:
	job_import_array(j, key, obj);
	break;
case LAUNCH_DATA_OPAQUE:
	job_import_opaque(j, key, obj);
	break;
default:
	job_log(j, LOG_WARNING, "Unknown value type '%d' for key: %s", kind, key);
	break;
}
```

注释：分发器只看 `kind`，不先查“这个键允许什么类型”。因此同一键名写错类型会交给另一个导入器。各导入器对未知键的告警文案不同（bool：`Unknown key for boolean: %s`；string：`Unknown key for string: %s` 或 `Unknown key: %s`；array：`Unknown key for array: %s`），而在实际解析出 `found_key` 前，只有日志，不会回滚整个作业。对检测/排障而言，“plist 被加载”与“键按预期生效”之间可能存在一条只出现在日志里的鸿沟。

## 5. `job_import_bool`（2379–2586 行）关键分支

该函数按 `key[0]`（大小写合并）分组，再用 `strcasecmp` 比对完整键名。关键片段（2405–2417、2500–2506 行）：

```c
case 'k':
case 'K':
	if (strcasecmp(key, LAUNCH_JOBKEY_KEEPALIVE) == 0) {
		j->ondemand = !value;
		found_key = true;
	}
	break;
case 'o':
case 'O':
	if (strcasecmp(key, LAUNCH_JOBKEY_ONDEMAND) == 0) {
		j->ondemand = value;
		found_key = true;
	}
	break;
```

```c
case 'r':
case 'R':
	if (strcasecmp(key, LAUNCH_JOBKEY_RUNATLOAD) == 0) {
		if (value) {
			// We don't want value == false to change j->start_pending
			j->start_pending = true;
		}
		found_key = true;
	}
	break;
```

注释：

- `KeepAlive=true` 转为 `ondemand=false`（持续保持）；`KeepAlive=false` 转为 `ondemand=true`（按需）。旧键 `OnDemand` 同样写 `ondemand`，但没有取反。
- `RunAtLoad=false` 时 `found_key=true`（认为已识别），但 `start_pending` 不动；其后若 `job_dispatch` 认为条件不满足，不会运行。它不能“关闭”之前某个条件已经置起的状态；且字典迭代顺序不由源码承诺。
- **`Disabled`（2424–2426 行）** 的处理是 `(void)job_assumes(j, !value); found_key = true;`，在本文件里没有把 `value` 保存到 job 字段。`job_assumes` 在失败时记录内部断言，但函数继续；这说明快照中的 `core.c` 并不完整实现手册所描述的 Disabled 状态机，`launchctl -w` 的覆盖行为要由 launchctl/服务管理侧补齐。

## 6. `job_import_dictionary` 与 `semaphoreitem_setup`（2897–2913、7538–7592 行）

`KEEPALIVE` 字典分支：

```c
case 'k':
case 'K':
	if (strcasecmp(key, LAUNCH_JOBKEY_KEEPALIVE) == 0) {
		launch_data_dict_iterate(value, semaphoreitem_setup, j);
	}
	break;
```

`semaphoreitem_setup` 把每个条件变成一个 `semaphoreitem` 或一个位：

- **7556–7559**：`NetworkState` 的布尔值映射 `NETWORK_UP`/`NETWORK_DOWN`，`semaphoreitem_new(j, why, NULL)`。
- **7560–7563**：`SuccessfulExit` 映射 `SUCCESSFUL_EXIT`/`FAILED_EXIT`，并置 `j->start_pending = true`（需先有退出状态）。
- **7564–7565**：`AfterInitialDemand` 把布尔值直接存入 `j->needs_kickoff`，不创建 semaphore。
- **7566–7569**：`Crashed` 映射 `CRASHED`/`DID_NOT_CRASH`，置 `start_pending`。
- **7574–7587**：字典类型分支只接受 `OtherJobActive` 与 `OtherJobEnabled`；`semaphoreitem_setup_dict_iter`（7538–7546 行）按字典条目的布尔值选择 `why_true`/`why_false`，键名作为另一作业的标签传入 `semaphoreitem_new`。
- **7570–7571、7581–7582、7588–7589**：不可识别的属性/类型只记日志。手册列出的 `PathState` 没有出现在这段分发代码中；不在本快照断言其支持与否，检测规则不得只据 man 推断支持。

## 7. `job_start`（4367–4541 行）关键段

```c
if (unlikely(job_active(j))) {
	job_log(j, LOG_DEBUG, "Already started");
	return;
}
```

注释：活动作业不会并发启动。`job_active()` 与“曾经启动过”不同，它反映当前是否活跃。

```c
td = runtime_get_nanoseconds_since(j->start_time);
td /= NSEC_PER_SEC;

if (j->start_time && (td < j->min_run_time) && !j->legacy_mach_job && !j->inetcompat && !j->unthrottle) {
	time_t respawn_delta = j->min_run_time - (uint32_t)td;
	job_log(j, LOG_NOTICE, "Throttling respawn: Will start in %ld seconds", respawn_delta);
	(void)job_assumes_zero_p(j, kevent_mod((uintptr_t)j, EVFILT_TIMER, EV_ADD|EV_ONESHOT, NOTE_SECONDS, respawn_delta, j));
	job_ignore(j);
	return;
}
```

注释：限流基于绝对时钟差（源码注释解释用户可能调整墙钟），不是墙钟日期。`j->start_time == 0` 时首次启动不受限；`legacy_mach_job`、`inetcompat` 与 `unthrottle` 走例外。被限流时注册 `EVFILT_TIMER` 并 `job_ignore`，下一次 `job_dispatch` 看到 `job_ignored` 会等待条件；这解释了高频崩溃的 KeepAlive 服务为何日志中反复出现延迟但没有马上拉起。`ThrottleInterval` 通过 `min_run_time` 生效（其赋值在 integer 导入路径，不在本段）。

随后编译器建立 socketpair、`runtime_fork`；父进程部分的关键事实是：`Started as PID: %u` 记录真实 PID、`j->start_time` 更新、`j->start_pending = false`，并向 kqueue 注册 `EVFILT_PROC` 的 `NOTE_EXIT|NOTE_FORK|NOTE_EXEC|NOTE_EXIT_DETAIL|NOTE_EXITSTATUS`（4375、4450–4498 行）。这是 launchd 生命周期与 `launchctl list`/日志 PID 的来源。

## 8. `job_start_child`（4543–4747 行）：exec 前最后一步

### 8.1 代理选择（4561–4576 行）

```c
bool use_xpcproxy = false;
struct waiting4attach *w4a = waiting4attach_find(j->mgr, j);
if (w4a) {
	(void)setenv(XPC_SERVICE_ENV_ATTACHED, "1", 1);
	if (!j->xpc_service) {
		use_xpcproxy = true;
	}
}

if (use_xpcproxy) {
	argv = alloca(3 * sizeof(char *));
	argv[0] = "/usr/libexec/xpcproxy";
	argv[1] = "-debug";
	argv[2] = NULL;

	file2exec = argv[0];
}
```

注释：有等待附加的 XPC 客户端且服务本身不是声明式 xpc_service 时，launchd 先执行 `xpcproxy`，并设置 `XPC_SERVICE_ENV_ATTACHED=1`。`-debug` 意味着这条正常实现路径本身就会在进程命令行里出现调试代理参数。其余普通服务先临时放入 `launchproxy` 占位，再由 4604–4606 行的 `argv++` 去掉，最终并不把 `launchproxy` 作为普通服务的执行体。

### 8.2 参数与 `launchproxy`（4590–4606、4735–4741 行）

普通 `j->argv` 非空时的构造：

```c
} else if (likely(j->argv)) {
	argv = alloca((j->argc + 2) * sizeof(char *));
	argv[0] = file2exec;
	for (i = 0; i < j->argc; i++) {
		argv[i + 1] = j->argv[i];
	}
	argv[i + 1] = NULL;
}
```

随后 `if (likely(!(j->inetcompat || use_xpcproxy))) argv++;`（4604–4606 行）把代理自身从程序可见的参数表里移出。最终：

```c
psf = j->prog ? posix_spawn : posix_spawnp;

if (likely(!(j->inetcompat || use_xpcproxy))) {
	file2exec = j->prog ? j->prog : argv[0];
}

errno = psf(NULL, file2exec, NULL, &spattr, (char *const *)argv, environ);
_exit(errno);
```

注释：

- 有 `Program`：`file2exec` 是 `Program` 字符串，用 `posix_spawn`（不搜索 PATH）；`ProgramArguments` 的首项作为 `argv[0]` 传给目标程序，可只是显示名。
- 无 `Program`：`file2exec` 是 `ProgramArguments` 的第一项，用 `posix_spawnp`（按 PATH 搜索）；该第一项同时也成为目标程序的 `argv[0]`。
- 核心数据流不是 shell：参数数组原样传递。`EnableGlobbing` 时先在 `job_start_child` 中 `glob` 每个元素并把 `g.gl_pathv[0] = file2exec`，否则没有 shell 展开。
- `POSIX_SPAWN_SETEXEC`（4552 行）使成功后在子进程 PID 内直接成为目标程序，不再多出长期中间进程。普通服务在 4604–4606 行 `argv++` 后又于 4737–4738 行把 `file2exec` 覆写为实际程序，因此 `launchproxy` 不会出现在普通路径的最终 exec；它只在 `inetcompat` 等不执行 `argv++` 的路径中保留为执行体。实际进程审计通常看到 launchd 直接 fork 出目标进程（`use_xpcproxy` 时才是 `xpcproxy`）。
- 失败时 `_exit(errno)` 只退出子进程，父进程会收到 `NOTE_EXIT` 并依据退出码处理；`errno` 不保留给 launchd 主循环。日志中可能只出现一次快速退出的服务记录，而不是明确的“plist 语法错误”。
- `WaitForDebugger` 在此段之前置 `POSIX_SPAWN_START_SUSPENDED`（4608–4613 行），`DisableASLR` 置 `_POSIX_SPAWN_DISABLE_ASLR`（4616–4618 行）；对验证设计而言，这两类键会让被测进程处于暂停/无 ASLR 状态，需要在规则设计时作为环境变量说明。

## 9. 读这份源码时的版本注意

- 归档提交是 2021 年的 `launchd-842.1.4`，其 man 页面 dated 2009；字段和 macOS 13+ 的 `SMAppService`、BTM 声明式状态不是同一层次，不能拿这些函数说明现代的登录项审批。
- `jobmgr_import2` 的错误分支在有的路径设置 `errno` 并返回 NULL，有的路径只写日志；有的路径设 `errno` 却仍返回 job（`ENEEDAUTH`）。做规则或排障自动化时，要按具体分支判断，不要用统一“返回空=缺键”的假设。
- 许多键只有在真正的值类型与导入器匹配时才能进入业务分支；错误类型的键通常只留日志。因而“plist 中出现了 `RunAtLoad`”无法证明运行时会遵守它，需结合根因日志与状态检查。

## 10. 出处与许可

- 原文：Apple `launchd`，<https://github.com/apple-oss-distributions/launchd>，提交 `d448a1c8f70a61202f8705f94337f686b87c30c4`，取得 2026-12-20；文件头声明 Apache License 2.0，全文见 [LICENSE-APACHE-2.0.txt](../上游原文/launchd/LICENSE-APACHE-2.0.txt)。
- 本文件中的中文注释为本库补写；引用的短代码片段保留原文，未修改上游文件。仅静态阅读，未编译运行。
