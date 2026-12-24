# 上游原文说明：Mosquitto v2.1.4

本目录保存从 Eclipse Mosquitto 仓库固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号与字节核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 Mosquitto、任何插件、依赖、工具链、测试脚本或模糊测试目标，未运行任何客户端、口令工具、数据库转储工具、握手、桥接或网络探测，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/eclipse-mosquitto/mosquitto>
- 标签：`v2.1.4`（annotated tag，`git cat-file -t v2.1.4` 返回 `tag`）
- 标签对象：`3717f2a9ba40e06ebe598663c7f80c167d37ace3`
- 标签者：`Roger A. Light <roger@atchoo.org>`
- 标签时间：时间戳 `1794927381 +0000`（`2026-11-17T14:56:21+00:00`）
- 标签消息：`Version 2.1.4`（附 PGP 签名段；本专题未验证签名有效性）
- 解引用提交：`d69b6b757d05857fc54fd3c12628f22cf4b1540d`
- 提交树：`6002b4a05feecd8da1423440a45ca6e6c1a6e76b`；父提交：`c8e73f7d9b24dbd8e0d8fef344dfebe5bafab601`
- 提交作者与作者时间：`Roger A. Light <roger@atchoo.org>`，`1794923494 +0000`（`2026-11-17T13:51:34+00:00`）
- 提交者与提交时间：`Roger A. Light <roger@atchoo.org>`，`1794923602 +0000`（`2026-11-17T13:53:22+00:00`）
- 提交主题：`Bump version, changelog, and web`（提交对象带 PGP 签名段；本专题未验证签名有效性）
- 取得与归档日期：2026-12-23
- 版本声明：`CMakeLists.txt` L9 为 `set (VERSION 2.1.4)`；`config.mk` L160 为 `VERSION=2.1.4`；`ChangeLog.txt` 首段标题为 `2.1.4 - 2026-11-17`；`README.md` 说明仓库提供 MQTT 5.0、3.1.1 与 3.1 的消息代理、C/C++ 客户端库以及命令行工具。
- 许可：`LICENSE.txt`（204 字节、4 行）声明项目按 Eclipse Public License 2.0 或 Eclipse Distribution License 1.0 双许可，SPDX 标识 `EPL-2.0 OR BSD-3-Clause`，指向根目录 `epl-v20`（14,197 字节、277 行）与 `edl-v10`（1,568 字节、31 行）；`NOTICE.md`（2,411 字节、83 行）列出 cJSON、libwebsockets、openssl、c-ares 等第三方组件许可。所选源码、文档、配置样例、测试文本与许可文件均按原始字节保存，未改动任何字符。

## 全树扫描统计

固定提交的树对象共有 1948 个树条目，全部为 blob 文件对象、0 个 gitlink；模式计数为 `100644` 1489 个、`100755` 458 个、`120000` 符号链接 1 个。逐 blob 读取原始字节后统计：含回车（CR）61 个、空文件 2 个（`test/__init__.py` 与 `test/unit/broker/files/persist_read/empty.test-db`）、大小不小于 5,000,000 字节 0 个、不是合法 UTF-8 109 个、原始字节没有末尾换行 135 个、符号链接 1 个（作为树条目计入 1948，不作为合规文本候选）。同时满足“无 CR、非空、小于 5,000,000 字节、合法 UTF-8、有末尾换行”的合规候选为 1837 个；不合格条目共 111 个（存在重叠，例如二进制文件可能同时含 CR、非 UTF-8 且无末尾换行）。本目录归档 90 个文件，占合规候选的 90 个；合规候选中未选取 1747 个，加上 111 个非合规条目，全树共有 1858 个路径未复制。

各顶层目录的条目总数、已选数与未选数如下（`<root>` 为仓库根目录文件；已选数按归档清单顶层目录归并）：

