# CLR Profiling API + JIT hook 骨架（R-C2X-169）

语言/运行时：C++17（MSVC x64；手写 COM 导出，DLL 与启动器双构建） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621（`corprof.h`、`cor.h`、`corhdr.h`、`corguids.lib`）、MSVC 19.3x（VS 2022 x64 工具集）、`ole32.lib`/`advapi32.lib`；目标 .NET Framework 4.8 或 .NET 6/8 ｜ 前提与权限：仅自有隔离靶场或自建测试虚拟机；可写目标进程启动前环境变量（启动器或用户级）与自建 DLL 目录，无需管理员或跨进程注入权限 ｜ 动作：`DllGetClassObject/DllRegisterServer/DllUnregisterServer/DllCanUnloadNow` COM 导出 → 启动器写 `CORECLR_ENABLE_PROFILING`/`CORECLR_PROFILER`/`CORECLR_PROFILER_PATH` 与 `COR_*` 并 `CreateProcessW` → `ICorProfilerCallback::Initialize` 调 `SetEventMask(COR_PRF_MONITOR_JIT_COMPILATION)` → `JITCompilationStarted` 内 `GetFunctionInfo` + `GetModuleMetaData` + `IMetaDataImport::GetMethodProps` 命中判定并仅记录 → 独立线程 `ICorProfilerInfo3::RequestProfilerDetach` 与 `ProfilerDetachSucceeded` 卸载` ｜ 占位符：`<PROFILER_GUID>`、`<PROFILER_DLL>`、`<TARGET_ASSEMBLY>`、`<TARGET_METHOD>`、`<TARGET_PROCESS>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>`、`<DLL_PATH>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-169，是面向防守方与学习者的 **CLR Profiling API + JIT 编译回调骨架**，用于隔离靶场中理解「进程启动前环境变量加载 profiler DLL → COM 回调注册 JIT 事件 → 读取方法元数据做命中判定 → 记录或移交后续改写」的完整工作机制与检测观测面。单文件 `CLR分析器JITHook骨架.cpp` 通过编译宏 `CSKF_BUILD_PROFILER` 与 `CSKF_BUILD_LAUNCHER` 分别构建 profiler DLL 与启动器 EXE，两段共用配置合并、JSON Lines 日志与错误码实现。

本卡**只记录命中**，不调用 `SetILFunctionBody`、不改写 IL、不加载或执行任何测试载荷，也不提供针对第三方软件或真实业务进程的部署步骤；方法体改写属于同目录 R-C2X-170（`dotnet/CLR方法体替换.md`，写卡时核对）。所有示例路径、GUID、程序集与方法名均为靶场占位或虚构值，不含真实域名、公网 IP、密钥、令牌与外部服务地址。profiler GUID 在源码中以全零哨兵表示，编译期由 `uuidgen` 生成后经 `/DCSKF_PROFILER_GUID_*` 注入，运行期校验拒绝全零 GUID。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。需求行见 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 的 R-C2X-169；检测背景见 [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`Initialize` 的返回值与事件掩码不是同一件事**。`ICorProfilerCallback::Initialize(IUnknown*)` 返回的是 `HRESULT`（`S_OK` 才表示 CLR 接受该 profiler），JIT 事件位由 `ICorProfilerInfo::SetEventMask(COR_PRF_MONITOR_JIT_COMPILATION)` 或 `SetEventMask2` 设置；清单行「`Initialize` 返回 `COR_PRF_MONITOR_JIT_COMPILATION`」指本回调向 CLR 声明关注的事件集合。若 `Initialize` 返回 `E_FAIL`（或任何失败 HRESULT），CLR **静默忽略**该 profiler 加载，进程照常启动且没有 profiler 回调，不会弹出加载错误；因此日志落盘与 `SetEventMask` 结果必须在 `Initialize` 内核对，失败时记 `profiler.init.fail` 并返回 `E_FAIL`。本卡也实现 `ICorProfilerCallback3`，以便覆盖 `ProfilerDetachSucceeded`。
2. **`JITCompilationStarted` 的只读元数据链**。`FunctionID` 不是 `mdMethodDef`，须先 `ICorProfilerInfo::GetFunctionInfo(functionId, &classId, &moduleId, &token)` 取得 `ClassID`、`ModuleID` 与 `mdToken`（实际为 `mdMethodDef`），再 `GetModuleMetaData(moduleId, ofRead, IID_IMetaDataImport, (IUnknown**)&pImport)` 取得 `IMetaDataImport`，最后 `GetMethodProps` 取方法名与签名、`GetModuleInfo` 取模块名，与 `<TARGET_ASSEMBLY>`/`<TARGET_METHOD>` 做命中判定。`fIsSafeToBlock` 表示此刻能否阻塞 CLR 线程等待同步操作，本卡不阻塞，故此参数不参与判定。命中后只写一条 JSONL 记录，不调用任何改写 API。
3. **回调内禁止重入与禁止调用的 API**。`JITCompilationStarted` 运行在 CLR 内部编译线程、持有运行时锁；在此调用 `ICorProfilerInfo3::RequestProfilerDetach`、`SetEventMask`/`SetEventMask2`、附着/分离状态切换类 API，或同步等待 CLR 回调、触发 GC、递归进入 JIT，都可能死锁或被 CLR 拒绝。本卡用 `InterlockedCompareExchange` 做回调重入互斥，回调内只做只读元数据查询（文档允许的 `GetFunctionInfo`/`GetModuleInfo`/`GetModuleMetaData`/`GetMethodProps`），`RequestProfilerDetach` 放在独立工作线程中由 `<LOG_FILE>.detach` 哨兵触发；所有 `IMetaDataImport` 指针在返回前 `Release`。
4. **进程启动前环境变量与位数匹配**。.NET Core/.NET 5+ 读 `CORECLR_ENABLE_PROFILING=1`、`CORECLR_PROFILER={<PROFILER_GUID>}`、`CORECLR_PROFILER_PATH=<PROFILER_DLL>`；.NET Framework 读 `COR_ENABLE_PROFILING`、`COR_PROFILER`、`COR_PROFILER_PATH`。变量由启动器在 `CreateProcessW` 的 `lpEnvironment` 中一次性写入子进程环境块，**进程启动后再设置无效**。profiler DLL 必须与目标进程同为 x64；位数不符时 `LoadLibraryW` 失败且 CLR 静默忽略 profiler。启动器同时校验 DLL 的 PE32+ 头与 `IMAGE_FILE_MACHINE_AMD64`，减少误判。
5. **COM 自注册、类工厂与卸载条件**。CLR 通过 `CORECLR_PROFILER_PATH` 指向的 DLL 调用 `DllGetClassObject` 获取 `IClassFactory`，再经 `CreateInstance` 构造 `ICorProfilerCallback`；因此必须导出 `DllGetClassObject`。卡片同时给出 `DllRegisterServer`/`DllUnregisterServer`（写入/删除 `HKCR\CLSID\{<PROFILER_GUID>}\InprocServer32`，供 COM 注册与附着类工具链使用）与 `DllCanUnloadNow`（仅当对象引用与 `LockServer` 锁计数均为 0 时返回 `S_OK`）。环境变量直载路径通常由 CLR 直接 `LoadLibraryW` + `DllGetClassObject` 完成，不强制先 `regsvr32`，但干净卸载仍依赖 `RequestProfilerDetach` → `ProfilerDetachSucceeded` → `DllCanUnloadNow` 这条链。
6. **JIT 时机、内联与 ReJIT 边界**。`COR_PRF_MONITOR_JIT_COMPILATION` 只覆盖方法首次 JIT；已在 GAC/NGen 就绪或已缓存的方法不会再触发 `JITCompilationStarted`，被内联的目标方法可能只出现在 `JITInlining` 回调中。运行期若需对已 JIT 方法重编译，须由 R-C2X-170 使用 `ICorProfilerCallback4::ReJITCompilationStarted` 配合 `RequestReJIT` 与 `COR_PRF_ENABLE_REJIT`，本骨架不做该扩展。
7. **配置四层注入与零 GUID 哨兵**。配置按命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏合并；`<PROFILER_DLL>` 与 D02 `<DLL_PATH>` 同义，共用 `dll_path`/`CSKF_DLL_PATH`/`CSKF_DLL_PATH_DEFAULT`。`<PROFILER_GUID>` 默认 `00000000-0000-0000-0000-000000000000` 为未配置哨兵，解析后与 `GUID_NULL` 相等即退出 1（`E_ARG`）；DLL 侧 `Initialize` 检查到哨兵 GUID 则返回 `E_FAIL`，避免注册到非法 CLSID。
8. **观测主线**。防守侧可在进程环境块与 Sysmon 1 父进程命令行、Sysmon 7 模块加载、CLR ETW `Loader`/`JIT` 关键字三处交叉确认 profiler 加载与方法命中；未签名且不在系统目录的 profiler DLL 路径是额外线索，但合法 APM/性能剖析工具也会使用同一 API，须结合签名、路径与父进程判定，详见「对应检测观测」。

## 配置、占位符与日志

占位符表只列本卡用到的 D02 项与清单行指定的自定义项（`<PROFILER_DLL>` 与 D02 `<DLL_PATH>` 指向同一配置字段，两名字并列说明以免混淆）：

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置，≤1 MiB、UTF-8 无 BOM、顶层对象 |
| `<LOG_FILE>` | path，默认 `./cskf.jsonl` | `log_file` | `CSKF_LOG_FILE` | `CSKF_LOG_FILE_DEFAULT` | `--log-file` | JSON Lines 日志追加路径；`<LOG_FILE>.detach` 作 detach 哨兵 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别 |
| `<DLL_PATH>` / `<PROFILER_DLL>` | path，默认 D02 `C:\lab\app\proxy.dll`；本卡须指向自建 x64 profiler DLL | `dll_path` | `CSKF_DLL_PATH` | `CSKF_DLL_PATH_DEFAULT` | `--dll-path` | 写入 `CORECLR_PROFILER_PATH`/`COR_PROFILER_PATH` 并校验 PE32+ 头 |
| `<PROFILER_GUID>` | string，默认全零哨兵；格式 `{XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX}` | `profiler_guid` | `CSKF_PROFILER_GUID` | `CSKF_PROFILER_GUID_DEFAULT`；DLL CLSID 另由 `CSKF_PROFILER_GUID_DATA1..4`/`B1..B6` 注入 | `--profiler-guid` | 写入 `CORECLR_PROFILER`/`COR_PROFILER` 与 COM CLSID |
| `<TARGET_ASSEMBLY>` | string，默认 `LabTarget.dll` | `target_assembly` | `CSKF_TARGET_ASSEMBLY` | `CSKF_TARGET_ASSEMBLY_DEFAULT` | `--target-assembly` | 与 `GetModuleInfo` 返回的模块文件名做命中判定 |
| `<TARGET_METHOD>` | string，默认 `Run` | `target_method` | `CSKF_TARGET_METHOD` | `CSKF_TARGET_METHOD_DEFAULT` | `--target-method` | 与 `IMetaDataImport::GetMethodProps` 返回的方法名做命中判定 |
| `<TARGET_PROCESS>` | path，默认 `dotnet` | `target_process` | `CSKF_TARGET_PROCESS` | `CSKF_TARGET_PROCESS_DEFAULT` | `--target-process` | 启动器带 profiler 环境块启动的自建目标进程命令行 |

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏；DLL 内无命令行层。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 不存在退出 1（`E_ARG`），拒绝访问退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；`<LOG_LEVEL>` 非枚举、GUID 全零或格式非法、路径越界退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡字段；`<PROFILER_GUID>` 须替换为 `uuidgen` 生成的测试值并与 DLL 编译宏一致）：

```json
{
  "log_level": "INFO",
  "log_file": "./cskf.jsonl",
  "dll_path": "C:\\lab\\profiler\\CLRProfiler.dll",
  "profiler_guid": "{00000000-0000-0000-0000-000000000000}",
  "target_assembly": "LabTarget.dll",
  "target_method": "Run",
  "target_process": "dotnet"
}
```
条件：仅在隔离靶场临时目录使用；示例 GUID 为全零哨兵，实际运行前须替换为自建测试 GUID，不含真实令牌、凭据与主机信息，测试后删除且不提交入库。
检测/噪声：读取配置本身不修改目标进程；`config.loaded` 只记合并后的 `log_level` 与哨兵标记，不打印目标方法之外的敏感值。

JSON Lines 日志按 D02 第 4 节写入 `<LOG_FILE>`（UTF-8 无 BOM、追加、每行一个完整对象），不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（DLL 侧固定 `clrprofiler`，启动器侧固定 `clrlauncher`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`profiler.initialize`、`profiler.init.fail`、`jit.match`、`jit.info.fail`、`jit.metadata.fail`、`profiler.detach.request`、`profiler.detach.unavailable`、`profiler.detach.ok`、`profiler.shutdown`、`launcher.selftest`、`launcher.process.start`、`launcher.process.exit`、`fatal`。

一条虚构的靶场流程日志示例（时间戳与 GUID 均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"clrprofiler","event":"profiler.initialize","session_id":"","task_id":"","rc":0,"msg":"profiler initialized; event_mask=COR_PRF_MONITOR_JIT_COMPILATION"}
{"ts":"2026-12-23T08:00:00.321Z","level":"INFO","component":"clrprofiler","event":"jit.match","session_id":"","task_id":"","rc":0,"msg":"JIT hit: module=LabTarget.dll method=Run token=0x06000001"}
{"ts":"2026-12-23T08:00:03.500Z","level":"INFO","component":"clrprofiler","event":"profiler.detach.request","session_id":"","task_id":"","rc":0,"msg":"RequestProfilerDetach called from worker thread"}
{"ts":"2026-12-23T08:00:03.620Z","level":"INFO","component":"clrlauncher","event":"launcher.process.exit","session_id":"","task_id":"","rc":0,"msg":"target process exited","duration_ms":3500}
```
条件：仅在已授权隔离靶场运行；`<LOG_FILE>` 由调用方置于仅当前用户可读写的目录，用完删除，不提交入库；每行可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只记模块名、方法名、`mdToken` 与结果，不记 `FunctionID` 指针、绝对路径、密钥或载荷字节。

| 退出码 | 短码 | 触发场景（本卡启动器/自检实际返回；DLL 侧失败统一转 `E_FAIL`） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过（配置、GUID、PE32+ 头与目标可执行解析成功）；目标进程成功创建并等待退出 |
| 1 | `E_ARG` | 未知参数或缺值；`<LOG_LEVEL>` 非枚举；`<PROFILER_GUID>` 全零或格式非法；`<DLL_PATH>`/`<LOG_FILE>`/`<TARGET_PROCESS>` 越界或含 `..`；显式配置不存在；`<DLL_PATH>` 非 PE32+ x64 或 `<TARGET_PROCESS>` 无法解析 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `CreateProcessW` 之外的系统错误、等待目标进程超时或 `/EHsc` 未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型非字符串（`E_VERIFY`）；DLL 侧 `QueryInterface`/`SetEventMask` 失败转 `E_FAIL` |
| 4 | `E_PERM` | 读配置文件、打开 `<LOG_FILE>` 或创建目标进程被拒（`ERROR_ACCESS_DENIED`）；目标进程环境变量写入被拒 |

构建：`cl /nologo /std:c++17 /EHsc /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS /DCSKF_BUILD_PROFILER CLR分析器JITHook骨架.cpp /link /DLL /OUT:CLRProfiler.dll ole32.lib advapi32.lib corguids.lib && cl /nologo /std:c++17 /EHsc /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS /DCSKF_BUILD_LAUNCHER CLR分析器JITHook骨架.cpp /link /OUT:CLRProfilerLauncher.exe ole32.lib advapi32.lib corguids.lib`（MSVC 19.3x x64，VS 2022 x64 工具，Windows SDK 10.0.22621；`<PROFILER_GUID>` 的编译期 GUID 字段由 `/DCSKF_PROFILER_GUID_DATA1=0x...` 等宏注入，须与 `cskf.json` 一致；编译产物不提交；如需 COM 注册用 `regsvr32 CLRProfiler.dll`，卸载用 `regsvr32 /u CLRProfiler.dll`）。

校验：`jq -e . cskf.json >/dev/null && CLRProfilerLauncher.exe --selftest`（只读核对配置、GUID 格式、profiler DLL 的 PE32+ 头与目标可执行路径，不启动进程、不写注册表；退出 0 通过；运行后用 `jq -c . cskf.jsonl >/dev/null` 校验日志每行合法）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `CLR分析器JITHook骨架.cpp`。段 5–9 由 `CSKF_BUILD_PROFILER` 编译进 DLL，段 10–11 由 `CSKF_BUILD_LAUNCHER` 编译进启动器；段 1–4 为两模式共用。

### 1. 文件头、编译开关与全局配置状态

本段给出双构建宏、Win32 与 CLR 头文件集合、编译期 GUID 字段宏、`CardError` 错误载体、`Config` 配置结构与全局引用计数。全零 GUID 为未配置哨兵，编译与运行期均不允许它被当作真实 CLSID 使用；`g_dllRefs`/`g_lockCount` 供 `DllCanUnloadNow` 判定卸载时机。

```cpp
// CLR分析器JITHook骨架.cpp 第 1/12 段：文件头、编译开关与全局配置状态
// CLR分析器JITHook骨架.cpp —— R-C2X-169 CLR Profiling API + JIT hook 骨架（隔离靶场教学）
// 用途：通过 COM profiler 回调在 JITCompilationStarted 中只读元数据并命中记录，
//       不改写 IL；同时提供启动器在目标进程启动前注入 CORECLR_*/COR_* 环境变量。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、CSKF_PROFILER_GUID、CSKF_DLL_PATH、
//       CSKF_TARGET_ASSEMBLY、CSKF_TARGET_METHOD、CSKF_TARGET_PROCESS。
// 依赖：Windows SDK 10.0.22621（corprof.h/cor.h/corhdr.h/corguids.lib）、MSVC 19.3x x64。
// 输出：UTF-8 JSON Lines 日志（D02 第 4 节）；退出码 0–4（D02 第 5.1 节）。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：RegDeleteTreeW 等 API 需要 >= 0x0600
#endif
#include <windows.h>
#include <corprof.h>         // ICorProfilerCallback3 / ICorProfilerInfo / ICorProfilerInfo3
#include <cor.h>             // IMetaDataImport / ofRead / COR_SIGNATURE 类型
#include <corhdr.h>          // mdMethodDef / mdTypeDef 等元数据 token 定义
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwctype>
#include <ctime>
#include <exception>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

