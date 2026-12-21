# 拆解注释 01：SilkETW 用户态 ETW 采集器与命令行

- 原文件：`上游原文/SilkETW/SilkETW/ETWCollector.cs`（全 227 行）
- 原文件：`上游原文/SilkETW/SilkETW/Program.cs`（全 316 行）
- 上游：https://github.com/mandiant/SilkETW ，commit `093f57201525343d4ebd3d9be33f4c6a1a425ed5`，Apache-2.0（`上游原文/SilkETW/LICENSE.txt`）
- 证据状态：静态阅读，**未编译、未运行**。

本文件逐段注释 SilkETW 的采集器主流程，并说明它如何在代码层面体现 ETW 的“Provider / Session / Consumer”模型，以及哪些字段/会话名可以用于检测。

## 1. 入口与提权检查（ETWCollector.cs L16–38）

```csharp
// 路径：上游原文/SilkETW/SilkETW/ETWCollector.cs L16-23
public static void StartTrace(CollectorType CollectorType, ulong TraceKeywords, OutputType OutputType,
    String Path, FilterOption FilterOption, Object FilterValue, String YaraScan, YaraOptions YaraOptions,
    String ProviderName = "", UserTraceEventLevel UserTraceEventLevel = UserTraceEventLevel.Informational)
```

- 参数依次为：采集类型（`Kernel`/`User`）、关键字位图、输出去向、输出路径、过滤字段与值、YARA 规则目录与选项、Provider 名与事件级别。默认 provider 名为空串、级别为 `Informational`。
- L19–23：`TraceEventSession.IsElevated() != true` 时打印 `"[!] The collector must be run as Administrator.."` 并直接返回。**含义**：创建 ETW 会话需要管理员（或 `Performance Log Users` 组）权限；这一步不是可选项。
- L30–38：会话名规则。内核会话用 `KernelTraceEventParser.KernelSessionName`（即系统固定的 `NT Kernel Logger` 会话）；用户会话用 `"SilkETWUserCollector_" + Guid.NewGuid()`。**检测点**：默认情况下会有一个 `SilkETWUserCollector_<guid>` 的实时会话出现在 `logman query -ets` 中；名字前缀本身就是可疑特征。用 GUID 后缀的动机在注释 L35：避免并发运行冲突。

## 2. 会话与数据源的建立（ETWCollector.cs L40–60）

```csharp
// 路径：上游原文/SilkETW/SilkETW/ETWCollector.cs L41-47
using (var TraceSession = new TraceEventSession(SilkUtility.EventParseSessionName))
{
    TraceSession.StopOnDispose = true;   // 进程退出/Dispose 时自动尝试停会话
    using (var EventSource = new ETWTraceEventSource(SilkUtility.EventParseSessionName, TraceEventSourceType.Session))
    {
        ...
        var EventParser = new DynamicTraceEventParser(EventSource);  // L60
```

- `TraceEventSession` 是对 `StartTrace`/`EnableTraceEx2`/`ControlTrace` 的封装；`StopOnDispose = true` 解释为“采集器进程死掉后不会永久留下会话”。
- `ETWTraceEventSource(..., TraceEventSourceType.Session)` 表示实时消费（对应 `OpenTrace` + `LoggerName`）；`DynamicTraceEventParser` 的注释（L59）说明它能读取事件流里**内嵌的清单**（manifest）——即它不依赖本地 `wevtutil im` 安装的清单就能解析 manifest-based 事件。这一点对“清单损坏使消费端无解”的绕过思路是一个反例：TraceEvent 库会优先使用事件自带的 manifest。
- L50–57：注册 Ctrl-C 处理器，在输出类型为 `eventlog` 时写一条 `EventIds.StopOk` 的停止事件，随后 `TerminateCollector()`。

## 3. 过滤与事件结构（ETWCollector.cs L63–158）

