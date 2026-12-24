# 车载 CAN 异常观察

适用系统与版本：Linux SocketCAN（`iproute2` `ip -details -statistics link`、can-utils `candump` 2020.x–2023.x/2025.x、Python 3.10+ 离线解析 candump 日志）、网关/ECU 诊断导出文件（UDS ISO 14229-1 DTC 报告）、CAN IDS（车载入侵检测系统，如网管/网关 CAN IDS 日志） ｜ 权限与前提：仅对自有或书面授权车辆/台架环境做只读监听与离线日志分析；物理 CAN 总线需外部接口卡（USB-CAN、车载网关日志接口等），监听模式（`ip link set <CAN_IF> type can listen-only on` 由现场运维配置，本卡不改接口状态）避免主机回 ACK 干扰总线；离线分析只需读取 `.log` 文件与 DTC 导出，普通用户权限 ｜ 完整命令：`ip -details -statistics link show <CAN_IF>`（接口状态、`bus-off`、收发错误计数 `berr-counter tx/rx`、`restarts`）、`ip link show type can`（只读列出 CAN 接口）、`candump -ta -L <CAN_IF>`（限时 `timeout <SEC>` 写 `<CAN_LOG>`）、`journalctl -k` 检索 CAN/总线错误与接口上下线、Python 离线统计 CAN ID 集合与频率偏差、DLC 异常、UDS 诊断会话（`0x10` 会话控制、`0x27` 安全访问）请求与非预期 NRC 负响应（`0x7F` 负载首字节，NRC `0x35`/`0x36`/`0x37` 密钥错误/次数超限/延时未到）、`ps`/`auditctl`/`ausearch` 进程审计（`cansend`/`canplayer`/`cangen`） ｜ 预期输出或字段样例：CAN ID 基线外新 ID 列表、单位时间（1 秒）帧率偏离基线倍数、同一周期帧（如动力状态帧）间隔抖动/丢帧比例、非预期 DLC、诊断请求 ID 段（`0x7DF` 功能寻址、`0x7E0`–`0x7E7` 物理寻址请求；响应 `0x7E8`–`0x7EF`）在业务非诊断窗口活跃、NRC `0x33`（`securityAccessDenied`）、`0x35`（`invalidKey`）、`0x36`（`exceedNumberOfAttempts`）、`0x37`（`requiredTimeDelayNotExpired`）出现与计数、`ip -statistics` 中 `bus-off`/`berr-counter` 增量、DTC `U0073`（Control Module Communication Bus "A" Off）等网络通信故障码 ｜ 失败或空结果判据：CAN FD（64 字节 DLC）与经典 CAN（8 字节 DLC）混合网络按 DLC 判异常时必须区分协议模式；`vcan` 虚拟接口不产生物理错误帧（无 ACK 错误、`bus-off` 与真实仲裁延迟），不能用 `vcan` 空错误计数证明物理总线正常；监听模式下本机不发 ACK，抓包出现总线无应答错误是正常现象；CAN 日志量大导致普通用户态 `candump` 丢帧或文件轮转截断；车辆下电休眠期总线静默属正常；诊断工具（4S 店诊断仪/OTA 刷写）在授权维保窗口内访问 `0x10`/`0x27` 是正常行为，误报对照需维保工单 ｜ 对应事件与日志字段：Linux `ip -s link` 输出字段（`state`、`type can`、`restart-ms`、`berr-counter tx/rx`、`can state`）、内核 `can`/`gs_usb`/`slcan` dmesg 文本（无数字 `<EVENT_ID>`，`<LOG_PATH>`）、candump `-L` 日志行 `(timestamp) interface ID#data`（ID 3 位标准帧 `123` 或 8 位扩展帧 `12345678`，`##` 表示 CAN FD 帧）、CAN IDS/网关日志字段（`timestamp`、`ecu`/`channel`、`can_id`/`frame_id`、`dlc`、`payload_hash`/`data_hex`、`rule_id`/`alert_type`（`<EVENT_ID>` 按产品手册）、`bus_load`、`error_frame_count`、`bus_off_count`、UDS `service_id`/`sid`、`subfunction`、`nrc`）、Linux auditd `EXECVE` 与 Windows Sysmon 1（过程工具审计） ｜ 来源与许可：ISO 11898-1（CAN 数据链路层与错误处理概念公开说明）、SAE J1979 / ISO 15765-4（OBD-II 诊断寻址 ID `0x7DF`/`0x7E0`–`0x7EF` 标准分配）与 ISO 14229-1（UDS 服务标识符 `0x10` DiagnosticSessionControl、`0x27` SecurityAccess、`0x3E` TesterPresent、`0x7F` Negative Response 及负响应码 `0x12`/`0x13`/`0x22`/`0x31`/`0x33`/`0x35`/`0x36`/`0x37`）、SAE J2012 DTC 编码公开说明（`U0073`/`U0100` 网络通信 DTC 示例）、Linux SocketCAN `can.txt` 内核文档、`ip-link(8)`、can-utils `candump(1)`/`canplayer(1)` 手册（2026-12-24 取得与核对）；本卡补写 MIT，内核文档与工具按 GPL-2.0 等原许可 ｜ 证据状态：文档核对