// 编译期 GUID 字段由 uuidgen 生成的测试值经 /DCSKF_PROFILER_GUID_* 宏覆盖。
// 默认全零是「未配置」哨兵，运行期校验拒绝，避免误注册到 GUID_NULL。
#ifndef CSKF_PROFILER_GUID_DATA1
#define CSKF_PROFILER_GUID_DATA1 0x00000000
#endif
#ifndef CSKF_PROFILER_GUID_DATA2
#define CSKF_PROFILER_GUID_DATA2 0x0000
#endif
#ifndef CSKF_PROFILER_GUID_DATA3
#define CSKF_PROFILER_GUID_DATA3 0x0000
#endif
#ifndef CSKF_PROFILER_GUID_B1
#define CSKF_PROFILER_GUID_B1 0x00
#endif
#ifndef CSKF_PROFILER_GUID_B2
#define CSKF_PROFILER_GUID_B2 0x00
#endif
#ifndef CSKF_PROFILER_GUID_B3
#define CSKF_PROFILER_GUID_B3 0x00
#endif
#ifndef CSKF_PROFILER_GUID_B4
#define CSKF_PROFILER_GUID_B4 0x00
#endif
#ifndef CSKF_PROFILER_GUID_B5
#define CSKF_PROFILER_GUID_B5 0x00
#endif
#ifndef CSKF_PROFILER_GUID_B6
#define CSKF_PROFILER_GUID_B6 0x00
#endif
#ifndef CSKF_PROFILER_GUID_B7
#define CSKF_PROFILER_GUID_B7 0x00
#endif
#ifndef CSKF_PROFILER_GUID_B8
#define CSKF_PROFILER_GUID_B8 0x00
#endif

// CLSID_CskfLabProfiler：本靶场 profiler 的 COM 类标识；与 CORECLR_PROFILER 值必须一致。
const GUID CLSID_CskfLabProfiler = {
    CSKF_PROFILER_GUID_DATA1, CSKF_PROFILER_GUID_DATA2, CSKF_PROFILER_GUID_DATA3,
    { CSKF_PROFILER_GUID_B1, CSKF_PROFILER_GUID_B2, CSKF_PROFILER_GUID_B3, CSKF_PROFILER_GUID_B4,
      CSKF_PROFILER_GUID_B5, CSKF_PROFILER_GUID_B6, CSKF_PROFILER_GUID_B7, CSKF_PROFILER_GUID_B8 }
};
// kMaxCfgBytes 为 D02 配置上限；kMaxPathChars 对应 Windows 路径 260 字符约束；
// kDetachWaitMs 是 RequestProfilerDetach 的预期完成上限（毫秒）。
constexpr ULONG kMaxCfgBytes = 1048576;
constexpr size_t kMaxPathChars = 260;
constexpr DWORD kDetachWaitMs = 3000;
constexpr DWORD kDetachPollMs = 500;

// CardError：把 D02 退出码（0–4）与短码携带到统一日志出口；DLL 侧另转成 E_FAIL。
struct CardError : std::exception {
    int code;                  // D02 第 5.1 节退出码分类
    const char* shortCode;     // D02 第 5.2 节错误短码
    std::string detail;        // 单行简短原因，不含敏感值
    CardError(int c, const char* s, std::string d)
        : code(c), shortCode(s), detail(std::move(d)) {}
};

// Config：四层配置合并后的最终值；所有字段都是本机隔离靶场参数，不含真实地址与凭据。
struct Config {
    std::string logFile = "./cskf.jsonl";
    std::string logLevel = "INFO";
    std::string profilerDll = "C:\\lab\\app\\proxy.dll";  // D02 <DLL_PATH> 默认值
    std::string profilerGuid = "00000000-0000-0000-0000-000000000000";  // 全零哨兵
    std::string targetAssembly = "LabTarget.dll";
    std::string targetMethod = "Run";
    std::string targetProcess = "dotnet";
};

// 全局共享状态：日志互斥锁与 DLL 引用/锁计数；跨线程访问受 mutex 或 Interlocked 保护。
std::mutex g_logMutex;
FILE* g_logFile = nullptr;
int g_logLevelRank = 1;                 // levelRank("INFO")=1，默认过滤基线
LONG g_dllRefs = 0;                     // 存活的 IClassFactory / ICorProfilerCallback 实例数
LONG g_lockCount = 0;                   // IClassFactory::LockServer 的锁计数
HMODULE g_hModule = nullptr;            // DllMain 记录的模块句柄，供 DllRegisterServer 取路径
// kComponent：D02 第 4 节的 component 字段，按构建目标固定，便于按进程角色筛选日志。
#if defined(CSKF_BUILD_PROFILER)
const char* const kComponent = "clrprofiler";
#else
const char* const kComponent = "clrlauncher";
#endif
```
条件：见卡头前提；双构建必须二选一定义 `CSKF_BUILD_PROFILER` 或 `CSKF_BUILD_LAUNCHER`，两宏同时未定义或同时定义时编译期报错（段 12 检查）。
检测/噪声：本段只有常量与结构体声明，无独立系统行为；编译生成的 DLL 导出表后续可作为 Sysmon 7 与未签名模块路径检查对象。

### 2. UTF-8 转换、错误短码与 JSON Lines 日志

本段实现日志级别过滤、UTF-8 与 UTF-16 互转、JSON 字符串转义、UTC 毫秒时间戳与 D02 第 4 节固定字段输出。日志句柄惰性打开并以追加模式写入，避免 DLL 加载早期文件权限错误导致 `Initialize` 崩溃；`emitLog` 按级别过滤并限制单行长度 ≤4 KiB。

```cpp
// CLR分析器JITHook骨架.cpp 第 2/12 段：UTF-8 转换、错误短码与 JSON Lines 日志
// utf8ToWide：把 UTF-8 字符串转成 UTF-16，供 Win32W API 与 PE 路径校验使用。
// 输入非空 UTF-8；输出宽字符串；转换长度非法时抛出 E_VERIFY(3)。
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return L"";
    // MultiByteToWideChar 传 -1 可一次取得含结尾 NUL 的字符数
    int need = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    if (need <= 0) throw CardError(3, "E_VERIFY", "invalid UTF-8 string");
    std::wstring out(static_cast<size_t>(need), L'\0');
    // 第二次调用写入实际缓冲区；失败同样按校验错误退出
    if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, &out[0], need) <= 0)
        throw CardError(3, "E_VERIFY", "UTF-8 conversion failed");
    out.resize(static_cast<size_t>(need) - 1);  // 去掉 MultiByteToWideChar 写入的结尾 NUL
    return out;
}

// wideToUtf8：把 Win32W API 返回的宽字符串转成 UTF-8，用于日志的模块名/方法名。
// 输入 UTF-16 字符串；输出 UTF-8；转换失败抛 E_VERIFY(3)。
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return "";
    // WC_ERR_INVALID_CHARS 拒绝孤立代理项，避免写出非法 UTF-8 日志
    int need = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), -1,
                                   nullptr, 0, nullptr, nullptr);
    if (need <= 0) throw CardError(3, "E_VERIFY", "invalid UTF-16 string");
    std::string out(static_cast<size_t>(need), '\0');
    if (WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), -1,
                            &out[0], need, nullptr, nullptr) <= 0)
        throw CardError(3, "E_VERIFY", "UTF-16 conversion failed");
    out.resize(static_cast<size_t>(need) - 1);
    return out;
}

// levelRank：把 D02 的日志级别字符串映射为整数；非法级别由配置校验提前拒绝。
// 返回 0/1/2/3 分别对应 DEBUG/INFO/WARN/ERROR。
int levelRank(const std::string& s) {
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    if (s == "WARN") return 2;
    if (s == "ERROR") return 3;
    return 1;  // 兜底按 INFO，调用方已先校验枚举
}

// jsonEscape：把任意单行文本转义为合法 JSON 字符串内容，控制字符写 \u00XX。
// 输入原始 msg/err；输出不含裸引号、反斜杠与换行的字符串内容。
std::string jsonEscape(const std::string& s) {
    static const char kHex[] = "0123456789abcdef";
    std::string out;
    out.reserve(s.size() + 8);
    // 逐字节转义，保证单行 JSONL 不含换行或制表符
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) {
            out += "\\u00";
            out.push_back(kHex[c >> 4]);
            out.push_back(kHex[c & 0x0f]);
        } else out.push_back(static_cast<char>(c));
    }
    return out;
}

// utcNowIso：取系统 UTC 时间并格式化为 RFC 3339 毫秒时间戳（末尾 Z）。
// 时间获取失败时回退固定纪元字符串，保证日志行始终合法。
std::string utcNowIso() {
    SYSTEMTIME st{};
    GetSystemTime(&st);
    char buf[32] = {};
    int n = std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                          st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute,
                          st.wSecond, st.wMilliseconds);
    return n > 0 ? std::string(buf) : std::string("1970-01-01T00:00:00.000Z");
}

// closeLog：关闭惰性打开的日志文件；由 Shutdown/自检收尾与 main 退出前调用。
// 输入无；无返回值；FILE* 为空时直接返回，重复调用安全。
void closeLog() {
    std::lock_guard<std::mutex> lock(g_logMutex);
    // 在锁内关闭并清空指针，避免 DLL 卸载阶段并发写已关闭句柄
    if (g_logFile) { std::fclose(g_logFile); g_logFile = nullptr; }
}

