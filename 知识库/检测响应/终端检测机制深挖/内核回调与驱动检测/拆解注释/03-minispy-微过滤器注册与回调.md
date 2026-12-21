# 拆解注释 03：`minispy` 样例——微过滤器注册与回调

源文件：[RegistrationData.c](../上游原文/Windows-driver-samples/filesys/miniFilter/minispy/filter/RegistrationData.c)、[minispy.c](../上游原文/Windows-driver-samples/filesys/miniFilter/minispy/filter/minispy.c)、[mspyKern.h](../上游原文/Windows-driver-samples/filesys/miniFilter/minispy/filter/mspyKern.h)。上游 microsoft/Windows-driver-samples，提交 `bc620750`，MS-PL。官方结构说明见 [ns-fltkernel-_flt_registration.md](../上游原文/MicrosoftDocs-windows-driver-docs-ddi/wdk-ddi-src/content/fltkernel/ns-fltkernel-_flt_registration.md)。

## 1. 操作回调表 `Callbacks[]`（`RegistrationData.c` 第 36–238 行）

表项形态为 `FLT_OPERATION_REGISTRATION`：

```c
{ IRP_MJ_CREATE,
  0,
  SpyPreOperationCallback,
  SpyPostOperationCallback }
```

- 每一项声明一个 IRP 主功能码以及 pre/post 回调；pre 为 `NULL` 则只收 post，post 为 `NULL` 则只做 pre。
- 表以 `{ IRP_MJ_OPERATION_END }` 结束（第 237 行）；少了终止项过滤管理器会越界读取。
- 表内包含 `IRP_MJ_CREATE`、`CLOSE`、`READ`、`WRITE`、`QUERY_INFORMATION`、`SET_INFORMATION`、`DIRECTORY_CONTROL`、`FILE_SYSTEM_CONTROL`、`DEVICE_CONTROL`、`SHUTDOWN`、`ACQUIRE_FOR_SECTION_SYNCHRONIZATION`、`FAST_IO_CHECK_IF_POSSIBLE`、`NETWORK_QUERY_OPEN`、`MDL_*`、`VOLUME_MOUNT` 等（逐项见原文）。`IRP_MJ_SHUTDOWN` 的 post 为 `NULL`，因为样例会内联调用 post 处理函数。
- 注释：只注册了这些主功能码。任何未列出的操作（以及被更高 altitude 过滤器 `FLT_PREOP_COMPLETE` 直接完成的 I/O）都不会进入本样例的 pre 回调。
- 第 31–34 行把该表放进 `INIT` 段，驱动加载完成后即可释放，节省常驻内存。

上下文注册表（第 240–253 行，`MINISPY_VISTA` 条件编译）：`FLT_TRANSACTION_CONTEXT` 一项，释放回调 `SpyDeleteTxfContext`，大小 `sizeof(MINISPY_TRANSACTION_CONTEXT)`，池标记 `'ypsM'`，以 `{ FLT_CONTEXT_END }` 结束。

## 2. `FilterRegistration`（`RegistrationData.c` 第 259–290 行）

| 字段（行号） | 值 | 注释 |
| --- | --- | --- |
| `Size`（261） | `sizeof(FLT_REGISTRATION)` | 版本兼容用 |
| `Version`（262） | `FLT_REGISTRATION_VERSION` | 与系统不匹配会被 `FltRegisterFilter` 以 `STATUS_INVALID_PARAMETER` 拒绝 |
| `Flags`（263–267） | Win8 及以上 `FLTFL_REGISTRATION_SUPPORT_NPFS_MSFS`，否则 0 | 声明支持 Named Pipe 与 MailSlot 文件系统 |
| `Context`（269） | `Contexts` | 供 `FltAllocateContext` 等使用 |
| `OperationRegistration`（270） | `Callbacks` | 即上节的操作表 |
| `FilterUnload`（272） | `SpyFilterUnload` | 卸载回调；文档说明为 `NULL` 意味着永不卸载 |
| `InstanceSetup`（274） | `NULL` | 省略即对所有卷自动挂接；若提供，返回 `STATUS_FLT_DO_NOT_ATTACH` 可拒绝挂接（见 `PFLT_INSTANCE_SETUP_CALLBACK` 文档第 86 行） |
| `InstanceQueryTeardown`（275） | `SpyQueryTeardown` | 用户态请求分离实例时被调用，可以拒绝 |
| `InstanceTeardownStart/Complete`（276–277） | `NULL` | 未做拆除期间清理 |
| 名称提供回调（279–281） | `NULL` | 使用默认文件名解析 |
| KTM 通知（286，Vista+） | `SpyKtmNotificationCallback` | 处理事务通知 |

注意：`FLT_REGISTRATION` 中**没有 altitude 字段**。altitude 由安装包（INF）写入注册表 `Instances\<instance>\Altitude`，本次归档不含该 INF，库内不给具体 altitude 数值。

## 3. `DriverEntry`（`minispy.c` 第 90–232 行）

按执行顺序：

