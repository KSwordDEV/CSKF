# Mosquitto 消息代理解析与 ACL 边界（Mosquitto v2.1.4，固定提交归档）

本说明对应专题 [Mosquitto 消息代理解析与 ACL 边界](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得与归档日期为 2026-12-23。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 Mosquitto、任何插件、依赖、工具链、测试脚本或模糊测试目标，未运行任何客户端、口令工具、数据库转储工具、握手、桥接或网络探测，全部结论未执行、未实测。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/eclipse-mosquitto/mosquitto>（标签 `v2.1.4`） | Eclipse Mosquitto 项目与贡献者（标签与提交均由 `Roger A. Light <roger@atchoo.org>` 签署/提交） | annotated 标签对象 `3717f2a9ba40e06ebe598663c7f80c167d37ace3`，标签者 `Roger A. Light <roger@atchoo.org>`，标签时间戳 `1794927381 +0000`（`2026-11-17T14:56:21+00:00`），标签消息 `Version 2.1.4` 并附 PGP 签名段（未验证）；解引用提交 `d69b6b757d05857fc54fd3c12628f22cf4b1540d`，提交树 `6002b4a05feecd8da1423440a45ca6e6c1a6e76b`，父提交 `c8e73f7d9b24dbd8e0d8fef344dfebe5bafab601`，作者与提交者均为 `Roger A. Light <roger@atchoo.org>`，作者时间 `1794923494 +0000`（`2026-11-17T13:51:34+00:00`），提交时间 `1794923602 +0000`（`2026-11-17T13:53:22+00:00`），提交主题 `Bump version, changelog, and web`（提交对象附 PGP 签名段，未验证） | `EPL-2.0 OR BSD-3-Clause` 双许可：`LICENSE.txt` 声明 Eclipse Public License 2.0 或 Eclipse Distribution License 1.0，指向根目录 `epl-v20`（14,197 字节、277 行）与 `edl-v10`（1,568 字节、31 行）；`NOTICE.md`（2,411 字节、83 行）列出 cJSON、libwebsockets、openssl、c-ares 等第三方组件许可；所选文件未改动任何字符 | [上游原文/mosquitto-v2.1.4](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/上游原文/README.md)（说明页；文件位于专题 `上游原文/mosquitto-v2.1.4/`） | 共 90 个文件、1,413,118 字节、43,848 行（Python `splitlines()` 口径）：根目录 17 个（266,713 字节、6,418 行）；`libcommon` 与 `include` 15 个（164,973 字节、6,047 行）；`lib` 5 个（43,532 字节、1,713 行）；`src` 25 个（457,477 字节、15,459 行）；`plugins` 7 个（32,564 字节、1,276 行）；`client`/`apps`/`fuzzing` 10 个（106,740 字节、4,050 行）；`man`/`test`/`doc` 11 个（341,119 字节、8,885 行）。逐文件路径、字节、行数与 SHA-256 见 [上游原文/README.md](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../网络流量/IoT与OT安全/Mosquitto消息代理解析与ACL边界/上游原文/SHA256SUMS.txt) |

说明：

- 固定版本交叉印证：`CMakeLists.txt` L9 `set (VERSION 2.1.4)`；`config.mk` L160 `VERSION=2.1.4`；`ChangeLog.txt` 首段 `2.1.4 - 2026-11-17`，其下 2.1.3 段落列出 WebSocket 帧处理越界、遗嘱延迟、OpenSSL 4.0 FIPS 哈希失败检查、动态安全插件崩溃等修复声明；2.1.4 段落列出旧式 SHA-512 口令哈希回归修复。上述均为上游文本声明，本专题未复现。
- 归档内容构成：根目录许可/配置/构建元数据与示例（含 `mosquitto.conf`、`aclfile.example`、`pwfile.example`、`pskfile.example`、`ChangeLog.txt`）；`libcommon` 与 `include` 公共主题/属性/UTF-8/口令/协议/插件头；`lib` 客户端报文与连接/扩展认证；`src` 代理端连接、认证、发布、订阅、断开、分派、订阅树、保留、会话、遗嘱延迟、保活、ACL/插件管线、配置、监听器、TLS、WebSocket、桥接重映射与持久化；`plugins` 的 ACL 文件、口令文件与动态安全核心文件；`client`/`apps`/`fuzzing` 工具与文本测试目标；`man`/`test`/`doc` 配置手册、文本测试用例与历史正则说明。
- 所选 90 个文件全部为合法 UTF-8、无回车、非空、小于 5,000,000 字节且有末尾换行；单文件最大为 `ChangeLog.txt`（162,693 字节、3,852 行，SHA-256 `0fcc5c655a2858b40b00c7c6fd365e75580abc988e80e41e973a10f01443310c`）。
- 禁用字面量行号登记：所选 90 个文件中含禁用字面量的文件为 17 个文件、共 24 行，仅类别 A（大写英文待办标记词）与类别 B（大写英文待修标记词）。为不在自写文档复写原词，此处只用类别码登记；原行在归档文件中按原始字节保留。逐文件行号如下：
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
- 无末尾换行清单：所选 90 个归档文件均有末尾换行，0 个文件无末尾换行；全树扫描出的 135 个无末尾换行文件均未入选，因此不需要无末尾换行例外登记。

## 二、仅登记来源、未复制全文的来源

本专题没有引用除上述上游仓库之外的其他外部来源；仅登记、未复制全文的来源即同一上游仓库固定提交中未被选取的其余路径。全树 1948 个树条目中，合规候选 1837 个、非合规条目 111 个；本专题归档 90 个，因此未复制路径共 1858 个，其中合规候选未选 1747 个、非合规条目 111 个（含 CR 61、空文件 2、非 UTF-8 109、无末尾换行 135、符号链接 1 等，存在重叠）。

未复制路径按顶层目录分布如下（总数 / 已选 / 未选）：根目录 `<root>` 37/17/20；`.github/` 18/0/18；`apps/` 44/2/42；`client/` 16/2/14；`cmake/` 3/0/3；`common/` 3/0/3；`dashboard/` 21/0/21；`deps/` 5/0/5；`doc/` 5/1/4；`docker/` 24/0/24；`examples/` 15/0/15；`fuzzing/` 62/6/56；`include/` 38/5/33；`installer/` 2/0/2；`lib/` 65/5/60；`libcommon/` 16/10/6；`logo/` 8/0/8；`make/` 2/0/2；`man/` 103/3/100；`misc/` 8/0/8；`plugins/` 173/7/166；`security/` 1/0/1；`service/` 6/0/6；`snap/` 3/0/3；`src/` 88/25/63；`test/` 880/7/873；`www/` 302/0/302。

未复制原因分类：第一，非合规文本（含 CR、空、非 UTF-8、无末尾换行等），不满足本专题归档的原始字节与文本格式约束；第二，站点、仪表盘、图标、容器与 CI 配置等展示或部署资源（`www/`、`dashboard/`、`logo/`、`misc/`、`docker/`、`.github/`、`snap/`、`installer/`、`service/`）；第三，测试与示例主体（`test/` 880 个中仅选 7 个、`examples/` 15 个、`fuzzing/` 62 个中仅选 6 个）；第四，核心目录中与当前拆解链路关系较远的实现、管理命令、配置样例与插件。全部未复制路径只在此处与 `上游原文/README.md` 中按目录登记，不提供全文副本。

## 三、取得方式与校验

1. 取得方式：在上游仓库的本地只读克隆 `sub_mosquitto` 中，以 `git cat-file -t v2.1.4` 确认标签类型为 annotated `tag`，以 `git cat-file -p v2.1.4` 记录标签对象、标签者、时间、消息与签名段存在性，以 `git rev-parse 'v2.1.4^{}'` 解引用到提交 `d69b6b757d05857fc54fd3c12628f22cf4b1540d`，并记录提交树、父提交、作者、提交者、时间与主题。
2. 归档方式：对 90 个选定路径逐一用 `git -C sub_mosquitto cat-file blob HEAD:<path>` 读取原始字节，校验 Git blob SHA-1 与写入后 SHA-256，按相对路径写入 `上游原文/mosquitto-v2.1.4/<path>`，不转换换行、不改动任何字节；归档前后 `git -C sub_mosquitto status --porcelain=v1` 均为空，未在 `sub_mosquitto` 内做任何写操作、提交、清理或检出。
3. 清单生成：按相对路径的 Unicode 码点排序生成 `上游原文/SHA256SUMS.txt`，每行为 64 位小写 SHA-256、两个空格、`mosquitto-v2.1.4/<path>`；共 90 行、9,626 字节，UTF-8 无 BOM、LF、末尾换行；清单自身 SHA-256 为 `2bfc08f1fc91d66a39c73796e639b0f93b3acfac43f348dd37062f112aac75ad`；首行为 `2f4f44082b26cde231f9c35d6f35717c90ee52c63cb3d45773c1d64feafaefcb  mosquitto-v2.1.4/CMakeLists.txt`，末行为 `75c94c4da3417cca9df2552aeb91faf0a8914e724380e6ec54a2f1a518b657d3  mosquitto-v2.1.4/test/unit/libcommon/utf8.c`。
4. 归档体量核对：90 个文件、1,413,118 字节、43,848 行（Python `splitlines()` 口径）；所选文件全部合法 UTF-8、无 CR、非空、小于 5,000,000 字节且有末尾换行；分组体量和单文件最大如下：根目录 17/266,713/6,418；`libcommon` 与 `include` 15/164,973/6,047；`lib` 5/43,532/1,713；`src` 25/457,477/15,459；`plugins` 7/32,564/1,276；`client`/`apps`/`fuzzing` 10/106,740/4,050；`man`/`test`/`doc` 11/341,119/8,885（依次为文件数/字节/行数）；单文件最大 `ChangeLog.txt` 162,693 字节、3,852 行。
5. 自写文档校验：10 篇专题 Markdown 均为 UTF-8 无 BOM、LF、末尾换行、无零宽字符（U+200B、U+200C、U+200D、U+FEFF），均出现“静态阅读”“未安装”“未执行”“未实测”四个关键词，且不含任何禁用字面量原文；五篇注释共 110 处节选、覆盖 54 个归档文件，节选逐行等于归档 1-based 闭区间且完全避开禁用字面量行；主文恰好 16 个连续编号 H2、去代码块汉字数超过 9,000；检测映射恰好 7 个固定 H2、含 C1～C9 九个三级标题且第 6 节无代码块；所有相对 Markdown 链接解析到仓库内真实存在的非目录文件。
6. 复验方法：按 `上游原文/SHA256SUMS.txt` 逐文件计算 SHA-256 并核对清单自身哈希；按 Python `splitlines()` 重数行数；用只读文本检查确认自写文件无禁用字面量、四个关键词齐全、固定标题与编号连续、节选区间与归档行一致；用只读 Git 状态核对确认 `sub_mosquitto` 未被修改且仓库仅新增本专题目录与本来源说明两条路径。全部复验仅使用本地只读 Git 对象与 Python 文本/哈希工具，不安装、不编译、不启动、不执行上游程序。

## 四、未执行声明

本专题的全部工作均为静态阅读、文本统计、哈希计算与结构校验。没有安装、编译、链接、启动或执行 Mosquitto 代理、客户端库、命令行工具、口令工具、数据库转储工具、任何插件、依赖库、编译器、构建系统、测试脚本或模糊测试目标；没有运行任何 MQTT 连接、TLS 握手、WebSocket 会话、桥接连接、持久化恢复、ACL 重载、认证流程或网络探测；没有构造或发送任何报文、载荷或利用输入；没有对任何服务、进程、文件系统或网络做动态探测。文中关于返回码、日志、断开路径、队列丢弃、权限结果与版本差异的叙述均由源码条件分支静态推演，未经运行复现，全部未执行、未实测。归档标签与提交的 PGP 签名段只记录存在，未验证签名有效性。

## 五、已知缺口

- 未做任何动态验证：日志实际文本、日志级别与输出目标、CONNACK/SUBACK/PUBACK/AUTH/DISCONNECT 的真实网络回执、TLS 握手失败告警、WebSocket 帧边界行为、桥接重试日志与持久化非正常关闭恢复程度均未在运行环境确认。
- 未编译：TLS、WebSocket、PSK、SRV、SOCKS、Fuzzing 与 Windows 服务模式等条件编译分支是否包含在具体二进制中无法从文本确认；`src/keepalive.c` 两套条件编译实现的实际启用分支同样未验证。
- 未复现上游变更日志声明：`ChangeLog.txt` 2.1.3 与 2.1.4 所述 WebSocket 帧处理越界、遗嘱延迟抑制、OpenSSL 4.0 FIPS 哈希失败检查、动态安全插件崩溃、控制工具崩溃、遗嘱 ACL 检查顺序、密码长度传递、出站/入站最大报文大小限制方向与旧式 SHA-512 回归修复均只作为文本声明记录。
- 归档范围缺口：`src/bridge.c`、`src/password_file.c`、`src/psk_file.c`、`src/mosquitto_broker.c`、`src/plugin.c` 等路径未归档，桥接多选项交互、口令文件与 PSK 文件初始化细节、插件动态加载与主事件循环调度只能经归档调用点、配置注释与手册间接推断。
- 签名与来源验证缺口：标签和提交的 PGP 签名未验证；上游仓库之外没有其他外部来源，未复制全文的 1858 个路径只按目录登记，未逐一阅读或分析其内容。
- 静态可见的可疑代码细节（例如 `plugins/acl-file/acl_parse.c` 模式条目的按位或判空表达式、`include/mosquitto/mqtt_protocol.h` 设置 no-local 选项位的宏体与设置 QoS 相同、文件 ACL 插件对订阅与取消订阅直接放行、桥接连接在 ACL 总入口直接放行）均只作为文本事实记录，未构造输入验证其影响，不宣称可利用性。
- 规则化缺口：`检测映射.md` 中的观测层次、判据、C1～C9 行为链、指标与查询方向全部未执行、未实测，不是可部署的 Sigma、YARA、Suricata 或 SIEM 规则；任何落地都需要另行获得授权的隔离环境验证与基线采集。
