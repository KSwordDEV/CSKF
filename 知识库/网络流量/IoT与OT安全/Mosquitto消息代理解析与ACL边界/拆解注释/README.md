# 拆解注释索引：Mosquitto 消息代理解析与 ACL 边界

本目录包含五篇逐段拆解注释，对 Mosquitto 标签 `v2.1.4`（annotated tag 对象 `3717f2a9ba40e06ebe598663c7f80c167d37ace3`，解引用提交 `d69b6b757d05857fc54fd3c12628f22cf4b1540d`，提交日期 2026-11-17）的协议常量与属性表、UTF-8 与主题匹配、报文编解码与增强认证、连接/发布/订阅/会话/队列状态机、ACL 文件与插件安全链路、配置与 TLS/WebSocket 入口、桥接/持久化/工具/Fuzz 目标/测试用例及许可声明做原文节选和导读。五篇共 110 处节选，覆盖 54 个归档文件，全部节选由构建脚本按 1-based 闭区间从 `上游原文/mosquitto-v2.1.4/` 逐行抽取，未改动任何字符；所有节选均避开归档中的禁用字面量行。全部内容为静态阅读，未安装、未编译、未启动或执行 Mosquitto、任何插件、依赖、工具链、Fuzz 目标或测试脚本，未做网络探测，所有结论未执行、未实测。

## 篇目与对应上游

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围 |
| --- | ---: | ---: | --- |
| [01-协议头UTF-8与主题匹配边界注释.md](01-协议头UTF-8与主题匹配边界注释.md) | 16 | 4 | `include/mosquitto/mqtt_protocol.h` L29-L300（节选 29-57、130-177、211-239、275-300）<br>`libcommon/property_common.c` L142-L728（节选 142-233、670-728）<br>`libcommon/topic_common.c` L40-L742（节选 40-99、100-168、169-248、249-337、340-430、431-511、514-537、539-664、667-742）<br>`libcommon/utf8_common.c` L25-L115（节选 25-115） |
| [02-报文编解码属性校验与增强认证注释.md](02-报文编解码属性校验与增强认证注释.md) | 19 | 6 | `lib/extended_auth.c` L27-L77（节选 27-77）<br>`lib/packet_datatypes.c` L43-L272（节选 43-66、93-149、218-272）<br>`lib/packet_mosq.c` L49-L649（节选 49-98、233-248、363-399、400-472、473-557、559-649）<br>`lib/property_mosq.c` L35-L295（节选 35-104、105-173、176-220、273-295）<br>`src/handle_auth.c` L33-L172（节选 33-111、113-172）<br>`src/property_broker.c` L32-L204（节选 32-75、78-141、144-204） |
| [03-连接发布订阅与会话队列边界注释.md](03-连接发布订阅与会话队列边界注释.md) | 27 | 11 | `src/database.c` L37-L703（节选 37-137、583-703）<br>`src/handle_connect.c` L475-L1311（节选 475-503、504-574、577-595、649-674、675-711、1052-1170、1171-1311）<br>`src/handle_disconnect.c` L30-L83（节选 30-48、68-83）<br>`src/handle_publish.c` L67-L399（节选 67-140、205-300、301-399）<br>`src/handle_subscribe.c` L30-L293（节选 30-75、77-175、176-293）<br>`src/keepalive.c` L121-L151（节选 121-151）<br>`src/read_handle.c` L33-L125（节选 33-125）<br>`src/retain.c` L144-L287（节选 144-215、233-287）<br>`src/session_expiry.c` L44-L228（节选 44-95、179-228）<br>`src/subs.c` L473-L718（节选 473-541、565-620、653-718）<br>`src/will_delay.c` L43-L66（节选 43-66） |
| [04-ACL判定插件安全与配置网络边界注释.md](04-ACL判定插件安全与配置网络边界注释.md) | 26 | 15 | `libcommon/password_common.c` L616-L679（节选 616-679）<br>`plugins/acl-file/acl_check.c` L29-L141（节选 29-40、44-141）<br>`plugins/acl-file/acl_parse.c` L31-L311（节选 31-55、104-171、174-250、251-311）<br>`plugins/dynamic-security/acl.c` L112-L306（节选 112-156、215-261、271-306）<br>`plugins/dynamic-security/default_acl.c` L32-L69（节选 32-69）<br>`plugins/password-file/password_check.c` L27-L55（节选 27-38、40-55）<br>`plugins/password-file/password_parse.c` L29-L131（节选 29-131）<br>`src/acl_file.c` L32-L70（节选 32-70）<br>`src/conf.c` L279-L360（节选 279-360）<br>`src/listeners.c` L27-L61（节选 27-61）<br>`src/net.c` L405-L516（节选 405-470、471-516）<br>`src/plugin_acl_check.c` L31-L201（节选 31-67、70-102、141-201）<br>`src/plugin_public.c` L861-L886（节选 861-886）<br>`src/security_default.c` L32-L190（节选 32-74、128-190）<br>`src/websockets.c` L279-L361（节选 279-361） |
| [05-桥接持久化客户端工具与测试构建注释.md](05-桥接持久化客户端工具与测试构建注释.md) | 22 | 18 | `ChangeLog.txt` L1-L55（节选 1-55）<br>`LICENSE.txt` L1-L4（节选 1-4）<br>`apps/db_dump/db_dump.c` L455-L520（节选 455-520）<br>`apps/mosquitto_passwd/mosquitto_passwd.c` L130-L427（节选 130-159、404-427）<br>`client/client_shared.c` L1496-L1556（节选 1496-1556）<br>`client/sub_client.c` L93-L145（节选 93-145）<br>`doc/historical/old-regex.txt` L1-L43（节选 1-43）<br>`fuzzing/broker/broker_fuzz_acl_file.cpp` L35-L69（节选 35-69）<br>`fuzzing/broker/broker_fuzz_handle_publish.cpp` L22-L66（节选 22-66）<br>`fuzzing/broker/fuzz_packet_read_base.c` L33-L98（节选 33-98）<br>`fuzzing/libcommon/libcommon_fuzz_topic_matching.cpp` L1-L28（节选 1-28）<br>`man/mosquitto.conf.5.xml` L175-L245（节选 175-245）<br>`src/bridge_topic.c` L258-L313（节选 258-313）<br>`src/persist_read.c` L409-L574（节选 409-418、419-500、501-574）<br>`src/persist_write.c` L344-L402（节选 344-402）<br>`test/broker/02-subpub-qos0-topic-alias.py` L1-L48（节选 1-48）<br>`test/broker/09-acl-access-variants.py` L1-L102（节选 1-52、55-102）<br>`test/broker/09-plugin-auth-acl-sub.py` L1-L46（节选 1-46） |
| 合计 | 110 | 54 | 五篇去重并集覆盖 54 个归档文件 |

