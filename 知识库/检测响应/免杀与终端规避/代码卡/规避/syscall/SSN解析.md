# Halo's Gate / Hell's Gate SSN 解析（R-C2X-34）
语言/运行时：C++17（MSVC x64；单文件，仅当前进程只读解析） ｜ 平台与架构：Windows 10/11 x64（原生 x64 进程，不含 WOW64/ARM64） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机内运行；同进程读取 `ntdll.dll` 内存映像与磁盘副本，无需跨进程权限或管理员权限；`ntdll` 未被完全 hook 且保留 0x20 等距桩 ｜ 动作：按名称解析 `ntdll` PE 导出表取函数 RVA → 匹配入口 `4C 8B D1 B8 <SSN:4字节>` 提取 SSN（Hell's Gate）→ 匹配失败时按相邻导出桩 SSN 加减步数推算（Halo's Gate）→ 与地址排序基线及磁盘副本交叉核对并输出只读结果 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-34 的完整可编译 C++17 单文件实现，源文件保存为 `SSN解析.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程**内用 `GetModuleHandleW(L"ntdll.dll")` 取得已加载的 `ntdll` 基址，解析 PE 导出表定位目标函数名，读取该函数入口的 8 字节机器码提取系统服务号（System Service Number，SSN）；入口被 inline hook 时按 Halo's Gate 思路向相邻导出桩扫描并用邻居 SSN 加减步数推算目标 SSN，最后与「按地址排序的导出下标」及磁盘 `System32\ntdll.dll` 中的原始桩字节交叉核对。用途是检测研究与验证：确认「内核看到敏感操作但用户态 ntdll 桩入口被改写」这一观测面，核对不同 Windows 10/11 构建上的 SSN 解析一致性，并为「与直接 syscall 检测合并判读」提供可迁移的判据。

程序只读：不调用 `LoadLibraryW` 加载额外模块，不调用 `VirtualProtect` 改页保护，不写任何内存与磁盘文件，不访问其他进程，不生成 `syscall` 桩、不发起系统调用。因此本卡不提供真实规避部署步骤，也不产生可用于绕过终端防护的调用载荷；`--selftest` 进一步限定为只读自检模式，只做配置解析、PE 与导出表解析、模式匹配与推算，输出将要报告的 SSN 与解析路径后退出。只在已授权隔离靶场、自有测试进程或自建测试虚拟机内运行；不写真实地址、凭据、密钥与二进制产物。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：`<CONFIG_FILE>`、`<LOG_LEVEL>` 按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节。卡头、代码单元、构建与收尾四节按 [数据契约](../../../../../../项目文档/数据契约.md)「代码卡」一节，写法与注释按 [写作规范](../../../../../../项目文档/写作规范.md)。

### 调用链关键约定与易错点

1. **PE 导出表三张表与按名称查找**。`IMAGE_EXPORT_DIRECTORY` 的 `AddressOfFunctions`（`NumberOfFunctions` 个 DWORD RVA）、`AddressOfNames`（`NumberOfNames` 个 DWORD 名称 RVA）、`AddressOfNameOrdinals`（`NumberOfNames` 个 WORD 下标）三张表都存 RVA。`AddressOfNameOrdinals[i]` 是 `AddressOfFunctions` 的**数组下标**，不是导出序号（Ordinal），更不是 `Base + i`；按名称查找时先遍历 `AddressOfNames` 做精确字符串比较，命中第 `i` 项后取 `ord = AddressOfNameOrdinals[i]`，再取 `funcRva = AddressOfFunctions[ord]`。跳过 `funcRva == 0` 的空槽与落在 `[ExportRva, ExportRva + ExportSize)` 内的转发导出；`ord >= NumberOfFunctions` 判为 PE 结构非法。导出名区分大小写，`NtClose` 与 `ZwClose` 在用户态指向同一段桩字节。

2. **x64 未钩子桩前 8 字节规范与字节含义**。Windows 10/11 x64 未挂钩的 `Nt*`/`Zw*` 桩入口为 `4C 8B D1 B8 <SSN:4字节>`：`4C 8B D1` = `mov r10, rcx`（把第 1 个参数从 `rcx` 挪到 `r10`，因为 `syscall` 指令会改写 `rcx`/`r11`），`B8` = `mov eax, imm32`，随后的 4 字节是小端 SSN，高 2 字节为 `00 00`。清单所述「前 5 字节匹配 `4C 8B D1 B8 ?? ?? ?? ??`」实际指入口 4 字节操作码 `4C 8B D1 B8` 加 4 字节立即数，共 8 字节；只读前 5 字节拿不到完整 SSN，本卡按完整 8 字节匹配并校验高 16 位为 0、低 16 位大于 0。Win10 TH2 以后桩内 `syscall` 通常在 `+0x12`（前面有 `test byte ptr [7FFE0308h],1; jne` 分支），Win10 早期在 `+0x8`，但 SSN 提取只看前 8 字节，与 `syscall` 偏移无关；字节形态见 [机制与源码拆解](../../../../终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 第 2 节。

3. **Hell's Gate 匹配失败时的处理**。入口 8 字节不满足 `4C 8B D1 B8 <SSN> 00 00` 时，Hell's Gate 原算法直接返回失败（其逐字节后移扫描遇到 `0F 05`/`C3` 即中止，避免扫进相邻桩或跳板误配）。本卡不把前 32 字节的宽松扫描当作成功，而是把入口判定为「hook 或布局异常」，转入 Halo's Gate 邻居推算；记录入口前 8 字节十六进制供检测侧留痕。典型 hook 是入口 `E9 rel32` 或 `FF 25` 跳转，也可能是 `4C 8B D1` 之后在 `+3` 处下 `E9`（Tartarus Gate 的补充分支），两者都会使入口 8 字节模式失配。

4. **Halo's Gate 按相邻导出推算 SSN 与放弃条件**。x64 ntdll 的 `Nt*`/`Zw*` 桩按 SSN 升序、约 `0x20` 字节等距排列，因此入口被 hook 时从目标 RVA 按 `±0x20 × idx`（`idx = 1..500`，先高地址后低地址）找未 hook 的相邻导出桩：高地址邻居的 SSN 更大，取 `目标 SSN = 邻居 SSN + idx`；低地址邻居更小，取 `目标 SSN = 邻居 SSN - idx`。本卡用有符号 64 位加减，规避上游示例 `(high << 8) | low - idx` 的运算符优先级与借位隐患；并对候选施加三项限制（修复上游无边界检查的缺陷）：候选须落在目标桩所在的可执行节内、`候选 + 8` 不越出节尾、候选 RVA 须在导出表地址集合中；同时用「按地址排序的导出下标差」核对是否等于 `±idx`，不等则放弃该候选。放弃条件：全部 ±500 步邻居都被 hook、间距不再是 `0x20`、候选 SSN 落到 `<= 0` 或 `> 0xFFFF`、或推算结果与排序基线/磁盘原始桩不一致，此时记 `E_VERIFY` 并退出 3，不把 0 当作有效 SSN（上游 Tartarus Gate 哈希未命中时返回 TRUE 且 `wSystemCall` 仍为 0 的缺陷见 [算法对照](../../../../终端检测机制深挖/直接与间接系统调用/拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md) 第 2 节）。算法差异另见 [SysWhispers3 注释](../../../../终端检测机制深挖/直接与间接系统调用/拆解注释/SysWhispers3-恢复方式与SC_Address注释.md) 第 3 节 `SC_Address`：它找的是邻居的 `0F 05 C3`，不校验邻居 SSN。

5. **Windows 10/11 构建差异与 SysWhispers3 的 SSN 版本差异**。SSN 是 `KiServiceTable` 下标，按 `ntoskrnl` 内服务例程地址排序分配；新增/删除服务或目标文件顺序变化会让后续 SSN 整体漂移，同一「Windows 11 24H2」在不同累积更新里也可能不同。库内归档的 [SysWhispers v1 版本表](../../../../终端检测机制深挖/直接与间接系统调用/上游原文/SysWhispers/data/syscall_numbers.json) 止于 Windows 10 21H1，例如 `NtCreateThreadEx` 从 Win7 的 165 变到 Win10 2004 的 193，Windows 11 各构建号不在表内。SysWhispers v1 用 PEB 版本分支查静态表，遇到未收录版本跳到只 `ret` 的未知分支；SysWhispers2/3 改为运行时把 `Zw*` 导出按地址排序取下标（SysWhispers2 上限 500，SysWhispers3 提高到 600），需过滤 `Nt*`/`Zw*` 别名重复与 `NtGetTickCount` 这类非系统调用导出，EAT hook 或非微软 `ntdll` 会使其错位；本卡把排序下标仅作交叉核对，不替代桩字节读取。用错 SSN 会命中另一个真实服务，可能返回 `0xC000000D`、`0xC0000008`、`0xC0000005`，也可能执行不相干操作；解析阶段核对 SSN 应排在怀疑参数之前。

6. **模块基址与 RVA 换算**。内存中已加载模块：`VA = DllBase + RVA`，其中 `DllBase` 由 `GetModuleHandleW(L"ntdll.dll")` 取得，`RVA` 来自导出表，边界用 `IMAGE_OPTIONAL_HEADER64::SizeOfImage` 约束；不能直接把磁盘文件偏移当 RVA。磁盘副本：`RVA → 文件偏移` 需遍历 `IMAGE_SECTION_HEADER`，找到 `VirtualAddress <= RVA < VirtualAddress + max(VirtualSize, SizeOfRawData)` 的节，取 `PointerToRawData + (RVA - VirtualAddress)`，并确认偏移加读取长度不超过 `SizeOfRawData` 与文件大小。本卡用 `GetSystemDirectoryW` 拼出 `System32\ntdll.dll` 只读打开，比较内存与磁盘的目标桩/邻居桩前 8 字节；磁盘读取失败只记 WARN 不阻断，因为磁盘对比是附加核验。

7. **`--selftest` 只读模式与结果输出**。`--selftest` 仍执行完整参数合并、PE/导出表解析、模式匹配与邻居推算、排序基线与磁盘交叉核对，但只输出 RVA、SSN、解析路径与 `selftest.ok` 日志，不写任何文件与内存；不传 `--selftest` 时同样只读，只是结束事件名为 `result.ok`。输出不含绝对模块 VA、真实地址与凭据。目标函数名由 `--function` 配置，默认 `NtClose`（在多数 Windows 10/11 构建上稳定存在且带独立桩），可换为 `NtAllocateVirtualMemory`、`NtProtectVirtualMemory` 等 `[A-Za-z0-9_]` 且以 `Nt`/`Zw` 开头的导出名；若所选 `Nt*` 并非系统调用，排序基线核对会报 `E_VERIFY`。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别的日志不写 |

本卡自有程序选项（不是 D02 固定占位符）：`--selftest`（只读自检模式，行为见上节）、`--function <NAME>`（配置目标导出函数名，默认值取编译宏 `CSKF_TARGET_FUNCTION_DEFAULT` = `"NtClose"`，按 `命令行 > CSKF_TARGET_FUNCTION > JSON target_function > 编译期宏` 合并，值须为 1–64 字符 `[A-Za-z0-9_]` 且以 `Nt` 或 `Zw` 开头）、`--help`（打印用法退出 0）。`--config` 显式指定但文件不存在或不可读退出 1（`E_ARG`）；读取被拒绝退出 4（`E_PERM`）；默认路径不存在时跳过文件层；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；未知字段忽略并只记一次计数告警，不打印字段名与值。

隔离靶场 `cskf.json` 示例（仅本卡字段，可用 `jq -e . cskf.json >/dev/null` 校验）：`{"log_level": "INFO", "target_function": "NtClose"}`。该文件不含真实令牌、凭据与主机信息，测试后删除，不提交入库。

日志字段按 D02 第 4 节写 `stderr`，每行一个完整 JSON 对象，UTF-8 无 BOM，行尾 `\n`：固定字段 `ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `ssnresolve`）、`event`、`session_id`（固定 `""`）、`task_id`（固定 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.loaded`、`config.unknown`、`selftest.begin`、`selftest.ok`、`module.loaded`、`module.reject`、`export.parsed`、`export.lookup`、`pattern.match`、`pattern.mismatch`、`halo.neighbor`、`ssn.crosscheck`、`disk.read`、`disk.compare`、`result.ok`、`fatal`。

一条虚构的成功流程日志示例（RVA、时间与结果为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"ssnresolve","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO selftest=1 target=NtClose"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"ssnresolve","event":"module.loaded","session_id":"","task_id":"","rc":0,"msg":"ntdll.dll verified in System32"}
{"ts":"2026-12-22T08:00:00.126Z","level":"INFO","component":"ssnresolve","event":"export.parsed","session_id":"","task_id":"","rc":0,"msg":"export table parsed","bytes":2480}
{"ts":"2026-12-22T08:00:00.127Z","level":"INFO","component":"ssnresolve","event":"halo.neighbor","session_id":"","task_id":"","rc":0,"msg":"inferred SSN from neighbor idx=1 dir=+1 neighbor_ssn=15"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"ssnresolve","event":"selftest.ok","session_id":"","task_id":"","rc":0,"msg":"selftest ok: target=NtClose ssn=15 method=halosgate"}
```
条件：仅在隔离靶场的当前用户自有进程运行；`stderr` 日志由调用方按需重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；`msg` 含函数名、RVA 与解析路径，属于本机操作留痕，不含凭据与真实地址。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；正常模式解析、排序基线与磁盘核对均成功 |
| 1 | `E_ARG` | 未知参数或缺值、`--log-level` 非枚举、`--function` 名称非法、显式 `--config` 不存在或不可读 |
| 2 | `E_INTERNAL` | 未预期 C++ 异常或文件读取的非权限类 I/O 失败 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型不符、加载的 `ntdll.dll` 不在 System32、PE 头或导出表非法、目标导出不存在、Hell's Gate 与 Halo's Gate 均失败、推算 SSN 与排序基线或磁盘原始桩不一致（`E_VERIFY`） |
| 4 | `E_PERM` | 读取配置文件或磁盘 `System32\ntdll.dll` 被拒绝（仅配置文件拒绝导致退出，磁盘副本拒绝时记 WARN 并继续） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /O2 /W4 SSN解析.cpp /link /MACHINE:X64 kernel32.lib`（MSVC 19.3x / VS 2022 x64 工具集，Windows SDK 10.0.22621；不提交 `.exe`/`.obj`）。

## 代码单元

源码按职责分为 14 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `SSN解析.cpp`。

### 1. 文件头、编译期默认宏与 CliError

本段给出 `SSN解析.cpp` 的编译前提、头文件与三个编译期默认宏，并定义携带 D02 退出码与错误短码的受控异常 `CliError`。宏仅作最低优先级兜底，正式运行须由命令行、`CSKF_*` 环境变量或 JSON 提供；`_M_X64` 护栏拒绝 WOW64/ARM64 构建。

```cpp
// SSN解析.cpp 第 1/14 段：文件头、编译期默认宏与 CliError
// SSN解析.cpp —— R-C2X-34：Halo's Gate / Hell's Gate SSN 解析（只读，仅当前进程）
// 用途：在自有隔离靶场进程内解析 ntdll 导出表与 x64 桩入口，提取或推算 SSN，
//       供检测规则研究核对使用。不发起系统调用、不改内存、不访问其他进程。
// 输入：--config <path>、--log-level <DEBUG|INFO|WARN|ERROR>、
//       --function <Nt*/Zw* 导出名>、--selftest、--help。
// 依赖：MSVC x64（_M_X64）、Windows SDK 10.0.22621、kernel32.lib；
//       仅使用 windows.h/winnt.h 与 C++ 标准库，无自定义头文件。
// 输出：stdout 一行摘要（目标名、RVA、SSN、解析路径）；stderr JSON Lines 日志；
//       退出码 0–4 与错误短码按 R-C2X-D02 第 5 节。
// windows.h/winnt.h 提供 Win32 API 与 PE 结构定义；标准库提供容器、字符串、格式化与异常处理。
// WIN32_LEAN_AND_MEAN 精简 windows.h；NOMINMAX 禁用 min/max 宏，避免与 std::min/std::max 冲突。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
// 未显式定义时提升到 Win8+，以声明 GetSystemTimePreciseAsFileTime。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // GetSystemTimePreciseAsFileTime 需要 Win8+ 声明
#endif
#include <windows.h>
#include <winnt.h>

