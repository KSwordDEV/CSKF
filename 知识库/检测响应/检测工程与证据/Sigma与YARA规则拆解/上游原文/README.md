# H2 上游原文清单

本目录归档 H2 专题所依赖的公开规范、核心源码、典型规则及对应许可证原文，全部文件均按固定 Git 提交从 `raw.githubusercontent.com` 拉取，单文件均小于 5 MB，校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

| 上游仓库 | 固定提交 | 许可 | 归档路径 |
| --- | --- | --- | --- |
| `SigmaHQ/sigma-specification` | `ba9251aa834b11a70dbf80836b453dba99c5159e` | Public Domain（规范与徽标） | `sigma-specification/LICENSE`、`sigma-rules-specification.md`、`sigma-appendix-modifiers.md`、`sigma-correlation-rules-specification.md` |
| `SigmaHQ/pySigma` | `becabfe1816500ae67230c756578f86c995b6e0e` | LGPL-2.1 | `pySigma/LICENSE`、`modifiers.py`、`pipeline.py`、`correlations.py` |
| `SigmaHQ/sigma` | `5ba74f214919cf937f1f1c37ea0044940913eca0` | DRL-1.1 | `sigma/LICENSE`、`registry_event_defender_threat_action_modified.yml`、`zeek_http_susp_file_ext_from_susp_tld.yml` |
| `VirusTotal/yara` | `4d25502506a3681f85ca7f281324878654512484` | BSD-3-Clause | `yara/COPYING`、`atoms.c`、`pe.c`、`ahocorasick.c` |
| `VirusTotal/yara-x` | `0425d7e633c2435ca91b8c23ae584909e169b124` | BSD-3-Clause | `yara-x/LICENSE`、`yara_vs_yara-x.md` |
| `Yara-Rules/rules` | `0f93570194a80d2f2032869055808b0ddcdfb360` | GPL-2.0 | `yara-rules/LICENSE`、`JJencode.yar` |

合计 19 个文件（含 6 份许可证原文），全部文件均已完成 SHA-256 校验登记。

<!-- kb-navigation:start -->

- [pySigma/](pySigma/)
- [sigma/](sigma/)
- [sigma-specification/](sigma-specification/)
- [yara/](yara/)
- [yara-x/](yara-x/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
