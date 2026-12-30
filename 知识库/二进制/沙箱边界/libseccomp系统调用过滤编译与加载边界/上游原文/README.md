# libseccomp 上游原文说明（v2.6.2，固定提交归档）

本页记录 libseccomp 专题所归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行 libseccomp、autotools、gperf、cython、strace 或任何依赖，未运行任何过滤器加载、规则添加、BPF 生成、模拟或测试，全部结论未执行、未实测。行号均为相对归档根目录 `libseccomp-v2.6.2` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/seccomp/libseccomp>
- 固定标签：`v2.6.2`（annotated tag 对象 `3a988efc60b8edf266c343e0ce1c487741430448`，标签者 `Tom Hromatka (Oracle) <tom.hromatka@gmail.com>`，标签时间戳 `1795205069 -0700` 即 `2026-11-20T20:04:29Z`，标签消息为 `version 2.6.2`，对象中含 `-----BEGIN PGP SIGNATURE-----` 签名块，签名未验证）
- 解引用提交：`72d90906ebcc6a2706868d58404e10a3086ed142`
- 提交树：`4949d2601aa416ee38d5279f7e9e00bcc24705e9`；父提交：`b0873c4d30c99ec955847126db8db9184e74799a`
- 作者与提交者：`Tom Hromatka (Oracle) <tom.hromatka@gmail.com>`；作者时间 `1795202669 -0700`（`2026-11-20T19:24:29Z`），提交时间 `1795202961 -0700`（`2026-11-20T19:29:21Z`）
- 提交主题：`doc: CHANGELOG update for release v2.6.2`；正文含 `Signed-off-by: Tom Hromatka (Oracle) <tom.hromatka@gmail.com>` 与 `(cherry picked from commit eb588ebdb9f4a8d418cef7c6d72048d5c3563ac9)`；`git log -1 --format='%G?'` 返回 `N`，commit 对象未见签名
- 取得与归档日期：2026-12-30；取得方式为在工作目录外浅克隆并核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：`configure.ac` L22 为 `AC_INIT([libseccomp], [2.6.2])`；`CHANGELOG` L5 为 `* Version 2.6.2 - November 20, 2026`；`include/seccomp.h.in` L42-44 的 `SCMP_VER_MAJOR`、`SCMP_VER_MINOR`、`SCMP_VER_MICRO` 是 `@VERSION_MAJOR@` 等 autoconf 占位符，由 `configure.ac` L86-91 拆分出的同名变量替换；`libseccomp.pc.in` L30 的 `Version: @PACKAGE_VERSION@` 同样是占位符
- 完整哈希与字节统计：归档 90 个文件、807,698 字节、24,878 行；单文件最大 `src/syscalls.csv`（122,709 字节、509 行）

## 二、许可与项目声明

- `LICENSE`（24,428 字节、456 行）：GNU Lesser General Public License 全文；L1 为 `GNU LESSER GENERAL PUBLIC LICENSE`，L2 为 `Version 2.1, February 1999`，据此确认许可为 LGPL-2.1；L9-L11 说明这是 Lesser GPL 的第一个发布版本并作为 GNU Library Public License 第 2 版的后继者；归档保留原始字节与末尾换行
- `README.md`（5,928 字节、146 行）：L10-14 说明项目定位，L27-53 列出 23 个支持架构，L65-83 说明发布包签名验证与两个授权 GPG 指纹，L85-98 说明构建，L100-120 说明 `make check` 与 live 测试
- `CREDITS`（3,397 字节、90 行）与 `CONTRIBUTING.md`（5,130 字节、120 行）：贡献者名单与贡献指南；`SECURITY.md`（2,346 字节、46 行）：L16-23 说明私下报告渠道与最多 90 天的处理窗口，L39-46 列出公开披露邮件列表
- `src/python/seccomp.pyx` L9-20、`src/python/libseccomp.pxd` L9-20、`src/python/setup.py` L10-22 与 `tools/scmp_app_inspector` L13-22 等文件头部均带 LGPL 2.1 声明片段；`src/python/setup.py` L38 的 `license = "LGPLv2.1"` 与根许可一致
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实 LGPL-2.1 的义务

## 三、全树统计与选取范围

