# WIPS 与接入点日志核对

适用系统与版本：企业 AP/无线控制器与 WIDS/WIPS 平台（厂商 syslog/SNMP/北向 API 日志，字段按厂商手册核对）、Linux OpenWrt/Debian `hostapd` 2.x + `syslog-ng`/`rsyslog` + FreeRADIUS 3.x（`radiusd`）、Linux `systemd`/`journalctl`、NTP 客户端 `chronyc`（chrony 4.x）/`timedatectl`、SIEM 通用 JSON/CEF/LEEF 接入 ｜ 权限与前提：具有只读日志查询权限（`journalctl` 需 `systemd-journal`/`adm` 组或 sudo）、AP 管理面只读导出权限、`chronyc` 普通用户查询权限（`tracking`/`sources` 默认只读可用）；不修改日志级别、不重启 AP 或 syslog 服务、不触发 WIPS containment；占位符 `<>` ｜ 完整命令：`journalctl -u hostapd --since ... --no-pager`、`grep`/`jq` 解析 AP 与 WIDS 事件、`freeradius -C`（仅配置语法检查）或检查 `<RADIUS_CONF>` 与 `radius.log`、`grep -R` 核对 `rsyslog.conf` 转发配置、`timedatectl show` 与 `chronyc tracking`/`chronyc sources` 检查时间同步、Python 脚本计算多源时间偏差与关键字段完整性 ｜ 预期输出或字段样例：AP 上线/掉线、STA 认证成功/失败/断开（含 BSSID、STA MAC、reason code、信道、RSSI）、WIPS 告警字段（`event_id`/`alarm_type`、`bssid`/`rogue_bssid`、`sensor_ap`、`channel`、`rssi`、`severity`、`action`）、NTP `Reference ID`、`Last offset`、`RMS offset`（毫秒级或微秒级数值）、RADIUS `Acct-Status-Type`/`Calling-Station-Id`/`NAS-IP-Address` ｜ 失败或空结果判据：AP 本地时钟漂移或未同步导致与抓包/SIEM 时间错位超过窗口容差、syslog UDP 丢包或未配置 `logger_syslog`、WIPS 只上报聚合告警丢失原始帧统计、厂商 `<EVENT_ID>` 映射表缺失、`journalctl` 无权限或 journal 未持久化（`/var/log/journal` 不存在时重启丢日志）；空结果须先验证采集链路与基线测试心跳 ｜ 对应事件与日志字段：AP 日志字段 `timestamp`/`timezone`、`ap_name`/`ap_mac`/`ap_ip`、`site`/`floor`/`building`/`ap_location`、`event_type`、`<EVENT_ID>`（厂商特定，写卡时核对）、`sta_mac`/`client_mac`、`bssid`、`ssid`、`channel`、`rssi`/`snr`、`reason_code`；WIPS 告警字段 `alarm_id`/`event_type`、`category`、`rogue_bssid`/`attacker_mac`、`victim_mac`/`target_mac`、`detecting_ap`/`sensor_mac`、`channel`、`rssi`、`first_seen`/`last_seen`、`status`/`action`（`detect`/`alert`/`contain`）、`location_x`/`location_y` 或经纬度；SNMP Trap OID 为 `<VENDOR_TRAP_OID>`（厂商私有 MIB，写卡时核对） ｜ 来源与许可：RFC 3164/5424（Syslog）、RFC 2855/2866/2869（RADIUS Accounting 与属性）、RFC 5905（NTP）、`hostapd.conf` 上游配置说明、FreeRADIUS 3.x 文档、`chronyc(1)` 与 `timedatectl(1)` 手册（2026-12-24 取得与核对）；本卡补写 MIT，上游手册与工具按各自许可 ｜ 证据状态：文档核对

本卡聚焦 WIPS 与 AP 的日志「收得到、字段全、时间准、位置可定位、告警不滥发」。不把厂商私有 syslog 事件编号当成通用标准：卡中 `<EVENT_ID>`、`<VENDOR_TRAP_OID>` 均须按现场 AP/控制器型号与固件版本的 Syslog/MIB Reference 映射表填写。

## 适用系统与版本

