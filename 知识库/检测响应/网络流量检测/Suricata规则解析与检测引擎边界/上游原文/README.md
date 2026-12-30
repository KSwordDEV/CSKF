# Suricata 规则解析与检测引擎边界 上游原文说明（suricata-8.0.9，固定提交归档）

本页记录 Suricata 规则解析与检测引擎边界 专题归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行任何被分析组件、依赖、构建工具或测试，全部结论未执行、未实测。行号均为相对归档根目录 `suricata-8.0.9` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/OISF/suricata>
- 固定标签：`suricata-8.0.9`（该标签是 annotated tag，标签对象 `4533266c78c6f6c42f9e40ffcec79a11fd7b4c04`，tagger 为 `Victor Julien <vjulien@oisf.net>`，标签消息首行为 `Tag Suricata 8.0.9 release`，含 PGP 签名块（仅登记存在，签名未验证）。）
- 解引用提交：`3bf1a76706146e21f1c0bb3acf97fad2936c9ccd`
- 提交树：`273a0290390c67fa67a4d61b30cd519749859dc3`；父提交：`af9574820685fac1383f68222536a041c96f2a1e`
- 作者与提交者：作者 `Shivani Bhardwaj <shivani@oisf.net>`（2026-12-15T12:56:08+05:30，UTC 2026-12-15T07:26:08Z）；提交者 `Shivani Bhardwaj <shivani@oisf.net>`（2026-12-15T12:56:08+05:30，UTC 2026-12-15T07:26:08Z）
- 提交主题：`release: 8.0.9; update changelog`；正文：空；commit 对象不含签名头
- 取得与归档日期：2026-12-30；取得方式为在会话工作目录浅克隆固定标签并用只读 Git 命令核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：归档 configure.ac L1 的 AC_INIT([suricata],[8.0.9]) 是版本号唯一来源，src/suricata.h L76 的 #define PROG_VER PACKAGE_VERSION 引用该宏，src/suricata.c L1209-L1210 在版本号不含 -dev 时追加 RELEASE；固定提交主题为 release: 8.0.9; update changelog
- 归档体量：90 个文件、3,300,875 字节、93,696 行；单文件最大 `src/detect-parse.c`（198,730 字节、6,273 行）

## 二、许可与项目声明

- `COPYING`（18,092 字节、339 行）
- `LICENSE`（18,092 字节、339 行）
- 根目录 COPYING 与 LICENSE 逐字节相同（SHA-256 均为 8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643），都是 GNU General Public License Version 2 全文，L1-L3 为许可标题与版本行；归档未包含 doc/userguide/licenses/gnu-gpl-v2.0.rst 副本
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实相应许可的保留与署名义务。

## 三、全树统计与选取范围

- 固定提交对象树共 **2,353** 个条目（blob 2,353 个，gitlink 0 个，符号链接 0 个）；blob 总字节 **28,285,777**，合法 UTF-8 文本按 `splitlines()` 计 **685,608** 行
- 全树属性：空文件 6 个；含 CR 245 个；非合法 UTF-8 146 个；非空且无末尾换行 231 个（含非 UTF-8 原始字节）；含 BOM 1 个；大小不低于 5,000,000 字节 0 个；路径含禁用字面量 1 个
- 合规候选（非空、无 CR、无 BOM、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **2,081** 个；本专题归档 **90** 个，未选合规候选 **1,991** 个；未选条目合计 **2,263** 个（含 272 个非合规条目）
- 归档体量：90 个文件、3,300,875 字节、93,696 行；归档中无末尾换行文件 0 个；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB
- 全树含禁用字面量的文件 143 个、307 行；归档内含禁用字面量的文件 20 个、68 行，逐行登记见第七节
- 选取原则：以版本与许可元数据、构建与配置文本、核心机制源码、协议/格式解析、策略与运行时边界为主线精选 90 个文件；测试夹具、CI、未涉及的平台分支与生成脚本未归档，未逐项核对其行为

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 1. 版本、许可与构建元数据 | 9 | 198,788 | 5,497 |
| 2. 规则解析与关键字注册 | 8 | 273,007 | 8,729 |
| 3. 检测引擎构建、加载与签名排序 | 10 | 436,884 | 12,640 |
| 4. 地址、端口、协议与 IP-only 匹配 | 7 | 330,397 | 10,573 |
| 5. 内容匹配、缓冲区与关键字执行 | 9 | 287,882 | 8,145 |
| 6. 运行时检测状态、阈值、流与应用层 | 12 | 938,520 | 25,729 |
| 7. 输出、事件与启动入口 | 7 | 214,794 | 6,442 |
| 8. Rust 规则解析与协议解析组件 | 10 | 148,306 | 4,489 |
| 9. 规则文件与运行时配置 | 8 | 159,327 | 2,962 |
| 10. 用户手册与开发文档 | 10 | 312,970 | 8,490 |
| 合计 | 90 | 3,300,875 | 93,696 |

