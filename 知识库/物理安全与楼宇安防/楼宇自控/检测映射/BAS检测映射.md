# 楼宇自控检测映射：BACnet/IP 服务频率、未授权主站与写类功能码规则、VLAN/ACL 基线

适用系统与版本：楼宇自控（BAS/BMS）网络中 BACnet/IP 设备（控制器 DDC/PLC 网关、楼层控制器、末端执行器网关、上位机 BMS 工作站、BBMD 广播管理设备）及集成 Modbus/BACnet 的多协议网关；被动抓包离线 pcap、镜像流量 Suricata（UDP 47808 检测规则）与 TShark/Wireshark 解析日志；Linux 边界防火墙（nftables/iptables）与交换机 ACL 文本基线 ｜ 权限与前提：只对授权隔离靶场/楼控镜像流量做离线分析；被动抓包 pcap 文件只读权限；防火墙/交换机配置导出文本只读权限；本卡**不向任何 BACnet 设备发送写属性、重启、时间同步或广播控制指令**，也不发送 Who-Is 扫描生产楼控网 ｜ 完整命令：见 `## 完整命令`（TShark 离线 pcap 读取与字段提取、Python 标准库直接解析经典 libpcap 文件统计 Who-Is/ReadProperty/COV/写类服务码与源 IP 频率、Suricata 基于 UDP 载荷绝对偏移的写类功能码与非授权主站规则草案、Linux nftables/iptables 只读规则核查与 ACL 基线比对脚本） ｜ 预期输出或字段样例：按源 IP 统计的 Who-Is/ReadProperty/COV 请求/写类功能码次数与每秒峰值速率、非白名单源 IP 发起 WriteProperty（服务号 15）/WritePropertyMultiple（16）/DeviceCommunicationControl（17）/ReinitializeDevice（20）或订阅 COV 的记录、异常 BVLC 功能码分布、VLAN/ACL 未隔离违规项 JSON ｜ 失败或空结果判据：Suricata 手写偏移规则只匹配**无路由/源地址字段（NPDU control=0x00）且非分段**的 BVLC `Original-Unicast-NPDU`（`0x0a`）单包请求——跨网段经 BBMD 路由转发的 BACnet 帧 NPDU control 含 `0x20`（目的地址字段存在）时 APDU 偏移后移，纯偏移规则会漏报；广播帧（`0x0b` Original-Broadcast-NPDU）不在仅查 `0x0a` 的规则范围内；pcap 若非以太网链路类型（如 Linux cooked SLL）字段偏移不同需先 `capinfos` 确认 ｜ 对应事件与日志字段：Suricata EVE `<LOG_PATH>`（`event_type="alert"` 时 `<EVENT_ID>`=`alert.signature_id`；`event_type="flow"` 时流统计字段 `flow.bytes_toserver`/`flow.bytes_toclient`）、Zeek `conn.log` `<LOG_PATH>`（`id.orig_h`、`id.resp_h`、`id.resp_p`、`orig_pkts`、`orig_bytes`、`duration`）、控制器自身事件/审计日志 `<LOG_PATH>`（厂商 `<EVENT_ID>`：点位越限、写操作记录、通信中断、控制器重启）、Linux nftables/iptables 日志 `<LOG_PATH>`（内核 `NFLOG`/`iptables LOG` 前缀报文字段 `SRC`、`DST`、`SPT`、`DPT`、`PROTO`） ｜ 来源与许可：ASHRAE Standard 135（BACnet）公开概览与 Wireshark/tshark 协议字段文档、NIST SP 800-82 Rev.3、ISA/IEC 62443 标准框架（IEC 62443-3-2 区域与管道、62443-3-3 系统安全要求）、GB/T 22239-2019 工业控制系统安全扩展要求、Suricata 规则文档；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

楼控网络（暖通空调、给排水、照明、电梯接口、冷热源群控）的传统 BACnet/IP **本身没有应用层用户认证与加密**（BACnet/SC 安全连接规范除外，现场大规模存量多为传统 BACnet/IP over UDP 47808），因此防守高度依赖**网络分区（VLAN/ACL/区域与管道）+ 已知主站 IP 白名单 + 对写类服务与异常发现/订阅频率的被动监控**。本卡严格只写蓝队观测与加固，不提供对楼控设备写属性、改设定值或重启的操作步骤。

## 适用系统与版本

