# BACnet/IP 与 BACnet/SC 只读发现命令卡（R-DEEP-152）

服务：BACnet/IP（UDP 47808/0xBAC0）与 BACnet/SC ｜ 端口：UDP 47808；BACnet/SC 以实际配置的 TLS/TCP 端口为准 ｜ 动作：离线解析 BVLC/NPDU/APDU 并仅对授权仿真台做 Who-Is/ReadProperty 只读发现 ｜ 工具：`tshark`、`nmap`（`bacnet-info`）、`bacrp`/`bacwi`（bacnet-stack） ｜ 适用系统与版本：Wireshark/tshark 4.x（字段依固定提交解析器核对）；bacnet-stack 1.8.0；Linux/Windows 均可 ｜ 前提：仅限授权仿真台（如 bacnet-stack 示例设备/模拟器）或书面授权的隔离网段；禁止对生产楼控发送 WriteProperty/WritePropertyMultiple、subscribeCOV、DeviceCommunicationControl、ReinitializeDevice；只读发现前记录目标与时间窗 ｜ 占位符：`<CAPTURE_FILE>`、`<IFACE>`、`<SIM_HOST>`、`<DEVICE_INSTANCE>`、`<OBJECT_TYPE>`、`<OBJECT_INSTANCE>`、`<PROPERTY>` ｜ 证据状态：文档核对

## 1. 标题与范围

本卡对应 `RED-HANDOFF.md` 的 R-DEEP-152，是 [工控协议命令卡/BACnet.md](../../网络流量/IoT与OT安全/工控协议命令卡/BACnet.md)（R-OT-07）的补充：不替代既有端口/基础核查，而是给出“先离线解析已有抓包、再对自有仿真台做最小只读发现”的命令单元，并明确 COV 订阅与 WriteProperty 的禁止边界。协议封装、对象属性号与写权限机制见 [机制与源码拆解-BACnet.md](../楼宇自控/机制与源码拆解-BACnet.md)；门禁/HVAC 对象映射见 [门禁控制器与HVAC映射.md](../楼宇自控/拆解注释/门禁控制器与HVAC映射.md)。证据状态：**文档核对**（对照固定提交的 Wireshark/bacnet-stack 源码与工具用法，未在真实楼控设备执行）。

## 2. 机制与材料拆解（只读相关）

