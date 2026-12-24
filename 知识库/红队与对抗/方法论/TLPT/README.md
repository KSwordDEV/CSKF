# TLPT 监管框架：TIBER-EU 2025、CBEST、STAR-FS 与 DORA TLPT（R-FRM-04）

## 1. 标题与范围

本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 `R-FRM-04` 行，补「TIBER-EU 2025 版（准备/测试/收尾+TI 与紫队指南）、CBEST、STAR-FS、DORA TLPT 的流程、角色与交付模板」。四者同属「威胁情报驱动的渗透测试」（Threat Led Penetration Testing, TLPT）谱系：TIBER-EU 是欧盟框架及 DORA TLPT 的操作手册，CBEST 是英国监管主导的评估框架，STAR-FS 是 CREST 面向金融业的认证测试口径，DORA 是欧盟法规层要求。

本文只做流程、角色、交付模板与许可的原文核对，不提供针对真实金融机构的攻击步骤、真实情报源或真实目标；示例占位符统一为 `<ENTITY>`、`<TEST_CODE_NAME>`、`<CIF_ID>`、`<FLAG_ID>`、`<TIP>`、`<RTT>`、`<TM>`、`<CTL>`，示例网段仅用 `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`。证据状态：**静态摘录**（ECB、BoE 官方 PDF 逐页核对）+ **文档核对**（CREST 公开页面与 ECB 发布页）。

## 2. 机制与材料拆解

### 2.1 TIBER-EU 2025：三强制阶段、五角色与交付链

上游 [TIBER-EU_Framework_2025.pdf](上游原文/ECB-TIBER-EU/TIBER-EU_Framework_2025.pdf)（*TIBER-EU Framework*, January 2025，65 页；发布页 [tiber-eu-index.html](上游原文/ECB-TIBER-EU/tiber-eu-index.html)）§5.1（PDF p24，印刷页 23）原文：

> The TIBER-EU test process consists of three mandatory phases, namely the preparation phase, the testing phase and the closure phase.

§1（PDF p3，印刷页 2）定义：「The Framework for Threat Intelligence-based Ethical red teaming (TIBER-EU) provides a uniform and high-quality standard for implementing realistic intelligence-led red team tests on live production systems throughout (and beyond) the European Union」，并明确测试针对关键或重要功能（CIFs）及其支撑的人员、流程与技术；§1（PDF p5，印刷页 4）强调「The test will not result in a 'pass or fail'」。

| 阶段 | 过程步骤与原文位置 | 主要交付物/模板 |
| --- | --- | --- |
| Preparation（§6，PDF p26–33） | 四步：Notification、Initiation、Scoping、Procurement；可并行。「The preparation phase lasts no longer than six months from the starting date highlighted in the notification」（PDF p27，印刷页 26） | Initiation documents（项目章程、高层计划、`<TEST_CODE_NAME>`、安全通信渠道，通知后 ≤3 个月交 TM）；Scope Specification Document（SSD，列 CIF、支撑系统与 `<FLAG_ID>`，通知后 ≤6 个月交 TM）；TIP/RTT 采购合同 |
| Testing — TI 与场景（§7，PDF p35–41） | 两步：TI collection and scenario creation、creation of the Targeted Threat Intelligence Report (TTIR)；TIP 收集 target intelligence 与 threat intelligence，形成覆盖全部在范围 CIF 的高层场景并经场景选择会议确定 | Targeted Threat Intelligence Report（TTIR，TM 批准后作为 RTTP 基础；指南见 [TIBER-EU_TTIR_Guidance_2025.pdf](上游原文/ECB-TIBER-EU/TIBER-EU_TTIR_Guidance_2025.pdf)） |
| Testing — Red team testing（§8，PDF p43–48） | 两步：Red Team Test Plan (RTTP) creation、active testing。「After approval of the test plan by the CT and the TM, the active testing process step starts. During the active testing, the RTT aim to reach all the flags, as defined in the test plan.」 | Red Team Test Plan（RTTP，指南见 [TIBER-EU_RTTP_Guidance_2025.pdf](上游原文/ECB-TIBER-EU/TIBER-EU_RTTP_Guidance_2025.pdf)）；活动日志与周会更新 |
| Closure（§9，PDF p50–58） | RTTR（主动测试结束后 4 周内交 CT）→ BTTR（≤10 周，蓝队把自身动作与 RTT 动作对齐）→ Replay → Purple Teaming → 360° feedback → Test Summary Report 与 Remediation Plan → Attestation | Red Team Test Report、Blue Team Test Report、Test Summary Report（指南见 [TIBER-EU_Test_Summary_Report_Guidance_2025.pdf](上游原文/ECB-TIBER-EU/TIBER-EU_Test_Summary_Report_Guidance_2025.pdf)）、Remediation Plan、Attestation；时间口径见 §9.1（第一部分 ≤10 周，第三部分 ≤8 周） |

