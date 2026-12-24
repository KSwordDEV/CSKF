# ADAS 感知融合与执行器指令一致性只读观测卡（B-DEEP-069）

适用系统与版本：Linux SocketCAN（`iproute2`、can-utils `candump` 2020.x–2023.x/2025.x）离线抓包、授权台架 ADAS/AD 域控制器导出的决策 JSON/CSV 日志、Python 3.11+（仅标准库离线对齐脚本） ｜ 权限与前提：仅对自有或书面授权台架/封闭测试场地车辆操作；物理 CAN 接口须已由授权工程师设为 `listen-only` 或接在只读分线器/网关镜像口；决策日志通过只读诊断导出或离线介质复制获得；脚本只读取本地文件，不向总线发送任何帧 ｜ 完整命令：见「完整命令」节（接口计数只读查看、限时 `candump` 只读落盘、证据 SHA-256 固化、离线决策—CAN 指令对齐脚本 `python adas_align.py`） ｜ 预期输出或字段样例：`(ts) can0 123#...` 格式的 candump 行；决策日志 `ts_ms,feature,aeb_req,acc_active,obj_id,target_dist_m,rel_speed_mps,ego_speed_mps`；对齐脚本输出的 `aeb_without_can`、`can_without_decision`、`sensor_track_jump`、时间偏差与证据哈希 ｜ 失败或空结果判据：接口未启用 listen-only 时可能产生 ACK 干扰（立即停止）；`candump` 日志为空须先区分休眠/静默与接口断开；CAN ID/字节偏移为合成示例，未按 OEM DBC 核对前不得下「伪造指令」结论；无决策日志导出权限时只能做总线侧统计，不能证明决策与执行不一致 ｜ 对应事件与日志字段：无 Windows `<EVENT_ID>`；Linux 内核 `can`/`gs_usb` dmesg 与 `ip -s link` 计数、candump `(ts) iface id#data`、OEM ADAS 域控事件日志（AEB/ACC 状态机状态、目标跟踪 ID、时间戳、DTC `Uxxxx`/`Cxxxx` 码，`<EVENT_ID>` 按 OEM 日志字典核对）；字段详见末节 ｜ 来源与许可：库内 CAN 异常卡与 5 篇本地 arXiv 论文原文（各自论文版权/许可）、NIST SP 800-86（公有领域/美国政府出版物条款）、ISO/IEC 27037 与 UNECE R152（标准文本受版权保护仅引用编号）、项目补写脚本 MIT；取得 2026-12-24 ｜ 证据状态：静态摘录

本卡细化 B-RF-07（[车载 CAN 异常观察](../../../射频检测卡/CAN异常.md)），聚焦**多传感器感知一致性**与**ADAS 决策日志—CAN 执行指令对齐**。只读监听、离线对齐与证据固化，不提供 CAN 发送、重放或制动/转向写入步骤。配套异常分类与误报规则方向见 [检测映射.md](检测映射.md)。

## 适用系统与版本

- 采集侧：Linux 5.x/6.x 内核 SocketCAN（`can_raw`/`can`）、`iproute2`（`ip -details -statistics link`）、can-utils `candump`（`-ta` 绝对时间戳、`-L` 紧凑 log 格式）。CAN FD 在 `candump -L` 中以 `##` 分隔并带 1 位 flags 字符，解析时需与经典 CAN 的 `#` 区分。
- 日志侧：授权域控制器/数据记录器导出的 JSON Lines 决策日志（本卡字段名为建议规范，OEM 私有字段需映射）。时间基准必须统一到同一时钟源（gPTP/PTP 同步后的 TAI 或 Unix 秒），并记录时钟偏差上界。
- 分析侧：Python 3.11+ 标准库，离线运行；不需要安装 python-can，也不打开 SocketCAN socket。

## 权限与前提