车载 CAN 异常观察不依赖单一「包数突增」指标，而把四组信号交叉验证：**标识与流量基线**（未知 CAN ID、周期帧间隔抖动、非预期 DLC）、**总线物理/链路健康**（错误帧、重传、`berr-counter` 增长、`bus-off` 与 DTC `Uxxxx` 通信故障码）、**诊断会话行为**（非授权时段诊断寻址活跃、扩展/编程会话 `0x10 03`/`0x10 02`、安全访问 `0x27` 多次失败 NRC `0x35`/`0x36`/`0x37`）、**主机与网关侧执行痕迹**（SocketCAN 接口创建/删除、CAN 发送/回放工具进程、诊断仪接入记录）。本卡只给监听与离线分析方法，不提供总线发送或诊断写入命令。背景命令卡参考 [CAN总线](../网络流量/无线与射频安全/命令卡/无线命令卡/CAN总线.md)。

## 适用系统与版本

- Linux SocketCAN：内核内置 `can`、`can_raw`、`can_bcm`、`vcan`、`can_dev` 模块；`ip -details -statistics link show <CAN_IF>` 显示 CAN 专有字段（`can state ERROR-ACTIVE/ERROR-WARNING/ERROR-PASSIVE/BUS-OFF/STOPPED/SLEEPING`、`restart-ms`、`berr-counter tx N rx M`）。命令参数随 `iproute2` 版本稳定，字段行缩进按版本略有差异。
- can-utils：`candump` 的 `-t a`（绝对时间戳 `YYYY-MM-DD HH:MM:SS.ffffff` 或配合 `-L` 时输出 Unix epoch 小数，格式见下方样例）、`-L`（紧凑 log 格式 `(ts) iface id#hexdata`）、`-n <COUNT>`（收到指定帧数后退出）为稳定常用参数；精确 flag 组合以本机 `candump -h` 为准。
- CAN FD：`candump -L` 中 CAN FD 帧分隔符为 `##`（紧跟 1 位 flags 再跟数据字节），经典 CAN 为 `#`；DLC 与实际字节数在 CAN FD 中不总是一一相等（DLC 9–15 对应固定填充长度 12/16/20/24/32/48/64 字节），统计 `DLC` 异常时按帧类型分组。
- UDS over ISO-TP（ISO 15765-2）：多帧传输首字节含 PCI 控制信息（高 4 位 `0` 单帧、`1` 首帧、`2` 连续帧、`3` 流控帧）。本卡脚本只解析常见单帧（高 4 位为 `0`）与流控/首帧粗略计数，用于检测 UDS 服务码与 NRC，完整多帧重组建议交给专业 UDS 解析工具并核对字节序。

## 权限与前提

