# 免杀与终端规避

本主题归档 Atomic Red Team 中与混淆载荷、编码解码、签名二进制代理执行、运行环境检查相关的测试定义与文本源码，供编写检测规则和设计授权演练时对照。上游固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得日期 2026-12-20。上游测试里的命令、脚本和载荷只作为阅读材料保存，未在本机执行。

## 中文整理与注释

按“先看载荷形态，再看宿主进程，最后看环境判断”的顺序阅读：

1. [T1027-混淆与编码载荷测试注释.md](T1027-混淆与编码载荷测试注释.md)：二进制填充、UPX 打包、csc 编译、HTML/SVG 走私、不可见 Unicode、动态 API 解析、编码/加密文件与解码校验。
2. [T1218-签名二进制代理执行测试注释.md](T1218-签名二进制代理执行测试注释.md)：Regsvr32、Rundll32、Mshta、InstallUtil 等宿主程序的命令行构成、依赖与清理。
3. [T1140-解码与运行环境检查注释.md](T1140-解码与运行环境检查注释.md)：certutil 编解码、沙箱与虚拟化检查、调试器探测、延时执行。

检测侧对照：[Sigma 规则](../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../检测响应/Windows日志分析/README.md)。相邻主题：[EDR 对抗与终端监控](../EDR对抗与终端监控/README.md)、[内存驻留与进程执行](../内存驻留与进程执行/README.md)。

## 归档技术目录

每个技术的 `display_name` 与测试数量由上游 YAML 解析得到，共 26 个技术目录、165 个测试定义。

| 技术 | 上游名称 | 测试数 | 平台 |
| --- | --- | --- | --- |
| [T1027](AtomicRedTeam/atomics/T1027/T1027.yaml) | Obfuscated Files or Information | 11 | linux, macos, windows |
| [T1027.001](AtomicRedTeam/atomics/T1027.001/T1027.001.yaml) | Obfuscated Files or Information: Binary Padding | 3 | linux, macos, windows |
| [T1027.002](AtomicRedTeam/atomics/T1027.002/T1027.002.yaml) | Obfuscated Files or Information: Software Packing | 4 | linux, macos |
| [T1027.004](AtomicRedTeam/atomics/T1027.004/T1027.004.yaml) | Obfuscated Files or Information: Compile After Delivery | 5 | linux, macos, windows |
| [T1027.006](AtomicRedTeam/atomics/T1027.006/T1027.006.yaml) | Obfuscated Files or Information: HTML Smuggling | 1 | windows |
| [T1027.007](AtomicRedTeam/atomics/T1027.007/T1027.007.yaml) | Obfuscated Files or Information: Dynamic API Resolution | 1 | windows |
| [T1027.009](AtomicRedTeam/atomics/T1027.009/T1027.009.yaml) | Obfuscated Files or Information: Embedded Payloads | 10 | windows |
| [T1027.013](AtomicRedTeam/atomics/T1027.013/T1027.013.yaml) | Obfuscated Files or Information: Encrypted/Encoded File | 4 | linux, macos, windows |
| [T1027.017](AtomicRedTeam/atomics/T1027.017/T1027.017.yaml) | Obfuscated Files or Information: SVG Smuggling | 10 | windows |
| [T1027.018](AtomicRedTeam/atomics/T1027.018/T1027.018.yaml) | Obfuscated Files or Information: Invisible Unicode | 3 | windows |
| [T1140](AtomicRedTeam/atomics/T1140/T1140.yaml) | Deobfuscate/Decode Files or Information | 11 | linux, macos, windows |
| [T1218](AtomicRedTeam/atomics/T1218/T1218.yaml) | System Binary Proxy Execution | 16 | windows |
| [T1218.001](AtomicRedTeam/atomics/T1218.001/T1218.001.yaml) | System Binary Proxy Execution: Compiled HTML File | 8 | windows |
| [T1218.002](AtomicRedTeam/atomics/T1218.002/T1218.002.yaml) | System Binary Proxy Execution: Control Panel | 1 | windows |
| [T1218.003](AtomicRedTeam/atomics/T1218.003/T1218.003.yaml) | System Binary Proxy Execution: CMSTP | 2 | windows |
| [T1218.004](AtomicRedTeam/atomics/T1218.004/T1218.004.yaml) | System Binary Proxy Execution: InstallUtil | 8 | windows |
| [T1218.005](AtomicRedTeam/atomics/T1218.005/T1218.005.yaml) | System Binary Proxy Execution: Mshta | 10 | windows |
| [T1218.007](AtomicRedTeam/atomics/T1218.007/T1218.007.yaml) | System Binary Proxy Execution: Msiexec | 11 | windows |
| [T1218.008](AtomicRedTeam/atomics/T1218.008/T1218.008.yaml) | System Binary Proxy Execution: Odbcconf | 2 | windows |
| [T1218.009](AtomicRedTeam/atomics/T1218.009/T1218.009.yaml) | System Binary Proxy Execution: Regsvcs/Regasm | 2 | windows |
| [T1218.010](AtomicRedTeam/atomics/T1218.010/T1218.010.yaml) | System Binary Proxy Execution: Regsvr32 | 5 | windows |
| [T1218.011](AtomicRedTeam/atomics/T1218.011/T1218.011.yaml) | System Binary Proxy Execution: Rundll32 | 16 | windows |
| [T1218.013](AtomicRedTeam/atomics/T1218.013/T1218.013.yaml) | System Binary Proxy Execution: Mavinject | 10 | windows |
| [T1497.001](AtomicRedTeam/atomics/T1497.001/T1497.001.yaml) | Virtualization/Sandbox Evasion: System Checks | 9 | linux, macos, windows |
| [T1497.003](AtomicRedTeam/atomics/T1497.003/T1497.003.yaml) | Virtualization/Sandbox Evasion: Time Based Checks | 1 | linux, macos |
| [T1622](AtomicRedTeam/atomics/T1622/T1622.yaml) | Debugger Evasion | 1 | windows |

