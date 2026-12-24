# 上游原文说明

本目录保存 B1 专题「无文件执行与脚本引擎」静态分析所依据的公开上游文件。取得日期统一记为 **2026-12-20**。只复制与 PowerShell AMSI/脚本块、WSH、MSHTA 及 AMSI 接口直接相关的文本与源码；不包含二进制、构建产物、`.git` 或单文件大于 5 MB 的文件。所有文件均按各仓库固定提交取得，未修改内容；随附对应 LICENSE 文本。

## 1. 来源清单

### 1.1 PowerShell/PowerShell

- 地址：https://github.com/PowerShell/PowerShell
- 固定提交：`6460b241f9291c850a0df92000b3544191739748`
- 许可：MIT，见 `PowerShell-PowerShell/LICENSE.txt`
- 选取范围（5 个文件）：
  - `src/System.Management.Automation/security/SecuritySupport.cs`：`AmsiUtils` 的初始化、扫描、通知、会话清理与 `AmsiNativeMethods` 声明；
  - `src/System.Management.Automation/engine/runtime/CompiledScriptBlock.cs`：`ReallyCompile` → `PerformSecurityChecks` 的 AMSI 调用与日志路径、可疑内容检查；
  - `src/System.Management.Automation/engine/hostifaces/Pipeline.cs`：Pipeline 构造末尾 `AmsiUtils.CloseSession()`；
  - `src/System.Management.Automation/engine/InitialSessionState.cs`：启动时 AMSI 预热；
  - `test/powershell/Modules/Microsoft.PowerShell.Security/AmsiInterface.Tests.ps1`：官方 AMSI 接口测试（仅静态阅读，未运行）。
- 排除范围：`MiscOps.cs`（165 KB，成员调用日志实现，正文只引固定提交行号）、`Binders.cs`（约 394 KB）、`Compiler.cs` 等大型文件未复制；其它引擎、测试、构建脚本未复制。

### 1.2 MicrosoftDocs/PowerShell-Docs

- 地址：https://github.com/MicrosoftDocs/PowerShell-Docs
- 固定提交：`7fc681d1cd5cfb1a3129621e5be5d53fcee80f66`
- 许可：文档 CC-BY-4.0，见 `MicrosoftDocs-PowerShell-Docs/LICENSE.md`（仓库中的脚本/代码示例另按 MIT，本目录未复制脚本）
- 选取范围（7 个文件）：
  - `reference/docs-conceptual/security/security-features.md`：PowerShell 安全特性，含 AMSI 支持与日志事件说明；
  - `reference/5.1/Microsoft.PowerShell.Core/About/about_PowerShell_exe.md`：Windows PowerShell 命令行参数；
  - `reference/5.1/Microsoft.PowerShell.Core/About/about_Execution_Policies.md`：执行策略语义、作用域；
  - `reference/5.1/Microsoft.PowerShell.Core/About/about_Group_Policy_Settings.md`：脚本块日志与调用日志策略；
  - `reference/5.1/Microsoft.PowerShell.Core/About/about_Script_Blocks.md`：ScriptBlock 概念；
  - `reference/5.1/Microsoft.PowerShell.Core/About/about_Windows_PowerShell_5.1.md`：版本差异；
  - `reference/7.4/Microsoft.PowerShell.Core/About/about_Pwsh.md`：PowerShell 7.4 `pwsh` 参数。
- 排除范围：其它版本目录、cmdlet 文档、示例脚本与图片。

### 1.3 MicrosoftDocs/windowsserverdocs

- 地址：https://github.com/MicrosoftDocs/windowsserverdocs
- 固定提交：`2bba87e96cb3fca7eecb177c4a75686160c4742d`
- 许可：文档 CC-BY-4.0（`LICENSE`）；代码示例 MIT（`LICENSE-CODE`）
- 选取范围（3 个文件，位于 `WindowsServerDocs/administration/windows-commands/`）：
  - `wscript.md`：WSH 语法、参数、VBScript 在 Server 2025/2028 Preview 的可用性说明；
  - `cscript.md`：cscript 语法与参数（含 `/u`）；
  - `powershell.md`：`PowerShell.exe` 启动说明。
- 排除范围：其余 windows-commands 文档、图片与脚本。

### 1.4 MicrosoftDocs/sdk-api

- 地址：https://github.com/MicrosoftDocs/sdk-api
- 固定提交：`656e9656bfaef34dd29cd7ee9e1146aec17e924c`
- 许可：文档 CC-BY-4.0（`LICENSE`）；代码示例 MIT（`LICENSE-CODE`）
- 选取范围（15 个文件，位于 `sdk-api-src/content/amsi/`）：`index.md`、`ne-amsi-amsi_result.md`、`ne-amsi-amsi_attribute.md`、`nf-amsi-amsiinitialize.md`、`nf-amsi-amsiopensession.md`、`nf-amsi-amsiscanbuffer.md`、`nf-amsi-amsiscanstring.md`、`nf-amsi-amsinotifyoperation.md`、`nf-amsi-iantimalwareprovider-scan.md`、`nf-amsi-iantimalware2-notify.md`、`nf-amsi-iantimalwareprovider2-notify.md`、`nf-amsi-iamsistream-read.md`、`nf-amsi-iamsistream-getattribute.md`、`nn-amsi-iantimalwareprovider.md`、`nn-amsi-iantimalwareprovider2.md`。
- 排除范围：sdk-api 其它命名空间与 win32 API 文档；库内已有 `知识库/检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/` 的旧版门户文档，不重复复制。

## 2. 未复制正文的库内既有来源

- `知识库/参考资料/引用原文/开源红队工具手册/lolbas/`：GPL-3.0，含 `yml/OSBinaries/Mshta.yml`、`Regsvr32.yml` 等，本专题只用相对链接引用并做行号对照。
- `知识库/参考资料/引用原文/开源红队工具手册/GTFOBins/`：GPL-3.0，含 `_gtfobins/bash`、`python`、`perl`、`awk` 等，只链接引用。
- `知识库/检测响应/终端检测机制官方文档/MicrosoftDocs-win32/desktop-src/AMSI/`：AMSI 门户与概览文档，库内已有，只链接。

## 3. 文件校验

本目录的 `SHA256SUMS.txt` 覆盖除它自身外的 36 个归档文件（格式为 `sha256sum` 标准输出：64 位十六进制摘要、两个空格、相对路径）。验证方式：

```bash
cd 知识库/检测响应/内存与执行环境/无文件执行与脚本引擎/上游原文
sha256sum -c SHA256SUMS.txt
```

全部 36 项应输出 `OK`。重新取得或补充文件后需重新生成该清单并再次运行上述命令；不要手工编辑摘要。

## 4. 取得方式与边界

- 通过 git 在固定提交上读取路径内容（`git show <commit>:<path>`）后写入本目录；各来源目录下保留了对应 `LICENSE`/`LICENSE.txt`/`LICENSE.md`/`LICENSE-CODE` 原件。
- 只做静态阅读与源码分析，没有编译、运行、加载或执行任何上游脚本、测试与二进制；未保存凭据、个人数据或真实攻击地址。

<!-- kb-navigation:start -->

- [MicrosoftDocs-PowerShell-Docs/](MicrosoftDocs-PowerShell-Docs/)
- [MicrosoftDocs-sdk-api/](MicrosoftDocs-sdk-api/)
- [MicrosoftDocs-windowsserverdocs/](MicrosoftDocs-windowsserverdocs/)
- [PowerShell-PowerShell/](PowerShell-PowerShell/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