- 仅分析自有/授权车辆的抓包与日志；CAN 报文可能包含位置、VIN（经诊断服务读取）、车辆控制信号等敏感信息，外发或归档前脱敏（VIN 用占位符，报告只保留统计特征与 ID 摘要）。
- 占位符：`<CAN_IF>`（如 `can0`）、`<CAN_LOG>`（candump `-L` 输出文件）、`<ALLOWLIST_CSV>`（授权 CAN ID 基线 CSV，列 `can_id,expected_period_ms,min_rate_hz,max_rate_hz,dlc`）、`<DTC_EXPORT>`（授权诊断仪导出的 DTC 文本/CSV 报告）、`<START_TIME>`、`<END_TIME>`、`<AUDIT_KEY>`、`<LOG_PATH>`、`<EVENT_ID>`。
- 所有 `<...>` 必须替换后再运行；物理 CAN 只读监听建议由授权工程师确认接口已处于 listen-only（不产生本机 ACK）或接在只读分线器/网关镜像端口上，避免接入故障总线影响车辆运行。本卡不执行 `ip link set ... up/down` 或 `cansend`。

## 完整命令

1. 接口与错误计数只读检查：

```bash
# 列出 CAN 类网络接口与当前 flags
ip link show type can 2>/dev/null

# 查看指定 CAN 接口状态、can state、重启次数与错误计数（只读，重复两次间隔 10 秒对比增量）
ip -details -statistics link show <CAN_IF>
sleep 10
ip -details -statistics link show <CAN_IF>

# 内核日志中检索 CAN 接口上线、bus-off 与 USB-CAN 断开重连事件
journalctl -k --since "<START_TIME>" --until "<END_TIME>" --no-pager |
  grep -Ei "can|gs_usb|slcan|mcp25|bus-off" | head -n 120
```

2. 限时只读抓包与离线统计（若需临时抓取；也可直接使用已有的 `<CAN_LOG>`）：

```bash
# 限时 60 秒输出绝对时间戳 log 格式（-t a 时间戳，-L 紧凑日志格式；-n 可用于限帧退出）
timeout 60 candump -ta -L <CAN_IF> > <CAN_LOG>

# 查看接口统计中是否伴随错误帧增长（`can state` 非 ERROR-ACTIVE 或 berr-counter 非零时重点排查）
ip -details -statistics link show <CAN_IF>
```

3. Python 离线分析 CAN ID 异常、速率偏离、DLC 偏差与 UDS 诊断/NRC（解析 candump `-L` 格式）：

