# UDS 只读诊断脚本（R-DEEP-080）

语言/运行时：Python 3.11+（核心校验与解析仅用标准库 `argparse`、`json`、`re`、`struct`、`sys`、`time`） ｜ 平台与架构：Linux x86_64/aarch64（SocketCAN `vcan`）及支持 Python `virtual` 总线的桌面平台 ｜ 依赖与版本：仅实发模式需 `udsoncan` 1.x（源码按 v1.26.1 核对）、`python-can-isotp` 2.x（v2.0.7 核对）与 `python-can` 4.x；本卡不对 3.x 旧版 isotp 接口作保证 ｜ 前提与权限：隔离台架 ECU 或本机虚拟总线，禁止道路车辆；SocketCAN `vcan` 需预先 `ip link add dev vcan0 type vcan` 并 `up`（需 root 建链，脚本本身普通用户运行）；不得把 `can0` 等物理口写入参数 ｜ 动作：默认干跑只生成只读请求计划与 JSON 报告；加 `--send` 后仅允许 defaultSession `10 01`、按 DID 读 `22`、按状态掩码读故障码 `19 02`，并解析正/负响应 ｜ 占位符：`<TX_ID>`、`<RX_ID>`、`<DID>`、`<OUT_JSON>`、`<CHANNEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡脚本保存为 `uds_readonly_bench.py`（UTF-8 无 BOM），用于在隔离实验台上复核 UDS 读取链路与响应格式，机制依据见 [机制与源码拆解](../机制与源码拆解.md)，异常信号对应 [检测映射](../检测映射.md)。

脚本在代码层面做了三重防越界约束：

1. **接口白名单**：`bustype` 只能是 `virtual`（python-can 进程内虚拟总线）或 `socketcan` 且通道名严格匹配 `^vcan[0-9]+$`；拒绝 `can0`、`slcan*`、`pcan*` 等一切物理接口。
2. **服务白名单**：原始载荷仅放行 `10 01`（默认会话）、`22`（每包 1–8 个 2 字节 DID、长度为奇数且 ≥3）与 `19 02 <MASK>`（3 字节）；脚本没有 0x27 安全访问、0x31 例程、0x34–0x37 刷写/上传、0x14 清故障码、0x2E 写 DID、0x11 ECU 复位或 OBD Mode 04 的入口。
3. **默认干跑**：不传 `--send` 时不导入任何第三方总线库、不打开任何接口，只输出待发送请求字节与参数快照，便于审阅变更。

`udsoncan` 默认配置 `exception_on_negative_response=True`（仓库 `udsoncan/configs.py` `default_client_config`），若不改配置会把 NRC 当异常抛出；脚本将其显式改为 `False`，同时保留对 `TimeoutException`、`InvalidResponseException`、`UnexpectedResponseException` 的捕获，因为 [client.py](../上游原文/udsoncan/udsoncan/client.py) L2216 起的 `send_request` 在超时与响应不匹配时不受上述开关控制、仍直接 `raise`。注意本卡第 3 段代码内引用的相对路径指仓库文档上下文，拼接脚本后无文件引用依赖。

## 占位符与校验

| 占位符 | 示例默认值 | 命令行参数 | 说明 |
| --- | --- | --- | --- |
| `<TX_ID>` | `0x7E0` | `--tx-id` | 测试仪 → ECU 的 CAN ID（11 位常规物理寻址示例，按台架修改） |
| `<RX_ID>` | `0x7E8` | `--rx-id` | ECU → 测试仪的 CAN ID |
| `<DID>` | `0xF190` | `--did`（可重复，最多 8 个） | 只读 DID，0–0xFFFF；默认仅读一个示例 VIN DID，长度按台架核对 |
| `<OUT_JSON>` | `./uds_readonly_report.json` | `--out-json` | JSON 报告输出路径 |
| `<CHANNEL>` | `vbench_ro` / `vcan0` | `--channel` | `virtual` 下为逻辑总线名；`socketcan` 下必须形如 `vcan0` |

校验：python3 -m py_compile <FILE>

`<FILE>` 为把下述四段代码按序原样拼合保存的 `uds_readonly_bench.py`。语法检查通过后执行纯标准库自检 `python3 <FILE> --selftest`（不访问总线、不需要第三方包），预期输出 `selftest ok` 且退出码 0。本批编写环境 Python 3.12.13 已实际执行 `py_compile` 与 `--selftest` 通过；未安装 `udsoncan`/`isotp`/`can` 的实机链路未运行，故证据状态仍为 `文档核对`。

### 1. 常量、接口白名单与 UDS 服务白名单校验

本段定义退出码、NRC 与 DTC 状态位常量表（取自 `ResponseCode.py` 与 `dtc.py` `get_byte_as_int()` 位掩码），并实现总线接口、CAN ID 与 UDS 原始载荷三重纯函数校验，不依赖第三方包。

```python
# uds_readonly_bench.py 第 1/4 段：常量、接口白名单与 UDS 服务白名单校验
# 用途：提供不依赖第三方库的接口范围检查、CAN ID 解析与只读 UDS 载荷白名单。
import argparse
import json
import re
import struct
import sys
import time

