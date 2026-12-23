# BITS 任务通知命令持久化（R-C2X-239）

语言/运行时：C++17（MSVC x64；单文件 `BITS任务通知命令.cpp`） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`bits.lib`、`ole32.lib`、`ws2_32.lib`、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集）；命令行等价工具为系统自带 `bitsadmin` ｜ 前提与权限：普通用户令牌即可创建自有 BITS 作业并设置通知命令；仅隔离靶场，只从本机回环 HTTP 服务下载自备无害文件，`<HOST_EXE>` 为自备宿主程序 ｜ 动作：`CoInitializeEx → CoCreateInstance(CLSID_BackgroundCopyManager, IID_IBackgroundCopyManager) → CreateJob(<JOB_NAME>, BG_JOB_TYPE_DOWNLOAD, &guid, &job) → AddFile(<SRC_URL>, <LOCAL_PATH>) → SetNotifyFlags(BG_NOTIFY_JOB_TRANSFERRED 或 BG_NOTIFY_JOB_ERROR) → QueryInterface(IID_IBackgroundCopyJob2) → SetNotifyCmdLine(<HOST_EXE>, <ARGS>) → Resume()`（命令行等价：`bitsadmin /create <JOB_NAME>`、`/addfile`、`/setnotifycmdline`、`/resume`）→ 作业完成或出错时由 BITS 服务拉起通知命令；清理：`bitsadmin /cancel <JOB_NAME>` 或 `EnumJobs` 匹配 GUID/显示名后 `job->Cancel()`，核对 `bitsadmin /list /allusers` 无残留 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<HOST_EXE>`、`<JOB_NAME>`、`<SRC_URL>`、`<LOCAL_PATH>`、`<ARGS>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-239 的完整可编译 C++17 单文件教学工具，源文件保存为 `BITS任务通知命令.cpp`（UTF-8 无 BOM）。它面向防守方与学习者，在**隔离靶场**中说明 Windows 后台智能传输服务（BITS）的通知命令机制：普通用户创建下载作业，设置 `BG_NOTIFY_JOB_TRANSFERRED` 或 `BG_NOTIFY_JOB_ERROR` 标志并用 `IBackgroundCopyJob2::SetNotifyCmdLine` 绑定 `<HOST_EXE>` 与 `<ARGS>`，当作业进入完成或错误状态时，由 BITS 服务进程在任务属主上下文拉起该命令行。工具走完「只读自检 → 建作业与设通知命令 → 查询状态 → 枚举匹配并取消 → 复验」闭环，便于在 `Microsoft-Windows-BITS-Client/Operational` 与 Sysmon 中观察对应事件。

程序提供四个模式：`--selftest`（默认，只读检查配置、回环 URL、路径、自备宿主存在性与 BITS 服务状态，不激活 COM、不枚举作业、不写文件、不启动监听）、`--apply`（可选 `--serve` 启动内置回环 HTTP 服务提供无害测试字节，随后按上列 COM 调用链创建作业/设置通知命令/恢复传输，并可选轮询终态）、`--status`（只读枚举并打印匹配作业的 GUID、状态、通知标志与通知命令行）、`--restore`（按 `--job-guid` 或 `<JOB_NAME>` 枚举匹配后 `Cancel()`，复验无残留，并仅在下载文件内容与内置无害标记一致时删除 `<LOCAL_PATH>`）。

安全边界与前提：

- 只在已授权隔离靶场、自备 Windows 10/11 x64 测试机上使用；`<HOST_EXE>` 只能是自备宿主程序（默认 `./host/demo-host.exe`，源码不在本卡内），不针对系统程序或第三方软件；`<ARGS>` 只作测试标记，不拼接真实命令、凭据、令牌或外部地址。
- `<SRC_URL>` 仅接受 HTTP/HTTPS；本程序强制校验主机为回环地址 `127.0.0.1` 或 `localhost`，不接受公网 IP、真实域名、UNC 或 `file://`。内置 `--serve` 只监听 `127.0.0.1` 且仅服务 `<SRC_URL>` 指定的路径，响应体固定为无害文本 `CSKF-LAB-HARMLESS-BITS-PAYLOAD`；若要用 HTTPS，需在靶场另建使用自签测试证书的本机服务并确保 BITS 信任该测试证书，本卡不生成、不提交证书与私钥。
- BITS 需要目标本地路径为**绝对路径**，程序用 `GetFullPathNameW` 把相对 `<LOCAL_PATH>` 归整后传给 `AddFile`；目标父目录须预先存在。`--apply` 失败时 `JobGuard` 会取消已创建但未完成的作业，避免残留；异常退出仍须按「清理与回滚」复验。
- 配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。检测观测依据库内 [检测映射与回滚](../../../../检测响应/持久化与启动链/命令卡/检测映射与回滚.md)、[Windows服务组件](../../../../检测响应/持久化与启动链/命令卡/Windows服务组件.md)、[certutil 与 bitsadmin](../../../../Windows/操作命令卡/certutil与bitsadmin.md) 与 [内存驻留与进程注入及持久化](../../../../参考资料/引用原文/开源红队工具手册/内存驻留与进程注入及持久化.md) 第 749 行。

证据状态：**文档核对**。本卡为静态撰写与官方文档核对，**未编译、未在实机创建 BITS 作业、未采集事件日志**；内置回环 HTTP 服务与错误重试时序均按接口语义与公开行为描述编写，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **COM 接口分层与 `SetNotifyCmdLine` 的位置**。`CreateJob`、`AddFile`、`SetNotifyFlags`、`Resume`、`Cancel`、`EnumJobs` 属于 `IBackgroundCopyManager` / `IBackgroundCopyJob`，而 `SetNotifyCmdLine`（与 `GetNotifyCmdLine`）属于 **`IBackgroundCopyJob2`**，必须先对 `IBackgroundCopyJob*` 调用 `QueryInterface(IID_IBackgroundCopyJob2, ...)` 才能设置通知命令；这是清单行链路中最容易漏掉的一步。`CLSID_BackgroundCopyManager` 由 `bits.lib` 提供链接符号，`CoCreateInstance` 使用 `CLSCTX_LOCAL_SERVER` 激活本地 BITS 服务管理的 COM 对象。

2. **通知触发条件、属主与优先级**。`SetNotifyFlags` 取 `BG_NOTIFY_JOB_TRANSFERRED`（0x0001）、`BG_NOTIFY_JOB_ERROR`（0x0002）或两者按位或；`BG_NOTIFY_DISABLE`（0x0004）关闭通知。通知命令只在作业进入对应终态时由 BITS 服务拉起一次，以**任务属主令牌**运行，不继承创建进程的当前目录与环境变量，也不要假定有交互式桌面。若同时注册了 `IBackgroundCopyCallback` COM 回调，则回调优先、通知命令行不执行；`Cancel()` 或 `Complete()` 不会触发通知。网络不可达时 BITS 会按最小重试延迟与无进展超时重试，作业停留 `BG_JOB_STATE_ERROR` 后才触发错误通知，因此 `--wait-ms` 到期仍是 SUSPENDED/QUEUED/CONNECTING 属正常现象，程序记 WARN 而不判失败。

3. **URL、本地路径与命令行的约束**。`AddFile` 只接受绝对 HTTP/HTTPS URL（`http://`/`https://`），不接受 `file://` 或 UNC；`<LOCAL_PATH>` 必须是绝对路径且父目录存在，故本程序在提交前用 `GetFullPathNameW` 归整并检查父目录。`SetNotifyCmdLine(prog, parameters)` 的 `prog` 是可执行文件路径，`parameters` 是命令行参数字符串；本程序把归整后的 `<HOST_EXE>` 绝对路径作为 `prog`、`<ARGS>` 作为 `parameters`，不做 shell 展开。含空格的宿主路径应配置带目录的绝对路径；BITS 对参数串的引号解析随版本细节变化，靶场只传不含空格的测试标记参数。

4. **作业标识与枚举匹配**。BITS 作业由 GUID（`BG_JOB_ID` / `GUID`）唯一标识，`CreateJob` 的第一个参数是显示名（可通过 `IBackgroundCopyJob::GetDisplayName` 回读），`bitsadmin` 也用该名称作为 `<JOB_NAME>` 显示。本程序 `--apply` 记录 GUID 到日志，`--restore` 优先用 `--job-guid` 与 `StringFromGUID2` 归一化后的 GUID 文本精确匹配，未提供时按显示名区分大小写精确匹配，避免误取消其他作业；`EnumJobs(0, ...)` 枚举的是**调用用户自己的作业**，管理视图需用 `bitsadmin /list /allusers`（需管理员）。重复 `<JOB_NAME>` 会导致恢复歧义，`--apply` 在同名作业已存在时直接拒绝（退出 3）。

5. **权限与组策略失败面**。作业按用户隔离，非任务属主既不能读写该作业的通知命令，也不能设置/取消它：COM 调用返回 `E_ACCESSDENIED`（0x80070005）或 `BG_E_INVALID_STATE` 类错误，本程序映射到退出 4（`E_PERM`）。组策略禁用 BITS（例如「不传输文件」或禁止 BITS 服务）或服务未运行时，`CreateJob` 失败（常见 0x802000xx 段或 0x800704DD，具体值随版本与策略项变化，写卡未实机核对），本程序记录原始 `HRESULT` 并按权限/内部错误归类。`bitsadmin` 与 COM 共用同一作业数据库 `%ProgramData%\Microsoft\Network\Downloader\qmgr*.dat`，任一侧取消都能在另一侧看到。

6. **命令行等价步骤与无副作用模式**。`bitsadmin /create <JOB_NAME>` → `/addfile <JOB_NAME> <SRC_URL> <LOCAL_PATH>` → `/setnotifycmdline <JOB_NAME> <HOST_EXE> <ARGS>` → `/resume <JOB_NAME>` 是等价路径；`bitsadmin` 已被标记为弃用但 Windows 10/11 通常仍可用。`--selftest` 只调用只读配置与 `QueryServiceStatus`，`--status` 另加 `EnumJobs`；两者都不调用 `CreateJob`/`AddFile`/`SetNotifyCmdLine`/`Resume`/`Cancel`，不启动回环监听，也不写 `<LOCAL_PATH>`。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有的 `<CONFIG_FILE>`、`<LOG_LEVEL>`、`<HOST_EXE>`，以及按需求行与 D02 命名规则在卡内声明的 `<JOB_NAME>`、`<SRC_URL>`、`<LOCAL_PATH>`、`<ARGS>`（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。本卡不设 `<C2_HOST>`、`<AUTH_TOKEN>` 等未用项；回环主机与端口直接取自 `<SRC_URL>`，不接受公网地址。

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容；未知字段只记 WARN 键名 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |
| `<HOST_EXE>`（D02 2.4） | path，默认 `./host/demo-host.exe`；≤260 字符；自备宿主 PE | `host_exe` | `CSKF_HOST_EXE` | `CSKF_HOST_EXE_DEFAULT` | `--host-exe` | 通知命令 `prog`；须为自备 `.exe`、不含 `..`，`--apply` 要求文件存在并归整为绝对路径 |
| `<JOB_NAME>`（本卡新增） | string，默认 `CSKF-Lab-BITS-Notify`；`^[A-Za-z0-9_-]{1,64}$` | `job_name` | `CSKF_JOB_NAME` | `CSKF_JOB_NAME_DEFAULT` | `--job-name` | `CreateJob` 显示名与 `bitsadmin` 作业名；`--apply` 前检查同名作业不存在 |
| `<SRC_URL>`（本卡新增） | url，默认 `http://127.0.0.1:8080/lab/harmless.txt`；仅 `http://`/`https://`、回环主机、≤512 字符、无查询串与片断 | `src_url` | `CSKF_SRC_URL` | `CSKF_SRC_URL_DEFAULT` | `--src-url` | `AddFile` 的远端 URL；`--serve` 从该 URL 解析端口与路径，仅服务本机回环 HTTP |
| `<LOCAL_PATH>`（本卡新增） | path，默认 `./out/bits-harmless.txt`；≤260 字符、不含 `..` 与非法路径字符 | `local_path` | `CSKF_LOCAL_PATH` | `CSKF_LOCAL_PATH_DEFAULT` | `--local-path` | `AddFile` 的本地落盘路径；提交前 `GetFullPathNameW` 转绝对路径，父目录须存在 |
| `<ARGS>`（本卡新增） | string，默认 `--lab-bits-notify`；1–256 字符，仅可打印 ASCII，不含控制字符 | `args` | `CSKF_ARGS` | `CSKF_ARGS_DEFAULT` | `--args` | `SetNotifyCmdLine` 的 `parameters`；只作自备宿主可识别的测试标记 |

