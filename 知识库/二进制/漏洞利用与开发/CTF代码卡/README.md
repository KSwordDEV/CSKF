# CTF 与二进制利用工具链代码卡

本目录收录 R-CTF-01、R-CTF-08、R-CTF-09、R-CTF-12、R-CTF-13、R-CTF-15 的代码卡，提供 pwntools、z3、angr、Capstone/Unicorn、AFL++ 与栈溢出模板的自写源码。所有示例只针对自建或明确授权的 CTF/隔离靶场，不在仓库中提交二进制、运行日志、真实凭据或第三方主机信息。

| 编号 | 代码卡 | 主题 | 证据状态 |
| --- | --- | --- | --- |
| R-CTF-01 | [pwntools 线性栈溢出脚本模板](pwntools基础.md) | ELF 解析、偏移载荷、本地/远程交互 | 靶场实测 |
| R-CTF-08 | [z3 约束求解脚本模板](z3约束求解.md) | BitVec 相邻 XOR、可打印范围、整数 sat/unsat | 靶场实测 |
| R-CTF-09 | [angr 符号执行脚本模板](angr符号执行.md) | 符号 argv、find/avoid 地址探索 | 靶场实测 |
| R-CTF-12 | [Capstone 与 Unicorn 代码片段仿真模板](capstone与unicorn.md) | 反汇编、用户态内存映射与指令跟踪 | 靶场实测 |
| R-CTF-13 | [AFL++ 持久模式 fuzz 驱动模板](AFL++与fuzz驱动.md) | `__AFL_LOOP`、覆盖率、合成崩溃保存 | 靶场实测 |
| R-CTF-15 | [栈溢出利用脚本模板集](溢出模板.md) | ret2text、ret2libc、ret2csu、format string | 靶场实测 |

## 判读要点

- 先确认目标环境与保护机制：`checksec`、ELF 位数、符号表、GOT/PLT 与 libc 版本决定模板是否适用。
- 代码卡中的 `条件：` 对应本段运行前提，`检测/噪声：` 描述本地靶场可观察行为；不要把自建 fixture 的地址、偏移或标记硬编码到其他目标。
- 需要命令级操作（r2、GDB、pwndbg/GEF、ROPgadget、libc 匹配、seccomp 等）时，转到 [CTF 命令卡](../CTF命令卡/README.md) 与 [漏洞利用基础](../漏洞利用基础/栈溢出与ROP.md)。
- 模板只在授权 CTF/隔离靶场运行；先用本地进程验证，再按需替换占位符。

## 相关入口

- [漏洞利用与开发](../README.md)
- [CTF 命令卡](../CTF命令卡/README.md)
- [Shellcode 命令卡](../Shellcode命令卡/README.md)
- [二进制知识库](../../README.md)
- [RED-HANDOFF 待办](../../../../RED-HANDOFF.md)

<!-- kb-navigation:start -->

- [AFL++与fuzz驱动.md](AFL++与fuzz驱动.md)
- [angr符号执行.md](angr符号执行.md)
- [capstone与unicorn.md](capstone与unicorn.md)
- [pwntools基础.md](pwntools基础.md)
- [z3约束求解.md](z3约束求解.md)
- [溢出模板.md](溢出模板.md)

<!-- kb-navigation:end -->
