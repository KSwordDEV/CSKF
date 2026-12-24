# 新 Provider 与 ETW-TI 消费面只读观测（PowerShell）
语言/运行时：PowerShell 5.1 / 7.x（只读观测脚本） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：系统自带 `logman.exe`、`tracerpt.exe`、`Get-WinEvent` 与 `Get-CimInstance`；无第三方模块 ｜ 前提与权限：仅已授权隔离靶场与自备测试程序；第 1 段只读、无需管理员；第 2 段创建临时 ETW 会话需管理员，订阅 `Microsoft-Windows-Threat-Intelligence` 还需具备 `PS_PROTECTED_ANTIMALWARE_LIGHT` 的受保护消费者，普通管理员预期收到拒绝访问，不绕过、不篡改、不修改目标进程 ｜ 动作：读取 OS 构建号与 ETW-TI Provider 清单 → 记录会话基线 → 尝试创建离线 ETL 只读会话并在 `finally` 中停止 → 解析 Task 计数并写 JSON 报告 ｜ 占位符：`<ETW_SESSION>`、`<ETL_FILE>`、`<REPORT_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡从**检测视角**给出 ETW-TI（`Microsoft-Windows-Threat-Intelligence`，GUID `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）在隔离靶场上的只读观测方法：先核对目标版本 Provider 清单与既有会话，再尝试建立一个短时离线 ETL 会话并按 Task 计数，最后清理会话与临时文件。脚本不补丁任何函数、不停止他人会话、不改 Provider 启用状态、不修改 `EPROCESS->Protection`，也不绕过 PPL 限制；若权限不足则如实记录覆盖缺口。

ETW-TI 由内核发射、由受保护用户态代理服务消费；Task/Keyword 映射取自库内 [EtwTiViewer 拆解注释](../../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md) 第 3 节，标「上游代码所述」，字段名与编号随 Windows 构建变化。与 [EtwEventWrite补丁.md](EtwEventWrite补丁.md) 第 3 节呼应：用户态 `ntdll!EtwEventWrite` 补丁不影响内核 ETW-TI 发射，但普通管理员订阅不到 TI 时不能把「无事件」判为「无行为」。

`校验：` PowerShell 语法解析（不执行脚本内容）：`$tokens = $null; $errs = $null; [System.Management.Automation.Language.Parser]::ParseFile('<CARD_SCRIPT>', [ref]$tokens, [ref]$errs) | Out-Null; if ($errs.Count -gt 0) { $errs | Format-List } else { 'syntax-ok' }`（PowerShell 5.1/7.x；`<CARD_SCRIPT>` 为本卡保存的 `.ps1` 路径）。

## 代码单元

源码按职责分为 2 段，保存为 `新Provider与ETW-TI消费面.ps1`（UTF-8 无 BOM）；按序拼合去掉段标注注释即得完整脚本。

### 1. 参数、只读清单核对与会话基线

本段声明 `<ETW_SESSION>`、`<ETL_FILE>`、`<REPORT_FILE>`、`<LOG_LEVEL>` 与 `-CheckOnly` 开关，固定 ETW-TI Provider GUID 与上游 Task 名称表，输出自产 JSON Lines 日志；随后只读读取 OS 构建号/UBR、Provider manifest 与现有 ETW 会话基线，不创建或修改任何会话。

