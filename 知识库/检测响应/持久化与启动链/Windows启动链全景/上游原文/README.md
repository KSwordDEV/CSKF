# 上游原文说明

本目录只保存专题相关公开上游文件的原件与随附许可，不含中文注释或改写。共 1 个来源（Microsoft `win32` 文档仓库）、51 个文件（不含本说明和专题级 `SHA256SUMS.txt`）。固定提交与核验日期如下。**这些文件仅被静态阅读，没有执行其中提到的任何命令、脚本、注册表修改或服务/任务配置。**

## 1. MicrosoftDocs / win32（desktop-src 文档）

- 仓库：<https://github.com/MicrosoftDocs/win32>
- 固定提交：`bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`（`git log -1` 提交时间 2026-11-11 13:59:14 -0800，提交说明 "Update cng-mldsa-examples.md to remove prerelease note (#2241)"）
- 许可：文档内容为 Creative Commons Attribution 4.0 International（CC BY 4.0），见 [MicrosoftDocs-win32/LICENSE](MicrosoftDocs-win32/LICENSE)（文件首行 "Attribution 4.0 International"）；仓库代码另为 MIT（`LICENSE-CODE`，本次未归档）；[MicrosoftDocs-win32/ThirdPartyNotices](MicrosoftDocs-win32/ThirdPartyNotices) 原样保留。署名：Microsoft Corporation 及 win32 仓库贡献者。
- 选取范围：`desktop-src/` 下 49 篇 Markdown 文档，按主题分为：
  - `desktop-src/SecAuthN/`（10 篇）：Winlogon 职责、通知包注册/创建/事件、Winlogon 定制（GINA 与通知包在 Vista 后被忽略）、MSGina.dll 功能（LegalNotice、AutoAdminLogon、Userinit.exe、Shell 值）、Credential Provider 机制。
  - `desktop-src/Services/`（10 篇）：SCM 数据库（`HKLM\SYSTEM\CurrentControlSet\Services`）、自动启动服务顺序与 LKG、服务启动流程与 80 秒超时、服务触发器事件、Vista 起服务模型变化（Session 0 隔离等）、交互服务限制、服务与注册表（HKCU/HKCR）、调试服务、SCM 概述。
  - `desktop-src/TaskSchd/`（12 篇）：Task Scheduler 版本与启动、Boot/Logon/Registration/Event 触发器、Principal 的 LogonType 与 RunLevel、任务安全上下文、任务安全加固（task SID 与 RequiredPrivileges）、隐藏设置、COM handler 动作。
  - `desktop-src/WmiSdk/`（8 篇）：永久事件消费者组成与自动加载、`__EventFilter`、`__FilterToConsumerBinding`、`ActiveScriptEventConsumer`、`CommandLineEventConsumer`、标准消费者示例、绑定与 CreatorSID、事件安全。
  - `desktop-src/com/`（7 篇）：COM 注册表键总表、`HKLM\SOFTWARE\Classes\CLSID\{CLSID}` 子键、`InprocServer32`（ThreadingModel 与公寓映射）、`TreatAs`、`AutoTreatAs`、`AppID`（CLSID 下）、DLL Surrogates。
  - `desktop-src/SetupApi/`（1 篇）：`Run` / `RunOnce` 注册表键语义、`!` 与 `*` 前缀、安全模式与 HKLM RunOnce 的 Administrators 限制。
  - `desktop-src/Dlls/`（1 篇）：Secure Boot 与 AppInit_DLLs（Windows 8 起启用 Secure Boot 时禁用）。
- 排除：`desktop-src/` 下其余文档、`api/`、`samples/`、图片、构建配置、`.git`、`LICENSE-CODE`。本次归档不含任何可执行文件；最大单文件为 `MicrosoftDocs-win32/desktop-src/WmiSdk/commandlineeventconsumer.md`（19,434 字节），低于 5 MB。
- 用途：为 [机制与源码拆解.md](../机制与源码拆解.md)、[拆解注释/](../拆解注释/) 与 [检测映射.md](../检测映射.md) 中的注册表路径、键值语义、触发顺序与权限限制提供可追溯原文；归档反映 2026-11 的文档快照，不代表所有 Windows 版本的实现细节。
- 上游自带校验：仓库在 `MicrosoftDocs-win32/SHA256SUMS.txt` 另有一份对 49 篇文档加 `LICENSE`、`ThirdPartyNotices` 共 51 个文件的清单，原样保留；专题级 `SHA256SUMS.txt` 与之并列，口径见下。

## 校验方式

在 `上游原文/` 目录执行：

```bash
sha256sum -c SHA256SUMS.txt
```

专题级清单列出 51 个归档文件及相对路径（49 篇 `desktop-src` Markdown + `MicrosoftDocs-win32/LICENSE` + `MicrosoftDocs-win32/ThirdPartyNotices`）；不包含本说明 `README.md`、`SHA256SUMS.txt` 自身，也不包含上游自带的 `MicrosoftDocs-win32/SHA256SUMS.txt`。取得日期：2026-12-21（仓库固定提交日期为 2026-11-11）。在 Windows 上可用 Python `hashlib` 按相同规则复核，本库已复核 51 条全部一致。

## 未归档但登记的来源

Microsoft Learn 在线页面（如 Active Setup、RunOnce Registry Key 等未归档条目）、MITRE ATT&CK 技术页、Microsoft Sysmon 与 Windows 安全审计说明等，因页面版权、站点条款或未检得明确开放许可，仅在本库来源说明中登记 URL 与摘要，不复制正文：见 [Windows启动链全景来源说明](../../../../参考资料/来源说明/红队与对抗/Windows启动链全景.md)。

<!-- kb-navigation:start -->

- [MicrosoftDocs-win32/](MicrosoftDocs-win32/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