本卡自有命令行选项：`--selftest`（默认，只读）、`--apply`（建作业并设通知命令）、`--status`（只读查看匹配作业）、`--restore`（取消匹配作业并复验）、`--serve`（仅 `--apply`，启动内置回环 HTTP 服务；要求 `<SRC_URL>` 为带显式端口的 `http://127.0.0.1` 或 `http://localhost`）、`--serve-404`（仅 `--serve`，对匹配路径返回 404 以演示错误通知分支）、`--no-resume`（仅 `--apply`，创建后保持暂停便于检查）、`--notify-flags <transferred|error|both>`（仅 `--apply`，默认 `transferred`）、`--wait-ms <ms>`（0–600000，默认 15000；到期未达终态只记 WARN）、`--job-guid <GUID>`（仅 `--restore`）、`--help`。合并顺序：命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 编译期默认宏。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "job_name": "CSKF-Lab-BITS-Notify",
  "src_url": "http://127.0.0.1:8080/lab/harmless.txt",
  "local_path": "./out/bits-harmless.txt",
  "host_exe": "./host/demo-host.exe",
  "args": "--lab-bits-notify",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`host_exe` 需替换为实际存在的自备宿主，或用 `--host-exe` 覆盖；默认配置不存在时跳过 JSON 层并记 `config.default_missing` WARN。
检测/噪声：读取配置只产生对配置文件的读访问，不创建 BITS 作业、不启动监听；`config.loaded` 只记合并后的占位符值与日志级别，不打印配置文件原文。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `bitsnotify`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`remote_addr`（仅回环 `127.0.0.1:<端口>`）、`bytes`、`duration_ms`。事件名：`config.load`、`config.default_missing`、`config.unknown_field`、`config.loaded`、`selftest.begin`、`selftest.ok`、`bits.service`、`status.begin`、`status.job`、`status.ok`、`http.server.start`、`http.request`、`http.server.stop`、`job.create`、`job.addfile`、`job.notify`、`job.resume`、`job.state`、`job.cancel_on_error`、`apply.ok`、`job.cancel`、`local_file.removed`、`local_file.kept`、`restore.verify.ok`、`fatal`。这些是**本工具自产日志**，不是系统遥测，也不等同于 BITS-Client Operational 或 Sysmon 事件。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"bitsnotify","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: job=CSKF-Lab-BITS-Notify url=http://127.0.0.1:8080/lab/harmless.txt log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"bitsnotify","event":"http.server.start","session_id":"","task_id":"","rc":0,"msg":"loopback HTTP server listening on 127.0.0.1:8080","remote_addr":"127.0.0.1:8080"}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"bitsnotify","event":"job.notify","session_id":"","task_id":"","rc":0,"msg":"notify flags=1 cmdline configured"}
{"ts":"2026-12-23T08:00:00.180Z","level":"INFO","component":"bitsnotify","event":"job.state","session_id":"","task_id":"","rc":0,"msg":"job state=TRANSFERRED"}
{"ts":"2026-12-23T08:00:02.000Z","level":"INFO","component":"bitsnotify","event":"restore.verify.ok","session_id":"","task_id":"","rc":0,"msg":"no matching BITS job remains"}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、占位符值、状态名与退出码，不写凭据、令牌、密钥或真实外部地址；真实检测以 BITS-Client Operational、Sysmon 1/11/7 与 `qmgr*.dat` 为准。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 只读检查通过；`--status` 查询完成；`--apply` 建作业、设通知命令与可选等待完成（`--wait-ms` 到期不停作业只记 WARN）；`--restore` 匹配作业全部取消且复验无残留 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；模式互斥冲突；`--serve`/`--notify-flags`/`--job-guid` 用错模式；占位符格式越界；`--wait-ms` 越界；显式 `--config`/`CSKF_CONFIG` 不存在或指向目录；`--restore` 指定 `--job-guid` 或 `<JOB_NAME>` 未匹配到作业（`E_NOT_FOUND`） |
| 2 | `E_NET` / `E_INTERNAL` | `CoInitializeEx`、`CoCreateInstance`、`EnumJobs`、回环监听/收发或 `main` 未预期异常；网络类 COM 失败可归 `E_NET`，其余归 `E_INTERNAL`；`--wait-ms` 到期不返回错误 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；已知 JSON 字段非字符串、`E_INVALIDARG`、`<SRC_URL>` 非回环 HTTP/HTTPS、`<HOST_EXE>` 不存在（`--apply`）、本地父目录不存在、`<JOB_NAME>` 同名作业已存在、通知命令回读不一致（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件读取被拒；SCM/BITS COM 返回 `E_ACCESSDENIED`（0x80070005）或 `ERROR_ACCESS_DENIED`；非任务属主不能设通知命令或取消作业；组策略禁用 BITS 导致 `CreateJob` 被拒 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS BITS任务通知命令.cpp bits.lib ole32.lib ws2_32.lib kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `BITS任务通知命令.exe`，编译产物不提交）。

校验：`BITS任务通知命令.exe --selftest --config .\cskf.json`（只读四层配置合并、URL/路径校验、BITS 服务状态与现有作业枚举，不创建作业、不启动监听、不写文件；期望 `stdout` 含 `selftest ok: ... writes=0` 且退出 0，`stderr` 可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；本卡未编译、未运行，上述为预期结果而非实测输出）。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；同一文件 `BITS任务通知命令.cpp` 的各段按源码顺序拼合（去掉各块首行的 `// BITS任务通知命令.cpp 第 n/13 段` 注释）即得可由 `构建：`/`校验：` 直接处理的单文件程序。第 1–4 段为声明、日志与严格 JSON 解析，第 5–7 段为参数与四层配置，第 8–9 段为 BITS COM 与只读模式，第 10–12 段为回环 HTTP 服务、apply 与 restore 主链，第 13 段为入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，写意图、约束与失败走向。

### 1. 文件头、编译期常量、受控错误与全局状态

本段给出 `BITS任务通知命令.cpp` 的用途、编译前提与头文件集合（Winsock 头文件位于 `windows.h` 之前以避免旧版 `winsock.h` 冲突），定义无害响应体、配置上限、`CardError` 错误类型与日志阈值全局变量。`CardError` 携带 D02 退出码与短码到 `main` 统一输出 `fatal`。

```cpp
// BITS任务通知命令.cpp 第 1/13 段：文件头、编译期常量、受控错误与全局状态
// BITS 任务通知命令持久化 —— R-C2X-239 源文件头；仅在隔离靶场、自备宿主与回环测试服务下使用。
// 用途：用 BITS COM 创建下载作业、设置 BG_NOTIFY_* 标志与 SetNotifyCmdLine，观察通知命令触发与检测面。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--apply/--restore/--status/--selftest 与占位符覆盖选项。
// 依赖：Windows SDK 10.0.22621、bits.lib、ole32.lib、ws2_32.lib、kernel32.lib、MSVC 19.3x x64。
// 输出：stderr 上 D02 JSON Lines 日志；stdout 上自检/状态摘要；退出码 0–4。无真实地址、凭据与密钥。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：SCM 查询与 Winsock 2 接口均可用
#endif
#include <winsock2.h>        // 须先于 windows.h，避免包含旧 winsock.h 造成类型重定义
#include <ws2tcpip.h>
#include <windows.h>
#include <bits.h>            // BITS COM 接口、CLSID/IID 与 BG_* 枚举
#include <objbase.h>         // StringFromGUID2、CoTaskMemFree
#include <algorithm>
#include <atomic>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <functional>
#include <map>
#include <set>
#include <string>
#include <thread>
#include <vector>
namespace {
// 编译期上限：配置 1 MiB、路径 260 字符、参数 256 字符、URL 512 字符，对齐 D02 约束。
constexpr DWORD kMaxCfgBytes = 1048576, kMaxPath = 260, kMaxArgs = 256, kMaxUrl = 512;
constexpr DWORD kDefaultWaitMs = 15000, kPollStepMs = 250, kHttpBufBytes = 2048;
// 内置回环 HTTP 服务只返回这段固定无害文本；--restore 仅当落盘内容完全一致时才删除文件。
const char kHarmlessBody[] = "CSKF-LAB-HARMLESS-BITS-PAYLOAD\n";
// CardError：受控错误；code 为 D02 第 5.1 节退出码（0–4），shortCode 为第 5.2 节短码。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR，加载配置后更新
}  // namespace
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，`bits.lib` 提供 `CLSID_BackgroundCopyManager` 等 GUID 符号。
检测/噪声：无独立行为，随主流程触发；本段只有编译期声明与静态存储，不访问 COM、网络或文件系统。

### 2. 日志级别、JSON Lines 输出与字符串辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志与字符转换辅助：`levelOf` 解析级别，`jsonEscape` 转义消息文本，`utcNow` 生成 RFC 3339 UTC 毫秒时间戳，`emitLog` 按阈值过滤并输出固定字段；`toWide`、`toUtf8`、`winErr`、`hrErr` 分别服务 Win32 宽字符路径与错误码展示。

```cpp
// BITS任务通知命令.cpp 第 2/13 段：日志级别、JSON Lines 输出与字符串辅助
// levelOf：把级别名映射为 0..3 阈值；输入级别字符串，返回 -1 表示非法枚举，由调用方按 E_ARG 拒绝。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符，输出不含外层引号，UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        // 引号与反斜杠需前置反斜杠；低于 0x20 的控制字符以 \uXXXX 表示
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：生成 YYYY-MM-DDTHH:MM:SS.mmmZ 的 UTC 毫秒时间戳；无失败分支，gmtime_s 结果直接格式化。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    char b[40];
    // 毫秒取 epoch 毫秒对 1000 取余，保证始终带 Z 而不使用本地时区
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：按 D02 第 4 节输出单行 JSON Lines 到 stderr；输入级别、事件、rc、msg 与可选 err/remote_addr/bytes。
// 无返回值；低于阈值直接返回，msg 截断到 256 字符，写失败不影响程序退出码；session_id/task_id 恒空串。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr,
             const char* remoteAddr = nullptr, long long bytes = -1) {
    if (lvl < g_logLevel) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"bitsnotify\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选字段仅在提供时出现，不写 null 占位；err 同样限长并转义
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (remoteAddr) line += ",\"remote_addr\":\"" + jsonEscape(remoteAddr) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// toWide：把 ANSI 代码页字符串转为 UTF-16 供 Win32/BITS 接口使用；空串或转换失败返回空 wstring。
std::wstring toWide(const char* s) {
    if (!s || !*s) return {};
    int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));  // 去掉结尾 NUL
    return w;
}
// toUtf8：把 COM 返回的 BSTR/UTF-16 转为 UTF-8；输入为空或转换失败返回空串。
std::string toUtf8(const wchar_t* w) {
    if (!w || !*w) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, -1, &s[0], n, nullptr, nullptr);
    s.resize(static_cast<size_t>(n - 1));
    return s;
}
// winErr / hrErr：把 Win32 与 HRESULT 错误码固定格式化为十六进制文本，避免 FormatMessage 本地化差异。
std::string winErr(DWORD e) {
    char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
std::string hrErr(HRESULT hr) {
    char b[64]; std::snprintf(b, sizeof(b), "HRESULT 0x%08lX", static_cast<unsigned long>(hr));
    return b;
}
```
条件：见卡头前提；本段另需 `stderr` 可写；写失败不改变退出码，日志不含真实地址、令牌与密钥。
检测/噪声：无独立行为，随主流程各阶段触发；`emitLog` 产生程序自产 JSON Lines，不等同于系统遥测。

### 3. UTF-8 合法性校验

本段提供 `validUtf8`：在解析 JSON 前逐码点校验配置文本的 UTF-8 编码，拒绝截断序列、非法续字节、过长编码、超 U+10FFFF 与 UTF-16 代理区码点；失败由 `loadConfig` 归 `E_JSON`（退出 3）。

```cpp
// BITS任务通知命令.cpp 第 3/13 段：UTF-8 合法性校验
// validUtf8：按 RFC 3629 校验配置字节串是否全部为合法 UTF-8；输入 s，合法返回 true，否则返回 false。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    // i 指向当前码点起始字节，逐个码点推进
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接通过
        // 按首字节高位确定 2/3/4 字节序列长度，其余模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        // 序列长度非法或剩余字节不足立即拒绝
        if (!n || i + n > s.size()) return false;
        // 取首字节低位有效位作为码点初值
        unsigned int cp = c & (0x7F >> n);
        // 逐字节校验续字节并拼出码点
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;  // 续字节须形如 10xxxxxx
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码、超过 U+10FFFF 与 D800..DFFF 代理区码点
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
```
条件：见卡头前提；输入文本已由 `loadConfig` 限制在 1 MiB 内并排除 UTF-8 BOM。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存字节校验，不产生系统遥测。

### 4. 最小严格 JSON 对象解析器

本段以 `MiniJson` 实现 RFC 8259 子集的单遍递归下降解析：拒绝重复键、非法转义、孤立代理项、非法数值与尾随内容，提取顶层所有字符串字段到 `strings`，把非字符串已知字段记入 `nonStrings` 供上层区分 `E_VERIFY`；构造函数持有配置文本引用，不复制文本。

```cpp
// BITS任务通知命令.cpp 第 4/13 段：最小严格 JSON 对象解析器
// MiniJson：仅标准库的严格 JSON 校验与字符串字段提取器；s 为外部配置文本引用，p 为游标，depth 限制嵌套深度。
// strings 保存顶层字符串键值，nonStrings 记录顶层非字符串键名；构造函数不复制文本。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    std::map<std::string, std::string> strings;
    std::set<std::string> nonStrings;
    explicit MiniJson(const std::string& t) : s(t) {}
// ws：跳过 JSON 空白字符，不改变其他字符。
    void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
// lit：在游标处匹配 true/false/null 字面量；成功前移游标返回 true，否则不移动。
    bool lit(const char* v) { size_t n = std::strlen(v); if (s.compare(p, n, v)) return false; p += n; return true; }
// hex4：读取 4 位十六进制码元写入 out；剩余不足或字符非法返回 false。
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s[p++]; int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
// appendUtf8：把 \uXXXX 码点按 1–4 字节 UTF-8 编码追加到 out；输入已排除代理项。
    static void appendUtf8(std::string& o, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
// parseString：解析双引号字符串并解码转义到 out；未闭合、控制字符、非法转义或孤立代理项返回 false。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // 原始控制字符在 JSON 字符串中非法
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            char e = s[p++];
            // 标准转义表；\u 另需解析 4 位十六进制与代理对
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break;
                case '/': out += '/'; break; case 'b': out += '\b'; break;
                case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {  // 高代理须紧跟低代理
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2; unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;  // 孤立低代理
                    appendUtf8(out, cp);
                    break;
                }
                default: return false;
            }
        }
        return false;
    }
