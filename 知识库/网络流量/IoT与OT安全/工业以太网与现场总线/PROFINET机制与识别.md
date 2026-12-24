# PROFINET DCP/RT/IRT 机制与识别（R-DEEP-019）

范围：PROFINET v2.4（IEC 61158/61784 CPF 3）的 DCP 发现与基本配置、RT 实时帧布局、IRT/同步相关字段线索、GSDML 设备描述与工程端口核对方法，并给出被动抓包与离线识别步骤。EtherNet/IP 见既有 [EtherNetIP.md](../工控协议命令卡/EtherNetIP.md)，通用工控测绘与检测见 [测绘与分区](../工控协议命令卡/测绘与分区.md)、[OT检测](../工控协议命令卡/OT检测.md)、[安全边界](../工控协议命令卡/安全边界.md)。

安全边界：仅授权实验台或隔离镜像口，优先被动抓包与离线解析；DCP Set 可修改站点名、IP、DHCP 或触发恢复出厂并中止 AR，不得对生产设备发送；RT/IRT 承载实时过程数据，主动注入可能影响执行器输出。

## 机制与材料拆解

### 1. DCP（二层发现与基本配置）

- [p-net/src/common/pf_dcp.c](上游原文/p-net/src/common/pf_dcp.c) 第 17–38 行注释明确 `DCP runs over Ethernet layer 2 (not IP or UDP)`，主要消息为 GET、SET、IDENTIFY、HELLO；第 51–68 行定义常量：`PF_DCP_SERVICE_GET 0x03`、`PF_DCP_SERVICE_SET 0x04`、`PF_DCP_SERVICE_IDENTIFY 0x05`、`PF_DCP_SERVICE_HELLO 0x06`，服务类型 `REQUEST 0x00`、`SUCCESS 0x01`、`NOT_SUPPORTED 0x05`；FrameID 为 `0xfefc`（HELLO）、`0xfefd`（GET/SET）、`0xfefe`（IDENTIFY 请求）、`0xfeff`（IDENTIFY 响应）。
- Wireshark [packet-pn.h](上游原文/wireshark-profinet/plugins/epan/profinet/packet-pn.h) 第 20–23 行给出相同 FrameID 常量：`FRAME_ID_DCP_HELLO 0xfefc`、`FRAME_ID_DCP_GETORSET 0xfefd`、`FRAME_ID_DCP_IDENT_REQ 0xfefe`、`FRAME_ID_DCP_IDENT_RES 0xfeff`。
- DCP 报文结构（`pf_dcp.c` 第 80–95 行）：`pf_dcp_header_t` 字段 `service_id`（1 字节）、`service_type`（1）、`xid`（4）、`response_delay_factor`（2）、`data_length`（2），共 `PF_DCP_HEADER_SIZE 10`；每个 block 头 `pf_dcp_block_hdr_t` 为 `option`（1）、`sub_option`（1）、`block_length`（2），共 `PF_DCP_BLOCK_HDR_SIZE 4`。
- [p-net/src/common/pf_dcp.h](上游原文/p-net/src/common/pf_dcp.h) 第 26–93 行定义 option/sub-option：`PF_DCP_OPT_IP`（`IP_MAC 0x01` 只读、`IP_PAR 0x02` 读写、`IP_SUITE 0x03`）、`PF_DCP_OPT_DEVICE_PROPERTIES`（`VENDOR 0x01`、`NAME 0x02` 读写、`ID 0x03`、`ROLE 0x04`、`OPTIONS 0x05`、`ALIAS 0x06` 仅过滤、`INSTANCE/OEM_ID/GATEWAY` 可选）、DHCP 子项及 `CONTROL`（`START 0x01`/`STOP`/`SIGNAL`/`RESPONSE`/`FACTORY_RESET` 写操作）。
- 响应延迟：`pf_dcp.c` 第 28–31 行注释 “Responses to IDENTIFY are delayed (by an amount calculated from the MAC address), as many devices might respond to the same request”，并说明 SAM（Source Address）只使用一个远端 MAC、计时器 3 秒；因此广播 Identify 出现多设备错峰响应是协议设计，不应直接当成扫描证据。
- 身份与复位：`p-net/include/pnet_api.h` 第 1613 行 `PNET_STATION_NAME_MAX_SIZE (241)`；第 370–371 行定义 `PNET_ERROR_CODE_2_ABORT_DCP_STATION_NAME_CHANGED 0x1f` 与 `PNET_ERROR_CODE_2_ABORT_DCP_RESET_TO_FACTORY 0x20`，表示 DCP 修改站点名或恢复出厂会导致 AR 中止。[p-net/src/device/pf_cmina.c](上游原文/p-net/src/device/pf_cmina.c) 的 `pf_cmina_set_default_cfg()`（第 159 行起）按 `reset_mode` 设置默认配置、将 `device_role` 置为 `1`（PNIO Device），并在第 282–298 行按 ResetToFactory 行为重置应用参数与 SNMP 数据。
- Wireshark [packet-pn-dcp.c](上游原文/wireshark-profinet/plugins/epan/profinet/packet-pn-dcp.c) 注册 `pn_dcp.service_id`、`pn_dcp.service_type`、`pn_dcp.xid`、`pn_dcp.response_delay`、`pn_dcp.data_length`、`pn_dcp.option`、`pn_dcp.suboption`、`pn_dcp.block_length`、`pn_dcp.block_error` 等字段，用于离线区分发现、读写与不支持响应。

