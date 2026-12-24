# mDNS 与 DNS-SD 枚举、缓存冲突检查卡

适用系统与版本：Linux 主机/网关（Avahi 0.8 守护进程与 `avahi-browse`、`tshark` 4.4+、`tcpdump` 4.99+）及同网段自有 IoT/办公设备；信号字段以 `avahi-browse --version`、`tshark -G fields` 现场核对 ｜ 权限与前提：仅限自有设备、隔离 VLAN 或授权镜像口；`avahi-browse` 只需本机 D-Bus 访问，抓包需 `CAP_NET_RAW` 或 root；本卡只读，不发送 mDNS 探测、冲突应答或服务伪造，不改 Avahi 配置 ｜ 完整命令：见 `## 完整命令`（`avahi-browse -art` 服务枚举、`journalctl` 守护日志检索、`tshark` 隔离 VLAN 抓包与离线字段提取、`tshark -G fields` 字段名核对） ｜ 预期输出或字段样例：元查询与服务实例列表、单源查询/应答计数、最长标签长度、TTL 分布、cache-flush 位统计、冲突/探测重启日志行 ｜ 失败或空结果判据：`avahi-browse` 无输出可能是本机无 Avahi、目标服务仅发单播应答或 VLAN 隔离；抓包无 `dns` 解析字段可能是端口未映射到 DNS 解析器或字段名随版本变化；空结果不代表网段内无 mDNS ｜ 对应事件与日志字段：无固定 Windows `<EVENT_ID>`；`journalctl`/syslog `<LOG_PATH>` 的 `_SYSTEMD_UNIT=avahi-daemon.service`、`__REALTIME_TIMESTAMP`、`MESSAGE`；抓包标准化事件 `mdns.query`/`mdns.response`（自定义，写卡时核对）字段 `qname`、`qtype`、`TTL`、`cache_flush`、`ANCOUNT`、`src_ip`；Sysmon 仅在观测主机上有 mDNS 查询进程归因时作补充（写卡时核对） ｜ 来源与许可：RFC 6762/6763（IETF Trust）、Avahi 0.8（LGPL-2.1-or-later）与库内归档源码；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-004`（扩展 `R-RF-05/09`，衔接 `B-RF-05`）。机制拆解、RFC 行号与 Avahi 源码依据见 [README.md](README.md)，上游原文见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；跨协议解析器能力与误报基线见 [消费级IoT协议检测映射.md](../../资产检测与流量观测/消费级IoT协议检测映射.md)。本卡不重复机制正文，只给可执行只读命令、字段判据与规则方向。

## 适用系统与版本

- **协议与端口**：mDNS 使用 UDP 5353，IPv4 组播 `224.0.0.251`、IPv6 `ff02::fb`；查询与响应共用端口，响应标志位 `QR=1`。DNS-SD 服务类型枚举使用 PTR 查询 `_services._dns-sd._udp.<DOMAIN>`；实例枚举查询 `<SERVICE_TYPE>.<DOMAIN>` 的 PTR，再查 SRV/TXT。
- **实现差异**：Linux 常见 Avahi 0.8（RHEL/Rocky 8–9、Ubuntu 20.04–24.04 等）；嵌入式设备、macOS/Windows 可能使用 mDNSResponder 或其他实现，不提供 Avahi 命令行，只能用抓包与设备/网关日志观测。`avahi-browse -t` 会在转储本地缓存后退出，可能看不到尚未缓存的新服务；持续观察以抓包为准。
- **解析前提**：`tshark` 把 mDNS 报文交给 DNS 解析器展示字段；不同版本字段名可能为 `dns.qry.name`、`dns.resp.name`、`dns.resp.ttl` 等，启用前用 `tshark -G fields | grep -E 'dns\.(qry|resp|count|flags)'` 核对。

## 权限与前提

- 抓包接口 `<VLAN_IFACE>` 必须是隔离 VLAN 的镜像口或虚拟设备接口；不要在生产办公网或第三方网络抓包或注入报文。
- 抓包只落本地证据目录 `<EVID_DIR>`，不把可能含设备序列号、TXT 路径或固件信息的原始载荷上传公开仓库；报告只保留脱敏统计与合成示例。
- 占位符：`<VLAN_IFACE>`（隔离接口）、`<WINDOW_SEC>`（采集秒数）、`<PCAP_FILE>`（抓包文件）、`<LOG_PATH>`（导出的日志路径）、`<SERVICE_TYPE>`（如 `_http._tcp.lab.test`）、`<INSTANCE_NAME>`、`<DOMAIN>`（如 `lab.test`）、`<TTL>`、`<TARGET_IP>`、`<EVENT_ID>`。

## 完整命令

1. 只读枚举本机缓存与 Avahi 日志（Linux 网关/测试主机）：

```bash
# 版本与本机 Avahi 服务状态（只读）
avahi-browse --version 2>&1 | head -n 1
systemctl is-active avahi-daemon 2>/dev/null; systemctl is-enabled avahi-daemon 2>/dev/null

