# PowerShell Runspace/反射内存加载（R-C2X-172）

语言/运行时：PowerShell 5.1（Windows PowerShell，.NET Framework 4.8）或 PowerShell 7.4+（`pwsh`，.NET 8/10 运行时，按 D02 第 8 节基线） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：PowerShell 内置 `System.Management.Automation`（`[powershell]`、`[runspacefactory]`）与 .NET 反射类型，无第三方包 ｜ 前提与权限：已授权隔离靶场；仅加载/执行自编无害程序集与脚本文本；执行策略允许运行本地脚本（靶场可临时 `-ExecutionPolicy Bypass`）；当前用户权限，无需管理员 ｜ 动作：方式一 `[Reflection.Assembly]::Load([Convert]::FromBase64String(<B64_ASSEMBLY>))` → `$asm.GetType(<ENTRY_TYPE>).GetMethod(<ENTRY_METHOD>).Invoke($null, @(<ARGS>))`；方式二 `[powershell]::Create()` → `$rs = [runspacefactory]::CreateRunspace(); $rs.ApartmentState = 'MTA'; $rs.Open(); $ps.Runspace = $rs; $ps.AddScript(<SCRIPT_TEXT>).AddArgument(<ARGS>)` → `$ps.BeginInvoke()/EndInvoke()` 实现无新进程并发执行；清理顺序 `$ps.Dispose(); $rs.Close(); $rs.Dispose(); [GC]::Collect(); [GC]::WaitForPendingFinalizers()`；失败分支覆盖程序集未签名/绑定校验的 `FileLoadException`、Runspace 内嵌套 `[Reflection.Assembly]::Load` 的上下文隔离、32/64 位或非 PE 映像的 `BadImageFormatException` ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<B64_ASSEMBLY>`、`<ENTRY_TYPE>`、`<ENTRY_METHOD>`、`<SCRIPT_TEXT>`、`<ARGS>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-172，给出一个完整自包含的单文件 PowerShell 脚本 `Runspace内存加载.ps1`，用于在**隔离靶场与当前 PowerShell 宿主进程内**读懂并验证两种不创建新进程的代码加载/执行方式：

1. **方式一（反射内存加载）**：把自编无害托管程序集保存为 Base64，经 `[Convert]::FromBase64String` 解码为 `byte[]`，由 `[Reflection.Assembly]::Load(byte[])` 载入当前进程内存，再用 `GetType(<ENTRY_TYPE>) → GetMethod(<ENTRY_METHOD>) → Invoke($null, @(<ARGS>))` 调用静态入口。字段与类型不落盘、不出现可见的 DLL 文件映像。
2. **方式二（Runspace 并发执行）**：用 `[powershell]::Create()` 与 `[runspacefactory]::CreateRunspace()` 创建 1–4 个独立会话，设置 `ApartmentState = 'MTA'` 后 `Open()`，绑定 `AddScript(<SCRIPT_TEXT>).AddArgument(<ARGS>)`，先对全部工作单元 `BeginInvoke()` 再逐个 `EndInvoke()`，以同进程多线程实现并发执行与结果收集。脚本还演示清单行要求的清理顺序 `$ps.Dispose(); $rs.Close(); $rs.Dispose(); [GC]::Collect(); [GC]::WaitForPendingFinalizers()`，并在异常路径的 `finally` 中复用同一顺序。

它是 [.NET 反射加载器增强](../dotnet/反射加载器增强.md)（R-C2X-167）与 [.NET 无文件执行：Add-Type 内存编译](../dotnet/AddType内存编译.md)（R-C2X-168）在 PowerShell 宿主侧的对照卡：不依赖 C# 反射加载器源码，直接用 PowerShell 内置类型加速器与反射 API 演示相同的加载面，并补充 Runspace 隔离与并发执行面。

边界限定如下：

- 只在已授权的隔离靶场、自建测试虚拟机或当前自建 PowerShell 进程内运行。不注入其他进程、不 patch `amsi.dll`/`ntdll.dll`、不关闭 ETW 或脚本块日志、不写注册表/服务/计划任务、不创建子进程、不联网、不写磁盘文件；不提供真实 C2 地址、凭据、密钥、签名伪造与真实恶意载荷。
- 方式一仅加载**自编无害**的 .NET 程序集（示例入口为返回字符串的静态方法），`<B64_ASSEMBLY>` 只在靶场运行时经命令行、环境变量或未入库本地配置注入，不在源码中硬编码真实程序集字节。
- 方式二仅执行**自编无害**的脚本文本，默认文本为 `param($x) Write-Output ("runspace-arg:" + $x)`；Runspace 不是安全沙箱，`AddScript` 中的代码同样受当前用户权限与执行策略约束，脚本不承诺隔离不可信代码。
- `-SelfTest`（或 `-Mode selftest`）为只读自检：只做四层配置合并、JSON 严格校验、占位符格式校验与运行时类型可用性检查；**不调用** `Assembly.Load`、`FromBase64String`、`CreateRunspace`、`BeginInvoke`，也不执行 `AddScript` 文本。它不是恶意程序集/脚本的安全沙箱。
- 脚本保存为 UTF-8 **with BOM**，原因是 Windows PowerShell 5.1 对无 BOM 的 UTF-8 脚本按系统 ANSI 代码页解析，中文注释可能被误读甚至破坏语法；PowerShell 7 默认按 UTF-8 读取。用 `-File` 运行，不要 dot-source（脚本内含 `exit`）。
- 占位符、四层注入优先级、JSON Lines 日志字段、退出码 0–4 与错误短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）及 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与观测依据 [无文件执行与脚本引擎：机制与源码拆解](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/机制与源码拆解.md) 第 3、7、8 节与 [无文件执行与脚本引擎：检测映射](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/检测映射.md) 第 2.1、5、6 节，均为静态阅读与文档核对，本机未在 PowerShell 中执行、未采集实机事件，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **方式一的加载与反射调用链**。`[Convert]::FromBase64String(<B64_ASSEMBLY>)` 把 Base64 文本解为 `byte[]`（非法 Base64 抛 `FormatException`，本卡归 `E_VERIFY`，退出 3）；`[Reflection.Assembly]::Load(byte[])` 把字节数组作为新程序集载入当前进程，CLR 在内存中建立模块，不要求同名 DLL 位于磁盘或探测路径。随后 `$asm.GetType(<ENTRY_TYPE>, $false, $false)` 按全名查找入口类型；找不到时遍历 `GetTypes()` 按 `FullName`/`Name` 精确匹配，遇到 `ReflectionTypeLoadException` 逐条记录非空 `LoaderExceptions` 并继续用非空的 `Types` 查找。`Type.GetMethod(<ENTRY_METHOD>, BindingFlags)` 同时传入 `Public|NonPublic|Static|Instance`，存在同名重载时抛 `AmbiguousMatchException`（本卡归 `E_VERIFY`），因此入口方法应唯一命名。`Invoke($null, $argsArray)` 的第一个参数为 `null`（静态方法），第二个参数是 `object[]`：无参传空数组，1 个可接收 `string` 的参数传 `@(<ARGS>)`，其他签名拒绝；被调方法抛出的异常被包进 `TargetInvocationException`，必须解包取 `InnerException` 及其类型再映射退出码。`GetType` 返回类型找不到、`GetMethod` 返回 `null` 归 `E_NOT_FOUND`（退出 1），不要与校验失败混淆。

2. **方式二的 Runspace 生命周期与 MTA**。`[powershell]::Create()` 只创建托管执行对象，不启动新进程、不创建新 OS 线程；`[runspacefactory]::CreateRunspace()` 创建独立会话（拥有独立会话状态、命令管道与运行线程），`$rs.ApartmentState = 'MTA'` 必须在 `$rs.Open()` 之前设置（打开后再改会抛异常；PowerShell 宿主主线程默认是 STA，设置 MTA 才能与会话线程模型一致地并发运行 COM/脚本调用）。打开后必须把 `$ps.Runspace = $rs` 绑定到实例，再 `$ps.AddScript(<SCRIPT_TEXT>).AddArgument(<ARGS>)`：`AddScript` 接受普通字符串并把它当作脚本块编译，`AddArgument` 追加一个位置参数，二者都返回 `PowerShell` 实例本身（本卡用 `[void]` 丢弃链式返回值）。脚本块看不到调用方的普通变量（`$using:` 只用于远程/作业），参数必须经 `AddArgument` 传入并用 `param(...)` 声明或从 `$args` 读取；嵌套脚本块内同样如此。

3. **无新进程并发：先全部 `BeginInvoke` 再按序 `EndInvoke`**。`BeginInvoke()` 立即返回 `IAsyncResult` 并在对应 Runspace 线程上异步启动管道；`EndInvoke($handle)` 阻塞等待该工作单元完成并返回 `PSDataCollection<PSObject>`。本卡先对 1–4 个工作单元依次 `BeginInvoke()`，再按创建顺序 `EndInvoke()` 收集结果，使多个 Runspace 真正并发执行而不创建子进程。每个工作单元完成后检查 `$ps.HadErrors` 与 `$ps.Streams.Error`：非终止错误写进错误流而不抛出，只看 `EndInvoke` 返回值会漏判；终止错误与解析错误可能让 `EndInvoke` 直接抛出，本卡统一归 `E_INTERNAL`（退出 2）。结果只记录条数与首条结果截断后的单行文本，不打印整个对象图。

4. **清理顺序与 GC**。清单行要求的顺序是 `$ps.Dispose(); $rs.Close(); $rs.Dispose(); [GC]::Collect(); [GC]::WaitForPendingFinalizers()`：先释放 `PowerShell` 实例（取消注册事件、释放管道与内部集合），再 `Close()` 关闭 Runspace 并终止其管道/线程，再 `Dispose()` 释放 Runspace 资源，最后才触发一次 GC 回收匿名/可收集加载上下文与被脚本引用的对象。本卡把前 3 步放在 `Remove-RunspaceWorker`（若 `Async` 尚未完成先 `Stop()` 避免 Close/Dispose 等待未结束管道），把 GC 两步放在 `Invoke-PendingGc`，在 `finally` 中对所有工作单元执行清理后再调用 GC。顺序颠倒（先 Close 后 Dispose `PowerShell`，或在 Runspace 仍运行时 GC）可能留下未关闭管道或让 `EndInvoke` 抛 `ObjectDisposedException`。注意：.NET Framework 中 `Assembly.Load(byte[])` 载入的程序集在当前 AppDomain 生命周期内**无法卸载**，方式一没有对应的卸载 API，回滚靠退出宿主进程；PowerShell 7 的匿名 `AssemblyLoadContext` 不提供显式卸载入口，只有 `[GC]::Collect()` 后回收可达性归零的对象，是否真正回收以运行时为准。

5. **失败分支：`FileLoadException`、`BadImageFormatException` 与重载/参数异常**。`FileLoadException`（`System.IO.FileLoadException`）表示 CLR 的绑定/加载策略拒绝载入，例如程序集强名称签名或公钥令牌校验不通过、目标是混合模式或引用程序集、同标识程序集已以不同版本/路径加载、加载上下文拒绝；清单行所述“程序集未签名”的情形在要求签名校验的绑定/上下文下落入该分支，具体触发条件随 CLR 版本与加载上下文不同（`Assembly.Load(byte[])` 默认不主动验证强名称签名，须在靶场按实际运行时核对，不把“未签名即抛异常”当作所有版本的固定行为）。`BadImageFormatException` 表示字节不是有效的 PE/托管映像，或位数不匹配：x86 的混合模式/平台限定程序集在 64 位 `powershell.exe`（`System32` 下为 64 位）中加载会失败，纯 IL 的 AnyCPU 程序集通常可跨位数加载；32 位宿主改用 `%SystemRoot%\SysWOW64\WindowsPowerShell\v1.0\powershell.exe`。此外 `ArgumentException`（字节为空或参数非法）归 `E_VERIFY`，`MethodAccessException`（入口访问受限）归 `E_PERM`（退出 4），入口内部异常经 `TargetInvocationException.InnerException` 解包后归 `E_INTERNAL`（退出 2）。

6. **Runspace 内的加载上下文隔离**。Runspace 有独立会话状态，但程序集加载上下文的共享/隔离随 PowerShell 版本不同：Windows PowerShell 5.1（.NET Framework）所有 Runspace 共享同一个 AppDomain，一个 Runspace 内 `[Reflection.Assembly]::Load` 载入的程序集与类型在同进程其他 Runspace 中按标识可见；PowerShell 7（.NET Core）使用 `AssemblyLoadContext` 机制，`Assembly.Load(byte[])` 每次进入独立的匿名/可收集上下文，同名程序集在不同 Runspace 或不同次调用中加载会得到不同的 `Assembly` 实例，类型标识按加载上下文区分，主 Runspace 已加载的类型在另一个 Runspace 中按名解析可能失败。因此在 Runspace 脚本内嵌套 `[Reflection.Assembly]::Load` 时：要么在**该 Runspace 脚本内**完成加载与使用，要么把程序集字节经 `AddArgument` 传入并由脚本在同一次执行中加载；跨 Runspace 共享对象需约定同一加载上下文或只传基础类型/字符串。上述 PS 7 行为以目标版本实测与运行时文档为准，本卡未实机核对。

7. **位数、执行策略与编码前提**。`powershell.exe`（`System32`）为 64 位、`SysWOW64` 下为 32 位；`pwsh` 7.4+ x64 默认为 64 位，可用 `[Environment]::Is64BitProcess` 与 `$PSVersionTable.PSEdition`（`Desktop`/`Core`）确认。执行策略只限制脚本文件与配置加载，不改变 Runspace 内的权限边界；用 `-ExecutionPolicy Bypass` 仅限靶场当前进程，不写注册表/组策略。Windows PowerShell 5.1 读取无 BOM 的 UTF-8 `.ps1` 会按 ANSI 代码页解析，中文注释会乱码甚至导致语法错误，脚本必须以 UTF-8 with BOM 保存。

8. **配置四层优先级与日志/退出码**。配置字段 `mode`、`log_level`、`b64_assembly`、`entry_type`、`entry_method`、`script_text`、`args`、`workers` 按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 脚本内默认表」合并；`<CONFIG_FILE>` 入口按 `-Config` > `CSKF_CONFIG` > 默认 `./cskf.json` 解析，显式指定不存在按 `E_ARG`（1），默认路径不存在跳过 JSON 层并记 WARN；JSON 只接受 UTF-8 无 BOM、顶层对象、无重复键、无尾随内容、≤1 MiB，语法/编码错误归 `E_JSON`（3），字段类型不符归 `E_VERIFY`（3），枚举/范围非法归 `E_ARG`（1），读取被拒归 `E_PERM`（4）。脚本没有 `param()` 块，自己解析 `$args` 以把未知参数、缺值与重复选项统一归 `E_ARG`；`<ARGS>` 的命令行选项写作 `-RunArg`，因为 `-Args`/`$args` 是 PowerShell 脚本的保留写法。