// emitLog：按 D02 第 4 节写一条 JSON Lines 日志；超过级别阈值直接丢弃。
// 输入：rank/level/event/rc/msg 与可选 err；component 由调用方传入；输出追加到 <LOG_FILE>。
// 失败分支：路径非法或_CREATE 被拒时只抛 CardError，不尝试写 stderr 以免在 DLL 中污染宿主。
void emitLog(const char* component, int rank, const char* level, const char* event,
             int rc, const char* msg, const char* err = nullptr) {
    if (rank < g_logLevelRank) return;
    std::lock_guard<std::mutex> lock(g_logMutex);
    if (!g_logFile) {
        // 从最终配置取日志路径；动态解析避免全局初始化顺序问题
        const char* raw = std::getenv("CSKF_LOG_FILE");
        std::string path = (raw && *raw) ? raw : "./cskf.jsonl";
        std::wstring wpath = utf8ToWide(path);
        // _wfopen 使用 UTF-16 路径，兼容中文目录；"a" 追加不截断既有日志
        g_logFile = _wfopen(wpath.c_str(), L"a");
        if (!g_logFile) throw CardError(4, "E_PERM", "cannot open log file");
    }
    // 拼接固定字段；可选 err 仅在非空时输出，不使用 null 占位
    std::string line = "{\"ts\":\"" + utcNowIso() + "\",\"level\":\"" + level +
                       "\",\"component\":\"" + component +
                       "\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
                       ",\"msg\":\"" + jsonEscape(msg) + "\"";
    if (err && *err) line += ",\"err\":\"" + jsonEscape(err) + "\"";
    line += "}\n";
    // D02 单条日志上限 4 KiB；超长时截断 msg 之外的文本，保留有意义前缀
    if (line.size() > 4096) line.resize(4096 - 2);
    if (line.back() != '\n') line += "}\n";
    // 写入后立即 fflush：profiler 可能在目标进程异常退出时被强制卸载
    std::fputs(line.c_str(), g_logFile);
    std::fflush(g_logFile);
}
```
条件：见卡头前提；`<LOG_FILE>` 所在目录须存在且当前用户可写；日志路径来自合并后的配置，DLL 侧由 `Initialize` 将其回写进 `CSKF_LOG_FILE` 供本函数读取。
检测/噪声：日志落盘产生 Sysmon 11（FileCreate/FileWrite）与文件审计事件；本段不调用 CLR API，日志内容不含 `FunctionID`、密钥或令牌。

### 3. 扁平 JSON 配置解析

本段实现 D02 所需的最小 JSON 对象读取器，仅接受字符串值字段，按 D02 第 3 节拒绝 BOM、超 1 MiB、重复键、非对象、尾随内容与非字符串字段。未知键只记一次 `WARN` 日志且不打印字段值；解析结果写入 `Config` 的「文件层」，由段 4 合并覆盖。

```cpp
// CLR分析器JITHook骨架.cpp 第 3/12 段：扁平 JSON 配置解析
// skipSpace：跳过 JSON 允许的三个空白字符（空格、制表、CR、LF）。
// 输入文本与游标；返回新游标，不修改文本。
size_t skipJsonSpace(const std::string& s, size_t i) {
    while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\r' || s[i] == '\n')) ++i;
    return i;
}

// parseJsonString：解析一个 JSON 双引号字符串，支持\" \\ \/ \n \r \t \b \f 与 \uXXXX。
// 输入文本与游标（须指向 '"'）；输出 value 与新游标；非法转义或控制字符抛 E_JSON(3)。
size_t parseJsonString(const std::string& s, size_t i, std::string& value) {
    if (i >= s.size() || s[i] != '"') throw CardError(3, "E_JSON", "expected string");
    value.clear();
    ++i;  // 跳过起始引号
    // 逐字符扫描直到闭合引号；未闭合即报语法错误
    while (i < s.size() && s[i] != '"') {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x20) throw CardError(3, "E_JSON", "raw control char in string");
        if (c != '\\') { value.push_back(static_cast<char>(c)); ++i; continue; }
        // 反斜杠转义分支：先处理单字符转义，再处理 \uXXXX 的 UTF-16 码元
        if (++i >= s.size()) throw CardError(3, "E_JSON", "dangling backslash");
        char e = s[i++];
        switch (e) {
            case '"': value.push_back('"'); break;
            case '\\': value.push_back('\\'); break;
            case '/': value.push_back('/'); break;
            case 'b': value.push_back('\b'); break;
            case 'f': value.push_back('\f'); break;
            case 'n': value.push_back('\n'); break;
            case 'r': value.push_back('\r'); break;
            case 't': value.push_back('\t'); break;
            case 'u': {
                if (i + 4 > s.size()) throw CardError(3, "E_JSON", "short \\u escape");
                unsigned cp = 0;
                // 四个十六进制数字组成一个 UTF-16 码元；本卡字段为 ASCII，不接受代理项
                for (int k = 0; k < 4; ++k) {
                    char h = s[i++];
                    cp <<= 4;
                    if (h >= '0' && h <= '9') cp |= static_cast<unsigned>(h - '0');
                    else if (h >= 'a' && h <= 'f') cp |= static_cast<unsigned>(h - 'a' + 10);
                    else if (h >= 'A' && h <= 'F') cp |= static_cast<unsigned>(h - 'A' + 10);
                    else throw CardError(3, "E_JSON", "invalid \\u escape");
                }
                if (cp > 0x7f) throw CardError(3, "E_VERIFY", "non-ASCII JSON value");
                value.push_back(static_cast<char>(cp));
                break;
            }
            default: throw CardError(3, "E_JSON", "invalid escape");
        }
    }
    if (i >= s.size()) throw CardError(3, "E_JSON", "unterminated string");
    return i + 1;  // 跳过闭合引号
}

// applyJsonField：把已知键写入 Config 文件层；未知键只记 WARN，不记录值。
// 输入键名、字符串值与 Config 引用；返回是否识别该键。
bool applyJsonField(const std::string& key, const std::string& val, Config& cfg) {
    if (key == "log_level") { cfg.logLevel = val; return true; }
    if (key == "log_file") { cfg.logFile = val; return true; }
    if (key == "dll_path") { cfg.profilerDll = val; return true; }
    if (key == "profiler_guid") { cfg.profilerGuid = val; return true; }
    if (key == "target_assembly") { cfg.targetAssembly = val; return true; }
    if (key == "target_method") { cfg.targetMethod = val; return true; }
    if (key == "target_process") { cfg.targetProcess = val; return true; }
    // 未知字段按 D02 第 3.1 节记录一次 WARN，不打印字段值
    emitLog(kComponent, 2, "WARN", "config.unknown_field", 0, "unknown JSON field ignored");
    return false;
}

// readJsonFile：读取配置文件的全部字节；显式路径不存在抛 E_ARG，读权限不足抛 E_PERM。
// 输入 UTF-8 路径；输出文件文本；超 kMaxCfgBytes 抛 E_JSON(3)。
std::string readJsonFile(const std::string& path, bool required) {
    std::wstring wpath = utf8ToWide(path);
    HANDLE h = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    // 文件不存在：显式指定按 E_ARG(1)，默认路径跳过文件层
    if (h == INVALID_HANDLE_VALUE) {
        DWORD err = GetLastError();
        if (!required && err == ERROR_FILE_NOT_FOUND) return "";
        if (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND)
            throw CardError(1, "E_ARG", "config file not found");
        throw CardError(4, "E_PERM", "config file open denied");
    }
    std::string text;
    char buf[4096] = {};
    // 分块读取并在超过 D02 上限时立即停止，避免读入超大文件
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            CloseHandle(h);
            throw CardError(4, "E_PERM", "config file read failed");
        }
        if (got == 0) break;
        text.append(buf, got);
        if (text.size() > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config too large"); }
    }
    CloseHandle(h);
    return text;
}

// parseFlatJsonObject：解析只含字符串值的扁平 JSON 对象，填充 Config 的文件层。
// 输入 UTF-8 文本与 Config；无返回值；语法/编码/重复键错误按 D02 抛 E_JSON 或 E_VERIFY。
void parseFlatJsonObject(const std::string& s, Config& cfg) {
    if (s.empty()) return;  // 默认配置文件不存在时跳过文件层
    // UTF-8 BOM 在 RFC 8259 中非法，直接拒绝
    if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
        static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF)
        throw CardError(3, "E_JSON", "UTF-8 BOM rejected");
    size_t i = skipJsonSpace(s, 0);
    if (i >= s.size() || s[i] != '{') throw CardError(3, "E_JSON", "top level must be object");
    ++i;
    std::vector<std::string> seen;  // 记录已出现键名用于重复键检查
    i = skipJsonSpace(s, i);
    // 空对象直接跳到闭合括号校验
    if (i < s.size() && s[i] == '}') ++i;
    else for (;;) {
        std::string key, val;
        i = parseJsonString(s, i, key);
        i = skipJsonSpace(s, i);
        if (i >= s.size() || s[i] != ':') throw CardError(3, "E_JSON", "expected colon");
        ++i;
        i = skipJsonSpace(s, i);
        if (i >= s.size() || s[i] != '"') throw CardError(3, "E_VERIFY", "only string fields supported");
        i = parseJsonString(s, i, val);
        // 重复键按 D02 第 4 节校验要求拒绝，避免优先级歧义
        for (const auto& k : seen) if (k == key) throw CardError(3, "E_JSON", "duplicate key");
        seen.push_back(key);
        applyJsonField(key, val, cfg);
        i = skipJsonSpace(s, i);
        if (i < s.size() && s[i] == ',') { ++i; i = skipJsonSpace(s, i); continue; }
        if (i < s.size() && s[i] == '}') { ++i; break; }
        throw CardError(3, "E_JSON", "expected comma or closing brace");
    }
    // 闭合对象之后不得有尾随内容
    if (skipJsonSpace(s, i) != s.size()) throw CardError(3, "E_JSON", "trailing content");
}
```
条件：见卡头前提；配置文件可为缺省（默认路径不存在时返回空配置）；非字符串 JSON 值按 `E_VERIFY` 拒绝，本卡不需要数值字段。
检测/噪声：读配置文件产生 Sysmon 11 文件读取/创建审计；`config.unknown_field` 只记 `WARN`、不打印键名与字段值。

### 4. 四层配置合并、GUID 校验与路径检查

本段按 D02 第 3.2 节实现命令行 > `CSKF_*` > JSON > 编译期宏的合并顺序，定义各字段默认宏，校验 GUID 格式（拒绝全零哨兵）、路径长度与 `..` 越界、日志级别枚举。`CliOptions` 由启动器段 11 填充，DLL 模式传 `nullptr` 只走后三层。

```cpp
// CLR分析器JITHook骨架.cpp 第 4/12 段：四层配置合并、GUID 校验与路径检查
// 编译期默认宏对应 D02 第 2 节与清单行占位符；value 均为隔离靶场值或哨兵。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_FILE_DEFAULT
#define CSKF_LOG_FILE_DEFAULT "./cskf.jsonl"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_DLL_PATH_DEFAULT
#define CSKF_DLL_PATH_DEFAULT "C:\\lab\\app\\proxy.dll"
#endif
#ifndef CSKF_PROFILER_GUID_DEFAULT
#define CSKF_PROFILER_GUID_DEFAULT "00000000-0000-0000-0000-000000000000"
#endif
#ifndef CSKF_TARGET_ASSEMBLY_DEFAULT
#define CSKF_TARGET_ASSEMBLY_DEFAULT "LabTarget.dll"
#endif
#ifndef CSKF_TARGET_METHOD_DEFAULT
#define CSKF_TARGET_METHOD_DEFAULT "Run"
#endif
#ifndef CSKF_TARGET_PROCESS_DEFAULT
#define CSKF_TARGET_PROCESS_DEFAULT "dotnet"
#endif

// CliOptions：命令行层可覆盖的字段；空串表示命令行未给出该选项。
struct CliOptions {
    bool help = false;
    bool selftest = false;
    std::string configPath;      // --config
    std::string logFile;         // --log-file
    std::string logLevel;        // --log-level
    std::string profilerDll;     // --dll-path
    std::string profilerGuid;    // --profiler-guid
    std::string targetAssembly;  // --target-assembly
    std::string targetMethod;    // --target-method
    std::string targetProcess;   // --target-process
};

// pickValue：按命令行 > 环境变量 > JSON > 编译宏的优先级返回首个非空值。
// 输入四层候选；输出最终值；四层全空时抛 E_ARG(1)。
std::string pickValue(const std::string& cli, const char* envName,
                      const std::string& jsonVal, const char* macroDefault) {
    if (!cli.empty()) return cli;
    const char* env = std::getenv(envName);
    if (env && *env) return std::string(env);
    if (!jsonVal.empty()) return jsonVal;
    if (macroDefault && *macroDefault) return std::string(macroDefault);
    throw CardError(1, "E_ARG", "missing required configuration value");
}

// parseGuid：解析 32 位十六进制 GUID（允许带花括号与连字符），输出 GUID 结构。
// 输入字符串；输出 out；格式非法或全零哨兵抛 E_ARG(1)。
void parseGuid(const std::string& s, GUID& out) {
    std::string h;
    // 先剥离外围花括号与连字符，剩余必须是恰好 32 个十六进制字符
    size_t begin = (!s.empty() && s.front() == '{') ? 1 : 0;
    size_t end = (!s.empty() && s.back() == '}') ? s.size() - 1 : s.size();
    for (size_t i = begin; i < end; ++i) {
        if (s[i] == '-') continue;
        if (!std::isxdigit(static_cast<unsigned char>(s[i])))
            throw CardError(1, "E_ARG", "invalid profiler GUID character");
        h.push_back(s[i]);
    }
    if (h.size() != 32) throw CardError(1, "E_ARG", "profiler GUID must have 32 hex digits");
    // 按 Data1(8)/Data2(4)/Data3(4)/Data4(16) 分段解析，与 Win32 GUID 内存布局一致
    auto hex = [](const std::string& p) -> unsigned long {
        return std::strtoul(p.c_str(), nullptr, 16);
    };
    out.Data1 = static_cast<DWORD>(hex(h.substr(0, 8)));
    out.Data2 = static_cast<WORD>(hex(h.substr(8, 4)));
    out.Data3 = static_cast<WORD>(hex(h.substr(12, 4)));
    for (int k = 0; k < 8; ++k)
        out.Data4[k] = static_cast<BYTE>(hex(h.substr(16 + k * 2, 2)));
    // 全零哨兵不得进入 CORECLR_PROFILER 或 HKCR\CLSID
    if (IsEqualGUID(out, GUID_NULL))
        throw CardError(1, "E_ARG", "placeholder zero GUID must be replaced");
}

// validatePathValue：校验路径长度、禁止 .. 越界、禁止空串。
// 输入字段名与值；非法抛 E_ARG(1)。
void validatePathValue(const char* name, const std::string& v) {
    if (v.empty() || v.size() > kMaxPathChars)
        throw CardError(1, "E_ARG", (std::string(name) + " path length invalid").c_str());
    // Windows 与 POSIX 两种分隔符都检查，避免构造越出靶场目录的路径
    if (v.find("..") != std::string::npos)
        throw CardError(1, "E_ARG", (std::string(name) + " contains parent traversal").c_str());
}

