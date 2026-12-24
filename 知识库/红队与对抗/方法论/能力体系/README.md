# 认可与人才体系对照：NICE 7 类、CSEC2017 8 领域、CISSP 8 域与 CREST/SANS 红队大纲（R-FRM-06）

## 1. 标题与范围

本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 `R-FRM-06` 行，补「NICE 7 类、CSEC2017 8 领域、CISSP 8 域、CREST/SANS 红队课程与认证大纲对照」。五项材料分属不同层级：NICE 是劳动力角色与任务/知识/技能（TKS）框架，CSEC2017 是高等教育课程体系（8 个 Knowledge Areas，任务要求的「8 领域」），CISSP 是通用安全管理认证考试大纲（8 域），CREST 与 SANS 分别提供红队认证与课程大纲。

本文只做原文条款、分类计数与大纲对照，并给出到本库红队/防御章节的落点；不提供真实凭据、真实目标或培训题库，示例占位符统一为 `<ROLE>`、`<KA_ID>`、`<DOMAIN_ID>`、`<OPERATION_ID>`，示例网段仅用 `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`。证据状态：**静态摘录**（NIST SP 800-181、cybedtools、CREST/SANS 页面逐条核对）+ **文档核对**（ISC2 官方页面）。

## 2. 机制与材料拆解

### 2.1 NICE 7 类（SP 800-181，2017）与当前 5 类版本差异

上游 [NIST.SP.800-181.pdf](上游原文/NICE-SP800-181/NIST.SP.800-181.pdf)（*National Initiative for Cybersecurity Education (NICE) Cybersecurity Workforce Framework*, NIST SP 800-181，2017-08）§2.1.1（PDF p15，印刷页 5）原文：

> Categories provide the overarching organizational structure of the NICE Framework. There are seven Categories and all are composed of Specialty Areas and work roles.

§2.1.2 记「There were 31 specialty areas called out in National Cybersecurity Workforce Framework version 1.0 [2] and 32 in National Cybersecurity Workforce Framework version 2.0 [3]」；§2.2 给出组件关系 Category → Specialty Area → Work Role → KSAs & Tasks。附录 B 目录（PDF p9，印刷页 vi）列 7 类：

| 缩写 | 2017 NICE 7 Categories | 与红队/蓝队相关的典型 Specialty Area / 工作 |
| --- | --- | --- |
| SP | Securely Provision | 安全架构、安全工程、组件与软件安全设计 |
| OM | Operate and Maintain | 系统/网络运维、配置与可用性保障 |
| OV | Oversee and Govern | 治理、风险管理、战略与法律/合规、项目管理（对应 `<ROLE>` 授权与 ROE 审批） |
| PR | Protect and Defend | 防御运营、事件响应、漏洞管理与安全分析（蓝队主落点） |
| AN | Analyze | 威胁分析、情报分析、漏洞分析 |
| CO | Collect and Operate | 情报收集与运营、网络行动（含对抗与采集方向） |
| IN | Investigate | 数字取证、事件调查与证据分析 |

**版本差异（必须随对照一起写）**：NIST 当前 [nice-getting-started.html](上游原文/NICE-SP800-181/nice-getting-started.html)「Table 1: NICE Framework Work Role Categories」为 5 类共 42 个 Work Roles：Oversight and Governance (OG) 17、Design and Development (DD) 9、Implementation and Operation (IO) 7、Protection and Defense (PD) 7、Investigation (IN) 2；[nice-current-versions.html](上游原文/NICE-SP800-181/nice-current-versions.html) 注明当前组件版本 `2.2.0 (April 28, 2025)`，结构文档为 NIST SP 800-181 rev. 1（2020-11）；[nice-history.html](上游原文/NICE-SP800-181/nice-history.html) 说明 2024 年 v1.0.0 组件发布时移除两个 Work Role Categories 以与 DoD Cyber Workforce Framework 协调。因此「NICE 7 类」指 2017 版，写岗位映射时须先声明版本。

### 2.2 CSEC2017 8 领域（8 Knowledge Areas）

CSEC2017 官方 PDF（`cybered.acm.org` / ACM 数字资产）在 2026-12-24 抓取时返回 403/202 机器人校验，`csec2017.org` 已非原项目站点；本文采用公开二次上游 `ryanstraight/cybedtools`（提交 `8e1e5066af2155ee443ec4ee0680386b4ecc523f`）中核对 PDF 的封闭词表，原文见 [010-ingest-csec2017.R](上游原文/CSEC2017/010-ingest-csec2017.R) `:59-70`（注释「The 8 Knowledge Areas are a closed vocabulary. Confirmed against PDF.」）与 [csec2017.qmd](上游原文/CSEC2017/csec2017.qmd) `:16-21`（Joint Task Force on Cybersecurity Education: ACM, IEEE-CS, AIS, IFIP；版本 2017 v1.0；许可限教育材料开发）。

