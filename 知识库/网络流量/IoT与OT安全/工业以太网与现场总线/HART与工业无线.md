# HART 7、WirelessHART 与 ISA100.11a 仪表层机制与安全对照（R-DEEP-022）

范围：HART 7 有线帧与 HART-IP 封装、WirelessHART（IEC 62591，IEEE 802.15.4、TDMA 时隙、会话密钥）与 ISA100.11a（IEC 62734，6LoWPAN/骨干网、AES-CCM* 与密钥标识）的安全机制对照，面向仪表层流量离线解析、网关/安全管理器日志核对与检测观测设计。通用 OT 检测与安全边界见 [OT检测](../工控协议命令卡/OT检测.md)、[安全边界](../工控协议命令卡/安全边界.md)、[测绘与分区](../工控协议命令卡/测绘与分区.md)。

安全边界：本页只做静态摘录与授权实验台被动抓包；HART 写命令、WirelessHART/ISA100 入网、密钥下发与 TDMA 链路配置均会改变现场仪表行为，不提供注入/配网/破解步骤；不在真实 4–20 mA 回路或工业无线网络上主动发送帧。

## 机制与材料拆解

### 1. HART 7 有线帧与 HART-IP

- HART 有线链路为 4–20 mA 回路上叠加 FSK 信号的主从协议，一帧由前导 `0xFF` 字节、定界符（delimiter）、地址（轮询短地址 1 字节或唯一长地址 5 字节）、命令、长度、响应码/设备状态、数据与校验和组成；HART-IP 把这些 HART 帧作为“Pass Through”负载封装在 UDP/TCP 上。
- [wireshark-hartip/epan/dissectors/packet-hartip.c](上游原文/wireshark-hartip/epan/dissectors/packet-hartip.c) 第 242–243 行定义 `HARTIP_HEADER_LENGTH 8`、`HARTIP_PORT 5094`；第 256–259 行消息 ID：`SESSION_INITIATE_ID 0`、`SESSION_CLOSE_ID 1`、`KEEP_ALIVE_ID 2`、`PASS_THROUGH_ID 3`；第 262–266 行消息类型：`REQUEST_MSG_TYPE 0`、`RESPONSE_MSG_TYPE 1`、`PUBLISH_MSG_TYPE 2`、`ERROR_MSG_TYPE 3`、`NAK_MSG_TYPE 15`；第 286–299 行主站类型（0 Secondary、1 Primary）与错误码（0 Session closed、1 Primary session unavailable、2 Service unavailable）。
- 会话端口行为（第 1292–1295 行注释）：Session Initiate 发往服务器 `HARTIP_PORT`，服务器从不同端口响应，之后客户端使用新的服务器端口与原始客户端端口；因此只按 5094 端口过滤会漏掉后续会话流量，需要按会话五元组跟踪。
- Pass Through 解析（第 1154 行起，`dissect_pass_through()`）：以前导 `0xFF` 计数得到 `hart_ip.pt.preambles`，随后解析定界符位域（帧类型 1 BACK/2 STX/6 ACK、物理层 0 Asynchronous/1 Synchronous、扩展字节数、地址类型 0 Polling(1 Byte)/1 Unique(5 Bytes)），再取短地址或长地址、扩展字节、命令、长度、响应码、设备状态、负载与校验和（第 43–56、308–333 行字段定义与第 1577–1602 行字段注册）。字段名前缀 `hart_ip.pt.*` 已在解析器注册。
- 命令解析：`packet-hartip.c` 对 Command 0（设备身份：扩展设备类型、最小前导、HART 主版本、设备/软件/硬件版本、Flags、Device ID、最大变量数、配置变更计数、扩展设备状态、厂商 ID、私有标签、设备配置等，第 67–83 行）、Command 2（PV 百分比范围，第 85–86 行）、Command 3（PV 回路电流、PV 单位与 PV，第 88–90 行）提供字段；写类命令与扩展命令号写卡时结合设备手册核对。
- Wireshark 注册的过滤字段包括 `hart_ip.version`、`hart_ip.message_type`、`hart_ip.message_id`、`hart_ip.status`、`hart_ip.transaction_id`、`hart_ip.msg_length`、`hart_ip.session_init.master_type`、`hart_ip.session_init.inactivity_close_timer`、`hart_ip.error.error_code` 及 `hart_ip.pt.*`。