// resolveConfig：执行四层合并与最终校验；cli 为空指针时用于 DLL 内部配置加载。
// 输入 CliOptions* 与 Config&；输出填充后的 Config；失败抛 E_ARG(1)/E_JSON(3)/E_PERM(4)。
void resolveConfig(const CliOptions* cli, Config& cfg) {
    std::string configPath = pickValue(cli ? cli->configPath : "", "CSKF_CONFIG",
                                       "", CSKF_CONFIG_DEFAULT);
    // 文件层：显式 --config 或 CSKF_CONFIG 不存在必报错，默认路径不存在则跳过
    const char* envCfg = std::getenv("CSKF_CONFIG");
    bool explicitCfg = (cli && !cli->configPath.empty()) || (envCfg && *envCfg);
    std::string text = readJsonFile(configPath, explicitCfg);
    Config fileCfg;
    parseFlatJsonObject(text, fileCfg);
    // 逐字段四层合并；命令行未给出的项返回空串，不影响后续层
    auto opt = [cli](const std::string& v) -> std::string { return cli ? v : std::string(); };
    cfg.logLevel = pickValue(opt(cli ? cli->logLevel : ""), "CSKF_LOG_LEVEL",
                             fileCfg.logLevel, CSKF_LOG_LEVEL_DEFAULT);
    cfg.logFile = pickValue(opt(cli ? cli->logFile : ""), "CSKF_LOG_FILE",
                            fileCfg.logFile, CSKF_LOG_FILE_DEFAULT);
    cfg.profilerDll = pickValue(opt(cli ? cli->profilerDll : ""), "CSKF_DLL_PATH",
                                fileCfg.profilerDll, CSKF_DLL_PATH_DEFAULT);
    cfg.profilerGuid = pickValue(opt(cli ? cli->profilerGuid : ""), "CSKF_PROFILER_GUID",
                                 fileCfg.profilerGuid, CSKF_PROFILER_GUID_DEFAULT);
    cfg.targetAssembly = pickValue(opt(cli ? cli->targetAssembly : ""), "CSKF_TARGET_ASSEMBLY",
                                   fileCfg.targetAssembly, CSKF_TARGET_ASSEMBLY_DEFAULT);
    cfg.targetMethod = pickValue(opt(cli ? cli->targetMethod : ""), "CSKF_TARGET_METHOD",
                                 fileCfg.targetMethod, CSKF_TARGET_METHOD_DEFAULT);
    cfg.targetProcess = pickValue(opt(cli ? cli->targetProcess : ""), "CSKF_TARGET_PROCESS",
                                  fileCfg.targetProcess, CSKF_TARGET_PROCESS_DEFAULT);
    // 最终校验：枚举、GUID、路径与名称长度
    if (cfg.logLevel != "DEBUG" && cfg.logLevel != "INFO" &&
        cfg.logLevel != "WARN" && cfg.logLevel != "ERROR")
        throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    GUID parsed{};
    parseGuid(cfg.profilerGuid, parsed);
    validatePathValue("log_file", cfg.logFile);
    validatePathValue("dll_path", cfg.profilerDll);
    validatePathValue("target_process", cfg.targetProcess);
    if (cfg.targetAssembly.empty() || cfg.targetAssembly.size() > 256 ||
        cfg.targetMethod.empty() || cfg.targetMethod.size() > 256)
        throw CardError(1, "E_ARG", "target assembly/method name invalid");
    g_logLevelRank = levelRank(cfg.logLevel);
    // 把合并后的日志路径回写进进程环境，供段 2 的 emitLog 惰性打开文件
    SetEnvironmentVariableA("CSKF_LOG_FILE", cfg.logFile.c_str());
    std::string msg = "config loaded: log_level=" + cfg.logLevel + " selftest=" +
                      (cli && cli->selftest ? "1" : "0");
    emitLog(kComponent, 1, "INFO", "config.loaded", 0, msg.c_str());
}
```
条件：见卡头前提；`CSKF_PROFILER_GUID` 须与 DLL 编译期 `CSKF_PROFILER_GUID_*` 宏一致，否则 CLR 会按 CLSID 找不到类工厂并静默跳过加载。
检测/噪声：`resolveConfig` 在进程内写 `CSKF_LOG_FILE` 并追加日志文件，不改系统环境或注册表（DLL 侧该变量位于目标进程环境块中）；`config.loaded` 不含 GUID 与完整路径。

### 5. COM 类工厂与 DLL 导出

本段实现手写 COM 导出 `DllGetClassObject`、`DllRegisterServer`、`DllUnregisterServer`、`DllCanUnloadNow` 与 `DllMain`，不依赖 ATL。`DllGetClassObject` 校验 `<PROFILER_GUID>` 对应的 CLSID 并返回 `IClassFactory`；注册表项只写自建测试 CLSID；`DllMain` 不取锁、不写日志，避免在 loader lock 内死锁。

```cpp
// CLR分析器JITHook骨架.cpp 第 5/12 段：COM 类工厂与 DLL 导出（CSKF_BUILD_PROFILER）
#if defined(CSKF_BUILD_PROFILER)

// CskfClassFactory：实现 IClassFactory，CLR 经 DllGetClassObject 取得后创建回调对象。
// 构造时增加 g_dllRefs，Release 归零时递减并自删；不依赖 ATL 与类型库。
class CskfClassFactory final : public IClassFactory {
    LONG refs_ = 1;  // 初始引用归 DllGetClassObject 的调用方
public:
    CskfClassFactory() { InterlockedIncrement(&g_dllRefs); }
    // QueryInterface：只暴露 IUnknown 与 IClassFactory；其余 IID 返回 E_NOINTERFACE。
    STDMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (IsEqualGUID(riid, IID_IUnknown) || IsEqualGUID(riid, IID_IClassFactory)) {
            *ppv = static_cast<IClassFactory*>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }
    // AddRef/Release：维护对象引用与 DLL 级引用计数，供 DllCanUnloadNow 判定卸载。
    STDMETHODIMP_(ULONG) AddRef() override {
        return static_cast<ULONG>(InterlockedIncrement(&refs_));
    }
    STDMETHODIMP_(ULONG) Release() override {
        ULONG r = static_cast<ULONG>(InterlockedDecrement(&refs_));
        // 最后一次释放时同步递减 g_dllRefs，避免 DllCanUnloadNow 提前返回 S_OK
        if (r == 0) { InterlockedDecrement(&g_dllRefs); delete this; }
        return r;
    }
    // CreateInstance：构造 CskfProfiler（定义见段 6），拒绝聚合调用。
    STDMETHODIMP CreateInstance(IUnknown* pUnkOuter, REFIID riid, void** ppv) override;
    // LockServer：DLL 级锁计数，非零时 DllCanUnloadNow 返回 S_FALSE。
    STDMETHODIMP LockServer(BOOL fLock) override {
        if (fLock) InterlockedIncrement(&g_lockCount);
        else InterlockedDecrement(&g_lockCount);
        return S_OK;
    }
};

// DllGetClassObject：CLR 加载 profiler DLL 后的第一个 COM 入口；CLSID 不符返回 CLASS_E_CLASSNOTAVAILABLE。
extern "C" HRESULT STDAPI DllGetClassObject(REFCLSID rclsid, REFIID riid, LPVOID* ppv) {
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    // 只服务本靶场 GUID；全零哨兵编译的 DLL 不会被 CORECLR_PROFILER 命中
    if (!IsEqualGUID(rclsid, CLSID_CskfLabProfiler)) return CLASS_E_CLASSNOTAVAILABLE;
    try {
        CskfClassFactory* factory = new CskfClassFactory();
        HRESULT hr = factory->QueryInterface(riid, ppv);
        factory->Release();  // 释放构造时的初始引用，留 QueryInterface 增加的引用给调用方
        return hr;
    } catch (...) { return E_OUTOFMEMORY; }
}

// DllRegisterServer：写 HKCR\CLSID\{<PROFILER_GUID>}\InprocServer32 供 COM 注册与附着工具链使用。
// 输入无；输出 S_OK 或 HRESULT_FROM_WIN32；失败分支返回注册表错误码。
extern "C" HRESULT STDAPI DllRegisterServer() {
    wchar_t clsid[64] = {};
    if (StringFromGUID2(CLSID_CskfLabProfiler, clsid, 64) <= 0) return E_FAIL;
    std::wstring key = L"CLSID\\" + std::wstring(clsid) + L"\\InprocServer32";
    HKEY hk = nullptr;
    LONG rc = RegCreateKeyExW(HKEY_CLASSES_ROOT, key.c_str(), 0, nullptr,
                              REG_OPTION_NON_VOLATILE, KEY_SET_VALUE, nullptr, &hk, nullptr);
    if (rc != ERROR_SUCCESS) return HRESULT_FROM_WIN32(rc);
    // 默认值为本 DLL 的绝对路径；ThreadingModel=Both 允许 CLR 在任意套间加载
    wchar_t path[MAX_PATH] = {};
    DWORD len = GetModuleFileNameW(g_hModule, path, MAX_PATH);
    HRESULT hr = S_OK;
    if (len == 0 || len == MAX_PATH) hr = HRESULT_FROM_WIN32(ERROR_INSUFFICIENT_BUFFER);
    else {
        rc = RegSetValueExW(hk, nullptr, 0, REG_SZ, reinterpret_cast<const BYTE*>(path),
                            static_cast<DWORD>((len + 1) * sizeof(wchar_t)));
        if (rc != ERROR_SUCCESS) hr = HRESULT_FROM_WIN32(rc);
        const wchar_t model[] = L"Both";
        if (SUCCEEDED(hr)) {
            rc = RegSetValueExW(hk, L"ThreadingModel", 0, REG_SZ,
                                reinterpret_cast<const BYTE*>(model), sizeof(model));
            if (rc != ERROR_SUCCESS) hr = HRESULT_FROM_WIN32(rc);
        }
    }
    RegCloseKey(hk);
    return hr;
}

// DllUnregisterServer：删除自建 CLSID 项；键不存在时返回 ERROR_FILE_NOT_FOUND 对应 HRESULT。
extern "C" HRESULT STDAPI DllUnregisterServer() {
    wchar_t clsid[64] = {};
    if (StringFromGUID2(CLSID_CskfLabProfiler, clsid, 64) <= 0) return E_FAIL;
    std::wstring key = L"CLSID\\" + std::wstring(clsid);
    LONG rc = RegDeleteTreeW(HKEY_CLASSES_ROOT, key.c_str());
    return rc == ERROR_SUCCESS ? S_OK : HRESULT_FROM_WIN32(rc);
}

// DllCanUnloadNow：仅有对象引用与锁计数均归零时允许 CLR 卸载 DLL。
extern "C" HRESULT STDAPI DllCanUnloadNow() {
    return (g_dllRefs == 0 && g_lockCount == 0) ? S_OK : S_FALSE;
}

// DllMain：只记录模块句柄并关闭线程通知；loader lock 内不取 mutex、不写日志。
extern "C" BOOL APIENTRY DllMain(HMODULE hModule, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_hModule = hModule;
        DisableThreadLibraryCalls(hModule);
    } else if (reason == DLL_PROCESS_DETACH) {
        g_hModule = nullptr;
    }
    return TRUE;
}
#endif  // CSKF_BUILD_PROFILER
```
条件：见卡头前提；`regsvr32` 注册 `HKCR` 需管理员或对该 CLSID 项的写权限；仅用 `CORECLR_PROFILER_PATH`/`COR_PROFILER_PATH` 直载时不必先注册，但 COM 导出仍须存在。
检测/噪声：`DllRegisterServer` 写 `HKCR\CLSID\{<PROFILER_GUID>}\InprocServer32`（Sysmon 12/13/14 注册表事件，取决于配置）；`DllGetClassObject` 与 DLL 载入对应 Sysmon 7（`ImageLoaded`：`ImageLoaded`、`Signed`）。

### 6. Profiler 回调对象声明与 IUnknown 实现

本段声明 `CskfProfiler : public ICorProfilerCallback3`，保存 `ICorProfilerInfo`/`ICorProfilerInfo3` 接口指针、合并后的 `Config`、JIT 重入互斥与 detach 状态，并实现 `IUnknown` 与 `IClassFactory::CreateInstance`。`ICorProfilerCallback3` 在 .NET Framework 4 与 .NET 6/8 均可用，低版本 CLR 会向下 `QueryInterface` 到 `ICorProfilerCallback`。

```cpp
// CLR分析器JITHook骨架.cpp 第 6/12 段：Profiler 回调对象声明与 IUnknown 实现
#if defined(CSKF_BUILD_PROFILER)

// JitGuard：RAII 复位回调重入标志，保证任何提前 return 都不留下卡死的 inJit_。
// 输入 LONG* 标志；析构时原子写 0；不抛异常。
class JitGuard {
    LONG* flag_;
public:
    explicit JitGuard(LONG* f) : flag_(f) {}
    ~JitGuard() { if (flag_) InterlockedExchange(flag_, 0); }
    JitGuard(const JitGuard&) = delete;
    JitGuard& operator=(const JitGuard&) = delete;
};

