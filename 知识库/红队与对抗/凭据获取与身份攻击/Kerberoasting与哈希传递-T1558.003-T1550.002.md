# Kerberoasting 与哈希传递：T1558.003、T1550.002 片段注释

T1558.003（Steal or Forge Kerberos Tickets: Kerberoasting）的 7 个原子先枚举带 SPN 的域账户（`setspn -Q */*`），再为这些 SPN 申请 Kerberos 服务票据（TGS），票据用服务账户口令派生的密钥加密，可离线爆破；T1550.002（Use Alternate Authentication Material: Pass the Hash）的 3 个原子不申请票据，而是直接用 NTLM 哈希向远程主机或服务认证。两者都针对域环境，前者只需要任意域用户身份，后者需要先拿到某个账户的哈希。

原文位置：[T1558.003.yaml](AtomicRedTeam/atomics/T1558.003/T1558.003.yaml)（176 行）、[T1550.002.yaml](AtomicRedTeam/atomics/T1550.002/T1550.002.yaml)（116 行）。行号为固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` 的 YAML 行号；代码块摘自上游 `command` 字段，属于测试定义，未在本机执行。上游参数里的哈希串是占位示例，不是可用凭据。

## 原子：setspn 枚举域内 SPN（T1558.003 第 82 行定义，第 103 行命令）

```bat
setspn -T #{domain_name} -Q */*
```

- 用途：列出指定域中所有注册了服务主体名称（SPN）的账户，找出可作为 Kerberoasting 目标的服务账户。这是只读查询。
- 适用与前提：windows、command_prompt，`elevation_required` 未设；YAML 的 dependency 要求计算机已加入域，默认 `domain_name=%USERDNSDOMAIN%`。`setspn.exe` 随远程服务器管理工具或域成员默认安装（Windows 7 起域内客户端自带）。任意域用户可查询。
- 参数：`-T <域>` 指定目标域；`-Q */*` 查询所有服务类型；`-Q` 仅查询不修改（`-A`/`-S` 才是写入类参数）。
- 预期观察：输出每个 SPN 对应的 `CN=<账户>,CN=Users,DC=...` 与 SPN 列表（如 `MSSQLSvc/host:1433`、`HTTP/intranet`）。服务账户中若有高权限或弱口令账户，就是后续申请票据的目标。
- 检测线索：`setspn.exe -Q */*` 命令行（4688）属于侦察行为，单次查询噪声低但特征明确；随后关键事件是 4769（申请服务票据），见 [4769 事件说明](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4769(S, F) A Kerberos service ticket was requested-9b0757f87e27/正文.md)；域账户清点可对照 [限定 OU 清点实验域托管服务账户](../../身份权限/ActiveDirectory目录/限定%20OU%20清点实验域托管服务账户.md)。
- 清理与回滚：只读命令，无 `cleanup_command`，不修改目录。

## 原子：用 .NET 类为单个 SPN 申请票据（T1558.003 第 107 行定义，第 123 行命令）

```powershell
Add-Type -AssemblyName System.IdentityModel
$ComputerFQDN=$env:LogonServer.trimStart('\') + "." + $env:UserDnsDomain
New-Object System.IdentityModel.Tokens.KerberosRequestorSecurityToken -ArgumentList "HTTP/$ComputerFQDN" 
```

- 用途：加载 `System.IdentityModel` 程序集，构造 `KerberosRequestorSecurityToken` 对象为 `HTTP/<域控 FQDN>` 申请一张服务票据。申请到的票据会以普通 TGS 形式出现在本机票据缓存，可配合导出工具读取后离线破解。
- 适用与前提：windows、powershell，`elevation_required` 未设；YAML 的 dependency 要求计算机已加入域。`System.IdentityModel` 在 .NET Framework 3.0+ 可用，Windows PowerShell 5.1 均带；PowerShell 7 无该程序集，需在 Windows PowerShell 下运行。`$env:LogonServer` 形如 `\\DC01`，`trimStart('\')` 去掉前导反斜杠后拼上 DNS 域名得到域控 FQDN；`$env:UserDnsDomain` 为当前用户所属 DNS 域名。
- 参数：`Add-Type -AssemblyName` 加载程序集；`-ArgumentList "HTTP/$ComputerFQDN"` 指定要申请的 SPN（HTTP 服务类型 + 主机）。SPN 必须是域内已注册的，否则请求失败（KDC 返回 `KDC_ERR_S_PRINCIPAL_UNKNOWN`，票据事件 4769 失败）。
- 预期观察：当前会话的 Kerberos 票据缓存多出一张 HTTP 服务票据；`klist` 可见。该票据用服务账户密钥加密，明文口令需离线破解得出。原子 5（第 129 行）把单个 SPN 换成 `setspn` 结果的批量循环。
- 检测线索：4769 事件中 `Ticket Encryption Type` 为 `0x17`（RC4-HMAC）且服务账户应使用 AES 时属于 Kerberoasting 常见特征；同一账户短时间申请大量不同 SPN 的 4769 更可疑；事件字段见 [4769 事件说明](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4769(S, F) A Kerberos service ticket was requested-9b0757f87e27/正文.md)，同页 [4768 事件说明](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4768(S, F) A Kerberos authentication ticket (TGT) was requested-f447c941d4b6/正文.md) 可对照 TGT 申请。
- 清理与回滚：无 `cleanup_command`；票据缓存中的 TGS 会随登录会话结束或 `klist purge` 清除，不影响目录数据。

## 原子：PowerShell 批量申请全部 SPN 票据（T1558.003 第 129 行定义，第 150 行命令）

```powershell
Add-Type -AssemblyName System.IdentityModel  
setspn.exe -T #{domain_name} -Q */* | Select-String '^CN' -Context 0,1 | % { New-Object System.IdentityModel.Tokens.KerberosRequestorSecurityToken -ArgumentList $_.Context.PostContext[0].Trim() }  
```

- 用途：把 `setspn` 查询结果通过管道交给 `Select-String`，取每个账户块中 `CN` 行后面一行作为 SPN，循环为每个 SPN 创建票据对象，实现一次申请全部可 Kerberoast 的票据。
- 适用与前提：同原子 4，默认 `domain_name=%USERDNSDOMAIN%`，需域环境。依赖 `setspn` 输出格式：`-Context 0,1` 取匹配行和下一行，`PostContext[0]` 是下一行 SPN；`setspn -Q */*` 的输出格式随 Windows 语言与版本略有差异，SPN 行可能重复或多值，这是解析式脚本，未在本机核实每种输出。
- 参数：`Select-String '^CN' -Context 0,1` 按行首 `CN` 锚定账户块；`% { … }` 是 `ForEach-Object` 简写；`.Trim()` 去掉行尾空格；`-ArgumentList` 传 SPN 字符串。
- 预期观察：为结果中的每个 SPN 各申请一张 TGS，票据缓存迅速增大；过程中可能对重复 SPN 报错。这是批量 Kerberoasting 的典型前置步骤。
- 检测线索：短时间内大量 4769，`Service Name` 各不相同而 `Target User Name` 多为同一请求者；与 4688 中 `setspn.exe -Q` 同时出现；可结合 [关联同一账户先失败后成功的登录事件](../../检测响应/Sigma规则/关联同一账户先失败后成功的登录事件.md) 的事件关联写法设计聚合规则。
- 清理与回滚：无 `cleanup_command`；会话结束或 `klist purge` 清除票据。

## 原子：Rubeus kerberoast 输出文件（T1558.003 第 29 行定义，第 74 行命令）

```powershell
klist purge
cmd.exe /c "#{local_folder}\#{local_executable}" kerberoast #{flags} /outfile:"#{local_folder}\#{out_file}"
```

- 用途：先 `klist purge` 清空当前登录会话的票据缓存，再用 Rubeus 的 `kerberoast` 命令重新申请并导出可爆破的票据哈希到文件。清空缓存是为了让导出的集合只含本次申请结果。
- 适用与前提：windows、powershell，`elevation_required` 为 false；依赖事先把 Rubeus 放到 `#{local_folder}`（默认 `PathToAtomicsFolder\..\ExternalPayloads`，文件名 `rubeus.exe`，上游 prereq 从指定 URL 下载 `Rubeus45.exe`，这些二进制未归档）。需域环境。`Rubeus45.exe` 为 .NET Framework 4.5 编译版本，需系统安装对应运行时。
- 参数：`klist purge` 清除本会话所有票据；`kerberoast #{flags}` 执行 Kerberoasting，`flags` 默认空（可用 `/format:hashcat`、`/nowrap` 等）；`/outfile:` 指定输出文件（默认 `rubeus_output.txt`）。
- 预期观察：`ExternalPayloads\rubeus_output.txt` 生成，内含 `$krb5tgs$` 开头的哈希行与账户、SPN 信息；这类文件可直接交给 hashcat 模式 13100。文件属敏感输出。
- 检测线索：`klist purge` 与随后的 4769 批量申请；`rubeus.exe` 进程名与命令行；输出文件写入（Sysmon ID 11）。Rubeus 常被防护拦截，未在本机核实。
- 清理与回滚：第 77 行清理 `Remove-Item "#{local_folder}\#{out_file}" -ErrorAction Ignore`；Rubeus 可执行文件与下载动作不在清理范围。

## 原子：Mimikatz 哈希传递（T1550.002 第 4 行定义，第 44 行命令）

```bat
#{mimikatz_path} "sekurlsa::pth /user:#{user_name} /domain:#{domain} /ntlm:#{ntlm}"
```

- 用途：用已知的 NTLM 哈希启动一个以目标用户身份运行的进程（默认 `cmd.exe`），不必知道明文口令即可在网络认证中使用该身份。
- 适用与前提：windows、command_prompt，`elevation_required` 未设（Mimikatz 的 `sekurlsa::pth` 通常需要管理员权限以创建进程与注入凭据）；YAML 的 dependency 要求 `#{mimikatz_path}` 指向 `mimikatz.exe`（默认 `%tmp%\mimikatz\x64\mimikatz.exe`，未归档）。默认 `user_name=Administrator`、`domain=%userdnsdomain%`、`ntlm` 为上游占位串。目标账户需存在于目标主机或域中，且 SMB/服务允许 NTLM 认证（禁用 NTLM 或开启“仅 Kerberos”策略时失败）。
- 参数：`sekurlsa::pth` 创建新登录会话；`/user:` 目标用户名；`/domain:` 目标域；`/ntlm:` 32 位十六进制 NTLM 哈希。上游只给这三个参数，未指定 `/run:`，默认启动 `cmd.exe`。
- 预期观察：弹出一个以目标用户身份运行的 `cmd.exe`，在其中访问远程共享 `\\host\c$` 时以该用户通过 NTLM 认证；本机安全日志出现 4624 类型 3 的网络登录、4648 显式凭据登录，来源为被控主机。本机身份与权限仍受目标账户在远程主机上的权限限制。
- 检测线索：安全日志 4624 类型 3（网络登录）使用 NTLM 且无对应 4768/4769；4648 显示显式凭据；`mimikatz.exe` 命令行；Sysmon 进程创建。事件字段见 [4624 事件说明](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4624(S) An account was successfully logged on-88c0ed555825/正文.md)、[4648 事件说明](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4648(S) A logon was attempted using explicit credentials-3219e9385296/正文.md)。
- 清理与回滚：无 `cleanup_command`；关闭派生进程（`cmd.exe`）即结束该会话，Mimikatz 本身不写入持久配置。若哈希来自已泄露账户，处置为重置该账户口令（重置后 NTLM 哈希变化）。

## 原子：crackmapexec 哈希传递执行命令（T1550.002 第 47 行定义，第 83 行命令）

```bat
#{crackmapexec_exe} #{domain} -u #{user_name} -H #{ntlm} -x #{command}
```

- 用途：用 NTLM 哈希通过 SMB/WinRM 等协议在远程主机上执行命令，不需要明文口令。默认 `command=whoami`，用于确认当前获得的权限身份。
- 适用与前提：上游 `supported_platforms` 标为 windows、executor 为 command_prompt，但 `crackmapexec.exe` 通常是 Linux 上的 Python 工具（Windows 有 cme 移植版），且该可执行文件需自行准备（默认 `C:\CrackMapExecWin\crackmapexec.exe`，未归档），未在本机核实。需要网络可达目标、目标开放相应服务（SMB 445、WinRM 5985）且允许 NTLM。
- 参数：`#{domain}` 目标域或主机；`-u` 用户名；`-H` 哈希（与 `-p` 明文二选一）；`-x` 通过 `cmd.exe` 执行命令（`-X` 走 PowerShell）。默认 `user_name=Administrator`、`ntlm` 为占位串。
- 预期观察：工具输出目标主机的认证结果（`[+]` 与 `(Pwn3d!)` 表示管理员权限），并回显 `whoami` 的输出；远程主机安全日志出现 4624 类型 3 与 4688 中 `cmd.exe` 子进程。
- 检测线索：短时间对多台主机的 4624 类型 3（NTLM）尝试、`Status` 为失败后的成功；远程服务日志中的 `cmd.exe`/`powershell.exe` 进程创建；导出流量中 SMB 认证的 NTLMSSP 协商（流量侧不在本篇范围，见 [检测响应](../../检测响应/README.md) 的网络检测目录）。也可对照 [4776 事件说明](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4776(S, F) The computer attempted to validate the credentials for an account-9f9221246bf6/正文.md) 看凭据验证记录。
- 清理与回滚：无 `cleanup_command`；执行的是单次命令，无落地持久化（除非 `-x` 指定了写操作）；被执行的远程命令本身的影响需按具体 `command` 评估。

## 其余原子

- T1558.003 原子 1（第 4 行定义）：从 Empire 仓库下载 `Invoke-Kerberoast.ps1` 并执行 `Invoke-Kerberoast | fl`，属早期 PowerShell 写法。
- T1558.003 原子 6、7（第 155、166 行）：WinPwn 的 `Kerberoasting` 与 PowerSharpPack 的 `Invoke-Rubeus -Command "kerberoast /format:hashcat /nowrap"`，脚本均从外部 URL 下载。
- T1550.002 原子 3（第 86 行定义）：下载 `Invoke-WMIExec.ps1` 并调用 `Invoke-WMIExec -Target … -Username … -Hash …`，经 WMI 执行命令，脚本未归档。

## 关联检测与防御资料

- [Windows 审计证据：4768 TGT 请求](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4768(S,%20F)%20A%20Kerberos%20authentication%20ticket%20(TGT)%20was%20requested-f447c941d4b6/正文.md)、[4769 服务票据请求](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4769(S,%20F)%20A%20Kerberos%20service%20ticket%20was%20requested-9b0757f87e27/正文.md)、[4776 凭据验证](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4776(S,%20F)%20The%20computer%20attempted%20to%20validate%20the%20credentials%20for%20an%20account-9f9221246bf6/正文.md)。
- [Sigma 规则：关联同一账户先失败后成功的登录事件](../../检测响应/Sigma规则/关联同一账户先失败后成功的登录事件.md)、[Sigma 规则目录](../../检测响应/Sigma规则/README.md)。
- [身份权限/ActiveDirectory 目录](../../身份权限/ActiveDirectory目录/README.md)：[限定 OU 清点实验域托管服务账户](../../身份权限/ActiveDirectory目录/限定%20OU%20清点实验域托管服务账户.md)、[区分实验域组的直接成员与递归成员](../../身份权限/ActiveDirectory目录/区分实验域组的直接成员与递归成员.md)。
- [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)、[Windows 日志分析源码归档](../../检测响应/Windows日志分析/Windows日志分析源码-sans-blue-team/README.md)。
- 相邻主题：[SAM 与 LSA 机密](SAM与LSA机密-T1003.002-004.md)（哈希来源）、[口令猜测与喷洒](口令猜测与喷洒-T1110.md)。

## 来源与加工说明

- 上游：Atomic Red Team（Red Canary, Inc.），<https://github.com/redcanaryco/atomic-red-team>，提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得日期 2026-12-20，MIT；[AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)。
- 原文：[T1558.003.yaml](AtomicRedTeam/atomics/T1558.003/T1558.003.yaml)、[T1550.002.yaml](AtomicRedTeam/atomics/T1550.002/T1550.002.yaml)。本篇为补写注释，未执行测试；Rubeus、crackmapexec、Invoke-WMIExec 等工具未归档，票据加密类型与事件表现是公开资料中的常见判据，未在本机复现。
- 统一来源说明：[AtomicRedTeam-持久化与凭据.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-持久化与凭据.md)。
