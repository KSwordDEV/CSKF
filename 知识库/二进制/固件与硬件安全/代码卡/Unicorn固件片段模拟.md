# Unicorn 固件片段模拟与 MMIO Hook 模糊测试（R-DEEP-068）

语言/运行时：Python 3.11+（本机核对 Python 3.12） ｜ 平台与架构：Windows 10/11 或 Linux x86-64（被模拟目标指令集为 ARM Cortex-M Thumb-1） ｜ 依赖与版本：unicorn 2.x（本机验证 2.1.2；源码对照上游 tag `v2.1.4`）、可选 boofuzz 0.4.x（本机验证 0.4.2） ｜ 前提与权限：普通用户本地离线运行即可，无需 root/管理员；只加载自备或有授权固件片段到进程内虚拟内存，不访问真实 UART 硬件与网络 ｜ 动作：用 Unicorn 映射 Flash/SRAM/MMIO 并以 `UC_HOOK_MEM_READ`/`UC_HOOK_MEM_WRITE` 模拟 UART FIFO 收发，逐帧隔离执行并受指令数/时间/用例数三重预算约束，输入可来自内置边界样本、`--corpus-dir` 语料或 boofuzz 变异 ｜ 占位符：`<FIRMWARE_BIN>`、`<ENTRY_OFFSET>`、`<CORPUS_DIR>`、`<MAX_CASES>`、`<MAX_INSNS>` ｜ 证据状态：文档核对

## 用途与边界

本卡面向 R-HW-10/11/14 中「无整板设备时如何先跑一段固件解析逻辑」的问题：只把固件的某个函数（例如串口帧长度检查与回显循环）抠出来放进 Unicorn 跑，而不启动整台 QEMU 机器。卡内自带一段 80 字节的 Thumb-1 演示机器码（`DEMO_FIRMWARE_HEX`），其行为为：轮询 `0x40004400`（示例自定义 UART 窗口，非某款真实芯片固定地址）的 bit0，读 `+4` 得长度 `L`，`L > 32` 时向 `+8` 写 `'E'`（`0x45`）后返回，否则读 `L` 字节存入 `0x20000400`、原样写回 `+8` 并追加 `'K'`（`0x4B`），最后 `pop {r4, r5, r6, r7, pc}` 从 `LR` 返回。

替换为真实固件片段时，应按芯片手册修改基址常量并理解三个边界：① Unicorn 只模拟 CPU 指令，不会自动运行真实中断控制器、DMA、SysTick 或 UART 波特率时序，外设行为全靠 Python 钩子补；② 若固件片段内部用 `BL` 调用其他子函数，这些被调地址必须在已映射 Flash 内或提前用钩子替换；③ 本卡默认入口偏移 `1`（Thumb bit `bit0=1`），裸二进制文件需从链接地址加载（如烧录 bin 通常链接在 `0x08000000`）。

构建：无编译步骤；建议在隔离 Python 虚拟环境中安装依赖 `python -m pip install "unicorn>=2.1,<3" "boofuzz==0.4.2"`（离线环境使用预下载 wheel；仅用内置样本或语料模式时不装 boofuzz 也可运行）。
校验：`python -m py_compile unicorn_mmio_emu.py && python unicorn_mmio_emu.py --max-cases 30 --max-insns 20000`

## 源码段

下面 4 个代码块按顺序拼接为单文件 `unicorn_mmio_emu.py`（块首注释标明 `unicorn_mmio_emu.py 第 n/4 段`）。已在本机将各段拼接后实测：内置边界样本分类、目录语料模式与 `--boofuzz` 限次会话均跑通，临时 boofuzz 数据库自动清理。进一步机制可参考库内 [CTF-Wiki Unicorn 模拟执行页](../../逆向分析/CTF-Wiki/工具/模拟执行/Unicorn.md)、[嵌入式fuzz.md](嵌入式fuzz.md) 与 [提取与仿真工具对照.md](../固件分析/提取与仿真工具对照.md)。

### 1. 依赖导入、内存常量与参数/固件加载

本段处理 Python 标准库与 Unicorn 导入（Unicorn 缺失时不立刻崩栈，而是记录 `Uc = None` 交由 `main` 返回退出码 3）、内存布局常量、演示固件 hex 和 CLI 参数。所有命令行数字（`--entry-offset` 等）同时接受 `0x` 十六进制和十进制；固件大小在写入虚拟内存前硬性限制在 `1..FLASH_SIZE`。