| 节 | `<KA_ID>` | Knowledge Area | 与红队/防守的交叉点 |
| --- | --- | --- | --- |
| 4.1 | KA-DATA | Data Security | 数据分类、泄露与完整性保护 |
| 4.2 | KA-SW | Software Security | 应用漏洞与代码审计 |
| 4.3 | KA-COMP | Component Security | 硬件/固件与组件供应链安全 |
| 4.4 | KA-CONN | Connection Security | 网络协议、通信与边界控制 |
| 4.5 | KA-SYS | System Security | 主机、操作系统与身份权限 |
| 4.6 | KA-HUM | Human Security | 社会工程、意识与人员因素 |
| 4.7 | KA-ORG | Organizational Security | 治理、ROE、流程与风险管理 |
| 4.8 | KA-SOC | Societal Security | 法律、合规与关键基础设施影响 |

CSEC2017 的 Knowledge Areas 是课程组织单元（curricular thought-model grouping），不是岗位或技术清单；[csec2017.qmd](上游原文/CSEC2017/csec2017.qmd) `:70` 明确指出「CSEC2017's Knowledge Areas are curricular thought-model groupings, not workforce roles」。

### 2.3 CISSP 8 域（ISC2 官方考试大纲）

上游 [cissp.html](上游原文/ISC2-CISSP/cissp.html)（ISC2 官方 CISSP 页面，2026-12-24 抓取）「WHAT TO EXPECT ON THE CISSP EXAM」列出 Domain 1–8：

| `<DOMAIN_ID>` | 域名 | 本库相关入口 |
| --- | --- | --- |
| Domain 1 | Security and Risk Management | [治理与合规](../../../安全治理与合规/README.md)、[ROE模板.md](../筹划/ROE模板.md) |
| Domain 2 | Asset Security | [数字取证](../../../数字取证/README.md)、[DLP与数据外发](../../../安全治理与合规/DLP与数据外发/README.md) |
| Domain 3 | Security Architecture and Engineering | [安全开发/应用安全工程](../../../安全开发/应用安全工程/README.md)、[密码学基础](../../../安全开发/密码学基础/README.md) |
| Domain 4 | Communication and Network Security | [网络流量](../../../网络流量/README.md)、[TLS与证书](../../../Web安全/TLS与证书/README.md) |
| Domain 5 | Identity and Access Management (IAM) | [身份权限](../../../身份权限/README.md) |
| Domain 6 | Security Assessment and Testing | [测试标准/README.md](../测试标准/README.md)、[应用标准/README.md](../应用标准/README.md) |
| Domain 7 | Security Operations | [检测响应](../../../检测响应/README.md)、[运营/README.md](../运营/README.md) |
| Domain 8 | Software Development Security | [Web安全](../../../Web安全/README.md)、[应用标准/README.md](../应用标准/README.md) |

同页提示：「Effective April 15, 2027, the CISSP exam will be based on a new exam outline.」因此 8 域清单须标注当前版本口径，2027 年考试改版后重新核对。

### 2.4 CREST 红队认证与监管对应

上游 CREST 官方页 [penetration-testing-examinations.html](上游原文/CREST/penetration-testing-examinations.html) 列出认证阶梯：CPSA（CREST Practitioner Security Analyst）、CRT（CREST Registered Penetration Tester）、CCT INF / CCT APP（CREST Certified Tester – Infrastructure / Application）、CCRTS（CREST Certified Red Team Specialist，formerly CCSAS）、CCRTM（CREST Certified Red Team Manager，formerly CCSAM）。

[ccrts.html](上游原文/CREST/ccrts.html) 原文：「The CREST Certified Red Team Specialist (CCRTS) examination assesses the expertise needed to lead a simulated attack informed by relevant threat intelligence and real-world scenarios.」并注明「is a critical requirement by the Bank of England as part of the CBEST accreditation process」。其 Syllabus 分组及对照如下：