| 顶层目录 | 全树条目数 | 已选数 | 未选数 |
| --- | ---: | ---: | ---: |
| `test/` | 880 | 7 | 873 |
| `www/` | 302 | 0 | 302 |
| `plugins/` | 173 | 7 | 166 |
| `man/` | 103 | 3 | 100 |
| `src/` | 88 | 25 | 63 |
| `lib/` | 65 | 5 | 60 |
| `fuzzing/` | 62 | 6 | 56 |
| `apps/` | 44 | 2 | 42 |
| `include/` | 38 | 5 | 33 |
| 根目录（`<root>`） | 37 | 17 | 20 |
| `docker/` | 24 | 0 | 24 |
| `dashboard/` | 21 | 0 | 21 |
| `.github/` | 18 | 0 | 18 |
| `client/` | 16 | 2 | 14 |
| `libcommon/` | 16 | 10 | 6 |
| `examples/` | 15 | 0 | 15 |
| `logo/` | 8 | 0 | 8 |
| `misc/` | 8 | 0 | 8 |
| `service/` | 6 | 0 | 6 |
| `deps/` | 5 | 0 | 5 |
| `doc/` | 5 | 1 | 4 |
| `cmake/` | 3 | 0 | 3 |
| `common/` | 3 | 0 | 3 |
| `snap/` | 3 | 0 | 3 |
| `installer/` | 2 | 0 | 2 |
| `make/` | 2 | 0 | 2 |
| `security/` | 1 | 0 | 1 |
| 合计 | 1948 | 90 | 1858 |

全树含禁用字面量的文件共 292 个、450 行；所选 90 个文件中有 17 个文件、24 行含禁用字面量（仅类别 A 与类别 B），逐文件行号见下文“禁用语汇与换行情况”。

## 选取与排除

选取原则是保留能解释“协议解析 → 主题与属性校验 → 连接/认证/订阅/发布/会话状态 → ACL 文件与插件判定 → 配置默认值与监听器/TLS/WebSocket/桥接入口 → 持久化与队列上限 → 工具/测试/Fuzz/许可证据”的最小完整链路，并保留全部根目录许可文件。选取的 90 个文件分为七组：根目录 17 个、`libcommon` 与 `include` 15 个、`lib` 5 个、`src` 25 个、`plugins` 7 个、`client`/`apps`/`fuzzing` 10 个、`man`/`test`/`doc` 11 个。

排除说明：

- 非合规条目 111 个（含 CR 61、空文件 2、非 UTF-8 109、无末尾换行 135 等，存在重叠；`test/__init__.py` 与空持久化测试库文件既空又无末尾换行或无有效文本），全部不复制。
- 站点与展示资源：`www/` 共 302 个全部未选，`dashboard/` 共 21 个全部未选，`logo/` 8 个、`misc/` 8 个全部未选，`docker/` 24 个、`.github/` 18 个、`snap/` 3 个、`installer/` 2 个、`service/` 6 个全部未选。
- 测试与示例的大部分：`test/` 全树 880 个仅选 7 个文本用例（ACL 变体、插件订阅 ACL、主题别名 3 个 broker 测试与 3 个单元测试源文件），`examples/` 15 个全部未选，`fuzzing/` 62 个仅选 6 个目标，`deps/` 5 个、`cmake/` 3 个、`common/` 3 个、`make/` 2 个、`security/` 1 个全部未选。
- 核心目录内按职责取核心文件：`plugins/` 173 个中仅选 ACL 文件插件、口令文件插件与动态安全插件的 7 个核心文件，未选其管理命令、配置示例与其他插件；`man/` 103 个中选配置手册、代理手册与 MQTT 手册 3 个；`src/` 88 个中选 25 个；`lib/` 65 个中选 5 个；`include/` 38 个中选 5 个；`libcommon/` 16 个中选 10 个；`client/` 16 个中选 2 个；`apps/` 44 个中选 2 个；`doc/` 5 个中选 1 个历史正则说明。

说明：所选 90 个文件全部满足“无 CR、非空、小于 5,000,000 字节、合法 UTF-8 且有末尾换行”，因此没有需要登记为“无末尾换行”的归档文件；实际字节数与行数按归档原始字节统计，行数采用 Python `splitlines()` 口径。

