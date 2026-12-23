# EDR 进程/服务/驱动状态只读采集脚本（R-C2X-259）
语言/运行时：PowerShell 5.1/7.4 ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows 10/11 内置 CIM（`Win32_Service`、`Win32_SystemDriver`）、`Get-Process`、`Get-WinEvent`、`Get-AuthenticodeSignature`、`fltmc.exe`、Defender 模块（存在时）；无第三方依赖 ｜ 前提与权限：Windows 10/11 x64 隔离靶场虚拟机，装有授权测试用 EDR 或 Defender；管理员只读会话；不停止/禁用服务、不结束进程、不卸载驱动 ｜ 动作：`Get-CimInstance Win32_Service` 按 `<VENDOR_PATTERN>` 过滤 Name/DisplayName/PathName 取 State/StartMode/PathName/ProcessId → `Get-Process` 与 `Get-Process -Module` 记录模块路径、Company、FileVersion 与签名者 → `Get-CimInstance Win32_SystemDriver` 取驱动 State/StartMode/PathName → `fltmc filters` 记录过滤驱动与 altitude → `Get-MpComputerStatus`（存在时）读实时保护与篡改保护 → `Get-WinEvent -FilterHashtable @{LogName='System'; Id=7045}` 读取近期服务安装（并按需关联 7036/7040/4697） → 输出 CSV/JSON 基线到 `<OUTPUT_DIR>`；失败分支逐项记录并继续 ｜ 占位符：`<VENDOR_PATTERN>`、`<OUTPUT_DIR>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-259 的 PowerShell 单文件只读脚本，保存为 `EDR进程服务驱动状态采集.ps1`（在 Windows PowerShell 5.1 下含中文注释须存为 **UTF-8 带 BOM**，PowerShell 7.4 可无 BOM）。用途是让防守方与学习者理解：在一台**自备隔离靶场虚拟机**上，如何只通过系统自带的只读查询接口汇总 EDR/Defender 的进程、服务、内核驱动、文件过滤驱动 altitude、Defender 保护状态与近期服务安装事件，形成可对照的 CSV/JSON 基线，并理解每条字段的来源、权限前提与检测观测面。

脚本只调用 `Get-CimInstance`（`Win32_Service`、`Win32_SystemDriver`）、`Get-Process`、`Get-Process -Module`、`Get-AuthenticodeSignature`、`fltmc.exe filters`、`Get-MpComputerStatus`、`Get-WinEvent` 与文件写出；**不调用 `Stop-Service`、`Set-Service`、`Stop-Process`、`Remove-Service`、`sc delete`、`fltmc unload`、`Set-MpPreference` 或任何注册表写操作，不修改服务/进程/驱动状态，不注入代码，不联网，不把采集结果用于绕过、停用或卸载第三方安全产品**。`<VENDOR_PATTERN>` 只作为报告筛选关键字（默认 `cskf-lab`，指向自建测试服务/驱动），不针对生产环境第三方产品实际部署。所有示例值、签名者与事件字段都是可迁移描述，不含真实主机、域名、公网 IP、令牌、凭据与密钥；脚本不采集 `$env:COMPUTERNAME` 与用户名，报告只落在隔离靶场受控目录，不提交入库。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../项目文档/写作规范.md)。用户态钩子与模块签名相邻的只读采集见同目录 [EDR 用户态模块与钩子清单采集](EDR模块与钩子清单采集.md)（R-C2X-254）；事件字段与检测方向见 [Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md) 与 [内核回调与驱动检测](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/README.md)。本卡为静态撰写与文档核对，**未在实机运行、未采集实机事件与报告**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **只读边界与最小权限面**。以管理员身份打开只读会话是为了让 `fltmc filters`、`Win32_SystemDriver.PathName` 与安全日志 4697 可读，而不是为了取得写权限；脚本不使用任何带 `Set`/`Stop`/`Start`/`Remove`/`Unload` 语义的 cmdlet。签名核验用 `Get-AuthenticodeSignature -FilePath`，默认只做本地签名验证与证书链本地缓存校验，不发起吊销列表网络请求；`fltmc.exe` 用 `$env:SystemRoot\System32\fltmc.exe` 全路径调用，避免从当前目录或 `$env:PATH` 加载同名程序。
2. **`Win32_Service` 过滤与字段语义**。按 `<VENDOR_PATTERN>` 对 `Name`、`DisplayName`、`PathName` 三个字段做不区分大小写的正则匹配，输出 `State`、`StartMode`、`PathName`、`ProcessId` 与标识字段。`ProcessId=0` 表示服务当前未运行，不等于服务不存在；`PathName` 可能含命令行参数、引号与 `svchost.exe -k <组名>` 形式，用它做签名核验前须提取首个可执行文件路径，提取失败时记 `signature_status='path_unparsed'` 而不是猜路径。`State`/`StartMode` 是 WMI 快照值，与 `sc qc` 文本字段同名但本地化消息不同，适合做结构化基线。
3. **`Get-Process` 与 `-Module` 的失败语义**。先以 `Get-Process` 枚举进程，按 `ProcessName` 与 `.Path` 匹配 `<VENDOR_PATTERN>`；`.Path` 对部分系统/受保护进程本身就会抛 `Access denied`，须逐个捕获并继续。模块枚举只对匹配进程执行 `Get-Process -Id <pid> -Module`，跳过 PID 0（System Idle Process）与 PID 4（System）；对 PPL/受保护进程常见 `Access denied`，记录 `stage='process_modules'`、`short_code='E_PERM'` 与 `modules_status='access_denied'`，保留进程级行并继续采集其他进程，不把“受保护”误判为恶意。模块的 `Company`、`FileVersion` 来自 PE 版本资源，可被自签测试二进制任意填写，**不是签名或信任判据**；签名者另由 `Get-AuthenticodeSignature` 取得。
4. **`Win32_SystemDriver` 与 `fltmc filters` 的互补关系**。`Win32_SystemDriver` 给出驱动 `Name`、`DisplayName`、`State`、`StartMode`、`PathName`，但非管理员运行时部分驱动的 `PathName`、`State` 可能为空或访问被拒，须保留可见字段并把缺失记入 `errors`。`fltmc.exe filters` 列出已加载的**文件过滤驱动（minifilter/旧过滤驱动）**及其 `Altitude`；它不是全量驱动清单，不能替代 `Win32_SystemDriver`，且需要管理员权限，非管理员通常返回 `Access is denied.`。`fltmc` 表头随系统语言本地化，解析应基于“过滤名 + 实例数 + Frame + 可选 Altitude”的数值行形状，并保留 `raw_line` 便于核对；altitude 是微过滤驱动的加载顺序号，属清单属性而非恶意指标。
5. **`Get-MpComputerStatus` 的存在性与版本差异**。先用 `Import-Module Defender -ErrorAction SilentlyContinue`（只读加载模块）再 `Get-Command Get-MpComputerStatus` 判断命令是否存在；不存在时记 `status='command_not_found'` 并继续，不视为脚本失败（可能未安装 Defender 或模块被移除）。`Get-MpComputerStatus` 的篡改保护字段在不同 Windows 构建上可能是 `TamperProtection`、`IsTamperProtected` 或两者并存，脚本按 `.PSObject.Properties` 逐项探测存在字段，避免 StrictMode 下读取不存在的属性直接中断采集；实时保护重点读 `RealTimeProtectionEnabled`，并附带 `AntivirusEnabled`、`AMServiceEnabled`、`AntispywareEnabled` 等状态字段，全程不调用任何 `Set-*` cmdlet。
6. **7045 与关联事件**。`Get-WinEvent -FilterHashtable @{LogName='System'; Id=7045; StartTime=(Get-Date).AddDays(-$Days)} -MaxEvents $Limit` 读取近期服务安装；“未找到匹配事件”是该 cmdlet 的异常分支，脚本按空结果处理，不退出。7045 的 `ServiceName`、`ImagePath`、`ServiceType`、`StartType`、`AccountName` 从 `Event.ToXmlString()` 的 `EventData/Data[@Name=...]` 取；Security 日志 4697 与 System 7036/7040 作为只读关联上下文（服务安装、状态变化、启动类型变化），在审计未开启或权限不足时记 `skipped`/`access_denied` 继续。事件日志被关闭、轮转或清除会造成基线缺口，判读时须结合 `events.collected` 日志的时间窗与计数。
7. **`<VENDOR_PATTERN>` 的安全解析**。占位符按逗号分隔的字面量/通配符关键字处理（如 `cskf-lab`、`cskf-lab,cskf-test`），每个关键字只允许 `[A-Za-z0-9_.* -]`，`*` 转义为 `.*` 后以 `|` 连接，拒绝正则元字符与连续 `**`，避免把用户输入的字符串直接当正则执行导致意外匹配或回溯开销。匹配统一用 `[regex]::IsMatch($text, $pattern, 'IgnoreCase')`。
8. **输出编码与 `--Selftest`**。JSON 用 `ConvertTo-Json -Depth 8` 后以 UTF-8 无 BOM 写入 `baseline.json`，CSV 按 RFC 4180 逐字段转义写入各 `<section>.csv`（5.1 的 `Export-Csv -Encoding UTF8` 会带 BOM，故本卡用自建文本写出保持一致）。`-Selftest` 只做四层配置合并、路径/目录/模式校验与命令存在性检查，向 `stdout` 打印摘要，**不执行任何 CIM 查询、进程/模块枚举、`fltmc`、`Get-WinEvent`、签名核验或文件写出**；输出目录不存在时仅在正式采集分支创建。

## 配置、占位符与日志

只列本卡用到的占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 第 2.4 节已有项；`<VENDOR_PATTERN>`、`<OUTPUT_DIR>` 来自需求行，按 D02 命名规则在本卡声明（跨卡复用前应先登记 D02 第 2 节并同步 D18 术语表）。未用占位符不列。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<VENDOR_PATTERN>`（本卡新增） | string，默认 `cskf-lab`；逗号分隔 1–8 个关键字，每个 1–64 字符 `[A-Za-z0-9_.* -]`，`*` 作通配符，拒绝连续 `**` 与正则元字符 | `vendor_pattern` | `CSKF_VENDOR_PATTERN` | `CSKF_VENDOR_PATTERN_DEFAULT` | `-VendorPattern` | 过滤 Name/DisplayName/PathName、进程名/路径、驱动名/路径与 7045 ServiceName/ImagePath；只做字面量+通配符匹配，不用于修改或定位第三方产品 |
| `<OUTPUT_DIR>`（本卡新增） | path，默认 `./edr-baseline`；长度 ≤260 字符，无 `..` 段、无通配符，不得指向系统目录根目录 | `output_dir` | `CSKF_OUTPUT_DIR` | `CSKF_OUTPUT_DIR_DEFAULT` | `-OutputDir` | 基线输出目录；正式采集时若不存在则创建，生成 `baseline.json` 与分节 CSV；`-Selftest` 不创建 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`-ConfigPath` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `-ConfigPath` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝注释/重复键/尾随逗号/`NaN`/`Infinity`；未知字段记 WARN 字段名 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `-LogLevel` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡脚本自有选项：`-Selftest`（只读配置与命令可用性自检）、`-Help`（或 `-?`，内置参数）。合并顺序：命令行参数 > `CSKF_*` 环境变量（空值视为未设置）> JSON 字段 > 默认值。错误分类：未知参数或空值、配置/模式/路径非法、显式配置不存在、输出目录创建失败、x86 运行时退出 1（`E_ARG`）；配置读取权限被拒、输出文件写入被拒退出 4（`E_PERM`）；JSON 语法/BOM/非 UTF-8/重复键/顶层非对象退出 3（`E_JSON`）；JSON 字段类型不符、环境变量与 CLI 格式不符退出 3 或 1（字段类型 `E_VERIFY`，枚举/模式 `E_ARG`）；CIM/`fltmc`/`Get-WinEvent` 等其他系统错误退出 2（`E_INTERNAL`）。单项采集失败只记 `errors` 并继续，不直接终止整表。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "vendor_pattern": "cskf-lab",
  "output_dir": "./edr-baseline",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；JSON 按 RFC 8259 不支持注释与尾随逗号；默认配置不存在时跳过文件层并记 WARN。
