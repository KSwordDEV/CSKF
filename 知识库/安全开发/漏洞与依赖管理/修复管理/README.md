# 资产—漏洞—修复管理：DefectDojo 的资产归并、发现状态、去重、SLA、风险接受与审计

本专题以 DefectDojo 开源版 3.6.100 为样本，拆解一套漏洞管理平台如何把“资产分到谁头上、漏洞算哪一个、什么时候必须修、修不了怎么留痕、关闭后怎么复核、变更怎么追溯”落到数据模型和服务端代码里。内容覆盖资产层级与访问控制（`Product_Type`/`Product`/`Engagement`/`Test`/`Finding` 与 `authorized_users` 链）、业务责任人字段（`product_manager`、`technical_contact`、`team_manager`、`lead`）、Finding 的多布尔状态合成与关闭/验证、去重算法与受影响位置比较、SLA 配置与到期日重算、风险接受（Full/Simple）的到期、恢复与释放、复核与审计（`django-pghistory`、Notes 与历史视图）、默认重导入对关闭和重新激活的处理。全部内容固定到 `DefectDojo/django-DefectDojo` 标签 `3.6.100`（提交 `9a5e0793c1e15dd7c63803842abbdbe8ab035c76`，BSD-3-Clause），代码、官方文档与许可文件均取自同一提交。所有行号均指上述固定提交的原文件；上游原文、中文注释与本库补写正文分开保存。未安装、未启动 DefectDojo、Django、PostgreSQL、Redis、Celery 或任何容器，未执行 `manage.py`、导入器、清理命令、检测规则或任何脚本。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：资产层级与归并、业务责任人与访问控制、Finding 模型与状态合成、去重与受影响判定、SLA 修复期限、风险接受与延期例外、复核关闭与重开、变更关联与审计、配置与版本差异、失败条件与排查、证据边界 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段中文注释的索引、原文件对照表、覆盖行范围与复验方法 |
| [拆解注释/01-资产层级与责任归属注释.md](拆解注释/01-资产层级与责任归属注释.md) | `product_type/models.py`、`product/models.py`、`engagement/models.py`、`organization/api/views.py`、`authorization/{models,roles_permissions,authorization}.py`：层级、责任字段、SLA 配置切换、`authorized_users` 链、角色枚举与 OS 授权判定 |
| [拆解注释/02-发现状态机与复核关闭注释.md](拆解注释/02-发现状态机与复核关闭注释.md) | `finding/models.py`、`finding/helper.py`、`finding/services.py`、`finding/api/{serializer,views}.py`：布尔状态合成、`save()`、状态信号、关闭/验证 helper、v2 API 校验与关闭/验证动作 |
| [拆解注释/03-去重哈希与误报历史注释.md](拆解注释/03-去重哈希与误报历史注释.md) | `finding/deduplication.py`、`finding/models.py`（哈希与位置段）、`location/{status,models}.py`、`settings.dist.py`（哈希/算法常量）：四种算法、候选范围、位置比较、重复链、批次写入、误报历史 |
| [拆解注释/04-SLA与风险接受注释.md](拆解注释/04-SLA与风险接受注释.md) | `dojo/models.py`、`finding/models.py`（SLA 段）、`sla_config/{helpers,views}.py`、`system_settings/models.py`、`risk_acceptance/{models,helper}.py`、`risk_acceptance/api/{serializer,mixins,views}.py`、`default_reimporter.py`（SLA 重启段）：SLA 计算、重算、风险接受、到期、恢复、解除与重新激活 |
| [拆解注释/05-审计日志与备注注释.md](拆解注释/05-审计日志与备注注释.md) | `auditlog/{settings,models,services,helpers,ui/views}.py`、`middleware.py`、`notes/models.py`、`management/commands/flush_auditlog.py`、`settings.dist.py`（beat 段）：pghistory 跟踪模型与触发器、上下文、展示与权限、legacy 历史、保留清理与 Notes |
| [检测映射.md](检测映射.md) | DefectDojo 应用日志、数据库/审计事件表、API、通知、Celery 任务、导入历史、Notes 与外部 Jira/GitHub 同步的观测点，判据组合，Sigma/YARA/Suricata 方向，盲区与隔离环境验证设计 |
| [上游原文/README.md](上游原文/README.md) | 固定提交、许可、选取与排除范围、分组体量、校验方式与版本差异 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 49 个上游文件的 SHA-256 清单 |
| [来源说明](../../../参考资料/来源说明/红队与对抗/DefectDojo漏洞与修复管理.md) | 已归档来源、许可依据、未复制来源、校验结果、未执行声明与已知缺口 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 节，建立开源版 3.6.100 的边界（无内置 RBAC 角色、`authorized_users` 链上升、Pro 插件承担角色与更宽作用域）、五层资产模型与 `Organization` 只是 `Product_Type` 的 API 面，理解“资产归并”在数据模型里能做什么、不能做什么。
2. 读第 3 节并对照 [拆解注释/01-资产层级与责任归属注释.md](拆解注释/01-资产层级与责任归属注释.md)，核对 `product_manager`/`technical_contact`/`team_manager` 与 `lead` 不是权限字段、`Product.save()` 切换 SLA 配置时的异步重算锁，以及 `authorization.py` 的判定顺序。
3. 读第 4、5 节并对照 [拆解注释/02-发现状态机与复核关闭注释.md](拆解注释/02-发现状态机与复核关闭注释.md)，确认 Finding 没有单一 `status` 字段、状态由多个布尔字段与方法合成、`update_finding_status()` 的隐含联动、`close_finding()`/`verify_finding()` 的共享路径，以及 v2 API 与 v3 服务层校验的差别。
4. 读第 6、7 节并对照 [拆解注释/03-去重哈希与误报历史注释.md](拆解注释/03-去重哈希与误报历史注释.md)，核对四种去重算法、哈希字段白名单、候选范围（产品或 Engagement）、位置匹配规则、最旧者优先、重复链扁平化、批次写入与误报历史的作用域。
5. 读第 8、9 节并对照 [拆解注释/04-SLA与风险接受注释.md](拆解注释/04-SLA与风险接受注释.md)，核对 SLA 起算日与到期日、`enforce_*` 开关、`Info` 无默认天数、异步重算、风险接受全量/简易两条路径、到期与恢复流程、一个 Finding 只能属于一个风险接受以及重导入时的 SLA 重启字段。
6. 读第 10、11 节并对照 [拆解注释/05-审计日志与备注注释.md](拆解注释/05-审计日志与备注注释.md)，区分 `django-pghistory` 写入的事件与仍可读的 legacy `LogEntry`、审计上下文字段、清理保留策略与 Notes 的关系。
7. 读第 12、13 节与 [检测映射.md](检测映射.md)，把应用日志、数据库审计事件、API、通知、导入历史与外部同步对应起来；需要复核原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态阅读与源码分析**：上游源码、官方文档与许可文件按固定版本取得并保留原始字节，SHA-256 清单已逐项复算。所有类、方法、分支、字段、默认值与行号描述来自静态阅读。
- **未执行**：未安装、编译或启动 DefectDojo、Django、PostgreSQL、Redis、Celery、uWSGI 或容器；未执行 `manage.py`（包括 `dedupe`、`flush_auditlog`、`preview_legacy_authorization_migration`）、导入器、解析器、清理任务或任何脚本；未运行 Sigma、YARA、Suricata 规则，也未执行检测映射中的验证步骤。
- **未实测**：去重在真实产品规模下的耗时与锁竞争、批次写入在事务/并发下的表现、SLA 异步重算在 Celery 重试下的收敛、风险接受到期作业与手工到期并发时的行为、审计触发器对写放大的影响、事件表清理对在线查询的影响、真实部署中的日志落点与格式均未在运行环境验证。文中标注“方向”的规则片段不是已发布规则。

