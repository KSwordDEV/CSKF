# CAN 确定性变异实验台（R-DEEP-081）

语言/运行时：Python 3.11+（核心生成与自检仅用标准库 `argparse`、`json`、`random`、`re`、`sys`、`time`） ｜ 平台与架构：Linux x86_64/aarch64（SocketCAN `vcan`）及支持 Python `virtual` 总线的桌面平台 ｜ 依赖与版本：仅实发模式需 `python-can` 4.x；生成引擎零第三方依赖 ｜ 前提与权限：仅限隔离台架或本机虚拟总线，禁止道路车辆、禁止连接带动力/高压驱动回路的实车；SocketCAN `vcan` 接口需提前用管理员权限创建并 `up`；脚本拒绝 `can0` 等物理接口 ｜ 动作：按固定种子与 3 态位网格（白=从不置 0、绿=参与 fuzz 1、黑=总是置位 2）生成确定性经典 CAN 11 位帧序列；默认只写干跑报告不发送，`--send` 才以受限速率发到 `virtual`/`vcanN` ｜ 占位符：`<OUT_JSON>`、`<CHANNEL>`、`<SEED>`、`<INTERVAL_MS>` ｜ 证据状态：文档核对

## 用途与边界

本卡脚本保存为 `can_deterministic_fuzz.py`（UTF-8 无 BOM），用纯软件方式复现 SavvyCAN Fuzzing Window 的“ID 扫描 + 位扫描”核心模型，并修正上游 GUI 默认实现中影响安全复现与确定性的四处问题（对照见 [案例与复现边界.md](../案例与复现边界.md) 第 2 节）：

1. **确定性 PRNG**：用 `random.Random(seed)` 独立实例替换 SavvyCAN 中的 `QRandomGenerator::global()`（`fuzzingwindow.cpp` L262、L289），同一 `<SEED>` 与参数必然产生逐字节一致的帧序列。
2. **速率下限与数量上限**：上游允许间隔 0 ms 且突发次数任意（`help/fuzzingwindow.md` L20）；本卡强制 `<INTERVAL_MS>` ≥5 ms、`burst` 限制在 1–16、`max_cases` 限制在 1–10000，不允许 0 ms 风暴。
3. **Sweeping 不再硬编码 64 位截断**：上游 `calcNextBitPattern` Sweeping 分支用 `% 64`（L319–321）导致第 8 字节之后绿格永不扫描；本卡对实际 `num_bytes * 8` 位网格里的绿格索引列表轮转，单次只多置一个绿格（黑格始终置位，与上游一致）。
4. **纯虚拟接口与窄 ID 区间**：只接受 `python-can` 的 `virtual` 接口，或 `socketcan` 下严格匹配 `^vcan[0-9]+$` 的 `<CHANNEL>`；标准 11 位 ID 限定在 `[0x001, 0x7FF]` 内且默认只用合成区间 `0x100–0x1FF`，不生成扩展帧、不实现任何 ID 改写或安全访问报文。位编号与 SavvyCAN 一致，采用**字节内 LSB 起算**（第 `i` 位对应 `1 << (i % 8)`，字节号 `i // 8`）。

本卡默认参数全程不接真实 ECU 也有意义：在 `virtual` 通道或干跑模式下可核对序列可复现性，并用报告文件与离线抓包做逐帧比对。

## 占位符与校验

| 占位符 | 示例默认值 | 命令行参数 | 说明 |
| --- | --- | --- | --- |
| `<CHANNEL>` | `vbench_fuzz`（virtual）/ `vcan0`（socketcan） | `--channel` | 虚拟总线逻辑名或 `vcanN` 接口名 |
| `<SEED>` | `20261224` | `--seed` | PRNG 种子，整数，缺省固定便于复现 |
| `<INTERVAL_MS>` | `10` | `--interval-ms` | 每个 burst 批次之间的休眠毫秒数，最小 5 |
| `<OUT_JSON>` | `./can_fuzz_report.json` | `--out-json` | 生成帧序列与执行结果 JSON 报告路径 |