// 标准库头文件：算法、定宽整数、格式化输出、环境变量、字符串与字节处理、时间、容器与异常。
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwchar>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

// 编译期架构护栏：仅允许 MSVC x64；WOW64/ARM64 的 ntdll 桩布局与本节假设不符。
#if !defined(_M_X64)
#error "本卡仅支持 MSVC x64 构建（_M_X64）；WOW64/ARM64 桩布局不同，禁止编译"
#endif

// 三个编译期默认宏对应 D02 占位符 <CONFIG_FILE>/<LOG_LEVEL> 与本卡目标函数，仅作最低优先级兜底。
// 编译期默认宏：D02 合并顺序最低层，仅隔离靶场默认值，不含真实地址或凭据。
// 均可在 cl 命令行用 /DCSKF_*_DEFAULT=... 覆盖；正式运行由命令行/环境变量/JSON 决定。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_TARGET_FUNCTION_DEFAULT
#define CSKF_TARGET_FUNCTION_DEFAULT "NtClose"
#endif

// 匿名命名空间：内部链接，所有辅助实现仅本翻译单元可见。
namespace {

// CliError：携带 D02 退出码与错误短码的受控异常，由 main 统一捕获写 fatal 日志并返回 rc。
// 输入 rc(0..4)、code(D02 第 5.2 节短码)、m(人类可读原因)；继承 std::runtime_error 保存 m。
// 构造无失败分支；配置/校验/解析各阶段按需抛出，不在库内直接写 stderr。
// 统一受控错误：rc 为 D02 进程退出码 0–4，code 为 D02 第 5.2 节错误短码。
struct CliError : std::runtime_error {
  int rc;
  std::string code;
  // CliError 构造函数：把 rc 与 code 存入成员，并把 m 转交 std::runtime_error；不抛异常。
  CliError(int r, const std::string& c, const std::string& m)
      : std::runtime_error(m), rc(r), code(c) {}
};
```
条件：见卡头前提；本段另需 MSVC x64 与 Windows SDK 10.0.22621，可在 `cl` 命令行用 `/DCSKF_*_DEFAULT=...` 覆盖默认宏。
检测/噪声：无独立行为，随主流程（main 与四层配置合并）触发；本段只有编译期声明与宏，运行时不产生文件、进程或网络事件。

### 2. Logger 日志器：级别、转义、UTC 时间戳与 JSON Lines 输出

本段实现 `Logger`：把级别名映射为 0..3 阈值，转义字符串并生成 RFC 3339 UTC 毫秒时间戳，向 `stderr` 输出单行 JSON Lines。输入为事件名、级别、结果码与消息及可选 `err`/`bytes`/`duration_ms`；低于阈值的事件直接丢弃，写 `stderr` 失败不改变退出码。

```cpp
// SSN解析.cpp 第 2/14 段：Logger 日志器：级别、转义、UTC 时间戳与 JSON Lines 输出
// Logger：封装 D02 日志阈值、级别映射、JSON 字符串转义、UTC 时间戳与单行 JSON Lines 输出。
// ------------------------------ 日志（D02 第 4 节） ------------------------------
struct Logger {
  // threshold：日志过滤阈值，0=DEBUG、1=INFO、2=WARN、3=ERROR；由 MergeConfig 覆盖。
  int threshold = 1;  // 默认 INFO；级别顺序 DEBUG=0 < INFO=1 < WARN=2 < ERROR=3
  // LevelOf：输入级别名字符串，输出 0..3 比较值；无法识别返回 -1，配置阶段据此报 E_ARG(1)，Emit 据此丢弃日志。
  static int LevelOf(const std::string& s) {
    // 四枚举按严格程度递增；非法值返回 -1 而非默认 INFO，避免静默放宽配置。
    if (s == "DEBUG") return 0; if (s == "INFO") return 1;
    if (s == "WARN") return 2; if (s == "ERROR") return 3;
    return -1;  // 非法枚举由配置校验阶段按 E_ARG 拒绝
  }
  // Escape：把任意字节串转义为合法 JSON 字符串内容（不含外层引号）；输入 in，输出转义串，无失败分支。
  // JSON 字符串转义：控制字符、引号与反斜杠必须转义，保证单行合法 JSON。
  static std::string Escape(const std::string& in) {
    // 预留 8 字节余量减少扩容；kHex 供 \u00xx 低半字节查表。
    static const char* kHex = "0123456789abcdef"; std::string out; out.reserve(in.size() + 8);
    // 按无符号字节遍历，避免高位字节因符号扩展被误判。
    for (unsigned char c : in) {
      // 双引号与反斜杠前补反斜杠。
      if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }
      // 可打印 ASCII 原样保留。
      else if (c >= 0x20 && c < 0x7F) out.push_back(static_cast<char>(c));
      // 其余字节（含 UTF-8 多字节与控制字符）统一按 \u00xx 编码，保证单行合法 JSON。
      else { out += "\\u00"; out.push_back(kHex[(c >> 4) & 0xF]); out.push_back(kHex[c & 0xF]); }
    }
    return out;
  }
  // UtcNow：生成 RFC 3339 UTC 毫秒时间戳 YYYY-MM-DDTHH:MM:SS.mmmZ；输入系统时钟，输出字符串，无失败分支。
  // RFC 3339 UTC 毫秒时间戳：FILETIME（1601 年起 100ns）换算 Unix 毫秒，
  // 减 11644473600000 得 1970 年起毫秒；禁止本地时区与无 Z 格式。
  static std::string UtcNow() {
    // GetSystemTimePreciseAsFileTime 取 1601 年起 100ns 精度的 FILETIME。
    FILETIME ft{}; GetSystemTimePreciseAsFileTime(&ft);
    // 合并高低 32 位为 64 位计数，避免分别运算溢出。
    ULARGE_INTEGER u{}; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    // 100ns 转毫秒除以 10000，再减 11644473600000 得 Unix 纪元毫秒（1601→1970 差值）。
    const unsigned long long unix_ms = (u.QuadPart / 10000ULL) - 11644473600000ULL;
    // 拆分秒与毫秒供 _gmtime64_s 与三位补零格式化使用。
    const time_t sec = static_cast<time_t>(unix_ms / 1000ULL);
    // _gmtime64_s 转 UTC 日历时间，不使用本地时区。
    struct tm utc {}; _gmtime64_s(&utc, &sec);
    // 定长缓冲容纳完整时间戳。
    char buf[32];
    // 年份 +1900、月份 +1，毫秒补零三位并以 Z 结尾。
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<int>(unix_ms % 1000ULL));
    return buf;
  }
  // Emit：按 D02 第 4 节向 stderr 写一行 JSON Lines。输入 level/event/rc/msg 及可选 err、bytes、duration_ms；
  // component 固定 ssnresolve，session_id/task_id 为空串；无返回值，stderr 写失败不改变退出码。
  // 失败分支：LevelOf(level) < threshold 时直接丢弃该事件。
  void Emit(const char* level, const char* event, int rc, const std::string& msg,
            const std::string& err = "", long long bytes = -1, long long duration_ms = -1) {
    // 级别过滤：仅输出达到阈值的事件。
    if (LevelOf(level) < threshold) return;  // 低于 <LOG_LEVEL> 的事件不写
    // 按固定字段顺序拼装 ts/level/component/event/session_id/task_id/rc/msg。
    std::string line = "{\"ts\":\"" + UtcNow() + "\",\"level\":\"" + level +
                       "\",\"component\":\"ssnresolve\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" +
                       std::to_string(rc) + ",\"msg\":\"" + Escape(msg) + "\"";
    // 可选 err：非空才输出并转义。
    if (!err.empty()) line += ",\"err\":\"" + Escape(err) + "\"";
    // 可选 bytes：非负才输出。
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    // 可选 duration_ms：非负才输出。
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    // 结束对象补换行并立即刷新 stderr，保证重定向时实时落盘。
    std::fputs((line + "}\n").c_str(), stderr); std::fflush(stderr);
  }
};
```
条件：见卡头前提；本段另需 `stderr` 可写（重定向时由调用方放在仅当前用户可读写的隔离目录，测试后删除）。
检测/噪声：日志为本程序自产记录，不是系统遥测；只含函数名、RVA、解析路径、错误码与字节数，不写真实地址与凭据。

### 3. JsonValue 与 UTF-8/BOM 校验

本段定义 JSON 值的精简表示 `JsonValue`，并提供 `ValidUtf8` 对配置文本做全量 UTF-8 与 BOM 校验。输入为配置字节串，返回布尔结果；BOM、截断、非法续字节、过长编码与代理区码点均返回 `false`，由 `JsonParser::Parse` 归 `E_JSON`（退出 3）。

```cpp
// SSN解析.cpp 第 3/14 段：JsonValue 与 UTF-8/BOM 校验
// 最小严格 JSON 解析器：仅解析 D02 扁平对象，拒绝 BOM/非法 UTF-8/重复键/尾随内容；
// 由 CliError 区分语法错误 E_JSON(3) 与字段类型错误 E_VERIFY(3)。
// ------------------------------ 最小严格 JSON 解析器 ------------------------------
// 仅解析 D02 所需的扁平 JSON 对象；拒绝 BOM、非法 UTF-8、重复键、尾随内容，
// 区分语法错误（E_JSON）与字段类型错误（E_VERIFY）。
// JsonValue：JSON 值的精简表示；type 区分 Null/Bool/Number/String/Array/Object，
// boolean 存布尔值，text 存 String 解码文本或 Number 原文，array/object 存复合值。
struct JsonValue {
  enum Type { Null, Bool, Number, String, Array, Object } type = Null;
  bool boolean = false;
  std::string text;  // String 或 Number 原文
  std::vector<JsonValue> array;
  std::map<std::string, JsonValue> object;
};

