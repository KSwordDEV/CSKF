# Sigma 与 YARA 规则拆解：来源说明

本说明对应专题 [Sigma 与 YARA 规则拆解](../../../检测响应/检测工程与证据/Sigma与YARA规则拆解/README.md)。归档与整理日期为 **2026-12-21**。保存内容全部为公开规范文档、规则引擎开源源码、示例检测规则与许可证原文，以及本库补写的中文拆解；未保存恶意样本、真实告警日志或私有规则库，未在本机执行规则扫描或 SIEM 压测。

## 1. 已归档来源清单

| 发布者 | 仓库 / URL | 固定提交 | 许可依据 | 归档文件数 |
| --- | --- | --- | --- | --- |
| SigmaHQ (`sigma-specification`) | <https://github.com/SigmaHQ/sigma-specification> | `ba9251aa834b11a70dbf80836b453dba99c5159e` | Public Domain（随附 `LICENSE`） | 4 |
| SigmaHQ (`pySigma`) | <https://github.com/SigmaHQ/pySigma> | `becabfe1816500ae67230c756578f86c995b6e0e` | LGPL-2.1（随附 `LICENSE`） | 4 |
| SigmaHQ (`sigma`) | <https://github.com/SigmaHQ/sigma> | `5ba74f214919cf937f1f1c37ea0044940913eca0` | DRL-1.1（随附 `LICENSE`） | 3 |
| VirusTotal (`yara`) | <https://github.com/VirusTotal/yara> | `4d25502506a3681f85ca7f281324878654512484` | BSD-3-Clause（随附 `COPYING`） | 4 |
| VirusTotal (`yara-x`) | <https://github.com/VirusTotal/yara-x> | `0425d7e633c2435ca91b8c23ae584909e169b124` | BSD-3-Clause（随附 `LICENSE`） | 2 |
| Yara-Rules (`rules`) | <https://github.com/Yara-Rules/rules> | `0f93570194a80d2f2032869055808b0ddcdfb360` | GPL-2.0（随附 `LICENSE`，仓库已停止维护，仅作历史规则教学样本） | 2 |

合计 19 个文件，均经 `raw.githubusercontent.com` 按固定提交拉取并写入 [SHA256SUMS.txt](../../../检测响应/检测工程与证据/Sigma与YARA规则拆解/上游原文/SHA256SUMS.txt)，全部文件均小于 5 MB。

## 2. 未执行声明与已知缺口

- **未执行声明**：未在本机运行 `pySigma` 后端转换、`yara` 或 `yr` CLI 扫描，未构造恶意 PE/脚本样本做真实误报率或耗时基准测试。
- **已知缺口**：未归档各商业 SIEM 后端插件源码（如 `pySigma-backend-splunk`、`pySigma-backend-elasticsearch`），仅覆盖核心规范与 `pySigma` 主仓库；未归档 YARA-X Rust 编译器内部源码，YARA-X 差异基于官方对比文档整理。
