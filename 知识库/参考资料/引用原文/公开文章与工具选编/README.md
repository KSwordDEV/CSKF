# 公开文章与工具选编

本目录按红队与对抗的子方向，归档 2026-12-20 从 GitHub、MITRE ATT&CK 与开源项目文档中取得的公开文章和工具文档原文，并配 8 篇中文拆解。上游原文保持取得时的字节或为明确标注的阅读转换稿；中文导读、注释和示例为本库补写，与原文分开。

材料覆盖 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 列出的方向。归档、转换和注释都不执行其中命令；使用任何片段须在自有或已获授权的隔离环境，按各原文的版本与前提条件验证。

## 来源总表

| 目录 | 发布者 / 仓库 | 许可 | 固定提交或版本 | 文件数 | 说明 |
| --- | --- | --- | --- | ---: | --- |
| [Microsoft-Win32-API与启动项文档](Microsoft-Win32-API与启动项文档/) | Microsoft（`MicrosoftDocs/sdk-api`、`MicrosoftDocs/win32`） | 文档 CC BY 4.0；代码样例 MIT | sdk-api `656e9656`；win32 `bc82a65f` | 14 | 进程注入相关 Win32 API、服务控制 API、Run/RunOnce 启动项、Task Scheduler 概览；AMSI/ETW 原文不在此重复 |
| [MITRE-ATTACK](MITRE-ATTACK/) | The MITRE Corporation（ATT&CK） | ATT&CK 使用许可：允许为研究、开发和商业目的复制，须保留版权标注与许可 | 网页取得，未固定 Git 提交；许可文本取 `attack-stix-data` `master` | 19 | 9 个技术页：原始 HTML 与转换稿成对保存 |
| [PayloadsAllTheThings](PayloadsAllTheThings/) | swisskyrepo（Swissky） | MIT | `46208ca8`（2023-11-01） | 21 | 20 篇方法论页面，取自内容迁往 InternalAllTheThings 之前的完整正文版本 |
| [PowerSploit](PowerSploit/) | PowerShellMafia / Matthew Graeber 等 | BSD-3-Clause | `d943001a`（2020-08-17） | 17 | `docs/` 下按函数拆分的帮助文档：AV 签名切分、反射加载、持久化、SSP、脚本编码与启动项检查 |
| [Empire](Empire/) | BC-SECURITY（PowerShell Empire 后继） | BSD-3-Clause | `51d6a6a5` | 22 | 监听器、Stager、Bypass、Staging 与变更记录，含 3 张原始配图 |
| [Mythic](Mythic/) | Cody Thomas / its-a-feature | BSD-3-Clause | `94fc3df4` | 6 | C2 框架 README 与文档站 Agents、C2 Profiles、Wrappers 索引页 |
| [Gophish](Gophish/) | Jordan Wright / gophish | MIT | `95618469` | 2 | 钓鱼与安全意识演练框架 README |
| [UnhookingLinuxEdr](UnhookingLinuxEdr/) | MatheuZSecurity（matheuz） | MIT | `9b2b39ee` | 2 | 卸载或移除 Linux EDR 内核钩子的研究短文（纯文本原文） |
| [BlackArrow-redteam-research](BlackArrow-redteam-research/) | BlackArrow Sec | 仓库 README 声明 MIT；无独立 LICENSE 文件，按待复核记录 | `5115a9e4` | 3 | Google Script Proxy 研究页与仓库 README，含 `logo.png` |

各文件的原始 URL、SHA-256、提交与取得日期见 [校验清单.md](校验清单.md)；机器可读的摘要清单见 [校验清单.sha256](校验清单.sha256)。

AMSI 与 ETW 的微软官方原文、PowerSploit 模块源码、Rubeus、Impacket、Certipy、BYOSI、mimikatz 及最新版 PayloadsAllTheThings 索引页，已由同方向的 [终端检测机制官方文档](../../../检测响应/终端检测机制官方文档/README.md) 和 [开源红队工具手册](../开源红队工具手册/README.md) 归档（同一上游或相同内容），本目录不重复保存，只在导读中链接。本目录的 PayloadsAllTheThings 是 `46208ca8` 的完整正文，与手册中最新提交的索引页内容不同。