检测/噪声：读取配置不产生进程、服务、驱动或事件查询；`config.loaded` 只记合并后的模式、输出目录与日志级别，不打印配置原文；未知字段只记字段名。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `edrstate`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.unknown_field`（WARN）、`config.default_missing`（WARN）、`config.loaded`、`selftest.ok`、`collection.begin`、`services.collected`、`processes.collected`、`modules.denied`（WARN）、`drivers.collected`、`filters.collected`、`defender.status`、`events.collected`、`item.error`（WARN）、`report.written`、`collection.done`、`fatal`。日志为本程序自产记录，不是系统遥测；`bytes` 仅用于报告文件实际写入字节数，`msg` 不含签名者原文、服务/驱动路径清单、事件 XML 与模块列表。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"edrstate","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pattern_tokens=1 output=./edr-baseline log_level=INFO"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"edrstate","event":"services.collected","session_id":"","task_id":"","rc":0,"msg":"services scanned: total=218 matched=2","duration_ms":64}
{"ts":"2026-12-23T08:00:00.205Z","level":"WARN","component":"edrstate","event":"modules.denied","session_id":"","task_id":"","rc":4,"msg":"module enumeration denied: stage=process_modules count=1"}
{"ts":"2026-12-23T08:00:00.340Z","level":"INFO","component":"edrstate","event":"filters.collected","session_id":"","task_id":"","rc":0,"msg":"fltmc filters parsed: rows=14 matched=1"}
{"ts":"2026-12-23T08:00:00.410Z","level":"INFO","component":"edrstate","event":"report.written","session_id":"","task_id":"","rc":0,"msg":"baseline written: format=json+csv","bytes":48210}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`config.unknown_field`、`modules.denied` 与 `item.error` 按级别与分支出现。
检测/噪声：日志为本程序自产记录，不含真实主机、域名、令牌、凭据或密钥；实际系统侧可观测行为见「对应检测观测」。

| 退出码 | 短码 | 触发场景（本卡脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `-Help`；`-Selftest` 成功；采集完成并写出基线（含按项记录跳过的只读失败） |
| 1 | `E_ARG` | PowerShell 参数绑定失败或未知参数；`<VENDOR_PATTERN>` 关键字/数量非法；`<OUTPUT_DIR>` 路径含 `..`/通配符/指向系统根目录；`-LogLevel` 非枚举；显式 `-ConfigPath`/`CSKF_CONFIG` 不存在或为目录；输出目录创建失败；非 x64 操作系统；`-Selftest` 必需命令缺失 |
| 2 | `E_INTERNAL` | 顶层 `Get-CimInstance`、全部分节采集失败、基线写出或字符串序列化发生非权限系统错误；未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、注释、重复键、尾随逗号、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB（`E_JSON`）；JSON 字段类型非字符串、环境变量或 CLI 值格式不符（`E_VERIFY` 或 `E_ARG`） |
| 4 | `E_PERM` | 配置文件读取被拒；基线输出文件写入 `UnauthorizedAccessException`；管理员只读前提不满足且顶层采集被拒（单项 `Access denied` 只记 `errors` 并继续） |

校验：`powershell -NoProfile -File EDR进程服务驱动状态采集.ps1 -Selftest`（Windows PowerShell 5.1；PowerShell 7.4 用 `pwsh -NoProfile -File ...`；期望 `stdout` 输出 `selftest ok: ... no_query=1 no_write=1`、退出 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；本卡未实测）。
构建：无编译步骤（PowerShell 5.1/7.4 直接执行；保存为 `EDR进程服务驱动状态采集.ps1`，5.1 兼容中文注释须 UTF-8 带 BOM，7.4 可 UTF-8 无 BOM；脚本内 `param()` 与 `#requires -Version 5.1` 为语法入口，无二进制产物）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `# EDR进程服务驱动状态采集.ps1 第 n/11 段` 标注注释）即得可由 `校验：` 命令处理的单文件脚本 `EDR进程服务驱动状态采集.ps1`。每段块界落在函数边界；注释按 [写作规范](../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，说明参数约束、权限前提与失败走向。

### 1. 脚本头、参数与只读运行约束

本段给出 `EDR进程服务驱动状态采集.ps1` 的运行前提、五个命令行参数、`Set-StrictMode`、全局可改状态与容量/格式常量。`param()` 必须是脚本首个可执行语句；`$Script:Errors` 汇总单项只读失败，`$Script:LogThreshold` 控制日志级别，所有默认值只对应隔离靶场自建测试对象。

```powershell
# EDR进程服务驱动状态采集.ps1 第 1/11 段：脚本头、参数与只读运行约束
#requires -Version 5.1
<#
  EDR 进程/服务/驱动状态只读采集脚本 —— R-C2X-259（仅隔离靶场只读基线）
  用途：汇总 Win32_Service、Get-Process/-Module、Win32_SystemDriver、fltmc filters、
        Get-MpComputerStatus 与 7045/7036/7040/4697 事件，输出 JSON/CSV 基线；
  只读约束：不停止/禁用服务、不结束进程、不卸载驱动、不改 Defender 设置、不写注册表、不联网。
  输入：-ConfigPath/-VendorPattern/-OutputDir/-LogLevel/-Selftest/-Help 与 D02 四层配置。
  输出：<OUTPUT_DIR>/baseline.json 与分节 CSV；stderr 上 D02 JSON Lines；退出码 0–4。
  编码：Windows PowerShell 5.1 解析中文注释需保存为 UTF-8 带 BOM；7.4 可无 BOM。
#>
param(
    # 配置文件入口：-ConfigPath > CSKF_CONFIG > 默认 ./cskf.json；显式指定但缺失按 E_ARG 退出
    [string]$ConfigPath = '',
    # <VENDOR_PATTERN> 命令行覆盖；留空则回退到环境变量/JSON/默认值
    [string]$VendorPattern = '',
    # <OUTPUT_DIR> 命令行覆盖；留空则回退到环境变量/JSON/默认值
    [string]$OutputDir = '',
    # <LOG_LEVEL> 命令行覆盖；取值 DEBUG/INFO/WARN/ERROR
    [string]$LogLevel = '',
    # 只读自检：只校验配置与命令可用性，不执行任何采集查询或文件写出
    [switch]$Selftest,
    # 打印用法后退出 0，不读取配置
    [switch]$Help
)

# 严格模式使未定义变量与不存在的属性直接报错，避免把拼写错误误写成空值基线
Set-StrictMode -Version Latest
# 统一把 cmdlet 错误提升为终止错误，便于在各采集段的 try/catch 中按权限/系统错误分类
$ErrorActionPreference = 'Stop'

# 全局常量：仅作容量上限与隔离靶场默认值，不含真实地址、主机名或凭据
$Script:Component = 'edrstate'
$Script:MaxConfigBytes = 1048576      # D02：JSON 配置上限 1 MiB
$Script:MaxEventDays = 30             # 事件查询默认回溯天数，避免全量扫描事件日志
$Script:MaxEventRows = 200            # 单类事件最多保留条数，控制报告体积
$Script:MaxModulesPerProcess = 512    # 单进程最多记录模块数，防止异常进程撑爆报告
$Script:MaxTotalModules = 20000       # 全局模块行上限
$Script:DefaultVendorPattern = 'cskf-lab'  # 自建测试服务/驱动关键字
$Script:DefaultOutputDir = './edr-baseline'
$Script:DefaultLogLevel = 'INFO'
$Script:LogLevels = @{ DEBUG = 0; INFO = 1; WARN = 2; ERROR = 3 }
$Script:LogThreshold = 1
# 单项只读失败汇总：每项含 stage/item/short_code/detail，写进报告的 errors 数组
$Script:Errors = [System.Collections.Generic.List[object]]::new()
# 关键字字符集：字面量 + 通配符 *，不含正则元字符，避免把配置当任意正则执行
$Script:TokenPattern = '^[A-Za-z0-9_.* -]{1,64}$'
# 输出目录禁止字符：通配符与非法路径字符
$Script:BadPathChars = '[*?"<>|]'
```
条件：见卡头前提；`param()` 须位于脚本首个可执行语句位置；Windows PowerShell 5.1 运行含中文注释的脚本需 UTF-8 带 BOM。
检测/噪声：无独立行为，仅为参数绑定与静态常量声明；不产生进程、服务、驱动或事件查询。

### 2. 受控错误与 JSON Lines 日志

本段实现 D02 退出码与短码的受控抛出 `New-CardFailure`、失败解包 `Get-CardFailure` 和 `stderr` JSON Lines 输出 `Write-CardLog`。错误以带 `CardExit`/`CardShort`/`CardDetail` 键的散列表抛出，由入口统一转为 `fatal` 日志与退出码；日志固定字段每行必出，可选字段仅在有值时追加。