```powershell
# 新Provider与ETW-TI消费面.ps1 第 1/2 段：参数、清单只读核对与会话基线
[CmdletBinding()]
param(
    [string]$EtwSession = '<ETW_SESSION>',
    [string]$EtlFile = '<ETL_FILE>',
    [string]$ReportFile = '<REPORT_FILE>',
    [ValidateSet('DEBUG', 'INFO', 'WARN', 'ERROR')][string]$LogLevel = 'INFO',
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
# 固定 ETW-TI Provider GUID；Task 编号到名称的映射来源于库内 EtwTiViewer 拆解注释（上游代码所述，随版本变化）
$tiGuid = 'F4E1897C-BB5D-5668-F1D8-040F4D8DD344'
$tiKeywordMask = '0xFFFFFFFFFFFFFFFF'
$tiTasks = [ordered]@{
    1 = 'ALLOCVM'; 2 = 'PROTECTVM'; 3 = 'MAPVIEW'
    4 = 'QUEUEUSERAPC'; 5 = 'SETTHREADCONTEXT'
    6 = 'READVM'; 7 = 'WRITEVM'
    8 = 'SUSPENDRESUME_THREAD'; 9 = 'SUSPENDRESUME_PROCESS'; 10 = 'DRIVER_DEVICE'
}
$levelOrder = @{ DEBUG = 0; INFO = 1; WARN = 2; ERROR = 3 }
function Write-LabLog {
    param([string]$Level, [string]$Event, [string]$Message)
    # 只输出程序自产 JSON Lines 到 stdout，不写系统日志或注册表
    if ($levelOrder[$Level] -lt $levelOrder[$LogLevel]) { return }
    $row = [ordered]@{
        ts        = (Get-Date).ToUniversalTime().ToString('o')
        level     = $Level
        component = 'etwti-observe'
        event     = $Event
        msg       = $Message
    }
    Write-Output ($row | ConvertTo-Json -Compress)
}
# 路径护栏：输出报告所在目录必须存在，避免 finally 阶段因路径不存在而掩盖真实错误
$reportDir = Split-Path -Parent $ReportFile
if (-not (Test-Path -LiteralPath $reportDir -PathType Container)) {
    Write-LabLog 'ERROR' 'path.reject' 'report directory does not exist'
    exit 1
}
# 只读采集 OS 构建号与 UBR；不同 UBR 的 ETW-TI Task/Keyword 清单可能变化
$os = Get-CimInstance Win32_OperatingSystem
Write-LabLog 'INFO' 'os.baseline' ("build={0}.{1} arch={2}" -f $os.BuildNumber, $os.UBR, $os.OSArchitecture)
# 读取 Provider manifest：没有注册清单不代表内核 Provider 不可用，记录为待核对
$manifest = Get-WinEvent -ListProvider 'Microsoft-Windows-Threat-Intelligence' -ErrorAction SilentlyContinue
if ($null -ne $manifest) {
    Write-LabLog 'INFO' 'ti.manifest' ("tasks={0} events={1}" -f $manifest.Tasks.Count, $manifest.Events.Count)
    foreach ($task in $manifest.Tasks) {
        Write-LabLog 'DEBUG' 'ti.task' ("id={0} name={1}" -f $task.Id, $task.Name)
    }
} else {
    Write-LabLog 'WARN' 'ti.manifest.missing' 'provider manifest unavailable; task names remain unverified'
}
# 记录现有 ETW 会话基线，确认没有同名会话残留；失败时按覆盖缺口记录而非中止
$sessionLines = @(logman query -ets 2>$null | Where-Object { $_ -match [regex]::Escape($tiGuid) -or $_ -match [regex]::Escape($EtwSession) })
Write-LabLog 'INFO' 'session.baseline' ("matching_lines={0}" -f $sessionLines.Count)
```
条件：仅在已授权隔离靶场执行；`<REPORT_FILE>` 所在目录须预先存在，`-CheckOnly` 时只做本段与报告输出，不接触 ETW 会话。
检测/噪声：`Get-CimInstance`、`Get-WinEvent` 与 `logman query -ets` 为只读查询，不产生目标侧事件；`stdout` 上的 JSON Lines 是本程序自产记录，不是系统遥测，不含真实地址、令牌或凭据。

### 2. 只读会话尝试、事件计数与 finally 清理

本段在 `-CheckOnly` 未置位时尝试创建短时离线 ETL 会话；成功则在 5 秒观察窗后停止会话、用 `tracerpt` 转 XML 并按 Task 计数，失败则把 `ERROR_ACCESS_DENIED` 归为 ETW-TI 覆盖缺口。`finally` 保证本脚本创建的会话一定停止并写出 JSON 摘要。