§3（PDF p13，印刷页 12）列五类核心干系人：TIBER Cyber Team(s) (TCT) 与 Test Manager (TM)、Control Team (CT) 与 Control Team Lead (CTL)、Blue Team (BT)、Threat Intelligence Provider (TIP)、Red Team Testers (RTT)。§1（PDF p5）另列被测试实体（负责端到端管理与风险控制）、TIBER authority 与 TIP/RTT；§10 RACI 矩阵（PDF p60–61，印刷页 59–60）逐项给出 Responsible / Accountable / Consulted / Informed（例如 SSD 由 CTL 负责、实体管理层问责、TIBER authority 与 TM 咨询；RTTR 由 RTT 负责、CTL 问责；Purple Teaming exercise 由 RTT/BT/CTL 共同负责）。

TI 与紫队两份专项指南：

- [TIBER-EU_TTIR_Guidance_2025.pdf](上游原文/ECB-TIBER-EU/TIBER-EU_TTIR_Guidance_2025.pdf)（January 2025，20 页）§2 规定 TTIR 必需内容，§3.1–3.3 覆盖 Generic Threat Landscape (GTL)、威胁与目标情报收集、场景起草，§4 给出起草格式。
- [TIBER-EU_Purple_Teaming_Guidance_2025.pdf](上游原文/ECB-TIBER-EU/TIBER-EU_Purple_Teaming_Guidance_2025.pdf)（January 2025，18 页）目录列 §1.3 Location within testing process、§2 Requirements for purple teaming、§3.2 测试阶段有限紫队、§3.3 收尾阶段紫队、§3.4 紫队类型；与框架 §9 的 Replay/Purple Teaming 步骤对应。

### 2.2 CBEST 2024：四阶段与监管/认证角色

上游 [CBEST_Implementation_Guide_2024.pdf](上游原文/BoE-CBEST/CBEST_Implementation_Guide_2024.pdf)（*Implementation Guide for CBEST participants: 2024 update*, Bank of England / PRA，59 页；发布页 [cbest-implementation-guide.html](上游原文/BoE-CBEST/cbest-implementation-guide.html)）§4（PDF p14，Page 14）原文：

> The CBEST assessment process consists of four phases of work, as shown in Figure 3.

| 阶段 | 原文要点 | 主要输出 |
| --- | --- | --- |
| 1 Initiation | 启动、建立范围、采购 TISP/PTSP（§6：Launch、Engagement、Scoping、Procurement） | Project Initiation Document (PID，含风险管理计划)、范围与合同 |
| 2 Threat Intelligence | 产出核心情报交付物、形成威胁场景并起草 Penetration Test Plan（§7：Direction、Intelligence、Validation、Assessment） | Targeting Report、Threat Intelligence Report、TI 成熟度评估输入 |
| 3 Penetration Testing | 针对支撑各在范围 IBS 的系统与服务规划、执行、复核情报驱动渗透测试；评估 TI 成熟度与 Detection & Response 能力（§8：PT Planning、Execution、Assessment、Review） | Penetration Test Plan、最终 Penetration Test Report、D&R Capability Assessment、TI Maturity Assessment (TIMA) |
| 4 Closure | 定稿 Remediation Plan、对 TI/PTSP 进行 Debrief、监管监督整改执行（§9：Remediation、Debrief、Supervision；§10 Post CBEST: thematic analysis） | Remediation Plan（使用 CBEST Remediation Plan Template）、Debrief 记录、监管匿名化主题报告 |

角色（§3.2，PDF p8–13）：Regulator（PRA/FCA/FMID，监管主导并监督）、Control Group (CG) 与 Control Group Chair (CGC)（由被评估 firm/FMI 任命，负责端到端交付、保密与 QA，成员按 need-to-know 限制）、Threat Intelligence service provider (TISP)（须 CBEST 认证，日常对接为 CREST Certified Threat Intelligence Manager, CCTIM）、Penetration Test service provider (PTSP)（须 CBEST 认证，日常对接为 CREST Certified Simulated Attack Manager, CCSAM），以及 NCSC Early Warning Service (EWS) 登记核对。§3.2.2/3.2.3/3.2.4 要求保密性破坏时 CG 立即报告监管（PDF p11）。许可：PDF p5 明示 `© 2024 Bank of England`，`Creative Commons Attribution 4.0 International Licence`。

### 2.3 STAR-FS 与 CREST STAR

CREST 官方 [red-teaming.html](上游原文/CREST/red-teaming.html) 对 STAR 的定义原文：

