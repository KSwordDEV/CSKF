# 上游原文说明：rsync 3.5.2

本目录保存从 `RsyncProject/rsync` 固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 rsync、rrsync、`rsync_proto.py`、构建工具、测试套件或任何依赖，未运行任何握手、传输、认证、访问控制、路径解析、文件操作或探测，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/RsyncProject/rsync>
- 标签：`v3.5.2`（annotated tag，`git cat-file -t refs/tags/v3.5.2` 返回 `tag`）
- 标签对象：`8f7c8bb71f5276115a60afce578a235fbec519ab`
- 标签者：`Zen Dodd <mail@steadytao.com>`
- 标签时间：时间戳 `1793740150 +1100`（`2026-11-03T21:09:10+00:00`）
- 标签消息：`Version 3.5.2.`（附 PGP 签名，本专题未验证）
- 解引用提交：`41bbd895668767e155b2eb6da64f37afa9cb8724`
- 提交树：`f835963cd8e34a6eb8d8375ff9effb885b825dcb`；父提交：`5479ce96ab20a35f5f52227bc4440e175988904e`（提交对象头记录，浅克隆未取父对象，`git log` 的父提交为空）
- 提交作者与作者时间：`Zen Dodd <mail@steadytao.com>`，`1793739159 +1000`（`2026-11-03T20:52:39+00:00`）
- 提交者与提交时间：`GitHub <noreply@github.com>`，`1793739159 +1000`（`2026-11-03T20:52:39+00:00`）
- 提交主题：`Prepare rsync 3.5.2 (#1141)`（提交附 PGP 签名，本专题未验证）
- 取得与归档日期：2026-12-23
- 版本声明：`version.h` L1 定义 `#define RSYNC_VERSION "3.5.2"`；`rsync.h` L113-120 定义 `PROTOCOL_VERSION 33`、`SUBPROTOCOL_VERSION 0`、`MIN_PROTOCOL_VERSION 20` 与 `MAX_PROTOCOL_VERSION 40`；`NEWS.md` L1 标题为 `NEWS for rsync 3.5.2 (4 Nov 2026)`；`csprotocol.txt` 记录协议 31/30/25 的历史说明，未声明本版本号
- 许可：`COPYING`（683 行、35,566 字节）为 GNU 通用公共许可证第 3 版全文（`Version 3, 29 June 2007`），开头附有允许与 OpenSSL、xxhash 动态链接的特别例外声明；`README.md` 说明 rsync 的用途、构建与使用方式；所选源码、文档、脚本与许可文本均未改动任何字符

固定提交下仓库对象树共 722 个树条目，全部为 blob 文件、0 个 gitlink。722 个文件中 19 个含 CR、1 个空文件（`popt/dummy.in`）、0 个不小于 5 MB、24 个不是合法 UTF-8、28 个原始字节没有末尾换行；按“无 CR、非空、小于 5 MB”筛选后的合规候选为 702 个，其中选定并归档 90 个文件，共 2,450,869 字节、73,969 行；其余 632 个路径仅登记未复制，范围见下一节。选定文件全部是合法 UTF-8、无 CR、非空、小于 5 MB 且均有末尾换行；单文件最大为 `NEWS.md`（264,795 字节、5,924 行）。

## 选取与排除

选取原则是保留“协议说明与安全模型 → 公共头与协议常量 → 握手协商、线协议与文件列表 → 过滤与通配 → 校验和与差分匹配 → 守护进程认证、访问控制与配置 → held-fd 路径解析与文件操作 → 安全测试与属性库 → 受限 ssh 封装与测试端协议实现”链条上可直接引用的文件。A 组根目录归档 10 个：`COPYING`、`README.md`、`SECURITY.md`、`NEWS.md`、`INSTALL.md`、`Makefile.in`、`configure.ac`、`csprotocol.txt`、`rsync.1.md`、`rsyncd.conf.5.md`。B 组公共头与协议常量归档 8 个：`rsync.h`、`version.h`、`errcode.h`、`byteorder.h`、`ifuncs.h`、`inums.h`、`itypes.h`、`io.h`。C 组核心解析、校验、路径与守护进程归档 44 个：握手与线协议 `compat.c`、`io.c`、`options.c`、`params.c`、`pipe.c`、`socket.c`、`connection.c`、`cleanup.c`、`main.c`；文件列表与过滤 `flist.c`、`exclude.c`、`match.c`；校验与压缩 `checksum.c`、`token.c`、`batch.c`、`fileio.c`；守护进程与认证访问 `clientserver.c`、`authenticate.c`、`access.c`、`clientname.c`、`loadparm.c`、`log.c`、`uidlist.c`；接收发送与文件操作 `receiver.c`、`sender.c`、`generator.c`、`delete.c`、`backup.c`、`hlink.c`、`chmod.c`、`acls.c`、`xattrs.c`、`syscall.c`、`util1.c`、`util2.c`、`hashtable.c`、`wildtest.c`、`getgroups.c`、`trimslash.c`、`rounding.c`、`progress.c`、`rsync.c`、`usage.c`、`tls.c`。D 组安全测试与属性库归档 25 个：根目录 11 个 `t_*.c` 安全测试文件，以及 `lib/` 下 14 个通配、MD4/MD5、池分配、ACL 与 xattr 属性支持文件。E 组受限封装、协议测试与文档归档 3 个：`support/rrsync`、`support/rrsync.1.md`、`testsuite/rsync_proto.py`。