- **BACnet/IP 帧结构与关键偏移（理解规则边界用）**：
  - 端口：`47808/udp`（0xBAC0）。BVLC（BACnet Virtual Link Control）头 4 字节：byte 0 = `0x81`（BACnet/IP 协议标识），byte 1 = BVLC 功能码（`0x0a` Original-Unicast-NPDU、`0x0b` Original-Broadcast-NPDU、`0x04` Forwarded-NPDU、`0x05` Register-Foreign-Device 等），bytes 2–3 = BVLC 总长度（含 BVLC 头自身 4 字节，大端 u16）。
  - NPDU（网络层协议数据单元）：紧跟 BVLC 后，byte 4 = 版本 `0x01`，byte 5 = control 控制字节。control 关键位：`0x80` 网络消息（network message，后面是网络层管理消息类型而非 APDU）、`0x20` 目的地址说明符存在（含 DNET/DLEN/DADR + 跳数 Hop Count）、`0x04` 源地址说明符存在（含 SNET/SLEN/SADR）。当 control = `0x00` 时无路由地址字段，**APDU 从 UDP 载荷第 6 字节（0 起始）开始**。
  - APDU 非分段确认请求（Confirmed-Request）：当 APDU 起始在绝对偏移 6 时，`byte 6` = APDU 第 1 字节（非分段确认请求值为 `0x00`，分段标志位为 `0x04`），`byte 7` = 最大 APDU 长度编码，`byte 8` = invoke ID（调用标识号），`byte 9` = **Confirmed service choice（确认服务选择码）**。
  - 常用确认服务选择码（十进制 / 十六进制，依据 ASHRAE 135 与 Wireshark `bacapp` 枚举）：
    - `5`（`0x05`）SubscribeCOV（订阅变化报告——正常 BMS 主站对控制器订阅很正常，非白名单源发起 SubscribeCOV 可疑）；
    - `8`（`0x08`）AddListElement、`9`（`0x09`）RemoveListElement（列表元素增删，常用于 COV/报警接收者列表变更——非授权增删报警接收者会改报警投递目标！）；
    - `10`（`0x0a`）CreateObject、`11`（`0x0b`）DeleteObject（对象增删，高风险写类操作）；
    - `12`（`0x0c`）ReadProperty（读属性——最常见正常读取；**非白名单源**或短时全网横扫式 ReadProperty 属于扫描/测绘信号）；
    - `14`（`0x0e`）ReadPropertyMultiple（批量读多属性，同样只读但高频批量拉取特征明显）；
    - `15`（`0x0f`）WriteProperty（写属性——**写类核心监控目标**；正常 BMS 也会写设定值 Present_Value 或排程，因此规则不是「见 WriteProperty 就判攻击」，而是「非白名单主站/非维护窗口/异常目标属性 ID 的 WriteProperty」）；
    - `16`（`0x10`）WritePropertyMultiple（批量写属性）；
    - `17`（`0x11`）DeviceCommunicationControl（设备通信控制——可令设备停止通信或重启通信状态，高风险服务）；
    - `20`（`0x14`）ReinitializeDevice（设备重新初始化/重启指令——高危操作，正常运行中极少见）。
  - 未确认请求（Unconfirmed-Request）当 APDU 在偏移 6 时：`byte 6` = `0x10`（PDU type 1），`byte 7` = **Unconfirmed service choice**（BACnet 未确认服务枚举从 `i-Am` 开始，**不是** `who-Is=0`；以下编号已对库内归档 Wireshark `BACnetUnconfirmedServiceChoice` 源码核对）：`0`（`0x00`）= i-Am（设备自报响应，正常只对 Who-Is 回应；自发大量 i-Am 可能是伪造设备或地址冲突），`1`（`0x01`）= i-Have，`2`（`0x02`）= unconfirmedCOVNotification，`3`（`0x03`）= unconfirmedEventNotification，`4`（`0x04`）= unconfirmedPrivateTransfer，`5`（`0x05`）= unconfirmedTextMessage，`6`（`0x06`）= timeSynchronization（广播对时），`7`（`0x07`）= who-Has，`8`（`0x08`）= **who-Is（设备发现查询）**，`9`（`0x09`）= utcTimeSynchronization。注意两点：① 确认服务与未确认服务的偏移位置不同（非分段确认服务在 `byte 9`，未确认服务在 `byte 7`）；② who-Is 通常用 BVLC 广播功能码 `0x0b`（Original-Broadcast-NPDU）发送，不是只查 `0x0a` 单播。另 BACnet 也存在确认版 `confirmed-Who-Is`（确认服务码 34），现场罕见，用 TShark 服务名解析一并覆盖。机制详解见库内 [机制与源码拆解-BACnet.md](../机制与源码拆解-BACnet.md)。
- **正常频率基线概念**：
  - **Who-Is / I-Am**：正常网络里 Who-Is 只在 BMS 启动发现、手动刷新设备列表或定时慢速轮询时广播出现（常见几十秒到几小时一次，或少量单播查询）。若某非 BMS IP 每秒发送几十到几百个 Who-Is 广播，或全网 IP 在同一秒内收到同一个源的单播 Who-Is（设备测绘扫描），即为异常。
  - **ReadProperty 轮询**：BMS 主站按点位表定时轮询（如每 5–30 秒一轮，几千点位会产生稳定 QPS）。检测重点是**基线外的新源 IP 开始高 QPS ReadProperty**（单源每秒 > 基线 P99 数倍或 > 100 req/s 初筛）与单帧属性标识异常遍历（连续递增属性号扫描）。
  - **COV（Change of Value）**：订阅 COV 后只有点位值变化超过增量阈值才上报，正常稳态下 COV 流量较低且平滑；COV 频率突然暴涨（传感器故障、总线风暴、伪造大量变位报文）或 `SubscribeCOV` 请求量暴增（耗尽控制器 COV 订阅槽位导致合法 BMS 订阅失败）均为可用性/干扰信号。

## 权限与前提

- 离线分析文件：`tshark` 导出的字段 TSV（`<BACNET_TSV>`）或 libpcap 格式抓包 `<PCAP_FILE>`（全局头魔数 `0xa1b2c3d4` / `0xd4c3b2a1` 及纳秒变体；不支持 pcapng 分片块直接手写解析，pcapng 先用 `tshark -r <IN> -w <OUT_PCAP>` 转经典 pcap）。Suricata 规则离线测试用 `<SURICATA_YAML>` 与 `<PCAP_FILE>` 在隔离环境验证，本卡不执行在线抓包改系统。
- 主站 IP 白名单文件 `<BAS_MASTER_IPS_CSV>`（列 `ip,role,site`）与 ACL 基线规则清单 `<ACL_BASELINE_CSV>`。白名单中典型角色：`bms_workstation`（上位机工作站，少量固定 IP）、`engineering_station`（工程师站，按工单限时放行写类服务）、`bbmd`（广播管理设备 IP，仅承担转发 BVLC 功能，本身正常业务中不应作为业务点位 WriteProperty 来源）。
- 占位符：`<PCAP_FILE>`、`<BACNET_TSV>`、`<BAS_MASTER_IPS_CSV>`、`<ACL_DUMP_FILE>`、`<SURICATA_YAML>`、`<RULE_PATH>`、`<LOG_PATH>`、`<EVENT_ID>`、`<TARGET_IP>`、`<DOMAIN>`。

## 完整命令

### 1. TShark 离线 pcap 字段提取（不触碰网络接口）