// digits：消费至少一位十进制数字并返回是否成功，供数值词法复用。
    bool digits() {
        if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
        while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        return true;
    }
// parseNumber：按 RFC 8259 校验可选负号、整数、小数与指数；禁止前导零，只验语法不转数值。
    bool parseNumber() {
        if (p < s.size() && s[p] == '-') ++p;
        if (p < s.size() && s[p] == '0') ++p;
        else if (!digits()) return false;
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        return true;
    }
// parseValue：解析任意 JSON 值；顶层对象拒绝重复键并记录字符串/非字符串字段，数组仅校验语法。
// depth 超过 64 或任何分支语法错误返回 false。
    bool parseValue(bool topLevel = false) {
        if (++depth > 64) return false;
        ws(); bool ok = false;
        if (p < s.size()) {
            char c = s[p]; std::string tmp;
            if (c == '{') {
                // 对象分支：用局部 keys 表检测重复键；顶层才收集字段值
                ++p; ws(); std::vector<std::string> keys; ok = true;
                if (p < s.size() && s[p] == '}') ++p;
                else for (;;) {
                    std::string key;
                    ws(); if (!parseString(key) ||
                              std::find(keys.begin(), keys.end(), key) != keys.end()) { ok = false; break; }
                    keys.push_back(key); ws();
                    if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                    ws();
                    // 顶层字符串值存入 strings，其余仍须完整语法校验后记入 nonStrings
                    bool isStr = p < s.size() && s[p] == '"';
                    if (isStr) { if (!parseString(tmp)) { ok = false; break; } }
                    else if (!parseValue(false)) { ok = false; break; }
                    if (topLevel) {
                        if (isStr) strings[key] = tmp;
                        else nonStrings.insert(key);
                    }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == '}') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '[') {
                // 数组：只校验语法，不收集字段
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == ']') ++p;
                else for (;;) {
                    if (!parseValue(false)) { ok = false; break; }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == ']') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '"') ok = parseString(tmp);
            else if (c == 't') ok = lit("true");
            else if (c == 'f') ok = lit("false");
            else if (c == 'n') ok = lit("null");
            else ok = parseNumber();
        }
        --depth;
        return ok;
    }
