# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读固定提交源码所得；未安装、启动或执行 DefectDojo、Django、PostgreSQL、Redis、Celery，未执行任何管理命令、导入器、规则或载荷。代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。

固定上游：

- `DefectDojo/django-DefectDojo`，标签 `3.6.100`，提交 `9a5e0793c1e15dd7c63803842abbdbe8ab035c76`，许可 BSD-3-Clause，取得日期 2026-12-21。

原文位于 [`../上游原文/`](../上游原文/README.md)，文件清单与 SHA-256 见 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)；机制主文见 [`../机制与源码拆解.md`](../机制与源码拆解.md)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径） | 覆盖行范围 | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [01-资产层级与责任归属注释.md](01-资产层级与责任归属注释.md) | `dojo/product_type/models.py`；`dojo/organization/api/views.py`；`dojo/authorization/query_registrations.py`；`dojo/product/models.py`；`dojo/engagement/models.py`；`dojo/authorization/authorization.py`；`dojo/authorization/roles_permissions.py`；`dojo/authorization/models.py` | Product_Type L12-32、L61-102；organization/api/views L18-35；query_registrations L1-14；Product L80-112、L125-134、L174-217；Engagement L53-113；authorization/authorization L1-19、L78-180、L183-245；roles_permissions L4-49、L324-360；authorization/models L60-82 | Product_Type 层级与 Organization API 壳；Product 字段、SLA 配置切换与异步锁；Engagement 字段与 `deduplication_on_engagement`；`user_has_permission` 的成员链与 staff/superuser 绕过；角色/动作枚举与 `managed=False` 兼容壳表；文档中 RBAC 表述与源码的差异 |
| 02 | [02-发现状态机与复核关闭注释.md](02-发现状态机与复核关闭注释.md) | `dojo/finding/models.py`；`dojo/finding/helper.py`；`dojo/finding/api/views.py`；`dojo/finding/api/serializer.py`；`dojo/finding/services.py` | finding/models L62-104、L586-672、L691-719、L721-755、L1153-1176；finding/helper L109-140、L143-210、L1901-1955、L1958-1982、L1985-2007；api/views L303-364；api/serializer L600-610、L685-744；services L107-155 | 去重加载字段白名单与 `Finding.status()` 标签合成；`derive_persisted_fields`/`save()` 的推导、优先级与 `force_update`；预保存信号与 `update_finding_status()` 联动；`close_finding`/`verify_finding` 的状态、位置/端点、风险接受、Jira、通知与 reviewer 清理；API close/verify 的字段约束；v2 序列化器与 v3 服务层不变量 |
| 03 | [03-去重哈希与误报历史注释.md](03-去重哈希与误报历史注释.md) | `dojo/finding/deduplication.py`；`dojo/finding/models.py`；`dojo/location/status.py`；`dojo/settings/settings.dist.py` | deduplication L90-117、L136-215、L218-259、L326-394、L417-487、L780-834、L837-896、L937-968、L1230-1273、L1448-1488、L1281-1345、L1560-1626；finding/models L871-942、L1078-1087、L1569-1582；location/status L14-58；settings.dist L1642-1682 | 单件/批量入口与算法分派；`set_duplicate` 前置异常、重复链扁平化与 `found_by`；`is_duplicate_reopen`/Engagement 隔离；URL 位置比较、`locations_covered` 的包含方向与候选范围；四种算法候选匹配；批处理 `bulk_update` 与失效原始件链接清理；误报历史的范围、候选查询与批量更新；哈希计算、字段白名单、`set_hash_code` 与去重设置；位置状态枚举与 rollup |
| 04 | [04-SLA与风险接受注释.md](04-SLA与风险接受注释.md) | `dojo/models.py`；`dojo/system_settings/models.py`；`dojo/finding/models.py`；`dojo/sla_config/helpers.py`；`dojo/sla_config/views.py`；`dojo/risk_acceptance/models.py`；`dojo/risk_acceptance/helper.py`；`dojo/risk_acceptance/api/serializer.py`；`dojo/risk_acceptance/api/mixins.py`；`dojo/risk_acceptance/api/views.py`；`dojo/importers/default_reimporter.py` | models L264-322、L324-390；system_settings L206-234、L256-258、L432-441；finding/models L112-121、L1203-1258、L1565-1567；sla_config/helpers L10-57；sla_config/views L37-84；risk_acceptance/models L14-65；risk_acceptance/helper L23-40、L107-137、L140-198、L240-307、L310-351、L354-380、L406-430、L963-986、L989-1028；api/serializer L48-122、L153-195；api/mixins L20-49、L108-136；api/views L128-191；default_reimporter L1313-1345 | SLA_Configuration 字段、异步锁与变更重算；系统设置中的 SLA/风险接受默认值；Finding 的 SLA 起始日、周期、溢出钳制、剩余天数与违约判断；SLA 重算任务/管理视图；Risk_Acceptance 字段与证明文件；到期（`_expire_now`）、恢复（`reinstate`/`_reinstate`）、删除、释放、添加成员；Simple 风险接受与解除；API 序列化器校验、批量 `accept_risks`、expire/reinstate 动作；重导入重激活的重复件处理与 SLA 重启 |
| 05 | [05-审计日志与备注注释.md](05-审计日志与备注注释.md) | `dojo/auditlog/settings.py`；`dojo/middleware.py`；`dojo/auditlog/models.py`；`dojo/auditlog/services.py`；`dojo/management/commands/flush_auditlog.py`；`dojo/settings/settings.dist.py`；`dojo/auditlog/helpers.py`；`dojo/auditlog/ui/views.py`；`dojo/notes/models.py` | auditlog/settings L1-24；middleware L329-346；auditlog/models L16-35；auditlog/services L179-193、L214-226、L446-467、L470-505、L70-128、L131-171；management/commands/flush_auditlog L1-25；settings.dist L1127-1154；auditlog/helpers L72-110、L177-197、L233-310；auditlog/ui/views L36-79、L81-106、L108-162；notes/models L1-49 | 审计环境变量与 pghistory 字段配置；`PgHistoryMiddleware` 的 `remote_addr`；`DojoEvents` 代理字段；pghistory 模型注册范围、排除字段、索引与触发器启停；旧 `DD_AUDITLOG_TYPE`/`AUDITLOG_TYPE` 拒绝逻辑；保留期清理、`flush_auditlog` 命令与 beat 计划；事件对象描述、删除者查询、Celery 上下文传递；历史页面权限与 legacy `LogEntry` 双数据源；Notes/NoteHistory 字段与复制 |

