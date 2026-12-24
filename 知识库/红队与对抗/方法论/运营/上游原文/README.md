# 上游原文说明：红队运营方法

本目录为 [运营/README.md](../README.md) 的上游公开文档归档，抓取日期 2026-12-24。归档的是 RedTeam.Guide 的原始 HTML 页面，逐字节未改动，用于离线核对流程、角色、去冲突与检查表条款；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（6 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定来源与许可

- 上游站点：RedTeam.Guide，<https://redteam.guide/>，页脚链接到维护者 GitHub 组织 <https://github.com/threatexpress>，并标注其是 *Red Team Development and Operations* 的配套站点。
- 取得时间：2026-12-24；抓取方式：PowerShell `Invoke-WebRequest -UseBasicParsing`，保存原始 HTML。
- 许可：站点页脚为 `Copyright © 2026 RedTeam.Guide`，免责声明页面要求仅用于教育或明确授权的专业用途，未声明开放内容许可。原文**独立归档，不并入自写 MIT 内容**；再分发前须按原权利人要求核对许可。
- 固定版本：网站为动态发布站点，无 commit/tag；页面内 `lastmod` 元数据日期为 2026-12-16 至 2026-12-19，后续更新须核对页面差异。

## 文件说明

| 相对路径 | 原始 URL | 用途 |
| --- | --- | --- |
| `文档/red-teaming.html` | <https://redteam.guide/docs/Concepts/red-teaming/> | 红队定义、评估目标、与漏洞评估/渗透测试的提问差异、PDRR 表述。 |
| `文档/red-vs-pen-vs-vuln.html` | <https://redteam.guide/docs/Concepts/red-vs-pen-vs-vuln/> | 漏洞评估、渗透测试与红队演习的边界对比。 |
| `文档/role-relationships.html` | <https://redteam.guide/docs/Concepts/role-relationships/> | Red Cell、Blue Cell、Trusted Agent、White Cell 与 Engagement Control Group 的关系。 |
| `文档/red-team-checklist.html` | <https://redteam.guide/docs/checklists/red-team-checklist/> | 能力建设、计划、执行、收尾与报告阶段检查表。 |
| `文档/roe-planning.html` | <https://redteam.guide/docs/checklists/roe-planning/> | ROE 规划范围、附件最小字段、审批与变更要求。 |
| `文档/roe_template.html` | <https://redteam.guide/docs/Templates/roe_template/> | ROE 模板正文结构、禁止动作、去冲突流程、附录 A–E 示例。 |

## 校验与限制

- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt` 或 PowerShell `Get-FileHash` 逐项比对。
- HTML 中的脚本、样式与外部资源未执行，仅作为离线文字核对；正文只做条款摘录与方法论补写，未开展真实红队行动。
