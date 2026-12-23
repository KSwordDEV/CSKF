# Ekko 变体：ROP/NtContinue sleep mask（R-C2X-216）
语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`advapi32.dll`（`SystemFunction032` 运行时解析）、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；无需跨进程权限；`ntdll.dll` 位于 System32，目标区为本进程已提交 `MEM_PRIVATE` 可执行页且不与栈/CONTEXT/映像/密钥区重叠 ｜ 动作：`CreateEventW` 建事件、`CreateTimerQueueTimer(WT_EXECUTEINTIMERTHREAD)` 回调内 `RtlCaptureContext(&savedCtx)` → `GetModuleHandleA(NULL)` 取 ImageBase/SizeOfImage 构造 USTRING → 预置 6 份 ROP CONTEXT（RopProtRW/RopMemEnc/RopDelay/RopMemDec/RopProtRX/RopSetEvt）→ 依次 `NtContinue(&ropCtx, FALSE)` 驱动链，`SystemFunction032` 以 `USTRING Key{Length=16, Buffer=<RC4_KEY>}` 加密/解密、`WaitForSingleObjectEx(hEvent, <SLEEP_MS>, FALSE)` 等待、`NtSetEvent` 置完成，链尾 `NtContinue(&savedCtx, FALSE)` 恢复执行 ｜ 占位符：`<SLEEP_MS>`、`<RC4_KEY>`、`<IMAGE_BASE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-216，给出 Ekko 变体「ROP/NtContinue sleep mask」的完整可编译 C++17 单文件教学实现，源文件保存为 `Ekko变体NtContinue睡眠掩码.cpp`（UTF-8 无 BOM）。卡面向防守方与学习者，用于在**自有隔离靶场进程**内复现该机制的组成、运行条件与检测观测：用 `CreateEventW` 建同步事件、`CreateTimerQueueTimer` 的 `WT_EXECUTEINTIMERTHREAD` 计时器线程回调捕获 `CONTEXT`，由 `GetModuleHandleA(NULL)` 得到的映像基址与 `SizeOfImage` 构造 `USTRING`，再预置 6 份 ROP `CONTEXT`，依次 `NtContinue(&ropCtx, FALSE)` 完成「改保护为 `PAGE_READWRITE` → `SystemFunction032` RC4 加密 → `WaitForSingleObjectEx` 睡眠 → 解密 → 还原 `PAGE_EXECUTE_READ` → `NtSetEvent`」，链尾 `NtContinue(&savedCtx, FALSE)` 恢复计时器线程原本的执行姿态。

默认加密目标是本程序用 `VirtualAlloc` 分配的 `MEM_PRIVATE` 可执行演示区（确定性无害测试字节，非真实载荷、无网络、无持久化）；`GetModuleHandleA(NULL)` 取得的 `ImageBase`/`SizeOfImage` 用于构造全映像变体的 `USTRING` 示范与排除表登记，默认实现**不加密当前正在执行的主 EXE 映像**——全映像加密要求所有链代码与 gadget 位于被加密映像之外（ntdll 与栈上），否则执行中的代码页被自身加密即崩溃。`--image-base`（`<IMAGE_BASE>`）只允许指向本进程内已提交、页对齐且通过排除区校验的 `MEM_PRIVATE` 可执行区；不跨进程操作、不注入第三方软件、不写真实地址、令牌、凭据或硬编码密钥。

配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元分段与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。同家族计时器上下文链参看 [Ekko 计时器睡眠混淆](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)（R-C2X-37，改为事件同步的异或演示），机制拆解与检测判据参看 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md) 第 1.6、5.1、9 节与 [检测映射：睡眠混淆与内存加密](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md) 第 1–5 节；上游 Ekko 源码未归档，仅按机制描述编写，未复制其代码。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **事件与计时器队列的执行线程**。`CreateEventW(nullptr, FALSE, FALSE, nullptr)` 建两个自动重置事件：`g_hEvent` 供 `WaitForSingleObjectEx` 等待（等待期间不置信号，靠超时形成 `<SLEEP_MS>` 睡眠窗，恢复路径可置信号提前中止），`g_doneEvent` 供链尾 `NtSetEvent` 置位以放行主线程。`CreateTimerQueueTimer(..., WT_EXECUTEINTIMERTHREAD | WT_EXECUTEONLYONCE)` 使回调以 **APC** 形式在计时器线程上执行，不要求目标线程处于可警告等待；正因如此，回调内不得做可警告等待，而 `RopDelay` 的 `WaitForSingleObjectEx(..., FALSE)` 必须传 `FALSE`。上游 Ekko 用 `WaitForSingleObject(hEvent, 0x32)` 的 50 ms 超时猜捕获完成、按 100/200/…/600 ms 固定间隔排 6 个计时器，负载下会捕获失败或步骤重叠；本卡改为捕获回调显式置事件、每步完成事件确认后再排下一步。
2. **`RtlCaptureContext(&savedCtx)` 与 `GetModuleHandleA(NULL)` 的 USTRING 构造**。`GetModuleHandleA(NULL)` 返回主 EXE 的 `ImageBase`，从 PE 头 `OptionalHeader.SizeOfImage` 取映像大小，按 `USTRING{Length=SizeOfImage, MaximumLength=SizeOfImage, Buffer=ImageBase}` 构造全映像变体的待加密描述符；密钥描述符固定 `USTRING Key{Length=16, MaximumLength=16, Buffer=<RC4_KEY>}`。`SystemFunction032` 的真实签名是 `(PUSTRING Data, PUSTRING Key)`，Ekko 源码注释把参数顺序写反，必须以 `Rcx=&Img, Rdx=&Key` 的寄存器赋值为准。本卡默认把 `Img` 指向自有 `MEM_PRIVATE` 演示区并使 `Length` 与改保护范围严格一致，避免自加密正在执行的 EXE 代码；`<RC4_KEY>` 由运行时 16 字节注入或派生，源码不写死密钥。
3. **6 份 ROP `CONTEXT` 与 `NtContinue(&ropCtx, FALSE)` 驱动**。`NtContinue(PCONTEXT, BOOLEAN)` 把当前线程寄存器整体替换为给定上下文并恢复执行；`FALSE` 表示不测试 APC 投递。基于 `RtlCaptureContext` 捕获的真实计时器线程上下文，复制 6 份并只替换 `Rip`/`Rsp`/`Rcx`/`ContextFlags`：`RopProtRW`、`RopMemEnc`、`RopDelay`、`RopMemDec`、`RopProtRX`、`RopSetEvt`。x64 Microsoft ABI 要求函数入口 `Rsp % 16 == 8`，故在捕获回调内于计时器线程栈上取 16 字节对齐地址 `T`，令 `Rsp = T - 8`，把 `_ReturnAddress()`（ntdll 计时器派发器的真实返回地址）写入 `[T - 8]`，使步骤函数 `ret` 后回到 ntdll。纯 gadget 变体把 `Rip` 指向 ntdll 的 `pop rcx; ret` 一类指令、用伪造栈串联参数与返回地址，这些 gadget/函数地址随 Windows 版本失效；本卡用 EXE 内步骤包装函数代替脆弱 gadget，便于离线教学与确定性复现，同时在失败分支中说明 gadget 变体的版本约束。
4. **RC4 加密、AES 替代与异常访问崩溃**。`SystemFunction032` 是 `advapi32.dll` 未文档化导出，只提供 RC4；需要 AES 时须由调用方自备替代（如 `BCryptOpenAlgorithmProvider(BCRYPT_AES_ALGORITHM)` + `BCryptEncrypt`/`BCryptDecrypt` 或自写 AES 实现并替换 `RopMemEnc`/`RopMemDec`），RC4 与 AES 的密钥长度、填充与模式不兼容。加密窗口内目标页为 `PAGE_READWRITE`，若页边界未对齐、`USTRING.Length` 与改保护长度不一致、其他线程同时访问该区，或解密前该页被任何代码执行，都会触发访问违例并留下半加密的高熵页。`SystemFunction032` 两次以同一密钥调用即还原，本卡用 FNV-1a 摘要校验可逆性。
5. **页保护翻转与还原值**。RopProtRW 将目标区改为 `PAGE_READWRITE`（`0x04`，不可执行），RopProtRX 按 `VirtualQuery` 逐页记录的基线恢复为 `PAGE_EXECUTE_READ`（`0x20`）；上游 Ekko 恢复的是 `PAGE_EXECUTE_READWRITE`（`0x40`），检测规则不能只假定一种还原值。`VirtualProtect` 粒度为页，加密区与改保护区必须使用同一 `Base`/`Length`。
6. **链尾 `NtContinue(&savedCtx, FALSE)` 与主流程恢复**。`g_savedCtx` 由捕获的 `savedCtx` 复制而来，仅把 `Rip` 归一为 ntdll 派发器返回地址、`Rsp` 指向已校验的返回槽；`RopSetEvt` 先调 `NtSetEvent(g_doneEvent, nullptr)` 再 `NtContinue(&savedCtx, FALSE)`，使计时器线程以非伪造的返回姿态回到 ntdll，主线程从 `WaitForSingleObject(g_doneEvent, INFINITE)` 唤醒后完成清理。
7. **排除区、重入与强制恢复**。当前线程栈、计时器线程返回槽、`g_baseCtx`/`g_savedCtx`/`g_ropCtx[]`、`USTRING` 描述结构与 16 字节密钥、`SharedState`、本 EXE 与 `ntdll.dll`/`advapi32.dll` 映像全部登记排除区，目标区与之重叠即退出 3 且不改内存。`g_busy` 用 `InterlockedCompareExchange` 保证同进程同时只跑一轮；`RecoveryGuard` 按 `EncryptedBytes` 日志解密、逐页恢复基线、置 `g_hEvent`、非阻塞删除计时器与队列并关闭事件。CFG/CET/ACG 对 `NtContinue` 恢复伪造上下文的拦截随构建变化，属**未核实项**，由异常路径兜底。
8. **只读 `--selftest`**。仅做四层配置合并、参数校验与排除列表/页范围核对，`stdout` 输出目标模式、页数与排除项数；**不调用 `VirtualProtect`/`VirtualAlloc`/`CreateTimerQueueTimer`/`RtlCaptureContext`/`NtContinue`/`SystemFunction032`，不写内存**。显式 `--image-base` 时的实际页校验在自检与正式路径各执行一次。

## 配置、占位符与日志

占位符按 D02 第 2 节规则列出本卡实际使用项；`<SLEEP_MS>`、`<RC4_KEY>`、`<IMAGE_BASE>` 为需求行指定、按 D02 命名规则在本卡声明的占位符（跨卡复用前应先登记 D02 第 2 节并同步 D18 术语表），均遵循「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期宏」四层注入，源码不硬编码其真实值。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<SLEEP_MS>`（本卡新增） | uint32，默认 `10000`；1–300000 毫秒 | `sleep_ms` | `CSKF_SLEEP_MS` | `CSKF_SLEEP_MS_DEFAULT` | `--sleep-ms` | `RopDelay` 中 `WaitForSingleObjectEx(g_hEvent, <SLEEP_MS>, FALSE)` 的等待毫秒数；越界退出 1 |
| `<RC4_KEY>`（本卡新增） | secret，默认空（运行时派生）；非空时须为 32 位十六进制字符，表示 16 字节密钥 | `rc4_key` | `CSKF_RC4_KEY` | `CSKF_RC4_KEY_DEFAULT` | `--rc4-key-hex` | `USTRING Key{Length=16, Buffer=<RC4_KEY>}` 的 16 字节 RC4 密钥；示例 JSON 留空，日志只记长度不记字节 |
| `<IMAGE_BASE>`（本卡新增） | 十六进制字符串或十进制整数，默认 `0`（自动分配演示区）；非 0 时须页对齐 | `image_base` | `CSKF_IMAGE_BASE` | `CSKF_IMAGE_BASE_DEFAULT` | `--image-base` | 本进程内既有 `MEM_PRIVATE` 可执行目标区起始地址；自动模式由 `GetModuleHandleA(NULL)` 提供主映像基线用于排除表与全映像 USTRING 示范 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡程序自有选项：`--selftest`（只读页范围与排除区自检）、`--demo-size <bytes>`（自动分配演示区，4096–1048576，默认 4096）、`--help`。默认配置文件不存在时跳过文件层并记 WARN；显式 `--config`/`CSKF_CONFIG` 不存在或不可读退出 1（拒绝访问退出 4）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符退出 3（`E_VERIFY`）；`<LOG_LEVEL>` 非枚举或数值越界退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（只含本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实密钥、地址与凭据）：