- `hostapd` 2.x：通过配置项 `logger_syslog`（`-1` 禁用、`0` 或正整数启用 syslog 守护进程日志；取值说明见 `hostapd.conf`）、`logger_syslog_level`（0 verbose debug 至 4 error，常用 `2` 即 notice 或 `1` info 使认证/断开事件可见）发送日志，syslog tag 常为 `hostapd`。OpenWrt 使用 `logd`/`ubus` 与 syslog 转发，字段外壳与 Debian `rsyslog` 不同。
- 企业 AP / WLAN 控制器：本地 Web UI 日志导出、北向 syslog（RFC 3164 或 RFC 5424 格式，结构化数据 SD-ID 若采用则字段规范更稳定）、CEF（`CEF:0|Vendor|Product|Version|EventID|Name|Severity|...` 扩展字段键值对）或 LEEF/JSON；厂商专有 `<EVENT_ID>` 按固件手册核对。
- FreeRADIUS 3.x：默认认证与记账日志位于 `/var/log/freeradius/`（部分发行版为 `/var/log/radius/`）下的 `radius.log`（认证结果文本）与 `radacct/<NAS_IP>/detail-*`（详细记账属性文件）；路径以 `radiusd.conf` 中 `logdir` 为准。
- 时间同步：`chronyc`（chrony 4.x）或 `timedatectl`（systemd-timesyncd）；`chronyc tracking` 输出键名含 `Reference ID`、`Stratum`、`Ref time (UTC)`、`System time`、`Last offset`、`RMS offset`、`Skew`。

## 权限与前提

- 命令中的所有 `<...>` 占位符执行前必须整体替换为实际路径或值（不要把未替换的 `<FOO>` 原样交给 Bash，否则 `<` 会被当作输入重定向符号）。
- 只读查询：不在检查过程中修改 AP 配置、重启 `rsyslog`/`hostapd`、修改 NTP 服务器或执行 WIPS 反制（containment/deauth 动作）。如需验证告警端到端到达，在隔离靶场时间窗内使用测试终端与授权信号源，并提前登记时间窗（见 [异常接入](异常接入.md) 与 [解除认证与注入](解除认证与注入.md)）。
- 占位符：`<LOG_PATH>`（AP/WIPS/syslog 服务器日志文件或归档目录）、`<HOSTAPD_CONF>`、`<RADIUS_LOG_DIR>`、`<SYSLOG_CONF>`、`<NTP_SERVER_IP>`（授权 NTP 源，示例用 `<NTP_SERVER_IP>` 不写真实公网地址）、`<SITE>`、`<START_TIME>`、`<END_TIME>`、`<EVENT_ID>`、`<VENDOR_TRAP_OID>`。
- 定位字段依赖 AP 台账准确录入 `ap_name ↔ building/floor/room/map_x/map_y`（或经纬度）；若 WIPS 定位仅依赖 RSSI 三边测量，需保证用于定位的监听传感器坐标已校准且数量足够（同一区域通常至少 3 个不同位置的传感器接收同一发射源信号）。

## 完整命令

1. `hostapd` 配置与本地日志核对：

```bash
# 核对 hostapd 日志输出与 PMF/802.1X 基本配置（只读）
grep -E "^(logger_syslog|logger_syslog_level|logger_stdout|interface|ssid|auth_algs|wpa|wpa_key_mgmt|ieee80211w|ctrl_interface)" <HOSTAPD_CONF>

# 按时间窗拉取 hostapd 日志（若无独立 hostapd.service 单元则查 NetworkManager 或系统 syslog）
journalctl --since "<START_TIME>" --until "<END_TIME>" --no-pager |
  grep -E "hostapd|dnsmasq|kernel:.*wlan" | head -n 200

# 在导出的 AP/WIPS 日志文件中核对常见事件（关联、断开、失败、WIDS 类别）
grep -Ei "associated|reassociated|disassociated|deauthenticated|handshake|WIDS|rogue|spoof|alarm|attack" <LOG_PATH> |
  head -n 150
```

2. rsyslog 转发与落盘完整性（syslog 服务器侧或 AP 侧只读核对）：

