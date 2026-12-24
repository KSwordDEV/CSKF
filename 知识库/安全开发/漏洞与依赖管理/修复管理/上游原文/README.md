# 上游原文：DefectDojo 3.6.100（固定提交）

本目录保存专题 [资产—漏洞—修复管理](../README.md) 引用的上游文件原件。

## 固定版本与许可

- 上游仓库：<https://github.com/DefectDojo/django-DefectDojo>
- 标签：`3.6.100`（annotated tag，标签对象 `63126d63d9bdffe9a7e56df9b8447dc8d7ad880e`）
- 提交：`9a5e0793c1e15dd7c63803842abbdbe8ab035c76`（标签解引用所得；标签消息 `[bot] release 3.6.100`，标签时间 2026-12-14T22:16:06Z；对应 GitHub Release 名 `3.6.100 🌈`，发布时间 2026-12-14T22:27:20Z）
- 取得日期：2026-12-21；下载方式：`https://codeload.github.com/DefectDojo/django-DefectDojo/tar.gz/refs/tags/3.6.100` 源码压缩包（77,874,495 字节），解压根目录 `django-DefectDojo-3.6.100/`
- 许可：BSD-3-Clause；`LICENSE.md` 与第三方声明 `NOTICE` 原文随附，根目录 `README.md`、`SECURITY.md` 同时保留
- 说明：`NOTICE` 体积 475,713 字节，主要是第三方依赖声明；单文件最大即 `NOTICE`，仍小于 5 MB

## 选取范围与存放规则

- 只选取与资产层级与访问控制、业务责任人字段、Finding 状态机与关闭/验证、去重与位置比较、SLA 配置与重算、风险接受/到期/恢复、审计事件与 Notes、默认重导入的重新激活逻辑直接相关的 Python 源文件与同提交官方文档，以及根目录 `LICENSE.md`、`NOTICE`、`README.md`、`SECURITY.md`。未复制整仓，也未检出 Git 历史。
- 文件按仓库相对路径原样存放于 `上游原文/django-DefectDojo-3.6.100/` 下（例如 `dojo/finding/deduplication.py`），字节未做任何修改。
- 本库的中文机制说明、逐段注释与检测映射全部另页写在专题目录中，不改动上游文件。
- 已排除：解析器实现（`dojo/tools/` 与 `unittests/`）、迁移脚本、前端模板与静态资源、REST 框架之外的视图与 URL 配置、`dojo/importers/` 除 `default_reimporter.py` 之外的导入器（`base_importer.py`、`reimporter.py`、各专用导入器）、`dojo/finding/ui/` 与 `dojo/risk_acceptance/ui/` 等 UI 视图、通知任务、Celery 配置与部署编排文件、`dojo-pro` 插件（不在本仓）、第三方依赖源码、除选定页面外的 `docs/` 文档。未归档部分在主文与注释中只在已归档调用点或官方文档明确处描述，不给出其内部实现或行号。
- 未复制的原因与替代依据：专题主线是数据模型与状态迁移，而不是 UI 渲染、解析器格式或插件实现；已归档的模型、helper、API 序列化/视图、去重算法、SLA 与风险接受逻辑、审计注册和官方文档足以支撑机制说明。

## 文件清单与分组体量

共 49 个内容文件、1,541,658 字节；单文件最大 `NOTICE`（475,713 字节），均小于 5 MB。

| 分组 | 文件数 | 字节 | 内容 |
| --- | --- | --- | --- |
| 根目录 | 4 | 491,018 | `LICENSE.md`、`NOTICE`、`README.md`、`SECURITY.md` |
| `docs/` | 10 | 98,286 | 资产层级、SLA 配置、状态定义、风险接受、去重、误报历史、去重调优、授权用户、审计日志、重导入 |
| `dojo/authorization/` | 4 | 43,513 | 授权入口、角色/动作枚举、授权成员表兼容壳与授权查询注册 |
| `dojo/finding/` | 6 | 384,717 | Finding 模型与 helper、v3 服务、API 序列化/视图、去重算法 |
| `dojo/risk_acceptance/` | 5 | 87,469 | 风险接受模型、helper、API 视图/序列化/批量 mixin |
| `dojo/auditlog/` | 5 | 40,846 | pghistory 事件模型、注册/触发器/清理服务、展示 helper、历史 UI 视图与设置 |
| `dojo/importers/` | 1 | 95,324 | `default_reimporter.py`（重新激活与关闭旧发现的调用点） |
| `dojo/settings/` | 1 | 133,020 | `settings.dist.py`（默认值、哈希字段、去重算法表、Celery beat 与审计开关） |
| `dojo/` 其余核心文件 | 13 | 167,465 | 资产/位置/注释/SLA 助手/系统设置/中间件/审计清理命令 |

逐文件清单（路径相对 `django-DefectDojo-3.6.100/`，行数为 Python 按换行符统计）：