```csharp
// 路径：上游原文/SilkETW/SilkETW/ETWCollector.cs L63-87
EventParser.All += delegate (TraceEvent data)
{
    if (FilterOption != FilterOption.None)
    {
        if (FilterOption == FilterOption.Opcode && (byte)data.Opcode != (byte)FilterValue)      // 按 Opcode 过滤
            SilkUtility.ProcessEventData = false;
        else if (FilterOption == FilterOption.ProcessID && data.ProcessID != (UInt32)FilterValue)
            SilkUtility.ProcessEventData = false;
        else if (FilterOption == FilterOption.ProcessName && data.ProcessName != (String)FilterValue)
            SilkUtility.ProcessEventData = false;
        else if (FilterOption == FilterOption.EventName && data.EventName != (String)FilterValue)
            SilkUtility.ProcessEventData = false;
        else SilkUtility.ProcessEventData = true;
    }
    else SilkUtility.ProcessEventData = true;
```

- 过滤全部在**消费端**做，会话仍然启用全部关键字。含义：`EnableProvider` 的 `TraceKeywords` 是粗粒度的（bitmap），要细到“某进程的某事件”就得在回调里筛；这解释了为什么很多采集工具会先用 `0xffffffffffffffff` 全开关键字（`Program.cs` L40 的 `-uk` 默认值），由此产生的巨大事件量必须由回调内过滤掉。
- L96–110 的 `EventRecordStruct` 把每个事件拍平成固定字段（`ProviderGuid`、`YaraMatch`、`ProviderName`、`EventName`、`Opcode`、`OpcodeName`、`TimeStamp`、`ThreadID`、`ProcessID`、`ProcessName`、`PointerSize`、`EventDataLength`）。这些字段正是后续 JSON 输出与 YARA 扫描的对象。
- L113–123：当 `ProcessName` 为空时用 `Process.GetProcessById(ProcessID)` 补；失败置 `"N/A"`。这一句的隐患是**对已退出进程的 PID 会抛异常**，属于源码里的已知局限，不是安全边界。
- L127–153：把 `data.ToString()` 的 XML 用 `XmlTextReader` 读属性入 `Hashtable`，单个值超过 10000 字符截断；解析失败写 `"XmlEventParsing": "false"`。这部分是“消费端解码”的细节：XML 解码依赖给定了 manifest，失败时事件数据不可读但原始字节仍在。
- L157–158：`JsonConvert.SerializeObject(eRecord)` → `SilkUtility.ProcessJSONEventData(...)`，返回码 1 写文件、2 POST、其它写 eventlog（L163–180），非 0 就 `TerminateCollector()`。

## 4. 启用 Provider（ETWCollector.cs L185–194）

```csharp
// 路径：上游原文/SilkETW/SilkETW/ETWCollector.cs L186-194
if (CollectorType == CollectorType.Kernel)
{
    TraceSession.EnableKernelProvider((KernelTraceEventParser.Keywords)TraceKeywords);
}
else
{
    // 注释原文：Note that the collector doesn't know if you specified a wrong provider name,
    // the only tell is that you won't get any events ;)
    TraceSession.EnableProvider(ProviderName, (TraceEventLevel)UserTraceEventLevel, TraceKeywords);
}
```

- 内核路径走 `EnableKernelProvider`（使用 `EnableTrace` + nt kernel logger 关键字）；用户路径走 `EnableProvider`（`EnableTraceEx2`，provider 名字通过 `TdhEnumerateProviders` 解析成 GUID，与 krabsetw 的 `provider_name_to_guid` 同源）。
- 注释给出的“排错提示”正是 ETW 已知的模糊性：**Provider 名字写错不会报错，只是收不到事件**。同样地，如果 Provider 被禁用或反注册，现象也是“没有事件”。检测时要把这两者与“被绕过”区分开。
- L197–209：输出类型为 `eventlog` 时把启动信息（类型、provider、keywords、filter、yara 路径）写成 `EventIds.Start`。这形成了 App Log 里的 `SilkETW-Log` / `SilkService Collector` 事件源痕迹。