# 退出码：0 成功，1 参数/范围拒绝，2 自检失败，3 总线或依赖运行失败
RC_OK, RC_ARG, RC_SELFTEST, RC_RUNTIME = 0, 1, 2, 3


class ScopeError(ValueError):
    """参数越出只读台架边界时抛出；调用方映射为退出码 1。"""


# NRC 名称表：与 udsoncan v1.26.1 ResponseCode.py 中常用码值一致，便于离线标注
NRC_NAMES = {
    0x10: "GeneralReject",
    0x11: "ServiceNotSupported",
    0x12: "SubFunctionNotSupported",
    0x13: "IncorrectMessageLengthOrInvalidFormat",
    0x22: "ConditionsNotCorrect",
    0x24: "RequestSequenceError",
    0x31: "RequestOutOfRange",
    0x33: "SecurityAccessDenied",
    0x35: "InvalidKey",
    0x36: "ExceedNumberOfAttempts",
    0x37: "RequiredTimeDelayNotExpired",
    0x78: "RequestCorrectlyReceived_ResponsePending",
    0x7E: "SubFunctionNotSupportedInActiveSession",
    0x7F: "ServiceNotSupportedInActiveSession",
}

# DTC 状态字节位掩码：按 dtc.py get_byte_as_int() 的权威位定义（非其文档字符串措辞）
DTC_STATUS_BITS = (
    (0x01, "test_failed"),
    (0x02, "test_failed_this_operation_cycle"),
    (0x04, "pending"),
    (0x08, "confirmed"),
    (0x10, "test_not_completed_since_last_clear"),
    (0x20, "test_failed_since_last_clear"),
    (0x40, "test_not_completed_this_operation_cycle"),
    (0x80, "warning_indicator_requested"),
)


def check_interface(bustype, channel):
    """只允许 python-can virtual 或 Linux vcanN；任何物理接口名抛 ScopeError。"""
    bus = str(bustype or "").strip().lower()
    chan = str(channel or "").strip()
    # virtual 总线仅在本机进程/虚拟通道内工作，不接触物理 CAN 控制器
    if bus == "virtual" and 0 < len(chan) <= 64:
        return bus, chan
    # SocketCAN 物理口常为 can0/can1，slcan/pcan 等适配器一律拒绝
    if bus == "socketcan" and re.fullmatch(r"vcan[0-9]+", chan):
        return bus, chan
    raise ScopeError("interface must be 'virtual' or socketcan channel matching ^vcan[0-9]+$")


def parse_can_id(text):
    """把 '0x7E0' 或十进制字符串解析为标准 11 位 CAN ID（0x000..0x7FF）。"""
    try:
        value = int(str(text), 0)
    except ValueError as exc:
        raise ScopeError("invalid CAN ID: %s" % text) from exc
    if not (0x000 <= value <= 0x7FF):
        raise ScopeError("CAN ID out of 11-bit range: 0x%X" % value)
    return value


