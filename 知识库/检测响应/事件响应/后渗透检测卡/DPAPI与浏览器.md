# DPAPI 与浏览器数据访问检测验证

适用系统与版本：Windows 10 1809+ / Windows 11 / Windows Server 2016+；Chrome/Edge（Chromium）与 Firefox 桌面版；PowerShell 5.1/7；Sysmon 11+ 与 Windows 对象访问审核 ｜ 权限与前提：读取 `%APPDATA%\Microsoft\Protect` 与 `%LOCALAPPDATA%\Microsoft\Credentials`、浏览器 Profile 文件通常需当前用户权限，读取其他用户路径需管理员/SYSTEM；4656/4663 需对目录设置 SACL 并启用 `Audit File System`/`Audit Kernel Object`/`Audit Handle Manipulation`；查询 Security/Sysmon 需管理员 ｜ 完整命令：见下节，覆盖 DPAPI 保护目录与凭据清单（仅元数据）、浏览器 Profile 数据路径、文件审计与 Sysmon 文件事件、复制/打包进程命令行查询 ｜ 预期输出或字段样例：`Login Data`、`Cookies`、`Web Data`、`Local State`、`logins.json`、`key4.db`、`%APPDATA%\Microsoft\Protect\<SID>`、`Microsoft\Credentials`；4663 `ObjectName`/`ProcessName`/`AccessMask`；Sysmon 11 `TargetFilename` 与 1 `CommandLine` ｜ 失败或空结果判据：无 SACL/审核则 4663 为空；4656/4663 默认不记录目录枚举；浏览器路径随版本/Profile/多用户变化；DPAPI 操作事件默认未启用且通道/事件 ID 需核对；文件被占用或权限拒绝时读取失败，不等于未访问 ｜ 对应事件与日志字段：Security 4656、4663、4660、4670、4688；Sysmon 1、11、23、26、10；UserAssist/Registry 辅助；`Microsoft-Windows-Crypto-DPAPI/Operational`（默认是否启用写卡时核对）；日志路径 `<LOG_PATH>` ｜ 来源与许可：Microsoft Learn DPAPI 与事件文档、Chromium 用户数据目录文档、Mozilla Profile 文档、Sysmon 文档、MITRE ATT&CK T1555.003/T1555.004/T1552.001；库内自写 MIT；取得 2026-12-24；仅用于授权主机 ｜ 证据状态：文档核对

## 适用系统与版本

- DPAPI 用户主密钥位于 `%APPDATA%\Microsoft\Protect\<SID>`，系统/服务主密钥位于 `%SystemRoot%\System32\config\systemprofile\AppData\Roaming\Microsoft\Protect` 及 `SysWOW64` 对应路径；凭据 blob 位于 `%APPDATA%\Microsoft\Credentials` 与 `%LOCALAPPDATA%\Microsoft\Credentials`。文件名、SID 目录和内容随用户与版本变化。
- Chromium（Chrome/Edge）：User Data 根下 `Local State`，Profile 目录（`Default`、`Profile 1` 等）下 `Login Data`、`Web Data`、`History`、`Cookies`（新版位于 `Network\Cookies`）；Firefox：`profiles.ini` 与 Profile 下 `logins.json`、`key4.db`、`cookies.sqlite`。路径以实际安装为准。
- 读取浏览器/DPAPI 文件本身不产生 4663，除非目录或文件配置了 SACL 并启用文件系统审核；Sysmon 11 只记录创建/写入，不记录纯读取。Sysmon 23/26 记录删除，可辅助发现清理。
- DPAPI 解密失败/成功、`CryptUnprotectData` 调用等通常无默认事件日志；`Microsoft-Windows-Crypto-DPAPI/Operational` 在部分版本存在但需确认启用与事件语义（写卡时核对）。检测以文件访问、复制/打包、进程链与 EDR 行为为主。

## 权限与前提

