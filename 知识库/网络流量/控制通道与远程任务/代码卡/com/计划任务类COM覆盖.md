# 计划任务 COM 类覆盖劫持（R-C2X-231）

语言/运行时：C++17（MSVC x64；单源文件双构建，默认客户端 EXE，定义 `/DCSKF_BUILD_IMPL_DLL` 生成自备实现 DLL） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`ole32.lib`、`advapi32.lib`、`uuid.lib`、MSVC 19.3x（VS 2022 x64 工具集）；触发对照用 Windows PowerShell 5.1 或 PowerShell 7.4+ ｜ 前提与权限：仅自备隔离测试机、仅写 HKCU 不改 HKLM；当前用户可写 `HKCU\Software\Classes\CLSID`；`<SELF_DLL>` 须与激活客户端同为 x64；非提权 `powershell.exe` 或自备非提权 x64 客户端；写入前导出 `<BACKUP_REG>` ｜ 动作：`reg export` 备份 → 写 `HKCU\Software\Classes\CLSID\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}\InprocServer32` 默认值为 `<SELF_DLL>`、`ThreadingModel=Both` → 非提权 `New-Object -ComObject Schedule.Service` 或自备客户端 `CoCreateInstance` 触发 `<SELF_DLL>` 的 `DllGetClassObject` → `reg delete` 或 `reg import <BACKUP_REG>` 恢复并复验 ｜ 占位符：`<BACKUP_REG>`、`<SELF_DLL>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-231，面向防守方学习与隔离靶场教学，说明 Windows COM 的「每用户类注册优先于机器级类注册」如何使普通用户覆盖 `Schedule.Service`（任务计划程序 2.0 COM 类，CLSID `{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}`）的 `InprocServer32`，从而让非提权 COM 客户端在自身进程内加载用户目录中的自备 DLL。完整调用链为：先执行 `reg export "HKCU\Software\Classes\CLSID\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}" <BACKUP_REG>` 导出备份 → 在 `HKCU\Software\Classes\CLSID\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}\InprocServer32` 写默认值为 `<SELF_DLL>` 绝对路径、`ThreadingModel=Both` → 由非提权 `powershell.exe` 执行 `New-Object -ComObject Schedule.Service`，或由自备客户端调用 `CoCreateInstance(CLSID, nullptr, CLSCTX_INPROC_SERVER, ...)`，触发 COM 在客户端进程内 `LoadLibraryW(<SELF_DLL>)` 并调用其 `DllGetClassObject` → 结束前执行 `reg delete "HKCU\Software\Classes\CLSID\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}" /f` 或 `reg import <BACKUP_REG>` 恢复，并复验注册表状态。

交付物为单源文件 `ScheduleServiceCom.cpp`（UTF-8 无 BOM）与配套命令说明：默认编译为 `ScheduleServiceClient.exe`，定义 `/DCSKF_BUILD_IMPL_DLL` 时编译为自备实现 DLL `ScheduleServiceImpl.dll`。客户端提供 `--selftest`（默认只读）、`--backup`（导出 `.reg`）、`--apply`（备份、写入、激活、回滚与复验）、`--query`（只读查看 HKCU/HKLM 状态）、`--activate`（只触发激活）、`--restore`（按 `reg delete` 或 `reg import` 恢复）、`--cleanup`（按足迹保守清理）与 `--help`。DLL 只导出 `DllGetClassObject` 与 `DllCanUnloadNow`，返回最小 `IClassFactory` 与自建标记接口 `ICskfLabMarker`（`GetMarker` 返回固定常量 `0x43534B46`），用于确认加载的确为本卡自备 DLL；不含真实载荷、不联网、不提权、不写服务与计划任务、不写 HKLM。

安全边界：只覆盖需求行指定的 `Schedule.Service` CLSID 且**只写 HKCU**；`<SELF_DLL>` 只指向本卡构建的自备 DLL，自身位数与触发客户端一致；全部示例使用本机回环、自建路径、自建 IID 与占位符，不含真实域名、公网 IP、密钥、令牌或外部服务地址。配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与观测对照 [Windows启动链全景/检测映射.md](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.6 节、[WMI事件订阅与COM劫持-T1546.003-015.md](../../../../检测响应/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md) 与 [COM劫持.md](../../../../Windows/Windows端点攻防/代码卡/白加黑/COM劫持.md)；同族卡见 [TreatAs类重定向劫持.md](TreatAs类重定向劫持.md)。证据状态为 `文档核对`：注册表结构、HRESULT、Sysmon 事件号与任务调度服务上下文来自库内文档与静态核对，**未在 Windows 隔离机编译运行、未采集实机事件**，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **HKCU 覆盖 HKLM 的边界与 SYSTEM 失败分支**。`HKCU\Software\Classes` 与 `HKLM\SOFTWARE\Classes` 组成 `HKEY_CLASSES_ROOT` 的合并视图，COM 解析 CLSID 时每用户类注册优先于机器级注册，故普通用户在 HKCU 下写 `InprocServer32` 即可覆盖 HKLM 中 `Schedule.Service` 原有的 `taskschd.dll` 路径（见库内 [COM劫持.md](../../../../Windows/Windows端点攻防/代码卡/白加黑/COM劫持.md)「HKCU 类注册与 HKLM 的优先级」）。该覆盖只对加载当前用户 hive 的同用户进程生效：以 `LocalSystem` 运行的 Task Scheduler 服务进程（`Schedule`）使用系统账户的注册表视图，且服务自身通过 `taskschd.dll` 执行调度，不经过交互用户的 HKCU COM 激活；因此需求行的 SYSTEM 权限 Schedule 服务进程**不受本次 HKCU 覆盖影响**，不能据此期望服务进程加载 `<SELF_DLL>`。`--selftest`/`--query` 用 `GetTokenInformation(TokenElevation)` 提示当前令牌是否提权，并只读探测 HKLM 原 `InprocServer32` 以便对照。

2. **备份时机与 `<BACKUP_REG>` 的两种恢复路径**。`reg export` 只在 HKCU 目标键已存在时才会成功；若目标键此前不存在，`reg.exe` 返回 1，本卡把它视为「无既有覆盖」并在日志中记 `existed=0 skipped=1`，不伪造 `.reg` 文件。写入前程序还用 Win32 API 捕获 `RegSnapshot`（键是否存在、默认值与 `ThreadingModel` 的类型和数据），写入前 `RegRollback::Arm()`，正常或异常路径都按快照恢复：若本次新建了 CLSID 键，用 `reg delete "HKCU\Software\Classes\CLSID\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}" /f` 删除；若此前已有键且已导出 `<BACKUP_REG>`，用 `reg import <BACKUP_REG>` 还原；程序被强杀来不及回滚时按备份手工恢复。

3. **`InprocServer32` 默认值与 `ThreadingModel=Both`**。`InprocServer32` 默认值为 `REG_SZ` 的 DLL 绝对路径，`ThreadingModel=Both` 表示进程内服务器同时支持 STA 与 MTA，COM 会在**与客户端相同的套间**直接加载并调用该 DLL（见库内原文 [inprocserver32.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/com/inprocserver32.md) 第 27–56 行；[CLSID Key](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/com/clsid-key-hklm.md) 第 17–45 行）。自备客户端因此可用 `CoInitializeEx(nullptr, COINIT_MULTITHREADED)`；若线程已用另一模式初始化 COM，返回 `RPC_E_CHANGED_MODE`（`0x80010106`），`CoInitGuard` 不调用 `CoUninitialize`。省略 `ThreadingModel` 会落到主 STA，行为随宿主变化，本卡明确写入 `Both`。

4. **触发路径与 `0x80040111`（CLASS_E_CLASSNOTAVAILABLE）分支**。非提权 PowerShell 的 `New-Object -ComObject Schedule.Service` 先把 ProgID 解析到 CLSID，再经 `CoCreateInstance` 尝试进程内激活：COM 会先 `LoadLibraryW(<SELF_DLL>)` 并调用 `DllGetClassObject`（Sysmon 7 可见），但 PowerShell/.NET 通常请求 `IDispatch` 或 `IUnknown`，本卡演示 DLL 仅实现 `IUnknown` 与自建 `ICskfLabMarker`，故 `New-Object` 可能在 DLL 已加载后报 `E_NOINTERFACE`（`0x80004002`）或激活失败——**加载触发已经发生，不能用激活失败推断未加载**。若 DLL 未导出 `DllGetClassObject`、`DllGetClassObject` 对目标 CLSID 返回失败或不提供 `IClassFactory`（本卡可用 `/DCSKF_BUILD_FAIL_FACTORY` 构建该教学分支），`CoCreateInstance` 返回 `CLASS_E_CLASSNOTAVAILABLE`（`0x80040111`），同样可能已在宿主进程留下 `ImageLoad`。自备客户端 `--activate` 直接以 `IID_ICskfLabMarker` 请求接口并校验 `GetMarker=0x43534B46`，可把「DLL 已加载」与「确为本卡实现」区分开。

5. **位数、视图与路径约束**。x64 客户端读写 64 位视图，`<SELF_DLL>` 必须为 PE32+（`IMAGE_FILE_MACHINE_AMD64`）；位数不符时 `LoadLibraryW` 常映射为 `0x800700C1`，依赖缺失常为 `0x8007007E`。32 位客户端落在 `WOW6432Node` 视图且只能加载 32 位 DLL，本卡不混判两套结果。写入前 `--selftest`/`--apply` 以只读 PE 解析核对 `<SELF_DLL>` 存在、为 x64 DLL 且导出 `DllGetClassObject`/`DllCanUnloadNow`，不提前加载 DLL；`<BACKUP_REG>` 与 `<SELF_DLL>` 均拒绝 `..`、引号、通配符与控制字符，长度 ≤260 字符。

6. **动作默认值与遥测副作用**。未指定动作时默认 `--selftest`，只读配置、PE、HKCU/HKLM 与令牌上下文，不写注册表、不调用 `CoCreateInstance`；`--apply` 是完整闭环动作，其中 `reg export`/`reg import`/`reg delete` 由 `CreateProcessW` 直接启动系统 `reg.exe`（不经 shell），会产生 Sysmon 1 进程创建噪声；`--backup`、`--query`、`--activate`、`--restore`、`--cleanup` 各自只做同名单一动作。`--cleanup` 只删除默认值等于解析后 `<SELF_DLL>` 且 `ThreadingModel=Both` 的自建足迹，不匹配即退出 3，避免误删真实组件。

## 配置、占位符与日志

本卡只列用到的四个占位符：`<BACKUP_REG>`、`<SELF_DLL>` 为本卡新增（跨卡复用前应先登记到 D02 第 2 节并同步术语表），`<CONFIG_FILE>`、`<LOG_LEVEL>` 沿用 D02 第 2.4 节；目标 CLSID 由需求行固定，不设 `<TARGET_CLSID>` 参数，避免被指到真实在用组件。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<SELF_DLL>`（本卡新增） | path，默认 `./ScheduleServiceImpl.dll`；≤260 字符，`.dll` 结尾，不含 `..`、引号、`< > \| ? *` 与控制字符；写注册表前解析为绝对路径 | `self_dll` | `CSKF_SELF_DLL` | `CSKF_SELF_DLL_DEFAULT` | `--self-dll` | 自备 x64 进程内 COM 服务器 DLL；`--selftest`/`--apply` 只读核对文件存在、PE32+、导出表与位数 |
| `<BACKUP_REG>`（本卡新增） | path，默认 `./schedule_clsid_backup.reg`；≤260 字符，`.reg` 结尾，其余约束同上 | `backup_reg` | `CSKF_BACKUP_REG` | `CSKF_BACKUP_REG_DEFAULT` | `--backup-reg` | `reg export` 的目标 `.reg` 文件；仅在 HKCU 目标键已存在时生成，`reg import` 按它恢复 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

动作参数（命令行专有）：`--selftest`（默认）、`--apply`、`--backup`、`--query`、`--activate`、`--restore`、`--cleanup`、`--help`；`--restore-mode delete|import`（仅 `--restore` 使用，默认 `delete`，对应清单行两种恢复命令）；同时给出多个动作按参数错误退出 1（`E_ARG`）。四层合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏；显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、超 1 MiB 或尾随内容退出 3（`E_JSON`）；已知字段非字符串退出 3（`E_VERIFY`）；路径语法、`log_level` 枚举或参数非法退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（只含本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "self_dll": "./ScheduleServiceImpl.dll",
  "backup_reg": "./schedule_clsid_backup.reg",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；默认配置缺失时跳过 JSON 层并记 WARN，显式 `--config` 路径不存在按 `E_ARG` 拒绝。JSON 按 RFC 8259 不支持注释与尾随逗号。  
检测/噪声：读取配置不写注册表、不加载 DLL、不调用 `reg.exe`；`config.loaded` 只记合并后的路径与日志级别，不打印配置原文。

`stderr` 按 D02 第 4 节输出 JSON Lines，固定字段为 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `schedule_com`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。本卡声明的扩展字段为 `target_clsid`、`reg_path`、`dll_path`、`backup_reg`、`hresult`（均为固定 CLSID、自建路径或 HRESULT 十六进制文本，不含真实主机、用户名、凭据与密钥；不适用时省略）。事件名：`config.loaded`、`config.unknown_field`、`config.default_missing`、`fatal`、`selftest.begin`、`selftest.dll`、`selftest.context`、`selftest.ok`、`reg.backup`、`reg.write`、`reg.query`、`reg.restore`、`reg.restore.verify`、`machine.probe`、`com.init`、`com.activate`、`cleanup.done`、`run.done`。