```python
# unicorn_mmio_emu.py 第 1/4 段：依赖导入、内存常量与参数/固件加载
"""Offline Cortex-M Thumb snippet emulation with Unicorn MMIO hooks (no hardware access).

Exit codes: 0 success, 2 invalid argument/firmware/corpus, 3 missing dependency, 4 runtime/fuzz error.
"""

import argparse
import os
import sys
import tempfile
import warnings
from collections import Counter, deque
from pathlib import Path

# 延迟暴露导入失败：把 Unicorn 置 None，由 main 输出 E_DEP 并返回码 3，避免顶层长栈。
try:
    from unicorn import (
        Uc,
        UcError,
        UC_ARCH_ARM,
        UC_MODE_MCLASS,
        UC_MODE_THUMB,
        UC_PROT_ALL,
        UC_HOOK_CODE,
        UC_HOOK_MEM_READ,
        UC_HOOK_MEM_WRITE,
    )
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP
except ImportError:  # pragma: no cover - 取决于运行环境是否装 unicorn
    Uc = None
    UcError = Exception

# 以下布局对应常见 Cortex-M3 Flash/SRAM 地址习惯；UART_BASE 为本卡自定义示例 MMIO 基址。
FLASH_BASE = 0x08000000        # Flash 映射基址
FLASH_SIZE = 0x10000           # Flash 映射大小 64 KiB（同时也是单文件固件上限）
RAM_BASE = 0x20000000          # SRAM 映射基址
RAM_SIZE = 0x10000             # SRAM 映射大小 64 KiB
STACK_TOP = 0x2000F000         # 初始主栈指针 MSP，位于 SRAM 高端并预留 4 KiB 余量
UART_BASE = 0x40004400         # 自定义 UART 寄存器窗口基址（换真实板卡按数据手册改）
MMIO_SIZE = 0x1000             # MMIO 窗口大小（页对齐 4 KiB）
UART_STATUS_OFF = 0x00         # 状态寄存器偏移：bit0=1 表示 RX FIFO 有可读字节
UART_RXDATA_OFF = 0x04         # 接收数据寄存器偏移（固件用 32 位 ldr 读取）
UART_TXDATA_OFF = 0x08         # 发送数据寄存器偏移（固件写低 8 位作为输出字节）
STOP_SENTINEL = 0x0FFF0000     # 单独映射的返回哨兵页，避开 Flash/SRAM/MMIO 常用地址
TX_PREVIEW_CAP = 4096          # 内存里最多缓存 4 KiB TX 字节，防止死循环写串口耗尽宿主内存

# 演示固件（Cortex-M3 Thumb-1，80 字节，入口为 FLASH_BASE+1）：
# 汇编逻辑：读状态寄存器轮询 bit0 -> 读长度 L 到 r7 -> cmp r7,#32; bhi frame_error
# -> 循环读 L 字节存到 0x20000400 -> 循环写回 TXDATA 再写 'K' -> pop {r4-r7, pc}。
# 异常路径 frame_error 写 'E'（0x45）后走同一 epilogue 返回 LR。
DEMO_FIRMWARE_HEX = (
    "F0B5114C114D0026206810F0010FFBD060680746202F13D8BE4207DA2068"
    "10F0010FF9D06068A8550136F5E70026BE4203DAA85DA0600136F9E74B20"
    "A06001E04520A060F0BD00000044004000040020"
)


def parse_int_auto(text):
    """解析十进制或 0x 前缀十六进制整数。

    输入：命令行字符串；返回：int；失败分支：抛出 ValueError 由 argparse 拒绝。
    """
    # 优先用 base=0 自动识别 0x/0o/0b；遇到 "010" 之类前导零串时回退按十进制解析。
    try:
        return int(text, 0)
    except ValueError:
        return int(text, 10)


def build_parser():
    """创建命令行解析器；无输入参数；返回 ArgumentParser 对象，不读取环境凭据。"""
    p = argparse.ArgumentParser(description="Unicorn Cortex-M UART MMIO snippet emulator")
    # 固件路径与入口偏移：entry-offset 相对于 FLASH_BASE，Thumb 模式要求 bit0=1。
    p.add_argument("--firmware", type=Path, default=None, help="raw Thumb firmware binary")
    p.add_argument("--entry-offset", type=parse_int_auto, default=1,
                   help="offset from FLASH_BASE (default: 1, must be odd for Thumb)")
    # 三重预算闸门：总用例数、单用例最大指令条数、单用例墙钟超时微秒数。
    p.add_argument("--max-cases", type=int, default=30, help="maximum number of test cases")
    p.add_argument("--max-insns", type=int, default=20000, help="instruction budget per case")
    p.add_argument("--timeout-us", type=int, default=200000, help="wall timeout in microseconds")
    # 输入来源互斥选项：默认跑 6 个内置边界样本；--corpus-dir 或 --boofuzz 二选一覆盖。
    p.add_argument("--corpus-dir", type=Path, default=None, help="directory containing *.bin files")
    p.add_argument("--boofuzz", action="store_true", help="generate inputs with optional boofuzz")
    return p


def load_firmware(path):
    """加载固件原始字节并校验大小。

    输入：Path 或 None；返回：非空且不超过 FLASH_SIZE 的 bytes；失败分支：抛 OSError/ValueError。
    """
    # 无自定义固件时使用内置演示字节；有路径时只读读取文件（不存在时 OSError 上抛）。
    if path is None:
        data = bytes.fromhex(DEMO_FIRMWARE_HEX)
    else:
        data = Path(path).read_bytes()
    # 防止空文件（Uc 执行会立刻取指 0）或超出 Flash 映射大小的文件导致难懂运行时错误。
    if not data or len(data) > FLASH_SIZE:
        raise ValueError(f"firmware size {len(data)} outside allowed 1..{FLASH_SIZE}")
    return data
```
条件：本机安装 Python 3.11+ 与 unicorn 2.x；如只用内置样本模式则不需要 boofuzz。
检测/噪声：本段纯参数与文件读取，无子进程与网络行为；读自定义固件只产生一次普通文件读。