## 按子方向索引

### 免杀与终端检测规避

- 微软对安全机制的官方说明：[AMSI 门户](../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/antimalware-scan-interface-portal.md)、[AMSI 如何帮助防御恶意软件](../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/how-amsi-helps.md)（在姊妹目录，见 [终端检测机制官方文档](../../../检测响应/终端检测机制官方文档/README.md)）。
- [PayloadsAllTheThings：Windows - Defenses](<PayloadsAllTheThings/Windows - Defenses.md>)、[Windows - AMSI Bypass](<PayloadsAllTheThings/Windows - AMSI Bypass.md>)、[Linux - Evasion](<PayloadsAllTheThings/Linux - Evasion.md>)、[HTML Smuggling](PayloadsAllTheThings/HTML%20Smuggling.md)。
- [PowerSploit：Find-AVSignature](PowerSploit/docs/AntivirusBypass/Find-AVSignature.md)、[Out-EncodedCommand](PowerSploit/docs/ScriptModification/Out-EncodedCommand.md)、[Out-CompressedDll](PowerSploit/docs/ScriptModification/Out-CompressedDll.md)、[Out-EncryptedScript](PowerSploit/docs/ScriptModification/Out-EncryptedScript.md)。
- [Empire：Bypasses](Empire/docs/settings/bypasses.md)（内建 AMSI/ETW/ScriptBlock 日志绕过项的说明与 YAML 结构）。
- [ATT&CK T1027 混淆文件或信息](MITRE-ATTACK/网页转换稿/T1027.md)、[T1218 系统二进制代理执行](MITRE-ATTACK/网页转换稿/T1218.md)、[T1685 禁用或修改工具](MITRE-ATTACK/网页转换稿/T1685.md)。
- 中文拆解：[08-免杀与EDR规避](导读/08-免杀与EDR规避：脚本解释器、内核模块与防御配置拆解.md)。

### EDR 与终端监控对抗

- [Empire：Bypasses](Empire/docs/settings/bypasses.md) 的 `etw`、`ScriptBlockLogBypass` 等条目及 `database.defaults.bypasses` 配置示例。
- [UnhookingLinuxEdr 原文](UnhookingLinuxEdr/readme.txt)：以 LKM 直接调用 EDR 模块 `cleanup_module` 的机制说明。
- [BlackArrow：Google Script Proxy](<BlackArrow-redteam-research/EDR_AV Bypass/Google Script Proxy/README.md>) 与[仓库 README](BlackArrow-redteam-research/README.md)。
- [PayloadsAllTheThings：Windows - Defenses](<PayloadsAllTheThings/Windows - Defenses.md>) 列出的 AppLocker、PPL、Credential Guard、ETW、WDAC 等机制。
- [ATT&CK T1685](MITRE-ATTACK/网页转换稿/T1685.md) 的检测策略（DET0497）与缓解项。
- 姊妹目录的 EDR 测试与概述：[EDR 对抗与终端监控](../../../检测响应/EDR对抗与终端监控/README.md)、[免杀与终端规避](../../../检测响应/免杀与终端规避/README.md)。
- 中文拆解：[08-免杀与EDR规避](导读/08-免杀与EDR规避：脚本解释器、内核模块与防御配置拆解.md)。

### AMSI 与 ETW 绕过

- 微软官方原文（姊妹目录）：[AMSI 门户](../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/antimalware-scan-interface-portal.md)、[AMSI 函数列表](../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/antimalware-scan-interface-functions.md)、[ETW 概览](../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/ETW/about-event-tracing.md)、[ETW 会话](../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/ETW/event-tracing-sessions.md)。
- [PayloadsAllTheThings：Windows - AMSI Bypass](<PayloadsAllTheThings/Windows - AMSI Bypass.md>)：按方法分节的公开记录，含 `AmsiScanBuffer` 补丁、反射字段改写、脚本块日志设置与 AMSI.fail 等条目。
- [PayloadsAllTheThings：Windows - Persistence](<PayloadsAllTheThings/Windows - Persistence.md>) 的 Defender 与 ETW Autologger 注册表配置段。
- [Empire：Bypasses](Empire/docs/settings/bypasses.md) 中的 `etw`、`mattifestation`、`Liberman`、`RastaMouse` 名称与语言限定。
- 中文拆解：[01-AMSI与ETW](导读/01-AMSI与ETW：检测接口、绕过记录与观测线索.md)。

