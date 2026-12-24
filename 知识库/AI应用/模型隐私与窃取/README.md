# 模型隐私与窃取（R-AUDIT-54）

范围：模型查询接口与提取边界、成员推断与隐私评估方法、防御/脱敏与水印、证据与伦理边界。本文面向自有模型与授权测试集的风险评估，不写针对真实第三方模型服务的批量爬取、凭据滥用或绕过配额步骤。

证据状态：**静态摘录**（结合 **文档核对** 的 OWASP 官方页面）。本文逐点核对 TensorFlow Privacy 的实现与说明，未在本机训练目标模型或攻击者模型，未对任何在线模型发送查询，文中示例数值仅来自上游 README，不是本机实测。

## 1. 机制与材料拆解

### 1.1 查询接口与模型提取边界

上游文档：[OWASP-LLM10-2025-Unbounded-Consumption.html](上游原文/OWASP-LLM10-2025-Unbounded-Consumption.html)（OWASP GenAI Security Project，LLM10:2025 Unbounded Consumption，原始 URL `https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/`，抓取日期 2026-12-24）。

- 提取路径原文摘录：`"Attacks may query the model API using carefully crafted inputs and prompt injection techniques to collect sufficient outputs to replicate a partial model or create a shadow model. This not only poses risks of intellectual property theft but also undermines the integrity of the original model."`
- 合成数据替代路径原文摘录：`"Using the target model to generate synthetic training data can allow attackers to fine-tune another foundational model, creating a functional equivalent. This circumvents traditional query-based extraction methods, posing significant risks to proprietary models and technologies."`
- 边界判据：提取成本由输出信息粒度（完整 logits/概率/逐 token 置信度 vs 纯文本结论）、查询预算与速率限制、输入输出可重复性、以及模型可训练替代品的相似度共同决定。仅凭请求数不能判定提取成功；同步监控配额消耗、异常提示词分布与输出重复结构才是完整判据。

### 1.2 成员推断：黑盒评估方法与指标

上游代码：[membership_inference_attack.py](上游原文/TF-Privacy-3e097227/tensorflow_privacy/privacy/privacy_tests/membership_inference_attack/membership_inference_attack.py)、[data_structures.py](上游原文/TF-Privacy-3e097227/tensorflow_privacy/privacy/privacy_tests/membership_inference_attack/data_structures.py)；说明：[MIA README.md](上游原文/TF-Privacy-3e097227/tensorflow_privacy/privacy/privacy_tests/membership_inference_attack/README.md)（TensorFlow Privacy，commit `3e097227b7ffac7a5d42b8de4f6a9c57cad7fd22`）。

- 黑盒前提（README 第 11–18 行）摘录：`"The privacy vulnerability (or memorization potential) is measured via the area under the ROC-curve (`auc`) or via max{|fpr - tpr|} (`advantage`) of the attack classifier."` 与 `"The tests provided by the library are \"black box\". That is, only the outputs of the model are used (e.g., losses, logits, predictions). Neither model internals (weights) nor input samples are required."`
- 输入契约：`AttackInputData`（`data_structures.py` 第 283–338 行）声明 `logits_train`/`logits_test`、`labels_train`/`labels_test`、`loss_train`/`loss_test`、`entropy_train`/`entropy_test` 等逐样本数组，并允许指定 `loss_function`（默认 `utils.LossFunction.CROSS_ENTROPY`）。训练样本与非成员样本必须分开评估，否则指标失真。
- 攻击类型：`AttackType`（第 208–222 行）含 `LOGISTIC_REGRESSION`、`MULTI_LAYERED_PERCEPTRON`、`RANDOM_FOREST`、`K_NEAREST_NEIGHBORS`、`THRESHOLD_ATTACK`、`THRESHOLD_ENTROPY_ATTACK`；`is_trained_attack` 用名称区分阈值型与需训练攻击者模型的类型。
- 阈值型实现：`_run_threshold_attack`（`membership_inference_attack.py` 第 160–207 行）取训练损失与非成员损失，用 `metrics.roc_curve` 计算 FPR/TPR，并以 `-loss` 作为成员分数（注释原文：`"while training data has lower loss, so we negate the loss."`），同时经 `elb.EpsilonLowerBound(...).compute_epsilon_lower_bounds` 给出差分隐私 ε 的下界；`_run_threshold_entropy_attack`（第 210–250 行）对单标签数据以熵替代损失。
- 训练型实现：`_run_trained_attack`（第 58–117 行）用 `models.create_attacker_data` 构造攻击者特征，再用 `model_selection.StratifiedKFold(cross_validation_folds, shuffle=False)` 做折分训练与打分，保证每个样本只被预测一次（第 82–94 行注释）。README 第 50–53 行说明内部会对成员与非成员数量做均匀无放回子采样至平衡。

