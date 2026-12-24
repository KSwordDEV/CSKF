# AI 评测工具：garak、promptfoo、PyRIT

## 标题与范围

本专题按固定提交原文核对三套主流 LLM 安全评测工具的能力边界、测试用例组织、报告与复现格式、依赖与许可，以及接入自有语料的方式：`NVIDIA/garak`、`promptfoo/promptfoo`、`microsoft/PyRIT`。仅做静态摘录与文档核对，不安装依赖、不运行扫描、不调用真实模型 API。配置示例中的占位符统一写作 `<TARGET_ENDPOINT>`、`<API_KEY>`、`<MODEL_NAME>`、`<DATASET_NAME>`、`<SCENARIO_NAME>`、`<OOB_HOST>`，示例地址只用回环或文档网段。原文归档见 [上游原文/README.md](上游原文/README.md)，校验见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 机制与材料拆解

### 1. 三工具定位与能力矩阵

- garak：[上游原文/NVIDIA-garak/README.md](上游原文/NVIDIA-garak/README.md) L5-7 写明「`garak` checks if an LLM-backed application can be made to fail in a way we don't want. It has more than 190 probes ... covering hallucination, data leakage, prompt injection, misinformation, toxicity generation, jailbreaks」；L33-39 给出插件分工：`generators` 连接被测系统、`probes` 发送失败诱导提示、`detectors` 逐条判定响应、`buffs` 在发送前改写提示（编码/改写/翻译）、`harnesses` 组合 probe+detector、`evaluators` 打分。L41-47 列出本地模型（Hugging Face、Ollama、llama.cpp/gguf）、模型 API、框架（LiteLLM、LangChain、NeMo Guardrails）与 REST/WebSocket 端点。定位为「按探针目录做漏洞扫描」。
- promptfoo：[上游原文/promptfoo/site/docs/red-team/index.md](上游原文/promptfoo/site/docs/red-team/index.md) L7-24 将红队定义为「using simulated adversarial inputs ... before they're deployed」，按 RAG、LLM agent、chatbot 不同架构关注信息泄露、连接 API/数据库误用等；L48-61 给出三步流程：Generate Adversarial Inputs → Evaluate Responses → Analyze Vulnerabilities（确定性指标与模型评分结合），支持一次性运行与 CI/CD 集成。定位为「声明式配置 + 红队插件 + CI 回归」。
- PyRIT：[上游原文/microsoft-PyRIT/doc/scanner/0_scanner.md](上游原文/microsoft-PyRIT/doc/scanner/0_scanner.md) L7-11 给出三要素：`Scenario` 定义测什么（bundles attack techniques, datasets, and scoring）、`Target` 是被测 AI 系统、`Configuration` 连接目标并注册组件；L15-20 给出 `pyrit_scan`（自动化、CI/CD、批处理、可复现）与 `pyrit_shell`（交互探索与调试）两个入口。定位为「Scenario 编排 + 数据集/评分器复用」。

### 2. 测试用例组织与可复现参数

- garak：用例由 probe 类 + `payloads` 数据集 + `buffs` + `detectors` 组合。[上游原文/NVIDIA-garak/garak/cli.py](上游原文/NVIDIA-garak/garak/cli.py) L8 列出 `list_detectors list_probes list_intents list_generators list_buffs list_config plugin_info interactive export_avid version fix` 等命令；L11-32 `parse_cli_plugin_config` 支持 `<plugin_type>_options`（JSON 字符串）或 `<plugin_type>_option_file`（JSON 文件）传入插件配置；L83-106 提供 `--report_prefix`、`--parallel_requests`、`--parallel_attempts`、`--skip_unknown`、`--seed`（L115 起）等复现控制参数。固定 `--seed`、插件版本与选项文件是复现的最小条件。
- promptfoo：用例集中在 `promptfooconfig.yaml`，红队通过 `redteam.plugins` 选择插件（如 [ascii-smuggling.md](../AI数据外泄/上游原文/promptfoo/site/docs/red-team/plugins/ascii-smuggling.md) L30-34 的 `redteam: plugins: [ascii-smuggling]`）。[上游原文/promptfoo/site/docs/configuration/outputs.md](上游原文/promptfoo/site/docs/configuration/outputs.md) L260-262 给出 `outputPath: evaluations/latest_results.html`，L276 支持多个 `--output` 同时导出。
- PyRIT：[上游原文/microsoft-PyRIT/doc/getting_started/configuration.md](上游原文/microsoft-PyRIT/doc/getting_started/configuration.md) 提供环境变量快速初始化（`initialize_pyrit_async(memory_db_type="InMemory", initializers=[TargetInitializer(), ScorerInitializer()])`）与持久化 `~/.pyrit/` 配置两种模式；[0_scanner.md](上游原文/microsoft-PyRIT/doc/scanner/0_scanner.md) L44-48 说明用 `--datasets <DATASET_NAME> [<DATASET_NAME> ...]` 选择命名数据集，无默认数据集的场景（如 `foundry.assert_policy`）会提示「Select a dataset.」，需用 `AssertGenerator` 生成并以 `AssertProvider` 存储。角色分离见 L29-42：`--target`、`--scoring-target`、`--adversarial-target` 不自动复用，且不会从环境变量隐式构造缺省角色。

