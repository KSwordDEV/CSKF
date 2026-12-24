# OT 与 IoT 协议检测观测（B-AUDIT-27）

面向 Modbus、DNP3、BACnet、S7 以及 IoT 侧常见协议（MQTT、CoAP、OPC UA）的被动流量观测、字段核对与未授权主站/异常读写线索。卡片只描述采集边界、离线解析命令、日志字段与规则方向；PLC/HMI/传感器等资产基线见 B-HW-08，逃逸与内核利用见 B-AUDIT-22。

适用系统与版本：OT/IoT 网络被动采集点（SPAN/TAP 或工业防火墙镜像）、分析主机 Linux + Wireshark/tshark 4.x+、Zeek 5.x+（内置 Modbus/DNP3 分析器，S7 需额外解析器或 tshark）、Suricata 6/7；协议版本：Modbus/TCP（MBAP，v1.1b3）、DNP3（IEEE 1815）、BACnet/IP（ASHRAE 135）、S7comm over ISO-TSAP（102/tcp）、MQTT 3.1.1/5.0、CoAP（RFC 7252）、OPC UA（IEC 62541） ｜ 权限与前提：在授权采集点进行被动镜像或读取既有 PCAP/Zeek 日志，分析端只读；不向 OT 设备主动发包、不扫描、不登录 PLC/HMI；需要已知资产与主站/工程站白名单基线（B-HW-08）才能判定未授权；时间同步（NTP/PTP）与抓包时钟需核对 ｜ 完整命令：见下节，覆盖 `tcpdump` 被动抓包参数示例、`capinfos`/`tshark` 离线按协议过滤和字段提取、Zeek 日志裁剪、MQTT/CoAP/OPC UA 观测 ｜ 预期输出或字段样例：Modbus `func_code=5/6/15/16` 写操作、`unit_id`、`reference_num`；DNP3 `func=OPERATE/SELECT/DIRECT_OPERATE/COLD_RESTART`；S7 `rosctr`/`param.func=Read Var/Write Var`；BACnet `WriteProperty`；MQTT `CONNECT/SUBSCRIBE/PUBLISH` 异常主题；CoAP `POST/PUT/DELETE`；Zeek `modbus.log`/`dnp3.log` 来源/目的/功能码 ｜ 失败或空结果判据：采集口未镜像对应 VLAN/工业协议端口则无记录；加密协议（S7+、OPC UA SecureChannel、MQTT over TLS）只能看到元数据；`tshark` 字段名随版本变化会显示为空；Zeek 未加载分析器时无对应日志；空日志不能证明无异常读写 ｜ 对应事件与日志字段：传感器 `modbus.log`/`dnp3.log`、Suricata `eve.json`/告警、防火墙会话日志（`src_ip`/`dst_ip`/`dst_port`/`action`/`rule`）、工业防火墙/DPI 告警、工程站进程与操作日志（如 Windows 4688/Sysmon 仅补充主机侧线索）；协议字段见下节 ｜ 来源与许可：Modbus 应用协议规范（Modbus Organization）、IEEE 1815/DNP3 与 opendnp3 文档、ASHRAE 135、Wireshark 协议解析器文档、Zeek 文档、Suricata 文档、NIST SP 800-82 Rev.3、IEC 62443、MITRE ATT&CK for ICS T0855/T0836；库内自写 MIT；取得 2026-12-24；仅用于授权 OT/IoT 网络与隔离实验 ｜ 证据状态：文档核对

## 适用系统与版本

