# 拆解注释索引：PCRE2 回溯与匹配资源边界

本目录包含五篇逐段拆解注释，对 PCRE2 标签 `pcre2-10.50`（annotated tag 对象 `3ad38f96b143fb58311bd7cbf54b994a5bd23109`，解引用提交 `0553d50c83f3862d5100518110f83ff7f7fe3e49`，提交日期 2026-12-14）的配置模板与编译上下文、模式解析与字符类、括号与量词限制、捕获组命名表、自动占有与最小长度研究、回溯匹配器与堆帧限额、DFA 匹配器、JIT 编译器、捕获与替换、Unicode 与 UTF 校验、序列化、构建元数据、官方文档与测试工具做原文节选和导读。五篇共 129 处节选，覆盖 54 个归档文件，全部节选由构建脚本从 `上游原文/pcre2-10.50/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 PCRE2、CMake、Meson、Autoconf、编译器或任何依赖，未运行任何编译、匹配或测试，所有结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | --- | --- | --- |
| [01-入口配置与编译上下文注释.md](01-入口配置与编译上下文注释.md) | 25 | 7 | `src/config.h.generic` L168-L272（节选 168-182、190-213、215-233、267-272）<br>`src/pcre2_context.c` L134-L582（节选 134-150、170-189、390-413、444-467、560-582）<br>`src/pcre2_compile.c` L113-L11717（节选 113-134、11004-11035、11106-11147、11490-11529、11595-11618、11657-11690、11693-11717）<br>`src/pcre2_internal.h` L195-L600（节选 195-220、222-246、516-552、594-600）<br>`src/pcre2_compile.h` L46-L95（节选 46-69、71-95）<br>`src/pcre2_intmodedep.h` L705-L761（节选 705-731、743-761）<br>`src/pcre2_error.c` L65-L87（节选 65-87） |
| [02-模式解析字符类与自动占有注释.md](02-模式解析字符类与自动占有注释.md) | 26 | 9 | `src/pcre2_compile.c` L1554-L10673（节选 1554-1602、3526-3549、3565-3595、4500-4514、5088-5108、6137-6161、6750-6778、6781-6800、10622-10673）<br>`src/pcre2_compile_class.c` L46-L2690（节选 46-81、373-397、2640-2690）<br>`src/pcre2_internal.h` L544-L1613（节选 544-552、1566-1613）<br>`src/pcre2_find_bracket.c` L66-L100（节选 66-100）<br>`src/pcre2_xclass.c` L66-L110（节选 66-110）<br>`src/pcre2_compile_cgroup.c` L58-L322（节选 58-68、85-99、271-322）<br>`src/pcre2_compile.h` L80-L120（节选 80-120）<br>`src/pcre2_auto_possess.c` L59-L1245（节选 59-96、129-167、556-577、1218-1245）<br>`src/pcre2_study.c` L42-L147（节选 42-60、101-147） |
| [03-回溯匹配DFA与JIT注释.md](03-回溯匹配DFA与JIT注释.md) | 28 | 7 | `src/pcre2_match.c` L70-L8368（节选 70-103、790-847、915-924、7800-7828、7861-7893、7927-7955、7964-8040、8322-8345、8347-8368）<br>`src/pcre2_intmodedep.h` L916-L1067（节选 916-945、1046-1067）<br>`src/pcre2_match_data.c` L50-L83（节选 50-83）<br>`src/pcre2_dfa_match.c` L42-L4029（节选 42-72、84-98、331-360、452-514、549-589、622-645、3865-3905、3946-3959、3993-4029）<br>`src/pcre2_jit_compile.c` L98-L15564（节选 98-165、15192-15227、15416-15468、15496-15564）<br>`src/pcre2_jit_match_inc.h` L53-L207（节选 53-65、169-207）<br>`src/pcre2_jit_misc_inc.h` L139-L156（节选 139-156） |
| [04-捕获替换Unicode与序列化注释.md](04-捕获替换Unicode与序列化注释.md) | 24 | 16 | `src/pcre2_substring.c` L46-L107（节选 46-107）<br>`src/pcre2_match_next.c` L95-L139（节选 95-139）<br>`src/pcre2_pattern_info.c` L61-L100（节选 61-100）<br>`src/pcre2_substitute.c` L46-L250（节选 46-52、76-115、204-250）<br>`src/pcre2_convert.c` L67-L138（节选 67-89、101-138）<br>`src/pcre2_valid_utf.c` L92-L224（节选 92-130、132-156、175-224）<br>`src/pcre2_script_run.c` L70-L130（节选 70-104、114-130）<br>`src/pcre2_extuni.c` L75-L150（节选 75-150）<br>`src/pcre2_newline.c` L59-L100（节选 59-100）<br>`src/pcre2_ord2utf.c` L65-L99（节选 65-99）<br>`src/pcre2_ucptables_inc.h` L46-L70（节选 46-70）<br>`src/pcre2_chkdint.c` L54-L95（节选 54-95）<br>`src/pcre2_maketables.c` L59-L110（节选 59-110）<br>`src/pcre2_serialize.c` L50-L242（节选 50-60、88-155、170-242）<br>`testdata/testinputheap` L1-L36（节选 1-36）<br>`testdata/testoutputheap-8` L1-L45（节选 1-45） |
| [05-构建文档工具与发布声明注释.md](05-构建文档工具与发布声明注释.md) | 26 | 19 | `LICENCE.md` L1-L70（节选 1-30、31-70）<br>`SECURITY.md` L1-L90（节选 1-50、50-90）<br>`NEWS` L1-L94（节选 1-45、55-94）<br>`CMakeLists.txt` L371-L416（节选 371-379、381-416）<br>`meson.build` L5-L13（节选 5-13）<br>`configure.ac` L11-L24（节选 11-24）<br>`Makefile.am` L1-L29（节选 1-29）<br>`README.md` L720-L772（节选 720-736、748-772）<br>`doc/pcre2limits.adoc` L13-L70（节选 13-70）<br>`doc/pcre2api.adoc` L1219-L1346（节选 1219-1259、1300-1346）<br>`doc/pcre2matching.adoc` L13-L56（节选 13-56）<br>`doc/pcre2jit.adoc` L13-L58（节选 13-58）<br>`doc/pcre2serialize.adoc` L33-L61（节选 33-61）<br>`src/pcre2test.c` L731-L829（节选 731-770、803-829）<br>`src/pcre2test_inc.h` L6455-L6507（节选 6455-6507）<br>`src/pcre2grep.c` L1-L45（节选 1-45）<br>`src/pcre2posix.c` L42-L78（节选 42-78）<br>`src/pcre2_fuzzsupport.c` L42-L96（节选 42-96）<br>`src/pcre2_jit_test.c` L42-L90（节选 42-90） |
| 合计 | 129 | 54 | 五篇合计覆盖 54 个不同归档文件 |

上表中的“覆盖文件与行号范围”先给出该文件在各篇中涉及的完整区间，再在括号内列出具体节选区间；同一文件在不同篇目中若重复出现，按篇目分别统计，合计行的 54 个文件为去重后的数量。节选数量与每篇导语“节选 N 处”以及本表统计一致。所有行号均相对于归档根目录 `上游原文/pcre2-10.50/`，不是相对于专题目录。需要直接核对原文时，可按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验文件字节。

## 与主文的对应关系

| 注释篇目 | 对应主文章节 | 主要说明的机制 |
| --- | --- | --- |
| [01](01-入口配置与编译上下文注释.md) | 第 3、4、7 章 | `config.h.generic` 默认上限与 `pcre2_context.c` 默认上下文、setter/getter；`pcre2_internal.h` 固定常量、公开选项掩码、优化标志与编译期结构；`pcre2_compile.c` 常量、`pcre2_compile()` 参数校验、解析向量空间估算、两遍编译长度与 `MAX_PATTERN_SIZE` 检查、`max_pattern_compiled_length` 与分配；`pcre2_compile.h` 错误代号与 META 中间表示；`pcre2_intmodedep.h` 的 `pcre2_real_code` 与 `pcre2_real_match_data` 布局；`pcre2_error.c` 编译错误文本表 |
| [02](02-模式解析字符类与自动占有注释.md) | 第 5、6 章 | `pcre2_compile.c` 括号嵌套与 `PARENS_NEST_LIMIT`、组号与量词上限、名称数量/长度；`pcre2_compile_class.c` 字符类与扩展类嵌套；`pcre2_xclass.c` 扩展类操作数栈与递归；`pcre2_find_bracket.c` 括号查找；`pcre2_internal.h` 与 `pcre2_compile_class.c` 的类扫描；`pcre2_compile_cgroup.c` 命名表哈希、查找与捕获列表处理；`pcre2_compile.h` META 标记补充；`pcre2_auto_possess.c` 自动占有表、比较器与递归预算；`pcre2_study.c` 起始位图、最小长度与缓存上限 |
| [03](03-回溯匹配DFA与JIT注释.md) | 第 7、8、9、10、11、14 章 | `pcre2_match.c` 匹配入口、返回码、帧结构、堆帧扩容、限额检查与限制合并；`pcre2_intmodedep.h` 回溯帧布局；`pcre2_match_data.c` 匹配数据创建与 ovector 容量；`pcre2_dfa_match.c` DFA 入口、工作区与不支持特性；`pcre2_jit_compile.c` JIT 编译开关、字符包含与回溯控制；`pcre2_jit_match_inc.h` 与 `pcre2_jit_misc_inc.h` JIT 匹配选项与限制处理；`pcre2_serialize.c` 序列化头部与校验 |
| [04](04-捕获替换Unicode与序列化注释.md) | 第 12、13、14 章 | `pcre2_substring.c` 子串抽取与命名组、`pcre2_match_next.c` 下一匹配起点、`pcre2_pattern_info.c` 模式信息查询、`pcre2_substitute.c` 替换扩展与溢出、`pcre2_convert.c` 宽度转换、`pcre2_valid_utf.c` UTF 校验、`pcre2_script_run.c` 脚本运行判定、`pcre2_extuni.c` 扩展字素、`pcre2_newline.c` 换行序列、`pcre2_ord2utf.c` 码点编码、`pcre2_ucptables_inc.h` Unicode 属性表、`pcre2_chkdint.c` 整数检查、`pcre2_maketables.c` 字符表生成、`pcre2_serialize.c` 序列化/反序列化边界与 `testdata/testinputheap`、`testdata/testoutputheap-8` 测试文本 |
| [05](05-构建文档工具与发布声明注释.md) | 第 2、3、15、16 章 | `LICENCE.md`、`SECURITY.md`、`NEWS` 的许可、漏洞修复与发布声明；`CMakeLists.txt`、`meson.build`、`configure.ac`、`Makefile.am` 的构建选项与版本元数据；`README.md` 测试组织、`doc/pcre2limits.adoc`、`pcre2api.adoc`、`pcre2matching.adoc`、`pcre2jit.adoc`、`pcre2serialize.adoc` 的接口与限制说明；`pcre2test.c`、`pcre2test_inc.h` 测试驱动；`pcre2grep.c`、`pcre2posix.c`、`pcre2_fuzzsupport.c`、`pcre2_jit_test.c` 工具与模糊支持 |

主文第 1、2、3、16 章提供版本、归档取舍、总体架构、检测衔接与缺口，五篇注释分别覆盖主文第 3 至 15 章的核心源码、测试文本与构建文档；[检测映射.md](../检测映射.md) 的 C1～C9 则把注释中的编译限额、回溯资源、DFA 工作区、JIT 行为、替换与 UTF 边界、序列化边界和默认配置转成观测方向。

## 使用说明

先读主文对应章节建立机制轮廓，再打开对应注释篇目，按“原文件 `路径` L起-止：”定位到节选代码，随后阅读下方讲解。每处节选的标记行与代码块之间没有空行，代码块由构建脚本从归档原文抽取，行尾 `\r` 会被去除，其余字节与内容保持原样；因此如果要在本地复核，建议直接对 `上游原文/pcre2-10.50/` 对应文件取相同闭区间比较，不要用编辑器自动格式化后的文本比较。注释中的行号、错误文本、常量值与分支描述都来自这一固定提交；在阅读 [上游原文/README.md](../上游原文/README.md) 时可以对照分组与体量说明，判断某个源文件是否完整归档。

需要特别留意归档边界与禁用语汇：`src/` 下 65 个文件已全部归档，但五篇注释中的 `src/pcre2_jit_compile.c`、`src/pcre2_study.c`、`src/pcre2_auto_possess.c`、`src/pcre2_compile.c` 等只是选取代表性段落；`deps/sljit/` 是子模块指针（提交 `23d64b71b8f5fa51d774a01459770f7e1b68d371`），未检出，其代码、架构后端与许可全文不在 90 文件归档内，`maint/` 70 个维护脚本、`RunTest`/`RunGrepTest` 脚本与 `perltest.sh` 也未归档，因此 SLJIT 的代码生成与栈分配细节以及测试运行器只能按归档内的调用点、测试文本与文档描述，不能从归档原文逐项核对。归档中 `src/pcre2_compile_class.c`、`src/pcre2_jit_test.c`、`src/pcre2_substitute.c`、`src/pcre2test.c`、`src/pcre2test_inc.h`、`meson.build` 含有上游自带的标记或注释词，这些词属于本专题自写文档的禁用语汇，五篇节选均已避开对应行，讲解也未引用原词。`testdata/testinput1`、`testdata/testinput2`、`testdata/testoutput1`、`testdata/testoutput2` 不是合法 UTF-8，只作为归档字节保存，五篇均未从中节选；堆测试文本只使用 `testdata/testinputheap` 与 `testdata/testoutputheap-8`。

## 复验方法

1. 核对归档完整性：`上游原文/SHA256SUMS.txt` 共 90 行、8,882 字节，自身 SHA-256 为 `bd63944173bd8dab33ff5b406810b694e5da1e0c06de693064219005593809f2`，首行为 `pcre2-10.50/CMakeLists.txt`，末行为 `pcre2-10.50/testdata/testoutputheap-8`；用 `sha256sum -c` 或等价工具在 `上游原文/` 目录下校验 90 个路径，应全部通过。
2. 核对节选原文：对每篇注释中形如“原文件 `路径` L起-止：”的标记，按路径从 `上游原文/pcre2-10.50/` 读取 1-based 闭区间，逐行与代码块比较；本专题归档为 LF 换行、无 CR，构建脚本只去除行尾 `\r`。归档中 90 个文件均以换行结尾，没有需要保留无末尾换行的文件。
3. 核对节选数量与索引：五篇导语分别声明“节选 25 处”“节选 26 处”“节选 28 处”“节选 24 处”“节选 26 处”，应能在各篇中数出对应数量的“原文件”标记行，并与本页“篇目与对应上游”表的节选数列一致；合计应为 129 处、去重覆盖 54 个归档文件。
4. 核对格式约束：五篇注释每处标记行后紧接代码围栏，围栏后空行再起讲解；Markdown 自写文件均为 UTF-8 无 BOM、LF 换行、末尾有换行，不含零宽字符；所有自写文档均可在正文找到“静态阅读”“未安装”“未执行”“未实测”四个声明词。
5. 核对哈希与字节：对 `上游原文/SHA256SUMS.txt` 自身计算 SHA-256 与字节数，结果应为上述 `bd639441…` 与 8,882 字节；若归档文件被重新编码或编辑器改写，清单校验会失败，应还原原始字节而不是更新清单。
6. 核对范围边界：本目录不包含任何可执行程序、构建脚本、测试或数据载荷；五篇注释与主文、检测映射中的机制判断均为静态阅读，未安装 PCRE2、CMake、Meson、Autoconf、编译器或任何依赖，未执行任何编译、匹配、替换、测试或探测命令，结论未执行、未实测。

<!-- kb-navigation:start -->

- [01-入口配置与编译上下文注释.md](01-入口配置与编译上下文注释.md)
- [02-模式解析字符类与自动占有注释.md](02-模式解析字符类与自动占有注释.md)
- [03-回溯匹配DFA与JIT注释.md](03-回溯匹配DFA与JIT注释.md)
- [04-捕获替换Unicode与序列化注释.md](04-捕获替换Unicode与序列化注释.md)
- [05-构建文档工具与发布声明注释.md](05-构建文档工具与发布声明注释.md)

<!-- kb-navigation:end -->
