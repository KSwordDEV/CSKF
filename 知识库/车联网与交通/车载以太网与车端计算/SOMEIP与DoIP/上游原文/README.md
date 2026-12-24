# 上游原文归档说明：SOME/IP 与 DoIP

本目录保存 [机制与源码拆解.md](../机制与源码拆解.md) 与 [检测映射.md](../检测映射.md) 引用的 SOME/IP/SD/TP（`vsomeip`）与 DoIP（`python-doipclient`）开源实现源码与许可文本，按原始字节复制，未做翻译或改写。取得时间统一为 **2026-12-24**。

- 许可边界：`vsomeip` 为 MPL-2.0（附 `LICENSE`），`python-doipclient` 为 MIT（附 `LICENSE`）。**MPL-2.0 上游独立归档，不并入自写 MIT 内容**；保留全部源文件版权与 MPL-2.0 头注释。MIT 代码仅静态引用，不在本目录改写。
- 版本说明：SOME/IP 线协议与 SD 头字段在 AUTOSAR CP R25-11 与 vsomeip `3.8.0` 之间总体一致；个别 vsomeip 代码默认值与样例配置不同处（如 SD 默认组播地址），主文档逐项对照源码行号说明，不混用标准推荐值与实现默认值。
- 证据状态：`文档核对`（静态阅读源码、枚举与 `struct` 格式串；未启动 vsomeip 守护进程、未连接 DoIP ECU 台架发送路由激活或诊断报文）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定 tag 与提交 commit | 许可与许可文件 | 源文件数（不含许可） |
| --- | --- | --- | --- | --- |
| `vsomeip/` | COVESA/vsomeip，<https://github.com/COVESA/vsomeip> | tag `3.8.0`，commit `f1518b369f5ee9684fd01af0f9d147fb04523060`（2026-11-03） | MPL-2.0；源仓库 `LICENSE` 原件 | 6 |
| `python-doipclient/` | jacobschaer/python-doipclient（PyPI 包名 `doipclient`），<https://github.com/jacobschaer/python-doipclient> | tag `v1.3.0`，commit `9794eb379ac2341f395c7adb053c5ae5dd919ba6`（2026-11-08） | MIT；源仓库 `LICENSE` 原件 | 3 |

## 文件说明与对应主文档

### vsomeip 3.8.0（MPL-2.0）

| 归档相对路径 | 原仓库路径 | 选取内容与关键点 | 对应主文档 |
| --- | --- | --- | --- |
| `vsomeip/implementation/service_discovery/include/defines.hpp` | `implementation/service_discovery/include/defines.hpp` | SD 常量：`VSOMEIP_MAX_UDP_SD_PAYLOAD 1380`、SD 数据固定区 12 字节、Entry 长度字段 4 字节、单 Entry 16 字节、Option 长度字段 4 字节、Option 头 3 字节、空 SD 消息 28 字节、`VSOMEIP_SD_SERVICE 0xFFFF`、`INSTANCE 0x0000`、`METHOD 0x8100`、`VSOMEIP_SD_DEFAULT_PORT 30490`、`VSOMEIP_SD_DEFAULT_MULTICAST "224.224.224.0"` 与重传/TTL 默认值 | 机制 §2.1、检测映射（30490/UDP） |
| `vsomeip/implementation/service_discovery/src/message_impl.cpp` | `implementation/service_discovery/src/message_impl.cpp` | SD 消息构造默认头（L34–46：`method=0x8100`、`MT_NOTIFICATION`、`E_OK`、unicast flag 置 1）；flags 位定义 `VSOMEIP_REBOOT_FLAG 0x80`（L70–82）、`VSOMEIP_UNICAST_FLAG 0x40`（L84–96）；`add_entry_data` 的 `VSOMEIP_MAX_UDP_SD_PAYLOAD` 上限检查（L122）；`serialize`（L219–242：header → flags → reserved 32 位 → entries_length → entries → options_length → options）；`deserialize`（L244–312：entries_length 越界检查 L267、按长度截断 `set_remaining`、尾部未引用 option 数据截断 L298）；`deserialize_entry`/`deserialize_option` 类型分派与 `unknown_option_impl` 兜底（L314–398） | 机制 §2.2 |
| `vsomeip/implementation/service_discovery/src/entry_impl.cpp` | `implementation/service_discovery/src/entry_impl.cpp` | SD Entry 前 8 字节公共布局：`serialize`（L114–137：type 1B、index1 1B、index2 1B、number_of_options 高 4 位 run1/低 4 位 run2 1B、service 2B、instance 2B，共 8B）；`deserialize`（L139–172 解析同一布局并展开 option 索引区间）；`is_service_entry`/`is_eventgroup_entry` 类型区间（L174–180）；`assign_option` 连续 option 区间分配逻辑（L94–112） | 机制 §2.2（16B Entry 拆解） |
| `vsomeip/implementation/service_discovery/src/serviceentry_impl.cpp` | `implementation/service_discovery/src/serviceentry_impl.cpp` | Service Entry 后 8 字节（`serviceentry_impl::serialize` L27–35 与 `deserialize` L37–53）：先调用 `entry_impl::serialize`（前 8B），再写 `major_version`（1B）、`ttl`（调用 `_to->serialize(static_cast<uint32_t>(ttl_), true)`，第二参数在 `implementation/message/include/serializer.hpp` 声明为 `bool _omit_last_byte = false`，`true` 即省略最低字节、线上编码为 24 位 3B TTL）、`minor_version`（4B），合计 8+8=16B | 机制 §2.2（Total 16B Entry） |
| `vsomeip/implementation/endpoints/include/tp.hpp` | `implementation/endpoints/include/tp.hpp` | SOME/IP-TP 常量：`VSOMEIP_TP_HEADER_SIZE 4`、`POS_MIN 16`、`POS_MAX 19`、`PAYLOAD_POS 20`（字节索引，紧跟 16B SOME/IP 完整头之后）、`TP_FLAG 0x20`、`tp_max_segment_length_ = 1392`；`get_offset`（`_tp_header & 0xfffffff0`）与 `more_segments`（`_tp_header & 0x1`） | 机制 §2.3（SOME/IP-TP） |
| `vsomeip/implementation/endpoints/src/tp_message.cpp` | `implementation/endpoints/src/tp_message.cpp` | TP 重组器 `tp_message`：构造拒绝长度 `< 16+4` 的短包（L31–34）、去除 TP flag 位（L39）、读取 32 位大端 TP 头并取段长/偏移（L41–46）；`add_segment`（L60 起）重复段告警（L79）、前段已丢失导致无法完成（L87–92）、重叠段裁剪/忽略规则（L105–204，含注释强调拷贝长度按当前段末尾限界避免越界读 L173–177）、`last_segment_received_` 与连续性检查（L205–220） | 机制 §2.3、检测映射（TP 异常） |

