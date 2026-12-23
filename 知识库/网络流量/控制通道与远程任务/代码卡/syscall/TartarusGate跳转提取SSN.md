# TartarusGate：检查 jmp 跳转模式提取 SSN（R-C2X-209）

语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机内运行，无需跨进程权限；`ntdll.dll` 从 System32 加载且导出代码页只读可读 ｜ 动作：`GetModuleHandleW(ntdll) → 解析 PE 导出目录并按地址升序收集 Nt* 桩 → 读取目标入口前 32 字节匹配 4C 8B D1 B8 <imm32> 直接取 SSN → 不匹配时按 E9/EB/FF 25/E8/0xCC 等偏移 0/3/4 跳转模式判定 hook → 沿导出地址序向前后扫描邻近未 hook 桩，按 SSN = s ± (target - neighbor) / stride 推算（stride 取相邻未 hook 桩地址差，常见 0x20/0x10）→ 0 ≤ SSN ≤ <MAX_SSN> 与相邻函数一致性校验 → 失败回退 FreshyCalls 排序或 Halo's Gate 扩展扫描；可选 --probe 在自有进程内以自建桩执行 NtClose 关闭自建事件以展示后续 syscall 位置` ｜ 占位符：`<NT_FUNCTION_NAME>`、`<MAX_SSN>`、`<STUB_STRIDE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-209 的完整可编译 C++17 单文件实现，源文件保存为 `TartarusGate跳转提取SSN.cpp`（UTF-8 无 BOM）。它面向防守方与学习者，在已授权的隔离靶场中说明 TartarusGate 式 SSN 解析的完整链路：先读目标 `Nt*` 桩前 32 字节尝试直接提取 `4C 8B D1 B8 <imm32>` 中的系统调用号；若入口被 inline hook 打断，则从跳转字节模式（`E9` 近跳转、`EB` 短跳转、`FF 25` 间接跳转、`E8` 近调用、`0xCC` 断点及偏移 0/3/4 的其他跳板）判定被 hook，再沿 `ntdll` 导出表的**地址升序**向前后寻找未被 hook 的邻近桩，用邻近桩的 SSN `s` 与两桩地址差、按 `stride` 归一化后推算目标 SSN，最后做范围与相邻一致性校验；两条失败回退分支分别复现 FreshyCalls 的导出排序映射与 Halo's Gate 的固定步长扩展扫描。

程序全程只读取本进程 `ntdll.dll` 的 PE 导出表与已提交 `MEM_IMAGE` 代码页，不改写任何系统 DLL、不跨进程读内存、不写注册表或服务、不联网、不做持久化。默认 `--selftest` 与正式解析路径均为**纯只读**；仅显式传入 `--probe` 时，才在自有进程内分配一页私有内存写入 11 字节无害测试桩（`mov r10, rcx; mov eax, <ssn>; syscall; ret`），用它关闭本程序自己 `CreateEventW` 创建的未命名事件句柄，以便观察「`syscall` 指令位于私有页而非 ntdll」的遥测差异，随后立即 `VirtualFree` 释放该页。没有任何真实载荷、真实 C2 地址、真实域名、凭据或密钥。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。算法依据库内 [Hell's Gate、Halo's Gate、Tartarus Gate、RecycledGate 算法对照](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md)、[FreshyCalls 关键代码注释](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/FreshyCalls-桩与解析注释.md)、[机制与源码拆解](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 与 [检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md)；上游 TartarusGate 仓库无 `LICENSE`，本卡不复制其源码，仅按机制独立编写。本卡为静态撰写与库内文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **桩入口字节与偏移语义**。Windows 10/11 x64 的未 hook `Nt*` 桩典型前 8 字节为 `4C 8B D1 B8 <imm32>`（`mov r10, rcx; mov eax, imm32`），其后在 Win10 TH2+ 常见 `F6 04 25 08 03 FE 7F`（`test byte ptr [0x7FFE0308], 1`）、`75 03`（`jne +3`）、`0F 05 C3`（`syscall; ret`），故整桩通常 0x20 字节；较早版本缺 `test/jne`，桩长 0x10 字节。本卡只把 `imm32` 高 16 位为 `0x0000` 的 `4C 8B D1 B8` 视作可信直接 SSN；在入口前 32 字节窗口内识别 hook 字节时，重点核对偏移 0（覆盖 `mov r10, rcx` 的 14 字节 `E9` 跳转）、偏移 3（覆盖 `mov eax` 的 `E9`）、偏移 4（`mov eax` 内或紧随其后的跳转）以及 `EB`/`FF 25`/`E8`/`0xCC`。只解析 `E9`/`EB` 的相对位移作为数值记录，**绝不跟随跳转目标执行或解引用 `FF 25` 指向的内存**。
2. **导出地址序与 stride 的关系**。清单行的 `SSN = s ± (target - neighbor) / stride` 依赖「相邻导出桩在内存中按 SSN 单调排列、地址步长固定」的经验布局。`stride` 不是写死的 0x20：先从**相邻且都未 hook、都能直接读到 SSN** 的两桩测量 `delta = addr[i+1] - addr[i]` 与 `ssnDelta = ssn[i+1] - ssn[i]`，仅在 `ssnDelta == 1` 时把 `delta` 记为候选步长（常见 0x20 或 0x10）；若 `<STUB_STRIDE>` 显式指定非零值且与实测冲突，直接判 `E_VERIFY` 退出，不用错误步长推算。订阅导出时过滤 `Ntdll*` 与 `NtGetTickCount`、`NtQuerySystemTime`、`NtCurrentTeb` 等不占服务号的导出，避免地址序下标与 SSN 错位。
3. **目标被 hook 时的邻居选择与一致性**。邻居必须满足「未被 hook 且能直接读出 `B8 imm32`」；向上、向下按 `step = 1..500` 交替扩展，以地址差整除 `stride` 得到倍数 `k`，再按目标在邻居的高/低地址方向取 `s ± k`。本卡比原始 Halo's Gate 多两项防守教学校验：① `0 ≤ SSN ≤ <MAX_SSN>`（以 64 位有符号整数运算，避免无符号下溢被误判为合法大数）；② 至少两个独立邻居给出相同 SSN，或单邻居结果与导出表地址序下标在容差内一致，否则要求回退。容差仅用于覆盖少量非系统调用导出空洞，Win11 较大空洞会触发保守失败，这是刻意的失败分支而非缺陷。
4. **两条回退分支的边界**。`FreshyCalls` 回退按过滤后 `Nt*` 导出的地址升序下标作为 SSN，并用最近未 hook 桩的 `B8 imm32` 做交叉核对；遇到 Win11 编号不连续时核对失败并继续回退。`Halo's Gate` 回退按固定 `<STUB_STRIDE>`（或已测 `stride`）直接对 `target ± idx * stride` 的原始地址读 32 字节并匹配 `4C 8B D1 B8 xx xx 00 00`，不要求候选地址属于导出表——这更贴近上游 Halo's Gate 的原始循环，也更容易把桩间填充字节误当桩，因此只用在校准失败后的最后一级，并附带范围与导出序合理性检查。三条路径全失败时按 `E_VERSION`（退出 3）返回，不猜测 SSN。
5. **只读与探针的安全边界**。`--selftest` 只做配置合并、导出解析、桩分类与 SSN 解析计算，不分配可执行页、不执行任何桩；正式解析路径同样只读。`--probe` 仅针对 `NtClose` 做无害验证：创建本进程未命名事件，用解析出的 `NtClose` SSN 组装自建桩关闭该句柄，若桩返回失败则兜底 `CloseHandle`；探针页永不复用于其他 API，且 `VirtualFree` 在返回前完成。禁用跨进程操作与真实 shellcode，避免把教学卡变成可直接投递的规避工具。

## 配置、占位符与日志

D02 第 2 节固定占位符中本卡只用到两项；`<NT_FUNCTION_NAME>`、`<MAX_SSN>`、`<STUB_STRIDE>` 来自 R-C2X-209 清单行，属本卡专有运行时参数，按同一四层优先级注入，不扩展 D02 固定表，也不把对应真实值硬编码进可提交源码（源码只保留 `#ifndef` 编译期默认宏）：

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别不写 |
| `<NT_FUNCTION_NAME>` | string，默认 `NtClose`；须以 `Nt` 开头且仅 `[A-Za-z0-9_]`，排除 `Ntdll*` | `nt_function_name` | `CSKF_NT_FUNCTION_NAME` | `CSKF_NT_FUNCTION_NAME_DEFAULT` | `--nt-function` | 待解析 SSN 的 `ntdll` 导出名（本卡专有） |
| `<MAX_SSN>` | uint32，默认 `4096`；范围 1–65536 | `max_ssn` | `CSKF_MAX_SSN` | `CSKF_MAX_SSN_DEFAULT` | `--max-ssn` | SSN 上界，`0 ≤ SSN ≤ <MAX_SSN>` 校验（本卡专有） |
| `<STUB_STRIDE>` | uint32，默认 `0x20`（32）；`0` 表示自动按相邻未 hook 桩测量，非零须与实测一致 | `stub_stride` | `CSKF_STUB_STRIDE` | `CSKF_STUB_STRIDE_DEFAULT` | `--stub-stride` | 邻居推算分母与 Halo's Gate 回退步长（本卡专有） |

本卡自有开关（命令行专有）：`--selftest`（只读导出、桩分类与解析自检）、`--probe`（仅在自有进程执行 `NtClose` 无害探针，默认关闭）、`--help`。合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 不存在/不可读退出 1（拒绝访问退出 4）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；数值越界、目标名不在合法字符集或日志级别非枚举退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验）：