未归档的 632 个路径按顶层目录分布为：`testsuite/` 406 个（其余测试脚本、期望输出与测试数据）；根目录 34 个（`configure`、`config.guess`、`config.sub`、`install-sh`、`runtests.py`、`rsync-ssl`、`md2man` 等生成与发布脚本、`simd-checksum-avx2.S`/`simd-checksum-x86_64.cpp` 校验加速实现、`niceness.c`、`getfsdev.c`、`testrun.c`、`case_N.h`、`wildtest.txt`、`tech_report.tex`、`Doxyfile` 及若干隐藏/构建文件）；`rsync-web/` 71 个（网站页面、图片与示例配置）；`lib/` 其余 12 个（`lib/compat.c`、`lib/getpass.c`、`lib/inet_ntop.c`、`lib/inet_pton.c`、`lib/md5.h`、`lib/snprintf.c`、`lib/strlcpy.c` 等兼容实现与头文件）；`support/` 22 个（`lsh`、`atomic-rsync`、`deny-rsync`、`instant-rsyncd`、`munge-symlinks` 等辅助脚本与 `savetransfer.c`）；`zlib/` 24 个（内置 zlib 源码）；`.github/` 18 个（工作流与模板）；`packaging/` 16 个（发行打包与发布流程）；`popt/` 14 个（内置 popt 命令行解析库）；`old_versions/` 11 个（历史版本脚本）；`m4/` 4 个（autoconf 宏）。未归档内容不影响本专题对握手、线协议、文件列表、过滤、校验、认证、路径收容与受限封装的文本核对；但完整测试套件与期望输出、SIMD 校验优化、网站构建材料、内置 zlib/popt 实现、历史版本与打包发布细节不能从归档逐项核对。

本目录 90 个归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，而不是复制工作区文件，并逐文件用 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核。90 个文件全部为 LF 换行、无 CR、无空文件、全部小于 5 MB、全部为合法 UTF-8，且全部有末尾换行，归档保留原始字节，未补换行、未转码、未改任何字符。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可与构建说明 | 10 | 768927 | 16654 |
| 公共头与协议常量 | 8 | 59351 | 2084 |
| 核心解析、校验、路径与守护进程 | 44 | 1331228 | 45541 |
| 安全测试与属性库 | 25 | 195968 | 7388 |
| 受限封装、协议测试与文档 | 3 | 95395 | 2302 |
| 合计 | 90 | 2450869 | 73969 |

五个分组合计 90 个文件、2,450,869 字节、73,969 行；单文件最大 `NEWS.md`（264,795 字节、5,924 行）。按四类归并：根目录、许可与构建说明 10 个 / 768,927 字节 / 16,654 行；协议与公共头 8 个 / 59,351 字节 / 2,084 行；核心实现与安全测试 69 个 / 1,526,596 字节 / 52,929 行（C 组 44 / 1,331,228 / 45,541，D 组 25 / 195,968 / 7,388）；受限封装、协议测试与文档 3 个 / 95,395 字节 / 2,302 行。行数按 Python `splitlines()` 口径统计，归档文件本身未做任何字符改动。

