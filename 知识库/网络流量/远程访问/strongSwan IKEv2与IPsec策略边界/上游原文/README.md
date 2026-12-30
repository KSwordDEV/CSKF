# strongSwan 上游原文说明（6.2.0，固定提交归档）

本页记录 strongSwan 专题所归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行 strongSwan、charon、starter、swanctl、libipsec、autoconf/automake、bison/flex 或任何依赖，未运行任何 IKE 协商、内核策略安装、脚本或测试，全部结论未执行、未实测。行号均为相对归档根目录 `strongswan-6.2.0` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/strongswan/strongswan>
- 固定标签：`6.2.0`（annotated tag 对象 `97558d29aaa7c04c2ee185dce25d5c320970cb6b`，标签者 `Andreas Steffen <andreas.steffen@strongswan.org>`，标签时间戳 `1796641971 +0100` 即 `2026-12-07T11:12:51Z`，标签消息为 `release 6.2.0`，对象中含 PGP 签名块，签名未验证）
- 解引用提交：`c9ee45a62acdf39abc0a4a8935d18e67901b8a00`
- 提交树：`55221d818270551e8db6a1aafe2002ffe63418a0`；父提交：`e332f6cdb8c2e77a6dd19ed0c9ec21105d86046e`
- 作者与提交者：`Andreas Steffen <andreas.steffen@strongswan.org>`；作者时间 `1796641949 +0100`（`2026-12-07T11:12:29Z`），提交时间 `1796641949 +0100`（`2026-12-07T11:12:29Z`）
- 提交主题：`Version bump to 6.2.0`；提交正文为空；commit 对象未见签名
- 取得与归档日期：2026-12-30；取得方式为在工作目录外浅克隆并核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：`configure.ac` L23 为 `AC_INIT([strongSwan],[6.2.0])`；`NEWS` L1-L2 为 `strongswan-6.2.0` 段落标题；`README.md` L1 为 `# strongSwan Configuration #`；`Makefile.am` L1 声明 `SUBDIRS = src man conf init testing`
- 完整哈希与字节统计：归档 90 个文件、2,059,815 字节、73,570 行；单文件最大 `NEWS`（195,959 字节、4,553 行）

## 二、许可与项目声明

- `COPYING`（18,092 字节、339 行）：GNU General Public License 第 2 版全文；L1-L2 为 `GNU GENERAL PUBLIC LICENSE` 与 `Version 2, June 1991`，L4-L7 为自由软件基金会版权与“允许逐字复制与分发、不允许修改”的声明；归档保留原始字节与末尾换行
- `LICENSE`（2,432 字节、46 行）：strongSwan 的链接例外与项目声明；L18-L20 说明与其它模块静态或动态链接构成组合作品并受 GPL 覆盖，L22-L30 给出与 GNU LGPL 代码及 OpenSSL 标准发行版代码组合的特殊例外，L32-L36 说明修改版作者没有义务沿用该例外
- `README.md`（21,598 字节、694 行）：项目配置说明；L5 声明 strongSwan 是开源的基于 IPsec 的 VPN 方案，L7-L10 区分使用 vici 接口的 swanctl 与使用遗留 stroke 接口的 ipsec 命令
- `SECURITY.md`（1,978 字节、48 行）：安全问题报告渠道与严重性分级；L11-L28 给出高、中、低三级的判定口径
- `NEWS`（195,959 字节、4,553 行）与 `ChangeLog`（283 字节、5 行）：发布说明与变更记录；`NEWS` L1-L30 为 6.2.0 条目，列出本版本修复的多个缺陷编号与其影响面
- `configure.ac`（85,930 字节、2,129 行）与 `Makefile.am`（2,793 字节、94 行）：构建声明；`Makefile.am` L17 把 `LICENSE` 列入 `EXTRA_DIST`，L3-L9 在 `USE_FUZZING` 与 `USE_SCRIPTS` 条件下追加 `fuzz` 与 `scripts` 目录
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实 GPL-2.0、链接例外以及个别文件 BSD 风格声明的保留义务

## 三、全树统计与选取范围

