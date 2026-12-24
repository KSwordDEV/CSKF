# 消费级 IoT 协议检测映射（MQTT/CoAP/mDNS/SSDP/RTSP/ONVIF）

适用系统与版本：Suricata 8.0.2、Zeek 8.0、TShark 4.4+ 与 `jq` 1.6+；解析器可用性与字段名以 `suricata --list-app-layer-protos`、`zeek -NN` 与 `tshark -G fields` 现场核对 ｜ 权限与前提：只读离线 pcap 与日志回放，仅授权实验台或隔离镜像口；不发送探测、不执行利用步骤，不修改生产网络设备 ｜ 完整命令：见「完整命令」，覆盖解析器能力核对、离线回放与 EVE/Zeek 日志字段统计 ｜ 预期输出或字段样例：EVE JSON 的 `event_type`/`app_proto`/`alert.*`/`mqtt.*`；Zeek `conn.log`、`dns.log`、`http.log`、`mqtt.log`/`rtsp.log`（以实际输出为准） ｜ 失败或空结果判据：无告警不代表安全；`app_proto` 为 `failed`/`null`、解析器未启用、端口未配置、TLS/DTLS 加密均会造成字段缺失 ｜ 对应事件与日志字段：`timestamp`、`flow_id`、`src_ip`、`dest_ip`、`proto`、`app_proto`、`alert.signature_id`、`alert.signature`、`payload_printable`、`metadata`；日志路径 `<LOG_PATH>`、`<EVE_JSON>`、`<ZEEK_LOG_DIR>` ｜ 来源与许可：Suricata 8.0 官方文档、Zeek 8.0 文档与脚本框架、RFC 6762/6763、RFC 7252、OASIS MQTT 3.1.1/5.0、RFC 2326、ONVIF Core/Media/Streaming 规范、UPnP DA 2.0；自写 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本页只描述协议解析能力、可观测字段、规则方向与误报基线，不提供任何利用步骤、认证绕过或设备修改命令。消费级 IoT 协议与既有 OT 检测的分工见文末链接。

## 适用范围与数据源

- 适用流量：明文或可解密的消费级/办公 IoT 发现与控制协议：MQTT（1883/tcp，TLS 8883/tcp）、CoAP（5683/udp，DTLS 5684/udp）、mDNS（5353/udp）、SSDP/UPnP（1900/udp）、RTSP（554/tcp，RTP 动态 UDP 端口）、ONVIF（HTTP/HTTPS 80/443 等与 WS-Discovery 3702/udp）。
- 数据源：离线 pcap、Suricata `eve.json`/`fast.log`/`stats.log`/`suricata.log`、Zeek 日志目录（`conn.log`、`dns.log`、`http.log`、`files.log`、`weird.log` 及协议专用日志）与设备侧日志。加密流量（8883、5684、ONVIF HTTPS）只能看到连接元数据、证书/SAN 与流量统计。
- 证据状态为文档核对：未部署 Suricata 8.0.2/Zeek 8.0 规则，未采集真实消费级 IoT 流量，未执行任何规则或查询；下文线路/字段为起草依据，实际部署前需在隔离环境回放验证。

## 协议解析能力与日志字段对照

