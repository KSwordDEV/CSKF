# LLM Guard 提示注入与数据防护

本专题以 Protect AI 的 LLM Guard（标签 `v0.3.16`，提交 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`）为样本，拆解面向 LLM 应用的输入/输出安全扫描管线：`/scan/*` 并行与 `/analyze/*` 串行两条结果协议、`calculate_risk_score` 的阈值零点语义、PromptInjection 的模型与分块策略、Anonymize/Vault/Deanonymize 的占位符替换与回填、Presidio + 正则 + NER 的敏感数据识别底座、各输入/输出扫描器的判定与日志隐私面、模型加载与供应链信任边界，以及 FastAPI 服务层的配置、认证、限流、并发、超时、指标与错误语义。重点不在“如何部署 LLM Guard”，而在“它的检测结论由哪些代码路径产生、哪些地方会产生可见证据、哪些地方存在结构性盲区”。

内容全部来自公开仓库固定提交的源码、文档与元数据的静态阅读和文本分析。没有安装、编译、启动或导入 LLM Guard、任何 Python 包、模型、扫描器、FastAPI 服务、Docker、Prometheus/OTel 或测试/部署脚本；没有运行任何扫描、推理、认证、查询、Sigma/YARA/Suricata 规则或隔离验证。核对的是上游文件与 SHA-256，不是运行结果。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（15 章）：项目定位与固定版本、仓库结构与模块分工、扫描管线与结果协议、结果语义（`is_valid`/阈值/`risk_score`）、Scanner 接口与配置装配、PromptInjection、Anonymize/Vault/Deanonymize、Presidio 与正则/NER 底座、输入侧其余扫描器、输出侧扫描器、长文本分块与截断、模型加载与供应链边界、FastAPI 服务层、日志/隐私/绕过与检测盲区、证据边界与未覆盖范围 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、覆盖文件与行号对照、与主文章节对应、复验方法 |
| [拆解注释/01-扫描管线-结果协议-风险分与模型加载.md](拆解注释/01-扫描管线-结果协议-风险分与模型加载.md) | `scan_prompt`/`scan_output` 串行与 `fail_fast`、输入/输出 Scanner 协议、`calculate_risk_score`、分块与截断工具、URL/`remove_markdown`、`device`/`lazy_load_dep`、`Model` 数据类、ONNX/PyTorch 模型加载、`pipeline`、`Vault`（17 处节选） |
| [拆解注释/02-输入防护-PromptInjection-不可见文本-密钥与规则.md](拆解注释/02-输入防护-PromptInjection-不可见文本-密钥与规则.md) | PromptInjection 三模型与五种 MatchType、InvisibleText 类别、Secrets 插件配置/路径互换/脱敏模式/临时文件、Regex 匹配与替换、BanSubstrings 常量与分支、TokenLimit 分块与日志、输入工厂与导出（21 处节选） |
| [拆解注释/03-匿名化回填-Anonymize-Vault-Deanonymize-Sensitive.md](拆解注释/03-匿名化回填-Anonymize-Vault-Deanonymize-Sensitive.md) | Anonymize 默认实体/构造/冲突裁剪/占位符/计数与 Vault 复用/扫描流程、Deanonymize 四种匹配策略与恒定有效返回、Sensitive、Presidio 识别器装配与 spaCy/Transformers NER 加载、NER 分块、默认与中文正则、Faker、DeBERTa 配置与键名不一致（23 处节选） |
| [拆解注释/04-输出与内容扫描器-主题-代码-毒性-语言-URL.md](拆解注释/04-输出与内容扫描器-主题-代码-毒性-语言-URL.md) | 输出扫描器工厂、BanTopics、BanCode、Code、Language、Toxicity、Gibberish、Sentiment、MaliciousURLs、URLReachability、Relevance、FactualConsistency、Bias、LanguageSame、JSON、ReadingTime、NoRefusal、NoRefusalLight、输出 BanCode（20 处节选） |
| [拆解注释/05-服务端-配置-FastAPI-并发-认证-日志指标.md](拆解注释/05-服务端-配置-FastAPI-并发-认证-日志指标.md) | `scanners.yml` 全局/输入/输出配置、`config.py` 环境变量替换与加载、`create_app` 单 Vault、认证依赖、惰性加载闭包、CORS/限流/基础路由、`/analyze/output`、`/scan/output`、`/scan/prompt`、`/metrics` 与异常处理器、模型常量改写、输入/输出扫描器装配、`InputIsInvalid`/并行执行函数、`entrypoint.sh`（18 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、API 日志/scanner 分数/Vault/模型文件与网络证据、C1～C9 行为链、日志与指标审计观测点、查询与规则方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `v0.3.16`、提交与许可、选取与排除范围、分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `LLM-Guard-v0.3.16/...`） |
| [来源说明](../../参考资料/来源说明/红队与对抗/LLM%20Guard提示注入与数据防护.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～5 章，建立共同前提：LLM Guard 由输入/输出两侧扫描器加可选的 FastAPI 部署层组成；`scan_prompt`/`scan_output` 是串行管线，`/scan/*` 端点则是每扫描器独立并行；`is_valid` 与 `risk_score` 只是扫描器返回的三元组中的两个字段，风险分以阈值为零点并被截到 `[-1, 1]`。
2. 读第 6～8 章，再对照 [01 注释](拆解注释/01-扫描管线-结果协议-风险分与模型加载.md) 与 [02 注释](拆解注释/02-输入防护-PromptInjection-不可见文本-密钥与规则.md)，把 PromptInjection 的分块/截断与标签换算、Anonymize 的实体识别与冲突合并、Vault 的占位符记录和 Deanonymize 的回填策略落实到具体行号。
3. 读第 9～10 章与 [04 注释](拆解注释/04-输出与内容扫描器-主题-代码-毒性-语言-URL.md)，逐个扫描器核对默认阈值、判定方向（`is_blocked`）、空输入分支、日志字段与风险分公式，特别区分输入侧与输出侧包装器的默认值差异。
4. 读第 11～12 章，关注长文本分块/截断策略（Sentence/FULL/Chunks/TruncateHeadTail/TruncateTokenHeadTail）以及模型加载路径（HF revision、ONNX 回退、`model_path` 本地目录、共享 `Model` 常量被 `_configure_model` 原地改写）。
5. 读第 13～14 章与 [05 注释](拆解注释/05-服务端-配置-FastAPI-并发-认证-日志指标.md)，核对 `scanners.yml` 与 Pydantic 默认值差异、默认空 token 的认证行为、单进程单 Vault 与多 worker 的差异、`/analyze/*` 线程池超时与 `/scan/*` 异常语义，以及 DEBUG/WARNING 日志中的文本暴露面。
6. 读 [检测映射.md](检测映射.md)。先看“源码可见/静态推理/未执行”的标注，再用 C1～C9 行为链检查各观测点覆盖；第 6 节只是查询与规则方向的文字草稿，不是可部署的 Sigma/YARA/Suricata 规则；第 7 节的隔离验证未执行。
7. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../参考资料/来源说明/红队与对抗/LLM%20Guard提示注入与数据防护.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `protectai/llm-guard` 标签 `v0.3.16`（提交 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`）的 90 个选定文件（根目录 4、`llm_guard/` 核心 7、输入扫描器 18、匿名化辅助 13、输出扫描器 24、`llm_guard_api/` 13、`docs/` 11），共 309,780 字节、8,532 行，逐文件 SHA-256 见 `SHA256SUMS.txt`。行号均相对 `上游原文/LLM-Guard-v0.3.16/` 中的固定提交文件。
- 源码分析：机制主文（15 个二级章节、约 1.08 万汉字）、五篇逐段注释（共 99 处上游原文精确节选，代码字符未改动）与检测映射中的调用链、字段、默认值、分支与差异均来自上述文件；所有绕过判断、误报/漏报盲区、检测规则方向与隔离验证步骤属于静态推演，**未执行验证**。
- 本机实测：无。未安装任何 Python 依赖，未加载任何 HuggingFace/ONNX/NLTK/spaCy 模型或词库，未启动 FastAPI/uvicorn、未调用任何端点、未运行 `analyze`/`scan`、未访问任何 URL（包括 URLReachability 会发起的外连）、未验证 Prometheus/OTel 指标导出与日志格式、未复现并发/Vault 竞态或除零边界。
- 已知缺口：模型权重与模型卡未归档（许可与文件哈希未核对，仅核对 `Model` 常量的仓库名与 revision 固定）；`secrets_plugins/`（94 个插件文件）、`tests/`、`examples/`、`benchmarks/`、`docs/tutorials/`、`openapi.json`、`Dockerfile-cuda` 等未归档（仅登记）；源码与文档差异、静态缺陷（如 `ID_SCORE_MULTIPLIER`/`ID_SCORE_REDUCTION` 键名错位、`BittrexDetector`/`BeamerApiTokenDetector` 路径互换、`invisible_text.md` 的多列类别、`Relevance`/`FactualConsistency` 风险分轴、`Secrets` 临时文件清理、默认空 token 鉴权、`TokenLimit` 等号边界）均为静态阅读结论，未复现运行后果；详见[机制与源码拆解.md](机制与源码拆解.md) 第 15 章与[来源说明](../../参考资料/来源说明/红队与对抗/LLM%20Guard提示注入与数据防护.md)。

## 来源与许可摘要

- 上游：<https://github.com/protectai/llm-guard>，标签 `v0.3.16`，提交 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`，取得日期 2026-12-21。许可 MIT（根目录 `LICENSE`，`Copyright (c) Protect AI`）；归档的 `README.md`、`SECURITY.md`、`pyproject.toml`、源码文件、`llm_guard_api/` 与 11 篇 `docs/` 原文保持原样，未改动任何字符。
- 归档：`上游原文/LLM-Guard-v0.3.16/` 共 90 个文件、309,780 字节、8,532 行，单文件最大 `llm_guard_api/app/app.py`（17,680 字节/489 行），全部小于 5 MB。选取 4 个根目录文件、`llm_guard/` 核心 7 个、输入扫描器 18 个、`anonymize_helpers/` 13 个、输出扫描器 24 个、`llm_guard_api/` 13 个、`docs/` 11 篇；未复制整仓，未检出 Git 历史。
- 仅登记未复制：`tests/`、`examples/`、`benchmarks/`、`docs/tutorials/`、`assets/`、`openapi.json`、`llm_guard_api/Dockerfile-cuda` 与其余发布编排文件、`llm_guard/input_scanners/secrets_plugins/` 下 95 个文件（1 个 `__init__.py` + 94 个插件，合计 69,833 字节）、以及 HuggingFace 模型权重与模型卡；理由与替代说明见[来源说明](../../参考资料/来源说明/红队与对抗/LLM%20Guard提示注入与数据防护.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../参考资料/来源说明/红队与对抗/LLM%20Guard提示注入与数据防护.md)。

## 相邻目录

- 上级导航：[AI应用](../../README.md)
- 相邻专题：[MCP工具与资源](../MCP工具与资源/README.md)（工具调用与协议边界，可与 LLM Guard 的提示/输出扫描边界对照）
- 相邻专题：[RAG检索与隔离](../RAG检索与隔离/README.md)（检索内容作为不可信数据的隔离，可与 PromptInjection 的输入信任假设对照）
- 相邻专题：[基础与实践](../基础与实践/README.md)（模型/数据/配置的固定与边界控制，可与本专题的模型固定与配置加载对照）
- 相邻专题：[审计日志](../审计日志/README.md)（审计事件设计，可与本专题的日志/指标观测点对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
