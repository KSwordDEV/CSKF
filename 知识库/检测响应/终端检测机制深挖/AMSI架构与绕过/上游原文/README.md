# 上游原文：sdk-api、PowerShell、Windows-classic-samples 与公开 AmsiScanBuffer 补丁实现

本目录保存与 AMSI 接口、PowerShell AMSI 调用点和 AmsiScanBuffer 内存补丁直接相关的公开仓库选定文件，未改写、未翻译，保留各上游 `LICENSE`。取得日期 2026-12-21（临时材料此前已下载）。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

库内 [终端检测机制官方文档](../../../终端检测机制官方文档/README.md) 已归档 `MicrosoftDocs/win32` 的 `desktop-src/AMSI` 与 `desktop-src/ETW`（同一提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，2026-12-20 取得，校验清单为 `MicrosoftDocs-win32/SHA256SUMS.txt`），本目录不重复复制，正文直接以相对链接引用；本目录新增的是 `sdk-api` 中逐 API 的参考页（`amsi.h` 函数、接口、枚举）。两者内容不同：win32 门户页是概览与索引，sdk-api 页是每个符号的参数、返回值与备注。

## 来源

| 子目录 | 上游 | 固定提交 | 许可 | 选取文件 |
| --- | --- | --- | --- | --- |
| `sdk-api/` | <https://github.com/MicrosoftDocs/sdk-api> | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0（`LICENSE`），代码样本 MIT（`LICENSE-CODE`） | `LICENSE`、`LICENSE-CODE`，`sdk-api-src/content/amsi/` 全部 25 个 Markdown（`index.md`、`AmsiInitialize`/`AmsiUninitialize`/`AmsiOpenSession`/`AmsiCloseSession`/`AmsiScanBuffer`/`AmsiScanString`/`AmsiNotifyOperation`/`AmsiResultIsMalware`、`IAmsiStream::GetAttribute`/`Read`、`IAntimalware::Scan`/`CloseSession`/`Notify`、`IAntimalwareProvider::Scan`/`CloseSession`/`DisplayName`/`Notify`、`AMSI_RESULT`、`AMSI_ATTRIBUTE` 及各接口说明页） |
| `PowerShell/` | <https://github.com/PowerShell/PowerShell> | `6460b241f9291c850a0df92000b3544191739748` | MIT（`LICENSE.txt`） | `LICENSE.txt`、`src/System.Management.Automation/security/SecuritySupport.cs`（`AmsiUtils` 全部实现）、`src/System.Management.Automation/engine/runtime/CompiledScriptBlock.cs`（`PerformSecurityChecks`）、`src/System.Management.Automation/utils/tracing/PSEtwLog.cs`、`PSEtwLogProvider.cs`（AMSI 状态 ETW 事件）、`test/powershell/Modules/Microsoft.PowerShell.Security/AmsiInterface.Tests.ps1`（EICAR 测试钩子用例） |
| `Windows-classic-samples/` | <https://github.com/microsoft/Windows-classic-samples> | `434f6002bdf9cf9829406c3ff2b33387982d6168` | MIT（`LICENSE`） | `LICENSE`，`Samples/AmsiProvider/` 全部 5 个文件（`AmsiProvider.cpp`、`.def`、`README.md`、`stdafx.h/.cpp`），`Samples/AmsiStream/` 全部 4 个文件（`AmsiStream.cpp`、`README.md`、`stdafx.h/.cpp`） |
| `AmsiScanBufferBypass/` | <https://github.com/rasta-mouse/AmsiScanBufferBypass> | `90ac15b72430a9d3920a1e535aa216da7c8f147c` | GPL-3.0-only（`LICENSE` 为 GPLv3 全文，35149 字节） | `AmsiBypass.cs`（x64/x86 两套字节补丁与 `VirtualProtect` 流程）、`LICENSE`、`README.md` |
| `SharpSploit/` | <https://github.com/cobbr/SharpSploit> | `c16931ddb8cd2335e0bd26feb9aaa35f449d48db` | BSD-3-Clause（`LICENSE`，Copyright 2018 Ryan Cobb） | `Amsi.cs`（`SharpSploit.Evasion.Amsi.PatchAmsiScanBuffer`，与 `AmsiScanBufferBypass` 同一字节补丁的 C# 封装） |

## 许可说明

- `sdk-api/`：MicrosoftDocs 仓库以 `LICENSE`（CC BY 4.0）与 `LICENSE-CODE`（MIT）双许可发布；本库原样保留两份许可文本，引用须署名并附许可链接。
- `PowerShell/`、`Windows-classic-samples/`：MIT，原样保留上游许可与源文件头部版权声明。
- `AmsiScanBufferBypass/`：GPL-3.0-only。本库仅作静态学习归档，保留 GPLv3 全文；该文件不与其他许可代码合并，不构成对 GPL 作品的再授权。`SharpSploit/Amsi.cs` 的注释标明补丁思路 Credit Adam Chester（@_xpn_）与 Daniel Duggan（@RastaMouse），作者为 Ryan Cobb，BSD-3-Clause 原文保留。
- 两个绕过实现是公开的**防御研究/文章配套**代码，归档目的是对照官方接口语义说明“返回值被改写为何等于未检出”，不得在本库运行或据此发起活动。

