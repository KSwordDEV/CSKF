# IoT 资产指纹核查（mDNS/SSDP/ONVIF）

服务：IoT 本地发现与摄像头服务 ｜ 端口：5353/udp（mDNS）、1900/udp（SSDP/UPnP）、3702/udp（WS-Discovery）、80/443/tcp（ONVIF/HTTP） ｜ 动作：对自有资产做被动抓包与低频只读指纹核查，并用公开测绘字段做暴露面核对 ｜ 工具：`tshark`、`nmap` NSE、`avahi-browse`、公开测绘平台查询语法（Shodan/Censys/FOFA） ｜ 适用系统与版本：TShark 4.4+、nmap 7.90+、avahi-browse 0.8+；公开测绘平台以现场可用版本为准 ｜ 权限与前提：仅限自有或已获书面授权的资产与网段；只读、低频、无批量扫描；不探测第三方公网地址；不使用 `-sS`/`-A` 等脚本化主动扫描之外的写操作 ｜ 完整命令：见「完整命令」 ｜ 预期输出或字段样例：mDNS `PTR/SRV/TXT` 记录、SSDP `NT/ST/LOCATION/USN/SERVER`、WS-Discovery `Types`、ONVIF SOAP 响应字段 ｜ 失败或空结果判据：UDP `open|filtered`、无响应、AVAHI 守护进程未运行、抓包权限不足等分别记录，不把无响应当作设备不存在 ｜ 对应事件与日志字段：抓包字段 `frame.time_epoch`、`ip.src`、`ip.dst`、`udp.srcport`、`dns.qry.name`、`http.host`、`http.request.uri`、`http.user_agent`、`http.server`；设备/AP 日志 `<LOG_PATH>`；占位符 `<TARGET_IP>`、`<IFACE>`、`<PCAP_FILE>`、`<ONVIF_PROBE_XML>` ｜ 来源与许可：nmap/NSE、Wireshark/tshark、Avahi、ONVIF、UPnP 与 RFC 6762/6763 文档；公开测绘平台官方查询文档；自写 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

## 完整命令

`tshark --version`
条件：采集前确认本机 TShark 版本与接口能力时使用。
作用：输出版本与可用协议解析器环境，便于核对字段名与版本差异。

`tshark -D`
条件：需要确认可抓包的接口编号与名称时使用。
作用：列出接口；选错接口会抓不到目标网段流量。

`tshark -i <IFACE> -f "udp port 5353 or udp port 1900 or udp port 3702" -a duration:60 -w <PCAP_FILE>`
条件：在接入镜像口或授权共享网段被动采集发现协议时使用，默认只抓 60 秒，不发送任何报文。
作用：`-i` 指定接口，`-f` 使用 BPF 过滤只保留 mDNS/SSDP/WS-Discovery，`-a duration:60` 定时停止，`-w` 写 pcap 供离线分析。

`tshark -r <PCAP_FILE> -Y "udp.port == 5353" -T fields -e frame.time_epoch -e ip.src -e ip.dst -e dns.qry.name -e dns.resp.name -e dns.resp.type | sort -u | head -100`
条件：离线查看 mDNS 查询/响应名称与服务类型时使用。
作用：`-r` 读 pcap，`-Y` 显示过滤，`-T fields` 只输出所选字段，`sort -u` 去重；`dns.qry.name`/`dns.resp.name` 对 mDNS 与普通 DNS 共用解析字段。

`tshark -r <PCAP_FILE> -Y "udp.port == 1900" -T fields -e frame.time_epoch -e ip.src -e http.request.method -e http.request.uri -e http.user_agent | head -100`
条件：查看 SSDP `M-SEARCH`/`NOTIFY` 请求行与来源时使用；UPnP 的 SSDP 文本请求可被 HTTP 解析器按 `http.request.*` 字段读取。
作用：提取来源、请求方法与 `ST`/`NT` 所在的请求行位置；完整 `SERVER`/`LOCATION` 可在 `-V` 输出或 pcap 中逐包核对。

`tshark -r <PCAP_FILE> -Y "udp.port == 3702" -T fields -e frame.time_epoch -e ip.src -e ip.dst -e xml | head -20`
条件：查看 WS-Discovery `Probe`/`ProbeMatch` 的 XML 内容时使用；`xml` 字段对 XML 载荷有效，字段不存在时改用 `-V` 或 `-x` 查看原始载荷。
作用：提取 WS-Discovery 设备 `Types`（如 `dn:NetworkVideoTransmitter`）、`Scopes` 与 `XAddrs`。

