# MISP 2.5.56（固定提交归档）

本说明对应专题 [威胁情报与狩猎运营](../../../检测响应/威胁狩猎/情报运营/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、校验结果、未执行声明与已知缺口。取得日期为 2026-12-21。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/MISP/MISP>（标签 `v2.5.56`） | MISP 项目及贡献者（`AUTHORS` 随附） | 标签 `v2.5.56`，提交 `e00656f43c0f4f7cf4c38911bf3ecb4766c4a911` | AGPL-3.0；根目录 `LICENSE`、`AUTHORS`、`README.md`、`VERSION.json` 原文保留，所选源文件头与文档声明未改动 | [上游原文/MISP-2.5.56](../../../检测响应/威胁狩猎/情报运营/上游原文/README.md)（文件位于 `上游原文/MISP-2.5.56/`，说明见上游原文 README） | 共 62 个内容文件、3,032,711 字节：根目录 `AUTHORS`、`LICENSE`、`README.md`、`VERSION.json`、`db_schema.json`、`describeTypes.json`；`docs/` 5 个（`API_Doc.md`、`correlations.rework.md`、`dev/attribute_search_pipeline.md`、`generic/Synchronisation/README.md`、`generic/hardening.md`）；`format/2.5/schema.json`；`app/Config/` 2 个；`app/Model/` 29 个；`app/Model/DecayingModelsFormulas/` 4 个；`app/Lib/Tools/` 8 个；`app/Lib/Export/` 3 个；`app/Controller/Component/` 2 个；`app/Console/Command/` 2 个。逐文件路径、行数与字节见 [上游原文/README.md](../../../检测响应/威胁狩猎/情报运营/上游原文/README.md) |

说明：

- 选取原则：只取与情报共享分发、事件/属性生命周期、提案与委派、关联与误报治理、标注（标签/分类/星系）、Warninglist、Sightings 与衰减模型、Feed 与实例同步、审计/日志、检测导出（Suricata/YARA/哈希）直接相关的 PHP 源文件、随仓库文档、JSON schema 与根目录许可/版本文件。未复制整仓，未检出 Git 历史，未归档其余控制器/视图/模板、未选模型与工具、关联行为类、外部 `yaraexport.py`、`misp-modules`/`taxonomies`/`galaxies`/`warninglists` 数据仓库、PyMISP 与部署编排。
- 原文按仓库相对路径原样存放于 `上游原文/MISP-2.5.56/`，字节未做任何修改；本库补写的机制文、五篇逐段注释、索引与检测映射全部另页写在专题目录中，不改动上游文件。
- 版本选择理由：`v2.5.56` 是本次取得时的固定发布标签。该版本包含：重启后的关联引擎数据模型（`correlations`/`correlation_values`，文档 `docs/correlations.rework.md`）、2.5 与 3.x 跨主版本同步判断（`ServerSyncTool::isCrossMajorCompatible()`）、新审计日志压缩与日志脱敏（`AuditLog`、`LogRedactionTool`）、共享组/分发可见性修复、Sightings/衰减模型与检测导出；固定该提交后，专题中所有行号与机制描述均以其为准。GitHub Release 页面查询到的发布说明标题为 “MISP v2.5.56 - released, security release”（发布时间 2026-12-18T16:30:51Z），仅作版本背景，未另行归档。
- 引用入口：[专题 README](../../../检测响应/威胁狩猎/情报运营/README.md)、[机制与源码拆解](../../../检测响应/威胁狩猎/情报运营/机制与源码拆解.md)、[检测映射](../../../检测响应/威胁狩猎/情报运营/检测映射.md)、[上游原文 README](../../../检测响应/威胁狩猎/情报运营/上游原文/README.md) 与 [SHA256SUMS.txt](../../../检测响应/威胁狩猎/情报运营/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| 关联引擎行为类（`app/Model/Behavior/*CorrelationBehavior.php`）、`FuzzyCorrelateSsdeep`、`CidrTool`、`CorrelationValues` 等 | 标签 `v2.5.56` 中未选部分 | 属关联写入/查询的具体实现，文件体量大且与本次“入口 + 排除/过关联/规则表”主线分离 | 只在已归档 `Correlation` 等调用点描述接口与可见字段；过关联阻断点、按需引擎实时过滤、ACL 过滤实现列为缺口，不推断内部行号 |
| `AuditLog` 行为类、`access_logs` 写入中间件/控制器、登录与认证日志实现 | 标签 `v2.5.56` 中未选部分 | `log_new_audit` 的实际开关逻辑、访问日志开关/采样/字段写入、认证失败记录均位于控制器/行为层，未归档 | 只按 `AuditLog` 模型、`Server.php` 设置定义与 `db_schema.json` 描述审计字段与默认值；明确 `audit_logs` 在默认 `log_new_audit=false` 下可能无数据，检测需同时覆盖 `logs`/syslog/访问日志 |
| 其余控制器、视图、模板、REST 动作、后台任务命令与 Shell | 标签 `v2.5.56` 中未选部分 | 专题聚焦模型层、工具层与导出器；控制器鉴权顺序、请求参数校验、模板渲染不在本次范围 | 只在已归档 `ACLComponent`、`RestSearchComponent`、`EventShell`、`ServerShell` 与模型门禁处描述；控制器如何先鉴权再调用模型方法不逐项断言 |
| 其余导出器与父类：`NidsExport`、其它 Nids 格式导出、`JsonExport`、STIX 导出、`TmpFileTool`、`ProcessTool` 等 | 标签 `v2.5.56` 中未选部分 | 本次只选 `NidsSuricataExport`、`YaraExport`、`HashesExport` 三个导出器；父类提供规则模板与序列化基础设施，体量较大 | 注释放大说明中涉及的父类方法（如 `ipDstRule()`、`replaceIllegalChars()`、`escapeMsgArg()`、`JsonExport`）按调用关系点出名称，不给出未归档实现细节；Suricata 规则实际语法未验证 |
| `APP/files/scripts/yara/yaraexport.py` | 标签 `v2.5.56` 中未选取 | 外部 Python 脚本，不在 PHP 源文件主线；YARA 规则生成细节需单独审阅 | 只记录 `YaraExport` 调用路径、参数（`--input/--out-generated/--out-asis/--raw`）与输出包装结构；脚本存在性、属性筛选、规则语法均列为缺口 |
| `misp-modules`、`taxonomies`、`galaxies`、`warninglists` 等数据仓库/扩展 | 未取得、未固定 | 属独立仓库或数据包，不属 `MISP/MISP` 固定提交内容 | 只按 `taxonomies`/`galaxies`/`galaxy_clusters`/`warninglists`/`warninglist_entries` 表结构与模型逻辑描述；具体分类/星系/告警列表条目内容、版本与更新流程未核对 |
| PyMISP 客户端、同步/运维脚本、部署编排与容器配置 | 未取得、未固定 | 非 `MISP/MISP` 固定提交核心，专题不依赖客户端行为 | 不作为机制证据；仅在需要说明 API 形态时引用已归档 `RestSearchComponent`/模型方法，不描述 PyMISP 参数映射 |
| 第三方依赖（CakePHP、RdKafka、Brotli 扩展、ssdeep 扩展、MySQL/MariaDB、Redis 等） | 未归档 | 属运行环境依赖，非本仓库选定文件 | 只按 PHP 函数/扩展调用点（`brotli_compress()`、`ssdeep_fuzzy_compare()`、`RdKafka\*` 等）描述预期行为；扩展是否安装、失败表现未实测 |
| Sigma/YARA/Suricata 检测规则与规范 | 无（未取得、未固定） | 检测规则不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在 [检测映射](../../../检测响应/威胁狩猎/情报运营/检测映射.md) 第 5 节以“方向/示意”列出数据库判据、日志规则方向与导出校验步骤，未写成可部署规则，未验证 |

## 三、取得方式与校验

- GitHub 来源按标签 `v2.5.56` 的源码压缩包取得：`https://codeload.github.com/MISP/MISP/tar.gz/refs/tags/v2.5.56`，压缩包 55,737,129 字节，解压根目录为 `MISP-2.5.56/`；未克隆全仓、未检出历史。取得日期 2026-12-21。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 62 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `MISP-2.5.56/app/Model/Event.php`），两空格分隔、UTF-8 无 BOM、LF 换行；不包含 `上游原文/README.md` 与校验文件自身。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，62 个文件全部一致，0 个不匹配；复制前后逐字节比对一致。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对。
- 体量：共 62 个内容文件、3,032,711 字节；单文件最大 `app/Model/Event.php`（537,045 字节），均小于 5 MB。；分组为根目录 6 个/492,292 字节、`docs/` 5 个/76,231 字节、`format/` 1 个/13,979 字节、`app/Config/` 2 个/18,983 字节、`app/Model/` 29 个/2,153,268 字节、`app/Model/DecayingModelsFormulas/` 4 个/13,270 字节、`app/Lib/Tools/` 8 个/85,817 字节、`app/Lib/Export/` 3 个/35,828 字节、`app/Controller/` 2 个/77,749 字节、`app/Console/` 2 个/65,294 字节。单文件最大 `MISP-2.5.56/app/Model/Event.php`（537,045 字节，`Event.php` 同时承担生命周期、可见性、导出与推送逻辑），62 个文件均小于 5 MB。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制主文、五篇逐段注释、注释索引、检测映射、上游原文 README、本来源说明）；发布前自检脚本检查了 UTF-8 无 BOM、LF、禁用标记、机制主文汉字数与本地相对链接（解析与存在性），结果记录在提交说明与 `handoff.md`。临时文件与交付清单位于 `work/20261221-misp-threat-intel/misp-threat-intel/`，交付前仅保留 `handoff.md`；该路径被版本库忽略，不在知识库正文中建立链接。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析、随仓库文档核对与 SHA-256 校验。没有安装、编译或启动 MISP、PHP、MySQL/MariaDB、Redis、ZMQ/Kafka、后台 worker、Suricata、YARA、Python YARA 导出脚本或任何容器；没有执行任何 Shell 命令、Cron、队列任务、数据库迁移/查询、API 请求，没有抓取任何 Feed、向任何服务器推送事件/Sighting、写入任何 Sighting、执行任何导出、发布任何消息或运行 Sigma/YARA/Suricata 规则；没有执行 [检测映射](../../../检测响应/威胁狩猎/情报运营/检测映射.md) 第 6 节的验证步骤。检测映射中的观测点、判据、SQL 与验证方法是依据固定源码与同提交文档推理的设计，不是实测结果。

## 五、已知缺口

- **未归档代码造成的缺口**：关联引擎行为类（`app/Model/Behavior/*CorrelationBehavior.php`）、`FuzzyCorrelateSsdeep`、`CidrTool`、`CorrelationValues`、`AuditLog` 行为类、`access_logs` 写入中间件/控制器、登录认证日志实现、除 `ACLComponent`/`RestSearchComponent` 外的控制器与全部视图/模板、`NidsExport` 父类与其它导出器、`JsonExport`/`TmpFileTool`/`ProcessTool`、`APP/files/scripts/yara/yaraexport.py`、`BackgroundJobsTool`/`EventShell`/`ServerShell` 队列消费细节、`RedisTool`/Caching、`Sighting::listSightings()/restSearch()/pullSightings()` 完整过滤与 ACL、`Warninglist::attachWarninglistToAttributes()/getFilteredEntries()`/缓存生成、`Taxonomy::update()/import()`、`Galaxy` 簇导入与 `detachCluster()`、`Tag::createConditions()` 可见性细节、`SharingGroupOrg`/`SharingGroupServer` 的 `fetchAllAuthorised()` 内部 `active` 过滤细节（两文件已归档但本次未逐行注释）、`Job` 模型与状态取值、`Event::cleanupEventArrayFromXML()`/`__captureObjects()`/`__updateEventForSync()` 完整实现、`MispAttribute::beforeDelete()`/`afterDelete()`、`MispObject::captureObject()`、`Sightingdb::attachToAttributes()/requestStatus()`、`Warninglist` 条目维护流程、`misp-modules`/`taxonomies`/`galaxies`/`warninglists` 数据仓库、PyMISP 与部署编排均未归档。主文与注释只在已归档调用点与文档明确处描述其行为，不给出内部实现与行号；因此关联写入/查询细节、过关联真正阻断点、审计行为开关、访问日志采样、控制器鉴权、YARA 规则语法、队列消费与错误重试、衰减分在界面上的实际展示均未逐项核对。
- **源码与文档/注释差异（专题保留差异并以源码为准）**：
  - `DistributionLevel::narrowerThan()` 的展示映射在 4/5 档不完整（4 仅列 `[0]`、5 无键），不能当作权限矩阵；真正授权由 `Event::elementDistributionRules()` 与 `SharingGroup::authorizedIds()` 决定。
  - `SharingGroup::checkIfAuthorised()` 不检查 `active`，而 `canUse()` 经 `fetchAllAuthorised(..., active=true, id)` 检查启用；`SharingGroup::beforeDelete()` 只检查 Event/Attribute/Object/EventReport 四类引用，未覆盖 `galaxy_clusters`、`collections`、`event_delegations`、`feeds` 等带 `sharing_group_id` 的表。
  - `DecayingModelsFormulas/PolynomialExtended.php` 中 `Retention` 分类的代码注释称数值单位为秒，但计算按“数值 × 24 × 60 × 60”（按天换算成秒），两处口径冲突；配置 `retention` 数值时需以实际代码行为为准。
  - `NidsSuricataExport::fileRule()` 对 `filename|hash`/哈希类属性只生成文件名的 `content ... startswith; endswith;` 规则，哈希规则部分被注释并注明 “Not implemented yet in Suricata”；`emailSimpleRule()` 使用不存在的 `$nameLookup['type']` 键，生成 msg 时会出现未定义索引。
  - `Event::clusterEventIds()` 检查的配置键是 `MISP.default_event_memory_multiplier`，但读取值是 `MISP.default_event_memory_divisor`（源码键名不一致）。
  - `ShadowAttribute::acceptProposal()` 找不到提案时返回 `['success' => true, 'message' => 'Proposal not found or you are not authorised to accept it.']`，调用方不能只靠 `success` 判断接受成功；`acceptProposal()`/`discardProposal()` 均不检查 ACL，依赖调用方授权。
  - `Sighting::saveSightings()` 对 `type = 2`（expiration）先删除同组织同属性的旧 expiration，再写入新行，属于覆盖语义，与 `captureSightings()` 的“按 UUID 不可变跳过”假设不完全一致。
  - `docs/correlations.rework.md` 说明排除/取消排除不会自动追溯清理既有相关，需要执行清理操作；对应 `CorrelationExclusion::clean()`/`cleanRouter()` 存在，但实际清理调用与界面动作未在本次归档范围。
  - `Server.php` L6640-6643 对 `disable_taxonomy_consistency_checks` 的描述明确说只关闭“浏览属性/对象时的分类标签冲突检查”，不影响添加标签时的检查；不能据此认为 `Taxonomy` 互斥或 `checkIfPublishable()` 必填分类校验被关闭。
  - `Server.php` 中 `log_new_audit` 默认 false、`log_new_audit_compress` 默认 false、`sanitise_attribute_on_delete` 默认 false、`warning_for_all` 默认 false、`Kafka_enable` 默认 false、`ZeroMQ_enable` 默认 false；`config.default.php` 中 `background_jobs = true`、`log_client_ip = false`、`log_auth = false`。默认配置下审计/认证/告警列表/软删除清理/消息总线的证据覆盖可能很稀疏，检测规则与排查步骤均应按实际配置核对。
  - `Sighting::saveSightings()` 的 `type` 校验提示文本为 `'Invalid type, please change it before you POST 1000000 sightings.'`（原文如此）；`ShadowAttribute`/`Event` 等模型中存在若干上游遗留注释行，注释节选在对应位置拆开以避开这些标记，代码块未改动字符。
- **运行时行为全部未实测**：共享组授权/停用交互与请求内缓存、删除共享组引用完整性、`publish()` 工作流与 `first_publication`、提案接受/丢弃与邮件锁/附件处理、委派后外围关联与附件保留、关联后台队列消费/异常吞没/过关联阻断点、排除清理与 Redis 失效、Warninglist 坏正则日志与各列表类型匹配、Sighting 推送增量与外部 SightingDB 响应、衰减公式时间边界/时区/Retention 单位表现、`getScoreOvertime()` 的整小时取整与 `last_seen` 为空分支、Feed 抓取/规则匹配/导入改写/Redis 缓存交集、ServerSyncTool 的 HEAD/404-Location 兜底与对端兼容性、`restSearch` 分块/默认过滤/签名版本、Suricata 规则真实语法校验、YARA 外部脚本与 Python 环境、哈希导出内容、审计 Brotli 压缩/64 KiB 截断/`targetAccess` 隐藏、NDJSON 轮转与 Kafka 错误日志落点，均未在运行环境验证。
- **检测映射未验证**：[检测映射](../../../检测响应/威胁狩猎/情报运营/检测映射.md) 中的 SQL 未在真实 MySQL/MariaDB 执行，字段类型/时区/函数（如 `INET6_NTOA`）未核对，日志规则仅为方向而非可部署 Sigma/YARA/Suricata 规则；`access_logs` 是否启用/采样、`audit_logs` 在默认配置下是否有数据、代理日志与 `request_id` 是否可对齐、导出校验步骤与隔离验证设计均未执行。误报/覆盖范围需在目标环境测试后才能评估。
- **元数据与部署细节**：`db_schema.json` 的列定义与真实部署 DDL（索引、约束、列类型、字符集、时区）可能不同；`system_settings` 是否落库取决于 `MISP.system_setting_db` 配置；Redis 连接/持久化/淘汰、ZMQ/Kafka topic 与保留策略、syslog 配置、反向代理是否信任/清洗 `X-Forwarded-For` 与 `X-Request-ID`、数据库/日志清理与备份保留、附件目录与临时目录权限、PHP 扩展（brotli/ssdeep/RdKafka）是否安装均取决于部署环境，本专题不作断言。
