# libxml2 解析与实体边界

本专题以 C 语言 XML 解析库 libxml2 的 `v2.15.4` 为样本，拆解 XML 解析器在选项位、解析上下文、DTD 与实体声明、实体查找与展开、外部资源加载器、XML 目录、XInclude、XML Reader、`xmllint` 命令行、DTD/RELAX NG/Schematron/XML Schema 校验、错误通道、树构造与序列化之间的机制边界。重点不在“如何调用某个工具”，而在“一段 XML 从进入解析器到形成文档树或校验结果之间，哪些开关与加载路径会让外部 DTD、外部实体、目录文件、被包含资源或模式文件被读取，哪些限制与错误通道会留下可见证据”。上游固定信息：仓库规范地址 <https://github.com/GNOME/libxml2>，实际经 GNOME 官方 GitLab 镜像 <https://gitlab.gnome.org/GNOME/libxml2> 浅克隆取得；标签 `v2.15.4`，带注释标签对象 `9fac185ccc0b719eb647db902d5c13c3aaa96263`，解引用提交 `96498992efa48d52b0e8b83058bd88dbdaf153c1`，提交日期 2026-09-01，作者与提交者 Daniel Garcia Moreno `<dani@danigm.net>`。根目录没有 `LICENSE`/`COPYING`，仅有 `Copyright`（MIT 许可正文，含 `dict.c`/`list.c` 例外说明），`README.md` 第 20 行写明 MIT、第 27 至 29 行提示不推荐处理不可信数据；归档 90 个文件中无 SPDX 文件头，SPDX: MIT 为人工判定。归档共 90 个文件、4,465,013 字节、154,069 行，单文件最大为 `xmlschemas.c`（820,720 字节、28,492 行）。

