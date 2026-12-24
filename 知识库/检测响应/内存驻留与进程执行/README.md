# 内存驻留与进程执行

本主题归档 Atomic Red Team 中与进程注入、进程镂空、反射加载、本机 API 调用和 Linux `/proc/<pid>/mem` 改写相关的测试定义与文本源码，用于对照内存执行机制、可观察行为与检测前提。上游固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得日期 2026-12-20。上游测试命令、脚本与源码只作静态阅读材料保存，未在本机执行。

## 中文整理与注释

按“Windows 注入原语 → 跨进程实现对照 → Linux 进程内存改写 → 反射加载与 API 执行”的顺序阅读：

1. [T1055-进程注入子技术对照与关键命令注释.md](T1055-进程注入子技术对照与关键命令注释.md)：T1055 与 .001/.002/.003/.004/.011/.012/.015 的差异、启动命令、参数、预期弹窗/进程与清理。
2. [T1055.009-Linux-proc内存改写测试注释.md](T1055.009-Linux-proc内存改写测试注释.md)：RIP 定位、`/proc/<pid>/mem` 写入、NOP 滑板、GOT 与返回地址覆盖测试，以及 `inplace_instruction_overwrite.c` 的关键代码。
3. [T1620-T1106-反射加载与本机API执行注释.md](T1620-T1106-反射加载与本机API执行注释.md)：PowerShell 反射加载 PE、Turla 风格导出地址表修补、CreateProcess 与 syscall 测试。

检测与取证对照：[Sigma 规则](../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../检测响应/Sysmon日志采集/README.md)、[Windows 审计证据](../../检测响应/Windows审计证据/官方事件与策略/README.md)、[osquery 主机查询](../../检测响应/osquery主机查询/README.md)、[威胁狩猎](../../检测响应/威胁狩猎/README.md)、[运行时检测](../../检测响应/运行时检测/README.md)、[二进制/Windows 内存安全](../../二进制/Windows内存安全/README.md)。相邻主题：[免杀与终端规避](../免杀与终端规避/README.md)、[EDR 对抗与终端监控](../EDR对抗与终端监控/README.md)。

## 归档技术目录

每个技术的 `display_name` 与测试数量由上游 YAML 解析得到，共 11 个技术目录、40 个测试定义。

| 技术 | 上游名称 | 测试数 | 平台 |
| --- | --- | --- | --- |
| [T1055](AtomicRedTeam/atomics/T1055/T1055.yaml) | Process Injection | 13 | windows |
| [T1055.001](AtomicRedTeam/atomics/T1055.001/T1055.001.yaml) | Process Injection: Dynamic-link Library Injection | 2 | windows |
| [T1055.002](AtomicRedTeam/atomics/T1055.002/T1055.002.yaml) | Process Injection: Portable Executable Injection | 1 | windows |
| [T1055.003](AtomicRedTeam/atomics/T1055.003/T1055.003.yaml) | Process Injection: Thread Execution Hijacking | 1 | windows |
| [T1055.004](AtomicRedTeam/atomics/T1055.004/T1055.004.yaml) | Process Injection: Asynchronous Procedure Call | 3 | windows |
| [T1055.009](AtomicRedTeam/atomics/T1055.009/T1055.009.yaml) | Process Injection: Proc Memory | 6 | linux |
| [T1055.011](AtomicRedTeam/atomics/T1055.011/T1055.011.yaml) | Process Injection: Extra Window Memory Injection | 1 | windows |
| [T1055.012](AtomicRedTeam/atomics/T1055.012/T1055.012.yaml) | Process Injection: Process Hollowing | 4 | windows |
| [T1055.015](AtomicRedTeam/atomics/T1055.015/T1055.015.yaml) | Process Injection: ListPlanting | 1 | windows |
| [T1106](AtomicRedTeam/atomics/T1106/T1106.yaml) | Native API | 5 | windows |
| [T1620](AtomicRedTeam/atomics/T1620/T1620.yaml) | Reflective Code Loading | 3 | windows |

## 文件范围与保存方式

- 上游仓库根目录的 `LICENSE.txt`、`README.md` 保存在 `AtomicRedTeam/`，技术清单在 `AtomicRedTeam/atomics/<Txxxx>/`，保持上游相对路径，未改写原文。
- 每个技术目录保存 `*.yaml` 与 `*.md`；`src/` 下保留小于 5 MB 的文本源码、Makefile 与脚本（C、C#、Go、PowerShell、`ntlib` 头文件等）。`bin/` 下的 exe、dll 等二进制未保存；YAML 中保留原下载地址和前提检查，因此涉及注入器可执行文件的测试在本归档内不能直接运行。
- 共 81 个文件、789,366 字节，单文件最大 110,651 字节（`T1055.011/src/ntlib/ntddk.h`）。逐文件 SHA-256 见 [校验清单.sha256](校验清单.sha256)，可用 `sha256sum -c 校验清单.sha256` 在本目录核对。

## 出处与许可

- 发布者：Red Canary, Inc.；仓库：<https://github.com/redcanaryco/atomic-red-team>；固定提交：`a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`（上游 `master`，提交时间 2026-11-06T23:36:18Z）；取得日期：2026-12-20。
- 许可：MIT，上游 `LICENSE.txt` 原文保留在 [AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)（Copyright (c) 2018 Red Canary, Inc.）。部分 `src/` 文件开头保留原作者署名或参考链接，原文未删改。
- 完整来源说明：[AtomicRedTeam-免杀与内存.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-免杀与内存.md)。
- 本页表格、中文注释与导读为库内补写；上游 YAML、Markdown 与源码为原文。

<!-- kb-navigation:start -->

- [AtomicRedTeam/](AtomicRedTeam/README.md)
- [T1055-进程注入子技术对照与关键命令注释.md](T1055-进程注入子技术对照与关键命令注释.md)
- [T1055.009-Linux-proc内存改写测试注释.md](T1055.009-Linux-proc内存改写测试注释.md)
- [T1620-T1106-反射加载与本机API执行注释.md](T1620-T1106-反射加载与本机API执行注释.md)

<!-- kb-navigation:end -->
