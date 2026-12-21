# 上游原文：LSASS 保护与凭据读取

本目录保存专题 [LSASS 保护与凭据读取](../README.md) 直接引用的三组上游文件：mimikatz 源码（CC BY 4.0）、`MicrosoftDocs/win32` 的 LSA 与隔离用户模式文档（CC BY 4.0，含配图）、`MicrosoftDocs/windowsserverdocs` 的 LSA 保护与 Credential Guard 相关文档（CC BY 4.0）。文件按上游相对路径原样保存，未翻译、未改写；中文拆解读在 [拆解注释/](../拆解注释/)，机制说明在 [机制与源码拆解.md](../机制与源码拆解.md)。

## 上游与许可

| 目录 | 上游地址 | 固定提交 | 提交时间 | 许可 | 许可文件 |
| --- | --- | --- | --- | --- | --- |
| `mimikatz/` | <https://github.com/gentilkiwi/mimikatz> | `7663c7cad24c964beb4e6601b7559388ac65edd4` | 2026-12-12T16:50:40+01:00 | CC BY 4.0（README「Licence」段） | 上游无 `LICENSE` 文件，见 [开源红队工具手册/mimikatz/README.md](../../../../参考资料/引用原文/开源红队工具手册/mimikatz/README.md) 第 126–127 行 |
| `MicrosoftDocs-win32/` | <https://github.com/MicrosoftDocs/win32> | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 2026-11-11T13:59:14-08:00 | CC BY 4.0 | [终端检测机制官方文档/MicrosoftDocs-win32/LICENSE](../../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/LICENSE)（与本目录同源，不重复复制） |
| `MicrosoftDocs-windowsserverdocs/` | <https://github.com/MicrosoftDocs/windowsserverdocs> | `2bba87e96cb3fca7eecb177c4a75686160c4742d` | 2026-12-18T18:33:52+00:00 | CC BY 4.0（文档）；MIT（`LICENSE-CODE`，代码样例） | 本目录 `MicrosoftDocs-windowsserverdocs/LICENSE`、`LICENSE-CODE` |

取得日期均为 2026-12-20。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)，在本目录运行 `sha256sum -c SHA256SUMS.txt` 核对。

## mimikatz 选取范围（20 个文件）

同一上游与提交的 `README.md`、`kiwi_passwords.yar`、`kuhl_m_privilege.c/.h` 与 `sekurlsa/kuhl_m_sekurlsa.c/.h` 已归档在 [开源红队工具手册/mimikatz/](../../../../参考资料/引用原文/开源红队工具手册/mimikatz/README.md)，此处不重复复制，拆解注释直接链接那一份。

| 相对路径 | 用途 |
| --- | --- |
| `mimikatz/modules/sekurlsa/kuhl_m_sekurlsa_utils.c` | 按版本选择指令模式，在 `lsasrv.dll` 与各 SSP 模块中定位 `LogonSessionList`、`LogonSessionListCount`、链表与 AVL 表头 |
| `mimikatz/modules/sekurlsa/crypto/kuhl_m_sekurlsa_nt6.c`、`nt6.h` | Vista 以后的 LSA 内存加解密：模式定位 `LsaInitializeProtectedMemory` 中的 IV 与 BCrypt 密钥句柄，3DES-CBC / AES-CFB |
| `mimikatz/modules/sekurlsa/crypto/kuhl_m_sekurlsa_nt5.c` | XP/2003 的旧式 LSA 密钥与加解密路径，用于版本差异对照 |
| `mimikatz/modules/sekurlsa/packages/kuhl_m_sekurlsa_msv1_0.c`、`.h` | `msv1_0` 包：MSV1_0 主凭据结构各版本偏移表、Primary 与 CredentialKeys 枚举 |
| `mimikatz/modules/sekurlsa/packages/kuhl_m_sekurlsa_wdigest.c`、`.h` | `wdigest` 包：`LogSessList` 定位与明文口令读取 |
| `mimikatz/modules/sekurlsa/packages/kuhl_m_sekurlsa_dpapi.c` | `dpapi` 包：`dpapisrv.dll` 中 MasterKey 缓存链表 |
| `mimikatz/modules/sekurlsa/packages/kuhl_m_sekurlsa_tspkg.c` | `tspkg` 包：`TSGlobalCredTable` 与 AVL 表查找 |
| `mimikatz/modules/sekurlsa/packages/kuhl_m_sekurlsa_ssp.c` | `ssp` 包：`msv1_0.dll` 中的 SSP 凭据链表 |
| `mimikatz/modules/sekurlsa/packages/kuhl_m_sekurlsa_livessp.c` | `livessp` 包：LiveSSP 凭据链表（Windows 8 起有效） |
| `mimikatz/modules/sekurlsa/packages/kuhl_m_sekurlsa_cloudap.c` | `cloudap` 包：CloudAP 缓存、PRT 与派生密钥（1909 起） |
| `mimikatz/modules/sekurlsa/packages/kuhl_m_sekurlsa_credman.c` | `credman` 包：lsasrv 中 Credential Manager 链表 |
| `mimikatz/modules/sekurlsa/packages/kuhl_m_sekurlsa_kerberos.c` | `kerberos` 包：Kerberos 凭据、票据与加密密钥枚举 |
| `mimikatz/modules/sekurlsa/kuhl_m_sekurlsa_sk.c` | `bootkey`：从 minidump 的 SecureKernel stream（`0x1337`）取候选密钥并解密 LSAISO blob |
| `mimikatz/modules/kuhl_m_lsadump.c` | `lsadump::secrets` / `cache` / `lsa`：从 SECURITY/SYSTEM 配置单元或 LSA 接口读取 LSA 机密 |
| `modules/kull_m_memory.c` | 统一内存抽象：`ReadProcessMemory`、minidump、内核驱动三条读路径 |
| `modules/kull_m_process.c` | 进程与模块枚举：PEB 遍历、minidump `ModuleListStream`、`VirtualQueryEx` |
| `modules/kull_m_minidump.c` | 用 DbgHelp 打开 minidump 并读取各 stream |

