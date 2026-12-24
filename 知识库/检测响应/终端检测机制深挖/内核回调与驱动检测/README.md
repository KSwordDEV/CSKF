# 内核回调与驱动检测

本专题拆解 Windows 内核向第三方驱动开放的几类观测与拦截入口——进程/线程创建通知、映像加载通知、对象管理器句柄操作回调、文件系统微过滤（minifilter）与 ETW-Threat-Intelligence（ETW-TI）——以及它们各自的注册方式、回调上下文与 IRQL、版本差异、能力边界和检测盲区。内容以静态阅读 Microsoft Learn 官方文档与公开源码为主，未在 Windows 上编译、加载或运行任何驱动、服务与 ETW 会话。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：五类入口的注册 API、关键数据结构、调用链、版本差异、执行上下文约束、失败现象与盲区；“覆盖—盲区”对照表与版本汇总 |
| [拆解注释/01-进程与映像通知回调-文档对照.md](拆解注释/01-进程与映像通知回调-文档对照.md) | `PsSetCreateProcessNotifyRoutine`/`Ex`/`Ex2`、线程与映像通知、`PS_CREATE_NOTIFY_INFO`、`IMAGE_INFO`/`IMAGE_INFO_EX` 的文档行号对照与逐字段注释 |
| [拆解注释/02-obcallback-句柄保护回调.md](拆解注释/02-obcallback-句柄保护回调.md) | Microsoft `general/obcallback` 样例 `callback.c` 的注册、pre/post 回调、`KernelHandle` 判断与注销逐段注释 |
| [拆解注释/03-minispy-微过滤器注册与回调.md](拆解注释/03-minispy-微过滤器注册与回调.md) | Microsoft `minispy` 样例的 `FLT_OPERATION_REGISTRATION` 表、`FLT_REGISTRATION`、`DriverEntry`、pre/post 回调与文件名查询逐段注释 |
| [拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md](拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md) | `EtwTiViewer` 的用户态实时 ETW 会话、Task/Keyword 命名表、TDH 解码，以及驱动侧回退通知与命名管道转发的逐段注释；指出文件头注释与实现的差异 |
| [检测映射.md](检测映射.md) | 按主题的观测点（Sysmon、Windows 审计、ETW、AMSI、auditd/eBPF、网络日志）、Sigma/YARA/Suricata 规则方向、覆盖条件与盲区、隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 归档来源、固定提交、许可、选取与排除范围、校验说明 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 52 个上游文件的 SHA-256，可用 `sha256sum -c` 核对 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1 节，明确“回调在谁的内核路径上、以什么 IRQL 和线程上下文执行、能否阻塞/改写操作”三个判断维度；
2. 按需读第 2～4 节与拆解注释 01～03，对照官方文档逐字段理解进程/映像/句柄/文件四类回调的数据来源与限制；
3. 读第 5 节与拆解注释 04，理解 ETW-TI 是受保护提供程序、订阅者需要满足什么条件，以及 `EtwTiViewer` 中驱动与用户态消费者各自做了什么；
4. 读第 6～7 节与 [检测映射.md](检测映射.md)，把每类回调的覆盖范围对应到日志源、规则方向与隔离验证步骤；
5. 需要复核引用时查 `上游原文/`，需要核对许可与未归档来源时查 [来源说明](../../../参考资料/来源说明/红队与对抗/内核回调与驱动检测.md)。

## 证据状态

- 全部内容为静态阅读、源码文本分析与 SHA-256 校验；未编译任何示例或驱动、未在 Windows 上安装微过滤器或回调驱动、未创建 ETW-TI 会话、未修改任何进程的 `EPROCESS`、未运行 Sigma/YARA/Suricata 规则。
- 文中“来源报告”指上游文档或代码注释直接写明的内容；“预期推理”指由公开接口语义推导、但本机未验证的行为；本机实测一栏均为“无”。
- 事件 ID、字段布局、最大注册数量等数值以归档的文档版本为准，落盘到具体 Windows 版本前需在目标环境复核。

## 来源与许可

- 归档并复制：MicrosoftDocs/windows-driver-docs-ddi（文档 CC BY 4.0、代码 MIT）、MicrosoftDocs/sdk-api（文档 CC BY 4.0、代码 MIT）、microsoft/Windows-driver-samples（MS-PL，含 minispy 与 obcallback 样例）、adanto/EtwTiViewer（MIT）。上游许可文件均随原文保留。
- 仅登记来源、未复制正文：repnz/etw-providers-docs（仓库无 `LICENSE`）、fluxsec.red 的 ETW-TI 文章、0xflux/Sanctum（未核实许可）。
- 取得日期均为 2026-12-20，提交号与选取范围见 [上游原文/README.md](上游原文/README.md) 与来源说明。库内自写文字与注释按仓库约定采用 MIT。

## 相邻目录

- 上级：[终端检测机制深挖](../README.md)
- 同层专题：[用户态钩子与解除](../用户态钩子与解除/)（目录）、[直接与间接系统调用](../直接与间接系统调用/README.md)、[睡眠混淆与内存加密](../睡眠混淆与内存加密/)（目录）
- 相关方向：[EDR 对抗与终端监控](../../EDR对抗与终端监控/README.md)、[免杀与终端规避](../../免杀与终端规避/README.md)、[终端检测机制官方文档](../../终端检测机制官方文档/README.md)
- 检测规则：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
