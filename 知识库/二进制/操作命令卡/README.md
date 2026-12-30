# 二进制与逆向操作命令卡

按 R-BIN-01 ~ R-BIN-20 编排的二进制分析与逆向命令卡。实测环境：Kali GNU/Linux Rolling 2026.3（WSL2 内核 6.18.33.2-microsoft-standard-WSL2）。样本、脚本与原始输出在 `work/redteam/lab-20261229/`（本地，被 `.gitignore` 忽略），结论以该目录 `raw/run1.txt`（765 行）、`raw/run2.txt`（395 行）、`raw/run3.txt`（218 行）为准。

## 索引

| 命令卡 | 覆盖任务 | 要点 |
| --- | --- | --- |
| [文件识别.md](文件识别.md) | R-BIN-01 | `file`、哈希、`ssdeep`、PE imphash 与魔数识别 |
| [文件结构.md](文件结构.md) | R-BIN-02 | ELF 头/节表/程序头、PE 头与导入表、`pefile` 与 LIEF |
| [字符串分析.md](字符串分析.md) | R-BIN-03 | `strings` 偏移/宽字符、BASE64/XOR/ROT13 线索解码 |
| [安全缓解.md](安全缓解.md) | R-BIN-04 | `checksec`、JSON 输出、RELRO/NX/PIE/Canary 读法与 PE 误报 |
| [反汇编基础.md](反汇编基础.md) | R-BIN-05 | `nm`/`nm -D`/`objdump -R`/`objdump -s -j`/`hexdump -C` 字节转储、`objdump -d`/`objdump -S`、GDB 反汇编、r2 函数与 xref |
| [GDB调试.md](GDB调试.md) | R-BIN-06 | 断点、回溯、寄存器、栈与内存查看、观察点 |
| [Windows调试.md](Windows调试.md) | R-BIN-07 | x64dbg/WinDbg 命令形态；本机无调试器，标文档核对 |
| [动态行为观察.md](动态行为观察.md) | R-BIN-08 | `strace`/`ltrace` 与 Procmon 等 Windows 工具对照 |
| [API跟踪.md](API跟踪.md) | R-BIN-09 | 导入函数定位、`ltrace` 参数、GDB 断点与 PLT 解析 |
| [自动化特征.md](自动化特征.md) | R-BIN-10 | YARA 规则、`diec`、capa 缺失说明与 imphash |
| [沙箱分析.md](沙箱分析.md) | R-BIN-11 | 本地隔离、网络封锁、结果可信度；Wine 实测边界 |
| [脚本与宏分析.md](脚本与宏分析.md) | R-BIN-12 | PowerShell/VBS/JS 提取与 Office 宏检查 |
| [DotNet分析.md](DotNet分析.md) | R-BIN-13 | `monodis`/`ikdasm`、元数据表、混淆识别 |
| [补丁对比.md](补丁对比.md) | R-BIN-14 | 字节补丁、`cmp -l`、`radiff2` 与节差异 |
| [符号执行.md](符号执行.md) | R-BIN-15 | angr/Triton 缺失说明、unicorn/capstone 轻量模拟 |
| [崩溃分析.md](崩溃分析.md) | R-BIN-16 | core dump、`cyclic` 偏移、寄存器与栈快照 |
| [模糊测试基础.md](模糊测试基础.md) | R-BIN-17 | AFL++ 插桩、`afl-showmap`、崩溃复现与去重 |
| [漏洞利用基础.md](漏洞利用基础.md) | R-BIN-18 | ROPgadget、shellcode 生成、偏移测量踩坑 |
| [样本分类.md](样本分类.md) | R-BIN-19 | 哈希/imphash/ssdeep 聚类、UPX 脱壳与查壳 |
| [分析报告.md](分析报告.md) | R-BIN-20 | 能力—行为—IOC—ATT&CK 与置信度的记录格式 |
| [样本查杀与能力映射.md](样本查杀与能力映射.md) | R-KALI-269 | `clamscan`/`capa`/`yara`/`diec` 本地查杀与能力/规则识别（文档核对） |

## 实测样本与证据

