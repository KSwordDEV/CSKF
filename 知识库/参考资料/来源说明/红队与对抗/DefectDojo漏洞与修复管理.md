# DefectDojo 3.6.100（固定提交归档）

本说明对应专题 [资产—漏洞—修复管理](../../../安全开发/漏洞与依赖管理/修复管理/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、校验结果、未执行声明与已知缺口。取得日期为 2026-12-21。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/DefectDojo/django-DefectDojo>（标签 `3.6.100`） | DefectDojo, Inc. 及贡献者（`LICENSE.md` 版权声明为 2015-2023 DefectDojo, Inc.） | 标签 `3.6.100`（annotated tag，标签对象 `63126d63d9bdffe9a7e56df9b8447dc8d7ad880e`），解引用提交 `9a5e0793c1e15dd7c63803842abbdbe8ab035c76`；标签消息 `[bot] release 3.6.100`，标签时间 2026-12-14T22:16:06Z | BSD-3-Clause；`LICENSE.md` 与第三方声明 `NOTICE` 原文保留，所选源文件头与文档声明未改动 | [上游原文/django-DefectDojo-3.6.100](../../../安全开发/漏洞与依赖管理/修复管理/上游原文/README.md)（文件位于 `上游原文/django-DefectDojo-3.6.100/`，说明见上游原文 README） | 共 49 个内容文件、1,541,658 字节：根目录 `LICENSE.md`、`NOTICE`、`README.md`、`SECURITY.md`；`docs/` 10 个页面；`dojo/authorization/` 4 个；`dojo/finding/` 6 个；`dojo/risk_acceptance/` 5 个；`dojo/auditlog/` 5 个；`dojo/importers/default_reimporter.py`；`dojo/settings/settings.dist.py`；以及 `dojo/` 其余核心文件 13 个（含资产/位置/备注/SLA 助手/系统设置/中间件/审计清理命令）。逐文件路径、行数与字节见 [上游原文/README.md](../../../安全开发/漏洞与依赖管理/修复管理/上游原文/README.md) |

说明：

- 选取原则：只取与资产层级与访问控制、业务责任人字段、Finding 状态机与关闭/验证、去重与位置比较、SLA 配置与重算、风险接受/到期/恢复/释放、审计事件与 Notes、默认重导入重新激活逻辑直接相关的 Python 源文件与同提交官方文档，以及根目录许可与仓库说明。未复制整仓，未检出 Git 历史，未归档 `dojo/tools/` 解析器、测试、迁移、前端模板与静态资源、其他导入器、UI 视图、通知任务、部署编排与 Pro 插件。
- 原文按仓库相对路径原样存放于 `上游原文/django-DefectDojo-3.6.100/`，字节未做任何修改；本库补写的机制文、五篇逐段注释与检测映射全部另页写在本专题目录中，不改动上游文件。
- 版本选择理由：`3.6.100` 是本次取得时的固定发布标签。其开源版访问控制以 `is_superuser`/`is_staff`/`authorized_users` 为准，`Role`/`Product_Member` 等为 `managed=False` 兼容壳；审计写入使用 `django-pghistory` 与 PostgreSQL 触发器，同时历史页面仍读取旧 `auditlog.models.LogEntry`；`configure_audit_system()` 已拒绝 `DD_AUDITLOG_TYPE`/`AUDITLOG_TYPE`。固定该提交后，专题中所有行号与机制描述均以其为准。
- 引用入口：[专题 README](../../../安全开发/漏洞与依赖管理/修复管理/README.md)、[检测映射](../../../安全开发/漏洞与依赖管理/修复管理/检测映射.md)、[上游原文 README](../../../安全开发/漏洞与依赖管理/修复管理/上游原文/README.md) 与 [SHA256SUMS.txt](../../../安全开发/漏洞与依赖管理/修复管理/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| Sigma/YARA/Suricata 检测规则 | 无（未取得、未固定） | 检测规则不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在 [检测映射](../../../安全开发/漏洞与依赖管理/修复管理/检测映射.md) 第 4 节以“方向”列出字段、判据与规则设计思路，未写成可部署规则，未验证 |
| `dojo/tasks.py`、`dojo/system_settings/behaviour.py`、`dojo/notifications/`（含 `async_sla_compute_and_notify_task` 与通知模板）、`dojo/auditlog/backfill.py`、`dojo/auditlog/filters.py` | 标签 `3.6.100` 中未选部分 | 与 Celery 调度、通知投递、审计回填/过滤和系统设置行为相关，但不属本次数据模型与状态迁移主线 | 只在已归档调用点、beat 名称与官方文档明确处描述；任务实现、通知模板、过滤字段和回填逻辑列为缺口 |
| Jira/GitHub 集成实现、`dojo/importers/` 中 `default_reimporter.py` 之外的导入器（`base_importer.py`、`reimporter.py` 及各专用导入器）、解析器 `dojo/tools/` | 标签 `3.6.100` 中未选部分 | 专题聚焦模型、helper、API 与默认重导入重新激活调用点；解析器格式、其他导入流程和外部集成实现体量大 | 仅在 `default_reimporter.py`、`finding/helper.py` 等调用点提及 `push_to_jira_after_commit`、`ticket_comments.dispatch_ticket_comments` 等名称；不推断其内部实现 |
| 完整 UI 表单/模板与 URL 路由、`dojo/finding/ui/`、`dojo/risk_acceptance/ui/`、`dojo/auditlog/ui/` 除 `views.py` 外的模板与路由 | 标签 `3.6.100` 中未选部分 | UI 渲染与路由不是机制主线；仅归档 `auditlog/ui/views.py` 用于核对历史页面权限与 legacy `LogEntry` 双数据源 | 只描述已归档 `auditlog/ui/views.py` 与 API 视图；页面模板、URL 名称、前端行为与表单校验未核对 |
| `Product`、`Finding`、`Risk_Acceptance`、`Dojo_User` 等模型的全部字段定义与数据库迁移（除 `models.py` 注释提到的 `0244_pghistory_indices.py` 名称外） | 标签 `3.6.100` 中未选部分 | 已归档 `product/models.py`、`finding/models.py`、`risk_acceptance/models.py` 等大部分相关模型，但并非所有模型全文与迁移脚本 | 检测映射与注释只按已归档字段与类定义说明；未归档字段、索引、约束与迁移历史列为缺口，实际 schema 需以部署版本校准 |
| `django-auditlog`、`django-pghistory`、`pgtrigger` 等第三方库源码与反向代理/容器部署配置 | 未归档 | 属第三方依赖或部署环境，不是固定上游仓库的选定文件 | 只按已归档导入、调用点、设置与官方文档描述行为；事件表物理命名、触发器 SQL、`pgh_diff` 等库内细节未验证 |
| `dojo-pro` 插件（含 Pro 的 RBAC 角色、产品去重池、风险/配置类型、插件方法实现等） | 不在本仓库 | 闭源/独立插件，不在开源仓库 `django-DefectDojo` 中 | 只在已归档文档提到 Pro 内容时标注“Pro 混入/不在本仓”，不推断其实现；开源版行为以已归档源码为准 |
| 其它公开资料（如 pghistory/pgtrigger 文档、外部博客、漏洞公告、Sigma/YARA/Suricata 规范） | 未逐一取得 | 不属本专题固定上游；机制结论以已归档源码与同提交官方文档为准 | 不归档；专题中只以相对链接引用库内已有相邻页面，不引用未核实的外部断言 |

## 三、取得方式与校验

- GitHub 来源按标签 `3.6.100` 的源码压缩包取得：`https://codeload.github.com/DefectDojo/django-DefectDojo/tar.gz/refs/tags/3.6.100`，压缩包 77,874,495 字节，解压根目录为 `django-DefectDojo-3.6.100/`；未克隆全仓、未检出历史。取得日期 2026-12-21。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 49 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `django-DefectDojo-3.6.100/dojo/finding/models.py`），两空格分隔、UTF-8 无 BOM、LF 换行；不包含 `上游原文/README.md` 与校验文件自身。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，49 个文件全部一致，0 个不匹配；复制前后逐字节比对一致。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对。
- 体量：49 个上游内容文件合计 1,541,658 字节；分组为根目录 4 个/491,018 字节、`docs/` 10 个/98,286 字节、`dojo/authorization/` 4 个/43,513 字节、`dojo/finding/` 6 个/384,717 字节、`dojo/risk_acceptance/` 5 个/87,469 字节、`dojo/auditlog/` 5 个/40,846 字节、`dojo/importers/` 1 个/95,324 字节、`dojo/settings/` 1 个/133,020 字节、`dojo/` 其余核心文件 13 个/167,465 字节。单文件最大 `NOTICE`（475,713 字节，主要是第三方依赖声明），49 个文件均小于 5 MB。
- 临时文件与交付清单位于 `work/20261221-defectdojo/defectdojo-remediation/`，交付前仅保留 `handoff.md`；该路径被版本库忽略，不在知识库正文中建立链接。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析、公开文档核对与 SHA-256 校验。没有安装、编译或启动 DefectDojo、Django、PostgreSQL、Redis、Celery、uWSGI 或任何容器，没有执行 `manage.py`（包括去重、审计清理、授权迁移预览等管理命令）或任何脚本，没有运行导入器、解析器、定时任务、API 请求、Sigma/YARA/Suricata 规则或执行 [检测映射](../../../安全开发/漏洞与依赖管理/修复管理/检测映射.md) 第 6 节的验证步骤；检测映射中的观测点、判据与验证方法是依据固定源码与同提交文档推理的设计，不是实测结果。

## 五、已知缺口

- **未归档代码造成的缺口**：完整 UI 表单/模板与 URL 路由、`dojo/tasks.py`、`dojo/system_settings/behaviour.py`、`dojo/auditlog/backfill.py`、`dojo/auditlog/filters.py`、`dojo/notifications/`（含 `async_sla_compute_and_notify_task` 与通知模板）、Jira/GitHub 集成实现、`default_reimporter.py` 之外的导入器与 parser、`Product`/`Finding`/`Risk_Acceptance` 全部字段定义、数据库迁移（除注释提到的 `0244_pghistory_indices.py` 名称外）、`django-auditlog` 包与 pghistory/pgtrigger 库实现、反向代理/容器部署配置均未归档。主文与注释只在已归档调用点与官方文档明确处描述其行为，不给出内部实现与行号。因此通知模板与投递结果、Jira 评论实际文本、后台任务是否总是传递 `_pgh_context`、解析器与导入器的完整状态变更、历史页面模板渲染、事件表物理命名与触发器 SQL 均未逐项核对。
- **源码与文档/注释差异（专题保留差异并以源码为准）**：
  - `OS__asset_hierarchy.md` L35/L60 仍以 RBAC 角色描述资产权限，而开源版 `authorization.py` 的判定基于 `is_superuser`/`is_staff`/`authorized_users` 链，`Role`/`Product_Member` 在 `authorization/models.py` 中为 `managed=False` 兼容壳；官方 `OS__authorized_users.md` 亦按授权用户链说明。
  - `finding_status_definitions.md` L89-91 称误报历史只能同工具比较，而 `deduplication.py` 的默认作用域为 Product（`test__engagement__product`），`unique_id_from_tool` 候选查询未按 `test_type` 限制，`legacy` 按标题/严重度/数值严重度匹配。
  - `Finding.sla_expiration_date` 字段帮助文案（`finding/models.py` L117-121）称空值回退到 `date`，实际 `sla_expiration_date` 与 `sla_days_remaining` 的计算未见该回退实现。
  - `OS__sla_configuration.md` 混排 Pro 内容（如 Risk/配置类型/应用到 Asset），开源版 `SLA_Configuration` 只有 `critical`/`high`/`medium`/`low` 四档天数与各 `enforce_*` 及 `async_updating` 等字段，没有 Info 档默认天数；`OS__risk_acceptance.md` L13 称风险接受“非独立对象”，但 `Risk_Acceptance` 是独立模型/表且 `engagement` 可为空（`engagement_for` 提供说明）。
  - `SLA_Configuration.save()`（`dojo/models.py` L374-376 附近注释）残留旧行号 1058；`sla_config/helpers.py` L27-28 在 `enable_finding_sla` 为假时提前返回，早于 L51-56 复位 `async_updating`，L46-47 注释称调用内部方法而 lambda 实际调用公开 `set_sla_expiration_date()`；L12-15 配置缺失分支未复位 Product 的 `async_updating`。
  - `settings.dist.py` L1150 的 `# every 72 minutes` 注释与同一行 `crontab(minute=0, hour="*/3")` 不一致（实际每 3 小时）。
  - `auditlog/ui/views.py` 仍导入并查询旧 `auditlog.models.LogEntry` 与 pghistory 历史，而 `configure_audit_system()` 声称 django-auditlog 不再支持并拒绝旧设置；两套数据源并存，旧记录未迁入 pghistory。
  - `finding/services.py` 文件头自述 v3 alpha，而 v2 serializer/UI 仍在使用并保留各自校验路径；`default_reimporter.py` L1331-1337 在 `restart_sla_on_reactivation` 分支中连续两次给 `sla_start_date` 赋 `self.now`，源码未说明原因。
  - `RiskAcceptanceSerializer.update()` 在 `expiration_date` 变化时调用 `reinstate(instance, old_expiration_date)` 未传 `user`/`reason`，按 `risk_acceptance/helper.py` L96-97 不生成 RA note；`_reinstate` L305-307 清空 handled/warned 位于 handled 条件块之外，即使无成员处理也会执行。
- **运行时行为全部未实测**：去重在真实产品规模下的耗时与锁竞争、批次写入/`QuerySet.update` 在事务与并发下的表现、SLA 异步重算在 Celery 重试下的收敛与 `async_updating` 残留、风险接受定时到期（每 3 小时）与手工到期并发、Jira 评论与通知送达、审计触发器对写放大的影响、`flush_auditlog` 的 `_raw_delete` 与批次数上限行为、`ENABLE_AUDITLOG` 开关时触发器 enable/disable 的实际效果、事件表清理对在线查询的影响、真实部署中的日志落点/轮转/格式与 `remote_addr` 在反向代理后的可信度，均未在运行环境验证。
- **检测映射未验证**：第 4 节仅为方向性设计而非可部署规则；`console`/`json_console` 实际字段、日志级别与字面量出现条件、事件表字段与 `pgh_data` 快照结构、`DojoEvents` UNION/CTE 行为、`pgh_context.metadata` 实际结构、Sigma/YARA/Suricata 方向的误报与覆盖范围均未在目标环境核对。
- **元数据与部署细节**：数据库表名/索引/迁移（除已归档模型定义与 `Meta` 名称外）、`X-Forwarded-For` 前置代理是否清洗、容器 stdout 日志采集、KMS/外部配置中心、数据库高权限者篡改事件表的实际影响范围，均取决于部署方式，本专题不作断言。