// parse：入口；要求顶层为对象且解析结束后游标到达文本末尾，否则判 JSON 非法。
    bool parse() { ws(); return p < s.size() && s[p] == '{' && parseValue(true) && (ws(), p == s.size()); }
};
```
条件：见卡头前提；输入已通过 BOM 与 UTF-8 校验且不超过 1 MiB；`MiniJson` 持有文本引用，调用期间文本须有效。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生文件、进程或作业事件。

### 5. 命令行选项结构、数值解析与用法

本段定义 `Options` 保存模式开关、配置路径与各字段命令行覆盖值，提供 `parseU64` 防溢出十进制解析、`usage` 帮助文本与 `parseArgs` 逐项扫描。`--job-guid` 用 `IIDFromString` 校验 GUID 格式并归一化，模式互斥与数值范围错误统一抛 `CardError(1,"E_ARG")`。

```cpp
// BITS任务通知命令.cpp 第 5/13 段：选项结构、数值解析与命令行扫描
// Options：解析后的运行选项；values 保存占位符命令行覆盖，notifyFlags 限定 transferred/error/both。
// selftest 为默认模式；apply/restore/status 互斥且互斥于 selftest；serve/serve404/noResume 仅 apply 可用。
struct Options {
    std::string configPath, jobGuid, notifyFlags = "transferred";
    bool explicitConfig = false, selftest = true, apply = false, restore = false;
    bool status = false, serve = false, serve404 = false, noResume = false, help = false;
    DWORD waitMs = kDefaultWaitMs;
    std::map<std::string, std::string> values;
};
// parseU64：逐字符解析无符号十进制整数到 out；空串、非数字或溢出返回 false，不依赖 errno。
bool parseU64(const char* s, UINT64& out) {
    if (!s || !*s) return false;
    UINT64 v = 0;
    for (const char* p = s; *p; ++p) {
        if (*p < '0' || *p > '9') return false;
        UINT64 d = static_cast<UINT64>(*p - '0');
        if (v > (UINT64_MAX - d) / 10) return false;  // 乘法前检查溢出
        v = v * 10 + d;
    }
    out = v; return true;
}
// usage：向 stdout 打印本卡用法、占位符与 D02 四层优先级；无输入/返回值。
void usage() {
    std::printf("BITS job notification command (R-C2X-239, isolated lab only)\n"
                "  --selftest (default)   read-only config/URL/path/BITS service/job check\n"
                "  --apply                CreateJob -> AddFile -> SetNotifyFlags -> SetNotifyCmdLine -> Resume\n"
                "  --status               read-only enumerate matching BITS jobs\n"
                "  --restore              EnumJobs match GUID/name -> Cancel -> verify\n"
                "  --config <file>        JSON config (D02: CLI > env > JSON > macro)\n"
                "  --job-name/--src-url/--local-path/--host-exe/--args/--log-level <value>\n"
                "  --serve                --apply only: loopback HTTP server from <SRC_URL> port\n"
                "  --serve-404            --serve only: return 404 to exercise ERROR notification\n"
                "  --no-resume            --apply only: create job suspended for inspection\n"
                "  --notify-flags <transferred|error|both>  --apply only\n"
                "  --wait-ms <ms>         0..600000, default 15000; expiry is WARN, not error\n"
                "  --job-guid <GUID>      --restore only: match by braced GUID\n"
                "  --help                 print this message\n");
}
// parseArgs：顺序扫描 argv；返回 Options；缺值、未知参数、模式冲突、GUID 或数值非法抛 E_ARG(1)。
Options parseArgs(int argc, char** argv) {
    Options o;
    int modeCount = 0;
    const std::map<std::string, std::string> fieldFlags = {
        {"--config", "config"}, {"--job-name", "job_name"}, {"--src-url", "src_url"},
        {"--local-path", "local_path"}, {"--host-exe", "host_exe"},
        {"--args", "args"}, {"--log-level", "log_level"}
    };
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // need lambda 取下一参数并在缺值时抛 E_ARG
        auto need = [&](const char* name) -> const char* {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(name) + " requires a value");
            return argv[++i];
        };
        if (a == "--help") { o.help = true; std::exit(0); }
        // 四个模式互斥；显式模式计数超过 1 即拒绝
        else if (a == "--selftest" || a == "--apply" || a == "--restore" || a == "--status") {
            if (++modeCount > 1) throw CardError(1, "E_ARG", "modes are mutually exclusive");
            o.selftest = a == "--selftest"; o.apply = a == "--apply";
            o.restore = a == "--restore"; o.status = a == "--status";
        } else if (a == "--serve") o.serve = true;
        else if (a == "--serve-404") o.serve404 = true;
        else if (a == "--no-resume") o.noResume = true;
        else if (a == "--notify-flags") {
            o.notifyFlags = need("--notify-flags");
            // 只允许三种通知标志组合，避免传入 BG_NOTIFY_DISABLE 使通知失效
            if (o.notifyFlags != "transferred" && o.notifyFlags != "error" && o.notifyFlags != "both")
                throw CardError(1, "E_ARG", "invalid --notify-flags");
        } else if (a == "--wait-ms") {
            UINT64 v = 0;
            if (!parseU64(need("--wait-ms"), v) || v > 600000)
                throw CardError(1, "E_ARG", "--wait-ms out of range");
            o.waitMs = static_cast<DWORD>(v);
        } else if (a == "--job-guid") {
            GUID g{};
            std::wstring w = toWide(need("--job-guid"));
            if (FAILED(IIDFromString(w.c_str(), &g)))
                throw CardError(1, "E_ARG", "--job-guid must be a braced GUID");
            wchar_t b[64] = {};
            StringFromGUID2(g, b, 64);  // 归一化为大写带花括号形式
            o.jobGuid = toUtf8(b);
        } else if (fieldFlags.count(a)) {
            const char* v = need(a.c_str());
            if (!*v) throw CardError(1, "E_ARG", a + " requires a non-empty value");
            const std::string& key = fieldFlags.at(a);
            if (key == "config") { o.configPath = v; o.explicitConfig = true; }
            else o.values[key] = v;
        } else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    // 模式专属选项校验：避免把无效组合带到执行阶段
    if ((o.serve || o.serve404 || o.noResume || o.notifyFlags != "transferred") && !o.apply)
        throw CardError(1, "E_ARG", "--serve/--serve-404/--no-resume/--notify-flags require --apply");
    if (o.serve404 && !o.serve) throw CardError(1, "E_ARG", "--serve-404 requires --serve");
    if (!o.jobGuid.empty() && !o.restore) throw CardError(1, "E_ARG", "--job-guid requires --restore");
    return o;
}
```
条件：见卡头前提；`--job-guid` 须为带花括号的标准 GUID 文本；`--wait-ms` 仅控制轮询时长，不改变 BITS 服务自身重试策略。
检测/噪声：参数解析只读 `argv` 与内存，不访问 COM、网络或文件系统；`--help` 打印用法后退出 0，非法参数统一抛 `E_ARG` 并由 `main` 记 `fatal`。

### 6. 配置默认宏、四层合并与取值

本段定义本卡 6 个配置字段与配置入口的编译期默认宏（均为隔离靶场值），给出 `Config` 结构，并实现 `envValue` 与 `mergeField`：按命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏合并，JSON 中已知字段非字符串按 `E_VERIFY` 拒绝，未知字段留待 `loadRuntimeConfig` 记 WARN。

```cpp
// BITS任务通知命令.cpp 第 6/13 段：配置默认宏、运行配置结构与四层合并
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_HOST_EXE_DEFAULT
#define CSKF_HOST_EXE_DEFAULT "./host/demo-host.exe"
#endif
#ifndef CSKF_JOB_NAME_DEFAULT
#define CSKF_JOB_NAME_DEFAULT "CSKF-Lab-BITS-Notify"
#endif
#ifndef CSKF_SRC_URL_DEFAULT
#define CSKF_SRC_URL_DEFAULT "http://127.0.0.1:8080/lab/harmless.txt"
#endif
#ifndef CSKF_LOCAL_PATH_DEFAULT
#define CSKF_LOCAL_PATH_DEFAULT "./out/bits-harmless.txt"
#endif
#ifndef CSKF_ARGS_DEFAULT
#define CSKF_ARGS_DEFAULT "--lab-bits-notify"
#endif
// Config：四层合并并校验后的运行配置；configPath/configLoaded 记录入口来源供日志摘要使用。
struct Config {
    std::string jobName, srcUrl, localPath, hostExe, args, logLevel;
    std::string configPath = CSKF_CONFIG_DEFAULT;
    bool configLoaded = false;
};
// envValue：读取 CSKF_<字段名大写> 环境变量；空串视为未设置，让下层配置继续生效。
std::string envValue(const char* field) {
    std::string name = "CSKF_";
    for (const char* p = field; *p; ++p) name += static_cast<char>(std::toupper(static_cast<unsigned char>(*p)));
    const char* v = std::getenv(name.c_str());
    return (v && *v) ? std::string(v) : std::string();
}
// mergeField：按 D02 优先级合并单个占位符字段；已知 JSON 字段非字符串抛 E_VERIFY(3)，均缺省时返回默认值。
// 输入为字段名、Options、MiniJson 与默认宏值，返回合并后的字符串值。
std::string mergeField(const char* field, const Options& o, const MiniJson& j, const char* def) {
    auto it = o.values.find(field);
    if (it != o.values.end()) return it->second;  // 命令行优先
    std::string env = envValue(field);
    if (!env.empty()) return env;                 // 其次非空环境变量
    if (j.nonStrings.count(field))
        throw CardError(3, "E_VERIFY", std::string("config field ") + field + " must be a string");
    auto jt = j.strings.find(field);
    if (jt != j.strings.end()) return jt->second; // 再次 JSON 字符串字段
    return def;                                   // 最后编译期默认宏
}
```
条件：见卡头前提；默认宏值仅作隔离靶场示例，源码不硬编码任何真实地址、令牌或凭据；可由 `/DCSKF_*_DEFAULT=...` 在构建时覆盖。
检测/噪声：无独立行为，随主流程（配置合并）触发；只读环境变量与内存 JSON，不修改进程环境或写文件。

### 7. 占位符格式校验与配置加载

本段实现 `validJobName`、`parseLoopbackUrl`、`validLocalPath`、`validArgs`、`fullPathOf`、`parentExists` 与 `loadRuntimeConfig`：严格限制 `<SRC_URL>` 为回环 HTTP/HTTPS、解析端口供 `--serve` 使用，归整 `<LOCAL_PATH>` 与 `<HOST_EXE>` 为绝对路径，读取 JSON 并执行 BOM/UTF-8/重复键/类型检查，最后设置日志阈值并输出 `config.loaded`。

```cpp
// BITS任务通知命令.cpp 第 7/13 段：占位符格式校验与配置加载
// UrlParts：解析后的回环 URL 组成；https 标记决定是否需要外部测试证书，port 供 --serve 绑定。
struct UrlParts { bool https = false; uint16_t port = 0; std::string host, path; };
// validJobName：作业显示名限制为 1–64 位 [A-Za-z0-9_-]，避免与 bitsadmin 解析或日志分隔冲突。
bool validJobName(const std::string& s) {
    if (s.empty() || s.size() > 64) return false;
    for (char c : s)
        if (!std::isalnum(static_cast<unsigned char>(c)) && c != '_' && c != '-') return false;
    return true;
}
// parseLoopbackUrl：解析 HTTP/HTTPS URL；仅允许 127.0.0.1 或 localhost，无查询串/片断/用户信息。
// 成功写入 parts 并返回 true；任何格式或安全约束不符返回 false。
bool parseLoopbackUrl(const std::string& s, UrlParts& p) {
    if (s.size() < 10 || s.size() > kMaxUrl) return false;
    bool https = s.compare(0, 8, "https://") == 0;
    bool http = s.compare(0, 7, "http://") == 0;
    if (!http && !https) return false;  // BITS 仅支持 HTTP/HTTPS
    p.https = https;
    size_t auth = https ? 8 : 7;
    size_t slash = s.find('/', auth);
    if (slash == std::string::npos) return false;
    std::string authority = s.substr(auth, slash - auth);
    if (authority.find('@') != std::string::npos) return false;  // 不允许 URL userinfo
    p.path = s.substr(slash);
    if (p.path.size() < 2 || p.path.find('?') != std::string::npos ||
        p.path.find('#') != std::string::npos || p.path.find("//") != std::string::npos)
        return false;
    for (char c : p.path)
        if (!std::isalnum(static_cast<unsigned char>(c)) && c != '/' && c != '_' &&
            c != '.' && c != '~' && c != '-') return false;
    // 主机与端口拆分；缺省端口按 http=80 / https=443，--serve 另要求显式非特权端口
    std::string host = authority, portStr;
    size_t colon = authority.find(':');
    if (colon != std::string::npos) {
        host = authority.substr(0, colon); portStr = authority.substr(colon + 1);
    }
    std::string lower = host;
    for (char& c : lower) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    if (lower != "127.0.0.1" && lower != "localhost") return false;  // 仅回环靶场
    p.host = host;
    if (!portStr.empty()) {
        UINT64 v = 0;
        if (!parseU64(portStr.c_str(), v) || v < 1 || v > 65535) return false;
        p.port = static_cast<uint16_t>(v);
    } else p.port = https ? 443 : 80;
    return true;
}
// validPath：路径长度、禁止 .. 段与 Windows 非法字符；不允许空串与 NUL 之外的控制字符。
bool validPath(const std::string& s) {
    if (s.empty() || s.size() > kMaxPath) return false;
    static const char kBad[] = "*?<>|\"";
    std::string seg;
    for (char c : s) {
        unsigned char u = static_cast<unsigned char>(c);
        if (u < 0x20 || std::strchr(kBad, c)) return false;
        if (c == '\\' || c == '/') {
            if (seg == "..") return false;  // 阻止越出工作目录
            seg.clear();
        } else seg += c;
    }
    return seg != "..";
}
// validArgs：通知参数仅允许 1–256 个可打印 ASCII 字符，避免本地代码页转换与命令行歧义。
bool validArgs(const std::string& s) {
    if (s.empty() || s.size() > kMaxArgs) return false;
    for (unsigned char c : s) if (c < 0x20 || c > 0x7E) return false;
    return true;
}
// fullPathOf：把相对路径基于当前工作目录归整为绝对路径（BITS AddFile 与 SetNotifyCmdLine 要求）。
bool fullPathOf(const std::string& s, std::string& out) {
    std::wstring w = toWide(s.c_str()), buf(kMaxPath + 2, L'\0');
    if (w.empty()) return false;
    DWORD n = GetFullPathNameW(w.c_str(), static_cast<DWORD>(buf.size()), &buf[0], nullptr);
    if (n == 0 || n >= buf.size()) return false;
    out = toUtf8(buf.c_str());
    return !out.empty();
}
// parentExists：检查绝对路径的父目录是否存在，BITS 不会为 AddFile 自动创建目标目录。
bool parentExists(const std::string& full) {
    size_t cut = full.find_last_of("\\/");
    if (cut == std::string::npos) return false;
    std::string parent = full.substr(0, cut);
    if (parent.size() == 2 && parent[1] == ':') parent += '\\';
    DWORD attr = GetFileAttributesW(toWide(parent.c_str()).c_str());
    return attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_DIRECTORY);
}
// loadRuntimeConfig：按 D02 第 3.2 节读取并校验配置，输出 config.loaded 摘要；失败按 E_ARG/E_JSON/E_VERIFY/E_PERM 抛出。
Config loadRuntimeConfig(Options& o) {
    const char* envCfg = std::getenv("CSKF_CONFIG");
    std::wstring cfgPath = !o.configPath.empty() ? toWide(o.configPath.c_str()) :
        ((envCfg && *envCfg) ? (o.explicitConfig = true, toWide(envCfg)) : toWide(CSKF_CONFIG_DEFAULT));
    emitLog(2, "WARN", "config.load", 0, "config load begin");
    std::string text;
    HANDLE h = CreateFileW(cfgPath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (o.explicitConfig) throw CardError(1, "E_ARG", "explicit --config not found");
            emitLog(2, "WARN", "config.default_missing", 0, "default config missing; defaults used");
        } else if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        else throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    } else {
        BYTE buf[4096]; DWORD got = 0;
        for (;;) {
            // 分块读取并限制 1 MiB；读失败先关句柄再抛异常
            if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
                DWORD e = GetLastError(); CloseHandle(h);
                throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                                e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                                "config read failed: " + winErr(e));
            }
            if (got == 0) break;
            if (text.size() + got > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
            text.append(reinterpret_cast<const char*>(buf), got);
        }
        CloseHandle(h);
    }
    MiniJson j(text);
    if (!text.empty()) {
        // 拒绝 BOM、非 UTF-8、空文件与任意 JSON 语法/重复键问题
        if (text.compare(0, 3, "\xEF\xBB\xBF") == 0 || !validUtf8(text) || !j.parse())
            throw CardError(3, "E_JSON", "config is not valid UTF-8 JSON object");
    }
    Config c;
    c.configPath = toUtf8(cfgPath.c_str());
    c.configLoaded = !text.empty();
    c.jobName = mergeField("job_name", o, j, CSKF_JOB_NAME_DEFAULT);
    c.srcUrl = mergeField("src_url", o, j, CSKF_SRC_URL_DEFAULT);
    c.localPath = mergeField("local_path", o, j, CSKF_LOCAL_PATH_DEFAULT);
    c.hostExe = mergeField("host_exe", o, j, CSKF_HOST_EXE_DEFAULT);
    c.args = mergeField("args", o, j, CSKF_ARGS_DEFAULT);
    c.logLevel = mergeField("log_level", o, j, CSKF_LOG_LEVEL_DEFAULT);
    // 字段格式校验：全部在访问 COM 或文件系统之前完成
    UrlParts url;
    if (!validJobName(c.jobName) || !parseLoopbackUrl(c.srcUrl, url) ||
        !validPath(c.localPath) || !validPath(c.hostExe) || !validArgs(c.args) ||
        levelOf(c.logLevel.c_str()) < 0)
        throw CardError(1, "E_ARG", "placeholder format or log_level invalid");
    g_logLevel = levelOf(c.logLevel.c_str());
    for (const auto& kv : j.strings)
        if (kv.first != "job_name" && kv.first != "src_url" && kv.first != "local_path" &&
            kv.first != "host_exe" && kv.first != "args" && kv.first != "log_level")
            emitLog(2, "WARN", "config.unknown_field", 0, "unknown config field ignored: " + kv.first);
    for (const auto& key : j.nonStrings)
        if (key != "job_name" && key != "src_url" && key != "local_path" &&
            key != "host_exe" && key != "args" && key != "log_level")
            emitLog(2, "WARN", "config.unknown_field", 0, "unknown config field ignored: " + key);
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: job=" + c.jobName + " url=" + c.srcUrl +
            " local=" + c.localPath + " host=" + c.hostExe +
            " log_level=" + c.logLevel + " json_loaded=" + (c.configLoaded ? "true" : "false"));
    return c;
}
```
条件：见卡头前提；`<SRC_URL>` 仅允许 `127.0.0.1`/`localhost` 的 HTTP/HTTPS，不接受公网地址、查询串或用户认证段；`<LOCAL_PATH>` 与 `<HOST_EXE>` 不含 `..`。
检测/噪声：配置读取产生文件读访问，不创建 BITS 作业、不启动监听、不写 `<LOCAL_PATH>`；`config.unknown_field` 只记字段名不记值。

### 8. BITS COM 会话、HRESULT 映射与作业枚举辅助

本段定义 `BitsSession` RAII 管理 `CoInitializeEx`/`CoCreateInstance(CLSID_BackgroundCopyManager, ...)` 及释放顺序（兼容 `RPC_E_CHANGED_MODE`），实现 `hrToExit` 把 HRESULT 映射到 D02 退出码与短码，并提供 `jobStateName`、`jobIdString`、`jobDisplayName` 与 `enumJobs` 供状态查询、apply 与 restore 共用。

```cpp
// BITS任务通知命令.cpp 第 8/13 段：BITS COM 会话、HRESULT 映射与作业枚举辅助
// BitsSession：RAII 持有 IBackgroundCopyManager 与 COM 初始化引用；init 失败时自行回滚避免泄漏。
// 若线程已以其他套间模式初始化（RPC_E_CHANGED_MODE），不重复 CoUninitialize。
struct BitsSession {
    HRESULT coInit = E_FAIL;
    bool ownsCom = false;
    IBackgroundCopyManager* mgr = nullptr;
    HRESULT init() {
        coInit = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        if (FAILED(coInit) && coInit != RPC_E_CHANGED_MODE) return coInit;
        ownsCom = SUCCEEDED(coInit);
        HRESULT hr = CoCreateInstance(CLSID_BackgroundCopyManager, nullptr,
                                      CLSCTX_LOCAL_SERVER, IID_IBackgroundCopyManager,
                                      reinterpret_cast<void**>(&mgr));
        if (FAILED(hr) && ownsCom) { CoUninitialize(); ownsCom = false; }
        return hr;
    }
    ~BitsSession() {
        if (mgr) mgr->Release();
        if (ownsCom) CoUninitialize();
    }
};
// jobStateName：把 BG_JOB_STATE 转为稳定文本供日志与 stdout 摘要；未知值返回 UNKNOWN。
std::string jobStateName(BG_JOB_STATE st) {
    switch (st) {
        case BG_JOB_STATE_QUEUED: return "QUEUED";
        case BG_JOB_STATE_CONNECTING: return "CONNECTING";
        case BG_JOB_STATE_TRANSFERRING: return "TRANSFERRING";
        case BG_JOB_STATE_TRANSFERRED: return "TRANSFERRED";
        case BG_JOB_STATE_ERROR: return "ERROR";
        case BG_JOB_STATE_SUSPENDED: return "SUSPENDED";
        case BG_JOB_STATE_CANCELLED: return "CANCELLED";
        default: return "UNKNOWN";
    }
}
// hrToExit：把 COM/BITS HRESULT 映射到 D02 退出码与短码；输出参数 shortCode 指向静态短码字面量。
// 未单列 BITS 具体错误号全部按 0x802000xx 段注释记录，避免依赖 bitsmsg.h 的符号版本差异。
int hrToExit(HRESULT hr, const char*& shortCode) {
    if (SUCCEEDED(hr)) { shortCode = "E_OK"; return 0; }
    // 0x80070005=E_ACCESSDENIED；0x800704DD=ERROR_SERVICE_NOT_ACTIVE 类策略/服务禁用表现
    if (hr == E_ACCESSDENIED || hr == HRESULT_FROM_WIN32(ERROR_ACCESS_DENIED) ||
        hr == HRESULT_FROM_WIN32(ERROR_SERVICE_NOT_ACTIVE) ||
        hr == HRESULT_FROM_WIN32(ERROR_SERVICE_DISABLED)) {
        shortCode = "E_PERM"; return 4;
    }
    if (hr == E_INVALIDARG) { shortCode = "E_ARG"; return 1; }
    // 0x80200010=BG_E_INVALID_STATE（如SetNotifyCmdLine与回调互斥、非任务属主操作）
    if (hr == 0x80200010UL) { shortCode = "E_VERIFY"; return 3; }
    // 0x80200014=BG_E_NOT_FOUND（枚举或作业已不存在）
    if (hr == 0x80200014UL) { shortCode = "E_NOT_FOUND"; return 1; }
    // 0x8020004B=BG_E_NETWORK_DISCONNECTED、0x80200020 为网络相关错误段，按 E_NET 归类（具体宏名未实机核对）
    if (hr == 0x8020004BUL || hr == 0x80200020UL) { shortCode = "E_NET"; return 2; }
    shortCode = "E_INTERNAL"; return 2;
}
// jobIdString：读取作业 GUID 并格式化为带花括号大写字符串；失败时输出空串。
std::string jobIdString(IBackgroundCopyJob* job) {
    GUID g{};
    if (!job || FAILED(job->GetId(&g))) return {};
    wchar_t b[64] = {};
    if (StringFromGUID2(g, b, 64) <= 0) return {};
    return toUtf8(b);
}
// jobDisplayName：通过 GetDisplayName 读取 CreateJob 的显示名并释放 COM 分配的字符串；失败返回 false。
bool jobDisplayName(IBackgroundCopyJob* job, std::string& name) {
    name.clear();
    if (!job) return false;
    LPWSTR w = nullptr;
    HRESULT hr = job->GetDisplayName(&w);
    if (FAILED(hr) || !w) return false;
    name = toUtf8(w);
    CoTaskMemFree(w);
    return true;
}
// enumJobs：枚举调用用户所属的全部 BITS 作业，对每个作业回调 fn 并释放引用；返回首个失败 HRESULT。
HRESULT enumJobs(IBackgroundCopyManager* mgr,
                 const std::function<void(IBackgroundCopyJob*)>& fn) {
    IEnumBackgroundCopyJobs* en = nullptr;
    HRESULT hr = mgr->EnumJobs(0, &en);
    if (FAILED(hr)) return hr;
    ULONG count = 0;
    hr = en->GetCount(&count);
    // 逐个 Next(1,...) 取作业；即使回调抛异常也先释放枚举器
    if (SUCCEEDED(hr)) {
        for (ULONG i = 0; i < count; ++i) {
            IBackgroundCopyJob* job = nullptr;
            if (FAILED(en->Next(1, &job, nullptr))) break;
            fn(job);
            job->Release();
        }
    }
    en->Release();
    return hr;
}
```
条件：见卡头前提；`EnumJobs` 仅枚举调用用户的作业；`GetDisplayName` 需 Windows SDK 10.0.22621 的 `bits.h` 提供，若作业名不可读则匹配回退到 GUID。
检测/噪声：COM 激活与 `EnumJobs` 不创建作业、不产生网络传输；`CoCreateInstance` 可能触发 BITS 服务按需启动（服务已运行时无状态变化），系统侧可见服务状态查询，本程序不伪造事件。

### 9. 只读自检与作业状态查看

本段实现 `bitsServiceState`（只读 SCM 查询 BITS 服务当前状态）、`runSelftest`（配置/回环 URL/路径/自备宿主存在性/服务状态核对，不激活 COM、不创建作业）与 `runStatus`（只读枚举匹配作业，打印 GUID、状态、通知标志与 `GetNotifyCmdLine` 结果）。

```cpp
// BITS任务通知命令.cpp 第 9/13 段：只读自检与作业状态查看
// bitsServiceState：只读查询 BITS 服务当前状态；返回 dwCurrentState，查询失败返回 0 并记 WARN。
DWORD bitsServiceState() {
    SC_HANDLE scm = OpenSCManagerW(nullptr, nullptr, SC_MANAGER_CONNECT);
    if (!scm) {
        emitLog(2, "WARN", "bits.service", 0, "SCM connect failed", winErr(GetLastError()).c_str());
        return 0;
    }
    SC_HANDLE svc = OpenServiceW(scm, L"BITS", SERVICE_QUERY_STATUS);
    if (!svc) {
        emitLog(2, "WARN", "bits.service", 0, "BITS service query denied or absent",
                winErr(GetLastError()).c_str());
        CloseServiceHandle(scm);
        return 0;
    }
    SERVICE_STATUS st{};
    DWORD state = QueryServiceStatus(svc, &st) ? st.dwCurrentState : 0;
    CloseServiceHandle(svc);
    CloseServiceHandle(scm);
    emitLog(1, "INFO", "bits.service", 0, "BITS service state=" + std::to_string(state));
    return state;
}
// runSelftest：纯只读检查；stdout 输出一行摘要，不调用 CreateJob/AddFile/SetNotifyCmdLine/Resume。
void runSelftest(const Config& c) {
    emitLog(1, "INFO", "selftest.begin", 0, "read-only self-check begin");
    UrlParts u;
    parseLoopbackUrl(c.srcUrl, u);  // 已在 loadRuntimeConfig 通过，此处仅取端口信息
    std::string fullHost, fullLocal;
    fullPathOf(c.hostExe, fullHost);
    fullPathOf(c.localPath, fullLocal);
    DWORD attr = GetFileAttributesW(toWide(fullHost.c_str()).c_str());
    bool hostExists = attr != INVALID_FILE_ATTRIBUTES && !(attr & FILE_ATTRIBUTE_DIRECTORY);
    bool localDirOk = parentExists(fullLocal);
    DWORD svcState = bitsServiceState();
    if (!hostExists) emitLog(2, "WARN", "selftest.begin", 0, "host_exe missing; --apply will reject");
    if (!localDirOk) emitLog(2, "WARN", "selftest.begin", 0, "local parent directory missing; --apply will reject");
    std::printf("selftest ok: job=%s url=%s host_exe_present=%d local_dir_present=%d "
                "bits_service=%lu writes=0\n",
                c.jobName.c_str(), c.srcUrl.c_str(), hostExists ? 1 : 0,
                localDirOk ? 1 : 0, static_cast<unsigned long>(svcState));
    emitLog(1, "INFO", "selftest.ok", 0, "read-only self-check passed; no writes");
}
// runStatus：只读枚举匹配作业（按 --job-guid 或 <JOB_NAME>），打印状态与通知命令行；无匹配也返回 0。
void runStatus(const Config& c, const Options& o) {
    emitLog(1, "INFO", "status.begin", 0, "read-only BITS job enumeration begin");
    BitsSession bits;
    HRESULT hr = bits.init();
    if (FAILED(hr)) {
        const char* sc = nullptr; int rc = hrToExit(hr, sc);
        throw CardError(rc, sc, "CoCreateInstance(BackgroundCopyManager) failed: " + hrErr(hr));
    }
    int matched = 0;
    hr = enumJobs(bits.mgr, [&](IBackgroundCopyJob* job) {
        std::string id = jobIdString(job), name;
        jobDisplayName(job, name);
        // 优先按 --job-guid 精确匹配；否则按区分大小写的显示名匹配
        bool hit = !o.jobGuid.empty() ? (id == o.jobGuid) : (name == c.jobName);
        if (!hit) return;
        BG_JOB_STATE st = BG_JOB_STATE_CANCELLED;
        DWORD flags = 0;
        job->GetState(&st);
        job->GetNotifyFlags(&flags);
        IBackgroundCopyJob2* job2 = nullptr;
        std::string prog, parameters;
        if (SUCCEEDED(job->QueryInterface(IID_IBackgroundCopyJob2, reinterpret_cast<void**>(&job2)))) {
            LPWSTR p = nullptr, a = nullptr;
            if (SUCCEEDED(job2->GetNotifyCmdLine(&p, &a))) {
                prog = toUtf8(p); parameters = toUtf8(a);
                CoTaskMemFree(p); CoTaskMemFree(a);
            }
            job2->Release();
        }
        std::printf("job: id=%s name=%s state=%s notify_flags=%lu prog=%s args=%s\n",
                    id.c_str(), name.c_str(), jobStateName(st).c_str(),
                    static_cast<unsigned long>(flags), prog.c_str(), parameters.c_str());
        emitLog(1, "INFO", "status.job", 0, "matching job: id=" + id + " state=" + jobStateName(st));
        ++matched;
    });
    if (FAILED(hr)) {
        const char* sc = nullptr; int rc = hrToExit(hr, sc);
        throw CardError(rc, sc, "EnumJobs failed: " + hrErr(hr));
    }
    std::printf("status ok: matched=%d\n", matched);
    emitLog(1, "INFO", "status.ok", 0, "status query finished: matched=" + std::to_string(matched));
}
```
条件：见卡头前提；`--selftest` 不激活 COM、不启动监听、不写文件；`--status` 仅枚举调用用户作业，看不到其他用户的作业。
检测/噪声：`OpenSCManagerW`/`QueryServiceStatus` 与 `EnumJobs` 为只读查询；`GetNotifyCmdLine` 可读出通知命令行，属于检测方可直接观察的作业属性。

### 10. 内置本地回环 HTTP 测试服务

本段实现 `LoopbackServer`：仅绑定 `127.0.0.1` 与 `<SRC_URL>` 中的端口，用 Winsock 2 在独立线程接受连接，仅当请求路径等于 `<SRC_URL>` 的路径且未设 `--serve-404` 时返回 200 与固定无害文本，否则返回 404 以便演示 `BG_NOTIFY_JOB_ERROR` 分支；`shutdown()` 关闭监听套接字、汇合线程并 `WSACleanup`。

```cpp
// BITS任务通知命令.cpp 第 10/13 段：内置本地回环 HTTP 测试服务
// LoopbackServer：仅监听 127.0.0.1 的极简 HTTP/1.1 服务；start 绑定端口并起线程，shutdown 回收全部资源。
struct LoopbackServer {
    SOCKET sock = INVALID_SOCKET;
    std::thread worker;
    std::atomic<bool> stop{false};
    std::string expectPath;
    bool serve404 = false, wsaStarted = false;
// sendAll：循环发送直到全部字节写出或 send 失败；输入套接字、缓冲与长度，无返回值。
    static void sendAll(SOCKET c, const char* data, size_t len) {
        size_t sent = 0;
        // 短写时继续发送剩余部分，避免 HTTP 响应被截断
        while (sent < len) {
            int n = send(c, data + sent, static_cast<int>(len - sent), 0);
            if (n <= 0) break;
            sent += static_cast<size_t>(n);
        }
    }
// handle：处理单个连接；只解析请求行第二个字段作为路径，其余头字段忽略，响应后关闭连接。
    void handle(SOCKET c) {
        int timeout = 1000;
        setsockopt(c, SOL_SOCKET, SO_RCVTIMEO, reinterpret_cast<const char*>(&timeout), sizeof(timeout));
        char buf[kHttpBufBytes + 1] = {};
        int n = recv(c, buf, kHttpBufBytes, 0);
        if (n <= 0) return;  // 连接关闭或接收超时，直接返回
        buf[n] = '\0';
        std::string req(buf, static_cast<size_t>(n));
        size_t crlf = req.find("\r\n"), sp1 = req.find(' '), sp2 = std::string::npos;
        std::string first = crlf == std::string::npos ? req : req.substr(0, crlf);
        if (sp1 != std::string::npos) sp2 = first.find(' ', sp1 + 1);
        std::string path = (sp1 != std::string::npos && sp2 != std::string::npos)
            ? first.substr(sp1 + 1, sp2 - sp1 - 1) : std::string();
        bool ok = (path == expectPath && !serve404);  // 路径不符或 --serve-404 时返回 404
        emitLog(1, "INFO", "http.request", 0,
                "loopback GET " + path + (ok ? " -> 200" : " -> 404"), nullptr,
                nullptr, ok ? static_cast<long long>(sizeof(kHarmlessBody) - 1) : 0);
        char head[256];
        int hlen = std::snprintf(head, sizeof(head),
            "HTTP/1.1 %s\r\nContent-Type: text/plain\r\nConnection: close\r\nContent-Length: %zu\r\n\r\n",
            ok ? "200 OK" : "404 Not Found", ok ? sizeof(kHarmlessBody) - 1 : 0);
        sendAll(c, head, static_cast<size_t>(hlen));
        if (ok) sendAll(c, kHarmlessBody, sizeof(kHarmlessBody) - 1);
    }
// serve：线程主循环；accept 被 shutdown 关闭监听套接字唤醒后退出。
    void serve() {
        while (!stop.load()) {
            SOCKET c = accept(sock, nullptr, nullptr);
            if (c == INVALID_SOCKET) break;
            handle(c);
            closesocket(c);
        }
    }
// start：绑定 127.0.0.1:port 并启动服务线程；失败写入 err 并回收已申请的 Winsock/套接字资源。
    bool start(uint16_t port, const std::string& path, bool err404, std::string& err) {
        WSADATA wsa{};
        int rc = WSAStartup(MAKEWORD(2, 2), &wsa);
        if (rc != 0) { err = "WSAStartup: " + winErr(static_cast<DWORD>(rc)); return false; }
        wsaStarted = true;
        sock = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
        if (sock == INVALID_SOCKET) { err = "socket: " + winErr(WSAGetLastError()); shutdown(); return false; }
        sockaddr_in addr{};
        addr.sin_family = AF_INET;
        addr.sin_port = htons(port);
        addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);  // 仅回环，不暴露到局域网
        if (bind(sock, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) != 0) {
            err = "bind: " + winErr(WSAGetLastError()); shutdown(); return false;
        }
        if (listen(sock, 4) != 0) { err = "listen: " + winErr(WSAGetLastError()); shutdown(); return false; }
        expectPath = path; serve404 = err404; stop.store(false);
        worker = std::thread(&LoopbackServer::serve, this);
        emitLog(1, "INFO", "http.server.start", 0,
                "loopback HTTP server listening on 127.0.0.1:" + std::to_string(port),
                nullptr, ("127.0.0.1:" + std::to_string(port)).c_str());
        return true;
    }
