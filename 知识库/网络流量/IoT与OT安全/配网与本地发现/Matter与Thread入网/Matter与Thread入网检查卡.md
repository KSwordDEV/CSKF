# Matter 与 Thread 入网窗口观测检查卡

适用系统与版本：Matter 1.4 Core Spec（connectedhomeip `v1.4.2.0` 实现口径）、Thread 1.4（OpenThread `thread-reference-20250612` 实现口径）、Zigbee 3.0 信任中心入网；观测端为 Linux（systemd `journalctl`、`grep`、`tshark` 4.4+、Python 3.11+ 标准库），日志来自已授权的 Matter 控制器/设备、OpenThread Border Router（如 `otbr-agent`）与 Zigbee 信任中心管理面 ｜ 权限与前提：自有或书面授权设备/隔离射频环境；只读导出与离线分析日志，**禁止**开启配网窗口、写入 DAC/NOC、修改 Thread/Zigbee 网络密钥或执行入网重放/仿冒 ｜ 完整命令：见 `## 完整命令`（`journalctl` 导出与关键字筛选、孤立网络 mDNS `_matterc._udp`/`_matter._tcp` 离线抓包核对、Python 日志时间线汇总窗口/证明失败/未完成 Joiner 会话） ｜ 预期输出或字段样例：窗口开启/关闭事件计数、`kBusy`/`InvalidCommand` 次数、`AttestationVerificationResult` 与 NOC 校验结果计数、`kJoinerEventConnected`/`kJoinerEventEnd` 配对、Joiner 未结束会话数、`permit-join` 窗口外请求计数 ｜ 失败或空结果判据：生产构建可能关闭详细日志或编译掉设备证明日志；加密会话负载不可读；缺少 Thread 802.15.4 抓包设备时只能看 Border Router/控制器日志；空日志不能推断「无入网事件」 ｜ 对应事件与日志字段：无固定 Windows `<EVENT_ID>`；日志 `<LOG_PATH>` 中 `event_type`（自定义 `matter.commissioning`/`thread.joiner`/`zigbee.permit_join`，写卡时核对）、`window_state`、`window_sec`、`discriminator`、`fabric_id`、`node_id`、`attestation_result`、`nocsr_result`、`joiner_id`、`join_event`、`permit_join`；抓包字段 `dns.qry.name`（`_matterc._udp`/`_matter._tcp`） ｜ 来源与许可：Matter 1.4/CSA 公开页、connectedhomeip v1.4.2.0（Apache-2.0）、Thread 1.4/Thread Group 公开页、OpenThread（BSD-3-Clause）与库内归档源码；自写部分 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

本卡对应防守条目 `B-DEEP-007`（深化 `R-RF-10` 单卡）。机制与源码行号见 [README.md](README.md)，上游原文见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。Matter/HAP 配对事件字段映射见 [配对事件检测映射.md](../../App设备云信任链/HAP与Matter配对信任链/配对事件检测映射.md)（`B-DEEP-012`），只读配对检查命令见 [配对只读检查卡.md](../../App设备云信任链/HAP与Matter配对信任链/配对只读检查卡.md)，跨协议解析能力见 [消费级IoT协议检测映射.md](../../资产检测与流量观测/消费级IoT协议检测映射.md)。本卡聚焦入网窗口时间线、DAC/NOC 验证结果与 Thread/Zigbee 入网事件，不重复其机制正文。

## 适用系统与版本

