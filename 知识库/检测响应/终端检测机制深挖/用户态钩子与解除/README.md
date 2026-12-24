# 用户态钩子与解除

本专题拆解 Windows 用户态 API 钩子的实现与解除：`ntdll` 等系统 DLL 的 inline hook（5 字节 `E9` 跳转、热补丁区、±2 GB 跳板）、IAT/EAT 挂钩、VEH 与硬件断点等变体，EDR 借助这些钩子能看到什么、看不到什么，以及按磁盘文件恢复字节、重映射干净副本、切换解析路径等解除手段。源码依据为 [上游原文/](上游原文/README.md) 中 MinHook、Detours、UnhookMe、pe-sieve 四个公开仓库的固定提交，并附逐段拆解注释、观测点与检测映射。内容以静态阅读和源码分析为主，未在 Windows 上编译或运行任何钩子库、去钩工具或示例程序。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：Win32 API → kernel32/kernelbase/ntdll 三层调用链与 syscall 桩；inline hook 的字节组成、长度反汇编、跳板与 ±2 GB、热补丁、并发与叠加、CFG/CET；IAT/EAT 挂钩与转发、API Set、VEH/PAGE_GUARD、硬件断点；EDR 挂钩能观测的范围；钩子检测（内存与磁盘比对、模块完整性、系统调用路径校验）、解除与重映射；Linux 侧对照；失败条件与常见误解 |
| [拆解注释/MinHook-内联钩子与跳板.md](拆解注释/MinHook-内联钩子与跳板.md) | `hook.c`、`trampoline.c/.h`、`buffer.c` 的逐段注释：一次挂钩保存什么、写进目标的字节、长度反汇编与指令搬迁、`patchAbove` 热补丁区、启停时的线程冻结与指令指针改写、跳板内存来源 |
| [拆解注释/Detours-事务式内联钩子.md](拆解注释/Detours-事务式内联钩子.md) | `detours.cpp/.h`、`disasm.cpp`：`_DETOUR_TRAMPOLINE` 布局、`detour_skip_jmp`、±2 GB 限制、`DetourAttachEx` 流程、Commit 阶段的字节改写 |
| [拆解注释/UnhookMe-动态解析与按文件去钩.md](拆解注释/UnhookMe-动态解析与按文件去钩.md) | `UnhookMe.cpp`、`resolver.h/.cpp`、`PE.h`：自建导出表解析、三类检查与 `unhookImport` 恢复、翻掉 `PAGE_GUARD` 的辅助函数、示例程序与局限 |
| [拆解注释/pe-sieve-内存代码比对与钩子识别.md](拆解注释/pe-sieve-内存代码比对与钩子识别.md) | `code_scanner`、`patch_analyzer`、`iat_scanner`、`hook_targets_resolver`、`patch_list.h`：重定位干净副本后逐节比对、差异区间到跳转类型的识别、跳转去向归到模块、IAT 扫描与检测边界 |
| [检测映射.md](检测映射.md) | 观测层次（Sysmon、ETW-TI、调用栈遥测、内存扫描、模块元数据）、各类日志字段、内存完整性与文件回读比对判据、Sigma/YARA/Suricata 方向、盲区与隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 归档的四个仓库、固定提交、许可、选取与排除范围、与拆解注释的对应表、校验说明 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 39 条 SHA-256：38 个上游文件与 `上游原文/README.md`，在本目录内用 `sha256sum -c SHA256SUMS.txt` 核对 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 节，建立 `kernel32 → kernelbase → ntdll` 调用链、ntdll `syscall` 桩与 EDR 挂钩点位的关系，以及 5 字节内联跳转如何写入与恢复；
2. 读第 3 节与第 5 节，弄清 IAT/EAT、VEH、硬件断点等不替换 `.text` 字节的挂钩方式，以及检测方如何用内存与磁盘比对、模块完整性发现它们；
3. 按需对照 `拆解注释/` 四篇与 [上游原文/](上游原文/README.md)：MinHook/Detours 看实现，UnhookMe 看按文件去钩与解析路径，pe-sieve 看检测侧如何识别钩子类型；
4. 读第 6～8 节了解解除、重映射与失败条件，再读 [检测映射.md](检测映射.md) 把机制落到可采集的观测点、规则方向与隔离验证步骤；
5. 需要复核原文时查 `上游原文/` 各仓库，核对许可、固定提交与未归档范围时查 [来源说明](../../../参考资料/来源说明/红队与对抗/用户态钩子与解除.md)。