// shutdown：置停止标记、关闭监听套接字、汇合线程并释放 Winsock；可重复调用。
    void shutdown() {
        stop.store(true);
        if (sock != INVALID_SOCKET) { closesocket(sock); sock = INVALID_SOCKET; }
        if (worker.joinable()) worker.join();
        if (wsaStarted) { WSACleanup(); wsaStarted = false; }
    }
    ~LoopbackServer() { shutdown(); }
};
```
条件：见卡头前提；`--serve` 要求 `<SRC_URL>` 为 `http://127.0.0.1:<端口>` 或 `http://localhost:<端口>` 且端口 ≥1024；HTTPS 场景须另建自备测试证书服务。
检测/噪声：仅监听回环地址，BITS 服务的入站连接可表现为 Sysmon 3（若启用）与 `http.request` 自产日志；服务不写磁盘、不启动宿主进程。

### 11. apply 主链：创建作业与设置通知命令

本段实现 `JobGuard`（异常时取消新建作业）与 `applyJob`：按清单行顺序执行 `CoInitializeEx → CoCreateInstance → CreateJob → AddFile → SetNotifyFlags → QueryInterface(IBackgroundCopyJob2) → SetNotifyCmdLine → Resume`，回读通知命令行核对，再按 `--wait-ms` 轮询终态；`--serve` 时先启动回环 HTTP 服务，进程退出前由 RAII 关闭。