### 2. Unicorn 实例化、UART MMIO 钩子与单帧执行

本段核心是每个用例都新建一个独立的 `Uc` 实例（不复用内存或寄存器状态，彻底消除上一帧缓冲区残留对下一帧的串扰）。关键点：Unicorn 的 `UC_HOOK_MEM_READ` 在 CPU 把值装入寄存器**之前**触发（对应 [unicorn.h](上游原文/unicorn/include/unicorn/unicorn.h) 第 429 行注释及 `hook_add` 定义），因此钩子里用 `uc.mem_write(address, ...)` 写入状态值或队列字节，随后执行的那条 `ldr` 就会读到刚写入的数据。所有 MMIO 内存钩子都用 `begin`/`end` 收窄到 UART 窗口，避免 Flash 数据读写误入钩子拖慢模拟。

```python
# unicorn_mmio_emu.py 第 2/4 段：Unicorn 实例化、UART MMIO 钩子与单帧执行


def emulate_frame(firmware, frame_bytes, entry_offset, max_insns, timeout_us):
    """在全新 Uc 实例中模拟执行一帧 UART 字节输入，并捕获外设读写结果。

    输入：firmware 固件字节、frame_bytes 输入帧、Flash 相对偏移（奇数 Thumb bit）、指令预算、超时微秒。
    返回：dict 含 reason（RETURNED 等原因）、tx 预览字节、tx_total、rx_popped、rx_underrun、pc_hex、trace、error。
    失败分支：CPU 触发 UcError（未映射地址、非对齐访问等）内部捕获，返回 reason='EMU_FAULT' 不中断整批测试。
    """
    # Thumb + MCLASS：Cortex-M3 属于 ARMv7-M（M 类），纯 UC_MODE_THUMB 缺少 M 类语义约束。
    mu = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    # 映射四段互不重叠虚拟内存：Flash、SRAM、UART MMIO 窗口与函数返回哨兵页。
    mu.mem_map(FLASH_BASE, FLASH_SIZE, UC_PROT_ALL)
    mu.mem_map(RAM_BASE, RAM_SIZE, UC_PROT_ALL)
    mu.mem_map(UART_BASE, MMIO_SIZE, UC_PROT_ALL)
    mu.mem_map(STOP_SENTINEL, 0x1000, UC_PROT_ALL)
    # 写入固件机器码；哨兵页填充 Thumb NOP(0xBF00) 以防误落该页时继续滑行一段。
    mu.mem_write(FLASH_BASE, firmware)
    mu.mem_write(STOP_SENTINEL, b"\x00\xbf" * 8)

    # 每帧独立的接收队列与统计字典；rx_popped 只计真正弹出的有效字节，underrun 计空读。
    rx_fifo = deque(frame_bytes)
    counters = {"popped": 0, "underrun": 0, "tx_total": 0}
    tx = bytearray()
    recent_pc = deque(maxlen=8)

    # MMIO 读前置回调：在 CPU ldr 完成前改写目标地址内容，从而模拟外设寄存器动态值。
    def on_mmio_read(uc, access, address, size, value, user):
        # 非标准访问宽度直接跳过，防 to_bytes 位宽溢出抛 Python 异常。
        if size not in (1, 2, 4, 8):
            return
        if address == UART_BASE + UART_STATUS_OFF:
            # 队列非空时 bit0=1 让固件通过 tst/beq 轮询退出；空时写 0 使固件原地重试直到预算耗尽。
            status_val = 1 if rx_fifo else 0
            uc.mem_write(address, status_val.to_bytes(size, "little"))
        elif address == UART_BASE + UART_RXDATA_OFF:
            # 每次读数据寄存器弹出一个字节，用零扩展到本次访问宽度 size，避免高位残留脏数据。
            if rx_fifo:
                byte_val = rx_fifo.popleft()
                counters["popped"] += 1
            else:
                byte_val = 0
                counters["underrun"] += 1
            uc.mem_write(address, byte_val.to_bytes(size, "little"))

    # MMIO 写回调：统计并截获发往 UART_TXDATA 的字节，不干扰 Flash/SRAM 正常存储。
    def on_mmio_write(uc, access, address, size, value, user):
        # 非发送寄存器的写入只落入 Unicorn 普通映射内存，这里不做处理。
        if address == UART_BASE + UART_TXDATA_OFF:
            counters["tx_total"] += 1
            # 只保留有限预览字节防止内存膨胀；完整发送次数由 tx_total 记录。
            if len(tx) < TX_PREVIEW_CAP:
                tx.append(value & 0xFF)

    # 代码执行回调：记录最近 8 个 PC（出错时作为面包屑轨迹）；到哨兵地址立即 emu_stop。
    def on_code(uc, address, size, user):
        recent_pc.append(address)
        if address == STOP_SENTINEL:
            # emu_stop 让 emu_start 干净返回，不会继续执行哨兵页 NOP 导致 PC 偏离 STOP_SENTINEL。
            uc.emu_stop()

    # 钩子注册：内存钩子用 begin/end 限定 UART 窗口；代码钩子全程序仅用于小窗口采样与停机判断。
    mu.hook_add(UC_HOOK_MEM_READ, on_mmio_read, begin=UART_BASE, end=UART_BASE + MMIO_SIZE - 1)
    mu.hook_add(UC_HOOK_MEM_WRITE, on_mmio_write, begin=UART_BASE, end=UART_BASE + MMIO_SIZE - 1)
    mu.hook_add(UC_HOOK_CODE, on_code)

    # 设置入口栈指针和返回地址 LR：bit0=1 告诉 pop {..., pc} 以 Thumb 状态跳转回 STOP_SENTINEL。
    mu.reg_write(UC_ARM_REG_SP, STACK_TOP)
    mu.reg_write(UC_ARM_REG_LR, STOP_SENTINEL | 1)
    err_text = ""
    try:
        # begin 为 FLASH_BASE + entry_offset（奇地址触发 Thumb 位解析）；timeout 单位是微秒。
        mu.emu_start(FLASH_BASE + entry_offset, STOP_SENTINEL, timeout=timeout_us, count=max_insns)
    except UcError as exc:
        # 读取未映射内存、执行非法 Thumb 指令或跳转到 XN 区域等统一记录错误文本。
        err_text = str(exc)

    # 结束后读取 PC 用于区分「主动返回哨兵」与「预算耗尽停在循环中」两种情况。
    try:
        pc_now = mu.reg_read(UC_ARM_REG_PC)
    except UcError:
        pc_now = 0
    # 优先级：有异常一律 EMU_FAULT；其次 PC 在哨兵为 RETURNED；其余未正常返回为预算耗尽。
    if err_text:
        reason = "EMU_FAULT"
    elif pc_now == STOP_SENTINEL:
        reason = "RETURNED"
    else:
        # 典型场景：输入字节少于长度字节声明值，固件在 UART_STATUS 空状态上轮询耗尽指令预算。
        reason = "BUDGET_OR_TIMEOUT"

    # 打包返回结构；trace 只存最近 8 个 PC 的十六进制字符串，控制输出体积。
    return {
        "reason": reason,
        "tx": bytes(tx),
        "tx_total": counters["tx_total"],
        "rx_popped": counters["popped"],
        "rx_underrun": counters["underrun"],
        "pc_hex": hex(pc_now),
        "trace": [hex(p) for p in recent_pc],
        "error": err_text,
    }
```
条件：本段代码依赖第 1 段的常量与导入；固件片段内若调用未映射子函数会触发 `UC_ERR_FETCH_UNMAPPED` 进入 `EMU_FAULT`。
检测/噪声：纯进程内 CPU 模拟与内存钩子回调，无真实 MMIO 总线访问；CPU 占用与内存分配与 `max_insns`/`max_cases` 成正比。

