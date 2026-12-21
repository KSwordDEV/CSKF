# 上游原文：Kerberos 攻击族

本目录保存专题 [Kerberos 攻击族](../README.md) 直接引用的五组上游文件：atomic-red-team 的五个 Kerberos 相关原子测试、Certipy 的证书/票据相关模块、impacket 的 Kerberos 示例脚本与 `krb5` 核心库、IETF 的 Kerberos 协议 RFC 文本、Rubeus 的命令与库源码。文件按上游相对路径原样保存，未翻译、未改写；中文拆解读在 [拆解注释/](../拆解注释/)，机制说明在 [机制与源码拆解.md](../机制与源码拆解.md)。

## 上游与许可

| 目录 | 上游地址 | 固定提交 | 提交时间 | 版本/标签 | 许可 | 许可文件 |
| --- | --- | --- | --- | --- | --- | --- |
| `atomic-red-team/` | <https://github.com/redcanaryco/atomic-red-team> | `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` | 2026-11-06T23:36:18Z | 无标签指向该提交（`git describe` 为短哈希 `a0e3f9b`） | MIT（SPDX：`MIT`） | `atomic-red-team/LICENSE.txt`（"Copyright (c) 2018 Red Canary, Inc."） |
| `certipy/` | <https://github.com/ly4k/Certipy> | `3ae34426c58d266a1979ff9607514c3d7fe1aa21` | 2026-07-30T00:26:45Z | 无标签指向该提交 | MIT（SPDX：`MIT`） | `certipy/LICENSE`（"Copyright (c) 2021 ly4k"） |
| `impacket/` | <https://github.com/fortra/impacket> | `0b1d15555abfcc71c9990b84e7a50d5008488107` | 2026-12-16T09:29:48-03:00 | 无标签指向该提交 | Apache-2.0 的修改版（上游 `LICENSE` 写明是 "a slightly modified version of the Apache Software License"，将 "Apache" 替换为 "Impacket"、"Apache Software Foundation" 替换为 "Fortra"；文件正文又标注为 Version 1.1。SPDX 记为 `Apache-2.0` 并注明此修改，不能直接当作标准 Apache-2.0 引用） | `impacket/LICENSE` |
| `rfc/` | <https://www.rfc-editor.org/>（RFC 4120、4121、3961、4757） | 不适用（编号文档，按发布版原样保存） | 4120/4121/3961：2005 年；4757：2006 年 | RFC 4120（Obsoletes 1510）、RFC 4121、RFC 3961、RFC 4757 | IETF 文档许可：3961/4120/4121 页首为 "Copyright (C) The Internet Society (2005)"，4757 为 "Copyright (C) The IETF Trust (2006)"，各文末 "Full Copyright Statement" 保留原样（SPDX 无标准标识，按 IETF RFC 文档的原始版权声明保留） | 许可声明在各自 `.txt` 页首与文末 |
| `rubeus/` | <https://github.com/GhostPack/Rubeus> | `74215f68ea70bd6a66c008da91bf5fe21d20b154` | 2025-11-14T08:08:01Z | 无标签指向该提交 | BSD-3-Clause（SPDX：`BSD-3-Clause`，"Copyright (c) 2018, Will Schroeder"） | `rubeus/LICENSE` |

四组 GitHub 上游均以固定提交克隆到 `work/redteam/d4-kerberos/tmp/`，再用 `git show HEAD:<path>` 按上游相对路径复制；四个 RFC 文本从 rfc-editor 下载后原样复制。提交时间取自 `git log -1 --format=%cI`，各提交均无指向它的 tag。取得日期 2026-12-20；`atomic-red-team/atomics/T1558.003/` 两个文件为后续小量补齐，取得日期同为 2026-12-20（同一克隆、同一提交）。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)，共 54 条（53 个上游文件 + 本目录 `README.md`），用 Python `hashlib` 逐条复验全部一致。

## atomic-red-team 选取范围（11 个文件）

选取 Kerberos 相关五个 MITRE ATT&CK 子技术的测试定义（`.yaml` 为原子测试步骤，`.md` 为对应说明表）：

| 相对路径 | 用途 |
| --- | --- |
| `atomics/T1558.001/T1558.001.yaml`、`.md` | Golden Ticket（T1558.001）：mimikatz `kerberos::golden` 与 Rubeus `golden` 的测试输入与步骤 |
| `atomics/T1558.002/T1558.002.yaml`、`.md` | Silver Ticket（T1558.002）：mimikatz `kerberos::golden /service` 的银票据测试 |
| `atomics/T1558.003/T1558.003.yaml`、`.md` | Kerberoasting（T1558.003）：PowerShell 请求服务票据、Rubeus `kerberoast`、`setspn` 枚举等 |
| `atomics/T1558.004/T1558.004.yaml`、`.md` | AS-REP Roasting（T1558.004）：Rubeus `asreproast` 与 PowerView `Get-DomainUser` |
| `atomics/T1550.003/T1550.003.yaml`、`.md` | Pass the Ticket（T1550.003）：mimikatz 票据注入与 Rubeus `asktgt`/`ptt` |
| `LICENSE.txt` | MIT 许可原文 |