`avahi-browse -art --no-db-lookup`
条件：Linux 主机与目标处于同一可接收组播的网段、且本机 `avahi-daemon` 运行时使用；属于主动发起 mDNS 浏览，仅在授权网段执行。
作用：`-a` 浏览所有服务，`-r` 解析主机名与地址，`-t` 完成后退出，`--no-db-lookup` 避免依赖本地服务数据库；输出服务类型、实例名、主机名、TXT 与地址。

`nmap -Pn -sU -p 3702 --script=wsdd-discover <TARGET_IP>`
条件：仅对自有单一目标做 WS-Discovery（3702/udp）相关只读发现时使用；不使用全网段批量参数。
作用：`-Pn` 跳过主机存活判断，`-sU` UDP 扫描，`--script=wsdd-discover` 发送标准发现请求并解析设备类型；结果可能受组播和防火墙影响。

`nmap -Pn -sU -p 5353 --script=broadcast-dns-service-discovery <TARGET_IP>`
条件：在本地网段查询 mDNS/DNS-SD 服务时使用；脚本通过组播/广播发现同网段服务，`<TARGET_IP>` 用于限定授权范围核对。
作用：列出 `_services._dns-sd._udp` 服务类型与部分实例信息；UDP 结果 `open|filtered` 属正常语义。

`nmap -Pn -sU -p 1900 --script=broadcast-upnp-info <TARGET_IP>`
条件：查询同网段 UPnP 设备描述与 `LOCATION` 时使用。
作用：发送 SSDP 发现请求并汇总响应中的设备描述 URL、服务与厂商字段。

`nmap -Pn -p 80,443,554,8000,8080,8899 --script=http-title,http-headers <TARGET_IP>`
条件：已获授权对自有摄像头/DVR/NVR 的 Web 管理口做低频只读指纹核对时使用；`--version-intensity` 不必调高。
作用：列举常用管理端口并读取页面标题与响应头，识别 `Server`、`WWW-Authenticate`（如 `Digest realm="..."`）与重定向标题。

`nmap -Pn -p 80,443 --script=ssl-cert <TARGET_IP>`
条件：设备提供 HTTPS 且需要核对证书主体与自签状态时使用。
作用：读取 TLS 证书主题、颁发者、有效期与 SAN，辅助资产型号与证书基线核对，不校验证书链信任状态。

`curl -sS --max-time 5 -D - -o /dev/null http://<TARGET_IP>/onvif/device_service`
条件：仅对自有资产、且已确认 ONVIF 服务路径时使用；只读取 HTTP 响应头，不修改设备状态。
作用：确认 `/onvif/device_service` 是否存在、返回码、`Server` 头与 SOAP 错误提示；未授权时不要对第三方地址执行。

`curl -sS --max-time 5 -X POST http://<TARGET_IP>/onvif/device_service -H "Content-Type: soap+xml; charset=utf-8" --data-binary @<ONVIF_PROBE_XML>`
条件：仅限自有资产的只读 ONVIF 探测；`<ONVIF_PROBE_XML>` 应为最小化的 `GetSystemDateAndTime` 或 `GetDeviceInformation` SOAP 请求体，不发送任何配置写请求。
作用：`--data-binary @` 读取本地 SOAP 请求文件，观察响应中的设备厂商、型号、固件版本或时间字段；部分设备要求 WS-Security 认证，未认证返回故障属预期。

公开测绘平台查询字段（仅查询自有网段/域名/证书指纹，不做第三方枚举）：

```text
Shodan:   net:<ORG_NETBLOCK> product:"<PRODUCT>" http.title:"<TITLE>" port:554,8000,8080
Censys:   ip:<ORG_NETBLOCK> and services.service_name: ONVIF / HTTP
FOFA:     ip="<ORG_NETBLOCK>" && (port="554" || body="onvif" || header="Server")
```

条件：只在完成资产归属确认后使用，查询结果用于核对互联网侧暴露面。
作用：按网段、端口、标题/响应头/证书指纹查询已公开收录记录；结果具有滞后性，需与本地资产清单核对，不能代替授权扫描。

## 预期输出或字段样例

- mDNS 合成输出：