| 协议 | 默认端口 | Suricata 8.0.2 解析方向 | Zeek 8.0 解析方向 | 可观测字段与限制 |
| --- | --- | --- | --- | --- |
| MQTT | 1883/tcp（8883 TLS） | `mqtt` 应用层解析器（以 `--list-app-layer-protos` 核对）；EVE 关注 `mqtt`/`alert`/`flow` 事件 | MQTT 分析器（以 `zeek -NN` 核对）；关注 `mqtt.log` 或 `conn.log` 中协议识别 | CONNECT（协议名/版本、clean start、will、keepalive、client_id、username 是否存在）、CONNACK 返回码、PUBLISH（topic、QoS、retain、payload 长度）、SUBSCRIBE 过滤器、DISCONNECT 原因码；TLS 下不可见应用字段 |
| CoAP | 5683/udp（5684 DTLS） | 是否有 `coap` 解析器按版本核对；无则只能看 `udp` 载荷 | 是否有 CoAP 分析器按 `zeek -NN` 核对 | 版本、类型（CON/NON/ACK/RST）、方法（GET/POST/PUT/DELETE）、Uri-Path、Observe、Block1/Block2、Token；DTLS 下不可见 |
| mDNS | 5353/udp | DNS 解析器是否覆盖 5353 端口需核对，默认 detection port 可能未含 5353 | DNS 分析器对 5353 的识别以实际 `conn.log` 为准，专用字段/脚本写卡时核对 | 查询/响应名（`_services._dns-sd._udp`、`_rtsp._tcp` 等）、PTR/SRV/TXT/A/AAAA、TTL、QU 位、多播源/目的；TXT 可能携带型号与固件 |
| SSDP/UPnP | 1900/udp | 常见为通用 UDP 或 HTTP 解析（`http.request.method`/`uri` 可读文本请求），专用 `ssdp` app_proto 以版本核对 | 是否内置 SSDP 分析器以 `zeek -NN` 核对；否则用 `udp` 载荷脚本 | `M-SEARCH`/`NOTIFY`、`ST`/`NT`、`MX`、`USN`、`LOCATION`、`SERVER`、`MAN`；请求多为多播，单侧镜像可能只见请求或响应 |
| RTSP | 554/tcp（RTP 动态端口） | `rtsp` 应用层解析器（以 `--list-app-layer-protos` 核对）；关注 `alert`/`flow`/`http` 误识别 | RTSP 分析器（以 `zeek -NN` 核对）；关注专用日志或 `conn.log` | `OPTIONS`/`DESCRIBE`/`SETUP`/`PLAY`/`PAUSE`/`TEARDOWN`、`CSeq`、`User-Agent`、`WWW-Authenticate`、响应码 `200`/`401`/`404`、`Content-Base`/`Transport`；RTP 媒体流负载通常不在协议解析范围 |
| ONVIF / WS-Discovery | 80/443/tcp（HTTP/SOAP）；3702/udp | 无专用 ONVIF 解析，使用 `http` 解析器（`http.request.uri`、`http.host`、`http.user_agent`、`http.method`），WS-Security SOAP 体需额外脚本或全流量留存 | 使用 `http`/`dns`/`udp` 日志与自定义脚本；SOAP 请求体默认可能不落日志，需核对 `http.log` 字段与脚本配置 | `POST /onvif/device_service`、`SOAPAction`、XML 动作（`GetSystemDateAndTime`、`GetDeviceInformation`、`GetStreamUri` 等）、401/200、`Server` 头；HTTPS 不可见明文 |

## 关键判据与规则方向

- MQTT 方向：短时间大量 CONNECT 失败/CONNACK 拒绝（认证猜测或客户端配置错误）；同一 `client_id` 频繁重连（会话争抢/客户端不洁）；匿名/无用户名连接且 ACL 拒绝日志增长；通配订阅 `#`/`+` 后高扇出订阅；QoS 0 高频发布与载荷突增；明文载荷中出现口令/令牌字段（仅在授权抓包中验证字段形态，不复制真实内容）；非 IoT 网段设备连接 broker。
- CoAP 方向：短时大量 NON/CON 请求且 Uri-Path 枚举（扫描/资源发现）；Block-wise 异常大块或重复重传；DTLS 握手失败率、证书/PSK 告警；UDP 放大类反射流量（大量响应发往同一目标、请求源地址伪造）。规则只描述异常流量与告警，不提供放大的可执行命令。
- mDNS 方向：查询/响应的服务类型突增、异常长 TXT、跨 VLAN 多播、非授权源伪造响应（同一服务多实例冲突）；办公网出现摄像头/NAS 服务暴露；TXT 含路径/固件/型号等敏感信息；单次广播不告警，以资产白名单与跨网段基线为准。
- SSDP 方向：`M-SEARCH` 风暴（反射/放大或扫描）；大量 `ST: ssdp:all`/`upnp:rootdevice` 枚举；`LOCATION` 指向公网或异常端口；`SERVER` 版本与资产台账不符；办公网/工业网边界出现 UPnP 流量。
- RTSP 方向：`OPTIONS`/`DESCRIBE` 扫描式轮询多路径；未认证 `DESCRIBE` 或 401 后高频重试；`User-Agent` 为通用扫描器/异常工具；媒体端口连接与信令流向不符；`SETUP` 非标准传输或异常长 URL。
- ONVIF 方向：多源对 `/onvif/device_service` 发 `POST` 且不为已知 NVR/管理站；`GetDeviceInformation`/`GetSystemDateAndTime` 探测序列；设备信息响应暴露型号/固件（信息暴露）；同一源在 80/443/3702 组合探测；WS-Discovery 大范围 `Probe` 枚举。

