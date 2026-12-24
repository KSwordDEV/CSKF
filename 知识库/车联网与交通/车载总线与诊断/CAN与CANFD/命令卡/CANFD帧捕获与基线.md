# CAN FD 帧只读捕获与基线核对（R-DEEP-076）

- 服务：CAN/CAN FD 总线只读监听与离线基线统计 ｜ 端口：不适用（Linux SocketCAN 接口） ｜ 动作：读取接口状态与错误计数、限时保存 `candump` 日志、离线统计 ID/帧类型/DLC/BRS/ESI/周期 ｜ 工具：`ip`（iproute2）、`candump`（can-utils 2023.03）、Python 3 ｜ 适用系统与版本：Linux + SocketCAN（内核需支持 CAN FD 与对应控制器驱动；can-utils 2023.03） ｜ 前提：仅限授权台架、隔离总线或经书面授权的离线设备；接口由现场运维预先配置为只读监听（`listen-only`）或接在只读分线/镜像端口，本卡不修改接口状态、不发送帧 ｜ 占位符：`<CAN_IFACE>`、`<SECONDS>`、`<CAN_LOG>`、`<ALLOWLIST_CSV>` ｜ 证据状态：文档核对

## 接口只读检查

`ip link show type can 2>/dev/null`
条件：开始采集前确认系统中可用的 CAN 接口名称与类型时使用。
作用：只读列出 CAN 类网络接口；接口名写入后续命令的 `<CAN_IFACE>`，未列出时不要猜测设备名。

`ip -details -statistics link show <CAN_IFACE>`
条件：需要记录采集前接口状态、位定时与错误计数基线时使用；采集结束后再执行一次对比增量。
作用：输出 `can state`（ERROR-ACTIVE/ERROR-WARNING/ERROR-PASSIVE/BUS-OFF）、`restart-ms`、`berr-counter tx/rx`、`bittiming` 等字段；`listen-only` 接口出现 ACK 错误计数属常见现象，需与物理总线状态一并核对。

`journalctl -k --no-pager | grep -Ei "can|bus-off|gs_usb|slcan|m_can" | tail -n 100`
条件：需要核对内核是否记录接口上下线、bus-off 或 USB-CAN 断开重连时使用。
作用：只读抽取近期 CAN 相关内核日志；具体驱动名随硬件变化，按本机 `lsusb`/`ethtool -i <CAN_IFACE>` 核对。

## 限时只读捕获

`timeout <SECONDS> candump -ta -L <CAN_IFACE> > <CAN_LOG>`
条件：接口已处于只读监听状态且只记录离线样本时使用；`<CAN_LOG>` 写隔离目录，记录起止时间与采样时长。
作用：`-ta` 使用绝对时间戳，`-L` 输出紧凑日志格式 `(ts) <iface> <id>#<data>`，CAN FD 帧用 `##<flags><data>`；`timeout` 到时自动停止，避免无限采集。

`timeout <SECONDS> candump -ta -x <CAN_IFACE> | head -n 50`
条件：需要人工查看少量帧的扩展格式、CAN FD flags/BRS/ESI 信息时使用；`head` 截断输出，完整证据仍以 `<CAN_LOG>` 为主。
作用：`-x` 显示扩展信息（含 rx/tx、brs、esi，具体格式随 can-utils 版本核对）；不要据此替代整段日志的统计。

## 离线基线统计

`python3 - <CAN_LOG> <<'PY'`
条件：已有 `candump -L` 日志、需要离线统计标识符与 CAN FD 特征时使用；脚本只读日志、不访问总线。
作用：解析经典帧 `ID#data` 与 CAN FD `ID##flagsdata`，按 ID 汇总帧数、帧类型、DLC/实际字节数、BRS/ESI 置位次数与间隔统计。
```python
import collections, re, sys

path = sys.argv[1]
# (ts) iface id#data 或 id##flagsdata；id 为 3 位标准帧或 8 位扩展帧。
pat = re.compile(r'^\((?P<ts>[0-9.]+)\)\s+(?P<iface>\S+)\s+(?P<id>[0-9A-Fa-f]{3,8})(?P<sep>##?)(?P<rest>\S+)\s*$')
rows = collections.defaultdict(list)
for line in open(path, encoding='utf-8', errors='replace'):
    m = pat.match(line.strip())
    if not m:
        continue
    is_fd = m.group('sep') == '##'
    rest = m.group('rest')
    flags = 0
    if is_fd:
        if len(rest) < 1:
            continue
        flags = int(rest[0], 16)
        payload = rest[1:].replace('.', '')
    else:
        payload = rest.replace('.', '')
    try:
        nbytes = len(bytes.fromhex(payload))
    except ValueError:
        continue
    rows[(m.group('id').upper(), is_fd)].append((float(m.group('ts')), nbytes, flags))

print('id        type  frames  bytes(dlc)        brs  esi  mean_dt_ms')
for (can_id, is_fd), items in sorted(rows.items()):
    n = len(items)
    dts = [items[i][0] - items[i - 1][0] for i in range(1, n) if items[i][0] > items[i - 1][0]]
    mean_ms = (sum(dts) / len(dts) * 1000.0) if dts else 0.0
    brs = sum(1 for _, _, f in items if f & 0x01)
    esi = sum(1 for _, _, f in items if f & 0x02)
    dlcs = sorted({b for _, b, _ in items})
    print(f"{can_id:<9} {'FD' if is_fd else 'CAN':4}  {n:6d}  {str(dlcs):16}  {brs:4d} {esi:4d}  {mean_ms:10.2f}")
PY
```
条件：`<CAN_LOG>` 为 `candump -L` 文本；flags 按 Linux `CANFD_BRS=0x01`、`CANFD_ESI=0x02`、`CANFD_FDF=0x04` 解释，其他位请按本机头文件核对；脚本仅按十六进制字符长度推断字节数，若日志含错误帧或异常行会跳过。
作用：输出每个 `(ID, 帧类型)` 的帧数、出现过的实际数据长度集合、BRS/ESI 计数与平均到达间隔，用于与正常基线对照。

