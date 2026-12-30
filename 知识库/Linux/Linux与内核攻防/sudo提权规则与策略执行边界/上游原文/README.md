# sudo 提权规则与策略执行边界 上游原文说明（v1.9.17p2，固定提交归档）

本页记录 sudo 提权规则与策略执行边界 专题归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行任何被分析组件、依赖、构建工具或测试，全部结论未执行、未实测。行号均为相对归档根目录 `sudo-v1.9.17p2` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/sudo-project/sudo>
- 固定标签：`v1.9.17p2`（该标签是 lightweight commit tag（`git cat-file -t v1.9.17p2` 返回 `commit` 而非 `tag`），没有独立标签对象、tagger、标签时间与标签消息；`v1.9.17p2^{commit}` 直接指向提交。）
- 解引用提交：`d1b48c651cec19fe37d1f0d3299d2283fb0f88e4`
- 提交树：`dd1a142e396de19b316d773358d1e95567f3630a`；父提交：`a377770c6d26e0133fc6e6f893c8386fd7dd54d6`、`aa2498e46f1b4d6b1e13bde4e56b1aaa8d0d848e`
- 作者与提交者：作者 `Todd C. Miller <Todd.Miller@sudo.ws>`（2025-07-24T20:22:10-06:00，UTC 2025-07-25T02:22:10Z）；提交者 `Todd C. Miller <Todd.Miller@sudo.ws>`（2025-07-24T20:22:10-06:00，UTC 2025-07-25T02:22:10Z）
- 提交主题：`Merge sudo 1.9.17p2 from branch 'main' into sudo-1.9`；正文：空；commit 对象不含签名头
- 取得与归档日期：2026-12-30；取得方式为在会话工作目录浅克隆固定标签并用只读 Git 命令核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：`configure.ac` L21 为 `AC_INIT([sudo], [1.9.17p2], [https://bugzilla.sudo.ws/], [sudo])`，标签 `v1.9.17p2` 为 lightweight commit tag，直接指向提交 `d1b48c651cec19fe37d1f0d3299d2283fb0f88e4`
- 归档体量：90 个文件、2,538,663 字节、84,254 行；单文件最大 `plugins/sudoers/toke.c`（241,075 字节、6,354 行）

## 二、许可与项目声明

- `LICENSE.md`（18,733 字节、351 行）
- `LICENSE.md` 18,733 字节、351 行，为 ISC 风格许可声明（保留版权与许可声明、按原样提供）；`configure.ac` 等文件首部标注 SPDX `ISC`
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实相应许可的保留与署名义务。

## 三、全树统计与选取范围

- 固定提交对象树共 **1,363** 个条目（blob 1,363 个，gitlink 0 个，符号链接 0 个）；blob 总字节 **20,617,380**，合法 UTF-8 文本按 `splitlines()` 计 **553,243** 行
- 全树属性：空文件 47 个；含 CR 87 个；非合法 UTF-8 76 个；非空且无末尾换行 88 个（含非 UTF-8 原始字节）；含 BOM 0 个；大小不低于 5,000,000 字节 0 个；路径含禁用字面量 0 个
- 合规候选（非空、无 CR、无 BOM、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **1,229** 个；本专题归档 **90** 个，未选合规候选 **1,139** 个；未选条目合计 **1,273** 个（含 134 个非合规条目）
- 归档体量：90 个文件、2,538,663 字节、84,254 行；归档中无末尾换行文件 0 个；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB
- 全树含禁用字面量的文件 34 个、144 行；归档内含禁用字面量的文件 13 个、36 行，逐行登记见第七节
- 选取原则：以版本与许可元数据、构建与配置文本、核心机制源码、协议/格式解析、策略与运行时边界为主线精选 90 个文件；测试夹具、CI、未涉及的平台分支与生成脚本未归档，未逐项核对其行为

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 1. 版本许可与构建元数据 | 9 | 496,954 | 13,528 |
| 2. sudoers 词法与文法解析 | 11 | 464,643 | 14,264 |
| 3. 默认值策略数据与手册 | 9 | 419,780 | 16,268 |
| 4. 匹配摘要与命令路径解析 | 10 | 80,070 | 2,750 |
| 5. 认证环境与用户凭据 | 10 | 153,861 | 5,448 |
| 6. 时间戳检查与审计接口 | 8 | 94,197 | 3,246 |
| 7. 日志I/O与日志服务器 | 13 | 401,220 | 14,158 |
| 8. 执行前端与插件加载 | 10 | 179,046 | 6,183 |
| 9. 执行后端隔离与拦截 | 10 | 248,892 | 8,409 |
| 合计 | 90 | 2,538,663 | 84,254 |

