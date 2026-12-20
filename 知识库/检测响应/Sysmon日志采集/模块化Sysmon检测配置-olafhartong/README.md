# 模块化Sysmon检测配置-olafhartong

- 上游：[olafhartong/sysmon-modular](https://github.com/olafhartong/sysmon-modular)
- 固定提交：`a45dedb13a43c0d8ea1fc6b580a0ac396fa74457`
- 提交日期：2026-10-14T08:50:06Z
- 该提交作者：Olaf Hartong；各篇作者、贡献者与版权保留在上游原文及许可声明中。
- 取得时间：2026-12-20T09:28:23.138197+00:00
- 许可：MIT

## 选定范围

编号目录内的 Sysmon XML 遥测筛选模块、模板、配置合并源码及使用说明。XML 只描述日志筛选；未安装 Sysmon、未运行合并器。

原文字节未改写；本页、文件清单和校验清单为归档补写。提交作者不是全部正文的唯一作者。
这里是离线参考材料：未执行所存源码、命令、检测规则或查询，未读取本机真实日志，未探测任何外部目标。

按日志源、事件编号或具体问题选择正文。规则命中不等于事件已确认；适用版本、日志前提、误报和处置影响以各篇原文为准。

## 本地入口

- [逐文件来源、类型和大小](文件清单.md)
- [SHA-256 校验清单](SHA256SUMS.txt)

- [0_custom_configuration/README.md](原文/0_custom_configuration/README.md)
- [README.md](原文/README.md)
- [license.md](原文/license.md)
- [tooling/docs/README.md](原文/tooling/docs/README.md)
- [tooling/docs/analyze.md](原文/tooling/docs/analyze.md)
- [tooling/docs/coverage.md](原文/tooling/docs/coverage.md)
- [tooling/docs/diff.md](原文/tooling/docs/diff.md)
- [tooling/docs/fix-mitre.md](原文/tooling/docs/fix-mitre.md)
- [tooling/docs/generate-kql.md](原文/tooling/docs/generate-kql.md)
- [tooling/docs/generate-mde-inverse.md](原文/tooling/docs/generate-mde-inverse.md)
- [tooling/docs/generate-mde-unfiltered.md](原文/tooling/docs/generate-mde-unfiltered.md)
- [tooling/docs/generate-mde.md](原文/tooling/docs/generate-mde.md)
- [tooling/docs/generate-mitre.md](原文/tooling/docs/generate-mitre.md)
- [tooling/docs/help.md](原文/tooling/docs/help.md)
- [tooling/docs/legacy-generators.md](原文/tooling/docs/legacy-generators.md)
- [tooling/docs/list-rules.md](原文/tooling/docs/list-rules.md)
- [tooling/docs/merge.md](原文/tooling/docs/merge.md)
- [tooling/docs/validate-rules.md](原文/tooling/docs/validate-rules.md)
- [tooling/docs/validate.md](原文/tooling/docs/validate.md)
- [tooling/docs/verify.md](原文/tooling/docs/verify.md)
- [tooling/docs/version.md](原文/tooling/docs/version.md)

## 实收统计

| 类型 | 文件数 | 字节 |
| --- | ---: | ---: |
| 说明正文 | 20 | 80222 |
| 源码与辅助文本 | 4 | 47837 |
| 规则查询配置 | 442 | 457218 |
| 许可与署名 | 1 | 1023 |

## 未取得或排除

选定范围内本批无取得失败。范围外的路径未下载，不代表整库归档。

<!-- kb-navigation:start -->

- [原文/](原文/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [文件清单.md](文件清单.md)

<!-- kb-navigation:end -->