`python3 - <CAN_LOG> <ALLOWLIST_CSV> <<'PY'`
条件：已整理授权 CAN ID 基线表（列 `can_id,frame_type,expected_period_ms,min_rate_hz,max_rate_hz,allowed_len`）且需要列出偏离项时使用。
作用：按 ID 与帧类型对照基线，输出未知 ID、长度不符与平均间隔偏离倍增的候选；结果需结合维保/联调记录人工复核，不自动判恶意。
```python
import collections, csv, re, sys

log_path, allow_path = sys.argv[1], sys.argv[2]
allow = {}
with open(allow_path, newline='', encoding='utf-8') as f:
    for r in csv.DictReader(f):
        allow[(r['can_id'].upper(), r['frame_type'].upper())] = r
pat = re.compile(r'^\((?P<ts>[0-9.]+)\)\s+\S+\s+(?P<id>[0-9A-Fa-f]{3,8})(?P<sep>##?)(?P<rest>\S+)\s*$')
seen = collections.defaultdict(list)
for line in open(log_path, encoding='utf-8', errors='replace'):
    m = pat.match(line.strip())
    if not m:
        continue
    key = (m.group('id').upper(), 'FD' if m.group('sep') == '##' else 'CAN')
    seen[key].append(float(m.group('ts')))
for key, ts in sorted(seen.items()):
    base = allow.get(key)
    if base is None:
        print(f"UNKNOWN {key[0]} {key[1]} frames={len(ts)}")
        continue
    dts = [ts[i] - ts[i - 1] for i in range(1, len(ts)) if ts[i] > ts[i - 1]]
    avg_ms = sum(dts) / len(dts) * 1000.0 if dts else 0.0
    exp = float(base['expected_period_ms'])
    if exp > 0 and (avg_ms < exp * 0.5 or avg_ms > exp * 1.5):
        print(f"PERIOD {key[0]} {key[1]} avg={avg_ms:.2f}ms expected={exp}ms")
PY
```
条件：`<ALLOWLIST_CSV>` 只含本台架授权 ID 与预期参数；无基线文件时不要运行本条，先只执行上一条统计建立基线。
作用：发现基线外 ID、周期偏离与非预期长度档位，供人工核对；采样时长过短或日志截断会导致平均间隔失真。

## 预期输出与失败分支

- 本卡未在物理 CAN/CAN FD 总线上执行；离线脚本的输出格式按 `candump -L` 字段与 Linux `canfd_frame` flags 设计，首次使用先用小样本核对。
- `Cannot find device "<CAN_IFACE>"` 或 `ip` 无 CAN 接口：接口名错误、驱动未加载或未创建接口；用 `ip link show type can` 与内核日志核对，不要自行创建/更改接口状态。
- `candump` 无输出：接口未 UP、处于不同网络命名空间、总线无节点或终端电阻/接线异常；先确认只读监听由授权人员配置，不要在未知总线上发送测试帧。
- `candump` 报 `ENOBUFS`/丢帧：帧率过高或用户态来不及接收，减少采集时长、增大 socket 缓冲或改用硬件记录仪；丢帧时不能据此断言周期稳定。
- 日志中出现 `##` 但 flags 不是 0–7 或长度不符合 0–8/12/16/20/24/32/48/64：可能为非 ISO FD、其他版本工具格式或日志截断，结合 `can.h` 注释与工具版本核对，不写入基线。
- `listen-only` 下出现大量 ACK 错误或 `berr-counter` 增长：旁路节点不应答导致，属于监听模式的预期现象；同时检查总线另一端节点与终端电阻。

## 对应检测观测

- 总线侧：异常 ID/周期、DLC 与长度突变、BRS/ESI 置位比例突变、错误帧/BusOff、错误计数增长；与 [CAN异常.md](../../../../射频检测卡/CAN异常.md) 的只读观测口径一致。
- 接口/主机侧：`candump`/`python3` 进程、日志文件写入、接口创建/删除与 `ip` 命令审计；证据样本应记录 `<CAN_IFACE>`、采样窗口、日志哈希与操作人。
- 物理安全：台架急停/执行器断开状态、监听分线方式与总线隔离；不要将含 VIN、定位、诊断密钥的原始帧外发。

## 来源与许可

- 工具与源码：`can-utils` v2023.03（commit `cfe41963f3425e9adb01a70cfaddedf5e5982720`，GPL-2.0-only 或 BSD-3-Clause，上游原文见 [上游原文/README.md](../上游原文/README.md)）；SavvyCAN（commit `39045e315d5993e406ddfce0295182cb221c87f9`，MIT）。`ip`/`journalctl` 为系统工具，按各自发行版许可。
- 标准参考：ISO 11898-1:2015（CAN/CAN FD 数据链路层）、ISO 11898-2:2016（高速 CAN 物理层）；标准原文未归档，字段语义以 `include/linux/can.h`、`error.h`、`netlink.h` 注释核对。
- 本文与脚本为本库补写（MIT）；仅用于授权台架/隔离设备的只读观测，不用于道路车辆或生产总线主动注入。
- 证据状态：`文档核对`（未执行物理总线捕获、未在真实日志上运行脚本）。