- 本卡只读：只列目录元数据与哈希，不读取/复制 `Login Data`、`key4.db` 或 DPAPI blob 内容，不调用解密；导出与取证须在授权范围并保存原始证据。
- 4656/4663 需要预先对目标目录（如 Profile 目录、`Protect`、`Credentials`）设置 SACL 并启用审核；仅开启 `Audit File System` 不会自动记录所有文件访问。
- 查询 Security 日志与 Sysmon 需管理员；普通用户只能查本机当前用户元数据。
- 浏览器进程（`chrome.exe`、`msedge.exe`、`firefox.exe`）自身访问这些文件是正常行为，检测重点是“非浏览器进程/脚本/压缩工具访问或复制这些文件”。
- 占位符 `<USER>`、`<PROFILE>`、`<SID>`、`<START_TIME>`、`<END_TIME>`、`<OUT_DIR>`、`<LOG_PATH>` 按现场替换；不写真实账号、浏览器历史或密钥。

## 完整命令

```powershell
# 1) 审核策略检查（只读）
auditpol /get /subcategory:"Audit File System","Audit Kernel Object","Audit Handle Manipulation","Audit Detailed File Share"

# 2) DPAPI 与凭据目录清单（仅元数据，不输出文件内容）
$dpapiDirs = @(
  "$env:APPDATA\Microsoft\Protect",
  "$env:LOCALAPPDATA\Microsoft\Credentials",
  "$env:APPDATA\Microsoft\Credentials",
  "$env:WINDIR\System32\config\systemprofile\AppData\Roaming\Microsoft\Protect",
  "$env:WINDIR\SysWOW64\config\systemprofile\AppData\Roaming\Microsoft\Protect"
)
foreach ($d in $dpapiDirs) {
  if (Test-Path -LiteralPath $d) {
    Get-ChildItem -LiteralPath $d -Force -Recurse -ErrorAction SilentlyContinue |
      Select-Object FullName, Length, LastWriteTime, @{n='SHA256';e={(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256 -ErrorAction SilentlyContinue).Hash}}
  }
}

# 3) 浏览器 Profile 数据文件清单（只列元数据与哈希，不读取内容）
$browserDirs = @(
  "$env:LOCALAPPDATA\Google\Chrome\User Data",
  "$env:LOCALAPPDATA\Microsoft\Edge\User Data",
  "$env:APPDATA\Mozilla\Firefox\Profiles"
)
foreach ($b in $browserDirs) {
  if (Test-Path -LiteralPath $b) {
    Get-ChildItem -LiteralPath $b -Recurse -File -Force -ErrorAction SilentlyContinue |
      Where-Object { $_.Name -in @('Login Data','Cookies','Web Data','History','Local State','logins.json','key4.db','cookies.sqlite','profiles.ini') } |
      Select-Object FullName, Length, LastWriteTime, @{n='SHA256';e={(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256 -ErrorAction SilentlyContinue).Hash}}
  }
}

# 4) 目录 SACL 检查（需管理员；无 SACL 则 4663 不会覆盖这些路径）
foreach ($p in @("$env:APPDATA\Microsoft\Protect", "$env:LOCALAPPDATA\Google\Chrome\User Data\Default")) {
  if (Test-Path -LiteralPath $p) {
    Write-Output "== $p =="
    try { (Get-Acl -LiteralPath $p -Audit).Audit | Format-Table IdentityReference, FileSystemRights, AccessControlType, IsInherited } catch { "Failed: $($_.Exception.Message)" }
  }
}

# 5) 文件访问审计事件 4656/4663/4660/4670 查询（需预先配置 SACL 与审核）
$start = '<START_TIME>'; $end = '<END_TIME>'
$rx = 'Login Data|Web Data|Cookies|Local State|logins\.json|key4\.db|cookies\.sqlite|\\Microsoft\\Protect\\|\\Microsoft\\Credentials\\'
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4656,4663,4660,4670; StartTime=$start; EndTime=$end} -ErrorAction Stop |
  Where-Object { $_.Message -match $rx } |
  ForEach-Object {
    $x = [xml]$_.ToXml(); $d = @{}
    foreach ($n in $x.Event.EventData.Data) { $d[$n.Name] = $n.'#text' }
    [pscustomobject]@{
      Time = $_.TimeCreated; Id = $_.Id
      Subject = "$($d['SubjectDomainName'])\$($d['SubjectUserName'])"
      ObjectName = $d['ObjectName']; ProcessName = $d['ProcessName']; ProcessId = $d['ProcessId']
      AccessMask = $d['AccessMask']; AccessList = $d['AccessList']
    }
  } | Format-List

# 6) Sysmon 文件创建/删除与进程创建：复制、压缩、改名与脚本访问线索
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=11,23,26; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match $rx + '|(\.zip|\.7z|\.rar|\.dmp)$' } |
  Select-Object TimeCreated, Id, Message
$procRx = 'copy(\.exe)?\s|robocopy|xcopy|7z(\.exe)?|tar(\.exe)?|Compress-Archive|Copy-Item|esentutl|vssadmin|shadowcopy|Login Data|key4\.db|logins\.json|\\Microsoft\\Protect'
Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Sysmon/Operational'; Id=1; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match $procRx } |
  Select-Object TimeCreated, Message
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4688; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match $procRx } |
  Select-Object TimeCreated, Message

# 7) 共享外传线索：SMB 访问浏览器文件/凭据目录（需 Detailed File Share 审核）
Get-WinEvent -FilterHashtable @{LogName='Security'; Id=5145; StartTime=$start; EndTime=$end} -ErrorAction SilentlyContinue |
  Where-Object { $_.Message -match $rx } | Select-Object TimeCreated, Message
```

