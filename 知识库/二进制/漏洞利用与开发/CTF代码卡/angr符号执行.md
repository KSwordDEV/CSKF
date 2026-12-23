# angr 符号执行脚本模板（R-CTF-09）

语言/运行时：Python 3.11+（angr 10.0.9） ｜ 平台与架构：Linux x86-64（本地 ELF；其他架构视 angr 后端支持） ｜ 依赖与版本：angr 10.0.9、claripy（随 angr 安装） ｜ 前提与权限：仅对自建或获授权的 CTF ELF 使用；可在隔离环境读取二进制并承担符号执行的内存/CPU 开销 ｜ 动作：把 `argv[1]` 设为符号字节串，加入可打印与前缀约束，探索到目标地址并避开失败分支，输出满足条件的参数与 stdout ｜ 占位符：`<BINARY>`、`<FIND_ADDR>`、`<AVOID_ADDR>`、`<ARG_LENGTH>`、`<ARG_PREFIX>` ｜ 证据状态：靶场实测

## 用途与边界

本卡演示如何用 angr 对读取 `argv[1]` 的比较型 crackme 做符号执行：入口状态将目标参数初始化为符号字节串，约束为可打印 ASCII，并在给出 `--prefix` 时固定前缀；随后从入口探索到 `--find` 地址并避开 `--avoid` 地址。`--find` 应选在成功输出之后、程序返回之前的地址，才能同时读取 stdout；脚本默认启用 `ZERO_FILL_UNCONSTRAINED_MEMORY` 与 `ZERO_FILL_UNCONSTRAINED_REGISTERS` 以减少无关未约束值导致的符号膨胀。大型真实程序容易发生路径爆炸，应优先缩小输入长度、增加 avoid 地址或使用 `--max-steps` 限制探索深度。

## 依赖与运行前检查

- 安装：`python3 -m pip install angr==10.0.9`；校验：`python3 -c "import angr; print(angr.__version__)"`。
- 先对目标做静态检查，确认 `argv[1]` 的长度与成功/失败分支地址；可用 `objdump -d <BINARY>` 或命令卡中的反汇编工具定位 `--find` 与 `--avoid`。
- 校验：`python3 -m py_compile angr_demo.py`

## 代码

### 1. angr_demo.py：创建符号状态、约束生成与受控探索

`build_state` 用 `angr.claripy.BVS` 创建 `<ARG_LENGTH>` 字节的符号参数，添加可打印字节约束和可选前缀约束，并返回带零填充选项的入口状态；`explore` 先尝试 `simgr.explore(find=..., avoid=..., num_find=1)`，在给出 `--max-steps` 时改为逐次 `step()` 并检查 `found`/`avoid` 集合；`main` 输出求解到的参数字节和 stdout 片段，未找到时打印活动/死亡状态计数并返回 1。

