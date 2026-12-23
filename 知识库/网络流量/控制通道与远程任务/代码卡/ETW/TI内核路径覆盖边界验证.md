# ETW TI 与内核路径覆盖边界验证脚本（R-C2X-199）

语言/运行时：PowerShell 7.4+（Windows PowerShell 5.1 兼容校验；脚本内 `Add-Type` 编译 C# P/Invoke 辅助类） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621 等价 Win32 API（`logman.exe`、`tracerpt.exe`、`tdh.dll`、`advapi32.dll`、`kernel32.dll`、`psapi.dll`）；`logman` 缺失时可回退 `wpr.exe`/`xperf.exe`（Windows Performance Toolkit） ｜ 前提与权限：管理员启停 ETW 会话；仅自建隔离靶场与自有进程；订阅 ETW-TI 需 Anti-Malware PPL/ELAM 级句柄，不满足时只保留用户态对照 ｜ 动作：`logman query providers`/`TdhEnumerateProviders` 确认 TI 与自备 provider → `logman create trace <LAB_SESSION> -p <PROVIDER_GUID> -o <ETL_OUT> -ets` → 在已打 `EtwEventWrite`/`EtwEventWriteFull` 补丁的自有靶场进程执行写文件/分配内存/对自备子进程注入 → `logman stop <LAB_SESSION> -ets` → `tracerpt` 导出并对比补丁前后事件计数 → 输出覆盖边界表；失败分支：TI 句柄被拒时只留用户态对照并标注限制、`logman` 缺失改用 `wpr`/`xperf` ｜ 占位符：`<LAB_SESSION>`、`<PROVIDER_GUID>`、`<TARGET_PID>`、`<ETL_OUT>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-199 的完整单文件 PowerShell 脚本，源文件保存为 `TI内核路径覆盖边界验证.ps1`（UTF-8 带 BOM 以兼容 Windows PowerShell 5.1；PowerShell 7.4+ 可无 BOM）。脚本用于**防守方与学习者**在隔离靶场中验证「用户态 ETW 写入出口被补丁后，内核 ETW-TI 路径是否仍然向会话持续写事件」这一覆盖边界：先查询 `Microsoft-Windows-Threat-Intelligence`（GUID `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）与自备 provider 的注册状态，用 `logman create trace <LAB_SESSION> -p <PROVIDER_GUID> -o <ETL_OUT> -ets` 建会话，在未打补丁与已打 `EtwEventWrite`/`EtwEventWriteFull` 补丁的两轮自有靶场进程中执行受控动作（写测试文件、分配私有内存、向自备子进程注入无功能短桩），由 `logman stop <LAB_SESSION> -ets` 落盘、`tracerpt <ETL_OUT>` 导出 CSV 后比较事件计数，结论写入卡内「覆盖边界」表。

脚本本身**只读验证、不修改内核、不加载驱动、不绕过 PPL、不操作系统 ETW 配置**：对 `<TARGET_PID>` 只用 `PROCESS_QUERY_INFORMATION | PROCESS_VM_READ` 读取 `ntdll` 导出字节核对补丁状态；自建 Worker 模式只在**自有进程内**按 [EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md)（R-C2X-31）与 [NtTraceEvent 与 EtwEventWriteFull 变体](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/NtTraceEvent与EtwEventWriteFull.md)（R-C2X-32）的同一口径做可逆用户态补丁并在 `finally` 恢复，不提供新的绕过手段。受控动作只使用临时目录中的测试文件、`VirtualAlloc` 私有页、向本脚本自启子进程写入 `31 C9 C3`（`xor ecx,ecx; ret`）无功能短桩；无真实载荷、无网络监听或外联、无持久化、无真实域名/公网 IP/凭据/密钥。

