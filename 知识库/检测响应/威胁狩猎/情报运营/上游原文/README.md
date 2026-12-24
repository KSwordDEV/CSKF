# 上游原文：MISP 2.5.56（固定提交）

本目录保存专题 [威胁情报与狩猎运营](../README.md) 引用的上游文件原件。

## 固定版本与许可

- 上游仓库：<https://github.com/MISP/MISP>
- 标签：`v2.5.56`
- 提交：`e00656f43c0f4f7cf4c38911bf3ecb4766c4a911`
- 取得日期：2026-12-21；下载方式：`https://codeload.github.com/MISP/MISP/tar.gz/refs/tags/v2.5.56` 源码压缩包（55,737,129 字节），解压根目录 `MISP-2.5.56/`；未克隆全仓、未检出 Git 历史
- 许可：AGPL-3.0；根目录 `LICENSE`、`AUTHORS`、`README.md`、`VERSION.json` 原文随附
- 版本元数据：`VERSION.json` 为 `{"major":2, "minor":5, "hotfix":56}`；`db_schema.json` 顶层 `db_version` 为 `"159"`，给出表、列与索引定义

## 选取范围与存放规则

- 只选取与威胁情报共享分发、事件/属性生命周期、提案与委派、关联与误报治理、标注（标签/分类/星系）、Warninglist、Sightings 与衰减模型、Feed 与实例同步、审计/日志、检测导出（Suricata/YARA/哈希）直接相关的 PHP 源文件、随仓库文档、JSON schema 与根目录许可/版本文件。未复制整仓。
- 文件按仓库相对路径原样存放于 `上游原文/MISP-2.5.56/` 下（例如 `app/Model/Event.php`），字节未做任何修改。
- 本库的中文机制说明、五篇逐段注释、索引与检测映射全部另页写在专题目录中，不改动上游文件。
- 已排除：大部分控制器、视图/模板、前端静态资源、测试与 fixtures、数据库迁移、其余 Shell/任务命令、`app/Lib/Tools/` 与 `app/Lib/Export/` 中未选工具/导出器、`app/Model/` 中未选模型（如 `Behavior/*CorrelationBehavior.php`、`FuzzyCorrelateSsdeep` 等）、`APP/files/scripts/yara/yaraexport.py` 外部脚本、`misp-modules`/`taxonomies`/`galaxies`/`warninglists` 数据仓库、PyMISP 客户端、文档中未选的 API/开发/加固/同步说明、部署编排与依赖源码。未归档部分在主文与注释中只在已归档调用点或官方文档明确处描述，不给出其内部实现或行号。
- 未复制的原因与替代依据：专题主线是机制与数据流，已归档的 29 个模型文件、4 个衰减公式、8 个工具文件、3 个导出器、2 个控制器组件、2 个 Shell 与 5 份文档足以支撑主文 14 章与五篇注释；关联行为类、控制器动作、外部脚本等缺口已在主文第 14 章、注释末尾和来源说明中逐条标注。

## 文件清单与分组体量

共 62 个内容文件、3,032,711 字节；单文件最大 `app/Model/Event.php`（537,045 字节），均小于 5 MB。

| 分组 | 文件数 | 字节 | 内容 |
| --- | ---: | ---: | --- |
| 根目录 | 6 | 492,292 | `LICENSE`、`README.md`、`AUTHORS`、`VERSION.json`、`db_schema.json`、`describeTypes.json` |
| `docs/` | 5 | 76,231 | API 文档、关联引擎改造说明、同步可见性说明、加固说明、属性检索管线说明 |
| `format/` | 1 | 13,979 | `format/2.5/schema.json`（事件格式 schema） |
| `app/Config/` | 2 | 18,983 | `config.default.php`、`routes.php` |
| `app/Model/` | 29 | 2,153,268 | 事件、属性、对象、提案、共享组、关联、告警列表、Sightings、衰减模型、标签/分类/星系、Feed/Server、审计等模型 |
| `app/Model/DecayingModelsFormulas/` | 4 | 13,270 | 衰减公式基类与 `Polynomial`、`PolynomialExtended`、`Sightings` |
| `app/Lib/Tools/` | 8 | 85,817 | 分发级别、同步、日志脱敏/JSON 日志、Kafka、Suricata 规则格式、属性校验等工具 |
| `app/Lib/Export/` | 3 | 35,828 | Suricata、YARA、哈希导出 |
| `app/Controller/` | 2 | 77,749 | `RestSearchComponent`、`ACLComponent` |
| `app/Console/` | 2 | 65,294 | `EventShell`、`ServerShell` 命令行入口 |

逐文件清单（路径相对 `MISP-2.5.56/`，行数为 Python 按换行符统计；与 `SHA256SUMS.txt` 的文件集合一致）：

