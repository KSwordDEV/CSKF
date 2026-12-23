# Foliage APX/异常触发变体睡眠混淆（R-C2X-217）
语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`ntdll.dll`、`advapi32.dll`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；当前进程内运行，无需跨进程权限；`ntdll.dll` 与 `advapi32.dll` 来自 System32；当前进程可分配 `MEM_PRIVATE` 页并创建挂起线程 ｜ 动作：`CreateEventW(<EVENT_NAME>) → CreateThread(CREATE_SUSPENDED) → NtGetContextThread → 派生 7 份 ROP CONTEXT（NtProtectVirtualMemory 改 RW → SystemFunction032 加密 → 受限等待 → 解密 → 还原 RX → NtGetContextThread 保存上下文 → 置完成事件）→ NtQueueApcThread(NtContinue) 串链 → NtAlertResumeThread/NtTestAlert 驱动；VEH 变体以自建 UD2 码页异常 + RtlAddFunctionTable + AddVectoredExceptionHandler 在处理器内重定向到同一 CONTEXT 链` ｜ 占位符：`<SLEEP_MS>`、`<RC4_KEY>`、`<EVENT_NAME>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-217，给出 Foliage 式「挂起线程 + APC/NtContinue 上下文链」睡眠混淆的离线教学实现，以及以 VEH 异常入口替代定时器/APC 唤醒路径的异常触发变体。程序只操作**自己的当前进程**：`CreateEventW` 创建命名事件、`CreateThread(..., CREATE_SUSPENDED, ...)` 建立挂起线程、`NtGetContextThread` 取初始上下文、派生 7 份 ROP `CONTEXT`（改 RW、加密、受限等待、解密、还原 RX、保存上下文、置完成事件）、`NtQueueApcThread(hThread, NtContinue, &ropCtxN, ...)` 依次投递、`NtAlertResumeThread` 与 `NtTestAlert` 驱动整条链。目标区是自分配的 `MEM_PRIVATE` 演示页，只填确定性测试字节模式并**从不执行**，不是真实载荷，不含网络、持久化、跨进程注入或真实密钥。

清单中的「APX/异常触发变体」在本卡实现为 `--variant veh`：不把 Intel APX（Advanced Performance Extensions）CPU 指令扩展当作 Windows 睡眠混淆 API（本卡不声称依赖 APX），而是用**自建 UD2 异常码页 + `RtlAddFunctionTable` + `AddVectoredExceptionHandler`** 作为出错异常入口，让 VEH 处理器消费 `0xC000001D` 并把异常上下文重定向到同一 `CONTEXT` 链。主线 `--variant apc` 保留 Foliage 公开实现的「新建挂起线程、APC 链、`NtAlertResumeThread` 唤醒、`[Rsp]=NtTestAlert` 串链」形态；加密改为 `advapi32!SystemFunction032`（RC4）而非公开实现的 `KSecDD` IOCTL，以便在隔离靶场无驱动条件下复现相同的「RW 密文窗口」。机制对照依据库内 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md) 第 1.6、5.2、7、8、9 节与 [检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)，并参照同专题 [Foliage 与 Fiber 睡眠混淆](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Foliage与Fiber.md)（R-C2X-38）与 [Ekko 计时器睡眠混淆](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)（R-C2X-37）。Foliage 上游源码未归档，本卡按机制描述自行编写，未复制其源码。

配置注入、JSON Lines 日志、退出码与错误短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。安全边界：全部示例只使用本机回环语义、自建进程内事件与占位符，不写真实地址、域名、令牌、凭据与密钥，不提供第三方规避部署步骤。证据状态为 **`文档核对`**：本卡为静态撰写与文档核对，未编译、未运行、未采集实机事件，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **事件、挂起线程与上下文模板**。`CreateEventW(nullptr, TRUE, FALSE, L"<EVENT_NAME>")` 建立手动重置命名事件作为受限等待对象；调用前 `SetLastError(0)`，若返回 `ERROR_ALREADY_EXISTS` 则关闭句柄并按 `E_VERIFY` 退出，避免复用或干扰既有同名对象。`CreateThread(nullptr, 0, Worker, nullptr, CREATE_SUSPENDED, &tid)` 以挂起态启动工作线程，**在恢复前**调用 `NtGetContextThread(hThread, &ropInit)` 取一份真实 `CONTEXT` 作模板，避免手填寄存器。公开 Foliage 用 `NtCreateThreadEx` 建挂起 ROP 线程并以 `NtGetContextThread` 取模板；本卡教学版改用 `CreateThread(CREATE_SUSPENDED)`，线程创建与挂起恢复观测面等价。所有派生 `CONTEXT` 只改 `Rip`、`Rsp`、`Rcx`（`ChainState*` 参数）与易失参数 `Rdx/R8/R9`，保留捕获到的其余寄存器，并置 `ContextFlags=CONTEXT_FULL`。

2. **APC 只在可警告等待时交付**：`NtQueueApcThread` 只把 APC 排入目标线程队列，线程不在 alertable 状态时不会派发；公开 Foliage 新建的 ROP 线程由启动路径进入等待后用 `NtAlertResumeThread` 唤醒并开始投递。本卡 APC 变体让工作线程入口执行 `SleepEx(INFINITE, TRUE)` 进入可警告等待，主线程先排完 `NtContinue` APC 再调用 `NtAlertResumeThread`；若线程从未进入可警告等待、或某一步 `NtContinue` 把执行流带到非法地址，链会停在队列未派发状态并表现为超时挂起。为此主线程用 `WaitForMultipleObjects` 同时等待完成事件与工作线程句柄，超时后按失败路径恢复页面并终止自建工作线程。

3. **`[Rsp]=NtTestAlert` 串链表与专用返回槽栈**。每份 `CONTEXT` 的 `Rip` 指向一个步骤包装函数、`Rsp` 指向专用 64 KiB 栈缓冲中的独立槽位，槽位满足 x64 函数入口 `Rsp % 16 == 8`；槽内 `[Rsp]` 写 `ntdll!NtTestAlert`，`[Rsp+8]` 写终止兜底函数 `StepTerminate`。步骤函数 `ret` 后进入 `NtTestAlert`，后者立即派发队列中的下一个 APC（`NtContinue` + 下一份 `CONTEXT`），因此上一步返回会自动触发下一步；最后一个步骤槽的 `[Rsp]` 直接写 `StepTerminate`，由 `RtlExitUserThread(0)` 结束工作线程。槽位必须位于自有缓冲而不是捕获到的原线程栈，避免步骤调用与内核 APC 派发帧互相覆盖；栈槽不可用或链断时由兜底函数退出，而不是返回到未布局的栈帧。

4. **7 个步骤与保护/加密边界**。步骤顺序固定为 `StepProtectRW`（`NtProtectVirtualMemory` 将演示区 `PAGE_EXECUTE_READ` 降为 `PAGE_READWRITE` 并核对 `OldProtect` 等于基线）→ `StepEncrypt`（`SystemFunction032(&data, &key)`，`data`/`key` 为 `LAB_USTRING`：`Length`、`MaximumLength`、`Buffer`）→ `StepWait`（`NtWaitForSingleObject(evtSignal, FALSE, &timeout)`，非告警、负相对超时为 `sleep_ms+10000` ms 的上界）→ `StepDecrypt`（同一 RC4 密钥再次调用 `SystemFunction032` 还原，并用 FNV-1a 摘要核对明文）→ `StepRestoreRX`（`NtProtectVirtualMemory` 按基线 `PAGE_EXECUTE_READ` 恢复）→ `StepSaveContext`（`NtGetContextThread(hWorker, &savedCtx)` 保存运行中线程上下文）→ `StepSignalDone`（`SetEvent(evtDone)`）。步骤函数与上下文、密钥、演示区元数据都在 EXE 映像或独立缓冲中，不在加密目标区；任一步 NTSTATUS 非 0 时置 `chainFailed` 并跳过后续危险动作，主线程据 `doneFlag`/`chainFailed` 与超时判定失败。`SystemFunction032` 是未文档化导出，参数顺序为 `(Data, Key)`，与公开 Ekko 注释写反的顺序不同；本卡按真实参数顺序调用并校验导出位于 `advapi32.dll` 映像内。

5. **VEH/异常触发变体（`--variant veh`）**。自建可执行码页写入 `0F 0B`（`UD2`，触发 `STATUS_ILLEGAL_INSTRUCTION = 0xC000001D`）与 `C3`，在页内偏移 `0x80` 放 `RUNTIME_FUNCTION`（`Begin=0`、`End=3`、`UnwindInfoAddress=0x100`），偏移 `0x100` 放最小叶函数 `UNWIND_INFO`（`Version=1`、0 个 unwind code），先调用 `RtlAddFunctionTable(rf, 1, (DWORD64)stubBase)` 覆盖自建代码，再 `AddVectoredExceptionHandler(1, VehHandler)` 注册首轮 VEH。工作线程入口调用码页触发 `UD2`；VEH 处理器只在异常码为 `0xC000001D` 且异常地址落在自建码页时处理，调用 `RtlLookupFunctionEntry` 确认函数表覆盖，随后把 `ropCtx[0]` 整份复制到 `ExceptionRecord->ContextRecord` 并返回 `EXCEPTION_CONTINUE_EXECUTION`，异常被消费后线程从 S1 步骤继续，S1 返回进入 `NtTestAlert` 派发预先排好的 S2–S7 APC。**失败分支**：VEH 未消费异常（未注册、条件不匹配或函数表查找失败返回 `EXCEPTION_CONTINUE_SEARCH`）时，`UD2` 成为未处理异常，进程以 `0xC000001D` 崩溃；VEH 变体只排队 `ropCtx[1..6]`，若 S1 也排队会导致 S1 返回后再次执行 S1 的循环；`AddVectoredExceptionHandler` 注册失败或 `RtlAddFunctionTable` 返回 FALSE 均按退出 3 拒绝，且在异常发生前清理。

6. **CET/CFG、架构与版本约束**。启用阴影栈（CET Shadow Stack）、CFG 或 ACG 时，`NtContinue`/VEH 改写 `Rip`/`Rsp` 与 `ret` 到 `NtTestAlert` 可能被硬件/加载器校验拦截，属本卡**未核实项**；启用 `CET` 的进程可能在首次上下文恢复时异常终止，因此失败路径只能清理当前自建进程，最终回滚依赖快照或重启隔离虚拟机。`NtContinue`、`NtQueueApcThread`、`NtAlertResumeThread`、`NtTestAlert`、`RtlExitUserThread` 等导出随 Windows 版本变化，本卡按名称从 System32 的 `ntdll.dll` 解析并校验地址属于该模块映像；32 位构建因 `CONTEXT` 布局与 `Rsp` 语义不同直接编译失败。APC 链以 `NtContinue` 直接作为 APC 例程时依赖内核以 `Rcx=&ctx`、`Rdx=0`（`TestAlert=FALSE`）调用；若系统传入非零第二参数，`NtContinue` 可能在返回前尝试派发更多 APC，应改为包装例程。

7. **`--selftest` 只读模式**。只解析四层配置、校验占位符范围与 JSON/编码规则，向 `stdout` 输出版本、模式、`sleep_ms`、`event_name`、密钥长度、目标区字节数与 `no_memory_write=1`；**不调用 `CreateEventW`、`CreateThread`、`VirtualAlloc`、`NtProtectVirtualMemory`、`SystemFunction032`、`NtQueueApcThread`、`AddVectoredExceptionHandler` 或 `RtlAddFunctionTable`，不写内存、不创建对象**。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡实际用到的项。`<SLEEP_MS>`、`<RC4_KEY>`、`<EVENT_NAME>` 为本卡按需求行与 D02 命名规则新增，跨卡复用前应先登记 D02 第 2 节并同步 D18 术语表；`<CONFIG_FILE>` 与 `<LOG_LEVEL>` 沿用 D02 2.4。运行时不在源码中硬编码真实密钥；`<RC4_KEY>` 为 `secret` 类型，无编译期默认宏，只接受命令行、环境变量或运行时不入库的 JSON 注入。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<SLEEP_MS>`（本卡新增） | uint32，默认 `2000`；范围 `1`–`600000` 毫秒 | `sleep_ms` | `CSKF_SLEEP_MS` | `CSKF_SLEEP_MS_DEFAULT` | `--sleep-ms` | 睡眠窗口长度；决定主线程等待多久后 `SetEvent` 放行 `StepWait`，同时决定 `NtWaitForSingleObject` 的受限超时上界（`sleep_ms+10000`） |
| `<RC4_KEY>`（本卡新增） | secret，默认无（必填）；`16`–`64` 字符，仅 `[A-Za-z0-9._-]`；仅隔离靶场测试值 | `rc4_key` | `CSKF_RC4_KEY` | 禁止（不得编译进源码） | `--rc4-key`（不推荐，进程列表可见） | 传入 `SystemFunction032` 的临时 RC4 密钥；日志只记 `key_len`，结束后 `SecureZeroMemory`；JSON 示例留空，需运行时注入 |
| `<EVENT_NAME>`（本卡新增） | string，默认 `cskf-lab-sleep-event`；`1`–`64` 字符，仅 `[A-Za-z0-9_.-]` | `event_name` | `CSKF_EVENT_NAME` | `CSKF_EVENT_NAME_DEFAULT` | `--event-name` | `CreateEventW` 的命名手动重置事件名，供 `StepWait` 受限等待；同名对象已存在时按 `E_VERIFY` 退出，不覆盖他人对象 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容；默认文件缺失时跳过文件层并记 WARN |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有程序选项（非 D02 占位符，仅命令行）：`--variant apc|veh`（默认 `apc`，`veh` 为异常触发变体）、`--selftest`（只读配置与参数核对）、`--help`（打印用法退出 0）。合并顺序为命令行 > `CSKF_*` 环境变量（空值视为未设置）> JSON 字段 > 编译期默认宏（`<RC4_KEY>` 无默认）。错误分类：未知参数、缺值、非枚举值、`--sleep-ms` 越界、`event_name` 或 `--rc4-key` 格式不符、显式配置文件不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB 或尾随内容退出 3（`E_JSON`）；JSON 字段类型不符退出 3（`E_VERIFY`）；配置读取被拒退出 4（`E_PERM`）；其他读取失败退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（仅本卡字段；合法 JSON，可用 `jq -e . cskf.json` 校验；`rc4_key` 留空表示不在文件中提供，运行时经 `CSKF_RC4_KEY` 注入）：

```json
{
  "sleep_ms": 2000,
  "event_name": "cskf-lab-sleep-event",
  "rc4_key": "",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场的临时目录使用；文件不含真实令牌、凭据、公网地址与密钥，测试后删除，不提交入库；`event_name` 不得与宿主中既有事件对象重名。
检测/噪声：读取配置文件不产生目标侧内存改动；`config.loaded` 只记 `sleep_ms`、`event_name`、`key_len`、`variant`、`log_level` 与是否加载了 JSON，不打印 `rc4_key` 原文与配置全文。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `foliageapx`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`（目标区/载荷字节数）。事件名：`config.load`、`config.loaded`、`config.unknown_field`、`selftest.begin`、`selftest.ok`、`fatal`、`runtime.ready`、`region.allocated`、`region.baseline`、`event.created`、`thread.created`、`context.initial`、`context.derived`、`apc.queued`、`thread.resumed`、`step.protect_rw`、`step.encrypted`、`step.wait_begin`、`step.wait_done`、`step.decrypted`、`step.protect_rx`、`step.context_saved`、`step.done`、`sleep.window`、`chain.done`、`func.table_added`、`veh.registered`、`exception.stub`、`veh.exception`、`veh.redirect`、`recovery.forced`、`cleanup.done`。日志为本程序自产记录，不是系统遥测。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"foliageapx","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: variant=apc sleep_ms=2000 event_name=cskf-lab-sleep-event key_len=16 log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"foliageapx","event":"region.baseline","session_id":"","task_id":"","rc":0,"msg":"demo region baseline PAGE_EXECUTE_READ (0x20) captured","bytes":16384}
{"ts":"2026-12-23T08:00:00.136Z","level":"INFO","component":"foliageapx","event":"apc.queued","session_id":"","task_id":"","rc":0,"msg":"APC queued: routine=NtContinue index=0"}
{"ts":"2026-12-23T08:00:00.145Z","level":"INFO","component":"foliageapx","event":"step.encrypted","session_id":"","task_id":"","rc":0,"msg":"RW window: SystemFunction032 encrypted demo region","bytes":16384}
{"ts":"2026-12-23T08:00:02.150Z","level":"INFO","component":"foliageapx","event":"chain.done","session_id":"","task_id":"","rc":0,"msg":"APC context chain finished; protection restored"}
```

条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`veh` 变体另出现 `func.table_added`、`veh.registered`、`exception.stub`、`veh.exception`、`veh.redirect`。
检测/噪声：日志只含阶段、长度、索引与结果，不含 `rc4_key` 原文、测试区字节与绝对地址；写入文件属于调用方受控重定向，不是目标侧系统遥测。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；APC 链或 VEH 异常触发链完成、明文摘要一致、保护恢复且清理成功 |
| 1 | `E_ARG` | 未知参数或缺值；`--variant` 非 `apc`/`veh`；`--log-level` 非枚举；`--sleep-ms` 非十进制或越界；`--event-name` 或 `--rc4-key` 格式不符；`<RC4_KEY>` 缺失；显式 `--config`/`CSKF_CONFIG` 不存在或路径非法 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `CreateThread`、`CreateEventW`、`AddVectoredExceptionHandler`、`VirtualAlloc` 非权限错误；`NtWaitForSingleObject` 等待失败；主线程等待链完成超时；未预期 C++ 异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法/编码/重复键/尾随内容等（`E_JSON`）；JSON 字段类型不符、`rc4_key` 缺失、同名事件已存在、`ntdll`/`advapi32` 不在 System32 或导出不在模块映像、`NtProtectVirtualMemory`/`NtQueueApcThread`/`NtGetContextThread`/`SystemFunction032` 返回非 0、解密后摘要不符、`RtlAddFunctionTable` 失败、VEH 未消费异常导致未处理崩溃前的校验失败（`E_VERIFY`） |
| 4 | `E_PERM` | `VirtualAlloc` 或 `VirtualProtect`/`NtProtectVirtualMemory` 返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`；配置文件读取被拒（`E_PERM`） |

