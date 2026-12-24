# Kill Chain 蓝队断点：7 阶段可观测事件、阻断基线与误报对照

适用系统与版本：Lockheed Martin Cyber Kill Chain 7 阶段模型（2011）、Unified Kill Chain（Paul Pols，2017 提出、后续 UKC 项目维护版本，18 阶段名称写卡时以官方当前版本核对）；检测命令适用 Windows 10/11、Windows Server 2016+（PowerShell 5.1+，只读查询；Sysmon 查询要求已安装并配置 Sysmon）与常见网络/邮件/代理日志字段 ｜ 权限与前提：本地安全日志查询需管理员或「Event Log Readers」组权限；只读 `Get-WinEvent`、`Get-NetFirewallProfile`、`auditpol /get`，不修改防火墙规则、审核策略或阻断任何真实地址；所有阈值与时间窗为合成示例基线 ｜ 完整命令：见 `## 完整命令`（PowerShell 只读拉取各阶段代表事件并按阶段计数的脚本块）｜ 预期输出或字段样例：按 Kill Chain 阶段分组的命中计数与最近 5 条脱敏样例（`TimeCreated`、`Id`、`ProviderName`、摘要字段），或各阶段为 0 的显式计数 ｜ 失败或空结果判据：Security/Sysmon 日志拒绝访问抛权限错误而非「无攻击」；Sysmon 未安装导致 `Microsoft-Windows-Sysmon/Operational` 不存在；Webshell 投递在投递成功但命令未执行时命令行日志为 0；Weaponization 阶段在受害者主机天然无本地日志；空结果须先区分「未发生、策略未开、日志被清、查询过滤」 ｜ 对应事件与日志字段：Security 4624/4625/4648（`TargetUserName`、`IpAddress`、`LogonType`）、4688（`NewProcessName`、`CommandLine`）、4698（`TaskName`）、4728/4732（`MemberName`、`GroupName`）、1102（`SubjectUserName`，安全日志清除）、System 104（日志清除，Provider `Eventlog`）、System 7045（服务安装，Provider `Service Control Manager`，`ServiceName`、`ImagePath`）；Sysmon 1（`CommandLine`）、3（`DestinationIp`、`DestinationPort`）、11（`TargetFilename`）、22（`QueryName`）、10（`TargetImage`、`CallTrace`）；PowerShell 4104（`ScriptBlockText`）；Zeek `dns.log`/`conn.log`、代理 `cs-host`/`cs-uri`、WAF `action`/`ruleId`；日志路径占位 `<LOG_PATH>`、`<EVENT_ID>` ｜ 来源与许可：Lockheed Martin Cyber Kill Chain 官方页面与论文、UKC 公开论文/资料、MITRE ATT&CK v20.2、Microsoft Learn 事件文档；自写正文与脚本 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡把攻击链模型改写成防守观测视角：每个阶段回答「蓝队在哪能看到、能看到什么字段、平时用什么基线阻断、什么正常业务会看起来像」。与模型编号对照（CKC/UKC/ATT&CK/PTES 逐项映射）互为补充——模型对照条目的目标文件 `方法论/模型对照/模型映射.md` 尚未落盘（写卡时核对），落盘后可用相对路径补充链接；本卡不重复 PTES 阶段表，只聚焦可观测性与断点控制。

相关入口：[ATT&CK 四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md)、[Diamond Model 蓝队映射](DiamondModel蓝队映射.md)、[APT 追踪与归因](APT追踪与归因.md)、[遥测覆盖与盲区机制](../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)、[规则工程误报调优](../../检测工程与证据/规则工程/误报调优.md)。

## 适用系统与版本

### 1. Lockheed Martin 7 阶段与 UKC 的关系