归档的 90 个文件均为合法 UTF-8，五篇注释从中节选了 34 个文件；其余 56 个归档文件只在主文、检测映射或本说明中按路径、行号引用，未被节选。`support/rrsync` 为 Python 脚本文本（文件模式 100755），`testsuite/rsync_proto.py` 为 Python 测试脚本，`configure.ac`、`Makefile.in` 为 autoconf/automake 输入文本，二者均只作静态文本归档，未执行。

## 校验文件说明

`SHA256SUMS.txt` 位于本目录，共 90 行、8145 字节，自身 SHA-256 为 `792c7b9bcead34570fc261ad27a9513a70ff262c22183187c985d2ab42ba5bbe`。清单每行格式为“64 位小写十六进制 SHA-256 + 两个空格 + 相对 `上游原文/` 的路径”，路径形如 `rsync-v3.5.2/COPYING`；首行为 `85c19ea50a224c2d0067a69c083584e5717b40b76610ec1218f91385775067dd  rsync-v3.5.2/COPYING`，末行为 `a2e5613822f60d70b43fa85f9f34e1a0245a3a8d9688e80d182d0a78a5a4842a  rsync-v3.5.2/xattrs.c`，按路径码点排序，UTF-8 无 BOM、LF 换行，不含本说明文件与自身。校验时在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt` 或等价工具，应全部通过；若手动核对，可对任一文件计算 SHA-256 后与清单对应行比较。清单只证明字节完整性，不证明上游语义或运行结果；本专题未编译或执行任何归档文件。

## 标记词与禁用语汇说明

归档文件中有 13 个文件、共 20 行含上游自带的标记词或注释起始符，属于本专题自写文档的禁用语汇；这些位置分别是：`Makefile.in` 第 612 行；`clientname.c` 第 324 行；`clientserver.c` 第 1858 行；`compat.c` 第 842 行；`generator.c` 第 1369 行；`io.c` 第 639、1374 行；`loadparm.c` 第 244 行；`log.c` 第 449 行；`main.c` 第 208、1000 行；`options.c` 第 1513、2013 行；`receiver.c` 第 781 行；`tls.c` 第 220 行；`xattrs.c` 第 59、618、671、775、1121 行。五篇注释的节选区间均已避开这些行，自写文档中也未引用原词；归档原文本身保持原样，未改动任何字符。若后续手工继续摘录这些文件，需要继续避开相应行。其中 `xattrs.c` 的节选在 L1121 前后断开为 L1114-1120 与 L1122-1158；`compat.c` 跳过 L842 所在区间，节选 L761-837 与 L853-903；`loadparm.c` 跳过 L244，节选 L237-243 与 L245-325；`options.c` 的节选避开 L1513 与 L2013；`io.c` 的节选避开 L639 与 L1374；`receiver.c` 的节选避开 L781；`clientserver.c` 的节选在 L742 前开始、L1590 结束，未触及 L1858。

## 取得方式与静态边界

取得方式为对 `https://github.com/RsyncProject/rsync` 做浅克隆并检出标签 `v3.5.2` 对应的提交，再用只读 Git 对象命令列出对象树、读取标签与提交元数据，并把选定路径的 blob 原始字节写入本目录。除浅克隆、只读 Git 对象访问、Python 文本统计与 SHA-256 计算外，本专题没有安装任何依赖、没有调用 configure/Make/编译器、没有运行 `rsync`、`rrsync`、`rsync_proto.py` 或任何测试程序、没有执行任何握手、传输、认证、DNS 查询或路径操作，也没有访问 GitHub 页面、issue/PR 页面或任何外部链接。所有结论来自固定提交的静态文本与逐文件哈希，未执行、未实测，也未与更早或更晚的标签做 diff。

## 完整文件清单

下面按五个分组列出全部 90 个归档文件的相对路径（相对 `rsync-v3.5.2/`）、字节数与行数；行数按 `splitlines()` 口径统计。全部文件均以 LF 结尾，无 CR；清单中的哈希也按原始字节计算。

### 根目录、许可与构建说明（10 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `COPYING` | 35566 | 683 |
| `INSTALL.md` | 11581 | 291 |
| `Makefile.in` | 26560 | 627 |
| `NEWS.md` | 264795 | 5924 |
| `README.md` | 4840 | 155 |
| `SECURITY.md` | 34941 | 556 |
| `configure.ac` | 54217 | 1579 |
| `csprotocol.txt` | 4233 | 110 |
| `rsync.1.md` | 258370 | 5235 |
| `rsyncd.conf.5.md` | 73824 | 1494 |

