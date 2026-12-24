# 上游原文说明：LLM Guard v0.3.16

本目录是专题 [LLM Guard 提示注入与数据防护](../README.md) 的上游原文归档。内容为 GitHub 仓库 `protectai/llm-guard` 标签 `v0.3.16`（提交 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`）的 90 个选定文件，按仓库相对路径原样保存在 `LLM-Guard-v0.3.16/` 下，逐字节未改动。取得日期 2026-12-21。

## 固定版本与许可

- 上游：<https://github.com/protectai/llm-guard>，标签 `v0.3.16`，提交 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`。
- 许可：MIT。根目录 `LICENSE` 原文随附（`Copyright (c) Protect AI`，`LLM-Guard-v0.3.16/LICENSE`，1,115 字节/21 行）；归档的 `README.md`、`SECURITY.md`、`pyproject.toml`、源码与 `docs/` 文件均保留原样。
- 注意：仓库 MIT 许可只覆盖代码与随仓库文档。各扫描器常量指向的 HuggingFace 模型仓库（权重与模型卡）不在本归档内，模型许可、gated 条件与文件哈希未核对，见[来源说明](../../../参考资料/来源说明/红队与对抗/LLM%20Guard提示注入与数据防护.md)。

## 选取与排除

- 选取原则：围绕扫描管线与结果协议、PromptInjection、Anonymize/Vault/Deanonymize、Presidio 与 NER 底座、输入/输出扫描器、分块/截断、模型加载、FastAPI 服务层（配置/认证/路由/并发/指标）与对应文档选取 90 个文件（归档规模上限）。
- 已选并归档（90 个）：
  - 根目录 4 个：`LICENSE`、`README.md`、`SECURITY.md`、`pyproject.toml`；
  - `llm_guard/` 核心 7 个：`__init__.py`、`evaluate.py`、`exception.py`、`model.py`、`util.py`、`transformers_helpers.py`、`vault.py`；
  - `llm_guard/input_scanners/` 18 个：`__init__.py`、`anonymize.py`、`ban_code.py`、`ban_competitors.py`、`ban_substrings.py`、`ban_topics.py`、`base.py`、`code.py`、`gibberish.py`、`invisible_text.py`、`language.py`、`prompt_injection.py`、`regex.py`、`secrets.py`、`sentiment.py`、`token_limit.py`、`toxicity.py`、`util.py`；
  - `llm_guard/input_scanners/anonymize_helpers/` 13 个：`__init__.py`、`analyzer.py`、`faker.py`、`ner_mapping.py`、`regex_patterns.py`、`transformers_recognizer.py`、`predefined_recognizers/__init__.py`、`predefined_recognizers/phone_recognizer.py`、`predefined_recognizers/zh/__init__.py`、`predefined_recognizers/zh/crypto_recognizer.py`、`predefined_recognizers/zh/custom_pattern_recognizer.py`、`predefined_recognizers/zh/email_recognizer.py`、`predefined_recognizers/zh/ip_recognizer.py`；
  - `llm_guard/output_scanners/` 24 个：`__init__.py`、`base.py`、`ban_code.py`、`ban_competitors.py`、`ban_substrings.py`、`ban_topics.py`、`bias.py`、`code.py`、`deanonymize.py`、`factual_consistency.py`、`gibberish.py`、`json.py`、`language.py`、`language_same.py`、`malicious_urls.py`、`no_refusal.py`、`reading_time.py`、`regex.py`、`relevance.py`、`sensitive.py`、`sentiment.py`、`toxicity.py`、`url_reachabitlity.py`、`util.py`；
  - `llm_guard_api/` 13 个：根文件 `Dockerfile`、`README.md`、`docker-compose.yml`、`entrypoint.sh`、`pyproject.toml`（5 个）；`app/` 下 `app.py`、`config.py`、`otel.py`、`scanner.py`、`schemas.py`、`util.py`、`version.py`（7 个）；`config/scanners.yml`（1 个）；
  - `docs/` 11 篇：`api/overview.md`；`get_started/attacks.md`、`get_started/best_practices.md`、`get_started/quickstart.md`；`input_scanners/anonymize.md`、`input_scanners/invisible_text.md`、`input_scanners/prompt_injection.md`、`input_scanners/secrets.md`、`input_scanners/token_limit.md`；`output_scanners/deanonymize.md`、`output_scanners/sensitive.md`。
