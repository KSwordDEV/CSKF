# OpenSSF 供应链工程资料

[返回供应链](../README.md)

本专题保存四篇工程机制或操作文章、另一篇讲稿文字摘要，附 19 张原图与 10 个代码／数据块。全文、图件和逐篇来源位于本主题 `本地阅读/`，本机从该目录的 `README.md` 打开。未确认博客及图片的开放转载授权，公开仓库仅包含本导读，不包含第三方载荷。

## 按治理环节选读

| 当前问题 | 已取得文章 | 阅读条件 |
| --- | --- | --- |
| 添加依赖前评估什么 | Unlock the Keys to Improved Software Security | 2024-05-13 的讲稿文字摘要，包含依赖评估问题；不是其外链简明指南全文，另计评估资料 |
| 如何在安装前实施依赖控制 | What Is a Dependency Firewall? | 2026-07-28 工程文，署名 Nicholas Thomson（Aikido Security），OpenSSF 页面列原博客；不是技术标准 |
| 如何将依赖清单接到已知恶意包情报 | Detecting Malicious Packages Using the OSV API | Nigel Douglas 于 2026-05-20 发布的操作文；API、工具及依赖版本按来源快照理解 |
| 如何把项目观察转为组织准入条件 | Beyond Scores with OpenSSF Scorecard: Granular Structured Results for Custom Policy Enforcement | 2024-04-17 预发布工程文；Structured Results、Probe、Finding 及实验性 CLI 不保证仍为当前接口 |
| SBOM 清单与生成过程证据如何对应 | A Deep Dive into SBOMit and Attestations | 2024-06-26 机制介绍，不是 SBOMit 规范全文；路线图描述该文发表时的计划 |

### 依赖准入与情报的边界

依赖评估、安装前控制、情报查询和构建证据分别处理不同环节。包龄、历史声誉或一次扫描结果都不能独立证明依赖安全。使用依赖防火墙时还需保留 lockfile、软件成分分析、SBOM 和安全构建，并记录告警、阻断、人工审批及例外流程。

OSV 工程文展示按编号、包与生态、包版本批量查询等接口输入。一次查询无结果或示例扫描器输出 `CLEAN`，只能说明当次输入没有匹配到所用情报，不足以排除未知恶意行为。截图中的 JSON 和表格存在裁切，归档没有补写看不见的输出。

### Scorecard 观察与组织策略

阅读 Scorecard 工程文时，区分聚合分数的 Check、独立观察项 Probe 和观察结果 Finding，再看如何将结果交给组织策略。`fuzzed` 与 `hasOSVVulnerabilities` 等字段的真假含义不同，不能共用同一“为真即通过”判断。

文章中的准入示例说明了数据流，没有证明策略已覆盖缺失结果、未知值或其他边界。原文 JSON、Python 中的弯引号和 NBSP 等字符均保留；静态归档通过不代表示例语法或当前 CLI 兼容性通过。

### SBOM 与过程证明

SBOMit 文章讨论清单内容、生成身份、执行步骤和最终产物之间的关系。清单存在、清单已签名及清单完整记录所有组件是不同判断。文章介绍 Software Inventory Templates、layout、metadata、mutations 和 addendums；本批没有取得外链规范，也没有运行签名或验证器。

## 版本差异与来源疑点

- OSV 文章的批量查询写 `axios 1.4.1`，后文写 `axios@1.14.1`；归档保留差异，不替作者选择版本。批量截图的可见部分没有展示作者所称的 MAL 编号。
- Syft 截图包含 `packages` 命令弃用提示，部分相邻图文说明不一致；先核当前工具文档再设计部署流程。原文 NBSP、排版短横线和参数按原样保存。
- 包龄阈值、恶意包发现时间等陈述属于来源主张，本库未复核统计依据。取得日期不能替代文章发布日期或当前接口版本。
- 本批没有执行 API、CLI、代码、workflow、签名、验证器或样例地址，没有来源文章所示环境的本机结果。

## 核验与未收范围

主会话重新从五份 HTML 的唯一 article 核对正文：42 个容器内标题、150 个段落、10 个 pre 代码／数据块按序保留，另有五个从同份 HTML 补回的页标题。正文原生 HTML 表格为 0，截图中的表格不算结构化表格。

10 项原文／阅读稿摘要、19 项图片摘要一致，19 张实际 WebP 原图完整解码通过。19 图包含封面和作者头像，其中工程关系图 2 张、终端截图 6 张；不把所有图都算作技术图。65 个本地链接无缺失，45 个本地载荷文件实际被 Git 忽略，跟踪载荷为 0。

**SLSA 与 OSPS Baseline 规范正文实收均为 0。** SLSA 的 robots 响应没有既有采集器可识别的 User-agent 规则，OSPS Baseline 的 robots 返回 404，两站均已停止请求。这是采集条件限制，不能据此判断规范不存在或站点存在 WAF。SBOMit 规范、外链评估指南、完整工具手册、源码和工作流也未随本批取得。

## 出处、快照与许可

发布者：Open Source Security Foundation；个人署名与日期按各篇来源说明保留。取得日期：2026-12-20 UTC，以原始 HTML、实际响应地址和 SHA-256 定位快照，没有固定文章提交版本。

| 原始文章 | 官方地址 |
| --- | --- |
| Scorecard Structured Results | https://openssf.org/blog/2024/04/17/beyond-scores-with-openssf-scorecard-granular-structured-results-for-custom-policy-enforcement/ |
| SBOMit and Attestations | https://openssf.org/blog/2024/06/26/a-deep-dive-into-sbomit-and-attestations/ |
| Dependency Firewall | https://openssf.org/blog/2026/07/28/what-is-a-dependency-firewall/ |
| OSV API | https://openssf.org/blog/2026/05/20/detecting-malicious-packages-using-the-osv-api/ |
| Unlock the Keys | https://openssf.org/blog/2024/05/13/unlock-the-keys-to-improved-software-security/ |

实收页面页脚为 The Linux Foundation 版权及 All rights reserved，未确认适用博客和图片的开放转载授权，不将链接项目的源码许可推广到文章。全文和原图仅本地保存。本文为本库原创导读，采用 MIT。
