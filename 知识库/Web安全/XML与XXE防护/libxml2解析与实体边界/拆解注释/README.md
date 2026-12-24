# 拆解注释目录说明

本目录是“libxml2 解析与实体边界”专题的逐段中文注释，共 5 篇。每篇都绑定 `上游原文/` 下固定提交文件的实际行号：每个小节先给出 `原文件 \`路径\` L起-止：` 标注，紧跟代码围栏中的对应固定提交原文（由构建脚本按节选定义从归档原文逐行抽取），随后以中文段落解释该段源码的行为、默认值、分支、调用关系与可见边界。所有代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符（仅去除行尾回车符）；上游原文与中文补写分文件保存。全部内容为静态阅读，未安装、未编译、未启动或执行 libxml2、`xmllint` 或任何测试工具，未运行解析、校验、XInclude、目录或命令行流程，结论未执行、未实测。

## 篇目与对应上游

固定上游：<https://github.com/GNOME/libxml2>（实际通过 GNOME 官方 GitLab 镜像 <https://gitlab.gnome.org/GNOME/libxml2> 浅克隆取得），标签 `v2.15.4`（带注释标签对象 `9fac185ccc0b719eb647db902d5c13c3aaa96263`），提交 `96498992efa48d52b0e8b83058bd88dbdaf153c1`，提交日期 2026-09-01，根目录 `Copyright` 为 MIT 许可正文（仓库无 `LICENSE`/`COPYING` 文件，归档 90 文件中无 SPDX 文件头；详见[来源说明](../../../../参考资料/来源说明/红队与对抗/libxml2解析与实体边界.md)）。下表“覆盖文件与行号范围”均相对 `上游原文/libxml2-v2.15.4/`，行号为该固定提交文件的行号。

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围（相对 `上游原文/libxml2-v2.15.4/`） |
| --- | ---: | ---: | --- |
| [01-解析上下文与选项注释.md](01-解析上下文与选项注释.md) | 17 | 4 | include/libxml/parser.h:1695-1715<br>include/libxml/parser.h:1716-1737<br>include/libxml/parser.h:1772-1779<br>include/libxml/parser.h:1816-1840<br>include/libxml/parser.h:1857-1888<br>globals.c:214-223<br>parserInternals.c:56-60<br>parserInternals.c:2860-2911<br>parser.c:13167-13235<br>parser.c:13302-13328<br>parser.c:1928-1987<br>parser.c:10418-10526<br>parser.c:9577-9671<br>parser.c:13362-13391<br>parser.c:13445-13472<br>parser.c:13488-13513<br>parserInternals.c:1816-1832 |
| [02-实体声明与展开注释.md](02-实体声明与展开注释.md) | 25 | 5 | include/libxml/entities.h:25-41<br>include/libxml/entities.h:43-89<br>entities.c:42-76<br>entities.c:186-245<br>entities.c:246-297<br>entities.c:305-331<br>entities.c:427-498<br>parser.c:3647-3694<br>parser.c:3701-3718<br>parser.c:3728-3820<br>parser.c:3836-4015<br>parser.c:4062-4070<br>parser.c:4217-4251<br>parser.c:434-479<br>parser.c:11795-11902<br>parser.c:7247-7283<br>parser.c:7431-7489<br>parser.c:7636-7713<br>parser.c:7734-7808<br>parser.c:5446-5526<br>parser.c:5527-5621<br>SAX2.c:272-382<br>SAX2.c:394-443<br>SAX2.c:453-506<br>parserInternals.c:2224-2253 |
| [03-外部加载目录与IO注释.md](03-外部加载目录与IO注释.md) | 27 | 6 | catalog.c:3217-3271<br>parserInternals.c:2308-2332<br>parserInternals.c:2339-2359<br>parserInternals.c:2362-2403<br>catalog.c:944-997<br>catalog.c:1405-1462<br>catalog.c:1471-1539<br>catalog.c:2054-2133<br>catalog.c:2147-2206<br>catalog.c:3284-3309<br>catalog.c:3503-3529<br>catalog.c:3586-3622<br>parser.c:5171-5219<br>parser.c:5312-5322<br>parserInternals.c:2446-2490<br>parserInternals.c:2505-2525<br>parserInternals.c:2536-2568<br>parserInternals.c:2661-2710<br>parserInternals.c:2712-2746<br>xmlIO.c:1495-1554<br>xmlIO.c:2804-2825<br>xmlIO.c:681-708<br>xmlIO.c:722-779<br>nanohttp.c:1-51<br>nanohttp.c:234-254<br>uri.c:1579-1625<br>uri.c:1636-1698 |
| [04-校验流式读取与命令行注释.md](04-校验流式读取与命令行注释.md) | 20 | 3 | valid.c:5809-5871<br>valid.c:5878-5953<br>valid.c:6361-6387<br>xmlreader.c:3667-3719<br>xmlreader.c:4713-4778<br>xmlreader.c:4850-4893<br>xmlreader.c:4895-4907<br>xmlreader.c:5217-5231<br>xmlreader.c:4237-4266<br>xmllint.c:2573-2583<br>xmllint.c:2618-2653<br>xmllint.c:2674-2697<br>xmllint.c:2737-2772<br>xmllint.c:2812-2873<br>xmllint.c:2901-2915<br>xmllint.c:274-333<br>xmllint.c:1385-1461<br>xmllint.c:1855-1915<br>xmllint.c:2191-2213<br>xmllint.c:3275-3356 |
| [05-XInclude、错误限制与树输出边界注释.md](05-XInclude、错误限制与树输出边界注释.md) | 23 | 6 | include/libxml/parserInternals.h:40-81<br>parserInternals.c:54-60<br>parserInternals.c:321-407<br>xinclude.c:320-387<br>xinclude.c:433-479<br>xinclude.c:1077-1118<br>xinclude.c:1181-1206<br>xinclude.c:1216-1315<br>xinclude.c:1335-1415<br>xinclude.c:1985-2033<br>xinclude.c:2094-2128<br>error.c:231-278<br>error.c:281-321<br>error.c:412-473<br>error.c:551-575<br>error.c:790-824<br>error.c:934-980<br>tree.c:1296-1353<br>tree.c:2174-2258<br>tree.c:4145-4175<br>xmlsave.c:1830-1844<br>xmlsave.c:1957-1998<br>xmlsave.c:2331-2379 |
| 合计 | 112 | 19 | — |

