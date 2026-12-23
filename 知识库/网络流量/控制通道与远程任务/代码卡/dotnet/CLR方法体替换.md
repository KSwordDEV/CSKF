# CLR 方法体替换（R-C2X-170）
语言/运行时：C++17（MSVC x64，编译为原生 DLL；手写 COM 导出，无 ATL） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621（`corprof.h`、`corhdr.h`、`corerror.h`、`objbase.h`）、MSVC 19.3x（VS 2022 x64 工具集）；目标进程为 .NET Framework 4.x（`ICorProfilerCallback4` 可用）或 .NET 6+ ｜ 前提与权限：仅自有隔离靶场的测试程序集与测试方法；profiler 须随目标进程启动时加载（.NET Core/.NET 6+ 用 `CORECLR_ENABLE_PROFILING`、`CORECLR_PROFILER`、`CORECLR_PROFILER_PATH`，.NET Framework 用 `COR_ENABLE_PROFILING`、`COR_PROFILER`、`COR_PROFILER_PATH`）；无需管理员 ｜ 动作：`Initialize 经 SetEventMask2 设 COR_PRF_MONITOR_JIT_COMPILATION|COR_PRF_MONITOR_MODULE_LOADS|COR_PRF_ENABLE_REJIT → ModuleLoadFinished 登记目标程序集 → JITCompilationStarted 经 GetFunctionInfo 取 ModuleID/mdToken，GetModuleMetaData+GetMethodProps 匹配目标 → GetILFunctionBody 备份原 IL → 构造 tiny/FAT 方法头与替换 IL → GetILFunctionBodyAllocator 分配并 SetILFunctionBody 替换 → 已 JIT 方法经 EnumJITedFunctions2 匹配后 RequestReJIT/RequestReJITWithInliners → ReJITCompilationStarted 后 GetReJITParameters 回调经 ICorProfilerFunctionControl::SetCodegenFlags(COR_PRF_REJIT_BLOCK_INLINING)+SetILFunctionBody 应用；失败分支保留原 IL 并记 rc` ｜ 占位符：`<PROFILER_DLL>`、`<PROFILER_GUID>`、`<TARGET_ASSEMBLY>`、`<TARGET_METHOD>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-170 的完整可构建 C++17 单文件版本，源文件保存为 `CLR方法体替换.cpp`（UTF-8 无 BOM），编译为 `CLR方法体替换.dll` 后作为 CLR Profiler 注入**自有隔离靶场进程**。它演示 `ICorProfilerCallback4` + `ICorProfilerInfo` 组合下的方法体替换：在 `JITCompilationStarted` 中用 `GetFunctionInfo` 取 `ModuleID`/`mdToken`，用元数据接口核对目标方法，用 `GetILFunctionBody` 取并备份原 IL，构造 tiny 或 FAT 方法头与一段**固定的测试 IL**（`ldc.i4.s`/`ldc.i4` 加 `ret`，把目标方法的返回值改为配置值），再用 `ICorProfilerInfo::GetILFunctionBodyAllocator` 分配新方法体并调用 `SetILFunctionBody` 提交；对已 JIT 的方法经 `EnumJITedFunctions2` 匹配后调用 `RequestReJIT` / `RequestReJITWithInliners`，在 `ReJITCompilationStarted` 与 `GetReJITParameters` 回调里设置 `COR_PRF_REJIT_BLOCK_INLINING` 并用 `ICorProfilerFunctionControl::SetILFunctionBody` 应用新 IL。

用途限于教学与防守观测：让读者在隔离靶场观察「同一进程内 JIT 生成的本地代码与磁盘程序集 IL 不一致」的形态、CLR ETW `JIT` 事件的字段差异、profiler DLL 加载与环境变量痕迹，以及 `CORPROF_E_NOT_AVAILABLE`、`CORPROF_E_IL_BODY_*` 等失败分支。程序不包含真实载荷、不联网、不写磁盘、不持久化，只替换用户显式配置的测试程序集中的测试方法；替换 IL 只做常量返回，不引用任何元数据 token，因此无需修复 `ldstr`/`call` 的 token。禁止用于第三方程序、生产进程或未经授权的目标；不写真实域名、公网 IP、令牌或密钥。

配置注入、JSON Lines 日志与退出码分类按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。格式参照同库 [Ekko 计时器](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md) 与 [HTML 接触点](../caldera/HTML接触点.md)；本卡只做静态编写与文档核对，**未编译、未在 CLR 进程加载、未采集 ETW 事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **启动加载与事件掩码**。CLR profiler 只能随目标进程启动加载：.NET 6+（CoreCLR）在进程环境设置 `CORECLR_ENABLE_PROFILING=1`、`CORECLR_PROFILER={GUID}`、`CORECLR_PROFILER_PATH=<PROFILER_DLL>`；.NET Framework 4.x 用 `COR_ENABLE_PROFILING=1`、`COR_PROFILER={GUID}`、`COR_PROFILER_PATH=<PROFILER_DLL>`（.NET Framework 4.7.1+ 的 `CORECLR_*` 也可用）。CLR 读取环境变量后调用 `DllGetClassObject` 创建回调对象并调用 `Initialize(IUnknown*)`；`Initialize` 中只能设置一次事件掩码：`ICorProfilerInfo5::SetEventMask2(COR_PRF_MONITOR_JIT_COMPILATION | COR_PRF_MONITOR_MODULE_LOADS | COR_PRF_ENABLE_REJIT, 0)`，低版本回退 `ICorProfilerInfo::SetEventMask`。`COR_PRF_ENABLE_REJIT` 未设或被拒时，`RequestReJIT` 返回 `CORPROF_E_NOT_AVAILABLE`，本卡降级为只在 `JITCompilationStarted` 做首次替换并记 `profiler.init_degraded`。缺少 `COR_PRF_MONITOR_JIT_COMPILATION` 则收不到 `JITCompilationStarted`。
2. **`JITCompilationStarted` 内替换顺序**。`GetFunctionInfo(functionId, &classId, &moduleId, &token)` 取得 `ModuleID` 与 `mdToken`（方法为 `mdMethodDef`）；`GetModuleMetaData(moduleId, ofRead, IID_IMetaDataImport, &meta)` 后用 `GetMethodProps` 与 `GetTypeDefProps`/`GetTypeRefProps` 拼出 `Type::Method` 与 `<TARGET_METHOD>` 比对；命中后 `GetILFunctionBody(moduleId, token, &pMethodHeader, &cbIL)` 取原方法体并**按字节复制备份**（含方法头）；随后构造新方法头与替换 IL，用 `GetILFunctionBodyAllocator(moduleId, &pMalloc)` 返回的 `IMalloc` 分配（[文档要求](https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerinfo-getilfunctionbodyallocator-method)），复制后调用 `SetILFunctionBody(moduleId, token, (LPCBYTE)pNew)`。`JITCompilationStarted` 中禁止调用会触发重入或阻塞的 API，也不要在回调里写锁等待。
3. **IL 方法头与替换字节**。tiny 头为 1 字节 `(codeSize << 2) | 0x02`，`codeSize ≤ 63`，代码紧随其后；FAT 头 12 字节：首 WORD 低 12 位 `flags`（`0x0003` 表示 FAT）、高 4 位为头部 dword 数 `3`，故首 WORD 为 `0x3003`；随后 `MaxStack`（WORD）、`CodeSize`（DWORD）、`LocalVarSigTok`（DWORD，无局部变量时为 0），代码从偏移 12 开始；更多节（异常处理）用 `CorILMethod_MoreSects` 标志并在代码后追加。本卡替换 IL 为 `ldc.i4.s <int8>`（`0x1F`）或 `ldc.i4 <int32>`（`0x20`）加 `ret`（`0x2A`），`MaxStack=1`，无 token，故不存在重定位；`force_fat=true` 或代码超过 63 字节时强制 FAT 头，用于对照 `MethodILToNativeMap` 与内存扫描时的方法头形态。替换 IL 必须与目标签名栈平衡，返回非 `int` 的测试方法不要把 `ldc.i4` 与 `ret` 硬配。
4. **运行中重编译（ReJIT）与内联**。已 JIT 的方法不会再次进入首次 `JITCompilationStarted`，只能走 ReJIT：`ICorProfilerInfo4::EnumJITedFunctions2` 枚举已编译函数（`COR_PRF_FUNCTION{FunctionId, ReJitId}`），按 `moduleId` 与元数据名匹配目标后调用 `ICorProfilerInfo4::RequestReJIT(cFunctions, moduleIds, methodIds)`；若目标已被内联进调用方，还须 `ICorProfilerInfo6::RequestReJITWithInliners(COR_PRF_REJIT_BLOCK_INLINING, ...)` 连同内联副本一并重编译（旧运行时无 Info6 时只能 `RequestReJIT`，已内联处仍执行旧代码）。重编译开始触发 `ICorProfilerCallback4::ReJITCompilationStarted(FunctionID, ReJITID, BOOL)`；CLR 再调 `ICorProfilerCallback4::GetReJITParameters(ModuleID, mdMethodDef, ICorProfilerFunctionControl*)`，profiler 在回调里调用 `pFunctionControl->SetCodegenFlags(COR_PRF_REJIT_BLOCK_INLINING)` 设标志并 `SetILFunctionBody(pbIL)` 提交本次重编译的 IL。需求行把获取控制接口写作 `ICorProfilerInfo4::GetReJITParameters`；按 `corprof.h` 定义，`GetReJITParameters` 是 `ICorProfilerCallback4` 的回调方法（CLR 传入 `ICorProfilerFunctionControl` 指针），本卡按头文件实现并在此标明，若所用 SDK 另有同名转发以头文件为准。ReJIT 不写磁盘程序集，进程退出即恢复；`RequestRevert` 可撤销 ReJIT，本卡不调用。`RequestReJIT` 需要运行时处于可重编译状态，本卡在 `ModuleLoadFinished` 回调内提交；若被运行时拒绝（含锁定限制、已内联或事件掩码未启 ReJIT），按失败分支记 `rejit.failed` 并保留原 IL。
5. **失败分支与保留原 IL**。`GetILFunctionBody` 返回 `CORPROF_E_IL_BODY_*`（方法无 IL 体、本机/内部方法、动态方法或已失败状态）时立即记 `il.replace_failed` 并保持原方法体不动；失败分支还包括：`CORPROF_E_NOT_AVAILABLE`（未启 `COR_PRF_ENABLE_REJIT` 或运行时拒绝 ReJIT 请求）、方法已内联且只调用 `RequestReJIT`、`GetILFunctionBodyAllocator` 失败或分配失败、`SetILFunctionBody` 返回失败（本卡此时 `Free` 新块并保留原 IL）、元数据读取失败或 token 非 `mdMethodDef`、配置非法（`Initialize` 记 `fatal` 并返回 `E_FAIL`，CLR 忽略该 profiler）。所有失败都用 D02 短码分类写入日志 `rc` 与 `err`，原 IL 仍在备份表中可对照。
6. **备份表与回滚边界**。备份表按 `moduleId:token` 记录原 IL 字节（含方法头）与新 IL 字节，仅存于进程内存；`SetILFunctionBody` 只影响后续 JIT/ReJIT 使用的方法体，不回写磁盘程序集，进程退出或卸载即消失。恢复原行为需对 ReJIT 方法调用 `ICorProfilerInfo4::RequestRevert` 或重启目标进程；`DllRegisterServer`/`DllUnregisterServer` 保留导出但不在本卡写注册表（CLR 用环境变量加载 profiler，不依赖 COM 注册）。
7. **位置与版本差异**。`.NET Framework 4.x` 的 `corprof.h` 以 `ICorProfilerCallback4` 为 ReJIT 基线；`ICorProfilerInfo5`（`SetEventMask2`）与 `ICorProfilerInfo6`（`RequestReJITWithInliners`）通过 `QueryInterface` 取得，缺失时自动回退到 `SetEventMask` 与 `RequestReJIT`。`.NET 6+` 使用 CoreCLR，接口编号相同但需 `CORECLR_*` 环境变量，且 ReadyToRun/分层编译与动态 PGO 可能改变首次 JIT 与内联时机；`COR_PRF_MONITOR_JIT_COMPILATION` 下动态方法（`DynamicMethod`、`Expression.Compile`）同样会出现 `JITCompilationStarted`，本卡只匹配元数据目标，不对动态方法做替换。驱动加载、CRT 初始化与 profiler `DllMain` 阶段不写日志，避免重入。

## 配置、占位符与日志

占位符只用本卡用到的项（`<PROFILER_DLL>`、`<PROFILER_GUID>`、`<TARGET_ASSEMBLY>`、`<TARGET_METHOD>` 取自 R-C2X-169/170 交接行的命名，`<CONFIG_FILE>`、`<LOG_LEVEL>` 取自 D02 第 2 节）；DLL 内没有命令行参数层，合并顺序为环境变量 `CSKF_*` > JSON 字段 > 编译期默认宏：

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<PROFILER_DLL>` | path，默认 `C:\lab\clr\CLR方法体替换.dll`；≤260 字符 | `profiler_dll` | `CSKF_PROFILER_DLL` | `CSKF_PROFILER_DLL_DEFAULT` | 记录本次加载的 profiler 路径（不参与 CLR 自身加载；CLR 路径由 `CORECLR_PROFILER_PATH`/`COR_PROFILER_PATH` 指定） |
| `<PROFILER_GUID>` | string，默认 `11111111-2222-3333-4444-555555555555`；36 字符 GUID | `profiler_guid` | `CSKF_PROFILER_GUID` | `CSKF_PROFILER_GUID_DEFAULT` | `DllGetClassObject` 与 `CORECLR_PROFILER`/`COR_PROFILER` 的 CLSID 比对；仅靶场占位 GUID |
| `<TARGET_ASSEMBLY>` | string，默认 `CskfLab.Target`；≤256 字符，不含路径分隔符与 `..` | `target_assembly` | `CSKF_TARGET_ASSEMBLY` | `CSKF_TARGET_ASSEMBLY_DEFAULT` | 与 `GetModuleInfo` 返回的模块文件名去 `.dll` 后缀后忽略大小写比对 |
| `<TARGET_METHOD>` | string，默认 `CskfLab.Target.Program::Compute`；格式 `Type::Method` | `target_method` | `CSKF_TARGET_METHOD` | `CSKF_TARGET_METHOD_DEFAULT` | 与元数据 `GetTypeDefProps`/`GetTypeRefProps`+`GetMethodProps` 拼出的名称精确比对 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口由 `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` 解析；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | 日志过滤级别，低于该级别不写 |

本卡自有 JSON 字段（不在 D02 固定表内，按卡声明）：`replacement_value`（int32，默认 `42`，`CSKF_REPLACEMENT_VALUE`/`CSKF_REPLACEMENT_VALUE_DEFAULT`）替换方法返回的常量；`force_fat`（bool，默认 `false`，`CSKF_FORCE_FAT`/`CSKF_FORCE_FAT_DEFAULT`）强制 FAT 方法头；`rejit_existing`（bool，默认 `true`，`CSKF_REJIT_EXISTING`/`CSKF_REJIT_EXISTING_DEFAULT`）在目标模块加载后枚举已 JIT 方法并请求 ReJIT。

隔离靶场 `cskf.json` 示例（仅本卡字段，路径为占位示例）：

```json
{
  "log_level": "INFO",
  "profiler_dll": "C:\\lab\\clr\\CLR方法体替换.dll",
  "profiler_guid": "11111111-2222-3333-4444-555555555555",
  "target_assembly": "CskfLab.Target",
  "target_method": "CskfLab.Target.Program::Compute",
  "replacement_value": 42,
  "force_fat": false,
  "rejit_existing": true
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件不产生目标侧代码改动；`config.loaded` 只记日志级别、目标程序集/方法与布尔开关，不打印配置原文、键值外字段或绝对地址。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段以外的日志字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `clrreplace`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4 分类值）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`、`duration_ms`。事件名：`config.loaded`、`profiler.init`、`profiler.init_degraded`、`module.loaded`、`method.match`、`il.backup`、`il.replaced`、`il.replace_failed`、`rejit.requested`、`rejit.none`、`rejit.started`、`rejit.params`、`rejit.finished`、`rejit.failed`、`rejit.error`、`shutdown`、`fatal`。