## 未复制的相关仓库

| 仓库 | 固定提交 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| <https://github.com/S3cur3Th1sSh1t/Amsi-Bypass-Powershell> | `0ea6512afe012ec063c86f50974001e445daa6a8` | 仓库只有 `README.md`、`images/` 与 `.github/FUNDING.yml`，无 `LICENSE` | 仅在来源说明登记，不复制全文 |
| <https://github.com/BC-SECURITY/Empire> | `51d6a6a59c6b596b11acf8d305887c58c89b9a2e` | 仓库许可为 BSD-3-Clause，但 AMSI 相关文件为 `inject-amsiBypass.x64.o`（二进制 BOF）、模块 YAML 与 BOF 源码，未在库内逐文件核对再分发条件 | 仅在来源说明登记路径名，不复制 |
| <https://github.com/PowerShellMafia/PowerSploit> | `d943001a7defb5e0d1657085a77a0e78609be58f` | `ls-tree` 中无文件名含 `amsi` 的文件 | 仅在来源说明登记，与本题无关 |
| <https://github.com/MicrosoftDocs/win32> | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 库内 `终端检测机制官方文档/MicrosoftDocs-win32/` 已归档同一提交的 `desktop-src/AMSI` 与 `desktop-src/ETW` | 不重复复制，正文以相对链接引用；校验见已有 `SHA256SUMS.txt` |

## 排除范围

- `sdk-api/` 只取 `content/amsi/`，不含 `_amsi/` 重定向页、其他 API 与构建文件；页内指向 `/windows/win32/...` 的绝对链接与 `./nf-...` 相对链接在离线归档中可能无法解析，路径以本目录文件为准。
- `PowerShell/` 只取 `SecuritySupport.cs` 与 `CompiledScriptBlock.cs` 的 AMSI 段、两个 ETW 日志文件与一个测试文件；`ExternalScriptInfo.cs`、`CommandDiscovery.cs`、`scriptblock.cs`、`ConsoleHost.cs` 检索不到 `amsi` 关键字，未保存。
- `Windows-classic-samples/` 只取 `Samples/AmsiProvider` 与 `Samples/AmsiStream` 两个目录，未保存 `.sln`/`.vcxproj` 与 `AmsiProvider.def` 以外的工程文件。
- 所有仓库的 `.git`、二进制构建产物、图片均未保存。

## 取得与校验

- 取得方式：`git clone --depth 1 --filter=blob:none --sparse https://github.com/<org>/<repo>`（代理 `http://127.0.0.1:17897`），提交号由 `git rev-parse HEAD` 得到；未携带 Git 历史。
- 校验：本目录下用 Python `hashlib.sha256` 逐文件复验 `SHA256SUMS.txt`，48 个文件全部一致（路径相对本目录）。
- 体量：`SHA256SUMS.txt` 列 48 个上游文件，合计 349,778 字节；含校验清单共 49 个文件、355,641 字节；单文件最大 `PowerShell/src/System.Management.Automation/engine/runtime/CompiledScriptBlock.cs`（104,493 字节），均小于 5 MB。
- 状态：仅静态保存与阅读，未编译 `AmsiProvider`/`AmsiStream` 示例，未运行任何 `AmsiBypass.cs`/`Amsi.cs` 代码。

## 与注释的对应

| 上游文件 | 库内注释 |
| --- | --- |
| `PowerShell/src/System.Management.Automation/security/SecuritySupport.cs` | [拆解注释/PowerShell-AmsiUtils初始化与扫描路径注释.md](../拆解注释/PowerShell-AmsiUtils初始化与扫描路径注释.md) |
| `PowerShell/src/System.Management.Automation/engine/runtime/CompiledScriptBlock.cs`、`utils/tracing/PSEtwLog*.cs` | [拆解注释/PowerShell-CompiledScriptBlock安全校验与ETW注释.md](../拆解注释/PowerShell-CompiledScriptBlock安全校验与ETW注释.md) |
| `Windows-classic-samples/Samples/AmsiProvider/AmsiProvider.cpp` | [拆解注释/Windows-classic-samples-AmsiProvider注释.md](../拆解注释/Windows-classic-samples-AmsiProvider注释.md) |
| `Windows-classic-samples/Samples/AmsiStream/AmsiStream.cpp` | [拆解注释/Windows-classic-samples-AmsiStream注释.md](../拆解注释/Windows-classic-samples-AmsiStream注释.md) |
| `AmsiScanBufferBypass/AmsiBypass.cs`、`SharpSploit/Amsi.cs` | [拆解注释/AmsiScanBuffer补丁实现对照注释.md](../拆解注释/AmsiScanBuffer补丁实现对照注释.md) |

<!-- kb-navigation:start -->

- [AmsiScanBufferBypass/](AmsiScanBufferBypass/README.md)
- [PowerShell/](PowerShell/)
- [SharpSploit/](SharpSploit/)
- [Windows-classic-samples/](Windows-classic-samples/)
- [sdk-api/](sdk-api/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
