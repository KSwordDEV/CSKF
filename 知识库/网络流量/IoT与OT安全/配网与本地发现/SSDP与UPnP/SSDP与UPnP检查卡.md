# SSDP 与 UPnP 发现及端口映射变更检查卡

适用系统与版本：Windows 10/11/Server 2016–2025（SSDP Discovery 服务 `SSDPSRV`、UPnP Device Host `upnphost`）与 Linux 网关/主机（MiniUPnPd 2.3.7 口径、`ss`、`nmap` NSE `upnp-info`、`tshark` 4.4+）；UPnP 设备描述遵循 UPnP Device Architecture 2.0，实现命名空间可能仍为 `device-1-0`，以实际设备为准 ｜ 权限与前提：仅限自有或书面授权的隔离 LAN/网关；本卡只读查询服务、监听端点、抓包、设备描述与 XML，**禁止**调用 SOAP `AddPortMapping`/`DeletePortMapping`、不修改防火墙/网关配置 ｜ 完整命令：见 `## 完整命令`（Windows `Get-Service`/`Get-NetUDPEndpoint`/`Get-NetFirewallRule`、Linux `ss`、`nmap --script upnp-info`、只读 `curl`、`tshark` 抓包与离线过滤） ｜ 预期输出或字段样例：`SSDPSRV` 状态/启动类型、UDP 1900 监听 PID、`M-SEARCH`/`NOTIFY` 字段（`ST`/`NT`/`USN`/`LOCATION`/`BOOTID`/`CONFIGID`/`CACHE-CONTROL`）、描述 XML 的 `<UDN>`/`<serviceType>`/`<controlURL>`、映射变更字段 `SOAPACTION`/`NewInternalClient`/`NewLeaseDuration` ｜ 失败或空结果判据：`Get-Service` 服务不存在表示组件未安装/被移除而非一定安全；UDP 无应答可能是防火墙丢弃、单侧镜像或组播未转发；`nmap` 无 `upnp-info` 输出不等于网关无 UPnP，需结合监听端点、抓包与网关配置核对 ｜ 对应事件与日志字段：Windows 无固定 SSDP 事件 ID（服务/端点查询与防火墙事件字段见正文；Sysmon `<EVENT_ID>`=1 / Security 4688 用于进程命令行归因）；网关/防火墙映射日志自定义事件 `upnp.mapping.change`（写卡时核对）及字段 `ts`、`src_ip`、`SOAPACTION`、`NewInternalClient`、`NewInternalPort`、`NewExternalPort`、`NewProtocol`、`NewLeaseDuration`、`result_code`、`baseline_delta`；日志路径 `<LOG_PATH>`、抓包 `<PCAP_FILE>` ｜ 来源与许可：UPnP Device Architecture 2.0（OCF，2020-04-17）、MiniUPnPd 2.3.7（BSD-3-Clause）与库内归档源码、nmap/NSE 与 Microsoft 官方 cmdlet 文档；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-005`（补 Windows SSDP 基线，衔接 `B-DEEP-017`）。机制拆解与源码行号见 [README.md](README.md)；上游原文见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。映射表结合 NAT-PMP/PCP/dnsmasq 的完整检测见 [网关映射与本地解析.md](../../路由器与网关/网关映射与本地解析.md)（`B-DEEP-017`），跨协议解析能力见 [消费级IoT协议检测映射.md](../../资产检测与流量观测/消费级IoT协议检测映射.md)，本卡聚焦 SSDP 发现端口映射的窗口基线与只读核对。

## 适用系统与版本

- **SSDP/UPnP 协议面**：UDP 1900 承载 `M-SEARCH`（发现请求，发往 `239.255.255.250:1900`）与 `NOTIFY`（公告）；设备描述 XML 通过 HTTP GET `<LOCATION>` 获取，控制为 SOAP over HTTP over TCP。UDA 2.0 的 `<UDN>` 要求与发现报文的 `NT`/`USN` 前缀一致；`BOOTID.UPNP.ORG` 在设备重启后递增，`CONFIGID.UPNP.ORG` 在描述变更时递增（UDA 1.1 扩展，MiniUPnPd 2.3.7 `minissdp.c` 提供）。
- **Windows 基线**：`SSDPSRV` 为系统服务，`upnphost` 为 UPnP 设备主机服务；工作站/服务器若非媒体共享或特定 UPnP 需求，通常应禁用或按基线启用。UDP 1900 可能由共享 `svchost` 宿主进程监听，需用 `OwningProcess` 反查服务与 PID。
- **Linux 网关/MiniUPnPd**：默认监听 LAN 接口 UDP 1900；`upnppermissions.c` 决定哪些 LAN 源可执行 `AddPortMapping`，`upnpdescgen.c` 中租约上限常量 `604800` 秒（7 天）。某些实现不记录 SOAP 动作日志，需依赖网关 NAT/防火墙或镜像抓包。
- **版本差异**：Windows `Get-NetUDPEndpoint`/`Get-NetFirewallRule` 需 PowerShell `NetTCPIP`/`NetSecurity` 模块（Windows 8/Server 2012 及以上）；不同 Windows 版本服务默认启动类型与服务显示名可能有本地化差异，以 `Get-Service -Name` 的 Name 字段为准。

## 权限与前提

- Windows 只读查询通常普通用户即可读服务与端点；`Get-NetFirewallRule` 读取规则可能受权限/策略限制，失败记录为「未核实」。
- Linux 网关只读 shell 或授权配置导出；`ss -ulnp` 的非本用户进程信息可能需要 root/CAP_NET_ADMIN，`nmap`/`tshark` 需 `CAP_NET_RAW` 或 root。
- 只读命令不发送 SOAP 写动作；抓包接口 `<VLAN_IFACE>` 仅接隔离 LAN 镜像口。`curl <LOCATION>` 只 GET 描述 XML，不 POST 控制 URL。
- 占位符：`<TARGET_IP>`（授权 UPnP 网关/设备）、`<LOCATION>`（发现报文中的描述 URL）、`<DESC_PORT>`（描述端口）、`<VLAN_IFACE>`（隔离镜像口）、`<WINDOW_SEC>`、`<PCAP_FILE>`、`<LOG_PATH>`、`<EVENT_ID>`、`<USER>`、`<HOSTNAME>`。

## 完整命令

1. Windows 主机 SSDP 基线与监听端点（只读 PowerShell）：

```powershell
# 1) SSDP/UPnP 服务状态与启动类型（Name 为稳定英文服务名）
Get-Service -Name SSDPSRV, upnphost -ErrorAction SilentlyContinue |
    Select-Object Name, Status, StartType | Format-Table -AutoSize

