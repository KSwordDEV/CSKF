# 红队运营方法：流程、团队角色、去冲突与检查表（R-FRM-07）

## 1. 标题与范围

本文对应 [RED-HANDOFF.md](../../../../RED-HANDOFF.md) 的 `R-FRM-07` 行，补「Red Team Development and Operations 等公开方法论的流程、团队角色、去冲突与检查表落点」。内容覆盖：红队演习的判断口径、红/蓝/白队与控制组角色、计划—执行—收尾—报告检查表、ROE 审批与去冲突流程，以及这些条目在库内的落点。本文只讲运营方法与核对项，不提供针对真实第三方组织的攻击步骤、真实目标、真实凭据或真实 C2 地址；示例占位符统一为 `<OPERATION_ID>`、`<ORG_LABEL>`、`<RED_LEAD>`、`<BLUE_LEAD>`、`<WHITE_CELL>`、`<TRUSTED_AGENT>`、`<CONTACT>`、`<STOP_WORD>`，示例网段只用 `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`，示例域名用 `lab.test`。

证据状态：**文档核对**。本文只核对 RedTeam.Guide 公开页面（*Red Team Development and Operations* 配套站）的条款与检查表，未开展真实红队演习，未运行任何工具，不写实测结论。

## 2. 机制与材料拆解

### 2.1 定义与评估口径：先问「蓝队看到了什么」

上游 [`red-teaming.html`](上游原文/文档/red-teaming.html) 的定义原文：

> Red Teaming is the process of using Tactics, Techniques, and Procedures (TTPs) to emulate a real-world threat with the goals of training and measuring the effectiveness of the people, processes, and technology used to defend an environment.

同页列出三类评估要回答的问题，避免把漏洞评估、渗透测试与红队演习混写：

| 评估类型 | 上游原文问题 |
| --- | --- |
| Vulnerability assessment | What weaknesses exist in the systems we reviewed? |
| Penetration test | Can someone take advantage of a weakness? What would the impact be? |
| Red team engagement | What did the blue team see? How effectively did it respond to this threat? |

[`red-vs-pen-vs-vuln.html`](上游原文/文档/red-vs-pen-vs-vuln.html) 进一步区分：漏洞评估覆盖面广但深度有限，渗透测试通过利用验证攻击路径，红队演习则以特定威胁目标驱动、以训练或度量蓝队整体（人员、流程、技术）为目标；技术缺陷在红队演习中从属于「威胁如何影响业务」与「防守方如何影响威胁」的判断。规划前先写清要回答的问题，再决定是否使用红队演习形式。

### 2.2 团队角色：红队、蓝队、白队与控制组

[`role-relationships.html`](上游原文/文档/role-relationships.html) 原文：「The Red Cell includes the Red Team Lead and operators. The Blue Cell includes the Blue Team Lead, the defenders and a Trusted Agent. The Trusted Agent has advance knowledge of the exercise that the other defenders may not have. The lines show working relationships. The White Cell is the referee. The diagram connects it to both cells and to the Engagement Control Group.」据此整理角色职责与材料落点：

| 角色（占位符） | 职责 | 关键交付/核对项 |
| --- | --- | --- |
| 红队负责人 `<RED_LEAD>` | 编排行动、控制节奏与范围、向白队/控制组报告 | ROE 签字、行动日志、每日 sitrep、收尾清理 |
| 红队操作员 | 在授权范围内执行 TTP、记录命令与输出 | 操作日志字段、原始证据哈希、禁止动作自检 |
| 蓝队负责人 `<BLUE_LEAD>` | 防守方指挥、告警升级与响应 | 告警时间线、误报/漏报判断、演练告知流程 |
| 可信代理 `<TRUSTED_AGENT>` | 提前知情并代表管理层批准 ROE、裁定真实事件与演习活动的去冲突 | 高层审批、去冲突联系人名单、紧急停止决策 |
| 白队 `<WHITE_CELL>` | 裁判/仲裁，防止红蓝双方越界或把演习误判为真实事件 | 规则裁定记录、时间窗与停止条件核对 |
| 演练控制组（ECG） | 协调赞助方、观察员与双方负责人，保障安全与沟通 | 沟通节奏、升级路径、观察员安排 |

