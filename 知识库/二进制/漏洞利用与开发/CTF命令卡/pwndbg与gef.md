# pwndbg 与 GEF 调试命令卡（R-CTF-02）

- 服务：本地 ELF 调试与内存观察 ｜ 端口：不适用 ｜ 动作：加载 GDB 插件、查看保护/映射/GOT/字符串并准备堆观察 ｜ 工具：`gdb`、`pwndbg`、`GEF` ｜ 适用系统与版本：Linux x86-64；GDB 18.1、pwndbg 2026.10.28 开发版、GEF 当前 git 版本 ｜ 前提：GDB 编译 Python 支持；插件路径可用；仅调试授权的本地样本 ｜ 占位符：`<BINARY>`、`<PWNDBG_GDBINIT>`、`<GEF_PATH>`、`<STRING>`、`<BREAKPOINT>` ｜ 证据状态：靶场实测

## 加载插件与保护检查

`gdb -q -nx -ex "source <GEF_PATH>" -ex "gef help" <BINARY>`
条件：需要用 GEF 交互查看命令列表且尚未加载其他 GDB 配置文件时使用。
作用：加载 GEF Python 插件并打印命令帮助；本机实测输出 `90 commands loaded`，表明插件已完成初始化。
`PWNDBG_NO_AUTOUPDATE=1 gdb -q -nx -batch -ex "source <PWNDBG_GDBINIT>" -ex "b main" -ex "run" -ex "checksec" -ex "vmmap" -ex "got" -ex "search -t string <STRING>" <BINARY>`
条件：需要一次性输出 pwndbg 的保护、内存映射、GOT 和字符串搜索结果时使用；样本进入 `main` 后再检查。
作用：加载 pwndbg、运行程序到 `main` 并依次输出保护属性、地址空间、GOT 与字符串匹配；本机实测 pwndbg 加载 199 条命令，`checksec` 显示 `Partial RELRO`、`No canary found`、`NX enabled`、`No PIE`，`got` 列出 `strcpy`、`puts`、`fgets` 的 GOT 项。
`gdb -q -nx -batch -ex "source <GEF_PATH>" -ex "b main" -ex "run" -ex "checksec" -ex "got" -ex "vmmap" <BINARY>`
条件：需要用 GEF 交叉核对保护、GOT 和映射结果时使用。
作用：GEF 同样能在 `main` 处显示 `checksec`、导入函数 GOT 与虚拟内存映射；本机实测 `got` 显示 `puts`、`fgets` 项，`vmmap` 显示 `vuln_nopie` 与 `libc.so.6` 各段权限。

## 运行中观察与失败判读

`PWNDBG_NO_AUTOUPDATE=1 gdb -q -nx -batch -ex "source <PWNDBG_GDBINIT>" -ex "b <BREAKPOINT>" -ex "run" -ex "heap" -ex "bins" -ex "tcache" <BINARY>`
条件：已定位到需要观察 glibc 堆状态的断点，且调试目标具备调试符号或可识别的堆地址时使用；堆命令的解释见 [堆观察](堆观察.md)。
作用：在断点处打印 chunk 链、bins 与线程 tcache；本机实测 `heap` 输出 `Free chunk (tcachebins)`、`Allocated chunk` 与 `Top chunk`，`bins`/`tcache` 展示 tcache 索引与表项。

## 预期输出与失败分支

- 正常输出首行会显示插件加载命令数；GEF 本机为 `90 commands loaded`，pwndbg 本机为 `loaded 199 pwndbg commands`。没有插件加载信息通常表示 `source` 路径错误或 GDB 未启用 Python。
- `checksec` 输出 `Partial RELRO`、`No canary found`、`NX enabled`、`No PIE` 或 `Full RELRO`、`Canary found`、`PIE enabled` 等；如果二进制被 strip，`got`、符号和源码断点可能退化，需改用地址断点或 debuginfod/符号文件。
- `search -t string <STRING>` 没有命中时先确认字符串是否在运行期才生成、是否被压缩/加密，或改写为字节模式搜索；`vmmap` 为空通常表示程序尚未启动或 GDB 未获得目标进程。
- 新版 pwndbg 的堆可视化命令可能为 `vis` 而不是旧文档中的 `vis_heap_chunks`；本机 `vis_heap_chunks` 报 `Undefined command`，`vis` 可正常输出。GDB 原生不支持 AArch64 时使用 `gdb-multiarch`，见 [跨架构](跨架构.md)。
- `gdb -q -nx` 会忽略用户 `.gdbinit`，避免与系统已有插件冲突；如果出现 Python 异常、`No module named ...` 或 `ptrace: Operation not permitted`，分别检查插件依赖、容器权限和 Yama ptrace 策略。

## 对应检测观测

- GDB 通过 `ptrace` 附加或启动被测进程；Linux 审计或 EDR 可观测到目标进程的 `PTRACE_TRACEME`/`PTRACE_ATTACH`、`process_vm_readv` 以及调试器父进程关系。
- 调试启动的二进制会加载 `libc`、`ld-linux` 和插件自身 Python 解释器；这些行为与正常业务进程不同，但它本身是本地调试工具链的预期活动。
- 反调试样本可能通过 `/proc/self/status` 中的 `TracerPid`、断点指令改写或时序差异识别 GDB；观察到 `SIGTRAP` 后程序退出时不要误判为漏洞利用失败。
- 堆命令输出的 chunk 地址和 tcache 表项只在本地内存中；若将结果用于远程利用，应结合 [tcache-poisoning-2.31与2.35对照注释](../漏洞利用基础/拆解注释/tcache-poisoning-2.31与2.35对照注释.md) 与目标 libc 版本核对。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 GDB 18.1、pwndbg 2026.10.28 开发版和 GEF 当前版本在隔离 Linux 样本上的实测输出整理。
- GDB 为 GPL-3.0-or-later，GEF 与 pwndbg 为 MIT 许可（以各自仓库许可证为准）；命令中的插件路径和断点需替换为本地环境实际值。