```bash
python3 - <CAN_LOG> <ALLOWLIST_CSV> <<'PY'
import collections, csv, re, sys
from datetime import datetime

def parse_ts(raw):
    raw = raw.strip()
    try:
        return float(raw)
    except ValueError:
        # 兼容部分 can-utils 版本 -t a/-t A 输出 "YYYY-MM-DD HH:MM:SS.ffffff" 的情况
        dt = datetime.strptime(raw, '%Y-%m-%d %H:%M:%S.%f')
        return dt.replace(tzinfo=None).timestamp()

# 读取授权 ID 基线：can_id（可写 0x123 或 123，统一小写不带 0x 的十六进制键）、周期与 DLC
base = {}
with open(sys.argv[2], newline='', encoding='utf-8') as f:
    for row in csv.DictReader(f):
        cid_raw = (row['can_id'] or '').strip().lower()
        cid_key = cid_raw[2:] if cid_raw.startswith('0x') else cid_raw
        base[cid_key.lstrip('0') or '0'] = (
            float(row.get('min_rate_hz') or 0),
            float(row.get('max_rate_hz') or 0),
            (row.get('dlc') or '').strip()
        )

line_re = re.compile(r'^\((?P<ts>[^)]+)\)\s+(?P<if>\S+)\s+(?P<fid>[0-9A-Fa-f]+)#(?P<fd>#)?(?P<data>[0-9A-Fa-f]*)')
buckets = collections.defaultdict(lambda: collections.Counter())
data_bytes = {}
dlcs = collections.defaultdict(set)
udss = []
tmin, tmax, total = None, None, 0

with open(sys.argv[1], encoding='utf-8', errors='replace') as f:
    for line in f:
        m = line_re.match(line.strip())
        if not m:
            continue
        try:
            ts = parse_ts(m.group('ts'))
        except ValueError:
            continue
        raw_id = m.group('fid').lower()
        key = raw_id.lstrip('0') or '0'
        hexpart = m.group('data')
        nbytes = len(hexpart) // 2
        tmin = ts if tmin is None else min(tmin, ts)
        tmax = ts if tmax is None else max(tmax, ts)
        total += 1
        buckets[int(ts)][key] += 1
        data_bytes[(key, ts)] = hexpart
        dlcs[key].add(nbytes)
        if m.group('fd'):
            continue
        # 仅看经典 CAN 8 字节内单帧 UDS：单帧 PCI 高 4 位==0 且 PCI 低 4 位为长度 L（1<=L<=7）
        b = bytes.fromhex(hexpart)
        if nbytes >= 2 and (b[0] >> 4) == 0:
            L = b[0] & 0x0F
            if 1 <= L <= nbytes - 1 and L >= 1:
                payload = b[1:1+L]
                # UDS 物理请求常见 0x7E0-0x7E7 / 功能 0x7DF；响应常见 0x7E8-0x7EF（以具体车厂寻址规范为准）
                if raw_id in ('7df', '7e0', '7e1', '7e2', '7e3', '7e4', '7e5', '7e6', '7e7',
                              '7e8', '7e9', '7ea', '7eb', '7ec', '7ed', '7ee', '7ef'):
                    sid = payload[0]
                    rec = {'ts': ts, 'id': '0x' + raw_id, 'sid': f'0x{sid:02X}',
                           'sub': f'0x{payload[1]:02X}' if L >= 2 else ''}
                    if sid == 0x7F and L >= 3:  # Negative Response: 0x7F <reqSID> <NRC>
                        rec['nrc'] = f'0x{payload[2]:02X}'
                    udss.append(rec)

span = max((tmax - tmin) if (tmin is not None and tmax is not None) else 0.0, 1.0)
print(f'parsed_frames={total} span_s={span:.3f} window=[{tmin}, {tmax}]')
if total == 0:
    raise SystemExit('no candump -L frames parsed; check log format or capture filter')

# 非基线 CAN ID 与 DLC 偏差
for key, sizes in sorted(dlcs.items()):
    norm = key.rjust(3, '0') if len(key) <= 3 else key
    if key not in base:
        # 扩展帧 ID 较长时与基线键形式核对，避免前导零误报：输出原样供人工复核
        print(f'UNLISTED_CAN_ID id=0x{norm} byte_len_set={sorted(sizes)}')
    else:
        _, _, exp_dlc = base[key]
        if exp_dlc and sorted(sizes) != [int(float(exp_dlc))]:
            print(f'DLC_CHANGE id=0x{norm} expected={exp_dlc} observed={sorted(sizes)}')

# 速率突增：1 秒桶内超过基线 max_rate_hz*3（默认上限缺省时只看是否峰值 >=200 帧/秒且超中位数 10 倍）
per_id_sec = collections.defaultdict(collections.Counter)
for sec, ctr in buckets.items():
    for cid, n in ctr.items():
        per_id_sec[cid][sec] = n
for cid, secmap in per_id_sec.items():
    peak = max(secmap.values())
    med_approx = sorted(secmap.values())[len(secmap) // 2]
    max_rate = base.get(cid, (0, 0, ''))[1]
    if (max_rate and peak > max(3 * max_rate, max_rate + 10)) or (not max_rate and peak >= 200 and peak > 10 * max(med_approx, 1)):
        print(f'RATE_SPIKE id=0x{cid} peak_per_s={peak} median_per_s={med_approx}')

# UDS 诊断会话、安全访问与负响应码统计
sid_sub = collections.Counter((u['id'], u['sid'], u['sub']) for u in udss if u['sid'] in ('0x10', '0x27', '0x3E'))
for (i, sid, sub), n in sorted(sid_sub.items()):
    print(f'UDS_ACTIVITY id={i} sid={sid} sub={sub} count={n}')

nrc_27 = collections.Counter(u.get('nrc') for u in udss if u['sid'] == '0x7F' and u.get('nrc') in ('0x33', '0x35', '0x36', '0x37'))
for nrc, n in sorted(nrc_27.items()):
    print(f'SEC_ACCESS_NRC nrc={nrc} count={n} threshold_note="0x36/0x37 repeated or 0x35 burst check brute force"')
PY
```

