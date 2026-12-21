# AMSI 架构与绕过专题的上游来源记录

本说明对应专题 [AMSI架构与绕过](../../../../知识库/红队与对抗/终端检测机制深挖/AMSI架构与绕过/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源及已知缺口。取得日期均为 2026-12-21（临时材料此前已下载）。

## 一、已归档并复制全文/选定文件的来源

| 上游 | 发布者 | 固定提交 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/MicrosoftDocs/sdk-api> | MicrosoftDocs | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | 文档 CC BY 4.0（`LICENSE`），代码样本 MIT（`LICENSE-CODE`），两份原文已保留 | [上游原文/sdk-api](../../../../知识库/红队与对抗/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/) | `LICENSE`、`LICENSE-CODE`，`sdk-api-src/content/amsi/` 全部 25 个 Markdown（8 个函数页、接口与方法页、`AMSI_RESULT`/`AMSI_ATTRIBUTE` 枚举页、`index.md`） |
| <https://github.com/PowerShell/PowerShell> | PowerShell 团队 | `6460b241f9291c850a0df92000b3544191739748` | MIT（`LICENSE.txt`） | [上游原文/PowerShell](../../../../知识库/红队与对抗/终端检测机制深挖/AMSI架构与绕过/上游原文/PowerShell/) | `LICENSE.txt`、`src/System.Management.Automation/security/SecuritySupport.cs`、`.../engine/runtime/CompiledScriptBlock.cs`、`.../utils/tracing/PSEtwLog.cs`、`.../PSEtwLogProvider.cs`、`test/powershell/Modules/Microsoft.PowerShell.Security/AmsiInterface.Tests.ps1`（保持原相对路径） |
| <https://github.com/microsoft/Windows-classic-samples> | Microsoft | `434f6002bdf9cf9829406c3ff2b33387982d6168` | MIT（`LICENSE`） | [上游原文/Windows-classic-samples](../../../../知识库/红队与对抗/终端检测机制深挖/AMSI架构与绕过/上游原文/Windows-classic-samples/) | `LICENSE`，`Samples/AmsiProvider/` 全部 5 个文件，`Samples/AmsiStream/` 全部 4 个文件 |
| <https://github.com/rasta-mouse/AmsiScanBufferBypass> | RastaMouse（Daniel Duggan） | `90ac15b72430a9d3920a1e535aa216da7c8f147c` | GPL-3.0-only（`LICENSE` 为 GPLv3 全文，35,149 字节） | [上游原文/AmsiScanBufferBypass](../../../../知识库/红队与对抗/终端检测机制深挖/AMSI架构与绕过/上游原文/AmsiScanBufferBypass/) | `AmsiBypass.cs`、`LICENSE`、`README.md` |
| <https://github.com/cobbr/SharpSploit> | Ryan Cobb（cobbr） | `c16931ddb8cd2335e0bd26feb9aaa35f449d48db` | BSD-3-Clause（`LICENSE`，Copyright 2018 Ryan Cobb） | [上游原文/SharpSploit](../../../../知识库/红队与对抗/终端检测机制深挖/AMSI架构与绕过/上游原文/SharpSploit/) | `Amsi.cs`、`LICENSE` |

说明：

- `sdk-api` 的双许可是仓库既有结构：文档文本按 CC BY 4.0，代码样本按 MIT；两份许可原文均按原样保存，引用须署名并附许可链接。
- `AmsiScanBufferBypass` 为 GPL-3.0-only，本库原样保留 GPLv3 全文，不与其他许可代码合并，不构成再授权。`SharpSploit/Amsi.cs` 头部注释标明作者 Ryan Cobb、补丁思路 Credit Adam Chester（@_xpn_）与 Daniel Duggan（@RastaMouse），按 BSD-3-Clause 保留版权与许可声明；本库未修改两份源码。
- 两个补丁实现是公开的防御研究配套代码，归档目的仅是对照官方接口语义说明“返回值被改写为何等于未检出”，不作运行。
- 库内 [终端检测机制官方文档](../../../../知识库/红队与对抗/终端检测机制官方文档/README.md) 已归档 `MicrosoftDocs/win32` 的 `desktop-src/AMSI` 与 `desktop-src/ETW`（同一提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，CC BY 4.0，2026-12-20 取得），其校验清单为 `MicrosoftDocs-win32/SHA256SUMS.txt`；本专题**不重复复制**，正文以相对链接引用该目录。两者内容不同：`win32` 门户页是概览与索引，`sdk-api` 页是逐符号的参数、返回值与备注。

## 二、仅登记来源、未复制全文的仓库

| 上游 | 固定提交 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| <https://github.com/S3cur3Th1sSh1t/Amsi-Bypass-Powershell> | `0ea6512afe012ec063c86f50974001e445daa6a8` | 仓库仅有 `README.md`、`images/` 与 `.github/FUNDING.yml`，无 `LICENSE` 文件，许可不明 | 仅登记来源，不复制全文 |
| <https://github.com/BC-SECURITY/Empire> | `51d6a6a59c6b596b11acf8d305887c58c89b9a2e` | 仓库许可为 BSD-3-Clause，但 AMSI 相关为 `inject-amsiBypass.x64.o`（二进制 BOF）、模块 YAML 与 BOF 源码，未在库内逐文件核对再分发条件 | 仅登记路径名，不复制 |
| <https://github.com/PowerShellMafia/PowerSploit> | `d943001a7defb5e0d1657085a77a0e78609be58f` | 仓库 `ls-tree` 中无文件名含 `amsi` 的文件 | 仅登记，与本题无直接文件 |
| <https://github.com/dotnet/runtime> | 未下载（未取固定提交） | 本轮未克隆；.NET 程序集加载路径的 AMSI 调用点在正文中标注为“未用源码核验” | 仅在正文作为阅读方向提及 |
| <https://github.com/MicrosoftDocs/win32> | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 库内官方文档目录已归档同一提交 | 不重复复制，链接已有目录与校验清单 |

## 三、取得方式与校验

- GitHub 仓库使用 `git clone --depth 1 --filter=blob:none --sparse https://github.com/<owner>/<repo>`（代理 `http://127.0.0.1:17897`）取得工作副本，提交号由 `git rev-parse HEAD` 记录，未携带上游历史；随后按选定路径复制到专题 `上游原文/`。取得日期 2026-12-21。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 48 个上游文件的 SHA-256（路径相对 `上游原文/`），在 `上游原文/` 目录用 Python `hashlib.sha256` 复验全部一致（0 不一致）。
- 体量：48 个上游文件合计 349,778 字节，单文件最大 `PowerShell/src/System.Management.Automation/engine/runtime/CompiledScriptBlock.cs`（104,493 字节）；含校验清单共 49 个文件、355,641 字节，均小于 5 MB。
- 临时克隆目录 `work/redteam/a1-amsi/tmp` 在交付前删除，结果见 `work/redteam/a1-amsi/handoff.md`。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析与 SHA-256 校验。没有编译或运行 `AmsiProvider`/`AmsiStream` 示例，没有 `regsvr32` 注册提供程序，没有运行 `AmsiBypass.cs`、`SharpSploit/Amsi.cs` 或任何绕过/补丁脚本，没有在实机验证任何检测规则；`检测映射.md` 中的观测点、判据与验证步骤是依据公开文档与源码推理的设计，不是实测结果。

## 五、已知缺口

- Windows Script Host（VBScript/JScript）、Office VBA、.NET CLR 的 AMSI 调用点没有对应源码归档（Windows 组件闭源，`dotnet/runtime` 未下载），正文仅依据官方门户与 `how-amsi-helps.md` 的文字描述，具体调用函数、参数与触发条件未核验。
- PowerShell 5.1 与 7.x 的 AMSI 实现差异未逐行比对；本专题引用的是 7.x 源码，`AMSI_RESULT` 区间处理、`AmsiNotifyOperation` 兼容等结论仅对归档提交成立。
- PowerShell AMSI 状态 ETW 事件的事件号、字段名与通道可用性未在目标环境验证（源码只见 `PSEventId.Amsi_Init`、`PSChannel.Analytic`、`PSTask.Amsi`）；Defender 1116/1117 的 AMSI 来源字段取值、Sysmon 7/10/25 对补丁行为的实际覆盖未实测。
- 补丁的失败条件（CFG/CIG/ACG、`RtlSetProtectedPolicy`、EDR 保护页）与“不经过 AMSI 的加载器”路径未做实验验证。
- `PatchlessAMSI` 类托管状态篡改、提供程序替换、硬件断点等公开思路未归档代码，仅在正文与检测映射中作机理分类与盲区说明；如需归档须另行核对各自许可。
- 库内 `终端检测机制深挖/README.md` 未改，未给本专题添加入口链接。