## 五、90 个归档文件清单

### 5.1 版本、许可与构建元数据

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `README.md` | 5,689 | 144 |
| `COPYING` | 18,092 | 339 |
| `LICENSE` | 18,092 | 339 |
| `SECURITY.md` | 3,773 | 85 |
| `configure.ac` | 107,019 | 2,701 |
| `Makefile.am` | 3,562 | 89 |
| `src/Makefile.am` | 34,897 | 1,483 |
| `rust/Makefile.am` | 5,815 | 225 |
| `rust/Cargo.toml.in` | 1,849 | 92 |

### 5.2 规则解析与关键字注册

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/detect-parse.c` | 198,730 | 6,273 |
| `src/detect-parse.h` | 5,102 | 131 |
| `src/detect-engine-register.c` | 24,365 | 830 |
| `src/detect-engine-register.h` | 8,272 | 352 |
| `src/detect-metadata.c` | 9,466 | 316 |
| `src/detect-classtype.c` | 10,563 | 319 |
| `src/detect-reference.c` | 10,697 | 354 |
| `src/tests/detect-parse.c` | 5,812 | 154 |

### 5.3 检测引擎构建、加载与签名排序

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/detect-engine-build.c` | 75,796 | 2,267 |
| `src/detect-engine-loader.c` | 24,754 | 783 |
| `src/detect-engine-siggroup.c` | 31,686 | 1,002 |
| `src/detect-engine-sigorder.c` | 71,828 | 2,105 |
| `src/detect-engine-mpm.c` | 97,513 | 2,719 |
| `src/detect-engine-mpm.h` | 5,682 | 139 |
| `src/detect-engine-prefilter.c` | 65,239 | 1,820 |
| `src/detect-fast-pattern.c` | 46,163 | 1,173 |
| `src/detect-fast-pattern.h` | 1,399 | 39 |
| `src/util-mpm.c` | 16,824 | 593 |

### 5.4 地址、端口、协议与 IP-only 匹配

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/detect-engine-address.c` | 163,926 | 5,223 |
| `src/detect-engine-address.h` | 1,880 | 51 |
| `src/detect-engine-port.c` | 65,937 | 2,375 |
| `src/detect-engine-port.h` | 2,547 | 72 |
| `src/detect-engine-proto.c` | 11,336 | 411 |
| `src/detect-engine-proto.h` | 1,671 | 46 |
| `src/detect-engine-iponly.c` | 83,100 | 2,395 |

### 5.5 内容匹配、缓冲区与关键字执行

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/detect-content.c` | 108,009 | 2,963 |
| `src/detect-content.h` | 5,825 | 137 |
| `src/detect-engine-content-inspection.c` | 34,578 | 868 |
| `src/detect-engine-content-inspection.h` | 3,829 | 79 |
| `src/detect-pcre.c` | 75,234 | 2,168 |
| `src/detect-engine-payload.c` | 35,617 | 1,208 |
| `src/detect-engine-buffer.c` | 7,252 | 199 |
| `src/detect-engine-inspect-buffer.c` | 13,734 | 373 |
| `src/detect-engine-uint.c` | 3,804 | 150 |

### 5.6 运行时检测状态、阈值、流与应用层

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/detect.c` | 132,489 | 3,139 |
| `src/detect.h` | 64,451 | 1,901 |
| `src/detect-engine.c` | 187,540 | 5,555 |
| `src/detect-engine.h` | 10,644 | 216 |
| `src/detect-engine-state.c` | 52,545 | 1,458 |
| `src/detect-engine-alert.c` | 33,326 | 866 |
| `src/detect-flow.c` | 39,470 | 1,168 |
| `src/detect-flowbits.c` | 64,706 | 1,884 |
| `src/detect-threshold.c` | 50,641 | 1,665 |
| `src/detect-engine-threshold.c` | 36,576 | 1,163 |
| `src/app-layer.c` | 132,902 | 2,917 |
| `src/app-layer-detect-proto.c` | 133,230 | 3,797 |

### 5.7 输出、事件与启动入口

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/output.c` | 42,886 | 1,237 |
| `src/output-json-alert.c` | 40,457 | 1,172 |
| `src/detect-engine-event.c` | 13,815 | 470 |
| `src/suricata.c` | 108,259 | 3,208 |
| `src/suricata.h` | 6,750 | 255 |
| `src/util-error.h` | 1,088 | 44 |
| `src/util-error.c` | 1,539 | 56 |

