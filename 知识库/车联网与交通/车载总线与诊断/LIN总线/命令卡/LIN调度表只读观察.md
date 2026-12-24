# LIN 调度表只读观察（R-DEEP-077）

- 服务：LIN 总线只读监听、调度表配置核对与字段统计 ｜ 端口：不适用（LIN 逻辑电平由逻辑分析仪或支持 LIN 的接口采样；`sllin` 以 CAN 网络设备暴露） ｜ 动作：只读解析 PCLIN 调度表、用 `tshark` 统计 LIN 封装记录字段、用 `sigrok-cli`/`candump` 做被动采样 ｜ 工具：`tshark`（Wireshark）、Python 3、`sigrok-cli`（可选，物理层）、`candump`（可选，`sllin` 接口） ｜ 适用系统与版本：Linux x86-64；Wireshark 含 packet-lin 的版本；can-utils 2023.03；sigrok-cli 0.7.2（可选） ｜ 前提：仅限自有台架、隔离总线或书面授权离线设备；被动监听/只读文件，不发送 LIN 帧头、诊断请求或唤醒信号；物理采样前确认探头耐压与共地 ｜ 占位符：`<PCLIN_XML>`、`<LIN_CAPTURE>`、`<DRIVER>`、`<CHANNELS>`、`<SAMPLE_RATE>`、`<SAMPLES>`、`<CAPTURE_FILE>`、`<RX_CHANNEL>`、`<SL_LIN_IFACE>` ｜ 证据状态：文档核对

## 配置只读解析

`python3 - <PCLIN_XML> <<'PY'`
条件：需要离线核对 PCLIN 配置中的 LIN 波特率、主从状态、调度表顺序与帧配置时使用；只读 XML，不连接转换器或总线。
作用：按 `linux-lin` 的 `linc_parse_xml.c` 元素名读取 `Baudrate`、`Master_Status`、`Scheduler_Entries/Entry` 与 `Frame_Configuration`，输出调度项的时间与 LIN ID。
```python
import sys, xml.etree.ElementTree as ET

path = sys.argv[1]
root = ET.parse(path).getroot()
lin = root.find('.//LIN')
if lin is None:
    print('LIN section not found')
    sys.exit(1)
print('Baudrate:', (lin.findtext('Baudrate') or '').strip())
print('Master_Status:', (lin.findtext('Master_Status') or '').strip())
sched = lin.find('Scheduler_Entries')
if sched is not None:
    print('Scheduler entries:', sched.attrib.get('Count', '?'))
    for i, e in enumerate(sched.findall('Entry')):
        # Entry 文本为 LIN ID，Time 属性为调度间隔（单位按配置工具手册核对）。
        print(f"  {i}: time={e.attrib.get('Time')} id={ (e.text or '').strip() }")
frames = lin.find('Frame_Configuration')
if frames is not None:
    print('Frame_Configuration entries:', len(frames.findall('Frame')))
PY
```
条件：`<PCLIN_XML>` 为 PCLIN XML 文件（样例结构见 `上游原文/linux-lin/lin_config/examples/master_slave.pclin`）；不同版本转换器可能使用其他节点名，解析失败时先核对 XML。
作用：只读列出调度表的项顺序与间隔、LIN 波特率、主从状态和帧配置数量；调度时间单位、是否按毫秒解释需按 PCAN-LIN 文档核对，不能把样例值直接当成标准 LIN 调度表约束。

## 抓包字段统计（LIN 封装记录）

`tshark -r <LIN_CAPTURE> -Y 'lin' -T fields -E separator=, -e frame.number -e frame.time_epoch -e lin.frame_id -e lin.frame_parity -e lin.checksum_type -e lin.checksum`
条件：已有 Wireshark LIN 封装格式的捕获文件且需要只读统计帧 ID、奇偶与校验和类型时使用；该格式不是原始 UART/LIN 电平，需先由逻辑分析仪/接口解码或导出。
作用：输出每条 LIN 记录的 ID（6 位）、parity 位、checksum_type（Classic/Enhanced）与 checksum；时间戳为封装记录时间，分析调度抖动时要确认时间源与精度。

