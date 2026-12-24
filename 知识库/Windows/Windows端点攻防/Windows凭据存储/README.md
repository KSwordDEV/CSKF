# Windows 凭据存储入口：Credential Manager、DPAPI 与服务账户凭据（R-AUDIT-31）

对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 第 89 行，补齐凭据管理器条目与 DPAPI 保护范围、机器/用户主密钥、服务账户与 LSA 存储、提取前提与审计。上游公开实现原文归档在 [上游原文/README.md](上游原文/README.md)，逐文件哈希见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

证据状态：**静态摘录**。只对照固定提交的 SharpDPAPI 源码摘录存储路径、主密钥来源与权限前提；未编译、未运行代码，未对任何主机执行凭据枚举、解密或 LSA 读取。本文不提供针对真实第三方的凭据提取步骤，仅用于自建靶场机制核对与审计设计。

## 1. 保护范围与入口总览

| 存储入口 | 保护方式 | 主要路径/接口线索 | 解密前提（静态口径） |
| --- | --- | --- | --- |
| Credential Manager（凭据管理器） | DPAPI 用户主密钥或机器主密钥加密的 `Credentials` 文件 | `AppData\Local|Roaming\Microsoft\Credentials\`；系统级位于 `System32\config\systemprofile` 与 `ServiceProfiles\*` | 对应用户上下文或其主密钥；系统级需 SYSTEM 及机器主密钥 |
| Windows Vault（凭据保管库） | `Policy.vpol` 中 AES 128/256 密钥，策略文件本身由 DPAPI 保护 | `AppData\Local|Roaming\Microsoft\Vault\` | 先解出用户/机器主密钥，再解 `Policy.vpol`，最后读 `.vcrd` |
| DPAPI 用户主密钥 | 由用户登录凭据（口令/NTLM 等）或域 DPAPI 备份密钥派生 | `%APPDATA%\Microsoft\Protect\<SID>\<GUID>` | 用户登录凭据、域 DPAPI 备份密钥（`/pvk`），或已恢复的明文主密钥 |
| DPAPI 机器主密钥 | 由 LSA `DPAPI_SYSTEM` 秘密派生 | `%SystemRoot%\System32\Microsoft\Protect\` | SYSTEM 权限读取 LSA `DPAPI_SYSTEM`；域备份密钥 via MS-BKUP 为另一条前提 |
| 服务账户凭据 | 与对应服务配置文件/虚拟账户 SID 绑定，落在用户或系统 Profile 的 `Credentials`/`Vault` 路径 | `ServiceProfiles\LocalService`、`ServiceProfiles\NetworkService`、`System32\config\systemprofile` | 服务账户上下文或 SYSTEM 权限 + 对应主密钥 |

## 2. 机制与材料拆解

### 2.1 凭据管理器条目与 Credential Manager 文件

上游 [Triage.cs](上游原文/SharpDPAPI/SharpDPAPI/lib/Triage.cs) 第 379–389 行列出用户凭据目录：

> `var credentialFilePaths = new string[]`
> `{`
> `    $"{dir}\\AppData\\Local\\Microsoft\\Credentials\\",`
> `    $"{dir}\\AppData\\Roaming\\Microsoft\\Credentials\\"`
> `};`
> `...`
> `TriageCredFolder(path, MasterKeys);`

第 395–407 行给出当前用户分支，同样以 `USERPROFILE` 下 `AppData\Local\Microsoft\Credentials\` 与 `AppData\Roaming\Microsoft\Credentials\` 为入口。上层命令 [Credentials.cs](上游原文/SharpDPAPI/SharpDPAPI/Commands/Credentials.cs) 第 12–15 行写明 `Action: User DPAPI Credential Triage`，第 37–52 行列出主密钥来源分支：`/pvk`（域备份密钥）、`/mkfile`（主密钥文件）、`/password`、`/ntlm`、`/credkey`；这些参数只说明解密需要的材料类型，不作为在真实主机上执行提取的操作指引。

### 2.2 用户主密钥与域备份密钥前提

上游 [Masterkeys.cs](上游原文/SharpDPAPI/SharpDPAPI/Commands/Masterkeys.cs) 第 14–30 行：

> `public static string CommandName => "masterkeys";`
> `...`
> `Console.WriteLine("\r\n[*] Action: User DPAPI Masterkey File Triage\r\n");`
> `byte[] backupKeyBytes = null;`
> `string password = ""; string ntlm = ""; string credkey = "";`
> `bool rpc = false; // true to use RPC MS-BKUP for retrieval`

