# 拆解注释 04：`EtwTiViewer`——ETW-TI 消费者与驱动转发

源文件：[EtwConsumer.cpp](../上游原文/EtwTiViewer/EtwTiViewer/EtwConsumer.cpp)、[EtwConsumer.h](../上游原文/EtwTiViewer/EtwTiViewer/EtwConsumer.h)、[EtwTiDriver.c](../上游原文/EtwTiViewer/EtwTiDriver/EtwTiDriver.c)、[EtwTiShared.h](../上游原文/EtwTiViewer/EtwTiDriver/EtwTiShared.h)。上游 adanto/EtwTiViewer，提交 `0edc7e2a`，MIT。ETW 会话 API 文档在 `上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/evntrace/`。

## 1. 提供程序身份

```cpp
// EtwConsumer.cpp 第 21–24 行
static const GUID kEtwTiGuid =
    { 0xF4E1897C, 0xBB5D, 0x5668, { 0xF1, 0xD8, 0x04, 0x0F, 0x4D, 0x8D, 0xD3, 0x44 } };
```

- 会话名 `EtwTiViewerSession`（第 18 行）；实时会话与提供程序启用是两件事：`StartTraceW` 建会话，`EnableTraceEx2` 用这个 GUID 打开 ETW-TI 提供程序。
- `EtwConsumer.h` 第 6–16 行注释明确：**内核驱动里的 `EtwRegister` 只是把驱动注册成提供程序，收不到 ETW-TI 事件**；接收 ETW-TI 需要本文件创建的实时消费者，并且进程需具备 `PS_PROTECTED_ANTIMALWARE_LIGHT`。

## 2. `Start()`（`EtwConsumer.cpp` 第 226–314 行）

| 行号 | 代码/动作 | 注释 |
| --- | --- | --- |
| 228 | `Stop()` | 先停掉自身已有会话与线程 |
| 232–240 | `ControlTraceW(0, kSessionName, props, EVENT_TRACE_CONTROL_STOP)` | 清理上次崩溃可能残留的同名实时会话；忽略返回值（不存在时本就失败） |
| 243–248 | `props->LogFileMode = EVENT_TRACE_REAL_TIME_MODE`；`StartTraceW(&m_session, kSessionName, props)` | `AllocProps`（第 108–119 行）分配 `EVENT_TRACE_PROPERTIES` 加会话名缓冲区，`Wnode.Flags = WNODE_FLAG_TRACED_GUID`，`LoggerNameOffset = sizeof(EVENT_TRACE_PROPERTIES)` |
| 250–255 | `StartTraceW` 失败返回错误串 | 常见：同名会话已存在 `ERROR_ALREADY_EXISTS`、权限 `ERROR_ACCESS_DENIED` |
| 258–267 | `EnableTraceEx2(m_session, &kEtwTiGuid, EVENT_CONTROL_CODE_ENABLE_PROVIDER, TRACE_LEVEL_VERBOSE, keywordMask, 0, 0, &ep)` | `MatchAnyKeyword = keywordMask`、`MatchAllKeyword = 0`、超时 0 为异步启用；`ep.Version = ENABLE_TRACE_PARAMETERS_VERSION_2`。按 `EnableTraceEx2` 文档（第 206–213 行），跨进程启用提供程序需管理员/PLU/服务账户，ETW-TI 还要求受保护进程 |
| 268–285 | 失败时停止刚建的会话并返回消息 | 遇到 `ERROR_ACCESS_DENIED` 提示把 `EPROCESS->Protection` 改为 `0x31`——这是上游自述的调试变通，本库未验证 |
| 288–294 | `logfile.LoggerName = kSessionName`；`ProcessTraceMode = PROCESS_TRACE_MODE_REAL_TIME | PROCESS_TRACE_MODE_EVENT_RECORD`；`EventRecordCallback`；`OpenTraceW(&logfile)` | 使用事件记录（EVENT_RECORD）模式而非旧 MOF 回调；实时消费权限同 `OpenTraceW` 文档（第 135–140 行） |
| 295–304 | `INVALID_PROCESSTRACE_HANDLE` 时清会话 | `OpenTraceW` 失败也会遗留已开启的会话，这里显式关闭 |
| 307–311 | 起线程执行 `ProcessTrace(&m_trace, 1, nullptr, nullptr)` | 实时模式只能传 1 个句柄（`ProcessTrace` 文档第 87–89 行）；该调用阻塞直到会话停止或 `CloseTrace` |

`Stop()`（第 320–342 行，按函数名与调用顺序）：`CloseTrace(m_trace)` → 等待工作线程结束 → `ControlTraceW(…, EVENT_TRACE_CONTROL_STOP)`。对实时会话，`CloseTrace` 可能在 `ProcessTrace` 尚未返回时调用并得到 `ERROR_CTX_CLOSE_PENDING`，属正常（`CloseTrace` 文档第 125–140 行）。

## 3. 事件名解码：Task 与 Keyword（`EtwConsumer.cpp` 第 33–101 行）

