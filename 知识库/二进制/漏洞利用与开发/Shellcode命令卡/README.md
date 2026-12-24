# Shellcode 命令卡（R-SHC）

本目录把 [RED-HANDOFF](../../../../RED-HANDOFF.md) 第十节「命令卡：Shellcode 与载荷基础」的 20 条任务（R-SHC-01 至 R-SHC-20）落成完整可复制语句。命令统一用占位符（`<SHELLCODE_FILE>`、`<LHOST>`、`<LPORT>`、`<WORDLIST>` 等），不写真实目标；参数释义写在语句行内注释，具体选项以工具的 `--help`/man 为准。

## 证据状态与靶场说明

- 本批卡片在 Kali GNU/Linux Rolling 2026.3（WSL2，内核 6.18.33.2-microsoft-standard-WSL2）的本地授权靶场执行，原始输出保存在 `work/redteam/lab-20261224/raw/run9.txt`–`run13.txt`（本地，被 `.gitignore` 忽略）。靶场全部在 `127.0.0.1` 与 `/tmp/lab-20261224/shellcode` 内操作，未访问外部目标。
- 靶场内容：`pwntools` `shellcraft`、`nasm` 手写 x86-64 `execve('/bin//sh')`、`msfvenom` raw/exec 载荷、`gcc` 编译的 RX 与 RWX 两种加载器（`loader` / `loader_rwx`）、XOR 解码器、`ndisasm`/`xxd`/`checksec` 静态检查。
- 本机环境限制（影响证据状态）：Linux x64 实测；Windows 加载器（`VirtualAlloc`/`VirtualProtect`/`CreateRemoteThread` 等）、.NET/PowerShell 加载、APC/EarlyBird 注入、`migrate` 等为**文档核对**（本机无 Windows 靶机）；`gcc -m32` 缺 32 位 libc 头（`bits/libc-header-start.h`）未能编译 32 位加载器。
- 每条卡开头写明「证据状态」：`靶场实测` 附 raw 文件行号；未执行或依赖外部环境的条目标注 `文档核对`。

## 实测得到的判读要点

- 手写 x86-64 `execve` 必须先 `xor eax,eax` 再 `mov al,59`；寄存器高位残留会让系统调用号错甚至段错误（`run9.txt` 第 36–42 行踩坑，修正后 `run10.txt` 第 5–7 行 `SHELLCODE_OK`）。
- 自修改 shellcode（XOR 解码器）需要可写页：RX 加载器 `Segmentation fault`（rc=139），RWX 加载器 `DECODER_OK`（`run12.txt`/`run13.txt`）。
- `call/pop` 取当前位置后，数据偏移写错（13 vs 19）会让解码字节“看起来对”但运行时仍段错误。
- `pwntools shellcraft.sh` 生成 48 字节；`msfvenom -p linux/x64/exec CMD='id'` 生成 39 字节；`nasm` 修正版 26 字节。
- 加载器自身 `checksec`：`Partial RELRO / No canary / NX enabled / PIE enabled`——加固只作用于加载器，shellcode 运行在单独申请的可执行页。

