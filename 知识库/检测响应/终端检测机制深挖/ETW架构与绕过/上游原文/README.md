# 上游原文（ETW架构与绕过）

本目录保存专题【A2 ETW 架构与遥测绕过】静态阅读所用的上游原文摘录。全部文件按原仓库目录结构复制（未改写正文），保留各仓库原有 LICENSE 文件；完整性与条数见 [SHA256SUMS.txt](SHA256SUMS.txt)（52 条，961,100 字节）。取得日期：2026-12-21。

## 1. 已归档来源

| 上游 | 发布者 | 固定提交 | 许可 | 归档子目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| https://github.com/microsoft/krabsetw | Microsoft | `d71d74e12ae7df09f6353e664bade9328fe09031` | MIT（`krabsetw/LICENSE`） | [krabsetw/](krabsetw/) | `LICENSE`、`README.md`、`docs/EtwPrimer.md`、`krabs/krabs/{etw,trace,provider,tdh_helpers,parser}.hpp` |
| https://github.com/mandiant/SilkETW | Mandiant | `093f57201525343d4ebd3d9be33f4c6a1a425ed5` | Apache-2.0（`SilkETW/LICENSE.txt`，另附 `LICENSE-3RD-PARTY.txt`） | [SilkETW/](SilkETW/) | `LICENSE.txt`、`LICENSE-3RD-PARTY.txt`、`README.md`、`SilkETW/ETWCollector.cs`、`SilkETW/Program.cs`、`SilkService/ETWCollector.cs` |
| https://github.com/zodiacon/EtwExplorer | Pavel Yosifovich (zodiacon) | `1f046cc0b9ec082804ada9b033e31b680302a980` | MIT（`EtwExplorer/LICENSE`） | [EtwExplorer/](EtwExplorer/) | `LICENSE`、`README.md`、`EtwManifestParsing/ManifestParser.cs` |
| https://github.com/MicrosoftDocs/sdk-api | Microsoft Docs | `656e9656bfaef34dd29cd7ee9e1146aec17e924c` | CC BY 4.0（`sdk-api/LICENSE`）+ MIT（`sdk-api/LICENSE-CODE`） | [sdk-api/](sdk-api/) | `evntprov` 文档 10 篇（EventRegister / EventUnregister / EventWrite / EventWriteEx / EventWriteTransfer / EventEnabled / EventProviderEnabled / PENABLECALLBACK / EVENT_DESCRIPTOR / EVENT_DATA_DESCRIPTOR）、`evntrace` 2 篇（EVENT_TRACE_PROPERTIES、TraceSetInformation） |
| https://github.com/MicrosoftDocs/win32 | Microsoft Docs | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC BY 4.0（`win32/LICENSE`）+ MIT（`win32/LICENSE-CODE`） | [win32/](win32/) | `desktop-src/ETW` 下 10 篇：writing-manifest-based-events、writing-related-events-in-a-manifest-base-provider、event-metadata-overview、provider-traits、retrieving-event-data-using-tdh、logging-mode-constants、nt-kernel-logger-constants、configuring-and-starting-an-autologger-session、system-providers、what-s-new-in-event-tracing |
| https://github.com/dotnet/runtime | .NET Foundation | `7cddb53fbc7fcc6c79a6b52c6b79566323ef1eee` | MIT（`dotnet-runtime/LICENSE.TXT`） | [dotnet-runtime/](dotnet-runtime/) | `src/coreclr/vm/eventtrace.cpp`、`src/libraries/System.Private.CoreLib/src/System/Diagnostics/Tracing/{EventSource.cs,EventPipe.cs,NativeRuntimeEventSource.cs,RuntimeEventSource.cs,TraceLogging/TraceLoggingEventSource.cs}`、`src/native/eventpipe/README.md`、`docs/design/features/host-tracing.md` |

## 2. 仅登记、未复制正文的来源（许可不明）

| 上游 | 固定提交 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| https://github.com/pathtofile/SealighterTI | `5851de2ee800073819d8b08ab4bb428f7feca580` | 仓库根目录无 LICENSE 文件，许可不明 | 仅在 [机制与源码拆解.md](../机制与源码拆解.md) 与来源说明中登记 URL/提交/README 要点，不复制源码 |
| https://github.com/repnz/etw-providers-docs | `d5f68e8acda5da154ab44e405b610dd8c2ba1164` | 仓库根目录无 LICENSE 文件，许可不明 | 仅登记来源，不复制正文 |