- **Matter（1.4；connectedhomeip v1.4.2.0）**：入网窗口由 `AdministratorCommissioning` 集群打开与关闭，超时上下限与 PAKE 校验器由实现校验；窗口已开返回 `kBusy`，超时越界返回 `InvalidCommand`。设备证明链为 PAA→PAI→DAC 加 CD 签名与本次 attestation nonce/challenge；操作凭证链为委托人签发 NOC，绑定 `<FABRIC_ID>`/`<NODE_ID>` 并绑定 DAC 公钥签名的 CSR。
- **Thread 1.4（OpenThread `thread-reference-20250612`）**：Commissioner 通过 Steering Data 引导 Joiner；`SignalJoinerEvent` 上报 Joiner 信息与 `kJoinerEventConnected`/`kJoinerEventEnd`；`mJoinerExpirationTimer` 与 `mJoinerSessionTimer` 控制加入窗口与会话超时。Border Router 日志通常由 `otbr-agent` 服务输出。
- **Zigbee 3.0**：信任中心 `permit-join` 窗口内允许设备加入并分发网络密钥/链路密钥；规范全文未随库归档，本卡只按管理面窗口与加入事件做观测字段设计，不引用条款原文。
- **观测边界**：Thread 802.15.4 帧默认不在以太网镜像中；若需要链路层抓包，须在隔离环境使用专用 802.15.4 sniffer，不在本卡提供。Matter UDP 端口、Zigbee 管理日志字段名随控制器实现变化，写卡时核对。

## 权限与前提

- 仅读取授权控制器、Border Router、信任中心与网关导出的日志；日志先做脱敏，不落盘 `<PASSCODE>`、`<PSKd>`、网络密钥、私钥、完整二维码引导串或证书私钥。
- 抓包仅限授权隔离网段/虚拟设备；不向 Matter/Thread/Zigbee 网络发送入网请求、伪造证书或重放成交。
- 占位符：`<START_TIME>`、`<END_TIME>`、`<LOG_PATH>`（导出的 JSONL/文本日志）、`<MATTER_APP_UNIT>`、`<OTBR_UNIT>`、`<ZIGBEE_UNIT>`、`<VLAN_IFACE>`、`<WINDOW_SEC>`、`<PCAP_FILE>`、`<DEVICE_DISCRIMINATOR>`、`<FABRIC_ID>`、`<NODE_ID>`、`<JOINER_ID>`、`<EVENT_ID>`。

## 完整命令

1. 只读导出日志并筛选 Matter/Thread/Zigbee 入网关键行（Linux 观测端；单元名按现场 `systemctl list-units` 替换）：

```bash
# 1) Border Router / Thread 日志（只读，-o short-iso 保留时间戳）
journalctl -u <OTBR_UNIT> --since "<START_TIME>" --until "<END_TIME>" --no-pager -o short-iso 2>/dev/null \
  | tee <EVID_DIR>/otbr_<ASSET_ID>.log \
  | grep -Ei 'Joiner|Commissioner|Steering|kJoinerEvent|discerner|expire|timeout' | tail -n 200

# 2) Matter 控制器/应用日志（只读）
journalctl -u <MATTER_APP_UNIT> --since "<START_TIME>" --until "<END_TIME>" --no-pager -o short-iso 2>/dev/null \
  | tee <EVID_DIR>/matter_<ASSET_ID>.log \
  | grep -Ei 'OpenCommissioningWindow|OpenBasicCommissioningWindow|kBusy|InvalidCommand|Attestation|NOC chain|FabricId|NodeId|FAILED|Error' | tail -n 200

# 3) Zigbee 信任中心/网关日志（单元名与字段按实现核对）
journalctl -u <ZIGBEE_UNIT> --since "<START_TIME>" --until "<END_TIME>" --no-pager -o short-iso 2>/dev/null \
  | tee <EVID_DIR>/zigbee_<ASSET_ID>.log \
  | grep -Ei 'permit.?join|join|leave|key|network' | tail -n 200

# 4) 已有 JSONL 导出日志的离线筛选（不连设备）
grep -Ei 'OpenCommissioningWindow|AttestationVerificationResult|NOC chain validation|kJoinerEvent' <LOG_PATH> | head -n 200
```

2. 隔离网段 Matter mDNS 发现窗口被动核对（只在授权镜像口抓包，不发探测；字段名以 `tshark -G fields` 核对）：