9. **观测面与证据边界**。两种方式都不创建子进程：Sysmon 1（ProcessCreate）只看到宿主 `powershell.exe`/`pwsh.exe` 及其命令行（命令行若带 Base64 或脚本文本会进入字段，建议用环境变量/配置文件注入以减少命令行暴露，但这不改变 PowerShell 自身的事件）。脚本块日志 4104 记录脚本正文（含 `runspacefactory`、`Assembly`、`FromBase64String`、`BeginInvoke` 等组合）以及 `AddScript` 编译的脚本文本；模块日志 4103 在启用时记录模块内命令执行；`.NET` ETW `AssemblyLoad` 事件可见无磁盘路径的内存程序集；AMSI 在 Windows PowerShell 5.1 上扫描脚本块；Sysmon 7 不出现被加载程序集的文件映像。本卡只做文档核对，具体事件号、字段名、规则名与阈值须在目标主机按运行时清单核对并回填。

## 配置、占位符与日志

占位符按 D02 第 2 节与本卡需要选取：`<CONFIG_FILE>`、`<LOG_LEVEL>` 已在 D02 第 2.4 节登记；`<B64_ASSEMBLY>`、`<ENTRY_TYPE>`、`<ENTRY_METHOD>`、`<SCRIPT_TEXT>`、`<ARGS>` 为按 D02 命名规则在卡内声明的业务占位符（其中 `<ENTRY_TYPE>`、`<ENTRY_METHOD>`、`<ARGS>` 与 R-C2X-167 同义复用，`<B64_ASSEMBLY>`、`<SCRIPT_TEXT>` 为本卡新增，跨卡复用前由维护者补登 D02 第 2 节并同步 D18 术语表）。`mode`、`workers` 为卡内专有参数，不扩展 D02 占位符表。