虚构的成功 `--apply` 流程日志示例（时间戳、路径与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"schedule_com","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: self_dll=./ScheduleServiceImpl.dll backup_reg=./schedule_clsid_backup.reg log_level=INFO","target_clsid":"{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}","dll_path":"./ScheduleServiceImpl.dll","backup_reg":"./schedule_clsid_backup.reg"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"schedule_com","event":"reg.backup","session_id":"","task_id":"","rc":0,"msg":"HKCU CLSID key absent; reg export skipped","target_clsid":"{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}","reg_path":"HKCU\\Software\\Classes\\CLSID\\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}","backup_reg":"./schedule_clsid_backup.reg"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"schedule_com","event":"reg.write","session_id":"","task_id":"","rc":0,"msg":"HKCU InprocServer32 default and ThreadingModel=Both written","target_clsid":"{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}","reg_path":"HKCU\\Software\\Classes\\CLSID\\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}\\InprocServer32","dll_path":"C:\\lab\\ScheduleServiceImpl.dll","bytes":232}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"schedule_com","event":"com.activate","session_id":"","task_id":"","rc":0,"msg":"CoCreateInstance succeeded; marker=CSKF_LAB_SCHEDULE_IMPL","target_clsid":"{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}","hresult":"0x00000000","duration_ms":9}
{"ts":"2026-12-23T08:00:00.170Z","level":"INFO","component":"schedule_com","event":"reg.restore","session_id":"","task_id":"","rc":0,"msg":"newly created HKCU CLSID key removed via reg delete /f","target_clsid":"{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}","reg_path":"HKCU\\Software\\Classes\\CLSID\\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}"}
{"ts":"2026-12-23T08:00:00.180Z","level":"INFO","component":"schedule_com","event":"run.done","session_id":"","task_id":"","rc":0,"msg":"apply completed: DLL marker verified and registry restored"}
```

条件：仅在已授权隔离靶场运行并查看；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。  
检测/噪声：日志为本程序自产记录，不是系统遥测；`reg.write`/`com.activate` 对应主机侧 Sysmon 12/13/7 遥测，日志本身不作为检测证据来源。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部只读校验通过；`--backup`/`--query`/`--activate`/`--restore`/`--cleanup` 成功；`--apply` 备份、写入、标记校验与回滚复验均成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、多动作冲突、`--restore-mode` 非枚举、`log_level` 非枚举、路径语法或扩展名不符；显式 `--config`/`CSKF_CONFIG` 不存在；`--restore --restore-mode import` 时 `<BACKUP_REG>` 不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | `reg.exe export`/`import`/`delete` 启动失败或返回非 0；配置文件非常见 I/O 失败；注册表非常见错误；`main` 兜底未预期异常；本卡不联网，不产生 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、超 1 MiB、尾随内容（`E_JSON`）；已知字段非字符串；`<SELF_DLL>` 非 x64 DLL、缺 `DllGetClassObject`/`DllCanUnloadNow`；`CoInitializeEx` 失败；`CoCreateInstance` 失败（含 `0x80040111`、`0x80040154`、`0x800700C1`、`0x8007007E`）；标记值不符；回滚复验不一致；`--cleanup` 足迹不匹配；`--restore --restore-mode delete` 时既有键含其他值 |
| 4 | `E_PERM` | 配置文件、`<SELF_DLL>` 或 `<BACKUP_REG>` 读取被拒；`RegCreateKeyExW`/`RegSetValueExW`/`RegDeleteValueW`/`RegDeleteKeyW` 返回 `ERROR_ACCESS_DENIED`(5) 或 `ERROR_PRIVILEGE_NOT_HELD`(1314)；COM 激活返回 `E_ACCESSDENIED`（`0x80070005`） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 ScheduleServiceCom.cpp /Fe:ScheduleServiceClient.exe /link ole32.lib advapi32.lib uuid.lib`（客户端 EXE）；`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /DCSKF_BUILD_IMPL_DLL /LD ScheduleServiceCom.cpp /Fe:ScheduleServiceImpl.dll /link ole32.lib advapi32.lib uuid.lib`（自备实现 DLL）；教学失败分支加 `/DCSKF_BUILD_FAIL_FACTORY` 生成 `ScheduleServiceFail.dll`（MSVC 19.3x、Windows SDK 10.0.22621；编译产物与 `.obj`/`.exp`/`.lib` 不提交）。

校验：`ScheduleServiceClient.exe --selftest`（只读，期望 `stdout` 末行 `selftest ok:` 摘要且退出 0，`stderr` 可用 `2>selftest.jsonl` 后 `jq -c . selftest.jsonl` 校验；另用 `dumpbin /exports ScheduleServiceImpl.dll` 核对 `DllGetClassObject` 与 `DllCanUnloadNow` 导出；本卡未实机运行）。

## 代码单元

源码按职责分为 16 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// ScheduleServiceCom.cpp 第 n/16 段` 注释）即得单源文件 `ScheduleServiceCom.cpp`。第 1 段为共享声明并以 `#ifndef CSKF_BUILD_IMPL_DLL` 开启客户端分支，第 2–14 段为客户端实现，第 15–16 段为 `/DCSKF_BUILD_IMPL_DLL` 下的自备实现 DLL；段边界落在函数边界。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节编写，每个函数上方写明用途、输入/输出与失败分支，函数体内每 2–4 条语句有中文注释。

### 1. 文件头、编译开关与共享声明

本段给出 `ScheduleServiceCom.cpp` 的编译前提、头文件与链接库、四个编译期默认宏、固定的 `Schedule.Service` CLSID 与 HKCU 注册表路径、自建标记接口 `ICskfLabMarker`、错误类型 `CardError` 和日志扩展字段结构 `LogCtx`。所有声明由客户端与 DLL 两种构建共享；段尾的 `#ifndef` 决定后续编译分支。

```cpp
// ScheduleServiceCom.cpp 第 1/16 段：文件头、编译开关与共享声明
// 计划任务 COM 类覆盖劫持 —— R-C2X-231 源文件头；仅在已授权隔离测试机使用。
// 用途：备份 HKCU 下 Schedule.Service 的 CLSID 键，写 InprocServer32 默认值与
//       ThreadingModel=Both，由非提权 COM 客户端加载自备 DLL，并恢复复验。
// 输入：--config/CSKF_CONFIG 四层配置、--self-dll、--backup-reg、--log-level；
//       动作 --selftest（默认）|--apply|--backup|--query|--activate|--restore|--cleanup。
// 依赖：Windows SDK 10.0.22621、ole32.lib、advapi32.lib、uuid.lib、MSVC 19.3x x64。
// 输出：stderr 上 JSON Lines（D02 4.1 固定字段 + 本卡 5 个扩展字段），stdout 摘要；
//       退出码 0-4 按 D02 5.1。只写 HKCU，不写 HKLM，不联网、不持久化、不提权。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：RegDeleteTreeW 与令牌查询所需声明
#endif
#include <windows.h>
#include <objbase.h>         // COM 基础类型、MIDL_INTERFACE、CoCreateInstance
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <map>
#include <new>
#include <string>
#include <utility>
#include <vector>
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "uuid.lib")
// 编译期默认宏（D02 第 2.1、6.1 节最低优先级）；自建路径，不使用真实主机目录。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_SELF_DLL_DEFAULT
#define CSKF_SELF_DLL_DEFAULT "./ScheduleServiceImpl.dll"
#endif
#ifndef CSKF_BACKUP_REG_DEFAULT
#define CSKF_BACKUP_REG_DEFAULT "./schedule_clsid_backup.reg"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
namespace {
// 固定目标：需求行指定的 Schedule.Service CLSID，不接受运行时改写以防指向真实在用组件。
constexpr const wchar_t* kClsidText = L"{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}";
// HKCU 相对路径与 reg.exe 使用的展示路径；本卡绝不写 HKLM 或 HKCR 本体。
constexpr const wchar_t* kRegRelPath = L"Software\\Classes\\CLSID\\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}";
constexpr const wchar_t* kRegDisplayPath = L"HKCU\\Software\\Classes\\CLSID\\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}";
constexpr const wchar_t* kInprocSub = L"InprocServer32";
constexpr const wchar_t* kThreading = L"ThreadingModel";
constexpr const wchar_t* kThreadingValue = L"Both";
constexpr ULONG kLabMarkerValue = 0x43534B46u;  // 'CSKF'：自建标记，非凭据
constexpr DWORD kMaxCfgBytes = 1048576, kMaxPathChars = 260, kMaxPeBytes = 67108864;
const CLSID kScheduleServiceClsid = {0x0F87369F, 0xA4E5, 0x4CFC,
                                     {0xBD, 0x3E, 0x73, 0xE6, 0x15, 0x45, 0x72, 0xDD}};
// 自建标记接口 IID，仅用于核对加载的是本卡 DLL；PowerShell 不请求此接口。
const IID IID_ICskfLabMarker = {0x5B7E2310, 0x0000, 0x4000,
                                {0x80, 0x00, 0x00, 0x00, 0x00, 0x00, 0x02, 0x31}};
MIDL_INTERFACE("5B7E2310-0000-4000-8000-000000000231")
ICskfLabMarker : public IUnknown {
public:
    virtual HRESULT STDMETHODCALLTYPE GetMarker(ULONG* value) = 0;
};
// CardError：受控异常，code 取 D02 第 5.1 节退出码 0-4，shortCode 取第 5.2 节短码。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
// LogCtx：本卡声明的扩展日志字段；空串或负数表示该字段不适用并省略。
struct LogCtx {
    std::string targetClsid, regPath, dllPath, backupReg, hresult;
    long long bytes = -1;
    int durationMs = -1;
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
#ifndef CSKF_BUILD_IMPL_DLL
```
条件：见卡头前提；以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译；宏在包含 `windows.h` 前生效；客户端与 DLL 两种构建共享本段。  
检测/噪声：无独立行为，随主流程（配置、注册表、COM 激活）触发；本段只有编译期声明与静态存储，不产生系统事件。

### 2. 日志级别、JSON Lines 输出与 Win32 文本辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志与 Win32 文本辅助：`levelOf` 映射级别阈值，`jsonEscape` 转义消息字段，`utcNow` 生成带 `Z` 的 UTC 毫秒时间戳，`emitLog` 按阈值写出固定字段与本卡扩展字段，`toWide`/`toUtf8`/`winErr`/`hrHex` 分别服务编码转换与错误码展示。

```cpp
// ScheduleServiceCom.cpp 第 2/16 段：日志级别、JSON Lines 输出与 Win32 文本辅助
// levelOf：把级别名映射为 0..3；输入为配置值或日志常量，返回 -1 表示非法枚举。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符；不抛异常，UTF-8 原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：用 GetSystemTime 生成 RFC 3339 UTC 毫秒时间戳，固定带 Z 后缀。
std::string utcNow() {
    SYSTEMTIME st{}; GetSystemTime(&st);
    char b[40];
    std::snprintf(b, sizeof(b), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return b;
}
// emitLog：按 g_logLevel 过滤并写一行完整 JSON 对象；可选字段仅在有值时输出，不写 null 占位。
// 输入：级别数值与名称、事件名、D02 结果码 rc、单行 msg、可选 err 文本与 LogCtx 扩展字段。
// 失败分支：不抛异常；stderr 写失败时静默返回，避免影响主流程回滚。
void emitLog(int level, const char* lvlName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, const LogCtx* ctx = nullptr) {
    if (level < g_logLevel) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + lvlName +
                       "\",\"component\":\"schedule_com\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
                       ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    if (err && *err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (ctx) {
        // 扩展字段逐项判空；hresult 为十六进制文本，bytes/duration_ms 为非负整数。
        if (!ctx->targetClsid.empty()) line += ",\"target_clsid\":\"" + jsonEscape(ctx->targetClsid) + "\"";
        if (!ctx->regPath.empty()) line += ",\"reg_path\":\"" + jsonEscape(ctx->regPath) + "\"";
        if (!ctx->dllPath.empty()) line += ",\"dll_path\":\"" + jsonEscape(ctx->dllPath) + "\"";
        if (!ctx->backupReg.empty()) line += ",\"backup_reg\":\"" + jsonEscape(ctx->backupReg) + "\"";
        if (!ctx->hresult.empty()) line += ",\"hresult\":\"" + jsonEscape(ctx->hresult) + "\"";
        if (ctx->bytes >= 0) line += ",\"bytes\":" + std::to_string(ctx->bytes);
        if (ctx->durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(ctx->durationMs);
    }
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}
// toWide：UTF-8 窄串转宽串；输入来自已校验的配置或固定常量，非法 UTF-8 按校验失败退出 3。
std::wstring toWide(const std::string& s) {
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) throw CardError(3, "E_VERIFY", "invalid UTF-8 in path or text");
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), &w[0], n);
    return w;
}
// toUtf8：宽串转 UTF-8；用于把固定宽字符 CLSID/路径写入日志扩展字段。
std::string toUtf8(const std::wstring& w) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) throw CardError(2, "E_INTERNAL", "WideCharToMultiByte failed");
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), &s[0], n, nullptr, nullptr);
    return s;
}
// winErr：把 GetLastError 数值格式化为可读短文本，不含主机名与用户路径。
std::string winErr(DWORD e) {
    char b[48]; std::snprintf(b, sizeof(b), "win32=%lu", static_cast<unsigned long>(e)); return b;
}
// hrHex：把 HRESULT 格式化为 0xXXXXXXXX 文本，供 com.activate 的 hresult 扩展字段使用。
std::string hrHex(HRESULT hr) {
    char b[24]; std::snprintf(b, sizeof(b), "0x%08lX", static_cast<unsigned long>(hr)); return b;
}
```
条件：见卡头前提；`stderr` 由调用方重定向到仅当前用户可读写的受控文件；`emitLog` 只输出本卡声明的五个扩展字段。  
检测/噪声：无独立系统行为，随调用方业务事件输出；日志行不含令牌、载荷、配置原文与真实主机信息，不是主机遥测。

### 3. 严格 JSON 对象解析

本段实现扁平 JSON 对象解析 `parseFlatJson`：先用 `MultiByteToWideChar(..., MB_ERR_INVALID_CHARS)` 拒绝非 UTF-8，再逐字符解析字符串键与字符串值，拒绝 BOM、重复键、控制字符、非法转义与尾随内容；非字符串已知字段留待配置层按 `E_VERIFY` 处理，未知字段只收集字段名供 WARN 输出。