// ValidUtf8：完整校验配置文本是否为合法 UTF-8 且无 BOM；输入 s，返回 true 表示可交给解析器。
// 失败时由 JsonParser::Parse 抛 CliError(3,"E_JSON",...)，不逐处报告具体位置。
bool ValidUtf8(const std::string& s) {
  // 显式拒绝 UTF-8 BOM（EF BB BF），D02 规定带 BOM 归 E_JSON。
  if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
      static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF) return false;  // D02：BOM 归 E_JSON
  // 逐码点扫描字节串。
  size_t i = 0;
  while (i < s.size()) {
    // 取首字节并按无符号解释。
    const unsigned char c = static_cast<unsigned char>(s[i]);
    // ASCII 单字节直接通过。
    if (c < 0x80) { ++i; continue; }
    // 初始化多字节序列长度与码点。
    size_t n = 0; unsigned int cp = 0;
    // 110xxxxx：2 字节序列首字节，取低 5 位。
    if ((c & 0xE0) == 0xC0) { n = 2; cp = c & 0x1F; }
    // 1110xxxx：3 字节序列首字节，取低 4 位。
    else if ((c & 0xF0) == 0xE0) { n = 3; cp = c & 0x0F; }
    // 11110xxx：4 字节序列首字节，取低 3 位。
    else if ((c & 0xF8) == 0xF0) { n = 4; cp = c & 0x07; }
    // 其他首字节（孤立续字节 10xxxxxx 或 0xF8+）非法。
    else return false;
    // 剩余字节不足 n 表示序列截断。
    if (i + n > s.size()) return false;
    // 逐续字节校验并拼入码点。
    for (size_t k = 1; k < n; ++k) {
      // 无符号读取续字节。
      const unsigned char d = static_cast<unsigned char>(s[i + k]);
      // 续字节必须形如 10xxxxxx。
      if ((d & 0xC0) != 0x80) return false;
      // 取低 6 位并入码点。
      cp = (cp << 6) | (d & 0x3F);
    }
    // 拒绝过长编码（overlong）、超过 U+10FFFF 与 UTF-16 代理区码点。
    if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
        (n == 4 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;  // 拒绝过长/代理/越界码点
    // 前进一个完整码点。
    i += n;
  }
  // 全部字节合法。
  return true;
}
```
条件：见卡头前提；本段为纯内存计算，无额外系统前提。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；不产生文件、进程或网络事件。

### 4. JsonParser 类声明、Parse 与词法/编码辅助

本段给出 `JsonParser` 的构造与 `Parse` 入口，以及 `SkipWs`、`Lit`、`AppendUtf8`、`ParseHex4` 四个辅助函数；输入为已通过 UTF-8 校验的配置文本引用，输出顶层 `JsonValue`。空文件、超 1 MiB、尾随内容或顶层非对象均抛 `CliError(3,"E_JSON",...)`。类成员定义延续至下一段，拼合后构成完整类。

```cpp
// SSN解析.cpp 第 4/14 段：JsonParser 类声明、Parse 与词法/编码辅助
// JsonParser：单遍递归下降的 RFC 8259 子集解析器，输入完整配置文本引用，Parse() 返回 JsonValue；
// 限制文本 ≤1 MiB、嵌套深度 ≤64，所有语法违规抛 CliError(3,"E_JSON",...)。
// 类成员定义分两段给出：本段为 Parse 与词法/编码辅助，下段继续字符串、数值与值解析。
class JsonParser {
 public:
  // 构造函数：保存文本引用而不复制；调用期间 s 必须保持有效。
  explicit JsonParser(const std::string& s) : s_(s) {}
  // Parse：校验文件大小、UTF-8/BOM 后解析顶层对象并返回 JsonValue；
  // 空文件、>1 MiB、非法 UTF-8、尾随内容或顶层非对象均抛 CliError(3,"E_JSON",...)。
  JsonValue Parse() {
    // 空文件按 E_JSON 拒绝。
    if (s_.empty()) throw CliError(3, "E_JSON", "empty config file");
    // 1 MiB 上限按 D02 约束。
    if (s_.size() > 1024ULL * 1024ULL) throw CliError(3, "E_JSON", "config exceeds 1 MiB");
    // 先做全量 UTF-8/BOM 校验，避免后续处理非法字节。
    if (!ValidUtf8(s_)) throw CliError(3, "E_JSON", "invalid UTF-8 or BOM in config");
    // 从位置 0 解析一个值，再跳过尾随空白。
    SkipWs(); JsonValue v = ParseValue(0); SkipWs();
    // 值之后只允许空白，其余视为尾随内容。
    if (pos_ != s_.size()) throw CliError(3, "E_JSON", "trailing content after JSON value");
    // 顶层必须是对象，供 MergeConfig 按字段名读取。
    if (v.type != JsonValue::Object) throw CliError(3, "E_JSON", "top-level JSON must be object");
    return v;
  }
 private:
  // s_ 为输入文本引用，pos_ 为当前扫描位置。
  const std::string& s_;
  size_t pos_ = 0;
  // SkipWs：跳过 RFC 8259 允许的四种空白（空格、制表、回车、换行），无返回值。
  void SkipWs() { while (pos_ < s_.size() && (s_[pos_] == ' ' || s_[pos_] == '\t' || s_[pos_] == '\r' || s_[pos_] == '\n')) ++pos_; }
  // Lit：在 pos_ 处尝试匹配字面量 lit；成功则前移并返回 true，否则位置不变返回 false。
  bool Lit(const char* lit) { const size_t n = std::strlen(lit); if (s_.compare(pos_, n, lit) != 0) return false; pos_ += n; return true; }
  // AppendUtf8：把 \uXXXX（含代理对合并后的）码点编码为 UTF-8 追加到 out；输入码点须合法，无失败分支。
  // \uXXXX 含代理对解码为 UTF-8；孤立高/低代理按 E_JSON 拒绝。
  static void AppendUtf8(std::string& out, unsigned int cp) {
    // 按 0x80/0x800/0x10000 分界选择 1/2/3/4 字节模板。
    if (cp < 0x80) out.push_back(static_cast<char>(cp));
    // 2 字节：0xC0 起始位 + 5 位，续字节 0x80 + 6 位。
    else if (cp < 0x800) { out.push_back(static_cast<char>(0xC0 | (cp >> 6))); out.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
    // 3 字节：0xE0 起始位 + 两段 6 位。
    else if (cp < 0x10000) { out.push_back(static_cast<char>(0xE0 | (cp >> 12))); out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F))); out.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
    // 4 字节：0xF0 起始位 + 三段 6 位。
    else { out.push_back(static_cast<char>(0xF0 | (cp >> 18))); out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F))); out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F))); out.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
  }
  // ParseHex4：读取当前位置的 4 位十六进制数字，返回 0..0xFFFF；
  // 不足 4 位或遇非十六进制字符抛 CliError(3,"E_JSON",...)。
  unsigned int ParseHex4() {
    // 剩余不足 4 字符视为 \u 转义截断。
    if (pos_ + 4 > s_.size()) throw CliError(3, "E_JSON", "truncated \\u escape");
    // 从 0 开始逐位拼装。
    unsigned int v = 0;
    // 固定处理 4 个十六进制字符。
    for (int k = 0; k < 4; ++k) {
      // 每轮左移 4 位并读取一位。
      const char c = s_[pos_++]; v <<= 4;
      // 数字 0-9。
      if (c >= '0' && c <= '9') v |= static_cast<unsigned int>(c - '0');
      // 小写 a-f。
      else if (c >= 'a' && c <= 'f') v |= static_cast<unsigned int>(c - 'a' + 10);
      // 大写 A-F。
      else if (c >= 'A' && c <= 'F') v |= static_cast<unsigned int>(c - 'A' + 10);
      // 非法字符直接抛 E_JSON。
      else throw CliError(3, "E_JSON", "invalid \\u escape");
    }
    // 返回 16 位码元。
    return v;
  }
```
条件：见卡头前提；本段另需输入文本已限制在 1 MiB 内且为合法 UTF-8 无 BOM。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；内存解析不产生文件或进程事件。

### 5. JsonParser 字符串、数值与递归值解析

本段续接 `JsonParser` 私有成员，实现 `ParseString`、`ParseNumber` 与递归下降的 `ParseValue`，完成 RFC 8259 子集校验与字符串转义解码。未闭合字符串、非法转义、孤立代理项、重复键与嵌套超过 64 层均由 `Parse` 归 `E_JSON`（退出 3）。

```cpp
// SSN解析.cpp 第 5/14 段：JsonParser 字符串、数值与递归值解析
  // ParseString：解析当前位置的 JSON 字符串，解码转义与 \u 代理对后返回 UTF-8 文本；
  // 未闭合、未转义控制字符、非法转义或孤立/错误代理项抛 CliError(3,"E_JSON",...)。
  std::string ParseString() {
    // 起始必须是双引号。
    if (pos_ >= s_.size() || s_[pos_] != '"') throw CliError(3, "E_JSON", "expected string");
    ++pos_; std::string out;
    // 逐字节扫描到闭合引号或文本耗尽。
    while (pos_ < s_.size()) {
      const unsigned char c = static_cast<unsigned char>(s_[pos_++]);
      // 未转义引号结束字符串。
      if (c == '"') return out;
      // RFC 8259 禁止未转义的 <0x20 控制字符。
      if (c < 0x20) throw CliError(3, "E_JSON", "unescaped control char");
      // 普通字节（含 UTF-8 多字节序列）原样保留。
      if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
      // 反斜杠后缺字符即转义截断。
      if (pos_ >= s_.size()) throw CliError(3, "E_JSON", "truncated escape");
      const char e = s_[pos_++];
      // 按 RFC 8259 分派单字符与 \u 转义。
      switch (e) {
        // 引号、反斜杠与斜杠转义。
        case '"': out.push_back('"'); break; case '\\': out.push_back('\\'); break;
        // 退格与换页转义。
        case '/': out.push_back('/'); break; case 'b': out.push_back('\b'); break;
        // 换行与回车转义。
        case 'f': out.push_back('\f'); break; case 'n': out.push_back('\n'); break;
        // 制表符转义。
        case 'r': out.push_back('\r'); break; case 't': out.push_back('\t'); break;
        // \u 转义：读 4 位十六进制码元，处理代理对并编码为 UTF-8。
        case 'u': {
          // 读取第 1 个 16 位码元。
          unsigned int cp = ParseHex4();
          // 高代理 D800..DBFF 必须紧跟低代理转义 \uDC00..DFFF。
          if (cp >= 0xD800 && cp <= 0xDBFF) {
            // 缺少 \u 前缀视为孤立高代理，按 E_JSON 拒绝。
            if (pos_ + 2 > s_.size() || s_[pos_] != '\\' || s_[pos_ + 1] != 'u') throw CliError(3, "E_JSON", "lone high surrogate");
            // 跳过反斜杠与 u，读取低位码元。
            pos_ += 2; const unsigned int lo = ParseHex4();
            // 低代理须落在 DC00..DFFF。
            if (lo < 0xDC00 || lo > 0xDFFF) throw CliError(3, "E_JSON", "invalid low surrogate");
            // 合并代理对为补充平面码点。
            cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
          // 孤立低代理非法。
          } else if (cp >= 0xDC00 && cp <= 0xDFFF) throw CliError(3, "E_JSON", "lone low surrogate");
          // 把码点编码为 UTF-8 追加。
          AppendUtf8(out, cp); break;
        }
        // 其余转义字符非法。
        default: throw CliError(3, "E_JSON", "invalid escape char");
      }
    }
    // 扫描到文本末尾仍未闭合引号。
    throw CliError(3, "E_JSON", "unterminated string");
  }
  // ParseNumber：按 RFC 8259 校验数字词法并把原文写入 out；禁止前导零，小数点与指数后至少一位数字；
  // 词法违规抛 CliError(3,"E_JSON",...)，数值本身不转换（配置字段期望字符串）。
  void ParseNumber(std::string& out) {  // RFC 8259：禁止前导零，小数点与指数后至少一位数字
    // 记录数字起点用于截取原文。
    const size_t start = pos_;
    // 可选负号。
    if (pos_ < s_.size() && s_[pos_] == '-') ++pos_;
    if (pos_ >= s_.size()) throw CliError(3, "E_JSON", "invalid number");
    // 整数部分为单个 0 时不允许再跟数字（禁止前导零）。
    if (s_[pos_] == '0') ++pos_;
    // 1-9 开头后可跟任意位数字，其他字符不是合法数字起点。
    else if (s_[pos_] >= '1' && s_[pos_] <= '9') { while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_; }
    else throw CliError(3, "E_JSON", "invalid number");
    // 可选小数部分：小数点后必须至少一位数字。
    if (pos_ < s_.size() && s_[pos_] == '.') {
      ++pos_;
      if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') throw CliError(3, "E_JSON", "invalid fraction");
      while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
    }
    // 可选指数部分：e/E 后可带正负号，但必须至少一位数字。
    if (pos_ < s_.size() && (s_[pos_] == 'e' || s_[pos_] == 'E')) {
      ++pos_;
      if (pos_ < s_.size() && (s_[pos_] == '+' || s_[pos_] == '-')) ++pos_;
      if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') throw CliError(3, "E_JSON", "invalid exponent");
      while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
    }
    // 截取合法数字原文写入 out。
    out = s_.substr(start, pos_ - start);
  }
  // ParseValue：递归解析并校验一个 JSON 值，输入 depth 控制嵌套深度，返回 JsonValue；
  // 字符串解码写入 text，数字保留原文，true/false/null 置对应类型；深度 >64 或非法 token 抛 CliError(3,"E_JSON",...)。
  JsonValue ParseValue(int depth) {
    // 嵌套上限 64，防止畸形输入耗尽栈。
    if (depth > 64) throw CliError(3, "E_JSON", "nesting too deep");
    // 值前允许空白；文本结束却仍期待值则拒绝。
    SkipWs();
    if (pos_ >= s_.size()) throw CliError(3, "E_JSON", "unexpected end of JSON");
    // 按首字符分派字符串、对象、数组、字面量与数字。
    JsonValue v; const char c = s_[pos_];
    // 字符串值：解码并标记 String。
    if (c == '"') { v.type = JsonValue::String; v.text = ParseString(); return v; }
    // 对象值：逐键值对解析，拒绝重复键与缺失分隔符。
    if (c == '{') {
      ++pos_; v.type = JsonValue::Object; SkipWs();
      if (pos_ < s_.size() && s_[pos_] == '}') { ++pos_; return v; }
      while (true) {
        // 键必须是字符串，冒号后递归解析值。
        SkipWs(); std::string key = ParseString(); SkipWs();
        // 键值之间必须有冒号。
        if (pos_ >= s_.size() || s_[pos_] != ':') throw CliError(3, "E_JSON", "expected ':'");
        // 递归解析值，深度 +1。
        ++pos_; JsonValue val = ParseValue(depth + 1);
        // 同一对象内重复键按 E_JSON 拒绝。
        if (v.object.find(key) != v.object.end()) throw CliError(3, "E_JSON", "duplicate JSON key");
        // 写入对象表并跳过值后空白。
        v.object.emplace(std::move(key), std::move(val)); SkipWs();
        // 对象未闭合即文本结束则拒绝。
        if (pos_ >= s_.size()) throw CliError(3, "E_JSON", "unterminated object");
        // 右花括号结束对象。
        if (s_[pos_] == '}') { ++pos_; return v; }
        // 成员之间只接受逗号。
        if (s_[pos_] != ',') throw CliError(3, "E_JSON", "expected ',' or '}'");
        // 消费逗号继续读取下一键。
        ++pos_;
      }
    }
    // 数组值：逐元素递归解析，元素类型不限。
    if (c == '[') {
      ++pos_; v.type = JsonValue::Array; SkipWs();
      if (pos_ < s_.size() && s_[pos_] == ']') { ++pos_; return v; }
      while (true) {
        // 递归解析元素并跳过空白。
        v.array.push_back(ParseValue(depth + 1)); SkipWs();
        // 数组未闭合即文本结束则拒绝。
        if (pos_ >= s_.size()) throw CliError(3, "E_JSON", "unterminated array");
        // 右方括号结束数组。
        if (s_[pos_] == ']') { ++pos_; return v; }
        // 元素之间只接受逗号。
        if (s_[pos_] != ',') throw CliError(3, "E_JSON", "expected ',' or ']'");
        ++pos_;
      }
    }
    // true / false / null 字面量匹配后直接返回。
    if (Lit("true")) { v.type = JsonValue::Bool; v.boolean = true; return v; }
    if (Lit("false")) { v.type = JsonValue::Bool; v.boolean = false; return v; }
    if (Lit("null")) { v.type = JsonValue::Null; return v; }
    // 数字词法分支。
    if (c == '-' || (c >= '0' && c <= '9')) { v.type = JsonValue::Number; ParseNumber(v.text); return v; }
    // 其余 token 一律按 E_JSON 拒绝。
    throw CliError(3, "E_JSON", "invalid JSON token");
  }
// JsonParser 类定义结束。
};
```
条件：见卡头前提；本段与上一段按源码顺序拼合后构成完整 `JsonParser` 类定义。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；内存解析不产生文件或进程事件。

### 6. Config 结构与 UTF-8 路径转换、配置文件读取

本段定义 `Config`，实现 `Utf8ToWide` 与 `ReadTextFileUtf8`：只读打开配置文件并分段读入，长度上限 1 MiB。仅「默认路径不存在」返回 `false` 以跳过文件层；路径非 UTF-8/超 260 字符/显式路径不可读归 `E_ARG`(1)，访问被拒归 `E_PERM`(4)，超 1 MiB 归 `E_JSON`(3)。

```cpp
// SSN解析.cpp 第 6/14 段：Config 结构与 UTF-8 路径转换、配置文件读取
// 配置与文件读取：定义运行选项，并以 UTF-8/UTF-16 转换安全读取 ≤1 MiB 配置文件。
// ------------------------------ 配置与文件读取 ------------------------------
// Config：四层配置合并后的运行选项；config_explicit/cli_log_level/cli_function 记录显式来源，
// 决定命令行、CSKF_* 环境变量、JSON 字段与编译期默认宏之间的覆盖优先级。
struct Config {
  std::string config_file = CSKF_CONFIG_DEFAULT;
  bool config_explicit = false;
  std::string log_level = CSKF_LOG_LEVEL_DEFAULT;
  std::string target_function = CSKF_TARGET_FUNCTION_DEFAULT;
  bool cli_log_level = false, cli_function = false, selftest = false, help = false;
};