- 权限：读取抓包文件和导出日志的普通用户即可运行离线脚本；读取物理 CAN 接口需由授权台架管理员预先配置监听模式，本卡**不执行** `ip link set ... up/down` 或 `cansend`/`canplayer`。
- 安全与合规边界：制动（AEB）、自适应巡航（ACC）与转向指令直接关联行车安全。禁止在开放道路、公共停车场或未隔离场地抓包测试后接入发送设备。记录位置坐标、车牌/VIN 与行人/车辆影像前须取得场地书面许可，归档前脱敏。
- 占位符：`<CAN_IF>`（如 `can0`）、`<SEC>`（抓包秒数）、`<CAN_LOG>`、`<DECISION_JSONL>`、`<MANIFEST_SHA256>`、`<AEB_CAN_ID>`（示例填 `123`，**合成值，须换成授权 DBC 中实际 AEB 指令帧 ID**）、`<OUT_DIR>`、`<START_TIME>`、`<END_TIME>`、`<LOG_PATH>`、`<EVENT_ID>`。
- 信号位偏移：本卡示例假定 `<AEB_CAN_ID>` 数据区第 1 字节 bit0 为 AEB 请求位（示例偏移 `byte0_bit0`），示例值仅用于说明判据；实际偏移、缩放因子（scale/offset）与字节序（Intel/Motorola）必须按 OEM DBC 核对，写卡未绑定具体车型 DBC。

## 完整命令

1. 只读查看接口状态与错误计数（间隔 10 秒对比增量，不改接口配置）：

```bash
# -details 显示 CAN 专有状态，-statistics 显示收发/错误/丢包计数；重复执行两次对比增量
ip -details -statistics link show <CAN_IF>
sleep 10
ip -details -statistics link show <CAN_IF>

# 内核日志中只读检索 CAN 接口 bus-off、USB-CAN 断连与驱动错误
journalctl -k --since "<START_TIME>" --until "<END_TIME>" --no-pager |
  grep -Ei "can|gs_usb|slcan|mcp25|bus-off" | head -n 100
```

2. 限时只读捕获（仅当 `<CAN_IF>` 已由授权工程师配置为 listen-only 时执行）与证据哈希固化：

```bash
# 限时 <SEC> 秒写入紧凑 log；重定向到 <OUT_DIR> 下，不覆盖已有证据文件
timeout <SEC> candump -ta -L <CAN_IF> > "<CAN_LOG>"

# 对原始 CAN 日志与导出的决策日志计算 SHA-256（Linux 证据固化）
sha256sum "<CAN_LOG>" "<DECISION_JSONL>" | tee "<MANIFEST_SHA256>"
```

Windows 取证工作站对只读复制的证据文件计算哈希（PowerShell）：

```powershell
# 只对本地副本计算哈希，不写回原介质；Algorithm 默认 SHA256 显式指定避免歧义
Get-FileHash -Algorithm SHA256 -Path "<CAN_LOG>","<DECISION_JSONL>" |
  Format-Table Path, Hash -AutoSize
```

3. 离线决策—CAN 指令与传感器一致性对齐脚本：将下面代码保存为 `<OUT_DIR>/adas_align.py` 后运行。

```bash
# 参数说明：--can-id 为十六进制 CAN ID（如 0x123），--window-ms 为决策与总线帧允许时间差（毫秒）
python3 "<OUT_DIR>/adas_align.py" \
  --can-log "<CAN_LOG>" \
  --decision-log "<DECISION_JSONL>" \
  --can-id <AEB_CAN_ID> \
  --window-ms 20
```

`adas_align.py`（本库补写，MIT；只读输入文件，异常时退出码非 0）：

