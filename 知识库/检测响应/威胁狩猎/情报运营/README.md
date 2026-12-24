# 威胁情报与狩猎运营：MISP 2.5.56 的共享分发、生命周期、关联衰减、同步与检测导出

本专题以开源威胁情报平台 MISP 的固定版本 **v2.5.56** 为样本，拆解一套情报共享与狩猎运营平台如何把“谁可以看到/修改/发布一条情报、事件与属性如何创建/编辑/发布/撤回/软删除、提案与委派如何改变归属、关联与过关联如何治理、标签/分类/星系与告警列表如何约束标注、Sighting 与衰减模型如何计算新鲜度、Feed 与实例同步如何过滤/改写/推送、审计与日志如何留痕、Suricata/YARA/哈希导出与 ZMQ/Kafka 发布究竟输出什么”落到数据模型、服务端代码与运行配置里。全部内容固定到 `MISP/MISP` 标签 `v2.5.56`（提交 `e00656f43c0f4f7cf4c38911bf3ecb4766c4a911`，许可 AGPL-3.0），代码、随仓库文档与许可文件均取自同一提交。所有行号均指上述固定提交的原文件；上游原文、中文注释与本库补写正文分开保存。未安装、未启动或执行 MISP、PHP、MySQL/MariaDB、Redis、后台 worker、Suricata、YARA 或任何脚本，未执行 shell 命令、API 请求、Feed 抓取、同步推送、导出或检测规则。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（14 章）：研究对象与归档范围、数据模型、归属/共享组/分发与 ACL、事件/属性/对象生命周期、提案与委派、关联引擎与过关联、标签/分类/星系、Warninglist、Sightings 与时效衰减、Feed 与实例同步、检测导出与 restSearch、审计/日志/配置、失败条件与排查、证据边界与未验证事项 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段中文注释的索引、原文件与覆盖行范围对照、与主文章节对应、复验方法 |
| [拆解注释/01-共享组与分发权限注释.md](拆解注释/01-共享组与分发权限注释.md) | `DistributionLevel`、`SharingGroup`、`Event` 可见性条件、`ACLComponent`、`Organisation`：分发枚举、共享组授权/缓存/捕获/删除保护、SQL 可见性规则、动作级 ACL 与组织索引隐藏 |
| [拆解注释/02-事件属性生命周期与提案注释.md](拆解注释/02-事件属性生命周期与提案注释.md) | `Event`、`MispAttribute`、`MispObject`、`ShadowAttribute`、`EventDelegation`：`_add/_edit/publish/unpublishEvent/checkIfPublishable/quickDelete`、属性/对象软删除、提案接受/丢弃/锁、事件委派 |
| [拆解注释/03-关联误报治理与标注注释.md](拆解注释/03-关联误报治理与标注注释.md) | `Correlation`、`CorrelationExclusion`、`OverCorrelatingValue`、`CorrelationRule`、`Warninglist`、`Tag`、`Taxonomy`、`Galaxy`：后台关联、排除缓存、ssdeep/CIDR、过关联阈值、规则执行、告警列表匹配、本地标签、分类互斥、星系挂接；对照 `docs/correlations.rework.md` |
| [拆解注释/04-Sightings与时效衰减注释.md](拆解注释/04-Sightings与时效衰减注释.md) | `Sighting`、`Sightingdb`、`DecayingModel` 与 `Base`/`Polynomial`/`PolynomialExtended`/`Sightings` 公式：类型与写入/覆盖、推送增量、外部 SightingDB、基础分与标签覆盖、计时起点、三种公式、超时曲线 |
| [拆解注释/05-同步审计与检测导出注释.md](拆解注释/05-同步审计与检测导出注释.md) | `Feed`、`ServerSyncTool`、`Event` 推送/导出/发布段、`AuditLog`、`LogRedactionTool`、`JsonLogTool`、`KafkaPubTool`、`NidsSuricataExport`、`SuricataRuleFormat`、`HashesExport`、`YaraExport`：规则匹配、导入改写、缓存对比、同步选择、推送准备、审计压缩/脱敏/轮转、导出器与消息发布 |
| [检测映射.md](检测映射.md) | MISP 运营观测面（数据库/审计/任务/日志/Redis/消息总线/访问与出站/导出）、关键表字段判据、11 条行为链组合、日志与审计观测点、SQL/日志/导出验证方向、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本、许可、选取与排除范围、分组体量与文件清单、校验方式、版本说明与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 62 个上游内容文件的 SHA-256 清单（路径相对 `上游原文/`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/MISP威胁情报运营.md) | 已归档来源与选取原则、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 节，确认固定版本、62 个文件的归档边界（哪些行为类、控制器、外部脚本未归档）与核心表关系：事件同时有 `org_id`/`orgc_id`、`distribution` 0～5 与共享组、软删除 `deleted`、`timestamp`/`publish_timestamp`/`sighting_timestamp`/`first_publication` 等字段，以及数据库之外的 Redis/jobs/ZMQ/Kafka/文件系统状态。
2. 读第 3 节并对照 [拆解注释/01-共享组与分发权限注释.md](拆解注释/01-共享组与分发权限注释.md)，核对共享组授权与 `active` 的分离、`visibleElementConditions()` 的本组织分支与对象子查询、`canModifyEvent()`/`canPublishEvent()` 对 `orgc_id` 的使用，以及导入降级与编辑报错的区别。
3. 读第 4、5 节并对照 [拆解注释/02-事件属性生命周期与提案注释.md](拆解注释/02-事件属性生命周期与提案注释.md)，区分创建时的黑名单/发布钳制、编辑时的严格时间戳门禁与 `published` 默认置 0、`publish()` 依赖调用方授权且受工作流阻止、`checkIfPublishable()` 只管必填分类、软删除与 `unpublishEvent()` 的联动，以及提案不检查 ACL、`acceptProposal()` 找不到时仍返回 `success: true`、委派导致事件 id 变化。
4. 读第 6～8 节并对照 [拆解注释/03-关联误报治理与标注注释.md](拆解注释/03-关联误报治理与标注注释.md)，核对关联默认异步与异常吞没、排除/过关联的阈值与 Redis 缓存、`executeRule()` 只删除双端命中的关联、Warninglist 只对 `to_ids` 或 `warning_for_all` 生效与坏正则跳过、`local_only` 与连接行 `local` 的区别、分类 exclusive 规则与星系挂接约束。
5. 读第 9 节并对照 [拆解注释/04-Sightings与时效衰减注释.md](拆解注释/04-Sightings与时效衰减注释.md)，核对 Sighting 类型/幂等/expiration 覆盖、衰减基础分（标签覆盖事件标签、默认分回退）、计时起点、三种公式差异与 `PolynomialExtended` 的 Retention 单位冲突、`getScoreOvertime()` 的边界行为。
6. 读第 10、11 节并对照 [拆解注释/05-同步审计与检测导出注释.md](拆解注释/05-同步审计与检测导出注释.md)，核对 Feed 规则与导入改写、Redis 缓存交集、ServerSyncTool 的 HEAD/create/update/404-Location 分支、跨主版本判断、推送准备中的共享组与字段删减、`restSearch` 默认过滤与各导出器差异（Suricata 哈希规则未实现、email 键错误、YARA 外部脚本、哈希导出只看 `Attribute`、消息发布删除附件 data）。
7. 读第 12～14 节与 [检测映射.md](检测映射.md)，把 `audit_logs`/`logs`/访问日志/NDJSON/Kafka 错误日志/Redis/消息总线的观测点与 SQL/日志/导出验证方向对应起来；需要复核原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态阅读与源码分析**：上游源码、随仓库文档与许可文件按固定版本取得并保留原始字节，62 个文件、3,032,711 字节，SHA-256 清单已逐项复算。所有类、方法、分支、字段、默认值与行号描述来自静态阅读；五篇注释的代码块为原文逐行节选，未改动代码字符。
- **未执行**：未安装、编译或启动 MISP、PHP、MySQL/MariaDB、Redis、后台 worker、ZMQ/Kafka、Suricata、YARA 或任何容器；未执行任何 Shell 命令、Cron、后台任务、数据库迁移、API 请求、Feed 抓取、服务器推送、导出、日志压缩/脱敏验证或检测规则；未向任何真实或测试实例、Feed、Server、SightingDB、Redis、Kafka 发送数据。
- **未实测**：共享组授权/停用交互、`authorizedIds()` 请求内缓存、删除共享组的引用完整性、`publish()` 工作流与 `first_publication`、提案邮件锁与附件残留、委派后外围关联保留、关联后台队列与异常吞没、过关联阻断点（行为类未归档）、排除清理与 Redis 失效、Warninglist 坏正则日志、Sighting 推送与外部 SightingDB 响应、衰减公式时间边界与 Retention 单位表现、Feed 导入/缓存对比、同步 404-Location 兜底、`restSearch` 分块与默认过滤、Suricata 规则语法/YARA 脚本/哈希导出内容、审计 Brotli 压缩/64 KiB 截断与日志轮转均未在运行环境验证。文中标注“方向”“示意”“静态”的规则与 SQL 不是已发布规则或已验证结论。