### python-doipclient v1.3.0（MIT）

| 归档相对路径 | 原仓库路径 | 选取内容与关键点 | 对应主文档 |
| --- | --- | --- | --- |
| `python-doipclient/doipclient/constants.py` | `doipclient/constants.py` | DoIP 端口与超时（注释引用 ISO 13400-2 表号）：`UDP_DISCOVERY = 13400`、`TCP_DATA_UNSECURED = 13400`、`TCP_DATA_SECURED = 3496`、`LINK_LOCAL_MULTICAST_ADDRESS = "ff02::1"`；`A_DOIP_ANNOUNCE_MAX_WAIT = 0.500`/`INTERVAL = 0.500`/`NUM = 3`、`T_TCP_INITIAL_INACTIVITY = 2`、`T_TCP_ALIVE_CHECK = 0.500`、`T_TCP_GENERAL_INACTIVITY = 300`、`A_PROCESSING_TIME = 2` 秒 | 机制 §3.1、检测映射 |
| `python-doipclient/doipclient/messages.py` | `doipclient/messages.py` | 文件头注明引述 ISO 13400-2:2019：载荷类型映射表（L1051–1066，`0x0000` 通用 NACK、`0x0001/0x0002/0x0003` 车辆识别请求、`0x0004` 车辆识别响应/公告、`0x0005/0x0006` 路由激活请求/响应、`0x0007/0x0008` Alive Check、`0x8001/0x8002/0x8003` 诊断消息与正负 ACK）；`GenericDoIPNegativeAcknowledge.NackCodes`（`0x00–0x04`）；`RoutingActivationRequest`（`payload_type=0x0005`，`!HBL` 或 `!HBLL`，激活类型 `Default=0x00`、`DiagnosticRequiredByRegulation=0x01`、`CentralSecurity=0xE1`）；`RoutingActivationResponse`（`payload_type=0x0006`，`!HHBL` 或 `!HHBLL`，`ResponseCode` `0x00–0x07` 拒绝码与 `0x10/0x11` 成功码）；`VehicleIdentificationResponse`（`payload_type=0x0004`，`!17sH6s6sB` 或 `!17sH6s6sBB`，VIN/GID 同步状态 `0x00`/`0x10`）；`DiagnosticMessage`（`payload_type=0x8001`，`SA(2B)+TA(2B)+user_data`） | 机制 §3.2–§3.5、检测映射路由激活拒绝字段 |
| `python-doipclient/doipclient/client.py` | `doipclient/client.py` | 8 字节 DoIP 头打包 `_pack_doip`（L260–270：`struct.pack("!BBHL", protocol_version, 0xFF ^ protocol_version, payload_type, len(payload_data))`），流解析器 `Parser` 校验反码 `inverse_protocol_version != (0xFF ^ self.protocol_version)`（L61–69）；默认 `protocol_version=0x02`（L171，对应 ISO 13400-2:2019）、默认 TCP/UDP 端口 `13400`（L168–169） | 机制 §3.1（头版本与反码校验） |

## 排除范围与说明

- `vsomeip` 仓库内的 `documentation/vsomeipProtocol.md` 经核对描述的是宿主应用与路由管理器之间的**本地 UDS 命令通道**（`VSOMEIP_ASSIGN_CLIENT` 等命令号 `0x00`–`0x31`），**不是车载 SOME/IP 线协议规范**，故未归档、正文也不作线协议引用。SOME/IP 头宏（`VSOMEIP_FULL_HEADER_SIZE=16`、`VSOMEIP_SOMEIP_HEADER_SIZE=8`、`VSOMEIP_MESSAGE_TYPE_POS=14` 等）核自上游 `interface/vsomeip/defines.hpp`（commit 同上，未单独复制），SD Entry/Option 枚举值核自 `implementation/service_discovery/include/enumeration_types.hpp` 与 `vsomeip/enumeration_types.hpp`（同 commit），主文档以原仓库路径+行号引用并给出固定 commit URL。
- `tp.cpp`（同 commit）中 `tp_split_message` 的分片偏移写入与 `htonl` 实现仅核对后引用，未复制（TP 头常量与重组核心已在归档的 `tp.hpp`、`tp_message.cpp` 中）。
- 未归档 ISO 13400-2:2019 与 AUTOSAR SOME/IP R25-11 标准 PDF（版权受限）；`client.py`/`messages.py` 中的 Table 引用为上游源码 docstring 原文。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件（含本 `README.md` 与 `LICENSE`）的 SHA-256，每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