- Modbus/TCP：默认 502/tcp，MBAP 头包含 `Transaction ID`、`Protocol ID=0`、`Length`、`Unit ID`，PDU 首字节为功能码；常用读功能码 1/2/3/4，单点写 5/6，批量写 15/16，还有 22（Mask Write）、23（Read/Write Multiple）、43（Encapsulated Interface）。异常响应功能码为 `0x80 + 原功能码`。Modbus 本身无认证与加密，串口转 TCP 网关与 RTU over TCP 也常见。
- DNP3：默认 20000/tcp 或 20000/udp（具体部署可能不同）；链路层含 `START`、长度、控制字（DIR/PRM/FCB/FCV）、目的/源地址与每 16 字节 CRC；应用层功能码包含 `CONFIRM(0)`、`READ(1)`、`WRITE(2)`、`SELECT(3)`、`OPERATE(4)`、`DIRECT_OPERATE(5)`、`DIRECT_OPERATE_NR(6)`、`COLD_RESTART(13)`、`WARM_RESTART(14)`、`ENABLE_UNSOLICITED(20)`、`DISABLE_UNSOLICITED(21)` 等；对象组/变体决定数据类型。DNP3 Secure Authentication（SAv2/SAv5）启用后报文带认证字段。
- BACnet/IP：默认 47808/udp（0xBAC0，可改端口），基于 BVLC 与 NPDU/APDU；服务包含 ReadProperty、WriteProperty、ReadPropertyMultiple、WritePropertyMultiple、Who-Is/I-Am、COV 订阅等；设备发现与楼控写入在安防/暖通场景需重点观测。
- S7comm：Siemens S7 PLC，默认 102/tcp，承载于 ISO-TSAP（TPKT/COTP）；S7comm Job/Ack-Dialog 报文含 `rosctr`、`pdu ref`、参数功能码（如 Read Var、Write Var、Download/Upload、CPU 启停/DEL 诊断等），参数与数据项随 CPU 型号与协议版本不同；S7comm 与 S7comm-plus 的解析支持取决于 Wireshark 版本，加密/加保护配置下内容不可见。
- IoT 轻量协议：MQTT 3.1.1/5.0（1883/tcp 或 8883/TLS）、CoAP（5683/udp 或 5684/DTLS）、OPC UA（4840/tcp，Binary 或 HTTPS/JSON）+ IoT 设备常用 HTTP/私有云接口；TLS/DTLS 会话只能见握手元数据、SNI/证书与流量特征，不解密用户载荷。

## 权限与前提

- 被动采集依赖网络拓扑：在 OT 区边界、核心交换或工业防火墙配置 SPAN/TAP 镜像，或直接读取已有 IDS/工业防火墙导出的 PCAP、告警与日志；本卡不修改交换机/防火墙配置。
- 抓包与分析在授权分析主机执行；`tcpdump` 写盘会产生证据文件，需确认存储空间与授权目录；抓包接口仅限镜像口/传感器口，避免在生产管理口抓取无关业务。
- 本卡不执行主动扫描、PLC 探测、登录或写入测试；任何异常读写演练仅在隔离 OT 实验网（如虚拟 PLC 仿真环境）进行并记录网络拓扑、资产基线、命令、输出与恢复步骤。
- 资产与通信基线：需要维护主站/SCADA/工程站/ historian/时间同步服务器清单、允许的协议与功能码、PLC IP/Unit ID/站号（DNP3 地址）与正常轮询周期；未提供基线时只列候选事件，不直接定性为攻击。
- 占位符：`<IFACE>`、`<PCAP_FILE>`、`<LOG_PATH>`、`<MASTER_IP>`、`<PLC_IP>`、`<UNIT_ID>`、`<DNP3_SRC>`、`<DNP3_DST>`、`<TOPIC>`、`<START_TIME>`、`<END_TIME>`。

## 完整命令

### 被动抓包与离线文件概览（授权传感器/分析主机）

```bash
# 1) 在授权镜像口被动抓取工业协议流量（只收不发；-s 0 保留完整帧，确认磁盘与时间窗）
tcpdump -i <IFACE> -s 0 -nn -w <PCAP_FILE> \
  'tcp port 502 or tcp port 102 or tcp port 20000 or udp port 20000 or udp port 47808 or tcp port 4840 or tcp port 1883 or udp port 5683'

# 2) 文件与协议分布概览（离线只读）
capinfos <PCAP_FILE>
tshark -r <PCAP_FILE> -q -z io,phs | head -80

# 3) 协议会话与主机对（按帧/会话统计）
tshark -r <PCAP_FILE> -Y 'modbus || dnp3 || s7comm || bacapp || mqtt || coap || opcua' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e _ws.col.Protocol -e _ws.col.Info | head -200
```