// Utf8ToWide：输入 UTF-8 字节串，输出 UTF-16 宽路径；先探测长度再转换，
// 非法 UTF-8 抛 CliError(1,"E_ARG",...)，空串返回空宽串。
std::wstring Utf8ToWide(const std::string& s) {
  // 空路径无需调用 Win32 转换。
  if (s.empty()) return L"";
  // MB_ERR_INVALID_CHARS 拒绝非法 UTF-8；传入 nullptr 缓冲取所需 wchar_t 数。
  const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), nullptr, 0);
  // 转换失败按 E_ARG(1) 拒绝，不回退到有损转换。
  if (n <= 0) throw CliError(1, "E_ARG", "path is not valid UTF-8");
  // 按探测长度分配并零初始化宽字符串。
  std::wstring w(static_cast<size_t>(n), L'\0');
  // 第二次调用写入实际 UTF-16 内容。
  MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), &w[0], n);
  return w;
}

// ReadTextFileUtf8：只读打开配置文件并分段读入 out；explicit_path 区分显式路径与默认路径。
// 返回 true 表示读取完成；仅「默认配置文件不存在」返回 false（D02：跳过文件层）。
// 失败分支：路径非 UTF-8/超 260 字符/显式路径不可读抛 E_ARG(1)，访问被拒抛 E_PERM(4)，
// 非权限 I/O 失败抛 E_INTERNAL(2)，超 1 MiB 抛 E_JSON(3)。
// 返回值 false 仅表示「默认配置文件不存在」（D02：跳过文件层）；
// 显式指定路径不存在或不可读退出 1（E_ARG），访问被拒退出 4（E_PERM）。
bool ReadTextFileUtf8(const std::string& path, bool explicit_path, std::string& out) {
  // 先把 UTF-8 路径转为 UTF-16 供 CreateFileW 使用。
  const std::wstring w = Utf8ToWide(path);
  // D02 path 约束：不超过 260 字符。
  if (w.size() > 260) throw CliError(1, "E_ARG", "config path exceeds 260 chars");
  // GENERIC_READ + FILE_SHARE_READ + OPEN_EXISTING：只读打开，不创建文件。
  HANDLE h = CreateFileW(w.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
  // 打开失败按 GetLastError 分类。
  if (h == INVALID_HANDLE_VALUE) {
    // 保存 Win32 错误码供分类。
    const DWORD e = GetLastError();
    // 拒绝访问归 E_PERM(4)。
    if (e == ERROR_ACCESS_DENIED) throw CliError(4, "E_PERM", "config access denied");
    // 显式路径不存在或不可读归 E_ARG(1)。
    if (explicit_path) throw CliError(1, "E_ARG", "explicit config not found or unreadable");
    // 默认路径缺失：返回 false 让上层跳过文件层。
    return false;
  }
  // 清空输出缓冲，使用 8 KiB 栈缓冲循环读取。
  out.clear(); char buf[8192];
  // 循环直到 ReadFile 读满返回 0 字节（EOF）。
  for (;;) {
    // got 接收本次实读字节数。
    DWORD got = 0;
    // 读取失败立即分类并关闭句柄。
    if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
      // 先保存错误码再 CloseHandle，避免句柄关闭后错误码被覆盖。
      const DWORD e = GetLastError(); CloseHandle(h);
      // 拒绝访问归 4/E_PERM，其余归 2/E_INTERNAL。
      throw CliError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                     e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "config read failed");
    }
    // got==0 即 EOF，退出循环。
    if (got == 0) break;
    // 追加本次读取字节到输出。
    out.append(buf, got);
    // 超过 1 MiB + 1 字节提前拒绝，防止内存耗尽；按 E_JSON(3) 处理。
    if (out.size() > 1024ULL * 1024ULL + 1) { CloseHandle(h); throw CliError(3, "E_JSON", "config exceeds 1 MiB"); }
  }
  // 成功读取并关闭句柄。
  CloseHandle(h); return true;
}
```
条件：见卡头前提；本段另需配置文件路径符合 D02 path 约束（UTF-8、≤260 字符），显式指定时必须可读。
检测/噪声：打开并读取本地配置文件属于本机文件访问，可被文件审计或 EDR 文件读取遥测记录；不创建进程、不写磁盘。

### 7. 环境变量、命令行解析与四层配置合并

本段实现 `EnvOrDefault`、`ParseArgs` 与 `MergeConfig`，按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并配置并更新 `log.threshold`。未知参数、缺值、`log_level` 非枚举或 `target_function` 形态非法归 `E_ARG`(1)，JSON 字段类型不符归 `E_VERIFY`(3)。

```cpp
// SSN解析.cpp 第 7/14 段：环境变量、命令行解析与四层配置合并
// EnvOrDefault：读取非空的 CSKF_* 环境变量；输入变量名与回退值，输出环境变量文本或 fallback。
std::string EnvOrDefault(const char* name, const std::string& fallback) {
  // 空串与未设置按同样处理，不覆盖下层配置。
  const char* v = std::getenv(name);
  // 非空则采用环境变量，否则保持回退值。
  return (v && *v) ? std::string(v) : fallback;  // 空串视为未设置
}

// ParseArgs：解析命令行并写入 Config；输入 argc/argv，返回填充后的 Config。
// 识别 --help/-h、--selftest、--config、--log-level、--function；缺值或未知参数抛 CliError(1,"E_ARG",...)。
// 同时读取 CSKF_CONFIG 作为显式配置来源；log_level 枚举与函数名字符集留待 MergeConfig 校验。
Config ParseArgs(int argc, char** argv) {
  // 以编译期默认宏初始化 Config。
  Config cfg;
  // 从第一个用户参数开始扫描。
  for (int i = 1; i < argc; ++i) {
    // 保留参数副本便于比较与错误信息截断。
    const std::string a = argv[i];
    // --help/-h：仅置位，main 打印用法后退出 0。
    if (a == "--help" || a == "-h") cfg.help = true;
    // --selftest：仅置位，main 走只读自检流程。
    else if (a == "--selftest") cfg.selftest = true;
    // 三个带值选项统一检查是否缺值。
    else if (a == "--config" || a == "--log-level" || a == "--function") {
      // 缺值时按 E_ARG(1) 拒绝，错误信息含选项名。
      if (i + 1 >= argc) throw CliError(1, "E_ARG", "option " + a + " requires a value");
      // 前移下标取出选项值。
      const std::string v = argv[++i];
      // --config 设置路径并标记显式来源。
      if (a == "--config") { cfg.config_file = v; cfg.config_explicit = true; }
      // --log-level 暂存并标记命令行来源（最高优先级）。
      else if (a == "--log-level") { cfg.log_level = v; cfg.cli_log_level = true; }
      // --function 暂存并标记命令行来源，后续校验名称形态。
      else { cfg.target_function = v; cfg.cli_function = true; }
    // 其余参数按未知参数拒绝，错误信息截断到 64 字符防日志注入。
    } else throw CliError(1, "E_ARG", "unknown argument: " + a.substr(0, 64));
  }
  // CSKF_CONFIG 作为次高优先级的显式配置入口。
  // --config 优先于 CSKF_CONFIG；两者都未给出时走默认路径。
  // 读取环境变量 CSKF_CONFIG。
  const char* env_cfg = std::getenv("CSKF_CONFIG");
  // 命令行未显式 --config 且环境变量非空时采用之。
  if (env_cfg && *env_cfg && !cfg.config_explicit) {
    // 记录配置路径并标记显式来源。
    cfg.config_file = env_cfg; cfg.config_explicit = true;
  }
  // 两者均未提供时仍经 EnvOrDefault 取编译期默认路径。
  if (!cfg.config_explicit) cfg.config_file = EnvOrDefault("CSKF_CONFIG", CSKF_CONFIG_DEFAULT);
  // 返回合并后的命令行层配置。
  return cfg;
}

// MergeConfig：按 D02「命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏」完成四层合并与校验；
// 输入/输出 cfg 与日志器 log，无返回值；JSON 字段类型不符抛 E_VERIFY(3)，
// log_level 非四枚举或 target_function 形态非法抛 E_ARG(1)；成功更新 log.threshold 并输出 config.loaded。
void MergeConfig(Config& cfg, Logger& log) {
  // 用于接收配置文件文本的缓冲。
  std::string json_text;
  // 读取配置；默认路径不存在时 has_file=false，跳过 JSON 层。
  const bool has_file = ReadTextFileUtf8(cfg.config_file, cfg.config_explicit, json_text);
  // 无配置文件时 root 保持默认 Null 类型。
  JsonValue root;
  // 有文件则解析为顶层 JSON 对象，语法错误在此抛 E_JSON(3)。
  if (has_file) root = JsonParser(json_text).Parse();
  // 定位可选的 log_level 与 target_function 字段，缺字段返回 nullptr。
  const JsonValue* j_level = root.type == JsonValue::Object && root.object.count("log_level") ? &root.object.at("log_level") : nullptr;
  // 同上，定位 target_function 字段。
  const JsonValue* j_func = root.type == JsonValue::Object && root.object.count("target_function") ? &root.object.at("target_function") : nullptr;
  // JSON 字段类型须为字符串，否则 E_VERIFY(3)，不打印字段值。
  if (j_level && j_level->type != JsonValue::String) throw CliError(3, "E_VERIFY", "JSON field log_level must be string");
  // JSON 字段类型须为字符串，否则 E_VERIFY(3)，不打印字段值。
  if (j_func && j_func->type != JsonValue::String) throw CliError(3, "E_VERIFY", "JSON field target_function must be string");
  // 未知字段只记一次计数告警，不打印字段名与值。
  if (root.type == JsonValue::Object && root.object.size() > 2) {
    // 只输出数量，避免泄露配置内容。
    log.Emit("WARN", "config.unknown", 0, "unknown JSON fields ignored (count only)");
  }
  // D02 第 3.2 节优先级：命令行已设则保持，否则环境变量 > JSON > 默认宏。
  // D02 第 3.2 节：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏。
  // log_level 合并：命令行 --log-level 优先。
  if (!cfg.cli_log_level) cfg.log_level = EnvOrDefault("CSKF_LOG_LEVEL", j_level ? j_level->text : CSKF_LOG_LEVEL_DEFAULT);
  // target_function 合并：命令行 --function 优先。
  if (!cfg.cli_function) cfg.target_function = EnvOrDefault("CSKF_TARGET_FUNCTION", j_func ? j_func->text : CSKF_TARGET_FUNCTION_DEFAULT);
  // 把合并后的级别写入日志阈值。
  log.threshold = Logger::LevelOf(cfg.log_level);
  // 非法枚举拒绝，避免日志全量输出或全部静默。
  if (log.threshold < 0) throw CliError(1, "E_ARG", "invalid log_level enum");
  // 目标函数名形态约束：1–64 字符 [A-Za-z0-9_] 且以 Nt/Zw 开头，防日志注入与误匹配。
  // 目标函数名只接受 ntdll 的 Nt*/Zw* 导出名形态；长度与字符集防止日志注入与误匹配。
  // 引用合并后的目标名以减少重复读取。
  const std::string& f = cfg.target_function;
  // 长度与前缀校验：须为 Nt*/Zw* 且长度 3..64。
  if (f.size() < 3 || f.size() > 64 || (f.compare(0, 2, "Nt") != 0 && f.compare(0, 2, "Zw") != 0)) {
    // 非法名称按 E_ARG(1) 拒绝。
    throw CliError(1, "E_ARG", "target_function must be Nt*/Zw* export name (3..64 chars)");
  }
  // 逐字符校验字符集。
  for (char c : f) {
    // 只允许 ASCII 字母、数字与下划线。
    const bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_';
    // 含非法字符按 E_ARG(1) 拒绝。
    if (!ok) throw CliError(1, "E_ARG", "target_function contains invalid character");
  }
  // 输出配置摘要事件，不含配置原文与凭据。
  log.Emit("INFO", "config.loaded", 0,
           "config loaded: log_level=" + cfg.log_level +
               " selftest=" + (cfg.selftest ? "1" : "0") + " target=" + cfg.target_function);
}
```
条件：见卡头前提；本段另需命令行参数或 `CSKF_*` 环境变量、可选 JSON 配置按 D02 优先级提供；`--config`/`CSKF_CONFIG` 显式路径必须存在且可读。
检测/噪声：读取环境变量与配置文件属于本机操作；未知 JSON 字段只记一次 `config.unknown` 计数 WARN，不打印字段名与值，不创建进程。

### 8. PeImage 描述符与 RVA 换算

本段定义内存/磁盘统一的 PE 视图 `PeImage`，实现 `RvaToPtr`：内存映像按 `DllBase + RVA`，磁盘映像按节表换算 `PointerToRawData + (RVA - VirtualAddress)`。输入为 PeImage、RVA 与连续读取长度 `len`，任一越界或落入磁盘未初始化区返回 `nullptr`，不抛异常。

```cpp
// SSN解析.cpp 第 8/14 段：PeImage 描述符与 RVA 换算
// PE 与导出表解析：内存映像按 base+RVA，磁盘映像按节表换算文件偏移。
// ------------------------------ PE 与导出表解析 ------------------------------
// PeImage：统一的 PE 视图描述，同时承载内存映像与磁盘文件副本；
// memory_image 决定 RvaToPtr 的换算方式，nt/sections/exp 为关键结构指针，size 为合法上界。
struct PeImage {
  // data 指向内存映像基址或磁盘文件缓冲。
  const uint8_t* data = nullptr;  // 内存映像基址或磁盘文件缓冲
  // 内存为 SizeOfImage，磁盘为文件大小。
  size_t size = 0;                // 内存：SizeOfImage；磁盘：文件大小
  // true=内存映像（VA=DllBase+RVA），false=磁盘映像（需节表换算）。
  bool memory_image = true;
  // NT 头、节表与导出目录指针，由 ParsePe 填充。
  const IMAGE_NT_HEADERS64* nt = nullptr;
  const IMAGE_SECTION_HEADER* sections = nullptr;
  WORD num_sections = 0;
  DWORD export_rva = 0;
  DWORD export_size = 0;
  const IMAGE_EXPORT_DIRECTORY* exp = nullptr;
};