```bash
# 查看 rsyslog 是否配置远程转发（TCP @@host:port 或 UDP @host:port），及本机接收配置
grep -RInE "^[[:space:]]*[^#].*(@@|@)[0-9A-Za-z._:-]+" /etc/rsyslog.conf /etc/rsyslog.d/ 2>/dev/null |
  sed -E 's/(password|token|secret)=[^ ]+/\1=<REDACTED>/Ig'

# 检查 journal 持久化与当前时间同步状态
journalctl -u systemd-journald --since "<START_TIME>" --no-pager | tail -n 30
ls -ld /var/log/journal 2>/dev/null || echo "journald storage not persistent"
```

3. FreeRADIUS 认证/记账日志抽取与字段核对：

```bash
# radius.log 中核对认证成功/失败行（典型格式：(date time) : Info: (id) Login OK: [user] (from client NAS port ... cli STA_MAC)）
grep -E "Login OK|Login incorrect|Access-Request|Auth:" <RADIUS_LOG_DIR>/radius.log 2>/dev/null |
  tail -n 100

# radacct detail 文件按 Perl 风格属性格式展开：属性名 = 值；提取关键字段（只读，文件按日期与 NAS 分目录）
python3 - <RADIUS_LOG_DIR> <<'PY'
import glob, os, re, sys
keys = {'User-Name', 'Calling-Station-Id', 'Called-Station-Id', 'NAS-IP-Address',
        'NAS-Identifier', 'NAS-Port-Id', 'Acct-Status-Type', 'Acct-Session-Id',
        'Event-Timestamp', 'Auth-Type'}
files = sorted(glob.glob(os.path.join(sys.argv[1], 'radacct', '*', 'detail-*')))[-3:]
n = 0
for path in files:
    rec = {}
    with open(path, encoding='utf-8', errors='replace') as f:
        for raw in f:
            line = raw.strip()
            if not line:
                if rec:
                    n += 1
                    if n <= 30:
                        print(' | '.join(f'{k}={rec.get(k, "")}' for k in sorted(rec)))
                    rec = {}
                continue
            m = re.match(r'([A-Za-z0-9-]+)\s*=\s*(.*)$', line)
            if m and m.group(1) in keys:
                rec[m.group(1)] = m.group(2).strip('"')
print(f'matched_records_printed_limit=30 total_nonnull_checked={n}')
PY
```

4. 时间同步状态与多源时间偏差检查：

```bash
# systemd 时间管理总览（NTPSynchronized / TimeUSec / Timezone）
timedatectl show -p Timezone -p NTPSynchronized -p NTP -p TimeUSec

# chrony 跟踪状态（查看 Last offset / RMS offset 单位通常为秒，man chronyc 核对输出版本）与上游源
chronyc tracking
chronyc sources -v

# 若使用 chrony，核对偏移阈值（脚本解析 chronyc tracking 的秒数，>0.05 秒提示偏差过大，阈值按精度需求调整）
python3 - <<'PY'
import re, subprocess
out = subprocess.run(['chronyc', 'tracking'], capture_output=True, text=True).stdout
for line in out.splitlines():
    if ':' not in line:
        continue
    k, v = line.split(':', 1)
    if k.strip() in ('Reference ID', 'Stratum', 'Ref time (UTC)', 'System time', 'Last offset', 'RMS offset', 'Leap status'):
        print(f'{k.strip()}: {v.strip()}')
m = re.search(r'Last offset\s*:\s*([-+0-9.eE]+)', out)
if m and abs(float(m.group(1))) > 0.05:
    print('WARN: NTP last offset exceeds 50ms threshold; WIDS timestamp correlation may drift')
PY
```

5. WIPS 告警 JSON/CEF 归一化字段完整性与事件定位核对（Python 脚本）：

```bash
# 输入 <WIPS_JSONL> 为从 WIPS/SIEM 导出的 JSON Lines 文件；列字段完整率与时间间隔
python3 - <WIPS_JSONL> <<'PY'
import json, sys

req_top = ('timestamp', 'event_type')
loc_keys = ('ap_name', 'site', 'floor', 'location_x', 'location_y')
net_keys = ('bssid', 'channel')

total, missing = 0, {k: 0 for k in req_top + net_keys}
ts_list = []
with open(sys.argv[1], encoding='utf-8', errors='replace') as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            missing['json_parse_error'] = missing.get('json_parse_error', 0) + 1
            continue
        total += 1
        for k in req_top + net_keys:
            if obj.get(k) in (None, ''):
                missing[k] += 1
        # 位置信息既可在顶层也可嵌套在 ap_location 中，按现场 schema 调整
        loc = obj.get('ap_location', {}) if isinstance(obj.get('ap_location'), dict) else {}
        has_loc = obj.get('ap_name') or obj.get('site') or loc.get('ap_name')
        if not has_loc:
            missing['location_identity'] = missing.get('location_identity', 0) + 1
        if obj.get('timestamp'):
            ts_list.append(str(obj['timestamp']))

print(f'total_events={total} missing={missing}')
if ts_list:
    print(f'first_ts_sample={min(ts_list)} last_ts_sample={max(ts_list)}')
PY

# SNMP Trap 接收端示例（若现场使用 snmptrapd，仅查已有日志文件，不启动监听守护进程）
grep -Ei "<VENDOR_TRAP_OID>|enterprise" <LOG_PATH> | tail -n 30
```

