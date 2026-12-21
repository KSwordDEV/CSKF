# KrabsETW 用户态 ETW 订阅与会话控制源码拆解

对应归档原文：
- [`../上游原文/krabsetw/user_trace_001.cpp`](../上游原文/krabsetw/user_trace_001.cpp)（60 行，提交 `d71d74e12ae7df09f6353e664bade9328fe09031`）
- [`../上游原文/krabsetw/etw.hpp`](../上游原文/krabsetw/etw.hpp)（419 行，同提交）

微软开源的 `krabsetw` 是对 Windows 原生 ETW C API（`evntrace.h` / `tdh.h`）的现代 C++ 封装，读懂它即可清晰理解绝大多数主机安全代理（含自研检测工具与 EDR 用户态消费端）如何实时订阅 ETW 事件流，以及其权限与稳定性边界。

## 1. `user_trace_001.cpp`：最小化实时 ETW 消费者模式

- **L15 `krabs::user_trace trace;`**：声明一个用户态实时追踪会话对象（对应底层 `EVENT_TRACE_PROPERTIES`）。
- **L20 `krabs::provider<> provider(krabs::guid(L"{A0C1853B-5C40-4B15-8766-3CF1C58F985A}"));`**：按 GUID 绑定目标 ETW Provider（此处为 `Microsoft-Windows-PowerShell`）。通过 `provider.any(...)` / `provider.level(...)` 可在内核分发前按关键字位掩码过滤，避免消费端被海量无关事件淹没。
- **L29 `provider.add_on_event_callback([](const EVENT_RECORD &record, const krabs::trace_context &trace_context) { ... });`**：注册事件到达回调，在回调中借助 TDH（Trace Data Helper）解析结构化字段。注意：回调函数运行在 `ProcessTrace` 阻塞线程中，若回调内做耗时 I/O 或慢解析，会迅速导致 ETW 环形缓冲区溢出丢事件。
- **L59 `trace.start();`**：启动会话并进入阻塞事件循环。

## 2. `etw.hpp`：Windows 原生 ETW 会话生命周期关键调用

- **L336 / L342 `StartTrace(&trace_.registrationHandle_, ...)`**：向操作系统注册并启动命名的实时 ETW 追踪会话。若会话名已存在或当前进程缺乏管理员/性能日志用户权限，将返回错误（L354 注释提醒失败时句柄会被置 0）。
- **L377 `OpenTrace(&file)`**：打开已启动会话（或 `.etl` 文件）的消费句柄；配合 **L282 / L287 `PROCESS_TRACE_MODE_EVENT_RECORD`**（以及实时模式标志 `PROCESS_TRACE_MODE_REAL_TIME`），指定以现代 `EVENT_RECORD` 结构投递事件。
- **L393 `EnableTraceEx2(EVENT_CONTROL_CODE_CAPTURE_STATE)`**：源码注释特别指出，启用 Provider 后需尽快调用 `CAPTURE_STATE` 以触发状态快照事件（例如在追踪启动时枚举已存在进程/连接），否则在会话启动之前就已运行的目标将缺失初始上下文——这也是许多临时启动的 ETW 工具出现“无父进程信息”盲区的直接原因。
- **L222 `ProcessTrace()` 释放注释**：停止会话时必须正确关闭并释放消费者句柄，否则残留的孤立 ETW 会话会持续占用全局 64 个（或系统上限）ETW 会话槽位，甚至导致其他安全工具无法注册新会话。