4. 总线发送/回放工具进程与文件访问审计（Linux auditd、Windows Sysmon 辅助）：

```bash
# 检索 socketcan 相关工具是否被执行过（只读查询已有审计）
sudo auditctl -l
sudo ausearch -sc execve -ts "<START_TIME>" -te "<END_TIME>" --format text 2>/dev/null |
  grep -Ei "cansend|cangen|canplayer|canfdtest|isotpsend|isotpdump|iceninja|savvycan" | head -n 60

# 车端 DTC 导出报告中核对通信类故障码（示例 grep；U 码需按 OEM 诊断手册解释）
grep -Ei "U0073|U0100|U012[0-9A-F]|bus.?off|lost communication|CAN" <DTC_EXPORT> | head -n 60
```

参数要点：candump `-L` 输出中标准帧 ID 固定 3 位十六进制、扩展帧固定 8 位十六进制（如 `123` 与 `00000123` 在语义上分别为标准 ID `0x123` 与扩展 ID `0x123`），脚本用 `lstrip('0')` 统一比较避免前导零误判基线外；脚本只解析非 CAN FD 且单帧（`b[0]>>4 == 0`）的 UDS 片段，多帧 UDS 服务需按 ISO-TP 重组后再下完整结论。

## 预期输出或字段样例

`ip -details -statistics link show` 节选（合成值，基于 Linux SocketCAN 输出格式）：

```text
4: can0: <NOARP,UP,LOWER_UP,ECHO> mtu 16 qdisc pfifo_fast state UP mode DEFAULT group default qlen 10
    link/can  promiscuity 0 minmtu 0 maxmtu 0
    can state ERROR-ACTIVE restart-ms 100
      bitrate 500000 sample-point 0.875
      tq 125 prop-seg 6 phase-seg1 7 phase-seg2 2 sjw 1
      bxcan: tseg1 1..16 tseg2 1..8 sjw 1..4 brp 1..1024 brp-inc 1
    clock 42000000
    re-started bus-errors arbit-lost error-warn error-pass bus-off
    0          14        0          2         0          0
    RX: bytes  packets  errors dropped  missed   mcast
         1024000 128000    14    0       0        0
    TX: bytes  packets  errors dropped carrier collsns
         512000   64000    0     0       0       0
```

candump `-L` 日志行样例（合成值；OBD-II 标准 ID 仅作常见格式示例，非真实车辆报文）：

```text
(1735095000.100120) can0 7DF#0210010000000000
(1735095000.100820) can0 7E8#5002030000000000
(1735095000.500000) can0 123#DEADBEEF01020304
(1735095000.502000) can0 123##0DEADBEEF0102030405060708090A0B0C
```

离线分析输出（合成）：

```text
parsed_frames=48210 span_s=60.000 window=[1735095000.1, 1735095060.1]
UNLISTED_CAN_ID id=0x555 byte_len_set=[8]
DLC_CHANGE id=0x123 expected=8 observed=[4, 8]
RATE_SPIKE id=0x123 peak_per_s=410 median_per_s=50
UDS_ACTIVITY id=0x7df sid=0x10 sub=0x03 count=12
UDS_ACTIVITY id=0x7e0 sid=0x27 sub=0x01 count=35
SEC_ACCESS_NRC nrc=0x35 count=20 threshold_note="0x36/0x37 repeated or 0x35 burst check brute force"
```