参数要点：`chronyc tracking` 不需要 root；`journalctl --no-pager` 避免脚本中进入 `less` 分页器挂起；`grep -RInE` 的 `-R` 递归目录、`-n` 带行号、`-E` 扩展正则；FreeRADIUS `detail-*` 文件是同一请求的多个属性按缩进排列、空行分隔记录，脚本按空行聚合单条记录，因此不要逐行独立统计 `Acct-Session-Id`。

## 预期输出或字段样例

`chronyc tracking` 字段样例（合成数值）：

```text
Reference ID    : C0000201 (<NTP_SERVER_IP>)
Stratum         : 3
Ref time (UTC)  : Tue Dec 24 03:59:50 2026
System time     : 0.000042100 seconds fast of NTP time
Last offset     : -0.000018200 seconds
RMS offset      : 0.000120500 seconds
Leap status     : Normal
```

`hostapd` 与 FreeRADIUS `detail` 字段样例（合成值）：

```text
# hostapd syslog 行（合成）
2026-12-24T03:59:58Z <AP_HOST> hostapd: wlan0: STA 02:00:00:00:00:30 IEEE 802.11: associated (aid 1)
2026-12-24T04:00:10Z <AP_HOST> hostapd: wlan0: STA 02:00:00:00:00:30 IEEE 802.11: disassociated

# FreeRADIUS detail 聚合输出（合成）
Acct-Session-Id=5F1A2C3D4B | Acct-Status-Type=Start(1) | Calling-Station-Id=02-00-00-00-00-30 | Called-Station-Id=02-00-00-00-00-10 | NAS-IP-Address=192.0.2.20 | NAS-Identifier=<AP_NAME> | NAS-Port-Id=wlan0 | User-Name=<USER>@<DOMAIN>
```

WIPS 归一化 JSON 样例（合成值；非厂商原始格式）：

```json
{
  "timestamp": "2026-12-24T04:01:00.125Z",
  "event_id": "<EVENT_ID>",
  "event_type": "rogue_ap",
  "severity": "high",
  "vendor": "<VENDOR>",
  "controller": "<WLC_HOST>",
  "sensor_ap_name": "<AP_NAME>",
  "site": "<SITE>",
  "floor": "<FLOOR>",
  "location_x": 120,
  "location_y": 85,
  "ssid": "<CORP_SSID>",
  "bssid": "02:00:00:00:00:88",
  "channel": 36,
  "rssi": -62,
  "class_type": "rogue_confirmed",
  "action": "alert",
  "first_seen": "2026-12-24T04:00:40.010Z",
  "last_seen": "2026-12-24T04:01:00.120Z"
}
```

字段完整性与时间核对输出（合成）：

```text
total_events=100 missing={'timestamp': 0, 'event_type': 0, 'bssid': 0, 'channel': 2, 'location_identity': 1}
first_ts_sample=2026-12-24T03:58:00Z last_ts_sample=2026-12-24T04:05:00Z
Last offset: -0.000018200 seconds
```

核对判据：