```bash
# 读取离线 pcap 中的 BACnet 流量（-r 只读文件；不指定 -i 就不会开网卡抓包）
tshark -r <PCAP_FILE> -Y 'bacnet' -T fields \
  -e frame.number -e frame.time_epoch -e ip.src -e udp.srcport -e ip.dst -e udp.dstport \
  -e bvlc.function -e _ws.col.Info 2>/dev/null > <BACNET_TSV>

# 按确认服务过滤 ReadProperty（bacapp.confirmed_service 为十进制字符串显示值，先用 -V 核对一条样本的值格式）
tshark -r <PCAP_FILE> -Y 'bacapp.confirmed_service == 12' -T fields \
  -e frame.time_epoch -e ip.src -e ip.dst -e bacapp.objectIdentifier -e bacapp.property_identifier 2>/dev/null | head -n 20

# 检查本机 tshark 支持的 bacapp/bvlc 字段名（写卡/部署前核对字段名是否随 Wireshark 版本变化）
tshark -G fields 2>/dev/null | awk -F '\t' '$3 == "bvlc" || $3 == "bacapp" { print $2, $3, $4 }' | head -n 30
```

参数就地说明：`tshark -G fields` 输出制表符分隔的字段元数据表，第 2 列是显示过滤器字段名（如 `bacapp.confirmed_service`），第 3 列是所属协议缩写；过滤 `$3 == "bacapp"` 可列出全部可用属性过滤器名，是避免凭记忆写错过滤器字段名的最稳方式。`_ws.col.Info` 列包含人读文本（如 `ReadProperty`/`Who-Is`/`WriteProperty`），可用作脚本快速交叉核对。

### 2. Python 标准库直接解析经典 libpcap 统计服务与源 IP 频率

下面脚本不依赖第三方库或 tshark，直接解析以太网（含单层 VLAN `0x8100`/`0x88a8`）与 IPv4/UDP 的 pcap 文件（若链路类型非 Ethernet linktype=1，先转格式或用上面的 tshark 导出）：统计 BVLC 功能、APDU 类型、服务码及源 IP 每秒/每分钟峰值频率，并对照 `<BAS_MASTER_IPS_CSV>` 白名单输出违规项。

```bash
python3 - "<PCAP_FILE>" "<BAS_MASTER_IPS_CSV>" <<'PY'
import collections, csv, json, socket, struct, sys

pcap_path, master_csv = sys.argv[1], sys.argv[2]
allowed_masters = set()
with open(master_csv, encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f):
        if r.get("ip"):
            allowed_masters.add(r["ip"].strip())

# 服务码名称表（十进制确认服务码与未确认服务码）
CONF_SVC = {
    5: "SubscribeCOV", 8: "AddListElement", 9: "RemoveListElement",
    10: "CreateObject", 11: "DeleteObject", 12: "ReadProperty", 13: "ReadPropertyConditional",
    14: "ReadPropertyMultiple", 15: "WriteProperty", 16: "WritePropertyMultiple",
    17: "DeviceCommunicationControl", 18: "ConfirmedPrivateTransfer", 20: "ReinitializeDevice"
}
UNCONF_SVC = {
    0: "i-Am", 1: "i-Have", 2: "UnconfirmedCOVNotification", 3: "UnconfirmedEventNotification",
    4: "unconfirmedPrivateTransfer", 5: "unconfirmedTextMessage", 6: "timeSynchronization",
    7: "who-Has", 8: "Who-Is", 9: "utcTimeSynchronization"
}
WRITE_LIKE = {8, 9, 10, 11, 15, 16, 17, 18, 20}
SUBSCRIBE_SVC = {5}

# 链路类型解析偏移（支持 linktype 1 Ethernet 与 linktype 113 Linux SLL v1）
def ipv4_udp_payload(pkt, linktype):
    if linktype == 1:
        if len(pkt) < 14: return None
        off, etype = 14, struct.unpack("!H", pkt[12:14])[0]
        # 处理 802.1Q/802.1ad VLAN 标签
        while etype in (0x8100, 0x88A8, 0x9100) and len(pkt) >= off + 4:
            etype = struct.unpack("!H", pkt[off+2:off+4])[0]
            off += 4
        if etype != 0x0800:
            return None
    elif linktype == 113:
        if len(pkt) < 16: return None
        proto = struct.unpack("!H", pkt[14:16])[0]
        if proto != 0x0800:
            return None
        off = 16
    else:
        return None
    if len(pkt) < off + 20: return None
    ihl = (pkt[off] & 0x0F) * 4
    if pkt[off] >> 4 != 4 or ihl < 20 or len(pkt) < off + ihl + 8: return None
    if pkt[off + 9] != 17: return None  # 仅 UDP
    u = off + ihl
    sport, dport = struct.unpack("!HH", pkt[u:u+4])
    if sport != 47808 and dport != 47808:
        return None
    src_ip = socket.inet_ntoa(pkt[off+12:off+16])
    dst_ip = socket.inet_ntoa(pkt[off+16:off+20])
    return src_ip, sport, dst_ip, dport, pkt[u+8:]

bvlc_cnt = collections.Counter()
svc_cnt = collections.Counter()
by_src_type = collections.Counter()
per_src_sec_pkts = collections.Counter()   # (src, second_epoch) -> pkts（用于高频峰值粗算）
unauth_writes, unauth_cov, whois_flood_sources = [], [], []
total_bacnet = 0

raw = open(pcap_path, "rb").read()
if len(raw) < 24:
    sys.exit("pcap 文件过短，不是有效的经典 libpcap 文件（若输入是 .pcapng 请先用 tshark 转换）")
magic_bytes = raw[:4]
if magic_bytes in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
    endian = "<"
elif magic_bytes in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
    endian = ">"
else:
    sys.exit("未识别的 pcap 魔数（可能为 pcapng 格式 0x0a0d0d0a，请用 tshark 转经典 pcap）")
linktype = struct.unpack(endian + "I", raw[20:24])[0]
pos = 24
while pos + 16 <= len(raw):
    ts_sec, ts_frac, incl, orig = struct.unpack(endian + "IIII", raw[pos:pos+16])
    pos += 16
    pkt = raw[pos:pos+incl]
    pos += incl
    r = ipv4_udp_payload(pkt, linktype)
    if not r:
        continue
    src, sport, dst, dport, b = r
    if len(b) < 8 or b[0] != 0x81:
        continue
    total_bacnet += 1
    bvlc_fn = b[1]
    bvlc_cnt[hex(bvlc_fn)] += 1
    per_src_sec_pkts[(src, ts_sec)] += 1

    # 处理非路由 Original-Unicast/Broadcast-NPDU（control=0x00）；其他带路由的 NPDU 标 routing_pdu 计数后跳过精确服务偏移
    ctrl = b[5]
    if ctrl != 0x00:
        svc_cnt["npdu_with_routing_or_control_fields"] += 1
        continue
    apdu0 = b[6]
    pdu_type = apdu0 >> 4
    if pdu_type == 0 and (apdu0 & 0x04) == 0 and len(b) >= 10:
        # 非分段 Confirmed-Request：服务选择码在 APDU 第 3 字节（绝对偏移 6+3=9）
        sc = b[9]
        name = CONF_SVC.get(sc, f"ConfSvc_{sc}")
        svc_cnt[name] += 1
        by_src_type[(src, name)] += 1
        if sc in WRITE_LIKE and src not in allowed_masters:
            unauth_writes.append({"ts": ts_sec, "src_ip": src, "dst_ip": dst, "service": name, "service_id": sc})
        if sc in SUBSCRIBE_SVC and src not in allowed_masters:
            unauth_cov.append({"ts": ts_sec, "src_ip": src, "dst_ip": dst, "service": name})
    elif pdu_type == 1 and len(b) >= 8:
        sc = b[7]
        name = UNCONF_SVC.get(sc, f"UnconfSvc_{sc}")
        svc_cnt[name] += 1
        by_src_type[(src, name)] += 1
    else:
        svc_cnt["other_or_segmented_apdu"] += 1

# 高频源每秒包数峰值（>=100 包/秒的源，纯被动观测，不代表一定攻击，需对照是否大 BMS 主站）
high_pps = [{"src_ip": s, "pkts_in_1s": n} for (s, sec), n in per_src_sec_pkts.items() if n >= 100]
high_pps.sort(key=lambda d: -d["pkts_in_1s"])

# Who-Is 单源高频统计
whois_sources = collections.Counter({s: n for (s, nm), n in by_src_type.items() if nm == "Who-Is"})
whois_top = [{"src_ip": s, "whois_total": n} for s, n in whois_sources.most_common(10) if n >= 20]

print(json.dumps({
    "pcap_linktype": linktype,
    "total_bacnet_ip_packets": total_bacnet,
    "bvlc_function_counts": dict(bvlc_cnt),
    "apdu_service_top": svc_cnt.most_common(25),
    "unauth_write_like_requests_count": len(unauth_writes),
    "unauth_write_like_samples": unauth_writes[:30],
    "unauth_subscribe_cov_count": len(unauth_cov),
    "unauth_subscribe_cov_samples": unauth_cov[:15],
    "sources_over_100pps_peak": high_pps[:15],
    "frequent_who_is_sources": whois_top,
    "allowed_masters_count": len(allowed_masters)
}, ensure_ascii=False, indent=2))
PY
```