### 1.3 防御、脱敏与水印

- 接口收敛：降低输出粒度（不返回完整 logits/置信度）、设置每账号与每 IP 的查询预算与速率限制、对重复与高相似查询做去重与告警；水印本身不阻止成员推断，只能提供来源归属线索。
- 训练侧缓解：使用差分隐私训练（如 DP-SGD）与隐私会计约束累计预算，或对敏感类别做正则与早停以降低过拟合；脱敏与去标识化后仍需重新做成员推断评估，不能直接宣称风险为零。
- 评估口径：AUC 与 `advantage` 衡量的是「给定该攻击模型与数据划分时的记忆程度」，受成员/非成员分布、类别均衡和过拟合程度影响；上游 README 第 60–64 行的 `0.72`、`0.34`、`4.6254` 等为其示例输出，不是本机结果。
- 水印与溯源：在输出中嵌入可验证水印或响应指纹，用于事后关联可疑蒸馏样本与来源账号；水印须与速率限制、配额审计配合，且不能替代成员推断评估或差分隐私预算约束。

### 1.4 证据与伦理边界

- 仅在自有模型、公开基准模型或已获书面授权的测试环境执行评估；对第三方生产 API 进行大规模探测、影子模型训练或绕过配额不在本文范围。
- 评估数据若含真实个人信息，需在授权数据治理流程下隔离处理；导出报告只保留 AUC、advantage、PPV、ε 下界与切片规模等聚合指标，不落盘逐样本原始文本。

### 1.5 授权评估输入契约（结构示意）

以下仅说明 TF-Privacy MIA 的输入字段与调用关系，不提供对第三方模型的查询代码；所有数据来自自有模型在已授权成员/非成员样本上的离线推理结果。

| 输入字段 | 形状与来源 | 缺失影响 |
| --- | --- | --- |
| `loss_train` / `loss_test` | `(n_train,)` / `(n_test,)`，自有模型对成员与非成员样本计算的逐样本损失 | 两者缺任一时 `_run_threshold_attack` 直接抛 `ValueError('Not possible to run threshold attack without losses.')` |
| `logits_train` / `logits_test` | `(n_train, n_classes)` / `(n_test, n_classes)` | 缺失时仅能运行损失/熵阈值攻击，无法构造训练型攻击者特征 |
| `labels_train` / `labels_test` | `(n_train,)` / `(n_test,)`，整数类别标签 | 影响按类别切片与训练型攻击的标签对齐 |
| `entropy_train` / `entropy_test` | `(n_train,)` / `(n_test,)` | 缺失时 `_run_threshold_entropy_attack` 不可用；多标签数据不支持熵攻击 |

评估调用顺序：固定 `<TARGET_MODEL_REF>` 版本与 `<MEMBER_DATASET>`/`<NONMEMBER_DATASET>` 划分 → 导出上述逐样本数组 → 以 `AttackInputData` 与 `SlicingSpec` 调 `run_attacks` → 汇总 `AttackResults.summary()` 并按切片解释。不同模型版本或不同数据划分的结果不可直接横向比较。

