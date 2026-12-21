# 拆解注释 02：krabsetw 会话封装与 Provider 启用

- 原文件：`上游原文/krabsetw/krabs/krabs/etw.hpp`（全 419 行）
- 原文件：`上游原文/krabsetw/krabs/krabs/provider.hpp`（全 665 行）
- 上游：https://github.com/microsoft/krabsetw ，commit `d71d74e12ae7df09f6353e664bade9328fe09031`，MIT（`上游原文/krabsetw/LICENSE`）
- 证据状态：静态阅读，**未编译、未运行**。

krabsetw 是微软官方示例级的 C++ ETW 消费库。本文件拆它的会话管理（etw.hpp）与 Provider 描述（provider.hpp），目的是看清一个消费会话从“配置 → StartTrace → 启用 Provider → OpenTrace → ProcessTrace → Stop”的每一步 API 契约，以及这些契约如何被“附着、占用、停会话”一类的对抗手法影响。

## 1. 会话结构：trace_info 与名字的存放方式（etw.hpp L27–32）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/etw.hpp L27-32（结构示意）
class trace_info {
    EVENT_TRACE_PROPERTIES properties;   // 头部固定结构体
    wchar_t traceName[MAX_PATH];         // 会话名（紧贴结构体尾部）
    wchar_t logfileName[MAX_PATH];       // 日志文件名（紧贴结构体尾部）
};
```

- ETW 的 `EVENT_TRACE_PROPERTIES` 是一个“可变长结构体”：会话名与日志文件名不是指针，而是紧跟在结构体后的缓冲。`LoggerNameOffset` 必须指向 `logfileName` 的偏移（见 L266），而名字本身是**先拷贝进 `traceName`**（L270），仅凭 `LoggerNameOffset` 指向 `logfileName`——这是 Windows 的惯例：紧邻的结构体尾部区域被用作字符串存储。
- 对绕过分析的含义：**会话名是用户态 API 的唯一身份**（`StartTrace` / `ControlTrace` 用名字定位）。同名会话即冲突（`ERROR_ALREADY_EXISTS`），因此“抢名字”就是一个低成本的干扰面。

## 2. 开启会话：open() 的三步（etw.hpp L179–185）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/etw.hpp L179-185
template <typename T>
EVENT_TRACE_LOGFILE trace_manager<T>::open()
{
    register_trace();       // ① StartTrace 创建（或附着）会话
    enable_providers();     // ② 对每个 provider 调 EnableTraceEx2
    return open_trace();    // ③ OpenTrace 拿消费者句柄
}
```

- 顺序不可交换：会话必须先存在才能 `EnableTraceEx2`（`EnableTraceEx2` 的第一个参数是会话句柄 `TRACEHANDLE`），而 `OpenTrace` 是消费者侧独立的一步。
- **不涉及** `ProcessTrace`：`open()` 只是准备，真正阻塞在 `process()`/`start()` → `process_trace()`（L187–191、L384–399）。

## 3. fill_trace_info()：EVENT_TRACE_PROPERTIES 的每一个字段（etw.hpp L247–272）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/etw.hpp L249-271（逐段注释）
trace_info info = {};
info.properties.Wnode.BufferSize    = sizeof(trace_info);              // 必须等于分配大小，ETW 依此校验
info.properties.Wnode.Guid          = T::trace_type::get_trace_guid();  // 会话 GUID（内核会话是 SystemTraceControlGuid）
info.properties.Wnode.Flags         = WNODE_FLAG_TRACED_GUID;          // 固定标志，缺了 StartTrace 会失败
info.properties.Wnode.ClientContext = 1;                               // 1 = QPC 时间戳（1 微秒分辨率）
info.properties.BufferSize          = trace_.properties_.BufferSize;   // 每缓冲区大小
info.properties.MinimumBuffers      = trace_.properties_.MinimumBuffers;
info.properties.MaximumBuffers      = trace_.properties_.MaximumBuffers;
info.properties.FlushTimer          = trace_.properties_.FlushTimer;

if (trace_.properties_.LogFileMode)
    info.properties.LogFileMode = trace_.properties_.LogFileMode;