def validate_raw_uds(payload):
    """返回 (是否允许, 原因码)；只放行 defaultSession、0x22 读 DID 与 0x19 02 读 DTC。"""
    if not isinstance(payload, (bytes, bytearray)) or len(payload) == 0:
        return False, "empty_payload"
    data = bytes(payload)
    # 会话服务仅放行 10 01；带子功能写、编程会话与安全状态变更一律拒绝
    if data == b"\x10\x01":
        return True, "default_session"
    # 22 后必须是偶数个整字节 DID（2 字节一个），且单次不超过 8 个 DID
    if data[0] == 0x22 and len(data) >= 3 and len(data) % 2 == 1:
        count = (len(data) - 1) // 2
        return (True, "read_did") if count <= 8 else (False, "too_many_dids")
    # 19 02 仅允许固定 3 字节（SID + reportDTCByStatusMask + statusMask），不含 0x14 清除
    if len(data) == 3 and data[0] == 0x19 and data[1] == 0x02:
        return True, "read_dtc_by_status_mask"
    return False, "sid_or_subfunction_not_readonly"
```

条件：仅使用 Python 3.11+ 标准库；单独运行第 1 段不会产生任何 I/O。
检测/噪声：纯内存计算，无网络、无 CAN 帧、无文件写入事件。

### 2. 响应纯解析、只读计划生成与命令行参数

本段实现 UDS 正负响应解析（含 `0x50` P2/P2* 时序、`0x62` DID 回显、`0x59 02` 四字节 DTC 记录步长）和固定只读步骤序列生成。解析只读取字节偏移，不调用 `udsoncan` 的 `Dtc` 类，因此可在未装第三方包的环境直接自检。

```python
# uds_readonly_bench.py 第 2/4 段：响应纯解析、只读计划生成与命令行参数
# 用途：把完整 UDS 响应字节串解析为结构化字典，并生成默认会话 + 读 DID + 读 DTC 计划。


def decode_status_byte(status):
    """把 1 字节 DTC status 展开成置位名称列表，供 JSON 报告直接阅读。"""
    return [name for bit, name in DTC_STATUS_BITS if status & bit]


def parse_uds_response(payload, expected_sid=None):
    """解析完整 UDS 载荷（含 SID），返回 kind/service_id/nrc/data 等字段；不抛非预期异常。"""
    out = {"raw_hex": payload.hex().upper(), "length": len(payload), "expected_sid": expected_sid}
    if len(payload) < 1:
        out.update(kind="invalid", reason="empty_payload")
        return out
    sid = payload[0]
    # 否定响应固定格式 7F <原SID> <NRC>；小于 3 字节视为格式残缺
    if sid == 0x7F:
        if len(payload) < 3:
            out.update(kind="invalid", reason="short_negative_response")
            return out
        req_sid, nrc = payload[1], payload[2]
        out.update(kind="negative", service_id=req_sid, nrc="0x%02X" % nrc,
                   nrc_name=NRC_NAMES.get(nrc, "UnknownNRC"),
                   unexpected_service=(expected_sid is not None and req_sid != expected_sid))
        return out
    # 肯定响应 SID 应等于请求 SID + 0x40；同时核对是否等于调用方预期 SID
    service_id = sid - 0x40 if sid >= 0x40 else None
    out.update(kind="positive", sid=sid, service_id=service_id,
               unexpected_service=(expected_sid is not None and sid != (expected_sid + 0x40) & 0xFF))
    body = payload[1:]
    # 0x50：子功能回显 1B + P2(2B, ms) + P2*(2B, 10ms)，与 DiagnosticSessionControl.py L108-114 一致
    if service_id == 0x10:
        if len(body) < 5:
            out.update(kind="invalid", reason="short_session_response")
            return out
        p2_raw, p2s_raw = struct.unpack(">HH", body[1:5])
        out.update(session_subfunction=body[0], p2_s=round(p2_raw / 1000.0, 4),
                   p2_star_s=round(p2s_raw * 10 / 1000.0, 4))
    # 0x62：DID 高字节、低字节回显后接数据记录
    elif service_id == 0x22:
        if len(body) < 2:
            out.update(kind="invalid", reason="short_read_did_response")
            return out
        out.update(did="0x%04X" % ((body[0] << 8) | body[1]), did_data_hex=body[2:].hex().upper(),
                   did_data_len=len(body) - 2)
    # 0x59：子功能回显 + statusAvailabilityMask + N*(3B DTC + 1B status)
    elif service_id == 0x19 and len(body) >= 1 and body[0] == 0x02:
        if len(body) < 2:
            out.update(kind="invalid", reason="short_dtc_response")
            return out
        records, pos = [], 3
        full = payload[3:]
        count = len(full) // 4
        for idx in range(count):
            off = pos + idx * 4
            dtc24 = int.from_bytes(payload[off:off + 3], "big")
            st = payload[off + 3]
            records.append({"dtc_24bit": "%06X" % dtc24, "status_byte": "0x%02X" % st,
                            "status_flags": decode_status_byte(st)})
        out.update(subfunction="0x02", status_availability_mask="0x%02X" % payload[2],
                   dtc_records=records, dtc_count=count, trailing_bytes=len(full) % 4)
    else:
        out["data_hex"] = body.hex().upper()
    return out


