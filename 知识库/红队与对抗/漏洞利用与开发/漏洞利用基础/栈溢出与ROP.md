# 栈溢出与 ROP

本页说明 Linux 用户态（x86-64 为主，兼顾 32 位）的栈帧、如何用 pwntools 定位覆盖返回地址的偏移、ROP 链的构成与 pwntools 接口，以及用 GDB 调试时的观察点。示例代码是“自有靶场中如何使用 API”的静态示意，未在本库执行。x86-64 System V 调用约定、栈对齐等属于通用 ABI 知识，会单独标明为“通用解释”，与归档原文区分。

## 一、栈帧与返回地址

通用解释（x86-64 System V 用户态、无内联、常规栈向低地址增长时）：

```text
高地址
| 调用者的栈 |
| 第 7 个及以后的参数（如有） |
| 返回地址（8 字节） |  <- 进入被调用函数时位于 rsp；call 指令压入
| 被调用者保存的 rbp（8 字节） |  <- 被调用函数序言 push rbp 后位于 rsp
| 局部变量 / 定长缓冲区（例如 char buf[64]） |  <- rbp - N 一带
低地址
```

函数返回序列通常是 `leave; ret`（等价于 `mov rsp, rbp; pop rbp; ret`）。`ret` 从 `[rsp]` 取出返回地址传给 `rip`。因此从低地址的缓冲区向高地址写入过多数据时，先覆盖局部变量和填充，再覆盖保存的 `rbp`，最后覆盖 `[rbp+8]` 的返回地址；再往后还有调用者栈上的数据。偏移是否正好为 `缓冲区大小 + 8`，取决于编译器栈布局、对齐、是否使用被调用者保存寄存器，必须看目标二进制，不能仅凭源码变量顺序断言。

32 位 cdecl 下参数在栈上传递，返回地址布局不同（`[ebp]` 保存旧 `ebp`，`[ebp+4]` 为返回地址，`[ebp+8]` 起是参数）；x86-64 使用 `rdi, rsi, rdx, rcx, r8, r9` 传递前六个整型/指针参数，其余在栈上。Windows x64 前四个参数为 `rcx, rdx, r8, r9`，并在栈上为被调用者保留 32 字节 shadow space。写 ROP 链前必须先确定目标平台的 ABI。

CS:APP、系统编程教程中对栈帧有更细的说明；本专题只保存了 pwntools 与官方缓解文档，没有另建 ABI 通用教材。

## 二、用 pwntools 定位偏移

