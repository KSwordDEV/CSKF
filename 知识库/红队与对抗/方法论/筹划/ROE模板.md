# 红队 ROE 与授权模板（R-ENG-01）

## 1. 标题与范围

本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 `R-ENG-01` 行，补「客户级 ROE 与授权模板：范围/禁止项/时间窗/紧急停止/回滚/数据处置/法律与合规字段，附填写示例」。模板基于 RedTeam.Guide 的公开 ROE 模板与 ROE 规划页，并补写时间窗、停止码、回滚与数据处置字段。适用前提：客户、系统所有者与红队三方书面授权；仅用于授权演习与隔离靶场，不提供针对真实第三方的操作步骤，不写真实名称、电话、邮箱、凭据或生产地址。占位符统一为 `<ORG_LABEL>`、`<ENGAGEMENT_ID>`、`<AUTHORIZER>`、`<TRUSTED_AGENT>`、`<RED_LEAD>`、`<WHITE_CELL>`、`<CONTACT>`、`<STOP_WORD>`、`<TARGET_CIDR>`、`<EXCLUDED_CIDR>`、`<DOMAIN>`、`<OWNER>`、`<LEGAL_REF>`，示例仅用 `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`、`lab.test`。

证据状态：**文档核对**。只核对 RedTeam.Guide 公开 ROE 模板与规划页条款，未签署真实授权，未运行任何工具，不写实测结论。

## 2. 机制与材料拆解

### 2.1 上游 ROE 定位与治理要求

[`roe-planning.html`](上游原文/文档/roe-planning.html) 对 ROE 的定义原文：

> The Rules of Engagement establish the responsibility, relationship, and guidelines between the Red Team, the network owner, the system owner, and any stakeholders required for engagement execution. This document governs the entire process of a Red Team and must be adhered to during the execution of an engagement. Deviation from the rules established in the ROE must be approved by all parties prior to execution.

同页列出 ROE 主文档与附件的分工：主文档写红队方法论、活动类型概述、可用软硬件类型、推荐的去冲突流程、威胁等级、各职能组（ECG、White Cell、Training Audience 等）职责、适用法律（如 FERPA、HIPAA、HITECH Act、SOX、GLBA）、适用行业标准（如 PCI DSS）、法律责任声明；单个演习的细节放附件，至少包括目标组织、联系名单、目标、目标空间、授权与限制动作、追加活动审批流程与联系人。

审批与变更要求（同页原文要点）：

> The ROE must be updated when the target space, authorized actions, objectives, or scope are changed. ... The final ROE must be approved by a Trusted Agent in senior management of the target environment.

[`roe_template.html`](上游原文/文档/roe_template.html) 的模板目录结构为：Executive Summary、Rules of Engagement Introduction（Purpose/References/Scope/Definitions）、Rules of Engagement and Support Agreement、Authorization Approval、Appendix A（Target Environment）、Appendix B（Points of Contact）、Appendix C（Red Team Methodology）、Appendix D（Engagement Objectives）、Appendix E（Threat Profile）。摘要页要求列出目标、明确限制、授权目标空间与活动类型，并由客户、系统所有者与红队签署确认权限。

### 2.2 客户级 ROE 字段模板（补写扩展项标「补」）