参数就地说明：
- 脚本只处理 NPDU `control == 0x00` 的非路由直连帧；`control != 0` 的包计入 `npdu_with_routing_or_control_fields` 而不硬套偏移——所以**跨 BBMD 转发或带源地址字段的流量较多时，务必用上面 TShark 导出的字段补算路由帧内的服务码**（TShark 协议解析器能正确处理 NPDU 地址字段偏移），不要只看纯 Python 脚本的服务分布。
- `ts_sec` 输出的是 pcap 原始 Unix 秒整数（便于稳定聚合，前端报告转成可读时间时按本地时区格式化并注明时区）。
- 未确认服务码字典 `UNCONF_SVC` 已按库内归档 Wireshark 解析器 `BACnetUnconfirmedServiceChoice` 核对（`i-Am=0`、`timeSynchronization=6`、`who-Is=8`）；脚本中 `frequent_who_is_sources` 统计键名 `"Who-Is"` 与该字典值精确一致，且广播 Who-Is（BVLC `0x0b`）也会进入 `pdu_type == 1` 分支被计入（脚本不限制 `bvlc_fn == 0x0a`，只要求 `ctrl == 0x00`）。

### 3. Suricata 规则方向（UDP 47808 载荷绝对偏移，草稿未 `suricata -T` 验证）

说明：以下规则用 `alert udp` 并在 `suricata.yaml` 中预先定义地址组 `$BAS_CONTROLLER_NET`（楼控控制器网段）与 `$BAS_MASTER_IPS`（授权 BMS 主站 IP 列表，例如 `[192.0.2.10,192.0.2.11]`；规则若写自定义变量名，必须在 Suricata 配置文件 `vars.address-groups` 中定义，否则 `suricata -T` 报 unknown variable 错误！）。`byte_test` 均写 `absolute`（相对 UDP 载荷第 0 字节绝对位置），不受 content 游标位置影响。

