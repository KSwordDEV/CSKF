# 凭据窃取：LSASS、Kerberos 与凭据使用文档拆解

本页拆解 [PayloadsAllTheThings：Windows - Mimikatz](<../PayloadsAllTheThings/Windows - Mimikatz.md>)、[Windows - Using credentials](<../PayloadsAllTheThings/Windows - Using credentials.md>)、[PowerSploit：Install-SSP](../PowerSploit/docs/Persistence/Install-SSP.md) 与 [ATT&CK T1003 OS Credential Dumping](../MITRE-ATTACK/网页转换稿/T1003.md)，重点说明每条命令依赖的前提、能拿到什么、留下哪些证据。Mimikatz、Rubeus、Impacket、Certipy 的完整工具文档与源码见姐妹目录 [开源红队工具手册](../../开源红队工具手册/README.md)。

所有命令来自公开文档，本库未运行；示例中的哈希、口令与域名均为上游占位值或公开教学示例，不是真实凭据。该类操作只在自有隔离实验域进行，对真实账户与终端执行需另行取得书面授权。

## 1. 内存凭据提取：`sekurlsa` 与 WDigest 开关

来源：`Windows - Mimikatz.md` 第 24–70 行。原文“Execute commands”给出两种调用形式：

```powershell
PS C:\temp\mimikatz> .\mimikatz "privilege::debug" "sekurlsa::logonpasswords" exit
```

```powershell
PS C:\temp\mimikatz> .\mimikatz
mimikatz # privilege::debug
mimikatz # log
mimikatz # sekurlsa::logonpasswords
mimikatz # sekurlsa::wdigest
```

逐项说明（本库补写）：

- `privilege::debug` 请求当前进程的 `SeDebugPrivilege`；这是打开 `lsass.exe` 等系统进程的前提，通常要求以管理员身份启动。没有该权限时后续模块会报无法打开进程或无法调整特权。
- `sekurlsa::logonpasswords` 从 `lsass` 内存读取登录会话的凭据材料（取决于系统版本与登录方式，可能包含 NTLM 哈希、Kerberos 票据材料，旧系统上还有明文口令）；`sekurlsa::wdigest` 只列 WDigest 缓存。`log` 把输出写入当前目录的日志文件，会额外留下磁盘文件。
- 原文注明：Windows 8.1 / Server 2012 R2 起微软默认关闭了 LSASS 的明文存储；Windows 7 / 2008 R2 等版本可通过 KB2871997 引入相关注册表项。原文给出的重新启用 WDigest 明文缓存的方法为：

```powershell
reg add HKLM\SYSTEM\CurrentControlSet\Control\SecurityProviders\WDigest /v UseLogonCredential /t REG_DWORD /f /d 1
```

- 该注册表写入把 `UseLogonCredential` 设为 `1`，使 WDigest 在下次满足条件登录后缓存明文。原文列出生效条件：Windows 7/2008 R2/8/2012/8.1/2012 R2 写入后需要锁定一次，删除后需要注销；Windows 10 写入与删除都要注销；Windows 2016 写入需锁定、删除需重启。这些条件来自原文，具体补丁版本可能改变行为，须在目标版本上核对。
- 检测：对 `HKLM\System\CurrentControlSet\Control\SecurityProviders\WDigest` 的修改是经典高价值遥测（Sysmon 13 / 注册表审计）；`lsass.exe` 的进程访问（Sysmon 10 中 `GrantedAccess` 包含 `0x1010`、`0x1410`、`0x1438`、`0x1FFFFF` 等组合，或安全事件 4656/4663 对 lsass 的句柄请求）、`SeDebugPrivilege` 启用（4672/4673 或进程令牌变化）、`mimikatz.exe` 落盘或内存特征都是关联线索。
- 缓解对照：ATT&CK T1003 的 M1043 Credential Access Protection（Credential Guard）、M1040 Behavior Prevention on Endpoint（ASR 阻止 LSASS 凭据窃取）、M1015 Active Directory Configuration（Protected Users、限制复制权限）、M1027 口令策略等；原文表格同时注明 Credential Guard 非默认启用且有硬件/固件要求，不防护所有转储形式。

## 2. 哈希传递、票据伪造与凭据注入

同一原文后半部分列出多种“用已有凭据材料访问其他系统”的方式，下面摘录三个有代表性的命令并注释：

```powershell
mimikatz # sekurlsa::pth /user:SCCM$ /domain:IDENTITY /ntlm:e722dfcd077a2b0bbe154a1b42872f4e /run:powershell
```

```powershell
.\mimikatz kerberos::golden /admin:ADMINACCOUNTNAME /domain:DOMAINFQDN /id:ACCOUNTRID /sid:DOMAINSID /krbtgt:KRBTGTPASSWORDHASH /ptt
```