- ELF 样本（`/tmp/lab9/out/`）：`vuln_default`（17832 B，PIE，`strcpy` 溢出 + `win()` + `getenv("MAGIC_SECRET_TOKEN")`）、`vuln_stripped`（14488 B）、`vuln_hardened`（17816 B，`-fstack-protector-all -Wl,-z,relro,-z,now`）、`vuln_pie_off`（17672 B，`-no-pie`）、`crash`（17352 B）、`fuzz`（18656 B）。
- PE 样本：`hello64.exe`（267643 B，PE32+）、`hello32.exe`（250575 B，PE32）、`dotnet.exe`（3072 B，Mono/.NET）。
- 原始输出：`raw/run1.txt`（文件识别、哈希、ELF/PE 结构、.NET、字符串编码、checksec 与反汇编）、`raw/run2.txt`（checksec 批量、GDB 会话、崩溃与 core、strace/ltrace、YARA/DIE/capa、补丁对比、ROP、UPX、AFL 首轮、.NET、wine）、`raw/run3.txt`（YARA 修正、AFL++ 下跑、core 精确定位、shellcode、unicorn/capstone、elftools/lief、imphash 汇总）。
- 本机实测可用：`file`、`sha256sum`/`md5sum`、`ssdeep`、`readelf`、`objdump`、`nm`、`strings`、`checksec` 2.6.0、`gdb` 18.1、`objcopy`、`r2` 6.0.5、`radiff2`、`yara` 4.5.8、`afl-fuzz++` 5.02c、`afl-clang-fast`、`upx` 4.2.4、`diec`、`strace`、`ltrace`、`ROPgadget`、`pwntools`、`unicorn` 2.1.4、`capstone` 5.0.7、`elftools` 0.33、`pefile` 2024.8.26、`lief` 0.16.1、`msfvenom`、`mono`/`monodis`/`ikdasm`。
- 本机缺失：`capa`、`angr`/`claripy`、`x64dbg`/`WinDbg`、`Procmon`/`Process Hacker`/`API Monitor`、`Ghidra`/`IDA`、`dnSpy`/`ILSpy`、`wine32`（`wine` 对 `hello64.exe` 只报 `ole` 错误、未真正跑出输出）。

## 证据状态说明

- 标「靶场实测」的命令在本次实验里有真实输出（见对应 raw 文件行号）。
- 标「文档核对」的命令因本机缺工具或平台限制未执行，只对照 `--help` 与官方文档写成，卡片里写明缺什么。
- 三张卡（Windows 调试器、符号执行、沙箱提交）以文档核对为主，配合本机替代工具（GDB、unicorn/capstone、Wine/隔离环境）的实测边界。

## 相关机制原文

- 逆向分析：[二进制/逆向分析](../逆向分析/README.md)
- 调试笔记：[二进制/调试](../调试/README.md)
- 可执行文件格式：[二进制/可执行文件](../可执行文件/README.md)、[二进制/文件格式](../文件格式/README.md)
- 分析方法：[二进制/分析方法](../分析方法/README.md)
- 模糊测试：[二进制/模糊测试](../模糊测试/README.md)
- 漏洞利用与 shellcode：[二进制/漏洞利用与开发](../漏洞利用与开发/README.md)
- 沙箱边界：[二进制/沙箱边界](../沙箱边界/README.md)
- 检测侧：[检测响应/YARA文件规则](../../检测响应/YARA文件规则/README.md)、[检测响应/终端检测机制深挖](../../检测响应/终端检测机制深挖/README.md)
- 取证侧：[数字取证/操作命令卡](../../数字取证/操作命令卡/README.md)

<!-- kb-navigation:start -->

- [API跟踪.md](API跟踪.md)
- [DotNet分析.md](DotNet分析.md)
- [GDB调试.md](GDB调试.md)
- [Windows调试.md](Windows调试.md)
- [分析报告.md](分析报告.md)
- [动态行为观察.md](动态行为观察.md)
- [反汇编基础.md](反汇编基础.md)
- [字符串分析.md](字符串分析.md)
- [安全缓解.md](安全缓解.md)
- [崩溃分析.md](崩溃分析.md)
- [文件结构.md](文件结构.md)
- [文件识别.md](文件识别.md)
- [样本分类.md](样本分类.md)
- [样本查杀与能力映射.md](样本查杀与能力映射.md)
- [模糊测试基础.md](模糊测试基础.md)
- [沙箱分析.md](沙箱分析.md)
- [漏洞利用基础.md](漏洞利用基础.md)
- [符号执行.md](符号执行.md)
- [脚本与宏分析.md](脚本与宏分析.md)
- [自动化特征.md](自动化特征.md)
- [补丁对比.md](补丁对比.md)

<!-- kb-navigation:end -->