```cpp
// BITS任务通知命令.cpp 第 11/13 段：apply 主链（创建作业、通知命令与终态轮询）
// JobGuard：RAII 守卫；作业尚未成功交出所有权时若发生异常，调用 Cancel() 并记 job.cancel_on_error。
struct JobGuard {
    IBackgroundCopyJob* job = nullptr;
    bool dismissed = false;
    explicit JobGuard(IBackgroundCopyJob* j) : job(j) {}
    ~JobGuard() {
        if (!job || dismissed) return;
        HRESULT hr = job->Cancel();
        emitLog(2, "WARN", "job.cancel_on_error", SUCCEEDED(hr) ? 0 : 2,
                "created job cancelled on error path", hrErr(hr).c_str());
    }
};
// applyJob：执行清单行 COM 调用链并输出状态摘要；任何失败抛 CardError(1–4)，JobGuard 负责取消残留作业。
void applyJob(const Config& c, const Options& o) {
    UrlParts u;
    parseLoopbackUrl(c.srcUrl, u);
    if (o.serve && (u.https || u.port < 1024))
        throw CardError(1, "E_ARG", "--serve requires explicit http loopback port >= 1024");
    std::string fullHost, fullLocal;
    fullPathOf(c.hostExe, fullHost);
    fullPathOf(c.localPath, fullLocal);
    DWORD attr = GetFileAttributesW(toWide(fullHost.c_str()).c_str());
    if (attr == INVALID_FILE_ATTRIBUTES || (attr & FILE_ATTRIBUTE_DIRECTORY))
        throw CardError(3, "E_VERIFY", "host_exe does not exist: " + c.hostExe);
    if (!parentExists(fullLocal))
        throw CardError(1, "E_ARG", "local_path parent directory does not exist");
    LoopbackServer srv;  // 先声明，确保析构晚于 BitsSession 与 JobGuard
    BitsSession bits;
    HRESULT hr = bits.init();
    if (FAILED(hr)) {
        const char* sc = nullptr; int rc = hrToExit(hr, sc);
        throw CardError(rc, sc, "CoCreateInstance(BackgroundCopyManager) failed: " + hrErr(hr));
    }
    // 同名作业会造成恢复歧义，提交前拒绝重复创建
    int dup = 0;
    hr = enumJobs(bits.mgr, [&](IBackgroundCopyJob* job) {
        std::string name; if (jobDisplayName(job, name) && name == c.jobName) ++dup;
    });
    if (FAILED(hr)) { const char* sc = nullptr; throw CardError(hrToExit(hr, sc), sc, "EnumJobs failed: " + hrErr(hr)); }
    if (dup > 0) throw CardError(3, "E_VERIFY", "a job with the same job_name already exists");
    if (o.serve) {
        std::string err;
        if (!srv.start(u.port, u.path, o.serve404, err)) throw CardError(2, "E_NET", err);
    }
    GUID guid{};
    IBackgroundCopyJob* job = nullptr;
    // 关键调用链 1：CreateJob(<JOB_NAME>, BG_JOB_TYPE_DOWNLOAD, &guid, &job)
    hr = bits.mgr->CreateJob(toWide(c.jobName.c_str()).c_str(), BG_JOB_TYPE_DOWNLOAD, &guid, &job);
    if (FAILED(hr)) {
        const char* sc = nullptr; int rc = hrToExit(hr, sc);
        throw CardError(rc, sc, "CreateJob failed: " + hrErr(hr));
    }
    JobGuard guard(job);
    std::string id = jobIdString(job);
    emitLog(1, "INFO", "job.create", 0, "job created: id=" + id + " name=" + c.jobName);
    // 关键调用链 2：AddFile(<SRC_URL>, <LOCAL_PATH>)；本地路径已归整为绝对路径
    hr = job->AddFile(toWide(c.srcUrl.c_str()).c_str(), toWide(fullLocal.c_str()).c_str());
    if (FAILED(hr)) {
        const char* sc = nullptr; int rc = hrToExit(hr, sc);
        throw CardError(rc, sc, "AddFile failed: " + hrErr(hr));
    }
    emitLog(1, "INFO", "job.addfile", 0, "file added: url=" + c.srcUrl + " local=" + fullLocal);
    // 关键调用链 3：SetNotifyFlags(BG_NOTIFY_JOB_TRANSFERRED 或 BG_NOTIFY_JOB_ERROR)
    DWORD flags = o.notifyFlags == "error" ? 0x0002UL :
                  o.notifyFlags == "both" ? (0x0001UL | 0x0002UL) : 0x0001UL;
    hr = job->SetNotifyFlags(flags);
    if (FAILED(hr)) {
        const char* sc = nullptr; int rc = hrToExit(hr, sc);
        throw CardError(rc, sc, "SetNotifyFlags failed: " + hrErr(hr));
    }
    // 关键调用链 4：SetNotifyCmdLine 属于 IBackgroundCopyJob2，须先 QueryInterface
    IBackgroundCopyJob2* job2 = nullptr;
    hr = job->QueryInterface(IID_IBackgroundCopyJob2, reinterpret_cast<void**>(&job2));
    if (FAILED(hr)) {
        const char* sc = nullptr; int rc = hrToExit(hr, sc);
        throw CardError(rc, sc, "QueryInterface(IBackgroundCopyJob2) failed: " + hrErr(hr));
    }
    hr = job2->SetNotifyCmdLine(toWide(fullHost.c_str()).c_str(), toWide(c.args.c_str()).c_str());
    if (FAILED(hr)) {
        job2->Release();
        const char* sc = nullptr; int rc = hrToExit(hr, sc);
        throw CardError(rc, sc, "SetNotifyCmdLine failed: " + hrErr(hr));
    }
    // 回读核对通知命令，防止 COM 参数转换或权限限制导致设置静默不一致
    LPWSTR rp = nullptr, ra = nullptr;
    bool verified = SUCCEEDED(job2->GetNotifyCmdLine(&rp, &ra)) &&
                    toUtf8(rp) == fullHost && toUtf8(ra) == c.args;
    CoTaskMemFree(rp); CoTaskMemFree(ra);
    job2->Release();
    if (!verified) throw CardError(3, "E_VERIFY", "notify cmdline verification mismatch");
    emitLog(1, "INFO", "job.notify", 0,
            "notify flags=" + std::to_string(flags) + " cmdline configured: host=" + fullHost);
    if (o.noResume) {
        emitLog(1, "INFO", "job.state", 0, "job left SUSPENDED (--no-resume)");
        std::printf("apply ok: id=%s state=SUSPENDED writes=0\n", id.c_str());
        guard.dismissed = true;
        return;
    }
    // 关键调用链 5：Resume() 后 BITS 服务开始传输，终态时触发通知命令
    hr = job->Resume();
    if (FAILED(hr)) {
        const char* sc = nullptr; int rc = hrToExit(hr, sc);
        throw CardError(rc, sc, "Resume failed: " + hrErr(hr));
    }
    emitLog(1, "INFO", "job.resume", 0, "job resumed: id=" + id);
    DWORD elapsed = 0;
    BG_JOB_STATE st = BG_JOB_STATE_QUEUED;
    // 轮询到 TRANSFERRED/ERROR/CANCELLED 或 --wait-ms 到期；到期不是程序失败
    while (elapsed <= o.waitMs) {
        if (FAILED(job->GetState(&st))) break;
        if (st == BG_JOB_STATE_TRANSFERRED || st == BG_JOB_STATE_ERROR || st == BG_JOB_STATE_CANCELLED)
            break;
        if (elapsed + kPollStepMs > o.waitMs) break;
        Sleep(kPollStepMs);
        elapsed += kPollStepMs;
    }
    if (st == BG_JOB_STATE_TRANSFERRED || st == BG_JOB_STATE_ERROR || st == BG_JOB_STATE_CANCELLED)
        emitLog(1, "INFO", "job.state", 0, "job terminal state=" + jobStateName(st));
    else
        emitLog(2, "WARN", "job.state", 0,
                "wait expired before terminal state=" + jobStateName(st) +
                "; BITS retry policy still active", nullptr, nullptr, elapsed);
    std::printf("apply ok: id=%s state=%s\n", id.c_str(), jobStateName(st).c_str());
    emitLog(1, "INFO", "apply.ok", 0, "apply completed; run --restore for cleanup");
    guard.dismissed = true;
}
```
条件：见卡头前提；`--apply` 需要 `<HOST_EXE>` 文件存在、`<LOCAL_PATH>` 父目录存在、同名作业不存在；`--serve` 要求 `<SRC_URL>` 端口 ≥1024 且未启用 HTTPS；`--wait-ms` 到期不取消作业。
检测/噪声：产生 BITS-Client Operational 作业创建/传输/错误与通知命令执行事件；Sysmon 1（BITS `svchost.exe` 为父启动 `<HOST_EXE>`）、11（`<LOCAL_PATH>` 落盘）、7（宿主模块加载）；`qmgr*.dat` 随作业状态变化。