未归档：atomic-red-team 其余子技术、`index.yaml`、执行器脚本与二进制。

## Certipy 选取范围（4 个文件）

| 相对路径 | 用途 |
| --- | --- |
| `certipy/certipy/lib/kerberos.py` | 证书认证场景的 Kerberos 工具层：TGT/TGS 获取与缓存、RC4/AES 的 GSSAPI 封装、HTTP 通道绑定 |
| `certipy/certipy/lib/pkinit.py` | PKINIT（RFC 4556 / MS-PKCA）实现：AuthPack 签名、`PA-PK-AS-REQ` 构造、DH 密钥交换 |
| `certipy/certipy/commands/forge.py` | Golden Certificate 伪造模块：用 CA 私钥签发带 UPN/DNS/SID 扩展的证书（后续可经 PKINIT 换取 TGT） |
| `LICENSE` | MIT 许可原文 |

未归档：Certipy 的 ADCS 枚举、攻击模板、CLI 入口与其余库文件。

## impacket 选取范围（11 个文件）

| 相对路径 | 用途 |
| --- | --- |
| `examples/GetNPUsers.py` | AS-REP Roasting：用 LDAP 找 `UF_DONT_REQUIRE_PREAUTH` 账户并请求无预认证 AS-REQ，输出 `$krb5asrep$` 格式 |
| `examples/GetUserSPNs.py` | Kerberoasting：LDAP 枚举 `servicePrincipalName=*` 并请求 TGS，输出 `$krb5tgs$` 格式 |
| `examples/getTGT.py` | 用口令/NT 哈希/AES 密钥/PFX 证书（PKINIT）请求 TGT 并保存 ccache |
| `examples/getST.py` | S4U2Self/S4U2Proxy 与约束委派、RBCD（`PA-PAC-OPTIONS`）请求服务票据 |
| `examples/getPac.py` | 用 S4U2Self 取得目标用户的票据并解析导出 PAC 字段 |
| `examples/ticketer.py` | 离线伪造 golden/silver 票据：自行构造 `KERB_VALIDATION_INFO`、签名 PAC、加密 `EncTicketPart` |
| `examples/secretsdump.py` | DCSync 等路径提取域内密钥（含 krbtgt 的 NT 哈希与 Kerberos 密钥）的前置步骤 |
| `impacket/krb5/kerberosv5.py` | `getKerberosTGT` / `getKerberosTGS` / `sendReceive`：AS-REQ、PA-ENC-TIMESTAMP、TGS-REQ 的构造与收发 |
| `impacket/krb5/crypto.py` | 各 enctype 的 string-to-key、加解密与校验和（RFC 3961/4757 的 impacket 实现） |
| `impacket/krb5/pac.py` | PAC 结构与 `KERB_VALIDATION_INFO`、`PAC_SIGNATURE_DATA` 等的 ASN.1/NDR 定义与校验和计算 |
| `LICENSE` | impacket 修改版 Apache 许可原文 |

未归档：impacket 其余示例、`dcerpc`/`ldap`/`smb` 等库文件与测试。

## RFC 选取范围（4 个文件）

| 相对路径 | 用途 |
| --- | --- |
| `rfc/rfc4120.txt` | Kerberos V5 核心协议：消息格式、AS/TGS 交换、`PA-ENC-TIMESTAMP`（PA-DATA）、`PA-TGS-REQ`、授权数据、票据字段 |
| `rfc/rfc3961.txt` | 加密与校验和框架：AES 等 enctype 的 string-to-key、密钥派生、简化 CBC 配置 |
| `rfc/rfc4121.txt` | GSS-API Kerberos V5 机制（`AP-REQ`/`AP-REP`、MIC/WRAP），对应 Rubeus 从 GSSAPI 流中取 AP-REQ 的步骤 |
| `rfc/rfc4757.txt` | RC4-HMAC（`rc4_hmac`，etype 23）的 string-to-key、校验和（Ksign）与加解密 |

未归档：RFC 4556（PKINIT）、RFC 6806（FAST）等其他相关文档；本文对 PKINIT 的说明依据 Certipy/impacket 源码并只登记 RFC 4556 链接。