```python
# angr_demo.py 第 1/1 段：符号 argv 约束与地址探索
#!/usr/bin/env python3
"""Find a symbolic argv value that reaches a target address with angr."""
import argparse
import sys
import angr


def make_state(project, binary, length, prefix, zero_fill):
    """Create a symbolic argv[1] with printable-byte constraints."""
    arg = angr.claripy.BVS("arg", length * 8)
    # Zero-fill unconstrained memory so strcmp/libc reads stay deterministic.
    options = set()
    if zero_fill:
        options = {angr.options.ZERO_FILL_UNCONSTRAINED_MEMORY,
                   angr.options.ZERO_FILL_UNCONSTRAINED_REGISTERS}
    state = project.factory.entry_state(args=[binary, arg], add_options=options)
    # Limit each byte to visible ASCII to cut the symbolic state space.
    for index in range(length):
        byte = arg.get_byte(index)
        state.solver.add(byte >= 0x20, byte <= 0x7e)
    # Optional known-prefix constraint comes from an oracle or challenge hint.
    for index, value in enumerate(prefix):
        state.solver.add(arg.get_byte(index) == value)
    return state, arg


def explore(project, state, find_addr, avoid_addrs, max_steps):
    """Run bounded steps or explore(); report found, dead and errored paths."""
    simgr = project.factory.simgr(state)
    if max_steps:
        # Bounded stepping keeps disk/memory usage predictable on big CFGs.
        for _ in range(max_steps):
            if not simgr.active:
                break
            simgr.step()
    else:
        # explore() forks at symbolic branches until find is reached.
        simgr.explore(find=find_addr, avoid=avoid_addrs or None, num_find=1)
    return simgr


def main():
    """Parse addresses, run angr and print the solved argument."""
    parser = argparse.ArgumentParser(description="symbolic argv solver")
    parser.add_argument("--binary", required=True)
    parser.add_argument("--find", type=lambda x: int(x, 0), required=True)
    parser.add_argument("--avoid", type=lambda x: int(x, 0), action="append")
    parser.add_argument("--length", type=int, default=10)
    parser.add_argument("--prefix", default="")
    parser.add_argument("--max-steps", type=int, default=0)
    parser.add_argument("--no-zero-fill", action="store_true")
    args = parser.parse_args()
    if len(args.prefix.encode()) > args.length:
        parser.error("prefix is longer than --length")
    project = angr.Project(args.binary, auto_load_libs=False)
    state, arg = make_state(project, args.binary, args.length,
                            args.prefix.encode(), not args.no_zero_fill)
    simgr = explore(project, state, args.find, args.avoid or [], args.max_steps)
    if not simgr.found:
        print("not found: deadended={} errored={} active={}".format(
            len(simgr.deadended), len(simgr.errored), len(simgr.active)))
        return 1
    found = simgr.found[0]
    answer = found.solver.eval(arg, cast_to=bytes)
    print("arg:", answer)
    print("stdout:", found.posix.dumps(1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
```
条件：见卡头前提；本段另需 `--find` 地址对应成功路径、`--avoid` 地址对应失败或死循环路径，`--length` 与实际输入长度一致；大程序应配合 `--max-steps` 或缩短符号长度。
检测/噪声：符号执行在 Python 进程内分析字节码，不启动目标进程，不访问网络；资源消耗主要是 CPU 与内存；若调试 angr 时用 GDB 或 QEMU 运行目标，则只会看到本地调试进程，不属于目标系统遥测。

## 预期行为与失败分支

本地验证命令（示例地址来自自建 crackme，按实际目标替换）：

`python3 angr_demo.py --binary <BINARY> --find <FIND_ADDR> --avoid <AVOID_ADDR> --length <ARG_LENGTH> --prefix "<ARG_PREFIX>"`

- 成功：输出 `arg: b'flag{angr}'`（示例）与 `stdout: b'win\n'`，返回 0。
- 未找到：打印 `active`、`deadended`、`avoid` 计数并返回 1；可检查 find 地址是否在输出之后、前缀约束是否与实际目标一致，或提高 `--max-steps`。
- 参数长度与前缀冲突、非法地址或文件不存在：脚本以 argparse 错误或 angr 加载错误退出。
- 路径爆炸或内存超限：进程被系统终止或长时间无结果，应限制输入长度/步数并简化约束。

## 对应检测观测

本卡只在分析机运行 angr，不会在目标系统产生登录、进程或网络事件；分析机侧可观察到 Python 进程的 CPU、内存与命令线 `python3 angr_demo.py ...`。若通过 QEMU/GDB 对自建 ELF 做对照调试，会出现本地调试进程和可能的 `ptrace` 记录，这些都限定在隔离练习环境。

## 清理与回滚

关闭分析进程并删除临时符号执行日志、`__pycache__` 与调试器临时文件；脚本不写入目标可执行文件或系统目录，无需回滚系统配置。对真实授权样本应按项目要求销毁临时副本。

## 来源与许可

- angr 官方文档与仓库：<https://github.com/angr/angr>，版本 10.0.9，取得时间 2026-12-23，许可 BSD-2-Clause；claripy 随 angr 分发，许可见其仓库。
- 本卡脚本为本任务自写模板，采用 MIT 许可。

相关入口：[命令卡索引](../CTF命令卡/README.md)、[漏洞利用与开发](../README.md)、[二进制知识库](../../README.md)、[RED-HANDOFF 待办](../../../../RED-HANDOFF.md)。
