# 来源说明：Kerberos 攻击族

对应专题：[知识库/红队与对抗/凭据获取与身份攻击/Kerberos攻击族/](../../../红队与对抗/凭据获取与身份攻击/Kerberos攻击族/README.md)
取得日期：2026-12-21（来源说明登记日期；上游文件取得日期 2026-12-20，新增补齐文件见「三、取得方式与校验」）

本章说明 D4「Kerberos 攻击族」专题的上游来源、选定范围、许可与校验方式，并登记未归档的参考来源与已知缺口。所有内容来自静态阅读；**未执行**任何攻击命令、工具或测试。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| [atomic-red-team](https://github.com/redcanaryco/atomic-red-team) | Red Canary | `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`（2026-11-06） | MIT（`LICENSE.txt`，"Copyright (c) 2018 Red Canary, Inc."） | `上游原文/atomic-red-team/` | `atomics/T1558.001`、`T1558.002`、`T1558.003`、`T1558.004`、`T1550.003` 的 `.md` 与 `.yaml`；`LICENSE.txt` |
| [Certipy](https://github.com/ly4k/Certipy) | ly4k | `3ae34426c58d266a1979ff9607514c3d7fe1aa21`（2026-07-30） | MIT（`LICENSE`，"Copyright (c) 2021 ly4k"） | `上游原文/certipy/` | `certipy/commands/forge.py`、`certipy/lib/kerberos.py`、`certipy/lib/pkinit.py`；`LICENSE` |
| [impacket](https://github.com/fortra/impacket) | Fortra | `0b1d15555abfcc71c9990b84e7a50d5008488107`（2026-12-16） | Apache 许可证修改版（`LICENSE` 首段："slightly modified version of the Apache Software License"，将 Apache/Apache Software Foundation 替换为 Impacket/Fortra；正文标注 Version 1.1） | `上游原文/impacket/` | `examples/GetNPUsers.py`、`GetUserSPNs.py`、`getPac.py`、`getST.py`、`getTGT.py`、`secretsdump.py`、`ticketer.py`；`impacket/krb5/crypto.py`、`kerberosv5.py`、`pac.py`；`LICENSE` |
| RFC 文本（IETF） | IETF / RFC Editor | 无仓库提交；取自 rfc-editor 官方文本（2026-12-20） | IETF 文档许可：RFC 3961/4120/4121 抬头 `Copyright (C) The Internet Society (2005)`，RFC 4757 抬头 `Copyright (C) The IETF Trust (2006)`；按 IETF Trust 文档条款转载 | `上游原文/rfc/` | `rfc4120.txt`（RFC 4120）、`rfc4121.txt`（RFC 4121）、`rfc3961.txt`（RFC 3961）、`rfc4757.txt`（RFC 4757） |
| [Rubeus](https://github.com/GhostPack/Rubeus) | GhostPack（Will Schroeder） | `74215f68ea70bd6a66c008da91bf5fe21d20b154`（2025-11-14） | BSD-3-Clause（`LICENSE`，"Copyright (c) 2018, Will Schroeder"） | `上游原文/rubeus/` | `Rubeus/Commands/{Asktgs,Asktgt,Asreproast,Golden,Kerberoast,S4u,Silver}.cs`；`Rubeus/lib/{Ask,Crypto,ForgeTicket,Roast,S4U}.cs`；`Rubeus/lib/krb_structures/{AS_REQ,EncTicketPart,KDC_REQ_BODY,KERB_PA_PAC_REQUEST,PA_ENC_TS_ENC,PA_PAC_OPTIONS,TGS_REQ,Ticket}.cs` 与 `krb_structures/pac/{PACTYPE,SignatureData}.cs`；`LICENSE` |

以上五个来源只保留与专题直接相关的文件；上游仓库在固定提交处未打 tag，采用 commit hash 作为版本标识。逐文件 SHA-256 见专题内 [上游原文/SHA256SUMS.txt](../../../红队与对抗/凭据获取与身份攻击/Kerberos攻击族/上游原文/SHA256SUMS.txt)，许可与选取范围明细见 [上游原文/README.md](../../../红队与对抗/凭据获取与身份攻击/Kerberos攻击族/上游原文/README.md)。

## 二、仅登记来源或库内引用

| 来源 | 用途 | 归档状态 | 备注 |
| --- | --- | --- | --- |
| RFC 4556（PKINIT） | PKINIT 协议 | 仅登记，未归档 | 专题内 PKINIT 描述以 Certipy `pkinit.py` 实现为准 |
| RFC 6806（Kerberos 扩展） | S4U/委派 | 仅登记，未归档 | — |
| MS-KILE / MS-ADTS / MS-SFU / MS-PAC（微软开放规范） | 协议扩展细节 | 仅登记，未归档 | 以 Rubeus/impacket/Certipy 实现为准 |
| 库内 Sigma 规则（`检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/windows/builtin/security/`） | 检测对照 | 已有库内文件 | 见专题 [检测映射.md](../../../红队与对抗/凭据获取与身份攻击/Kerberos攻击族/检测映射.md) |
| 库内 Windows 事件转发 palantir `Kerberos.xml` | 日志采集对照 | 已有库内文件 | 同上 |
| 库内 Suricata 官方手册 `Kerberos元数据.md`、Sysmon 配置 `exclude_lsass_kerberos.xml` | 检测对照 | 已有库内文件 | 同上 |
| 库内专题 `红队与对抗/凭据获取与身份攻击/Kerberoasting与哈希传递-T1558.003-T1550.002.md`、`开源红队工具手册/{Rubeus,impacket,Certipy}` | 交叉参考 | 已有库内文件 | 链接见专题 [README.md](../../../红队与对抗/凭据获取与身份攻击/Kerberos攻击族/README.md) |
| atomic-red-team T1558.003（`T1558.003.md`/`.yaml`） | 原子测试对照 | **2026-12-20 补齐归档** | 属于「三、取得方式与校验」中的补齐项 |

## 三、取得方式与校验

- **取得方式**：在 `work/redteam/d4-kerberos/tmp` 以 git 克隆（经代理）获取五个上游源，检出固定提交后用 `git show HEAD:<path>` 取文件，保留上游逐字节内容；RFC 从 rfc-editor 官方文本取得。克隆目录在核对后清理。
- **补齐记录**：初始归档 51 个文件；2026-12-20 补充 atomic-red-team `atomics/T1558.003/T1558.003.md` 与 `T1558.003.yaml`（原子测试「Request for service tickets」，对应 Kerberoasting），并补写 `上游原文/README.md`。补齐文件的 blob 与固定提交一致，原始字节与 LF 行尾与上游相同。
- **校验**：`上游原文/SHA256SUMS.txt` 收录全部 53 个上游文件及 `上游原文/README.md`（共 54 条），逐条 SHA-256 比对通过（0 失败）。每次修改 `上游原文/README.md` 后均重新计算其摘要。
- **链接检查**：对专题目录运行 `check_links.py`，要求 `broken=0`（仅跳过 `上游原文/` 内的相对链接）。
- **许可核对**：逐一读取各上游 `LICENSE`/`LICENSE.txt` 原文核对 SPDX：atomic-red-team = MIT、Certipy = MIT、Rubeus = BSD-3-Clause、impacket = Apache 修改版（首段自述"modified"）、RFC = IETF Trust 文档许可（非 OSS SPDX 标识）。

## 四、未执行声明

- 本专题**未执行**任何攻击命令、脚本、工具或原子测试：未运行 Rubeus、impacket（`GetNPUsers.py`、`GetUserSPNs.py`、`getST.py`、`ticketer.py`、`secretsdump.py` 等）、Certipy 或 mimikatz；未在域环境中复现任何手法；未做任何网络探测、票据注入或口令破解。
- 所有"行为描述 / 失败条件 / 日志字段"均来自源码静态阅读与 RFC 文本；版本加固类结论（PAC 校验、Banning RC4、Bronze Bit 修复等）来自公开时间线与源码注释，**未在实机验证**。
- 仅在本地做了文件读取、SHA-256 计算、`git show` 提取与链接检查；克隆临时目录已清理。

## 五、已知缺口

1. **未归档 RFC 4556（PKINIT）、RFC 6806、MS-KILE/MS-SFU/MS-PAC/MS-ADTS**，相关字段细节只能经工具源码间接确认。
2. **未归档 Rubeus 的 `Interop`/`LSA` 实现**，`tgtdeleg` 的 `LSA.RequestFakeDelegTicket` 调用链仅有调用点（`Roast.cs:313-319`）。
3. **未归档 KDC/Kerberos ETW manifest**，涉及 `Microsoft-Windows-Kerberos-Key-Distribution-Center` 的事件 ID 与字段未做枚举。
4. **未实机验证**：4768/4769 字段值（如 `TicketOptions` 位、`Status` 码）、PAC 校验加固、Banning RC4 的行为均依据源码与公开资料，无可复现实验记录。
5. **Certipy 只归档 forge/kerberos/pkinit 三个模块**，ADCS 模板枚举与 ESC 系列未纳入本专题（属 ADCS 专题）。
6. **impacket 未归档 `examples/` 中其余 Kerberos 相关脚本**（如 `goldenPac.py`、`raiseChild.py`），仅覆盖专题直接引用者。
7. **AES-only 环境的检测规则缺口**：库内 Sigma 仅有 RC4 版 Kerberoasting 规则，AES 版判据在 [检测映射.md](../../../红队与对抗/凭据获取与身份攻击/Kerberos攻击族/检测映射.md) 中仅给出方向，未落地为规则文件。
8. **未覆盖 DCSync 的完整检测链**（4662 复制权限 GUID 的完整枚举），只列了方向与库内既有规则。
9. **未做规则回放验证**：Sigma/YARA/Suricata 方向未对样本或日志回放测试，仅做了字段与源码的静态比对。