构建：`cl /nologo /EHa /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS FoliageAPX异常触发睡眠混淆.cpp kernel32.lib`（MSVC 19.3x 及以上、VS 2022 x64 工具、Windows SDK 10.0.22621；输出 `FoliageAPX异常触发睡眠混淆.exe`，编译产物不提交；`/EHa` 让部分 SEH 异常进入 `catch(...)` 触发恢复）。

校验：`CSKF_RC4_KEY=<RC4_KEY> FoliageAPX异常触发睡眠混淆.exe --selftest`（只读核对四层配置、占位符约束与模式选项，不创建事件/线程、不分配目标页、不注册 VEH；期望 `stdout` 最后一行 `selftest ok: ... no_memory_write=1` 且退出 0；缺 `<RC4_KEY>` 或非法配置退出 1/3/4；`stderr` JSON Lines 可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；本卡未在实机编译或运行）。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉每块首行的 `FoliageAPX异常触发睡眠混淆.cpp 第 n/13 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件 `FoliageAPX异常触发睡眠混淆.cpp`。第 1–6 段为 D02 声明、日志、JSON 配置与命令行；第 7–10 段为模块解析、目标区与 APC 链；第 11 段为 VEH 异常触发变体；第 12–13 段为恢复清理、自检与入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节编写，只写意图、约束与失败走向；所有演示地址、事件名与密钥均为隔离靶场占位值。

### 1. 文件头、编译期常量、API 类型与共享状态

本段给出 `FoliageAPX异常触发睡眠混淆.cpp` 的 x64 编译前提、Windows 与标准库头文件、D02 编译期默认宏、链步数与缓冲常量，以及 `Config`、`CliOptions`、`CardError`、`LAB_USTRING`、`NtdllApi`、`ChainState` 与全局对象。`ChainState` 在 EXE 映像内明文保存目标区元数据、密钥字节、事件/线程句柄与 7 份派生 `CONTEXT`，不进入加密区；`NtdllApi` 集中保存运行时解析的导出指针，任何版本差异都在解析阶段转入失败退出。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 1/13 段：文件头、编译期常量、API 类型与共享状态
// R-C2X-217：仅在自有隔离靶场进程内演示 Foliage 式 APC 上下文链与 VEH 异常触发变体。
// 输入来自 --config/CSKF_CONFIG、CSKF_* 环境变量、JSON 与 --selftest/--variant/--help；
// 输出为 stderr JSON Lines 日志与 stdout 自检摘要，不写盘、不联网、不执行真实载荷。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN64
#error "R-C2X-217 requires MSVC x64: CONTEXT layout and ROP stack assume 64-bit."
#endif
#include <windows.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwctype>
#include <exception>
#include <string>
#include <vector>

namespace {

// D02 编译期默认宏：仅当命令行、CSKF_* 环境变量与 JSON 都未提供时兜底。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_SLEEP_MS_DEFAULT
#define CSKF_SLEEP_MS_DEFAULT 2000u
#endif
#ifndef CSKF_EVENT_NAME_DEFAULT
#define CSKF_EVENT_NAME_DEFAULT "cskf-lab-sleep-event"
#endif

// 组件名、D02 配置/日志上限、靶场默认值、链步数与专用栈布局常量。
constexpr const char* kComponent = "foliageapx";
constexpr size_t kMaxCfgBytes = 1048576u;
constexpr size_t kMaxPathChars = 260u;
constexpr size_t kMaxLogMsg = 256u;
constexpr DWORD kMinSleepMs = 1u, kMaxSleepMs = 600000u;
constexpr SIZE_T kTargetSize = 16384u;        // 4 个 4 KiB 页的 MEM_PRIVATE 测试区
constexpr SIZE_T kChainStackSize = 65536u;    // 7 个步骤共用的返回槽栈缓冲
constexpr DWORD kSlotStride = 0x400u;         // 每个 CONTEXT 返回槽的间隔
constexpr DWORD kStepCount = 7u;              // S1..S7：改 RW→加密→等待→解密→还原→存上下文→完成
constexpr DWORD kStubPageSize = 4096u;        // VEH 变体自建码页大小
constexpr DWORD kStubHeaderOffset = 0x80u;    // RUNTIME_FUNCTION 在码页内的偏移
constexpr DWORD kStubUnwindOffset = 0x100u;   // 最小 UNWIND_INFO 在码页内的偏移
constexpr DWORD kStatusIllegalInstruction = 0xC000001DL;  // UD2 触发的异常码

// 变体枚举：0=APC 链（Foliage 主线），1=VEH 异常触发变体（清单“APX/异常触发”标签）。
enum VariantKind { VARIANT_APC = 0, VARIANT_VEH = 1 };
// D02 四个日志级别，数值递增表示严重度递增，用于 emitLog 阈值过滤。
enum LogLevel { LVL_DEBUG = 0, LVL_INFO = 1, LVL_WARN = 2, LVL_ERROR = 3 };

// Config：四层配置合并后的运行参数；configExplicit 标记配置来自 --config 或 CSKF_CONFIG。
struct Config {
    std::string configPath = CSKF_CONFIG_DEFAULT;
    bool configExplicit = false;
    bool selftest = false;
    int logLevel = LVL_INFO;
    std::string logLevelName = "INFO";
    DWORD sleepMs = CSKF_SLEEP_MS_DEFAULT;
    std::string eventName = CSKF_EVENT_NAME_DEFAULT;
    std::string rc4Key;                       // secret：仅运行时注入，日志只记长度
    int variant = VARIANT_APC;
};

// CliOptions：保存命令行显式值与 hasXxx 标记，供四层合并判断优先级。
struct CliOptions {
    std::string configPath, logLevel, sleepMs, eventName, rc4Key, variant;
    bool explicitConfig = false, hasLogLevel = false, hasSleepMs = false;
    bool hasEventName = false, hasRc4Key = false, hasVariant = false;
    bool selftest = false;
};

// CardError：受控异常，code 为 D02 退出码 0..4，shortCode 为 E_* 短码，detail 写入 fatal.err。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};

// LAB_USTRING：SystemFunction032 的输入结构（Length/MaximumLength/Buffer）。
struct LAB_USTRING {
    ULONG Length;
    ULONG MaximumLength;
    PUCHAR Buffer;
};

// ntdll/advapi32 导出原型；全部运行时解析，不链接 ntdll.lib/advapi32.lib 导入库。
using PFN_NT_CONTINUE = NTSTATUS (NTAPI*)(PCONTEXT, BOOLEAN);
using PFN_NT_GET_CONTEXT_THREAD = NTSTATUS (NTAPI*)(HANDLE, PCONTEXT);
using PFN_NT_QUEUE_APC_THREAD = NTSTATUS (NTAPI*)(HANDLE, PVOID, PVOID, PVOID, PVOID);
using PFN_NT_ALERT_RESUME_THREAD = NTSTATUS (NTAPI*)(HANDLE, PULONG);
using PFN_NT_TEST_ALERT = NTSTATUS (NTAPI*)();
using PFN_NT_PROTECT_VM = NTSTATUS (NTAPI*)(HANDLE, PVOID*, PSIZE_T, ULONG, PULONG);
using PFN_NT_WAIT_OBJECT = NTSTATUS (NTAPI*)(HANDLE, BOOLEAN, PLARGE_INTEGER);
using PFN_RTL_EXIT_USER_THREAD = VOID (NTAPI*)(ULONG);
using PFN_SYSTEM_FUNCTION032 = NTSTATUS (NTAPI*)(LAB_USTRING*, LAB_USTRING*);
using PFN_STEP = VOID (NTAPI*)(struct ChainState*);

// NtdllApi：集中保存本卡用到的导出指针；任一项为空或不在目标模块映像内即拒绝运行。
struct NtdllApi {
    PFN_NT_CONTINUE pNtContinue = nullptr;
    PFN_NT_GET_CONTEXT_THREAD pNtGetContextThread = nullptr;
    PFN_NT_QUEUE_APC_THREAD pNtQueueApcThread = nullptr;
    PFN_NT_ALERT_RESUME_THREAD pNtAlertResumeThread = nullptr;
    PFN_NT_TEST_ALERT pNtTestAlert = nullptr;
    PFN_NT_PROTECT_VM pNtProtectVirtualMemory = nullptr;
    PFN_NT_WAIT_OBJECT pNtWaitForSingleObject = nullptr;
    PFN_RTL_EXIT_USER_THREAD pRtlExitUserThread = nullptr;
    PFN_SYSTEM_FUNCTION032 pSystemFunction032 = nullptr;
};

// ChainState：主线程、APC 链步骤与 VEH 处理器共享的明文状态；位于 EXE 映像，不入加密区。
struct ChainState {
    PVOID targetBase = nullptr;          // 自分配 MEM_PRIVATE 测试区基址
    SIZE_T targetSize = 0;               // 测试区长度（页对齐）
    DWORD baselineProtect = PAGE_EXECUTE_READ;
    DWORD oldProtectDuringRW = 0;        // S1 返回的旧保护，用于核对基线
    LONG protectChanged = 0;             // 1 表示已从 RX 降为 RW
    LONG encrypted = 0;                  // 1 表示目标区处于密文窗口
    LONG chainFailed = 0;                // 任一步失败时置 1，主线程据此判 E_VERIFY
    LONG doneFlag = 0;                   // S7 置 1，与 evtDone 共同表示完成
    LONG vehDriven = 0;                  // VEH 处理器只重定向一次，避免异常循环
    LONG exceptionCount = 0;             // VEH 捕获计数
    DWORD exceptionCode = 0;             // 捕获到的异常码
    DWORD sleepMs = 0;                   // 配置合并后的睡眠窗口
    BYTE key[64] = {};                   // RC4 临时密钥（secret，不写日志）
    ULONG keyLen = 0;
    UINT64 plainHash = 0;                // 加密前明文 FNV-1a 摘要
    HANDLE hWorker = nullptr;            // 挂起/运行中的工作线程句柄
    HANDLE evtSignal = nullptr;          // <EVENT_NAME> 命名手动重置事件
    HANDLE evtDone = nullptr;            // 未命名手动重置完成事件
    PVOID chainStack = nullptr;          // 专用返回槽栈缓冲
    SIZE_T chainStackSize = 0;
    PVOID stubBase = nullptr;            // VEH 变体自建可执行码页
    SIZE_T stubSize = 0;
    LONG funcTableAdded = 0;             // 1 表示已登记 RtlAddFunctionTable
    PVOID vehHandle = nullptr;           // AddVectoredExceptionHandler 返回句柄
    NTSTATUS protectStatus = 0, encryptStatus = 0, waitStatus = 0;
    NTSTATUS decryptStatus = 0, restoreStatus = 0, contextStatus = 0;
    alignas(16) CONTEXT ropInit{};       // 挂起线程初始上下文模板
    alignas(16) CONTEXT ropCtx[kStepCount]{};  // 7 份派生 ROP CONTEXT
    alignas(16) CONTEXT savedCtx{};      // S6 用 NtGetContextThread 保存的上下文
    ULONG_PTR slots[kStepCount] = {};    // 各步返回槽地址（专用栈内）
    std::string eventName;               // 事件名副本，供日志与核对
    int variant = VARIANT_APC;           // 当前运行变体
};

// 全局日志阈值、解析后的 API 表、advapi32 模块句柄与唯一共享状态。
int g_logLevel = LVL_INFO;
NtdllApi g_nt{};
HMODULE g_advapi = nullptr;
ChainState g_state{};
```

条件：见卡头前提；本段另需以 MSVC 19.3x x64 与 Windows SDK 10.0.22621 编译，`_WIN32_WINNT`、`WIN32_LEAN_AND_MEAN` 与 `NOMINMAX` 在包含 `windows.h` 前生效；默认宏只作隔离靶场兜底。
检测/噪声：无独立行为，随主流程（配置加载、目标区准备与上下文链）触发；本段只有编译期声明与静态存储，不创建线程、事件、内存保护或网络行为。

### 2. D02 JSON Lines 日志、转义与 UTF-8 校验

本段实现 `stderr` 上的 D02 JSON Lines 输出与基础文本工具：`levelOf` 解析日志级别，`jsonEscape` 按 RFC 8259 转义控制字符，`utcNow` 生成带 `Z` 的 UTC 毫秒时间戳，`emitLog` 按阈值过滤并输出固定字段，`winErr` 格式化 Win32 错误码，`toWide` 把 ANSI 路径/事件名转为 UTF-16，`validUtf8` 在 JSON 解析前拒绝 BOM、非法续字节、过长编码、越界与代理区码点。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 2/13 段：D02 JSON Lines 日志、转义与 UTF-8 校验
// levelOf：把级别名映射为 0..3 阈值；非法枚举返回 -1，调用方按 E_ARG 拒绝配置。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return LVL_DEBUG;
    if (!std::strcmp(s, "INFO")) return LVL_INFO;
    if (!std::strcmp(s, "WARN")) return LVL_WARN;
    if (!std::strcmp(s, "ERROR")) return LVL_ERROR;
    return -1;
}

// jsonEscape：转义 msg/err 中的引号、反斜杠与 C0 控制字符，输出不含外层引号。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        // 双引号与反斜杠必须加反斜杠，C0 控制字符写成 \u00xx
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20u) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}

// utcNow：取系统时钟生成 RFC 3339 UTC 毫秒时间戳（YYYY-MM-DDTHH:MM:SS.mmmZ）。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    char b[40];
    // 固定 UTC 不使用本地时区，毫秒三位补零并附 Z 后缀
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}

// emitLog：按 D02 第 4 节向 stderr 输出一行 JSON Lines；低于阈值直接丢弃。
// 输入级别数值/名称、事件名、rc（0..4）、msg，以及可选 err 与 bytes；写失败不影响退出码。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    // 阈值过滤：低于当前日志级别的消息不输出，session_id/task_id 固定空串
    if (lvl < g_logLevel) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + jsonEscape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, kMaxLogMsg)) + "\"";
    // 可选 err 仅在非空时追加并限长，避免控制字符破坏单行结构
    if (err && *err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, kMaxLogMsg)) + "\"";
    // 可选 bytes 仅在非负时出现，用于记录目标区长度，不写内存地址
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    // 追加对象结束符并刷新 stderr，重定向到受控文件时可实时落盘
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}

// winErr：把 Win32 错误码格式化为固定英文文本，避免 FormatMessage 的本地化差异。
std::string winErr(DWORD e) {
    char b[64];
    std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}

// toWide：把 argv/配置中的 ANSI 字符串转为 UTF-16，供 CreateEventW 与路径 API 使用。
std::wstring toWide(const char* s) {
    if (!s || !*s) return {};
    // 先查询所需 wchar_t 数量（含结尾 NUL），再分配并转换
    int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n);
    // 去掉结尾 NUL，保留纯文本
    w.resize(static_cast<size_t>(n - 1));
    return w;
}