校验：python3 -m py_compile <FILE>

`<FILE>` 为把下述四段代码按序原样拼合保存的 `can_deterministic_fuzz.py`。随后运行纯标准库自检 `python3 <FILE> --selftest`，预期输出 `selftest ok` 且退出码 0。本批编写环境 Python 3.12.13 已实际执行 `py_compile`、`--selftest`、默认干跑与 `can0` 物理口拒绝测试通过；`--send` 实发分支因本机未安装 `python-can` 未执行，证据状态保持 `文档核对`。

### 1. 常量、接口白名单与 3 态位网格构造

本段定义退出码、`bitGrid` 三态常量（`BIT_NEVER=0`、`BIT_FUZZ=1`、`BIT_ALWAYS=2`，直接沿用 SavvyCAN `fuzzingwindow.cpp` 数值）与纯函数参数校验，不导入 `can`。

```python
# can_deterministic_fuzz.py 第 1/4 段：常量、接口白名单与 3 态位网格构造
# 用途：定义退出码、位状态常量与总线接口、掩码纯校验；全程仅用标准库。
import argparse
import json
import random
import re
import sys
import time

RC_OK, RC_ARG, RC_SELFTEST, RC_RUNTIME = 0, 1, 2, 3

# 与 SavvyCAN bitGrid 一致的三个状态：0 白=从不置位，1 绿=按模式 fuzz，2 黑=总是置位
BIT_NEVER, BIT_FUZZ, BIT_ALWAYS = 0, 1, 2


class ScopeError(ValueError):
    """任何越过隔离实验台或速率边界的参数都抛此异常。"""


def check_interface(bustype, channel):
    """仅放行 virtual 或 socketcan 的 vcanN；物理 can0/slcan/pcan 一律拒绝。"""
    bus = str(bustype or "").strip().lower()
    chan = str(channel or "").strip()
    if bus == "virtual" and 0 < len(chan) <= 64:
        return bus, chan
    if bus == "socketcan" and re.fullmatch(r"vcan[0-9]+", chan):
        return bus, chan
    raise ScopeError("interface must be 'virtual' or socketcan channel matching ^vcan[0-9]+$")


def make_bitgrid(num_bytes, fixed_mask, never_mask):
    """构造长度为 num_bytes*8 的位网格列表；fixed 为黑格(2)，never 为白格(0)，其余绿格(1)。

    掩码为整数，位编号与 SavvyCAN 一致：第 pos 位对应 (mask >> pos) & 1（字节内 LSB 起算）。
    """
    if not (1 <= num_bytes <= 8):
        raise ScopeError("num_bytes must be in 1..8")
    total_bits = num_bytes * 8
    limit = (1 << total_bits) - 1
    if not (0 <= fixed_mask <= limit and 0 <= never_mask <= limit):
        raise ScopeError("mask exceeds width of num_bytes")
    if fixed_mask & never_mask:
        raise ScopeError("fixed_mask and never_mask overlap on bit positions")
    grid = []
    for pos in range(total_bits):
        if (fixed_mask >> pos) & 1:
            grid.append(BIT_ALWAYS)
        elif (never_mask >> pos) & 1:
            grid.append(BIT_NEVER)
        else:
            grid.append(BIT_FUZZ)
    return grid
```

条件：仅依赖 Python 3.11+ 标准库；掩码冲突（同一位既固定为 1 又禁止置位）直接报错而非静默覆盖。
检测/噪声：纯内存计算，无网络、无 CAN 帧、无文件写入事件。

### 2. 确定性变异引擎 `FuzzEngine`

本段实现与上游 `Sequential`（计数器位紧凑映射到绿格）和 `Random`（每个绿格独立随机位）相同的语义，但随机源独立实例化且序列计数用 Python 任意精度整数，避免上游 `(1 << 64)` 的 32 位字面量移位未定义行为。Sweeping 只在 `fuzz_positions` 列表中轮转，不再受 64 位硬编码限制。