### 2. WirelessHART（IEEE 802.15.4 / TDMA / 会话密钥）

- 承载：[wireshark-hartip/epan/dissectors/packet-ieee802154.c](上游原文/wireshark-hartip/epan/dissectors/packet-ieee802154.c) 为 IEEE 802.15.4 MAC 解析器；WirelessHART 在 2.4 GHz 802.15.4 上使用 TDMA 时隙与信道跳变（标准细节按 IEC 62591/公开综述，写卡时核对）。
- TDMA 与超帧：[WirelessHart-Gateway/NetworkEngine/src/Model/Tdma/TdmaTypes.h](上游原文/WirelessHart-Gateway/NetworkEngine/src/Model/Tdma/TdmaTypes.h) 定义发布周期 `PublishPeriodEnum { P_250_MS=256, P_500_MS=128, P_1_S=64, P_2_S=32, P_4_S=16, P_8_S=8, P_16_S=4, P_32_S=2, P_64_S=1, P_ALL=0 }`，超帧长度 `SuperframeLengthEnum { SLENGTH_250_MS=25, SLENGTH_500_MS=50, SLENGTH_1_S=100 ... }`；250 ms 超帧含 25 个时隙，对应 10 ms/时隙。超帧 ID 枚举 `SID_250_MS=1 ... SID_64_S=9, SID_ALL=10`。
- 链路操作：[WirelessHart-Gateway/NetworkEngine/src/Model/Operations/Tdma/LinkAddedOperation.cpp](上游原文/WirelessHart-Gateway/NetworkEngine/src/Model/Operations/Tdma/LinkAddedOperation.cpp) 的构造函数接收 `allocationHandler`、`superframeId`、`publishPeriod`、`starIndex`、`timeslotIndex`、`channel`、`peerAddress`、`transmission`、`reception`、`shared`、`linkType`，并在 `toStringInternal()` 输出 `sfID`、`pP`、`sIx`、`tIx`、`ch`、`peer`、`Tx/Rx/Sh`；响应码检查集合以 `C967_*` 开头（`C967_NOO`、`C967_E05` 等），日志字符串出现 “not treated for command C971”。链路增删/时隙与信道变更应与网络管理器计划一致。
- 密钥与会话：[WirelessHart-Gateway/NetworkEngine/src/Model/SecurityKey.h](上游原文/WirelessHart-Gateway/NetworkEngine/src/Model/SecurityKey.h) 定义 `typedef Uint8 KeyID`、`static const Uint8 LENGTH = 16` 与 `Uint8 value[LENGTH]`，即 16 字节密钥（AES-128 密钥长度）；[NetworkEngine/src/Model/Operations/Join/WriteSessionOperation.cpp](上游原文/WirelessHart-Gateway/NetworkEngine/src/Model/Operations/Join/WriteSessionOperation.cpp) 的会话操作携带 `peerNonceCounterValue`（Uint32）、`peerNickname`、`peerUniqueID`、`SecurityKey key` 与 `WHartSessionKey::SessionKeyCode sessionType`；[同目录头文件](上游原文/WirelessHart-Gateway/NetworkEngine/src/Model/Operations/Join/WriteSessionOperation.h) 给出相同字段。
- 安全模型（按公开标准摘要，写卡时核对）：WirelessHART 使用 AES-128 CCM* 提供机密性与 MIC 完整性，涉及 Join Key、Network Key、Device Key 及单播/多播/广播会话密钥，会话密钥与 Nonce Counter 绑定并随加入/重键轮换；`WriteSessionOperation` 中的 Nonce Counter 与 SessionKeyCode 对应这一会话密钥下发/更新环节。网关代码同时包含 Network Manager 与 Security Manager 角色。

### 3. ISA100.11a（6LoWPAN / 骨干网 / AES-CCM*）

