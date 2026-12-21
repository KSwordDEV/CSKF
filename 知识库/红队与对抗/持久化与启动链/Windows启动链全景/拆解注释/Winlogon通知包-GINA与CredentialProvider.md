# Winlogon 通知包、GINA 与 Credential Provider 逐段注释

对象：归档的 MicrosoftDocs/win32 文档
[`SecAuthN/customizing-winlogon.md`](../上游原文/MicrosoftDocs-win32/desktop-src/SecAuthN/customizing-winlogon.md)（67 行）、
[`SecAuthN/registering-a-winlogon-notification-package.md`](../上游原文/MicrosoftDocs-win32/desktop-src/SecAuthN/registering-a-winlogon-notification-package.md)（21 行）、
[`SecAuthN/creating-a-winlogon-notification-package.md`](../上游原文/MicrosoftDocs-win32/desktop-src/SecAuthN/creating-a-winlogon-notification-package.md)（23 行）、
[`SecAuthN/winlogon-notification-events.md`](../上游原文/MicrosoftDocs-win32/desktop-src/SecAuthN/winlogon-notification-events.md)（34 行）、
[`SecAuthN/responsibilities-of-winlogon.md`](../上游原文/MicrosoftDocs-win32/desktop-src/SecAuthN/responsibilities-of-winlogon.md)（43 行）、
[`SecAuthN/credential-providers-in-windows.md`](../上游原文/MicrosoftDocs-win32/desktop-src/SecAuthN/credential-providers-in-windows.md)（66 行，`ms.date` 2025-07-09，是这批文档里较新的一篇）。
来源仓库 [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32)，固定提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`；许可 CC BY 4.0（[LICENSE](../上游原文/MicrosoftDocs-win32/LICENSE)）。行号均指该提交的归档文件。本注释为中文补写，短引用原文；仅静态阅读，未在 Windows 上注册任何 DLL 或修改 Winlogon 键。

## 1. 定制入口的代际分界（customizing-winlogon.md:11–18 行）

原文：

> Customize Winlogon behavior by implementing a Credential Provider.
>
> **Windows Server 2003 and Windows XP:** Credential Providers are not supported.
>
> The following sections describe ways to customize Winlogon in Windows versions prior to Windows Vista.
>
> > GINA DLLs and Winlogon notification packages are ignored in Windows Vista.

注释：

- Vista 及以后唯一官方支持的 Winlogon 定制入口是 **Credential Provider**；XP/2003 不支持 CP，用的是 GINA。
- 第 18 行给出关键结论：**GINA DLL 和 Winlogon 通知包在 Vista 被忽略**。这意味着在现代 Windows 上，`Winlogon\Notify` 子键与 `Winlogon\GinaDLL` 值的存在本身并不代表会被加载；检测与攻击面评估必须按版本区分。
- 同一句在 `msgina-dll-features.md:13–14` 再次出现（"GINA DLLs are ignored in Windows Vista."），两份文档互相印证。
- 本专题枚举 Winlogon 持久化位置时，把 `Winlogon\Notify`、`GinaDLL` 标为“Vista 起失效/仅历史意义”，不能当作现代 Windows 的有效持久化；`Userinit`、`Shell`、`AppInit_DLLs`（部分条件下失效，见 Dlls 文档）是另一组。

## 2. 通知包的组成与注册（registering-a-winlogon-notification-package.md:11–17 行）

原文：

> Information about Winlogon notification packages is stored in the registry. Registry entries specify the name of the notification package, the name of the DLL that implements the package, and the names of the functions that handle Winlogon events.
>
> When Winlogon starts, it checks the registry and loads any registered notification packages. When an event occurs, Winlogon calls the designated event handler function for each package. Multiple event notification packages may be registered on a system.
>
> To register your notification package, create a registry key named **Notify** as a subkey of the following registry key …
> **HKEY_LOCAL_MACHINE\Software\Microsoft\Windows NT\CurrentVersion\Winlogon**

注释：

- 注册表中至少记录三样东西：包名、实现 DLL 名、各事件处理函数名；工作表（registry entries 的详细值名）在 `registry-entries.md`，该文档未归档，本专题不编造值名拼写。
- **加载时机在 Winlogon 启动时**，即登录界面出现之前（对已安装机器是每次开机进入 Winlogon 阶段时）。这与 Run 键“登录后、Shell 之后”的时机完全不同：通知包在登录前就已加载到 Winlogon 进程上下文。
- 可以有多个通知包同时注册；因此一个 `Notify` 子键下的多个子键都应检查，不能看到第一个就停。
- 注册位置是 HKLM，写入需要管理员权限。归档文档未说明 Vista 之后该键是否仍被读取——按第 1 节，Vista 起被忽略（来源报告所述行为），所以实际只对 XP/2003 有效。

## 3. 通知包 DLL 的实现约束（creating-a-winlogon-notification-package.md:11–19 行）

- 第 11 行：通知包是导出处理函数的 DLL；用户登录时 Winlogon 调用每个包的 logon 事件处理函数。
- 第 13 行：处理函数名由开发者自定，由注册表登记；同一事件在不同包里可以叫不同名字（如 `WLEventLogon` 或 `HandleLogonEvent`）。
- 第 15 行：不必实现所有事件，只需实现关心的事件；函数原型只有一个参数 `WLX_NOTIFICATION_INFO` 结构（原型页 `event-handler-function-prototype.md` 未归档）。
- 17 行：**Winlogon 忽略事件处理函数的返回值**——处理成败不影响登录流程。
- 19 行：**DLL 必须复制到 `%SystemRoot%\system32`**，并更新注册表。

注释：

- 第 19 行说明落地位置：通知包 DLL 放进 system32（写入需管理员），而不是任意路径。检测时“system32 下存在与被引用 DLL 同名的非微软 DLL”可作为线索，但单凭这一点误报高。
- 因为 Winlogon 忽略返回值和异常，一个写坏的通知包可能不阻断登录，但会导致 Winlogon 进程状态异常——这与“失败后登录仍成功，只在事件日志里留痕”的预期一致（预期推理）。

## 4. 通知事件表与时机（winlogon-notification-events.md:17–26 行）

原文表要点：

| 事件 | 文档描述 | 行号 |
| --- | --- | --- |
| **Lock** | 用户锁定时 | 17 |
| **Logoff** | 用户注销时；**即使注册为异步也同步执行** | 18 |
| **Logon** | 用户登录时；发生在**网络连接恢复之前**，需要网络应改用 StartShell | 19 |
| **Shutdown** | 关机前 | 20 |
| **SmartCardLogonNotify** | 智能卡登录时 | 21 |
| **StartScreenSaver** | 屏保启动；仅信息，不应显示 UI | 22 |
| **StartShell** | 登录后、网络连接建立后、用户 Shell（通常 Explorer）已启动后 | 23 |
| **Startup** | 系统启动或重启时 | 24 |
| **StopScreenSaver** | 屏保停止；仅信息，不应显示 UI | 25 |
| **Unlock** | 解锁或管理员覆盖锁定并注销 | 26 |

注释：

- 事件顺序大致是 Startup →（登录界面）→ Logon → StartShell → StartScreenSaver / StopScreenSaver / Lock / Unlock → Shutdown；**Logon 早于网络连接**，**StartShell 晚于 Explorer 启动**，这两点是判断“目标运行时是否有网络/是否有桌面”的依据。
- 对检测：`StartShell` 时点事件处理函数运行在已登录用户桌面就绪之后，若在该时点拉起进程，它的父进程是 Winlogon，且在 Explorer 之后；与其他登录后自启（Run、Startup 目录）有相近的可见性。
- 整张表是“事件名→时机”的官方定义，但只适用于注册了通知包且通知包被加载的版本（XP/2003）。

## 5. Winlogon 的职责与 Userinit 链（responsibilities-of-winlogon.md:13–31 行）

- 13–15 行：窗口站与桌面保护——LocalSystem 完全访问，交互用户对窗口站只读、对应用桌面完全访问。
- 17–19 行：SAS（Ctrl+Alt+Del）识别，通过 User32 服务器钩子。
- 21–23 行：SAS 分发——遇到 SAS 或 GINA 递交 SAS 时切换状态，切到 Winlogon 桌面并调用 GINA 的 SAS 处理函数。
- 25–27 行：**用户 profile 加载**——登录成功后、shell 激活前把用户 profile 加载到注册表，使 `HKEY_CURRENT_USER` 可用。
- 29–31 行：登录时由 GINA 创建初始用户进程，首选 `CreateProcessAsUser`。

注释：

- 第 27 行给出一句关键的顺序关系：**HKCU 在 Shell 激活之前就绪**。所以 `HKCU\...\Run` 与用户登录脚本/启动目录都发生在 HKCU 可用之后。
- 这是 [msgina-dll-features.md:80–84](../上游原文/MicrosoftDocs-win32/desktop-src/SecAuthN/msgina-dll-features.md) 所述 `Userinit.exe` 的上下文：
  - 第 82 行：Userinit.exe 由 MSGina.dll 在登录用户上下文、应用桌面运行，恢复网络驱动器、建立 profile（字体、颜色等）、运行登录脚本，然后执行 shell 程序；
  - 第 84 行：**Shell 值可含逗号分隔的程序列表**，默认 Windows Explorer，值为空或不存在时也执行 Explorer。
- 意味着持久化的载体可以不止 Explorer：把自定义程序放进 `Winlogon\Shell`（或 `Userinit` 值）会早于或替代 Explorer 运行。`Userinit` 值本身的文档页 `SecAuthN/registry-entries.md` 未归档，本专题对其只做一般性描述，不引具体值名拼写之外的行号。

## 6. Credential Provider 的定位（credential-providers-in-windows.md:12、38、42、53、57、59 行）

原文摘录：

- 第 12 行：`Credential providers are the primary mechanism for user authentication. They currently are the only method for users to prove their identity ...`
- 第 38 行：当 Winlogon 需要收集凭据时……Logon UI 枚举各 CP 的凭据数量，在 UI 中显示磁贴，用户交互后提交认证（该行完整原文见归档文件）。
- 第 42 行：`credential providers are not enforcement mechanisms. They are used to gather and serialize credentials ...` 实际由本地权威与认证包执行认证。
- 第 53 行：一台机器可安装多个 Credential Provider。
- 第 57–59 行：不推荐 wrapping 系统 CP，推荐自建 CP。

注释：

- CP 是**登录界面的一部分**：它运行在 Winlogon/LogonUI 的上下文，加载早于用户登录，后续的用户会话初始化在其之后。任何以“注册一个 CP DLL”为载体的持久化都在最早期生效，且运行在提权上下文。
- 第 42 行把 CP 定位为“收集/序列化凭据”，而不是认证决策者——因此 CP 被替换/伪造时，可见现象是登录界面、磁贴或凭据提交行为变化，而不一定是认证结果变化。
- 归档文档未给出 CP 的注册表路径（常见说法为 `CLSID\{...}` 下的 `InprocServer32` 与 `Credential Provider` 注册，但本归档中没有对应的 CP 注册页），本专题不伪造该路径的行号；如需引用请查 [com/clsid-key-hklm.md](../上游原文/MicrosoftDocs-win32/desktop-src/com/clsid-key-hklm.md) 的 CLSID 注册表结构，并注明“CP 具体注册位置本库未归档”。
- 第 12 行的 “they currently are the only method” 是文档的表述，版本边界以 `ms.date: 2025-07-09` 的归档快照为准。

## 7. 本节小结：Winlogon 位置的触发顺序

```text
开机 → Winlogon 启动（LocalSystem）
  ├─ 读取 Winlogon 键：Shell / Userinit / Notify / GinaDLL / AutoAdminLogon / LegalNotice* …
  ├─ [XP/2003] 加载 GINA 与通知包 DLL（Vista 起忽略）
  ├─ [Vista+] LogonUI 加载 Credential Provider 并枚举磁贴
  ├─ 用户认证成功 → Winlogon 加载用户 profile（HKCU 可用）
  ├─ Userinit.exe（用户上下文、应用桌面）→ 运行时网络驱动器/profile/登录脚本
  └─ 执行 Shell 值程序（默认 Explorer）→ Explorer 读取 Run/RunOnce、启动目录
```

对照 [检测映射.md](../检测映射.md) 的 Winlogon 一节：显式注册的 `Notify`/`GinaDLL` 在 Vista+ 属于“存在但不生效”的盲区，而 `Shell`/`Userinit` 值被修改才是现代 Windows 仍可能生效的载体（`Userinit` 相关文档未归档，标为“来源说明/未归档”）。

## 出处与许可

- 来源：MicrosoftDocs/win32，<https://github.com/MicrosoftDocs/win32>，提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，取得 2026-12-21。
- 原文路径前缀：`上游原文/MicrosoftDocs-win32/desktop-src/SecAuthN/`；上述各文件均按原样保存，未改写。
- 许可：CC BY 4.0，[LICENSE](../上游原文/MicrosoftDocs-win32/LICENSE)；署名 Microsoft Corporation 及仓库贡献者。中文注释为本库补写。