- 未选、仅登记未复制（详见[来源说明](../../../参考资料/来源说明/红队与对抗/LLM%20Guard提示注入与数据防护.md)）：`llm_guard/input_scanners/secrets_plugins/` 目录 95 个文件（1 个 `__init__.py` + 94 个插件，69,833 字节）；`tests/`（41 个文件/106,394 字节）、`examples/`（5 个文件/24,224 字节）、`benchmarks/`（3 个文件/17,665 字节）；`docs/` 其余 56 个文件（698,239 字节）；根目录 `.editorconfig`、`.gitignore`、`.gitleaks.toml`、`.markdownlint.yml`、`.pre-commit-config.yaml`、`.ruff.toml`、`CONTRIBUTING.md`、`Makefile`、`mkdocs.yml`、`pyrightconfig.json`；`llm_guard_api/` 的 `Dockerfile-cuda`、`Makefile`、`openapi.json`、`app/__init__.py`（空文件）；以及 HuggingFace 模型权重/模型卡、第三方依赖与 Sigma/YARA/Suricata 规则。
- 选取理由上的特别说明：`secrets_plugins/` 的 94 个插件文件结构同质且体量较大，专题保留 `secrets.py` 的完整插件装配配置（含 `BittrexDetector`/`BeamerApiTokenDetector` 路径互换两处）并在 02 注释中只核对相关插件文件的类名，不逐个复制；`.markdownlint.yml` 含仓库级规则字面量，复制进知识库会与自写文档自检规范冲突，故不归档。

## 分组体量

总计 90 个文件、309,780 字节、8,532 行；单文件最大 `llm_guard_api/app/app.py`（17,680 字节/489 行），全部小于 5 MB。

- `根目录`：4 个 / 11,978 字节 / 259 行
- `llm_guard/（核心）`：7 个 / 20,902 字节 / 603 行
- `llm_guard/input_scanners/`：18 个 / 85,989 字节 / 2,489 行
- `llm_guard/input_scanners/anonymize_helpers/`：13 个 / 48,167 字节 / 1,241 行
- `llm_guard/output_scanners/`：24 个 / 60,645 字节 / 1,797 行
- `llm_guard_api/（根文件）`：5 个 / 3,662 字节 / 123 行
- `llm_guard_api/app/`：7 个 / 39,189 字节 / 1,108 行
- `llm_guard_api/config/`：1 个 / 3,963 字节 / 173 行
- `docs/api/`：1 个 / 3,037 字节 / 70 行
- `docs/get_started/`：3 个 / 6,684 字节 / 146 行
- `docs/input_scanners/`：5 个 / 19,915 字节 / 413 行
- `docs/output_scanners/`：2 个 / 5,649 字节 / 110 行

## 完整文件清单