- BACnet/IP 帧首 4 字节为 BVLC：Type `0x81` + Function + Length（大端），随后为 NPDU 与 APDU。Wireshark 显示字段 `bvlc.type`、`bvlc.function`、`bvlc.length`（[packet-bvlc.c L1478-L1498](../楼宇自控/上游原文/wireshark/epan/dissectors/packet-bvlc.c#L1478-L1498)）；功能码 `0x0A Original-Unicast-NPDU`、`0x0B Original-Broadcast-NPDU`、`0x04 Forwarded-NPDU`、`0x05 Register-Foreign-Device`、`0x09 Distribute-Broadcast-To-Network`、`0x0C Secured-BVLL`（[packet-bvlc.c L106-L121](../楼宇自控/上游原文/wireshark/epan/dissectors/packet-bvlc.c#L106-L121)）。
- NPDU 控制字节决定是否存在 DNET/SNET、是否期待应答与优先级（[npdu.c L158-L209](../楼宇自控/上游原文/bacnet-stack/src/bacnet/npdu.c#L158-L209)）；显示字段 `bacnet.version`、`bacnet.control_*`、`bacnet.dnet/snet/hopc`（[packet-bacnet.c L1113-L1239](../楼宇自控/上游原文/wireshark/epan/dissectors/packet-bacnet.c#L1113-L1239)）。
- 只读用到的 APDU 服务：非确认 `who-Is` = choice 8（[packet-bacapp.c L3517-L3535](../楼宇自控/上游原文/wireshark/epan/dissectors/packet-bacapp.c#L3517-L3535)；编码为 `PDU_TYPE_UNCONFIRMED_SERVICE_REQUEST` + `SERVICE_UNCONFIRMED_WHO_IS`，见 [whois.c L52-L70](../楼宇自控/上游原文/bacnet-stack/src/bacnet/whois.c#L52-L70)），确认 `readProperty` = choice 12（[packet-bacapp.c L3439-L3468](../楼宇自控/上游原文/wireshark/epan/dissectors/packet-bacapp.c#L3439-L3468)）；显示字段 `bacapp.unconfirmed_service`、`bacapp.confirmed_service`、`bacapp.property_identifier`、`bacapp.invoke_id`（[packet-bacapp.c L16509-L16537](../楼宇自控/上游原文/wireshark/epan/dissectors/packet-bacapp.c#L16509-L16537)）。
- 禁止指令的识别：`bacapp.confirmed_service == 15`（writeProperty）、`16`（writePropertyMultiple）、`5`（subscribeCOV）、`28`（subscribeCOVProperty）、`17`（deviceCommunicationControl）、`20`（reinitializeDevice）。本卡命令只产生/解析 `8` 与 `12`（以及对应的 `ComplexACK`/`Error`/`Reject`/`Abort`），不发送上述服务。
- 设备版本/型号只读属性：`firmware-revision`=44、`model-name`=70、`object-identifier`=75、`object-type`=79、`vendor-identifier`=120（[packet-bacapp.c L4244-L4320](../楼宇自控/上游原文/wireshark/epan/dissectors/packet-bacapp.c#L4244-L4320)）；BACnet/SC 消息类型/控制位/头部选项见 [bvlc-sc.h L50-L136](../楼宇自控/上游原文/bacnet-stack/src/bacnet/datalink/bsc/bvlc-sc.h#L50-L136)。

## 3. 只读命令单元

`tshark -r <CAPTURE_FILE> -Y "bvlc" -T fields -e frame.time -e ip.src -e udp.srcport -e ip.dst -e udp.dstport -e bvlc.type -e bvlc.function -e bvlc.length`
条件：`<CAPTURE_FILE>` 为授权仿真台/隔离网段已有离线抓包；只读文件，不发包。
作用：按时间列出 BVLC 类型、功能与长度，先区分 BACnet/IP（`0x81`）、IPv6（`0x82`）与安全封装/SC 流量。

`tshark -r <CAPTURE_FILE> -Y "bacapp.unconfirmed_service == 8 || bacapp.unconfirmed_service == 0" -T fields -e frame.time -e ip.src -e ip.dst -e bacapp.unconfirmed_service -e bacnet.dnet -e bacnet.snet`
条件：抓包中已含 Who-Is/I-Am；离线统计。
作用：核对发现流量中的设备实例范围与路由字段，确认是否存在非预期网段的发现。

`tshark -r <CAPTURE_FILE> -Y "bacapp.confirmed_service == 12 || bacapp.confirmed_service == 14" -T fields -e frame.time -e ip.src -e ip.dst -e bacapp.confirmed_service -e bacapp.objectType -e bacapp.instance_number -e bacapp.property_identifier`
条件：离线解析 ReadProperty/ReadPropertyMultiple 请求，不重放。
作用：查看只读属性查询的对象/属性分布；若同一源主机枚举全部对象与固件/厂商属性，列为资产发现或异常扫描线索。

`tshark -r <CAPTURE_FILE> -Y "bacapp.confirmed_service == 15 || bacapp.confirmed_service == 16 || bacapp.confirmed_service == 5 || bacapp.confirmed_service == 28" -T fields -e frame.time -e ip.src -e ip.dst -e bacapp.confirmed_service -e bacapp.property_identifier`
条件：仅统计已有抓包中的写/订阅帧；**不执行、不重放这些帧**。
作用：识别异常写入或订阅线索，比对工程站/BMS 主机白名单与变更窗口。

`nmap -sU -p 47808 --script bacnet-info <SIM_HOST>`
条件：`<SIM_HOST>` 仅为授权仿真台（如 bacnet-stack 示例设备）的回环/私网/文档网段地址；`bacnet-info` 通过 Who-Is 与 Device 对象 ReadProperty 收集信息，不写对象。
作用：只读发现设备 ID、厂商/型号/固件版本、对象列表等；若脚本不可用或主机无响应，退回离线解析或 `bacrp` 单次读取，不用其他写入型工具替代。

`bacrp <DEVICE_INSTANCE> <OBJECT_TYPE> <OBJECT_INSTANCE> <PROPERTY> [array-index]`
条件：目标仅为授权仿真台的设备实例；`<PROPERTY>` 仅用只读属性（如 `firmware-revision`、`model-name`、`object-identifier`）；该工具为 bacnet-stack 的 ReadProperty 客户端，CLI 名称与参数以所装版本帮助为准。
作用：对单个对象执行一次 ReadProperty 以核对属性值与响应错误（Error/Reject/Abort），不发送 WriteProperty。

`bacwi`
条件：同机同网段仅连接授权仿真台时使用；读取返回的 I-Am 列表后立即退出。
作用：发出一次全局 Who-Is 发现；若 `bacnet.dnet`/`snet` 非 0 或出现未预期设备，停止后续查询并记录。

## 4. 预期输出与失败分支

- `tshark` 无输出：检查抓包是否包含 UDP 47808 流量、显示过滤字段拼写；若 `bvlc.type` 为 `0x82` 或为 `bscvlc` 协议，说明抓到的是 IPv6 或 BACnet/SC 流量，按相应字段解析，不要用 BACnet/IP 字段硬查。
- `bacnet-info`/`bacrp` 超时：可能是路由不通、BBMD 未转发、设备实例号错误、UDP 47808 被 ACL 阻断或目标仅支持 BACnet/SC；只记录失败，不将超时当作“不存在”。
- 返回 `Error`/`Reject`/`Abort`：ReadProperty 对不支持的对象/属性、数组索引越界或分段不支持会返回错误码；确认对象类型/实例后再判断，不循环扩大枚举。
- 发现大量 `Forwarded-NPDU` 或 `Register-Foreign-Device`：说明路径上存在 BBMD/外部设备注册，需记录 `bvlc.orig_source_addr`、`bvlc.reg_ttl`，并核对是否来自授权网段；不要修改 BDT/FDT。
- `bacnet-info` 输出设备固件版本较旧：仅作为版本核对线索，需对照厂商公告与变更单，不据此直接认定被入侵。

## 5. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 授权网段外的 Who-Is 发现 | `bacapp.unconfirmed_service == 8`，源 IP、目标端口 47808，`bvlc.function == 0x0B` 或 `0x0A`；交换机/防火墙日志 | 工程调试、控制器重启、既有 BMS 轮询会持续发现；需要基线源主机与时间窗 | 写卡时核对 |
| 非工程主机 ReadProperty 批量枚举 | `bacapp.confirmed_service == 12/14`、`bacapp.objectType`/`bacapp.instance_number` 遍历、`bacapp.property_identifier` 含 44/70/120、请求频率 | 监控平台会读到大量对象；关注“新增源主机”“非工作时段”“全对象遍历”组合 | 写卡时核对 |
| 未经授权的 WriteProperty/COV 订阅 | `bacapp.confirmed_service == 15/16/5/28`、目标对象与属性（85/81/87 等）、随后 ACK/Error；设备侧变更告警 | 时间表/群控会合法写设定值；需对照变更单与对象白名单 | 写卡时核对 |
| BBMD 配置与外部注册异常 | `bvlc.function == 0x01/0x04/0x05/0x08/0x09`、`bvlc.reg_ttl`、`bvlc.fdt_ip/port`、`bvlc.orig_source_addr`；BBMD 日志 | 远程站点/NAT 接入、BBMD 重启与合法外设注册 | 写卡时核对 |
| BACnet/SC 连接/证书异常 | `bscvlc.function == 0x06/0x07` 及 `bscvlc.control_*`；SC Hub/TLS 证书日志、设备 UUID 与 VMAC 清单 | 证书更新、HA 切换与短暂断线均会重连；按 UUID 而非 VMAC 追踪 | 写卡时核对 |

核对清单：操作前书面确认仿真台地址、设备实例与授权时间窗；所有真实流量只离线解析，实时抓包只接在隔离仿真台镜像口；记录 `bvlc.function`、`bacnet.control_*`、APDU service choice、对象/属性/索引与响应类型；禁止发送 WriteProperty、WritePropertyMultiple、subscribeCOV、读内存/诊断类服务与设备重启类服务；核对 BBMD/FDT 表项是否定期导出与比对、BACnet 与 IT 网络间 ACL、BACnet/SC 是否启用及证书有效期；测试后停止抓包并保存或脱敏记录。ASHRAE 135 正本条款、厂商 PICS 与 ATT&CK for ICS 条目写卡时核对。

## 6. 来源与许可

- 来源项目：Wireshark，<https://github.com/wireshark/wireshark>；固定提交 `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`；取得时间 2026-12-24；许可 GPL-2.0-or-later（[../楼宇自控/上游原文/wireshark/COPYING](../楼宇自控/上游原文/wireshark/COPYING)）。引用文件：`packet-bvlc.c`、`packet-bacnet.c`、`packet-bacapp.c`。
- 来源项目：bacnet-stack，<https://github.com/bacnet-stack/bacnet-stack>；固定标签 `bacnet-stack-1.8.0`，提交 `2b3179bee7699482a88a0638dd4bf514213d5acc`；取得时间 2026-12-24；许可 GPL-2.0-or-later WITH GCC-exception-2.0（部分文件为 MIT，见 [../楼宇自控/上游原文/bacnet-stack/README.md](../楼宇自控/上游原文/bacnet-stack/README.md) 与各文件头 SPDX）。引用文件：`bvlc.h`、`npdu.c`、`whois.c`、`bvlc-sc.h`。
- 上游原文说明与校验：[../楼宇自控/上游原文/README.md](../楼宇自控/上游原文/README.md)、[../楼宇自控/上游原文/SHA256SUMS.txt](../楼宇自控/上游原文/SHA256SUMS.txt)。未取得材料：ASHRAE 135 / ISO 16484-5 规范正文（收费）；`bacnet-info` 脚本与 `bacrp`/`bacwi` CLI 源码未归档（工具行为以所装版本帮助与 nmap 文档为准）；未在真实的 BACnet 设备或仿真台运行上述命令；ATT&CK ID 与标准条款号写卡时核对。
- 适用条件：仅限自有/授权仿真台与隔离网段，禁止生产写入、禁止 COV 订阅与设备控制类服务；不包含真实楼宇地址、设备实例或凭据。第三方材料独立归档，不并入自写 MIT 内容；本卡自写部分采用 MIT 许可。证据状态：**文档核对**。