## 说明

- 每篇注释篇首都写明本篇节选总数与实际节选数量一致，正文按 `### 1.` 至 `### N.` 连续编号，并按主题分为 `## 一、` 等若干组。
- 每处节选格式为：三级标题、空行、原文件相对路径与 1-based 闭区间行号、下一行紧接代码围栏、逐行原文、闭合围栏、空行、中文讲解；节选内容与归档字节逐行一致。
- 归档文件中的禁用字面量行（仅两类大写英文待办/待修标记词，共 17 个文件 24 行）不进入任何节选，其逐文件行号登记见 [上游原文/README.md](../上游原文/README.md) 与来源说明。
- 复验方法：按 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt) 校验归档字节，确认清单自身 SHA-256 为 `2bfc08f1fc91d66a39c73796e639b0f93b3acfac43f348dd37062f112aac75ad`，再逐篇重数节选数、编号连续性与代码块内容。

<!-- kb-navigation:start -->

- [01-协议头UTF-8与主题匹配边界注释.md](01-协议头UTF-8与主题匹配边界注释.md)
- [02-报文编解码属性校验与增强认证注释.md](02-报文编解码属性校验与增强认证注释.md)
- [03-连接发布订阅与会话队列边界注释.md](03-连接发布订阅与会话队列边界注释.md)
- [04-ACL判定插件安全与配置网络边界注释.md](04-ACL判定插件安全与配置网络边界注释.md)
- [05-桥接持久化客户端工具与测试构建注释.md](05-桥接持久化客户端工具与测试构建注释.md)

<!-- kb-navigation:end -->
