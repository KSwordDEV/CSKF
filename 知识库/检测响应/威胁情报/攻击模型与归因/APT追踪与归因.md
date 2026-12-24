# APT 追踪与归因：公开报告结构、TTP 重叠与置信度

范围：把公开活动报告（Candidate/Intrusion Set/Campaign/Report 类情报）整理为可核对的结构化字段，说明 TTP 重叠与基础设施关联的判断路径、归因置信度表达与误归因成因，并给出授权红队消费公开情报的机制。用于自有或授权环境防守与情报教学，不写真实目标、真实凭据、真实 C2 地址，也不对任何现实机构或地域作政治归因。上游归档见 [上游原文/](上游原文/)，校验见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

相关入口：[OPSEC 检查表（R-OPS-03）](../../../红队与对抗/方法论/基础设施/OPSEC检查表.md)、[图像地理定位、OSINT 与深度伪造（R-AUDIT-57）](../../../数字取证/开源信息调查/图像地理定位与深伪/README.md)、[四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md)、[Defense Impairment 索引](../../../红队与对抗/方法论/ATT&CK/DefenseImpairment索引.md)。

## 1. 机制与材料拆解

### 1.1 公开活动报告的结构化字段（STIX 2.1）

上游：`oasis-open/cti-stix2-json-schemas`，固定提交 `9af1db41b7b86c06324f899649ae83480134f66e`，许可 BSD-3-Clause 风格（[LICENSE](上游原文/cti-stix2-json-schemas/LICENSE)），取得时间 2026-12-24。逐项引用归档 JSON Schema：

| 对象 | 原文路径与条款 | 关键字段与原文摘录 |
| --- | --- | --- |
| 公共核心 | [schemas/common/core.json](上游原文/cti-stix2-json-schemas/schemas/common/core.json) `:73-78` | `"confidence": {"type": "integer", "minimum": 0, "maximum": 100, "description": "Identifies the confidence that the creator has in the correctness of their data."}`；注意这是**创建者对数据正确性的信心**，不等于「组织归因概率」 |
| 威胁主体 | [schemas/sdos/threat-actor.json](上游原文/cti-stix2-json-schemas/schemas/sdos/threat-actor.json) `:24-99` | `threat_actor_types`、`name`、`aliases`、`roles`、`goals`、`first_seen`、`last_seen`、`sophistication`、`resource_level`、`primary_motivation`；`:103-105` 仅要求 `name` 必填 |
| 入侵集合 | [schemas/sdos/intrusion-set.json](上游原文/cti-stix2-json-schemas/schemas/sdos/intrusion-set.json) | 以 `aliases`、`first_seen`/`last_seen`、`goals`、`resource_level` 描述一组持续活动；与 `threat-actor` 不做硬绑定 |
| 活动 | [schemas/sdos/campaign.json](上游原文/cti-stix2-json-schemas/schemas/sdos/campaign.json) | 以 `name`、`aliases`、`first_seen`/`last_seen`、`objective` 描述一次活动窗口；外部引用可指向公开报告标题与 URL |
| 报告 | [schemas/sdos/report.json](上游原文/cti-stix2-json-schemas/schemas/sdos/report.json) | `report_types`、`published`、`object_refs` 把叙述性报告与其中提到的 SDO/SRO 关联 |
| 关系 | [schemas/sros/relationship.json](上游原文/cti-stix2-json-schemas/schemas/sros/relationship.json) `:24-75` | `"relationship_type"`、`"source_ref"`、`"target_ref"` 为必填；`:60-67` 的 `start_time`/`stop_time` 表示关系成立时间窗 |

公开报告字段抽取模板（占位符大写，不填真实个人、组织或地址）：

| 字段 | 含义 | 记录要求 |
| --- | --- | --- |
| `<REPORT_ID>` / `published` | 报告标识与发布时间 | 记录发布者与原文链接，区分「首次发现时间」与「报告发布时间」 |
| `<CAMPAIGN_ID>` / `first_seen` / `last_seen` | 活动窗口 | 注明时间依据是遥测还是受害者陈述 |
| `<ACTOR_ALIAS>` / `aliases` | 别名集合 | 不同厂商别名不可直接视为同一主体，需保留别名映射来源 |
| `<TTP_LIST>` | technique/procedure 级行为 | 至少拆到「战术-技术-具体命令或实现特征」，避免只写大技术号 |
| `<INFRA_REF>` | 域名/IP/证书/托管商指纹 | 只存哈希或脱敏占位；原始 IOC 按保密级别单独保管 |
| `<CONFIDENCE>` | 0–100 整数 | 与来源可信度、证据独立性分开记录，不能由单条 IOC 直接抬高 |