- 固定提交对象树共 **8,490** 个条目，全部为 blob（`100644` 6,835 个、`100755` 1,654 个、`120000` 符号链接 1 个），0 个 gitlink；blob 总字节 **29,245,102**，可解码文本 `splitlines()` 总行数 **993,627**（`text_lines` 仅统计 strict UTF-8 可解码 blob）
- 全树属性：空文件 41 个；含 CR 56 个；非合法 UTF-8 55 个；合法 UTF-8 文本中无末尾换行 75 个；大小不小于 5,000,000 字节 0 个；单文件最大 `src/libstrongswan/tests/suites/test_compsigs.c`（1,014,052 字节、12,573 行，未归档）
- 合规候选（非空、无 CR、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **8,392** 个；本专题归档 **90** 个，未选合规候选 **8,302** 个；未选条目合计 8,400 个（含 98 个非合规条目）
- 全树含禁用字面量的文件 162 个、374 行；路径含禁用字面量的条目 1 个（位于仓库根目录、199 字节、5 行，其文件名本身即禁用字面量，故不在本页写出），未选取
- 未选合规候选按顶层分布：`testing` 5,281 个；`src` 2,832 个；`conf` 92 个；`scripts` 28 个；`.github` 24 个；`(根目录)` 15 个；`fuzz` 14 个；`init` 7 个；`m4` 7 个；`man` 2 个
- 未选条目合计按顶层分布：`testing` 5,338 个；`src` 2,871 个；`conf` 92 个；`scripts` 28 个；`.github` 24 个；`(根目录)` 17 个；`fuzz` 14 个；`init` 7 个；`m4` 7 个；`man` 2 个
- 归档按顶层分布：`src` 75 个；`(根目录)` 8 个；`conf` 5 个；`man` 2 个
- 选取原则：以“许可与版本元数据 → 配置样例与手册页 → IKEv2 消息编码与负载 → 任务状态机与认证 → IKE_SA/CHILD_SA 与内核接口 → 连接配置加载与 settings → 证书、凭据、EAP 与提案 → charon 守护进程、socket、总线与作业 → IPsec 数据面、脚本与 CLI”为主线，共选 90 个文件；`testing/`、`fuzz/`、`scripts/`、`.github/`、`m4/`、`init/` 与未涉及的构建或测试脚本未归档，测试与 CI 行为未核对

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录元数据、许可与构建声明 | 8 | 329,065 | 7,908 |
| 配置样例与手册页 | 7 | 105,802 | 3,090 |
| IKEv2 消息编码框架与 IKE 头 | 7 | 154,996 | 6,014 |
| IKEv2 负载、提案与流量选择器 | 9 | 163,540 | 6,006 |
| IKEv2 任务状态机与认证器 | 10 | 344,236 | 13,233 |
| IKE_SA、CHILD_SA、内核接口与策略陷阱 | 10 | 366,111 | 13,911 |
| 连接配置加载、settings 与 starter | 10 | 148,951 | 6,348 |
| 证书、凭据、EAP 与加密提案 | 11 | 224,730 | 8,235 |
| charon 守护进程、socket、总线与作业 | 9 | 121,884 | 4,892 |
| IPsec 数据面、脚本、CLI 与测试入口 | 9 | 100,500 | 3,933 |
| 合计 | 90 | 2,059,815 | 73,570 |

单文件最大为 `NEWS`（195,959 字节、4,553 行），全部 90 个文件均小于 5 MB。

## 五、90 个归档文件清单

### 5.1 根目录元数据、许可与构建声明

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `COPYING` | 18,092 | 339 |
| `ChangeLog` | 283 | 5 |
| `LICENSE` | 2,432 | 46 |
| `Makefile.am` | 2,793 | 94 |
| `NEWS` | 195,959 | 4,553 |
| `README.md` | 21,598 | 694 |
| `SECURITY.md` | 1,978 | 48 |
| `configure.ac` | 85,930 | 2,129 |

### 5.2 配置样例与手册页

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `conf/options/charon.opt` | 21,445 | 563 |
| `conf/plugins/kernel-netlink.opt` | 6,322 | 139 |
| `conf/plugins/socket-default.opt` | 570 | 17 |
| `conf/strongswan.conf.5.head.in` | 6,268 | 212 |
| `conf/strongswan.conf.5.tail.in` | 14,268 | 486 |
| `man/ipsec.conf.5.in` | 49,149 | 1,478 |
| `man/ipsec.secrets.5.in` | 7,780 | 195 |