六条虚构日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"clrreplace","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO target_assembly=CskfLab.Target target_method=CskfLab.Target.Program::Compute force_fat=0 rejit_existing=1"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"clrreplace","event":"profiler.init","session_id":"","task_id":"","rc":0,"msg":"CLR profiler attached: monitor_jit=1 rejit=1"}
{"ts":"2026-12-23T08:00:00.300Z","level":"INFO","component":"clrreplace","event":"module.loaded","session_id":"","task_id":"","rc":0,"msg":"target assembly loaded: CskfLab.Target"}
{"ts":"2026-12-23T08:00:00.350Z","level":"INFO","component":"clrreplace","event":"il.backup","session_id":"","task_id":"","rc":0,"msg":"original IL backed up (tiny) trigger=jit","bytes":7}
{"ts":"2026-12-23T08:00:00.352Z","level":"INFO","component":"clrreplace","event":"il.replaced","session_id":"","task_id":"","rc":0,"msg":"JIT body replaced trigger=jit header=tiny","bytes":4}
{"ts":"2026-12-23T08:00:01.010Z","level":"WARN","component":"clrreplace","event":"il.replace_failed","session_id":"","task_id":"","rc":3,"msg":"backup failed; keeping original IL (rejit)","err":"E_VERIFY: GetILFunctionBody hr=0x80131357 (CORPROF_E_IL_BODY_*; original IL kept)","bytes":0}
```
条件：仅在已授权隔离靶场运行；`stderr` 由启动器重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志由目标进程内的 profiler 写入目标进程 `stderr`，不是系统遥测；`msg`、`err` 只含阶段、长度、目标名与 HRESULT 十六进制，不含 IL 字节、令牌、密钥或真实主机路径。

| 退出码/rc | 短码 | 触发场景（本卡程序实际写入 `rc` 与 `err`） |
| --- | --- | --- |
| 0 | `E_OK` | 正常路径：配置合并通过、`Initialize` 成功、目标方法命中并替换（或正常无命中/无已 JIT 方法） |
| 1 | `E_ARG` | `CSKF_PROFILER_GUID`/`CSKF_PROFILER_DLL`/`CSKF_TARGET_*` 格式非法或越界；显式 `CSKF_CONFIG` 文件不存在或不可读；`force_fat`/`rejit_existing` 环境变量取值非布尔 |
| 2 | `E_INTERNAL` | `ICorProfilerInfo` 缺失；`GetILFunctionBodyAllocator` 失败或分配返回空；回调内未预期 C++ 异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、重复键、顶层非对象、非 UTF-8 或超 1 MiB（`E_JSON`）；字段类型不符、`GetILFunctionBody` 返回 `CORPROF_E_IL_BODY_*`、`SetILFunctionBody`/`ICorProfilerFunctionControl::SetILFunctionBody` 失败、`CORPROF_E_NOT_AVAILABLE`、ReJIT 被拒（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件存在但读取被拒（`ERROR_ACCESS_DENIED`） |

构建：`cl /nologo /std:c++17 /EHsc /LD /W3 /utf-8 /D_CRT_SECURE_NO_WARNINGS CLR方法体替换.cpp ole32.lib oleaut32.lib`（MSVC 19.3x x64，Windows SDK 10.0.22621 的 `corprof.h` 需含 `ICorProfilerInfo4`–`6`；输出 `CLR方法体替换.dll`，编译产物不提交；按实际位置替换为 `<PROFILER_DLL>` 时不要提交 DLL）。
校验：`dumpbin /nologo /exports CLR方法体替换.dll | findstr /R "DllGetClassObject DllCanUnloadNow DllRegisterServer DllUnregisterServer"` 核对四个导出；再在隔离靶场设置 `CORECLR_ENABLE_PROFILING=1`、`CORECLR_PROFILER={11111111-2222-3333-4444-555555555555}`、`CORECLR_PROFILER_PATH=<PROFILER_DLL>`、`CSKF_TARGET_ASSEMBLY=<TARGET_ASSEMBLY>`、`CSKF_TARGET_METHOD=<TARGET_METHOD>` 启动自有测试程序并把 `stderr` 重定向到受控文件（.NET Framework 4.x 改用 `COR_ENABLE_PROFILING`、`COR_PROFILER`、`COR_PROFILER_PATH`）；日志出现 `profiler.init`、`il.backup`、`il.replaced` 且目标方法返回 `replacement_value` 即通过。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `CLR方法体替换.cpp`，可直接交给上方 `构建：` 命令。

### 1. 文件头、编译开关、占位符默认宏与全局状态

本段给出 `CLR方法体替换.cpp` 的编译前提、头文件集合、D02 占位符默认宏、日志级别与配置结构、备份表与全局进程状态 `g_state`，以及跨段使用的 `hrHex` 与 `emitLog` 前置声明。`g_state` 位于本 DLL 映像中，保存 profiler 接口指针、目标模块、已 JIT 重编译开关、引用计数与备份表；`BackupEntry` 按 `moduleId:token` 保存原 IL 与新 IL，供失败对照与回滚说明。

```cpp
// CLR方法体替换.cpp 第 1/12 段：文件头、编译开关、占位符默认宏与全局状态
// CLR 方法体替换 —— R-C2X-170 profiler DLL 单文件源码（仅自有隔离靶场测试程序集）
// 用途：经 CLR Profiling API 在 JITCompilationStarted 中备份原 IL 并调用 SetILFunctionBody
//       替换为固定测试 IL（ldc.i4 + ret）；对已 JIT 方法经 RequestReJIT* 触达 ReJIT 回调。
// 输入：CORECLR_* 或 COR_* 启动环境变量，以及 CSKF_* 环境变量/JSON 配置（D02 四层）
// 输出：stderr 上 JSON Lines 日志（D02 第 4 节）；DLL 不退出进程，失败以 rc 字段分类
// 依赖：Windows SDK 10.0.22621（corprof.h/corhdr.h/corerror.h）、ole32.lib、MSVC 19.3x x64
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <objbase.h>
#include <corprof.h>     // ICorProfilerCallback4 / ICorProfilerInfo1-6 / ICorProfilerFunctionControl
#include <corhdr.h>      // mdMethodDef、CorILMethod_* 与元数据 token 常量
#include <corerror.h>    // CORPROF_E_NOT_AVAILABLE 等 profiling HRESULT
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <new>           // std::nothrow
#include <string>
#include <unordered_map>
#include <vector>

// 隔离靶场编译期默认值：占位符只在默认宏与说明中，源码不硬编码真实地址与真实 GUID。
#ifndef CSKF_PROFILER_DLL_DEFAULT
#define CSKF_PROFILER_DLL_DEFAULT "C:\\lab\\clr\\CLR方法体替换.dll"
#endif
#ifndef CSKF_PROFILER_GUID_DEFAULT
#define CSKF_PROFILER_GUID_DEFAULT "11111111-2222-3333-4444-555555555555"
#endif
#ifndef CSKF_TARGET_ASSEMBLY_DEFAULT
#define CSKF_TARGET_ASSEMBLY_DEFAULT "CskfLab.Target"
#endif
#ifndef CSKF_TARGET_METHOD_DEFAULT
#define CSKF_TARGET_METHOD_DEFAULT "CskfLab.Target.Program::Compute"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif

namespace {

// 日志级别：数值越大越严重；emitLog 按 g_state.cfg.log_level 过滤低于当前级别的日志。
enum class LogLevel : int { Debug = 0, Info = 1, Warn = 2, Error = 3 };

// Config：环境变量/JSON/编译宏合并后的最终配置；replacement_value 是替换方法返回的测试常量。
struct Config {
    std::string profiler_dll = CSKF_PROFILER_DLL_DEFAULT;
    std::string profiler_guid = CSKF_PROFILER_GUID_DEFAULT;
    std::string target_assembly = CSKF_TARGET_ASSEMBLY_DEFAULT;
    std::string target_method = CSKF_TARGET_METHOD_DEFAULT;
    LogLevel log_level = LogLevel::Info;
    int replacement_value = 42;    // 自定字段：替换 IL 中的常量
    bool force_fat = false;        // 自定字段：强制使用 FAT 方法头
    bool rejit_existing = true;    // 自定字段：模块加载后对已 JIT 方法请求 ReJIT
};

// TargetSpec：由 <TARGET_METHOD> 按 "::" 拆出的类型全名与方法名，匹配元数据时分别比对。
struct TargetSpec {
    std::string type_name;
    std::string method_name;
};

// BackupEntry：每个命中 (moduleId, token) 的原 IL（含方法头）与新 IL；仅进程内存，不写盘。
struct BackupEntry {
    std::vector<uint8_t> original_il;
    std::vector<uint8_t> replaced_il;
    bool replaced = false;
};

// ProfileState：profiler 全局状态；ref_count/factory_ref/lock_count 供 DllCanUnloadNow 判定。
struct ProfileState {
    Config cfg;
    TargetSpec target;
    GUID profiler_clsid{};            // 由 profiler_guid 解析，供 DllGetClassObject 比对
    ICorProfilerInfo* info = nullptr; // Initialize 传入的 ICorProfilerInfo（AddRef）
    ICorProfilerInfo4* info4 = nullptr;  // RequestReJIT / EnumJITedFunctions2
    ICorProfilerInfo5* info5 = nullptr;  // SetEventMask2
    ICorProfilerInfo6* info6 = nullptr;  // RequestReJITWithInliners
    ModuleID target_module = 0;       // ModuleLoadFinished 登记的目标程序集模块
    std::string target_module_path;
    LONG ref_count = 0, factory_ref = 0, lock_count = 0;
    bool monitoring_jit = false;      // COR_PRF_MONITOR_JIT_COMPILATION 已生效
    bool rejit_enabled = false;       // COR_PRF_ENABLE_REJIT 已写入事件掩码
    bool initialized = false;
    std::unordered_map<std::string, BackupEntry> backups;  // 键 "moduleId:token"
};

// 全局单例：DLL 生命周期内唯一；CLR 保证 Initialize/JIT 回调间的调用顺序，日志与备份表不加额外锁。
ProfileState g_state;

// hrHex：把 HRESULT 格式化为 0xXXXXXXXX，用于日志 err 字段，便于与 corerror.h 对照。
std::string hrHex(HRESULT hr) {
    char buf[32];
    sprintf_s(buf, "0x%08X", (unsigned)hr);
    return buf;
}

// backupKey：生成备份表键 "moduleId:token"（token 为 8 位十六进制）。
std::string backupKey(ModuleID moduleId, mdToken token) {
    char buf[64];
    sprintf_s(buf, "%u:%08X", (unsigned)moduleId, (unsigned)token);
    return buf;
}

// emitLog 前置声明：定义在第 4 段；默认参数只为省去无关字段，err 为空且 bytes<0 时省略对应字段。
void emitLog(LogLevel level, const char* event, int rc, const std::string& msg,
             const std::string& err = std::string(), long long bytes = -1,
             long long duration_ms = -1);

}  // namespace
```
条件：见卡头前提；本段只声明类型与默认宏，不执行任何 profiler 注册、内存改写或文件写入。
检测/噪声：无独立行为，随主流程（第 10 段 `Initialize` 与第 11 段 JIT/ReJIT 回调）触发。

### 2. 最小 JSON 对象解析器与文件读取

本段实现只服务配置文件的扁平 JSON 解析和带 1 MiB 上限的 UTF-8 文件读取，以及路径转换 `utf8ToWide`。解析器接受字符串（含 `\"`、`\\`、`\/`、`\b`、`\f`、`\n`、`\r`、`\t` 与 BMP `\uXXXX`）、32 位整数与布尔值，拒绝嵌套对象/数组、浮点、注释、尾随逗号、重复键与 UTF-8 BOM；这些拒绝在配置合并阶段分别映射到 D02 的 `E_JSON` 或 `E_VERIFY`。

```cpp
// CLR方法体替换.cpp 第 2/12 段：最小 JSON 对象解析器与文件读取
// utf8ToWide：把 UTF-8 路径转为 UTF-16，供 CreateFileW 使用；失败返回空串由调用方报错。
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return std::wstring();
    int len = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, nullptr, 0);
    if (len <= 1) return std::wstring();  // 0 为失败，1 仅含终止符，均视为无效
    std::wstring out((size_t)len - 1, L'\0');
    // 第二次转换写入缓冲区；失败同样返回空串
    if (MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, &out[0], len) != len) return std::wstring();
    return out;
}

// FileReadStatus：区分“不存在（默认配置可跳过）”“拒绝访问（E_PERM）”与其他读取失败。
enum FileReadStatus { FileOk = 0, FileNotFound = 1, FileDenied = 2, FileInvalid = 3 };

// readTextFile：有界读取配置文件；超过 kMaxCfgBytes(1 MiB) 立即停止并归 FileInvalid。
FileReadStatus readTextFile(const std::string& path, std::string& out, std::string& errOut) {
    std::wstring widePath = utf8ToWide(path);
    if (widePath.empty()) { errOut = "path is not valid UTF-8"; return FileInvalid; }
    // 只读打开，允许其他进程共享读写；不存在与拒绝访问分开返回
    HANDLE h = CreateFileW(widePath.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) return FileNotFound;
        if (e == ERROR_ACCESS_DENIED || e == ERROR_SHARING_VIOLATION) { errOut = "access denied"; return FileDenied; }
        errOut = "open failed";
        return FileInvalid;
    }
    const size_t kMaxCfgBytes = 1048576;  // 与 D02 配置上限一致
    std::string data;
    char buf[4096];
    DWORD got = 0;
    // 分块读取并累计长度；超限即关闭句柄返回失败，不继续读大文件
    while (ReadFile(h, buf, (DWORD)sizeof(buf), &got, nullptr) && got > 0) {
        data.append(buf, got);
        if (data.size() > kMaxCfgBytes) {
            CloseHandle(h);
            errOut = "config exceeds 1 MiB";
            return FileInvalid;
        }
    }
    CloseHandle(h);
    out.swap(data);
    return FileOk;
}

// JsonValue：扁平 JSON 字段值，只支持 string / int32 范围整数 / bool 三种类型。
struct JsonValue {
    enum Kind { Str, Int, Bool } kind = Str;
    std::string s;
    long long i = 0;
    bool b = false;
};

// scanJsonString：从 p 指向的引号开始扫描 JSON 字符串，处理转义并编码 BMP \uXXXX 为 UTF-8。
// 返回 true 时 p 停在结束引号之后；控制字符、非法转义与代理对区段（0xD800-0xDFFF）均报错。
bool scanJsonString(const std::string& t, size_t& p, std::string& out) {
    if (p >= t.size() || t[p] != '"') return false;
    ++p;
    out.clear();
    while (p < t.size()) {
        unsigned char c = (unsigned char)t[p++];
        if (c == '"') return true;            // 正常结束
        if (c < 0x20) return false;           // 未转义控制字符非法
        if (c != '\\') { out.push_back((char)c); continue; }
        if (p >= t.size()) return false;      // 反斜杠后必须有转义字符
        char e = t[p++];
        switch (e) {
        case '"': out.push_back('"'); break;
        case '\\': out.push_back('\\'); break;
        case '/': out.push_back('/'); break;
        case 'b': out.push_back('\b'); break;
        case 'f': out.push_back('\f'); break;
        case 'n': out.push_back('\n'); break;
        case 'r': out.push_back('\r'); break;
        case 't': out.push_back('\t'); break;
        case 'u': {
            if (p + 4 > t.size()) return false;
            unsigned int cp = 0;
            // 读取 4 位十六进制码点；非法十六进制字符直接失败
            for (int k = 0; k < 4; ++k) {
                char h = t[p++];
                unsigned int v = 0;
                if (h >= '0' && h <= '9') v = (unsigned int)(h - '0');
                else if (h >= 'a' && h <= 'f') v = (unsigned int)(h - 'a' + 10);
                else if (h >= 'A' && h <= 'F') v = (unsigned int)(h - 'A' + 10);
                else return false;
                cp = (cp << 4) | v;
            }
            if (cp >= 0xD800 && cp <= 0xDFFF) return false;  // 不支持代理对
            // 按码点范围输出 1–3 字节 UTF-8（配置字段足够，非 BMP 需代理对故拒绝）
            if (cp < 0x80) out.push_back((char)cp);
            else if (cp < 0x800) {
                out.push_back((char)(0xC0 | (cp >> 6)));
                out.push_back((char)(0x80 | (cp & 0x3F)));
            } else {
                out.push_back((char)(0xE0 | (cp >> 12)));
                out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
                out.push_back((char)(0x80 | (cp & 0x3F)));
            }
            break;
        }
        default: return false;                // 未知转义
        }
    }
    return false;                             // 未遇到结束引号
}

// parseFlatJsonObject：解析顶层扁平对象；重复键、BOM、非对象顶层、嵌套值与尾随内容报错。
bool parseFlatJsonObject(const std::string& t, std::unordered_map<std::string, JsonValue>& out, std::string& err) {
    out.clear();
    const size_t n = t.size();
    // 与 D02 一致：BOM 归 E_JSON，不接受
    if (n >= 3 && (unsigned char)t[0] == 0xEF && (unsigned char)t[1] == 0xBB && (unsigned char)t[2] == 0xBF) {
        err = "BOM not allowed";
        return false;
    }
    size_t p = 0;
    // skipWs：跳过 JSON 允许的四种空白字符
    auto skipWs = [&]() { while (p < n && (t[p] == ' ' || t[p] == '\t' || t[p] == '\r' || t[p] == '\n')) ++p; };
    skipWs();
    if (p >= n || t[p] != '{') { err = "top-level value must be an object"; return false; }
    ++p;
    skipWs();
    if (p < n && t[p] == '}') {  // 空对象
        ++p;
        skipWs();
        if (p != n) { err = "trailing content"; return false; }
        return true;
    }
    for (;;) {
        skipWs();
        std::string key;
        if (!scanJsonString(t, p, key)) { err = "invalid object key"; return false; }
        // 重复键在 D02 中归 E_JSON；在插入前检查以免覆盖
        if (out.find(key) != out.end()) { err = "duplicate key: " + key; return false; }
        skipWs();
        if (p >= n || t[p] != ':') { err = "missing ':'"; return false; }
        ++p;
        skipWs();
        if (p >= n) { err = "unexpected end"; return false; }
        JsonValue v;
        // 按首字符分派：字符串、true、false 或整数
        if (t[p] == '"') {
            v.kind = JsonValue::Str;
            if (!scanJsonString(t, p, v.s)) { err = "invalid string for " + key; return false; }
        } else if (t.compare(p, 4, "true") == 0) {
            v.kind = JsonValue::Bool;
            v.b = true;
            p += 4;
        } else if (t.compare(p, 5, "false") == 0) {
            v.kind = JsonValue::Bool;
            v.b = false;
            p += 5;
        } else {
            size_t start = p;
            if (t[p] == '-') ++p;
            if (p >= n || !isdigit((unsigned char)t[p])) { err = "invalid value for " + key; return false; }
            while (p < n && isdigit((unsigned char)t[p])) ++p;
            // 配置只收整数；小数、指数、数组与对象一律按语法错误拒绝
            if (p < n && (t[p] == '.' || t[p] == 'e' || t[p] == 'E' || t[p] == '{' || t[p] == '[')) {
                err = "non-integer value for " + key;
                return false;
            }
            std::string num = t.substr(start, p - start);
            if (num.size() > 12) { err = "integer out of range for " + key; return false; }
            v.kind = JsonValue::Int;
            v.i = std::strtoll(num.c_str(), nullptr, 10);
        }
        out.emplace(key, std::move(v));
        skipWs();
        if (p < n && t[p] == ',') { ++p; continue; }
        if (p < n && t[p] == '}') { ++p; break; }
        err = "expected ',' or '}'";
        return false;
    }
    skipWs();
    if (p != n) { err = "trailing content"; return false; }
    return true;
}
```
条件：仅在 `Initialize` 合并配置时调用；配置文件可由 `CSKF_CONFIG` 指向，默认 `./cskf.json` 不存在时跳过；不读取其他文件。
检测/噪声：只读配置文件可能产生目标进程对配置路径的读取审计；不写文件、不联网、不修改进程代码。