```text
2026-12-24T02:00:00Z	192.0.2.10	224.0.0.251	_rtsp._tcp.local	_rtsp._tcp.local	PTR
2026-12-24T02:00:01Z	192.0.2.10	224.0.0.251	<CAMERA>.local	<CAMERA>.local	SRV
```

常见服务类型可用于资产画像：`_rtsp._tcp`（摄像头/流媒体）、`_axis-video._tcp`、`_hap._tcp`（HomeKit）、`_ipp._tcp`（打印机）、`_airplay._tcp`、`_services._dns-sd._udp`；TXT 记录可能含 `product=`、`model=`、`fw=`、`path=` 等信息。

- SSDP 合成字段：`M-SEARCH * HTTP/1.1`、`ST: ssdp:all` 或 `ST: urn:schemas-upnp-org:device:InternetGatewayDevice:1`、`MX: 1`；响应含 `SERVER: <OS>/<VERSION> UPnP/1.0 <PRODUCT>/<VERSION>`、`USN: uuid:<UUID>::urn:...`、`LOCATION: http://192.0.2.10:5000/rootDesc.xml`。
- WS-Discovery 合成字段：`Types: dn:NetworkVideoTransmitter`、`Scopes: onvif://www.onvif.org/type/video_encoder`、`XAddrs: http://192.0.2.10/onvif/device_service`。
- nmap NSE 输出：端口表 `1900/udp open|filtered`、脚本输出列出 `NT`/`USN`/`Location`；端口关闭或过滤时脚本无输出。
- ONVIF 响应样例（节选）：HTTP `200 OK`，SOAP Body 为 `<tds:GetSystemDateAndTimeResponse>`，含 `UTCDateTime`（年/月/日/时/分/秒）或 `<tds:GetDeviceInformationResponse>` 含 `Manufacturer`、`Model`、`FirmwareVersion`、`SerialNumber`（样例均以占位符替换实际值）。

## 失败或空结果判据

- `You don't have permission to perform this capture on that device`：缺少抓包权限（`cap_net_raw` 或管理员）；改用已有 pcap 离线分析，不随意放宽权限。
- `tshark -D` 无目标接口或 pcap 为空：接口选错、镜像口未配置、BPF 过滤过窄或目标不在同网段；核对接口与网段后再抓取，空抓包不证明无设备。
- `avahi-browse: Failed to create client object` 或 `Daemon not running`：本机未安装/未启动 `avahi-daemon`；改用 `tshark` 被动抓包。
- `nmap` 返回 `Host is up` 但 UDP 端口均 `open|filtered`：UDP 无响应无法区分过滤与开放；结合被动抓包、设备管理口与资产台账判断。
- `nmap` NSE 报 `Script "xxx" not found`：本机 nmap 版本未带该脚本（如 `broadcast-upnp-info`、`wsdd-discover`）；升级 nmap 或改用 tshark/avahi，再执行。
- `curl` 返回 `Connection refused`/`Failed to connect`/超时：端口关闭、防火墙、路径不同或 HTTPS 端口；换 `https` 或核对设备手册，不把一次超时写成“无 ONVIF 服务”。
- ONVIF SOAP 返回 `401 Unauthorized`/`Sender` 故障：服务存在但需要认证或请求命名空间不匹配；401 本身是 ONVIF 服务存在的证据，不是漏洞结论。
- 公开测绘平台无结果：未收录、网段归属查询语法不匹配或平台覆盖差异；不能说明资产在互联网不可达。

## 对应事件与日志字段

