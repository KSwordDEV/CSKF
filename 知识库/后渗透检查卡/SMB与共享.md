# SMB 与文件共享异常

检查管理共享（`ADMIN$`、盘符 `$`）与 `IPC$` 的访问模式、命名管道打开、共享内批量文件读写和可疑可执行文件写入，并结合当前 SMB 会话与已打开文件状态交叉核对。命令全部只读，不建立 SMB 会话、不读写共享文件。

适用系统与版本：Windows 10/11、Windows Server 2016+（SMBv3 服务端 cmdlet `Get-Smb*`）；PowerShell 5.1+ ｜ 权限与前提：本机管理员（`Get-SmbSession`/`Get-SmbOpenFile` 通常需管理员）或 Security 日志读取权限；5140 需「审核文件共享」，5145 需「审核详细文件共享」及共享目录/管道 SACL（命名管道访问由 Windows 共享层审计控制） ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：5140/5145/5142/5143/5144/4624、Sysmon 17/18 ｜ 来源与许可：Microsoft Learn SMB 与审计文档＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- 5140 只记录「访问了哪个网络共享对象」，XML 字段有 `ShareName`（如 `\\*\IPC$`、`\\*\ADMIN$`、`\\*\C$`）、`IpAddress`、`IpPort`、`SubjectUserName`、`SubjectLogonId`，没有 `ShareLocalPath` 与 `RelativeTargetName`。
- 5145 记录「网络共享对象细粒度访问检查」，包含 `ShareLocalPath`（本机路径）与 `RelativeTargetName`（相对共享根的路径或命名管道名，如 `svcctl`、`winreg`、`atsvc`、自定义命名管道）。对 `IPC$` 上的命名管道打开，5145 的 `ShareName` 为 `\\*\IPC$`，`RelativeTargetName` 就是管道名。5145 事件量大，默认审计策略通常未开启。
- `AccessList` 在 XML 中是以空格/换行分隔的权限资源码（如 `%%4416` 写入数据/添加文件、`%%4417` 追加数据/创建目录、`%%4413` 删除?——标准资源码以本机显示文本为准，不要死记数字；消息文本渲染后为 `WriteData`/`AppendData`/`ReadData`/`Delete`/`Execute/Traverse` 等字样），同时 `AccessMask` 给出十六进制访问掩码，程序判读建议同时参考消息文本中的访问权限单词与 `AccessMask`。
- 命名管道本机/远程观测补充：Sysmon 17（Pipe Created，服务端创建管道）与 Sysmon 18（Pipe Connected，客户端连入管道）记录 `PipeName`（如 `\svcctl`、`\srvsvc`、自定义随机管道名）与 `Image`、`ProcessId`、`ProcessGuid`，可补足无 5145 时的管道侧证据（需 Sysmon 配置启用 17/18）。

## 权限与前提

- 本机只读执行：查询 `Get-SmbSession`、`Get-SmbOpenFile`、`Get-SmbShare` 建议管理员 PowerShell；Security 日志检索需要管理员或「事件日志读取者」。
- 远端查询：优先在远端主机本机执行或经已授权 WinRM 会话执行；直接 `-CimSession` 查询远端 CIM 需管理员与 WMI/WinRM 连通（本卡给出本机脚本，由用户在目标机只读运行）。
- 占位符：`<TARGET_IP>`（客户端源 IP 或本机目标占位）、`<SHARE>`（共享名，如 `ADMIN$`）、`<PIPE_NAME>`（管道名）、`<USER>`（账户）、`<LOG_PATH>`（导出的 Security.evtx 路径）、`<EVENT_ID>`（检索事件号）。

## 完整命令

