# Elastic公开调查

本地保留REF7707、BADIIS两篇完整静态文字正文与原始HTML。原图未取得：REF7707缺6处、BADIIS缺28处，不能称为图文齐全。全文再分发许可未确认，原件、阅读稿、图片状态表和来源信息均在本主题 `本地阅读/站点文章/`，公开仓库只保存本页原创导读。

## REF7707：从端点行为扩展到基础设施关联

《From South America to Southeast Asia: The Fragile Web of REF7707》从南美一国外交部门的端点遥测出发，把远程执行、异常进程、计划任务、云服务使用和其他地区的基础设施线索放入调查。适合学习如何区分直接观测、样本分析与关联推断。

建议按Execution Flow、Infrastructure Analysis和Conclusion阅读，分别记录：

- 哪些行为有受害端点遥测支撑，哪些来自样本或外部基础设施关联。
- 初始来源、部分文件与凭据取得方式有哪些明确未知项。
- 相同服务特征或基础设施线索能支撑什么置信度，作者在哪些地方保留归属判断。
- 第三方云服务的正常业务与异常使用如何区分，为什么不能仅凭一个正常服务域名一律封禁。

Diamond Model、告警、注入和时间线等图全部缺失，本地文字不能替代图内证据。

## BADIIS：把账户、服务与Web请求串入同一调查

《BADIIS to the Bone: New Insights to a Global SEO Poisoning Campaign》以Windows IIS服务器的入侵后活动为起点，关联账户与服务变更、模块加载、配置变化、内容及跳转基础设施。报告写明初始攻击向量未知，不能把入侵后活动自动当成初始漏洞证据。

建议先读Intrusion activity和Remediating REF4033，再读模块行为和Campaign Analysis：

- 按时间顺序区分账户、服务、DLL加载、IIS配置与请求响应的证据来源。
- 请求上下文不同可能得到不同响应，单次普通访问未见异常不能直接排除服务器被篡改。
- 已观察到的告警与文末提供的检测规则分别记录，不把规则存在写成规则已经运行有效。
- 受害规模属于该次调查的观察范围，不推成所有IIS服务器的总体发生率。

流程、告警、反汇编、配置、页面及地域分布等图均未取得；28处img对应27个独立src，出现次数与去重图片数分开计。

## 已核范围与缺失

交付核对两篇共149个正文段落、47个小节标题及5张表格，开头结尾均保留。页面标题和导语来自同一原HTML的头部，另行计数。逻辑代码块共7个，内容逐字符匹配；原始HTML因嵌套pre共有14个pre标签，不能登记为14个独立代码块。

主会话独立归档检查核实4项原文/阅读稿摘要一致，14项文章载荷实际被Git忽略。34处明确图片全部缺失，原因是图片CDN的robots返回403；图片URL未请求，未换别名或替代入口。阅读稿保留缺图占位，布局、交互和样式未还原。外链样本、规则仓库、PDF及附件没有随文取得。

## 来源、时间与快照

| 项目 | REF7707 | BADIIS |
| --- | --- | --- |
| 发布者 | Elastic Security Labs | Elastic Security Labs |
| 作者 | Andrew Pease、Seth Goodwin | Jia Yu Chan、Daniel Stepanic、Cyril François |
| 页面发表日 | 2025-02-13 | 2026-02-11 |
| 原始与实际响应地址 | https://www.elastic.co/security-labs/threat-command/fragile-web-ref7707 | https://www.elastic.co/security-labs/threat-command/badiis-to-the-bone-new-insights-to-global-seo-poisoning-campaign |
| 取得时间（UTC） | 2026-12-20T13:15:34+00:00 | 2026-12-20T13:16:17+00:00 |
| HTML内CMS版本 | 1 | 3 |
| CMS updated_at | 2026-08-12T14:39:36.509Z | 2026-08-21T12:03:27.463Z |
| 原HTML SHA-256 | `48f456e1afd8e1da3aebc1adfc1be5b87761f44c0a7b23425d68506ded55e104` | `8617165235c51051ee296e7f1250bb4041a2d872057e2b6814d97d52eaf454bd` |

CMS建档和更新时间与页面发表日分开，CMS版本不当作作者签署的修订版号；署名修订日、固定提交未知。调查事实和效果均归属于上游，没有执行文章命令、访问IOC、取得样本或运行检测规则。

本页为本库原创导读，采用MIT；第三方全文和图件不因此获得再分发授权。
