# 上游原文说明：PCRE2 10.50

本目录保存从 `PCRE2Project/pcre2` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 PCRE2、CMake、Meson、Autoconf、编译器、测试或任何依赖，未运行任何编译、匹配、替换、构建或测试，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/PCRE2Project/pcre2>
- 标签：`pcre2-10.50`（annotated tag，`git cat-file -t refs/tags/pcre2-10.50` 返回 `tag`）
- 标签对象：`3ad38f96b143fb58311bd7cbf54b994a5bd23109`
- 标签者：`Nicholas Wilson <nicholas@nicholaswilson.me.uk>`
- 标签时间：时间戳 `1797328554 +0000`（`2026-12-15T09:55:54+00:00`）
- 标签消息：`Release 10.50`（附 PGP 签名）
- 解引用提交：`0553d50c83f3862d5100518110f83ff7f7fe3e49`
- 提交作者与提交者：`Nicholas Wilson <nicholas@nicholaswilson.me.uk>`
- 作者与提交时间：`1797286965 +0000`（`2026-12-14T22:22:45+00:00`）
- 提交主题：`Small CI fix to Sync job (UpdateAlways.rb)`
- 取得与归档日期：2026-12-22
- 版本声明：`configure.ac` 定义 `pcre2_major=10`、`pcre2_minor=50`、`pcre2_date=2026-12-14`；`CMakeLists.txt` 定义 `PCRE2_MAJOR "10"`、`PCRE2_MINOR "50"`、`PCRE2_PRERELEASE ""`；`meson.build` 声明版本 `10.50`；`NEWS` 首条为 `Version 10.50 14-December-2026`
- 许可：`LICENCE.md`（104 行、4,011 字节）首行声明 SPDX 标识 `BSD-3-Clause WITH PCRE2-exception`，说明 PCRE2 10.00 及以上按 BSD 三条款许可加一项二进制再分发例外发布，文档同许可，`testdata` 目录数据无版权、属于公有领域；基本库函数为 C 且可独立编译，JIT 编译器是可选组件、另行按 2-clause BSD 许可；文件同时列出基础库、JIT 与 SLJIT 作者版权段，并包含 `deps/sljit` 的许可与再分发说明

固定提交下仓库对象树共 787 个树条目（786 个 blob 文件与 1 个指向 `deps/sljit` 的 gitlink，gitlink 提交为 `23d64b71b8f5fa51d774a01459770f7e1b68d371`）。786 个文件中 31 个文件包含 CR，0 个空文件，0 个不小于 5 MB，260 个文件原始字节没有末尾换行，筛选后的合规候选为 755 个。本目录归档其中 90 个文件，共 5,729,859 字节、182,058 行；其余 696 个路径仅登记未复制，范围见下一节。`deps/sljit` 是子模块指针，未检出、未归档，其许可正文只通过 `LICENCE.md` 与 `JIT` 许可说明间接引用。

## 选取与排除

选取原则是保留“构建与许可元数据 → 全部 `src/` 源码、头文件、模板与测试工具 → 九个官方核心文档 → 四类代表性测试文本”链条上可直接引用的文件。`src/` 目录下 65 个文件全部归档，包括 8/16/32 位公共头模板、配置模板、内部头、编译器、解释匹配器、DFA 匹配器、JIT 编译器与匹配包含文件、字符表、Unicode 表、替换/转换/序列化/验证模块、`pcre2test`、`pcre2grep`、`pcre2posix`、`pcre2_fuzzsupport` 与 `pcre2_jit_test` 等。根目录归档 10 个：许可、说明、安全策略、发布说明、作者、三种构建入口、Automake 入口与 `ChangeLog`。`doc/` 归档 9 个核心 `.adoc` 文档（API、模式、匹配算法、限制、JIT、Unicode、序列化、callout、partial）。`testdata/` 归档 6 个：`testinput1`、`testoutput1`、`testinput2`、`testoutput2`、`testinputheap`、`testoutputheap-8`。

未归档的 696 个路径按目录分布为：`doc/` 其余 334 个（114 个顶层其它文档、109 个 `doc/man/` 页面与 120 个 `doc/html/` 页面）；`testdata/` 其余 109 个（含 `fuzzing/` 六个语料与其余测试输入输出）；`maint/` 70 个维护脚本、Unicode 表生成辅助与格式/测试数据；根目录其余 39 个（`RunTest`、`RunGrepTest`、`RunPerlTest` 及其 Python 版本、`perltest.sh`、Autotools 生成脚本、`.gitignore`、`AGENTS.md`、`BUILD.bazel`、`build.zig`、`HACKING`、`INSTALL`、`SUPPORT-LIFECYCLE.md` 等）；`pages/` 60 个网站页面资源；`patches/` 42 个回补补丁；`.github/` 12 个工作流与脚本；`m4/` 9 个 Autoconf 宏；`cmake/` 7 个辅助模块；`meson/` 6 个辅助文件；`.devcontainer/` 4 个；`vms/` 4 个。另有 `deps/sljit` 子模块指针未检出。未归档内容不影响本专题对编译、匹配、DFA、JIT、替换、Unicode、序列化主链路的文本核对；但 `RunTest` 等测试驱动、`maint/` 生成脚本、`pages/` 网站说明与 `patches/` 历史补丁未复制，无法逐项核对测试组织细节、表生成脚本与旧版本回补内容。