| CCRTS 大纲组 | 原文要点 | 本库落点 |
| --- | --- | --- |
| Soft Skills and Assessment Management | 本地法律与行业监管约束（CBEST、TIBER-EU、DORA）、法律/伦理/后勤/财务约束 | [TLPT/README.md](../TLPT/README.md)、[ROE模板.md](../筹划/ROE模板.md) |
| Core Technical Skills | 云与本地网络、应用协议、文档/配置/情报解读、密码学、审计数据辅助攻击路径 | [基础设施命令卡](../../基础设施命令卡/README.md)、[云与容器](../../../云与容器/README.md) |
| Reconnaissance | 主动/被动/历史 DNS、DNS 配置错误、信息收集的法律边界、云侦察 | [OSINT检查卡](../../../数字取证/开源信息调查/命令卡/README.md)、[模型映射.md](../模型对照/模型映射.md) |
| Implants | 植入体设计、评估、配置与定制；公开框架选型；网络桥接与风险评估替代 | [免杀与终端规避](../../../检测响应/免杀与终端规避/README.md)（仅限授权靶场） |
| Initial Access | 依据威胁情报模拟初始访问、C2 框架投递、面向互联网与云资产的利用 | [基础设施命令卡](../../基础设施命令卡/README.md)、[运营/README.md](../运营/README.md) |
| Lateral Movement & Privilege Escalation | AD 域/联邦/证书服务、Kerberos 与证书攻击、SSO、票据重放、Windows/macOS 软件清点 | [身份权限/凭据获取与身份攻击](../../../身份权限/凭据获取与身份攻击/README.md)、[横向移动机制](../../../网络流量/网络与内网移动/横向移动机制/README.md) |
| Evasion | 白名单绕过、living off the land、限速与减少不必要连接/日志条目 | [检测响应/免杀与终端规避](../../../检测响应/免杀与终端规避/README.md)、[OPSEC检查表.md](../基础设施/OPSEC检查表.md) |

[red-teaming.html](上游原文/CREST/red-teaming.html) 与 [TLPT/README.md](../TLPT/README.md) 的 CBEST/STAR 口径对应：CREST 同时是 CBEST 认证与考试机构。

### 2.5 SANS 红队课程大纲

上游 SANS 课程页 [SEC565-red-team-operations-adversary-emulation.html](上游原文/SANS/SEC565-red-team-operations-adversary-emulation.html) 为 *SEC565: Red Team Operations and Adversary Emulation*（注意课程编号已重排，页面对应当前 SEC565），Course Syllabus 六节：

1. Planning Adversary Emulation and Threat Intelligence（含「Unified kill chain and attack mapping」「MITRE® ATT&CK framework implementation」、威胁情报与战略规划）；
2. Attack Infrastructure and Operational Security（C2 基础设施、重定向器、OPSEC、VECTR 监控）；
3. Getting In and Staying In（载荷工程、初始访问、持久化与提权链）；
4. Active Directory Attacks and Lateral Movement（域信任、认证绕过、证书服务、委派、跨林横向）；
5. Obtaining the Objective and Reporting（数据库、数据外发、影响演示、红队度量与报告）；
6. Immersive Red Team Capture-the-Flag（综合演练）。

[SEC665-advanced-red-team-operations.html](上游原文/SANS/SEC665-advanced-red-team-operations.html) 为 *SEC665: Advanced Red Team Operations*（页面标注 SEC665，面向更 hardened 环境与进阶红队操作员，目标岗位含 Red Team Operator、Purple Team Operator、Red Team Developer）。两者与 CREST CCRTS 在「情报驱动—基础设施/OPSEC—初始访问—AD 横向—目标达成与报告」上高度对应，但 SANS 是课程与实验环境、CREST 是认证考试与监管认可资质，不能互相替代。

### 2.6 四类体系横向对照

| 维度 | NICE（2017 7 类） | CSEC2017（8 KA） | CISSP（8 域） | CREST / SANS |
| --- | --- | --- | --- | --- |
| 主体 | 美国 NIST / NICE | ACM/IEEE-CS/AIS/IFIP 联合工作组 | ISC2 | CREST (International) / SANS Institute |
| 用途 | 岗位、TKS 与人才规划 | 本科/研究生课程与知识单元设计 | 通用安全管理认证考试 | 红队/渗透测试实操认证与培训 |
| 红队位置 | CO/AN/PR 等类别中的工作角色 | HUM/ORG/SYS/CONN 等知识单元交叉 | Domain 6（评估与测试）、Domain 7（运营） | CCRTS/CCRTM、SEC565/SEC665 直接面向红队 |
| 监管衔接 | DoD 8140 等招聘与岗位口径（详见 NIST 页面） | 教育材料开发许可限制 | 安管岗位通用资质 | CBEST/TIBER-EU/DORA 认可（见 CBEST 指南与 CCRTS 页） |
| 版本注意 | 当前组件 v2.2.0 已并为 5 类 42 角色 | 官方 PDF 本次未取得，以 cybedtools 二次词表核对 | 2027-04-15 新考纲将生效 | CREST 考试名称已由 CCSAS/CCSAM 改为 CCRTS/CCRTM；SANS 课程编号已重排 |

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 岗位与授权匹配 | 人员角色表、`<ROLE>` 与 ROE 签字名单、CREST 证书编号与有效期 | 持证不等于具备项目授权；按 `<OPERATION_ID>` 核对名单与证书状态，不公开个人身份信息 |
| 培训/认证与实操边界 | 课程实验环境清单、靶场拓扑与隔离证明、实操操作日志 | 课程实验与真实生产授权不可混用；SANS/CREST 大纲只用于能力映射，不作为对真实目标的授权 |
| 监管框架对应 | CBEST/TIBER-EU/DORA 资质要求、TIP/RTT 认证、TM 无异议记录 | 不同辖区互认条件不同；按 [TLPT/README.md](../TLPT/README.md) 逐项核对，不凭证书名称推定可跨辖区 |
| 版本漂移 | NICE 7 类 vs 5 类、CISSP 2027 新考纲、CREST CCSAS→CCRTS、SANS SEC564/565→SEC565/665 | 旧文档中的课程/类别编号易与现行版本冲突；引用时写明版本与核对日期 |
| 覆盖度量 | 角色—任务—TKS 或 KA—知识点覆盖矩阵、培训与演练记录 | 覆盖矩阵是规划工具而非能力实测；须与实际授权演练结果分开记录 |
| ATT&CK 映射 | 仅按大纲中明确的技术动作映射 | NICE/CSEC2017/CISSP 均非 ATT&CK 技术清单；CREST/SANS 大纲中的具体技术 ID **写卡时核对** 对应 ATT&CK 版本 |