// CskfProfiler：本卡的核心 profiler 回调对象；只记录元数据命中，不改写 IL。
class CskfProfiler final : public ICorProfilerCallback3 {
    LONG refs_ = 1;                  // COM 引用计数
    ICorProfilerInfo* info_ = nullptr;    // v1：SetEventMask / GetFunctionInfo / GetModuleMetaData
    ICorProfilerInfo3* info3_ = nullptr;  // v3：RequestProfilerDetach
    Config cfg_;                     // 合并后的四层配置副本
    LONG inJit_ = 0;                 // JITCompilationStarted 重入互斥
    LONG detached_ = 0;              // ProfilerDetachSucceeded 已到达
    LONG finished_ = 0;              // finish() 幂等保护
    UINT64 jitSeen_ = 0;             // 观察到的 JIT 编译次数
    UINT64 jitMatched_ = 0;          // 命中 <TARGET_ASSEMBLY>/<TARGET_METHOD> 的次数
    HANDLE stopEvent_ = nullptr;     // 通知 detach 工作线程退出
    HANDLE worker_ = nullptr;        // detach 哨兵轮询线程

public:
    CskfProfiler() { InterlockedIncrement(&g_dllRefs); }
    // QueryInterface：暴露 IUnknown、ICorProfilerCallback 及其继承接口与 ICorProfilerCallback3。
    STDMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (IsEqualGUID(riid, IID_IUnknown) ||
            IsEqualGUID(riid, IID_ICorProfilerCallback) ||
            IsEqualGUID(riid, IID_ICorProfilerCallback2) ||
            IsEqualGUID(riid, IID_ICorProfilerCallback3)) {
            *ppv = static_cast<ICorProfilerCallback3*>(this);
            AddRef();
            return S_OK;
        }
        // 不实现 Callback4+：CLR 会向下 QueryInterface，ReadOnly JIT 骨架不需要 ReJIT 接口
        return E_NOINTERFACE;
    }
    // AddRef/Release：维护本对象与 DLL 级引用计数，Release 归零时自删。
    STDMETHODIMP_(ULONG) AddRef() override {
        return static_cast<ULONG>(InterlockedIncrement(&refs_));
    }
    STDMETHODIMP_(ULONG) Release() override {
        ULONG r = static_cast<ULONG>(InterlockedDecrement(&refs_));
        if (r == 0) { InterlockedDecrement(&g_dllRefs); delete this; }
        return r;
    }

    // 关键回调：Initialize 设置事件掩码并启动 detach 观察线程；失败返回 E_FAIL。
    STDMETHODIMP Initialize(IUnknown* pICorProfilerInfoUnk) override;
    // 关键回调：JITCompilationStarted 只读元数据并做命中判定；恒返回 S_OK 不阻塞编译。
    STDMETHODIMP JITCompilationStarted(FunctionID functionId, BOOL fIsSafeToBlock) override;
    // 生命周期：Shutdown 与 ProfilerDetachSucceeded 均调用 finish() 做幂等清理。
    STDMETHODIMP Shutdown() override;
    STDMETHODIMP ProfilerDetachSucceeded() override;

    // RequestDetach：由工作线程在哨兵文件出现后调用，禁止在 JIT 回调内调用。
    void RequestDetach();
    // finish：关闭日志、等待工作线程、释放接口指针；幂等且不在 loader lock 内取锁。
    void finish();

private:
    // detachWatcher：静态线程过程，每 kDetachPollMs 检查 <LOG_FILE>.detach 哨兵。
    static DWORD WINAPI detachWatcher(LPVOID context);
};

// CskfClassFactory::CreateInstance：拒绝聚合，构造 CskfProfiler 并按 riid 返回接口。
STDMETHODIMP CskfClassFactory::CreateInstance(IUnknown* pUnkOuter, REFIID riid, void** ppv) {
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    if (pUnkOuter) return CLASS_E_NOAGGREGATION;
    try {
        CskfProfiler* profiler = new CskfProfiler();
        HRESULT hr = profiler->QueryInterface(riid, ppv);
        profiler->Release();  // 释放构造时的初始引用，调用方持有 QI 增加的引用
        return hr;
    } catch (...) { return E_OUTOFMEMORY; }
}
#endif  // CSKF_BUILD_PROFILER
```
条件：见卡头前提；`IID_ICorProfilerCallback*` 与 `IID_ICorProfilerInfo*` 由 `corguids.lib` 提供，链接时须包含；低版本 CLR 对 Callback3 向下兼容。
检测/噪声：本段无独立系统行为；`QueryInterface` 接受的接口集合决定 CLR 是否把 JIT/ReJIT 能力交给本 DLL，日志 `profiler.initialize` 在段 8 输出。

### 7. 其余 COM 回调空实现

本段用 `CSKF_NOOP` 宏给出 `ICorProfilerCallback3` 其余 62 个回调的默认 `S_OK` 实现，使类成为可实例化的具体 COM 对象；`InitializeForAttach` 返回 `E_FAIL` 表示不支持运行期附着，仅支持进程启动前加载。空实现不阻塞 CLR，也不做任何元数据查询，避免扩大回调内的重入面。

```cpp
// CLR分析器JITHook骨架.cpp 第 7/12 段：其余 COM 回调空实现（CSKF_BUILD_PROFILER）
#if defined(CSKF_BUILD_PROFILER)
// CSKF_NOOP：用可变参数宏生成与 corprof.h 完全同签名的空回调，统一返回 S_OK。
// 仅用于本卡不关注的事件；关键回调（Initialize/JITCompilationStarted/Shutdown/
// ProfilerDetachSucceeded）在段 8–10 显式实现，不能放进此宏列表。
#define CSKF_NOOP(...) STDMETHODIMP CskfProfiler::__VA_ARGS__ { return S_OK; }

// 组 1：AppDomain / Assembly / Module / Class / Function 生命周期回调。
// 本卡只关心 JIT 命中，不追踪加载或卸载，直接返回 S_OK 降低 CLR 开销。
CSKF_NOOP(AppDomainCreationStarted(AppDomainID appDomainId))
CSKF_NOOP(AppDomainCreationFinished(AppDomainID appDomainId, HRESULT hrStatus))
CSKF_NOOP(AppDomainShutdownStarted(AppDomainID appDomainId))
CSKF_NOOP(AppDomainShutdownFinished(AppDomainID appDomainId, HRESULT hrStatus))
CSKF_NOOP(AssemblyLoadStarted(AssemblyID assemblyId))
CSKF_NOOP(AssemblyLoadFinished(AssemblyID assemblyId, HRESULT hrStatus))
CSKF_NOOP(AssemblyUnloadStarted(AssemblyID assemblyId))
CSKF_NOOP(AssemblyUnloadFinished(AssemblyID assemblyId, HRESULT hrStatus))
CSKF_NOOP(ModuleLoadStarted(ModuleID moduleId))
CSKF_NOOP(ModuleLoadFinished(ModuleID moduleId, HRESULT hrStatus))
CSKF_NOOP(ModuleUnloadStarted(ModuleID moduleId))
CSKF_NOOP(ModuleUnloadFinished(ModuleID moduleId, HRESULT hrStatus))
CSKF_NOOP(ModuleAttachedToAssembly(ModuleID moduleId, AssemblyID AssemblyId))
CSKF_NOOP(ClassLoadStarted(ClassID classId))
CSKF_NOOP(ClassLoadFinished(ClassID classId, HRESULT hrStatus))
CSKF_NOOP(ClassUnloadStarted(ClassID classId))
CSKF_NOOP(ClassUnloadFinished(ClassID classId, HRESULT hrStatus))
CSKF_NOOP(FunctionUnloadStarted(FunctionID functionId))

// 组 2：JIT 相关其余回调与线程/远程处理回调。
// JITInlining 保持默认允许内联；若目标方法被内联，JITCompilationStarted 可能不触发。
CSKF_NOOP(JITCompilationFinished(FunctionID functionId, HRESULT hrStatus, BOOL fIsSafeToBlock))
CSKF_NOOP(JITCachedFunctionSearchStarted(FunctionID functionId, BOOL *pbUseCachedFunction))
CSKF_NOOP(JITCachedFunctionSearchFinished(FunctionID functionId, COR_PRF_JIT_CACHE result))
CSKF_NOOP(JITFunctionPitched(FunctionID functionId))
CSKF_NOOP(JITInlining(FunctionID callerId, FunctionID calleeId, BOOL *pfShouldInline))
CSKF_NOOP(ThreadCreated(ThreadID threadId))
CSKF_NOOP(ThreadDestroyed(ThreadID threadId))
CSKF_NOOP(ThreadAssignedToOSThread(ThreadID managedThreadId, DWORD osThreadId))
CSKF_NOOP(RemotingClientInvocationStarted())
CSKF_NOOP(RemotingClientSendingMessage(GUID *pCookie, BOOL fIsAsync))
CSKF_NOOP(RemotingClientReceivingReply(GUID *pCookie, BOOL fIsAsync))
CSKF_NOOP(RemotingClientInvocationFinished())
CSKF_NOOP(RemotingServerReceivingMessage(GUID *pCookie, BOOL fIsAsync))
CSKF_NOOP(RemotingServerInvocationStarted())
CSKF_NOOP(RemotingServerInvocationReturned())
CSKF_NOOP(RemotingServerSendingReply(GUID *pCookie, BOOL fIsAsync))

// 组 3：转换、运行时挂起/恢复与 GC 对象引用回调。
// 本卡不请求 GC 事件掩码，这些回调通常不会被 CLR 触发，仅满足纯虚接口契约。
CSKF_NOOP(UnmanagedToManagedTransition(FunctionID functionId, COR_PRF_TRANSITION_REASON reason))
CSKF_NOOP(ManagedToUnmanagedTransition(FunctionID functionId, COR_PRF_TRANSITION_REASON reason))
CSKF_NOOP(RuntimeSuspendStarted(COR_PRF_SUSPEND_REASON suspendReason))
CSKF_NOOP(RuntimeSuspendFinished())
CSKF_NOOP(RuntimeSuspendAborted())
CSKF_NOOP(RuntimeResumeStarted())
CSKF_NOOP(RuntimeResumeFinished())
CSKF_NOOP(RuntimeThreadSuspended(ThreadID threadId))
CSKF_NOOP(RuntimeThreadResumed(ThreadID threadId))
CSKF_NOOP(MovedReferences(ULONG cMovedObjectIDRanges, ObjectID oldObjectIDRangeStart[],
                         ObjectID newObjectIDRangeStart[], ULONG cObjectIDRangeLength[]))
CSKF_NOOP(ObjectAllocated(ObjectID objectId, ClassID classId))
CSKF_NOOP(ObjectsDestroyed(ULONG cObjectIDRanges, ObjectID objectIDRangeStart[],
                           ULONG cObjectIDRangeLength[]))
CSKF_NOOP(ObjectReferences(ObjectID objectId, ClassID classId, ULONG cObjectRefs,
                           ObjectID objectRefIds[]))

// 组 4：异常与 CLR 捕获器回调。
// 保留默认实现，避免异常路径上出现额外调用或阻塞。
CSKF_NOOP(ExceptionThrown(ObjectID exceptionObject))
CSKF_NOOP(ExceptionSearchCatcherFound(FunctionID functionId))
CSKF_NOOP(ExceptionOSHandlerEnter(UINT_PTR func))
CSKF_NOOP(ExceptionOSHandlerLeave(UINT_PTR func))
CSKF_NOOP(ExceptionUnwindFunctionEnter(FunctionID functionId))
CSKF_NOOP(ExceptionUnwindFunctionLeave())
CSKF_NOOP(ExceptionUnwindFinalizerEnter(FunctionID functionId))
CSKF_NOOP(ExceptionUnwindFinalizerLeave())
CSKF_NOOP(ExceptionUnwindThrown(ObjectID objectId))
CSKF_NOOP(ExceptionSearchStarted(ThreadID threadId))
CSKF_NOOP(ExceptionSearchFinished(ThreadID threadId, COR_PRF_EX_CLAUSE_STATE state))
CSKF_NOOP(ExceptionCLRCatcherFound())
CSKF_NOOP(ExceptionCLRCatcherExecute())

// 组 5：ICorProfilerCallback3 的附着入口；本骨架只支持启动前环境变量加载。
// InitializeForAttach 返回 E_FAIL 表示拒绝运行期附着，避免处理 pvClientData 生命周期。
STDMETHODIMP CskfProfiler::InitializeForAttach(IUnknown*, void*, UINT) { return E_FAIL; }
CSKF_NOOP(ProfilerAttachComplete())