- **Cyber Kill Chain（CKC）7 阶段**（按顺序）：`Reconnaissance`（侦察）→ `Weaponization`（武器化）→ `Delivery`（投递）→ `Exploitation`（利用）→ `Installation`（安装/植入）→ `Command and Control`（命令与控制，C2）→ `Actions on Objectives`（达成目标）。原模型强调「在链条早期打断（break）攻击链」，同一攻击者反复尝试时各阶段会多次回环，并非严格单向流水线。
- **Unified Kill Chain（UKC）**：Pols 的 Unified Kill Chain 把网络杀伤链扩展到 **18 个阶段**，宏观上归入三大段：`Getting In`（突破进入）、`Hacking Through`（在网内穿透与横向推进）、`Taking It Out`（达成目标/收割），把 CKC 未细分的社会工程、物理入侵（视版本定义）、权限维持、横向移动、域/身份层推进、数据外传与影响等环节展开。**18 阶段逐名与官方英文标签随 UKC 发布版本存在表述差异，引用逐名时写卡时以 UKC 官方文档核对**；蓝队使用 UKC 时核心变化是：C2 与 Installation 不再是「植入后只查外联」的单点，横向移动阶段（`T1021` 等）会复用第 5–7 阶段的凭据与远程服务日志。
- **ATT&CK 对应口径**：CKC/UKC 是**阶段叙事模型**，ATT&CK 是**战术-技术矩阵**（Enterprise v20.2 为 15 个战术，含 `TA0005` Stealth、`TA0112` Defense Impairment，以及前置阶段的 `TA0043` Reconnaissance 与 `TA0042` Resource Development）。阶段顺序不代表 ATT&CK 战术枚举值是 1–7；映射用 `TAxxxx` 与技术 `Txxxx` 写，不把 ATT&CK 战术 ID 当线性步骤号。

### 2. 七阶段可观测事件、阻断基线与误报对照