// RvaToPtr：把 RVA 与连续读取长度 len 换算为可读指针；输入 PeImage/rva/len，
// 成功返回 data+偏移，任一越界或落入磁盘未初始化区返回 nullptr。
// 内存映像直接 base + RVA；磁盘映像按节表换算 RVA -> 文件偏移。
// 内存映像直接 base + RVA；磁盘映像按节表换算 RVA -> 文件偏移。
// len 为需要连续可读的字节数，越过 SizeOfImage 或节 Raw 数据均返回 nullptr。
const uint8_t* RvaToPtr(const PeImage& pe, DWORD rva, size_t len) {
  // RVA 为 0 或 len 为 0 无意义。
  if (len == 0 || rva == 0) return nullptr;
  // 用 64 位加法防止 rva+len 溢出 32 位。
  const uint64_t end = static_cast<uint64_t>(rva) + len;
  // 内存映像：检查 end 不超过 SizeOfImage。
  if (pe.memory_image) {
    // 越过映像上界即拒绝。
    if (end > pe.size) return nullptr;
    // 内存地址 = 基址 + RVA。
    return pe.data + rva;
  }
  // 磁盘映像：遍历节表寻找覆盖 rva 的节。
  for (WORD i = 0; i < pe.num_sections; ++i) {
    // 取当前节头副本。
    const IMAGE_SECTION_HEADER& s = pe.sections[i];
    // 虚拟大小与原始大小取大者作为节跨度上界。
    const uint64_t vsize = s.VirtualSize > s.SizeOfRawData ? s.VirtualSize : s.SizeOfRawData;
    // rva 不在本节虚拟跨度内则继续。
    if (rva < s.VirtualAddress || rva - s.VirtualAddress >= vsize) continue;
    // RVA 相对节起始的偏移。
    const uint64_t delta = static_cast<uint64_t>(rva) - s.VirtualAddress;
    // 磁盘原始字节不足 len（落入 BSS/未初始化区）则拒绝。
    if (delta + len > s.SizeOfRawData) return nullptr;  // 未初始化数据无磁盘字节
    // 文件偏移 = 节 PointerToRawData + 节内偏移。
    const uint64_t off = static_cast<uint64_t>(s.PointerToRawData) + delta;
    // 文件偏移加长度不得超过文件大小。
    if (off + len > pe.size) return nullptr;
    // 返回磁盘缓冲中的对应位置。
    return pe.data + off;
  }
  // 未命中任何节，返回空指针。
  return nullptr;
}
```
条件：见卡头前提；本段为纯内存地址换算，无额外系统前提。
检测/噪声：无独立行为，随主流程（PE 与导出表解析、磁盘桩核对）触发；不产生独立系统事件。

### 9. PE 头校验与导出名读取

本段实现 `ParsePe` 与 `ReadAsciiName`：校验 DOS/NT 签名、AMD64 PE32+、节表与导出目录并填充 `PeImage`，再读取 1..256 字节可打印 ASCII 导出名。任何结构性不符抛 `CliError(3,"E_VERIFY",...)`；非法导出名返回空串由 `ParseExports` 跳过。

```cpp
// SSN解析.cpp 第 9/14 段：PE 头校验与导出名读取
// ParsePe：校验 DOS/NT 头、AMD64 PE32+ 结构、SizeOfImage、节表与导出目录，并填充 PeImage；
// 输入 data/bound/memory_image，输出 pe；任何结构非法抛 CliError(3,"E_VERIFY",...)。
void ParsePe(const uint8_t* data, size_t bound, bool memory_image, PeImage& pe) {
  // 缓冲过小或空指针无法容纳 DOS 头。
  if (!data || bound < sizeof(IMAGE_DOS_HEADER)) throw CliError(3, "E_VERIFY", "PE buffer too small");
  // DOS 头起始即 IMAGE_DOS_HEADER。
  const IMAGE_DOS_HEADER* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(data);
  // MZ 签名校验。
  if (dos->e_magic != IMAGE_DOS_SIGNATURE) throw CliError(3, "E_VERIFY", "invalid DOS magic");
  // e_lfanew 须为正且 NT 头完整落在 bound 内，64 位运算防溢出。
  if (dos->e_lfanew <= 0 || static_cast<uint64_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64) > bound) {
    throw CliError(3, "E_VERIFY", "invalid e_lfanew");
  }
  // NT 头位于 data + e_lfanew。
  const IMAGE_NT_HEADERS64* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(data + dos->e_lfanew);
  // PE\0\0 签名校验。
  if (nt->Signature != IMAGE_NT_SIGNATURE) throw CliError(3, "E_VERIFY", "invalid NT signature");
  // 仅接受 AMD64 机器类型。
  if (nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) throw CliError(3, "E_VERIFY", "not an x64 PE image");
  // 仅接受 PE32+ 可选头魔数 0x20B。
  if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) throw CliError(3, "E_VERIFY", "not PE32+");
  // 保存已校验的基址、映像类型与 NT 头指针。
  pe.data = data; pe.memory_image = memory_image; pe.nt = nt;
  // 内存映像合法 RVA 上界取 SizeOfImage；磁盘映像保持文件大小。
  // 内存映像合法 RVA 上界取 SizeOfImage；磁盘映像保持文件大小。
  // 内存映像分支。
  if (memory_image) {
    // 读取 SizeOfImage。
    const DWORD img = nt->OptionalHeader.SizeOfImage;
    // 拒绝 0 或超过 1 GiB 的异常值。
    if (img == 0 || img > 0x40000000U) throw CliError(3, "E_VERIFY", "invalid SizeOfImage");
    // 内存 RVA 上界为 SizeOfImage。
    pe.size = img;
  // 磁盘映像上界即文件长度 bound。
  } else pe.size = bound;
  // 节表紧随 NT 头（DOS stub + NT 头长度）。
  const uint64_t sec_off = dos->e_lfanew + sizeof(IMAGE_NT_HEADERS64);
  // 读取 COFF 节数量。
  pe.num_sections = nt->FileHeader.NumberOfSections;
  // 节表整体须落在 pe.size 内。
  if (sec_off + static_cast<uint64_t>(pe.num_sections) * sizeof(IMAGE_SECTION_HEADER) > pe.size) {
    // 越界拒绝。
    throw CliError(3, "E_VERIFY", "section table out of bounds");
  }
  // 保存节表起始指针。
  pe.sections = reinterpret_cast<const IMAGE_SECTION_HEADER*>(data + sec_off);
  // 数据目录数量须覆盖导出目录项。
  if (nt->OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_EXPORT) {
    // 无导出数据目录拒绝。
    throw CliError(3, "E_VERIFY", "no export data directory");
  }
  // 取导出数据目录项（RVA 与大小）。
  const IMAGE_DATA_DIRECTORY& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
  // 导出目录非空且至少容纳 IMAGE_EXPORT_DIRECTORY。
  if (dir.VirtualAddress == 0 || dir.Size < sizeof(IMAGE_EXPORT_DIRECTORY)) {
    // 空导出目录拒绝。
    throw CliError(3, "E_VERIFY", "empty export directory");
  }
  // 记录导出目录 RVA 与大小，供转发导出判定。
  pe.export_rva = dir.VirtualAddress; pe.export_size = dir.Size;
  // 通过 RvaToPtr 换算导出目录指针（兼容内存与磁盘）。
  pe.exp = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(RvaToPtr(pe, pe.export_rva, sizeof(IMAGE_EXPORT_DIRECTORY)));
  // 导出目录越界拒绝。
  if (!pe.exp) throw CliError(3, "E_VERIFY", "export directory RVA invalid");
  // 导出数量上限防止畸形 PE 触发超长循环。
  // 导出数量上限防止畸形 PE 触发超长循环。
  // NumberOfFunctions 须在 1..65536 且 NumberOfNames 不超过它。
  if (pe.exp->NumberOfFunctions == 0 || pe.exp->NumberOfFunctions > 65536 ||
      pe.exp->NumberOfNames > pe.exp->NumberOfFunctions) {
    throw CliError(3, "E_VERIFY", "implausible export counts");
  }
  // 缓存导出计数，简化后续表长计算。
  const DWORD nf = pe.exp->NumberOfFunctions, nn = pe.exp->NumberOfNames;
  // 三张导出表须连续可读：函数地址表、名称表与名称序号表。
  if (!RvaToPtr(pe, pe.exp->AddressOfFunctions, static_cast<size_t>(nf) * 4) ||
      // 名称 RVA 表长度 NumberOfNames * 4。
      !RvaToPtr(pe, pe.exp->AddressOfNames, static_cast<size_t>(nn) * 4) ||
      // 名称下标表长度 NumberOfNames * 2。
      !RvaToPtr(pe, pe.exp->AddressOfNameOrdinals, static_cast<size_t>(nn) * 2)) {
    // 任一表越界即判 PE 非法。
    throw CliError(3, "E_VERIFY", "export lookup tables out of bounds");
  }
}

// ReadAsciiName：读取导出名并限制为 1..256 字节可打印 ASCII；输入 pe 与 name_rva，
// 返回名称字符串；越界、空名、未 NUL 终止或含非 ASCII 可打印字符时返回空串，由 ParseExports 跳过。
// PE 导出名限定可打印 ASCII，最大 256 字符；磁盘映像受节尾而非文件大小约束。
std::string ReadAsciiName(const PeImage& pe, DWORD name_rva) {
  // 先确认起始字节可读。
  const uint8_t* p = RvaToPtr(pe, name_rva, 1);
  // 不可读返回空名。
  if (!p) return "";
  // 可用字节数受映像上界约束。
  size_t avail = pe.size - static_cast<size_t>(p - pe.data);
  // 名称最长 256 字节。
  if (avail > 256) avail = 256;
  // 扫描到终止符或可用末尾。
  size_t n = 0;
  // 仅接受 0x20..0x7E 可打印 ASCII。
  while (n < avail && p[n] != 0) { if (p[n] < 0x20 || p[n] > 0x7E) return ""; ++n; }
  // 空名或未 NUL 终止视为非法名称。
  if (n == 0 || n == avail) return "";  // 空名或未终止
  // 构造并返回导出名。
  return std::string(reinterpret_cast<const char*>(p), n);
}
```
条件：见卡头前提；本段为纯只读内存解析，不执行 PE 代码，也不修改输入缓冲。
检测/噪声：无独立行为，随主流程（内存与磁盘 ntdll 解析）触发；仅读取本地映像字节，不产生系统遥测事件。

### 10. 导出表、排序基线与桩模式常量

本段定义 `ExportEntry`/`ExportTable`，实现 `ParseExports` 与 `StubBaseline::Build`，并声明 8 字节桩操作码与 `0x20` 等距、±500 步常量。导出查找先精确匹配名称再取 `AddressOfNameOrdinals[i]` 作为函数表下标，跳过空槽与转发导出；排序基线按 RVA 排序去重，仅作交叉核对。

```cpp
// SSN解析.cpp 第 10/14 段：导出表、排序基线与桩模式常量
// ExportEntry：单条按名称导出的记录；ordinal_index 是 AddressOfNameOrdinals[i] 数组下标（非 Ordinal），
// func_rva 为 AddressOfFunctions[ordinal_index] 的函数 RVA。
struct ExportEntry {
  std::string name;
  // ordinal_index 为函数表数组下标，不是导出序号（Ordinal）。
  WORD ordinal_index = 0;  // AddressOfNameOrdinals[i]，非导出 Ordinal
  // func_rva 为 AddressOfFunctions[ordinal_index] 取值。
  DWORD func_rva = 0;      // AddressOfFunctions[ordinal_index]
};
// ExportTable：按名称索引与反向核对表；rva_to_name 供邻居桩是否为导出函数判定，
// 同址 Nt*/Zw* 别名优先保留 Nt* 名称。
struct ExportTable {
  std::vector<ExportEntry> by_name;
  // 邻居桩是否为导出函数的核对表。
  std::map<DWORD, std::string> rva_to_name;  // 邻居桩是否为导出函数的核对表
  // 精确名称查找表。
  std::map<std::string, DWORD> name_to_rva;  // 精确名称查找
};

// ParseExports：从已通过 ParsePe 校验的 PeImage 构造 ExportTable；输入 pe，返回按名称的导出表。
// 跳过非法名称、越界下标、空槽（func_rva==0）与落在导出目录内的转发导出；不抛异常。
ExportTable ParseExports(const PeImage& pe) {
  // 取导出目录引用。
  const IMAGE_EXPORT_DIRECTORY& e = *pe.exp;
  // 三张导出表指针（ParsePe 已校验范围）。
  const DWORD* funcs = reinterpret_cast<const DWORD*>(RvaToPtr(pe, e.AddressOfFunctions, static_cast<size_t>(e.NumberOfFunctions) * 4));
  // 名称 RVA 表。
  const DWORD* names = reinterpret_cast<const DWORD*>(RvaToPtr(pe, e.AddressOfNames, static_cast<size_t>(e.NumberOfNames) * 4));
  // 名称到下标表。
  const WORD* ords = reinterpret_cast<const WORD*>(RvaToPtr(pe, e.AddressOfNameOrdinals, static_cast<size_t>(e.NumberOfNames) * 2));
  // 构造结果容器。
  ExportTable tab;
  // 逐名称项处理。
  for (DWORD i = 0; i < e.NumberOfNames; ++i) {
    // 读取并校验 ASCII 导出名。
    const std::string name = ReadAsciiName(pe, names[i]);
    // 取 AddressOfNameOrdinals[i] 作为函数表下标。
    const WORD ord = ords[i];
    // 名称非法或下标越界则跳过。
    if (name.empty() || ord >= e.NumberOfFunctions) continue;
    // 从 AddressOfFunctions[ord] 取函数 RVA。
    const DWORD rva = funcs[ord];
    // 0 为空槽；落在导出目录内的 RVA 是转发字符串（Forwarder），不是 syscall 桩。
    // 0 为空槽；落在导出目录内的 RVA 是转发字符串（Forwarder），不是 syscall 桩。
    // 跳过空槽与转发导出。
    if (rva == 0 || (rva >= pe.export_rva && rva < pe.export_rva + pe.export_size)) continue;
    // 记录有效导出。
    tab.by_name.push_back({name, ord, rva});
    // 写入精确名称查找表。
    tab.name_to_rva.emplace(name, rva);
    // Nt*/Zw* 别名共享 RVA；优先保留 Nt* 名称，不影响地址集合。
    // Nt*/Zw* 别名共享 RVA；优先保留 Nt* 名称，不影响地址集合。
    // 查询该 RVA 是否已有名称。
    auto it = tab.rva_to_name.find(rva);
    // 首次出现或旧名为 Zw* 且新名为 Nt* 时替换。
    if (it == tab.rva_to_name.end() ||
        // 完成别名优先选择。
        (it->second.compare(0, 2, "Zw") == 0 && name.compare(0, 2, "Nt") == 0)) tab.rva_to_name[rva] = name;
  }
  // 返回填充后的导出表。
  return tab;
}

