# 打印处理器与监视器 DLL 白利用（R-C2X-240）

语言/运行时：C++17（MSVC x64；单源文件双产物：管理员操作工具 EXE 与最小自检 DLL） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`advapi32.lib`、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集）、系统 `%SystemRoot%\System32\reg.exe` ｜ 前提与权限：管理员令牌（写 `HKLM`、写 `System32`、停启 `Spooler`）；仅自备隔离测试机并先打快照；`<DLL_PATH>` 为自备或本卡源码编译的 x64 DLL ｜ 动作：`reg export "HKLM\SYSTEM\CurrentControlSet\Control\Print" <BACKUP_REG>` → 复制 `<DLL_PATH>` 为 `<DLL_NAME>.dll` 到 `C:\Windows\System32\spool\PRTPROCS\x64\`（处理器）或 `C:\Windows\System32\`（监视器）→ 写 `...\Print Processors\<PP_NAME>\Driver=<DLL_NAME>.dll` 或 `...\Print\Monitors\<MON_NAME>\Driver=<DLL_NAME>.dll` → 停启 `Spooler` 服务触发 `spoolsv.exe` 加载 → 核对服务与模块 → 恢复时停服务、删键与 DLL、重启 `Spooler`、`reg import <BACKUP_REG>` 并复验 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<DLL_PATH>`、`<DLL_NAME>`、`<PP_NAME>`、`<MON_NAME>`、`<BACKUP_REG>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-240 的完整可编译 C++17 单源文件实现，源文件保存为 `打印处理器与监视器DLL.cpp`（UTF-8 无 BOM）。它面向防守方与学习者，在**自备隔离测试虚拟机**中演示 Windows 打印子系统的两个注册表扩展点如何让 `spoolsv.exe`（Print Spooler 服务进程，通常以 `SYSTEM` 运行）加载自备 DLL：

- **打印处理器（Print Processor）**：把 DLL 放到 `<System32>\spool\PRTPROCS\x64\`，在 `HKLM\SYSTEM\CurrentControlSet\Control\Print\Environments\Windows x64\Print Processors\<PP_NAME>` 下写 `Driver=<DLL_NAME>.dll`；自备 DLL 需导出 `EnumPrintProcessors`、`OpenPrintProcessor` 等处理器入口。
- **打印监视器（Print Monitor）**：把 DLL 放到 `<System32>\`，在 `HKLM\SYSTEM\CurrentControlSet\Control\Print\Monitors\<MON_NAME>` 下写 `Driver=<DLL_NAME>.dll`；自备 DLL 需导出 `InitializePrintMonitor2` 等监视器入口。

同一源文件有两种构建产物：默认编译为管理员工具 `cskfprnt-tool.exe`，完整走“只读自检 → 导出备份 → 复制 DLL → 写注册表 → 停启 Spooler → 核对模块 → 恢复”闭环；加 `/LD` 编译为最小自检 DLL `cskfprnt.dll`，导出 `InitializePrintMonitor2`、`EnumPrintProcessors`、`OpenPrintProcessor` 三个符号，用于观察 `spoolsv.exe` 的 `LoadLibrary`（Sysmon 7）以及导出返回失败时的服务失败分支。最小 DLL 有意不填充 `MONITOR2` 回调表、不实现打印数据路径，只做加载与失败分支演示；练习正常挂接需按官方文档补齐结构体与回调，不在本卡范围内。

边界与前提：

- 目标机只能是自备隔离测试虚拟机，操作前打快照并保留 `<BACKUP_REG>`；本机日常使用的主机不得执行。写 `HKLM`、写 `System32`、停启 `Spooler` 都需要提升后的管理员令牌，工具先检查 `TokenElevation`，非管理员直接退出 4（`E_PERM`）。
- 只操作**本卡自建**的 `<PP_NAME>` / `<MON_NAME>` 子键与 `<DLL_NAME>.dll`：目标 DLL 已存在或目标注册表键已存在时 `--apply` 在写入前拒绝，不覆盖 `winprint`、`Local Port`、`Standard TCP/IP Port` 等系统既有项；程序还拒绝 `winprint`、`localspl`、`spoolss` 等保留名。DLL 在 `spoolsv.exe` 内以 `SYSTEM` 权限运行，影响面等同于系统服务，只在快照虚拟机内测试。
- 位数必须为 x64：工具自身要求 x64 构建，`--apply` 用 PE 头检查 `<DLL_PATH>` 的 `Machine` 为 `IMAGE_FILE_MACHINE_AMD64` 且带 `IMAGE_FILE_DLL`；32 位 DLL、`Windows NT x86` 环境路径与 `WOW6432Node` 不在本卡范围。
- 不做签名伪造、不绕过驱动签名或安全启动、不针对第三方软件投毒、不写真实域名/公网地址/令牌/凭据/密钥。示例只使用 `127.0.0.1`、本地路径与占位符；`--apply` 中途失败不会自动回滚，须按“清理与回滚”执行 `--restore` 或手工步骤，避免留下半写入状态。
- 配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。机制与检测依据库内 [Windows启动链全景检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md)、[Windows冷门启动点.md](../../../../检测响应/持久化与启动链/命令卡/Windows冷门启动点.md)、[Sysmon Port Monitors 注册表规则](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_local_port_monitor.xml)、[白加黑宿主清单与触发点](../../../../Windows/Windows端点攻防/代码卡/白加黑/宿主清单与触发点.md) 第 294 行与 [Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。

证据状态：**文档核对**。本卡为静态撰写与文档核对，**未编译、未运行、未写注册表、未停启 Spooler、未采集 Sysmon/事件日志**；`OpenPrintProcessor`/`EnumPrintProcessors` 的导出签名、处理器按需加载时机与不同 Windows 版本的服务失败表现按公开文档与需求行记录，写卡时未在实机复验，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **两个注册表位置与命名规则**。打印处理器位于 `HKLM\SYSTEM\CurrentControlSet\Control\Print\Environments\Windows x64\Print Processors\<PP_NAME>`（`Windows x64` 含空格，是固定子键名）；打印监视器位于 `HKLM\SYSTEM\CurrentControlSet\Control\Print\Monitors\<MON_NAME>`。两者都写 `REG_SZ` 值 `Driver`，数据是 DLL 文件名（本卡固定为 `<DLL_NAME>.dll`），不是完整路径；`spoolsv.exe` 按已知搜索路径在 `System32\spool\PRTPROCS\x64\`（处理器）或 `System32\`（监视器）解析。目标子键或文件已存在时程序拒绝执行，避免覆盖系统组件或上一次未清理的测试项。
2. **备份与恢复的合并语义**。`--apply` 第一步调用 `%SystemRoot%\System32\reg.exe export "HKLM\SYSTEM\CurrentControlSet\Control\Print" <BACKUP_REG> /y`，导出整个 `Print` 根键并在导出后核对 `<BACKUP_REG>` 非空；已有备份文件会被覆盖并记 `backup.overwrite` WARN。`reg import` 对已存在键是**合并**而不是替换，因此 `--restore` 先停 `Spooler`，显式删除自建 `<PP_NAME>`/`<MON_NAME>` 子键与部署的 DLL，随后重新启动 `Spooler` 并 `reg import <BACKUP_REG>`，最后复验键与文件都不存在；备份缺失时记 `backup.import.missing` WARN 仍完成自建项清理。
3. **位数、路径与占用约束**。`spoolsv.exe` 为 x64 进程，只能加载 x64 DLL；32 位 DLL 会因位数不符加载失败，程序在复制前用 `IMAGE_FILE_HEADER.Machine == IMAGE_FILE_MACHINE_AMD64` 与 `IMAGE_FILE_DLL` 拒绝。处理器 DLL 必须落在 `System32\spool\PRTPROCS\x64\`，监视器 DLL 落在 `System32\`，两处都在受保护系统目录，写入需管理员；DLL 被 `spoolsv.exe` 加载后文件处于占用状态，直接删除会报共享冲突/拒绝访问，必须先停服务使进程退出再删除。程序在 `--restore` 先停 `Spooler` 再删文件，并对占用错误重试后按 `E_PERM`(4) 报告。
4. **最小导出与加载时机**。监视器 DLL 由 `spoolsv.exe` 在初始化时调用 `InitializePrintMonitor2(PMONITORINIT, PHANDLE)`，成功时返回 `MONITOR2*` 并写回监视器句柄；处理器 DLL 由 `EnumPrintProcessors`、`OpenPrintProcessor` 等导出参与枚举与打开。本卡最小 DLL 的 `InitializePrintMonitor2` 置 `*phMonitor=NULL` 返回 `NULL`，`EnumPrintProcessors` 返回 `FALSE`，`OpenPrintProcessor` 返回 `NULL`：`LoadLibrary` 阶段已经完成（Sysmon 7 可观察），随后按失败分支处理。按需求行，`Restart-Service Spooler` / `sc stop spooler` 后 `sc start spooler` 是触发动作；监视器通常在 Spooler 启动初始化时被加载，处理器也可能在枚举、打开或实际打印作业时按需加载，重启后若 Sysmon 7 暂未出现处理器 DLL，应核对是否需提交本地测试打印作业（写卡时未实机核对，按实际观测记录）。
5. **停启服务与失败分支**。工具用 SCM API 等价实现 `Restart-Service Spooler`：`OpenSCManagerW` → `OpenServiceW(L"Spooler", SERVICE_STOP|SERVICE_START|SERVICE_QUERY_STATUS)` → `ControlService(SERVICE_CONTROL_STOP)` 并轮询到 `SERVICE_STOPPED` → `StartServiceW` 并轮询到 `SERVICE_RUNNING`，每步最多 15 秒。DLL 缺失导出、导出返回失败或 `spoolsv.exe` 崩溃时，服务可能无法启动或启动后立即停止：`sc start spooler` / `Start-Service` 可报错误 1053（服务未及时响应），System 日志常见 7031（服务意外终止，首次）、7034（再次意外终止）与 Application 日志 1000（`spoolsv.exe` 崩溃模块）；工具在服务未到 `RUNNING` 时退出 3（`E_VERIFY`）并提示检查 7031/7034/1000，不会假装成功。`--apply` 成功后用 `CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, spoolsv_pid)` 枚举模块，命中目标 DLL 记 `module.found`，未命中记 `module.absent` WARN（处理器可能按需加载），枚举被拒记 `module.query_failed` WARN。
6. **权限、隔离与安全边界**。`HKLM\SYSTEM\CurrentControlSet\Control\Print` 写入、`System32` 写文件与 `Spooler` 控制均需提升后的管理员令牌；`spoolsv.exe` 以 `SYSTEM` 运行，DLL 的 `DllMain` 与导出在系统上下文执行。程序因此只允许隔离测试机，拒绝既有键/文件与保留名，不提供完整 `MONITOR2` 回调表或打印管道，不实现提权、签名伪造或持久化驻留之外的载荷。回滚失败时以测试机快照为最终恢复手段，不手工删除系统打印目录中的既有文件。
7. **配置注入与日志边界**。占位符采用 D02 四层优先级：命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 编译期默认宏；`<DLL_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 沿用 D02，`<DLL_NAME>`、`<PP_NAME>`、`<MON_NAME>`、`<BACKUP_REG>` 按需求行在卡内声明。`stderr` 输出 D02 JSON Lines（`component` 固定 `printpersist`），这些是工具自产日志，不是系统遥测；真实取证以 Sysmon 7/11/12/13 与 System/Application 事件日志为准。
8. **本卡不包含的部分**。不实现完整打印监视器/处理器功能（`MONITOR2` 回调表、端口管理、打印作业渲染与数据路径），不投递打印任务，不利用 PrintNightmare 等漏洞，不改 `Windows NT x86` 环境或 32 位路径，不自动回滚 `--apply` 中途失败，不绕过目标机安全软件或签名策略；相关观测面与回滚步骤见收尾四节。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有的 `<CONFIG_FILE>`、`<LOG_LEVEL>`、`<DLL_PATH>`，以及按需求行与 D02 命名规则在卡内声明的 `<DLL_NAME>`、`<PP_NAME>`、`<MON_NAME>`、`<BACKUP_REG>`（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。本卡使用固定服务名 `Spooler`，不设 `<SERVICE_NAME>`；`--mode monitor|processor` 是命令行专有选项，不扩展占位符表。

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容；未知字段只记 WARN 字段名 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |
| `<DLL_PATH>`（D02 2.4） | path，D02 默认 `C:\lab\app\proxy.dll`；本卡示例用 `./cskfprnt.dll`；≤260 字符、以 `.dll` 结尾 | `dll_path` | `CSKF_DLL_PATH` | `CSKF_DLL_PATH_DEFAULT` | `--dll-path` | 自备/本卡编译的 x64 DLL 源路径；`--apply` 要求存在且 PE 为 x64 DLL |
| `<DLL_NAME>`（本卡新增） | string，默认 `cskfprnt`；小写 `[a-z][a-z0-9_-]{0,31}`；不含扩展名与路径分隔符；拒绝保留名 | `dll_name` | `CSKF_DLL_NAME` | `CSKF_DLL_NAME_DEFAULT` | `--dll-name` | 部署文件名与 `Driver` 值：实际文件与值均为 `<DLL_NAME>.dll` |
| `<PP_NAME>`（本卡新增） | string，默认 `CSKFPrintProc`；`[A-Za-z0-9_-]{1,64}`；不与既有处理器重名、不命中保留名 | `pp_name` | `CSKF_PP_NAME` | `CSKF_PP_NAME_DEFAULT` | `--pp-name` | 处理器模式自建子键 `...\Print Processors\<PP_NAME>` |
| `<MON_NAME>`（本卡新增） | string，默认 `CSKFMonitor`；`[A-Za-z0-9_-]{1,64}`；不与既有监视器重名、不命中保留名 | `mon_name` | `CSKF_MON_NAME` | `CSKF_MON_NAME_DEFAULT` | `--mon-name` | 监视器模式自建子键 `...\Print\Monitors\<MON_NAME>` |
| `<BACKUP_REG>`（本卡新增） | path，默认 `./backup/print-key.reg`；≤260 字符、以 `.reg` 结尾；父目录不存在时 `--apply`/`--restore` 准备 | `backup_reg` | `CSKF_BACKUP_REG` | `CSKF_BACKUP_REG_DEFAULT` | `--backup-reg` | `reg export` 的 `Print` 根键备份与 `reg import` 恢复文件；不提交入库 |

本卡自有命令行选项：`--mode monitor|processor`（默认 `monitor`；`selftest`/`apply`/`restore` 共用）、`--apply`（备份 + 复制 + 写键 + 停启服务 + 核对）、`--restore`（停服务 + 删键与 DLL + 导入备份 + 启服务 + 复验）、`--selftest`（默认，只读）、`--no-restart`（仅 `--apply`，跳过停启服务，不改服务状态）、`--help`。合并顺序：命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 编译期默认宏。错误分类：未知参数、缺值、模式冲突、`--no-restart` 未配 `--apply`、`log_level` 非枚举、名称/路径/扩展名违规或保留名、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）或 JSON 已知字段非字符串、非 x64 构建、PE 非 x64/DLL、目标键或 DLL 已存在、回读/恢复复验不一致、Spooler 未达到目标状态（`E_VERIFY`）退出 3；配置读取非常见 I/O、`reg.exe` 启动/执行失败、备份写入失败、SCM 非权限错误与未预期异常退出 2（`E_INTERNAL`），服务停/启等待超时退出 2（`E_TIMEOUT`）；非管理员令牌、注册表/文件/SCM 访问被拒、DLL 占用删除失败退出 4（`E_PERM`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息；`dll_path` 指向本卡 `/LD` 构建产物）：

```json
{
  "dll_path": "./cskfprnt.dll",
  "dll_name": "cskfprnt",
  "pp_name": "CSKFPrintProc",
  "mon_name": "CSKFMonitor",
  "backup_reg": "./backup/print-key.reg",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`dll_path` 必须是实际存在且已构建的 x64 DLL；默认配置不存在时跳过 JSON 层并记 `config.default_missing` WARN；JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置只产生对配置文件的读访问（可能留下文件审计记录），不改注册表、不复制 DLL、不操作服务；`config.loaded` 只记模式、路径、名称与级别，不打印配置文件原文，未知字段只记字段名。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `printpersist`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`（备份文件与 DLL 字节数）。事件名：`config.load`、`config.unknown_field`、`config.default_missing`、`config.loaded`、`admin.check`、`selftest.begin`、`dll.check`、`selftest.ok`、`apply.begin`、`backup.begin`、`backup.overwrite`、`backup.ok`、`dll.copied`、`reg.write.ok`、`reg.verify.ok`、`service.stop`、`service.stop.ok`、`service.start`、`service.start.ok`、`restart.skipped`、`module.found`、`module.absent`、`module.query_failed`、`apply.ok`、`restore.begin`、`restore.key.delete`、`restore.key.skipped`、`backup.import.ok`、`backup.import.missing`、`dll.delete`、`dll.delete.skipped`、`restore.verify.ok`、`fatal`。这些是**操作工具自产日志**，不是系统遥测，也不等同于 Sysmon 或事件日志。