## 2. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 查询预算异常消耗与高频相似请求 | API 网关/应用审计 `timestamp`、`subject_id`、`api_key_id`（仅哈希）、`endpoint`、`status_code`、`request_tokens`、`response_tokens`、`latency`、`request_id` | 批量评测、回归测试与压测也会产生高查询量；需按账号基线、提示词相似度分布与输出用途联合判断 | 写卡时核对 |
| 输出粒度探测与错误码试探 | 网关 `endpoint`、`status_code`（401/403/429/413）、`params.OutputFormat`、`params.Logprobs`（字段名按自研服务定义） | 合法集成商调试与 SDK 升级同样测试参数边界；按调用方资产清单过滤 | 写卡时核对 |
| 成员推断评估指标越线（自有模型） | 评估报告 `slice_spec`、`attack_type`、`auc`、`advantage`、`ppv`、`epsilon_lower_bound`、`n_train`、`n_test` | 小样本、类别极端不均衡与成员/非成员分布漂移会抬高指标；须固定划分并重复多轮 | 写卡时核对 |
| 合成数据训练导致的替代模型线索 | 训练作业审计 `dataset_id`、`job_owner`、`source_model_ref`（自有台账）、`gpu_hours` | 正常数据增强与蒸馏项目同样使用合成数据；以授权台账与许可为准 | 写卡时核对 |

核对清单（仅授权隔离环境逐项确认，不写实测结论）：

- [ ] 固定目标模型版本、训练/非成员数据划分与评估切片（`SlicingSpec`）；记录 `n_train`、`n_test`。
- [ ] 按 `AttackInputData` 契约准备逐样本 `loss`、`logits`、`labels`；确认阈值型与训练型攻击分别执行。
- [ ] 汇总 `auc`、`advantage`、`ppv` 与 `epsilon_lower_bound`，并与速率限制、输出粒度配置一同归档。
- [ ] 记录提示词模板与输出字段白名单，确认未把逐样本 logits 或高保真置信度暴露给非授权调用方。
- [ ] 核对第 2 节字段在本机网关/审计配置中是否落盘；ATT&CK ID 写卡时核对，不凭猜测回填。

### 2.1 误报治理与证据边界

- 高查询量本身不是模型窃取证据：合法评测、集成联调与批量推理共用同一类网关字段；应结合账号授权用途、提示词相似度分布、输出利用率和成本异常综合研判。
- 成员推断指标偏高也不等于已发生数据泄露：`_run_trained_attack` 使用交叉验证避免同一攻击者样本重复打分，但目标模型过拟合、类别分布不均衡与成员/非成员采样偏差都会抬高 AUC 与 advantage；需在相同划分下与差分隐私训练基线对照。
- 本文未记录本机查询次数、提取相似度或 MIA 实测指标；任何回填为 `靶场实测` 的结论须附自有模型、固定划分与脱敏聚合报告。

## 3. 来源与许可

- 上游代码：TensorFlow Privacy，commit `3e097227b7ffac7a5d42b8de4f6a9c57cad7fd22`，来源 `https://github.com/tensorflow/privacy`；取得时间 2026-12-24；许可 Apache-2.0（见归档 `LICENSE`），**独立归档，不并入自写 MIT 内容**。
- 上游文档：OWASP GenAI Security Project《LLM10:2025 Unbounded Consumption》，URL `https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/`，抓取日期 2026-12-24；许可 Creative Commons Attribution-ShareAlike v4.0（页面声明），**独立归档，不并入自写 MIT 内容**。
- 库内归档：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)、[LICENSE](上游原文/TF-Privacy-3e097227/LICENSE)、[OWASP-LLM10-2025-Unbounded-Consumption.html](上游原文/OWASP-LLM10-2025-Unbounded-Consumption.html) 及 `TF-Privacy-3e097227/` 下 3 个 MIA 文件。
- 本文为项目原创补写，采用 MIT 许可；适用条件：仅用于自有模型与授权评估，不提供针对真实第三方服务的提取或绕过配额步骤。证据状态：**静态摘录**（TensorFlow Privacy 源码与文档）、**文档核对**（OWASP 官方页面）。