## 来源与许可

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [MISP/MISP](https://github.com/MISP/MISP) | 标签 `v2.5.56`，提交 `e00656f43c0f4f7cf4c38911bf3ecb4766c4a911` | AGPL-3.0（根目录 `LICENSE` 随附） | [上游原文（62 个文件）](上游原文/MISP-2.5.56/LICENSE) |
| 本库补写的机制文、五篇注释、索引与检测映射 | 本项目 | MIT | 本目录各 Markdown 文件 |

上游版权头与 `LICENSE` 保留原样。取得日期为 2026-12-21。

## 相邻目录

- 上级：[威胁狩猎](../README.md)
- 同板块：[威胁狩猎数据工程教程-OTRF](../威胁狩猎数据工程教程-OTRF/README.md)、[Sigma 规则](../../Sigma规则/README.md)、[YARA 文件规则](../../YARA文件规则/README.md)、[Suricata 流量检测](../../Suricata流量检测/README.md)、[审计日志](../../审计日志/README.md)、[日志分析](../../日志分析/README.md)、[事件响应](../../事件响应/README.md)
- 相关专题：[应用安全工程](../../../安全开发/应用安全工程/README.md)、[漏洞与依赖管理/修复管理](../../../安全开发/漏洞与依赖管理/修复管理/README.md)
- 来源登记：[MISP 威胁情报运营](../../../参考资料/来源说明/红队与对抗/MISP威胁情报运营.md)

## 出处

- 上游仓库：<https://github.com/MISP/MISP>，标签 `v2.5.56`，提交 `e00656f43c0f4f7cf4c38911bf3ecb4766c4a911`，取得日期 2026-12-21，许可 AGPL-3.0。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