本目录 90 个归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件；全部为 LF 换行、无 CR，0 个空文件，全部小于 5 MB，且全部以 LF 结尾，没有需要保留无末尾换行的文件。单文件最大为 `testdata/testoutput2`（545,716 字节、25,439 行）。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| src 源码、头文件、模板与工具 | 65 | 3698351 | 105713 |
| 根目录、许可与构建元数据 | 10 | 480243 | 11841 |
| 官方文档 | 9 | 525935 | 11254 |
| 测试输入与输出 | 6 | 1025330 | 53250 |
| 合计 | 90 | 5729859 | 182058 |

四个分组合计 90 个文件、5,729,859 字节、182,058 行；单文件最大 `testdata/testoutput2`（545,716 字节、25,439 行），全部小于 5 MB。分组命名沿用归档脚本口径：`src 源码、头文件、模板与工具` 65 个 / 3,698,351 字节 / 105,713 行；`根目录、许可与构建元数据` 10 个 / 480,243 字节 / 11,841 行；`官方文档` 9 个 / 525,935 字节 / 11,254 行；`测试输入与输出` 6 个 / 1,025,330 字节 / 53,250 行。归档文件本身未做任何字符改动。

`testdata/testinput1`、`testdata/testinput2`、`testdata/testoutput1`、`testdata/testoutput2` 不是合法 UTF-8（含高位字节序列），已按原始字节归档，未做转码；本专题的五篇注释未从这四个文件节选，只在主文与测试描述中按路径引用。`testdata/testinputheap` 与 `testdata/testoutputheap-8` 是合法 UTF-8，注释 04 从这两个文件抽取了堆帧与限额测试片段。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、8,882 字节，自身 SHA-256 为 `bd63944173bd8dab33ff5b406810b694e5da1e0c06de693064219005593809f2`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `pcre2-10.50/AUTHORS.md`；首行为 `7b0b90bdb0749635d9c8a32288e5a754677d06aeaa4be2398beef6fb17fdead0  pcre2-10.50/AUTHORS.md`，末行为 `350e9f0a57b4c665305d870978060e3cd2fd22ff1e0c805e074b8f9ca5d9ca05  pcre2-10.50/testdata/testoutputheap-8`，按路径码点排序。清单不包含本说明文件与自身。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译或执行任何归档文件。

## 标记词与禁用语汇说明

归档文件中有 6 个文件、共 8 处含上游自带的标记或注释词，属于本专题自写文档的禁用语汇；这些位置分别是 `src/pcre2_compile_class.c` 第 1265 行；`src/pcre2_jit_test.c` 第 354 行；`src/pcre2_substitute.c` 第 465 行；`src/pcre2test.c` 第 2316、2342、2374 行；`src/pcre2test_inc.h` 第 2957 行；`meson.build` 第 714 行。五篇注释的节选区间均已避开这些行，自写文档中也未引用原词；归档原文本身保持原样，未改动任何字符。若后续手工继续摘录这些文件，需要继续避开相应行。

## 完整文件清单

下面按分组列出全部 90 个归档文件的相对路径（相对 `pcre2-10.50/`）、字节数与行数；行数按 `splitlines()` 口径统计，全部文件以 LF 结尾。

