# NTLM 与认证中继

本专题围绕 NTLM 的三消息协商、响应与会话密钥派生，解释 SMB、LDAP(S)、HTTP 上的认证中继为何成立，以及消息签名、通道绑定（CBT/EPA）与强制认证研究如何改变攻击面。材料按“协议与算法 → 具体实现 → 中继条件 → 观测与验证”组织，全部为静态阅读与源码摘录；**未在 Windows 域、SMB/LDAP 服务或攻击机上编译运行任何样本、未发起中继或强制认证测试**。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | NTLMv1/NTLMv2、SPNEGO、通道绑定、SMB 签名、LDAP 签名、中继调用链、版本默认值与公开研究 |
| [拆解注释/ntlm.py-消息流与响应计算.md](拆解注释/ntlm.py-消息流与响应计算.md) | Impacket `ntlm.py` 的 Type1/Type3、NTLMv2 计算、会话密钥与签名/封装逐函数对照 |
| [拆解注释/ldap.py-通道绑定与SASL-NTLM.md](拆解注释/ldap.py-通道绑定与SASL-NTLM.md) | Impacket `ldap.py` 的 `tls-server-end-point` CBT、Sicily 与 SASL NTLM、MIC、mechListMIC 及签名后的 LDAP 报文 |
| [拆解注释/ntlmrelayx-SMB与LDAP中继.md](拆解注释/ntlmrelayx-SMB与LDAP中继.md) | `ntlmrelayx` 的 SMB 中继服务端、LDAP 中继客户端、标志位改写与 `reauth_bypass` 分支 |
| [拆解注释/Responder-NTLM捕获与降级.md](拆解注释/Responder-NTLM捕获与降级.md) | Responder 的 SMB/HTTP 挑战与哈希提取、LDAP 强制客户端回退 NTLM |
| [检测映射.md](检测映射.md) | Windows 审核、LDAP Directory Service 事件、ETW/网络观测点、Sigma/YARA/Suricata 方向与隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 各上游仓库的地址、固定提交、许可与选取范围 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 已保存上游文件的 SHA-256 校验清单 |

来源登记见 [来源说明：NTLM与认证中继](../../../参考资料/来源说明/红队与对抗/NTLM与认证中继.md)。

## 阅读顺序

1. [机制与源码拆解.md](机制与源码拆解.md) 第 1–3 节：先建立 NTLM 标志位、NTLMv2 响应和会话密钥的关系。
2. 同文第 4–6 节：理解通道绑定、签名/封装与 LDAP/SMB 中继条件；对照三篇 Impacket/Responder 拆解注释查具体行号。
3. 同文第 7–9 节：看 Windows 版本默认值、事件与检测盲区，再读 [检测映射.md](检测映射.md)。
4. 需要引用原文时，从 [上游原文/README.md](上游原文/README.md) 按固定提交定位，并用 `sha256sum -c` 核对。

## 证据状态

- **来源报告**：Microsoft Learn 文档、RFC 4178/4559/5929 原文，以及 Impacket/Responder 源码中的注释和错误信息；均在文末标明来源、版本/固定提交、日期与许可。
- **静态源码分析**：本专题作者按固定提交逐行阅读选定文件，整理调用链、常量与分支；拆解注释只引用必要片段并加中文注释。
- **预期推理**：事件 ID 组合、Sigma/YARA/Suricata 方向与隔离验证设计属于基于协议和源码的预期，不代表已在真实环境产生告警。
- **本机实测**：无。未编译或运行 Impacket/Responder，未抓包，未在域控/成员机上启用或修改任何签名、EPA、诊断级别或审计策略，也未运行任何强制认证或中继命令。

## 来源与许可

- MicrosoftDocs/windowsserverdocs：`ldap-signing.md`、`ldap-channel-binding.md`、`smb-signing.md`，CC BY 4.0，固定提交 `2bba87e96cb3fca7eecb177c4a75686160c4742d`。
- RFC Editor：RFC 4178、RFC 4559、RFC 5929 纯文本，保留原版权声明（IETF/Internet Society 文档许可说明）。
- Fortra Impacket：`ntlm.py`、`ldap.py`、`ntlmrelayx` 相关文件，提交 `0b1d15555abfcc71c9990b84e7a50d5008488107`，附修改版 Apache 许可 `LICENSE`。
- lgandx Responder：`SMB.py`、`HTTP.py`、`LDAP.py`、`packets.py`、`settings.py` 等，提交 `424fbe53d6a61824e3c7685fe5f69668721b821e`，GPL-3.0，附 `LICENSE`。
- 公开研究（dirkjanm、BHIS、Synacktiv、PetitPotam、DFSCoerce 等）未取得可再分发许可，只在来源说明与上游 README 登记链接，未复制正文或脚本。

## 相邻目录

- [凭据获取与身份攻击](../README.md)
- [ADCS与PKI攻击](../ADCS与PKI攻击/README.md)（证书模板、ESC8 与 HTTP 认证端点）
- [令牌与权限模型](../令牌与权限模型/README.md)（中继成功后的令牌与会话上下文）
- [直接与间接系统调用](../../../检测响应/终端检测机制深挖/直接与间接系统调用/README.md)（同批次写法参考）
- [初始访问与多阶段利用](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