# 2) UDP 1900 监听端点与所属进程（若 PID 为 svchost，继续反查服务）
Get-NetUDPEndpoint -LocalPort 1900 -ErrorAction SilentlyContinue |
    Select-Object LocalAddress, LocalPort, OwningProcess |
    ForEach-Object {
        $p = Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue
        [pscustomobject]@{ LocalAddress=$_.LocalAddress; LocalPort=$_.LocalPort
            PID=$_.OwningProcess; Process=$p.ProcessName }
    } | Format-Table -AutoSize

# 3) 防火墙中与 SSDP/UPnP 相关的规则（只读列出名称、方向、动作、启用状态）
Get-NetFirewallRule -ErrorAction SilentlyContinue |
    Where-Object { $_.DisplayName -match 'SSDP|UPnP' -or $_.Name -match 'SSDP|UPnP' } |
    Select-Object Name, DisplayName, Direction, Action, Enabled | Format-Table -AutoSize

# 4) 进程侧审计方向（仅离线读取已导出的日志时）：查找 upnpc 等工具调用
# Get-WinEvent -FilterHashtable @{LogName='Security'; Id=4688} -MaxEvents 200 |
#     Where-Object { $_.Message -match 'upnpc|AddPortMapping|DeletePortMapping' } |
#     Select-Object TimeCreated, Id, Message | Format-List
```

2. Linux 网关只读核对与抓包（隔离 LAN）：

```bash
# 1) 查看 UDP 1900 监听与进程（-u 只看 UDP，-l 监听，-n 不解析名，-p 显示进程）
ss -ulnp 'sport = :1900' 2>/dev/null
ps -eo pid,ppid,user,comm,args 2>/dev/null | grep -iE 'miniupnpd|upnpd|ssdp' | grep -v grep

# 2) 隔离授权设备只读发现与描述核验（只发 M-SEARCH 与描述 GET，不写映射）
nmap -Pn -sU -p 1900 --script upnp-info <TARGET_IP> 2>&1 | tee <EVID_DIR>/upnp_info_<ASSET_ID>.txt
curl -sS --max-time 5 '<LOCATION>' 2>&1 | tee <EVID_DIR>/upnp_desc_<ASSET_ID>.xml