未归档：mimikatz 其余模块、`mimidrv` 驱动与 `lib/` 静态库、Visual Studio 工程文件、任何可执行文件或转储样本。

## MicrosoftDocs-win32 选取范围（24 个文件）

| 相对路径 | 用途 |
| --- | --- |
| `desktop-src/SecAuthN/lsa-authentication.md`、`lsa-authentication-model.md`、`lsa-logon-sessions.md`、`lsa-user-logon-authentication.md` | LSA 认证模型与登录会话（LUID、引用计数） |
| `desktop-src/SecAuthN/lsa-mode-versus-user-mode.md`、`lsa-mode-initialization.md` 及 `images/lsamode1.png`、`lsamode2.png` | SSP/AP 以 LSA 模式加载进 LSASS 的初始化顺序与 `SECPKG_FUNCTION_TABLE` |
| `desktop-src/SecAuthN/interactive-authentication.md`、`noninteractive-authentication.md` 及 `images/lsaint3.png`、`lsasspi2.png` | 交互式与非交互式认证中的 LSA、SSP 关系 |
| `desktop-src/SecAuthN/authentication-packages.md`、`authentication-packages-provided-by-microsoft.md`、`msv1-0-authentication-package.md`（`images/lsaint4.png`）、`kerberos-ssp-ap.md` | 认证包与 MSV1_0、Kerberos 的职责 |
| `desktop-src/SecAuthN/credential-security-support-provider.md` | CredSSP 与凭据委派 |
| `desktop-src/ProcThread/isolated-user-mode--ium--processes.md` 及 `images/uim-architecture.png`、`lsass-trustlet-design.png` | VSM/VTL、Trustlet、`LSAISO.exe` 与 LSASS 的 RPC 通信 |
| `desktop-src/ProcThread/process-security-and-access-rights.md` | 进程访问掩码常量 |
| `desktop-src/w8cookbook/third-party-security-support-providers-with-credential-guard.md` | Credential Guard 对第三方 SSP 取哈希的限制 |
| `desktop-src/Debug/minidump-files.md` | 用户态 minidump 结构与 stream 概览 |

未归档：`desktop-src` 其余目录、`toc.yml`、构建配置与其他配图。

## MicrosoftDocs-windowsserverdocs 选取范围（6 个文件）

| 相对路径 | 用途 |
| --- | --- |
| `LICENSE`、`LICENSE-CODE` | 上游许可全文 |
| `WindowsServerDocs/security/credentials-protection-and-management/configuring-additional-lsa-protection.md` | 新增 LSA 保护（RunAsPPL）的注册表、组策略、Intune CSP、审计模式、事件与卸载方式 |
| `WindowsServerDocs/security/credentials-protection-and-management/credentials-protection-and-management.md` | LSA 保护、Protected Users、认证策略与 silo 的定位 |
| `WindowsServerDocs/security/credentials-protection-and-management/protected-users-security-group.md` | Protected Users 组对凭据暴露的限制 |
| `WindowsServerDocs/identity/ad-ds/manage/delegated-managed-service-accounts/credential-guard-protected-machine-accounts.md` | Credential Guard 对计算机账户（机器账户）密码的保护 |

未归档：该仓库其余文档与重定向清单。

## Credential Guard 页面说明

Microsoft Learn 的 Credential Guard 概览、工作原理与配置页面的「编辑」链接指向 `MicrosoftDocs/windows-docs-pr` 与 `MicrosoftDocs/windows-itpro-docs`（`public` 分支），2026-12-20 访问时前者不公开、后者返回 404，无法固定提交后按原字节归档。本专题只登记链接，并在机制长文里用上表已归档的 win32 与 windowsserverdocs 文档支撑 VBS、`LSAISO.exe` 与默认开启条件等事实：

- 概览：<https://learn.microsoft.com/en-us/windows/security/identity-protection/credential-guard/>
- 工作原理：<https://learn.microsoft.com/en-us/windows/security/identity-protection/credential-guard/how-it-works>
- 配置：<https://learn.microsoft.com/en-us/windows/security/identity-protection/credential-guard/configure>

## 状态

只做静态阅读、逐文件哈希与文本比对，未编译、未运行 mimikatz 或其中的命令，未在 Windows 上开启 LSA 保护或 Credential Guard 做实测。
