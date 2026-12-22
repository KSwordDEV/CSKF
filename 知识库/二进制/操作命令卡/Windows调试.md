# Windows 调试器（R-BIN-07）

- 适用系统与版本：Windows（x64dbg / WinDbg）；本实验宿主机为 Windows 10 Pro for Workstations 19045，但**本机未安装 x64dbg / WinDbg**，也没有 wine32，无法在本轮跑通。
- 前提：在隔离虚拟机或专用分析机里调试；调试器不要装在与真实业务同一台机器上。
- 占位符：`<PE>`、`<MODULE>`。
- 证据状态：**文档核对**（对照 x64dbg 官方命令文档与 WinDbg 命令参考写成；本机只在 `run2.txt:383-394` 记录了 `wine` 缺 wine32、调用 `hello64.exe` 失败的输出）。

## x64dbg 常用操作（文档核对）

```text
# 打开样本后，按 F9 运行到入口；在命令栏输入：
bp CreateFileW            # 在 API 入口下断点
bp <MODULE>!<FUNC>        # 模块限定断点
bpx 401000                # 地址断点
bl                        # 列出所有断点
run                       # 继续运行
rununtil 401500           # 运行到指定地址
dump rax                  # 查看 rax 指向的内存
"dump [rax]"              # 内存窗口表达式语法
r                         # 寄存器
stack                     # 栈窗口
```

判读要点：x64dbg 的断点区分「API 断点 / 内存断点 / 硬件断点」，对 `VirtualProtect`、`WriteProcessMemory`、`CreateRemoteThread` 下断点是观察注入链的惯用手法；`dump` 前先看寄存器指向是否有效，否则报 `Invalid memory access`。

## WinDbg 常用命令（文档核对）

```text
# 打开后（或 attach 后）：
lm                        # 列出已加载模块与基址
!lmi <MODULE>             # 模块详细信息
bp <MODULE>!<FUNC>        # 函数断点
bp <MODULE>!<FUNC> "dv; g" # 断点命中时执行命令再继续
g                         # 继续
k                         # 当前调用栈
~*k                       # 所有线程的栈
u $ip L20                 # 反汇编当前指令后 0x20 字节
dq $rsp L8                # 32 位/64 位按 qword 看栈
s -a <ADDR> L1000 "token" # 在内存区间搜索 ASCII 字符串
!analyze -v               # 崩溃分析（minidump 优先）
.dump /ma <PATH>          # 生成完整内存转储
```

判读要点：`!analyze -v` 需要正确的符号路径（`srv*<CACHE>*https://msdl.microsoft.com/download/symbols`）；`lm` 找不到模块说明符号服务器不可达或模块未加载，先看 `!lmi` 的错误码。

## 本机替代与边界（实测记录）

```bash
# 本机只有一个 64 位 wine，无 wine32，调用 PE 失败
wine hello64.exe
```

实测（`run2.txt:383-394`）：`wine` 报 `it looks like wine32 is missing`、新建了 `~/.wine`，随后多行 `004c:err:ole:... hr 0x80004002`，**没有产出程序输出**；`hello64.exe` 在 Wine 下未真正运行。判读：没有可用 Windows 调试器时，PE 只能做静态分析（`objdump -p`、`pefile`、`r2`）与 `monodis`（.NET）；不要假装拿到了动态行为。

## 失败输出与下一分支

- x64dbg 打开提示不是有效 PE → 文件头被破坏或被加壳；先 `diec`/`upx -d`。
- WinDbg `bp` 报无法解析符号 → 补符号路径或改成「模块基址 + RVA」的硬编码地址断点。
- 断点命中但在系统 DLL 里 → 看调用栈是否来自目标模块，或在目标模块的 IAT 处下断点。

## 对应检测观测

- 在隔离机调试时的 API 断点序列可以整理成「行为清单」，再与 EDR 的 API 监控日志对照（例如 `VirtualProtect` → `CreateRemoteThread`）。
- 相关机制文档：[检测响应/内存与执行环境](../../检测响应/内存与执行环境/README.md)、[检测响应/终端检测机制深挖](../../检测响应/终端检测机制深挖/README.md)。

## 来源与许可

- x64dbg 官方命令文档（x64dbg 内置帮助与官方手册）、WinDbg 命令参考（Microsoft Learn 的 WinDbg Command Reference）；项目自行补写，许可 MIT。本机 wine 失败输出在 `work/redteam/lab-20261229/raw/run2.txt` 第 383–394 行（本地）。
