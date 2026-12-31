# Windows 主机自动化枚举与提权脚本（R-KALI-192）

- 服务：Windows 主机本地枚举与提权 ｜ 端口：— ｜ 动作：运行 Seatbelt、winPEAS、PowerUp、SharpUp 收集主机、权限与提权线索 ｜ 工具：`Seatbelt.exe`、`winPEASx64.exe`、`PowerUp.ps1`、`SharpUp.exe` ｜ 适用系统与版本：Windows 10/11 + PowerShell 5.1/7；Seatbelt v1.2.1（源码提交 `392171df`）、PEASS `20261231-ef747286`、PowerSploit `d943001a`、SharpUp `8a757917` ｜ 前提：仅限书面授权与隔离 Windows 靶场；脚本/二进制从上游固定版本获取并核对哈希；低权限运行结果受完整性级别与组权限限制；输出含主机信息与凭据线索，按敏感数据保护 ｜ 占位符：`<TOOLS_DIR>`、`<OUT>`、`<OUTFILE>`、`<COMPUTER>`、`<URL>` ｜ 证据状态：文档核对

## Seatbelt

`Seatbelt.exe -group=all -full -outputfile="<OUT>\seatbelt.json" -q`
条件：需要一次跑完主机安全枚举并保留结构化结果时使用；`-full` 关闭默认过滤，耗时会明显增加。
作用：Seatbelt v1.2.1 按 `-group=all` 执行全部检查，`-full` 返回未过滤结果，`-outputfile` 以 `.json` 结尾时输出 JSON；`-q` 静默模式减少控制台输出；输出含用户、服务、计划任务、防火墙、凭据线索等敏感信息。
`Seatbelt.exe -group=system -outputfile="<OUT>\system.txt"`
条件：只需要系统级检查（OS、补丁、服务、驱动、网络配置等）时使用；文本输出便于人工阅读。
作用：`-group=system` 运行 system 组命令，`-outputfile` 以 `.txt` 结尾输出文本；另有 `-group=user`、`-group=misc`、`-group=slack`、`-group=chromium`、`-group=remote` 可选。
`Seatbelt.exe -group=user -q -outputfile="<OUT>\user.json"`
条件：需要用户级枚举（凭据、浏览器、DPAPI、最近文件等）且希望机器可读时使用；敏感数据最多，测试后优先清理。
作用：`-group=user` 执行用户范围检查，`-outputfile` 为 `.json` 时结构化输出；`-computername=<COMPUTER>` 可远程枚举（需 `-username`/`-password` 与相应权限），`-group=all -AuditPolicies` 可排除指定检查。

## winPEAS

`.\winPEASx64.exe notcolor domain > <OUTFILE>`
条件：需要按架构运行 winPEAS 并把结果保存到指定文件时使用；`domain` 额外枚举域信息，`notcolor` 去除 ANSI 颜色。
作用：winPEAS 无参数会跑除 LOLBAS/WSL linpeas 外的全部检查；位置参数 `systeminfo`、`userinfo`、`domain` 可只跑对应项；`log` 会把输出写到当前目录 `out.txt`，用重定向可自行指定 `<OUTFILE>`。
`.\winPEASx64.exe systeminfo userinfo`
条件：需要快速查看系统与用户信息、减少全量检查噪声时使用；`winPEASx86.exe` 用于 32 位，`winPEASany_ofs.exe` 为内存加载变体。
作用：只执行 `systeminfo` 与 `userinfo` 检查；`wait` 在每个测试间等待输入，`debug` 输出调试信息；`-vulnpackages` 会把已安装包名/版本发送到 HackTricks 在线查询，`-linpeas=<URL>` 会调用 WSL 中的 linpeas.sh。

## PowerUp

`powershell -NoProfile -ExecutionPolicy Bypass -Command ". <TOOLS_DIR>\PowerUp.ps1; Invoke-AllChecks"`
条件：需要在当前 PowerShell 会话加载 PowerUp 并执行全部检查时使用；`-File` 只运行脚本定义函数后退出，必须用点号加载或 `Import-Module`。
作用：点号（`.`）在当前作用域加载 `PowerUp.ps1`，`Invoke-AllChecks` 运行服务、路径、注册表、令牌等检查并给出可利用项与建议；新版本中该函数也以 `Invoke-PrivescAudit` 名称提供。
`powershell -NoProfile -ExecutionPolicy Bypass -Command ". <TOOLS_DIR>\PowerUp.ps1; Invoke-PrivescAudit -HTMLReport"`
条件：需要生成可离线阅读的 HTML 报告时使用；报告包含主机与账户信息，按敏感材料保存。
作用：`Invoke-PrivescAudit -HTMLReport` 生成 `COMPUTER.username.html` 报告；`-ExecutionPolicy Bypass` 只影响当前进程，不修改系统策略；模块安装方式为把 Privesc 目录放入 `$Env:PSModulePath` 后 `Import-Module Privesc`。

## SharpUp