```powershell
# EDR进程服务驱动状态采集.ps1 第 2/11 段：受控错误与 JSON Lines 日志
# New-CardFailure：构造带 D02 退出码与短码的散列表并抛出；输入 code(0-4)、short(E_*)、detail 单行说明。
# 供各段把参数、配置、权限或系统错误统一带到入口；无返回值，调用点立即中断当前函数。
function New-CardFailure {
    param(
        [Parameter(Mandatory)][int]$Code,
        [Parameter(Mandatory)][string]$Short,
        [string]$Detail = ''
    )
    # 用散列表而非自定义异常类，保证 5.1 与 7.4 行为一致且在 catch 中可直接识别
    throw @{
        CardExit = $Code
        CardShort = $Short
        CardDetail = ($Detail -replace '[\r\n]+', ' ').Trim()
    }
}

# Get-CardFailure：从 catch 的 ErrorRecord 中取回受控错误散列表；输入为当前的 $_ 对象。
# 返回含 CardExit/CardShort/CardDetail 的散列表，非受控错误返回 $null 由入口按系统异常分类。
function Get-CardFailure {
    param([Parameter(Mandatory)][object]$ErrorRecord)
    $target = $ErrorRecord.TargetObject
    # 只有同时具备三个约定键的散列表才视为本脚本受控错误
    if ($target -is [System.Collections.IDictionary] -and $target.Contains('CardExit') -and
        $target.Contains('CardShort') -and $target.Contains('CardDetail')) {
        return $target
    }
    return $null
}

# Write-CardLog：按 D02 第 4 节向 stderr 写单行 JSON Lines；输入级别、事件名、rc、msg 与可选 err/bytes/duration_ms。
# 低于 $Script:LogThreshold 直接返回；msg/err 截断到 256 字符；写失败不影响采集结果或退出码。
function Write-CardLog {
    param(
        [Parameter(Mandatory)][string]$Level,
        [Parameter(Mandatory)][string]$Event,
        [Parameter(Mandatory)][int]$Rc,
        [Parameter(Mandatory)][string]$Message,
        [string]$Err = '',
        [long]$Bytes = -1,
        [long]$DurationMs = -1
    )
    # 日志级别阈值过滤，避免 DEBUG 细节干扰默认输出
    if ($Script:LogLevels[$Level] -lt $Script:LogThreshold) { return }
    # RFC 3339 UTC 毫秒时间戳固定带 Z，不使用本地时区
    $ts = [DateTimeOffset]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ss.fffZ', [Globalization.CultureInfo]::InvariantCulture)
    $row = [ordered]@{
        ts = $ts
        level = $Level
        component = $Script:Component
        event = $Event
        session_id = ''
        task_id = ''
        rc = $Rc
        msg = ($Message -replace '[\r\n]+', ' ').Substring(0, [Math]::Min(256, ($Message -replace '[\r\n]+', ' ').Length))
    }
    # 可选字段仅在非空/非负时出现，不写 null 占位
    if ($Err) { $row['err'] = ($Err -replace '[\r\n]+', ' ').Substring(0, [Math]::Min(256, $Err.Length)) }
    if ($Bytes -ge 0) { $row['bytes'] = $Bytes }
    if ($DurationMs -ge 0) { $row['duration_ms'] = $DurationMs }
    # 直接写 Console.Error，绕开 PowerShell 错误流对 Hashtable 的格式化包装
    $line = $row | ConvertTo-Json -Compress -Depth 4
    try { [Console]::Error.WriteLine($line) } catch { }
}

# Add-CollectError：把单项只读失败追加到全局 errors 并写一条 WARN；输入阶段、对象名、短码与说明。
# 用于“按项跳过”，不抛出终止错误；后续采集继续，报告 errors 数组保留完整失败面。
function Add-CollectError {
    param(
        [Parameter(Mandatory)][string]$Stage,
        [string]$Item = '',
        [Parameter(Mandatory)][string]$Short,
        [string]$Detail = ''
    )
    $entry = [ordered]@{
        stage = $Stage
        item = $Item
        short_code = $Short
        detail = ($Detail -replace '[\r\n]+', ' ').Trim()
    }
    $Script:Errors.Add($entry)
    Write-CardLog -Level 'WARN' -Event 'item.error' -Rc 4 `
        -Message ("skipped read-only item: stage=$Stage short=$Short")
}
```
条件：见卡头前提；`stderr` 需可写，写失败被忽略；`New-CardFailure` 的抛出对象由第 11 段入口统一解包。
检测/噪声：无独立系统行为；`Write-CardLog` 产生 `stderr` JSON Lines（程序自产记录，非系统遥测），`msg` 不含路径清单、事件正文或签名者原文。

### 3. 严格 JSON 配置读取与四层合并

本段实现 D02 配置路径解析与严格 JSON 校验：先用词法扫描 `Test-StrictJsonObjectText` 拒绝 BOM、注释、控制字符、非法转义、尾随逗号、`NaN`/`Infinity` 与重复键，再交给 `ConvertFrom-Json` 取值；`Merge-ConfigValue` 按「命令行 > `CSKF_*` > JSON 字段 > 默认值」合并。默认配置文件不存在时跳过文件层并记 WARN，显式指定不存在按 `E_ARG` 退出 1。

```powershell
# EDR进程服务驱动状态采集.ps1 第 3/11 段：严格 JSON 配置读取与四层合并
# Test-StrictJsonObjectText：逐字符词法扫描 JSON 文本，输入Raw 字符串，返回 $true 表示符合严格子集。
# 拒绝注释、原始控制字符、非法转义、尾随逗号、NaN/Infinity、重复键与未闭合容器；任何违规抛异常。
function Test-StrictJsonObjectText {
    param([Parameter(Mandatory)][string]$Text)
    # 用栈记录每个容器的类型与已见键名；object 用 HashSet 检测重复键
    $stack = [System.Collections.Generic.Stack[object]]::new()
    $i = 0; $n = $Text.Length; $expectKey = $false
    while ($i -lt $n) {
        $c = $Text[$i]
        # 空白字符直接跳过
        if ([char]::IsWhiteSpace($c)) { $i++; continue }
        if ($c -eq '"') {
            # 解析一个字符串字面量，收集解码后的键或值文本
            $sb = [System.Text.StringBuilder]::new(); $i++; $closed = $false
            while ($i -lt $n) {
                $ch = $Text[$i]
                if ($ch -eq '"') { $i++; $closed = $true; break }
                if ([int]$ch -lt 0x20) { throw 'raw control character in JSON string' }
                if ($ch -eq '\') {
                    # 反斜杠后必须是合法转义字符，\u 后须跟 4 位十六进制
                    if ($i + 1 -ge $n) { throw 'unterminated escape' }
                    $e = $Text[$i + 1]
                    if ('"\/bfnrtu'.IndexOf($e) -lt 0) { throw 'invalid JSON escape' }
                    if ($e -eq 'u') {
                        if ($i + 5 -ge $n) { throw 'short unicode escape' }
                        for ($k = 1; $k -le 4; $k++) {
                            if ($Text[$i + 1 + $k] -notmatch '[0-9a-fA-F]') { throw 'invalid unicode escape' }
                        }
                        # 保留 \uXXXX 原文参与键文本，便于重复键比对
                        [void]$sb.Append('u' + $Text.Substring($i + 2, 4))
                        $i += 5; continue
                    }
                    [void]$sb.Append($e); $i += 2; continue
                }
                [void]$sb.Append($ch); $i++
            }
            if (-not $closed) { throw 'unterminated JSON string' }
            # 仅在对象键位置且字符串后紧跟冒号时做重复键登记
            $j = $i; while ($j -lt $n -and [char]::IsWhiteSpace($Text[$j])) { $j++ }
            if ($stack.Count -gt 0 -and $expectKey -and $j -lt $n -and $Text[$j] -eq ':') {
                $top = $stack.Peek()
                if (-not $top.Keys.Add($sb.ToString())) { throw 'duplicate JSON key' }
                $expectKey = $false
            }
            continue
        }
        if ($c -eq '{' -or $c -eq '[') {
            # 进入新容器：object 带键集合并期待首键，array 不期待键
            $keys = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
            $stack.Push([pscustomobject]@{ Kind = $(if ($c -eq '{') { 'object' } else { 'array' }); Keys = $keys })
            $expectKey = ($c -eq '{'); $i++; continue
        }
        if ($c -eq '}' -or $c -eq ']') {
            # 闭合容器前核对类型匹配，防止 {} 与 [] 交错
            if ($stack.Count -eq 0) { throw 'unexpected closing bracket' }
            $top = $stack.Peek()
            $want = $(if ($c -eq '}') { 'object' } else { 'array' })
            if ($top.Kind -ne $want) { throw 'mismatched closing bracket' }
            [void]$stack.Pop(); $expectKey = $false; $i++; continue
        }
        if ($c -eq ':') {
            # 冒号只允许出现在对象键之后
            if ($stack.Count -eq 0 -or $stack.Peek().Kind -ne 'object' -or $expectKey) { throw 'unexpected colon' }
            $expectKey = $false; $i++; continue
        }
        if ($c -eq ',') {
            # 逗号后不能紧跟闭合符（尾随逗号非法）；object 期待下一键
            if ($stack.Count -eq 0) { throw 'unexpected comma' }
            $j = $i + 1; while ($j -lt $n -and [char]::IsWhiteSpace($Text[$j])) { $j++ }
            if ($j -lt $n -and ($Text[$j] -eq '}' -or $Text[$j] -eq ']')) { throw 'trailing comma' }
            $expectKey = ($stack.Peek().Kind -eq 'object'); $i++; continue
        }
        # 拒绝 // 与 /* 注释
        if ($c -eq '/' -and $i + 1 -lt $n -and ($Text[$i + 1] -eq '/' -or $Text[$i + 1] -eq '*')) {
            throw 'JSON comments are not allowed'
        }
        # 数字与 true/false/null 按字面量整体消费；其他裸词（含 NaN/Infinity）直接拒绝
        if ($c -eq '-' -or ($c -ge '0' -and $c -le '9')) {
            if ($Text.Substring($i) -match '^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?') {
                $i += $Matches[0].Length; continue
            }
            throw 'invalid JSON number'
        }
        if ($Text.Substring($i) -match '^(true|false|null)') { $i += $Matches[0].Length; continue }
        throw 'unexpected JSON token'
    }
    # 扫描结束时所有容器必须闭合，且顶层必须是单个对象
    if ($stack.Count -ne 0) { throw 'unclosed JSON container' }
    return $true
}

# Read-StrictJsonObject：按 D02 读取并校验 JSON 配置文件；输入路径与是否显式指定，返回 PSCustomObject 或 $null。
# 默认路径缺失返回 $null；显式缺失 E_ARG(1)、读取被拒 E_PERM(4)、内容非法 E_JSON(3)。
function Read-StrictJsonObject {
    param([Parameter(Mandatory)][string]$Path, [bool]$Explicit = $false)
    $bytes = $null
    try {
        # 读取上限 +1 字节即可判断是否超过 1 MiB，避免读入超大文件
        $bytes = [System.IO.File]::ReadAllBytes($Path)
    } catch [System.IO.FileNotFoundException] {
        if ($Explicit) { New-CardFailure 1 'E_ARG' 'explicit config file not found' }
        Write-CardLog -Level 'WARN' -Event 'config.default_missing' -Rc 1 -Message 'default config missing; defaults used'
        return $null
    } catch [System.IO.DirectoryNotFoundException] {
        if ($Explicit) { New-CardFailure 1 'E_ARG' 'explicit config path not found' }
        Write-CardLog -Level 'WARN' -Event 'config.default_missing' -Rc 1 -Message 'default config missing; defaults used'
        return $null
    } catch [System.UnauthorizedAccessException] {
        New-CardFailure 4 'E_PERM' 'config read denied'
    } catch {
        New-CardFailure 2 'E_INTERNAL' ("config read failed: " + $_.Exception.GetType().Name)
    }
    # 超过 1 MiB 或含 UTF-8 BOM 直接按 E_JSON 拒绝
    if ($bytes.Length -gt $Script:MaxConfigBytes -or
        ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF)) {
        New-CardFailure 3 'E_JSON' 'config too large or contains UTF-8 BOM'
    }
    # 严格 UTF-8 解码拒绝非法字节序列
    try {
        $text = ([System.Text.UTF8Encoding]::new($false, $true)).GetString($bytes)
    } catch {
        New-CardFailure 3 'E_JSON' 'config is not valid UTF-8'
    }
    if (-not $text.Trim()) { New-CardFailure 3 'E_JSON' 'config is empty' }
    try {
        [void](Test-StrictJsonObjectText -Text $text)
        $obj = $text | ConvertFrom-Json -ErrorAction Stop
    } catch {
        New-CardFailure 3 'E_JSON' ("config JSON invalid: " + $_.Exception.Message)
    }
    # 顶层必须是对象，数组/标量按 E_JSON 拒绝
    if ($obj -isnot [pscustomobject]) { New-CardFailure 3 'E_JSON' 'config top-level must be an object' }
    return $obj
}

# Resolve-ConfigPath：确定配置路径与是否显式指定；输入命令行路径，返回 @{Path;Explicit}。
# 优先级：-ConfigPath > CSKF_CONFIG > ./cskf.json；显式值非空且必须对应存在的文件。
function Resolve-ConfigPath {
    param([string]$CliPath)
    # 命令行路径优先且视为显式指定，缺失时不静默回退
    if ($CliPath) { return @{ Path = $CliPath; Explicit = $true } }
    $envPath = [Environment]::GetEnvironmentVariable('CSKF_CONFIG')
    if ($envPath) { return @{ Path = $envPath; Explicit = $true } }
    return @{ Path = './cskf.json'; Explicit = $false }
}

# Merge-ConfigValue：四层合并单个字段；输入字段名、CLI 值、JSON 对象、默认值，返回字符串结果。
# 命令行 > CSKF_<NAME> > JSON 字段 > 默认值；JSON 字段非字符串归 E_VERIFY(3)。
function Merge-ConfigValue {
    param(
        [Parameter(Mandatory)][string]$Field,
        [Parameter(Mandatory)][string]$CliValue,
        [object]$JsonObj,
        [Parameter(Mandatory)][string]$DefaultValue
    )
    # 命令行非空值优先级最高
    if ($CliValue) { return $CliValue }
    # 环境变量名由字段名大写加 CSKF_ 前缀构成；空值视为未设置
    $envValue = [Environment]::GetEnvironmentVariable('CSKF_' + $Field.ToUpperInvariant())
    if ($envValue) { return $envValue }
    # JSON 字段必须显式为字符串，避免把数字/布尔静默转成文本
    if ($null -ne $JsonObj -and $null -ne $JsonObj.PSObject.Properties[$Field]) {
        $jsonValue = $JsonObj.$Field
        if ($jsonValue -isnot [string]) { New-CardFailure 3 'E_VERIFY' ("config field must be string: " + $Field) }
        return $jsonValue
    }
    return $DefaultValue
}
```
条件：见卡头前提；配置文件路径仅使用隔离靶场示例；`Test-StrictJsonObjectText` 只做语法与重复键扫描，取值由 `ConvertFrom-Json` 完成。
检测/噪声：读取配置会访问文件系统（主机审计可能记录文件读），不产生进程、服务、驱动或事件查询；错误消息只含异常类型与键名，不打印配置正文。

### 4. 配置校验与只读自检

本段把 `<VENDOR_PATTERN>` 转成安全的字面量/通配符正则，校验 `<OUTPUT_DIR>` 路径与 `<LOG_LEVEL>` 枚举，并在 `-Selftest` 分支仅做命令存在性与 x64 检查。**自检不执行任何 CIM、`Get-Process`、`fltmc`、`Get-WinEvent`、签名核验或目录创建**。

```powershell
# EDR进程服务驱动状态采集.ps1 第 4/11 段：配置校验与只读自检
# Convert-VendorRegex：把逗号分隔的字面量/通配符关键字转成 IgnoreCase 正则；输入模式字符串，返回正则对象。
# 每个关键字只允许 [A-Za-z0-9_.* -] 且拒绝连续 **；先 Escape 再把 * 还原为 .*，避免任意正则注入。
function Convert-VendorRegex {
    param([Parameter(Mandatory)][string]$Pattern)
    $tokens = $Pattern.Split(',') | ForEach-Object { $_.Trim() }
    # 限制关键字数量与空项，防止空模式匹配全部对象
    if ($tokens.Count -lt 1 -or $tokens.Count -gt 8 -or ($tokens | Where-Object { -not $_ })) {
        New-CardFailure 1 'E_ARG' 'vendor pattern requires 1-8 non-empty tokens'
    }
    $parts = foreach ($tok in $tokens) {
        if ($tok.Length -gt 64 -or $tok -notmatch $Script:TokenPattern -or $tok.Contains('**')) {
            New-CardFailure 1 'E_ARG' 'vendor pattern token contains unsupported characters'
        }
        # 只把 * 展开为 .*；其余字符按字面量转义
        ([regex]::Escape($tok) -replace '\\\*', '.*')
    }
    try { return [regex]::new(($parts -join '|'), [Text.RegularExpressions.RegexOptions]::IgnoreCase) }
    catch { New-CardFailure 1 'E_ARG' 'vendor pattern regex build failed' }
}