# 3) 隔离镜像口被动抓包：UDP 1900 与可能出现的 SOAP 控制流量
tshark -i <VLAN_IFACE> -f "udp port 1900 or tcp port <DESC_PORT>" -a duration:<WINDOW_SEC> -w <PCAP_FILE>
echo "capture_rc=$?"

# 4) 离线统计 SSDP 请求/公告与来源分布（读 pcap，不主动发包）
tshark -r <PCAP_FILE> -Y 'udp.port == 1900' -T fields \
  -e frame.time_epoch -e ip.src -e ip.dst -e udp.payload 2>/dev/null \
  | awk -F '\t' '{print $2 "\t" $3}' | sort | uniq -c | sort -nr | head -n 30

# 5) 离线提取 SOAP 控制动作（只读观察；含 AddPortMapping/DeletePortMapping 即映射变更线索）
tshark -r <PCAP_FILE> -Y 'http.request.method == "POST" && (http contains "AddPortMapping" || http contains "DeletePortMapping")' \
  -T fields -e frame.time_epoch -e ip.src -e ip.dst -e http.request.uri -e http.soapaction 2>/dev/null | head -n 30
```

参数就地说明：`Get-NetUDPEndpoint -LocalPort 1900` 只列本机监听端点；`-ErrorAction SilentlyContinue` 让无监听时返回空结果而不中断；`nmap -sU -p 1900 --script upnp-info` 只做 UDP 探测与描述 GET；`tshark -f` 为抓包过滤器（BPF），`-Y` 为显示过滤；`http.soapaction` 字段名随 Wireshark 版本可能不同，先用 `tshark -G fields | grep -i soapaction` 核对，必要时直接用 `http contains "AddPortMapping"`。

## 预期输出或字段样例

`nmap --script upnp-info` 合成输出：

```text
PORT     STATE SERVICE
1900/udp open  ssdp
| upnp-info:
|   Location: http://192.0.2.1:<DESC_PORT>/rootDesc.xml
|     Server: Linux/5.x UPnP/1.0 MiniUPnPd/2.3.7
|     USN: uuid:<UDN>-0000::urn:schemas-upnp-org:device:InternetGatewayDevice:1
|     ST: urn:schemas-upnp-org:device:InternetGatewayDevice:1
|_    BootID: <BOOTID>
```

设备描述与映射日志合成样例（只保留字段名与脱敏值）：

```text
HTTP/1.1 200 OK
<root xmlns="urn:schemas-upnp-org:device-1-0">
  <device><UDN>uuid:<UDN></UDN><serviceType>urn:schemas-upnp-org:service:WANIPConnection:1</serviceType>
  <serviceId>urn:upnp-org:serviceId:WANIPConn1</serviceId>
  <controlURL>/ctl/IPConn</controlURL></device></root>

