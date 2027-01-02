# 身份命令卡（R-IDN / R-CRD / R-MS）

本目录收录 RED-HANDOFF「十一、命令卡：身份、目录与协议认证」（R-IDN-*）中已交付的命令卡。条目按卡片标注为 `靶场实测` 或 `文档核对`：前者在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场（DNS/LDAP/SMB/SNMP 与 OIDC/SAML/会话模拟服务，以及本地 MIT Kerberos KDC）或 Windows 本机环境上运行；后者以工具帮助、官方文档与本机非域/缺模块失败分支核对，未对真实域控或外部目录执行。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-IDN-02 | [域控发现.md](域控发现.md) | `_ldap._tcp` SRV、端口复核、根 DSE `namingContexts` | 靶场实测 |
| R-IDN-03 | [Kerberos基础.md](Kerberos基础.md) | `kinit`/`klist`/`kvno`/`kdestroy`、keytab 与 ccache、无缓存/错误 realm 分支 | 靶场实测；时钟偏差分支文档核对 |
| R-IDN-04 | [票据申请与转换.md](票据申请与转换.md) | Impacket getTGT/getST、ccache 与 KIRBI 互转、本地 MIT KDC 兼容性失败分支 | 靶场实测（隔离 KDC） |
| R-IDN-05 | [Kerberoast与ASREP.md](Kerberoast与ASREP.md) | GetNPUsers AS-REP、GetUserSPNs TGS 请求、Hashcat 模式选择与无后端限制 | 靶场实测；LDAP/Kerberoast 与破解分支文档核对 |
| R-IDN-06 | [委派查询.md](委派查询.md) | 非约束/约束/RBCD 属性、`impacket-findDelegation`、PowerShell 与 ldapsearch 位筛选 | 文档核对 |
| R-IDN-07 | [NTLM中继条件.md](NTLM中继条件.md) | `nxc`/nmap 签名措辞差异、空会话、共享可写性与 Responder 检查项 | 靶场实测；Responder/ntlmrelayx 为文档核对 |
| [Responder.md](Responder.md) | `-I`/`-A`/`-w`/`-P`/`-d` 监听与日志校验；`--lm`、`--disable-ess` 降级、`-F`/`-Q`/`-E` 开关与 `-r`/`-wrf`/`--disable-essential-tools` 勘误 | 文档核对 |
| R-IDN-09 | [ntlmrelayx.md](ntlmrelayx.md) | SMB/LDAP 中继、命令执行、SOCKS/交互模式、目标列表与签名前提 | 文档核对 |
| R-IDN-08 | [Responder.md](Responder.md) | 被动分析、LLMNR/NBT-NS/WPAD/DHCP 监听、日志定位与 Hashcat 5600/5500 | 文档核对（帮助与格式核对） |
| R-IDN-09 | [ntlmrelayx.md](ntlmrelayx.md) | SMB/LDAP 中继、命令执行、SOCKS/交互模式；RBCD 委派、LAPS、Shadow Credentials 与 WPAD 代理认证（R-KALI-173 补写） | 文档核对 |
| R-IDN-10 | [certipy.md](certipy.md) | `certipy-ad find/req/auth/ca/shadow`、ESC 线索、PFX 认证与清理 | 文档核对 |
| R-IDN-11 | [域账户与SPN.md](域账户与SPN.md) | PowerShell/Impacket/ldapsearch/nxc 用户与 SPN 查询；PowerView 域/用户/计算机/DC 枚举与 `impacket-samrdump`（R-KALI-177 补写） | 文档核对（非域失败分支实测）；文档核对（R-KALI-177 补写） |
| R-IDN-10 | [certipy.md](certipy.md) | `certipy-ad find/req/auth/ca/shadow/relay/account`、Certify 2.0.0 `enum-templates`/`request`、ESC 线索、PFX 认证与清理（R-KALI-182 补写） | 文档核对；文档核对（R-KALI-182 补写） |
| R-IDN-11 | [域账户与SPN.md](域账户与SPN.md) | PowerShell/Impacket/ldapsearch/nxc 用户与 SPN 查询、非域失败分支 | 文档核对（非域失败分支实测） |
| R-IDN-12 | [组成员枚举.md](组成员枚举.md) | 组列表、递归成员、`net group`、LDAP 匹配规则与权限映射 | 文档核对 |
| R-IDN-13 | [GPO与SYSVOL.md](GPO与SYSVOL.md) | `Get-GPO`/`gpresult`、`gPLink`、SYSVOL ACL 与 cpassword；`gpp-decrypt`/`Get-GPPPassword`/`nxc gpp_password` 解密（R-KALI-184 补写） | 文档核对；文档核对（R-KALI-184 补写） |
| R-IDN-11 | [域账户与SPN.md](域账户与SPN.md) | PowerShell/Impacket/ldapsearch/nxc 用户与 SPN 查询、非域失败分支 | 文档核对（非域失败分支实测） |
| R-IDN-12 | [组成员枚举.md](组成员枚举.md) | 组列表、递归成员、`net group`、LDAP 匹配规则与权限映射；PowerView 组递归/用户组反查/本地管理员可达性（R-KALI-179 补写） | 文档核对；文档核对（R-KALI-179 补写） |
| R-IDN-13 | [GPO与SYSVOL.md](GPO与SYSVOL.md) | `Get-GPO`/`gpresult`、`gPLink`、SYSVOL ACL 与 cpassword 检查 | 文档核对 |
| R-IDN-14 | [域信任.md](域信任.md) | `Get-ADTrust`、trustedDomain 属性、`nltest`、域 SID 与信任方向；PowerView 域/林信任枚举与递归映射（R-KALI-180 补写） | 文档核对；文档核对（R-KALI-180 补写） |
| R-IDN-15 | [DCSync.md](DCSync.md) | 复制权限核对、`secretsdump -just-dc`、Kerberos/哈希认证与 4662 检测 | 文档核对 |
| R-IDN-16 | [RBCD.md](RBCD.md) | `ms-DS-MachineAccountQuota`、addcomputer、rbcd 读写/清理与 getST | 文档核对 |
| R-IDN-17 | [ShadowCredentials.md](ShadowCredentials.md) | `msDS-KeyCredentialLink` 基线、`shadow auto`、PFX 认证与清理 | 文档核对 |
| R-IDN-18 | [令牌模拟.md](令牌模拟.md) | `runas /netonly`、`whoami /priv`、Mimikatz 令牌、`klist` 与 `kerberos::list/ptt/purge`、`sekurlsa::tickets`（R-KALI-187 补写） | 文档核对；文档核对（R-KALI-187 补写） |
| R-IDN-19 | [哈希传递.md](哈希传递.md) | nxc SMB/WinRM/LDAP/MSSQL、Impacket 与 FreeRDP Restricted Admin | 文档核对 |
| R-IDN-20 | [OIDC配置检查.md](OIDC配置检查.md) | OIDC discovery、JWKS 字段、授权跳转与 invalid_grant/state/redirect_uri 分支 | 靶场实测 |
| R-IDN-21 | [SAML解析.md](SAML解析.md) | 元数据 EntityID/NameIDFormat/SSO 地址、证书、断言字段与有效期 | 靶场实测 |
| R-IDN-22 | [会话检查.md](会话检查.md) | Cookie 属性、固定会话、登出后失效与 Cookie 复用检查 | 靶场实测 |
| R-IDN-23 | [Linux认证配置.md](Linux认证配置.md) | `passwd -S`/`chage`、shadow 权限、PAM 堆栈、faillock、SSSD 与 `sshd -T/-t` | 靶场实测 |
| R-IDN-24 | [身份日志读取.md](身份日志读取.md) | 4624/4625/4768/4769/4776/5136 的 wevtutil/Get-WinEvent 读取与字段关联 | 文档核对（非提权拒绝分支实测） |
| R-KALI-175 | [LDAP目录全量转储.md](LDAP目录全量转储.md) | ldapdomaindump 全量导出、impacket-GetADUsers 用户列表、nxc ldap `--users`/`--users-export` 与失败边界 | 文档核对 |
| R-KALI-176 | [AD DNS记录枚举与修改.md](AD DNS记录枚举与修改.md) | adidnsdump 区域/记录枚举、`dnstool` 查询/新增/修改 A 记录与失败边界 | 文档核对 |
| R-KALI-183 | [证书身份提权与PassTheCert.md](证书身份提权与PassTheCert.md) | PassTheCert C#/Python 与 `certipy-ad auth -ldap-shell` 的 Schannel 证书认证、提权与恢复、RBCD、加机器账户及证书映射失败边界 | 文档核对 |
| R-KALI-181 | [子域信任提升到父域.md](子域信任提升到父域.md) | `impacket-getST` 跨域 referral TGT、`impacket-raiseChild` ExtraSids 金色票据、`-targetRID`/`-target-exec` 与信任边界 | 文档核对 |