一条虚构的成功流程日志示例（时间戳与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"printpersist","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=monitor dll=./cskfprnt.dll name=cskfprnt backup=./backup/print-key.reg log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"printpersist","event":"backup.ok","session_id":"","task_id":"","rc":0,"msg":"Print key exported","bytes":2048}
{"ts":"2026-12-23T08:00:00.180Z","level":"INFO","component":"printpersist","event":"dll.copied","session_id":"","task_id":"","rc":0,"msg":"self DLL copied to target directory","bytes":12288}
{"ts":"2026-12-23T08:00:00.200Z","level":"INFO","component":"printpersist","event":"reg.verify.ok","session_id":"","task_id":"","rc":0,"msg":"Driver value verified"}
{"ts":"2026-12-23T08:00:01.500Z","level":"INFO","component":"printpersist","event":"service.start.ok","session_id":"","task_id":"","rc":0,"msg":"Spooler running"}
{"ts":"2026-12-23T08:00:01.700Z","level":"INFO","component":"printpersist","event":"module.found","session_id":"","task_id":"","rc":0,"msg":"spoolsv.exe loaded deployed DLL"}
{"ts":"2026-12-23T08:00:01.720Z","level":"INFO","component":"printpersist","event":"apply.ok","session_id":"","task_id":"","rc":0,"msg":"apply completed; run --restore before cleanup"}
```

条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、模式、名称、状态与结果，不含配置原文、DLL 字节、凭据或令牌；真实检测以 Sysmon 7/11/12/13、System 7031/7034 与 Application 1000 为准。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 只读检查完成；`--apply` 备份、复制、写键、停启服务与模块核对全部完成（或 `--no-restart` 跳过停启）；`--restore` 删键与 DLL、启服务、导入备份并复验 |
| 1 | `E_ARG` | 未知参数或缺值；`--apply`/`--restore`/`--selftest` 冲突；`--no-restart` 未配 `--apply`；`--mode` 非 `monitor`/`processor`；`log_level` 非枚举；名称/路径/扩展名违规或命中保留名；显式 `--config`/`CSKF_CONFIG` 不存在或指向目录 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 配置/文件非常见 I/O 失败；`reg.exe` 找不到、启动失败、返回非 0 或 15 秒超时（`E_TIMEOUT`）；备份目录/备份文件写入失败；SCM 非权限类错误、服务停启等待超时（`E_TIMEOUT`）；`CopyFileW`/`DeleteFileW` 非权限错误；`main` 未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB 或尾随内容（`E_JSON`）；JSON 已知字段非字符串、非 x64 构建、源 DLL 缺失或非 x64 PE DLL、目标 DLL/注册表键已存在、回读 `Driver` 不一致、Spooler 未达到目标状态（含 DLL 失败分支）、恢复后键或 DLL 仍存在（`E_VERIFY`） |
| 4 | `E_PERM` | 非提升管理员令牌执行 `--apply`/`--restore`；注册表/文件/SCM 访问被拒；配置文件读取被拒；停服务后 DLL 仍被占用或删除被拒 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS /Fe:cskfprnt-tool.exe 打印处理器与监视器DLL.cpp advapi32.lib kernel32.lib && cl /nologo /LD /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS /Fe:cskfprnt.dll 打印处理器与监视器DLL.cpp advapi32.lib kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；第一条生成管理员工具 `cskfprnt-tool.exe`，第二条生成最小 DLL `cskfprnt.dll`，同时产生的 `.obj`/`.lib`/`.exp` 编译产物与二进制均不提交；`/DCSKF_*_DEFAULT` 可按需覆盖默认值）。

校验：`cskfprnt-tool.exe --selftest --mode monitor --dll-path .\cskfprnt.dll --dll-name cskfprnt --mon-name CSKFMonitor --pp-name CSKFPrintProc --backup-reg .\backup\print-key.reg`（只读检查，期望 `stdout` 输出 `selftest ok: mode=monitor admin=... dll_src=1 pe_x64=1 target_conflict=0 key_conflict=0 backup_file=0 service_state=... writes=0` 且退出 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；本卡未编译、未运行，上述为预期结果而非实测输出）。

## 代码单元

源码按职责分为 14 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；同一文件 `打印处理器与监视器DLL.cpp` 的各段按源码顺序拼合（去掉各块首行 `// 打印处理器与监视器DLL.cpp 第 n/14 段` 注释）即得可由 `构建：`/`校验：` 处理的单文件程序。第 1–4 段为声明、日志、JSON 解析与配置读取，第 5–6 段为参数与配置合并校验，第 7–9 段为 `reg.exe`、注册表/文件与 Spooler 控制，第 10–12 段为自检、应用与恢复，第 13–14 段为入口与最小 DLL 导出。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，写意图、约束与失败走向。

### 1. 文件头、编译期默认值、受控错误与配置结构

本段给出 `打印处理器与监视器DLL.cpp` 的用途注释、编译宏与头文件集合、打印子系统的注册表路径与服务名常量、保留名列表、`CardError` 错误类型以及命令行 `Options` 与合并后 `Config` 结构。`MONITOR2`/`MONITORINIT`/`PRINTPROCESSOROPENDATA` 只以不透明前向声明出现，最小 DLL 返回失败时无需填充结构体，避免引入完整打印驱动 SDK 依赖；工具全局状态仅日志阈值，不保存系统句柄。

```cpp
// 打印处理器与监视器DLL.cpp 第 1/14 段：文件头、常量、受控错误与配置结构
// 打印处理器与监视器 DLL 白利用 —— R-C2X-240 源文件头；仅在自备隔离测试机以管理员令牌使用。
// 用途：同一源文件编译为管理员工具 EXE（备份 → 复制 DLL → 写打印处理器/监视器注册表 →
//       停启 Spooler → 核对服务与模块 → 还原）和最小自检 DLL（导出 InitializePrintMonitor2 /
//       EnumPrintProcessors / OpenPrintProcessor），观察 spoolsv.exe 的模块加载与失败分支。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--dll-path、--dll-name、--pp-name、--mon-name、
//       --backup-reg、--mode monitor|processor、--apply、--restore、--selftest、--no-restart。
// 依赖：Windows SDK 10.0.22621、advapi32.lib、kernel32.lib、MSVC 19.3x x64、系统 reg.exe。
// 输出：stderr 上 JSON Lines 日志（D02 第 4 节），stdout 上 selftest/help 摘要；退出码 0–4。
// 边界：仅自备隔离测试机；拒绝覆盖已存在键或 DLL；不针对系统/第三方既有处理器与监视器。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：TokenElevation、SERVICE_STATUS_PROCESS、RegDeleteTreeW 可用
#endif
#include <windows.h>
#include <winreg.h>
#include <tlhelp32.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <string>
#include <utility>
#include <vector>
// 不透明前向声明：最小 DLL 不填充 MONITOR2/PRINTPROCESSOROPENDATA 内容，故无需 winspool.h 的完整布局；
// 若读者要扩展为正常挂接的监视器或处理器，应改为包含 <winspool.h> 并补齐对应结构体与回调。
struct _MONITORINIT;
using PMONITORINIT = _MONITORINIT*;
struct _MONITOR2;
using PMONITOR2 = _MONITOR2*;
struct _PRINTPROCESSOROPENDATA;
using LPPRINTPROCESSOROPENDATA = _PRINTPROCESSOROPENDATA*;
// 编译期默认宏与 D02 第 2 节占位符对应；默认值只用于隔离靶场，构建时可用 /D 覆盖。
#ifndef CSKF_DLL_PATH_DEFAULT
#define CSKF_DLL_PATH_DEFAULT "C:\\lab\\app\\proxy.dll"
#endif
#ifndef CSKF_DLL_NAME_DEFAULT
#define CSKF_DLL_NAME_DEFAULT "cskfprnt"
#endif
#ifndef CSKF_PP_NAME_DEFAULT
#define CSKF_PP_NAME_DEFAULT "CSKFPrintProc"
#endif
#ifndef CSKF_MON_NAME_DEFAULT
#define CSKF_MON_NAME_DEFAULT "CSKFMonitor"
#endif
#ifndef CSKF_BACKUP_REG_DEFAULT
#define CSKF_BACKUP_REG_DEFAULT "./backup/print-key.reg"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
namespace {
// 打印子系统根键与两个挂接基路径；处理器在 Windows x64 环境子键下，监视器在 Monitors 子键下。
constexpr wchar_t kPrintRoot[] = L"SYSTEM\\CurrentControlSet\\Control\\Print";
constexpr wchar_t kProcBase[] =
    L"SYSTEM\\CurrentControlSet\\Control\\Print\\Environments\\Windows x64\\Print Processors";
constexpr wchar_t kMonBase[] = L"SYSTEM\\CurrentControlSet\\Control\\Print\\Monitors";
constexpr wchar_t kSpoolerService[] = L"Spooler";
constexpr DWORD kMaxCfgBytes = 1048576;   // D02 配置上限 1 MiB
constexpr DWORD kRegTimeoutMs = 15000;    // reg.exe 子进程等待上限
constexpr DWORD kServiceTimeoutMs = 15000; // Spooler 停/启状态轮询上限
// 保留名粗过滤：避免把自建 DLL/子键命名成系统打印组件；apply 前还会拒绝已存在的文件与键。
const char* const kReservedNames[] = {"winprint", "localspl", "spoolss", "unidrv",
                                      "pscript", "ntprint", "win32spl", "printui"};
// CardError：携带 D02 退出码（0–4）、错误短码与单行详情，由 main 统一写 fatal 日志。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};
// Options：命令行原始值；has* 标记用于实现“命令行 > 环境变量 > JSON > 编译期默认”的优先级。
struct Options {
    bool help = false, selftest = false, apply = false, restore = false, noRestart = false;
    bool modeProcessor = false, hasMode = false;
    bool hasConfig = false, hasLogLevel = false, hasDllPath = false, hasDllName = false;
    bool hasPpName = false, hasMonName = false, hasBackupReg = false;
    std::string configFile, logLevel, dllPath, dllName, ppName, monName, backupReg;
};
// Config：合并并校验后的运行配置；processor=true 走打印处理器路径，false 走打印监视器路径。
struct Config {
    bool processor = false, apply = false, restore = false, selftest = true, noRestart = false;
    std::string logLevel, dllPath, dllName, ppName, monName, backupReg;
    bool jsonLoaded = false;  // 仅供日志区分是否读到 JSON 文件，不参与业务判断
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；由合并后的 log_level 更新。
```

条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译并链接 `advapi32.lib`、`kernel32.lib`；宏在包含 `windows.h` 前定义。
检测/噪声：无独立行为，随主流程（配置加载、备份复制、注册表写入与服务停启）触发；本段只有编译期声明与静态存储，不产生文件、注册表或服务事件。

### 2. 日志级别、JSON Lines 输出、编码转换与错误文本

本段实现 `stderr` 上的 D02 JSON Lines 日志与基础转换：`levelOf` 解析级别名，`jsonEscape` 转义消息，`utcNow` 生成 UTC 毫秒时间戳，`emitLog` 按 `g_logLevel` 过滤并输出固定字段行；`utf8ToWide`/`wideToUtf8`/`ansiToUtf8` 统一内部 UTF-8 与 Win32 UTF-16 路径，`getEnvUtf8` 读取 `CSKF_*` 环境变量，`winErr` 把 Win32 错误码格式化为单行文本。所有转换只处理内存字符串，不落盘。

```cpp
// 打印处理器与监视器DLL.cpp 第 2/14 段：日志级别、JSON Lines 输出、编码转换与错误文本
// levelOf：把级别名映射为 0..3 阈值；输入为配置值或常量，返回 -1 表示非法枚举。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;  // 非 D02 枚举值，调用方按 E_ARG 拒绝
}
// jsonEscape：按 RFC 8259 转义 msg/err 中的引号、反斜杠与 C0 控制字符，输出不含外层引号；UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：取系统时钟生成 RFC 3339 UTC 毫秒时间戳（带 Z），供 JSON Lines 的 ts 字段使用。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday, utc.tm_hour,
                  utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：按 D02 第 4 节写单行 JSON Lines 到 stderr；低于 g_logLevel 丢弃，写失败不影响退出码。
// 输入：lvl 数值、levelName/event、rc（0–4）、msg，可选 err 与 bytes（负数表示省略）；无返回值。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    if (lvl < g_logLevel) return;  // 阈值过滤，避免 DEBUG 细节淹没关键记录
    // 固定字段每行必出：component 固定 printpersist，session_id/task_id 恒为空串
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"printpersist\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选 err 只在提供时输出，同样限长并转义，防止破坏单行 JSON
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    // 可选 bytes 只在非负时输出，用于备份文件与复制 DLL 的字节数
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// utf8ToWide：把内部 UTF-8 字符串转为 UTF-16；空串或非法 UTF-8 返回空 wstring（调用方再校验）。
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                                static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return {};  // 含非法 UTF-8 时转换失败，后续 Win32 调用会因空路径报错
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                        static_cast<int>(s.size()), &w[0], n);
    return w;
}
// wideToUtf8：把 UTF-16 缓冲转为 UTF-8；len 为字符数（-1 表示以 NUL 结尾），失败返回空串。
std::string wideToUtf8(const wchar_t* w, int len = -1) {
    if (!w) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w, len, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, len, &s[0], n, nullptr, nullptr);
    return s;
}
// ansiToUtf8：把 argv 的 ANSI 代码页转为 UTF-8，供内部统一存储与日志输出；失败返回空串。
std::string ansiToUtf8(const char* s) {
    if (!s || !*s) return {};
    int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);  // 含结尾 NUL 的宽字符数
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n);
    return wideToUtf8(w.c_str());  // 去掉末尾 NUL 后转 UTF-8
}
// getEnvUtf8：读取 CSKF_* 环境变量并转 UTF-8；未设置或空串返回 false，值写入 out。
bool getEnvUtf8(const char* name, std::string& out) {
    std::wstring wname = utf8ToWide(name);
    if (wname.empty()) return false;
    wchar_t buf[2048]{};  // 配置路径与名称上限远小于 2048，超出按未设置处理
    DWORD n = GetEnvironmentVariableW(wname.c_str(), buf, 2048);
    if (n == 0 || n >= 2048) return false;
    out = wideToUtf8(buf, static_cast<int>(n));
    return true;
}
// winErr：把 Win32 错误码格式化为“win32=<码> <系统文本>”单行文本，去掉系统消息末尾换行。
std::string winErr(DWORD e) {
    char msg[256]{};
    DWORD n = FormatMessageA(FORMAT_MESSAGE_FROM_SYSTEM | FORMAT_MESSAGE_IGNORE_INSERTS,
                             nullptr, e, 0, msg, sizeof(msg), nullptr);
    std::string text = "win32=" + std::to_string(e);
    if (n > 0) {
        while (n > 0 && (msg[n - 1] == '\r' || msg[n - 1] == '\n' || msg[n - 1] == ' ')) --n;
        if (n > 0) text += " " + std::string(msg, n);
    }
    return text;
}
```

