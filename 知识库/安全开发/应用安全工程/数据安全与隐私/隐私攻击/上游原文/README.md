# 上游原文：隐私攻击（重识别、k-匿名与差分隐私）

## 1. google/differential-privacy（差分隐私定义与预算会计）

- 来源项目：`google/differential-privacy`
- 来源 URL：https://github.com/google/differential-privacy
- 固定 commit：`4e26aa021b243916e0a38f3c407fcac6b7024672`（`--depth 1` 克隆默认分支所得 HEAD）
- 取得时间：2026-12-24
- 取得方式：`git clone --depth 1`
- 许可：Apache-2.0（见 `google-differential-privacy-4e26aa02/LICENSE`）；独立归档，不并入自写 MIT 内容。

文件说明（保留上游相对路径）：

| 文件 | 用途 |
| --- | --- |
| `google-differential-privacy-4e26aa02/LICENSE` | Apache-2.0 许可原文 |
| `google-differential-privacy-4e26aa02/differential_privacy.md` | 差分隐私与 k-匿名失效差异、`partition`/`privacy unit`/`contribution bounding` 定义 |
| `google-differential-privacy-4e26aa02/python/dp_accounting/dp_accounting/dp_event.py` | `EpsilonDeltaDpEvent`、`NonPrivateDpEvent`、机制事件与顺序/并行组合事件 |
| `google-differential-privacy-4e26aa02/python/dp_accounting/dp_accounting/privacy_accountant.py` | `PrivacyAccountant.compose`、`get_epsilon`、`get_delta`、`NeighboringRelation` |

## 2. ARX 官方公开文档

- 文档标题：Privacy models – ARX – Data Anonymization Tool
- 原始 URL：https://arx.deidentifier.org/overview/privacy-criteria/
- 抓取日期：2026-12-24
- 抓取方式：`Invoke-WebRequest` 保存原始 HTML 至 `ARX-Privacy-Criteria.html`
- 许可与权属：页面标注 `© 2026 ARX Developers`，未见单独开源许可声明；独立归档，不并入自写 MIT 内容。
- 文件说明：三类披露威胁、属性分类、prosecutor/journalist/marketer 攻击者模型、k-匿名、ℓ-多样性、t-接近性与人口唯一性假设。

校验清单：同目录 `SHA256SUMS.txt`，按 `<SHA256>  <相对路径>` 格式记录每个已复制/抓取文件。排除 vendor、二进制、示例数据与超过 5 MB 的文件。