## 相关

- LDAP 查询命令卡：[LDAP查询.md](../../../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/LDAP查询.md)
- SMB 枚举命令卡：[SMB枚举.md](../../../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/SMB枚举.md)
- Web 侧身份检查：[OAuth与OIDC检查.md](../../../../Web安全/操作命令卡/Web命令卡/OAuth与OIDC检查.md)、[SAML检查.md](../../../../Web安全/操作命令卡/Web命令卡/SAML检查.md)
- 机制正文：[NTLM与认证中继](../../NTLM与认证中继/README.md)、[Kerberos攻击族](../../Kerberos攻击族/README.md)
- Windows 横向对应命令卡：[AD枚举.md](../../../../网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/AD枚举.md)、[ADCS命令.md](../../../../网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/ADCS命令.md)、[DCSync.md](../../../../网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/DCSync.md)、[RBCD与ShadowCredentials.md](../../../../网络流量/网络与内网移动/横向移动机制/命令卡/Windows横向/RBCD与ShadowCredentials.md)

## 来源与许可

- dig 9.20.31、nmap 7.991、ldapsearch 2.6.14、nxc、rpcclient、smbmap 实测；Impacket 0.13.1、Certipy v5.1.0、Responder 3.x、Hashcat 7.1.2、FreeRDP 3.32.2 与 Windows PowerShell 7.4.15 以本机帮助和失败分支核对；工具许可按各自上游仓库。
- `ntlmrelayx.md` 的 R-KALI-173 补写（`文档核对`）依据 Kali `python3-impacket 0.13.1-1` 包内 `ntlmrelayx.py`、`ldapattack.py`、`httprelayserver.py`，覆盖 `--delegate-access`、`--dump-laps`、`--shadow-credentials`、`-wh`/`-wa` 的条件、输出与失败分支。
- `LDAP目录全量转储.md` 的 R-KALI-175 补写（`文档核对`）依据 `ldapdomaindump 0.10.0`（上游提交 `d559463eb2`，MIT）、Kali `python3-impacket 0.13.1` 与 NetExec 1.5.1 源码核对，未连接真实 AD/LDAP。
- `AD DNS记录枚举与修改.md`（R-KALI-176）为文档核对：依据 `adidnsdump 1.5.0`（PyPI/上游提交 `c6bff9a9cc`）与 Kali `krbrelayx` 的 `dnstool` 源码核对；`impacket-dnstool` 不是 Impacket 命令，已在卡内更正为 `dnstool`；未连接真实 AD/DNS。
- `GPO与SYSVOL.md` 的 R-KALI-184 补写（`文档核对`）依据 Kali `gpp-decrypt 0.1-1kali3`、Impacket 0.13.1 `Get-GPPPassword.py` 与 NetExec 1.5.1 `gpp_password` 模块源码核对，未连接真实 AD/SYSVOL。
- `证书身份提权与PassTheCert.md`（R-KALI-183，`文档核对`）依据 AlmondOffSec/PassTheCert 提交 `b210d0f16e`（Apache-2.0）的 C#/Python README 与源码、Certipy v5.1.0（MIT）`auth`/`cert` 解析器及 KB5014754 证书映射说明整理，未在真实域控运行工具或使用真实证书。
- `令牌模拟.md` 的 R-KALI-187 补写（`文档核对`）依据 Mimikatz master 提交 `7663c7ca`（2026-12-12，源码文件头标注 CC BY 4.0）的 `kerberos`/`sekurlsa`/`token` 模块源码、官方 wiki 与 Microsoft Learn `klist` 文档核对，未运行 Mimikatz 或注入票据。
- `子域信任提升到父域.md`（R-KALI-181，`文档核对`）依据 Impacket 0.13.1（tag `impacket_0_13_1`，提交 `c456746d`）的 `raiseChild.py`/`getST.py` 源码与 Kali `impacket-scripts 1.10` 包装器核对，未在真实父子域运行或读取真实哈希。
- `域账户与SPN.md` 的 R-KALI-177 补写（`文档核对`）依据 PowerSploit 提交 `d943001a`（2020-08-17，BSD-3-Clause）的 `PowerView.ps1` 归档副本与 Impacket 0.13.1 `samrdump.py`/`impacket-samrdump` 核对，未运行 PowerView 或 SAMR 枚举。
- `组成员枚举.md` 的 R-KALI-179 补写（`文档核对`）依据 PowerSploit 提交 `d943001a`（2020-08-17，BSD-3-Clause）的 `PowerView.ps1` 归档副本核对，未运行 PowerView 或本地管理员扫描。
- `certipy.md` 的 R-KALI-182 补写（`文档核对`）依据 GhostPack/Certify 2.0.0（提交 `ce9a4d27`，BSD-3-Clause）源码与 Certipy v5.1.0 `relay`/`account` 解析器核对，未运行 Certify/Certipy、未签发或中继真实证书。
- `域信任.md` 的 R-KALI-180 补写（`文档核对`）依据 PowerSploit 提交 `d943001a`（2020-08-17，BSD-3-Clause）的 `PowerView.ps1` 归档副本核对，未运行 PowerView 或信任枚举。

