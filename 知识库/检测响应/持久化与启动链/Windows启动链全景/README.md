# Windows 启动链全景

本专题从固件与引导程序出发，沿 Windows 启动链路一路向下：UEFI/Bootmgr → 内核与驱动 → 服务控制管理器（SCM）与自动启动服务 → Winlogon 与 Credential Provider → Userinit → Explorer/Shell → 各类持久化位置（Run/RunOnce 键、启动目录、服务、驱动、计划任务、COM、WMI 永久事件订阅、Active Setup、AppInit_DLLs）。重点不是罗列位置，而是每个位置的**触发顺序、触发条件、运行权限与安全上下文、可见性，以及相应的注册表/文件/日志痕迹**。

本专题以静态阅读 Microsoft 官方 win32 文档归档（49 篇）为基础，对关键段落逐段做中文注释并标注原文件相对路径与行号；UEFI/Bootmgr、Active Setup、启动目录等没有归档原文的环节在正文中明确标为“缺口”，只作说明。全程**没有运行任何载荷、没有修改注册表或服务、没有实测日志**，所写的检测映射属于预期推理。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：按启动阶段（UEFI/Bootmgr→驱动/服务→Winlogon/CP→Userinit/Explorer/Run→计划任务/WMI/COM/Active Setup）说明触发顺序、条件、权限、上下文、可见性与失败条件，附大对照表与常见误解 |
| [检测映射.md](检测映射.md) | 观测点（Sysmon、Windows 安全日志/系统日志、注册表审计、计划任务日志、WMI-Activity、SetupAPI 等）、Sigma/YARA/Suricata 方向、盲区与隔离验证设计（未执行） |
| [拆解注释/Run键与RunOnce语义.md](拆解注释/Run键与RunOnce语义.md) | `SetupApi/run-and-runonce-registry-keys.md` 逐段注释：四个键、`!` 与 `*` 前缀、Administrators 组限制、安全模式 |
| [拆解注释/Winlogon通知包-GINA与CredentialProvider.md](拆解注释/Winlogon通知包-GINA与CredentialProvider.md) | SecAuthN 7 篇逐段注释：Winlogon 键、通知包注册与事件、GINA 被忽略、Credential Provider、Userinit/Shell |
| [拆解注释/服务启动顺序与触发器.md](拆解注释/服务启动顺序与触发器.md) | Services 文档逐段注释：服务数据库、加载顺序（组顺序/Tag/依赖）、服务启动握手与 80 秒超时、触发事件、Session 0 隔离、服务与注册表 |
| [拆解注释/计划任务触发器与安全上下文.md](拆解注释/计划任务触发器与安全上下文.md) | TaskSchd 文档逐段注释：boot/logon/event/registration 触发器、logon type、RunLevel、安全上下文与 ACL、task SID 加固、COM handler、Hidden |
| [拆解注释/WMI永久事件订阅与COM类注册.md](拆解注释/WMI永久事件订阅与COM类注册.md) | WmiSdk 8 篇 + com 7 篇逐段注释：`__EventFilter`/`__FilterToConsumerBinding`/标准消费者、CreatorSID 与 ETW、CLSID 键、InprocServer32 的 ThreadingModel、TreatAs/AppID/DLL Surrogate |
| [上游原文/README.md](上游原文/README.md) | 上游来源（MicrosoftDocs/win32，固定提交、许可、选取范围、排除）与校验方式 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 51 条 SHA-256 清单（49 篇文档 + LICENSE + ThirdPartyNotices） |

## 建议阅读顺序

1. 本 README：先了解范围、证据状态与使用边界。
2. [机制与源码拆解.md](机制与源码拆解.md)：先读第 1 节的五阶段总览，再按阶段读；第 7 节的大对照表可当速查。
3. 按兴趣选读 [拆解注释/](拆解注释/) 中对应的逐段注释，回到原文核对行号。
4. [检测映射.md](检测映射.md)：看每个机制能留下什么痕迹、盲区在哪里。
5. [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)：确认来源、许可并自行复验哈希。

