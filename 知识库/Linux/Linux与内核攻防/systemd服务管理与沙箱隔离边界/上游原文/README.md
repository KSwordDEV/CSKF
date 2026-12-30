# systemd 服务管理与沙箱隔离边界 上游原文说明（v263，固定提交归档）

本页记录 systemd 服务管理与沙箱隔离边界 专题归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行任何被分析组件、依赖、构建工具或测试，全部结论未执行、未实测。行号均为相对归档根目录 `systemd-v263` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/systemd/systemd>
- 固定标签：`v263`（该标签是 annotated tag，标签对象 `c01fc432079fd11d80c7bc1f942dcb833db37fbb`，tagger 为 `Luca Boccassi <luca.boccassi@gmail.com>`，标签消息首行为 `systemd v263`，含 PGP 签名块（仅登记存在，签名未验证）。）
- 解引用提交：`43cffb16c8aa4da3a4511c8636e3ec925fab15c3`
- 提交树：`834c16b6e88742131679d46bd097d1355289c123`；父提交：`208e6c7bc0625c62099b56ce2699e2933cc926db`
- 作者与提交者：作者 `Luca Boccassi <luca.boccassi@gmail.com>`（2026-12-17T09:56:12Z，UTC 2026-12-17T09:56:12Z）；提交者 `Luca Boccassi <luca.boccassi@gmail.com>`（2026-12-17T14:42:37Z，UTC 2026-12-17T14:42:37Z）
- 提交主题：`Finalize meson.version for v263`；正文：空；commit 对象不含签名头
- 取得与归档日期：2026-12-30；取得方式为在会话工作目录浅克隆固定标签并用只读 Git 命令核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：meson.version 第 1 行仅一行 263；meson.build 第 3-4 行 project 调用以 files(meson.version) 引用版本文件
- 归档体量：90 个文件、6,970,303 字节、161,811 行；单文件最大 `NEWS`（1,349,493 字节、24,729 行）

## 二、许可与项目声明

- `LICENSE.GPL2`（17,977 字节、339 行）
- `LICENSE.LGPL2.1`（26,518 字节、511 行）
- LICENSE.LGPL2.1 为 26,518 字节、511 行；LICENSE.GPL2 为 17,977 字节、339 行；meson.build 第 1 行标注 SPDX LGPL-2.1-or-later，部分组件使用 GPL-2.0-or-later
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实相应许可的保留与署名义务。

## 三、全树统计与选取范围

- 固定提交对象树共 **8,037** 个条目（blob 8,037 个，gitlink 0 个，符号链接 96 个）；blob 总字节 **112,970,967**，合法 UTF-8 文本按 `splitlines()` 计 **2,582,634** 行
- 全树属性：空文件 43 个；含 CR 74 个；非合法 UTF-8 170 个；非空且无末尾换行 364 个（含非 UTF-8 原始字节）；含 BOM 0 个；大小不低于 5,000,000 字节 1 个；路径含禁用字面量 1 个
- 合规候选（非空、无 CR、无 BOM、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **7,819** 个；本专题归档 **90** 个，未选合规候选 **7,729** 个；未选条目合计 **7,947** 个（含 218 个非合规条目）
- 归档体量：90 个文件、6,970,303 字节、161,811 行；归档中无末尾换行文件 0 个；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB
- 全树含禁用字面量的文件 819 个、3,546 行；归档内含禁用字面量的文件 18 个、38 行，逐行登记见第七节
- 选取原则：以版本与许可元数据、构建与配置文本、核心机制源码、协议/格式解析、策略与运行时边界为主线精选 90 个文件；测试夹具、CI、未涉及的平台分支与生成脚本未归档，未逐项核对其行为

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 1. 版本许可与构建元数据 | 8 | 1,605,589 | 30,418 |
| 2. 核心管理器与单元生命周期 | 12 | 1,552,240 | 40,359 |
| 3. 事务作业与单元接口 | 7 | 252,631 | 6,468 |
| 4. 执行凭据与命名空间 | 12 | 1,134,882 | 27,774 |
| 5. 共享沙箱与限制工具 | 12 | 431,213 | 10,233 |
| 6. 基础路径命名空间与用户权限 | 12 | 347,443 | 9,156 |
| 7. 单元命名能力与进程控制 | 10 | 195,696 | 5,941 |
| 8. D-Bus策略与消息边界 | 8 | 550,990 | 16,155 |
| 9. 手册单元样例与凭据工具 | 9 | 899,619 | 15,307 |
| 合计 | 90 | 6,970,303 | 161,811 |

