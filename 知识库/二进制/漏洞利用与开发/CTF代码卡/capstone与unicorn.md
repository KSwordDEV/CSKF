# Capstone 与 Unicorn 代码片段仿真模板（R-CTF-12）

语言/运行时：Python 3.11+（capstone 5.0.7、unicorn 2.1.4） ｜ 平台与架构：x86-64 用户态字节片段 ｜ 依赖与版本：Python 3.11+、capstone 5.0.7、unicorn 2.1.4 ｜ 前提与权限：仅对自建或获授权的 CTF 代码片段使用；可在隔离进程映射仿真内存 ｜ 动作：把十六进制机器码反汇编为指令表，在 Unicorn 中映射代码/栈内存、记录执行地址、在返回哨兵处停止并输出 RAX 与轨迹 ｜ 占位符：`<CODE_HEX>`、`<BASE_ADDR>`、`<STACK_TOP>`、`<SENTINEL_ADDR>` ｜ 证据状态：靶场实测

## 用途与边界

本卡用 Capstone 检查 x86-64 字节片段，再用 Unicorn 在用户态模拟执行最小片段（例如 `mov rax, 42; add rax, 8; ret`），适合验证 CTF 中的算术、栈和寄存器行为。Unicorn 只做 CPU/内存仿真，不提供操作系统系统调用、文件系统或网络语义；片段若执行 `syscall`、访问未映射内存或没有以 `ret` 到达哨兵，脚本会报告异常或停止。它不替代完整调试器，也不能用来对真实生产进程进行未授权注入。

## 依赖与运行前检查

- 安装：`python3 -m pip install capstone==5.0.7 unicorn==2.1.4`；校验版本：`python3 -c "import capstone, unicorn; print(capstone.__version__, unicorn.__version__)"`。
- 输入 `<CODE_HEX>` 应是不含 `0x` 前缀的十六进制字节串（可带 `\x` 或空格，脚本会清理）；确保最后一条指令为 `ret`，且返回地址哨兵与控制流约定一致。
- 校验：`python3 -m py_compile emu_demo.py`

## 代码

### 1. emu_demo.py：反汇编、内存映射、指令跟踪与结果打印

`parse_code` 统一清理十六进制字符串；`show_disassembly` 用 Capstone x86-64 解码并打印地址、助记符和操作数；`run_emulation` 创建 `Uc(UC_ARCH_X86, UC_MODE_64)`，映射代码页与两页栈，写入哨兵返回地址，注册 `UC_HOOK_CODE` 记录每条指令地址并在 `UC_HOOK_MEM_INVALID` 中报告非法访问后停止；`main` 组合反汇编与执行，输出 `traced` 地址列表和最终 `RAX`。