# Test-OutputDirPath：校验 <OUTPUT_DIR> 输入格式；输入路径字符串，返回归一化路径，失败按 E_ARG 退出。
# 拒绝 .. 段、通配符、超长路径与系统根目录；不在此处创建目录（由正式采集分支创建）。
function Test-OutputDirPath {
    param([Parameter(Mandatory)][string]$Path)
    if ($Path.Length -gt 260 -or $Path -match $Script:BadPathChars) {
        New-CardFailure 1 'E_ARG' 'output dir length or characters invalid'
    }
    # 按当前工作目录解析相对路径，供越界与系统目录检查
    $full = [System.IO.Path]::GetFullPath($Path)
    $segments = $full.Split([char[]]@('\', '/'), [StringSplitOptions]::RemoveEmptyEntries)
    if ($segments -contains '..') { New-CardFailure 1 'E_ARG' 'output dir must not contain .. segment' }
    # 禁止把基线写到系统目录根或系统盘根，降低误覆盖系统文件的风险
    $sysRoot = [System.IO.Path]::GetFullPath($env:SystemRoot).TrimEnd('\', '/')
    $driveRoot = [System.IO.Path]::GetPathRoot($full).TrimEnd('\', '/')
    if ($full.TrimEnd('\', '/') -eq $sysRoot -or ($driveRoot -and $full.TrimEnd('\', '/') -eq $driveRoot)) {
        New-CardFailure 1 'E_ARG' 'output dir must not be a system or drive root'
    }
    return $full
}

# Test-RuntimeConfig：完成四层合并与全部字段校验，返回运行配置对象；失败按对应退出码抛出。
# 输入 CliValues 散列表（config_path/vendor_pattern/output_dir/log_level）；设置全局日志阈值并返回正则与路径。
function Test-RuntimeConfig {
    param([Parameter(Mandatory)][hashtable]$CliValues)
    $cfgInfo = Resolve-ConfigPath -CliPath $CliValues['config_path']
    $jsonObj = Read-StrictJsonObject -Path $cfgInfo['Path'] -Explicit $cfgInfo['Explicit']
    # 按 D02 优先级合并四个字段，JSON 层仅在文件实际加载时参与
    $vendor = Merge-ConfigValue -Field 'vendor_pattern' -CliValue $CliValues['vendor_pattern'] `
        -JsonObj $jsonObj -DefaultValue $Script:DefaultVendorPattern
    $outDir = Merge-ConfigValue -Field 'output_dir' -CliValue $CliValues['output_dir'] `
        -JsonObj $jsonObj -DefaultValue $Script:DefaultOutputDir
    $level = Merge-ConfigValue -Field 'log_level' -CliValue $CliValues['log_level'] `
        -JsonObj $jsonObj -DefaultValue $Script:DefaultLogLevel
    # 枚举与格式校验失败统一归参数错误
    if (-not $Script:LogLevels.ContainsKey($level)) { New-CardFailure 1 'E_ARG' 'log_level must be DEBUG/INFO/WARN/ERROR' }
    $regex = Convert-VendorRegex -Pattern $vendor
    $outFull = Test-OutputDirPath -Path $outDir
    # 已知字段白名单：未知字段只记字段名，不打印其值
    $known = @('vendor_pattern', 'output_dir', 'log_level')
    if ($null -ne $jsonObj) {
        foreach ($prop in $jsonObj.PSObject.Properties) {
            if ($known -notcontains $prop.Name) {
                Write-CardLog -Level 'WARN' -Event 'config.unknown_field' -Rc 0 `
                    -Message ("unknown config field ignored: " + $prop.Name)
            }
        }
    }
    # 校验通过后再更新日志阈值，确保后续 config.loaded 按最终级别输出
    $Script:LogThreshold = $Script:LogLevels[$level]
    $tokenCount = $vendor.Split(',').Count
    Write-CardLog -Level 'INFO' -Event 'config.loaded' -Rc 0 `
        -Message ("config loaded: pattern_tokens=$tokenCount output=$outDir log_level=$level")
    return [pscustomobject]@{
        VendorPattern = $vendor
        VendorRegex = $regex
        OutputDir = $outFull
        LogLevel = $level
        ConfigLoaded = ($null -ne $jsonObj)
    }
}

# Invoke-Selftest：只读自检配置与命令可用性；输入运行配置，向 stdout 打印摘要，失败按 E_ARG 退出。
# 不执行任何 CIM/进程/模块/fltmc/事件/签名查询，不创建输出目录，不写基线文件。
function Invoke-Selftest {
    param([Parameter(Mandatory)][object]$Config)
    if (-not [Environment]::Is64BitOperatingSystem) { New-CardFailure 1 'E_ARG' 'x64 OS required' }
    # 只检查命令是否在会话中可见，不真正调用它们
    $required = @('Get-CimInstance', 'Get-Process', 'Get-WinEvent', 'Get-AuthenticodeSignature')
    foreach ($cmd in $required) {
        if (-not (Get-Command -Name $cmd -ErrorAction SilentlyContinue)) {
            New-CardFailure 1 'E_ARG' ("required cmdlet unavailable: " + $cmd)
        }
    }
    # Defender 命令与 fltmc 属于存在性检查：缺失时打印提示但自检仍可通过
    Import-Module Defender -ErrorAction SilentlyContinue
    $mp = [bool](Get-Command -Name 'Get-MpComputerStatus' -ErrorAction SilentlyContinue)
    $flt = [bool](Test-Path -LiteralPath (Join-Path $env:SystemRoot 'System32\fltmc.exe') -PathType Leaf)
    $summary = "selftest ok: pattern_tokens=$($Config.VendorPattern.Split(',').Count) " +
        "output=$($Config.OutputDir) log_level=$($Config.LogLevel) " +
        "powershell=$($PSVersionTable.PSVersion.ToString()) defender_cmd=$mp fltmc=$flt " +
        'no_query=1 no_write=1'
    Write-Output $summary
    Write-CardLog -Level 'INFO' -Event 'selftest.ok' -Rc 0 -Message 'read-only self-check passed; no query and no write'
}
```
条件：见卡头前提；`<VENDOR_PATTERN>` 仅作字面量/通配符匹配；`-Selftest` 不创建 `<OUTPUT_DIR>`。
检测/噪声：无独立系统行为；`Test-OutputDirPath` 只读路径元数据，`Invoke-Selftest` 仅解析命令名与打印摘要，`selftest.ok` 为程序自产日志。

### 5. 服务清单采集：Win32_Service

本段按 `<VENDOR_PATTERN>` 过滤 `Get-CimInstance -ClassName Win32_Service` 的 `Name`、`DisplayName`、`PathName`，输出 `State`、`StartMode`、`PathName`、`ProcessId`，并对可解析的服务可执行文件路径补记 `Get-AuthenticodeSignature` 签名者；WMI 查询失败按权限或系统错误记录后返回空集。

```powershell
# EDR进程服务驱动状态采集.ps1 第 5/11 段：服务清单采集（Win32_Service + 签名者）
# Get-ServiceBinaryPath：从 Win32_Service.PathName 提取首个可执行文件路径；输入原始命令行，返回路径或空串。
# 只处理以引号包裹的路径或首个以 .exe 结尾的标记，避免把服务参数误当二进制路径。
function Get-ServiceBinaryPath {
    param([string]$PathName)
    if (-not $PathName) { return '' }
    $trimmed = $PathName.Trim()
    # 以双引号开头的路径：取首个闭合引号之间的内容
    if ($trimmed.StartsWith('"')) {
        $end = $trimmed.IndexOf('"', 1)
        if ($end -gt 1) { return $trimmed.Substring(1, $end - 1) }
        return ''
    }
    # 未加引号但含空格时，扫描首个以 .exe 结尾的标记
    foreach ($part in ($trimmed -split '\s+')) {
        if ($part -match '\.exe$') { return $part.Trim('"') }
    }
    # 无空格的单标记路径直接返回
    return $(if ($trimmed -match '\.exe$') { $trimmed } else { '' })
}

# Get-SignatureInfo：只读查询本地文件 Authenticode 签名；输入文件路径，返回签名状态与签名者主题的散列表。
# 离线靶场不做吊销列表联网；文件不存在、路径为空或无签名分别返回可迁移状态文本。
function Get-SignatureInfo {
    param([string]$FilePath)
    $result = [ordered]@{ signature_status = 'not_checked'; signer_subject = '' }
    if (-not $FilePath) { $result['signature_status'] = 'path_empty'; return $result }
    if (-not (Test-Path -LiteralPath $FilePath -PathType Leaf)) {
        $result['signature_status'] = 'file_not_found'; return $result
    }
    try {
        # Get-AuthenticodeSignature 仅验证本地签名与本地缓存证书链，不发起网络请求
        $sig = Get-AuthenticodeSignature -FilePath $FilePath -ErrorAction Stop
        $result['signature_status'] = [string]$sig.Status
        # SignerCertificate 可能为 null（未签名或签名无效），逐项判空避免 StrictMode 报错
        if ($null -ne $sig.SignerCertificate -and $sig.SignerCertificate.Subject) {
            $result['signer_subject'] = [string]$sig.SignerCertificate.Subject
        }
    } catch {
        # 权限不足或文件被占用只影响当前项的签名字段，不中断基线采集
        $result['signature_status'] = 'access_denied_or_error'
        Add-CollectError -Stage 'signature' -Item ([IO.Path]::GetFileName($FilePath)) -Short 'E_PERM' `
            -Detail $_.Exception.Message
    }
    return $result
}

# Get-LabServiceRows：采集匹配 <VENDOR_PATTERN> 的服务清单；输入 VendorRegex，返回 @{Rows;Total}。
# 顶层 WMI 权限失败按 E_PERM(4) 抛出，其他 CIM 失败按 E_INTERNAL(2) 抛出；单行解析失败按项跳过。
function Get-LabServiceRows {
    param([Parameter(Mandatory)][regex]$VendorRegex)
    $all = $null
    try {
        # 显式 -Property 列表减少 WMI 回传字段；只读查询，不调用任何服务控制方法
        $all = @(Get-CimInstance -ClassName Win32_Service `
            -Property 'Name', 'DisplayName', 'PathName', 'State', 'StartMode', 'ProcessId' -ErrorAction Stop)
    } catch {
        # DCOM/WMI 服务不可用或访问被拒时区分权限与系统错误
        if ($_.Exception.Message -match 'Access is denied|access denied') {
            New-CardFailure 4 'E_PERM' 'Win32_Service query denied'
        }
        New-CardFailure 2 'E_INTERNAL' ("Win32_Service query failed: " + $_.Exception.GetType().Name)
    }
    $rows = [System.Collections.Generic.List[object]]::new()
    foreach ($svc in $all) {
        $name = [string]$svc.Name; $display = [string]$svc.DisplayName; $path = [string]$svc.PathName
        # 按名称、显示名与 PathName 三字段做大小写不敏感匹配
        if (-not ($VendorRegex.IsMatch($name) -or $VendorRegex.IsMatch($display) -or $VendorRegex.IsMatch($path))) {
            continue
        }
        $binary = Get-ServiceBinaryPath -PathName $path
        $sig = Get-SignatureInfo -FilePath $binary
        # 路径无法解析时显式标记，避免把服务参数当可执行文件做签名判断
        if (-not $binary -and $path) { $sig['signature_status'] = 'path_unparsed' }
        $rows.Add([ordered]@{
            section = 'services'
            name = $name
            display_name = $display
            state = [string]$svc.State
            start_mode = [string]$svc.StartMode
            path_name = $path
            process_id = [int]$svc.ProcessId
            binary_path = $binary
            signature_status = $sig['signature_status']
            signer_subject = $sig['signer_subject']
        })
    }
    Write-CardLog -Level 'INFO' -Event 'services.collected' -Rc 0 `
        -Message ("services scanned: total=$($all.Count) matched=$($rows.Count)")
    return @{ Rows = $rows.ToArray(); Total = $all.Count }
}
```
条件：见卡头前提；本段需 WMI/CIM 服务可用；`PathName` 中带参数的服务只在提取出 `.exe` 路径时补记签名者。
检测/噪声：`Get-CimInstance Win32_Service` 为只读 WMI 查询（可对应 Sysmon 19/20 或 WMI 活动日志中的查询线索，取决于审计配置）；`Get-AuthenticodeSignature` 只读本地文件且不联网；若签名文件不可读只产生 `item.error` 日志。

### 6. 进程与模块清单采集：Get-Process / -Module

本段先以 `Get-Process` 枚举进程并按进程名与 `.Path` 匹配 `<VENDOR_PATTERN>`，再对匹配进程调用 `Get-Process -Id <pid> -Module` 记录模块 `FileName`、`Company`、`FileVersion` 与按需签名者。受保护进程的 `Access denied` 逐项记为 `modules_status='access_denied'` 并继续，PID 0/4 跳过模块枚举。

```powershell
# EDR进程服务驱动状态采集.ps1 第 6/11 段：进程与模块清单采集
# Get-ModuleVersionFields：读取 ProcessModule 的版本资源字段；输入模块对象，返回 @{Company;FileVersion}。
# 5.1/7.4 的 ETS 通常提供 Company/FileVersion；缺失时回退到 FileVersionInfo，两者都来自 PE 版本资源，可被伪造。
function Get-ModuleVersionFields {
    param([Parameter(Mandatory)][object]$Module)
    $company = ''; $fileVersion = ''
    # 优先取 PowerShell 扩展类型提供的 Company/FileVersion 属性
    if ($null -ne $Module.PSObject.Properties['Company']) { $company = [string]$Module.Company }
    if ($null -ne $Module.PSObject.Properties['FileVersion']) { $fileVersion = [string]$Module.FileVersion }
    # 回退到 .NET 原生 FileVersionInfo（StrictMode 下先探测属性存在性）
    if (-not $company -and $null -ne $Module.PSObject.Properties['FileVersionInfo'] -and
        $null -ne $Module.FileVersionInfo) {
        $company = [string]$Module.FileVersionInfo.CompanyName
    }
    if (-not $fileVersion -and $null -ne $Module.PSObject.Properties['FileVersionInfo'] -and
        $null -ne $Module.FileVersionInfo) {
        $fileVersion = [string]$Module.FileVersionInfo.FileVersion
    }
    return @{ Company = $company; FileVersion = $fileVersion }
}

# Get-LabProcessRows：采集匹配 <VENDOR_PATTERN> 的进程与模块；输入 VendorRegex，返回 @{Rows;Modules;DeniedCount;Total}。
# 进程/.Path/模块访问失败按项记入 errors 并继续；只有顶层 Get-Process 失败才按权限或系统错误抛出。
function Get-LabProcessRows {
    param([Parameter(Mandatory)][regex]$VendorRegex)
    # 顶层枚举一次进程列表；不请求 IncludeUserName，避免额外权限与用户名采集
    try { $all = @(Get-Process -ErrorAction Stop) }
    catch {
        if ($_.Exception.Message -match 'Access is denied|access denied|拒绝访问') {
            New-CardFailure 4 'E_PERM' 'Get-Process enumeration denied'
        }
        New-CardFailure 2 'E_INTERNAL' ("Get-Process failed: " + $_.Exception.GetType().Name)
    }
    $rows = [System.Collections.Generic.List[object]]::new()
    $modules = [System.Collections.Generic.List[object]]::new()
    $denied = 0
    foreach ($proc in $all) {
        $procId = [int]$proc.Id
        $name = [string]$proc.ProcessName
        $procPath = ''
        # 受保护/系统进程的 .Path 可能直接抛 Access denied，须单独捕获
        try { $procPath = [string]$proc.Path }
        catch {
            $denied++
            Add-CollectError -Stage 'process_path' -Item $name -Short 'E_PERM' -Detail $_.Exception.Message
        }
        # 仅对进程名或可执行路径命中的对象开展模块枚举，控制成本与噪声
        if (-not ($VendorRegex.IsMatch($name) -or $VendorRegex.IsMatch($procPath))) { continue }
        $procSig = Get-SignatureInfo -FilePath $procPath
        $modStatus = 'not_collected'
        $modCount = 0
        # PID 0（System Idle Process）与 PID 4（System）没有常规用户态模块，直接跳过
        if ($procId -ne 0 -and $procId -ne 4) {
            try {
                # -Module 只读枚举该进程已加载模块；受保护进程常在此处返回 Access denied
                $loaded = @(Get-Process -Id $procId -Module -ErrorAction Stop)
                $modStatus = 'ok'
                foreach ($mod in $loaded) {
                    # 单进程与全局模块行上限，防止异常进程撑爆报告
                    if ($modCount -ge $Script:MaxModulesPerProcess -or $modules.Count -ge $Script:MaxTotalModules) {
                        $modStatus = 'truncated'; break
                    }
                    $mPath = [string]$mod.FileName
                    $ver = Get-ModuleVersionFields -Module $mod
                    # 仅对命中模式或与进程同目录的模块做签名核验，避免检查全部系统 DLL
                    $needSig = $VendorRegex.IsMatch([string]$mod.ModuleName) -or
                               $VendorRegex.IsMatch($mPath) -or $VendorRegex.IsMatch($ver.Company)
                    $mSig = $(if ($needSig) { Get-SignatureInfo -FilePath $mPath }
                              else { [ordered]@{ signature_status = 'not_checked'; signer_subject = '' } })
                    # 模块行归属进程，便于 CSV 按进程分组对照
                    $modules.Add([ordered]@{
                        section = 'modules'
                        process_id = $procId
                        process_name = $name
                        module_name = [string]$mod.ModuleName
                        file_name = $mPath
                        company = $ver.Company
                        file_version = $ver.FileVersion
                        signature_status = $mSig['signature_status']
                        signer_subject = $mSig['signer_subject']
                    })
                    $modCount++
                }
            } catch {
                # 受保护进程（PPL 等）的 Access denied 是预期失败面，不结束整体采集
                if ($_.Exception.Message -match 'Access is denied|access denied|拒绝访问') {
                    $modStatus = 'access_denied'; $denied++
                    Add-CollectError -Stage 'process_modules' -Item "$name($procId)" -Short 'E_PERM' `
                        -Detail $_.Exception.Message
                } else {
                    $modStatus = 'error'
                    Add-CollectError -Stage 'process_modules' -Item "$name($procId)" -Short 'E_INTERNAL' `
                        -Detail $_.Exception.Message
                }
            }
        } else { $modStatus = 'skipped_system_pid' }
        $rows.Add([ordered]@{
            section = 'processes'
            process_id = $procId
            process_name = $name
            path = $procPath
            modules_status = $modStatus
            module_count = $modCount
            signature_status = $procSig['signature_status']
            signer_subject = $procSig['signer_subject']
        })
    }
    # 受保护进程被拒时单独写一条 WARN 摘要，便于判断基线覆盖缺口
    if ($denied -gt 0) {
        Write-CardLog -Level 'WARN' -Event 'modules.denied' -Rc 4 `
            -Message ("protected or restricted process reads denied: count=$denied")
    }
    Write-CardLog -Level 'INFO' -Event 'processes.collected' -Rc 0 `
        -Message ("processes scanned: total=$($all.Count) matched=$($rows.Count) module_rows=$($modules.Count)")
    return @{ Rows = $rows.ToArray(); Modules = $modules.ToArray(); DeniedCount = $denied; Total = $all.Count }
}
```
条件：见卡头前提；本段需 `Get-Process -Module` 在 Windows 平台可用；对 PPL/受保护进程的 `Access denied` 属预期失败面，不退出。
检测/噪声：`Get-Process -Module` 可能触发进程句柄查询与模块枚举遥测（依 EDR/ETW 配置）；`Company`/`FileVersion` 来自可伪造的版本资源，签名者以 `Get-AuthenticodeSignature` 为准；`modules.denied` 为程序自产日志。

### 7. 驱动与过滤驱动采集：Win32_SystemDriver 与 fltmc

本段用 `Get-CimInstance Win32_SystemDriver` 读取驱动 `Name`、`DisplayName`、`State`、`StartMode`、`PathName` 并按 `<VENDOR_PATTERN>` 过滤，同时对可解析路径记录签名者；随后以全路径调用 `fltmc.exe filters` 解析过滤驱动与 altitude，并在 altitude 列缺失时用只读 `fltmc.exe instances` 补全。

```powershell
# EDR进程服务驱动状态采集.ps1 第 7/11 段：驱动与过滤驱动采集
# Get-LabDriverRows：采集匹配 <VENDOR_PATTERN> 的内核驱动；输入 VendorRegex，返回 @{Rows;Total}。
# 非管理员导致部分 PathName/State 为空时保留可见字段并记 skipped；顶层 CIM 访问被拒按 E_PERM 抛出。
function Get-LabDriverRows {
    param([Parameter(Mandatory)][regex]$VendorRegex)
    try {
        # 只读 CIM 查询；驱动类服务与文件系统驱动都在此类中出现
        $all = @(Get-CimInstance -ClassName Win32_SystemDriver `
            -Property 'Name', 'DisplayName', 'State', 'StartMode', 'PathName' -ErrorAction Stop)
    } catch {
        if ($_.Exception.Message -match 'Access is denied|access denied|拒绝访问') {
            New-CardFailure 4 'E_PERM' 'Win32_SystemDriver query denied'
        }
        New-CardFailure 2 'E_INTERNAL' ("Win32_SystemDriver query failed: " + $_.Exception.GetType().Name)
    }
    $rows = [System.Collections.Generic.List[object]]::new()
    foreach ($drv in $all) {
        $name = [string]$drv.Name; $display = [string]$drv.DisplayName; $path = [string]$drv.PathName
        if (-not ($VendorRegex.IsMatch($name) -or $VendorRegex.IsMatch($display) -or $VendorRegex.IsMatch($path))) {
            continue
        }
        # 非管理员可能看不到完整 PathName；空路径按 skipped 记录，不猜测驱动文件
        $sig = Get-SignatureInfo -FilePath $path
        if (-not $path) {
            $sig['signature_status'] = 'skipped_non_admin_or_empty'
            Add-CollectError -Stage 'driver_path' -Item $name -Short 'E_PERM' `
                -Detail 'driver PathName unavailable (non-admin or protected)'
        }
        $rows.Add([ordered]@{
            section = 'drivers'
            name = $name
            display_name = $display
            state = [string]$drv.State
            start_mode = [string]$drv.StartMode
            path_name = $path
            signature_status = $sig['signature_status']
            signer_subject = $sig['signer_subject']
        })
    }
    Write-CardLog -Level 'INFO' -Event 'drivers.collected' -Rc 0 `
        -Message ("drivers scanned: total=$($all.Count) matched=$($rows.Count)")
    return @{ Rows = $rows.ToArray(); Total = $all.Count }
}

# Get-FltmcAltitudeMap：只读执行 fltmc.exe instances，建立过滤驱动名到 altitude 的映射。
# 输出 Hashtable；当 filters 表未显示 altitude 列时用于补全；命令失败返回空表并按项记录错误。
function Get-FltmcAltitudeMap {
    param([string]$FltmcPath)
    $map = @{}
    # 仅解析 "Filter Volume Altitude ..." 行形状，跳过本地化表头与说明行
    $output = @(& $FltmcPath instances 2>&1 | ForEach-Object { [string]$_ })
    foreach ($line in $output) {
        if ($line -match '^\s*(?<filter>\S+)\s+(?<volume>\S+)\s+(?<altitude>\d+)\s+') {
            $map[$Matches['filter']] = $Matches['altitude']
        }
    }
    return $map
}

# Get-LabFilterRows：调用 fltmc.exe filters 采集过滤驱动与 altitude；输入 FltmcPath、VendorRegex，返回 @{Rows;Total;Status}。
# fltmc 通常需要管理员；拒绝访问只记入 errors 并返回 status='access_denied'，不终止基线生成。
function Get-LabFilterRows {
    param([Parameter(Mandatory)][string]$FltmcPath, [Parameter(Mandatory)][regex]$VendorRegex)
    # 2>&1 合并标准输出与错误，ErrorRecord 统一转字符串后按行形状解析
    $output = @(& $FltmcPath filters 2>&1 | ForEach-Object { [string]$_ })
    $exitCode = $LASTEXITCODE
    if ($exitCode -ne 0) {
        $joined = $output -join ' '
        $isDenied = $joined -match 'Access is denied|access denied|拒绝访问'
        Add-CollectError -Stage 'fltmc_filters' -Item 'fltmc.exe' `
            -Short $(if ($isDenied) { 'E_PERM' } else { 'E_INTERNAL' }) -Detail $joined
        Write-CardLog -Level 'WARN' -Event 'filters.collected' -Rc $(if ($isDenied) { 4 } else { 2 }) `
            -Message ("fltmc filters unavailable: exit=$exitCode denied=$isDenied")
        return @{ Rows = @(); Total = 0; Status = $(if ($isDenied) { 'access_denied' } else { 'error' }) }
    }
    # 先尝试从 instances 取 altitude 映射；失败不影响 filters 本身的行解析
    $altitudeMap = Get-FltmcAltitudeMap -FltmcPath $FltmcPath
    $rows = [System.Collections.Generic.List[object]]::new()
    $parsed = 0
    foreach ($line in $output) {
        # 行形状：过滤名 + 实例数 + Frame + 可选 Altitude；本地化表头与分隔线自然被跳过
        if ($line -match '^\s*(?<name>\S+)\s+(?<instances>\d+)\s+(?<frame>\d+)(?:\s+(?<altitude>\d+))?\s*$') {
            $parsed++
            $name = $Matches['name']
            # 先探测可选命名组键，避免 StrictMode 下读取未匹配的 $Matches['altitude'] 报错
            $altInLine = $(if ($Matches.Contains('altitude')) { [string]$Matches['altitude'] } else { '' })
            $altitude = $(if ($altInLine) { $altInLine }
                          elseif ($altitudeMap.ContainsKey($name)) { [string]$altitudeMap[$name] } else { '' })
            # 保存 raw_line 便于核对不同系统语言与字段布局的差异
            $rows.Add([ordered]@{
                section = 'filter_drivers'
                filter_name = $name
                instances = [int]$Matches['instances']
                frame = [int]$Matches['frame']
                altitude = $altitude
                matched_vendor = $VendorRegex.IsMatch($name)
                raw_line = $line.Trim()
            })
        }
    }
    $matched = @($rows | Where-Object { $_.matched_vendor }).Count
    Write-CardLog -Level 'INFO' -Event 'filters.collected' -Rc 0 `
        -Message ("fltmc filters parsed: rows=$parsed matched=$matched altitude_filled=$($altitudeMap.Count)")
    return @{ Rows = $rows.ToArray(); Total = $parsed; Status = 'ok' }
}
```
条件：见卡头前提；`fltmc.exe` 取 `$env:SystemRoot\System32\fltmc.exe` 全路径，需管理员读取完整清单；部分构建的 `fltmc filters` 不显示 altitude 列，此时由只读 `fltmc instances` 补全，仍取不到记空串。
检测/噪声：`fltmc.exe` 是只读系统工具，其进程创建（Sysmon 1/安全 4688）与命令行 `filters`/`instances` 是主要可观测面；表头本地化按数值行形状跳过，不产生状态改动。

### 8. Defender 保护状态采集：Get-MpComputerStatus

本段在 Defender 模块存在时只读调用 `Get-MpComputerStatus`，提取实时保护与篡改保护状态及若干版本/扫描年龄字段；命令不存在或属性在不同构建上缺失都作为可迁移的 `status` 文本记录，不中断采集，也不调用任何 Defender 设置命令。

```powershell
# EDR进程服务驱动状态采集.ps1 第 8/11 段：Defender 保护状态采集
# Get-LabDefenderStatus：只读读取 Get-MpComputerStatus；无输入，返回有序散列表基线行。
# 命令不存在记 command_not_found(3 语义但非致命)，调用失败记 error 并写 item.error；不修改任何 Defender 配置。
function Get-LabDefenderStatus {
    # Defender 模块在部分 7.x 会话不会自动加载，先只读导入；失败视为命令不可用
    Import-Module Defender -ErrorAction SilentlyContinue
    $cmd = Get-Command -Name 'Get-MpComputerStatus' -ErrorAction SilentlyContinue
    if (-not $cmd) {
        Write-CardLog -Level 'WARN' -Event 'defender.status' -Rc 1 `
            -Message 'Get-MpComputerStatus unavailable: status=command_not_found'
        return [ordered]@{
            section = 'defender'
            status = 'command_not_found'
            real_time_protection_enabled = $null
            tamper_protection_state = $null
            available_fields = ''
        }
    }
    try {
        # 只读查询本地 Defender 状态，不接受任何 Set-* 或策略写入
        $st = Get-MpComputerStatus -ErrorAction Stop
    } catch {
        $isDenied = $_.Exception.Message -match 'Access is denied|access denied|拒绝访问'
        Add-CollectError -Stage 'defender_status' -Item 'Get-MpComputerStatus' `
            -Short $(if ($isDenied) { 'E_PERM' } else { 'E_INTERNAL' }) -Detail $_.Exception.Message
        Write-CardLog -Level 'WARN' -Event 'defender.status' -Rc $(if ($isDenied) { 4 } else { 2 }) `
            -Message 'Get-MpComputerStatus query failed'
        return [ordered]@{
            section = 'defender'
            status = $(if ($isDenied) { 'access_denied' } else { 'error' })
            real_time_protection_enabled = $null
            tamper_protection_state = $null
            available_fields = ''
        }
    }
    # 按属性存在性读取，兼容不同 Windows 构建上 TamperProtection 与 IsTamperProtected 的名称差异
    $realTime = $(if ($null -ne $st.PSObject.Properties['RealTimeProtectionEnabled']) {
        [bool]$st.RealTimeProtectionEnabled } else { $null })
    $tamper = $(if ($null -ne $st.PSObject.Properties['IsTamperProtected']) { [bool]$st.IsTamperProtected }
                elseif ($null -ne $st.PSObject.Properties['TamperProtection']) { [bool]$st.TamperProtection }
                else { $null })
    # 附带只读上下文字段；仅收录实际存在的属性名与值，不猜测默认值
    $wanted = @('AntivirusEnabled', 'AMServiceEnabled', 'AntispywareEnabled',
                'BehaviorMonitorEnabled', 'IoavProtectionEnabled', 'OnAccessProtectionEnabled',
                'AntivirusSignatureVersion', 'AMProductVersion', 'QuickScanAge', 'FullScanAge')
    $extra = [ordered]@{}
    $present = [System.Collections.Generic.List[string]]::new()
    foreach ($field in $wanted) {
        if ($null -ne $st.PSObject.Properties[$field]) {
            $extra[$field] = $st.$field
            $present.Add($field)
        }
    }
    $row = [ordered]@{
        section = 'defender'
        status = 'ok'
        real_time_protection_enabled = $realTime
        tamper_protection_state = $tamper
        available_fields = ($present -join ',')
    }
    # 把存在的附加字段合并到同一行，供 CSV/JSON 对照
    foreach ($key in $extra.Keys) { $row[$key] = $extra[$key] }
    Write-CardLog -Level 'INFO' -Event 'defender.status' -Rc 0 `
        -Message ("defender status read: real_time=$realTime tamper=$tamper fields=$($present.Count)")
    return $row
}
```
条件：见卡头前提；`Get-MpComputerStatus` 存在时只读调用；篡改保护字段名随 Windows 构建变化，按属性探测取值。
检测/噪声：Defender 模块加载与状态查询通常不产生 Sysmon 进程创建；`defender.status` 为程序自产日志，只记布尔状态与字段数，不输出主机身份或策略密钥。

### 9. 近期服务安装与状态变化事件：Get-WinEvent

本段用 `Get-WinEvent -FilterHashtable @{LogName='System'; Id=7045}` 读取近期服务安装，解析 `ServiceName`/`ImagePath`/`ServiceType`/`StartType`/`AccountName` 并按 `<VENDOR_PATTERN>` 标记命中；再以同样的只读方式关联 System 7036/7040 与 Security 4697，审计未开启或无匹配事件时记录跳过/空结果而不退出。

```powershell
# EDR进程服务驱动状态采集.ps1 第 9/11 段：近期服务安装与状态变化事件采集
# Get-EventDataValue：从事件 XML 中读取指定 EventData/Data 值；输入 XmlDocument 与字段名，返回文本或空串。
# 字段名限定为字母数字下划线，避免把配置字符串拼进 XPath；节点不存在返回空串。
function Get-EventDataValue {
    param([Parameter(Mandatory)][xml]$Xml, [Parameter(Mandatory)][string]$Name)
    if ($Name -notmatch '^[A-Za-z0-9_]+$') { return '' }
    # 只查询固定字段白名单的 Data 节点，不解析任意事件正文
    $node = $Xml.SelectSingleNode("//EventData/Data[@Name='$Name']")
    return $(if ($null -ne $node) { [string]$node.InnerText } else { '' })
}

# Format-EventUtc：把事件时间格式化为 RFC 3339 UTC 毫秒；输入 DateTime 或 $null，返回字符串。
# 空时间返回空串，避免 StrictMode 下对 null 调用方法中断单行事件解析。
function Format-EventUtc {
    param($TimeValue)
    if ($null -eq $TimeValue) { return '' }
    return ([datetime]$TimeValue).ToUniversalTime().ToString(
        'yyyy-MM-ddTHH:mm:ss.fffZ', [Globalization.CultureInfo]::InvariantCulture)
}

# Get-LabServiceEvents：读取 7045 及关联 7036/7040/4697；输入 VendorRegex、回溯天数，返回 @{Rows;Counts}。
# 7045 是需求行要求的主查询；“无匹配事件”按空结果处理，权限不足/日志关闭记入 errors 并继续。
function Get-LabServiceEvents {
    param([Parameter(Mandatory)][regex]$VendorRegex, [int]$Days = 30)
    $start = (Get-Date).AddDays(-$Days)
    $rows = [System.Collections.Generic.List[object]]::new()
    $counts = [ordered]@{ event_7045 = 0; service_state_7036_7040 = 0; audit_4697 = 0 }
    # 主查询：System 日志 7045（服务安装），FilterHashtable 按StartTime限制回溯窗口
    try {
        $installEvents = @(Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 7045; StartTime = $start } `
            -MaxEvents $Script:MaxEventRows -ErrorAction Stop)
        $counts['event_7045'] = $installEvents.Count
    } catch {
        # 5.1/7.4 无匹配事件时抛 NoMatchingEventsFound，属于正常空结果
        $noMatch = $_.FullyQualifiedErrorId -match 'NoMatchingEventsFound' -or
                   $_.Exception.Message -match 'No events were found|没有找到'
        if (-not $noMatch) {
            $isDenied = $_.Exception.Message -match 'Access is denied|access denied|拒绝访问'
            Add-CollectError -Stage 'event_7045' -Item 'System' `
                -Short $(if ($isDenied) { 'E_PERM' } else { 'E_INTERNAL' }) -Detail $_.Exception.Message
        }
        $installEvents = @()
    }
    foreach ($ev in $installEvents) {
        try { [xml]$xml = $ev.ToXmlString() }
        catch {
            # 单条事件 XML 损坏只跳过该条，不影响其余事件
            Add-CollectError -Stage 'event_7045_parse' -Item ([string]$ev.RecordId) -Short 'E_VERIFY' -Detail $_.Exception.Message
            continue
        }
        $svcName = Get-EventDataValue -Xml $xml -Name 'ServiceName'
        $imagePath = Get-EventDataValue -Xml $xml -Name 'ImagePath'
        $account = Get-EventDataValue -Xml $xml -Name 'AccountName'
        $rows.Add([ordered]@{
            section = 'service_events'
            event_id = 7045
            log_name = 'System'
            time_created_utc = Format-EventUtc -TimeValue $ev.TimeCreated
            provider_name = [string]$ev.ProviderName
            service_name = $svcName
            image_path = $imagePath
            service_type = Get-EventDataValue -Xml $xml -Name 'ServiceType'
            start_type = Get-EventDataValue -Xml $xml -Name 'StartType'
            account_name = $account
            matched_vendor = ($VendorRegex.IsMatch($svcName) -or $VendorRegex.IsMatch($imagePath) -or
                              $VendorRegex.IsMatch($account))
        })
    }
    # 关联只读查询：7036/7040 记录服务状态与启动类型变化，4697 记录审核策略下的服务安装
    $correlations = @(
        @{ LogName = 'System'; Id = @(7036, 7040); Key = 'service_state_7036_7040' },
        @{ LogName = 'Security'; Id = 4697; Key = 'audit_4697' }
    )
    foreach ($q in $correlations) {
        try {
            $extra = @(Get-WinEvent -FilterHashtable @{ LogName = $q.LogName; Id = $q.Id; StartTime = $start } `
                -MaxEvents $Script:MaxEventRows -ErrorAction Stop)
            $counts[$q.Key] = $extra.Count
            foreach ($ev in $extra) {
                # 关联事件以摘要行保存；Message 已由系统格式化，仅取前 256 字符控体积
                $msg = ([string]$ev.Message -replace '[\r\n]+', ' ')
                $excerpt = $msg.Substring(0, [Math]::Min(256, $msg.Length))
                $rows.Add([ordered]@{
                    section = 'service_events'
                    event_id = [int]$ev.Id
                    log_name = $q.LogName
                    time_created_utc = Format-EventUtc -TimeValue $ev.TimeCreated
                    provider_name = [string]$ev.ProviderName
                    service_name = ''
                    image_path = ''
                    service_type = ''
                    start_type = ''
                    account_name = ''
                    message_excerpt = $excerpt
                    matched_vendor = $VendorRegex.IsMatch($msg)
                })
            }
        } catch {
            # 4697 需要 Security 审核策略启用；日志关闭、无事件或权限不足都按跳过记录
            $noMatch = $_.FullyQualifiedErrorId -match 'NoMatchingEventsFound' -or
                       $_.Exception.Message -match 'No events were found|没有找到'
            if (-not $noMatch) {
                $isDenied = $_.Exception.Message -match 'Access is denied|access denied|拒绝访问'
                Add-CollectError -Stage ('event_' + $q.Key) -Item $q.LogName `
                    -Short $(if ($isDenied) { 'E_PERM' } else { 'E_INTERNAL' }) -Detail $_.Exception.Message
            }
            $counts[$q.Key] = 'skipped'
        }
    }
    Write-CardLog -Level 'INFO' -Event 'events.collected' -Rc 0 `
        -Message ("service events read: 7045=$($counts['event_7045']) 7036_7040=$($counts['service_state_7036_7040']) 4697=$($counts['audit_4697']) rows=$($rows.Count)")
    return @{ Rows = $rows.ToArray(); Counts = $counts }
}
```
条件：见卡头前提；7045 主查询需要 System 日志可读；4697 还依赖 Security 审核策略已启用，7036/7040 依赖 System 日志策略，未启用属预期缺口。
检测/噪声：事件读取本身通常不产生新的安全事件；`events.collected` 为程序自产日志，只记计数不输出事件正文；`matched_vendor` 只是报告筛选标记，不代表告警判定。

### 10. CSV/JSON 基线输出

本段把各分节行写出到 `<OUTPUT_DIR>`：`baseline.json`（UTF-8 无 BOM，`ConvertTo-Json -Depth 8`）和按分节拆分的 `<section>.csv`（自建 RFC 4180 转义，规避 5.1 `Export-Csv -Encoding UTF8` 的 BOM 差异）；目录不存在时仅在本段创建，输出失败按权限或参数错误分类。

```powershell
# EDR进程服务驱动状态采集.ps1 第 10/11 段：CSV/JSON 基线输出
# ConvertTo-CsvField：按 RFC 4180 转义单个单元格；输入任意值，返回 CSV 字段文本。
# null 写空串；含逗号、双引号或换行时用双引号包裹并把内部双引号翻倍。
function ConvertTo-CsvField {
    param($Value)
    if ($null -eq $Value) { return '' }
    $s = [string]$Value
    if ($s -match '[",\r\n]') { return '"' + ($s -replace '"', '""') + '"' }
    return $s
}

# Write-CsvSection：把一个分节的有序散列表数组写成 UTF-8 无 BOM CSV；输入 Rows 与 Path，返回写入字节数。
# 列集合取首行的键序；空分节不写文件并返回 0；写失败按 E_PERM/E_INTERNAL 抛出。
function Write-CsvSection {
    param([array]$Rows, [Parameter(Mandatory)][string]$Path)
    if ($null -eq $Rows -or $Rows.Count -eq 0) { return 0 }
    $columns = @($Rows[0].Keys)
    $sb = [System.Text.StringBuilder]::new()
    # 先写表头，列名同样做 CSV 转义
    [void]$sb.AppendLine((($columns | ForEach-Object { ConvertTo-CsvField -Value $_ }) -join ','))
    foreach ($row in $Rows) {
        # 按首行列序逐行取值，缺失列写空串而不错位
        $cells = foreach ($col in $columns) {
            $val = $(if ($row.Contains($col)) { $row[$col] } else { $null })
            ConvertTo-CsvField -Value $val
        }
        [void]$sb.AppendLine(($cells -join ','))
    }
    $text = $sb.ToString()
    try {
        # 显式 UTF8Encoding($false) 保证 5.1/7.4 都不写 BOM
        [System.IO.File]::WriteAllText($Path, $text, [System.Text.UTF8Encoding]::new($false))
    } catch [System.UnauthorizedAccessException] {
        New-CardFailure 4 'E_PERM' ('csv write denied: ' + [IO.Path]::GetFileName($Path))
    } catch {
        New-CardFailure 2 'E_INTERNAL' ('csv write failed: ' + $_.Exception.GetType().Name)
    }
    return [System.Text.Encoding]::UTF8.GetByteCount($text)
}

# Export-LabBaseline：创建 <OUTPUT_DIR> 并写出 baseline.json 与分节 CSV；输入运行配置与各分节结果，返回总字节数。
# 不采集主机名或用户名；JSON 深度显式设 8 以容纳事件与错误数组；权限错误归 E_PERM(4)。
function Export-LabBaseline {
    param(
        [Parameter(Mandatory)][object]$Config,
        [Parameter(Mandatory)][array]$Services,
        [Parameter(Mandatory)][array]$Processes,
        [Parameter(Mandatory)][array]$Modules,
        [Parameter(Mandatory)][array]$Drivers,
        [Parameter(Mandatory)][array]$Filters,
        [Parameter(Mandatory)][object]$Defender,
        [Parameter(Mandatory)][array]$Events,
        [Parameter(Mandatory)][array]$Errors,
        [long]$DurationMs = 0
    )
    # 仅在正式采集阶段创建输出目录；已存在目录不覆盖其他文件
    try {
        if (-not (Test-Path -LiteralPath $Config.OutputDir -PathType Container)) {
            [void](New-Item -ItemType Directory -Path $Config.OutputDir -Force -ErrorAction Stop)
        }
    } catch [System.UnauthorizedAccessException] {
        New-CardFailure 4 'E_PERM' 'output directory creation denied'
    } catch {
        New-CardFailure 1 'E_ARG' 'output directory creation failed'
    }
    # 基线摘要不含 COMPUTERNAME/USERNAME；generated_at_utc 仅作采集时间锚点
    $report = [ordered]@{
        schema = 'cskf.edr-state.baseline/1'
        generated_at_utc = [DateTimeOffset]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ss.fffZ', [Globalization.CultureInfo]::InvariantCulture)
        scope = 'isolated-lab-readonly-local'
        powershell_version = $PSVersionTable.PSVersion.ToString()
        vendor_pattern = $Config.VendorPattern
        output_dir = $Config.OutputDir
        summary = [ordered]@{
            services = $Services.Count
            processes = $Processes.Count
            modules = $Modules.Count
            drivers = $Drivers.Count
            filter_drivers = $Filters.Count
            service_events = $Events.Count
            read_errors = $Errors.Count
            duration_ms = $DurationMs
        }
        services = $Services
        processes = $Processes
        modules = $Modules
        drivers = $Drivers
        filter_drivers = $Filters
        defender = $Defender
        service_events = $Events
        errors = $Errors
    }
    $jsonPath = Join-Path $Config.OutputDir 'baseline.json'
    $json = $report | ConvertTo-Json -Depth 8
    try {
        # UTF-8 无 BOM 写出，避免 5.1 默认 Out-File 编码差异
        [System.IO.File]::WriteAllText($jsonPath, $json, [System.Text.UTF8Encoding]::new($false))
    } catch [System.UnauthorizedAccessException] {
        New-CardFailure 4 'E_PERM' 'baseline.json write denied'
    } catch {
        New-CardFailure 2 'E_INTERNAL' 'baseline.json write failed'
    }
    $totalBytes = [System.Text.Encoding]::UTF8.GetByteCount($json)
    # 按分节写出 CSV，便于表格工具与邮件外分流；events/errors 为混合字段，统一写 service_events.csv/errors.csv
    $sections = @(
        @{ Name = 'services'; Rows = $Services },
        @{ Name = 'processes'; Rows = $Processes },
        @{ Name = 'modules'; Rows = $Modules },
        @{ Name = 'drivers'; Rows = $Drivers },
        @{ Name = 'filter_drivers'; Rows = $Filters },
        @{ Name = 'defender'; Rows = @($Defender) },
        @{ Name = 'service_events'; Rows = $Events },
        @{ Name = 'errors'; Rows = $Errors }
    )
    foreach ($sec in $sections) {
        $csvPath = Join-Path $Config.OutputDir ($sec.Name + '.csv')
        $totalBytes += Write-CsvSection -Rows $sec.Rows -Path $csvPath
    }
    Write-CardLog -Level 'INFO' -Event 'report.written' -Rc 0 `
        -Message ('baseline written: format=json+csv dir=' + $Config.OutputDir) -Bytes $totalBytes
    return $totalBytes
}
```
条件：见卡头前提；输出目录须在当前用户可写的隔离靶场位置；已存在同名 `baseline.json`/`<section>.csv` 会被覆盖，测试前先备份。
检测/噪声：创建目录与写文件会产生文件系统遥测（Sysmon 11/12 或文件审计，取决于配置）；日志只记输出目录与总字节数，不记完整路径清单或事件正文。

### 11. 主流程编排与异常兜底

本段串起配置校验、自检与正式采集，每个分节顶层异常先记 `item.error` 再按 `E_PERM`/`E_INTERNAL` 退出，避免静默产生残缺报告；`Invoke-Main` 之后由 `try/catch` 统一输出 `fatal` 日志与 D02 退出码。脚本以 `powershell -NoProfile -File` 调用，不在交互会话点源执行。

```powershell
# EDR进程服务驱动状态采集.ps1 第 11/11 段：主流程编排与异常兜底
# Invoke-Collection：按顺序执行六类只读采集并输出基线；输入运行配置，成功返回 0，顶层失败按 D02 退出码抛出。
# 单项失败（受保护进程、非管理员驱动路径、fltmc 被拒、命令缺失）已在各函数内记录并继续；此处只处理顶层阻断。
function Invoke-Collection {
    param([Parameter(Mandatory)][object]$Config)
    $watch = [Diagnostics.Stopwatch]::StartNew()
    Write-CardLog -Level 'INFO' -Event 'collection.begin' -Rc 0 -Message 'read-only baseline collection started'
    # fltmc 使用系统目录全路径，防止 PATH 或当前目录中的同名程序被误执行
    $fltmcPath = Join-Path $env:SystemRoot 'System32\fltmc.exe'
    $services = @(); $processes = @(); $modules = @(); $drivers = @()
    $filters = @(); $events = @()
    # 分节包装器：把顶层失败先记入 errors，再保留原退出码与短码向上抛出
    $runStage = {
        param([string]$Stage, [scriptblock]$Action)
        try { return & $Action }
        catch {
            $cardErr = Get-CardFailure -ErrorRecord $_
            if ($null -ne $cardErr) {
                Add-CollectError -Stage $Stage -Item 'collection' -Short ([string]$cardErr.CardShort) `
                    -Detail ([string]$cardErr.CardDetail)
                New-CardFailure ([int]$cardErr.CardExit) ([string]$cardErr.CardShort) ([string]$cardErr.CardDetail)
            }
            Add-CollectError -Stage $Stage -Item 'collection' -Short 'E_INTERNAL' -Detail $_.Exception.Message
            New-CardFailure 2 'E_INTERNAL' ("collection stage failed: " + $Stage)
        }
    }
    # 1) 服务清单；2) 进程与模块；3) 驱动；4) 过滤驱动；5) Defender；6) 服务安装与状态事件
    $svcResult = & $runStage 'services' { Get-LabServiceRows -VendorRegex $Config.VendorRegex }
    $services = @($svcResult.Rows)
    $procResult = & $runStage 'processes' { Get-LabProcessRows -VendorRegex $Config.VendorRegex }
    $processes = @($procResult.Rows); $modules = @($procResult.Modules)
    $drvResult = & $runStage 'drivers' { Get-LabDriverRows -VendorRegex $Config.VendorRegex }
    $drivers = @($drvResult.Rows)
    $fltResult = & $runStage 'fltmc_filters' { Get-LabFilterRows -FltmcPath $fltmcPath -VendorRegex $Config.VendorRegex }
    $filters = @($fltResult.Rows)
    $defender = & $runStage 'defender_status' { Get-LabDefenderStatus }
    $evtResult = & $runStage 'service_events' { Get-LabServiceEvents -VendorRegex $Config.VendorRegex -Days $Script:MaxEventDays }
    $events = @($evtResult.Rows)
    # 写出 JSON/CSV 基线；写入失败按权限或参数错误退出
    $watch.Stop()
    [void](Export-LabBaseline -Config $Config -Services $services -Processes $processes -Modules $modules `
        -Drivers $drivers -Filters $filters -Defender $defender -Events $events `
        -Errors $Script:Errors.ToArray() -DurationMs $watch.ElapsedMilliseconds)
    Write-CardLog -Level 'INFO' -Event 'collection.done' -Rc 0 `
        -Message 'read-only baseline collection finished' -DurationMs $watch.ElapsedMilliseconds
    return 0
}

# Invoke-Main：脚本入口编排；无输入，返回退出码 0；-Help 与 -Selftest 不执行采集查询。
# 非 x64 操作系统按 E_ARG 退出；未知 PowerShell 参数在 param() 绑定阶段即失败（原生退出码 1）。
function Invoke-Main {
    if ($Help) {
        # 用法文本只含本地占位符与参数名，不含真实主机、凭据或外部地址
        Write-Output 'EDR 进程/服务/驱动状态只读采集（R-C2X-259，隔离靶场只读）'
        Write-Output '  -ConfigPath <file>       JSON 配置入口（D02：-ConfigPath > CSKF_CONFIG > ./cskf.json）'
        Write-Output '  -VendorPattern <tokens>  逗号分隔的字面量/通配符关键字，默认 cskf-lab'
        Write-Output '  -OutputDir <dir>         基线输出目录，默认 ./edr-baseline'
        Write-Output '  -LogLevel <L>            DEBUG|INFO|WARN|ERROR，默认 INFO'
        Write-Output '  -Selftest                只读配置与命令可用性自检；不查询、不写文件'
        Write-Output '  -Help                    打印本消息'
        return 0
    }
    # x64 检查在配置加载前执行，避免在 32 位会话里产生误导性的空清单
    if (-not [Environment]::Is64BitOperatingSystem) { New-CardFailure 1 'E_ARG' 'x64 OS required' }
    $cli = @{
        config_path = $ConfigPath
        vendor_pattern = $VendorPattern
        output_dir = $OutputDir
        log_level = $LogLevel
    }
    $config = Test-RuntimeConfig -CliValues $cli
    if ($Selftest) { Invoke-Selftest -Config $config; return 0 }
    return Invoke-Collection -Config $config
}

# 顶层异常兜底：受控散列表原样映射 D02 退出码；原生异常按权限/参数/内部错误分类，统一写 fatal 日志。
try {
    $exitCode = Invoke-Main
} catch {
    $cardErr = Get-CardFailure -ErrorRecord $_
    if ($null -ne $cardErr) {
        $code = [int]$cardErr.CardExit
        Write-CardLog -Level 'ERROR' -Event 'fatal' -Rc $code -Message 'aborted' `
            -Err ("$($cardErr.CardShort): $($cardErr.CardDetail)")
        exit $code
    }
    # 原生权限/参数异常按 D02 第 5.1 节归类，不输出完整异常正文以免泄漏本地路径
    $ex = $_.Exception
    $code = 2; $short = 'E_INTERNAL'
    if ($ex -is [System.UnauthorizedAccessException]) { $code = 4; $short = 'E_PERM' }
    elseif ($ex -is [System.ArgumentException] -or
            $ex -is [System.Management.Automation.ParameterBindingException]) { $code = 1; $short = 'E_ARG' }
    Write-CardLog -Level 'ERROR' -Event 'fatal' -Rc $code -Message 'aborted: unexpected exception' `
        -Err ($short + ': ' + $ex.GetType().Name)
    exit $code
}
exit $exitCode
```
条件：见卡头前提；以 `powershell -NoProfile -File` 或 `pwsh -NoProfile -File` 调用；`-Selftest` 与 `-Help` 不写 `<OUTPUT_DIR>`。
检测/噪声：`powershell.exe`/`pwsh` 进程创建、脚本块日志（PowerShell 4104，取决于脚本块日志策略）与基线文件写入是可观测面；`fatal` 按退出码 0–4 输出短码，不含路径清单与事件正文。

## 预期行为与失败分支

| 情况 | 脚本行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `-Help` | 打印用法与占位符说明，不读配置、不查询 | 0 | `E_OK` |
| `-Selftest` | 完成四层配置合并、`<VENDOR_PATTERN>`/`<OUTPUT_DIR>`/`<LOG_LEVEL>` 校验、x64 与命令存在性检查；`stdout` 输出 `selftest ok: ... no_query=1 no_write=1`；不创建目录、不写文件 | 0 | `E_OK`（`selftest.ok`） |
| 正常只读采集 | 依次完成服务、进程/模块、驱动、过滤驱动、Defender、7045/7036/7040/4697 与签名者采集，输出 `baseline.json` 与分节 CSV | 0 | `E_OK`（`collection.done`、`report.written`） |
| `Get-Process -Module` 对受保护进程报 `Access denied` | 记录 `stage='process_modules'`、`short_code='E_PERM'` 与 `modules_status='access_denied'`，保留进程级行，继续采集其他进程 | 0 | `modules.denied`（WARN）、`item.error` |
| 非管理员导致部分驱动 `PathName` 不可读 | 保留可见的 `State`/`StartMode`/`Name`，记 `stage='driver_path'`、`short_code='E_PERM'` 与 `signature_status='skipped_non_admin_or_empty'` | 0 | `item.error`（WARN） |
| `Get-MpComputerStatus` 命令不存在 | 记 `status='command_not_found'` 并继续，其余分节照常输出 | 0 | `defender.status`（WARN） |
| `fltmc.exe filters` 返回 `Access is denied.` 或 altitude 列缺失 | 拒绝访问时记 `status='access_denied'` 与 `item.error`；列缺失时由只读 `fltmc instances` 补全，仍取不到写空串 | 0 | `filters.collected`、`item.error` |
| `Get-WinEvent` 7045 无匹配事件 / 4697 审核未开启 | 无匹配按空结果处理；4697 不可读记 `counts.audit_4697='skipped'` 与 `item.error` | 0 | `events.collected` |
| `Win32_Service`/`Win32_SystemDriver` 顶层查询被拒或 WMI 不可用 | 顶层阻断，写 `errors` 后按权限或系统错误退出 | 4 或 2 | `E_PERM` / `E_INTERNAL`（`item.error`、`fatal`） |
| 显式 `-ConfigPath`/`CSKF_CONFIG` 不存在、模式/路径/枚举非法、非 x64、输出目录创建失败 | 不进入采集，按参数错误退出 | 1 | `E_ARG`（`fatal`；未知 PowerShell 参数在绑定阶段原生退出 1） |
| 配置 JSON 语法错误、BOM、非 UTF-8、注释、重复键、尾随逗号、`NaN`/`Infinity`、顶层非对象、超 1 MiB | 文件层拒绝，不进入采集 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型非字符串 | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 配置文件读取或基线文件写出被拒 | 不生成残缺报告，按权限错误退出 | 4 | `E_PERM`（`fatal`） |

## 对应检测观测

以下按需求行与库内 [Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[内核回调与驱动检测](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/README.md) 整理；事件号与字段以目标 Windows 版本清单为准，规则名与阈值**写卡时回填**。本卡为文档核对，未在实机采集事件。

- **本卡产出的基线清单与判读边界**：`baseline.json` 与分节 CSV 给出匹配 `<VENDOR_PATTERN>` 的服务（`Name`/`DisplayName`/`State`/`StartMode`/`PathName`/`ProcessId`/签名者）、进程与模块（路径、`Company`、`FileVersion`/签名者）、内核驱动（`State`/`StartMode`/`PathName`/签名者）、过滤驱动与 `altitude`、Defender 实时保护与篡改保护状态、近期 7045/7036/7040/4697 及 `errors`。签名者用于回答“谁签了这个二进制”，`Company`/`FileVersion` 来自可伪造的版本资源，`altitude` 是筛选器层级顺序，**都不能单独作为恶意判定**；受保护进程 `Access denied` 和非管理员驱动信息缺失是权限缺口，不是攻击证据。
- **服务安装与状态变化事件**：服务安装对应 System `7045`（字段 `ServiceName`、`ImagePath`、`ServiceType`、`StartType`、`AccountName`）与 Security `4697`（需审核策略启用，含 `ServiceName`、`ImagePath`、`ServiceType`、`StartType`、`SubjectUserName`/`SubjectUserSid`）；服务状态变化对应 System `7036`（服务进入运行/停止状态）与 `7040`（启动类型变化）。把 7045/4697 的 `ImagePath` 与本卡 `services.csv` 的 `path_name`、`drivers.csv` 的 `path_name` 对齐，可解释新服务/驱动加载来源；误报来自正常软件安装、系统更新与 EDR 自身升级。
- **脚本自身执行与只读查询遥测**：PowerShell 脚本执行可见 4688（含 `powershell.exe`/`pwsh.exe` 命令行与 `-File` 参数；命令行审计需启用）、Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）与 PowerShell `4104`（脚本块日志开启时的 `ScriptBlockText`/`Path`）。`Get-CimInstance` 对 `Win32_Service`/`Win32_SystemDriver` 的只读访问在部分版本可对应 WMI-Activity 运维日志或 Sysmon 19/20（WmiEventFilter/Consumer，取决于是否注册持久化订阅；普通查询通常**不**触发 19/20，属常见误判点）。`fltmc.exe filters`/`instances` 是短生命周期子进程，可见 Sysmon 1/4688；签名核验只读本地文件，通常不产生 Sysmon 11/12 写事件，而基线写出会产生 Sysmon 11/12（`CreateFile`/`FileCreate`）与文件审计记录。
- **驱动与过滤驱动观测面**：Sysmon 6（`DriverLoad`：`ImageLoaded`、`Signature`、`Signed`、`Hash`）记录新加载内核驱动，可与 `drivers.csv` 的 `state`/`path_name` 和签名者互相印证；`fltmc filters` 的 `altitude` 与 `filter_drivers.csv` 对应文件系统微过滤驱动加载顺序，altitude 突变通常对应产品版本/筛选器集合变化而非“被卸载”，但筛选器从清单消失需结合 7036/7040 与 Sysmon 6 判断是否异常。具体驱动签名与回调注册细节见上文 [内核回调与驱动检测](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/README.md)。
- **ATT&CK 回填**：`T1518.001`（Security Software Discovery，<https://attack.mitre.org/techniques/T1518/001/>；对应枚举安全产品进程/服务/驱动清单的侦察行为类别）、`T1007`（System Service Discovery，<https://attack.mitre.org/techniques/T1007/>；对应服务与驱动状态查询）、`T1082`（System Information Discovery，<https://attack.mitre.org/techniques/T1082/>；对应保护状态与系统清单信息）。此处的 ID 是检测映射标注，不代表本卡实施绕过或停用；管理员例行资产巡检与本卡只读查询高度相似，**误报条件**包括定时任务基线采集、软件安装审计与 EDR 自巡检，须结合调用主体、父进程、时间窗与是否伴随写操作区分。库内该卡专属检测规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 本卡不修改服务、进程、驱动、注册表或 Defender 策略，无状态回滚需求；所有改动仅限 `<OUTPUT_DIR>` 下的 `baseline.json`、分节 CSV 与调用方重定向的 `stderr` 日志。
- 删除测试产物：`Remove-Item -LiteralPath '<OUTPUT_DIR>' -Recurse -Force`（仅针对隔离靶场专用目录，删除前确认目录内无其他资料）与重定向的日志/临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无基线、日志或配置残留。
- 恢复环境变量：清除当前 shell 临时设置的 `CSKF_CONFIG`、`CSKF_VENDOR_PATTERN`、`CSKF_OUTPUT_DIR`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`），复验 `Get-ChildItem Env:CSKF_*` 为空或回到测试前取值。
- 复验只读约束：用 `-Selftest` 不查询、不写文件地复核配置；正式采集前后分别只读执行 `Get-CimInstance Win32_Service -Property Name,State,StartMode` 与 `Get-CimInstance Win32_SystemDriver -Property Name,State,StartMode` 对比关键服务/驱动状态，确认没有状态变化；若曾为采集启用 PowerShell 脚本块日志或事件订阅，用备份配置恢复并停掉自建会话。
- 靶场对象清理：若基线中的自建测试服务/驱动由其他卡创建，按对应卡的删除命令清理并复验 7045/7036 事件与清单一致；不删除或停用第三方产品。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-259 需求行与交付约定）、[代码卡 README](README.md)（目录用途；本次按限制只写卡文件，未改 README 与交接表）。
- [EDR 用户态模块与钩子清单采集](EDR模块与钩子清单采集.md)（R-C2X-254，相邻的只读模块/签名采集卡）、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[内核回调与驱动检测](../../../检测响应/终端检测机制深挖/内核回调与驱动检测/README.md)：事件字段、检测方向与规则入口。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Win32_Service class | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-service> | Windows 10/11 CIM 类文档 | 文档 CC BY 4.0 |
| Win32_SystemDriver class | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-systemdriver> | Windows 10/11 CIM 类文档 | 文档 CC BY 4.0 |
| Get-Process | Microsoft | <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/get-process> | PowerShell 5.1/7.4 | 文档 CC BY 4.0 |
| Get-WinEvent | Microsoft | <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/get-winevent> | PowerShell 5.1/7.4 | 文档 CC BY 4.0 |
| Get-AuthenticodeSignature | Microsoft | <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.security/get-authenticodesignature> | PowerShell 5.1/7.4 | 文档 CC BY 4.0 |
| Get-MpComputerStatus | Microsoft | <https://learn.microsoft.com/en-us/powershell/module/defender/get-mpcomputerstatus> | Windows Defender 模块 | 文档 CC BY 4.0 |
| Fltmc command-line tool | Microsoft | <https://learn.microsoft.com/en-us/windows-hardware/drivers/install/fltmc-command-line-tool> | Windows 10/11 驱动安装文档 | 文档 CC BY 4.0 |
| Common CSV format（RFC 4180） | IETF | <https://www.rfc-editor.org/rfc/rfc4180> | RFC 4180（2005-10） | IETF Trust 许可 |
| MITRE ATT&CK：T1518.001 / T1007 / T1082 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1518/001/> ；<https://attack.mitre.org/techniques/T1007/> ；<https://attack.mitre.org/techniques/T1082/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 PowerShell 脚本为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、cmdlet 名称、WMI 类名、事件编号、ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；示例模式、时间戳与日志均为虚构或隔离靶场占位值。文中不包含真实 C2 地址、令牌、凭据、密钥、真实主机名与第三方产品停用步骤。
取得日期：2026-12-23。