```json
{
  "sleep_ms": 10000,
  "rc4_key": "",
  "image_base": "0x0",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`rc4_key` 留空表示运行时由 `GetTickCount64`/PID/TID 派生演示密钥，如需固定测试密钥应在本地未入库配置或 `CSKF_RC4_KEY` 注入 32 位十六进制串。JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置文件不产生目标区改动；`config.loaded` 只记合并后的日志级别与模式标记，不打印密钥原文、配置内容、目标字节或内存地址。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `ekkorop`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`exports.resolved`、`fatal`、`selftest.begin`、`selftest.ok`、`region.allocated`、`region.verified`、`exclusion.checked`、`capture.scheduled`、`capture.ok`、`rop.protect.rw`、`rop.mem.enc`、`rop.delay`、`rop.mem.dec`、`rop.protect.rx`、`rop.set.evt`、`step.failed`、`chain.done`、`chain.ok`、`timer.deleted`、`recovery.forced`。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"ekkorop","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO selftest=0"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"ekkorop","event":"region.allocated","session_id":"","task_id":"","rc":0,"msg":"demo MEM_PRIVATE executable region allocated","bytes":4096}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"ekkorop","event":"rop.mem.enc","session_id":"","task_id":"","rc":0,"msg":"SystemFunction032 RC4 encryption finished","bytes":4096}
{"ts":"2026-12-23T08:00:10.145Z","level":"INFO","component":"ekkorop","event":"chain.ok","session_id":"","task_id":"","rc":0,"msg":"ROP/NtContinue sleep mask finished; timers deleted","duration_ms":10020}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、长度与结果，不含密钥、目标字节或绝对地址。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；6 步 ROP 链、解密摘要核对、保护恢复、链尾 `NtContinue(&savedCtx, FALSE)` 与计时器清理全部成功 |
| 1 | `E_ARG` | 未知参数或缺值；`--log-level` 非枚举；`--sleep-ms`/`--demo-size` 越界；`--image-base` 非页对齐；`--rc4-key-hex` 非 32 位十六进制；显式 `--config` 不存在或不可读 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `CreateEventW`/`CreateTimerQueue`/`CreateTimerQueueTimer` 失败（非权限）；ntdll/advapi32 导出解析失败；`NtContinue` 返回非 0；步完成等待超时（`E_TIMEOUT`）；`/EHa` 捕获的 SEH 或未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型不符、非 x64、页大小非 4096、`ntdll.dll` 不在 System32、目标区非 `MEM_COMMIT`/`MEM_PRIVATE`/可执行、与排除区重叠、捕获返回槽不在 ntdll、重入忙、解密后摘要不符（`E_VERIFY`） |
| 4 | `E_PERM` | `VirtualProtect`/`VirtualAlloc` 返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`；配置文件读取被拒 |

构建：`cl /nologo /EHa /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS Ekko变体NtContinue睡眠掩码.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；`advapi32.dll` 在运行时解析 `SystemFunction032`，编译产物不提交；`/EHa` 使部分 SEH 异常也可进入 `catch(...)` 触发强制恢复）
校验：`Ekko变体NtContinue睡眠掩码.exe --selftest`（只读核对配置、排除区与页范围，退出 0 表示自检通过）

## 代码单元

源码按职责分为 14 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `Ekko变体NtContinue睡眠掩码.cpp`。

### 1. 文件头、编译期开关、函数指针类型与全局明文共享状态

本段给出 `Ekko变体NtContinue睡眠掩码.cpp` 的编译前提、`USTRING` 与 ntdll 导出函数指针原型、编译期上限、`SharedState` 共享参数块与全局句柄/受控错误类型。所有上下文、描述结构与密钥位于当前 EXE 的 `MEM_IMAGE` 映像中，睡眠期不进入加密目标区，仍显式登记到排除表以便核对。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 1/14 段：文件头、类型与全局明文共享状态
// R-C2X-216 Ekko 变体 ROP/NtContinue sleep mask（仅自有隔离靶场进程）
// 用途：计时器线程回调中 RtlCaptureContext + GetModuleHandleA(NULL) 构造 USTRING，
//       以 6 份 CONTEXT 经 NtContinue 驱动 SystemFunction032 RC4 加密/解密与睡眠，
//       观察页保护翻转、高熵窗口与 NtContinue 遥测。
// 输入：--config/--log-level/--sleep-ms/--rc4-key-hex/--image-base/--demo-size/--selftest；
//       配置按 CLI > CSKF_* > JSON > 编译宏合并。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、MSVC 19.3x x64；advapi32.dll 运行时解析。
// 输出：stderr 上 D02 JSON Lines，stdout 上 --selftest/--help 摘要；退出码 0–4。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：GetCurrentThreadStackLimits 需要 >= 0x0602
#endif
#include <windows.h>
#include <intrin.h>          // _ReturnAddress()：取 ntdll 计时器派发器的真实返回地址
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <cwctype>
#include <ctime>
#include <exception>
#include <iterator>
#include <string>
#include <vector>
// 编译期默认宏对应 D02 第 4 层；RC4 密钥默认空串，运行时派生，不写死示例密钥
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_SLEEP_MS_DEFAULT
#define CSKF_SLEEP_MS_DEFAULT 10000
#endif
#ifndef CSKF_IMAGE_BASE_DEFAULT
#define CSKF_IMAGE_BASE_DEFAULT 0
#endif
#ifndef CSKF_RC4_KEY_DEFAULT
#define CSKF_RC4_KEY_DEFAULT ""
#endif
namespace {
// 函数指针原型：NtContinue/NtSetEvent/RtlCaptureContext 来自 ntdll，SystemFunction032 来自 advapi32。
// 不静态链接 ntdll.lib，避免依赖未文档化导入库；所有导出地址运行时解析并校验归属。
using PFN_NT_CONTINUE = NTSTATUS (NTAPI*)(PCONTEXT, BOOLEAN);
using PFN_NT_SET_EVENT = NTSTATUS (NTAPI*)(HANDLE, PULONG);
using PFN_RTL_CAPTURE = VOID (NTAPI*)(PCONTEXT);
using PFN_SYSTEM_FUNCTION_032 = NTSTATUS (NTAPI*)(PVOID, PVOID);
// USTRING 与 ntdll UNICODE_STRING 布局一致（Length/MaximumLength/Buffer，单位字节）。
// SystemFunction032(PUSTRING Data, PUSTRING Key) 以 Data 为待加密缓冲、Key 为密钥缓冲。
struct USTRING {
    ULONG Length;
    ULONG MaximumLength;
    PVOID Buffer;
};
// 编译期上限：kStepCount=6 对应六步 ROP CONTEXT；kMaxPages 限制基线数组；kMaxCfgBytes 为 D02 配置上限。
constexpr DWORD kStepCount = 6, kMaxPages = 4096, kMaxCfgBytes = 1048576;
constexpr SIZE_T kMaxTargetBytes = 16777216, kMaxDemoBytes = 1048576;
// Range：排除区/栈范围的闭开区间 [Start, End)，Name 仅用于核对说明。
struct Range { ULONG_PTR Start = 0, End = 0; const char* Name = ""; };
// SharedState：六步链全程明文可读的共享参数块；与 USTRING、Key 一起列入排除区。
// EncryptedBytes/ProtChanged 是异常恢复的唯一进度依据，决定是否需要解密与还原保护。
struct alignas(64) SharedState {
    PVOID Base = nullptr;            // 目标区起始页（MEM_PRIVATE 可执行）
    SIZE_T Length = 0;               // 目标区字节数（页对齐）
    DWORD PageSize = 4096, PageCount = 0;
    DWORD Baseline[kMaxPages] = {};  // 每页 VirtualQuery 原始 Protect
    DWORD SleepMs = 10000;           // <SLEEP_MS>：WaitForSingleObjectEx 等待毫秒数
    HANDLE DoneEvent = nullptr;      // RopSetEvt 经 NtSetEvent 置位的完成事件
    HANDLE SleepEvent = nullptr;     // RopDelay 等待的事件；仅在恢复路径置信号
    USTRING Img{};                   // 待加密/解密区描述符（Length 与 Base/Length 一致）
    USTRING KeyDesc{};               // USTRING Key{Length=16, Buffer=Key}
    BYTE Key[16] = {};               // 16 字节 RC4 密钥（注入或运行时派生，不落日志）
    UINT64 OrigHash = 0;             // 加密前明文 FNV-1a 摘要
    LONG EncryptedBytes = 0, ProtChanged = 0, IntegrityOk = 0;
    LONG WaitResult = 0, LastStatus = 0;
};
SharedState g_state{};
// PFN_STEP：6 份 ROP CONTEXT 的入口包装函数签名，经 RCX 接收 SharedState*，位于 EXE 映像排除区。
using PFN_STEP = VOID (NTAPI*)(SharedState*);
VOID NTAPI RopProtRW(SharedState* s);
VOID NTAPI RopMemEnc(SharedState* s);
VOID NTAPI RopDelay(SharedState* s);
VOID NTAPI RopMemDec(SharedState* s);
VOID NTAPI RopProtRX(SharedState* s);
VOID NTAPI RopSetEvt(SharedState* s);
// 选项结构：四层合并后的最终值，has* 标记用于区分显式 CLI 与默认/下层来源。
struct Options {
    std::string configPath, logLevel, rc4KeyHex;
    unsigned long long sleepMs = 10000, imageBase = 0, demoSize = 4096;
    bool hasConfig = false, hasLogLevel = false, hasSleepMs = false;
    bool hasImageBase = false, hasRc4KeyHex = false, selftest = false, help = false;
};
// 上下文与句柄全局区：全部位于 EXE 映像，睡眠期不被加密。
alignas(64) CONTEXT g_baseCtx{};               // RtlCaptureContext 捕获的 savedCtx 原始副本
alignas(64) CONTEXT g_savedCtx{};              // 链尾 NtContinue(&savedCtx, FALSE) 使用的归一副本
alignas(64) CONTEXT g_ropCtx[kStepCount]{};    // 6 份 ROP CONTEXT（排除区）
ULONG_PTR g_stepReturnRsp = 0, g_captureRetAddr = 0;
LONG g_captureDone = 0, g_captureError = 0, g_busy = 0, g_currentStep = -1, g_lastNtStatus = 0;
HANDLE g_captureEvent = nullptr, g_stepEvents[kStepCount] = {},
       g_stepTimers[kStepCount] = {}, g_captureTimer = nullptr, g_queue = nullptr;
HANDLE g_hEvent = nullptr;                     // RopDelay 等待的事件句柄
HMODULE g_mainImage = nullptr, g_ntdll = nullptr, g_advapi = nullptr;
DWORD g_mainImageSize = 0;                     // GetModuleHandleA(NULL) 的 SizeOfImage
PFN_NT_CONTINUE g_pfnNtContinue = nullptr;
PFN_NT_SET_EVENT g_pfnNtSetEvent = nullptr;
PFN_RTL_CAPTURE g_pfnRtlCapture = nullptr;
PFN_SYSTEM_FUNCTION_032 g_pfnSysFunc032 = nullptr;
std::vector<Range> g_exclusions;               // 排除区表：与其重叠的目标区一律拒绝
SYSTEM_INFO g_sysInfo{};
int g_logLevel = 1;                            // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
// CardError：受控异常，code 为 D02 退出码 0–4，shortCode 为 D02 第 5.2 节短码。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，所有符号仅当前翻译单元可见，`WIN32_LEAN_AND_MEAN`/`NOMINMAX` 须在包含 `windows.h` 之前定义。
检测/噪声：无独立行为，随主流程（配置合并、目标区准备与六步上下文链）触发；本段只有编译期声明与静态存储，不产生文件、进程或内存保护事件。

### 2. 日志级别、JSON Lines 输出与 Win32 文本辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志与三个辅助函数：`levelOf` 解析级别名，`jsonEscape` 转义消息字段，`utcNow` 生成 RFC 3339 UTC 毫秒时间戳，`emitLog` 按 `g_logLevel` 过滤并写出固定字段行，`toWide`/`winErr` 服务参数转换与错误码展示。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 2/14 段：日志级别、JSON Lines 输出与 Win32 文本辅助
// levelOf：把级别名字符串映射为 0..3 阈值；返回 -1 表示非法枚举，由配置层按 E_ARG 拒绝。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符，输出不含外层引号；UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：取系统时钟生成 YYYY-MM-DDTHH:MM:SS.mmmZ 的 UTC 毫秒时间戳；gmtime_s 失败概率极低故不设回退。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday, utc.tm_hour,
                  utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return buf;
}
// emitLog：按 D02 第 4 节写固定字段 JSON Lines 到 stderr；msg/err 经转义，不打印密钥、目标字节或绝对地址。
// 输入：级别阈值、级别名、事件名、rc 与单行短句；可选 err/bytes/duration_ms 不适用时省略。
void emitLog(int minLevel, const char* level, const char* event, int rc,
             const std::string& msg, const char* err = nullptr,
             long long bytes = -1, long long durationMs = -1) {
    if (minLevel < g_logLevel) return;  // 低于 <LOG_LEVEL> 阈值的事件不写
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + level +
                       "\",\"component\":\"ekkorop\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
                       ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    if (err && *err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);  // 异常中断时仍保留已记录阶段，便于定位恢复点
}
// toWide：把 ANSI 参数（如 --config 路径）转成宽字符供 Win32W 函数使用。
std::wstring toWide(const std::string& s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, nullptr, 0);
    if (n <= 0) return L"";
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
// toWideToUtf8：把 FormatMessageW 返回的宽字符文本转为 UTF-8，供 JSON 日志的 err 字段安全输出。
std::string toWideToUtf8(const wchar_t* w) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return "";
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, -1, &s[0], n, nullptr, nullptr);
    s.resize(static_cast<size_t>(n - 1));
    return s;
}
// winErr：把 Win32 错误码格式化为 "0xXXXXXXXX: message"，供 fatal 的 err 字段使用。
std::string winErr(DWORD e) {
    wchar_t* raw = nullptr;
    FormatMessageW(FORMAT_MESSAGE_ALLOCATE_BUFFER | FORMAT_MESSAGE_FROM_SYSTEM |
                   FORMAT_MESSAGE_IGNORE_INSERTS, nullptr, e, 0,
                   reinterpret_cast<LPWSTR>(&raw), 0, nullptr);
    std::string msg = raw ? toWideToUtf8(raw) : "";
    if (raw) LocalFree(raw);
    char code[16]; std::snprintf(code, sizeof(code), "0x%08lx: ", static_cast<unsigned long>(e));
    return std::string(code) + msg;
}
```
条件：见卡头前提；本段日志固定写 `stderr`，级别过滤由 `<LOG_LEVEL>` 决定，不涉及目标区内存。
检测/噪声：无独立行为，随主流程触发；`jsonEscape` 与 `utcNow` 只处理文本，不产生系统遥测。

### 3. 摘要、UTF-8 校验、演示密钥派生与十六进制解析