## Rubeus 选取范围（23 个文件）

| 相对路径 | 用途 |
| --- | --- |
| `Rubeus/Commands/Kerberoast.cs` | `kerberoast` 命令行参数解析与调用 `Roast.Kerberoast` |
| `Rubeus/Commands/Asreproast.cs` | `asreproast` 命令参数（含 `/aes`、`/des`、`/ldapfilter`）与调用 `Roast.ASRepRoast` |
| `Rubeus/Commands/Golden.cs` | `golden` 命令参数并调用 `ForgeTickets.ForgeTicket`（`krbtgt/<domain>`） |
| `Rubeus/Commands/Silver.cs` | `silver` 命令参数（`/service`、`/krbkey`、`/s4uproxytarget` 等）并调用 `ForgeTicket` |
| `Rubeus/Commands/S4u.cs` | `s4u` 命令参数并调用 `S4U.Execute` |
| `Rubeus/Commands/Asktgt.cs`、`Asktgs.cs` | `asktgt` / `asktgs` 命令参数与 `Ask.TGT` / `Ask.TGS` 调用 |
| `Rubeus/lib/Roast.cs` | `ASRepRoast`、`GetASRepHash`、`Kerberoast`、`GetTGSRepHash`、`DisplayTGShash`：LDAP 目标筛选、hashcat/john 输出格式 |
| `Rubeus/lib/Ask.cs` | `TGT`、`NoPreAuthTGT`、`TGTWithPassword`、`HandleASREP`：AS-REQ 预认证与 KRB-ERROR 解析 |
| `Rubeus/lib/ForgeTicket.cs` | `ForgeTicket`：构造 `KERB_VALIDATION_INFO`、PAC、签名、加密 `EncTicketPart` |
| `Rubeus/lib/S4U.cs` | `S4U.Execute`、`S4U2Self`、`S4U2Proxy` 与 opsec 分支 |
| `Rubeus/lib/Crypto.cs` | Kerberos 校验和与加解密的 `KERB_ECRYPT` 封装 |
| `Rubeus/lib/krb_structures/AS_REQ.cs`、`TGS_REQ.cs`、`KDC_REQ_BODY.cs` | AS-REQ / TGS-REQ 的构造与编码（含 S4U `PA-DATA` 与 opsec 分支） |
| `Rubeus/lib/krb_structures/PA_ENC_TS_ENC.cs`、`KERB_PA_PAC_REQUEST.cs`、`PA_PAC_OPTIONS.cs` | `PA-ENC-TIMESTAMP`、`PA-PAC-REQUEST`、`PA-PAC-OPTIONS` 的定义与编码 |
| `Rubeus/lib/krb_structures/Ticket.cs`、`EncTicketPart.cs` | 票据外层与 `EncTicketPart` 的 ASN.1 编码/解码 |
| `Rubeus/lib/krb_structures/pac/PACTYPE.cs`、`pac/SignatureData.cs` | PAC 缓冲类型定义与 `PAC_SIGNATURE_DATA`（签名类型与长度） |
| `LICENSE` | BSD-3-Clause 许可原文 |

未归档：Rubeus 其余命令（`ptt`、`renew`、`changepw` 等）、`LetMeRoar`、`Interop` 与 Win32 绑定、工程文件。

## 补齐记录

初版 `SHA256SUMS.txt` 有 51 条上游文件，未含本目录 `README.md`。其中 `atomic-red-team/atomics/T1558.003/T1558.003.md`、`T1558.003.yaml` 为 Kerberoasting 的原子测试定义，属于本专题核心，初版漏选，后续从同一提交 `a0e3f9b` 的克隆中补入；原始字节与 `git show HEAD:<path>` 输出逐一比对一致（`git hash-object` 与 `git rev-parse HEAD:<path>` 相等）。补齐后 [SHA256SUMS.txt](SHA256SUMS.txt) 共 54 条（53 个上游文件 + 本目录 `README.md`），复验全部一致。

## 未归档

- 四组 GitHub 上游的其余文件（见各节“未归档”）。
- RFC 4556（PKINIT）、RFC 6806（FAST）、MS-KILE / MS-KILE 等微软协议文档与 MS-ADTS；PKINIT 与 S4U 扩展的细节只通过 Certipy/impacket/Rubeus 的实现转述，未归档对应协议规范。
- 任何可执行文件、已编译二进制、测试输出、票据或哈希样本。

## 状态

- 静态阅读与哈希核对完成；未编译或运行任何上游代码，未执行任何票据请求或攻击命令。
- 上游文件按提交原样保存；行号引用（如 `Roast.cs:300-710`）以本目录内文件为准。