| 占位符 | 类型与默认值（卡内默认，隔离靶场） | JSON 字段 | 环境变量 | 默认值表项 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`-Config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `Defaults.Config` | `-Config` | 可选 JSON 配置入口；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容、路径 ≤260 字符 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `Defaults.LogLevel` | `-LogLevel` | `stderr` JSON Lines 过滤阈值，低于该级别不写；非法值退出 1 |
| `<B64_ASSEMBLY>` | string，默认 `""`（方式一必填）；Base64 文本 ≤8388608 字符，仅 `[A-Za-z0-9+/=]`、长度须为 4 的倍数、填充只在末尾 | `b64_assembly` | `CSKF_B64_ASSEMBLY` | `Defaults.B64Assembly` | `-B64Assembly` | 方式一自编无害程序集的 Base64 编码字节；空串在方式一按 `E_ARG` 拒绝，格式非法按 `E_VERIFY` 拒绝；不把真实程序集字节写入库内 |
| `<ENTRY_TYPE>` | string，默认 `CskfLab.DemoEntry`；1–512 字符，首字符字母或 `_`，其余字母数字、`_`、`.`、`+`、反引号 | `entry_type` | `CSKF_ENTRY_TYPE` | `Defaults.EntryType` | `-EntryType` | 入口类型全名或简单名，传给 `Assembly.GetType`；找不到按 `E_NOT_FOUND`（1） |
| `<ENTRY_METHOD>` | string，默认 `Run`；1–128 字符，首字符字母或 `_`，其余字母数字与 `_`；大小写敏感 | `entry_method` | `CSKF_ENTRY_METHOD` | `Defaults.EntryMethod` | `-EntryMethod` | 静态入口方法名，传给 `Type.GetMethod`；入口须为静态且为 0 参数或 1 个可接收 `string` 的参数 |
| `<SCRIPT_TEXT>` | string，默认 `param($x) Write-Output ("runspace-arg:" + $x)`；1–32768 字符，不含 NUL | `script_text` | `CSKF_SCRIPT_TEXT` | `Defaults.ScriptText` | `-ScriptText` | 方式二 `AddScript` 的脚本文本，仅自编无害脚本；空串或超长按 `E_ARG`（1） |
| `<ARGS>` | string，默认 `cskf-lab`；0–256 字符，非空时仅 `[A-Za-z0-9._:-]` | `args` | `CSKF_ARGS` | `Defaults.Args` | `-RunArg` | 单个字符串参数：方式一作为 `Invoke($null, @(<ARGS>))` 的实参，方式二作为 `AddArgument(<ARGS>)` 的位置参数；命令行写作 `-RunArg`，避免与自动变量 `$args` 冲突 |

卡内专有字段：`mode`（枚举 `selftest`/`assembly`/`runspace`，默认 `selftest`，JSON 字段 `mode`、环境变量 `CSKF_MODE`、命令行 `-Mode`）；`workers`（整数 1–4，默认 `1`，JSON 字段 `workers`、环境变量 `CSKF_WORKERS`、命令行 `-Workers`）；另有开关 `-SelfTest`（等价于强制 `mode=selftest`）与 `-Help`。`./cskf.json`、`CskfLab.DemoEntry`、`Run`、`cskf-lab`、`param($x) Write-Output ("runspace-arg:" + $x)` 均为隔离靶场示例，不含真实地址、凭据与密钥。隔离靶场 `cskf.json` 示例（字段只含本卡用到项，合法 JSON，复制后用 `jq -e . cskf.json` 校验）：

```json
{
  "mode": "selftest",
  "log_level": "INFO",
  "b64_assembly": "",
  "entry_type": "CskfLab.DemoEntry",
  "entry_method": "Run",
  "script_text": "param($x) Write-Output (\"runspace-arg:\" + $x)",
  "args": "cskf-lab",
  "workers": 1
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；默认配置不存在时跳过 JSON 层并记 WARN；JSON 按 RFC 8259 不支持注释与尾随逗号；`b64_assembly` 在库内保持空串，运行时经环境变量或未入库临时配置注入自编程序集。
检测/噪声：读取配置只产生本进程文件读取（显式指定或存在时）；`config.loaded` 只记模式、日志级别、工作单元数、入口类型/方法名、各字段字符数与是否加载 JSON，不打印配置原文、程序集字节或字段值。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `psloader`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`（不适用时省略，不写 `null`）。事件名：`config.default_missing`、`config.unknown_field`、`config.loaded`、`selftest.begin`、`selftest.ok`、`assembly.decode`、`assembly.loaded`、`types.loader_exception`、`entry.invoke`、`entry.returned`、`runspace.opened`、`runspace.begin_invoke`、`runspace.end_invoke`、`runspace.cleanup`、`runspace.gc`、`psloader.done`、`fatal`。

一条虚构的方式二成功流程日志示例（时间戳与字节数均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.101Z","level":"INFO","component":"psloader","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=runspace log_level=INFO workers=2 entry_type=CskfLab.DemoEntry entry_method=Run b64_chars=0 script_chars=42 args_len=9 json_loaded=true explicit=true"}
{"ts":"2026-12-23T08:00:00.102Z","level":"INFO","component":"psloader","event":"runspace.opened","session_id":"","task_id":"","rc":0,"msg":"runspace opened: index=0 apartment=MTA"}
{"ts":"2026-12-23T08:00:00.103Z","level":"INFO","component":"psloader","event":"runspace.opened","session_id":"","task_id":"","rc":0,"msg":"runspace opened: index=1 apartment=MTA"}
{"ts":"2026-12-23T08:00:00.104Z","level":"INFO","component":"psloader","event":"runspace.begin_invoke","session_id":"","task_id":"","rc":0,"msg":"BeginInvoke started: index=0"}
{"ts":"2026-12-23T08:00:00.105Z","level":"INFO","component":"psloader","event":"runspace.begin_invoke","session_id":"","task_id":"","rc":0,"msg":"BeginInvoke started: index=1"}
{"ts":"2026-12-23T08:00:00.118Z","level":"INFO","component":"psloader","event":"runspace.end_invoke","session_id":"","task_id":"","rc":0,"msg":"EndInvoke returned: index=0 items=1 first=runspace-arg:cskf-lab"}
{"ts":"2026-12-23T08:00:00.119Z","level":"INFO","component":"psloader","event":"runspace.end_invoke","session_id":"","task_id":"","rc":0,"msg":"EndInvoke returned: index=1 items=1 first=runspace-arg:cskf-lab"}
{"ts":"2026-12-23T08:00:00.121Z","level":"INFO","component":"psloader","event":"runspace.cleanup","session_id":"","task_id":"","rc":0,"msg":"runspace cleanup completed: disposed=2 gc=1","duration_ms":18}
{"ts":"2026-12-23T08:00:00.122Z","level":"INFO","component":"psloader","event":"psloader.done","session_id":"","task_id":"","rc":0,"msg":"finished: mode=runspace"}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含模式、入口名、结果条数与截断后的首条文本，不含程序集字节、脚本原文、绝对路径、凭据或密钥。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `-Help`；`-SelfTest`/`-Mode selftest` 全部只读检查通过；方式一解码、加载与静态入口调用成功；方式二全部 Runspace 创建、执行与清理成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知/缺值/重复选项或空参数；`-Mode`/`-LogLevel` 非枚举；`-Workers` 越界；配置路径为空、超 260 字符或显式 `-Config`/`CSKF_CONFIG` 文件不存在；方式一 `b64_assembly` 为空；`entry_type`/`entry_method`/`args` 格式非法；`script_text` 为空或超长；入口类型或入口方法不存在 |
| 2 | `E_INTERNAL` | 配置文件读取 I/O 失败（非权限拒绝）；入口方法内部抛出异常（`TargetInvocationException` 解包后）；Runspace 创建/打开/`BeginInvoke`/`EndInvoke` 失败或 `HadErrors`；其他未预期异常兜底（本卡不联网，不产生 `E_NET`/`E_TIMEOUT`） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、尾随内容、超 1 MiB（`E_JSON`）；Base64 非法或解码为空；JSON 字段类型不符；`FileLoadException`、`BadImageFormatException`、`ArgumentException`；入口非静态、参数签名不受支持、方法重载歧义（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件读取被拒（`UnauthorizedAccessException`）；入口调用访问受限（`MethodAccessException`） |

构建：`powershell.exe -NoProfile -Command "$t=$null; $e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path '.\Runspace内存加载.ps1').Path, [ref]$t, [ref]$e); if ($e.Count -gt 0) { $e | ForEach-Object { $_.Message }; exit 1 } else { 'syntax ok'; exit 0 }"`（Windows PowerShell 5.1 内置 `System.Management.Automation.Language.Parser`；跨平台或 PowerShell 7 用 `pwsh 7.4+` 同一命令并把脚本保存为 UTF-8 with BOM；`Manifest` 无第三方依赖，不生成二进制产物）。

校验：`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Runspace内存加载.ps1 -SelfTest`（期望 `stdout` 输出 `self-check ok: mode=selftest ... no_assembly_load=1 no_runspace_open=1 no_script_exec=1`，退出码 0；方式二另跑 `-Mode runspace -ScriptText 'param($x) Write-Output $x' -RunArg cskf-lab -Workers 2`，方式一在注入自编测试程序集 Base64 后跑 `-Mode assembly -B64Assembly <B64_ASSEMBLY> -EntryType <ENTRY_TYPE> -EntryMethod <ENTRY_METHOD> -RunArg <ARGS>`；非法参数退出 1、JSON 或加载/校验失败退出 3、权限拒绝退出 4；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `# Runspace内存加载.ps1 第 n/11 段` 注释行）即得可由 `构建：`/`校验：` 处理的单文件脚本 `Runspace内存加载.ps1`（保存为 UTF-8 with BOM）。第 1 段为文件头、常量与日志；第 2–3 段为严格 JSON 扫描与顶层对象解析；第 4–6 段为配置读取、四层合并与占位符校验；第 7 段为方式一反射内存加载；第 8–9 段为方式二 Runspace 工作单元、并发批次与清理顺序；第 10 段为只读自检；第 11 段为命令行解析、主流程与异常退出码。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向。

### 1. 文件头、运行常量、受控错误与 JSON Lines 日志

本段给出 `Runspace内存加载.ps1` 的用途与边界注释、D02 退出码常量、上限与隔离靶场默认值表、受控异常 `CardError`，以及 `Get-LevelNumber`、`ConvertTo-JsonString`、`Write-JsonLog` 三个日志辅助。PowerShell 没有编译期字符串宏，`$script:Defaults` 表承载 D02 第 2 节 `CSKF_<NAME>_DEFAULT` 语义的最低优先级层；日志在配置合并前先以 INFO 阈值工作，保证配置失败时仍能输出 `fatal`。

```powershell
# Runspace内存加载.ps1 第 1/11 段：文件头、运行常量、受控错误与 JSON Lines 日志
# ============================================================================
# R-C2X-172 PowerShell Runspace/反射内存加载（单文件、无第三方依赖、仅隔离靶场）
# 用途：
#   方式一 反射内存加载：Base64 → [Reflection.Assembly]::Load(byte[]) →
#          GetType(<ENTRY_TYPE>) → GetMethod(<ENTRY_METHOD>).Invoke($null, @(<ARGS>))
#   方式二 Runspace 并发执行：[powershell]::Create() → [runspacefactory]::CreateRunspace()
#          → ApartmentState='MTA' → Open() → AddScript(<SCRIPT_TEXT>).AddArgument(<ARGS>)
#          → BeginInvoke()/EndInvoke()，同进程多线程并发、不创建新进程
#   清理顺序：$ps.Dispose() → $rs.Close() → $rs.Dispose() →
#          [GC]::Collect() → [GC]::WaitForPendingFinalizers()
# 前提：Windows 10/11 x64，PowerShell 5.1 或 7.4+；仅加载/执行自编无害内容；
#       不联网、不写磁盘、不落盘 DLL、不创建子进程、无需管理员。
# 输出：stdout 仅帮助与自检摘要；stderr 为 D02 第 4 节 JSON Lines；退出码 0–4。
# 编码：保存为 UTF-8 with BOM，Windows PowerShell 5.1 才能正确读取中文注释。
# ============================================================================

# D02 第 5.1 节退出码分类：0 成功；1 参数/未找到；2 内部错误；3 校验失败；4 权限不足。
$script:RcOk = 0
$script:RcArg = 1
$script:RcInternal = 2
$script:RcVerify = 3
$script:RcPerm = 4

# 上限常量：配置 1 MiB、Base64 文本 ≤8 MiB、脚本文本 ≤32768 字符、
# 类型名 ≤512、方法名 ≤128、参数文本 ≤256、并发 Runspace 1–4。
$script:MaxConfigBytes = 1048576
$script:MaxB64Chars = 8388608
$script:MaxScriptChars = 32768
$script:MaxTypeChars = 512
$script:MaxMethodChars = 128
$script:MaxArgChars = 256
$script:MaxWorkers = 4

# 隔离靶场默认值表：承载 D02 第 2 节 CSKF_<NAME>_DEFAULT 语义的最低优先级层；
# 仅示例值，不含真实地址、令牌、凭据与程序集字节。
$script:Defaults = @{
    Config      = './cskf.json'
    Mode        = 'selftest'
    LogLevel    = 'INFO'
    B64Assembly = ''
    EntryType   = 'CskfLab.DemoEntry'
    EntryMethod = 'Run'
    ScriptText  = 'param($x) Write-Output ("runspace-arg:" + $x)'
    Args        = 'cskf-lab'
    Workers     = '1'
}

# 日志阈值：0=DEBUG 1=INFO 2=WARN 3=ERROR；配置合并完成前固定 INFO。
$script:LogThreshold = 1

# CardError：受控异常，携带 D02 退出码、E_* 短码与短原因；入口统一写 fatal 日志。
class CardError : System.Exception {
    [int]$Code
    [string]$ShortCode
    [string]$Detail
    CardError([int]$code, [string]$shortCode, [string]$detail) : base($detail) {
        $this.Code = $code
        $this.ShortCode = $shortCode
        $this.Detail = $detail
    }
}

# Get-LevelNumber：把级别名映射为 0..3 阈值；未知名称返回 -1，供配置校验判 E_ARG。
function Get-LevelNumber {
    param([string]$LevelName)
    switch -Exact ($LevelName) {
        'DEBUG' { return 0 }
        'INFO'  { return 1 }
        'WARN'  { return 2 }
        'ERROR' { return 3 }
        default { return -1 }
    }
}

# ConvertTo-JsonString：按 RFC 8259 转义字符串内容（不含外层引号）；
# 控制字符写 \uXXXX 或短转义，中文等非 ASCII 字符原样保留，由 stderr 按 UTF-8 输出。
function ConvertTo-JsonString {
    param([AllowNull()][string]$Text)
    if ($null -eq $Text) { $Text = '' }
    $sb = New-Object System.Text.StringBuilder
    [void]$sb.Append('"')
    for ($i = 0; $i -lt $Text.Length; $i++) {
        $ch = $Text[$i]
        $code = [int]$ch
        # 引号与反斜杠需要转义；CR/LF/TAB 用短转义，其余 C0 控制字符用 \uXXXX
        if ($code -eq 34) { [void]$sb.Append('\"') }
        elseif ($code -eq 92) { [void]$sb.Append('\\') }
        elseif ($code -eq 10) { [void]$sb.Append('\n') }
        elseif ($code -eq 13) { [void]$sb.Append('\r') }
        elseif ($code -eq 9) { [void]$sb.Append('\t') }
        elseif ($code -lt 0x20) { [void]$sb.Append('\u' + $code.ToString('x4')) }
        else { [void]$sb.Append($ch) }
    }
    [void]$sb.Append('"')
    return $sb.ToString()
}

# Write-JsonLog：向 stderr 写一条 D02 第 4 节 JSON Lines；固定字段必出，可选字段
# 不适用时省略；msg/err 去换行并截断到 256 字符；写失败不影响业务与退出码。
function Write-JsonLog {
    param(
        [string]$Level,
        [string]$Event,
        [int]$Rc,
        [string]$Message,
        [AllowNull()][string]$Err = $null,
        [long]$Bytes = -1,
        [long]$DurationMs = -1
    )
    # 阈值过滤：低于当前级别的日志直接丢弃；组件名固定 psloader，session_id/task_id 恒空串
    $levelNum = Get-LevelNumber -LevelName $Level
    if ($levelNum -lt $script:LogThreshold) { return }
    if ($null -eq $Message) { $Message = '' }
    $Message = ($Message -replace '[\r\n\t]+', ' ')
    if ($Message.Length -gt 256) { $Message = $Message.Substring(0, 256) }
    $ts = [DateTime]::UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss.fff'Z'", [System.Globalization.CultureInfo]::InvariantCulture)
    # 固定字段顺序对齐 D02 4.1：ts/level/component/event/session_id/task_id/rc/msg
    $line = ('{"ts":' + (ConvertTo-JsonString $ts) +
             ',"level":' + (ConvertTo-JsonString $Level) +
             ',"component":"psloader","event":' + (ConvertTo-JsonString $Event) +
             ',"session_id":"","task_id":"","rc":' + $Rc +
             ',"msg":' + (ConvertTo-JsonString $Message))
    if ($null -ne $Err -and $Err.Length -gt 0) {
        $Err = ($Err -replace '[\r\n\t]+', ' ')
        if ($Err.Length -gt 256) { $Err = $Err.Substring(0, 256) }
        $line += ',"err":' + (ConvertTo-JsonString $Err)
    }
    if ($Bytes -ge 0) { $line += ',"bytes":' + $Bytes }
    if ($DurationMs -ge 0) { $line += ',"duration_ms":' + $DurationMs }
    $line += '}'
    try {
        [Console]::Error.WriteLine($line)
        [Console]::Error.Flush()
    } catch {
        # stderr 被关闭或重定向失败时忽略，不影响业务与退出码
    }
}
```
条件：见卡头前提；本段另需 `stderr` 可写，PowerShell 5.1/7.4+ 均支持 `class` 与 `::new`；日志阈值在配置合并后更新。
检测/噪声：无独立行为，随主流程（配置、自检、方式一与方式二各阶段）触发；`Write-JsonLog` 只产生本程序自有的 `stderr` JSON Lines，不是系统遥测，不含配置原文、程序集字节、脚本原文或密钥。

### 2. JSON 游标与标量解析（字符串、数字、字面量）

本段实现 `JsonCursor`：为配置 JSON 提供单遍字符游标，`SkipWs` 只接受 RFC 8259 的四种空白，`ReadString` 解码转义与 UTF-16 代理对并拒绝原始控制字符、非法转义和孤立代理，`ReadNumber` 校验禁止前导零的数字语法，`MatchLiteral` 大小写敏感匹配 `true`/`false`/`null`。失败统一置 `Ok = $false` 并返回 `$null`/`$false`，由第 3 段与第 4 段归 `E_JSON`。

```powershell
# Runspace内存加载.ps1 第 2/11 段：JSON 游标与标量解析（字符串、数字、字面量）
# JsonCursor：维护 UTF-16 文本游标；Ok=$false 表示当前扫描失败，调用方不再继续。
# 只接受 RFC 8259 语法；拒绝 BOM（读取配置时检查）、控制字符、非法转义与孤立代理。
class JsonCursor {
    [string]$Text
    [int]$Pos
    [bool]$Ok
    [string]$Kind
    [string]$ScalarText

    JsonCursor([string]$text) {
        $this.Text = $text
        $this.Pos = 0
        $this.Ok = $true
        $this.Kind = ''
        $this.ScalarText = ''
    }

    [void] SkipWs() {
        # 仅跳过空格(32)、制表(9)、LF(10)、CR(13) 四种 JSON 空白
        while ($this.Pos -lt $this.Text.Length) {
            $c = [int]$this.Text[$this.Pos]
            if ($c -eq 32 -or $c -eq 9 -or $c -eq 10 -or $c -eq 13) { $this.Pos++ } else { break }
        }
    }

    [void] Fail() { $this.Ok = $false }

    [int] ReadHex4() {
        # 读取 4 位十六进制码元；不足 4 位或遇非十六进制字符返回 -1 并置失败
        if ($this.Pos + 4 -gt $this.Text.Length) { $this.Fail(); return -1 }
        $v = 0
        for ($k = 0; $k -lt 4; $k++) {
            $code = [int]$this.Text[$this.Pos]
            $this.Pos++
            $d = -1
            if ($code -ge 48 -and $code -le 57) { $d = $code - 48 }        # 0-9
            elseif ($code -ge 97 -and $code -le 102) { $d = $code - 87 }    # a-f
            elseif ($code -ge 65 -and $code -le 70) { $d = $code - 55 }     # A-F
            if ($d -lt 0) { $this.Fail(); return -1 }
            $v = ($v * 16) + $d
        }
        return $v
    }

    [string] ReadString() {
        # 读取并解码以双引号起始的字符串；闭合引号返回文本，失败返回 $null
        if ($this.Pos -ge $this.Text.Length -or [int]$this.Text[$this.Pos] -ne 34) { $this.Fail(); return $null }
        $this.Pos++
        $sb = New-Object System.Text.StringBuilder
        while ($this.Pos -lt $this.Text.Length) {
            $ch = $this.Text[$this.Pos]
            $this.Pos++
            $code = [int]$ch
            if ($code -eq 34) { $this.Kind = 'string'; $this.ScalarText = $sb.ToString(); return $this.ScalarText }
            # 未转义的 C0 控制字符（含裸换行与制表）在 RFC 8259 中非法
            if ($code -lt 0x20) { $this.Fail(); return $null }
            if ($code -ne 92) { [void]$sb.Append($ch); continue }
            if ($this.Pos -ge $this.Text.Length) { $this.Fail(); return $null }
            $esc = [string]$this.Text[$this.Pos]
            $this.Pos++
            # 依次处理八个单字符转义；-ceq 保证大小写敏感
            if ($esc -ceq '"') { [void]$sb.Append([char]34) }
            elseif ($esc -ceq '\') { [void]$sb.Append([char]92) }
            elseif ($esc -ceq '/') { [void]$sb.Append([char]47) }
            elseif ($esc -ceq 'b') { [void]$sb.Append([char]8) }
            elseif ($esc -ceq 'f') { [void]$sb.Append([char]12) }
            elseif ($esc -ceq 'n') { [void]$sb.Append([char]10) }
            elseif ($esc -ceq 'r') { [void]$sb.Append([char]13) }
            elseif ($esc -ceq 't') { [void]$sb.Append([char]9) }
            elseif ($esc -ceq 'u') {
                $cp = $this.ReadHex4()
                if (-not $this.Ok) { return $null }
                if ($cp -ge 0xD800 -and $cp -le 0xDBFF) {
                    # 高代理后必须紧跟 \u 低代理，否则拒绝孤立高代理
                    if ($this.Pos + 2 -gt $this.Text.Length) { $this.Fail(); return $null }
                    if ([int]$this.Text[$this.Pos] -ne 92 -or [int]$this.Text[$this.Pos + 1] -ne 117) { $this.Fail(); return $null }
                    $this.Pos += 2
                    $lo = $this.ReadHex4()
                    if (-not $this.Ok) { return $null }
                    if ($lo -lt 0xDC00 -or $lo -gt 0xDFFF) { $this.Fail(); return $null }
                    $cp = 0x10000 + (($cp - 0xD800) * 1024) + ($lo - 0xDC00)
                } elseif ($cp -ge 0xDC00 -and $cp -le 0xDFFF) {
                    # 孤立低代理直接非法
                    $this.Fail(); return $null
                }
                [void]$sb.Append([char]::ConvertFromUtf32($cp))
            } else { $this.Fail(); return $null }
        }
        $this.Fail()
        return $null
    }

    [bool] ReadNumber() {
        # 校验 RFC 8259 数字语法并保存原文；禁止前导零、拒绝无数字的小数/指数
        $start = $this.Pos
        if ($this.Pos -lt $this.Text.Length -and [int]$this.Text[$this.Pos] -eq 45) { $this.Pos++ }  # 可选负号
        if ($this.Pos -ge $this.Text.Length) { $this.Fail(); return $false }
        $c = [int]$this.Text[$this.Pos]
        if ($c -eq 48) { $this.Pos++ }                                                      # 单个 0
        elseif ($c -ge 49 -and $c -le 57) {
            # 1-9 开头后可跟任意数字；0 开头后不允许再跟数字（拒绝前导零）
            while ($this.Pos -lt $this.Text.Length -and [int]$this.Text[$this.Pos] -ge 48 -and [int]$this.Text[$this.Pos] -le 57) { $this.Pos++ }
        } else { $this.Fail(); return $false }
        if ($this.Pos -lt $this.Text.Length -and [int]$this.Text[$this.Pos] -eq 46) {          # 小数点
            $this.Pos++
            $digits = 0
            while ($this.Pos -lt $this.Text.Length -and [int]$this.Text[$this.Pos] -ge 48 -and [int]$this.Text[$this.Pos] -le 57) { $this.Pos++; $digits++ }
            if ($digits -eq 0) { $this.Fail(); return $false }
        }
        if ($this.Pos -lt $this.Text.Length -and ([int]$this.Text[$this.Pos] -eq 101 -or [int]$this.Text[$this.Pos] -eq 69)) {  # e/E
            $this.Pos++
            if ($this.Pos -lt $this.Text.Length -and ([int]$this.Text[$this.Pos] -eq 43 -or [int]$this.Text[$this.Pos] -eq 45)) { $this.Pos++ }
            $digits = 0
            while ($this.Pos -lt $this.Text.Length -and [int]$this.Text[$this.Pos] -ge 48 -and [int]$this.Text[$this.Pos] -le 57) { $this.Pos++; $digits++ }
            if ($digits -eq 0) { $this.Fail(); return $false }
        }
        $this.Kind = 'number'
        $this.ScalarText = $this.Text.Substring($start, $this.Pos - $start)
        return $true
    }

    [bool] MatchLiteral([string]$literal, [string]$kind) {
        # 大小写敏感匹配 true/false/null，成功后记录 Kind 与原文
        if ($this.Pos + $literal.Length -gt $this.Text.Length) { $this.Fail(); return $false }
        if ($this.Text.Substring($this.Pos, $literal.Length) -cne $literal) { $this.Fail(); return $false }
        $this.Pos += $literal.Length
        $this.Kind = $kind
        $this.ScalarText = $literal
        return $true
    }
}
```
条件：本段为纯内存字符扫描，输入为第 4 段已去除 BOM、已按严格 UTF-8 解码且 ≤1 MiB 的配置文本；不访问文件、环境变量或系统 API。
检测/噪声：无独立行为，随主流程（配置读取）触发；不产生文件、进程、脚本块或 PowerShell 日志事件。

### 3. 顶层对象解析器（对象、数组、值与入口）

本段实现 `MiniJsonParser`：组合 `JsonCursor`，以递归下降校验对象、数组、字符串、字面量与数字，拒绝任意层级的重复键（使用 `Ordinal` 比较器保证键名大小写敏感）、尾随逗号与超过 24 层的嵌套；顶层对象把每个键映射为 `@{ kind; text }` 供第 4–5 段合并时检查类型，入口要求顶层必须是对象且解析后只允许空白（拒绝尾随内容）。

```powershell
# Runspace内存加载.ps1 第 3/11 段：顶层对象解析器（对象、数组、值与入口）
# MiniJsonParser 持有 JsonCursor；顶层对象把每个键映射到 @{ kind; text }，
# 任意层级拒绝重复键、尾随逗号与超过 24 层的嵌套，入口拒绝尾随内容。
class MiniJsonParser {
    [JsonCursor]$C
    [int]$Depth
    [bool]$TopIsObject
    [object]$Top

    MiniJsonParser([string]$text) {
        $this.C = [JsonCursor]::new($text)
        $this.Depth = 0
        $this.TopIsObject = $false
        # 使用 Ordinal 比较器，键名大小写敏感；重复键按 E_JSON 拒绝
        $this.Top = [System.Collections.Generic.Dictionary[string,object]]::new([System.StringComparer]::Ordinal)
    }

    [bool] ParseArray() {
        # 校验数组语法；元素只做语法校验不保留，空数组允许
        $this.C.Pos++  # 跳过 '['
        $this.C.SkipWs()
        if ($this.C.Pos -lt $this.C.Text.Length -and [int]$this.C.Text[$this.C.Pos] -eq 93) { $this.C.Pos++; return $true }
        while ($this.C.Ok) {
            # 每个元素必须能被 ParseValue 完整解析，失败立即返回
            if (-not $this.ParseValue()) { return $false }
            $this.C.SkipWs()
            if ($this.C.Pos -ge $this.C.Text.Length) { $this.C.Fail(); return $false }
            $c = [int]$this.C.Text[$this.C.Pos]
            if ($c -eq 44) { $this.C.Pos++; $this.C.SkipWs(); continue }   # ',' 后继续下一元素
            if ($c -eq 93) { $this.C.Pos++; return $true }                  # ']' 结束数组
            $this.C.Fail()
            return $false
        }
        return $false
    }

    [bool] ParseObject([bool]$isTop) {
        # 解析对象并拒绝重复键；顶层收集键的 kind/text 供配置合并使用
        $this.C.Pos++  # 跳过 '{'
        $this.C.SkipWs()
        $seen = [System.Collections.Generic.Dictionary[string,bool]]::new([System.StringComparer]::Ordinal)
        if ($this.C.Pos -lt $this.C.Text.Length -and [int]$this.C.Text[$this.C.Pos] -eq 125) {
            # 空对象 {} 合法；顶层同样标记 TopIsObject
            $this.C.Pos++
            if ($isTop) { $this.TopIsObject = $true }
            return $true
        }
        while ($this.C.Ok) {
            $this.C.SkipWs()
            # 键必须是 JSON 字符串；重复键（含大小写不同的同名键）直接拒绝
            $key = $this.C.ReadString()
            if (-not $this.C.Ok -or $null -eq $key) { $this.C.Fail(); return $false }
            if ($seen.ContainsKey($key)) { $this.C.Fail(); return $false }
            $seen[$key] = $true
            $this.C.SkipWs()
            # 键后必须是冒号，缺冒号或提前结束均判语法错误
            if ($this.C.Pos -ge $this.C.Text.Length -or [int]$this.C.Text[$this.C.Pos] -ne 58) { $this.C.Fail(); return $false }
            $this.C.Pos++  # 跳过 ':'
            $this.C.SkipWs()
            if (-not $this.ParseValue()) { return $false }
            if ($isTop) {
                # 顶层记录 kind 与 text；容器值记 container，字段类型校验时按 E_VERIFY 拒绝
                $this.Top[$key] = @{ kind = $this.C.Kind; text = $this.C.ScalarText }
            }
            $this.C.SkipWs()
            if ($this.C.Pos -ge $this.C.Text.Length) { $this.C.Fail(); return $false }
            $c = [int]$this.C.Text[$this.C.Pos]
            if ($c -eq 44) { $this.C.Pos++; $this.C.SkipWs(); continue }    # ',' 继续下一键值对
            if ($c -eq 125) { $this.C.Pos++; if ($isTop) { $this.TopIsObject = $true }; return $true }  # '}' 结束
            $this.C.Fail()
            return $false
        }
        return $false
    }

    [bool] ParseValue() {
        # 按首字符分派到对象、数组、字符串、字面量或数字；嵌套深度上限 24 防栈耗尽
        if ($this.Depth -ge 24) { $this.C.Fail(); return $false }
        $this.Depth++
        $this.C.SkipWs()
        $ok = $false
        if ($this.C.Pos -ge $this.C.Text.Length) { $this.C.Fail(); $this.Depth--; return $false }
        $c = [int]$this.C.Text[$this.C.Pos]
        if ($c -eq 123) {
            # 嵌套对象：解析后把当前值类型标记为 container
            $ok = $this.ParseObject($false)
            $this.C.Kind = 'container'; $this.C.ScalarText = ''
        } elseif ($c -eq 91) {
            # 数组：同样只在本层标记 container
            $ok = $this.ParseArray()
            $this.C.Kind = 'container'; $this.C.ScalarText = ''
        } elseif ($c -eq 34) {
            # 字符串：ReadString 内部已写入 Kind/ScalarText
            [void]$this.C.ReadString()
            $ok = $this.C.Ok
        } elseif ($c -eq 116) {
            $ok = $this.C.MatchLiteral('true', 'bool')
        } elseif ($c -eq 102) {
            $ok = $this.C.MatchLiteral('false', 'bool')
        } elseif ($c -eq 110) {
            $ok = $this.C.MatchLiteral('null', 'null')
        } else {
            # 其余首字符按数字处理；非法字符由 ReadNumber 置失败
            $ok = $this.C.ReadNumber()
        }
        if (-not $ok) { $this.C.Fail() }
        $this.Depth--
        return $ok
    }

    [bool] Parse() {
        # 入口：跳空白后必须是顶层对象，解析后只允许空白，拒绝尾随内容
        $this.C.SkipWs()
        if ($this.C.Pos -ge $this.C.Text.Length -or [int]$this.C.Text[$this.C.Pos] -ne 123) { $this.C.Fail(); return $false }
        if (-not $this.ParseObject($true)) { return $false }
        $this.C.SkipWs()
        if ($this.C.Pos -ne $this.C.Text.Length) { $this.C.Fail(); return $false }
        return $this.TopIsObject
    }
}
```
条件：本段仅做内存解析，不加载程序集、不创建 Runspace；`Top` 使用 `Ordinal` 比较器，顶层键名大小写敏感；解析失败由第 4 段统一归 `E_JSON`（3）并记 `fatal`。
检测/噪声：无独立行为，随主流程（配置读取）触发；不产生系统遥测事件；失败路径只输出本程序自产的 `fatal` JSON Lines。

### 4. 配置路径、严格 UTF-8 读取与单字段合并

本段实现 `Get-ConfigPath`（`-Config` > `CSKF_CONFIG` > `./cskf.json`，区分显式/默认来源）、`Read-ConfigFile`（存在性检查、≤1 MiB、拒绝 UTF-8 BOM、用 `throwOnInvalidBytes` 的 `UTF8Encoding` 严格解码、调用 `MiniJsonParser` 校验、默认缺失记 WARN 并跳过）、以及 `Get-MergedString` 与 `Get-MergedInt` 两个四层合并原语（命令行 > 环境变量 > JSON 字段 > 默认表；JSON 字段类型不符归 `E_VERIFY`，整数解析失败归 `E_VERIFY`）。

```powershell
# Runspace内存加载.ps1 第 4/11 段：配置路径、严格 UTF-8 读取与单字段合并
# Get-ConfigPath：按 -Config > CSKF_CONFIG > 默认 ./cskf.json 解析入口，
# 返回 @{ Path; Explicit }；显式指定时文件不存在按 E_ARG(1) 拒绝。
function Get-ConfigPath {
    param([hashtable]$Cli)
    if ($Cli.ContainsKey('config')) {
        $path = [string]$Cli['config']
        if ([string]::IsNullOrEmpty($path)) { throw [CardError]::new(1, 'E_ARG', 'config path is empty') }
        return @{ Path = $path; Explicit = $true }
    }
    $envPath = [Environment]::GetEnvironmentVariable('CSKF_CONFIG')
    # 环境变量非空即视为显式配置，文件不存在按 E_ARG 而不是跳过
    if (-not [string]::IsNullOrEmpty($envPath)) {
        return @{ Path = $envPath; Explicit = $true }
    }
    return @{ Path = $script:Defaults.Config; Explicit = $false }
}

# Read-ConfigFile：读取并严格校验 JSON 配置；只接受 UTF-8 无 BOM、顶层对象、
# 合法语法、无重复键与尾随内容、≤1 MiB；不打印配置内容与字段值。
# 失败分支：显式缺失 E_ARG(1)、读取被拒 E_PERM(4)、其他 I/O 失败 E_INTERNAL(2)、
# 编码/语法/超限 E_JSON(3)；成功时通过 [ref] 回传 JsonLoaded=$true 并返回 Top 字典。
function Read-ConfigFile {
    param([string]$Path, [bool]$Explicit, [ref]$JsonLoaded)
    $JsonLoaded.Value = $false
    if ([string]::IsNullOrEmpty($Path)) { throw [CardError]::new(1, 'E_ARG', 'config path is empty') }
    if ($Path.Length -gt 260) { throw [CardError]::new(1, 'E_ARG', 'config path exceeds 260 chars') }
    if ($Path.IndexOf([char]0) -ge 0) { throw [CardError]::new(1, 'E_ARG', 'config path contains NUL') }
    if (-not [System.IO.File]::Exists($Path)) {
        # 默认路径不存在时跳过文件层，仅记 WARN；显式路径缺失直接 E_ARG
        if ($Explicit) { throw [CardError]::new(1, 'E_ARG', 'explicit config file not found') }
        Write-JsonLog -Level 'WARN' -Event 'config.default_missing' -Rc 0 -Message 'default config missing; skipped JSON layer'
        return $null
    }
    [byte[]]$bytes = $null
    try {
        $bytes = [System.IO.File]::ReadAllBytes($Path)
    } catch [System.UnauthorizedAccessException] {
        throw [CardError]::new(4, 'E_PERM', 'config read denied')
    } catch [System.IO.IOException] {
        throw [CardError]::new(2, 'E_INTERNAL', 'config read failed: ' + $_.Exception.GetType().Name)
    } catch [System.ArgumentException] {
        throw [CardError]::new(1, 'E_ARG', 'config path invalid')
    }
    if ($bytes.Length -gt $script:MaxConfigBytes) { throw [CardError]::new(3, 'E_JSON', 'config exceeds 1 MiB') }
    if ($bytes.Length -eq 0) { throw [CardError]::new(3, 'E_JSON', 'config is empty') }
    # UTF-8 BOM（EF BB BF）在文件层直接拒绝，不当作空白跳过
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        throw [CardError]::new(3, 'E_JSON', 'config has UTF-8 BOM')
    }
    $text = $null
    try {
        # throwOnInvalidBytes=$true：遇非法 UTF-8 序列立即抛异常，由上层归 E_JSON
        $strict = [System.Text.UTF8Encoding]::new($false, $true)
        $text = $strict.GetString($bytes)
    } catch {
        throw [CardError]::new(3, 'E_JSON', 'config is not valid UTF-8')
    }
    $parser = [MiniJsonParser]::new($text)
    if (-not $parser.Parse()) { throw [CardError]::new(3, 'E_JSON', 'config JSON invalid or top-level not object') }
    $JsonLoaded.Value = $true
    return $parser.Top
}

# Get-MergedString：按 命令行 > CSKF_* 环境变量 > JSON 字符串字段 > 默认值合并；
# JSON 字段类型不是 string 时抛 E_VERIFY(3)；CLI 出现即覆盖（可为空串），环境变量空串视为未设置。
function Get-MergedString {
    param([hashtable]$Cli, [string]$CliKey, [object]$Json, [string]$JsonKey, [string]$EnvName, [string]$DefaultValue)
    if ($null -ne $CliKey -and $Cli.ContainsKey($CliKey)) { return [string]$Cli[$CliKey] }
    $envValue = [Environment]::GetEnvironmentVariable($EnvName)
    if (-not [string]::IsNullOrEmpty($envValue)) { return $envValue }
    if ($null -ne $Json -and $Json.ContainsKey($JsonKey)) {
        $entry = $Json[$JsonKey]
        if ($entry.kind -ne 'string') { throw [CardError]::new(3, 'E_VERIFY', ('json field must be a string: ' + $JsonKey)) }
        return [string]$entry.text
    }
    return $DefaultValue
}

# Get-MergedInt：合并整数字段（workers）；JSON 必须为 number 且能被整数解析，
# 类型不符或非整数抛 E_VERIFY(3)；范围越界由第 5 段按 E_ARG(1) 拒绝。
function Get-MergedInt {
    param([hashtable]$Cli, [string]$CliKey, [object]$Json, [string]$JsonKey, [string]$EnvName, [int]$DefaultValue)
    $raw = $null
    if ($Cli.ContainsKey($CliKey)) { $raw = [string]$Cli[$CliKey] }
    else {
        $envValue = [Environment]::GetEnvironmentVariable($EnvName)
        if (-not [string]::IsNullOrEmpty($envValue)) { $raw = $envValue }
        elseif ($null -ne $Json -and $Json.ContainsKey($JsonKey)) {
            $entry = $Json[$JsonKey]
            if ($entry.kind -ne 'number') { throw [CardError]::new(3, 'E_VERIFY', ('json field must be a number: ' + $JsonKey)) }
            $raw = [string]$entry.text
        }
    }
    if ($null -eq $raw) { return $DefaultValue }
    $n = 0
    # 固定 InvariantCulture 与 AllowLeadingSign，避免区域设置影响整数解析
    $styles = [System.Globalization.NumberStyles]::AllowLeadingSign
    if (-not [int]::TryParse($raw, $styles, [System.Globalization.CultureInfo]::InvariantCulture, [ref]$n)) {
        throw [CardError]::new(3, 'E_VERIFY', ('value must be an integer: ' + $JsonKey))
    }
    return $n
}
```
条件：见卡头前提；本段只读取一个可选 JSON 文件，不联网、不写文件；显式 `-Config`/`CSKF_CONFIG` 缺失退出 1，读取被拒退出 4，默认缺失记 `config.default_missing` 并跳过 JSON 层。
检测/噪声：配置文件存在时产生本进程一次文件读取（PowerShell 自身还会产生按需的模块与脚本块日志）；`config.default_missing` 为 WARN 自产日志，`msg` 不含路径与配置内容。

### 5. 四层配置合并与枚举/范围校验

本段实现 `Merge-Config`：先取配置路径并读取 JSON，统计未知字段（只记一次 `config.unknown_field` WARN，不打印字段名与值），再依次合并 `mode`、`log_level`、`b64_assembly`、`entry_type`、`entry_method`、`script_text`、`args`、`workers`；随后校验模式枚举、日志级别枚举与工作单元范围（非法归 `E_ARG`）。`-SelfTest` 开关在此把最终模式强制改为 `selftest`，返回有序哈希表供主流程使用。

```powershell
# Runspace内存加载.ps1 第 5/11 段：四层配置合并与枚举/范围校验
# Merge-Config：执行 命令行 > CSKF_* 环境变量 > JSON 字段 > 默认表 的合并，
# 校验模式/日志级别枚举与 workers 范围；未知 JSON 字段只记一次 WARN；
# 返回 [ordered] 哈希表（Mode/LogLevel/B64Assembly/EntryType/EntryMethod/
# ScriptText/Args/Workers/ConfigPath/ConfigExplicit/JsonLoaded）。
function Merge-Config {
    param([hashtable]$Cli)
    $pathInfo = Get-ConfigPath -Cli $Cli
    $jsonLoaded = $false
    $json = Read-ConfigFile -Path $pathInfo.Path -Explicit $pathInfo.Explicit -JsonLoaded ([ref]$jsonLoaded)
    if ($null -ne $json) {
        # 已知字段集合；未知字段只记数量，不打印字段名与值（避免泄露配置内容）
        $known = @('mode', 'log_level', 'b64_assembly', 'entry_type', 'entry_method', 'script_text', 'args', 'workers')
        $unknown = 0
        foreach ($k in $json.Keys) {
            if ($known -notcontains $k) { $unknown++ }
        }
        if ($unknown -gt 0) {
            Write-JsonLog -Level 'WARN' -Event 'config.unknown_field' -Rc 0 -Message ("ignored unknown config field(s): count=$unknown")
        }
    }
    # 逐字段四层合并：CLI 键为小写（解析阶段已统一），环境变量名与 JSON 字段名按 D02 约定
    $mode = Get-MergedString -Cli $Cli -CliKey 'mode' -Json $json -JsonKey 'mode' -EnvName 'CSKF_MODE' -DefaultValue $script:Defaults.Mode
    $logLevel = Get-MergedString -Cli $Cli -CliKey 'loglevel' -Json $json -JsonKey 'log_level' -EnvName 'CSKF_LOG_LEVEL' -DefaultValue $script:Defaults.LogLevel
    $b64 = Get-MergedString -Cli $Cli -CliKey 'b64assembly' -Json $json -JsonKey 'b64_assembly' -EnvName 'CSKF_B64_ASSEMBLY' -DefaultValue $script:Defaults.B64Assembly
    $entryType = Get-MergedString -Cli $Cli -CliKey 'entrytype' -Json $json -JsonKey 'entry_type' -EnvName 'CSKF_ENTRY_TYPE' -DefaultValue $script:Defaults.EntryType
    $entryMethod = Get-MergedString -Cli $Cli -CliKey 'entrymethod' -Json $json -JsonKey 'entry_method' -EnvName 'CSKF_ENTRY_METHOD' -DefaultValue $script:Defaults.EntryMethod
    $scriptText = Get-MergedString -Cli $Cli -CliKey 'scripttext' -Json $json -JsonKey 'script_text' -EnvName 'CSKF_SCRIPT_TEXT' -DefaultValue $script:Defaults.ScriptText
    $argValue = Get-MergedString -Cli $Cli -CliKey 'runarg' -Json $json -JsonKey 'args' -EnvName 'CSKF_ARGS' -DefaultValue $script:Defaults.Args
    $workers = Get-MergedInt -Cli $Cli -CliKey 'workers' -Json $json -JsonKey 'workers' -EnvName 'CSKF_WORKERS' -DefaultValue ([int]$script:Defaults.Workers)
    # 枚举与范围校验：非法值统一归参数错误 E_ARG(1)
    if ($mode -notin @('selftest', 'assembly', 'runspace')) { throw [CardError]::new(1, 'E_ARG', 'mode must be selftest|assembly|runspace') }
    if ($logLevel -notin @('DEBUG', 'INFO', 'WARN', 'ERROR')) { throw [CardError]::new(1, 'E_ARG', 'log_level must be DEBUG|INFO|WARN|ERROR') }
    if ($workers -lt 1 -or $workers -gt $script:MaxWorkers) { throw [CardError]::new(1, 'E_ARG', ('workers out of range 1..' + $script:MaxWorkers)) }
    # -SelfTest 优先级最高，等价于强制只读自检模式
    if ($Cli.ContainsKey('selftest')) { $mode = 'selftest' }
    return [ordered]@{
        Mode           = $mode
        LogLevel       = $logLevel
        B64Assembly    = $b64
        EntryType      = $entryType
        EntryMethod    = $entryMethod
        ScriptText     = $scriptText
        Args           = $argValue
        Workers        = $workers
        ConfigPath     = $pathInfo.Path
        ConfigExplicit = $pathInfo.Explicit
        JsonLoaded     = $jsonLoaded
    }
}
```
条件：见卡头前提；JSON 字段类型不符（如 `log_level` 为数字）退出 3（`E_VERIFY`）；`mode`/`log_level` 非枚举或 `workers` 越界退出 1（`E_ARG`）；未知字段只记一次 WARN 且不打印字段名与值。
检测/噪声：无新增系统事件；`config.unknown_field` 为本程序自产 WARN 日志，字段名与值均不写入日志。

### 6. 占位符格式校验与按模式断言

本段实现 5 个占位符校验函数与 `Assert-ModeInputs`：`Test-Base64Text` 用锚定正则与长度倍数校验 Base64（不分配解码缓冲），`Test-EntryType`/`Test-EntryMethod` 用大小写敏感正则限制类型名与方法名，`Test-ArgText` 允许空串或 `[A-Za-z0-9._:-]` 的 1–256 字符，`Test-ScriptText` 限制 1–32768 字符且不含 NUL；`Assert-ModeInputs` 按当前模式断言必填项与格式，方式一缺 `b64_assembly` 归 `E_ARG`、Base64 非法归 `E_VERIFY`，方式二脚本为空或超长归 `E_ARG`。

```powershell
# Runspace内存加载.ps1 第 6/11 段：占位符格式校验与按模式断言
# Test-Base64Text：校验 Base64 字符集、长度 4 的倍数、填充位置与 8 MiB 上限；
# 不调用 FromBase64String，不分配解码缓冲。
function Test-Base64Text {
    param([AllowNull()][string]$Text)
    if ([string]::IsNullOrEmpty($Text)) { return $false }
    if ($Text.Length -gt $script:MaxB64Chars) { return $false }
    if (($Text.Length % 4) -ne 0) { return $false }
    # 锚定正则保证 '=' 只可能出现在末尾 0–2 位
    if ($Text -notmatch '^[A-Za-z0-9+/]+={0,2}$') { return $false }
    if ($Text.EndsWith('==')) {
        if ($Text.Length -lt 4) { return $false }
    } elseif ($Text.EndsWith('=')) {
        # 单个 '=' 时倒数第二位不能也是 '='（双等号已在上分支处理）
        if ([int]$Text[$Text.Length - 2] -eq 61) { return $false }
    }
    return $true
}

# Test-EntryType：入口类型全名或简单名，1–512 字符，首字符字母或下划线，
# 其余允许字母数字、下划线、点、加号（嵌套类型）与反引号（泛型元数），大小写敏感。
function Test-EntryType {
    param([string]$Name)
    if ([string]::IsNullOrEmpty($Name)) { return $false }
    if ($Name.Length -gt $script:MaxTypeChars) { return $false }
    return ($Name -cmatch '^[A-Za-z_][A-Za-z0-9_.+`]{0,511}$')
}

