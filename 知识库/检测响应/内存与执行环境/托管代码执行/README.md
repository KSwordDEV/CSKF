# 托管代码执行

本专题归档 .NET 托管程序集在非传统“双击 exe”方式之外的加载与执行机制：托管程序集字节流反射加载（`Assembly.Load(byte[])`、`AssemblyLoadContext.LoadFromStream`）、.NET Core 原生宿主（hostfxr）加载托管程序集并取函数指针、.NET Framework CLR Hosting（`ICLRRuntimeHost`/`CorHost2`）调用托管入口与 AppDomain 回调、PowerShell `Add-Type` 在进程内用 Roslyn 编译并加载 C# 的链条。目标是说明每一步由哪个组件完成、数据结构与调用链是什么、在哪些条件下失败，以及这些动作在主机上留下什么可观测痕迹。

## 目录

| 路径 | 内容 |
|---|---|
| [README.md](README.md) | 本文件：范围、阅读顺序、证据状态、来源许可摘要 |
| [机制与源码拆解.md](机制与源码拆解.md) | 专题长文：ALC 对象模型与加载入口、`Assembly.Load(byte[])`、卸载与上下文反射、hostfxr、CorHost2、Add-Type、无文件托管执行链、版本差异与未核实清单 |
| [拆解注释/AssemblyLoadContext-字节流加载与卸载检查注释.md](拆解注释/AssemblyLoadContext-字节流加载与卸载检查注释.md) | 逐段注释：构造与句柄、`LoadFromStream`/`ReadAllBytes`、QCall、`Unload`/`VerifyIsAlive`、预置 ALC |
| [拆解注释/CorHost2-ExecuteAssembly与ExecuteInDefaultAppDomain注释.md](拆解注释/CorHost2-ExecuteAssembly与ExecuteInDefaultAppDomain注释.md) | 逐段注释：`ExecuteAssembly`、`ExecuteInDefaultAppDomain`、默认域限制，及与 hostfxr 的对照 |
| [拆解注释/Add-Type-Roslyn-内存编译与加载注释.md](拆解注释/Add-Type-Roslyn-内存编译与加载注释.md) | 逐段注释：`Add-Type` 参数、引用收集、编译选项、内存/文件两种加载分支 |
| [检测映射.md](检测映射.md) | ETW、Sysmon、Windows 审计、PowerShell 日志、AMSI、auditd/eBPF、网络观测点；Sigma/YARA/Suricata 方向；盲区与隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 三个上游来源的地址、固定提交、许可、选取/排除范围；Donut 的库内位置 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 18 个上游文件的 SHA-256 清单（路径相对 `上游原文/`） |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 节，建立程序集、模块、AppDomain、AssemblyLoadContext 的对应关系。
2. 读 [AssemblyLoadContext 注释](拆解注释/AssemblyLoadContext-字节流加载与卸载检查注释.md)，对照 [AssemblyLoadContext.cs](上游原文/dotnet-runtime/AssemblyLoadContext.cs)、[AssemblyLoadContext.CoreCLR.cs](上游原文/dotnet-runtime/AssemblyLoadContext.CoreCLR.cs)、[Assembly.cs](上游原文/dotnet-runtime/Assembly.cs) 原文。
3. 读 [Add-Type 注释](拆解注释/Add-Type-Roslyn-内存编译与加载注释.md)，看托管层如何构造并加载程序集。
4. 读 [CorHost2 注释](拆解注释/CorHost2-ExecuteAssembly与ExecuteInDefaultAppDomain注释.md)，再看 [hostfxr.h](上游原文/dotnet-runtime/hostfxr.h)、[coreclr_delegates.h](上游原文/dotnet-runtime/coreclr_delegates.h) 与 [netcore-hosting.md](上游原文/dotnet-docs/netcore-hosting.md)，对比原生宿主两代接口。
5. 读 `机制与源码拆解.md` 第 7 节（未执行与未核实清单），再读 [检测映射.md](检测映射.md)，把机制和观测手段对应起来。

## 证据状态

- 本专题全部内容来自**静态阅读与源码分析**：通读固定提交的源码片段与官方文档，做逐行对照与推导。
- **未编译、未运行**任何 .NET、PowerShell、hostfxr、CorHost2 示例；**未做任何本机实测**，未采集 ETW/Sysmon/AMSI/auditd 事件，未验证任何 Sigma/YARA/Suricata 规则。
- 文中对可观测性的判断分为“来源报告”（官方文档或保存的源码可直接读到）与“预期推理”（由机制推导、待验证）；未核实之处在 `机制与源码拆解.md` 第 7 节列出。
- 上游代码只保存与专题相关的文件，未改原文；中文注释和拆解为原创补写。

## 来源与许可摘要

| 来源 | 固定提交 | 许可 | 保留内容 |
|---|---|---|---|
| [dotnet/runtime](https://github.com/dotnet/runtime) | `e5b08ac13dd7eb3331d60c3d603547980f4ab67d` | MIT（`LICENSE.TXT`） | 托管加载 API、CoreCLR hosting/CorHost 源码与头文件、IDL |
| [dotnet/docs](https://github.com/dotnet/docs) | `2d34b400015cabfe3d235bea13c7bbb4cf009506` | 文档 CC BY 4.0；代码 MIT（`LICENSE`、`LICENSE-CODE`） | 5 篇托管代码执行/加载/宿主相关文档 |
| [PowerShell/PowerShell](https://github.com/PowerShell/PowerShell) | `6460b241f9291c850a0df92000b3544191739748` | MIT（`LICENSE.txt`） | `AddType.cs` |
| [TheWover/donut](https://github.com/TheWover/donut) | `47758d787209dd1744f58c140102ac91b649df16` | BSD 3-Clause（`LICENSE`） | 不重复复制；见 [进程注入家族上游原文](上游原文/README.md) 的说明与 [donut/loader/inmem_dotnet.c](../进程注入家族/上游原文/donut/loader/inmem_dotnet.c) |

取得日期均为 2026-12-20。完整来源说明见 [托管代码执行](../../../参考资料/来源说明/红队与对抗/托管代码执行.md)。文件校验：进入 `上游原文/` 运行 `sha256sum -c SHA256SUMS.txt`。

## 相邻目录

- 上级：[内存与执行环境](../README.md)
- 同层：[进程注入家族](../进程注入家族/)（含 Donut 的 `inmem_dotnet.c`：在目标进程中注入 CLR 并加载程序集字节的公开实现）
- 相邻方向：[终端检测机制深挖 · 直接与间接系统调用](../../终端检测机制深挖/直接与间接系统调用/README.md)

## 出处与许可

原创正文、拆解注释、检测映射采用项目 MIT 许可；引用片段与上游文件归属见文末与各文件末尾。上游版本、取得日期 2026-12-20、校验值见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
