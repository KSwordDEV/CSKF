# 上游原文清单（SIS 安全仪表：SIL 计算基准与公式）

取得时间：2026-12-24。所有文件均按固定 commit 浅克隆后原样复制，未改写、未运行；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## sil-reference-cases（IEC 61508 / IEC 61511 低需求与被控需求 SIF 计算基准）

- 来源 URL：https://github.com/silproofengineering-ui/sil-reference-cases
- 固定提交：`dcdb965dcc990dbed5c7c759fe7a3633505d3c36`（`main` 浅克隆，无 tag）；取得时间 2026-12-24
- 许可：代码 `check/` 为 MIT（见 `sil-reference-cases/LICENSE`）；`cases/` 与 `docs/` 为 CC BY 4.0（见 `sil-reference-cases/LICENSE-DATA`），署名「SIL reference cases, SILProof」。第三方许可文件原样保留，独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录低需求 PFDavg 近似公式、SIL 区间、1oo1/1oo2/2oo3 表决假设与用例输入；不运行检查器，不将参考算例当作具体装置的 SIL 认证结论；对应正文 [SIL与SIS架构机制.md](../SIL与SIS架构机制.md)

| 文件 | 用途 |
| --- | --- |
| `sil-reference-cases/LICENSE` | MIT 许可全文（代码） |
| `sil-reference-cases/LICENSE-DATA` | CC BY 4.0 许可与「不含 IEC 标准原文」声明（数据与文档） |
| `sil-reference-cases/README.md` | 40 个算例范围、12 个公式算例与 28 个参考算例区别、校验方法 |
| `sil-reference-cases/docs/formulas.md` | 低需求 PFDavg / RRF 公式、符号表、SIL 区间、假设与容差 |
| `sil-reference-cases/check/check.py` | 使用 Python `fractions` 精确分数复算 12 个公式算例与边界判定 |
| `sil-reference-cases/cases/formula-cases.csv` | BM-01–BM-12 表决配置、λ_DU、TI、β、期望 PFDavg、SIL 与 RRF |

## 未取得的上游原文

- IEC 61508（全部部分）与 IEC 61511（全部部分）标准正文：IEC 付费标准，本次未取得、未复制标准条款文本或表格；正文中的条款号、SIL 分级要求、SIS 与 BPCS 分离细则均标为「写卡时核对」，以采购的标准正式版与项目安全要求说明书（SRS）为准。
- 厂商 SIS 控制器（如 Triconex、ProSafe、HIMA）工程手册与认证文件：闭源或受限分发，未抓取、未归档。
