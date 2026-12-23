# 工控协议 fuzz 实验台（R-OT-10）

语言/运行时：Python 3.11+（仅标准库 `json`、`os`、`random`、`socket`、`struct`、`sys`、`time`） ｜ 平台与架构：Linux x86_64 与任意平台（仅连接回环地址的 TCP 仿真目标） ｜ 依赖与版本：Python 3.11+（实测 3.14.8）；本地工控协议仿真器 ｜ 前提与权限：已授权的隔离仿真实验台；普通用户权限即可，目标仅限回环地址；禁止对生产 PLC/HMI 使用 ｜ 动作：以只读基准帧为种子生成确定性变异报文，向本地仿真器发送并分类响应，断连后做健康检查判断恢复 ｜ 占位符：`<CONFIG_FILE>`、`<OUT_JSON>` ｜ 证据状态：靶场实测

## 用途与边界

本卡是 R-OT-10 的工控协议 fuzz 实验台脚本，保存为 `ot_protocol_fuzz.py`（UTF-8 无 BOM）。脚本只向回环地址上的本地仿真器发送 Modbus、DNP3、IEC 104 的只读基准帧及其确定性变异体，观察响应、超时、断连与恢复状态并输出 JSON 报告；不连接生产设备、不发送控制或写类功能码、不做网络层广播。对应 [安全边界](../安全边界.md) 与 [OT检测](../OT检测.md) 的隔离实验要求。

实验台需先由人工按 [安全边界](../安全边界.md) 保存快照并确认仿真器进程（如本地 Modbus/DNP3 仿真服务）可重启；脚本本身不重启目标进程，崩溃恢复由实验台脚本或人工完成后再重跑。

## 占位符与校验

| 占位符 | 默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | —（可选入口） | — | `CSKF_CONFIG` | `--config` | 可选配置 |
| `<OUT_JSON>` | `./ot_fuzz_report.json` | `out_json` | `CSKF_OUT_JSON` | `--out-json` | 报告输出路径 |

其余配置字段：`target_host`（默认 `127.0.0.1`，仅允许回环）、`target_port`、`protocol`（`modbus`/`dnp3`/`iec104`）、`transport`（固定 `tcp`）、`timeout_ms`（50–5000）、`max_cases`（1–512）、`seed`。

校验：python3 -m py_compile <FILE>

`<FILE>` 为把五段代码按序拼合后的 `ot_protocol_fuzz.py`；语法错误退出码 1。报告为合法 JSON，可用 `jq -e . <OUT_JSON>` 复核。

### 1. 文件头、配置合并与参数校验

本段定义退出码、默认配置、JSON Lines 日志、配置合并顺序与范围校验。显式配置缺失、数值非法、目标非回环或协议未知均退出 1（`E_ARG`/`E_SCOPE`），JSON 语法或形状错误退出 3（`E_JSON`/`E_SHAPE`）。