```bash
# Matter 配网/操作服务 mDNS 名称通常以下划线开头（_matterc._udp、_matter._tcp，写卡时按版本核对）
tshark -i <VLAN_IFACE> -f "udp port 5353" -a duration:<WINDOW_SEC> -w <PCAP_FILE>
tshark -r <PCAP_FILE> -Y 'dns.qry.name contains "_matter"' -T fields \
  -e frame.time_epoch -e ip.src -e dns.qry.name -e dns.qry.type 2>/dev/null \
  | sort | uniq -c | sort -nr | head -n 40
```

3. 把控制器、Border Router、信任中心与抓包时间线汇总成窗口计数（保存为 `<COMM_WINDOW_SCRIPT>` 后执行 `python3 <COMM_WINDOW_SCRIPT> <LOG_PATH>`；输入为合并导出的文本或 JSONL，字段名按现场映射）：

```python
# comm_window_check.py：离线统计入网窗口与证明/加入事件（只读，输出聚合 JSON）
import json
import re
import sys

# 模式来自上游源码已核对字符串与管理员日志常见文本；每条在部署前按本机日志样例复验
PATTERNS = {
    "window_open": re.compile(r"Open(Basic)?CommissioningWindow"),
    "window_busy": re.compile(r"kBusy|ClusterSpecificFailure"),
    "window_invalid_timeout": re.compile(r"InvalidCommand"),
    "attestation_failed": re.compile(r"AttestationVerificationResult[^a-zA-Z]*k(?!Success)|VerifyAttestationInformation.*fail|Attestation.*fail", re.I),
    "noc_chain_failed": re.compile(r"Failed NOC chain validation|NOC chain validation successful", re.I),
    "joiner_connected": re.compile(r"kJoinerEventConnected|Joiner.*connected", re.I),
    "joiner_end": re.compile(r"kJoinerEventEnd|Joiner.*end", re.I),
    "joiner_timeout": re.compile(r"mJoinerExpirationTimer|joiner.*expire|joiner.*timeout", re.I),
    "permit_join": re.compile(r"permit.?join", re.I),
    "key_update": re.compile(r"network.?key|key update|link.?key", re.I),
}

def main(path):
    counts = {k: 0 for k in PATTERNS}
    unclassified_lines = 0
    jsonl_rows = 0
    sample_kinds = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for lineno, raw in enumerate(fh, 1):
            line = raw.strip()
            if not line:
                continue
            # 若是 JSONL，只看 text/message/event 等字符串字段，避免把密钥值当证据输出
            text = line
            if line.startswith("{"):
                try:
                    row = json.loads(line)
                    jsonl_rows += 1
                    text = " ".join(str(row.get(k, "")) for k in ("event", "event_type", "message", "MESSAGE", "msg", "error"))
                except json.JSONDecodeError:
                    pass
            hit = False
            for key, rx in PATTERNS.items():
                if rx.search(text):
                    counts[key] += 1
                    hit = True
                    if len(sample_kinds) < 30:
                        sample_kinds.append({"line": lineno, "kind": key})
            if not hit and re.search(r"commission|joiner|attestation|permit", text, re.I):
                unclassified_lines += 1
    result = {
        "jsonl_rows": jsonl_rows,
        "counts": counts,
        "unfinished_joiner_candidates": max(0, counts["joiner_connected"] - counts["joiner_end"]),
        "unclassified_relevant_lines": unclassified_lines,
        "line_samples_meta_only": sample_kinds,
        "interpretation_hint": "窗口外 window_open 或 kBusy 聚簇需核对操作人与工单；attestation_failed/noc_chain_failed 应关联设备样机与时钟基线",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python comm_window_check.py <LOG_PATH>")
    main(sys.argv[1])
```