本段提供六个纯计算辅助：FNV-1a 64 位摘要用于加密前后可逆性校验，`validUtf8` 拒绝非 UTF-8 配置，`splitMix64` 与 `deriveDemoKey` 在 `<RC4_KEY>` 为空时运行时派生 16 字节演示密钥，`hexVal`/`parseHexBytes` 解析 32 位十六进制密钥，`parseU64` 解析十进制或 `0x` 前缀整数。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 3/14 段：摘要、UTF-8、密钥派生与整数解析
// fnv1a64：对目标区计算 FNV-1a 64 位摘要；输入字节与长度，返回摘要；用于加解密可逆性核对。
UINT64 fnv1a64(const BYTE* p, SIZE_T n) {
    UINT64 h = 14695981039346656037ULL;
    for (SIZE_T i = 0; i < n; ++i) { h ^= p[i]; h *= 1099511628211ULL; }
    return h;
}
// validUtf8：按 RFC 3629 逐字节检查 UTF-8 序列，拒绝非法续字节、过长编码与代理码点。
bool validUtf8(const std::string& s) {
    size_t i = 0, n = s.size();
    while (i < n) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t len = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                     (c & 0xF8) == 0xF0 ? 4 : 0;
        if (len == 0 || i + len > n) return false;
        for (size_t k = 1; k < len; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        unsigned char first = static_cast<unsigned char>(s[i]);
        if (len == 2 && first < 0xC2) return false;
        if (len == 3 && (first == 0xE0 && static_cast<unsigned char>(s[i + 1]) < 0xA0)) return false;
        if (len == 3 && (first == 0xED && static_cast<unsigned char>(s[i + 1]) > 0x9F)) return false;
        if (len == 4 && (first == 0xF0 && static_cast<unsigned char>(s[i + 1]) < 0x90)) return false;
        if (len == 4 && (first == 0xF4 && static_cast<unsigned char>(s[i + 1]) > 0x8F)) return false;
        i += len;
    }
    return true;
}
// splitMix64：确定性 64 位混合器，用于把系统熵混合为无硬编码的演示密钥字节。
UINT64 splitMix64(UINT64& x) {
    UINT64 z = (x += 0x9E3779B97F4A7C15ULL);
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
    return z ^ (z >> 31);
}
// deriveDemoKey：未注入 <RC4_KEY> 时由时钟、PID、TID 与目标基址派生 16 字节演示密钥；非保密用途。
// 输入 out[16] 与可选 seedSalt；输出直接写入 g_state.Key，源码无任何固定密钥字节。
void deriveDemoKey(BYTE out[16], ULONG_PTR seedSalt) {
    UINT64 seed = static_cast<UINT64>(GetTickCount64()) ^
                  (static_cast<UINT64>(GetCurrentProcessId()) << 32) ^
                  (static_cast<UINT64>(GetCurrentThreadId()) << 16) ^
                  static_cast<UINT64>(seedSalt);
    for (int i = 0; i < 2; ++i) {
        UINT64 v = splitMix64(seed);
        std::memcpy(out + i * 8, &v, 8);
    }
    RtlSecureZeroMemory(&seed, sizeof(seed));
}
// hexVal：把单个十六进制字符解析为 0..15；非法字符返回 -1。
int hexVal(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}
// parseHexBytes：解析恰好 32 个十六进制字符为 16 字节密钥；输入非法抛 E_ARG(1)，不部分写入输出。
void parseHexBytes(const std::string& hex, BYTE out[16]) {
    if (hex.size() != 32) throw CardError(1, "E_ARG", "<RC4_KEY> must be 32 hex chars (16 bytes)");
    BYTE tmp[16] = {};
    for (size_t i = 0; i < 16; ++i) {
        int hi = hexVal(hex[2 * i]), lo = hexVal(hex[2 * i + 1]);
        if (hi < 0 || lo < 0) throw CardError(1, "E_ARG", "<RC4_KEY> contains non-hex character");
        tmp[i] = static_cast<BYTE>((hi << 4) | lo);
    }
    std::memcpy(out, tmp, 16);
    RtlSecureZeroMemory(tmp, sizeof(tmp));
}
// parseU64：解析十进制或 0x 前缀无符号整数；空串、越界或非数字返回 false。
bool parseU64(const std::string& s, unsigned long long& out) {
    if (s.empty()) return false;
    int base = 10; size_t i = 0;
    if (s.size() > 2 && s[0] == '0' && (s[1] == 'x' || s[1] == 'X')) { base = 16; i = 2; }
    unsigned long long v = 0;
    for (; i < s.size(); ++i) {
        int d = hexVal(s[i]);
        if (d < 0 || d >= base) return false;
        if (v > (~0ULL - static_cast<unsigned long long>(d)) / static_cast<unsigned long long>(base))
            return false;
        v = v * static_cast<unsigned long long>(base) + static_cast<unsigned long long>(d);
    }
    out = v;
    return true;
}
```
条件：见卡头前提；`<RC4_KEY>` 非空时须 32 位十六进制字符，否则 `E_ARG(1)`；派生密钥仅用于隔离靶场演示，不提供密码学强度保密。
检测/噪声：无独立行为，随配置合并与目标区准备触发；密钥字节不进入任何日志字段。

### 4. 排除表构建、模块归属与只读页范围校验

本段构建 `g_exclusions` 排除表并把目标区校验集中为 `verifyTargetRange`：逐个检查页状态是否为 `MEM_COMMIT`/`MEM_PRIVATE`/可执行、是否落在排除区或与 `g_exclusions` 任一区间重叠，同时采集每页基线保护。任何不合格页在改保护前即拒绝，退出 3（`E_VERIFY`），不写目标内存。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 4/14 段：排除表、模块归属与只读页范围校验
// addExclusion：登记一个闭开区间 [Start, End) 到排除表；空区间忽略，避免无效范围参与重叠判定。
void addExclusion(ULONG_PTR start, size_t bytes, const char* name) {
    if (bytes == 0 || start == 0) return;
    g_exclusions.push_back({start, start + bytes, name});
}
// isInModule：判断地址是否落在指定 PE 映像的 [Base, Base+SizeOfImage) 内；用于导出来源与返回地址归属校验。
bool isInModule(HMODULE mod, const void* addr) {
    auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(mod);
    if (!dos || dos->e_magic != IMAGE_DOS_SIGNATURE) return false;
    auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(
        reinterpret_cast<const BYTE*>(mod) + dos->e_lfanew);
    if (!nt || nt->Signature != IMAGE_NT_SIGNATURE) return false;
    ULONG_PTR base = reinterpret_cast<ULONG_PTR>(mod);
    ULONG_PTR p = reinterpret_cast<ULONG_PTR>(addr);
    return p >= base && p < base + nt->OptionalHeader.SizeOfImage;
}
// ntdllFromSystem32：核对 ntdll.dll 路径位于 System32，防止 DLL 搜索顺序劫持替换上下文导出。
bool ntdllFromSystem32(HMODULE mod) {
    wchar_t path[MAX_PATH] = {};
    if (!GetModuleFileNameW(mod, path, MAX_PATH)) return false;
    wchar_t sys[MAX_PATH] = {};
    UINT n = GetSystemDirectoryW(sys, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return false;
    _wcslwr_s(path); _wcslwr_s(sys);
    size_t len = std::wcslen(sys);
    if (std::wcsncmp(path, sys, len) != 0) return false;
    const wchar_t* tail = path + len;
    return tail[0] == L'\\' && std::wcsstr(tail, L"\\ntdll.dll") != nullptr &&
           std::wcsstr(tail, L"\\..\\") == nullptr;
}
// buildExclusions：登记主线程栈、返回槽、CONTEXT、USTRING/密钥/SharedState 与四个关键映像。
// 输入为当前 C++ 栈上局部变量的地址范围；返回无值，结果写入全局 g_exclusions。
void buildExclusions(ULONG_PTR returnSlot, const void* localAnchor) {
    g_exclusions.clear();
    ULONG_PTR low = 0, high = 0;
    GetCurrentThreadStackLimits(&low, &high);
    addExclusion(low, static_cast<size_t>(high - low), "main-thread-stack");
    // 计时器线程返回槽 [T-8] 单独登记：捕获后才知道其实际地址
    if (returnSlot) addExclusion(returnSlot, 8, "timer-return-slot");
    addExclusion(reinterpret_cast<ULONG_PTR>(&g_baseCtx), sizeof(g_baseCtx), "saved-ctx");
    addExclusion(reinterpret_cast<ULONG_PTR>(&g_savedCtx), sizeof(g_savedCtx), "saved-ctx-tail");
    addExclusion(reinterpret_cast<ULONG_PTR>(g_ropCtx), sizeof(g_ropCtx), "rop-ctx-array");
    addExclusion(reinterpret_cast<ULONG_PTR>(&g_state), sizeof(g_state), "shared-state-key-ustring");
    // localAnchor 附近为 USTRING 与参数临时量所在栈区，主线程栈已整体覆盖，此处显式留痕
    addExclusion(reinterpret_cast<ULONG_PTR>(localAnchor), 64, "local-ustring-anchor");
    if (g_mainImage && g_mainImageSize)
        addExclusion(reinterpret_cast<ULONG_PTR>(g_mainImage), g_mainImageSize, "main-exe-image");
    if (g_ntdll) addExclusion(reinterpret_cast<ULONG_PTR>(g_ntdll), 0x1000000, "ntdll-image");
    if (g_advapi) addExclusion(reinterpret_cast<ULONG_PTR>(g_advapi), 0x1000000, "advapi32-image");
}
// overlapsExclusion：检查 [base, base+len) 是否与任一排除区相交；相交返回排除区名称，否则返回 nullptr。
const char* overlapsExclusion(ULONG_PTR base, SIZE_T len) {
    ULONG_PTR end = base + len;
    for (const auto& r : g_exclusions)
        if (base < r.End && r.Start < end) return r.Name;
    return nullptr;
}
// verifyTargetRange：只读校验目标区逐页属性与排除区，不修改任何页保护或字节。
// 失败分支：页大小非 4096、页数超 kMaxPages、非 MEM_COMMIT/MEM_PRIVATE/可执行或与排除区重叠均抛 E_VERIFY(3)。
void verifyTargetRange(PVOID base, SIZE_T len, DWORD pageSize, DWORD maxPages) {
    if (!base || len == 0 || len % pageSize || len > kMaxTargetBytes)
        throw CardError(1, "E_ARG", "target range invalid or not page aligned");
    if (len / pageSize > maxPages)
        throw CardError(3, "E_VERIFY", "target page count exceeds 4096");
    const char* hit = overlapsExclusion(reinterpret_cast<ULONG_PTR>(base), len);
    if (hit) throw CardError(3, "E_VERIFY", std::string("target overlaps exclusion: ") + hit);
    auto* bytes = static_cast<BYTE*>(base);
    for (SIZE_T off = 0; off < len; off += pageSize) {
        MEMORY_BASIC_INFORMATION mbi{};
        if (VirtualQuery(bytes + off, &mbi, sizeof(mbi)) != sizeof(mbi))
            throw CardError(3, "E_VERIFY", "VirtualQuery failed on target page");
        if (mbi.State != MEM_COMMIT || mbi.Type != MEM_PRIVATE ||
            mbi.BaseAddress != bytes + off || mbi.RegionSize < pageSize)
            throw CardError(3, "E_VERIFY", "target page is not committed MEM_PRIVATE");
        DWORD exec = PAGE_EXECUTE | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
        if (!(mbi.Protect & exec))
            throw CardError(3, "E_VERIFY", "target page is not executable");
    }
}
```
条件：见卡头前提；`verifyTargetRange` 只读查询 `VirtualQuery`，要求目标区 `MEM_COMMIT`/`MEM_PRIVATE`/可执行、页对齐且与排除区无交集；`ntdll.dll` 须位于 System32。
检测/噪声：`GetCurrentThreadStackLimits` 与 `VirtualQuery` 为只读查询；`GetModuleFileNameW` 为只读路径核对，不产生页保护翻转或计时器回调。

### 5. 严格 JSON 对象解析器