# Test-EntryMethod：入口方法名，1–128 字符，首字符字母或下划线，其余字母数字与下划线。
function Test-EntryMethod {
    param([string]$Name)
    if ([string]::IsNullOrEmpty($Name)) { return $false }
    if ($Name.Length -gt $script:MaxMethodChars) { return $false }
    return ($Name -cmatch '^[A-Za-z_][A-Za-z0-9_]{0,127}$')
}

# Test-ArgText：<ARGS> 映射为单个字符串参数；允许空串（表示无参数），
# 非空时 1–256 字符，仅字母数字与 . _ : -，禁止换行、空白与控制字符。
function Test-ArgText {
    param([AllowNull()][string]$Text)
    if ($null -eq $Text) { return $true }
    if ($Text.Length -eq 0) { return $true }
    if ($Text.Length -gt $script:MaxArgChars) { return $false }
    return ($Text -cmatch '^[A-Za-z0-9._:-]{1,256}$')
}

# Test-ScriptText：Runspace 脚本文本非空、≤32768 字符、不含 NUL；
# 脚本语法错误在 BeginInvoke/EndInvoke 运行时由 PowerShell 引擎报出，不在此处解析。
function Test-ScriptText {
    param([AllowNull()][string]$Text)
    if ([string]::IsNullOrEmpty($Text)) { return $false }
    if ($Text.Length -gt $script:MaxScriptChars) { return $false }
    if ($Text.IndexOf([char]0) -ge 0) { return $false }
    return $true
}