条件：日志始终写 `stderr` 并按 `<LOG_LEVEL>` 过滤；编码转换只处理内存字符串；环境变量只读 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_DLL_PATH`、`CSKF_DLL_NAME`、`CSKF_PP_NAME`、`CSKF_MON_NAME`、`CSKF_BACKUP_REG`。
检测/噪声：无独立行为，随主流程（各段日志事件）触发；日志为程序自产记录，不写凭据、令牌或完整文件内容；重定向 `stderr` 到文件属于调用方行为。

### 3. UTF-8 校验与 JSON 词法解析

本段实现配置文件的 UTF-8 校验与 JSON 词法层：`validUtf8` 按 RFC 3629 拒绝非法序列，`JsonEntry` 保存一个顶层键值，`JsonParser` 提供空白跳过、`\uXXXX` 解码、字符串解析与未知值递归跳过，并在结构体末尾声明 `parseObject` 供下一段定义。这样已知字段读取字符串、未知字段按任意 JSON 值跳过，重复键、控制字符与过深嵌套都在词法层被拒绝。

```cpp
// 打印处理器与监视器DLL.cpp 第 3/14 段：UTF-8 校验与 JSON 词法解析
// validUtf8：按 RFC 3629 校验 UTF-8 字节序列；输入为配置文本，非法时 badPos 指向首个坏字节并返回 false。
bool validUtf8(const std::string& s, size_t& badPos) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        size_t need = 0;
        unsigned cp = 0;
        // 1 字节 ASCII 直接通过；2–4 字节序列先取首字节低位并拒绝非法前缀
        if (c < 0x80) { ++i; continue; }
        else if ((c & 0xE0) == 0xC0) { need = 1; cp = c & 0x1F; if (cp < 2) { badPos = i; return false; } }
        else if ((c & 0xF0) == 0xE0) { need = 2; cp = c & 0x0F; }
        else if ((c & 0xF8) == 0xF0) { need = 3; cp = c & 0x07; if (cp > 4) { badPos = i; return false; } }
        else { badPos = i; return false; }
        // 截断序列与后续字节必须是 10xxxxxx 形式，否则记录位置失败
        if (i + need >= s.size()) { badPos = i; return false; }
        for (size_t k = 1; k <= need; ++k) {
            unsigned char t = static_cast<unsigned char>(s[i + k]);
            if ((t & 0xC0) != 0x80) { badPos = i + k; return false; }
            cp = (cp << 6) | (t & 0x3F);
        }
        // 拒绝过长编码、UTF-16 代理区码点与超过 U+10FFFF 的值
        if ((need == 1 && cp < 0x80) || (need == 2 && cp < 0x800) || (need == 3 && cp < 0x10000) ||
            (cp >= 0xD800 && cp <= 0xDFFF) || cp > 0x10FFFF) { badPos = i; return false; }
        i += need + 1;
    }
    return true;
}
// JsonEntry：顶层对象的一个键值；isString=false 表示值为非字符串（未知字段允许，已知字段由加载层拒绝）。
struct JsonEntry {
    std::string key;
    bool isString = false;
    std::string value;
};
// JsonParser：严格 JSON 游标；只解析 UTF-8 文本，不分配语法树，错误原因写入 err 供 E_JSON 日志使用。
struct JsonParser {
    const std::string& s;
    size_t p = 0;
    std::string err;
    explicit JsonParser(const std::string& t) : s(t) {}
    // ws：跳过 RFC 8259 允许的空格、制表符、回车与换行，只在语法位置调用。
    void ws() {
        while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p;
    }
    // hex4：读取 \u 后的 4 位十六进制到 v；输入不足或出现非十六进制字符返回 false 并写 err。
    bool hex4(unsigned& v) {
        if (p + 4 > s.size()) { err = "short \\u escape"; return false; }
        v = 0;
        for (int i = 0; i < 4; ++i) {
            char c = s[p++];
            v <<= 4;
            if (c >= '0' && c <= '9') v |= static_cast<unsigned>(c - '0');
            else if (c >= 'a' && c <= 'f') v |= static_cast<unsigned>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') v |= static_cast<unsigned>(c - 'A' + 10);
            else { err = "bad hex digit"; return false; }
        }
        return true;
    }
    // parseString：从当前双引号解析 JSON 字符串到 out；支持常用转义与 UTF-16 代理对，失败写 err。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p] != '"') { err = "expected string"; return false; }
        ++p;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;  // 结束引号
            if (c < 0x20) { err = "control character in string"; return false; }  // RFC 8259 禁止未转义控制字符
            if (c != '\\') { out += static_cast<char>(c); continue; }  // 普通字节原样保留
            if (p >= s.size()) { err = "truncated escape"; return false; }
            char e = s[p++];
            switch (e) {
                case '"': out += '"'; break;
                case '\\': out += '\\'; break;
                case '/': out += '/'; break;
                case 'b': out += '\b'; break;
                case 'f': out += '\f'; break;
                case 'n': out += '\n'; break;
                case 'r': out += '\r'; break;
                case 't': out += '\t'; break;
                case 'u': {
                    unsigned cp = 0;
                    if (!hex4(cp)) return false;
                    // 高代理必须紧跟低代理，合并为补充平面码点
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') {
                            err = "bad surrogate pair"; return false;
                        }
                        p += 2;
                        unsigned lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) { err = "bad surrogate pair"; return false; }
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    }
                    // 按码点范围编码为 UTF-8；配置字段通常为 ASCII，此处保留完整处理以便路径含中文
                    if (cp <= 0x7F) out += static_cast<char>(cp);
                    else if (cp <= 0x7FF) {
                        out += static_cast<char>(0xC0 | (cp >> 6));
                        out += static_cast<char>(0x80 | (cp & 0x3F));
                    } else if (cp <= 0xFFFF) {
                        out += static_cast<char>(0xE0 | (cp >> 12));
                        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
                        out += static_cast<char>(0x80 | (cp & 0x3F));
                    } else {
                        out += static_cast<char>(0xF0 | (cp >> 18));
                        out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
                        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
                        out += static_cast<char>(0x80 | (cp & 0x3F));
                    }
                    break;
                }
                default: err = "bad escape"; return false;
            }
        }
        err = "unterminated string";
        return false;
    }
    // skipValue：递归跳过一个未知字段的任意 JSON 值；depth>16 拒绝，非法 token 写 err 返回 false。
    bool skipValue(int depth) {
        if (depth > 16) { err = "nesting too deep"; return false; }
        ws();
        if (p >= s.size()) { err = "unexpected end"; return false; }
        char c = s[p];
        // 字符串、对象、数组分别进入对应分支；对象与数组内部递归跳过
        if (c == '"') { std::string tmp; return parseString(tmp); }
        if (c == '{') {
            ++p; ws();
            if (p < s.size() && s[p] == '}') { ++p; return true; }
            while (true) {
                ws(); std::string key;
                if (!parseString(key)) return false;
                ws();
                if (p >= s.size() || s[p] != ':') { err = "expected ':'"; return false; }
                ++p;
                if (!skipValue(depth + 1)) return false;
                ws();
                if (p < s.size() && s[p] == ',') { ++p; continue; }
                if (p < s.size() && s[p] == '}') { ++p; return true; }
                err = "expected ',' or '}'"; return false;
            }
        }
        if (c == '[') {
            ++p; ws();
            if (p < s.size() && s[p] == ']') { ++p; return true; }
            while (true) {
                if (!skipValue(depth + 1)) return false;
                ws();
                if (p < s.size() && s[p] == ',') { ++p; continue; }
                if (p < s.size() && s[p] == ']') { ++p; return true; }
                err = "expected ',' or ']'"; return false;
            }
        }
        // 字面量与数字只做词法跳过；不检查数值范围，因为配置加载不使用未知字段值
        if (c == 't' && s.compare(p, 4, "true") == 0) { p += 4; return true; }
        if (c == 'f' && s.compare(p, 5, "false") == 0) { p += 5; return true; }
        if (c == 'n' && s.compare(p, 4, "null") == 0) { p += 4; return true; }
        if (c == '-' || std::isdigit(static_cast<unsigned char>(c))) {
            if (s[p] == '-') ++p;
            size_t digits = 0;
            while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) { ++p; ++digits; }
            if (digits == 0) { err = "bad number"; return false; }
            if (p < s.size() && s[p] == '.') {
                ++p; size_t frac = 0;
                while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) { ++p; ++frac; }
                if (frac == 0) { err = "bad number fraction"; return false; }
            }
            if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
                ++p;
                if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
                size_t exp = 0;
                while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) { ++p; ++exp; }
                if (exp == 0) { err = "bad number exponent"; return false; }
            }
            return true;
        }
        err = "unexpected token"; return false;
    }
    // parseObject：在下一段定义；要求顶层对象、键不重复、无尾随内容。
    bool parseObject(std::vector<JsonEntry>& out);
};
```

条件：配置文件按原始字节读入后先过 BOM、UTF-8 与 JSON 语法检查；嵌套深度上限 16；`parseObject` 定义在下一段，拼接后为完整成员函数。
检测/噪声：无独立行为，只在内存中校验与解析配置文本，不产生文件、注册表或网络访问；解析失败按 `E_JSON`(3) 退出。

### 4. 顶层对象解析、JSON 文本封装与有界文件读取

本段补全 `JsonParser::parseObject`，把所有顶层键值收集到 `JsonEntry` 列表并拒绝重复键与尾随内容；`parseJsonText` 在解析前检查 UTF-8 无 BOM 并按 `E_JSON` 抛错；`readTextFileBounded` 用 Win32 `CreateFileW` 读取最多 1 MiB 的配置文件，区分“默认路径不存在”（返回 false）与“显式路径不存在/访问被拒/超限”（抛 `E_ARG`/`E_PERM`/`E_JSON`）。这样配置加载层只处理业务合并，不承担文件错误分类。

```cpp
// 打印处理器与监视器DLL.cpp 第 4/14 段：顶层对象解析、JSON 文本封装与有界文件读取
// JsonParser::parseObject：解析顶层对象并收集所有键值；要求顶层为 '{'、键不重复、无尾随内容。
bool JsonParser::parseObject(std::vector<JsonEntry>& out) {
    ws();
    // 顶层必须是对象，数组/字符串/数字/null 都按 D02 视为 E_JSON
    if (p >= s.size() || s[p] != '{') { err = "top-level must be object"; return false; }
    ++p; ws();
    // 空对象直接结束；后面若还有非空白字符视为尾随内容
    if (p < s.size() && s[p] == '}') {
        ++p; ws();
        if (p != s.size()) { err = "trailing content"; return false; }
        return true;
    }
    while (true) {
        ws();
        JsonEntry e;
        if (!parseString(e.key)) return false;  // 键必须是字符串
        ws();
        if (p >= s.size() || s[p] != ':') { err = "expected ':'"; return false; }
        ++p; ws();
        if (p >= s.size()) { err = "unexpected end"; return false; }
        // 已知字段读取字符串值；非字符串先记录 isString=false，由加载层决定忽略或拒绝
        if (s[p] == '"') {
            e.isString = true;
            if (!parseString(e.value)) return false;
        } else {
            if (!skipValue(0)) return false;
        }
        // 重复键在加载前拒绝，避免同一字段被后值静默覆盖
        for (const auto& prev : out) {
            if (prev.key == e.key) { err = "duplicate key: " + e.key; return false; }
        }
        out.push_back(std::move(e));
        ws();
        if (p < s.size() && s[p] == ',') { ++p; continue; }  // 下一个成员
        if (p < s.size() && s[p] == '}') { ++p; break; }    // 对象结束
        err = "expected ',' or '}'"; return false;
    }
    ws();
    // 对象闭合后只允许空白，拒绝第二段 JSON 或注释
    if (p != s.size()) { err = "trailing content"; return false; }
    return true;
}
// parseJsonText：校验 BOM、UTF-8 与顶层对象后解析全部键值；失败按 D02 抛 E_JSON(3)。
void parseJsonText(const std::string& text, std::vector<JsonEntry>& out) {
    // UTF-8 BOM 会让首字符不是 '{'，按 D02 明确拒绝而不是静默跳过
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF) {
        throw CardError(3, "E_JSON", "config must be UTF-8 without BOM");
    }
    size_t bad = 0;
    if (!validUtf8(text, bad)) {
        throw CardError(3, "E_JSON", "config is not valid UTF-8 at byte " + std::to_string(bad));
    }
    JsonParser parser(text);
    if (!parser.parseObject(out)) throw CardError(3, "E_JSON", "json parse failed: " + parser.err);
}
// readTextFileBounded：读取 ≤maxBytes 的 UTF-8 配置文件；默认路径不存在返回 false，显式路径不存在抛 E_ARG。
// 访问被拒抛 E_PERM(4)，超限抛 E_JSON(3)，其他 IO 错误抛 E_INTERNAL(2)。
bool readTextFileBounded(const std::wstring& path, size_t maxBytes, std::string& out) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) return false;
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    }
    LARGE_INTEGER sz{};
    // 先取文件大小并拒绝超过 1 MiB 的配置，避免一次性分配过大缓冲
    if (!GetFileSizeEx(h, &sz)) {
        DWORD e = GetLastError();
        CloseHandle(h);
        throw CardError(2, "E_INTERNAL", "config size query failed: " + winErr(e));
    }
    if (sz.QuadPart < 0 || sz.QuadPart > static_cast<LONGLONG>(maxBytes)) {
        CloseHandle(h);
        throw CardError(3, "E_JSON", "config exceeds 1 MiB");
    }
    out.resize(static_cast<size_t>(sz.QuadPart));
    size_t off = 0;
    // 分块读满文件；中途 EOF 或读失败都关闭句柄后按内部错误返回
    while (off < out.size()) {
        DWORD want = static_cast<DWORD>(std::min<size_t>(out.size() - off, 1u << 20));
        DWORD got = 0;
        if (!ReadFile(h, &out[off], want, &got, nullptr)) {
            DWORD e = GetLastError();
            CloseHandle(h);
            throw CardError(2, "E_INTERNAL", "config read failed: " + winErr(e));
        }
        if (got == 0) break;
        off += got;
    }
    CloseHandle(h);
    out.resize(off);
    return true;
}
```

条件：配置文件 ≤1 MiB、UTF-8 无 BOM、顶层为对象；已知 JSON 字段类型在下一段校验；显式配置不存在退出 1，默认配置不存在由调用方记 WARN 继续。
检测/噪声：只读配置文本，不改注册表、不写文件；配置读取可能留下文件审计记录；解析失败由 `main` 写 `fatal` 日志并退出 3。

### 5. 命令行参数解析与模式互斥

本段解析管理员工具的选项：`needValue` 负责取选项值并拒绝缺值/空值，`parseArgs` 逐个识别 `--config`、`--log-level`、`--dll-path`、`--dll-name`、`--pp-name`、`--mon-name`、`--backup-reg`、`--mode`、`--apply`、`--restore`、`--selftest`、`--no-restart` 与 `--help`。`--apply`/`--restore`/`--selftest` 三选一，冲突或未知参数按 `E_ARG`(1) 拒绝；`--no-restart` 只允许与 `--apply` 同用；`--help` 立即返回，不读取配置也不访问系统。默认无动作模式由配置层按 `selftest` 处理。

```cpp
// 打印处理器与监视器DLL.cpp 第 5/14 段：命令行参数解析与模式互斥
// CSKF_CONFIG 默认入口路径；显式 --config 或 CSKF_CONFIG 不存在时按 E_ARG 退出。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
// needValue：取当前选项的下一个参数并转为 UTF-8；缺失或空值抛 E_ARG(1)，避免后续空路径误操作。
std::string needValue(int argc, char** argv, int& i, const char* opt) {
    if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string("missing value for ") + opt);
    std::string v = ansiToUtf8(argv[++i]);
    if (v.empty()) throw CardError(1, "E_ARG", std::string("empty value for ") + opt);
    return v;
}
// parseArgs：解析全部命令行选项；未知参数、缺值、模式冲突、非法 mode 或 --no-restart 误用均抛 E_ARG(1)。
Options parseArgs(int argc, char** argv) {
    Options o;
    int modes = 0;  // 统计显式动作模式，>1 视为冲突
    for (int i = 1; i < argc; ++i) {
        std::string a = ansiToUtf8(argv[i]);
        // --help 立即返回：不要求管理员、不要求配置文件存在
        if (a == "--help") { o.help = true; return o; }
        else if (a == "--selftest") { o.selftest = true; ++modes; }
        else if (a == "--apply") { o.apply = true; ++modes; }
        else if (a == "--restore") { o.restore = true; ++modes; }
        else if (a == "--no-restart") { o.noRestart = true; }
        else if (a == "--config") { o.configFile = needValue(argc, argv, i, "--config"); o.hasConfig = true; }
        else if (a == "--log-level") { o.logLevel = needValue(argc, argv, i, "--log-level"); o.hasLogLevel = true; }
        else if (a == "--dll-path") { o.dllPath = needValue(argc, argv, i, "--dll-path"); o.hasDllPath = true; }
        else if (a == "--dll-name") { o.dllName = needValue(argc, argv, i, "--dll-name"); o.hasDllName = true; }
        else if (a == "--pp-name") { o.ppName = needValue(argc, argv, i, "--pp-name"); o.hasPpName = true; }
        else if (a == "--mon-name") { o.monName = needValue(argc, argv, i, "--mon-name"); o.hasMonName = true; }
        else if (a == "--backup-reg") { o.backupReg = needValue(argc, argv, i, "--backup-reg"); o.hasBackupReg = true; }
        else if (a == "--mode") {
            // 模式名只接受 monitor/processor；其它值直接拒绝，避免写错注册表分支
            std::string m = needValue(argc, argv, i, "--mode");
            if (m == "monitor") { o.modeProcessor = false; o.hasMode = true; }
            else if (m == "processor") { o.modeProcessor = true; o.hasMode = true; }
            else throw CardError(1, "E_ARG", "--mode must be monitor or processor");
        } else {
            throw CardError(1, "E_ARG", "unknown argument: " + a);
        }
    }
    // 动作模式互斥：避免一次调用同时备份、恢复或自检产生歧义
    if (modes > 1) throw CardError(1, "E_ARG", "--apply, --restore and --selftest are mutually exclusive");
    // --no-restart 只影响 apply 的停启步骤；restore 必须完成停服务、删文件与重启
    if (o.noRestart && !o.apply) throw CardError(1, "E_ARG", "--no-restart requires --apply");
    return o;
}
```

条件：只接受本段列出的选项与 `--mode monitor|processor`；默认 `--mode monitor`；`--apply`/`--restore`/`--selftest` 互斥，`--no-restart` 仅配 `--apply`；`--help` 不展开配置。
检测/噪声：无独立行为，只解析进程参数；参数错误由 `main` 写 `fatal` 日志并以 `E_ARG`(1) 退出，不触碰文件、注册表或服务。

### 6. 配置四层合并、字段校验与启动日志

本段实现 D02 四层配置合并：先按 `--config` > `CSKF_CONFIG` > `./cskf.json` 解析入口并读取 JSON（默认文件缺失记 WARN 继续，显式路径缺失退出 1），再用一个小型 lambda `pick` 对每个字段依次取命令行、`CSKF_*` 环境变量（非空）、JSON 字段、编译期默认宏。`validateConfig` 校验 `<DLL_PATH>`/`<BACKUP_REG>` 扩展名与长度、`<DLL_NAME>` 的小写词法、`<PP_NAME>`/`<MON_NAME>` 的键名合法性及保留名；合并结果写入全局日志阈值并输出 `config.loaded`，只记字段摘要不打印配置原文。

```cpp
// 打印处理器与监视器DLL.cpp 第 6/14 段：配置四层合并、字段校验与启动日志
// lowerAscii：返回 ASCII 小写副本，仅用于保留名与扩展名的大小写无关比较。
std::string lowerAscii(std::string s) {
    for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}