def build_plan(dids, dtc_mask):
    """构造固定只读序列：10 01 -> 每个 DID 一条 22 -> 19 02 <mask>；全程过白名单复核。"""
    if len(dids) > 8:
        raise ScopeError("at most 8 DIDs per run")
    items = [{"kind": "default_session", "payload": b"\x10\x01", "sid": 0x10}]
    for did in dids:
        if not (0 <= did <= 0xFFFF):
            raise ScopeError("DID out of range: %s" % did)
        items.append({"kind": "read_did", "payload": bytes([0x22]) + struct.pack(">H", did), "sid": 0x22})
    items.append({"kind": "read_dtc", "payload": bytes([0x19, 0x02, dtc_mask]), "sid": 0x19})
    for it in items:
        ok, why = validate_raw_uds(it["payload"])
        if not ok:
            raise ScopeError("generated payload rejected by allowlist: %s" % why)
    return items


def parse_args(argv):
    """解析命令行参数；默认干跑，只有显式 --send 才进入实发函数。"""
    ap = argparse.ArgumentParser(description="Read-only UDS bench client (virtual/vcan only)")
    ap.add_argument("--interface", default="virtual", help="virtual or socketcan (vcanN only)")
    ap.add_argument("--channel", default="vbench_ro", help="<CHANNEL>: vbench_ro or vcan0")
    ap.add_argument("--bitrate", type=int, default=500000, help="bitrate for socketcan")
    ap.add_argument("--tx-id", default="0x7E0", help="<TX_ID> hex or decimal 11-bit CAN ID")
    ap.add_argument("--rx-id", default="0x7E8", help="<RX_ID> hex or decimal 11-bit CAN ID")
    ap.add_argument("--did", action="append", default=None, help="<DID> 0..0xFFFF, repeatable (max 8)")
    ap.add_argument("--dtc-mask", default="0xFF", help="statusMask for 19 02 (default 0xFF)")
    ap.add_argument("--stmin", type=int, default=20, help="ISO-TP FC STmin byte 0..127 (ms)")
    ap.add_argument("--blocksize", type=int, default=8, help="ISO-TP FC blocksize (0..255)")
    ap.add_argument("--timeout", type=float, default=2.0, help="per-request overall timeout seconds")
    ap.add_argument("--out-json", default="./uds_readonly_report.json", help="<OUT_JSON> path")
    ap.add_argument("--send", action="store_true", help="actually transmit on allowed bench bus")
    ap.add_argument("--selftest", action="store_true", help="run pure-stdlib selftest and exit")
    return ap.parse_args(argv)
```

条件：`parse_uds_response` 输入为完整 UDS 载荷（ISO-TP 重组后字节，不含 CAN 帧 PCI 头）。
检测/噪声：纯函数解析，不触发总线流量；若输入含截断记录，`trailing_bytes` 字段保留余数字节数供排查。

### 3. 懒加载第三方总线栈与只读执行器

本段只在 `--send` 时导入 `can`、`isotp`、`udsoncan`，组装 `isotp.CanStack`（ISO-TP v2 自带接收线程）与 `PythonIsoTpConnection`。`udsoncan` 配置显式关闭负响应/无效响应/非预期响应主动抛异常标志（`client.py` L2216 实现中负响应分支仍受 `exception_on_negative_response` 控制，而超时与无效响应仍抛异常，故外层统一 `try/except` 兜底记录）。

注意 `isotp` 参数 `params["stmin"]` 直接作为流控帧第 3 字节上线（见 [protocol.py](../上游原文/python-can-isotp/isotp/protocol.py) `_make_flow_control`），因此这里限制为 `0..127`（即毫秒编码区），避免误写 `0xF1` 以上的百微秒编码。每条请求结束后 sleep 50 ms 作为台架温和间隔；整个会话固定为默认会话，不发送 TesterPresent 维持非默认会话。

```python
# uds_readonly_bench.py 第 3/4 段：懒加载第三方总线栈与只读执行器
# 用途：在允许的总线接口上按固定只读计划发送请求并收集解析结果与异常摘要。


