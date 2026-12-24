# 拆解注释目录说明

本目录是 LLM Guard 提示注入与数据防护专题的逐段中文注释，共 5 篇、99 处上游原文精确节选。每篇都绑定 `上游原文/` 下固定提交文件的实际行号：每个小节先给出 `原文件 路径 L起-止：`，随后是从归档原文逐行抽取、未改动任何字符的代码块（语言标注按文件扩展名），再以中文条目逐条解释该段的行为、默认值、分支、调用关系与可见边界。上游原文与中文补写分文件保存。只做静态阅读，未安装、编译、导入或运行 LLM Guard、任何 Python 包、模型、扫描器、FastAPI 服务或测试脚本。

## 篇目与对应上游

固定上游：<https://github.com/protectai/llm-guard>，标签 `v0.3.16`，提交 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`，许可 MIT。下表“上游路径”均相对 `上游原文/LLM-Guard-v0.3.16/`；行号为该固定提交文件的行号。

| 篇目 | 节选数 | 主题 | 覆盖的上游路径与行范围 | 对应主文 |
| --- | --- | --- | --- | --- |
| [01-扫描管线-结果协议-风险分与模型加载.md](01-扫描管线-结果协议-风险分与模型加载.md) | 17 | 串行 `scan_prompt`/`scan_output`、`fail_fast`、输入/输出 Scanner 协议、`calculate_risk_score`、`chunk_text`/NLTK 分句/带重叠分块/首尾截断、URL 正则与 `extract_urls`、`remove_markdown`、`device`/`lazy_load_dep`、`Model` 数据类、ONNX/PyTorch 分类与 NER 加载、`pipeline`、`Vault` | `llm_guard/evaluate.py` L23-69、L72-119；`llm_guard/input_scanners/base.py` L5-24；`llm_guard/output_scanners/base.py` L5-25；`llm_guard/util.py` L132-142、L145-158、L161-187、L190-195、L198-207、L210-234、L100-129；`llm_guard/model.py` L8-43；`llm_guard/transformers_helpers.py` L14-40、L43-97、L100-143、L149-167；`llm_guard/vault.py` L4-35 | [机制与源码拆解.md](../机制与源码拆解.md) 第 3、4、5、11、12 章 |
| [02-输入防护-PromptInjection-不可见文本-密钥与规则.md](02-输入防护-PromptInjection-不可见文本-密钥与规则.md) | 21 | PromptInjection 三个模型常量与五种 MatchType、阈值/模型装配与 scan 标签换算；InvisibleText 的 Unicode 类别删除；Secrets 自定义插件路径、内置检测器、路径互换、熵/脱敏模式、`redact_value`、临时文件落盘与 scan；Regex 匹配类型、构造默认值与 scan；BanSubstrings 常量、大小写、`contains_all` 与 0.0 分支；TokenLimit 构造、token 分块与 `<` 边界/分块日志；输入扫描器工厂与 `__init__` 导出 | `llm_guard/input_scanners/prompt_injection.py` L22-71、L74-116、L119-167、L169-191；`llm_guard/input_scanners/invisible_text.py` L10-45；`llm_guard/input_scanners/secrets.py` L17-37、L74-85、L414-424、L432-457、L459-502；`llm_guard/input_scanners/regex.py` L14-33、L44-73、L75-103；`llm_guard/input_scanners/ban_substrings.py` L12-49、L59-96、L98-140；`llm_guard/input_scanners/token_limit.py` L21-43、L45-59、L61-76；`llm_guard/input_scanners/util.py` L21-80；`llm_guard/input_scanners/__init__.py` L1-37 | [机制与源码拆解.md](../机制与源码拆解.md) 第 6、9、11、12 章 |
| [03-匿名化回填-Anonymize-Vault-Deanonymize-Sensitive.md](03-匿名化回填-Anonymize-Vault-Deanonymize-Sensitive.md) | 23 | Anonymize 默认实体与支持语言、构造与语言校验、实体追加/识别器装配、冲突合并与重叠裁剪、占位符格式、`_anonymize` 计数与 Vault 复用/逆序替换、`remove_single_quotes` 与 scan 入 Vault；Deanonymize 四种匹配策略、空 Vault 与恒定有效返回；Sensitive 构造与 scan（空输出返回 prompt、固定 `en`）；`_add_recognizers`、`_get_nlp_engine`、`get_transformers_recognizer`、`get_analyzer`；TransformersRecognizer 加载/analyze/chunk；默认与中文正则组；Faker 固定种子与映射；`DEBERTA_AI4PRIVACY_v2_CONF` 与键名不一致 | `llm_guard/input_scanners/anonymize.py` L27-43、L54-89、L91-126、L128-202、L230-236、L238-287、L288-305、L307-357；`llm_guard/output_scanners/deanonymize.py` L18-62、L64-115、L118-152；`llm_guard/output_scanners/sensitive.py` L28-79、L81-105；`llm_guard/input_scanners/anonymize_helpers/analyzer.py` L22-93、L96-135、L138-160；`llm_guard/input_scanners/anonymize_helpers/transformers_recognizer.py` L87-149、L159-198、L200-249；`llm_guard/input_scanners/anonymize_helpers/regex_patterns.py` L34-65、L99-124；`llm_guard/input_scanners/anonymize_helpers/faker.py` L1-72；`llm_guard/input_scanners/anonymize_helpers/ner_mapping.py` L173-234 | [机制与源码拆解.md](../机制与源码拆解.md) 第 7、8、12 章 |
| [04-输出与内容扫描器-主题-代码-毒性-语言-URL.md](04-输出与内容扫描器-主题-代码-毒性-语言-URL.md) | 20 | 输出扫描器工厂；BanTopics 零样本单标签与阈值多版本；输入 BanCode 预处理与全文日志；Code 代码块提取与 `is_blocked` 双向语义；Language 的 MatchType/scan；Toxicity 七标签；Gibberish 标签换算；Sentiment VADER 与日志文案反向/除零边界；MaliciousURLs；URLReachability 同步 GET 与边界；Relevance 编码/相似度/风险分轴；FactualConsistency 句对截断/标签假设/风险分轴；Bias 拼接；LanguageSame 交集；JSON 递归正则与修复回写；ReadingTime；NoRefusal；NoRefusalLight 28 条短语；输出 BanCode 复用 | `llm_guard/output_scanners/util.py` L27-107；`llm_guard/input_scanners/ban_topics.py` L100-159；`llm_guard/input_scanners/ban_code.py` L67-94；`llm_guard/input_scanners/code.py` L113-172；`llm_guard/input_scanners/language.py` L27-56、L87-109；`llm_guard/input_scanners/toxicity.py` L96-123；`llm_guard/input_scanners/gibberish.py` L83-110；`llm_guard/input_scanners/sentiment.py` L15-55；`llm_guard/output_scanners/malicious_urls.py` L72-102；`llm_guard/output_scanners/url_reachabitlity.py` L17-57；`llm_guard/output_scanners/relevance.py` L125-162；`llm_guard/output_scanners/factual_consistency.py` L56-88；`llm_guard/output_scanners/bias.py` L80-104；`llm_guard/output_scanners/language_same.py` L51-85；`llm_guard/output_scanners/json.py` L72-121；`llm_guard/output_scanners/reading_time.py` L15-44；`llm_guard/output_scanners/no_refusal.py` L85-107、L117-153；`llm_guard/output_scanners/ban_code.py` L9-37 | [机制与源码拆解.md](../机制与源码拆解.md) 第 9、10、11 章 |
| [05-服务端-配置-FastAPI-并发-认证-日志指标.md](05-服务端-配置-FastAPI-并发-认证-日志指标.md) | 18 | `scanners.yml` 全局/输入/输出段；`config.py` 的 Pydantic 模型、`!envvar` 替换与 YAML 加载；`create_app` 单 Vault 与 FastAPI 装配；认证依赖；惰性加载闭包；CORS/限流/基础路由；`/analyze/output` 线程池串行与超时；`/scan/output` 与 `/scan/prompt` 的并行 gather/异常语义；`/metrics`、shutdown 与异常处理器；`torch.set_num_threads(1)` 与 `scanners.valid`；`_configure_model` 原地改写；输入/输出扫描器装配（Vault 注入、ONNX 列表、模型映射与共享覆盖）；`InputIsInvalid` 与 `ascan_*`；`entrypoint.sh` | `llm_guard_api/config/scanners.yml` L1-24、L27-92、L94-173；`llm_guard_api/app/config.py` L11-88；`llm_guard_api/app/app.py` L57-88、L91-122、L125-158、L161-196、L198-261、L263-331、L395-457、L459-489；`llm_guard_api/app/scanner.py` L31-40、L80-104、L107-167、L170-251、L254-311；`llm_guard_api/entrypoint.sh` L1-7 | [机制与源码拆解.md](../机制与源码拆解.md) 第 3、5、13、14 章 |