else
    info.properties.LogFileMode = EVENT_TRACE_REAL_TIME_MODE
                                | EVENT_TRACE_NO_PER_PROCESSOR_BUFFERING;
    // ↑ 默认“实时模式下单缓冲”。NO_PER_PROCESSOR_BUFFERING 降低多核乱序，但也降低吞吐（Win7+）
info.properties.LogFileMode        |= T::trace_type::augment_file_mode();  // 子类可追加模式（如 EVENT_TRACE_FILE_MODE_*）
info.properties.LoggerNameOffset   = offsetof(trace_info, logfileName);   // 指明名字串在结构体尾部的位置
info.properties.EnableFlags        = T::trace_type::construct_enable_flags(trace_); // 仅系统 logger 有效（NS doc L300-304）
trace_.name_._Copy_s(info.traceName, ARRAYSIZE(info.traceName), trace_.name_.length());
```

- `Wnode.ClientContext` 的 1=QPC、2=系统时间、3=CPU 计数器，是**时间基准**；混用不同基准的会话做关联分析会对不齐。
- `Wnode.Guid` 对内核会话必须是 `SystemTraceControlGuid` 之外的值？不——`NT Kernel Logger` 的 GUID 就是 `SystemTraceControlGuid`，且名字固定（见 `nt-kernel-logger-constants.md` 与 EtwPrimer）。`register_trace` 的 catch 分支特意处理这个 GUID 的 87 号错误（L358–367）。
- `LogFileMode` 默认带实时模式，意味着这个库默认是“实时消费者”；`logging-mode-constants.md` 可以查各常量含义。

## 4. fill_logfile()：消费者侧结构（etw.hpp L275–294）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/etw.hpp L279-293
if (!trace_.logFilename_.empty())          // 离线：读 .etl 文件
{
    file.LogFileName      = const_cast<wchar_t*>(trace_.logFilename_.c_str());
    file.ProcessTraceMode = PROCESS_TRACE_MODE_EVENT_RECORD;
}
else                                       // 实时：接会话
{
    file.LoggerName       = const_cast<wchar_t*>(trace_.name_.c_str());
    file.ProcessTraceMode = PROCESS_TRACE_MODE_EVENT_RECORD | PROCESS_TRACE_MODE_REAL_TIME;
}
file.Context             = (void *)&trace_;      // 回传给回调的上下文指针
file.EventRecordCallback = trace_callback_thunk<T>;   // 每个事件一次调用
file.BufferCallback      = trace_buffer_callback<T>;  // 每个缓冲区读完一次调用
```

- `PROCESS_TRACE_MODE_EVENT_RECORD` 选的是“新式” `EventRecordCallback(EVENT_RECORD*)` 而不是老的 `EventCallback(PEVENT_TRACE)`；两者不能同时用。
- `Context`（`EVENT_TRACE_LOGFILE.Context`）被 ETW 原样放回 `EVENT_RECORD.UserContext`，这正是两个 thunk 拿回 C++ 对象的唯一途径（见注释 03）。

## 5. 回调 thunk（etw.hpp L123–163）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/etw.hpp L134-140
template <typename T>
static void __stdcall trace_callback_thunk(EVENT_RECORD *pRecord)
{
    auto *pUserTrace = (T*)(pRecord->UserContext);   // ← 从记录里取回对象
    trace_manager<T> trace(*pUserTrace);
    trace.on_event(*pRecord);
}