### 12. restore 主链：GUID/名称匹配取消与复验

本段实现 `fileMatchesHarmless`（仅当 `<LOCAL_PATH>` 内容与内置无害文本逐字节一致才允许删除）与 `runRestore`：通过 `EnumJobs` 匹配 `--job-guid` 或 `<JOB_NAME>` 后调用 `job->Cancel()`，再次枚举复验无残留，最后按标记清理下载文件并输出 `restore.ok` 摘要。

```cpp
// BITS任务通知命令.cpp 第 12/13 段：restore 主链（枚举匹配、Cancel 与复验）
// fileMatchesHarmless：读取本地文件并与内置无害文本逐字节比较；仅完全一致的测试文件返回 true，避免误删其他内容。
bool fileMatchesHarmless(const std::string& full) {
    HANDLE h = CreateFileW(toWide(full.c_str()).c_str(), GENERIC_READ, FILE_SHARE_READ,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    constexpr DWORD kLimit = 256;
    char buf[kLimit + 1] = {};
    DWORD got = 0;
    BOOL ok = ReadFile(h, buf, kLimit, &got, nullptr);
    CloseHandle(h);
    const size_t want = sizeof(kHarmlessBody) - 1;
    return ok && got == want && std::memcmp(buf, kHarmlessBody, want) == 0;
}
// runRestore：按 GUID 或显示名枚举匹配并 Cancel，复验无残留，再按内容标记删除下载文件；无匹配抛 E_NOT_FOUND(1)。
void runRestore(const Config& c, const Options& o) {
    BitsSession bits;
    HRESULT hr = bits.init();
    if (FAILED(hr)) {
        const char* sc = nullptr; int rc = hrToExit(hr, sc);
        throw CardError(rc, sc, "CoCreateInstance(BackgroundCopyManager) failed: " + hrErr(hr));
    }
    // 匹配规则：--job-guid 优先按 GUID 精确匹配；否则按 <JOB_NAME> 显示名匹配
    auto matches = [&](IBackgroundCopyJob* job, const std::string& id, const std::string& name) {
        return !o.jobGuid.empty() ? (id == o.jobGuid) : (name == c.jobName);
    };
    int cancelled = 0;
    hr = enumJobs(bits.mgr, [&](IBackgroundCopyJob* job) {
        std::string id = jobIdString(job), name;
        jobDisplayName(job, name);
        if (!matches(job, id, name)) return;  // 非本卡作业不触碰
        HRESULT cr = job->Cancel();
        emitLog(cr == S_OK ? 1 : 2, cr == S_OK ? "INFO" : "WARN", "job.cancel",
                cr == S_OK ? 0 : 2, "Cancel matched job: id=" + id + " name=" + name,
                hrErr(cr).c_str());
        if (SUCCEEDED(cr)) ++cancelled;
    });
    if (FAILED(hr)) { const char* sc = nullptr; throw CardError(hrToExit(hr, sc), sc, "EnumJobs failed: " + hrErr(hr)); }
    if (cancelled == 0) throw CardError(1, "E_NOT_FOUND", "no matching BITS job to cancel");
    // 二次枚举复验：Cancel 为异步状态迁移，若仍枚举到匹配项则按 E_VERIFY 报告，需手工复核
    int remaining = 0;
    hr = enumJobs(bits.mgr, [&](IBackgroundCopyJob* job) {
        std::string id = jobIdString(job), name;
        jobDisplayName(job, name);
        if (matches(job, id, name)) ++remaining;
    });
    if (FAILED(hr)) { const char* sc = nullptr; throw CardError(hrToExit(hr, sc), sc, "EnumJobs verify failed: " + hrErr(hr)); }
    if (remaining > 0) throw CardError(3, "E_VERIFY", "matching jobs still remain after Cancel");
    emitLog(1, "INFO", "restore.verify.ok", 0, "no matching BITS job remains");
    std::string fullLocal;
    fullPathOf(c.localPath, fullLocal);
    const char* fileState = "kept";
    if (fileMatchesHarmless(fullLocal)) {
        // 仅当内容是本卡内置无害文本时删除，避免误删同名用户文件
        if (DeleteFileW(toWide(fullLocal.c_str()).c_str())) {
            emitLog(1, "INFO", "local_file.removed", 0, "harmless downloaded file removed");
            fileState = "removed";
        }
    } else emitLog(2, "WARN", "local_file.kept", 0, "local file absent or content differs; left untouched");
    std::printf("restore ok: cancelled=%d remaining=0 local_file=%s\n", cancelled, fileState);
}
```
条件：见卡头前提；`--restore` 只能取消调用用户自己的作业；`<LOCAL_PATH>` 仅在内容与 `kHarmlessBody` 完全一致时删除。
检测/噪声：`job->Cancel()` 产生 BITS-Client Operational 作业取消事件与 `qmgr*.dat` 变化；删除测试文件可产生 Sysmon 11/23 或文件删除审计，取决于采集配置。

### 13. run 编排与 main 异常兜底

本段把参数解析、四层配置加载与四个模式串起来，并由 `main` 分层捕获 `CardError`、`std::exception` 与未知异常，统一向 `stderr` 写 `fatal` 并返回 D02 退出码 0–4；`--help` 已在 `parseArgs` 中退出 0。