| CKC 阶段 | 防守可见性（核心日志源） | 关键事件/字段 | 阻断与控制基线（示例方向） | 常见误报与正常对照 | 典型 ATT&CK 映射（写卡时核对） |
| --- | --- | --- | --- | --- | --- |
| 1 Reconnaissance 侦察 | 边界 WAF/IDS、反向代理访问日志、防火墙丢弃日志、外部攻击面测绘告警 | WAF `ruleId`/`action`、`http_request_method`、`uri`；防火墙 `src_ip`/`dst_port` 对多端口短时间内扫描；Zeek `conn.log` `conn_state`（大量 `REJ`/`S0`） | 暴露面最小化（非必要端口不对公网开放）、WAF 扫描特征/速率限制、边界 GeoIP/ASN 策略（按业务需要） | 授权漏洞扫描器（自有扫描器 IP 白名单+时间窗）、搜索引擎爬虫、云厂商健康检查探针、监控拨测 | Reconnaissance `TA0043`（`T1595` Active Scanning 等） |
| 2 Weaponization 武器化 | **通常不在受害者网络内发生**；可见的是邮件沙箱/文件沙箱预引爆、威胁情报样本分析 | 沙箱报告 `file.sha256`、嵌入脚本/宏特征、PE 编译元数据、邮件附件内容类型 `Content-Type` | 内部不依赖该阶段日志；在外围通过情报阻断已武器化附件哈希与基础设施域名入库（衔接 [IOC 生命周期](../IOC管理与生命周期/指标生命周期与检测映射.md)） | 安全团队自有沙箱与红队样本库、合法软件加壳/混淆保护（UPX 等）触发高熵告警 | Resource Development `TA0042`（部分技术只在准备侧可见） |
| 3 Delivery 投递 | 邮件安全网关（网关日志/URL 重写日志）、Web 代理、EDR 浏览器/Office 下载事件、DNS 日志 | 邮件 `sender`、`recipient`、`attachment_sha256`、URL；Sysmon 11 `TargetFilename`（下载落盘到 `Downloads`/`Temp`）、浏览器子进程；Sysmon 22 `QueryName`；代理 `cs-uri` | 邮件附件沙箱/宏默认禁用、Office 子进程限制（攻击面减少规则 ASR）、Mark-of-the-Web 保留与受控打开、Web 代理类别过滤 | 业务用户正常下载软件安装包/宏模板（财务月结宏表需结合签发者、路径与父进程链判定） | Initial Access `TA0001`（`T1566` Phishing、`T1190` 公网应用利用投递载荷） |
| 4 Exploitation 利用 | EDR 内存/利用防护事件、Sysmon 进程访问与异常进程链、Windows 应用崩溃日志（Application Error 1000 / WER 1001） | Sysmon 1 `ParentImage`（如 `winword.exe`→`cmd.exe`/`powershell.exe`）、`CommandLine`；Sysmon 10 `TargetImage`（对敏感进程如 LSASS 的异常句柄访问）；PowerShell 4104 `ScriptBlockText`；事件 1000 `Faulting module name` | 系统启用 ASLR/DEP/CFG、Microsoft Defender 攻击面减少（ASR）规则、EDR 防漏洞利用模块、Web 服务 RASP/WAF 虚拟补丁 | 合法管理员工具（远程运维脚本、故障排查工具 procdump 转储 LSASS 需审批白名单）、崩溃软件自身 bug（1000 事件本身不是入侵铁证） | Execution `TA0002`（`T1059`）、Exploitation for Client Execution `T1203`、Exploit Public-Facing Application `T1190` |
| 5 Installation 安装与持久化 | Sysmon 文件/注册表/驱动事件、Windows 服务控制管理器日志、任务计划日志、Security 审核策略日志 | System 7045 `ServiceName`/`ImagePath`；Security 4698 `TaskName`/`TaskContent`（需开启 `Other Object Access Events` 下计划任务相关审核项，实操用 `auditpol /get /category:*` 核对并以测试建任务验证）；Sysmon 11 `TargetFilename`（写入启动目录）、Sysmon 13 `TargetObject`（`Run` 键） | 软件白名单/AppLocker/WDAC、限制本地管理员写服务与计划任务权限、变更工单关联窗口 | 软件正常安装/自动更新（有签名安装包、固定目录、工单窗口）、企业软件分发平台（SCCM/Intune）批量推送服务 | Persistence `TA0003`（`T1547` Boot or Logon Autostart Execution、计划任务 `T1053` 父项） |
| 6 Command and Control 命令与控制 | 出口防火墙、Web 代理、DNS 日志/Sysmon 22、NetFlow/Zeek `conn.log`、EDR 网络连接 | Sysmon 3 `DestinationIp`/`DestinationPort`/`Image`（非标准浏览器进程外联）；Sysmon 22 `QueryName` 熵值/DGA 特征；代理 `cs-host`/`cs-uri`/`sc-bytes`/`cs-bytes`；定期心跳时间间隔方差 | 出口默认拒绝未授权端口直连互联网（强制走代理）、内部递归 DNS 强制使用（封终端直连外部 53 端口）、新注册域名/低信誉域策略、TLS SNI 异常审计 | 合法云遥测/更新心跳（如 Windows/EDR 定期上报间隔高度规律——「规律」本身不是恶意证据）、NTP/监控代理周期外联 | Command and Control `TA0011`（`T1071` Application Layer Protocol） |
| 7 Actions on Objectives 达成目标 | 身份与目录服务日志、文件服务器审计、数据外发代理/DLP、终端大量文件写入/重命名行为、备份系统日志 | Security 4624 `LogonType=3` + 源 `IpAddress` 内网扩散、4648 显式凭据、4728/4732 组成员添加；Sysmon 11 批量短时间写文件/改扩展名；Sysmon 1 压缩/打包工具命令行；代理外发字节数 `bytes_out` | 最小权限与分层管理（Tiering）、敏感共享细粒度 ACL 与勒索诱饵文件告警、出站 DLP/大流量阈值审批、不可变/离线备份 | 正常备份窗口、批量报表导出（固定服务账号、固定目标存储桶、固定月度窗口）、管理员授权渗透演练（ROE 时间窗） | Collection `TA0009`、Exfiltration `TA0010`、Impact `TA0040`（如 `T1486` Data Encrypted for Impact）、Lateral Movement `TA0008`（`T1021`） |