// 路径：上游原文/krabsetw/krabs/krabs/etw.hpp L154-163
template <typename T>
static ULONG __stdcall trace_buffer_callback(EVENT_TRACE_LOGFILE *pLogFile)
{
    auto *pTrace = (T*)(pLogFile->Context);
    trace_manager<T> trace(*pTrace);
    // NOTE: EventsLost is not set on this type   ← 注释：BufferCallback 拿不到 EventsLost，要另查
    trace.set_buffers_processed(pLogFile->BuffersRead);
    return TRUE;   // 返回 FALSE 将终止 ProcessTrace
}
```

- `trace_buffer_callback` 只把 `BuffersRead` 记到 `buffersRead_`；注释明说 `EventsLost` 不在这里——它来自 `EVENT_TRACE_PROPERTIES`（`query_trace`）或 `TraceQueryInformation`。这与“丢事件 4 原因”对应：漏事件计数不在每缓冲区回调里。
- 返回 `FALSE` 会终止 `ProcessTrace`（`consuming-events.md` 明确指出）。

## 6. register_trace()：StartTrace、已存在、失败回退（etw.hpp L330–371）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/etw.hpp L331-371（逐段注释）
ULONG status = StartTrace(&trace_.registrationHandle_, trace_.name_.c_str(), &info.properties);
if (status == ERROR_ALREADY_EXISTS) {
    try {
        stop_trace();                       // 先尝试停掉同名旧会话
        status = StartTrace(...);          // 再重试
    }
    catch (need_to_be_admin_failure) {      // 无权限停：退化为“附着消费”
        (void)open_trace(); close_trace();  // 验证能读该会话
        status = ERROR_SUCCESS;
        trace_.registrationHandle_ = INVALID_PROCESSTRACE_HANDLE;
        trace_.attached_ = true;            // ← 之后 stop() 不会停它（见 L217）
    }
    catch (invalid_parameter) {             // 87 = ERROR_INVALID_PARAMETER（某些版本的 SystemTraceControlGuid）
        (void)open_trace(); close_trace();
        status = ERROR_SUCCESS;
        trace_.registrationHandle_ = INVALID_PROCESSTRACE_HANDLE;
        trace_.attached_ = true;
    }
}
error_check_common_conditions(status);
```

- 这是**会话被抢占/共享**的最直接源码证据：一段没有管理员权限的进程，用同名 `StartTrace` 失败后，仍可以用 `OpenTrace` 附着**已存在**的实时会话，且 `attached_` 让它不拥有该会话。如果攻击者抢占了一个合法会话名并成功 `stop_trace()`，原消费者的 `ProcessTrace` 会收到 `EVENT_TRACE_CONTROL_STOP` 造成的中断（或继续读到空）。
- `ERROR_ALREADY_EXISTS` 时“先停后起”的语义说明：**会话名不加随机后缀就是可被外部干扰的**（与 SilkETW 用 GUID 后缀的动机相反）。

## 7. stop()、stop_trace()、query_trace()（etw.hpp L214–232、L297–328）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/etw.hpp L214-232
void trace_manager<T>::stop()
{
    if (!trace_.attached_) {                 // 只有自己创建的会话才能停
        try { stop_trace(); }
        catch (...) {                        // 停失败也要释放消费者，让 ProcessTrace 返回
            try { close_trace(); } catch (const std::exception&) {}
            throw;
        }
    }
    close_trace();                           // CloseTrace；忽略 ERROR_CTX_CLOSE_PENDING（L401-412）
}

// 路径：L297-309
ULONG status = ControlTrace(NULL, trace_.name_.c_str(), &info.properties, EVENT_TRACE_CONTROL_STOP);
if (status != ERROR_WMI_INSTANCE_NOT_FOUND) error_check_common_conditions(status);
   // ↑ “会话不存在”当作幂等成功，便于重复 stop
```

- `ControlTrace(STOP)` 是“按名字停会话”的 API；`CONTROL_QUERY`（L312–328）返回 `EVENT_TRACE_PROPERTIES`，里面包含 `EventsLost`、`BuffersWritten` 这类统计，是检测“会话级丢事件”的数据来源。
- `set_trace_information`（L199–212）直接调 `TraceSetInformation(registrationHandle_, information_class, info, len)`——这就是题述“限制会话”与 `TraceProviderBinaryTracking`、`TraceMaxLoggersQuery` 的入口（`what-s-new-in-event-tracing.md`）。

## 8. process_trace() 与 rundown 的时机（etw.hpp L384–399）

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/etw.hpp L391-398（注释原文保留）
// Refactoring warning.
// During the testing of the (slower) C++/CLI implementation it became evident that
// EnableTraceEx2(EVENT_CONTROL_CODE_CAPTURE_STATE) must be called very shortly
// before ProcessTrace() in order for the rundown events to be generated.
T::trace_type::enable_rundown(trace_);
ULONG status = ProcessTrace(&trace_.sessionHandle_, 1, NULL, NULL);
```

- **这是本专题里最有价值的一条“行为条件”**：捕获状态（rundown，`EVENT_CONTROL_CODE_CAPTURE_STATE`）不是“任何时刻调用都有效”，必须紧贴 `ProcessTrace()` 之前。为什么重要：检测规则里常见的“进程快照缺失”类告警，可能是消费端调用时机不对、而非被绕过。
- `ProcessTrace(&handle, 1, NULL, NULL)`：一次传一个句柄、无起始/结束时间限制，阻塞到 `CloseTrace` 或会话停止。

