# SSDP 与 UPnP 发现、描述及端口映射边界（R-DEEP-006）

本页面向授权资产自查、只读发现与蓝队基线核对，拆解 UPnP Device Architecture 2.0 §2/§3 的设备/服务描述 XML 与 SOAP 控制模型，并结合 MiniUPnPd 2.3.7 源码核对 M-SEARCH、NOTIFY、XML 描述与端口映射动作边界；给出只读命令卡与端口映射表变更日志基线，补充 Windows SSDP 基线并衔接 B-DEEP-017。

证据状态：**静态摘录**。内容来自官方规范 PDF 与 MiniUPnPd 源码静态阅读，未在真实网关、Windows 主机或生产网络发包；只读命令仅用于自有或明确授权的隔离靶场，示例地址限定 `127.0.0.1`、`192.168.<LAN>.0/24`、文档网段 `192.0.2.0/24`。不提供对第三方设备的端口映射写入步骤。

## 1. 范围与占位符

- 覆盖：SSDP M-SEARCH/NOTIFY 报文头、UDA 2.0 §2 设备与服务描述、UDA 2.0 §3 SOAP 控制、MiniUPnPd 的 `AddPortMapping` 与权限规则、只读核对命令、变更日志基线。
- 不在范围：实际执行 `AddPortMapping`/`DeletePortMapping` 写入、绕过路由器权限、跨网段 SSDP 反射利用。
- 占位符：`<TARGET_IP>`、`<DESC_PORT>`、`<SERVICE_TYPE>`、`<USN>`、`<LOCATION>`、`<EXTERNAL_PORT>`、`<INTERNAL_PORT>`、`<INTERNAL_CLIENT>`。
- 上层导航：[配网与本地发现](../README.md)；上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 机制与材料拆解

### 2.1 SSDP 发现报文（MiniUPnPd 2.3.7）

[minissdp.c](上游原文/miniupnpd-2.3.7/miniupnpd/minissdp.c) 第 866–925 行 `ProcessSSDPRequest` 通过 `recvmsg`/`recvfrom` 读取 UDP 1900 报文；第 970–1060 行 `ProcessSSDPData` 先按 LAN 地址与接口索引校验来源，第 1045–1049 行直接忽略 `NOTIFY`，第 1050–1058 行处理 `M-SEARCH` 并提取 `ST:` 头。第 997–1006 行注释引用 UDA 1.1 的随机延迟要求，默认 `delay = 50` 毫秒以避免响应洪泛：

> `unsigned int delay = 50; /* Non-zero default delay to prevent flooding */`

[minissdp.c](上游原文/miniupnpd-2.3.7/miniupnpd/minissdp.c) 第 647–683 行 `SendSSDPNotify` 构造 NOTIFY 公告，关键字段包括 `HOST`、`CACHE-CONTROL: max-age=<lifetime>`、`LOCATION`、`SERVER`、`NT`、`USN`、`NTS: ssdp:alive`，以及 UDA 1.1 扩展 `BOOTID.UPNP.ORG`、`CONFIGID.UPNP.ORG`（第 679–682 行）。`BOOTID` 重启递增、`CONFIGID` 描述变更递增，是区分设备重启与配置变更的基线字段。

### 2.2 UDA 2.0 §2 描述与 XML 结构

[UPnP Device Architecture 2.0](上游原文/UPnP-DA-2.0/UPnP-arch-DeviceArchitecture-v2.0-20200417.pdf) §2（印刷页 51–69）规定设备描述以 XML 发布，其中 `<UDN>` 必须跨重启稳定并与发现报文的 `NT`/`USN` 前缀一致（印刷页 51）：

> "`<UDN>` Required. Unique Device Name. ... shall be the same over time for a specific device instance (i.e., shall survive reboots). shall match the field value of the NT header field in device discovery messages. shall match the prefix of the USN header field in all discovery messages."

§2 同时要求 `<serviceType>` 使用 `urn:schemas-upnp-org:service:<serviceType>:<ver>` 或厂商 URN 形式，`<serviceId>` 在设备描述内唯一（印刷页 52–53）；服务描述 `<scpd>` 的 `<specVersion>` 在 UDA 2.0 中 `<major>` 为 2、`<minor>` 为 0（印刷页 56）。MiniUPnPd [upnpdescgen.c](上游原文/miniupnpd-2.3.7/miniupnpd/upnpdescgen.c) 第 141 行输出 `root xmlns="urn:schemas-upnp-org:device-1-0"`，第 242–316 行给出 `/SCPDURL`、`/controlURL`、`/eventSubURL` 映射；可见 2.3.7 设备描述仍为 device-1-0 命名空间，核对时须以实际实现版本为准，不能仅凭规范版本号推断字段。