配置注入、JSON Lines 日志、退出码与错误短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节，写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与观测依据库内 [ETW 架构与绕过：检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.3、2.5、4 节、[内核回调与驱动检测：检测映射](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md) 第 2.4 节与同目录 [EtwEventWriteString 补丁](../EtwEventWriteString补丁.md)（R-C2X-195）的覆盖划分；靶场受控动作口径参考 [注入验证靶进程与观测脚本](../注入验证靶进程与观测脚本.md)（R-C2X-166）。本卡为静态撰写与文档核对，**未在 Windows 实机创建会话、编译 Worker 或采集 `.etl` 事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **TI provider 与自备 provider 的身份与权限**。ETW-TI 的 provider GUID 为 `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`；订阅该 provider 的会话通常需要 Anti-Malware PPL（`PS_PROTECTED_ANTIMALWARE_LIGHT`）或 ELAM 级句柄，普通管理员执行 `logman create trace ... -p {F4E1897C-...}` 可能返回 `ERROR_ACCESS_DENIED`（5）或 `0x80070005`。脚本把「TI 会话启用成功」与「TI 会话启用被拒」分为两条明确分支：失败时记 WARN `ti.enable.denied`、把 `ti_session_enabled` 置为 `false`，只保留用户态自备 provider 的补丁前后对照并在覆盖边界表中把内核 TI 行标为 `未验证（权限受限）`，**不得**把「没有 TI 事件」写成「内核路径被抑制」。自备 `<PROVIDER_GUID>` 必须在本机已注册（可用 `EventRegister` 或清单安装），只确认存在、不修改其清单。
2. **会话命名与两轮对照**。`<LAB_SESSION>` 作为会话名前缀，脚本依次创建 `<LAB_SESSION>_baseline`（未打补丁）与 `<LAB_SESSION>_patched`（已打补丁）两个 `-ets` 实时会话，各自落盘到 `<ETL_OUT>.baseline.etl` 与 `<ETL_OUT>.patched.etl`，每轮结束立即 `logman stop <LAB_SESSION>_* -ets` 释放资源。单会话内同时启用 `<PROVIDER_GUID>` 与 TI provider：先 `logman create trace <LAB_SESSION>_<phase> -p <PROVIDER_GUID> -o <ETL_OUT>.<phase>.etl -ets`，再对 TI provider 执行 `logman update trace <LAB_SESSION>_<phase> -p {F4E1897C-BB5D-5668-F1D8-040F4D8DD344} -ets`；若 TI 启用失败，用户态会话仍可正常采集。`-ets` 表示会话仅存在于当前启动状态、不写注册表 Autologger，重启即消失。会话名只含 `[A-Za-z0-9_-]`，长度 1–64，避免与系统会话（如 `EventLog-System`）重名。
3. **用户态补丁的只读核验口径**。脚本对 `<TARGET_PID>` 调用 `OpenProcess(0x1010, ...)` 后，用 `EnumProcessModulesEx`/`GetModuleInformation` 定位目标进程 `ntdll.dll` 基址，再用自写磁盘 PE 导出表解析器取得 `EtwEventWrite` 与 `EtwEventWriteFull` 的 RVA，通过 `ReadProcessMemory` 读入口前 16 字节，与磁盘 System32 `ntdll.dll` 同偏移字节比较：一致判 `unpatched`，匹配 `31 C0 C3`/`B8 01 00 00 00 C3`/`C3` 等常见返回桩或与磁盘不一致判 `patched_or_hooked`，并明确标注「仅按字节判定，不能区分本卡桩、EDR 钩子或第三方补丁」。`<TARGET_PID>` 只用于这项只读核验，脚本不向该外部 PID 写内存、不对其注入；受控动作始终由本脚本以 `--mode Worker` 自启的自有靶场进程完成，并在其中应用与恢复用户态补丁，不依赖外部注入器。
4. **受控动作与无功能短桩**。自有 Worker 执行三类动作：① 在临时测试目录写固定标记文件；② `VirtualAlloc` 分配 `MEM_COMMIT | MEM_RESERVE`、`PAGE_READWRITE` 私有区并按页写测试字节；③ 用 `CreateProcessW` 启动本脚本的 `-Mode Worker -Action ChildNoop` 子进程（`CREATE_SUSPENDED`），对**该自备子进程**执行 `OpenProcess(PROCESS_VM_OPERATION|PROCESS_VM_WRITE)` → `VirtualAllocEx(PAGE_EXECUTE_READWRITE)` → `WriteProcessMemory` 写入 3 字节 `31 C9 C3`（`xor ecx,ecx; ret`）→ `CreateRemoteThread` 启动并 `WaitForSingleObject` 等退出，最后 `VirtualFreeEx` 释放。短桩只返回 0，不调用任何系统 API、不含真实载荷。系统禁用或第三方产品拦截时按权限/校验失败退出，不降级为对第三方进程操作。
5. **内核 TI 事件的判读与 `EventsLost`**。ETW-TI 由内核 `EtwTiLog*`/内核侧 `EtwpEventWriteFull` 直接写入会话，不经过被补丁进程的 `ntdll!EtwEventWrite`、`EtwEventWriteFull`；因此判读点是「用户态自备 provider 事件在补丁后断档或显著下降，而 TI 类事件在两轮中持续出现」。`tracerpt` 导出 CSV 后按 `Provider Guid` 分组计数，并按 `Task`/`Event Name` 关键字归并写文件、内存分配、跨进程注入三类动作；事件名与 Task 编号随 Windows 构建变化，脚本用大小写不敏感的关键字集合匹配，并在输出中保留原始分组以便复核。同时读取 `tracerpt -summary` 中的 `EventsLost`/`RealTimeBuffersLost`；若丢包非零，禁止把计数下降归因于补丁，应先排查缓冲与采集器。
6. **`logman` 缺失与 `wpr`/`xperf` 回退**。先检测 `Get-Command logman.exe`；不存在时切到 Windows Performance Toolkit：`wpr -start CPU -start FileIO -start VirtualAllocation -filemode`（或按本机支持的 profile 名称）与 `xperf -start <LAB_SESSION>_<phase> -on <PROVIDER_GUID>` 收集、`xperf -stop <LAB_SESSION>_<phase> -d <ETL_OUT>.<phase>.etl` 落盘，再用 `xperf -i <ETL_OUT>.<phase>.etl -o <CSV_OUT> -a dumper` 或 `tracerpt` 导出文本对照。回退分支需记录 `tool.fallback`（WARN），且 `wpr`/`xperf` 对 provider 的启用参数与 `-ets` 语义不同，不能把「TI 未启用」等同于「内核 TI 路径失效」。
7. **PowerShell 5.1 兼容与严格 JSON**。脚本避免 PS7 专有语法（`??`、`?.`、`&&`/`||`、三元表达式、`ConvertFrom-Json -AsHashtable`），使用 `ConvertFrom-Json` 对象与 `$PSBoundParameters` 判定显式参数；在 PS7+ 用 `System.Text.Json` 辅助检测重复键，在 5.1 用自写顶层键扫描器兜底，源码文件须带 UTF-8 BOM 避免 5.1 把中文注释按本地代码页解码。`Add-Type` 生成的 C# 类限定 `net48`/`net8` 通用 API（`System.Runtime.InteropServices`），不依赖 .NET 8 独有类型。
8. **退出码与清理边界**。脚本按 D02 第 5.1 节返回 0–4，`finally` 中保证停止自己在两轮创建的会话、结束自启 Worker/子进程、删除自建 `.etl`/`.csv`/测试文件（`--KeepArtifacts` 时保留并提示路径）；`--selftest` 只读检查配置、工具与 GUID 格式，不创建会话、不启动进程、不写内存。不修改系统 ETW 会话、不写注册表 Autologger、不停止任何第三方安全产品服务。

## 配置、占位符与日志

占位符按 D02 第 2 节列出本卡用到的项：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<TARGET_PID>` 为 D02 已登记项；`<LAB_SESSION>`、`<PROVIDER_GUID>`、`<ETL_OUT>` 按交接行与 D02 命名规则在本卡声明（跨卡复用前应先登记 D02 第 2 节并同步 D18 术语表）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏/脚本默认 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 脚本默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN`/`Infinity` |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤级别，低于该级别不写 |
| `<TARGET_PID>`（D02 2.5） | uint32，默认 `0`（表示由脚本自建 Worker）；指定时须为十进制正整数且不为 PID 4 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--target-pid` | 只读核验外部已打补丁靶场进程的 `ntdll` 入口字节；不写该进程内存 |
| `<LAB_SESSION>`（本卡新增） | string，默认 `cskf-lab-etwti`；`^[A-Za-z0-9_-]{1,64}$`，不与既有会话重名 | `lab_session` | `CSKF_LAB_SESSION` | `CSKF_LAB_SESSION_DEFAULT` | `--lab-session` | `-ets` 实时会话名前缀，两轮分别加 `_baseline`/`_patched` 后缀 |
| `<PROVIDER_GUID>`（本卡新增） | GUID 字符串，默认 `11111111-2222-3333-4444-555555555555`（隔离靶场自备测试占位 GUID，须先在本机注册） | `provider_guid` | `CSKF_PROVIDER_GUID` | `CSKF_PROVIDER_GUID_DEFAULT` | `--provider-guid` | 自备 provider，用于观察用户态 `EtwEventWrite` 补丁前后的事件断档 |
| `<ETL_OUT>`（本卡新增） | path，默认 `./out/etwti.etl`；长度 ≤260，不得用 `..` 越出工作目录 | `etl_out` | `CSKF_ETL_OUT` | `CSKF_ETL_OUT_DEFAULT` | `--etl-out` | ETW 落盘基路径，两轮分别追加 `.baseline.etl`/`.patched.etl` |

本卡自有程序选项（非 D02 占位符）：`--mode Verify|Worker|Selftest`（默认 `Verify`；`Worker` 为自启子进程内部模式）、`--action All|WriteFile|AllocMem|InjectChild|ChildNoop`（Worker 动作）、`--skip-patch`（跳过用户态补丁，用于手工对照）、`--no-ti-provider`（不启用 TI provider）、`--keep-artifacts`（保留 `.etl`/`.csv`/测试文件）、`--help`。合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 脚本默认值。错误分类：未知/缺值参数、格式不符、`log_level` 非枚举、`target_pid` 越界、显式配置缺失退出 1（`E_ARG`）；JSON 语法错误、BOM、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；已知 JSON 字段类型不符、目标 `ntdll` 导出解析失败退出 3（`E_VERIFY`）；会话启停、配置或测试文件访问被拒、跨进程内存读取被拒退出 4（`E_PERM`）；工具执行异常、会话等待超时、未预期错误退出 2（`E_INTERNAL`/`E_TIMEOUT`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "log_level": "INFO",
  "target_pid": 0,
  "lab_session": "cskf-lab-etwti",
  "provider_guid": "11111111-2222-3333-4444-555555555555",
  "etl_out": "./out/etwti.etl"
}
```
条件：仅在隔离靶场临时目录使用；`<PROVIDER_GUID>` 须先在本机注册且会话过滤范围覆盖其 `Level`/`Keyword`，测试后删除配置与产物，不提交入库。JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置不产生 ETW 会话、进程或文件改动；`config.loaded` 只记合并后的日志级别、会话名、GUID 与 ETL 基路径，不打印配置原文、令牌或凭据；未知字段只记字段名 WARN。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `etwti_boundary`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.default_missing`、`config.loaded`、`config.unknown`、`selftest.begin`、`selftest.ok`、`provider.logman`、`provider.tdh`、`provider.confirmed`、`provider.missing`、`tool.fallback`、`patch.checked`、`patch.state`、`session.created`、`ti.enable.denied`、`session.started`、`worker.spawned`、`worker.patch`、`worker.trigger`、`worker.action`、`worker.exit`、`session.stopped`、`etl.exported`、`counts.baseline`、`counts.patched`、`coverage.table`、`cleanup.done`、`fatal`。这些是**本程序自产日志**，不是 ETW 会话或系统遥测记录。

一条虚构的成功流程日志示例（时间戳、计数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"etwti_boundary","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO lab_session=cskf-lab-etwti provider_guid=11111111-2222-3333-4444-555555555555 json_loaded=1"}
{"ts":"2026-12-23T08:00:00.200Z","level":"INFO","component":"etwti_boundary","event":"provider.confirmed","session_id":"","task_id":"","rc":0,"msg":"provider confirmed: ti=1 own=1 via=logman"}
{"ts":"2026-12-23T08:00:00.310Z","level":"INFO","component":"etwti_boundary","event":"session.started","session_id":"","task_id":"","rc":0,"msg":"session started: name=cskf-lab-etwti_baseline ti=1"}
{"ts":"2026-12-23T08:00:01.900Z","level":"INFO","component":"etwti_boundary","event":"session.stopped","session_id":"","task_id":"","rc":0,"msg":"session stopped: name=cskf-lab-etwti_baseline","duration_ms":1590}
{"ts":"2026-12-23T08:00:02.400Z","level":"INFO","component":"etwti_boundary","event":"counts.baseline","session_id":"","task_id":"","rc":0,"msg":"baseline counts: own=12 ti=37 events_lost=0"}
{"ts":"2026-12-23T08:00:04.100Z","level":"INFO","component":"etwti_boundary","event":"counts.patched","session_id":"","task_id":"","rc":0,"msg":"patched counts: own=0 ti=39 events_lost=0"}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`config.unknown` 与 `tool.fallback` 为 WARN，`config.loaded` 等为 INFO。
检测/噪声：日志为本程序自产记录，不是 ETW 或 Sysmon 遥测；`msg` 只含阶段、会话名、GUID 与计数，不含真实地址、凭据、密钥或载荷字节；示例计数为虚构示意，实际值随 Windows 构建与动作时序变化。

| 退出码 | 短码 | 触发场景（本卡脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；两轮采集、`tracerpt` 导出、计数对比与覆盖边界表全部完成；TI 会话被拒但用户态对照完成并标注限制时亦为 0 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值/空值；`log_level` 非枚举；`lab_session`/`provider_guid`/`etl_out`/`target_pid` 格式或范围不符；显式 `--config`/`CSKF_CONFIG` 不存在或读到目录；本机未找到自备 provider 或 TI provider（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `logman`/`tracerpt`/`wpr`/`xperf` 执行失败或非 0 退出、Worker/子进程启动失败、CSV 导出文件缺失、等待会话或子进程超时、未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、空文件、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、尾随内容、超 1 MiB（`E_JSON`）；已知字段类型不是预期类型、非 x64、磁盘 `ntdll` PE 导出解析失败、目标进程 `ntdll` 未找到或入口不可读、CSV 缺少必要列（`E_VERIFY`） |
| 4 | `E_PERM` | 配置或磁盘 `ntdll` 读取被拒；`logman`/`wpr`/`xperf` 启停 ETW 会话被拒（非 TI provider 拒绝分支）；`OpenProcess`/`ReadProcessMemory` 对 `<TARGET_PID>` 被拒；测试目录创建或文件写入被拒 |

构建：无编译步骤（PowerShell 7.4+；Windows PowerShell 5.1 兼容校验；脚本内两处 `Add-Type` 仅在首次调用时编译 C# P/Invoke 辅助类，兼容 .NET Framework 4.8 与 .NET 8+；保存为 `TI内核路径覆盖边界验证.ps1`，UTF-8 带 BOM 供 5.1 正确读取中文注释；不提交编译产物）。

校验：`powershell -NoProfile -ExecutionPolicy Bypass -File TI内核路径覆盖边界验证.ps1 --selftest`（只读核对四层配置、GUID/会话名/路径格式与 `logman`/`tracerpt`/`wpr`/`xperf` 存在性，不创建会话、不启动进程、不写内存；期望 `stdout` 输出 `selftest ok`、退出码 0，`stderr` 为 D02 JSON Lines 可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；PowerShell 5.1 用 `powershell.exe` 执行同一命令；本卡未做靶场实测）。

## 代码单元

脚本按职责分为 14 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `# TI内核路径覆盖边界验证.ps1 第 n/14 段` 段标注注释）即得可由 `校验：` 命令处理的单文件脚本 `TI内核路径覆盖边界验证.ps1`。第 1–3 段为参数、日志与配置合并，第 4–7 段为只读检查、Provider 确认与会话管理，第 8–10 段为自有 Worker 的补丁、触发与受控动作，第 11–13 段为 ETL 统计、覆盖边界表与入口。

### 1. 文件头、命令行参数与全局状态

本段声明脚本参数、严格模式、隔离靶场默认常量与全局状态。`param(...)` 位于所有可执行语句之前以保证 PowerShell 解析；`--mode Worker` 由父进程自调用，用于在同一文件内承载自有靶场进程，不引入外部二进制。

```powershell
# TI内核路径覆盖边界验证.ps1 第 1/14 段：文件头、命令行参数与全局状态
# ETW TI 与内核路径覆盖边界验证 —— R-C2X-199 单文件脚本（仅隔离靶场与自有进程）
# 用途：确认 TI 与自备 provider → 建/停 -ets 会话 → 自有 Worker 受控动作 →
#       tracerpt 导出并对比补丁前后事件计数 → 输出「覆盖边界」表；脚本只读验证不改内核。
# 输入：--config/CSKF_CONFIG（D02 四层配置）、--log-level、--lab-session、--provider-guid、
#       --target-pid、--etl-out、--mode、--action、--skip-patch、--no-ti-provider、--help。
# 依赖：PowerShell 7.4+（5.1 兼容；文件需 UTF-8 BOM）；logman/tracerpt/tdh.dll/advapi32.dll/
#       kernel32.dll/psapi.dll；logman 缺失时回退 wpr/xperf（Windows Performance Toolkit）。
# 输出：stderr 上 D02 第 4 节 JSON Lines；stdout 上覆盖边界表与自检摘要；退出码 0–4。
# 安全：不发网络请求、不装驱动、不写注册表、不改系统会话、不操作第三方进程。
[CmdletBinding()]
param(
    [ValidateSet('Verify', 'Worker', 'Selftest')][string]$Mode = 'Verify',
    [string]$ConfigPath = '',
    [string]$LogLevel = '',
    [string]$LabSession = '',
    [string]$ProviderGuid = '',
    [int]$TargetPid = 0,
    [string]$EtlOut = '',
    [ValidateSet('All', 'WriteFile', 'AllocMem', 'InjectChild', 'ChildNoop')][string]$Action = 'All',
    [switch]$SkipPatch,
    [switch]$NoTiProvider,
    [switch]$KeepArtifacts,
    [switch]$Help
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# 第 4 层默认值（D02 编译期宏对应位置）；只作隔离靶场默认，不含真实主机与凭据。
$script:Defaults = @{
    log_level     = 'INFO'
    lab_session   = 'cskf-lab-etwti'
    provider_guid = '11111111-2222-3333-4444-555555555555'
    target_pid    = 0
    etl_out       = './out/etwti.etl'
}
# ETW-TI 固定 provider GUID，来源见文末检测映射与内核回调专题；不随配置改变。
$script:TiProviderGuid = 'F4E1897C-BB5D-5668-F1D8-040F4D8DD344'
# 日志组件名在整张卡内保持一致，便于按 component 检索自产记录。
$script:Component = 'etwti_boundary'
# 合并后的配置保存在脚本作用域字典中，供各段函数只读使用。
$script:CardCfg = @{}
# 记录本轮由脚本自启的子进程与临时产物，finally 按此清单做精确清理。
$script:OwnedProcesses = New-Object 'System.Collections.Generic.List[int]'
$script:OwnedPaths = New-Object 'System.Collections.Generic.List[string]'
$script:OwnedSessions = New-Object 'System.Collections.Generic.List[string]'
# 统计两轮计数与能力标记，供覆盖边界表与退出判定读取。
$script:Result = @{
    ti_enabled      = $false
    tool_backend    = 'logman'
    baseline        = @{}
    patched         = @{}
    patch_verified  = $false
    events_lost_sum = 0
}
```
条件：见卡头前提；本段还要求以 UTF-8 带 BOM 保存供 Windows PowerShell 5.1 解析中文注释，`param(...)` 前除注释不得有其他语句。
检测/噪声：无独立行为，随主流程（配置合并、会话启停、Worker 执行）触发；本段只声明参数与内存状态，不产生文件、进程或 ETW 事件。

### 2. JSON Lines 日志与严格 JSON 读取

本段实现 `Write-CardLog`（D02 固定字段、级别过滤、UTC 毫秒时间戳）与 `Read-CardJsonFile`（1 MiB 上限、UTF-8 无 BOM、重复键与 `NaN`/`Infinity` 拒绝）。`E_JSON` 与 `E_PERM` 在读取层就分流，避免把权限问题误报成语法错误。

```powershell
# TI内核路径覆盖边界验证.ps1 第 2/14 段：JSON Lines 日志与严格 JSON 读取
# levelRank：把日志级别名映射为 0..3 阈值；输入级别字符串，返回整数或 -1（非法枚举，调用方按 E_ARG 拒绝）。
function Get-LevelRank {
    param([string]$Name)
    switch ($Name) {
        'DEBUG' { return 0 }
        'INFO'  { return 1 }
        'WARN'  { return 2 }
        'ERROR' { return 3 }
        default { return -1 }
    }
}

# Write-CardLog：按 D02 第 4 节向 stderr 写单行 JSON；输入级别/事件名/结果码/单行短句，
# 可选 err/bytes/duration_ms；低于当前 log_level 过滤，msg 截断到 256 字符，错误码固定 0–4。
function Write-CardLog {
    param(
        [string]$Level = 'INFO',
        [string]$EventName = 'info',
        [int]$Rc = 0,
        [string]$Msg = '',
        [string]$Err = '',
        [int]$Bytes = -1,
        [int]$DurationMs = -1
    )
    $threshold = Get-LevelRank -Name $script:CardCfg.log_level
    if ($threshold -lt 0) { $threshold = 1 }
    if ((Get-LevelRank -Name $Level) -lt $threshold) { return }
    if ($Msg.Length -gt 256) { $Msg = $Msg.Substring(0, 256) }
    $utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ss.fffZ', [Globalization.CultureInfo]::InvariantCulture)
    $row = [ordered]@{
        ts         = $utc
        level      = $Level
        component  = $script:Component
        event      = $EventName
        session_id = ''
        task_id    = ''
        rc         = $Rc
        msg        = $Msg
    }
    if ($Err -ne '') { $row.err = $Err }
    if ($Bytes -ge 0) { $row.bytes = $Bytes }
    if ($DurationMs -ge 0) { $row.duration_ms = $DurationMs }
    [Console]::Error.WriteLine(($row | ConvertTo-Json -Compress -Depth 4))
}

# Test-DuplicateTopKeys：按字符状态机扫描顶层对象键名；输入 UTF-8 文本，
# 返回 $true 表示存在重复键（ConvertFrom-Json 在 5.1 不会拒绝重复键），引号内转义不影响深度判断。
function Test-DuplicateTopKeys {
    param([string]$Text)
    $depth = 0; $inString = $false; $escaped = $false; $seen = @{}
    $keyBuf = New-Object System.Text.StringBuilder
    $expectKey = $false; $inKey = $false
    for ($i = 0; $i -lt $Text.Length; $i++) {
        $c = $Text[$i]
        if ($inString) {
            if ($escaped) { $escaped = $false; continue }
            if ($c -eq '\') { $escaped = $true; continue }
            if ($c -eq '"') {
                $inString = $false
                if ($inKey) {
                    $k = $keyBuf.ToString()
                    if ($seen.ContainsKey($k)) { return $true }
                    $seen[$k] = $true
                    $keyBuf.Clear() | Out-Null
                    $inKey = $false
                }
                continue
            }
            if ($inKey) { [void]$keyBuf.Append($c) }
            continue
        }
        if ($c -eq '"') {
            $inString = $true
            if ($depth -eq 1 -and $expectKey) { $inKey = $true; $expectKey = $false }
            continue
        }
        if ($c -eq '{') { $depth++; $expectKey = ($depth -eq 1); continue }
        if ($c -eq '}') { $depth--; continue }
        if ($c -eq ':' -and $inKey) { $inKey = $false; continue }
        if ($c -eq ',' -and $depth -eq 1) { $expectKey = $true }
    }
    return $false
}

# Read-CardJsonFile：读取 ≤1 MiB 的 UTF-8 无 BOM JSON 对象；输出 PSObject；
# 语法/BOM/重复键/NaN/尾随内容抛 E_JSON(3)，读取被拒抛 E_PERM(4)，其他 I/O 抛 E_INTERNAL(2)。
function Read-CardJsonFile {
    param([string]$Path)
    $item = Get-Item -LiteralPath $Path -ErrorAction Stop
    if ($item.PSIsContainer -or $item.Length -gt 1048576) {
        throw [System.Management.Automation.RuntimeException]::new('E_JSON: config must be a file <= 1 MiB')
    }
    try {
        $bytes = [System.IO.File]::ReadAllBytes($item.FullName)
    } catch [System.UnauthorizedAccessException] {
        throw [System.Management.Automation.RuntimeException]::new('E_PERM: config read denied')
    }
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        throw [System.Management.Automation.RuntimeException]::new('E_JSON: UTF-8 BOM is not allowed')
    }
    $text = (New-Object System.Text.UTF8Encoding($false, $true)).GetString($bytes)
    if ($text -match '(?i)\b(NaN|Infinity|-Infinity)\b' -or (Test-DuplicateTopKeys -Text $text)) {
        throw [System.Management.Automation.RuntimeException]::new('E_JSON: invalid number or duplicate key')
    }
    try { $obj = $text | ConvertFrom-Json -ErrorAction Stop } catch {
        throw [System.Management.Automation.RuntimeException]::new('E_JSON: malformed JSON')
    }
    if ($null -eq $obj -or $obj -isnot [psobject] -or $obj -is [System.Array]) {
        throw [System.Management.Automation.RuntimeException]::new('E_JSON: top-level must be an object')
    }
    return $obj
}
```
条件：见卡头前提；本段另需 `stderr` 由调用方重定向到仅当前用户可读写的文件；`--selftest` 与 `--help` 在配置合并前处理。
检测/噪声：`config.loaded` 只记合并结果，不打印配置原文；本段函数不创建 ETW 会话、不启动进程，无独立系统遥测行为。

### 3. 四层配置合并与校验

本段按 D02 第 3 节顺序合并命令行、`CSKF_*` 环境变量、JSON 字段与脚本默认值，再逐项校验类型、枚举与路径边界。所有校验在任何会话或进程创建之前完成，非法输入一律不产生副作用。

```powershell
# TI内核路径覆盖边界验证.ps1 第 3/14 段：四层配置合并与校验
# Get-MergedValue：按 CLI > CSKF_* > JSON > 默认值返回最终配置；
# 输入参数名/环境名/JSON 字段名/CLI 是否已绑定/CLI 值/JSON 对象/默认值，输出已校验前的字符串值。
function Get-MergedValue {
    param(
        [string]$CliSpecified, [string]$CliValue,
        [string]$EnvName, [string]$JsonName,
        $JsonObj, [string]$DefaultValue
    )
    if ($CliSpecified -eq '1') { return $CliValue }
    $envVal = [Environment]::GetEnvironmentVariable($EnvName)
    if ($null -ne $envVal -and $envVal -ne '') { return $envVal }
    if ($null -ne $JsonObj) {
        $prop = $JsonObj.PSObject.Properties[$JsonName]
        if ($null -ne $prop -and $null -ne $prop.Value) { return [string]$prop.Value }
    }
    return $DefaultValue
}

# Resolve-CardConfig：构建 $script:CardCfg 并做全部格式校验；输入为调用方 $PSBoundParameters；
# 无返回值，失败按 E_ARG(1)/E_PERM(4)/E_JSON(3)/E_VERIFY(3) 抛异常，异常由入口统一记 fatal。
function Resolve-CardConfig {
    param([hashtable]$BoundParams)
    $cfgPath = Get-MergedValue -CliSpecified $(if ($BoundParams.ContainsKey('ConfigPath')) { '1' } else { '0' }) `
        -CliValue $ConfigPath -EnvName 'CSKF_CONFIG' -JsonName '' -JsonObj $null -DefaultValue './cskf.json'
    $explicitCfg = $BoundParams.ContainsKey('ConfigPath') -or
        ($null -ne [Environment]::GetEnvironmentVariable('CSKF_CONFIG') -and
         [Environment]::GetEnvironmentVariable('CSKF_CONFIG') -ne '')
    $jsonObj = $null
    if (Test-Path -LiteralPath $cfgPath -PathType Leaf) {
        $jsonObj = Read-CardJsonFile -Path $cfgPath
    } elseif ($explicitCfg) {
        throw [System.Management.Automation.RuntimeException]::new('E_ARG: explicit config file not found')
    } else {
        Write-CardLog -Level 'WARN' -EventName 'config.default_missing' -Rc 1 -Msg 'default config not found, use defaults'
    }
    if ($null -ne $jsonObj) {
        foreach ($p in $jsonObj.PSObject.Properties) {
            if ($p.Name -notin @('log_level', 'target_pid', 'lab_session', 'provider_guid', 'etl_out')) {
                Write-CardLog -Level 'WARN' -EventName 'config.unknown' -Rc 1 -Msg ("unknown field: " + $p.Name)
                continue
            }
            # 已知字段类型不符归 E_VERIFY(3)，与语法错误 E_JSON(3) 及格式非法 E_ARG(1) 分开记录。
            $okType = if ($p.Name -eq 'target_pid') {
                ($p.Value -is [string]) -or ($p.Value -is [int]) -or ($p.Value -is [long])
            } else { $p.Value -is [string] }
            if (-not $okType) { throw ('E_VERIFY: config field type mismatch: ' + $p.Name) }
        }
    }
    $log = Get-MergedValue -CliSpecified $(if ($BoundParams.ContainsKey('LogLevel')) { '1' } else { '0' }) `
        -CliValue $LogLevel -EnvName 'CSKF_LOG_LEVEL' -JsonName 'log_level' -JsonObj $jsonObj -DefaultValue $script:Defaults.log_level
    $ses = Get-MergedValue -CliSpecified $(if ($BoundParams.ContainsKey('LabSession')) { '1' } else { '0' }) `
        -CliValue $LabSession -EnvName 'CSKF_LAB_SESSION' -JsonName 'lab_session' -JsonObj $jsonObj -DefaultValue $script:Defaults.lab_session
    $guid = Get-MergedValue -CliSpecified $(if ($BoundParams.ContainsKey('ProviderGuid')) { '1' } else { '0' }) `
        -CliValue $ProviderGuid -EnvName 'CSKF_PROVIDER_GUID' -JsonName 'provider_guid' -JsonObj $jsonObj -DefaultValue $script:Defaults.provider_guid
    $pidStr = Get-MergedValue -CliSpecified $(if ($BoundParams.ContainsKey('TargetPid')) { '1' } else { '0' }) `
        -CliValue $(if ($TargetPid -ne 0) { [string]$TargetPid } else { '' }) -EnvName 'CSKF_TARGET_PID' `
        -JsonName 'target_pid' -JsonObj $jsonObj -DefaultValue ([string]$script:Defaults.target_pid)
    $etl = Get-MergedValue -CliSpecified $(if ($BoundParams.ContainsKey('EtlOut')) { '1' } else { '0' }) `
        -CliValue $EtlOut -EnvName 'CSKF_ETL_OUT' -JsonName 'etl_out' -JsonObj $jsonObj -DefaultValue $script:Defaults.etl_out
    if ((Get-LevelRank -Name $log) -lt 0) { throw 'E_ARG: log_level must be DEBUG/INFO/WARN/ERROR' }
    if ($ses -notmatch '^[A-Za-z0-9_-]{1,64}$') { throw 'E_ARG: lab_session format invalid' }
    if ($guid -notmatch '^[0-9A-Fa-f]{8}-?([0-9A-Fa-f]{4}-?){3}[0-9A-Fa-f]{12}$') {
        throw 'E_ARG: provider_guid format invalid'
    }
    $guidNorm = [Guid]::Parse($guid).ToString('D').ToUpperInvariant()
    if ($pidStr -notmatch '^\d+$' -or [int64]$pidStr -gt 4294967295 -or [int64]$pidStr -eq 4) {
        throw 'E_ARG: target_pid must be a positive uint32 and not PID 4'
    }
    if ($etl.Length -gt 260 -or $etl -match '\.\.' -or $etl -match '[\x00-\x1F]') {
        throw 'E_ARG: etl_out length/path invalid'
    }
    $script:CardCfg = @{
        log_level     = $log
        lab_session   = $ses
        provider_guid = $guidNorm
        target_pid    = [int]$pidStr
        etl_out       = $etl
        json_loaded   = ($null -ne $jsonObj)
        no_ti         = [bool]$NoTiProvider
        skip_patch    = [bool]$SkipPatch
        action        = $Action
        keep          = [bool]$KeepArtifacts
    }
    Write-CardLog -Level 'INFO' -EventName 'config.loaded' -Rc 0 `
        -Msg ("config loaded: log_level=$log lab_session=$ses provider_guid=$guidNorm target_pid=$([int]$pidStr) json_loaded=$([int]($null -ne $jsonObj))")
}
```
条件：见卡头前提；显式 `--config`/`CSKF_CONFIG` 必须存在且为 ≤1 MiB 的 UTF-8 无 BOM 对象；`<TARGET_PID>` 指定时须为非 PID 4 的自有靶场进程。
检测/噪声：配置合并只读文件与环境变量，无目标侧改动；`config.unknown` 仅记字段名，不输出字段值；非法配置在会话创建前退出 1/3/4。

### 4. 只读 P/Invoke 辅助类：磁盘 PE 导出表与跨进程只读快照

本段以 `Add-Type` 编译 C# 只读辅助类 `CskfEtwInspectNative`：解析磁盘 System32 `ntdll.dll` 的 PE32+ 导出表取得命名导出的 RVA，并用 `PROCESS_QUERY_INFORMATION | PROCESS_VM_READ` 读取 `<TARGET_PID>` 中 `ntdll` 同 RVA 的入口字节。C# 只用 .NET Framework 4.8 与 .NET 8+ 共有 API，类已存在时跳过编译保证同会话重复调用幂等。

```powershell
# TI内核路径覆盖边界验证.ps1 第 4/14 段：只读 P/Invoke 辅助类（磁盘 PE 导出表与跨进程只读快照）
if (-not ('CskfEtwInspectNative' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

public static class CskfEtwInspectNative {
    // x64 MEMORY_BASIC_INFORMATION：只看 RegionSize/State/Protect/Type，字段偏移按 56 字节布局固定。
    [StructLayout(LayoutKind.Explicit, Size = 56)]
    public struct MEMORY_BASIC_INFORMATION64 {
        [FieldOffset(0)]  public IntPtr BaseAddress;
        [FieldOffset(32)] public ulong RegionSize;
        [FieldOffset(40)] public uint State;
        [FieldOffset(44)] public uint Protect;
        [FieldOffset(48)] public uint Type;
    }
    // psapi!MODULEINFO：返回目标进程的模块加载基址与映像大小，用于校验导出 RVA 落在模块范围内。
    [StructLayout(LayoutKind.Sequential)]
    public struct MODULEINFO { public IntPtr lpBaseOfDll; public uint SizeOfImage; public IntPtr EntryPoint; }

    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr OpenProcess(uint access, bool inherit, uint pid);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool CloseHandle(IntPtr h);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool ReadProcessMemory(IntPtr h, IntPtr addr, byte[] buf, int size, out int read);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern int VirtualQueryEx(IntPtr h, IntPtr addr, out MEMORY_BASIC_INFORMATION64 mbi, int size);
    [DllImport("psapi.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern bool EnumProcessModulesEx(IntPtr h, IntPtr[] mods, uint cb, out uint needed, uint filterFlag);
    [DllImport("psapi.dll", SetLastError = true)]
    public static extern bool GetModuleInformation(IntPtr h, IntPtr mod, out MODULEINFO info, uint cb);
    [DllImport("psapi.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern uint GetModuleFileNameExW(IntPtr h, IntPtr mod, StringBuilder buf, uint size);

    // RvaToFileOffset：把 PE 内 RVA 经节表映射到磁盘文件偏移；越界返回 -1，避免把目录项当代码读。
    private static int RvaToFileOffset(byte[] pe, int optOff, int optSize, uint rva) {
        int secOff = optOff + optSize;
        int secCount = BitConverter.ToUInt16(pe, optOff + 2);
        for (int i = 0; i < secCount; i++) {
            int s = secOff + i * 40;
            if (s + 40 > pe.Length) break;
            uint vSize = BitConverter.ToUInt32(pe, s + 8);
            uint vAddr = BitConverter.ToUInt32(pe, s + 12);
            uint rawSize = BitConverter.ToUInt32(pe, s + 16);
            uint rawPtr = BitConverter.ToUInt32(pe, s + 20);
            uint span = Math.Max(vSize, rawSize);
            if (rva >= vAddr && rva < vAddr + span) {
                uint delta = rva - vAddr;
                if (delta >= rawSize) return -1;
                long off = (long)rawPtr + delta;
                return off >= 0 && off < pe.Length ? (int)off : -1;
            }
        }
        return -1;
    }

    // GetDiskExportInfo：解析磁盘 ntdll.dll 导出表，输出命名导出的 RVA 与入口前 16 字节；
    // 输入 PE 路径与导出名，失败时 err 写短码原因并返回 false（E_VERIFY/E_PERM 由调用方映射）。
    public static bool GetDiskExportInfo(string path, string name, out long rva, out byte[] head, out string err) {
        rva = 0; head = new byte[0];
        byte[] pe;
        try { pe = System.IO.File.ReadAllBytes(path); }
        catch (UnauthorizedAccessException) { err = "E_PERM: ntdll read denied"; return false; }
        catch (Exception) { err = "E_VERIFY: ntdll read failed"; return false; }
        if (pe.Length < 0x40 || BitConverter.ToUInt16(pe, 0) != 0x5A4D) { err = "E_VERIFY: DOS signature"; return false; }
        int peOff = BitConverter.ToInt32(pe, 0x3C);
        if (peOff + 24 > pe.Length || BitConverter.ToUInt32(pe, peOff) != 0x00004550) { err = "E_VERIFY: PE signature"; return false; }
        int optOff = peOff + 24;
        int optSize = BitConverter.ToUInt16(pe, peOff + 20);
        if (BitConverter.ToUInt16(pe, optOff) != 0x020B) { err = "E_VERIFY: not PE32+"; return false; }
        // PE32+ 可选头 Win32 特定字段长 88 字节，DataDirectory 自 optOff+112 开始，第 0 项为导出目录。
        int expRvaOff = optOff + 112;
        if (expRvaOff + 8 > pe.Length) { err = "E_VERIFY: data directory truncated"; return false; }
        uint expRva = BitConverter.ToUInt32(pe, expRvaOff);
        int expOff = RvaToFileOffset(pe, optOff, optSize, expRva);
        if (expOff < 0 || expOff + 40 > pe.Length) { err = "E_VERIFY: export dir unmapped"; return false; }
        uint numFuncs = BitConverter.ToUInt32(pe, expOff + 20);
        uint numNames = BitConverter.ToUInt32(pe, expOff + 24);
        int namesRva = (int)BitConverter.ToUInt32(pe, expOff + 32);
        int ordsRva = (int)BitConverter.ToUInt32(pe, expOff + 36);
        int funcsRva = (int)BitConverter.ToUInt32(pe, expOff + 28);
        int namesOff = RvaToFileOffset(pe, optOff, optSize, (uint)namesRva);
        int ordsOff = RvaToFileOffset(pe, optOff, optSize, (uint)ordsRva);
        int funcsOff = RvaToFileOffset(pe, optOff, optSize, (uint)funcsRva);
        if (namesOff < 0 || ordsOff < 0 || funcsOff < 0) { err = "E_VERIFY: export tables unmapped"; return false; }
        for (uint i = 0; i < numNames && i < numFuncs; i++) {
            int nOff = RvaToFileOffset(pe, optOff, optSize, BitConverter.ToUInt32(pe, namesOff + (int)i * 4));
            if (nOff < 0 || nOff >= pe.Length) continue;
            int end = Array.IndexOf(pe, (byte)0, nOff);
            if (end < 0) continue;
            string cand = Encoding.ASCII.GetString(pe, nOff, end - nOff);
            if (!string.Equals(cand, name, StringComparison.Ordinal)) continue;
            ushort ord = BitConverter.ToUInt16(pe, ordsOff + (int)i * 2);
            uint fRva = BitConverter.ToUInt32(pe, funcsOff + ord * 4);
            int fOff = RvaToFileOffset(pe, optOff, optSize, fRva);
            if (fOff < 0 || fOff + 16 > pe.Length) { err = "E_VERIFY: export body unmapped"; return false; }
            rva = fRva; head = new byte[16];
            Array.Copy(pe, fOff, head, 0, 16); err = "";
            return true;
        }
        err = "E_NOT_FOUND: export " + name; return false;
    }

    // ReadTargetNtdllHead：只读打开目标 PID，定位 ntdll.dll 并读 base+rva 处 16 字节；
    // 不写目标内存、不改保护；权限不足返回 E_PERM，映像/页非法返回 E_VERIFY。
    public static bool ReadTargetNtdllHead(uint pid, long rva, out byte[] head, out string err) {
        head = new byte[16]; err = "";
        IntPtr h = OpenProcess(0x1010, false, pid); // 0x1010 = PROCESS_QUERY_INFORMATION | PROCESS_VM_READ
        if (h == IntPtr.Zero) { err = "E_PERM: OpenProcess denied"; return false; }
        try {
            uint needed; IntPtr[] mods = new IntPtr[256];
            if (!EnumProcessModulesEx(h, mods, (uint)(mods.Length * IntPtr.Size), out needed, 0x02)) {
                err = "E_VERIFY: EnumProcessModulesEx failed"; return false;
            }
            int count = (int)Math.Min(needed / (uint)IntPtr.Size, (uint)mods.Length);
            for (int i = 0; i < count; i++) {
                var sb = new StringBuilder(260);
                if (GetModuleFileNameExW(h, mods[i], sb, 260) == 0) continue;
                string p = sb.ToString();
                if (!p.EndsWith("\\ntdll.dll", StringComparison.OrdinalIgnoreCase)) continue;
                MODULEINFO mi;
                if (!GetModuleInformation(h, mods[i], out mi, (uint)Marshal.SizeOf(typeof(MODULEINFO)))) {
                    err = "E_VERIFY: GetModuleInformation failed"; return false;
                }
                if (rva < 0 || rva + 16 > mi.SizeOfImage) { err = "E_VERIFY: RVA outside ntdll"; return false; }
                MEMORY_BASIC_INFORMATION64 mbi;
                IntPtr addr = IntPtr.Add(mi.lpBaseOfDll, (int)rva);
                if (VirtualQueryEx(h, addr, out mbi, Marshal.SizeOf(typeof(MEMORY_BASIC_INFORMATION64))) == 0 ||
                    mbi.State != 0x1000 || (mbi.Protect & 0xF0) == 0) {
                    err = "E_VERIFY: export page not committed executable"; return false;
                }
                int read;
                if (!ReadProcessMemory(h, addr, head, head.Length, out read) || read != 16) {
                    err = "E_VERIFY: ReadProcessMemory short read"; return false;
                }
                return true;
            }
            err = "E_VERIFY: ntdll.dll not found in target"; return false;
        } finally { CloseHandle(h); }
    }
}
'@
}
```
条件：见卡头前提；`--target-pid` 非零时调用方须对该自有靶场进程具备 `PROCESS_QUERY_INFORMATION`(0x1000) 与 `PROCESS_VM_READ`(0x10)；磁盘 `ntdll.dll` 来自 System32。
检测/噪声：只读 `OpenProcess`/`ReadProcessMemory`/`VirtualQueryEx` 与磁盘读取，不改目标内存；Sysmon 10（`ProcessAccess`）可能记录 `GrantedAccess=0x1010`，属只读核验的可预期噪声，无 ETW 写入行为。

### 5. Provider 确认：`logman query providers` 与 `TdhEnumerateProviders` 回退

本段先以 `logman query providers` 枚举本机 provider 并确认 TI GUID 与自备 `<PROVIDER_GUID>`；`logman` 缺失时编译 `tdh.dll!TdhEnumerateProviders` 的只读枚举类回退（返回 `GUID|名称` 列表）。确认结果只记录存在性，不注册或修改 provider。

```powershell
# TI内核路径覆盖边界验证.ps1 第 5/14 段：Provider 确认与 TdhEnumerateProviders 回退
if (-not ('CskfEtwTdhNative' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

public static class CskfEtwTdhNative {
    // TDH_ENUMERATION_ENTRY（tdh.h）：12 字节，三个 uint32 依次为 GUID/名称相对结构基址的偏移与保留位。
    [StructLayout(LayoutKind.Sequential)]
    public struct ENUM_ENTRY { public uint ProviderIdOffset; public uint ProviderNameOffset; public uint Reserved; }
    // TdhEnumerateProviders：输入缓冲与长度引用，返回 ERROR_INSUFFICIENT_BUFFER(122) 时按回填长度重试。
    [DllImport("tdh.dll", SetLastError = true)]
    private static extern uint TdhEnumerateProviders(IntPtr buffer, ref uint bufferSize);

    // Enumerate：调用 TdhEnumerateProviders 并逐条解析 GUID 与 Unicode 名称，返回 "GUID|Name" 列表。
    public static List<string> Enumerate() {
        var result = new List<string>();
        uint size = 65536;
        IntPtr buf = Marshal.AllocHGlobal((int)size);
        try {
            uint rc = TdhEnumerateProviders(buf, ref size);
            if (rc == 122) {
                Marshal.FreeHGlobal(buf); buf = IntPtr.Zero;
                if (size == 0 || size > 16777216) return result;
                buf = Marshal.AllocHGlobal((int)size);
                rc = TdhEnumerateProviders(buf, ref size);
            }
            if (rc != 0) return result;
            uint count = (uint)Marshal.ReadInt32(buf, 0);
            int entrySize = Marshal.SizeOf(typeof(ENUM_ENTRY));
            for (uint i = 0; i < count; i++) {
                IntPtr e = IntPtr.Add(buf, 8 + (int)i * entrySize);
                int idOff = Marshal.ReadInt32(e, 0);
                int nameOff = Marshal.ReadInt32(e, 4);
                byte[] g = new byte[16];
                Marshal.Copy(IntPtr.Add(buf, idOff), g, 0, 16);
                string name = Marshal.PtrToStringUni(IntPtr.Add(buf, nameOff));
                result.Add(new Guid(g).ToString("D").ToUpperInvariant() + "|" + (name ?? ""));
            }
        } finally { if (buf != IntPtr.Zero) Marshal.FreeHGlobal(buf); }
        return result;
    }
}
'@
}

# Get-LabProviderInfo：确认 TI 与自备 provider 是否存在；输入为合并配置，输出含 ti/own/backend 的字典；
# 优先解析 logman query providers 文本，失败或无 logman 时用 TdhEnumerateProviders 回退，均不存在返回 E_NOT_FOUND。
function Get-LabProviderInfo {
    $ti = $script:TiProviderGuid
    $own = $script:CardCfg.provider_guid
    $backend = 'logman'
    $found = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
    $logman = Get-Command logman.exe -ErrorAction SilentlyContinue
    if ($null -ne $logman) {
        try {
            $out = & $logman.Source query providers 2>&1
            if ($LASTEXITCODE -ne 0) { throw 'logman query providers failed' }
            foreach ($line in $out) {
                # logman 行首为 provider 名称，GUID 以花括号包裹；提取花括号内容做精确匹配。
                if ($line -match '\{([0-9A-Fa-f-]{36})\}') {
                    [void]$found.Add($Matches[1].ToUpperInvariant())
                }
            }
            Write-CardLog -Level 'DEBUG' -EventName 'provider.logman' -Rc 0 -Msg 'logman query providers parsed'
        } catch {
            $backend = 'tdh'
            Write-CardLog -Level 'WARN' -EventName 'tool.fallback' -Rc 2 -Msg 'logman query failed, fallback to TdhEnumerateProviders'
        }
    } else {
        $backend = 'tdh'
        Write-CardLog -Level 'WARN' -EventName 'tool.fallback' -Rc 2 -Msg 'logman.exe absent, fallback to TdhEnumerateProviders'
    }
    if ($backend -eq 'tdh') {
        foreach ($row in [CskfEtwTdhNative]::Enumerate()) {
            $parts = $row.Split('|', 2)
            if ($parts.Count -ge 1) { [void]$found.Add($parts[0]) }
        }
    }
    $tiFound = $found.Contains($ti)
    $ownFound = $found.Contains($own)
    Write-CardLog -Level 'INFO' -EventName 'provider.confirmed' -Rc 0 `
        -Msg ("provider confirmed: ti=$([int]$tiFound) own=$([int]$ownFound) via=$backend")
    if (-not $tiFound) {
        Write-CardLog -Level 'WARN' -EventName 'provider.missing' -Rc 1 -Msg ("TI provider absent or not enumerable: " + $ti)
    }
    if (-not $ownFound) {
        throw ('E_NOT_FOUND: own provider not registered: ' + $own)
    }
    # 记录实际采集后端，供 finally 清理时选择 logman stop 或 xperf -stop。
    $script:Result.tool_backend = $backend
    return @{ ti = $tiFound; own = $ownFound; backend = $backend }
}
```
条件：见卡头前提；自备 `<PROVIDER_GUID>` 须在靶场机器上预先注册（例如由自有测试程序 `EventRegister` 或清单安装），TI provider 存在性依赖 Windows 版本与枚举权限。
检测/噪声：`logman query providers` 与 `TdhEnumerateProviders` 为只读枚举，不启停会话；`tool.fallback`（WARN）与 `provider.missing`（WARN）提示采集工具退化，无文件写入；`provider.confirmed` 只记布尔存在性与后端名。

### 6. 靶场补丁状态的只读核验

本段按 `EtwEventWrite`/`EtwEventWriteFull` 的磁盘 PE 导出 RVA 与 `<TARGET_PID>` 进程内入口字节做只读比对，确认外部靶场进程是否处于用户态补丁态。只区分「与磁盘一致」与「与磁盘不一致/匹配常见返回桩」，不区分本卡补丁、EDR 钩子或第三方补丁，也不对目标进程执行任何写操作。

```powershell
# TI内核路径覆盖边界验证.ps1 第 6/14 段：靶场补丁状态只读核验
# Test-StubPrefix：检查入口字节是否匹配常见 x64 返回桩；输入 16 字节数组，返回布尔值。
# 覆盖 31 C0 C3 / 33 C0 C3（xor eax,eax; ret）、B8 01 00 00 00 C3（mov eax,1; ret）、
# B8 05 00 00 00 C3（mov eax,ERROR_ACCESS_DENIED; ret）与 C3（ret），仅作状态提示，不作绕过判定。
function Test-StubPrefix {
    param([byte[]]$Bytes)
    if ($null -eq $Bytes -or $Bytes.Length -lt 3) { return $false }
    $b = [BitConverter]::ToString($Bytes, 0, 6)
    return ($b -like '31 C0 C3*' -or $b -like '33 C0 C3*' -or $b -like 'B8 01 00 00 00 C3*' -or
            $b -like 'B8 05 00 00 00 C3*' -or $b -like 'C3*')
}

