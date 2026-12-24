# AMSI 架构与绕过

本专题静态研究 Windows Antimalware Scan Interface（AMSI）：`amsi.dll` 的导出接口与同进程 COM 提供程序架构，PowerShell / Windows Script Host / Office VBA / .NET 等触发点，`AMSI_RESULT` 的判定语义，以及围绕 `AmsiScanBuffer` 的内存补丁与降级路径。材料全部来自公开许可的上游源码与微软文档（逐项登记在 [上游原文/README.md](上游原文/README.md) 与 [来源说明](../../../参考资料/来源说明/红队与对抗/AMSI架构与绕过.md)），本库为逐段注释与机制整理，**未执行任何示例、补丁或绕过代码**。

## 目录表

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文档：组件与调用关系、`amsi.h` 接口、`IAmsiStream`/`IAntimalwareProvider`、触发点、`AMSI_RESULT` 语义、补丁字节与调用约定、版本差异、常见误解、检测视角；引用均标注原文件相对路径与行号 |
| [拆解注释/PowerShell-AmsiUtils初始化与扫描路径注释.md](拆解注释/PowerShell-AmsiUtils初始化与扫描路径注释.md) | `SecuritySupport.cs:1339-1771` 逐段注释：静态构造、`Init`、`WinScanContent`、`WinReportContent`、`CheckAmsiInit`、P/Invoke 声明 |
| [拆解注释/PowerShell-CompiledScriptBlock安全校验与ETW注释.md](拆解注释/PowerShell-CompiledScriptBlock安全校验与ETW注释.md) | `CompiledScriptBlock.cs:163-260` 安全校验流程与 `PSEtwLog*.cs` 的 AMSI 状态事件 |
| [拆解注释/Windows-classic-samples-AmsiProvider注释.md](拆解注释/Windows-classic-samples-AmsiProvider注释.md) | `AmsiProvider.cpp` 逐段注释：`IAntimalwareProvider` 实现、`GetAttribute` 两段式读取、注册表注册 |
| [拆解注释/Windows-classic-samples-AmsiStream注释.md](拆解注释/Windows-classic-samples-AmsiStream注释.md) | `AmsiStream.cpp` 逐段注释：`IAmsiStream` 的文件流/内存流实现与 `CAntimalware` 调用 |
| [拆解注释/AmsiScanBuffer补丁实现对照注释.md](拆解注释/AmsiScanBuffer补丁实现对照注释.md) | `AmsiBypass.cs`（GPL-3.0）与 `SharpSploit/Amsi.cs`（BSD-3）的补丁实现逐行对照 |
| [检测映射.md](检测映射.md) | 观测点、日志字段与判据、Sigma/YARA/Suricata 方向、盲区与验证方法 |
| [上游原文/README.md](上游原文/README.md) | 上游仓库 URL/commit/许可/选取范围、未复制仓库说明、SHA256SUMS 校验方法 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 48 个归档文件的 SHA-256 清单 |

## 阅读顺序

1. [机制与源码拆解.md](机制与源码拆解.md) 第 1–5 节：先建立组件图与接口/结果语义的整体图景。
2. [拆解注释/PowerShell-AmsiUtils初始化与扫描路径注释.md](拆解注释/PowerShell-AmsiUtils初始化与扫描路径注释.md) 与 [拆解注释/PowerShell-CompiledScriptBlock安全校验与ETW注释.md](拆解注释/PowerShell-CompiledScriptBlock安全校验与ETW注释.md)：看调用方如何把扫描结果变成“抛异常/放行”。
3. [拆解注释/Windows-classic-samples-AmsiProvider注释.md](拆解注释/Windows-classic-samples-AmsiProvider注释.md) 与 [拆解注释/Windows-classic-samples-AmsiStream注释.md](拆解注释/Windows-classic-samples-AmsiStream注释.md)：看提供程序侧与流对象的契约。
4. [拆解注释/AmsiScanBuffer补丁实现对照注释.md](拆解注释/AmsiScanBuffer补丁实现对照注释.md) 与 [机制与源码拆解.md](机制与源码拆解.md) 第 6、10 节：补丁字节、调用约定与成立条件。
5. [检测映射.md](检测映射.md) 与 [机制与源码拆解.md](机制与源码拆解.md) 第 9 节：观测点、规则方向与盲区。
6. 需要核对原文时打开 [上游原文/README.md](上游原文/README.md)，或用 `cd 上游原文 && python -c "import hashlib..."` 按 `SHA256SUMS.txt` 复验。

## 证据状态

