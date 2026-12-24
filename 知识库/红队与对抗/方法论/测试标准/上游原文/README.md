# 上游原文说明：测试标准原文与要点

本目录为 [测试标准/README.md](../README.md) 的上游原文归档，取得时间 2026-12-24。逐字节保存官方 PDF、HTML 与 PTES 原文文件，用于离线核对阶段条款、通道定义与 RAV 口径；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（8 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定来源、版本与许可

| 项目/文档 | 来源 URL | 版本/标识 | 许可与归档边界 |
| --- | --- | --- | --- |
| PTES 原文镜像 `pentest-standard/docs` | <https://github.com/pentest-standard/docs>；原站点 <http://pentest-standard.org> | commit `48d01db07d3c690326d9729f7c5db0bd03bd99b9` | GNU Free Documentation License 1.2（见 `PTES-docs/LICENSE-GFDL-1.2`）；独立归档，不并入自写 MIT 内容 |
| NIST SP 800-115 | <https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf>；官方页 <https://csrc.nist.gov/pubs/sp/800/115/final> | September 2008，无 commit/tag（PDF 80 页） | 美国政府作品，公共领域 |
| OSSTMM 3 | <https://www.isecom.org/OSSTMM.3.pdf> | 3.0（PDF 213 页，页脚 `Creative Commons 3.0 Attribution-Non-Commercial-NoDerivs 2010, ISECOM`） | CC BY-NC-ND 3.0；独立归档，不并入自写 MIT 内容，商业利用与演绎须另行获许可 |

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `PTES-docs/Main_Page` | `:3` 七节总述、`:5` v1.0 与 levels、`:8-14` 阶段清单、Technical Guidelines 指向。 |
| `PTES-docs/Pre-engagement` | `:4` 非对抗定位、`:9-10` scope 与 ROE 区分、`:251` ROE 定义如何测试。 |
| `PTES-docs/Threat_Modeling` | 四要素最小集、动机与影响建模、随报告交付要求。 |
| `PTES-docs/Reporting` | `:6-10` Executive Summary、`:56-58` Technical Report 两大部分。 |
| `PTES-docs/LICENSE-GFDL-1.2` | PTES 原文许可全文。 |
| `NIST-SP800-115/SP800-115.pdf` | §2 三段评估方法、§5.2.1 四阶段渗透测试（PDF p36–39 / 印刷页 5-2–5-5）、§5.4 表 5-1/5-2。 |
| `NIST-SP800-115/csrc-nist-sp800-115.html` | NIST 官方出版页，含发布信息与 PDF 链接。 |
| `ISECOM-OSSTMM/OSSTMM.3.pdf` | §2.2 五通道三类（PDF p36–37）、§2.3 六种测试类型（p39）、§4.1 RAV 定义与公式口径（p65–67）、页脚许可声明。 |

## 校验与限制

- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt` 或 PowerShell `Get-FileHash -Algorithm SHA256` 逐项比对。
- PTES 原文文件无扩展名，按 MediaWiki 原文格式保留；PDF 按页码引用，正文摘录定义与条款，不把标准原文改写成攻击步骤。