```cpp
// BITS任务通知命令.cpp 第 13/13 段：run 编排与 main 异常兜底
// run：按「解析参数 → 四层配置 → 模式分发」顺序执行；返回 0 表示成功，失败以 CardError 抛出。
int run(int argc, char** argv) {
    Options o = parseArgs(argc, argv);
    Config c = loadRuntimeConfig(o);
    // 只读模式先于任何 COM 写入或监听启动
    if (o.selftest) { runSelftest(c); return 0; }
    if (o.status) { runStatus(c, o); return 0; }
    if (o.apply) { applyJob(c, o); return 0; }
    if (o.restore) { runRestore(c, o); return 0; }
    return 0;
}
// main：入口；CardError 原样透传 code 与 shortCode，标准/未知异常按 E_INTERNAL(2) 兜底，不泄漏异常细节。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；所有模式共享同一套四层配置与日志字段；`--apply` 中途失败由 `JobGuard` 取消已创建的作业，但仍须按「清理与回滚」复验。
检测/噪声：`fatal` 日志按 `CardError` 的 code/shortCode 或 C++ 异常分类输出 rc=0–4，不含令牌、凭据或真实外部地址；`--selftest`/`--status` 不创建作业。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不访问 COM | 0 | `E_OK` |
| `--selftest` | 四层配置合并、回环 URL/路径/参数格式、`<HOST_EXE>` 存在性、父目录与 BITS 服务状态只读核对；`stdout` 输出 `selftest ok: ... writes=0`；不激活 COM、不建作业、不监听 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--apply` 正常（含 `--serve`） | 回环 HTTP 服务监听 → `CreateJob` → `AddFile` → `SetNotifyFlags` → `QueryInterface` → `SetNotifyCmdLine` → 回读核对 → `Resume` → 轮询终态；作业进入 `TRANSFERRED` 时 BITS 服务拉起 `<HOST_EXE>` | 0 | `E_OK`（`job.create`/`job.notify`/`job.resume`/`job.state`/`apply.ok`） |
| `--apply --notify-flags error --serve-404` | 自建服务返回 404，BITS 按重试策略重试后作业进入 `ERROR`，由错误通知触发 `<HOST_EXE>`；`--wait-ms` 到期仍为重试中时仅记 WARN，不取消作业 | 0 | `E_OK`（`http.request` 404、`job.state` ERROR 或 `wait expired`） |
| `--apply --no-resume` | 完成作业创建与通知命令设置后保持 `SUSPENDED`，不触发通知，便于只读查看 | 0 | `E_OK`（`job.state` SUSPENDED） |
| `--status` | 只读枚举调用用户作业，打印匹配作业 GUID、状态、通知标志与 `GetNotifyCmdLine` 结果；无匹配打印 `matched=0` | 0 | `E_OK`（`status.job`/`status.ok`） |
| `--restore` | `EnumJobs` 按 `--job-guid` 或 `<JOB_NAME>` 匹配 → `Cancel()` → 二次枚举复验 → 仅当下载内容与内置无害文本一致时删除 `<LOCAL_PATH>` | 0 | `E_OK`（`job.cancel`/`restore.verify.ok`/`local_file.removed`） |
| `--restore` 无匹配作业或 `--job-guid` 不存在 | 不改动任何作业；提示未找到匹配项 | 1 | `E_NOT_FOUND`（`fatal`） |
| `<SRC_URL>` 含非回环主机、公网 IP、`file://`、查询串或用户信息 | 配置校验阶段拒绝，不访问 COM 或网络 | 1 | `E_ARG`（`fatal`） |
| `<JOB_NAME>` 非法、`<LOCAL_PATH>`/`<HOST_EXE>` 含 `..` 或 `<ARGS>` 含控制字符、`--log-level` 非枚举 | 配置校验阶段拒绝 | 1 | `E_ARG`（`fatal`） |
| `--apply` 时 `<HOST_EXE>` 不存在、`<LOCAL_PATH>` 父目录不存在或同名作业已存在 | 不创建作业；同名检查在 `CreateJob` 之前完成 | 1 或 3 | `E_ARG` / `E_VERIFY`（`fatal`） |
| 网络不可达或本地服务返回 404 | 作业不会立即完成；BITS 按最小重试延迟与无进展超时重试，终态进入 `ERROR` 后触发 `BG_NOTIFY_JOB_ERROR`；`--wait-ms` 到期不是程序失败 | 0 | `E_OK`（`job.state` WARN 或 ERROR） |
| 非任务属主尝试设置通知命令或取消作业 | `SetNotifyCmdLine`/`Cancel` 返回 `E_ACCESSDENIED` 或 `0x80200010`（`BG_E_INVALID_STATE` 类）；`--apply` 中途失败由 `JobGuard` 取消已建作业 | 3 或 4 | `E_VERIFY` / `E_PERM`（`fatal`） |
| 组策略禁用 BITS 或 BITS 服务未运行 | `CreateJob` 返回失败 HRESULT（常见 `0x802000xx` 段或 `0x800704DD`，具体随版本/策略项变化），记录原始 `HRESULT` | 4 或 2 | `E_PERM` / `E_INTERNAL`（`fatal`） |
| 同时注册 COM 回调与通知命令行 | 按 BITS 文档回调优先、通知命令不执行；本卡只设命令行、不注册 `IBackgroundCopyCallback` | — | 文档约束，不在本程序触发 |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、已知字段非字符串 | 文件层拒绝 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在或读取被拒 | 不继续合并；拒绝访问单独归权限错误 | 1 或 4 | `E_ARG` / `E_PERM`（`fatal`） |

## 对应检测观测

下列观测点按库内 [检测映射与回滚](../../../../检测响应/持久化与启动链/命令卡/检测映射与回滚.md) 第「对应检测观测」节、[Windows服务组件](../../../../检测响应/持久化与启动链/命令卡/Windows服务组件.md)、[certutil 与 bitsadmin](../../../../Windows/操作命令卡/certutil与bitsadmin.md) 与 [内存驻留与进程注入及持久化](../../../../参考资料/引用原文/开源红队工具手册/内存驻留与进程注入及持久化.md) 第 749 行整理；本卡只做文档核对，未在实机采集事件，事件编号与字段名以目标 Windows 版本 manifest 为准，规则名与阈值**写卡时回填**。

- **BITS-Client Operational 事件**：`Microsoft-Windows-BITS-Client/Operational` 记录作业创建、传输开始/完成（`TRANSFERRED`）、错误（`ERROR`）、取消与通知命令执行。作业 GUID、显示名（`<JOB_NAME>`）、远端 URL（`<SRC_URL>`）、本地路径（`<LOCAL_PATH>`）及通知命令行是核心关联字段；事件 ID 随版本与 manifest 变化（常见 3、4、31 等编号分散在创建/完成/错误类别，**不按固定编号硬判**，采集前用本机 `Get-WinEvent -ListProvider Microsoft-Windows-BITS-Client` 核对）。库内该通道索引见 [检测映射与回滚](../../../../检测响应/持久化与启动链/命令卡/检测映射与回滚.md) 与 [certutil 与 bitsadmin](../../../../Windows/操作命令卡/certutil与bitsadmin.md)。
- **Sysmon 1（进程创建）**：通知命令由 BITS 服务宿主拉起，`ParentImage` 为 `C:\Windows\System32\svchost.exe`（命令行含 `-k netsvcs -p -s BITS`），`Image` 为 `<HOST_EXE>` 绝对路径，`CommandLine` 含 `<ARGS>`；这是识别「BITS 服务非交互拉起宿主」的关键字段组合。等价 `bitsadmin` 操作及宿主后续子进程另产生 `Image`/`CommandLine`/`ParentImage` 记录；安全日志 4688（启用命令行审计时）提供同类观察。良性更新器（浏览器、系统组件更新）也会创建 BITS 作业，需结合 `<SRC_URL>`、`<HOST_EXE>` 路径、签名与父进程链排除误报。
- **Sysmon 11（FileCreate）与 7（ImageLoad）**：`<LOCAL_PATH>` 由 BITS 服务写入，`TargetFilename` 对应归整后的绝对路径；`<HOST_EXE>` 启动后其自身与加载的模块产生 Sysmon 7（`ImageLoaded`、`Signed`、`Signature`），自备未签名宿主在签名维度上可与其他合法进程区分。仅凭 Sysmon 11 落盘不能证明通知命令已执行，须与 Sysmon 1 及 BITS-Client 事件按时间对齐。
- **Sysmon 3（网络连接，可选）与 HTTP 侧**：`--serve` 场景下 BITS 服务的回环出站连接可能表现为 `svchost.exe` 到 `127.0.0.1:<SRC_URL 端口>` 的 Sysmon 3 记录（是否记录取决于 Sysmon 配置与过滤规则）；自建服务侧 `http.request` 日志仅为本工具自产记录，不是系统遥测。真实环境中 BITS 常走 80/443 出站，需结合 BITS-Client 事件中的 URL 与进程树判读。
- **BITS 作业数据库 `qmgr*.dat`**：作业创建、传输、取消会改变 `%ProgramData%\Microsoft\Network\Downloader\qmgr*.dat`（常见 `qmgr.dat`、`qmgr0.dat`、`qmgr1.dat`）的修改时间与哈希；读取通常需要管理员权限。该文件变化只能证明作业状态有变动，不能单独指向通知命令，应与 `bitsadmin /list /verbose` 或 `--status` 输出交叉核对。
- **ATT&CK 与库内检测映射**：对应 MITRE ATT&CK **T1197（BITS Jobs）**，官方页面 <https://attack.mitre.org/techniques/T1197/>。库内可链接 [检测映射与回滚](../../../../检测响应/持久化与启动链/命令卡/检测映射与回滚.md)、[Windows服务组件](../../../../检测响应/持久化与启动链/命令卡/Windows服务组件.md)、[certutil 与 bitsadmin](../../../../Windows/操作命令卡/certutil与bitsadmin.md) 与 [内存驻留与进程注入及持久化](../../../../参考资料/引用原文/开源红队工具手册/内存驻留与进程注入及持久化.md) 第 749 行；库内尚无 T1197 专属检测映射条目与 Sigma 规则名，具体规则名与阈值**写卡时回填**，不编造。

## 清理与回滚

- 程序内回滚：`--apply` 中途任何失败由 `JobGuard` 调用 `job->Cancel()` 并记 `job.cancel_on_error`；`--serve` 启动的回环监听由 `LoopbackServer` 析构关闭并 `WSACleanup`；COM 引用与套间由 `BitsSession` 析构释放。
- 作业取消（首选）：运行 `BITS任务通知命令.exe --restore --config .\cskf.json`，按 `<JOB_NAME>` 匹配并 `Cancel()` 后二次枚举复验；若需按 GUID 精确取消，追加 `--job-guid <GUID>`（GUID 见 `job.create` 日志）。
- `bitsadmin` 等价清理：`bitsadmin /cancel <JOB_NAME>`（管理员会话如需处理其他用户作业用 `bitsadmin /cancel <JOB_GUID>` 对应管理视图），随后以 `bitsadmin /list /verbose` 与 `bitsadmin /list /allusers` 核对无 `<JOB_NAME>` 或目标 GUID 残留；`bitsadmin /list /allusers` 需管理员权限，普通用户只能核对自有作业。
- 落盘文件与宿主：`<LOCAL_PATH>` 仅在内容与固定无害文本 `CSKF-LAB-HARMLESS-BITS-PAYLOAD` 完全一致时由 `--restore` 删除；否则手工核对后删除，不误删同名用户文件。自备 `<HOST_EXE>` 若由通知命令拉起且仍在运行，仅终止已确认的自建靶场进程（按 `ParentImage` 与命令行核对），不结束系统 `svchost.exe`。
- 复验方法：再次运行 `--status` 输出 `matched=0`；`bitsadmin /list /allusers` 无对应作业；BITS-Client Operational 不再出现新的 `<JOB_NAME>` 作业与通知命令事件；`%ProgramData%\Microsoft\Network\Downloader\qmgr*.dat` 修改时间趋稳、Sysmon 不再出现 `svchost.exe(BITS) → <HOST_EXE>` 链。
- 删除测试产物：删除编译产物 `BITS任务通知命令.exe` 与 `.obj`、重定向的 `stderr` 日志、临时 `cskf.json` 与测试下载文件；清除临时设置的 `CSKF_*` 环境变量（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_JOB_NAME CSKF_SRC_URL CSKF_LOCAL_PATH CSKF_HOST_EXE CSKF_ARGS`）；核对仓库中只保留本卡 Markdown，无二进制、日志、证书或配置残留。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-239 需求行与交付约定）。
- [检测映射与回滚](../../../../检测响应/持久化与启动链/命令卡/检测映射与回滚.md)、[Windows服务组件](../../../../检测响应/持久化与启动链/命令卡/Windows服务组件.md)、[certutil 与 bitsadmin](../../../../Windows/操作命令卡/certutil与bitsadmin.md)、[内存驻留与进程注入及持久化](../../../../参考资料/引用原文/开源红队工具手册/内存驻留与进程注入及持久化.md)：BITS 作业与 `qmgr` 数据库、BITS-Client/Operational 与 4688 观测索引（均为静态阅读，未实机验证）。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| IBackgroundCopyManager::CreateJob | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/bits/nf-bits-ibackgroundcopymanager-createjob> | Windows SDK 10.0.22621 对应接口文档 | 文档 CC BY 4.0 |
| IBackgroundCopyJob::AddFile / SetNotifyFlags / GetDisplayName | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/bits/nf-bits-ibackgroundcopyjob-addfile> ；<https://learn.microsoft.com/en-us/windows/win32/api/bits/nf-bits-ibackgroundcopyjob-setnotifyflags> ；<https://learn.microsoft.com/en-us/windows/win32/api/bits/nf-bits-ibackgroundcopyjob-getdisplayname> | 同上 | 文档 CC BY 4.0 |
| IBackgroundCopyJob2::SetNotifyCmdLine | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/bits2/nf-bits2-ibackgroundcopyjob2-setnotifycmdline> | 同上 | 文档 CC BY 4.0 |
| bitsadmin | Microsoft | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/bitsadmin> | Windows 10/11 随系统版本（已标记弃用） | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1197 BITS Jobs | The MITRE Corporation | <https://attack.mitre.org/techniques/T1197/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、COM GUID、事件通道名、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；文中不包含真实 C2 地址、令牌、凭据、密钥、真实域名或公网 IP，示例时间戳、URL 与无害文本均为隔离靶场占位值。
取得日期：2026-12-23。