// validUtf8：按 RFC 3629 校验输入是否为无 BOM 的合法 UTF-8；拒绝截断、过长编码、越界与代理项。
bool validUtf8(const std::string& s) {
    // D02 要求 JSON 无 UTF-8 BOM，前缀 EF BB BF 直接判非法
    if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
        static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF)
        return false;
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        // ASCII 单字节直接前进；否则按首字节高位确定 2/3/4 字节长度
        if (c < 0x80u) { ++i; continue; }
        size_t n = (c & 0xE0u) == 0xC0u ? 2 : (c & 0xF0u) == 0xE0u ? 3 :
                   (c & 0xF8u) == 0xF0u ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        // 取首字节低位有效位作为码点初值，再逐字节校验 10xxxxxx 续字节
        unsigned int cp = c & (0x7Fu >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0u) != 0x80u) return false;
            cp = (cp << 6) | (d & 0x3Fu);
        }
        // 拒绝过长编码、大于 U+10FFFF 与 UTF-16 代理区码点
        if ((n == 2 && cp < 0x80u) || (n == 3 && cp < 0x800u) ||
            (n == 4 && cp < 0x10000u) || cp > 0x10FFFFu ||
            (cp >= 0xD800u && cp <= 0xDFFFu)) return false;
        i += n;
    }
    return true;
}
```

条件：见卡头前提；本段另需 `stderr` 可写，`toWide` 依赖当前 ANSI 代码页；日志写失败不改变退出码与流程。
检测/噪声：无独立行为，随主流程触发；`emitLog` 产生程序自产 `stderr` JSON Lines，不含密钥、测试区字节与绝对地址，写入文件由调用方重定向产生。

### 3. 严格 JSON 字符串/数值解析与未知值跳过

本段实现 RFC 8259 子集的词法与值跳过：`skipWs` 处理空白，`hexVal`/`appendUtf8` 与 `parseJsonString` 解码字符串与 `\uXXXX`，`parseJsonNumber` 区分整数与小数/指数并防止无符号溢出，`skipJsonValue` 对未知字段的值递归做语法校验（深度上限 16）。所有函数只操作内存文本，语法错误返回 `false`，由调用方统一归 `E_JSON`（退出 3）。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 3/13 段：严格 JSON 字符串/数值解析与未知值跳过
// skipWs：跳过 RFC 8259 允许的空格、制表、回车与换行；输入文本与游标 p，原地推进 p。
void skipWs(const std::string& s, size_t& p) {
    // 只消费四种 JSON 空白字符，其他字符留给调用方判定
    while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p;
}

// hexVal：把单个十六进制字符转为 0..15；非法字符返回 -1，供 \u 转义失败判断。
int hexVal(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

// appendUtf8：把码点追加为 UTF-8 字节序列；拒绝代理区与超 U+10FFFF，成功返回 true。
bool appendUtf8(std::string& out, unsigned int cp) {
    // 代理区与越界码点在 JSON 字符串中不是独立合法码点，直接拒绝
    if (cp > 0x10FFFFu || (cp >= 0xD800u && cp <= 0xDFFFu)) return false;
    // 按码点范围写 1–4 字节 UTF-8 序列
    if (cp <= 0x7Fu) out += static_cast<char>(cp);
    else if (cp <= 0x7FFu) {
        out += static_cast<char>(0xC0u | (cp >> 6));
        out += static_cast<char>(0x80u | (cp & 0x3Fu));
    } else if (cp <= 0xFFFFu) {
        out += static_cast<char>(0xE0u | (cp >> 12));
        out += static_cast<char>(0x80u | ((cp >> 6) & 0x3Fu));
        out += static_cast<char>(0x80u | (cp & 0x3Fu));
    } else {
        out += static_cast<char>(0xF0u | (cp >> 18));
        out += static_cast<char>(0x80u | ((cp >> 12) & 0x3Fu));
        out += static_cast<char>(0x80u | ((cp >> 6) & 0x3Fu));
        out += static_cast<char>(0x80u | (cp & 0x3Fu));
    }
    return true;
}

// parseJsonString：解析双引号 JSON 字符串并解码转义；未闭合、裸控制字符或非法转义返回 false。
bool parseJsonString(const std::string& s, size_t& p, std::string& out) {
    // 起始必须是双引号，随后清空输出缓冲准备接收解码结果
    if (p >= s.size() || s[p] != '"') return false;
    ++p; out.clear();
    while (p < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[p++]);
        // 未转义闭合引号结束字符串；裸 C0 控制字符在 JSON 中非法
        if (c == '"') return true;
        if (c < 0x20u) return false;
        // 普通字节（含 UTF-8 多字节）原样写入；反斜杠进入转义分支
        if (c != '\\') { out += static_cast<char>(c); continue; }
        // 反斜杠后必须有字符，否则字符串被截断
        if (p >= s.size()) return false;
        char e = s[p++];
        // 常见单字符转义按 RFC 8259 映射为对应字符
        switch (e) {
            case '"': out += '"'; break;
            case '\\': out += '\\'; break;
            case '/': out += '/'; break;
            case 'b': out += '\b'; break;
            case 'f': out += '\f'; break;
            case 'n': out += '\n'; break;
            case 'r': out += '\r'; break;
            case 't': out += '\t'; break;
            case 'u': {
                // \uXXXX 必须完整 4 位十六进制；代理项由 appendUtf8 拒绝
                if (p + 4 > s.size()) return false;
                unsigned int cp = 0;
                for (int k = 0; k < 4; ++k) {
                    int d = hexVal(s[p++]);
                    if (d < 0) return false;
                    cp = (cp << 4) | static_cast<unsigned int>(d);
                }
                if (!appendUtf8(out, cp)) return false;
                break;
            }
            default: return false;
        }
    }
    return false;
}

// parseJsonNumber：按 RFC 8259 校验数字词法；isInt 表示无小数/指数，negative 表示前导负号。
// 输入文本与游标 p，输出 isInt/negative/intVal；非法语法返回 false，调用方归 E_JSON。
bool parseJsonNumber(const std::string& s, size_t& p, bool& isInt, bool& negative, UINT64& intVal) {
    isInt = true; negative = false; intVal = 0;
    // 记录起始位置，至少消费一个数字后返回成功
    size_t start = p;
    // 可选负号；负整数的数值部分仍解析，由调用方按越界处理
    if (p < s.size() && s[p] == '-') { negative = true; ++p; }
    if (p >= s.size()) return false;
    // 整数部分禁止前导零：0 后不能再跟数字，1..9 后累计并检查溢出
    if (s[p] == '0') ++p;
    else if (s[p] >= '1' && s[p] <= '9') {
        while (p < s.size() && s[p] >= '0' && s[p] <= '9') {
            UINT64 d = static_cast<UINT64>(s[p] - '0');
            if (intVal > (UINT64_MAX - d) / 10u) return false;
            intVal = intVal * 10u + d; ++p;
        }
    } else return false;
    // 小数部分存在即不是整数，仍消费完整数字字面量
    if (p < s.size() && s[p] == '.') {
        isInt = false; ++p;
        if (p >= s.size() || s[p] < '0' || s[p] > '9') return false;
        while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p;
    }
    // 指数部分要求 e/E、可选正负号与至少一位数字
    if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
        isInt = false; ++p;
        if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
        if (p >= s.size() || s[p] < '0' || s[p] > '9') return false;
        while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p;
    }
    // 起止位置不同才表示至少消费了一个数字
    return p > start;
}

// skipJsonValue：递归校验并跳过一个未知字段的 JSON 值；深度上限 16，语法错误返回 false。
bool skipJsonValue(const std::string& s, size_t& p, int depth) {
    skipWs(s, p);
    if (depth > 16 || p >= s.size()) return false;
    char c = s[p];
    // 字符串值交给 parseJsonString，对象与数组递归校验成员
    if (c == '"') { std::string tmp; return parseJsonString(s, p, tmp); }
    if (c == '{' || c == '[') {
        char close = (c == '{') ? '}' : ']';
        ++p; skipWs(s, p);
        // 空对象 {} 或空数组 [] 直接结束
        if (p < s.size() && s[p] == close) { ++p; return true; }
        for (;;) {
            // 对象成员先解析字符串键与冒号；数组元素直接解析值
            if (close == '}') {
                skipWs(s, p);
                std::string key;
                if (!parseJsonString(s, p, key)) return false;
                skipWs(s, p);
                if (p >= s.size() || s[p] != ':') return false;
                ++p;
            }
            if (!skipJsonValue(s, p, depth + 1)) return false;
            skipWs(s, p);
            if (p >= s.size()) return false;
            // 遇到闭合括号结束；遇到逗号继续下一成员；其他字符非法
            if (s[p] == close) { ++p; return true; }
            if (s[p] != ',') return false;
            ++p;
        }
    }
    // true/false/null 按完整字面量匹配，避免只匹配前缀
    for (const char* lit : {"true", "false", "null"}) {
        size_t n = std::strlen(lit);
        if (s.compare(p, n, lit) == 0) { p += n; return true; }
    }
    // 其余值只可能是数字，按严格数字词法校验
    bool isInt = false, negative = false; UINT64 ignored = 0;
    return parseJsonNumber(s, p, isInt, negative, ignored);
}
```

条件：见卡头前提；本段为纯内存解析，输入文本由第 4 段限制在 1 MiB 且已通过 `validUtf8`；不读写文件、不创建对象。
检测/噪声：无独立行为，随主流程（配置合并）触发；不产生文件、进程、内存保护或网络遥测。

### 4. 顶层 JSON 配置对象解析与字段提取

本段定义 `JsonFields` 与 `parseConfigJson`：只接受顶层对象，拒绝重复键、尾随内容与非 UTF-8/BOM，提取 `log_level`、`sleep_ms`、`event_name`、`rc4_key` 四个字段，其余字段只校验语法并累计数量。字段值类型不符（字符串字段拿到数字，或 `sleep_ms` 拿到字符串/小数）只置 `badType` 并继续完成整份语法校验，由调用方统一映射 `E_VERIFY`；语法错误、重复键或尾随内容返回 `false` 并写 `E_JSON` 原因。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 4/13 段：顶层 JSON 配置对象解析与字段提取
// JsonFields：保存解析出的已知字段、存在标记、类型错误标记与未知字段计数。
struct JsonFields {
    bool hasLogLevel = false, hasSleepMs = false;
    bool hasEventName = false, hasRc4Key = false;
    bool badType = false;                    // 已知字段类型不符，由调用方归 E_VERIFY
    std::string logLevel, eventName, rc4Key;
    UINT64 sleepMs = 0;
    int unknownCount = 0;
};

// parseConfigJson：解析顶层 JSON 对象并校验已知字段类型；语法/编码错误返回 false 并写 err。
bool parseConfigJson(const std::string& text, JsonFields& out, std::string& err) {
    // D02 要求 UTF-8 无 BOM 且顶层为对象；空文本单独归语法错误
    if (text.empty()) { err = "E_JSON: empty config"; return false; }
    if (!validUtf8(text)) { err = "E_JSON: invalid UTF-8 or BOM"; return false; }
    size_t p = 0; skipWs(text, p);
    if (p >= text.size() || text[p] != '{') { err = "E_JSON: top-level is not object"; return false; }
    // 消费起始花括号，用 vector 记录已见键名以检测重复键
    ++p; skipWs(text, p);
    std::vector<std::string> seen;
    if (p < text.size() && text[p] == '}') ++p;
    else for (;;) {
        // 成员键必须是字符串且不能重复
        skipWs(text, p);
        std::string key;
        if (p >= text.size() || !parseJsonString(text, p, key)) { err = "E_JSON: bad key"; return false; }
        if (std::find(seen.begin(), seen.end(), key) != seen.end()) { err = "E_JSON: duplicate key"; return false; }
        seen.push_back(key);
        // 键后必须是冒号，再跳过值前空白
        skipWs(text, p);
        if (p >= text.size() || text[p] != ':') { err = "E_JSON: missing colon"; return false; }
        ++p; skipWs(text, p);
        // 三个字符串字段：类型不是字符串时置 badType 并跳过其值，保留语法校验
        if (key == "log_level" || key == "event_name" || key == "rc4_key") {
            std::string value;
            bool ok = false;
            if (p < text.size() && text[p] == '"') {
                ok = parseJsonString(text, p, value);
                if (!ok) { err = "E_JSON: bad string value"; return false; }
            } else {
                out.badType = true;
                if (!skipJsonValue(text, p, 0)) { err = "E_JSON: bad value"; return false; }
            }
            // 仅在成功解析为字符串时登记该字段存在
            if (ok) {
                if (key == "log_level") { out.hasLogLevel = true; out.logLevel = value; }
                else if (key == "event_name") { out.hasEventName = true; out.eventName = value; }
                else { out.hasRc4Key = true; out.rc4Key = value; }
            }
        } else if (key == "sleep_ms") {
            // sleep_ms 只接受 JSON 数字；字符串记为类型错误，小数/指数同样归类型错误
            if (p < text.size() && text[p] == '"') {
                std::string dummy;
                if (!parseJsonString(text, p, dummy)) { err = "E_JSON: bad sleep_ms"; return false; }
                out.badType = true;
            } else {
                bool isInt = false, negative = false; UINT64 v = 0;
                if (!parseJsonNumber(text, p, isInt, negative, v)) { err = "E_JSON: bad sleep_ms number"; return false; }
                if (!isInt) out.badType = true;
                else { out.hasSleepMs = true; out.sleepMs = negative ? 0u : v; }
            }
        } else {
            // 未知字段只做语法校验并计数，不打印字段名与值
            ++out.unknownCount;
            if (!skipJsonValue(text, p, 0)) { err = "E_JSON: bad unknown value"; return false; }
        }
        skipWs(text, p);
        if (p >= text.size()) { err = "E_JSON: unterminated object"; return false; }
        // 成员后只允许逗号继续或右花括号结束
        if (text[p] == '}') { ++p; break; }
        if (text[p] != ',') { err = "E_JSON: expected comma"; return false; }
        ++p;
    }
    // 对象结束后只允许空白，尾随内容按 E_JSON 拒绝
    skipWs(text, p);
    if (p != text.size()) { err = "E_JSON: trailing content"; return false; }
    return true;
}
```

条件：见卡头前提；本段另需配置文本已由第 6 段限制在 1 MiB 内；`badType` 为 true 时调用方须在合并前按 `E_VERIFY` 退出。
检测/噪声：无独立行为，随主流程（配置加载）触发；纯内存解析，不产生文件、进程或内存保护事件。

### 5. 命令行选项与用法

本段实现 `usage`、严格十进制解析 `parseU64` 与 `parseArgs`：解析 `--config`、`--log-level`、`--sleep-ms`、`--event-name`、`--rc4-key`、`--variant`、`--selftest` 与 `--help`。`--help` 直接打印用法并退出 0，不读取配置；带值选项缺值或空值、未知参数、`--variant` 非 `apc`/`veh` 均抛 `CardError(1,"E_ARG")`；数值范围与占位符格式校验留到第 6 段四层合并后统一执行。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 5/13 段：命令行选项与用法
// usage：向 stdout 打印本卡选项、隔离靶场默认值与占位符约束，无输入/返回值。
void usage() {
    std::printf(
        "Foliage APX/exception-trigger sleep obfuscation (R-C2X-217, lab process only)\n"
        "  --config <file>         JSON config path (default ./cskf.json; D02: CLI > env > JSON > macro)\n"
        "  --log-level <L>         DEBUG|INFO|WARN|ERROR (default INFO)\n"
        "  --sleep-ms <N>          sleep window 1..600000 ms (default 2000)\n"
        "  --event-name <NAME>     named event, 1..64 chars [A-Za-z0-9_.-]\n"
        "  --rc4-key <KEY>         test RC4 key, 16..64 chars (prefer CSKF_RC4_KEY env)\n"
        "  --variant apc|veh       apc = Foliage APC chain; veh = VEH exception-trigger chain\n"
        "  --selftest              read-only config/option check; no memory writes\n"
        "  --help                  print this message and exit 0\n");
}

// parseU64：逐字符解析无符号十进制整数；空串、非数字或溢出 UINT64_MAX 返回 false。
bool parseU64(const char* s, UINT64& out) {
    if (!s || !*s) return false;
    UINT64 v = 0;
    for (const char* p = s; *p; ++p) {
        // 拒绝正负号、空白与任何非十进制数字字符
        if (*p < '0' || *p > '9') return false;
        UINT64 d = static_cast<UINT64>(*p - '0');
        // 乘法前检查溢出，避免大数回绕绕过范围校验
        if (v > (UINT64_MAX - d) / 10u) return false;
        v = v * 10u + d;
    }
    out = v;
    return true;
}

// parseArgs：顺序扫描 argv 并写回 CliOptions；缺值、空值、未知参数或非法变体抛 E_ARG。
CliOptions parseArgs(int argc, char** argv) {
    CliOptions o;
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // 取下一个参数作为值并在缺失或空串时抛 E_ARG
        auto need = [&](const char* name) -> std::string {
            if (i + 1 >= argc || !argv[i + 1] || !*argv[i + 1])
                throw CardError(1, "E_ARG", std::string(name) + " requires a non-empty value");
            return std::string(argv[++i]);
        };
        // --help 不解析配置直接退出 0；--selftest 仅置位
        if (a == "--help") { usage(); std::exit(0); }
        else if (a == "--selftest") o.selftest = true;
        // 六个带值选项逐项记录来源标记；--config 隐含显式配置路径
        else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.hasLogLevel = true; }
        else if (a == "--sleep-ms") { o.sleepMs = need("--sleep-ms"); o.hasSleepMs = true; }
        else if (a == "--event-name") { o.eventName = need("--event-name"); o.hasEventName = true; }
        else if (a == "--rc4-key") { o.rc4Key = need("--rc4-key"); o.hasRc4Key = true; }
        else if (a == "--variant") {
            o.variant = need("--variant"); o.hasVariant = true;
            // 变体枚举在命令行层即可判定，非法值直接按参数错误拒绝
            if (o.variant != "apc" && o.variant != "veh")
                throw CardError(1, "E_ARG", "--variant must be apc or veh");
        }
        // 未知参数（包括拼写错误）拒绝，避免被静默忽略
        else throw CardError(1, "E_ARG", "unknown argument: " + a.substr(0, 64));
    }
    return o;
}
```

