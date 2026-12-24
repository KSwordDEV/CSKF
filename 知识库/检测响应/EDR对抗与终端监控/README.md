# EDR对抗与终端监控

本主题归档 Atomic Red Team 中与终端痕迹清理、注册表篡改、隐藏工件、Defender 排除路径和内核模块加载相关的测试定义与文本源码，用于对照终端遥测覆盖、日志前提和检测规则。上游固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得日期 2026-12-20。上游测试命令与脚本只作静态阅读材料保存，未在本机执行。

## 中文整理与注释

按“日志与主机痕迹 → 监控配置削弱 → 文件隐藏与排除 → 内核可见性”的顺序阅读：

1. [T1070-痕迹清理与时间戳篡改测试注释.md](T1070-痕迹清理与时间戳篡改测试注释.md)：USN 更改日志、命令历史、文件删除与时间戳修改对应的命令、参数和清理。
2. [T1112-注册表篡改与终端遥测削弱注释.md](T1112-注册表篡改与终端遥测削弱注释.md)：关闭脚本块日志、抑制 Defender 通知、篡改 TamperProtection、关闭 Prefetch、刷新 ShimCache 等测试项与取证含义。
3. [T1564-隐藏文件流与排除路径测试注释.md](T1564-隐藏文件流与排除路径测试注释.md)：attrib 隐藏/系统属性、NTFS 备用数据流、隐藏窗口、Defender 排除目录的添加与回滚。
4. [T1014-内核模块加载测试注释.md](T1014-内核模块加载测试注释.md)：Linux 可加载内核模块测试、ld.so.preload 进程隐藏思路与观测点。

检测与取证对照：[Sysmon 日志采集](../../检测响应/Sysmon日志采集/README.md)、[Windows 审计证据](../../检测响应/Windows审计证据/README.md)、[Windows 日志分析](../../检测响应/Windows日志分析/README.md)、[Sigma 规则](../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../检测响应/YARA文件规则/README.md)、[威胁狩猎](../../检测响应/威胁狩猎/README.md)、[运行时检测](../../检测响应/运行时检测/README.md)。相邻主题：[免杀与终端规避](../免杀与终端规避/README.md)、[内存驻留与进程执行](../内存驻留与进程执行/README.md)。

## 归档技术目录

每个技术的 `display_name` 与测试数量由上游 YAML 解析得到，共 14 个技术目录、171 个测试定义。

| 技术 | 上游名称 | 测试数 | 平台 |
| --- | --- | --- | --- |
| [T1014](AtomicRedTeam/atomics/T1014/T1014.yaml) | Rootkit | 4 | linux |
| [T1070](AtomicRedTeam/atomics/T1070/T1070.yaml) | Indicator Removal | 2 | windows |
| [T1070.003](AtomicRedTeam/atomics/T1070.003/T1070.003.yaml) | Indicator Removal: Clear Command History | 14 | linux, macos, windows |
| [T1070.004](AtomicRedTeam/atomics/T1070.004/T1070.004.yaml) | Indicator Removal: File Deletion | 11 | linux, macos, windows |
| [T1070.005](AtomicRedTeam/atomics/T1070.005/T1070.005.yaml) | Indicator Removal: Network Share Connection Removal | 5 | windows |
| [T1070.006](AtomicRedTeam/atomics/T1070.006/T1070.006.yaml) | Indicator Removal: Timestomp | 10 | linux, macos, windows |
| [T1070.008](AtomicRedTeam/atomics/T1070.008/T1070.008.yaml) | Indicator Removal: Clear Mailbox Data | 6 | linux, macos, windows |
| [T1112](AtomicRedTeam/atomics/T1112/T1112.yaml) | Modify Registry | 92 | windows |
| [T1564](AtomicRedTeam/atomics/T1564/T1564.yaml) | Hide Artifacts | 5 | windows |
| [T1564.001](AtomicRedTeam/atomics/T1564.001/T1564.001.yaml) | Hide Artifacts: Hidden Files and Directories | 10 | linux, macos, windows |
| [T1564.002](AtomicRedTeam/atomics/T1564.002/T1564.002.yaml) | Hide Artifacts: Hidden Users | 3 | macos, windows |
| [T1564.003](AtomicRedTeam/atomics/T1564.003/T1564.003.yaml) | Hide Artifacts: Hidden Window | 3 | windows |
| [T1564.004](AtomicRedTeam/atomics/T1564.004/T1564.004.yaml) | Hide Artifacts: NTFS File Attributes | 5 | windows |
| [T1564.012](AtomicRedTeam/atomics/T1564.012/T1564.012.yaml) | Hide Artifacts: File/Path Exclusions | 1 | windows |

### 未纳入的技术

- 该提交的 `atomics/` 下没有 `T1562`（Impair Defenses）与 `T1211`（Exploitation for Defense Evasion）目录，因此本主题使用上表的 T1070、T1112、T1564 与 T1014 覆盖痕迹清理、配置削弱和可见性下降。后续上游若新增对应目录，可按同一路径约定补充。
- `T1564.006`（Run Virtual Instance）依赖 78 MB 的 VirtualBox 安装包与 cab，`T1564.008`（Email Hiding Rules）针对邮件系统而非终端，两者未纳入。需要时只从上游按固定提交单独获取。

## 文件范围与保存方式

- 上游仓库根目录的 `LICENSE.txt`、`README.md` 保存在 `AtomicRedTeam/`，技术清单在 `AtomicRedTeam/atomics/<Txxxx>/`，保持上游相对路径，未改写原文。
- 每个技术目录保存 `*.yaml` 与 `*.md`；`src/` 下保留小于 5 MB 的文本源码与脚本。`bin/` 下的 exe、dll、msi 等二进制与 `packages/` 第三方依赖包未保存，YAML 中保留原下载地址和前提检查。
- 共 34 个文件、360,672 字节，单文件最大 99,412 字节。逐文件 SHA-256 见 [校验清单.sha256](校验清单.sha256)，可用 `sha256sum -c 校验清单.sha256` 在本目录核对。
- 上游部分测试文件带有仅在隔离测试中使用的临时账号口令字面值（例如 T1070.003 的 `testuser1`、T1564.002 的 `AtomicOperator`），它们不是实际环境凭据；详见来源说明。

## 出处与许可

- 发布者：Red Canary, Inc.；仓库：<https://github.com/redcanaryco/atomic-red-team>；固定提交：`a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`（上游 `master`，提交时间 2026-11-06T23:36:18Z）；取得日期：2026-12-20。
- 许可：MIT，上游 `LICENSE.txt` 原文保留在 [AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)（Copyright (c) 2018 Red Canary, Inc.）。T1014 的 `src/Linux/T1014.c` 另标 `MODULE_LICENSE("GPL")`，原文保留。
- 完整来源说明：[AtomicRedTeam-免杀与内存.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-免杀与内存.md)。
- 本页表格、中文注释与导读为库内补写；上游 YAML、Markdown 与源码为原文。

<!-- kb-navigation:start -->

- [AtomicRedTeam/](AtomicRedTeam/README.md)
- [T1014-内核模块加载测试注释.md](T1014-内核模块加载测试注释.md)
- [T1070-痕迹清理与时间戳篡改测试注释.md](T1070-痕迹清理与时间戳篡改测试注释.md)
- [T1112-注册表篡改与终端遥测削弱注释.md](T1112-注册表篡改与终端遥测削弱注释.md)
- [T1564-隐藏文件流与排除路径测试注释.md](T1564-隐藏文件流与排除路径测试注释.md)

<!-- kb-navigation:end -->