## 分组体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录：许可、配置与构建元数据 | 17 | 266713 | 6418 |
| libcommon 与 include：公共主题/属性/UTF-8/口令与协议头 | 15 | 164973 | 6047 |
| lib：客户端报文与连接解析 | 5 | 43532 | 1713 |
| src：代理端报文、会话、ACL/插件、网络与持久化 | 25 | 457477 | 15459 |
| plugins：ACL 文件、口令文件与动态安全 | 7 | 32564 | 1276 |
| client、apps 与 fuzzing：工具与文本测试目标 | 10 | 106740 | 4050 |
| man、test 与 doc：手册、文本用例与历史资料 | 11 | 341119 | 8885 |
| 合计 | 90 | 1,413,118 | 43,848 |

- 合计：90 个文件、1,413,118 字节、43,848 行。
- 单文件最大：`ChangeLog.txt`，162,693 字节、3,852 行，SHA-256 `0fcc5c655a2858b40b00c7c6fd365e75580abc988e80e41e973a10f01443310c`。

## 校验清单

- 清单文件：`SHA256SUMS.txt`，共 90 行、9,626 字节，每行为 64 位小写十六进制、两个空格、`mosquitto-v2.1.4/` 相对路径；按相对路径的 Unicode 码点排序，UTF-8 无 BOM、LF 换行、末尾有换行。
- 清单自身 SHA-256：`2bfc08f1fc91d66a39c73796e639b0f93b3acfac43f348dd37062f112aac75ad`
- 首行：`2f4f44082b26cde231f9c35d6f35717c90ee52c63cb3d45773c1d64feafaefcb  mosquitto-v2.1.4/CMakeLists.txt`
- 末行：`75c94c4da3417cca9df2552aeb91faf0a8914e724380e6ec54a2f1a518b657d3  mosquitto-v2.1.4/test/unit/libcommon/utf8.c`

## 禁用语汇与换行情况

所选 90 个归档文件中，含禁用字面量的文件为 17 个、共 24 行。为避免在自写文档中复写原词，下文只用类别码登记：类别 A 为大写英文待办标记词，类别 B 为大写英文待修标记词；原词原文仅存在于归档文件对应行，按原始字节保持不变。其余类别（大写英文未定缩写、中文待完善提示词、HTML 注释起始符、双艾特符号、节选锚点标记）在所选 90 个文件中均为 0 处。

- `CMakeLists.txt`：L163（A）
- `lib/packet_mosq.c`：L558（B）
- `plugins/acl-file/acl_check.c`：L41（B）、L43（B）
- `plugins/dynamic-security/acl.c`：L28（B）
- `plugins/password-file/password_check.c`：L39（B）
- `src/database.c`：L582（B）、L704（B）
- `src/handle_auth.c`：L112（B）
- `src/handle_connect.c`：L101（B）、L1019（B）
- `src/handle_disconnect.c`：L49（B）、L67（B）
- `src/handle_publish.c`：L182（B）
- `src/handle_subscribe.c`：L76（B）
- `src/keepalive.c`：L152（B）
- `src/plugin_acl_check.c`：L120（B）
- `src/plugin_public.c`：L403（B）、L714（B）
- `src/subs.c`：L472（B）
- `src/websockets.c`：L452（B）、L502（B）、L519（B）
- `test/unit/libcommon/utf8.c`：L328（B）

无末尾换行清单：所选 90 个归档文件均以换行字节结尾，**0 个文件**存在无末尾换行；全树扫描出的 135 个无末尾换行文件均未被选取。因此本专题不需要为归档文件做“保留无末尾换行”的例外登记。

## 归档文件清单

以下按选取分组列出全部 90 个归档文件的相对路径、字节数与行数；路径相对归档目录 `mosquitto-v2.1.4/`。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