本段实现 `MiniJson`：只接受 UTF-8 无 BOM 的顶层 JSON 对象，拒绝重复键、裸控制字符、`NaN`/`Infinity` 与尾随内容；顶层标量保存类型与解码文本供四层合并，嵌套对象/数组按深度上限跳过并记录未知字段名。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 5/14 段：严格 JSON 对象解析器
// JVal：顶层字段值；type 取 0=null、1=bool、2=number、3=string、4=object、5=array。
struct JVal { int type = 0; std::string text; };
// MiniJson：RFC 8259 子集解析器；输入为已通过 UTF-8 校验的完整文本，输出顶层字段与未知字段列表。
// 失败分支：语法错误、重复键、嵌套过深或尾随内容置 invalid/dupKey，由调用方按 E_JSON(3) 拒绝。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    bool badType = false, dupKey = false, invalid = false;
    std::vector<std::string> unknown;
    std::vector<std::pair<std::string, JVal>> fields;
    explicit MiniJson(const std::string& text) : s(text) {}
    void ws() {  // 跳过 JSON 允许的四种空白字符
        while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p;
    }
    // parseString：解析双引号字符串，解码基本转义与 BMP \uXXXX；拒绝未转义控制字符与孤立代理。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p] != '"') { invalid = true; return false; }
        ++p; out.clear();
        while (p < s.size() && s[p] != '"') {
            unsigned char c = static_cast<unsigned char>(s[p]);
            if (c < 0x20) { invalid = true; return false; }
            if (c != '\\') { out += s[p++]; continue; }
            if (++p >= s.size()) { invalid = true; return false; }
            char e = s[p++];
            switch (e) {
                case '"': out += '"'; break;
                case '\\': out += '\\'; break;
                case '/': out += '/'; break;
                case 'b': out += '\b'; break;
                case 'f': out += '\f'; break;
                case 'n': out += '\n'; break;
                case 'r': out += '\r'; break;
                case 't': out += '\t'; break;
                case 'u': {  // 仅接受 BMP 非代理码点，转换为 1–3 字节 UTF-8
                    if (p + 4 > s.size()) { invalid = true; return false; }
                    unsigned cp = 0;
                    for (int k = 0; k < 4; ++k) {
                        int d = hexVal(s[p + k]);
                        if (d < 0) { invalid = true; return false; }
                        cp = (cp << 4) | static_cast<unsigned>(d);
                    }
                    p += 4;
                    if (cp >= 0xD800 && cp <= 0xDFFF) { invalid = true; return false; }
                    if (cp < 0x80) out += static_cast<char>(cp);
                    else if (cp < 0x800) {
                        out += static_cast<char>(0xC0 | (cp >> 6));
                        out += static_cast<char>(0x80 | (cp & 0x3F));
                    } else {
                        out += static_cast<char>(0xE0 | (cp >> 12));
                        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
                        out += static_cast<char>(0x80 | (cp & 0x3F));
                    }
                    break;
                }
                default: invalid = true; return false;
            }
        }
        if (p >= s.size() || s[p] != '"') { invalid = true; return false; }
        ++p;
        return true;
    }
    // parseValue：按首字符分派标量、对象与数组；顶层对象字段写入 fields 并检测重复键。
    bool parseValue(JVal& v) {
        ws();
        if (p >= s.size() || ++depth > 32) { invalid = true; return false; }
        bool ok = false;
        char c = s[p];
        if (c == '"') {
            v.type = 3; ok = parseString(v.text);
        } else if (c == '{' || c == '[') {
            bool obj = (c == '{'); v.type = obj ? 4 : 5;
            ++p; ws();
            if (p < s.size() && s[p] == (obj ? '}' : ']')) { ++p; ok = true; }
            else {
                while (true) {
                    std::string key;
                    if (obj) {
                        if (!parseString(key)) { ok = false; break; }
                        ws();
                        if (p >= s.size() || s[p] != ':') { invalid = true; ok = false; break; }
                        ++p;
                    }
                    JVal child;
                    if (!parseValue(child)) { ok = false; break; }
                    if (depth == 1 && obj) {
                        if (get(key)) dupKey = true;
                        else fields.push_back({key, child});
                    }
                    ws();
                    if (p < s.size() && s[p] == ',') { ++p; continue; }
                    if (p < s.size() && s[p] == (obj ? '}' : ']')) { ++p; ok = true; break; }
                    invalid = true; ok = false; break;
                }
            }
        } else if (s.compare(p, 4, "true") == 0) {
            v.type = 1; v.text = "true"; p += 4; ok = true;
        } else if (s.compare(p, 5, "false") == 0) {
            v.type = 1; v.text = "false"; p += 5; ok = true;
        } else if (s.compare(p, 4, "null") == 0) {
            v.type = 0; v.text = "null"; p += 4; ok = true;
        } else if (c == '-' || std::isdigit(static_cast<unsigned char>(c))) {
            v.type = 2; size_t start = p;
            if (s[p] == '-') ++p;
            if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) { invalid = true; ok = false; }
            else {
                while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
                if (p < s.size() && s[p] == '.') {
                    ++p;
                    if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) { invalid = true; ok = false; }
                    else while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
                }
                if (ok && p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
                    ++p;
                    if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
                    if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) { invalid = true; ok = false; }
                    else while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
                }
                v.text = s.substr(start, p - start);
                ok = !invalid;
            }
        } else { invalid = true; }
        --depth;
        if (!ok) invalid = true;
        return !invalid;
    }
    const JVal* get(const std::string& key) const {
        for (const auto& kv : fields) if (kv.first == key) return &kv.second;
        return nullptr;
    }
    // parse：要求顶层为对象且不含尾随内容；未知字段记名供调用方在 WARN 级别记录。
    bool parse() {
        JVal root;
        if (!parseValue(root) || root.type != 4) return false;
        ws();
        if (p != s.size()) { invalid = true; return false; }
        return !invalid && !dupKey;
    }
};
```
条件：见卡头前提；仅解析本卡 JSON 配置字段，`depth` 上限 32 防止深嵌套栈耗尽；重复键与尾随内容按 `E_JSON(3)` 拒绝。
检测/噪声：无独立行为，随配置文件读取触发；不输出字段值，仅由调用方对未知字段名记一次 WARN。

### 6. 命令行参数解析与四层配置合并

本段实现 `parseArgs`、`envOr`、`loadConfig`：`loadConfig` 先按 D02 从显式/默认 JSON 文件读取配置，再按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期宏」合并 `<LOG_LEVEL>`、`<SLEEP_MS>`、`<RC4_KEY>`、`<IMAGE_BASE>`，校验类型与范围后设置 `g_logLevel` 并记 `config.load`/`config.loaded`。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 6/14 段：命令行参数解析与四层配置合并
// parseArgs：逐个解析命令行参数；输入 argc/argv，输出 Options；未知参数、缺值或数值格式错误抛 E_ARG(1)。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto need = [&](const char* name) -> std::string {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(name) + " requires a value");
            return argv[++i];
        };
        if (a == "--help") o.help = true;
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--config") { o.configPath = need("--config"); o.hasConfig = true; }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.hasLogLevel = true; }
        else if (a == "--sleep-ms") {
            if (!parseU64(need("--sleep-ms"), o.sleepMs)) throw CardError(1, "E_ARG", "--sleep-ms invalid");
            o.hasSleepMs = true;
        } else if (a == "--rc4-key-hex") {
            o.rc4KeyHex = need("--rc4-key-hex"); o.hasRc4KeyHex = true;
        } else if (a == "--image-base") {
            if (!parseU64(need("--image-base"), o.imageBase)) throw CardError(1, "E_ARG", "--image-base invalid");
            o.hasImageBase = true;
        } else if (a == "--demo-size") {
            if (!parseU64(need("--demo-size"), o.demoSize)) throw CardError(1, "E_ARG", "--demo-size invalid");
        } else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    return o;
}
// envOr：读取 CSKF_* 环境变量；未设置或空串返回空串，保证不覆盖上层取值。
std::string envOr(const char* name) {
    const char* v = std::getenv(name);
    return (v && *v) ? std::string(v) : std::string();
}
// readConfigFile：按显式/默认路径读取 ≤1 MiB 的 UTF-8 无 BOM 配置文件；显式路径不存在抛 E_ARG(1)。
// 失败分支：打开被拒 E_PERM(4)、超限/语法/BOM/UTF-8/重复键 E_JSON(3)。
bool readConfigFile(const std::string& path, bool explicitPath, std::string& text) {
    HANDLE h = CreateFileW(toWide(path).c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND && !explicitPath) return false;  // 默认路径缺失跳过文件层
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied: " + winErr(e));
        throw CardError(1, "E_ARG", "config open failed: " + winErr(e));
    }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 ||
        static_cast<unsigned long long>(sz.QuadPart) > kMaxCfgBytes) {
        CloseHandle(h);
        throw CardError(3, "E_JSON", "config exceeds 1 MiB or size unavailable");
    }
    char buf[4096];
    while (true) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "config read failed: " + winErr(e));
        }
        if (!got) break;
        if (text.size() + got > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
        text.append(buf, got);
    }
    CloseHandle(h);
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
        throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
    if (text.empty() || !validUtf8(text)) throw CardError(3, "E_JSON", "empty or non-UTF-8 config");
    return true;
}
// loadConfig：按 D02 四层优先级合并本卡五个占位符并校验；未知字段只记 WARN 字段名。
// 返回值：合并后的 <LOG_LEVEL> 字符串；非法枚举/数值越界抛 E_ARG(1)，字段类型不符抛 E_VERIFY(3)。
std::string loadConfig(const Options& o) {
    std::string cfgPath = o.hasConfig ? o.configPath : envOr("CSKF_CONFIG");
    if (cfgPath.empty()) cfgPath = "./cskf.json";
    bool explicitCfg = o.hasConfig || !envOr("CSKF_CONFIG").empty();
    std::string text;
    bool hasJson = readConfigFile(cfgPath, explicitCfg, text);
    const MiniJson* jp = nullptr;
    MiniJson j(text);
    if (hasJson) {
        if (!j.parse()) throw CardError(3, "E_JSON", "invalid JSON syntax, duplicate key or trailing content");
        jp = &j;
        for (const auto& kv : j.fields) {
            static const char* known[] = {"log_level", "sleep_ms", "rc4_key", "image_base"};
            if (std::find(std::begin(known), std::end(known), kv.first) == std::end(known))
                emitLog(2, "WARN", "config.load", 0, "unknown config field: " + kv.first);
        }
    }
    emitLog(1, "INFO", "config.load", 0, "config layer resolved");
    // 取值优先级：CLI > 环境变量 > JSON 字段 > 编译期宏；空串视为未设置。
    auto merged = [&](const char* envName, const char* jsonKey, bool cliSet,
                      const std::string& cliVal, const char* macroDefault) -> std::string {
        if (cliSet) return cliVal;
        std::string ev = envOr(envName);
        if (!ev.empty()) return ev;
        if (jp) if (const JVal* v = jp->get(jsonKey)) {
            if (v->type == 3) return v->text;                 // 字符串字段（含十六进制字符串）
            if (v->type == 2 && (std::string(jsonKey) == "sleep_ms" ||
                                 std::string(jsonKey) == "image_base")) return v->text;  // 数字字段
            throw CardError(3, "E_VERIFY", std::string(jsonKey) + " has invalid JSON type");
        }
        return macroDefault;
    };
    std::string level = merged("CSKF_LOG_LEVEL", "log_level", o.hasLogLevel, o.logLevel, CSKF_LOG_LEVEL_DEFAULT);
    int lv = levelOf(level.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "<LOG_LEVEL> must be DEBUG/INFO/WARN/ERROR");
    g_logLevel = lv;
    // <SLEEP_MS>：十进制 1–300000；<IMAGE_BASE>：十进制或 0x 十六进制且页对齐
    std::string sMs = merged("CSKF_SLEEP_MS", "sleep_ms", o.hasSleepMs,
                             o.hasSleepMs ? std::to_string(o.sleepMs) : "",
                             std::to_string(CSKF_SLEEP_MS_DEFAULT));
    unsigned long long vMs = 0;
    if (!parseU64(sMs, vMs) || vMs < 1 || vMs > 300000)
        throw CardError(1, "E_ARG", "<SLEEP_MS> must be 1..300000");
    g_state.SleepMs = static_cast<DWORD>(vMs);  // 已校验；供 RopDelay 作为等待毫秒数
    std::string sBase = merged("CSKF_IMAGE_BASE", "image_base", o.hasImageBase,
                               o.hasImageBase ? std::to_string(o.imageBase) : "",
                               std::to_string(CSKF_IMAGE_BASE_DEFAULT));
    unsigned long long vBase = 0;
    if (!parseU64(sBase, vBase) || (vBase % g_sysInfo.dwPageSize) != 0)
        throw CardError(1, "E_ARG", "<IMAGE_BASE> must be page aligned");
    // <RC4_KEY>：非空须 32 位十六进制；留空时由目标区准备阶段运行时派生
    std::string sKey = merged("CSKF_RC4_KEY", "rc4_key", o.hasRc4KeyHex, o.rc4KeyHex, CSKF_RC4_KEY_DEFAULT);
    if (!sKey.empty()) parseHexBytes(sKey, g_state.Key);
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: log_level=" + level + " sleep_ms=" + std::to_string(vMs) +
            " image_base=" + (vBase ? "explicit" : "auto-alloc") +
            " rc4_key=" + (sKey.empty() ? "derived" : "injected"));
    return level;
}
```
条件：见卡头前提；`--config` 或 `CSKF_CONFIG` 显式指定但文件不存在退出 1，读取被拒退出 4；JSON 语法/编码/重复键错误退出 3（`E_JSON`），字段类型不符退出 3（`E_VERIFY`），枚举与数值越界退出 1（`E_ARG`）。
检测/噪声：`CreateFileW`/`ReadFile` 读取调用方受控目录内的配置文件；`config.loaded` 只记模式标记、级别与睡眠毫秒数，不打印密钥原文或目标地址。

### 7. USTRING 构造与 ntdll/advapi32 导出解析

