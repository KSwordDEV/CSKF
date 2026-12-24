# Presidio 敏感信息识别与匿名化

本专题以 Microsoft 开源的 Presidio（标签 `2.2.366`，提交 `211afc337241aee8bf495f282e83ef639a5d015f`）为样本，拆解敏感信息识别、匿名化与结构化/镜像数据脱敏的机制：`RecognizerRegistry` 与 `PatternRecognizer` 的正则、上下文词、deny list 与校验和；`EntityRecognizer` 体系与 `RecognizerResult` 语义；NLP 引擎（spaCy/Transformers/NoOp）与 Hugging Face NER 的模型加载、标签映射与分块；`AnalyzerEngine` 的识别器遍历、上下文增强、分数阈值、allow list 与批量分析；`AnonymizerEngine` 的冲突裁剪、从后向前替换、`replace`/`mask`/`hash`/`encrypt`/`redact`/`keep`/`custom` 运算符与 `OperatorConfig`；`DeanonymizeEngine` 回填；`presidio-structured` 的抽样/列级分析与 DataFrame/JSON 原地脱敏；`presidio-image-redactor` 的 OCR、置信度阈值、框选映射与矩形涂黑；以及三层 Provider 配置装配、三个 Flask 服务入口、日志与决策解释。重点不在“如何部署 Presidio”，而在“识别与脱敏结论由哪些代码路径产生、哪些默认值和配置会改变结论、哪些地方存在结构性盲区与可观测信号”。

内容全部来自公开仓库固定提交的源码、配置、文档与元数据的静态阅读和文本分析。没有安装、编译、启动或导入 Presidio、任何 Python 包、spaCy/Transformers/Hugging Face 模型、OCR、Tesseract、Flask 服务、Docker 或测试/部署脚本；没有运行任何分析、匿名化、回填、结构化/镜像脱敏、OCR、正则、校验和、哈希、加解密、YAML 加载、HTTP 请求或扫描，也没有运行任何 Sigma/YARA/Suricata 规则或隔离验证。核对的是上游文件与 SHA-256，不是运行结果。

## 固定上游