- 网络与骨干：[ISA100.11a-Gateway/AccessNode/IsaGw/BackBone/BackBoneCfg.h](上游原文/ISA100.11a-Gateway/AccessNode/IsaGw/BackBone/BackBoneCfg.h) 配置 `m_oBBIPv6`/`m_nBBPort`（BackBone IPv6/UDP 端口）、`m_oSMIPv6`/`m_nSMPort`（Security Manager/System Manager 地址）、`m_pu8BbrEUI64[8]`、`m_u8AppJoinKey[16]`（注释掉的 `m_u8DllJoinKey[16]` 与 `m_u8ProvisionKey[16]`）与 `m_u8SecurityManager[8]`；[BbrTypes.h](上游原文/ISA100.11a-Gateway/AccessNode/IsaGw/BackBone/BbrTypes.h) 中 `m_aAppJoinKey[16]` 位于配置结构。骨干以 IPv6/UDP 承载，[LowPANTunnel.cpp](上游原文/ISA100.11a-Gateway/AccessNode/IsaGw/BackBone/LowPANTunnel.cpp) 注释为 “Implements the Tunneling class between IPv6 <-> 6lowPAN”，包含 `Ccm.h`，并在本地密钥管理命令中解析 1 字节 `u8KeyID` 后调用 `SLME_DeleteKey(... u8KeyID, u8Type)`。
- CCM 实现：[ISA100.11a-Gateway/AccessNode/IsaGw/ISA100/Ccm.h](上游原文/ISA100.11a-Gateway/AccessNode/IsaGw/ISA100/Ccm.h) 声明 `Ccm` 类，注释 “Counter with CBC-MAC ( RFC 3610 - read before seeing the code)”，提供 `AuthEncrypt()` 与 `CheckAuthDecrypt()`，认证字段长度限制 `p_authFldSz<=16 && (!p_authFldSz || p_authFldSz>=4)`，AES 块大小 `AES_BLOCK_SZ 16`；[Ccm.cpp](上游原文/ISA100.11a-Gateway/AccessNode/IsaGw/ISA100/Ccm.cpp) 定义 `AES_ENCRYPT_BITS 128`、`AAD_MSG_SZ 2`，并注释 `M`（认证字段 3 bit）、`L`（长度字段 3 bit）、`K`（16 字节块密钥）、`Nonce`（15-L 字节）、消息与附加认证数据。
- ISA100.11a 标准摘要（写卡时核对）：在 IEEE 802.15.4 上采用 TDMA/信道跳变与 6LoWPAN 适配，系统由 System Manager、Security Manager、网关、骨干路由器和现场设备组成；链路层与传输层使用 AES-128 CCM* 保护，设备入网依赖 Join Key（代码中为 16 字节 App/Join Key）和密钥标识（KeyID），密钥更新/删除由安全管理器经骨干协议下发（`LowPANTunnel.cpp` 的 KeyID 与 SLME 调用对应此机制）。

### 4. HART 7 与两种工业无线机制对照

| 维度 | HART 7 有线 / HART-IP | WirelessHART（IEC 62591） | ISA100.11a（IEC 62734） |
| --- | --- | --- | --- |
| 物理/承载 | 4–20 mA 回路 FSK；HART-IP 承载于 UDP/TCP 5094 | IEEE 802.15.4 2.4 GHz | IEEE 802.15.4 2.4 GHz |
| 介质访问 | 主从轮询/突发（Burst） | TDMA 10 ms 时隙 + 信道跳变（IEC 62591） | TDMA/信道跳变 + 6LoWPAN 适配（标准摘要，写卡时核对） |
| 寻址与路由 | 短地址 1 字节/唯一地址 5 字节；点对点回路 | 设备标签/图路由（标准摘要） | IPv6/6LoWPAN，骨干 IPv6/UDP（`BackBoneCfg.h`） |
| 关键字段 | 前导、定界符、地址、命令、响应码、设备状态、校验和 | superframeId、timeslotIndex、channel、shared、peerAddress | KeyID、AppJoinKey[16]、CCM AuthEncrypt/CheckAuthDecrypt |
| 密钥/算法 | 无链路加密（依赖回路物理安全/网关） | 16 字节密钥、AES-128 CCM*、Nonce Counter 会话密钥 | 16 字节 Join/应用密钥、AES-128 CCM*、KeyID 与 SLME 密钥管理 |
| 观测入口 | HART-IP 字段、会话端口变化、设备状态/响应码 | 802.15.4 帧、TDMA 链路/会话操作日志、入网失败计数 | 骨干 IPv6/UDP 流量、Security Manager 日志、CCM 校验失败/密钥事件 |