- 抓包字段：`frame.time_epoch`、`frame.len`、`eth.src`、`eth.dst`、`ip.src`、`ip.dst`、`udp.srcport`、`udp.dstport`、`tcp.srcport`、`tcp.dstport`、`dns.qry.name`、`dns.resp.type`、`http.request.method`、`http.request.uri`、`http.host`、`http.user_agent`、`http.server`、`http.response.code`、`xml`。
- 主机/网络设备日志：DHCP 租约（`dhcpd.leases` 或 DHCP 服务器日志中的 `<MAC>`、`<HOSTNAME>`、IP）、AP/交换机 ARP 与 ND 表、防火墙会话日志；日志位置占位 `<LOG_PATH>`。
- 设备服务与日志字段：ONVIF 服务路径 `/onvif/device_service` 的请求方法/ACTION、HTTP `401`/`200`、SOAP Fault；设备管理界面登录失败记录（若设备提供）；不要记录真实 SN/证书私钥。
- 暴露面清单字段：`asset_id`、`ip`、`mac`、`hostname`、`device_class`（摄像头/网关/NAS/打印机等）、`service_type`、`port`、`protocol`、`product`、`firmware`、`discovery_source`（mdns/ssdp/wsdd/onvif/scan）、`internet_exposed`（yes/no）、`evidence_time`、`owner`、`location`。
- 规则方向：办公网/监控网出现预期外的 mDNS/SSDP 跨网段广播、摄像头管理口对互联网暴露、ONVIF 匿名可达、SSDP `LOCATION` 指向公网地址、设备指纹与资产台账型号/固件不一致，列入暴露面整改项；不把单次 mDNS 响应当告警，先建立资产白名单与网段基线。

## 暴露面清单与误报对照

| 暴露面 | 观测线索 | 误报/边界 |
| --- | --- | --- |
| mDNS 信息泄露 | `_rtsp._tcp`、`_hap._tcp`、`_axis-video._tcp` 等 PTR/TXT 含型号、固件、路径；跨 VLAN 可见 | 打印机、音箱、电视、开发板也会正常广播；同网段多设备重复响应属正常 |
| SSDP/UPnP | `InternetGatewayDevice`、`WANIPConnection`、`LOCATION` 指向管理页或公网；响应 `SERVER` 暴露旧版本 | 路由器与媒体设备正常开启 UPnP；镜像口可能只看到单侧流量 |
| WS-Discovery | `dn:NetworkVideoTransmitter`、`XAddrs` 暴露内网 IP 与端口 | 摄像头与 NVR 正常响应探测；组播只在同网段有效 |
| ONVIF 管理面 | `/onvif/device_service` 返回 401/200；`GetDeviceInformation` 匿名返回厂商/固件 | 401 表示认证开启而非缺陷；HTTPS/WSSE 配置不同 |
| 管理端口 | `554` RTSP、`8000/8080/8899` 管理页、`http-title` 暴露厂商 | 端口可被复用或代理；并非所有 8080 都是摄像头 |
| 默认口令/匿名访问 | 授权测试中默认口令仍可登录或匿名读取视频流 | 仅在授权的自有设备验证；不要把指纹等同于凭据有效性结论 |
| 测绘平台暴露 | `net:<ORG_NETBLOCK>` 查到摄像头/ONVIF 端口 | 收录时间滞后、NAT/CGNAT 导致归属误差；需与出口 IP 核对 |

## 来源与许可

- 来源 1：nmap 参考指南与 NSE 脚本文档（https://nmap.org/book/nse/ 、`broadcast-dns-service-discovery`、`broadcast-upnp-info`、`wsdd-discover`、`http-title`、`http-headers`、`ssl-cert`）；版本以 nmap 7.90+ 文档核对；取得 2026-12-24；许可 Nmap Public Source License / GPL 类许可（以发行版为准）。
- 来源 2：Wireshark/TShark 用户指南与显示过滤参考（https://www.wireshark.org/docs/）；协议字段以本地 `tshark -G fields` 与 `--version` 核对；取得 2026-12-24；许可 GPL-2.0-or-later。
- 来源 3：Avahi `avahi-browse` 手册（https://avahi.org/）、RFC 6762（Multicast DNS）、RFC 6763（DNS-SD）、UPnP Device Architecture 2.0、ONVIF Core Specification 23.12（库内见 [ONVIF服务与鉴权](../../摄像头与NVR/ONVIF服务与鉴权/README.md) 与 [配网与本地发现](../../配网与本地发现/README.md)）；取得 2026-12-24；许可分别为 LGPL-2.1+、IETF、UPnP 论坛与 ONVIF 文档许可。
- 来源 4：Shodan、Censys、FOFA 官方查询语法文档（平台在线文档，使用时以现场可用语法为准）；取得 2026-12-24；各平台服务条款限制自动化与第三方查询。
- 自写正文：项目补写，MIT 许可；适用条件：仅用于自有或已书面授权的资产与网段，默认被动抓包和低频只读探测，不进行批量扫描、不访问第三方公网地址、不尝试认证绕过或配置修改。
- 证据状态：文档核对（命令与字段对照工具官方文档；未在真实资产、靶场或公网环境执行）。