## 3. 已归档在库内其他目录、本专题复用的文档（不重复复制）

| 内容 | 位置 | 说明 |
| --- | --- | --- |
| win32 `about-event-tracing.md`、`configuring-and-starting-an-event-tracing-session.md`、`consuming-events.md`、`event-tracing-sessions.md`、`enumerating-providers.md`、`event-tracing-samples.md`、`event-tracing-tools.md` | [终端检测机制官方文档/MicrosoftDocs-win32](../../../终端检测机制官方文档/README.md) | 同一提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，该目录下有独立 `SHA256SUMS.txt`；本专题直接相对链接，不重复复制 |
| sdk-api `evntrace` 6 篇（StartTraceW / OpenTraceW / ProcessTrace / CloseTrace / ControlTraceW / EnableTraceEx2）与 EtwTiViewer（MIT） | [内核回调与驱动检测/上游原文](../../内核回调与驱动检测/上游原文/README.md) | 同属 ETW 家族，由兄弟专题归档并附校验清单，本专题复用链接 |
| EtwExplorer、krabsetw、SilkETW 的其余文件 | 对应上游仓库 | 未选入本专题范围，见各上游 README |

## 4. 与专题注释的对应

| 上游原文（相对本目录） | 对应拆解注释 |
| --- | --- |
| `SilkETW/SilkETW/ETWCollector.cs`、`SilkETW/SilkETW/Program.cs` | [拆解注释/01-SilkETW-用户态ETW采集器与命令行.md](../拆解注释/01-SilkETW-用户态ETW采集器与命令行.md) |
| `krabsetw/krabs/krabs/etw.hpp`、`provider.hpp` | [拆解注释/02-krabsetw-会话封装与Provider启用.md](../拆解注释/02-krabsetw-会话封装与Provider启用.md) |
| `krabsetw/krabs/krabs/trace.hpp`、`parser.hpp`、`tdh_helpers.hpp` | [拆解注释/03-krabsetw-事件解码与Schema缓存.md](../拆解注释/03-krabsetw-事件解码与Schema缓存.md) |
| `EtwExplorer/EtwManifestParsing/ManifestParser.cs` | [拆解注释/04-EtwExplorer-清单解析与WMI回退.md](../拆解注释/04-EtwExplorer-清单解析与WMI回退.md) |
| `dotnet-runtime/.../EventSource.cs`、`src/coreclr/vm/eventtrace.cpp`、`EventPipe.cs`、`NativeRuntimeEventSource.cs` | [拆解注释/05-dotnet-EventSource与运行时ETW发射.md](../拆解注释/05-dotnet-EventSource与运行时ETW发射.md) |
| `sdk-api/.../nf-evntprov-eventwrite.md`、`nf-evntprov-eventregister.md`、`nf-evntprov-eventwriteex.md` | 逐段引用于 [机制与源码拆解.md](../机制与源码拆解.md) |
| `win32/desktop-src/ETW/what-s-new-in-event-tracing.md`、`provider-traits.md` 等 | 逐段引用于 [机制与源码拆解.md](../机制与源码拆解.md) |

## 5. 取得方式与校验

- 克隆：`git clone --depth 1 --filter=blob:none --sparse`（代理 http://127.0.0.1:17897），sparse-checkout 只检出上表选定路径；提交以 `git rev-parse HEAD` 固定记录。
- 校验：`SHA256SUMS.txt` 中路径相对本目录（`<仓库名>/<仓库内相对路径>`），格式为 `sha256  path`。用 Python `hashlib.sha256` 逐条复验：52/52 一致，0 失败，合计 961,100 字节。
- 本目录内任何文件均未在 Windows 上编译、运行或执行；仅作静态阅读材料。

<!-- kb-navigation:start -->

- [EtwExplorer/](EtwExplorer/README.md)
- [SilkETW/](SilkETW/README.md)
- [dotnet-runtime/](dotnet-runtime/)
- [krabsetw/](krabsetw/README.md)
- [sdk-api/](sdk-api/)
- [win32/](win32/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