本段调用 `GetModuleHandleA(NULL)` 取主映像 `ImageBase` 与 `SizeOfImage`，构造全映像变体的 `USTRING` 示范并登记排除表；随后核对 `ntdll.dll` 位于 System32、解析 `NtContinue`/`NtSetEvent`/`RtlCaptureContext`，从 `advapi32.dll` 解析 `SystemFunction032`，并核对导出地址落在对应模块映像内。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 7/14 段：USTRING 构造与系统导出解析
// resolveExports：解析主映像 USTRING、ntdll 上下文导出与 advapi32 的 SystemFunction032。
// 输入：无；输出：填充 g_mainImage/g_mainImageSize/g_state.KeyDesc 与四个函数指针。
// 失败分支：ntdll 不在 System32、导出不在对应模块内或 SystemFunction032 缺失均抛 E_VERIFY(3)。
void resolveExports() {
    // GetModuleHandleA(NULL) 取当前进程主 EXE 基址，用于全映像变体 ImageBase/SizeOfImage 与排除表
    g_mainImage = GetModuleHandleA(NULL);
    if (!g_mainImage) throw CardError(3, "E_VERIFY", "GetModuleHandleA(NULL) failed");
    auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(g_mainImage);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) throw CardError(3, "E_VERIFY", "main image DOS header invalid");
    auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(
        reinterpret_cast<const BYTE*>(g_mainImage) + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) throw CardError(3, "E_VERIFY", "main image PE header invalid");
    g_mainImageSize = nt->OptionalHeader.SizeOfImage;
    g_ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!g_ntdll || !ntdllFromSystem32(g_ntdll))
        throw CardError(3, "E_VERIFY", "ntdll.dll not from System32");
    // 解析上下文链与置事件导出；不链 ntdll.lib，避免版本相关导入差异
    g_pfnNtContinue = reinterpret_cast<PFN_NT_CONTINUE>(GetProcAddress(g_ntdll, "NtContinue"));
    g_pfnNtSetEvent = reinterpret_cast<PFN_NT_SET_EVENT>(GetProcAddress(g_ntdll, "NtSetEvent"));
    g_pfnRtlCapture = reinterpret_cast<PFN_RTL_CAPTURE>(GetProcAddress(g_ntdll, "RtlCaptureContext"));
    if (!g_pfnNtContinue || !g_pfnNtSetEvent || !g_pfnRtlCapture ||
        !isInModule(g_ntdll, reinterpret_cast<const void*>(g_pfnNtContinue)) ||
        !isInModule(g_ntdll, reinterpret_cast<const void*>(g_pfnNtSetEvent)) ||
        !isInModule(g_ntdll, reinterpret_cast<const void*>(g_pfnRtlCapture)))
        throw CardError(3, "E_VERIFY", "ntdll context exports missing or outside ntdll");
    // SystemFunction032 为 advapi32 未文档化导出：仅 RC4；AES 替代须由调用方自行实现并替换两个步骤
    g_advapi = GetModuleHandleW(L"advapi32.dll");
    if (!g_advapi) g_advapi = LoadLibraryW(L"advapi32.dll");
    if (!g_advapi) throw CardError(3, "E_VERIFY", "advapi32.dll unavailable");
    g_pfnSysFunc032 = reinterpret_cast<PFN_SYSTEM_FUNCTION_032>(
        GetProcAddress(g_advapi, "SystemFunction032"));
    if (!g_pfnSysFunc032 || !isInModule(g_advapi, reinterpret_cast<const void*>(g_pfnSysFunc032)))
        throw CardError(3, "E_VERIFY", "SystemFunction032 not resolved inside advapi32");
    // USTRING Key{Length=16, MaximumLength=16, Buffer=Key}：密钥缓冲位于 EXE 映像排除区
    g_state.KeyDesc = {16, 16, g_state.Key};
    emitLog(1, "INFO", "exports.resolved", 0,
            "main image and ntdll/advapi32 context exports resolved");
}
// buildImageUString：按全映像变体语义构造 USTRING{Length=SizeOfImage, MaximumLength=SizeOfImage, Buffer=ImageBase}。
// 仅供机制核对与 --selftest 摘要；默认链使用自有 MEM_PRIVATE 演示区，避免自加密正在执行的 EXE 代码。
USTRING buildImageUString() {
    USTRING img{};
    if (!g_mainImage || !g_mainImageSize) throw CardError(3, "E_VERIFY", "main image unavailable");
    img.Length = g_mainImageSize;
    img.MaximumLength = g_mainImageSize;
    img.Buffer = g_mainImage;
    return img;
}
```
条件：见卡头前提；`ntdll.dll` 须来自 System32，四个导出地址须分别落在 `ntdll.dll`/`advapi32.dll` 映像内；`SystemFunction032` 在部分精简系统或未来版本中可能缺失，此时按 `E_VERIFY(3)` 退出。
检测/噪声：`GetModuleHandleA(NULL)`/`GetModuleHandleW`/`GetProcAddress` 为只读导出解析；`LoadLibraryW(L"advapi32.dll")` 仅在尚未加载时触发 Sysmon 7（`ImageLoad`），通常系统进程已加载。

### 8. RecoveryGuard 异常强制恢复

本段定义 `RecoveryGuard` 守卫：仅在 `g_busy` 抢占成功后构造，若任何阶段抛出异常或 `/EHa` 捕获 SEH 且 `dismissed` 仍为 `false`，析构时对已加密前缀调用 `SystemFunction032` 解密、逐页恢复 `Baseline[]`、置 `g_hEvent` 中止等待、非阻塞删除残留计时器/队列并关闭事件，记 `recovery.forced`；析构不向外抛异常。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 8/14 段：RecoveryGuard 异常强制恢复
// RecoveryGuard：作用域守卫；正常路径在全部清理完成后置 dismissed=true，异常路径析构执行强制恢复。
// 失败分支：恢复本身失败只吞掉异常并记 WARN，最终回滚依靠终止自有靶场进程或恢复测试虚拟机快照。
struct RecoveryGuard {
    bool dismissed = false;
    ~RecoveryGuard() {
        if (dismissed) return;
        try { forceRecover(); }
        catch (...) {
            emitLog(2, "WARN", "recovery.forced", 2, "forced recovery incomplete; restart lab process");
        }
    }
};
// forceRecover：按状态日志把半加密区恢复为明文与基线保护，并回收事件/计时器队列与重入锁。
void forceRecover() {
    emitLog(2, "WARN", "recovery.forced", 3, "aborted chain; restoring protection, plaintext and handles");
    // 置信号使可能停在 RopDelay 的 WaitForSingleObjectEx 提前返回，避免恢复时仍有等待者
    if (g_hEvent) SetEvent(g_hEvent);
    if (g_state.ProtChanged && g_state.EncryptedBytes > 0 && g_state.Img.Buffer &&
        g_pfnSysFunc032) {
        // 解密前目标页可能仍为 RW；SysFunc032 以同一 16 字节密钥做 RC4 逆运算
        DWORD old = 0;
        VirtualProtect(g_state.Base, g_state.Length, PAGE_READWRITE, &old);
        NTSTATUS st = g_pfnSysFunc032(&g_state.Img, &g_state.KeyDesc);
        if (st == 0) {
            auto* p = static_cast<BYTE*>(g_state.Base);
            if (fnv1a64(p, g_state.Length) == g_state.OrigHash) g_state.EncryptedBytes = 0;
            else emitLog(2, "WARN", "recovery.forced", 3, "post-recovery digest mismatch");
        }
    }
    // 逐页恢复 VirtualQuery 记录的基线保护，而非统一写 RWX
    if (g_state.ProtChanged && g_state.Base && g_state.Length) {
        auto* p = static_cast<BYTE*>(g_state.Base);
        for (DWORD i = 0; i < g_state.PageCount && i < kMaxPages; ++i) {
            DWORD old = 0;
            VirtualProtect(p + static_cast<SIZE_T>(i) * g_state.PageSize,
                           g_state.PageSize, g_state.Baseline[i], &old);
        }
        g_state.ProtChanged = 0;
    }
    // 先同步删除各步骤计时器再删除队列；INVALID_HANDLE_VALUE 表示等待回调结束，避免回调访问已释放状态
    for (DWORD i = 0; i < kStepCount; ++i)
        if (g_stepTimers[i]) {
            DeleteTimerQueueTimer(g_queue, g_stepTimers[i], INVALID_HANDLE_VALUE);
            g_stepTimers[i] = nullptr;
        }
    if (g_captureTimer) {
        DeleteTimerQueueTimer(g_queue, g_captureTimer, INVALID_HANDLE_VALUE);
        g_captureTimer = nullptr;
    }
    if (g_queue) { DeleteTimerQueue(g_queue); g_queue = nullptr; }
    HANDLE evs[kStepCount + 3] = {};
    for (DWORD i = 0; i < kStepCount; ++i) evs[i] = g_stepEvents[i];
    evs[kStepCount] = g_captureEvent;
    evs[kStepCount + 1] = g_hEvent;
    evs[kStepCount + 2] = g_state.DoneEvent;
    for (auto& h : evs) if (h) CloseHandle(h);
    std::memset(g_stepEvents, 0, sizeof(g_stepEvents));
    g_captureEvent = g_hEvent = g_state.DoneEvent = nullptr;
    InterlockedExchange(&g_busy, 0);
}
```
条件：见卡头前提；`RecoveryGuard` 必须在 `InterlockedCompareExchange(&g_busy, 1, 0)` 成功之后构造；若加密期发生不可恢复硬件异常或目标页已不可读，进程内恢复无法保证，须终止自有靶场进程或恢复测试虚拟机快照。
检测/噪声：`recovery.forced` 为 WARN 事件；恢复路径的 `VirtualProtect`/`SetEvent`/`DeleteTimerQueue` 会再次产生页保护翻转与对象删除，属于异常路径噪声，检测时序需与正常链区分。

### 9. 只读自检与重入保护

本段给出 `enterExclusive`（原子抢占 `g_busy`，拒绝同进程并发两轮链）与 `runSelftest`（只读合并配置、构造全映像 `USTRING` 示范、核对排除表与页范围，`stdout` 输出摘要，不写任何内存）。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 9/14 段：只读自检与重入保护
// enterExclusive：以 InterlockedCompareExchange 抢占 g_busy；返回后由调用方构造 RecoveryGuard。
// 失败分支：已有轮次正在执行时抛 E_VERIFY(3)，不创建事件、不改动内存。
void enterExclusive() {
    if (InterlockedCompareExchange(&g_busy, 1, 0) != 0)
        throw CardError(3, "E_VERIFY", "another sleep mask cycle is already in progress");
}
// runSelftest：只读模式汇总配置与排除区；输入 Options，输出 stdout 摘要与 selftest.begin/selftest.ok 日志。
// 显式 --image-base 时逐页执行 verifyTargetRange；自动分配模式此时尚无基址，仅核对演示区大小与对齐。
int runSelftest(const Options& o) {
    emitLog(1, "INFO", "selftest.begin", 0, "read-only range and exclusion check");
    USTRING img = buildImageUString();  // 仅核对 GetModuleHandleA(NULL) 的 ImageBase/SizeOfImage 构造
    ULONG_PTR localAnchor = reinterpret_cast<ULONG_PTR>(&img);
    buildExclusions(0, &localAnchor);
    unsigned long long pages = 0;
    if (o.imageBase) {
        verifyTargetRange(reinterpret_cast<PVOID>(static_cast<ULONG_PTR>(o.imageBase)),
                          o.demoSize, g_sysInfo.dwPageSize, kMaxPages);
        pages = o.demoSize / g_sysInfo.dwPageSize;
    } else {
        if (o.demoSize < 4096 || o.demoSize > kMaxDemoBytes ||
            o.demoSize % g_sysInfo.dwPageSize)
            throw CardError(1, "E_ARG", "--demo-size must be 4096..1048576 and page aligned");
        pages = o.demoSize / g_sysInfo.dwPageSize;
    }
    emitLog(1, "INFO", "selftest.ok", 0,
            "target=" + std::string(o.imageBase ? "explicit" : "auto-alloc") +
            " pages=" + std::to_string(pages) +
            " exclusions=" + std::to_string(g_exclusions.size()) +
            " image_size=" + std::to_string(img.Length));
    std::printf("selftest ok: mode=%s pages=%llu exclusions=%zu no_memory_write=1\n",
                o.imageBase ? "explicit" : "auto-alloc", pages, g_exclusions.size());
    return 0;
}
```
条件：见卡头前提；`--selftest` 不分配内存、不调用 `VirtualProtect`/`CreateTimerQueueTimer`/`RtlCaptureContext`/`NtContinue`/`SystemFunction032`；正式路径须先通过 `enterExclusive` 抢占重入锁。
检测/噪声：`VirtualQuery` 与 `GetModuleHandleA(NULL)` 仅为只读查询；`selftest.ok` 输出页数、排除项数与主映像大小，不含绝对地址或密钥。

### 10. 事件与队列初始化、目标区准备及 USTRING 基线登记

本段实现 `initEventsAndTarget`：创建 `g_hEvent`、`g_state.DoneEvent`、`g_captureEvent` 与 6 个步事件以及计时器队列，按 `<IMAGE_BASE>` 或 `VirtualAlloc` 准备目标区（自动模式填充确定性无害字节），登记排除表、逐页校验并记录基线保护、明文摘要与 `USTRING Img`；返回 `ownsRegion` 供收尾决定是否 `VirtualFree`。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 10/14 段：事件/队列初始化、目标区准备与 USTRING 基线
// initEventsAndTarget：初始化同步对象和目标区并完成首轮排除区/逐页校验；输入 Options，返回 ownsRegion。
// 失败分支：事件/队列创建失败 E_INTERNAL(2)、VirtualAlloc 权限错误 E_PERM(4)、
//           范围或排除区校验失败 E_VERIFY(3)；已创建对象由 RecoveryGuard 统一回收。
bool initEventsAndTarget(const Options& o) {
    g_state.PageSize = g_sysInfo.dwPageSize;
    // g_hEvent 供 RopDelay 等待（不置信号形成睡眠窗口）；DoneEvent 供 RopSetEvt 经 NtSetEvent 置位
    g_hEvent = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    g_state.DoneEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    g_captureEvent = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    for (DWORD i = 0; i < kStepCount; ++i) {
        g_stepEvents[i] = CreateEventW(nullptr, FALSE, FALSE, nullptr);
        if (!g_stepEvents[i]) throw CardError(2, "E_INTERNAL", "CreateEventW(step) failed");
    }
    if (!g_hEvent || !g_state.DoneEvent || !g_captureEvent)
        throw CardError(2, "E_INTERNAL", "CreateEventW failed");
    g_queue = CreateTimerQueue();
    if (!g_queue) throw CardError(2, "E_INTERNAL", "CreateTimerQueue failed");
    bool ownsRegion = false;
    if (o.imageBase) {
        // <IMAGE_BASE> 指向本进程内既有 MEM_PRIVATE 可执行区；长度由 VirtualQuery 的 RegionSize 决定
        MEMORY_BASIC_INFORMATION mbi{};
        PVOID base = reinterpret_cast<PVOID>(static_cast<ULONG_PTR>(o.imageBase));
        if (VirtualQuery(base, &mbi, sizeof(mbi)) != sizeof(mbi) ||
            mbi.BaseAddress != base || mbi.RegionSize == 0 || mbi.RegionSize > kMaxTargetBytes)
            throw CardError(3, "E_VERIFY", "<IMAGE_BASE> region unavailable or too large");
        g_state.Base = base;
        g_state.Length = mbi.RegionSize;
    } else {
        // 自动演示区为已提交私有可执行页，睡眠期才降权为 RW，恢复时回到 PAGE_EXECUTE_READ
        g_state.Length = o.demoSize;
        g_state.Base = VirtualAlloc(nullptr, g_state.Length, MEM_COMMIT | MEM_RESERVE,
                                    PAGE_EXECUTE_READWRITE);
        if (!g_state.Base) {
            DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS ? 4 : 2,
                            e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS ? "E_PERM" : "E_INTERNAL",
                            "VirtualAlloc demo region failed: " + winErr(e));
        }
        ownsRegion = true;
        auto* p = static_cast<BYTE*>(g_state.Base);
        for (SIZE_T i = 0; i < g_state.Length; ++i)
            p[i] = static_cast<BYTE>((i * 31u + 0x5Au) & 0xFF);  // 确定性无害测试字节模式，非载荷
        emitLog(1, "INFO", "region.allocated", 0, "demo MEM_PRIVATE executable region allocated",
                nullptr, static_cast<long long>(g_state.Length));
    }
    g_state.PageCount = static_cast<DWORD>(g_state.Length / g_state.PageSize);
    if (g_state.PageCount > kMaxPages)
        throw CardError(3, "E_VERIFY", "target page count exceeds 4096");
    // 首次排除区与逐页属性校验；不过关则在任何 VirtualProtect 之前拒绝
    ULONG_PTR anchor = reinterpret_cast<ULONG_PTR>(&g_state.Img);
    buildExclusions(0, &anchor);
    verifyTargetRange(g_state.Base, g_state.Length, g_state.PageSize, kMaxPages);
    auto* bytes = static_cast<BYTE*>(g_state.Base);
    for (DWORD i = 0; i < g_state.PageCount; ++i) {
        MEMORY_BASIC_INFORMATION mbi{};
        VirtualQuery(bytes + static_cast<SIZE_T>(i) * g_state.PageSize, &mbi, sizeof(mbi));
        g_state.Baseline[i] = mbi.Protect;  // 逐页记录基线，恢复时按页写回
    }
    g_state.OrigHash = fnv1a64(bytes, g_state.Length);
    // <RC4_KEY> 为空时运行时派生 16 字节演示密钥，源码不保存固定密钥
    bool allZero = true;
    for (BYTE b : g_state.Key) if (b) { allZero = false; break; }
    if (allZero) deriveDemoKey(g_state.Key, reinterpret_cast<ULONG_PTR>(g_state.Base));
    // USTRING Img{Length=Length, MaximumLength=Length, Buffer=Base} 与 KeyDesc 组成 SystemFunction032 参数
    g_state.Img = {static_cast<ULONG>(g_state.Length), static_cast<ULONG>(g_state.Length), g_state.Base};
    emitLog(1, "INFO", "region.verified", 0, "baseline protection and plaintext digest captured",
            nullptr, static_cast<long long>(g_state.Length));
    emitLog(1, "INFO", "exclusion.checked", 0,
            "target range and " + std::to_string(g_exclusions.size()) + " exclusion ranges verified");
    return ownsRegion;
}
```
条件：见卡头前提；`<IMAGE_BASE>` 非 0 时目标区须为本进程内已提交 `MEM_PRIVATE` 可执行区且区域大小 ≤16 MiB；自动模式 `--demo-size` 须 4096–1048576 且页对齐；`CreateEventW`/`CreateTimerQueue` 失败退出 2，权限错误退出 4，范围校验失败退出 3。
检测/噪声：`VirtualAlloc` 产生私有可执行页分配与 `region.allocated` 日志；`VirtualQuery` 为只读查询；此时尚未排定计时器，无 `NtContinue` 回调。