### 3. 四层配置合并、校验与 GUID 解析

本段实现 `parseGUID`、`parseLogLevel` 与 `loadConfig`。`loadConfig` 依次处理 `CSKF_CONFIG` 路径、文件读取状态（显式指定但缺失退出 1、拒绝访问退出 4、默认缺失跳过、JSON 语法/BOM/超限退出 3）、字段合并（环境变量 > JSON 字段 > 编译宏默认）与格式校验（GUID 36 字符、目标名格式、日志级别枚举、整数范围），成功后一次性写入 `g_state.cfg`、`g_state.target` 与 `g_state.profiler_clsid` 并写 `config.loaded` 日志。

```cpp
// CLR方法体替换.cpp 第 3/12 段：四层配置合并、校验与 GUID 解析
// hexVal：单个十六进制字符转数值，非法返回 -1。
int hexVal(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

// parseGUID：按 8-4-4-4-12 格式解析 36 字符 GUID 字符串；Data1/2/3 按大端字符串还原为小端字段。
bool parseGUID(const std::string& s, GUID& g) {
    if (s.size() != 36 || s[8] != '-' || s[13] != '-' || s[18] != '-' || s[23] != '-') return false;
    unsigned int octet[16] = {};
    size_t idx = 0;
    // 逐段扫描：跳过连字符，每次取两个十六进制字符组成一个字节
    for (size_t i = 0; i < s.size();) {
        if (s[i] == '-') { ++i; continue; }
        int hi = hexVal(s[i]), lo = hexVal(s[i + 1]);
        if (hi < 0 || lo < 0 || idx >= 16) return false;
        octet[idx++] = (unsigned int)((hi << 4) | lo);
        i += 2;
    }
    if (idx != 16) return false;
    // GUID 字段序：Data1 四个字节、Data2/Data3 各两个字节、Data4 八个字节
    g.Data1 = (octet[0] << 24) | (octet[1] << 16) | (octet[2] << 8) | octet[3];
    g.Data2 = (WORD)((octet[4] << 8) | octet[5]);
    g.Data3 = (WORD)((octet[6] << 8) | octet[7]);
    for (int k = 0; k < 8; ++k) g.Data4[k] = (unsigned char)octet[8 + k];
    return true;
}

// parseLogLevel：大小写不敏感解析 DEBUG/INFO/WARN/ERROR，其他字符串返回 false（E_ARG）。
bool parseLogLevel(const std::string& in, LogLevel& out) {
    std::string s = in;
    for (auto& c : s) c = (char)toupper((unsigned char)c);
    if (s == "DEBUG") { out = LogLevel::Debug; return true; }
    if (s == "INFO") { out = LogLevel::Info; return true; }
    if (s == "WARN") { out = LogLevel::Warn; return true; }
    if (s == "ERROR") { out = LogLevel::Error; return true; }
    return false;
}

// loadConfig：按 env > JSON > 编译宏合并配置并校验；失败返回 false，短码/分类与原因写入 rcOut/shortOut/detailOut。
// 输入：无（读环境变量与可选 JSON 文件）；输出：成功时填写 g_state.cfg/target/profiler_clsid 并写 config.loaded。
bool loadConfig(int& rcOut, std::string& shortOut, std::string& detailOut) {
    rcOut = 0;
    shortOut = "E_OK";
    detailOut.clear();
    // fail：统一填写失败分类与短码，便于 Initialize 汇总成一条 fatal 日志
    auto fail = [&](int rc, const char* sc, const std::string& d) {
        rcOut = rc;
        shortOut = sc;
        detailOut = d;
        return false;
    };
    // 1) 配置路径：CSKF_CONFIG > 默认 ./cskf.json；DLL 内无命令行层
    const char* envCfg = std::getenv("CSKF_CONFIG");
    bool explicitPath = (envCfg && *envCfg) != nullptr;
    std::string path = explicitPath ? std::string(envCfg) : std::string("./cskf.json");
    std::string text, ferr;
    FileReadStatus fs = readTextFile(path, text, ferr);
    if (fs == FileDenied) return fail(4, "E_PERM", "config not readable: " + ferr);
    if (fs == FileNotFound && explicitPath) return fail(1, "E_ARG", "explicit config not found");
    if (fs == FileInvalid) {
        // 显式路径打不开归 E_ARG；默认路径内容超限/读取失败归属 E_JSON 类校验错误
        if (explicitPath) return fail(1, "E_ARG", "explicit config unreadable: " + ferr);
        return fail(3, "E_JSON", "default config invalid: " + ferr);
    }
    // 2) 若读到文件则解析扁平 JSON；不存在默认文件时继续用空对象
    std::unordered_map<std::string, JsonValue> obj;
    if (fs == FileOk && !parseFlatJsonObject(text, obj, ferr)) return fail(3, "E_JSON", ferr);
    // pickStr：环境变量优先，其次 JSON 字符串字段，最后编译期默认；类型不符归 E_VERIFY
    auto pickStr = [&](const char* envName, const char* key, const std::string& def, std::string& out) -> bool {
        const char* e = std::getenv(envName);
        if (e && *e) { out = e; return true; }
        auto it = obj.find(key);
        if (it != obj.end()) {
            if (it->second.kind != JsonValue::Str) {
                fail(3, "E_VERIFY", std::string("field '") + key + "' must be a string");
                return false;
            }
            out = it->second.s;
            return true;
        }
        out = def;
        return true;
    };
    // pickInt：环境变量按十进制解析，越界归 E_ARG；JSON 非整数归 E_VERIFY，越界归 E_ARG
    auto pickInt = [&](const char* envName, const char* key, long long def, long long minV, long long maxV, long long& out) -> bool {
        const char* e = std::getenv(envName);
        if (e && *e) {
            char* end = nullptr;
            long long v = std::strtoll(e, &end, 10);
            if (!end || *end != '\0' || v < minV || v > maxV) {
                fail(1, "E_ARG", std::string("env ") + envName + " out of range");
                return false;
            }
            out = v;
            return true;
        }
        auto it = obj.find(key);
        if (it != obj.end()) {
            if (it->second.kind != JsonValue::Int) {
                fail(3, "E_VERIFY", std::string("field '") + key + "' must be an integer");
                return false;
            }
            if (it->second.i < minV || it->second.i > maxV) {
                fail(1, "E_ARG", std::string("field '") + key + "' out of range");
                return false;
            }
            out = it->second.i;
            return true;
        }
        out = def;
        return true;
    };
    // pickBool：JSON 须为布尔；环境变量接受 1/0/true/false（忽略大小写），其他归 E_ARG
    auto pickBool = [&](const char* envName, const char* key, bool def, bool& out) -> bool {
        const char* e = std::getenv(envName);
        if (e && *e) {
            std::string s = e;
            for (auto& c : s) c = (char)tolower((unsigned char)c);
            if (s == "1" || s == "true") { out = true; return true; }
            if (s == "0" || s == "false") { out = false; return true; }
            fail(1, "E_ARG", std::string("env ") + envName + " must be true/false/1/0");
            return false;
        }
        auto it = obj.find(key);
        if (it != obj.end()) {
            if (it->second.kind != JsonValue::Bool) {
                fail(3, "E_VERIFY", std::string("field '") + key + "' must be a boolean");
                return false;
            }
            out = it->second.b;
            return true;
        }
        out = def;
        return true;
    };
    // 3) 合并各字段：占位符与卡内自定字段均经三层取值
    std::string sDll, sGuid, sAsm, sMethod, sLevel;
    if (!pickStr("CSKF_PROFILER_DLL", "profiler_dll", CSKF_PROFILER_DLL_DEFAULT, sDll)) return false;
    if (!pickStr("CSKF_PROFILER_GUID", "profiler_guid", CSKF_PROFILER_GUID_DEFAULT, sGuid)) return false;
    if (!pickStr("CSKF_TARGET_ASSEMBLY", "target_assembly", CSKF_TARGET_ASSEMBLY_DEFAULT, sAsm)) return false;
    if (!pickStr("CSKF_TARGET_METHOD", "target_method", CSKF_TARGET_METHOD_DEFAULT, sMethod)) return false;
    if (!pickStr("CSKF_LOG_LEVEL", "log_level", CSKF_LOG_LEVEL_DEFAULT, sLevel)) return false;
    long long rv = 42;
    bool ff = false, rj = true;
    if (!pickInt("CSKF_REPLACEMENT_VALUE", "replacement_value", 42, -2147483648LL, 2147483647LL, rv)) return false;
    if (!pickBool("CSKF_FORCE_FAT", "force_fat", false, ff)) return false;
    if (!pickBool("CSKF_REJIT_EXISTING", "rejit_existing", true, rj)) return false;
    // 4) 格式与约束校验：路径长度、GUID、程序集名（无路径分隔符与 ..）、Type::Method 结构
    if (sDll.empty() || sDll.size() > 260) return fail(1, "E_ARG", "profiler_dll must be 1..260 chars");
    GUID clsid{};
    if (!parseGUID(sGuid, clsid)) return fail(1, "E_ARG", "profiler_guid must be a 36-char GUID");
    if (sAsm.empty() || sAsm.size() > 256 || sAsm.find('/') != std::string::npos ||
        sAsm.find('\\') != std::string::npos || sAsm.find("..") != std::string::npos) {
        return fail(1, "E_ARG", "target_assembly invalid");
    }
    size_t sep = sMethod.find("::");
    if (sep == std::string::npos || sep == 0 || sep + 2 >= sMethod.size() || sMethod.size() > 512) {
        return fail(1, "E_ARG", "target_method must be Type::Method");
    }
    std::string typeName = sMethod.substr(0, sep);
    std::string methodName = sMethod.substr(sep + 2);
    if (typeName.find("::") != std::string::npos || methodName.find("::") != std::string::npos) {
        return fail(1, "E_ARG", "target_method has extra '::'");
    }
    LogLevel lv = LogLevel::Info;
    if (!parseLogLevel(sLevel, lv)) return fail(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    // 5) 一次性提交到全局状态，随后记录不含敏感内容的 config.loaded
    Config& c = g_state.cfg;
    c.profiler_dll = sDll;
    c.profiler_guid = sGuid;
    c.target_assembly = sAsm;
    c.target_method = sMethod;
    c.log_level = lv;
    c.replacement_value = (int)rv;
    c.force_fat = ff;
    c.rejit_existing = rj;
    g_state.target.type_name = typeName;
    g_state.target.method_name = methodName;
    g_state.profiler_clsid = clsid;
    emitLog(LogLevel::Info, "config.loaded", 0,
            "config loaded: log_level=" + sLevel + " target_assembly=" + sAsm + " target_method=" + sMethod +
            " force_fat=" + (ff ? "1" : "0") + " rejit_existing=" + (rj ? "1" : "0"));
    return true;
}
```
条件：仅在 `Initialize` 开头调用一次；需要 `CSKF_*` 环境变量或可选 `<CONFIG_FILE>`；不使用命令行参数。
检测/噪声：只产生 `config.loaded` 或 `fatal` 日志；不修改系统配置、不写注册表、不访问网络。

### 4. JSONL 日志与级别过滤

本段实现 D02 第 4 节要求的 JSON Lines 输出：`emitLog` 固定输出 `component=clrreplace` 与空 `session_id`/`task_id`，按 `<LOG_LEVEL>` 过滤，`err`、`bytes`、`duration_ms` 仅在提供时出现。时间戳由 `GetSystemTimeAsFileTime` 派生并格式化为 RFC 3339 UTC 毫秒带 `Z`；单行长度受 `jsonEscape` 256 字节上限约束，避免日志膨胀。日志写向目标进程 `stderr` 并立即 `fflush`，不创建磁盘日志文件。

```cpp
// CLR方法体替换.cpp 第 4/12 段：JSONL 日志与级别过滤
// levelName：LogLevel 枚举转 D02 允许的四个大写字符串。
const char* levelName(LogLevel l) {
    switch (l) {
    case LogLevel::Debug: return "DEBUG";
    case LogLevel::Info: return "INFO";
    case LogLevel::Warn: return "WARN";
    case LogLevel::Error: return "ERROR";
    }
    return "INFO";
}

// formatUtcNowMs：用系统 UTC 文件时间格式化 RFC 3339 毫秒时间戳（带 Z），不依赖本地时区。
std::string formatUtcNowMs() {
    FILETIME ft;
    GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u;
    u.LowPart = ft.dwLowDateTime;
    u.HighPart = ft.dwHighDateTime;
    SYSTEMTIME st;
    FileTimeToSystemTime(&ft, &st);
    // FILETIME 以 100 ns 为单位：先取整秒再对 10000 取模得到毫秒
    unsigned int ms = (unsigned int)((u.QuadPart / 10000ULL) % 1000ULL);
    char buf[48];
    sprintf_s(buf, "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ", (unsigned)st.wYear, (unsigned)st.wMonth,
              (unsigned)st.wDay, (unsigned)st.wHour, (unsigned)st.wMinute, (unsigned)st.wSecond, ms);
    return buf;
}

// jsonEscape：转义引号、反斜杠、控制字符并截断到 256 字节；日志字段不写换行与原始字节。
std::string jsonEscape(const std::string& in) {
    std::string out;
    out.reserve(in.size() + 16);
    size_t limit = in.size() > 256 ? 256 : in.size();
    for (size_t i = 0; i < limit; ++i) {
        unsigned char c = (unsigned char)in[i];
        switch (c) {
        case '"': out += "\\\""; break;
        case '\\': out += "\\\\"; break;
        case '\b': out += "\\b"; break;
        case '\f': out += "\\f"; break;
        case '\n': out += "\\n"; break;
        case '\r': out += "\\r"; break;
        case '\t': out += "\\t"; break;
        default:
            // 其余控制字符统一写成 \u00XX，保证每条日志都是单行合法 JSON
            if (c < 0x20) {
                char buf[8];
                sprintf_s(buf, "\\u%04x", (unsigned)c);
                out += buf;
            } else {
                out.push_back((char)c);
            }
        }
    }
    return out;
}

// emitLog：写一行 D02 第 4 节 JSONL 到 stderr；低于配置级别直接返回；可选字段缺省时省略。
// 输入：level/event/rc/msg 必填，err/bytes/duration_ms 可选（bytes<0、duration_ms<0 表示不输出）。
void emitLog(LogLevel level, const char* event, int rc, const std::string& msg,
             const std::string& err, long long bytes, long long duration_ms) {
    // 级别过滤：DEBUG 0 < INFO 1 < WARN 2 < ERROR 3
    if ((int)level < (int)g_state.cfg.log_level) return;
    std::string line;
    line.reserve(256 + msg.size() + err.size());
    // 固定字段按 D02 顺序输出，session_id/task_id 在 profiler 场景无会话上下文，固定空串
    line += "{\"ts\":\"";
    line += formatUtcNowMs();
    line += "\",\"level\":\"";
    line += levelName(level);
    line += "\",\"component\":\"clrreplace\",\"event\":\"";
    line += event;
    line += "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":";
    line += std::to_string(rc);
    line += ",\"msg\":\"";
    line += jsonEscape(msg);
    line += "\"";
    // 可选字段：仅在有值时追加，不写 null 占位
    if (!err.empty()) {
        line += ",\"err\":\"";
        line += jsonEscape(err);
        line += "\"";
    }
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    line += "}\n";
    // 直接写 stderr 并刷新：DLL 不打开日志文件，由启动器重定向到受控文件
    fwrite(line.data(), 1, line.size(), stderr);
    fflush(stderr);
}
```
条件：任何回调都可调用；日志只写目标进程 `stderr`，不写文件、不发事件、不改注册表。
检测/噪声：日志本身不是系统遥测；若启动器把 `stderr` 落盘会产生文件写入；`msg`/`err` 不含 IL 字节、令牌与真实路径。