```powershell
$Start = (Get-Date).AddHours(-6)
$EvtxPath = $null   # 离线 Security.evtx 路径 '<LOG_PATH>'；联机本机查询保持 $null

# 1) 当前 SMB 会话、连接与已打开文件实时状态（服务端视角；本机查询，无写操作）
Get-SmbSession -ErrorAction SilentlyContinue |
    Select-Object SessionId, ClientComputerName, ClientUserName, NumOpens, Dialect, Encrypted, SigningRequired |
    Format-Table -AutoSize

Get-SmbOpenFile -ErrorAction SilentlyContinue |
    Group-Object SessionId, ClientComputerName, Path | Sort-Object Count -Descending |
    Select-Object -First 20 Count, Name | Format-Table -AutoSize

Get-SmbOpenFile -ErrorAction SilentlyContinue |
    Where-Object { $_.Path -match '\.(exe|dll|ps1|bat|lnk|zip|rar|7z|dmp)$' -or $_.ShareRelativePath -match '^IPC\\' } |
    Select-Object SessionId, ClientComputerName, ClientUserName, Path, ShareRelativePath, CreateTime | Format-Table -AutoSize

# 2) 共享配置与 SMB 安全配置（签名、加密、SMB1、严格名称检查等基线）
Get-SmbShare -ErrorAction SilentlyContinue | Select-Object Name, Path, Description, ShareState, Special | Format-Table -AutoSize
Get-SmbShareAccess -Name 'ADMIN$' -ErrorAction SilentlyContinue | Format-Table -AutoSize
Get-SmbServerConfiguration -ErrorAction SilentlyContinue |
    Select-Object EnableSMB1Protocol, EnableSMB2Protocol, RequireSecuritySignature, EnableSecuritySignature,
        EncryptData, RejectUnencryptedAccess, RestrictNamedpipeAccessViaQuic, DurableHandlesEnabled |
        Format-List

# 3) 历史审计：5140/5145 提取字段并统计
$ht = @{ Id = 5140,5145; StartTime = $Start }
if ($EvtxPath) { $ev = Get-WinEvent -Path $EvtxPath -FilterHashtable $ht -ErrorAction SilentlyContinue }
else { $ht.LogName = 'Security'; $ev = Get-WinEvent -FilterHashtable $ht -ErrorAction SilentlyContinue }

$rows = foreach ($e in $ev) {
    [xml]$x = $e.ToXml(); $d = @{}
    foreach ($n in $x.Event.EventData.Data) { if ($n.Name) { $d[$n.Name] = $n.InnerText } }
    [pscustomobject]@{
        TimeUtc = $e.TimeCreated.ToUniversalTime(); Id = $e.Id
        User = $d['SubjectUserName']; UserSid = $d['SubjectUserSid']; LogonId = $d['SubjectLogonId']
        Ip = $d['IpAddress']; Share = $d['ShareName']; LocalPath = $d['ShareLocalPath']
        Rel = $d['RelativeTargetName']; AccessMask = $d['AccessMask']
        AccessRaw = $d['AccessList']
        AccessText = ($e.Message -split "`n" | Where-Object { $_ -match 'Accesses|访问权限' } | Select-Object -First 1)
    }
}

# 3a) 管理共享与 IPC$ 访问聚合（按客户端 IP + 会话 LogonId 分组）
$rows | Where-Object { $_.Share -match '\\ADMIN\$|\\IPC\$|\\[A-Z]\$' } |
    Group-Object Ip, Share, LogonId | Sort-Object Count -Descending |
    Select-Object -First 30 Count, Name | Format-Table -AutoSize

# 3b) 命名管道访问（IPC$ 共享下的 RelativeTargetName，排除部分极高频默认 RPC 接口需结合现场基线）
$pipeNames = 'svcctl','atsvc','winreg','eventlog','spoolss','netlogon','samr','lsarpc','srvsvc','wkssvc','browser'
$rows | Where-Object { $_.Id -eq 5145 -and $_.Share -match '\\IPC\$' -and $_.Rel } |
    Group-Object Rel | Sort-Object Count -Descending | Select-Object -First 25 Count, Name |
    Format-Table -AutoSize