## 命令卡索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-SHC-01 | [基础概念.md](基础概念.md) | 机器码、位置无关、入口/退出、x86/x64 调用约定 | 靶场实测 + 文档核对 |
| R-SHC-02 | [生成与提取.md](生成与提取.md) | msfvenom `-f raw/c`、pwntools `asm`/`shellcraft`、nasm | 靶场实测 |
| R-SHC-03 | [架构差异.md](架构差异.md) | 小端、指令长度、x86/x64 差异、ARM | 靶场实测（x64/x32）+ 文档核对 |
| R-SHC-04 | [坏字符处理.md](坏字符处理.md) | 坏字符来源、编码影响、检查方法 | 靶场实测 |
| R-SHC-05 | [Windows加载器.md](Windows加载器.md) | `VirtualAlloc`/`RtlMoveMemory`/`CreateThread` 调用顺序 | 文档核对 |
| R-SHC-06 | [内存保护.md](内存保护.md) | `VirtualProtect`、RWX 与页权限、CFG/DEP | 靶场实测（Linux 页权限）+ 文档核对 |
| R-SHC-07 | [远程注入.md](远程注入.md) | `OpenProcess`/`VirtualAllocEx`/`WriteProcessMemory`/`CreateRemoteThread` | 文档核对 |
| R-SHC-08 | [注入变体.md](注入变体.md) | APC 注入、EarlyBird、线程劫持、模块注入 | 文档核对 |
| R-SHC-09 | [执行与清理.md](执行与清理.md) | 会话分离、句柄继承、自删除原理 | 文档核对 |
| R-SHC-10 | [PowerShell加载.md](PowerShell加载.md) | `-EncodedCommand`、`Add-Type`、反射加载程序集 | 文档核对 |
| R-SHC-11 | [DotNet载荷.md](DotNet载荷.md) | `Assembly.Load`、内存程序集、C# 编译前提 | 文档核对 |
| R-SHC-12 | [Linux执行.md](Linux执行.md) | x86_64 `execve`/`/bin//sh`、系统调用号、`exit` 收尾 | 靶场实测 |
| R-SHC-13 | [Linux网络片段.md](Linux网络片段.md) | `socket`/`connect`/`execve` 结构、与 libc 差异 | 靶场实测 |
| R-SHC-14 | [加密载荷.md](加密载荷.md) | XOR/RC4/AES 包裹、密钥位置、解密桩 | 靶场实测（XOR） |
| R-SHC-15 | [分阶段加载.md](分阶段加载.md) | stager 与 stage 结构、下载器、内存接收 | 靶场实测（stage 证据）+ 文档核对 |
| R-SHC-16 | [调试验证.md](调试验证.md) | x64dbg/IDA/Ghidra、ndisasm、单步与寄存器 | 靶场实测（ndisasm）+ 文档核对 |
| R-SHC-17 | [失败排查.md](失败排查.md) | 位数错误、入口不对、页权限、退出码与崩溃定位 | 靶场实测 |
| R-SHC-18 | [检测观测.md](检测观测.md) | Sysmon 8/10、ETW、AMSI、内存扫描、模块加载 | 靶场实测（页权限）+ 文档核对 |
| R-SHC-19 | [版本差异.md](版本差异.md) | 不同 Windows 版本 API 变化、受控目录与权限、AV/EDR | 靶场实测（Linux）+ 文档核对 |
| R-SHC-20 | [靶场验证.md](靶场验证.md) | 生成—加载—执行—清理全流程与输出保存 | 靶场实测 |

## 失败输出与判读

各卡在「失败输出与下一分支」小节给出实测错误原文、成因与下一步；共性原则：先验证**最小链路**（`exit(7)` 片段能返回 rc=7 说明加载器正常），再验证字节正确性（`xxd`/`ndisasm`），最后看**页权限**（自修改代码需 RWX）。

## 对应检测观测

- 可执行匿名内存页、自修改代码、跨进程写内存/远程线程创建；Windows 侧 Sysmon 8/10、PowerShell 4104；Linux 侧 `mprotect(PROT_EXEC)` 与匿名映射。
- 详见 [检测观测.md](检测观测.md)；机制专题见 [检测响应/终端检测机制深挖](../../../检测响应/终端检测机制深挖/README.md)。

## 相关

- 上级：[漏洞利用与开发](../README.md)
- Metasploit 命令卡：[Metasploit命令卡](../Metasploit命令卡/README.md)
- 漏洞利用基础：[漏洞利用基础](../漏洞利用基础/README.md)
- 进程注入：[进程注入家族](../../../检测响应/内存与执行环境/进程注入家族/README.md)

## 来源与许可

- pwntools、nasm、gcc、ndisasm、checksec、msfvenom 在 Kali GNU/Linux Rolling 2026.3 实测；pwntools MIT、nasm BSD-2-Clause、GCC GPLv3。
- 靶场配置、脚本与原始输出在 `work/redteam/lab-20261224/`（本地，被 `.gitignore` 忽略）。

<!-- kb-navigation:start -->

- [DotNet载荷.md](DotNet载荷.md)
- [Linux执行.md](Linux执行.md)
- [Linux网络片段.md](Linux网络片段.md)
- [PowerShell加载.md](PowerShell加载.md)
- [Windows加载器.md](Windows加载器.md)
- [内存保护.md](内存保护.md)
- [分阶段加载.md](分阶段加载.md)
- [加密载荷.md](加密载荷.md)
- [坏字符处理.md](坏字符处理.md)
- [基础概念.md](基础概念.md)
- [失败排查.md](失败排查.md)
- [执行与清理.md](执行与清理.md)
- [架构差异.md](架构差异.md)
- [检测观测.md](检测观测.md)
- [注入变体.md](注入变体.md)
- [版本差异.md](版本差异.md)
- [生成与提取.md](生成与提取.md)
- [调试验证.md](调试验证.md)
- [远程注入.md](远程注入.md)
- [靶场验证.md](靶场验证.md)

<!-- kb-navigation:end -->
