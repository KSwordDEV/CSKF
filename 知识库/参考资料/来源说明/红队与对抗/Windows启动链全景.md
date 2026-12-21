# 来源说明：Windows 启动链全景

本页记录专题 [Windows启动链全景](../../../红队与对抗/持久化与启动链/Windows启动链全景/README.md) 的上游来源、归档范围、许可、校验结果与使用边界。取得日期：2026-12-21。

## 1. 已归档来源

| 发布者 | 仓库与固定提交 | 许可 | 选取范围 |
| --- | --- | --- | --- |
| Microsoft（win32 文档仓库） | <https://github.com/MicrosoftDocs/win32>，提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`（`git log -1`：2026-11-11 13:59:14 -0800，"Update cng-mldsa-examples.md to remove prerelease note (#2241)"） | 文档内容 CC BY 4.0（`LICENSE` 文件首行 "Attribution 4.0 International"）；仓库代码为 MIT（`LICENSE-CODE`，本次未归档）；随附 `ThirdPartyNotices` 原样保留 | `desktop-src/` 下 49 篇 Markdown 文档，分属 7 个目录：SecAuthN 10、Services 10、TaskSchd 12、WmiSdk 8、com 7、SetupApi 1、Dlls 1；另归档 `LICENSE`、`ThirdPartyNotices` 与上游自带 `SHA256SUMS.txt` |

归档位置：知识库下的专题目录 `知识库/红队与对抗/持久化与启动链/Windows启动链全景/上游原文/`，详见 [上游原文/README.md](../../../红队与对抗/持久化与启动链/Windows启动链全景/上游原文/README.md)。

### 选取与排除

- **选取**：与 Windows 启动链及持久化机制直接相关的主题——Winlogon 与通知包/GINA/Credential Provider（SecAuthN）、服务控制管理器与驱动服务数据库、自动启动顺序、服务触发器事件、Session 0 隔离（Services）、Task Scheduler 触发器/登录类型/RunLevel/任务安全加固（TaskSchd）、WMI 永久事件订阅与标准消费者（WmiSdk）、COM 注册表结构与 CLSID 注册（com）、`Run`/`RunOnce` 注册表键（SetupApi）、Secure Boot 与 AppInit_DLLs（Dlls）。
- **排除**：`desktop-src/` 下其余文档、`api/`、`samples/`、图片、构建配置、`.git`、`LICENSE-CODE`。未归档任何可执行文件。
- **未归档但相关**：`SecAuthN/registry-entries.md`、`event-handler-function-prototype.md`、`winlogon-and-gina.md`、`initializing-winlogon.md`、`winlogon-states.md`；`Services/localsystem-account.md`、`starting-a-service.md`；`TaskSchd` 各 `taskschedulerschema-*` 与 `trigger-*` 子页；`WmiSdk/logfileeventconsumer.md` 等标准消费者子页；`com/appid-key.md`、`localserver32.md`、`progid.md`、`autoconvertto.md`。这些页面在归档文档中被引用但本次未复制正文，本专题在正文中不以相对链接指向它们。
- **无归档原文的机制**：UEFI/Bootmgr、启动目录（Startup 文件夹）、Active Setup、Credential Provider 的注册表路径、Explorer 自身的文档、AppInit_DLLs 的注册表位置——专题正文将其标为“缺口”，只作说明，不附行号。
- **说明**：归档文件反映各文档 `ms.date` 标注日期（约 2018-05-31 至 2025-07-09），不代表所有 Windows 版本实现；上游提交时间 2026-11-11 与取得日期 2026-12-21 分别记录。

## 2. 仅登记、未复制正文的来源

| 发布者 | URL | 页面/版本信息（取得时所见） | 未归档理由 |
| --- | --- | --- | --- |
| Microsoft Learn | <https://learn.microsoft.com/windows-hardware/drivers/install/runonce-registry-key> | 由 `SetupApi/run-and-runonce-registry-keys.md` 第 24、39 行外链指向的 RunOnce Registry Key 页面 | 在线页面，站点条款未提供可随库再分发的开放许可，仅登记 URL |
| Microsoft Learn | <https://learn.microsoft.com/windows/win32/taskschd/task-scheduler-start-page> 及 Task Scheduler schema 子页 | Task Scheduler 文档入口与各 `taskschedulerschema-*` 子页；本次只归档了 `TaskSchd` 下 12 篇 | 内容众多，本次未逐页归档；正文未引用其行号 |
| Microsoft Learn | <https://learn.microsoft.com/windows-server/administration/windows-commands/schtasks>（及 `sc`、`reg` 命令文档） | 命令行工具参考页 | 页面条款，未归档 |
| MITRE ATT&CK | <https://attack.mitre.org/techniques/T1547/> 等（T1547.001、T1547.004、T1547.014、T1053.005、T1543.003、T1546.003、T1546.015） | 技术页（与专题同层笔记的编号对应） | 非微软文档，许可/条款未确认可归档，仅登记 |
| Microsoft Sysmon 文档 | <https://learn.microsoft.com/sysinternals/downloads/sysmon> | Sysmon 事件类型（1、7、11、12/13/14 等）参考 | 页面条款，未归档；检测映射中对 Sysmon 的描述为预期推理 |
| Microsoft 安全审计文档 | Windows 安全日志事件（4656/4657/4663、4688）说明页 | 审计策略与事件 ID 参考 | 页面条款，未归档；检测映射中标为预期推理 |
| UEFI Forum | <https://www.uefi.org> | Secure Boot 规范入口（由 `Dlls/secure-boot-and-appinit-dlls.md` 第 21 行外链指向） | 规范文档未确认开放许可，仅登记 |