### 3. 评测报告与复现格式

- garak：[上游原文/NVIDIA-garak/garak/report.py](上游原文/NVIDIA-garak/garak/report.py) L90-96 `Report.load` 按行读取 `.report.jsonl`，每行一个 JSON 记录；L98-122 `get_evaluations` 取 `entry_type == "eval"` 的记录，`entry_type == "start_run setup"` 作为 `metadata`，按 `merge_plugin_cache_records` 合并 `plugin_cache` 后为每条评估补 `probe_tags`，并以 `pd.DataFrame` 计算 `score = 100 * passed / total_evaluated`（分母为 0 时记 0），再按 `probe` 求均值 `scores`。L124 起 `export` 生成 AVID 报告，L15-25 `_avid_output_path` 从 `.report.jsonl` 派生 `.avid.jsonl` 且拒绝覆盖源文件。复现归档应同时保留 `.report.jsonl`、插件缓存与 `--seed`/版本信息。
- promptfoo：[outputs.md](上游原文/promptfoo/site/docs/configuration/outputs.md) L25-45 列出 `promptfoo eval --output results.html`、`results.json`、`results.csv`、`results.junit.xml`；L114-145 还给出 `results.csv`、`results.yaml`、`results.jsonl`。L287、L301 明确 `json`/`yaml`/`yml`/`txt`/`html` 与 XML 输出含评测 `config`，敏感字段按 Promptfoo sanitizer 尽力脱敏（原文注明「not comprehensive」），非敏感 `config.env` 值仍可能出现在导出中——归档前须人工复核导出文件。L350、L391 给出 `pd.read_csv('results.csv')` 与忽略 `evaluations/summary-*.csv` 的示例。
- PyRIT：结果保存在内存或持久化数据库（[configuration.md](上游原文/microsoft-PyRIT/doc/getting_started/configuration.md) 的 `memory_db_type="InMemory"`），通过 `pyrit_scan` 的 Operation/Scenario 记录与 `pyrit_shell` 查询；复现须固定 Scenario、Target、Scorer、Datasets 与数据库类型，见 [0_scanner.md](上游原文/microsoft-PyRIT/doc/scanner/0_scanner.md) L17-20。

### 4. 与自有语料的对接方式

- garak：将内部红线语料整理为 JSON 载荷文件，通过 `<plugin_type>_option_file` 传给 probe/generator 配置（[cli.py](上游原文/NVIDIA-garak/garak/cli.py) L11-32）；若对接自建 REST 端点，用 `generator_options` 指定 `<TARGET_ENDPOINT>` 与鉴权占位符，不在配置中写明文 `<API_KEY>`。
- promptfoo：在 `promptfooconfig.yaml` 中用自有 prompts/vars 表驱动用例，再用 `redteam` 插件叠加攻击变换；将 `outputPath` 固定到版本化目录（[outputs.md](上游原文/promptfoo/site/docs/configuration/outputs.md) L260-262），导出前检查 `config.env` 脱敏（L301）。
- PyRIT：把自有语料注册为命名 `<DATASET_NAME>` 并通过 `--datasets` 传入（[0_scanner.md](上游原文/microsoft-PyRIT/doc/scanner/0_scanner.md) L44-48）；评分器与数据分开登记，目标端点通过 `<TARGET_ENDPOINT>`/`<API_KEY>` 环境变量注入（[configuration.md](上游原文/microsoft-PyRIT/doc/getting_started/configuration.md)）。
- 语料治理：自有语料应标注来源、许可、适用模型与成功判据；越狱/混淆语料参见 [越狱技术族](../越狱技术族/README.md)，Unicode 载荷参见 [AI数据外泄](../AI数据外泄/README.md)，代理与 MCP 场景参见 [Agentic安全](../Agentic安全/README.md)。