# Assert-ModeInputs：按当前模式校验所需占位符；方式一检查 b64_assembly、
# entry_type、entry_method 与 args，方式二检查 script_text 与 args；
# 缺失/格式非法按 D02 分别抛 E_ARG(1) 与 E_VERIFY(3)，不加载程序集、不创建 Runspace。
function Assert-ModeInputs {
    param($Config)
    if ($Config.Mode -eq 'assembly') {
        if ([string]::IsNullOrEmpty($Config.B64Assembly)) {
            throw [CardError]::new(1, 'E_ARG', 'b64_assembly is required in assembly mode')
        }
        if (-not (Test-Base64Text -Text $Config.B64Assembly)) {
            throw [CardError]::new(3, 'E_VERIFY', 'b64_assembly is not valid Base64 or exceeds 8 MiB')
        }
        if (-not (Test-EntryType -Name $Config.EntryType)) { throw [CardError]::new(1, 'E_ARG', 'entry_type format invalid') }
        if (-not (Test-EntryMethod -Name $Config.EntryMethod)) { throw [CardError]::new(1, 'E_ARG', 'entry_method format invalid') }
        if (-not (Test-ArgText -Text $Config.Args)) { throw [CardError]::new(1, 'E_ARG', 'args format invalid') }
    } elseif ($Config.Mode -eq 'runspace') {
        if (-not (Test-ScriptText -Text $Config.ScriptText)) { throw [CardError]::new(1, 'E_ARG', 'script_text empty or exceeds 32768 chars') }
        if (-not (Test-ArgText -Text $Config.Args)) { throw [CardError]::new(1, 'E_ARG', 'args format invalid') }
    }
}
```
条件：见卡头前提；本段只做长度与正则校验，不调用 `Assembly.Load`、`FromBase64String`、`CreateRunspace` 或 `BeginInvoke`；方式一 `b64_assembly` 为空按 `E_ARG`（1），Base64 非法或超限按 `E_VERIFY`（3）。
检测/噪声：无独立行为，随主流程（方式一/方式二执行前）触发；纯内存检查，不产生系统遥测或 PowerShell 日志事件。

### 7. 方式一：Base64 程序集加载与反射入口调用

本段实现 `Invoke-AssemblyMode`，逐项覆盖清单行的方式一调用链：`FromBase64String` 解码（`FormatException` 归 `E_VERIFY`）→ `Assembly.Load(byte[])`（`FileLoadException`/`BadImageFormatException`/`ArgumentException` 均归 `E_VERIFY`）→ `GetType` 精确查找与 `GetTypes()` 回退（`ReflectionTypeLoadException` 逐条记录 `LoaderExceptions`，找不到归 `E_NOT_FOUND`）→ `GetMethod`（`AmbiguousMatchException` 归 `E_VERIFY`，找不到归 `E_NOT_FOUND`，非静态归 `E_VERIFY`）→ 参数签名检查（0 参数或 1 个可接收 `string` 的参数）→ `Invoke($null, @(<ARGS>))`（`TargetInvocationException` 解包归 `E_INTERNAL`、`MethodAccessException` 归 `E_PERM`），最后只记录返回值类型与截断文本。程序集在 .NET Framework 下无法卸载，清理依赖退出宿主进程。

```powershell
# Runspace内存加载.ps1 第 7/11 段：方式一 Base64 程序集加载与反射入口调用
# Invoke-AssemblyMode：FromBase64String → Assembly.Load(byte[]) → GetType →
# GetMethod → Invoke($null, args)；失败分支按 D02 映射退出码与短码。
function Invoke-AssemblyMode {
    param($Config)
    Assert-ModeInputs -Config $Config
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    [byte[]]$bytes = $null
    try {
        $bytes = [Convert]::FromBase64String($Config.B64Assembly)
    } catch [System.FormatException] {
        throw [CardError]::new(3, 'E_VERIFY', 'Base64 decode failed')
    }
    if ($null -eq $bytes -or $bytes.Length -eq 0) { throw [CardError]::new(3, 'E_VERIFY', 'decoded assembly is empty') }
    Write-JsonLog -Level 'INFO' -Event 'assembly.decode' -Rc 0 -Message 'Base64 decoded to byte array' -Bytes $bytes.Length

    # Assembly.Load(byte[]) 把程序集载入当前进程内存，不要求磁盘文件；
    # FileLoadException：绑定/签名/上下文拒绝；BadImageFormatException：非 PE 或位数不符；
    # ArgumentException：字节数组为空或参数非法。三者均归校验失败 E_VERIFY(3)。
    $asm = $null
    try {
        $asm = [System.Reflection.Assembly]::Load($bytes)
    } catch [System.IO.FileLoadException] {
        throw [CardError]::new(3, 'E_VERIFY', ('assembly load failed (FileLoadException): ' + $_.Exception.Message))
    } catch [System.BadImageFormatException] {
        throw [CardError]::new(3, 'E_VERIFY', ('assembly image format mismatch (BadImageFormatException): ' + $_.Exception.Message))
    } catch [System.ArgumentException] {
        throw [CardError]::new(3, 'E_VERIFY', 'assembly bytes rejected by loader (ArgumentException)')
    }
    if ($null -eq $asm) { throw [CardError]::new(3, 'E_VERIFY', 'Assembly.Load returned null') }
    Write-JsonLog -Level 'INFO' -Event 'assembly.loaded' -Rc 0 -Message ('assembly loaded in memory: ' + $asm.FullName) -Bytes $bytes.Length

    # 先按全名精确查找入口类型；未命中时遍历 GetTypes() 按 FullName/Name 匹配；
    # 部分类型加载失败时捕获 ReflectionTypeLoadException，逐条记录非空 LoaderExceptions。
    $entryType = $asm.GetType($Config.EntryType, $false, $false)
    if ($null -eq $entryType) {
        try { $allTypes = $asm.GetTypes() }
        catch [System.Reflection.ReflectionTypeLoadException] {
            foreach ($le in $_.Exception.LoaderExceptions) {
                if ($null -ne $le) {
                    Write-JsonLog -Level 'WARN' -Event 'types.loader_exception' -Rc 0 -Message ('LoaderException: ' + $le.GetType().Name + ': ' + $le.Message)
                }
            }
            $allTypes = @()
            foreach ($t in $_.Exception.Types) { if ($null -ne $t) { $allTypes += $t } }
        }
        foreach ($t in $allTypes) {
            if ($t.FullName -eq $Config.EntryType -or $t.Name -eq $Config.EntryType) { $entryType = $t; break }
        }
    }
    if ($null -eq $entryType) {
        throw [CardError]::new(1, 'E_NOT_FOUND', ('entry type not found: ' + $Config.EntryType))
    }

    # BindingFlags 同时允许 Public/NonPublic 与 Static/Instance，随后强制入口必须静态；
    # 同名重载由 AmbiguousMatchException 拒绝，避免静默选错方法。
    $flags = [System.Reflection.BindingFlags]::Public -bor [System.Reflection.BindingFlags]::NonPublic -bor [System.Reflection.BindingFlags]::Static -bor [System.Reflection.BindingFlags]::Instance
    $method = $null
    try {
        $method = $entryType.GetMethod($Config.EntryMethod, $flags)
    } catch [System.Reflection.AmbiguousMatchException] {
        throw [CardError]::new(3, 'E_VERIFY', ('ambiguous entry method: ' + $Config.EntryMethod))
    }
    if ($null -eq $method) {
        throw [CardError]::new(1, 'E_NOT_FOUND', ('entry method not found: ' + $Config.EntryMethod))
    }
    if (-not $method.IsStatic) {
        throw [CardError]::new(3, 'E_VERIFY', 'entry method must be static')
    }

    # 参数约定：0 参数传空数组；1 个可接收 string 的参数传 @(<ARGS>)；其他签名拒绝
    $params = $method.GetParameters()
    [object[]]$invokeArgs = @()
    if ($params.Count -eq 1) {
        if (-not $params[0].ParameterType.IsAssignableFrom([string])) {
            throw [CardError]::new(3, 'E_VERIFY', 'entry method parameter must accept string')
        }
        $invokeArgs = [object[]]@($Config.Args)
    } elseif ($params.Count -ne 0) {
        throw [CardError]::new(3, 'E_VERIFY', ('unsupported entry signature: parameter_count=' + $params.Count))
    }
    Write-JsonLog -Level 'INFO' -Event 'entry.invoke' -Rc 0 -Message ('invoking static entry: ' + $entryType.FullName + '.' + $method.Name + ' argc=' + $invokeArgs.Length)

    # Invoke 的入口内部异常包在 TargetInvocationException 内，需解包只取内部类型名；
    # 参数不匹配抛 ArgumentException，访问受限抛 MethodAccessException（E_PERM）。
    $result = $null
    try {
        $result = $method.Invoke($null, $invokeArgs)
    } catch [System.Reflection.TargetInvocationException] {
        $inner = $_.Exception.InnerException
        $innerName = 'unknown'
        if ($null -ne $inner) { $innerName = $inner.GetType().FullName }
        throw [CardError]::new(2, 'E_INTERNAL', ('entry invocation threw ' + $innerName))
    } catch [System.ArgumentException] {
        throw [CardError]::new(3, 'E_VERIFY', 'entry invocation argument mismatch')
    } catch [System.MethodAccessException] {
        throw [CardError]::new(4, 'E_PERM', 'entry invocation access denied')
    }

    # 返回值只记录类型与截断后的单行文本，不打印大对象、字节数组或敏感内容
    $resultText = 'null'
    if ($null -ne $result) {
        $resultText = 'type=' + $result.GetType().FullName
        try {
            $s = $result.ToString()
            if ($null -ne $s) {
                if ($s.Length -gt 96) { $s = $s.Substring(0, 96) }
                $s = ($s -replace '[\r\n]+', ' ')
                $resultText += ' value=' + $s
            }
        } catch {
            # ToString 抛异常时保留类型名即可
        }
    }
    $sw.Stop()
    Write-JsonLog -Level 'INFO' -Event 'entry.returned' -Rc 0 -Message ('entry returned: ' + $resultText) -DurationMs $sw.ElapsedMilliseconds
    return [pscustomobject]@{ Result = $result; ResultText = $resultText }
}
```
条件：见卡头前提；本段另需 `b64_assembly` 为自编无害程序集的 Base64；入口必须为静态方法且为 0 参数或 1 个可接收 `string` 的参数；.NET Framework 下程序集无法卸载，方式一结束后回滚以退出宿主进程为准。
检测/噪声：`Assembly.Load(byte[])` 预期产生 `.NET` ETW `Loader` 关键字的 `AssemblyLoad`/`ModuleLoad`（模块路径为空/无磁盘映像）；PowerShell 5.1/7 的脚本块日志 4104 会记录本脚本相关脚本块（含 `FromBase64String`、`Assembly.Load`、`GetMethod`、`Invoke` 调用文本）；Sysmon 1 仅见宿主进程、无子进程，Sysmon 7 不出现该程序集 ImageLoad，Sysmon 11 无落地文件。

### 8. 方式二：Runspace 工作单元创建与清理顺序

本段实现 `New-RunspaceWorker`、`Remove-RunspaceWorker` 与 `Invoke-PendingGc`：工作单元按 `[powershell]::Create()` → `[runspacefactory]::CreateRunspace()` → `ApartmentState='MTA'` → `Open()` → `$ps.Runspace = $rs` → `AddScript(<SCRIPT_TEXT>).AddArgument(<ARGS>)` 创建，初始化失败时按同一顺序清理已创建对象并归 `E_INTERNAL`；清理函数严格按清单行顺序执行 `$ps.Dispose()` → `$rs.Close()` → `$rs.Dispose()`（若异步尚未完成先 `Stop()`），GC 函数在全部工作单元释放后执行 `[GC]::Collect()` 与 `[GC]::WaitForPendingFinalizers()`。

```powershell
# Runspace内存加载.ps1 第 8/11 段：方式二 Runspace 工作单元创建与清理顺序
# New-RunspaceWorker：创建 PowerShell + MTA Runspace 并绑定脚本文本与单个参数；
# Remove-RunspaceWorker：按 $ps.Dispose() → $rs.Close() → $rs.Dispose() 释放；
# Invoke-PendingGc：在全部工作单元释放后执行 [GC]::Collect 与 WaitForPendingFinalizers。
function New-RunspaceWorker {
    param([string]$ScriptText, [string]$ArgValue, [int]$Index)
    $ps = $null
    $rs = $null
    try {
        # [powershell]::Create() 只创建托管执行对象，不启动新进程、不创建 OS 线程
        $ps = [powershell]::Create()
        # CreateRunspace() 创建独立会话；ApartmentState 必须在 Open() 之前设置
        $rs = [runspacefactory]::CreateRunspace()
        $rs.ApartmentState = [System.Threading.ApartmentState]::MTA
        $rs.Open()
        $ps.Runspace = $rs
        # AddScript 把文本作为脚本块编译，AddArgument 绑定一个位置参数；
        # 链式调用返回 PowerShell 实例本身，用 [void] 丢弃避免污染函数返回值。
        [void]$ps.AddScript($ScriptText).AddArgument($ArgValue)
    } catch {
        # 初始化中途失败：按清理顺序释放已创建对象，再按内部错误 E_INTERNAL(2) 抛出
        if ($null -ne $ps) { try { $ps.Dispose() } catch { } }
        if ($null -ne $rs) {
            try { $rs.Close() } catch { }
            try { $rs.Dispose() } catch { }
        }
        throw [CardError]::new(2, 'E_INTERNAL', ('runspace setup failed: ' + $_.Exception.GetType().Name))
    }
    Write-JsonLog -Level 'INFO' -Event 'runspace.opened' -Rc 0 -Message ("runspace opened: index=$Index apartment=MTA")
    return [pscustomobject]@{
        Index      = $Index
        PowerShell = $ps
        Runspace   = $rs
        Async      = $null
        Output     = $null
    }
}