#undef CSKF_NOOP
#endif  // CSKF_BUILD_PROFILER
```
条件：见卡头前提；签名须与 Windows SDK 10.0.22621 `corprof.h` 中 `ICorProfilerCallback3` 的纯虚声明逐项一致，否则类不可实例化。
检测/噪声：空回调不产生独立可观测行为，随目标进程的 JIT/GC/线程事件（CLR ETW）触发；本卡不记录这些事件。

### 8. Initialize 与事件掩码设置

本段实现 `ICorProfilerCallback::Initialize`：从 `IUnknown` 取得 `ICorProfilerInfo`，加载四层配置并设置 `COR_PRF_MONITOR_JIT_COMPILATION` 事件掩码，随后查询 `ICorProfilerInfo3` 并启动 detach 哨兵轮询线程。任何失败都记 `profiler.init.fail` 并返回 `E_FAIL`，CLR 据此静默忽略该 profiler 加载而不终止目标进程。

```cpp
// CLR分析器JITHook骨架.cpp 第 8/12 段：Initialize 与事件掩码设置
#if defined(CSKF_BUILD_PROFILER)
// Initialize：CLR 加载 profiler 后的入口；输入 pICorProfilerInfoUnk，输出 S_OK/E_FAIL。
// 失败分支：GUID 哨兵、配置错误、QI 失败或 SetEventMask 失败均返回 E_FAIL（CLR 忽略加载）。
STDMETHODIMP CskfProfiler::Initialize(IUnknown* pICorProfilerInfoUnk) {
    if (!pICorProfilerInfoUnk) return E_FAIL;
    // 先取 v1 接口：SetEventMask 与后续 GetFunctionInfo/GetModuleMetaData 都依赖它
    HRESULT hr = pICorProfilerInfoUnk->QueryInterface(IID_ICorProfilerInfo,
                                                      reinterpret_cast<void**>(&info_));
    if (FAILED(hr) || !info_) return E_FAIL;
    // 编译期 GUID 仍为全零哨兵时不注册任何回调，避免与 CORECLR_PROFILER 不匹配
    if (IsEqualGUID(CLSID_CskfLabProfiler, GUID_NULL)) {
        try { emitLog(kComponent, 3, "ERROR", "profiler.init.fail", 1,
                      "placeholder zero GUID; rebuild with uuidgen macros",
                      "E_ARG: CLSID_CskfLabProfiler is GUID_NULL"); }
        catch (...) { return E_FAIL; }
        return E_FAIL;
    }
    // 加载四层配置（CLI 层在 DLL 内不存在）；异常统一转 E_FAIL 而不向宿主抛异常
    try {
        resolveConfig(nullptr, cfg_);
    } catch (const CardError& e) {
        std::string err = std::string(e.shortCode) + ": " + e.detail;
        try { emitLog(kComponent, 3, "ERROR", "profiler.init.fail", e.code,
                      "config resolve failed", err.c_str()); } catch (...) {}
        return E_FAIL;
    } catch (...) {
        try { emitLog(kComponent, 3, "ERROR", "profiler.init.fail", 2,
                      "unexpected config exception", "E_INTERNAL: config"); } catch (...) {}
        return E_FAIL;
    }
    // 声明只关注 JIT 编译事件；不请求 GC/线程/异常掩码，减少回调面上的重入风险
    hr = info_->SetEventMask(COR_PRF_MONITOR_JIT_COMPILATION);
    if (FAILED(hr)) {
        try { emitLog(kComponent, 3, "ERROR", "profiler.init.fail", 3,
                      "SetEventMask failed", "E_VERIFY: COR_PRF_MONITOR_JIT_COMPILATION rejected"); }
        catch (...) {}
        return E_FAIL;
    }
    // ICorProfilerInfo3 提供 RequestProfilerDetach；不可用时仅禁用干净的进程内卸载
    hr = pICorProfilerInfoUnk->QueryInterface(IID_ICorProfilerInfo3,
                                              reinterpret_cast<void**>(&info3_));
    if (FAILED(hr)) info3_ = nullptr;
    // 停止事件供工作线程在 Shutdown/Detach 时退出，避免主线程等待超时
    stopEvent_ = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (stopEvent_) {
        DWORD tid = 0;
        worker_ = CreateThread(nullptr, 0, &CskfProfiler::detachWatcher,
                               static_cast<LPVOID>(this), 0, &tid);
        if (!worker_) { CloseHandle(stopEvent_); stopEvent_ = nullptr; }
    }
    // Initialize 返回 S_OK 才表示 CLR 接受 profiler；事件掩码已由 SetEventMask 生效
    emitLog(kComponent, 1, "INFO", "profiler.initialize", 0,
            "profiler initialized; event_mask=COR_PRF_MONITOR_JIT_COMPILATION");
    return S_OK;
}
#endif  // CSKF_BUILD_PROFILER
```
条件：见卡头前提；目标进程须在启动前带 `CORECLR_ENABLE_PROFILING=1` 与正确的 `CORECLR_PROFILER`/`CORECLR_PROFILER_PATH`；`Initialize` 返回的 `S_OK`/`E_FAIL` 是 CLR 判加载成败的唯一依据。
检测/噪声：成功时落 `profiler.initialize` 且目标进程出现 Sysmon 7 profiler DLL 加载与 CLR ETW `Loader` 关键字事件；失败返回 `E_FAIL` 时目标进程照常运行但无 JIT 回调，只留 `profiler.init.fail` 日志。

### 9. JITCompilationStarted 只读元数据与命中判定

本段实现清单行的核心调用链：`GetFunctionInfo` 取 `ClassID`/`ModuleID`/`mdToken`，`GetModuleMetaData` 取 `IMetaDataImport` 后用 `GetMethodProps` 取方法名，并以 `GetModuleInfo` 取模块名与 `<TARGET_ASSEMBLY>`/`<TARGET_METHOD>` 比较。回调内仅做只读查询与 `jit.match` 记录，不调用 `SetILFunctionBody` 或任何要求运行时挂起的 API，恒返回 `S_OK`。

```cpp
// CLR分析器JITHook骨架.cpp 第 9/12 段：JITCompilationStarted 只读元数据与命中判定
#if defined(CSKF_BUILD_PROFILER)
// MetaImportGuard：确保 IMetaDataImport 在所有提前返回分支上都被 Release。
// 输入 IMetaDataImport*；析构时释放；不抛异常。
class MetaImportGuard {
    IMetaDataImport* p_;
public:
    explicit MetaImportGuard(IMetaDataImport* p) : p_(p) {}
    ~MetaImportGuard() { if (p_) p_->Release(); }
    MetaImportGuard(const MetaImportGuard&) = delete;
    MetaImportGuard& operator=(const MetaImportGuard&) = delete;
};

// JITCompilationStarted：JIT 编译前回调；输入 functionId 与 fIsSafeToBlock，恒返回 S_OK。
// 失败分支：任一只读元数据查询失败只记 WARN，不阻断 CLR 编译，也不重入改状态 API。
STDMETHODIMP CskfProfiler::JITCompilationStarted(FunctionID functionId, BOOL fIsSafeToBlock) {
    // 重入互斥：同一线程或嵌套 JIT 再次进入时直接放过，避免并发写日志与计数器
    if (InterlockedCompareExchange(&inJit_, 1, 0) != 0) return S_OK;
    JitGuard guard(&inJit_);
    (void)fIsSafeToBlock;  // 本卡不阻塞 CLR，故不使用该「是否可安全阻塞」标志
    InterlockedIncrement64(reinterpret_cast<LONGLONG*>(&jitSeen_));
    if (!info_) return S_OK;
    // 第一步：FunctionID → ClassID / ModuleID / mdToken（mdMethodDef）
    ClassID classId = 0;
    ModuleID moduleId = 0;
    mdToken token = 0;
    HRESULT hr = info_->GetFunctionInfo(functionId, &classId, &moduleId, &token);
    if (FAILED(hr)) {
        emitLog(kComponent, 2, "WARN", "jit.info.fail", 3,
                "GetFunctionInfo failed; skip method", "E_VERIFY: GetFunctionInfo");
        return S_OK;
    }
    // 第二步：ModuleID → 模块名，用于与目标程序集/模块名比较
    AssemblyID asmId = 0;
    ULONG modFlags = 0;
    LPCWSTR wzModule = nullptr;
    ULONG cchModule = 0;
    hr = info_->GetModuleInfo(moduleId, &asmId, &modFlags, &wzModule, &cchModule);
    if (FAILED(hr) || !wzModule) {
        emitLog(kComponent, 2, "WARN", "jit.metadata.fail", 3,
                "GetModuleInfo failed; skip module", "E_VERIFY: GetModuleInfo");
        return S_OK;
    }
    // 第三步：ModuleID → IMetaDataImport（ofRead 只读打开，不请求写权限）
    IMetaDataImport* pImport = nullptr;
    hr = info_->GetModuleMetaData(moduleId, ofRead, IID_IMetaDataImport,
                                  reinterpret_cast<IUnknown**>(&pImport));
    if (FAILED(hr) || !pImport) {
        emitLog(kComponent, 2, "WARN", "jit.metadata.fail", 3,
                "GetModuleMetaData failed; skip method", "E_VERIFY: GetModuleMetaData");
        return S_OK;
    }
    MetaImportGuard importGuard(pImport);
    // 第四步：mdMethodDef → 方法名与签名；256 WCHAR 足以覆盖本靶场测试方法名
    mdTypeDef classToken = 0;
    WCHAR methodName[256] = {};
    ULONG cchMethod = 0;
    DWORD attrs = 0;
    PCCOR_SIGNATURE sig = nullptr;
    ULONG cbSig = 0;
    ULONG codeRva = 0;
    DWORD implFlags = 0;
    hr = pImport->GetMethodProps(static_cast<mdMethodDef>(token), &classToken,
                                 methodName, 256, &cchMethod, &attrs,
                                 &sig, &cbSig, &codeRva, &implFlags);
    if (FAILED(hr)) {
        emitLog(kComponent, 2, "WARN", "jit.metadata.fail", 3,
                "GetMethodProps failed; skip method", "E_VERIFY: GetMethodProps");
        return S_OK;
    }
    // 模块名可能含完整路径，提取最后一个分隔符之后的文件名做比较
    std::wstring moduleName(wzModule, cchModule ? cchModule - 1 : wcslen(wzModule));
    size_t slash = moduleName.find_last_of(L"\\/");
    std::wstring moduleFile = (slash == std::wstring::npos) ? moduleName : moduleName.substr(slash + 1);
    std::wstring wantAsm = utf8ToWide(cfg_.targetAssembly);
    std::wstring wantMethod = utf8ToWide(cfg_.targetMethod);
    // 命中判定：模块文件名与方法名均相等（不区分大小写）；未命中直接返回
    if (_wcsicmp(moduleFile.c_str(), wantAsm.c_str()) != 0 ||
        _wcsicmp(methodName, wantMethod.c_str()) != 0)
        return S_OK;
    InterlockedIncrement64(reinterpret_cast<LONGLONG*>(&jitMatched_));
    // 仅记录模块名、方法名与 mdToken，不输出 FunctionID 指针或绝对路径
    char msg[256] = {};
    std::snprintf(msg, sizeof(msg), "JIT hit: module=%s method=%s token=0x%08X (log only)",
                  wideToUtf8(moduleFile).c_str(), wideToUtf8(methodName).c_str(),
                  static_cast<unsigned>(token));
    emitLog(kComponent, 1, "INFO", "jit.match", 0, msg);
    // 方法体改写不在此骨架内实现；命中记录可供 R-C2X-170 的 SetILFunctionBody 流程衔接
    return S_OK;
}
#endif  // CSKF_BUILD_PROFILER
```
条件：见卡头前提；`<TARGET_ASSEMBLY>` 与 `GetModuleInfo` 返回的模块文件名匹配（含扩展名），`<TARGET_METHOD>` 与 `GetMethodProps` 的方法名匹配；目标方法须实际触发 JIT 且未被内联。
检测/噪声：`jit.match` 仅是本 DLL 自产日志，不是系统遥测；CLR ETW `JIT` 关键字会在目标方法首次编译时产生 JIT 事件，Sysmon 7 的 profiler DLL 加载是先决伴随现象。

### 10. detach 轮询线程、Shutdown 与卸载收尾

本段实现 `RequestProfilerDetach` 的安全调用位置：独立工作线程每 500 ms 检查 `<LOG_FILE>.detach` 哨兵文件，出现后调用 `ICorProfilerInfo3::RequestProfilerDetach(kDetachWaitMs)`；`ProfilerDetachSucceeded` 与 `Shutdown` 通过幂等 `finish()` 关闭日志、等待线程、释放接口指针，使 `DllCanUnloadNow` 可返回 `S_OK`。

```cpp
// CLR分析器JITHook骨架.cpp 第 10/12 段：detach 轮询线程、Shutdown 与卸载收尾
#if defined(CSKF_BUILD_PROFILER)
// detachWatcher：工作线程过程；输入 this，输出线程退出码 0。
// 循环等待 stopEvent_ 或哨兵文件；哨兵出现即调用 RequestDetach 并结束线程。
DWORD WINAPI CskfProfiler::detachWatcher(LPVOID context) {
    CskfProfiler* self = static_cast<CskfProfiler*>(context);
    if (!self) return 0;
    // 哨兵路径为 <LOG_FILE>.detach：不新增配置项，也不修改注册表或目标进程参数
    std::wstring sentinel = utf8ToWide(self->cfg_.logFile) + L".detach";
    for (;;) {
        // 带超时的等待使线程能响应 Shutdown；超时返回 WAIT_TIMEOUT 时检查哨兵
        if (WaitForSingleObject(self->stopEvent_, kDetachPollMs) == WAIT_OBJECT_0) break;
        if (GetFileAttributesW(sentinel.c_str()) != INVALID_FILE_ATTRIBUTES) {
            self->RequestDetach();
            break;
        }
    }
    return 0;
}

// RequestDetach：从非回调线程发起 ICorProfilerInfo3::RequestProfilerDetach。
// 输入无；无返回值；info3_ 为空时记 WARN 并保持 profiler 常驻至进程退出。
void CskfProfiler::RequestDetach() {
    if (!info3_) {
        emitLog(kComponent, 2, "WARN", "profiler.detach.unavailable", 3,
                "ICorProfilerInfo3 unavailable; detach skipped", "E_VERIFY: no ICorProfilerInfo3");
        return;
    }
    // kDetachWaitMs 是预期完成上限；CLR 仍可能延迟到所有回调退出后才真正分离
    HRESULT hr = info3_->RequestProfilerDetach(kDetachWaitMs);
    if (SUCCEEDED(hr))
        emitLog(kComponent, 1, "INFO", "profiler.detach.request", 0,
                "RequestProfilerDetach called from worker thread");
    else
        emitLog(kComponent, 2, "WARN", "profiler.detach.request", 3,
                "RequestProfilerDetach rejected", "E_VERIFY: RequestProfilerDetach failed");
}

// ProfilerDetachSucceeded：CLR 确认分离完成；设置标志、记日志并做幂等清理。
STDMETHODIMP CskfProfiler::ProfilerDetachSucceeded() {
    InterlockedExchange(&detached_, 1);
    emitLog(kComponent, 1, "INFO", "profiler.detach.ok", 0,
            "profiler detached; DllCanUnloadNow may return S_OK");
    finish();
    return S_OK;
}

// Shutdown：目标进程 CLR 关闭时回调；记日志并清理，不再发起 detach。
STDMETHODIMP CskfProfiler::Shutdown() {
    emitLog(kComponent, 1, "INFO", "profiler.shutdown", 0, "CLR shutdown");
    finish();
    return S_OK;
}

// finish：关闭日志、通知并等待工作线程、释放 ICorProfilerInfo 接口；幂等。
// 不在 DllMain 内调用，避免 mutex 与 loader lock 形成死锁。
void CskfProfiler::finish() {
    if (InterlockedExchange(&finished_, 1) != 0) return;
    // 先置停止事件；若工作线程正在 RequestDetach，最多等待 2 秒避免挂住 CLR 关闭
    if (stopEvent_) SetEvent(stopEvent_);
    if (worker_ && worker_ != GetCurrentThread())
        WaitForSingleObject(worker_, 2000);
    if (worker_) { CloseHandle(worker_); worker_ = nullptr; }
    if (stopEvent_) { CloseHandle(stopEvent_); stopEvent_ = nullptr; }
    // 释放顺序：先 v3 再 v1，之后安全关闭日志文件
    if (info3_) { info3_->Release(); info3_ = nullptr; }
    if (info_) { info_->Release(); info_ = nullptr; }
    closeLog();
}
#endif  // CSKF_BUILD_PROFILER
```
条件：见卡头前提；detach 只由独立工作线程在哨兵文件出现后发起，禁止在 `JITCompilationStarted` 等回调内调用；`DllCanUnloadNow` 依赖引用计数与 `LockServer` 锁计数归零。
检测/噪声：哨兵文件创建是本机文件系统行为（Sysmon 11 FileCreate）；`profiler.detach.request`/`profiler.detach.ok` 日志标记分离阶段，CLR ETW `Loader` 关键字可交叉核对 profiler 模块卸载。

### 11. 启动器 PE 校验、目标解析与环境块构造

本段实现启动器侧的前置校验与子进程环境块构造：`IsPe64File` 校验 profiler DLL 为 PE32+ x64，`ResolveTargetExecutable` 解析 `<TARGET_PROCESS>`，`EnvBlock` 复制当前环境并写入两组 profiler 变量（`CORECLR_*` 与 `COR_*`）。环境变量只写入新建子进程的 `lpEnvironment`，不修改当前进程或系统环境。

```cpp
// CLR分析器JITHook骨架.cpp 第 11/12 段：启动器 PE 校验、目标解析与环境块构造
#if defined(CSKF_BUILD_LAUNCHER) && defined(CSKF_BUILD_PROFILER)
#error "Define exactly one of CSKF_BUILD_PROFILER or CSKF_BUILD_LAUNCHER"
#endif
#if defined(CSKF_BUILD_LAUNCHER)