# Assert-TargetPatchState：只读核验 <TARGET_PID> 的 ntdll 用户态出口状态；
# 输入为空时说明由脚本自建 Worker 负责补丁，返回 $false；指定 PID 时返回是否检测到补丁/钩子。
function Assert-TargetPatchState {
    $pidVal = $script:CardCfg.target_pid
    if ($pidVal -le 0) {
        Write-CardLog -Level 'INFO' -EventName 'patch.state' -Rc 0 -Msg 'target_pid=0: worker-managed patch mode'
        return $false
    }
    $sysDir = [Environment]::GetFolderPath('System')
    $ntdllPath = Join-Path $sysDir 'ntdll.dll'
    $detected = $false
    $checked = 0
    foreach ($exportName in @('EtwEventWrite', 'EtwEventWriteFull')) {
        $rva = [long]0; $diskHead = $null; $err = ''
        if (-not [CskfEtwInspectNative]::GetDiskExportInfo($ntdllPath, $exportName, [ref]$rva, [ref]$diskHead, [ref]$err)) {
            if ($exportName -eq 'EtwEventWriteFull') {
                Write-CardLog -Level 'WARN' -EventName 'export.absent' -Rc 1 -Msg ('ntdll export absent: ' + $exportName)
                continue
            }
            throw ('E_VERIFY: ' + $err)
        }
        $memHead = $null
        if (-not [CskfEtwInspectNative]::ReadTargetNtdllHead([uint32]$pidVal, $rva, [ref]$memHead, [ref]$err)) {
            throw ('E_PERM: ' + $err)
        }
        $diskHex = [BitConverter]::ToString($diskHead, 0, 6)
        $memHex = [BitConverter]::ToString($memHead, 0, 6)
        $same = ($diskHex -eq $memHex)
        $stub = Test-StubPrefix -Bytes $memHead
        if (-not $same) { $detected = $true }
        $checked++
        Write-CardLog -Level 'INFO' -EventName 'patch.checked' -Rc 0 `
            -Msg ("export=$exportName rva=0x$($rva.ToString('X8')) disk=$diskHex mem=$memHex stub=$([int]$stub) same=$([int]$same)") `
            -Bytes $memHead.Length
    }
    if ($checked -eq 0) { throw 'E_VERIFY: no EtwEventWrite export resolved' }
    if (-not $detected) {
        Write-CardLog -Level 'WARN' -EventName 'patch.state' -Rc 1 `
            -Msg 'target ntdll matches disk: expected patched lab process; use --skip-patch only for baseline'
    } else {
        # 字节差异只能说明入口被改写，无法归因；此处明确标注 patched_or_hooked 而非「已绕过」。
        Write-CardLog -Level 'INFO' -EventName 'patch.state' -Rc 0 -Msg 'target state=patched_or_hooked (byte diff only; attribution unverified)'
    }
    $script:Result.patch_verified = $detected
    return $detected
}
```
条件：见卡头前提；`<TARGET_PID>` 非零时须为已打补丁的自有靶场进程，且调用方具备 `PROCESS_QUERY_INFORMATION | PROCESS_VM_READ`；磁盘 `ntdll.dll` 与进程位数须同为 x64。
检测/噪声：只读 `OpenProcess`/`ReadProcessMemory`/`VirtualQueryEx`，`patch.checked` 记导出 RVA 与前后 6 字节十六进制，不含真实地址或密钥；`Sysmon 10` 可能记录 `GrantedAccess=0x1010` 的只读进程访问，无 ETW 会话改动。

### 7. ETW 会话启停与 `wpr`/`xperf` 回退

本段负责 `<LAB_SESSION>_baseline` 与 `<LAB_SESSION>_patched` 两轮会话的创建、TI provider 追加启用与停止落盘。TI provider 启用失败只降级为「用户态对照」并记 WARN，不中断采集；`logman` 缺失时使用 `xperf -start/-stop` 与 `-f` 落盘，`wpr` 作为无 `xperf` 时的文档化替代路径。

```powershell
# TI内核路径覆盖边界验证.ps1 第 7/14 段：ETW 会话启停与 wpr/xperf 回退
# Get-PhaseEtlPath：由 <ETL_OUT> 与阶段名生成轮次落盘路径；输入为基路径与 baseline/patched，
# 输出绝对路径并确保父目录存在；路径越界或创建失败按 E_ARG/E_PERM 抛出。
function Get-PhaseEtlPath {
    param([string]$Phase)
    $base = $script:CardCfg.etl_out
    if ($base -like '*.etl') { $base = $base.Substring(0, $base.Length - 4) }
    $full = [System.IO.Path]::GetFullPath("$base.$Phase.etl")
    $dir = [System.IO.Path]::GetDirectoryName($full)
    if (-not (Test-Path -LiteralPath $dir)) {
        try { New-Item -ItemType Directory -Path $dir -Force | Out-Null } catch {
            throw 'E_PERM: cannot create ETL output directory'
        }
    }
    if (-not $script:OwnedPaths.Contains($full)) { $script:OwnedPaths.Add($full) }
    return $full
}

# New-LabTraceSession：创建单轮 -ets 会话并追加启用 TI provider；输入阶段名与 providerInfo，
# 输出 @{ session; etl; ti_enabled }；TI 启用被拒时降级并记 WARN，普通会话失败按 E_PERM/E_INTERNAL 抛出。
function New-LabTraceSession {
    param([string]$Phase, [hashtable]$ProviderInfo)
    $session = $script:CardCfg.lab_session + '_' + $Phase
    $etl = Get-PhaseEtlPath -Phase $Phase
    $ownGuid = $script:CardCfg.provider_guid
    $backend = $ProviderInfo.backend
    if ($backend -eq 'logman') {
        # -p <PROVIDER_GUID> 启用自备 provider，-o 指定落盘，-ets 表示仅活在当前启动状态。
        & logman.exe create trace $session -p $ownGuid -o $etl -ets 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw ('E_PERM: logman create trace failed rc=' + $LASTEXITCODE)
        }
        $script:OwnedSessions.Add($session)
        Write-CardLog -Level 'INFO' -EventName 'session.created' -Rc 0 -Msg ("session=$session provider=$ownGuid backend=logman")
        if (-not $script:CardCfg.no_ti -and $ProviderInfo.ti) {
            # TI provider 需 Anti-Malware PPL/ELAM 级句柄；被拒时保留用户态会话并标注覆盖限制。
            & logman.exe update trace $session -p $script:TiProviderGuid -ets 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) {
                $script:Result.ti_enabled = $true
            } else {
                Write-CardLog -Level 'WARN' -EventName 'ti.enable.denied' -Rc 4 `
                    -Msg ("TI provider enable failed rc=$LASTEXITCODE; user-mode-only comparison retained")
            }
        }
        & logman.exe query $session -ets 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'E_INTERNAL: created session not visible via logman query -ets' }
    } else {
        # xperf 回退：-start 带 -f 指定落盘；多次 -start -on 可追加 provider 到同一会话。
        $xperf = Get-Command xperf.exe -ErrorAction SilentlyContinue
        if ($null -eq $xperf) { throw 'E_NOT_FOUND: neither logman nor xperf available (wpr requires a WPR profile)' }
        & $xperf.Source -start $session -on $ownGuid -f $etl 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw ('E_PERM: xperf -start failed rc=' + $LASTEXITCODE) }
        $script:OwnedSessions.Add($session)
        Write-CardLog -Level 'INFO' -EventName 'session.created' -Rc 0 -Msg ("session=$session provider=$ownGuid backend=xperf")
        if (-not $script:CardCfg.no_ti -and $ProviderInfo.ti) {
            & $xperf.Source -start $session -on $script:TiProviderGuid 2>&1 | Out-Null
            if ($LASTEXITCODE -eq 0) { $script:Result.ti_enabled = $true } else {
                Write-CardLog -Level 'WARN' -EventName 'ti.enable.denied' -Rc 4 `
                    -Msg ("TI provider enable failed rc=$LASTEXITCODE via xperf; user-mode-only comparison retained")
            }
        }
    }
    Write-CardLog -Level 'INFO' -EventName 'session.started' -Rc 0 `
        -Msg ("session started: name=$session ti=$([int]$script:Result.ti_enabled) backend=$backend")
    return @{ session = $session; etl = $etl; ti_enabled = $script:Result.ti_enabled }
}

# Stop-LabTraceSession：停止并落盘单轮会话；输入会话句柄字典，输出耗时毫秒；
# 停会话失败记 ERROR 并抛 E_INTERNAL，由 finally 再次尝试清理，避免残留 -ets 会话。
function Stop-LabTraceSession {
    param([hashtable]$SessionInfo)
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $session = $SessionInfo.session
    if ($SessionInfo.backend -eq 'logman') {
        & logman.exe stop $session -ets 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw ('E_INTERNAL: logman stop failed rc=' + $LASTEXITCODE) }
    } else {
        & xperf.exe -stop $session -d $SessionInfo.etl 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw ('E_INTERNAL: xperf -stop failed rc=' + $LASTEXITCODE) }
    }
    $sw.Stop()
    $script:OwnedSessions.Remove($session) | Out-Null
    Write-CardLog -Level 'INFO' -EventName 'session.stopped' -Rc 0 `
        -Msg ("session stopped: name=$session") -DurationMs ([int]$sw.ElapsedMilliseconds)
    return [int]$sw.ElapsedMilliseconds
}
```
条件：见卡头前提；需管理员权限启停 `-ets` 会话；`<LAB_SESSION>` 不得与系统既有会话重名；`xperf` 回退需 Windows Performance Toolkit 已安装，`wpr` 路径在收尾章节给出命令供手工采集。
检测/噪声：`logman create/update/stop -ets` 与 `xperf -start/-stop` 产生会话生命周期事件（内核 ETW 会话管理视角与安全日志 4688/脚本块日志命令行），属本卡预期的采集噪声；`ti.enable.denied`（WARN）记录权限受限而不伪造内核 TI 结论。