### 5.3 IKEv2 消息编码框架与 IKE 头

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/libcharon/encoding/generator.c` | 14,988 | 619 |
| `src/libcharon/encoding/message.c` | 89,326 | 3,300 |
| `src/libcharon/encoding/message.h` | 14,077 | 480 |
| `src/libcharon/encoding/parser.c` | 15,347 | 664 |
| `src/libcharon/encoding/parser.h` | 2,334 | 88 |
| `src/libcharon/encoding/payloads/ike_header.c` | 12,560 | 517 |
| `src/libcharon/encoding/payloads/ike_header.h` | 6,364 | 346 |

### 5.4 IKEv2 负载、提案与流量选择器

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/libcharon/encoding/payloads/delete_payload.c` | 10,531 | 397 |
| `src/libcharon/encoding/payloads/encrypted_payload.c` | 28,356 | 1,058 |
| `src/libcharon/encoding/payloads/id_payload.c` | 12,301 | 469 |
| `src/libcharon/encoding/payloads/notify_payload.c` | 21,592 | 804 |
| `src/libcharon/encoding/payloads/proposal_substructure.c` | 45,767 | 1,667 |
| `src/libcharon/encoding/payloads/sa_payload.c` | 18,119 | 631 |
| `src/libcharon/encoding/payloads/traffic_selector_substructure.c` | 9,192 | 317 |
| `src/libcharon/encoding/payloads/transform_substructure.c` | 9,194 | 323 |
| `src/libcharon/encoding/payloads/ts_payload.c` | 8,488 | 340 |

### 5.5 IKEv2 任务状态机与认证器

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/libcharon/sa/ikev2/authenticators/psk_authenticator.c` | 7,046 | 275 |
| `src/libcharon/sa/ikev2/authenticators/pubkey_authenticator.c` | 19,980 | 808 |
| `src/libcharon/sa/ikev2/task_manager_v2.c` | 68,207 | 2,662 |
| `src/libcharon/sa/ikev2/task_manager_v2.h` | 1,183 | 47 |
| `src/libcharon/sa/ikev2/tasks/child_create.c` | 80,107 | 3,121 |
| `src/libcharon/sa/ikev2/tasks/child_rekey.c` | 41,066 | 1,287 |
| `src/libcharon/sa/ikev2/tasks/ike_auth.c` | 47,647 | 1,904 |
| `src/libcharon/sa/ikev2/tasks/ike_init.c` | 38,161 | 1,543 |
| `src/libcharon/sa/ikev2/tasks/ike_mobike.c` | 16,808 | 700 |
| `src/libcharon/sa/ikev2/tasks/ike_rekey.c` | 24,031 | 886 |

### 5.6 IKE_SA、CHILD_SA、内核接口与策略陷阱

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/libcharon/kernel/kernel_interface.c` | 28,497 | 1,148 |
| `src/libcharon/kernel/kernel_interface.h` | 20,931 | 629 |
| `src/libcharon/kernel/kernel_ipsec.h` | 12,571 | 417 |
| `src/libcharon/sa/child_sa.c` | 61,523 | 2,458 |
| `src/libcharon/sa/child_sa.h` | 17,806 | 655 |
| `src/libcharon/sa/ike_sa.c` | 87,383 | 3,377 |
| `src/libcharon/sa/ike_sa.h` | 34,798 | 1,318 |
| `src/libcharon/sa/ike_sa_manager.c` | 69,004 | 2,673 |
| `src/libcharon/sa/ike_sa_manager.h` | 10,188 | 314 |
| `src/libcharon/sa/trap_manager.c` | 23,410 | 922 |

### 5.7 连接配置加载、settings 与 starter

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/libcharon/config/child_cfg.c` | 16,803 | 720 |
| `src/libcharon/config/child_cfg.h` | 15,008 | 507 |
| `src/libcharon/config/ike_cfg.c` | 13,627 | 655 |
| `src/libcharon/config/ike_cfg.h` | 9,238 | 341 |
| `src/libcharon/config/peer_cfg.c` | 19,697 | 871 |
| `src/libstrongswan/settings/settings.c` | 25,662 | 1,171 |
| `src/libstrongswan/settings/settings.h` | 12,848 | 430 |
| `src/libstrongswan/settings/settings_parser.y` | 8,552 | 371 |
| `src/starter/confread.c` | 17,248 | 788 |
| `src/swanctl/commands/load_conns.c` | 10,268 | 494 |

### 5.8 证书、凭据、EAP 与加密提案

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/libcharon/sa/eap/eap_method.h` | 6,512 | 196 |
| `src/libcharon/sa/ikev2/keymat_v2.c` | 23,168 | 882 |
| `src/libstrongswan/credentials/auth_cfg.c` | 40,758 | 1,710 |
| `src/libstrongswan/credentials/certificates/certificate.h` | 6,302 | 223 |
| `src/libstrongswan/credentials/certificates/x509.h` | 5,804 | 224 |
| `src/libstrongswan/credentials/credential_manager.c` | 38,677 | 1,547 |
| `src/libstrongswan/credentials/keys/public_key.h` | 15,385 | 461 |
| `src/libstrongswan/credentials/keys/signature_params.c` | 9,944 | 455 |
| `src/libstrongswan/crypto/key_exchange.c` | 34,844 | 755 |
| `src/libstrongswan/crypto/proposal/proposal.c` | 33,132 | 1,450 |
| `src/libstrongswan/crypto/proposal/proposal.h` | 10,204 | 332 |