```rules
# 1) 非白名单源对楼控控制器发送非分段单播 WriteProperty (service 15 = 0x0f)
# 绝对偏移：0..1 = 81 0a (BVLC Original-Unicast-NPDU)，4 = NPDU version 01，5 = NPDU control 00（无路由字段），6 = APDU 首字节 00（非分段确认请求），9 = service choice 15
alert udp !$BAS_MASTER_IPS any -> $BAS_CONTROLLER_NET 47808 (msg:"CSKF BAS WriteProperty from non-whitelist master (draft)"; flow:to_server; content:"|81 0a|"; offset:0; depth:2; byte_test:1,=,1,4,absolute; byte_test:1,=,0,5,absolute; byte_test:1,=,0,6,absolute; byte_test:1,=,15,9,absolute; classtype:policy-violation; sid:10951021; rev:1;)

# 2) 非白名单源发送 WritePropertyMultiple (service 16)
alert udp !$BAS_MASTER_IPS any -> $BAS_CONTROLLER_NET 47808 (msg:"CSKF BAS WritePropertyMultiple from non-whitelist master (draft)"; flow:to_server; content:"|81 0a|"; offset:0; depth:2; byte_test:1,=,1,4,absolute; byte_test:1,=,0,5,absolute; byte_test:1,=,0,6,absolute; byte_test:1,=,16,9,absolute; classtype:policy-violation; sid:10951022; rev:1;)

# 3) 非白名单源发送 DeviceCommunicationControl (17) 或 ReinitializeDevice (20)（两条独立规则，避免同规则内 OR 混淆）
alert udp !$BAS_MASTER_IPS any -> $BAS_CONTROLLER_NET 47808 (msg:"CSKF BAS DeviceCommunicationControl from non-whitelist master (draft)"; flow:to_server; content:"|81 0a|"; offset:0; depth:2; byte_test:1,=,1,4,absolute; byte_test:1,=,0,5,absolute; byte_test:1,=,0,6,absolute; byte_test:1,=,17,9,absolute; classtype:policy-violation; sid:10951023; rev:1;)

alert udp !$BAS_MASTER_IPS any -> $BAS_CONTROLLER_NET 47808 (msg:"CSKF BAS ReinitializeDevice from non-whitelist master (draft)"; flow:to_server; content:"|81 0a|"; offset:0; depth:2; byte_test:1,=,1,4,absolute; byte_test:1,=,0,5,absolute; byte_test:1,=,0,6,absolute; byte_test:1,=,20,9,absolute; classtype:policy-violation; sid:10951024; rev:1;)

# 4) 非白名单源发起 SubscribeCOV (service 5)：监控异常 COV 订阅占用
alert udp !$BAS_MASTER_IPS any -> $BAS_CONTROLLER_NET 47808 (msg:"CSKF BAS SubscribeCOV from non-whitelist source (draft)"; flow:to_server; content:"|81 0a|"; offset:0; depth:2; byte_test:1,=,1,4,absolute; byte_test:1,=,0,5,absolute; byte_test:1,=,0,6,absolute; byte_test:1,=,5,9,absolute; classtype:policy-violation; sid:10951025; rev:1;)

# 5) 非白名单源发送单播 Who-Is（未确认服务码 8 = 0x08，PDU 首字节 0x10）
alert udp !$BAS_MASTER_IPS any -> $BAS_CONTROLLER_NET 47808 (msg:"CSKF BAS unicast Who-Is from non-whitelist source (draft)"; flow:to_server; content:"|81 0a|"; offset:0; depth:2; byte_test:1,=,1,4,absolute; byte_test:1,=,0,5,absolute; byte_test:1,=,0x10,6,absolute; byte_test:1,=,8,7,absolute; classtype:policy-violation; sid:10951026; rev:1;)

# 6) 非白名单源发送广播 Who-Is（BVLC 0x0b Original-Broadcast-NPDU，未确认服务码 8）
# 目的 IP 写 any 以覆盖子网广播地址（如 <SUBNET_BROADCAST_IP> 或 255.255.255.255），再在 SIEM 按 dest_ip 过滤所属楼控网段
alert udp !$BAS_MASTER_IPS any -> any 47808 (msg:"CSKF BAS broadcast Who-Is from non-whitelist source (draft)"; flow:to_server; content:"|81 0b|"; offset:0; depth:2; byte_test:1,=,1,4,absolute; byte_test:1,=,0,5,absolute; byte_test:1,=,0x10,6,absolute; byte_test:1,=,8,7,absolute; classtype:policy-violation; sid:10951027; rev:1;)
```

部署校验命令（只在授权隔离环境对离线 pcap 验证，本卡未执行）：

```bash
suricata -T -c <SURICATA_YAML> -S <RULE_PATH> 2>&1 | tail -n 30
suricata -r <PCAP_FILE> -S <RULE_PATH> -l <SURICATA_TEST_LOG_DIR> 2>&1 | tail -n 20
python3 -c 'import json,sys; [print(e.get("alert",{}).get("signature_id"), e.get("src_ip"), e.get("dest_ip")) for l in open(sys.argv[1]) if (e:=json.loads(l)).get("event_type")=="alert"]' <SURICATA_TEST_LOG_DIR>/eve.json | head -n 30
```

### 4. 分区 VLAN/ACL 基线核查（Linux 边界只读命令与 ACL 文本核对脚本）

```bash
# Linux 边界网关/跳板机只读列出 nftables 或 iptables 规则集（不修改任何规则；需要 root 权限）
nft list ruleset 2>&1 | head -n 200
iptables -S 2>&1 | head -n 100
ip -brief addr 2>&1
```

ACL 基线预期逻辑（按 IEC 62443 区域与管道思想定制 `<ACL_BASELINE_CSV>` 对照）：

| 检查项 | 期望基线 | 不符合时的风险 |
| --- | --- | --- |
| 办公网/访客网 → 楼控 VLAN（UDP 47808） | **拒绝**（`deny`），且无直通路由或仅经堡垒机白名单转发 | 办公网终端被入侵后可直接对楼控控制器发 ReadProperty 测绘或 WriteProperty |
| 楼控 VLAN → 办公网主动 TCP 外联 | 默认拒绝或仅放行特定只读集成接口（如历史数据库网关固定端口），避免楼控网双向任意互通 | 控制器被利用作横向跳板（BACnet/IP 设备自身常有老旧 Linux/Web 服务） |
| 允许访问 UDP 47808 的源 IP | 仅白名单 BMS 主站、授权网关/BBMD 与堡垒机；禁止 `any`/`0.0.0.0/0` 源 | 任意接入楼控交换机的笔记本可直接读写点位 |
| 控制器 Web/Telnet/SSH 管理口 | 默认关闭 Telnet/HTTP 明文（如硬件固件只支持明文则限制仅堡垒机源 IP 可达），关 SNMP public/private 默认团体字（若设备支持配置） | 默认口令或明文管理协议被嗅探/弱口令进入 |
| BBMD 外部设备注册（Foreign Device Table） | 如启用 BBMD，限制允许的外部设备注册来源网段（不支持来源 ACL 的 BBMD 在网络 ACL 层限制 `Register-Foreign-Device` 源 IP） | 外部主机通过 BBMD 注册把广播流量跨网段注入楼控（BVLC 广播放大与伪造广播源） |