### 进程注入与内存驻留

- Win32 API 参考：[OpenProcess](Microsoft-Win32-API与启动项文档/sdk-api/openprocess.md)、[VirtualAllocEx](Microsoft-Win32-API与启动项文档/sdk-api/virtualallocex.md)、[WriteProcessMemory](Microsoft-Win32-API与启动项文档/sdk-api/writeprocessmemory.md)、[VirtualProtectEx](Microsoft-Win32-API与启动项文档/sdk-api/virtualprotectex.md)、[CreateRemoteThread](Microsoft-Win32-API与启动项文档/sdk-api/createremotethread.md)、[QueueUserAPC](Microsoft-Win32-API与启动项文档/sdk-api/queueuserapc.md)、[CreateToolhelp32Snapshot](Microsoft-Win32-API与启动项文档/sdk-api/createtoolhelp32snapshot.md)。
- [PowerSploit：Invoke-ReflectivePEInjection](PowerSploit/docs/CodeExecution/Invoke-ReflectivePEInjection.md)、[Invoke-DllInjection](PowerSploit/docs/CodeExecution/Invoke-DllInjection.md)、[Invoke-Shellcode](PowerSploit/docs/CodeExecution/Invoke-Shellcode.md)。
- [ATT&CK T1055 进程注入](MITRE-ATTACK/网页转换稿/T1055.md)（含缓解 M1040/M1026 与检测策略 DET0508）。
- [UnhookingLinuxEdr](UnhookingLinuxEdr/readme.txt)（Linux 内核模块层面）。
- 姊妹目录：[内存驻留与进程执行](../../../检测响应/内存驻留与进程执行/README.md)（Atomic Red Team 注入测试与注释）。
- 中文拆解：[02-进程注入与内存驻留](导读/02-进程注入与内存驻留：Win32-API链条与PowerSploit文档拆解.md)。

### 持久化

- [Win32：Run and RunOnce Registry Keys](Microsoft-Win32-API与启动项文档/SetupApi/run-and-runonce-registry-keys.md)、[About the Task Scheduler](Microsoft-Win32-API与启动项文档/TaskSchd/about-the-task-scheduler.md)。
- 服务持久化相关 API：[CreateServiceW](Microsoft-Win32-API与启动项文档/sdk-api/createservicew.md)、[ChangeServiceConfigW](Microsoft-Win32-API与启动项文档/sdk-api/changeserviceconfigw.md)、[StartServiceW](Microsoft-Win32-API与启动项文档/sdk-api/startservicew.md)。
- [PowerSploit：Add-Persistence](PowerSploit/docs/Persistence/Add-Persistence.md)、[New-ElevatedPersistenceOption](PowerSploit/docs/Persistence/New-ElevatedPersistenceOption.md)、[New-UserPersistenceOption](PowerSploit/docs/Persistence/New-UserPersistenceOption.md)、[Install-SSP](PowerSploit/docs/Persistence/Install-SSP.md)、[Get-ModifiableRegistryAutoRun](PowerSploit/docs/Privesc/Get-ModifiableRegistryAutoRun.md)、[Get-ModifiableScheduledTaskFile](PowerSploit/docs/Privesc/Get-ModifiableScheduledTaskFile.md)、[Get-RegistryAutoLogon](PowerSploit/docs/Privesc/Get-RegistryAutoLogon.md)、[Get-UnquotedService](PowerSploit/docs/Privesc/Get-UnquotedService.md)。
- [PayloadsAllTheThings：Windows - Persistence](<PayloadsAllTheThings/Windows - Persistence.md>)、[Linux - Persistence](<PayloadsAllTheThings/Linux - Persistence.md>)。
- [ATT&CK T1053 计划任务/作业](MITRE-ATTACK/网页转换稿/T1053.md)。
- 姊妹目录：[持久化与启动链](../../../检测响应/持久化与启动链/README.md)。
- 中文拆解：[03-持久化](导读/03-持久化：Run键、计划任务与服务配置对照.md)。