SOAPACTION: "urn:schemas-upnp-org:service:WANIPConnection:1#AddPortMapping"
NewInternalClient=192.0.2.45 NewInternalPort=8080 NewExternalPort=<EXTERNAL_PORT> NewProtocol=TCP NewLeaseDuration=3600 result_code=0
```

判读要点：`LOCATION` 应指向隔离网段内预期网关与端口；`Server`/`USN` 突变可能对应固件升级或设备替换；映射变更字段中的 `NewInternalClient` 不在资产台账、`NewLeaseDuration` 超过基线或非变更窗口出现 `AddPortMapping` 时应提级复核。

## 失败或空结果判据

- **`Get-Service` 报找不到服务**：Windows 版本移除/未安装 SSDP 组件，或服务被卸载；记录「组件不存在」，不能自动视为安全，仍需核对是否有第三方 UPnP 守护进程。
- **`Get-NetUDPEndpoint` 无记录**：可能未启用 SSDP、服务未运行或权限受限；与 `Get-Service` 结果交叉核对，空结果不证明 LAN 中无 UPnP 设备。
- **`nmap` 无 `upnp-info` 输出**：可能 UDP 1900 被防火墙丢弃、目标不回单播 M-SEARCH、目标只响应组播或脚本未安装；改用隔离镜像抓包和网关描述文件核对。
- **`curl <LOCATION>` 超时/拒绝/`404`**：`LOCATION` 中的主机名可能为链路本地名或仅网关自身可达；从分析主机无法解析时在授权网关本机或隔离跳板核对，不将其判为服务不存在。若返回 XML 但命名空间为 `device-1-0`，属实现差异，不代表规范伪造。
- **抓包只看到 `M-SEARCH` 无响应或只看到 `NOTIFY`**：镜像口位置只覆盖一侧、交换机过滤组播、VLAN 边界或采集窗口短；空响应不是「无 UPnP 服务」。
- **网关无 SOAP/映射日志**：MiniUPnPd 默认可能不记录服务调用日志，需检查 `miniupnpd` 启动参数/日志配置并补充网关防火墙/NAT 日志与抓包，不要用「日志为空」判定「无映射变更」。
- **`http.soapaction` 字段为空**：字段名随版本变化；改用 `tshark -V` 查实际字段或原始文本搜索 `AddPortMapping`，不要因字段空就放过。

## 对应事件与日志字段

SSDP/UPnP 无统一 Windows 事件 ID；Windows 侧以服务/端点/防火墙查询为主，进程侧可用 Sysmon/4688 归因，网关与镜像抓包使用自定义事件。`<LOG_PATH>` 为导出的日志文件，`<EVENT_ID>` 为实际事件号或自定义事件名（写卡时核对）。

| 数据源与路径占位符 | 事件类型 / `<EVENT_ID>` | 关键字段 | 用途与注意 |
| --- | --- | --- | --- |
| Windows `Get-Service`/`Get-NetUDPEndpoint` 输出 `<LOG_PATH>` | 非事件；主机基线快照 | `Name`、`Status`、`StartType`、`LocalAddress`、`LocalPort`、`OwningProcess`、`Process` | 核对 `SSDPSRV`/`upnphost` 状态与 UDP 1900 监听；共享 `svchost` 需反查服务 |
| Windows 防火墙事件 `<LOG_PATH>` | WFP 事件 **5152**（阻止数据包）、**5156**（允许连接，写卡时核对） | `DestAddress`、`DestPort`、`Protocol`、`Application`、`Direction` | 观察 1900/描述端口异常连接；多播与正常发现也会命中，需结合资产白名单 |
| Windows Security/Sysmon `<LOG_PATH>` | Sysmon `<EVENT_ID>`=**1**（ProcessCreate）、Security **4688** | `Image`、`CommandLine`、`ParentImage`、`User`、`TimeCreated` | 查找 `upnpc`、`MiniUPnP`、`AddPortMapping` 等映射操作工具；4688 命令行需开启命令行审计 |
| SSDP 抓包/标准化日志 `<LOG_PATH>` | 自定义 `ssdp.msearch`/`ssdp.notify`（写卡时核对） | `frame.time_epoch`、`ip.src`、`ip.dst`、`udp.port`、`ST`、`NT`、`USN`、`MX`、`LOCATION`、`SERVER`、`CACHE-CONTROL`、`BOOTID.UPNP.ORG`、`CONFIGID.UPNP.ORG` | 无专用解析器时从 `udp.payload` 提取；统计源、频次、TTL 与 `LOCATION` 指向 |
| SOAP/HTTP 控制抓包 `<LOG_PATH>` | 自定义 `upnp.soap.request`（写卡时核对） | `http.request.method`、`http.request.uri`、`SOAPACTION`/`http.soapaction`、`AddPortMapping`/`DeletePortMapping`、`NewInternalClient`、`NewInternalPort`、`NewExternalPort`、`NewProtocol`、`NewLeaseDuration`、`result_code` | 只记录动作名、关键参数与结果码，不落盘完整 SOAP 请求体中的用户数据 |
| 网关映射表/防火墙日志 `<LOG_PATH>` | 自定义 `upnp.mapping.change` | `ts`、`src_ip`、`src_mac`、`if_index`、`action`、`rule_id`、`result_code`、`error_description`、`baseline_delta`、`rollback_ref` | 作为映射表变更的权威证据；保留变更前后快照与回滚记录 |

## 规则方向与误报基线

- **资产基线**：
  1. Windows：记录每类终端/服务器 `SSDPSRV`/`upnphost` 允许状态（通常服务器禁用，媒体/投屏终端按需启用）、UDP 1900 监听进程与防火墙规则清单。
  2. 网关：记录允许 UPnP 的 LAN 接口、允许执行 `AddPortMapping` 的源网段/主机、租约上限基线（租约时长与数量）、描述 URL 所在主机与端口、正常 `BOOTID`/`CONFIGID` 变化窗口。
- **规则方向**：
  1. 非维护窗口或非白名单工作站出现 `AddPortMapping`，尤其 `NewInternalClient` 指向非资产台账设备或 `NewLeaseDuration` 大于基线/常量上限（写卡时按网关实现核对）。
  2. 映射被反复删除/重建、`deny` 规则连续命中，或同一源短时间内大量 `M-SEARCH`（`ST: ssdp:all`/`upnp:rootdevice`）属于扫描/滥用线索。
  3. `LOCATION` 从私网地址变为公网地址/异常端口，`SERVER`/`USN` 在非升级窗口变化，或 `BOOTID.UPNP.ORG` 异常跳变伴随映射表重建。
  4. Windows 侧在禁止 UPnP 的资产上出现 `SSDPSRV` 从 `Disabled` 变为 `Running` 或新增 UDP 1900 监听，或进程命令行执行 `upnpc -a`/`AddPortMapping`。
- **误报边界**：会议软件、P2P/游戏、打印机与投屏、Windows 网络发现、路由器双栈/重启、DHCP 续租与租约到期自动续期、合法 UPnP 应用临时映射都会产生正常变更；用资产台账、变更工单、源/目的与租赁时长联合判定，不以单条 M-SEARCH 或单次映射告警。
- **ATT&CK**：不凭猜测填 Technique ID；**写卡时核对**具体行为与编号。

## 来源与许可

- UPnP Device Architecture Version 2.0（Open Connectivity Foundation，2020-04-17 文件版，<https://openconnectivity.org/upnp-specs/UPnP-arch-DeviceArchitecture-v2.0-20200417.pdf>，© 2015 OCF，按 OCF 条款引用）；库内归档见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- MiniUPnPd `miniupnpd_2_3_7`（标签对象 `b9f21a9cfe9d90afbd87dcff290a8dc8c078409b`，<https://github.com/miniupnp/miniupnp>，BSD 3-Clause，[LICENSE](上游原文/miniupnpd-2.3.7/LICENSE)），库内 [minissdp.c](上游原文/miniupnpd-2.3.7/miniupnpd/minissdp.c)、[upnpsoap.c](上游原文/miniupnpd-2.3.7/miniupnpd/upnpsoap.c)、[upnppermissions.c](上游原文/miniupnpd-2.3.7/miniupnpd/upnppermissions.c)、[upnpdescgen.c](上游原文/miniupnpd-2.3.7/miniupnpd/upnpdescgen.c) 独立归档，不并入自写 MIT 内容。
- 工具文档：Microsoft Learn `Get-Service`、`Get-NetUDPEndpoint`、`Get-NetFirewallRule`、`Get-Process`（<https://learn.microsoft.com/powershell/>，Microsoft 文档许可）；Nmap 官方文档与 `upnp-info` NSE 脚本（<https://nmap.org/nsedoc/scripts/upnp-info.html>，Nmap 公共许可/项目文档）；Wireshark/TShark 文档（<https://www.wireshark.org/docs/>，GPL-2.0-or-later）。
- 库内材料：[README.md](README.md)（R-DEEP-006 机制拆解）、[网关映射与本地解析.md](../../路由器与网关/网关映射与本地解析.md)（`B-DEEP-017` 映射表/NAT-PMP/PCP/dnsmasq）、[消费级IoT协议检测映射.md](../../资产检测与流量观测/消费级IoT协议检测映射.md)（协议解析与误报基线）；待办来源 `BLUE-HANDOFF.md` 条目 `B-DEEP-005`。
- 取得时间与版本：2026-12-24；规范、源码按库内归档版本核对，Windows/Linux 命令按各工具官方文档语法核对，未在真实网关或 Windows 主机执行。
- 许可与适用条件：本卡自写文字与命令示例采用 MIT；上游规范、源码与工具文档沿用各自许可。仅用于自有/授权设备的只读核对与隔离 LAN 被动抓包；不提供对第三方网关的配置写入或端口映射操作步骤。

## 证据状态

文档核对。基于库内归档 UDA 2.0 与 MiniUPnPd 2.3.7 源码、既有网关映射检查卡与官方工具文档核对；未在 Windows 主机、实体网关或隔离 VLAN 实际执行命令/抓包，规则方向未在 SIEM 实测。
