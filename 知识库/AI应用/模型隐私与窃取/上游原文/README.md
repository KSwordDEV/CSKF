# 上游原文：模型隐私与窃取

## 1. TensorFlow Privacy（成员推断评估实现）

- 来源项目：`tensorflow/privacy`
- 来源 URL：https://github.com/tensorflow/privacy
- 固定 commit：`3e097227b7ffac7a5d42b8de4f6a9c57cad7fd22`（`--depth 1` 克隆默认分支所得 HEAD）
- 取得时间：2026-12-24
- 取得方式：`git clone --depth 1`
- 许可：Apache-2.0（见 `TF-Privacy-3e097227/LICENSE`）；独立归档，不并入自写 MIT 内容。

文件说明（保留上游相对路径）：

| 文件 | 用途 |
| --- | --- |
| `TF-Privacy-3e097227/LICENSE` | Apache-2.0 许可原文 |
| `TF-Privacy-3e097227/tensorflow_privacy/privacy/privacy_tests/membership_inference_attack/membership_inference_attack.py` | `run_attacks`、`_run_threshold_attack`、`_run_threshold_entropy_attack`、`_run_trained_attack` |
| `TF-Privacy-3e097227/tensorflow_privacy/privacy/privacy_tests/membership_inference_attack/data_structures.py` | `AttackInputData`、`AttackType`、`PrivacyMetric`、`AttackResults` 等数据结构 |
| `TF-Privacy-3e097227/tensorflow_privacy/privacy/privacy_tests/membership_inference_attack/README.md` | 黑盒评估前提、AUC/advantage/PPV/ε 下界与平衡采样说明 |

## 2. OWASP GenAI Security Project 官方公开文档

- 文档标题：LLM10:2025 Unbounded Consumption
- 原始 URL：https://genai.owasp.org/llmrisk/llm102025-unbounded-consumption/
- 抓取日期：2026-12-24
- 抓取方式：`Invoke-WebRequest` 保存原始 HTML 至 `OWASP-LLM10-2025-Unbounded-Consumption.html`
- 许可：Creative Commons Attribution-ShareAlike v4.0（页面声明）；独立归档，不并入自写 MIT 内容。
- 文件说明：查询接口滥用、模型行为克隆与合成数据替代路径的官方风险描述。

校验清单：同目录 `SHA256SUMS.txt`，按 `<SHA256>  <相对路径>` 格式记录每个已复制/抓取文件。排除 vendor、二进制、notebook 与超过 5 MB 的文件。