DTC 与 IDS 字段样例（合成）：

```text
# DTC 导出片段（合成；具体描述以 OEM 手册为准）
DTC=U0073  Description="Control Module Communication Bus A Off"  Status="Confirmed"  FirstSeen="<UTC_TS>"
DTC=U0100  Description="Lost Communication With ECM/PCM"  Status="Pending"  FirstSeen="<UTC_TS>"

# CAN IDS / 网关日志 JSON 字段（合成）
{"ts":"<UTC_TS>","channel":"can0","event_type":"can_id_anomaly","rule_id":"<EVENT_ID>",
 "can_id":"0x555","dlc":8,"rate_per_s":410,"baseline_rate_per_s":0,"action":"alert",
 "bus_load_pct":38.2,"error_frame_count":14,"bus_off_count":0}
```

判读基线：

1. **CAN 帧 ID 异常**：出现 `<ALLOWLIST_CSV>` 之外的 ID 且持续多秒或跨越多个驾驶状态（ACC/IGN 切换时模块上电唤醒本来会唤醒一批固定 ID，先对照车辆唤醒阶段基线，不要把上电初始化帧当未知攻击 ID）；已知周期帧的周期缩短、频率突增（`RATE_SPIKE`）或 DLC 变化（固定长度控制帧突然改变字节长度）。报文内容信号值是否异常（如车速/转速/挡位字段超物理范围）需车型 DBC 信号定义配合，不应在没有 DBC 时猜字节偏移含义。
2. **总线错误与物理层异常**：`berr-counter tx/rx` 持续增长、`error-pass`（进入 ERROR-PASSIVE 状态计数）与 `bus-off` 非零、重启计数 `re-started` 增加。持续错误与 `bus-off` 常见于终端电阻缺失/阻值不对（双端 120 Ω，断电测量总线 CANH-CANL 电阻正常约 60 Ω——只作维修断电测量参考）、线束短路/接触不良、波特率不匹配或非法节点大量发送导致仲裁/ACK 错误；DTC `U0073`（总线关闭类）/ `U0100` 伴随出现时优先按硬件通信故障排查，同时排查异常流量注入源。
3. **诊断会话异常**：非维修时段、非授权设备接入网关 OBD/诊断网段时出现：
   - `0x10`（DiagnosticSessionControl）子功能非 `0x01`（defaultSession），尤其 `0x02`（programmingSession，编程会话，常见于刷写流程，普通业务极不应出现）或 `0x03`（extendedDiagnosticSession）频繁切换；
   - `0x27`（SecurityAccess）请求奇数子功能（请求种子 requestSeed，如 `0x01`/`0x03`）与偶数子功能（发送密钥 sendKey，如 `0x02`/`0x04`）交替高频出现；
   - 紧跟大量 `0x7F 27 <NRC>` 负响应，特别是 NRC `0x35`（invalidKey，密钥错误）、`0x36`（exceedNumberOfAttempts，尝试次数超限）、`0x37`（requiredTimeDelayNotExpired，延时未到）——`0x36` 和 `0x37` 是安全访问尝试达到阈值或暴力猜测的典型协议层反馈信号；单条 `0x12`（subFunctionNotSupported）或 `0x31`（requestOutOfRange）也可能只是普通诊断扫描枚举支持的服务列表。
   - 诊断响应 `0x7E8`–`0x7EF` 异常活跃（例如对未发送请求的 unsolicited 响应多、响应源 ECU 数量超出本网段物理挂载 ECU 数）提示可能存在多个诊断端或模拟响应源。

## 失败或空结果判据