`tshark -r <LIN_CAPTURE> -Y 'lin.errors.parity_error || lin.errors.checksum_error || lin.errors.framing || lin.errors.no_slave_response' -T fields -E separator=, -e frame.number -e frame.time_epoch -e lin.frame_id -e lin.errors.parity_error -e lin.errors.checksum_error -e lin.errors.framing -e lin.errors.no_slave_response`
条件：需要单独筛出 LIN 错误标志记录时使用；字段名以本机 Wireshark 的 `packet-lin` 版本为准（`tshark -G fields | grep 'lin\.'`）。
作用：列出帧头奇偶错误、校验和错误、帧格式错误与无响应记录，供与已知调度表、从节点在线状态和授权维保窗口对照。

`python3 - <LIN_CSV> <<'PY'`
条件：先把上一条 `tshark` 的 `-T fields` 输出重定向为 CSV 文件 `<LIN_CSV>`，再用本脚本离线统计；只读文件，输出不含真实车辆标识。
作用：解析 CSV（至少含 `frame.time_epoch`、`lin.frame_id`，可选 `lin.frame_parity`），按 ID 汇总帧数、平均间隔，并按 `misc/lin-parity/lin-id-parity.c` 的公式检查 P0/P1 是否一致。
```python
import collections, csv, sys

P0 = lambda x: (x ^ (x >> 1) ^ (x >> 2) ^ (x >> 4)) & 1
P1 = lambda x: (~((x >> 1) ^ (x >> 3) ^ (x >> 4) ^ (x >> 5))) & 1
rows = collections.defaultdict(list)
for r in csv.DictReader(open(sys.argv[1], encoding='utf-8', errors='replace')):
    fid = r.get('lin.frame_id', '').strip()
    ts = r.get('frame.time_epoch', '').strip()
    if not fid or not ts:
        continue
    try:
        x, t = int(fid, 0), float(ts)
    except ValueError:
        continue
    parity_ok = True
    p = r.get('lin.frame_parity', '').strip()
    if p:
        try:
            expected = ((P1(x) & 1) << 7) | ((P0(x) & 1) << 6)
            parity_ok = int(p, 0) == expected
        except ValueError:
            parity_ok = False
    rows[x & 0x3F].append((t, parity_ok))
print('id  frames  mean_interval_ms  parity_mismatch')
for fid, items in sorted(rows.items()):
    dts = [items[i][0] - items[i - 1][0] for i in range(1, len(items)) if items[i][0] > items[i - 1][0]]
    avg = sum(dts) / len(dts) * 1000.0 if dts else 0.0
    bad = sum(1 for _, ok in items if not ok)
    print(f"{fid:02X}  {len(items):6d}  {avg:16.2f}  {bad:5d}")
PY
```
条件：`<LIN_CSV>` 为从 `tshark ... -T fields -E separator=, -e frame.time_epoch -e lin.frame_id -e lin.frame_parity ...` 导出的文件；`lin.frame_parity` 字段的位排布以 Wireshark 版本与抓包封装为准，不一致时先用小样本核对。
作用：按 ID 给出帧数、平均出现间隔与 PID 奇偶不匹配计数；间隔只反映封装记录到达时间，不等于物理 slot 抖动测量。

## 物理层与 sllin 接口只读采样（可选）

`sigrok-cli -L | grep -Ei 'uart|lin'`
条件：已连接逻辑分析仪或使用 demo 驱动、需要确认可用的 UART/LIN 解码器与采样配置前执行；仅列能力，不采集总线。
作用：核对本机 `sigrok-cli` 是否提供 `uart`/`lin` 解码器及硬件驱动名称；若没有专用 `lin` 解码器，按 UART（19200 8N1）观察字节流与 break 形态，再离线核对。

`sigrok-cli -d <DRIVER> -C <CHANNELS> -c samplerate=<SAMPLE_RATE> --samples <SAMPLES> -o <CAPTURE_FILE>`
条件：探头已按被测 LIN 电平安全接入、采集时长受限且写入隔离目录时使用；`<SAMPLE_RATE>` 需满足 LIN 最小位宽与 break 测量精度，`<SAMPLES>` 由采样时长换算。
作用：被动采样并保存原始波形，不驱动总线；被测信号电压必须在逻辑分析仪输入范围内，探头接地不良会造成错误判读。

