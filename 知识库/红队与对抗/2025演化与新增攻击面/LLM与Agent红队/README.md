# OWASP LLM Top 10 2025 与 Agent 红队

本专题回应 RED-HANDOFF 扩展研究方向中「2025–2026 演化与新增攻击面（联网补充）」组的研究问题：Prompt Injection、Sensitive Information Disclosure、Supply Chain、Data/Model Poisoning、Improper Output Handling、Excessive Agency、System Prompt Leakage、Vector/Embedding Weaknesses、Misinformation、Unbounded Consumption；MCP/工具越权与记忆污染。

本页为项目补写的研究专题说明，证据状态为 **文档核对**。正文用于组织资料、核对机制与制定授权环境检查步骤；未归档上游原文，未在真实目标执行，也不把规划、来源报告或静态说明当作实测结论。

## 核心问题拆解

- Prompt Injection、Sensitive Information Disclosure、Supply Chain、Data/Model Poisoning、Improper Output Handling、Excessive Agency、System Prompt Leakage、Vector/Embedding Weaknesses、Misinformation、Unbounded Consumption
- MCP/工具越权与记忆污染

- 记录条件：组件或系统版本、主体与权限、配置来源、触发输入、失败结果和恢复方式。
- 核对面：正常路径、边界输入、拒绝路径、部分成功/超时以及策略或配置变更后的行为。

## 机制与参与方

本组记录 2025–2026 年间新增或加速变化的攻击面，包括交互诱导、协作平台投递、浏览器会话、EDR 削弱、内核与调用栈对抗、现代 C2、云原生 C2、ADCS 后续变体、Kerberos/混合身份以及 AI 代理风险。核对时必须注明资料时间、版本与来源变化，后续结论以最新官方文档和授权实测为准。

| 参与方或组件 | 主要作用 | 核对问题 |
| --- | --- | --- |
| 初始访问与身份 | ClickFix/FileFix/ConsentFix、协作平台、OAuth 与令牌 | 用户交互、租户策略、设备条件与日志 |
| 端点与内核 | EDR Freeze/BYOI、内核回调、硬件断点与堆栈 | 系统版本、PatchGuard、CET 与产品版本 |
| C2 与基础设施 | Cobalt Strike、Brute Ratel、Merlin、Mythic 等 | 版本、profile、传输协议和检测特征 |
| 域与混合身份 | ADCS ESC9–16、Kerberos 新机制、ADFS/Entra Connect | 补丁、证书映射、连接器与审计 |
| AI 与云原生 | OWASP LLM 2025、MCP、Serverless/SaaS C2、跨租户 | 工具权限、日志、配额与数据隔离 |

## 常见失效与判断误区

- 引用二手摘要或截图，未核对官方版本、发布日期和适用条件。
- 把厂商功能名称当成攻击能力，未区分默认配置、许可与前置权限。
- 忽略 2025–2026 期间补丁和策略更新，沿用已失效的行为描述。
- 在非授权环境验证新载体或新漏洞，超出范围与影响控制。

## 观测与取证字段

- 官方发布说明、版本号、补丁日期与公告引用。
- 新载体在邮件/协作/浏览器/终端上的用户交互和日志。
- EDR/内核/云产品的策略、更新、排除项与告警变化。
- C2 与身份组件的配置、证书、审计日志和检测规则版本。

记录时同时保存时间来源、主体标识、对象标识、策略/版本、请求或会话标识和结果；跨主机或跨云调查先校验时钟与时区。日志缺失时先检查采集配置、过滤规则和版本，再判断为未发生。

## 授权环境验证步骤

1. 在隔离环境记录系统/产品/框架版本与资料采集日期。
2. 只复现公开描述的最小无害条件，核对实际日志与拒绝路径。
3. 对照官方修复或缓解措施，验证版本升级前后差异。
4. 记录清理与复核：恢复快照、撤销测试身份并更新资料时效标记。

验证前确认书面授权、隔离环境和快照；只生成合成身份与测试数据。每一步记录前置条件、实际观察、失败分支和恢复结果。

## 资料线索

以下为公开文档、标准或工具的检索线索，正式引用前核对版本、条款与许可：

- MITRE ATT&CK 更新记录与 MITRE 公告
- CISA、Microsoft、Apple、Google 等官方安全公告与文档
- Cobalt Strike、Mythic、Sliver、Merlin 等官方发布说明
- OWASP LLM/Agent 安全指南与公开会议研究（按许可核对）

## 目录关系

- [上级分组](../README.md)
- 本专题属于 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 候选研究方向的交付入口。

## 来源与适用

本页为项目补写内容，采用 MIT 许可；编写日期 2026-12-24，作者 WangWei_CM。材料依据为 RED-HANDOFF 表格中的研究问题及上列公开标准/文档线索，未保存第三方原文；引用或再分发第三方资料时遵循其原许可。