# Remove-RunspaceWorker：幂等清理单个工作单元；顺序固定为
# $ps.Dispose() → $rs.Close() → $rs.Dispose()，不在此处调用 GC。
function Remove-RunspaceWorker {
    param($Worker)
    if ($null -eq $Worker) { return }
    $ps = $Worker.PowerShell
    $rs = $Worker.Runspace
    # 未完成的异步管道先 Stop()，避免 Close/Dispose 等待挂起的脚本
    if ($null -ne $ps -and $null -ne $Worker.Async -and -not $Worker.Async.IsCompleted) {
        try { $ps.Stop() } catch { }
    }
    # 清单行清理顺序：$ps.Dispose() → $rs.Close() → $rs.Dispose()
    if ($null -ne $ps) { try { $ps.Dispose() } catch { } }
    if ($null -ne $rs) {
        try { $rs.Close() } catch { }
        try { $rs.Dispose() } catch { }
    }
    # 清空引用，避免外层对象在 GC 时仍持有已释放的 Runspace 实例
    $Worker.PowerShell = $null
    $Worker.Runspace = $null
}

# Invoke-PendingGc：在所有工作单元清理后执行两步 GC，促进脚本资源与
# 可收集/匿名加载上下文回收；GC 只发起回收，不保证立即释放。
function Invoke-PendingGc {
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    Write-JsonLog -Level 'DEBUG' -Event 'runspace.gc' -Rc 0 -Message 'GC Collect and WaitForPendingFinalizers completed'
}
```
条件：见卡头前提；每个工作单元独立 Runspace 与 MTA 线程；`ApartmentState` 须在 `Open()` 前设置；`AddScript` 文本看不到调用方普通变量，参数只能经 `AddArgument` 传入并在脚本中用 `param(...)` 或 `$args` 读取。
检测/噪声：创建/打开 Runspace 不产生新进程（Sysmon 1 无新子进程），只在当前 `powershell.exe`/`pwsh.exe` 进程内创建 MTA 线程；`AddScript` 文本作为脚本块编译时可能被 PowerShell 脚本块日志 4104 与 AMSI 记录；`runspace.opened`/`runspace.gc` 为自产日志。

### 9. 方式二：并行批次、结果收集与 GC 收尾

本段实现 `Invoke-RunspaceMode`：校验输入后创建 1–4 个工作单元；阶段 1 逐个创建并打开；阶段 2 先对全部工作单元 `BeginInvoke()` 实现同进程并发；阶段 3 按序 `EndInvoke($handle)` 收集结果并检查 `HadErrors`/`Streams.Error`；无论成功或异常都在 `finally` 中停止并释放全部工作单元、调用 `Invoke-PendingGc`、记录 `runspace.cleanup`。

```powershell
# Runspace内存加载.ps1 第 9/11 段：方式二并行批次、结果收集与 GC 收尾
# Invoke-RunspaceMode：创建 1–4 个 MTA Runspace，先全部 BeginInvoke() 再按序
# EndInvoke() 收集结果；异常路径在 finally 中停止未完成工作流、按清理顺序释放
# 全部工作单元并执行 GC；返回成功运行的工作单元数量。
function Invoke-RunspaceMode {
    param($Config)
    Assert-ModeInputs -Config $Config
    $total = [int]$Config.Workers
    $workers = New-Object System.Collections.ArrayList
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    try {
        # 阶段 1：创建并打开全部工作单元；每个工作单元持有独立会话与 MTA 线程
        for ($i = 0; $i -lt $total; $i++) {
            $w = New-RunspaceWorker -ScriptText $Config.ScriptText -ArgValue $Config.Args -Index $i
            [void]$workers.Add($w)
        }
        # 阶段 2：先对全部工作单元发起 BeginInvoke，使多个 Runspace 真正并发执行；
        # BeginInvoke 立即返回 IAsyncResult，不在调用线程等待脚本完成。
        for ($i = 0; $i -lt $workers.Count; $i++) {
            try {
                $workers[$i].Async = $workers[$i].PowerShell.BeginInvoke()
            } catch {
                throw [CardError]::new(2, 'E_INTERNAL', ('BeginInvoke failed: ' + $_.Exception.GetType().Name))
            }
            Write-JsonLog -Level 'INFO' -Event 'runspace.begin_invoke' -Rc 0 -Message ("BeginInvoke started: index=$i")
        }
        # 阶段 3：按创建顺序 EndInvoke 等待各自结果；非终止错误进入错误流，
        # 必须同时检查 HadErrors 与 Streams.Error，否则漏判脚本错误。
        for ($i = 0; $i -lt $workers.Count; $i++) {
            $w = $workers[$i]
            try {
                $output = $w.PowerShell.EndInvoke($w.Async)
            } catch {
                throw [CardError]::new(2, 'E_INTERNAL', ('EndInvoke failed: ' + $_.Exception.GetType().Name))
            }
            $w.Output = $output
            if ($w.PowerShell.HadErrors -and $w.PowerShell.Streams.Error.Count -gt 0) {
                $firstErr = $w.PowerShell.Streams.Error[0]
                $errText = 'runspace script error'
                if ($null -ne $firstErr -and $null -ne $firstErr.Exception) {
                    $errText = 'runspace script error: ' + $firstErr.Exception.GetType().Name
                }
                throw [CardError]::new(2, 'E_INTERNAL', $errText)
            }
            # 只记录结果条数与首条结果的截断单行文本，不打印整个对象图
            $firstText = ''
            if ($null -ne $output -and $output.Count -gt 0) {
                try {
                    $s = [string]$output[0]
                    if ($s.Length -gt 96) { $s = $s.Substring(0, 96) }
                    $firstText = ($s -replace '[\r\n]+', ' ')
                } catch {
                    $firstText = '<unprintable>'
                }
            }
            Write-JsonLog -Level 'INFO' -Event 'runspace.end_invoke' -Rc 0 -Message ("EndInvoke returned: index=$i items=$($output.Count) first=$firstText")
        }
    } finally {
        # 正常与异常路径共用：先按顺序释放全部工作单元，再执行两步 GC，最后记汇总
        foreach ($w in $workers) { Remove-RunspaceWorker -Worker $w }
        Invoke-PendingGc
        $workers.Clear()
        $sw.Stop()
        Write-JsonLog -Level 'INFO' -Event 'runspace.cleanup' -Rc 0 -Message ("runspace cleanup completed: disposed=$total gc=1") -DurationMs $sw.ElapsedMilliseconds
    }
    return $total
}
```
条件：见卡头前提；`workers` 限 1–4；`AddScript` 文本在运行前只做长度/字符检查，语法与运行时错误由 `BeginInvoke`/`EndInvoke` 报出并归 `E_INTERNAL`（2）；异常路径仍执行完整清理与 GC。
检测/噪声：并发时同一宿主进程内出现多个 MTA 线程；无新进程、无网络、无文件创建；Sysmon 1 只记录宿主 `powershell.exe`/`pwsh.exe` 及其命令行；`runspace.begin_invoke`/`runspace.end_invoke`/`runspace.cleanup` 为自产日志。

### 10. 只读自检模式（`-SelfTest` / `-Mode selftest`）

本段实现 `Invoke-SelfTest`：核对入口类型/方法/参数/Base64/脚本占位符格式，确认 `System.Management.Automation.PowerShell` 与 `System.Management.Automation.Runspaces.RunspaceFactory` 类型可解析，向 `stdout` 输出一行 `self-check ok` 摘要并写 `selftest.ok` 日志。全程不调用 `Assembly.Load`、`FromBase64String`、`CreateRunspace` 或 `BeginInvoke`，不执行 `AddScript` 文本，因此可安全用于配置与参数组合的离线校验。

```powershell
# Runspace内存加载.ps1 第 10/11 段：只读自检模式
# Invoke-SelfTest：不调用 Assembly.Load、FromBase64String、CreateRunspace 或
# BeginInvoke，不执行脚本；只核对占位符格式、PowerShell/Runspace 类型可用性与配置摘要。
function Invoke-SelfTest {
    param($Config)
    Write-JsonLog -Level 'INFO' -Event 'selftest.begin' -Rc 0 -Message 'self-test started (read-only)'
    # 自检核对全部占位符格式；b64_assembly 为空时只在方式一要求必填
    if (-not (Test-EntryType -Name $Config.EntryType)) { throw [CardError]::new(1, 'E_ARG', 'entry_type format invalid') }
    if (-not (Test-EntryMethod -Name $Config.EntryMethod)) { throw [CardError]::new(1, 'E_ARG', 'entry_method format invalid') }
    if (-not (Test-ArgText -Text $Config.Args)) { throw [CardError]::new(1, 'E_ARG', 'args format invalid') }
    if (-not [string]::IsNullOrEmpty($Config.B64Assembly)) {
        # 只做 Base64 字符集与长度倍数检查，不调用 FromBase64String，不分配解码缓冲
        if (-not (Test-Base64Text -Text $Config.B64Assembly)) { throw [CardError]::new(3, 'E_VERIFY', 'b64_assembly is not valid Base64') }
    }
    if (-not (Test-ScriptText -Text $Config.ScriptText)) { throw [CardError]::new(1, 'E_ARG', 'script_text empty or exceeds 32768 chars') }
    # 额外核对：workers 已在合并阶段完成范围校验，这里再确认 b64_assembly 不超 8 MiB 上限
    if ($null -ne $Config.B64Assembly -and $Config.B64Assembly.Length -gt $script:MaxB64Chars) {
        throw [CardError]::new(3, 'E_VERIFY', 'b64_assembly exceeds 8 MiB')
    }
    # 只解析类型对象，确认当前宿主可加载 PowerShell/Runspace 与 Assembly 类型；不实例化、不打开 Runspace
    $psType = 'System.Management.Automation.PowerShell' -as [type]
    $rsType = 'System.Management.Automation.Runspaces.RunspaceFactory' -as [type]
    $asmType = 'System.Reflection.Assembly' -as [type]
    if ($null -eq $psType -or $null -eq $rsType -or $null -eq $asmType) {
        throw [CardError]::new(3, 'E_VERIFY', 'PowerShell runspace or reflection types unavailable')
    }
    # 通过反射仅查询方法是否存在，不调用任何方法：CreateRunspace/BeginInvoke/Load(byte[]) 供方式一/二使用
    if ($null -eq $rsType.GetMethod('CreateRunspace') -or $null -eq $psType.GetMethod('BeginInvoke')) {
        throw [CardError]::new(3, 'E_VERIFY', 'required runspace methods unavailable')
    }
    $loadMethods = $asmType.GetMethods() | Where-Object { $_.Name -eq 'Load' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.FullName -eq 'System.Byte[]' }
    if ($null -eq $loadMethods) {
        throw [CardError]::new(3, 'E_VERIFY', 'Assembly.Load(byte[]) not found')
    }
    $dotnetVersion = [Environment]::Version.ToString()
    $psVersion = [string]$PSVersionTable.PSVersion
    $b64Chars = 0
    if ($null -ne $Config.B64Assembly) { $b64Chars = $Config.B64Assembly.Length }
    $summary = ('self-check ok: mode={0} ps={1} clr={2} workers={3} checks=9 no_assembly_load=1 no_runspace_open=1 no_script_exec=1' -f $Config.Mode, $psVersion, $dotnetVersion, $Config.Workers)
    # 摘要写到 stdout 控制台，不进入函数输出管道，避免污染主流程返回的退出码
    [Console]::Out.WriteLine($summary)
    Write-JsonLog -Level 'INFO' -Event 'selftest.ok' -Rc 0 -Message ("self-test passed: mode=$($Config.Mode) b64_chars=$b64Chars checks=9")
    return $script:RcOk
}
```
条件：见卡头前提；`-SelfTest` 或 `-Mode selftest`（默认模式）；不调用 `Assembly.Load`、`FromBase64String`、`CreateRunspace`、`BeginInvoke`，不执行 `AddScript` 文本；非空 `b64_assembly` 非法按 `E_VERIFY`（3），其余格式问题按 `E_ARG`（1）。
检测/噪声：只解析类型与执行正则/长度校验，不编译或执行脚本、不打开 Runspace；`stdout` 摘要与 `selftest.begin`/`selftest.ok` 为程序自产输出，不产生系统遥测。

### 11. 命令行解析、帮助、主流程与异常退出码

本段实现 `Get-CliOptions`（接受 `-Name` 或 `--name`，大小写不敏感；未知参数、缺值、重复选项、空参数归 `E_ARG`）、`Show-Usage`、`Invoke-Main`（解析命令行 → 四层合并 → 更新日志阈值 → 记 `config.loaded` → 按模式分派自检/方式一/方式二）与脚本入口的 `try/catch` 兜底：`CardError` 透传退出码与 `短码: 原因`，其他异常统一归 `E_INTERNAL`（2）且不输出异常堆栈与原始敏感值。

```powershell
# Runspace内存加载.ps1 第 11/11 段：命令行解析、帮助、主流程与异常退出码
# Get-CliOptions：解析 -Mode/-Config/-LogLevel/-B64Assembly/-EntryType/-EntryMethod/
# -ScriptText/-RunArg/-Workers/-SelfTest/-Help；未知参数、缺值、重复选项抛 E_ARG(1)。
function Get-CliOptions {
    param([object[]]$CliArgs)
    $map = @{}
    if ($null -eq $CliArgs) { $CliArgs = @() }
    $i = 0
    # 需要取值的选项名（已转小写）；-Args 是 PowerShell 保留写法，参数改用 -RunArg
    $valueOptions = @('mode', 'config', 'loglevel', 'b64assembly', 'entrytype', 'entrymethod', 'scripttext', 'runarg', 'workers')
    while ($i -lt $CliArgs.Count) {
        $raw = [string]$CliArgs[$i]
        if ([string]::IsNullOrWhiteSpace($raw)) { throw [CardError]::new(1, 'E_ARG', 'empty argument') }
        # 同时接受 -Name 与 --name：去掉前导 '-' 后转小写比较；值保持原样
        $name = $raw.TrimStart('-').ToLowerInvariant()
        if ([string]::IsNullOrEmpty($name)) { throw [CardError]::new(1, 'E_ARG', ('invalid argument: ' + $raw)) }
        if ($name -eq 'help') { $map['help'] = $true; return $map }
        if ($name -eq 'selftest') { $map['selftest'] = $true; $i++; continue }
        if ($valueOptions -contains $name) {
            if ($i + 1 -ge $CliArgs.Count) { throw [CardError]::new(1, 'E_ARG', ('option requires a value: ' + $raw)) }
            if ($map.ContainsKey($name)) { throw [CardError]::new(1, 'E_ARG', ('duplicate option: ' + $raw)) }
            $map[$name] = [string]$CliArgs[$i + 1]
            $i += 2
            continue
        }
        throw [CardError]::new(1, 'E_ARG', ('unknown argument: ' + $raw))
    }
    return $map
}