### 8. 自有 Worker 的 C# P/Invoke 辅助类

本段编译 Worker 侧辅助类 `CskfEtwWorkerNative`，提供自有进程 `ntdll` 出口字节的可逆改写与自备 provider 的事件触发。所有改写仅作用于当前 Worker 进程内存，先 `VirtualQuery` 校验 `MEM_IMAGE` 可执行页、保存原字节、改保护后写入并 `FlushInstructionCache`，恢复时按原字节写回并还原基线保护。

```powershell
# TI内核路径覆盖边界验证.ps1 第 8/14 段：自有 Worker 的 C# P/Invoke 辅助类
if (-not ('CskfEtwWorkerNative' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

public static class CskfEtwWorkerNative {
    // MBI64 独立声明，使本 Add-Type 不依赖第 4 段动态程序集的类型引用；偏移同 x64 MEMORY_BASIC_INFORMATION。
    [StructLayout(LayoutKind.Explicit, Size = 56)]
    public struct MBI64 {
        [FieldOffset(32)] public ulong RegionSize;
        [FieldOffset(40)] public uint State;
        [FieldOffset(44)] public uint Protect;
        [FieldOffset(48)] public uint Type;
    }
    // EVENT_DESCRIPTOR（evntprov.h）：16 字节，描述自备 provider 事件的 Id/Level/Keyword 等固定字段。
    [StructLayout(LayoutKind.Sequential)]
    public struct EVENT_DESCRIPTOR {
        public ushort Id; public byte Version; public byte Channel; public byte Level;
        public byte Opcode; public ushort Task; public ulong Keyword;
    }
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern IntPtr GetModuleHandleW(string name);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr GetProcAddress(IntPtr hModule, string name);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool VirtualQuery(IntPtr addr, out MBI64 mbi, int size);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool VirtualProtect(IntPtr addr, UIntPtr size, uint newProtect, out uint oldProtect);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool FlushInstructionCache(IntPtr hProcess, IntPtr addr, UIntPtr size);
    [DllImport("kernel32.dll")]
    public static extern IntPtr GetCurrentProcess();
    [DllImport("advapi32.dll", SetLastError = true)]
    public static extern int EventRegister(ref Guid providerId, IntPtr callback, IntPtr context, out ulong regHandle);
    [DllImport("advapi32.dll", SetLastError = true)]
    public static extern int EventWrite(ulong regHandle, ref EVENT_DESCRIPTOR desc, uint count, IntPtr userData);
    [DllImport("advapi32.dll", SetLastError = true)]
    public static extern int EventUnregister(ulong regHandle);

    // ResolveLoadedExport：由磁盘 PE 导出 RVA + 当前进程 ntdll 基址计算导出地址并校验页属性；
    // 输入 DLL 名与 RVA，输出绝对地址与基线保护，失败时 err 写短码原因。
    public static bool ResolveLoadedExport(string dllName, long rva, out IntPtr addr, out uint baseline, out string err) {
        addr = IntPtr.Zero; baseline = 0;
        IntPtr mod = GetModuleHandleW(dllName);
        if (mod == IntPtr.Zero) { err = "E_VERIFY: module not loaded"; return false; }
        addr = IntPtr.Add(mod, (int)rva);
        MBI64 mbi;
        int mbiSize = Marshal.SizeOf(typeof(MBI64));
        if (VirtualQuery(addr, out mbi, mbiSize) != mbiSize || mbi.State != 0x1000 ||
            mbi.Type != 0x1000000 || (mbi.Protect & 0xF0) == 0) {
            err = "E_VERIFY: export page not committed MEM_IMAGE executable"; return false;
        }
        baseline = mbi.Protect; err = ""; return true;
    }

    // PatchOrRestore：把 stub（或原字节 original）写入指定导出入口，按基线保护还原并刷指令缓存；
    // 输入绝对地址、基线保护、目标字节数组，成功时输出写入前的首字节（供恢复使用）。
    public static bool PatchOrRestore(IntPtr addr, uint baseline, byte[] bytes, out byte[] before, out string err) {
        before = new byte[bytes.Length]; err = "";
        Marshal.Copy(addr, before, 0, bytes.Length);
        uint oldProt;
        // PAGE_EXECUTE_READWRITE=0x40：仅当前进程当前页短暂可写，随后按 VirtualQuery 基线还原。
        if (!VirtualProtect(addr, (UIntPtr)(uint)bytes.Length, 0x40, out oldProt)) {
            err = "E_PERM: VirtualProtect RWX denied"; return false;
        }
        try {
            Marshal.Copy(bytes, 0, addr, bytes.Length);
            FlushInstructionCache(GetCurrentProcess(), addr, (UIntPtr)(uint)bytes.Length);
        } finally {
            uint tmp;
            // 即使写字节抛异常也按基线恢复页保护，避免留下 RWX 页。
            VirtualProtect(addr, (UIntPtr)(uint)bytes.Length, baseline, out tmp);
        }
        byte[] check = new byte[bytes.Length];
        Marshal.Copy(addr, check, 0, bytes.Length);
        for (int i = 0; i < bytes.Length; i++) {
            if (check[i] != bytes[i]) { err = "E_VERIFY: stub readback mismatch"; return false; }
        }
        return true;
    }

    // WriteProviderEvent：用自备 provider 句柄写一条无载荷事件（Level=2/Informational，Keyword=0x1）；
    // 输入 RegHandle 与事件 Id，返回 Win32 错误码；无会话监听时也返回 0，不能据此判定事件已落盘。
    public static int WriteProviderEvent(ulong regHandle, ushort eventId) {
        EVENT_DESCRIPTOR d = new EVENT_DESCRIPTOR();
        d.Id = eventId; d.Version = 0; d.Channel = 0; d.Level = 2;
        d.Opcode = 0; d.Task = 0; d.Keyword = 0x1UL;
        return EventWrite(regHandle, ref d, 0, IntPtr.Zero);
    }
}
'@
}
```
条件：见卡头前提；本段仅在自有 Worker 进程中执行，需 `ntdll.dll` 位于 System32 且导出页为 `MEM_IMAGE` 可执行；`MBI64` 与第 4 段结构独立声明以避免跨 `Add-Type` 动态程序集引用。
检测/噪声：`VirtualProtect` 对 `ntdll` `.text` 页的 RWX 翻转与回退、`FlushInstructionCache` 是本卡预期的用户态自改页遥测（ETW-TI `NtProtectVirtualMemory` 与内存完整性扫描可见）；Provider 事件计数由外部会话验证，本段不写 `.etl`。