| 区块 | 必填字段 | 来源/说明 |
| --- | --- | --- |
| 基本信息 | `<ENGAGEMENT_ID>`；客户 `<ORG_LABEL>`；版本号与定稿 SHA-256；签署日期；关联测试计划与威胁画像 | 模板 Executive Summary；哈希核对见 [ROE核对.md](../../基础设施命令卡/ROE核对.md) |
| 授权与签署 | 授权方 `<AUTHORIZER>`、系统所有者、可信代理 `<TRUSTED_AGENT>`、红队负责人 `<RED_LEAD>`、白队 `<WHITE_CELL>`；授权书编号与范围 | 模板 Authorization Approval；主文档与附件均由可信代理最终审批 |
| 目的与引用 | 演习目标、要回答的问题、引用法律/合同/标准 `<LEGAL_REF>`、术语定义 | 模板 Purpose/References/Definitions；适用法律与行业标准列在 ROE 主文档 |
| 范围（授权目标空间） | 网段 `<TARGET_CIDR>`（示例 `192.0.2.0/24`）、域名 `<DOMAIN>`（示例 `lab.test`）、云租户/账号占位符、物理区域；明确「仅列出的范围」 | 模板附录 A；范围外一律禁止 |
| 排除项（禁止目标） | `<EXCLUDED_CIDR>`（示例 `203.0.113.0/24`）、关键业务系统、生产数据库、医疗/应急/支付等指定区域、第三方托管系统 | 模板 Appendix A Restricted Hosts/Areas；`roe_template.html` 示例中的 Restricted/Authored 列表 |
| 时间窗（补） | 起止 UTC 时间、维护窗口、每日可操作时段、超窗自动停止规则、时区与时钟基准 | 本项目补写；与 [测试计划.md](测试计划.md) 里程碑一致 |
| 允许动作 | 侦察、初始访问、权限维持、横向移动、数据访问等类别及边界；允许使用的工具清单 | 模板附录 C/D；示例性活动仅作范围说明 |
| 禁止动作 | 不修改/删除运营用户数据；不做拒绝服务（除非明确批准）；不使用未批准工具；不损坏系统或网络；不攻击范围外资产；账号只增改禁用不删除 | [`roe_template.html`](上游原文/文档/roe_template.html) 原文硬限制 |
| 紧急停止（补） | 停止口令 `<STOP_WORD>`、触发条件（真实业务影响、范围漂移、真实事件、监管/投诉）、停止联络链、确认回复方式、恢复条件 | 本项目补写；优先级高于演习目标 |
| 回滚与清理（补） | 系统改动清单模板、每类改动的回滚步骤与责任人、清理时限、清理后复核方法与证据 | 本项目补写；与 [清理撤收.md](../../基础设施命令卡/清理撤收.md) 对应 |
| 数据处置（补） | 可采集的数据类型、禁止采集项（密码明文、真实个人信息、生产业务数据等）、加密存储位置、保存期限、脱敏要求、归还/销毁方式与证明 | 本项目补写；报告不归因到具体个人 |
| 沟通与报告 | 更新节奏与触发条件、每日 SITREP、升级路径、报告/简报模板、交付物清单 | 模板 Support Agreement 与 [`red-team-checklist.html`](上游原文/文档/red-team-checklist.html) |
| 去冲突 | 事件上报走正常流程；客户/系统所有者 POC 联系红队 POC 确认是否演习活动；确认结果留痕 | [`roe_template.html`](上游原文/文档/roe_template.html) 去冲突条款 |
| 联系人 | 附录 B 角色占位符：Engagement Director、Trusted Agent、White Cell Lead、Emergency Contact、Red Team Lead；不写真实姓名与号码 | 模板附录 B |

### 2.3 填写示例（占位符与文档网段）

```text
ENGAGEMENT_ID: <ENGAGEMENT_ID>
客户: <ORG_LABEL>（文档示例：Example Org）
版本: v1.0 ｜ 定稿 SHA-256: <ROE_SHA256> ｜ 签署日期: <YYYY-MM-DD>
授权方: <AUTHORIZER> ｜ 可信代理: <TRUSTED_AGENT> ｜ 红队负责人: <RED_LEAD> ｜ 白队: <WHITE_CELL>

目标范围: 192.0.2.0/24（测试网段）、lab.test（测试域名）
排除项: 203.0.113.0/24、生产数据库、应急/医疗/支付相关主机
时间窗: 2027-01-10T00:00:00Z 至 2027-01-14T23:59:59Z（仅工作日 01:00–09:00 UTC）
允许动作: 侦察、凭据访问测试、单机持久化测试、内网横向测试（限白名单资产）
禁止动作: 拒绝服务、删除用户数据、范围外扫描、未批准工具、真实数据外传
紧急停止: 口令 <STOP_WORD>；联系人 <CONTACT>；触发后 5 分钟内停止全部活动并书面确认
回滚时限: 每步改动 24 小时内回滚；收尾前全部复核并留存 <EVIDENCE_ID>
数据处置: 仅保存脱敏后的命令摘要与检测对照；原始证据加密保存 30 天后销毁，由 <OWNER> 确认
去冲突: 蓝队按正常事件流程上报，由 <TRUSTED_AGENT> 或 <WHITE_CELL> 与 <RED_LEAD> 核对
适用法律/标准: <LEGAL_REF>（按客户所在司法辖区与行业由法务补充）
```