参数说明：`-nn` 不解析主机名/端口名，避免额外 DNS；`-w` 写 pcap；BPF 过滤仅列常用默认端口，现场按实际端口和 pcap 范围调整；`-z io,phs` 为协议层级统计，可确认协议是否被正确解码。

### Modbus 异常写与未授权主站（离线 pcap / Zeek）

```bash
# 1) 离线提取 Modbus 写操作（5/6/15/16/22/23）与异常响应，字段名按 tshark/Wireshark 版本核对
tshark -r <PCAP_FILE> -d tcp.port==502,modbus -Y 'modbus' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e mbtcp.trans_id \
  -e mbtcp.prot_id -e mbtcp.unit_id -e modbus.func_code -e modbus.reference_num \
  -e modbus.word_cnt -e modbus.byte_cnt -e modbus.exception_code | head -200

# 2) 仅看写入与异常功能码（功能码数值以规范/Wireshark 解码为准）
tshark -r <PCAP_FILE> -d tcp.port==502,modbus \
  -Y 'modbus.func_code == 5 || modbus.func_code == 6 || modbus.func_code == 15 || modbus.func_code == 16 || modbus.func_code >= 0x80' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e modbus.func_code -e modbus.reference_num -e modbus.exception_code

# 3) Zeek Modbus 日志（若传感器已加载 modbus 分析器；字段名以 dns/modbus 日志头为准）
zcat <LOG_PATH>/modbus.*.log.gz 2>/dev/null | zeek-cut ts id.orig_h id.orig_p id.resp_h id.resp_p tid unit_id func

# 非默认端口：按现场端口号把 modbus 解码挂到对应 TCP 端口
tshark -r <PCAP_FILE> -d tcp.port==<MODBUS_PORT>,modbus -Y 'modbus.func_code >= 5' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e modbus.func_code
```

参数说明：`-d tcp.port==502,modbus` 强制将指定 TCP 端口按 Modbus 解码（非默认端口时替换 `<MODBUS_PORT>`）；写功能码出现本身不等于攻击，需与该主站对 `<PLC_IP>/<UNIT_ID>` 的授权写范围和变更窗口比对；`exception_code` 可辅助判断非法地址/非法数据值等响应。

### DNP3 操作与重启类功能码（离线 pcap / Zeek）

```bash
# 1) DNP3 应用层功能码与地址（字段名以 Wireshark DNP3 解析器参考为准）
tshark -r <PCAP_FILE> -d tcp.port==20000,dnp3 -Y 'dnp3' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e dnp3.ctl -e dnp3.src -e dnp3.dst \
  -e dnp3.al.func -e dnp3.al.obj -e _ws.col.Info | head -200

# 2) 关注选中/操作/直接操作/写/重启/启停非请求功能码
tshark -r <PCAP_FILE> -d tcp.port==20000,dnp3 \
  -Y 'dnp3.al.func == 2 || dnp3.al.func == 3 || dnp3.al.func == 4 || dnp3.al.func == 5 || dnp3.al.func == 13 || dnp3.al.func == 14 || dnp3.al.func == 20 || dnp3.al.func == 21' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e dnp3.src -e dnp3.dst -e dnp3.al.func -e dnp3.al.obj

# 3) Zeek DNP3 日志（若已加载 dnp3 分析器）
zcat <LOG_PATH>/dnp3.*.log.gz 2>/dev/null | zeek-cut ts id.orig_h id.orig_p id.resp_h id.resp_p func

# 4) UDP 承载 DNP3 时同步抓取（如实验室/现场使用 udp/20000）
tshark -r <PCAP_FILE> -d udp.port==20000,dnp3 -Y 'dnp3.al.func >= 2' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e dnp3.al.func
```

参数说明：`SELECT(3)` 后紧跟 `OPERATE(4)` 或 `DIRECT_OPERATE(5)` 常为正常遥控流程，需与调度授权和操作票核对；`COLD_RESTART(13)`/`WARM_RESTART(14)` 与 `DISABLE_UNSOLICITED(21)` 属高风险操作，须重点复核来源是否为已知主站；`dnp3.al.func` 等字段名随 Wireshark 版本可能带前缀差异，空列时用 `tshark -G fields | grep -i dnp3` 核对。