```powershell
# 新Provider与ETW-TI消费面.ps1 第 2/2 段：只读会话尝试、事件计数与 finally 清理
$started = $false
$summary = [ordered]@{
    ti_guid         = $tiGuid
    keyword_mask    = $tiKeywordMask
    check_only      = [bool]$CheckOnly
    session_started = $false
    access_denied   = $false
    etl_events      = 0
    tasks           = @{}
}
try {
    if ($CheckOnly) {
        Write-LabLog 'INFO' 'observe.checkonly' 'no ETW session created or modified'
        $summary | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $ReportFile -Encoding UTF8
        return
    }
    # 只尝试创建离线 ETL 会话，不停止已有会话、不禁用 Provider、不修改任何目标进程
    $output = & logman start $EtwSession -p "{$tiGuid}" $tiKeywordMask -o $EtlFile -ets 2>&1
    $rc = $LASTEXITCODE
    if ($rc -eq 0) {
        $started = $true
        $summary.session_started = $true
        Write-LabLog 'INFO' 'session.started' ("session={0}" -f $EtwSession)
        # 等待一个短观察窗；窗口内只做等待，不主动触发目标进程行为
        Start-Sleep -Seconds 5
        & logman stop $EtwSession -ets 2>&1 | Out-Null
        $started = $false
        Write-LabLog 'INFO' 'session.stopped' 'read-only TI session stopped'
        # 解析 ETL 为 XML 并按 Task 计数；字段名与 Task 映射随版本变化，仅作参考统计
        if (Test-Path -LiteralPath $EtlFile) {
            $xmlFile = Join-Path (Split-Path -Parent $EtlFile) ($EtwSession + '.xml')
            & tracerpt $EtlFile -o $xmlFile -of XML 2>&1 | Out-Null
            if (Test-Path -LiteralPath $xmlFile) {
                [xml]$parsed = Get-Content -LiteralPath $xmlFile -Raw
                $events = @($parsed.Events.Event)
                $summary.etl_events = $events.Count
                foreach ($evt in $events) {
                    $taskId = 0
                    if (-not [int]::TryParse([string]$evt.Task, [ref]$taskId)) { $taskId = -1 }
                    $key = if ($tiTasks.Contains($taskId)) { [string]$tiTasks[$taskId] } else { "Task_$($evt.Task)" }
                    if (-not $summary.tasks.Contains($key)) { $summary.tasks[$key] = 0 }
                    $summary.tasks[$key] = [int]$summary.tasks[$key] + 1
                }
                Write-LabLog 'INFO' 'etl.parsed' ("events={0}" -f $events.Count)
            } else {
                Write-LabLog 'WARN' 'etl.xml.missing' 'tracerpt did not produce XML'
            }
        }
    } else {
        # 普通管理员预期收到拒绝访问：ETW-TI 需 PPL Anti-Malware 消费者；记录为覆盖缺口，不做任何绕过
        $text = ($output | Out-String).Trim()
        $summary.access_denied = ($text -match 'Access is denied|0x5|拒绝访问')
        Write-LabLog 'WARN' 'session.denied' ("logman rc={0}; ETW-TI requires PPL Anti-Malware consumer; coverage gap recorded" -f $rc)
    }
} finally {
    # 无论成功、失败或按 Ctrl+C 中断，都确保本脚本创建的会话被停止
    if ($started) {
        & logman stop $EtwSession -ets 2>&1 | Out-Null
        Write-LabLog 'WARN' 'session.cleanup' 'forced stop from finally'
    }
    $summary | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $ReportFile -Encoding UTF8
    Write-LabLog 'INFO' 'report.written' ("file={0}" -f $ReportFile)
}
```
条件：创建 ETW 会话需管理员且 `<ETW_SESSION>` 不得与现有会话重名；`<ETL_FILE>` 与 `<REPORT_FILE>` 放在隔离机临时目录；订阅 ETW-TI 需受保护消费者，普通会话失败属预期分支。
检测/噪声：`logman start`/`stop` 会产生 ETW 会话配置变更与 ETW 会话管理事件，`tracerpt` 与 `Set-Content` 会产生本地文件写入；脚本不停止他人会话、不禁用 Provider，但临时 ETL 与 XML 含事件内容，须在不入库的临时目录处理并清理。

## 预期输出与失败分支