```python
#!/usr/bin/env python3
"""离线对齐 ADAS 决策 JSONL 与 candump -L 日志；不打开 socket、不向总线发包。
输入：
  --can-log       candump -ta -L 文件，形如 (1700000000.123456) can0 123#0102...
  --decision-log  JSONL，每行含 ts_ms、aeb_req(0/1)、acc_active(0/1)，可选 target_dist_m、rel_speed_mps
  --can-id        十六进制 CAN ID 字符串（如 0x123），由 --help 提示按授权 DBC 替换
  --window-ms     匹配时间窗，默认 20 ms；示例假定第 1 字节 bit0 为 AEB 请求位
输出：JSON 汇总与最多 50 条异常样例；退出码 0=完成（含发现异常），1=参数/文件错误，2=证据哈希不符。
"""
import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

LINE_RE = re.compile(r"^\((\d+\.\d+)\)\s+(\S+)\s+([0-9A-Fa-f]+)#([0-9A-Fa-f]*)")


def sha256_file(path: Path) -> str:
    """流式计算文件 SHA-256；文件不可读时抛 OSError 交由 main 处理为退出码 1。"""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_can_frames(path: Path, target_id: int):
    """解析经典 CAN 行并提取第 1 字节 bit0；CAN FD/扩展格式行跳过并计数返回。"""
    hits, skipped = [], 0
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = LINE_RE.match(line.strip())
            if not m or int(m.group(3), 16) != target_id:
                continue
            # 经典 CAN 帧 1#xx；含非纯 hex 的 ## FD 头无法匹配 [0-9A-Fa-f]* 全串，这里校验偶数长度
            hexdata = m.group(4)
            if len(hexdata) < 2 or len(hexdata) % 2 != 0:
                skipped += 1
                continue
            ts_ms = float(m.group(1)) * 1000.0
            first_byte = int(hexdata[0:2], 16)
            # bit0 掩码 0x01：合成示例偏移，实车必须按 DBC 调整
            hits.append((ts_ms, first_byte & 0x01))
    return sorted(hits), skipped


def load_decisions(path: Path):
    """逐行解析 JSONL；跳过空行，非法 JSON 或缺 ts_ms 抛 ValueError（不静默吞格式错误）。"""
    rows = []
    with path.open("r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            if not line.strip():
                continue
            obj = json.loads(line)
            if "ts_ms" not in obj or "aeb_req" not in obj:
                raise ValueError(f"line {lineno}: missing ts_ms or aeb_req")
            rows.append(obj)
    return sorted(rows, key=lambda r: float(r["ts_ms"]))


def nearest_before(events, ts_ms, window_ms):
    """在已排序 (ts_ms, value) 列表中找 [ts-window, ts] 内最近一条；无则返回 None。"""
    best = None
    for t, val in events:
        if t > ts_ms:
            break
        if ts_ms - t <= window_ms:
            best = (t, val)
    return best


def analyze(can_events, decisions, window_ms):
    """输出三类计数：决策有请求但窗内无 CAN 位、CAN 位置位但窗内无决策、距离—相对速度积分跳变。"""
    aeb_can_on = [(t, v) for t, v in can_events if v == 1]
    aeb_without_can, sensor_jumps = [], []
    for d in decisions:
        ts = float(d["ts_ms"])
        if int(d.get("aeb_req", 0)) == 1:
            if not any(ts - t <= window_ms for t, _ in aeb_can_on if ts >= t):
                aeb_without_can.append({"ts_ms": ts, "reason": "aeb_req=1 without CAN bit in window"})
        # 相邻决策帧按相对速度积分预测距离：d_pred = d_prev + v_rel * dt_s
        # 注意单位与正方向约定（本例 target_dist 减小对应接近，rel_speed_mps 为正值接近速率）
        if "target_dist_m" in d:
            prev = getattr(analyze, "_prev", None)
            if prev and "target_dist_m" in prev and "rel_speed_mps" in prev:
                dt_s = (ts - float(prev["ts_ms"])) / 1000.0
                if 0.001 < dt_s < 1.0:
                    expected = float(prev["target_dist_m"]) - float(prev["rel_speed_mps"]) * dt_s
                    err = abs(float(d["target_dist_m"]) - expected)
                    # 1.5 m 为合成演示阈值，实际须按雷达测距误差与场景标定
                    if err > 1.5:
                        sensor_jumps.append({"ts_ms": ts, "dist_err_m": round(err, 3)})
            analyze._prev = d
    # CAN 侧置位：向前 window_ms 内找不到 aeb_req=1 的决策
    dec_on_ts = [float(d["ts_ms"]) for d in decisions if int(d.get("aeb_req", 0)) == 1]
    can_without_decision = [
        {"ts_ms": t} for t, _ in aeb_can_on
        if not any(0 <= t - dt <= window_ms for dt in dec_on_ts)
    ]
    return aeb_without_can, can_without_decision, sensor_jumps


def main() -> int:
    parser = argparse.ArgumentParser(description="离线 ADAS 决策与 CAN 指令一致性核对")
    parser.add_argument("--can-log", required=True)
    parser.add_argument("--decision-log", required=True)
    parser.add_argument("--can-id", required=True)
    parser.add_argument("--window-ms", type=float, default=20.0)
    parser.add_argument("--expected-can-sha256", default="")
    args = parser.parse_args()
    can_path, dec_path = Path(args.can_log), Path(args.decision_log)
    if not can_path.is_file() or not dec_path.is_file() or args.window_ms <= 0:
        print("input file missing or invalid window-ms", file=sys.stderr)
        return 1
    # 可选：核对证据清单中的 CAN 日志 SHA-256，防分析过程中文件被改动
    if args.expected_can_sha256:
        if sha256_file(can_path).lower() != args.expected_can_sha256.lower():
            print("evidence sha256 mismatch", file=sys.stderr)
            return 2
    try:
        can_events, skipped = load_can_frames(can_path, int(args.can_id, 16))
        decisions = load_decisions(dec_path)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"parse failed: {exc}", file=sys.stderr)
        return 1
    a_no_c, c_no_a, jumps = analyze(can_events, decisions, args.window_ms)
    summary = {
        "can_frames_matched": len(can_events),
        "can_frames_skipped_short": skipped,
        "decision_rows": len(decisions),
        "aeb_without_can_count": len(a_no_c),
        "can_without_decision_count": len(c_no_a),
        "sensor_track_jump_count": len(jumps),
        "samples": (a_no_c + c_no_a + jumps)[:50],
        "note": "bit offset and thresholds are synthetic; verify against authorized DBC before attribution",
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

参数说明：`--can-id` 按 DBC 中 AEB 请求帧 ID 以 `0x` 前缀传入；`--window-ms` 默认 20 ms 为示例值，需结合总线周期（常见 10/20/50 ms）、网关转发延迟与日志时钟偏差设定；`--expected-can-sha256` 可填 `sha256sum` 得到的哈希用于复核完整性。脚本返回 0 只代表分析完成，不代表「无异常」；异常数量看 JSON 中的 `*_count` 字段。

## 预期输出或字段样例

合成示例（所有数值、CAN ID 均为说明性格式，不对应任何真实车型）：

```text
(1766566800.012345) can0 123#0100000000000000
(1766566800.032412) can0 123#0000000000000000
```

```json
{"ts_ms": 1766566800012.3, "feature": "AEB", "aeb_req": 1, "acc_active": 0, "obj_id": 17, "target_dist_m": 12.4, "rel_speed_mps": 8.2, "ego_speed_mps": 15.0}
{"ts_ms": 1766566800032.5, "feature": "AEB", "aeb_req": 0, "acc_active": 0, "obj_id": 17, "target_dist_m": 12.2, "rel_speed_mps": 7.9, "ego_speed_mps": 14.9}
```

脚本汇总样例（合成）：

```json
{
  "can_frames_matched": 120,
  "can_frames_skipped_short": 0,
  "decision_rows": 600,
  "aeb_without_can_count": 1,
  "can_without_decision_count": 0,
  "sensor_track_jump_count": 2,
  "samples": [{"ts_ms": 1766566800012.3, "reason": "aeb_req=1 without CAN bit in window"}],
  "note": "bit offset and thresholds are synthetic; verify against authorized DBC before attribution"
}
```

## 失败或空结果判据

- `Permission denied` / `Cannot find device "can0"`：接口未接入、驱动未加载或权限不足；交给台架管理员核对 `ip link show type can`，**不要**为排查而改接口模式或尝试发送测试帧。
- `<CAN_LOG>` 为空或 `can_frames_matched=0`：先查接口 `state` 是否为 `DOWN`/`BUS-OFF`、抓包是否覆盖车辆上电/功能开启时段、`--can-id` 是否写错进制或匹配了错误通道（网关路由后的总线与原始传感器总线 CAN ID 可能不同）。空结果不等于功能正常。
- `parse failed`（退出码 1）：JSONL 字段名与脚本假设不符（例如 OEM 用 `timestamp_us` 而非 `ts_ms`），或时间单位混用秒与毫秒（相差 1000 倍会让时间窗匹配全部失败）。先对齐单位与时区/时钟源再运行。
- 大量 `can_without_decision`：可能是决策日志采样率低（如日志 10 Hz、CAN 50 Hz）、日志按变化才记录（on-change）而非周期落盘，或丢包。先核对两侧采样策略，不要直接把差异计数当作注入攻击。
- `evidence sha256 mismatch`（退出码 2）：原始文件在固化后被修改或拷错文件；停止分析并重新从只读介质复制，追查中间副本来源。
- DBC 未知或加密信号：现代车型部分执行帧带 CRC/E2E/SecOC 认证或滚动计数器，原始字节 bit 直接比较会产生误报；此时只保留 CAN ID 级速率/DLC 统计（见 [车载 CAN 异常观察](../../../射频检测卡/CAN异常.md)），把信号级对齐放到 OEM 授权工具或已验证 DBC 环境中完成。

## 对应事件与日志字段

本场景主要使用车载总线、域控应用日志与 Linux 主机日志，无固定 Windows `<EVENT_ID>`；如通过 Windows 日志采集代理转发，`<EVENT_ID>` 按具体转发产品（如自定义事件源）核对。

| 来源 | 日志位置 / `<LOG_PATH>` | 关键字段 | 说明 |
| --- | --- | --- | --- |
| candump 只读捕获 | `<CAN_LOG>` | `ts`（Unix 秒小数）、`iface`、`can_id`（3 位或 8 位 hex）、`sep`（`#`/`##`）、`data_hex` | CAN FD 需额外解析 `flags`；离线脱敏时记录 VIN/位置相关字节哈希而非明文 |
| SocketCAN 接口状态 | `ip -details -statistics link show <CAN_IF>` | `can state`、`restart-ms`、`berr-counter tx/rx`、`RX/TX packets/errors/dropped` | `berr-counter` 或 `dropped` 持续增长提示物理层干扰或用户态采集丢帧 |
| Linux 内核日志 | `journalctl -k`（`<LOG_PATH>` 持久化位置如 `/var/log/kern.log`） | 文本关键字 `can`、`gs_usb`、`bus-off`、`slcan` | 无数字 `<EVENT_ID>`；记录 USB-CAN 适配器断开重连时间点用于排除采集中断 |
| ADAS/AD 域控决策日志（OEM 导出） | `<DECISION_JSONL>`（或 `<OEM_LOG_PATH>`） | `ts_ms`（或 `timestamp_ns`）、`feature`（`AEB`/`ACC`/`ELK`）、`state`（状态机：`standby`/`active`/`intervention`/`fault`）、`aeb_req`、`brake_decel_req_mps2`、`acc_active`、`obj_id`、`target_dist_m`、`rel_speed_mps`、`lateral_offset_m`、`ego_speed_mps`（轮速融合值）、`yaw_rate`、`steer_angle`、`<EVENT_ID>`（OEM 事件码） | OEM 字段名与枚举需查对应软件版本诊断手册；`obj_id` 跟踪编号在不同帧间的稳定时间本身是感知连续性指标 |
| 底盘执行/轮速反馈 CAN 信号 | `<CAN_LOG>` 经授权 DBC 解码 | 实际纵向减速度、制动压力、4 轮轮速、ESC/EPB 状态、驾驶员制动踏板 override 位 | 必须与 AEB 请求区分「请求发出」与「执行器实际响应」：驾驶员主动踩刹车或 ESP 介入时 override 位可解释请求撤销 |
| 时钟同步状态 | 台架 gPTP/PTP 守护进程日志（如 `ptp4l`） | `offset`（ns）、`path delay`、时间源跳变告警 | 若决策日志与抓包机时钟偏移超过时间窗，跨源对齐结论无效；须在同一时间源或已知偏移下重算 |

