# GNSS 异常与授时一致性观测（B-DEEP-047）

适用系统与版本：GNSS 接收机遥测（NMEA 0183、u-blox UBX-NAV-SAT/NAV-PVT）、`gpsd` 3.x（`gpspipe`/`gpsjson`）、Linux `chrony` 4.x（`chronyc`）、linuxptp 4.x（`pmc`/`ptp4l -p` 只读）；离线分析 `python3` 3.10+、`jq` 1.6+ ｜ 权限与前提：仅对自有接收机、屏蔽室/有线传导授权实验或自管授时主机做只读遥测与日志核对；不发射任何 GNSS 同频信号、不操作无人机或第三方授时系统 ｜ 完整命令：见下文 `gpspipe`/`chronyc`/`pmc` 与离线 Python 一致性核对脚本 ｜ 预期输出或字段样例：C/N0（dB-Hz）、可见星数 `numsats`、星座分布 `constellation`、`hdop`、定位跳变 `jump_m`、PVT 与惯性/基站辅助定位偏差、多源授时偏差 `offset_ns`、NTP `Offset`/`Jitter`、PTP `offsetFromMaster` 的合成值 ｜ 失败或空结果判据：无天线/室内遮挡时 C/N0 普遍下降、可见星数减少属遮挡而非欺骗；`gpsd` 未运行或设备路径不可读时 `gpspipe` 无输出；`pmc` 未配置 PTP 硬件时钟时返回空或不支持，不等于授时异常 ｜ 对应事件与日志字段：NMEA `GGA`/`RMC`/`GSA` 的卫星数、HDOP、定位与时间；UBX `NAV-SAT` 的 `C/N0`、`svId`、`gnssId`；`chrony` 的 `Offset`/`Frequency`/`Reach`/`Jitter`；PTP `offsetFromMaster`/`freq`/`portState`；`<LOG_PATH>`、`<EVENT_ID>`（写卡时核对） ｜ 来源与许可：库内 GNSS 机制长文（来源报告，上游 gps-sdr-sim/gnss-sdr 静态核对与 OWASP Drone Cheat Sheet 对策）、IETF/NTP/PTP 工具文档（2026-12-24 取得）＋项目补写 MIT ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-047`，补 `B-AUDIT-26` 并衔接 Drone 速查防御建议；干扰/欺骗/转发机制与信号常量见 [GNSS 信号与干扰欺骗机制](../机制长文/GNSS信号与干扰欺骗机制.md)，射频被动采集前提见 [SDR 接收与 IQ 采集](../../无线与射频安全/命令卡/无线命令卡/SDR接收.md)。本卡只做只读遥测观测与基线设计，不含任何发射、诱骗或航线参数。

## 适用系统与版本

- 接收机遥测：GPS L1 C/A（1575.42 MHz）、Galileo E1 OS（1575.42 MHz）、北斗 B1I（1561.098 MHz）/B1C（1575.42 MHz）等；NMEA 0183 与 u-blox UBX 字段命名随接收机固件变化，写卡时按设备协议手册核对。
- 主机授时：`chrony` 4.x 的 `chronyc tracking`/`sources`、NTP 偏移与抖动；linuxptp 4.x 的 `pmc -u -b 0 'GET PORT_DATA_SET'`/`'GET TIME_STATUS_NP'` 与 `offsetFromMaster`，具体对象集以本机 `pmc` 支持为准。
- 占位符：`<GNSS_DEVICE>`、`<LOG_PATH>`、`<OUT>`、`<SERIAL_DEV>`、`<NTP_SERVER>`、`<PTP_IFACE>`、`<EVENT_ID>`、`<BASELINE_LAT>`、`<BASELINE_LON>`；示例坐标仅用文档占位值，不写真实站点坐标。

## 权限与前提

- 只读采集：`gpspipe`/`gpsjson` 只读取 `gpsd` 输出的遥测；`chronyc tracking`/`sources` 与 `pmc` 的 GET 操作只读；不配置 `chrony`、不写 PTP 时钟、不向接收机发送 UBX 配置命令。
- GNSS 被动接收在授权站点进行；物理层干扰/欺骗的实验仅限屏蔽室或有线衰减传导闭环，且不在本卡给出任何发射参数。
- 同时记录遮挡、室内、城市峡谷、多径与天线维护等环境上下文，作为误报判定的必要字段。

## 完整命令

```bash
# 0) 只读采集 GNSS 遥测（gpsd 已运行时；每次 30 秒，脱敏保存到本地日志）
gpspipe -w -n 60 > <LOG_PATH> 2>/dev/null || echo "GPSD_UNAVAILABLE"

