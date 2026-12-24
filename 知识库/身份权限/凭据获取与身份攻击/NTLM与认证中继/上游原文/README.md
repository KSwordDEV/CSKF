# 上游原文

本目录保存 D5「NTLM 与认证中继」专题选定的公开来源原文与代码，供机制长文和拆解注释逐行对照。只保存与 NTLM 协商、LDAP/SMB 签名与通道绑定、中继工具实现相关的文件；原文保持上游内容不变，不在此目录执行、编译或运行任何文件。取得日期统一记为 **2026-12-20**。

## 来源

| 子目录 | 上游 | 固定提交 | 许可 | 选取文件 |
|---|---|---|---|---|
| `microsoft-windowsserverdocs/` | [MicrosoftDocs/windowsserverdocs](https://github.com/MicrosoftDocs/windowsserverdocs) | `2bba87e96cb3fca7eecb177c4a75686160c4742d` | CC-BY-4.0（`LICENSE`） | `ldap-channel-binding.md`、`ldap-signing.md`、`smb-signing.md`、`LICENSE` |
| `rfc/` | [RFC Editor](https://www.rfc-editor.org/) 固定编号原文 | 无 Git 提交（按 RFC 编号固定） | 原文内版权/分发声明；RFC 5929 代码组件声明 Simplified BSD | `rfc4178.txt`（SPNEGO）、`rfc4559.txt`（HTTP Negotiate）、`rfc5929.txt`（TLS 通道绑定） |
| `impacket/` | [fortra/impacket](https://github.com/fortra/impacket) | `0b1d15555abfcc71c9990b84e7a50d5008488107` | 修改版 Apache 许可证（见原文 `LICENSE`） | `LICENSE`；`impacket/ntlm.py`、`impacket/ldap/ldap.py`；ntlmrelayx 入口与 SMB/LDAP 中继的 clients、servers、config 文件 |
| `responder/` | [lgandx/Responder](https://github.com/lgandx/Responder) | `424fbe53d6a61824e3c7685fe5f69668721b821e` | GPL-3.0（`LICENSE`） | `LICENSE`、`README.md`、`Responder.py`、`settings.py`、`packets.py`、`servers/SMB.py`、`servers/HTTP.py`、`servers/LDAP.py` |

Microsoft 文档的本地路径与上游仓库路径对应：`microsoft-windowsserverdocs/ldap-signing.md` ← `WindowsServerDocs/identity/ad-ds/ldap-signing.md`；`ldap-channel-binding.md` ← `WindowsServerDocs/identity/ad-ds/ldap-channel-binding.md`；`smb-signing.md` ← `WindowsServerDocs/storage/file-server/smb-signing.md`；`LICENSE` 为仓库根目录 `LICENSE`。已核对所选文件与上述固定提交中的 blob 一致。

Impacket 实际路径也保留上游层级：入口为 `impacket/examples/ntlmrelayx.py`，包为 `impacket/impacket/examples/ntlmrelayx/` 下的 `clients/ldaprelayclient.py`、`clients/smbrelayclient.py`、`servers/httprelayserver.py`、`servers/smbrelayserver.py`、`utils/config.py`；另有 `impacket/impacket/ldap/ldap.py` 与 `impacket/impacket/ntlm.py`。没有复制其余攻击模块、示例或其他语言实现。

RFC 文件来自 `https://www.rfc-editor.org/rfc/rfc4178.txt`、`rfc4559.txt`、`rfc5929.txt`，正文内版权和许可声明未删改。

## 未复制的相关仓库与页面（仅登记）

以下材料在机制梳理中用作公开研究线索，但未能确认允许在本仓库复制全文的许可，或本次只做了页面登记，因此不保存正文，只在来源说明中登记链接：

| 材料 | 地址 | 说明 |
|---|---|---|
| Microsoft Learn `[MS-NLMP]` 规范页 | <https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-nlmp/b38c36ed-2804-4868-a9ff-8dd3182128e4> | 访问时页面可见；历史 PDF 下载未取得可归档正文。登记页面，不复制规范正文。 |
| Microsoft Learn NTLM 概述 | <https://learn.microsoft.com/en-us/windows/win32/secauthn/microsoft-ntlm> | 官方概述页；仅登记，不复制。 |
| Microsoft Learn ADV190023 LDAP 会话安全排查页 | <https://learn.microsoft.com/en-us/troubleshoot/windows-server/active-directory/ldap-session-security-settings-requirements-adv190023> | 与归档的 LDAP 文档互相引用；页面正文未复制。 |
| KB4520412 | <https://support.microsoft.com/topic/2020-2023-and-2024-ldap-channel-binding-and-ldap-signing-requirements-for-windows-kb4520412-ef185fb8-00f7-167d-744c-f299a66fc00a> | 归档文档中引用；仅登记。 |
| dirkjanm.io — NTLM relaying to AD CS | <https://dirkjanm.io/ntlm-relaying-to-ad-certificate-services/> | 公开研究文章，页面未给出可复制的明确许可；仅登记。 |
| dirkjanm.io — NTLM relaying and Kerberos delegation | <https://dirkjanm.io/worst-of-both-worlds-ntlm-relaying-and-kerberos-delegation/> | 相邻主题公开研究；仅登记。 |
| Black Hills Information Security — Bypass NTLM Message Integrity Check | <https://www.blackhillsinfosec.com/bypass-ntlm-message-integrity-check-drop-the-mic/> | 公开文章；无明确复制许可，仅登记。 |
| topotam/PetitPotam | <https://github.com/topotam/PetitPotam> | 仓库未找到 LICENSE；按不复制正文处理，仅登记 README 中的接口线索。 |
| Wh04m1001/DFSCoerce | <https://github.com/Wh04m1001/DFSCoerce> | 仓库未找到 LICENSE；仅登记。 |
| Synacktiv CVE-2025-33073 分析 | <https://halloween.synacktiv.com/en/publications/ntlm-reflection-is-dead-long-live-ntlm-reflection-an-in-depth-analysis-of-cve-2025> | 公开文章；只登记，不复制；补丁与利用细节未在本专题实测。 |
| Synacktiv 反射缓解绕过跟进 | <https://halloween.synacktiv.com/en/publications/bypassing-windows-authentication-reflection-mitigations-for-system-shells-part-1> | 仅登记。 |
| Praetorian — CVE-2025-33073 one-hop | <https://www.praetorian.com/blog/cve-2025-33073-ntlm-reflection-one-hop/> | 仅登记。 |

相邻但本次未选：`dirkjanm/krbrelayx` 有 LICENSE，但本次专题聚焦 NTLM 中继，不复制其 Kerberos 中继代码，仅在来源说明登记。

## 排除范围

- 不复制 `.git`、构建产物、二进制、缓存、测试数据或 >5 MB 文件。
- 只复制上述与专题直接相关的选定文件，未复制整个仓库、其他中继服务器/攻击模块、其他协议文档或与 NTLM 无关的 RFC。
- 不保存真实凭据、Cookie、个人数据、日志或运行结果；选定的上游文件中没有为测试填入的凭据。
- 不运行任何脚本、客户端、服务器、利用、中继或域控制器实验；本目录只是静态原件。

## 取得与校验

- 取得日期：2026-12-20。MicrosoftDocs、Impacket、Responder 通过公开 Git 仓库浅克隆并核对固定提交；Microsoft Docs 三个文件另与固定提交的 Git blob 核对，确认内容一致。RFC 从 RFC Editor 的固定编号文本 URL 直接下载。
- 本目录共 **24** 个上游文件（不含本 `README.md` 与 `SHA256SUMS.txt`），合计 **765240** 字节，最大单文件 **143467** 字节（`responder/packets.py`），均小于 5 MB。
- 在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，结果退出码 0，`24` 行全部 `OK`。`SHA256SUMS.txt` 不包含本目录自己生成的 `README.md` 与校验清单本身。
- 清单共 24 行，相对路径按 `LC_ALL=C` 排序；每行格式为 `<sha256>  <相对路径>`。
- 静态验证只检查文件完整性与路径对应；没有编译、导入或运行上游代码。

## 与注释、正文的对应

| 本专题文件 | 使用的上游文件 |
|---|---|
| [README](../README.md) | 来源与许可摘要、目录入口 |
| [机制与源码拆解](../机制与源码拆解.md) | 全部选定源码与文档的背景说明和调用链 |
| [ntlm.py 消息流与响应计算](../拆解注释/ntlm.py-消息流与响应计算.md) | `impacket/impacket/ntlm.py` |
| [ldap.py 通道绑定与 SASL-NTLM](../拆解注释/ldap.py-通道绑定与SASL-NTLM.md) | `impacket/impacket/ldap/ldap.py` |
| [ntlmrelayx 的 SMB 与 LDAP 中继](../拆解注释/ntlmrelayx-SMB与LDAP中继.md) | `impacket/impacket/examples/ntlmrelayx/servers/smbrelayserver.py`、`clients/ldaprelayclient.py`、`clients/smbrelayclient.py`、`examples/ntlmrelayx.py` |
| [Responder 的 NTLM 捕获与降级](../拆解注释/Responder-NTLM捕获与降级.md) | `responder/servers/SMB.py`、`servers/HTTP.py`、`servers/LDAP.py`、`settings.py`、`packets.py` |
| [检测映射](../检测映射.md) | LDAP/SMB 签名与 CBT 文档事件、相关 RFC 与工具实现细节 |

<!-- kb-navigation:start -->

- [impacket/](impacket/)
- [microsoft-windowsserverdocs/](microsoft-windowsserverdocs/)
- [responder/](responder/README.md)
- [rfc/](rfc/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