`Triage.cs` 第 148–155 行定位用户主密钥目录：

> `var userDPAPIBasePath = $"{dir}\\AppData\\Roaming\\Microsoft\\Protect\\";`
> `if (!Directory.Exists(userDPAPIBasePath)) continue;`
> `var directories = Directory.GetDirectories(userDPAPIBasePath);`

目录按用户 SID 分组，其下 `<GUID>` 文件即主密钥条目；只有取得对应用户的登录材料或域 DPAPI 备份密钥才能解出用于 `Credentials`/`Vault` 的明文主密钥。

### 2.3 机器主密钥与 LSA `DPAPI_SYSTEM`

上游 [Machinemasterkeys.cs](上游原文/SharpDPAPI/SharpDPAPI/Commands/Machinemasterkeys.cs) 第 12–20 行：

> `Console.WriteLine("\r\n[*] Action: Machine DPAPI Masterkey File Triage\r\n");`
> `Dictionary<string, string> mappings = Triage.TriageSystemMasterKeys(false);`

`Triage.cs` 第 270–285 行给出机器主密钥目录与 LSA 秘密的调用关系：

> `// get the system and user DPAPI backup keys, showing the machine DPAPI keys`
> `var keys = LSADump.GetDPAPIKeys(true);`
> `Helpers.GetSystem();`
> `var systemFolder = $"{Environment.GetEnvironmentVariable("SystemDrive")}\\Windows\\System32\\Microsoft\\Protect\\";`

上游 [LSADump.cs](上游原文/SharpDPAPI/SharpDPAPI/lib/LSADump.cs) 第 16–32 行说明 `DPAPI_SYSTEM` 的拆分与权限前提：

> `// retrieves the "DPAPI_SYSTEM" LSA secret wuth the GetLSASecret() function,`
> `//  returning a list of @(machineDPAPI, userDPAPI)`
> `byte[] dpapiKeyFull = GetLSASecret("DPAPI_SYSTEM");`
> `byte[] dpapiKeyMachine = new byte[20]; byte[] dpapiKeyUser = new byte[20];`
> `Array.Copy(dpapiKeyFull, 0, dpapiKeyMachine, 0, 20);`
> `Array.Copy(dpapiKeyFull, 20, dpapiKeyUser, 0, 20);`

`GetLSASecret()`（同文件第 43–50 行）注释明确写明 `// elevates to SYSTEM, retrieves the LSA decryption key (GetLSAKey())`。因此机器主密钥的提取前提是 SYSTEM 级权限，属于高权限宿主告警面；Credential Guard / LSA Protection 对 LSA 秘密读取的阻断效果按现场版本「写卡时核对」。

### 2.4 Windows Vault 与 `.vcrd` 凭据

上游 [Vaults.cs](上游原文/SharpDPAPI/SharpDPAPI/Commands/Vaults.cs) 第 12–15 行：`Action: User DPAPI Vault Triage`，同样接收 `{GUID}:SHA1` 主密钥映射与 `/pvk`、`/mkfile`、`/password`、`/ntlm`、`/credkey` 来源。`Triage.cs` 第 564–598 行给出 Vault 解密链：

> `// takes a Vault folder, extracts the AES 128/256 keys from Policy.vpol, and uses these`
> `//  to decrypt any .vcrd vault credentials`
> `var policyFilePath = $"{folder}\\Policy.vpol";`
> `var keys = Dpapi.DescribeVaultPolicy(policyBytes, MasterKeys);`
> `if (!fileName.EndsWith("vcrd")) continue;`
> `Dpapi.DescribeVaultCred(vaultCredBytes, keys);`

即 Vault 并非直接由 DPAPI 主密钥加密每条凭据，而是先解 `Policy.vpol` 取得 AES 密钥，再用该密钥解 `.vcrd` 文件；审计时应同时关注 `Policy.vpol` 与 `.vcrd` 的访问行为。

### 2.5 服务账户与系统 Profile 存储

上游 [Triage.cs](上游原文/SharpDPAPI/SharpDPAPI/lib/Triage.cs) 第 496–509 行列出高完整性上下文下的系统凭据路径：

