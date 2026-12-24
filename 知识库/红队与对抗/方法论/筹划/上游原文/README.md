# 上游原文说明：筹划（ROE、威胁建模、测试计划）与度量

本目录为筹划专题文档（[ROE模板.md](../ROE模板.md)、[威胁建模.md](../威胁建模.md)、[测试计划.md](../测试计划.md)）与 [度量.md](../度量.md) 的上游原文归档，取得日期 2026-12-24。归档含 RedTeam.Guide 公开页面 HTML（`文档/`）与 DeTT&CT 源码（`DeTTECT/`），均逐字节未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（12 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定来源与许可

- **RedTeam.Guide 公开文档**：<https://redteam.guide/>，抓取日期 2026-12-24，PowerShell `Invoke-WebRequest -UseBasicParsing` 保存原始 HTML。页脚 `Copyright © 2026 RedTeam.Guide`，未声明开放许可，**独立归档，不并入自写 MIT 内容**；对应 [ROE模板.md](../ROE模板.md)、[威胁建模.md](../威胁建模.md)、[测试计划.md](../测试计划.md)。
- **DeTT&CT 源码**：<https://github.com/rabobank-cdc/DeTTECT>，固定提交 `8ad2bae9e5169c5210a65259725cc0e78304fc54`，取得时间 2026-12-24，许可 GPL-3.0（[`DeTTECT/LICENSE`](DeTTECT/LICENSE)），**独立归档，不并入自写 MIT 内容**；对应 [度量.md](../度量.md)（由同批并行任务提供，文件与哈希一并登记于本目录）。

## 文件说明

### RedTeam.Guide 页面

| 相对路径 | 原始 URL | 用途 |
| --- | --- | --- |
| `文档/roe_template.html` | <https://redteam.guide/docs/Templates/roe_template/> | ROE 模板结构、授权/禁止动作、去冲突条款、附录 A–E。 |
| `文档/roe-planning.html` | <https://redteam.guide/docs/checklists/roe-planning/> | ROE 规划范围、附件最小字段、审批与变更要求。 |
| `文档/threat-profile.html` | <https://redteam.guide/docs/Exercises/threat-profile/> | 威胁画像字段（Description/Goal and Intent/Key IOCs/C2 Overview/TTPs/Exploitation/Persistence）与单 C2 通道画像用法。 |
| `文档/mitre-attack.html` | <https://redteam.guide/docs/Concepts/mitre_attack/> | ATT&CK 作为共同词汇、Enterprise 矩阵与版本标注。 |
| `文档/goal-planning.html` | <https://redteam.guide/docs/Planning/goal-planning/> | 红队目标规划与常见度量问题。 |
| `文档/red-team-checklist.html` | <https://redteam.guide/docs/checklists/red-team-checklist/> | 能力建设、计划、执行、收尾与报告检查表。 |
| `文档/oplog.html` | <https://redteam.guide/docs/Templates/oplog/> | 操作日志模板字段示例。 |

### DeTT&CT 源码

| 相对路径 | 用途 |
| --- | --- |
| `DeTTECT/LICENSE` | GPL-3.0 许可原文。 |
| `DeTTECT/data_source_mapping.py` | 平台相关数据源计数口径。 |
| `DeTTECT/generic.py` | 评分聚合口径（`calculate_score` 等）。 |
| `DeTTECT/navigator_layer.py` | 检测/可见性分级与 Navigator layer 输出。 |
| `DeTTECT/constants.py` | 常量定义。 |

## 校验与限制

- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt` 或 PowerShell `Get-FileHash` 逐项比对；DeTT&CT 克隆目录 `git -C <克隆目录> rev-parse HEAD` 应为上述提交号。
- HTML 中的脚本与样式未执行；未签署真实 ROE、未运行 DeTT&CT 或任何演练工具，正文只做条款摘录与模板补写。
