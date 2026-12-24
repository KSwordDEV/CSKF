# 无文件执行与脚本引擎

本专题静态拆解 Windows 与 Linux 上“不落盘或尽量少落盘”的脚本执行面：PowerShell 引擎与 AMSI（Antimalware Scan Interface）的交互、Windows Script Host（WSH：`wscript.exe` / `cscript.exe`）、HTML 应用程序宿主 `mshta.exe`，以及 LOLBAS 与 GTFOBins 所记录的“合法二进制/解释器被滥用于执行”的机制。重点不是给出载荷，而是把**宿主如何接收脚本、脚本在哪里被扫描或绕过扫描、会留下哪些系统观测点**讲清楚。

## 证据状态

- 本专题全部内容来自**静态阅读与源码分析**：上游文档原文、PowerShell/PowerShell 固定提交源码、LOLBAS/GTFOBins 库内已有条目。
- **未编译运行、未实测**任何上游源码、脚本、载荷或检测规则；文中“预期推理”均未在本机验证，“来源报告”均指上游文档/LOLBAS 条目的原文陈述。
- AMSI 运行时行为依赖 Windows 版本、已注册的反恶意软件提供程序与宿主实现；本机非 Windows，无运行态证据。
- 取得日期统一记为 2026-12-20。

## 目录

| 文件/目录 | 内容 |
| --- | --- |
| [机制与源码拆解.md](./机制与源码拆解.md) | PowerShell AMSI 调用链、ScriptBlock 安全前置检查、WSH/MSHTA 执行面、LOLBAS/GTFOBins 横评 |
| [拆解注释/01-PowerShell-AMSI扫描调用链.md](./拆解注释/01-PowerShell-AMSI扫描调用链.md) | `SecuritySupport.cs` 中 `AmsiUtils` 逐函数中文注释与行号对照 |
| [拆解注释/02-ScriptBlock安全前置检查与成员调用通知.md](./拆解注释/02-ScriptBlock安全前置检查与成员调用通知.md) | `CompiledScriptBlock.cs` 编译前检查、日志与 `.NET` 成员调用通知 |
| [拆解注释/03-WSH与MSHTA命令面与LOLBAS条目对照.md](./拆解注释/03-WSH与MSHTA命令面与LOLBAS条目对照.md) | `wscript`/`cscript` 参数表、MSHTA 的 LOLBAS 条目逐项解读 |
| [拆解注释/04-脚本解释器执行原语横评.md](./拆解注释/04-脚本解释器执行原语横评.md) | PowerShell/WSH/MSHTA 与 Linux 解释器（GTFOBins）执行原语对照 |
| [检测映射.md](./检测映射.md) | 系统观测点、Sigma/YARA/Suricata 规则方向、覆盖条件与盲区、隔离验证设计 |
| [上游原文/README.md](./上游原文/README.md) | 每个来源的地址、固定提交、许可与选取范围；校验清单见 `SHA256SUMS.txt` |
| [上游原文/SHA256SUMS.txt](./上游原文/SHA256SUMS.txt) | 已保存 36 个上游文件的 SHA-256（`sha256sum -c` 方式校验） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/无文件执行与脚本引擎.md) | 发布者、URL、固定提交、许可依据、选定与排除范围 |

## 建议阅读顺序

1. [机制与源码拆解.md](./机制与源码拆解.md) 第 1–2 节：先建立 PowerShell/WSH/MSHTA/LOLBAS 四条执行面的边界。
2. [拆解注释/01-PowerShell-AMSI扫描调用链.md](./拆解注释/01-PowerShell-AMSI扫描调用链.md)：沿着 `ReallyCompile → PerformSecurityChecks → ScanContent → AmsiScanBuffer` 看扫描发生在哪一步。
3. [拆解注释/02-ScriptBlock安全前置检查与成员调用通知.md](./拆解注释/02-ScriptBlock安全前置检查与成员调用通知.md)：看扫描前后还有什么（安全哈希表豁免、管理员阻止区、可疑内容日志、`AmsiNotifyOperation`）。
4. [拆解注释/03-WSH与MSHTA命令面与LOLBAS条目对照.md](./拆解注释/03-WSH与MSHTA命令面与LOLBAS条目对照.md) 与 [04-脚本解释器执行原语横评.md](./拆解注释/04-脚本解释器执行原语横评.md)：把 Windows 脚本宿主与 Linux 解释器放在同一张观测表里。
5. [检测映射.md](./检测映射.md)：按进程创建、脚本块日志、AMSI、镜像加载、注册表与审计日志逐项核对覆盖和盲区。