### S7、BACnet 与 IoT 协议（离线 pcap）

```bash
# 1) S7comm over ISO-TSAP（102/tcp）：按 Job/Ack 与参数功能码查看读写/启停线索
tshark -r <PCAP_FILE> -d tcp.port==102,s7comm -Y 's7comm' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e s7comm.header.rosctr \
  -e s7comm.header.pduref -e s7comm.param.func -e _ws.col.Info | head -200
# 如字段为空，用以下命令核对当前版本的字段名：
tshark -G fields | grep -i 's7comm' | head -60

# 2) BACnet/IP（47808/udp）：服务类型、对象与设备实例
tshark -r <PCAP_FILE> -d udp.port==47808,bacnet -Y 'bacapp || bacnet' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e bacapp.service \
  -e bacapp.object_type -e bacapp.instance_number -e bacapp.property_identifier -e _ws.col.Info | head -200

# 3) MQTT（1883/8883）：连接/订阅/发布与客户端标识、主题、QoS（8883 为 TLS 时仅能看握手元数据）
tshark -r <PCAP_FILE> -d tcp.port==1883,mqtt -Y 'mqtt' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e mqtt.msgtype -e mqtt.clientid \
  -e mqtt.topic -e mqtt.qos -e mqtt.retain | head -200

# 4) CoAP（5683/udp 或 5684/DTLS）：方法码、URI path 与确认标志
tshark -r <PCAP_FILE> -d udp.port==5683,coap -Y 'coap' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e coap.code -e coap.uri_path -e coap.type | head -200

# 5) OPC UA（4840/tcp）：服务请求与安全通道元数据（不解密 SecureChannel 负载）
tshark -r <PCAP_FILE> -d tcp.port==4840,opcua -Y 'opcua' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e opcua.servicenodeid -e _ws.col.Info | head -200
```

参数说明：`-d` 将非默认端口绑定到解析器；S7comm/BACnet/OPC UA 字段在 Wireshark 各版本有差异，优先以 `tshark -G fields` 核对；TLS/DTLS（MQTT 8883、CoAP 5684、OPC UA SecureChannel）只能核对会话、证书与流量元数据，无法从被动流量读取加密的应用操作。

### 集中日志与告警核对（只读）

```bash
# 工业防火墙/IDS 告警与会话日志：按源/目的和时间窗筛查（路径与字段按设备/平台替换）
grep -Ei 'modbus|dnp3|bacnet|s7|write|operate|restart|unauthorized' <LOG_PATH> | \
  grep -E '<START_TIME>|<END_TIME>' | head -200

# Suricata eve.json（若部署工业协议规则；用 jq 裁剪字段）
jq -c 'select(.event_type=="alert" or .event_type=="flow") |
  {ts:.timestamp, src:.src_ip, dst:.dest_ip, sport:.src_port, dport:.dest_port,
   proto:.app_proto, sig:.alert.signature, sev:.alert.severity}' <LOG_PATH>/eve.json | head -200
```

参数说明：工业防火墙/DPI 的协议识别与字段名称依厂商与规则库版本不同，以设备日志字典为准；Suricata 是否解析 Modbus/DNP3 取决于版本与规则集，先确认 `app_proto`/规则已启用。

## 预期输出或字段样例

```text
# Modbus 写单寄存器（合成）
1735000100.123  192.0.2.30  192.0.2.50  trans_id=0x001a unit_id=1 func_code=6 reference_num=40001 word_cnt=1

# Modbus 异常响应（合成）
1735000101.456  192.0.2.50  192.0.2.30  unit_id=1 func_code=0x86 exception_code=2  # Illegal Data Address

# DNP3 操作类（合成）
1735000200.789  192.0.2.30  192.0.2.60  dnp3.src=10 dnp3.dst=1 dnp3.al.func=4  # OPERATE

# S7comm（合成）
1735000300.001  192.0.2.70  192.0.2.80  rosctr=Job  param.func=Write Var  # 需与工程站/变更窗口核对

# BACnet/IP（合成）
1735000400.222  192.0.2.90  192.0.2.255  bacapp.service=WriteProperty  object_type=analog-output instance=3

# MQTT（合成）
1735000500.333  192.0.2.100 192.0.2.110  msgtype=PUBLISH clientid=site-gw-01 topic=plant/line1/plc01/cmd qos=1 retain=0
```