```cpp
// ScheduleServiceCom.cpp 第 3/16 段：严格 JSON 对象解析
// CfgPairs：扁平字符串键值表与未知字段名列表；本卡配置字段均为字符串。
struct CfgPairs {
    std::map<std::string, std::string> values;
    std::vector<std::string> unknown;
};
// appendUtf8：把 BMP 码点编码为 1-3 字节 UTF-8；代理项由调用方拒绝，避免非法序列。
void appendUtf8(std::string& out, unsigned cp) {
    if (cp < 0x80) out += static_cast<char>(cp);
    else if (cp < 0x800) {
        out += static_cast<char>(0xC0 | (cp >> 6));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    } else {
        out += static_cast<char>(0xE0 | (cp >> 12));
        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    }
}
// parseJsonString：从 pos（须指向开头引号）解析一个 JSON 字符串，返回 UTF-8 内容并推进 pos。
// 失败分支：非法控制字符、未终止字符串、未知转义或孤立代理项均抛 E_JSON(3)。
std::string parseJsonString(const std::string& s, size_t& pos) {
    if (pos >= s.size() || s[pos] != '"') throw CardError(3, "E_JSON", "expected string");
    ++pos;
    std::string out;
    while (pos < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[pos++]);
        if (c == '"') return out;
        if (c < 0x20) throw CardError(3, "E_JSON", "unescaped control char in string");
        if (c != '\\') { out += static_cast<char>(c); continue; }
        if (pos >= s.size()) throw CardError(3, "E_JSON", "unterminated escape");
        char e = s[pos++];
        if (e == '"' || e == '\\' || e == '/') out += e;
        else if (e == 'b') out += '\b';
        else if (e == 'f') out += '\f';
        else if (e == 'n') out += '\n';
        else if (e == 'r') out += '\r';
        else if (e == 't') out += '\t';
        else if (e == 'u') {
            // 四位十六进制码点；拒绝 UTF-16 代理项，避免与后续字符拼出无效 UTF-8。
            if (pos + 4 > s.size()) throw CardError(3, "E_JSON", "truncated \\u escape");
            unsigned cp = 0;
            for (int i = 0; i < 4; ++i) {
                unsigned char h = static_cast<unsigned char>(s[pos++]);
                unsigned d = (h >= '0' && h <= '9') ? h - '0' :
                             (h >= 'a' && h <= 'f') ? h - 'a' + 10 :
                             (h >= 'A' && h <= 'F') ? h - 'A' + 10 : 16;
                if (d > 15) throw CardError(3, "E_JSON", "invalid \\u hex");
                cp = cp * 16 + d;
            }
            if (cp >= 0xD800 && cp <= 0xDFFF) throw CardError(3, "E_JSON", "surrogate \\u rejected");
            appendUtf8(out, cp);
        } else throw CardError(3, "E_JSON", "unknown escape");
    }
    throw CardError(3, "E_JSON", "unterminated string");
}
// parseFlatJson：解析顶层对象；只接受字符串值，重复键与尾随内容按 E_JSON 拒绝。
// 输入：≤1 MiB 的 UTF-8 文本；输出：键值表与未知字段名；遇到非字符串值抛 E_VERIFY(3)。
CfgPairs parseFlatJson(const std::string& text) {
    // UTF-8 合法性与 BOM 检查；BOM 在 D02 中明确禁止。
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
        throw CardError(3, "E_JSON", "UTF-8 BOM rejected");
    if (text.empty() || MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS,
            text.data(), static_cast<int>(text.size()), nullptr, 0) == 0)
        throw CardError(3, "E_JSON", "empty or non-UTF-8 config");
    size_t pos = 0;
    auto skipWs = [&]() { while (pos < text.size() && (text[pos] == ' ' || text[pos] == '\t' ||
                            text[pos] == '\r' || text[pos] == '\n')) ++pos; };
    CfgPairs out;
    skipWs();
    if (pos >= text.size() || text[pos] != '{') throw CardError(3, "E_JSON", "top level not object");
    ++pos; skipWs();
    if (pos < text.size() && text[pos] == '}') { ++pos; skipWs();
        if (pos != text.size()) throw CardError(3, "E_JSON", "trailing content");
        return out; }
    for (;;) {
        skipWs();
        std::string key = parseJsonString(text, pos);
        skipWs();
        if (pos >= text.size() || text[pos] != ':') throw CardError(3, "E_JSON", "expected colon");
        ++pos; skipWs();
        if (pos >= text.size() || text[pos] != '"')
            throw CardError(3, "E_VERIFY", "config value must be string: " + key.substr(0, 64));
        std::string val = parseJsonString(text, pos);
        if (!out.values.emplace(key, val).second) throw CardError(3, "E_JSON", "duplicate key");
        skipWs();
        if (pos >= text.size()) throw CardError(3, "E_JSON", "unterminated object");
        if (text[pos] == ',') { ++pos; continue; }
        if (text[pos] == '}') { ++pos; break; }
        throw CardError(3, "E_JSON", "expected comma or closing brace");
    }
    skipWs();
    if (pos != text.size()) throw CardError(3, "E_JSON", "trailing content");
    for (const auto& kv : out.values) {
        if (kv.first != "self_dll" && kv.first != "backup_reg" && kv.first != "log_level")
            out.unknown.push_back(kv.first);
    }
    return out;
}
```
条件：见卡头前提；仅解析 ≤1 MiB 的 UTF-8 扁平对象配置，本卡三个已知字段均为字符串；不支持嵌套对象与数组。  
检测/噪声：纯内存解析，不读注册表、不启动 `reg.exe`；未知字段仅记录字段名的 WARN，不打印字段值。

### 4. 命令行参数解析与动作分派结构

本段定义 `Action` 枚举与 `Options` 结构，并实现 `parseArgs`：要求动作互斥、数值与枚举选项有值、`--restore-mode` 仅接受 `delete`/`import`，并记录哪些路径由命令行显式给出以便后续四层合并。

```cpp
// ScheduleServiceCom.cpp 第 4/16 段：命令行参数解析与动作分派结构
enum class Action { Selftest, Apply, Backup, Query, Activate, Restore, Cleanup };
// Options：命令行层取值与显式标记；显式标记用于覆盖环境变量与 JSON 层。
struct Options {
    Action action = Action::Selftest;
    std::string configPath, selfDll, backupReg, logLevel, restoreMode = "delete";
    bool explicitConfig = false, explicitSelfDll = false, explicitBackupReg = false;
    bool explicitLogLevel = false, showHelp = false;
};
// parseArgs：解析 argv，输入为命令行参数；返回 Options，失败或未匹配动作抛 E_ARG(1)。
// 失败分支：未知参数、缺值、空值、多个动作冲突或 --restore-mode 非枚举均退出 1。
Options parseArgs(int argc, char** argv) {
    Options o;
    bool hasAction = false;
    auto setAction = [&](Action a) {
        // 同时指定多个动作会导致执行范围不明，统一按 E_ARG 拒绝。
        if (hasAction) throw CardError(1, "E_ARG", "multiple actions specified");
        o.action = a; hasAction = true;
    };
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto valueOf = [&]() -> std::string {
            // 取紧邻的下一个参数；不存在或以 '-' 开头视为缺值，本卡路径不允许以 '-' 开头。
            if (i + 1 >= argc || argv[i + 1][0] == '-')
                throw CardError(1, "E_ARG", "missing value for " + a);
            return std::string(argv[++i]);
        };
        if (a == "--help") o.showHelp = true;
        else if (a == "--selftest") setAction(Action::Selftest);
        else if (a == "--apply") setAction(Action::Apply);
        else if (a == "--backup") setAction(Action::Backup);
        else if (a == "--query") setAction(Action::Query);
        else if (a == "--activate") setAction(Action::Activate);
        else if (a == "--restore") setAction(Action::Restore);
        else if (a == "--cleanup") setAction(Action::Cleanup);
        else if (a == "--config") { o.configPath = valueOf(); o.explicitConfig = true; }
        else if (a == "--self-dll") { o.selfDll = valueOf(); o.explicitSelfDll = true; }
        else if (a == "--backup-reg") { o.backupReg = valueOf(); o.explicitBackupReg = true; }
        else if (a == "--log-level") { o.logLevel = valueOf(); o.explicitLogLevel = true; }
        else if (a == "--restore-mode") {
            o.restoreMode = valueOf();
            // 恢复模式只有 delete（清单行 reg delete）与 import（清单行 reg import）两种。
            if (o.restoreMode != "delete" && o.restoreMode != "import")
                throw CardError(1, "E_ARG", "--restore-mode must be delete or import");
        } else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    return o;
}
```
条件：见卡头前提；`--restore-mode` 只在 `--restore` 时有实际意义；路径参数不允许以 `-` 开头，避免与选项混淆。  
检测/噪声：只读 `argv`，不访问注册表、配置文件或 DLL；`--help` 不产生业务日志。

### 5. 四层配置合并与路径语法校验

本段实现 `readFileUtf8`、`envUtf8`、`validatePathArg`、`absolutePath` 与 `loadConfig`：按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期宏」合并四个占位符，校验路径语法、扩展名、长度与 `log_level` 枚举，并设置 `g_logLevel`。

```cpp
// ScheduleServiceCom.cpp 第 5/16 段：四层配置合并与路径语法校验
// readFileUtf8：以只读共享方式读 ≤maxBytes 的文件文本；失败时把 GetLastError 写入 err。
// 输入：宽字符路径与上限；输出：原始字节文本；抛 E_ARG/E_PERM/E_INTERNAL/E_JSON。
std::string readFileUtf8(const std::wstring& path, DWORD maxBytes, DWORD& err) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { err = GetLastError(); return std::string(); }
    std::string data;
    BYTE buf[4096]; DWORD got = 0;
    for (;;) {
        // 分块读取，累计超过上限立即停止，防止大文件耗尽内存。
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) { err = GetLastError(); CloseHandle(h); return std::string(); }
        if (got == 0) break;
        if (data.size() + got > maxBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
        data.append(reinterpret_cast<const char*>(buf), got);
    }
    CloseHandle(h); err = ERROR_SUCCESS; return data;
}
// envUtf8：读取 CSKF_* 环境变量；未设置或空串返回空串（按 D02 视为未设置）。
std::string envUtf8(const char* name) {
    DWORD n = GetEnvironmentVariableA(name, nullptr, 0);
    if (n == 0) return std::string();
    std::string v(n - 1, '\0');
    if (GetEnvironmentVariableA(name, &v[0], n) == 0) return std::string();
    return v;
}
// validatePathArg：拒绝空值、超长、目录穿越与危险字符，并强制要求指定扩展名。
// 输入：原始路径与 ".dll"/".reg" 扩展名；输出：原样路径；非法抛 E_ARG(1)。
std::string validatePathArg(const std::string& raw, const char* ext) {
    if (raw.empty() || raw.size() > kMaxPathChars)
        throw CardError(1, "E_ARG", "path empty or longer than 260 chars");
    if (raw.find("..") != std::string::npos)
        throw CardError(1, "E_ARG", "path traversal rejected");
    const std::string lowerExt = ext;
    if (raw.size() < lowerExt.size() ||
        raw.compare(raw.size() - lowerExt.size(), lowerExt.size(), lowerExt) != 0)
        throw CardError(1, "E_ARG", "path must end with " + lowerExt);
    bool driveColon = raw.size() >= 2 && raw[1] == ':';
    for (size_t i = 0; i < raw.size(); ++i) {
        // 只允许盘符位置出现冒号；过滤引号、通配符、尖括号、竖线与控制字符。
        unsigned char c = static_cast<unsigned char>(raw[i]);
        if (c < 0x20 || c == '"' || c == '<' || c == '>' || c == '|' || c == '?' || c == '*' ||
            (c == ':' && !(driveColon && i == 1)))
            throw CardError(1, "E_ARG", "path contains forbidden character");
    }
    return raw;
}
// absolutePath：把相对路径基于进程当前工作目录解析为绝对路径，并复验 260 字符上限。
std::wstring absolutePath(const std::string& raw) {
    std::wstring w = toWide(raw);
    std::vector<wchar_t> out(kMaxPathChars + 2, L'\0');
    DWORD n = GetFullPathNameW(w.c_str(), static_cast<DWORD>(out.size()), out.data(), nullptr);
    if (n == 0 || n > kMaxPathChars) throw CardError(1, "E_ARG", "absolute path invalid or too long");
    return std::wstring(out.data(), n);
}
// Config：四层合并后的最终配置；路径以原始形式保存，写注册表时才转绝对路径。
struct Config {
    std::string selfDll = CSKF_SELF_DLL_DEFAULT;
    std::string backupReg = CSKF_BACKUP_REG_DEFAULT;
    std::string logLevel = CSKF_LOG_LEVEL_DEFAULT;
    bool explicitConfig = false;
};
// loadConfig：合并 CLI > 环境变量 > JSON > 编译宏，校验级别与路径并设置 g_logLevel。
// 失败分支：显式配置不存在 E_ARG(1)、读取被拒 E_PERM(4)、JSON 非法 E_JSON(3)、类型不符 E_VERIFY(3)。
Config loadConfig(const Options& o) {
    Config c;
    c.explicitConfig = o.explicitConfig;
    std::string cfgRaw = o.explicitConfig ? o.configPath : envUtf8("CSKF_CONFIG");
    bool explicitCfg = o.explicitConfig || !cfgRaw.empty();
    std::wstring cfgPath = absolutePath(explicitCfg ? cfgRaw : CSKF_CONFIG_DEFAULT);
    DWORD err = ERROR_SUCCESS;
    std::string text;
    try { text = readFileUtf8(cfgPath, kMaxCfgBytes, err); }
    catch (const CardError&) { throw; }
    if (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND) {
        if (explicitCfg) throw CardError(1, "E_ARG", "explicit --config not found");
        emitLog(2, "WARN", "config.default_missing", 1, "default config missing; skipped");
    } else if (err == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
    else if (err != ERROR_SUCCESS) throw CardError(2, "E_INTERNAL", "config read failed: " + winErr(err));
    else {
        CfgPairs p = parseFlatJson(text);
        for (const std::string& f : p.unknown)
            emitLog(2, "WARN", "config.unknown_field", 1, "unknown config field ignored: " + f.substr(0, 64));
        auto get = [&](const char* key, std::string& dst) {
            auto it = p.values.find(key);
            if (it != p.values.end()) dst = it->second;
        };
        get("self_dll", c.selfDll); get("backup_reg", c.backupReg); get("log_level", c.logLevel);
    }
    // 命令行与环境变量按优先级覆盖 JSON 与宏；空环境变量视为未设置。
    if (!envUtf8("CSKF_SELF_DLL").empty()) c.selfDll = envUtf8("CSKF_SELF_DLL");
    if (!envUtf8("CSKF_BACKUP_REG").empty()) c.backupReg = envUtf8("CSKF_BACKUP_REG");
    if (!envUtf8("CSKF_LOG_LEVEL").empty()) c.logLevel = envUtf8("CSKF_LOG_LEVEL");
    if (o.explicitSelfDll) c.selfDll = o.selfDll;
    if (o.explicitBackupReg) c.backupReg = o.backupReg;
    if (o.explicitLogLevel) c.logLevel = o.logLevel;
    if (levelOf(c.logLevel.c_str()) < 0) throw CardError(1, "E_ARG", "invalid log_level enum");
    g_logLevel = levelOf(c.logLevel.c_str());
    validatePathArg(c.selfDll, ".dll");
    validatePathArg(c.backupReg, ".reg");
    return c;
}
```
条件：见卡头前提；`<CONFIG_FILE>` 显式路径不存在退出 1，默认路径不存在跳过 JSON 层；环境变量名与 D02 第 2.1 节一致。  
检测/噪声：只读本地配置文件与 `CSKF_*` 环境变量，不写注册表、不加载 DLL；`config.loaded` 仅输出合并后路径与级别。