- 解析帧数为 `0`（`no candump -L frames parsed`）：抓包文件不是 candump `-L` 格式（例如用 `candump` 不带 `-L` 的标准人类可读格式，默认行格式是 `<IFACE> <ID> [DLC] <BYTES>` 而非 `(ts) iface id#data`），或文件为空/权限不足。非 `-L` 格式可用 `candump -r <CAN_LOG>` 读取日志（若文件是 candump 二进制/日志格式）或调整正则匹配 `^\S+\s+[0-9A-F]+\s+\[[0-9]+\]`，不要直接按 0 帧结论结案。
- `candump` 提示 `No such device` 或 `Network is down`：`<CAN_IF>` 名称写错、接口未启用（`ip link` 状态为 `DOWN`）或 USB-CAN 被拔出；本卡只做只读检查，是否 `ip link set <CAN_IF> up` 由授权现场方案决定。
- `vcan` 上一切正常：虚拟 CAN（`vcan`）在内核软件层直接回环投递，没有物理总线错误帧、ACK 超时、仲裁丢失或 `berr-counter` 增长；`vcan` 的空错误计数不能用于物理总线健康结论。同理 `can state ERROR-ACTIVE` 且 `berr-counter` 为 0 只代表本控制器当前没检测到错误，不代表总线上没有非授权但协议合法的 ID 发送。
- 用户态抓包丢帧：高负载 500 kbps–1 Mbps 总线上，非实时调度进程可能来不及从 socket 缓冲区读取帧，内核报告 socket 丢包（`candump` 结束时或运行时提示 overrun/dropped）；脚本输出的 `peak_per_s` 只能当下限参考（抓包丢帧可能把高峰削平），精确总线负载以接口硬件统计或专业 CAN 记录仪计数为准。
- 休眠/下电后无诊断帧：车辆休眠时总线大部分 ECU 关闭，本来就没有 UDS 活动；把「窗口内无诊断会话」当成「无异常」前，先确认抓包窗口覆盖了激活/ACC ON/IGN ON 时段。
- 维保/OTA 刷写误报：4S 店或工厂授权诊断/刷写设备在工单时间窗内会密集使用 `0x10`、`0x27`、`0x22`/`0x2E`、`0x36`（TransferData）等服务；核查资产台账中的诊断仪 ID/IP（若经 DoIP 网关路由到 CAN）与工单时间窗，将窗口内已批准活动标为正常，窗外同样行为再升级告警。
- DTC 报告为空或不含 `U` 码：只读扫描仪仅读取了排放相关（Mode $03，动力域标准 OBD DTC）而未读取车身/网关/底盘私有增强诊断（UDS ReadDTCInformation `0x19`）中的网络通信 DTC；某些网关 DTC 需要特定寻址或高权限会话才能读到。不要用单一排放 DTC 报告为网络故障背书。

## 对应事件与日志字段