证据保全清单：① 原始介质只读副本与哈希清单；② 采集拓扑图（总线通道、镜像口/分线器位置、DBC 版本与 SHA-256）；③ 车辆/台架软件版本、标定参数版本与维护记录（区分已声明 OTA 或标定变更）；④ 时钟同步偏差记录；⑤ 脱敏映射表单独加密保管，正文只写 `<VIN_REDACTED>`。

## 来源与许可

- 本地库内引用：
  - [车载 CAN 异常观察](../../../射频检测卡/CAN异常.md)（B-RF-07，项目补写 MIT）：SocketCAN 状态字段、`candump -L` 格式、NRC 与错误计数口径。
  - 相邻论文原文（位于 [上游原文/传感器欺骗与对抗](../传感器欺骗与对抗/上游原文/) 同级归档目录，逐篇链接见 [检测映射.md](检测映射.md)）：Robust Physical-World Attacks on Deep Learning Models（arXiv:1707.08945）、Adversarial Sensor Attack on LiDAR-based Perception in Autonomous Driving（arXiv:1907.06826）、Temporal Consistency Checks to Detect LiDAR Spoofing Attacks on Autonomous Vehicle Perception（arXiv:2106.07833）、Millimeter-Wave Automotive Radar Spoofing（arXiv:2205.06567）、You Can't See Me: Physical Removal Attacks on LiDAR-based Autonomous Vehicles Driving Frameworks（arXiv:2210.09482）。版权归原作者/出版方所有，按其 arXiv 提交许可条款引用，**不并入自写 MIT 代码**。
