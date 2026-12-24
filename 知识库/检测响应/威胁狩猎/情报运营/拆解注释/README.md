# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读固定提交源码所得；未安装、启动或执行 MISP、PHP、MySQL/MariaDB、Redis、后台 worker、Suricata、YARA 或任何脚本，未执行任何 shell 命令、API 请求、Feed 抓取、同步推送、导出或检测规则。代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。

固定上游：

- `MISP/MISP`，标签 `v2.5.56`，提交 `e00656f43c0f4f7cf4c38911bf3ecb4766c4a911`，许可 AGPL-3.0，取得日期 2026-12-21。

原文位于 [`../上游原文/`](../上游原文/README.md)，文件清单、分组体量与 SHA-256 见 [`../上游原文/README.md`](../上游原文/README.md) 与 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)；机制主文见 [`../机制与源码拆解.md`](../机制与源码拆解.md)，检测映射见 [`../检测映射.md`](../检测映射.md)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径） | 覆盖行范围（代码块节选） | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [01-共享组与分发权限注释.md](01-共享组与分发权限注释.md) | `app/Lib/Tools/DistributionLevel.php`；`app/Model/SharingGroup.php`；`app/Model/Event.php`；`app/Model/Organisation.php`；`app/Controller/Component/ACLComponent.php` | DistributionLevel L33-76、L100-110；SharingGroup L83-102、L104-119、L424-472、L544-552、L594-619、L714-759、L843-868；Event L6910-6926、L6369-6395、L6456-6465；ACLComponent L1163-1181、L1201-1216、L1557-1614；Organisation L547-572 | 分发级别 0～5 与 `narrowerThan()` 展示差异；共享组字段/命名冲突/删除保护；授权判定与缓存、`canUse()` 与 active、`authorizedIds()`；共享组捕获/更新授权；导入时 `captureSGForElement()` 降级与编辑时报错；`visibleElementConditions()`/`elementDistributionRules()` 的 SQL 语义；`canModifyEvent`/`canPublishEvent`/`checkAccess`；组织索引隐藏门槛 |
| 02 | [02-事件属性生命周期与提案注释.md](02-事件属性生命周期与提案注释.md) | `app/Model/Event.php`；`app/Model/MispAttribute.php`；`app/Model/MispObject.php`；`app/Model/ShadowAttribute.php`；`app/Model/EventDelegation.php` | Event L7316-7334、L7353-7369、L7413-7421、L7444-7463、L7749-7764、L7804-7839、L7858-7867、L7871-7883、L8571-8637、L8656-8663、L9938-9965、L11848-11863、L1394-1416；MispAttribute L3552-3611；MispObject L1572-1626；ShadowAttribute L169-218、L978-1044、L1045-1081、L1090-1123、L607-620；EventDelegation L32-48 | `_add()` 黑名单、组织门禁、发布钳制、fieldList 与 UUID 去重；`_edit()` 时间戳/共享组/权限门禁与字段恢复；`publish()` 宿主组织、工作流、`first_publication`、ZMQ/Kafka/推送；`unpublishEvent()`；`checkIfPublishable()` 必填分类；`quickDelete()` 原生事务删除；属性/对象软删除、清理配置、引用/提案处理与撤回；提案保存、接受（修改/新增/删除）、丢弃、邮件锁；事件委派删除旧行并换归属保存 |
| 03 | [03-关联误报治理与标注注释.md](03-关联误报治理与标注注释.md) | `app/Model/Correlation.php`；`app/Model/CorrelationExclusion.php`；`app/Model/OverCorrelatingValue.php`；`app/Model/CorrelationRule.php`；`app/Model/Warninglist.php`；`app/Model/Tag.php`；`app/Model/Taxonomy.php`；`app/Model/Galaxy.php`；`docs/correlations.rework.md`（正文对照，未单独节选） | Correlation L98-128、L134-163、L367-412、L418-433、L631-670、L676-702、L709-721、L777-804、L813-816、L1376-1403；CorrelationExclusion L28-64、L94-111；OverCorrelatingValue L30-61、L84-109、L140-167；CorrelationRule L168-193、L195-240；Warninglist L638-660、L709-735、L752-790、L792-816；Tag L240-263、L271-303；Taxonomy L687-714；Galaxy L1080-1135 | 关联后台路由与作业入队；`correlateValue()` 跳过同事件、进度、`__saveCorrelations()` 吞异常；排除值的 Redis 集合匹配与清理；ssdeep 阈值 40；CIDR 过宽阈值 IPv4<8/IPv6<16；过关联值截断/阈值 20/前缀统计；关联规则 selector 与 `executeRule()` 只删双端；Warninglist 触发条件、五种列表类型、正则回溯限制与失败日志；标签本地强制、标签权限；分类 exclusive 规则与 `tlp:white`/`tlp:clear` 例外；星系挂接的 local_only、标签颜色、touch/insertLock/审计 |
| 04 | [04-Sightings与时效衰减注释.md](04-Sightings与时效衰减注释.md) | `app/Model/Sighting.php`；`app/Model/Sightingdb.php`；`app/Model/DecayingModel.php`；`app/Model/DecayingModelsFormulas/Base.php`；`app/Model/DecayingModelsFormulas/Polynomial.php`；`app/Model/DecayingModelsFormulas/PolynomialExtended.php`；`app/Model/DecayingModelsFormulas/Sightings.php` | Sighting L60-64、L73-94、L150-206、L880-897、L943-975、L1439-1470；Sightingdb L228-286；DecayingModel L57-105、L482-596、L707-724、L732-745；Base L43-63、L67-99、L102-130、L133-166、L168-182；Polynomial L10-25；PolynomialExtended L28-47；Sightings L12-43 | Sighting 类型 0/1/2、校验/黑名单/afterSave；`captureSightings()` 按 UUID 跳过与属性访问；`saveSightings()` 类型校验、UUID 幂等、expiration 覆盖；`pushSightings()` 事件级 `sighting_timestamp` 增量；外部 SightingDB 的 sha256 键与 `/rb` 请求；衰减模型参数校验/四舍五入/字段编码；基础分权重占比×标签数值、属性标签覆盖事件标签、默认分回退；计时起点（最近观测→last_seen→timestamp）与事件分（publish_timestamp）；三种公式（多项式、Retention 单位冲突、Sightings 比例）；`getScoreOvertime()` 小时步长/假观测边界；`isDecayed()` 阈值比较 |
| 05 | [05-同步审计与检测导出注释.md](05-同步审计与检测导出注释.md) | `app/Model/Feed.php`；`app/Lib/Tools/ServerSyncTool.php`；`app/Model/Event.php`；`app/Model/AuditLog.php`；`app/Lib/Tools/LogRedactionTool.php`；`app/Lib/Tools/JsonLogTool.php`；`app/Lib/Tools/KafkaPubTool.php`；`app/Lib/Export/NidsSuricataExport.php`；`app/Lib/Tools/SuricataRuleFormat.php`；`app/Lib/Export/HashesExport.php`；`app/Lib/Export/YaraExport.php`；`app/Controller/Component/RestSearchComponent.php`（正文参数说明，未单独节选）；`app/Config/config.default.php`（正文默认值，未单独节选） | Feed L194-237、L1130-1153、L1176-1221、L1235-1281、L1860-1929；ServerSyncTool L65-78、L122-180、L582-590；Event L942-967、L978-999、L1001-1035、L1037-1082、L1084-1111、L1114-1130、L11627-11719、L12262-12278；AuditLog L12-35、L180-214、L223-281、L287-325；LogRedactionTool L11-46；JsonLogTool L6-23；KafkaPubTool L36-54；NidsSuricataExport L8-48、L279-318；SuricataRuleFormat L8-21、L134-139；HashesExport L9-58；YaraExport L6-20、L60-89、L131-152 | Feed 规则匹配（标签/组织/时间）、`__saveEvent()` 严格时间戳更新、`__prepareEvent()` 分发继承/覆盖、共享组降级、标签追加、filter blocked 与 settings；Feed Redis 缓存交集对比；ServerSyncTool `HEAD` 探测、create/update 端点、404 Location 兜底、2.5↔3.x 跨主版本；Event `shouldBePushedToServer`/`uploadEventToServer`/`__prepareForPushToServer` 共享组与规则检查、`__rearrangeEventStructureForSync` 删字段、`__removeNonExportableTags`；AuditLog 常量、Brotli 压缩/解码、beforeSave 字段与脱敏/截断、logData ZMQ/Kafka/syslog；LogRedactionTool 清单；NDJSON 错误日志轮转；KafkaPubTool 非阻塞发布与错误日志；`restSearch` 导出器协议与默认 `to_ids=1/published=1`；Suricata 规则生成、哈希未实现与 email 键错误；哈希导出；YARA 外部脚本；ZMQ/Kafka 发布与附件 data 删除 |