- **字段基线**：一条可处置的 WIPS/AP 事件至少应能回答「何时（统一 UTC 时间戳与毫秒精度）」「在哪（`site`/`floor` 或 AP 坐标，以及监听传感器 `sensor_ap_name`）」「谁的设备（`bssid`/`rogue_bssid`/`sta_mac`）」「在哪个信道与多强信号（`channel`/`rssi`）」「是什么事件与处置动作（`event_type`/`action`/`severity`）」。缺 `bssid` 或 `channel` 时无法离线复核无线侧证据。
- **时间同步基线**：AP、控制器、WIPS 传感器、syslog 服务器、SIEM 采集节点全部使用同一组内部可信 NTP 源（避免 AP 指向外部公网 NTP 而 SIEM 指向内网 NTP 导致两套时间基准偏差）；建议互相同步偏差 `< 1s`（高频抓包/WIDS 帧级时间戳关联场景建议 `< 50ms`），`Leap status` 为 `Normal` 而非 `Not in sync`，`Stratum` 不为 `16`（未同步状态）。
- **位置语义区分**：`sensor_ap_name`（接收到该信号的 AP/探针）与 `suspect_ap_name`（被 WIPS 判为 rogue 的受控有线侧交换机端口关联 AP 或邻近 AP）不是一回事；`location_x`/`location_y` 若无地图坐标系说明不可直接跨站点比较；基于 RSSI 的定位在金属货架/机房环境误差可达数米到十余米，报告应以「检测到的传感器位置 + 信号强度范围」表述，不把估算坐标当成精确房间结论。

## 失败或空结果判据

- `journalctl` 查不到 `hostapd`：设备是 `hostapd` 运行在非 systemd 环境（OpenWrt 用 `logread` 读取 ring buffer）、服务名不同（如 `hostapd.service` 被厂商封装为自定义 unit），或当前用户不在 `systemd-journal` 组（报 `-- No entries --` 而非明确权限拒绝）；用 `journalctl --disk-usage`、`systemctl list-unit-files | grep -i hostapd` 与 `id` 核对权限与单元名。
- `/var/log/journal` 不存在：journald 使用 volatile 存储（`Storage=auto` 且无 `/var/log/journal` 目录），重启后历史日志丢失，只可做实时窗口检查，历史时段查询为空属采集机制缺陷而非无安全事件。
- rsyslog 已配 `@<SYSLOG_SERVER>` 但服务器收不到：UDP syslog 无重传与确认机制，网络抖动即丢包；且未开启 rsyslog 队列（`action(type="omfwd" ... queue.type="LinkedList" action.resumeRetryCount="-1")`）时远端短时不可达会静默丢消息；对合规审计建议核对 TCP/TLS 转发与队列磁盘缓冲配置，并通过受控测试事件（如靶场内一次正常关联）验证端到端到达延迟。
- FreeRADIUS `radius.log` 只有 `Login OK` 没有记账数据：`detail-*` 依赖 `accounting` 配置与 NAS 发送 Accounting-Request；PSK 本地认证（非 RADIUS 802.1X）根本不发 RADIUS Access-Request；检查 AP 是否配置了 RADIUS Accounting Server 且共享密钥一致（共享密钥错误在服务器端表现为丢弃无响应，AP 端重传记账包）。
- 告警「收不到」但无线侧确有异常：检查 WIPS 检测开关是否开启、告警上报策略是否被合并为每小时摘要（throttling/deduplication）、syslog 客户端是否因 IP 白名单或证书问题被拒绝；核对 WIPS 本地告警库计数与 SIEM 入库计数差值（允许 SIEM 在高峰丢弃时记录 dropped 指标，差值突增即采集链路告警）。
- 时间戳解析异常或跨年错位：RFC 3164（传统 syslog）不带年份与时区，跨年时由接收端猜测年份容易错位；优先使用 RFC 5424（带 ISO8601 时间戳与时区偏移）或结构化 JSON 上报；若只能收 RFC 3164，确保接收端与发送端时区一致并在 SIEM 记录接收时间 `receive_time` 作为比对辅助。

## 对应事件与日志字段