`SharpUp.exe audit`
条件：需要在当前完整性级别/组权限之外强制运行全部漏洞检查时使用；SharpUp 不发布官方二进制，需自行按 .NET 3.5 编译。
作用：`audit` 忽略高完整性/本地管理员组限制，运行全部检查（AlwaysInstallElevated、GPP、可修改服务/注册表、DLL 劫持、UnquotedServicePath、TokenPrivileges 等）；输出为控制台文本。
`SharpUp.exe audit ModifiableServices UnquotedServicePath`
条件：只需要复核特定检查项时使用；检查名必须与 README 列表一致。
作用：`audit` 后的每个参数作为单独检查运行；支持的检查包括 `AlwaysInstallElevated`、`CachedGPPPassword`、`DomainGPPPassword`、`HijackablePaths`、`McAfeeSitelistFiles`、`ModifiableScheduledTask`、`ModifiableServiceBinaries`、`ModifiableServiceRegistryKeys`、`ModifiableServices`、`ProcessDLLHijack`、`RegistryAutoLogons`、`RegistryAutoruns`、`TokenPrivileges`、`UnattendedInstallFiles`、`UnquotedServicePath`。

## 预期输出与失败分支

- Seatbelt 需要 .NET 运行时，源码需自行编译；`-group=all -full` 耗时长且噪声大，`-q` 只减少控制台输出不减少检查；`.json` 扩展名决定结构化输出，写错扩展名会得到文本；远程模式需要目标凭据与防火墙允许。
- winPEAS 二进制必须匹配架构（x64/x86/any），否则报 `BadImageFormatException` 或无法启动；`notcolor` 只影响颜色；`-vulnpackages` 会把包清单外发，`-linpeas` 需要 WSL 与可访问 URL；杀软/AMSI 可能拦截未混淆二进制。
- PowerUp 用 `-File` 运行时只定义函数不执行检查，必须点号加载或 `Import-Module Privesc` 后调用；`Invoke-AllChecks` 与 `Invoke-PrivescAudit` 在新版中并存，脚本执行策略与 PowerShell 版本会影响加载。
- SharpUp 没有官方 release 二进制，需按 .NET 3.5 编译；`audit` 不等于“必然提权”，输出的是配置缺陷候选；检查名拼写错误会被忽略或报错，按 README 列表核对。
- 所有工具输出都含账户、服务路径、网络与凭据线索；测试结束删除 `<OUT>`/`<OUTFILE>` 与工具副本，报告中只保留脱敏片段，不删除系统审计日志。
- 低权限/Medium 完整性下部分检查会失败或返回空结果，不能把空结果当成“无缺陷”；需要以高完整性会话复测并记录差异。

## 对应检测观测

- 进程与命令行：`Seatbelt.exe -group=all`、`winPEASx64.exe`、`powershell ... PowerUp.ps1`、`SharpUp.exe audit` 会进入 4688/Sysmon 1、PowerShell 4104 与 AMSI 遥测；命令行参数（`-outputfile`、`-group`、`notcolor`）是直接特征。
- 文件与网络：工具落地、`out.txt`/`.json`/`.html` 报告写入对应 Sysmon 11 与文件访问遥测；`-vulnpackages`/远程 Seatbelt/`-linpeas` 会产生外部或目标网络连接。
- 行为关联：大量 WMI/注册表/服务查询、进程与令牌枚举、浏览器/DPAPI 文件读取在 EDR 中形成主机调查链；结合用户、完整性与时间窗判断是否为授权演练。
- ATT&CK：系统信息发现对应 T1082（System Information Discovery），文件与目录发现对应 T1083（File and Directory Discovery）。检测规则入口见 [Windows审计证据](../../../../检测响应/Windows审计证据/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；本卡证据状态为 `文档核对`，未在真实主机运行工具或编译二进制。
- Seatbelt：库内 v1.2.1 README（`知识库/Windows/Windows端点攻防/Windows枚举/上游原文/Seatbelt/README.md`），上游提交 `392171df`（2025-01-10），BSD-3-Clause；按 `-group`/`-full`/`-outputfile`/`-q`/`-computername` 用法核对，仓库无 GitHub release。
- winPEAS：PEASS-ng release `20261231-ef747286`（2026-12-31，提交 `924fd78028`），GPL-2.0-or-later；按 `winPEAS/winPEASexe/README.md` 的位置参数与 `-vulnpackages`/`-linpeas` 说明核对。
- PowerUp：PowerSploit 提交 `d943001a`（2020-08-17），BSD-3-Clause；按 `Privesc/README.md` 与 `PowerUp.ps1` 的点号加载/`Invoke-AllChecks`/`Invoke-PrivescAudit` 用法核对。
- SharpUp：GhostPack/SharpUp 提交 `8a757917`（2023-10-16），BSD-3-Clause；按 README 的 `audit` 与检查清单核对，官方不发布二进制。
- 取得 2027-01-01 UTC；适用条件：授权 Windows 靶场，其他版本的参数、检查组与输出需按本机 `-h`/README 复核。