## 完整命令

```bash
# 0) 工具与解析器能力核对（版本/可用应用层协议以本地输出为准）
suricata --version
suricata --list-app-layer-protos 2>/dev/null | sort
zeek --version
zeek -NN 2>/dev/null | grep -Ei 'MQTT|CoAP|RTSP|DNS|HTTP|SSDP|mDNS'

# 1) 离线回放并生成 EVE 日志（先建输出目录；仅授权 pcap）
mkdir -p <SURI_DIR>
suricata -T -c <SURI_CONFIG> -l <SURI_DIR>
suricata -c <SURI_CONFIG> -r <PCAP_FILE> -l <SURI_DIR> --runmode single

# 2) EVE 中 app_proto 与告警统计（字段名以本地 eve.json 核对）
jq -r 'select(.event_type=="flow") | (.app_proto // "null")' <SURI_DIR>/eve.json | sort | uniq -c | sort -nr | head -30
jq -r 'select(.event_type=="alert") | [.alert.signature_id, .alert.signature, (.app_proto // "null"), .src_ip, .dest_ip] | @tsv' <SURI_DIR>/eve.json | sort | uniq -c | sort -nr | head -50

# 3) MQTT 字段样例提取（event_type 与子字段名按 8.0.2 实际输出调整）
jq -c 'select(.event_type=="mqtt") | {ts:.timestamp, src:.src_ip, dst:.dest_ip, app:.app_proto, mqtt:.mqtt}' <SURI_DIR>/eve.json | head -20

# 4) Zeek 离线处理与日志字段查看
mkdir -p <ZEEK_LOG_DIR>
zeek -C -r <PCAP_FILE> Log::default_logdir=<ZEEK_LOG_DIR>
head -1 <ZEEK_LOG_DIR>/conn.log
zeek-cut id.orig_h id.resp_h id.resp_p proto service < <ZEEK_LOG_DIR>/conn.log | sort | uniq -c | sort -nr | head -30
# 以下日志是否存在取决于版本与脚本启用情况
ls <ZEEK_LOG_DIR> | grep -Ei 'mqtt|rtsp|dns|http|conn|weird|files'

# 5) 多播发现流量按源/目的/端口聚合（mDNS/SSDP/WS-Discovery）
tshark -r <PCAP_FILE> -Y 'udp.port == 5353 || udp.port == 1900 || udp.port == 3702' \
  -T fields -e ip.src -e ip.dst -e udp.srcport -e udp.dstport | sort | uniq -c | sort -nr | head -30

# 6) RTSP/ONVIF HTTP 线索（字段按实际解析器输出核对）
tshark -r <PCAP_FILE> -Y 'tcp.port == 554 || http.request.uri contains "onvif" || udp.port == 3702' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e tcp.dstport -e http.request.method -e http.request.uri -e http.user_agent | head -50
```

参数就地说明：`suricata -T` 只测试配置与规则加载；`-r` 离线读 pcap、`--runmode single` 单线程回放、`-l` 指定输出目录；`jq select(.event_type==...)` 按事件类型筛选；`zeek -r` 离线读 pcap，`Log::default_logdir` 指定日志输出目录；`zeek-cut` 按列名裁剪日志；`tshark -T fields` 仅输出指定字段，`sort | uniq -c` 用于分布与基线统计。

## 预期输出或字段样例

- EVE 通用字段样例（合成）：

```json
{"timestamp":"2026-12-24T02:00:00.123456+0000","flow_id":1000000000000001,"event_type":"flow","src_ip":"192.0.2.20","src_port":49152,"dest_ip":"192.0.2.30","dest_port":1883,"proto":"TCP","app_proto":"mqtt"}
```