条件：见卡头前提；`--help` 需要 `stdout` 可写，其他选项只解析 argv 与内存，不读取配置、不创建任何对象；`--rc4-key` 只建议在隔离靶场临时使用。
检测/噪声：无独立行为，随主流程（配置加载）触发；`--help` 打印用法后退出 0，非法参数抛 `CardError(1,"E_ARG")` 并由 `main` 记 `fatal`。

### 6. 四层配置合并、校验与配置日志

本段实现 `envOrNull`、`validEventName`、`validRc4Key` 与 `loadConfig`：按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并 `<SLEEP_MS>`、`<EVENT_NAME>`、`<RC4_KEY>`、`<LOG_LEVEL>`，读取并严格解析 `<CONFIG_FILE>`。默认配置不存在时跳过文件层并记为 WARN；显式 `--config`/`CSKF_CONFIG` 缺失退出 1（`E_ARG`）、读取被拒退出 4（`E_PERM`）、JSON 编码/语法错误退出 3（`E_JSON`）、字段类型不符退出 3（`E_VERIFY`）；`<RC4_KEY>` 为空即按必填缺失退出 1。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 6/13 段：四层配置合并、校验与配置日志
// envOrNull：读取非空 CSKF_* 环境变量；空串与未设置等价，返回 nullptr。
const char* envOrNull(const char* name) {
    const char* v = std::getenv(name);
    return (v && *v) ? v : nullptr;
}

// validEventName：事件名 1..64 字符，仅 [A-Za-z0-9_.-]，避免路径/通配语义与空名。
bool validEventName(const std::string& s) {
    if (s.empty() || s.size() > 64) return false;
    for (unsigned char c : s) {
        if (!(std::isalnum(c) || c == '_' || c == '.' || c == '-')) return false;
    }
    return true;
}

// validRc4Key：测试密钥 16..64 字符，仅 [A-Za-z0-9_.-]；不要求密码学强度，仅作靶场占位。
bool validRc4Key(const std::string& s) {
    if (s.size() < 16 || s.size() > 64) return false;
    for (unsigned char c : s) {
        if (!(std::isalnum(c) || c == '_' || c == '.' || c == '-')) return false;
    }
    return true;
}

// loadConfig：解析配置文件并完成四层合并；返回最终 Config 并更新全局日志阈值。
Config loadConfig(const CliOptions& o) {
    Config cfg;
    cfg.selftest = o.selftest;
    // 路径优先级：--config > CSKF_CONFIG > 编译期默认路径；前两者视为显式指定
    if (o.explicitConfig) { cfg.configPath = o.configPath; cfg.configExplicit = true; }
    else {
        const char* envCfg = envOrNull("CSKF_CONFIG");
        if (envCfg) { cfg.configPath = envCfg; cfg.configExplicit = true; }
    }
    // 校验路径长度、UTF-8 与禁止 .. 目录穿越；空路径或超长按 E_ARG 拒绝
    if (cfg.configPath.empty() || cfg.configPath.size() > kMaxPathChars ||
        cfg.configPath.find("..") != std::string::npos || !validUtf8(cfg.configPath))
        throw CardError(1, "E_ARG", "invalid config path");
    std::string text; bool jsonLoaded = false, defaultMissing = false; DWORD defaultErr = 0;
    std::wstring cfgPathW = toWide(cfg.configPath.c_str());
    if (cfgPathW.empty()) throw CardError(1, "E_ARG", "config path not representable");
    HANDLE h = CreateFileW(cfgPathW.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        // 默认配置缺失可跳过文件层；显式指定缺失必须报 E_ARG，拒绝访问单独归 E_PERM
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (cfg.configExplicit) throw CardError(1, "E_ARG", "explicit config not found");
            defaultMissing = true; defaultErr = e;
        } else if (e == ERROR_ACCESS_DENIED) {
            throw CardError(4, "E_PERM", "config read denied");
        } else {
            throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
        }
    } else {
        BYTE buf[4096]; DWORD got = 0;
        for (;;) {
            // 分块读取配置，失败时关闭句柄并按权限/内部错误分流
            if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
                DWORD e = GetLastError(); CloseHandle(h);
                throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                                e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                                "config read failed: " + winErr(e));
            }
            if (!got) break;
            // 超过 1 MiB 立即拒绝，防止大文件解析消耗内存
            if (text.size() + got > kMaxCfgBytes) {
                CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB");
            }
            text.append(reinterpret_cast<const char*>(buf), got);
        }
        CloseHandle(h);
        jsonLoaded = true;
    }
    JsonFields jf;
    if (jsonLoaded) {
        std::string perr;
        // 解析失败透传 E_JSON 原因；字段类型不符单独归 E_VERIFY
        if (!parseConfigJson(text, jf, perr)) throw CardError(3, "E_JSON", perr);
        if (jf.badType) throw CardError(3, "E_VERIFY", "known config field has wrong JSON type");
    }
    // 通用四层选择：命令行存在优先，其次非空环境变量，其次 JSON 字段，最后默认值
    auto pick = [&](bool hasCli, const std::string& cliVal, const char* envName,
                    bool hasJson, const std::string& jsonVal, const std::string& defVal) -> std::string {
        if (hasCli) return cliVal;
        if (const char* e = envOrNull(envName)) return std::string(e);
        if (hasJson) return jsonVal;
        return defVal;
    };
    // 合并 <SLEEP_MS> 并做十进制/范围校验，非数字或越界归 E_ARG
    std::string sMs = pick(o.hasSleepMs, o.sleepMs, "CSKF_SLEEP_MS", jf.hasSleepMs,
                           std::to_string(jf.sleepMs), std::to_string(CSKF_SLEEP_MS_DEFAULT));
    UINT64 msVal = 0;
    if (!parseU64(sMs.c_str(), msVal) || msVal < kMinSleepMs || msVal > kMaxSleepMs)
        throw CardError(1, "E_ARG", "--sleep-ms out of range 1..600000");
    cfg.sleepMs = static_cast<DWORD>(msVal);
    // 合并 <EVENT_NAME> 并校验字符集与长度
    cfg.eventName = pick(o.hasEventName, o.eventName, "CSKF_EVENT_NAME", jf.hasEventName,
                         jf.eventName, CSKF_EVENT_NAME_DEFAULT);
    if (!validEventName(cfg.eventName))
        throw CardError(1, "E_ARG", "event_name must be 1..64 chars [A-Za-z0-9_.-]");
    // 合并 <RC4_KEY>：无编译期默认，空值视为必填缺失；值只写入 cfg 与状态，不进日志
    std::string key = pick(o.hasRc4Key, o.rc4Key, "CSKF_RC4_KEY", jf.hasRc4Key, jf.rc4Key, "");
    if (key.empty()) throw CardError(1, "E_ARG", "rc4_key required (use CSKF_RC4_KEY)");
    if (!validRc4Key(key)) throw CardError(1, "E_ARG", "rc4_key must be 16..64 chars [A-Za-z0-9_.-]");
    cfg.rc4Key = key;
    // 合并 <LOG_LEVEL> 并校验枚举，随后更新全局日志阈值
    cfg.logLevelName = pick(o.hasLogLevel, o.logLevel, "CSKF_LOG_LEVEL", jf.hasLogLevel,
                            jf.logLevel, CSKF_LOG_LEVEL_DEFAULT);
    int lvl = levelOf(cfg.logLevelName.c_str());
    if (lvl < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    cfg.logLevel = lvl; g_logLevel = lvl;
    // 变体是命令行专有选项，默认 apc；parseArgs 已校验枚举
    cfg.variant = (o.hasVariant && o.variant == "veh") ? VARIANT_VEH : VARIANT_APC;
    // 日志级别确定后输出配置层告警与摘要，不打印 rc4_key 原文与配置正文
    if (defaultMissing)
        emitLog(LVL_WARN, "WARN", "config.load", 1, "default config missing; skipped", winErr(defaultErr).c_str());
    emitLog(LVL_INFO, "INFO", "config.load", 0, "config layer resolved");
    if (jf.unknownCount > 0)
        emitLog(LVL_WARN, "WARN", "config.unknown_field", 0,
                "unknown config fields ignored: count=" + std::to_string(jf.unknownCount));
    emitLog(LVL_INFO, "INFO", "config.loaded", 0,
            std::string("config loaded: variant=") + (cfg.variant == VARIANT_VEH ? "veh" : "apc") +
            " sleep_ms=" + std::to_string(cfg.sleepMs) + " event_name=" + cfg.eventName +
            " key_len=" + std::to_string(cfg.rc4Key.size()) + " log_level=" + cfg.logLevelName +
            " json_loaded=" + (jsonLoaded ? "true" : "false"));
    return cfg;
}
```

条件：见卡头前提；本段另需当前进程可读取 `<CONFIG_FILE>`；`CSKF_CONFIG`/`CSKF_SLEEP_MS`/`CSKF_EVENT_NAME`/`CSKF_RC4_KEY`/`CSKF_LOG_LEVEL` 按 D02 约定设置，空环境变量视为未设置。
检测/噪声：读取配置会访问受控目录里的文件（可能产生文件读取审计），不产生网络或内存保护事件；`config.loaded` 只含参数摘要与 `key_len`，不打印密钥、配置正文或绝对路径。

### 7. System32 模块校验、ntdll/advapi32 导出解析与明文摘要

本段实现运行前防劫持检查与明文摘要：`moduleFromSystem32` 取 `\System32\` 下已加载模块的句柄，`moduleContains` 用 `VirtualQuery` 核对地址是否落在对应模块映像分配内，`resolveApis` 逐项解析 `ntdll.dll` 与 `advapi32.dll` 的导出并把归属错误的导出当作 `E_VERIFY` 拒绝，`fnv1a64` 计算目标区明文摘要供 S4 解密后核对。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 7/13 段：System32 模块校验、导出解析与明文摘要
// moduleFromSystem32：按文件名从 System32 目录取已加载模块句柄，避免命中当前目录同名 DLL。
HMODULE moduleFromSystem32(const wchar_t* name) {
    // 系统目录路径由 GetSystemDirectoryW 生成，缓冲区不足时直接失败
    wchar_t dir[MAX_PATH] = {};
    UINT n = GetSystemDirectoryW(dir, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return nullptr;
    std::wstring full(dir, n);
    // 拼接目录分隔符与模块名，交给 GetModuleHandleW 只查询已加载模块
    if (!full.empty() && full.back() != L'\\') full += L'\\';
    full += name;
    return GetModuleHandleW(full.c_str());
}

// moduleContains：用 VirtualQuery 检查 addr 是否落在 hModule 的 MEM_IMAGE 分配区间内。
bool moduleContains(HMODULE hModule, const void* addr) {
    if (!hModule || !addr) return false;
    // 取地址所在内存区信息：要求是映像映射且分配基址等于模块基址
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(addr, &mbi, sizeof(mbi)) != sizeof(mbi)) return false;
    return mbi.Type == MEM_IMAGE &&
           reinterpret_cast<HMODULE>(mbi.AllocationBase) == hModule;
}

// resolveApis：从 System32 的 ntdll.dll 与 advapi32.dll 解析全部导出并核对归属模块。
void resolveApis() {
    // ntdll 必然已加载；advapi32 未加载时限定只从 System32 搜索，不带当前目录
    HMODULE ntdll = moduleFromSystem32(L"ntdll.dll");
    HMODULE advapi = moduleFromSystem32(L"advapi32.dll");
    if (!advapi)
        advapi = LoadLibraryExW(L"advapi32.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!ntdll) throw CardError(3, "E_VERIFY", "ntdll.dll not loaded from System32");
    if (!advapi) throw CardError(3, "E_VERIFY", "advapi32.dll not loadable from System32");
    g_advapi = advapi;
    // 本地解析器：导出缺失或指针不落在目标模块映像内均视为被劫持，按 E_VERIFY 拒绝
    auto bind = [](HMODULE mod, const char* name) -> FARPROC {
        FARPROC p = GetProcAddress(mod, name);
        if (!p || !moduleContains(mod, reinterpret_cast<const void*>(p)))
            throw CardError(3, "E_VERIFY", std::string("export missing or redirected: ") + name);
        return p;
    };
    // 逐项把 FARPROC 转为声明的原型，函数指针间转换在 Windows x64 上保持调用约定不变
    g_nt.pNtContinue = reinterpret_cast<PFN_NT_CONTINUE>(bind(ntdll, "NtContinue"));
    g_nt.pNtGetContextThread = reinterpret_cast<PFN_NT_GET_CONTEXT_THREAD>(bind(ntdll, "NtGetContextThread"));
    g_nt.pNtQueueApcThread = reinterpret_cast<PFN_NT_QUEUE_APC_THREAD>(bind(ntdll, "NtQueueApcThread"));
    g_nt.pNtAlertResumeThread = reinterpret_cast<PFN_NT_ALERT_RESUME_THREAD>(bind(ntdll, "NtAlertResumeThread"));
    g_nt.pNtTestAlert = reinterpret_cast<PFN_NT_TEST_ALERT>(bind(ntdll, "NtTestAlert"));
    g_nt.pNtProtectVirtualMemory = reinterpret_cast<PFN_NT_PROTECT_VM>(bind(ntdll, "NtProtectVirtualMemory"));
    g_nt.pNtWaitForSingleObject = reinterpret_cast<PFN_NT_WAIT_OBJECT>(bind(ntdll, "NtWaitForSingleObject"));
    g_nt.pRtlExitUserThread = reinterpret_cast<PFN_RTL_EXIT_USER_THREAD>(bind(ntdll, "RtlExitUserThread"));
    // SystemFunction032 为 advapi32 未公开导出，不同 Windows 版本可能存在也可能缺失
    g_nt.pSystemFunction032 =
        reinterpret_cast<PFN_SYSTEM_FUNCTION032>(bind(advapi, "SystemFunction032"));
    emitLog(LVL_INFO, "INFO", "runtime.ready", 0, "ntdll/advapi32 exports resolved; runtime ready");
}

// fnv1a64：对目标区明文计算 64 位 FNV-1a 摘要，仅用于 S4 解密后的完整性核对。
UINT64 fnv1a64(const BYTE* data, SIZE_T len) {
    UINT64 h = 14695981039346656037ULL;
    // 逐字节异或后乘 FNV 素数，按 2^64 取模
    for (SIZE_T i = 0; i < len; ++i) {
        h ^= static_cast<UINT64>(data[i]);
        h *= 1099511628211ULL;
    }
    return h;
}
```

条件：见卡头前提；本段另需当前进程可加载 `%SystemRoot%\System32\ntdll.dll` 与 `advapi32.dll`，且 `advapi32.dll` 导出 `SystemFunction032`；CET/CFG 未在本卡验证。
检测/噪声：解析导出只产生进程内模块查询，不写磁盘、不发网络；导出缺失或被转向时以 `E_VERIFY`（退出 3）中止，`api.resolved` 仅记录一次解析成功。

### 8. 七个 ROP 步骤函数与线程终止收尾

本段实现被 `NtContinue` 依次恢复执行的七个步骤与终结点：`StepProtectRW` 降为 `PAGE_READWRITE` 并核对旧保护等于基线，`StepEncrypt` 用 `SystemFunction032` 就地 RC4 加密，`StepWait` 以非提醒方式等待 `<EVENT_NAME>` 且超时上界为 `<SLEEP_MS>+10000` 毫秒，`StepDecrypt` 再次 RC4 并核对 FNV-1a 摘要，`StepRestoreRX` 还原为 `PAGE_EXECUTE_READ`，`StepSaveContext` 用 `NtGetContextThread` 保存上下文，`StepSignalDone` 置完成标志并触发 `evtDone`；任意步骤失败都置 `chainFailed` 并调用 `RtlExitUserThread` 结束工作线程，`StepTerminate` 作为返回链终点只读取全局 `g_state`，因为 `NtTestAlert` 的 `syscall` 会改写 `Rcx`。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 8/13 段：七个 ROP 步骤函数、NTSTATUS 文本与线程终止
#define NOINLINE __declspec(noinline)

// ntText：把 NTSTATUS 格式化为 0x%08lX 文本，便于在 err 字段区分失败状态。
std::string ntText(NTSTATUS st) {
    char b[24];
    std::snprintf(b, sizeof(b), "0x%08lX", static_cast<unsigned long>(static_cast<ULONG>(st)));
    return b;
}