// endsWithNoCase：判断字符串是否以指定后缀结尾（ASCII 大小写无关），用于 .dll/.reg 扩展名约束。
bool endsWithNoCase(const std::string& s, const char* suffix) {
    std::string a = lowerAscii(s);
    std::string b = lowerAscii(suffix);
    return a.size() >= b.size() && a.compare(a.size() - b.size(), b.size(), b) == 0;
}
// validDllStem：校验 <DLL_NAME> 词法（1–32 字符、以小写字母开头，只含小写字母/数字/_/-），不含扩展名。
bool validDllStem(const std::string& s) {
    if (s.empty() || s.size() > 32) return false;
    if (!(s[0] >= 'a' && s[0] <= 'z')) return false;
    for (char c : s) {
        bool ok = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-';
        if (!ok) return false;  // 拒绝点号、斜杠与空格，避免路径穿越或名称歧义
    }
    return true;
}
// validKeyName：校验 <PP_NAME>/<MON_NAME> 词法（1–64 字符，仅字母/数字/_/-），不接受空格与反斜杠。
bool validKeyName(const std::string& s) {
    if (s.empty() || s.size() > 64) return false;
    for (char c : s) {
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
                  (c >= '0' && c <= '9') || c == '_' || c == '-';
        if (!ok) return false;
    }
    return true;
}
// isReservedName：判断名称（ASCII 大小写无关）是否命中系统打印组件保留名列表。
bool isReservedName(const std::string& s) {
    std::string low = lowerAscii(s);
    for (const char* r : kReservedNames) {
        if (low == r) return true;  // 命中 winprint/localspl 等系统组件名，直接拒绝
    }
    return false;
}
// validateConfig：校验最终配置；任一路径/名称/扩展名违规抛 E_ARG(1)，不进入任何写操作。
void validateConfig(const Config& c) {
    // 源 DLL 路径必须为 .dll 且 ≤260 字节；真实存在性与 PE 位数在 apply/selftest 检查
    if (c.dllPath.empty() || c.dllPath.size() > 260 || !endsWithNoCase(c.dllPath, ".dll"))
        throw CardError(1, "E_ARG", "dll_path must be a .dll path of 1-260 chars");
    // DLL 文件名主干只允许小写词法，且不得命中保留名
    if (!validDllStem(c.dllName) || isReservedName(c.dllName))
        throw CardError(1, "E_ARG", "dll_name invalid or reserved");
    // 处理器与监视器子键名均限制字符集并拒绝保留名，避免覆盖系统默认项
    if (!validKeyName(c.ppName) || isReservedName(c.ppName))
        throw CardError(1, "E_ARG", "pp_name invalid or reserved");
    if (!validKeyName(c.monName) || isReservedName(c.monName))
        throw CardError(1, "E_ARG", "mon_name invalid or reserved");
    // 备份必须落为 .reg 文件并受路径长度限制，便于 reg export/import 直接使用
    if (c.backupReg.empty() || c.backupReg.size() > 260 || !endsWithNoCase(c.backupReg, ".reg"))
        throw CardError(1, "E_ARG", "backup_reg must be a .reg path of 1-260 chars");
}
// loadConfig：读取 JSON、合并四层优先级并校验；返回最终 Config，失败抛 CardError(1/3/4/2)。
Config loadConfig(const Options& o) {
    Config c;
    c.processor = o.hasMode ? o.modeProcessor : false;  // 未指定 --mode 默认监视器路径
    c.apply = o.apply; c.restore = o.restore;
    c.selftest = o.selftest || (!o.apply && !o.restore);  // 无动作模式时默认只读自检
    c.noRestart = o.noRestart;
    // 入口路径：命令行 > CSKF_CONFIG（非空）> CSKF_CONFIG_DEFAULT，并标记是否为显式指定
    std::string cfgPath = CSKF_CONFIG_DEFAULT;
    bool explicitPath = false;
    std::string envCfg;
    if (getEnvUtf8("CSKF_CONFIG", envCfg) && !envCfg.empty()) { cfgPath = envCfg; explicitPath = true; }
    if (o.hasConfig) { cfgPath = o.configFile; explicitPath = true; }
    std::vector<JsonEntry> entries;
    bool defaultMissing = false;
    // 读取配置文本：显式路径不存在按 E_ARG，默认路径不存在留到日志阈值确定后记 WARN
    if (cfgPath.empty()) {
        if (explicitPath) throw CardError(1, "E_ARG", "config path is empty");
    } else {
        std::string text;
        bool found = readTextFileBounded(utf8ToWide(cfgPath), kMaxCfgBytes, text);
        if (!found) {
            if (explicitPath) throw CardError(1, "E_ARG", "config file not found: " + cfgPath);
            defaultMissing = true;
        } else {
            parseJsonText(text, entries);
            c.jsonLoaded = true;
        }
    }
    // 已知字段与未知字段分类：已知字段非字符串按 E_VERIFY，未知字段只记 WARN 键名
    const char* known[] = {"log_level", "dll_path", "dll_name", "pp_name", "mon_name", "backup_reg"};
    std::vector<std::string> unknown;
    for (const auto& e : entries) {
        bool isKnown = false;
        for (const char* k : known) {
            if (e.key == k) {
                isKnown = true;
                if (!e.isString) throw CardError(3, "E_VERIFY", std::string("config field must be string: ") + k);
                break;
            }
        }
        if (!isKnown) unknown.push_back(e.key);
    }
    // jstr：按字段名取 JSON 字符串值；类型已在上面检查，未找到时 has=false
    auto jstr = [&](const char* key, bool& has) -> std::string {
        has = false;
        for (const auto& e : entries) {
            if (e.key == key) { has = true; return e.value; }
        }
        return {};
    };
    // pick：实现命令行 > 环境变量（非空）> JSON > 编译期默认宏的单字段合并
    auto pick = [&](bool hasCli, const std::string& cli, const char* envName,
                    const char* jsonKey, const char* def) -> std::string {
        if (hasCli) return cli;  // 命令行优先级最高
        std::string ev;
        if (getEnvUtf8(envName, ev) && !ev.empty()) return ev;  // 环境变量空串视为未设置
        bool hasJ = false;
        std::string jv = jstr(jsonKey, hasJ);
        if (hasJ) return jv;
        return std::string(def);  // 编译期默认宏；只在隔离靶场作默认值
    };
    // 逐字段合并；默认宏均来自 D02 或本卡声明的占位符默认值
    c.logLevel = pick(o.hasLogLevel, o.logLevel, "CSKF_LOG_LEVEL", "log_level", CSKF_LOG_LEVEL_DEFAULT);
    c.dllPath = pick(o.hasDllPath, o.dllPath, "CSKF_DLL_PATH", "dll_path", CSKF_DLL_PATH_DEFAULT);
    c.dllName = pick(o.hasDllName, o.dllName, "CSKF_DLL_NAME", "dll_name", CSKF_DLL_NAME_DEFAULT);
    c.ppName = pick(o.hasPpName, o.ppName, "CSKF_PP_NAME", "pp_name", CSKF_PP_NAME_DEFAULT);
    c.monName = pick(o.hasMonName, o.monName, "CSKF_MON_NAME", "mon_name", CSKF_MON_NAME_DEFAULT);
    c.backupReg = pick(o.hasBackupReg, o.backupReg, "CSKF_BACKUP_REG", "backup_reg", CSKF_BACKUP_REG_DEFAULT);
    // 日志级别先落地，后续 WARN/INFO 才能按最终阈值过滤
    g_logLevel = levelOf(c.logLevel.c_str());
    if (g_logLevel < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    if (defaultMissing) emitLog(2, "WARN", "config.default_missing", 0, "default config missing; using defaults");
    for (const auto& k : unknown) emitLog(2, "WARN", "config.unknown_field", 0, "unknown config field ignored: " + k);
    validateConfig(c);  // 先校验再记 config.loaded，保证日志中的路径与名称合法
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: mode=" + std::string(c.processor ? "processor" : "monitor") +
            " dll=" + c.dllPath + " name=" + c.dllName + " backup=" + c.backupReg +
            " log_level=" + c.logLevel + " json_loaded=" + (c.jsonLoaded ? "true" : "false"));
    return c;
}
```

条件：命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 编译期默认宏；显式配置不存在退出 1（`E_ARG`），默认配置缺失记 `config.default_missing` WARN 后继续；JSON 已知字段非字符串退出 3（`E_VERIFY`），名称/路径/扩展名违规退出 1（`E_ARG`）。
检测/噪声：读取配置只产生配置文件读访问，不写注册表、不复制 DLL、不操作服务；`config.loaded` 只记模式、路径、名称与级别，不打印配置原文；未知字段只记键名。

### 7. `reg.exe` 绝对路径调用、备份导出与备份导入

本段实现备份与导入所需的底层操作：`system32Dir` 定位 `System32`，`quoteArgW` 组装命令行，`runReg` 以 `CreateProcessW` + `CREATE_NO_WINDOW` 运行 `%SystemRoot%\System32\reg.exe` 并等待 15 秒（超时终止子进程），`fileExistsW`/`fileSizeW` 核对文件状态，`ensureParentDir` 逐级创建备份目录，`exportPrintKey` 导出整个 `HKLM\SYSTEM\CurrentControlSet\Control\Print` 根键并核对备份非空，`importBackup` 在恢复阶段导入备份或对缺失文件记 WARN。调用不经过 shell、不从 `PATH` 搜索，避免路径劫持。

```cpp
// 打印处理器与监视器DLL.cpp 第 7/14 段：系统目录定位、reg.exe 调用、父目录创建与备份导入
// ProcResult：reg.exe 子进程执行结果；launched=false 时 err 为 CreateProcessW 错误码。
struct ProcResult {
    bool launched = false;
    DWORD exitCode = 0;
    bool timedOut = false;
    DWORD err = 0;
};
// system32Dir：取本机 System32 绝对路径；失败抛 E_INTERNAL(2)，后续系统目录路径都基于此值。
std::wstring system32Dir() {
    wchar_t buf[MAX_PATH]{};
    UINT n = GetSystemDirectoryW(buf, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) throw CardError(2, "E_INTERNAL", "GetSystemDirectoryW failed");
    return std::wstring(buf, n);
}
// quoteArgW：按 Windows 命令行规则给含空格/制表符/引号的参数加双引号，防止 reg.exe 参数被拆分。
std::wstring quoteArgW(const std::wstring& a) {
    if (!a.empty() && a.find_first_of(L" \t\"") == std::wstring::npos) return a;
    std::wstring out = L"\"";
    for (wchar_t c : a) {
        if (c == L'"') out += L"\\\"";  // 简化转义；正常路径不含引号，保留分支避免异常输入破坏命令行
        else out += c;
    }
    out += L"\"";
    return out;
}
// runReg：以绝对路径 %SystemRoot%\System32\reg.exe 执行 reg 子命令，不经 shell；超时先终止再等待。
// 输入为 reg 参数列表；返回启动状态、退出码与超时标记；不抛出，由调用方按 E_INTERNAL/E_TIMEOUT 分类。
ProcResult runReg(const std::vector<std::wstring>& args) {
    ProcResult r;
    std::wstring exe = system32Dir() + L"\\reg.exe";
    std::wstring cmd = quoteArgW(exe);
    for (const auto& a : args) { cmd += L" "; cmd += quoteArgW(a); }
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    // CreateProcessW 需要可写命令行缓冲；令牌为管理员时可正常打开 HKLM 与写备份文件
    std::vector<wchar_t> mutableCmd(cmd.begin(), cmd.end());
    mutableCmd.push_back(L'\0');
    if (!CreateProcessW(exe.c_str(), mutableCmd.data(), nullptr, nullptr, FALSE,
                        CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi)) {
        r.err = GetLastError();
        return r;
    }
    r.launched = true;
    // 等待子进程最多 15 秒；超时必须终止，避免恢复流程挂死
    DWORD wr = WaitForSingleObject(pi.hProcess, kRegTimeoutMs);
    if (wr == WAIT_TIMEOUT) {
        r.timedOut = true;
        TerminateProcess(pi.hProcess, 1);
        WaitForSingleObject(pi.hProcess, 1000);
    } else {
        GetExitCodeProcess(pi.hProcess, &r.exitCode);
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return r;
}
// fileExistsW：判断路径存在且不是目录；仅用于普通文件（DLL、备份、配置）的存在性检查。
bool fileExistsW(const std::wstring& p) {
    DWORD a = GetFileAttributesW(p.c_str());
    return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY) == 0;
}
// fileSizeW：返回普通文件字节数，失败返回 -1；用于备份非空与复制后 DLL 大小记录。
long long fileSizeW(const std::wstring& p) {
    WIN32_FILE_ATTRIBUTE_DATA fad{};
    if (!GetFileAttributesExW(p.c_str(), GetFileExInfoStandard, &fad)) return -1;
    LARGE_INTEGER sz{};
    sz.HighPart = fad.nFileSizeHigh;
    sz.LowPart = fad.nFileSizeLow;
    return static_cast<long long>(sz.QuadPart);
}
// ensureParentDir：逐级创建 path 的父目录；已存在忽略，失败按 E_PERM(4)/E_INTERNAL(2) 抛出。
void ensureParentDir(const std::wstring& path) {
    size_t pos = path.find_last_of(L"\\/");
    if (pos == std::wstring::npos || pos == 0) return;  // 当前目录下的文件名无需创建目录
    std::wstring dir = path.substr(0, pos);
    // 从根之后逐段创建前缀；跳过盘符后的第一个分隔符（如 C:\）
    for (size_t i = 1; i < dir.size(); ++i) {
        if (dir[i] == L'\\' || dir[i] == L'/') {
            if (dir[i - 1] == L':') continue;
            std::wstring sub = dir.substr(0, i);
            if (!CreateDirectoryW(sub.c_str(), nullptr)) {
                DWORD e = GetLastError();
                if (e != ERROR_ALREADY_EXISTS) {
                    if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "mkdir denied: " + winErr(e));
                    throw CardError(2, "E_INTERNAL", "mkdir failed: " + winErr(e));
                }
            }
        }
    }
    // 创建最后一级目录（或相对路径 ./backup 这类单级目录）
    if (!CreateDirectoryW(dir.c_str(), nullptr)) {
        DWORD e = GetLastError();
        if (e != ERROR_ALREADY_EXISTS) {
            if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "mkdir denied: " + winErr(e));
            throw CardError(2, "E_INTERNAL", "mkdir failed: " + winErr(e));
        }
    }
}
// exportPrintKey：把 HKLM Print 根键导出到 <BACKUP_REG> 并核对非空；覆盖已有备份记 WARN。
// 失败分支：reg.exe 启动/非零退出按 E_INTERNAL(2)，超时 E_TIMEOUT(2)，导出后文件缺失/为空 E_VERIFY(3)。
void exportPrintKey(const Config& c) {
    std::wstring backup = utf8ToWide(c.backupReg);
    ensureParentDir(backup);
    // 已有备份会被覆盖：在日志中留下 backup.overwrite，便于回溯上一次快照可能丢失
    if (fileExistsW(backup)) emitLog(2, "WARN", "backup.overwrite", 0, "backup file exists; overwriting");
    emitLog(1, "INFO", "backup.begin", 0, "exporting HKLM Print key");
    // 导出整棵 Print 子树；/y 覆盖确认由 runReg 的 CREATE_NO_WINDOW 非交互进程处理
    ProcResult r = runReg({L"export", L"HKLM\\SYSTEM\\CurrentControlSet\\Control\\Print", backup, L"/y"});
    if (!r.launched) throw CardError(2, "E_INTERNAL", "reg export launch failed: " + winErr(r.err));
    if (r.timedOut) throw CardError(2, "E_TIMEOUT", "reg export timed out");
    if (r.exitCode != 0) throw CardError(2, "E_INTERNAL", "reg export failed: exit=" + std::to_string(r.exitCode));
    long long sz = fileSizeW(backup);
    if (sz <= 0) throw CardError(3, "E_VERIFY", "backup file missing or empty after reg export");
    emitLog(1, "INFO", "backup.ok", 0, "Print key exported", nullptr, sz);
}
// importBackup：存在备份时调用 reg import 恢复；备份缺失记 WARN 返回 false，不视为致命错误。
// 失败分支：reg.exe 启动/非零退出 E_INTERNAL(2)，超时 E_TIMEOUT(2)；成功返回 true。
bool importBackup(const Config& c) {
    std::wstring backup = utf8ToWide(c.backupReg);
    if (!fileExistsW(backup)) {
        emitLog(2, "WARN", "backup.import.missing", 0, "backup file missing; skip reg import");
        return false;
    }
    ProcResult r = runReg({L"import", backup});
    if (!r.launched) throw CardError(2, "E_INTERNAL", "reg import launch failed: " + winErr(r.err));
    if (r.timedOut) throw CardError(2, "E_TIMEOUT", "reg import timed out");
    if (r.exitCode != 0) throw CardError(2, "E_INTERNAL", "reg import failed: exit=" + std::to_string(r.exitCode));
    emitLog(1, "INFO", "backup.import.ok", 0, "Print key backup imported");
    return true;
}
```

条件：`reg.exe` 始终用 `%SystemRoot%\System32\reg.exe` 绝对路径并带 `CREATE_NO_WINDOW`，不经过 shell、不搜索 `PATH`；`reg export`/`import` 需管理员令牌；备份父目录不存在时创建；等待上限 15 秒。
检测/噪声：Sysmon 1 可观察 `reg.exe` 进程（命令行含 `export`/`import` 与 `Control\Print` 路径）；备份与导入会读写注册表与 `.reg` 文件，Sysmon 11 可能记录备份文件创建；日志 `backup.ok` 只含备份字节数，不写注册表内容。

### 8. 目标路径、注册表写入/删除、PE 位数检查与 DLL 复制删除

本段把配置映射为具体目标和文件操作：`regKeyForMode`/`targetDllForMode` 计算处理器或监视器的子键与 DLL 目标路径；`regKeyExists`、`writeDriverValue`、`deleteRegKey` 用 `RegOpenKeyExW`/`RegCreateKeyExW`/`RegDeleteTreeW` 检查、写入并回读 `Driver` 值（只接受新建键）；`checkDllPe` 读取 PE 头核对 `IMAGE_FILE_MACHINE_AMD64` 与 `IMAGE_FILE_DLL`，拒绝 32 位或非 DLL 文件；`copyDllToTarget` 用 `CopyFileW(..., TRUE)` 不覆盖复制并记字节数；`deleteDllWithRetry` 在停服务后删除部署 DLL，遇到共享冲突/拒绝访问先重试再按 `E_PERM`(4) 报告。

```cpp
// 打印处理器与监视器DLL.cpp 第 8/14 段：目标路径、注册表写入/删除、PE 位数检查与 DLL 复制删除
// regKeyForMode：返回不含根键的 HKLM 子键路径；处理器用 PP_NAME，监视器用 MON_NAME。
std::wstring regKeyForMode(const Config& c) {
    const wchar_t* base = c.processor ? kProcBase : kMonBase;
    std::wstring leaf = utf8ToWide(c.processor ? c.ppName : c.monName);
    return std::wstring(base) + L"\\" + leaf;
}
// targetDllForMode：处理器目标为 System32\spool\PRTPROCS\x64\，监视器目标为 System32\，文件名均为 <DLL_NAME>.dll。
std::wstring targetDllForMode(const Config& c) {
    std::wstring name = utf8ToWide(c.dllName) + L".dll";
    if (c.processor) return system32Dir() + L"\\spool\\PRTPROCS\\x64\\" + name;
    return system32Dir() + L"\\" + name;
}
// regKeyExists：检查 HKLM 下指定子键是否存在；访问被拒 E_PERM(4)，其他错误 E_INTERNAL(2)。
bool regKeyExists(const std::wstring& subKey) {
    HKEY h = nullptr;
    LONG r = RegOpenKeyExW(HKEY_LOCAL_MACHINE, subKey.c_str(), 0, KEY_READ, &h);
    if (r == ERROR_SUCCESS) { RegCloseKey(h); return true; }
    if (r == ERROR_FILE_NOT_FOUND) return false;
    if (r == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", "registry open denied: " + winErr(static_cast<DWORD>(r)));
    throw CardError(2, "E_INTERNAL", "registry open failed: " + winErr(static_cast<DWORD>(r)));
}
// writeDriverValue：在 subKey 下新建键并写 REG_SZ Driver=driverValue，随后回读核对；只接受新建键。
void writeDriverValue(const std::wstring& subKey, const std::wstring& driverValue) {
    HKEY h = nullptr;
    DWORD disp = 0;
    // KEY_SET_VALUE 写 Driver，KEY_QUERY_VALUE 回读；不请求删除/子键权限以缩小权限面
    LONG r = RegCreateKeyExW(HKEY_LOCAL_MACHINE, subKey.c_str(), 0, nullptr, 0,
                             KEY_SET_VALUE | KEY_QUERY_VALUE, nullptr, &h, &disp);
    if (r != ERROR_SUCCESS) {
        if (r == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_PERM", "registry create denied: " + winErr(static_cast<DWORD>(r)));
        throw CardError(2, "E_INTERNAL", "RegCreateKeyExW failed: " + winErr(static_cast<DWORD>(r)));
    }
    // 只接受新建键：若键在预检后被创建（或已存在），立即拒绝，避免覆盖既有打印组件
    if (disp != REG_CREATED_NEW_KEY) {
        RegCloseKey(h);
        throw CardError(3, "E_VERIFY", "target registry key already exists");
    }
    // Driver 数据为 <DLL_NAME>.dll 的 UTF-16 字符串，长度包含结尾 NUL
    DWORD cb = static_cast<DWORD>((driverValue.size() + 1) * sizeof(wchar_t));
    LONG s = RegSetValueExW(h, L"Driver", 0, REG_SZ,
                            reinterpret_cast<const BYTE*>(driverValue.c_str()), cb);
    if (s != ERROR_SUCCESS) {
        RegCloseKey(h);
        if (s == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_PERM", "RegSetValueExW denied: " + winErr(static_cast<DWORD>(s)));
        throw CardError(2, "E_INTERNAL", "RegSetValueExW failed: " + winErr(static_cast<DWORD>(s)));
    }
    // 回读校验类型与字符串，确保注册表状态与日志一致
    wchar_t buf[260]{};
    DWORD qcb = sizeof(buf);
    DWORD type = 0;
    LONG q = RegQueryValueExW(h, L"Driver", nullptr, &type, reinterpret_cast<LPBYTE>(buf), &qcb);
    RegCloseKey(h);
    if (q != ERROR_SUCCESS || type != REG_SZ || _wcsicmp(buf, driverValue.c_str()) != 0)
        throw CardError(3, "E_VERIFY", "Driver value read-back mismatch");
}
// deleteRegKey：删除整个自建子键（含可能的值）；不存在返回 false，访问被拒 E_PERM(4)。
bool deleteRegKey(const std::wstring& subKey) {
    LONG r = RegDeleteTreeW(HKEY_LOCAL_MACHINE, subKey.c_str());
    if (r == ERROR_SUCCESS) return true;
    if (r == ERROR_FILE_NOT_FOUND) return false;
    if (r == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", "registry delete denied: " + winErr(static_cast<DWORD>(r)));
    throw CardError(2, "E_INTERNAL", "RegDeleteTreeW failed: " + winErr(static_cast<DWORD>(r)));
}
// PeCheck：源 DLL 检查结果，供 apply 拒绝与 selftest 只读报告共用。
enum PeCheck { PE_OK = 0, PE_MISSING, PE_BAD, PE_NOT_X64, PE_NOT_DLL, PE_IO };
// checkDllPe：读取 PE 的 DOS 头、NT 签名与 IMAGE_FILE_HEADER，核对 x64 与 DLL 标志；detail 写原因。
PeCheck checkDllPe(const std::wstring& path, std::string& detail) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            detail = "file not found";
            return PE_MISSING;
        }
        detail = "open failed: " + winErr(e);
        return PE_IO;
    }
    // DOS 头校验：MZ 魔数与 e_lfanew 偏移决定 NT 头位置
    IMAGE_DOS_HEADER dos{};
    DWORD got = 0;
    if (!ReadFile(h, &dos, sizeof(dos), &got, nullptr) || got != sizeof(dos) || dos.e_magic != IMAGE_DOS_SIGNATURE) {
        CloseHandle(h);
        detail = "not a PE file (DOS header)";
        return PE_BAD;
    }
    LARGE_INTEGER off{};
    off.QuadPart = dos.e_lfanew;
    if (dos.e_lfanew <= 0 || !SetFilePointerEx(h, off, nullptr, FILE_BEGIN)) {
        CloseHandle(h);
        detail = "bad PE header offset";
        return PE_BAD;
    }
    // NT 签名与文件头：Machine 决定位数，Characteristics 的 IMAGE_FILE_DLL 位标识 DLL
    DWORD sig = 0;
    if (!ReadFile(h, &sig, sizeof(sig), &got, nullptr) || got != sizeof(sig) || sig != IMAGE_NT_SIGNATURE) {
        CloseHandle(h);
        detail = "not a PE file (NT signature)";
        return PE_BAD;
    }
    IMAGE_FILE_HEADER fh{};
    if (!ReadFile(h, &fh, sizeof(fh), &got, nullptr) || got != sizeof(fh)) {
        CloseHandle(h);
        detail = "truncated PE header";
        return PE_BAD;
    }
    CloseHandle(h);
    if (fh.Machine != IMAGE_FILE_MACHINE_AMD64) {
        char b[80];
        std::snprintf(b, sizeof(b), "machine=0x%04x, expected x64 (0x8664)", fh.Machine);
        detail = b;
        return PE_NOT_X64;
    }
    if ((fh.Characteristics & IMAGE_FILE_DLL) == 0) {
        detail = "PE is not a DLL";
        return PE_NOT_DLL;
    }
    detail = "x64 PE DLL";
    return PE_OK;
}
// copyDllToTarget：把 <DLL_PATH> 复制到模式对应系统目录；目标已存在拒绝，不覆盖任何既有文件。
void copyDllToTarget(const Config& c) {
    std::wstring src = utf8ToWide(c.dllPath);
    std::wstring dst = targetDllForMode(c);
    if (fileExistsW(dst)) throw CardError(3, "E_VERIFY", "target DLL already exists");
    ensureParentDir(dst);  // 处理器场景创建 spool\PRTPROCS\x64（需管理员写 System32）
    if (!CopyFileW(src.c_str(), dst.c_str(), TRUE)) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_EXISTS || e == ERROR_ALREADY_EXISTS)
            throw CardError(3, "E_VERIFY", "target DLL already exists");
        if (e == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_PERM", "copy to system directory denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "CopyFileW failed: " + winErr(e));
    }
    emitLog(1, "INFO", "dll.copied", 0, "self DLL copied to target directory", nullptr, fileSizeW(dst));
}
// deleteDllWithRetry：删部署 DLL；不存在返回 false；停服务后仍共享冲突/拒绝访问则重试再抛 E_PERM(4)。
bool deleteDllWithRetry(const std::wstring& target, int attempts) {
    if (!fileExistsW(target)) return false;
    for (int i = 0; i < attempts; ++i) {
        if (DeleteFileW(target.c_str())) return true;
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) return false;
        // Spooler 退出与模块卸载可能有短暂延迟：对占用错误等待 400 ms 后重试
        if ((e == ERROR_SHARING_VIOLATION || e == ERROR_ACCESS_DENIED) && i + 1 < attempts) {
            Sleep(400);
            continue;
        }
        if (e == ERROR_SHARING_VIOLATION || e == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_PERM", "DLL in use or delete denied; stop Spooler first: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "DeleteFileW failed: " + winErr(e));
    }
    return false;
}
```

条件：仅操作自建子键与 `<DLL_NAME>.dll`；目标键/文件已存在时拒绝；`checkDllPe` 要求 `IMAGE_FILE_MACHINE_AMD64` 且 `IMAGE_FILE_DLL`；复制不覆盖；删除需先停 `Spooler` 释放模块占用；注册表与文件权限被拒退出 4。
检测/噪声：目标系统目录新增 DLL 可由 Sysmon 11 观察（`TargetFilename` 为 `System32\spool\PRTPROCS\x64\<DLL_NAME>.dll` 或 `System32\<DLL_NAME>.dll`）；`RegCreateKeyExW`/`RegSetValueExW` 产生 Sysmon 12（建键）与 13（`Driver=<DLL_NAME>.dll`），删除产生 12/14；日志 `dll.copied`/`reg.write.ok`/`reg.verify.ok` 为程序自产记录。

### 9. Spooler 服务控制、管理员令牌检查与模块核对

本段实现停启 `Spooler` 与只读核对：`SvcHandles` 以 RAII 关闭 SCM/服务句柄，`openSpooler` 按需申请 `SC_MANAGER_CONNECT` 与 `SERVICE_STOP|SERVICE_START|SERVICE_QUERY_STATUS`；`querySpooler`/`waitSpoolerState` 轮询状态与 PID；`stopSpooler` 对应 `sc stop spooler`，`startSpooler` 对应 `sc start spooler`/`Start-Service Spooler`，启动失败或未到 `RUNNING` 时按 `E_VERIFY`(3) 提示检查 1053/7000/7031/7034/1000；`spoolerHasModule` 用 `CreateToolhelp32Snapshot(TH32CS_SNAPMODULE)` 枚举 `spoolsv.exe` 模块以确认目标 DLL 是否已加载；`isElevatedAdmin`/`requireAdmin` 检查提升后的管理员令牌。

```cpp
// 打印处理器与监视器DLL.cpp 第 9/14 段：Spooler 服务控制、管理员令牌检查与模块核对
// SvcHandles：RAII 持有 SCM 与 Spooler 服务句柄，析构时自动关闭；禁止复制避免重复关闭。
struct SvcHandles {
    SC_HANDLE scm = nullptr;
    SC_HANDLE svc = nullptr;
    SvcHandles() = default;
    SvcHandles(const SvcHandles&) = delete;
    SvcHandles& operator=(const SvcHandles&) = delete;
    ~SvcHandles() {
        if (svc) CloseServiceHandle(svc);
        if (scm) CloseServiceHandle(scm);
    }
};
// openSpooler：打开 SCM 与 Spooler 服务句柄；访问被拒 E_PERM(4)，其它失败 E_INTERNAL(2)。
void openSpooler(SvcHandles& h, DWORD access) {
    h.scm = OpenSCManagerW(nullptr, nullptr, SC_MANAGER_CONNECT);
    if (!h.scm) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "OpenSCManagerW denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "OpenSCManagerW failed: " + winErr(e));
    }
    // 只申请当前动作需要的最小服务权限，不请求 SERVICE_ALL_ACCESS
    h.svc = OpenServiceW(h.scm, kSpoolerService, access);
    if (!h.svc) {
        DWORD e = GetLastError();
        CloseServiceHandle(h.scm);
        h.scm = nullptr;  // 释放已打开的 SCM，避免异常路径泄漏句柄
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "OpenServiceW(Spooler) denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "OpenServiceW(Spooler) failed: " + winErr(e));
    }
}
// SvcState：一次服务状态查询结果；ok=false 时 state/pid 无意义，err 为 GetLastError。
struct SvcState {
    bool ok = false;
    DWORD state = 0;
    DWORD pid = 0;
    DWORD err = 0;
};
// querySpooler：读取 Spooler 当前状态与 spoolsv.exe PID；查询失败不抛出，由调用方按错误码分类。
SvcState querySpooler(SC_HANDLE svc) {
    SERVICE_STATUS_PROCESS ssp{};
    DWORD need = 0;
    if (!QueryServiceStatusEx(svc, SC_STATUS_PROCESS_INFO, reinterpret_cast<LPBYTE>(&ssp),
                              sizeof(ssp), &need)) {
        SvcState bad;
        bad.err = GetLastError();
        return bad;
    }
    SvcState st;
    st.ok = true;
    st.state = ssp.dwCurrentState;
    st.pid = ssp.dwProcessId;
    return st;
}
// waitSpoolerState：每 250 ms 轮询 Spooler 直到到达 want 状态或超时；成功写 pidOut，失败写 lastErr。
bool waitSpoolerState(SC_HANDLE svc, DWORD want, DWORD timeoutMs, DWORD& pidOut, DWORD& lastErr) {
    ULONGLONG deadline = GetTickCount64() + timeoutMs;
    while (true) {
        SvcState st = querySpooler(svc);
        if (st.ok) {
            pidOut = st.pid;
            if (st.state == want) return true;
        } else {
            lastErr = st.err;
        }
        // 到达截止时间仍未到目标状态返回 false，由调用方按停/启语义处理
        if (GetTickCount64() >= deadline) return false;
        Sleep(250);
    }
}
// stopSpooler：Spooler 运行时发送 SERVICE_CONTROL_STOP 并等待 SERVICE_STOPPED；返回是否发出停止请求。
// 失败分支：查询/控制被拒 E_PERM(4)，其它控制错误 E_INTERNAL(2)，等待超时 E_TIMEOUT(2)。
bool stopSpooler(SC_HANDLE svc) {
    SvcState st = querySpooler(svc);
    if (!st.ok) {
        if (st.err == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "query Spooler denied: " + winErr(st.err));
        throw CardError(2, "E_INTERNAL", "query Spooler failed: " + winErr(st.err));
    }
    if (st.state == SERVICE_STOPPED) {
        emitLog(1, "INFO", "service.stop", 0, "Spooler already stopped");
        return false;
    }
    // 若已在 STOP_PENDING 不再重复发送控制，直接等待其停止
    if (st.state != SERVICE_STOP_PENDING) {
        SERVICE_STATUS ss{};
        if (!ControlService(svc, SERVICE_CONTROL_STOP, &ss)) {
            DWORD e = GetLastError();
            if (e != ERROR_SERVICE_NOT_ACTIVE && e != ERROR_SERVICE_CANNOT_ACCEPT_CTRL) {
                if (e == ERROR_ACCESS_DENIED)
                    throw CardError(4, "E_PERM", "ControlService(STOP) denied: " + winErr(e));
                throw CardError(2, "E_INTERNAL", "ControlService(STOP) failed: " + winErr(e));
            }
        }
    }
    emitLog(1, "INFO", "service.stop", 0, "Spooler stop requested");
    DWORD pid = 0, e = 0;
    if (!waitSpoolerState(svc, SERVICE_STOPPED, kServiceTimeoutMs, pid, e))
        throw CardError(2, "E_TIMEOUT", "Spooler stop timed out");
    emitLog(1, "INFO", "service.stop.ok", 0, "Spooler stopped");
    return true;
}
// startSpooler：Spooler 未运行时调用 StartServiceW 并等待 SERVICE_RUNNING；失败/超时按 E_VERIFY(3) 退出。
// DLL 导出缺失、返回失败或崩溃会让服务起不来，这里把 SCM 错误与事件日志线索一并写入 fatal。
void startSpooler(SC_HANDLE svc) {
    SvcState st = querySpooler(svc);
    if (!st.ok) {
        if (st.err == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "query Spooler denied: " + winErr(st.err));
        throw CardError(2, "E_INTERNAL", "query Spooler failed: " + winErr(st.err));
    }
    if (st.state == SERVICE_RUNNING) {
        emitLog(1, "INFO", "service.start", 0, "Spooler already running");
        return;
    }
    if (!StartServiceW(svc, 0, nullptr)) {
        DWORD e = GetLastError();
        if (e != ERROR_SERVICE_ALREADY_RUNNING) {
            if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "StartServiceW denied: " + winErr(e));
            // 1053 等服务未响应错误与 7000/7031/7034 事件日志相关，提示排查 DLL 导出或崩溃
            throw CardError(3, "E_VERIFY", "StartServiceW failed: " + winErr(e) +
                            " (check System 7000/7031/7034)");
        }
    }
    emitLog(1, "INFO", "service.start", 0, "Spooler start requested");
    DWORD pid = 0, e = 0;
    if (!waitSpoolerState(svc, SERVICE_RUNNING, kServiceTimeoutMs, pid, e)) {
        SvcState cur = querySpooler(svc);
        throw CardError(3, "E_VERIFY", "Spooler did not reach RUNNING; state=" +
                        std::to_string(cur.state) + " (check 7031/7034/1000)");
    }
    emitLog(1, "INFO", "service.start.ok", 0, "Spooler running");
}
// spoolerHasModule：枚举 spoolsv.exe 模块判断目标 DLL 是否已加载；快照失败写 snapErr 返回 false。
bool spoolerHasModule(DWORD pid, const std::wstring& dllPath, DWORD& snapErr) {
    snapErr = 0;
    if (pid == 0) return false;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (snap == INVALID_HANDLE_VALUE) {
        snapErr = GetLastError();
        return false;
    }
    MODULEENTRY32W me{};
    me.dwSize = sizeof(me);
    BOOL ok = Module32FirstW(snap, &me);
    while (ok) {
        // 目标路径与模块完整路径忽略大小写比较；命中即视为 spoolsv.exe 已加载该 DLL
        if (_wcsicmp(me.szExePath, dllPath.c_str()) == 0) {
            CloseHandle(snap);
            return true;
        }
        ok = Module32NextW(snap, &me);
    }
    CloseHandle(snap);
    return false;
}
// isElevatedAdmin：读取当前进程 TokenElevation，判断是否处于提升后的管理员上下文。
bool isElevatedAdmin() {
    HANDLE tok = nullptr;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &tok)) return false;
    TOKEN_ELEVATION te{};
    DWORD len = 0;
    BOOL ok = GetTokenInformation(tok, TokenElevation, &te, sizeof(te), &len);
    CloseHandle(tok);
    return ok && te.TokenIsElevated != 0;
}
// requireAdmin：非提升令牌直接抛出 E_PERM(4)，避免后续写注册表/系统目录被逐项拒绝。
void requireAdmin() {
    if (!isElevatedAdmin()) throw CardError(4, "E_PERM", "elevated administrator token required");
}
```

条件：仅操作 `Spooler` 服务并申请所需最小权限；停/启每步轮询上限 15 秒；需提升后的管理员令牌；模块枚举对 `spoolsv.exe` PID 只读。
检测/噪声：服务停启由 SCM 产生 System 日志（如 7036 服务状态变化，视审计/日志配置可见），Sysmon 1 可观察 `services.exe` 拉起 `spoolsv.exe`；DLL 失败时 System 7031/7034、Application 1000 与启动错误 1053；成功加载由 Sysmon 7 反映；程序日志 `service.stop`/`service.stop.ok`/`service.start`/`service.start.ok`/`module.*` 只记录阶段与 PID 状态线索，不写系统事件原文。

### 10. 只读自检（`--selftest`）

本段实现默认模式 `--selftest`：只读检查管理员令牌（非提权仅记 WARN，不退出 4）、`<DLL_PATH>` 存在性与 PE x64/DLL 标志、目标 DLL 是否已存在、目标注册表键是否已存在、`<BACKUP_REG>` 是否存在，以及 `Spooler` 当前状态。它不写注册表、不复制或删除文件、不调用 `reg.exe`、不停启服务；`stdout` 输出一行便于脚本核对的摘要，`stderr` 记 `selftest.begin`/`admin.check`/`dll.check`/`selftest.ok` 日志，退出码 0。

```cpp
// 打印处理器与监视器DLL.cpp 第 10/14 段：只读自检
// selftestPrint：只读核对令牌、源 DLL、目标冲突、备份文件与 Spooler 状态；输出摘要并返回 0。
// 不写注册表、不复制/删除文件、不调用 reg.exe、不停启服务；权限不足仅记 admin.check WARN。
int selftestPrint(const Config& c) {
    emitLog(1, "INFO", "selftest.begin", 0, "read-only self-check started");
    // 管理员检查只记录状态，不因非提权退出，便于普通用户先核对路径与冲突
    bool admin = isElevatedAdmin();
    emitLog(admin ? 1 : 2, admin ? "INFO" : "WARN", "admin.check", 0,
            admin ? "elevated token present" : "not elevated; apply/restore will fail with E_PERM");
    // 源 DLL 检查：不存在/非 x64/非 DLL 都只记 WARN 并在摘要中以 0 标记，apply 才会拒绝
    std::wstring src = utf8ToWide(c.dllPath);
    bool srcExists = fileExistsW(src);
    std::string peDetail;
    PeCheck pe = checkDllPe(src, peDetail);
    emitLog((pe == PE_OK) ? 1 : 2, (pe == PE_OK) ? "INFO" : "WARN", "dll.check", 0,
            "source DLL: " + peDetail);
    // 目标冲突检查：仅查询文件属性与注册表键是否存在，不创建任何对象
    std::wstring target = targetDllForMode(c);
    std::wstring key = regKeyForMode(c);
    bool targetConflict = fileExistsW(target);
    bool keyConflict = regKeyExists(key);
    bool backupExists = fileExistsW(utf8ToWide(c.backupReg));
    // 查询 Spooler 当前状态；只申请 SERVICE_QUERY_STATUS，句柄在块内立即关闭
    std::string serviceState = "unknown";
    SC_HANDLE scm = OpenSCManagerW(nullptr, nullptr, SC_MANAGER_CONNECT);
    if (scm) {
        SC_HANDLE svc = OpenServiceW(scm, kSpoolerService, SERVICE_QUERY_STATUS);
        if (svc) {
            SvcState st = querySpooler(svc);
            if (st.ok) serviceState = std::to_string(st.state);  // SERVICE_RUNNING=4 等数值
            CloseServiceHandle(svc);
        }
        CloseServiceHandle(scm);
    }
    emitLog(1, "INFO", "selftest.ok", 0, "selftest completed; no writes");
    // stdout 摘要：只含模式、布尔状态、服务状态数值与 writes=0，不打印 DLL 内容
    std::printf("selftest ok: mode=%s admin=%d dll_src=%d pe_x64=%d target_conflict=%d "
                "key_conflict=%d backup_file=%d service_state=%s writes=0\n",
                c.processor ? "processor" : "monitor", admin ? 1 : 0, srcExists ? 1 : 0,
                (pe == PE_OK) ? 1 : 0, targetConflict ? 1 : 0, keyConflict ? 1 : 0,
                backupExists ? 1 : 0, serviceState.c_str());
    std::fflush(stdout);
    return 0;
}
```

条件：只读检查，不写注册表、不复制/删除文件、不调用 `reg.exe`、不停启服务；非管理员只记 WARN；`--mode` 决定检查处理器还是监视器目标；源 DLL 缺失或非 x64 不导致 selftest 失败（退出 0）。
检测/噪声：可能产生对配置、源 DLL 与备份文件的读访问和服务状态查询；不产生 Sysmon 7/11/13 或服务停启；`Get-Process`/模块查询与 `selftest ok` stdout 摘要可用于人工核对，日志为程序自产，不代表系统已完成任何修改。

### 11. 应用流程（`--apply`）

本段实现 `--apply` 完整调用链：`requireAdmin` 后做只读预检（源 DLL 为 x64 DLL、目标文件与目标子键都不存在），再按顺序执行“导出 `Print` 根键备份 → 复制 DLL 到系统目录 → 建子键并回读 `Driver` → 停启 `Spooler`（除非 `--no-restart`）→ 查询服务状态与 `spoolsv.exe` 模块”。任何前置冲突都在写入前以 `E_VERIFY`(3) 退出；中途失败不自动回滚，必须按收尾步骤执行 `--restore`；服务未到 `RUNNING` 时由 `startSpooler` 抛 `E_VERIFY`，对应 DLL 导出缺失/返回失败/崩溃的失败分支。

```cpp
// 打印处理器与监视器DLL.cpp 第 11/14 段：应用流程
// applyPrint：管理员执行备份 → 复制 → 写注册表 → 停启 Spooler → 模块核对；成功返回 0。
// 失败分支：先决条件冲突 E_VERIFY(3)，权限 E_PERM(4)，备份/reg.exe 失败 E_INTERNAL/E_TIMEOUT，
//           Spooler 启动失败 E_VERIFY(3)；中途失败不回滚，由调用方执行 --restore。
int applyPrint(const Config& c) {
    emitLog(1, "INFO", "apply.begin", 0, "apply started");
    requireAdmin();
    std::wstring src = utf8ToWide(c.dllPath);
    std::wstring target = targetDllForMode(c);
    std::wstring key = regKeyForMode(c);
    // 只读预检：PE 位数/类型、目标 DLL、目标键；全部通过后才开始写备份与系统目录
    std::string peDetail;
    PeCheck pe = checkDllPe(src, peDetail);
    if (pe != PE_OK) throw CardError(3, "E_VERIFY", "source DLL check failed: " + peDetail);
    if (fileExistsW(target))
        throw CardError(3, "E_VERIFY", "target DLL already exists: " + c.dllName + ".dll");
    if (regKeyExists(key)) throw CardError(3, "E_VERIFY", "target registry key already exists");
    // 第一步：备份整棵 Print 根键；备份失败立即退出，避免没有回滚依据继续写入
    exportPrintKey(c);
    // 第二步：复制自备 DLL 到 PRTPROCS\x64 或 System32；目标存在时不覆盖
    copyDllToTarget(c);
    // 第三步：新建自建子键写 Driver=<DLL_NAME>.dll 并回读；只接受新建键
    std::wstring driverVal = utf8ToWide(c.dllName) + L".dll";
    writeDriverValue(key, driverVal);
    emitLog(1, "INFO", "reg.write.ok", 0, "Driver value written");
    emitLog(1, "INFO", "reg.verify.ok", 0, "Driver value verified");
    // 第四步：停启 Spooler 触发 spoolsv.exe 加载；--no-restart 跳过并提示下次启动才加载
    if (!c.noRestart) {
        SvcHandles h;
        openSpooler(h, SERVICE_STOP | SERVICE_START | SERVICE_QUERY_STATUS);
        stopSpooler(h.svc);   // 对应 sc stop spooler / Stop-Service Spooler
        startSpooler(h.svc);  // 对应 sc start spooler / Restart-Service Spooler 的后半段
        // 第五步：服务运行后枚举 spoolsv.exe 模块，记录 DLL 是否已加载
        SvcState st = querySpooler(h.svc);
        if (st.ok && st.state == SERVICE_RUNNING) {
            DWORD snapErr = 0;
            bool has = spoolerHasModule(st.pid, target, snapErr);
            if (has) {
                emitLog(1, "INFO", "module.found", 0, "spoolsv.exe loaded deployed DLL");
            } else if (snapErr) {
                emitLog(2, "WARN", "module.query_failed", 0, "module snapshot failed: " + winErr(snapErr));
            } else {
                // 处理器 DLL 可能按需加载；未命中只告警，不把服务正常运行误判为失败
                emitLog(2, "WARN", "module.absent", 0,
                        "Spooler running but DLL not listed in spoolsv.exe modules");
            }
        }
    } else {
        emitLog(2, "WARN", "restart.skipped", 0, "--no-restart set; DLL will load on next Spooler start");
    }
    emitLog(1, "INFO", "apply.ok", 0, "apply completed; run --restore before cleanup");
    return 0;
}
```

条件：管理员令牌；先决条件冲突在写入前拒绝；执行顺序固定为备份 → 复制 → 写键 → 停启服务 → 核对；`--no-restart` 仅跳过停启与模块核对，仍写文件与注册表；DLL 必须在隔离测试机中自备/自建且为 x64。
检测/噪声：完整链路产生 Sysmon 1（`reg.exe export` 与工具自身进程）、11（DLL 落盘与备份文件）、12/13（打印处理器/监视器子键与 `Driver` 值）、7（`spoolsv.exe` 加载目标 DLL，含 `Signed=false` 与哈希）；`DllMain`/导出若返回失败可产生 System 7031/7034 与 Application 1000；`apply.ok` 或 `fatal` 为本程序自产日志。

### 12. 恢复流程（`--restore`）

本段实现回滚：`requireAdmin` 后打开 SCM 并**先停止 `Spooler`** 使 `spoolsv.exe` 退出、释放已加载 DLL，再删除自建 `<PP_NAME>`/`<MON_NAME>` 子键、删除部署 DLL（占用时重试后报 `E_PERM`），随后重新启动 `Spooler`、`reg import <BACKUP_REG>`（缺失备份记 WARN 仍继续清理）并复验目标子键与 DLL 都不存在。先启服务再导入备份与需求行“重启 spooler 并 `reg import`”一致，且导入失败时打印服务已经恢复；复验由独立辅助函数完成，避免把残留状态误报为恢复成功。

```cpp
// 打印处理器与监视器DLL.cpp 第 12/14 段：恢复流程
// verifyRestoreTargets：复验自建子键与部署 DLL 都不存在；仍存在抛 E_VERIFY(3)，避免恢复误报成功。
void verifyRestoreTargets(const std::wstring& key, const std::wstring& target) {
    // 自建键应由 deleteRegKey 删除且备份中不含它；若仍存在说明删除失败或备份污染
    bool keyLeft = regKeyExists(key);
    // 部署 DLL 应由 deleteDllWithRetry 删除；仍存在说明文件占用或路径不一致
    bool dllLeft = fileExistsW(target);
    // 两类残留分开报告，便于定位是注册表复验失败还是文件删除未完成
    if (keyLeft && dllLeft)
        throw CardError(3, "E_VERIFY", "restore verify failed: key and DLL still exist");
    if (keyLeft) throw CardError(3, "E_VERIFY", "restore verify failed: registry key still exists");
    if (dllLeft) throw CardError(3, "E_VERIFY", "restore verify failed: DLL still exists");
}
// restorePrint：停 Spooler → 删自建键 → 删部署 DLL → 启 Spooler → 导入备份 → 复验；成功返回 0。
// 失败分支：非管理员 E_PERM(4)，停启失败按 E_TIMEOUT/E_VERIFY/E_INTERNAL，删除被占用 E_PERM(4)，
//           复验发现键或 DLL 仍存在 E_VERIFY(3)；备份缺失只 WARN 不阻断清理。
int restorePrint(const Config& c) {
    emitLog(1, "INFO", "restore.begin", 0, "restore started");
    requireAdmin();
    std::wstring key = regKeyForMode(c);
    std::wstring target = targetDllForMode(c);
    SvcHandles h;
    openSpooler(h, SERVICE_STOP | SERVICE_START | SERVICE_QUERY_STATUS);
    // 必须先停 Spooler：spoolsv.exe 持有 DLL 映射时无法删除系统目录中的文件
    stopSpooler(h.svc);
    // 删除自建子键；键不存在记 WARN 跳过，不误删系统既有处理器/监视器
    bool keyDeleted = deleteRegKey(key);
    if (keyDeleted) emitLog(1, "INFO", "restore.key.delete", 0, "custom registry key deleted");
    else emitLog(2, "WARN", "restore.key.skipped", 0, "custom registry key absent");
    // 删除部署 DLL；停服务后仍有短暂占用时重试 6 次（约 2 秒），仍失败按 E_PERM(4)
    bool dllDeleted = deleteDllWithRetry(target, 6);
    if (dllDeleted) emitLog(1, "INFO", "dll.delete", 0, "deployed DLL deleted");
    else emitLog(2, "WARN", "dll.delete.skipped", 0, "deployed DLL absent");
    // 先重新启动 Spooler 恢复打印服务；即使后续 reg import 失败，服务也处于运行状态
    startSpooler(h.svc);
    // reg import 是合并语义：自建键已在上方删除，导入备份只恢复原有 Print 根键内容
    importBackup(c);
    // 复验：自建键与部署 DLL 均不存在；若仍存在说明删除/复验失败，不返回成功
    verifyRestoreTargets(key, target);
    emitLog(1, "INFO", "restore.verify.ok", 0, "restore verified: key and DLL absent; Spooler running");
    return 0;
}
```

条件：管理员令牌；顺序为停 `Spooler` → 删键与 DLL → 启 `Spooler` → `reg import <BACKUP_REG>` → 复验；备份缺失只 WARN；不删除系统既有打印组件；`Spooler` 原本已停时仍会在恢复末尾启动。
检测/噪声：Sysmon 1（`reg.exe import` 与工具进程）、12/14（自建键删除与值删除）、服务停启的 System 日志与 Sysmon 1（`services.exe` 拉起 `spoolsv.exe`）；删除文件本身不产生 Sysmon 11 创建事件；`restore.verify.ok` 为自产日志，复验时可用 `reg query` 与 `Test-Path` 交叉核对。

### 13. 用法输出、x64 入口检查与模式分发

本段实现 `printUsage` 与 `run`：`run` 先以 `#ifndef _WIN64` 拒绝 32 位构建（`spoolsv.exe` 与打印 DLL 为 x64，32 位工具会写错环境视图），再解析参数；`--help` 立即打印用法并返回 0，不读配置、不访问系统；否则合并配置并按 `--apply`/`--restore`/默认 `--selftest` 分发。所有受控错误以 `CardError` 抛出，由下一段 `main` 统一输出 `fatal` 与退出码。