### 3. 示例结果判读、内置边界样本与语料批量运行

`emulate_frame` 只回答「怎么停下来、收发了什么字节」；`classify_demo` 是**针对内置演示协议**的语义判读示例（换自备协议时应按自己的帧格式重写这一函数，不要把 `'E'`/`'K'` 硬编码套到真实固件上）。`run_cases` 统一消费「标签 + 字节」迭代器，供内置样本与 `--corpus-dir` 目录两种模式共用；语料只读取 `.bin` 普通文件，单文件上限 4096 字节，总数不超过 `--max-cases`。

```python
# unicorn_mmio_emu.py 第 3/4 段：示例结果判读、内置边界样本与语料批量运行


def classify_demo(frame_bytes, emu):
    """按内置演示固件协议把一次执行结果归类为可统计标签（仅演示用，接真固件需改写）。

    输入：原始输入 frame_bytes 与 emulate_frame 返回字典；返回：分类标签字符串；无异常分支。
    """
    # 先看停机原因：模拟异常与轮询超时都不应被误判成「协议拒绝」或「正常回显」。
    if emu["reason"] == "EMU_FAULT":
        return "FAULT"
    if emu["reason"] != "RETURNED":
        return "BUDGET_EXHAUSTED"

    # 空输入不会发生（本卡输入源保证非空），但仍用防御式写法取声明长度。
    declared = frame_bytes[0] if frame_bytes else 0
    tx = emu["tx"]
    # 协议分支 1：长度 >32 且精确输出一个 'E'，说明长度边界检查正确生效。
    if tx == b"E" and declared > 32:
        return "REJECTED_LEN"
    # 协议分支 2：声明长度合法、完整消费 1+declared 字节、TX 恰好是载荷回显加末尾 'K'。
    expected_echo = frame_bytes[1:1 + declared]
    if (declared <= 32 and tx.endswith(b"K") and tx[:-1] == expected_echo
            and emu["rx_popped"] == declared + 1):
        return "OK_ECHO"
    # 其余组合（例如长度字节小于实际载荷导致只回显前缀、多吐字节、非预期字符）单独归桶供排查。
    return "OTHER_OUTPUT"


def builtin_cases():
    """生成 6 个覆盖关键分支的内置测试样本；返回 list[tuple[str, bytes]]。"""
    # 覆盖：空载荷 L=0、正常 4 字节、最大合法 L=32、超界 L=33、声明长于实给（截断）、L=255。
    return [
        ("len0", bytes([0])),
        ("echo4", bytes([4]) + b"ABCD"),
        ("max32", bytes([32]) + b"Z" * 32),
        ("too_long33", bytes([33]) + b"Z" * 33),
        ("truncated", bytes([3]) + b"ab"),
        ("bad_len255", bytes([0xFF]) + b"Q" * 8),
    ]


def load_corpus_cases(corpus_dir, max_cases):
    """从目录按文件名排序读取最多 max_cases 个 *.bin 文件。

    输入：目录 Path、最大用例数；返回：list[tuple[str, bytes]]；失败分支：目录无效/空/超限抛 ValueError。
    """
    # 先校验路径存在且为目录，避免把单个普通文件误传成语料目录。
    if corpus_dir is None or not corpus_dir.is_dir():
        raise ValueError(f"corpus directory not found: {corpus_dir}")
    # 只匹配非递归的 .bin 后缀普通文件，拒绝软链接逃逸与超大文件进入模拟器。
    files = sorted(p for p in corpus_dir.glob("*.bin") if p.is_file() and not p.is_symlink())
    if not files:
        raise ValueError(f"no .bin corpus files in {corpus_dir}")
    cases = []
    # 在读取前按 max_cases 切片并逐个检查 1..4096 字节，避免读入巨型文件撑爆内存。
    for p in files[:max_cases]:
        raw = p.read_bytes()
        if not 1 <= len(raw) <= 4096:
            raise ValueError(f"corpus file size {len(raw)} outside 1..4096: {p.name}")
        cases.append((p.name, raw))
    return cases


def run_cases(firmware, args, cases):
    """逐帧执行并打印紧凑单行结果，最后输出汇总行；返回 0（批次内单帧异常已被捕获）。"""
    # Counter 分别统计停机原因 reason 与语义标签 tag，便于量化分布而不只看单条日志。
    reasons = Counter()
    tags = Counter()
    for label, data in cases:
        # 每个样本都用独立的 Uc 实例重跑，预算参数直接取 args 中的安全上限。
        emu = emulate_frame(firmware, data, args.entry_offset, args.max_insns, args.timeout_us)
        tag = classify_demo(data, emu)
        reasons[emu["reason"]] += 1
        tags[tag] += 1
        # 每行输出输入标签、输入长度、停机原因、语义标签、收发计数和 TX 前 32 字节预览。
        print(f"CASE {label} in_len={len(data)} reason={emu['reason']} tag={tag} "
              f"tx_total={emu['tx_total']} rx_popped={emu['rx_popped']} "
              f"tx={emu['tx'][:32].hex()}")
    # 汇总行方便短上下文检索与自动化脚本 grep（dict(Counter) 为普通键值结构）。
    print(f"SUMMARY cases={sum(reasons.values())} reasons={dict(reasons)} tags={dict(tags)}")
    return 0
```
条件：接 `--corpus-dir` 时目录内 `.bin` 文件建议直接存放串口原始输入字节；若固件期望特定帧头或校验和，先把有效帧预处理成语料文件。
检测/噪声：在 `<CORPUS_DIR>` 上产生只读 `read_bytes` 行为；无写盘操作，输出只到 stdout。

