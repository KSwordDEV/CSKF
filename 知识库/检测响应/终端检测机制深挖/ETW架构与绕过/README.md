# ETW 架构与遥测绕过

本专题（【A2 ETW 架构与遥测绕过】）是 Windows ETW（Event Tracing for Windows）的静态学习归档：Provider / 会话 / 消费者模型、`EventRegister` → `EventWrite` / `EtwEventWrite` 的调用链、ETW-TI 与 .NET 运行时 ETW，以及针对 ETW 遥测的常见篡改路径和补盲方向。

全部内容来自上游源码、清单与官方文档的**静态阅读**，**未在 Windows 上编译、运行、加载或测试任何组件，未执行任何绕过脚本或攻击命令**。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（10 节）：ETW 架构三件套、Provider 模型、EtwEventWrite 调用链、krabsetw/SilkETW/.NET 代码拆解、ETW-TI 与内核提供者、6.1–6.7 绕过路径与补盲、版本差异、失败条件与常见误解、检测视角 |
| [拆解注释/01-SilkETW-用户态ETW采集器与命令行.md](拆解注释/01-SilkETW-用户态ETW采集器与命令行.md) | `ETWCollector.cs` / `Program.cs` 逐段注释：会话创建、`TraceEventSession`、过滤器、输出与返回码 |
| [拆解注释/02-krabsetw-会话封装与Provider启用.md](拆解注释/02-krabsetw-会话封装与Provider启用.md) | `etw.hpp` / `provider.hpp` 逐段注释：`trace_info`、`StartTrace` 重试与 `attached_`、rundown、`provider_name_to_guid` |
| [拆解注释/03-krabsetw-事件解码与Schema缓存.md](拆解注释/03-krabsetw-事件解码与Schema缓存.md) | `trace.hpp` / `parser.hpp` / `tdh_helpers.hpp` 逐段注释：事件类型判别、schema 缓存键、hint 线性扫描、类型断言 |
| [拆解注释/04-EtwExplorer-清单解析与WMI回退.md](拆解注释/04-EtwExplorer-清单解析与WMI回退.md) | `ManifestParser.cs` 逐段注释：清单 XML 解析、版本后缀与 opcode 名、`root\WMI` EventTrace 回退 |
| [拆解注释/05-dotnet-EventSource与运行时ETW发射.md](拆解注释/05-dotnet-EventSource与运行时ETW发射.md) | `EventSource.cs` / `eventtrace.cpp` / `NativeRuntimeEventSource.cs` / `EventPipe.cs` 逐段注释 |
| [检测映射.md](检测映射.md) | 观测层次、按主题观测点与字段、Sigma/YARA/Suricata 方向、盲区与规避面、隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 上游表（URL / commit / 许可 / 范围）、仅登记未复制来源、库内复用说明、与注释的对应 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 52 条上游原文的 SHA-256 清单（961,100 字节） |

## 阅读顺序

1. [机制与源码拆解.md](机制与源码拆解.md) 第 2–3 节（架构与 Provider 模型）
2. 第 4 节（会话生命周期：krabsetw → SilkETW → .NET → EtwExplorer），配合 [拆解注释/01](拆解注释/01-SilkETW-用户态ETW采集器与命令行.md)–[05](拆解注释/05-dotnet-EventSource与运行时ETW发射.md)
3. 第 5 节（ETW-TI 与内核提供者）和第 6 节（绕过路径与补盲）
4. 第 7–9 节（版本差异、失败条件、检测视角），再读 [检测映射.md](检测映射.md)
5. 需要核对原文时查 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)

## 证据状态

- **未执行 / 静态阅读**：所有结论来自源码与文档阅读；未在 Windows 上编译、运行、加载或测试；未运行载荷、绕过脚本或攻击命令。
- 上游原文固定提交并附 SHA-256 清单（`上游原文/SHA256SUMS.txt`，Python `hashlib.sha256` 复验 52/52 一致）。
- 调用链中 `ntdll!EtwEventWrite` 的内部符号与分层标注为“公开逆向共识”，本库未自行反汇编验证。
- 事件 ID、GUID、常量与 API 可用性需按目标 Windows 版本核对（见机制文第 7 节）。

## 来源与许可

- 上游：MicrosoftDocs/win32、MicrosoftDocs/sdk-api（CC BY 4.0 + LICENSE-CODE MIT）、microsoft/krabsetw、zodiacon/EtwExplorer、dotnet/runtime（MIT）、mandiant/SilkETW（Apache-2.0）。逐项 URL、commit、许可与选定范围见 [上游原文/README.md](上游原文/README.md)。
- 仅登记未复制（许可不明）：pathtofile/SealighterTI、repnz/etw-providers-docs。
- 复用库内归档：`终端检测机制官方文档/MicrosoftDocs-win32`（同提交 `bc82a65f…`，含 7 篇 ETW 文档与其自有校验清单）、`内核回调与驱动检测/上游原文`（sdk-api `evntrace` 6 篇 + EtwTiViewer，MIT）。
- 取得日期：2026-12-21。来源说明：[知识库/参考资料/来源说明/红队与对抗/ETW架构与绕过.md](../../../参考资料/来源说明/红队与对抗/ETW架构与绕过.md)。
- 本专题自写文字按库内 MIT 许可；上游原文保留各自 LICENSE。

## 使用边界

- 仅用于防御性检测研究与教学；不提供可直接运行的绕过脚本。
- 不复制许可不明仓库的正文；仅登记来源。
- 文中“绕过路径”是机制归纳，任何验证须在隔离环境、有授权的前提下进行。

## 相邻目录

- [../README.md](../README.md)：终端检测机制深挖（父级）
- [../../终端检测机制官方文档/README.md](../../终端检测机制官方文档/README.md)：MicrosoftDocs-win32 官方文档归档（含 ETW 基础文档）
- [../内核回调与驱动检测/README.md](../内核回调与驱动检测/README.md)：ETW-TI 消费者（EtwTiViewer）与内核提供者
- [../用户态钩子与解除/README.md](../用户态钩子与解除/README.md)：inline hook / IAT hook 的检测
- [../直接与间接系统调用/README.md](../直接与间接系统调用/README.md)：syscall 层观测
- [../AMSI架构与绕过/README.md](../AMSI架构与绕过/README.md)：AMSI 与 ETW 常被同时篡改
- [../终端篡改与驱动滥用/README.md](../终端篡改与驱动滥用/README.md)
- [../../../检测响应/Sigma规则/README.md](../../../检测响应/Sigma规则/README.md)
- [../../../检测响应/YARA文件规则/README.md](../../../检测响应/YARA文件规则/README.md)
- [../../../检测响应/Sysmon日志采集/README.md](../../../检测响应/Sysmon日志采集/README.md)
- [../../../检测响应/Windows日志分析/README.md](../../../检测响应/Windows日志分析/README.md)
- [../../../检测响应/Suricata流量检测/README.md](../../../检测响应/Suricata流量检测/README.md)

## 出处

本文件、[机制与源码拆解.md](机制与源码拆解.md)、[拆解注释/](拆解注释/) 与 [检测映射.md](检测映射.md) 中引用的上游原文均位于 [上游原文/](上游原文/README.md)，提交与许可见 [上游原文/README.md](上游原文/README.md)；来源登记见 [知识库/参考资料/来源说明/红队与对抗/ETW架构与绕过.md](../../../参考资料/来源说明/红队与对抗/ETW架构与绕过.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