> `if (Helpers.IsHighIntegrity())`
> `{`
> `    // all the SYSTEM Credential file locations`
> `    $"{SystemRoot}\\System32\\config\\systemprofile\\AppData\\Local\\Microsoft\\Credentials",`
> `    $"{SystemRoot}\\ServiceProfiles\\LocalService\\AppData\\Local\\Microsoft\\Credentials",`
> `    $"{SystemRoot}\\ServiceProfiles\\NetworkService\\AppData\\Roaming\\Microsoft\\Credentials"`
> `}`

第 525–540 行给出对应的 SYSTEM Vault 路径。服务账户凭据因此可能落在 `LocalService`、`NetworkService` 与 `systemprofile` 的 `Credentials`/`Vault` 目录，而不是仅在交互用户 Profile 下；组托管服务账户（gMSA）与虚拟账户的密钥分发机制不同，具体边界「写卡时核对」。

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 批量读取 `Protect/<SID>` 主密钥或 `Credentials`/`Vault` 目录 | Sysmon EID 11（FileCreate，若落盘副本）、文件访问审计（4663/4656，需先开启对象访问审计）；进程 `Image`/`CommandLine`/`User` 关联 | 备份软件、终端管理与凭据轮换服务会批量访问凭据目录；按进程签名与账号基线白名单 | 写卡时核对 |
| 高完整性进程读取 LSA `DPAPI_SYSTEM` 或调用 `GetLSAKey` | Windows Security 4656/4663（LSA 秘密对象访问，需配置）、Sysmon EID 10（ProcessAccess 到 `lsass.exe`）、`Microsoft-Windows-LSA` 事件；Credential Guard/LSA Protection 相关拦截事件 | 域控复制、备份与 LSASS 合法诊断工具可能产生 4656/10；须核对调用进程与父进程 | 写卡时核对 |
| 非登录会话触发的用户主密钥解密 | 进程所属用户 SID 与 `Protect/<SID>` 目录 SID 不一致；远程 `admin$`/C$ 访问（SharpDPAPI `/server` 分支）对应 5140/5145 共享访问事件 | 域管理员远程运维与终端支持工具同样产生 C$/IPC$ 访问；按源主机与时段基线收敛 | 写卡时核对 |
| 服务 Profile 下凭据条目异常新增/修改 | `ServiceProfiles\LocalService|NetworkService` 与 `systemprofile` 下 `Credentials`/`Vault` 文件的创建、修改时间与进程归因 | 服务安装与凭据轮换会写入相应目录；须与变更单核对 | 写卡时核对 |

核对清单（仅在授权隔离靶场或自有资产审计中使用）：

- [ ] 确认已开启对象访问审计（4663/4656、5140/5145）与 Sysmon EID 10/11，并核对 `lsass.exe` 访问白名单。
- [ ] 盘点 `Credentials`、`Vault`、`Protect` 与 `ServiceProfiles` 路径的文件清单及所属 SID，识别异常新增条目。
- [ ] 核对域 DPAPI 备份密钥的保管账号与访问审计，确认无普通账号具备读取权限。
- [ ] 核对 Credential Guard / LSA Protection 启用状态与版本前提（写卡时核对）。
- [ ] 审计输出中禁止记录真实凭据、主密钥哈希或令牌，仅保留路径、SID、进程与事件字段。

## 4. 来源与许可

- 来源项目：`ghostpack/SharpDPAPI`，<https://github.com/ghostpack/SharpDPAPI>，固定提交 `4428263fe85bb1fde1640b6208d11dff6db4fb55`；取得时间 2026-12-24；许可 BSD-3-Clause（`LICENSE`，Copyright (c) 2018, Will Schroeder）；库内原文 [上游原文/SharpDPAPI/](上游原文/SharpDPAPI/)。
- 许可边界：BSD-3-Clause 非 MIT，**独立归档，不并入自写 MIT 内容**；原文许可与版权声明原样保留，本文中文补写为项目原创、采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- 适用条件：仅用于理解 Windows 凭据存储机制、权限前提与审计字段；不用于真实第三方凭据提取；LSA 保护、Credential Guard 与 gMSA 的具体版本行为「写卡时核对」。
- 证据状态：**静态摘录**（无编译、运行或实机凭据读取输出）。