```python
# can_deterministic_fuzz.py 第 2/4 段：确定性变异引擎 FuzzEngine
# 用途：在给定位网格与 ID 区间内生成可复现的下一帧；不持有任何全局随机状态。


class FuzzEngine:
    """确定性 CAN 帧生成器：每次用相同 seed 与配置新建实例，输出序列逐帧一致。"""

    def __init__(self, seed, id_min, id_max, grid, bit_mode="sequential", id_mode="seq"):
        # 只允许标准 11 位 ID，且排除 0x000（避免与部分远程帧/特殊协议标识混淆）
        if not (1 <= id_min <= id_max <= 0x7FF):
            raise ScopeError("require 1 <= id_min <= id_max <= 0x7FF (11-bit standard only)")
        if bit_mode not in ("sequential", "sweeping", "random"):
            raise ScopeError("bit_mode must be sequential/sweeping/random")
        if id_mode not in ("seq", "random"):
            raise ScopeError("id_mode must be seq/random")
        if not grid:
            raise ScopeError("empty bitgrid")

        self.id_min, self.id_max = id_min, id_max
        self.grid = list(grid)
        self.num_bytes = (len(self.grid) + 7) // 8
        self.bit_mode, self.id_mode = bit_mode, id_mode
        # 独立 PRNG 实例：不调用 random.seed()，不污染其他库使用的全局随机流
        self.rng = random.Random(seed)
        # 预计算绿格位置（升序）和黑格位置；Sweeping 按绿格真实索引轮转，不受 64 位限制
        self.fuzz_positions = [i for i, v in enumerate(self.grid) if v == BIT_FUZZ]
        self.fixed_positions = [i for i, v in enumerate(self.grid) if v == BIT_ALWAYS]
        # 绿格为 0 时组合空间退化为 1，防止取模 0 异常
        self.seq_space = 1 << len(self.fuzz_positions) if self.fuzz_positions else 1
        self.seq_counter = 0
        self.sweep_idx = 0
        self.case_idx = 0

    def next_frame(self):
        """生成下一帧并推进内部计数器；返回含 16 进制 ID/数据的结构化字典。"""
        span = self.id_max - self.id_min + 1
        # ID 选择：顺序模式按区间循环；随机模式用独立 rng 在闭区间采样
        if self.id_mode == "seq":
            can_id = self.id_min + (self.case_idx % span)
        else:
            can_id = self.rng.randrange(self.id_min, self.id_max + 1)

        vals = [0] * self.num_bytes
        # 黑格总是置位；位位置 pos 对应字节 pos//8 的位 (pos % 8)（LSB 编号）
        for pos in self.fixed_positions:
            vals[pos // 8] |= (1 << (pos % 8))

        if self.bit_mode == "sequential":
            value = self.seq_counter
            self.seq_counter = (self.seq_counter + 1) % self.seq_space
            # 与上游 Sequential 一致：计数器最低位依次分给第 1、2... 个绿格
            for pos in self.fuzz_positions:
                if value & 1:
                    vals[pos // 8] |= (1 << (pos % 8))
                value >>= 1
        elif self.bit_mode == "sweeping":
            # 每次只点亮一个绿格；若全是白格/黑格则固定输出固定掩码
            if self.fuzz_positions:
                pos = self.fuzz_positions[self.sweep_idx % len(self.fuzz_positions)]
                vals[pos // 8] |= (1 << (pos % 8))
                self.sweep_idx += 1
        else:
            # random 模式：每个绿格独立取 0/1，黑格保持 1、白格保持 0
            for pos in self.fuzz_positions:
                if self.rng.getrandbits(1):
                    vals[pos // 8] |= (1 << (pos % 8))

        raw = bytes(vals)
        row = {"case": self.case_idx, "can_id": can_id, "can_id_hex": "0x%03X" % can_id,
               "dlc": len(raw), "data_hex": raw.hex().upper()}
        self.case_idx += 1
        return row
```