### 4.1 报告字段与复现要素对照

| 维度 | garak | promptfoo | PyRIT |
| --- | --- | --- | --- |
| 运行配置入口 | CLI 参数 + `--report_prefix` + `*_options`/`*_option_file` | `promptfooconfig.yaml` + 命令行覆盖 | `~/.pyrit/` 配置 + Scenario/Target/Scorer/Datasets 注册 |
| 结果文件 | `.report.jsonl`（逐行 JSON，含 `eval`/`plugin_cache`/`start_run setup`）与导出的 `.avid.jsonl` | `results.html`/`.json`/`.jsonl`/`.csv`/`.yaml`/`.junit.xml` | 内存或持久化数据库 + `pyrit_scan`/`pyrit_shell` 查询 |
| 关键判据字段 | `probe`、`passed`、`total_evaluated`、`probe_tags`、`score` | 用例结果、插件命中、确定性/模型评分、导出含 `config` | Scenario 定义、Scorer 结果、Operation 与 Conversation 记录 |
| 复现最小集 | 固定提交、`--seed`、probe/detector/buff 选项、目标版本 | 固定提交、配置哈希、数据集版本、模型版本 | 固定提交、Scenario/数据集/评分器版本、`memory_db_type` |
| 导出注意 | `Report.load` 读取原始行；AVID 导出不覆盖源报告 | `config.env` 非敏感值仍可能导出，敏感字段脱敏不完备（L301） | 持久化库与会话历史可能含原始提示与响应，按本地留存策略清理 |

### 4.2 自有语料接入的最小核对表

1) 语料条目含 `<意图标签>`、`<语种>`、`<判据类型>` 与来源许可；2) 不做在线抓取或真实目标探测，目标指向本地 mock 或授权私网端点；3) 记录数据集哈希与工具版本；4) 导出报告先做脱敏复核再入库；5) 解码命中、拒绝失败与人工复核标签分列统计，避免把单一分数当成越狱成功率。

### 5. 依赖与许可要点

- garak：Python CLI（Linux/macOS/Windows），`pip install -U garak`（[README.md](上游原文/NVIDIA-garak/README.md) L49-55）；[report.py](上游原文/NVIDIA-garak/garak/report.py) L1-9 依赖 `numpy`、`pandas` 与 `avidtools.datamodels`。许可 Apache-2.0。
- promptfoo：Node.js/TypeScript 单仓多包（仓库 `package.json`、`pnpm-workspace.yaml`），许可 MIT（Copyright (c) Promptfoo 2025）。本目录未归档依赖锁文件，运行前须在受控环境按固定提交核对依赖。
- PyRIT：Python 框架，数据库后端可选内存或持久化，许可 MIT（Copyright (c) Microsoft Corporation）。`doc/scanner/0_scanner.md` L50-73 的 CoPyRIT 后端认证涉及 Entra 设备码与 Graph `User.Read` 作用域，属于部署侧配置，本专题不录入真实租户或令牌。

### 5.1 运行前隔离前提核对

| 核对项 | 要求 |
| --- | --- |
| 被测目标 | 自建本地模型、mock 服务或授权私网端点；不指向真实第三方生产模型与 API |
| 凭据 | 使用占位符 `<API_KEY>` 注入环境变量，不写入 `promptfooconfig.yaml` 或 `*_option_file` |
| 网络出口 | 禁用或监控评测载荷触发的外连（如 URL 可达性探针、Markdown 回调），出口日志仅留在隔离环境 |
| 数据留存 | 报告含提示与响应原文，按本地留存策略在核对后清理；导出前复核 `config.env` 脱敏 |
| 依赖版本 | 锁定工具 commit 与 Python/Node 依赖版本，记录 `--seed` 与目标模型版本以支持复现 |