判读要点：未授权主站优先看源 IP 是否不在主站/工程站白名单、是否从 IT/办公网或互联网侧直接访问 OT 网段、是否出现写单/多寄存器、写线圈、DNP3 SELECT/OPERATE/DIRECT_OPERATE、重启/停启、S7 写入/下载、BACnet WriteProperty、MQTT 向控制类主题发布等；异常读写还需关注短时高频写、批量写范围覆盖非业务寄存器、PLC 返回异常码增多、与正常轮询周期显著不符的新增会话、同一主站同时控制大量 PLC、工程站异常时段（非变更窗口）操作。

## 失败或空结果判据

- `tcpdump` 无包或只有 ARP/广播：镜像口未配置、VLAN/端口未镜像、抓包过滤端口与实际部署不一致（如 Modbus 映射、DNP3 非 20000、BACnet 非 47808）；核对采集配置和协议端口清单，不能据此判定网络无协议流量。
- `tshark` 解码为 `TCP`/`Data` 而非目标协议：端口非默认或解析器不识别；使用 `-d tcp.port==<PORT>,<proto>` 或核对协议版本（如 S7comm-plus）；BACnet 使用 UDP 47808 时 `-d udp.port==47808,bacnet`。
- 字段列全空：`tshark` 版本字段名/前缀差异（如 `modbus.*` 与 `mbtcp.*`、`s7comm.*`）；用 `tshark -G fields | grep -i <proto>` 复核字段名，不能把空列当作无写操作。
- 只能看到握手/加密记录：MQTT 8883、CoAP 5684、OPC UA 加密通道、S7 加保护配置；被动观测仅做元数据/证书/端口白名单核对，内容需在授权端点或端点遥测补充，不能在 OT 网络主动解密或注入。
- Zeek 无 `modbus.log`/`dnp3.log`：传感器未加载对应分析器或未覆盖该流量；先核对 Zeek 配置与站点报告，不把缺失日志当作正常。
- 告警日志为空：IDS/DPI 规则未启用、未包含该协议或输出路径/时间窗错误；检查传感器版本、规则集与保留范围，并对照原始 pcap。
- 隔离验证注意：只有在授权仿真环境才能构造异常写/重启动作；保留拓扑、PLC 寄存器/组态快照、抓包、日志、操作前后对比与恢复记录，原始输出留 `work/`，不要把实验 payload 写成可直接对真实 PLC 执行的指令。

## 对应事件与日志字段