- Syslog 传输与消息层：UDP/514、TCP/514 或 TLS/6514（以现场配置为准）；RFC 5424 头字段 `PRI`（Facility×8+Severity，Severity `0–7`，例如 `notice`=`5`、`info`=`6`）、`VERSION`、`TIMESTAMP`、`HOSTNAME`、`APP-NAME`（常为 `hostapd`/`wids`/`wlc`）、`PROCID`、`MSGID`（部分设备用 `MSGID` 承载厂商事件码，对应本卡 `<EVENT_ID>`），结构化数据 `SD-ELEMENT` 与 `PARAM-NAME=PARAM-VALUE`；传统 RFC 3164 无标准 `MSGID`，事件码在消息正文中。
- AP/无线控制器常见事件字段（名称按厂商映射）：`ap_name`/`nas_identifier`、`ap_ip`/`nas_ip`、`site`/`location`/`floor`/`map_id`/`map_x`/`map_y`、客户端 `sta_mac`/`client_mac`/`username`/`user_name`、`bssid`、`ssid`、`radio`/`band`/`channel`/`channel_width`、`rssi`/`snr`/`noise`、`reason_code`/`disconnect_reason`、`auth_method`（`WPA2-PSK`/`WPA2-802.1X`/`WPA3-SAE`/`OPEN`）、`<EVENT_ID>`（厂商事件编号，写卡时核对具体数值）。
- WIPS 告警事件字段：`alarm_id`/`event_id`（`<EVENT_ID>`）、`category`/`attack_type`（rogue AP、spoofed SSID/BSSID、deauth/disassoc flood、association flood、honeypot、ad hoc、bridge 等）、`src_mac`/`frame_src_mac`（帧源地址，易伪造）、`bssid`/`ap_bssid`（被仿冒或检测目标 AP BSSID）、`target_mac`/`client_mac`、`detecting_ap`/`sensor_ap`/`receiver_count`（参与检测/定位的传感器数量）、`channel`、`rssi`、`packet_count`/`rate_pps`/`window_sec`、`classification`（`rogue`/`neighbor`/`malicious`/`uncategorized`，区分合法邻居 AP 防误报的关键字段）、`action`/`containment_status`、`first_seen`/`last_seen`。若使用 SNMP Trap：OID 前缀写 `<VENDOR_TRAP_OID>`（企业分支 `1.3.6.1.4.1.<PEN>` 由厂商私有 MIB 定义，不写未核实数字 OID），`sysUpTime`、`snmpTrapOID` 为通用 SNMPv2 字段（RFC 3416，准确）。
- RADIUS（FreeRADIUS detail / NPS / SIEM 解析后）字段：`User-Name`、`Calling-Station-Id`、`Called-Station-Id`、`NAS-IP-Address`、`NAS-Identifier`、`NAS-Port`/`NAS-Port-Type`（`19` = Wireless - IEEE 802.11，RFC 2865 准确）、`Acct-Status-Type`（`1` Start、`2` Stop、`3` Interim-Update、`7` Accounting-On、`8` Accounting-Off）、`Acct-Session-Id`、`Acct-Input-Octets`/`Acct-Output-Octets`、`Acct-Session-Time`、`Event-Timestamp`、`Reply-Message`。FreeRADIUS `detail` 值可能写为 `Start(1)` 或纯数字 `1`（取决于是否开启枚举展开），脚本匹配时同时兼容 `Start(1)` 与 `1`。

## 来源与许可

来源：项目补写，依据 IETF RFC 5424（Syslog 协议，2009）、RFC 3164（BSD syslog，历史格式）、RFC 2865（RADIUS，`NAS-Port-Type` 19、`Calling-Station-Id` 31、`Called-Station-Id` 30）、RFC 2866（RADIUS Accounting，`Acct-Status-Type` 40 各枚举值）、RFC 2869（`Event-Timestamp` 55 等扩展属性）、RFC 5905（NTPv4 与 leap/stratum 语义）、RFC 3416（SNMPv2 PDU/`snmpTrapOID`）、`hostapd`/`hostapd.conf` 上游配置说明（`logger_syslog`、`logger_syslog_level`、`ctrl_interface`）、FreeRADIUS 3.x 文档与 `radiusd.conf` 注释、`chrony` 4.x `chronyc` 手册、systemd `timedatectl`/`journalctl` 手册；工具版本口径为上游文档通用版本，本机未连接企业 AP 与 WIPS 硬件，未执行真实 syslog/SNMP 采集；取得时间 2026-12-24；许可：项目原创补写 MIT，RFC 文本遵循 IETF Trust 版权条款，GNU/Linux 手册与工具按 GPL 等原许可；适用条件：仅限自有或授权无线网络的日志与时间同步检查，厂商 `<EVENT_ID>`、私有 MIB OID 与 CEF/JSON 字段名须以现场设备文档核对。

证据状态：文档核对

## 证据状态

证据状态：文档核对