### 2.3 UDA 2.0 §3 控制与端口映射边界

UDA 2.0 §3（印刷页 71–78）规定控制协议栈为 SOAP over HTTP over TCP，§3.1 的 SOAP 1.1 UPnP Profile 要求 `<Envelope>` 与 `<Body>` 必选、UTF-8 序列化，动作请求携带 `SOAPACTION: "urn:schemas-upnp-org:service:serviceType:v#actionName"`；控制 URL 由 §2 描述中的 `<controlURL>` 按 RFC 3986 相对解析得到（印刷页 72）。

MiniUPnPd [upnpsoap.c](上游原文/miniupnpd-2.3.7/miniupnpd/upnpsoap.c) 第 2315–2324 行注册 `AddPortMapping`、`DeletePortMapping`、`GetSpecificPortMappingEntry`、`DeletePortMappingRange` 等动作，第 384–415 行 `AddPortMapping` 解析 `NewInternalClient`、`NewInternalPort`、`NewExternalPort`、`NewProtocol`、`NewPortMappingDescription` 与 `NewLeaseDuration` 参数；[upnpdescgen.c](上游原文/miniupnpd-2.3.7/miniupnpd/upnpdescgen.c) 第 102–116 行 `upnpallowedranges` 给出 `PortMappingLeaseDuration` 上限 `604800`（7 天）、`InternalPort` 范围 `1..65535`。[upnppermissions.c](上游原文/miniupnpd-2.3.7/miniupnpd/upnppermissions.c) 第 183–207 行解析 `allow|deny <端口范围> <ip/mask> <端口范围> <正则>` 规则，第 479–493 行 `check_upnp_rule_against_permissions` 按规则顺序返回允许或拒绝。因此端口映射边界由「LAN 来源可达 + 权限规则 + 动作参数校验」三层共同决定，蓝队应重点核对映射表增量而非仅看 SSDP 广播。

## 3. 只读命令卡

服务：SSDP/UPnP ｜ 端口：UDP 1900（M-SEARCH/NOTIFY）、`<DESC_PORT>`/TCP（XML 描述 GET）｜ 动作：只读发现与描述拉取，不发送任何 SOAP 写动作 ｜ 工具：`nmap`（`upnp-info` 脚本）、`curl`、Windows PowerShell `Get-Service`/`Get-NetUDPEndpoint` ｜ 适用系统与版本：Linux/Windows 主机，MiniUPnPd 2.3.7 与 Windows SSDP Discovery（SSDPSRV）基线 ｜ 前提：仅对自有或明确授权的隔离靶场执行；不执行 `AddPortMapping`/`DeletePortMapping` ｜ 占位符：`<TARGET_IP>`、`<DESC_PORT>`、`<LOCATION>` ｜ 证据状态：静态摘录

`nmap -Pn -sU -p 1900 --script upnp-info <TARGET_IP>`
条件：授权隔离网段内需要核对 SSDP 应答头与描述 URL 时使用。
作用：只发 UDP 1900 只读 M-SEARCH 与描述 GET，输出 `ST`/`USN`/`LOCATION`/`SERVER` 与服务列表，不写端口映射。
`curl -sS --max-time 5 <LOCATION>`
条件：已从 NOTIFY 或 M-SEARCH 应答取得只读 `<LOCATION>`，且目标为授权虚拟设备时使用。
作用：GET 设备描述 XML，核对 `<UDN>`、`<serviceType>`、`<SCPDURL>`、`<controlURL>`；不发送 SOAP POST。
`Get-Service SSDPSRV | Select-Object Name,Status,StartType`
条件：Windows 主机自查 SSDP Discovery 服务状态（Windows SSDP 基线）时使用。
作用：只读返回服务名、运行状态与启动类型，用于确认基线是否启用 SSDP 发现。
`Get-NetUDPEndpoint -LocalPort 1900 | Select-Object LocalAddress,LocalPort,OwningProcess`
条件：Windows 主机需要核对 UDP 1900 监听进程与绑定地址时使用。
作用：只读列出监听端点和所属 PID，再与进程清单比对，不改动服务或防火墙规则。

预期输出：`upnp-info` 返回 `LOCATION`/`USN`/`SERVER` 与服务 URN；`curl` 返回 `HTTP/1.x 200` 与 XML 描述；Windows 命令返回 `SSDPSRV` 状态与 UDP 1900 端点。无监听时 `nmap` 无 UPnP 字段、`curl` 超时或拒绝、`Get-NetUDPEndpoint` 无记录。

## 4. 检测观测与核对清单

### 4.1 蓝队端口映射表变更日志基线