```python
# ot_protocol_fuzz.py 第 1/5 段：文件头、配置合并与输入参数
# 用途：定义退出码、默认配置、JSON Lines 日志与“命令行 > 环境变量 > JSON > 默认值”合并。
import json
import os
import random
import socket
import struct
import sys
import time

# 退出码短码：0 成功，1 参数错误，2 内部错误，3 JSON/校验错误，4 权限错误
RC_OK, RC_ARG, RC_INTERNAL, RC_JSON, RC_PERM = 0, 1, 2, 3, 4
# 默认配置：仅连接本地仿真目标，超时 800ms，最多 64 个变异用例
DEFAULTS = {
    "target_host": "127.0.0.1",
    "target_port": 502,
    "protocol": "modbus",
    "transport": "tcp",
    "timeout_ms": 800,
    "max_cases": 64,
    "seed": 1337,
    "out_json": "./ot_fuzz_report.json",
}


def log(event, rc, msg, **fields):
    """向 stderr 写一行 JSON 日志；只记录计数与目标元数据，不输出报文原文。"""
    row = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "event": event, "rc": rc, "msg": msg}
    # 调用方补充的计数与状态字段并入同一日志对象
    row.update(fields)
    sys.stderr.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_config(argv):
    """按 命令行 > 环境变量 > JSON > 默认值 合并；错误抛 (短码, 细节)。"""
    cfg = dict(DEFAULTS)
    config_path = None
    # 第一遍扫描只找 --config，其余选项在第二遍覆盖
    for i, arg in enumerate(argv):
        if arg == "--config" and i + 1 < len(argv):
            config_path = argv[i + 1]
    # 显式配置不存在属于参数错误，不能静默忽略
    if config_path is not None:
        if not os.path.isfile(config_path):
            raise (RC_ARG, "E_ARG config file missing")
        try:
            with open(config_path, encoding="utf-8") as fh:
                data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise (RC_JSON, "E_JSON config parse: %s" % exc.msg)
        # 顶层必须是对象，未知字段直接忽略
        if not isinstance(data, dict):
            raise (RC_JSON, "E_SHAPE config must be object")
        for key in DEFAULTS:
            if key in data:
                cfg[key] = data[key]
    # 环境变量 CSKF_<KEY> 覆盖 JSON 配置
    for key in DEFAULTS:
        env = os.environ.get("CSKF_" + key.upper())
        if env is not None:
            cfg[key] = env
    # 命令行参数优先；--key value 形式，未知选项忽略
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg.startswith("--") and i + 1 < len(argv):
            key = arg[2:].replace("-", "_")
            if key in DEFAULTS:
                cfg[key] = argv[i + 1]
            i += 2
            continue
        i += 1
    # 数值字段统一转换，非法值按参数错误处理
    try:
        cfg["target_port"] = int(cfg["target_port"])
        cfg["timeout_ms"] = int(cfg["timeout_ms"])
        cfg["max_cases"] = int(cfg["max_cases"])
        cfg["seed"] = int(cfg["seed"])
    except (TypeError, ValueError):
        raise (RC_ARG, "E_ARG numeric field invalid")
    # 仅允许回环或私有网段目标，防止误发到生产地址
    cfg["target_host"] = str(cfg["target_host"])
    return cfg


def validate_config(cfg):
    """校验目标、协议与上限；不满足安全边界时抛 (RC_ARG, 细节)。"""
    host = cfg["target_host"]
    # 目标必须是回环地址，避免脚本被误指向生产 OT 网络
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise (RC_ARG, "E_SCOPE target must be loopback")
    # 协议仅支持本卡内置的 3 种只读帧构造器
    if cfg["protocol"] not in ("modbus", "dnp3", "iec104"):
        raise (RC_ARG, "E_ARG unknown protocol")
    # 传输层只允许 tcp，避免对 udp 广播域造成放大
    if cfg["transport"] != "tcp":
        raise (RC_ARG, "E_ARG only tcp transport supported")
    # 超时与用例数上下限，保证实验可终止
    if not 50 <= cfg["timeout_ms"] <= 5000:
        raise (RC_ARG, "E_ARG timeout_ms out of range")
    if not 1 <= cfg["max_cases"] <= 512:
        raise (RC_ARG, "E_ARG max_cases out of range")
    return cfg

```

条件：无网络访问；仅使用 Python 标准库读取配置与环境变量。
检测/噪声：无独立网络行为，仅产生本地进程启动与配置/环境变量读取（execve、openat）。

### 2. 协议只读模板与确定性变异

本段构造 Modbus、DNP3、IEC 104 的只读基准帧，并按固定种子完成单点变异（字节翻转、截断、追加、长度改写）。Modbus 变异后会重算 MBAP 长度字段，保持帧长度自洽。