## 文件范围与保存方式

- 上游仓库根目录的 `LICENSE.txt`、`README.md` 保存在 `AtomicRedTeam/`，技术清单在 `AtomicRedTeam/atomics/<Txxxx>/`，保持上游相对路径，未改写原文。
- 每个技术目录保存 `*.yaml` 与 `*.md`；`src/` 下保留小于 5 MB 的文本源码、脚本、模板与工程文件（如 `.c`、`.cs`、`.go`、`.ps1`、`.sct`、`.inf`、`.bat`）。`bin/` 下的 exe、dll、msi、cab、zip、xlsm 等二进制未保存；T1218.008 的 `src/odbcconf net.*/packages/` 第三方 NuGet/DLL 依赖也未保存。需要这些二进制或外部工具的测试，在 YAML 里保留原下载地址和前提检查。
- 共 103 个文件、562,680 字节，单文件最大 24,340 字节。逐文件 SHA-256 见 [校验清单.sha256](校验清单.sha256)，可用 `sha256sum -c 校验清单.sha256` 在本目录核对。

## 出处与许可

- 发布者：Red Canary, Inc.；仓库：<https://github.com/redcanaryco/atomic-red-team>；固定提交：`a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`（上游 `master`，提交时间 2026-11-06T23:36:18Z）；取得日期：2026-12-20。
- 许可：MIT，上游 `LICENSE.txt` 原文保留在 [AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)（Copyright (c) 2018 Red Canary, Inc.，要求保留版权与许可声明）。
- 完整来源说明：[AtomicRedTeam-免杀与内存.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-免杀与内存.md)。T1218.010 等目录内的测试源码带有各自署名与许可注释，原文保留。
- 本页表格、中文注释与导读为库内补写；上游 YAML、Markdown 与源码为原文。

<!-- kb-navigation:start -->

- [AtomicRedTeam/](AtomicRedTeam/README.md)
- [代码卡/](代码卡/README.md)
- [命令卡/](命令卡/README.md)
- [T1027-混淆与编码载荷测试注释.md](T1027-混淆与编码载荷测试注释.md)
- [T1140-解码与运行环境检查注释.md](T1140-解码与运行环境检查注释.md)
- [T1218-签名二进制代理执行测试注释.md](T1218-签名二进制代理执行测试注释.md)

<!-- kb-navigation:end -->