### 凭据窃取

- [PayloadsAllTheThings：Windows - Mimikatz](<PayloadsAllTheThings/Windows - Mimikatz.md>)、[Windows - Using credentials](<PayloadsAllTheThings/Windows - Using credentials.md>)、[Windows - DPAPI](<PayloadsAllTheThings/Windows - DPAPI.md>)、[Hash Cracking](<PayloadsAllTheThings/Hash Cracking.md>)、[Active Directory Attack](<PayloadsAllTheThings/Active Directory Attack.md>)。
- [PowerSploit：Install-SSP](PowerSploit/docs/Persistence/Install-SSP.md)、[Get-RegistryAutoLogon](PowerSploit/docs/Privesc/Get-RegistryAutoLogon.md)。
- [ATT&CK T1003 操作系统凭据转储](MITRE-ATTACK/网页转换稿/T1003.md)（缓解 M1015、M1040、M1043、M1041 与检测策略 DET0234）。
- 姊妹目录的原文：[mimikatz](../开源红队工具手册/mimikatz/README.md)、[Rubeus](../开源红队工具手册/Rubeus/README.md)、[Certipy](../开源红队工具手册/Certipy/README.md)、[Impacket](../开源红队工具手册/impacket/README.md)、[PowerSploit](../开源红队工具手册/PowerSploit/README.md)；Atomic 测试注释见 [凭据获取与身份攻击](../../../身份权限/凭据获取与身份攻击/README.md)。
- 中文拆解：[04-凭据窃取](导读/04-凭据窃取：LSASS、Kerberos与凭据使用文档拆解.md)。

### C2 框架与隐蔽控制通道