角色边界写入 ROE 附件 B，不写真实姓名、电话、邮箱；使用 `<CONTACT>` 等占位符并放在受控的授权文档中。

### 2.3 生命周期与检查表落点

[`red-team-checklist.html`](上游原文/文档/red-team-checklist.html) 把检查表拆为五段，可直接作为运营清单：

1. **Red Team Development**：确定知识技能、缺口补齐、角色职责指南、方法论、TTP 指导与「Bag of tricks」、数据采集指南与工具、运营流程计划、沟通计划模板、ROE 模板、技术简报模板、报告模板。
2. **Planning - Red Team Engagement**：ROE、事件沟通计划、分发去冲突流程、入口/方法、范围、目标（至少覆盖 Protect/Detect/Respond/Restore 之一）、目标限制、目标基础设施与资产核验/审批、场景开发、运营影响规划；随后完成 Threat Profiles、威胁基础设施分层（Tier 1/2/3 的 IP、系统、重定向器、PPS、工具部署）和数据采集仓库。
3. **Execution**：每日完成与汇总确认、采集日志、截图、系统改动；每日（或两次每日）强制内部红队 SITREP；更新实时攻击图。
4. **Culmination / Engagement Closeout**：汇总数据、回滚系统改动、确认证据已采集、梳理关键攻击图、技术复盘（tech-on-tech）、管理层简报；随后起草攻击叙述、观察与发现、定稿攻击图、定稿报告。
5. **Reporting**：报告完成前不得省略「回滚」与「证据校验」两项。

库内对应落点：

- 计划与授权：[ROE模板.md](../筹划/ROE模板.md)、[威胁建模.md](../筹划/威胁建模.md)、[测试计划.md](../筹划/测试计划.md)。
- 开工基线与日志：[ROE核对.md](../../基础设施命令卡/ROE核对.md)、[行动日志.md](../../基础设施命令卡/行动日志.md)。
- 撤收与报告：[清理撤收.md](../../基础设施命令卡/清理撤收.md)、[报告与复测.md](../../基础设施命令卡/报告与复测.md)。
- 失败分类与再测：[失败复盘.md](../评估/失败复盘.md)。
- 攻击模拟与记录格式：[攻击模拟/README.md](../攻击模拟/README.md)。

### 2.4 去冲突流程：把「疑似演习」先按真实事件上报

[`roe_template.html`](上游原文/文档/roe_template.html) 的去冲突条款原文：

> Deconfliction process: All detected information assurance incidents, whether real-world or alleged Red Team activity, should immediately be reported using normal incident reporting processes. The [ the customer ], [ system owner (if different) ] POC may contact the Red Team’s POC to determine if discovered activities are the result of the Red Team.

同一模板的硬限制原文包括：「The Red Team will not intentionally modify or delete any operational user data, or conduct any Denial of Service attacks.」「NOT use unapproved tools. NOT damage systems or networks. NOT conduct denial of service (DOS), except as explicitly approved.」「When necessary, add/modify/disable accounts (not delete them) on compromised systems.」

落地规则：

- 蓝队按**正常事件响应流程**上报，不得因猜测是红队而延迟或跳过；由 `<TRUSTED_AGENT>` 或 `<WHITE_CELL>` 与 `<RED_LEAD>` 核对 `<OPERATION_ID>`、时间窗与活动特征后再判定。
- 去冲突查询只验证「是否属于已批准演习」，不通过非授权渠道索取演习计划细节；查询记录写入演练时间线并脱敏。
- 无法及时确认时按真实事件处理并触发 `<STOP_WORD>`，宁可暂停演习，不扩大影响。
- 任何新增活动、工具或范围变更须按 [`roe-planning.html`](上游原文/文档/roe-planning.html) 的审批流程更新 ROE；「Deviation from the rules established in the ROE must be approved by all parties prior to execution.」