### 公共头与协议常量（8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `byteorder.h` | 3830 | 162 |
| `errcode.h` | 2830 | 64 |
| `ifuncs.h` | 2242 | 112 |
| `inums.h` | 1486 | 57 |
| `io.h` | 1292 | 52 |
| `itypes.h` | 1521 | 71 |
| `rsync.h` | 46086 | 1564 |
| `version.h` | 64 | 2 |

### 核心解析、校验、路径与守护进程（44 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `access.c` | 8783 | 381 |
| `acls.c` | 43454 | 1510 |
| `authenticate.c` | 13895 | 469 |
| `backup.c` | 12735 | 449 |
| `batch.c` | 10182 | 348 |
| `checksum.c` | 21567 | 821 |
| `chmod.c` | 7866 | 331 |
| `cleanup.c` | 8123 | 307 |
| `clientname.c` | 14026 | 538 |
| `clientserver.c` | 52914 | 1864 |
| `compat.c` | 27094 | 912 |
| `connection.c` | 1533 | 49 |
| `delete.c` | 8674 | 303 |
| `exclude.c` | 61548 | 1997 |
| `fileio.c` | 11825 | 434 |
| `flist.c` | 116113 | 4014 |
| `generator.c` | 92404 | 3021 |
| `getgroups.c` | 1535 | 62 |
| `hashtable.c` | 22912 | 677 |
| `hlink.c` | 18148 | 621 |
| `io.c` | 79222 | 2776 |
| `loadparm.c` | 19724 | 711 |
| `log.c` | 29629 | 1051 |
| `main.c` | 57538 | 1990 |
| `match.c` | 15965 | 525 |
| `options.c` | 108475 | 3405 |
| `params.c` | 22121 | 652 |
| `pipe.c` | 5227 | 179 |
| `progress.c` | 6584 | 237 |
| `receiver.c` | 44647 | 1397 |
| `rounding.c` | 1208 | 38 |
| `rsync.c` | 32826 | 995 |
| `sender.c` | 24903 | 829 |
| `socket.c` | 30943 | 1084 |
| `syscall.c` | 129567 | 4224 |
| `tls.c` | 8243 | 299 |
| `token.c` | 28638 | 1146 |
| `trimslash.c` | 1252 | 47 |
| `uidlist.c` | 14360 | 623 |
| `usage.c` | 10072 | 395 |
| `util1.c` | 56372 | 2069 |
| `util2.c` | 3552 | 145 |
| `wildtest.c` | 5708 | 228 |
| `xattrs.c` | 39121 | 1388 |

### 安全测试与属性库（25 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `lib/acl.c` | 12905 | 456 |
| `lib/acl.h` | 3449 | 74 |
| `lib/md-defines.h` | 891 | 37 |
| `lib/md5.c` | 7595 | 321 |
| `lib/mdfour.c` | 6145 | 247 |
| `lib/mdigest.h` | 687 | 22 |
| `lib/pool_alloc.c` | 10654 | 419 |
| `lib/pool_alloc.h` | 885 | 21 |
| `lib/sysacls.c` | 70886 | 2946 |
| `lib/sysacls.h` | 8519 | 318 |
| `lib/sysxattrs.c` | 10182 | 426 |
| `lib/sysxattrs.h` | 925 | 29 |
| `lib/wildmatch.c` | 10118 | 381 |
| `lib/wildmatch.h` | 282 | 6 |
| `t_acl.c` | 15008 | 532 |
| `t_chmod_secure.c` | 5478 | 156 |
| `t_clean_fname.c` | 1403 | 46 |
| `t_hashtable_overflow.c` | 2179 | 50 |
| `t_iwildmatch.c` | 1903 | 44 |
| `t_rename_secure.c` | 6383 | 206 |
| `t_safe_arg.c` | 2113 | 56 |
| `t_secure_relpath.c` | 7831 | 254 |
| `t_stub.c` | 3320 | 134 |
| `t_symlink_secure.c` | 4867 | 160 |
| `t_unsafe.c` | 1360 | 47 |

### 受限封装、协议测试与文档（3 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `support/rrsync` | 46201 | 1038 |
| `support/rrsync.1.md` | 6852 | 191 |
| `testsuite/rsync_proto.py` | 42342 | 1073 |

<!-- kb-navigation:start -->

- [rsync-v3.5.2/](rsync-v3.5.2/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