## 4. 来源与许可

- **证据状态**：`静态摘录`（NIST SP 800-181、cybedtools 词表、CREST/SANS 页面逐条核对），`文档核对`（NIST NICE 资源中心与 ISC2 页面）。
- **NICE**：NIST，*NIST SP 800-181*（2017-08），<https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-181.pdf>，库内 [NIST.SP.800-181.pdf](上游原文/NICE-SP800-181/NIST.SP.800-181.pdf)；当前版本说明见 [nice-getting-started.html](上游原文/NICE-SP800-181/nice-getting-started.html)、[nice-current-versions.html](上游原文/NICE-SP800-181/nice-current-versions.html)、[nice-history.html](上游原文/NICE-SP800-181/nice-history.html)（<https://www.nist.gov/itl/applied-cybersecurity/nice/nice-framework-resource-center>）；取得 2026-12-24；美国政府作品，公共领域。
- **CSEC2017（二次上游）**：`ryanstraight/cybedtools` 提交 `8e1e5066af2155ee443ec4ee0680386b4ecc523f`，<https://github.com/ryanstraight/cybedtools>，库内 [010-ingest-csec2017.R](上游原文/CSEC2017/010-ingest-csec2017.R)、[csec2017.qmd](上游原文/CSEC2017/csec2017.qmd)、[cybedtools-LICENSE](上游原文/CSEC2017/cybedtools-LICENSE)；取得 2026-12-24；cybedtools 许可见其 LICENSE（MIT，独立归档，不并入自写 MIT 内容）；CSEC2017 原版权归 ACM/IEEE/AIS/IFIP，仅允许用于教育材料与课程开发（转述自 [csec2017.qmd](上游原文/CSEC2017/csec2017.qmd) `:21`）。官方 PDF 未取得：`acm.org` 403、`ieee.org` 202、<https://cybered.acm.org/> 机器人校验，<https://csec2017.org/> 已非原项目站点；本文不伪造官方原文或许可文本。
- **CISSP**：ISC2，<https://www.isc2.org/Certifications/CISSP>，库内 [cissp.html](上游原文/ISC2-CISSP/cissp.html)；取得 2026-12-24；版权归 ISC2，未声明开放内容许可，**独立归档，不并入自写 MIT 内容**。
- **CREST**：CREST (International)，<https://www.crest-approved.org/skills-certifications-careers/crest-certified-red-team-specialist/>、<https://www.crest-approved.org/skills-certifications-careers/penetration-testing-examinations/>、<https://www.crest-approved.org/cyber-service-categories/red-teaming/>，库内 [CREST/](上游原文/CREST/)；取得 2026-12-24；`© Copyright 2026 CREST (International)`，未声明开放内容许可，**独立归档，不并入自写 MIT 内容**。
- **SANS**：SANS Institute，<https://www.sans.org/cyber-security-courses/red-team-operations-adversary-emulation>、<https://www.sans.org/cyber-security-courses/advanced-red-team-operations>，库内 [SANS/](上游原文/SANS/)；取得 2026-12-24；版权归 SANS Institute，网站 robots.txt 声明 `ai-train=no`，**独立归档，不并入自写 MIT 内容**。
- **本项目补写**：横向对照表、落点映射与检测核对表为原创内容，采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- **适用条件**：仅用于离线检索、人才培养与授权演练岗位规划；认证与课程大纲随发布方更新，报考或采购前须核对最新版本；上游校验见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

相关入口：[红队与对抗](../../../README.md)、[模型映射.md](../模型对照/模型映射.md)、[TLPT/README.md](../TLPT/README.md)、[应用标准/README.md](../应用标准/README.md)。
