# 拆解注释 05：.NET EventSource 与运行时 ETW 发射

- 原文件：`上游原文/dotnet-runtime/src/libraries/System.Private.CoreLib/src/System/Diagnostics/Tracing/EventSource.cs`（全 4565 行，取 L218–245、L304–333、L1326–1448、L1579–1611、L1631–1650、L3931–3938）
- 原文件：`上游原文/dotnet-runtime/src/coreclr/vm/eventtrace.cpp`（全 5745 行，取 L15–63、L91–164、L530、L814–815）
- 原文件：`上游原文/dotnet-runtime/src/libraries/System.Private.CoreLib/src/System/Diagnostics/Tracing/NativeRuntimeEventSource.cs`（全 75 行）
- 原文件：`上游原文/dotnet-runtime/src/libraries/System.Private.CoreLib/src/System/Diagnostics/Tracing/EventPipe.cs`（全 120+ 行，取 L80–160）
- 上游：https://github.com/dotnet/runtime ，commit `7cddb53fbc7fcc6c79a6b52c6b79566323ef1eee`，MIT（`LICENSE.TXT`）
- 证据状态：静态阅读，**未编译、未运行**。

本文件拆解“托管代码里的一次 WriteEvent 如何变成 ETW 事件”——也就是 .NET 侧的 EtwEventWrite 调用链源头，以及 .NET 运行时为何“同时有两套发射器（ETW + EventPipe）”。绕过 ETW 的讨论经常只看 ntdll/advapi32 的 `EtwEventWrite`，实际上 .NET 内部同样有 `EventWrite`/`EventPipe` 的分叉点。

## 1. 类头与两个 provider 字段（EventSource.cs L218–245）

```csharp
// 路径：上游原文/dotnet-runtime/src/libraries/System.Private.CoreLib/src/System/Diagnostics/Tracing/EventSource.cs L218, L240, L244
public partial class EventSource : IDisposable
...
private volatile OverrideEventProvider m_etwProvider;     // ETW 出口（FeatureSwitch 可覆盖）
private volatile EventPipeEventProvider m_eventPipeProvider;  // EventPipe 出口
```

- 同一个 EventSource 对象持有**两个出口**：`m_etwProvider`（走 advapi32 的 EventRegister/EventWrite）与 `m_eventPipeProvider`（走运行时内部 EventPipe）。两者互斥地由 `SelfDescribingEvents` 与 `EnabledForETW`/`EnabledForEventPipe` 决定。

## 2. 启用判定（EventSource.cs L304–333）

```csharp
// 路径：.../Tracing/EventSource.cs L304-333
public bool IsEnabled() => m_eventData != null ...;                        // 是否已被任何会话启用
public bool IsEnabled(EventLevel level, EventKeywords keywords) => ...;   // 按等级+关键字
public bool IsEnabled(EventLevel level, EventKeywords keywords, EventChannel channel) => ...;
```

- 关键点：`IsEnabled` 是**“会话是否启用了我”的缓存**（由 `EventProviderEnabled`/回调在启用/禁用时更新，`metadata.EnabledForETW` 等布尔位）。所以如果有人在低层 patch 了 `EtwEventEnabled` 或让启用回调失效，这里的 `IsEnabled` 会返回 false，**整条 WriteEvent 路径在最外层就被短路**——不会进入后面第 3 节的分叉。这也是检测“事件突然全消失”的观测点：探针应能区分“IsEnabled=false”与“IsEnabled=true 但 WriteEvent 失败”。

## 3. WriteEvent 的三级入口与分叉（EventSource.cs L1326–1448）

```csharp
// L1326-1329：公开的安全入口，没有 related activity
protected unsafe void WriteEventCore(int eventId, int eventDataCount, EventData* data)
{
    WriteEventWithRelatedActivityIdCore(eventId, null, eventDataCount, data);
}

// L1448：varargs 慢路径（注释 L1439-1445：数组 + 装箱，仅适合 <100/s 的罕见事件，且必须由 IsEnabled 守卫）
protected void WriteEvent(int eventId, params EventSourcePrimitive[] args)
```

`WriteEventWithRelatedActivityIdCore`（L1361–1437）是真正做事的方法：