# -a 枚举所有服务类型，-r 解析实例为地址与端口，-t 转储后退出，-d 指定测试域
# 输出可保存为证据，但不要复制到公开仓库（含设备实例名与 TXT 键）
avahi-browse -art -d <DOMAIN> 2>&1 | tee <EVID_DIR>/avahi_browse_<ASSET_ID>.txt

# 只看元查询服务类型清单（-a 与 -t 同用）
avahi-browse -at 2>&1 | awk '/^\+/ {print $4, $5}' | sort -u | head -n 50

# 守护进程日志（只读）：查缓存淘汰、goodbye、冲突探测重启相关行
journalctl -u avahi-daemon --since "<START_TIME>" --until "<END_TIME>" --no-pager 2>/dev/null \
  | grep -Ei 'withdraw|goodbye|conflict|probing|registering|collision|cache' | tail -n 100
```

2. 隔离 VLAN 被动抓包与离线字段提取（在放行镜像口的主机上执行，只发抓包不主动发包）：

```bash
# 限定 UDP 5353，采集固定时间窗到本地文件；需要 CAP_NET_RAW/root
tshark -i <VLAN_IFACE> -f "udp port 5353" -a duration:<WINDOW_SEC> -w <PCAP_FILE>
echo "capture_rc=$?"

# 先核对本机 tshark 字段名，避免照抄字段在版本升级后为空
tshark -G fields 2>/dev/null | grep -E '^F\s+.*\tdns\.(qry|resp|count|flags)' | head -n 30

# 元查询与服务类型枚举：qname 命中 _services._dns-sd._udp 或 _dns-sd._udp，统计源与次数
tshark -r <PCAP_FILE> -Y 'dns.flags.response == 0 && dns.qry.name contains "_dns-sd._udp"' \
  -T fields -e frame.time_epoch -e ip.src -e dns.qry.name -e dns.qry.type 2>/dev/null \
  | awk -F '\t' '{print $2 "\t" $3 "\t" $4}' | sort | uniq -c | sort -nr | head -n 40

# 响应侧：源、响应名、类型、TTL、应答数，统计单源高频应答与 TTL 分布
tshark -r <PCAP_FILE> -Y 'dns.flags.response == 1 && udp.port == 5353' \
  -T fields -e frame.time_epoch -e ip.src -e dns.resp.name -e dns.resp.type -e dns.resp.ttl -e dns.count.answers 2>/dev/null \
  | awk -F '\t' '{print $2 "\t" $4 "\t" $5}' | sort | uniq -c | sort -nr | head -n 40
```

3. 以抓包文件路径和字段核对结果为准；若 `<PCAP_FILE>` 未显示字段，先确认 `tshark -r <PCAP_FILE> -Y 'udp.port == 5353' -T fields -e udp.payload` 有载荷，再用 `-V` 查看解析器树中实际字段名并替换命令。

## 预期输出或字段样例

`avahi-browse -art` 合成形态（实例名与 TXT 值均已脱敏）：

```text
+ eth0 IPv4 <INSTANCE_NAME> _http._tcp local
= eth0 IPv4 <INSTANCE_NAME> _http._tcp local
   hostname = [<HOSTNAME>.local]
   address = [192.0.2.20]
   port = [8080]
   txt = ["model=<MODEL>" "fw=<VERSION>"]