### 4. boofuzz 输入复用（`ITargetConnection`）与 `main` 入口

不直接调用 boofuzz 内部 `mutations()` 私有结构，而是走公开稳定的 `ITargetConnection` 接口：boofuzz 每生成一个测试用例就调用一次 `send(data)`，我们在 `send` 内直接驱动 Unicorn 模拟并立即返回 `len(data)`，把「发包」替换成「喂虚拟 UART」。boofuzz 必须实现的抽象成员包含 `open`、`close`、`recv`、`send` 和 `info` 属性。会话通过 `index_end` 限制最大用例数，且 boofuzz 默认会在当前目录创建 `boofuzz-results/` SQLite 数据库——本段把 `db_filename` 和 `session_filename` 都放进 `tempfile.TemporaryDirectory()`，退出 `with` 块时自动删除，不在工作目录留垃圾。

```python
# unicorn_mmio_emu.py 第 4/4 段：boofuzz 输入复用（ITargetConnection）与 main 入口


def run_boofuzz(firmware, args):
    """用 boofuzz Session 变异协议模型并通过自定义连接送入 Unicorn 模拟。

    输入：固件字节与参数命名空间；返回：tuple[Counter, Counter]（停机原因计数、标签计数）。
    失败分支：未安装 boofuzz 时抛 RuntimeError('BOOFUZZ_MISSING') 由 main 转成退出码 3。
    """
    # 仅在显式选择 --boofuzz 时导入 boofuzz；抑制 Windows 缺 curses 的非致命 UserWarning。
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Importing curses failed")
            import boofuzz as bf
            from boofuzz.connections.itarget_connection import ITargetConnection
    except ImportError as exc:
        raise RuntimeError("BOOFUZZ_MISSING") from exc

    # 闭包内自定义 boofuzz 目标连接：不建立真实 socket/串口，只把数据字节喂给 Unicorn。
    class UnicornConnection(ITargetConnection):
        def __init__(self):
            # 调用父类初始化内部 socket 占位属性，再建本模拟器专用的结果计数器。
            super().__init__()
            self.reasons = Counter()
            self.tags = Counter()
            self.sent_count = 0

        # boofuzz 0.4.x 抽象基类要求实现 info 只读属性，缺失会导致实例化 TypeError。
        @property
        def info(self):
            return "unicorn-cortex-m-mmio-simulator"

        def open(self):
            # 本地虚拟实例无需打开串口或 socket；每次 Uc 都在 send 内新建，保持无连接状态。
            return None

        def close(self):
            # 无底层文件描述符需要关闭。
            return None

        def recv(self, max_bytes):
            # boofuzz 默认每发必收（receive_data_after_each_request=True）时会调 recv；返回空字节不阻塞。
            return b""

        def send(self, data):
            # boofuzz 回调核心：忽略真实网络，直接把变异字节送入一次隔离 Unicorn 模拟并返回消费长度。
            raw = bytes(data)
            emu = emulate_frame(firmware, raw, args.entry_offset, args.max_insns, args.timeout_us)
            self.reasons[emu["reason"]] += 1
            self.tags[classify_demo(raw, emu)] += 1
            self.sent_count += 1
            # 必须返回整数消费字节数（通常即 len(data)），否则 boofuzz 会认为发送异常并重试。
            return len(data)

    # 定义紧凑模型：1 字节长度字段 + 最大 32 字节字符串载荷，限制模型规模防组合爆炸。
    bf.s_initialize("uart_frame")
    bf.s_byte(4, name="length")
    bf.s_string("ABCD", max_len=32, name="payload")
    conn = UnicornConnection()
    # 把 SQLite 结果库与 session 断点文件放进临时目录（ignore_cleanup_errors 防个别平台句柄释放延迟）。
    with tempfile.TemporaryDirectory(prefix="unicorn-fuzz-", ignore_cleanup_errors=True) as tmp_dir:
        session = bf.Session(
            target=bf.Target(connection=conn),
            fuzz_loggers=[],               # 传空列表避免 boofuzz 默认 FuzzLoggerText 向 stdout 打印进度条
            sleep_time=0,
            web_port=None,                 # 禁用 boofuzz 内置 Web 监控端口（默认 26000），保证纯离线无监听
            keep_web_open=False,
            index_end=args.max_cases,      # 硬限制总测试索引，不跑完整变异树
            restart_threshold=100000,      # 大幅提高进程重启阈值，避免模拟器被反复调用外部重启 RPC
            restart_timeout=1,
            session_filename=os.path.join(tmp_dir, "fuzz.session"),
            db_filename=os.path.join(tmp_dir, "fuzz.db"),
        )
        try:
            # 连接到刚初始化的请求节点并以 max_depth=1 限制单字段变异深度。
            session.connect(bf.s_get("uart_frame"))
            session.fuzz(max_depth=1)
        finally:
            # boofuzz 0.4.2 的 FuzzLoggerDb 常驻持有 SQLite 连接（session._db_logger._database_connection）：
            # Windows 上若不先关闭句柄，离开 TemporaryDirectory 时会报 WinError 32 文件被占用。
            try:
                session._db_logger._database_connection.close()
            except Exception:
                # 关闭失败不掩盖本次模拟统计结果；上层 ignore_cleanup_errors 兜底清理。
                pass
    # 汇总行与本地语料模式格式完全一致，方便横向对比 boofuzz 用例与手工边界样本的分布。
    print(f"SUMMARY cases={conn.sent_count} reasons={dict(conn.reasons)} tags={dict(conn.tags)}")
    return conn.reasons, conn.tags


def main():
    """命令行入口：参数校验、依赖检查、分派运行并返回明确退出码（0/2/3/4）。"""
    # Unicorn 顶层导入失败时优先报依赖错误（退出码 3），避免后续 Uc() 报 TypeError。
    if Uc is None:
        print("E_DEP unicorn not installed: python -m pip install 'unicorn>=2.1,<3'")
        return 3
    # 参数解析错误（含 parse_int_auto 失败）由 argparse 自行退出码 2。
    args = build_parser().parse_args()
    # 手工校验三重预算下限与入口 Thumb 位：budget 过小防误用，入口偶地址在 Thumb 下无意义。
    if (args.max_cases < 1 or args.max_insns < 10 or args.timeout_us < 1000
            or not (0 <= args.entry_offset < FLASH_SIZE) or (args.entry_offset & 1) == 0):
        print("E_ARG require max-cases>=1, max-insns>=10, timeout-us>=1000, odd entry-offset in Flash")
        return 2
    # 互斥输入源检查：--boofuzz 与 --corpus-dir 不能同时指定。
    if args.boofuzz and args.corpus_dir is not None:
        print("E_ARG choose only one input source: --boofuzz or --corpus-dir")
        return 2

    # 加载固件失败（不存在、无权限、空文件或超 64 KiB）统一报 E_FW 并返回 2。
    try:
        firmware = load_firmware(args.firmware)
    except (OSError, ValueError) as exc:
        print(f"E_FW {exc}")
        return 2

    # 按所选输入源分派执行；语料读取/参数 ValueError 归退出码 2，运行期其他异常归退出码 4。
    try:
        if args.boofuzz:
            run_boofuzz(firmware, args)
        elif args.corpus_dir is not None:
            cases = load_corpus_cases(args.corpus_dir, args.max_cases)
            return run_cases(firmware, args, cases)
        else:
            # 默认内置模式同样受 --max-cases 上限截断（默认 30 会完整覆盖全部 6 个样本）。
            run_cases(firmware, args, builtin_cases()[:args.max_cases])
        return 0
    except ValueError as exc:
        print(f"E_CORPUS {exc}")
        return 2
    except RuntimeError as exc:
        # boofuzz 缺失是明确的环境问题，单独映射到退出码 3（E_DEP）。
        if str(exc) == "BOOFUZZ_MISSING":
            print("E_DEP boofuzz not installed: python -m pip install boofuzz==0.4.2")
            return 3
        print(f"E_RUN {exc}")
        return 4
    except Exception as exc:  # boofuzz Session 内部断言或 I/O 异常兜底，不掩盖为正常退出
        print(f"E_RUN {type(exc).__name__}: {exc}")
        return 4


if __name__ == "__main__":
    sys.exit(main())
```
条件：使用 `--boofuzz` 需另装 boofuzz 0.4.x；`web_port=None` 确保不监听本地 Web 端口。若只想快速试自定义固件：`<FIRMWARE_BIN>` 指向从 Flash 起始地址抠出的原始二进制，`<ENTRY_OFFSET>` 用奇数 Thumb 入口偏移（如 `0x101`）。
检测/噪声：boofuzz 在临时目录写 SQLite `fuzz.db` 和 session 文件并在退出时删除；Python 进程不发起网络连接、不监听端口；若误用系统其他工具测试，网络侧应为零外联（与真实 TCP fuzz 卡 [嵌入式fuzz.md](嵌入式fuzz.md) 明显不同）。