上表由构建脚本根据五篇注释的节选数据自动生成，节选数与每处 `路径:起-止` 行号范围均与正文一致；各篇开头声明的节选数与表中数字相同。

## 与主文的对应关系

| 注释篇目 | 主题 | 对应主文章节 |
| --- | --- | --- |
| [01-解析上下文与选项注释.md](01-解析上下文与选项注释.md) | 选项位图与默认值、上下文初始化、选项写入与保留掩码、输入栈深度、文档与内容主循环、`xmlRead*` 入口与主文档资源加载 | [机制与源码拆解.md](../机制与源码拆解.md) 第 3、4、9 章 |
| [02-实体声明与展开注释.md](02-实体声明与展开注释.md) | 实体类型与结构、预定义实体、声明注册、查找优先级、实体值与属性值展开、实体引用门控、参数实体、外部实体内容加载、放大检查、SAX2 外部子集与实体钩子 | [机制与源码拆解.md](../机制与源码拆解.md) 第 5、6、7 章 |
| [03-外部加载目录与IO注释.md](03-外部加载目录与IO注释.md) | XML 目录初始化/解析/查找与 catalog PI、上下文与全局目录策略、资源加载目标、加载器优先级、旧式 I/O 回调、`file:` URI 转换、HTTP 兼容桩与 URI 转义 | [机制与源码拆解.md](../机制与源码拆解.md) 第 9、10 章 |
| [04-校验流式读取与命令行注释.md](04-校验流式读取与命令行注释.md) | DTD 校验与 ID/IDREF、XML Reader 属性/初始化/放大/XSD、`xmllint` 选项组合、资源加载器、流式读取、XInclude 后处理、后校验与解析主循环 | [机制与源码拆解.md](../机制与源码拆解.md) 第 8、12、13 章 |
| [05-XInclude、错误限制与树输出边界注释.md](05-XInclude、错误限制与树输出边界注释.md) | 解析上限、错误计数与通道选择、XInclude 加载/片段/XPointer/选项、错误格式化与旧式输出/错误状态、树字符串提取/实体引用节点/拷贝、保存与输出边界 | [机制与源码拆解.md](../机制与源码拆解.md) 第 11、14 章 |