### 9. 自备 Provider 触发与用户态补丁应用/恢复

本段在自有 Worker 中解析 `EtwEventWrite`、`EtwEventWriteFull` 的 RVA，保存原首字节后写入返回桩，注册自备 `<PROVIDER_GUID>` 并在各受控动作前后触发事件；`finally` 先恢复原字节再注销 provider，保证补丁只存在于单次 Worker 生命周期内。

```powershell
# TI内核路径覆盖边界验证.ps1 第 9/14 段：自备 Provider 触发与用户态补丁应用/恢复
# Invoke-WorkerPatchSetup：在自有进程应用 EtwEventWrite/EtwEventWriteFull 返回桩并注册自备 provider；
# 输入为保存补丁状态的字典，输出 @{ reg_handle; patched_exports }；任一导出解析失败按 E_VERIFY 抛出。
function Invoke-WorkerPatchSetup {
    param([hashtable]$PatchState)
    $sysDir = [Environment]::GetFolderPath('System')
    $ntdllPath = Join-Path $sysDir 'ntdll.dll'
    $targets = @(
        @{ name = 'EtwEventWrite';     stub = [byte[]](0x31, 0xC0, 0xC3) },
        @{ name = 'EtwEventWriteFull'; stub = [byte[]](0x31, 0xC0, 0xC3) }
    )
    $origByExport = @{}
    foreach ($t in $targets) {
        $rva = [long]0; $diskHead = $null; $err = ''
        if (-not [CskfEtwInspectNative]::GetDiskExportInfo($ntdllPath, $t.name, [ref]$rva, [ref]$diskHead, [ref]$err)) {
            if ($t.name -eq 'EtwEventWriteFull') {
                # EtwEventWriteFull 非所有 Windows 构建的公开导出；缺失时保留 EtwEventWrite 单路径对照。
                Write-CardLog -Level 'WARN' -EventName 'export.absent' -Rc 1 -Msg 'EtwEventWriteFull export absent on this build'
                continue
            }
            throw ('E_VERIFY: ' + $err)
        }
        $addr = [IntPtr]::Zero; $baseline = [uint32]0
        if (-not [CskfEtwWorkerNative]::ResolveLoadedExport('ntdll.dll', $rva, [ref]$addr, [ref]$baseline, [ref]$err)) {
            throw ('E_VERIFY: ' + $err)
        }
        $before = $null
        if (-not [CskfEtwWorkerNative]::PatchOrRestore($addr, $baseline, $t.stub, [ref]$before, [ref]$err)) {
            throw ($err + ': ' + $t.name)
        }
        $origByExport[$t.name] = @{ addr = $addr; baseline = $baseline; orig = $before }
        Write-CardLog -Level 'INFO' -EventName 'worker.patch' -Rc 0 `
            -Msg ("applied stub on $($t.name): rva=0x$($rva.ToString('X8')) restore_bytes=$($before.Length)") `
            -Bytes $t.stub.Length
    }
    if ($origByExport.Count -eq 0) { throw 'E_VERIFY: no user-mode ETW export patched' }
    $PatchState.exports = $origByExport
    $guid = [Guid]::Parse($script:CardCfg.provider_guid)
    $handle = [uint64]0
    # EventRegister 按自备 provider GUID 注册当前进程句柄；失败按 E_VERIFY 退出并触发恢复。
    $rc = [CskfEtwWorkerNative]::EventRegister([ref]$guid, [IntPtr]::Zero, [IntPtr]::Zero, [ref]$handle)
    if ($rc -ne 0) { throw ('E_VERIFY: EventRegister failed rc=' + $rc) }
    Write-CardLog -Level 'INFO' -EventName 'worker.trigger' -Rc 0 -Msg 'lab provider registered and baseline event emitted'
    $evtRc = [CskfEtwWorkerNative]::WriteProviderEvent($handle, 1)
    if ($evtRc -ne 0) { Write-CardLog -Level 'WARN' -EventName 'worker.trigger' -Rc 2 -Msg ('EventWrite rc=' + $evtRc) }
    return @{ reg_handle = $handle; patched_exports = $origByExport.Count }
}

# Restore-WorkerPatch：按保存的原字节恢复所有已改导出并注销 provider；输入补丁状态字典；
# 恢复失败不抛新异常以免掩盖主流程错误，而是记 ERROR 日志，最终兜底为终止自有 Worker 进程。
function Restore-WorkerPatch {
    param([hashtable]$PatchState)
    if ($PatchState.ContainsKey('reg_handle') -and $PatchState.reg_handle -ne 0) {
        $rc = [CskfEtwWorkerNative]::EventUnregister([uint64]$PatchState.reg_handle)
        Write-CardLog -Level 'DEBUG' -EventName 'worker.exit' -Rc 0 -Msg ('provider unregistered rc=' + $rc)
        $PatchState.reg_handle = [uint64]0
    }
    if (-not $PatchState.ContainsKey('exports')) { return }
    foreach ($entry in $PatchState.exports.GetEnumerator()) {
        $v = $entry.Value
        $before = $null; $err = ''
        $ok = [CskfEtwWorkerNative]::PatchOrRestore($v.addr, $v.baseline, $v.orig, [ref]$before, [ref]$err)
        if ($ok) {
            Write-CardLog -Level 'INFO' -EventName 'worker.patch' -Rc 0 -Msg ("original bytes restored: " + $entry.Key)
        } else {
            Write-CardLog -Level 'ERROR' -EventName 'worker.exit' -Rc 3 -Msg ("restore failed: " + $entry.Key + ' ' + $err)
        }
    }
}
```
条件：见卡头前提；`--skip-patch` 时调用方跳过本段，只用于对照「未打补丁」；`EventRegister` 要求 `<PROVIDER_GUID>` 已在本机清单中注册。
检测/噪声：`ntdll` `.text` 页保护翻转与入口字节变化可被内存完整性检查与 ETW-TI `NtProtectVirtualMemory` 观测；自备 provider 事件在未打补丁轮次应能在会话中计数，在补丁轮次应断档；`worker.patch` 只记导出名与长度，不记桩内容以外的真实地址。