## 预期行为与失败分支

- 默认运行（无参数）返回 `0`，依次输出 6 行 `CASE` 加 1 行 `SUMMARY`：
  - `len0`：`reason=RETURNED tag=OK_ECHO`，`tx` 为 `4b`（`K`）。
  - `echo4`：`reason=RETURNED tag=OK_ECHO`，`tx` 为 `414243444b`（`ABCDK`）。
  - `max32`：`reason=RETURNED tag=OK_ECHO`，`tx_total=33`（32 字节 `Z` 回显 + `K`）。
  - `too_long33`：`reason=RETURNED tag=REJECTED_LEN`，`tx` 为 `45`（`E`）。
  - `truncated`（声明 3 字节实给 2 字节）：`reason=BUDGET_OR_TIMEOUT tag=BUDGET_EXHAUSTED`，`tx_total=0`——固件卡在 `UART_STATUS` 轮询，说明「FIFO 空时返回 0 状态位」钩子让死等变成可控预算耗尽，而不是宿主程序卡死。
  - `bad_len255`：`reason=RETURNED tag=REJECTED_LEN`，`tx` 为 `45`。
- `--boofuzz --max-cases 30`（boofuzz 已安装时）返回 `0` 并输出 `SUMMARY cases=30 ...`，标签分布通常同时包含 `OK_ECHO`、`REJECTED_LEN`、`BUDGET_EXHAUSTED` 或 `OTHER_OUTPUT`（取决于 boofuzz 变异索引命中的字节）；`cases` 精确不超过 `--max-cases`。
- 失败分支与退出码：
  - 退出码 `2`（`E_ARG`/`E_FW`/`E_CORPUS`）：预算参数过小、`--entry-offset` 传了偶数（忘记 Thumb bit0=1）、`--firmware` 文件不存在/为空/超 64 KiB、`--boofuzz` 与 `--corpus-dir` 同时传、语料目录不存在或没有 `.bin` 文件。`argparse` 自身的类型错误同样返回 `2`。
  - 退出码 `3`（`E_DEP`）：未安装 `unicorn` 或显式 `--boofuzz` 但未安装 `boofuzz`。
  - 退出码 `4`（`E_RUN`）：boofuzz `Session` 内部异常或不可恢复运行错误。
  - 单帧模拟内部返回 `EMU_FAULT` **不会**使整批脚本返回非 0——它的代表意义是「这一条输入让固件执行到了未映射内存或非法指令」，在 fuzz 里属于值得保存的重点观测信号（单帧 `EMU_FAULT` 不一定是模拟器缺陷，也可能是固件缺少某个未 Hook 的内存/外设映射或指针表初始化）。