## 9. provider.hpp：Provider 描述与 Translate

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/provider.hpp L156 起（类声明节选）
template <typename T = ULONGLONG>
class provider : public base_provider<T> {
    guid guid_;                 // Provider GUID
    T any_;                     // MatchAnyKeyword（任一位命中即启用）
    T all_;                     // MatchAllKeyword（必须全位命中）
    UCHAR level_ = 5;           // 事件级别（5=Informational，krabs 默认）
    ULONGLONG trace_flags_;     // EnableTraceEx2 的 EnableProperty 位
    bool rundown_enabled_ = false;
    bool trace_logging_full_schema_hashing_enabled_ = false;
};
```

- `any()` / `all()` / `level()` / `trace_flags()` / `enable_rundown_events()` 就是 `EnableTraceEx2(..., MatchAnyKeyword=any_, MatchAllKeyword=all_, EnableLevel=level_, EnableProperty=trace_flags_)` 的封装。`any_` 与 `all_` 是位图：**全开的 `any_ = ~0` 才能收到全部事件**，这也是很多工具（如 SilkETW）默认全关键字的原因。
- `provider(const std::wstring& providerName)`（L563–566）→ `provider_name_to_guid`（L630–658）：

```cpp
// 路径：上游原文/krabsetw/krabs/krabs/provider.hpp L631-658
TDHSTATUS status = TdhEnumerateProviders(NULL, &bufferSize);   // 第一次调用只为拿所需缓冲区大小
if (status != ERROR_INSUFFICIENT_BUFFER) { ... }
auto buffer = std::unique_ptr<char[]>(new char[bufferSize]);
status = TdhEnumerateProviders((PPROVIDER_ENUMERATION_INFO)buffer.get(), &bufferSize);
// 遍历调用方列表，用宽字符名精确匹配后返回 ProviderGuid
// 找不到 → throw std::runtime_error("Provider name does not exist. (<name>)")
```

- 这说明“按名字启用 Provider”本质是：**先查 `TdhEnumerateProviders` 拿到 GUID 表，再用 GUID 调 `EnableTraceEx2`**。若清单未安装（`wevtutil im` 未做）且 Provider 不是已注册的已知名，`TdhEnumerateProviders` 的表里可能根本没有它（其列表来自已注册清单/系统），于是这里直接抛异常——这与 SilkETW 的“名字写错只是没事件”不同，krabsetw 会显式失败。
- `enable_trace_logging_full_schema_hashing()`（L304；注释 L275–303）给出 TraceLogging schema 缓存键冲突的说明（`trace.hpp` L497–508 的 `enable()` 里 `context_.schema_locator.enable_trace_logging_full_schema_hashing(p.guid_)`），属于解码正确性问题，详见注释 03。
- `kernel_provider`（L359 起）有两套构造：`(flags, id)` 与 Win8+ 的 `(id, PERFINFO_MASK group_mask)`；`set_rundown_flags` 是未文档化标志（其注释原文即强调 undocumented）。

## 10. 检测视角小结

1. **会话生命周期事件**：`StartTrace` 成功、`ControlTrace(STOP)`、`OpenTrace` 附着，是三个不同语义；`attached_` 意味着“别人先建的会话，我只读”。合法产品（krabsetw）与恶意工具都走这几步，区别在“谁”与“对哪个会话”。
2. **按名抢占**：`ERROR_ALREADY_EXISTS → stop_trace() → retry` 是库的标准行为，因此“合法安全产品的会话突然被停掉后又被另一个进程建起来”应当视为异常，但需要调用方信息（进程/签名）来判断。
3. **会话统计**：`query_trace()` 返回的 `EventsLost`、`BuffersWritten`、`BuffersRead` 是判定“被绕过”与“正常丢事件”的分水岭。
4. **启用位图**：`any_`/`all_` 的位图决定收到哪些关键字；某个 Provider 的事件缺失也可能是这一层没配（不是被篡改）。

## 出处

[上游原文/README.md](../上游原文/README.md)（krabsetw 条目，commit `d71d74e12ae7df09f6353e664bade9328fe09031`，MIT）；[上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