- `TaskToString(task)`（第 33–48 行）：1=`ALLOCVM`、2=`PROTECTVM`、3=`MAPVIEW`、4=`QUEUEUSERAPC`、5=`SETTHREADCONTEXT`、6=`READVM`、7=`WRITEVM`、8=`SUSPENDRESUME_THREAD`、9=`SUSPENDRESUME_PROCESS`、10=`DRIVER_DEVICE`。
- `KeywordToSuffix(task, keyword)`（第 50–101 行）：按位给出 `LOCAL`/`LOCAL_KERNEL_CALLER`/`REMOTE`/`REMOTE_KERNEL_CALLER`，Task 4/5 只有 `REMOTE` 与 `REMOTE_KERNEL_CALLER`，Task 6/7 有 `LOCAL` 与 `REMOTE`，Task 8 为 `SUSPEND`/`RESUME`，Task 9 为 `SUSPEND`/`RESUME`/`FREEZE`/`THAW`。完整位值见 [机制与源码拆解.md 第 6.1 节](../机制与源码拆解.md)。
- 注释（第 29–30 行）：上游作者称 Task ID 已对照 `repnz/etw-providers-docs` 的清单与 fluxsec.red 的实现；该清单仓库无 `LICENSE`，本库未复制，也未独立核对，故这一映射只能标为“上游代码所述”。

## 4. `OnEvent` 解码（`EtwConsumer.cpp` 第 354–416 行）

1. 第 359 行：`ProviderId != kEtwTiGuid` 的事件直接跳过。
2. 从 `EventHeader` 取时间戳、`EventId`、`Task`、`Keyword`、`ProcessId`、`ThreadId`。
3. 第 374 行：事件名 = `TaskToString(task) + KeywordToSuffix(task, keyword)`。
4. 第 377–383 行：`TdhGetEventInformation` 两次调用，第一次取所需缓冲区大小，第二次取 `TRACE_EVENT_INFO` 与属性表。
5. 第 386–410 行：遍历 `TopLevelPropertyCount`，从 `EventPropertyInfoArray[i].NameOffset` 得到属性名，构造 `PROPERTY_DATA_DESCRIPTOR`（引用 `EventHeader`，`ArrayIndex = ULONG_MAX`），先 `TdhGetPropertySize` 再 `TdhGetProperty`，用 `FormatPropValue`（第 122–220 行，按 `TDH_INTYPE_*` 格式化）转成字符串。
6. 第 415 行：把 `TiEvent` 交给上层回调 `m_onEvent`。

注释：事件字段结构随 Windows 版本与清单变化，本例依赖 TDH 按事件自描述解码，因此字段名并非常量；规则若按字段名匹配，需考虑版本差异。

## 5. 驱动侧：`EtwTiDriver.c` 实际做了什么

### 5.1 初始化与卸载（第 68–223 行）

- `DriverEntry`：`IoCreateDevice` 建 `\Device\EtwTiDriver`（第 91 行），`DO_BUFFERED_IO`（第 104 行），符号链接 `\DosDevices\EtwTiDriver`（第 109 行），设置 `IRP_MJ_CREATE`/`CLOSE`/`DEVICE_CONTROL` 分发（第 124–127 行）。
- 第 118–123 行注释明确：**`DriverEntry` 里不调用 `EtwRegister`**，而是推迟到用户态发 `IOCTL_ETWTI_START` 时，使访问检查作用于触发 IOCTL 的进程上下文。
- 同时注册回退回调：`PsSetCreateProcessNotifyRoutineEx(FallbackProcessNotify, FALSE)`（第 134 行）、`PsSetLoadImageNotifyRoutine(FallbackImageNotify)`（第 135 行），置 `CallbacksRegistered = TRUE`（第 136 行）。
- 每秒一次统计定时器 + DPC（第 141–145 行），系统线程 `PipeWorkerThread` 负责连接管道（第 151–155 行），清除 `DO_DEVICE_INITIALIZING`（第 167 行）。
- `DriverUnloadRoutine`（第 176–223 行）：停会话（只清状态）→ `EtwUnregister`（第 186 行）→ 通知工作线程退出并等待 → 取消定时器 → `CallbacksRemove`（第 206 行）→ 删除符号链接与设备。

### 5.2 IOCTL 分发（第 249–397 行）

| IOCTL（`EtwTiShared.h` 第 35–40 行） | 处理（`EtwTiDriver.c`） | 实际效果 |
| --- | --- | --- |
| `IOCTL_ETWTI_START`（`0x800+0`） | 第 280–337 行：校验输入缓冲区，`EtwSessionStop()`+`EtwUnregister` 旧句柄；`EtwRegister(&GUID_EtwTiProvider, EtwEnableCallback, NULL, &g_EtwRegHandle)`（第 308–311 行）；`EtwSessionStart(pIn->KeywordMask)`（第 324 行） | `EtwRegister` 把本驱动注册为 ETW **提供程序**（提供程序 GUID 与 ETW-TI 相同，但不产生事件）；`EtwSessionStart`（第 403–422 行）只保存 keyword、置 `SessionActive = TRUE`、清计数——**不调用任何 ETW 会话 API** |
| `IOCTL_ETWTI_STOP`（`+1`） | 第 342–354 行：`EtwSessionStop()`、`EtwUnregister`、`CallbacksRemove()` | 停止回退事件转发并注销自身提供程序 |
| `IOCTL_ETWTI_STATUS`（`+2`） | 第 359–371 行：返回 `ETWTI_STATUS_OUTPUT`（Running、EventsPerSec、Dropped） | 数据来自回退回调计数器 |
| `IOCTL_ETWTI_SET_VERBOSE`（`+3`） | 第 378–385 行：设置 verbose 标志 | 仅影响驱动日志 |