```json
{"timestamp":"2026-12-24T02:00:05.000000+0000","event_type":"alert","app_proto":"mqtt","src_ip":"192.0.2.20","dest_ip":"192.0.2.30","alert":{"signature_id":900001,"signature":"<RULE_NAME>","severity":3}}
```

- MQTT 可观测字段样例：`client_id=<CLIENT_ID>`、协议版本 `4`（MQTT 3.1.1）或 `5`（MQTT 5.0）、`clean_start=true`、`will_flag=false`、`keepalive=60`、`username_present=true`；`PUBLISH` 主题 `<TOPIC>`、`qos=0`、`retain=false`、载荷长度 `<BYTES>`；`CONNACK` 返回码 `0`（接受）或 `5`（未授权）。具体 JSON 名称以本地 EVE 输出为准。
- mDNS/SSDP/RTSP/ONVIF 样例：

```text
192.0.2.10  224.0.0.251  5353  5353   _rtsp._tcp.local
192.0.2.20  239.255.255.250 49152 1900  M-SEARCH * HTTP/1.1
192.0.2.30  192.0.2.20  554   OPTIONS rtsp://192.0.2.30/ RTSP/1.0
192.0.2.40  192.0.2.30  80    POST /onvif/device_service
```

- Zeek `conn.log` 样例字段：`ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`proto`、`service`、`duration`、`orig_bytes`、`resp_bytes`、`conn_state`；`service` 中是否出现 `mqtt`/`rtsp`/`http`/`dns` 取决于分析器与端口注册。

## 失败或空结果判据

- `suricata --list-app-layer-protos` 中无对应协议名：当前版本/构建未包含该解析器；改用 tshark/Zeek 脚本或基于载荷特征的方向规则，不能把“未识别”写成“无该协议流量”。
- `eve.json` 不存在：回放失败、输出目录权限不足、配置未启用 `eve-log` 或命令提前退出；检查 `<SURI_DIR>` 与 `suricata.log`。
- `app_proto` 为 `failed`/`null`：流量加密、端口不在解析器 detection ports、会话未重建、抓包截断或协议端口非默认；写规则前先补端口/解析配置并在隔离环境验证。
- 告警为空：规则未加载、SID 被禁用、规则端口/方向不匹配、字段名与版本不一致或流量未命中；离线回放应先确认规则文件加载日志。
- Zeek 日志缺少某协议日志：分析器未编译/未启用、脚本未加载或端口非默认；以 `zeek -NN` 与 `conn.log` 的 `service` 字段核对。
- 加密流量无法读取应用字段：8883/TLS、5684/DTLS、HTTPS/ONVIF 仅能看元数据、证书与流量统计；需要端点日志或授权解密环境，不能据明文规则推断内部行为。
- 抓包只看到单侧或空结果：镜像口未覆盖、多播被交换机过滤、VLAN tag/BPF 过滤过窄；空 pcap 不是“无设备/无异常”的证据。

## 对应事件与日志字段

- Suricata EVE 通用字段：`timestamp`、`flow_id`、`in_iface`、`event_type`、`src_ip`、`src_port`、`dest_ip`、`dest_port`、`proto`、`app_proto`、`flow.bytes_toserver/bytes_toclient`、`tcp.syn/ack`、`payload`、`payload_printable`、`stream`、`alert.signature_id/signature/category/severity`、`metadata`；日志文件 `<EVE_JSON>` 位于 `<SURI_DIR>/eve.json`。
- Suricata 其他日志：`fast.log`（告警一行文本）、`stats.log`（解析器/流统计）、`suricata.log`（启动与配置）；字段位置 `<LOG_PATH>`。
- Zeek 通用字段：`ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`proto`、`service`、`conn_state`、`history`、`orig_pkts`、`resp_pkts`、`orig_bytes`、`resp_bytes`；`dns.log` 关注 `query`、`qtype_name`、`answers`、`rcode_name`；`http.log` 关注 `method`、`uri`、`host`、`status_code`、`user_agent`；`files.log` 关注 `mime_type`、`sha256`；`weird.log` 关注解析异常；日志路径 `<ZEEK_LOG_DIR>`。
- 主机/设备侧补充：broker/网关日志（认证失败、ACL 拒绝、连接数上限）、摄像头/NVR 的 ONVIF 访问与登录日志、无线路由器 DHCP/上游日志；日志占位 `<LOG_PATH>`，不写入真实令牌或视频内容。