// StepProtectRW（S1）：把目标区从 RX 降为 PAGE_READWRITE，并要求旧保护等于配置基线。
NOINLINE VOID NTAPI StepProtectRW(ChainState* s) {
    PVOID base = s->targetBase;
    SIZE_T size = s->targetSize;
    ULONG oldProt = 0;
    // 直接调用 ntdll 改保护，失败或旧保护与基线不符都按链失败退出
    NTSTATUS st = g_nt.pNtProtectVirtualMemory(GetCurrentProcess(), &base, &size,
                                               PAGE_READWRITE, &oldProt);
    s->protectStatus = st;
    if (st != 0 || oldProt != s->baselineProtect) {
        s->chainFailed = 1;
        emitLog(LVL_ERROR, "ERROR", "step.protect_rw", 3, "S1 protect RW failed or baseline mismatch", ntText(st).c_str());
        g_nt.pRtlExitUserThread(0);
    }
    // 记录降保护成功，供主线程超时回收与加密窗口判定
    s->oldProtectDuringRW = oldProt;
    InterlockedExchange(&s->protectChanged, 1);
    emitLog(LVL_DEBUG, "DEBUG", "step.protect_rw", 0, "S1 page protection RX to RW", nullptr, static_cast<long long>(size));
}

// StepEncrypt（S2）：用 SystemFunction032 以 RC4 就地加密目标区，参数顺序为 (Data, Key)。
NOINLINE VOID NTAPI StepEncrypt(ChainState* s) {
    // USTRING 只描述长度与缓冲区；密钥来自 ChainState.key，不复制进日志
    LAB_USTRING data{static_cast<ULONG>(s->targetSize), static_cast<ULONG>(s->targetSize), static_cast<PUCHAR>(s->targetBase)};
    LAB_USTRING key{s->keyLen, s->keyLen, s->key};
    NTSTATUS st = g_nt.pSystemFunction032(&data, &key);
    s->encryptStatus = st;
    // 加密失败即置失败标志并结束线程，目标区保持 RW 由主线程回收时恢复
    if (st != 0) {
        s->chainFailed = 1;
        emitLog(LVL_ERROR, "ERROR", "step.encrypted", 3, "S2 SystemFunction032 failed", ntText(st).c_str());
        g_nt.pRtlExitUserThread(0);
    }
    InterlockedExchange(&s->encrypted, 1);
    emitLog(LVL_DEBUG, "DEBUG", "step.encrypted", 0, "S2 target encrypted", nullptr, static_cast<long long>(s->targetSize));
}

// StepWait（S3）：非提醒等待 <EVENT_NAME>，负值相对超时上界为 sleepMs+10000 毫秒。
NOINLINE VOID NTAPI StepWait(ChainState* s) {
    // 负 QuadPart 表示相对时间，单位为 100 纳秒；加 10 秒兜底防止误唤醒后永久阻塞
    LARGE_INTEGER timeout{};
    timeout.QuadPart = -static_cast<LONGLONG>(s->sleepMs + 10000u) * 10000LL;
    emitLog(LVL_DEBUG, "DEBUG", "step.wait_begin", 0, "S3 bounded wait begin: non-alertable");
    NTSTATUS st = g_nt.pNtWaitForSingleObject(s->evtSignal, FALSE, &timeout);
    s->waitStatus = st;
    // 超时或等待失败都说明睡眠窗口未按预期结束，按链失败结束线程
    if (st != 0) {
        s->chainFailed = 1;
        emitLog(LVL_ERROR, "ERROR", "step.wait_done", 2, "S3 bounded wait failed or timed out", ntText(st).c_str());
        g_nt.pRtlExitUserThread(0);
    }
    emitLog(LVL_DEBUG, "DEBUG", "step.wait_done", 0, "S3 sleep window elapsed");
}

// StepDecrypt（S4）：再次 RC4 还原明文，并与加密前 FNV-1a 摘要比对。
NOINLINE VOID NTAPI StepDecrypt(ChainState* s) {
    // RC4 对称，复用同一密钥与原缓冲即还原；摘要不符说明上下文链被破坏
    LAB_USTRING data{static_cast<ULONG>(s->targetSize), static_cast<ULONG>(s->targetSize), static_cast<PUCHAR>(s->targetBase)};
    LAB_USTRING key{s->keyLen, s->keyLen, s->key};
    NTSTATUS st = g_nt.pSystemFunction032(&data, &key);
    s->decryptStatus = st;
    UINT64 digest = fnv1a64(static_cast<const BYTE*>(s->targetBase), s->targetSize);
    if (st != 0 || digest != s->plainHash) {
        s->chainFailed = 1;
        emitLog(LVL_ERROR, "ERROR", "step.decrypted", 3, "S4 decrypt failed or digest mismatch", ntText(st).c_str());
        g_nt.pRtlExitUserThread(0);
    }
    InterlockedExchange(&s->encrypted, 0);
    emitLog(LVL_DEBUG, "DEBUG", "step.decrypted", 0, "S4 target decrypted and digest verified");
}

// StepRestoreRX（S5）：把目标区保护从 RW 还原为基线 RX，并核对旧保护确为 RW。
NOINLINE VOID NTAPI StepRestoreRX(ChainState* s) {
    PVOID base = s->targetBase;
    SIZE_T size = s->targetSize;
    ULONG oldProt = 0;
    // 还原后目标区不可写，后续只读访问；失败同样中止链让主线程回收
    NTSTATUS st = g_nt.pNtProtectVirtualMemory(GetCurrentProcess(), &base, &size,
                                               s->baselineProtect, &oldProt);
    s->restoreStatus = st;
    if (st != 0 || oldProt != PAGE_READWRITE) {
        s->chainFailed = 1;
        emitLog(LVL_ERROR, "ERROR", "step.protect_rx", 3, "S5 restore RX failed", ntText(st).c_str());
        g_nt.pRtlExitUserThread(0);
    }
    InterlockedExchange(&s->protectChanged, 0);
    emitLog(LVL_DEBUG, "DEBUG", "step.protect_rx", 0, "S5 page protection RW to RX", nullptr, static_cast<long long>(size));
}

// StepSaveContext（S6）：在工作线程内调用 NtGetContextThread 保存当前上下文快照。
NOINLINE VOID NTAPI StepSaveContext(ChainState* s) {
    // NtGetContextThread 要求调用前填好 ContextFlags；保存失败按链失败处理
    s->savedCtx.ContextFlags = CONTEXT_FULL;
    NTSTATUS st = g_nt.pNtGetContextThread(s->hWorker, &s->savedCtx);
    s->contextStatus = st;
    if (st != 0) {
        s->chainFailed = 1;
        emitLog(LVL_ERROR, "ERROR", "step.context_saved", 3, "S6 NtGetContextThread failed", ntText(st).c_str());
        g_nt.pRtlExitUserThread(0);
    }
    emitLog(LVL_DEBUG, "DEBUG", "step.context_saved", 0, "S6 context snapshot saved");
}

// StepSignalDone（S7）：置完成标志并触发 evtDone，让主线程结束等待并做收尾核对。
NOINLINE VOID NTAPI StepSignalDone(ChainState* s) {
    // 先写标志再置事件，主线程被唤醒后可见 doneFlag=1
    InterlockedExchange(&s->doneFlag, 1);
    SetEvent(s->evtDone);
    emitLog(LVL_INFO, "INFO", "step.done", 0, "S7 chain completed and done event signaled");
}

// StepTerminate：返回链终点，结束工作线程；NtTestAlert 的 syscall 会改写 Rcx，
// 因此不使用入参，也不在返回链上写日志，只借助模块级 API 表退出当前线程。
NOINLINE VOID NTAPI StepTerminate(ChainState* s) {
    (void)s;
    // 优先用 RtlExitUserThread 避免在自定义栈上触发 DLL 线程回调；返回时兜底 ExitThread
    if (g_nt.pRtlExitUserThread) g_nt.pRtlExitUserThread(0);
    ExitThread(0);
}
```

条件：见卡头前提；S1/S5 直接调用 `NtProtectVirtualMemory` 要求目标页非映像映射且当前进程有写权限；S2/S4 依赖 `advapi32!SystemFunction032` 可用且 RC4 接受 16–64 字节密钥；各步骤运行在 64 KiB 专用返回槽栈上，必须保持 `Rsp % 16 == 8`。
检测/噪声：正常链依次出现一次 RX→RW、一次 RW→RX 的保护切换与对应的加密/解密窗口；等待期间线程处于非提醒等待，`<SLEEP_MS>` 内无 CPU 占用；任一步失败会在 `stderr` 留下 `step.*` 错误日志并提前退出工作线程，属预期的失败分支噪声。

### 9. 目标区、专用返回槽栈、上下文派生与 APC 队列

本段把共享状态准备成可执行的 APC 链：`prepareTarget` 复制密钥、分配 16 KiB 明文测试区并降为 RX 基线、再分配 64 KiB 专用返回槽栈；`createRuntimeEvents` 创建命名手动重置事件 `<EVENT_NAME>` 与未命名完成事件，遇到同名事件按 `E_VERIFY` 拒绝；`buildStepContexts` 以挂起线程初始上下文为模板派生 7 份 `CONTEXT` 并布置返回槽（非末步槽为 `[Rsp]=NtTestAlert`、`[Rsp+8]=StepTerminate`，末步槽为 `[Rsp]=StepTerminate`）；`queueApcChain` 从指定步骤起向工作线程排队 `NtContinue` APC。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 9/13 段：目标区与返回槽栈准备、事件创建、上下文派生与 APC 排队
// failByWinErr：按 Win32 错误把创建/分配失败归为 E_PERM(4)（拒绝访问类）或 E_INTERNAL(2)。
CardError failByWinErr(DWORD err, const std::string& what) {
    if (err == ERROR_ACCESS_DENIED || err == ERROR_NOACCESS || err == ERROR_INVALID_ADDRESS)
        return CardError(4, "E_PERM", what + ": " + winErr(err));
    return CardError(2, "E_INTERNAL", what + ": " + winErr(err));
}

// prepareTarget：复制密钥到状态，分配并填充明文测试区后降为 RX 基线，再分配专用返回槽栈。
void prepareTarget(const Config& cfg) {
    // 密钥只拷贝进 ChainState.key（最长 64 字节）并记录长度，不写入日志或磁盘
    g_state.keyLen = static_cast<ULONG>(cfg.rc4Key.size());
    std::memcpy(g_state.key, cfg.rc4Key.data(), g_state.keyLen);
    // 测试区为独占 MEM_PRIVATE，先 RWX 分配仅为写入初始图案，随后立即降为 RX
    PVOID mem = VirtualAlloc(nullptr, kTargetSize, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE);
    if (!mem) throw failByWinErr(GetLastError(), "VirtualAlloc target failed");
    g_state.targetBase = mem;
    g_state.targetSize = kTargetSize;
    // 写入确定性明文图案并计算 FNV-1a 摘要，加密窗口期间该区不含可识别明文
    BYTE* p = static_cast<BYTE*>(mem);
    for (SIZE_T i = 0; i < kTargetSize; ++i)
        p[i] = static_cast<BYTE>((i * 31u + 0x5Au) & 0xFFu);
    g_state.plainHash = fnv1a64(p, kTargetSize);
    // 降为 PAGE_EXECUTE_READ 作为基线，并要求旧保护确为 RWX；失败释放后按 E_PERM 退出
    DWORD old = 0;
    if (!VirtualProtect(mem, kTargetSize, PAGE_EXECUTE_READ, &old) || old != PAGE_EXECUTE_READWRITE) {
        DWORD err = GetLastError();
        VirtualFree(mem, 0, MEM_RELEASE);
        g_state.targetBase = nullptr;
        throw CardError(4, "E_PERM", "VirtualProtect to RX failed: " + winErr(err));
    }
    g_state.baselineProtect = PAGE_EXECUTE_READ;
    // 专用返回槽栈：RW、零初始化缓冲，供 7 个 CONTEXT 的 Rsp 与返回槽使用
    PVOID stk = VirtualAlloc(nullptr, kChainStackSize, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!stk) {
        DWORD err = GetLastError();
        VirtualFree(mem, 0, MEM_RELEASE);
        g_state.targetBase = nullptr;
        throw failByWinErr(err, "VirtualAlloc chain stack failed");
    }
    g_state.chainStack = stk;
    g_state.chainStackSize = kChainStackSize;
    emitLog(LVL_INFO, "INFO", "region.allocated", 0,
            "target area and chain stack prepared", nullptr, static_cast<long long>(kTargetSize));
    emitLog(LVL_INFO, "INFO", "region.baseline", 0,
            "demo region baseline PAGE_EXECUTE_READ (0x20) captured", nullptr, static_cast<long long>(kTargetSize));
}

// createRuntimeEvents：创建命名手动重置事件 <EVENT_NAME> 与未命名手动重置完成事件。
void createRuntimeEvents(const Config& cfg) {
    g_state.eventName = cfg.eventName;
    std::wstring we = toWide(cfg.eventName.c_str());
    if (we.empty()) throw CardError(1, "E_ARG", "event_name conversion failed");
    // 先清零 LastError 再创建：ERROR_ALREADY_EXISTS 表示已有同名对象，按冲突拒绝
    SetLastError(0);
    HANDLE evt = CreateEventW(nullptr, TRUE, FALSE, we.c_str());
    DWORD err = GetLastError();
    if (!evt) throw failByWinErr(err, "CreateEventW signal failed");
    if (err == ERROR_ALREADY_EXISTS) {
        CloseHandle(evt);
        throw CardError(3, "E_VERIFY", "named event already exists: " + cfg.eventName);
    }
    g_state.evtSignal = evt;
    // 完成事件未命名、手动重置、初始无信号，仅本进程可见，用于等待链结束
    HANDLE done = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (!done) {
        err = GetLastError();
        CloseHandle(evt);
        g_state.evtSignal = nullptr;
        throw failByWinErr(err, "CreateEventW done failed");
    }
    g_state.evtDone = done;
    emitLog(LVL_INFO, "INFO", "event.created", 0,
            std::string("events created: event_name=") + cfg.eventName);
}

// buildStepContexts：按 S1..S7 顺序派生 CONTEXT，并在专用栈上排好返回槽。
void buildStepContexts() {
    // 步骤函数表必须与 kStepCount=7 及步骤编号一致，顺序即 APC 排队顺序
    PFN_STEP fns[kStepCount] = {
        &StepProtectRW, &StepEncrypt, &StepWait, &StepDecrypt,
        &StepRestoreRX, &StepSaveContext, &StepSignalDone
    };
    // 返回槽从栈顶向下按 kSlotStride 递减，每槽再减 8 使槽地址满足 Rsp % 16 == 8
    BYTE* top = static_cast<BYTE*>(g_state.chainStack) + g_state.chainStackSize;
    for (DWORD i = 0; i < kStepCount; ++i) {
        ULONG_PTR slot = reinterpret_cast<ULONG_PTR>(top - static_cast<SIZE_T>(kSlotStride) * (i + 1)) - 8u;
        g_state.slots[i] = slot;
        ULONG_PTR* p = reinterpret_cast<ULONG_PTR*>(slot);
        if (i + 1 < kStepCount) {
            // 非末步：步骤 ret 跳到 NtTestAlert，由内核投递下一个 APC 的 NtContinue；
            // 若链意外断开，NtTestAlert 的 ret 会落入 [slot+8] 的 StepTerminate
            p[0] = reinterpret_cast<ULONG_PTR>(g_nt.pNtTestAlert);
            p[1] = reinterpret_cast<ULONG_PTR>(&StepTerminate);
        } else {
            // 末步：系统不再有后续 APC，步骤 ret 直接进入 StepTerminate 结束线程
            p[0] = reinterpret_cast<ULONG_PTR>(&StepTerminate);
            p[1] = 0;
        }
        // 以挂起线程初始上下文为模板：Rip=步骤函数，Rsp=返回槽，Rcx=ChainState*
        CONTEXT c = g_state.ropInit;
        c.ContextFlags = CONTEXT_FULL;
        c.Rip = reinterpret_cast<DWORD64>(fns[i]);
        c.Rsp = slot;
        c.Rcx = reinterpret_cast<DWORD64>(&g_state);
        // 其余易失或保留寄存器清零，避免初始上下文中的调试或栈指针残留干扰步骤
        c.Rdx = 0;
        c.R8 = 0;
        c.R9 = 0;
        c.Rbp = 0;
        g_state.ropCtx[i] = c;
        emitLog(LVL_DEBUG, "DEBUG", "context.derived", 0,
                "ROP context derived: step=" + std::to_string(i + 1));
    }
}

// queueApcChain：从 firstIndex 起按顺序向工作线程排队 NtContinue APC。
void queueApcChain(DWORD firstIndex) {
    // 每个 APC 的 Routine=NtContinue、Argument1=&ropCtx[i]、其余参数为 0；用户 APC 按 FIFO 投递
    for (DWORD i = firstIndex; i < kStepCount; ++i) {
        NTSTATUS st = g_nt.pNtQueueApcThread(
            g_state.hWorker,
            reinterpret_cast<PVOID>(g_nt.pNtContinue),
            &g_state.ropCtx[i], nullptr, nullptr);
        if (st != 0)
            throw CardError(3, "E_VERIFY",
                            "NtQueueApcThread failed at step " + std::to_string(i + 1) + ": " + ntText(st));
        emitLog(LVL_DEBUG, "DEBUG", "apc.queued", 0,
                "APC queued: step=" + std::to_string(i + 1));
    }
}
```