## 来源与许可摘要

| 来源 | 固定提交 | 许可 | 本专题归档内容 |
| --- | --- | --- | --- |
| [PowerShell/PowerShell](https://github.com/PowerShell/PowerShell) | `6460b241f9291c850a0df92000b3544191739748` | MIT | `SecuritySupport.cs`、`CompiledScriptBlock.cs`、`Pipeline.cs`、`InitialSessionState.cs`、AMSI 测试文件、`LICENSE.txt` |
| [MicrosoftDocs/PowerShell-Docs](https://github.com/MicrosoftDocs/PowerShell-Docs) | `7fc681d1cd5cfb1a3129621e5be5d53fcee80f66` | CC-BY-4.0 | `about_PowerShell_exe`、`about_Execution_Policies`、`about_Group_Policy_Settings`、`about_Script_Blocks`、`about_Windows_PowerShell_5.1`（5.1）、`about_Pwsh`（7.4）、`security-features.md` |
| [MicrosoftDocs/windowsserverdocs](https://github.com/MicrosoftDocs/windowsserverdocs) | `2bba87e96cb3fca7eecb177c4a75686160c4742d` | CC-BY-4.0（文档）/ MIT（代码示例） | `wscript.md`、`cscript.md`、`powershell.md` |
| [MicrosoftDocs/sdk-api](https://github.com/MicrosoftDocs/sdk-api) | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | CC-BY-4.0（文档）/ MIT（代码示例） | AMSI 函数、接口、`AMSI_RESULT` 枚举文档 15 篇（含 `index.md`） |

库内已有的第三方资料只做相对链接，不重复归档：

- [开源红队工具手册/lolbas](../../../参考资料/引用原文/开源红队工具手册/lolbas/README.md)：LOLBAS 项目条目，仓库自带 GPL-3.0 `LICENSE`；本专题引用 `yml/OSBinaries/Mshta.yml`、`Regsvr32.yml` 等。
- [开源红队工具手册/GTFOBins](../../../参考资料/引用原文/开源红队工具手册/GTFOBins/README.md)：GTFOBins 条目，仓库自带 GPL-3.0 `LICENSE`；本专题引用 `_gtfobins/bash`、`python`、`perl`、`awk`、`env` 等。
- [终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI](../../终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/antimalware-scan-interface-portal.md)：库内已归档的 AMSI 官方介绍与参考索引，不重复复制。

## 相邻目录

- [内存与执行环境 上级说明](../README.md)
- [内存取证与痕迹](../内存取证与痕迹/README.md)
- [托管代码执行](../托管代码执行/README.md)
- [终端检测机制深挖/直接与间接系统调用](../../终端检测机制深挖/直接与间接系统调用/README.md)
- [参考资料/来源说明/红队与对抗](../../../参考资料/来源说明/红队与对抗/)

## 出处与适用条件

- 编写：本库专题整理；原文引用已分别保存在 `上游原文/` 与既有目录中。
- 上游版本：见上表固定提交；PowerShell 源码为 PowerShell 7 分支代码，Windows PowerShell 5.1 的差异依据 Microsoft Learn 文档说明，未对 5.1 二进制做反汇编。
- 取得日期：2026-12-20。
- 许可：各上游文件按其目录内 `LICENSE*` 文件执行；本专题原创文字与注释采用 MIT。
- 适用条件：AMSI 行为以 Windows 10 及以上、PowerShell 5.1/7（Windows）为准；非 Windows 平台上 PowerShell 的 AMSI 调用在源码中被编译为直接返回 `AMSI_RESULT_NOT_DETECTED`，不应当据此推断 Windows 行为。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
