# GitHub Actions官方安全工程

实收三篇完整官方工程章：Script injections、Best practices for securing your build system、Responding when a dependency or GitHub action you use is compromised。另复用既有[工作流安全加固参考](../../../参考资料/引用原文/GitHub工作流安全加固/原文正文.md)，不重新下载或计作新增。

三篇原始HTML、阅读稿、图片与来源位于本主题 `本地阅读/站点文章/`，共46个标题、103段落、7个原pre代码或输出块、4张正文表、1张PNG原图，明确img缺图0。

## 从输入边界到事件处置

| 要回答的问题 | 阅读材料 | 判断重点 |
| --- | --- | --- |
| PR标题等外部数据怎样进入脚本 | Script injections | 数据是否在shell开始前经表达式替换进入临时脚本文本；PR标题、分支名和邮件地址等都应追踪来源 |
| 不可信输入、token和第三方action怎样处理 | 既有Secure use reference | 将数据作为参数或中间环境变量传递，再正确引用；结合所用action、shell、权限与secrets边界审查 |
| 构建执行内容、隔离和来源证据怎样对应 | Best practices for securing your build system | 明确步骤与实际执行内容、减少环境残留、锁定依赖，区分来源证明与代码本身的安全性 |
| 已使用的依赖或action失陷后怎样处置 | Responding when a dependency or GitHub action you use is compromised | 识别、定范围、遏制、通知下游、补齐防护；保留运行时间窗、实际解析SHA、权限与审计证据 |

### 输入与脚本生成

Script injections保留有缺陷的示例、上游日志和原图，用来说明外部数据变成脚本文本的过程，不是推荐部署配置。修复建议连接到既有安全加固参考：参数或环境变量让数据不再参与脚本生成，但仍需按具体action和shell处理后续引用，不能把“用了环境变量”解释为任意后续操作都安全。

### 构建环境与产物

构建安全章对新鲜runner镜像的概述不能扩成自托管runner自动清理保证。事件处置章另要求，把运行过受影响代码的自托管runner作为受影响环境重建。

Artifact attestations、产物签名、不可变发布和依赖锁定解决不同问题。有效来源声明不等于代码没有漏洞；固定已核实未受影响的完整commit SHA可以避免可变标签改变实际代码，但不能单独证明代码安全。引用、传递依赖和实际解析结果应分别核对。

### 按执行证据确认影响

找到依赖或action引用后，还需确认暴露时间窗、当次工作流、lockfile、实际SHA和步骤是否执行。默认分支搜索不能排除旧版本或其他分支；工作流成功或失败也不能单独证明是否受到影响。

影响范围应记录当时可用的token、secrets、OIDC及环境保护条件。撤销组织访问权限不一定等于撤销凭据本身；轮换需从可信设备进行，避免新凭据再次暴露。网络指示只作为已有日志的比对材料，本库未访问IOC或调用调查API。

## 核验与适用范围

主会话独立选取每页唯一正文、外置标题与导语，三篇规范化连续文字全等，7个原pre内容与次序相同，4张表逐单元格一致。6项原文／阅读稿摘要与1图摘要通过；PNG为1620×192、25,700字节，签名、verify与重新load通过；13个文章载荷实际被Git忽略。其余站点资源与未选链接没有镜像。

实际版本均为`free-pro-team@latest`，表示GitHub.com默认文档视图，不表示章内所有功能都对免费套餐开放。Enterprise Cloud、管理员角色、组织或企业权限条件随原文保留，GHES各版本未验证。本批没有运行workflow、脚本或调查查询，也未创建或恢复CI。

## 来源、快照与许可

发布者：GitHub Docs；逐篇作者及发表／更新日期未单列。取得日期：2026-12-20 UTC，HTTP日期不当作发表日期。编辑链接指向`github/docs/main`，非固定提交，以实收原件和SHA-256定位快照。

| 原始章标题 | 原始地址 |
| --- | --- |
| Script injections | https://docs.github.com/en/actions/concepts/security/script-injections |
| Best practices for securing your build system | https://docs.github.com/en/code-security/tutorials/implement-supply-chain-best-practices/securing-builds |
| Responding when a dependency or GitHub action you use is compromised | https://docs.github.com/en/code-security/tutorials/secure-your-organization/supply-chain-compromise |

文档文字复用已有[GitHub文档CC BY 4.0许可依据](../../../参考资料/引用原文/许可依据/GitHub文档许可/来源说明.md)；HTML脚本、UI、商标与图件条件不据此扩大推定，本批载荷继续仅本地。本文为本库原创导读，采用MIT。