```json
{
  "log_level": "INFO",
  "nt_function_name": "NtClose",
  "max_ssn": 4096,
  "stub_stride": 32
}
```
条件：仅在隔离靶场临时目录使用；不含真实地址、令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件不产生目标侧改动；`config.loaded` 只记合并后的日志级别、目标名与步长，不打印配置原文或绝对地址。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `tartarusgate`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`exports.parsed`、`stub.classified`、`ssn.direct`、`ssn.hook.detected`、`ssn.stride.inferred`、`ssn.neighbor.found`、`ssn.validated`、`ssn.fallback.freshycalls`、`ssn.fallback.halosgate`、`ssn.resolved`、`selftest.ok`、`probe.allocated`、`probe.done`、`probe.cleanup`、`fatal`。所有事件只记数值型 SSN、步长、相对偏移与模式名，不记绝对地址或内存字节。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"tartarusgate","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO target=NtClose max_ssn=4096 stride=32"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"tartarusgate","event":"exports.parsed","session_id":"","task_id":"","rc":0,"msg":"ntdll export stubs sorted by address","bytes":312}
{"ts":"2026-12-22T08:00:00.126Z","level":"WARN","component":"tartarusgate","event":"ssn.hook.detected","session_id":"","task_id":"","rc":0,"msg":"hook pattern E9 at offset 0; switching to neighbor scan"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"tartarusgate","event":"ssn.neighbor.found","session_id":"","task_id":"","rc":0,"msg":"neighbor scan resolved SSN=19 using 2 agreeing stubs"}
{"ts":"2026-12-22T08:00:00.129Z","level":"INFO","component":"tartarusgate","event":"ssn.resolved","session_id":"","task_id":"","rc":0,"msg":"resolved NtClose SSN=19 method=neighbor stride=32"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`ssn.hook.detected` 的 `WARN` 并不代表目标机正在遭受攻击，只反映只读扫描到了非标准桩字节；不写绝对地址、桩字节或令牌。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；SSN 解析成功且（若启用）`--probe` 成功并释放探针页 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`--log-level` 非枚举；`<MAX_SSN>`/`<STUB_STRIDE>` 越界；`<NT_FUNCTION_NAME>` 字符集非法；显式 `--config` 不存在或不可读（`E_ARG`）；目标名不在 `ntdll` 导出表中（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | 未预期 C++ 异常；非权限类系统 API 失败（如 `VirtualQuery` 在合法只读页上异常失败） |
| 3 | `E_JSON` / `E_VERIFY` / `E_VERSION` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；字段类型不符、非 x64、页大小非 4096、`ntdll.dll` 不在 System32、导出表越界、实测 stride 与 `<STUB_STRIDE>` 冲突、SSN 越界或相邻一致性失败（`E_VERIFY`）；三条解析路径全部失败（`E_VERSION`） |
| 4 | `E_PERM` | 配置文件读取被拒；`ntdll` 代码页读取被拒；`--probe` 的 `VirtualAlloc`/`VirtualProtect` 返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS` |

构建：`cl /nologo /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS TartarusGate跳转提取SSN.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `TartarusGate跳转提取SSN.exe`，编译产物不提交；校验：`TartarusGate跳转提取SSN.exe --selftest` 只读核对导出解析、桩分类与当前目标 SSN，退出 0 表示校验通过）。

## 代码单元

源码按职责分为 14 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `TartarusGate跳转提取SSN.cpp`。

### 1. 文件头、编译期宏默认与核心结构

本段给出编译前提、头文件集合、D02 占位符对应的编译期默认宏以及全部数据结构：`CardError` 承载退出码与短码，`Options` 保存四层合并后的配置与命令行出现标志，`ExportEntry` 保存按地址排序的导出名与地址，`HookKind`/`StubInfo` 描述桩的直接 SSN 与跳转模式，`ResolveResult` 记录解析方法、SSN、步长与邻居偏移。

```cpp
// TartarusGate跳转提取SSN.cpp 第 1/14 段：文件头、编译期宏默认与核心结构
// TartarusGate 跳转模式提取 SSN —— R-C2X-209，仅用于隔离靶场与自有进程的防守教学。
// 用途：只读解析 ntdll 导出与 Nt* 桩前 32 字节；hook 时按邻近未 hook 桩推算 SSN，
//       失败回退 FreshyCalls 排序或 Halo's Gate 扩展扫描；可选 --probe 展示 syscall 位置。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--log-level、--nt-function、--max-ssn、
//       --stub-stride、--selftest、--probe、--help。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、MSVC 19.3x x64；只用系统头文件与标准库。
// 输出：stderr 上 D02 第 4 节 JSON Lines 日志，stdout 上 --selftest/--help/解析摘要；
//       退出码 0–4 见 D02 第 5.1 节。源码不含真实地址、凭据、密钥或占位符对应值。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：VirtualQuery 等接口需要 >= 0x0602
#endif
#include <windows.h>
#include <winnt.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <ctime>
#include <exception>
#include <string>
#include <utility>
#include <vector>
// D02 第 6.1 节编译期默认宏：只作靶场默认，命令行与 CSKF_* 环境变量优先覆盖。
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_NT_FUNCTION_NAME_DEFAULT
#define CSKF_NT_FUNCTION_NAME_DEFAULT "NtClose"
#endif
#ifndef CSKF_MAX_SSN_DEFAULT
#define CSKF_MAX_SSN_DEFAULT 4096u
#endif
#ifndef CSKF_STUB_STRIDE_DEFAULT
#define CSKF_STUB_STRIDE_DEFAULT 0x20u  // Win10/11 常见桩步长 32 字节
#endif
namespace {
// kMaxCfgBytes=1 MiB 是 D02 配置上限；kStubWindow=32 覆盖桩入口到 syscall; ret 的窗口；
// kMaxExports/kMaxNeighborSteps/kMaxSsnCap 限制导出表与扫描规模，防止DoS式的失控循环。
constexpr DWORD kMaxCfgBytes = 1048576;
constexpr size_t kStubWindow = 32;
constexpr size_t kMaxExports = 4096;
constexpr size_t kMaxNeighborSteps = 500;
constexpr UINT32 kMaxSsnCap = 65536;
// CardError：受控异常；code 取 D02 退出码 0–4，shortCode 取 D02 第 5.2 节短码，detail 进 fatal 日志的 err。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
// Options：合并后的最终配置；has* 标志区分命令行显式设置与默认值，供四层覆盖使用。
struct Options {
    std::string configPath, logLevel, ntFunction;
    UINT32 maxSsn = 0, stubStride = 0;
    bool hasConfig = false, hasLogLevel = false, hasNtFunction = false;
    bool hasMaxSsn = false, hasStubStride = false;
    bool selftest = false, probe = false, help = false;
};
// ExportEntry：一个按地址升序排列的 ntdll Nt* 导出；address 是运行时模块基址加 RVA。
struct ExportEntry { std::string name; ULONG_PTR address = 0; };
// HookKind：桩入口的字节模式分类；Direct 表示可直接读出 imm32，其余均视为被 hook 或布局不认识。
enum class HookKind { None, Direct, NearJmp, ShortJmp, IndirectJmp, NearCall, Int3, Other };
// StubInfo：在地址序导出列表上附加的分类结果；hookOffset/targetDelta 只记相对数值，不记绝对地址。
struct StubInfo {
    ULONG_PTR address = 0;
    std::string name;
    HookKind kind = HookKind::None;
    size_t hookOffset = 0;
    LONG_PTR targetDelta = 0;
    bool hasDirectSsn = false;
    UINT32 directSsn = 0;
    bool isHooked() const { return kind != HookKind::Direct; }
};
// ResolveMethod 标记最终 SSN 来源，便于日志与检测方对照不同解析路径。
enum class ResolveMethod { None, DirectStub, NeighborScan, FreshyCalls, HalosGate };
// ResolveResult：一次解析的产出；neighborOffset 为有符号的邻居相对位置（单位 stride），note 为简短判据。
struct ResolveResult {
    bool ok = false;
    ResolveMethod method = ResolveMethod::None;
    UINT32 ssn = 0, strideUsed = 0;
    long long neighborOffset = 0;
    std::string note;
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，且所有宏在包含 `windows.h` 前生效。
检测/噪声：无独立行为，随主流程（配置合并、导出解析与桩分类）触发；本段只有编译期声明与静态存储，不产生文件、进程或内存保护事件。

### 2. 日志级别、JSON Lines 输出与 Win32 辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志与基础文本辅助：`levelOf` 解析级别名，`jsonEscape` 按 RFC 8259 转义消息，`utcNow` 生成 UTC 毫秒时间戳，`emitLog` 按 `<LOG_LEVEL>` 过滤并写出固定字段行，`parseDecU32`/`parseHexU64` 做无符号十进制与十六进制解析，`toWide` 与 `winErr` 服务 Win32 路径与错误码输出。

```cpp
// TartarusGate跳转提取SSN.cpp 第 2/14 段：日志级别、JSON Lines 输出与 Win32 辅助
// levelOf：把级别名映射为 0..3 阈值；输入配置字符串或日志常量，返回 -1 表示非法枚举。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：转义 msg/err 中的引号、反斜杠与 C0 控制字符，UTF-8 多字节原样保留；不抛异常。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：取系统时钟生成 YYYY-MM-DDTHH:MM:SS.mmmZ 的 UTC 毫秒时间戳；失败概率极低故不设回退。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：按 D02 第 4 节向 stderr 输出单行 JSON Lines；lvl 低于阈值直接返回，msg 限长 256 字节。
// session_id/task_id 恒空串，不新增扩展字段；可选 err 与 bytes 仅在非空/非负时出现；写失败不改退出码。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    if (lvl < g_logLevel) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"tartarusgate\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// parseDecU32：严格解析十进制无符号 32 位整数；输入不允许正负号、空白与空串，溢出返回 false。
bool parseDecU32(const char* s, UINT32& out) {
    if (!s || !*s) return false;
    UINT64 v = 0;
    for (; *s; ++s) {
        if (!std::isdigit(static_cast<unsigned char>(*s))) return false;
        v = v * 10 + static_cast<UINT32>(*s - '0');
        if (v > 0xFFFFFFFFULL) return false;
    }
    out = static_cast<UINT32>(v);
    return true;
}
// parseHexU64：解析 0x 前缀十六进制整数供 --stub-stride 使用；无前缀或含非法字符返回 false。
bool parseHexU64(const char* s, UINT64& out) {
    if (!s || s[0] != '0' || (s[1] != 'x' && s[1] != 'X') || !s[2]) return false;
    UINT64 v = 0;
    for (const char* p = s + 2; *p; ++p) {
        int d = std::isdigit(static_cast<unsigned char>(*p)) ? *p - '0' :
                (*p >= 'a' && *p <= 'f') ? *p - 'a' + 10 :
                (*p >= 'A' && *p <= 'F') ? *p - 'A' + 10 : -1;
        if (d < 0 || v > (0xFFFFFFFFFFFFFFFFULL >> 4)) return false;
        v = (v << 4) | static_cast<UINT64>(d);
    }
    out = v;
    return true;
}
// toWide：把 ANSI 代码页字符串转为 UTF-16 供 Win32 文件 API 使用；空串或转换失败返回空 wstring。
std::wstring toWide(const char* s) {
    if (!s || !*s) return {};
    int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));  // 去掉结尾 NUL
    return w;
}
// winErr：固定格式输出十进制 Win32 错误码，不调用 FormatMessage，避免本地化差异。
std::string winErr(DWORD e) {
    char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
```
条件：见卡头前提；本段另需 `stderr` 可写；`emitLog` 写失败不改变程序退出码与流程，日志不含桩字节、绝对地址或凭据。
检测/噪声：无独立行为，随主流程（配置合并、导出解析、桩分类与探针）触发；日志为本程序自产记录而非系统遥测。

### 3. UTF-8 合法性校验与 JSON 词法原语

本段提供 JSON 解析前的输入防线：`validUtf8` 按 RFC 3629 逐码点校验拒绝截断序列、非法续字节、过长编码、超 U+10FFFF 与代理项；`MiniJson` 的词法原语负责空白、字面量、十六进制码元、UTF-8 追加、字符串与数值校验。输入是已读入内存的配置文本，词法失败由上层归 `E_JSON`（退出 3）。

```cpp
// TartarusGate跳转提取SSN.cpp 第 3/14 段：UTF-8 合法性校验与 JSON 词法原语
// validUtf8：按 RFC 3629 校验配置文本是否为合法 UTF-8；输入 s，返回 true 表示全部码点合法，
// 截断、非法续字节、过长编码、越界或代理区码点均返回 false。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);  // 无符号读取，避免负 char
        if (c < 0x80) { ++i; continue; }                     // ASCII 单字节直接跳过
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;                // 按首字节定序列长度
        if (!n || i + n > s.size()) return false;            // 长度非法或尾部不足
        unsigned int cp = c & (0x7F >> n);                   // 取首字节低位有效载荷
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;            // 续字节必须 10xxxxxx
            cp = (cp << 6) | (d & 0x3F);                     // 拼入 6 位有效载荷
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;    // 拒绝过长编码与代理项
        i += n;                                              // 前进一个完整码点
    }
    return true;
}
// MiniJson：仅标准库的最小严格 JSON 校验器；持有外部配置文本引用，提取本卡四个字段并检测类型错误。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;  // 限制嵌套深度防栈耗尽
    bool badType = false, hasLevel = false, hasTarget = false, hasMaxSsn = false, hasStride = false;
    std::string level, target;
    UINT64 maxSsn = 0, stride = 0;
    explicit MiniJson(const std::string& t) : s(t) {}
    void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
    bool lit(const char* v) { size_t n = std::strlen(v); if (s.compare(p, n, v)) return false; p += n; return true; }
    // hex4：读取 4 位十六进制码元写入 out；剩余不足或字符非法返回 false。
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s[p++]; int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把已排除代理项的码点按 1–4 字节 UTF-8 追加到 out，供 \uXXXX 解码使用。
    static void appendUtf8(std::string& o, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
    // parseString：解析双引号字符串并解码转义写入 out；未闭合、原始控制字符或非法转义返回 false。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // RFC 8259 禁止原始控制字符
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            char e = s[p++];
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break;
                case '/': out += '/'; break; case 'b': out += '\b'; break;
                case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2; unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                    appendUtf8(out, cp);
                    break;
                }
                default: return false;
            }
        }
        return false;
    }
    bool digits() {  // 至少一位十进制数字，供数值词法复用
        if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
        while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        return true;
    }
    // parseNumber：按 RFC 8259 校验数值语法并保存无符号整数值；负号或小数/指数置 badType 供上层归 E_VERIFY。
    bool parseNumber(UINT64* out = nullptr) {
        size_t start = p;
        bool neg = false;
        if (p < s.size() && s[p] == '-') { neg = true; ++p; }
        if (p < s.size() && s[p] == '0') ++p;
        else if (!digits()) return false;  // 禁止前导零
        bool isInt = true;
        if (p < s.size() && s[p] == '.') { isInt = false; ++p; if (!digits()) return false; }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            isInt = false; ++p;
            if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        if (out) {
            if (neg || !isInt) badType = true;
            else {
                *out = 0;
                for (size_t i = start; i < p; ++i) {
                    UINT64 d = static_cast<UINT64>(s[i] - '0');
                    // 溢出时置 badType 并封顶，避免超长数字回绕成合法小整数
                    if (*out > (0xFFFFFFFFFFFFFFFFULL - d) / 10) { badType = true; *out = 0xFFFFFFFFFFFFFFFFULL; break; }
                    *out = *out * 10 + d;
                }
            }
        }
        return true;
    }
};
```
条件：见卡头前提；本段另需输入文本已由 `loadConfig` 限制在 1 MiB 内并排除 UTF-8 BOM；`MiniJson` 持有文本引用，解析期间文本须有效。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生文件、进程或内存保护事件。

### 4. 最小严格 JSON 对象解析

本段以 `MiniJson::parseValue` 与 `parse` 完成单遍递归下降校验：拒绝重复键、深度超限与尾随内容；四个本卡字段按正确类型提取字符串或无符号整数，若出现类型错误则置 `badType` 统一归 `E_VERIFY`（退出 3），与语法错误 `E_JSON` 区分。

```cpp
// TartarusGate跳转提取SSN.cpp 第 4/14 段：最小严格 JSON 对象解析
// parseValue：校验当前游标处的任意 JSON 值；对象分支拒绝重复键并提取本卡四个字段，
// 数组仅校验语法，其余按字符串/字面量/数值词法处理；深度超过 64 或语法错误返回 false。
bool parseValue(MiniJson& j) {
    if (++j.depth > 64) return false;
    j.ws(); bool ok = false;
    if (j.p < j.s.size()) {
        char c = j.s[j.p]; std::string tmp; UINT64 num = 0;
        if (c == '{') {
            ++j.p; j.ws(); std::vector<std::string> keys; ok = true;
            if (j.p < j.s.size() && j.s[j.p] == '}') ++j.p;
            else for (;;) {
                std::string key;
                j.ws();
                if (!j.parseString(key) ||
                    std::find(keys.begin(), keys.end(), key) != keys.end()) { ok = false; break; }
                keys.push_back(key); j.ws();
                if (j.p >= j.s.size() || j.s[j.p++] != ':') { ok = false; break; }
                j.ws();
                // 四个已知字段只在类型正确时收集；类型不符仍完整校验语法以区分 E_VERIFY 与 E_JSON。
                if (key == "log_level" || key == "nt_function_name" || key == "max_ssn" || key == "stub_stride") {
                    bool wantString = (key == "log_level" || key == "nt_function_name");
                    if (wantString && j.p < j.s.size() && j.s[j.p] == '"') {
                        if (!j.parseString(tmp)) { ok = false; break; }
                        if (key == "log_level") { j.hasLevel = true; j.level = tmp; }
                        else { j.hasTarget = true; j.target = tmp; }
                    } else if (!wantString && j.p < j.s.size() && std::isdigit(static_cast<unsigned char>(j.s[j.p]))) {
                        if (!j.parseNumber(&num)) { ok = false; break; }
                        if (j.badType) { ok = false; break; }
                        if (key == "max_ssn") { j.hasMaxSsn = true; j.maxSsn = num; }
                        else { j.hasStride = true; j.stride = num; }
                    } else {
                        j.badType = true;
                        if (!j.parseNumber(&num)) { ok = false; break; }
                    }
                } else if (!parseValue(j)) { ok = false; break; }
                j.ws(); if (j.p >= j.s.size()) { ok = false; break; }
                if (j.s[j.p] == ',') { ++j.p; continue; }
                if (j.s[j.p] == '}') { ++j.p; break; }
                ok = false; break;
            }
        } else if (c == '[') {  // 数组：只校验语法
            ++j.p; j.ws(); ok = true;
            if (j.p < j.s.size() && j.s[j.p] == ']') ++j.p;
            else for (;;) {
                if (!parseValue(j)) { ok = false; break; }
                j.ws(); if (j.p >= j.s.size()) { ok = false; break; }
                if (j.s[j.p] == ',') { ++j.p; continue; }
                if (j.s[j.p] == ']') { ++j.p; break; }
                ok = false; break;
            }
        } else if (c == '"') ok = j.parseString(tmp);
        else if (c == 't') ok = j.lit("true");
        else if (c == 'f') ok = j.lit("false");
        else if (c == 'n') ok = j.lit("null");
        else ok = j.parseNumber();  // 非本卡字段的数值只验语法，不记录 badType
    }
    --j.depth;
    return ok;
}
// parseConfigJson：配置文件入口；先检查 UTF-8 与 BOM，再要求顶层为对象且完整消费文本，
// 返回 false 时由 loadConfig 按语法错误 E_JSON 或类型错误 E_VERIFY 抛出。
bool parseConfigJson(const std::string& text, MiniJson& j) {
    if (text.empty() || !validUtf8(text)) return false;
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB &&
        static_cast<unsigned char>(text[2]) == 0xBF) return false;  // 拒绝 UTF-8 BOM
    j.ws();
    if (j.p >= j.s.size() || j.s[j.p] != '{') return false;         // 顶层必须是对象
    return parseValue(j) && (j.ws(), j.p == j.s.size());            // 拒绝尾随内容
}
```
条件：见卡头前提；本段另需输入已通过大小与 UTF-8 校验，`MiniJson` 实例与文本同生命周期。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生系统事件。

### 5. 四层配置合并与参数解析

本段按 D02 第 3.2 节实现命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏的合并顺序：`parseArgs` 记录命令行出现标志，`readFileText` 用 Win32 文件 API 读取 ≤1 MiB 配置，`loadConfig` 合并并校验四个值与日志级别，设置 `g_logLevel` 并写出 `config.loaded`。

```cpp
// TartarusGate跳转提取SSN.cpp 第 5/14 段：四层配置合并与参数解析
// parseStrideValue：解析 stride 的十进制或 0x 十六进制写法；输入字符串与输出引用，格式或范围非法返回 false。
bool parseStrideValue(const char* s, UINT32& out) {
    UINT32 d = 0;
    if (parseDecU32(s, d)) { out = d; return true; }
    UINT64 h = 0;
    if (parseHexU64(s, h) && h <= 0xFFFFFFFFULL) { out = static_cast<UINT32>(h); return true; }
    return false;
}
// parseArgs：解析命令行并设置出现标志；输入 argc/argv 与 Options&，无返回值。
// 未知参数、缺值或数值格式非法抛 CardError(1,"E_ARG")；--help 单独置位交主流程处理。
void parseArgs(int argc, char** argv, Options& o) {
    // 从 1 开始跳过程序名，逐项匹配本卡参数
    for (int i = 1; i < argc; ++i) {
        const char* a = argv[i];
        if (!std::strcmp(a, "--help")) { o.help = true; continue; }
        if (!std::strcmp(a, "--selftest")) { o.selftest = true; continue; }
        if (!std::strcmp(a, "--probe")) { o.probe = true; continue; }
        // 其余参数必须带一个值，缺值即 E_ARG
        if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string("missing value for ") + a);
        const char* v = argv[++i];
        if (!std::strcmp(a, "--config")) { o.configPath = v; o.hasConfig = true; }
        else if (!std::strcmp(a, "--log-level")) { o.logLevel = v; o.hasLogLevel = true; }
        else if (!std::strcmp(a, "--nt-function")) { o.ntFunction = v; o.hasNtFunction = true; }
        else if (!std::strcmp(a, "--max-ssn")) {
            UINT32 n = 0;
            if (!parseDecU32(v, n)) throw CardError(1, "E_ARG", "invalid --max-ssn");
            o.maxSsn = n; o.hasMaxSsn = true;
        } else if (!std::strcmp(a, "--stub-stride")) {
            // 同时接受十进制与 0x 前缀十六进制，便于按字节布局书写 0x20/0x10
            if (!parseStrideValue(v, o.stubStride))
                throw CardError(1, "E_ARG", "invalid --stub-stride");
            o.hasStubStride = true;
        } else throw CardError(1, "E_ARG", std::string("unknown option: ") + a);
    }
}
// readFileText：读取 UTF-8 配置文件到 out；required 为 true 时文件不存在抛 E_ARG，访问被拒抛 E_PERM，
// 返回 true 表示读取成功，false 仅用于可选默认路径不存在。
bool readFileText(const std::wstring& path, bool required, std::string& out) {
    // FILE_SHARE_READ 允许其他只读进程打开，不改变文件内容
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED || e == ERROR_SHARING_VIOLATION)
            throw CardError(4, "E_PERM", "config access denied: " + winErr(e));
        if (required) throw CardError(1, "E_ARG", "config not found or unreadable: " + winErr(e));
        return false;
    }
    struct FileGuard { HANDLE h; ~FileGuard() { if (h) CloseHandle(h); } } g{h};
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || sz.QuadPart > static_cast<LONGLONG>(kMaxCfgBytes))
        throw CardError(3, "E_JSON", "config size invalid or exceeds 1 MiB");
    out.resize(static_cast<size_t>(sz.QuadPart));
    DWORD got = 0;
    // 短读视为文件损坏，按 E_JSON 拒绝
    if (!out.empty() && !ReadFile(h, &out[0], static_cast<DWORD>(out.size()), &got, nullptr))
        throw CardError(4, "E_PERM", "config read failed: " + winErr(GetLastError()));
    if (got != out.size()) throw CardError(3, "E_JSON", "short read on config");
    return true;
}
// envValue：读取 CSKF_* 环境变量；未设置或空串返回 nullptr，由调用方回退下一层。
const char* envValue(const char* name) {
    const char* v = std::getenv(name);
    return (v && *v) ? v : nullptr;
}
// loadConfig：执行四层合并与取值校验，写入 Options 与 g_logLevel；失败按 E_ARG/E_VERIFY/E_JSON/E_PERM 抛出。
void loadConfig(Options& o) {
    // 第 4 层：编译期默认宏，先填入最终值作为基底
    std::string level = CSKF_LOG_LEVEL_DEFAULT, target = CSKF_NT_FUNCTION_NAME_DEFAULT;
    UINT32 maxSsn = CSKF_MAX_SSN_DEFAULT, stride = CSKF_STUB_STRIDE_DEFAULT;
    // 第 3 层：JSON 文件；入口路径同样按四层优先级解析
    std::wstring cfgPath;
    bool required = o.hasConfig;
    if (o.hasConfig) cfgPath = toWide(o.configPath.c_str());
    else if (const char* e = envValue("CSKF_CONFIG")) { cfgPath = toWide(e); required = true; }
    else cfgPath = toWide(CSKF_CONFIG_DEFAULT);
    if (cfgPath.empty()) throw CardError(1, "E_ARG", "empty config path");
    std::string text;
    if (readFileText(cfgPath, required, text)) {
        MiniJson j(text);
        // 语法错误归 E_JSON，字段类型不符归 E_VERIFY
        if (!parseConfigJson(text, j)) {
            if (j.badType) throw CardError(3, "E_VERIFY", "config field type mismatch");
            throw CardError(3, "E_JSON", "config JSON syntax or encoding invalid");
        }
        if (j.hasLevel) level = j.level;
        if (j.hasTarget) target = j.target;
        if (j.hasMaxSsn && j.maxSsn <= 0xFFFFFFFFULL) maxSsn = static_cast<UINT32>(j.maxSsn);
        if (j.hasStride && j.stride <= 0xFFFFFFFFULL) stride = static_cast<UINT32>(j.stride);
    }
    // 第 2 层：环境变量；数字解析失败按 D02 归 E_VERIFY
    if (const char* e = envValue("CSKF_LOG_LEVEL")) level = e;
    if (const char* e = envValue("CSKF_NT_FUNCTION_NAME")) target = e;
    if (const char* e = envValue("CSKF_MAX_SSN")) {
        if (!parseDecU32(e, maxSsn)) throw CardError(3, "E_VERIFY", "CSKF_MAX_SSN not uint32");
    }
    if (const char* e = envValue("CSKF_STUB_STRIDE")) {
        if (!parseStrideValue(e, stride))
            throw CardError(3, "E_VERIFY", "CSKF_STUB_STRIDE not uint32");
    }
    // 第 1 层：命令行优先覆盖全部三层
    if (o.hasLogLevel) level = o.logLevel;
    if (o.hasNtFunction) target = o.ntFunction;
    if (o.hasMaxSsn) maxSsn = o.maxSsn;
    if (o.hasStubStride) stride = o.stubStride;
    // 最终取值校验：枚举、目标名字符集、上界与步长取值
    int lv = levelOf(level.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    if (target.size() < 3 || target.size() > 64 ||
        target.compare(0, 2, "Nt") || target.compare(0, 5, "Ntdll") == 0)
        throw CardError(1, "E_ARG", "invalid NT_FUNCTION_NAME");
    for (char c : target)
        if (!std::isalnum(static_cast<unsigned char>(c)) && c != '_')
            throw CardError(1, "E_ARG", "invalid character in NT_FUNCTION_NAME");
    if (maxSsn < 1 || maxSsn > kMaxSsnCap) throw CardError(1, "E_ARG", "max_ssn out of range 1..65536");
    if (stride != 0 && stride != 0x10 && stride != 0x20)
        throw CardError(1, "E_ARG", "stub_stride must be 0, 16 or 32");
    g_logLevel = lv;
    o.logLevel = level; o.ntFunction = target; o.maxSsn = maxSsn; o.stubStride = stride;
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: log_level=" + level + " target=" + target +
            " max_ssn=" + std::to_string(maxSsn) + " stride=" + std::to_string(stride));
}
```
条件：见卡头前提；本段另需当前用户对配置文件有读权限；`--config`、`CSKF_CONFIG` 未指定时默认 `./cskf.json` 不存在则跳过文件层。
检测/噪声：`CreateFileW`/`ReadFile` 产生文件访问（如 Sysmon 11 `FileCreate` 仅在新建文件时、Security 4663 在开启对象访问审核时可见）；只读配置不产生进程或内存保护改动，`config.loaded` 不含绝对配置路径。

### 6. ntdll 定位与 PE 导出目录解析

本段先核对 `ntdll.dll` 来自 System32 且为 PE32+ 映像，再从导出目录的 `AddressOfNames`/`AddressOfNameOrdinals`/`AddressOfFunctions` 三张表收集 `Nt*` 名称，排除 `Ntdll*`、三个非系统调用导出与转发导出，按函数地址升序排序并去重，得到后续相邻扫描所依赖的导出地址序列。

```cpp
// TartarusGate跳转提取SSN.cpp 第 6/14 段：ntdll 定位与 PE 导出目录解析
// checkSystemNtdll：确认 ntdll 路径以系统目录开头且文件名为 ntdll.dll，并取 PE32+ 映像大小；
// 输入 HMODULE 与三个输出引用，失败抛 CardError(3,"E_VERIFY")，防止解析到伪造或未签名映像。
void checkSystemNtdll(HMODULE mod, ULONG_PTR& base, SIZE_T& imageSize) {
    if (!mod) throw CardError(3, "E_VERIFY", "ntdll.dll not loaded in current process");
    wchar_t buf[MAX_PATH]{};
    DWORD n = GetModuleFileNameW(mod, buf, MAX_PATH);
    if (!n || n >= MAX_PATH) throw CardError(3, "E_VERIFY", "cannot read ntdll path");
    std::wstring path(buf, n);
    // 取系统目录并核对前缀，确保只读 System32 下的原生 ntdll
    wchar_t sys[MAX_PATH]{};
    DWORD sn = GetSystemDirectoryW(sys, MAX_PATH);
    if (!sn || sn >= MAX_PATH || path.size() <= sn || path[sn] != L'\\' ||
        _wcsnicmp(path.c_str(), sys, sn) != 0)
        throw CardError(3, "E_VERIFY", "ntdll.dll is not under system directory");
    const wchar_t* slash = std::wcsrchr(path.c_str(), L'\\');
    if (!slash || _wcsicmp(slash + 1, L"ntdll.dll") != 0)
        throw CardError(3, "E_VERIFY", "unexpected ntdll file name");
    base = reinterpret_cast<ULONG_PTR>(mod);
    auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) throw CardError(3, "E_VERIFY", "ntdll DOS signature invalid");
    auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(base + dos->e_lfanew);
    // 校验 NT 签名与 PE32+ 可选头 magic，拒绝 32 位或结构异常映像
    if (nt->Signature != IMAGE_NT_SIGNATURE ||
        nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)
        throw CardError(3, "E_VERIFY", "ntdll is not a PE32+ image");
    imageSize = nt->OptionalHeader.SizeOfImage;
    if (imageSize < 0x1000) throw CardError(3, "E_VERIFY", "implausible ntdll image size");
}
// rvaToPtr：把 RVA 转为模块内指针并核对不越出 SizeOfImage；越界返回 nullptr。
const BYTE* rvaToPtr(ULONG_PTR base, SIZE_T imageSize, DWORD rva) {
    if (rva >= imageSize) return nullptr;
    return reinterpret_cast<const BYTE*>(base + rva);
}
// isNonSyscallExport：过滤不占系统服务号的 Nt*/Ntdll* 导出，避免地址序下标偏移。
bool isNonSyscallExport(const std::string& name) {
    return name.compare(0, 5, "Ntdll") == 0 ||
           name == "NtGetTickCount" || name == "NtQuerySystemTime" || name == "NtCurrentTeb";
}
// parseExports：读取导出三表并构造按地址升序去重的 Nt* 桩表；输入 ntdll 基址与映像大小，
// 输出 exports；导出目录越界、名称数量异常或条目过多抛 CardError(3,"E_VERIFY")。
void parseExports(ULONG_PTR base, SIZE_T imageSize, std::vector<ExportEntry>& exports) {
    auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(base + dos->e_lfanew);
    const IMAGE_DATA_DIRECTORY& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    // 导出目录范围必须完整落在映像内，forwarder RVA 将落在这一区间
    if (dir.VirtualAddress >= imageSize || dir.Size >= imageSize - dir.VirtualAddress)
        throw CardError(3, "E_VERIFY", "export directory out of image bounds");
    const auto* exp = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(rvaToPtr(base, imageSize, dir.VirtualAddress));
    if (!exp || exp->NumberOfNames == 0 || exp->NumberOfNames > 16384)
        throw CardError(3, "E_VERIFY", "implausible export name count");
    const DWORD* funcs = reinterpret_cast<const DWORD*>(rvaToPtr(base, imageSize, exp->AddressOfFunctions));
    const DWORD* names = reinterpret_cast<const DWORD*>(rvaToPtr(base, imageSize, exp->AddressOfNames));
    const WORD* ords = reinterpret_cast<const WORD*>(rvaToPtr(base, imageSize, exp->AddressOfNameOrdinals));
    if (!funcs || !names || !ords) throw CardError(3, "E_VERIFY", "export tables out of image bounds");
    for (DWORD i = 0; i < exp->NumberOfNames; ++i) {
        const char* s = reinterpret_cast<const char*>(rvaToPtr(base, imageSize, names[i]));
        if (!s) throw CardError(3, "E_VERIFY", "export name RVA out of bounds");
        // 逐字节检查名称在映像内有 NUL 结尾，防止越界读
        size_t maxLen = imageSize - names[i], len = 0;
        while (len < maxLen && s[len] != '\0') ++len;
        if (len == 0 || len >= maxLen) throw CardError(3, "E_VERIFY", "unterminated export name");
        std::string name(s, len);
        if (name.compare(0, 2, "Nt") || isNonSyscallExport(name)) continue;
        // 序号必须落在 AddressOfFunctions 有效范围，forwarder 导出跳过
        if (ords[i] >= exp->NumberOfFunctions) throw CardError(3, "E_VERIFY", "export ordinal out of range");
        DWORD frva = funcs[ords[i]];
        if (frva == 0 || (frva >= dir.VirtualAddress && frva < dir.VirtualAddress + dir.Size)) continue;
        exports.push_back({name, base + frva});
        if (exports.size() > kMaxExports) throw CardError(3, "E_VERIFY", "export count exceeds cap");
    }
    // 先按地址升序排序，再去掉同址别名，保证下标与地址单调对应
    std::sort(exports.begin(), exports.end(), [](const ExportEntry& a, const ExportEntry& b) {
        return a.address < b.address;
    });
    exports.erase(std::unique(exports.begin(), exports.end(), [](const ExportEntry& a, const ExportEntry& b) {
        return a.address == b.address;
    }), exports.end());
    if (exports.size() < 4) throw CardError(3, "E_VERIFY", "too few Nt exports for neighbor scan");
    emitLog(1, "INFO", "exports.parsed", 0, "ntdll export stubs sorted by address",
            nullptr, static_cast<long long>(exports.size()));
}
```
条件：见卡头前提；本段另需 `ntdll.dll` 为 System32 的 PE32+ 映像且导出表完整；只调用 `GetModuleHandleW`/`GetModuleFileNameW` 与只读内存访问。
检测/噪声：`GetModuleHandleW` 为只读查询，不产生 Sysmon 7/8/10 或页保护事件；`exports.parsed` 的 `bytes` 字段是导出桩条目数而非字节数，不含绝对地址。

### 7. 只读桩读取、直接 SSN 提取与跳转模式分类

本段先用 `VirtualQuery` 校验 32 字节窗口完整落在 `ntdll` 的已提交 `MEM_IMAGE` 可读区域内，再复制字节且不执行；`classifyStub` 优先匹配 `4C 8B D1 B8 <imm32>` 直接取 SSN，否则在 32 字节窗口内识别 `E9`/`EB`/`FF 25`/`E8`/`0xCC` 与其他跳转模式并记录相对偏移与相对位移。`classifyAllStubs` 对全部导出逐项分类，形成后续 stride 与邻居扫描的输入。

```cpp
// TartarusGate跳转提取SSN.cpp 第 7/14 段：只读桩读取、直接 SSN 提取与跳转模式分类
// isReadableProtect：判断页保护是否允许只读拷贝；排除 PAGE_NOACCESS 与纯写入保护。
bool isReadableProtect(DWORD p) {
    return p == PAGE_READONLY || p == PAGE_READWRITE || p == PAGE_WRITECOPY ||
           p == PAGE_EXECUTE_READ || p == PAGE_EXECUTE_READWRITE || p == PAGE_EXECUTE_WRITECOPY;
}
// readStubWindow：只读复制 addr 起 32 字节到 out；先核对落在 ntdll 映像与同一已提交可读区域，
// 越界/不可读抛 CardError(3,"E_VERIFY")，绝不执行或解引用桩内指针。
void readStubWindow(ULONG_PTR addr, ULONG_PTR modBase, SIZE_T modSize, BYTE out[kStubWindow]) {
    if (addr < modBase || addr > modBase + modSize || modBase + modSize - addr < kStubWindow)
        throw CardError(3, "E_VERIFY", "stub window outside ntdll image");
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(reinterpret_cast<LPCVOID>(addr), &mbi, sizeof(mbi)) != sizeof(mbi))
        throw CardError(3, "E_VERIFY", "VirtualQuery on stub failed");
    ULONG_PTR region = reinterpret_cast<ULONG_PTR>(mbi.BaseAddress);
    SIZE_T off = static_cast<SIZE_T>(addr - region);
    if (mbi.State != MEM_COMMIT || mbi.Type != MEM_IMAGE || !isReadableProtect(mbi.Protect) ||
        off > mbi.RegionSize || mbi.RegionSize - off < kStubWindow)
        throw CardError(3, "E_VERIFY", "stub page not committed readable MEM_IMAGE");
    std::memcpy(out, reinterpret_cast<const void*>(addr), kStubWindow);
}
// hookName：把 HookKind 映射为短名供日志使用，不含地址信息。
const char* hookName(HookKind k) {
    switch (k) {
        case HookKind::Direct: return "direct";
        case HookKind::NearJmp: return "E9";
        case HookKind::ShortJmp: return "EB";
        case HookKind::IndirectJmp: return "FF25";
        case HookKind::NearCall: return "E8";
        case HookKind::Int3: return "CC";
        case HookKind::Other: return "other";
        default: return "none";
    }
}
// signExtend32：把 4 字节小端有符号相对位移转为有符号指针宽度整数，供 E9/E8 计算目标偏移。
LONG_PTR signExtend32(const BYTE* p) {
    UINT32 u = static_cast<UINT32>(p[0]) | (static_cast<UINT32>(p[1]) << 8) |
               (static_cast<UINT32>(p[2]) << 16) | (static_cast<UINT32>(p[3]) << 24);
    return static_cast<LONG_PTR>(static_cast<INT32>(u));
}
// classifyStub：输入导出条目与 32 字节窗口，输出 StubInfo；直接命中 imm32 记 Direct，
// 否则按偏移 0/3/4 起向后的模式识别跳转/调用/断点，相对位移只作数值记录，不跟随执行。
StubInfo classifyStub(const ExportEntry& e, const BYTE b[kStubWindow]) {
    StubInfo s;
    s.address = e.address; s.name = e.name;
    // Win10/11 x64: 4C 8B D1 = mov r10,rcx；B8 imm32 = mov eax,imm32（高 16 位为 0）
    if (b[0] == 0x4C && b[1] == 0x8B && b[2] == 0xD1 && b[3] == 0xB8 &&
        b[6] == 0x00 && b[7] == 0x00) {
        s.kind = HookKind::Direct;
        s.hasDirectSsn = true;
        s.directSsn = static_cast<UINT32>(b[4]) | (static_cast<UINT32>(b[5]) << 8);
        return s;
    }
    // 未命中标准桩即判为被 hook 或布局不认识，逐字节扫描 32 字节窗口定位首处跳转模式。
    for (size_t o = 0; o + 2 <= kStubWindow; ++o) {
        if (b[o] == 0xE9 && o + 5 <= kStubWindow) {  // 近相对跳转：E9 rel32
            s.kind = HookKind::NearJmp; s.hookOffset = o;
            s.targetDelta = signExtend32(b + o + 1) + static_cast<LONG_PTR>(o + 5);
            break;
        }
        if (b[o] == 0xEB) {  // 短相对跳转：EB rel8
            s.kind = HookKind::ShortJmp; s.hookOffset = o;
            s.targetDelta = static_cast<LONG_PTR>(static_cast<INT8>(b[o + 1])) + static_cast<LONG_PTR>(o + 2);
            break;
        }
        if (b[o] == 0xFF && o + 6 <= kStubWindow && b[o + 1] == 0x25) {  // 间接跳转：FF 25 [rip+disp32]
            s.kind = HookKind::IndirectJmp; s.hookOffset = o; s.targetDelta = 0;
            break;  // 不解引用 disp32，避免读取 hook 目标内存
        }
        if (b[o] == 0xE8 && o + 5 <= kStubWindow) {  // 近相对调用：E8 rel32
            s.kind = HookKind::NearCall; s.hookOffset = o;
            s.targetDelta = signExtend32(b + o + 1) + static_cast<LONG_PTR>(o + 5);
            break;
        }
        if (b[o] == 0xCC) {  // int3 软件断点
            s.kind = HookKind::Int3; s.hookOffset = o; s.targetDelta = 0;
            break;
        }
    }
    if (s.kind == HookKind::None) s.kind = HookKind::Other;  // 如 48 B8 imm64 + FF E0 跳板
    return s;
}
// classifyAllStubs：按地址序逐项读取并分类；输入导出表与 ntdll 基址/大小，返回 StubInfo 列表。
// 任一项读取越界或不可读即抛 CardError(3,"E_VERIFY")，不继续扫描。
std::vector<StubInfo> classifyAllStubs(const std::vector<ExportEntry>& exports,
                                       ULONG_PTR modBase, SIZE_T modSize) {
    std::vector<StubInfo> stubs;
    stubs.reserve(exports.size());
    for (const auto& e : exports) {
        BYTE buf[kStubWindow]{};
        readStubWindow(e.address, modBase, modSize, buf);
        StubInfo info = classifyStub(e, buf);
        stubs.push_back(info);
        emitLog(0, "DEBUG", "stub.classified", 0,
                "stub " + info.name + " kind=" + hookName(info.kind) +
                " offset=" + std::to_string(info.hookOffset) +
                " ssn=" + std::to_string(info.directSsn) +
                " delta=" + std::to_string(static_cast<long long>(info.targetDelta)));
    }
    return stubs;
}
```
条件：见卡头前提；本段另需 `ntdll` 代码页允许只读访问；32 字节窗口必须完整落在同一 `MEM_COMMIT`/`MEM_IMAGE` 可读区域内。
检测/噪声：`VirtualQuery` 与只读 `memcpy` 不产生页保护翻转、Sysmon 8/10 或模块加载事件；`stub.classified` 仅在 `<LOG_LEVEL>=DEBUG` 时输出且不含绝对地址，正常 `INFO` 级别下不产生逐桩日志。

### 8. 导出地址序与 stride 推断

本段从相邻且都未 hook、都能直接读出 imm32 的桩对中测量地址差与 SSN 差，仅在 `ssnDelta == 1` 时把地址差记为候选 stride（常见 0x20 或 0x10）；若 `<STUB_STRIDE>` 显式指定非零值则与实测交叉核对，冲突时按 `E_VERIFY` 拒绝，避免用错误步长推算。

```cpp
// TartarusGate跳转提取SSN.cpp 第 8/14 段：导出地址序与 stride 推断
// inferStride：测量相邻干净桩的步长；输入地址序桩表与配置的 stride（0=自动），
// 输出 strideOut 与一致桩对数 pairsOut；实测与配置冲突或缺乏证据时抛 CardError(3,"E_VERIFY")。
void inferStride(const std::vector<StubInfo>& stubs, UINT32 configured,
                 UINT32& strideOut, size_t& pairsOut) {
    // counts 索引即候选地址差，限制在 8..256 字节区间，过滤异常大的空隙
    size_t counts[257]{};
    size_t totalPairs = 0;
    for (size_t i = 0; i + 1 < stubs.size(); ++i) {
        const StubInfo& a = stubs[i], &b = stubs[i + 1];
        if (a.isHooked() || b.isHooked() || !a.hasDirectSsn || !b.hasDirectSsn) continue;
        // 地址必须严格递增，且 SSN 恰增 1 才能认定为标准相邻桩
        if (b.address <= a.address) throw CardError(3, "E_VERIFY", "export addresses not strictly increasing");
        ULONG_PTR delta = b.address - a.address;
        INT64 ssnDelta = static_cast<INT64>(b.directSsn) - static_cast<INT64>(a.directSsn);
        if (ssnDelta == 1 && delta >= 8 && delta <= 256) { ++counts[delta]; ++totalPairs; }
    }
    if (configured != 0) {
        // 显式配置优先，但若存在与之矛盾的相邻干净桩对，说明版本布局不符，必须拒绝
        for (size_t d = 8; d <= 256; ++d)
            if (counts[d] > 0 && d != configured)
                throw CardError(3, "E_VERIFY", "measured stub stride conflicts with configured stride");
        strideOut = configured;
        pairsOut = counts[configured];
        if (pairsOut == 0 && totalPairs > 0)
            throw CardError(3, "E_VERIFY", "configured stride not confirmed by any clean stub pair");
    } else {
        // 自动模式取出现次数最多的步长；至少 2 对一致证据，干净桩极少时放宽到 1 对
        size_t best = 0, bestDelta = 0;
        for (size_t d = 8; d <= 256; ++d)
            if (counts[d] > best) { best = counts[d]; bestDelta = d; }
        size_t minPairs = (totalPairs >= 2) ? 2 : 1;
        if (best < minPairs)
            throw CardError(3, "E_VERIFY", "not enough clean adjacent stubs to infer stride");
        strideOut = static_cast<UINT32>(bestDelta);
        pairsOut = best;
    }
    emitLog(1, "INFO", "ssn.stride.inferred", 0,
            "stub stride=" + std::to_string(strideOut) +
            " confirmed_pairs=" + std::to_string(pairsOut));
}
```
条件：见卡头前提；本段另需导出表至少存在一对相邻且未被 hook 的可读桩；若全部桩被 hook，须显式设置非零 `<STUB_STRIDE>` 才能进入邻居扫描。
检测/噪声：无独立行为，随主流程（SSN 解析）触发；纯地址序与 imm32 的算术比较，不产生系统事件，`ssn.stride.inferred` 只记步长与对数。

### 9. TartarusGate 邻近桩扫描与 SSN 推算

本段从目标索引向高、低地址交替扫描最多 500 步，只采纳未 hook 且能直接读出 imm32 的邻居；以两桩地址差整除 `stride` 得倍数 `k`，按 `SSN = s + k`（目标在邻居高地址）或 `s + k`（`k` 为负，目标在邻居低地址）推算，再用 `<MAX_SSN>` 与导出序合理性过滤候选，优先选择多个邻居一致的结果。

```cpp
// TartarusGate跳转提取SSN.cpp 第 9/14 段：TartarusGate 邻近桩扫描与 SSN 推算
// NeighborVote：单个未 hook 邻居给出的一次 SSN 投票；steps 为导出索引步距，addrDiff 为有符号字节差。
struct NeighborVote { UINT32 ssn = 0; long long steps = 0; LONG_PTR addrDiff = 0; };
// resolveByNeighbors：沿导出地址序向前后扫描邻居推算目标 SSN；输入地址序桩表、目标索引、stride 与上界，
// 输出 ResolveResult；成功返回 true，无一致候选返回 false（由上层转回退分支）。
bool resolveByNeighbors(const std::vector<StubInfo>& stubs, size_t targetIndex,
                        UINT32 stride, UINT32 maxSsn, ResolveResult& out) {
    const ULONG_PTR target = stubs[targetIndex].address;
    std::vector<NeighborVote> votes;
    // step=1..500 交替检查目标前、后第 step 个导出桩，步距上限沿用 Halo's Gate 的经验值
    for (size_t step = 1; step <= kMaxNeighborSteps; ++step) {
        int dirs[2] = {-1, 1};
        for (int d = 0; d < 2; ++d) {
            long long ni = static_cast<long long>(targetIndex) + dirs[d] * static_cast<long long>(step);
            if (ni < 0 || ni >= static_cast<long long>(stubs.size())) continue;
            const StubInfo& n = stubs[static_cast<size_t>(ni)];
            // 邻居必须未 hook 且能读出标准 imm32，否则继续向外找
            if (n.isHooked() || !n.hasDirectSsn) continue;
            LONG_PTR addrDiff = static_cast<LONG_PTR>(n.address) - static_cast<LONG_PTR>(target);
            // 地址差必须能被 stride 整除，避免在不均匀间距上误算倍数
            if (addrDiff % static_cast<LONG_PTR>(stride) != 0) continue;
            long long k = addrDiff / static_cast<LONG_PTR>(stride);
            if (k == 0) continue;
            // 目标 = 邻居 + k*stride，故 SSN_target = s_neighbor + k；有符号运算防下溢
            INT64 ssn = static_cast<INT64>(n.directSsn) + k;
            if (ssn < 0 || ssn > static_cast<INT64>(maxSsn)) continue;
            // 导出序合理性：邻接桩的相对下标差应与 SSN 差接近，容差 8 覆盖少量非系统调用空洞
            INT64 orderExpect = static_cast<INT64>(n.directSsn) +
                                (static_cast<INT64>(targetIndex) - ni);
            if (std::llabs(ssn - orderExpect) > 8) continue;
            votes.push_back({static_cast<UINT32>(ssn), static_cast<long long>(step), addrDiff});
        }
    }
    if (votes.empty()) {
        emitLog(2, "WARN", "ssn.neighbor.found", 3,
                "no consistent unhooked neighbor within 500 steps", "E_VERIFY: neighbor scan empty");
        return false;
    }
    // 统计各候选 SSN 的邻居票数，取票数最多者；同票时取距离最近的邻居
    UINT32 bestSsn = 0; size_t bestCount = 0; long long bestDist = 0; long long bestSteps = 0;
    for (const auto& v : votes) {
        size_t c = 0;
        for (const auto& w : votes) if (w.ssn == v.ssn) ++c;
        long long dist = std::llabs(v.addrDiff);
        if (c > bestCount || (c == bestCount && dist < bestDist)) {
            bestSsn = v.ssn; bestCount = c; bestDist = dist; bestSteps = v.steps;
        }
    }
    // 单邻居结果只有在与目标下标接近（容差 4）时才可采纳，否则要求至少两邻居一致
    if (bestCount < 2 && std::llabs(static_cast<INT64>(bestSsn) - static_cast<INT64>(targetIndex)) > 4) {
        emitLog(2, "WARN", "ssn.neighbor.found", 3,
                "single neighbor disagrees with export order", "E_VERIFY: low confidence");
        return false;
    }
    out.ok = true; out.method = ResolveMethod::NeighborScan; out.ssn = bestSsn;
    out.strideUsed = stride; out.neighborOffset = bestSteps;
    out.note = std::to_string(bestCount) + " agreeing neighbor stubs";
    emitLog(1, "INFO", "ssn.neighbor.found", 0,
            "neighbor scan resolved SSN=" + std::to_string(bestSsn) +
            " using " + std::to_string(bestCount) + " agreeing stubs" +
            " stride=" + std::to_string(stride));
    return true;
}
```
条件：见卡头前提；本段另需已由 `inferStride` 确定 stride，且目标桩被判定为 hook；只读访问已经拷贝到 `StubInfo` 中的 imm32，不再重复读 ntdll 代码页。
检测/噪声：纯内存算术与投票，无独立系统行为；`ssn.neighbor.found` 只记 SSN、票数与步长，不记邻居绝对地址或相对位移明细。

### 10. 范围校验与相邻函数一致性

本段对三种路径给出的候选 SSN 统一做最终门禁：`0 ≤ SSN ≤ <MAX_SSN>`、目标前后各两个导出下标内未 hook 桩的 `SSN + 下标差` 一致性，以及候选值与导出地址序整体下标的容差校验。任一项不通过按 `E_VERIFY`（退出 3）中止，不让可疑号码进入后续探针。

```cpp
// TartarusGate跳转提取SSN.cpp 第 10/14 段：范围校验与相邻函数一致性
// methodName：把解析方法映射为短名供日志与 stdout 摘要使用。
const char* methodName(ResolveMethod m) {
    switch (m) {
        case ResolveMethod::DirectStub: return "direct";
        case ResolveMethod::NeighborScan: return "neighbor";
        case ResolveMethod::FreshyCalls: return "freshycalls";
        case ResolveMethod::HalosGate: return "halosgate";
        default: return "none";
    }
}
// validateResolution：范围与相邻一致性门禁；输入桩表、目标索引、上界与可修改的 ResolveResult，
// 通过时置 result.ok=true 并写 ssn.validated；失败抛 CardError(3,"E_VERIFY")，不猜测 SSN。
void validateResolution(const std::vector<StubInfo>& stubs, size_t targetIndex,
                        UINT32 maxSsn, ResolveResult& result) {
    // 上界校验使用 UINT32 直接比较，负数已在各解析路径以 INT64 排除
    if (result.ssn > maxSsn)
        throw CardError(3, "E_VERIFY", "resolved SSN exceeds max_ssn");
    size_t checked = 0;
    // 相邻函数一致性：目标前后 2 个下标内所有未 hook 桩应满足 localSsn + (targetIndex - i) ≈ ssn
    for (long long d = -2; d <= 2; ++d) {
        long long ni = static_cast<long long>(targetIndex) + d;
        if (ni == static_cast<long long>(targetIndex) || ni < 0 || ni >= static_cast<long long>(stubs.size()))
            continue;
        const StubInfo& n = stubs[static_cast<size_t>(ni)];
        if (n.isHooked() || !n.hasDirectSsn) continue;
        INT64 expected = static_cast<INT64>(n.directSsn) +
                         (static_cast<INT64>(targetIndex) - ni);
        if (std::llabs(expected - static_cast<INT64>(result.ssn)) > 8)
            throw CardError(3, "E_VERIFY", "adjacent stub consistency check failed");
        ++checked;
    }
    // 整体导出序合理性：Win11 若存在大块空洞会在此保守失败并交由上层切换回退分支
    if (std::llabs(static_cast<INT64>(result.ssn) - static_cast<INT64>(targetIndex)) > 16)
        throw CardError(3, "E_VERIFY", "export order sanity check failed");
    result.ok = true;
    emitLog(1, "INFO", "ssn.validated", 0,
            "validated SSN=" + std::to_string(result.ssn) +
            " method=" + methodName(result.method) +
            " checked_neighbors=" + std::to_string(checked));
}
```
条件：见卡头前提；本段另需目标索引落在导出表范围内；`checked_neighbors` 为 0 时（邻近全被 hook）仅能依赖整体导出序容差，此时结果仍会被记录但不代表已做双邻居交叉验证。
检测/噪声：无独立系统行为，随主流程（SSN 解析）触发；`ssn.validated` 只记数值结果与方法名，校验失败产生 `fatal` 的 `E_VERIFY` 日志。

### 11. 失败回退一：FreshyCalls 地址排序

本段复现 FreshyCalls 的导出排序映射：把过滤后 `Nt*` 导出按地址升序的下标直接当作 SSN，再用最近未 hook 桩的 `B8 imm32` 做交叉核对；若 Win11 版本存在编号空洞导致核对失配，则返回 false，把控制权交给 Halo's Gate 回退。

```cpp
// TartarusGate跳转提取SSN.cpp 第 11/14 段：失败回退一：FreshyCalls 地址排序
// fallbackFreshyCalls：以地址序下标作为 SSN 并用最近干净桩核验；输入导出表、桩表、目标名与上界，
// 输出 ResolveResult；成功返回 true，交叉核对失败或越界返回 false。
bool fallbackFreshyCalls(const std::vector<ExportEntry>& exports,
                         const std::vector<StubInfo>& stubs,
                         const std::string& targetName, UINT32 maxSsn, ResolveResult& out) {
    size_t idx = exports.size();
    for (size_t i = 0; i < exports.size(); ++i)
        if (exports[i].name == targetName) { idx = i; break; }
    if (idx == exports.size()) return false;  // 名称不存在由前置步骤归 E_NOT_FOUND
    UINT32 ssn = static_cast<UINT32>(idx);
    if (ssn > maxSsn) return false;
    // 向外最多 8 个下标寻找一个未 hook 且直接读出 SSN 的桩做交叉核对
    for (size_t step = 1; step <= 8; ++step) {
        for (int d = 0; d < 2; ++d) {
            long long ni = static_cast<long long>(idx) + (d ? static_cast<long long>(step)
                                                            : -static_cast<long long>(step));
            if (ni < 0 || ni >= static_cast<long long>(stubs.size())) continue;
            const StubInfo& n = stubs[static_cast<size_t>(ni)];
            if (n.isHooked() || !n.hasDirectSsn) continue;
            INT64 expected = static_cast<INT64>(n.directSsn) +
                             (static_cast<INT64>(idx) - ni);
            // 容差 4：允许少量过滤掉的非系统调用导出，拒绝 Win11 编号不连续
            if (std::llabs(expected - static_cast<INT64>(ssn)) > 4) {
                emitLog(2, "WARN", "ssn.fallback.freshycalls", 3,
                        "address-order SSN disagrees with clean stub", "E_VERSION: non-contiguous numbers");
                return false;
            }
            out.ok = true; out.method = ResolveMethod::FreshyCalls;
            out.ssn = ssn; out.strideUsed = 0; out.neighborOffset = static_cast<long long>(ni) - static_cast<long long>(idx);
            out.note = "address-order index confirmed by clean stub";
            emitLog(2, "WARN", "ssn.fallback.freshycalls", 0,
                    "fallback resolved SSN=" + std::to_string(ssn) + " by FreshyCalls address order");
            return true;
        }
    }
    emitLog(2, "WARN", "ssn.fallback.freshycalls", 3,
            "no clean stub available to confirm address order", "E_VERIFY: no confirmation");
    return false;
}
```
条件：见卡头前提；本段在邻居扫描无一致结果时触发，另需导出表中存在至少一个未 hook 且可读出 imm32 的桩用于交叉核对。
检测/噪声：无独立系统行为，随主流程（失败回退）触发；`WARN` 日志反映解析路径降级，不代表主机发生新的内核事件。

### 12. 失败回退二：Halo's Gate 固定步长扫描

本段按固定 stride 直接对 `target ± idx * stride` 的原始地址只读匹配 `4C 8B D1 B8 xx xx 00 00`（不要求候选地址属于导出表，贴近 Halo's Gate 原始循环），按 `SSN = s ∓ idx` 计算并投票；由于可能把桩间填充字节误当桩，结果仍须通过范围与导出序校验，仅作最后一级回退。

```cpp
// TartarusGate跳转提取SSN.cpp 第 12/14 段：失败回退二：Halo's Gate 固定步长扫描
// matchCleanStubPattern：在 addr 前 32 字节内只读搜索 4C 8B D1 B8 xx xx 00 00，
// 命中时经 ssn 输出 imm32 低 16 位并返回 true；地址越界或页面不可读返回 false，扫描过程不抛异常。
bool matchCleanStubPattern(ULONG_PTR addr, ULONG_PTR modBase, SIZE_T modSize, UINT32& ssn) {
    if (addr < modBase || addr > modBase + modSize || modBase + modSize - addr < kStubWindow)
        return false;
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(reinterpret_cast<LPCVOID>(addr), &mbi, sizeof(mbi)) != sizeof(mbi) ||
        mbi.State != MEM_COMMIT || mbi.Type != MEM_IMAGE || !isReadableProtect(mbi.Protect))
        return false;
    ULONG_PTR region = reinterpret_cast<ULONG_PTR>(mbi.BaseAddress);
    SIZE_T off = static_cast<SIZE_T>(addr - region);
    if (off > mbi.RegionSize || mbi.RegionSize - off < kStubWindow) return false;
    BYTE b[kStubWindow]{};
    std::memcpy(b, reinterpret_cast<const void*>(addr), kStubWindow);
    // 在 32 字节窗口内允许模式位于非零偏移，兼容个别版本在桩前插入的指令
    for (size_t o = 0; o + 8 <= kStubWindow; ++o) {
        if (b[o] == 0x4C && b[o + 1] == 0x8B && b[o + 2] == 0xD1 && b[o + 3] == 0xB8 &&
            b[o + 6] == 0x00 && b[o + 7] == 0x00) {
            ssn = static_cast<UINT32>(b[o + 4]) | (static_cast<UINT32>(b[o + 5]) << 8);
            return true;
        }
    }
    return false;
}
// fallbackHalosGate：按原始地址 ±idx*stride 扫描并推算 SSN；输入桩表、目标索引、stride 与上界，
// 输出 ResolveResult；至少两票一致或单票且贴近导出序下标才返回 true。
bool fallbackHalosGate(const std::vector<StubInfo>& stubs, size_t targetIndex,
                       ULONG_PTR modBase, SIZE_T modSize,
                       UINT32 stride, UINT32 maxSsn, ResolveResult& out) {
    const ULONG_PTR target = stubs[targetIndex].address;
    std::vector<INT64> votes;
    for (size_t idx = 1; idx <= kMaxNeighborSteps; ++idx) {
        int dirs[2] = {-1, 1};
        for (int d = 0; d < 2; ++d) {
            INT64 dir = dirs[d];
            INT64 cand = static_cast<INT64>(target) + dir * static_cast<INT64>(idx) * static_cast<INT64>(stride);
            if (cand < 0) continue;
            UINT32 s = 0;
            // 候选必须在 ntdll 映像范围内且前 32 字节呈现标准 mov r10,rcx; mov eax,imm32
            if (!matchCleanStubPattern(static_cast<ULONG_PTR>(cand), modBase, modSize, s))
                continue;
            INT64 ssn = static_cast<INT64>(s) - dir * static_cast<INT64>(idx);
            if (ssn < 0 || ssn > static_cast<INT64>(maxSsn)) continue;
            if (std::llabs(ssn - static_cast<INT64>(targetIndex)) > 16) continue;
            votes.push_back(ssn);
        }
    }
    if (votes.empty()) {
        emitLog(2, "WARN", "ssn.fallback.halosgate", 3,
                "Halo's Gate found no consistent pattern", "E_VERSION: scan empty");
        return false;
    }
    INT64 best = 0; size_t bestCount = 0;
    for (INT64 v : votes) {
        size_t c = 0;
        for (INT64 w : votes) if (w == v) ++c;
        if (c > bestCount) { bestCount = c; best = v; }
    }
    if (bestCount < 2 && std::llabs(best - static_cast<INT64>(targetIndex)) > 4) {
        emitLog(2, "WARN", "ssn.fallback.halosgate", 3,
                "Halo's Gate single hit disagrees with export order", "E_VERIFY: low confidence");
        return false;
    }
    out.ok = true; out.method = ResolveMethod::HalosGate;
    out.ssn = static_cast<UINT32>(best); out.strideUsed = stride; out.neighborOffset = 0;
    out.note = std::to_string(bestCount) + " agreeing raw-address hits";
    emitLog(2, "WARN", "ssn.fallback.halosgate", 0,
            "fallback resolved SSN=" + std::to_string(out.ssn) +
            " by Halo's Gate stride=" + std::to_string(stride));
    return true;
}
```
条件：见卡头前提；本段另需已确定 stride，且 `target ± idx * stride` 落在 `ntdll` 已提交可读 `MEM_IMAGE` 页内；原始地址扫描不要求候选属于导出表。
检测/噪声：`VirtualQuery` 与只读 `memcpy` 不产生页保护或 Sysmon 事件；`ssn.fallback.halosgate` 只记 SSN、票数与步长。

### 13. 可选良性探针：自建桩关闭自建事件

本段仅在显式 `--probe` 时运行：在自有进程分配一页 `MEM_PRIVATE` 内存，写入 11 字节 `NtClose` 桩（`mov r10, rcx; mov eax, <ssn>; syscall; ret`），改为 `PAGE_EXECUTE_READ` 后调用它关闭本程序自建的未命名事件，最后 `VirtualFree` 释放。它把「解析结果用于后续 syscall 时 RIP 位于何处」变成可观测事实，不涉及任何真实载荷或第三方句柄。

```cpp
// TartarusGate跳转提取SSN.cpp 第 13/14 段：可选良性探针：自建桩关闭自建事件
// PFN_NT_CLOSE：自建测试桩的调用原型；rcx 为句柄，返回 NTSTATUS，仅用于关闭本程序自建事件。
using PFN_NT_CLOSE = NTSTATUS (NTAPI*)(HANDLE);
// runBenignProbe：在自有进程写入并执行 11 字节 NtClose 桩关闭自建事件，随后释放页面；
// 输入解析出的 NtClose SSN 与系统页大小，成功返回；权限拒绝抛 E_PERM(4)，其他系统失败抛 E_INTERNAL(2)。
void runBenignProbe(UINT32 ssnClose, DWORD pageSize) {
    if (ssnClose > kMaxSsnCap) throw CardError(3, "E_VERIFY", "probe SSN exceeds cap");
    // 私有可读写页先写字节再改 RX，避免 RWX 页长期驻留
    BYTE* page = static_cast<BYTE*>(VirtualAlloc(nullptr, pageSize, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    if (!page) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS)
            throw CardError(4, "E_PERM", "probe allocation denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "probe allocation failed: " + winErr(e));
    }
    // 49 89 CA = mov r10,rcx；B8 <imm32> = mov eax,ssn；0F 05 C3 = syscall; ret
    page[0] = 0x49; page[1] = 0x89; page[2] = 0xCA; page[3] = 0xB8;
    page[4] = static_cast<BYTE>(ssnClose & 0xFF);
    page[5] = static_cast<BYTE>((ssnClose >> 8) & 0xFF);
    page[6] = static_cast<BYTE>((ssnClose >> 16) & 0xFF);
    page[7] = static_cast<BYTE>((ssnClose >> 24) & 0xFF);
    page[8] = 0x0F; page[9] = 0x05; page[10] = 0xC3;
    DWORD old = 0;
    if (!VirtualProtect(page, pageSize, PAGE_EXECUTE_READ, &old)) {
        DWORD e = GetLastError(); VirtualFree(page, 0, MEM_RELEASE);  // 失败分支先释放页
        if (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS)
            throw CardError(4, "E_PERM", "probe protect denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "probe protect failed: " + winErr(e));
    }
    emitLog(1, "INFO", "probe.allocated", 0, "private executable probe page prepared", nullptr, pageSize);
    HANDLE ev = CreateEventW(nullptr, FALSE, FALSE, nullptr);  // 未命名事件，仅本进程可见
    if (!ev) {
        VirtualFree(page, 0, MEM_RELEASE);
        throw CardError(2, "E_INTERNAL", "CreateEventW failed: " + winErr(GetLastError()));
    }
    PFN_NT_CLOSE fn = reinterpret_cast<PFN_NT_CLOSE>(page);
    NTSTATUS st = fn(ev);  // syscall 的 RIP 位于 MEM_PRIVATE 页，不在 ntdll，栈上无 ntdll 帧
    bool closedByStub = NT_SUCCESS(st);
    if (!closedByStub) CloseHandle(ev);  // 兜底关闭，确保句柄不泄漏
    if (!VirtualFree(page, 0, MEM_RELEASE))
        throw CardError(2, "E_INTERNAL", "probe page release failed: " + winErr(GetLastError()));
    char stText[32];
    std::snprintf(stText, sizeof(stText), "0x%08lX", static_cast<unsigned long>(st));
    emitLog(1, "INFO", "probe.done", 0,
            std::string("NtClose probe via private stub status=") + stText +
            " closed_by_stub=" + (closedByStub ? "1" : "0"));
    emitLog(1, "INFO", "probe.cleanup", 0, "probe handle and page released", nullptr, pageSize);
}
```
条件：见卡头前提；本段另需当前进程允许分配并提交私有可执行页（`--probe` 默认关闭，仅在隔离靶场显式开启）；仅对 `NtClose` 的解析 SSN 执行，目标句柄必为本程序自建事件。
检测/噪声：`VirtualAlloc`/`VirtualProtect(RW→RX)` 产生 ETW-TI `NtAllocateVirtualMemory`/`NtProtectVirtualMemory`（需反恶意软件 PPL/LightProtection 消费权限），并留下短时 `MEM_PRIVATE` 可执行页；`syscall` 时 RIP 位于私有页、调用栈缺 ntdll 帧、InstrumentationCallback 返回 RIP 落在非模块地址；内存扫描可命中 `B8 ?? ?? 00 00 0F 05 C3`。Sysmon 无通用 syscall 事件，不因绕过桩入口 hook 而告警。

### 14. 主流程编排与入口

本段以 `resolveSsn` 串起直接提取、跳转判定、stride 推断、邻居扫描与两级回退，每条候选都经 `validateResolution` 门禁；`run` 负责系统信息与配置校验、导出解析、桩分类、摘要输出与可选探针；`main` 统一捕获受控异常并映射 D02 退出码 0–4。

```cpp
// TartarusGate跳转提取SSN.cpp 第 14/14 段：主流程编排与入口
// resolveSsn：单目标 SSN 解析编排；输入导出表、桩表、模块范围、目标名、上界与配置步长，
// 返回校验通过的 ResolveResult；目标名不在导出抛 E_NOT_FOUND(1)，全部方法失败抛 E_VERSION(3)。
ResolveResult resolveSsn(const std::vector<ExportEntry>& exports,
                         const std::vector<StubInfo>& stubs,
                         ULONG_PTR modBase, SIZE_T modSize,
                         const std::string& targetName, UINT32 maxSsn, UINT32 configuredStride) {
    size_t idx = exports.size();
    for (size_t i = 0; i < exports.size(); ++i)
        if (exports[i].name == targetName) { idx = i; break; }
    if (idx == exports.size()) throw CardError(1, "E_NOT_FOUND", "target Nt export not found");
    const StubInfo& target = stubs[idx];
    ResolveResult r;
    if (target.hasDirectSsn) {
        r.ok = true; r.method = ResolveMethod::DirectStub; r.ssn = target.directSsn;
        r.note = "direct mov eax imm32";
        emitLog(1, "INFO", "ssn.direct", 0,
                "direct SSN=" + std::to_string(r.ssn) + " for " + targetName);
        validateResolution(stubs, idx, maxSsn, r);
        return r;
    }
    // 入口未命中标准字节即视为 hook，记录模式短名与相对偏移，转入邻接推算
    emitLog(2, "WARN", "ssn.hook.detected", 0,
            "hook pattern " + std::string(hookName(target.kind)) +
            " at offset " + std::to_string(target.hookOffset) +
            " on " + targetName + "; switching to neighbor scan");
    UINT32 stride = 0; size_t pairs = 0;
    inferStride(stubs, configuredStride, stride, pairs);
    // tryValidate：把单条解析路径的范围/一致性失败降级为 WARN 日志与 false，以便继续尝试下一级回退。
    auto tryValidate = [&](ResolveResult& cand) {
        try { validateResolution(stubs, idx, maxSsn, cand); return true; }
        catch (const CardError& e) {
            emitLog(2, "WARN", "ssn.validated", 3,
                    "candidate rejected: method=" + methodName(cand.method),
                    (std::string(e.shortCode) + ": " + e.detail).c_str());
            return false;
        }
    };
    ResolveResult cand;
    if (resolveByNeighbors(stubs, idx, stride, maxSsn, cand) && tryValidate(cand)) return cand;
    if (fallbackFreshyCalls(exports, stubs, targetName, maxSsn, cand) && tryValidate(cand)) return cand;
    if (fallbackHalosGate(stubs, idx, modBase, modSize, stride, maxSsn, cand) && tryValidate(cand)) return cand;
    throw CardError(3, "E_VERSION", "all SSN resolution methods exhausted");
}
// run：校验 x64 与页大小，合并配置，解析 ntdll 导出并分类全部桩，解析目标 SSN，
// 按 --selftest/--probe 决定是否输出只读摘要或执行良性 NtClose 探针；成功返回 0。
int run(int argc, char** argv) {
    SYSTEM_INFO si{};
    GetSystemInfo(&si);
#ifndef _WIN64
    throw CardError(3, "E_VERIFY", "x64 build required");
#endif
    if (si.dwPageSize != 4096) throw CardError(3, "E_VERIFY", "unexpected page size; probe assumes 4096");
    Options o{};
    parseArgs(argc, argv, o);
    if (o.help) {
        // 仅打印本卡参数与四个 D02/专有占位符对应开关，不解析配置、不访问内存
        std::printf("usage: TartarusGate [options]\n"
                    "  --config <path>        --log-level <DEBUG|INFO|WARN|ERROR>\n"
                    "  --nt-function <NtName> --max-ssn <uint32> --stub-stride <0|0x10|0x20>\n"
                    "  --selftest  --probe  --help\n");
        return 0;
    }
    loadConfig(o);
    ULONG_PTR modBase = 0; SIZE_T modSize = 0;
    checkSystemNtdll(GetModuleHandleW(L"ntdll.dll"), modBase, modSize);
    std::vector<ExportEntry> exports;
    parseExports(modBase, modSize, exports);
    std::vector<StubInfo> stubs = classifyAllStubs(exports, modBase, modSize);
    ResolveResult r = resolveSsn(exports, stubs, modBase, modSize, o.ntFunction, o.maxSsn, o.stubStride);
    std::printf("target=%s ssn=%u method=%s stride=%u\n", o.ntFunction.c_str(), r.ssn,
                methodName(r.method), r.strideUsed);
    emitLog(1, "INFO", "ssn.resolved", 0,
            "resolved " + o.ntFunction + " SSN=" + std::to_string(r.ssn) +
            " method=" + methodName(r.method) + " stride=" + std::to_string(r.strideUsed));
    if (o.selftest) {
        size_t hooked = 0;
        for (const auto& s : stubs) if (s.isHooked()) ++hooked;
        emitLog(1, "INFO", "selftest.ok", 0,
                "selftest ok: read_only=1 total=" + std::to_string(stubs.size()) +
                " hooked=" + std::to_string(hooked) +
                " ssn=" + std::to_string(r.ssn) + " method=" + methodName(r.method));
        return 0;
    }
    // --probe 只验证 NtClose：若目标已是 NtClose 则复用结果，否则单独解析 NtClose 的 SSN
    if (o.probe) {
        ResolveResult closeR = (o.ntFunction == "NtClose") ? r :
            resolveSsn(exports, stubs, modBase, modSize, "NtClose", o.maxSsn, o.stubStride);
        runBenignProbe(closeR.ssn, si.dwPageSize);
    }
    return 0;
}
}  // namespace
// main：程序入口；调用 run 并分层捕获 CardError、std::exception 与未知异常，
// 统一由 emitLog 写 fatal 日志并按 D02 第 5.1 节返回 0–4 退出码，不泄漏未知异常内容。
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
条件：见卡头前提；`--selftest` 始终只读并跳过 `--probe`；正式路径默认同样只读，仅显式 `--probe` 产生私有可执行页。
检测/噪声：正常解析仅产生进程创建（Sysmon 1、安全 4688）与只读内存/模块查询；`ssn.resolved` 与 `selftest.ok` 不含绝对地址；`--probe` 的观测见第 13 段与「对应检测观测」，`fatal` 按 `CardError` 的 code/shortCode 输出 rc=0–4。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印参数用法，不解析配置、不访问 `ntdll` | 0 | `E_OK` |
| 目标桩未被 hook（`4C 8B D1 B8 <imm32>`） | 直接读取 imm32 低 16 位，做范围与相邻一致性校验，`stdout` 输出 `target=... ssn=... method=direct stride=0` | 0 | `E_OK`（`ssn.direct`/`ssn.validated`/`ssn.resolved`） |
| 目标入口 `E9`/`EB`/`FF 25`/`E8`/`0xCC` 或其他跳转模式 | 记 `ssn.hook.detected` 与相对偏移，推断 stride，沿导出地址序扫描邻近未 hook 桩并按 `s ± (target - neighbor)/stride` 推算 | 0 | `E_OK`（`ssn.stride.inferred`/`ssn.neighbor.found`/`ssn.validated`） |
| 邻居扫描无一致结果 | 自动尝试 FreshyCalls 地址排序，再用最近干净桩 imm32 交叉核对 | 0 | `E_OK`（`ssn.fallback.freshycalls`） |
| FreshyCalls 因 Win11 编号空洞核对失配 | 自动尝试 Halo's Gate 固定步长原始地址扫描并投票 | 0 | `E_OK`（`ssn.fallback.halosgate`） |
| 邻近桩均被 hook、桩间距因版本不一致、SSN 超出 `<MAX_SSN>` 或相邻一致性失败 | 三条路径耗尽或门禁拒绝，不猜测 SSN、不执行探针 | 3 | `E_VERSION` 或 `E_VERIFY`（`ssn.validated` WARN/`fatal`） |
| `--probe` 启用且目标非 `NtClose` | 另行解析 `NtClose` 的 SSN，在自有进程写桩关闭自建未命名事件并释放探针页 | 0 | `E_OK`（`probe.allocated`/`probe.done`/`probe.cleanup`） |
| `<NT_FUNCTION_NAME>` 不在 `ntdll` 导出表 | 不做邻居扫描，直接退出 | 1 | `E_NOT_FOUND`（`fatal`） |
| 非 x64、页大小非 4096、`ntdll.dll` 不在 System32、导出表越界、`<STUB_STRIDE>` 与实测冲突 | 在读取/推算前拒绝，不写内存 | 3 | `E_VERIFY`（`fatal`） |
| 未知参数或缺值、`<MAX_SSN>` 越界、`<STUB_STRIDE>` 非 0/16/32、日志级别或目标名非法、显式 `--config` 不存在 | 参数或配置合并阶段退出 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝，不继续解析导出 | 3 | `E_JSON`（`fatal`） |
| 配置字段类型不符、环境变量数字解析失败 | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 配置文件读取被拒、`ntdll` 代码页读取被拒、`--probe` 分配或改保护被拒 | 按权限错误退出；探针失败分支释放已分配页 | 4 | `E_PERM`（`fatal`） |
| 未预期 C++ 异常或非权限系统 API 失败 | `main` 兜底，`fatal` 不输出未知异常细节 | 2 | `E_INTERNAL`（`fatal`） |

## 对应检测观测

观测点按库内 [检测映射：直接与间接系统调用](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 1–6 节与 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 整理，算法对照见 [Hell's Gate、Halo's Gate、Tartarus Gate、RecycledGate 算法对照](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md)，回退排序见 [FreshyCalls 桩与解析注释](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/FreshyCalls-桩与解析注释.md)。本卡只做文档核对，未在实机采集事件；事件 ID 与字段随 Windows 版本和采集配置变化，落地前以目标版本 manifest 核对，规则名与阈值**写卡时回填**。

- **解析阶段（只读）**：`GetModuleHandleW`、`GetModuleFileNameW`、`VirtualQuery` 与 32 字节只读拷贝不改写 `ntdll` 代码页，不产生 Sysmon 8（`CreateRemoteThread`）、Sysmon 10（`ProcessAccess`）或页保护翻转事件；常规日志中只能看到执行本程序的进程创建（Sysmon 1 `ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`；Windows 安全日志 4688，需启用命令行记录）。把「扫描 ntdll 导出与桩字节」单独当恶意判据会大量误报调试器、分析器与安全产品，应只作上下文。
- **被 hook 环境下的判定点**：`ssn.hook.detected` 对应的是目标桩入口出现 `E9`/`EB`/`FF 25`/`E8`/`0xCC` 等非标准字节，其本身的可见性来自宿主 EDR 的 inline hook；防守方可比对「用户态钩子记录的 `Nt*` 调用计数」与「内核回调/ETW-TI 的敏感系统调用计数」之差，识别绕过桩入口的调用。`Microsoft-Windows-Threat-Intelligence` 的敏感系统调用事件在内核服务分派层发出，不经过 ntdll，通常需反恶意软件 PPL/LightProtection 权限消费；Sysmon **没有**通用「syscall 被调用」事件，不能凭无 Sysmon 告警判无行为。对应规则名与阈值**写卡时回填**。
- **后续 syscall 位置（`--probe`）**：探针页为自有进程的 `MEM_PRIVATE` 页，含 `49 89 CA B8 <ssn> 0F 05 C3`；`VirtualAlloc(RW)` 与 `VirtualProtect(RX)` 产生 ETW-TI `NtAllocateVirtualMemory`/`NtProtectVirtualMemory` 事件，可按调用栈与普通 JIT 区分（字段与可见性随 build 变化）。执行瞬间 `syscall` 的 RIP 不在 `ntdll` 地址范围内、调用栈缺 ntdll 帧、`[rsp]` 返回地址指向程序 EXE 的 `.text`；线程 `InstrumentationCallback` 记录的内核返回 RIP 落在私有页而非模块。按 [检测映射第 3 节调用栈判据](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md)，「RIP 不在 ntdll 桩范围」即直接 syscall 特征；内存扫描/YARA 可在解码后匹配非 `ntdll.dll`/`wow64cpu.dll` 模块或私有可执行页中的 `B8 ?? ?? 00 00 0F 05 C3` 与 `4C 8B D1 B8 ?? ?? 00 00`。误报来自调试器、仿真器、加密狗 SDK、安全产品自带桩与 JIT，需结合模块签名、路径与内核事件语义。对应规则名与阈值**写卡时回填**。
- **Sysmon、Sigma 与周边关联**：Sysmon 1/7/8/10/22/3 与 Windows 安全日志字段见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)；Sigma 适合做进程来源与非标准模块加载的周边关联，见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)；字节模式规则见 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。网络层（Suricata、代理、防火墙）看不到 syscall 本身，只用于后续流量关联。
- **ATT&CK 与方法差异**：`T1106`（Native API，<https://attack.mitre.org/techniques/T1106/>；关联内存驻留与本机 API 执行说明见 [T1620-T1106-反射加载与本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)）。本卡区分三种 SSN 来源：`direct` 表示目标桩未 hook，`neighbor` 与 `freshycalls`/`halosgate` 表示在 hook 环境下推算；后三者与 `eax` 中的 SSN 均可能被 EDR 的调用栈判据关联。库内该卡专属检测映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 本程序只读解析 `ntdll` 导出与代码页，不改写系统 DLL、不写注册表、不创建服务或计划任务、不联网；正常退出无需系统级回滚。
- `--probe` 的自动清理：`NtClose` 自建事件若未被探针桩关闭则由 `CloseHandle` 兜底关闭，探针页用 `VirtualFree(..., MEM_RELEASE)` 释放；改保护失败分支在抛异常前先释放页。若进程被强制终止导致页面残留，随自有靶场进程结束由系统回收，不手工改写系统 DLL。
- 复验方法：运行 `TartarusGate跳转提取SSN.exe --selftest`，核对 `stdout` 的 `target=... ssn=... method=...` 与 `stderr` 末条 `selftest.ok`（`read_only=1`）及 `rc=0`；启用 `--probe` 后核对 `probe.done` 与 `probe.cleanup`，并确认 `NtClose` 返回 `STATUS_SUCCESS`（`0x00000000`）；与基线 ntdll 文件的 SHA-256 比对，确认系统目录映像未变化。
- 删除测试产物：删除编译产生的 `TartarusGate跳转提取SSN.exe`、`.obj`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_NT_FUNCTION_NAME`、`CSKF_MAX_SSN`、`CSKF_STUB_STRIDE`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_NT_FUNCTION_NAME CSKF_MAX_SSN CSKF_STUB_STRIDE`）；若曾为观测临时启用 ETW 会话、Sysmon 配置或 Analytic 通道，用备份配置恢复、停掉自建会话并删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-209 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（`代码卡/` 用途与维护入口；本次按限制只写卡文件，未改 README 与交接表）。
- [Hell's Gate、Halo's Gate、Tartarus Gate、RecycledGate 算法对照](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md)、[FreshyCalls 关键代码注释](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/FreshyCalls-桩与解析注释.md)、[机制与源码拆解：直接与间接系统调用](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md)、[检测映射：直接与间接系统调用](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md)、[来源说明：SysWhispers、SysWhispers2、SysWhispers3、FreshyCalls 及未归档的 syscall 相关仓库](../../../../参考资料/来源说明/红队与对抗/直接与间接系统调用.md)：桩布局、邻居步长推算、回退路径、检测观测面与上游许可状态（均为静态阅读，未实机验证）。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)、[T1620-T1106-反射加载与本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)：事件字段、规则方向与 ATT&CK 编号对照。

