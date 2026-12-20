# Falco 官方手册：事件、规则与生产运行

本选集实际保存 40 篇完整官方文档，按问题组织。中文目录名、导读和出处说明为本库补写；章节英文正文来自 The Falco Authors。

## 阅读入口

- 先看事件源和内核架构，确认驱动、权限与数据来源；再读规则基础、条件、列表、宏和例外。
- 输出字段以“条件与输出支持字段”的网页展开表为准。规则字段页解释优先级；运行配置页解释加载门槛和输出选项。
- 部署前合读生产规则采用、配置选项、指标与排障；告警未出现须区分规则条件、事件丢失、字段缺失和输出通道。

- [事件源](事件源/README.md)：7 篇。
- [规则语言](规则语言/README.md)：13 篇。
- [生产部署](生产部署/README.md)：7 篇。
- [输出与字段](输出与字段/README.md)：9 篇。
- [故障排查](故障排查/README.md)：4 篇。

## 复用已有原件

旧选集是 `falcosecurity/rules` 的规则发布物及贡献文档，本选集是 `falco-website` 官方手册；按来源路径与字节区分，不把相同主题认作同一篇。以下材料只跨目录引用：

- [既有默认、incubating 与 sandbox 规则](../../容器运行时检测/Falco容器与主机检测规则/README.md)。
- [既有贡献规范](../../容器运行时检测/Falco容器与主机检测规则/上游原文/CONTRIBUTING.md)。
- [既有成熟度提案](../../容器运行时检测/Falco容器与主机检测规则/上游原文/proposals/20230605-rules-adoption-management-maturity-framework.md)。

## 保存方式和适用边界

- 官方当前站点标为 v0.45。每篇另记页面所示 Last modified 提交，并按该固定提交取得 Markdown 源文件；页面提交不是整站构建提交，生成表格也可能来自不同构建依赖。
- Markdown 阅读稿来自公开网页正文转换，保留代码、表格与原图；网页原字节和 Markdown 源码分开保存。Hugo shortcode 生成的字段表在阅读稿和 HTML 中已展开，源码可能只是模板。
- 本轮仅归档。未安装 Falco、加载驱动、部署 Helm、运行测试或触发检测；所有执行结果仍属于上游说明。
- 命令行校验选项与规则编写规范包含语法验证和测试建议；没有取得独立完整的规则单元测试手册，不把这两篇标作单元测试覆盖。
- 排除一般 Kubernetes/Linux 教材、整仓、二进制、攻击生成器、隐藏载荷和规避实现。

## 出处、许可与完整性

- 发布者：The Falco Authors；官方站点：https://falco.org/docs/ 。
- 官网页脚明确 Documentation Distributed under CC BY 4.0；网站仓库 LICENSE 同为 CC BY 4.0。保留署名与修改说明，不改标 MIT。
- [CC BY 4.0 原许可](LICENSE-CC-BY-4.0.txt)；[来源与采集说明](来源与采集说明.md)；[图件说明](图件说明.md)；[官方配置原件说明](配置原件/README.md)。
- [原件 SHA256SUMS](SHA256SUMS)：路径相对此清单所在目录；不把中文导读当上游原文。

<!-- kb-navigation:start -->

- [上游原件/](上游原件/)
- [事件源/](事件源/README.md)
- [图件/](图件/)
- [故障排查/](故障排查/README.md)
- [生产部署/](生产部署/README.md)
- [规则语言/](规则语言/README.md)
- [输出与字段/](输出与字段/README.md)
- [配置原件/](配置原件/README.md)
- [LICENSE-CC-BY-4.0.txt](LICENSE-CC-BY-4.0.txt)
- [图件说明.md](图件说明.md)
- [来源与采集说明.md](来源与采集说明.md)

<!-- kb-navigation:end -->