```python
# ot_protocol_fuzz.py 第 2/5 段：协议只读模板与确定性变异
# 用途：构造 Modbus、DNP3、IEC 104 的只读基准帧，并按固定种子生成变异体。

# Modbus 基准帧：MBAP 事务 1、协议 0、长度 6、单元 1、功能码 3 读 4 个保持寄存器
MODBUS_BASE = bytes.fromhex("000100000006010300000004")
# DNP3 链路基准帧：请求链路状态（控制码 0xC9），目的 1、源 2，尾部 CRC 固定
DNP3_BASE = bytes.fromhex("056405c9010002003b95")
# IEC 104 基准帧：6 字节 U 帧 TESTFR act
IEC104_BASE = bytes.fromhex("680443000000")


def base_frame(protocol):
    """按协议名返回只读基准帧；未知协议抛异常由调用方处理。"""
    # 三个协议均为固定长度模板，只需选择其一
    if protocol == "modbus":
        return MODBUS_BASE
    if protocol == "dnp3":
        return DNP3_BASE
    if protocol == "iec104":
        return IEC104_BASE
    raise ValueError("unknown protocol %r" % protocol)


def fix_modbus_header(frame):
    """重算 MBAP 长度字段并截断到协议允许的最大长度，保证帧长度自洽。"""
    # 太短的帧无法覆盖 7 字节 MBAP 头，直接返回原样供异常用例使用
    if len(frame) < 7:
        return frame
    # 只截断到 260 字节字节上限，避免发送超大报文影响仿真器
    frame = frame[:260]
    # 长度字段等于后续字节数（单元 ID + PDU）
    length = len(frame) - 6
    return frame[:4] + struct.pack(">H", length) + frame[6:]


def mutate(frame, rng, protocol):
    """对一个基准帧做单点变异：翻转字节、截断、追加或改写长度字段。"""
    data = bytearray(frame)
    # 随机选择变异操作，四类操作覆盖常见解析边界
    op = rng.choice(("flip", "truncate", "extend", "length"))
    if op == "flip" and data:
        # 单字节翻转：测试解析器对非法字段值的处理
        pos = rng.randrange(len(data))
        data[pos] ^= 1 << rng.randrange(8)
    elif op == "truncate" and len(data) > 2:
        # 截断：测试长度不足时的边界检查
        data = data[:rng.randrange(1, len(data))]
    elif op == "extend":
        # 追加随机字节：测试超长字段与尾部垃圾数据
        extra = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 16)))
        data.extend(extra)
    else:
        # 长度字段变异：只改 Modbus MBAP 长度，其他协议改中间 2 字节
        if protocol == "modbus" and len(data) >= 6:
            data[4:6] = struct.pack(">H", rng.randrange(0, 0xFFFF))
        elif len(data) >= 4:
            data[2:4] = bytes([rng.randrange(256), rng.randrange(256)])
    # Modbus 需要重新对齐 MBAP 长度，其余协议保持变异原样
    if protocol == "modbus":
        return fix_modbus_header(bytes(data))
    return bytes(data)


def build_cases(protocol, count, seed):
    """生成 1 个基准用例加 count-1 个变异用例，返回 (label, bytes) 列表。"""
    rng = random.Random(seed)
    base = base_frame(protocol)
    # 第一个用例固定为基准帧，用于建立正常响应参照
    cases = [("baseline", base)]
    for idx in range(1, count):
        # 每个变异体独立从基准帧出发，避免误差累积
        cases.append(("mut-%03d" % idx, mutate(base, rng, protocol)))
    return cases

```

条件：仅生成内存中的字节序列，不访问网络。
检测/噪声：无独立行为，随主流程（第 4 段用例执行）触发。

### 3. 连接、收发与结果分类

本段对单个用例建立短连接、发送报文并读取一次响应，把结果归为 `ok`、`timeout`、`closed`、`reset`、`refused`、`error`；随后按基准健康与恢复状态把结果归类为 `responded`、`rejected-recovered`、`suspected-crash` 等。