```powershell
privilege::debug
misc::skeleton
```

注释与前提（本库补写，参数名从原文命令可见）：

- `sekurlsa::pth`：用 `/user`、`/domain`、`/ntlm`（或 `/aes128`/`/aes256`）与 `/run` 启动一个持有伪造 Kerberos 登录会话的新进程（示例为 `powershell`），实现哈希传递（Pass-the-Hash）。它不修改磁盘或系统配置，但会产生新的登录会话（事件 4624、Kerberos 4768/4769 记录），且 `pth` 支撑的会话默认不能访问本地受保护资源，需另配 `/ptt` 或远程访问；示例中的 `SCCM$`、哈希与域名是占位值。
- `kerberos::golden`（黄金票据）：用 `/krbtgt` 的 NTLM 哈希与域 SID 伪造任意用户（示例 `/admin:DarthVader /id:9999`）的 TGT，`/ptt` 直接注入当前会话；`/startoffset`、`/endin`、`/renewmax` 控制票据有效期。前提是已取得 `krbtgt` 密钥（通常需要域控权限），伪造票据的域名 SID、账号 RID 与加密类型要与环境一致。检测上主要是域控 4768/4769 异常（`krbtgt` 加密、无对应 AS-REQ 的 TGS、账户 RID 9999 等异常字段、票据 `TicketEncryptionType` 与基线不符）以及事后重置 `krbtgt` 两次。
- `misc::skeleton`（万能密钥/后门）：向 `lsass` 中当前域的 `lsass` 认证包内存写入一个主密钥口令，使任意账户可用该口令登录；只影响本机且重启后失效，属于隐蔽持久化与凭据滥用的组合，原文在“Skeleton key”小节给出演示流程（`net use`、`rdesktop` 登录示例）。检测关注 `lsass` 被写入、异常的成功登录与口令校验路径。
- 原文还列出 `LSA Protection Workaround`、`Mini Dump`（含通过 HTTP/SMB 的转储方式）、`RDP Session Takeover`、`DPAPI` 与凭据管理器、计划任务保存的凭据、Vault 等小节，均属同一类“读取或复用本机凭据材料”记录，详细命令见原文。

## 3. 使用凭据执行远程命令：Impacket 对照

来源：`Windows - Using credentials.md` 第 117–200 行。原文先给出端口与权限表（上游原文）：

| Method | Port Used | Admin Required |
| --- | --- | --- |
| `psexec.py` | tcp/445 | Yes |
| `smbexec.py` | tcp/445 | No |
| `atexec.py` | tcp/445 | No |
| `dcomexec.py` | tcp/135, tcp/445, tcp/49751 (DCOM) | No |
| `wmiexec.py` | tcp/135, tcp/445, tcp/50911 (Winmgmt) | Yes |

对应命令（上游原文）：

```ps1
psexec.py DOMAIN/username:password@10.10.10.10
smbexec.py DOMAIN/username:password@10.10.10.10
atexec.py DOMAIN/username:password@10.10.10.10
dcomexec.py DOMAIN/username:password@10.10.10.10
wmiexec.py DOMAIN/username@10.10.10.10 -hashes aad3b435b51404eeaad3b435b51404ee:31d6cfe0d16ae931b73c59d7e0c089c0
```

注释（本库补写）：

- 第一个参数是 `DOMAIN/username:password` 或 `DOMAIN/username` 加 `-hashes LM:NT`；`aad3b435b51404eeaad3b435b51404ee` 是空 LM 哈希的公开常量，示例 NT 哈希是常见占位值，不是真实口令。
- `psexec.py` 以 SMB 上传服务二进制到 `ADMIN$` 并创建服务；原文提醒默认的 RemCom 服务二进制较旧（“10 years old”），可用 `-service-name`、`-remote-binary-name`、`-file` 指向自定义服务名与文件，替代二进制需同步改管道名。
- `smbexec.py` 创建名为 `BTOBTO` 的服务，把命令写入 `%TEMP%\execute.bat`，原文注明“每次执行都会新建服务，并产生 Event 7045”。
- `atexec.py` 通过 Task Scheduler 服务执行命令并回传输出；`wmiexec.py` 经 135/445 后与 Winmgmt 的动态高端口通信；`dcomexec.py` 使用不同 DCOM 端点。原文还摘出 `wmiexec.py` 的默认命令 `cmd.exe /Q /c cd 1> \\127.0.0.1\ADMIN$\__RANDOM 2>&1`，并建议使用非默认共享名降低检测特征。
- 原文附带两条注册表调整：`LocalAccountTokenFilterPolicy=1` 允许非 RID 500 本地管理员远程 WMI/PsExec；`FilterAdministratorToken=1` 限制 RID 500 的远程管理行为。两条都会削弱 UAC 远程限制，属于应审计的配置漂移。
- 检测线索：SMB 管理共享访问（5140/5145 对 `ADMIN$`、`IPC$`、`C$`）、服务安装 7045（服务名 `PSEXESVC`、`BTOBTO` 或随机名）、计划任务 4698、WMI 远程调用与 `WmiPrvSE.exe` 子进程 `cmd.exe`/`powershell.exe`、登录事件 4624 类型 3（网络）与类型 9（显式凭据）、同一源账户短时间内多协议尝试。工具源码与用法见 [开源红队工具手册/impacket](../../开源红队工具手册/impacket/README.md)。

