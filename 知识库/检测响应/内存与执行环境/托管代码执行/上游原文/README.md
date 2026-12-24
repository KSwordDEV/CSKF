# 上游原文：.NET 托管代码执行与 CLR Hosting

本目录保存与“反射加载与托管代码执行”直接相关的三个公开来源的选定文件，未改写、未翻译，保留上游许可文件。取得日期 2026-12-20。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源

| 子目录 | 上游 | 固定提交 | 许可 | 选取文件与上游路径 |
| --- | --- | --- | --- | --- |
| `dotnet-runtime/` | <https://github.com/dotnet/runtime> | `e5b08ac13dd7eb3331d60c3d603547980f4ab67d` | MIT（`LICENSE.TXT`，.NET Foundation and Contributors） | `Assembly.cs`（`src/libraries/System.Private.CoreLib/src/System/Reflection/Assembly.cs`，`Assembly.Load(byte[])` 与 `LoadFile`）；`AssemblyLoadContext.cs`（`src/libraries/System.Private.CoreLib/src/System/Runtime/Loader/AssemblyLoadContext.cs`）；`AssemblyLoadContext.CoreCLR.cs`（`src/coreclr/System.Private.CoreLib/src/System/Runtime/Loader/AssemblyLoadContext.CoreCLR.cs`，QCall 声明）；`hostfxr.h`、`coreclr_delegates.h`（`src/native/corehost/`，现代 native hosting 接口）；`mscoree.idl`、`corhost.h`、`corhost.cpp`（`src/coreclr/inc/`、`src/coreclr/vm/`，.NET Framework 时代 ICLRRuntimeHost 的实现）；`LICENSE.TXT` |
| `dotnet-docs/` | <https://github.com/dotnet/docs> | `2d34b400015cabfe3d235bea13c7bbb4cf009506` | 文档正文 CC BY 4.0（`LICENSE`）；文档中的代码样例 MIT（`LICENSE-CODE`） | `netcore-hosting.md`（`docs/core/tutorials/netcore-hosting.md`）；`understanding-assemblyloadcontext.md`（`docs/core/dependency-loading/understanding-assemblyloadcontext.md`）；`best-practices-for-assembly-loading.md`（`docs/framework/deployment/best-practices-for-assembly-loading.md`）；`iclrruntimehost-executeinappdomain-method.md`（`docs/framework/unmanaged-api/hosting/iclrruntimehost-executeinappdomain-method.md`）；`managed-execution-process.md`（`docs/standard/managed-execution-process.md`）；`LICENSE`、`LICENSE-CODE` |
| `powershell/` | <https://github.com/PowerShell/PowerShell> | `6460b241f9291c850a0df92000b3544191739748` | MIT（`LICENSE.txt`，Microsoft Corporation） | `AddType.cs`（`src/Microsoft.PowerShell.Commands.Utility/commands/utility/AddType.cs`，Roslyn 版 `Add-Type` 的解析、编译、内存加载与文件输出路径）；`LICENSE.txt` |

## 库内已存的相关来源（不重复复制）

| 来源 | 位置 | 固定提交 | 许可 | 与本专题的关系 |
| --- | --- | --- | --- | --- |
| TheWover/donut（`loader/inmem_dotnet.c`、`loader/clr.h`、`loader/loader.c`、`loader/loader.h`、`include/donut.h`、`LICENSE`） | [进程注入家族/上游原文/donut](../../进程注入家族/上游原文/donut) | `47758d787209dd1744f58c140102ac91b649df16` | BSD 3-Clause（`LICENSE`，Copyright (c) 2019, TheWover, Odzhan） | CLR 在进程内创建、In-Memory .NET 加载与调用入口的完整公开实现 |

Donut 属于相邻专题“进程注入家族”已归档的文件，本专题只登记并链接，不再复制。

## 排除范围

- 三个仓库的 `.git`、测试工程、构建脚本、二进制产物均未保存。
- `dotnet/docs` 的 `samples/snippets/core/tutorials/netcore-hosting/` 教程样例工程未保存：教程是逐行围绕该样例讲解，本体正文已足够说明接口顺序，样例代码以文档内链接为准。
- `dotnet/runtime` 未保存完整 VM（`AssemblyNative_LoadFromStream` 的 native 实现、`Binder`、`Loader` 等）以及运行库其余文件；注释中的 native 侧行为以 QCall 名称、托管侧分支和合入的 docs 说明为据，未在本次归档中进一步核对 native 函数体。
- `PowerShell/PowerShell` 只保存 `AddType.cs` 一个文件；其依赖的 `AddTypeCommandBase`、`ParserStrings`、`ClrFacade` 等未保存。

## 校验

在 `上游原文/` 目录执行：

```bash
sha256sum -c SHA256SUMS.txt
```

清单共列出本目录下 18 个上游文件，不含 `SHA256SUMS.txt` 自身与两份本地说明文件。

<!-- kb-navigation:start -->

- [dotnet-docs/](dotnet-docs/)
- [dotnet-runtime/](dotnet-runtime/)
- [powershell/](powershell/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