### 2.4 填写与审批核对顺序

1. 先由客户、法务与红队确认法律/合同字段 `<LEGAL_REF>`、适用行业标准与禁止采集的数据类型，缺项不得进入签署。
2. 目标空间与排除项按资产清单逐项核对；网段之外显式拒绝，域名与第三方托管资产单列。
3. 时间窗、`<STOP_WORD>`、升级联系人必须由双方至少双人确认并在开工前演练一次停止通知。
4. 定稿后计算 SHA-256 并在开工前复核；任何范围/动作/目标变更按新版本重新审批，不用口头批准覆盖文档。
5. 报告与证据保存遵守数据处置字段；报告中只出现占位符、脱敏字段与 `<EVIDENCE_ID>`。

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 授权版本不一致 | ROE 文件哈希、签署日期、变更记录 | 口头批准或旧版本 ROE 仍在执行；开工前必须校验哈希 |
| 时间窗外活动 | UTC 时间戳、授权起止时间、操作日志 | 本地时区换算错误会造成边界争议；统一用 UTC 秒比较 |
| 范围外目标 | 目标 IP/域名、资产清单、允许网段、排除网段 | 同一私网内的跳板或 DNS 解析结果可能落到范围外；按资产 ID 核对 |
| 禁止动作 | 命令摘要、文件/注册表/账号变更事件、服务中断告警 | 误操作与工具默认行为都可能触发；以 ROE 禁止项逐条比对 |
| 停止口令与响应 | 停止通知记录、确认回复、残留进程/监听/计划任务 | 口令发出后仍有流量不代表未停止，可能是残留任务；以清理复核为准 |
| 数据处置合规 | 存储路径、加密状态、保存期限、销毁记录、报告字段 | 报告中的真实主机名/账号/凭据属于泄露；按脱敏清单复核 |
| 去冲突查询 | 蓝队工单时间、`<TRUSTED_AGENT>`/`<WHITE_CELL>` 确认结果 | 未确认前不得把告警归为演习噪声；保留查询与确认记录 |

**ATT&CK ID**：ROE 是治理与授权文档，不映射具体攻击技术；具体范围活动可按 [威胁建模.md](威胁建模.md) 与 [ATT&CK 入口](../ATT&CK/DefenseImpairment索引.md) 核对，**写卡时核对**版本相关 ID。

## 4. 来源与许可

- **证据状态**：`文档核对`。只核对 RedTeam.Guide ROE 模板与 ROE 规划页条款，未签署或执行真实演习。
- **上游公开文档**：RedTeam.Guide，<https://redteam.guide/docs/Templates/roe_template/> 与 <https://redteam.guide/docs/checklists/roe-planning/>，归档于 [`上游原文/文档/roe_template.html`](上游原文/文档/roe_template.html)、[`上游原文/文档/roe-planning.html`](上游原文/文档/roe-planning.html)，取得时间 2026-12-24；页面页脚 `Copyright © 2026 RedTeam.Guide`，未声明开放许可，**独立归档，不并入自写 MIT 内容**；说明见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- **本项目补写**：时间窗、紧急停止、回滚清理、数据处置字段、客户级模板表、填写示例与核对顺序为原创内容，采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- **适用条件**：仅用于已获书面授权的红队演习或隔离靶场；模板不构成法律意见，法律与合规字段须由客户法务确认；占位符与文档网段不得替换为真实组织、人员或凭据。