ACL 文本核对脚本（对 Cisco/Huawei/通用文本 ACL 导出简单筛含 `47808`/`bacnet` 的 allow/permit 行并打印上下文，检查是否 `permit any`）：

```bash
# 只读扫描网络设备配置导出文本中涉及 47808/BACnet 的规则行（不登录网络设备）
grep -nEi '47808|0xBAC0|bacnet' <ACL_DUMP_FILE> 2>/dev/null | head -n 80

python3 - "<ACL_DUMP_FILE>" <<'PY'
import sys
lines = open(sys.argv[1], encoding="utf-8", errors="replace").read().splitlines()
suspect, ok_hits = [], []
for i, l in enumerate(lines, 1):
    ll = l.lower()
    if "47808" not in ll and "bacnet" not in ll:
        continue
    if ("permit" in ll or "allow" in ll or "action pass" in ll) and ("any any" in ll or "from any to any" in ll):
        suspect.append({"line_no": i, "line": l.strip()})
    else:
        ok_hits.append(i)
print({"bacnet_acl_lines_total": len(suspect) + len(ok_hits),
       "permissive_any_to_any_candidates": suspect,
       "reviewed_scoped_line_numbers": ok_hits[:40]})
PY
```

## 预期输出或字段样例

纯 Python pcap 统计合成 JSON（合成值）：

```json
{
  "pcap_linktype": 1,
  "total_bacnet_ip_packets": 96420,
  "bvlc_function_counts": {"0xa": 78120, "0xb": 16200, "0x4": 2100},
  "apdu_service_top": [["ReadProperty", 51000], ["I-Am", 7100], ["Who-Is", 6900], ["WriteProperty", 8400], ["SubscribeCOV", 3200], ["ReinitializeDevice", 4]],
  "unauth_write_like_requests_count": 3,
  "unauth_write_like_samples": [{"ts": 1798131201, "src_ip": "198.51.100.77", "dst_ip": "192.0.2.55", "service": "WriteProperty", "service_id": 15}, {"ts": 1798131205, "src_ip": "192.0.2.99", "dst_ip": "192.0.2.56", "service": "ReinitializeDevice", "service_id": 20}],
  "unauth_subscribe_cov_count": 12,
  "unauth_subscribe_cov_samples": [{"ts": 1798131100, "src_ip": "192.0.2.99", "dst_ip": "192.0.2.55", "service": "SubscribeCOV"}],
  "sources_over_100pps_peak": [{"src_ip": "198.51.100.77", "pkts_in_1s": 620}],
  "frequent_who_is_sources": [{"src_ip": "198.51.100.77", "whois_total": 1840}],
  "allowed_masters_count": 6
}
```

解读样例：`198.51.100.77`（文档测试网段地址作合成示例）不在 `allowed_masters` 内，既发了大量 `Who-Is`（1840 次）、峰值 620 pps，又对控制器发了 `WriteProperty`（15）——典型的「先发现测绘、后写入点位」蓝队告警链；`192.0.2.99` 非白名单源还发了 `ReinitializeDevice`（20，设备重启指令）和 `SubscribeCOV`（非主站大量订阅会抢占控制器 COV 槽位）。样例中 `Who-Is` 6900 对比 `I-Am` 7100 若出现在广播域内属常见（一个 Who-Is 被多台设备应答 I-Am），但单播高频 Who-Is 且源是非主站 IP 就要查终端进程。

ACL 核对脚本合成输出：

```json
{
  "bacnet_acl_lines_total": 6,
  "permissive_any_to_any_candidates": [{"line_no": 42, "line": "permit udp any any eq 47808"}],
  "reviewed_scoped_line_numbers": [18, 19, 20, 21, 22]
}
```

## 失败或空结果判据

- **纯 Python 脚本 `total_bacnet_ip_packets` 为 0 或大量报错**：
  - ① 抓包端口不是默认 `47808`（某些楼控 UDP 隧道/自定义 BACnet 广播管理使用自定义端口，脚本里硬编码 `sport != 47808 and dport != 47808` 会全部跳过；先用 `tshark -r <PCAP_FILE> -q -z conv,udp` 查看实际 UDP 端口分布再改端口常量）；
  - ② 文件是 pcapng 格式（脚本开头检查魔数直接退出并提示转经典 pcap，这是保护性退出不是解析崩溃）；
  - ③ 链路类型 `linktype` 既不是 `1` 也不是 `113`（例如光纤镜像 VLAN 特殊封装或 `linktype 276` SLL2），脚本 `ipv4_udp_payload` 返回 None——用 `tshark -r` 方式导出 TSV 再分析，不强行猜 SLL2 偏移。