- SocketCAN 接口统计字段（`ip -details -statistics link` 文本或 `ip -j -details -statistics link show <CAN_IF>` JSON 输出——`ip -j` 为 JSON 格式标志，便于脚本提取 `linkinfo`/`can` 相关键）：`ifname`、`operstate`、`can` 状态属性（内核 JSON 中 `linkinfo.info_kind="can"` 及 `info_data` 内 `state`、`bittiming`、`berr-counter`、`restart-ms` 等键名以本机 `ip -j -details link` 实际输出核对）、计数器 `rx_packets`/`tx_packets`/`rx_errors`/`tx_errors`、错误明细行 `re-started`、`bus-errors`、`arbit-lost`、`error-warn`、`error-pass`、`bus-off`。无数字 `<EVENT_ID>`。
- 内核日志（`journalctl -k` / dmesg，`<LOG_PATH>`）：驱动名（如 `gs_usb`、`mttcan`、`can0`）与总线错误文本（如 `bus-off`、`restart`、`error warning`、`error passive`）；Linux CAN 错误帧在应用层 pcap/SocketCAN 中以特殊 `can_id` 标志 `CAN_ERR_FLAG`（`0x20000000`）标识，`can_id & 0x1FFFFFFF` 为错误类别位（`CAN_ERR_BUSOFF` 等掩码常量在 Linux `<linux/can/error.h>` 定义，具体掩码位写卡时按内核头文件核对，不手填十六进制位掩码数值）。
- candump `-L` 日志字段（离线解析）：`timestamp`（Unix 秒浮点）、`interface`（`can0`/`can1` 通道号）、`can_id`（hex 字符串）、`is_fd`（数据部分是否含 `##`）、`payload_hex`/`dlc_bytes`（有效载荷十六进制字符串与字节长度）。原始帧分析无标准数字 `<EVENT_ID>`，由采集/SIEM 侧赋 `<EVENT_ID>`。
- CAN IDS / 车端网关日志字段（按 IDS 产品手册核对 `<EVENT_ID>`）：`timestamp`、`ecu_id`/`gateway_id`、`vin_hash`（VIN 脱敏哈希）、`channel`/`bus`（`PTCAN`/`BCAN` 等总线名）、`rule_id`/`rule_name`、`alert_type`（未知 ID、频率异常、诊断会话异常、DoS/洪泛、UDS 安全访问失败）、`can_id`、`dlc`、`payload_sample` 或 `payload_hash`（合规最小化优先存哈希不存明文负载）、`rate_per_s`、`threshold_value`、`current_value`、`bus_load_percent`、`error_frames`、`bus_off`、UDS 字段 `service_id`/`sid`（如 `0x10`、`0x27`）、`subfunction`、`nrc`（负响应码）。
- 主机侧进程审计（`auditd` 与 Windows Sysmon/4688）：Linux auditd `EXECVE`（`comm`、`exe`、`a0`–`aN` 参数含接口名/目标 CAN ID/发送间隔、`uid`、`pid`、`key`）与 `PATH`（日志文件写入）；车载网关自身 `/var/log` 下连接管理日志（若有 ssh/DoIP 客户端接入日志，字段 `remote_ip`、`port`、`timestamp`、诊断路由激活成功/失败记录）。Windows 分析主机：Sysmon 1（`Image`、`CommandLine`、`ParentImage`、`User`）或 Security 4688（`NewProcessName`、`CommandLine`）。

## 来源与许可

来源：项目补写，依据 ISO 11898-1（CAN 数据链路层错误状态机 Error Active / Error Passive / Bus Off 公开概念）、SAE J1979 / ISO 15765-4（OBD-II 功能寻址 `0x7DF` 与物理请求 `0x7E0`–`0x7E7`、响应 `0x7E8`–`0x7EF` 的公开标准分配）、ISO 15765-2（ISO-TP 单帧 PCI 高半字节 0 与长度字段概念）、ISO 14229-1（UDS 服务 `0x10` DiagnosticSessionControl 子功能 `0x01`/`0x02`/`0x03`、`0x27` SecurityAccess 奇偶子功能、`0x3E` TesterPresent、负响应 SID `0x7F` 与 NRC 码 `0x12`/`0x13`/`0x22`/`0x31`/`0x33`/`0x35`/`0x36`/`0x37`）、SAE J2012 公开 DTC 命名说明（`U0073`、`U0100` 作为常见网络通信故障码示例，具体定义与状态位以 OEM 手册为准）、Linux 内核文档 `Documentation/networking/can.rst`（SocketCAN、CAN_RAW、CAN_ERR_FLAG 与错误帧概念）与 `ip-link(8)` 手册、can-utils 上游 `candump.1`/`canplayer.1` 手册、`auditctl(8)` 与 Sysmon 文档；本机未连接 SocketCAN 接口（Windows 环境无 `candump`/`ip` CAN），命令按官方手册与既有 [CAN总线命令卡](../网络流量/无线与射频安全/命令卡/无线命令卡/CAN总线.md) 核对，未在真实车辆上执行；取得时间 2026-12-24；许可：项目原创补写 MIT，Linux 内核文档 GPL-2.0，can-utils 与 iproute2 GPL-2.0，ISO/SAE 标准版权归原组织；适用条件：仅用于自有或书面授权车辆、台架与仿真总线的被动观测、审计查询与离线日志分析，不向总线发送帧、不执行诊断写入或 ECU 刷写，车型具体 CAN ID 与信号定义须以授权 DBC 与车厂手册核对。

证据状态：文档核对

## 证据状态

证据状态：文档核对