- `EtwEnableCallback`（第 458–480 行）：仅在 `IsEnabled` 为真时置 `SessionActive = TRUE`；它不会被 ETW-TI 的启用动作调用。
- `CallbacksRemove`（第 442–452 行）：`if (!CallbacksRegistered) return;` 后 `PsSetCreateProcessNotifyRoutineEx(FallbackProcessNotify, TRUE)`（第 448 行，同步等待）与 `PsRemoveLoadImageNotifyRoutine(FallbackImageNotify)`（第 449 行）。

### 5.3 回退通知与管道转发

| 元素 | 位置 | 注释 |
| --- | --- | --- |
| `FallbackProcessNotify` | 第 486–535 行 | 仅当 `SessionActive && PipeConnected` 才处理；`CreateInfo` 非空为 `PROCESS_CREATE`（EventId 1），空为 `PROCESS_EXIT`（EventId 2）；`ImageFileName` 拷成 ASCII，非 ASCII 字符替换为 `?`；时间戳 `KeQuerySystemTime`；退出事件拿不到命令行 |
| `FallbackImageNotify` | 第 541–592 行 | 同样门槛；EventId 3，路径来自 `FullImageName` 的 ASCII 拷贝 |
| 管道名 | `EtwTiShared.h` 第 18–26 行 | `\Device\NamedPipe\EtwTiForwarder` |
| `PipeCreate` | 第 618–647 行 | `ZwCreateFile`，`GENERIC_WRITE | SYNCHRONIZE`，`FILE_OPEN`，`FILE_SYNCHRONOUS_IO_NONALERT`，共享读写，内核句柄 |
| `PipeWriteEvent` | 第 659–700 行 | 未连接直接计数丢弃；`sizeof(header)+NameLen+FieldsLen > PIPE_MAX_MSG_BYTES`（4096）返回 `STATUS_BUFFER_OVERFLOW`；`ExAllocatePool2(POOL_FLAG_NON_PAGED)` 分配后 `ZwWriteFile`；失败时 `DroppedCount++` 并置 `PipeConnected = FALSE` |
| `PipeWorkerThread` | 第 706–759 行 | 每 2 秒尝试 `PipeCreate`，连接后轮询管道状态，每 200 ms 检查停止事件，退出时 `PsTerminateSystemThread` |
| `PIPE_EVENT_HEADER` | `EtwTiShared.h` 第 61–73 行 | `#pragma pack(1)`：Magic `0x54495445`、EventId、Task、Keyword、Pid、Tid、Timestamp、NameLen、FieldsLen |

注释：驱动侧这三类回退事件与 ETW-TI 的 Task/Keyword 语义无关；管道消息里 `Task`/`Keyword` 字段在此路径下并无 ETW-TI 含义，消费者若把它们当成 ETW-TI 事件名解析需要自行区分来源。

## 6. 上游文件头注释与实现的差异

- `EtwTiDriver.c` 第 1–30 行称驱动通过延迟的 `EtwRegister`“订阅” ETW-TI，并称没有 ELAM 证书时 `EtwRegister` 虽成功但回调不触发。按 ETW 接口语义与 `EtwConsumer.h` 第 6–16 行的说明，`EtwRegister` 是提供程序注册，不消费事件；`EtwEnableCallback` 只在本驱动作为提供程序被启用时触发。
- `EtwTiViewer/README.md` 第 40–42 行将 `0x31` 拆为 `Type = 3`、`Signer = 1`，与 `PS_PROTECTED_ANTIMALWARE_LIGHT` 名称对应的常规位域（Type 低 3 位 = 1 ProtectedLight，Signer 高 4 位 = 3 Antimalware）相反。本库记录该差异，不据此判定内核行为。
- README 中关于 `EPROCESS->Protection` 偏移随版本变化、需用 `dt` 查询的提示（第 51–58 行）属于上游调试经验，本库未验证。

## 7. 对检测体系的含义

1. 一个“ETW-TI 消费者”首先是一个高权限实时 ETW 会话 + 受保护进程身份；检测侧要区分“ETW-TI 被启用”（会话与提供程序状态）与“某个用户态工具在展示事件”。
2. 该仓库驱动提供的进程/映像是回退通知，其可靠性与覆盖见 [拆解注释 01](01-进程与映像通知回调-文档对照.md)；不要把它的“ETW-TI”字样当成真实 ETW-TI 遥测。
3. 管道转发采用单连接、同步写、4096 字节上限、失败即断开的模型：高压场景下丢事件是可预期的（`Dropped` 计数），检测规则应对缺失事件留有余量。