// StubBaseline：按地址排序的 SSN 基线（SysWhispers2/3 思路）；rvas 为排序去重后的候选 RVA，
// rva_to_index 映射 RVA→下标，仅作交叉核对而不替代桩字节读取。
// 按地址排序的 SSN 基线（SysWhispers2/3 思路）：仅收集 Zw* 或 Nt* 且去重，
// 过滤 Ntdll* 与 NtGetTickCount 等非服务导出。下标作为交叉核对值，不作唯一依据。
// 候选 RVA 列表与排序下标映射。
struct StubBaseline {
  // 按地址排序的候选 RVA。
  std::vector<DWORD> rvas;
  // RVA 到排序下标的映射。
  std::map<DWORD, size_t> rva_to_index;
  // IsCandidate：判断导出名是否为可能的 syscall 桩候选；
  // 接受 Zw* 与 Nt*，但排除 Ntdll* 与 NtGetTickCount 等非服务导出。
  static bool IsCandidate(const std::string& n) {
    // Zw* 前缀直接接受。
    if (n.compare(0, 2, "Zw") == 0) return true;
    // 非 Nt* 或 Ntdll* 前缀拒绝。
    if (n.compare(0, 2, "Nt") != 0 || n.compare(0, 5, "Ntdll") == 0) return false;
    // 排除已知非系统调用导出 NtGetTickCount。
    return n != "NtGetTickCount";
  }
  // Build：从 ExportTable 构造排序基线；输入 tab，原地填充 rvas 与 rva_to_index，无返回值。
  void Build(const ExportTable& tab) {
    // 收集候选名称对应的 RVA（Nt*/Zw* 同址别名先保留两份）。
    for (const auto& kv : tab.name_to_rva) if (IsCandidate(kv.first)) rvas.push_back(kv.second);
    // 按 RVA 升序排序。
    std::sort(rvas.begin(), rvas.end());
    // 去重 Nt*/Zw* 同址导出。
    rvas.erase(std::unique(rvas.begin(), rvas.end()), rvas.end());  // Nt*/Zw* 同址去重
    // 为每个 RVA 记录排序下标。
    for (size_t i = 0; i < rvas.size(); ++i) rva_to_index.emplace(rvas[i], i);
  }
};

// 字节模式与推算常量：入口 8 字节 4C 8B D1 | B8 <low> <high> 00 00；
// 4C 8B D1 = mov r10, rcx（syscall 会破坏 rcx，参数 1 须转存 r10），B8 = mov eax, imm32（KiServiceTable 下标）。
// 高 2 字节固定 00 00，低 2 字节为 SSN；高 2 字节非零或 SSN=0 均判失配。
// ------------------------------ 字节模式与推算 ------------------------------
// 入口 8 字节：4C 8B D1 | B8 <low> <high> 00 00
//   4C 8B D1     mov r10, rcx  （syscall 会破坏 rcx，参数 1 必须转存 r10）
//   B8           mov eax, imm32（eax 为内核 KiServiceTable 下标）
//   高 2 字节固定 00 00，低 2 字节为 SSN；高 2 字节非零或 SSN=0 均判失配。
// kStubOpcode：未挂钩桩前 4 字节操作码。
constexpr uint8_t kStubOpcode[4] = {0x4C, 0x8B, 0xD1, 0xB8};
// kStubStep：Win10/11 x64 桩等距 32 字节（0x20）。
constexpr DWORD kStubStep = 0x20;       // Win10/11 x64 桩等距 32 字节
// kMaxNeighbors：与 Halo's Gate / Tartarus Gate 一致的 ±500 步扫描上限。
constexpr int kMaxNeighbors = 500;      // 与 Halo's Gate / Tartarus Gate 上限一致
```
条件：见卡头前提；本段另需输入 `PeImage` 已通过 `ParsePe` 校验，`ntdll` 未被完全 hook 且保留 0x20 等距桩。
检测/噪声：无独立行为，随主流程（导出表解析与 SSN 解析）触发；遍历导出名表属异常模式计算的一部分，见「对应检测观测」。

### 11. 桩模式匹配、十六进制格式化与可执行节定位

本段实现 `MatchStubPattern`（校验 `4C 8B D1 B8 <SSN> 00 00` 并提取 1..0xFFFF 的 SSN）、`HexBytes` 与 `FindExecSection`，并定义 `ResolveResult`。高 2 字节非零、SSN=0 或候选不在可执行节内均判失配或失败。

```cpp
// SSN解析.cpp 第 11/14 段：桩模式匹配、十六进制格式化与可执行节定位
// MatchStubPattern：校验 8 字节入口是否符合未挂钩桩模式并提取 SSN；
// 输入 p（至少 8 字节可读）与输出 ssn；匹配返回 true 并写入 1..0xFFFF，否则返回 false 且不改 ssn。
bool MatchStubPattern(const uint8_t* p, DWORD& ssn) {
  // 前 4 字节须为 mov r10, rcx; mov eax, imm32 的操作码。
  if (std::memcmp(p, kStubOpcode, 4) != 0) return false;
  // 立即数高 2 字节必须为 00 00。
  if (p[6] != 0x00 || p[7] != 0x00) return false;
  // 低 2 字节按小端拼出 16 位 SSN。
  const DWORD v = static_cast<DWORD>(p[4]) | (static_cast<DWORD>(p[5]) << 8);
  // 不把 0 当作有效 SSN，也拒绝超出 0xFFFF。
  if (v == 0 || v > 0xFFFF) return false;
  // 写入提取结果。
  ssn = v;
  return true;
}

// HexBytes：把 n 字节转换为大写十六进制文本供日志留痕；输入 p/n，输出十六进制字符串，无失败分支。
std::string HexBytes(const uint8_t* p, size_t n) {
  // 使用大写查表并预留 2n 字符容量。
  static const char* kHex = "0123456789ABCDEF"; std::string s; s.reserve(n * 2);
  // 每字节拆成高/低 4 位各映射一个十六进制字符。
  for (size_t i = 0; i < n; ++i) { s.push_back(kHex[p[i] >> 4]); s.push_back(kHex[p[i] & 0x0F]); }
  return s;
}

// FindExecSection：定位 rva 所在可执行节并输出 [sec_start, sec_end) 范围；
// 输入 pe/rva 与输出 sec_start/sec_end；找到返回 true，否则 false，邻居候选须留在该节内以防越界读。
// 目标 RVA 所在可执行节范围；邻居候选必须留在同一节内，修复上游越界读问题。
bool FindExecSection(const PeImage& pe, DWORD rva, DWORD& sec_start, DWORD& sec_end) {
  // 遍历全部节头。
  for (WORD i = 0; i < pe.num_sections; ++i) {
    // 跳过不可执行节。
    const IMAGE_SECTION_HEADER& s = pe.sections[i];
    // 读取当前节头。
    if ((s.Characteristics & IMAGE_SCN_MEM_EXECUTE) == 0) continue;
    // 节跨度取 VirtualSize 与 SizeOfRawData 的大者。
    const uint64_t len = s.VirtualSize > s.SizeOfRawData ? s.VirtualSize : s.SizeOfRawData;
    // 节起始 RVA。
    const uint64_t start = s.VirtualAddress;
    // 判断 rva 是否落在本节范围内。
    if (rva >= start && rva - start < len) {
      // 输出节起止并成功返回。
      sec_start = s.VirtualAddress; sec_end = static_cast<DWORD>(start + len); return true;
    }
  }
  // 不属于任何可执行节。
  return false;
}