def execute_bench(cfg, plan):
    """打开允许的台架总线与 ISO-TP/UDS 栈，顺序执行 plan；返回结果列表。仅在 --send 时调用。"""
    try:
        import can
        import isotp
        import udsoncan
        from udsoncan import services
        from udsoncan.configs import default_client_config
        from udsoncan.connections import PythonIsoTpConnection
    except ImportError as exc:
        raise RuntimeError("missing runtime dependency (can/isotp/udsoncan): %s" % exc) from exc

    # 基于上游默认配置复制，避免修改全局默认字典
    uds_cfg = dict(default_client_config)
    uds_cfg["exception_on_negative_response"] = False
    uds_cfg["exception_on_invalid_response"] = False
    uds_cfg["exception_on_unexpected_response"] = False
    uds_cfg["request_timeout"] = cfg["timeout"]
    uds_cfg["p2_timeout"] = min(1.0, cfg["timeout"])
    uds_cfg["p2_star_timeout"] = 5.0
    uds_cfg["standard_version"] = 2020

    isotp_params = {
        "stmin": cfg["stmin"],
        "blocksize": cfg["blocksize"],
        "wftmax": 0,
        "tx_data_length": 8,
        "max_frame_size": 4095,
        "can_fd": False,
        "listen_mode": False,
    }
    address = isotp.Address(
        addressing_mode=isotp.AddressingMode.Normal_11bits,
        txid=cfg["tx_id"],
        rxid=cfg["rx_id"],
    )
    bus_kwargs = {"interface": cfg["interface"], "channel": cfg["channel"]}
    if cfg["interface"] == "socketcan":
        bus_kwargs["bitrate"] = cfg["bitrate"]

    results, bus, stack = [], None, None
    conn = None
    try:
        bus = can.Bus(**bus_kwargs)
        stack = isotp.CanStack(bus=bus, address=address, params=isotp_params)
        conn = PythonIsoTpConnection(stack)
        client = udsoncan.Client(conn, config=uds_cfg)
        # open() 启动 isotp v2 TransportLayer 接收线程；退出时在 finally 中对称 stop
        client.open()
        for index, item in enumerate(plan):
            payload = item["payload"]
            row = {"seq": index, "kind": item["kind"], "tx_hex": payload.hex().upper()}
            t0 = time.monotonic()
            try:
                # 使用 Request(service=类, ...) 直接构造，绕过 ReadDataByIdentifier 的 DID 解码配置表
                if item["kind"] == "default_session":
                    req = udsoncan.Request(service=services.DiagnosticSessionControl, subfunction=0x01)
                elif item["kind"] == "read_did":
                    req = udsoncan.Request(service=services.ReadDataByIdentifier, data=payload[1:])
                else:
                    req = udsoncan.Request(service=services.ReadDTCInformation,
                                           subfunction=0x02, data=payload[2:3])
                # send_request 内部处理 0x78 ResponsePending 与 P2/P2* 切换
                resp = client.send_request(req, timeout=cfg["timeout"])
                raw = resp.original_payload if resp is not None else b""
                row["response"] = parse_uds_response(raw, item["sid"])
            except Exception as exc:
                # 超时、非法响应 SID、ISO-TP 超时等异常只记入报告，继续后续只读项
                row["error"] = {"type": type(exc).__name__, "message": str(exc)[:200]}
            row["elapsed_ms"] = round((time.monotonic() - t0) * 1000.0, 2)
            results.append(row)
            time.sleep(0.05)
    finally:
        # 对称释放 UDS 连接、ISO-TP 传输层与底层 python-can 总线，避免残留接收线程
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        if stack is not None:
            try:
                stack.stop()
            except Exception:
                pass
        if bus is not None:
            try:
                bus.shutdown()
            except Exception:
                pass
    return results