## 使用说明

- 先读 [机制与源码拆解.md](../机制与源码拆解.md) 了解整体架构，再按主题选读本目录篇目；观测面、行为链与验证方向见 [检测映射.md](../检测映射.md)，上游清单与校验见 [上游原文/README.md](../上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
- 行号对应固定提交 `96498992efa48d52b0e8b83058bd88dbdaf153c1`，不复用上游默认分支；需要核对原文时打开 `上游原文/libxml2-v2.15.4/<路径>` 按行号对照；原文与中文补写分文件保存，补写未改动上游字符。
- 每处的格式统一为：`原文件 \`路径\` L起-止：` 一行后紧跟代码围栏，围栏内为归档原文对应闭区间的逐行内容，围栏之后是该处中文注释。节选均避开了归档文件中含禁用字面量的行。
- 每篇末尾都有“静态观察与未执行声明”，总结该篇读到的语义边界；注释中凡标明“静态观察”“静态推断”“未执行”“未实测”的结论均未在运行环境复现。
- 本目录全部篇目的“未安装、未编译、未运行”声明一致：其中的解析、实体加载、目录、XInclude、校验、流式读取与命令行行为均来自固定提交源码的文本阅读，不作实测结论。

## 复验方法

1. 校验原文完整性：进入 `上游原文/` 目录，使用 `sha256sum -c SHA256SUMS.txt`，或用 Python `hashlib.sha256` 逐行读取 `SHA256SUMS.txt` 并对其余列路径计算比对；应得到 90 个文件全部一致、无缺失或多余。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与其自身；其自身为 UTF-8 无 BOM、LF 换行，共 90 行、8,973 字节，SHA-256 为 `c47419e45823c349acbb45e7afab972cf79b80d6d2b902b9dba171c19301017d`。
2. 校验提交一致：在取得克隆目录执行 `git -C <克隆目录> rev-parse HEAD`，应为 `96498992efa48d52b0e8b83058bd88dbdaf153c1`；`git -C <克隆目录> rev-parse "v2.15.4^{}"` 应为同一提交；带注释标签对象为 `9fac185ccc0b719eb647db902d5c13c3aaa96263`。归档文件来自该提交的 Git blob，而非工作区副本。
3. 校验节选与行号：按每篇每处的 `原文件 \`路径\` L起-止：` 标记打开 `上游原文/libxml2-v2.15.4/<路径>`，核对代码块与原文第起行至止行逐行一致；代码块由构建脚本抽取生成，不手工改写；若行号或内容不符，以归档原文与 `SHA256SUMS.txt` 为准并记录差异。
4. 校验篇目与节选数：五篇注释的节选数应为 17、25、27、20、23，合计 112 处（各篇均在 15～28 处范围）；覆盖文件数为 4、5、6、3、6，去重后共 19 个文件；主文二级章节应为 15 章（见 [机制与源码拆解.md](../机制与源码拆解.md)）。
5. 链接与格式复验：剥离代码块后检查本目录与专题其它文档的相对链接是否指向仓库内实际存在且未被忽略的文件；本目录 README 的相邻链接（`../机制与源码拆解.md`、`../检测映射.md`、`../上游原文/README.md`、`../上游原文/SHA256SUMS.txt` 等）均应可解析。检查文件为 UTF-8 无 BOM、LF 换行，且禁用字面量为 0。
6. 本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 libxml2 及其工具；未复制来源、许可与静态缺口见[来源说明](../../../../参考资料/来源说明/红队与对抗/libxml2解析与实体边界.md)。

<!-- kb-navigation:start -->

- [01-解析上下文与选项注释.md](01-解析上下文与选项注释.md)
- [02-实体声明与展开注释.md](02-实体声明与展开注释.md)
- [03-外部加载目录与IO注释.md](03-外部加载目录与IO注释.md)
- [04-校验流式读取与命令行注释.md](04-校验流式读取与命令行注释.md)
- [05-XInclude、错误限制与树输出边界注释.md](05-XInclude、错误限制与树输出边界注释.md)

<!-- kb-navigation:end -->