```python
# emu_demo.py 第 1/1 段：Capstone 反汇编与 Unicorn 用户态仿真
#!/usr/bin/env python3
"""Linear-disassemble x86-64 bytes with Capstone, then emulate with Unicorn."""
import argparse
import sys
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from unicorn import (Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_CODE,
                     UC_HOOK_MEM_INVALID)
from unicorn.x86_const import UC_X86_REG_RAX, UC_X86_REG_RSP

# Unicorn maps memory in page-sized regions; 0x1000 is the x86-64 page size.
PAGE = 0x1000


def parse_code(text):
    """Accept hex bytes with spaces or \\x escapes; reject empty or invalid input."""
    cleaned = text.replace("\\x", "").replace(" ", "").replace(",", "")
    try:
        code = bytes.fromhex(cleaned)
    except ValueError as exc:
        # Non-hex input is a usage error, not an emulation failure.
        raise SystemExit(f"invalid hex code: {exc}") from exc
    if not code:
        raise SystemExit("empty code")
    return code


def show_disassembly(code, base):
    """Print each decoded instruction and return the total decoded byte count."""
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    total = 0
    for insn in md.disasm(code, base):
        # Capstone yields address, mnemonic and operands as separate fields.
        print(f"0x{insn.address:x}: {insn.mnemonic} {insn.op_str}")
        total += insn.size
    if total != len(code):
        # Trailing bytes mean the input is data, not a complete instruction stream.
        print(f"warning: decoded {total}/{len(code)} bytes", file=sys.stderr)
    return total


def run_emulation(code, base, stack_top, sentinel, steps):
    """Map code and stack pages, hook execution, and stop at a ret sentinel."""
    mu = Uc(UC_ARCH_X86, UC_MODE_64)
    code_page = base & ~(PAGE - 1)
    # Map one page for code and two pages for a downward-growing stack.
    mu.mem_map(code_page, PAGE)
    mu.mem_map(stack_top - 2 * PAGE, 2 * PAGE)
    mu.mem_write(base, code)
    # The ret at the end of the snippet pops this sentinel as its return address.
    mu.mem_write(stack_top - 8, sentinel.to_bytes(8, "little"))
    mu.reg_write(UC_X86_REG_RSP, stack_top - 8)

    trace = []

    def on_code(uc, address, size, user_data):
        """Record each instruction address for a compact execution trace."""
        trace.append(address)

    def on_invalid(uc, access, address, size, value, user_data):
        """Report an unmapped access and stop emulation cleanly."""
        # Returning False stops emu_start instead of raising on bad memory.
        print(f"invalid memory: access={access} addr=0x{address:x} size={size}")
        return False

    mu.hook_add(UC_HOOK_CODE, on_code)
    mu.hook_add(UC_HOOK_MEM_INVALID, on_invalid)
    try:
        # until=sentinel returns after the closing ret without executing the sentinel.
        mu.emu_start(base, sentinel, count=steps)
    except Exception as exc:
        # Keep the trace on faults so malformed snippets stay diagnosable.
        print(f"emulation stopped: {exc}")
        return None, trace
    # Read the result register after emulation stops at the sentinel.
    return mu.reg_read(UC_X86_REG_RAX), trace


def main():
    """Parse addresses, disassemble, emulate and print the final RAX."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--code-hex", required=True)
    parser.add_argument("--base", type=lambda x: int(x, 0), default=0x1000000)
    parser.add_argument("--stack-top", type=lambda x: int(x, 0), default=0x2000000)
    parser.add_argument("--sentinel", type=lambda x: int(x, 0), default=0x3000000)
    parser.add_argument("--steps", type=int, default=1000)
    args = parser.parse_args()
    code = parse_code(args.code_hex)
    show_disassembly(code, args.base)
    rax, trace = run_emulation(code, args.base, args.stack_top,
                               args.sentinel, args.steps)
    print("traced:", [hex(x) for x in trace])
    if rax is None:
        return 1
    print(f"rax={rax} (0x{rax:x})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```
条件：见卡头前提；本段另需 Capstone 与 Unicorn 版本匹配，代码片段不含需要操作系统处理的系统调用或外部内存引用；未映射地址和非法十六进制会进入失败分支。
检测/噪声：纯本地 Python 库分析，不启动目标进程、不访问网络；仅表现为分析机 CPU/内存使用；若采集进程命令线可见 `python3 emu_demo.py ...`；无目标系统遥测。

## 预期行为与失败分支

本地验证命令：

`python3 emu_demo.py --code-hex "48c7c02a0000004883c008c3"`

- 正常：反汇编显示 `mov rax, 0x2a`、`add rax, 8`、`ret`，轨迹包含基址、基址+7、基址+0xb 三个地址，最后输出 `rax=50 (0x32)`，返回 0。
- 非法十六进制或空输入：`parse_code`/`bytes.fromhex` 或 argparse 报错并非零退出。
- 访问未映射内存：Unicorn `UC_HOOK_MEM_INVALID` 打印 `invalid memory` 信息并让 `emu_start` 抛出异常，脚本以错误状态结束。
- 片段含 `syscall` 或缺少 `ret`：Unicorn 不模拟系统调用/不会自动到哨兵，可能因无停止条件、异常或步骤上限结束；应先用反汇编核对片段边界。

## 对应检测观测

本卡不产生目标侧网络、文件或服务变化，只在分析机创建 Python 进程和内存映射；仿真执行的字节不会作为子进程运行，因此不会触发宿主 EDR 的普通进程执行链。若在 CTF 容器里运行，可通过容器审计看到 Python 启动和资源消耗；不要把分析机的 CPU 峰值误判为目标攻击。

## 清理与回滚

脚本不落盘、不改系统配置；结束后删除 `__pycache__` 与临时输入的十六进制文件即可。若在共享环境中运行，确认没有挂起的 Python/Unicorn 进程后退出。

## 来源与许可

- Capstone：<https://github.com/capstone-engine/capstone>，版本 5.0.7，许可 BSD-3-Clause；Unicorn：<https://github.com/unicorn-engine/unicorn>，版本 2.1.4，许可 GPLv2。
- 本卡脚本为本任务自写模板，采用 MIT 许可。

相关入口：[命令卡索引](../CTF命令卡/README.md)、[漏洞利用与开发](../README.md)、[二进制知识库](../../README.md)、[RED-HANDOFF 待办](../../../../RED-HANDOFF.md)。