```cpp
// 打印处理器与监视器DLL.cpp 第 13/14 段：用法输出、x64 入口检查与模式分发
// printUsage：打印命令行用法与隔离边界；只写 stdout，不读配置、不查注册表、不操作服务。
void printUsage() {
    std::printf(
        "cskfprnt-tool.exe (R-C2X-240 lab only)\n"
        "Usage:\n"
        "  cskfprnt-tool.exe --selftest [options]\n"
        "  cskfprnt-tool.exe --apply --mode monitor|processor [--no-restart] [options]\n"
        "  cskfprnt-tool.exe --restore --mode monitor|processor [options]\n"
        "Options:\n"
        "  --config <CONFIG_FILE>      optional JSON config (default ./cskf.json)\n"
        "  --log-level <LEVEL>         DEBUG|INFO|WARN|ERROR\n"
        "  --dll-path <DLL_PATH>       source x64 DLL path\n"
        "  --dll-name <DLL_NAME>       deployed stem; file and Driver value are <DLL_NAME>.dll\n"
        "  --pp-name <PP_NAME>         Print Processors subkey\n"
        "  --mon-name <MON_NAME>       Monitors subkey\n"
        "  --backup-reg <BACKUP_REG>   reg export/import file\n"
        "  --mode <monitor|processor>  target path (default monitor)\n"
        "  --no-restart                apply only: skip Spooler stop/start\n"
        "  --help                      show this help\n"
        "Isolated VM + elevated admin only; no real host or credential.\n");
    std::fflush(stdout);
}
// run：x64 检查 → 解析参数 → 帮助短路 → 四层合并配置 → 分发 apply/restore/selftest。
// 失败以 CardError 抛出，由 main 写 fatal 并返回对应退出码 1–4。
int run(int argc, char** argv) {
#ifndef _WIN64
    // 32 位进程会访问 WOW6432Node/32 位打印环境，与 x64 spoolsv.exe 不一致，直接拒绝
    throw CardError(3, "E_VERIFY", "x64 build required (Spooler and print DLLs are x64)");
#endif
    Options o = parseArgs(argc, argv);
    if (o.help) {
        printUsage();  // --help 不加载配置，避免因配置缺失/权限影响帮助输出
        return 0;
    }
    Config c = loadConfig(o);
    if (c.apply) return applyPrint(c);
    if (c.restore) return restorePrint(c);
    return selftestPrint(c);  // 无显式动作时按只读自检处理
}
```