### 10. 受控动作执行：写文件、分配内存与对自备子进程注入

本段编译动作辅助类 `CskfEtwActionNative` 并由 `Invoke-ControlledActions` 按 `--action` 选择三类隔离靶场动作。跨进程注入只针对本脚本自启的 `CREATE_SUSPENDED` 子进程，写入 `31 C9 C3`（`xor ecx,ecx; ret`）无功能短桩，释放远程页后恢复子进程主线程；不接触任何第三方进程。

```powershell
# TI内核路径覆盖边界验证.ps1 第 10/14 段：受控动作执行（写文件、分配内存、对自备子进程注入）
if (-not ('CskfEtwActionNative' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Text;

public static class CskfEtwActionNative {
    // STARTUPINFO / PROCESS_INFORMATION：CreateProcessW 的标准结构体，仅使用 cb 与进程/线程句柄字段。
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct STARTUPINFO {
        public uint cb; public IntPtr lpReserved; public IntPtr lpDesktop; public IntPtr lpTitle;
        public uint dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags;
        public ushort wShowWindow, cbReserved2; public IntPtr lpReserved2;
        public IntPtr hStdInput, hStdOutput, hStdError;
    }
    [StructLayout(LayoutKind.Sequential)]
    public struct PROCESS_INFORMATION {
        public IntPtr hProcess; public IntPtr hThread; public uint dwProcessId; public uint dwThreadId;
    }
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern IntPtr CreateFileW(string path, uint access, uint share, IntPtr sec, uint disp, uint flags, IntPtr tmpl);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool WriteFile(IntPtr h, byte[] buf, uint len, out uint written, IntPtr overlapped);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool CloseHandle(IntPtr h);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr VirtualAlloc(IntPtr addr, UIntPtr size, uint type, uint protect);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool VirtualFree(IntPtr addr, UIntPtr size, uint freeType);
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    public static extern bool CreateProcessW(string app, StringBuilder cmd, IntPtr procSec, IntPtr threadSec,
        bool inherit, uint flags, IntPtr env, string cwd, ref STARTUPINFO si, out PROCESS_INFORMATION pi);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr OpenProcess(uint access, bool inherit, uint pid);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr VirtualAllocEx(IntPtr h, IntPtr addr, UIntPtr size, uint type, uint protect);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool WriteProcessMemory(IntPtr h, IntPtr addr, byte[] buf, UIntPtr size, out UIntPtr written);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern IntPtr CreateRemoteThread(IntPtr h, IntPtr sec, UIntPtr stack, IntPtr start,
        IntPtr param, uint flags, out uint tid);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern uint WaitForSingleObject(IntPtr h, uint ms);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool GetExitCodeThread(IntPtr h, out uint code);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern bool VirtualFreeEx(IntPtr h, IntPtr addr, UIntPtr size, uint freeType);
    [DllImport("kernel32.dll", SetLastError = true)]
    public static extern uint ResumeThread(IntPtr h);

    // WriteLabFile：在临时靶场目录写固定标记字节；输入路径与 UTF-8 文本，失败时 err 记录错误码。
    public static bool WriteLabFile(string path, string text, out string err) {
        err = "";
        IntPtr h = CreateFileW(path, 0x40000000, 0, IntPtr.Zero, 2, 0x80, IntPtr.Zero); // GENERIC_WRITE, CREATE_ALWAYS
        if (h == IntPtr.Zero || h == new IntPtr(-1)) { err = "E_PERM: CreateFileW failed"; return false; }
        try {
            byte[] data = Encoding.UTF8.GetBytes(text);
            uint written;
            if (!WriteFile(h, data, (uint)data.Length, out written, IntPtr.Zero) || written != data.Length) {
                err = "E_INTERNAL: WriteFile short"; return false;
            }
            return true;
        } finally { CloseHandle(h); }
    }

    // InjectOwnChild：仅对自启的 CREATE_SUSPENDED 子进程写无功能短桩并创建远程线程；
    // 输入子进程命令行与短桩，输出子进程 PID/远程线程退出码；失败时 err 记录短码，绝不换目标。
    public static bool InjectOwnChild(string cmdLine, byte[] stub, out uint pid, out uint exitCode, out string err) {
        pid = 0; exitCode = 0xFFFFFFFF; err = "";
        STARTUPINFO si = new STARTUPINFO(); si.cb = (uint)Marshal.SizeOf(typeof(STARTUPINFO));
        PROCESS_INFORMATION pi;
        // CREATE_SUSPENDED=0x4：让子进程主线程暂停，先完成短桩注入再 ResumeThread。
        // StringBuilder 提供可写命令行缓冲，符合 CreateProcessW 对 lpCommandLine 可写的要求。
        if (!CreateProcessW(null, new StringBuilder(cmdLine), IntPtr.Zero, IntPtr.Zero, false, 0x4, IntPtr.Zero, null, ref si, out pi)) {
            err = "E_INTERNAL: CreateProcessW failed"; return false;
        }
        pid = pi.dwProcessId;
        IntPtr hProc = OpenProcess(0x0028, false, pid); // PROCESS_VM_WRITE(0x20) | PROCESS_VM_OPERATION(0x8)
        IntPtr hThread = IntPtr.Zero, remote = IntPtr.Zero;
        try {
            if (hProc == IntPtr.Zero) { err = "E_PERM: OpenProcess child denied"; return false; }
            remote = VirtualAllocEx(hProc, IntPtr.Zero, (UIntPtr)(uint)stub.Length, 0x1000 | 0x2000, 0x40);
            if (remote == IntPtr.Zero) { err = "E_PERM: VirtualAllocEx denied"; return false; }
            UIntPtr written;
            if (!WriteProcessMemory(hProc, remote, stub, (UIntPtr)(uint)stub.Length, out written) ||
                written.ToUInt64() != (ulong)stub.Length) { err = "E_VERIFY: WriteProcessMemory short"; return false; }
            uint tid;
            hThread = CreateRemoteThread(hProc, IntPtr.Zero, UIntPtr.Zero, remote, IntPtr.Zero, 0, out tid);
            if (hThread == IntPtr.Zero) { err = "E_PERM: CreateRemoteThread denied"; return false; }
            if (WaitForSingleObject(hThread, 5000) != 0 || !GetExitCodeThread(hThread, out exitCode)) {
                err = "E_TIMEOUT: remote thread wait failed"; return false;
            }
            VirtualFreeEx(hProc, remote, UIntPtr.Zero, 0x8000); remote = IntPtr.Zero;
            ResumeThread(pi.hThread); // 恢复子进程主线程，使其执行 ChildNoop 并自行退出。
            return true;
        } finally {
            if (remote != IntPtr.Zero) VirtualFreeEx(hProc, remote, UIntPtr.Zero, 0x8000);
            if (hThread != IntPtr.Zero) CloseHandle(hThread);
            if (hProc != IntPtr.Zero) CloseHandle(hProc);
            CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        }
    }
}
'@
}

# Invoke-ControlledActions：按 --action 执行写文件/分配内存/自备子进程注入，输出本次动作摘要字典；
# 输入为 Worker 动作名与补丁状态（用于触发自备 provider 事件），异常按 E_PERM/E_INTERNAL 抛出。
function Invoke-ControlledActions {
    param([string]$SelectedAction, [hashtable]$PatchState)
    $labDir = Join-Path ([IO.Path]::GetTempPath()) ('cskf-lab-etwti-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $labDir -Force | Out-Null
    if (-not $script:OwnedPaths.Contains($labDir)) { $script:OwnedPaths.Add($labDir) }
    $summary = @{ write_file = 0; alloc_mem = 0; inject_child = 0; child_pid = 0; thread_exit = -1 }
    try {
        if ($SelectedAction -in @('All', 'WriteFile')) {
            $marker = Join-Path $labDir 'lab-marker.txt'
            $err = ''
            if (-not [CskfEtwActionNative]::WriteLabFile($marker, 'cskf-lab-etwti-test', [ref]$err)) { throw $err }
            $summary.write_file = 1
        }
        if ($SelectedAction -in @('All', 'AllocMem')) {
            # PAGE_READWRITE(0x04) | MEM_COMMIT|MEM_RESERVE(0x3000)，仅 4 KiB 测试页，写完回读并立即释放。
            $mem = [CskfEtwActionNative]::VirtualAlloc([IntPtr]::Zero, [UIntPtr]4096, 0x3000, 0x04)
            if ($mem -eq [IntPtr]::Zero) { throw 'E_PERM: VirtualAlloc denied' }
            try { [Runtime.InteropServices.Marshal]::Copy([byte[]](1, 2, 3, 4), 0, $mem, 4) }
            finally { [void][CskfEtwActionNative]::VirtualFree($mem, [UIntPtr]::Zero, 0x8000) }
            $summary.alloc_mem = 4096
        }
        if ($SelectedAction -in @('All', 'InjectChild')) {
            $exe = if ($PSVersionTable.PSEdition -eq 'Core') { 'pwsh.exe' } else { 'powershell.exe' }
            $scriptPath = [IO.Path]::GetFullPath($PSCommandPath)
            # 子进程继承同一 provider GUID 与日志级别，保证自备 provider 注册名与会话过滤一致。
            $childCmd = "`"$exe`" -NoProfile -ExecutionPolicy Bypass -File `"$scriptPath`" --mode Worker --action ChildNoop --log-level $($script:CardCfg.log_level) --provider-guid $($script:CardCfg.provider_guid)"
            $childPid = [uint32]0; $exit = [uint32]0; $err = ''
            # 31 C9 C3 = xor ecx,ecx; ret：无功能 3 字节短桩，返回 0，不含真实载荷。
            if (-not [CskfEtwActionNative]::InjectOwnChild($childCmd, [byte[]](0x31, 0xC9, 0xC3), [ref]$childPid, [ref]$exit, [ref]$err)) {
                throw $err
            }
            $summary.inject_child = 1; $summary.child_pid = [int]$childPid; $summary.thread_exit = [int]$exit
        }
        if ($PatchState.ContainsKey('reg_handle') -and $PatchState.reg_handle -ne 0) {
            [void][CskfEtwWorkerNative]::WriteProviderEvent([uint64]$PatchState.reg_handle, 2)
        }
        Write-CardLog -Level 'INFO' -EventName 'worker.action' -Rc 0 -Msg `
            ("controlled actions done: write=$($summary.write_file) alloc=$($summary.alloc_mem) inject=$($summary.inject_child)") `
            -Bytes $summary.alloc_mem
        return $summary
    } finally {
        if (-not $script:CardCfg.keep -and (Test-Path -LiteralPath $labDir)) {
            Remove-Item -LiteralPath $labDir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}
```
条件：见卡头前提；`InjectChild` 仅对本脚本自启的子进程执行短桩注入；`--action ChildNoop` 是子进程空操作分支，不调用任何 Win32 内存或注入 API。
检测/噪声：写文件可见 `Microsoft-Windows-Kernel-File`/Sysmon 11，内存分配可见 `VirtualAlloc`/ETW-TI `NtAllocateVirtualMemory`，子进程注入可见 Sysmon 8（`CreateRemoteThread`）、10（`ProcessAccess`，`GrantedAccess=0x28`）与 ETW-TI `NtWriteVirtualMemory`/`NtCreateThreadEx`；`worker.action` 只记字节数与计数，不记子进程真实路径之外的敏感信息。

### 11. ETL 导出与事件计数统计

本段调用 `tracerpt <ETL_OUT> -o <CSV_OUT> -summary <SUMMARY_OUT> -y` 导出事件与统计，再用 `Import-Csv` 按 `Provider Guid` 精确分组统计自备 provider 与 TI provider 事件数，并按关键字归并写文件/内存分配/跨进程注入三类动作。事件名与 Task 编号随 Windows 构建变化，故用大小写不敏感的子串匹配而非固定事件 ID。

```powershell
# TI内核路径覆盖边界验证.ps1 第 11/14 段：ETL 导出与事件计数统计
# Export-LabEtl：把单轮 ETL 导出为 CSV 与摘要；输入轮次 ETL 路径与会话后端，
# 输出 @{ csv; summary }；tracerpt 缺失时尝试 xperf -i -a dumper，失败按 E_INTERNAL 抛出。
function Export-LabEtl {
    param([string]$EtlPath, [string]$Backend)
    if (-not (Test-Path -LiteralPath $EtlPath -PathType Leaf)) {
        throw ('E_INTERNAL: ETL file missing: ' + [IO.Path]::GetFileName($EtlPath))
    }
    $csv = [IO.Path]::ChangeExtension($EtlPath, '.csv')
    $summary = [IO.Path]::ChangeExtension($EtlPath, '.summary.txt')
    foreach ($p in @($csv, $summary)) { if (-not $script:OwnedPaths.Contains($p)) { $script:OwnedPaths.Add($p) } }
    $tracerpt = Get-Command tracerpt.exe -ErrorAction SilentlyContinue
    if ($null -ne $tracerpt) {
        & $tracerpt.Source $EtlPath -o $csv -summary $summary -y 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw ('E_INTERNAL: tracerpt failed rc=' + $LASTEXITCODE) }
    } elseif ($Backend -eq 'xperf') {
        # xperf 回退：dumper 输出文本 CSV 形态，列名可能与 tracerpt 不同，按可用列尽力归并。
        & xperf.exe -i $EtlPath -o $csv -a dumper 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { throw 'E_INTERNAL: xperf dumper failed and tracerpt absent' }
    } else {
        throw 'E_NOT_FOUND: tracerpt.exe absent'
    }
    if (-not (Test-Path -LiteralPath $csv -PathType Leaf)) { throw 'E_INTERNAL: exported CSV missing' }
    Write-CardLog -Level 'INFO' -EventName 'etl.exported' -Rc 0 -Msg ('exported: ' + [IO.Path]::GetFileName($csv))
    return @{ csv = $csv; summary = $summary }
}

