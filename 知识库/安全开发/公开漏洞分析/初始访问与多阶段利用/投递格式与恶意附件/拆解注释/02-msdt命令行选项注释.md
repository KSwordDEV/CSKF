# 拆解注释：`msdt` 命令行选项与诊断包机制

范围：MicrosoftDocs/windowsserverdocs 提交 `2bba87e96cb3fca7eecb177c4a75686160c4742d` 的 [msdt.md](../上游原文/microsoft-windowsserverdocs/WindowsServerDocs/administration/windows-commands/msdt.md)（55 行）。引用片段保留原行号；注释为本人补写。未运行 `msdt`。

## A. 文档定位与弃用状态（L2-L15）

```yaml
2  title: msdt
3  description: Reference article for the msdt command, which invokes a troubleshooting pack at the command line or as part of an automated script, and enables additional options without user input.
7  ms.date: 01/31/2023
```

```markdown
10  # msdt
14  > [!Note] 
15  > The Microsoft Support Diagnostic Tool (MSDT) is deprecated. For more information, see [Deprecated Windows features](/windows/whats-new/deprecated-features).
```

- 文档把 `msdt` 定位为“在命令行或自动化脚本中调用 troubleshooting pack（诊断包）并启用额外选项”的入口（L3、L12）。这是合法管理接口的说明，不是漏洞公告。
- L15 直接写明 MSDT 已弃用，并链接 Windows deprecated features 页。文档更新日期 2023-01-31；参考页符合同期微软对 MSDT 的弃用方向。
- 本专题提到 MSDT 攻击面时以公开漏洞公告与 ATT&CK 技术对象为来源；本节只证明合法命令行接口存在，以及它支持自动化/无人值守参数。

## B. 语法线（L17-L21）

```text
17  ## Syntax
20  msdt </id <name> | /path <name> | /cab < name>> <</parameter> [options] … <parameter> [options]>>
```

- 语法由“包选择器三选一”（`/id`、`/path`、`/cab`）加可选 `/parameter [options]` 序列组成。语法写作“三选一”，与 L28 的互斥说明一致（`/path` 不能和 `/id`、`/dci`、`/cab` 并用）。
- “`/parameter [options]`”可以重复，说明诊断包可接受多个交互参数；这是 L27-L36 参数表的入口。

## C. 包选择与应答参数（L27-L34）

| 行 | 原文关键内容 | 注释 |
|---|---|---|
| L27 | `/id <packagename>`：选择要运行的诊断包，附 Available Troubleshooting packs 链接 | 用包名调用注册/内置包。合法用途与检测背景：Windows 故障诊断常以 `msdt.exe /id` 起进程。 |
| L28 | `/path <directory|.diagpkg file|.diagcfg file>`：诊断包的完整路径；目录须含诊断包；不能与 `/id`、`/dci`、`/cab` 并用 | 可指向本地目录、`.diagpkg` 或 `.diagcfg` 文件，意味着外部诊断包可被加载。这是合法功能，也是必须校验诊断包来源的原因。 |
| L29 | `/dci <passkey>`：预填 passkey；仅当支持提供方已给 passkey 时使用 | 支持场景的配对/预填充字段。 |
| L30 | `/dt <directory>`：在指定目录显示故障排除历史；结果存于 `%LOCALAPPDATA%\Diagnostics` 或 `%LOCALAPPDATA%\ElevatedDiagnostics` | 诊断历史落盘位置，可用作主机取证/日志采集位置。 |
| L31 | `/af <answerfile>`：指定 XML 格式应答文件，含一个或多个诊断交互的回答 | “应答文件”把用户交互预置为数据。合法自动化使用 `/af`；漏洞/攻击分析中答案文件被用于把建议动作指向攻击者控制的内容；具体漏洞语义见公开公告，而非本页。 |
| L32 | `/modal <ownerHWND>`：使诊断包对十进制父窗口 HWND 模态；通常由应用启动 | 由调用者提供窗口句柄，说明 msdt 常由其他程序拉起。 |
| L33 | `/moreoptions <true|false>`：启用或关闭最后的“是否查看更多选项”屏幕 | 无人值守/自动化控制选项，减少交互。 |
| L34 | `/param <parameters>`：在命令行指定一组交互应答，类似 answer file；“isn't typically used within the context of troubleshooting packs created with TSP Designer” | 把应答作为命令行参数传入。检测上 `/param` 与 `/af` 都表示调用者主动提供交互数据；仅凭出现即判恶意会误伤自动化排障，需结合父进程、包与参数内容。 |