### 6. 自备 DLL 的只读 PE 与导出表校验

本段实现 `inspectPeDll`：在不加载 DLL 的前提下读取文件（≤64 MiB），核对 MZ/PE 头、PE32+、`IMAGE_FILE_MACHINE_AMD64`、`IMAGE_FILE_DLL` 与导出目录中的 `DllGetClassObject`、`DllCanUnloadNow` 两个符号；首个失败原因写入 `why` 供调用方记录 `fatal`。

```cpp
// ScheduleServiceCom.cpp 第 6/16 段：自备 DLL 的只读 PE 与导出表校验
// readPeBytes：把 DLL 读入内存并限制 64 MiB；读取失败按权限或内部错误抛出。
std::vector<BYTE> readPeBytes(const std::wstring& path) {
    DWORD err = ERROR_SUCCESS;
    std::string raw = readFileUtf8(path, kMaxPeBytes, err);
    if (err == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "DLL read denied");
    if (err != ERROR_SUCCESS) throw CardError(1, "E_NOT_FOUND", "DLL missing or unreadable: " + winErr(err));
    return std::vector<BYTE>(raw.begin(), raw.end());
}
// rvaToOffset：把 PE 相对虚拟地址按节表换算为文件偏移；越界返回 false。
bool rvaToOffset(const IMAGE_NT_HEADERS64& nt, const BYTE* base, size_t size, DWORD rva, size_t& off) {
    IMAGE_SECTION_HEADER* sec = IMAGE_FIRST_SECTION(&nt);
    for (WORD i = 0; i < nt.FileHeader.NumberOfSections; ++i) {
        DWORD va = sec[i].VirtualAddress, span = std::max(sec[i].Misc.VirtualSize, sec[i].SizeOfRawData);
        if (rva >= va && rva < va + span && sec[i].PointerToRawData != 0) {
            off = static_cast<size_t>(sec[i].PointerToRawData) + (rva - va);
            return off < size;
        }
    }
    return false;
}
// findExport：在导出名称表中按 ASCII 比较目标符号；偏移越界立即返回 false。
bool findExport(const IMAGE_NT_HEADERS64& nt, const BYTE* base, size_t size, const char* name) {
    const IMAGE_DATA_DIRECTORY& dir = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    if (dir.VirtualAddress == 0 || dir.Size == 0) return false;
    size_t expOff = 0;
    if (!rvaToOffset(nt, base, size, dir.VirtualAddress, expOff)) return false;
    if (expOff + sizeof(IMAGE_EXPORT_DIRECTORY) > size) return false;
    const auto* exp = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(base + expOff);
    size_t namesOff = 0;
    if (!rvaToOffset(nt, base, size, exp->AddressOfNames, namesOff)) return false;
    if (exp->NumberOfNames > 65536 ||
        namesOff + static_cast<size_t>(exp->NumberOfNames) * sizeof(DWORD) > size) return false;
    const DWORD* names = reinterpret_cast<const DWORD*>(base + namesOff);
    for (DWORD i = 0; i < exp->NumberOfNames; ++i) {
        size_t sOff = 0;
        if (!rvaToOffset(nt, base, size, names[i], sOff)) continue;
        // 导出名是 NUL 结尾 ASCII；只在文件内扫描，避免无终止符导致越界读取。
        size_t limit = std::min(size - sOff, static_cast<size_t>(128));
        if (std::strncmp(reinterpret_cast<const char*>(base + sOff), name, limit) == 0) return true;
    }
    return false;
}
// inspectPeDll：只读核对 x64 PE DLL 与两个 COM 导出；输入绝对路径，输出首个失败原因 why。
// 失败分支：非 PE32+、非 AMD64、非 DLL 或缺导出时返回 false 并由调用方按 E_VERIFY(3) 退出。
bool inspectPeDll(const std::wstring& path, std::string& why) {
    std::vector<BYTE> pe = readPeBytes(path);
    const BYTE* base = pe.data(); size_t size = pe.size();
    if (size < sizeof(IMAGE_DOS_HEADER)) { why = "file too small"; return false; }
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) { why = "missing MZ signature"; return false; }
    if (dos->e_lfanew < 0 || static_cast<size_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64) > size) {
        why = "invalid PE header offset"; return false;
    }
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) { why = "missing PE signature"; return false; }
    if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { why = "not PE32+"; return false; }
    if (nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) { why = "not x64 (IMAGE_FILE_MACHINE_AMD64)"; return false; }
    if (!(nt->FileHeader.Characteristics & IMAGE_FILE_DLL)) { why = "not a DLL image"; return false; }
    if (nt->OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_EXPORT) {
        why = "no export directory"; return false;
    }
    if (!findExport(*nt, base, size, "DllGetClassObject")) { why = "missing DllGetClassObject"; return false; }
    if (!findExport(*nt, base, size, "DllCanUnloadNow")) { why = "missing DllCanUnloadNow"; return false; }
    why.clear(); return true;
}
```
条件：见卡头前提；`--selftest`/`--apply` 在写注册表前用本段只读核对位数与导出，不调用 `LoadLibraryW`；路径为解析后的绝对路径。  
检测/噪声：只读 DLL 文件字节，不加载映像、不产生 Sysmon 7；读取失败按权限（4）或不存在（1）分类，不写注册表。

### 7. 注册表快照与 `reg.exe` 命令封装

本段定义 `RegValue`/`RegSnapshot`，用 Win32 API 只读捕获 HKCU 目标 CLSID 键及 `InprocServer32` 默认值与 `ThreadingModel` 的存在性、类型和数据，供写入前备份与回滚后复验；`runRegTool` 直接启动系统 `reg.exe`（不经 shell）执行 `export`/`import`/`delete`，返回其退出码。

```cpp
// ScheduleServiceCom.cpp 第 7/16 段：注册表快照与 reg.exe 命令封装
// RegValue：单个注册表值的存在性、类型与宽字符数据；缺失时 present=false。
struct RegValue {
    bool present = false;
    DWORD type = 0;
    std::wstring data;
};
// RegSnapshot：HKCU 目标 CLSID 键与 InprocServer32 子键的完整备份视图。
struct RegSnapshot {
    bool clsidKey = false, inprocKey = false;
    RegValue defVal, threadVal;
};
// queryValue：读取指定父键子键下的值（name 为 nullptr 时读默认值）；不存在返回 present=false。
// 失败分支：拒绝访问抛 E_PERM(4)，其他 Win32 错误抛 E_INTERNAL(2)。
bool queryValue(HKEY parent, const std::wstring& sub, const wchar_t* name, RegValue& out) {
    HKEY h = nullptr;
    DWORD rc = RegOpenKeyExW(parent, sub.c_str(), 0, KEY_READ, &h);
    if (rc == ERROR_FILE_NOT_FOUND) { out = RegValue{}; return false; }
    if (rc == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "registry read denied: " + winErr(rc));
    if (rc != ERROR_SUCCESS) throw CardError(2, "E_INTERNAL", "RegOpenKeyExW failed: " + winErr(rc));
    DWORD type = 0, bytes = 0;
    rc = RegQueryValueExW(h, name, nullptr, &type, nullptr, &bytes);
    if (rc == ERROR_FILE_NOT_FOUND) { RegCloseKey(h); out = RegValue{}; return false; }
    if (rc == ERROR_ACCESS_DENIED) { RegCloseKey(h); throw CardError(4, "E_PERM", "registry value read denied"); }
    if (rc != ERROR_SUCCESS) { RegCloseKey(h); throw CardError(2, "E_INTERNAL", "RegQueryValueExW failed: " + winErr(rc)); }
    std::wstring data;
    if (bytes > 0) {
        // 先按字节数分配宽字符缓冲；REG_SZ 末尾通常含 NUL，转换时按实际字节数截断。
        std::vector<wchar_t> buf(bytes / sizeof(wchar_t) + 1, L'\0');
        rc = RegQueryValueExW(h, name, nullptr, &type, reinterpret_cast<BYTE*>(buf.data()), &bytes);
        if (rc != ERROR_SUCCESS) { RegCloseKey(h); throw CardError(2, "E_INTERNAL", "RegQueryValueExW data failed"); }
        data.assign(buf.data(), bytes / sizeof(wchar_t));
        if (!data.empty() && data.back() == L'\0') data.pop_back();
    }
    RegCloseKey(h);
    out.present = true; out.type = type; out.data = data;
    return true;
}
// captureSnapshot：捕获 HKCU 目标键与 InprocServer32 的只读状态；不创建任何键。
RegSnapshot captureSnapshot() {
    RegSnapshot s;
    HKEY h = nullptr;
    DWORD rc = RegOpenKeyExW(HKEY_CURRENT_USER, kRegRelPath, 0, KEY_READ, &h);
    if (rc == ERROR_FILE_NOT_FOUND) return s;  // 目标键原本不存在，无既有 HKCU 覆盖
    if (rc == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "HKCU CLSID read denied");
    if (rc != ERROR_SUCCESS) throw CardError(2, "E_INTERNAL", "HKCU CLSID open failed: " + winErr(rc));
    RegCloseKey(h);
    s.clsidKey = true;
    std::wstring inproc = std::wstring(kRegRelPath) + L"\\" + kInprocSub;
    HKEY hi = nullptr;
    DWORD ri = RegOpenKeyExW(HKEY_CURRENT_USER, inproc.c_str(), 0, KEY_READ, &hi);
    if (ri == ERROR_FILE_NOT_FOUND) return s;
    if (ri == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "InprocServer32 read denied");
    if (ri != ERROR_SUCCESS) throw CardError(2, "E_INTERNAL", "InprocServer32 open failed: " + winErr(ri));
    RegCloseKey(hi);
    s.inprocKey = true;
    queryValue(HKEY_CURRENT_USER, inproc, nullptr, s.defVal);
    queryValue(HKEY_CURRENT_USER, inproc, kThreading, s.threadVal);
    return s;
}
// equalSnap：逐字段比较两个快照；类型、数据与存在性全部一致才返回 true。
bool equalSnap(const RegSnapshot& a, const RegSnapshot& b) {
    auto eqVal = [](const RegValue& x, const RegValue& y) {
        return x.present == y.present && x.type == y.type && x.data == y.data;
    };
    return a.clsidKey == b.clsidKey && a.inprocKey == b.inprocKey &&
           eqVal(a.defVal, b.defVal) && eqVal(a.threadVal, b.threadVal);
}
// runRegTool：直接启动 System32\reg.exe 执行 args（不经 shell），等待最多 30 秒。
// 输入：形如 L"export \"HKCU\\...\" \"<BACKUP_REG>\" /y" 的参数串；返回进程退出码，-1 表示启动失败。
int runRegTool(const std::wstring& args) {
    wchar_t sysDir[MAX_PATH]{};
    UINT n = GetSystemDirectoryW(sysDir, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return -1;
    std::wstring exe = std::wstring(sysDir) + L"\\reg.exe";
    std::wstring cmd = L"\"" + exe + L"\" " + args;
    STARTUPINFOW si{}; PROCESS_INFORMATION pi{};
    si.cb = sizeof(si);
    // CREATE_NO_WINDOW 隐藏控制台窗口；lpCommandLine 使用可写缓冲，符合 CreateProcessW 要求。
    if (!CreateProcessW(exe.c_str(), &cmd[0], nullptr, nullptr, FALSE, CREATE_NO_WINDOW,
                        nullptr, nullptr, &si, &pi)) return -1;
    DWORD rc = static_cast<DWORD>(-1);
    if (WaitForSingleObject(pi.hProcess, 30000) == WAIT_OBJECT_0) GetExitCodeProcess(pi.hProcess, &rc);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    return static_cast<int>(rc);
}
```
条件：见卡头前提；`reg.exe` 位于 System32，路径与 `<BACKUP_REG>` 均由 `validatePathArg`/`absolutePath` 校验后拼入参数串，不含未转义外部输入。  
检测/噪声：`captureSnapshot` 只读注册表，不产生 Sysmon 12/13；`runRegTool` 启动 `reg.exe` 会产生 Sysmon 1 进程创建（命令行含 `export`/`import`/`delete` 与 HKCU CLSID 路径）及对应的 12/13/14 事件。

### 8. 备份导出与 RAII 回滚对象

本段实现 `doBackup`（条件执行 `reg export ... <BACKUP_REG>`）与 `RegRollback`：`Arm()` 在写入前登记快照，写入后无论成功、激活失败或异常，都按「本次新建键则 `reg delete ... /f`；既有键且有备份则 `reg import <BACKUP_REG>`；否则逐值恢复」三种分支回滚，并可选按快照复验一致性。