### 5.9 charon 守护进程、socket、总线与作业

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/charon/charon.c` | 11,801 | 492 |
| `src/libcharon/bus/bus.c` | 28,405 | 1,191 |
| `src/libcharon/bus/listeners/file_logger.c` | 8,784 | 415 |
| `src/libcharon/daemon.c` | 26,024 | 1,064 |
| `src/libcharon/daemon.h` | 11,852 | 415 |
| `src/libcharon/network/receiver.c` | 20,577 | 743 |
| `src/libcharon/network/sender.c` | 5,473 | 223 |
| `src/libcharon/network/socket_manager.c` | 4,589 | 194 |
| `src/libcharon/processing/jobs/process_message_job.c` | 4,379 | 155 |

### 5.10 IPsec 数据面、脚本、CLI 与测试入口

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/_updown/_updown.in` | 20,328 | 585 |
| `src/ipsec/_ipsec.in` | 7,575 | 344 |
| `src/libipsec/esp_context.c` | 8,070 | 362 |
| `src/libipsec/esp_packet.c` | 11,969 | 491 |
| `src/libipsec/ipsec_policy.c` | 5,365 | 250 |
| `src/libipsec/ipsec_processor.c` | 8,833 | 344 |
| `src/libipsec/ipsec_sa_mgr.c` | 19,162 | 817 |
| `src/starter/tests/suites/test_parser.c` | 15,733 | 577 |
| `src/swanctl/swanctl.c` | 3,465 | 163 |

以上路径均相对 `上游原文/strongswan-6.2.0/`，文件按固定提交对象原始字节写入，未转码、未补换行、未改动任何字符。

## 六、SHA-256 清单与校验

- `SHA256SUMS.txt` 共 90 行、10,602 字节；每行由 64 位小写十六进制 SHA-256、两个空格与相对 `上游原文/` 的路径（以 `strongswan-6.2.0/` 开头）组成，按路径码点排序；UTF-8 无 BOM、LF 换行、有末尾换行；不包含 `上游原文/README.md` 与 `SHA256SUMS.txt` 自身
- 自身 SHA-256：`9fcf451db105f74c3ebee7b1d4534478b373d1c16d0f3f3ef19493d29b803a2b`
- 首行：`8177f97513213526df2cf6184d8ff986c675afb514d4e68a404010521b880643  strongswan-6.2.0/COPYING`
- 末行：`edbdff048f358b20a81d4ac672f4d5d9540ea77052268a88c80642b7459288c5  strongswan-6.2.0/src/swanctl/swanctl.c`
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行文件 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `man/ipsec.conf.5.in`：第 1362 行
- `src/charon/charon.c`：第 366 行
- `src/libcharon/encoding/message.c`：第 945、2300 行
- `src/libcharon/encoding/payloads/notify_payload.c`：第 572 行
- `src/libcharon/encoding/payloads/sa_payload.c`：第 589 行
- `src/libcharon/sa/ike_sa.c`：第 1684 行
- `src/libcharon/sa/ike_sa_manager.c`：第 1473 行
- `src/libcharon/sa/ikev2/task_manager_v2.c`：第 461、1216 行
- `src/libcharon/sa/ikev2/tasks/child_create.c`：第 378 行
- `src/libcharon/sa/trap_manager.c`：第 348 行
- `src/libstrongswan/credentials/credential_manager.c`：第 283 行
- `src/libstrongswan/settings/settings.c`：第 75 行

以上 12 个文件共 14 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[strongSwan IKEv2与IPsec策略边界.md](../../../../参考资料/来源说明/红队与对抗/strongSwan%20IKEv2与IPsec策略边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问 GitHub 页面、缺陷公告或任何外部签名验证服务。

<!-- kb-navigation:start -->

- [strongswan-6.2.0/](strongswan-6.2.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