> CREST Simulated Target Attack and Response (STAR) intelligence-led penetration tests use threat intelligence to deliver these attack simulations to assure organisations that they have appropriate countermeasures and responses to sophisticated and persistent attacks.

同页列出 CREST Certified Red Team Specialist (CCRTS) 与监管框架的对应关系；[cbest.html](上游原文/CREST/cbest.html) 是 CREST 的 CBEST 成员页。STAR-FS（面向金融服务的 STAR 变体）原版规范由 Shared Assessments 托管，**上游原文未取得**：`https://www.sharedassessments.org/starfs` 返回 Microsoft Entra 登录跳转页，未获取可核对的正文与许可；本文不补写 STAR-FS 的条款或模板，只记录 CREST 对 STAR 的公开表述与上述访问边界。

### 2.4 DORA TLPT：法规要求与 TIBER-EU 的合规关系

上游 [Adopting_TIBER-EU_DORA_2024.pdf](上游原文/ECB-DORA/Adopting_TIBER-EU_DORA_2024.pdf)（ECB，September 2024，4 页）PDF p1 与 p3 原文：

> DORA is an EU Regulation that entered into force on 16 January 2023 and will apply as of 17 January 2025, after which competent authorities will need to guide and manage the performance of TLPT for designated financial entities in their jurisdictions.

> DORA requires the regulatory technical standards on TLPT to be developed in accordance with the TIBER-EU framework. ... The core requirements for DORA TLPT and the TIBER-EU framework are therefore identical. This means that financial entities completing a test under a national or European-level implementation of the TIBER-EU framework will, assuming they fulfill the formal TLPT-related requirements set by the competent authorities, be DORA TLPT-compliant.

[框架 §1](上游原文/ECB-TIBER-EU/TIBER-EU_Framework_2025.pdf)（PDF p4，印刷页 3）明确：使用 TIBER-EU 履行 DORA TLPT 时，相应「TLPT authorities」视为 TIBER authorities；PDF p16 脚注 11 指出 DORA 认定的重要信用机构不得使用内部测试人员；PDF p54–55 脚注指出报告还须送交相应主管机关（若其本身不是 TIBER authority）。PDF p4 的 2024 年论文另说明紫队等最佳实践已成为 DORA TLPT 的强制项。

**原文缺口**：Regulation (EU) 2022/2554 与 TLPT RTS 的 EUR-Lex 全文接口在 2026-12-24 返回 HTTP 202 空响应（自动化访问受限），故本文不逐条引用 DORA 法条编号；法条级核对见「仍未覆盖的缺口」。

### 2.5 库内衔接与交付模板字段骨架

- 计划、授权与去冲突：[ROE模板.md](../筹划/ROE模板.md)、[测试计划.md](../筹划/测试计划.md)、[运营/README.md](../运营/README.md)；模型定位见 [模型映射.md](../模型对照/模型映射.md)。
- 操作日志与收尾：[行动日志.md](../../基础设施命令卡/行动日志.md)、[清理撤收.md](../../基础设施命令卡/清理撤收.md)、[报告与复测.md](../../基础设施命令卡/报告与复测.md)。
- TLPT 交付文档最小字段骨架（以占位符记录，不写入真实实体或情报）：