```cpp
// ScheduleServiceCom.cpp 第 8/16 段：备份导出与 RAII 回滚对象
// doBackup：若 HKCU 目标键已存在则执行 reg export 到 absBackup；不存在时记录跳过。
// 输入：配置、解析后的备份绝对路径、日志上下文；输出：backupMade 标记；失败抛 E_INTERNAL(2)。
void doBackup(const Config& cfg, const std::wstring& absBackup, const LogCtx& ctx, bool& backupMade) {
    (void)cfg;
    backupMade = false;
    RegSnapshot before = captureSnapshot();
    if (!before.clsidKey) {
        // reg export 对不存在的键返回 1；这种情形表示无既有覆盖，不造假的 .reg 文件。
        emitLog(1, "INFO", "reg.backup", 0,
                "HKCU CLSID key absent; reg export skipped", nullptr, &ctx);
        return;
    }
    std::wstring args = L"export \"" + std::wstring(kRegDisplayPath) + L"\" \"" + absBackup + L"\" /y";
    int rc = runRegTool(args);
    if (rc != 0) {
        emitLog(3, "ERROR", "reg.backup", 2, "reg export failed");
        throw CardError(2, "E_INTERNAL", "reg export failed: rc=" + std::to_string(rc));
    }
    backupMade = true;
    emitLog(1, "INFO", "reg.backup", 0, "HKCU CLSID key exported before write", nullptr, &ctx);
}
// RegRollback：写注册表前的 RAII 守卫；析构时尽最大努力恢复，避免强退留下半写入状态。
class RegRollback {
public:
    RegRollback(const std::wstring& absBackup, const RegSnapshot& before)
        : absBackup_(absBackup), before_(before) {}
    ~RegRollback() {
        // 析构不得抛异常；若异常路径来不及恢复，记 WARN 并交由清理步骤兜底。
        if (!armed_) return;
        try { Restore(false, false); }
        catch (const std::exception& e) { emitLog(2, "WARN", "reg.restore", 2, std::string("rollback failed: ") + e.what()); }
    }
    void Arm() { armed_ = true; }
    // Restore：按备份策略恢复 HKCU 状态；verify=true 时逐字段复验，不一致抛 E_VERIFY(3)。
    void Restore(bool verify, bool useRegImport) {
        if (!armed_) return;
        armed_ = false;
        if (!before_.clsidKey) {
            // 键由本卡新建：直接执行清单行的 reg delete ... /f；失败时退回 RegDeleteTreeW。
            int rc = runRegTool(L"delete \"" + std::wstring(kRegDisplayPath) + L"\" /f");
            if (rc != 0) {
                DWORD d = RegDeleteTreeW(HKEY_CURRENT_USER, kRegRelPath);
                if (d != ERROR_SUCCESS && d != ERROR_FILE_NOT_FOUND)
                    throw CardError(d == ERROR_ACCESS_DENIED ? 4 : 2,
                                    d == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                                    "rollback delete failed: " + winErr(d));
            }
            emitLog(1, "INFO", "reg.restore", 0, "newly created HKCU CLSID key removed via reg delete /f");
        } else if (useRegImport && !absBackup_.empty()) {
            // 原先已有 HKCU 键：用清单行的 reg import <BACKUP_REG> 还原整棵子树。
            int rc = runRegTool(L"import \"" + absBackup_ + L"\"");
            if (rc != 0) {
                emitLog(3, "ERROR", "reg.restore", 2, "reg import failed; falling back to value restore");
                restoreValues();
            } else emitLog(1, "INFO", "reg.restore", 0, "HKCU CLSID key restored via reg import");
        } else {
            restoreValues();
            emitLog(1, "INFO", "reg.restore", 0, "HKCU InprocServer32 values restored in place");
        }
        if (!verify) return;
        RegSnapshot after = captureSnapshot();
        if (!equalSnap(before_, after)) {
            emitLog(3, "ERROR", "reg.restore.verify", 3, "registry state differs from pre-write snapshot");
            throw CardError(3, "E_VERIFY", "registry restore verification failed");
        }
        emitLog(1, "INFO", "reg.restore.verify", 0, "registry restored and verified against snapshot");
    }
private:
    std::wstring absBackup_;    // 解析后的 <BACKUP_REG> 绝对路径
    RegSnapshot before_;        // 写入前快照
    bool armed_ = false;        // 仅 Arm() 后需要恢复
    // restoreValues：逐值恢复或删除；原本不存在的 InprocServer32 子键整体删除。
    // 失败分支：拒绝访问抛 E_PERM(4)，其他错误抛 E_INTERNAL(2)。
    void restoreValues() {
        std::wstring inproc = std::wstring(kRegRelPath) + L"\\" + kInprocSub;
        if (!before_.inprocKey) {
            DWORD d = RegDeleteKeyW(HKEY_CURRENT_USER, inproc.c_str());
            if (d != ERROR_SUCCESS && d != ERROR_FILE_NOT_FOUND)
                throw CardError(d == ERROR_ACCESS_DENIED ? 4 : 2,
                                d == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                                "InprocServer32 delete failed: " + winErr(d));
            return;
        }
        restoreOne(inproc, nullptr, before_.defVal);
        restoreOne(inproc, kThreading, before_.threadVal);
    }
    // restoreOne：按快照恢复单个值；快照中不存在则删除本次新增的值。
    void restoreOne(const std::wstring& sub, const wchar_t* name, const RegValue& v) {
        HKEY h = nullptr;
        DWORD d = RegOpenKeyExW(HKEY_CURRENT_USER, sub.c_str(), 0, KEY_SET_VALUE, &h);
        if (d != ERROR_SUCCESS)
            throw CardError(d == ERROR_ACCESS_DENIED ? 4 : 2,
                            d == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "open for restore failed: " + winErr(d));
        if (v.present) {
            // 仅恢复 REG_SZ 快照；其他类型在写入前已被拒绝覆盖。
            d = RegSetValueExW(h, name, 0, v.type,
                               reinterpret_cast<const BYTE*>(v.data.c_str()),
                               static_cast<DWORD>((v.data.size() + 1) * sizeof(wchar_t)));
        } else d = RegDeleteValueW(h, name);
        RegCloseKey(h);
        if (d != ERROR_SUCCESS && d != ERROR_FILE_NOT_FOUND)
            throw CardError(d == ERROR_ACCESS_DENIED ? 4 : 2,
                            d == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "value restore failed: " + winErr(d));
    }
};
```
条件：见卡头前提；`--apply` 在 `writeOverride` 之前必须调用 `Arm()`；`<BACKUP_REG>` 仅在 HKCU 键已存在时由 `reg export` 生成，恢复时按需选择 `reg import`。  
检测/噪声：`reg export`/`reg import`/`reg delete` 产生 Sysmon 1（`reg.exe` 进程创建）与 12/13/14 注册表事件；直接 Win32 恢复路径只产生 12/13/14，不产生子进程。

### 9. 注册表写入、HKLM 探测与权限上下文

本段实现 `writeOverride`（创建 HKCU `InprocServer32` 子键并写默认值 `<SELF_DLL>` 绝对路径与 `ThreadingModel=Both`）、`isElevated`（读取当前令牌 `TokenElevation`）、`probeHklm`（只读查看 HKLM 原 `InprocServer32` 以便对照 SYSTEM 上下文）与 `logRegState`。

```cpp
// ScheduleServiceCom.cpp 第 9/16 段：注册表写入、HKLM 探测与权限上下文
// writeOverride：写 HKCU CLSID\InprocServer32 默认值为 absDll、ThreadingModel=Both。
// 输入：解析后的绝对路径；输出：writtenBytes 累计写入字节数；失败抛 E_PERM(4) 或 E_INTERNAL(2)。
void writeOverride(const std::wstring& absDll, long long& writtenBytes) {
    writtenBytes = 0;
    HKEY hClsid = nullptr;
    DWORD d = RegCreateKeyExW(HKEY_CURRENT_USER, kRegRelPath, 0, nullptr, REG_OPTION_NON_VOLATILE,
                              KEY_CREATE_SUB_KEY | KEY_SET_VALUE, nullptr, &hClsid, nullptr);
    if (d == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "HKCU CLSID create denied");
    if (d != ERROR_SUCCESS) throw CardError(2, "E_INTERNAL", "HKCU CLSID create failed: " + winErr(d));
    HKEY hInproc = nullptr;
    // 只创建/写入 InprocServer32 子键，不触碰 HKLM、TreatAs 或 LocalServer32。
    d = RegCreateKeyExW(hClsid, kInprocSub, 0, nullptr, REG_OPTION_NON_VOLATILE,
                        KEY_SET_VALUE, nullptr, &hInproc, nullptr);
    if (d != ERROR_SUCCESS) { RegCloseKey(hClsid);
        throw CardError(d == ERROR_ACCESS_DENIED ? 4 : 2,
                        d == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "InprocServer32 create failed: " + winErr(d)); }
    DWORD dllBytes = static_cast<DWORD>((absDll.size() + 1) * sizeof(wchar_t));
    d = RegSetValueExW(hInproc, nullptr, 0, REG_SZ,
                       reinterpret_cast<const BYTE*>(absDll.c_str()), dllBytes);
    if (d != ERROR_SUCCESS) { RegCloseKey(hInproc); RegCloseKey(hClsid);
        throw CardError(d == ERROR_ACCESS_DENIED ? 4 : 2,
                        d == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "InprocServer32 default write failed: " + winErr(d)); }
    writtenBytes += dllBytes;
    DWORD modeBytes = static_cast<DWORD>((std::wcslen(kThreadingValue) + 1) * sizeof(wchar_t));
    d = RegSetValueExW(hInproc, kThreading, 0, REG_SZ,
                       reinterpret_cast<const BYTE*>(kThreadingValue), modeBytes);
    RegCloseKey(hInproc); RegCloseKey(hClsid);
    if (d != ERROR_SUCCESS)
        throw CardError(d == ERROR_ACCESS_DENIED ? 4 : 2,
                        d == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "ThreadingModel write failed: " + winErr(d));
    writtenBytes += modeBytes;
}
// isElevated：查询当前进程令牌的 TokenElevation；失败返回 false 仅作提示，不阻断只读动作。
bool isElevated() {
    HANDLE tok = nullptr;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &tok)) return false;
    DWORD elev = 0, ret = 0;
    BOOL ok = GetTokenInformation(tok, TokenElevation, &elev, sizeof(elev), &ret);
    CloseHandle(tok);
    return ok && elev != 0;
}
// probeHklm：只读探测 HKLM 上 Schedule.Service 的原 InprocServer32，用于解释 SYSTEM 不受覆盖。
void probeHklm(const LogCtx& ctx) {
    std::wstring hklm = L"SOFTWARE\\Classes\\CLSID\\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}\\" + std::wstring(kInprocSub);
    RegValue defVal, threadVal;
    bool exists = queryValue(HKEY_LOCAL_MACHINE, hklm, nullptr, defVal);
    queryValue(HKEY_LOCAL_MACHINE, hklm, kThreading, threadVal);
    std::string msg = "hklm_inproc_existed=" + std::string(exists ? "1" : "0") +
                      " hklm_threading=" + (threadVal.present ? toUtf8(threadVal.data) : "(none)");
    emitLog(1, "INFO", "machine.probe", 0, msg, nullptr, &ctx);
}
// logRegState：把当前 HKCU 快照的关键字段写为单行日志；不输出真实主机信息。
void logRegState(const char* event, const RegSnapshot& s, const LogCtx& ctx) {
    std::string msg = "hkcu_clsid_existed=" + std::string(s.clsidKey ? "1" : "0") +
                      " inproc_existed=" + std::string(s.inprocKey ? "1" : "0") +
                      " threading=" + (s.threadVal.present ? toUtf8(s.threadVal.data) : "(none)");
    emitLog(1, "INFO", event, 0, msg, nullptr, &ctx);
}
```
条件：见卡头前提；`writeOverride` 只在 HKCU 下创建 `InprocServer32` 并写两个 `REG_SZ` 值，绝不写 HKLM；调用方须已 `Arm()` 回滚对象。  
检测/噪声：`writeOverride` 产生 Sysmon 13（值设置，目标含 `\CLSID\{0F87369F-...}\InprocServer32`，`Details` 为 `(Default)` 与 `ThreadingModel`）与可能的 12（子键创建）；`probeHklm`/`isElevated` 只读无独立遥测。

### 10. COM 套间守卫、激活与失败分类

本段实现 `CoInitGuard`（仅在 `CoInitializeEx` 返回 `S_OK`/`S_FALSE` 时配对 `CoUninitialize`）、`comExitClass`（把 HRESULT 映射到 D02 退出码与短码）和 `activateAndVerify`（以 `CLSCTX_INPROC_SERVER` 激活固定 CLSID 并核对 `ICskfLabMarker::GetMarker`）。

```cpp
// ScheduleServiceCom.cpp 第 10/16 段：COM 套间守卫、激活与失败分类
// CoInitGuard：以 MTA 初始化当前线程 COM；ThreadingModel=Both 时服务器直接在 MTA 加载。
// 失败分支：RPC_E_CHANGED_MODE(0x80010106) 等返回非 S_OK/S_FALSE，析构不调用 CoUninitialize。
class CoInitGuard {
public:
    CoInitGuard() : hr_(CoInitializeEx(nullptr, COINIT_MULTITHREADED)) {}
    ~CoInitGuard() { if (hr_ == S_OK || hr_ == S_FALSE) CoUninitialize(); }
    HRESULT result() const { return hr_; }
private:
    HRESULT hr_;
};
// comExitClass：把激活相关 HRESULT 映射为 D02 退出码；3=E_VERIFY，4=E_PERM。
int comExitClass(HRESULT hr) {
    if (hr == E_ACCESSDENIED || hr == HRESULT_FROM_WIN32(ERROR_ACCESS_DENIED)) return 4;
    return 3;
}
// activateAndVerify：以 CLSCTX_INPROC_SERVER 触发 <SELF_DLL> 加载并核对自建标记。
// 输入：LogCtx（记录 hresult 扩展字段）；输出：成功返回 0 并记 com.activate INFO。
// 失败分支：0x80040111（CLASS_E_CLASSNOTAVAILABLE）、0x80040154、0x800700C1、0x8007007E、
//           0x80004002 等均记 ERROR com.activate 并按 E_VERIFY(3)/E_PERM(4) 抛出。
void activateAndVerify(const LogCtx& ctx) {
    CoInitGuard init;
    if (FAILED(init.result())) {
        LogCtx c = ctx; c.hresult = hrHex(init.result());
        emitLog(3, "ERROR", "com.init", 3, "CoInitializeEx failed", "E_VERIFY: apartment init failed", &c);
        throw CardError(3, "E_VERIFY", "CoInitializeEx failed: " + c.hresult);
    }
    ICskfLabMarker* marker = nullptr;
    DWORD t0 = GetTickCount();
    // 直接请求自建标记接口；若 DLL 未实现 IClassFactory 通常返回 0x80040111。
    HRESULT hr = CoCreateInstance(kScheduleServiceClsid, nullptr, CLSCTX_INPROC_SERVER,
                                  IID_ICskfLabMarker, reinterpret_cast<void**>(&marker));
    LogCtx c = ctx;
    c.hresult = hrHex(hr);
    c.durationMs = static_cast<int>(GetTickCount() - t0);
    if (FAILED(hr) || marker == nullptr) {
        // 注意：0x80040111 或 E_NOINTERFACE 时 DLL 可能已被 LoadLibraryW 映射（Sysmon 7 可见）。
        std::string err = std::string("E_VERIFY: CoCreateInstance failed ") + c.hresult;
        emitLog(3, "ERROR", "com.activate", comExitClass(hr), "in-proc activation failed", err.c_str(), &c);
        throw CardError(comExitClass(hr), comExitClass(hr) == 4 ? "E_PERM" : "E_VERIFY",
                        "CoCreateInstance failed: " + c.hresult);
    }
    ULONG v = 0;
    HRESULT mhr = marker->GetMarker(&v);
    marker->Release();
    if (SUCCEEDED(mhr) && v == kLabMarkerValue) {
        emitLog(1, "INFO", "com.activate", 0, "CoCreateInstance succeeded; marker=CSKF_LAB_SCHEDULE_IMPL",
                nullptr, &c);
        return;
    }
    // 标记不符说明加载的是 HKLM 原组件或其他实现，不能判为本卡自备 DLL 生效。
    c.hresult = hrHex(mhr);
    emitLog(3, "ERROR", "com.activate", 3, "DLL loaded but lab marker mismatch",
            "E_VERIFY: marker mismatch", &c);
    throw CardError(3, "E_VERIFY", "lab marker mismatch; HKCU override not effective");
}
```
条件：见卡头前提；`activateAndVerify` 只在已写 HKCU 覆盖或非提权触发上下文调用；`ThreadingModel=Both` 与 `COINIT_MULTITHREADED` 配套。  
检测/噪声：`CoCreateInstance` 成功或 `0x80040111`/`0x80004002` 失败时，只要 `LoadLibraryW` 发生，宿主进程即产生 Sysmon 7（`Image` 为非提权 `powershell.exe` 或自备客户端，`ImageLoaded` 指向 `<SELF_DLL>`）；失败码记入 `com.activate` 的 `hresult` 字段。