- 固定提交对象树共 **347** 个条目，全部为 blob 文件（`100644` 271 个、`100755` 76 个），0 个 gitlink、0 个符号链接；blob 总字节 **1,219,705**，可解码文本 `splitlines()` 总行数 **39,929**
- 全树属性：空文件 0 个；含 CR 0 个；非合法 UTF-8 0 个；合法 UTF-8 文本中无末尾换行 0 个；大小不小于 5,000,000 字节 0 个；全树最大文件 `src/syscalls.csv`（122,709 字节、509 行）
- 合规候选（非空、无 CR、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **347** 个；本专题归档 **90** 个，未选合规候选 **257** 个；未选条目合计 257 个，其中非合规条目 0 个
- 全树含禁用字面量的文件 4 个、6 行（`src/arch-gperf-generate` 第 33、34 行；`src/db.c` 第 1715、2431 行；`src/syscalls.perf.template` 第 33 行；`src/system.h` 第 42 行）；路径含禁用字面量的条目 0 个，未选取
- 未选条目按顶层分布：`(根目录)` 2 个（`.gitignore`、`.mailmap`）；`.github` 4 个；`doc` 20 个；`include` 1 个；`m4` 1 个；`src` 29 个；`tests` 199 个；`tools` 1 个。全树按顶层分布：`.github` 4 个；`(根目录)` 12 个；`doc` 40 个；`include` 4 个；`m4` 1 个；`src` 67 个；`tests` 207 个；`tools` 12 个
- 选取原则：以“许可与版本元数据、官方文档与手册页、公共 API 头、核心 API 与系统调用表、规则数据库与 BPF/PFC 生成、架构 syscall 表、Python 绑定、命令行工具与 BPF 反汇编模拟、测试框架与代表性用例”为主线，共选 90 个文件；`tests/` 绝大多数用例、`.github/` 工作流、`m4/` 宏、`src/` 中未归档的架构定义与生成脚本未归档，测试与 CI 行为未核对
- `text_lines` 仅统计 strict UTF-8 可解码 blob 的 `splitlines()` 行数并按条目累加

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录许可、版本与构建声明 | 10 | 62,585 | 1,435 |
| 官方文档、管理流程与手册页 | 20 | 89,576 | 2,616 |
| 公共 API 头文件与导出声明 | 3 | 81,352 | 3,363 |
| 核心 API、架构解析与系统调用表 | 16 | 243,240 | 5,326 |
| 规则数据库与 BPF/PFC 生成 | 6 | 163,974 | 6,129 |
| 架构 syscall 表与 ABI 定义 | 12 | 16,134 | 529 |
| Python 绑定与封装 | 4 | 49,765 | 1,403 |
| 命令行工具与 BPF 反汇编/模拟 | 11 | 45,814 | 1,923 |
| 测试框架、入口与代表性用例 | 8 | 55,258 | 2,154 |
| 合计 | 90 | 807,698 | 24,878 |

单文件最大为 `src/syscalls.csv`（122,709 字节、509 行）；全部 90 个文件均在 5 MB 以内。

## 五、90 个归档文件清单

### 5.1 根目录许可、版本与构建声明

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `LICENSE` | 24,428 | 456 |
| `README.md` | 5,928 | 146 |
| `CHANGELOG` | 12,668 | 264 |
| `CREDITS` | 3,397 | 90 |
| `CONTRIBUTING.md` | 5,130 | 120 |
| `SECURITY.md` | 2,346 | 46 |
| `configure.ac` | 4,314 | 167 |
| `Makefile.am` | 2,637 | 91 |
| `autogen.sh` | 723 | 23 |
| `libseccomp.pc.in` | 1,014 | 32 |

### 5.2 官方文档、管理流程与手册页

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `doc/Makefile.am` | 1,935 | 57 |
| `doc/admin/MAINTAINER_PROCESS.md` | 4,634 | 98 |
| `doc/admin/RELEASE_PROCESS.md` | 2,897 | 103 |
| `doc/man/man1/scmp_sys_resolver.1` | 2,871 | 62 |
| `doc/man/man3/seccomp_api_get.3` | 3,725 | 114 |
| `doc/man/man3/seccomp_api_set.3` | 27 | 1 |
| `doc/man/man3/seccomp_arch_add.3` | 5,567 | 167 |
| `doc/man/man3/seccomp_attr_set.3` | 6,648 | 208 |
| `doc/man/man3/seccomp_export_bpf.3` | 4,920 | 150 |
| `doc/man/man3/seccomp_init.3` | 5,736 | 166 |
| `doc/man/man3/seccomp_load.3` | 4,110 | 117 |
| `doc/man/man3/seccomp_merge.3` | 4,149 | 136 |
| `doc/man/man3/seccomp_notify_alloc.3` | 4,801 | 114 |
| `doc/man/man3/seccomp_precompute.3` | 3,520 | 103 |
| `doc/man/man3/seccomp_release.3` | 2,685 | 77 |
| `doc/man/man3/seccomp_rule_add.3` | 14,594 | 460 |
| `doc/man/man3/seccomp_syscall_priority.3` | 4,131 | 126 |
| `doc/man/man3/seccomp_syscall_resolve_name.3` | 4,823 | 133 |
| `doc/man/man3/seccomp_transaction_start.3` | 4,867 | 137 |
| `doc/man/man3/seccomp_version.3` | 2,936 | 87 |

### 5.3 公共 API 头文件与导出声明

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `include/seccomp.h.in` | 27,957 | 906 |
| `include/seccomp-syscalls.h` | 52,710 | 2,438 |
| `include/Makefile.am` | 685 | 19 |