## 五、90 个归档文件清单

### 5.1 版本许可与构建元数据

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `LICENSE.md` | 18,733 | 351 |
| `README.md` | 3,806 | 105 |
| `INSTALL.md` | 49,287 | 1,100 |
| `NEWS` | 196,503 | 4,702 |
| `docs/SECURITY.md` | 2,338 | 43 |
| `docs/CONTRIBUTING.md` | 3,582 | 88 |
| `configure.ac` | 158,338 | 4,972 |
| `Makefile.in` | 15,178 | 459 |
| `config.h.in` | 49,189 | 1,708 |

### 5.2 sudoers 词法与文法解析

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `plugins/sudoers/gram.y` | 53,843 | 2,131 |
| `plugins/sudoers/gram.h` | 6,840 | 206 |
| `plugins/sudoers/toke.c` | 241,075 | 6,354 |
| `plugins/sudoers/toke_util.c` | 6,769 | 253 |
| `plugins/sudoers/parse.h` | 19,211 | 493 |
| `plugins/sudoers/alias.c` | 10,089 | 382 |
| `plugins/sudoers/lookup.c` | 17,591 | 565 |
| `plugins/sudoers/parse_ldif.c` | 21,932 | 778 |
| `plugins/sudoers/cvtsudoers.c` | 44,925 | 1,552 |
| `plugins/sudoers/cvtsudoers_csv.c` | 20,460 | 758 |
| `plugins/sudoers/cvtsudoers_ldif.c` | 21,908 | 792 |

### 5.3 默认值策略数据与手册

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `plugins/sudoers/defaults.c` | 35,298 | 1,313 |
| `plugins/sudoers/def_data.in` | 13,093 | 508 |
| `plugins/sudoers/sudoers.c` | 45,537 | 1,581 |
| `plugins/sudoers/sudoers_cb.c` | 14,400 | 504 |
| `plugins/sudoers/policy.c` | 44,007 | 1,419 |
| `plugins/sudoers/display.c` | 19,752 | 655 |
| `plugins/sudoers/fmtsudoers.c` | 10,774 | 316 |
| `docs/sudoers.man.in` | 193,495 | 8,162 |
| `docs/sudo.man.in` | 43,424 | 1,810 |

### 5.4 匹配摘要与命令路径解析

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `plugins/sudoers/match.c` | 22,437 | 806 |
| `plugins/sudoers/match_command.c` | 27,874 | 937 |
| `plugins/sudoers/match_addr.c` | 5,721 | 209 |
| `plugins/sudoers/match_digest.c` | 4,411 | 147 |
| `plugins/sudoers/filedigest.c` | 2,726 | 91 |
| `plugins/sudoers/digestname.c` | 1,643 | 55 |
| `plugins/sudoers/find_path.c` | 5,217 | 172 |
| `plugins/sudoers/canon_path.c` | 5,654 | 200 |
| `plugins/sudoers/goodpath.c` | 2,228 | 74 |
| `plugins/sudoers/resolve_cmnd.c` | 2,159 | 59 |

### 5.5 认证环境与用户凭据

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `plugins/sudoers/auth/sudo_auth.c` | 15,602 | 557 |
| `plugins/sudoers/auth/API` | 6,074 | 148 |
| `plugins/sudoers/auth/pam.c` | 23,573 | 787 |
| `plugins/sudoers/auth/passwd.c` | 4,724 | 163 |
| `plugins/sudoers/auth/bsdauth.c` | 6,331 | 224 |
| `plugins/sudoers/auth/kerb5.c` | 10,651 | 345 |
| `plugins/sudoers/env.c` | 38,399 | 1,447 |
| `plugins/sudoers/env_pattern.c` | 2,614 | 93 |
| `plugins/sudoers/pwutil.c` | 32,513 | 1,224 |
| `plugins/sudoers/pwutil_impl.c` | 13,380 | 460 |

### 5.6 时间戳检查与审计接口

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `plugins/sudoers/check.c` | 9,869 | 327 |
| `plugins/sudoers/check_aliases.c` | 5,501 | 188 |
| `plugins/sudoers/timestamp.c` | 37,622 | 1,280 |
| `plugins/sudoers/boottime.c` | 4,303 | 167 |
| `plugins/sudoers/starttime.c` | 9,756 | 342 |
| `plugins/sudoers/audit.c` | 13,313 | 488 |
| `plugins/sudoers/linux_audit.c` | 3,245 | 117 |
| `docs/sudoers_timestamp.man.in` | 10,588 | 337 |