### 2. RT 实时帧与 IRT/同步线索

- [p-net/src/common/pf_ppm.c](上游原文/p-net/src/common/pf_ppm.c) 的 `pf_ppm_init_cr_config()`（第 236 行起）预计算 RT 发送帧偏移：`buffer_pos = 2*sizeof(pnet_ethaddr_t) + vlan_size + sizeof(uint16_t) + sizeof(uint16_t)`，注释说明帧头含目的/源 MAC、4 字节 VLAN 标签、FrameID 等；第 175–176 行以 `pf_put_uint16(true, frame_id, &buf, &pos)` 写入 FrameID。按 `c_sdu_length` 依次追加周期计数器、数据状态与传输状态：
  - `cycle_counter_offset = buffer_pos + c_sdu_length`（2 字节）；
  - `data_status_offset = buffer_pos + c_sdu_length + 2`（1 字节）；
  - `transfer_status_offset = buffer_pos + c_sdu_length + 3`（1 字节）；
  - `buffer_length = buffer_pos + c_sdu_length + 4`。
- 数据状态位：`p_ppm->data_status` 初始置位 `PNET_DATA_STATUS_BIT_DATA_VALID` 与 `PNET_DATA_STATUS_BIT_STATION_PROBLEM_INDICATOR`，AR 为 Primary 时再置位 `PNET_DATA_STATUS_BIT_STATE`（第 283–289 行）；发送周期 `control_interval = (send_clock_factor * reduction_ratio * 1000U) / 32U` 微秒（第 291–294 行）。
- Wireshark [packet-pn-rt.c](上游原文/wireshark-profinet/plugins/epan/profinet/packet-pn-rt.c) 第 33 行 `PROFINET_UDP_PORT 0x8892`；DFP 子帧 FrameID 允许范围 `0x0100–0x3FFF`（第 394–395 行），FRAG_PDU 范围 `0xFF80–0xFF8F`（第 549–550 行）；注册字段包括 `pn_rt.frame_id`、`pn_rt.cycle_counter`、`pn_rt.ds`（含 `ds_valid`/`ds_operate`/`ds_primary`/`ds_redundancy`）、`pn_rt.transfer_status`、`pn_rt.sf`，以及安全扩展 `pn_rt.security_meta_data`/`pn_rt.security_data` 等（第 42–72 行、过滤字段注册）。
- IRT 与同步：p-net 上述代码覆盖 RT 发送与 VLAN 优先级处理，IRT 等时调度、同步时钟与 DFP 细部依赖工程组态与设备 GSDML/手册；本页不提供主动调度注入，具体 IRT 参数写卡时结合设备手册与抓包核对。

### 3. GSDML 设备描述与工程端口