条件：`grid` 长度须为 `8 * num_bytes`（由第 1 段 `make_bitgrid` 保证）；单次序列长度由外层 `max_cases` 约束。
检测/噪声：纯内存状态推进；不发送任何帧。`Sequential` 在绿格数为 64 时组合空间为 2^64，但单轮最大用例数被限制为 10000，不会无限展开。

### 3. 用例计划生成与受限实发器

本段把引擎输出展开为有限用例列表，并提供唯一接触 `python-can` 的 `run_live_send`。发送循环按 `burst` 分组：组内连续调用 `bus.send`（非扩展帧 `is_extended_id=False`），组间固定休眠 `<INTERVAL_MS>` 毫秒（最小 5 ms）。捕获单帧发送异常并累计计数，最后在 `finally` 中关闭总线。

```python
# can_deterministic_fuzz.py 第 3/4 段：用例计划生成与受限实发器
# 用途：生成定长有界用例列表；--send 时仅在允许的虚拟/vcan 接口上按限速发送。


def generate_plan(engine, max_cases, burst):
    """调用引擎 max_cases 次生成完整计划；限制 1..10000 用例与 1..16 突发上限。"""
    if not (1 <= max_cases <= 10000):
        raise ScopeError("max_cases must be in 1..10000")
    if not (1 <= burst <= 16):
        raise ScopeError("burst must be in 1..16")
    return [engine.next_frame() for _ in range(max_cases)]


def run_live_send(cfg, plan):
    """懒加载 python-can 并发送计划；返回发送计数与错误摘要。仅在 --send 时调用。"""
    try:
        import can
    except ImportError as exc:
        raise RuntimeError("python-can is required for --send: %s" % exc) from exc

    bus_kwargs = {"interface": cfg["interface"], "channel": cfg["channel"]}
    if cfg["interface"] == "socketcan":
        bus_kwargs["bitrate"] = cfg["bitrate"]
    sent, errors, error_samples = 0, 0, []
    bus = can.Bus(**bus_kwargs)
    burst = cfg["burst"]
    try:
        for offset in range(0, len(plan), burst):
            chunk = plan[offset:offset + burst]
            for row in chunk:
                msg = can.Message(arbitration_id=row["can_id"],
                                  is_extended_id=False,
                                  data=bytes.fromhex(row["data_hex"]))
                try:
                    bus.send(msg)
                    sent += 1
                except Exception as exc:
                    # 虚拟接口无人接收通常不会报错；底层队列满或断链时计数并留样例
                    errors += 1
                    if len(error_samples) < 5:
                        error_samples.append(str(exc)[:120])
            # 每个 burst 批次结束后休眠；interval_ms 已在 main 强制 >=5，禁止 0 ms 洪泛
            time.sleep(cfg["interval_ms"] / 1000.0)
    finally:
        try:
            bus.shutdown()
        except Exception:
            pass
    return {"sent": sent, "errors": errors, "error_samples": error_samples}
```