### 2.5 运营记录最小字段

| 记录项 | 最小字段（占位符版） | 核对时点 |
| --- | --- | --- |
| 授权基线 | `<OPERATION_ID>`、ROE 文件哈希、批准人、时间窗（UTC）、允许网段 `192.0.2.0/24`、禁止动作 | 开工前 |
| 活动记录 | `UTC时间 ｜ 操作员 ｜ 目标占位符 ｜ 工具 ｜ 命令摘要 ｜ 结果 ｜ 系统改动 ｜ 证据ID` | 每步完成即记 |
| 去冲突记录 | 上报时间、上报人、查询对象、确认结果、是否触发停止 | 每次告警/查询 |
| 回滚与清理 | 改动对象、回滚命令/步骤、执行人、复核结果、残留检查 | 收尾前 |
| 报告与再测 | 观察与发现、攻击图、证据清单、再测用例、`<OWNER>` | 报告定稿 |

## 3. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界与核对要点 |
| --- | --- | --- |
| 范围外活动 | 目标资产清单、允许网段、时间窗 UTC、操作日志中的目标字段 | 同一内网网段中的非授权资产常被误当作目标；按资产 ID 而非仅按网段过滤 |
| 真实事件与演习混淆 | 蓝队事件工单时间、告警源、`<TRUSTED_AGENT>` 确认记录 | 未确认前不得标为「演习噪声」；去冲突结果需留痕 |
| 未批准工具/动作 | 工具清单、命令摘要、变更审批记录 | 现成工具的参数变化可能绕过静态清单；结合进程/网络/文件改动证据核对 |
| 数据改动或删除 | 文件系统/注册表/账号变更日志、备份与回滚记录 | 仅在授权范围内、且按 ROE 约定才可改动；账号应禁用或修改而非删除 |
| 报告过度归因 | 报告中的个人姓名、主机名、真实 IP、凭据 | 报告应避免把活动归因到具体个人；写占位符与证据链，不给真实身份信息 |
| 停止条件触发 | `<STOP_WORD>` 记录、受影响业务告警、升级通话记录 | 停止后残留监听、账号或计划任务可能继续产生流量，需以清理复核确认 |

**ATT&CK ID**：本文是运营治理与流程方法，不绑定具体攻击技术；涉及具体能力覆盖或防御削弱时按库内 [ATT&CK 入口](../ATT&CK/DefenseImpairment索引.md) 核对，**写卡时核对**对应版本 ID，不凭印象回填。

## 4. 来源与许可

- **证据状态**：`文档核对`。只核对 RedTeam.Guide 公开页面的定义、角色、检查表与 ROE 条款，未运行工具、未开展演习、未采集真实日志。
- **上游公开文档**：RedTeam.Guide（*Red Team Development and Operations* 配套站），页面见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，取得时间 2026-12-24。站点未声明开放许可（页脚 `Copyright © 2026 RedTeam.Guide`），**独立归档，不并入自写 MIT 内容**；引用前按原权利人要求核对许可。
- **本项目补写**：角色责任表、运营记录最小字段、去冲突落地规则、检测观测核对表与库内落点映射为原创内容，采用 MIT 许可，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)。
- **适用条件**：仅用于书面授权或隔离靶场环境；占位符与文档网段不得替换为真实目标、真实人员或真实凭据；页面为动态站点，条款更新后须重新核对。

相关入口：[红队与对抗](../../../README.md)、[失败复盘](../评估/失败复盘.md)、[ROE模板](../筹划/ROE模板.md)、[攻击模拟](../攻击模拟/README.md)。