### 根目录：许可、配置与构建元数据（17 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `LICENSE.txt` | 204 | 4 |
| `epl-v20` | 14197 | 277 |
| `edl-v10` | 1568 | 31 |
| `NOTICE.md` | 2411 | 83 |
| `README.md` | 5319 | 128 |
| `README-compiling.md` | 2374 | 60 |
| `README-letsencrypt.md` | 939 | 17 |
| `README-tests.md` | 640 | 30 |
| `SECURITY.md` | 216 | 5 |
| `ChangeLog.txt` | 162693 | 3852 |
| `CONTRIBUTING.md` | 3914 | 92 |
| `mosquitto.conf` | 50519 | 1124 |
| `aclfile.example` | 363 | 11 |
| `pwfile.example` | 355 | 3 |
| `pskfile.example` | 23 | 2 |
| `CMakeLists.txt` | 12591 | 395 |
| `config.mk` | 8387 | 304 |

### libcommon 与 include：公共主题/属性/UTF-8/口令与协议头（15 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `libcommon/topic_common.c` | 16415 | 742 |
| `libcommon/utf8_common.c` | 3066 | 115 |
| `libcommon/property_common.c` | 30616 | 1251 |
| `libcommon/property_common.h` | 1053 | 47 |
| `libcommon/password_common.c` | 16410 | 712 |
| `libcommon/file_common.c` | 11043 | 496 |
| `libcommon/strings_common.c` | 9039 | 302 |
| `libcommon/mqtt_common.c` | 876 | 39 |
| `libcommon/memory_common.c` | 6856 | 331 |
| `libcommon/base64_common.c` | 2156 | 107 |
| `include/mosquitto/mqtt_protocol.h` | 13291 | 300 |
| `include/mosquitto/libcommon_topic.h` | 11454 | 348 |
| `include/mosquitto/libcommon_properties.h` | 24832 | 758 |
| `include/mosquitto/libcommon_password.h` | 1810 | 58 |
| `include/mosquitto/broker_plugin.h` | 16056 | 441 |

### lib：客户端报文与连接解析（5 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `lib/packet_mosq.c` | 19499 | 698 |
| `lib/packet_datatypes.c` | 5746 | 273 |
| `lib/property_mosq.c` | 7169 | 295 |
| `lib/connect.c` | 9084 | 370 |
| `lib/extended_auth.c` | 2034 | 77 |

### src：代理端报文、会话、ACL/插件、网络与持久化（25 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/read_handle.c` | 3838 | 125 |
| `src/handle_connect.c` | 41269 | 1311 |
| `src/handle_auth.c` | 6059 | 172 |
| `src/handle_publish.c` | 12915 | 399 |
| `src/handle_subscribe.c` | 8284 | 293 |
| `src/handle_disconnect.c` | 2552 | 83 |
| `src/property_broker.c` | 6699 | 230 |
| `src/subs.c` | 22064 | 848 |
| `src/retain.c` | 11034 | 417 |
| `src/database.c` | 44769 | 1559 |
| `src/session_expiry.c` | 6063 | 228 |
| `src/will_delay.c` | 3075 | 131 |
| `src/keepalive.c` | 7256 | 249 |
| `src/acl_file.c` | 2929 | 92 |
| `src/security_default.c` | 8410 | 286 |
| `src/conf.c` | 112257 | 3201 |
| `src/listeners.c` | 10378 | 344 |
| `src/net.c` | 31094 | 1107 |
| `src/websockets.c` | 19878 | 766 |
| `src/bridge.c` | 35115 | 1181 |
| `src/bridge_topic.c` | 8447 | 314 |
| `src/persist_read.c` | 15124 | 597 |
| `src/persist_write.c` | 10687 | 405 |
| `src/plugin_acl_check.c` | 5695 | 201 |
| `src/plugin_public.c` | 21586 | 920 |

