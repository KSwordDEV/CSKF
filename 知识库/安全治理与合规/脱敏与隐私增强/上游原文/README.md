# 上游原文说明：重识别与合成数据隐私评估

本目录为 [重识别与k匿名评估.md](../重识别与k匿名评估.md) 与 [合成数据隐私评估.md](../合成数据隐私评估.md) 的共用上游原文归档，取得日期 2026-12-24。文件逐字节复制自固定版本，未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（`<hash>  <相对路径>` 两空格分隔）。

## 固定版本、来源与许可

| 子目录 | 来源 URL | 固定版本/提交 | 许可 |
| --- | --- | --- | --- |
| `ARX/` | <https://github.com/arx-deidentifier/arx> | tag `v3.9.3` / `eccacf2a4ba9c7b9d006a37f9a3c524168e6ba41` | Apache-2.0（[LICENSE](ARX/LICENSE)） |
| `SDV-v2.2.0/` | <https://github.com/sdv-dev/SDV> | tag `v2.2.0` / `d5c33495ee5e7eef19d806e9494e8f7a4f6fde79` | Business Source License 1.1（[LICENSE](SDV-v2.2.0/LICENSE)） |
| `CTGAN-v0.13.0/` | <https://github.com/sdv-dev/CTGAN> | tag `v0.13.0` / `d912585040251b715f4c22e285ca51dc500269d0` | Business Source License 1.1（[LICENSE](CTGAN-v0.13.0/LICENSE)） |
| `SDMetrics-v0.33.0/` | <https://github.com/sdv-dev/SDMetrics> | tag `v0.33.0` / `fb7e99106bb5c3cd6237d0b12842a9d7fbfa0a99` | MIT（[LICENSE](SDMetrics-v0.33.0/LICENSE)） |
| `ART/` | <https://github.com/Trusted-AI/adversarial-robustness-toolbox> | commit `05d31ea4b4fbd43ebef45bf79eff85f510b59f76` | MIT（[LICENSE](ART/LICENSE)） |

全部第三方材料均为**独立归档，不并入自写 MIT 内容**；非 MIT 许可（Apache-2.0、BSL 1.1）保留原 LICENSE，使用与再分发须遵守原条款。

- 官方公开页面：`ARX-Privacy-Criteria.html`，原始 URL `https://arx.deidentifier.org/overview/privacy-criteria/`，抓取日期 2026-12-24；页面版权 `© 2026 ARX Developers`，未见单独开源许可声明，**独立归档，不并入自写 MIT 内容**。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `ARX/src/main/org/deidentifier/arx/criteria/KAnonymity.java` | k-匿名构造、`getMinimalClassSize()`、`getRiskThresholdProsecutor()` 等判据。 |
| `ARX/src/main/org/deidentifier/arx/criteria/LDiversity.java` | ℓ-多样性基类与分布需求声明。 |
| `ARX/src/main/org/deidentifier/arx/criteria/DistinctLDiversity.java` | distinct-ℓ-多样性判据 `entry.distributions[index].size() >= minSize`。 |
| `ARX/src/main/org/deidentifier/arx/criteria/RecursiveCLDiversity.java` | recursive-(c,ℓ)-多样性频次阈值判据。 |
| `ARX/src/main/org/deidentifier/arx/criteria/EqualDistanceTCloseness.java` | 等距 EMD 距离公式与 `val <= t` 判据。 |
| `ARX-Privacy-Criteria.html` | ARX 官方隐私模型页面原始 HTML，含披露威胁与模型定义。 |
| `SDV-v2.2.0/sdv/evaluation/evaluation.py` | `evaluate_quality` 与 `run_diagnostic` 效用诊断入口。 |
| `CTGAN-v0.13.0/ctgan/synthesizers/ctgan.py` | `CTGAN.__init__` 默认训练参数与 `fit` 流程。 |
| `SDMetrics-v0.33.0/sdmetrics/single_table/new_row_synthesis.py` | `NewRowSynthesis` 指标与 `score`/`num_new_rows`/`num_matched_rows` 输出。 |
| `ART/art/metrics/privacy/membership_leakage.py` | `PDTP`、`SHAPr` 成员泄露度量实现。 |
| `ART/art/attacks/inference/attribute_inference/baseline.py` | `AttributeInferenceBaseline` 属性推断基线实现。 |

## 复验与限制

- 在本目录执行 `sha256sum -c SHA256SUMS.txt` 核对；各克隆目录 `git -C <克隆目录> rev-parse HEAD` 应与上表提交号一致。
- `ARXConfiguration.java` 与 `ART` 的 `black_box.py` 按上游行号引用，未复制；未在本机安装依赖、训练模型或执行推断攻击。