- GSDML 为 XML 格式设备描述，由工程组态工具加载，描述设备标识（VendorID/DeviceID）、模块/子模块、接口/端口、MRP 等能力。p-net 本身不解析 GSDML，但源码保留与 GSDML 对应的限制注释：[pf_cmdev.c](上游原文/p-net/src/device/pf_cmdev.c) 第 3463、3767 行 `/* Not supported in GSDML/Application */`，`pf_block_writer.c` 第 4660 行注明若 GSDML v1.1 存在 `MaxMRP_Instances` 应优先使用，`pf_pdport.c` 第 2078 行提到端口默认值与 GSDML/MRP 相关。
- 资产核对思路：以现场 GSDML 与设备铭牌/诊断页交叉验证 VendorID、DeviceID、站点名、IP/掩码/网关、模块/子模块配置；GSDML 具体元素名与版本差异写卡时核对。
- 端口与协议：DCP 与 RT 均跑在二层 EtherType `0x8892`；组态 RPC/连接建立的 UDP 端口、TLS 与安全扩展随 PROFINET 版本与设备支持不同，写卡时核对，本页不给出主动 RPC 探测步骤。

### 4. 只读识别与离线抓包命令卡

服务：PROFINET（DCP/RT） ｜ 端口/以太类型：EtherType 0x8892，DCP FrameID 0xfefc–0xfeff ｜ 动作：被动抓包并离线解析 DCP/RT 字段，核对站点名、厂商/设备 ID 与 RT 数据状态 ｜ 工具：`tcpdump`、`tshark` ｜ 适用系统与版本：PROFINET v2.4；TShark 4.6.x（字段随版本核对） ｜ 前提：授权实验台或镜像口、仅被动抓包，不发送 DCP Set ｜ 占位符：`<IFACE>`、`<PCAP_FILE>` ｜ 证据状态：静态摘录

`tcpdump -ni <IFACE> -s 0 -w <PCAP_FILE> 'ether proto 0x8892'`
条件：在授权镜像口或实验台被动抓取 PROFINET 二层帧时使用。
作用：-i 指定接口，-s 0 保留完整帧，-w 写 pcap，过滤 EtherType 0x8892。

`tshark -r <PCAP_FILE> -Y 'pn_dcp' -T fields -e frame.number -e pn_dcp.service_id -e pn_dcp.service_type -e pn_dcp.xid -e pn_dcp.option -e pn_dcp.suboption -e pn_dcp.block_error`
条件：离线统计 DCP GET/SET/IDENTIFY/HELLO、option/sub-option 与块错误时使用。
作用：-Y 显示过滤 pn_dcp，-T fields 逐字段输出；service_type 区分请求/成功/不支持。

`tshark -r <PCAP_FILE> -Y 'pn_rt' -T fields -e frame.number -e pn_rt.frame_id -e pn_rt.cycle_counter -e pn_rt.ds -e pn_rt.transfer_status`
条件：核对 RT 帧 FrameID、周期计数器、数据状态与传输状态时使用。
作用：输出周期帧较多时配合时间窗或 FrameID 过滤，避免终端刷屏。

### 5. 帧与服务速查

| 对象 | 标识/取值 | 来源 |
| --- | --- | --- |
| DCP HELLO | FrameID 0xfefc；service 0x06 | `pf_dcp.c` 第 51–68 行、`packet-pn.h` 第 20–23 行 |
| DCP GET/SET | FrameID 0xfefd；service 0x03/0x04 | 同上 |
| DCP IDENTIFY 请求/响应 | FrameID 0xfefe/0xfeff；service 0x05 | 同上 |
| DCP 块头 | option 1 字节 + sub_option 1 字节 + block_length 2 字节 | `pf_dcp.c` `pf_dcp_block_hdr_t` |
| RT 帧状态 | cycle_counter 2 字节 + data_status 1 字节 + transfer_status 1 字节 | `pf_ppm.c` 第 260–280 行 |
| 站点名长度 | 最大 241 字节 | `pnet_api.h` 第 1613 行 |
| AR 中止错误码 | 0x1f 站点名变更、0x20 恢复出厂 | `pnet_api.h` 第 370–371 行 |