内容全部来自固定提交源码、文档与元数据的静态阅读和文本分析。未安装、未编译、未构建、未启动或执行 libxml2、`xmllint`、`xmlcatalog`、编译器、构建系统、任何依赖、测试套件、解析或探测工具；没有访问任何真实目标、网络端点、XML 目录服务或隔离验证环境；没有运行任何解析、校验、XInclude、目录、Reader 或命令行流程。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。观测点、行为链与盲区设计见 [检测映射.md](检测映射.md)；来源、许可、取得与核对方式、排除范围与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/libxml2解析与实体边界.md)。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（15 章）：专题定位/固定版本/静态边界、仓库取舍/总体架构/数据流、解析选项/默认值/上下文初始化、主解析流程/输入栈/入口、实体模型/声明/查找、实体展开/属性值/引用/放大检查、`NOENT`/`NO_XXE`/DTD 组合边界、DTD 校验/ID/IDREF、外部资源加载/目录解析/`NONET` 语义、XML 目录/catalog PI/本地覆盖、XInclude 加载与标志传播、XML Reader 与 `xmllint` 命令行、RELAX NG/Schematron/XML Schema 校验边界、错误通道/树节点/序列化观测、版本差异/失败路径/常见误解/已知缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-解析上下文与选项注释.md](拆解注释/01-解析上下文与选项注释.md) | 选项位与默认值、全局默认值、上下文初始化、`xmlCtxtSetOptionsInternal`/`xmlCtxtUseOptions`、输入栈与实体嵌套、文档与内容主循环、`xmlRead*` 入口、`xmlCtxtNewInputFromUrl`（17 处节选） |
| [拆解注释/02-实体声明与展开注释.md](拆解注释/02-实体声明与展开注释.md) | 实体类型枚举与结构、五类预定义实体、`xmlAddEntity`、查找优先级、实体值与属性值检查/展开、`xmlParseReference`、`xmlLookupGeneralEntity`、外部参数实体与内容加载、实体声明、放大因子检查、SAX2 外部子集/实体钩子、实体输入流（25 处节选） |
| [拆解注释/03-外部加载目录与IO注释.md](拆解注释/03-外部加载目录与IO注释.md) | 目录初始化/解析/查找与缓存、`prefer` 与 URN、catalog PI、上下文/全局目录策略、资源加载器优先级、默认加载器、`file:` URI 与 `xmlNewInputFromUrl`、路径转换、旧式 I/O 回调、`nanohttp.c` 兼容桩、URI 转义（27 处节选） |
| [拆解注释/04-校验流式读取与命令行注释.md](拆解注释/04-校验流式读取与命令行注释.md) | DTD 文档校验与 IDREF/IDREFS、XML Reader 解析属性/初始化/XInclude 选项剥离/放大设置/模式挂接、`xmllint` 默认选项/DTD 与 c14n 开关/资源加载器/流式读取/XInclude 后处理/后校验/解析主循环（20 处节选） |
| [拆解注释/05-XInclude、错误限制与树输出边界注释.md](拆解注释/05-XInclude、错误限制与树输出边界注释.md) | 解析尺寸上限、错误计数与通道分发、XInclude 文件/文本/片段/XPointer 加载与选项、错误格式化/旧式输出/错误状态复位、树字符串提取/实体引用节点/节点拷贝、`xmlSaveToFd`/`xmlSaveDoc`/`xmlSaveTree`/`xmlNodeDumpOutput` 边界（23 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、错误日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `v2.15.4`、提交与许可、选取与排除范围、8 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `libxml2-v2.15.4/parser.c`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/libxml2解析与实体边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、许可/SPDX 说明、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 章，建立共同前提：上游固定为 `v2.15.4`（标签对象 `9fac185ccc0b719eb647db902d5c13c3aaa96263`，提交 `96498992efa48d52b0e8b83058bd88dbdaf153c1`，提交日期 2026-09-01，作者 Daniel Garcia Moreno），根目录没有 `LICENSE`/`COPYING`，`Copyright` 为 MIT 正文且注明 `dict.c`/`list.c` 例外；归档 90 文件共 4,465,013 字节、154,069 行；默认解析不替换实体、不加载外部 DTD，`NOENT` 是替换实体而非禁用实体，`NO_XXE` 阻断外部 DTD/实体加载，`NONET` 在 2.15 内置 HTTP 移除后只对自定义资源加载器等仍有标志意义，`HUGE` 放宽文本/名称/元素深度/实体深度四类上限。
2. 读第 4～7 章并对照 [01 注释](拆解注释/01-解析上下文与选项注释.md) 与 [02 注释](拆解注释/02-实体声明与展开注释.md)：`xmlParseDocument` 走文档级主流程，内容循环经 `xmlParseReference` 汇入实体处理；外部子集在 `xmlSAX2ExternalSubset` 门控，内部实体仍解析；`xmlCtxtUseOptions` 的 `keepMask` 不含 `NO_XXE`，重复调用可能清除该位，`xmlCtxtSetOptions` 整体覆盖；实体放大按默认 `maxAmpl=5`、1,000,000 阈值、固定成本 20 判断，输入栈嵌套 20/40，`maxAmpl=0` 被忽略。
3. 读第 8～10 章并对照 [03 注释](拆解注释/03-外部加载目录与IO注释.md) 与 [04 注释](拆解注释/04-校验流式读取与命令行注释.md)：DTD 校验在已建树文档上做元素、属性、命名空间与 ID/IDREF 检查；XML 目录优先本地文件已存在短路，其次本地目录再全局，External ID 先于 URI；`NO_SYS_CATALOG` 只关全局目录，catalog PI 还需 `CATALOG_PI` 与策略允许；外部加载走 `xmlLoadResource` 的上下文加载器/全局加载器/默认加载器优先级。
4. 读第 11～13 章并对照 [04 注释](拆解注释/04-校验流式读取与命令行注释.md) 与 [05 注释](拆解注释/05-XInclude、错误限制与树输出边界注释.md)：XInclude 整文档包含强制附加 `DTDLOAD`，XPointer 路径临时附加 `NOENT`，无参数 `xmlXIncludeProcess` 继承 `doc->parseFlags`；XML Reader setup 强制 `COMPACT` 并把 `XINCLUDE` 位剥离给 reader，属性接口无 `NO_XXE`；`xmllint` 默认 `COMPACT|BIG_LINES`，c14n 加 `NOENT|DTDATTR|DTDLOAD`，模式校验加 `NOENT`，归档命令行分支没有 `--no-xxe`；Schematron 模式读取使用全局 `xmlReadFile` 且固定 `NOENT`，RELAX NG/XML Schema 的部分读取传播自定义资源加载器。
5. 读第 14 章并对照 [05 注释](拆解注释/05-XInclude、错误限制与树输出边界注释.md)：错误计数上限为 100，资源限制、实体循环与灾难性错误使 `disableSAX` 提前停止；错误通道按上下文结构化处理器、SAX 结构化错误、验证回调与 SAX 回调分派；`xmlFormatError` 中 ERROR 与 FATAL 共享 `error : ` 前缀；树节点字符串提取与序列化在 `escape`、`NOENT` 与实体引用节点之间有不同表现。
6. 读第 15 章与 [检测映射.md](检测映射.md)。先看“静态依据/未执行”标注，再用 C1～C9 行为链核对观测点覆盖；第 6 节只是查询与验证方向的文字草稿，不是可部署规则；第 7 节隔离验证设计未执行。
7. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/libxml2解析与实体边界.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GNOME libxml2 标签 `v2.15.4`（带注释标签对象 `9fac185ccc0b719eb647db902d5c13c3aaa96263`，提交 `96498992efa48d52b0e8b83058bd88dbdaf153c1`，提交日期 2026-09-01；仓库规范地址为 GitHub，本次直连 GitHub 超时，实际经 GNOME 官方 GitLab 镜像浅克隆取得并用 GitHub API 核对标签与提交）的 90 个选定文件（根目录、许可、构建与文档 13 个；公共 API 头文件 19 个；私有实现头 10 个；解析核心、SAX、上下文与基础缓冲 12 个；实体、树模型、URI 与输出调试 10 个；I/O、目录、XInclude 与流式读取 7 个；DTD、RELAX NG、Schematron、XML Schema 与正则 15 个；CLI 与目录工具 4 个），共 4,465,013 字节、154,069 行，单文件最大 `xmlschemas.c`（820,720 字节、28,492 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、8,973 字节，SHA-256 为 `c47419e45823c349acbb45e7afab972cf79b80d6d2b902b9dba171c19301017d`）。行号均相对 `上游原文/libxml2-v2.15.4/` 中的固定提交文件。
- 源码分析：机制主文（15 个二级章节）、五篇逐段注释（共 112 处上游原文精确节选，覆盖 19 个文件，代码字符未改动）与检测映射中的调用链、默认值、错误消息、分支与边界均来自上述文件；所有解析、实体加载、目录解析、XInclude、校验、流式读取与命令行语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 libxml2、`xmllint`、`xmlcatalog`、编译器、构建系统、第三方依赖或任何测试套件，未执行任何解析、校验、目录、XInclude 或命令行验证，未访问任何真实目标、网络端点、XML 目录服务或隔离验证环境（仅从 GNOME 官方 GitLab 镜像浅克隆固定标签并读取 Git 对象与归档清单）。
- 已知缺口：固定提交其余 3,800 个路径（测试/夹具、其他文档、示例、绑定、未选构建/CI 配置等）、第三方依赖、真实文件系统/网络与目录服务未归档或未逐文件核对；未检出 Git 历史，无法通过源码 diff 比较版本差异，版本线索仅来自归档 `NEWS` 与源码注释。静态边界包括：`xmlCtxtUseOptions` 的 `keepMask` 不含 `NO_XXE`，重复调用可能清除；`xmlParseCatalogFile` 未显式清除 `replaceEntities` 或设置 `NO_XXE`；Reader 属性接口无 `NO_XXE`，关闭 `VALIDATE` 未复位 `reader->validate`；归档的 `xmlReaderNewFile` 默认或入 `XML_INPUT_UNZIP`；`xmlXIncludeParseFile` 强制附加 `DTDLOAD`，XPointer 暂时加 `NOENT`，`NO_XXE` 不阻止 XInclude 自身取回 `href`；`schematron.c` 以全局 `xmlReadFile`/`xmlReadMemory` 加 `XML_PARSE_NOENT` 读取模式与 include，不传播自定义资源加载器；`relaxng.c` 读模式文件选项为 0 但传播资源加载器；`xmlSchemaValidateStream` 的选项写入块被预处理禁用；`xmlFormatError` 中 ERROR/FATAL 文本前缀相同；catalog PI 头注释与调用点条件存在静态差异。均未复现运行后果，详见[机制与源码拆解.md](机制与源码拆解.md) 第 15 章、[拆解注释/05-XInclude、错误限制与树输出边界注释.md](拆解注释/05-XInclude、错误限制与树输出边界注释.md) 与[来源说明](../../../参考资料/来源说明/红队与对抗/libxml2解析与实体边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/GNOME/libxml2>，标签 `v2.15.4`，带注释标签对象 `9fac185ccc0b719eb647db902d5c13c3aaa96263`，解引用提交 `96498992efa48d52b0e8b83058bd88dbdaf153c1`，提交日期 2026-09-01，作者与提交者 Daniel Garcia Moreno `<dani@danigm.net>`；实际经 GNOME 官方 GitLab 镜像 <https://gitlab.gnome.org/GNOME/libxml2> 浅克隆取得，取得日期 2026-12-22，并用 GitHub API 核对标签引用、标签对象与提交。根目录无 `LICENSE`/`COPYING`；归档 `Copyright` 为 MIT 许可正文（1,314 字节、24 行，SHA-256 `5d4873884a890122a4b9b20ad56ac6f7da1d796a5bfcf04a427970ac96217626`，含 1998-2012 Daniel Veillard 与 Libxml2 Contributors 版权行，首段注明 `dict.c`/`list.c` 例外）；`README.md` 第 20 行写明 MIT，第 27 至 29 行提示不推荐处理不可信数据。归档 90 个文件中 `SPDX-License-Identifier` 出现 0 次，故 SPDX: MIT 为按 `Copyright` 与 `README.md` 的人工判定，非上游源码 SPDX 头。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/libxml2-v2.15.4/` 共 90 个文件、4,465,013 字节、154,069 行，单文件最大 `xmlschemas.c`（820,720 字节、28,492 行），全部小于 5 MB。全部通过 `git cat-file blob 96498992efa48d52b0e8b83058bd88dbdaf153c1:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史；全部为 LF 换行、无 CR、以 LF 结尾。
- 仅登记未复制：固定提交 3,890 个路径中除 90 个归档文件外的其余 3,800 个路径（测试与夹具、其他文档、示例、语言绑定、未选构建/CI 配置等）、第三方依赖（如 zlib、liblzma、libiconv/ICU、readline）、真实文件系统/网络端点/目录服务与检测规则；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/libxml2解析与实体边界.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 MIT 条款与自写文档许可分别适用，`dict.c`/`list.c` 例外以 `Copyright` 原文为准。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/libxml2解析与实体边界.md)。

## 相邻目录

- 上级导航：[XML与XXE防护](../README.md)、[Web安全](../../README.md)
- 相邻专题：[XML外部实体防护速查](../XML外部实体防护速查/README.md)（XXE 风险与防护速查，可与本专题的实体边界与选项组合对照）
- 相邻专题：[SSRF与出口控制](../../SSRF与出口控制/README.md)（外部资源加载、网络出口与策略，可与 `NO_XXE`/`NONET`/资源加载器边界对照）
- 相邻专题：[路径与文件包含](../../路径与文件包含/README.md)（路径与文件读取边界，可与外部实体、目录映射与 XInclude 文件读取对照）
- 相邻专题：[代理与请求解析](../../代理与请求解析/README.md)（请求解析边界，可与 XML 解析与错误通道观测对照）
- 相邻专题：[输入处理](../../输入处理/README.md)（输入解析与规范化，可与 XML 解析选项和错误处理对照）
- 相邻专题：[文件上传](../../文件上传/README.md)（不可信文件处理，可与压缩炸弹提示及解析限制对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