条件：见卡头前提；本段另需当前进程可分配 16 KiB 目标区与 64 KiB 专用栈、可创建命名事件且 `<EVENT_NAME>` 在该会话命名空间内未被占用；APC 只能在目标线程处于可提醒等待时被投递。
检测/噪声：`VirtualAlloc` 产生私有内存提交与 `PAGE_EXECUTE_READWRITE→PAGE_EXECUTE_READ` 保护记录；命名事件会出现在内核对象枚举中；排队 APC 阶段在 `NtQueueApcThread` 调用序列里表现为向同一挂起线程连续排队 `NtContinue`。

### 10. 工作线程入口、主线程等待核对与 APC 链驱动

本段给出 APC 主线的工作线程入口与主线程收尾逻辑：`WorkerProc` 以 `SleepEx(INFINITE, TRUE)` 进入可提醒等待，等待内核投递已排队的 `NtContinue` APC；`waitChainFinished` 用 `WaitForMultipleObjects` 同时等待完成事件与工作线程句柄，区分成功、超时与线程提前退出；`verifyChainResult` 核对 `chainFailed`、`doneFlag`、密文窗口、保护还原与最终明文摘要；`runApcVariant` 依次完成 `CreateThread(CREATE_SUSPENDED)`、`NtGetContextThread` 取模板上下文、派生 7 份 `CONTEXT`、排队 7 个 APC、`NtAlertResumeThread` 恢复并等待结果。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 10/13 段：工作线程入口、主线程等待核对与 APC 链驱动
// WorkerProc：APC 变体工作线程入口，进入可提醒等待以允许内核投递已排队的 NtContinue APC。
DWORD WINAPI WorkerProc(LPVOID) {
    // SleepEx(INFINITE, TRUE) 使线程处于可提醒等待，恢复后首个 APC 在此期间被派发
    SleepEx(INFINITE, TRUE);
    // 正常情况下 APC 链经 NtContinue 与 NtTestAlert 在专用栈上离开本入口，不会执行到这里
    return 0;
}

// waitChainFinished：同时等待完成事件与工作线程句柄；返回 0 成功、2 超时或等待失败、3 线程提前退出。
int waitChainFinished() {
    // 等待上界为睡眠窗口 + 15 秒，覆盖建链、加密与收尾余量；FALSE 表示任一对象有信号即返回
    DWORD waitMs = g_state.sleepMs + 15000u;
    HANDLE waits[2] = { g_state.evtDone, g_state.hWorker };
    DWORD r = WaitForMultipleObjects(2, waits, FALSE, waitMs);
    if (r == WAIT_OBJECT_0) return 0;
    // 工作线程先于完成事件退出，说明链在中途失败：chainFailed 或未预期返回到 WorkerProc
    if (r == WAIT_OBJECT_0 + 1) return 3;
    // 超时说明线程未进入可提醒等待、APC 未投递或返回槽链断裂，统一归 E_TIMEOUT
    if (r == WAIT_TIMEOUT) return 2;
    // 其余 WAIT_FAILED 属运行环境异常，也按退出码 2 交给上层记录
    return 2;
}

// verifyChainResult：核对失败标志、完成标志、密文窗口、保护还原与明文摘要，不符按 E_VERIFY 拒绝。
void verifyChainResult() {
    // 依次核对步骤异常、完成标志与两个窗口标志，任一不满足都说明链未干净结束
    if (g_state.chainFailed) throw CardError(3, "E_VERIFY", "chain step failed; see stderr step logs");
    if (!g_state.doneFlag) throw CardError(3, "E_VERIFY", "chain ended without done flag");
    if (g_state.encrypted) throw CardError(3, "E_VERIFY", "target left encrypted after chain");
    if (g_state.protectChanged) throw CardError(3, "E_VERIFY", "target protection not restored to baseline");
    // 复算明文摘要，确认 S4 还原后的字节与加密前一致
    if (fnv1a64(static_cast<const BYTE*>(g_state.targetBase), g_state.targetSize) != g_state.plainHash)
        throw CardError(3, "E_VERIFY", "final plaintext digest mismatch");
    // 等待终结点退出工作线程；超时只记告警，由清理路径终止这个自建线程
    DWORD w = WaitForSingleObject(g_state.hWorker, 5000);
    if (w != WAIT_OBJECT_0) {
        emitLog(LVL_WARN, "WARN", "chain.done", 0, "worker alive after done; cleanup will terminate it");
    } else {
        emitLog(LVL_INFO, "INFO", "chain.done", 0,
                "context chain finished; protection restored and digest verified");
    }
}

// runApcVariant：APC 主线驱动：挂起建线程→取初始上下文→派生 7 份 CONTEXT→排 7 个 APC→提醒恢复。
void runApcVariant() {
    DWORD tid = 0;
    // 先以 CREATE_SUSPENDED 建线程，确保 APC 排队与上下文派生都发生在线程运行之前
    HANDLE th = CreateThread(nullptr, 0, &WorkerProc, nullptr, CREATE_SUSPENDED, &tid);
    if (!th) throw failByWinErr(GetLastError(), "CreateThread suspended failed");
    g_state.hWorker = th;
    emitLog(LVL_INFO, "INFO", "thread.created", 0, "suspended worker thread created");
    // 取挂起线程初始 CONTEXT 作模板；失败时线程保持挂起，由清理路径终止
    g_state.ropInit.ContextFlags = CONTEXT_FULL;
    NTSTATUS st = g_nt.pNtGetContextThread(th, &g_state.ropInit);
    g_state.contextStatus = st;
    if (st != 0) throw CardError(3, "E_VERIFY", "NtGetContextThread initial failed: " + ntText(st));
    emitLog(LVL_DEBUG, "DEBUG", "context.initial", 0, "initial suspended context captured");
    buildStepContexts();
    // APC 变体从 S1 排到 S7；NtAlertResumeThread 减挂起计数并请求在可提醒时投递 APC
    queueApcChain(0);
    ULONG prev = 0;
    st = g_nt.pNtAlertResumeThread(th, &prev);
    if (st != 0) throw CardError(2, "E_INTERNAL", "NtAlertResumeThread failed: " + ntText(st));
    emitLog(LVL_INFO, "INFO", "thread.resumed", 0, "worker resumed via NtAlertResumeThread");
    emitLog(LVL_DEBUG, "DEBUG", "sleep.window", 0, "sleep window opened: wait for event or upper bound");
    // 主线程等待完成事件或超时；随后按返回类别抛错或做成功核对
    int wr = waitChainFinished();
    if (wr == 2) throw CardError(2, "E_TIMEOUT", "chain wait failed or timed out (not alertable or broken slot chain)");
    if (wr == 3) throw CardError(3, "E_VERIFY", "worker exited before completing chain");
    verifyChainResult();
}
```

条件：见卡头前提；本段另需内核允许 APC 在 `CREATE_SUSPENDED` 线程上排队，且 `SleepEx(INFINITE, TRUE)` 未被上层屏蔽；主线程等待上界为 `<SLEEP_MS>+15000` 毫秒。
检测/噪声：线程创建时带 `CREATE_SUSPENDED`，恢复与事件等待可在线程/进程遥测中成对出现；正常完成时 `chain.done` 后线程自行退出，超时路径则先记 `recovery.forced` 再由清理路径 `TerminateThread` 该自建线程。

### 11. VEH 异常触发变体：UD2 码页、函数表登记、VEH 处理器与驱动

本段实现 `--variant veh`：`resolveVehApis` 解析 `RtlAddFunctionTable`、`RtlDeleteFunctionTable`、`RtlLookupFunctionEntry` 与 `AddVectoredExceptionHandler`/`RemoveVectoredExceptionHandler` 并核对模块归属；`buildVehStub` 在单页内存写 `0F 0B`（`UD2`）与 `C3`，在偏移 `0x80` 放 `RUNTIME_FUNCTION`（`Begin=0`、`End=3`、`UnwindInfoAddress=0x100`）、偏移 `0x100` 放 4 字节最小 `UNWIND_INFO`（`Version=1`、其余 0），降为 RX 后先 `RtlAddFunctionTable(rf, 1, stubBase)` 再 `AddVectoredExceptionHandler(1, VehHandler)`；`VehHandler` 只消费自建页内的 `0xC000001D`，用 `RtlLookupFunctionEntry` 确认覆盖后把 `ropCtx[0]` 整份复制进异常上下文并返回 `EXCEPTION_CONTINUE_EXECUTION`；`runVehVariant` 以触发页为线程起点建挂起线程、只排队 `ropCtx[1..6]`、再 `ResumeThread` 触发异常，S1 返回后由 `NtTestAlert` 派发后续 APC。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 11/13 段：VEH 异常触发变体（UD2 码页、函数表、VEH 处理器与驱动）
// 本段所需的附加导出原型；仅在 veh 变体解析，缺任一符号按 E_VERIFY 拒绝。
using PFN_RTL_ADD_FUNCTION_TABLE = BOOLEAN (WINAPI*)(PRUNTIME_FUNCTION, DWORD, DWORD64);
using PFN_RTL_DELETE_FUNCTION_TABLE = BOOLEAN (WINAPI*)(PRUNTIME_FUNCTION);
using PFN_RTL_LOOKUP_FUNCTION_ENTRY = PRUNTIME_FUNCTION (WINAPI*)(DWORD64, PDWORD64, PVOID);
using PFN_ADD_VEH = PVOID (WINAPI*)(ULONG, PVECTORED_EXCEPTION_HANDLER);
using PFN_REMOVE_VEH = ULONG (WINAPI*)(PVOID);

// VehHandler 在本段后部定义，此处前向声明供注册与类型检查使用。
LONG CALLBACK VehHandler(PEXCEPTION_POINTERS info);

// VEH 相关导出指针与调用句柄；清理路径据此逆向撤销注册与函数表。
PFN_RTL_ADD_FUNCTION_TABLE g_rtlAddTable = nullptr;
PFN_RTL_DELETE_FUNCTION_TABLE g_rtlDeleteTable = nullptr;
PFN_RTL_LOOKUP_FUNCTION_ENTRY g_rtlLookupEntry = nullptr;
PFN_ADD_VEH g_addVeh = nullptr;
PFN_REMOVE_VEH g_removeVeh = nullptr;

// resolveVehApis：解析函数表与 VEH 导出，要求每个指针都落在对应模块映像内。
void resolveVehApis() {
    HMODULE ntdll = moduleFromSystem32(L"ntdll.dll");
    // VEH 导出位于 kernelbase.dll；若不可用再退回 kernel32.dll，二者都需模块归属核对
    HMODULE vehMod = GetModuleHandleW(L"kernelbase.dll");
    if (!vehMod) vehMod = GetModuleHandleW(L"kernel32.dll");
    if (!ntdll || !vehMod) throw CardError(3, "E_VERIFY", "ntdll/kernelbase not loaded for VEH variant");
    // 本地绑定器：导出缺失或指向模块外即视为劫持，按 E_VERIFY 拒绝
    auto bind = [&](HMODULE mod, const char* name) -> FARPROC {
        FARPROC p = GetProcAddress(mod, name);
        if (!p || !moduleContains(mod, reinterpret_cast<const void*>(p)))
            throw CardError(3, "E_VERIFY", std::string("VEH export missing or redirected: ") + name);
        return p;
    };
    // 解析 ntdll 函数表三件套与模块侧 VEH 注册/撤销接口
    g_rtlAddTable = reinterpret_cast<PFN_RTL_ADD_FUNCTION_TABLE>(bind(ntdll, "RtlAddFunctionTable"));
    g_rtlDeleteTable = reinterpret_cast<PFN_RTL_DELETE_FUNCTION_TABLE>(bind(ntdll, "RtlDeleteFunctionTable"));
    g_rtlLookupEntry = reinterpret_cast<PFN_RTL_LOOKUP_FUNCTION_ENTRY>(bind(ntdll, "RtlLookupFunctionEntry"));
    g_addVeh = reinterpret_cast<PFN_ADD_VEH>(bind(vehMod, "AddVectoredExceptionHandler"));
    g_removeVeh = reinterpret_cast<PFN_REMOVE_VEH>(bind(vehMod, "RemoveVectoredExceptionHandler"));
}

// buildVehStub：写入 UD2 触发页、登记 RUNTIME_FUNCTION、改 RX 并注册首轮 VEH。
void buildVehStub() {
    // 先解析 VEH 所需导出，缺符号时在建线程与改页之前退出
    resolveVehApis();
    // 单页 RW 内存，写入触发指令、函数表项与最小 UNWIND_INFO 后再改 RX
    BYTE* page = static_cast<BYTE*>(VirtualAlloc(nullptr, kStubPageSize, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    if (!page) throw failByWinErr(GetLastError(), "VirtualAlloc VEH stub failed");
    g_state.stubBase = page;
    g_state.stubSize = kStubPageSize;
    // 偏移 0 放 UD2(0F 0B) 触发 STATUS_ILLEGAL_INSTRUCTION，随后放 RET(C3) 占位
    page[0] = 0x0F;
    page[1] = 0x0B;
    page[2] = 0xC3;
    // 偏移 0x80 放 RUNTIME_FUNCTION：覆盖页内 [0,3)，UnwindInfo 指向偏移 0x100
    RUNTIME_FUNCTION* rf = reinterpret_cast<RUNTIME_FUNCTION*>(page + kStubHeaderOffset);
    rf->BeginAddress = 0;
    rf->EndAddress = 3;
    rf->UnwindInfoAddress = kStubUnwindOffset;
    // 偏移 0x100 放最小叶函数 UNWIND_INFO：Version=1，Flags/Prolog/Codes/Frame 全 0，共 4 字节
    page[kStubUnwindOffset] = 0x01;
    page[kStubUnwindOffset + 1] = 0;
    page[kStubUnwindOffset + 2] = 0;
    page[kStubUnwindOffset + 3] = 0;
    // 改为 RX，执行期间不可再写入；失败则释放该页并按错误分类退出
    DWORD old = 0;
    if (!VirtualProtect(page, kStubPageSize, PAGE_EXECUTE_READ, &old)) {
        DWORD err = GetLastError();
        VirtualFree(page, 0, MEM_RELEASE);
        g_state.stubBase = nullptr;
        g_state.stubSize = 0;
        throw failByWinErr(err, "VirtualProtect VEH stub failed");
    }
    // 先登记函数表，让 RtlLookupFunctionEntry 能覆盖这段非模块代码
    if (!g_rtlAddTable(rf, 1, reinterpret_cast<DWORD64>(page))) {
        VirtualFree(page, 0, MEM_RELEASE);
        g_state.stubBase = nullptr;
        g_state.stubSize = 0;
        throw CardError(3, "E_VERIFY", "RtlAddFunctionTable failed for VEH stub");
    }
    g_state.funcTableAdded = 1;
    emitLog(LVL_INFO, "INFO", "func.table_added", 0, "RUNTIME_FUNCTION table added for stub page");
    // 再注册首轮（First=1）VEH，拿到句柄后才允许任何线程执行 UD2
    PVOID h = g_addVeh(1, &VehHandler);
    if (!h) {
        g_rtlDeleteTable(rf);
        g_state.funcTableAdded = 0;
        VirtualFree(page, 0, MEM_RELEASE);
        g_state.stubBase = nullptr;
        g_state.stubSize = 0;
        throw CardError(3, "E_VERIFY", "AddVectoredExceptionHandler failed");
    }
    g_state.vehHandle = h;
    emitLog(LVL_INFO, "INFO", "veh.registered", 0, "first-chance VEH registered");
    emitLog(LVL_INFO, "INFO", "exception.stub", 0, "UD2 stub armed at offset 0; start address for worker");
}

// VehHandler：首轮 VEH，只消费自建触发页内的 STATUS_ILLEGAL_INSTRUCTION 并重定向到 ropCtx[0]。
LONG CALLBACK VehHandler(PEXCEPTION_POINTERS info) {
    // 缺少异常记录或上下文时不属于本处理器职责，交回后续链
    if (!info || !info->ExceptionRecord || !info->ContextRecord) return EXCEPTION_CONTINUE_SEARCH;
    const EXCEPTION_RECORD* er = info->ExceptionRecord;
    if (er->ExceptionCode != kStatusIllegalInstruction) return EXCEPTION_CONTINUE_SEARCH;
    // 只处理异常地址落在触发页前 3 字节（UD2 指令处）的非法指令异常
    ULONG_PTR rip = static_cast<ULONG_PTR>(er->ExceptionAddress);
    ULONG_PTR base = reinterpret_cast<ULONG_PTR>(g_state.stubBase);
    if (!base || rip < base || rip >= base + 3u) return EXCEPTION_CONTINUE_SEARCH;
    // 无函数表或查找失败说明这段代码未被展开信息覆盖，不能确认来源，继续上抛
    if (!g_state.funcTableAdded || !g_rtlLookupEntry) return EXCEPTION_CONTINUE_SEARCH;
    DWORD64 imageBase = 0;
    if (!g_rtlLookupEntry(static_cast<DWORD64>(rip), &imageBase, nullptr))
        return EXCEPTION_CONTINUE_SEARCH;
    // 只重定向一次；若二次进入说明链自身再次触发异常，继续上抛会以 0xC000001D 崩溃
    if (InterlockedCompareExchange(&g_state.vehDriven, 1, 0) != 0)
        return EXCEPTION_CONTINUE_SEARCH;
    // 记录异常统计，再把 ropCtx[0] 整份写回异常上下文（Rip=StepProtectRW，Rsp=槽 0）
    g_state.exceptionCode = er->ExceptionCode;
    InterlockedIncrement(&g_state.exceptionCount);
    *info->ContextRecord = g_state.ropCtx[0];
    emitLog(LVL_INFO, "INFO", "veh.exception", 0, "VEH caught STATUS_ILLEGAL_INSTRUCTION from stub page");
    emitLog(LVL_INFO, "INFO", "veh.redirect", 0, "VEH redirect: exception consumed, continuing at chain step 1");
    // 返回 CONTINUE_EXECUTION 让内核按修改后的上下文恢复线程；若返回 SEARCH 则进程因未处理异常终止
    return EXCEPTION_CONTINUE_EXECUTION;
}

// runVehVariant：异常触发主线：先装好触发页/函数表/VEH，再以触发页为起点建挂起线程并只排 S2..S7。
void runVehVariant() {
    // 异常处理必须先于线程运行就绪，否则 UD2 无人接住会直接以 0xC000001D 终止进程
    buildVehStub();
    DWORD tid = 0;
    // 线程起点设为触发页偏移 0 的 UD2；恢复后第一条指令即产生 STATUS_ILLEGAL_INSTRUCTION
    LPTHREAD_START_ROUTINE start = reinterpret_cast<LPTHREAD_START_ROUTINE>(g_state.stubBase);
    HANDLE th = CreateThread(nullptr, 0, start, nullptr, CREATE_SUSPENDED, &tid);
    if (!th) throw failByWinErr(GetLastError(), "CreateThread VEH worker failed");
    g_state.hWorker = th;
    emitLog(LVL_INFO, "INFO", "thread.created", 0, "suspended VEH worker thread created at stub page");
    // 取挂起线程初始上下文作模板（其 Rip 即触发页地址），再派生 7 份步骤上下文
    g_state.ropInit.ContextFlags = CONTEXT_FULL;
    NTSTATUS st = g_nt.pNtGetContextThread(th, &g_state.ropInit);
    g_state.contextStatus = st;
    if (st != 0) throw CardError(3, "E_VERIFY", "NtGetContextThread initial failed: " + ntText(st));
    emitLog(LVL_DEBUG, "DEBUG", "context.initial", 0, "initial VEH context captured");
    buildStepContexts();
    // 只排队 S2..S7：S1 由 VEH 处理器把 ropCtx[0] 写入异常上下文后执行，再排队会造成 S1 循环
    queueApcChain(1);
    // 普通 ResumeThread 恢复线程触发 UD2；异常被消费后 S1 返回进入 NtTestAlert 派发 S2
    if (ResumeThread(th) == static_cast<DWORD>(-1))
        throw CardError(2, "E_INTERNAL", "ResumeThread failed: " + winErr(GetLastError()));
    emitLog(LVL_INFO, "INFO", "thread.resumed", 0, "VEH worker resumed via ResumeThread; UD2 expected");
    emitLog(LVL_DEBUG, "DEBUG", "sleep.window", 0, "sleep window opened after VEH redirect");
    // 与 APC 变体共用等待与核对：先等完成事件或线程退出，再验证窗口关闭与摘要
    int wr = waitChainFinished();
    if (wr == 2) throw CardError(2, "E_TIMEOUT", "VEH chain wait failed or timed out (exception not consumed?)");
    if (wr == 3) throw CardError(3, "E_VERIFY", "VEH worker exited before completing chain");
    verifyChainResult();
}
```