- **Suricata 规则在测试 pcap 中命中数为 0，但 pcap 明明有 WriteProperty**：
  1. 跨网段路由帧（NPDU `control` 含 `0x20` 目的地址字段，BVLC 功能为 `0x04` Forwarded-NPDU 或 `0x0a` 但 NPDU control `0x20`）→ 本批偏移规则显式要求 byte 5 = `0x00`，**设计上就不匹配带路由字段的帧**。补法：TShark 离线提取服务码为主，或专门写 NPDU 路由头长度的动态偏移规则（用 `byte_jump` 解析 DLEN 后再定位 APDU，复杂度更高，必须在 pcap 上反复验证）。
  2. 请求是**分段报文**（byte 6 非 `0x00` 而是 `0x04` SEG 标志位，后续多字节序列号/窗口号字段使 service choice 不在 byte 9）→ 本批规则跳过；BACnet 分段写大块列表/属性时属正常协议行为，需要靠 TShark 解析器覆盖。
  3. `suricata.yaml` 里 `$BAS_MASTER_IPS` 或 `$BAS_CONTROLLER_NET` 未定义 → `suricata -T` 阶段就报错退出，不产生运行结果；或把 `$BAS_MASTER_IPS` 写成单个 IP 后却把所有主站都排除了——先用一个不受变量排除的测试 SID 验证偏移匹配，再加上源 IP 排除。
- **未授权 WriteProperty 告警但确实是楼控合法操作**：① BMS 冗余备机/灾备服务器的 IP 漏加进 `$BAS_MASTER_IPS`；② 调试工程师临时用便携笔记本做维护（维保制度要求经堡垒机或登记白名单临时放行，告警中应记录工单号）；③ BACnet 网关（Modbus 转 BACnet 网关）自身 IP 是网关设备地址，不是人操作的工作站 IP——把「协议代理网关 IP」纳入独立的网关白名单角色 `protocol_gateway` 分开审计（网关转换流量异常也应该被看到，但基线源 IP 身份标签不同）。

## 对应事件与日志字段

| 数据源与路径占位符 | 事件 ID / 类型 | 关键字段 | 判读要点 |
| --- | --- | --- | --- |
| Suricata EVE JSON `<LOG_PATH>`（`eve.json`） | `event_type="alert"` 时 `<EVENT_ID>` = `alert.signature_id`（如 `10951021`）；`event_type="flow"` 为流汇总 | `timestamp`、`src_ip`、`src_port`、`dest_ip`、`dest_port`、`proto`（`UDP`）、`alert.signature_id`、`alert.severity`、`flow.packets_toserver`、`flow.bytes_toserver`、`flow.bytes_toclient` | Suricata 对 UDP 单包 `alert` 即时产生（UDP 无三次握手，`flow:to_server` 在 Suricata 中匹配从源到目的方向的数据包，正常适用；UDP flow timeout 控制会话结束与 `flow` 记录输出） |
| Zeek `conn.log` `<LOG_PATH>` | Zeek `conn` 记录（`<EVENT_ID>` 为 SIEM 映射占位 `<EVENT_ID>`） | `uid`、`id.orig_h`、`id.resp_h`、`id.resp_p`（47808）、`proto`（`udp`）、`service`（`bacnet` 若 Zeek 识别该协议）、`duration`、`orig_pkts`、`orig_bytes`、`resp_pkts`、`resp_bytes`、`conn_state` | Zeek `orig_pkts`/`resp_pkts` 比例与包量可辅助识别单向只写不回或海量广播，但不能直接解析 BACnet 服务码（除非启用对应 Zeek BACnet 分析包） |
| 楼控控制器/BMS 应用审计 `<LOG_PATH>`（BMS 数据库审计表导出/syslog） | 厂商操作审计码 `<EVENT_ID>`（如 `SET_POINT_WRITE`、`LOGIN_FAIL`、`ALARM_ACK`、`SCHEDULE_EDIT`） | `timestamp`（控制器时间与 BMS 服务器时间都要）、`operator_user`（BMS 登录用户）、`source_ip`（工作站 IP）、`object_id`/`point_name`（点位标识）、`property_id`（如 Present_Value 属性 85 等，具体属性编号按 BACnet 表核对，不写未核对编号进硬规则）、`old_value`/`new_value`（数值点可记数值区间摘要，文本/排程记哈希或脱敏摘要）、`result` | BMS 审计里的「谁在应用界面改了什么设定值」比网络 APDU 更能定位责任人；若网络有写 APDU 但 BMS 应用审计无记录，说明绕过 BMS 直接对控制器发包（高价值异常判据） |
| 边界防火墙/ACL 日志 `<LOG_PATH>`（nftables log / syslog / 交换机 syslog） | Linux `NFLOG`/`LOG` 报文记录（`<EVENT_ID>` 映射 syslog 标识）或设备 ACL 命中日志码 `<EVENT_ID>` | `SRC`、`DST`、`SPT`、`DPT`（47808）、`PROTO`（`17` UDP）、`IN`/`OUT` 接口（对应 VLAN 接口名如 `vlan100`/`br-lan`） | 采样限流开启的 ACL 日志只代表命中采样比例，不能用计数精确等于实际包数；用 `limit rate` 防止正常 BMS 流量打爆防火墙日志盘 |

Sigma 规则方向（楼控非白名单源写类功能——适用于已把离线脚本或 TShark 字段接入 SIEM 的归一化表）：

```yaml
title: BACnet write or control service from non-authorized master IP
status: experimental
logsource:
  product: custom
  service: bacnet_audit
detection:
  sel_write_svc:
    bacnet_service_id:
      - 8
      - 9
      - 10
      - 11
      - 15
      - 16
      - 17
      - 18
      - 20
  sel_non_master:
    src_ip:
      - '192.0.2.10'      # 占位示例，正式部署改为 field allowlist 条件而非硬编码列表
      - '192.0.2.11'
  condition: sel_write_svc and not sel_non_master
fields:
  - timestamp
  - src_ip
  - dest_ip
  - bacnet_service_name
  - bacnet_service_id
falsepositives:
  - 工程师站临时维护（须通过工单时间窗放行而非永久改规则列表）
  - BACnet 协议网关转发流量（网关源 IP 加入 protocol_gateway 白名单角色但单独保留网关侧源审计）
level: high
```

误报与调优：