## 对应检测观测

- 本卡纯离线本地进程内模拟，不连接真实串口/网络，因此在目标网络侧和真实硬件 UART 控制器上**没有外部事件**。可观测点集中在运行分析脚本的主机/VM：
  - 进程与命令行：Python 解释器启动 `unicorn_mmio_emu.py`，加载 `unicorn`（`unicorn_py3`）动态库或可选导入 `boofuzz`；命令行参数含 `--firmware`、`--max-insns`、`--boofuzz` 等。
  - 文件与系统调用：读取 `<FIRMWARE_BIN>` 或 `<CORPUS_DIR>/*.bin`；`--boofuzz` 模式在系统临时目录（`%TEMP%` 或 `/tmp`）短暂创建并删除 `unicorn-fuzz-*` 目录内的 `fuzz.db`、`fuzz.session`（EDR 文件创建/删除事件会看见，属正常行为）。
  - CPU 与资源：单进程 CPU 使用率高（纯计算密集模拟）、内存占用随 `FLASH_SIZE+RAM_SIZE` 与 Python 对象开销固定增长（每个用例新建 Uc 由 GC 回收，若大批用例内存持续上涨可检查闭包引用是否累积）。
- 仿真边界引发的「误报/假异常」核对：若自定义固件片段大量出现 `EMU_FAULT` 且报错含 `UC_ERR_FETCH_UNMAPPED` 或 `UC_ERR_READ_UNMAPPED`，第一排查方向是固件中向量表字面量池（`ldr rX, =...`）指向了本卡未映射的外设/RAM 地址或 `.bss/.data` 初始化代码未执行，而非输入触发了内存破坏；补充映射对应地址（并在 `on_mmio_read` 提供合理默认值）后再对比结果差异。ATT&CK 映射不适用（纯防御研究离线工具），写卡时无需硬套攻击技术编号。