## 来源与许可

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [DefectDojo/django-DefectDojo](https://github.com/DefectDojo/django-DefectDojo) | 标签 `3.6.100`，提交 `9a5e0793c1e15dd7c63803842abbdbe8ab035c76` | BSD-3-Clause（`LICENSE.md`、`NOTICE` 随附） | [上游原文（49 个文件）](上游原文/django-DefectDojo-3.6.100/LICENSE.md) |
| 本库补写的机制文、注释与检测映射 | 本项目 | MIT | 本目录各 Markdown 文件 |

上游版权头与 `LICENSE.md`/`NOTICE` 保留原样。取得日期为 2026-12-21。

## 相邻目录

- 上级：[安全开发](../../README.md)
- 同板块：[应用安全工程](../../应用安全工程/README.md)、[公开漏洞分析](../../公开漏洞分析/README.md)、[数据库安全](../../数据库安全/README.md)、[漏洞研究方法](../../漏洞研究方法/README.md)
- 相关专题：[授权策略](../../../身份权限/授权策略/README.md)、[最小权限](../../../身份权限/最小权限/README.md)、[供应链基础与实践](../../../供应链/基础与实践/README.md)、[软件物料清单](../../../供应链/软件物料清单/README.md)、[OpenSSF 软件供应链](../../../供应链/OpenSSF软件供应链/README.md)
- 来源登记：[DefectDojo 漏洞与修复管理](../../../参考资料/来源说明/红队与对抗/DefectDojo漏洞与修复管理.md)
- 检测规则与日志：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)、[审计日志](../../../检测响应/审计日志/README.md)、[日志分析](../../../检测响应/日志分析/README.md)

## 出处

- 上游仓库：<https://github.com/DefectDojo/django-DefectDojo>，标签 `3.6.100`，提交 `9a5e0793c1e15dd7c63803842abbdbe8ab035c76`，取得日期 2026-12-21，许可 BSD-3-Clause。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