## 5. 阻塞消费与收尾（ETWCollector.cs L211–221）

```csharp
// 路径：上游原文/SilkETW/SilkETW/ETWCollector.cs L212-221
EventSource.Process();   // ProcessTrace 的封装：阻塞直到 StopProcessing
void TerminateCollector()
{
    EventSource.StopProcessing();   // 让 Process 退出
    TraceSession?.Stop();           // ControlTrace(STOP)
    Console.CursorVisible = true;
    SilkUtility.ReturnStatusMessage("[+] Collector terminated", ConsoleColor.Green);
}
```

- `EventSource.Process()` 每会话占用一个线程做 `ProcessTrace`（与 krabsetw 的 `process_trace` 相同，wrap 了 `EnableTraceEx2` 的 rundown 请求）。
- `TerminateCollector()` 的顺序（先停处理、再停会话）保证了 `ProcessTrace` 不会在会话被停后继续阻塞。

## 6. 命令行（Program.cs 全 316 行）

Program.cs 用 `McMaster.Extensions.CommandLineUtils` 声明选项（L15–54）：

| 选项 | 属性 | 默认 | 作用 |
| --- | --- | --- | --- |
| `-h/--help` | `Help` | — | 帮助 |
| `-s/--silk` | `Trivia` | — | 彩蛋 |
| `-t/--type` | `CollectorType` | — | `Kernel` / `User` |
| `-kk/--kernelkeyword` | `KernelKeywords` | — | 内核关键字枚举 |
| `-ot/--outputtype` | `OutputType` | — | `file` / `url` / `eventlog` |
| `-p/--path` | `Path` | `""` | 输出文件/URL/日志路径 |
| `-pn/--providername` | `ProviderName` | `""` | 用户态 Provider 名称 |
| `-l/--level` | `UserTraceEventLevel` | `Informational` | 用户态事件级别 |
| `-uk/--userkeyword` | `UserKeywords` | `"0xffffffffffffffff"` | 用户态关键字位图（全关键字） |
| `-f/--filter` | `FilterOption` | `None` | 过滤字段 |
| `-fv/--filtervalue` | `FilterValue` | `""` | 过滤值 |
| `-y/--yara` | `YaraScan` | `""` | YARA 规则目录 |
| `-yo/--yaraoptions` | `YaraOptions` | — | YARA 扫描选项 |

- `-uk` 的注释（L40–42）说明是用字符串接收再解析为 `ulong`——因为命令行解析器会把十六进制当字符串；默认全开关键字这一点是检测噪声源头。
- 输出为 `eventlog` 时（由后续逻辑）强制 `Path = "SilkETW-Log"`，因此事件日志里会出现以该名字为源的条目。

## 7. 检测视角小结

以下均为静态阅读得出的**可观测特征**，未在真实主机上验证：

1. 会话名 `SilkETWUserCollector_<guid>`（用户态）或系统固定的 `NT Kernel Logger`（内核态）；可用 `logman query -ets` 或 WMI 查询 `MSFT_Etw` 查看。
2. 事件日志源 `SilkETW-Log` / `SilkService Collector`，EventIds 0 启动、1 停止、2 错误、3 事件。
3. 命令行参数 `-t/-pn/-uk/-ot/-y`，可在进程创建事件里观察 `SilkETW.exe` 与这些参数；YARA 规则目录参数是明显的“离线扫描采集器”用法。
4. 该工具只是消费端，**不会修改 `ntdll!EtwEventWrite` 或其它 Provider 本身**，所以它的存在不造成 ETW 遥测缺失，而是额外产生一份采集副本（可能写到外部文件/URL 造成外泄）。这点与第 6 节的绕过工具要区分开。

## 出处

见 [上游原文/README.md](../上游原文/README.md)（SilkETW 条目，commit `093f57201525343d4ebd3d9be33f4c6a1a425ed5`，Apache-2.0）与 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