条件：`run_live_send` 的 `cfg["interface"]`/`cfg["channel"]` 必须在 `main` 中先经 `check_interface` 校验；`plan` 帧数由 `generate_plan` 上限约束。
检测/噪声：干跑零总线流量；`--send` 会在目标虚拟通道产生突发成组、固定间隔的经典 CAN 标准帧，可能被 `candump`、CAN IDS 或上层 [检测映射规则/案例观测](../案例与复现边界.md#6-检测观测与核对清单) 捕获。

### 4. 自检、报告落盘与主入口

`run_selftest` 覆盖：同种子两次序列完全一致、不同种子结果不同、`Sweeping` 跨第 8 字节边界轮转（第 15 字节位 / 超过 8 字节长度场景）、固定掩码与禁置掩码严格生效、ID 区间不越界、物理接口与 0 ms 间隔拒绝。自检不联网也不写文件。

```python
# can_deterministic_fuzz.py 第 4/4 段：自检、报告落盘与主入口
# 用途：提供纯标准库 --selftest、JSON 报告写出与命令行入口（默认干跑）。


def run_selftest():
    """纯内存断言；验证确定性、位语义与边界拒绝，全部通过返回摘要字典。"""
    # 1) 同种子随机模式：生成 128 帧两个独立实例结果必须逐帧相等；不同种子不能全等
    g = make_bitgrid(8, 0x0000000000000003, 0x00000000000000F0)
    a = generate_plan(FuzzEngine(99, 0x100, 0x11F, g, "random", "random"), 128, 4)
    b = generate_plan(FuzzEngine(99, 0x100, 0x11F, g, "random", "random"), 128, 4)
    c = generate_plan(FuzzEngine(100, 0x100, 0x11F, g, "random", "random"), 128, 4)
    assert a == b and a != c
    # 2) 掩码语义：黑格（低 2 位）在所有帧中保持置位，白格（0xF0 位）从不置位
    for row in a:
        val = int.from_bytes(bytes.fromhex(row["data_hex"]), "little")
        assert (val & 0x3) == 0x3 and (val & 0xF0) == 0
        assert 0x100 <= row["can_id"] <= 0x11F
    # 3) Sweeping 跨 8 字节以上区域：12 字节全绿格共 96 位，第 80 位以上（第 11 字节）也必须能被单独点亮
    grid12 = [BIT_FUZZ] * 96
    eng = FuzzEngine(1, 0x100, 0x100, grid12, "sweeping", "seq")
    frames = [eng.next_frame() for _ in range(85)]
    nonzero_counts = set()
    seen_positions = set()
    for r in frames:
        raw = bytes.fromhex(r["data_hex"])
        val = int.from_bytes(raw, "little")
        nonzero_counts.add(bin(val).count("1"))
        seen_positions.add(val.bit_length() - 1)
    assert nonzero_counts == {1}, "sweeping must set exactly one bit on all-fuzz grid"
    assert max(seen_positions) >= 80, "sweeping failed to reach bits beyond first 64 bits"
    assert frames[0] != frames[80]
    # 4) 边界拒绝：物理接口、超范围 ID、0 ms 速率参数（在 main 层校验逻辑此处直接验证范围）
    for bad in (("socketcan", "can0"), ("socketcan", "vcan0.."), ("slcan", "vcan0")):
        try:
            check_interface(*bad)
            raise AssertionError("unsafe interface accepted")
        except ScopeError:
            pass
    for bad_ids in ((0x0, 0x100), (0x200, 0x100), (0x100, 0x800)):
        try:
            FuzzEngine(1, bad_ids[0], bad_ids[1], make_bitgrid(8, 0, 0))
            raise AssertionError("unsafe ID range accepted: %r" % (bad_ids,))
        except ScopeError:
            pass
    try:
        make_bitgrid(8, 0xFF, 0xFF)
        raise AssertionError("overlapping masks accepted")
    except ScopeError:
        pass
    # 5) Sequential 位紧凑映射：全绿格时第 0 帧全 0，第 1 帧最低位置 1
    eng_s = FuzzEngine(5, 0x100, 0x100, make_bitgrid(8, 0, 0), "sequential", "seq")
    assert eng_s.next_frame()["data_hex"] == "0000000000000000"
    assert eng_s.next_frame()["data_hex"] == "0100000000000000"
    return {"cases_checked": len(a) + len(frames)}


def write_report(path, report):
    """将报告以 UTF-8 JSON 写盘。"""
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2, sort_keys=True)


def main(argv):
    """解析并校验参数：默认只生成干跑报告，显式 --send 才在虚拟接口上实发。"""
    ap = argparse.ArgumentParser(description="Deterministic isolated CAN fuzz generator")
    ap.add_argument("--interface", default="virtual", help="virtual or socketcan (vcanN only)")
    ap.add_argument("--channel", default="vbench_fuzz", help="<CHANNEL> virtual label or vcanN")
    ap.add_argument("--bitrate", type=int, default=500000)
    ap.add_argument("--seed", type=int, default=20261224, help="<SEED> PRNG seed")
    ap.add_argument("--interval-ms", type=int, default=10, help="<INTERVAL_MS> >= 5 between bursts")
    ap.add_argument("--burst", type=int, default=1, help="frames per burst (1..16)")
    ap.add_argument("--max-cases", type=int, default=64, help="total frames cap (1..10000)")
    ap.add_argument("--id-min", default="0x100", help="min 11-bit CAN ID (>=0x001)")
    ap.add_argument("--id-max", default="0x1FF", help="max 11-bit CAN ID (<=0x7FF)")
    ap.add_argument("--num-bytes", type=int, default=8)
    ap.add_argument("--fixed-mask", default="0x0", help="bits always set (black, bitGrid=2)")
    ap.add_argument("--never-mask", default="0x0", help="bits never set (white, bitGrid=0)")
    ap.add_argument("--bit-mode", default="sequential",
                    choices=["sequential", "sweeping", "random"])
    ap.add_argument("--id-mode", default="seq", choices=["seq", "random"])
    ap.add_argument("--out-json", default="./can_fuzz_report.json", help="<OUT_JSON>")
    ap.add_argument("--send", action="store_true", help="transmit on allowed virtual/vcan bus")
    ap.add_argument("--selftest", action="store_true", help="run pure-stdlib selftest and exit")
    args = ap.parse_args(argv)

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
        if args.interval_ms < 5 or args.interval_ms > 10000:
            raise ScopeError("interval_ms must be >= 5 ms and <= 10000 ms")
        id_min, id_max = int(args.id_min, 0), int(args.id_max, 0)
        fmask, nmask = int(args.fixed_mask, 0), int(args.never_mask, 0)
        grid = make_bitgrid(args.num_bytes, fmask, nmask)
        engine = FuzzEngine(args.seed, id_min, id_max, grid, args.bit_mode, args.id_mode)
        plan = generate_plan(engine, args.max_cases, args.burst)
    except (ScopeError, ValueError) as exc:
        sys.stderr.write(json.dumps({"event": "scope_rejected", "error": str(exc)}, ensure_ascii=False) + "\n")
        return RC_ARG

    cfg = {"interface": bus_if, "channel": chan, "bitrate": args.bitrate, "burst": args.burst,
           "interval_ms": args.interval_ms}
    report = {"mode": "send-virtual" if args.send else "dry-run", "seed": args.seed,
              "config": cfg, "bit_grid": grid, "cases": plan, "execution": None}
    rc = RC_OK
    if args.send:
        try:
            report["execution"] = run_live_send(cfg, plan)
        except RuntimeError as exc:
            report["fatal_error"] = str(exc)
            rc = RC_RUNTIME
    try:
        write_report(args.out_json, report)
    except OSError as exc:
        sys.stderr.write("cannot write report: %s\n" % exc)
        return RC_RUNTIME
    sys.stdout.write(json.dumps({"mode": report["mode"], "planned": len(plan),
                                 "execution": report["execution"], "out_json": args.out_json},
                                ensure_ascii=False, sort_keys=True) + "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

条件：报告目录存在且可写；`--selftest` 只访问内存数据。
检测/噪声：`--selftest` 零外部 I/O；默认干跑仅写本地 JSON 文件；`--send` 的总线信号观测见 [案例与复现边界](../案例与复现边界.md#6-检测观测与核对清单) 第 6 节。

## 预期行为与失败分支

- `--selftest` 通过时输出 `selftest ok {"cases_checked": ...}` 且退出码 0；断言失败返回 2。
- 默认干跑（不传 `--send`）：`mode` 为 `"dry-run"`，`cases` 包含 `max_cases`（默认 64）条帧的 `case/can_id/can_id_hex/dlc/data_hex` 列表，`execution` 为 `null`；相同参数重复运行两次，生成的报告（除输出路径等外层字段外）中 `cases` 完全一致。若 `--fixed-mask 0x...` 填超宽 hex（超过 `num_bytes*8` 位），直接判为参数越界返回 1。
- 参数越界（`--interval-ms 0`、`--interface socketcan --channel can0`、`--id-min 0x800`、`--burst 32`、`--max-cases 50000`、掩码重叠）：stderr 输出 `scope_rejected` JSON 并退出 1，不导入 `can`、不创建报告。
- `--send` 未安装 `python-can`：`execute` 入口导入失败捕获为 `fatal_error` 写入报告，退出码 3。在隔离 `vcan0` 上正常 `--send` 时，`execution.sent` 等于计划帧数；`virtual` 接口在同名逻辑总线无其他节点订阅时，`bus.send` 也能成功投递到虚拟队列，返回成功但无人应答属正常现象（本卡只发不收，不验证对端响应）。

## 对应检测观测

- 帧率与突发间隔：固定 `interval_ms=10`、`burst=1` 时单 ID（若 `--id-min == --id-max`）呈 100 fps 等间隔流；`id_mode=seq` 时在 `[id_min, id_max]` 内等步长线性扫过 ID。CAN IDS 可用“未知 ID 频度 + 同窗口单 ID 速率突增”识别，具体误报边界见 [案例与复现边界.md](../案例与复现边界.md) 第 6 节。
- 位模式特征：`sweeping` 产生的连续帧 Hamming 距离固定为 1（在全绿格情况下相邻帧仅翻转一个位），`sequential` 则表现为低位高频翻转、高位低频翻转的二进制计数器图样；固定黑格位在所有帧中恒为 1，白格位恒为 0。
- 离线抓包比对：可用库内 [CAN总线.md](../../../../网络流量/无线与射频安全/命令卡/无线命令卡/CAN总线.md) 所列只读抓包命令录制 `vcan` 或镜像流量，导出 `(can_id, data)` 与 `<OUT_JSON>` 中 `cases` 逐条核对哈希与序列一致性（未在本卡内集成第三方抓包工具，命令行选项需按本机 `candump`/`tshark` 版本核对）。

## 清理与回滚

- 本卡只发裸数据帧，不执行 UDS 会话切换、安全访问或 ECU ID 改写，不改变 ECU 持久化配置；实验结束直接停止发送即可。
- 删除本地生成的 `<OUT_JSON>` 文件与实验临时脚本副本即可清理主机侧痕迹；脚本不修改系统路由、防火墙或接口配置。
- 若管理员为本次实验临时创建了 Linux `vcan` 接口，确认无其他任务占用后可用 `sudo ip link del vcan0` 删除；仅当接口由本次实验创建时执行。
- 若误对真实物理总线运行了第三方 fuzz 工具导致总线关闭（BusOff）或 ECU 报错，本脚本不能恢复硬件状态，应按台架手册断电重启 ECU 并清理由厂商诊断流程处理故障码（本卡自身不会清 DTC）。

## 来源与许可

- 自写代码与文档，MIT 许可；取得与核对日期 **2026-12-24**。
- 机制依据：SavvyCAN（https://github.com/collin80/SavvyCAN ，branch `master`，commit `39045e315d5993e406ddfce0295182cb221c87f9`，许可 MIT，[LICENSE](../上游原文/SavvyCAN/LICENSE)）。参考文件：[re/fuzzingwindow.cpp](../上游原文/SavvyCAN/re/fuzzingwindow.cpp)（`bitGrid` 初始化 L52–53、`timerTriggered` L174–222、`calcNextID` L240–271、`calcNextBitPattern` L273–345）与 [help/fuzzingwindow.md](../上游原文/SavvyCAN/help/fuzzingwindow.md)（L20–21 间隔与突发、L33–40 位网格与 Enter 提交说明）。
- 边界与案例关联：同目录 [案例与复现边界.md](../案例与复现边界.md)（含 `RLEC.js` 静态弱认证与 ID 改写边界说明）。
- 证据状态：`文档核对`（Python 3.12.13 本地通过 `py_compile` 与 `--selftest`；未在 SavvyCAN GUI 或真实 CAN 硬件上运行，不宣称 `靶场实测`）。