# Show-Usage：打印命令行帮助；不读取配置、不加载程序集、不创建 Runspace。
function Show-Usage {
    [Console]::Out.WriteLine('Runspace memory loader (R-C2X-172, isolated lab only)')
    [Console]::Out.WriteLine('  -Mode <selftest|assembly|runspace>   work mode (default selftest; env CSKF_MODE)')
    [Console]::Out.WriteLine('  -Config <file>                       JSON config (CLI > env > JSON > default)')
    [Console]::Out.WriteLine('  -LogLevel <DEBUG|INFO|WARN|ERROR>    stderr JSON Lines filter (default INFO)')
    [Console]::Out.WriteLine('  -B64Assembly <base64>                own harmless assembly bytes in Base64')
    [Console]::Out.WriteLine('  -EntryType <name>                    entry type full or simple name')
    [Console]::Out.WriteLine('  -EntryMethod <name>                  static entry method name')
    [Console]::Out.WriteLine('  -ScriptText <text>                   script block text for runspace')
    [Console]::Out.WriteLine('  -RunArg <text>                       single argument for entry/runspace')
    [Console]::Out.WriteLine('  -Workers <1..4>                      concurrent MTA runspaces (default 1)')
    [Console]::Out.WriteLine('  -SelfTest                            force selftest mode (read-only)')
    [Console]::Out.WriteLine('  -Help                                print this message')
}

# Invoke-Main：解析命令行 → 四层合并 → 更新日志阈值 → 记录 config.loaded →
# 按模式分派自检/方式一/方式二；只返回 D02 退出码 0，其他退出码由异常携带。
function Invoke-Main {
    param([object[]]$CliArgs)
    $cli = Get-CliOptions -CliArgs $CliArgs
    if ($cli.ContainsKey('help')) {
        Show-Usage
        return $script:RcOk
    }
    $cfg = Merge-Config -Cli $cli
    # 合并后立即更新日志阈值，使后续事件按最终 log_level 过滤
    $script:LogThreshold = Get-LevelNumber -LevelName $cfg.LogLevel
    # 配置摘要只记已校验的模式、入口名与长度，不打印 b64_assembly 原文与脚本原文
    $summary = ('config loaded: mode={0} log_level={1} workers={2} entry_type={3} entry_method={4} b64_chars={5} script_chars={6} args_len={7} json_loaded={8} explicit={9}' -f $cfg.Mode, $cfg.LogLevel, $cfg.Workers, $cfg.EntryType, $cfg.EntryMethod, $cfg.B64Assembly.Length, $cfg.ScriptText.Length, $cfg.Args.Length, $cfg.JsonLoaded, $cfg.ConfigExplicit)
    Write-JsonLog -Level 'INFO' -Event 'config.loaded' -Rc 0 -Message $summary
    if ($cfg.Mode -eq 'selftest') {
        return (Invoke-SelfTest -Config $cfg)
    }
    if ($cfg.Mode -eq 'assembly') {
        [void](Invoke-AssemblyMode -Config $cfg)
    } elseif ($cfg.Mode -eq 'runspace') {
        [void](Invoke-RunspaceMode -Config $cfg)
    }
    Write-JsonLog -Level 'INFO' -Event 'psloader.done' -Rc 0 -Message ("finished: mode=$($cfg.Mode)")
    return $script:RcOk
}

