# 行为规避与环境指纹

本专题静态拆解 Windows 样本常用的行为规避与环境指纹：时间与用户交互检测、沙箱/虚拟机/固件与设备指纹、父子进程链与命令行混淆、签名与信誉依赖。材料来自 pafish、al-khaser、VMDE、Windows 命令行混淆分析器、Microsoft 官方 SDK 文档、PE 签名说明与 MITRE ATT&CK。

所有内容来自静态阅读、源码对照与文档查证；没有编译或运行 pafish、al-khaser、VMDE 与命令行混淆分析器，也没有在虚拟机、沙箱或联网环境执行检测。`检测映射.md` 中的观测点与验证步骤是实现方向，不是本机实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：时间/时钟检测、鼠标与对话框交互、CPU 与固件/设备指纹、父进程链与命令行混淆、信誉与签名依赖、失败条件与版本差异 |
| [拆解注释/pafish-沙箱与RTT逐段注释.md](拆解注释/pafish-沙箱与RTT逐段注释.md) | pafish 的通用沙箱判据、RDTSC/CPUID 与 7 项 RTT 检查逐段注释 |
| [拆解注释/al-khaser-计时延迟与父进程校验.md](拆解注释/al-khaser-计时延迟与父进程校验.md) | al-khaser 的延迟/等待/定时器、RDTSC、用户输入、固件、父进程为 explorer 的逐段注释 |
| [拆解注释/VMDE-设备与固件指纹注释.md](拆解注释/VMDE-设备与固件指纹注释.md) | VMDE 的 CPUID 与 hypervisor 厂商、I/O 端口后门、固件字符串与 PCI VID、Sandboxie 对象与缺陷 |
| [拆解注释/命令行混淆判定-算法对照.md](拆解注释/命令行混淆判定-算法对照.md) | wietze 工具的五类变形、等价性判定、字符范围与样例报告对照 |
| [检测映射.md](检测映射.md) | Sysmon、Windows 审计、ETW、AMSI、注册表/文件/网络日志的观测点、Sigma/YARA/Suricata 方向、盲区与隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 固定提交、许可、选取与排除范围 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 69 个上游文件的 SHA-256 清单，可运行 `sha256sum -c` 校验 |

## 建议阅读顺序

1. [机制与源码拆解.md](机制与源码拆解.md) 第 1–2 节：先看“环境检查如何变成程序分支”，再读 Sleep/GetTickCount 与各类定时器的差异。
2. 第 3 节与 [pafish 注释](拆解注释/pafish-沙箱与RTT逐段注释.md)：鼠标移动、点击、双击、对话框确认四个 RTT 判据的输入与失败条件。
3. 第 4 节与 [al-khaser 注释](拆解注释/al-khaser-计时延迟与父进程校验.md)、[VMDE 注释](拆解注释/VMDE-设备与固件指纹注释.md)：硬件与固件字符串、设备/驱动/互斥体、CPUID 和 I/O 端口后门。
4. 第 5 节与 [命令行混淆算法对照](拆解注释/命令行混淆判定-算法对照.md)：父进程属性、CreateProcess/QueryFullProcessImageName、五类命令行变形与语义等价判定。
5. 第 6 节与 [检测映射.md](检测映射.md)：把每个检查映射到可采集日志，区分可观测、可绕过和仅有间接相关性的事件。

## 来源与许可摘要

| 来源 | 固定提交 | 许可 | 归档范围 |
| --- | --- | --- | --- |
| a0rtega/pafish | `b497899ff355ea7b9ecc1f5cd34a9fd1def02aec` | GPL-3.0 | `pafish` 目录源码中与沙箱、RTT、CPU、VMware、VirtualBox、调试器、Sandboxie 相关的 20 个文件及 `LICENSE.txt` |
| LordNoteworthy/al-khaser | `a14ba9f014ecba3659e5f939109259ca8c3a04fa` | GPL-2.0 | `TimingAttacks/timing.cpp`、`AntiDebug/ParentProcess.{cpp,h}`、`AntiVM/Generic.cpp`/`.h` 和 `LICENSE` |
| hfiref0x/VMDE | `57b1f5851e3a149039e976b8b1f856d3c714e218` | MIT | `detect.c`、`main.c`、`sup.c`、`sup.h`、README 与 `LICENSE.md`；未复制含占位符常量的 `detect.h` |
| wietze/windows-command-line-obfuscation | `dd9c29e82ffc8375e97fabb98971c9c19ca01326` | AGPL-3.0 | 四个 `analyse_obfuscation` 脚本、README、4 份小型 `sample_results` 报告及 `LICENSE` |
| MicrosoftDocs/sdk-api | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC-BY-4.0、代码 MIT | 19 篇按函数/结构页文档及两份许可 |
| MicrosoftDocs/win32 | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC-BY-4.0 | `desktop-src/SecBP/understanding-pe-signatures.md` 与许可 |
| mitre-attack/attack-stix-data | `a8db2f52eb933c9c99060c123e088b3326d3a607` | MITRE 自定义许可 | 从 Enterprise ATT&CK 20.1 抽取的 15 个技术对象、9 条关系、许可与 README |

各项原始许可证随 `上游原文/` 保存。取得日期统一为 2026-12-20。归档取舍、未复制正文的候选来源与未归档部分见 [来源说明](../../../参考资料/来源说明/红队与对抗/行为规避与环境指纹.md)。

## 相邻目录

- 上级：[终端检测机制深挖](../README.md)
- 同批专题：[直接与间接系统调用](../直接与间接系统调用/README.md)、[用户态钩子与解除](../用户态钩子与解除/)、[睡眠混淆与内存加密](../睡眠混淆与内存加密/)、[内核回调与驱动检测](../内核回调与驱动检测/README.md)
- 相关方向：[免杀与终端规避](../../免杀与终端规避/README.md)、[EDR 对抗与终端监控](../../EDR对抗与终端监控/README.md)、[内存驻留与进程执行](../../内存驻留与进程执行/README.md)
- 官方机制文档：[终端检测机制官方文档](../../终端检测机制官方文档/README.md)
- 检测规则与日志：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)

## 文末出处

- 上游原文固定提交、许可与文件清单：[上游原文/README.md](上游原文/README.md)。
- 许可与采集边界：[来源说明](../../../参考资料/来源说明/红队与对抗/行为规避与环境指纹.md)。
- 本文为自行补写；未复制或改写上游正文，代码片段通过相对链接指向原文行号。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