## 4. DPAPI、GPP 与本地保存凭据

- `Windows - DPAPI.md`（[原文](<../PayloadsAllTheThings/Windows - DPAPI.md>)）与 `Windows - Mimikatz.md` 的 `Credential Manager & DPAPI` 小节给出 `vaultcmd`、`cmdkey /list`、`Get-VaultCredential`、`Get-GPPPassword`（PowerSploit 模块）等入口；DPAPI 主密钥受用户口令或机器密钥保护，解密需在对应用户上下文或取得其口令/域备份密钥。检测点在于对 `%APPDATA%\Microsoft\Credentials`、`%LOCALAPPDATA%\Microsoft\Vault`、SYSVOL 中 `Groups.xml` 的读取与 `cpassword` 使用。
- `PowerSploit：Get-RegistryAutoLogon`（[原文](../PowerSploit/docs/Privesc/Get-RegistryAutoLogon.md)）检查 `Winlogon` 的 `AutoAdminLogon`、`DefaultUserName`、`DefaultPassword` 等值；明文口令存于注册表本身是配置错误，检测应把该类键值纳入基线。
- `PowerSploit：Install-SSP`（[原文](../PowerSploit/docs/Persistence/Install-SSP.md)）已在 [03-持久化](03-持久化：Run键、计划任务与服务配置对照.md) 第 4 节注释：把 DLL 加入 `Lsa\Security Packages` 后由 `lsass` 加载，可记录登录口令；检测与清理以注册表项和 `lsass` 模块为准。

## 5. 检测与缓解对照（基于 ATT&CK T1003）

[ATT&CK T1003 转换稿](../MITRE-ATTACK/网页转换稿/T1003.md) 列出的缓解（节选）：

- `M1043 Credential Access Protection`：启用 Credential Guard 保护 LSA 机密；原文注明非默认且不是对所有转储形式都有效。
- `M1040 Behavior Prevention on Endpoint`：Windows 10 上启用 ASR 规则保护 LSASS，阻止凭据窃取。
- `M1015 Active Directory Configuration`：管理“复制目录更改”等域控权限，配合 Protected Users 组限制明文凭据缓存。
- `M1027`/口令策略等详见原表。

检测策略 DET0234（原文）关注“受信安全工具之外访问 LSASS 内存或 SAM/SECURITY 注册表配置单元，随后出现文件创建或横向移动”的关联行为。把它落到本页材料：

| 行为 | 主要遥测 | 误报来源与区分 |
| --- | --- | --- |
| `lsass` 进程访问/转储 | Sysmon 10、4656/4663、EDR 句柄事件 | 备份、杀毒、故障排查工具也会访问；看访问掩码、调用栈、进程签名与后续行为 |
| WDigest 开关 | 注册表写入（Sysmon 13）、`UseLogonCredential` 值 | 管理员按旧文档排障时可能写入；看变更账户与变更窗口 |
| 哈希传递/票据伪造 | 4624、4768/4769、TGS 请求字段 | 正常单点登录与票据续期；比较加密类型、来源主机、时间与账户基线 |
| 远程执行服务 | 7045、5140/5145、4688 | 运维脚本与 SCCM 等服务也会创建服务；看服务路径、服务名与二进制来源 |

- **来源声明**：命令与端口表来自 PayloadsAllTheThings（`46208ca8`）和 PowerSploit 文档；缓解与检测策略来自 ATT&CK T1003（© The MITRE Corporation，按许可转载）。
- **本库补写**：前提条件、事件编号、误报讨论与对照表。未执行 Mimikatz、Impacket 或注册表写入。
- **关联资料**：[凭据获取与身份攻击](../../../../身份权限/凭据获取与身份攻击/README.md)、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 审计证据](../../../../检测响应/Windows审计证据/README.md)、[Sigma 规则](../../../../检测响应/Sigma规则/README.md)、[身份权限/ActiveDirectory目录](../../../../身份权限/ActiveDirectory目录/README.md)。