说明：

- 每篇注释的“覆盖行范围”列出该篇实际用代码块节选并解释的原文行段，可能不连续；正文中以文字引用的其它行号（例如 `Event.php` L1417-1516 的 `quickDelete` 其余关联表、L597-624 的 `getClosestSighting` 后续实现、`ServerSyncTool` 的 `isSupported()` L599 起、`RestSearchComponent` 的 `paramArray`/`getFilename`、`config.default.php` 默认值）未单独形成代码块，均已在对应注释或主文中标注来源与边界。
- 代码块为节选，原文以 [`../上游原文/MISP-2.5.56/`](../上游原文/MISP-2.5.56/LICENSE) 下同名文件为准。行号按固定提交原文件的 1-based 行号；注释 04 的 `DecayingModel.php` L482-596 包含 `getClosestSighting()` 开头一行，注释 02 的 `quickDelete` 只节选 L1394-1416，其余关联表清单在正文说明但未展开代码块。
- 为避免把上游文件中的遗留标记带入正文，个别行段未节选（如 `Feed.php` 的 L64/L750、`Event.php` 的 L1000/L8301/L8451、`SharingGroup.php` 的部分注释行），需要时请直接查阅原文；注释未改动任何代码字符。
- 未归档文件（如关联引擎行为类、`RestSearch` 控制器、`NidsExport` 父类、`JsonExport`、`APP/files/scripts/yara/yaraexport.py`、`AuditLog` 行为类、`access_logs` 写入实现、`BackgroundJobsTool`/`EventShell`/`ServerShell` 等）在相关注释的“未覆盖范围”与主文第 14 章逐条列出，本索引不重复。