MITRE CTI（`mitre/cti`，标签 `ATT&CK-v20.2`，提交 `136ba750978a18886b2b64903ee4190d8472b910`，许可 MITRE ATT&CK 许可）的 `enterprise-attack/campaign/` 目录以 STIX bundle 保存活动对象及其 `external_references` 引用列表，可用于核对上述字段在公开情报中的实际落点；本文不复制含具体归属结论的活动正文。

### 1.2 TTP 重叠与基础设施关联

结合 ATT&CK 结构化数据（`mitre-attack/attack-stix-data` `v20.2`，提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`，MITRE ATT&CK 许可）与 STIX `relationship`：

1. **TTP 重叠**：将报告中的行为映射到 technique/sub-technique 及 procedure 特征，计算与已知 `<INTRUSION_SET>` 的交集，并区分「通用技术」（如脚本执行、计划任务）与「高区分度实现」（特定参数顺序、错误处理、编码方式、部署顺序）。仅凭通用技术列表重合不构成归因。
2. **基础设施关联**：通过 `relationship` 把 `<INFRA_REF>` 与 `<CAMPAIGN_ID>`、`<ACTOR_ALIAS>` 连接，核对 `start_time`/`stop_time` 是否落在同一活动窗口；关联线索包括证书指纹、托管 ASN、注册时间窗、解析历史与复用路径。基础设施复用可能来自共享供应商、代理链或移交，因此属于**弱关联**。
3. **证据权重分层**：同一样本代码复用 > 独特 procedure 与配置 > 同时间窗基础设施重叠 > 通用 TTP 重叠；每层单独给证据条目，不合并成单一「命中分数」。

### 1.3 归因置信度与误归因成因

STIX `core.json` `:73-78` 的 `confidence` 只表达创建者对单条数据正确性的信心。归因结论应拆成「活动聚类置信度」「别名映射置信度」「主体归属置信度」三档，并注明每档依赖的独立来源数。

常见误归因机制（方法论描述，不指名具体事件或主体）：

- **商品化工具与公开 C2 框架复用**：不同主体使用同一开源工具或默认配置，导致 `TTP_LIST` 与样本特征高度重合。
- **基础设施共享或转手**：云主机、代理、域名停放与合法 CDN 使 IP/域名在无关活动间重叠；只按 `<INFRA_REF>` 关联易把不同活动合并。
- **假旗与仿冒**：故意复制已知实现的参数、文件元数据或语言/时区线索，使低区分度特征指向错误别名。
- **报告时间偏差与别名漂移**：同一活动被多家厂商以不同别名收录，`aliases` 合并未经核对会把独立集群错误并集。
- **确认偏差**：先选定 `<ACTOR_ALIAS>` 再筛证据，忽略反证；核对时应要求列出「不支持该归因」的观测。

### 1.4 授权红队的情报消费机制（来源报告口径）

公开报告在授权红队中用于三类消费，且均与 [OPSEC 检查表（R-OPS-03）](../../../红队与对抗/方法论/基础设施/OPSEC检查表.md) 配合：

- **TTP 选择与目标覆盖核对**：从 `<TTP_LIST>` 中挑选与评估目标防御面相关的 technique/sub-technique，形成检测覆盖矩阵；不复制报告中的真实基础设施或载荷。
- **检测工程回填**：把高区分度 procedure 转成日志字段与关联规则需求，交由蓝队核对；输出只含抽象特征与字段，不含真实凭据。
- **自身归因面复盘**：对照报告里的「可归因特征」（时区、编译路径、默认配置、注册模式、投递节奏），在隔离靶场检查己方工具指纹是否可区分，作为 [OPSEC 检查表（R-OPS-03）](../../../红队与对抗/方法论/基础设施/OPSEC检查表.md) 中身份与日志自审的输入。OSINT 侧的地理与图像线索边界见 [R-AUDIT-57 README](../../../数字取证/开源信息调查/图像地理定位与深伪/README.md)。

## 2. 检测观测与核对清单

归因结论本身不是运行时检测规则；下表是把公开情报转成防守核对项时的字段与误报边界。

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 高区分度 procedure 重现 | Sysmon 1 `CommandLine`、Sysmon 11 `TargetFilename`、PowerShell 4104 `ScriptBlockText`、EDR 进程树 | 合法运维脚本或管理员手工操作可产生相同参数串；需结合父进程与账户基线 | 写卡时核对 |
| 基础设施时间窗重叠 | 代理 `cs-host`、`cs-uri`、`tls-sni`；DNS `query`、`answers`；`conn.log` `id.resp_h`、`id.resp_p`；证书指纹 | CDN、共享托管与动态解析造成跨主体重叠；须用时间窗和独立证据复核 | 写卡时核对 |
| 与目标活动窗口吻合的登录/外联 | 身份审计 `user`、`src_ip`、`logon_type`、`timestamp`；出口 `conn.log.orig_bytes` | 时区配置错误、NTP 漂移和合法远程办公会制造假吻合；先校时再关联 | 写卡时核对 |
| 别名/报告字段冲突 | 情报库 `aliases`、`confidence`、`first_seen`、`last_seen`、`external_references` | 厂商命名不一致不等于新主体；保留原始引用，不自动合并 | 写卡时核对 |

核对清单：

- [ ] 每条归因结论记录来源报告、发布时间、`confidence` 值与独立证据条目数；三层置信度分开写。
- [ ] 列出至少一条反证或「不支持该归因」的观测；仅在授权数据上核对，不写入真实第三方目标与凭据。
- [ ] 区分 TTP 重叠与基础设施重叠的证据权重；未按时间窗验证的 IOC 不用于直接归因。
- [ ] 所有 ATT&CK ID 写卡时核对，并与 v20.2 技术编号体系一致（见 [四矩阵目录](../../../红队与对抗/方法论/ATT&CK/四矩阵目录.md)）。

### 2.1 误报与证据边界

- 本文证据状态为 **来源报告**：字段与置信度口径来自 OASIS STIX 2.1 公开规范及 MITRE CTI/ATT&CK 公开数据结构的静态核对；未开展真实归因调查，未访问或关联真实受害目标，未产出任何实测检测告警。
- 公开报告中出现的 IOC、别名与组织归属结论具有时效性与来源立场，本文仅保留结构化方法与占位示例，不复述具体政治归因。

## 3. 来源与许可

- 上游规范：`oasis-open/cti-stix2-json-schemas`，提交 `9af1db41b7b86c06324f899649ae83480134f66e`，来源 `https://github.com/oasis-open/cti-stix2-json-schemas`；取得时间 2026-12-24；许可 BSD-3-Clause 风格（[LICENSE](上游原文/cti-stix2-json-schemas/LICENSE)，要求保留 OASIS 版权与免责声明），**独立归档，不并入自写 MIT 内容**。归档 6 个 schema 文件，见 [上游原文/README.md](上游原文/README.md)。
- 公开情报结构参照：`mitre/cti` 标签 `ATT&CK-v20.2`（提交 `136ba750978a18886b2b64903ee4190d8472b910`）与 `mitre-attack/attack-stix-data` 标签 `v20.2`（提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`），来源 `https://github.com/mitre/cti`、`https://github.com/mitre-attack/attack-stix-data`，许可 MITRE ATT&CK 许可（要求复现 MITRE 版权与许可声明），**独立归档，不并入自写 MIT 内容**；对应 LICENSE 见 [知识库/红队与对抗/方法论/ATT&CK/上游原文/ATT&CK-STIX/LICENSE.txt](../../../红队与对抗/方法论/ATT&CK/上游原文/ATT&CK-STIX/LICENSE.txt)。
- 本文为项目原创补写，采用 MIT；适用条件：仅用于授权环境的防守核对、情报结构教学与红队 OPSEC 复盘，不用于公开指认或针对真实第三方部署攻击步骤。证据状态：**来源报告**。
