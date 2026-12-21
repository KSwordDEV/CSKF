# 来源说明：ETW 架构与遥测绕过

对应专题：[知识库/红队与对抗/终端检测机制深挖/ETW架构与绕过/README.md](../../../../知识库/红队与对抗/终端检测机制深挖/ETW架构与绕过/README.md)（【A2 ETW 架构与遥测绕过】）。取得日期：2026-12-21。本说明只登记来源、提交与许可，不含实测结论。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| https://github.com/microsoft/krabsetw | Microsoft | `d71d74e12ae7df09f6353e664bade9328fe09031` | MIT（`LICENSE`） | [上游原文/krabsetw](../../../../知识库/红队与对抗/终端检测机制深挖/ETW架构与绕过/上游原文/krabsetw/LICENSE) | `LICENSE`、`README.md`、`docs/EtwPrimer.md`、`krabs/krabs/{etw,trace,provider,tdh_helpers,parser}.hpp` |
| https://github.com/mandiant/SilkETW | Mandiant | `093f57201525343d4ebd3d9be33f4c6a1a425ed5` | Apache-2.0（`LICENSE.txt`，另附 `LICENSE-3RD-PARTY.txt`） | [上游原文/SilkETW](../../../../知识库/红队与对抗/终端检测机制深挖/ETW架构与绕过/上游原文/SilkETW/LICENSE.txt) | `LICENSE.txt`、`LICENSE-3RD-PARTY.txt`、`README.md`、`SilkETW/ETWCollector.cs`、`SilkETW/Program.cs`、`SilkService/ETWCollector.cs` |
| https://github.com/zodiacon/EtwExplorer | Pavel Yosifovich (zodiacon) | `1f046cc0b9ec082804ada9b033e31b680302a980` | MIT（`LICENSE`） | [上游原文/EtwExplorer](../../../../知识库/红队与对抗/终端检测机制深挖/ETW架构与绕过/上游原文/EtwExplorer/LICENSE) | `LICENSE`、`README.md`、`EtwManifestParsing/ManifestParser.cs` |
| https://github.com/MicrosoftDocs/sdk-api | Microsoft Docs | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | CC BY 4.0（`LICENSE`）+ MIT（`LICENSE-CODE`） | [上游原文/sdk-api](../../../../知识库/红队与对抗/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/LICENSE) | `evntprov` 10 篇、`evntrace` 2 篇（见专题 `上游原文/README.md`） |
| https://github.com/MicrosoftDocs/win32 | Microsoft Docs | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC BY 4.0（`LICENSE`）+ MIT（`LICENSE-CODE`） | [上游原文/win32](../../../../知识库/红队与对抗/终端检测机制深挖/ETW架构与绕过/上游原文/win32/LICENSE) | `desktop-src/ETW` 下 10 篇（清单见专题 `上游原文/README.md`） |
| https://github.com/dotnet/runtime | .NET Foundation | `7cddb53fbc7fcc6c79a6b52c6b79566323ef1eee` | MIT（`LICENSE.TXT`） | [上游原文/dotnet-runtime](../../../../知识库/红队与对抗/终端检测机制深挖/ETW架构与绕过/上游原文/dotnet-runtime/LICENSE.TXT) | `src/coreclr/vm/eventtrace.cpp`、`EventSource.cs`、`EventPipe.cs`、`NativeRuntimeEventSource.cs`、`RuntimeEventSource.cs`、`TraceLogging/TraceLoggingEventSource.cs`、`src/native/eventpipe/README.md`、`docs/design/features/host-tracing.md` |

说明：上表 6 个仓库均按原目录结构复制、未改写正文，保留各自 LICENSE；逐文件校验见专题 `上游原文/SHA256SUMS.txt`。

## 二、仅登记来源、未复制正文的来源

| 上游 | 提交 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| https://github.com/pathtofile/SealighterTI | `5851de2ee800073819d8b08ab4bb428f7feca580` | 仓库根目录无 LICENSE 文件，许可不明 | 仅在专题机制文与 `上游原文/README.md` 登记 URL/提交与 README 要点（ETW-TI 订阅需 PPL、PPLDump 绕过在 Win10 21H2 Build 19044.1826+ 已修），不复制源码 |
| https://github.com/repnz/etw-providers-docs | `d5f68e8acda5da154ab44e405b610dd8c2ba1164` | 仓库根目录无 LICENSE 文件，许可不明 | 仅登记来源，不复制正文 |

另：库内两处已存在的 ETW 相关归档由本专题直接相对链接、未重复复制——
[终端检测机制官方文档/MicrosoftDocs-win32](../../../../知识库/红队与对抗/终端检测机制官方文档/README.md)（同提交 `bc82a65f…`，7 篇 ETW 文档，有独立 `SHA256SUMS.txt`）与
[内核回调与驱动检测/上游原文](../../../../知识库/红队与对抗/终端检测机制深挖/内核回调与驱动检测/上游原文/README.md)（sdk-api `evntrace` 6 篇 + EtwTiViewer，MIT，附校验清单）。

## 三、取得方式与校验

- 克隆：`git clone --depth 1 --filter=blob:none --sparse`（代理 `http://127.0.0.1:17897`），sparse-checkout 只检出选定路径；提交通过 `git rev-parse HEAD` 记录（见上表）。
- 校验清单：专题 `上游原文/SHA256SUMS.txt`，路径相对专题 `上游原文/` 目录（`<仓库目录>/<仓库内相对路径>`），格式 `sha256  path`，共 **52 条，961,100 字节**。
- 复验：用 Python `hashlib.sha256` 逐条比对，**52/52 一致，0 失败**（含 6 个仓库的 LICENSE 文件）。
- 上游原文目录说明：[上游原文/README.md](../../../../知识库/红队与对抗/终端检测机制深挖/ETW架构与绕过/上游原文/README.md)。

## 四、未执行声明

本专题为静态学习归档：**未在 Windows 上编译、运行、加载或测试任何上游代码/组件，未执行任何载荷、绕过脚本或攻击命令，未做任何 git 提交操作**。文中对 `ntdll!EtwEventWrite` 内部符号与调用分层的描述标注为“公开逆向共识”，本库未自行反汇编验证。

## 五、已知缺口

1. `SealighterTI`、`etw-providers-docs` 因许可不明未复制，仅有来源登记与要点转述。
2. ETW-TI 的 PPL 订阅机制、PPLDump 绕过细节仅据公开 README 记载，未取得可归档的联签驱动/内核源码。
3. `Microsoft-Windows-Threat-Intelligence` 的 manifest 未归档（需从目标系统提取），事件 ID/字段以系统为准。
4. NativeAOT 的 `PalEtwEventWrite` 实现、x86/WOW64 的 `EtwEventWrite` 布局未在目标版本上核对；调用链属于社区逆向共识。
5. 所有观测点、事件 ID、GUID、常量未在目标 Windows 版本上实测；Sigma/YARA/Suricata 仅给出方向，未落盘为完整规则。
6. 未在库内找到可归档的 ETW manifest 生成工具（mc.exe 等）源码与官方 ETW-TI 文档。