1. 上面 `sel_non_master` 仅为说明「黑名单之外」逻辑的占位写法——在 Sigma 生产部署里，**不要把主站 IP 直接硬编码在规则 YAML 里维护**（主站增减容易忘改规则），优先在 SIEM 用查找表/白名单表（allowlist lookup）或资产标签字段（如 `is_approved_bas_master: false`）过滤。
2. **正常 BMS 写操作**只由少数固定 `src_ip` 在规律时间产生；非白名单写类规则先跑 `audit`（仅记录不阻断）2–4 周收集全部误报源 IP，把合法的网关、冗余主站、楼宇集成平台（如 IBMS/安防联动平台）IP 梳理成角色分组后，再对完全陌生的源升级告警级别。

## 来源与许可

- ASHRAE Standard 135 *BACnet — A Data Communication Protocol for Building Automation and Control Networks*（BACnet/IP Annex J BVLC、NPDU control 字段、Confirmed/Unconfirmed Service Choice 枚举，ASHRAE 官方页面 <https://www.ashrae.org/technical-resources/bookstore/bacnet>；标准受 ASHRAE 版权保护，本页仅作防守协议字段说明，不复制标准表格全文，具体枚举值与 Wireshark 公开 dissector 交叉核对）。版本与修订增补写卡时核对现场采用版本，取得时间 2026-12-24。
- Wireshark / TShark 官方文档（Display Filter Reference `bacnet`/`bacapp` 字段、`tshark(1)` `-r`/`-Y`/`-T fields`/`-G fields` 参数；<https://www.wireshark.org/docs/dfref/> 与 <https://tshark.org/docs/>，Wireshark 文档 GPL 许可条款；命令语法核对自公开手册与库内实测命令卡，本卡未运行 tshark）。取得时间 2026-12-24。
- Suricata 规则关键字文档（`byte_test`、`content`、`absolute`/`relative` 偏移与 `vars.address-groups` 自定义地址组配置；<https://docs.suricata.io/>，Suricata 文档许可条款）。本批规则 SID `10951021`–`10951027` 为本地测试段建议值，部署前确认与现场规则库 SID 不冲突。服务码枚举已对照库内归档 Wireshark 源码 `楼宇自控/上游原文/wireshark/epan/dissectors/packet-bacapp.c`（`BACnetConfirmedServiceChoice`/`BACnetUnconfirmedServiceChoice`）与 `packet-bvlc.c`（BVLC 功能码）核对，Wireshark 源码 GPL-2.0-or-later 许可（本卡只引用枚举数值与名称事实，不复制 C 代码）。取得时间 2026-12-24。
- NIST SP 800-82 Rev.3 *Guide to Operational Technology (OT) Security*（<https://csrc.nist.gov/pubs/sp/800/82/r3/final>，2023-09，NIST 公共领域条款，取得时间 2026-12-24）。
- ISA/IEC 62443 工业自动化和控制系统安全标准框架：IEC 62443-3-2（Zones and conduits 区域与管道划分及风险评估）与 IEC 62443-3-3（System security requirements and security levels，SR 1–SR 7 系统要求族）；官方信息 <https://www.iec.ch/> 与 <https://www.isa.org/>（IEC/ISA 标准版权遵循其许可条款，本页仅作框架映射说明，不复制标准条款原文，具体条款编号在正式合规映射中核对标准文本）。取得时间 2026-12-24。
- GB/T 22239-2019《信息安全技术 网络安全等级保护基本要求》工业控制系统安全扩展要求（控制网络分区隔离、通信传输与访问控制、安全审计等要求方向；国家标准官方公开渠道 <https://openstd.samr.gov.cn/>，版权遵循发布机构规定；具体条款编号写卡时核对标准原文）。取得时间 2026-12-24。
- Linux `nft(8)`（nftables）与 `iptables(8)` man pages（<https://netfilter.org/> 文档，Netfilter 文档许可条款）；Python 3 `struct`/`socket` 标准库文档（<https://docs.python.org/3/>，PSF 许可）。
- 库内关联：[BACnet 设备与对象发现命令卡](../../../网络流量/IoT与OT安全/工控协议命令卡/BACnet.md)、[OT 检测命令卡](../../../网络流量/IoT与OT安全/工控协议命令卡/OT检测.md)、[OT 与 IoT 协议检测防守卡](../../../网络流量/防守检查命令卡/OT与IoT协议检测.md)、[IEC 62443 条款表](../../../安全治理与合规/OT标准基线/IEC62443条款表.md)、[800-82 与 Purdue](../../../安全治理与合规/OT标准基线/800-82与Purdue.md)、[水务与楼宇边界](../../../网络流量/IoT与OT安全/行业场景/水务与楼宇边界.md)。
- 许可与适用条件：本页自写正文、Python 脚本、Suricata 规则草案与 Sigma 草案采用 MIT，见 [本项目自写片段](../../../参考资料/来源说明/本项目自写片段.md)；标准与文档按原许可。适用条件：仅对自有或授权楼控网络的镜像流量/离线抓包与配置导出做防守分析；未向任何 BACnet 设备发送写属性、COV 订阅或重启指令，未执行 nmap 扫描或 suricata/tshark 引擎验证。

## 证据状态

证据状态：文档核对

- BACnet/IP 确认服务码（5/12/15/16/17/20）与未确认服务码（`i-Am=0`、`timeSynchronization=6`、`who-Is=8`）及 BVLC 功能码（`0x0a`/`0x0b`/`0x05`）已直接对照库内归档 Wireshark `packet-bacapp.c`/`packet-bvlc.c` 核对；未在真实 BACnet 控制器或隔离仿真器上重放验证 Suricata 规则（SID 10951021–10951027 为草案）。
- 库内 [BACnet 命令卡](../../../网络流量/IoT与OT安全/工控协议命令卡/BACnet.md) 已记录 `nmap bacnet-info` 与 `tshark` 字段 `bvlc.function`/`bacapp.confirmed_service`/`bacapp.property_identifier` 在仿真环境中的实测用法（原卡证据状态为靶场实测），但本卡新增脚本与 Suricata 偏移规则本身未实测，故整体标 `文档核对`。