## 误报基线与调优

- 正常发现协议：手机、打印机、电视、音箱、NAS 会周期性发送 mDNS/SSDP；按资产清单、网段与 `product`/`service` 建白名单，只对跨网段、异常频率、异常 `LOCATION` 或非白名单服务告警。
- MQTT 正常业务：传感器周期上报、保留消息刷新、客户端断线重连、QoS 1/2 重传会造成重复载荷与连接重建；以同 `client_id` 的基线频率与认证结果区分暴力尝试。
- CoAP/SSDP 放大检测：办公网正常多播的响应数量也有波动；需结合响应字节比（响应/请求比）、持续时长、来源地址分布，避免把一次发现风暴判为攻击。
- RTSP/ONVIF：NVR 与监控平台会定期 `DESCRIBE`/`SETUP` 多个通道并探测 `device_service`；按已知管理站 IP/账号、通道数量与时段建基线。
- 多播重复：同一帧可在多个镜像口/多个 VLAN 被重复采集；去重键用 `flow_id` 或五元组+时间窗，避免重复计数。
- 加密与隧道：8883/5684/HTTPS 以及 VPN/代理后的协议不可见；规则覆盖范围须标注为“仅明文/指定端口/指定部署点”，并在报告里区分“未观测到”与“未覆盖”。

## 与既有专题的衔接

- mDNS/DNS-SD 与 SSDP/UPnP 机制见 [mDNS与DNS-SD](../配网与本地发现/mDNS与DNS-SD/README.md)、[SSDP与UPnP](../配网与本地发现/SSDP与UPnP/README.md)；Matter/Thread 与 BLE/WiFi 配网见 [配网与本地发现/README.md](../配网与本地发现/README.md)。
- MQTT broker 专题见 [Mosquitto消息代理解析与ACL边界/检测映射.md](../Mosquitto消息代理解析与ACL边界/检测映射.md)，本页不重复 broker 源码分析。
- ONVIF 鉴权与媒体服务见 [ONVIF服务与鉴权](../摄像头与NVR/ONVIF服务与鉴权/README.md) 与 [摄像头与NVR/README.md](../摄像头与NVR/README.md)。
- 工控协议检测（Modbus/DNP3/ENIP/S7comm/IEC 104/OPC UA）与 Suricata 规则核验见 [OT检测.md](../工控协议命令卡/OT检测.md)；本页覆盖消费级 IoT 协议侧。

## 来源与许可

- 来源 1：Suricata 8.0 官方文档（https://docs.suricata.io/en/suricata-8.0.0/ 或对应 8.0.x 版本），包括应用层解析器、EVE JSON、规则语法与 `--list-app-layer-protos`；版本 8.0.2；取得 2026-12-24；许可 GPL-2.0-or-later（文档 CC BY 4.0 以外按上游声明）。
- 来源 2：Zeek 8.0 官方文档与脚本框架（https://docs.zeek.org/），包括 `zeek -NN`、日志格式与协议分析器；版本 8.0；取得 2026-12-24；许可 BSD-style（Zeek License）。
- 来源 3：OASIS MQTT Version 3.1.1 与 5.0 标准、RFC 7252（CoAP）、RFC 7641（CoAP Observe）、RFC 6762（mDNS）、RFC 6763（DNS-SD）、RFC 2326（RTSP）、UPnP Device Architecture 2.0、ONVIF Core/Media/Streaming 规范（库内 [ONVIF_Profile_S_Specification_v1-3.pdf](../摄像头与NVR/ONVIF服务与鉴权/上游原文/ONVIF/ONVIF_Profile_S_Specification_v1-3.pdf) 等）；许可分别为 OASIS、IETF、UPnP 论坛与 ONVIF 文档许可。
- 来源 4：Wireshark/TShark 文档（字段名以本地 `tshark -G fields` 为准）；取得 2026-12-24；许可 GPL-2.0-or-later。
- 自写正文：项目补写，MIT 许可；适用条件：仅用于授权实验台/隔离环境的离线流量检测映射与规则方向设计；未实测规则、未采集真实设备流量，协议解析器可用性与字段名须按实际版本复核。
- 证据状态：文档核对。