```

条件：必须在允许的 `virtual` 或 `vcanN` 接口上运行；`udsoncan` 1.x 且 `python-can-isotp` 2.x（`PythonIsoTpConnection` 依据 `isotp._major_version_ == 2` 选择自带线程子连接，见仓库 `udsoncan/connections.py` L478–488）。
检测/噪声：会产生 `10 01`、`22 <DID>`、`19 02 <MASK>` 请求帧与对应肯定/否定响应；ECU 侧会话审计与 CAN IDS 可能记录会话切换请求，读取 DTC 属于常规售后诊断动作，误报边界见 [检测映射](../检测映射.md)。

### 4. 自检、报告落盘与主入口

`run_selftest` 全部在内存中验证白名单拒绝非只读服务、拒绝物理接口、P2 换算（`0x0032` → 0.5 s）、DTC 4 字节步长与状态位掩码，以及 dry-run 计划合法性。报告用 UTF-8 JSON 写入 `<OUT_JSON>`，同时在 stdout 输出摘要。

```python
# uds_readonly_bench.py 第 4/4 段：自检、报告落盘与主入口
# 用途：提供无需第三方依赖的 --selftest、JSON 报告写出与命令行入口。


def run_selftest():
    """纯内存断言；任何一条断言失败抛 AssertionError，由 main 映射为退出码 2。"""
    # 1) 接口白名单：放行 virtual 与 vcan 数字后缀，拒绝物理口与变形接口名
    assert check_interface("virtual", "vbench") == ("virtual", "vbench")
    assert check_interface("socketcan", "vcan0") == ("socketcan", "vcan0")
    assert check_interface("socketcan", "vcan12") == ("socketcan", "vcan12")
    for bad in (("socketcan", "can0"), ("socketcan", "vcan"), ("socketcan", "vcan0x"),
                ("pcan", "PCAN_USBBUS1"), ("slcan", "ttyUSB0"), ("virtual", "")):
        try:
            check_interface(*bad)
            raise AssertionError("unsafe interface accepted: %r" % (bad,))
        except ScopeError:
            pass
    # 2) CAN ID 范围：只允许 0..0x7FF 标准 11 位 ID
    assert parse_can_id("0x7E0") == 0x7E0
    for bad_id in ("0x800", "-1", "xyz"):
        try:
            parse_can_id(bad_id)
            raise AssertionError("bad CAN ID accepted: %s" % bad_id)
        except ScopeError:
            pass
    # 3) 服务白名单：危险/非默认会话/写服务必须全部拒绝
    assert validate_raw_uds(bytes.fromhex("1001")) == (True, "default_session")
    assert validate_raw_uds(bytes.fromhex("220F190F1A"))[0] is True
    assert validate_raw_uds(bytes.fromhex("1902FF"))[0] is True
    for hex_payload in ("1003", "1002", "2701", "2702", "3101FF00", "34000044", "35000044",
                        "36FF00", "3700", "14FFFFFF", "2EF19000", "3E00", "1101", "1901FF",
                        "2201", "22010203", "2300"):
        ok, _ = validate_raw_uds(bytes.fromhex(hex_payload))
        assert ok is False, "non-readonly payload accepted: %s" % hex_payload
    # 4) 会话响应 P2/P2* 换算：raw 0x0032=50 -> P2 0.05 s，P2* 50*10 ms = 0.5 s
    r50 = parse_uds_response(bytes.fromhex("500100320032"), expected_sid=0x10)
    assert r50["kind"] == "positive" and r50["p2_s"] == 0.05 and r50["p2_star_s"] == 0.5
    # 5) DTC 解析：子功能 02 + 可用掩码 0x7F + 2 条完整 4 字节记录 + 2 字节残缺尾部
    raw_dtc = bytes.fromhex("59027F") + bytes.fromhex("01234508") + bytes.fromhex("FFFFFF01") + b"\xAA\xBB"
    rd = parse_uds_response(raw_dtc, expected_sid=0x19)
    assert rd["dtc_count"] == 2 and rd["trailing_bytes"] == 2
    assert rd["dtc_records"][0]["dtc_24bit"] == "012345"
    assert rd["dtc_records"][0]["status_flags"] == ["confirmed"]
    assert "test_failed" in rd["dtc_records"][1]["status_flags"]
    # 6) 否定响应解析：7F 27 35 -> InvalidKey，且标记服务不匹配（相对期望 0x22）
    neg = parse_uds_response(bytes.fromhex("7F2735"), expected_sid=0x22)
    assert neg["kind"] == "negative" and neg["nrc_name"] == "InvalidKey" and neg["unexpected_service"]
    # 7) 计划生成始终只含白名单帧，且条数 = 2 + DID 数
    plan = build_plan([0xF190, 0xF187], 0x08)
    assert len(plan) == 4 and all(validate_raw_uds(x["payload"])[0] for x in plan)
    return {"assertions": 7, "planned_default_items": len(build_plan([0xF190], 0xFF))}


