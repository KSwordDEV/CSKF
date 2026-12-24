# BACnet/IP 与 BACnet/SC 报文结构与读写权限拆解（R-DEEP-152）

## 1. 标题与范围

本文对应 `RED-HANDOFF.md` 的 R-DEEP-152，深化既有 [BACnet 命令卡](../../网络流量/IoT与OT安全/工控协议命令卡/BACnet.md)（R-OT-07），拆解 BACnet/IP（Annex J，UDP 47808）的 BVLC/NPDU/APDU 三层封装、Who-Is/I-Am 发现、ReadProperty 只读读取、COV 订阅通知与 WriteProperty 的对象/优先级/Out_Of_Service 权限边界，并对照 BACnet/SC（Secure Connect）的 BVLC-SC 消息类型与头部选项。BACnet 标准正文 ASHRAE 135 / ISO 16484-5 为收费文本，本文**未取得规范原文**；机制取自固定提交的 Wireshark 解析器（`packet-bvlc.c`、`packet-bacnet.c`、`packet-bacapp.c`）与 bacnet-stack 源码（`bvlc.h`、`npdu.c`、`whois.c`、`cov.c`、`h_wp.c`、`bvlc-sc.h`），行号为本地归档文件行号。适用范围：仅限授权仿真台或自有隔离网段的抓包核对与只读发现；**禁止向生产楼控网络发送 WriteProperty/COV 订阅等写入或订阅请求**。证据状态：**静态摘录**。

## 2. BACnet/IP：BVLC、BBMD 与 UDP 47808