注：4698（A scheduled task was created）受「审核其他对象访问事件」（`Audit Other Object Access Events`）及计划任务对象审核配置影响；本卡未在靶场实测，部署前用 `auditpol /get /category:*` 查看本机生效项，并在授权测试机上做一次建任务验证是否产生 4698。

## 权限与前提

- PowerShell 5.1+（Windows 自带）执行只读查询；查询 `Security` 日志需管理员或 `Event Log Readers` 组成员；`Get-NetFirewallProfile` 只读无需提权查看，但跨机或域策略覆盖时需核对域 GPO 实际生效值。
- 脚本用 `-ErrorAction SilentlyContinue` 查询可选日志源（如 Sysmon 通道不存在时）并在结果中输出每个通道的查询状态（`ok` / `missing_or_denied`），避免把权限不足或通道不存在静默报成 0 事件。对关键 `Security` 通道单独捕获错误并标 `error`。
- 时间窗口 `-Hours` 默认 24，可按排查窗口调整（如 ` -Hours 6`）。脚本只读日志，不导出全量敏感命令行内容到控制台——输出摘要默认截断或仅保留进程名与事件计数（避免把真实命令行里的凭据参数写进结果文件 `<SUMMARY_JSON>`）。

## 完整命令

保存为 `<KILLCHAIN_PS1>` 或直接粘贴到 PowerShell（执行 `powershell -NoProfile -ExecutionPolicy Bypass -File <KILLCHAIN_PS1> -Hours 24 -OutFile <SUMMARY_JSON>`；`-ExecutionPolicy Bypass` 仅对本次子进程生效，若企业执行策略受控，可在已授权会话中直接粘贴执行）：