```csharp
// 路径：.../Tracing/EventSource.cs L1363-1437（节选并加注）
if (IsEnabled())                                               // ① 外层开关
{
    ref EventMetadata metadata = ref CollectionsMarshal.GetValueRefOrNullRef(m_eventData, eventId);
    EventOpcode opcode = (EventOpcode)metadata.Descriptor.Opcode;
    ...
    if (opcode != EventOpcode.Info && relatedActivityId == null && (metadata.ActivityOptions & EventActivityOptions.Disable) == 0)
    {
        if (opcode == EventOpcode.Start) m_activityTracker.OnStart(...);   // ② Start/Stop 事件自动生成 ActivityId
        else if (opcode == EventOpcode.Stop) m_activityTracker.OnStop(...);
        ...
    }

    if (!SelfDescribingEvents)                                 // ③ 清单模式（EtwManifestEventFormat = 4）
    {
        if (metadata.EnabledForETW &&
            !m_etwProvider.WriteEvent(ref metadata.Descriptor, metadata.EventHandle, pActivityId, relatedActivityId, eventDataCount, (IntPtr)data))
            ThrowEventSourceException(metadata.Name);          // ETW 出口失败 → 抛 EventSourceException
#if FEATURE_PERFTRACING
        if (metadata.EnabledForEventPipe &&
            !m_eventPipeProvider.WriteEvent(ref metadata.Descriptor, metadata.EventHandle, pActivityId, relatedActivityId, eventDataCount, (IntPtr)data))
            ThrowEventSourceException(metadata.Name);          // EventPipe 出口失败 → 同样抛
#endif
    }
    else if (metadata.EnabledForETW || metadata.EnabledForEventPipe)   // ④ 自描述（TraceLogging 借道）
    {
        EventSourceOptions opt = new EventSourceOptions { Keywords = ..., Level = ..., Opcode = ... };
        WriteMultiMerge(metadata.Name, ref opt, metadata.TraceLoggingEventTypes, pActivityId, relatedActivityId, data);
    }

    if (m_Dispatchers != null && metadata.EnabledForAnyListener)       // ⑤ 进程内 EventListener 分发
    {
        var eventCallbackArgs = new EventWrittenEventArgs(this, eventId, pActivityId, relatedActivityId);
        WriteToAllListeners(eventCallbackArgs, eventDataCount, data);
    }
}
catch (Exception ex) { ... ThrowEventSourceException(metadata.Name, ex); }
```

- 看点 1：`metadata.EnabledForETW` 为 true 时，**ETW 写失败会抛 `EventSourceException`**（L1396）。这与数据面“写 0 返回”是两种不同的失败语义；在检测/逆向里，“某 .NET 进程不断崩溃或报 EventSourceException”可能是 ETW 出口被干扰的副作用。
- 看点 2：`SelfDescribingEvents` 由 `EventSourceSettings` 控制：`EtwManifestEventFormat = 4`（默认，L712/728/1610 构造时传入）与 `EtwSelfDescribingEventFormat = 8`（L3931–3938）。自描述模式走 `WriteMultiMerge`（即 TraceLogging 的 EventSource 融合层），所以“.NET 的 TraceLogging”不是另一套东西，而是在这里汇合。
- 看点 3：`WriteMultiMerge` 内部依赖 `metadata.TraceLoggingEventTypes` —— 如果 TraceLogging 类型元数据被破坏/不匹配，事件会写成残缺 schema。
- 看点 4：`WriteEventRaw`（L1579–1588）直接分别调 `m_etwProvider.WriteEventRaw`/`m_eventPipeProvider.WriteEventRaw`，绕开描述符构造——检测工具在给 ETW 留埋点时要记得这条特例口。

## 4. 构造与 traits（EventSource.cs L1609–1650）

```csharp
// 路径：.../Tracing/EventSource.cs L1609-1611, L1631-1650
public EventSource(string eventSourceName, Guid eventSourceGuid) : this(eventSourceName, eventSourceGuid, EventSourceSettings.EtwManifestEventFormat) { }
public EventSource(string eventSourceName, Guid eventSourceGuid, EventSourceSettings settings, params string[]? traits)
...
// Initialize 里校验：traits 必须成对（key/value），Guid 非空，name 非 null
```

- **traits 成对**这一点对应 win32 文档 `provider-traits.md`（`EventSetInformation(EventProviderSetTraits)` 的 `UINT16 size + name + TRAIT[]` 格式）。EventSource 构造时就带着 traits 注册到 ETW —— 这就是为什么 `EventSource` 在 `wevtutil gp` 里可能显示一个自定义名称/组。
- 对检测的含义：`.NET` 事件源可以通过构造参数换 GUID/name。恶意 .NET 载荷若用 EventSource 做遥测，未必叫 `Microsoft-Windows-DotNETRuntime`。

## 5. 运行时分叉：eventtrace.cpp 的 `Win32EventWrite`（L15–63）

```cpp
// 路径：上游原文/dotnet-runtime/src/coreclr/vm/eventtrace.cpp L15-36
#ifdef FEATURE_NATIVEAOT
...
#define Win32EventWrite PalEtwEventWrite      // NativeAOT：走 Platform Abstraction Layer 的 EtwEventWrite
#else
...
#define Win32EventWrite EventWrite            // 普通 CoreCLR：直接是 advapi32/ntdll 的 EventWrite
#endif
```