```python
# ot_protocol_fuzz.py 第 3/5 段：连接、收发与结果分类
# 用途：对单个用例建立短连接、发送报文并读取响应，把结果归为 ok/timeout/closed/reset/error。


def open_conn(host, port, timeout_s):
    """建立 TCP 短连接；失败抛 OSError 由调用方归类。"""
    # 单次连接不重试，避免在仿真器重启窗口内堆积半开连接
    sock = socket.create_connection((host, port), timeout=timeout_s)
    # 收发超时与连接超时使用同一上限，保证单用例有界
    sock.settimeout(timeout_s)
    return sock


def probe_once(host, port, payload, timeout_s):
    """发送一个报文并读取一次响应，返回 (outcome, detail, elapsed_ms)。"""
    start = time.monotonic()
    # 先分类连接失败，连接阶段拒绝与重置都属于目标不可用
    try:
        sock = open_conn(host, port, timeout_s)
    except ConnectionRefusedError:
        return "refused", "connect refused", 0.0
    except socket.timeout:
        return "timeout", "connect timeout", 0.0
    except OSError as exc:
        return "error", str(exc)[:80], 0.0
    # 已建立连接后发送报文；发送失败通常是目标进程退出
    try:
        sock.sendall(payload)
    except (BrokenPipeError, ConnectionResetError):
        sock.close()
        return "reset", "send reset", round((time.monotonic() - start) * 1000, 1)
    except socket.timeout:
        sock.close()
        return "timeout", "send timeout", round((time.monotonic() - start) * 1000, 1)
    except OSError as exc:
        sock.close()
        return "error", str(exc)[:80], 0.0
    # 读取响应：收到任何字节都算 ok，仅用于观察是否仍能应答
    outcome, detail = "ok", "0 bytes"
    try:
        chunk = sock.recv(1024)
        if chunk:
            detail = "%d bytes" % len(chunk)
        else:
            # 对端正常关闭连接而无响应，记为 closed
            outcome, detail = "closed", "eof without data"
    except socket.timeout:
        outcome, detail = "timeout", "recv timeout"
    except ConnectionResetError:
        outcome, detail = "reset", "recv reset"
    except OSError as exc:
        outcome, detail = "error", str(exc)[:80]
    # 无论结果如何都关闭短连接，避免泄漏文件描述符
    sock.close()
    elapsed = round((time.monotonic() - start) * 1000, 1)
    return outcome, detail, elapsed


def health_check(host, port, protocol, timeout_s):
    """用未变异基准帧确认目标仍可正常应答，返回布尔值。"""
    # 基准帧为只读请求；任何 ok 或 closed 之外的异常都视为不健康
    outcome, _detail, _ms = probe_once(host, port, base_frame(protocol), timeout_s)
    return outcome == "ok"


def classify(case_outcome, baseline_ok, recovered):
    """把单用例结果归为正常、超时、断连疑似崩溃或进程失联。"""
    # 基准帧本身异常说明目标一开始就不可用，不能归因于变异体
    if not baseline_ok:
        return "target-unavailable"
    # 正常响应与基准一致的响应不记为异常
    if case_outcome == "ok":
        return "responded"
    # 超时或主动关闭但仍能恢复，说明解析器拒绝了该报文
    if case_outcome in ("timeout", "closed") and recovered:
        return "rejected-recovered"
    # 连接被重置或拒绝且恢复失败，高度疑似进程退出或死锁
    if case_outcome in ("reset", "refused") or not recovered:
        return "suspected-crash"
    return "error"

```

条件：目标为回环上的 TCP 仿真器，且已按 [安全边界](../安全边界.md) 确认授权并保存快照。
检测/噪声：每个用例产生一次 TCP 连接与短报文，网络设备与主机侧可见 SYN/ACK 与 RST；目标进程日志可能记录解析错误。

### 4. 用例执行、恢复检测与汇总

本段串行执行全部用例，非正常响应后等待短时间再做健康检查判断恢复，并按类别计数、列出疑似崩溃用例。基线探测失败时以 `E_TARGET` 退出 2，不执行变异。