```powershell
param(
    [int]$Hours = 24,
    [string]$OutFile = "<SUMMARY_JSON>"
)
$start = (Get-Date).AddHours(-$Hours)
# 每个查询项映射到 CKC 阶段标签；同一事件可命中多个观察项，计数按项独立统计
$queries = @(
    @{ Stage = 'Reconnaissance_边界上下文'; Log = 'Security'; Ids = @(5152, 5157); Note = '本机防火墙丢弃包（终端侧代理，仅部分替代边界WAF/IDS）' },
    @{ Stage = 'Delivery_下载与脚本落盘'; Log = 'Microsoft-Windows-Sysmon/Operational'; Ids = @(11, 22); Note = '文件创建与DNS查询，需Sysmon配置覆盖' },
    @{ Stage = 'Exploitation_进程与敏感句柄'; Log = 'Microsoft-Windows-Sysmon/Operational'; Ids = @(1, 10); Note = '进程创建与ProcessAccess，需Sysmon配置覆盖' },
    @{ Stage = 'Exploitation_ScriptBlock'; Log = 'Microsoft-Windows-PowerShell/Operational'; Ids = @(4104); Note = 'PowerShell脚本块日志，需组策略开启Script Block Logging' },
    @{ Stage = 'Installation_服务与任务'; Log = 'Security'; Ids = @(4698); Note = '计划任务创建，需对应对象访问审核开启' },
    @{ Stage = 'Installation_系统服务安装'; Log = 'System'; Ids = @(7045); Note = 'Service Control Manager 服务安装' },
    @{ Stage = 'C2_网络连接与DNS'; Log = 'Microsoft-Windows-Sysmon/Operational'; Ids = @(3, 22); Note = '出站连接与DNS解析' },
    @{ Stage = 'Actions_远程登录与凭据使用'; Log = 'Security'; Ids = @(4624, 4625, 4648); Note = '含正常登录噪声，须按LogonType/来源IP二次过滤' },
    @{ Stage = 'Actions_权限组与横向共享'; Log = 'Security'; Ids = @(4728, 4732, 5140); Note = '组成员变更与共享访问（5140需文件共享审核）' },
    @{ Stage = 'CrossChain_审计干扰信号'; Log = 'Security'; Ids = @(1102); Note = '安全审计日志被清除' },
    @{ Stage = 'CrossChain_日志服务清除'; Log = 'System'; Ids = @(104); Note = 'Eventlog 通道日志清除事件（Provider Eventlog）' }
)
$summary = foreach ($q in $queries) {
    $items = @()
    $status = 'ok'
    $errMsg = ''
    try {
        $items = @(Get-WinEvent -FilterHashtable @{ LogName = $q.Log; Id = $q.Ids; StartTime = $start } -ErrorAction Stop)
    } catch {
        $errMsg = $_.Exception.Message
        $status = 'error_or_empty_or_missing: ' + $errMsg
    }
    # 若因未找到匹配事件报错（"No events were found..."），用 -ListLog 二次探测区分「通道无命中」与「通道缺失/拒绝访问」
    if ($status -ne 'ok') {
        try {
            Get-WinEvent -ListLog -LogName $q.Log -ErrorAction Stop | Out-Null
            if ($errMsg -match 'No events|找不到') { $status = 'ok_zero_matching' }
        } catch {
            $status = 'channel_missing_or_access_denied: ' + $_.Exception.Message
        }
    }
    [PSCustomObject]@{
        stage_label  = $q.Stage
        log_name     = $q.Log
        event_ids    = ($q.Ids -join ',')
        status       = $status
        count        = $items.Count
        note         = $q.Note
        recent_times = @($items | Sort-Object TimeCreated -Descending | Select-Object -First 5 -ExpandProperty TimeCreated)
    }
}
$fw = @(Get-NetFirewallProfile | Select-Object Name, Enabled, DefaultInboundAction, DefaultOutboundAction)
$result = [PSCustomObject]@{
    generated_at = (Get-Date).ToString('o')
    window_hours = $Hours
    firewall_profiles = $fw
    stages = $summary
}
$result | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $OutFile -Encoding UTF8
$result.stages | Format-Table stage_label, count, status -AutoSize
```

参数就地说明：
- `Get-WinEvent -FilterHashtable @{ LogName=...; Id=...; StartTime=... }` 在 Windows 事件日志提供程序侧预筛选，比在管道后用 `Where-Object` 过滤全量日志快得多。
- 若某通道存在但 0 匹配事件，`Get-WinEvent -FilterHashtable` 会抛 `No events were found that match the specified selection criteria`，脚本通过 `-ListLog` 二次探测把「通道存在但无命中」标为 `ok_zero_matching`，与通道不存在/权限拒绝分开。
- 5152/5157 是本机 Windows 防火墙丢弃事件（WFP 审核子类别需开启才有），**不能替代边界 WAF/IDS 的侦察告警**；边界侦察核查应去 WAF/IDS 平台查 `src_ip` 多端口扫描记录。
- `-OutFile` 默认占位 `<SUMMARY_JSON>`；若直接粘贴运行，请先把该占位替换为本地路径（如 `$env:TEMP\kc_summary.json`），尖括号路径在 Windows 文件名中非法。

## 预期输出或字段样例

`Format-Table` 控制台输出样例（合成值，仅展示字段形态）：

```text
stage_label                        count status
-----------                        ----- ------
Reconnaissance_边界上下文            0 ok_zero_matching
Delivery_下载与脚本落盘             42 ok
Exploitation_进程与敏感句柄        310 ok
Exploitation_ScriptBlock            8 ok
Installation_服务与任务              0 ok_zero_matching
Installation_系统服务安装            2 ok
C2_网络连接与DNS                  118 ok
Actions_远程登录与凭据使用         540 ok
Actions_权限组与横向共享            12 ok
CrossChain_审计干扰信号              0 ok_zero_matching
CrossChain_日志服务清除              0 ok_zero_matching
```

`<SUMMARY_JSON>` 中单项结构样例：