### 11. 计时器线程上下文捕获、savedCtx 与 6 份 ROP CONTEXT 构造

本段由一次性 `WT_EXECUTEINTIMERTHREAD` 回调 `CaptureCallback` 调用 `RtlCaptureContext(&g_baseCtx)` 并写入合法返回槽 `[T-8]`，用事件同步确认捕获后二次登记排除表并复验目标区；随后构造链尾 `g_savedCtx` 与 6 份 ROP `CONTEXT`（仅改 `Rip`/`Rsp`/`Rcx`/`ContextFlags`），供 `NtContinueCallback` 依次驱动。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 11/14 段：上下文捕获、savedCtx 与 6 份 ROP CONTEXT 构造
// CaptureCallback：在计时器线程 APC 中捕获真实 CONTEXT，并在当前栈上准备 16 字节对齐的返回槽。
// 输入无；输出 g_baseCtx、g_captureRetAddr、g_stepReturnRsp、g_captureDone/g_captureError 并置 g_captureEvent。
VOID CALLBACK CaptureCallback(PVOID) {
    RtlCaptureContext(&g_baseCtx);  // 捕获计时器线程完整寄存器与栈姿态（savedCtx 原始副本）
    g_captureRetAddr = reinterpret_cast<ULONG_PTR>(_ReturnAddress());  // ntdll 计时器派发器返回地址
    ULONG_PTR low = 0, high = 0;
    GetCurrentThreadStackLimits(&low, &high);
    // 在栈高位向下取 16 字节对齐地址 T，令 Rsp = T - 8 满足 x64 函数入口 Rsp % 16 == 8
    ULONG_PTR t = (high - 0x100) & ~static_cast<ULONG_PTR>(0xF);
    ULONG_PTR slot = t - 8;
    if (slot < low || slot + 8 > high || (slot % 16) != 8 || (slot % 8) != 0) {
        InterlockedExchange(&g_captureError, 1);
    } else {
        *reinterpret_cast<ULONG_PTR*>(slot) = g_captureRetAddr;  // 步骤函数 ret 后回到 ntdll
        g_stepReturnRsp = slot;
    }
    InterlockedExchange(&g_captureDone, 1);
    SetEvent(g_captureEvent);  // 事件同步替代上游 Ekko 的 50 ms 超时猜测
}
// NtContinueCallback：各步骤计时器回调，以 FALSE 调 NtContinue 切换到预置 ROP CONTEXT。
// 非 0 NTSTATUS 表示上下文非法；置 g_lastNtStatus 并唤醒对应步事件，防止主线程挂死。
VOID CALLBACK NtContinueCallback(PVOID param) {
    NTSTATUS st = g_pfnNtContinue(static_cast<PCONTEXT>(param), FALSE);
    if (st != 0) {
        InterlockedExchange(&g_lastNtStatus, static_cast<LONG>(st));
        LONG step = InterlockedExchangeAdd(&g_currentStep, 0);
        if (step >= 0 && step < static_cast<LONG>(kStepCount)) SetEvent(g_stepEvents[step]);
    }
}
// captureTimerContext：调度并等待捕获回调，核对返回地址归属并构造链尾 savedCtx；输入 ntdll 句柄。
// 失败分支：计时器创建失败 E_INTERNAL(2)、捕获超时 E_TIMEOUT(2)、返回槽或归属非法 E_VERIFY(3)。
void captureTimerContext(HMODULE ntdll) {
    if (!CreateTimerQueueTimer(&g_captureTimer, g_queue, CaptureCallback, nullptr,
                               0, 0, WT_EXECUTEINTIMERTHREAD | WT_EXECUTEONLYONCE))
        throw CardError(2, "E_INTERNAL", "CreateTimerQueueTimer(capture) failed: " +
                                        winErr(GetLastError()));
    emitLog(1, "INFO", "capture.scheduled", 0, "timer-thread context capture scheduled");
    if (WaitForSingleObject(g_captureEvent, 5000) != WAIT_OBJECT_0 ||
        !g_captureDone || g_captureError || !g_stepReturnRsp)
        throw CardError(g_captureError ? 3 : 2, g_captureError ? "E_VERIFY" : "E_TIMEOUT",
                        "RtlCaptureContext callback did not complete cleanly");
    DeleteTimerQueueTimer(g_queue, g_captureTimer, INVALID_HANDLE_VALUE);
    g_captureTimer = nullptr;
    // 返回地址必须落在 ntdll 派发器内，否则 ret 落点不可信
    if (!isInModule(ntdll, reinterpret_cast<const void*>(g_captureRetAddr)))
        throw CardError(3, "E_VERIFY", "captured return address is outside ntdll");
    // 二次登记：把捕获后才知道的返回槽 [T-8] 纳入排除表并复验目标区
    ULONG_PTR anchor = reinterpret_cast<ULONG_PTR>(&g_captureRetAddr);
    buildExclusions(g_stepReturnRsp, &anchor);
    verifyTargetRange(g_state.Base, g_state.Length, g_state.PageSize, kMaxPages);
    // 链尾 NtContinue(&savedCtx, FALSE) 归一到已校验的 ntdll 返回槽，恢复计时器线程原本的执行姿态
    g_savedCtx = g_baseCtx;
    g_savedCtx.Rip = g_captureRetAddr;
    g_savedCtx.Rsp = g_stepReturnRsp;
    g_savedCtx.ContextFlags = CONTEXT_FULL;
    emitLog(1, "INFO", "capture.ok", 0, "timer thread context captured; return slot validated");
}
// buildStepContexts：从 g_baseCtx 派生 6 份 ROP CONTEXT，仅替换 Rip/Rsp/Rcx 与清零易失参数寄存器。
// 失败分支：无独立失败；DoneEvent 已在 initEventsAndTarget 创建并核对。
void buildStepContexts() {
    const PFN_STEP fns[kStepCount] = {
        &RopProtRW, &RopMemEnc, &RopDelay, &RopMemDec, &RopProtRX, &RopSetEvt
    };
    for (DWORD i = 0; i < kStepCount; ++i) {
        g_ropCtx[i] = g_baseCtx;
        g_ropCtx[i].Rsp = g_stepReturnRsp;                         // 返回槽 [Rsp]=ntdll 地址
        g_ropCtx[i].Rip = reinterpret_cast<DWORD64>(fns[i]);       // NtContinue 恢复后的入口
        g_ropCtx[i].Rcx = reinterpret_cast<DWORD64>(&g_state);     // x64 ABI 首参 RCX = SharedState*
        g_ropCtx[i].Rdx = g_ropCtx[i].R8 = g_ropCtx[i].R9 = 0;     // 清零其余参数寄存器避免误用
        g_ropCtx[i].ContextFlags = CONTEXT_FULL;                   // 恢复全部整数寄存器
    }
}
```
条件：见卡头前提；捕获回调须在 5000 ms 内置事件，`_ReturnAddress()` 须落在 `ntdll` 内，栈返回槽须 16 字节对齐；`g_savedCtx` 与 6 份 `g_ropCtx` 全部位于 EXE 映像排除区。
检测/噪声：`CreateTimerQueueTimer(WT_EXECUTEINTIMERTHREAD|WT_EXECUTEONLYONCE)` 使回调在 `TppWorkerThread` 上以 APC 执行，随后同步 `DeleteTimerQueueTimer`；`capture.ok` 仅记阶段成功，不含地址。

### 12. 六步 ROP 步骤函数（RopProtRW 至 RopSetEvt）

本段实现 6 份 `CONTEXT` 的入口函数，对应 ROP 链中的 6 个调用节点：`RopProtRW` 改 `PAGE_READWRITE`、`RopMemEnc` 以 `SystemFunction032` 加密、`RopDelay` 非可警告等待 `<SLEEP_MS>`、`RopMemDec` 解密并回读摘要、`RopProtRX` 按页恢复基线、`RopSetEvt` 经 `NtSetEvent` 置完成事件并 `NtContinue(&savedCtx, FALSE)` 收尾。失败时统一经 `stepFail` 唤醒当前步事件，避免主线程挂死。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 12/14 段：六步 ROP 步骤函数
// stepFail：步骤内失败时记录 ERROR 并置当前步事件，交由 runStepChain 抛对应 CardError 并触发守卫恢复。
void stepFail(SharedState* s, const std::string& detail) {
    InterlockedExchange(&s->LastStatus, 1);
    LONG step = InterlockedExchangeAdd(&g_currentStep, 0);
    if (step >= 0 && step < static_cast<LONG>(kStepCount)) SetEvent(g_stepEvents[step]);
    emitLog(3, "ERROR", "step.failed", 3, detail);
}
// RopProtRW：第一步，把目标区降权为 PAGE_READWRITE（不可执行），供原地 RC4 加密。
// 输入 RCX=&g_state；失败经 stepFail 返回，不修改 ProtChanged 日志。
VOID NTAPI RopProtRW(SharedState* s) {
    DWORD old = 0;
    if (!VirtualProtect(s->Base, s->Length, PAGE_READWRITE, &old)) {
        stepFail(s, "VirtualProtect(PAGE_READWRITE) failed: " + winErr(GetLastError()));
        return;
    }
    InterlockedExchange(&s->ProtChanged, 1);
    emitLog(1, "INFO", "rop.protect.rw", 0, "target protection switched RW",
            nullptr, static_cast<long long>(s->Length));
}
// RopMemEnc：第二步，SystemFunction032(&Img, &Key) 以 16 字节 RC4 密钥原地加密目标区。
// 参数顺序按真实签名 (Data, Key)；加密与改保护使用同一 Base/Length，防止明文可执行窗口。
VOID NTAPI RopMemEnc(SharedState* s) {
    if (s->Img.Buffer != s->Base || s->Img.Length != s->Length || s->KeyDesc.Length != 16) {
        stepFail(s, "USTRING descriptor mismatch before encryption");
        return;
    }
    NTSTATUS st = g_pfnSysFunc032(&s->Img, &s->KeyDesc);
    if (st != 0) {
        stepFail(s, "SystemFunction032 encrypt failed");
        return;
    }
    InterlockedExchange(&s->EncryptedBytes, static_cast<LONG>(s->Length));
    emitLog(1, "INFO", "rop.mem.enc", 0, "SystemFunction032 RC4 encryption finished",
            nullptr, static_cast<long long>(s->Length));
}
// RopDelay：第三步，WaitForSingleObjectEx(g_hEvent, <SLEEP_MS>, FALSE) 形成睡眠窗口。
// FALSE 表示非可警告等待，符合 WT_EXECUTEINTIMERTHREAD 回调约束；WAIT_TIMEOUT 为正常到期。
VOID NTAPI RopDelay(SharedState* s) {
    DWORD wr = WaitForSingleObjectEx(s->SleepEvent, s->SleepMs, FALSE);
    InterlockedExchange(&s->WaitResult, static_cast<LONG>(wr));
    if (wr != WAIT_TIMEOUT && wr != WAIT_OBJECT_0) {
        stepFail(s, "WaitForSingleObjectEx failed");
        return;
    }
    emitLog(1, "INFO", "rop.delay", 0,
            wr == WAIT_TIMEOUT ? "sleep window elapsed" : "sleep window aborted by recovery",
            nullptr, -1, static_cast<long long>(s->SleepMs));
}
// RopMemDec：第四步，以同一 16 字节密钥再调 SystemFunction032 解密并核对 FNV-1a 摘要。
// 若摘要不符，说明加密期目标区被外部改写或上下文错乱，记步骤失败并进入强制恢复。
VOID NTAPI RopMemDec(SharedState* s) {
    NTSTATUS st = g_pfnSysFunc032(&s->Img, &s->KeyDesc);
    if (st != 0) {
        stepFail(s, "SystemFunction032 decrypt failed");
        return;
    }
    auto* p = static_cast<BYTE*>(s->Base);
    if (fnv1a64(p, s->Length) == s->OrigHash) {
        InterlockedExchange(&s->IntegrityOk, 1);
        InterlockedExchange(&s->EncryptedBytes, 0);
    } else {
        stepFail(s, "post-decrypt digest mismatch");
        return;
    }
    emitLog(1, "INFO", "rop.mem.dec", 0, "SystemFunction032 RC4 decrypt and digest verified",
            nullptr, static_cast<long long>(s->Length));
}
// RopProtRX：第五步，按 VirtualQuery 记录的基线逐页恢复可执行保护（演示区基线为 PAGE_EXECUTE_READ）。
// 上游 Ekko 统一恢复 PAGE_EXECUTE_READWRITE；按页恢复避免把原本 RX 的页多留写权限。
VOID NTAPI RopProtRX(SharedState* s) {
    auto* p = static_cast<BYTE*>(s->Base);
    for (DWORD i = 0; i < s->PageCount && i < kMaxPages; ++i) {
        DWORD old = 0;
        if (!VirtualProtect(p + static_cast<SIZE_T>(i) * s->PageSize,
                            s->PageSize, s->Baseline[i], &old)) {
            stepFail(s, "VirtualProtect(restore) failed: " + winErr(GetLastError()));
            return;
        }
    }
    InterlockedExchange(&s->ProtChanged, 0);
    emitLog(1, "INFO", "rop.protect.rx", 0, "baseline executable protection restored",
            nullptr, static_cast<long long>(s->Length));
}
// RopSetEvt：第六步，NtSetEvent 置完成事件，置步确认事件，再以 NtContinue(&savedCtx, FALSE) 恢复执行。
// 此函数不返回调用方；若 savedCtx 非法导致 NtContinue 返回非 0，则步事件超时触发 RecoveryGuard。
VOID NTAPI RopSetEvt(SharedState* s) {
    NTSTATUS st = g_pfnNtSetEvent(s->DoneEvent, nullptr);
    if (st != 0) {
        stepFail(s, "NtSetEvent failed");
        return;
    }
    SetEvent(g_stepEvents[5]);  // 宿主侧步确认事件，与 NtSetEvent 的完成事件分开
    emitLog(1, "INFO", "rop.set.evt", 0, "NtSetEvent signaled; restoring savedCtx");
    g_pfnNtContinue(&g_savedCtx, FALSE);  // 链尾恢复真实计时器线程上下文
    stepFail(s, "NtContinue(&savedCtx, FALSE) returned non-zero");
}
```
条件：见卡头前提；`SystemFunction032` 仅 RC4 且两次调用须使用同一 16 字节密钥；`RopDelay` 必须传 `FALSE`；`RopSetEvt` 依赖 `g_savedCtx` 的返回槽已通过 ntdll 归属校验。
检测/噪声：S2/S4 产生 `SystemFunction032` 调用与 `rop.mem.enc`/`rop.mem.dec` 日志，睡眠窗内目标区为高熵 `PAGE_READWRITE`；S1/S5 产生 `VirtualProtect` 页保护翻转；S3 对应计时器线程 `WaitForSingleObjectEx` 等待。