### 11. 只读动作：selftest、backup 与 query

本段实现三种只读动作：`doSelftest` 合并检查 CLSID、PE 位数/导出、HKLM 原注册与提权状态，不写任何状态；`doBackup` 包装第 8 段的 `reg export` 逻辑；`doQuery` 输出当前 HKCU/HKLM 对照状态，便于验证恢复或失败分支。

```cpp
// ScheduleServiceCom.cpp 第 11/16 段：只读动作 selftest、backup 与 query
// doSelftest：只读核对配置、DLL PE/导出、HKCU 与 HKLM 状态及提权标志；输出 stdout 摘要。
// 输入：Options/Config/LogCtx；失败分支：DLL 校验不通过抛 E_VERIFY(3) 或 E_NOT_FOUND(1)。
void doSelftest(const Options& o, const Config& cfg, const LogCtx& ctx) {
    (void)o;
    emitLog(1, "INFO", "selftest.begin", 0, "read-only selftest started", nullptr, &ctx);
    std::wstring absDll = absolutePath(cfg.selfDll);
    std::string why;
    if (!inspectPeDll(absDll, why)) {
        emitLog(3, "ERROR", "selftest.dll", 3, "DLL check failed: " + why);
        throw CardError(3, "E_VERIFY", "DLL check failed: " + why);
    }
    emitLog(1, "INFO", "selftest.dll", 0, "DLL is x64 PE32+ with DllGetClassObject and DllCanUnloadNow",
            nullptr, &ctx);
    bool elev = isElevated();
    emitLog(1, "INFO", "selftest.context", 0,
            std::string("elevated=") + (elev ? "1" : "0") +
            " note=SYSTEM Schedule service does not use interactive HKCU view", nullptr, &ctx);
    probeHklm(ctx);
    RegSnapshot s = captureSnapshot();
    logRegState("selftest.ok", s, ctx);
    std::printf("selftest ok: clsid=%s elevated=%d dll=x64 exports=2 hkcu_key=%d no_reg_write=1\n",
                toUtf8(kClsidText).c_str(), elev ? 1 : 0, s.clsidKey ? 1 : 0);
}
// doBackup：执行 reg export 到 <BACKUP_REG>；键不存在时仅记跳过，不产生 .reg 文件。
void doBackup(const Options& o, const Config& cfg, const LogCtx& ctx) {
    (void)o;
    bool made = false;
    doBackup(cfg, absolutePath(cfg.backupReg), ctx, made);
    emitLog(1, "INFO", "run.done", 0,
            std::string("backup completed: backup_made=") + (made ? "1" : "0"), nullptr, &ctx);
}
// doQuery：只读输出 HKCU 与 HKLM 对照状态及提权标志，验证回滚或跨用户失败分支。
void doQuery(const Options& o, const Config& cfg, const LogCtx& ctx) {
    (void)o; (void)cfg;
    RegSnapshot s = captureSnapshot();
    logRegState("reg.query", s, ctx);
    emitLog(1, "INFO", "reg.query", 0,
            "hkcu_default=" + (s.defVal.present ? toUtf8(s.defVal.data) : "(none)"), nullptr, &ctx);
    probeHklm(ctx);
    emitLog(1, "INFO", "run.done", 0,
            std::string("query completed: elevated=") + (isElevated() ? "1" : "0"), nullptr, &ctx);
}
```
条件：见卡头前提；`--selftest`/`--backup`/`--query` 不加载 `<SELF_DLL>`、不调用 `CoCreateInstance`；`--backup` 在 HKCU 键已存在时才会调用 `reg.exe`。  
检测/噪声：`selftest`/`query` 不写注册表，无 Sysmon 12/13；`backup` 产生 Sysmon 1（`reg.exe export`）与可能因读取产生的访问痕迹，不产生 7（镜像加载）。

### 12. 写动作：apply 与 activate

本段实现完整闭环 `doApply`（先 `reg export` 备份 → 捕获快照并 `Arm()` → 写 HKCU `InprocServer32` → `CoCreateInstance` 触发加载并核对标记 → 按备份/新建键分支回滚并复验）与单独触发动作 `doActivate`（只激活并核对标记，不写注册表）。

```cpp
// ScheduleServiceCom.cpp 第 12/16 段：写动作 apply 与 activate
// doApply：完整执行备份、写入、触发、回滚与复验，任何异常由 RegRollback 析构兜底。
// 输入：Options/Config/LogCtx；输出：成功返回 0 并记 run.done；失败按分类抛出 CardError。
void doApply(const Options& o, const Config& cfg, const LogCtx& ctx) {
    (void)o;
    std::wstring absDll = absolutePath(cfg.selfDll);
    std::wstring absBackup = absolutePath(cfg.backupReg);
    std::string why;
    if (!inspectPeDll(absDll, why)) {
        emitLog(3, "ERROR", "selftest.dll", 3, "DLL check failed: " + why);
        throw CardError(3, "E_VERIFY", "DLL check failed: " + why);
    }
    // 先备份再写：键已存在时生成 <BACKUP_REG>，不存在时记录跳过。
    bool made = false;
    doBackup(cfg, absBackup, ctx, made);
    RegSnapshot before = captureSnapshot();
    RegRollback rb(absBackup, before);
    rb.Arm();  // Arm 必须在任何写操作之前，确保异常路径也能恢复
    long long written = 0;
    writeOverride(absDll, written);
    LogCtx w = ctx;
    w.dllPath = toUtf8(absDll);
    w.bytes = written;
    emitLog(1, "INFO", "reg.write", 0, "HKCU InprocServer32 default and ThreadingModel=Both written",
            nullptr, &w);
    // 触发：自备非提权进程内客户端；PowerShell 触发命令见卡内调用链与检测观测。
    // 必须在覆盖仍生效时激活，否则 CoCreateInstance 会回落到 HKLM 原组件，标记校验失败。
    activateAndVerify(w);
    // 主动回滚并复验：若原先有 HKCU 键且已导出备份，用 reg import；否则用 reg delete /f 或逐值恢复。
    // 显式 Restore 后 armed_ 置 false，正常退出时析构不会重复恢复或误记 rollback failed。
    rb.Restore(true, made);
    emitLog(1, "INFO", "run.done", 0, "apply completed: DLL marker verified and registry restored",
            nullptr, &ctx);
}
// doActivate：只读触发一次 COM 激活并核对标记，用于验证当前生效的覆盖或失败分支。
void doActivate(const Options& o, const Config& cfg, const LogCtx& ctx) {
    (void)o; (void)cfg;
    activateAndVerify(ctx);
    emitLog(1, "INFO", "run.done", 0, "activate completed: lab marker verified", nullptr, &ctx);
}
```
条件：见卡头前提；`--apply` 仅写 HKCU 并自带回滚；`--activate` 假定调用方已自行写入覆盖，不修改注册表。  
检测/噪声：`--apply` 依次产生 Sysmon 1（`reg.exe export`/`delete` 或 `import`）、12/13（`InprocServer32` 写入与恢复）、7（客户端进程加载 `<SELF_DLL>`）；`--activate` 只产生 Sysmon 7 及可能的 COM 激活遥测，不写注册表。

### 13. 恢复动作：restore 与 cleanup

本段实现 `doRestore`（按 `--restore-mode` 执行清单行的 `reg delete ... /f` 或 `reg import <BACKUP_REG>`，并复验快照）与 `doCleanup`（只在默认值与 `ThreadingModel` 完全匹配本卡足迹时保守删除，不匹配即退出 3）。

```cpp
// ScheduleServiceCom.cpp 第 13/16 段：恢复动作 restore 与 cleanup
// doRestore：按 delete 或 import 模式恢复 HKCU 注册表；恢复后复验并记 reg.restore.verify。
// 输入：Options 中 restoreMode、Config 中 backupReg；失败分支：备份缺失 E_NOT_FOUND(1)、
//       既有键含其他值时拒绝 delete E_VERIFY(3)、reg.exe 失败 E_INTERNAL(2)。
void doRestore(const Options& o, const Config& cfg, const LogCtx& ctx) {
    RegSnapshot before = captureSnapshot();
    if (o.restoreMode == "import") {
        std::wstring absBackup = absolutePath(cfg.backupReg);
        // 仅检查 .reg 文件是否存在；reg import 自身负责解析内容与报错。
        DWORD attr = GetFileAttributesW(absBackup.c_str());
        if (attr == INVALID_FILE_ATTRIBUTES)
            throw CardError(1, "E_NOT_FOUND", "backup .reg missing: " + winErr(GetLastError()));
        int rc = runRegTool(L"import \"" + absBackup + L"\"");
        if (rc != 0) throw CardError(2, "E_INTERNAL", "reg import failed: rc=" + std::to_string(rc));
        emitLog(1, "INFO", "reg.restore", 0, "HKCU CLSID key restored via reg import", nullptr, &ctx);
    } else {
        // delete 模式会删除整个 CLSID 键；若其中已有非本卡值或子键则拒绝，避免误删他人配置。
        if (before.clsidKey && !before.inprocKey)
            throw CardError(3, "E_VERIFY", "HKCU CLSID key has other values; use reg import instead");
        int rc = runRegTool(L"delete \"" + std::wstring(kRegDisplayPath) + L"\" /f");
        if (rc != 0) throw CardError(2, "E_INTERNAL", "reg delete failed: rc=" + std::to_string(rc));
        emitLog(1, "INFO", "reg.restore", 0, "HKCU CLSID key removed via reg delete /f", nullptr, &ctx);
    }
    RegSnapshot after = captureSnapshot();
    logRegState("reg.restore.verify", after, ctx);
    emitLog(1, "INFO", "run.done", 0, "restore completed", nullptr, &ctx);
}
// doCleanup：仅当 HKCU InprocServer32 默认值与 ThreadingModel 完全等于本卡足迹时删除。
// 失败分支：足迹不匹配或类型不符记 WARN 并抛 E_VERIFY(3)，绝不强制删除未知值。
void doCleanup(const Options& o, const Config& cfg, const LogCtx& ctx) {
    (void)o;
    std::wstring absDll = absolutePath(cfg.selfDll);
    RegSnapshot s = captureSnapshot();
    if (!s.inprocKey || !s.defVal.present || s.defVal.type != REG_SZ || s.defVal.data != absDll ||
        !s.threadVal.present || s.threadVal.type != REG_SZ || s.threadVal.data != kThreadingValue) {
        // 足迹不一致可能是他人或真实组件注册，保守跳过并交回人工核对。
        emitLog(2, "WARN", "cleanup.done", 3, "footprint mismatch; nothing deleted", nullptr, &ctx);
        throw CardError(3, "E_VERIFY", "cleanup footprint mismatch; manual check required");
    }
    std::wstring inproc = std::wstring(kRegRelPath) + L"\\" + kInprocSub;
    HKEY h = nullptr;
    DWORD d = RegOpenKeyExW(HKEY_CURRENT_USER, inproc.c_str(), 0, KEY_SET_VALUE, &h);
    if (d != ERROR_SUCCESS)
        throw CardError(d == ERROR_ACCESS_DENIED ? 4 : 2,
                        d == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "cleanup open failed: " + winErr(d));
    d = RegDeleteValueW(h, nullptr);
    DWORD d2 = RegDeleteValueW(h, kThreading);
    RegCloseKey(h);
    if ((d != ERROR_SUCCESS && d != ERROR_FILE_NOT_FOUND) ||
        (d2 != ERROR_SUCCESS && d2 != ERROR_FILE_NOT_FOUND))
        throw CardError(2, "E_INTERNAL", "cleanup value delete failed");
    d = RegDeleteKeyW(HKEY_CURRENT_USER, inproc.c_str());
    if (d != ERROR_SUCCESS && d != ERROR_FILE_NOT_FOUND)
        throw CardError(d == ERROR_ACCESS_DENIED ? 4 : 2,
                        d == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "cleanup InprocServer32 delete failed");
    // 仅在父 CLSID 键无其他值与子键时删除空父键；非空则保留。
    HKEY hp = nullptr;
    if (RegOpenKeyExW(HKEY_CURRENT_USER, kRegRelPath, 0, KEY_READ, &hp) == ERROR_SUCCESS) {
        DWORD vals = 0, subs = 0;
        RegQueryInfoKeyW(hp, nullptr, nullptr, nullptr, &subs, nullptr, nullptr,
                         &vals, nullptr, nullptr, nullptr, nullptr);
        RegCloseKey(hp);
        if (vals == 0 && subs == 0) RegDeleteKeyW(HKEY_CURRENT_USER, kRegRelPath);
    }
    emitLog(1, "INFO", "cleanup.done", 0, "matching HKCU InprocServer32 footprint removed", nullptr, &ctx);
}
```
条件：见卡头前提；`--restore --restore-mode delete` 只适用于本卡新建的 CLSID 键；若原先已有 HKCU 键应使用 `--restore --restore-mode import` 加 `<BACKUP_REG>`。  
检测/噪声：`restore` 产生 Sysmon 1（`reg.exe import`/`delete`）与 12/13/14；`cleanup` 直接调用 Win32 删除，产生 12/13/14 但无 `reg.exe` 子进程。

### 14. 动作分派入口 run 与 main

本段实现 `run`：解析参数与配置、填充日志上下文、按 `Action` 分派到各动作；`main` 统一捕获 `CardError` 与标准/未知异常，输出 `fatal` 日志并返回 D02 退出码 0–4。段尾关闭匿名命名空间并进入 `#else` DLL 分支。