# Get-LabEventCounts：解析导出的 CSV 与摘要，输出 total/own/ti/actions/events_lost 计数字典；
# 输入导出路径字典与 TI 启用标记；CSV 缺少行数或必要列时按 E_VERIFY 抛出。
function Get-LabEventCounts {
    param([hashtable]$ExportInfo, [bool]$TiEnabled)
    $rows = @(Import-Csv -LiteralPath $ExportInfo.csv -ErrorAction Stop)
    $ownGuid = $script:CardCfg.provider_guid
    $tiGuid = $script:TiProviderGuid
    # ActionKeywords 覆盖写文件、内存分配改保护与跨进程注入的常见内核/TI 事件名，随构建增减。
    $keywords = @('VirtualAlloc', 'VirtualProtect', 'CreateRemoteThread', 'NtAllocateVirtualMemory',
        'NtWriteVirtualMemory', 'NtCreateThreadEx', 'NtMapViewOfSection', 'NtQueueApcThread',
        'CreateFile', 'WriteFile', 'NtCreateFile', 'NtWriteFile')
    $counts = @{ total = $rows.Count; own = 0; ti = 0; actions = 0; events_lost = 0; lost_reported = $false }
    $guidCol = $null; $nameCol = $null; $taskCol = $null
    if ($rows.Count -gt 0) {
        $cols = $rows[0].PSObject.Properties.Name
        $guidCol = $cols | Where-Object { $_ -match '^Provider\s*Guid$' } | Select-Object -First 1
        $nameCol = $cols | Where-Object { $_ -match '^(Event\s*Name|Task|Event\s*Display\s*Name)$' } | Select-Object -First 1
        $taskCol = $cols | Where-Object { $_ -match '^Message$' } | Select-Object -First 1
        if ($null -eq $guidCol) { throw 'E_VERIFY: CSV lacks Provider Guid column' }
    }
    foreach ($r in $rows) {
        $g = ([string]$r.$guidCol).Trim('{}').ToUpperInvariant()
        $isOwn = ($g -eq $ownGuid)
        $isTi = ($g -eq $tiGuid)
        if ($isOwn) { $counts.own++ }
        if ($isTi) { $counts.ti++ }
        $text = ''
        if ($null -ne $nameCol) { $text += ' ' + [string]$r.$nameCol }
        if ($null -ne $taskCol) { $text += ' ' + [string]$r.$taskCol }
        foreach ($kw in $keywords) {
            if ($text.IndexOf($kw, [StringComparison]::OrdinalIgnoreCase) -ge 0) { $counts.actions++; break }
        }
    }
    # tracerpt -summary 含 "Events Lost" 与 "RealTimeBuffersLost" 行；非零时禁止把下降归因于补丁。
    if (Test-Path -LiteralPath $ExportInfo.summary -PathType Leaf) {
        $sumText = Get-Content -LiteralPath $ExportInfo.summary -Raw -ErrorAction SilentlyContinue
        if ($sumText -match '(?i)Events\s*Lost\s*[:=\s]+(\d+)') {
            $counts.events_lost += [int]$Matches[1]; $counts.lost_reported = $true
        }
        if ($sumText -match '(?i)RealTimeBuffersLost\s*[:=\s]+(\d+)') {
            $counts.events_lost += [int]$Matches[1]; $counts.lost_reported = $true
        }
    }
    if ($counts.events_lost -gt 0) { $script:Result.events_lost_sum += $counts.events_lost }
    Write-CardLog -Level 'INFO' -EventName 'counts.exported' -Rc 0 `
        -Msg ("counts: total=$($counts.total) own=$($counts.own) ti=$($counts.ti) actions=$($counts.actions) events_lost=$($counts.events_lost) ti_enabled=$([int]$TiEnabled)")
    return $counts
}
```
条件：见卡头前提；`tracerpt.exe` 为 Windows 自带组件，`xperf` 回退需 Windows Performance Toolkit；导出的 CSV 应包含 `Provider Guid` 列，若后端输出文本格式不同则按 `E_VERIFY` 退出并由调用方调整导出参数。
检测/噪声：本段只读 `.etl` 与 `.summary.txt`，无会话或进程改动；`counts.exported` 只记聚合计数与丢包数，不输出事件载荷或原始消息字段。

### 12. 补丁前后对比与「覆盖边界」表

本段把未打补丁与已打补丁两轮的计数做对照，生成卡内「覆盖边界」表所需的判读结论。TI 会话启用被拒或 `EventsLost` 非零时显式降级为「未验证」或「不可判定」，避免把采集权限与缓冲问题误写成内核路径被抑制。

```powershell
# TI内核路径覆盖边界验证.ps1 第 12/14 段：补丁前后对比与覆盖边界表
# Compare-LabCoverage：输入两轮计数与 TI 启用标记，写入 $script:Result 并输出覆盖边界行数组；
# 判读只基于计数差、TI 会话能力与丢包统计；任一前提不足时返回「未验证/不可判定」而非肯定结论。
function Compare-LabCoverage {
    param([hashtable]$Baseline, [hashtable]$Patched, [bool]$TiEnabled)
    $lost = $script:Result.events_lost_sum
    $ownDrop = $Baseline.own - $Patched.own
    $tiDelta = $Patched.ti - $Baseline.ti
    $ownStatus = if ($Baseline.own -gt 0 -and $Patched.own -eq 0) {
        '补丁后断档（用户态出口生效）'
    } elseif ($ownDrop -gt 0) {
        "补丁后下降 $ownDrop 条（核对 Level/Keyword 过滤）"
    } else {
        '未观察到断档（核对补丁状态与过滤条件）'
    }
    $tiStatus = if (-not $TiEnabled) {
        '未验证（TI 会话被拒或显式禁用）'
    } elseif ($lost -gt 0) {
        '不可判定（EventsLost/RealTimeBuffersLost 非零）'
    } elseif ($Patched.ti -gt 0 -and $Baseline.ti -gt 0) {
        "持续写入（补丁前后 $($Baseline.ti) → $($Patched.ti)，内核路径不受 ntdll 用户态补丁影响）"
    } elseif ($Patched.ti -gt 0) {
        "补丁轮次仍有 $($Patched.ti) 条（基线轮次未见，核对触发时机）"
    } else {
        '未见 TI 事件（核对操作是否命中内核埋点与订阅权限）'
    }
    $script:Result.baseline = $Baseline
    $script:Result.patched = $Patched
    $script:Result.own_status = $ownStatus
    $script:Result.ti_status = $tiStatus
    $script:Result.own_drop = $ownDrop
    $script:Result.ti_delta = $tiDelta
    $script:Result.events_lost_sum = $lost
    Write-CardLog -Level 'INFO' -EventName 'counts.baseline' -Rc 0 `
        -Msg ("baseline counts: own=$($Baseline.own) ti=$($Baseline.ti) actions=$($Baseline.actions) events_lost=$($Baseline.events_lost)")
    Write-CardLog -Level 'INFO' -EventName 'counts.patched' -Rc 0 `
        -Msg ("patched counts: own=$($Patched.own) ti=$($Patched.ti) actions=$($Patched.actions) events_lost=$($Patched.events_lost)")
    return @(
        [pscustomobject]@{ Path = '自备 provider 用户态写入（EventWrite/EventWriteString）'; UserModePath = '是'; Baseline = $Baseline.own; Patched = $Patched.own; Verdict = $ownStatus }
        [pscustomobject]@{ Path = 'ETW-TI Microsoft-Windows-Threat-Intelligence（EtwTiLog*/内核侧 EtwpEventWriteFull）'; UserModePath = '否（内核直接写入会话）'; Baseline = $Baseline.ti; Patched = $Patched.ti; Verdict = $tiStatus }
        [pscustomobject]@{ Path = '内核 Provider（Kernel-Process/File/Registry 等）'; UserModePath = '否'; Baseline = $Baseline.actions; Patched = $Patched.actions; Verdict = '旁证计数（按动作关键字归并，字段随构建变化）' }
        [pscustomobject]@{ Path = 'Sysmon / 安全日志 4688 / 内核回调'; UserModePath = '否（非 ETW 出口）'; Baseline = '-'; Patched = '-'; Verdict = '需另查对应日志交叉对照，本脚本不采集' }
        [pscustomobject]@{ Path = '会话统计 EventsLost / RealTimeBuffersLost'; UserModePath = '不适用'; Baseline = $Baseline.events_lost; Patched = $Patched.events_lost; Verdict = $(if ($lost -eq 0) { '0：可区分未产生与丢弃' } else { '非零：计数差异不可归因于补丁' }) }
    )
}

# Write-CoverageTable：把覆盖边界行以 Markdown 表格输出到 stdout，并记一条 coverage.table 日志；
# 输入为 Compare-LabCoverage 返回的对象数组，无返回值；不写文件，不修改会话。
function Write-CoverageTable {
    param([object[]]$Rows)
    Write-Output ''
    Write-Output '## 覆盖边界（补丁前 / 补丁后对照）'
    Write-Output ''
    Write-Output '| 路径 | 是否经用户态 ntdll | 补丁前 | 补丁后 | 判读 |'
    Write-Output '| --- | --- | --- | --- | --- |'
    foreach ($r in $Rows) {
        Write-Output ("| $($r.Path) | $($r.UserModePath) | $($r.Baseline) | $($r.Patched) | $($r.Verdict) |")
    }
    Write-CardLog -Level 'INFO' -EventName 'coverage.table' -Rc 0 `
        -Msg ("coverage table emitted: own=$($script:Result.own_status) ti=$($script:Result.ti_status) lost=$($script:Result.events_lost_sum)")
}
```
条件：见卡头前提；仅当 TI 会话启用成功且 `EventsLost`/`RealTimeBuffersLost` 为 0 时，才允许给出「内核 TI 事件持续写入」的肯定判读。
检测/噪声：本段只做内存计数比较并向 `stdout` 打印表格，无系统遥测副作用；`coverage.table` 日志只记判读摘要与丢包数。

### 13. 只读自检、用法与 Worker 入口

本段提供 `--selftest` 只读检查（配置、架构、工具可用性，不创建会话或进程）与 `--mode Worker` 自有靶场进程入口。Worker 按 `--action` 选择补丁应用、自备 provider 触发与受控动作，`finally` 恢复原字节并注销 provider。

```powershell
# TI内核路径覆盖边界验证.ps1 第 13/14 段：只读自检、用法与 Worker 入口
# Show-Usage：打印脚本用法到 stdout，不读配置、不写日志；退出码 0。
function Show-Usage {
    Write-Output '用法: TI内核路径覆盖边界验证.ps1 [--mode Verify|Worker|Selftest] [选项]'
    Write-Output '  --config <path> | --log-level DEBUG|INFO|WARN|ERROR'
    Write-Output '  --lab-session <name> | --provider-guid <GUID> | --target-pid <pid> | --etl-out <path>'
    Write-Output '  --action All|WriteFile|AllocMem|InjectChild|ChildNoop'
    Write-Output '  --skip-patch | --no-ti-provider | --keep-artifacts | --help'
}

# Invoke-Selftest：只读核对四层配置、x64 架构与采集工具；输入为 $PSBoundParameters；
# 不创建 ETW 会话、不启动 Worker、不改内存；成功打印 selftest ok 并返回 0。
function Invoke-Selftest {
    param([hashtable]$BoundParams)
    Resolve-CardConfig -BoundParams $BoundParams
    Write-CardLog -Level 'INFO' -EventName 'selftest.begin' -Rc 0 -Msg 'read-only self-check started'
    if ([IntPtr]::Size -ne 8) { throw 'E_VERIFY: x64 PowerShell required' }
    $tools = @()
    foreach ($t in @('logman.exe', 'tracerpt.exe', 'wpr.exe', 'xperf.exe')) {
        if ($null -ne (Get-Command $t -ErrorAction SilentlyContinue)) { $tools += $t }
    }
    if ($tools.Count -eq 0) { throw 'E_NOT_FOUND: no ETW collection tool found' }
    Write-Output ('selftest ok: arch=x64 log_level=' + $script:CardCfg.log_level +
        ' lab_session=' + $script:CardCfg.lab_session +
        ' provider_guid=' + $script:CardCfg.provider_guid +
        ' target_pid=' + $script:CardCfg.target_pid +
        ' tools=' + ($tools -join ','))
    Write-CardLog -Level 'INFO' -EventName 'selftest.ok' -Rc 0 -Msg 'read-only self-check passed'
    return 0
}