$rows | Where-Object { $_.Id -eq 5145 -and $_.Share -match '\\IPC\$' -and $_.Rel -and ($pipeNames -notcontains $_.Rel) } |
    Select-Object TimeUtc, Ip, User, Rel, AccessMask, AccessText | Sort-Object TimeUtc |
    Format-Table -AutoSize

# 3c) 批量文件读写线索：5 分钟桶内同一来源 IP 访问的不同 RelativeTargetName 数量异常高，或命中压缩/转储/可执行后缀
$rows | Where-Object { $_.Id -eq 5145 -and $_.Rel -and $_.Share -notmatch '\\IPC\$' } | ForEach-Object {
    $bucket = [DateTimeOffset]::FromUnixTimeSeconds(([int64][double]([DateTimeOffset]$_.TimeUtc).ToUnixTimeSeconds()) / 300 * 300).UtcDateTime
    [pscustomobject]@{ Bucket = $bucket; Key = "$($_.Ip)|$($_.User)"; Rel = $_.Rel; Ip = $_.Ip; User = $_.User; Share = $_.Share }
} | Group-Object Bucket, Key | Where-Object { ($_.Group.Rel | Sort-Object -Unique).Count -ge 200 } |
    ForEach-Object {
        [pscustomobject]@{
            BucketUtc = $_.Group[0].Bucket; SourceAndUser = $_.Group[0].Key
            DistinctFiles = @($_.Group.Rel | Sort-Object -Unique).Count
            Shares = (($_.Group.Share | Sort-Object -Unique) -join ';')
            SampleExt = (($_.Group.Rel | ForEach-Object { [IO.Path]::GetExtension($_) } | Group-Object | Sort-Object Count -Descending | Select-Object -First 3).Name -join ',')
        }
    } | Sort-Object DistinctFiles -Descending | Format-Table -AutoSize

$rows | Where-Object { $_.Id -eq 5145 -and $_.Rel -match '\.(exe|dll|bat|cmd|ps1|vbs|js|lnk|hta|jar|zip|rar|7z|dmp|bak)$' } |
    Select-Object TimeUtc, Ip, User, Share, Rel, LocalPath, AccessMask | Sort-Object TimeUtc | Format-Table -Wrap

# 4) Sysmon 17/18 命名管道事件（若已部署并启用 17/18）
Get-WinEvent -FilterHashtable @{ LogName='Microsoft-Windows-Sysmon/Operational'; Id=17,18; StartTime=$Start } -ErrorAction SilentlyContinue |
    ForEach-Object {
        [xml]$x = $_.ToXml(); $d = @{}
        foreach ($n in $x.Event.EventData.Data) { if ($n.Name) { $d[$n.Name] = $n.InnerText } }
        [pscustomobject]@{ TimeUtc = $_.TimeCreated.ToUniversalTime(); Id = $_.Id; PipeName = $d['PipeName']; Image = $d['Image']; User = $d['User'] }
    } | Where-Object { $_.PipeName -notmatch '^\\(srvsvc|wkssvc|samr|lsarpc|winreg|atsvc)$' } |
    Sort-Object TimeUtc -Descending | Select-Object -First 50 | Format-Table -AutoSize
```

参数就地说明：`Get-SmbOpenFile` 的 `Path` 是本机解析后的完整路径，`ShareRelativePath` 是相对共享路径（命名管道项可能显示在 `IPC$` 下或不出现在文件句柄列表中，管道连接以 `Get-SmbSession` 的 `NumOpens` 和 5145 交叉看）；`$bucket` 一行把 `TimeUtc` 向下对齐到 300 秒（5 分钟）桶边界，`[DateTimeOffset]$_.TimeUtc` 已按 UTC 处理无需重复偏移；`AccessText` 从本地化消息文本里筛包含 `Accesses`（英文）或 `访问权限`（中文）的行作为辅助参考，核心过滤仍用 XML 字段；`Get-SmbServerConfiguration` 只读返回 SMB 服务全局开关，不改策略。

## 预期输出或字段样例

合成样例：

```text
# Get-SmbSession（合成）
SessionId  ClientComputerName ClientUserName NumOpens Dialect Encrypted SigningRequired
---------  ------------------ -------------- -------- ------- --------- ---------------
     <S1>  <SRC_HOST>         <USER>                12 3.1.1   False     True