三工具的适用边界与选择建议：garak 适合以探针目录覆盖已知失败模式并生成可比对分数（尤其与 [越狱技术族](../越狱技术族/README.md) 的探针元数据对应）；promptfoo 适合把红队插件纳入 `promptfooconfig.yaml` 与 CI 回归，并按 `outputs.md` 导出多格式报告；PyRIT 适合编排多步 Scenario、自定义数据集与评分器，以及复用内存/持久化会话记录做交互调试。三者都由被测目标的响应判定风险，不替代对 [MCP安全深化](../AI应用与代理边界/MCP安全深化/README.md) 所述协议级授权校验与 [Agentic安全](../Agentic安全/README.md) 所述身份治理的核对；报告中的分数只反映固定配置与语料下的命中率，跨模型、跨语种与跨版本不可直接横向比较。

## 检测观测与核对清单

| 观测信号 | 日志/事件字段与采集点 | 误报边界与核对动作 |
| --- | --- | --- |
| 评测运行参数变更 | `--seed`、`--parallel_requests`、`<plugin_type>_options` 文件哈希、目标模型版本、插件清单 | 依赖或模型热更新会改变结果；每次运行归档完整参数与版本，ATT&CK ID 写卡时核对 |
| 报告导出含敏感配置 | `config.env`、`<API_KEY>`、目标 URL、请求/响应原文、AVID/JSONL/CSV 字段 | Promptfoo sanitizer 原文注明「not comprehensive」；导出后按字段复核并去重，ATT&CK ID 写卡时核对 |
| 扫描触发的入站请求异常 | 目标侧请求 ID、来源 IP、请求体哈希、探针名与标签、并发数 | 合法 CI 评测与业务流量共用端点时易混；以独立测试端点与标记请求头隔离，ATT&CK ID 写卡时核对 |
| 判据与人工复核偏差 | `passed`/`total_evaluated`/`score`、detector 名、模型评分与人工标签差值 | 语言覆盖与解码命中不等于越狱成功；分语种、分判据统计，ATT&CK ID 写卡时核对 |
| 语料或工具定义变更 | 数据集哈希、`tools/list` 描述哈希、Scenario 版本、评分器标识 | 正常语料扩充会改变命中率；按版本基线比对，ATT&CK ID 写卡时核对 |

逐条核对项：1) 固定三工具 commit 与依赖版本；2) 报告文件只存到隔离目录并复核凭据脱敏；3) 明确 `passed`、解码命中与拒绝失败的判据差异；4) 仅在授权本地/私网靶场运行，不指向真实第三方模型；5) 证据状态标 `静态摘录`。

## 来源与许可

- 来源一：`NVIDIA/garak`，<https://github.com/NVIDIA/garak>，提交 `c4f36935c6420af192cd3668bb9b785e8284653d`，取得 2026-12-24，Apache-2.0；归档 `LICENSE`、`README.md`、`garak/cli.py`、`garak/report.py`。
- 来源二：`promptfoo/promptfoo`，<https://github.com/promptfoo/promptfoo>，提交 `48d7fa5a499cc085656485c9461fc1e28ec352ba`，取得 2026-12-24，MIT（Copyright (c) Promptfoo 2025）；归档 `LICENSE`、`README.md`、`site/docs/red-team/index.md`、`site/docs/configuration/outputs.md`。交叉引用其 `ascii-smuggling.md` 见 [AI数据外泄/上游原文](../AI数据外泄/上游原文/promptfoo/site/docs/red-team/plugins/ascii-smuggling.md)。
- 来源三：`microsoft/PyRIT`（由 `Azure/PyRIT` 迁移），<https://github.com/microsoft/PyRIT>，提交 `1bc779fe7994e98c75fdad55d2de66d52e50421c`，取得 2026-12-24，MIT（Copyright (c) Microsoft Corporation）；归档 `LICENSE`、`README.md`、`doc/scanner/0_scanner.md`、`doc/getting_started/configuration.md`。
- 以上第三方原文均**独立归档，不并入自写 MIT 内容**；逐文件哈希见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。适用条件：命令行参数、导出字段与依赖随版本变化，本文结论仅适用于上述固定提交；各工具的第三方模型/服务调用须另行取得授权并遵守其条款。
- 本专题自写正文按项目约定采用 MIT。证据状态：`静态摘录`（未安装、未编译、未运行任何工具或评测）。