条件：仅 x64 构建；先解析参数再合并配置；`--help` 不读配置；默认只读自检；`--apply`/`--restore`/`--selftest` 互斥在参数层已校验；任何失败以 `CardError` 交 `main` 统一退出。
检测/噪声：无独立行为，只做参数与配置分发及 `stdout` 用法输出；`fatal` 日志按 `CardError` 的 code/shortCode 或 C++ 异常分类输出 rc=0–4，不写配置原文、凭据或绝对地址。

### 14. 最小自检 DLL 导出与 `main` 异常兜底

本段闭合匿名命名空间，定义同一源文件在 `/LD` 构建时导出的三个函数：`DllMain` 只返回 `TRUE` 不产生额外动作；`InitializePrintMonitor2` 置 `*phMonitor=NULL` 返回 `NULL` 并设 `ERROR_NOT_SUPPORTED`，`EnumPrintProcessors` 返回 `FALSE`，`OpenPrintProcessor` 返回 `NULL`，用于验证 `spoolsv.exe` 已完成 `LoadLibrary`（Sysmon 7）后进入失败分支；`main` 调用 `run` 并分层捕获 `CardError`/`std::exception`/未知异常，统一写 `fatal` 与 D02 退出码。EXE 构建中这些导出符号仍编译但不被调用，DLL 构建中 `main` 不被 CRT 调用，两个产物来自同一文件。

