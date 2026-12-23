# ROPgadget 与 ropper 命令卡（R-CTF-03）

- 服务：本地 ELF gadget 搜索与 ROP 链辅助 ｜ 端口：不适用 ｜ 动作：枚举 gadget、搜索字符串、过滤坏字节并尝试自动生成链 ｜ 工具：`ROPgadget`、`ropper`、`pwntools` ｜ 适用系统与版本：Linux x86-64；ROPgadget v7.7、ropper 当前版本、pwntools 4.15.0 ｜ 前提：目标 ELF 可读且已确认架构；ROP 利用只在授权靶场执行 ｜ 占位符：`<BINARY>`、`<LIBC>`、`<STRING>`、`<REGEX>` ｜ 证据状态：靶场实测

## 枚举与筛选 gadget

`ROPgadget --binary <BINARY> --only "pop|ret"`
条件：需要枚举目标二进制中所有以 `pop` 或 `ret` 结尾的候选 gadget 时使用。
作用：扫描 ELF 的代码段并输出地址与指令序列；本机小样本实测输出 `0x40112d : pop rbp ; ret`、`0x401016 : ret` 等 3 个唯一 gadget。
`ROPgadget --binary <BINARY> --string "<STRING>"`
条件：需要定位可利用的字符串地址（例如 `/bin/sh` 或程序提示串）时使用。
作用：输出字符串所在虚拟地址；本机实测 `--string "done"` 输出 `0x40201b : done`。
`ROPgadget --binary <BINARY> --only "pop|ret" --badbytes "00"`
条件：目标输入通道会截断 NUL 字节，或需要排除包含指定坏字节的 gadget 时使用。
作用：过滤掉地址或指令字节中含 `00` 的候选项；本机实测小样本筛选后 `Unique gadgets found: 0`，说明不应只凭过滤后数量判断二进制没有可用 gadget。
`ropper --file <LIBC> --search "pop rdi; ret" --nocolor`
条件：需要从 libc 中查找特定参数寄存器 gadget，并要求不输出颜色控制符时使用。
作用：在 libc 中搜索连续指令序列；本机实测 libc 可找到 `0x2aaf7: pop rdi; ret`，同命令在缺少该指令的小样本上没有结果。

## 自动链与脚本入口

`ROPgadget --binary <BINARY> --ropchain`
条件：需要让 ROPgadget 尝试自动组合写内存与寄存器 gadget 构造调用链时使用。
作用：先枚举 gadget 再逐步寻找写-what-where 等组件；本机实测找到 61 个 gadget 后因缺少 `mov qword ptr [r64], r64` gadget 在 Step 1 停止，输出是算法限制而非工具崩溃。
`python3 -c "from pwn import *; context.log_level='error'; e=ELF('<BINARY>'); rop=ROP(e); print(rop.find_gadget(['pop rdi', 'ret']))"`
条件：需要把 gadget 搜索嵌入 pwntools 利用脚本时使用；`<BINARY>` 需替换为本地路径。
作用：构造 `ROP` 对象并查询指定 gadget；本机实测小样本返回 `None` 但 `len(rop.gadgets)` 为 5，说明应输出候选集合而不要只检查单个固定序列。

## 预期输出与失败分支

- `ROPgadget` 首次扫描会输出 `Gadgets information` 与唯一 gadget 数量；`--only` 的正则只匹配指定指令/结束符，条件过窄会把可用 gadget 过滤掉。
- `--badbytes "00"` 在本机把唯一 gadget 数从 3 降到 0，代表过滤生效而不是 ELF 无代码；应扩大搜索范围或改用 `ropper`/pwntools。
- `--ropchain` 依赖可写的目标地址和完整 gadget 组合；缺少写内存 gadget、栈不可执行或目标架构不受支持时会停在某个 Step 并给出 `[+] Can't find ...`，需要人工构造链。
- `ropper` 加载大 libc 时输出 `[LOAD]` 进度并可能较慢；非 ELF、架构不匹配或路径错误会直接报错。搜索语法使用分号分隔，例如 `pop rdi; ret`。
- pwntools 的 `find_gadget` 只匹配精确 gadget 序列；小样本没有 `pop rdi; ret` 时返回 `None`，可从 `rop.gadgets` 中遍历或在 libc 中搜索。

## 对应检测观测

- ROPgadget、ropper 和 pwntools 的 ELF 解析是本地静态操作，不直接产生网络流量或远程进程行为；在本机运行时主要留下进程与文件读取记录。
- 真正执行 ROP 链时会改变控制流并调用 `execve`、`mprotect`、`read`/`write` 等系统调用；可通过 [栈溢出与ROP](../漏洞利用基础/栈溢出与ROP.md) 的调试记录与 syscall 审计交叉验证。
- 若在调试器中验证链，ptrace/断点行为可被观测；不要把本地 gadget 搜索结果当成远程目标必然存在的 gadget，libc 版本差异会导致地址变化。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 ROPgadget v7.7、ropper 与 pwntools 4.15.0 在隔离样本和本地 libc 上的实测整理。
- ROPgadget 为 BSD-2-Clause，ropper 与 pwntools 以各自仓库许可证为准；libc 路径和 gadget 地址随系统版本变化。