```cpp
// ScheduleServiceCom.cpp 第 14/16 段：动作分派入口 run 与 main
// run：四层配置合并后按 Action 分派；输入 argc/argv，输出 stdout 摘要与 stderr JSON Lines，返回 0-4。
int run(int argc, char** argv) {
    Options o = parseArgs(argc, argv);
    if (o.showHelp) {
        std::printf("usage: ScheduleServiceClient.exe [--selftest|--apply|--backup|--query|"
                    "--activate|--restore|--cleanup] [--config <file>] [--self-dll <dll>] "
                    "[--backup-reg <reg>] [--log-level <level>] [--restore-mode delete|import]\n");
        return 0;
    }
    Config cfg = loadConfig(o);
    LogCtx ctx;
    ctx.targetClsid = toUtf8(kClsidText);
    ctx.regPath = toUtf8(std::wstring(kRegDisplayPath) + L"\\" + kInprocSub);
    ctx.dllPath = cfg.selfDll;
    ctx.backupReg = cfg.backupReg;
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: self_dll=" + cfg.selfDll + " backup_reg=" + cfg.backupReg +
            " log_level=" + cfg.logLevel, nullptr, &ctx);
    switch (o.action) {
        case Action::Selftest: doSelftest(o, cfg, ctx); break;
        case Action::Backup:   doBackup(o, cfg, ctx); break;
        case Action::Query:    doQuery(o, cfg, ctx); break;
        case Action::Activate: doActivate(o, cfg, ctx); break;
        case Action::Apply:    doApply(o, cfg, ctx); break;
        case Action::Restore:  doRestore(o, cfg, ctx); break;
        case Action::Cleanup:  doCleanup(o, cfg, ctx); break;
    }
    return 0;
}
}  // namespace
// main：统一日志与退出码入口；CardError 原样透传 code/shortCode，其余异常归 E_INTERNAL(2)。
int main(int argc, char** argv) {
    LogCtx fatalCtx;
    fatalCtx.targetClsid = "{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}";
    try { return run(argc, argv); }
    catch (const CardError& e) {
        // 受控错误按 D02 第 5.1/5.2 节写 fatal 并返回 code。
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str(), &fatalCtx);
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底，不输出敏感内容。
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what(), &fatalCtx);
        return 2;
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception", nullptr, &fatalCtx);
        return 2;
    }
}
#else  // CSKF_BUILD_IMPL_DLL
// 以下为自备实现 DLL 分支；共享声明位于文件头匿名命名空间，在同一翻译单元内可见。
```
条件：见卡头前提；客户端与 DLL 两种构建互斥；`main` 只在客户端构建中存在。  
检测/噪声：客户端启动仅产生 Sysmon 1 进程创建与程序自产 `config.loaded`；`main` 的 `fatal` 日志按 `CardError` 分类输出 rc=0–4，不含 DLL 字节与凭据。

### 15. DLL 分支：DllMain、IClassFactory 与标记对象

本段在 `/DCSKF_BUILD_IMPL_DLL` 构建下实现 `DllMain`（只调用 `DisableThreadLibraryCalls`，不在加载器锁内做 COM 或 I/O）、最小测试对象 `CLabObject`（实现 `IUnknown` 与 `ICskfLabMarker`，对 `IDispatch` 返回 `E_NOINTERFACE`）与类工厂 `CClassFactory`（`CreateInstance` 拒绝聚合，按请求的 IID 返回对象）。

```cpp
// ScheduleServiceCom.cpp 第 15/16 段：DLL 分支 DllMain、IClassFactory 与标记对象
// 全局引用计数与类工厂锁计数；用 Interlocked* 维护，供 DllCanUnloadNow 判读。
LONG g_dllRefs = 0, g_lockCount = 0;
// DllMain：DLL_PROCESS_ATTACH 时只关闭线程通知；加载器锁内禁止 LoadLibrary/COM/文件 I/O。
BOOL APIENTRY DllMain(HMODULE hModule, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(hModule);
    return TRUE;
}
// CLabObject：最小 COM 对象，仅实现 IUnknown 与自建 ICskfLabMarker。
// QueryInterface 对 IDispatch 等接口返回 E_NOINTERFACE，故 PowerShell New-Object 可能在加载后失败。
class CLabObject : public ICskfLabMarker {
public:
    // 构造即为 1 个引用（g_dllRefs 兼作引用计数）；析构不减计数，避免 Release 归零后变负。
    CLabObject() { InterlockedIncrement(&g_dllRefs); }
    ~CLabObject() = default;
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        // 先校验输出指针，再按 IID 返回；不支持的接口显式置空并报 E_NOINTERFACE。
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (riid == IID_IUnknown || riid == IID_ICskfLabMarker) {
            *ppv = static_cast<ICskfLabMarker*>(this);
            AddRef(); return S_OK;
        }
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return static_cast<ULONG>(InterlockedIncrement(&g_dllRefs)); }
    ULONG STDMETHODCALLTYPE Release() override {
        ULONG r = static_cast<ULONG>(InterlockedDecrement(&g_dllRefs));
        if (r == 0) delete this;  // 计数归零时销毁对象，DllCanUnloadNow 随后可返回 S_OK
        return r;
    }
    // GetMarker：写入固定 32 位常量 0x43534B46（'CSKF'），供自备客户端核对 DLL 身份。
    HRESULT STDMETHODCALLTYPE GetMarker(ULONG* value) override {
        if (!value) return E_POINTER;
        *value = kLabMarkerValue;
        return S_OK;
    }
};
// CClassFactory：实现 IClassFactory；只为固定 CLSID 创建 CLabObject，不执行任何载荷。
class CClassFactory : public IClassFactory {
public:
    // 与 CLabObject 共用 g_dllRefs；析构不减计数，引用归零由 Release 负责销毁。
    CClassFactory() { InterlockedIncrement(&g_dllRefs); }
    ~CClassFactory() = default;
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (riid == IID_IUnknown || riid == IID_IClassFactory) {
            *ppv = static_cast<IClassFactory*>(this);
            AddRef(); return S_OK;
        }
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return static_cast<ULONG>(InterlockedIncrement(&g_dllRefs)); }
    ULONG STDMETHODCALLTYPE Release() override {
        ULONG r = static_cast<ULONG>(InterlockedDecrement(&g_dllRefs));
        if (r == 0) delete this;
        return r;
    }
    // CreateInstance：拒绝聚合，按 riid 返回 CLabObject 的匹配接口；失败时按 COM 约定置空 ppv。
    HRESULT STDMETHODCALLTYPE CreateInstance(IUnknown* pUnkOuter, REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        // CoCreateInstance 传 pUnkOuter=nullptr；本演示类工厂不支持聚合。
        if (pUnkOuter) return CLASS_E_NOAGGREGATION;
        CLabObject* obj = new (std::nothrow) CLabObject();
        if (!obj) return E_OUTOFMEMORY;
        HRESULT hr = obj->QueryInterface(riid, ppv);
        obj->Release();  // 释放构造时的初始引用，仅保留 QueryInterface 增加的引用
        return hr;
    }
    // LockServer：COM 用来阻止 DLL 在客户持有类工厂期间被卸载。
    HRESULT STDMETHODCALLTYPE LockServer(BOOL fLock) override {
        if (fLock) InterlockedIncrement(&g_lockCount);
        else InterlockedDecrement(&g_lockCount);
        return S_OK;
    }
};
```
条件：见卡头前提；仅在 `/DCSKF_BUILD_IMPL_DLL /LD` 下编译；对象与工厂只提供 `IUnknown`/`ICskfLabMarker`/`IClassFactory`，无 `IDispatch`、无网络、无进程创建。  
检测/噪声：DLL 被加载时在非提权客户端进程产生 Sysmon 7（`ImageLoaded` 为 `<SELF_DLL>` 绝对路径，`Signed` 反映自备 DLL 签名状态）；类工厂本身不产生独立系统事件。

### 16. DLL 分支：DllGetClassObject、DllCanUnloadNow 与失败开关

本段导出 COM 要求的 `DllGetClassObject` 与 `DllCanUnloadNow`：前者只接受固定 `Schedule.Service` CLSID 并返回 `IClassFactory`；定义 `/DCSKF_BUILD_FAIL_FACTORY` 时直接返回 `CLASS_E_CLASSNOTAVAILABLE`（`0x80040111`），用于静态演示「DLL 已加载但未提供类工厂」的失败分支。

```cpp
// ScheduleServiceCom.cpp 第 16/16 段：DllGetClassObject、DllCanUnloadNow 与失败开关
// COM 进程内激活顺序：读 HKCU CLSID\InprocServer32 → LoadLibraryW(<SELF_DLL>) →
// GetProcAddress("DllGetClassObject") → DllGetClassObject(rclsid, IID_IClassFactory, &cf) →
// IClassFactory::CreateInstance → QueryInterface(客户端请求接口)。
// 因此本段只负责工厂返回，不执行任何业务逻辑；失败开关用于核对“加载成功但激活失败”分支。
// DllGetClassObject：COM 激活入口；只服务固定 Schedule.Service CLSID。
// 输入：rclsid、riid、ppv；输出：*ppv 返回匹配接口或 nullptr。
// 失败分支：空 ppv 返回 E_POINTER；CLSID 不符或定义 CSKF_BUILD_FAIL_FACTORY 时
//           返回 CLASS_E_CLASSNOTAVAILABLE(0x80040111)，此时 DLL 已被加载。
extern "C" __declspec(dllexport) HRESULT STDAPICALLTYPE
DllGetClassObject(REFCLSID rclsid, REFIID riid, void** ppv) {
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    if (rclsid != kScheduleServiceClsid) return CLASS_E_CLASSNOTAVAILABLE;
#ifdef CSKF_BUILD_FAIL_FACTORY
    // 教学失败分支：不创建 IClassFactory，直接返回 0x80040111；Sysmon 7 仍可见 DLL 加载。
    (void)riid;
    return CLASS_E_CLASSNOTAVAILABLE;
#else
    // COM 激活先以 IID_IClassFactory 请求工厂；其它 IID 直接拒绝，避免多余对象构造。
    if (riid != IID_IClassFactory && riid != IID_IUnknown) return E_NOINTERFACE;
    CClassFactory* factory = new (std::nothrow) CClassFactory();
    if (!factory) return E_OUTOFMEMORY;
    // 构造时引用计数为 1；QueryInterface 成功后由调用方持有该引用，工厂自身随即释放初始引用。
    HRESULT hr = factory->QueryInterface(riid, ppv);
    factory->Release();
    return hr;
#endif
}
// DllCanUnloadNow：无存活对象且无 LockServer 锁时返回 S_OK，允许 COM 卸载自备 DLL。
extern "C" __declspec(dllexport) HRESULT STDAPICALLTYPE DllCanUnloadNow() {
    return (g_dllRefs == 0 && g_lockCount == 0) ? S_OK : S_FALSE;
}
#endif  // CSKF_BUILD_IMPL_DLL
```
条件：见卡头前提；仅 `/DCSKF_BUILD_IMPL_DLL /LD` 构建导出这两个符号，可用 `dumpbin /exports` 核对；`/DCSKF_BUILD_FAIL_FACTORY` 仅用于靶场失败分支教学。  
检测/噪声：COM 调用 `DllGetClassObject` 时宿主已产生 Sysmon 7；失败开关下 `CoCreateInstance` 返回 `0x80040111`，宿主仍保留 `ImageLoad` 记录，二者须联合判读。

## 预期行为与失败分支

下表按本卡源码路径列出隔离靶场可预期的结果与失败分支；证据状态为 `文档核对`，各行是静态核对结论，不是实机运行记录。

| 场景 | 预期结果与失败分支 | 退出码 / 短码 |
| --- | --- | --- |
| `--help` | `stdout` 打印用法，不读配置、不写日志 | 0 / `E_OK` |
| `--selftest`（默认） | 只读核对配置、`<SELF_DLL>` 为 x64 PE32+ 且含两个导出、HKLM 原注册与提权标志，`stdout` 末行 `selftest ok: ...`；不写注册表、不加载 DLL | 0 / `E_OK` |
| `--backup` 且 HKCU 键已存在 | 执行 `reg export "HKCU\Software\Classes\CLSID\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}" <BACKUP_REG> /y`，生成 `.reg` | 0 / `E_OK` |
| `--backup` 且 HKCU 键不存在 | `reg export` 预期返回 1，程序记为 `existed=0 skipped=1`，不生成 `.reg` | 0 / `E_OK` |
| `--apply`（同用户、非提权、x64） | 备份 → 写 HKCU `InprocServer32` 默认值 `<SELF_DLL>` 绝对路径与 `ThreadingModel=Both` → `CoCreateInstance` 加载自备 DLL 且 `GetMarker=0x43534B46` → 按备份/新建键分支执行 `reg import`/`reg delete` 并复验一致 | 0 / `E_OK` |
| 非提权 `powershell.exe` 执行 `New-Object -ComObject Schedule.Service` | ProgID 解析到固定 CLSID 后在 `powershell.exe` 进程内加载 `<SELF_DLL>` 并调用 `DllGetClassObject`（Sysmon 7 可见）；因演示 DLL 不实现 `IDispatch`，`New-Object` 可能在加载后报 `E_NOINTERFACE`（`0x80004002`）而失败；加载触发仍已成立 | PowerShell 侧报错，主机侧已有 ImageLoad |
| 自备客户端 `--activate` | 直接以 `IID_ICskfLabMarker` 激活，返回 `S_OK` 且 `GetMarker=0x43534B46`，记 `com.activate` INFO | 0 / `E_OK` |
| SYSTEM 权限 Schedule 服务进程（失败分支） | 服务以 `LocalSystem` 运行并使用系统注册表视图，且通过 `taskschd.dll` 执行调度，不读取交互用户 HKCU 覆盖，不加载 `<SELF_DLL>`；`--selftest`/`--query` 的 `elevated=1` 与 `machine.probe` 用于解释该边界 | 无本卡激活事件 |
| DLL 未实现 `IClassFactory` 或 `DllGetClassObject` 返回失败（`/DCSKF_BUILD_FAIL_FACTORY` 或缺导出） | `CoCreateInstance` 返回 `CLASS_E_CLASSNOTAVAILABLE`（`0x80040111`）；DLL 可能已被 `LoadLibraryW` 映射，Sysmon 7 仍可见，不能据激活失败判未加载 | 3 / `E_VERIFY`（`com.activate`） |
| `<SELF_DLL>` 位数与调用方不符或缺依赖 | 位数不符常见 `0x800700C1`；依赖缺失常见 `0x8007007E`；均以激活失败退出，已写的 HKCU 覆盖由 `RegRollback` 恢复 | 3 / `E_VERIFY` |
| `CoInitializeEx` 返回 `RPC_E_CHANGED_MODE`（`0x80010106`） | 线程已用另一套间模式初始化 COM；`CoInitGuard` 不调用 `CoUninitialize`，按 `com.init` 失败退出 | 3 / `E_VERIFY` |
| COM 激活返回 `E_ACCESSDENIED`（`0x80070005`） | `comExitClass` 映射为访问拒绝，回滚后退出 | 4 / `E_PERM` |
| `--restore --restore-mode delete` | 执行清单行 `reg delete "HKCU\Software\Classes\CLSID\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}" /f` 并复验；若键中已有非本卡值则拒绝删除 | 0 / `E_OK`；拒绝时 3 / `E_VERIFY` |
| `--restore --restore-mode import` | 执行清单行 `reg import <BACKUP_REG>` 并复验；备份缺失退出 1 | 0 / `E_OK`；缺失时 1 / `E_NOT_FOUND` |
| `--cleanup` 足迹匹配 / 不匹配 | 匹配则只删默认值为解析后 `<SELF_DLL>`、`ThreadingModel=Both` 的两个值及空的 `InprocServer32`/CLSID 键；不匹配记 WARN 并保留原状 | 0 / `E_OK`；不匹配 3 / `E_VERIFY` |
| `--apply` 回滚后复验与快照不一致 | 记 `ERROR reg.restore.verify`，按校验失败退出 | 3 / `E_VERIFY` |
| 显式 `--config`/`CSKF_CONFIG` 不存在；未知参数、缺值、多动作、`--restore-mode`/`log_level` 非枚举、路径语法或扩展名不符 | 参数或配置校验拒绝，不写注册表 | 1 / `E_ARG` |
| 默认 `./cskf.json` 不存在 | 跳过 JSON 层并记 `config.default_missing` WARN，继续用环境变量与默认值 | 取决于后续动作 |
| JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、超 1 MiB、尾随内容 | `parseFlatJson` 拒绝；已知字段非字符串归 `E_VERIFY` | 3 / `E_JSON` 或 `E_VERIFY` |
| 配置文件、DLL 或 `.reg` 读取被拒；注册表写入/删除返回拒绝访问 | 按权限失败退出 | 4 / `E_PERM` |
| `reg.exe` 启动或执行失败、注册表非常见错误、未预期异常 | 记 `fatal`，已 `Arm` 的回滚仍尝试恢复 | 2 / `E_INTERNAL` |
| 程序被强制终止 | RAII 来不及回滚，HKCU 可能残留覆盖；按 `<BACKUP_REG>` 执行 `reg import` 或 `reg delete` 人工恢复 | 由终止方决定 |