## 与 `机制与源码拆解.md` 的对应

- 第 1 章（研究对象、版本与归档范围）：对应各篇开头的固定上游声明、[`../上游原文/README.md`](../上游原文/README.md) 的文件清单与来源说明的已知缺口。
- 第 2 章（数据模型与表关系）：对应注释 01 的分发/共享组字段、注释 02 的事件/属性/对象/提案字段、注释 03 的关联/标注/告警表、注释 04 的 sighting/衰减表、注释 05 的 Feed/Server/audit 表，以及 `db_schema.json` 的列定义。
- 第 3 章（归属、共享组与分发级别）：对应注释 01 全篇（尤其第 1～8 节）。
- 第 4 章（事件与属性生命周期）：对应注释 02 第 1～4 节。
- 第 5 章（提案与事件委派）：对应注释 02 第 5、6 节。
- 第 6 章（关联引擎与过关联保护）：对应注释 03 第 1～5 节与 `docs/correlations.rework.md` 对照。
- 第 7 章（标签、分类与星系标注）：对应注释 03 第 7、8 节。
- 第 8 章（Warninglist 与误报治理）：对应注释 03 第 6 节。
- 第 9 章（Sightings 与时效衰减）：对应注释 04 全篇（尤其第 1～7 节）。
- 第 10 章（Feed 与实例同步）：对应注释 05 第 1～6 节。
- 第 11 章（检测导出与 `restSearch`）：对应注释 05 第 9～11 节。
- 第 12 章（审计、日志与配置）：对应注释 05 第 7、8 节与 `config.default.php`、`Server.php` 设置定义。
- 第 13 章（失败条件与排查）：对应各篇“静态观察与未覆盖说明”、注释 05 的各异常分支与主文汇总。
- 第 14 章（证据边界与未验证事项）：对应各篇末尾“未覆盖范围/复验方法”、[`../检测映射.md`](../检测映射.md) 第 6 节与来源说明的已知缺口。

## 复验方法

1. 在 `上游原文/` 目录核对 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)：清单列出 62 个内容文件，路径形如 `MISP-2.5.56/app/Model/Event.php`，两空格分隔、UTF-8 无 BOM、LF；可用 `sha256sum -c SHA256SUMS.txt`（按 `上游原文/` 目录解析）或 Python `hashlib.sha256` 逐项比对。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与自身。
2. 需要与上游仓库比对时，使用固定提交 `e00656f43c0f4f7cf4c38911bf3ecb4766c4a911`（标签 `v2.5.56`）核对 `MISP/MISP`，按文中相对路径与行号定位；`上游原文/MISP-2.5.56/<路径>` 应与该提交同路径文件逐字节一致。
3. 抽查各篇代码块：每个代码块前的“原文件 + L起止”应与节选首尾行一致；若发现行号或字符不符，以固定提交原文为准并在专题修订中更正。
4. 所有运行时行为、数据库/Redis 状态、后台任务、Feed/同步/导出、审计压缩与脱敏、检测规则均未在运行环境验证；各篇末尾的“未覆盖范围/静态观察”与主文第 13、14 章、检测映射第 6 节及来源说明的已知缺口共同构成当前证据边界。

<!-- kb-navigation:start -->

- [01-共享组与分发权限注释.md](01-共享组与分发权限注释.md)
- [02-事件属性生命周期与提案注释.md](02-事件属性生命周期与提案注释.md)
- [03-关联误报治理与标注注释.md](03-关联误报治理与标注注释.md)
- [04-Sightings与时效衰减注释.md](04-Sightings与时效衰减注释.md)
- [05-同步审计与检测导出注释.md](05-同步审计与检测导出注释.md)

<!-- kb-navigation:end -->