说明：

- 每篇注释的“覆盖行范围”列出该篇实际引用并解释的原文行段，可能不连续；未列出的行段（如导入、getter、未引用的分支、部分辅助函数）未逐行注释。代码块为节选，原文以 [`../上游原文/`](../上游原文/README.md) 下 `django-DefectDojo-3.6.100/` 同名文件为准。
- 行号按固定提交原文件的 1-based 行号；部分注释中为避免把原文件里的迁移期遗留注释带入正文，拆成前后两个连续节选并在中间说明省略了哪几行，代码块内不插入补写字符。
- 注释 01 的 `Product`/`Engagement`/`Product_Type` 也用于主文第 2、3 章；注释 04 的 `default_reimporter.py` 只摘录重新激活片段，重导入相关处理见主文第 5.4 节与第 6、7 章，完整导入器与解析器流程不在已归档范围内。
- 未归档文件（如 `dojo/tasks.py`、`dojo/auditlog/backfill.py`、`dojo/auditlog/filters.py`、UI 模板、`dojo/finding/ui/views.py`、导入器基类、parser、Celery 通知任务等）在相关注释的“未覆盖范围”中逐条列出，本索引不重复。

## 与 `机制与源码拆解.md` 的对应

- 第 1 章（研究对象、版本与边界）：对应注释 01 第 6 节与各篇末尾的版本/文档差异；已归档文档 10 份的引用见主文。
- 第 2 章（资产层级与资产归并）：对应注释 01 第 1、2、3 节的 `Product_Type`、Organization API 壳、`Product` 与 `Engagement`。
- 第 3 章（业务责任人与访问控制）：对应注释 01 第 4、5、6 节（授权判定、角色/动作、文档差异）与注释 05 第 5 节（历史页面权限）。
- 第 4 章（Finding 数据模型与状态语义）：对应注释 02 第 1 节（加载字段白名单与 `status()` 标签合成）与注释 03 第 7 节（位置状态）。
- 第 5 章（状态迁移、复核、关闭与重开）：对应注释 02 第 2～6 节。
- 第 6 章（去重）：对应注释 03 第 1～4 节与第 6、7 节。
- 第 7 章（受影响判定：位置、端点与人工状态）：对应注释 03 第 2、5、7 节与注释 01 第 3 节（Engagement 级去重范围）。
- 第 8 章（修复期限：SLA 模型、计算与重算）：对应注释 04 第 1～4 节与第 9 节（重导入重激活重启）。
- 第 9 章（延期例外：风险接受、到期、恢复与解除）：对应注释 04 第 5～8 节。
- 第 10 章（变更关联、审计与复核记录）：对应注释 05 全篇、注释 02 第 2、3 节（保存与预保存信号）与注释 04 第 6 节（到期/恢复动作与审计上下文）。
- 第 11 章（配置、默认值与版本差异）：对应注释 03 第 6、8 节、注释 04 第 2、10 节、注释 05 第 1、3、7 节以及注释 01 第 6 节、注释 02 第 7 节。
- 第 12 章（失败条件与排查对照）：对应各篇中的异常分支、文档差异与未覆盖说明（注释 01 第 6 节、02 第 7 节、03 第 8 节、04 第 10 节、05 第 7 节）。
- 第 13 章（证据边界与未验证项）：对应各篇“复验方法与未覆盖说明”及来源说明的已知缺口。