| 模板 | 最小字段（占位符） |
| --- | --- |
| Initiation / PID | `<ENTITY>`、`<TEST_CODE_NAME>`、`<CTL>`、`<TM>`、高层计划三阶段截止日、安全通信渠道、内部/外部 RTT 选择、风险管理计划 |
| SSD | `<CIF_ID>`、支撑系统与服务清单、`<FLAG_ID>`、未纳入 CIF 的理由、管理层批准与 TM/监管验证状态 |
| TTIR | GTL 依据、目标情报与威胁情报来源分层、候选威胁参与者与 TTP、覆盖全部在范围 CIF 的高层场景、TM 批准记录 |
| RTTP / PT Plan | 选定场景、`<FLAG_ID>` 达成判据、测试窗口与停止条件、风险缓解、RTT 资质与授权范围、CT/TM 批准记录 |
| RTTR / BTTR / TSR / Remediation Plan | 事件时间线、检测与响应对齐、发现与风险评级、整改责任人与期限、360° 反馈与 attestation 状态 |

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 保密性与去冲突 | `<TEST_CODE_NAME>` 知情名单、CG/CT 名单、事件工单升级时间、`<CTL>` 与 `<TM>` 确认记录 | 未确认的告警先按真实事件走正常响应；监管框架要求「先报告、后去冲突」，不得把疑似演习当噪声过滤 |
| 范围与 flag 判据 | SSD 中 `<CIF_ID>`/`<FLAG_ID>`、授权网段 `192.0.2.0/24`、时间窗 UTC | `<FLAG_ID>` 达成只代表场景完成，不等于控制失效或真实数据外泄；与 ROE 禁止项分别核对 |
| 生产系统风险控制 | 风险管理计划、备份与回滚记录、业务影响告警、紧急停止记录 | TIBER-EU/CBEST 针对 live production，正常业务变更会与测试动作混杂；靠变更单与双人复核区分 |
| 蓝队检测对齐 | BTTR 时间线、告警源、检测延迟、RTTR 动作序列、Replay/Purple Teaming 记录 | 蓝队「未检出」可能是日志采集缺口而非检测能力不足；核对日志留存与覆盖后再下结论 |
| 第三方与资质 | TIP/RTT 的合同、CREST/CBEST/TIBER 认证与人员资质（如 CCTIM/CCSAM/CCRTS）、NCSC EWS 登记状态 | 资质证书过期或分包未审批会造成合规缺口；与采购记录、TM 无异议记录交叉核对 |
| 报告与整改闭环 | RTTR/BTTR/TSR 提交时限、Remediation Plan 版本、主管机关报送记录、attestation | 整改计划定稿不等于整改完成；监管监督与再测结果须单独留痕 |
| ATT&CK 映射 | 仅按已批准场景中实际执行的技术映射 | 场景描述中的 TTP 未必都被执行；具体技术 ID **写卡时核对** 对应 ATT&CK 版本 |

## 4. 来源与许可

- **证据状态**：`静态摘录`（TIBER-EU 2025 与 CBEST 2024 官方 PDF 逐页核对），`文档核对`（ECB 发布页、CREST 公开页）。
- **TIBER-EU**：ECB 与欧盟各国央行，*TIBER-EU Framework*（January 2025），原始地址 <https://www.ecb.europa.eu/press/intro/publications/pdf/ecb.tiber_eu_framework_2025~b32eff9a10.en.pdf?0309990e5e167a47ca4748370a949064>，库内 [TIBER-EU_Framework_2025.pdf](上游原文/ECB-TIBER-EU/TIBER-EU_Framework_2025.pdf) 与四份 2025 年指南、[tiber-eu-index.html](上游原文/ECB-TIBER-EU/tiber-eu-index.html)；取得 2026-12-24；ECB 版权页标 `ECB-RESTRICTED`（公开下载版本），无开放内容许可声明，**独立归档，不并入自写 MIT 内容**。
- **DORA TLPT**：ECB，*Adopting TIBER-EU will help fulfil DORA requirements*（September 2024），原始地址 <https://www.ecb.europa.eu/press/intro/publications/pdf/ecb.miptopical240926.en.pdf>，库内 [Adopting_TIBER-EU_DORA_2024.pdf](上游原文/ECB-DORA/Adopting_TIBER-EU_DORA_2024.pdf)；取得 2026-12-24；ECB 发布材料，未声明开放内容许可，**独立归档，不并入自写 MIT 内容**。
- **CBEST**：Bank of England / PRA，*Implementation Guide for CBEST participants: 2024 update*，原始地址 <https://www.bankofengland.co.uk/-/media/boe/files/financial-stability/financial-sector-continuity/cbest-implementation-guide.pdf>，库内 [CBEST_Implementation_Guide_2024.pdf](上游原文/BoE-CBEST/CBEST_Implementation_Guide_2024.pdf)；取得 2026-12-24；许可 CC BY 4.0（`© 2024 Bank of England`）。
- **CREST**：CREST (International)，[red-teaming.html](上游原文/CREST/red-teaming.html) 与 [cbest.html](上游原文/CREST/cbest.html)，原始地址 <https://www.crest-approved.org/cyber-service-categories/red-teaming/>、<https://www.crest-approved.org/membership/cbest/>；取得 2026-12-24；`© Copyright 2026 CREST (International)`，未声明开放内容许可，**独立归档，不并入自写 MIT 内容**。
- **STAR-FS 与 DORA 法条**：STAR-FS 原始规范需 Microsoft Entra 登录（未取得）；EUR-Lex 法条页返回 202 空响应（未取得），正文不伪造条款、许可或 commit。
- **本项目补写**：阶段/角色/交付模板对照表、字段骨架与检测核对表为原创内容，采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- **适用条件**：仅用于离线检索与授权合规方案设计；监管要求随辖区与版本变化，实施前须以主管机关最新正式文本核对；上游校验见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

相关入口：[红队与对抗](../../../README.md)、[模型映射.md](../模型对照/模型映射.md)、[测试标准/README.md](../测试标准/README.md)、[能力体系/README.md](../能力体系/README.md)。