### 13. 六步上下文链顺序驱动与逐事件确认

本段实现 `runStepChain`：按固定顺序为每步创建一次性 `NtContinueCallback` 计时器，等待对应步事件后同步删除计时器，检查 `NTSTATUS`、保护变更、加解密字节日志与摘要一致性；任一步超时或校验失败即抛 `CardError`，交由 `RecoveryGuard` 强制恢复。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 13/14 段：六步上下文链顺序驱动与逐事件确认
// runStepChain：按 RopProtRW→RopMemEnc→RopDelay→RopMemDec→RopProtRX→RopSetEvt 顺序驱动。
// 输入无（睡眠时长来自四层合并后的 g_state.SleepMs）；失败分支：计时器创建失败 E_PERM(4)/E_INTERNAL(2)、
// 步等待超时 E_TIMEOUT(2)、NtContinue 非 0 或状态校验不符 E_VERIFY(3)。
void runStepChain() {
    const char* names[kStepCount] = {
        "rop.protect.rw", "rop.mem.enc", "rop.delay",
        "rop.mem.dec", "rop.protect.rx", "rop.set.evt"
    };
    for (DWORD i = 0; i < kStepCount; ++i) {
        // 每步清零状态字段，避免上一步残留值影响判定
        InterlockedExchange(&g_lastNtStatus, 0);
        InterlockedExchange(&g_state.LastStatus, 0);
        InterlockedExchange(&g_currentStep, static_cast<LONG>(i));
        HANDLE hTimer = nullptr;
        // 一次性计时器以 &g_ropCtx[i] 为参数调 NtContinueCallback，事件确认后再排下一步
        if (!CreateTimerQueueTimer(&hTimer, g_queue, NtContinueCallback, &g_ropCtx[i],
                                   0, 0, WT_EXECUTEINTIMERTHREAD | WT_EXECUTEONLYONCE)) {
            DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "CreateTimerQueueTimer(step) failed: " + winErr(e));
        }
        g_stepTimers[i] = hTimer;
        // S3 需覆盖 <SLEEP_MS> 等待并留 15 秒调度余量，其余步 5 秒超时
        DWORD wr = WaitForSingleObject(g_stepEvents[i], (i == 2) ? (g_state.SleepMs + 15000) : 5000);
        if (!DeleteTimerQueueTimer(g_queue, hTimer, INVALID_HANDLE_VALUE))
            emitLog(2, "WARN", "timer.deleted", 2, "DeleteTimerQueueTimer reported failure");
        g_stepTimers[i] = nullptr;
        if (wr != WAIT_OBJECT_0) throw CardError(2, "E_TIMEOUT", "step event wait timed out");
        if (g_lastNtStatus || g_state.LastStatus)
            throw CardError(3, "E_VERIFY", "NtContinue or step function reported failure");
        InterlockedExchange(&g_currentStep, -1);
        // 记录本步完成事件，便于与页保护/内存采样时间戳对齐
        emitLog(1, "INFO", names[i], 0, std::string("ROP step finished: ") + names[i]);
        if (i == 0 && !g_state.ProtChanged)
            throw CardError(3, "E_VERIFY", "RopProtRW did not complete");
        if (i == 1 && g_state.EncryptedBytes != static_cast<LONG>(g_state.Length))
            throw CardError(3, "E_VERIFY", "RopMemEnc did not cover whole region");
        if (i == 3 && (!g_state.IntegrityOk || g_state.EncryptedBytes != 0))
            throw CardError(3, "E_VERIFY", "RopMemDec integrity check failed");
        if (i == 4 && g_state.ProtChanged)
            throw CardError(3, "E_VERIFY", "RopProtRX did not restore baseline");
    }
    // 主线程等待链尾 NtSetEvent 置位的完成事件，确认计时器线程已返回 ntdll
    if (WaitForSingleObject(g_state.DoneEvent, g_state.SleepMs + 15000) != WAIT_OBJECT_0)
        throw CardError(2, "E_TIMEOUT", "completion event wait timed out");
    emitLog(1, "INFO", "chain.done", 0, "all six ROP steps and savedCtx restore confirmed");
}
```
条件：见卡头前提；S3 等待上限为 `<SLEEP_MS>+15000` 毫秒，其余步为 5000 毫秒；`CreateTimerQueueTimer` 遇 `ERROR_ACCESS_DENIED` 退出 4（`E_PERM`），其他创建失败/等待超时退出 2（`E_TIMEOUT`/`E_INTERNAL`），状态校验失败退出 3（`E_VERIFY`）。
检测/噪声：每轮共创建并删除 1 个捕获 + 6 个 `WT_EXECUTEINTIMERTHREAD` 计时器，回调线程上出现连续 `NtContinue`；S1/S5 产生页保护翻转，S2/S4 产生 `SystemFunction032` 与高熵窗口，S6 产生 `NtSetEvent`。

### 14. 正常收尾、run 编排与 main 异常兜底

本段包含 `finishAndCleanup`（核对状态日志归零、删除计时器队列、关闭事件、释放自动演示区并清 `g_busy`）、`printHelp`、`run` 主流程编排（页大小与参数校验、配置合并、导出解析、只读自检、抢占重入锁并持有 `RecoveryGuard` 执行六步链）以及 `main` 的分层异常兜底。

```cpp
// Ekko变体NtContinue睡眠掩码.cpp 第 14/14 段：正常收尾、run 编排与 main 异常兜底
// finishAndCleanup：六步链全部成功后的收尾；核对状态日志一致性后删除队列、关闭事件并释放自有演示区。
// 无返回值；若状态日志未归零则抛 E_VERIFY(3)，由仍存活的 RecoveryGuard 执行强制恢复。
void finishAndCleanup(bool ownsRegion) {
    if (g_state.ProtChanged || g_state.EncryptedBytes || !g_state.IntegrityOk)
        throw CardError(3, "E_VERIFY", "state journal not clean after chain completion");
    if (g_queue) { DeleteTimerQueue(g_queue); g_queue = nullptr; }
    for (DWORD i = 0; i < kStepCount; ++i)
        if (g_stepEvents[i]) { CloseHandle(g_stepEvents[i]); g_stepEvents[i] = nullptr; }
    if (g_state.DoneEvent) { CloseHandle(g_state.DoneEvent); g_state.DoneEvent = nullptr; }
    if (g_captureEvent) { CloseHandle(g_captureEvent); g_captureEvent = nullptr; }
    if (g_hEvent) { CloseHandle(g_hEvent); g_hEvent = nullptr; }
    if (ownsRegion) VirtualFree(g_state.Base, 0, MEM_RELEASE);
    g_state.Base = nullptr; g_state.Length = 0;
    InterlockedExchange(&g_busy, 0);
}
// printHelp：输出用法与占位符说明；不读取配置、不查询内存，返回无值。
void printHelp() {
    std::printf("Usage: Ekko变体NtContinue睡眠掩码.exe [options]\n"
                "  --config <path>        JSON config (default ./cskf.json)\n"
                "  --log-level <LEVEL>    DEBUG/INFO/WARN/ERROR\n"
                "  --sleep-ms <ms>        <SLEEP_MS>: 1..300000 (default 10000)\n"
                "  --rc4-key-hex <hex>    <RC4_KEY>: 32 hex chars, 16 bytes\n"
                "  --image-base <hex>     <IMAGE_BASE>: page-aligned MEM_PRIVATE region in self\n"
                "  --demo-size <bytes>    auto demo region: 4096..1048576 (default 4096)\n"
                "  --selftest             read-only range and exclusion check\n"
                "  --help                 show this help\n");
}
// run：主流程编排；先取系统信息并校验 x64 与页大小，再解析参数、合并配置与解析导出；
// --selftest 直接返回；正式路径抢占重入锁并持有 RecoveryGuard 顺序执行上下文捕获与六步链。
int run(int argc, char** argv) {
    GetSystemInfo(&g_sysInfo);
#ifndef _WIN64
    throw CardError(3, "E_VERIFY", "x64 build required");
#endif
    if (g_sysInfo.dwPageSize != 4096)
        throw CardError(3, "E_VERIFY", "unexpected page size; Baseline array assumes 4096 bytes");
    Options o = parseArgs(argc, argv);
    if (o.help) { printHelp(); return 0; }
    if (o.demoSize < 4096 || o.demoSize > kMaxDemoBytes || o.demoSize % g_sysInfo.dwPageSize)
        throw CardError(1, "E_ARG", "--demo-size must be 4096..1048576 and page aligned");
    loadConfig(o);
    resolveExports();
    ULONG_PTR anchor = reinterpret_cast<ULONG_PTR>(&g_state.Img);
    buildExclusions(0, &anchor);
    if (o.selftest) return runSelftest(o);
    enterExclusive();
    RecoveryGuard guard;
    bool ownsRegion = initEventsAndTarget(o);
    captureTimerContext(g_ntdll);
    buildStepContexts();
    runStepChain();
    finishAndCleanup(ownsRegion);
    guard.dismissed = true;  // 全部清理完毕才豁免守卫
    emitLog(1, "INFO", "chain.ok", 0, "ROP/NtContinue sleep mask finished; timers deleted");
    return 0;
}
}  // namespace
// main：程序入口；调用 run 并分层捕获 CardError、std::exception 与未知异常，统一向 stderr 写 fatal 并返回 0–4。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；`finishAndCleanup` 须在六步链与完成事件全部确认后调用；`guard.dismissed = true` 只在所有清理完成后设置，此前任何异常都会触发 `RecoveryGuard` 强制恢复。
检测/噪声：成功路径产生 `chain.ok` 与自动演示区 `VirtualFree`；`fatal` 日志按 `CardError` 的 code/shortCode 输出 rc=0–4，不写目标字节、密钥或绝对地址；`--help`/`--selftest` 不创建计时器。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不查询内存 | 0 | `E_OK` |
| `--selftest` | 只做四层配置合并、`GetModuleHandleA(NULL)` 的 `USTRING` 示范、排除表与页范围核对；`stdout` 输出 `selftest ok: mode=... pages=... exclusions=... no_memory_write=1`，不分配内存、不改保护、不排定时器 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常 6 步 ROP 链 | 捕获 `savedCtx` → 事件同步执行 `RopProtRW`/`RopMemEnc`/`RopDelay`/`RopMemDec`/`RopProtRX`/`RopSetEvt` → 链尾 `NtContinue(&savedCtx, FALSE)` → 删除队列并释放自动演示区 | 0 | `E_OK`（`capture.ok`/`rop.mem.enc`/`rop.protect.rx`/`chain.ok`） |
| 目标区与排除区重叠、非 `MEM_COMMIT`/`MEM_PRIVATE`/可执行、页数超 4096 | 在 `VirtualProtect` 之前拒绝，不改任何内存 | 3 | `E_VERIFY`（`fatal`） |
| `RtlCaptureContext` 回调超时、返回槽不可用或 `_ReturnAddress()` 不在 `ntdll` | 删除捕获计时器并退出，不进入 6 步链 | 2 或 3 | `E_TIMEOUT` / `E_VERIFY` |
| `NtContinue` 返回非 0 `NTSTATUS`、步函数失败或任一步完成事件等待超时 | `RecoveryGuard` 解密、逐页恢复基线、置 `g_hEvent`、非阻塞删除计时器/队列并关闭事件 | 2 或 3 | `E_TIMEOUT` / `E_VERIFY`（`recovery.forced`） |
| 解密后 FNV-1a 摘要不符 | 判定加密期目标区被改写或上下文错乱，记 `step.failed` 并触发强制恢复 | 3 | `E_VERIFY`（`recovery.forced`） |
| gadget/函数地址随 Windows 版本失效、CFG/CET 阻止 `NtContinue` 恢复伪造上下文 | 纯 gadget 变体在 `NtContinue` 阶段即跳转失败或崩溃；本卡包装函数变体由 `NtContinue` 非 0 返回与步超时兜底（CFG/CET 实际约束随构建变化，未实测） | 2 或 3 | `E_TIMEOUT` / `E_VERIFY`（`recovery.forced`）；硬件异常时须重启靶场进程 |
| `SystemFunction032` 仅提供 RC4、缺失或需 AES | 导出缺失时退出 3；需 AES 时须自备 `BCryptEncrypt`/`BCryptDecrypt` 替换 `RopMemEnc`/`RopMemDec`，不能直接把 AES 密钥长度传给 `USTRING Key{Length=16}` | 3 | `E_VERIFY` |
| 加密期异常访问（页边界/并发读写/提前执行）崩溃 | 页保护与 `USTRING.Length` 不一致或外部线程访问加密区时触发访问违例；`/EHa` 可兜底部分 SEH，不可恢复硬件异常须终止自有靶场进程或恢复快照 | 2 或崩溃 | `E_INTERNAL` / `recovery.forced` |
| `VirtualProtect`/`VirtualAlloc` 返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS` | 不写目标区（若在 S1 之后则按状态日志尝试回滚），按权限错误退出（CFG/ACG/CET 环境下的预期失败面） | 4 | `E_PERM` |
| 重入、非 x64、页大小非 4096、`ntdll.dll` 不在 System32 或导出不在模块内 | `InterlockedCompareExchange` 拒绝重入；其余运行期拒绝，不改保护 | 3 | `E_VERIFY` |
| 显式 `--config` 不存在或不可读 | 不继续合并，退出 1（拒绝访问退出 4） | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| `--log-level` 非枚举、`--sleep-ms`/`--demo-size` 越界、`--image-base` 非页对齐、`--rc4-key-hex` 非 32 位十六进制 | 参数校验失败 | 1 | `E_ARG` |

## 对应检测观测

以下观测点按库内 [检测映射：睡眠混淆与内存加密](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md) 第 1–5 节（观测层次 1、判据 1–5、盲区表）与 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md) 第 5.1、7、9 节整理，并对应 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本 manifest 为准，规则名与阈值**写卡时回填**。

- **页保护周期性翻转（判据 1，睡眠混淆关联 ID：页保护翻转）**：`RopProtRW` 用 `VirtualProtect` 把目标 `MEM_PRIVATE` 页由 `PAGE_EXECUTE_READ`（`0x20`，演示区基线）降为 `PAGE_READWRITE`（`0x04`），睡眠 `<SLEEP_MS>` 后 `RopProtRX` 逐页恢复基线；上游 Ekko 恢复 `PAGE_EXECUTE_READWRITE`（`0x40`），规则应同时覆盖两种还原值。以 10–100 ms 间隔连续 `VirtualQuery`/`NtQueryVirtualMemory` 采样 `MEMORY_BASIC_INFORMATION.Protect`/`State`/`Type` 可见 `RX/RWX → RW → RX/RWX` 翻转；ETW-TI `Microsoft-Windows-Threat-Intelligence` 的 `NtProtectVirtualMemory` 事件可带 `BaseAddress`、`RegionSize`、`OldProtect`/`NewProtect` 与 `CallStack`/`Rip`（字段随 build 变化，需 Anti-Malware PPL/LightProtection 消费权限）。Sysmon 无通用页保护事件，不能凭「无 Sysmon 告警」判无行为。具体规则名与阈值**写卡时回填**。
- **高熵密文窗口与扫描时机（判据 2，睡眠混淆关联 ID：高熵私有页）**：睡眠窗口内目标页为 `PAGE_READWRITE` 且经 `SystemFunction032` RC4 后呈高熵，无 `MZ`/PE 头、字符串与 opcode 特征；按「私有可执行页」枚举的扫描器（pe-sieve 类）此时跳过，但同一区前后熵值跳变与可读高熵块可启发式命中，误报来自 JIT、压缩数据与加密缓存。唤醒后保护恢复、字节解密，明文窗口可再次被扫描命中，故需把页快照、熵采样与 ETW-TI 时间戳对齐。内存中 `USTRING`（`Length`/`MaximumLength`/`Buffer`，24 字节）指向 16 字节密钥区是该类实现的弱特征。具体 YARA 规则名与阈值**写卡时回填**。
- **`NtContinue` 链与异常调用方地址（判据 3、5，睡眠混淆关联 ID：NtContinue 链）**：`CreateTimerQueueTimer(..., WT_EXECUTEINTIMERTHREAD|WT_EXECUTEONLYONCE)` 使回调以 APC 在 `TppWorkerThread` 上执行，本卡每轮 1 个捕获回调 + 6 个 `NtContinueCallback`，回调以 `FALSE` 调 `NtContinue` 切换至 `g_ropCtx[i]`，链尾 `NtContinue(&savedCtx, FALSE)` 恢复非调用方上下文。`NtProtectVirtualMemory` 与 `SystemFunction032` 的调用栈顶端落在 `NtContinue` 或私有/非模块地址（本卡为 EXE 内步骤包装帧，纯 gadget 变体为 ntdll gadget 帧），而正常 `kernelbase!VirtualProtect` 包装帧缺失；`RtlVirtualUnwind` 对无 unwind 信息的手写栈可能断帧。ETW-TI 若提供 `NtContinue`/`NtQueueApcThread` 事件，同一计时器线程短时间连续出现 `NtContinue` 是强特征；内核 ETW `Microsoft-Windows-Kernel-Process` 可见短生命周期 `TppWorkerThread` 创建/退出，`Microsoft-Windows-Kernel-Timer`（依版本）与句柄枚举可见瞬时 timer-queue 对象。具体规则名与阈值**写卡时回填**。
- **等待与线程栈（判据 4、6）**：`RopDelay` 的 `WaitForSingleObjectEx(g_hEvent, <SLEEP_MS>, FALSE)` 对应 `NtWaitForSingleObject` 等待，计时器线程 `WaitReason` 常见 `UserRequest`/`WrQueue`，栈上出现 `VirtualProtect`/`SystemFunction032` 返回地址碎片或无法展开的非模块帧；`g_hEvent` 与 `g_doneEvent` 在睡眠窗口内增加、链尾经 `NtSetEvent` 置位。误报来自线程池密集程序与调试器等待。
- **Sysmon 与关联事件**：同进程自改页与计时器回调**不产生** Sysmon 8（`CreateRemoteThread`）、10（`ProcessAccess`，`GrantedAccess` 含 `PROCESS_VM_WRITE` 0x20/`PROCESS_VM_OPERATION` 0x8）；直接运行靶场 EXE 可见 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）与安全日志 4688（含命令行时）。睡眠混淆本身不加载新模块，Sysmon 7（`ImageLoad`）通常不直接命中；`advapi32.dll` 未加载时 `LoadLibraryW` 可能触发一次 EID 7。字段与配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)；周边规则方向见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md) 与 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。
- **ATT&CK 与检测映射回填**：`T1027`（Obfuscated Files or Information，<https://attack.mitre.org/techniques/T1027/>，睡眠期内存内容加密与高熵规避特征扫描）；关联 `T1620`（Reflective Code Loading，<https://attack.mitre.org/techniques/T1620/>，内存驻留代码在睡眠期加密/恢复的形态）。库内睡眠混淆关联判据 ID 已回填至上述各条（判据 1–5），具体规则名、Sigma/YARA 条目与告警阈值在[检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md) 中**写卡时回填**，未编造已实现规则。

## 清理与回滚

- 程序内正常清理：1 个捕获计时器与 6 个步骤计时器在各自确认后以 `DeleteTimerQueueTimer(hQueue, hTimer, INVALID_HANDLE_VALUE)` 同步删除，`runStepChain` 末尾删除 `g_queue`；`finishAndCleanup` 关闭 `g_hEvent`、`g_doneEvent`、`g_captureEvent` 与 6 个步事件，自动分配的演示区用 `VirtualFree(..., MEM_RELEASE)` 释放，外部 `<IMAGE_BASE>` 指定区不释放。
- 异常强制恢复：任何 `CardError`、C++ 异常或 `/EHa` 捕获的 SEH 异常都会触发 `RecoveryGuard` 析构，置 `g_hEvent` 中止等待、按 `SystemFunction032` 解密、逐页恢复 `Baseline[]`、非阻塞删除残留计时器与队列并关闭事件，记 `recovery.forced`。若加密期发生不可恢复硬件异常或恢复路径自身失败（页面不可读、`VirtualProtect` 被拒），终止已确认的自建靶场进程或恢复测试虚拟机快照；不手工改写系统 DLL。
- 复验方法：用 `--selftest` 不改动内存地核对配置、排除区与页范围；正式运行后检查 `stderr` 最后一条 `chain.ok` 或 `recovery.forced`，确认 `g_busy` 随进程退出释放、自动演示区不再存在；若对 `<IMAGE_BASE>` 指定区复验，用 `VirtualQuery` 核对每页 `Protect` 与运行前一致、字节 FNV-1a 摘要与运行前一致。
- 删除测试产物：删除编译产生的 `Ekko变体NtContinue睡眠掩码.exe`、`.obj`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志、密钥文件或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_SLEEP_MS`、`CSKF_RC4_KEY`、`CSKF_IMAGE_BASE`、`CSKF_CONFIG`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_SLEEP_MS CSKF_RC4_KEY CSKF_IMAGE_BASE CSKF_CONFIG CSKF_LOG_LEVEL`）；若为采集临时启用 ETW 会话、Sysmon 配置或 Analytic 通道，用备份配置恢复并停掉自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-216 需求行与交付约定）。
- [Ekko 计时器睡眠混淆](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)（R-C2X-37：计时器线程上下文捕获、返回槽与排除区、异常恢复范式）；[检测映射：睡眠混淆与内存加密](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md) 与 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/机制与源码拆解.md)（Ekko 六步链、USTRING 参数顺序、判据与盲区，均为静态阅读，未实机验证）。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)：事件字段、规则方向与 ATT&CK 编号对照。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| CreateTimerQueueTimer function (threadpoollegacyapiset.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/threadpoollegacyapiset/nf-threadpoollegacyapiset-createtimerqueuetimer> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，文档 `ms.date 12/05/2018` | 文档 CC BY 4.0 |
| VirtualProtect function (memoryapi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> | 同上 commit，文档 `ms.date 02/05/2024` | 文档 CC BY 4.0 |
| Timer Queues / Asynchronous Procedure Calls | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/sync/timer-queues> ；<https://learn.microsoft.com/en-us/windows/win32/sync/asynchronous-procedure-calls> | 库内归档 commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| Ekko（Cracked5pider） | Cracked5pider | <https://github.com/Cracked5pider/Ekko> | 库内登记 commit `91c28afef00b9832cbcdddcee0298d32448a993a`（2022-08-24）；未复制源码 | 克隆提交处无 `LICENSE`，许可待上游补充（仅作机制描述出处） |
| MITRE ATT&CK：T1027 Obfuscated Files or Information；T1620 Reflective Code Loading | The MITRE Corporation | <https://attack.mitre.org/techniques/T1027/> ；<https://attack.mitre.org/techniques/T1620/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、GUID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游 Ekko 源码未并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，示例时间戳、摘要与演示区字节模式均为虚构或运行时派生；`SystemFunction032` 为 Windows 未文档化导出，实际可用性与行为随版本变化。
取得日期：2026-12-23。