## 复验方法

1. 在专题根目录核对 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)，或在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（Windows 可用 Python `hashlib.sha256` 逐项比对），确认 `django-DefectDojo-3.6.100/` 下 49 个原文与清单一致；本目录引用的原文路径均在清单中。
2. 需要与上游仓库比对时，使用固定提交 `9a5e0793c1e15dd7c63803842abbdbe8ab035c76` 检出 `DefectDojo/django-DefectDojo`，按文中相对路径与行号定位；`git -C <上游克隆> show 9a5e0793c1e15dd7c63803842abbdbe8ab035c76:<路径>` 与 `上游原文/django-DefectDojo-3.6.100/<路径>` 应一致。
3. 抽查各篇代码块：节选起止行号直接对应原文件行号；若发现行号与原文不符，以原文为准并在专题修订中更正。
4. 所有运行时行为、数据库触发器与锁、Celery 调度与通知送达、API 响应与 UI 渲染均未在运行环境验证；未执行任何 DefectDojo 管理命令、导入器、清理任务或检测规则。各篇末尾给出的“未覆盖范围/静态观察”与主文第 13 章、来源说明的已知缺口共同构成当前证据边界。

<!-- kb-navigation:start -->

- [01-资产层级与责任归属注释.md](01-资产层级与责任归属注释.md)
- [02-发现状态机与复核关闭注释.md](02-发现状态机与复核关闭注释.md)
- [03-去重哈希与误报历史注释.md](03-去重哈希与误报历史注释.md)
- [04-SLA与风险接受注释.md](04-SLA与风险接受注释.md)
- [05-审计日志与备注注释.md](05-审计日志与备注注释.md)

<!-- kb-navigation:end -->