# Invoke-WorkerMain：自有靶场 Worker 入口；输入为 Worker 动作与补丁开关；
# ChildNoop 直接退出；其余动作先应用用户态补丁（除非 --skip-patch），finally 恢复补丁并返回 0/3/4。
function Invoke-WorkerMain {
    $patchState = @{}
    if ($Action -eq 'ChildNoop') {
        Write-CardLog -Level 'DEBUG' -EventName 'worker.exit' -Rc 0 -Msg 'child noop finished'
        return 0
    }
    try {
        if (-not $script:CardCfg.skip_patch) {
            [void](Invoke-WorkerPatchSetup -PatchState $patchState)
        }
        [void](Invoke-ControlledActions -SelectedAction $script:CardCfg.action -PatchState $patchState)
        return 0
    } finally {
        Restore-WorkerPatch -PatchState $patchState
    }
}
```
条件：见卡头前提；`--selftest` 只读，不调用 `Add-Type` 之外的任何 Win32 写入 API；Worker 模式由父进程以 `--mode Worker` 自启，仅执行自有进程动作。
检测/噪声：`selftest.ok` 为程序自产日志，无系统事件；Worker 启动可见 Sysmon 1/安全日志 4688（父进程为本脚本），动作遥测见第 10 段。

### 14. 两轮采集主流程、统一异常与清理入口

本段编排 `baseline` 与 `patched` 两轮会话：每轮建会话 → 启动自有 Worker（补丁轮由 Worker 应用/恢复用户态出口补丁）→ 停会话 → `tracerpt` 导出并计数 → 输出覆盖边界表。`finally` 精确停止本脚本创建的会话、结束自启进程并按需删除临时产物，异常按 D02 映射为 0–4。

```powershell
# TI内核路径覆盖边界验证.ps1 第 14/14 段：两轮采集主流程、统一异常与清理入口
# Invoke-VerifyMain：执行两轮对照并输出覆盖边界表；输入为 $PSBoundParameters；
# 返回 0（完成，含 TI 权限受限降级）或按异常抛出由入口映射退出码。
function Invoke-VerifyMain {
    param([hashtable]$BoundParams)
    Resolve-CardConfig -BoundParams $BoundParams
    $info = Get-LabProviderInfo
    if ($script:CardCfg.target_pid -gt 0) {
        # 外部 <TARGET_PID> 只做只读补丁核验；受控动作始终由自有 Worker 完成，不向外部 PID 写内存。
        [void](Assert-TargetPatchState)
    }
    $summary = @{}
    foreach ($phase in @('baseline', 'patched')) {
        $session = New-LabTraceSession -Phase $phase -ProviderInfo $info
        $session.backend = $info.backend
        $workerArgs = @('--mode', 'Worker', '--action', $script:CardCfg.action,
            '--log-level', $script:CardCfg.log_level,
            '--provider-guid', $script:CardCfg.provider_guid,
            '--lab-session', $script:CardCfg.lab_session,
            '--etl-out', "`"$($script:CardCfg.etl_out)`"")
        if ($script:CardCfg.skip_patch) { $workerArgs += '--skip-patch' }
        if ($phase -eq 'baseline') { $workerArgs += '--skip-patch' }
        $exe = if ($PSVersionTable.PSEdition -eq 'Core') { 'pwsh.exe' } else { 'powershell.exe' }
        $scriptFile = [IO.Path]::GetFullPath($PSCommandPath)
        $argList = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$scriptFile`"") + $workerArgs
        $proc = Start-Process -FilePath $exe -ArgumentList $argList -PassThru -Wait -NoNewWindow
        $script:OwnedProcesses.Add($proc.Id)
        Write-CardLog -Level 'INFO' -EventName 'worker.spawned' -Rc 0 `
            -Msg ("phase=$phase worker_exit=$($proc.ExitCode)")
        if ($proc.ExitCode -ne 0) { throw ('E_INTERNAL: worker failed rc=' + $proc.ExitCode + ' phase=' + $phase) }
        [void](Stop-LabTraceSession -SessionInfo $session)
        $export = Export-LabEtl -EtlPath $session.etl -Backend $info.backend
        $summary[$phase] = Get-LabEventCounts -ExportInfo $export -TiEnabled $script:Result.ti_enabled
    }
    $rows = Compare-LabCoverage -Baseline $summary.baseline -Patched $summary.patched -TiEnabled $script:Result.ti_enabled
    Write-CoverageTable -Rows $rows
    return 0
}

# Invoke-Cleanup：停止残留自建会话并删除自建临时产物；输入为 --keep-artifacts 保留开关；
# 不触碰系统会话、不结束外部 <TARGET_PID>；清理失败记 WARN 而不覆盖主退出码。
function Invoke-Cleanup {
    foreach ($s in @($script:OwnedSessions)) {
        try {
            if ($script:Result.tool_backend -eq 'xperf') { & xperf.exe -stop $s 2>&1 | Out-Null }
            else { & logman.exe stop $s -ets 2>&1 | Out-Null }
        } catch { Write-CardLog -Level 'WARN' -EventName 'cleanup.done' -Rc 2 -Msg ('session stop failed: ' + $s) }
    }
    $script:OwnedSessions.Clear()
    if (-not $script:CardCfg.keep) {
        foreach ($p in @($script:OwnedPaths)) {
            if (Test-Path -LiteralPath $p) {
                Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction SilentlyContinue
            }
        }
    }
    Write-CardLog -Level 'INFO' -EventName 'cleanup.done' -Rc 0 `
        -Msg ('cleanup finished: keep=' + [int]$script:CardCfg.keep)
}

# 脚本入口：按 --help/--selftest/--mode 分派，统一捕获异常并映射 D02 退出码 0–4，finally 执行清理。
try {
    if ($Help) { Show-Usage; exit 0 }
    $bound = $PSBoundParameters
    if ($Mode -eq 'Selftest') { exit (Invoke-Selftest -BoundParams $bound) }
    if ($Mode -eq 'Worker') {
        Resolve-CardConfig -BoundParams $bound
        exit (Invoke-WorkerMain)
    }
    exit (Invoke-VerifyMain -BoundParams $bound)
} catch {
    $text = $_.Exception.Message
    $code = 2; $short = 'E_INTERNAL'
    if ($text -match '^(E_ARG|E_PERM|E_JSON|E_VERIFY|E_NOT_FOUND|E_TIMEOUT)') {
        $short = $Matches[1]
        $code = switch ($short) {
            'E_ARG' { 1 } 'E_NOT_FOUND' { 1 } 'E_JSON' { 3 } 'E_VERIFY' { 3 } 'E_PERM' { 4 } 'E_TIMEOUT' { 2 } default { 2 }
        }
    }
    Write-CardLog -Level 'ERROR' -EventName 'fatal' -Rc $code -Msg 'aborted' -Err $text
    exit $code
} finally {
    if ($script:CardCfg.Count -gt 0 -and $Mode -ne 'Worker') { Invoke-Cleanup }
}
```
条件：见卡头前提；`Verify` 需管理员启停 `-ets` 会话；父进程只结束自己 `Start-Process -PassThru` 启动的 Worker 与自启子进程，不终止外部 `<TARGET_PID>`。
检测/噪声：会话生命周期、Worker 进程创建与 `fatal` 日志为本流程可观测行为；`cleanup.done` 只记保留开关，不输出临时路径或事件内容。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不建会话 | 0 | `E_OK` |
| `--selftest` | 只读合并配置、校验 x64 与工具存在性，`stdout` 输出 `selftest ok`；不创建会话、不启动进程、不写内存 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常两轮对照，TI 启用成功且 `EventsLost=0` | 自建 `baseline`/`patched` 会话 → 自有 Worker 执行受控动作 → `tracerpt` 导出 → 输出覆盖边界表；自备 provider 事件补丁后断档、TI 事件持续 | 0 | `E_OK`（`counts.baseline`/`counts.patched`/`coverage.table`） |
| TI 会话启用返回 `ERROR_ACCESS_DENIED`（普通管理员、无 PPL/ELAM 句柄） | 保留用户态自备 provider 对照，覆盖边界表 TI 行标 `未验证（TI 会话被拒或显式禁用）` | 0 | `E_OK`（WARN `ti.enable.denied`） |
| `logman.exe` 不存在 | 走 `TdhEnumerateProviders` + `xperf -start/-stop` 回退；两者都缺失时退出 1（`E_NOT_FOUND`） | 0 或 1 | `E_OK`/`E_NOT_FOUND`（WARN `tool.fallback`） |
| `EventsLost` 或 `RealTimeBuffersLost` 非零 | TI 行标 `不可判定`，禁止把计数下降归因于补丁 | 0 | `E_OK`（`coverage.table`） |
| `<TARGET_PID>` 指定但 `ntdll` 与磁盘一致 | `patch.state` 记 WARN，提示预期为已打补丁靶场进程；受控动作仍由自有 Worker 执行 | 0 | `E_OK`（WARN `patch.state`） |
| `<TARGET_PID>` 的 `OpenProcess`/`ReadProcessMemory` 被拒，或会话启停被拒 | 不写目标内存，按权限错误退出 | 4 | `E_PERM`（`fatal`） |
| 自备 `<PROVIDER_GUID>` 未在靶机注册 | 在会话创建前退出，不产生 `.etl` | 1 | `E_NOT_FOUND`（`provider.missing`/`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在或读到目录 | 不继续合并 | 1 | `E_ARG`（`fatal`） |
| 配置 JSON 语法错误、BOM、空文件、重复键、`NaN`/`Infinity`、顶层非对象、超 1 MiB | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| `log_level` 非枚举、`lab_session`/`provider_guid`/`etl_out`/`target_pid` 越界或格式不符 | 参数校验失败，无会话副作用 | 1 | `E_ARG`（`fatal`） |
| `logman`/`tracerpt`/`xperf` 执行失败、Worker 非 0 退出、等待远程线程超时、CSV 缺 `Provider Guid` 列 | `finally` 停会话并清理产物，按错误分类退出 | 2 或 3 | `E_INTERNAL`/`E_TIMEOUT`/`E_VERIFY` |

## 对应检测观测

以下观测点按库内 [ETW 架构与绕过：检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.3、2.5、3.1、4 节、[内核回调与驱动检测：检测映射](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md) 第 2.4 节、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Windows 日志分析](../../../../检测响应/Windows日志分析/README.md) 整理；本卡只做文档核对，未在实机采集事件，事件名、Task 与字段名以目标 Windows 版本 manifest 为准，规则名与阈值**写卡时回填**。

### 覆盖边界表（本卡判读结论）

| 路径 | 是否经用户态 `ntdll` | 补丁后事件是否持续 | 判读依据与限制 |
| --- | --- | --- | --- |
| 自备 provider 用户态写入（`EventWrite`/`EtwEventWriteString`） | 是 | 否（断档或显著下降） | 用户态出口 `31 C0 C3` 返回桩使写入被静音；`EventsLost` 不增，需核对会话 `Level`/`Keyword` 过滤 |
| ETW-TI `Microsoft-Windows-Threat-Intelligence`（`{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`） | 否（内核 `EtwTiLog*`/内核侧 `EtwpEventWriteFull` 直接写入会话） | 是（持续） | 判读点为「用户态补丁生效时内核 TI 事件仍持续」；订阅需 Anti-Malware PPL/ELAM 级句柄，权限不足时标 `未验证`；Task 1–10、Keyword 位（LOCAL/REMOTE、用户态/内核态调用者）与 PID/TID/属性字段随构建变化 |
| 内核 Provider（`Microsoft-Windows-Kernel-Process`、`-Kernel-File`、`-Kernel-Registry`） | 否 | 是 | 旁证：内核发射不受目标进程 `ntdll` 补丁影响；按动作关键字归并计数，非精确事件 ID |
| Sysmon、安全日志 4688/4624、内核回调与 EDR 自有遥测 | 否（驱动/服务生成） | 是 | 与 ETW 缺失做交叉对照；不能因无 Sysmon 10 判定无补丁或注入 |
| 会话统计 `EventsLost`/`RealTimeBuffersLost` | 不适用 | 应为 0 | 非零时只能判「不可判定」，先排查缓冲与采集器 |

- **会话与命令行**：`logman create trace/update/stop -ets`、`xperf -start/-stop` 与 `tracerpt` 的执行可见于安全日志 4688（含命令行时）、Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`）与脚本块日志；`Microsoft-Windows-Kernel-ETW`/ETW 会话管理视角可观测新会话和 provider 启用。对应规则名与阈值**写卡时回填**。
- **用户态补丁与页保护翻转**：`VirtualProtect`/`NtProtectVirtualMemory` 对 `ntdll!EtwEventWrite`、`EtwEventWriteFull` 所在 `MEM_IMAGE` 页短暂设为 `PAGE_EXECUTE_READWRITE`(0x40) 并恢复基线；内存完整性比对可见 `.text` 与磁盘副本不一致；`EtwEventWrite` 入口常见 `31 C0 C3`/`33 C0 C3`/`B8 01 00 00 00 C3` 桩（详见 [检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.3、3.2 节）。对应规则名与阈值**写卡时回填**。
- **受控动作与跨进程注入观测**：写文件对应 `Microsoft-Windows-Kernel-File`/Sysmon 11（`FileCreate`）；分配内存对应 ETW-TI 的 `NtAllocateVirtualMemory` 与 `VirtualAlloc` 统计；对自备子进程注入对应 Sysmon 8（`CreateRemoteThread`）、Sysmon 10（`ProcessAccess`，`GrantedAccess=0x28` 即 `PROCESS_VM_WRITE|PROCESS_VM_OPERATION`）、ETW-TI 的 `NtWriteVirtualMemory`/`NtCreateThreadEx` 与私有可执行页增量（判据见 [注入验证靶进程与观测脚本](../注入验证靶进程与观测脚本.md)）。对应规则名与阈值**写卡时回填**。
- **ATT&CK 回填**：`T1562.006`（Impair Defenses: Indicator Blocking，用户态 ETW 写入出口被抑制、内核 TI 仍持续的主判读）、`T1562.001`（Disable or Modify Tools，`ntdll` 出口补丁上下文）、`T1055`（Process Injection，仅限对自备子进程的无功能短桩注入动作）；库内该卡专属检测规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 会话回滚：`finally` 调用 `Invoke-Cleanup` 停止本脚本创建的 `<LAB_SESSION>_baseline` 与 `<LAB_SESSION>_patched`（`logman stop <LAB_SESSION>_* -ets`；`xperf` 回退用 `xperf -stop <session>`）；不停止 `EventLog-System`、`EventLog-Application` 或第三方安全产品会话。复验：`logman query -ets` 中不再出现 `<LAB_SESSION>_*` 名称。
- 进程与内存回滚：自有 Worker 在 `finally` 中按第 9 段保存的原字节恢复 `EtwEventWrite`/`EtwEventWriteFull` 入口并注销自备 provider；脚本不向外部 `<TARGET_PID>` 写内存，不终止外部进程。若恢复失败，Worker 进程退出即消除内存补丁；复验可用第 6 段只读核验方法比对磁盘与进程入口字节。
- 产物清理：默认删除两轮 `.etl`、`.csv`、`.summary.txt` 与临时靶场目录；`--keep-artifacts` 保留供复核，用完须手工删除并核对仓库只留存本卡 Markdown，无二进制、ETL 或日志残留。
- 环境与配置恢复：清除临时 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_LAB_SESSION`、`CSKF_PROVIDER_GUID`、`CSKF_TARGET_PID`、`CSKF_ETL_OUT`（PowerShell `Remove-Item Env:CSKF_*`）；删除临时 `cskf.json` 与重定向的 `stderr` 日志；若曾为采集临时启用 Analytic 通道或 Sysmon 配置，用测试前备份恢复并复验配置一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-199 需求行与交付约定）。
- [ETW 架构与绕过：检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.3、2.5、3.1、4 节、[内核回调与驱动检测：检测映射](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md) 第 2.4 节：ETW-TI GUID、PPL 订阅条件、Task/Keyword 与 ETW 绕过观测面。
- [EtwEventWriteString 补丁](../EtwEventWriteString补丁.md)（R-C2X-195）、[EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md)（R-C2X-31）、[NtTraceEvent 与 EtwEventWriteFull 变体](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/NtTraceEvent与EtwEventWriteFull.md)（R-C2X-32）：用户态出口补丁字节、内核与用户态路径覆盖划分。
- [注入验证靶进程与观测脚本](../注入验证靶进程与观测脚本.md)（R-C2X-166）、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)：受控动作验收口径与事件字段。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Event Tracing for Windows / Configuring and Starting an Event Tracing Session | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/etw/configuring-and-starting-an-event-tracing-session> | Windows 10/11 x64；以目标构建 `evntrace.h` 为准 | 文档 CC BY 4.0 |
| TdhEnumerateProviders function (tdh.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/tdh/nf-tdh-tdhenumerateproviders> | Windows SDK 10.0.22621 等价 API | 文档 CC BY 4.0 |
| EventRegister / EventWrite / EventUnregister (evntprov.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventregister> | Windows SDK 10.0.22621 等价 API | 文档 CC BY 4.0 |
| Logman / Tracerpt / WPR / Xperf 命令行参考 | Microsoft | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/logman> ；<https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/tracerpt_1> | Windows 10/11 自带组件；WPR/Xperf 属 Windows Performance Toolkit | 文档 CC BY 4.0 |
| MITRE ATT&CK：T1562.006、T1562.001、T1055 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/006/> ；<https://attack.mitre.org/techniques/T1562/001/> ；<https://attack.mitre.org/techniques/T1055/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 PowerShell 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、GUID、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；示例 GUID、时间戳、计数与短桩字节均为隔离靶场示意值，不含真实地址、令牌、凭据、密钥与真实恶意代码。
取得日期：2026-12-23。