### 5.4 核心 API、架构解析与系统调用表

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/api.c` | 23,905 | 845 |
| `src/syscalls.c` | 15,193 | 551 |
| `src/syscalls.h` | 2,663 | 108 |
| `src/syscalls.csv` | 122,709 | 509 |
| `src/syscalls.s390.csv` | 6,342 | 441 |
| `src/arch.c` | 13,639 | 479 |
| `src/arch.h` | 4,276 | 139 |
| `src/arch-syscall-dump.c` | 3,993 | 175 |
| `src/hash.c` | 1,414 | 84 |
| `src/hash.h` | 209 | 16 |
| `src/helper.c` | 2,020 | 68 |
| `src/helper.h` | 898 | 28 |
| `src/system.c` | 15,502 | 575 |
| `src/system.h` | 6,635 | 218 |
| `src/Makefile.am` | 2,440 | 80 |
| `src/arch-syscall-validate` | 21,402 | 1,010 |

### 5.5 规则数据库与 BPF/PFC 生成

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/db.c` | 74,502 | 2,791 |
| `src/db.h` | 6,070 | 228 |
| `src/gen_bpf.c` | 68,850 | 2,523 |
| `src/gen_bpf.h` | 1,232 | 43 |
| `src/gen_pfc.c` | 12,431 | 515 |
| `src/gen_pfc.h` | 889 | 29 |

### 5.6 架构 syscall 表与 ABI 定义

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/arch-x86.c` | 1,622 | 53 |
| `src/arch-x86.h` | 840 | 29 |
| `src/arch-x86_64.c` | 1,322 | 43 |
| `src/arch-x86_64.h` | 852 | 29 |
| `src/arch-x32.c` | 2,683 | 88 |
| `src/arch-x32.h` | 892 | 31 |
| `src/arch-aarch64.c` | 1,350 | 43 |
| `src/arch-aarch64.h` | 874 | 29 |
| `src/arch-arm.c` | 2,967 | 97 |
| `src/arch-arm.h` | 840 | 29 |
| `src/arch-riscv64.c` | 1,184 | 36 |
| `src/arch-riscv64.h` | 708 | 22 |

### 5.7 Python 绑定与封装

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/python/seccomp.pyx` | 40,607 | 1,123 |
| `src/python/libseccomp.pxd` | 6,013 | 183 |
| `src/python/setup.py` | 1,438 | 45 |
| `src/python/Makefile.am` | 1,707 | 52 |

### 5.8 命令行工具与 BPF 反汇编/模拟

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `tools/scmp_bpf_disasm.c` | 12,819 | 543 |
| `tools/scmp_bpf_sim.c` | 9,105 | 379 |
| `tools/scmp_sys_resolver.c` | 2,267 | 96 |
| `tools/scmp_arch_detect.c` | 2,928 | 145 |
| `tools/scmp_api_level.c` | 966 | 39 |
| `tools/util.c` | 4,207 | 162 |
| `tools/util.h` | 2,882 | 101 |
| `tools/bpf.h` | 3,343 | 131 |
| `tools/Makefile.am` | 1,256 | 41 |
| `tools/scmp_app_inspector` | 2,401 | 103 |
| `tools/check-syntax` | 3,640 | 183 |

### 5.9 测试框架、入口与代表性用例

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `tests/Makefile.am` | 6,764 | 260 |
| `tests/util.c` | 5,935 | 253 |
| `tests/util.h` | 1,175 | 42 |
| `tests/util.py` | 3,048 | 109 |
| `tests/miniseq.c` | 1,406 | 58 |
| `tests/regression` | 32,286 | 1,223 |
| `tests/60-sim-precompute.c` | 1,553 | 68 |
| `tests/61-sim-transactions.c` | 3,091 | 141 |

以上路径均相对 `上游原文/libseccomp-v2.6.2/`，文件按固定提交对象原始字节写入，未转码、未补换行、未改动任何字符。

## 六、SHA-256 清单与校验

- `SHA256SUMS.txt` 共 90 行、9,362 字节；每行由 64 位小写十六进制 SHA-256、两个空格与相对 `上游原文/` 的路径（以 `libseccomp-v2.6.2/` 开头）组成，按路径码点排序；UTF-8 无 BOM、LF 换行、有末尾换行；不包含 `上游原文/README.md` 与 `SHA256SUMS.txt` 自身
- 自身 SHA-256：`fa368f91c2ddd2bdd58eda0d3a601e1f8697569ab5a495c3f6d17b57d25001f4`
- 首行：`1813ee302fdf9bea5b212eb5cfd0464bd99b04dcc620657841de530f8303a9e3  libseccomp-v2.6.2/CHANGELOG`
- 末行：`582eb0687ae8da7e81015195d17d80ac6a3b8973c0286b194ec69ef0da519467  libseccomp-v2.6.2/tools/util.h`
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行的文件 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `src/db.c`：第 1715、2431 行
- `src/system.h`：第 42 行

以上 2 个文件共 3 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[libseccomp系统调用过滤编译与加载边界.md](../../../../参考资料/来源说明/红队与对抗/libseccomp系统调用过滤编译与加载边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问 GitHub 页面、安全公告或任何外部签名验证服务

<!-- kb-navigation:start -->

- [libseccomp-v2.6.2/](libseccomp-v2.6.2/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