// ResolveResult：单次 SSN 解析的结果结构，含目标 RVA、SSN、解析路径（hellsgate/halosgate）、
// 是否检测到 hook、入口前 8 字节十六进制，以及 Halo's Gate 邻居 RVA/SSN/步数/方向。
struct ResolveResult {
  // 目标 RVA 与最终解析出的 SSN。
  DWORD target_rva = 0, ssn = 0;
  // 解析路径与 hook 标记。
  std::string method;        // "hellsgate" 或 "halosgate"
  bool hooked = false;
  // 仅 Halo's Gate 填写的邻居信息。
  std::string first8_hex;
  DWORD neighbor_rva = 0;    // 仅 Halo's Gate 填写
  DWORD neighbor_ssn = 0;
  int neighbor_idx = 0;
  // neighbor_dir：+1 高地址（SSN 更大），-1 低地址（SSN 更小）。
  int neighbor_dir = 0;      // +1 高地址（SSN 更大），-1 低地址（SSN 更小）
};
```
条件：见卡头前提；本段另需传入指针至少连续可读 8 字节。
检测/噪声：无独立行为，随主流程（ResolveSsn）触发；按 `4C 8B D1 B8` 模式扫描是 Halo's Gate 的行为特征，见「对应检测观测」。

### 12. ResolveSsn：Hell's Gate、Halo's Gate 与排序基线核对

本段实现 `ResolveSsn`：先按入口 8 字节直接提取 SSN（hellsgate），失配时向 ±`0x20` 步长、最多 500 步的相邻导出桩推算（halosgate），并用可执行节范围、导出地址集合与排序下标差三项约束筛选候选，最后与排序基线交叉核对。目标导出不存在、无干净等距邻居、推算越界或与基线冲突均抛 `CliError(3,"E_VERIFY",...)`，不把 0 当作有效 SSN。

```cpp
// SSN解析.cpp 第 12/14 段：ResolveSsn：Hell's Gate、Halo's Gate 与排序基线核对
// ResolveSsn：纯只读 SSN 解析，输入内存 PeImage、ExportTable、StubBaseline、目标导出名与 Logger；
// 先按 Hell's Gate 匹配入口 8 字节，失配则按 Halo's Gate 向 ±0x20 等距邻居推算，再与排序基线核对；
// 返回 ResolveResult。目标导出不存在、入口字节越界、目标不在可执行节、±500 步内无干净等距邻居或
// 与排序基线冲突均抛 CliError(3,"E_VERIFY",...)。
// 纯只读解析：Hell's Gate 入口匹配 -> Halo's Gate 邻居推算 -> 排序基线交叉核对。
ResolveResult ResolveSsn(const PeImage& mem, const ExportTable& tab,
                         const StubBaseline& base, const std::string& target, Logger& log) {
  // 准备结果结构。
  ResolveResult r;
  // 在按名称的导出表中精确查找目标。
  auto it = tab.name_to_rva.find(target);
  // 目标不存在不静默返回 SSN=0，按 E_VERIFY(3) 拒绝。
  if (it == tab.name_to_rva.end()) throw CliError(3, "E_VERIFY", "target export not found in ntdll: " + target);
  // 记录目标导出 RVA。
  r.target_rva = it->second;
  // 取入口 8 字节只读指针。
  const uint8_t* entry = RvaToPtr(mem, r.target_rva, 8);
  // 入口越界按 E_VERIFY(3) 拒绝。
  if (!entry) throw CliError(3, "E_VERIFY", "target export bytes out of image bounds");
  // 保存入口前 8 字节十六进制供检测侧留痕。
  r.first8_hex = HexBytes(entry, 8);
  // 格式化 RVA 用于日志。
  char rva_hex[16]; std::snprintf(rva_hex, sizeof(rva_hex), "%X", static_cast<unsigned int>(r.target_rva));
  // 记录目标名称与 RVA 的查找事件。
  log.Emit("INFO", "export.lookup", 0, "target=" + target + " rva=0x" + rva_hex);
  // 预取目标在排序基线中的下标，供邻居步数与最终结果交叉核对。
  const auto base_it = base.rva_to_index.find(r.target_rva);

  // Hell's Gate：入口 8 字节匹配即直接得到 SSN。
  if (MatchStubPattern(entry, r.ssn)) {
    // 命中说明入口未改写，无需扫描邻居。
    // Hell's Gate 命中：入口 8 字节即包含完整 SSN，无需邻居扫描。
    // 设置解析路径与未 hook 标记。
    r.method = "hellsgate"; r.hooked = false;
    // 记录模式匹配事件与读取字节数 8。
    log.Emit("INFO", "pattern.match", 0, "unhooked stub matched: " + r.first8_hex + " ssn=" + std::to_string(r.ssn), "", 8);
  // 入口失配（E9/FF 25 跳板或 +3 处被下钩）：转 Halo's Gate。
  } else {
    // 不把前 32 字节宽松扫描当作成功，避免误配相邻桩。
    // 入口失配（E9/FF 25 跳板，或 +3 处被下钩）：转 Halo's Gate 邻居推算。
    // 标记目标桩被改写。
    r.hooked = true;
    // WARN 事件保留入口前 8 字节与 E_VERIFY 原因。
    log.Emit("WARN", "pattern.mismatch", 0, "entry pattern mismatch (hooked or layout changed): " + r.first8_hex,
             // 记录错误短码与读取字节数。
             "E_VERIFY: stub opcode not matched", 8);
    // 查找目标 RVA 所在可执行节范围。
    DWORD sec_start = 0, sec_end = 0;
    // 不在可执行节则按 E_VERIFY(3) 放弃。
    if (!FindExecSection(mem, r.target_rva, sec_start, sec_end)) throw CliError(3, "E_VERIFY", "target RVA not in executable section");
    // found 标记是否已找到可接受的邻居。
    bool found = false;
    // 先高地址后低地址（TartarusGate 的 DOWN=+32 优先）；每步同时检查两侧。
    // 先高地址后低地址（TartarusGate 的 DOWN=+32 优先）；每步同时查两侧。
    // 步数 idx=1..500，找到即停。
    for (int idx = 1; idx <= kMaxNeighbors && !found; ++idx) {
      // 按 0x20 等距计算本步偏移，64 位避免溢出。
      const uint64_t offset = static_cast<uint64_t>(idx) * kStubStep;
      // 生成高地址与低地址两个候选 RVA。
      const DWORD cands[2] = {
          // dir=+1：高地址邻居，SSN 更大。
          static_cast<DWORD>(r.target_rva + offset),                 // dir=+1
          // dir=-1：低地址邻居，offset 大于目标 RVA 时记为 0 表示无效。
          offset <= r.target_rva ? static_cast<DWORD>(r.target_rva - offset) : 0u  // dir=-1
      };
      // 方向数组与候选一一对应。
      const int dirs[2] = {+1, -1};
      // 依次检验两个方向。
      for (int k = 0; k < 2 && !found; ++k) {
        // 取出当前候选与方向。
        const DWORD cand = cands[k]; const int dir = dirs[k];
        // 候选须非零且落在目标所在可执行节内，并保证 +8 不越出节尾。
        if (cand == 0 || cand < sec_start || static_cast<uint64_t>(cand) + 8 > sec_end) continue;  // 节边界检查
        // 候选必须是导出表地址集合中的桩。
        if (tab.rva_to_name.find(cand) == tab.rva_to_name.end()) continue;  // 非导出桩
        // 读取邻居入口 8 字节并尝试提取其 SSN。
        const uint8_t* cp = RvaToPtr(mem, cand, 8); DWORD neighbor_ssn = 0;
        // 邻居也被 hook 或模式失配则跳过。
        if (!cp || !MatchStubPattern(cp, neighbor_ssn)) continue;  // 邻居也被 hook
        // 用有符号 64 位加减，避免上游 (high << 8) | low - idx 的借位与优先级问题。
        // 用有符号 64 位加减，避免上游 (high << 8) | low - idx 的借位与优先级问题。
        // 高地址加 idx，低地址减 idx。
        const int64_t inferred = static_cast<int64_t>(neighbor_ssn) + static_cast<int64_t>(dir) * idx;
        // 推算结果须在 1..0xFFFF，0 不作有效 SSN。
        if (inferred <= 0 || inferred > 0xFFFF) continue;
        // 若排序基线同时覆盖目标与邻居，要求下标差等于 ±idx，排除非等距间距。
        // 若排序基线同时覆盖目标与邻居，要求下标差等于 ±idx，排除非等距间距。
        // 目标在基线中才做步数核对。
        if (base_it != base.rva_to_index.end()) {
          // 查找邻居在基线中的下标。
          auto nb_it = base.rva_to_index.find(cand);
          // 邻居也在基线中才核对。
          if (nb_it != base.rva_to_index.end()) {
            // 计算两者排序下标差。
            const int64_t diff = static_cast<int64_t>(nb_it->second) - static_cast<int64_t>(base_it->second);
            // 下标差与 ±idx 不符则放弃该候选。
            if (diff != static_cast<int64_t>(dir) * idx) continue;
          }
        }
        // 通过全部约束：记录 halosgate 路径与推算 SSN。
        r.method = "halosgate"; r.ssn = static_cast<DWORD>(inferred);
        // 记录邻居 RVA 与邻居原始 SSN。
        r.neighbor_rva = cand; r.neighbor_ssn = neighbor_ssn;
        // 记录步数、方向并结束扫描。
        r.neighbor_idx = idx; r.neighbor_dir = dir; found = true;
        // 输出邻居推算事件，含 idx、方向与双方 SSN。
        log.Emit("INFO", "halo.neighbor", 0,
                 // 拼装方向与步数。
                 "inferred SSN from neighbor idx=" + std::to_string(idx) +
                     // +1 表示高地址邻居。
                     " dir=" + (dir > 0 ? "+1" : "-1") +
                     // 邻居 SSN 与推算结果。
                     " neighbor_ssn=" + std::to_string(neighbor_ssn) +
                     " ssn=" + std::to_string(r.ssn));
      }
    }
    // 放弃条件：±500 步内无干净导出邻居、间距不等距或推算越界。
    // 放弃条件：±500 步内无干净导出邻居、间距不等距或推算越界。
    // 不静默返回 0，按 E_VERIFY(3) 退出。
    if (!found) throw CliError(3, "E_VERIFY",
                               "halosgate failed: no clean evenly-spaced export neighbor within 500 steps");
  }

  // 排序基线交叉核对：SysWhispers2/3 按 Zw*/Nt* 地址排序取下标，须与桩 SSN 一致。
  // 排序基线交叉核对：SysWhispers2/3 按 Zw* 地址排序取下标，须与桩 SSN 一致。
  // 目标在基线中且下标与桩 SSN 不等即冲突。
  if (base_it != base.rva_to_index.end() && base_it->second != r.ssn) {
    // WARN 事件记录双方数值。
    log.Emit("WARN", "ssn.crosscheck", 3,
             "SSN disagrees with sorted-export baseline: stub=" + std::to_string(r.ssn) +
                 " sorted=" + std::to_string(base_it->second));
    // 冲突按 E_VERIFY(3) 拒绝，避免用错 SSN 命中其他服务。
    throw CliError(3, "E_VERIFY", "SSN conflicts with sorted-export baseline");
  }
  // 一致或基线不可用时记录核对结果。
  log.Emit("INFO", "ssn.crosscheck", 0,
           // 基线可用时输出下标，否则标注 unavailable。
           "baseline index=" + (base_it != base.rva_to_index.end()
                                    ? std::to_string(base_it->second) : "unavailable") +
               " stub ssn=" + std::to_string(r.ssn));
  // 返回完整解析结果。
  return r;
}
```
条件：见卡头前提；本段另需目标导出存在且目标桩所在可执行节可读，至少有 1 个未挂钩的等距导出邻居（入口干净时不需要邻居）。
检测/噪声：读取 `ntdll` 代码页并按 ±0x20 步长扫描相邻桩属异常模式计算；产生 `export.lookup`、`pattern.match`/`pattern.mismatch`、`halo.neighbor`、`ssn.crosscheck` 事件，与直接 syscall 检测合并判读，详见「对应检测观测」。

### 13. 磁盘副本比对与用法输出

本段实现 `CompareDiskStub` 与 `PrintUsage`：前者只读打开 `System32\ntdll.dll`，按节表换算目标 RVA 并比对前 8 字节，失败仅记 WARN 并跳过附加核验；若磁盘原始桩与内存推算 SSN 不一致则抛 `CliError(3,"E_VERIFY",...)`。后者仅打印用法。

```cpp
// SSN解析.cpp 第 13/14 段：磁盘副本比对与用法输出
// CompareDiskStub：只读打开磁盘 System32\ntdll.dll，按节表换算目标 RVA 并比对前 8 字节；
// 输入 disk_path、内存解析结果 r 与 Logger，无返回值。磁盘打开/大小/读取/换算失败仅记 WARN 并返回，
// 因为磁盘对比是附加核验；若磁盘原始桩匹配成功且与内存推算 SSN 不一致则抛 CliError(3,"E_VERIFY",...)。
// 只读打开 System32\ntdll.dll，按节表换算 RVA 并核对目标/邻居桩字节。
// 磁盘读取失败仅记 WARN（附加核验），不影响内存解析结论。
void CompareDiskStub(const std::wstring& path, const ResolveResult& r, Logger& log) {
  // 只读共享打开磁盘副本，不写文件。
  HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
  // 打不开时记 disk.read WARN 并跳过附加核验。
  if (h == INVALID_HANDLE_VALUE) {
    // WARN 仅提示，不改变内存解析结论。
    log.Emit("WARN", "disk.read", 0, "cannot open on-disk ntdll.dll; skipped", "E_PERM: disk ntdll open denied");
    return;
  }
  // 查询文件大小并以 64 MiB 为上限防护。
  LARGE_INTEGER sz{};
  // 大小非法或超限时记 WARN 并关闭句柄返回。
  if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || sz.QuadPart > 64LL * 1024 * 1024) {
    // 先 CloseHandle 再记日志。
    CloseHandle(h); log.Emit("WARN", "disk.read", 0, "on-disk ntdll.dll size invalid; skipped"); return;
  }
  // 按文件大小分配缓冲，准备一次读完。
  std::vector<uint8_t> buf(static_cast<size_t>(sz.QuadPart)); DWORD got = 0;
  // ReadFile 须成功且读满文件大小。
  const bool ok = ReadFile(h, buf.data(), static_cast<DWORD>(buf.size()), &got, nullptr) && got == buf.size();
  // 无论成功失败先关闭句柄。
  CloseHandle(h);
  // 读取不完整只记 WARN 并返回。
  if (!ok) { log.Emit("WARN", "disk.read", 0, "on-disk ntdll.dll read incomplete; skipped"); return; }
  // 按磁盘文件解析 PE 头与导出目录（RvaToPtr 走节表换算）。
  PeImage disk; ParsePe(buf.data(), buf.size(), false, disk);
  // 换算目标 RVA 在磁盘映像中的 8 字节位置。
  const uint8_t* p = RvaToPtr(disk, r.target_rva, 8);
  // RVA 在磁盘映像缺失时记 WARN 并跳过。
  if (!p) { log.Emit("WARN", "disk.compare", 0, "target RVA missing in on-disk image; skipped"); return; }
  // 提取磁盘原始桩的 SSN，并标记是否匹配未挂钩模式。
  DWORD disk_ssn = 0; const bool matched = MatchStubPattern(p, disk_ssn);
  // 记录磁盘副本已读取解析及其字节数。
  log.Emit("INFO", "disk.read", 0, "on-disk ntdll.dll read and parsed", "", static_cast<long long>(buf.size()));
  // 记录磁盘桩字节、磁盘 SSN 与内存 SSN 便于对照。
  log.Emit("INFO", "disk.compare", 0, "disk stub=" + HexBytes(p, 8) + " disk_ssn=" +
           // 拼接内存 SSN 字段。
           (matched ? std::to_string(disk_ssn) : "unmatched") + " memory_ssn=" + std::to_string(r.ssn));
  // 磁盘原始桩是 hook 前的基准；推算结果与它不一致说明邻居推算或基线已失效。
  // 磁盘原始桩是 hook 前的基准；推算结果与它不一致说明邻居推算或基线已失效。
  // 不一致按 E_VERIFY(3) 拒绝。
  if (matched && disk_ssn != r.ssn) throw CliError(3, "E_VERIFY", "inferred SSN disagrees with on-disk ntdll stub");
}

// PrintUsage：向 stdout 打印本卡参数与环境变量说明；无输入、无返回值、无失败分支。
void PrintUsage() {
  // 输出仅列选项与边界，不含真实地址与凭据。
  std::fputs(
      "SSN解析 (R-C2X-34) — 只读解析当前进程 ntdll 导出表与 SSN\n"
      "  --config <path>       JSON 配置，默认 ./cskf.json（可省略）\n"
      "  --log-level <level>   DEBUG|INFO|WARN|ERROR，默认 INFO\n"
      "  --function <name>     Nt*/Zw* 目标导出名，默认 NtClose\n"
      "  --selftest            只读自检模式（不写内存、不写文件、不发起 syscall）\n"
      "  --help                打印用法并退出 0\n"
      "环境变量：CSKF_CONFIG / CSKF_LOG_LEVEL / CSKF_TARGET_FUNCTION\n",
      stdout);
}
```
条件：见卡头前提；本段另需 `GetSystemDirectoryW` 可用；磁盘副本是附加核验，读取失败不阻断内存解析结论。
检测/噪声：只读打开磁盘 `System32\ntdll.dll` 属本地文件访问，产生 `disk.read`/`disk.compare` 日志；打印用法不产生系统遥测。

### 14. main：模块校验、解析编排与异常兜底

`main` 合并配置并处理 `--help`，取当前进程 `ntdll.dll` 基址、核对 System32 路径与 `VirtualQuery` 区域，解析 PE/导出表/排序基线，调用 `ResolveSsn` 与 `CompareDiskStub`，向 stdout 输出一行摘要并按 `selftest` 选择结束事件。成功返回 0；`CliError` 原样透传 rc（1/3/4），未预期异常兜底 `E_INTERNAL`(2)。

```cpp
// SSN解析.cpp 第 14/14 段：main：模块校验、解析编排与异常兜底
// 匿名命名空间结束：以上全部实现仅在本翻译单元内可见。
}  // namespace