### 5. IL 方法体头解析与替换字节/方法头构造

本段解析 `GetILFunctionBody` 返回的原始方法体（tiny 头或 12 字节起的 FAT 头）并构造替换方法体。`parseIlHeader` 只做结构校验与字段提取，不改原缓冲区；`buildReplacementIl` 生成 `ldc.i4.s`/`ldc.i4` 加 `ret` 的测试 IL，代码 ≤63 字节且未强制 FAT 时写 tiny 头，否则写 FAT 头（`0x3003`、`MaxStack=1`、`CodeSize`、`LocalVarSigTok=0`），替换字节不含元数据 token，因此不需要 token 重写。

```cpp
// CLR方法体替换.cpp 第 5/12 段：IL 方法体头解析与替换字节/方法头构造
// IlBodyView：解析后的方法头视图；code 指向原缓冲区内部，总长 total_size 含头部与代码。
struct IlBodyView {
    bool tiny = false;
    uint16_t flags = 0;       // FAT 头低 12 位标志（格式位 + InitLocals/MoreSects 等）
    uint16_t max_stack = 0;   // FAT 头 MaxStack
    uint32_t code_size = 0;   // 代码字节数
    uint32_t local_sig = 0;   // 局部变量签名 token，无局部变量为 0
    size_t header_size = 0;   // 1（tiny）或 hdrDwords*4（FAT，通常 12）
    size_t total_size = 0;    // header_size + code_size
    const uint8_t* code = nullptr;
};

// parseIlHeader：校验并解析方法体头；格式非法或长度不足时返回 false 并写 err（E_VERIFY）。
// 布局依据 ECMA-335 II.25.4.3：tiny 首字节 (size<<2)|0x02；FAT 首 WORD 低 12 位 flags、高 4 位头 dword 数。
bool parseIlHeader(const void* pHeader, size_t cbIl, IlBodyView& v, std::string& err) {
    if (!pHeader || cbIl < 1) { err = "E_VERIFY: empty or null IL body"; return false; }
    const uint8_t* h = static_cast<const uint8_t*>(pHeader);
    uint8_t b0 = h[0];
    if ((b0 & 0x03) == 0x02) {  // tiny：低 2 位 0x02，高 6 位代码长度
        v.tiny = true;
        v.code_size = (uint32_t)(b0 >> 2);
        v.header_size = 1;
        v.total_size = 1 + (size_t)v.code_size;
        // cbIL 由 CLR 给出，仍做边界校验避免构造出的长度越过实际缓冲区
        if (v.total_size > cbIl) { err = "E_VERIFY: tiny IL body truncated"; return false; }
        v.code = h + 1;
        return true;
    }
    if ((b0 & 0x03) == 0x03) {  // FAT：低 2 位 0x03
        if (cbIl < 12) { err = "E_VERIFY: fat IL header truncated"; return false; }
        uint16_t w0 = (uint16_t)(h[0] | (h[1] << 8));
        v.flags = (uint16_t)(w0 & 0x0FFF);
        uint16_t hdrDwords = (uint16_t)((w0 >> 12) & 0x0F);
        v.header_size = (size_t)hdrDwords * 4;
        // 最小 FAT 头为 3 个 dword（flags/size、MaxStack、CodeSize、LocalVarSigTok 共 12 字节）
        if (v.header_size < 12) { err = "E_VERIFY: fat header size below 12 bytes"; return false; }
        v.max_stack = (uint16_t)(h[2] | (h[3] << 8));
        v.code_size = (uint32_t)h[4] | ((uint32_t)h[5] << 8) | ((uint32_t)h[6] << 16) | ((uint32_t)h[7] << 24);
        v.local_sig = (uint32_t)h[8] | ((uint32_t)h[9] << 8) | ((uint32_t)h[10] << 16) | ((uint32_t)h[11] << 24);
        v.total_size = v.header_size + (size_t)v.code_size;
        if (v.total_size > cbIl) { err = "E_VERIFY: fat IL body truncated"; return false; }
        v.code = h + v.header_size;
        return true;
    }
    err = "E_VERIFY: unknown IL header format";
    return false;
}

// appendU32：按小端追加一个 32 位整数，供 FAT 头的 CodeSize/LocalVarSigTok 与 ldci4 立即数使用。
void appendU32(std::vector<uint8_t>& v, uint32_t x) {
    v.push_back((uint8_t)(x & 0xFF));
    v.push_back((uint8_t)((x >> 8) & 0xFF));
    v.push_back((uint8_t)((x >> 16) & 0xFF));
    v.push_back((uint8_t)((x >> 24) & 0xFF));
}

// buildReplacementIl：生成“返回常量”测试 IL 及方法头；force_fat 或代码 >63 字节时写 FAT 头。
// 输入：value 为返回值常量（int32），force_fat 控制方法头形态；输出 out 为完整方法体（头+代码）。
bool buildReplacementIl(int value, bool force_fat, std::vector<uint8_t>& out, std::string& err) {
    out.clear();
    std::vector<uint8_t> code;
    // 选取最短的压栈指令：-128..127 用 ldc.i4.s <int8>（0x1F + 1 字节），其余用 ldc.i4 <int32>（0x20 + 4 字节）
    if (value >= -128 && value <= 127) {
        code.push_back(0x1F);
        code.push_back((uint8_t)(int8_t)value);
    } else {
        code.push_back(0x20);
        appendU32(code, (uint32_t)value);
    }
    code.push_back(0x2A);  // ret：栈顶 int32 作为返回值，栈平衡且无局部变量
    // 方法体选择：tiny 代码上限 63 字节；强制 FAT 或超限时使用 12 字节 FAT 头
    bool useFat = force_fat || code.size() > 63;
    const size_t headerBytes = useFat ? 12 : 1;
    if (code.size() + headerBytes > 1048576) { err = "E_VERIFY: replacement IL too large"; return false; }
    if (!useFat) {
        // tiny 头：高 6 位为代码长度，低 2 位为格式 0x02
        out.push_back((uint8_t)((code.size() << 2) | 0x02));
    } else {
        // FAT 首 WORD：flags=0x0003（FAT 格式，无 InitLocals/MoreSects），头长 3 个 dword 置于高 4 位
        uint16_t w0 = (uint16_t)(0x0003 | (3u << 12));
        out.push_back((uint8_t)(w0 & 0xFF));
        out.push_back((uint8_t)(w0 >> 8));
        // MaxStack=1：ldc.i4 后栈深为 1；ret 消耗该值；不设局部变量故 LocalVarSigTok=0
        out.push_back(1);
        out.push_back(0);
        appendU32(out, (uint32_t)code.size());
        appendU32(out, 0);
    }
    out.insert(out.end(), code.begin(), code.end());
    return true;
}
```
条件：见卡头前提；只处理 `GetILFunctionBody` 返回的自有测试程序集方法体；替换 IL 仅做常量返回，不调用外部方法。
检测/噪声：无独立系统事件；替换后的 IL 会改变目标方法的本地代码与返回常量，属内存态改写，不写磁盘文件。

### 6. 程序集名与方法名匹配

本段解析目标程序集与方法名：`getModulePath` 用 `ICorProfilerInfo::GetModuleInfo` 取模块路径并转为 UTF-8，`normalizeAssemblyName` 去目录、去 `.dll` 后缀并转小写后与 `<TARGET_ASSEMBLY>` 比对；`readMethodNames` 对 `mdMethodDef` token 调用 `GetModuleMetaData` 取 `IMetaDataImport`，再用 `GetMethodProps`、`GetTypeDefProps`（`TypeDef`）或 `GetTypeRefProps`（`TypeRef`）拼出 `Type::Method`，与 `<TARGET_METHOD>` 精确比对。元数据接口读取失败或 token 非 `mdMethodDef` 时返回不匹配，不抛异常。

```cpp
// CLR方法体替换.cpp 第 6/12 段：程序集名与方法名匹配
// wideToUtf8：UTF-16 字符串转 UTF-8，用于模块路径与元数据中的类型/方法名。
std::string wideToUtf8(const WCHAR* w) {
    if (!w || !*w) return std::string();
    int len = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);
    if (len <= 1) return std::string();
    std::string out((size_t)len - 1, '\0');
    // 第二次转换写入实际字节；返回值不等于 len 说明编码失败
    if (WideCharToMultiByte(CP_UTF8, 0, w, -1, &out[0], len, nullptr, nullptr) != len) return std::string();
    return out;
}

// moduleStem：取路径最后一段并去掉扩展名，保留原始大小写，用于日志显示。
std::string moduleStem(const std::string& path) {
    size_t slash = path.find_last_of("\\/");
    std::string name = (slash == std::string::npos) ? path : path.substr(slash + 1);
    size_t dot = name.find_last_of('.');
    return (dot == std::string::npos) ? name : name.substr(0, dot);
}

// normalizeAssemblyName：小写化并去掉结尾 ".dll"，让配置可写 "CskfLab.Target" 或 "CskfLab.Target.dll"。
std::string normalizeAssemblyName(const std::string& in) {
    std::string s = in;
    for (auto& c : s) c = (char)tolower((unsigned char)c);
    if (s.size() > 4 && s.compare(s.size() - 4, 4, ".dll") == 0) s.resize(s.size() - 4);
    return s;
}

// getModulePath：取模块文件路径；GetModuleInfo 的 szName 返回宽字符串，截断时仍按已写缓冲转换。
bool getModulePath(ModuleID moduleId, std::string& pathOut) {
    if (!g_state.info) return false;
    WCHAR buf[1024] = {};
    ULONG cch = 0;
    LPCBYTE base = nullptr;
    AssemblyID asmId = 0;
    // 只读查询：不加载模块、不修改模块状态
    HRESULT hr = g_state.info->GetModuleInfo(moduleId, &base, (ULONG)(sizeof(buf) / sizeof(buf[0])),
                                             &cch, buf, &asmId);
    if (FAILED(hr)) return false;
    pathOut = wideToUtf8(buf);
    return !pathOut.empty();
}

// moduleMatchesTarget：模块路径去扩展名、转小写后与 <TARGET_ASSEMBLY> 比对；命中时回填 pathOut 供日志显示。
bool moduleMatchesTarget(ModuleID moduleId, std::string& pathOut) {
    if (!getModulePath(moduleId, pathOut)) return false;
    std::string actual = normalizeAssemblyName(moduleStem(pathOut));
    std::string want = normalizeAssemblyName(g_state.cfg.target_assembly);
    return !want.empty() && actual == want;
}

// readMethodNames：读取 mdMethodDef 的方法名与所属类型名；token 非 mdMethodDef 或元数据失败返回 false。
// 说明：不匹配属于正常扫描路径，不写日志；内存由 IMetaDataImport/字符串对象自行管理。
bool readMethodNames(ModuleID moduleId, mdToken token, std::string& typeName, std::string& methodName) {
    typeName.clear();
    methodName.clear();
    // 只处理方法定义 token（0x06xxxxxx）；MemberRef 等 token 直接跳过
    if ((token & 0xFF000000u) != 0x06000000u) return false;
    if (!g_state.info) return false;
    IMetaDataImport* meta = nullptr;
    // ofRead 只读打开模块元数据；__uuidof 取 cor.h 中 IMetaDataImport 的 IID
    HRESULT hr = g_state.info->GetModuleMetaData(moduleId, ofRead, __uuidof(IMetaDataImport), (IUnknown**)&meta);
    if (FAILED(hr) || !meta) return false;
    bool ok = false;
    mdTypeDef classTok = 0;
    WCHAR mname[512] = {};
    ULONG cchM = 0;
    DWORD attr = 0;
    PCCOR_SIGNATURE sig = nullptr;
    ULONG cbSig = 0;
    ULONG rva = 0;
    DWORD implFlags = 0;
    // GetMethodProps 同时给出方法所属类型 token（classTok），用于拼 Type::Method
    hr = meta->GetMethodProps(token, &classTok, mname, 512, &cchM, &attr, &sig, &cbSig, &rva, &implFlags);
    if (SUCCEEDED(hr)) {
        methodName = wideToUtf8(mname);
        WCHAR tname[512] = {};
        ULONG cchT = 0;
        DWORD tflags = 0;
        mdToken extends = 0;
        // TypeDef（0x02xxxxxx）从 GetTypeDefProps 取全名（含命名空间）
        if ((classTok & 0xFF000000u) == 0x02000000u) {
            hr = meta->GetTypeDefProps(classTok, tname, 512, &cchT, &tflags, &extends);
            if (SUCCEEDED(hr)) {
                typeName = wideToUtf8(tname);
                ok = !typeName.empty();
            }
        } else if ((classTok & 0xFF000000u) == 0x01000000u) {
            // TypeRef（0x01xxxxxx）表示外部类型，取名称后同样按名称比对，不解析解析作用域
            hr = meta->GetTypeRefProps(classTok, nullptr, tname, 512, &cchT);
            if (SUCCEEDED(hr)) {
                typeName = wideToUtf8(tname);
                ok = !typeName.empty();
            }
        }
    }
    meta->Release();  // 释放元数据接口引用
    return ok;
}

// methodMatchesTarget：按元数据拼出的 Type::Method 与 <TARGET_METHOD> 做精确（区分大小写）比对。
bool methodMatchesTarget(ModuleID moduleId, mdToken token) {
    std::string typeName, methodName;
    if (!readMethodNames(moduleId, token, typeName, methodName)) return false;
    return typeName == g_state.target.type_name && methodName == g_state.target.method_name;
}
```
条件：见卡头前提；仅在 `JITCompilationStarted`、`ReJITCompilationStarted`、`GetReJITParameters` 与 `EnumJITedFunctions2` 枚举中对目标模块调用；不加载或修改程序集。
检测/噪声：无独立事件；频繁读取元数据可能表现为 profiler 回调耗时增加，不产生文件或网络行为。

### 7. 方法体备份与 SetILFunctionBody 替换

本段实现 `captureBackup` 与 `replaceMethodBody`。`captureBackup` 调用 `GetILFunctionBody` 取原方法体；失败（含 `CORPROF_E_IL_BODY_*`）即记 `il.replace_failed` 并保持原 IL；成功则解析方法头并首次写入备份表。`replaceMethodBody` 在该备份之后构建新 IL，用 `GetILFunctionBodyAllocator` 返回的 `IMalloc` 分配并复制，再调用 `SetILFunctionBody` 提交；任何一步失败都释放新块或保留未分配状态并维持原 IL，只有提交成功才把新 IL 记入备份表并写 `il.replaced`。