```

离线字段统计合成输出（仅示意列含义，非实测）：

```json
{
  "window_sec": 60,
  "source_count": 5,
  "meta_query_count": 12,
  "service_types_observed": ["_http._tcp.lab.test", "_ipp._tcp.lab.test"],
  "max_answers_per_response": 8,
  "ttl_values": {"120": 42, "4500": 18, "0": 2},
  "sources_with_txt_over_200_bytes": 1,
  "unanswered_probe_like_lines": 0
}
```

判读要点：

- `ttl=0` 是 goodbye（撤销通告），需要结合时间窗判断是设备下线还是服务切换；不要只凭 TTL=0 判攻击。
- 元查询后紧跟大量不同服务类型实例枚举，可能是网络管理/资产盘点工具或设备扫描，需要按源资产基线核对。
- 同一 `<INSTANCE_NAME>` 短时间内出现不同 `SRV.target`/端口或大量探测重启，才是名称冲突/仿冒的调查线索。

## 失败或空结果判据

- **`avahi-browse` 报 `Failed to create client object` / `Daemon not running`**：本机未启动 Avahi 或 D-Bus 不可用；不是目标网段无服务。改用隔离抓包或授权网关的 mDNS 转发/反射日志。
- **`avahi-browse` 输出为空但抓包有 UDP 5353**：Avahi 只监听本机可达接口与允许的 domain；检查 `-d <DOMAIN>` 是否与实际域一致（`.local` 也可能被配置成自定义域），并核对是否在正确网卡/命名空间。
- **`tshark` 无 `dns.*` 字段**：先看 `-V` 是否只显示 `Data`（解析器未把 5353 当 DNS），核对端口映射或版本字段名；可先用 `udp.payload` 粗看 `_dns-sd` 字符串，但不能以此替代结构化解析。
- **抓包为空**：接口未接镜像、VLAN tag 过滤、交换机未转发多播、权限不足或抓包窗口太短；空 pcap 不能写成「无 mDNS 流量/无风险」。
- **设备使用单播应答或仅 mDNS 代理**：会缺少部分响应记录；需要结合 `QS`（QU）位、网关 mDNS 中继日志与设备侧日志补齐，写卡时核对。
- **TXT 记录可能含设备序列号、路径或密钥**：报告中只写字段名、长度、键数量；不落盘原值，不把敏感 TXT 复制到工单或公开仓库。

## 对应事件与日志字段

本卡没有固定 Windows 事件 ID；各观测源字段如下（`<LOG_PATH>` 为对应日志或导出文件，`<EVENT_ID>` 为自定义事件名时写卡时核对）：

| 观测源与路径占位符 | 事件类型 / `<EVENT_ID>` | 关键字段 | 说明 |
| --- | --- | --- | --- |
| `tshark` 抓包/离线 JSON `<LOG_PATH>` | 自定义标准化事件 `mdns.query`、`mdns.response`（写卡时核对） | `frame.time_epoch`、`ip.src`、`ip.dst`、`dns.qry.name`、`dns.qry.type`、`dns.flags.response`、`dns.resp.name`、`dns.resp.type`、`dns.resp.ttl`、`dns.count.answers`、`udp.port` | 组播目的地址 `224.0.0.251`（IPv4）/`ff02::fb`（IPv6）；cache-flush 位在 DNS CLASS 最高位，原始位需按 `-V` 或解码脚本核对 |
| `journalctl`/syslog 导出 `<LOG_PATH>` | `avahi-daemon.service` 日志行（无 Windows 事件号） | `__REALTIME_TIMESTAMP`、`_SYSTEMD_UNIT`、`SYSLOG_IDENTIFIER`、`MESSAGE`、`_HOSTNAME` | 只读导出，MESSAGE 中不记录真实密钥；日志级别需能观察到通告/冲突/缓存事件 |
| Zeek `conn.log`/`dns.log`（若启用 5353 解析） | `conn`、`dns` 记录 | `ts`、`uid`、`id.orig_h`、`id.resp_h`、`id.resp_p`、`proto`、`duration`、`orig_bytes`、`resp_bytes`、`query`、`qtype_name`、`answers`、`TTLs` | 是否解析 5353 取决于 Zeek 版本与端口注册，启用前用 `zeek -NN` 与日志核对 |
| 网关/交换机侧 DHCP、mDNS 中继日志 `<LOG_PATH>` | 设备/Wi-Fi 关联与转发日志（自定义事件名写卡时核对） | `mac`、`vlan`、`ap_name`、`ip`、`lease_time`、`forwarded` | 用于把抓包中的源 IP 关联到授权资产，识别跨 VLAN 反射或非法中继 |

## 规则方向与误报基线

- **基线先行**：按 VLAN/接口维护预期 `service_types` 集合、允许的源资产及其 IP/MAC、正常 TTL 范围、单源每分钟响应数 P95；基线至少覆盖工作日与夜间/周末两个时段。
- **规则方向**：
  1. 单源在 `<WINDOW_SEC>` 内向 `224.0.0.251:5353` 发送大量 `_services._dns-sd._udp` 元查询或短时间枚举多个 `<SERVICE_TYPE>`（扫描/资产盘点或异常主机）。
  2. 同一 `<INSTANCE_NAME>` 在短时间内出现不同 `SRV.target` 或端口，且伴随 `TTL=0`/冲突探测重启日志（名称冲突或服务仿冒线索）。
  3. 非白名单源对办公 VLAN 发送大量响应或异常长 TXT（>200 字节）且 TXT 键名含 `path`、`token`、`key` 等字段（信息暴露方向）。
  4. 跨 VLAN 或目的地址为单播的大量 mDNS 应答（中继配置错误或跨网段放大线索）。
- **误报边界**：设备上线/休眠唤醒、Wi-Fi 漫游、打印机/投屏/媒体发现、网络管理盘点、Avahi 250 ms 通告抖动与缓存半 TTL 刷新都会产生正常突发；Apple/Windows 设备常周期性重公告。必须把源 IP/MAC 与资产台账、VLAN 拓扑、变更单关联后再告警，不以单包或单次 TTL=0 定论。
- **ATT&CK**：本卡只描述协议观测与基线，不凭猜测填 Technique ID；**写卡时核对**具体行为与适用版本。

## 来源与许可

- RFC 6762 *Multicast DNS*（IETF，2013-02，<https://www.rfc-editor.org/rfc/rfc6762.txt>）与 RFC 6763 *DNS-Based Service Discovery*（IETF，2013-02，<https://www.rfc-editor.org/rfc/rfc6763.txt>）；库内归档见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；RFC 文本按 IETF Trust 版权与 RFC 引用条款使用。
- Avahi `v0.8`（标签对象 `f060abee2807c943821d88839c013ce15db17b58`，<https://github.com/avahi/avahi>，LGPL-2.1-or-later），库内 [LICENSE](上游原文/avahi-v0.8/LICENSE) 与源码独立归档，不并入自写 MIT 内容。
- 工具文档：Avahi `avahi-browse(1)`（<https://manpages.debian.org/> 或发行版 man 手册，LGPL-2.1-or-later 项目文档按上游声明）、Wireshark/TShark 官方文档（字段显示过滤器与 `-T fields`，<https://www.wireshark.org/docs/wsug_html_chunked/TShark.html>，GPL-2.0-or-later）；`tshark -G fields` 为字段名最终核对依据。
- 库内材料：[README.md](README.md)（R-DEEP-005 机制与源码拆解）、[消费级IoT协议检测映射.md](../../资产检测与流量观测/消费级IoT协议检测映射.md)（Suricata/Zeek 解析能力与误报基线）；待办来源 `BLUE-HANDOFF.md` 条目 `B-DEEP-004`。
- 取得时间与版本：规范/源码按库内 2026-12-24 归档版本核对；Avahi 0.8、tshark 字段名按官方文档与本地 `-G fields` 核对方式描述，未在隔离 VLAN 实际抓包。
- 许可与适用条件：本卡自写文字与命令示例采用 MIT；上游 RFC、Avahi 与工具文档沿用各自许可。仅用于自有设备/授权隔离 VLAN 的离线与被动观测；不用于向第三方网络发起探测或冲突注入。

## 证据状态

文档核对。机制与字段来源已对照库内归档 RFC/Avahi 源码与既有检测映射核对；未在工作区实际执行抓包、未启动 Avahi 或运行规则，命令中的阈值与字段名需在隔离环境按本地版本复核。