// IsPe64File：读取 DOS/PE 头，校验 MZ、PE\0\0 与 IMAGE_FILE_MACHINE_AMD64。
// 输入 UTF-8 路径；输出 true 表示 x64 PE；任一检查失败或文件不可读返回 false。
bool IsPe64File(const std::string& path) {
    std::wstring wpath = utf8ToWide(path);
    HANDLE h = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    IMAGE_DOS_HEADER dos{};
    DWORD got = 0;
    bool ok = false;
    // 限制 e_lfanew 上界，避免畸形文件触发异常大的文件指针偏移
    if (ReadFile(h, &dos, sizeof(dos), &got, nullptr) && got == sizeof(dos) &&
        dos.e_magic == IMAGE_DOS_SIGNATURE && dos.e_lfanew > 0 &&
        static_cast<DWORD>(dos.e_lfanew) < 0x100000) {
        IMAGE_NT_HEADERS64 nt{};
        DWORD pos = SetFilePointer(h, dos.e_lfanew, nullptr, FILE_BEGIN);
        // PE 签名与 Machine 字段共同确认是 x64 映像，避免 32 位 DLL 被 CLR 静默忽略
        if (pos != INVALID_SET_FILE_POINTER &&
            ReadFile(h, &nt, sizeof(nt), &got, nullptr) && got == sizeof(nt) &&
            nt.Signature == IMAGE_NT_SIGNATURE &&
            nt.FileHeader.Machine == IMAGE_FILE_MACHINE_AMD64) ok = true;
    }
    CloseHandle(h);
    return ok;
}

// ResolveTargetExecutable：用 SearchPathW 按当前目录与 PATH 解析目标可执行文件路径。
// 输入目标名或绝对路径；输出完整路径；未找到返回空串（不抛异常）。
std::wstring ResolveTargetExecutable(const std::string& spec) {
    std::wstring wspec = utf8ToWide(spec);
    DWORD need = SearchPathW(nullptr, wspec.c_str(), nullptr, 0, nullptr, nullptr);
    if (need == 0) return L"";
    std::vector<wchar_t> buf(need + 1, L'\0');
    DWORD got = SearchPathW(nullptr, wspec.c_str(), nullptr, static_cast<DWORD>(buf.size()),
                            buf.data(), nullptr);
    return (got > 0 && got < buf.size()) ? std::wstring(buf.data()) : L"";
}

// EnvBlock：可复制当前环境并以大小写不敏感方式更新/追加变量的双 NUL 块构造器。
// CreateProcessW 使用 CREATE_UNICODE_ENVIRONMENT 时直接消费 build() 的结果。
class EnvBlock {
    std::vector<std::pair<std::wstring, std::wstring>> entries_;
public:
    EnvBlock() {
        // GetEnvironmentStringsW 返回 "NAME=VALUE\0NAME=VALUE\0\0" 连续块
        LPWCH raw = GetEnvironmentStringsW();
        if (!raw) return;
        for (LPWCH p = raw; *p; ) {
            std::wstring kv(p);
            size_t eq = kv.find(L'=');
            if (eq != std::wstring::npos)
                entries_.emplace_back(kv.substr(0, eq), kv.substr(eq + 1));
            p += kv.size() + 1;  // 跳过当前 NUL 终止符
        }
        FreeEnvironmentStringsW(raw);
    }
    // set：变量名不区分大小写；已存在则替换值，否则追加新项。
    void set(const std::wstring& name, const std::wstring& value) {
        for (auto& kv : entries_)
            if (_wcsicmp(kv.first.c_str(), name.c_str()) == 0) { kv.second = value; return; }
        entries_.emplace_back(name, value);
    }
    // build：拼接为双 NUL 结尾的 UTF-16 环境块；末尾额外 NUL 由 vector 初始化保证。
    std::vector<wchar_t> build() const {
        size_t total = 1;
        for (const auto& kv : entries_) total += kv.first.size() + 1 + kv.second.size() + 1;
        std::vector<wchar_t> out(total, L'\0');
        size_t pos = 0;
        // 每项写 "NAME=VALUE\0"，全部写完后 out[pos] 仍是 NUL，形成双 NUL 结尾
        for (const auto& kv : entries_) {
            std::wstring kvText = kv.first + L"=" + kv.second;
            std::memcpy(&out[pos], kvText.c_str(), (kvText.size() + 1) * sizeof(wchar_t));
            pos += kvText.size() + 1;
        }
        out[pos] = L'\0';
        return out;
    }
};
```
条件：见卡头前提；`<PROFILER_DLL>` 须为已构建的 x64 profiler DLL；`<TARGET_PROCESS>` 只接受单个可执行名或路径（不解析附加命令行参数）。
检测/噪声：本段不启动进程、不写注册表或系统环境；仅读取 DLL PE 头与目标路径，可能产生 Sysmon 11 文件读取事件。

### 12. 启动器命令行、自检、进程创建与异常出口

本段完成启动器 `main`：解析命令行并按优先级合并配置，`--selftest` 只做只读校验不启动进程，正常模式构造含 `CORECLR_*`/`COR_*` 与 `CSKF_*` 的环境块并 `CreateProcessW` 启动自建目标进程。`CardError` 与未预期异常统一写 `fatal` JSONL 并返回 D02 退出码 0–4。

```cpp
// CLR分析器JITHook骨架.cpp 第 12/12 段：启动器命令行、自检、进程创建与异常出口
#if defined(CSKF_BUILD_LAUNCHER)
// takeOption：从 argv[i] 取选项值，支持 --opt=value 与 --opt value；缺值抛 E_ARG(1)。
std::string takeOption(int argc, char** argv, int& i, const char* name) {
    std::string a = argv[i];
    size_t n = std::strlen(name);
    if (a.size() > n && a.compare(0, n, name) == 0 && a[n] == '=') return a.substr(n + 1);
    if (i + 1 < argc) return argv[++i];
    throw CardError(1, "E_ARG", (std::string(name) + " requires a value").c_str());
}

// parseCli：解析本卡选项；未知参数抛 E_ARG(1)，--help 提前置位。
// 输入 argc/argv 与 CliOptions&；输出填充后的 cli；无返回值。
void parseCli(int argc, char** argv, CliOptions& cli) {
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help") { cli.help = true; return; }
        if (a == "--selftest") { cli.selftest = true; continue; }
        if (a.rfind("--config", 0) == 0) cli.configPath = takeOption(argc, argv, i, "--config");
        else if (a.rfind("--log-file", 0) == 0) cli.logFile = takeOption(argc, argv, i, "--log-file");
        else if (a.rfind("--log-level", 0) == 0) cli.logLevel = takeOption(argc, argv, i, "--log-level");
        else if (a.rfind("--dll-path", 0) == 0) cli.profilerDll = takeOption(argc, argv, i, "--dll-path");
        else if (a.rfind("--profiler-guid", 0) == 0) cli.profilerGuid = takeOption(argc, argv, i, "--profiler-guid");
        else if (a.rfind("--target-assembly", 0) == 0) cli.targetAssembly = takeOption(argc, argv, i, "--target-assembly");
        else if (a.rfind("--target-method", 0) == 0) cli.targetMethod = takeOption(argc, argv, i, "--target-method");
        else if (a.rfind("--target-process", 0) == 0) cli.targetProcess = takeOption(argc, argv, i, "--target-process");
        else throw CardError(1, "E_ARG", "unknown command line option");
    }
}

// printHelp：输出用法与四层配置来源；只写 stdout，不解析配置、不写日志。
void printHelp() {
    std::printf("usage: CLRProfilerLauncher.exe [--config <path>] [--selftest]\n"
                "  [--profiler-guid {GUID}] [--dll-path <pe64.dll>]\n"
                "  [--target-assembly <name.dll>] [--target-method <name>]\n"
                "  [--target-process <exe>] [--log-file <path>] [--log-level <LEVEL>]\n"
                "config precedence: CLI > CSKF_* env > JSON > compile-time macros\n");
}

// runSelftest：只读核对配置、GUID、PE32+ 头与目标可执行文件；不启动进程。
// 输入 CliOptions&；输出 0；失败抛 E_ARG/E_JSON/E_PERM。
int runSelftest(const CliOptions& cli) {
    Config cfg;
    resolveConfig(&cli, cfg);
    GUID g{};
    parseGuid(cfg.profilerGuid, g);
    if (!IsPe64File(cfg.profilerDll))
        throw CardError(1, "E_ARG", "profiler DLL is not a PE32+ x64 image");
    if (ResolveTargetExecutable(cfg.targetProcess).empty())
        throw CardError(1, "E_ARG", "target executable not found");
    wchar_t wguid[64] = {};
    StringFromGUID2(g, wguid, 64);
    std::printf("selftest ok: guid=%s dll=pe64 target_resolved=1 no_launch=1\n",
                wideToUtf8(wguid).c_str());
    emitLog(kComponent, 1, "INFO", "launcher.selftest", 0,
            "selftest passed; no process launched");
    return 0;
}

// runLaunch：构造子进程环境并启动目标进程，等待退出后返回 0。
// 输入 CliOptions&；输出 0；配置/PE/权限错误抛对应 CardError。
int runLaunch(const CliOptions& cli) {
    Config cfg;
    resolveConfig(&cli, cfg);
    GUID g{};
    parseGuid(cfg.profilerGuid, g);
    if (!IsPe64File(cfg.profilerDll))
        throw CardError(1, "E_ARG", "profiler DLL is not a PE32+ x64 image");
    std::wstring target = ResolveTargetExecutable(cfg.targetProcess);
    if (target.empty()) throw CardError(1, "E_ARG", "target executable not found");
    // StringFromGUID2 返回带花括号的 {XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX}，直接用于 CORECLR_PROFILER
    wchar_t guidText[64] = {};
    StringFromGUID2(g, guidText, 64);
    std::wstring profilerVal(guidText);
    std::wstring dllVal = utf8ToWide(cfg.profilerDll);
    // 同时写 .NET Core 与 .NET Framework 两组变量，由目标进程运行时读取对应一组
    EnvBlock env;
    env.set(L"CORECLR_ENABLE_PROFILING", L"1");
    env.set(L"CORECLR_PROFILER", profilerVal);
    env.set(L"CORECLR_PROFILER_PATH", dllVal);
    env.set(L"COR_ENABLE_PROFILING", L"1");
    env.set(L"COR_PROFILER", profilerVal);
    env.set(L"COR_PROFILER_PATH", dllVal);
    // 透传合并后的 CSKF_* 值，使目标进程内 profiler DLL 与启动器采用同一配置
    if (!cli.configPath.empty()) env.set(L"CSKF_CONFIG", utf8ToWide(cli.configPath));
    env.set(L"CSKF_LOG_FILE", utf8ToWide(cfg.logFile));
    env.set(L"CSKF_LOG_LEVEL", utf8ToWide(cfg.logLevel));
    env.set(L"CSKF_DLL_PATH", dllVal);
    env.set(L"CSKF_PROFILER_GUID", utf8ToWide(cfg.profilerGuid));
    env.set(L"CSKF_TARGET_ASSEMBLY", utf8ToWide(cfg.targetAssembly));
    env.set(L"CSKF_TARGET_METHOD", utf8ToWide(cfg.targetMethod));
    env.set(L"CSKF_TARGET_PROCESS", utf8ToWide(cfg.targetProcess));
    auto envBuf = env.build();
    // CreateProcessW 要求 lpCommandLine 可写；以解析后的完整路径作为命令行
    std::vector<wchar_t> cmdLine(target.begin(), target.end());
    cmdLine.push_back(L'\0');
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    BOOL ok = CreateProcessW(target.c_str(), cmdLine.data(), nullptr, nullptr, FALSE,
                             CREATE_UNICODE_ENVIRONMENT | CREATE_NEW_PROCESS_GROUP,
                             envBuf.data(), nullptr, &si, &pi);
    if (!ok) {
        DWORD err = GetLastError();
        int code = (err == ERROR_ACCESS_DENIED) ? 4 : 2;
        throw CardError(code, code == 4 ? "E_PERM" : "E_INTERNAL",
                        "CreateProcessW failed");
    }
    emitLog(kComponent, 1, "INFO", "launcher.process.start", 0,
            "target started with profiler environment");
    // 等待自建靶场进程自然退出；退出码只记录，不据此把目标业务失败当作启动器失败
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD exitCode = 0;
    GetExitCodeProcess(pi.hProcess, &exitCode);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    char msg[128] = {};
    std::snprintf(msg, sizeof(msg), "target process exited: exit_code=%lu",
                  static_cast<unsigned long>(exitCode));
    emitLog(kComponent, 1, "INFO", "launcher.process.exit", 0, msg);
    return 0;
}