- **未执行 / 静态阅读**：本专题所有结论来自阅读公开源码、微软文档与上游 README 的静态分析；未运行任何示例程序、未编译 `AmsiProvider`/`AmsiStream`、未 `regsvr32` 注册提供程序、未运行任何补丁或绕过脚本、未在实机验证任何检测规则。
- 所有“绕过有效/被拦截”的表述均限定为**源码语义层面**（例如 `SecuritySupport.cs:1468-1473` 对失败的降级处理），不代表在特定 Windows/PowerShell 版本或特定安全产品上实测成立。
- 部分事实来自官方文档文字而非源码（Windows Script Host、Office VBA、.NET CLR 的具体调用点），文中已标注“未用源码核验”。

## 来源与许可

- 官方文档（库内已有，未重复复制）：[终端检测机制官方文档](../../终端检测机制官方文档/README.md) 的 `MicrosoftDocs-win32` 目录（`desktop-src/AMSI`、`desktop-src/ETW`，CC BY 4.0，commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`）。
- 本专题新增归档（详见 [上游原文/README.md](上游原文/README.md)）：

| 上游 | commit | 许可 | 选取范围 |
| --- | --- | --- | --- |
| [MicrosoftDocs/sdk-api](https://github.com/MicrosoftDocs/sdk-api) | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0、代码 MIT | `sdk-api-src/content/amsi/` 全部 25 个 md，LICENSE、LICENSE-CODE |
| [PowerShell/PowerShell](https://github.com/PowerShell/PowerShell) | `6460b241f9291c850a0df92000b3544191739748` | MIT | `SecuritySupport.cs`、`CompiledScriptBlock.cs`、`PSEtwLog.cs`、`PSEtwLogProvider.cs`、`AmsiInterface.Tests.ps1`、LICENSE.txt（保持原相对路径） |
| [microsoft/Windows-classic-samples](https://github.com/microsoft/Windows-classic-samples) | `434f6002bdf9cf9829406c3ff2b33387982d6168` | MIT | `Samples/AmsiProvider/`、`Samples/AmsiStream/` 与 LICENSE |
| [rasta-mouse/AmsiScanBufferBypass](https://github.com/rasta-mouse/AmsiScanBufferBypass) | `90ac15b72430a9d3920a1e535aa216da7c8f147c` | GPL-3.0-only | `AmsiBypass.cs`、README、LICENSE |
| [cobbr/SharpSploit](https://github.com/cobbr/SharpSploit) | `c16931ddb8cd2335e0bd26feb9aaa35f449d48db` | BSD-3-Clause | `Amsi.cs`、LICENSE |

- 仅登记来源、未复制：`S3cur3Th1sSh1t/Amsi-Bypass-Powershell`（仓库无 LICENSE，许可不明）、`BC-SECURITY/Empire`（BSD-3，相关为二进制 BOF 与 yaml，未归档）、`PowerSploit`（无 AMSI 相关文件）、`dotnet/runtime`（未下载）。见 [来源说明](../../../参考资料/来源说明/红队与对抗/AMSI架构与绕过.md)。

## 使用边界

- 仅用于防御性学习、检测工程与规则编写；不提供可直接运行的绕过步骤或完整攻击链，文中字节序列与代码片段用于解释检测特征与调用约定。
- GPL-3.0 的 `AmsiBypass.cs` 原样保留许可；引用其内容时请遵守 GPL-3.0 的署名与相同方式共享要求。
- 未在本目录存放任何二进制、可执行文件或编译产物；未执行上游示例。

## 相邻目录

- 上级：[终端检测机制深挖](../README.md)
- 官方文档：[终端检测机制官方文档](../../终端检测机制官方文档/README.md)
- 同批/相关红队专题：[免杀与终端规避](../../免杀与终端规避/README.md)、[EDR对抗与终端监控](../../EDR对抗与终端监控/README.md)、[内存驻留与进程执行](../../内存驻留与进程执行/README.md)
- 检测目录：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)
- 来源登记：[AMSI架构与绕过（来源说明）](../../../参考资料/来源说明/红队与对抗/AMSI架构与绕过.md)

## 出处

- 上游版本：MicrosoftDocs/win32 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`；sdk-api `656e9656bfaef34dd29cd7ee9e1146aec17e924c`；PowerShell/PowerShell `6460b241f9291c850a0df92000b3544191739748`；Windows-classic-samples `434f6002bdf9cf9829406c3ff2b33387982d6168`；AmsiScanBufferBypass `90ac15b72430a9d3920a1e535aa216da7c8f147c`；SharpSploit `c16931ddb8cd2335e0bd26feb9aaa35f449d48db`。
- 取得日期：2026-12-21。
- 许可：见上表与 [上游原文/README.md](上游原文/README.md)。
- 适用条件：Windows 10 / Server 2016 及以上（AMSI 引入版本）；PowerShell 相关结论以 7.x 源码为准，5.1 的差异未逐一核验。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