```json
{
  "stage_label": "Installation_系统服务安装",
  "log_name": "System",
  "event_ids": "7045",
  "status": "ok",
  "count": 2,
  "note": "Service Control Manager 服务安装",
  "recent_times": ["2026-12-23T14:12:08.123+08:00"]
}
```

**判读重点**：不能拿 `Exploitation_进程与敏感句柄` 的 310 条就说发生 310 次攻击——Sysmon 1 在任何一台办公终端一天产生上千条是正常的；这里查的是「日志通道是否活着、窗口内有哪些阶段的原始材料」，真正的断点命中要回到具体字段条件（父进程链、目标进程、哈希信誉、来源 IP 白名单、命令行特征）过滤。

## 失败或空结果判据

- **`status` 为 `channel_missing_or_access_denied`**：Sysmon 未安装/被卸载，或当前 PowerShell 非管理员/非 Event Log Readers；下一步：先跑 `Get-WinEvent -ListLog *sysmon*` 确认通道名，再检查服务 `Get-Service Sysmon*`（只读），不要在生产环境未经授权直接安装 Sysmon。
- **`Exploitation_...` 或 `C2_...` 计数为 0 但主机明显联网**：Sysmon 配置文件（`<SYSMON_CONFIG>`）排除了大量 Image/DestinationPort 或只采集特定事件类型；用 `Get-WinEvent -ListLog Microsoft-Windows-Sysmon/Operational` 查看通道 `RecordCount`/`IsEnabled` 是否启用。
- **PowerShell 4104 恒为 0**：脚本块日志（`Script Block Logging`）未在组策略开启，或查询时间窗内没有 PowerShell 执行（注意中文 Windows 下 PowerShell 事件提供程序名仍为 `Microsoft-Windows-PowerShell`）。检查注册表只读：`Get-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging' -ErrorAction SilentlyContinue`。
- **4698 或 5140 为 0 但确认创建了计划任务/访问了共享**：对象访问审核子类别未开启。用 `auditpol /get /category:*` 核对 `其他对象访问事件`/`Other Object Access Events` 是否包含 Success（成功）审核；只开 Failure 会漏掉成功建立的持久化。
- **出现 1102 或 System 104**：属于独立高危断点破坏信号，不能用其他阶段计数为 0 抵消；立即核对 `SubjectUserName` 与变更工单，并检查远端日志转发（WEF/SIEM）是否已在本地清除前收到副本。
- **各阶段全为 `ok_zero_matching`**：检查 `StartTime` 与系统时区（PowerShell `Get-Date` 用本地时间，日志内部 `SystemTime` 存 UTC 但 `Get-WinEvent` 会自动换算）、日志滚动覆盖（小通道保留天数过短导致历史已被覆盖）以及过滤条件本身；按 [事件缺失判据](../../检测工程与证据/字段与事件/事件缺失判据.md) 四类根因逐一排查。

## 对应事件与日志字段