| 文件（相对 `MISP-2.5.56/`） | 行数 | 字节 |
| --- | ---: | ---: |
| `AUTHORS` | 75 | 3,191 |
| `LICENSE` | 661 | 34,520 |
| `README.md` | 179 | 16,625 |
| `VERSION.json` | 1 | 36 |
| `app/Config/config.default.php` | 274 | 16,225 |
| `app/Config/routes.php` | 60 | 2,758 |
| `app/Console/Command/EventShell.php` | 758 | 31,062 |
| `app/Console/Command/ServerShell.php` | 879 | 34,232 |
| `app/Controller/Component/ACLComponent.php` | 1704 | 70,371 |
| `app/Controller/Component/RestSearchComponent.php` | 272 | 7,378 |
| `app/Lib/Export/HashesExport.php` | 59 | 2,148 |
| `app/Lib/Export/NidsSuricataExport.php` | 644 | 28,744 |
| `app/Lib/Export/YaraExport.php` | 153 | 4,936 |
| `app/Lib/Tools/AttributeValidationTool.php` | 821 | 33,096 |
| `app/Lib/Tools/DistributionLevel.php` | 162 | 5,143 |
| `app/Lib/Tools/JsonLogTool.php` | 24 | 762 |
| `app/Lib/Tools/KafkaPubTool.php` | 55 | 1,771 |
| `app/Lib/Tools/LogRedactionTool.php` | 47 | 1,254 |
| `app/Lib/Tools/ServerSyncTool.php` | 811 | 26,907 |
| `app/Lib/Tools/SuricataRuleFormat.php` | 140 | 5,246 |
| `app/Lib/Tools/SyncTool.php` | 294 | 11,638 |
| `app/Model/AuditLog.php` | 454 | 16,426 |
| `app/Model/Collection.php` | 841 | 36,932 |
| `app/Model/Correlation.php` | 1404 | 52,612 |
| `app/Model/CorrelationExclusion.php` | 112 | 2,967 |
| `app/Model/CorrelationRule.php` | 388 | 15,698 |
| `app/Model/DecayingModel.php` | 747 | 35,748 |
| `app/Model/DecayingModelMapping.php` | 124 | 4,345 |
| `app/Model/DecayingModelsFormulas/Base.php` | 188 | 8,556 |
| `app/Model/DecayingModelsFormulas/Polynomial.php` | 26 | 891 |
| `app/Model/DecayingModelsFormulas/PolynomialExtended.php` | 53 | 2,141 |
| `app/Model/DecayingModelsFormulas/Sightings.php` | 44 | 1,682 |
| `app/Model/Event.php` | 12414 | 537,045 |
| `app/Model/EventBlocklist.php` | 92 | 2,741 |
| `app/Model/EventDelegation.php` | 49 | 1,437 |
| `app/Model/Feed.php` | 2688 | 110,357 |
| `app/Model/Galaxy.php` | 2009 | 86,440 |
| `app/Model/MispAttribute.php` | 4738 | 235,791 |
| `app/Model/MispObject.php` | 2094 | 95,960 |
| `app/Model/Organisation.php` | 652 | 28,093 |
| `app/Model/OverCorrelatingValue.php` | 175 | 5,189 |
| `app/Model/Role.php` | 380 | 16,574 |
| `app/Model/Server.php` | 9554 | 455,907 |
| `app/Model/ShadowAttribute.php` | 1124 | 45,823 |
| `app/Model/SharingGroup.php` | 1252 | 50,198 |
| `app/Model/SharingGroupOrg.php` | 111 | 4,687 |
| `app/Model/SharingGroupServer.php` | 108 | 4,982 |
| `app/Model/Sighting.php` | 1864 | 73,441 |
| `app/Model/SightingBlocklist.php` | 167 | 5,319 |
| `app/Model/Sightingdb.php` | 397 | 14,247 |
| `app/Model/Tag.php` | 1223 | 46,228 |
| `app/Model/Taxonomy.php` | 933 | 36,680 |
| `app/Model/User.php` | 2577 | 95,907 |
| `app/Model/Warninglist.php` | 1034 | 35,494 |
| `db_schema.json` | 11008 | 391,194 |
| `describeTypes.json` | 1525 | 46,726 |
| `docs/API_Doc.md` | 1197 | 37,459 |
| `docs/correlations.rework.md` | 123 | 9,676 |
| `docs/dev/attribute_search_pipeline.md` | 311 | 22,741 |
| `docs/generic/Synchronisation/README.md` | 72 | 3,279 |
| `docs/generic/hardening.md` | 65 | 3,076 |
| `format/2.5/schema.json` | 675 | 13,979 |

## 校验方式

`SHA256SUMS.txt` 列出本目录 `MISP-2.5.56/` 下 62 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `MISP-2.5.56/app/Model/Event.php`），每行格式为 `<sha256><两个空格><路径>`，UTF-8 无 BOM、LF 换行；不包含 `README.md` 与校验文件自身。

复验方法（任选其一）：

1. 在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，应逐行输出 `OK`，62 个文件全部一致。
2. 用 Python 读取 `SHA256SUMS.txt`，按 `上游原文/<路径>` 计算 `hashlib.sha256` 并逐项比对，核对文件数量为 62 且无多余/缺失文件。
3. 抽查本专题注释中的代码块：按注释标题给出的原文件路径与行号范围，在 `MISP-2.5.56/<路径>` 中逐行比对，应一致（代码块未改动字符）。
4. 需要与上游仓库核对时，使用固定提交 `e00656f43c0f4f7cf4c38911bf3ecb4766c4a911` 下的同路径文件比对字节。

## 版本说明与限制

- 本目录是专题写作时点的静态快照，不代表 MISP 后续版本行为；2.5 系列后续提交可能改动代码、字段或默认值。
- 归档文件仅用于机制阅读与引用定位，不是可部署的完整 MISP 发行包：缺少入口脚本、Composer 依赖、前端、数据库迁移、大部分控制器与视图、后台任务行为类、外部脚本与数据仓库，不能据此直接安装运行。
- 本次未安装、启动或执行 MISP、PHP、MySQL/MariaDB、Redis、worker、Suricata、YARA 或任何脚本；未运行 API、Feed、同步、导出或检测规则。所有机制结论均为固定提交的静态阅读结果，运行期行为与未归档实现见专题主文第 13、14 章与来源说明。

<!-- kb-navigation:start -->

- [MISP-2.5.56/](MISP-2.5.56/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
