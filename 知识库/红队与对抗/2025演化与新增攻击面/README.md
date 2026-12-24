# 2025演化与新增攻击面

本目录为 RED-HANDOFF 扩展研究方向「2025–2026 演化与新增攻击面（联网补充）」等专题的入口与分组索引。各专题说明用于整理机制、核对条件、观测字段与授权环境验证步骤；未归档上游原文的页面，证据状态为文档核对。

<!-- red-candidate-topics:start -->

## 扩展研究方向专题（2026-12-24）

以下专题来自 [RED-HANDOFF.md](../../../RED-HANDOFF.md) 的扩展研究候选方向，已交付为独立说明；证据状态为文档核对。

- [ClickFix、FileFix、ConsentFix 类交互诱导](交互诱导钓鱼/README.md)：剪贴板/运行框/资源管理器/OAuth 本地回调等“让用户自己操作”的流程；Windows/macOS/Linux 差异、多语言与品牌伪装、检测与用户教育。
- [协作平台、日历、PDF 与二维码投递](协作平台与多载体投递/README.md)：Teams/Slack 私信、外部租户、Outlook/Google 日历邀请、PDF 内链、二维码海报等绕过邮件网关的载体与日志。
- [浏览器扩展与会话层攻击](浏览器与会话攻击/README.md)：Manifest V3、商店更新供应链、native messaging、会话 Cookie/令牌窃取、恶意扩展权限与检测。
- [防御工具反用与 EDR 削弱](EDR削弱与防御工具反用/README.md)：EDR Freeze、BYOI（滥用 EDR 自身安装器/更新窗口）、安装器与驱动服务滥用、进程挂起而非终止、审计与恢复条件。
- [内核回调、调用栈与硬件断点](内核与调用栈对抗/README.md)：内核回调脱钩与 PatchGuard、硬件断点 hook、Exception handler、间接 syscall + stack spoof、CET/Shadow Stack 兼容性与版本差异。
- [现代 C2 生态与 Profile 演进](现代C2生态/README.md)：Cobalt Strike 4.12（UDC2、drip loading、Sleepmask 入口）、Brute Ratel、Merlin HTTP/2/HTTP/3/QUIC、Mythic v4、Covenant/Pupy 的公开资料与差异。
- [云原生与 SaaS C2 及审计](云原生与SaaS_C2/README.md)：Serverless、API Gateway、CDN/Worker、SaaS API（Slack/Notion/Teams/Dropbox/GitHub）作通道；限速、权限最小化、云端日志与配额。
- [ADCS ESC9–16 与 CA 持久化](ADCS扩展与CA持久化/README.md)：ESC9–16、Certifried、KB5014754、PKINIT UnPAC、DPERSIST/PERSIST、NTAuth 伪造、吊销盲区与修复/检测。
- [Kerberos 与域新机制](Kerberos与域新机制/README.md)：Diamond/Sapphire、U2U、Bronze Bit、dMSA 黄金攻击、SID History、Kerberos relay、MDI SAM-R 强认证利用、SMB 客户端反射（CVE-2025-33073 等公开案例）。
- [混合身份与令牌型凭据](混合身份与令牌/README.md)：ADFS DKM/Golden SAML、AZUREADSSOACC、MSOL DCSync、Syncjacking、PRT、refresh token、device code、MFA fatigue、Cookie 重放。
- [容器/K8s 与云跨账号横向](容器与云横向/README.md)：SA token、exec/port-forward、kubelet、CDK/badPods、云身份联动、AssumeRole 链、托管身份、B2B 来宾。
- [OWASP LLM Top 10 2025 与 Agent 红队](LLM与Agent红队/README.md)：Prompt Injection、Sensitive Information Disclosure、Supply Chain、Data/Model Poisoning、Improper Output Handling、Excessive Agency、System Prompt Leakage、Vector/Embedding Weaknesses、Misinformation、Unbounded Consumption；MCP/工具越权与记忆污染。

<!-- red-candidate-topics:end -->
