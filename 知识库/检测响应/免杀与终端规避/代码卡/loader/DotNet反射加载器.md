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

下面给出完整自包含的单文件 C# 源码，保存为 `DotNet反射加载器.cs` 后按 `构建：` 行编译，源码同时覆盖占位符解析、三种输入来源、依赖解析回调、两种调用模式与 `--selftest`。

```csharp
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
#if CSKF_NETFX
using System.Net;                     // WebClient.DownloadData（.NET Framework 4.8）
#else
using System.Net.Http;                // HttpClient（.NET 6+ 推荐替代）
using System.Runtime.Loader;          // AssemblyLoadContext（.NET Core/5+）
#endif
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;

namespace Cskf.Lab.DotNetLoader
{
    internal static class Program
    {
        // 与 D02 <PAYLOAD_PE> 一致的上限；HTTP 流式读取时逐块校验，避免无界缓冲。
        private const long MaxAssemblyBytes = 64L * 1024L * 1024L;
        private const string ComponentName = "dotnet-loader";
        private const int MaxResolveDepth = 8;          // 依赖回调重入上限
        [ThreadStatic] private static int _resolveDepth;
        private static int _logThreshold = 1;           // DEBUG=0, INFO=1, WARN=2, ERROR=3
        private static string _logFilePath = "";        // 四层合并后的 <LOG_FILE>，空则只写 stderr
        private static Dictionary<string, string> _resourceIndex;
#if CSKF_NETFX
        private static ResolveEventHandler _resolveHandler;   // 同一委托实例用于 += 与 -=
#else
        private static Func<AssemblyLoadContext, AssemblyName, Assembly> _resolveHandler;
#endif
        // 编译期默认宏表（D02 四层合并最低层）。宏值须是 C# 字符串字面量，
        // 如 /define:CSKF_PAYLOAD_DEFAULT="\"./payload/demo.exe\""；未定义则退回内置靶场默认。
        private static readonly Dictionary<string, string> MacroDefaults = BuildMacroDefaults();

        private sealed class Config
        {
            public string LogLevel = "INFO", LogFile = "";
            public string Source = "resource", ResourceName = "CSKF.Embedded.Assembly";
            public string PayloadPe = "./payload/demo.exe", AssemblyUrl = "";
            public string EntryType = "", EntryMethod = "", EntryArgs = "", Mode = "entrypoint";
            public bool Selftest, Help;
        }

        private static int Main(string[] rawArgs)
        {
            Config cfg = new Config();
            try
            {
                string err;
                if (!TryLoadConfig(rawArgs, cfg, out err))
                { Log("ERROR", "config.invalid", 1, "configuration rejected", err, null, null, null); return 1; }
                _logThreshold = LevelToThreshold(cfg.LogLevel);
                _logFilePath = cfg.LogFile;
                Log("INFO", "config.merged", 0, "configuration merged", null, null, null, null);
                if (cfg.Help) { PrintHelp(); return 0; }

                // 依赖回调必须在主程序集加载和入口调用之前挂上：JIT 可能在入口执行中途才解析依赖。
                RegisterResolveHandler(cfg);
                string remoteAddr;
                byte[] imageBytes = ReadAssemblyBytes(cfg, out remoteAddr);

                // --selftest 只校验输入与入口元数据，绝不调用 EntryPoint.Invoke 或 Activator.CreateInstance。
                if (cfg.Selftest) return RunSelftest(imageBytes, cfg);

                // Assembly.Load(byte[]) 把 COFF/PE 字节直接加载进当前进程，不经 OS 文件映射，
                // 因此不产生指向被加载程序集的文件路径或 Sysmon 7 ImageLoad；
                // 与 Assembly.LoadFrom(path) 的按路径加载及 .NET 6+ 独立不可收集 ALC 语义不同。
                long t0 = NowTicks();
                Assembly asm;
                try { asm = Assembly.Load(imageBytes); }
                catch (Exception ex)
                { return LogAndExit("assembly.load.failed", "Assembly.Load(byte[]) failed",
                    ex, remoteAddr, imageBytes.Length, ElapsedMs(t0)); }
                Log("INFO", "assembly.loaded", 0,
                    "Assembly.Load(byte[]) returned metadata: " + SafeAssemblyName(asm) +
                    ", sha256[0:8]=" + Sha256Prefix(imageBytes), null, remoteAddr, imageBytes.Length, ElapsedMs(t0));
                try { return InvokeEntry(asm, cfg); }   // finally 注销回调、释放流并清空字节缓冲
                catch (Exception ex)
                { return LogAndExit("entry.failed", "entry invocation failed", ex, remoteAddr, null, null); }
            }
            catch (Exception ex)
            { return LogAndExit("loader.failed", "unhandled loader error", ex, null, null, null); }
            finally
            {
                UnregisterResolveHandler();
                if (_resourceIndex != null) { _resourceIndex.Clear(); _resourceIndex = null; }
            }
        }

        // ---------------------- 配置：四层合并与校验（D02 3.1/3.2） ----------------------
        private static Dictionary<string, string> BuildMacroDefaults()
        {
            Dictionary<string, string> d = new Dictionary<string, string>(StringComparer.Ordinal);
#if CSKF_CONFIG_DEFAULT
            d["config_file"] = CSKF_CONFIG_DEFAULT;
#endif
#if CSKF_LOG_LEVEL_DEFAULT
            d["log_level"] = CSKF_LOG_LEVEL_DEFAULT;
#endif
#if CSKF_LOG_FILE_DEFAULT
            d["log_file"] = CSKF_LOG_FILE_DEFAULT;
#endif
#if CSKF_SOURCE_DEFAULT
            d["source"] = CSKF_SOURCE_DEFAULT;
#endif
#if CSKF_RESOURCE_NAME_DEFAULT
            d["resource_name"] = CSKF_RESOURCE_NAME_DEFAULT;
#endif
#if CSKF_PAYLOAD_DEFAULT
            d["payload_pe"] = CSKF_PAYLOAD_DEFAULT;
#endif
#if CSKF_ASSEMBLY_URL_DEFAULT
            d["assembly_url"] = CSKF_ASSEMBLY_URL_DEFAULT;
#endif
#if CSKF_ENTRY_TYPE_DEFAULT
            d["entry_type"] = CSKF_ENTRY_TYPE_DEFAULT;
#endif
#if CSKF_ENTRY_METHOD_DEFAULT
            d["entry_method"] = CSKF_ENTRY_METHOD_DEFAULT;
#endif
#if CSKF_ENTRY_ARGS_DEFAULT
            d["entry_args"] = CSKF_ENTRY_ARGS_DEFAULT;
#endif
#if CSKF_MODE_DEFAULT
            d["mode"] = CSKF_MODE_DEFAULT;
#endif
            return d;
        }

        private static bool TryLoadConfig(string[] args, Config cfg, out string err)
        {
            err = "";
            Dictionary<string, string> cli = new Dictionary<string, string>(StringComparer.Ordinal);
            if (!TryParseCli(args, cli, cfg, out err)) return false;
            if (cfg.Help) return true;

            // 层 1/4：配置文件入口 --config > CSKF_CONFIG > 编译宏 > ./cskf.json
            bool explicitConfig = cli.ContainsKey("config_file") ||
                !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("CSKF_CONFIG"));
            string configPath = cli.ContainsKey("config_file") ? cli["config_file"] :
                FirstNonEmpty(Environment.GetEnvironmentVariable("CSKF_CONFIG"), MacroValue("config_file"), "./cskf.json");
            if (configPath.Length > 260 || HasParentTraversal(configPath)) { err = "E_ARG: invalid --config path"; return false; }

            // 层 3：JSON 文件。显式指定但不存在报 E_ARG；默认路径不存在时跳过文件层。
            Dictionary<string, string> json = new Dictionary<string, string>(StringComparer.Ordinal);
            if (File.Exists(configPath))
            {
                byte[] raw; string parseErr;
                try { raw = File.ReadAllBytes(configPath); }
                catch (Exception ex) { err = "E_PERM: cannot read config (" + ex.GetType().Name + ")"; return false; }
                if (!TryParseFlatJson(raw, json, out parseErr)) { err = "E_JSON: " + parseErr; return false; }
            }
            else if (explicitConfig) { err = "E_NOT_FOUND: explicit --config does not exist"; return false; }

            // 层 2：CSKF_<FIELD_UPPER> 环境变量非空时覆盖 JSON；层 4：编译宏/内置默认最终回退。
            string[] fields = new string[] { "log_level", "log_file", "source", "resource_name",
                "payload_pe", "assembly_url", "entry_type", "entry_method", "entry_args", "mode" };
            Dictionary<string, string> merged = new Dictionary<string, string>(StringComparer.Ordinal);
            for (int i = 0; i < fields.Length; i++)
            {
                string key = fields[i];
                merged[key] = FirstNonEmpty(cli.ContainsKey(key) ? cli[key] : null,
                    Environment.GetEnvironmentVariable("CSKF_" + key.ToUpperInvariant()),
                    json.ContainsKey(key) ? json[key] : null, MacroValue(key));
            }
            foreach (string k in json.Keys)
                if (!merged.ContainsKey(k))
                { Log("WARN", "config.unknown_field", 0, "ignoring unknown config field", null, null, null, null); break; }
            cfg.LogLevel = GetOr(merged, "log_level", "INFO"); cfg.LogFile = GetOr(merged, "log_file", "");
            cfg.Source = GetOr(merged, "source", "resource"); cfg.ResourceName = GetOr(merged, "resource_name", "CSKF.Embedded.Assembly");
            cfg.PayloadPe = GetOr(merged, "payload_pe", "./payload/demo.exe"); cfg.AssemblyUrl = GetOr(merged, "assembly_url", "");
            cfg.EntryType = GetOr(merged, "entry_type", ""); cfg.EntryMethod = GetOr(merged, "entry_method", "");
            cfg.EntryArgs = GetOr(merged, "entry_args", ""); cfg.Mode = GetOr(merged, "mode", "entrypoint");

            // 最终校验：枚举、路径、URL 与必填项；失败归 E_ARG/E_NOT_FOUND（退出码 1）。
            bool ok = IsOneOf(cfg.LogLevel, "DEBUG", "INFO", "WARN", "ERROR") &&
                IsOneOf(cfg.Source, "resource", "file", "http") &&
                IsOneOf(cfg.Mode, "entrypoint", "instance") &&
                cfg.LogFile.Length <= 260 && !HasParentTraversal(cfg.LogFile) &&
                cfg.PayloadPe.Length <= 260 && !HasParentTraversal(cfg.PayloadPe) &&
                cfg.ResourceName.Length <= 260 && cfg.ResourceName.IndexOf('\0') < 0 &&
                (cfg.Source != "http" || IsLabHttpUrl(cfg.AssemblyUrl)) &&
                (cfg.Mode != "instance" || (cfg.EntryType.Length > 0 && cfg.EntryMethod.Length > 0)) &&
                cfg.EntryType.Length <= 512 && cfg.EntryMethod.Length <= 256 && cfg.EntryArgs.Length <= 8192;
            if (!ok) { err = "E_ARG: invalid enum, path, lab URL or required entry field"; return false; }
            return true;
        }

        private static bool TryParseCli(string[] args, Dictionary<string, string> cli, Config cfg, out string err)
        {
            err = "";
            string[] valued = new string[] { "--config", "--log-level", "--log-file", "--source",
                "--resource-name", "--payload-file", "--assembly-url", "--entry-type",
                "--entry-method", "--entry-args", "--mode" };
            for (int i = 0; i < args.Length; i++)
            {
                string a = args[i], key = null;
                if (a == "--selftest") { cfg.Selftest = true; continue; }
                if (a == "--help" || a == "-h") { cfg.Help = true; continue; }
                for (int j = 0; j < valued.Length; j++)
                    if (a == valued[j]) { key = valued[j].Substring(2).Replace('-', '_'); break; }
                if (key == null || i + 1 >= args.Length || cli.ContainsKey(key))
                { err = "E_ARG: unknown, missing or duplicated option " + TrimForLog(a, 64); return false; }
                cli[key] = args[++i];
            }
            return true;
        }

        // 扁平 JSON 对象子集：拒绝 BOM、非法 UTF-8、重复键、顶层非对象、嵌套字段与尾随逗号。
        // 用 Regex.Unescape 处理 JSON 字符串转义；不依赖 System.Text.Json，兼容 .NET Framework 4.8。
        private static bool TryParseFlatJson(byte[] raw, Dictionary<string, string> result, out string err)
        {
            err = "";
            if (raw.Length >= 3 && raw[0] == 0xEF && raw[1] == 0xBB && raw[2] == 0xBF)
            { err = "UTF-8 BOM is not allowed"; return false; }
            string text;
            try { text = new UTF8Encoding(false, true).GetString(raw); }
            catch (DecoderFallbackException) { err = "invalid UTF-8"; return false; }
            text = text.Trim();
            if (text.Length < 2 || text[0] != '{' || text[text.Length - 1] != '}')
            { err = "top-level value is not an object"; return false; }
            string body = text.Substring(1, text.Length - 2).Trim();
            if (body.Length == 0) return true;
            if (body.EndsWith(",")) { err = "trailing comma"; return false; }
            Regex pair = new Regex(@"\G""((?:[^""\\]|\\.)*)""\s*:\s*(""(?:[^""\\]|\\.)*""|true|false|null|-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)\s*(?:,|$)", RegexOptions.CultureInvariant);
            int pos = 0;
            while (pos < body.Length)
            {
                Match m = pair.Match(body, pos);
                if (!m.Success) { err = "syntax error near offset " + pos; return false; }
                string key, val;
                try { key = UnescapeJsonLiteral(m.Groups[1].Value); val = UnescapeJsonLiteral(m.Groups[2].Value); }
                catch (ArgumentException) { err = "invalid escape sequence"; return false; }
                if (result.ContainsKey(key)) { err = "duplicate key"; return false; }
                result[key] = val;
                pos = m.Index + m.Length;
            }
            return true;
        }

        private static string UnescapeJsonLiteral(string lit)
        { bool q = lit.Length >= 2 && lit[0] == '"' && lit[lit.Length - 1] == '"';
          return Regex.Unescape(q ? lit.Substring(1, lit.Length - 2) : lit); }
        private static bool HasParentTraversal(string p)
        { string[] parts = p.Replace('\\', '/').Split(new char[] { '/' });
          for (int i = 0; i < parts.Length; i++) if (parts[i] == "..") return true; return false; }

        // 只放行回环与私网目标，防止默认值或误用指向真实外部主机；不含 userinfo/query/fragment。
        private static bool IsLabHttpUrl(string url)
        {
            Uri uri;
            if (string.IsNullOrEmpty(url) || url.Length > 512 || !Uri.TryCreate(url, UriKind.Absolute, out uri) ||
                (uri.Scheme != Uri.UriSchemeHttp && uri.Scheme != Uri.UriSchemeHttps) ||
                !string.IsNullOrEmpty(uri.UserInfo) || !string.IsNullOrEmpty(uri.Query) ||
                !string.IsNullOrEmpty(uri.Fragment)) return false;
            string h = uri.Host.ToLowerInvariant();
            if (h == "localhost" || h == "::1" || h.StartsWith("127.") || h.StartsWith("10.") ||
                h.StartsWith("192.168.")) return true;
            string[] seg = h.Split(new char[] { '.' }); int n;
            return h.StartsWith("172.") && seg.Length == 4 && int.TryParse(seg[1], out n) && n >= 16 && n <= 31;
        }

        private static string MacroValue(string key)
        { string v; return MacroDefaults.TryGetValue(key, out v) ? v : null; }
        private static string GetOr(Dictionary<string, string> d, string key, string fallback)
        { string v; return d.TryGetValue(key, out v) ? v : fallback; }
        private static string FirstNonEmpty(params string[] c)
        { for (int i = 0; i < c.Length; i++) if (!string.IsNullOrEmpty(c[i])) return c[i]; return null; }
        private static bool IsOneOf(string v, params string[] allowed)
        { for (int i = 0; i < allowed.Length; i++) if (v == allowed[i]) return true; return false; }

        // ---------------------- 输入来源：资源 / 文件 / 回环 HTTP ----------------------
        private static byte[] ReadAssemblyBytes(Config cfg, out string remoteAddr)
        {
            remoteAddr = "";
            long t0 = NowTicks();
            byte[] data;
            if (cfg.Source == "resource")
            {
                // 资源需在构建时以 /resource: 或 <EmbeddedResource> 附加自备无害程序集。
                Assembly self = Assembly.GetExecutingAssembly();
                using (Stream s = self.GetManifestResourceStream(cfg.ResourceName))
                {
                    if (s == null)
                    { Log("ERROR", "resource.missing", 1,
                        "embedded resource not found; available=" + TrimForLog(string.Join(",", self.GetManifestResourceNames()), 200),
                        "E_NOT_FOUND: resource_name not matched", null, null, ElapsedMs(t0));
                      throw new FileNotFoundException("E_NOT_FOUND: embedded resource not found"); }
                    data = ReadStreamCapped(s);
                }
            }
            else if (cfg.Source == "file")
            {
                // 只读自备无害托管 PE；先查长度避免读入超限文件，不写回、不移动。
                FileInfo fi = new FileInfo(cfg.PayloadPe);
                if (!fi.Exists)
                { Log("ERROR", "file.missing", 1, "payload file not found", "E_NOT_FOUND: payload_pe", null, null, ElapsedMs(t0));
                  throw new FileNotFoundException("E_NOT_FOUND: payload_pe not found"); }
                if (fi.Length <= 0 || fi.Length > MaxAssemblyBytes)
                { Log("ERROR", "file.size", 3, "payload size out of range", "E_VERIFY: 1 B - 64 MiB", null, null, ElapsedMs(t0));
                  throw new InvalidDataException("E_VERIFY: payload size out of range"); }
                using (FileStream fs = new FileStream(cfg.PayloadPe, FileMode.Open, FileAccess.Read, FileShare.Read)) data = ReadStreamCapped(fs);
            }
            else data = FetchHttp(cfg, out remoteAddr);

            Log("INFO", "bytes.read", 0, "assembly bytes read from " + cfg.Source,
                null, remoteAddr, data.Length, ElapsedMs(t0));
            // 脱敏：只记长度与 SHA-256 前 8 位十六进制，绝不打印程序集内容或完整 URL。
            Log("DEBUG", "bytes.digest", 0, "sha256[0:8]=" + Sha256Prefix(data),
                null, remoteAddr, data.Length, null);
            return data;
        }

        private static byte[] ReadStreamCapped(Stream s)
        {
            using (MemoryStream ms = new MemoryStream())
            {
                byte[] buf = new byte[81920]; long total = 0; int n;
                while ((n = s.Read(buf, 0, buf.Length)) > 0)
                { total += n;
                  if (total > MaxAssemblyBytes) throw new InvalidDataException("E_VERIFY: assembly exceeds 64 MiB");
                  ms.Write(buf, 0, n); }
                if (total <= 0) throw new InvalidDataException("E_VERIFY: empty assembly bytes");
                return ms.ToArray();
            }
        }

        private static byte[] FetchHttp(Config cfg, out string remoteAddr)
        {
            Uri uri = new Uri(cfg.AssemblyUrl);
            int port = uri.Port > 0 ? uri.Port : (uri.Scheme == Uri.UriSchemeHttps ? 443 : 80);
            remoteAddr = uri.Host + ":" + port.ToString(CultureInfo.InvariantCulture);
            long t0 = NowTicks();
#if CSKF_NETFX || CSKF_LEGACY_WEBCLIENT
            // 上游调用链对照：WebClient.DownloadData 一次性把响应体读入 byte[]。
            // .NET Framework 4.8 未过时；.NET 6+ 标 SYSLIB0014，仅在显式宏下抑制告警做对照。
#pragma warning disable SYSLIB0014
            using (WebClient wc = new WebClient())
            {
                wc.Timeout = 15000;
                try
                {
                    byte[] downloaded = wc.DownloadData(uri);
                    if (downloaded.Length == 0 || downloaded.Length > MaxAssemblyBytes)
                        throw new InvalidDataException("E_VERIFY: HTTP assembly size out of range");
                    return downloaded;
                }
                catch (WebException ex)
                { Log("ERROR", "http.fetch.failed", 2, "WebClient.DownloadData failed", "E_NET: " + ex.Status,
                      remoteAddr, null, ElapsedMs(t0)); throw; }
            }
#pragma warning restore SYSLIB0014
#else
            // .NET 6+ 替代：HttpClient + ResponseHeadersRead 先查 Content-Length 再分块流式读取，
            // 只替换「取字节」一段，Assembly.Load 与反射调用不变。
            using (HttpClient http = new HttpClient())
            {
                http.Timeout = TimeSpan.FromSeconds(15);
                using (HttpResponseMessage resp = http.GetAsync(uri, HttpCompletionOption.ResponseHeadersRead).GetAwaiter().GetResult())
                {
                    resp.EnsureSuccessStatusCode();
                    long? declared = resp.Content.Headers.ContentLength;
                    if (declared.HasValue && (declared.Value <= 0 || declared.Value > MaxAssemblyBytes))
                        throw new InvalidDataException("E_VERIFY: declared Content-Length out of range");
                    using (Stream s = resp.Content.ReadAsStreamAsync().GetAwaiter().GetResult())
                        return ReadStreamCapped(s);
                }
            }
#endif
        }

        // ---------------------- 依赖解析回调与运行时差异 ----------------------
        private static void RegisterResolveHandler(Config cfg)
        {
            // 嵌入资源名与右端去 .dll/.exe 的简单名都映射到资源全名；依赖按简单名查找，不落盘。
            _resourceIndex = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            Assembly self = Assembly.GetExecutingAssembly();
            string[] names = self.GetManifestResourceNames();
            for (int i = 0; i < names.Length; i++)
            {
                string n = names[i], tail = n;
                _resourceIndex[n] = n;
                int dot = tail.LastIndexOf('.');
                if (dot >= 0) tail = tail.Substring(dot + 1);
                if (tail.EndsWith(".dll", StringComparison.OrdinalIgnoreCase) ||
                    tail.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)) tail = tail.Substring(0, tail.Length - 4);
                if (tail.Length > 0 && !_resourceIndex.ContainsKey(tail)) _resourceIndex[tail] = n;
            }
            if (!_resourceIndex.ContainsKey(cfg.ResourceName)) _resourceIndex[cfg.ResourceName] = cfg.ResourceName;
#if CSKF_NETFX
            _resolveHandler = new ResolveEventHandler(OnAssemblyResolve);
            AppDomain.CurrentDomain.AssemblyResolve += _resolveHandler;
#else
            // .NET 6+ AppDomain.CurrentDomain.AssemblyResolve 仅作 ALC 解析后的兜底，故挂 Default.Resolving。
            _resolveHandler = new Func<AssemblyLoadContext, AssemblyName, Assembly>(OnResolving);
            AssemblyLoadContext.Default.Resolving += _resolveHandler;
#endif
            Log("DEBUG", "resolve.registered", 0, "dependency resolve handler registered", null, null, null, null);
        }

        private static void UnregisterResolveHandler()
        {
            if (_resolveHandler == null) return;
#if CSKF_NETFX
            AppDomain.CurrentDomain.AssemblyResolve -= _resolveHandler;
#else
            AssemblyLoadContext.Default.Resolving -= _resolveHandler;
#endif
            _resolveHandler = null;
            Log("DEBUG", "resolve.unregistered", 0, "dependency resolve handler unregistered", null, null, null, null);
        }

#if CSKF_NETFX
        private static Assembly OnAssemblyResolve(object sender, ResolveEventArgs args)
        { return ResolveFromResources(args != null ? args.Name : null); }
#else
        private static Assembly OnResolving(AssemblyLoadContext ctx, AssemblyName name)
        { return ResolveFromResources(name != null ? name.FullName : null); }
#endif

        private static Assembly ResolveFromResources(string requestedName)
        {
            if (string.IsNullOrEmpty(requestedName)) return null;
            // 重入保护：依赖内部再次 Assembly.Load(byte[]) 时可能递归触发解析。
            if (_resolveDepth >= MaxResolveDepth)
            { Log("WARN", "resolve.depth_limit", 0, "resolve recursion limit reached",
                  "E_VERIFY: recursive resolution capped", null, null, null); return null; }
            string simpleName = requestedName;
            try { AssemblyName an = new AssemblyName(requestedName); if (an.Name != null) simpleName = an.Name; }
            catch (ArgumentException) { int c = requestedName.IndexOf(','); if (c > 0) simpleName = requestedName.Substring(0, c).Trim(); }
            string resourceName;
            if (_resourceIndex == null || !_resourceIndex.TryGetValue(simpleName, out resourceName))
            { Log("DEBUG", "resolve.miss", 0, "dependency not in resource index: " + TrimForLog(simpleName, 120),
                  null, null, null, null); return null; }  // 返回 null 让 CLR 走默认探测，勿在回调中抛异常
            _resolveDepth++;
            try
            {
                using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream(resourceName))
                {
                    if (s == null) return null;
                    byte[] depBytes = ReadStreamCapped(s);
                    Assembly resolved = Assembly.Load(depBytes);   // 依赖同样走字节加载，不写临时文件
                    Array.Clear(depBytes, 0, depBytes.Length);
                    Log("INFO", "resolve.hit", 0, "dependency resolved from embedded resource", null, null, null, null);
                    return resolved;
                }
            }
            catch (Exception ex)
            { Log("WARN", "resolve.failed", 0, "dependency load failed: " + ex.GetType().Name,
                  null, null, null, null); return null; }
            finally { _resolveDepth--; }
        }

        // ---------------------- --selftest：只校验输入与入口元数据 ----------------------
        private static int RunSelftest(byte[] imageBytes, Config cfg)
        {
            long t0 = NowTicks();
            string peErr = CheckPeCliHeader(imageBytes);
            if (peErr != null)
            { Log("ERROR", "selftest.header", 3, "PE/CLI header check failed", "E_VERIFY: " + peErr,
                  null, imageBytes.Length, ElapsedMs(t0)); return 3; }
            Log("INFO", "selftest.header", 0, "PE/CLI header and BSJB metadata signature verified",
                null, null, imageBytes.Length, ElapsedMs(t0));
            // Assembly.Load 不执行 EntryPoint，但 .NET 5+ 模块初始化器可能在加载阶段运行；输入须自备无害。
            try
            {
                Assembly asm = Assembly.Load(imageBytes);
                Log("INFO", "selftest.loaded", 0, "selftest loaded metadata: " + SafeAssemblyName(asm),
                    null, null, imageBytes.Length, ElapsedMs(t0));
                MethodBase entry = asm.EntryPoint;
                if (cfg.EntryType.Length > 0 || cfg.EntryMethod.Length > 0)
                {
                    Type t = asm.GetType(cfg.EntryType, false, false);
                    if (t == null)
                    { Log("ERROR", "selftest.entry", 1, "entry type not found", "E_NOT_FOUND: entry_type",
                          null, null, ElapsedMs(t0)); return 1; }
                    BindingFlags flags = BindingFlags.Public | BindingFlags.NonPublic |
                                         BindingFlags.Static | BindingFlags.Instance;
                    entry = cfg.EntryMethod.Length == 0 ? t.GetMethod("Main", flags) : t.GetMethod(cfg.EntryMethod, flags);
                }
                if (entry == null)
                { Log("ERROR", "selftest.entry", 1, "no EntryPoint and no entry_type given",
                      "E_NOT_FOUND: no entry metadata", null, null, ElapsedMs(t0)); return 1; }
                // 只读取 MethodBase 元数据（声明类型、名称、静态性、形参个数），不构造参数、不 Invoke。
                string owner = entry.DeclaringType != null ? entry.DeclaringType.FullName : "?";
                Log("INFO", "selftest.entry.metadata", 0, "entry metadata: " +
                    TrimForLog(owner, 120) + "." + TrimForLog(entry.Name, 120) +
                    ", static=" + (entry.IsStatic ? "true" : "false") +
                    ", params=" + entry.GetParameters().Length.ToString(CultureInfo.InvariantCulture) +
                    ", invoked=false", null, null, null, ElapsedMs(t0));
                return 0;
            }
            catch (Exception ex)
            { return LogAndExit("selftest.entry", "selftest metadata check failed", ex, null, imageBytes.Length, ElapsedMs(t0)); }
        }

        // 静态校验 MZ → e_lfanew → PE\0\0 → 可选头数据目录第 14 项（CLR 头）→ 节表 RVA 换算 → BSJB。
        private static string CheckPeCliHeader(byte[] d)
        {
            if (d.Length < 0x40 || d[0] != 'M' || d[1] != 'Z') return "missing MZ signature";
            int peOff = ReadInt32Le(d, 0x3C);
            if (peOff < 0x40 || peOff + 24 > d.Length) return "invalid e_lfanew";
            if (d[peOff] != 'P' || d[peOff + 1] != 'E' || d[peOff + 2] != 0 || d[peOff + 3] != 0)
                return "missing PE signature";
            int opt = peOff + 24;
            if (opt + 2 > d.Length) return "truncated COFF header";
            ushort magic = ReadUInt16Le(d, opt);
            if (magic != 0x10B && magic != 0x20B) return "unknown optional header magic";
            int dataDir = opt + (magic == 0x20B ? 112 : 96);   // PE32+ 数据目录偏移 112，PE32 为 96
            if (dataDir + 16 * 8 > d.Length) return "truncated data directory";
            int cliRva = ReadInt32Le(d, dataDir + 14 * 8), cliSize = ReadInt32Le(d, dataDir + 14 * 8 + 4);
            if (cliRva == 0 || cliSize < 0x48) return "no CLI header (not a managed assembly)";
            int cliOff = RvaToFileOffset(d, cliRva);
            if (cliOff < 0 || cliOff + 0x48 > d.Length) return "CLI header RVA cannot be mapped";
            int mdOff = RvaToFileOffset(d, ReadInt32Le(d, cliOff + 8));   // CLI 头 +8 为 Metadata RVA
            if (mdOff < 0 || mdOff + 4 > d.Length) return "metadata RVA cannot be mapped";
            return (d[mdOff] == 'B' && d[mdOff + 1] == 'S' && d[mdOff + 2] == 'J' && d[mdOff + 3] == 'B')
                ? null : "missing BSJB metadata signature";
        }
        private static int RvaToFileOffset(byte[] d, int rva)
        {
            int peOff = ReadInt32Le(d, 0x3C), coff = peOff + 4;
            int sections = coff + 20 + ReadUInt16Le(d, coff + 16);   // 节表 = COFF 头 + SizeOfOptionalHeader
            int count = ReadUInt16Le(d, coff + 2);
            for (int i = 0; i < count; i++)
            {
                int sh = sections + i * 40;
                if (sh + 40 > d.Length) return -1;
                int vsize = ReadInt32Le(d, sh + 8), vaddr = ReadInt32Le(d, sh + 12);
                int rawSize = ReadInt32Le(d, sh + 16), rawPtr = ReadInt32Le(d, sh + 20);
                if (rva >= vaddr && rva < (long)vaddr + Math.Max(vsize, rawSize))
                { long off = (long)rawPtr + (rva - vaddr); return off >= 0 && off < d.Length ? (int)off : -1; }
            }
            return -1;
        }
        private static int ReadInt32Le(byte[] d, int o) { return d[o] | (d[o + 1] << 8) | (d[o + 2] << 16) | (d[o + 3] << 24); }
        private static ushort ReadUInt16Le(byte[] d, int o) { return (ushort)(d[o] | (d[o + 1] << 8)); }

        // ---------------------- 入口调用：EntryPoint.Invoke 与 Activator 对照 ----------------------
        private static int InvokeEntry(Assembly asm, Config cfg)
        {
            long t0 = NowTicks();
            MethodBase target = null;
            bool onInstance = false;
            object instance = null;
            try
            {
                // 默认分支优先取 Assembly.EntryPoint（Main）；--mode instance 或显式指定类型/方法时
                // 改用 GetType + GetMethod，并用 Activator.CreateInstance 建实例（要求公共无参构造；
                // 接口变体的跨 ALC 类型标识问题见正文第 4 条）。
                BindingFlags flags = BindingFlags.Public | BindingFlags.NonPublic |
                                     BindingFlags.Static | BindingFlags.Instance;
                if (cfg.Mode == "instance" || cfg.EntryType.Length > 0)
                {
                    Type t = asm.GetType(cfg.EntryType, false, false);
                    if (t == null)
                    { Log("ERROR", "entry.type_missing", 1, "entry type not found", "E_NOT_FOUND: entry_type",
                          null, null, ElapsedMs(t0)); return 1; }
                    try
                    {
                        target = cfg.Mode == "instance" || cfg.EntryMethod.Length > 0
                            ? t.GetMethod(cfg.EntryMethod, flags) : t.GetMethod("Main", flags);
                        if (target == null)
                        { Log("ERROR", "entry.method_missing", 1, "entry method not found",
                              "E_NOT_FOUND: entry_method", null, null, ElapsedMs(t0)); return 1; }
                        onInstance = !target.IsStatic;
                        if (onInstance) instance = Activator.CreateInstance(t);   // 公共无参构造
                    }
                    catch (Exception ex)
                    { return LogAndExit("instance.create.failed", "Activator.CreateInstance failed", ex, null, null, ElapsedMs(t0)); }
                }
                else target = asm.EntryPoint;
                if (target == null)
                { Log("ERROR", "entry.missing", 1, "no EntryPoint and no entry_type", "E_NOT_FOUND: no EntryPoint",
                      null, null, ElapsedMs(t0)); return 1; }

                // 参数数组按形参位置构造；其它签名直接拒绝，不做隐式类型转换。
                object[] args = BuildInvokeArgs(target, cfg.EntryArgs);
                Log("INFO", "entry.invoke", 0,
                    "calling " + (target.DeclaringType != null ? target.DeclaringType.FullName : "?") +
                    "." + target.Name + " (mode=" + cfg.Mode + ")", null, null, null, null);
                // 静态方法 obj 传 null；被调异常统一由外层 catch 解包 TargetInvocationException。
                object result = target.Invoke(onInstance ? instance : null, args);
                int rc = result is int ? (int)result : 0;
                if (rc < 0 || rc > 4) rc = 2;   // 入口返回非 0-4 的整数归 E_INTERNAL
                Log("INFO", "entry.invoked", rc, "entry returned " + (result == null ? "void/null" : result.GetType().Name),
                    rc == 2 && (result is int) ? "E_INTERNAL: entry returned out-of-range code" : null,
                    null, null, ElapsedMs(t0));
                return rc;
            }
            finally
            { IDisposable disp = instance as IDisposable;
              if (disp != null)
              { try { disp.Dispose(); } catch (Exception ex) { Log("WARN", "instance.dispose", 0,
                    "instance Dispose failed: " + ex.GetType().Name, null, null, null, null); } } }
        }

        private static object[] BuildInvokeArgs(MethodBase method, string entryArgs)
        {
            ParameterInfo[] ps = method.GetParameters();
            if (ps.Length == 0)
            { if (entryArgs.Length > 0) Log("WARN", "entry.args_ignored", 0,
                "entry takes no parameters", null, null, null, null);
              return new object[0]; }   // 显式空数组，比传 null 更易判读
            if (ps.Length == 1 && ps[0].ParameterType == typeof(string[]))
                return new object[] { entryArgs.Length == 0 ? new string[0] :
                    entryArgs.Split(new char[] { ';' }, StringSplitOptions.None) };
            if (ps.Length == 1 && ps[0].ParameterType == typeof(string)) return new object[] { entryArgs };
            throw new ArgumentException("E_VERIFY: unsupported entry signature; expected (), (string) or (string[])");
        }

        // .NET Framework 4.8 无 BindingFlags.DoNotWrapExceptions，两套运行时均手工解包。
        private static Exception Unwrap(Exception ex)
        { TargetInvocationException tie = ex as TargetInvocationException;
          return tie != null && tie.InnerException != null ? tie.InnerException : ex; }

        private static int ExitCodeFor(Exception ex)
        {
            if (ex is UnauthorizedAccessException) return 4;                                  // E_PERM
            if (ex is FileNotFoundException || ex is DirectoryNotFoundException ||
                ex is TypeLoadException || ex is MissingMethodException || ex is MissingMemberException) return 1;
            if (ex is BadImageFormatException || ex is FileLoadException ||
                ex is ArgumentException || ex is FormatException || ex is InvalidDataException ||
                ex is NotSupportedException) return 3;                                        // E_VERIFY
            if (ex is WebException || ex is TimeoutException || ex is IOException ||
                ex.GetType().FullName == "System.Net.Http.HttpRequestException") return 2;    // E_NET/E_TIMEOUT
            return 2;                                                                        // E_INTERNAL
        }

        private static string ShortError(int rc, Exception ex)
        {
            string code = rc == 0 ? "E_OK" : rc == 1 ? "E_ARG" : rc == 3 ? "E_VERIFY" : rc == 4 ? "E_PERM" : "E_INTERNAL";
            return code + ": " + ex.GetType().Name + ": " + TrimForLog(ex.Message, 180);
        }

        // 统一解包并记录失败，返回 D02 退出码，避免在每条调用链重复 catch 样板。
        private static int LogAndExit(string ev, string msg, Exception ex,
            string remoteAddr, long? bytes, long? durationMs)
        {
            Exception real = Unwrap(ex);
            int rc = ExitCodeFor(real);
            Log("ERROR", ev, rc, msg, ShortError(rc, real), remoteAddr, bytes, durationMs);
            return rc;
        }

        // ---------------------- 日志：D02 第 4 节 JSON Lines ----------------------
        private static int LevelToThreshold(string l)
        { return l == "DEBUG" ? 0 : l == "INFO" ? 1 : l == "WARN" ? 2 : 3; }

        private static void Log(string level, string eventName, int rc, string msg,
            string err, string remoteAddr, long? bytes, long? durationMs)
        {
            if (LevelToThreshold(level) < _logThreshold) return;
            StringBuilder sb = new StringBuilder(512);
            sb.Append("{\"ts\":\"").Append(DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ss.fff'Z'", CultureInfo.InvariantCulture))
              .Append("\",\"level\":\"").Append(level).Append("\",\"component\":\"").Append(ComponentName)
              .Append("\",\"event\":\"").Append(eventName).Append("\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":")
              .Append(rc.ToString(CultureInfo.InvariantCulture))
              .Append(",\"msg\":\"").Append(JsonEscape(TrimForLog(msg, 256))).Append('"');
            if (!string.IsNullOrEmpty(err)) sb.Append(",\"err\":\"").Append(JsonEscape(TrimForLog(err, 256))).Append('"');
            if (!string.IsNullOrEmpty(remoteAddr)) sb.Append(",\"remote_addr\":\"")
                .Append(JsonEscape(TrimForLog(remoteAddr, 128))).Append('"');
            if (bytes.HasValue) sb.Append(",\"bytes\":").Append(bytes.Value.ToString(CultureInfo.InvariantCulture));
            if (durationMs.HasValue) sb.Append(",\"duration_ms\":").Append(durationMs.Value.ToString(CultureInfo.InvariantCulture));
            sb.Append('}');
            string line = sb.ToString();
            Console.Error.WriteLine(line);
            // 可选 <LOG_FILE>：UTF-8 无 BOM 追加；写失败只记 WARN，不掩盖主流程错误码。
            if (_logFilePath.Length > 0)
            {
                try
                { using (StreamWriter sw = new StreamWriter(_logFilePath, true, new UTF8Encoding(false))) sw.WriteLine(line); }
                catch (Exception ex)
                { Console.Error.WriteLine("{\"level\":\"WARN\",\"component\":\"" + ComponentName +
                    "\",\"event\":\"log.write_failed\",\"rc\":0,\"msg\":\"" + JsonEscape(ex.GetType().Name) + "\"}"); }
            }
        }

        private static string JsonEscape(string s)
        {
            if (s == null) return "";
            StringBuilder sb = new StringBuilder(s.Length + 8);
            for (int i = 0; i < s.Length; i++)
            { char c = s[i];
              if (c == '\\') sb.Append("\\\\"); else if (c == '"') sb.Append("\\\"");
              else if (c == '\r') sb.Append("\\r"); else if (c == '\n') sb.Append("\\n");
              else if (c == '\t') sb.Append("\\t");
              else if (c < 0x20) sb.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
              else sb.Append(c); }
            return sb.ToString();
        }
        private static string TrimForLog(string s, int max)
        { if (string.IsNullOrEmpty(s)) return ""; s = s.Replace('\r', ' ').Replace('\n', ' ');
          return s.Length <= max ? s : s.Substring(0, max); }
        private static string SafeAssemblyName(Assembly asm)
        { try { AssemblyName an = asm.GetName();
                return TrimForLog(an != null && an.Name != null ? an.Name : "(unnamed)", 120); }
          catch (Exception) { return "(unnamed)"; } }
        private static string Sha256Prefix(byte[] data)
        { try { using (SHA256 sha = SHA256.Create())
                   return BitConverter.ToString(sha.ComputeHash(data), 0, 4).Replace("-", "").ToLowerInvariant(); }
          catch (Exception) { return "00000000"; } }
        private static long NowTicks() { return DateTime.UtcNow.Ticks; }
        private static long ElapsedMs(long t0) { long ms = (DateTime.UtcNow.Ticks - t0) / 10000L; return ms >= 0 ? ms : 0; }

        private static void PrintHelp()
        {
            Console.Error.WriteLine("R-C2X-40 .NET reflection loader (lab only)\n" +
                "  --config <path> --log-level <DEBUG|INFO|WARN|ERROR> --log-file <path>\n" +
                "  --source <resource|file|http> --resource-name <name> --payload-file <path>\n" +
                "  --assembly-url <loopback-url> --entry-type <name> --entry-method <name>\n" +
                "  --entry-args <text> --mode <entrypoint|instance> --selftest --help");
        }
    }
}
```
条件：仅在已授权隔离靶场、自有进程内使用；输入为自备无害 .NET 程序集（资源分支需在构建时以 `/resource:` 或 `<EmbeddedResource>` 附加，文件/HTTP 分支指向靶场本机路径或回环服务）；`--selftest` 只校验输入与入口元数据，不调用入口。
检测/噪声：ETW `Microsoft-Windows-DotNETRuntime`（GUID `E13C0D23-CCBC-4E12-931B-D9CC2EEE27E4`）Loader/JIT/Exception 事件；Sysmon 1/3/7/11（7 预期无指向内存程序集的落地 DLL 映像）；PowerShell 4104/4103 仅覆盖经脚本引擎提交的文本；网络侧可见 HTTP 响应体 `MZ`/`PE` 头与回环连接；ATT&CK T1620/T1055/T1027。
构建：`csc /nologo /target:exe /define:CSKF_NETFX /out:DotNet反射加载器.exe DotNet反射加载器.cs`（.NET Framework 4.8 `csc` 4.8.x，`mscorlib.dll`/`System.dll` 内置；资源分支追加 `/resource:"CSKF.Embedded.Assembly,<自备无害程序集路径>"`）；或 `dotnet new console -n CskfLoader -f net10.0 && cp DotNet反射加载器.cs CskfLoader/Program.cs && dotnet build CskfLoader -c Release`（.NET SDK 10.0.16，`net10.0`；加 `/p:DefineConstants=CSKF_LEGACY_WEBCLIENT` 可对照 `WebClient.DownloadData`）；编译产物与样例程序集不入库。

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