### 未归档来源的主要事实摘要

- **RunOnce Registry Key**：`HKLM\...\RunOnce` 仅在重启后 Administrators 组成员登录时执行；`Run`/`RunOnce` 的值语法与 `!`、`*` 前缀见已归档的 `SetupApi/run-and-runonce-registry-keys.md`（本专题正文已引用）。
- **UEFI Secure Boot**：是 UEFI 协议，不是 Windows 8 的功能（`Dlls/secure-boot-and-appinit-dlls.md` 第 25 行）；启用 Secure Boot 时 AppInit_DLLs 在 Windows 8 起被禁用（第 11、19 行）。
- **Task Scheduler schema 子页**：`taskschedulerschema-*` 页面为 XML 元素定义（如 `BootTrigger`、`LogonTrigger`、`EventTrigger` 元素），是 `boottrigger.md:58`、`logontrigger.md:57`、`eventtrigger.md:58` 的外链目标；本专题只引用已归档正文。
- **MITRE ATT&CK**：同层笔记 [注册表Run键与启动目录-T1547.001.md](../../../红队与对抗/持久化与启动链/注册表Run键与启动目录-T1547.001.md)、[Winlogon与ActiveSetup-T1547.004-014.md](../../../红队与对抗/持久化与启动链/Winlogon与ActiveSetup-T1547.004-014.md)、[Windows计划任务与系统服务-T1053.005-T1543.003.md](../../../红队与对抗/持久化与启动链/Windows计划任务与系统服务-T1053.005-T1543.003.md)、[WMI事件订阅与COM劫持-T1546.003-015.md](../../../红队与对抗/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md) 分别对应这些技术编号。
- **Sysmon / 安全审计事件**：Sysmon 事件 1（进程创建）、7（镜像加载）、11（文件创建）、12/13/14（注册表）与安全日志 4656/4657/4663/4688 属常见观测点；本库仅在 [检测映射.md](../../../红队与对抗/持久化与启动链/Windows启动链全景/检测映射.md) 中作为预期推理引用。

## 3. 校验清单与核验

- 清单：[上游原文/SHA256SUMS.txt](../../../红队与对抗/持久化与启动链/Windows启动链全景/上游原文/SHA256SUMS.txt)，共 **51 条**（49 篇 `desktop-src` Markdown + `MicrosoftDocs-win32/LICENSE` + `MicrosoftDocs-win32/ThirdPartyNotices`）。
- 排除：`上游原文/README.md`、`上游原文/SHA256SUMS.txt` 自身，以及上游自带 `MicrosoftDocs-win32/SHA256SUMS.txt`（后者原样保留、另以自身格式列出同一批 51 个文件）。
- 校验命令（在 `上游原文/` 目录下）：

```bash
sha256sum -c SHA256SUMS.txt
```

- 实测结果（2026-12-21，Windows，Python `hashlib` 按相同清单逐条计算）：**51/51 全部一致**；无缺失、无多余；合计 **247,271 字节**；最大单文件 `MicrosoftDocs-win32/desktop-src/WmiSdk/commandlineeventconsumer.md`（19,434 字节）。上游自带 `MicrosoftDocs-win32/SHA256SUMS.txt` 亦经核验全部一致（51 条）。
- 上游 `LICENSE` 与 `tmp` 中克隆的 `LICENSE` 哈希一致（`7183EF97…3F5E` 开头/结尾值），确认归档文件来自同一提交。

## 4. 使用边界

- 归档仅用于静态学习与检测研究；**未执行**任何注册表修改、服务/驱动安装、计划任务注册、WMI 订阅创建或 COM 注册。
- 归档文档的许可为 CC BY 4.0，再分发须保留署名（Microsoft Corporation 及 win32 仓库贡献者）与许可文本；`ThirdPartyNotices` 须随附。仓库代码的 MIT 许可（`LICENSE-CODE`）未归档、本专题未使用代码文件。
- 文档仅反映各 `ms.date` 时点的描述；旧版（XP/2003/Vista）行为与现版本可能不同，尤其 GINA/通知包在 Vista 起被忽略（`SecAuthN/customizing-winlogon.md:17–18`）；UEFI/Bootmgr、Active Setup、启动目录等未归档内容不得当作已核实事实引用。
- 检测映射中的 Sysmon、Windows 审计事件、WMI-Activity 日志名称、Suricata 方向均为**预期推理或方向建议，未在本机实测**。

取得日期：2026-12-21。