| 字段 | 来源 | 基线核对用途 |
| --- | --- | --- |
| `ts`、`src_ip`、`src_mac`、`if_index` | 网关/防火墙日志 | 确认是否来自合法 LAN 接口与已知设备；排除非 LAN 来源 |
| `NT`/`ST`、`USN`、`NTS`、`CACHE-CONTROL: max-age` | SSDP NOTIFY/M-SEARCH | 建立设备与 UUID 清单，识别 describe 突发与异常 TTL |
| `BOOTID.UPNP.ORG`、`CONFIGID.UPNP.ORG` | SSDP NOTIFY（UDA 1.1 扩展） | 区分设备重启与描述变更；与映射表变更时间对齐 |
| `LOCATION` 主机名与端口 | SSDP NOTIFY/M-SEARCH | 核对描述 URL 是否指向预期设备与端口 |
| `SOAPACTION`、`action` | HTTP/SOAP 访问日志 | 区分只读 `Get*` 与变更类 `AddPortMapping`/`DeletePortMapping*` |
| `NewInternalClient`、`NewInternalPort`、`NewExternalPort`、`NewProtocol`、`NewLeaseDuration`、`NewPortMappingDescription` | SOAP 请求体（脱敏后） | 记录映射表增量与过期时间，核对是否指向非预期内部主机 |
| `result_code`、`error_description`、`rule_id` | 权限检查与动作响应 | 关联 `upnppermissions.c` 的 allow/deny 规则，发现反复被拒尝试 |
| `baseline_delta` | 变更日志比对结果 | 记录新增/删除/租约续期，作为告警与回滚依据 |

日志脱敏：不落盘完整 SOAP 请求体中的凭证或用户数据，只保留上述字段及存在性标记。

### 4.2 误报边界与核对清单

| 可疑信号 | 判读要点 | 常见误报 |
| --- | --- | --- |
| 短时间大量 M-SEARCH 或 NOTIFY | 核对 `ST`/`NT`、`MX` 与源主机角色；MiniUPnPd 默认 50 ms 延迟也会集中回包 | 系统服务启动、媒体/投屏应用发现、Windows SSDPSRV 定时公告 |
| 新增 `AddPortMapping` | 结合 `baseline_delta`、`NewInternalClient` 资产归属与 `NewLeaseDuration` 确认 | 合法视频会议、P2P 应用与游戏在创建临时映射 |
| 同一 `<USN>` 的 `BOOTID` 跳变 | 与设备重启日志对齐，检查是否伴随配置或映射表重建 | 电源波动、固件重启、DHCP 续租导致的重公告 |
| 映射被反复删除/重建或 `deny` 规则连续命中 | 关联 `src_ip`、动作频率与 `error_description` | 应用重连轮询、租约到期自动续期 |

- [ ] Windows 基线记录 `SSDPSRV` 启动类型、UDP 1900 监听端点与防火墙规则，变更需走审批。
- [ ] 网关仅允许受控 LAN 接口访问 UPnP 描述与控制 URL，禁止 WAN 侧触发。
- [ ] 端口映射表变更日志同时记录动作、参数关键字段、结果码与基线增量，并保留回滚前快照。
- [ ] 只读命令不在生产网段执行，不调用任何 SOAP 写入动作。
- [ ] ATT&CK ID：本页描述发现协议与映射边界，不凭猜测填编号；**写卡时核对**具体行为与最终 ID。

## 蓝队检查卡

- [SSDP与UPnP检查卡.md](SSDP与UPnP检查卡.md)：Windows/Linux SSDP 基线与监听端点只读核对、SSDP/SOAP 抓包字段、端口映射变更日志基线、规则方向与误报边界（B-DEEP-005，文档核对）。

## 5. 来源与许可

- 上游原文：UPnP Device Architecture Version 2.0（Open Connectivity Foundation，2020-04-17 文件版，<https://openconnectivity.org/upnp-specs/UPnP-arch-DeviceArchitecture-v2.0-20200417.pdf>，© 2015 OCF，按 OCF 条款引用）；MiniUPnPd `miniupnpd_2_3_7`（标签对象 `b9f21a9cfe9d90afbd87dcff290a8dc8c078409b`，<https://github.com/miniupnp/miniupnp>，BSD 3-Clause，[LICENSE](上游原文/miniupnpd-2.3.7/LICENSE)）。均于 2026-12-24 取得并原样保存；非 MIT 上游**独立归档，不并入自写 MIT 内容**。详见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**静态摘录**。适用条件：仅用于自有授权设备的只读核对、Windows SSDP 基线与蓝队日志字段设计；不构成对第三方网关写入配置的授权。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