条件：见卡头前提；本段另需系统未在策略层禁用 VEH 与 `RtlAddFunctionTable`，`kernelbase.dll`（或 `kernel32.dll`）导出 `AddVectoredExceptionHandler`，且自建页以 `PAGE_EXECUTE_READ` 可执行；启用 CET 阴影栈、CFG 或 ACG 时异常返回与上下文改写可能被拦截，属未核实项。
检测/噪声：自建页出现 `VirtualAlloc`→`VirtualProtect(RX)`→`RtlAddFunctionTable`→`AddVectoredExceptionHandler` 的组合，随后出现一次 `0xC000001D` 异常并立即被重定向；未消费异常时会变成未处理异常导致进程以 `0xC000001D` 崩溃，这是该变体最显著的失败噪声。

### 12. 成功与失败共用的恢复清理

本段实现 `cleanupChain(success)`，由 `run` 在成功与失败两条路径调用：若目标区仍标记为密文则用同一 RC4 密钥强制还原；若保护仍停在 `PAGE_READWRITE` 则按基线 `PAGE_EXECUTE_READ` 恢复，`NtProtectVirtualMemory` 不可用时退回 `VirtualProtect`；对仍存活的自建工作线程调用 `TerminateThread` 并回收句柄；按与注册相反的顺序 `RemoveVectoredExceptionHandler`、`RtlDeleteFunctionTable`、释放触发页；关闭完成事件与命名事件，释放专用返回槽栈与目标区，并用 `SecureZeroMemory` 擦除密钥、上下文与模板，最后输出 `cleanup.done`。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 12/13 段：成功与失败共用的恢复清理
// cleanupChain：还原密文与保护、终止自建线程、注销 VEH 与函数表、关闭对象、释放内存并清零密钥。
void cleanupChain(bool success) {
    // 1) 目标区仍标记为密文时用同一密钥强制再 RC4 一次，避免失败路径遗留密文页
    if (g_state.encrypted && g_state.targetBase) {
        LAB_USTRING data{static_cast<ULONG>(g_state.targetSize), static_cast<ULONG>(g_state.targetSize), static_cast<PUCHAR>(g_state.targetBase)};
        LAB_USTRING key{g_state.keyLen, g_state.keyLen, g_state.key};
        NTSTATUS st = g_nt.pSystemFunction032 ? g_nt.pSystemFunction032(&data, &key)
                                              : static_cast<NTSTATUS>(0xC000007AL);
        if (st == 0) {
            InterlockedExchange(&g_state.encrypted, 0);
        } else {
            emitLog(LVL_ERROR, "ERROR", "recovery.forced", 3, "forced decrypt failed", ntText(st).c_str());
        }
    }
    // 2) 保护仍停在 RW 时按基线恢复 RX；优先 ntdll，导出缺失才退回 VirtualProtect
    if (g_state.protectChanged && g_state.targetBase) {
        PVOID base = g_state.targetBase;
        SIZE_T size = g_state.targetSize;
        ULONG old = 0;
        NTSTATUS st = g_nt.pNtProtectVirtualMemory
                          ? g_nt.pNtProtectVirtualMemory(GetCurrentProcess(), &base, &size,
                                                         g_state.baselineProtect, &old)
                          : static_cast<NTSTATUS>(0xC000007AL);
        if (st != 0) {
            DWORD old2 = 0;
            // 退回 Win32 封装仅在 ntdll 导出不可用时作为兜底，正常路径不会走到
            if (VirtualProtect(g_state.targetBase, g_state.targetSize, g_state.baselineProtect, &old2)) st = 0;
        }
        if (st == 0) {
            InterlockedExchange(&g_state.protectChanged, 0);
        } else {
            emitLog(LVL_ERROR, "ERROR", "recovery.forced", 3, "forced RX restore failed", ntText(st).c_str());
        }
    }
    // 3) 工作线程若仍存活（超时挂起或返回槽链断裂），终止本进程自建线程并回收句柄
    if (g_state.hWorker) {
        if (WaitForSingleObject(g_state.hWorker, 0) != WAIT_OBJECT_0) {
            emitLog(LVL_WARN, "WARN", "recovery.forced", 2, "worker thread still alive; terminating self-owned thread");
            TerminateThread(g_state.hWorker, 1);
            WaitForSingleObject(g_state.hWorker, 2000);
        }
        CloseHandle(g_state.hWorker);
        g_state.hWorker = nullptr;
    }
    // 4) 按注册的逆序撤销：先移除 VEH，再删除函数表，最后释放触发页
    if (g_state.vehHandle && g_removeVeh) {
        g_removeVeh(g_state.vehHandle);
        g_state.vehHandle = nullptr;
    }
    if (g_state.funcTableAdded && g_state.stubBase && g_rtlDeleteTable) {
        RUNTIME_FUNCTION* rf = reinterpret_cast<RUNTIME_FUNCTION*>(
            static_cast<BYTE*>(g_state.stubBase) + kStubHeaderOffset);
        g_rtlDeleteTable(rf);
        g_state.funcTableAdded = 0;
    }
    if (g_state.stubBase) {
        VirtualFree(g_state.stubBase, 0, MEM_RELEASE);
        g_state.stubBase = nullptr;
        g_state.stubSize = 0;
    }
    // 5) 关闭本进程创建的事件句柄，释放专用返回槽栈与目标区
    if (g_state.evtDone) {
        CloseHandle(g_state.evtDone);
        g_state.evtDone = nullptr;
    }
    if (g_state.evtSignal) {
        CloseHandle(g_state.evtSignal);
        g_state.evtSignal = nullptr;
    }
    if (g_state.chainStack) {
        VirtualFree(g_state.chainStack, 0, MEM_RELEASE);
        g_state.chainStack = nullptr;
        g_state.chainStackSize = 0;
    }
    if (g_state.targetBase) {
        VirtualFree(g_state.targetBase, 0, MEM_RELEASE);
        g_state.targetBase = nullptr;
        g_state.targetSize = 0;
    }
    // 6) 擦除密钥、保存的上下文与派生 CONTEXT，并重置链标志，避免内存残留与状态串用
    SecureZeroMemory(g_state.key, sizeof(g_state.key));
    g_state.keyLen = 0;
    SecureZeroMemory(&g_state.savedCtx, sizeof(g_state.savedCtx));
    SecureZeroMemory(g_state.ropCtx, sizeof(g_state.ropCtx));
    SecureZeroMemory(&g_state.ropInit, sizeof(g_state.ropInit));
    g_state.doneFlag = 0;
    g_state.chainFailed = 0;
    g_state.encrypted = 0;
    g_state.protectChanged = 0;
    g_state.vehDriven = 0;
    g_state.exceptionCount = 0;
    g_state.exceptionCode = 0;
    // 最后输出清理结论：成功路径 rc=0，失败路径 rc=2，便于从日志区分两条路径
    emitLog(LVL_INFO, "INFO", "cleanup.done", success ? 0 : 2,
            success ? "cleanup complete after successful chain" : "cleanup complete after failure");
}
```

条件：见卡头前提；本段另需当前进程保有对自建线程的 `THREAD_TERMINATE` 权限、对自建事件/内存的关闭与释放权限；`RemoveVectoredExceptionHandler` 与 `RtlDeleteFunctionTable` 仅在同一进程内注册过时才调用。
检测/噪声：失败路径会依次出现 `recovery.forced`（强制解密/还原）、可能的 `TerminateThread` 与 `cleanup.done`（rc=2）；成功路径只有 `cleanup.done`（rc=0）。`SecureZeroMemory` 与 `VirtualFree` 不留可回读密文。

### 13. 只读自检、运行流程与入口

本段给出 `runSelftest`、`run` 与 `main`：`runSelftest` 只根据已合并配置与编译期常量打印 `selftest ok: variant=... sleep_ms=... event_name=... key_len=... target_bytes=... pages=... no_memory_write=1` 并输出 `selftest.begin`/`selftest.ok`；`run` 解析命令行与四层配置，`--selftest` 时直接走只读分支，否则校验页大小、解析导出、准备目标区与事件对象，按 `--variant` 分派到 `runApcVariant` 或 `runVehVariant`，并在 `try/catch(...)` 中保证成功或失败都调用 `cleanupChain`；`main` 把 `CardError` 映射为 D02 `fatal` 日志与退出码，未预期异常归 `E_INTERNAL`（退出 2）。

```cpp
// FoliageAPX异常触发睡眠混淆.cpp 第 13/13 段：只读自检、运行流程与入口
// runSelftest：只读核对模式，打印参数摘要与 no_memory_write=1，不调用事件/线程/内存/VEH 相关 API。
int runSelftest(const Config& cfg) {
    emitLog(LVL_INFO, "INFO", "selftest.begin", 0, "selftest begin: read-only config check");
    // 目标页数按编译期常量推算，不访问真实内存；event_name 与密钥格式已由配置层校验
    int pages = static_cast<int>(kTargetSize / 4096u);
    std::printf("selftest ok: variant=%s sleep_ms=%lu event_name=%s key_len=%zu target_bytes=%zu pages=%d no_memory_write=1\n",
                cfg.variant == VARIANT_VEH ? "veh" : "apc",
                static_cast<unsigned long>(cfg.sleepMs), cfg.eventName.c_str(),
                cfg.rc4Key.size(), static_cast<size_t>(kTargetSize), pages);
    std::fflush(stdout);
    emitLog(LVL_INFO, "INFO", "selftest.ok", 0, "selftest ok: no event/thread/memory/VEH API called");
    return 0;
}

// run：解析命令行与配置，按 --selftest 只读自检，否则解析 API、准备对象并执行所选变体。
int run(int argc, char** argv) {
    // 命令行与四层配置在此阶段完成校验；参数/JSON/权限错误由 main 统一映射退出码
    CliOptions opt = parseArgs(argc, argv);
    Config cfg = loadConfig(opt);
    // 只读自检分支不调用任何会创建对象、分配内存或改保护的系统 API
    if (opt.selftest) return runSelftest(cfg);
    // 目标区与专用栈布局按 4 KiB 页设计，页大小不符时直接按 E_VERIFY 拒绝
    SYSTEM_INFO si{};
    GetSystemInfo(&si);
    if (si.dwPageSize != 4096u) throw CardError(3, "E_VERIFY", "page size must be 4096 for this lab build");
    // 先解析并核对导出，再准备目标区、返回槽栈与事件对象
    resolveApis();
    prepareTarget(cfg);
    createRuntimeEvents(cfg);
    // 变体执行放在 try 内：无论成功或抛出，都由 cleanupChain 回收线程、内存、事件与密钥
    bool ok = false;
    try {
        if (cfg.variant == VARIANT_VEH) runVehVariant();
        else runApcVariant();
        ok = true;
    } catch (...) {
        cleanupChain(false);
        throw;
    }
    cleanupChain(true);
    (void)ok;
    return 0;
}

} // namespace