```cpp
// CLR方法体替换.cpp 第 7/12 段：方法体备份与 SetILFunctionBody 替换
// captureBackup：取原 IL 并解析方法头，首次按 "moduleId:token" 写入内存备份表。
// 返回 false 时调用方必须保持原方法体不动；rcOut/errOut 给出 D02 分类与原因，失败已在此处写日志。
bool captureBackup(ModuleID moduleId, mdToken token, const char* trigger, IlBodyView& oldView,
                   BackupEntry*& backupOut, int& rcOut, std::string& errOut) {
    rcOut = 0;
    errOut.clear();
    backupOut = nullptr;
    if (!g_state.info) {
        rcOut = 2;
        errOut = "E_INTERNAL: ICorProfilerInfo missing";
        emitLog(LogLevel::Warn, "il.replace_failed", rcOut, "profiler info missing; original IL kept", errOut);
        return false;
    }
    // 1) 取原方法体：pOrig 指向 CLR 内部缓冲，cbIL 含方法头与代码；失败含 CORPROF_E_IL_BODY_*
    LPCBYTE pOrig = nullptr;
    ULONG cbOrig = 0;
    HRESULT hr = g_state.info->GetILFunctionBody(moduleId, token, &pOrig, &cbOrig);
    if (FAILED(hr) || !pOrig || cbOrig == 0) {
        rcOut = 3;
        // 不调用任何写接口，原 IL 保持不变；err 附 HRESULT 十六进制便于对照 corerror.h
        errOut = "E_VERIFY: GetILFunctionBody hr=" + hrHex(hr) + " (CORPROF_E_IL_BODY_*; original IL kept)";
        emitLog(LogLevel::Warn, "il.replace_failed", rcOut,
                std::string("backup failed; keeping original IL (") + trigger + ")", errOut, (long long)cbOrig);
        return false;
    }
    // 2) 解析方法头：无法识别的头不猜测长度，直接保留原 IL
    std::string perr;
    if (!parseIlHeader(pOrig, cbOrig, oldView, perr)) {
        rcOut = 3;
        errOut = perr;
        emitLog(LogLevel::Warn, "il.replace_failed", rcOut, "unrecognized original IL header; keeping original IL",
                errOut, (long long)cbOrig);
        return false;
    }
    // 3) 首次命中时复制原方法体（含头）到备份表；重复进入复用已有备份避免覆盖原始副本
    std::string key = backupKey(moduleId, token);
    auto it = g_state.backups.find(key);
    if (it == g_state.backups.end()) {
        BackupEntry e;
        e.original_il.assign(pOrig, pOrig + cbOrig);
        it = g_state.backups.emplace(key, std::move(e)).first;
    }
    backupOut = &it->second;
    emitLog(LogLevel::Info, "il.backup", 0,
            std::string("original IL backed up (") + (oldView.tiny ? "tiny" : "fat") + ") trigger=" + trigger,
            "", (long long)cbOrig);
    return true;
}

// replaceMethodBody：JITCompilationStarted 路径的替换核心；备份 → 构造新 IL → 分配器分配 → SetILFunctionBody。
// 返回 false 时保证未成功写入：原 IL 仍在；rcOut/errOut 记录 D02 分类与短码；成功写 il.replaced。
bool replaceMethodBody(ModuleID moduleId, mdToken token, const char* trigger, int& rcOut, std::string& errOut) {
    rcOut = 0;
    errOut.clear();
    IlBodyView oldView;
    BackupEntry* backup = nullptr;
    // 1) 先备份并解析原 IL；失败即返回，不进入分配与提交
    if (!captureBackup(moduleId, token, trigger, oldView, backup, rcOut, errOut)) return false;
    // 2) 构造新方法头与替换 IL（常量返回）；失败保留原 IL
    std::vector<uint8_t> newIl;
    std::string berr;
    if (!buildReplacementIl(g_state.cfg.replacement_value, g_state.cfg.force_fat, newIl, berr)) {
        rcOut = 3;
        errOut = berr;
        emitLog(LogLevel::Warn, "il.replace_failed", rcOut, "replacement IL build failed; keeping original IL", errOut);
        return false;
    }
    // 3) 取 CLR 指定分配器（文档要求新方法体用该 IMalloc 分配，保证对齐与生命周期匹配）
    IMalloc* alloc = nullptr;
    HRESULT hr = g_state.info->GetILFunctionBodyAllocator(moduleId, &alloc);
    if (FAILED(hr) || !alloc) {
        rcOut = 2;
        errOut = "E_INTERNAL: GetILFunctionBodyAllocator hr=" + hrHex(hr) + " (original IL kept)";
        emitLog(LogLevel::Warn, "il.replace_failed", rcOut, "allocator unavailable; keeping original IL", errOut);
        return false;
    }
    // 4) 分配并复制新方法体（头 + IL 代码）；分配失败归还分配器引用
    void* pNew = alloc->Alloc(newIl.size());
    if (!pNew) {
        alloc->Release();
        rcOut = 2;
        errOut = "E_INTERNAL: out of memory for new IL body (original IL kept)";
        emitLog(LogLevel::Warn, "il.replace_failed", rcOut, "allocation failed; keeping original IL", errOut);
        return false;
    }
    memcpy(pNew, newIl.data(), newIl.size());
    // 5) 提交替换：失败时 Free 新块、归还分配器引用并保留原 IL（未成功提交即未生效）
    hr = g_state.info->SetILFunctionBody(moduleId, token, (LPCBYTE)pNew);
    if (FAILED(hr)) {
        alloc->Free(pNew);
        alloc->Release();
        rcOut = 3;
        errOut = "E_VERIFY: SetILFunctionBody hr=" + hrHex(hr) + " (original IL kept)";
        emitLog(LogLevel::Warn, "il.replace_failed", rcOut, "SetILFunctionBody rejected; original IL kept",
                errOut, (long long)newIl.size());
        return false;
    }
    // 6) 成功：pNew 由 CLR 用同一分配器回收，归还本地引用即可；备份表记录新 IL 供对照
    alloc->Release();
    if (backup) {
        backup->replaced = true;
        backup->replaced_il = newIl;
    }
    emitLog(LogLevel::Info, "il.replaced", 0,
            std::string("JIT body replaced trigger=") + trigger + " header=" +
                (((newIl[0] & 0x03) == 0x02) ? "tiny" : "fat"),
            "", (long long)newIl.size());
    return true;
}
```
条件：仅在 `JITCompilationStarted` 命中目标方法时调用；需 `GetILFunctionBody` 返回有效 IL（本机/无 IL 方法按 `CORPROF_E_IL_BODY_*` 走失败分支）；只改内存中的方法体。
检测/噪声：成功时 `il.backup`/`il.replaced` 各一条日志；系统侧表现为 JIT 生成代码与磁盘程序集 IL 不一致，不产生文件写入或跨进程访问。

### 8. ICorProfilerFunctionControl 替换与已 JIT 方法 ReJIT 请求

本段处理运行中重编译：`applyReJitBody` 复用 `captureBackup` 备份原 IL 后，把新 IL 交给 `ICorProfilerFunctionControl::SetILFunctionBody`（由 `GetReJITParameters` 回调传入），只影响本次重编译，失败时保留原 IL。`requestReJitForTarget` 检查 `COR_PRF_ENABLE_REJIT` 与 `ICorProfilerInfo4` 可用性，再用 `EnumJITedFunctions2` 枚举已 JIT 函数并按 `moduleId` 与元数据名匹配目标方法，去重后优先调用 `ICorProfilerInfo6::RequestReJITWithInliners(COR_PRF_REJIT_BLOCK_INLINING, ...)`，无 Info6 或未要求时回退 `ICorProfilerInfo4::RequestReJIT`；返回 `CORPROF_E_NOT_AVAILABLE` 等失败时记 `rejit.failed` 并保留原 IL。

```cpp
// CLR方法体替换.cpp 第 8/12 段：ICorProfilerFunctionControl 替换与已 JIT 方法 ReJIT 请求
// applyReJitBody：ReJIT 路径的替换核心；用 ICorProfilerFunctionControl::SetILFunctionBody 提交新 IL。
// 输入：moduleId/token 为目标方法，control 来自 GetReJITParameters 回调；返回 false 时原 IL 仍生效。
bool applyReJitBody(ModuleID moduleId, mdToken token, ICorProfilerFunctionControl* control,
                    int& rcOut, std::string& errOut) {
    rcOut = 0;
    errOut.clear();
    if (!control) {
        rcOut = 2;
        errOut = "E_INTERNAL: null ICorProfilerFunctionControl";
        emitLog(LogLevel::Warn, "il.replace_failed", rcOut, "ReJIT control missing; original IL kept", errOut);
        return false;
    }
    IlBodyView oldView;
    BackupEntry* backup = nullptr;
    // 1) 备份当前生效 IL；GetILFunctionBody 失败时保持原 IL 不动
    if (!captureBackup(moduleId, token, "rejit", oldView, backup, rcOut, errOut)) return false;
    // 2) 构造新 IL 与方法头（force_fat 可强制 FAT 头对照）
    std::vector<uint8_t> newIl;
    std::string berr;
    if (!buildReplacementIl(g_state.cfg.replacement_value, g_state.cfg.force_fat, newIl, berr)) {
        rcOut = 3;
        errOut = berr;
        emitLog(LogLevel::Warn, "il.replace_failed", rcOut, "ReJIT replacement IL build failed; original IL kept", errOut);
        return false;
    }
    // 3) 仍用 CLR 指定分配器分配方法体，避免控制接口读取期间内存失效
    IMalloc* alloc = nullptr;
    HRESULT hr = g_state.info->GetILFunctionBodyAllocator(moduleId, &alloc);
    if (FAILED(hr) || !alloc) {
        rcOut = 2;
        errOut = "E_INTERNAL: GetILFunctionBodyAllocator hr=" + hrHex(hr) + " (original IL kept)";
        emitLog(LogLevel::Warn, "il.replace_failed", rcOut, "ReJIT allocator unavailable; original IL kept", errOut);
        return false;
    }
    void* pNew = alloc->Alloc(newIl.size());
    if (!pNew) {
        alloc->Release();
        rcOut = 2;
        errOut = "E_INTERNAL: out of memory for ReJIT IL body (original IL kept)";
        emitLog(LogLevel::Warn, "il.replace_failed", rcOut, "ReJIT allocation failed; original IL kept", errOut);
        return false;
    }
    memcpy(pNew, newIl.data(), newIl.size());
    // 4) 通过控制接口提交：仅作用于本次重编译，不修改磁盘程序集；失败释放新块并保留原 IL
    hr = control->SetILFunctionBody((LPCBYTE)pNew);
    if (FAILED(hr)) {
        alloc->Free(pNew);
        alloc->Release();
        rcOut = 3;
        errOut = "E_VERIFY: ICorProfilerFunctionControl::SetILFunctionBody hr=" + hrHex(hr) + " (original IL kept)";
        emitLog(LogLevel::Warn, "il.replace_failed", rcOut, "ReJIT SetILFunctionBody rejected; original IL kept",
                errOut, (long long)newIl.size());
        return false;
    }
    alloc->Release();
    if (backup) {
        backup->replaced = true;
        backup->replaced_il = newIl;
    }
    emitLog(LogLevel::Info, "il.replaced", 0,
            std::string("ReJIT body replaced via ICorProfilerFunctionControl header=") +
                (((newIl[0] & 0x03) == 0x02) ? "tiny" : "fat"),
            "", (long long)newIl.size());
    return true;
}

// requestReJitForTarget：枚举已 JIT 函数并匹配目标方法，向 CLR 请求重编译（不直接写 IL）。
// 输入：withInliners 表示优先使用 RequestReJITWithInliners 连同已内联副本一起重编译。
// 输出：成功提交请求写 rejit.requested；无已 JIT 目标方法写 rejit.none；被拒写 rejit.failed（原 IL 保留）。
bool requestReJitForTarget(bool withInliners, int& rcOut, std::string& errOut) {
    rcOut = 0;
    errOut.clear();
    // 1) 前置条件：必须有 ICorProfilerInfo4，且 Initialize 时已启用 COR_PRF_ENABLE_REJIT
    if (!g_state.info4) {
        rcOut = 3;
        errOut = "E_VERIFY: ICorProfilerInfo4 unavailable (ReJIT unsupported on this runtime)";
        emitLog(LogLevel::Warn, "rejit.failed", rcOut, "ReJIT interface unavailable; original IL kept", errOut);
        return false;
    }
    if (!g_state.rejit_enabled) {
        rcOut = 3;
        // 未在 SetEventMask2 中设 COR_PRF_ENABLE_REJIT 时，RequestReJIT 会返回 CORPROF_E_NOT_AVAILABLE
        errOut = "E_VERIFY: COR_PRF_ENABLE_REJIT not enabled (CORPROF_E_NOT_AVAILABLE; original IL kept)";
        emitLog(LogLevel::Warn, "rejit.failed", rcOut, "ReJIT disabled in event mask; original IL kept", errOut);
        return false;
    }
    // 2) 枚举已 JIT 函数：EnumJITedFunctions2 返回的 COR_PRF_FUNCTION 含 FunctionId 与 ReJitId
    ICorProfilerFunctionEnum* en = nullptr;
    HRESULT hr = g_state.info4->EnumJITedFunctions2(&en);
    if (FAILED(hr) || !en) {
        rcOut = 3;
        errOut = "E_VERIFY: EnumJITedFunctions2 hr=" + hrHex(hr);
        emitLog(LogLevel::Warn, "rejit.failed", rcOut, "EnumJITedFunctions2 failed; original IL kept", errOut);
        return false;
    }
    std::vector<FunctionID> seen;
    std::vector<ModuleID> mods;
    std::vector<mdMethodDef> toks;
    COR_PRF_FUNCTION one{};
    ULONG fetched = 0;
    // 逐项 Next(1)：只保留目标模块且元数据名匹配目标的函数，并按 FunctionId 去重
    while (en->Next(1, &one, &fetched) == S_OK && fetched == 1) {
        ClassID cid = 0;
        ModuleID mid = 0;
        mdToken tok = 0;
        if (FAILED(g_state.info->GetFunctionInfo(one.FunctionId, &cid, &mid, &tok))) continue;
        if (g_state.target_module == 0 || mid != g_state.target_module) continue;
        if (!methodMatchesTarget(mid, tok)) continue;
        if (std::find(seen.begin(), seen.end(), one.FunctionId) != seen.end()) continue;
        seen.push_back(one.FunctionId);
        mods.push_back(mid);
        toks.push_back((mdMethodDef)tok);
    }
    en->Release();
    // 3) 没有已 JIT 目标方法属于正常情况（首次调用会在 JITCompilationStarted 处理），不按失败计
    if (seen.empty()) {
        emitLog(LogLevel::Info, "rejit.none", 0, "no already-JIT target method found");
        return true;
    }
    // 4) 提交重编译请求：Info6 可用且要求含内联副本时用 RequestReJITWithInliners，否则回退 RequestReJIT
    if (withInliners && g_state.info6) {
        hr = g_state.info6->RequestReJITWithInliners(COR_PRF_REJIT_BLOCK_INLINING, (ULONG)mods.size(),
                                                     mods.data(), toks.data());
    } else {
        hr = g_state.info4->RequestReJIT((ULONG)mods.size(), mods.data(), toks.data());
    }
    if (FAILED(hr)) {
        rcOut = 3;
        // 区分 CORPROF_E_NOT_AVAILABLE 与其他拒绝原因；任何失败都不改写 IL，原方法保持原行为
        errOut = "E_VERIFY: RequestReJIT* hr=" + hrHex(hr);
        if (hr == CORPROF_E_NOT_AVAILABLE) errOut += " (CORPROF_E_NOT_AVAILABLE: COR_PRF_ENABLE_REJIT missing)";
        errOut += " (original IL kept)";
        emitLog(LogLevel::Warn, "rejit.failed", rcOut, "RequestReJIT rejected; target methods keep original IL", errOut);
        return false;
    }
    emitLog(LogLevel::Info, "rejit.requested", 0,
            std::string("recompilation requested count=") + std::to_string(seen.size()) +
                ((withInliners && g_state.info6) ? " with_inliners=1" : " with_inliners=0"));
    return true;
}
```
条件：`requestReJitForTarget` 仅在 `ModuleLoadFinished` 命中目标程序集且 `rejit_existing=true` 时调用；`applyReJitBody` 仅在 `GetReJITParameters` 命中目标方法时调用；需 `COR_PRF_ENABLE_REJIT` 已生效才能进入 ReJIT 回调。
检测/噪声：`rejit.requested`/`rejit.failed` 日志；CLR ETW `JIT` 关键字下可见 ReJIT 相关事件与新的 `MethodILToNativeMap`，目标方法本地代码与磁盘 IL 不一致但不写文件。

### 9. ICorProfilerCallback4 桩基类

本段定义 `ProfilerCallbackBase`：实现 `IUnknown` 三个方法（`QueryInterface` 接受 `IUnknown`/`ICorProfilerCallback`–`4`，`AddRef`/`Release` 使用 `g_state.ref_count`）以及 `ICorProfilerCallback`、`ICorProfilerCallback2`、`ICorProfilerCallback3`、`ICorProfilerCallback4` 的全部方法。未使用的回调统一用 `PROF_STUB` 返回 `S_OK`，方法签名与 `corprof.h` 保持一致；第 10、11 段的 `MethodReplaceProfiler` 只覆写 `Initialize`、`Shutdown`、`ModuleLoadFinished`、`JITCompilationStarted`、`ReJITCompilationStarted`、`GetReJITParameters`、`ReJITCompilationFinished`、`ReJITError`。桩基类不访问文件、不记日志。