### 5. 离线抓包与只读核对命令

服务：HART-IP（UDP/TCP 5094）与 IEEE 802.15.4 无线仪表 ｜ 端口：5094/udp、5094/tcp；后续会话端口动态 ｜ 动作：离线解析 HART-IP 会话/Pass Through 命令与 802.15.4 帧元数据 ｜ 工具：`tshark` ｜ 适用系统与版本：HART-IP；WirelessHART/ISA100.11a 无线承载；TShark 4.6.x ｜ 前提：仅授权实验台/镜像口被动抓包，不向仪表发送写命令、不做入网或密钥操作 ｜ 占位符：`<PCAP_FILE>` ｜ 证据状态：静态摘录

`tshark -r <PCAP_FILE> -Y 'hart_ip' -T fields -e frame.number -e ip.src -e ip.dst -e hart_ip.message_type -e hart_ip.message_id -e hart_ip.transaction_id -e hart_ip.msg_length`
条件：离线统计 HART-IP 会话发起、关闭、保活与 Pass Through 报文及事务 ID 时使用。
作用：输出 8 字节 HART-IP 头关键字段，便于识别多主站/异常会话来源与端口变化。

`tshark -r <PCAP_FILE> -Y 'hart_ip && hart_ip.message_id == 3' -T fields -e frame.number -e hart_ip.pt.command -e hart_ip.pt.response_code -e hart_ip.pt.device_status -e hart_ip.pt.checksum`
条件：需要从 HART-IP Pass Through 中提取 HART 命令、响应码、设备状态与校验和时使用。
作用：按消息 ID 3 过滤 Pass Through，输出命令级字段；只读解析，不生成响应帧。

`tshark -r <PCAP_FILE> -Y 'wpan' -T fields -e frame.number -e frame.len -e _ws.col.Info`
条件：授权实验台抓取到 IEEE 802.15.4 帧时，先查看帧长与摘要，再按具体 PAN/地址字段细分（字段名以 TShark 版本为准）。
作用：确认无线承载帧存在与时间分布，用于与网关入网/链路日志对齐。

### 6. 消息与密钥字段速查

| 对象 | 取值/字段 | 来源 |
| --- | --- | --- |
| HART-IP 端口 | 5094/udp、5094/tcp；会话后续端口动态 | `packet-hartip.c` 第 242–243 行、第 1292–1295 行 |
| 消息 ID | 0 会话发起、1 会话关闭、2 保活、3 透传 | `packet-hartip.c` 第 256–259 行 |
| 消息类型 | 0 请求、1 响应、2 发布、3 错误、15 NAK | `packet-hartip.c` 第 262–266 行 |
| 透传定界符帧类型 | 1 BACK、2 STX、6 ACK | `packet-hartip.c` 第 314–318 行 |
| 透传地址类型 | 0 轮询 1 字节、1 唯一 5 字节 | `packet-hartip.c` 第 328–332 行 |
| WirelessHART 时隙 | 250 ms 超帧 25 时隙，即 10 ms/时隙 | `TdmaTypes.h` `SuperframeLengthEnum` |
| 密钥长度 | WirelessHART/ISA100 代码中均为 16 字节 | `SecurityKey.h`、`BackBoneCfg.h` |

### 7. 记录字段与证据边界

- 实验台记录：`<PCAP_FILE>`、抓包接口/信道、仪表长地址或 EUI-64 的测试占位、入网/重键窗口；不写真实仪表位号与生产密钥。
- 离线核对记录：HART-IP 消息 ID/类型/事务 ID、Pass Through 命令/响应码/设备状态/校验和；802.15.4 PAN/地址/帧长；网关链路操作 superframeId/timeslotIndex/channel 与 C967 响应码；ISA100 KeyID、CCM 校验失败。
- 证据边界：本页未运行网关、未进行入网/密钥下发、未对真实无线仪表抓包；标准条款、HART 写命令号与 TDMA 计划以 IEC 62591、IEC 62734 与设备手册核对。