<!-- kb-navigation:start -->

- [AD DNS记录枚举与修改.md](AD DNS记录枚举与修改.md)
- [DCSync.md](DCSync.md)
- [GPO与SYSVOL.md](GPO与SYSVOL.md)
- [Kerberoast与ASREP.md](Kerberoast与ASREP.md)
- [Kerberos基础.md](Kerberos基础.md)
- [LDAP目录全量转储.md](LDAP目录全量转储.md)
- [Linux认证配置.md](Linux认证配置.md)
- [NTLM中继条件.md](NTLM中继条件.md)
- [OIDC配置检查.md](OIDC配置检查.md)
- [RBCD.md](RBCD.md)
- [Responder.md](Responder.md)
- [SAML解析.md](SAML解析.md)
- [ShadowCredentials.md](ShadowCredentials.md)
- [certipy.md](certipy.md)
- [ntlmrelayx.md](ntlmrelayx.md)
- [令牌模拟.md](令牌模拟.md)
- [会话检查.md](会话检查.md)
- [哈希传递.md](哈希传递.md)
- [域信任.md](域信任.md)
- [域控发现.md](域控发现.md)
- [域账户与SPN.md](域账户与SPN.md)
- [子域信任提升到父域.md](子域信任提升到父域.md)
- [委派查询.md](委派查询.md)
- [票据申请与转换.md](票据申请与转换.md)
- [组成员枚举.md](组成员枚举.md)
- [证书身份提权与PassTheCert.md](证书身份提权与PassTheCert.md)
- [身份日志读取.md](身份日志读取.md)

<!-- kb-navigation:end -->