### 6. 记录字段与证据边界

- 实验台记录：`<IFACE>`、`<PCAP_FILE>`、VLAN ID、站点名、FrameID 集合、采样时间窗；不写生产站点名与真实资产地址。
- 离线解析记录：DCP service/option/sub_option 与 block_error；RT frame_id/cycle_counter/data_status/transfer_status；对应 GSDML 版本与校验值。
- 证据边界：本页未运行 p-net，未对真实 PROFINET 网络抓包或发送 DCP/RT；所有默认值与偏移来自归档源码，现场 IRT 与安全扩展以设备手册和实际抓包为准。

## 检测观测与核对清单

- 网络信号：非工程网段主机发送 DCP IDENTIFY（0xfefe）广播并收到多个延迟（0xfeff）响应；DCP SET（0x04）集中修改 `NAME`/IP 或 `CONTROL` 恢复出厂；同一 MAC 对应站点名/IP 突然变化；RT 帧 `pn_rt.frame_id` 超出 GSDML 映射、`pn_rt.cycle_counter` 跳变或重复、`pn_rt.ds` 的 valid 位为 0 或 station problem 置位、`pn_rt.transfer_status` 异常。
- 日志/事件字段：镜像口 PCAP 的源/目的 MAC、VLAN ID、FrameID、cycle_counter、data_status、transfer_status；PLC 诊断缓冲区/AR 中止原因（`0x1f` 站点名变更、`0x20` 恢复出厂等，见 `pnet_api.h`）；工程组态软件操作日志与下载记录（若可采集）。
- 基线核对：按 GSDML 资产台账比对 VendorID/DeviceID、站点名、IP/掩码/网关与模块配置；统计正常 DCP Identify 时间窗与来源主机；维护允许发送 DCP Set 的工程站白名单。
- 误报边界：投运、设备更换或恢复出厂后的正常 DCP Set 与 AR 重建；多设备同时上电响应 Identify 的错峰延迟；AR 建立初期 RT 周期抖动与镜像口丢包；检修窗口内的组态下载；VLAN/优先级配置变更导致的周期计数器短暂不连续。
- ATT&CK ID：写卡时核对（OT 检测入口见 [OT检测](../工控协议命令卡/OT检测.md)）。

## 相关

- [工业以太网与现场总线 README](README.md)、[EtherCAT帧与邮箱.md](EtherCAT帧与邮箱.md)、[PROFIBUS与ModbusRTU.md](PROFIBUS与ModbusRTU.md)、[HART与工业无线.md](HART与工业无线.md)。
- [EtherNetIP.md](../工控协议命令卡/EtherNetIP.md)、[S7comm.md](../工控协议命令卡/S7comm.md)、[PLC管理面.md](../工控协议命令卡/PLC管理面.md)、[OT检测.md](../工控协议命令卡/OT检测.md)、[安全边界.md](../工控协议命令卡/安全边界.md)。

## 来源与许可

- 来源：rt-labs p-net（https://github.com/rtlabs-com/p-net），固定 tag `public/v2.0.0` / 提交 `67301c5fc7cf2fb78aaf73ebd95ec2a89a3e7766`，许可 GPL v3 / 商业双许可（[上游原文/p-net/LICENSE.md](上游原文/p-net/LICENSE.md)）。
- 来源：Wireshark（https://github.com/wireshark/wireshark），固定提交 `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`，许可 GPL-2.0-or-later（[上游原文/wireshark-profinet/COPYING](上游原文/wireshark-profinet/COPYING)）。
- 取得时间：2026-12-24；非 MIT 上游独立归档，不并入自写 MIT 内容。GSDML 具体元素、IRT 调度参数与现场 RPC/安全扩展未在归档源码中完整定义，写卡时结合设备手册核对。
- 适用条件：仅用于授权实验台/隔离镜像口的被动抓包、离线解析与检测观测设计；不发送 DCP Set、不注入 RT/IRT 帧、不对生产网络抓包。
- 证据状态：静态摘录。