### src 源码、头文件、模板与工具（65 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/.clang-format-ignore` | 633 | 23 |
| `src/config-cmake.h.in` | 1877 | 59 |
| `src/config-meson.h.in` | 1886 | 61 |
| `src/config.h.generic` | 19546 | 507 |
| `src/config.h.in` | 18416 | 485 |
| `src/libpcre2-16.sym.in` | 3177 | 106 |
| `src/libpcre2-32.sym.in` | 3177 | 106 |
| `src/libpcre2-8.sym.in` | 3089 | 106 |
| `src/libpcre2-posix.sym.in` | 359 | 17 |
| `src/pcre2.h.generic` | 72443 | 1256 |
| `src/pcre2.h.in` | 72485 | 1256 |
| `src/pcre2_auto_possess.c` | 44032 | 1467 |
| `src/pcre2_chartables.c.dist` | 7745 | 195 |
| `src/pcre2_chartables.c.ebcdic-1047-nl15` | 7814 | 199 |
| `src/pcre2_chartables.c.ebcdic-1047-nl25` | 7814 | 199 |
| `src/pcre2_chkdint.c` | 3174 | 97 |
| `src/pcre2_compile.c` | 398569 | 12167 |
| `src/pcre2_compile.h` | 16715 | 366 |
| `src/pcre2_compile_cgroup.c` | 16973 | 659 |
| `src/pcre2_compile_class.c` | 82355 | 2870 |
| `src/pcre2_config.c` | 7079 | 229 |
| `src/pcre2_context.c` | 20843 | 682 |
| `src/pcre2_convert.c` | 35627 | 1337 |
| `src/pcre2_dfa_match.c` | 157525 | 4661 |
| `src/pcre2_dftables.c` | 10633 | 343 |
| `src/pcre2_error.c` | 28933 | 392 |
| `src/pcre2_extuni.c` | 5592 | 176 |
| `src/pcre2_find_bracket.c` | 7140 | 226 |
| `src/pcre2_fuzzsupport.c` | 29174 | 855 |
| `src/pcre2_internal.h` | 108759 | 2356 |
| `src/pcre2_intmodedep.h` | 45700 | 1164 |
| `src/pcre2_jit_char_inc.h` | 71664 | 2405 |
| `src/pcre2_jit_compile.c` | 490674 | 15582 |
| `src/pcre2_jit_match_inc.h` | 8538 | 242 |
| `src/pcre2_jit_misc_inc.h` | 7900 | 262 |
| `src/pcre2_jit_simd_inc.h` | 132650 | 3943 |
| `src/pcre2_jit_test.c` | 125379 | 2902 |
| `src/pcre2_maketables.c` | 7673 | 206 |
| `src/pcre2_match.c` | 271361 | 9101 |
| `src/pcre2_match_data.c` | 7214 | 217 |
| `src/pcre2_match_next.c` | 6506 | 178 |
| `src/pcre2_newline.c` | 6593 | 258 |
| `src/pcre2_ord2utf.c` | 4029 | 126 |
| `src/pcre2_pattern_info.c` | 12201 | 445 |
| `src/pcre2_printint_inc.h` | 31532 | 1175 |
| `src/pcre2_script_run.c` | 12472 | 377 |
| `src/pcre2_serialize.c` | 10767 | 309 |
| `src/pcre2_string_utils.c` | 5349 | 209 |
| `src/pcre2_study.c` | 63667 | 2225 |
| `src/pcre2_substitute.c` | 70449 | 1983 |
| `src/pcre2_substring.c` | 21686 | 671 |
| `src/pcre2_tables.c` | 14389 | 316 |
| `src/pcre2_ucd.c` | 359863 | 5839 |
| `src/pcre2_ucp.h` | 10440 | 413 |
| `src/pcre2_ucptables_inc.h` | 65016 | 1627 |
| `src/pcre2_util.h` | 8889 | 222 |
| `src/pcre2_valid_utf.c` | 11057 | 346 |
| `src/pcre2_xclass.c` | 16048 | 546 |
| `src/pcre2demo.c` | 17662 | 457 |
| `src/pcre2grep.c` | 146685 | 5284 |
| `src/pcre2posix.c` | 18008 | 541 |
| `src/pcre2posix.h` | 7197 | 191 |
| `src/pcre2posix_test.c` | 14281 | 468 |
| `src/pcre2test.c` | 153212 | 4405 |
| `src/pcre2test_inc.h` | 248016 | 7620 |
### 根目录、许可与构建元数据（10 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `LICENCE.md` | 4011 | 104 |
| `README.md` | 49450 | 1100 |
| `SECURITY.md` | 5154 | 123 |
| `NEWS` | 32777 | 798 |
| `AUTHORS.md` | 4771 | 247 |
| `CMakeLists.txt` | 68859 | 1822 |
| `meson.build` | 38664 | 1067 |
| `configure.ac` | 50759 | 1359 |
| `Makefile.am` | 40473 | 1252 |
| `ChangeLog` | 185325 | 3969 |
### 官方文档（9 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `doc/pcre2api.adoc` | 224131 | 4704 |
| `doc/pcre2pattern.adoc` | 192418 | 4174 |
| `doc/pcre2matching.adoc` | 10282 | 236 |
| `doc/pcre2limits.adoc` | 3787 | 83 |
| `doc/pcre2jit.adoc` | 22562 | 460 |
| `doc/pcre2unicode.adoc` | 23985 | 480 |
| `doc/pcre2serialize.adoc` | 9730 | 222 |
| `doc/pcre2callout.adoc` | 20118 | 483 |
| `doc/pcre2partial.adoc` | 18922 | 412 |
### 测试输入与输出（6 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `testdata/testinput1` | 130506 | 7196 |
| `testdata/testoutput1` | 174339 | 11277 |
| `testdata/testinput2` | 169547 | 9215 |
| `testdata/testoutput2` | 545716 | 25439 |
| `testdata/testinputheap` | 909 | 35 |
| `testdata/testoutputheap-8` | 4313 | 88 |

<!-- kb-navigation:start -->

- [pcre2-10.50/](pcre2-10.50/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