```cpp
// 打印处理器与监视器DLL.cpp 第 14/14 段：最小自检 DLL 导出与 main 异常兜底
}  // namespace
// DllMain：最小加载入口；不执行文件、注册表或网络动作，返回 TRUE 允许 LoadLibrary 完成。
extern "C" BOOL WINAPI DllMain(HINSTANCE hinst, DWORD reason, LPVOID reserved) {
    (void)hinst;
    (void)reason;
    (void)reserved;  // 不处理进程/线程通知，避免在加载锁内做复杂操作
    return TRUE;
}
// InitializePrintMonitor2：监视器 DLL 导出；输入 pMonitorInit 与输出 phMonitor，返回 NULL 表示拒绝挂接。
// 置 *phMonitor=NULL 并返回 NULL：LoadLibrary 已发生（Sysmon 7 可观察），随后 spoolsv.exe 按失败分支处理。
// 正常监视器需包含 <winspool.h> 并返回填充好的 MONITOR2 回调表，不在本卡最小范围。
extern "C" __declspec(dllexport) PMONITOR2 WINAPI InitializePrintMonitor2(
    PMONITORINIT pMonitorInit, PHANDLE phMonitor) {
    (void)pMonitorInit;  // 不解析初始化结构，也不保存会话状态
    if (phMonitor) *phMonitor = nullptr;  // 失败时输出句柄置空，避免调用方保留无效指针
    SetLastError(ERROR_NOT_SUPPORTED);    // 明确失败原因，便于与“导出缺失”区分
    return nullptr;                       // 返回 NULL 触发监视器加载失败分支
}
// EnumPrintProcessors：处理器 DLL 导出桩；返回 FALSE 并清零需求/返回计数，不输出处理器条目。
extern "C" __declspec(dllexport) BOOL WINAPI EnumPrintProcessors(
    LPWSTR pName, LPWSTR pEnvironment, DWORD Level, LPBYTE pPrintProcessorInfo,
    DWORD cbBuf, LPDWORD pcbNeeded, LPDWORD pcReturned) {
    (void)pName;
    (void)pEnvironment;
    (void)Level;
    (void)pPrintProcessorInfo;
    (void)cbBuf;
    if (pcbNeeded) *pcbNeeded = 0;    // 无额外缓冲需求
    if (pcReturned) *pcReturned = 0;  // 返回条目数为 0
    SetLastError(ERROR_CALL_NOT_IMPLEMENTED);
    return FALSE;
}
// OpenPrintProcessor：处理器 DLL 导出桩；返回 NULL 拒绝打开，用于观察加载后的失败分支。
extern "C" __declspec(dllexport) HANDLE WINAPI OpenPrintProcessor(
    LPWSTR pPrinterName, LPPRINTPROCESSOROPENDATA pPrintProcessorOpenData) {
    (void)pPrinterName;
    (void)pPrintProcessorOpenData;  // 最小桩不读取打印处理器打开数据
    SetLastError(ERROR_NOT_SUPPORTED);
    return nullptr;
}
// main：程序入口；调用 run 并分层捕获 CardError/std::exception/未知异常，输出 fatal 日志并返回 0–4。
int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const CardError& e) {
        // 受控错误透传自带退出码与「短码: 详情」，不打印配置原文或 DLL 内容
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不泄漏异常内容，同样按 E_INTERNAL(2) 兜底
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```

条件：同一源文件以默认方式构建为 `cskfprnt-tool.exe`，以 `/LD` 构建为 `cskfprnt.dll`；DLL 仅导出三个最小符号并返回失败，不实现完整 `MONITOR2`/处理器回调；仅在隔离靶场作为 `<DLL_PATH>` 使用，`DllMain` 无文件、注册表或网络动作。
检测/噪声：`spoolsv.exe` 启动时 `LoadLibrary` 目标 DLL 产生 Sysmon 7（`Image` 为 `spoolsv.exe`，`ImageLoaded` 为目标路径，`Signed=false` 与哈希可核对）；导出返回失败可导致 System 7031/7034、Application 1000 或启动错误 1053；`fatal` 日志按退出码分类输出，不写凭据或绝对地址。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法与隔离边界，不读配置、不查注册表、不操作服务 | 0 | `E_OK` |
| `--selftest`（或默认无动作模式） | 只读核对令牌、源 DLL 存在与 PE x64/DLL 标志、目标 DLL/键冲突、备份文件与 `Spooler` 状态，`stdout` 输出 `selftest ok: ... writes=0`；不写注册表、不复制文件、不停启服务 | 0 | `E_OK`（`admin.check`/`dll.check`/`selftest.ok`）；非提权仅 WARN |
| `--apply` 正常流程（自备完整合法 DLL） | 导出 `Print` 根键到 `<BACKUP_REG>` 并核对非空 → 复制 `<DLL_PATH>` 为 `<DLL_NAME>.dll` 到 `PRTPROCS\x64` 或 `System32` → 新建子键写 `Driver=<DLL_NAME>.dll` 并回读 → 停启 `Spooler` → 查询 `SERVICE_RUNNING` 与 `spoolsv.exe` 模块，命中记 `module.found` | 0 | `E_OK`（`backup.ok`、`dll.copied`、`reg.write.ok`、`reg.verify.ok`、`service.stop.ok`、`service.start.ok`、`module.found`、`apply.ok`） |
| `--apply` 使用本卡最小 DLL 且 Spooler 启动失败 | 文件与注册表已写入；`StartServiceW` 或等待 `RUNNING` 失败时按 `E_VERIFY` 退出并提示查 System 7000/7031/7034 与 Application 1000；`sc start spooler`/`Start-Service` 可能报 1053；须执行 `--restore` | 3 | `E_VERIFY`（`fatal`）；系统侧 System 7031/7034、Application 1000、错误 1053 |
| `--apply` 使用最小 DLL 但 Spooler 仍达到 `RUNNING`（导出返回失败仅导致该项被拒） | 服务运行且注册表/文件已落地；模块枚举若未命中记 `module.absent` WARN；`apply.ok` 提示先恢复再清理；Sysmon 7 已在 `LoadLibrary` 阶段可见 | 0 或 3 | `E_OK` + `module.absent`；若服务未运行则为 `E_VERIFY`(3) |
| `--apply --no-restart` | 仅执行备份、复制与写键，跳过停启服务与模块核对，记 `restart.skipped` WARN；DLL 在下一次 Spooler 启动时才会被加载 | 0 | `E_OK`（`restart.skipped`、`apply.ok`） |
| 非管理员令牌执行 `--apply`/`--restore`，或注册表/文件/SCM 访问被拒 | `requireAdmin` 或 Win32 API 返回 `ERROR_ACCESS_DENIED` 时退出，不继续后续步骤；已写入部分需回滚 | 4 | `E_PERM`（`fatal`） |
| 源 DLL 不存在、非 PE、32 位或不是 DLL | `checkDllPe` 在写入前返回 `PE_MISSING`/`PE_BAD`/`PE_NOT_X64`/`PE_NOT_DLL`，按校验失败退出，不写备份、不复制、不写键 | 3 | `E_VERIFY`（`fatal`） |
| 目标 DLL 已存在或目标注册表子键已存在 | 预检或 `RegCreateKeyExW` 发现已存在时拒绝，不覆盖系统既有处理器/监视器或上次遗留项 | 3 | `E_VERIFY`（`fatal`） |
| `reg export` 缺失/失败/超时，或导出后备份文件缺失/为空 | `reg export` 非零退出或启动失败按 `E_INTERNAL`(2)，15 秒超时按 `E_TIMEOUT`(2)，备份为空按 `E_VERIFY`(3)；不继续复制与写键 | 2 或 3 | `E_INTERNAL` / `E_TIMEOUT` / `E_VERIFY`（`fatal`） |
| `--restore` 正常流程 | 停 `Spooler` → 删自建子键 → 删部署 DLL（占用时重试）→ 启 `Spooler` → 导入 `<BACKUP_REG>` → 复验键与 DLL 均不存在 | 0 | `E_OK`（`restore.key.delete`、`dll.delete`、`service.start.ok`、`backup.import.ok`、`restore.verify.ok`） |
| `--restore` 备份缺失 | 记 `backup.import.missing` WARN，仍删除自建键与 DLL 并启动 `Spooler`；复验通过返回 0 | 0 | `E_OK`（`backup.import.missing`） |
| `--restore` 停服务后 DLL 仍被占用或删除被拒 | 重试 6 次（约 2 秒）后按权限/占用错误退出，不谎报恢复完成；此时键已删除、服务可能尚未启动，需再次 `--restore` 或从快照回滚 | 4 | `E_PERM`（`fatal`）；系统侧可能仍有 `spoolsv.exe` 占用 |
| `--restore` 后自建键或部署 DLL 仍存在 | 复验失败，按校验错误退出，提示再次清理或从快照回滚 | 3 | `E_VERIFY`（`fatal`） |
| 非 x64 构建、JSON 语法错误/BOM/非 UTF-8/重复键/顶层非对象/超 1 MiB/尾随内容 | 入口或配置层拒绝，不进入注册表与文件操作 | 3 | `E_VERIFY`（非 x64）/ `E_JSON`（配置） |
| 未知参数、缺值、模式冲突、`--no-restart` 未配 `--apply`、`--mode` 非法、`log_level` 非枚举、名称/路径/扩展名违规或保留名、显式配置不存在 | 参数与配置校验失败，不写系统 | 1 | `E_ARG`（`fatal`） |
| JSON 已知字段非字符串 | 合并在类型检查处拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 配置文件读取被拒或备份目录/文件写入被拒 | 读取/创建/写入被系统拒绝，按权限错误退出 | 4 | `E_PERM`（`fatal`） |