## 预期输出或字段样例

合成样例（元数据清单）：

```text
FullName : C:\Users\<USER>\AppData\Local\Google\Chrome\User Data\Default\Login Data
Length   : <BYTES>
LastWriteTime : 2026-12-24 06:00:00
SHA256   : <HASH>
```

合成样例（4663）：

```text
Time        : 2026-12-24T06:01:00Z
Id          : 4663
Subject     : <HOSTNAME>\<USER>
ObjectName  : C:\Users\<USER>\AppData\Local\Microsoft\Edge\User Data\Default\Network\Cookies
ProcessName : C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe
ProcessId   : <TARGET_PID>
AccessMask  : 0x1
AccessList  : %%4416
```

- 判据关注：访问/复制 `Login Data`、`Cookies`、`Local State`、`logins.json`、`key4.db` 的进程不是浏览器本身或批准的备份/同步/取证工具；对 `Microsoft\Protect`、`Microsoft\Credentials` 的读取伴随脚本/压缩/临时目录输出；Sysmon 1/4688 显示 `copy`/`robocopy`/`7z`/`Compress-Archive`/`Copy-Item` 指向这些路径；短时间多个用户 Profile 被访问。
- 注意浏览器更新、Profile 同步和密码导入也会访问这些文件，需结合进程签名与父进程判断。

## 失败或空结果判据

- 4656/4663 为空：最常见原因是未对目录设置 SACL 或未启用 `Audit File System`/`Handle Manipulation`；先查看 `auditpol` 与 `Get-Acl -Audit` 输出，确认是采集缺失而非无访问。
- 浏览器目录不存在：Chromium 路径可能因安装源（Chrome/Edge/Brave/Chromium）、Desktop/Store 版本、Profile 名（`Profile 1` 等）、企业重定向而变化；检查实际 User Data 根与 `profiles.ini`。
- 读取其他用户目录或 `Protect` 被拒：权限限制；非管理员仅能查看自身目录，记录失败上下文。
- DPAPI 事件通道不存在/为空：`Microsoft-Windows-Crypto-DPAPI/Operational` 默认可能未启用且事件语义需按版本核对；空结果不代表未调用 DPAPI，改用文件/进程/EDR 观测。
- Sysmon 1/11 为空：确认 Sysmon 配置含进程创建与 FileCreate/FileDelete 且未排除用户目录；无 Sysmon 时依赖 4688/文件审计/EDR。
- 文件被浏览器占用导致哈希/复制失败：记录错误与时间，避免损坏原始数据；取证时按授权流程处理。

## 对应事件与日志字段