## 检测观测与核对清单

- 网络信号：HART-IP 5094 出现非 HMI/网关主机的 Session Initiate、Pass Through 写类命令、多个 Primary Host 竞争、频繁 Error/NAK 或事务 ID 异常；会话从 5094 切换到动态端口后缺少合法客户端关联；无线侧入网/重入网突增、TDMA `LinkAdded/Removed` 在非检修时段批量变化、时隙/信道/`shared` 属性与计划不一致、密钥更新或 KeyID 变更、CCM 校验失败与安全管理者拒绝日志；骨干出现非授权 IPv6/UDP 发往 Security Manager/System Manager 端口。
- 日志/事件字段：HART-IP 的 `hart_ip.message_type`/`message_id`/`transaction_id`、`hart_ip.pt.command`/`response_code`/`device_status`/`checksum`；WirelessHART 网关的会话操作（peerNonceCounter、SessionKeyCode、peerNickname/UniqueID）与链路操作（superframeId、timeslotIndex、channel、shared、C967 响应码）；ISA100 的 `KeyID`、SLME 密钥删除/更新、Join Key 配置审计、BackBone/SM IPv6 地址与端口、CCM AuthDecrypt 失败。
- 基线核对：维护 HART 主站/网关 IP 与 MAC 白名单、允许的命令集；核对 WirelessHART/ISA100 网络管理器/安全管理器的检修窗口、TDMA 计划、信道黑名单与密钥轮换周期；比对仪表台账（长地址/EUI-64/标签）与入网记录。
- 误报边界：仪表更换/电池耗尽后的正常重入网与密钥协商；网络管理器计划内时隙/信道重排；主备网关切换、Security/System Manager 主备同步；无线干扰触发的信道黑名单与重传；HART 突发模式（Burst）正常周期性 Publish；HART-IP 服务器按协议切换源端口。
- ATT&CK ID：写卡时核对（OT 检测入口见 [OT检测](../工控协议命令卡/OT检测.md)）。

## 相关

- [工业以太网与现场总线 README](README.md)、[PROFINET机制与识别.md](PROFINET机制与识别.md)、[EtherCAT帧与邮箱.md](EtherCAT帧与邮箱.md)、[PROFIBUS与ModbusRTU.md](PROFIBUS与ModbusRTU.md)。
- [OT检测.md](../工控协议命令卡/OT检测.md)、[安全边界.md](../工控协议命令卡/安全边界.md)、[测绘与分区.md](../工控协议命令卡/测绘与分区.md)。

## 来源与许可

- 来源：Wireshark（https://github.com/wireshark/wireshark），固定提交 `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`，许可 GPL-2.0-or-later（[上游原文/wireshark-hartip/COPYING](上游原文/wireshark-hartip/COPYING)）。
- 来源：WirelessHart-Gateway（https://github.com/ddidiy/WirelessHart-Gateway），固定提交 `892c7b836095a41388571c31c6779e51f0aa26a2`，许可 GPL v3（[上游原文/WirelessHart-Gateway/LICENSE.md](上游原文/WirelessHart-Gateway/LICENSE.md)）。
- 来源：ISA100.11a-Gateway（https://github.com/engalex/ISA100.11a-Gateway），固定提交 `b7cec42bffb4b0e9177323ebd10615bcdb7c6db5`，许可 GPL v3（[上游原文/ISA100.11a-Gateway/LICENSE.md](上游原文/ISA100.11a-Gateway/LICENSE.md)）。
- 取得时间：2026-12-24；非 MIT 上游独立归档，不并入自写 MIT 内容。HART 7、WirelessHART（IEC 62591）与 ISA100.11a（IEC 62734）标准原文未随库归档，标准条款与写类命令号写卡时按正式标准文本核对。
- 适用条件：仅用于授权实验台/隔离镜像口的被动抓包、离线解析、日志核对与检测观测设计；不向仪表发送写命令、不执行入网/配网/密钥操作、不干扰工业无线网络。
- 证据状态：静态摘录。