```cpp
// CLR方法体替换.cpp 第 9/12 段：ICorProfilerCallback4 桩基类
// PROF_STUB：为未监听的回调生成空实现；展开为 HRESULT STDMETHODCALLTYPE 方法名(参数) override { return S_OK; }
#define PROF_STUB(...) HRESULT STDMETHODCALLTYPE __VA_ARGS__ override { return S_OK; }

// ProfilerCallbackBase：ICorProfilerCallback4 的完整桩实现；保证 vtable 方法顺序与 corprof.h 一致。
class ProfilerCallbackBase : public ICorProfilerCallback4 {
public:
    ~ProfilerCallbackBase() override = default;

    // QueryInterface：只暴露回调族接口；返回前 AddRef，避免调用方在并发释放时拿到悬空指针。
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (IsEqualIID(riid, __uuidof(IUnknown)) || IsEqualIID(riid, __uuidof(ICorProfilerCallback)) ||
            IsEqualIID(riid, __uuidof(ICorProfilerCallback2)) || IsEqualIID(riid, __uuidof(ICorProfilerCallback3)) ||
            IsEqualIID(riid, __uuidof(ICorProfilerCallback4))) {
            *ppv = static_cast<ICorProfilerCallback4*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    // AddRef/Release：使用 g_state.ref_count 计数；DllCanUnloadNow 依据该计数判断能否卸载。
    ULONG STDMETHODCALLTYPE AddRef() override { return (ULONG)InterlockedIncrement(&g_state.ref_count); }
    ULONG STDMETHODCALLTYPE Release() override {
        LONG r = InterlockedDecrement(&g_state.ref_count);
        // 引用归零时释放对象本身；CLR 在 Shutdown 之后才会释放回调对象
        if (r == 0) delete this;
        return (ULONG)r;
    }

    // ICorProfilerCallback（v1）：以下为未使用的回调桩，参数名省略以保持每行一个方法。
    PROF_STUB(Initialize(IUnknown* pICorProfilerInfoUnk))
    PROF_STUB(Shutdown())
    PROF_STUB(AppDomainCreationStarted(AppDomainID appDomainId))
    PROF_STUB(AppDomainCreationFinished(AppDomainID appDomainId, HRESULT hrStatus))
    PROF_STUB(AppDomainShutdownStarted(AppDomainID appDomainId))
    PROF_STUB(AppDomainShutdownFinished(AppDomainID appDomainId, HRESULT hrStatus))
    PROF_STUB(AssemblyLoadStarted(AssemblyID assemblyId))
    PROF_STUB(AssemblyLoadFinished(AssemblyID assemblyId, HRESULT hrStatus))
    PROF_STUB(AssemblyUnloadStarted(AssemblyID assemblyId))
    PROF_STUB(AssemblyUnloadFinished(AssemblyID assemblyId, HRESULT hrStatus))
    PROF_STUB(ModuleLoadStarted(ModuleID moduleId))
    PROF_STUB(ModuleLoadFinished(ModuleID moduleId, HRESULT hrStatus))
    PROF_STUB(ModuleUnloadStarted(ModuleID moduleId))
    PROF_STUB(ModuleUnloadFinished(ModuleID moduleId, HRESULT hrStatus))
    PROF_STUB(ModuleAttachedToAssembly(ModuleID moduleId, AssemblyID assemblyId))
    PROF_STUB(ClassLoadStarted(ClassID classId))
    PROF_STUB(ClassLoadFinished(ClassID classId, HRESULT hrStatus))
    PROF_STUB(ClassUnloadStarted(ClassID classId))
    PROF_STUB(ClassUnloadFinished(ClassID classId, HRESULT hrStatus))
    PROF_STUB(FunctionUnloadStarted(FunctionID functionId))
    PROF_STUB(JITCompilationStarted(FunctionID functionId, BOOL fIsSafeToBlock))
    PROF_STUB(JITCompilationFinished(FunctionID functionId, HRESULT hrStatus, BOOL fIsSafeToBlock))
    PROF_STUB(JITCachedFunctionSearchStarted(FunctionID functionId, BOOL* pbUseCachedFunction))
    PROF_STUB(JITCachedFunctionSearchFinished(FunctionID functionId, COR_PRF_JIT_CACHE result))
    PROF_STUB(JITFunctionPledged(FunctionID functionId, ClassID classId, mdMethodDef methodId))
    PROF_STUB(JITInlining(FunctionID callerId, FunctionID calleeId, BOOL* pfShouldInline))
    PROF_STUB(ThreadCreated(ThreadID threadId))
    PROF_STUB(ThreadAssignedToOSThread(ThreadID managedThreadId, DWORD osThreadId))
    PROF_STUB(ThreadDestroyed(ThreadID threadId))
    PROF_STUB(RemotingClientInvocationStarted())
    PROF_STUB(RemotingClientSendingMessage(GUID* pCookie, BOOL fIsAsync))
    PROF_STUB(RemotingClientReceivingReply(GUID* pCookie, BOOL fIsAsync))
    PROF_STUB(RemotingClientInvocationFinished())
    PROF_STUB(RemotingServerReceivingMessage(GUID* pCookie, BOOL fIsAsync))
    PROF_STUB(RemotingServerInvocationStarted())
    PROF_STUB(RemotingServerInvocationReturned())
    PROF_STUB(RemotingServerSendingReply(GUID* pCookie, BOOL fIsAsync))
    PROF_STUB(UnmanagedToManagedTransition(FunctionID functionId, COR_PRF_TRANSITION_REASON reason))
    PROF_STUB(ManagedToUnmanagedTransition(FunctionID functionId, COR_PRF_TRANSITION_REASON reason))
    PROF_STUB(RuntimeSuspendStarted(COR_PRF_SUSPEND_REASON suspendReason))
    PROF_STUB(RuntimeSuspendFinished())
    PROF_STUB(RuntimeSuspendAborted())
    PROF_STUB(RuntimeResumeStarted())
    PROF_STUB(RuntimeResumeFinished())
    PROF_STUB(RuntimeThreadSuspended(ThreadID threadId))
    PROF_STUB(RuntimeThreadResumed(ThreadID threadId))
    PROF_STUB(MovedReferences(ULONG cMovedObjectIDRanges, ObjectID oldObjectIDRangeStart[], ObjectID newObjectIDRangeStart[], ULONG cObjectIDRangeLength[]))
    PROF_STUB(ObjectAllocated(ObjectID objectId, ClassID classId))
    PROF_STUB(ObjectsAllocatedByClass(ULONG cClassCount, ClassID classIds[], ULONG cObjects[]))
    PROF_STUB(ObjectReferences(ObjectID objectId, ClassID classId, ULONG cObjectRefs, ObjectID objectRefIds[]))
    PROF_STUB(RootReferences(ULONG cRootRefs, ObjectID rootRefIds[]))
    PROF_STUB(ExceptionThrown(ObjectID thrownObjectId))
    PROF_STUB(ExceptionSearchFunctionEnter(FunctionID functionId))
    PROF_STUB(ExceptionSearchFunctionLeave())
    PROF_STUB(ExceptionSearchFilterEnter(FunctionID functionId))
    PROF_STUB(ExceptionSearchFilterLeave())
    PROF_STUB(ExceptionSearchCatcherFound(FunctionID functionId))
    PROF_STUB(ExceptionOSHandlerEnter(UINT_PTR __unused))
    PROF_STUB(ExceptionOSHandlerLeave(UINT_PTR __unused))
    PROF_STUB(ExceptionUnwindFunctionEnter(FunctionID functionId))
    PROF_STUB(ExceptionUnwindFunctionLeave())
    PROF_STUB(ExceptionUnwindFinallyEnter(FunctionID functionId))
    PROF_STUB(ExceptionUnwindFinallyLeave())
    PROF_STUB(ExceptionCatcherEnter(FunctionID functionId, ObjectID objectId))
    PROF_STUB(ExceptionCatcherLeave())
    PROF_STUB(COMClassicVTableCreated(ClassID wrappedClassId, REFGUID implementedIID, void* pVTable, ULONG cSlots))
    PROF_STUB(COMClassicVTableDestroyed(ClassID wrappedClassId, REFGUID implementedIID, void* pVTable))
    PROF_STUB(ExceptionCLRCatcherFound())
    PROF_STUB(ExceptionCLRCatcherExecute())
    // ICorProfilerCallback2：线程名与 GC/句柄事件桩。
    PROF_STUB(ThreadNameChanged(ThreadID threadId, ULONG cchName, WCHAR name[]))
    PROF_STUB(GarbageCollectionStarted(int cGenerations, BOOL generationCollected[], COR_PRF_GC_REASON reason))
    PROF_STUB(SurvivingReferences(ULONG cSurvivingObjectIDRanges, ObjectID objectIDRangeStart[], ULONG cObjectIDRangeLength[]))
    PROF_STUB(GarbageCollectionFinished())
    PROF_STUB(FinalizeableObjectQueued(DWORD finalizerFlags, ObjectID objectID))
    PROF_STUB(RootReferences2(ULONG cRootRefs, ObjectID rootRefIds[], COR_PRF_GC_ROOT_KIND rootKinds[], COR_PRF_GC_ROOT_FLAGS rootFlags[], UINT_PTR rootIds[]))
    PROF_STUB(HandleCreated(GCHandleID handleId, ObjectID initialObjectId))
    PROF_STUB(HandleDestroyed(GCHandleID handleId))
    // ICorProfilerCallback3：附加与分离事件桩（本卡不实现 attach）。
    PROF_STUB(InitializeForAttach(IUnknown* pCorProfilerInfoUnk, void* pvClientData, UINT cbClientData))
    PROF_STUB(ProfilerAttachComplete())
    PROF_STUB(ProfilerDetachSucceeded())
    // ICorProfilerCallback4：ReJIT 相关回调由 MethodReplaceProfiler 覆写。
    PROF_STUB(ReJITCompilationStarted(FunctionID functionId, ReJITID rejitId, BOOL fIsSafeToBlock))
    PROF_STUB(GetReJITParameters(ModuleID moduleId, mdMethodDef methodId, ICorProfilerFunctionControl* pFunctionControl))
    PROF_STUB(ReJITCompilationFinished(FunctionID functionId, ReJITID rejitId, HRESULT hrStatus, BOOL fIsSafeToBlock))
    PROF_STUB(ReJITError(ModuleID moduleId, mdMethodDef methodId, FunctionID functionId, HRESULT hrStatus))
};

#undef PROF_STUB
```
条件：由 `DllGetClassObject` 创建实例时构造；CLR 在卸载 profiler 时调用 `Release`，须保证引用计数正确。
检测/噪声：无独立行为，随主流程（第 10–12 段）触发；未监听事件不产生日志。

### 10. 回调实现：初始化、关闭与模块加载

本段定义 `MethodReplaceProfiler` 并实现 `Initialize`、`Shutdown`、`ModuleLoadFinished`。`Initialize` 先合并配置（失败记 `fatal` 并返回 `E_FAIL` 让 CLR 停用本 profiler），再保存 `ICorProfilerInfo` 并 `QueryInterface` 取 `Info4`/`Info5`/`Info6`；事件掩码先尝试含 `COR_PRF_ENABLE_REJIT` 的 `SetEventMask2`（无 Info5 回退 `SetEventMask`），被拒时去掉该位重试并记 `profiler.init_degraded`，两次都失败返回 `E_FAIL`。`Shutdown` 清空备份并释放接口指针。`ModuleLoadFinished` 在模块文件名命中 `<TARGET_ASSEMBLY>` 后登记 `target_module`、写 `module.loaded`，再按 `rejit_existing` 调用 `requestReJitForTarget`（无已 JIT 目标方法时写 `rejit.none`）。

```cpp
// CLR方法体替换.cpp 第 10/12 段：回调实现——初始化、关闭与模块加载
// MethodReplaceProfiler：覆写配置、初始化、模块加载与 JIT/ReJIT 回调；其余方法继承桩基类。
class MethodReplaceProfiler final : public ProfilerCallbackBase {
public:
    // QueryInterface/AddRef/Release 继承自 ProfilerCallbackBase；只覆写需要观察与改写的回调。
    HRESULT STDMETHODCALLTYPE Initialize(IUnknown* pICorProfilerInfoUnk) override;
    HRESULT STDMETHODCALLTYPE Shutdown() override;
    HRESULT STDMETHODCALLTYPE ModuleLoadFinished(ModuleID moduleId, HRESULT hrStatus) override;
    HRESULT STDMETHODCALLTYPE JITCompilationStarted(FunctionID functionId, BOOL fIsSafeToBlock) override;
    HRESULT STDMETHODCALLTYPE ReJITCompilationStarted(FunctionID functionId, ReJITID rejitId, BOOL fIsSafeToBlock) override;
    HRESULT STDMETHODCALLTYPE GetReJITParameters(ModuleID moduleId, mdMethodDef methodId,
                                                 ICorProfilerFunctionControl* pFunctionControl) override;
    HRESULT STDMETHODCALLTYPE ReJITCompilationFinished(FunctionID functionId, ReJITID rejitId,
                                                       HRESULT hrStatus, BOOL fIsSafeToBlock) override;
    HRESULT STDMETHODCALLTYPE ReJITError(ModuleID moduleId, mdMethodDef methodId, FunctionID functionId,
                                         HRESULT hrStatus) override;
};

// Initialize：合并配置、保存 profiler 接口、设置事件掩码；返回 E_FAIL 时 CLR 忽略本 profiler。
// 失败分支：配置拒绝（rc 1/3/4）、ICorProfilerInfo 缺失或 SetEventMask* 两次都失败（rc 2）。
HRESULT STDMETHODCALLTYPE MethodReplaceProfiler::Initialize(IUnknown* pICorProfilerInfoUnk) {
    // 重复初始化直接成功返回，避免覆盖已有状态
    if (g_state.initialized) return S_OK;
    // 1) 先合并配置：此时 g_state.cfg 为默认 INFO 级别，配置错误用 fatal 输出并停用 profiler
    int rc = 0;
    std::string shortCode, detail;
    if (!loadConfig(rc, shortCode, detail)) {
        emitLog(LogLevel::Error, "fatal", rc, "config rejected; profiler disabled", shortCode + ": " + detail);
        return E_FAIL;
    }
    if (!pICorProfilerInfoUnk) {
        emitLog(LogLevel::Error, "fatal", 1, "null IUnknown passed to Initialize");
        return E_FAIL;
    }
    // 2) 保存基础接口，并尝试 QI 取 Info4/Info5/Info6；QI 失败为 nullptr，后续按能力降级
    HRESULT hr = pICorProfilerInfoUnk->QueryInterface(__uuidof(ICorProfilerInfo), (void**)&g_state.info);
    if (FAILED(hr) || !g_state.info) {
        emitLog(LogLevel::Error, "fatal", 2, "ICorProfilerInfo unavailable", "E_INTERNAL: QueryInterface ICorProfilerInfo hr=" + hrHex(hr));
        return E_FAIL;
    }
    g_state.info->QueryInterface(__uuidof(ICorProfilerInfo4), (void**)&g_state.info4);
    g_state.info->QueryInterface(__uuidof(ICorProfilerInfo5), (void**)&g_state.info5);
    g_state.info->QueryInterface(__uuidof(ICorProfilerInfo6), (void**)&g_state.info6);
    // 3) 设置事件掩码：JIT 编译 + 模块加载；尝试加 COR_PRF_ENABLE_REJIT，被拒则降级重试
    DWORD baseMask = COR_PRF_MONITOR_JIT_COMPILATION | COR_PRF_MONITOR_MODULE_LOADS;
    bool rejit = false;
    bool maskOk = false;
    if (g_state.info5) {
        if (SUCCEEDED(g_state.info5->SetEventMask2(baseMask | COR_PRF_ENABLE_REJIT, 0))) {
            maskOk = true;
            rejit = true;
        } else if (SUCCEEDED(g_state.info5->SetEventMask2(baseMask, 0))) {
            maskOk = true;  // 运行时拒绝 ReJIT 位：仅保留 JIT 首次替换能力
        }
    } else {
        if (SUCCEEDED(g_state.info->SetEventMask(baseMask | COR_PRF_ENABLE_REJIT))) {
            maskOk = true;
            rejit = true;
        } else if (SUCCEEDED(g_state.info->SetEventMask(baseMask))) {
            maskOk = true;
        }
    }
    if (!maskOk) {
        emitLog(LogLevel::Error, "fatal", 2, "SetEventMask failed; profiler disabled", "E_INTERNAL: SetEventMask* rejected");
        return E_FAIL;
    }
    // 4) 记录状态并输出初始化结果；rejit=false 时提示 CORPROF_E_NOT_AVAILABLE 分支
    g_state.monitoring_jit = true;
    g_state.rejit_enabled = rejit;
    g_state.initialized = true;
    emitLog(LogLevel::Info, "profiler.init", 0,
            std::string("CLR profiler attached: monitor_jit=1 rejit=") + (rejit ? "1" : "0") +
                " target_assembly=" + g_state.cfg.target_assembly + " target_method=" + g_state.cfg.target_method);
    if (!rejit) {
        emitLog(LogLevel::Warn, "profiler.init_degraded", 0,
                "COR_PRF_ENABLE_REJIT rejected; running JIT-only replacement (RequestReJIT would return CORPROF_E_NOT_AVAILABLE)");
    }
    return S_OK;
}

// Shutdown：CLR 卸载 profiler 时调用；清空内存备份并释放 Info6/5/4/1 引用，不写磁盘。
HRESULT STDMETHODCALLTYPE MethodReplaceProfiler::Shutdown() {
    // 备份表只存于内存：进程退出即消失，无需也不执行磁盘还原
    emitLog(LogLevel::Info, "shutdown", 0,
            "profiler shutdown: in-memory backups cleared=" +
                std::string(g_state.backups.empty() ? "0" : std::to_string(g_state.backups.size())));
    g_state.backups.clear();
    // 按获取顺序逆序释放，避免释放 Info1 后高版本接口悬空
    if (g_state.info6) { g_state.info6->Release(); g_state.info6 = nullptr; }
    if (g_state.info5) { g_state.info5->Release(); g_state.info5 = nullptr; }
    if (g_state.info4) { g_state.info4->Release(); g_state.info4 = nullptr; }
    if (g_state.info) { g_state.info->Release(); g_state.info = nullptr; }
    g_state.initialized = false;
    g_state.monitoring_jit = false;
    g_state.rejit_enabled = false;
    return S_OK;
}

// ModuleLoadFinished：登记目标程序集模块，按需对已 JIT 目标方法请求 ReJIT；异常被捕获记 fatal。
HRESULT STDMETHODCALLTYPE MethodReplaceProfiler::ModuleLoadFinished(ModuleID moduleId, HRESULT hrStatus) {
    if (FAILED(hrStatus) || !g_state.initialized) return S_OK;
    try {
        // 1) 只处理文件名（去 .dll）匹配 <TARGET_ASSEMBLY> 的模块；不匹配静默返回
        std::string path;
        if (!moduleMatchesTarget(moduleId, path)) return S_OK;
        g_state.target_module = moduleId;
        g_state.target_module_path = path;
        emitLog(LogLevel::Info, "module.loaded", 0, "target assembly loaded: " + moduleStem(path));
        // 2) 已 JIT 方法无法再进首次 JITCompilationStarted，经 EnumJITedFunctions2 匹配后 RequestReJIT*
        if (g_state.cfg.rejit_existing) {
            int rc = 0;
            std::string err;
            requestReJitForTarget(true, rc, err);  // 无已 JIT 目标方法写 rejit.none，不算失败
        }
    } catch (...) {
        // profiler 回调内异常不能逃出到 CLR；统一记 fatal，保留状态
        emitLog(LogLevel::Error, "fatal", 2, "unexpected exception in ModuleLoadFinished");
    }
    return S_OK;
}
```
条件：`Initialize` 由 CLR 在目标进程启动阶段调用一次；`ModuleLoadFinished` 在模块加载完成时调用；配置非法时 `Initialize` 返回 `E_FAIL`，其余回调不再被调用。
检测/噪声：`profiler.init`/`module.loaded`/`rejit.*` 日志；Sysmon 7 或 ETW 模块加载可见 profiler DLL 映像；目标进程环境块含 `CORECLR_ENABLE_PROFILING`/`CORECLR_PROFILER`/`CORECLR_PROFILER_PATH`（或 `COR_*`）。