- Security：4656（句柄请求）、4663（对象访问，含 `ObjectName`、`ProcessName`、`AccessMask`、`AccessList`）、4660（对象删除）、4670（权限变更）、4688（进程创建，命令行需策略）、5145（共享文件访问，需 Detailed File Share 审核）。
- Sysmon：1（`Image`/`CommandLine`/`ParentImage`/`ParentCommandLine`/`User`）、11（`TargetFilename`/`Image`/`User`/`Hashes`）、23/26（删除）、10（跨进程访问，若涉及 LSASS 参考 [LSASS转储.md](LSASS转储.md)）。
- 辅助：UserAssist/RecentDocs 等注册表痕迹（需额外采集与离线解析，不属文件访问审计）；EDR 的 API 调用与文件操作遥测。
- 日志路径占位符：`<LOG_PATH>` 指向 `Security.evtx`、`Microsoft-Windows-Sysmon%4Operational.evtx`；DPAPI 通道名与事件字段写卡时核对。

## 检测规则方向与误报对照

- 规则方向：
  - 文件访问：4663 中 `ProcessName` 非 `chrome.exe`/`msedge.exe`/`firefox.exe`/批准备份工具，访问浏览器凭据/Cookie/密钥库或 `Microsoft\Protect`/`Credentials`。
  - 批量/打包：进程访问多个 Profile 的 `Login Data`/`logins.json` 后短时间内出现 Sysmon 11 创建 `.zip`/`.7z`/`.rar`/`.tmp` 或临时目录副本；命令行包含用户目录到临时目录的复制。
  - 远程访问：5145/4624 显示其他主机通过 SMB 读取用户 Profile 或凭据目录（需共享审核），关联登录类型 3 与来源 IP。
  - DPAPI 组合：进程访问 `Protect`/`Credentials` 并出现解密工具/脚本行为（依赖 EDR/API 遥测；事件日志覆盖有限）。
- 误报来源：浏览器自身更新与同步、密码管理器扩展、用户主动导出/备份、Endpoint 备份与迁移工具、取证/合规采集、EDR 扫描、OneDrive/漫游 Profile（若启用）。
- 调优：只对高价值目录配置 SACL，避免全盘文件审计；建立浏览器与备份工具路径/签名白名单；按用户 Profile 与主机角色分层；把访问与复制/压缩/外传串成时间线，按“非浏览器进程 + 非维护窗口 + 批量 Profile”提高优先级；对 DPAPI 缺乏原生审计的部分用 EDR 补足并记录缺口。

## 来源与许可

- Microsoft Learn：DPAPI 文档（<https://learn.microsoft.com/en-us/windows/win32/seccrypto/cryptprotectdata>、<https://learn.microsoft.com/en-us/windows/win32/seccrypto/cryptunprotectdata>）、事件 4656/4663/4660/4670/4688、`auditpol` 与文件审核说明。
- Chromium 用户数据目录文档（<https://chromium.googlesource.com/chromium/src/+/main/docs/user_data_dir.md>）；Mozilla Profile 文档（<https://support.mozilla.org/en-US/kb/profiles-where-firefox-stores-user-data>）。
- Sysmon 文档（<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon>）；MITRE ATT&CK：T1555.003 Credentials from Web Browsers、T1555.004 Windows Credential Manager、T1552.001 Credentials In Files（<https://attack.mitre.org/>）。
- 版本与取得时间：按 2024–2026 年公开文档整理，取得 2026-12-24；浏览器路径、DPAPI 通道与事件字段以目标版本核对。
- 许可：本卡为库内自写中文说明与命令，MIT 许可；Microsoft 文档与组件按 Microsoft 许可使用，MITRE ATT&CK 按 CC BY-SA 4.0 署名。
- 适用条件：仅只读检查与授权取证/隔离靶场；不导出或解密真实凭据、Cookie 与浏览器数据。

## 证据状态

- 文档核对：命令、文件路径、事件字段与检测规则按官方文档整理，未在真实主机或靶场执行，未采集实际文件访问或 DPAPI 证据；示例为合成值。