### 5.7 日志I/O与日志服务器

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `lib/eventlog/eventlog.c` | 42,109 | 1,473 |
| `lib/eventlog/parse_json.c` | 28,141 | 1,071 |
| `lib/iolog/iolog_filter.c` | 6,327 | 248 |
| `lib/iolog/iolog_path.c` | 3,561 | 130 |
| `lib/iolog/iolog_timing.c` | 7,891 | 273 |
| `lib/iolog/hostcheck.c` | 13,418 | 400 |
| `plugins/sudoers/logging.c` | 32,915 | 1,173 |
| `plugins/sudoers/iolog.c` | 39,595 | 1,388 |
| `plugins/sudoers/log_client.c` | 63,519 | 2,120 |
| `logsrvd/logsrvd.c` | 61,668 | 2,075 |
| `logsrvd/logsrvd_conf.c` | 51,336 | 1,923 |
| `logsrvd/iolog_writer.c` | 26,643 | 942 |
| `docs/sudo.conf.man.in` | 24,097 | 942 |

### 5.8 执行前端与插件加载

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/sudo.c` | 68,115 | 2,262 |
| `src/sudo.h` | 10,474 | 352 |
| `src/parse_args.c` | 26,906 | 882 |
| `src/load_plugins.c` | 14,233 | 488 |
| `src/conversation.c` | 6,702 | 239 |
| `src/env_hooks.c` | 7,158 | 315 |
| `src/hooks.c` | 6,782 | 245 |
| `src/preserve_fds.c` | 6,254 | 216 |
| `src/limits.c` | 19,743 | 714 |
| `src/tgetpass.c` | 12,679 | 470 |

### 5.9 执行后端隔离与拦截

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/exec.c` | 16,666 | 583 |
| `src/exec_monitor.c` | 23,662 | 743 |
| `src/exec_nopty.c` | 25,852 | 820 |
| `src/exec_pty.c` | 47,501 | 1,515 |
| `src/exec_iolog.c` | 17,701 | 612 |
| `src/exec_intercept.c` | 30,684 | 1,109 |
| `src/exec_ptrace.c` | 61,229 | 2,143 |
| `src/sudo_noexec.c` | 7,557 | 251 |
| `src/selinux.c` | 14,565 | 515 |
| `src/apparmor.c` | 3,475 | 118 |

## 六、SHA-256 清单与校验

- 清单路径：`上游原文/SHA256SUMS.txt`；共 90 行、9,345 字节；自身 SHA-256 为 `48d304a745d498b6bb06bed5cc264845ae5797c4ca5ec782866880e561481a89`
- 首行：`f76e6bbeedf1be935aa5826e2d4ec50fdd3cc39e38c5bcd593d413e98181cbe2  sudo-v1.9.17p2/INSTALL.md`
- 末行：`5e3990047dfeabf7bdfd526628f26b11ed1130fa1097d0d8328779492a27ce05  sudo-v1.9.17p2/src/tgetpass.c`
- 格式与排序：每行以两个空格分隔 64 位小写十六进制 SHA-256 与 `tagdir/相对路径`，按路径码点排序；不包含 `上游原文/README.md` 与清单自身
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行列 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `lib/eventlog/eventlog.c`：第 1066 行
- `lib/eventlog/parse_json.c`：第 927 行
- `logsrvd/iolog_writer.c`：第 424、521、791 行
- `logsrvd/logsrvd.c`：第 373、788、1535、1579、1586、1604、1808 行
- `plugins/sudoers/cvtsudoers.c`：第 961 行
- `plugins/sudoers/log_client.c`：第 899、900、901、902、924、925、938、939、940、941、943、1508、2045 行
- `plugins/sudoers/parse_ldif.c`：第 332 行
- `plugins/sudoers/sudoers.c`：第 1203 行
- `plugins/sudoers/toke.c`：第 361、5136 行
- `src/exec_pty.c`：第 1455 行
- `src/load_plugins.c`：第 472 行
- `src/parse_args.c`：第 612 行
- `src/sudo.c`：第 1088、1299、1670 行

以上 13 个文件共 36 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[sudo提权规则与策略执行边界](../../../../参考资料/来源说明/红队与对抗/sudo提权规则与策略执行边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问任何外部公告或签名验证服务。

<!-- kb-navigation:start -->

- [sudo-v1.9.17p2/](sudo-v1.9.17p2/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