- 只读分支（`-CheckOnly`）：`stdout` 输出 `os.baseline`、`ti.manifest` 或 `ti.manifest.missing`、`session.baseline`、`observe.checkonly`、`report.written`；`<REPORT_FILE>` 中 `session_started=false`、`check_only=true`。
- 有权限且成功创建会话：出现 `session.started`、`session.stopped`、`etl.parsed`；`<REPORT_FILE>` 的 `etl_events` 与 `tasks` 反映观察窗内按 Task 的计数（可能为 0，取决于窗口内是否有活动事件）。
- 普通管理员预期失败：`logman start` 返回非零并出现 `session.denied`，`<REPORT_FILE>` 中 `access_denied=true`、`session_started=false`；这是覆盖缺口，不是「无 ETW-TI 事件」的证据。
- 其他失败：`<REPORT_FILE>` 目录不存在 → `path.reject` 并退出 1；`tracerpt` 未产出 XML → `etl.xml.missing`；同名会话已存在 → `logman` 返回 `ERROR_ALREADY_EXISTS`，需换 `<ETW_SESSION>` 或先核对会话归属，不擅自停止已有会话。

## 对应检测观测

- 本卡自身：ETW 会话创建与停止（`StartTraceW`/`ControlTraceW` 类管理事件）、`logman`/`tracerpt`/`powershell` 进程启动（Sysmon 1/4688）与临时文件写入（Sysmon 11，视采集配置）；按 [检测映射-主机与内存.md](../../检测映射-主机与内存.md) 第 3.5 节与 [ETW 检测映射](../../../../终端检测机制深挖/ETW架构与绕过/检测映射.md) 2.1、2.5 节纳入采集健康基线，避免把采集器自身会话误判为篡改。
- ETW-TI 事件面：若由具备 PPL 权限的靶场采集器采集，`PROTECTVM`/`WRITEVM`/`ALLOCVM`/`MAPVIEW`/`QUEUEUSERAPC`/`SETTHREADCONTEXT` 等 Task 可作为 [PoolParty线程池注入.md](../../注入/PoolParty线程池注入.md)、[Ekko计时器.md](../sleep/Ekko计时器.md)、[分页守卫按需解密执行.md](../../../../../网络流量/控制通道与远程任务/代码卡/memory/分页守卫按需解密执行.md) 等卡的内核层对照；Task/Keyword 映射写「上游代码所述」，落地规则前按目标版本清单核对。
- ATT&CK 回填：本卡为只读检测观测，不回填攻击 technique ID；若用于验证 `T1562.001`（Impair Defenses: Disable or Modify Tools）的覆盖边界，按 [检测映射-主机与内存.md](../../检测映射-主机与内存.md) 3.6 节的 v20 口径引用，新编号写卡时核对 MITRE 归档。

## 清理与回滚

1. 脚本 `finally` 停止本会话；若 `logman stop` 失败，用 `logman query -ets` 核对 `<ETW_SESSION>` 是否残留，再确认无其他消费者后手动停止同名会话。
2. 删除 `<ETL_FILE>`、`<ETL_FILE>` 同目录的 `<ETW_SESSION>.xml` 与 `<REPORT_FILE>`，不提交任何 ETL/XML/日志到仓库。
3. 恢复快照或采集基线；本脚本未改动注册表、Provider 策略与进程保护，无需额外策略回滚。

## 来源与许可

- 项目自行补写，MIT 许可；脚本为检测视角只读观测，不含绕过、补丁或 PPL 修改代码。
- 库内依据：[EtwEventWrite补丁.md](EtwEventWrite补丁.md) 第 3 节、[NtTraceEvent与EtwEventWriteFull.md](NtTraceEvent与EtwEventWriteFull.md)、[Windows安全缓解与遥测变化核对.md](../Windows安全缓解与遥测变化核对.md)、[EtwTiViewer 拆解注释](../../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md) 第 1–4 节、[ETW 检测映射](../../../../终端检测机制深挖/ETW架构与绕过/检测映射.md) 2.2、2.5 节、[检测映射-主机与内存.md](../../检测映射-主机与内存.md)、[代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)。
- 外部参考：Microsoft `logman`/`tracerpt`/`StartTraceW`/`EnableTraceEx2`/`OpenTraceW`/`ProcessTrace` 文档与 ETW-TI 权限说明；Task/Keyword 映射为上游代码所述，未在目标版本逐项核对。
- 取得时间：2026-12-24（静态撰写，未编译、未运行、未采集实机事件）；适用条件：仅隔离授权靶场，权限不足时按覆盖缺口记录。