`sigrok-cli -i <CAPTURE_FILE> -P uart:baudrate=19200:rx=<RX_CHANNEL> -A uart`
条件：已有离线采样文件且需要查看 UART 字节与帧结构时使用；`<RX_CHANNEL>` 按实际接线填写，波特率按被测 LIN 总线配置（常见默认 19200）。
作用：按 19200 8N1 解码采样文件中的 UART 字节；break/Sync `0x55`/PID 的物理宽度需结合原始波形手动核对，UART 解码器不直接验证 LIN 校验和。

`candump -ta -x <SL_LIN_IFACE>`
条件：现场已有 `sllin` 驱动并已在授权台架/只读旁路暴露 LIN 网络设备时使用；只读监听，不向 `<SL_LIN_IFACE>` 发送帧。
作用：查看 `sllin` 以 CAN 网络设备格式暴露的 LIN 帧（ID 取低 6 位，带驱动定义的扩展标志）；`-ta` 使用绝对时间戳，`-x` 显示扩展信息，格式随 can-utils 版本核对。

## 预期输出与失败分支

- 本卡未连接 LIN 总线或逻辑分析仪；Python 解析脚本与 `tshark` 字段基于归档源码与 Wireshark `packet-lin` 定义设计，首次使用需用小样本对照字段输出。
- `<PCLIN_XML>` 解析不到 `LIN` 节点或 `Entry`：检查 XML 命名空间、转换器型号与配置版本；不同工具使用不同字段名时不要强行套用。
- `tshark` 无 `lin.*` 字段：确认抓包文件是 Wireshark LIN 封装格式且本机版本包含 packet-lin；原始 UART 采样需先用逻辑分析仪/接口转换，不能直接交给 LIN 解析器。
- 无响应、framing、parity/checksum 错误大量出现：先核对波特率、Sync 测量、探头接地、上拉电阻与从节点休眠状态；诊断请求 `0x3C`/`0x3D` 在授权维保窗口内属正常。
- 采样文件波形固定/全高阻：检查通道、地线、探头耐压与信号电平；逻辑分析仪采样率不足导致解码错位时提高采样率或延长采集。
- `candump` 无设备或报文：确认 `sllin` 是否已由授权人员加载并 `ip link` 配置；本卡不执行 `insmod`、`ldattach` 或接口创建。

## 对应检测观测

- LIN 总线侧：PID 奇偶错误、校验和类型/值异常、无响应与 framing 错误、调度顺序/间隔偏离、`0x3C`/`0x3D` 非维保窗口活跃、休眠/唤醒事件频率；字段定义见 [机制与源码拆解.md](../机制与源码拆解.md)。
- 主机侧：`sigrok-cli`、`tshark`、`candump`、`lin_config` 进程与输出文件；`sllin` 模块加载/卸载、`sllin0` 接口与内核日志；证据记录采样窗口、配置哈希与操作人。
- 物理侧：台架供电/急停/执行器断开状态；不要外发含车辆 VIN、诊断数据或密钥的原始波形。

## 来源与许可

- `linux-lin`：commit `98d86acb69e2030e9ad8c1537df07a70ad4173c9`（GPL-2.0-or-later，源文件头声明；仓库无顶层 LICENSE 文件，标准许可文本见 `上游原文/linux-lin/GPL-2.0-or-later.txt` 说明）；Wireshark `packet-lin`：commit `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`（GPL-2.0-or-later）。上游原文见 [上游原文/README.md](../上游原文/README.md)。
- `can-utils` 2023.03（GPL-2.0-only 或 BSD-3-Clause）、`sigrok-cli` 0.7.2（GPL-3.0-or-later，按发行版）、`tshark`/Wireshark（GPL-2.0-or-later）为外部工具，按各自许可使用；本文与解析脚本为本库补写（MIT）。
- LIN 2.2A / ISO 17987 标准原文未归档；break 宽度、诊断帧校验和例外与调度时间精度写卡时按标准核对。
- 证据状态：`文档核对`（未连接 LIN 总线、未运行上述工具采集真实数据）。