参数就地说明：`journalctl -u <UNIT> --since/--until` 按时间窗只读导出；`-o short-iso` 保留可读时区时间；`tshark -Y 'dns.qry.name contains "_matter"'` 只过滤发现服务名，未匹配只说明当前抓包窗口无该查询；Python 脚本只输出计数与行号元数据，不输出原始日志行，避免泄露证书/口令/密钥；模式表需按现场日志实际文本调整。

## 预期输出或字段样例

以下为合成聚合输出（数值与行号均为构造示例）：

```json
{
  "jsonl_rows": 0,
  "counts": {
    "window_open": 2,
    "window_busy": 1,
    "window_invalid_timeout": 0,
    "attestation_failed": 1,
    "noc_chain_failed": 2,
    "joiner_connected": 3,
    "joiner_end": 2,
    "joiner_timeout": 1,
    "permit_join": 4,
    "key_update": 1
  },
  "unfinished_joiner_candidates": 1,
  "unclassified_relevant_lines": 4,
  "line_samples_meta_only": [
    {"line": 118, "kind": "window_open"},
    {"line": 420, "kind": "attestation_failed"}
  ],
  "interpretation_hint": "窗口外 window_open 或 kBusy 聚簇需核对操作人与工单；attestation_failed/noc_chain_failed 应关联设备样机与时钟基线"
}
```

日志字段合成样例（字段名示意，真实文案随实现与构建变化）：

```text
2026-12-24T02:10:01Z matter-app: OpenCommissioningWindow discriminator=<DEVICE_DISCRIMINATOR> window_sec=<WINDOW_SEC> result=ok
2026-12-24T02:10:04Z matter-app: OpenCommissioningWindow result=kBusy
2026-12-24T02:10:07Z matter-app: VerifyAttestationInformation AttestationVerificationResult=kSuccess FabricId=<FABRIC_ID> NodeId=<NODE_ID>
2026-12-24T02:10:08Z matter-app: NOC chain validation successful FabricId=<FABRIC_ID> NodeId=<NODE_ID>
2026-12-24T02:10:12Z otbr: kJoinerEventConnected joiner_id=<JOINER_ID> discerner=<DISCRIMINATOR>
2026-12-24T02:10:30Z otbr: kJoinerEventEnd joiner_id=<JOINER_ID> reason=complete
```

## 失败或空结果判据

- **日志没有任何入网行**：应用/固件未启用该日志级别、编译时移除了证明日志、日志被轮转或未覆盖 `<START_TIME>`–`<END_TIME>`；先核对 `journalctl -u <UNIT>` 单元是否存在与日志级别，再判定覆盖缺口，不写「无入网事件」。
- **只有 `kBusy`/`InvalidCommand`**：已开窗口重复点击、自动化重试或窗口配置错误；它们本身是协议正常拒绝，不代表攻击，需与操作人、工单和 `window_open` 时间线关联。
- **`attestation_failed > 0` 但无 `AttestationVerificationResult` 细分**：不同实现日志输出字段不同，脚本模式可能只命中 `FAIL`；先看原始日志中 `VerifyAttestationInformation` 返回码，再区分测试 PAA/CD、设备时钟过期、证书链断裂或 VID/PID 不匹配。
- **`unfinished_joiner_candidates > 0`**：可能是弱射频/电池休眠导致重连、Joiner 会话超时或脚本只识别 Connected 而未识别 End（模式漏配）；用 Border Router 原始日志与 Steering Data 广播交叉核对，不直接判为恶意入网。
- **抓包无 `_matter` 查询**：VLAN/镜像口未覆盖、mDNS 在另一广播域、窗口未覆盖或设备用单播/已缓存应答；空抓包不能证明「无配网窗口」。
- **Thread 802.15.4 无可见数据**：以太网镜像通常看不到 MeshCoP/Joiner 帧；没有专用 sniffer 时只能用 Border Router 日志与 `kJoinerEvent*` 字段，记录覆盖限制。
- **Zigbee 字段缺失**：不同信任中心/网关日志字段差异大，`permit-join` 文本可能为本地语言或仅管理面事件；按现场日志重新映射字段后再统计。