# 1) 查看授时源与偏移（只读，不修改 chrony 配置）
chronyc tracking
chronyc sources -v

# 2) 查看 PTP 端口状态与主时钟偏移（仅当本机运行 ptp4l/pmc；GET 为只读）
pmc -u -b 0 -f /etc/linuxptp/ptp4l.conf 'GET PORT_DATA_SET' 2>/dev/null || echo "PTP_UNAVAILABLE"
pmc -u -b 0 -f /etc/linuxptp/ptp4l.conf 'GET TIME_STATUS_NP' 2>/dev/null || echo "PTP_UNAVAILABLE"
```

参数就地说明：`gpspipe -w -n 60` 输出 60 条 JSON 遥测（`-w` 为 gpsd JSON 格式，`-n` 限制条数）而不是持续写盘；`chronyc tracking`/`sources -v` 只读查看系统时钟偏差与源状态；`pmc -u -b 0` 以 Unix 套接字、最短摘要模式执行 GET 数据对象，不可用于写入时钟或改变端口状态。

```bash
# 3) 离线核对：C/N0、可见星数、定位跳变、PVT 与多源授时一致性（合成 JSONL 输入）
python3 - <LOG_PATH> <OUT> <<'PY'
import json, sys, math
from collections import Counter, defaultdict

log_path, out_path = sys.argv[1:3]
rows = []
for line in open(log_path, encoding='utf-8', errors='replace'):
    line = line.strip()
    if not line:
        continue
    try:
        r = json.loads(line)
    except json.JSONDecodeError:
        continue
    if r.get('class') == 'TPV' or r.get('class') == 'SKY':
        rows.append(r)

findings = []
prev = None
cn0_by_epoch = defaultdict(list)
constellation_by_epoch = defaultdict(Counter)
for r in rows:
    if r.get('class') == 'SKY':
        sats = r.get('satellites', [])
        for s in sats:
            cn0 = s.get('cn')
            if isinstance(cn0, (int, float)):
                cn0_by_epoch[r.get('time')].append(cn0)
            constellation_by_epoch[r.get('time')][str(s.get('gnss', '<UNKNOWN>'))] += 1
    elif r.get('class') == 'TPV':
        lat, lon = r.get('lat'), r.get('lon')
        if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
            if prev is not None:
                dy = (lat - prev[0]) * 111320.0
                dx = (lon - prev[1]) * 111320.0 * math.cos(math.radians(lat))
                jump = math.hypot(dx, dy)
                dt = r.get('time')
                if jump > 500.0:  # 500 m 为可调整初始阈值，按场景基线设定
                    findings.append({'rule': 'position_jump', 'time': dt, 'jump_m': round(jump, 1)})
            prev = (lat, lon)

for t, vals in cn0_by_epoch.items():
    if len(vals) >= 4:
        spread = max(vals) - min(vals)
        if spread > 15.0:  # 同一时刻星座间 C/N0 离散度，需按设备基线调整
            findings.append({'rule': 'cn0_spread', 'time': t, 'min_dbhz': min(vals), 'max_dbhz': max(vals)})

with open(out_path, 'w', encoding='utf-8') as out:
    for f in findings:
        out.write(json.dumps(f, ensure_ascii=False) + '\n')