### 11. 回调实现：JITCompilationStarted 与 ReJIT 回调

本段实现五个编译回调。`JITCompilationStarted` 经 `GetFunctionInfo` 取 `ModuleID`/`mdToken`，只对已登记目标模块且元数据名匹配目标方法的函数调用 `replaceMethodBody`；`ReJITCompilationStarted` 只做命中确认与日志（不在此处改 IL）；`GetReJITParameters` 在命中后先调用 `ICorProfilerFunctionControl::SetCodegenFlags(COR_PRF_REJIT_BLOCK_INLINING)`，再经 `applyReJitBody` 提交新 IL，设标志失败则不替换并保留原 IL；`ReJITCompilationFinished` 按 `hrStatus` 记成功或失败；`ReJITError` 仅记录目标模块的重编译错误。所有回调捕获 C++ 异常并记 `fatal`，绝不向 CLR 抛出。

```cpp
// CLR方法体替换.cpp 第 11/12 段：回调实现——JITCompilationStarted 与 ReJIT 回调
// JITCompilationStarted：首次 JIT 时匹配目标方法并调用 replaceMethodBody；失败保留原 IL 并返回 S_OK。
HRESULT STDMETHODCALLTYPE MethodReplaceProfiler::JITCompilationStarted(FunctionID functionId, BOOL fIsSafeToBlock) {
    // 未初始化或事件掩码未生效时直接放行；fIsSafeToBlock 仅提示可阻塞性，本实现不做阻塞等待
    if (!g_state.initialized || !g_state.monitoring_jit) return S_OK;
    (void)fIsSafeToBlock;
    try {
        ClassID cid = 0;
        ModuleID mid = 0;
        mdToken tok = 0;
        // 1) GetFunctionInfo 取 ModuleID 与 mdToken；失败不阻断 CLR 正常编译
        HRESULT hr = g_state.info->GetFunctionInfo(functionId, &cid, &mid, &tok);
        if (FAILED(hr)) return S_OK;
        // 2) 只处理 ModuleLoadFinished 已登记的目标模块，其余模块快速跳过
        if (g_state.target_module == 0 || mid != g_state.target_module) return S_OK;
        // 3) 元数据名与 <TARGET_METHOD> 精确匹配；不匹配保持原始 IL 编译
        if (!methodMatchesTarget(mid, tok)) return S_OK;
        emitLog(LogLevel::Info, "method.match", 0, "target method reached JITCompilationStarted");
        // 4) 备份并替换：内部写 il.backup/il.replaced 或 il.replace_failed，失败不改原方法体
        int rc = 0;
        std::string err;
        replaceMethodBody(mid, tok, "jit", rc, err);
    } catch (...) {
        // 回调内异常不得传播到 CLR；记录 fatal 后继续返回 S_OK
        emitLog(LogLevel::Error, "fatal", 2, "unexpected exception in JITCompilationStarted");
    }
    return S_OK;
}

// ReJITCompilationStarted：重编译开始通知；确认目标方法后记日志，IL 在 GetReJITParameters 中提交。
HRESULT STDMETHODCALLTYPE MethodReplaceProfiler::ReJITCompilationStarted(FunctionID functionId, ReJITID rejitId,
                                                                        BOOL fIsSafeToBlock) {
    // 未启 ReJIT 或未初始化时不应进入本回调，直接返回
    if (!g_state.initialized || !g_state.rejit_enabled) return S_OK;
    (void)rejitId;
    (void)fIsSafeToBlock;
    try {
        ClassID cid = 0;
        ModuleID mid = 0;
        mdToken tok = 0;
        // 1) 定位函数所属模块与 token；非目标模块/方法直接忽略
        if (FAILED(g_state.info->GetFunctionInfo(functionId, &cid, &mid, &tok))) return S_OK;
        if (g_state.target_module == 0 || mid != g_state.target_module) return S_OK;
        if (!methodMatchesTarget(mid, tok)) return S_OK;
        // 2) 仅提示 CLR 将重编译目标方法；实际 SetCodegenFlags 与 SetILFunctionBody 在 GetReJITParameters
        emitLog(LogLevel::Info, "rejit.started", 0,
                "ReJITCompilationStarted for target method; IL will be applied in GetReJITParameters");
    } catch (...) {
        emitLog(LogLevel::Error, "fatal", 2, "unexpected exception in ReJITCompilationStarted");
    }
    return S_OK;
}

// GetReJITParameters：CLR 调用的回调，传入 ICorProfilerFunctionControl；在此设代码生成标志并提交新 IL。
// 返回 S_OK 让 CLR 继续重编译；任何失败都不调用 SetILFunctionBody，原 IL 继续生效。
HRESULT STDMETHODCALLTYPE MethodReplaceProfiler::GetReJITParameters(ModuleID moduleId, mdMethodDef methodId,
                                                                    ICorProfilerFunctionControl* pFunctionControl) {
    if (!g_state.initialized || !pFunctionControl) return S_OK;
    try {
        // 1) 只处理目标模块且元数据名匹配的方法；其他重编译请求保持原样
        if (g_state.target_module == 0 || moduleId != g_state.target_module) return S_OK;
        if (!methodMatchesTarget(moduleId, methodId)) return S_OK;
        // 2) 设置代码生成标志：阻止本次重编译把目标方法内联进调用方，便于后续再次重编译
        HRESULT hr = pFunctionControl->SetCodegenFlags(COR_PRF_REJIT_BLOCK_INLINING);
        if (FAILED(hr)) {
            emitLog(LogLevel::Warn, "rejit.failed", 3, "SetCodegenFlags rejected; original IL kept",
                    "E_VERIFY: ICorProfilerFunctionControl::SetCodegenFlags hr=" + hrHex(hr));
            return S_OK;
        }
        emitLog(LogLevel::Info, "rejit.params", 0, "codegen flags set: COR_PRF_REJIT_BLOCK_INLINING");
        // 3) 用控制接口提交新 IL：备份原 IL → 分配新块 → SetILFunctionBody；失败时原 IL 仍生效
        int rc = 0;
        std::string err;
        applyReJitBody(moduleId, methodId, pFunctionControl, rc, err);
    } catch (...) {
        emitLog(LogLevel::Error, "fatal", 2, "unexpected exception in GetReJITParameters");
    }
    return S_OK;
}

// ReJITCompilationFinished：重编译结束通知；hrStatus 失败时记 rc=3 并说明原 IL 仍生效。
HRESULT STDMETHODCALLTYPE MethodReplaceProfiler::ReJITCompilationFinished(FunctionID functionId, ReJITID rejitId,
                                                                          HRESULT hrStatus, BOOL fIsSafeToBlock) {
    if (!g_state.initialized) return S_OK;
    (void)functionId;
    (void)rejitId;
    (void)fIsSafeToBlock;
    // SUCCEEDED 记 rc=0；失败归校验失败类（rc=3），err 只记短码与阶段名
    bool ok = SUCCEEDED(hrStatus);
    if (ok) {
        emitLog(LogLevel::Info, "rejit.finished", 0, "ReJIT compilation finished");
    } else {
        emitLog(LogLevel::Warn, "rejit.finished", 3, "ReJIT compilation failed; original IL remains in effect",
                "E_VERIFY: ReJITCompilationFinished hr=" + hrHex(hrStatus));
    }
    return S_OK;
}

// ReJITError：CLR 报告重编译错误；仅记录目标模块相关错误，便于与日志里的 rejit.requested 对照。
HRESULT STDMETHODCALLTYPE MethodReplaceProfiler::ReJITError(ModuleID moduleId, mdMethodDef methodId,
                                                            FunctionID functionId, HRESULT hrStatus) {
    if (!g_state.initialized) return S_OK;
    (void)methodId;
    (void)functionId;
    // 非目标模块的错误不属于本卡范围，直接忽略以免日志噪声
    if (g_state.target_module != 0 && moduleId != g_state.target_module) return S_OK;
    emitLog(LogLevel::Warn, "rejit.error", 3, "ReJITError reported for target module; original IL kept",
            "E_VERIFY: ReJITError hr=" + hrHex(hrStatus));
    return S_OK;
}
```
条件：仅在 CLR 启用 `COR_PRF_MONITOR_JIT_COMPILATION`/`COR_PRF_ENABLE_REJIT` 后由运行时调用；回调内只调用元数据、IL 与日志接口，不做网络、文件与阻塞等待。
检测/噪声：`method.match`/`rejit.started`/`rejit.params`/`rejit.finished`/`rejit.error` 日志；被替换方法的本地代码在内存中与磁盘 IL 不一致，CLR 方法表与反汇编可对照；无磁盘改写。

### 12. COM 类工厂、DLL 导出与 DllMain

本段实现 `ClrReplaceClassFactory`（`IClassFactory`，创建 `MethodReplaceProfiler` 并实现 `LockServer`）、`currentClsid`（优先 `CSKF_PROFILER_GUID`，否则编译期默认 GUID）以及四个标准导出：`DllGetClassObject`、`DllCanUnloadNow`、`DllRegisterServer`、`DllUnregisterServer`。CLR 通过环境变量指定的 CLSID 调用 `DllGetClassObject`，比对不上返回 `CLASS_E_CLASSNOTAVAILABLE`；`DllCanUnloadNow` 仅在回调对象、类工厂与锁计数均为 0 且未初始化时返回 `S_OK`。`DllRegisterServer`/`DllUnregisterServer` 保留为无操作导出，不写注册表（CLR profiling 不依赖 COM 注册），`DllMain` 只调用 `DisableThreadLibraryCalls`。

```cpp
// CLR方法体替换.cpp 第 12/12 段：COM 类工厂、DLL 导出与 DllMain
// ClrReplaceClassFactory：IClassFactory 实现；仅负责创建 MethodReplaceProfiler 与 LockServer 计数。
class ClrReplaceClassFactory final : public IClassFactory {
public:
    // QueryInterface：只暴露 IUnknown 与 IClassFactory；返回前 AddRef 并由调用方 Release 抵消
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (IsEqualIID(riid, __uuidof(IUnknown)) || IsEqualIID(riid, __uuidof(IClassFactory))) {
            *ppv = static_cast<IClassFactory*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    // AddRef/Release：工厂对象引用计数独立于 profiler 回调对象，供 DllCanUnloadNow 判断
    ULONG STDMETHODCALLTYPE AddRef() override { return (ULONG)InterlockedIncrement(&g_state.factory_ref); }
    ULONG STDMETHODCALLTYPE Release() override {
        LONG r = InterlockedDecrement(&g_state.factory_ref);
        // 引用归零时释放工厂；工厂在 DllGetClassObject 返回后通常由 CLR 立即释放
        if (r == 0) delete this;
        return (ULONG)r;
    }
    // CreateInstance：创建回调对象并按 riid 取出 ICorProfilerCallback4 族接口；拒绝聚合
    HRESULT STDMETHODCALLTYPE CreateInstance(IUnknown* pUnkOuter, REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        // CLR 以非聚合方式创建 profiler，聚合请求按 COM 规则拒绝
        if (pUnkOuter) return CLASS_E_NOAGGREGATION;
        // 允许 IUnknown 与回调族接口；CLR 使用 ICorProfilerCallback* 取对象
        if (!IsEqualIID(riid, __uuidof(IUnknown)) && !IsEqualIID(riid, __uuidof(ICorProfilerCallback)) &&
            !IsEqualIID(riid, __uuidof(ICorProfilerCallback2)) && !IsEqualIID(riid, __uuidof(ICorProfilerCallback3)) &&
            !IsEqualIID(riid, __uuidof(ICorProfilerCallback4))) {
            return E_NOINTERFACE;
        }
        // 分配回调对象：失败按 E_OUTOFMEMORY 返回，不记录日志避免加载锁内重入
        MethodReplaceProfiler* p = new (std::nothrow) MethodReplaceProfiler();
        if (!p) return E_OUTOFMEMORY;
        // 初始 AddRef 抵消临时引用：QueryInterface 成功后再 Release 一次，对象由调用方持有
        p->AddRef();
        HRESULT hr = p->QueryInterface(riid, ppv);
        p->Release();
        return hr;
    }
    // LockServer：CLR 短暂锁住服务器；计数非 0 时 DllCanUnloadNow 返回 S_FALSE
    HRESULT STDMETHODCALLTYPE LockServer(BOOL fLock) override {
        if (fLock) InterlockedIncrement(&g_state.lock_count);
        else InterlockedDecrement(&g_state.lock_count);
        return S_OK;
    }
};

// currentClsid：优先解析 CSKF_PROFILER_GUID 环境变量，失败或未设时回落编译期默认 GUID。
// 说明：DllGetClassObject 调用时配置尚未合并（Initialize 未执行），因此直接读取环境变量。
bool currentClsid(GUID& out) {
    const char* env = std::getenv("CSKF_PROFILER_GUID");
    if (env && *env && parseGUID(env, out)) return true;
    return parseGUID(CSKF_PROFILER_GUID_DEFAULT, out);
}

// DllGetClassObject：CLR 按 CORECLR_PROFILER/COR_PROFILER 中的 CLSID 调用；比对不上返回类不可用。
extern "C" __declspec(dllexport) HRESULT WINAPI DllGetClassObject(REFCLSID rclsid, REFIID riid, void** ppv) {
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    // 1) 校验 CLSID：仅接受配置或默认宏给出的测试 GUID
    GUID want{};
    if (!currentClsid(want) || !IsEqualCLSID(rclsid, want)) return CLASS_E_CLASSNOTAVAILABLE;
    if (!IsEqualIID(riid, __uuidof(IUnknown)) && !IsEqualIID(riid, __uuidof(IClassFactory))) return E_NOINTERFACE;
    // 2) 创建类工厂并返回请求接口；AddRef/Release 配对由 QueryInterface 自身完成
    ClrReplaceClassFactory* f = new (std::nothrow) ClrReplaceClassFactory();
    if (!f) return E_OUTOFMEMORY;
    f->AddRef();
    HRESULT hr = f->QueryInterface(riid, ppv);
    f->Release();
    return hr;
}

// DllCanUnloadNow：仅当回调对象、类工厂、服务器锁均归零且未处于初始化状态时允许卸载。
extern "C" __declspec(dllexport) HRESULT WINAPI DllCanUnloadNow() {
    bool idle = (g_state.ref_count == 0 && g_state.factory_ref == 0 && g_state.lock_count == 0 && !g_state.initialized);
    return idle ? S_OK : S_FALSE;
}

// DllRegisterServer：保留导出以满足工具检查；CLR profiler 由环境变量加载，不写注册表。
extern "C" __declspec(dllexport) HRESULT WINAPI DllRegisterServer() {
    return S_OK;
}

// DllUnregisterServer：对应无操作导出；未写注册表故无需清理。
extern "C" __declspec(dllexport) HRESULT WINAPI DllUnregisterServer() {
    return S_OK;
}

// DllMain：只在进程附加时关闭线程库通知；加载器锁内不记日志、不调用 CLR API。
BOOL WINAPI DllMain(HINSTANCE hinstDLL, DWORD fdwReason, LPVOID lpvReserved) {
    (void)lpvReserved;
    // DisableThreadLibraryCalls 减少不必要的线程附加通知；失败不影响加载
    if (fdwReason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(hinstDLL);
    }
    return TRUE;
}
```
条件：DLL 由目标进程启动时经 `CORECLR_PROFILER_PATH`/`COR_PROFILER_PATH` 加载（<PROFILER_DLL>）；只导出标准四个函数；不执行 DllRegisterServer 的注册表写入。
检测/噪声：Sysmon 7/ETW 映像加载记录 profiler DLL（`ImageLoaded`、签名状态）；进程环境块可见 `CORECLR_*`/`COR_*` 与 `CSKF_*` 变量；不产生文件与网络行为。

## 预期行为与失败分支