| 项目 | 值 |
| --- | --- |
| 上游仓库 | <https://github.com/microsoft/presidio>（根 `README.MD:2` 声明项目已迁移到 `data-privacy-stack/presidio`） |
| 稳定发布标签 | `2.2.366`（轻量标签，`git cat-file -t` 返回 `commit`；58 个标签中数值最高且非预发布/候选版） |
| 固定提交 | `211afc337241aee8bf495f282e83ef639a5d015f`（提交标题 “Release 2.2.366 / 0.0.62 (#2424)”，2026-10-27） |
| 许可 | MIT（根 `LICENSE`，`Copyright (c) Presidio Contributors.`，1,105 字节/21 行） |
| 取得方式 | 稀疏浅克隆 `--depth 1 --branch 2.2.366 --filter=blob:none --sparse`，稀疏检出 `presidio-analyzer presidio-anonymizer presidio-structured presidio-image-redactor presidio-cli docs`；归档时按路径取 `git cat-file blob HEAD:<path>` 原始字节（LF），逐文件复核 blob SHA-1；取得日期 2026-12-21 |
| 归档体量 | 90 个文件、517,691 字节、13,638 行（根目录 4、`presidio-analyzer` 38、`presidio-anonymizer` 26、`presidio-structured` 7、`presidio-image-redactor` 8、`docs` 7）；单文件最大 `presidio-analyzer/presidio_analyzer/recognizer_registry/recognizers_loader_utils.py`（34,252 字节/833 行） |
| 校验清单 | [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 共 90 行、12,836 字节，自身 SHA-256 为 `e7a404d5efd7d04ff3a06789644c6768c99b4d09ca5da5770d6ae6c5f55b83a1` |

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（15 章）：专题定位与固定上游、仓库结构与主数据流、识别器抽象、正则/deny list/上下文/校验和、注册表与配置加载、NLP 引擎/模型加载/NER/分块、AnalyzerEngine 主流程与批次/冲突、置信度评分与阈值/allow list、AnonymizerEngine 冲突裁剪与替换顺序、运算符体系与 operator config、Deanonymize 回填与批量引擎、presidio-structured、presidio-image-redactor、配置/服务/日志/决策解释、静态观察差异/盲区/未执行声明 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数（114 处）、覆盖文件与行号范围、与主文章节对应、复验方法（含 `SHA256SUMS.txt` 自身 SHA-256） |
| [拆解注释/01-识别器与注册表-正则-校验和-上下文.md](拆解注释/01-识别器与注册表-正则-校验和-上下文.md) | `EntityRecognizer` 契约与去重、`Pattern`/`PatternRecognizer`、`score_thresholds`、信用卡/IBAN/电话/URL 识别器、`RecognizerRegistry`/Provider 与 `recognizers_loader_utils` 配置加载（23 处节选） |
| [拆解注释/02-分析管线-上下文增强-NLP引擎-NER.md](拆解注释/02-分析管线-上下文增强-NLP引擎-NER.md) | `AnalyzerEngine` 构造与 `analyze`、上下文增强编排与 `LemmaContextAwareEnhancer`、阈值/allow list/决策解释清理、NLP Provider 与 spaCy/Transformers 引擎、NER 映射、Hugging Face NER、分块去重、`TokenizerBasedTextChunker`、`BatchAnalyzerEngine`（28 处节选） |
| [拆解注释/03-匿名化引擎-冲突处理-运算符-回填.md](拆解注释/03-匿名化引擎-冲突处理-运算符-回填.md) | `AnonymizerEngine` 主流程/冲突策略/合并/包含裁剪、`EngineBase` 从后向前替换与坐标归一化、`TextReplaceBuilder`、`DeanonymizeEngine`、`OperatorConfig`、工厂与各运算符、AES-CBC、校验器、匿名化 Flask 服务（25 处节选） |
| [拆解注释/04-结构化脱敏-镜像脱敏-OCR与框选.md](拆解注释/04-结构化脱敏-镜像脱敏-OCR与框选.md) | `StructuredEngine`、`JsonAnalysisBuilder`/`PandasAnalysisBuilder` 列级策略、`PandasDataProcessor`/`JsonDataProcessor` 原地脱敏、`ImageAnalyzerEngine` OCR 阈值/框映射/缩放、`ImageRedactorEngine` 涂黑、`BboxProcessor`、OCR 适配与预处理（19 处节选） |
| [拆解注释/05-配置装配-服务端点-日志与决策解释.md](拆解注释/05-配置装配-服务端点-日志与决策解释.md) | `AnalyzerEngineProvider`/`RecognizerRegistryProvider` 配置优先级、默认 YAML、analyzer/anonymizer/image-redactor 三个 Flask 入口、`AppTracer`、`AnalysisExplanation`、`docker-compose.yml`、`decision_process.md`（19 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、观测字段与判据、C1～C9 行为链、源码依据对照、误报/绕过/盲区、查询与验证方向草稿（未执行，非可部署规则）、证据边界与未执行声明 |
| [上游原文/README.md](上游原文/README.md) | 固定版本/提交与许可、选取与排除原则、分组体量统计表、校验文件说明（含清单自身 SHA-256）、90 个归档文件逐文件清单（路径/字节/行数/SHA-256） |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `Presidio-2.2.366/...`），两空格分隔、UTF-8 无 BOM、LF |
| [来源说明](../../../../参考资料/来源说明/红队与对抗/Presidio敏感信息识别与匿名化.md) | 已归档来源与选取原则、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～4 章：确认固定上游与归档范围，理解 `RecognizerResult`、`EntityRecognizer`、`PatternRecognizer` 与校验和/上下文的基本语义。
2. 读第 5～8 章并对照 [01 注释](拆解注释/01-识别器与注册表-正则-校验和-上下文.md) 与 [02 注释](拆解注释/02-分析管线-上下文增强-NLP引擎-NER.md)：把 YAML 到识别器实例的加载、NLP 引擎与模型加载、`AnalyzerEngine.analyze`、上下文加分、阈值优先级、去重与 allow list 落实到具体行号。
3. 读第 9～11 章与 [03 注释](拆解注释/03-匿名化引擎-冲突处理-运算符-回填.md)：核对冲突策略（同类型合并与包含裁剪）、从后向前替换与坐标归一化、各运算符默认值与校验边界、随机盐哈希与 AES-CBC、去匿名化回填约束。
4. 读第 12～13 章与 [04 注释](拆解注释/04-结构化脱敏-镜像脱敏-OCR与框选.md)：关注列级策略（`most_common`/`highest_confidence`/`mixed`）与抽样、DataFrame/JSON 原地修改、结构化路径跳过 `operator.validate`、OCR 阈值/框映射/涂黑与元数据盲区。
5. 读第 14 章与 [05 注释](拆解注释/05-配置装配-服务端点-日志与决策解释.md)：核对三层 Provider 优先级与回退差异、默认 YAML 值、三个服务的环境变量与错误状态码、`decision_process` 日志与 `AnalysisExplanation` 的泄露面。
6. 读第 15 章与 [检测映射.md](检测映射.md)。先看“未执行”标注，再用 C1～C9 行为链检查观测点覆盖；第 6 节只是查询与验证方向的文字草稿，不是可部署的 Sigma/YARA/Suricata 规则；隔离验证设计未执行。
7. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的来源与已知缺口见[来源说明](../../../../参考资料/来源说明/红队与对抗/Presidio敏感信息识别与匿名化.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `microsoft/presidio` 标签 `2.2.366`（提交 `211afc337241aee8bf495f282e83ef639a5d015f`）的 90 个选定文件（根目录 4、`presidio-analyzer` 38、`presidio-anonymizer` 26、`presidio-structured` 7、`presidio-image-redactor` 8、`docs` 7），共 517,691 字节、13,638 行，逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。行号均相对 `上游原文/Presidio-2.2.366/` 中的固定提交文件。
- 源码分析：机制主文（15 个二级章节、9,600 汉字）、五篇逐段注释（共 114 处上游原文精确节选，代码字符未改动，仅去掉行尾回车）与检测映射（7 个二级章节、C1～C9 九条行为链）中的调用链、字段、默认值、分支与差异均来自上述文件；所有绕过判断、误报/漏报盲区、检测判据、查询与验证方向及隔离验证步骤属于静态推演，**未执行验证**。
- 本机实测：无。未安装任何 Python 依赖，未加载任何 spaCy/Transformers/Hugging Face 模型，未启动 Flask 服务或 Docker，未调用 `/analyze`、`/anonymize`、`/deanonymize`、`/redact` 等任何端点，未运行任何正则、校验和、哈希、加解密、OCR、图像处理或结构化脱敏，未访问任何外部 URL（包括 `spacy.cli.download` 与 `hf_pipeline` 可能发起的外连），未验证日志格式、并发、超时或资源消耗。
- 已知缺口：`presidio-cli/`、`logging.ini`、各包 `pyproject.toml`、`input_validation/` 校验模型、100 余个国家特定识别器、未选通用识别器与 `iban_patterns.py`、`third_party/` 与 `llm_utils/`、Stanza/Slim 引擎、DICOM 两个引擎与 Document Intelligence OCR、`ahds_surrogate.py`、`docs/` 其余 78 篇、根 `NOTICE`/`CHANGELOG.md` 与模型权重/模型卡均未归档（仅登记）；静态差异与源码边界（`conflict_resolution_strategy.py` 的 `NONE` 文档与枚举不一致、`_remove_low_scores` 未接线、结构化路径不调用 `operator.validate`、`validate_type` 对假值跳过、Provider 自动补齐 NLP 识别器、`REGEX_TIMEOUT_SECONDS` 导入时求值、正则超时降级策略相反、`_find_index_of_match_token` 未捕获 `ValueError`、Hash 随机盐、AES-CBC 无认证标签、Hugging Face 未映射实体保留、框映射 to overlap/子串规则与元数据盲区、三套服务无认证等）均为静态阅读结论，未复现运行后果；详见 [机制与源码拆解.md](机制与源码拆解.md) 第 15 章与[来源说明](../../../../参考资料/来源说明/红队与对抗/Presidio敏感信息识别与匿名化.md)。

## 来源与许可摘要

- 上游：<https://github.com/microsoft/presidio>，标签 `2.2.366`（轻量标签），提交 `211afc337241aee8bf495f282e83ef639a5d015f`，取得日期 2026-12-21。许可 MIT（根目录 `LICENSE`，`Copyright (c) Presidio Contributors.`）；归档的 `LICENSE`、`README.MD`、`SECURITY.md`、`docker-compose.yml`、源码、默认 YAML 与 7 篇 `docs/` 原文保持原样，未改动任何字符、行尾或编码。
- 归档：`上游原文/Presidio-2.2.366/` 共 90 个文件、517,691 字节、13,638 行，单文件最大 `presidio-analyzer/presidio_analyzer/recognizer_registry/recognizers_loader_utils.py`（34,252 字节/833 行），全部小于 5 MB。选取范围与分组体量见 [上游原文/README.md](上游原文/README.md)；未复制整仓，未检出 Git 历史。
- 仅登记未复制：`presidio-cli/` 11 个文件、各包构建/发布辅助与 `logging.ini`/`pyproject.toml`、`input_validation/`、`country_specific/` 与其余通用/第三方/LLM 识别器、`presidio-image-redactor` 的 DICOM 两引擎与 Document Intelligence OCR、`presidio-anonymizer` 的 `ahds_surrogate.py`/`batch_deanonymize_engine.py`、`docs/` 其余 78 篇、根 `NOTICE`/`CHANGELOG.md` 与模型权重/模型卡；理由与替代说明见[来源说明](../../../../参考资料/来源说明/红队与对抗/Presidio敏感信息识别与匿名化.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../../参考资料/来源说明/红队与对抗/Presidio敏感信息识别与匿名化.md)。

## 相邻目录

- 上级导航：[应用安全工程](../../README.md)
- 相邻目录：[OWASP安全速查手册](../../OWASP安全速查手册/README.md)（应用安全通用速查，可与本专题的脱敏边界与部署风险对照）
- 相关专题：[LLM Guard 提示注入与数据防护](../../../../AI应用/LLM%20Guard提示注入与数据防护/README.md)（其匿名化底座调用 Presidio，可与本专题的识别器/匿名化运算符与数据泄露面交叉对照）
- 知识库导航：[知识库](../../../../README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