# 异常命名管道（合成）
TimeUtc                Ip            User     Rel               AccessMask
-------                --            ----     ---               ----------
2026-12-24T12:10:01Z   192.0.2.77    <USER>   <SYNTH_PIPE_01>   0x12019f
2026-12-24T12:10:02Z   192.0.2.77    <USER>   svcctl            0x12019f

# 5 分钟批量读取桶聚合（合成）
BucketUtc              SourceAndUser   DistinctFiles Shares   SampleExt
---------              -------------   ------------- ------   ---------
2026-12-24T12:15:00Z   192.0.2.77|<USER>        1840    <SHARE>  .docx,.xlsx,.pdf
```

判读要点：
- 客户端到服务器访问 `\\*\IPC$` 并打开 `svcctl` 管道常对应远程服务控制（SCM RPC，如远程启停服务或 PsExec 类工具）；`atsvc` 对应旧式 AT 计划任务接口；`winreg` 对应远程注册表访问；单个工作站到另一工作站 `IPC$` 上大量打开陌生随机名管道（配合 Sysmon 17/18 的 `PipeName`）可能是 SMB 信标/管道式 C2 或内网横向工具。
- `ADMIN$` 或盘符共享（`C$`）下短时写入 `.exe`/`.bat`/`.ps1` 且随后出现 4624 服务/网络登录与进程执行，是典型远程投送与执行链；反过来若同一来源在短时间内「读取」海量办公文件后缀并随后出现向共享写出 `.zip`/`.7z`（5145 的 `AccessList` 写权限行），符合数据归集（staging）到共享的行为。
- `Dialect` 为 `2.0.2` 或 `2.1` 且老旧客户端无签名、或 `EnableSMB1Protocol` 为 `True`（且环境无业务依赖）属配置风险基线偏差，配合 `RequireSecuritySignature=False` 关注 SMB 中继/降级风险。

## 失败或空结果判据

- `Get-SmbOpenFile` 无输出 → 当前无客户端通过 SMB 打开的文件句柄，或执行者非管理员导致部分字段不可见（普通用户执行 `Get-SmbSession` 常报 CIM 权限错误）；它只显示「当前这一刻打开的文件」，不反映已经关闭的文件读写历史——历史必须看 5140/5145。
- `Get-SmbShare` 存在但 `Get-SmbSession` 全空 → 当前没有建立 SMB 会话（客户端空闲会话超时后已断开），属正常状态。
- 5140 有而 5145 无 → 「审核详细文件共享」未启用，或共享对象未配置读取/写入审计的 SACL（启用子类别只保证策略允许，对象 SACL 决定是否对具体文件/目录生成 5145）。对文件共享批量读取审计，需在目标共享根配置对应主体的审计 ACE；本卡不改 SACL。
- 5140/5145 都无但 `Get-SmbSession` 能看到连接 → 「审核文件共享」子类别未启用（`auditpol /get /subcategory:*` 查 `File Share` 与 `Detailed File Share`），或日志已被覆盖。
- `EnableSMB1Protocol` 属性为空 → 不同 Windows Server 版本 cmdlet 属性命名略有差异，改用 `(Get-WindowsOptionalFeature -Online -FeatureName SMB1Protocol).State` 或注册表 `HKLM:\SYSTEM\CurrentControlSet\Services\LanmanServer\Parameters` 下 SMB1 相关键核对（只读）。
- `Get-WinEvent` 报 Security 日志过大、检索超时 → 5145 一旦开启数据量极大，务必缩短 `StartTime` 时间窗或用 XPath 限定 `ShareName`/`IpAddress` 在服务端筛选（`FilterXPath`）后再拉回本地处理。

## 对应事件与日志字段

- `Security`（离线 `<LOG_PATH>` 或实时通道；`<EVENT_ID>` 为下列 ID）：
  - `5140`（访问网络共享对象）：`SubjectUserSid`、`SubjectUserName`、`SubjectDomainName`、`SubjectLogonId`、`IpAddress`、`IpPort`、`ShareName`（`\\*\ADMIN$`、`\\*\IPC$`、`\\*\C$` 或共享名 `\\*\<SHARE>` 格式——实际 XML 中 `ShareName` 为 `\\*\ADMIN$` 或 `\\*\IPC$` 等字面样式）。
  - `5145`（详细共享对象访问检查）：`SubjectUserSid`、`SubjectUserName`、`SubjectLogonId`、`ObjectType`（`File` 或 `Pipe` 等，具体友好值依显示）、`IpAddress`、`IpPort`、`ShareName`、`ShareLocalPath`、`RelativeTargetName`、`AccessMask`、`AccessList`（XML 为 `%%44xx` 权限码序列）、`AccessReason`。
  - 共享变更事件（高价值、低噪声）：`5142`（新增共享：`ShareName`、`ShareLocalPath`、`SubjectUserName`）、`5143`（共享被修改：另含 `OldSD`、`NewSD`、`OldShareFlags`、`NewShareFlags`）、`5144`（删除共享：`ShareName`、`SubjectUserName`）。新建指向敏感目录的隐藏共享（名称以 `$` 结尾）配合 5142 很容易发现。
  - 会话来源关联：`4624` 的 `TargetLogonId` 与 5140/5145 的 `SubjectLogonId` 在同机同格式（十六进制字符串）对应，可用它把「共享访问」接回「登录会话（源 IP、登录类型）」。
- Sysmon `Microsoft-Windows-Sysmon/Operational`：`17`（Pipe Created：`PipeName`、`Image`、`ProcessId`、`ProcessGuid`）、`18`（Pipe Connected：`PipeName`、`Image`、`ProcessId`、`ProcessGuid`、`User`）；网络连接 `3` 的 `DestinationPort`（445/139）与 `DestinationIp` 用于把本机 SMB 服务端事件与具体客户端进程对应（服务端接收连接时 Sysmon 3 记录的是客户端侧出站或本机回环，服务端侧入站可用 WFP `5156` `Direction`/`DestPort` 445 补充，字段 `ProcessID`、`Application`、`SourceAddress`、`DestAddress`、`DestPort`）。

## 来源与许可

- 来源：Microsoft Learn，`Get-SmbSession` <https://learn.microsoft.com/en-us/powershell/module/smbshare/get-smbsession?view=windowsserver2025-ps>、`Get-SmbOpenFile` <https://learn.microsoft.com/en-us/powershell/module/smbshare/get-smbopenfile?view=windowsserver2025-ps>、`Get-SmbServerConfiguration` <https://learn.microsoft.com/en-us/powershell/module/smbshare/get-smbserverconfiguration?view=windowsserver2025-ps>、Audit Detailed File Share <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/audit-detailed-file-share>、Sysmon 官方文档 <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon>；本机安全审计事件模板核对。版本：现行文档；取得时间：2026-12-24；许可：Microsoft 文档按其站点条款，仅作事实核对；适用条件：授权 SMB 服务端只读排查。
- 库内对照：[Windows 审计证据官方事件与策略 README](../检测响应/Windows审计证据/官方事件与策略/README.md)。
- 相关检查卡：[横向移动](横向移动.md)、[内网侦察](内网侦察.md)、[C2通道检测对照](C2通道.md)、[单点事件时间线关联](时间线关联.md)。

## 证据状态

证据状态：文档核对。5140/5145 XML 字段（含 5140 无 `ShareLocalPath`）已按本机安全审计提供程序清单核对，SMB cmdlet 参数按 Microsoft Learn 文档核对；未在靶场产生 SMB 共享流量或采集实测事件。