// main：启动器入口；分层捕获 CardError/std::exception/未知异常，统一写 fatal 与退出码 0–4。
int main(int argc, char** argv) {
    CliOptions cli;
    try {
        parseCli(argc, argv, cli);
        if (cli.help) { printHelp(); return 0; }
        int rc = cli.selftest ? runSelftest(cli) : runLaunch(cli);
        closeLog();
        return rc;
    } catch (const CardError& e) {
        std::string err = std::string(e.shortCode) + ": " + e.detail;
        try { emitLog(kComponent, 3, "ERROR", "fatal", e.code, "aborted", err.c_str()); }
        catch (...) {}
        closeLog();
        std::fprintf(stderr, "self-check failed [%s]: %s\n", e.shortCode, e.detail.c_str());
        return e.code;
    } catch (const std::exception& e) {
        try { emitLog(kComponent, 3, "ERROR", "fatal", 2, "aborted: unexpected exception",
                      (std::string("E_INTERNAL: ") + typeid(e).name()).c_str()); }
        catch (...) {}
        closeLog();
        return 2;
    } catch (...) {
        try { emitLog(kComponent, 3, "ERROR", "fatal", 2, "aborted: unknown exception",
                      "E_INTERNAL: unknown"); }
        catch (...) {}
        closeLog();
        return 2;
    }
}
#endif  // CSKF_BUILD_LAUNCHER
```
条件：见卡头前提；`--selftest` 不启动进程、不写系统环境或注册表；`typeid(e).name()` 需要 `<typeinfo>`（由 `<exception>` 间接引入，MSVC 下可用；若在严格配置下编译失败，补 `#include <typeinfo>`）。
检测/噪声：正常启动产生 Sysmon 1（`ProcessCreate`：启动器 `CommandLine`、`ParentImage`，以及目标进程 `ParentImage` 为启动器）与目标进程环境块中的 `CORECLR_ENABLE_PROFILING`/`CORECLR_PROFILER_PATH`；`fatal` 日志仅含短码与简短原因，不含 GUID 之外的凭据或配置原文。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 / 返回值 | 短码与日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法与四层配置优先级，不读配置、不写日志 | 0 | `E_OK` |
| `--selftest` | 合并配置、校验 GUID 非全零、检查 `<PROFILER_DLL>` 为 PE32+ x64、解析 `<TARGET_PROCESS>`；不启动进程、不设系统环境 | 0 | `E_OK`（`config.loaded`、`launcher.selftest`） |
| 正常启动 + JIT 命中 | 目标进程带 `CORECLR_*`/`COR_*` 环境启动 → CLR 加载 profiler DLL → `Initialize` 设 `COR_PRF_MONITOR_JIT_COMPILATION` → `JITCompilationStarted` 命中 `<TARGET_ASSEMBLY>`/`<TARGET_METHOD>` 并只写 `jit.match` → 哨兵出现后工作线程请求 detach → 进程退出 | 启动器 0 | `E_OK`（`profiler.initialize`、`jit.match`、`profiler.detach.request`、`profiler.detach.ok`、`launcher.process.exit`） |
| `<PROFILER_GUID>` 全零哨兵或格式非法 | 启动器在合并校验阶段拒绝；若 DLL 以全零宏编译，`Initialize` 直接返回 `E_FAIL` | 1 / DLL `E_FAIL` | `E_ARG`（`fatal` / `profiler.init.fail`） |
| DLL 编译期 GUID 与 `CORECLR_PROFILER` 不一致 | CLR 按 CLSID 调 `DllGetClassObject` 得 `CLASS_E_CLASSNOTAVAILABLE`，忽略 profiler 加载，目标进程照常运行且无回调 | 启动器 0（无命中） | 无 `profiler.initialize`；需比对环境块 GUID 与 DLL 宏 |
| `Initialize` 返回 `E_FAIL`（配置错、`SetEventMask` 失败、`QueryInterface` 失败） | CLR 静默忽略该 profiler 加载，不报错、不终止目标进程；这是清单行强调的失败分支 | DLL `E_FAIL` | `E_VERIFY`/`E_ARG`/`E_PERM`（`profiler.init.fail`） |
| 在 `JITCompilationStarted` 内调用 `RequestProfilerDetach`、`SetEventMask` 或阻塞等待 | 可能死锁或被 CLR 拒绝；本卡以 `InterlockedCompareExchange` 防重入，并把 detach 放到独立工作线程，回调内仅只读元数据 | 不触发（设计规避） | 若外部改码引入，`jit.info.fail` 或目标进程挂起，无稳定错误码 |
| `<PROFILER_DLL>` 为 32 位 DLL、缺失或非 PE | `--selftest` 与启动前的 `IsPe64File` 拒绝；若绕过校验强设环境变量，CLR 加载失败并静默忽略 | 1 | `E_ARG`（`fatal`） |
| 进程启动后才设置 `CORECLR_*` 环境变量 | 目标进程已在启动时读取环境；profiler 不加载，无回调 | 启动器 0（无命中） | 无 `profiler.initialize`；需重启目标进程 |
| 目标方法已 JIT、在 NGen/ReadyToRun 缓存中或被内联 | 不再产生 `JITCompilationStarted` 命中；`JITInlining` 在本骨架为空实现；需 ReJIT 能力时转 R-C2X-170 | 0（无命中） | 仅 `profiler.initialize`，无 `jit.match` |
| `GetFunctionInfo`/`GetModuleInfo`/`GetModuleMetaData`/`GetMethodProps` 任一失败 | 记一条 `WARN` 并跳过该方法，恒返回 `S_OK`，不阻断 CLR 编译 | 0（回调内） | `E_VERIFY`（`jit.info.fail` / `jit.metadata.fail`） |
| 显式 `--config` 不存在、JSON 语法/BOM/重复键/超 1 MiB、字段非字符串 | 按 D02 第 3.2 节分层拒绝，不启动目标进程 | 1 或 3 | `E_ARG` / `E_JSON` / `E_VERIFY`（`fatal`） |
| 配置文件、日志文件或 `CreateProcessW` 被拒 | 权限错误退出 4；其他创建失败退出 2 | 4 或 2 | `E_PERM` / `E_INTERNAL`（`fatal`） |

## 对应检测观测

以下观测点按清单行与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md) 整理；本卡只做文档核对，**未在实际 Windows 主机采集事件**，Sysmon 事件号与字段以目标版本 manifest 为准，规则名与阈值**写卡时回填**。

- **进程环境块与父进程命令行**：启动器在 `CreateProcessW` 时把 `CORECLR_ENABLE_PROFILING=1`、`CORECLR_PROFILER={<PROFILER_GUID>}`、`CORECLR_PROFILER_PATH=<PROFILER_DLL>` 以及 `COR_ENABLE_PROFILING`、`COR_PROFILER`、`COR_PROFILER_PATH` 写进目标子进程环境块。Sysmon 1（`ProcessCreate`）的父进程命令行可暴露启动器参数（如 `--dll-path`、`--profiler-guid`），目标进程的环境块需由 EDR 进程环境采集、Sysmon 1 的扩展环境字段（若已启用）或实时 PEB 读取取得；仅看 `CommandLine` 会漏掉由脚本或父进程预设环境变量的加载方式。同一 GUID 同时出现在 `CORECLR_PROFILER` 与 `COR_PROFILER` 是本卡启动器的固定形态，可作靶场基线特征，但并非通用恶意特征。
- **Sysmon 7 模块加载与签名/路径**：`CORECLR_PROFILER_PATH` 指向的 DLL 被 CLR `LoadLibraryW` 载入目标进程，产生 Sysmon 7（`ImageLoaded`：`Image`、`ImageLoaded`、`Signed`、`Signature`、`SignatureStatus`、`Hashes`）。重点字段是 `ImageLoaded` 指向未签名 profiler 模块且路径不在 `%SystemRoot%\System32` 等系统目录（如用户可写目录或临时目录），并结合目标进程为 `.NET` 运行时（`dotnet.exe`、`w3wp.exe`、自建托管 exe）判定。误报面：合法 APM、性能剖析器、覆盖率工具与调试器同样按该机制加载；需与签名、父进程、文件创建链和业务变更记录关联，不能单凭 Sysmon 7 定性。
- **CLR ETW `Loader` 与 `JIT` 关键字**：Microsoft-Windows-DotNETRuntime provider 的 `Loader` 关键字记录程序集/模块加载与 profiler 附加相关事件，`JIT` 关键字记录方法 JIT 编译（`MethodJittingStarted`/`MethodLoadVerbose` 等，具体事件名随 .NET Framework 与 .NET Core 版本差异）；在靶场中可观测到 profiler DLL 加载后目标方法首次 JIT 的时间邻近关系。ETW 采集需相应权限与会话配置；本卡未实测事件字段名，规则名与阈值**写卡时回填**。
- **文件与注册表伴随事件**：`DllRegisterServer` 执行时写 `HKCR\CLSID\{<PROFILER_GUID>}\InprocServer32`（`ThreadingModel=Both`），对应 Sysmon 12/13/14（视配置开启的注册表事件类型）；profiler DLL 与启动器落地对应 Sysmon 11（`FileCreate`），detach 哨兵 `<LOG_FILE>.detach` 亦为 Sysmon 11 事件。环境变量直载路径不要求注册表注册，因此「无注册表事件」不能排除 profiler 加载。
- **ATT&CK 映射与边界**：清单行给出 `T1574`（Hijack Execution Flow，环境变量/COM 注册与进程内库加载形态，<https://attack.mitre.org/techniques/T1574/>）与 `T1620`（Reflective Code Loading，<https://attack.mitre.org/techniques/T1620/>；本卡只加载磁盘 DLL，不反射加载内存程序集，T1620 作为该族后续改写能力的关联技术标记）。库内该卡专属检测规则条目与具体规则名**写卡时回填**；规则目录见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)。

## 清理与回滚

本卡未在编写环境编译、注册或运行目标进程；下列步骤用于隔离靶场实操后的恢复，涉及文件、注册表与环境变量：

- **分离 profiler**：创建 `<LOG_FILE>.detach` 哨兵触发独立工作线程调用 `RequestProfilerDetach`，核对日志出现 `profiler.detach.request` 与 `profiler.detach.ok`；若目标进程已退出或 detach 未成功，直接结束自建靶场进程或回滚测试虚拟机快照。不要在 `JITCompilationStarted` 回调内发起 detach。
- **注销 COM 注册项**：仅在隔离机执行过 `regsvr32 CLRProfiler.dll` 时，用 `regsvr32 /u CLRProfiler.dll` 或 `DllUnregisterServer` 删除 `HKCR\CLSID\{<PROFILER_GUID>}`；修改前先导出相关注册表项备份；若使用 `regsvr32` 写入过系统级项，复验 `reg query HKCR\CLSID\{<PROFILER_GUID>}` 返回「找不到指定的键」。仅用环境变量直载时本项可跳过。
- **删除测试产物**：删除编译产物 `CLRProfiler.dll`、`CLRProfilerLauncher.exe`、`*.obj`、临时 `cskf.json`、`<LOG_FILE>` 与 `<LOG_FILE>.detach` 哨兵；核对仓库只保留本卡 Markdown，无二进制、日志或临时配置残留。
- **恢复环境变量与采集配置**：清除启动器所在 shell 的 `CSKF_*` 变量（Bash `unset CSKF_CONFIG CSKF_LOG_FILE CSKF_PROFILER_GUID ...`；PowerShell `Remove-Item Env:CSKF_*`），并核对 `Get-ChildItem Env:CSKF_*` 为空；若为实验调整过 Sysmon 配置或启动过 CLR ETW 会话，用测试前备份恢复并停止自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验目标进程的环境块不再含 `CORECLR_ENABLE_PROFILING`/`CORECLR_PROFILER_PATH`。
- **复验方法**：`CLRProfilerLauncher.exe --selftest` 退出 0 仅表示配置与 PE 校验通过，不代表 profiler 已加载；实际复验需确认目标进程无残留、profiler DLL 文件已删除、`HKCR\CLSID\{<PROFILER_GUID>}` 不存在且日志中最后一条为 `profiler.detach.ok` 或 `profiler.shutdown`。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-169 需求行与 R-C2X-170 衔接）、[控制通道与远程任务代码卡 README](../README.md)（代码卡目录用途；本次按限制只写卡文件，未改 README 与交接表）。
- [C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)、[C2流量与协议特征/机制与源码拆解.md](../../C2流量与协议特征/机制与源码拆解.md)：控制通道与代码执行检测观测背景。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)：事件字段、规则方向与规则命名落点。

### 官方文档与标准（取得日期 2026-12-23；仅据公开文档核对，未实机抓包或采集）

| 标题 | 发布者 | 原始地址 | 版本/范围 | 许可 |
| --- | --- | --- | --- | --- |
| ICorProfilerCallback Interface / ICorProfilerCallback3 Interface | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilercallback-interface> ；<https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilercallback3-interface> | .NET Framework 4.8 与 .NET 6/8 兼容的 COM 回调契约 | 文档 CC BY 4.0 |
| ICorProfilerInfo::SetEventMask / GetFunctionInfo / GetModuleMetaData | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerinfo-seteventmask-method> ；<https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerinfo-getfunctioninfo-method> ；<https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerinfo-getmodulemetadata-method> | `COR_PRF_MONITOR_JIT_COMPILATION`、`mdMethodDef`、`ofRead` 与 `IID_IMetaDataImport` | 文档 CC BY 4.0 |
| ICorProfilerInfo3::RequestProfilerDetach Method | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/icorprofilerinfo3-requestprofilerdetach-method> | 须在非回调线程调用，配合 `ProfilerDetachSucceeded` 与 `DllCanUnloadNow` | 文档 CC BY 4.0 |
| IMetaDataImport::GetMethodProps Method | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/metadata/imetadataimport-getmethodprops-method> | `mdMethodDef` → 方法名与签名 | 文档 CC BY 4.0 |
| Profiling Environment Variables（.NET Core / .NET Framework） | Microsoft | <https://learn.microsoft.com/en-us/dotnet/core/runtime-config/profiler> ；<https://learn.microsoft.com/en-us/dotnet/framework/unmanaged-api/profiling/setting-the-profiling-environment> | `CORECLR_ENABLE_PROFILING`/`CORECLR_PROFILER`/`CORECLR_PROFILER_PATH` 与 `COR_*` | 文档 CC BY 4.0 |
| Windows SDK 10.0.22621 / MSVC 19.3x | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads-archive> ；<https://visualstudio.microsoft.com/vs/> | `corprof.h`、`corguids.lib`、VS 2022 x64 工具集（D02 第 8 节基线） | 官方文档与工具许可见对应页面 |
| Sysmon Event ID 1 / 7 / 11 / 12–14 | Microsoft | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | `ProcessCreate`、`ImageLoaded`、`FileCreate`、`Registry*` 字段 | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1574 Hijack Execution Flow；T1620 Reflective Code Loading | The MITRE Corporation | <https://attack.mitre.org/techniques/T1574/> ；<https://attack.mitre.org/techniques/T1620/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、GUID 格式、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。示例中的 `00000000-0000-0000-0000-000000000000`、`C:\lab\profiler\CLRProfiler.dll`、`LabTarget.dll`、`Run`、`dotnet`、`127.0.0.1` 等均为隔离靶场占位或虚构值，不含真实 C2 地址、令牌、凭据、密钥与真实恶意代码。

取得日期：2026-12-23。