- 标准与官方资料（标准正文受版权保护，未归档全文，仅引用编号与官方门户）：
  - NIST SP 800-86, *Guide to Integrating Forensic Techniques into Incident Response*（NIST，2006），<https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nbtspecialpublication800-86.pdf>；美国政府作品，公有领域/以 NIST 出版说明为准；用于哈希固化、原始证据与工作副本分离原则。
  - ISO/IEC 27037:2012（电子证据识别、收集、获取与保全指南），官方目录 <https://www.iso.org/>；版权归 ISO/IEC，仅作流程框架引用。
  - UN Regulation No. 152（Advanced Emergency Braking Systems, AEBS）与 UN Regulation No. 79（Steering Equipment）的 UNECE 官方页面入口 <https://unece.org/transport/vehicle-regulations>；AEBS 性能与信号说明参照法规文本，具体版本与修订序列写卡时核对，文本受 UNECE 版权条款约束。
  - can-utils（<https://github.com/linux-can/can-utils>，GPL-2.0-only / Linux syscall note）：仅核对 `candump -L` 与 `-ta` 参数语义，未在本机连接硬件运行。
- 自写部分（本卡脚本 `adas_align.py`、字段表与判据文字）为项目补写，采用 MIT 许可；阈值与 CAN 位偏移均为合成示例，适用条件仅限授权隔离台架/封闭场地离线复核，未实车、未连接物理 CAN 硬件、未实跑脚本于真实总线数据。
- 取得时间：2026-12-24。
- 证据状态：静态摘录（对照本地 CAN 卡片、arXiv 论文原文与上述标准/工具文档整理；未在靶场或实车执行命令，未验证检测命中率）。