## 对应事件与日志字段

本卡无固定 Windows 事件 ID；日志源为控制器/设备应用日志、`journalctl` 导出与隔离网段 mDNS 抓包。`<LOG_PATH>` 代表导出的 JSONL/文本文件，`<EVENT_ID>` 为实际自定义事件名（写卡时核对）。

| 数据源与路径占位符 | 事件类型 / `<EVENT_ID>` | 关键字段 | 用途与注意 |
| --- | --- | --- | --- |
| Matter 控制器/设备日志 `<LOG_PATH>` | 自定义 `matter.commissioning.window`、`matter.attestation`（写卡时核对） | `time`、`window_state`（open/close）、`window_sec`、`discriminator`、`result`（ok/kBusy/InvalidCommand）、`attestation_result`、`fabric_id`、`node_id`、`vid`、`pid`、`paa_skid`、`dac_issuer` | 设备证明链检查 PAA→PAI→DAC、CD 签名与 VID/PID、attestation nonce/challenge 与 NOCSR；日志不记 `<PASSCODE>` 或私钥 |
| OpenThread Border Router 日志 `<LOG_PATH>` | 自定义 `thread.joiner`（写卡时核对） | `time`、`join_event`（connected/end）、`joiner_id`、`discerner`、`steering_hash_indexes`、`session_timer_expired`、`result` | 建立 Steering Data 广播 → Joiner Connected → 会话 End/过期时间线；`Otbr agent` 单元名按现场核对 |
| Zigbee 信任中心/网关日志 `<LOG_PATH>` | 自定义 `zigbee.permit_join`、`zigbee.join`（写卡时核对） | `time`、`permit_join`（true/false 或秒数）、`eui64`、`parent`、`rejoin`、`network_key_update`、`result` | 只记录窗口起止、设备 EUI-64 与密钥更新事件，不记录网络密钥值 |
| mDNS 抓包/标准化日志 `<LOG_PATH>` | 自定义 `mdns.query`（Matter 发现） | `frame.time_epoch`、`ip.src`、`dns.qry.name`（`_matterc._udp`、`_matter._tcp`，按版本核对）、`dns.qry.type` | 核对入网窗口内是否有发现服务广播；`tshark` 字段名以 `-G fields` 为准 |
| 802.15.4 专用 sniffer（可选）`<LOG_PATH>` | 自定义 `thread.meshcop` 或 `zigbee.beacon`（写卡时核对） | `channel`、`pan_id`、`ext_src`、`frame_type`、`join_request` | 仅在隔离环境配置；没有 sniffer 时在报告中注明覆盖缺口 |

## 规则方向与误报基线

- **窗口基线**：按资产记录正常入网时间段、允许的操作账号/控制器、`window_sec` 上下限、允许的 `<DEVICE_DISCRIMINATOR>`/厂商 VID/PID 清单、Zigbee permit-join 允许时长与关闭动作。
- **规则方向**：
  1. 非计划窗口出现 `window_open`（`OpenCommissioningWindow`/`OpenBasicCommissioningWindow`）或 Zigbee `permit_join=true`，或窗口超过基线仍未关闭（管理面日志与工单比对）。
  2. 同一资产短时间 `window_busy`/`InvalidCommand` 聚合，或窗口内 `attestation_failed` 连续出现，尤其同一 `discriminator` 多次失败（证书链/VID-PID/测试证书或异常重试）。
  3. `joiner_connected` 与 `joiner_end` 不匹配持续增长，或同一窗口出现多个未知 `<JOINER_ID>`/discerner 并发（异常入网尝试/射频重试）。
  4. NOC 校验失败突增、同一 `<NODE_ID>` 出现在多个 `<FABRIC_ID>` 或非常规 Fabric 新增（需结合配对事件与证书字段）。