## 对应检测观测

本卡机制对应 ATT&CK `T1546.015`（Event Triggered Execution: Component Object Model Hijacking，<https://attack.mitre.org/techniques/T1546/015/>）。库内检测映射见 [Windows启动链全景/检测映射.md](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.6 节（COM 劫持）与 [WMI事件订阅与COM劫持-T1546.003-015.md](../../../../检测响应/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md)；事件字段与规则方向见 [Sysmon日志采集/README.md](../../../../检测响应/Sysmon日志采集/README.md) 与 [Windows审计与Sysmon/检测映射.md](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)。以下为文档核对结论，规则名、阈值与误报率**写卡时回填**，本卡未取得实测计数。

1. **Sysmon 事件 ID 12/13（HKCU CLSID 写入与删除）**。`--apply`/`reg add` 写入时预期出现 `TargetObject` 含 `\REGISTRY\USER\<SID>\Software\Classes\CLSID\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}\InprocServer32`（Sysmon 前缀可能为 `HKU\<SID>` 或 `HKCU`，视版本展开方式）：`Details: (Default)` 的数据为 `<SELF_DLL>` 绝对路径，`Details: ThreadingModel` 的数据为 `Both`；若此前无 `InprocServer32` 子键还会有事件 12 创建子键。回滚或清理产生同路径的 `DeleteValue`/`DeleteKey` 事件（12/13/14），因此应把「短时间窗内写默认值+`ThreadingModel`、随后删除」作为聚合序列，而不是只告警单条删除。库内模块化配置 [include_com_hijack.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_com_hijack.xml) 覆盖 `Software\Classes\CLSID` 的 `InprocServer32`/`LocalServer32`/`TreatAs` 并带 `technique_id=T1546.015` 标签，[include_windows_com_objects.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_windows_com_objects.xml) 覆盖 COM 对象注册路径；这些配置对 HKCU/HKLM 均匹配，需用 `ContextInfo`/用户名与目标 CLSID 区分自建测试与真实组件变更，具体排除项待靶场回填。
2. **Sysmon 事件 ID 7（ImageLoad）**。非提权 `powershell.exe` 执行 `New-Object -ComObject Schedule.Service`，或自备客户端执行 `CoCreateInstance`，在**同一 `ProcessGuid`** 内产生 `Image` 为客户端路径、`ImageLoaded` 为 `<SELF_DLL>` 绝对路径、`Signed` 为自备 DLL 签名状态的加载事件（实验室构建通常未签名）。关键判读：即使 `New-Object` 报 `0x80004002` 或 `CoCreateInstance` 报 `0x80040111`，只要 `LoadLibraryW` 已发生，Sysmon 7 仍会记录；因此「激活失败」不等于「未加载」。用户目录/临时目录下的 DLL 被系统进程加载是常见噪声来源，需与 HKCU CLSID 写入按时间关联降低误报。
3. **Sysmon 事件 ID 1 与 `reg.exe` 辅助噪声**。`--backup`、`--apply`、`--restore` 通过 `CreateProcessW` 启动 System32 `reg.exe`，产生 `ParentImage` 为客户端、`CommandLine` 含 `export`/`import`/`delete` 与固定 CLSID 路径的进程创建事件；手工执行清单行命令时同样可见。检测规则应把 `reg.exe` 写入 `HKCU\Software\Classes\CLSID` 作为强信号，同时注意 `reg export` 只读不写注册表（不产生 12/13）。
4. **任务计划服务日志与上下文区分**。`Microsoft-Windows-TaskScheduler/Operational`（常用事件号 106、140、200、201，按系统版本核对；见库内 [计划任务.md](../../../网络与内网移动/横向移动机制/命令卡/Windows横向/计划任务.md) 第 63 行）记录任务注册、更新与动作开始/结束，Security 日志 4698–4702 记录任务对象变更。本卡只覆盖 COM 类注册，**不注册或修改计划任务**，故 `TaskScheduler/Operational` 通常不出现与本卡直接对应的任务注册事件；其检测价值在于：当 SYSTEM 权限的 `Schedule` 服务按既有任务正常触发时（服务进程以 `LocalSystem` 运行、加载 `taskschd.dll`），其进程上下文与 Sysmon 7 中非提权 `powershell.exe` 加载用户目录 `<SELF_DLL>` 形成对照，用于确认 HKCU 覆盖未影响服务进程。通道默认可能禁用，需先核对 `Get-WinEvent -ListLog Microsoft-Windows-TaskScheduler/Operational`。
5. **COM 激活遥测与转义视角**。禁用 HKCU 覆盖后，`Schedule.Service` 的正常进程内激活在客户端加载 HKLM 原注册路径（通常为 System32 下的任务计划 COM 组件）；覆盖生效时 `ImageLoaded` 指向 `<SELF_DLL>` 且与 `InprocServer32` 写入值一致。不同 EDR 对 `CoCreateInstance`、CLSID 与 `IClassFactory` 的字段名各异，不在本卡假定具体字段；Sysmon 7 与 12/13 的时间关联是最低依赖组合。对应规则名与阈值**写卡时回填**。
6. **ATT&CK 与原子测试对照**。库内原子测试参考 [T1546.015.yaml](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1546.015/T1546.015.yaml) 的 `COM Hijacking - InprocServer32`（第 4–56 行：备份、写 HKCU `InprocServer32` 默认值与 `ThreadingModel`、清理时 `reg delete` + `reg import`）与同族卡 [TreatAs类重定向劫持.md](TreatAs类重定向劫持.md)、[COM劫持.md](../../../../Windows/Windows端点攻防/代码卡/白加黑/COM劫持.md)。本卡与 `TreatAs` 变体的区别在于直接覆盖同一 CLSID 的 `InprocServer32`，不新增 `TreatAs` 重定向。证据状态为 `文档核对`：未采集 Sysmon 12/13/7/1 或任务计划服务日志，规则命中与噪声数据留待隔离靶场实测补充。

## 清理与回滚

`--apply` 正常结束由 `RegRollback::Restore(true, made)` 自动恢复并复验，异常路径由析构兜底；`--restore` 与 `--cleanup` 提供手工入口。隔离机兜底按以下顺序执行，示例路径与 CLSID 为本卡固定值，`<BACKUP_REG>`、`<SELF_DLL>` 替换为实际配置值，且**只操作 HKCU、不碰 HKLM**：

1. **写入前备份**（`.reg` 放受控临时目录，用完删除不提交入库）：
   ```bat
   reg export "HKCU\Software\Classes\CLSID\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}" <BACKUP_REG> /y
   ```
   若目标键此前不存在，`reg export` 返回 1 属正常，表示无需备份。
2. **优先用程序回滚**：`ScheduleServiceClient.exe --restore --restore-mode delete`（本卡新建键时）或 `ScheduleServiceClient.exe --restore --restore-mode import`（曾覆盖既有 HKCU 键且已生成 `<BACKUP_REG>` 时）；足迹完全匹配时也可用 `ScheduleServiceClient.exe --cleanup`，不匹配会保留原值并退出 3。
3. **手工删除残留**（仅当确认 HKCU 目标键下只有本卡写入的 `InprocServer32` 默认值与 `ThreadingModel`）：
   ```bat
   reg delete "HKCU\Software\Classes\CLSID\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}" /f
   ```
   若此前已有 HKCU 键和其他值，改为 `reg import <BACKUP_REG>`，不要用 `/f` 强删整个 CLSID 键。
4. **复验注册表与触发面**：`reg query "HKCU\Software\Classes\CLSID\{0F87369F-A4E5-4CFC-BD3E-73E6154572DD}"` 应显示该键不存在或与 `<BACKUP_REG>` 内容一致；`ScheduleServiceClient.exe --query` 的 `reg.query` 应记 `hkcu_clsid_existed=0`（或原始值）；`ScheduleServiceClient.exe --selftest` 仍应通过；非提权触发 `New-Object -ComObject Schedule.Service` 不再加载 `<SELF_DLL>`，Sysmon 7 的 `ImageLoaded` 回到 HKLM 原注册路径。
5. **清理构建与运行产物**：删除 `ScheduleServiceClient.exe`、`ScheduleServiceImpl.dll`、`ScheduleServiceFail.dll`、`*.obj`、`*.exp`、`*.lib`、临时 `cskf.json`、`<BACKUP_REG>` 与重定向的 `stderr` 日志；清除本次设置的环境变量（PowerShell `Remove-Item Env:CSKF_CONFIG,Env:CSKF_SELF_DLL,Env:CSKF_BACKUP_REG,Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`；`cmd` 下用 `set CSKF_...=`）。只删除本卡生成的文件，不删唯一原件或他人资料。
6. **恢复采集配置**：若为本实验临时启用 Sysmon 12/13/7 或 `Microsoft-Windows-TaskScheduler/Operational`，按备份配置恢复并停掉自建采集会话、删除 `.evtx`/`.etl` 副本；复验采集配置与测试前一致。

## 来源与许可

- **原创部分**：本卡文字、示例 JSON/JSONL、`ScheduleServiceCom.cpp` 源码与注释由本项目编写，采用 MIT 许可（见仓库根目录 `LICENSE`；若仓库根目录未单独放置则以维护者说明为准）。示例 CLSID 为需求行指定的 `Schedule.Service` 类标识，IID、路径、时间戳与字节数为自建或虚构值，不含真实主机名、令牌与凭据。
- **项目规范与模板**（相对路径）：[AGENTS.md](../../../../../AGENTS.md)、[数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节、[写作规范](../../../../../项目文档/写作规范.md)、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-231 行）；格式参照 [Ekko计时器.md](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md) 与同目录已交付的 [HTML接触点.md](../caldera/HTML接触点.md)。
- **库内机制与检测材料**：同族卡 [TreatAs类重定向劫持.md](TreatAs类重定向劫持.md)（R-C2X-230）与 [COM劫持.md](../../../../Windows/Windows端点攻防/代码卡/白加黑/COM劫持.md)（R-C2X-46）；[WMI事件订阅与COM劫持-T1546.003-015.md](../../../../检测响应/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md)、[Windows启动链全景/检测映射.md](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.6 节；[计划任务触发器与安全上下文.md](../../../../检测响应/持久化与启动链/Windows启动链全景/拆解注释/计划任务触发器与安全上下文.md)；[计划任务.md](../../../网络与内网移动/横向移动机制/命令卡/Windows横向/计划任务.md)；Sysmon 模块化配置 [include_com_hijack.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_com_hijack.xml) 与 [include_windows_com_objects.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_windows_com_objects.xml)；[Sysmon日志采集/README.md](../../../../检测响应/Sysmon日志采集/README.md)、[Windows审计与Sysmon/检测映射.md](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)。
- **上游原文与官方文档**：库内 [inprocserver32.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/com/inprocserver32.md) 与 [clsid-key-hklm.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/com/clsid-key-hklm.md)（MicrosoftDocs/win32 固定提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，`ms.date 05/31/2018`，CC BY 4.0）；对应在线文档 [InprocServer32](https://learn.microsoft.com/windows/win32/com/inprocserver32)、[CLSID Key](https://learn.microsoft.com/windows/win32/com/clsid-key-hklm)。Windows SDK/MSVC 基线见 D02 第 8 节（Windows SDK 10.0.22621；MSVC 19.3x 以卡内 `cl` 输出为准）。
- **原子测试与 ATT&CK**：[T1546.015.yaml](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1546.015/T1546.015.yaml)（Atomic Red Team，MIT 许可，库内版本取得时上游提交见原文说明）；[T1546.015 Event Triggered Execution: Component Object Model Hijacking](https://attack.mitre.org/techniques/T1546/015/)，© The MITRE Corporation，CC BY-SA 4.0；编号与名称仅作出处标注。
- **版本、取得时间与证据状态**：Windows 10/11 x64、Windows SDK 10.0.22621、MSVC 19.3x x64、PowerShell 5.1/7.4+；库内文档、Sysmon 配置与 ATT&CK 条目的取得日期为 2026-12-23（以仓库提交历史为准）。证据状态：`文档核对`（机制、注册表结构、HRESULT、事件号与服务上下文来自库内文档与静态核对；未在实机编译运行，未采集 Sysmon、COM 激活或任务计划服务遥测）。

<!-- 卡尾锚点：计划任务类COM覆盖 R-C2X-231 -->