1. 初始化全局变量与资源（第 126–142 行）；通过 `FltGetRoutineAddress` 动态取事务相关例程地址（第 152–154 行），避免在不支持事务的系统上静态导入。
2. `SpyReadDriverParameters`（第 163 行）读取注册表配置，其中包括 `NameQueryMethod`（默认值见 `mspyKern.h` 第 245 行 `FLT_FILE_NAME_QUERY_ALWAYS_ALLOW_CACHE_LOOKUP`）。
3. **`FltRegisterFilter(DriverObject, &FilterRegistration, &MiniSpyData.Filter)`（第 169–171 行）**——只登记，不开始过滤。
4. `FltBuildDefaultSecurityDescriptor(..., FLT_PORT_ALL_ACCESS)`（第 179 行）与 `FltCreateCommunicationPort`（第 194–201 行）：创建通信端口，连接回调 `SpyConnect`、断开 `SpyDisconnect`、消息 `SpyMessage`，最大连接数 1。`SpyConnect`（第 235–274 行）保存客户端端口；`SpyDisconnect`（第 278–306 行）关闭客户端端口。
5. **`FltStartFiltering(MiniSpyData.Filter)`（第 213 行）**——从这一刻起必须能接收 I/O。
6. 失败路径（第 217–228 行）：依次关闭通信端口、`FltUnregisterFilter`（第 224 行）、删除非分页旁视列表。

注释：第 4 步的通信端口是用户态下发过滤规则、接收日志的唯一通道；端口未连接时样例仍会记录，但用户态收不到。

## 4. pre 回调 `SpyPreOperationCallback`（`minispy.c` 第 591–907 行）

- 声明在 `#pragma alloc_text(PAGE, ...)` 之外的 `NON_PAGED` 段（第 606–607 行）：pre 回调可能遇到分页路径上的 I/O，代码页必须常驻。
- 默认返回 `FLT_PREOP_SUCCESS_NO_CALLBACK`（第 625 行）；需要配对 post 时改为 `FLT_PREOP_SUCCESS_WITH_CALLBACK` 并设置 `*CompletionContext`（第 901–902 行）。
- 分配记录（第 650 行 `SpyNewRecord`）后，若 `FltObjects->FileObject != NULL`，查询文件名（第 669–672 行）：

```c
status = FltGetFileNameInformation(Data,
            FLT_FILE_NAME_NORMALIZED | MiniSpyData.NameQueryMethod,
            &nameInfo);
```

  第 657–665 行注释：样例默认 `FLT_FILE_NAME_QUERY_ALWAYS_ALLOW_CACHE_LOOKUP` 以便尽量取到名字；生产过滤器在安全时机应使用 `FLT_FILE_NAME_QUERY_DEFAULT`。
  失败时回退到 `FLT_FILE_NAME_OPENED | FLT_FILE_NAME_QUERY_ALWAYS_ALLOW_CACHE_LOOKUP`（第 727–730 行），再失败写入 `<NO NAME…>`（第 752–755 行）。
- `SPY_DEBUG_PARSE_NAMES` 开启时用 `FltParseFileNameInformation` 拆分路径（第 695–707 行）；`IRP_MJ_CREATE` 还解析 ECP（第 830–847 行）；记录写入后 `FltReleaseFileNameInformation`（第 871 行）释放名字信息。
- 调用 `SpyLogPreOperationData`（第 878 行）；对 `IRP_MJ_SHUTDOWN` 内联调用 post 后直接返回 `NO_CALLBACK`（第 885–897 行），因为系统关机路径不应再等待 post 调度。

## 5. post 回调 `SpyPostOperationCallback`（`minispy.c` 第 910–1045 行）

- 同样非分页；注释写明可能运行在 `DISPATCH_LEVEL`（第 926 行），因此只能使用非分页内存与不阻塞的 API。
- 从 `CompletionContext` 取回 pre 传入的 `RECORD_LIST`（第 955 行）。
- **分离标志**（第 962–966 行）：

```c
if (FlagOn(Flags, FLTFL_POST_OPERATION_DRAINING)) {
    SpyFreeRecord(recordList);
    return FLT_POSTOP_FINISHED_PROCESSING;
}
```

  实例正在拆卸时不再补全名字与 I/O 参数，直接释放，避免悬挂引用。
- 调用 `SpyLogPostOperationData`（第 972 行）；对重解析点把 `TagData` 复制到额外记录并截断到 `MAX_NAME_SPACE`（第 978–1015 行，记录类型 `RECORD_TYPE_FILETAG`）；`SpyLog(recordList)`（第 1021 行）投递给用户态；`IRP_MJ_CREATE` 成功时把文件登记进事务（第 1033–1042 行）；最后返回 `FLT_POSTOP_FINISHED_PROCESSING`（第 1044 行）。

## 6. 卸载与实例拆除

- `SpyFilterUnload`（第 309 行起）：注释（第 316–322 行）指出服务停止请求 `sc stop` 不能被拒绝，只有注册时带 `FLTREGFL_DO_NOT_SUPPORT_SERVICE_STOP` 才能阻止；随后 `FltUnregisterFilter`（第 344 行）。
- `SpyQueryTeardown`（第 354 行）：决定是否允许用户态分离实例。
- 结论：样例型微过滤器可由管理员停止服务而失效；检测体系要确认“过滤器当前处于已启动状态”，而不是只看驱动文件存在。

## 7. 从样例归纳的检测盲区

1. 未列入 `Callbacks[]` 的 IRP 类型不收。
2. 名字查询失败或只取到 `OPENED` 名字时，记录中的路径可能不完整或被重定向影响。
3. 更高的 altitude 若返回 `FLT_PREOP_COMPLETE`，本过滤器看不到该 I/O。
4. 文件系统之外的执行路径（手工映射、注册表、网络）不在微过滤器视野。
5. 驱动停止或卸载后观测终止。