| 事件 ID / 来源 | 通道 `<LOG_PATH>` | 核心字段 | 断点判据提示 | 误报调优方向 |
| --- | --- | --- | --- | --- |
| Security 4624 / 4625 / 4648 | `Security` | `EventID`、`TimeCreated`、`TargetUserName`、`TargetLogonId`（4624 内为 `TargetUserSid`/`LogonId` 子字段，按 XML `EventData` 名称提取）、`IpAddress`、`LogonType` | 非授权源 IP、异常 `LogonType`（3/10）、短时间跨多账号失败→成功组合；内部账号名不说明操作者身份 | 排除监控服务/备份服务固定机器账号的已知源 IP；不要把 4625 单次失败直接当爆破 |
| Security 4688 | `Security` | `NewProcessName`、`CommandLine`（需开启命令行包含策略）、`ParentProcessName`（新版本 Windows 提供）、`ProcessId`、`CreatorProcessId` | Office/脚本解释器派生 shell、非标准目录可执行文件；父进程字段老版本可能为空时用 Sysmon 1 `ParentImage` 替代 | 排除企业分发代理、备份客户端固定调用链；命令行参数含令牌时输出前脱敏 |
| Sysmon 1 / 3 / 10 / 11 / 22 | `Microsoft-Windows-Sysmon/Operational` | `UtcTime`、`Image`、`ParentImage`、`CommandLine`、`Hashes`、`ProcessGuid`；网络 `DestinationIp`/`DestinationPort`；句柄 `TargetImage`/`GrantedAccess`；文件 `TargetFilename`；DNS `QueryName`/`QueryResults` | 用 `ProcessGuid` 串联同一进程生命周期（PID 会复用）；外联目的 IP 与 DNS `QueryName` 关联时间窗 | Sysmon 10 `GrantedAccess` 全量句柄权限误报极高，只对敏感目标进程（如 LSASS）和特定权限掩码组合告警，并做运维工具白名单 |
| Security 4698 / System 7045 | `Security` / `System` | 4698：`TaskName`、`TaskContent`；7045：`ServiceName`、`ImagePath`、`AccountName`、`StartType` | 未关联变更单的临时路径/随机名服务、无签名二进制路径 | 放行软件分发平台已知 `ImagePath` 与签名者，但保留低频异常路径告警 |
| Security 1102 / System 104 / System 7045 异常 | `Security` / `System` | 1102：`SubjectUserName`；104：`Message`（日志名称） | 任何未在演练/维护白名单内的 1102 建议直接提升为 P1/P2 调查线索 | 只允许极窄的授权安全演练维护窗口豁免，不设置长期全局白名单 |
| 网络与邮件平台（非 Windows Event ID） | WAF/代理/DNS/邮件日志 `<LOG_PATH>`（如 Zeek `conn.log`） | `id.orig_h`/`id.resp_h`/`id.resp_p`/`ts`（Zeek）；`cs-host`/`cs-uri`/`sc-status`（W3C 代理）；`query`/`answers`（`dns.log`）；`ruleId`/`action`（WAF） | 阶段 1/3/6 的主观测面；单终端告警须与主机进程日志按时间戳和 `ProcessGuid`/五元组对齐 | CDN/代理共享 IP 不按单一 IP 长期封禁；阈值型扫描规则先排除自有漏洞扫描器地址段 |

## 来源与许可

- Lockheed Martin Cyber Kill Chain 官方页面与白皮书（*Cyber Kill Chain* 7 阶段）：`https://www.lockheedmartin.com/en-us/capabilities/cyber/cyber-kill-chain.html`（版权归 Lockheed Martin 所有，引用模型名称与阶段名注明来源）；取得时间 2026-12-24。
- Unified Kill Chain：Paul Pols, *The Unified Kill Chain: Improving Cybersecurity by Modeling, Analyzing and Simulating Cyber Attacks*（2017 硕士论文及后续 UKC 公开资料，`https://www.unifiedkillchain.com/`）；18 阶段逐名以官方当前发布核对；取得时间 2026-12-24。
- MITRE ATT&CK 战术与技术编号（v20.2，提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`，MITRE ATT&CK 许可）：本地核对入口 [四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md)；取得时间 2026-12-24。
- Microsoft Learn 安全事件与命令文档：`https://learn.microsoft.com/windows/security/threat-protection/auditing/`（事件 4624/4648/4688/4698/4728/4732/1102）、`Get-WinEvent` / `Get-NetFirewallProfile` / `auditpol` PowerShell 文档；Sysmon 文档 `https://learn.microsoft.com/sysinternals/downloads/sysmon`；取得时间 2026-12-24。
- 本卡正文与 PowerShell 检查脚本为项目自写，采用 MIT；适用条件：在自有或获授权的主机上做只读日志健康与断点观测核对，不在生产环境执行阻断变更或未经许可的复现动作。证据状态：**文档核对**（对照官方字段文档编写，未在靶场或生产主机上执行验证）。