对应原文摘录（L27、L28、L31、L34）：

```markdown
27  | /id `<packagename>` | Specifies which diagnostic package to run. For a list of available packages, see [Available Troubleshooting packs](...). |
28  | /path `<directory|.diagpkg file|.diagcfg file>` | Specifies the full path to a diagnostic package. If you specify a directory, the directory must contain a diagnostic package. You cannot use the **/path** parameter in conjunction with the** /id**, **/dci**, or **/cab** parameters. |
31  | /af `<answerfile>` | Specifies an answer file in XML format that contains responses to one or more diagnostic interactions. |
34  | /param `<parameters>` | Specifies a set of interaction responses at the command line, similar to an answer file. This parameter isn't typically used within the context of troubleshooting packs created with TSP Designer. For more information about developing custom parameters, see [Windows Troubleshooting Platform](...). |
```

- 三条关键事实：① 诊断包可由文件路径指定（L28）；② 交互应答可从 XML 文件（L31）或命令行（L34）预置；③ `/dci`、`/path` 与 `/cab` 存在互斥规则（L28）。
- 检测含义：监控进程命令行时，`msdt.exe` 携带 `/id`、`/af`、`/param`、`/path`、`/cab` 时属于高上下文事件。Sigma 社区规则（仅登记 URL）中有一条按 `msdt.exe` 与 `IT_BrowseForFile=` 或 ` PCWDiagnostic`+`-af` 匹配的规则方向，说明这些字段在公开检测研究中被当作可疑 PowerShell/应答参数特征。

## D. 其余开关与返回码（L35-L47）

```markdown
35  | /advanced | Expands the advanced link on the Welcome page by default when the troubleshooting pack is started. |
36  | /custom | Prompts the user to confirm each possible resolution before it's applied. |
```

- L35-L36：`/advanced`、`/custom` 改变界面交互方式（展开高级链接、逐项确认修复）。`/custom` 只影响“每个修复应用前确认”，不等于限制诊断包读取数据；检测时不能把有无 `/custom` 当作安全性依据。
- L38-L47 返回码：`-1` 中断；`0` 已修复（至少一个根因修复且无未修复根因）；`1` 存在但未修复（即使另一个根因已修复也返回 1）；`2` 未发现根因。
- 返回码语义来自 L44-L47 原文表格。对自动排障的编排脚本，返回码不是“命令是否成功”的通用约定，需按上表解释；对攻击检测，返回码只说明诊断任务结果，不能用于判断命令来源是否可信。

## E. 与投递/利用分析的关系（注释总结）

- `msdt.md` 记录了 `msdt.exe` 可以：由脚本/自动化调用（L12）、加载路径指定的诊断包（L28）、用 `/af` 或 `/param` 预置交互应答（L31、L34）、以 `/modal` 挂在父窗口下（L32）。这些合法能力合起来说明“从调用方把外部数据送入诊断工具”的接口不是异常现象。
- 公开漏洞公告（NVD 页面，仅登记 URL）把 MSDT 被应用通过 URL 协议调用时的远程代码执行归为 CVE-2022-30190：描述原文为 “A remote code execution vulnerability exists when MSDT is called using the URL protocol from a calling application such as Word. An attacker who successfully exploits this vulnerability can run arbitrary code with the privileges of the calling application”。该公告描述的是漏洞触发条件与影响，不是 `msdt.md` 的内容；本归档未在本机复现。
- 微软在漏洞公告中给出的临时缓解与后续修复细节以公告页面为准；社区研究对 `ms-msdt` 协议处理器的分析只登记 URL，未复制正文。检测应覆盖从调用应用（如脚本宿主/文档宿主）到 `msdt.exe` 的可疑父子关系、带 `/af`/`/param` 与特殊包名的命令行，以及 `msdt` 之后派生的可疑子进程。

## 出处与许可

- 上游原文：MicrosoftDocs/windowsserverdocs，提交 `2bba87e96cb3fca7eecb177c4a75686160c4742d`，`WindowsServerDocs/administration/windows-commands/msdt.md`。文档许可 CC BY 4.0（`LICENSE`），代码许可 MIT（`LICENSE-CODE`）。取得日期 2026-12-20（UTC）。
- 提及的外部公告/研究页面（NVD CVE-2022-30190 等）仅登记 URL，见 [来源说明](../../../../../参考资料/来源说明/红队与对抗/投递格式与恶意附件.md)。