- `cyclic(20)` 产生 `b'aaaabaaacaaadaaaeaaa'`；文档演示：假设崩溃时 `EIP = 0x62616166`（即 `b'faab'` 的小端打包），`cyclic_find(b'faab')` 返回 `120`（[intro.rst#L200-L207](上游原文/pwntools/docs/source/intro.rst#L200-L207)）。这里的 120 是文档示例值，不是某个二进制固定偏移。
- 实测流程（通用步骤）：向溢出入点发送足够长的 `cyclic(N)`（N 要超过可能的缓冲区长度）；在本机 GDB 中触发崩溃；读取 `rip`（32 位看 `eip`）；把寄存器值的低 8 字节或对应模式片段交给 `cyclic_find`/`cyclic_find(p64(rip))` 求偏移。若栈上有 canary，输入在到达返回地址前会先触发 `__stack_chk_fail`，偏移不能直接从 RIP 读取，需先绕过/泄露 canary。
- 相关基础：`p32`/`u32` 等打包与解包等价于 `struct`（[intro.rst#L99-L119](上游原文/pwntools/docs/source/intro.rst#L99-L119)）；`context.arch`、`os`、`endian`、`word_size` 可全局设置，`context(...)` 可一次设置多项（[#L121-L145](上游原文/pwntools/docs/source/intro.rst#L121-L145)）；`context.log_level = 'debug'` 打印 tube 收发数据（[#L151-L160](上游原文/pwntools/docs/source/intro.rst#L151-L160)）。
- `process('/bin/sh')`、`sendline`、`recvline(timeout=...)`、`interactive()` 等 tube 操作见 [intro.rst#L30-L77](上游原文/pwntools/docs/source/intro.rst#L30-L77)；`ssh(...)` 用于通过 SSH 在远端主机上启动进程（[#L80-L97](上游原文/pwntools/docs/source/intro.rst#L80-L97)）。在自有靶场中运行本地目标即可；远程只应对自己控制的主机使用。

## 三、控制返回地址之后：ROP

### 1. 为什么需要 ROP

栈上是数据；DEP/NX 使栈内存不可执行（Windows 的说明见 [data-execution-prevention.md#L11-L21](上游原文/microsoft-win32/desktop-src/Memory/data-execution-prevention.md#L11-L21)，Linux 内核文档在 [self-protection.rst#L40-L68](上游原文/linux/Documentation/security/self-protection.rst#L40-L68) 说明代码页不可写、数据页不可执行）。ROP（Return Oriented Programming）把控制流交给已有可执行代码中的短指令序列（gadget），多数以 `ret` 结尾。由于每个 gadget 的地址来自可执行映像或库，攻击者不需要在数据页上执行新指令。

通用解释：一个典型 x86-64 ROP 链由“gadget 地址、紧接着的参数或填充值”交替组成。例如 `pop rdi; ret` 会从栈上取下一个 8 字节放入 `rdi`，再 `ret` 到下一个地址；因此可以布置 `[gadget, 值, 函数地址, 返回后续的地址, 参数...]` 来调用目标函数。PIE 或 ASLR 下，这些地址要基于泄露的基址计算；完整 RELRO、GOT 只读、无泄露时需要考虑别的路径（本专题不展开）。

### 2. 栈对齐与 ABI

通用解释：System V AMD64 ABI 要求执行 `call` 前 `rsp` 为 16 字节对齐（进入被调用函数后为 8 模 16），某些依赖 SSE 的库函数（如 `movaps` 指令）在栈未对齐时会崩溃。ROP 链常插入一个只含 `ret` 的 gadget 来补 8 字节，从而纠正栈对齐。不是所有情况下都必需，但函数调用前应依据实际 ABI 检查；Windows x64 的参数寄存器与 shadow space 也不同。`pwnlib.rop` 文档说明 `ROP.call` 知道如何按标准 Linux ABI 生成函数调用（[rop.py#L97-L100](上游原文/pwntools/pwnlib/rop/rop.py#L97-L100)），其 `call` 方法签名带 `abi=None` 参数（[rop.py#L1264](上游原文/pwntools/pwnlib/rop/rop.py#L1264)），可显式指定。

### 3. 用 pwntools 构造链

`pwnlib.rop.rop` 文档开头说明：`ROP(binary)` 会从二进制查找符号与 gadget，`rop.eax` 这样的属性返回 `Gadget(地址, 指令, 寄存器, 长度)`；`rop(eax=..., ecx=...)` 一次设置多个寄存器，比逐个赋值更可能命中一条多 `pop` gadget；`rop.raw(value)` 直接追加栈值；`rop.call('read', [4, 5, 6])` 生成带标准 ABI 参数布置的函数调用，`rop.dump()` 以可读形式列出每个槽位（[rop.py#L1-L120](上游原文/pwntools/pwnlib/rop/rop.py#L1-L120)）。`bytes(rop)` 或 `rop.chain()` 得到链的字节串（[rop.py#L545-L556](上游原文/pwntools/pwnlib/rop/rop.py#L545-L556)、[`chain` 定义 L1137](上游原文/pwntools/pwnlib/rop/rop.py#L1137)）。

核心 API 对应（行号以归档文件为准）：

| API | 作用/约束 | 行号 |
| --- | --- | --- |
| `ROP(elfs, base=None, badchars=b'')` | 传入 ELF、路径或字节串；`base` 为链首的栈地址（已知时）；`badchars` 排除地址含禁用字节的 gadget | [L657-L663](上游原文/pwntools/pwnlib/rop/rop.py#L657-L663) |
| `ROP.from_blob(blob, ...)` | 从字节串构造 ELF 再建 ROP 对象 | [L694-L697](上游原文/pwntools/pwnlib/rop/rop.py#L694-L697) |
| `rop(eax=..., ...)` / `setRegisters(dict)` | 设置寄存器；文档说明这本质上是集合覆盖问题（NP-hard），工具按多项式时间启发式处理 gadget | [L699-L718](上游原文/pwntools/pwnlib/rop/rop.py#L699-L718)、[L803](上游原文/pwntools/pwnlib/rop/rop.py#L803) |
| `rop.raw(value)` | 追加一个原始栈槽（值或 gadget） | [L1370](上游原文/pwntools/pwnlib/rop/rop.py#L1370) |
| `rop.call(resolvable, arguments=(), abi=None, ...)` | 生成函数调用序列，自动解析符号并布置参数 | [L1264](上游原文/pwntools/pwnlib/rop/rop.py#L1264) |
| `rop.find_gadget(instructions)` | 按指令列表查找 gadget；返回可能为 `None`，使用前要判空 | [L1350](上游原文/pwntools/pwnlib/rop/rop.py#L1350) |
| `rop.search(move=0, regs=None, order='size')` | 在满足寄存器约束的 gadget 中搜索 | [L1612](上游原文/pwntools/pwnlib/rop/rop.py#L1612) |
| `rop.build(...)` / `rop.chain()` / `rop.dump()` | 解析链、输出链字节或可读栈视图 | [L918](上游原文/pwntools/pwnlib/rop/rop.py#L918)、[L1137](上游原文/pwntools/pwnlib/rop/rop.py#L1137)、[L1150](上游原文/pwntools/pwnlib/rop/rop.py#L1150) |
| `rop.eax`（属性访问）/ `rop.eax = 0x...` | 按寄存器名取/设 gadget；由 `__getattr__`/`__setattr__` 实现 | [L1744](上游原文/pwntools/pwnlib/rop/rop.py#L1744)、[L1823](上游原文/pwntools/pwnlib/rop/rop.py#L1823) |

`ROP.__init__` 内部导入 `ropgadget` 挖掘 gadget；`badchars` 作为集合保存（[L664-L690](上游原文/pwntools/pwnlib/rop/rop.py#L664-L690)）。当 `badchars=b'\x00'` 且某 gadget 地址含 0 字节时，该 gadget 会不可用；类文档用一个 `ret` 二进制演示了过滤器生效后 `r.gadgets == {}`、`r.ret is None`（[L639-L647](上游原文/pwntools/pwnlib/rop/rop.py#L639-L647)）。

下面的片段仅用于说明接口组合，不是可直接运行的利用脚本；需要真实的 `./chall_amd64` 及其符号：

```python
from pwn import *

context.clear(arch="amd64", os="linux")
elf = ELF("./chall_amd64")                 # 自建靶场的 ELF；PIE 时地址需运行时基址
rop = ROP(elf)
write_plt = elf.plt["write"]              # 仅当目标确实有该 PLT 项
buf = elf.bss(0x200)                       # 仅示意：可写区地址；需核对映射和大小
rop.call(write_plt, [1, buf, 8])           # 生成 write(1, buf, 8) 的参数布置与调用
print(rop.dump())                          # 检查 gadget、参数槽、对齐特有填充
gadget = rop.find_gadget(["pop rdi", "ret"])
if gadget is not None:
    print(hex(gadget.address))
chain = bytes(rop)
```

`ELF('/bin/cat')` 的文档示例展示了运行期查询符号/GOT/PLT 地址：`e.address`、`e.symbols['write']`、`e.got['write']`、`e.plt['write']`，以及 `e.read`、`e.asm`、`e.save`（[intro.rst#L209-L232](上游原文/pwntools/docs/source/intro.rst#L209-L232)）。这只是说明“不要硬编码”；被演示的 `/bin/cat` 是 pwntools 测试用的系统二进制，不是本专题保存的目标。

### 4. SROP 与 ret2dlresolve 的入口

归档的 `docs/source/rop/srop.rst` 与 `ret2dlresolve.rst` 只是自动文档入口（`.. automodule::`），实际 API 文档在未归档的 `pwnlib/rop/srop.py`、`pwnlib/rop/ret2dlresolve.py` 中；本专题不提供这两者的源码拆解。可以确认的内容：

- `srop.rst` 的标题是 `pwnlib.rop.srop` 模块与 Sigreturn Oriented Programming（[srop.rst#L13-L17](上游原文/pwntools/docs/source/rop/srop.rst#L13-L17)）。通用解释：SROP 利用 `sigreturn` 系统调用从栈上的信号帧恢复寄存器上下文，从而在一次控制流里设置多个寄存器；它需要能触发相应系统调用。
- `ret2dlresolve.rst` 的标题是 `pwnlib.rop.ret2dlresolve` 模块（[ret2dlresolve.rst#L6-L10](上游原文/pwntools/docs/source/rop/ret2dlresolve.rst#L6-L10)）。通用解释：ret2dlresolve 通过伪造动态链接解析所需的数据结构，借运行时链接器解析函数符号；适用条件与二进制链接方式有关。
- `ROP` 类文档在演示 32 位 i386 链时，`rop.call('execve', ...)` 的输出展示了一个 `Sigreturn Frame`，其中列出 `gs`、`fs`、`es`、`ds`、`edi`、`esi`、`ebp`、`esp`、`ebx`、`edx`、`ecx`、`eax`、`eip`、`cs`、`eflags` 等字段（[rop.py#L565-L598](上游原文/pwntools/pwnlib/rop/rop.py#L565-L598)）。这说明 ROP 工具可以为 sigreturn 布置帧，但该例是 i386 文档示例，不是本库实测结果。

## 四、pwntools 的 GDB 调试接口

[gdb.py](上游原文/pwntools/pwnlib/gdb.py) 开头说明：利用开发中常在 GDB 下调试目标，`attach` 附着到已有进程，`debug` 在调试器下启动新进程并停在第一条指令，`debug_shellcode` 构建一个包含所给 shellcode 的二进制并在调试器中启动；`attach`/`debug` 都接受传给 GDB 的脚本（[gdb.py#L1-L41](上游原文/pwntools/pwnlib/gdb.py#L1-L41)）。`attach(..., api=True)` 或 `debug(..., api=True)` 可启用 GDB Python API（经 RPyC），文档标注它是实验特性：只支持 Python 3（GDB 的 Python 主版本需与 pwntools 一致）、只支持本地进程，并建议用 `continue_and_wait` / `continue_nowait` 而非依赖 `gdb.execute('continue')` 的同步性（[#L43-L91](上游原文/pwntools/pwnlib/gdb.py#L43-L91)）。对共享库函数设断点（如 `malloc`）的建议是先在入口点停下、再用 pending breakpoint，因为直接用 `b malloc` 可能命中 PLT、链接器内部 `malloc` 等多个位置（[#L464-L480](上游原文/pwntools/pwnlib/gdb.py#L464-L480)）。

脚本里若不想每次都注释 `attach`，可在命令后加 `NOPTRACE` 参数或设置环境变量 `PWNLIB_NOPTRACE=1`，使附着变为空操作（[gdb.py#L96-L110](上游原文/pwntools/pwnlib/gdb.py#L96-L110)）。

调试脚本的骨架（文字模板，不对应具体二进制）：

```python
# 自建靶场中：先 process() 再 attach；或直接 debug() 从入口停住
io = process(["./chall_amd64"])
# gdb.attach(io, gdbscript="""
#   set pagination off
#   set disassembly-flavor intel
#   break *main+0x123          # 地址以反汇编结果为准
#   continue
# """)
```

手工 GDB 观察点（模板）：

```text
# 以下命令在本地自建程序上使用；未执行
set pagination off
# 运行并查看崩溃
run < crash_input.bin
info program
info registers rip rsp rbp rdi rsi rdx
x/8i $rip
x/24gx $rsp
# 若要观察函数入口与栈：在函数前下断点后单步
break *FUNC_ADDR
continue
x/32gx $rsp
p/x *(unsigned long*)($rbp+8)   # 通用解释：x86-64 常规帧下的返回地址位置
```

常见崩溃信号（通用解释）：`SIGSEGV` 可直接来自 `rip` 被改成非法地址，也可能来自栈 canary 检查失败之后的终止路径；glibc 的 `malloc_printerr` 会给出可读诊断（如链表/大小检查失败）并 `abort`，通常对应 `SIGABRT`。记录时写原始信号、故障地址和 `bt`，不要只写“崩了”。

## 五、缓解与 ROP 的衔接

- **栈 canary**：函数返回前校验；没有泄露而直接线性覆盖，通常先触发 canary 失败，而不是得到 RIP 控制（Linux 内核文档的说明见 [self-protection.rst#L151-L159](上游原文/linux/Documentation/security/self-protection.rst#L151-L159)；文档也提醒 canary 是统计防御，秘密值可能经信息泄露暴露，[#L204-L218](上游原文/linux/Documentation/security/self-protection.rst#L204-L218)）。
- **NX/DEP**：迫使利用复用现有代码（ROP/ret2libc），而不是在栈或堆上执行新机器码。
- **PIE 与 ASLR**：使代码、库、栈、堆地址随机化；链所需的 gadget/函数地址、`base`、数据区地址要基于某个已知或泄露的值。pwntools 的 `ROP(elf, base=...)` 参数就是为已知链起始地址准备的（[rop.py#L657-L663](上游原文/pwntools/pwnlib/rop/rop.py#L657-L663)）。
- **CFG**：面向 Windows 间接调用目标校验，不校验 `ret`（详见 [缓解机制-Windows与Linux.md](缓解机制-Windows与Linux.md)）。
- **CET 影子栈 / IBT**：若影子栈在用户态实际启用，覆写返回地址后将无法直接通过 `ret` 跳转；IBT 还限制间接分支目标（[shstk.rst#L10-L23](上游原文/linux/Documentation/arch/x86/shstk.rst#L10-L23)）。

## 六、边界与待实测清单

- 本页所有脚本片段和 GDB 命令均为静态模板，未在库机器运行；`ROP` 方法的可用性取决于目标架构、ELF 类型及 `ropgadget` 是否安装。
- 未归档 SROP/ret2dlresolve 的实际实现模块，也未归档 pwntools 的 `ELF` 实现（`pwnlib/elf/elf.py` 在上游当前目录结构中不存在，本次拉取未取到；只归档了文档 `docs/source/elf.rst` 与 `intro.rst` 中的用法）。
- ABI 与栈对齐属于通用知识；若要在具体二进制上确认，应以编译器生成的反汇编和实际调试为准。