## 五、90 个归档文件清单

### 5.1 版本许可与构建元数据

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `LICENSE.LGPL2.1` | 26,518 | 511 |
| `LICENSE.GPL2` | 17,977 | 339 |
| `README` | 24,717 | 511 |
| `README.md` | 4,166 | 44 |
| `NEWS` | 1,349,493 | 24,729 |
| `meson.version` | 4 | 1 |
| `meson.build` | 145,298 | 3,646 |
| `meson_options.txt` | 37,416 | 637 |

### 5.2 核心管理器与单元生命周期

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/core/main.c` | 184,668 | 4,111 |
| `src/core/manager.c` | 216,038 | 5,689 |
| `src/core/manager.h` | 31,676 | 790 |
| `src/core/unit.c` | 272,664 | 7,497 |
| `src/core/unit.h` | 56,714 | 1,294 |
| `src/core/load-fragment.c` | 247,816 | 7,012 |
| `src/core/load-fragment.h` | 9,638 | 183 |
| `src/core/service.c` | 284,094 | 6,811 |
| `src/core/service.h` | 12,812 | 345 |
| `src/core/socket.c` | 136,594 | 3,825 |
| `src/core/socket.h` | 5,867 | 223 |
| `src/core/mount.c` | 93,659 | 2,579 |

### 5.3 事务作业与单元接口

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/core/transaction.c` | 58,671 | 1,409 |
| `src/core/transaction.h` | 2,045 | 55 |
| `src/core/job.c` | 66,832 | 1,810 |
| `src/core/job.h` | 7,851 | 227 |
| `src/core/kill.c` | 1,957 | 61 |
| `src/core/kill.h` | 1,307 | 51 |
| `src/core/dbus-unit.c` | 113,968 | 2,855 |

### 5.4 执行凭据与命名空间

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/core/execute.c` | 123,488 | 3,452 |
| `src/core/execute.h` | 30,255 | 742 |
| `src/core/exec-invoke.c` | 337,328 | 7,757 |
| `src/core/exec-invoke.h` | 361 | 12 |
| `src/core/exec-credential.c` | 51,852 | 1,396 |
| `src/core/exec-credential.h` | 2,270 | 66 |
| `src/core/namespace.c` | 177,002 | 4,271 |
| `src/core/namespace.h` | 10,512 | 340 |
| `src/core/dbus-execute.c` | 198,343 | 4,428 |
| `src/core/dbus-execute.h` | 3,825 | 90 |
| `src/core/cgroup.c` | 180,378 | 4,710 |
| `src/core/cgroup.h` | 19,268 | 510 |

### 5.5 共享沙箱与限制工具

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/shared/seccomp-util.c` | 111,155 | 2,885 |
| `src/shared/seccomp-util.h` | 6,647 | 191 |
| `src/shared/bpf-util.c` | 9,639 | 221 |
| `src/shared/bpf-util.h` | 5,066 | 114 |
| `src/shared/condition.c` | 66,205 | 1,699 |
| `src/shared/condition.h` | 4,078 | 116 |
| `src/shared/creds-util.c` | 92,292 | 2,008 |
| `src/shared/creds-util.h` | 17,177 | 252 |
| `src/shared/exit-status.c` | 9,846 | 178 |
| `src/shared/exit-status.h` | 3,600 | 111 |
| `src/shared/mount-util.c` | 97,632 | 2,280 |
| `src/shared/mount-util.h` | 7,876 | 178 |