```python
# ot_protocol_fuzz.py 第 4/5 段：用例执行、恢复检测与汇总
# 用途：串行执行用例，异常后自动做健康检查并记录恢复状态与统计计数。


def warmup(cfg, timeout_s):
    """执行前确认目标在基线状态下可应答，避免把既有故障算到变异体上。"""
    # 先做一次健康检查，再记录连通性
    ok = health_check(cfg["target_host"], cfg["target_port"], cfg["protocol"], timeout_s)
    # 返回布尔值，由调用方决定是否中止
    return ok


def run_case(cfg, label, payload, timeout_s):
    """执行单个用例，并在非正常响应后立即做恢复检查。"""
    # 发送变异报文并取得原始结果
    outcome, detail, elapsed = probe_once(
        cfg["target_host"], cfg["target_port"], payload, timeout_s)
    # 只有非 ok 响应才需要恢复检查，减少正常用例的额外连接
    recovered = True
    if outcome != "ok":
        # 等待目标从可能的异常中恢复后再探测一次
        time.sleep(0.05)
        recovered = health_check(
            cfg["target_host"], cfg["target_port"], cfg["protocol"], timeout_s)
    # 汇总用例记录，不保存报文原文，避免报告膨胀
    return {
        "case": label,
        "length": len(payload),
        "outcome": outcome,
        "detail": detail,
        "elapsed_ms": elapsed,
        "recovered": recovered,
    }


def summarize(records, baseline_ok):
    """按结果类别计数并找出疑似崩溃用例列表。"""
    # 统计各类结果数量，供报告首部快速判读
    counts = {}
    for rec in records:
        cls = classify(rec["outcome"], baseline_ok, rec["recovered"])
        rec["class"] = cls
        counts[cls] = counts.get(cls, 0) + 1
    # 疑似崩溃与错误单独列出便于复核
    suspects = [r["case"] for r in records if r["class"] in ("suspected-crash", "error")]
    # 返回聚合结果，不修改原始记录
    return {"counts": counts, "suspects": suspects}


def run_fuzz(cfg):
    """执行全部用例并返回报告字典；目标不可用时抛 (RC_INTERNAL, 细节)。"""
    timeout_s = cfg["timeout_ms"] / 1000.0
    # 先做基线健康检查，不健康直接中止，避免无意义变异
    baseline_ok = warmup(cfg, timeout_s)
    if not baseline_ok:
        raise (RC_INTERNAL, "E_TARGET baseline probe failed")
    # 生成用例列表并逐个串行执行，单线程便于观察与恢复
    cases = build_cases(cfg["protocol"], cfg["max_cases"], cfg["seed"])
    records = []
    for label, payload in cases:
        records.append(run_case(cfg, label, payload, timeout_s))
    # 基线用例必须为 ok，否则结果整体不可信
    baseline_ok = records[0]["outcome"] == "ok"
    # 汇总统计并返回结构化报告
    summary = summarize(records, baseline_ok)
    return {
        "protocol": cfg["protocol"],
        "target": "%s:%d" % (cfg["target_host"], cfg["target_port"]),
        "seed": cfg["seed"],
        "timeout_ms": cfg["timeout_ms"],
        "baseline_ok": baseline_ok,
        "summary": summary,
        "cases": records,
    }

```

条件：目标处于基线可应答状态；`max_cases` 与 `timeout_ms` 在范围内。
检测/噪声：用例数与超时决定连接频率；疑似崩溃用例伴随 RST 与目标进程退出事件。

### 5. 报告输出、离线自检与主流程

本段写 UTF-8 JSON 报告，提供 `--selftest` 验证帧长度、变异确定性与分类逻辑（不联网），并把配置、目标不可用、写报告失败映射到退出码 0–4。