- Modbus：`mbtcp.trans_id`、`mbtcp.prot_id`、`mbtcp.len`、`mbtcp.unit_id`、`modbus.func_code`、`modbus.reference_num`、`modbus.word_cnt`、`modbus.byte_cnt`、`modbus.regval_uint16`（写值）、`modbus.exception_code`；Zeek `modbus.log` 约含 `ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`tid`、`unit_id`、`func`、`exception`（字段以所用 Zeek 版本日志头为准）。
- DNP3：`dnp3.ctl`、`dnp3.src`、`dnp3.dst`、`dnp3.al.func`、`dnp3.al.obj`、`dnp3.al.objq.code`、`dnp3.al.iin` 等；Zeek `dnp3.log` 约含 `ts`、`id.orig_h`、`id.resp_h`、`func`、`src`、`dst`（以版本为准）。
- S7：`s7comm.header.rosctr`（Job/Ack/Ack_Data/Userdata）、`s7comm.header.pduref`、`s7comm.param.func`、数据项相关字段与错误类 `s7comm.error_class`/`error_code`（按 Wireshark 版本核对）。
- BACnet：`bacapp.service`、`bacapp.object_type`、`bacapp.instance_number`、`bacapp.property_identifier`、`bacapp.property_value`、`bacnet.type`（按版本核对）。
- IoT：MQTT `mqtt.msgtype`、`mqtt.clientid`、`mqtt.username`（如可见）、`mqtt.topic`、`mqtt.qos`、`mqtt.retain`；CoAP `coap.code`、`coap.uri_path`、`coap.type`、`coap.mid`；OPC UA `opcua.servicenodeid`、`opcua.transport.session`、证书/端点元数据（加密内容不可见）。
- 传感器/平台：Suricata `eve.json` 的 `timestamp`、`src_ip`、`dest_ip`、`src_port`、`dest_port`、`proto`、`app_proto`、`alert.signature`、`alert.severity`、`flow` 字段；工业防火墙/DPI 的会话与协议事件（源/目的、区域、规则命中、动作）；工程站主机日志（Windows 4688/Sysmon 1/3/22、PLC 编程软件进程与项目文件变更）仅用于与网络事件交叉，不替代 OT 网络采集。

## 检测规则方向与误报基线

- 规则方向：非白名单源 IP 向 PLC/RTU 发起写操作（Modbus 功能码 5/6/15/16/22/23；DNP3 WRITE/SELECT+OPERATE/DIRECT_OPERATE；S7 Write Var/Download；BACnet WriteProperty）；非工程站/非变更窗口出现 PLC 启停/重启（DNP3 COLD/WARM_RESTART、S7 CPU 启停/模式切换、Modbus 非法或异常大量请求）；同一主站对多台设备短时批量写；已知主站 IP 但异常时段/异常功能码；IT/互联网侧直接访问 OT 端口或 OT 设备主动外连互联网；MQTT 未授权 clientid 发布控制主题、匿名连接、异常订阅 `#`/`+/cmd`；CoAP 对设备配置/固件路径的 PUT/POST/DELETE；OPC UA 非预期客户端连接与证书变化；IDS 规则可绑定以上功能码、源/目的白名单与时间窗，并对未知主站写操作优先告警。
- 误报基线：计划检修/配方切换/下载组态期间的授权写入、SCADA 轮询与正常遥控操作、主站/工程站 IP 变更或冗余切换、历史库补采、网络地址转换（NAT）后源 IP 变化、备用主站/移动工程站临时接入未入白名单、测试与调试设备；S7/BACnet 字段空值导致误判需先修正解析；MQTT retain/遗嘱消息、设备重连与客户端 ID 轮换属于常见噪声。建议以资产清单（B-HW-08）、协议功能码白名单、变更日历与操作票建模，规则输出保留 pcap 与会话上下文，单条写报文不直接定性，需人工/工控运维确认影响后再处置。

## 来源与许可

- 来源：Modbus Application Protocol Specification V1.1b3 与 Modbus Messaging on TCP/IP Implementation Guide（Modbus Organization）<https://www.modbus.org/specs.php>；IEEE 1815 DNP3 与 opendnp3 文档 <https://www.dnp3.org/>、<https://github.com/dnp3/opendnp3>；ASHRAE 135 BACnet 标准（标准文本需按 ASHRAE 许可获取，本卡仅引公开概述）；Wireshark 显示过滤器与协议字段参考 <https://www.wireshark.org/docs/dfref/>；Zeek 文档 <https://docs.zeek.org/>；Suricata 文档 <https://docs.suricata.io/>；NIST SP 800-82 Rev.3 <https://csrc.nist.gov/pubs/sp/800/82/r3/final>；IEC 62443 系列（标准文本按 IEC 许可见厂商/授权渠道）；MQTT 3.1.1/5.0 OASIS 规范、RFC 7252（CoAP）、IEC 62541（OPC UA）；MITRE ATT&CK for ICS T0855（Unauthorized Command Message）、T0836（Modify Parameter）。版本：现行公开规范与官方文档；取得时间：2026-12-24；许可：各标准/厂商/开源文档按其许可与条款提供，仅作事实核对与字段整理；适用条件：仅用于授权 OT/IoT 网络被动采集、离线分析与隔离实验环境。
- 项目补写部分（命令组合、字段归纳、判据、规则方向与误报基线）：MIT，见 [来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)。
- 证据状态：文档核对（协议功能码、命令、字段与日志按公开规范、Wireshark/Zeek 文档整理，未在真实 OT 网络或仿真靶场运行；上线前按现场协议端口、Wireshark/Zeek/Suricata 版本与资产基线复核解码字段、白名单与规则）。