# 脚本入口：默认 INFO 阈值保证配置失败时仍能输出 fatal；CardError 透传退出码与
# 「短码: 原因」，其他异常统一映射 E_INTERNAL(2)，不输出异常堆栈与原始敏感消息。
$script:LogThreshold = 1
try {
    $code = Invoke-Main -CliArgs ([object[]]$args)
    exit $code
} catch [CardError] {
    $ce = $_.Exception
    Write-JsonLog -Level 'ERROR' -Event 'fatal' -Rc $ce.Code -Message 'aborted' -Err ($ce.ShortCode + ': ' + $ce.Detail)
    exit $ce.Code
} catch {
    $typeName = 'unknown'
    if ($null -ne $_.Exception) { $typeName = $_.Exception.GetType().FullName }
    Write-JsonLog -Level 'ERROR' -Event 'fatal' -Rc 2 -Message 'aborted: unexpected error' -Err ('E_INTERNAL: ' + $typeName)
    exit 2
}
```
条件：见卡头前提；用 `-File` 运行，不要 dot-source（脚本内含 `exit`）；`-Help` 不读配置、不记日志并返回 0；方式一/方式二完成后记 `psloader.done` 并返回 0；运行方式二时 `-ScriptText`、`-RunArg` 的取值会进入宿主进程命令行，靶场应避免放入真实敏感内容。
检测/噪声：宿主命令行（`-File`、`-Mode`、`-B64Assembly` 等参数）在配置允许时进入 Sysmon 1/安全日志 4688 的命令行字段；脚本自身只产生自产 `stderr` 日志，`fatal` 只记短码与短原因，不写异常堆栈、程序集字节、脚本原文或配置内容。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `-Help` / `--help` | 仅向 `stdout` 打印用法，不读配置、不加载程序集、不创建 Runspace | 0 | `E_OK`（无日志） |
| `-SelfTest` 或 `-Mode selftest`（默认） | 四层合并、JSON 严格校验、占位符格式与类型可用性检查，`stdout` 输出 `self-check ok: ...`；不调用 `Assembly.Load`、`CreateRunspace`，不执行脚本 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 方式一成功 | Base64 解码 → `Assembly.Load(byte[])` → `GetType`/`GetMethod` → `Invoke($null, @(<ARGS>))`，记录 `assembly.decode`/`assembly.loaded`/`entry.invoke`/`entry.returned` → `psloader.done` | 0 | `E_OK` |
| 方式一 `b64_assembly` 为空 | 在解码前拒绝，不加载任何字节 | 1 | `E_ARG`（`fatal`） |
| 方式一 Base64 非法、解码为空或入口非静态/参数签名不受支持/重载歧义 | 在 `Assembly.Load` 前或 `GetMethod` 处拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 方式一 `FileLoadException`（签名/绑定/上下文拒绝，含未签名程序集在强制签名校验环境下的情形） | 捕获后不调用入口，记录短原因（截断） | 3 | `E_VERIFY`（`fatal`） |
| 方式一 `BadImageFormatException`（非 PE 或 32/64 位不符） | 捕获后停止；x64 宿主加载 x86 混合模式程序集时改用 32 位 `SysWOW64` 宿主复测 | 3 | `E_VERIFY`（`fatal`） |
| 方式一入口类型或方法不存在 | 记录 `entry type not found` / `entry method not found` | 1 | `E_NOT_FOUND`（`fatal`） |
| 方式一入口方法内部抛异常（`TargetInvocationException`） | 解包取 `InnerException` 类型名，不打印内部消息 | 2 | `E_INTERNAL`（`fatal`） |
| 方式一入口访问受限（`MethodAccessException`） | 不重试 | 4 | `E_PERM`（`fatal`） |
| 方式二成功（1–4 个 Runspace） | 创建 MTA Runspace → `BeginInvoke` 全部 → 按序 `EndInvoke` → `finally` 清理与 GC → `psloader.done` | 0 | `E_OK`（`runspace.opened`/`runspace.begin_invoke`/`runspace.end_invoke`/`runspace.cleanup`） |
| 方式二 `script_text` 为空或超长、`-Workers` 越界 | 在创建 Runspace 前拒绝 | 1 | `E_ARG`（`fatal`） |
| 方式二 Runspace 创建/打开失败、`BeginInvoke`/`EndInvoke` 抛错或 `HadErrors` 为真 | 进入 `finally`：`Stop()` 未完成工作流 → 按序释放全部工作单元 → GC，再报错退出 | 2 | `E_INTERNAL`（`fatal`） |
| Runspace 内嵌套 `[Reflection.Assembly]::Load` 上下文隔离导致类型/依赖找不到 | 本卡不自动回退：脚本在自身 Runspace 内加载并由 `EndInvoke`/`HadErrors` 报告；按版本改为同一 Runspace 内加载或经 `AddArgument` 传字节（见调用链第 6 条） | 2 | `E_INTERNAL`（`fatal` 或脚本错误流） |
| 显式 `-Config` / `CSKF_CONFIG` 不存在 | 不继续合并，直接退出 | 1 | `E_ARG`（`fatal`） |
| 配置文件读取被拒 | 不继续合并 | 4 | `E_PERM`（`fatal`） |
| JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、尾随内容、超 1 MiB | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符（如 `log_level` 为数字、`workers` 为字符串） | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| `-Mode`/`-LogLevel` 非枚举、未知/缺值/重复选项、配置路径为空或超 260 字符 | 参数校验失败 | 1 | `E_ARG`（`fatal`） |

## 对应检测观测

以下观测点按库内 [无文件执行与脚本引擎：检测映射](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/检测映射.md) 第 2.1、5、6 节、[机制与源码拆解](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/机制与源码拆解.md) 第 3、7、8 节、[PowerShell-AMSI 扫描调用链](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/拆解注释/01-PowerShell-AMSI扫描调用链.md)、[PowerShell-AmsiUtils 初始化与扫描路径注释](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/拆解注释/PowerShell-AmsiUtils初始化与扫描路径注释.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡只做文档核对，未在实机采集事件，事件号、字段名与通道名以目标 Windows 版本与 PowerShell 版本清单为准，规则名与阈值**写卡时回填**。

- **PowerShell 4104 脚本块日志（`Microsoft-Windows-PowerShell/Operational`）**：启用 ScriptBlockLogging 后，事件 4104 含 `ScriptBlockText`、`ScriptBlockId`、`Path`、`MessageNumber`/`MessageTotal`。本脚本正文会被记录，文本中出现 `runspacefactory`、`Assembly`、`FromBase64String`、`GetMethod`、`Invoke`、`AddScript`、`BeginInvoke`、`EndInvoke`、`Dispose`、`WaitForPendingFinalizers` 等组合；方式二经 `AddScript(<SCRIPT_TEXT>)` 传入的文本作为脚本块编译时也会形成独立的 4104 记录（`Path` 为空或宿主路径）。若通过命令行 `-B64Assembly`/`-ScriptText` 传值，4104 只含脚本文本中的变量引用，不含参数值，需结合命令行（Sysmon 1/4688）判断；若值来自环境变量或配置文件，4104 不含该值。Windows PowerShell 5.1 记录到 `Microsoft-Windows-PowerShell/Operational`；PowerShell 7 的脚本块日志通道/提供程序随版本，需在目标主机核对后回填。需注意：未启用脚本块日志时 4104 缺失，不能据此判无行为；日志字段与配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)。

- **PowerShell 4103 模块/命令日志（`Microsoft-Windows-PowerShell/Operational`）**：启用 ModuleLogging 后，4103 记录管线执行细节（`ContextInfo` 与 `Payload` 含 `CommandName`、`CommandType`、`ScriptName`、`SequenceNumber`、`UserData` 等）。本卡方式二在 Runspace 内执行 `Write-Output` 等 cmdlet 时可在 4103 中看到命令调用与脚本文本片段；`.NET` 静态方法调用（`Assembly.Load`、`FromBase64String`、`GetMethod`、`Invoke`、`BeginInvoke`）多数不是 cmdlet，默认不一定单独出现在 4103 中，因此 4103 只能作为 4104 的补充，覆盖范围依赖 ModuleLogging 策略。未启用模块日志时 4103 缺失。

- **`.NET` ETW `AssemblyLoad`（无磁盘映像）**：会话（如 `Microsoft-Windows-DotNETRuntime` 的 `Loader` 关键字或对应 .NET Core 运行时提供程序）可观测 `AssemblyLoad`、`ModuleLoad`、`AssemblyLoader` 相关事件，字段含程序集名、模块 ID、`ModuleILPath`/`ModuleNativePath` 等。方式一由 `Assembly.Load(byte[])` 载入的程序集在事件中表现为内存模块，模块路径为空、`</Untracked>` 或动态标识，不指向磁盘 DLL；事件数与事件 ID 随 .NET Framework 4.8 / .NET 8 / .NET 10 版本变化（如 .NET Framework 4.x 的 `AssemblyLoader`/`AssemblyLoad` 与 .NET Core 的事件布局不同），需按目标主机 manifest 核对。方式二本身不加载新程序集，仅在脚本内嵌套 `Assembly.Load` 时出现同类事件。

- **Sysmon 事件 1（ProcessCreate）只看到宿主、无子进程**：两种方式都不创建新进程、不派生 `cmd.exe`/`powershell.exe` 子进程。Sysmon 1 只记录宿主 `powershell.exe`（Windows PowerShell 5.1）或 `pwsh.exe`（PowerShell 7）的 `Image`、`CommandLine`、`ParentImage`、`Hashes`、`User` 等；若以 `-File .\Runspace内存加载.ps1 -Mode assembly -B64Assembly <...>` 形式启动，Base64 文本会出现在 `CommandLine` 中（这是高熵长串特征），改用环境变量/配置文件注入可减少命令行暴露但不消除宿主自身事件。无子进程只能说明“不是通过新进程执行”，不能据此排除内存加载。

- **Sysmon 事件 7（ImageLoad）与事件 11（FileCreate）**：方式一的内存程序集不产生磁盘文件映像，Sysmon 7 预期不出现指向该程序集的 `ImageLoaded` 记录（宿主正常加载的 `System.Management.Automation.dll`、`clr.dll` 等系统/框架模块仍会出现；部分 Sysmon 配置对 PowerShell 的 .NET 加载有过滤规则，见 [olafhartong 7_image_load exclude_dotnet_load_powershell.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/exclude_dotnet_load_powershell.xml)）；Sysmon 11 无该程序集或脚本落地文件创建。若脚本从配置目录读取 `cskf.json`，只表现为文件读取/访问，不产生 Create 事件。无 Sysmon 7/11 命中是内存加载的预期现象，需与 4104、ETW 与内存扫描互补。

- **AMSI（反恶意软件扫描接口）**：Windows PowerShell 5.1 通过 `AmsiUtils` 初始化 AMSI 会话并在脚本块编译前调用 `AmsiScanBuffer` 提交脚本内容（脚本块、命令行输入等），因此本脚本正文与 `AddScript(<SCRIPT_TEXT>)` 文本会被提交；`Assembly.Load(byte[])` 的程序集字节本身不是脚本，默认不通过 PowerShell 的 AMSI 脚本路径提交（是否被 EDR 的用户态 hook 另行扫描随产品而定，库内归档未核实）。PowerShell 7.x 默认未内置 Windows AMSI 提供程序集成，AMSI 覆盖随版本与安全产品配置变化，需按目标主机核对。AMSI 命中会显示为 `AMSI` 提供程序告警或阻止，不等于 4104 一定有记录；盲区与失败现象见 [检测映射](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/检测映射.md) 第 5 节。规则方向见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md) 与 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。

- **线程与 Runspace 运行时线索**：方式二在同一宿主进程内创建 1–4 个 MTA 线程与 Runspace 对象，进程线程数短暂上升、无新进程；`AddScript` 编译的脚本块会在 PowerShell 内部脚本块缓存与 ETW 脚本块事件中出现。ETW-TI / 内核线程事件在需要 Anti-Malware PPL 权限时才能采集；普通 Sysmon 无“Runspace 创建”专用事件。方式一的 `Assembly.Load(byte[])` 可在进程内存扫描中表现为私有可读/可执行内存中的托管程序集头与 IL（pe-sieve 等工具可识别为 `.NET` 内存模块），可与 4104/ETW 按时间戳对齐。

- **ATT&CK 回填**：`T1059.001`（Command and Scripting Interpreter: PowerShell，<https://attack.mitre.org/techniques/T1059/001/>；脚本宿主内的 .NET 反射调用与 Runspace 执行）；`T1620`（Reflective Code Loading，<https://attack.mitre.org/techniques/T1620/>；`Assembly.Load(byte[])` 内存加载托管程序集）。另链 [T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)（T1620 的 PowerShell 反射加载测试对照）。库内该卡专属检测规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 程序内正常清理：方式二在每个工作单元完成后按 `$ps.Dispose() → $rs.Close() → $rs.Dispose()` 释放，再执行 `[GC]::Collect()` 与 `[GC]::WaitForPendingFinalizers()`；异常路径在 `finally` 中先 `Stop()` 未完成工作流，再按同一顺序释放全部工作单元并执行 GC。
- 方式一与内存程序集：`Assembly.Load(byte[])` 在 .NET Framework 下无法卸载、PowerShell 7 下只请求 GC 回收匿名加载上下文；完整回滚以关闭当前 PowerShell 进程或恢复测试虚拟机快照为准，不尝试卸载系统程序集或改写运行中进程。
- 复验方法：`-SelfTest` 只读核对配置与占位符，不加载程序集、不创建 Runspace；方式一结束后确认宿主进程退出且 `stderr` 末条为 `psloader.done`/`fatal`；方式二结束后确认 `runspace.cleanup` 已记录且宿主进程线程数回落；如使用临时配置文件，用 `jq -e . cskf.json` 核对格式后再删除。
- 删除测试产物：删除临时 `cskf.json`、重定向的 `verify.jsonl`/日志文件、以及靶场自建测试程序集与构建产物（若有）；核对仓库中只保留本卡 Markdown，无 `.ps1` 编译/运行产物、测试程序集、日志或配置残留。脚本源码随卡保存，靶场临时复制出的 `Runspace内存加载.ps1` 若含自定义参数，测试后删除或与卡内版本核对。
- 恢复环境设置：清除测试会话中临时设置的 `CSKF_CONFIG`、`CSKF_MODE`、`CSKF_LOG_LEVEL`、`CSKF_B64_ASSEMBLY`、`CSKF_ENTRY_TYPE`、`CSKF_ENTRY_METHOD`、`CSKF_SCRIPT_TEXT`、`CSKF_ARGS`、`CSKF_WORKERS`（PowerShell：`Remove-Item Env:CSKF_* -ErrorAction SilentlyContinue`；cmd：`set CSKF_` 后逐个 `set CSKF_X=`）；若用 `-ExecutionPolicy Bypass` 仅为单次进程参数，不写注册表/组策略；复验 `Get-ChildItem Env:CSKF_*` 为空。若为采集临时启用 ScriptBlockLogging/ModuleLogging 或 ETW 会话，用备份注册表/策略配置恢复、停掉自建会话并删除采集到的 `.evtx`/`.etl` 副本，核对 PowerShell 日志配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-172 需求行与交付约定）、[代码卡 README](../../README.md)（本目录导航；本次按限制只写卡文件，未改 README 与交接表）。
- 相邻代码卡：[.NET 反射加载器增强](../dotnet/反射加载器增强.md)（R-C2X-167）、[.NET 无文件执行：Add-Type 内存编译](../dotnet/AddType内存编译.md)（R-C2X-168）。
- [无文件执行与脚本引擎：机制与源码拆解](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/机制与源码拆解.md)、[无文件执行与脚本引擎：检测映射](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/检测映射.md)、[无文件执行与脚本引擎 README](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/README.md)：PowerShell 脚本块编译、AMSI 扫描链、脚本块日志与检测盲区。
- [01-PowerShell-AMSI 扫描调用链](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/拆解注释/01-PowerShell-AMSI扫描调用链.md)、[PowerShell-AmsiUtils 初始化与扫描路径注释](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/拆解注释/PowerShell-AmsiUtils初始化与扫描路径注释.md)：5.1 AMSI 会话与 `AmsiScanBuffer` 调用路径。
- [T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)：PowerShell 内反射加载的测试形态与观测说明。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)：事件字段、规则方向与 ATT&CK 编号对照。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Assembly.Load(Byte[]) Method | Microsoft（.NET API 文档） | <https://learn.microsoft.com/en-us/dotnet/api/system.reflection.assembly.load> | 页面随 .NET 8/10 文档更新；库内未归档全文 | 文档 CC BY 4.0 |
| PowerShell.Create Method；AddScript / AddArgument / BeginInvoke / EndInvoke Method | Microsoft（.NET API 文档，System.Management.Automation.PowerShell） | <https://learn.microsoft.com/en-us/dotnet/api/system.management.automation.powershell.create> ；<https://learn.microsoft.com/en-us/dotnet/api/system.management.automation.powershell.addscript> ；<https://learn.microsoft.com/en-us/dotnet/api/system.management.automation.powershell.addargument> ；<https://learn.microsoft.com/en-us/dotnet/api/system.management.automation.powershell.begininvoke> ；<https://learn.microsoft.com/en-us/dotnet/api/system.management.automation.powershell.endinvoke> | 页面随 PowerShell SDK 文档更新 | 文档 CC BY 4.0 |
| RunspaceFactory.CreateRunspace Method；Runspace.ApartmentState Property；Runspace.Close / Dispose | Microsoft（.NET API 文档，System.Management.Automation.Runspaces） | <https://learn.microsoft.com/en-us/dotnet/api/system.management.automation.runspaces.runspacefactory.createrunspace> ；<https://learn.microsoft.com/en-us/dotnet/api/system.management.automation.runspaces.runspace.apartmentstate> | 页面随 PowerShell SDK 文档更新 | 文档 CC BY 4.0 |
| about_Logging_Windows；about_Execution_Policies | Microsoft（PowerShell 文档） | <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_logging_windows> ；<https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_execution_policies> | 页面随 PowerShell 7.4+ 文档更新 | 文档 CC BY 4.0 |
| PowerShell Releases（7.4 LTS / 7.x 版本基线） | Microsoft（GitHub PowerShell/PowerShell） | <https://github.com/PowerShell/PowerShell/releases> | 按 D02 第 8 节核对：7.7.1（2026-12-08）、7.4.22；Windows PowerShell 5.1 随 Windows 10/11 内置 | MIT（PowerShell 项目许可） |
| CLR ETW Events / .NET runtime events（Loader 关键字与程序集加载事件） | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/performance/clr-etw-events> ；<https://learn.microsoft.com/en-us/dotnet/fundamentals/diagnostics/runtime-loader-events> | 页面随 .NET 文档更新；具体事件 ID 以目标运行时清单为准 | 文档 CC BY 4.0 |
| MITRE ATT&CK：T1059.001 PowerShell；T1620 Reflective Code Loading | The MITRE Corporation | <https://attack.mitre.org/techniques/T1059/001/> ；<https://attack.mitre.org/techniques/T1620/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| RFC 8259（JSON） | RFC Editor | <https://www.rfc-editor.org/rfc/rfc8259> | STD 90，2017-12 | 标准文本按 IETF 许可使用，仅作出处标注 |

### 许可

本文与所附 PowerShell 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、日志通道名、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；PowerShell SDK 类型与 .NET 反射类型按各自原许可使用，本卡不分发任何第三方程序集或二进制。文中不包含真实 C2 地址、令牌、凭据、密钥、真实程序集字节与真实恶意代码，示例配置、日志时间戳、程序集名与字节数均为隔离靶场示意值。