### 5.8 Rust 规则解析与协议解析组件

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `rust/src/lib.rs` | 3,427 | 147 |
| `rust/src/applayer.rs` | 26,768 | 831 |
| `rust/src/detect/mod.rs` | 5,492 | 187 |
| `rust/src/detect/parser.rs` | 1,931 | 53 |
| `rust/src/detect/requires.rs` | 28,544 | 860 |
| `rust/src/detect/uint.rs` | 18,539 | 615 |
| `rust/src/detect/error.rs` | 1,457 | 43 |
| `rust/src/asn1/parse_rules.rs` | 12,762 | 326 |
| `rust/src/dns/parser.rs` | 41,455 | 1,155 |
| `rust/src/core.rs` | 7,931 | 272 |

### 5.9 规则文件与运行时配置

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `suricata.yaml.in` | 96,685 | 2,413 |
| `threshold.config` | 1,643 | 32 |
| `etc/classification.config` | 3,327 | 51 |
| `etc/reference.config` | 1,701 | 44 |
| `rules/README.md` | 1,239 | 41 |
| `rules/decoder-events.rules` | 21,648 | 161 |
| `rules/stream-events.rules` | 17,752 | 117 |
| `rules/http-events.rules` | 15,332 | 103 |

### 5.10 用户手册与开发文档

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `doc/userguide/rules/intro.rst` | 16,493 | 417 |
| `doc/userguide/rules/rule-types.rst` | 33,899 | 1,161 |
| `doc/userguide/rules/payload-keywords.rst` | 44,007 | 1,102 |
| `doc/userguide/rules/header-keywords.rst` | 29,788 | 778 |
| `doc/userguide/rules/fast-pattern-explained.rst` | 3,878 | 99 |
| `doc/userguide/rules/rules-internals.rst` | 8,058 | 195 |
| `doc/userguide/rules/thresholding.rst` | 8,639 | 251 |
| `doc/userguide/configuration/suricata-yaml.rst` | 132,550 | 3,472 |
| `doc/userguide/configuration/exception-policies.rst` | 13,429 | 366 |
| `doc/userguide/output/eve/eve-json-output.rst` | 22,229 | 649 |

## 六、SHA-256 清单与校验

- 清单路径：`上游原文/SHA256SUMS.txt`；共 90 行、9,489 字节；自身 SHA-256 为 `6e798d1f3c1fd425aee153beabd1c9955b5962ad7d803f7c8a83f9f89665b224`
- 首行：`8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643  suricata-8.0.9/COPYING`
- 末行：`656416e74a95b83c647fc4e65447b858113494e05c40cd2f141625e3ebdb25a6  suricata-8.0.9/threshold.config`
- 格式与排序：每行以两个空格分隔 64 位小写十六进制 SHA-256 与 `tagdir/相对路径`，按路径码点排序；不包含 `上游原文/README.md` 与清单自身
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行列 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `rust/src/detect/mod.rs`：第 116 行
- `rust/src/lib.rs`：第 48 行
- `src/app-layer.c`：第 476 行
- `src/detect-engine-alert.c`：第 178 行
- `src/detect-engine-content-inspection.c`：第 704、714 行
- `src/detect-engine-mpm.c`：第 483、2163、2175、2195 行
- `src/detect-engine-payload.c`：第 253、307、328、373 行
- `src/detect-engine-prefilter.c`：第 233、306、379、560、913、1044、1057、1157、1175、1258、1287、1780 行
- `src/detect-engine-sigorder.c`：第 827 行
- `src/detect-engine-threshold.c`：第 1070 行
- `src/detect-engine.c`：第 821、1451、3912 行
- `src/detect-fast-pattern.c`：第 540 行
- `src/detect-flowbits.c`：第 501、740、1131、1132、1194、1229、1312、1349 行
- `src/detect-parse.c`：第 1290、1303、1383、1430、1436、2778 行
- `src/detect-pcre.c`：第 79 行
- `src/detect.c`：第 152、247、881、1148、1244、1463、1466、1574、2011、2105、2118、2800、2856 行
- `src/detect.h`：第 123、577 行
- `src/output-json-alert.c`：第 245、389、596 行
- `src/output.c`：第 964 行
- `src/suricata.c`：第 415、1517 行

以上 20 个文件共 68 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[Suricata规则解析与检测引擎边界](../../../../参考资料/来源说明/红队与对抗/Suricata规则解析与检测引擎边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问任何外部公告或签名验证服务。

<!-- kb-navigation:start -->

- [suricata-8.0.9/](suricata-8.0.9/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