- **误报边界**：用户重复点击与超时重试、弱射频/电池设备反复唤醒、开发样机使用测试 PAA/CD 或测试 Fabric、设备时钟偏移导致证书有效期失败、固件恢复出厂后重新配网都会命中；先按资产角色（开发/生产）与校准时钟、配网工单区分，再告警。
- **ATT&CK**：本卡只写入网观测与基线，不凭猜测填 Technique ID；**写卡时核对**具体行为与最终编号。

## 来源与许可

- Matter 官方公开页（<https://csa-iot.org/all-solutions/matter/>，CSA）与 connectedhomeip `v1.4.2.0`（标签对象 `06523c22640ceb8b89f9a11ff2325a4481a178a3`，<https://github.com/project-chip/connectedhomeip>，Apache-2.0），库内 [DefaultDeviceAttestationVerifier.cpp](上游原文/connectedhomeip-v1.4.2.0/src/credentials/attestation_verifier/DefaultDeviceAttestationVerifier.cpp)、[DeviceAttestationConstructor.cpp](上游原文/connectedhomeip-v1.4.2.0/src/credentials/DeviceAttestationConstructor.cpp)、[CHIPCertFromX509.cpp](上游原文/connectedhomeip-v1.4.2.0/src/credentials/CHIPCertFromX509.cpp)、[AdministratorCommissioningLogic.cpp](上游原文/connectedhomeip-v1.4.2.0/src/app/clusters/administrator-commissioning-server/AdministratorCommissioningLogic.cpp) 等独立归档。
- Thread 官方页（<https://www.threadgroup.org/What-is-Thread/Thread-Benefits>，Thread Group）与 OpenThread `thread-reference-20250612`（标签对象 `0a46eb7a0b4230ca9fc7f10609f70da5d6925a7f`，<https://github.com/openthread/openthread>，BSD-3-Clause），库内 [joiner.cpp](上游原文/openthread-thread-reference-20250612/src/core/meshcop/joiner.cpp)、[commissioner.cpp](上游原文/openthread-thread-reference-20250612/src/core/meshcop/commissioner.cpp)、[joiner_router.cpp](上游原文/openthread-thread-reference-20250612/src/core/meshcop/joiner_router.cpp) 独立归档。
- Zigbee 3.0：规范全文未随库归档，本卡只按公开的信任中心 permit-join 入网流程做管理面观测字段设计，具体条款与字段名称以取得正版规范/设备厂商文档核对。
- 工具文档：Wireshark/TShark 文档（<https://www.wireshark.org/docs/>，GPL-2.0-or-later）、systemd `journalctl(1)`（<https://www.freedesktop.org/software/systemd/man/>，LGPL-2.1-or-later 文档按上游声明）；库内材料：[README.md](README.md)（R-DEEP-008 机制拆解）、[配对事件检测映射.md](../../App设备云信任链/HAP与Matter配对信任链/配对事件检测映射.md)、[配对只读检查卡.md](../../App设备云信任链/HAP与Matter配对信任链/配对只读检查卡.md)、[消费级IoT协议检测映射.md](../../资产检测与流量观测/消费级IoT协议检测映射.md)；待办来源 `BLUE-HANDOFF.md` 条目 `B-DEEP-007`。
- 取得时间与版本：2026-12-24；上游源码与规范公开页按库内归档版本核对，未在控制器/设备/隔离射频环境执行日志导出或抓包。
- 许可与适用条件：本卡自写文字与脚本采用 MIT；上游源码、规范页面与文档沿用各自许可，独立归档部分不并入 MIT。仅用于自有授权 Matter/Thread/Zigbee 设备的入网审计与日志字段核对；不构成对第三方设备或射频环境的测试授权。

## 证据状态

文档核对。基于库内归档 connectedhomeip/OpenThread 源码、机制正文与既有配对检测映射核对；未运行 Matter/Thread/Zigbee 控制器或设备，未执行抓包与日志采集，脚本和规则模式需在隔离环境按现场日志验证。