下表路径相对 `上游原文/`，字节与行数按归档文件实际内容统计（行数按换行切分计数）：

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `LLM-Guard-v0.3.16/LICENSE` | 1,115 | 21 |
| `LLM-Guard-v0.3.16/README.md` | 6,371 | 117 |
| `LLM-Guard-v0.3.16/SECURITY.md` | 1,718 | 36 |
| `LLM-Guard-v0.3.16/pyproject.toml` | 2,774 | 85 |
| `LLM-Guard-v0.3.16/llm_guard/__init__.py` | 75 | 3 |
| `LLM-Guard-v0.3.16/llm_guard/evaluate.py` | 4,977 | 119 |
| `LLM-Guard-v0.3.16/llm_guard/exception.py` | 54 | 2 |
| `LLM-Guard-v0.3.16/llm_guard/model.py` | 1,436 | 43 |
| `LLM-Guard-v0.3.16/llm_guard/util.py` | 7,601 | 234 |
| `LLM-Guard-v0.3.16/llm_guard/transformers_helpers.py` | 5,659 | 167 |
| `LLM-Guard-v0.3.16/llm_guard/vault.py` | 1,100 | 35 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/__init__.py` | 916 | 37 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize.py` | 14,794 | 357 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/ban_code.py` | 3,170 | 94 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/ban_competitors.py` | 3,835 | 112 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/ban_substrings.py` | 4,665 | 140 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/ban_topics.py` | 5,643 | 159 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/base.py` | 829 | 24 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/code.py` | 5,684 | 172 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/gibberish.py` | 3,565 | 110 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/invisible_text.py` | 1,246 | 45 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/language.py` | 3,794 | 109 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/prompt_injection.py` | 6,470 | 191 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/regex.py` | 3,454 | 103 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/secrets.py` | 17,113 | 502 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/sentiment.py` | 1,944 | 55 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/token_limit.py` | 2,603 | 76 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/toxicity.py` | 3,915 | 123 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/util.py` | 2,349 | 80 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/__init__.py` | 487 | 17 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/analyzer.py` | 5,593 | 160 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/faker.py` | 2,972 | 72 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/ner_mapping.py` | 11,785 | 362 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/regex_patterns.py` | 10,439 | 216 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/transformers_recognizer.py` | 13,147 | 316 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/predefined_recognizers/__init__.py` | 524 | 22 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/predefined_recognizers/phone_recognizer.py` | 238 | 5 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/predefined_recognizers/zh/__init__.py` | 393 | 13 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/predefined_recognizers/zh/crypto_recognizer.py` | 296 | 8 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/predefined_recognizers/zh/custom_pattern_recognizer.py` | 618 | 16 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/predefined_recognizers/zh/email_recognizer.py` | 371 | 12 |
| `LLM-Guard-v0.3.16/llm_guard/input_scanners/anonymize_helpers/predefined_recognizers/zh/ip_recognizer.py` | 1,304 | 22 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/__init__.py` | 1,297 | 50 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/ban_code.py` | 1,026 | 37 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/ban_competitors.py` | 1,569 | 47 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/ban_substrings.py` | 2,538 | 69 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/ban_topics.py` | 1,517 | 45 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/base.py` | 855 | 25 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/bias.py` | 3,424 | 104 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/code.py` | 1,655 | 49 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/deanonymize.py` | 5,249 | 152 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/factual_consistency.py` | 2,998 | 88 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/gibberish.py` | 1,304 | 40 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/json.py` | 3,953 | 121 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/language.py` | 1,557 | 44 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/language_same.py` | 2,902 | 85 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/malicious_urls.py` | 3,429 | 102 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/no_refusal.py` | 4,894 | 153 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/reading_time.py` | 1,658 | 44 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/regex.py` | 1,496 | 42 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/relevance.py` | 5,935 | 162 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/sensitive.py` | 4,058 | 105 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/sentiment.py` | 1,002 | 27 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/toxicity.py` | 1,378 | 42 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/url_reachabitlity.py` | 1,786 | 57 |
| `LLM-Guard-v0.3.16/llm_guard/output_scanners/util.py` | 3,165 | 107 |
| `LLM-Guard-v0.3.16/llm_guard_api/README.md` | 73 | 3 |
| `LLM-Guard-v0.3.16/llm_guard_api/Dockerfile` | 1,625 | 49 |
| `LLM-Guard-v0.3.16/llm_guard_api/docker-compose.yml` | 202 | 9 |
| `LLM-Guard-v0.3.16/llm_guard_api/entrypoint.sh` | 270 | 7 |
| `LLM-Guard-v0.3.16/llm_guard_api/pyproject.toml` | 1,492 | 55 |
| `LLM-Guard-v0.3.16/llm_guard_api/app/app.py` | 17,680 | 489 |
| `LLM-Guard-v0.3.16/llm_guard_api/app/config.py` | 2,894 | 88 |
| `LLM-Guard-v0.3.16/llm_guard_api/app/otel.py` | 3,329 | 85 |
| `LLM-Guard-v0.3.16/llm_guard_api/app/scanner.py` | 10,914 | 311 |
| `LLM-Guard-v0.3.16/llm_guard_api/app/schemas.py` | 1,185 | 40 |
| `LLM-Guard-v0.3.16/llm_guard_api/app/util.py` | 3,163 | 94 |
| `LLM-Guard-v0.3.16/llm_guard_api/app/version.py` | 24 | 1 |
| `LLM-Guard-v0.3.16/llm_guard_api/config/scanners.yml` | 3,963 | 173 |
| `LLM-Guard-v0.3.16/docs/api/overview.md` | 3,037 | 70 |
| `LLM-Guard-v0.3.16/docs/get_started/attacks.md` | 2,319 | 47 |
| `LLM-Guard-v0.3.16/docs/get_started/best_practices.md` | 2,381 | 31 |
| `LLM-Guard-v0.3.16/docs/get_started/quickstart.md` | 1,984 | 68 |
| `LLM-Guard-v0.3.16/docs/input_scanners/anonymize.md` | 6,903 | 136 |
| `LLM-Guard-v0.3.16/docs/input_scanners/invisible_text.md` | 2,264 | 56 |
| `LLM-Guard-v0.3.16/docs/input_scanners/prompt_injection.md` | 5,157 | 97 |
| `LLM-Guard-v0.3.16/docs/input_scanners/secrets.md` | 2,846 | 64 |
| `LLM-Guard-v0.3.16/docs/input_scanners/token_limit.md` | 2,745 | 60 |
| `LLM-Guard-v0.3.16/docs/output_scanners/deanonymize.md` | 1,310 | 36 |
| `LLM-Guard-v0.3.16/docs/output_scanners/sensitive.md` | 4,339 | 74 |

## 校验方式

- `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，行格式为 `<sha256>  <相对 上游原文/ 的标签目录路径>`（两空格分隔），UTF-8 无 BOM、LF 换行；不包含本 README 与校验文件自身。`SHA256SUMS.txt` 自身 11,081 字节，SHA-256 为 `5201872d51df521c514105981c608204c0326d057ef5dc3a55bdc9898a699384`。
- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt`；或使用 Python 读取 `SHA256SUMS.txt` 逐行对 `上游原文/` 下文件计算 `hashlib.sha256` 并比较。应得到 90 个文件全部一致，且 `LLM-Guard-v0.3.16/` 下除本 README 与 `SHA256SUMS.txt` 外的文件集合与清单完全一致。
- 提交核对：上游克隆目录执行 `git -C <克隆目录> rev-parse HEAD` 应为 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`，`git -C <克隆目录> describe --tags --exact-match` 应为 `v0.3.16`。归档文件在复制时逐字节比对一致。
- 引用格式：引用归档原文时写 `上游原文/LLM-Guard-v0.3.16/<路径>` 并附行号；引用归档说明时指向本 README 或 [SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。专题正文与注释见 [机制与源码拆解.md](../机制与源码拆解.md)、[拆解注释/README.md](../拆解注释/README.md)、[检测映射.md](../检测映射.md)。

## 限制

- 行号对应固定提交 `32b14a4a2fa398df8b77fd748ee4bd387a4ac5ce`，不代表上游之后的分支或新版本；上游后续改动（新增/重命名/删除扫描器、默认阈值变化）不在本归档范围。
- 归档只包含源码与文档的静态文本，不含任何模型权重、词库（NLTK `vader_lexicon`/`punkt_tab`、spaCy `en_core_web_sm`/`zh_core_web_sm`）、第三方依赖、`secrets_plugins` 实现文件、测试/示例/基准数据或运行日志；因此无法仅凭本目录核对模型许可、推理效果、插件加载结果与运行时行为。
- 未执行任何安装、编译、导入、模型加载、扫描、服务启动、端点调用、外部请求或检测规则运行；所有绕过、误报/漏报、并发与日志行为判断均为静态阅读推演，已在机制文与注释中逐处标明“未执行验证/静态推断”。
- 本归档不含 `上游原文/README.md` 与 `SHA256SUMS.txt` 的哈希自校验值（见上节正文给出的 `SHA256SUMS.txt` 自身 SHA-256）；如校验文件被改动，需重新与上述哈希和文件集合核对。

<!-- kb-navigation:start -->

- [LLM-Guard-v0.3.16/](LLM-Guard-v0.3.16/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