- 这就是一张**最直白的“哪些运行时事件最终落到 EtwEventWrite”的地图**：所有 `FireEtw*` 展开后都是 `Win32EventWrite(...)`。NativeAOT 多一层 `PalEtwEventWrite` 间接层（对补丁 hook 而言，NativeAOT 的调用点不同）。
- L48–63 的 `DOTNET_TRACE_CONTEXT` 是 4 个句柄对（PROVIDER/PRIVATE/RUNDOWN/STRESS）各含 ETW 上下文 + EventPipe 上下文：
  - `!HOST_UNIX`：ETW + EventPipe 并存；
  - `HOST_UNIX && FEATURE_EVENTSOURCE_XPLAT`：EventPipe + LTTng（无 ETW）；
  - 其他（`HOST_UNIX` 且无 XPLAT）：仅 EventPipe。
  所以同一份 `ETW_EVENT_ENABLED(...)` 宏在 Windows 上同时判 ETW 与 EventPipe 的启用状态 —— **禁用 ETW 会话并不等于把事件从运行时消息面拿掉**，EventPipe 仍然能出（`dotnet-trace`/诊断端口）。
- 具体调用点：L530 `if (ETW_EVENT_ENABLED(MICROSOFT_WINDOWS_DOTNETRUNTIME_PROVIDER_DOTNET_Context, FinalizeObject)) FireEtwFinalizeObject(...)`；L814–815 `s_fHeapAllocLowEventEnabledNow = ETW_TRACING_CATEGORY_ENABLED(..., TRACE_LEVEL_INFORMATION, CLR_GCHEAPALLOC*_KEYWORD)`（缓存“当前是否启用”，避免每次分配都查）—— 这类**布尔缓存**意味着：会话被中途禁用后，某些事件可能因为缓存尚未刷新而仍发/仍不发，存在短暂滞后。

## 6. 原生事件源：NativeRuntimeEventSource（全 75 行，L10–72）

```csharp
// 路径：.../Tracing/NativeRuntimeEventSource.cs L25-29, L47-72
[EventSource(Guid = "E13C0D23-CCBC-4E12-931B-D9CC2EEE27E4", Name = EventSourceName)]
internal sealed partial class NativeRuntimeEventSource : EventSource
{
    internal const string EventSourceName = "Microsoft-Windows-DotNETRuntime";
    private static NativeRuntimeEventSource Log = new NativeRuntimeEventSource();
    ...
    public void ProcessEvent(uint eventID, uint osThreadID, DateTime timeStamp,
                             Guid activityId, Guid childActivityId, ReadOnlySpan<byte> payload)
    {
        if (!IsSupported) return;
        // 用 m_eventData 查元数据 + EventPipePayloadDecoder.DecodePayload 解负载
        // 构造 EventWrittenEventArgs → DispatchToAllListeners
    }
}
```

- 头注释（L10–24）说明：这个文件大部分由 `NativeRuntimeEventSourceGenerator` 依据 `Microsoft-Windows-DotNETRuntime` 的事件清单生成；`NativeSinks` 直接调用 `FireEtw*`（由 `ClrEtwAll.man` 生成的代码）**以避免 EventListener 收到两次**。
- 换句话说：运行时原生侧有**两条进入托管 EventListener 的路**——原生 `FireEtw*` → ETW，以及 `ProcessEvent` 桥接。检测时若只看 ETW 会话，会漏掉只走 EventPipe/`ProcessEvent` 的那半边（例如无 ETW 会话时 `dotnet-trace` 仍能拿到 GC 事件）。

## 7. EventPipe 的边界（EventPipe.cs L80–160）

```csharp
// 路径：.../Tracing/EventPipe.cs L84, L115-156
internal static class EventPipeInternal                       // P/Invoke 到 runtime 的 eventpipe 接口
public static EventPipeProviderConfiguration(...);            // loggingLevel ≤ 5
[Flags] internal enum EventPipeSerializationFormat { NetPerf, NetTrace }
// Enable(...) 建会话/写文件，FEATURE_PERFTRACING 未启用时返回 0
```

- 对“ETW 绕过”的边界说明：**EventPipe 是同一运行时的并行遥测通道**，不是 ETW。只 patch `EtwEventWrite` 不会影响 EventPipe 会话；反过来禁了 EventPipe 也不影响 ETW。

## 8. 检测视角（静态结论）

1. .NET 事件的“消失”至少要在 4 个层次定位：`IsEnabled` 缓存（L304–333）、`EnabledForETW` 位（L1393–1400）、ETW 出口返回值、以及 `Win32EventWrite` 的实际落点（`EventWrite` vs `PalEtwEventWrite`）。
2. `dart`/ETW 探针：监控 `Microsoft-Windows-DotNETRuntime` 的事件量突降 + EventPipe 仍能取到事件 → 指向 ETW 出口被干扰，而非运行时停发。
3. `EventSourceException` 日志/崩溃可能是 ETW 出口失败的痕迹（L1396/1399）。

## 出处

[上游原文/README.md](../上游原文/README.md)（dotnet/runtime 条目）；[上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)；相关：[机制与源码拆解.md](../机制与源码拆解.md) 第 6 节（.NET ETW 与运行时事件）、[拆解注释/03](03-krabsetw-事件解码与Schema缓存.md)（TraceLogging schema 判别）。