def write_report(path, report):
    """把报告以 UTF-8 JSON 写入目标路径；路径不可写时由调用方捕获 OSError。"""
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2, sort_keys=True)


def main(argv):
    """命令行入口：--selftest 优先；默认干跑；--send 才调用 execute_bench。"""
    args = parse_args(argv)
    if args.selftest:
        try:
            info = run_selftest()
        except AssertionError as exc:
            sys.stderr.write("selftest failed: %s\n" % exc)
            return RC_SELFTEST
        sys.stdout.write("selftest ok %s\n" % json.dumps(info, sort_keys=True))
        return RC_OK
    try:
        bus_if, chan = check_interface(args.interface, args.channel)
        tx_id, rx_id = parse_can_id(args.tx_id), parse_can_id(args.rx_id)
        mask = int(str(args.dtc_mask), 0)
        if not (0 <= mask <= 0xFF) or not (0 <= args.stmin <= 127) or not (0 <= args.blocksize <= 255):
            raise ScopeError("dtc-mask/stmin/blocksize out of byte range")
        if args.timeout <= 0 or args.timeout > 30:
            raise ScopeError("timeout must be in (0, 30] seconds")
        raw_dids = args.did if args.did else ["0xF190"]
        dids = []
        for text in raw_dids:
            value = int(str(text), 0)
            if not (0 <= value <= 0xFFFF):
                raise ScopeError("DID out of 16-bit range: %s" % text)
            dids.append(value)
        plan = build_plan(dids, mask)
    except (ScopeError, ValueError) as exc:
        sys.stderr.write(json.dumps({"event": "scope_rejected", "error": str(exc)}, ensure_ascii=False) + "\n")
        return RC_ARG

    cfg = {"interface": bus_if, "channel": chan, "bitrate": args.bitrate, "tx_id": tx_id,
           "rx_id": rx_id, "stmin": args.stmin, "blocksize": args.blocksize, "timeout": args.timeout}
    report = {"mode": "live-readonly" if args.send else "dry-run", "scope": cfg,
              "planned_requests": [x["payload"].hex().upper() for x in plan], "results": []}
    rc = RC_OK
    if args.send:
        try:
            report["results"] = execute_bench(cfg, plan)
        except RuntimeError as exc:
            report["fatal_error"] = str(exc)
            rc = RC_RUNTIME
    try:
        write_report(args.out_json, report)
    except OSError as exc:
        sys.stderr.write("cannot write report: %s\n" % exc)
        return RC_RUNTIME
    summary = {"mode": report["mode"], "planned": len(report["planned_requests"]),
               "executed": len(report["results"]), "out_json": args.out_json}
    sys.stdout.write(json.dumps(summary, ensure_ascii=False, sort_keys=True) + "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

条件：报告目录必须已存在且当前用户可写；`--selftest` 不读取任何文件或环境配置。
检测/噪声：本地写 JSON 报告文件；`--selftest` 与默认干跑零总线流量，`--send` 的总线观测信号见 [检测映射](../检测映射.md)。

## 预期行为与失败分支

- `--selftest` 通过时 stdout 输出 `selftest ok ...` 且退出码 0；断言失败输出 `selftest failed` 并返回 2。
- 默认干跑（不传 `--send`）：输出 `"mode": "dry-run"` 摘要，`planned_requests` 依次为 `1001`、各 DID 的 `22XXXX`、以及 `1902FF`（若 `--dtc-mask` 非默认值则末字节相应变化）；报告含完整 `scope` 与计划，不导入 `can`/`isotp`/`udsoncan`。
- 参数越界（如 `--interface socketcan --channel can0`、`--interface socketcan --channel slcan0`、`--did 0x10000`、`--stmin 241`；注意单独写 `--channel can0` 而不改 `--interface virtual` 时，通道名只是 virtual 逻辑标签，仍会放行）：stderr 输出 `scope_rejected` JSON 行并返回退出码 1，不打开总线、不写报告。
- `--send` 但未安装第三方依赖：捕获 `ImportError` 包装为 `RuntimeError` 写入 `fatal_error`，退出码 3。注意必须在打开接口之前完成导入，本脚本 `execute_bench` 的导入位于 `can.Bus` 之前。
- 台架无 ECU 应答或 CAN ID 配错：`client.send_request` 抛出 `TimeoutException` 被逐条捕获，结果行 `error.type` 记录异常类名，脚本继续执行后续只读项并最终退出 0（`results` 中反映超时情况，便于区分“脚本完成”与“ECU 全部应答”）。
- ECU 回否定响应（如 `7F 22 31`、`7F 19 22`）：`response.kind == "negative"`，`nrc_name` 标注对应 NRC；`unexpected_service=true` 表示 ECU 回应的原始 SID 与请求不一致。

## 对应检测观测

- CAN 层：固定周期诊断流量中突然出现非台架常用测试仪源 ID 发出的 `10 01` 会话请求、短间隔连续 `22` 多 DID 轮询，或 `19 02` 带全掩码 `0xFF` 读取，可与正常刷写/售后工位白名单对比；对应字段与误报边界见 [检测映射](../检测映射.md)。
- UDS 负响应：`7F 22 31`（`RequestOutOfRange`，DID 不存在）在依次扫未配置 DID 时密集出现；本脚本默认只读少量固定 DID，若看到大量连续 `0x31` 否定响应，通常不是本脚本产生，需核查是否有其他扫描源。
- 安全访问与刷写：本脚本**不会产生** `27 xx`、`31 xx`、`34`–`37` 或 `7F 27 35/36/37`，因此在观测端出现这些帧可直接排除本脚本流量。
- ISO-TP 层：异常首帧长度、连续帧序号跳变、流控 `Overflow`（FC 首字节低 4 位 `0x2`）可作为传输层异常信号；现有 CAN 抓包参考 [CAN总线.md](../../../../网络流量/无线与射频安全/命令卡/无线命令卡/CAN总线.md) 与 [CAN异常.md](../../../../射频检测卡/CAN异常.md)。

## 清理与回滚

- 本脚本只发只读请求，不改写 ECU 数据、不清故障码、不修改会话到非默认状态（首帧即 `10 01` 默认会话），正常完成后无需回滚 ECU 状态。
- 本地仅需删除生成的 `<OUT_JSON>` 报告文件；脚本不写系统配置、不创建网络接口。
- 若实验台用 `vcan` 接口，清理接口需管理员在隔离 Linux 环境执行 `sudo ip link del vcan0`（仅在确认接口由本次实验创建、且无其他实验使用后执行）。
- 若误在共享实验台运行 `--send`，先确认目标确为台架 ECU 且处于上电默认会话；本脚本未执行非默认会话与写服务，不会遗留解锁状态。

## 来源与许可

- 自写代码与文档，MIT 许可；取得与核对日期 **2026-12-24**。
- 机制与 API 依据：`udsoncan` v1.26.1（commit `ece75a4c92d37f8f861710cd67a2faac565cb9bb`，MIT，[LICENSE](../上游原文/udsoncan/LICENSE)，本地副本 [client.py](../上游原文/udsoncan/udsoncan/client.py)、[DiagnosticSessionControl.py](../上游原文/udsoncan/udsoncan/services/DiagnosticSessionControl.py)、[ResponseCode.py](../上游原文/udsoncan/udsoncan/ResponseCode.py)、[dtc.py](../上游原文/udsoncan/udsoncan/common/dtc.py)）；`python-can-isotp` v2.0.7（commit `4a672cecb8b5b448ebe7174447efb295550ebb90`，MIT，[protocol.py](../上游原文/python-can-isotp/isotp/protocol.py)、[address.py](../上游原文/python-can-isotp/isotp/address.py)）。`udsoncan` 仓库 `request.py`、`configs.py`、`connections.py` 与 `ReadDTCInformation.py` 行号引用基于同一 commit 临时克隆核对，未复制入库。
- 协议标准：ISO 14229-1:2020 与 ISO 15765-2（版权文本未入库，厂商 DID/NRC 支持表需写卡时核对）。
- 证据状态：`文档核对`（本地 Python 3.12.13 通过 `py_compile` 与 `--selftest`；未连接真实 ECU 或 CAN 总线运行第三方栈）。