- 默认端口：Wireshark [packet-bvlc.c L24-L26](上游原文/wireshark/epan/dissectors/packet-bvlc.c#L24-L26) 定义 `BVLC_UDP_PORT 0xBAC0`（47808，即 BAC0 十六进制）；`packet-bvlc.c L214` 将 BVLL 类型 `0x81` 标为 `BACNET_IP_ANNEX_J`（L215 的 `0x82` 为 IPv6 Annex U）。显示字段 `bvlc.type`、`bvlc.function`、`bvlc.length`（L1478-L1498）。
- BVLC 帧头为 **Type(1) + Function(1) + Length(2，大端，整帧长度) + 载荷**。功能码在 [packet-bvlc.c L106-L121](上游原文/wireshark/epan/dissectors/packet-bvlc.c#L106-L121) 与 [bacnet-stack/bvlc.h L32-L45](上游原文/bacnet-stack/src/bacnet/datalink/bvlc.h#L32-L45) 一致：

| 功能码 | 名称（Wireshark / bvlc.h） | 含义与只读关注点 |
| --- | --- | --- |
| `0x00` | BVLC-Result | 对 BDT/FDT 操作的应答结果（结果码 `0x0010`–`0x0060`，bvlc.h L53-L60） |
| `0x01`–`0x03` | Write/Read-Broadcast-Distribution-Table(-Ack) | 读写 **BDT**（BBMD 间广播分发表）；写操作为高影响管理面 |
| `0x04` | Forwarded-NPDU | BBMD 转发远端 NPDU，附带原始源 B/IP 地址；显示字段 `bvlc.fwd_ip/port`、`bvlc.orig_source_addr/port` |
| `0x05`–`0x08` | Register/Read/Delete Foreign-Device-Table | 外部设备向 BBMD 注册并带 TTL，形成 **FDT**；显示 `bvlc.fdt_*`、`bvlc.reg_ttl` |
| `0x09` | Distribute-Broadcast-To-Network | BBMD 分发广播 |
| `0x0A` | Original-Unicast-NPDU | 普通单播 NPDU（只读发现/ReadProperty 的主要承载） |
| `0x0B` | Original-Broadcast-NPDU | 普通广播 NPDU（Who-Is 常用） |
| `0x0C` | Secured-BVLL（bvlc.h `BVLC_SECURE_BVLL=12`） | 安全封装的 BVLL；Wireshark 在 L731-L749 处尝试解安全包装，未解密则落到 data 解析器 |

（Wireshark 对同一功能码 0x0C 在 `bvlc.function` 中显示 `Secured-BVLL`，而 `bvlc-sc` 的 0x0C 是另一种协议 `Proprietary-Message`，排障时先看 `bvlc.type` 与端口，不要把两者混为一谈。）BBMD/BDT/FDT 是 BACnet/IP 跨子网广播的关键设施，也是“从未授权主机注册外部设备或改写 BDT”的检测重点；只读核对只需观察 `bvlc.function` 与 `bvlc.reg_ttl` 等字段，不改写任何表项。

## 3. NPDU：网络层控制字节与路由字段

bacnet-stack 的 `npdu_encode_pdu`（[npdu.c L142-L250](上游原文/bacnet-stack/src/bacnet/npdu.c#L142-L250)）逐字节给出 NPDU 头：首字节为协议版本（`npdu[0] = npdu_data->protocol_version`），第二字节控制位：

```c
npdu[1] = 0;
if (npdu_data->network_layer_message) npdu[1] |= BIT(7);   /* 网络层消息，存在 Message Type */
if (dest && dest->net)                 npdu[1] |= BIT(5);   /* 存在 DNET/DLEN/Hop Count */
if (src && src->net && src->len)       npdu[1] |= BIT(3);   /* 存在 SNET/SLEN/SADR */
if (npdu_data->data_expecting_reply)   npdu[1] |= BIT(2);   /* 期待应答 */
npdu[1] |= (npdu_data->priority & 0x03);                    /* 00 正常、01 紧急、10 关键设备、11 生命安全 */
```

- 控制字节 bit 6/4 保留为 0（npdu.c L174、L183）；bit 5 置位时后接 DNET(2)、DLEN(1)、DADR(DLEN，DLEN=0 表示广播 MAC)、Hop Count(1)；bit 3 置位时后接 SNET(2)、SLEN(1)、SADR(SLEN)；`data_expecting_reply` 说明报文期待应答（Confirmed-Request 或网络层应答），最后是 APDU 或网络层消息（类型见 `bacnet.mesgtyp`）。Wireshark 对应显示字段 `bacnet.version`、`bacnet.control`、`bacnet.control_net/dest/src/expect/prio_high/prio_low`、`bacnet.dnet`、`bacnet.dlen`、`bacnet.snet`、`bacnet.slen`、`bacnet.hopc`、`bacnet.mesgtyp`（[packet-bacnet.c L1113-L1239](上游原文/wireshark/epan/dissectors/packet-bacnet.c#L1113-L1239)）。
- 路由排障：看到 `bacnet.control_dest=1` 或 `bacnet.snet` 非 0，说明报文经过 BACnet 路由器/子网；仅凭源 IP 判断“谁在读写”会漏掉经路由/BBMD 转发的原始源，需同时看 `bvlc.orig_source_addr`、NPDU 源网络与 Wireshark 解析出的原始发送者。

## 4. APDU：确认/非确认服务与对象属性

APDU 紧随 NPDU（或网络层消息头）之后。Wireshark 解析器在 `packet-bacapp.c` 中维护服务 choice 表：

- **非确认服务请求**（`BACnetUnconfirmedServiceChoice`，[packet-bacapp.c L3517-L3535](上游原文/wireshark/epan/dissectors/packet-bacapp.c#L3517-L3535)）：`0 i-Am`、`1 i-Have`、`2 unconfirmedCOVNotification`、`6 timeSynchronization`、`7 who-Has`、`8 who-Is`、`9 utcTimeSynchronization`、`10 writeGroup`、`13 who-am-I`、`14 you-are` 等。**Who-Is（8）** 的编码在 bacnet-stack `whois_encode_apdu`（[whois.c L52-L70](上游原文/bacnet-stack/src/bacnet/whois.c#L52-L70)）：首字节为 `PDU_TYPE_UNCONFIRMED_SERVICE_REQUEST`，第二字节为 `SERVICE_UNCONFIRMED_WHO_IS`，其后可选 `low_limit`/`high_limit` 两个上下文标签 0/1 的无符号整数限定设备实例范围（解码见 L82-L124）。无范围参数即全局发现；I-Am 由设备以非确认响应广播/单播返回，包含对象标识符、最大 APDU 长度、分段、厂商 ID 等。
- **确认服务请求**（`BACnetConfirmedServiceChoice`，[packet-bacapp.c L3439-L3468](上游原文/wireshark/epan/dissectors/packet-bacapp.c#L3439-L3468)）：`1 confirmedCOVNotification`、`5 subscribeCOV`、`12 readProperty`、`13 readPropertyConditional`、`14 readPropertyMultiple`、`15 writeProperty`、`16 writePropertyMultiple`、`17 deviceCommunicationControl`、`20 reinitializeDevice`、`26 i-Am`（服务支持位图用词）、`28 subscribeCOVProperty`、`35 readRange`、`37 lifeSafetyOperation` 等。Wireshark 显示字段 `bacapp.confirmed_service`、`bacapp.unconfirmed_service`（L16533/L16537）、`bacapp.invoke_id`（L16521）、`bacapp.property_identifier`（L16509）。
- **ReadProperty（12）** 是确认服务：请求包含对象标识符（object-type + object-instance）、属性标识符、可选数组索引；设备返回 `ComplexACK` 携带属性值，或 `Error`/`Reject`/`Abort`。只读发现只使用 ReadProperty（以及 ReadPropertyMultiple、Who-Is），不触发写路径。
- **属性号**（Wireshark `BACnetPropertyIdentifier` 表，[packet-bacapp.c L4244-L4431](上游原文/wireshark/epan/dissectors/packet-bacapp.c#L4244-L4431)）：`44 firmware-revision`、`70 model-name`、`75 object-identifier`、`79 object-type`、`81 out-of-service`、`85 present-value`、`87 priority-array`、`120 vendor-identifier`、`226 door-alarm-state`、`231 door-status`、`233 lock-status`。只读核对可利用这些属性识别设备型号/固件版本与门禁对象状态；属性号与对象类型的组合语义以 ASHRAE 135 对象定义为准。

## 5. COV 与 WriteProperty 状态机及权限边界

### 5.1 COV（Change of Value）

`cov.c`（[cov.c L17-L82](上游原文/bacnet-stack/src/bacnet/cov.c#L17-L82)）定义 COV 订阅/通知结构：`BACnetCOVSubscription` 包含 `recipient`（接收进程/设备）、`monitored-property-reference`、`issue-confirmed-notifications`（Boolean）、`time-remaining`（Unsigned）与可选 `cov-increment`（Real，仅数值属性）。`cov_subscription_encode`（L41-L82）按上下文标签 `[0]`–`[4]` 依次编码。标准语义下，设备在监视属性变化超过增量或周期性到期后发送 `UnconfirmedCOVNotification`(2) 或 `ConfirmedCOVNotification`(1)；`subscribeCOV`(5) 与 `subscribeCOVProperty`(28) 可注册/续订/取消订阅。

- 检测含义：COV 订阅会持续把对象值（如门状态、温度、设定值）推向订阅者，既是被动收集数据的高效途径，也会在设备上留下订阅表与周期流量。**本批次禁止在生产设备上发起 subscribeCOV**；仿真台上可用抓包观察已有 COV 通知字段（`bacapp.unconfirmed_service==2`、`bacapp.confirmed_service==5`）。
- 注意 `unconfirmedCOVNotification` 是设备主动发出的，不等于有人刚刚订阅；判定未授权订阅需找 `subscribeCOV` 请求与订阅者地址，而不是只看通知。

### 5.2 WriteProperty 权限与响应分支

`handler_write_property`（[h_wp.c L65-L180](上游原文/bacnet-stack/src/bacnet/basic/service/h_wp.c#L65-L180)）是 bacnet-stack 的确认写服务处理函数：解码请求后调用 `Device_Write_Property`，成功返回 `SimpleACK`（L143-L147），失败按错误码走 `Abort`/`Reject`/`Error`（L152-L169）：

```c
if (service_len == 0) {
    wp_data.error_code = ERROR_CODE_REJECT_MISSING_REQUIRED_PARAMETER;
    len = BACNET_STATUS_REJECT;
} else if (service_data->segmented_message) {
    wp_data.error_code = ERROR_CODE_ABORT_SEGMENTATION_NOT_SUPPORTED;
    len = BACNET_STATUS_ABORT;
} else {
    wp_data.error_class = ERROR_CLASS_PROPERTY;
    wp_data.error_code = ERROR_CODE_SUCCESS;
    len = wp_decode_service_request(service_request, service_len, &wp_data);
}
```

（为便于阅读省略了各分支的 `debug_print` 调用；原始行见 h_wp.c L105-L118。）

写权限由**对象/属性实现**决定，常见约束：
- 请求中的优先级（1–16）与 `priority-array`（属性 87）配合：可命令属性按优先级写入，可被 `relinquish`（写 NULL）释放；不可命令属性写 NULL 或无效优先级会被拒绝。
- `out-of-service`（属性 81）为 true 时，Present_Value 可与物理输入/执行器解耦，写入只改内存值而不驱动现场；把真实空调/阀值写入 `out-of-service` 为 false 的对象会直接改变物理输出，因此生产环境必须视为高风险写。
- 不同对象有专属拒绝条件：例如门禁 `Access_Door` 对 `Door_Status`/`Lock_Status`/`Door_Alarm_State` 等属性的写入、`priority=6` 的保留语义等，详见 [门禁控制器与HVAC映射.md](拆解注释/门禁控制器与HVAC映射.md)。
- BACnet/IP 本身（Annex J）不提供内建用户认证/加密，权限仅取决于设备对象实现与网络可达性；`Device_Write_Property` 返回不同的 Error Class/Code（property/object/services/resource 等）本身就是“对象存在但拒绝写”的探测信号。**只读核对不应尝试 WriteProperty 来测试权限**；需要权限评估时在仿真台或查阅设备工程文档/PICS 完成。

### 5.3 BACnet/SC（Secure Connect）

[bvlc-sc.h](上游原文/bacnet-stack/src/bacnet/datalink/bsc/bvlc-sc.h) 给出 BACnet/SC 的 BVLC-SC 头定义：

- 常量（L20-L43）：`BVLC_SC_NPDU_SIZE` 默认 **1440**（可编译覆盖），最大 NPDU 长度 `61327`（Table 6-1），`BVLC_SC_VMAC_SIZE 6`（6 字节虚拟 MAC），`BVLC_SC_UUID_SIZE 16`（16 字节设备 UUID，RFC 4122，设备生命周期内不变，L104-L118），`BSC_PRE` 为两个 VMAC 长度（前导头）。
- 消息类型（`BVLC_SC_Message_Type`，L50-L64）：`RESULT=0x00`、`ENCAPSULATED_NPDU=0x01`、`ADDRESS_RESOLUTION=0x02`、`ADDRESS_RESOLUTION_ACK=0x03`、`ADVERTISEMENT=0x04`、`ADVERTISEMENT_SOLICITATION=0x05`、`CONNECT_REQUEST=0x06`、`CONNECT_ACCEPT=0x07`、`DISCONNECT_REQUEST=0x08`、`DISCONNECT_ACK=0x09`、`HEARTBEAT_REQUEST=0x0A`、`HEARTBEAT_ACK=0x0B`、`PROPRIETARY_MESSAGE=0x0C`。Wireshark `bscvlc_function_names`（[packet-bvlc.c L123-L138](上游原文/wireshark/epan/dissectors/packet-bvlc.c#L123-L138)）与之一一对应。
- 控制位（L70-L73，Wireshark L223-L227 同理）：`DATA_OPTIONS`(bit0)、`DEST_OPTIONS`(bit1)、`DEST_VADDR`(bit2)、`ORIG_VADDR`(bit3)。头部选项位（L79-L82，Wireshark L255-L268）：`MORE`(bit7)、`MUST_UNDERSTAND`(bit6)、`DATA`(bit5)，类型掩码低 5 位；选项类型（L129-L136）：`SECURE_PATH=1`、`HELLO=2`、`IDENTITY=3`、`HINT=4`、`TOKEN=5`、`PROPRIETARY=31`；Wireshark 显示 `bscvlc.*`（如 `bscvlc.control_data_option`、`bscvlc.control_dest_address`）与头部选项字段。
- 语义边界：BACnet/SC 以 VMAC 寻址、以 UUID 标识设备、通过 `Connect-Request/Accept` 建立直接连接或经 SC Hub 转发，并使用 TLS 保护（TLS 1.3/证书链细节以 ASHRAE 135 正本为准，本文未取得规范正文）；广播 VMAC 固定为 `FF:FF:FF:FF:FF:FF`，全零 VMAC 保留为未知（bvlc-sc.h L85-L95）。因此“抓到 BACnet/SC 密文”不等于能读出对象：审计应记录连接建立（`CONNECT_REQUEST`）、证书/身份与 Hub 日志，而不是尝试解密生产流量。

## 6. 只读核对命令单元

只读发现命令与失败分支见独立命令卡 [BACnet只读发现.md](../命令卡/BACnet只读发现.md)；本文仅列机制核对要点：

`tshark -r <CAPTURE_FILE> -Y "bvlc" -T fields -e bvlc.type -e bvlc.function -e bvlc.length`
条件：`<CAPTURE_FILE>` 来自授权仿真台或自有隔离网段的离线抓包，不执行实时发包。
作用：统计 BVLC 类型/功能与长度，先判断是 BACnet/IP（`bvlc.type==0x81`）还是 IPv6/SC 流量。

`tshark -r <CAPTURE_FILE> -Y "bacapp.unconfirmed_service == 8 || bacapp.confirmed_service == 12" -V`
条件：仅离线解析；`who-Is`（8）与 `readProperty`（12）均为现有流量，不在生产中主动发送。
作用：核对设备发现与只读属性查询；若出现 `bacapp.confirmed_service == 15`（writeProperty）或 `5`/`28`（subscribeCOV*），只记录来源与目标，不重放。

## 7. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 全网广播 Who-Is / 大范围发现 | Wireshark `bacapp.unconfirmed_service == 8`，源 IP/端口、`bacnet.dnet/snet`、`bvlc.function == 0x0B`；网关/交换机镜像流 | 楼控投运、控制器重启、运维扫描工具会周期性 Who-Is；需结合源主机清单与时间窗 | 写卡时核对 |
| 异常主机 ReadProperty/ReadPropertyMultiple 枚举设备属性 | `bacapp.confirmed_service == 12/14`、`bacapp.property_identifier`（44/70/120 等）、`bacapp.invoke_id`、目标 `bacnet.dnet`；工程站访问日志 | BACnet 监控平台与 BMS 正常轮询极频繁；区分依据是源主机、对象范围（是否遍历全部对象/设备）与授权变更 | 写卡时核对 |
| WriteProperty 或订阅请求出现在非工程时段/非工程主机 | `bacapp.confirmed_service == 15/16/5/28`，`bacapp.property_identifier`（85/81/87 等），随后 SimpleACK/Error/Abort 响应 | 时间表/群控系统会合法写入设定值与场景；需与变更单、BMS 策略、对象白名单比对 | 写卡时核对 |
| BBMD/外设注册与 BDT/FDT 变更 | `bvlc.function` 为 `0x01`–`0x09`，`bvlc.reg_ttl`、`bvlc.fdt_ip/port`、`bvlc.orig_source_addr`；BBMD 管理日志 | NAT/远程站点接入、BBMD 重启、合法外设注册会产生这些帧；需核对设备清单与 TTL | 写卡时核对 |
| BACnet/SC 连接与身份异常 | `bscvlc.function`（`0x06 Connect-Request` 等）、`bscvlc.control_*`、SC Hub/证书日志、设备 UUID/VMAC 清单 | 证书轮换、重新连接、HA 切换会重连；VMAC 可变而 UUID 不变，应优先按 UUID 追踪 | 写卡时核对 |
| 设备固件/型号集中在异常版本 | ReadProperty 返回的 `firmware-revision`(44)、`model-name`(70)、`vendor-identifier`(120)；资产基线 | 不同批次设备固件不一属常态；版本是资产线索而非攻击证据，需对照厂商安全公告 | 写卡时核对 |

核对清单：只在授权仿真台（如 `bacnet-stack` 示例设备/模拟器）或自有隔离网段操作；记录 `bvlc.type/function`、源/目的 IP 与端口、NPDU 控制位与路由字段、APDU 服务 choice、对象/属性标识与时间窗；禁止发送 WriteProperty、writePropertyMultiple、subscribeCOV、DeviceCommunicationControl、ReinitializeDevice；核对 BBMD/FDT 白名单、BACnet/SC 是否启用及证书有效性、BACnet 网段与 IT 网段之间的 ACL；不保存生产敏感数据，不将抓包外传。ASHRAE 135 条款号、对象属性权限细节与设备 PICS 写卡时核对。

## 8. 来源与许可

- 来源项目：Wireshark，<https://github.com/wireshark/wireshark>；固定提交 `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`；取得时间 2026-12-24；许可 GPL-2.0-or-later（[wireshark/COPYING](上游原文/wireshark/COPYING)）。引用文件：`packet-bvlc.c`、`packet-bacnet.c`、`packet-bacapp.c`（`packet-mbtcp.c` 用于 Modbus 对照）。
- 来源项目：bacnet-stack，<https://github.com/bacnet-stack/bacnet-stack>；固定标签 `bacnet-stack-1.8.0`，提交 `2b3179bee7699482a88a0638dd4bf514213d5acc`；取得时间 2026-12-24；许可 GPL-2.0-or-later WITH GCC-exception-2.0（部分文件头标注 MIT，见 [bacnet-stack/README.md](上游原文/bacnet-stack/README.md) 及文件头 SPDX 行）。引用文件：`src/bacnet/datalink/bvlc.h`、`src/bacnet/npdu.c`、`src/bacnet/whois.c`、`src/bacnet/cov.c`、`src/bacnet/basic/service/h_wp.c`、`src/bacnet/datalink/bsc/bvlc-sc.h`。
- 上游原文说明与校验：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。未取得材料：ASHRAE 135 / ISO 16484-5 规范正文（收费）；未执行真实 BACnet 设备发现/读写，未在仿真台发包或解密 BACnet/SC；BACnet/SC 的 TLS/证书与 Hub 细节未从归档源码核对。第三方材料独立归档，不并入自写 MIT 内容；本文自写部分采用 MIT 许可。证据状态：**静态摘录**（读取固定提交解析器与栈源码，未运行设备）。