正常链路（自有测试程序集 `CskfLab.Target`、测试方法 `CskfLab.Target.Program::Compute`，启动环境设置 `CORECLR_ENABLE_PROFILING=1`、`CORECLR_PROFILER={GUID}`、`CORECLR_PROFILER_PATH=<PROFILER_DLL>`）：CLR 调 `DllGetClassObject` 创建回调对象并调 `Initialize`；`loadConfig` 输出 `config.loaded`，`SetEventMask2(COR_PRF_MONITOR_JIT_COMPILATION | COR_PRF_MONITOR_MODULE_LOADS | COR_PRF_ENABLE_REJIT, 0)` 成功并输出 `profiler.init`（`monitor_jit=1 rejit=1`）；目标程序集加载触发 `ModuleLoadFinished`，文件名去 `.dll` 匹配后登记 `target_module` 并输出 `module.loaded`，随后 `requestReJitForTarget` 枚举已 JIT 函数，尚无目标方法时输出 `rejit.none`；目标方法首次被调用进入 `JITCompilationStarted`，`GetFunctionInfo`/`GetMethodProps` 命中后输出 `method.match`，`GetILFunctionBody` 取原方法体并以 `il.backup` 记录长度与方法头形态，`buildReplacementIl` 生成 `ldc.i4.s 0x2A`（默认 `replacement_value=42` 时为 `0x1F 0x2A 0x2A`，tiny 头 `0x12`，共 4 字节）或 FAT 头版本，`GetILFunctionBodyAllocator` 分配后 `SetILFunctionBody` 提交并输出 `il.replaced`；此后该方法返回 `42`，而磁盘程序集 IL 保持原样。若启动后目标方法已处于已 JIT 状态（如预热或先于目标模块登记被编译），`requestReJitForTarget` 输出 `rejit.requested`，CLR 依次调 `ReJITCompilationStarted`、`GetReJITParameters`（设 `COR_PRF_REJIT_BLOCK_INLINING` 并 `SetILFunctionBody`）、重编译后再调 `JITCompilationStarted` 与 `ReJITCompilationFinished`；日志可见 `rejit.started`、`rejit.params`、`il.backup (rejit)`、`il.replaced`、`rejit.finished`。

| 情况 | 程序行为 | rc/短码 | 日志事件 |
| --- | --- | --- | --- |
| 正常首次 JIT 替换 | 备份原 IL，生成 tiny/FAT 头 + 常量返回 IL，`SetILFunctionBody` 成功；方法返回 `replacement_value` | 0 / `E_OK` | `config.loaded`、`profiler.init`、`module.loaded`、`rejit.none`、`method.match`、`il.backup`、`il.replaced` |
| `force_fat=true` 或替换 IL >63 字节 | 写 12 字节 FAT 头（`0x3003`、`MaxStack=1`、`CodeSize`、`LocalVarSigTok=0`），其余流程相同 | 0 / `E_OK` | `il.replaced` 的 `msg` 带 `header=fat` |
| 已 JIT 目标方法且 `rejit_existing=true` | `EnumJITedFunctions2` 命中后 `RequestReJITWithInliners`（Info6 可用）或 `RequestReJIT`；`GetReJITParameters` 设标志并替换 | 0 / `E_OK` | `rejit.requested`、`rejit.started`、`rejit.params`、`il.backup`（`trigger=rejit`）、`il.replaced`、`rejit.finished` |
| `COR_PRF_ENABLE_REJIT` 未生效/`SetEventMask2` 拒绝该位 | 降级仅保留 `JITCompilationStarted` 替换；`requestReJitForTarget` 直接判失败并写 `rejit.failed`（提示 `CORPROF_E_NOT_AVAILABLE`），原 IL 保留 | 3 / `E_VERIFY` | `profiler.init_degraded`、`rejit.failed` |
| 目标方法已内联且无 Info6 可请求含内联重编译 | `RequestReJIT` 只重编译方法本体，已内联调用方仍执行旧代码；若运行时拒绝则 `rejit.failed` 并保留原 IL | 3 / `E_VERIFY`（被拒时） | `rejit.requested` 带 `with_inliners=0` 或 `rejit.failed` |
| `GetILFunctionBody` 返回 `CORPROF_E_IL_BODY_*`（无 IL/本机/内部/动态方法或失败） | 不调用任何写接口，原方法体保持不动；返回 `S_OK` 让 CLR 正常编译 | 3 / `E_VERIFY` | `il.replace_failed`，`err` 含 HRESULT |
| `GetILFunctionBodyAllocator` 失败或分配返回空 | 不调用 `SetILFunctionBody`；归还分配器引用，原 IL 保留 | 2 / `E_INTERNAL` | `il.replace_failed` |
| `SetILFunctionBody` 或 `ICorProfilerFunctionControl::SetILFunctionBody` 返回失败 | `Free` 新块、归还分配器引用，不记入 `replaced_il`；原 IL 保持 | 3 / `E_VERIFY` | `il.replace_failed` |
| `SetCodegenFlags` 失败 | 不调用 `SetILFunctionBody`，本次重编译使用原 IL | 3 / `E_VERIFY` | `rejit.failed` |
| 元数据 token 非 `mdMethodDef`、`GetModuleMetaData`/`GetMethodProps`/`GetType*Props` 失败 | `readMethodNames` 返回 false，视为不匹配，不替换、不记错误（避免扫描期噪声） | 0 / `E_OK` | 无 |
| 目标模块文件名不匹配 `<TARGET_ASSEMBLY>` | `ModuleLoadFinished` 静默返回，后续回调跳过非目标模块 | 0 / `E_OK` | 无 |
| 配置 JSON 语法错误、BOM、重复键、非对象、超 1 MiB | `loadConfig` 返回失败，`Initialize` 写 `fatal` 并返回 `E_FAIL`，CLR 停用本 profiler | 3 / `E_JSON` | `fatal` |
| JSON 字段类型不符（如 `replacement_value` 为字符串） | `loadConfig` 拒绝，`Initialize` 返回 `E_FAIL` | 3 / `E_VERIFY` | `fatal` |
| GUID/目标名/日志级别非法、数值越界、显式 `CSKF_CONFIG` 不存在 | `loadConfig` 拒绝，`Initialize` 返回 `E_FAIL` | 1 / `E_ARG` | `fatal` |
| `CSKF_CONFIG` 指向文件但拒绝访问 | 归权限错误，`Initialize` 返回 `E_FAIL` | 4 / `E_PERM` | `fatal` |
| `SetEventMask2` 与回退 `SetEventMask` 都失败，或 `ICorProfilerInfo` 缺失 | 释放已取接口，`Initialize` 返回 `E_FAIL` | 2 / `E_INTERNAL` | `fatal` |
| 回调内 C++ 异常 | 捕获后记 `fatal`，返回 `S_OK` 不传播 | 2 / `E_INTERNAL` | `fatal` |

本卡源码只做静态编写与文档核对，未在本机编译或加载到 CLR 进程；上表行为由 `corprof.h` 接口语义、`corerror.h` 错误码与源码路径推导，实际 HRESULT 数值与 ETW 字段以所用运行时和 Windows 版本为准。

## 对应检测观测

以下观测点按本卡调用链与 Microsoft 官方 profiling/运行时事件文档整理；本卡只做文档核对，**未启动 CLR 进程、未编译 profiler、未采集 ETW 或 Sysmon 事件**，事件 ID、字段名与阈值需在隔离靶场取基线后确定，规则名与阈值**写卡时回填**。

- **CLR ETW `JIT` 关键字事件**：.NET 运行时 ETW provider（.NET Framework 为 `Microsoft-Windows-DotNETRuntime`，GUID `e13c0d23-ccbc-4e12-931b-d9cc2eee27e4`；.NET Core/.NET 5+ 为 `Microsoft-Windows-DotNETRuntime` 同名 provider）的 `JIT` 关键字（`0x10`）下，`JITCompilationStarted`（事件 ID 145/140 序列随版本变化）与 `MethodILToNativeMap`（事件 ID 185 前后，字段含 `MethodID`、`ReJITID`、`MethodExtent`、`CountOfMapEntries`、`ILOffset[]`、`NativeOffset[]`）记录方法与 IL→本机偏移映射。正常方法的映射来自磁盘程序集 IL；被 `SetILFunctionBody` 替换后，IL 偏移/长度与本机代码范围（`ldc.i4`+`ret` 对应极短本机序列）会与程序集元数据中的原始 IL 长度不一致，且 ReJIT 路径可见 `ReJITID` 非 0、`ReJITCompilationStarted`/`ReJITCompilationFinished` 等 ReJIT 事件。观测前用 `xperf -providers K`/`logman` 确认 provider 与关键字，采集后用 WPA/WPR 或 `TraceEvent` 解析 `MethodILToNativeMap` 并与 `IL offset` 表比对；.NET 8+ 另有 `MethodILToNativeMap` 的 dynamic/ReJIT 变体，字段随版本变化需实测核对。
- **Profiler DLL 加载与环境变量**：`Initialize` 生效的前提是目标进程启动环境含 `CORECLR_ENABLE_PROFILING=1`、`CORECLR_PROFILER={GUID}`、`CORECLR_PROFILER_PATH=<PROFILER_DLL>`（.NET Framework 为 `COR_ENABLE_PROFILING`/`COR_PROFILER`/`COR_PROFILER_PATH`）。Sysmon 7（`ImageLoad`：`ImageLoaded`、`Signed`、`Hashes`、`Image`）会记录目标进程加载了非系统目录、未签名或实验室签名的 profiler DLL；若由启动器设置环境变量，Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`）可见启动器命令行，若环境变量由父进程继承或系统级设置，则需进程环境枚举（`PAGEDUMP`/`ProcessHacker`/自建 ETW 进程事件）或注册表/组策略检查；`CSKF_*` 变量同样出现在目标进程环境块。参考 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。合法 profiler（APM、覆盖率、性能分析、安全产品）使用同一机制，须按 DLL 路径、签名与业务基线区分，不能仅凭 profiler 加载定性。
- **同一进程内 JIT 代码与磁盘程序集 IL 不一致（内存扫描/转储比对）**：替换只发生在内存，磁盘 `<TARGET_ASSEMBLY>` 的 IL 不变。可观测手段：对目标进程转储（`MiniDumpWriteDump`/`procdump`）或内存扫描后，用 CLR 元数据解析工具（如 `dnSpy`/`ilspycmd`/自写 `IMetaDataImport` 读取器）读取方法 RVA 处的 IL 头与字节，与磁盘程序集同名方法比对；被替换方法在内存中的 IL 头（tiny `0x12` 或 FAT `0x3003`）与原始 IL 长度不同，反汇编 JIT 代码可见 `mov eax, imm32; ret` 形态且与 IL 逻辑一致；`-clr` 类转储工具可列出 JIT 方法。注意 JIT 代码可能因分层编译/Tier1 重编译而变化，单次快照需与 `MethodILToNativeMap` 时间戳对齐；误报来自合法 Instrumentation（Coverlet、Application Insights、CLR Profiler 监控）、热重载与动态方法。
- **其他主机遥测与误报条件**：`ReJIT` 不加载新模块、不创建远程线程，通常不触发 Sysmon 8（`CreateRemoteThread`）与 Sysmon 10（`ProcessAccess`）；若 profiler DLL 由启动脚本复制到目标目录，可见 Sysmon 11（`FileCreate`）；目标进程若写了 `stderr` 重定向文件，可见 Sysmon 11 对日志文件的创建/写入（本卡 DLL 自身不写文件）。ETW `Microsoft-Windows-Kernel-Process` 进程创建事件可补足环境块采集。规则建议：同一进程同时出现「非系统目录 profiler DLL 加载 + `CORECLR_ENABLE_PROFILING=1` 环境变量 + 目标方法 `MethodILToNativeMap` 异常/ReJIT 事件」时提高置信度；单独任一条件误报较高。
- **ATT&CK 回填**：`T1620`（Reflective Code Loading，<https://attack.mitre.org/techniques/T1620/>；关联内存中 IL 被改写而不改磁盘程序集的形态）与 `T1055`（Process Injection，<https://attack.mitre.org/techniques/T1055/>；关联进程内代码改写，属进程内部篡改而非跨进程注入）。库内该卡专属检测规则映射条目与具体规则名**写卡时回填**，规则方向参考 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md) 与 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。

## 清理与回滚

- 进程内状态：方法体替换与 ReJIT 均只存在于目标进程内存，`SetILFunctionBody` 不写磁盘程序集，进程退出即消失。若要保留进程并撤销 ReJIT，可在 profiler 逻辑中调用 `ICorProfilerInfo4::RequestRevert`（本卡未实现）或结束并重启自有测试进程；`shutdown` 日志确认备份表已清空、接口引用已释放。
- 停止与卸载：结束测试程序（`Stop-Process -Id <TARGET_PID>` 或关闭自有控制台）；确认任务管理器或 `Get-Process` 中无残留测试进程；不要在宿主其他进程上设置 `CORECLR_*`/`COR_*` 环境变量。
- 环境变量清理：Bash 执行 `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_PROFILER_DLL CSKF_PROFILER_GUID CSKF_TARGET_ASSEMBLY CSKF_TARGET_METHOD CSKF_REPLACEMENT_VALUE CSKF_FORCE_FAT CSKF_REJIT_EXISTING CORECLR_ENABLE_PROFILING CORECLR_PROFILER CORECLR_PROFILER_PATH COR_ENABLE_PROFILING COR_PROFILER COR_PROFILER_PATH`，PowerShell 用 `Remove-Item Env:CSKF_*`、`Remove-Item Env:CORECLR_*`、`Remove-Item Env:COR_*` 后核对 `Get-ChildItem Env:CSKF_*` 为空；若曾写入机器/用户级环境变量（`setx` 或系统属性），用注册表导出备份恢复或逐项删除并重新登录验证。
- 文件与产物清理：删除编译生成的 `CLR方法体替换.dll`、`CLR方法体替换.obj`、`*.exp`、`*.lib` 与临时 `cskf.json`、重定向的 `stderr` 日志；核对仓库只保留本卡 Markdown，无 DLL、日志或配置残留；测试用 `.NET` 程序集保持原样，无需回滚。
- 注册表与系统设置：本卡不写注册表（`DllRegisterServer` 为无操作），无服务、计划任务或防火墙规则需要删除；若曾用 `regsvr32` 测试导出，核对 `HKCU\Software\Classes\CLSID\{GUID}`/`HKLM\Software\Classes\CLSID\{GUID}` 下未产生本测试 GUID 键，若其他工具写入则导出备份后删除。
- 复验方法：重新运行测试程序且不设置 `CORECLR_ENABLE_PROFILING`，目标方法应返回原始结果；运行 `dumpbin /exports CLR方法体替换.dll` 核对导出；若采集了 ETW 会话，用 `logman stop <会话名>` 停止并删除自建 `.etl`，恢复 Sysmon 配置与备份的日志通道；日志文件按脱敏规则删除，不入库。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-170 需求行与 R-C2X-169 相邻行）。
- 格式与同目录参考：[Ekko 计时器](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)（文件头、配置/日志表与分段收尾格式）、[HTML 接触点](../caldera/HTML接触点.md)（同目录代码卡的调用链叙述与检测观测写法）、[代码卡 README](../README.md)、[控制通道与远程任务 README](../../README.md)。
- 检测与日志资料：[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。

### 官方文档与外部核对（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 许可 |
| --- | --- | --- | --- |
| Setting Up a Profiling Environment（CLR profiler 环境变量与加载） | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/setting-up-a-profiling-environment> | 文档 CC BY 4.0 |
| ICorProfilerCallback4::GetReJITParameters Method | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilercallback4-getrejitparameters-method> | 文档 CC BY 4.0 |
| ICorProfilerCallback4::ReJITCompilationStarted Method | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilercallback4-rejitcompilationstarted-method> | 文档 CC BY 4.0 |
| ICorProfilerInfo::GetILFunctionBody Method | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerinfo-getilfunctionbody-method> | 文档 CC BY 4.0 |
| ICorProfilerInfo::SetILFunctionBody Method | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerinfo-setilfunctionbody-method> | 文档 CC BY 4.0 |
| ICorProfilerInfo::GetILFunctionBodyAllocator Method | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerinfo-getilfunctionbodyallocator-method> | 文档 CC BY 4.0 |
| ICorProfilerInfo::SetEventMask Method | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerinfo-seteventmask-method> | 文档 CC BY 4.0 |
| ICorProfilerInfo4::RequestReJIT Method | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerinfo4-requestrejit-method> | 文档 CC BY 4.0 |
| ICorProfilerInfo5::SetEventMask2 Method | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerinfo5-seteventmask2-method> | 文档 CC BY 4.0 |
| ICorProfilerInfo6::RequestReJITWithInliners Method | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerinfo6-requestrejitwithinliners-method> | 文档 CC BY 4.0 |
| ICorProfilerFunctionControl::SetCodegenFlags / SetILFunctionBody Method | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerfunctioncontrol-setcodegenflags-method> ；<https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerfunctioncontrol-setilfunctionbody-method> | 文档 CC BY 4.0 |
| MITRE ATT&CK：T1620 Reflective Code Loading；T1055 Process Injection | The MITRE Corporation | <https://attack.mitre.org/techniques/T1620/> ；<https://attack.mitre.org/techniques/T1055/> | CC BY-SA 4.0（编号与名称仅作出处标注） |
| ECMA-335 Common Language Infrastructure（II.25.4 方法头与 IL 格式） | Ecma International | <https://ecma-international.org/publications-and-standards/standards/ecma-335/> | Ecma 标准文本，按原许可引用 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | 官方文档与工具许可见对应页面 |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写），编写日期 2026-12-23。文中引用的 Microsoft 产品名称、API 名称、GUID、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；示例中的 `CskfLab.Target`、`CskfLab.Target.Program::Compute`、`11111111-2222-3333-4444-555555555555`、`C:\lab\clr\CLR方法体替换.dll`、`replacement_value=42` 均为隔离靶场占位或虚构值，不含真实地址、令牌、凭据、密钥与真实恶意代码。未编译、未加载、未实机采集事件；需求行中 `ICorProfilerInfo4::GetReJITParameters` 的接口归属已按 `corprof.h` 在正文注明。

取得日期：2026-12-23。