## 对应检测观测

以下观测点按库内 [Windows启动链全景检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md)、[Windows冷门启动点.md](../../../../检测响应/持久化与启动链/命令卡/Windows冷门启动点.md)、[Sysmon Port Monitors 注册表规则](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_local_port_monitor.xml)、[白加黑宿主清单与触发点](../../../../Windows/Windows端点攻防/代码卡/白加黑/宿主清单与触发点.md) 第 294 行与 [Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本的 Sysmon manifest 与事件日志为准，具体规则名与阈值**写卡时回填**。

- **Sysmon 7（ImageLoad，核心观测）**：`Image` 为 `C:\Windows\System32\spoolsv.exe`，`ImageLoaded` 为本卡目标路径 `C:\Windows\System32\<DLL_NAME>.dll`（监视器）或 `C:\Windows\System32\spool\PRTPROCS\x64\<DLL_NAME>.dll`（处理器），`Hashes` 与自备样本一致，`Signed` 为 `false`（自签测试证书或未签对照时按实际设置显示；自签受信证书会在 `Signature` 中显示测试 CA 名称，须与微软签名区分）。系统既有打印组件 DLL 通常带微软签名且位于基线清单中，`spoolsv.exe` 加载“系统目录新增、非基线、未签名”的 DLL 是强线索。注意 Sysmon ImageLoad 有 include/exclude 过滤（系统目录或微软签名常被排除），须核对配置是否记录目标路径，否则“无 Sysmon 7”不能证明未加载。
- **Sysmon 11（FileCreate）**：复制阶段在 `System32\spool\PRTPROCS\x64\` 或 `System32\` 产生 `TargetFilename` 为目标 DLL 的文件创建事件；`reg export`/`reg import` 也可能在 `<BACKUP_REG>` 路径产生 `.reg` 文件事件；需与 Sysmon 1 的 `reg.exe` 进程及后续 Sysmon 7 按时间线关联。若文件由安装程序或打印驱动包正常安装，会出现同类路径事件，应按签名、文件名、父进程（安装程序 vs 本工具）与基线区分。
- **Sysmon 12/13/14（RegistryEvent）**：Sysmon 12 记录 `HKLM\SYSTEM\CurrentControlSet\Control\Print\Environments\Windows x64\Print Processors\<PP_NAME>` 或 `HKLM\SYSTEM\CurrentControlSet\Control\Print\Monitors\<MON_NAME>` 子键创建/删除；Sysmon 13 记录 `...\<PP_NAME>\Driver` 或 `...\<MON_NAME>\Driver` 的 `Details` 为 `<DLL_NAME>.dll`；Sysmon 14 记录值删除/重命名（视配置与版本）。库内 olafhartong 模块化配置的 [include_local_port_monitor.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_local_port_monitor.xml) 以 `TargetObject begin with HKLM\SYSTEM\CurrentControlSet\Control\Print\Monitors` 包含监视器路径并标注 `technique_id=T1547.010`；打印处理器路径 `...\Print\Environments\Windows x64\Print Processors` 需在 Sysmon 配置中单独包含或扩展同规则，否则只看到 `reg.exe` 与文件事件而漏掉键写入。Security 4657/4663 需事先给 `Control\Print` 配置 SACL 审计。
- **System 与 Application 事件日志**：DLL 导出缺失、导出返回失败或 `DllMain`/回调崩溃时，`spoolsv.exe` 可能无法启动或启动后立即退出，System 日志常见 7000/7009（服务启动失败/超时）、7031（服务意外终止，首次）、7034（再次意外终止）；Application 日志 1000（`spoolsv.exe` 崩溃模块与异常代码，Windows Error Reporting）可指向目标 DLL；`sc start spooler`/`Start-Service` 常见错误 1053（服务未及时响应）。若服务仅拒绝某个监视器/处理器而继续运行，日志可能只有 `Microsoft-Windows-PrintService/Admin` 或 Operational 中的加载/初始化错误，需按日志级别与版本核对，不能仅凭单一事件号断定。`Microsoft-Windows-PrintService/Operational` 默认可能未启用，测试前按需开启并留存副本。
- **进程与模块关联**：Sysmon 1 可见工具自身进程、`reg.exe export/import`（`CommandLine` 含 `Control\Print` 与 `<BACKUP_REG>`）以及 SCM 拉起 `spoolsv.exe`（`ParentImage` 为 `services.exe`，重启时 PID 变化）；Security 4688（启用命令行审计时）可补充。`spoolsv.exe` 加载 DLL 是进程内 `LoadLibrary`，不会出现子进程；可用 `Get-Process spoolsv` 的 PID 与 Sysmon 7 的 `ProcessGuid`/`ProcessId` 对齐，工具日志 `module.found`/`module.absent` 只作辅助，取证以 Sysmon 7 与事件日志为准。
- **误报与基线**：打印驱动/语言监视器/端口监视器安装程序（厂商驱动包、`AddMonitor`/INF 安装）会合法新增 `Print\Monitors` 子键与系统目录 DLL，通常带有效厂商签名、与安装事件同时出现并配套驱动文件；应维护 `Print Processors`/`Monitors` 子键与 `spoolsv.exe` 模块基线，重点核对未签名/自签新 DLL、异常子键名、与 `reg export`/文件复制同一时间窗的变更。工具拒绝覆盖既有键/文件与保留名，因此测试产生的是“新增自建项”，正常业务变更若有同名项需按签名与来源判断。
- **ATT&CK 回填**：打印处理器对应 `T1547.012`（Boot or Logon Autostart Execution: Print Processors，<https://attack.mitre.org/techniques/T1547/012/>），打印监视器/端口监视器路径常见映射为 `T1547.010`（Port Monitors，<https://attack.mitre.org/techniques/T1547/010/>，库内 `include_local_port_monitor.xml` 即标注该编号）；Handoff 行候选 `T1547.012`，两者注册表路径与规则应分别按实际子键区分。库内检测映射见 [Windows启动链全景检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 与 [Windows冷门启动点.md](../../../../检测响应/持久化与启动链/命令卡/Windows冷门启动点.md)（第 7–12 行只读枚举命令）；具体规则名、阈值与告警分级写卡时按库内 Sigma/Sysmon 规则核对并回填，规则方向可参考 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md) 与 [Windows日志分析 README](../../../../检测响应/Windows日志分析/README.md)。

## 清理与回滚

- 正常恢复：在管理员终端执行 `cskfprnt-tool.exe --restore --mode monitor --dll-name <DLL_NAME> --mon-name <MON_NAME> --pp-name <PP_NAME> --backup-reg <BACKUP_REG>`（处理器模式把 `--mode` 改为 `processor` 并使用 `<PP_NAME>`），或从 `cskf.json` 读取同名配置。程序先停 `Spooler`，删除自建子键与部署 DLL，重新启动 `Spooler` 后导入 `<BACKUP_REG>` 并复验；日志应出现 `restore.key.delete`（或 `restore.key.skipped`）、`dll.delete`（或 `dll.delete.skipped`）、`service.start.ok`、`backup.import.ok`（或 `backup.import.missing`）、`restore.verify.ok`。
- 手工等价命令（仅在自备隔离测试机核对，执行前确认目标是本卡自建项）：
  - 停止服务：`Stop-Service -Name Spooler -Force`（或 `sc stop spooler`）。
  - 删除处理器子键：`reg delete "HKLM\SYSTEM\CurrentControlSet\Control\Print\Environments\Windows x64\Print Processors\<PP_NAME>" /f`；删除监视器子键：`reg delete "HKLM\SYSTEM\CurrentControlSet\Control\Print\Monitors\<MON_NAME>" /f`。
  - 删除部署文件：`Remove-Item "C:\Windows\System32\spool\PRTPROCS\x64\<DLL_NAME>.dll" -Force`（处理器）或 `Remove-Item "C:\Windows\System32\<DLL_NAME>.dll" -Force`（监视器）；若提示占用，确认 `Stop-Service Spooler` 已完成且 `Get-Process spoolsv` 不存在后再删。
  - 启动服务并导入备份：`Start-Service Spooler`；确认 `Get-Service Spooler` 为 `Running` 后执行 `reg import <BACKUP_REG>`；`reg import` 为合并语义，若备份中包含原 `Print` 根键的其他值会恢复原值，但不会自动删除本卡新增子键，故上面的 `reg delete` 必须先做。
  - 复验：`Get-Service Spooler` 应为 `Running`；`reg query` 对应子键应不存在；`Test-Path` 目标 DLL 应为 `False`。
- `--apply` 中途失败：按上一条执行 `--restore` 或手工步骤，再复验键与 DLL 均不存在、`Spooler` 为 `Running`；若 `Spooler` 因 DLL 导出失败/崩溃无法启动，先停服务删键与 DLL，启动服务并 `reg import <BACKUP_REG>`；仍失败则从测试机快照回滚。恢复失败也不得留在半写入状态继续测试。
- 复验方法：执行 `cskfprnt-tool.exe --selftest --mode ...`，期望 `target_conflict=0 key_conflict=0 service_state=4 writes=0`（`4` 为 `SERVICE_RUNNING`）；核对 `reg query "HKLM\SYSTEM\CurrentControlSet\Control\Print\Monitors" /s` 与 `reg query "HKLM\SYSTEM\CurrentControlSet\Control\Print\Environments\Windows x64\Print Processors" /s` 无自建项；若曾采集 Sysmon/事件日志，按时间窗核对 Sysmon 7/11/12/13 与 System 7031/7034/1000 后删除导出副本。
- 删除测试产物：删除编译产生的 `cskfprnt-tool.exe`、`cskfprnt.dll`、`.obj`/`.lib`/`.exp` 与重定向的 `stderr` 日志、临时 `cskf.json`；确认不再需要回滚后删除 `<BACKUP_REG>`（或按隔离规范移出工作区销毁）；核对仓库仅保留本卡 Markdown，无 `.reg`、二进制、日志或配置残留。清除测试 shell 临时设置的 `CSKF_CONFIG`、`CSKF_DLL_PATH`、`CSKF_DLL_NAME`、`CSKF_PP_NAME`、`CSKF_MON_NAME`、`CSKF_BACKUP_REG`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_*`），若为采集临时调整 Sysmon 配置或开启 PrintService 通道，按备份恢复原配置并删除采集副本，最后以测试机快照对比确认状态与操作前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-240 需求行与交付约定；本次按限制只写卡文件，未改 README 与交接表）。
- [Windows启动链全景检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md)（注册表遥测、服务/启动链观测面与盲区）、[Windows冷门启动点.md](../../../../检测响应/持久化与启动链/命令卡/Windows冷门启动点.md)（Print Monitors/Print Processors 只读枚举命令与判读要点）。
- [Sysmon Port Monitors 注册表规则 include_local_port_monitor.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_local_port_monitor.xml)（`HKLM\SYSTEM\CurrentControlSet\Control\Print\Monitors` 路径与 `T1547.010` 标注）、[白加黑宿主清单与触发点](../../../../Windows/Windows端点攻防/代码卡/白加黑/宿主清单与触发点.md) 第 294 行（打印处理器/监视器自备宿主与 DLL 的触发、签名与观测摘要）。
- [Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows日志分析 README](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)（事件字段、日志判读与规则方向）。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Print Monitors / Print Processors 架构与安装 | Microsoft | <https://learn.microsoft.com/en-us/windows-hardware/drivers/print/print-monitors> ；<https://learn.microsoft.com/en-us/windows-hardware/drivers/print/print-processors> | 页面版本以官方站点为准 | 文档 CC BY 4.0 |
| Print Spooler API / winspool（`InitializePrintMonitor2`、`EnumPrintProcessors`、`OpenPrintProcessor` 参考） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winspool/> | Windows SDK 10.0.22621 接口语义 | 文档 CC BY 4.0 |
| Registry Functions（`RegCreateKeyExW`、`RegSetValueExW`、`RegQueryValueExW`、`RegDeleteTreeW`） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winreg/> | 接口语义以官方页面为准 | 文档 CC BY 4.0 |
| Service Control Manager（`OpenSCManagerW`、`ControlService`、`StartServiceW`、`QueryServiceStatusEx`） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winsvc/> | 接口语义以官方页面为准 | 文档 CC BY 4.0 |
| Registry command-line utility（`reg export` / `reg import`） | Microsoft | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/reg> | Windows 10/11 自带版本 | 文档 CC BY 4.0 |
| CopyFileW function（`CopyFileW(..., TRUE)` 不覆盖语义）与 PE 文件头 | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-copyfilew> ；<https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | 接口语义以官方页面为准 | 文档 CC BY 4.0 |
| MITRE ATT&CK：T1547.012 Print Processors；T1547.010 Port Monitors | The MITRE Corporation | <https://attack.mitre.org/techniques/T1547/012/> ；<https://attack.mitre.org/techniques/T1547/010/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| Sysmon RegistryEvent include_local_port_monitor.xml | olafhartong/modular-sysmon-config（库内归档） | <https://github.com/olafhartong/sysmon-modular> | 库内归档原文；规则 `technique_id=T1547.010` | 原仓库许可按其 LICENSE（库内归档仅作规则依据） |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、注册表路径、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；库内归档文档与规则遵守其原许可，不构成再授权。文中不包含真实域名、公网地址、令牌、凭据、密钥与真实恶意代码；示例路径、时间戳与日志均为虚构或隔离靶场占位值。`OpenPrintProcessor`/`EnumPrintProcessors` 导出签名、打印处理器按需加载时机、`spoolsv.exe` 失败分支的具体事件编号与实测字段**写卡时未实机核对**，证据状态为 `文档核对`。

取得日期：2026-12-23。