- [Empire README](Empire/README.md)；监听器：[总览](Empire/docs/listeners/README.md)、[HTTP](Empire/docs/listeners/http.md)、[Malleable C2](Empire/docs/listeners/malleable-c2.md)、[SMB](Empire/docs/listeners/smb.md)、[HTTP Hop](Empire/docs/listeners/http-hop.md)、[HTTP Foreign](Empire/docs/listeners/http-foreign.md)、[Port Forward Pivot](Empire/docs/listeners/port-forward-pivot.md)。
- Empire Stager：[总览](Empire/docs/stagers/README.md)、[Office Macro](Empire/docs/stagers/office-macro.md)、[C# Stagers](Empire/docs/stagers/csharp.md)、[Shellcode](Empire/docs/stagers/shellcode.md)、[multi_generate_agent](Empire/docs/stagers/multi_generate_agent.md)；[Staging 会话协商](Empire/docs/agents/staging.md)；[Bypasses](Empire/docs/settings/bypasses.md)。
- [Mythic README](Mythic/README.md) 及文档索引：[总览](Mythic/documentation-docker/content/_index.md)、[Agents](Mythic/documentation-docker/content/Agents/_index.md)、[C2 Profiles](Mythic/documentation-docker/content/C2%20Profiles/_index.md)、[Wrappers](Mythic/documentation-docker/content/Wrappers/_index.md)。
- [PayloadsAllTheThings：Cobalt Strike - Cheatsheet](<PayloadsAllTheThings/Cobalt Strike - Cheatsheet.md>)、[Reverse Shell Cheatsheet](<PayloadsAllTheThings/Reverse Shell Cheatsheet.md>)。
- [ATT&CK T1071 应用层协议](MITRE-ATTACK/网页转换稿/T1071.md)、[T1218 系统二进制代理执行](MITRE-ATTACK/网页转换稿/T1218.md)。
- 姊妹目录：[控制通道与远程任务](../../../网络流量/控制通道与远程任务/README.md)（Caldera、Sliver）。
- 中文拆解：[05-C2框架](导读/05-C2框架：Empire监听器、Stager与配置拆解.md)。

### 钓鱼与初始访问

- [Gophish README](Gophish/README.md)。
- [Empire：Office Macro](Empire/docs/stagers/office-macro.md)、[C# Stagers](Empire/docs/stagers/csharp.md)、[Stagers 总览](Empire/docs/stagers/README.md)。
- [PayloadsAllTheThings：Office - Attacks](<PayloadsAllTheThings/Office - Attacks.md>)、[Initial Access](<PayloadsAllTheThings/Initial Access.md>)、[Windows - Download and Execute](<PayloadsAllTheThings/Windows - Download and Execute.md>)、[HTML Smuggling](PayloadsAllTheThings/HTML%20Smuggling.md)、[Metasploit - Cheatsheet](<PayloadsAllTheThings/Metasploit - Cheatsheet.md>)。
- [ATT&CK T1566 钓鱼](MITRE-ATTACK/网页转换稿/T1566.md)、[T1218](MITRE-ATTACK/网页转换稿/T1218.md)。
- 姊妹目录：[初始访问与多阶段利用](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/README.md)。
- 中文拆解：[06-钓鱼与初始访问](导读/06-钓鱼与初始访问：GoPhish与Office宏及下载执行文档拆解.md)。

### 横向移动与多阶段利用

- [PayloadsAllTheThings：Active Directory Attack](<PayloadsAllTheThings/Active Directory Attack.md>)、[Windows - Using credentials](<PayloadsAllTheThings/Windows - Using credentials.md>)、[Network Pivoting Techniques](<PayloadsAllTheThings/Network Pivoting Techniques.md>)、[Windows - Privilege Escalation](<PayloadsAllTheThings/Windows - Privilege Escalation.md>)、[Network Discovery](<PayloadsAllTheThings/Network Discovery.md>)。
- [Empire：SMB 监听器](Empire/docs/listeners/smb.md)、[Port Forward Pivot](Empire/docs/listeners/port-forward-pivot.md)、[HTTP Hop](Empire/docs/listeners/http-hop.md)。
- [PowerSploit：Invoke-WmiCommand](PowerSploit/docs/CodeExecution/Invoke-WmiCommand.md)。
- [ATT&CK T1021 远程服务](MITRE-ATTACK/网页转换稿/T1021.md)、[T1053](MITRE-ATTACK/网页转换稿/T1053.md)、[T1071](MITRE-ATTACK/网页转换稿/T1071.md)。
- 姊妹目录：[Impacket 示例源码](../开源红队工具手册/impacket/README.md)、[Rubeus](../开源红队工具手册/Rubeus/README.md)、[Certipy](../开源红队工具手册/Certipy/README.md)。
- 中文拆解：[07-横向移动与多阶段利用](导读/07-横向移动：Impacket命令、隧道与ADCS文档路径拆解.md)。

## 中文导读与拆解

以下 8 篇为本库自写：从原文摘出代码、命令或配置到独立代码围栏，逐项注释输入前提、参数含义、版本条件、预期观察、检测线索与清理边界；每篇区分“来源声明”和“本库补写”。

| 文档 | 对应原文 | 主要内容 |
| --- | --- | --- |
| [01-AMSI与ETW](导读/01-AMSI与ETW：检测接口、绕过记录与观测线索.md) | [AMSI Bypass](<PayloadsAllTheThings/Windows - AMSI Bypass.md>)、AMSI/ETW 官方文档、[Empire Bypasses](Empire/docs/settings/bypasses.md) | `AmsiScanBuffer` 补丁字节、反射字段改写、脚本块日志设置、ETW 遥测缺失的判读 |
| [02-进程注入与内存驻留](导读/02-进程注入与内存驻留：Win32-API链条与PowerSploit文档拆解.md) | [sdk-api 注入 API](Microsoft-Win32-API与启动项文档/sdk-api/createremotethread.md)、[Invoke-ReflectivePEInjection](PowerSploit/docs/CodeExecution/Invoke-ReflectivePEInjection.md)、[T1055](MITRE-ATTACK/网页转换稿/T1055.md) | 跨进程写入与线程创建参数、APC 队列条件、反射加载文档的边界、Sysmon 与内存取证线索 |
| [03-持久化](导读/03-持久化：Run键、计划任务与服务配置对照.md) | [Run/RunOnce](Microsoft-Win32-API与启动项文档/SetupApi/run-and-runonce-registry-keys.md)、[Add-Persistence](PowerSploit/docs/Persistence/Add-Persistence.md)、[CreateServiceW](Microsoft-Win32-API与启动项文档/sdk-api/createservicew.md)、[Install-SSP](PowerSploit/docs/Persistence/Install-SSP.md) | 注册表启动项语义、PowerSploit 持久化对象组合、服务配置 API、SSP 注册位置与事件线索 |
| [04-凭据窃取](导读/04-凭据窃取：LSASS、Kerberos与凭据使用文档拆解.md) | [Windows - Mimikatz](<PayloadsAllTheThings/Windows - Mimikatz.md>)、[Using credentials](<PayloadsAllTheThings/Windows - Using credentials.md>)、[T1003](MITRE-ATTACK/网页转换稿/T1003.md) | WDigest 注册表开关、凭证转储与哈希传递命令、LSASS 访问检测、ATT&CK 缓解对照 |
| [05-C2框架](导读/05-C2框架：Empire监听器、Stager与配置拆解.md) | [Empire HTTP](Empire/docs/listeners/http.md)、[Malleable C2](Empire/docs/listeners/malleable-c2.md)、[Staging](Empire/docs/agents/staging.md)、[Mythic README](Mythic/README.md) | 监听器字段与默认值、Malleable 配置块与 7.0 行为、Stager 生成链、会话协商步骤与网络检测线索 |
| [06-钓鱼与初始访问](导读/06-钓鱼与初始访问：GoPhish与Office宏及下载执行文档拆解.md) | [Gophish README](Gophish/README.md)、[Office Macro](Empire/docs/stagers/office-macro.md)、[Office - Attacks](<PayloadsAllTheThings/Office - Attacks.md>)、[Download and Execute](<PayloadsAllTheThings/Windows - Download and Execute.md>) | GoPhish 初始口令与部署字段、VBA 声明与 Shellcode Runner、Empire 宏生成步骤、LOLBin 命令参数与检测 |
| [07-横向移动与多阶段利用](导读/07-横向移动：Impacket命令、隧道与ADCS文档路径拆解.md) | [Using credentials](<PayloadsAllTheThings/Windows - Using credentials.md>)、[Network Pivoting](<PayloadsAllTheThings/Network Pivoting Techniques.md>)、[Active Directory Attack](<PayloadsAllTheThings/Active Directory Attack.md>)、[T1021](MITRE-ATTACK/网页转换稿/T1021.md) | Impacket 各 exec 脚本端口对照、`netsh portproxy` 与 chisel 转发、Kerberoast 命令、远程服务检测线索 |
| [08-免杀与EDR规避](导读/08-免杀与EDR规避：脚本解释器、内核模块与防御配置拆解.md) | [UnhookingLinuxEdr](UnhookingLinuxEdr/readme.txt)、[Windows - Persistence](<PayloadsAllTheThings/Windows - Persistence.md>)、[Find-AVSignature](PowerSploit/docs/AntivirusBypass/Find-AVSignature.md)、[T1685](MITRE-ATTACK/网页转换稿/T1685.md) | 内核模块清理函数调用、Defender/ETW 注册表项、AV 签名切分的二分流程、功能开关式检测线索 |

## 未保存全文的来源

以下站点或仓库在检索中作为候选线索记录；页面没有明确允许再分发的许可，或本机未取得可核对页面，因此只登记来源与适用方向，不复制正文。详见 [来源说明](../../来源说明/红队与对抗/公开文章与工具选编.md)。

| 来源 | 地址 | 适用方向 | 处理 |
| --- | --- | --- | --- |
| ired.team Red Team Notes | <https://www.ired.team/> | AMSI/ETW、注入、持久化 | 保留所有权利，仅记链接 |
| SpecterOps Blog | <https://posts.specterops.io/> | EDR、C2、AD | 未声明开放许可，仅记链接 |
| Red Canary Blog | <https://redcanary.com/blog/> | 检测工程与 Atomic 背景 | 未声明开放许可，仅记链接 |
| Outflank Blog | <https://www.outflank.nl/blog/> | EDR 对抗研究 | 本机请求返回 403，仅记链接 |
| Elastic Security Labs | <https://www.elastic.co/security-labs> | 终端遥测与规避研究 | 未声明开放许可，仅记链接 |
| The DFIR Report | <https://thedfirreport.com/> | 入侵链复盘 | 未声明开放许可，仅记链接 |
| MDSec Blog | <https://www.mdsec.co.uk/> | 免杀与绕过 | 本机请求超时，仅记链接 |
| XPN InfoSec Blog | <https://blog.xpnsec.com/> | AMSI/ETW 研究 | 未声明开放许可，仅记链接 |
| `swisskyrepo/InternalAllTheThings` | <https://github.com/swisskyrepo/InternalAllTheThings> | 最新版内部渗透方法页 | 仓库无 LICENSE 文件，不复制正文 |
| `tkmru/awesome-edr-bypass` | <https://github.com/tkmru/awesome-edr-bypass> | EDR 绕过资料索引 | 仓库无 LICENSE 文件，不复制正文 |
| CISA Phishing Guidance | <https://www.cisa.gov/resources-tools/resources/phishing-guidance-stopping-attack-cycle-phase-one> | 钓鱼防护 | 未保存，许可未逐件核对 |

## 转换、图件与去重

- `MITRE-ATTACK/网页转换稿/` 由本库把保存的页面 HTML 转为 Markdown：表格展开为管道表（多行合并单元格留空），站内链接补为 `https://attack.mitre.org` 绝对地址，引用标注保留为链接，页首加来源与许可说明。表格布局和引用编号位置与网页不同，逐字核对请对照同目录 `原始HTML/`。
- 微软 sdk-api 原文本身就是 Markdown，正文保留上游混用的 HTML 标签和站内绝对路径；这些链接在离线时不指向本地文件，按原文保留。
- `Microsoft-Win32-API与启动项文档/` 中 `LICENSE-CC-BY-4.0.txt` 与 `LICENSE-CODE-MIT.txt` 取自 `MicrosoftDocs/sdk-api`；`MicrosoftDocs/win32` 的同名许可文件与其字节相同（SHA-256 一致）。
- Empire 的 3 张配图（`welcome.png`、`malleable_profiles.png`、`malleable_listener.png`）按原字节保存。Empire 文档提到的 `.gitbook/assets/*.gif` 与其他未选页面没有复制，相关相邻链接保留原样。
- 同一上游内容在本仓库只存一份：AMSI/ETW 官方文档见 [终端检测机制官方文档](../../../检测响应/终端检测机制官方文档/README.md)；Rubeus、Impacket、Certipy、BYOSI、PowerSploit 主 README 与模块源码见 [开源红队工具手册](../开源红队工具手册/README.md)。

## 许可与使用边界

- 各来源按各自许可分发：微软文档为 CC BY 4.0（保留署名、许可链接与改动说明；本目录未改动文档字节，ATT&CK 转换稿属本库转换），sdk-api 代码样例为 MIT；PayloadsAllTheThings、Gophish、UnhookingLinuxEdr 为 MIT；PowerSploit、Empire、Mythic 为 BSD-3-Clause；BlackArrow 为仓库 README 的 MIT 声明；MITRE ATT&CK 按 `MITRE-ATTACK/LICENSE.txt` 保留版权标注。本库不把第三方材料改为 MIT。
- 本目录的 README、8 篇导读与脚本为本库原创，采用本库 MIT 许可；导读中的引文、命令和配置来自上述上游，仍按上游许可与署名条件使用。
- 原文中的命令、脚本和配置只作阅读材料。实验前提、隔离要求、检测线索和清理步骤写在各导读的相关片段旁；导入、检索和阅读不会执行这些内容，针对真实系统运行须另行取得授权。

<!-- kb-navigation:start -->

- [BlackArrow-redteam-research/](BlackArrow-redteam-research/README.md)
- [Empire/](Empire/README.md)
- [Gophish/](Gophish/README.md)
- [MITRE-ATTACK/](MITRE-ATTACK/README.md)
- [Microsoft-Win32-API与启动项文档/](Microsoft-Win32-API与启动项文档/)
- [Mythic/](Mythic/README.md)
- [PayloadsAllTheThings/](PayloadsAllTheThings/)
- [PowerSploit/](PowerSploit/)
- [UnhookingLinuxEdr/](UnhookingLinuxEdr/)
- [导读/](导读/README.md)
- [校验清单.md](校验清单.md)

<!-- kb-navigation:end -->