## 证据状态

- **静态阅读与源码分析**：机制描述来自归档的 Microsoft win32 文档（49 篇）的静态阅读；行号已逐文件核对，链接指向归档原文。文档中没有出现、本专题自行补充的内容均标明为“缺口”或“说明”。
- **未编译未运行未实测**：未运行任何载荷或攻击命令，未修改注册表/服务/计划任务/WMI 订阅/COM 注册，未在 Windows 上采集 Sysmon、安全日志或 WMI-Activity 日志；`检测映射.md` 中的观测点、事件 ID 与规则方向是预期推理，本机实测列为空。
- **来源报告与预期推理分离**：文档原文可核对的事实属于来源报告；关于触发时序、权限效果、日志可见性的推论、以及所有 Sigma/YARA/Suricata 方向均为预期推理，文中分别标注。
- **版本边界**：文档 `ms.date` 跨约 2018-05-31 至 2025-07-09，涉及 XP/2003/Vista/Windows 7/8 与较新版本的历史行为。GINA 与 Winlogon 通知包在 Vista 起被忽略（`SecAuthN/customizing-winlogon.md:17-18`）；AppInit_DLLs 在 Windows 8 启用 Secure Boot 时被禁用（`Dlls/secure-boot-and-appinit-dlls.md:11`）；Session 0 隔离自 Vista 起生效。具体行为以目标系统版本为准。
- **缺口**：UEFI/Bootmgr、启动目录（Startup 文件夹）、Active Setup、Credential Provider 的注册表注册路径、Explorer 自身与 AppInit_DLLs 的注册表位置没有归档官方原文，正文中只作说明，不附原文行号。

## 来源与许可摘要

| 来源 | 固定提交 | 许可 | 归档 |
| --- | --- | --- | --- |
| [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32) | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`（2026-11-11） | 文档 CC BY 4.0（`LICENSE`，署名 Microsoft Corporation 及贡献者）；`ThirdPartyNotices` 随附；`LICENSE-CODE` 未归档 | 49 篇 `desktop-src` 文档 + `LICENSE` + `ThirdPartyNotices`；上游自带 `SHA256SUMS.txt` 原样保留 |

校验：专题级 `上游原文/SHA256SUMS.txt` 共 51 条，Python `hashlib` 复验 51/51 一致，合计 247,271 字节，最大单文件 `WmiSdk/commandlineeventconsumer.md`（19,434 字节）。仅登记、未复制正文的在线来源（Microsoft Learn、MITRE ATT&CK、Sysmon 文档、UEFI 规范）及说明见 [来源说明](../../../参考资料/来源说明/红队与对抗/Windows启动链全景.md)。取得日期：2026-12-21。

## 相邻目录

- 上级：[持久化与启动链](../README.md)
- 同层专题：[macOS 持久化](../macOS持久化/README.md)
- 同层笔记（按技术编号）：[注册表Run键与启动目录-T1547.001.md](../注册表Run键与启动目录-T1547.001.md)、[Winlogon与ActiveSetup-T1547.004-014.md](../Winlogon与ActiveSetup-T1547.004-014.md)、[Windows计划任务与系统服务-T1053.005-T1543.003.md](../Windows计划任务与系统服务-T1053.005-T1543.003.md)、[WMI事件订阅与COM劫持-T1546.003-015.md](../WMI事件订阅与COM劫持-T1546.003-015.md)
- 本库检测与机制相关目录：[终端检测机制深挖](../../终端检测机制深挖/README.md)、[直接与间接系统调用](../../终端检测机制深挖/直接与间接系统调用/README.md)、[用户态钩子与解除](../../终端检测机制深挖/用户态钩子与解除/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)
- 来源说明：[Windows启动链全景](../../../参考资料/来源说明/红队与对抗/Windows启动链全景.md)

来源说明：[来源说明/Windows启动链全景.md](../../../参考资料/来源说明/红队与对抗/Windows启动链全景.md)。取得日期：2026-12-21。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