### plugins：ACL 文件、口令文件与动态安全（7 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `plugins/acl-file/acl_check.c` | 3966 | 141 |
| `plugins/acl-file/acl_parse.c` | 7918 | 355 |
| `plugins/acl-file/plugin.c` | 2044 | 94 |
| `plugins/password-file/password_check.c` | 1291 | 55 |
| `plugins/password-file/password_parse.c` | 4091 | 158 |
| `plugins/dynamic-security/acl.c` | 8488 | 306 |
| `plugins/dynamic-security/default_acl.c` | 4766 | 167 |

### client、apps 与 fuzzing：工具与文本测试目标（10 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `client/client_shared.c` | 48427 | 1825 |
| `client/sub_client.c` | 17327 | 516 |
| `apps/mosquitto_passwd/mosquitto_passwd.c` | 17429 | 715 |
| `apps/db_dump/db_dump.c` | 12841 | 596 |
| `fuzzing/broker/broker_fuzz_acl_file.cpp` | 1510 | 69 |
| `fuzzing/broker/broker_fuzz_handle_connect.cpp` | 1912 | 67 |
| `fuzzing/broker/broker_fuzz_handle_publish.cpp` | 1864 | 66 |
| `fuzzing/broker/broker_fuzz_handle_subscribe.cpp` | 1897 | 67 |
| `fuzzing/broker/fuzz_packet_read_base.c` | 2510 | 101 |
| `fuzzing/libcommon/libcommon_fuzz_topic_matching.cpp` | 1023 | 28 |

### man、test 与 doc：手册、文本用例与历史资料（11 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `man/mosquitto.conf.5.xml` | 119767 | 2845 |
| `man/mosquitto.8.xml` | 40284 | 1097 |
| `man/mqtt.7.xml` | 8729 | 221 |
| `test/unit/libcommon/topic_test.c` | 60083 | 1550 |
| `test/unit/lib/property_read.c` | 60149 | 2046 |
| `test/unit/libcommon/utf8.c` | 20497 | 479 |
| `test/broker/09-acl-access-variants.py` | 4451 | 102 |
| `test/broker/09-plugin-auth-acl-sub.py` | 1536 | 46 |
| `test/broker/02-subpub-qos0-topic-alias.py` | 1743 | 48 |
| `test/broker/14-dynsec-acl.py` | 22491 | 408 |
| `doc/historical/old-regex.txt` | 1389 | 43 |

## 复验方法

1. 在归档目录的上一级（即专题 `上游原文/`）确认 `mosquitto-v2.1.4/` 下恰有 90 个文件、`SHA256SUMS.txt` 恰有 90 行。
2. 计算 `SHA256SUMS.txt` 自身 SHA-256，确认等于 `2bfc08f1fc91d66a39c73796e639b0f93b3acfac43f348dd37062f112aac75ad`；按清单逐行计算 `mosquitto-v2.1.4/<path>` 的 SHA-256，确认与每行 64 位摘要一致。
3. 按 Python `splitlines()` 口径统计每个归档文件的行数，逐项核对上表字节数与行数，合计应为 1,413,118 字节与 43,848 行。
4. 读取每个归档文件原始字节，确认无 `\r`、非空、小于 5,000,000 字节、可按 UTF-8 解码且以换行字节结尾；确认 90 个文件没有 PGP 签名以外的任何改动。
5. 按上文逐文件行号抽查禁用字面量行存在于归档文件，再确认五篇注释的节选区间与自写 Markdown 均未覆盖或写出这些字面量。
6. 只读核对上游对象（如保留 `sub_mosquitto` 克隆）时，可用 `git -C sub_mosquitto rev-parse v2.1.4^{}` 核对标签是否解引用到 `d69b6b757d05857fc54fd3c12628f22cf4b1540d`，并确认工作区状态为干净；本专题未在 `sub_mosquitto` 内做任何写操作、提交或清理。

全部复验步骤只读本地归档文件与 Git 对象，不安装、不编译、不启动、不执行 Mosquitto 或任何工具链、测试与网络探测；归档标签与提交的 PGP 签名段未验证，所有内容均为静态阅读，未安装、未执行、未实测。

<!-- kb-navigation:start -->

- [mosquitto-v2.1.4/](mosquitto-v2.1.4/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