### 官方文档与上游出处

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| TartarusGate | trickster0 | <https://github.com/trickster0/TartarusGate> | 库内登记提交 `ebe05eafd5ed466a6bb944b88ab422725a61d4f5`（取得 2026-12-20）；仅作算法机制出处，未复制源码 | 仓库无 `LICENSE`，许可待上游补充 |
| Halo's Gate（SEKTOR7 / Reenz0h 博文） | SEKTOR7 | <https://blog.sektor7.net/#!res/2021/halosgate.md> | 博文页面版本以官方站点为准；仅作算法机制出处 | 博文未附明确许可，未复制原文 |
| FreshyCalls | ElephantSe4l（仓库现属 crummie5） | <https://github.com/crummie5/FreshyCalls> | 库内归档提交 `112bdf0db63a5f7104ba5243af6a672bc098a1ad`（2026-12-20 取得） | MPL-2.0（`LICENSE.md` 原文保留；README 另含学术用途声明） |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1106 Native API | The MITRE Corporation | <https://attack.mitre.org/techniques/T1106/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、字节操作码、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游 TartarusGate 与 Halo's Gate 未附明确许可，其源码与博文未并入本卡、不构成再授权；FreshyCalls 的 MPL-2.0 原文见库内归档。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，示例时间戳与日志数值均为虚构示意；本卡未编译、未运行、未采集实机事件，证据状态为 `文档核对`。
取得日期：2026-12-22。