| 文件 | 行数 | 字节 |
| --- | ---: | ---: |
| `LICENSE.md` | 11 | 1,495 |
| `NOTICE` | 9616 | 475,713 |
| `README.md` | 176 | 11,574 |
| `SECURITY.md` | 29 | 2,236 |
| `docs/content/admin/user_management/OS__audit_logging.md` | 16 | 671 |
| `docs/content/admin/user_management/OS__authorized_users.md` | 60 | 4,359 |
| `docs/content/asset_modelling/OS_hierarchy/OS__asset_hierarchy.md` | 220 | 13,210 |
| `docs/content/asset_modelling/OS_hierarchy/OS__sla_configuration.md` | 81 | 5,267 |
| `docs/content/import_data/import_intro/reimport.md` | 182 | 16,491 |
| `docs/content/triage_findings/finding_deduplication/OS__deduplication_tuning.md` | 163 | 8,125 |
| `docs/content/triage_findings/finding_deduplication/about_deduplication.md` | 223 | 23,334 |
| `docs/content/triage_findings/finding_deduplication/false_positive_history.md` | 79 | 6,773 |
| `docs/content/triage_findings/findings_workflows/OS__risk_acceptance.md` | 149 | 12,485 |
| `docs/content/triage_findings/findings_workflows/finding_status_definitions.md` | 140 | 7,571 |
| `dojo/auditlog/helpers.py` | 310 | 12,210 |
| `dojo/auditlog/models.py` | 35 | 1,326 |
| `dojo/auditlog/services.py` | 505 | 19,906 |
| `dojo/auditlog/settings.py` | 24 | 863 |
| `dojo/auditlog/ui/views.py` | 162 | 6,541 |
| `dojo/authorization/authorization.py` | 260 | 9,287 |
| `dojo/authorization/models.py` | 161 | 5,789 |
| `dojo/authorization/query_registrations.py` | 500 | 19,508 |
| `dojo/authorization/roles_permissions.py` | 360 | 8,929 |
| `dojo/engagement/models.py` | 232 | 13,489 |
| `dojo/finding/api/serializer.py` | 1125 | 46,851 |
| `dojo/finding/api/views.py` | 990 | 39,284 |
| `dojo/finding/deduplication.py` | 1737 | 85,699 |
| `dojo/finding/helper.py` | 2007 | 91,451 |
| `dojo/finding/models.py` | 1875 | 101,507 |
| `dojo/finding/services.py` | 401 | 19,925 |
| `dojo/importers/default_reimporter.py` | 1742 | 95,324 |
| `dojo/location/models.py` | 754 | 31,847 |
| `dojo/location/status.py` | 58 | 1,866 |
| `dojo/management/commands/flush_auditlog.py` | 25 | 1,357 |
| `dojo/middleware.py` | 497 | 22,213 |
| `dojo/models.py` | 719 | 31,541 |
| `dojo/notes/models.py` | 49 | 2,083 |
| `dojo/organization/api/views.py` | 80 | 3,053 |
| `dojo/product/models.py` | 322 | 16,167 |
| `dojo/product_type/models.py` | 102 | 4,286 |
| `dojo/risk_acceptance/api/mixins.py` | 153 | 7,654 |
| `dojo/risk_acceptance/api/serializer.py` | 199 | 10,167 |
| `dojo/risk_acceptance/api/views.py` | 226 | 9,629 |
| `dojo/risk_acceptance/helper.py` | 1059 | 53,047 |
| `dojo/risk_acceptance/models.py` | 122 | 6,972 |
| `dojo/settings/settings.dist.py` | 2426 | 133,020 |
| `dojo/sla_config/helpers.py` | 57 | 2,797 |
| `dojo/sla_config/views.py` | 100 | 3,912 |
| `dojo/system_settings/models.py` | 564 | 32,854 |

## 校验方式

- `SHA256SUMS.txt` 列出 49 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `django-DefectDojo-3.6.100/dojo/finding/models.py`），两空格分隔、UTF-8 无 BOM、LF 换行；不包含本文件与校验文件自身。
- 生成后用 Python `hashlib.sha256` 逐项复算，49 个文件全部一致，0 个不匹配；复制前后逐字节比对一致。
- 复验：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或用 Python 读取 `SHA256SUMS.txt` 逐行计算比对。上游原文未改动时任何哈希差异都说明文件被修改。

## 版本说明与限制

- 本目录只代表 `3.6.100` 标签的一个子集，不能当作 DefectDojo 全仓镜像。
- 开源版 `3.6.100` 的访问控制以 `is_superuser` / `is_staff` / `authorized_users` 为准；`dojo/authorization/models.py` 中的 `Role`、`Product_Member` 等表是 `managed=False` 的兼容壳，定义与读写归 Pro 插件。`roles_permissions.py` 仍保留角色与细粒度权限枚举，但 OS 授权函数只把权限名映射到动作，不读取角色分配。
- 审计写入使用 `django-pghistory` 与 PostgreSQL 触发器；`dojo/auditlog/ui/views.py` 仍会同时读取旧的 `auditlog.models.LogEntry` 历史用于展示，但 `configure_audit_system()` 会对遗留的 `DD_AUDITLOG_TYPE` / `AUDITLOG_TYPE` 配置直接报错。
- 官方文档与源码存在若干口径差异（如资产层级文档仍提及 RBAC 角色、误报历史与逐工具比较的表述、SLA 文档把 Pro 与 OS 路径混排），专题在相应处保留差异并以固定提交源码为准，详见主文与来源说明。
- 未归档的类或模块（如 `dojo/finding/ui/`、解析器、通知任务、Pro 插件）在正文中只按已归档调用点或官方文档描述，不给出内部实现与行号。

<!-- kb-navigation:start -->

- [django-DefectDojo-3.6.100/](django-DefectDojo-3.6.100/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