## 清理与回滚

- 本卡不修改系统配置、注册表、服务或真实设备闪存；关闭 Python 进程即释放全部 Unicorn 虚拟内存与钩子。
- boofuzz 模式使用 `tempfile.TemporaryDirectory()` 自动清理临时数据库；若进程被 `kill -9` 强杀导致临时目录残留，手动删除系统临时目录下 `unicorn-fuzz-*` 目录即可（确认只删本脚本前缀目录）。
- 如用户自行把第 3 段改成落盘失败样本（默认版本不落盘），清理时只删除自己指定输出目录下的测试样本文件；虚拟环境 `<VENV_DIR>` 不需要时直接删除整个虚拟环境目录。

## 来源与许可

- **自写部分**：本卡脚本为项目自行补写，采用 **MIT** 许可。80 字节演示固件字节由本卡对应的 Thumb-1 指令序列汇编生成，无第三方版权代码；脚本在固定窗口下于本机用 Python 3.12、unicorn 2.1.2、boofuzz 0.4.2 做过拼接运行核对（卡头证据状态保守记为 `文档核对`）。
- **Unicorn Engine 上游源码与 API 核对**：
  - 仓库 <https://github.com/unicorn-engine/unicorn>，tag `v2.1.4`，固定 commit `8028ec436f2d9376525352dd38ed9ed6b9f6be10`，许可 **GPL-2.0**（[COPYING](上游原文/unicorn/COPYING)）；独立归档，不并入自写 MIT 内容。
  - 库内引用文件（均位于 [上游原文/unicorn/](上游原文/unicorn/)）：`include/unicorn/unicorn.h`（第 385 行 `UC_HOOK_MEM_READ` 枚举、第 429–430 行 pre-read 触发顺序注释、第 1047 行 `uc_emu_start` 与第 1088 行 `uc_hook_add` 原型）、`include/unicorn/arm.h`（第 83–85 行 `UC_ARM_REG_LR/PC/SP` 寄存器常量枚举）、`bindings/python/unicorn/unicorn_py3/unicorn.py`（第 523 行 `reg_write`、第 748 行 `emu_start(begin, until, timeout=0, count=0)`、第 771 行 `emu_stop`、第 818 行 `mem_map`、第 984 行 `mem_write`、第 1030 行 `hook_add`）、`bindings/python/tests/test_arm.py`（第 69–72 行 `UC_MODE_THUMB` 与 `mem_map` 示例）。`mem_map` 大小按 Unicorn 要求为 4 KiB 页对齐（本卡各映射尺寸均为 `0x1000` 整数倍）。
- **QEMU MPS2/MPS3 官方机器文档（对照整板仿真与简单 MMIO 模拟差异）**：URL <https://www.qemu.org/docs/master/system/arm/mps2.html>（抓取时页面版本标注 QEMU `11.2.50`，GPL-2.0+ 文档许可，已归档 [上游原文/qemu-docs/mps2.html](上游原文/qemu-docs/mps2.html)；独立归档不并入自写 MIT）。用途对照：QEMU `mps2-an385`/`mps3-an547` 整板机器提供 ARM Cortex-M 向量表启动、NVIC、SysTick 和真实 MPS2 外设 UART 布局，而本卡是单函数片段级模拟，外设寄存器地址与行为需由使用者按目标板卡自行适配，不能把本卡示例 UART `0x40004400` 当成 MPS2 标准 UART0 地址。
- **boofuzz 依赖说明**：上游 <https://github.com/jtpereyda/boofuzz>，本卡调用公开 `Session`、`Target`、`ITargetConnection`（`open`/`close`/`recv`/`send`/`info`）与 `s_initialize`/`s_byte`/`s_string` API；boofuzz 按其原上游许可发布，本卡不复制其源码，仅运行时动态调用。
- **取得时间与适用条件**：上游源码/文档取得与核对日期均为 **2026-12-24**。适用于自有或授权固件的片段级逆向分析、协议解析边界学习与隔离 fuzz 实验；不可把局部片段模拟结论直接外推为整机硬件时序/中断行为结论。