### 5.6 基础路径命名空间与用户权限

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/basic/namespace-util.c` | 40,713 | 1,080 |
| `src/basic/namespace-util.h` | 3,999 | 116 |
| `src/basic/mountpoint-util.c` | 28,053 | 726 |
| `src/basic/mountpoint-util.h` | 4,151 | 92 |
| `src/basic/fs-util.c` | 68,251 | 1,748 |
| `src/basic/fs-util.h` | 7,916 | 169 |
| `src/basic/path-util.c` | 46,560 | 1,519 |
| `src/basic/path-util.h` | 7,932 | 193 |
| `src/basic/chase.c` | 71,022 | 1,636 |
| `src/basic/chase.h` | 7,187 | 82 |
| `src/basic/user-util.c` | 53,591 | 1,590 |
| `src/basic/user-util.h` | 8,068 | 205 |

### 5.7 单元命名能力与进程控制

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/basic/unit-name.c` | 29,387 | 1,045 |
| `src/basic/unit-name.h` | 3,190 | 77 |
| `src/basic/capability-util.c` | 21,123 | 624 |
| `src/basic/capability-util.h` | 3,843 | 104 |
| `src/basic/uid-range.c` | 19,922 | 620 |
| `src/basic/uid-range.h` | 2,870 | 72 |
| `src/basic/process-util.c` | 85,338 | 2,538 |
| `src/basic/process-util.h` | 11,799 | 266 |
| `src/basic/signal-util.c` | 14,008 | 491 |
| `src/basic/signal-util.h` | 4,216 | 104 |

### 5.8 D-Bus策略与消息边界

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/libsystemd/sd-bus/sd-bus.c` | 141,698 | 4,514 |
| `src/libsystemd/sd-bus/bus-message.c` | 141,095 | 4,737 |
| `src/libsystemd/sd-bus/bus-socket.c` | 52,380 | 1,548 |
| `src/libsystemd/sd-bus/bus-convenience.c` | 26,696 | 811 |
| `src/shared/bus-polkit.c` | 35,642 | 1,028 |
| `src/shared/bus-polkit.h` | 3,491 | 50 |
| `src/shared/bus-unit-util.c` | 147,652 | 3,407 |
| `src/shared/bus-unit-util.h` | 2,336 | 60 |

### 5.9 手册单元样例与凭据工具

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `man/systemd.exec.xml` | 358,412 | 5,497 |
| `man/systemd.service.xml` | 123,896 | 2,016 |
| `man/systemd.socket.xml` | 62,583 | 1,087 |
| `man/systemd.unit.xml` | 168,154 | 2,900 |
| `man/systemd.resource-control.xml` | 109,186 | 1,885 |
| `units/systemd-journald.service.in` | 2,881 | 71 |
| `units/systemd-networkd.service.in` | 2,756 | 70 |
| `units/systemd-udevd.service.in` | 2,303 | 62 |
| `src/creds/creds.c` | 69,448 | 1,719 |

## 六、SHA-256 清单与校验

- 清单路径：`上游原文/SHA256SUMS.txt`；共 90 行、9,112 字节；自身 SHA-256 为 `a08c6fa24e423fcc722380c434202bbc8fe4a5180e7a72612756ed816309674f`
- 首行：`ac4985facb553559981f507982444d779115e3e3a4c8b7847ae956198490c1b3  systemd-v263/LICENSE.GPL2`
- 末行：`c0c87da8701d5fa982102bc89c718ec5b3d2cc9ae430fbe2bdbca4b453d99a5d  systemd-v263/units/systemd-udevd.service.in`
- 格式与排序：每行以两个空格分隔 64 位小写十六进制 SHA-256 与 `tagdir/相对路径`，按路径码点排序；不包含 `上游原文/README.md` 与清单自身
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行列 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `README`：第 87 行
- `man/systemd.exec.xml`：第 4、103、3851 行
- `man/systemd.resource-control.xml`：第 4、175 行
- `man/systemd.service.xml`：第 4 行
- `man/systemd.socket.xml`：第 4 行
- `man/systemd.unit.xml`：第 7、2510、2558、2586、2620 行
- `meson.build`：第 721、731、1078、3230、3394、3464 行
- `src/basic/process-util.c`：第 1940 行
- `src/core/cgroup.c`：第 1242、3817 行
- `src/core/exec-credential.c`：第 1116 行
- `src/core/execute.c`：第 1147 行
- `src/core/job.c`：第 1551 行
- `src/core/manager.c`：第 1134 行
- `src/core/namespace.c`：第 1440、1639、4037 行
- `src/core/service.c`：第 292、800、1643、1673、3436 行
- `src/shared/condition.c`：第 1019 行
- `src/shared/mount-util.c`：第 92、2039 行
- `src/shared/seccomp-util.c`：第 1412 行

以上 18 个文件共 38 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[systemd服务管理与沙箱隔离边界](../../../../参考资料/来源说明/红队与对抗/systemd服务管理与沙箱隔离边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问任何外部公告或签名验证服务。

<!-- kb-navigation:start -->

- [systemd-v263/](systemd-v263/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