## 证据状态

- 全部内容为静态阅读、源码摘录与 SHA-256 校验；未编译 MinHook、Detours、UnhookMe 或 pe-sieve，未加载任何 DLL/EXE，未对任何进程执行挂钩或去钩。
- 未开启 ETW-TI、未配置 Sysmon、未采集 EDR 告警；`检测映射.md` 中的事件 ID、字段和判据来自公开文档与源码推理，事件 ID 与字段随 Windows 版本变化，落地前需在目标版本核对。
- 具体 EDR 产品挂了哪些函数、是否自检、是否内核阻断未实测；`机制与源码拆解.md` 中的字节序列与产品行为为“典型/常见”描述，不代表特定产品版本。

## 来源与许可

| 来源 | 固定提交 | 许可 | 归档范围 |
| --- | --- | --- | --- |
| [TsudaKageyu/minhook](https://github.com/TsudaKageyu/minhook) | `6c159f4e551edaff1bc00b4dd267fa53bfabca74` | BSD-2-Clause（`LICENSE.txt` 随附） | `README.md`、`AUTHORS.txt`、`include/MinHook.h`、`src/hook.c`、`src/trampoline.c/.h`、`src/buffer.c/.h`、`src/hde/` 全部 7 个文件，共 16 个 |
| [microsoft/Detours](https://github.com/microsoft/Detours) | `8ec477064c39a260fb6d9916c3e602168e63c0a4` | MIT（`LICENSE.md` 随附） | `README.md`、`src/detours.cpp/.h`、`src/disasm.cpp`，共 5 个 |
| [mgeeky/UnhookMe](https://github.com/mgeeky/UnhookMe) | `ff8dc75967381e6bdfb6820cca564ee5250cce58` | MIT（`LICENSE.txt` 随附） | `README.md`、`UnhookMe/UnhookMe.cpp`、`resolver.h/.cpp`、`PE.h`，共 6 个 |
| [hasherezade/pe-sieve](https://github.com/hasherezade/pe-sieve) | `7517ed395b2cc26cff8069f2b819417aaf8d5d11` | BSD-2-Clause（`LICENSE` 随附） | `README.md`、`scanners/code_scanner.cpp/.h`、`patch_analyzer.cpp/.h`、`iat_scanner.cpp/.h`、`hook_targets_resolver.cpp/.h`、`patch_list.h`，共 11 个 |

- 四份许可原文均随文件保留，未翻译、未改写；选取与排除范围见 [上游原文/README.md](上游原文/README.md)。
- 取得日期均为 2026-12-20，取得方式为按固定提交 Git 克隆后复制选定文件；`SHA256SUMS.txt` 39 项校验全部通过。
- 未复制任何预编译二进制、演示动画或构建工程；上游完整仓库与本文的取舍见来源说明。

## 相邻目录

- 上级：[终端检测机制深挖](../README.md)
- 官方机制文档：[终端检测机制官方文档](../../终端检测机制官方文档/README.md)
- 同批与相邻专题：[直接与间接系统调用](../直接与间接系统调用/README.md)、[内核回调与驱动检测](../内核回调与驱动检测/README.md)、[终端篡改与驱动滥用](../终端篡改与驱动滥用/README.md)、[免杀与终端规避](../../免杀与终端规避/README.md)
- 检测规则：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)

## 出处

本页为库内自写，未复制外部文章正文。上游仓库地址、固定提交、许可与校验见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与 [来源说明](../../../参考资料/来源说明/红队与对抗/用户态钩子与解除.md)；Linux 侧对照引用库内 [公开文章与工具选编/UnhookingLinuxEdr](../../../参考资料/引用原文/公开文章与工具选编/UnhookingLinuxEdr/readme.txt)。取得日期 2026-12-20。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