print(f'tpv_sky_records={len(rows)} findings={len(findings)} -> {out_path}')
PY
```

参数就地说明：`gpsd` JSON 的 `class=TPV` 含 `lat`/`lon`/`time`，`class=SKY` 含 `satellites[].cn`（C/N0，dB-Hz）与 `gnssId` 映射后的星座名（字段名按本机 `gpsd` 版本核对）；脚本用等距近似换算相邻定位跳变（500 m 为可调整初始阈值），并对同一时刻 C/N0 离散度（>15 dB-Hz）做初筛；脚本只做离线统计，不生成或发送任何射频信号。

## 预期输出或字段样例

`chronyc tracking` 合成样例（仅示意字段名与量级，非真实测量）：

```text
Reference ID    : <NTP_SERVER>
Stratum         : 2
System time     : 0.000<OFFSET> seconds slow of NTP time
Last offset     : +0.000<OFFSET> seconds
RMS offset      : 0.000<JITTER> seconds
Frequency       : <FREQ> ppm slow
```

离线核对合成样例：

```json
{"rule": "position_jump", "time": "2026-12-24T10:00:00Z", "jump_m": 842.3}
{"rule": "cn0_spread", "time": "2026-12-24T10:00:00Z", "min_dbhz": 24.0, "max_dbhz": 41.0}
```

字段口径（合成值，按接收机与授时服务核对）：

| 观测面 | 字段 | 用途与基线口径 |
| --- | --- | --- |
| 信号质量 | C/N0（dB-Hz）、`svId`、`gnssId`/星座、`signal_id`、`elevation`、`azimuth` | 同星座 C/N0 应随仰角平滑变化；全星座同步抬升/骤降、离散度异常或异常稳定值需结合遮挡与设备基线判断 |
| 卫星与几何 | 可见星数、`numsats`、`used_sats`、`hdop`/`pdop`、星座分布 | 可见星数与 DOP 在固定站点应稳定；遮挡导致星数下降时 DOP 同步升高，与「星数不变但定位突变」形态不同 |
| 定位与 PVT | `lat`、`lon`、`alt`、`speed`、`epx`/`epy`/`eph` 精度估计、`time`、`fix_mode` | 定位跳变、速度突变、精度估计与位置变化不自洽；与基站/Wi-Fi/惯性导航辅助 PVT 做一致性比对 |
| 多源授时 | GNSS 时间、NTP `Offset`/`Frequency`/`Reach`/`Jitter`/`Stratum`、PTP `offsetFromMaster`/`freq`/`portState` | 同一主机上 GNSS 与 NTP/PTP 偏差应落在设备与链路基线内；多源分歧先排查时钟源切换与网络抖动 |
| 环境与工单 | 遮挡/室内/城市峡谷标记、天线维护记录、固件版本、`<EVENT_ID>`（写卡时核对） | 作为误报排除与基线分层的必要上下文 |

## 失败或空结果判据

- `GPSD_UNAVAILABLE` 或 `gpspipe` 无 `TPV`/`SKY` 记录：`gpsd` 未运行、`<SERIAL_DEV>` 权限不足或接收机未锁定；空结果属采集缺口，不能判「无 GNSS 异常」。
- `PTP_UNAVAILABLE`：本机未运行 `ptp4l`/`pmc` 或无硬件时间戳支持，按覆盖缺口记录，改用 `chronyc` 与 GNSS 时间作双源比对。
- 室内/隧道/城市峡谷导致 C/N0 全星座下降、可见星数减少、HDOP 升高且无定位跳变：典型遮挡与多径，不是欺骗判据。
- 卫星数充足但 C/N0 在全星座呈现不自然的一致 plateau、或同一时刻不同星座间 C/N0 离散度持续超基线，仅作为**线索**；民用 L1 C/A 无电文认证时不能仅凭单一统计指标定性欺骗。
- 定位跳变阈值（示例 500 m）与 C/N0 离散度阈值（示例 15 dB-Hz）必须按站点、终端运动状态与接收机天线基线调整，禁止直接套用到移动端或无人机场景。
- 多源授时偏差可能来自 NTP 服务器变更、PTP 主钟倒换、网络拥塞或闰秒/时钟源切换；先核对 `chronyc sources` 与 PTP `portState` 再判异常。

## 对应事件与日志字段

- 接收机与授时守护进程事件号（NMEA 解析错误、天线开路、时钟源切换、PTP 端口状态变化）因设备与版本不同，**写卡时核对**；本卡统一以 `<EVENT_ID>` 占位。
- 归档路径占位符：`<LOG_PATH>`、`<OUT>`、`<GNSS_DEVICE>`、`<SERIAL_DEV>`、`<NTP_SERVER>`、`<PTP_IFACE>`。
- Drone/无人机侧防御核对（对应 `B-AUDIT-26` 与 OWASP Drone Security Cheat Sheet 思路）：仅在自有测试平台核对多源定位一致性（GNSS + 视觉/惯导/基站）、异常位置跳变告警与安全返航策略；不给出任何对第三方无人机或授时系统的诱骗参数。ATT&CK technique ID 写卡时核对。

## 规则方向与误报对照

- 规则方向：
  1. 定位跳变：固定站点或平稳运动状态下相邻 PVT 跳变超基线阈值，且精度估计未同步恶化；与基站/Wi-Fi/惯导辅助 PVT 交叉验证。
  2. C/N0 与星座异常：同一时刻各星座 C/N0 离散度、时间稳定性偏离基线；可见星数与星座组合突变但仰角遮挡未变化。
  3. PVT 一致性：定位变化与速度/航向/高度估计不一致，或 GNSS 时间相对 NTP/PTP 出现阶跃且无授时源切换工单。
  4. 多源授时偏移：GNSS、NTP、PTP 至少三源中某一源相对其余源持续偏移超阈值；按 `Stratum`/`Reach`/`portState` 排除源切换与网络抖动。
- 误报与调优：
  - 遮挡、多径、天线被建筑物/车辆遮挡、城市峡谷和恶劣天气是主要误报来源；把环境标记与 DOP、星数一起纳入分层基线。
  - 移动平台（车辆、无人机）存在正常高动态与遮挡恢复过程，固定站点阈值不可直接套用；按运动状态分别建基线。
  - 授时偏移须先排除 NTP/PTP 主钟切换、网络拥塞与闰秒公告；不要用单次偏移下结论。
  - 本卡**未连接天线、未运行接收机或授时服务、未验证规则命中**；任何物理层干扰/欺骗验证仅限屏蔽室或有线授权闭环，依据 [GNSS 信号与干扰欺骗机制](../机制长文/GNSS信号与干扰欺骗机制.md) 的边界执行。

## 来源与许可

- 来源：库内 [GNSS 信号与干扰欺骗机制](../机制长文/GNSS信号与干扰欺骗机制.md)（证据状态 `来源报告`，上游 `gps-sdr-sim`/`gnss-sdr` 静态核对与 OWASP Drone Security Cheat Sheet 对策，见 [上游原文/README.md](../机制长文/上游原文/README.md) 与 [SHA256SUMS.txt](../机制长文/上游原文/SHA256SUMS.txt)）；`gpsd` JSON 协议、`chrony` 与 linuxptp 工具手册口径。取得时间：2026-12-24。
- 许可：上游源码按其各自许可独立归档，不并入自写内容；本卡项目补写部分采用 MIT 许可。
- 适用条件：仅用于自有接收机与自管授时主机的只读遥测观测及基线设计；不发射 GNSS 同频信号、不操作无人机或第三方授时设施；具体字段以目标设备协议手册与工具版本核对。

## 证据状态

证据状态：文档核对。字段与观测方向对照库内机制长文与工具手册核对；未连接 GNSS 天线或 SDR、未运行 `gpsd`/`chrony`/`pmc` 采集真实遥测、未验证规则命中。