// main：入口，捕获 CardError 输出 D02 fatal 日志并返回其退出码；未预期异常归 E_INTERNAL。
int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const CardError& e) {
        // CardError 携带 D02 退出码与短码：err 写短码，msg 写中文/英文细节
        emitLog(LVL_ERROR, "ERROR", "fatal", e.code, e.detail, e.shortCode);
        return e.code;
    } catch (const std::exception& e) {
        emitLog(LVL_ERROR, "ERROR", "fatal", 2, std::string("unhandled std::exception: ") + e.what(), "E_INTERNAL");
        return 2;
    } catch (...) {
        emitLog(LVL_ERROR, "ERROR", "fatal", 2, "unhandled unknown exception", "E_INTERNAL");
        return 2;
    }
}
```

条件：见卡头前提；`run` 在非自检模式下需要当前进程可调用配置中列出的 `ntdll.dll`/`advapi32.dll`（`veh` 变体另需 `kernelbase.dll` 或 `kernel32.dll`）导出并具备分配、建线程与改自建页保护的权限；`main` 依赖 `stderr`/`stdout` 可写。
检测/噪声：`--selftest` 只产生 `config.*`、`selftest.begin`、`selftest.ok` 日志与一行 `stdout` 摘要，不产生内存保护、线程、事件或内存分配事件；失败路径固定出现 `fatal`（`err` 为 `E_*` 短码，`rc` 即进程退出码）。

## 预期行为与失败分支

下表为本卡程序按代码逻辑应表现的行为；证据状态为 `文档核对`，以下均未在实机编译或运行，不写成实测结果。

| 场景 | 预期日志与输出 | 退出码 | 说明 |
| --- | --- | --- | --- |
| `--help` | `stdout` 打印用法 | 0 | 不加载配置、不触碰系统 API |
| `CSKF_RC4_KEY=<RC4_KEY> ...exe --selftest` | `config.loaded`、`selftest.begin`、`selftest.ok`；`stdout` 最后一行 `selftest ok: variant=apc sleep_ms=2000 event_name=cskf-lab-sleep-event key_len=... target_bytes=16384 pages=4 no_memory_write=1` | 0 | 只读路径，不调用 `CreateEventW`/`CreateThread`/`VirtualAlloc`/`NtProtectVirtualMemory`/`SystemFunction032`/`NtQueueApcThread`/`AddVectoredExceptionHandler`/`RtlAddFunctionTable` |
| `--variant apc` 正常路径 | `runtime.ready`→`region.allocated`→`region.baseline`→`event.created`→`thread.created`→`context.initial`→7 条 `context.derived` 与 `apc.queued`→`thread.resumed`→S1..S7 的 `step.*`（`step.wait_begin` 与 `step.wait_done` 之间约 `<SLEEP_MS>` 毫秒）→`chain.done`→`cleanup.done`（rc=0） | 0 | 目标区 RX→RW→密文窗口→解密→RX；7 个 APC 全部派发，S6 保存上下文后 S7 置完成 |
| `--variant veh` 正常路径 | 在 `apc` 路径的步骤日志之前增加 `func.table_added`→`veh.registered`→`exception.stub`；恢复后出现 `veh.exception`→`veh.redirect`→`step.protect_rw`，之后与 APC 路径相同的 S2..S7 与收尾日志；`apc.queued` 只有 6 条（步骤 2–7） | 0 | `UD2` 被 VEH 消费并重定向至 `ropCtx[0]`，S1 不在 APC 队列中，避免 S1 循环 |
| `<RC4_KEY>` 缺失或格式不符 | `fatal`，`err=E_ARG` | 1 | 无编译期密钥默认值，必须由 `CSKF_RC4_KEY`/`--rc4-key`/JSON 运行时注入 |
| JSON 语法、编码、重复键、尾随内容或超 1 MiB | `fatal`，`err=E_JSON` | 3 | 顶层非对象、空文件与 BOM 同属该分支；已知字段类型不符为 `E_VERIFY`（3） |
| 命名事件 `<EVENT_NAME>` 已存在 | `fatal`，`err=E_VERIFY`，`detail` 提示同名事件 | 3 | 新句柄被关闭，不覆盖既有对象 |
| 目标区或专用栈分配被拒 | `fatal`，`err=E_PERM` | 4 | 拒绝访问类错误；非权限的 `VirtualAlloc` 错误归 `E_INTERNAL`（2） |
| 线程未进入可提醒等待、APC 未派发或返回槽链断裂 | 主线程等待到 `<SLEEP_MS>+15000` 毫秒后 `fatal`，`err=E_TIMEOUT`；`recovery.forced` 记录强制还原与终止，最终 `cleanup.done`（rc=2） | 2 | 失败教学分支：APC 只在可提醒等待或 `NtTestAlert` 时交付，链停滞表现为超时而非立即崩溃 |
| 某步骤失败（`NtProtectVirtualMemory`/`SystemFunction032`/`NtQueueApcThread`/`NtGetContextThread` 非 0，或 S4 摘要不符） | 工作线程提前退出，主线程 `fatal`，`err=E_VERIFY`；此前有对应 `step.protect_rw`/`step.encrypted`/`step.wait_done`/`step.decrypted`/`step.protect_rx`/`step.context_saved` 错误行 | 3 | 步骤置 `chainFailed` 后调用 `RtlExitUserThread`，清理路径还原密文与保护 |
| VEH 未注册、条件不匹配、函数表查找失败或二次异常返回 `EXCEPTION_CONTINUE_SEARCH` | 无 `cleanup.done`；进程因未处理 `STATUS_ILLEGAL_INSTRUCTION` 终止 | `0xC000001D`（程序无法捕获） | 仅 `veh` 变体；验证该分支需隔离虚拟机或快照，系统事件日志可记录异常终止 |
| `RtlAddFunctionTable` 返回 FALSE 或 `AddVectoredExceptionHandler` 返回空 | `fatal`，`err=E_VERIFY`；已分配的触发页、函数表与注册在异常发生前撤销 | 3 | 发生在建线程之前，不会触发未处理异常 |
| 启用 CET 阴影栈、CFG 或 ACG | 预期在首次上下文恢复或异常返回时被拦截而异常终止，行为随系统策略变化 | 未定 | **未核实项**：本卡未在启用 CET 的 Windows 11 实机验证；失败后只能终止当前进程并回滚快照 |

## 对应检测观测

本卡只描述防御方可见的遥测与内存状态变化，所有观测均以隔离靶场与自建进程为前提；判据引用库内 [检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)，本卡只回填 ATT&CK ID 与检测映射条目对应关系，不改写公共映射表。

| 观测点 | 本卡程序的预期表现 | 防守方可关注之处 |
| --- | --- | --- |
| ETW-TI `NtQueueApcThread` | 同一挂起工作线程在数毫秒内连续收到 7 次（`apc`）或 6 次（`veh`）`NtQueueApcThread`，`ApcRoutine` 指向 `ntdll!NtContinue`，随后线程才恢复 | 连发 `NtQueueApcThread` + `NtContinue` 是本机制最直接的调用序列；对应检测映射第 3–6 条中的 `NtQueueApcThread`+`NtContinue` 链与 `NtContinue` 异常调用来源判据 |
| ETW-TI `NtContinue` 与 `NtTestAlert` | `NtContinue` 在 APC 交付与 `NtTestAlert` 串链处反复出现，恢复上下文中的 `Rip` 指向私有代码、`Rsp` 指向私有返回槽栈 | 非调试器、非正常线程启动路径上的连续 `NtContinue`；与定时器/APC 来源配对做组合判断，单点不作结论 |
| 线程创建、挂起与恢复 | `thread.created` 对应 `CREATE_SUSPENDED` 线程；`apc` 变体用 `NtAlertResumeThread`，`veh` 变体用 `ResumeThread`，均紧接批量 APC 排队 | 挂起创建、批量 APC 排队与恢复在短窗口成组出现；本卡只在本进程内排队，跨进程 `NtQueueApcThread` 是更强的可疑信号 |
| 页保护翻转与密文窗口 | 同进程 16 KiB `MEM_PRIVATE` 区在数毫秒内 `PAGE_EXECUTE_READ`→`PAGE_EXECUTE_READWRITE`→`PAGE_EXECUTE_READ`；RW 窗口持续约 `<SLEEP_MS>`，期间内容变为高熵密文，解密后恢复为确定性低熵图案 | ETW-TI `NtProtectVirtualMemory` 或轮询 `VirtualQuery` 可捕获保护翻转；RW 窗口内做页快照计算熵值可看到加密窗口；`pe-sieve` 等扫描可提示私有 RX 页异常 |
| 事件对象与等待状态 | 进程持有命名手动重置事件 `\BaseNamedObjects\<EVENT_NAME>` 与未命名完成事件；`StepWait` 期间工作线程处于非提醒等待、无 CPU 占用 | 隔离靶场可用对象枚举工具核对命名事件；等待时长与 `<SLEEP_MS>` 参数一致可作辅助线索 |
| VEH、函数表与异常 | `veh` 变体出现私有 RX 页、`RtlAddFunctionTable` 为页外 `RUNTIME_FUNCTION` 登记、`AddVectoredExceptionHandler` 首轮注册，随后一次 `0xC000001D` 异常被立即重定向而非崩溃 | 非模块代码页执行 `UD2` 且由 VEH 消费，是异常触发睡眠链的显著信号；未消费时进程以 `0xC000001D` 终止，属高危异常终止事件 |
| 进程与命令行 | 进程命令行携带 `--variant`/`--sleep-ms` 或环境变量 `CSKF_*`，进程为自建测试程序，不连接网络、不写业务文件 | 只作为靶场对照与教学标识；真实环境中同形调用序列需结合宿主进程与授权范围判断 |

检测映射落点：

- 库内 [检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)：使用第 3–6 条组合判据，即 `NtContinue` 异常调用来源、定时器/APC 来源配对、`NtQueueApcThread` 连发 `NtContinue` 链、异常展开信息与 `RtlAddFunctionTable` 缺口的综合判断；具体规则名、阈值与查询语句以该表为准，本卡不另立阈值。
- ATT&CK：**T1027**（Obfuscated Files or Information，混淆文件或信息），父战术为 Defense Evasion；睡眠混淆把明文驻留改为加密窗口驻留，主映射记为 T1027。同专题 [Ekko 计时器睡眠混淆](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)（R-C2X-37）另链 T1620（Reflective Code Loading），本卡不复制该映射。
- 同专题 [Foliage 与 Fiber 睡眠混淆](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Foliage与Fiber.md)（R-C2X-38）对照：原生 Foliage 使用 `NtDelayExecution` 定时回调、`[Rsp]=NtTestAlert` 串链与 `KSecDD` IOCTL 加密；本卡把等待改为非提醒的 `NtWaitForSingleObject` 有界等待、加密改为 `advapi32!SystemFunction032`，并新增 `veh` 异常入口，因此观测面多了命名事件等待与 VEH/函数表登记两类信号。

## 清理与回滚

运行期清理由程序自身完成，异常回滚与残留核对按以下顺序执行：

1. **正常与受控失败路径**：`cleanupChain` 在成功与失败时都会执行，顺序为「仍为密文则强制解密 → 保护仍为 RW 则恢复 RX → 终止仍存活的自建工作线程并关闭句柄 → `RemoveVectoredExceptionHandler` → `RtlDeleteFunctionTable` → 释放 UD2 触发页 → 关闭 `evtDone`/`evtSignal` → 释放返回槽栈与目标区 → `SecureZeroMemory` 擦除密钥、`savedCtx`、`ropCtx` 与 `ropInit` → 输出 `cleanup.done`」。正常结束时 `cleanup.done` 的 `rc=0`，失败路径为 `rc=2`，此前视情况出现 `recovery.forced`。
2. **VEH 未消费异常（进程以 `0xC000001D` 终止）**：程序无法再执行清理代码；操作系统会关闭该进程全部句柄（命名事件在最后一个句柄关闭后消失）、回收其私有内存与挂起线程，但可能留下崩溃转储、Event Viewer 应用错误记录与 `WER` 队列项。回滚方式为恢复隔离虚拟机快照或手动删除本卡测试产生的转储文件；确认方法见第 5 条。
3. **CET/CFG/ACG 拦截或首次上下文恢复失败**：属未核实项，可能表现为进程异常终止或线程卡死；不要尝试在宿主上修补，直接恢复测试前快照，并记录系统版本与缓解策略以便后续回填。
4. **外部中断与残留进程**：若主线程长时间无响应，先确认只针对本卡自建的 `FoliageAPX异常触发睡眠混淆.exe` 进程执行终止（或恢复虚拟机快照），不要对无关进程操作；程序自身的等待上界为 `<SLEEP_MS>+15000` 毫秒，正常情况下超时后会走 `E_TIMEOUT` 清理路径而不需要外部干预。
5. **清理核对**：
   - 进程：`tasklist | findstr /I FoliageAPX` 应无匹配；隔离虚拟机中确认没有残留的同名自建线程。
   - 命名事件：用 WinObj 或 Process Explorer 查看 `\BaseNamedObjects\<EVENT_NAME>` 应已消失；若仍存在，说明仍有持有句柄的测试进程，需定位并关闭后再复核。
   - 文件：删除编译与运行产物 `FoliageAPX异常触发睡眠混淆.cpp` 的本地编译副本、`.obj`/`.pdb`/`.exe`、重定向得到的 `verify.jsonl`、以及临时 `cskf.json`；这些产物均不提交入库。
   - 环境变量：在测试会话中清除 `CSKF_RC4_KEY`、`CSKF_CONFIG`、`CSKF_SLEEP_MS`、`CSKF_EVENT_NAME` 与 `CSKF_LOG_LEVEL` 环境变量，避免密钥残留到后续进程；命令行 `--rc4-key` 会进入 shell 历史，测试后清空该会话历史或不使用该参数。
   - 复验只读路径：重新执行 `CSKF_RC4_KEY=<RC4_KEY> FoliageAPX异常触发睡眠混淆.exe --selftest`，确认退出 0 且 `stdout` 末行为 `selftest ok: ... no_memory_write=1`，说明可执行文件与配置未受污染。
6. **不修改共享状态**：本卡不写注册表、不装服务、不建计划任务、不发网络请求、不修改系统证书或防火墙；若靶场额外采集了 ETW/Procmon 记录，按靶场规程归档或删除，不提交到仓库。

## 来源与许可

### 库内文件

以下文件按仓库 `main` 在 2026-12-23 的版本核对，仅作机制、约定与格式引用，未复制其代码：

- [建设目标](../../../../../项目文档/建设目标.md)、[数据契约](../../../../../项目文档/数据契约.md)（代码卡节）、[代码卡组装公共约定（D02）](../../../../../项目文档/代码卡组装/公共约定.md)、[写作规范](../../../../../项目文档/写作规范.md)：卡头字段、占位符、四层配置、JSON Lines 日志、退出码、分段与注释要求。
- [交接需求 RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 的 `R-C2X-217` 行：本卡选题、调用链与观测要求来源。
- [睡眠混淆与内存加密：机制与源码拆解](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md)：Foliage 的挂起线程、`NtContinue` APC 链、`[Rsp]=NtTestAlert` 串链与定时回调描述。
- [睡眠混淆与内存加密：检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)：第 3–6 条组合判据；本卡「对应检测观测」一节按其条目引用。
- [Foliage 与 Fiber 睡眠混淆（R-C2X-38）](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Foliage与Fiber.md)、[Ekko 计时器睡眠混淆（R-C2X-37）](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)：同专题格式模型、检测映射与 T1027/T1620 标注对照。

### 官方文档与上游出处（取得日期：2026-12-23）

| 内容 | 出处 | 适用条件与说明 |
| --- | --- | --- |
| `NtContinue`、`NtQueueApcThread`、`NtAlertResumeThread`、`NtTestAlert`、`NtProtectVirtualMemory`、`NtWaitForSingleObject`、`NtGetContextThread`、`RtlExitUserThread` | Microsoft Learn：Windows Driver Kit（WDK）`ntifs`/`ntddk` 文档中对应 `Nt*`/`Rtl*` 条目 | 本卡按名称从 System32 的 `ntdll.dll` 运行时解析并校验导出位置；内部导出与不同 Windows 版本可能变化，未在全部版本核对 |
| `RtlAddFunctionTable`、`RtlDeleteFunctionTable`、`RtlLookupFunctionEntry`、`RUNTIME_FUNCTION`、`UNWIND_INFO` | Microsoft Learn：Windows SDK / Win32 文档与 `winnt.h` 中异常处理与运行时函数条目 | `veh` 变体使用；自建码页内的 `RUNTIME_FUNCTION` 与最小 `UNWIND_INFO` 按 x64 展开约定手写，未在实机验证 |
| `CreateEventW` | Microsoft Learn：CreateEventW（`synchapi`），<https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createeventw> | 命名手动重置事件；`ERROR_ALREADY_EXISTS` 按 `E_VERIFY` 处理 |
| `CreateThread` | Microsoft Learn：CreateThread（`processthreadsapi`），<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createthread> | 以 `CREATE_SUSPENDED` 挂起创建；`veh` 变体把起点设为自建 UD2 码页 |
| `VirtualAlloc`、`VirtualProtect` | Microsoft Learn：VirtualAlloc、VirtualProtect（`memoryapi`），<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc> 与 <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> | 目标区与触发页均为私有内存；`VirtualFree(MEM_RELEASE)` 回收 |
| `AddVectoredExceptionHandler`、`RemoveVectoredExceptionHandler` | Microsoft Learn：AddVectoredExceptionHandler、RemoveVectoredExceptionHandler（`errhandlingapi`），<https://learn.microsoft.com/en-us/windows/win32/api/errhandlingapi/nf-errhandlingapi-addvectoredexceptionhandler> 与 <https://learn.microsoft.com/en-us/windows/win32/api/errhandlingapi/nf-errhandlingapi-removevectoredexceptionhandler> | 首轮 VEH（`First=1`）；处理 `0xC000001D` 并返回 `EXCEPTION_CONTINUE_EXECUTION` |
| `SystemFunction032`（RC4） | `advapi32.dll` 未公开导出，无官方文档；参数顺序 `(Data, Key)` 依据公开研究资料与库内机制拆解交叉核对 | 未文档化导出，部分 Windows 版本可能已移除或行为差异；调用前校验属于 `advapi32.dll` 映像，按 `E_VERIFY` 失败退出 |
| ATT&CK T1027（Obfuscated Files or Information） | MITRE ATT&CK，<https://attack.mitre.org/techniques/T1027/> | 本卡主映射；睡眠混淆通过加密窗口隐藏驻留内容，属 Defense Evasion |
| ATT&CK T1620（Reflective Code Loading） | MITRE ATT&CK，<https://attack.mitre.org/techniques/T1620/> | 仅作为 Ekko 卡对照列出，本卡不映射 T1620 |
| Intel APX（Advanced Performance Extensions） | Intel 体系结构文档 | 属 CPU 指令集扩展，不是 Windows 睡眠混淆 API；本卡 `--variant veh` 的名称沿用清单标签，不声称依赖 APX |
| Foliage 上游实现（SecIdiot） | 公开研究/演示材料，未归档入库 | 本卡未复制其源码，仅按库内机制描述自行实现教学版；若需复核请回查原出处并遵守原许可 |

### 许可

本卡文字与示例代码为原创，按仓库约定采用 MIT 许可随 `CyberSecurityKnowledgeFramework` 发布。所引用的 Windows 文档、MITRE ATT&CK、机制拆解与同专题卡片保留各自原许可；本卡不包含第三方源码片段、真实密钥、真实域名或公网服务地址，示例中的事件名、密钥与时间戳均为隔离靶场占位值。证据状态为 **`文档核对`**：未编译、未运行、未采集实机 ETW/内存事件。