// main：程序入口。调用 ParseArgs/MergeConfig 完成四层配置合并，--help 打印用法退出 0，
// 取当前进程 ntdll.dll 基址并核对 System32 路径与 VirtualQuery 区域，解析 PE/导出表/排序基线，
// 调用 ResolveSsn 与 CompareDiskStub，最后向 stdout 输出一行摘要并按 selftest 标记写结束事件。
// 返回 0 表示成功；CliError 原样透传其 rc（1/3/4）；未预期 std::exception 兜底 E_INTERNAL(2)。
// 全程只读：不调用 LoadLibraryW，不写内存与磁盘，不发起系统调用。
int main(int argc, char** argv) {
  // 构造默认阈值 INFO 的日志器。
  Logger log;
  // 统一受控异常与标准异常兜底。
  try {
    // 解析命令行并读取 CSKF_CONFIG（此时尚未设置日志阈值）。
    Config cfg = ParseArgs(argc, argv);
    // --help 路径：打印用法、写 result.ok 后退出 0。
    if (cfg.help) {
      // 用法文本已在 PrintUsage 中限定。
      PrintUsage();
      // 帮助事件按 INFO 级别记录。
      log.Emit("INFO", "result.ok", 0, "help requested");
      // 退出 0。
      return 0;
    }
    // 合并四层配置、校验级别与目标函数名，更新日志阈值。
    MergeConfig(cfg, log);
    // 只读自检模式起始事件。
    if (cfg.selftest) log.Emit("INFO", "selftest.begin", 0, "read-only self-test started");

    // 仅从当前进程取已加载的 ntdll 基址，不调用 LoadLibraryW。
    // 仅从当前进程取已加载的 ntdll 基址，不调用 LoadLibraryW。
    // GetModuleHandleW 不增加模块引用计数。
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    // 当前进程未加载 ntdll 时按 E_VERIFY(3) 退出。
    if (!ntdll) throw CliError(3, "E_VERIFY", "ntdll.dll not present in current process");

    // 核对实际加载路径在 System32，排除进程目录被植入同名 DLL 的情形。
    // 核对实际加载路径在 System32，排除进程目录被植入同名 DLL 的情形。
    // 定长宽字符缓冲接收模块路径。
    wchar_t mod_path[MAX_PATH]{};
    // 查询 ntdll 完整路径。
    const DWORD mod_len = GetModuleFileNameW(ntdll, mod_path, MAX_PATH);
    // 定长宽字符缓冲接收 System32 目录。
    wchar_t sys_dir[MAX_PATH]{};
    // 查询系统目录路径。
    const DWORD sys_len = GetSystemDirectoryW(sys_dir, MAX_PATH);
    // 长度、前缀与紧随反斜杠共同校验，防止仅前缀相同的其他目录被误判。
    if (mod_len == 0 || mod_len >= MAX_PATH || sys_len == 0 || sys_len >= MAX_PATH - 2 ||
        _wcsnicmp(mod_path, sys_dir, sys_len) != 0 || mod_path[sys_len] != L'\\') {
      // 路径不在 System32：写 module.reject ERROR 事件。
      log.Emit("ERROR", "module.reject", 3, "ntdll.dll loaded outside System32",
               // 记录 E_VERIFY 短码。
               "E_VERIFY: unexpected module path");
      // 按 E_VERIFY(3) 终止。
      throw CliError(3, "E_VERIFY", "ntdll.dll loaded outside System32");
    }
    // 路径核对通过，记录 module.loaded。
    log.Emit("INFO", "module.loaded", 0, "ntdll.dll verified in System32");

    // 用 VirtualQuery 取得 ntdll 基址所在分配区域大小，作为内存 PE 解析上界。
    MEMORY_BASIC_INFORMATION mbi{};
    // AllocationBase 须等于模块基址且 RegionSize 非零，否则拒绝。
    if (VirtualQuery(reinterpret_cast<LPCVOID>(ntdll), &mbi, sizeof(mbi)) != sizeof(mbi) ||
        mbi.AllocationBase != reinterpret_cast<LPVOID>(ntdll) || mbi.RegionSize == 0) {
      // VirtualQuery 异常按 E_VERIFY(3) 拒绝。
      throw CliError(3, "E_VERIFY", "VirtualQuery failed on ntdll base");
    }
    // 构造内存 PE 视图。
    PeImage mem;
    // 以 RegionSize 为界解析 DOS/NT 头与导出目录。
    ParsePe(reinterpret_cast<const uint8_t*>(ntdll), mbi.RegionSize, true, mem);
    // 解析三张导出表为按名称的导出索引。
    ExportTable tab = ParseExports(mem);
    // 构造排序基线。
    StubBaseline base;
    // 填充候选 RVA 与下标映射。
    base.Build(tab);
    // 输出导出表与候选数量摘要，bytes 取导出目录大小。
    log.Emit("INFO", "export.parsed", 0,
             "export table parsed: names=" + std::to_string(tab.by_name.size()) +
                 // 拼接候选数量。
                 " syscall_candidates=" + std::to_string(base.rvas.size()),
             // bytes 字段记录导出目录大小。
             "", static_cast<long long>(mem.export_size));

    // 执行 Hell's Gate/Halo's Gate 解析与排序基线核对。
    ResolveResult r = ResolveSsn(mem, tab, base, cfg.target_function, log);
    // 拼出 System32\ntdll.dll 磁盘副本路径。
    std::wstring disk_path = std::wstring(sys_dir) + L"\\ntdll.dll";
    // 附加磁盘桩比对（失败仅 WARN）。
    CompareDiskStub(disk_path, r, log);

    // stdout 一行摘要：不含绝对模块 VA 与凭据，只含 RVA/SSN/路径/hook 与 selftest 标记。
    std::printf("target=%s rva=0x%X ssn=%u method=%s hooked=%d selftest=%d\n",
                // 依次输出目标名、RVA、SSN、解析路径、hook 与 selftest 标志。
                cfg.target_function.c_str(), static_cast<unsigned int>(r.target_rva),
                // 布尔标记转为 0/1。
                static_cast<unsigned int>(r.ssn), r.method.c_str(),
                // 结束格式化参数。
                r.hooked ? 1 : 0, cfg.selftest ? 1 : 0);
    // 按 selftest 选择 selftest.ok 或 result.ok 事件名。
    log.Emit("INFO", cfg.selftest ? "selftest.ok" : "result.ok", 0,
             // 记录目标、SSN 与解析路径。
             "resolved: target=" + cfg.target_function +
                 // 拼接方法字段。
                 " ssn=" + std::to_string(r.ssn) + " method=" + r.method);
    // 成功退出 0。
    return 0;
  // 受控异常：写 fatal 并返回对应 D02 退出码。
  } catch (const CliError& e) {
    // err 字段为短码与原因。
    log.Emit("ERROR", "fatal", e.rc, e.what(), e.code + ": " + e.what());
    // 原样透传 rc。
    return e.rc;
  // 未预期异常兜底：按 E_INTERNAL(2) 处理。
  } catch (const std::exception& e) {
    // fatal 事件记录异常文本。
    log.Emit("ERROR", "fatal", 2, "unexpected exception",
             // 短码 E_INTERNAL。
             std::string("E_INTERNAL: ") + e.what());
    // 退出 2。
    return 2;
  }
}
```
条件：见卡头前提；本段另需控制台或 `stderr` 可写；不跨进程、不改页保护、不发起 syscall、不提交编译产物。
检测/噪声：进程读取 `ntdll` 导出表与代码页、按 ±0x20 步长扫描相邻桩属异常模式计算；工具启动可由 Sysmon 1/4688 观测，事件与字段见「对应检测观测」。

## 预期行为与失败分支

- **退出 0（`E_OK`）**：`--help`；`--selftest` 完整只读自检成功；正常模式解析成功。stdout 输出 `target=<名称> rva=0x<十六进制> ssn=<十进制> method=hellsgate|halosgate hooked=0|1 selftest=0|1`；`stderr` 至少含 `config.loaded`、`module.loaded`、`export.parsed`、`export.lookup`、`pattern.match` 或 `halo.neighbor`、`ssn.crosscheck`、`disk.compare`、`selftest.ok`/`result.ok`。`method=hellsgate` 说明入口 8 字节干净，`hooked=1` 且 `method=halosgate` 说明目标桩被改写且通过邻居推算得到 SSN。
- **退出 1（`E_ARG`）**：未知参数、选项缺值、`--log-level` 非四枚举、`--function` 名称为空/非 `Nt*`/`Zw*`/含非法字符/长度越界、显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在或不可读。日志 `fatal` 的 `err` 为 `E_ARG: ...`。
- **退出 2（`E_INTERNAL`）**：未预期 C++ 异常或配置读取的非权限类 I/O 失败；`fatal` 的 `err` 为 `E_INTERNAL: ...`。
- **退出 3（`E_JSON` / `E_VERIFY`）**：JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容归 `E_JSON`；JSON 字段类型不符、路径非 UTF-8 或超 260 字符、`ntdll.dll` 不在 System32、PE 头/导出表非法、目标导出名不存在、入口与邻居都不满足 8 字节模式（含 `ntdll` 被整组 hook 或间距不再是 `0x20`）、推算 SSN 与排序基线或磁盘原始桩不一致，均归 `E_VERIFY`。注意「目标导出不存在」与「推算失败」都不静默返回 SSN=0。
- **退出 4（`E_PERM`）**：读取配置文件被拒绝；磁盘 `System32\ntdll.dll` 读取被拒只记 `disk.read` WARN 并继续，不导致进程退出 4。
- **低于 `<LOG_LEVEL>` 的事件**：不写 `stderr`，成功流程仍退出 0。

## 对应检测观测

以下观测点按库内 [检测映射](../../../../终端检测机制深挖/直接与间接系统调用/检测映射.md)、[机制与源码拆解](../../../../终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 第 4.3/4.4/5.1 节与 [算法对照](../../../../终端检测机制深挖/直接与间接系统调用/拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md) 整理；证据状态为「文档核对」，未在实机采集事件，具体事件号、字段名与阈值以目标 Windows 构建及采集配置为准，规则名与命中/误报阈值**写卡时回填**。

- **ntdll 导出表与代码页读取（本卡自身留痕）**：本程序在同进程内读 `IMAGE_DOS_HEADER`→`IMAGE_NT_HEADERS64`→`IMAGE_EXPORT_DIRECTORY` 的 `AddressOfFunctions`/`AddressOfNames`/`AddressOfNameOrdinals`，并按 RVA 读取目标桩与 ±0x20 间隔邻居桩的前 8 字节；可通过用户态 ETW/EDR 的内存读钩子或进程访问监控观察对 `ntdll.dll` 映像页的读模式（常规 API 调用只执行桩入口，不遍历导出名表与相邻桩）。对应规则名与字段阈值**写卡时回填**。
- **异常模式计算与静态特征**：按 `0x20` 步长向上下扫描 `4C 8B D1 B8` 序列、读 `imm16` 后做 `±idx` 运算是 Halo's Gate / Tartarus Gate 的行为特征；YARA 可扫描非 `ntdll.dll`/`wow64cpu.dll` 模块 `.text` 或私有可执行内存中的 `4C 8B D1 B8 ?? ?? 00 00` 与 `0F 05 C3` 组合，以及 djb2 初值 `0x7734773477347734`、`0x20` 步长与 500/512 上限构成的扫描循环（库内 [检测映射](../../../../终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 4 节）。规则应限定模块来源与签名，调试器、仿真器、加密狗 SDK 与安全产品也会嵌入 `syscall` 桩，误报条件**写卡时回填**；库内 YARA 规则目录见 [YARA 文件规则](../../../../YARA文件规则/README.md)。
- **桩入口字节与磁盘映像对照**：按导出表定位目标 RVA 后，比对内存入口 8 字节与 `System32\ntdll.dll` 磁盘副本是否一致；入口为 `E9`/`FF 25` 或 `+3` 处出现 `E9` 而 `syscall; ret`（Win10 TH2+ 常在 `+0x12`）仍完整，是 inline hook 的直接证据。不要固定 RVA 或全文件搜字节，以免跨 Windows 10/11 构建失效。Sysmon 7（`ImageLoad`，`ImageLoaded`、`Signed`、`SignatureStatus`）可确认 `ntdll` 路径与签名；Sysmon 1/10（`ProcessCreate`/`ProcessAccess`，字段 `Image`、`CommandLine`、`SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`）用于建立进程来源与访问上下文，本卡同进程解析不产生 Sysmon 10，不能据此判为无解析行为；Sysmon 事件字段见 [Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md) 与 [Windows 日志分析](../../../../Windows日志分析/README.md)。
- **与直接 syscall 检测合并判读**：单看「用户态钩子无事件」不能判定为绕过，须与内核侧合并：内核 `Microsoft-Windows-Threat-Intelligence`（ETW-TI）敏感系统调用事件、内核回调与 Sysmon 1/7/8/10 提供操作语义；InstrumentationCallback 的返回 RIP 若在载荷 `.text` 则为直接 syscall，若 RIP 在 ntdll 但 `[rsp]` 调用点并非 `call ntdll!NtXxx`、或 RIP 所在桩的 `mov eax, imm` 与当前 `eax` 不一致，则指向 jumper/RecycledGate 类间接方案。把「内核看到敏感操作、用户态钩子缺失、同进程出现 ntdll 导出表遍历与 ±0x20 模式扫描」三类信号按进程与时间窗关联；ETW-TI 需反恶意软件签名/ELAM 准入，事件 ID 与栈字段**写卡时回填**。Sigma 周边关联方向见 [Sigma 规则](../../../../Sigma规则/README.md)。
- **ATT&CK 回填**：`T1620`（Reflective Code Loading，关联内存中自解析并手写桩的装入形态）、`T1562`（Impair Defenses，含 `T1562.001` Disable or Modify Tools，关联对 `ntdll` 桩 inline hook 的规避与防御削弱面）；库内该卡专属检测规则映射条目**写卡时回填**。

## 清理与回滚

- 本程序对内存、磁盘、注册表与服务均无写入，无需运行时回滚；`--selftest` 与普通模式行为一致，只是事件名与 stdout 标记不同。
- 删除编译产物 `SSN解析.exe`、`.obj`，重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制与日志残留。
- 清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_TARGET_FUNCTION`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_TARGET_FUNCTION`）；若采集时临时启用 ETW 会话或调整 Sysmon 配置，用测试前备份恢复并删除采集到的 evtx 副本；复验 `Get-ChildItem Env:CSKF_*` 为空、采集配置与测试前一致。
- 结束自建测试进程或关闭隔离测试虚拟机并恢复测试前快照；不手工改写系统 `ntdll.dll` 文件。

## 来源与许可

### 库内文件

- [数据契约](../../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、构建与收尾四节及写入边界。
- [写作规范](../../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../../RED-C2X-HANDOFF.md)：R-C2X-34 需求行与交付约定；[免杀与终端规避代码卡 README](../../README.md)：`规避/syscall/` 子目录与 R-C2X-34 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [直接与间接系统调用：机制与源码拆解](../../../../终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md)、[检测映射](../../../../终端检测机制深挖/直接与间接系统调用/检测映射.md)、[HellGate-Halo-Tartarus-RecycledGate 算法对照](../../../../终端检测机制深挖/直接与间接系统调用/拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md)、[SysWhispers3 恢复方式与 SC_Address 注释](../../../../终端检测机制深挖/直接与间接系统调用/拆解注释/SysWhispers3-恢复方式与SC_Address注释.md)：桩字节形态、SSN 版本漂移、邻居推算、放弃条件与检测观测面。
- [SysWhispers v1 版本表](../../../../终端检测机制深挖/直接与间接系统调用/上游原文/SysWhispers/data/syscall_numbers.json)、[来源说明：直接与间接系统调用](../../../../../参考资料/来源说明/红队与对抗/直接与间接系统调用.md)：历史 SSN 数值、上游固定提交与许可依据（Hell's Gate、Halo's Gate 等无 `LICENSE` 仓库仅登记链接与算法概述，本卡未复制其源码）。

### 官方出处（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| PE Format（IMAGE_EXPORT_DIRECTORY、IMAGE_SECTION_HEADER、Optional Header） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | Windows SDK 10.0.22621（`winnt.h`） | 文档 CC BY 4.0 |
| GetModuleHandleW / GetModuleFileNameW / GetSystemDirectoryW / VirtualQuery | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getmodulehandlew> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getmodulefilenamew> ；<https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getsystemdirectoryw> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualquery> | Windows SDK 10.0.22621 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| Halo's Gate（博文） | SEKTOR7 / Reenz0h | <https://blog.sektor7.net/#!res/2021/halosgate.md> | 无 Git 提交，博文未附许可；算法经库内对照页概述，未复制原文 | 博文未声明许可 |
| HellsGate | am0nsec | <https://github.com/am0nsec/HellsGate> | commit `1d860c0734c0e35a2f026d9a04856ded19dfdf31` | 仓库无 `LICENSE`，仅登记链接 |
| TartarusGate | trickster0 | <https://github.com/trickster0/TartarusGate> | commit `ebe05eafd5ed466a6bb944b88ab422725a61d4f5` | 仓库无 `LICENSE`，仅登记链接 |
| SysWhispers / SysWhispers2 / SysWhispers3 | Jackson T.、@modexpblog、@klezVirus | <https://github.com/jthuraisamy/SysWhispers> ；<https://github.com/jthuraisamy/SysWhispers2> ；<https://github.com/klezvirus/SysWhispers3> | 提交 `3960669f`、`05ad0d9e`、`31cfc93c`（库内归档） | Apache-2.0 |
| MITRE ATT&CK：T1620 Reflective Code Loading；T1562 Impair Defenses | The MITRE Corporation | <https://attack.mitre.org/techniques/T1620/> ；<https://attack.mitre.org/techniques/T1562/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、Windows 事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；无 `LICENSE` 的上游仓库仅以库内相对链接引用算法概述，不并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，示例 RVA、SSN、日志时间戳均为虚构。

取得日期：2026-12-22。