合计 17 + 21 + 23 + 20 + 18 = 99 处节选，与 5 篇文档的代码块节选数一致。各篇末尾的“未覆盖范围与复验方法”列出未单列节选的文件/行段。

## 使用说明

- 先读 [机制与源码拆解.md](../机制与源码拆解.md) 了解整体结构，再按主题选读本目录篇目；观测面、字段与检测方向见 [检测映射.md](../检测映射.md)，上游清单与校验见 [上游原文/README.md](../上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
- 行号对应固定提交 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`，不复用上游当前默认分支；需要核对原文时打开 `上游原文/LLM-Guard-v0.3.16/<路径>` 按行号对照；原文与中文补写分文件保存，补写未改动上游字符。
- 每篇末尾都有“未覆盖范围与复验方法”，列出该篇未单列节选的文件/行段；注释中凡标明“静态推断”“未执行验证”的结论均未在运行环境复现。
- 本目录全部篇目的“未安装、未编译、未运行”声明一致：其中的检测效果、绕过、误报/漏报与并发行为判断均来自静态源码阅读，不作实测结论。

## 复验方法

1. 校验原文完整性：进入 `上游原文/` 目录，使用 `sha256sum -c SHA256SUMS.txt`，或用 Python `hashlib.sha256` 逐行读取 `SHA256SUMS.txt` 比对；应得到 90 个文件全部一致、无缺失/多余。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与其自身。
2. 校验提交一致：在取得克隆目录执行 `git -C <克隆目录> rev-parse HEAD`，应为 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`；`git -C <克隆目录> describe --tags --exact-match` 应为 `v0.3.16`。
3. 校验节选与行号：按每篇每节的 `原文件 路径 L起-止` 打开 `上游原文/LLM-Guard-v0.3.16/<路径>`，核对代码块与原文第 L起 至 L止 行逐行一致（代码块由构建脚本从归档原文抽取，不手工改写）；若行号或内容不符，以归档原文与 `SHA256SUMS.txt` 为准并记录差异。
4. 校验篇目与节选数：5 篇文档中存在 `原文件 \`` 引导的节选小节，合计应为 99 处；每篇篇名、主题与上表对应；机制主文二级章节数应为 15（见 [机制与源码拆解.md](../机制与源码拆解.md)）。
5. 链接与格式复验：剥离代码块后检查本目录与专题其它文档的相对链接均指向仓库内实际存在文件；本目录README 的相邻链接（`../机制与源码拆解.md`、`../检测映射.md`、`../上游原文/README.md`、`../上游原文/SHA256SUMS.txt` 等）均应可解析。检查文件为 UTF-8 无 BOM、LF 换行。
6. 本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 LLM Guard 及其依赖。

<!-- kb-navigation:start -->

- [01-扫描管线-结果协议-风险分与模型加载.md](01-扫描管线-结果协议-风险分与模型加载.md)
- [02-输入防护-PromptInjection-不可见文本-密钥与规则.md](02-输入防护-PromptInjection-不可见文本-密钥与规则.md)
- [03-匿名化回填-Anonymize-Vault-Deanonymize-Sensitive.md](03-匿名化回填-Anonymize-Vault-Deanonymize-Sensitive.md)
- [04-输出与内容扫描器-主题-代码-毒性-语言-URL.md](04-输出与内容扫描器-主题-代码-毒性-语言-URL.md)
- [05-服务端-配置-FastAPI-并发-认证-日志指标.md](05-服务端-配置-FastAPI-并发-认证-日志指标.md)

<!-- kb-navigation:end -->