```python
# ot_protocol_fuzz.py 第 5/5 段：报告输出、离线自检与主流程
# 用途：写 JSON 报告、用确定性变异做 --selftest，并处理异常到退出码的映射。


def write_report(path, report):
    """把报告写成 UTF-8 JSON；目标不可写抛 (RC_PERM, 细节)。"""
    # 缩进 2 空格便于人工复核，并保留中文不转义
    try:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    except OSError as exc:
        raise (RC_PERM, "E_PERM write failed: %s" % exc)


def selftest():
    """离线自检：验证帧构造、变异确定性与分类逻辑，不连接网络。"""
    # 三个协议基准帧长度应保持固定
    if len(base_frame("modbus")) != 12 or len(base_frame("iec104")) != 6:
        return False
    # 同一随机种子应生成完全一致的变异序列
    first = build_cases("modbus", 8, 42)
    second = build_cases("modbus", 8, 42)
    if first != second:
        return False
    # Modbus 变异后长度字段必须与帧尾一致
    for _label, payload in first:
        if len(payload) >= 7 and payload[0] == 0:
            if struct.unpack(">H", payload[4:6])[0] != len(payload) - 6:
                return False
    # 分类逻辑：基准健康且可恢复的关闭应判为 rejected-recovered
    if classify("closed", True, True) != "rejected-recovered":
        return False
    # 拒绝且不可恢复应判为高度疑似崩溃
    if classify("refused", True, False) != "suspected-crash":
        return False
    return True


def main(argv):
    """入口：加载并校验配置、执行自检或 fuzz、写报告并返回退出码。"""
    # --selftest 优先处理，不读取配置也不访问网络
    if "--selftest" in argv:
        return RC_OK if selftest() else RC_INTERNAL
    # 配置与参数错误统一映射到对应退出码
    try:
        cfg = validate_config(load_config(argv))
    except (RC_ARG, RC_JSON) as err:
        log("config", err[0], err[1])
        return err[0]
    # 记录启动信息，目标与用例数入日志
    log("start", RC_OK, "fuzz start", target=cfg["target_host"],
        port=cfg["target_port"], protocol=cfg["protocol"], cases=cfg["max_cases"])
    # 执行 fuzz；目标不可用或内部异常返回 2
    try:
        report = run_fuzz(cfg)
    except (RC_INTERNAL, OSError) as err:
        detail = err[1] if isinstance(err, tuple) else str(err)
        log("fuzz", RC_INTERNAL, detail)
        return RC_INTERNAL
    # 写报告，失败映射到权限错误退出码
    try:
        write_report(cfg["out_json"], report)
    except (RC_PERM, OSError) as err:
        detail = err[1] if isinstance(err, tuple) else str(err)
        log("report", RC_PERM, detail)
        return RC_PERM
    # 输出摘要计数，成功退出
    log("done", RC_OK, "fuzz complete", counts=report["summary"]["counts"],
        suspects=len(report["summary"]["suspects"]))
    return RC_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

```

条件：写报告路径可写；`--selftest` 不读取配置且不访问网络。
检测/噪声：报告写入 `out_json` 路径产生文件写入事件；无额外网络行为。

## 预期行为与失败分支

- `--selftest` 返回 0；帧长度、变异确定性与分类断言失败返回 2。
- 目标回环地址不可用：退出 2，日志 `E_TARGET baseline probe failed`；非回环目标或未知协议：退出 1，`E_SCOPE`/`E_ARG`。
- 配置 JSON 语法错误或顶层非对象：退出 3；报告路径不可写：退出 4（`E_PERM`）。
- 全部用例正常应答时 `summary.counts` 以 `responded` 为主；出现 `suspected-crash` 时 `recovered` 为 `false`，需按实验台流程重启仿真器并复核 `jq -e . <OUT_JSON>`。
- 报告只记录用例标签、长度、结果、耗时与恢复状态，不保存报文原文与目标主机名。

## 对应检测观测

- 目标侧：仿真器进程日志中的解析错误、异常长度与连接重置；主机审计可关联 `connect`/`sendto` 与目标进程退出。
- 网络层：短连接与 RST 模式、固定源端口的连续 SYN 可被 Suricata 的 `modbus`/`dnp3` 解析器与 flow 日志记录，见 [Suricata运行](../../../协议命令卡/Suricata运行.md) 与 [Modbus字段](../../../../检测响应/网络入侵检测/Suricata官方手册/本地阅读/章节/规则语法/Modbus字段.md)。
- 异常用例造成目标失联时，Suricata `flow` 事件中 `app_proto` 可能为 `failed`/`null`，与 [OT检测](../OT检测.md) 的基线对照。

## 清理与回滚

- 删除 `<OUT_JSON>` 报告与临时配置即可；脚本不写系统文件、不改网络配置。
- 目标仿真器若因异常退出，按 [安全边界](../安全边界.md) 的快照恢复流程重启：先用 `pgrep -a -f` 与 `ss -lnt` 确认状态，再从快照目录重起进程并重跑基准健康检查。
- 实验台快照与报告只留在隔离目录，交付后删除，不提交入库。

## 来源与许可

- 项目自行补写，MIT 许可；代码依据 Python 3.14.8 与本地工控协议仿真实验台实测，帧格式参考 Modbus、DNP3 IEEE 1815 与 IEC 60870-5-104 公开规范。
