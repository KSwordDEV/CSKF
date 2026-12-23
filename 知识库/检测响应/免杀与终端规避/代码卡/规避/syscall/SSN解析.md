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

## 代码单元

下面给出完整自包含单文件 C++17 源码，只依赖 Windows SDK 与 C++ 标准库，包含 PE 导出表解析、8 字节模式匹配、Halo's Gate 邻居推算、排序基线与磁盘交叉核对、D02 四层配置合并、`--selftest` 及 `stderr` JSON Lines 日志：

```cpp
// SSN解析.cpp —— R-C2X-34：Halo's Gate / Hell's Gate SSN 解析（只读，仅当前进程）
// 用途：在自有隔离靶场进程内解析 ntdll 导出表与 x64 桩入口，提取或推算 SSN，
//       供检测规则研究核对使用。不发起系统调用、不改内存、不访问其他进程。
// 输入：--config <path>、--log-level <DEBUG|INFO|WARN|ERROR>、
//       --function <Nt*/Zw* 导出名>、--selftest、--help。
// 依赖：MSVC x64（_M_X64）、Windows SDK 10.0.22621、kernel32.lib；
//       仅使用 windows.h/winnt.h 与 C++ 标准库，无自定义头文件。
// 输出：stdout 一行摘要（目标名、RVA、SSN、解析路径）；stderr JSON Lines 日志；
//       退出码 0–4 与错误短码按 R-C2X-D02 第 5 节。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // GetSystemTimePreciseAsFileTime 需要 Win8+ 声明
#endif
#include <windows.h>
#include <winnt.h>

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

#if !defined(_M_X64)
#error "本卡仅支持 MSVC x64 构建（_M_X64）；WOW64/ARM64 桩布局不同，禁止编译"
#endif

// 编译期默认宏：D02 合并顺序最低层，仅隔离靶场默认值，不含真实地址或凭据。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_TARGET_FUNCTION_DEFAULT
#define CSKF_TARGET_FUNCTION_DEFAULT "NtClose"
#endif

namespace {

// 统一受控错误：rc 为 D02 进程退出码 0–4，code 为 D02 第 5.2 节错误短码。
struct CliError : std::runtime_error {
  int rc;
  std::string code;
  CliError(int r, const std::string& c, const std::string& m)
      : std::runtime_error(m), rc(r), code(c) {}
};

// ------------------------------ 日志（D02 第 4 节） ------------------------------
struct Logger {
  int threshold = 1;  // 默认 INFO；级别顺序 DEBUG=0 < INFO=1 < WARN=2 < ERROR=3
  static int LevelOf(const std::string& s) {
    if (s == "DEBUG") return 0; if (s == "INFO") return 1;
    if (s == "WARN") return 2; if (s == "ERROR") return 3;
    return -1;  // 非法枚举由配置校验阶段按 E_ARG 拒绝
  }
  // JSON 字符串转义：控制字符、引号与反斜杠必须转义，保证单行合法 JSON。
  static std::string Escape(const std::string& in) {
    static const char* kHex = "0123456789abcdef"; std::string out; out.reserve(in.size() + 8);
    for (unsigned char c : in) {
      if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }
      else if (c >= 0x20 && c < 0x7F) out.push_back(static_cast<char>(c));
      else { out += "\\u00"; out.push_back(kHex[(c >> 4) & 0xF]); out.push_back(kHex[c & 0xF]); }
    }
    return out;
  }
  // RFC 3339 UTC 毫秒时间戳：FILETIME（1601 年起 100ns）换算 Unix 毫秒，
  // 减 11644473600000 得 1970 年起毫秒；禁止本地时区与无 Z 格式。
  static std::string UtcNow() {
    FILETIME ft{}; GetSystemTimePreciseAsFileTime(&ft);
    ULARGE_INTEGER u{}; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    const unsigned long long unix_ms = (u.QuadPart / 10000ULL) - 11644473600000ULL;
    const time_t sec = static_cast<time_t>(unix_ms / 1000ULL);
    struct tm utc {}; _gmtime64_s(&utc, &sec);
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<int>(unix_ms % 1000ULL));
    return buf;
  }
  void Emit(const char* level, const char* event, int rc, const std::string& msg,
            const std::string& err = "", long long bytes = -1, long long duration_ms = -1) {
    if (LevelOf(level) < threshold) return;  // 低于 <LOG_LEVEL> 的事件不写
    std::string line = "{\"ts\":\"" + UtcNow() + "\",\"level\":\"" + level +
                       "\",\"component\":\"ssnresolve\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" +
                       std::to_string(rc) + ",\"msg\":\"" + Escape(msg) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + Escape(err) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    std::fputs((line + "}\n").c_str(), stderr); std::fflush(stderr);
  }
};

// ------------------------------ 最小严格 JSON 解析器 ------------------------------
// 仅解析 D02 所需的扁平 JSON 对象；拒绝 BOM、非法 UTF-8、重复键、尾随内容，
// 区分语法错误（E_JSON）与字段类型错误（E_VERIFY）。
struct JsonValue {
  enum Type { Null, Bool, Number, String, Array, Object } type = Null;
  bool boolean = false;
  std::string text;  // String 或 Number 原文
  std::vector<JsonValue> array;
  std::map<std::string, JsonValue> object;
};

bool ValidUtf8(const std::string& s) {
  if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
      static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF) return false;  // D02：BOM 归 E_JSON
  size_t i = 0;
  while (i < s.size()) {
    const unsigned char c = static_cast<unsigned char>(s[i]);
    if (c < 0x80) { ++i; continue; }
    size_t n = 0; unsigned int cp = 0;
    if ((c & 0xE0) == 0xC0) { n = 2; cp = c & 0x1F; }
    else if ((c & 0xF0) == 0xE0) { n = 3; cp = c & 0x0F; }
    else if ((c & 0xF8) == 0xF0) { n = 4; cp = c & 0x07; }
    else return false;
    if (i + n > s.size()) return false;
    for (size_t k = 1; k < n; ++k) {
      const unsigned char d = static_cast<unsigned char>(s[i + k]);
      if ((d & 0xC0) != 0x80) return false;
      cp = (cp << 6) | (d & 0x3F);
    }
    if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
        (n == 4 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;  // 拒绝过长/代理/越界码点
    i += n;
  }
  return true;
}

class JsonParser {
 public:
  explicit JsonParser(const std::string& s) : s_(s) {}
  JsonValue Parse() {
    if (s_.empty()) throw CliError(3, "E_JSON", "empty config file");
    if (s_.size() > 1024ULL * 1024ULL) throw CliError(3, "E_JSON", "config exceeds 1 MiB");
    if (!ValidUtf8(s_)) throw CliError(3, "E_JSON", "invalid UTF-8 or BOM in config");
    SkipWs(); JsonValue v = ParseValue(0); SkipWs();
    if (pos_ != s_.size()) throw CliError(3, "E_JSON", "trailing content after JSON value");
    if (v.type != JsonValue::Object) throw CliError(3, "E_JSON", "top-level JSON must be object");
    return v;
  }
 private:
  const std::string& s_;
  size_t pos_ = 0;
  void SkipWs() { while (pos_ < s_.size() && (s_[pos_] == ' ' || s_[pos_] == '\t' || s_[pos_] == '\r' || s_[pos_] == '\n')) ++pos_; }
  bool Lit(const char* lit) { const size_t n = std::strlen(lit); if (s_.compare(pos_, n, lit) != 0) return false; pos_ += n; return true; }
  // \uXXXX 含代理对解码为 UTF-8；孤立高/低代理按 E_JSON 拒绝。
  static void AppendUtf8(std::string& out, unsigned int cp) {
    if (cp < 0x80) out.push_back(static_cast<char>(cp));
    else if (cp < 0x800) { out.push_back(static_cast<char>(0xC0 | (cp >> 6))); out.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
    else if (cp < 0x10000) { out.push_back(static_cast<char>(0xE0 | (cp >> 12))); out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F))); out.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
    else { out.push_back(static_cast<char>(0xF0 | (cp >> 18))); out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F))); out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F))); out.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
  }
  unsigned int ParseHex4() {
    if (pos_ + 4 > s_.size()) throw CliError(3, "E_JSON", "truncated \\u escape");
    unsigned int v = 0;
    for (int k = 0; k < 4; ++k) {
      const char c = s_[pos_++]; v <<= 4;
      if (c >= '0' && c <= '9') v |= static_cast<unsigned int>(c - '0');
      else if (c >= 'a' && c <= 'f') v |= static_cast<unsigned int>(c - 'a' + 10);
      else if (c >= 'A' && c <= 'F') v |= static_cast<unsigned int>(c - 'A' + 10);
      else throw CliError(3, "E_JSON", "invalid \\u escape");
    }
    return v;
  }
  std::string ParseString() {
    if (pos_ >= s_.size() || s_[pos_] != '"') throw CliError(3, "E_JSON", "expected string");
    ++pos_; std::string out;
    while (pos_ < s_.size()) {
      const unsigned char c = static_cast<unsigned char>(s_[pos_++]);
      if (c == '"') return out;
      if (c < 0x20) throw CliError(3, "E_JSON", "unescaped control char");
      if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
      if (pos_ >= s_.size()) throw CliError(3, "E_JSON", "truncated escape");
      const char e = s_[pos_++];
      switch (e) {
        case '"': out.push_back('"'); break; case '\\': out.push_back('\\'); break;
        case '/': out.push_back('/'); break; case 'b': out.push_back('\b'); break;
        case 'f': out.push_back('\f'); break; case 'n': out.push_back('\n'); break;
        case 'r': out.push_back('\r'); break; case 't': out.push_back('\t'); break;
        case 'u': {
          unsigned int cp = ParseHex4();
          if (cp >= 0xD800 && cp <= 0xDBFF) {
            if (pos_ + 2 > s_.size() || s_[pos_] != '\\' || s_[pos_ + 1] != 'u') throw CliError(3, "E_JSON", "lone high surrogate");
            pos_ += 2; const unsigned int lo = ParseHex4();
            if (lo < 0xDC00 || lo > 0xDFFF) throw CliError(3, "E_JSON", "invalid low surrogate");
            cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
          } else if (cp >= 0xDC00 && cp <= 0xDFFF) throw CliError(3, "E_JSON", "lone low surrogate");
          AppendUtf8(out, cp); break;
        }
        default: throw CliError(3, "E_JSON", "invalid escape char");
      }
    }
    throw CliError(3, "E_JSON", "unterminated string");
  }
  void ParseNumber(std::string& out) {  // RFC 8259：禁止前导零，小数点与指数后至少一位数字
    const size_t start = pos_;
    if (pos_ < s_.size() && s_[pos_] == '-') ++pos_;
    if (pos_ >= s_.size()) throw CliError(3, "E_JSON", "invalid number");
    if (s_[pos_] == '0') ++pos_;
    else if (s_[pos_] >= '1' && s_[pos_] <= '9') { while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_; }
    else throw CliError(3, "E_JSON", "invalid number");
    if (pos_ < s_.size() && s_[pos_] == '.') {
      ++pos_;
      if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') throw CliError(3, "E_JSON", "invalid fraction");
      while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
    }
    if (pos_ < s_.size() && (s_[pos_] == 'e' || s_[pos_] == 'E')) {
      ++pos_;
      if (pos_ < s_.size() && (s_[pos_] == '+' || s_[pos_] == '-')) ++pos_;
      if (pos_ >= s_.size() || s_[pos_] < '0' || s_[pos_] > '9') throw CliError(3, "E_JSON", "invalid exponent");
      while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
    }
    out = s_.substr(start, pos_ - start);
  }
  JsonValue ParseValue(int depth) {
    if (depth > 64) throw CliError(3, "E_JSON", "nesting too deep");
    SkipWs();
    if (pos_ >= s_.size()) throw CliError(3, "E_JSON", "unexpected end of JSON");
    JsonValue v; const char c = s_[pos_];
    if (c == '"') { v.type = JsonValue::String; v.text = ParseString(); return v; }
    if (c == '{') {
      ++pos_; v.type = JsonValue::Object; SkipWs();
      if (pos_ < s_.size() && s_[pos_] == '}') { ++pos_; return v; }
      while (true) {
        SkipWs(); std::string key = ParseString(); SkipWs();
        if (pos_ >= s_.size() || s_[pos_] != ':') throw CliError(3, "E_JSON", "expected ':'");
        ++pos_; JsonValue val = ParseValue(depth + 1);
        if (v.object.find(key) != v.object.end()) throw CliError(3, "E_JSON", "duplicate JSON key");
        v.object.emplace(std::move(key), std::move(val)); SkipWs();
        if (pos_ >= s_.size()) throw CliError(3, "E_JSON", "unterminated object");
        if (s_[pos_] == '}') { ++pos_; return v; }
        if (s_[pos_] != ',') throw CliError(3, "E_JSON", "expected ',' or '}'");
        ++pos_;
      }
    }
    if (c == '[') {
      ++pos_; v.type = JsonValue::Array; SkipWs();
      if (pos_ < s_.size() && s_[pos_] == ']') { ++pos_; return v; }
      while (true) {
        v.array.push_back(ParseValue(depth + 1)); SkipWs();
        if (pos_ >= s_.size()) throw CliError(3, "E_JSON", "unterminated array");
        if (s_[pos_] == ']') { ++pos_; return v; }
        if (s_[pos_] != ',') throw CliError(3, "E_JSON", "expected ',' or ']'");
        ++pos_;
      }
    }
    if (Lit("true")) { v.type = JsonValue::Bool; v.boolean = true; return v; }
    if (Lit("false")) { v.type = JsonValue::Bool; v.boolean = false; return v; }
    if (Lit("null")) { v.type = JsonValue::Null; return v; }
    if (c == '-' || (c >= '0' && c <= '9')) { v.type = JsonValue::Number; ParseNumber(v.text); return v; }
    throw CliError(3, "E_JSON", "invalid JSON token");
  }
};

// ------------------------------ 配置与文件读取 ------------------------------
struct Config {
  std::string config_file = CSKF_CONFIG_DEFAULT;
  bool config_explicit = false;
  std::string log_level = CSKF_LOG_LEVEL_DEFAULT;
  std::string target_function = CSKF_TARGET_FUNCTION_DEFAULT;
  bool cli_log_level = false, cli_function = false, selftest = false, help = false;
};

std::wstring Utf8ToWide(const std::string& s) {
  if (s.empty()) return L"";
  const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), nullptr, 0);
  if (n <= 0) throw CliError(1, "E_ARG", "path is not valid UTF-8");
  std::wstring w(static_cast<size_t>(n), L'\0');
  MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), &w[0], n);
  return w;
}

// 返回值 false 仅表示「默认配置文件不存在」（D02：跳过文件层）；
// 显式指定路径不存在或不可读退出 1（E_ARG），访问被拒退出 4（E_PERM）。
bool ReadTextFileUtf8(const std::string& path, bool explicit_path, std::string& out) {
  const std::wstring w = Utf8ToWide(path);
  if (w.size() > 260) throw CliError(1, "E_ARG", "config path exceeds 260 chars");
  HANDLE h = CreateFileW(w.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (h == INVALID_HANDLE_VALUE) {
    const DWORD e = GetLastError();
    if (e == ERROR_ACCESS_DENIED) throw CliError(4, "E_PERM", "config access denied");
    if (explicit_path) throw CliError(1, "E_ARG", "explicit config not found or unreadable");
    return false;
  }
  out.clear(); char buf[8192];
  for (;;) {
    DWORD got = 0;
    if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
      const DWORD e = GetLastError(); CloseHandle(h);
      throw CliError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                     e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "config read failed");
    }
    if (got == 0) break;
    out.append(buf, got);
    if (out.size() > 1024ULL * 1024ULL + 1) { CloseHandle(h); throw CliError(3, "E_JSON", "config exceeds 1 MiB"); }
  }
  CloseHandle(h); return true;
}

std::string EnvOrDefault(const char* name, const std::string& fallback) {
  const char* v = std::getenv(name);
  return (v && *v) ? std::string(v) : fallback;  // 空串视为未设置
}

Config ParseArgs(int argc, char** argv) {
  Config cfg;
  for (int i = 1; i < argc; ++i) {
    const std::string a = argv[i];
    if (a == "--help" || a == "-h") cfg.help = true;
    else if (a == "--selftest") cfg.selftest = true;
    else if (a == "--config" || a == "--log-level" || a == "--function") {
      if (i + 1 >= argc) throw CliError(1, "E_ARG", "option " + a + " requires a value");
      const std::string v = argv[++i];
      if (a == "--config") { cfg.config_file = v; cfg.config_explicit = true; }
      else if (a == "--log-level") { cfg.log_level = v; cfg.cli_log_level = true; }
      else { cfg.target_function = v; cfg.cli_function = true; }
    } else throw CliError(1, "E_ARG", "unknown argument: " + a.substr(0, 64));
  }
  // --config 优先于 CSKF_CONFIG；两者都未给出时走默认路径。
  const char* env_cfg = std::getenv("CSKF_CONFIG");
  if (env_cfg && *env_cfg && !cfg.config_explicit) {
    cfg.config_file = env_cfg; cfg.config_explicit = true;
  }
  if (!cfg.config_explicit) cfg.config_file = EnvOrDefault("CSKF_CONFIG", CSKF_CONFIG_DEFAULT);
  return cfg;
}

void MergeConfig(Config& cfg, Logger& log) {
  std::string json_text;
  const bool has_file = ReadTextFileUtf8(cfg.config_file, cfg.config_explicit, json_text);
  JsonValue root;
  if (has_file) root = JsonParser(json_text).Parse();
  const JsonValue* j_level = root.type == JsonValue::Object && root.object.count("log_level") ? &root.object.at("log_level") : nullptr;
  const JsonValue* j_func = root.type == JsonValue::Object && root.object.count("target_function") ? &root.object.at("target_function") : nullptr;
  if (j_level && j_level->type != JsonValue::String) throw CliError(3, "E_VERIFY", "JSON field log_level must be string");
  if (j_func && j_func->type != JsonValue::String) throw CliError(3, "E_VERIFY", "JSON field target_function must be string");
  if (root.type == JsonValue::Object && root.object.size() > 2) {
    log.Emit("WARN", "config.unknown", 0, "unknown JSON fields ignored (count only)");
  }
  // D02 第 3.2 节：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏。
  if (!cfg.cli_log_level) cfg.log_level = EnvOrDefault("CSKF_LOG_LEVEL", j_level ? j_level->text : CSKF_LOG_LEVEL_DEFAULT);
  if (!cfg.cli_function) cfg.target_function = EnvOrDefault("CSKF_TARGET_FUNCTION", j_func ? j_func->text : CSKF_TARGET_FUNCTION_DEFAULT);
  log.threshold = Logger::LevelOf(cfg.log_level);
  if (log.threshold < 0) throw CliError(1, "E_ARG", "invalid log_level enum");
  // 目标函数名只接受 ntdll 的 Nt*/Zw* 导出名形态；长度与字符集防止日志注入与误匹配。
  const std::string& f = cfg.target_function;
  if (f.size() < 3 || f.size() > 64 || (f.compare(0, 2, "Nt") != 0 && f.compare(0, 2, "Zw") != 0)) {
    throw CliError(1, "E_ARG", "target_function must be Nt*/Zw* export name (3..64 chars)");
  }
  for (char c : f) {
    const bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_';
    if (!ok) throw CliError(1, "E_ARG", "target_function contains invalid character");
  }
  log.Emit("INFO", "config.loaded", 0,
           "config loaded: log_level=" + cfg.log_level +
               " selftest=" + (cfg.selftest ? "1" : "0") + " target=" + cfg.target_function);
}

// ------------------------------ PE 与导出表解析 ------------------------------
struct PeImage {
  const uint8_t* data = nullptr;  // 内存映像基址或磁盘文件缓冲
  size_t size = 0;                // 内存：SizeOfImage；磁盘：文件大小
  bool memory_image = true;
  const IMAGE_NT_HEADERS64* nt = nullptr;
  const IMAGE_SECTION_HEADER* sections = nullptr;
  WORD num_sections = 0;
  DWORD export_rva = 0;
  DWORD export_size = 0;
  const IMAGE_EXPORT_DIRECTORY* exp = nullptr;
};

// 内存映像直接 base + RVA；磁盘映像按节表换算 RVA -> 文件偏移。
// len 为需要连续可读的字节数，越过 SizeOfImage 或节 Raw 数据均返回 nullptr。
const uint8_t* RvaToPtr(const PeImage& pe, DWORD rva, size_t len) {
  if (len == 0 || rva == 0) return nullptr;
  const uint64_t end = static_cast<uint64_t>(rva) + len;
  if (pe.memory_image) {
    if (end > pe.size) return nullptr;
    return pe.data + rva;
  }
  for (WORD i = 0; i < pe.num_sections; ++i) {
    const IMAGE_SECTION_HEADER& s = pe.sections[i];
    const uint64_t vsize = s.VirtualSize > s.SizeOfRawData ? s.VirtualSize : s.SizeOfRawData;
    if (rva < s.VirtualAddress || rva - s.VirtualAddress >= vsize) continue;
    const uint64_t delta = static_cast<uint64_t>(rva) - s.VirtualAddress;
    if (delta + len > s.SizeOfRawData) return nullptr;  // 未初始化数据无磁盘字节
    const uint64_t off = static_cast<uint64_t>(s.PointerToRawData) + delta;
    if (off + len > pe.size) return nullptr;
    return pe.data + off;
  }
  return nullptr;
}

void ParsePe(const uint8_t* data, size_t bound, bool memory_image, PeImage& pe) {
  if (!data || bound < sizeof(IMAGE_DOS_HEADER)) throw CliError(3, "E_VERIFY", "PE buffer too small");
  const IMAGE_DOS_HEADER* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(data);
  if (dos->e_magic != IMAGE_DOS_SIGNATURE) throw CliError(3, "E_VERIFY", "invalid DOS magic");
  if (dos->e_lfanew <= 0 || static_cast<uint64_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64) > bound) {
    throw CliError(3, "E_VERIFY", "invalid e_lfanew");
  }
  const IMAGE_NT_HEADERS64* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(data + dos->e_lfanew);
  if (nt->Signature != IMAGE_NT_SIGNATURE) throw CliError(3, "E_VERIFY", "invalid NT signature");
  if (nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) throw CliError(3, "E_VERIFY", "not an x64 PE image");
  if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) throw CliError(3, "E_VERIFY", "not PE32+");
  pe.data = data; pe.memory_image = memory_image; pe.nt = nt;
  // 内存映像合法 RVA 上界取 SizeOfImage；磁盘映像保持文件大小。
  if (memory_image) {
    const DWORD img = nt->OptionalHeader.SizeOfImage;
    if (img == 0 || img > 0x40000000U) throw CliError(3, "E_VERIFY", "invalid SizeOfImage");
    pe.size = img;
  } else pe.size = bound;
  const uint64_t sec_off = dos->e_lfanew + sizeof(IMAGE_NT_HEADERS64);
  pe.num_sections = nt->FileHeader.NumberOfSections;
  if (sec_off + static_cast<uint64_t>(pe.num_sections) * sizeof(IMAGE_SECTION_HEADER) > pe.size) {
    throw CliError(3, "E_VERIFY", "section table out of bounds");
  }
  pe.sections = reinterpret_cast<const IMAGE_SECTION_HEADER*>(data + sec_off);
  if (nt->OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_EXPORT) {
    throw CliError(3, "E_VERIFY", "no export data directory");
  }
  const IMAGE_DATA_DIRECTORY& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
  if (dir.VirtualAddress == 0 || dir.Size < sizeof(IMAGE_EXPORT_DIRECTORY)) {
    throw CliError(3, "E_VERIFY", "empty export directory");
  }
  pe.export_rva = dir.VirtualAddress; pe.export_size = dir.Size;
  pe.exp = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(RvaToPtr(pe, pe.export_rva, sizeof(IMAGE_EXPORT_DIRECTORY)));
  if (!pe.exp) throw CliError(3, "E_VERIFY", "export directory RVA invalid");
  // 导出数量上限防止畸形 PE 触发超长循环。
  if (pe.exp->NumberOfFunctions == 0 || pe.exp->NumberOfFunctions > 65536 ||
      pe.exp->NumberOfNames > pe.exp->NumberOfFunctions) {
    throw CliError(3, "E_VERIFY", "implausible export counts");
  }
  const DWORD nf = pe.exp->NumberOfFunctions, nn = pe.exp->NumberOfNames;
  if (!RvaToPtr(pe, pe.exp->AddressOfFunctions, static_cast<size_t>(nf) * 4) ||
      !RvaToPtr(pe, pe.exp->AddressOfNames, static_cast<size_t>(nn) * 4) ||
      !RvaToPtr(pe, pe.exp->AddressOfNameOrdinals, static_cast<size_t>(nn) * 2)) {
    throw CliError(3, "E_VERIFY", "export lookup tables out of bounds");
  }
}

// PE 导出名限定可打印 ASCII，最大 256 字符；磁盘映像受节尾而非文件大小约束。
std::string ReadAsciiName(const PeImage& pe, DWORD name_rva) {
  const uint8_t* p = RvaToPtr(pe, name_rva, 1);
  if (!p) return "";
  size_t avail = pe.size - static_cast<size_t>(p - pe.data);
  if (avail > 256) avail = 256;
  size_t n = 0;
  while (n < avail && p[n] != 0) { if (p[n] < 0x20 || p[n] > 0x7E) return ""; ++n; }
  if (n == 0 || n == avail) return "";  // 空名或未终止
  return std::string(reinterpret_cast<const char*>(p), n);
}

struct ExportEntry {
  std::string name;
  WORD ordinal_index = 0;  // AddressOfNameOrdinals[i]，非导出 Ordinal
  DWORD func_rva = 0;      // AddressOfFunctions[ordinal_index]
};
struct ExportTable {
  std::vector<ExportEntry> by_name;
  std::map<DWORD, std::string> rva_to_name;  // 邻居桩是否为导出函数的核对表
  std::map<std::string, DWORD> name_to_rva;  // 精确名称查找
};

ExportTable ParseExports(const PeImage& pe) {
  const IMAGE_EXPORT_DIRECTORY& e = *pe.exp;
  const DWORD* funcs = reinterpret_cast<const DWORD*>(RvaToPtr(pe, e.AddressOfFunctions, static_cast<size_t>(e.NumberOfFunctions) * 4));
  const DWORD* names = reinterpret_cast<const DWORD*>(RvaToPtr(pe, e.AddressOfNames, static_cast<size_t>(e.NumberOfNames) * 4));
  const WORD* ords = reinterpret_cast<const WORD*>(RvaToPtr(pe, e.AddressOfNameOrdinals, static_cast<size_t>(e.NumberOfNames) * 2));
  ExportTable tab;
  for (DWORD i = 0; i < e.NumberOfNames; ++i) {
    const std::string name = ReadAsciiName(pe, names[i]);
    const WORD ord = ords[i];
    if (name.empty() || ord >= e.NumberOfFunctions) continue;
    const DWORD rva = funcs[ord];
    // 0 为空槽；落在导出目录内的 RVA 是转发字符串（Forwarder），不是 syscall 桩。
    if (rva == 0 || (rva >= pe.export_rva && rva < pe.export_rva + pe.export_size)) continue;
    tab.by_name.push_back({name, ord, rva});
    tab.name_to_rva.emplace(name, rva);
    // Nt*/Zw* 别名共享 RVA；优先保留 Nt* 名称，不影响地址集合。
    auto it = tab.rva_to_name.find(rva);
    if (it == tab.rva_to_name.end() ||
        (it->second.compare(0, 2, "Zw") == 0 && name.compare(0, 2, "Nt") == 0)) tab.rva_to_name[rva] = name;
  }
  return tab;
}

// 按地址排序的 SSN 基线（SysWhispers2/3 思路）：仅收集 Zw* 或 Nt* 且去重，
// 过滤 Ntdll* 与 NtGetTickCount 等非服务导出。下标作为交叉核对值，不作唯一依据。
struct StubBaseline {
  std::vector<DWORD> rvas;
  std::map<DWORD, size_t> rva_to_index;
  static bool IsCandidate(const std::string& n) {
    if (n.compare(0, 2, "Zw") == 0) return true;
    if (n.compare(0, 2, "Nt") != 0 || n.compare(0, 5, "Ntdll") == 0) return false;
    return n != "NtGetTickCount";
  }
  void Build(const ExportTable& tab) {
    for (const auto& kv : tab.name_to_rva) if (IsCandidate(kv.first)) rvas.push_back(kv.second);
    std::sort(rvas.begin(), rvas.end());
    rvas.erase(std::unique(rvas.begin(), rvas.end()), rvas.end());  // Nt*/Zw* 同址去重
    for (size_t i = 0; i < rvas.size(); ++i) rva_to_index.emplace(rvas[i], i);
  }
};

// ------------------------------ 字节模式与推算 ------------------------------
// 入口 8 字节：4C 8B D1 | B8 <low> <high> 00 00
//   4C 8B D1     mov r10, rcx  （syscall 会破坏 rcx，参数 1 必须转存 r10）
//   B8           mov eax, imm32（eax 为内核 KiServiceTable 下标）
//   高 2 字节固定 00 00，低 2 字节为 SSN；高 2 字节非零或 SSN=0 均判失配。
constexpr uint8_t kStubOpcode[4] = {0x4C, 0x8B, 0xD1, 0xB8};
constexpr DWORD kStubStep = 0x20;       // Win10/11 x64 桩等距 32 字节
constexpr int kMaxNeighbors = 500;      // 与 Halo's Gate / Tartarus Gate 上限一致

bool MatchStubPattern(const uint8_t* p, DWORD& ssn) {
  if (std::memcmp(p, kStubOpcode, 4) != 0) return false;
  if (p[6] != 0x00 || p[7] != 0x00) return false;
  const DWORD v = static_cast<DWORD>(p[4]) | (static_cast<DWORD>(p[5]) << 8);
  if (v == 0 || v > 0xFFFF) return false;
  ssn = v;
  return true;
}

std::string HexBytes(const uint8_t* p, size_t n) {
  static const char* kHex = "0123456789ABCDEF"; std::string s; s.reserve(n * 2);
  for (size_t i = 0; i < n; ++i) { s.push_back(kHex[p[i] >> 4]); s.push_back(kHex[p[i] & 0x0F]); }
  return s;
}

// 目标 RVA 所在可执行节范围；邻居候选必须留在同一节内，修复上游越界读问题。
bool FindExecSection(const PeImage& pe, DWORD rva, DWORD& sec_start, DWORD& sec_end) {
  for (WORD i = 0; i < pe.num_sections; ++i) {
    const IMAGE_SECTION_HEADER& s = pe.sections[i];
    if ((s.Characteristics & IMAGE_SCN_MEM_EXECUTE) == 0) continue;
    const uint64_t len = s.VirtualSize > s.SizeOfRawData ? s.VirtualSize : s.SizeOfRawData;
    const uint64_t start = s.VirtualAddress;
    if (rva >= start && rva - start < len) {
      sec_start = s.VirtualAddress; sec_end = static_cast<DWORD>(start + len); return true;
    }
  }
  return false;
}

struct ResolveResult {
  DWORD target_rva = 0, ssn = 0;
  std::string method;        // "hellsgate" 或 "halosgate"
  bool hooked = false;
  std::string first8_hex;
  DWORD neighbor_rva = 0;    // 仅 Halo's Gate 填写
  DWORD neighbor_ssn = 0;
  int neighbor_idx = 0;
  int neighbor_dir = 0;      // +1 高地址（SSN 更大），-1 低地址（SSN 更小）
};

// 纯只读解析：Hell's Gate 入口匹配 -> Halo's Gate 邻居推算 -> 排序基线交叉核对。
ResolveResult ResolveSsn(const PeImage& mem, const ExportTable& tab,
                         const StubBaseline& base, const std::string& target, Logger& log) {
  ResolveResult r;
  auto it = tab.name_to_rva.find(target);
  if (it == tab.name_to_rva.end()) throw CliError(3, "E_VERIFY", "target export not found in ntdll: " + target);
  r.target_rva = it->second;
  const uint8_t* entry = RvaToPtr(mem, r.target_rva, 8);
  if (!entry) throw CliError(3, "E_VERIFY", "target export bytes out of image bounds");
  r.first8_hex = HexBytes(entry, 8);
  char rva_hex[16]; std::snprintf(rva_hex, sizeof(rva_hex), "%X", static_cast<unsigned int>(r.target_rva));
  log.Emit("INFO", "export.lookup", 0, "target=" + target + " rva=0x" + rva_hex);
  const auto base_it = base.rva_to_index.find(r.target_rva);

  if (MatchStubPattern(entry, r.ssn)) {
    // Hell's Gate 命中：入口 8 字节即包含完整 SSN，无需邻居扫描。
    r.method = "hellsgate"; r.hooked = false;
    log.Emit("INFO", "pattern.match", 0, "unhooked stub matched: " + r.first8_hex + " ssn=" + std::to_string(r.ssn), "", 8);
  } else {
    // 入口失配（E9/FF 25 跳板，或 +3 处被下钩）：转 Halo's Gate 邻居推算。
    r.hooked = true;
    log.Emit("WARN", "pattern.mismatch", 0, "entry pattern mismatch (hooked or layout changed): " + r.first8_hex,
             "E_VERIFY: stub opcode not matched", 8);
    DWORD sec_start = 0, sec_end = 0;
    if (!FindExecSection(mem, r.target_rva, sec_start, sec_end)) throw CliError(3, "E_VERIFY", "target RVA not in executable section");
    bool found = false;
    // 先高地址后低地址（TartarusGate 的 DOWN=+32 优先）；每步同时查两侧。
    for (int idx = 1; idx <= kMaxNeighbors && !found; ++idx) {
      const uint64_t offset = static_cast<uint64_t>(idx) * kStubStep;
      const DWORD cands[2] = {
          static_cast<DWORD>(r.target_rva + offset),                 // dir=+1
          offset <= r.target_rva ? static_cast<DWORD>(r.target_rva - offset) : 0u  // dir=-1
      };
      const int dirs[2] = {+1, -1};
      for (int k = 0; k < 2 && !found; ++k) {
        const DWORD cand = cands[k]; const int dir = dirs[k];
        if (cand == 0 || cand < sec_start || static_cast<uint64_t>(cand) + 8 > sec_end) continue;  // 节边界检查
        if (tab.rva_to_name.find(cand) == tab.rva_to_name.end()) continue;  // 非导出桩
        const uint8_t* cp = RvaToPtr(mem, cand, 8); DWORD neighbor_ssn = 0;
        if (!cp || !MatchStubPattern(cp, neighbor_ssn)) continue;  // 邻居也被 hook
        // 用有符号 64 位加减，避免上游 (high << 8) | low - idx 的借位与优先级问题。
        const int64_t inferred = static_cast<int64_t>(neighbor_ssn) + static_cast<int64_t>(dir) * idx;
        if (inferred <= 0 || inferred > 0xFFFF) continue;
        // 若排序基线同时覆盖目标与邻居，要求下标差等于 ±idx，排除非等距间距。
        if (base_it != base.rva_to_index.end()) {
          auto nb_it = base.rva_to_index.find(cand);
          if (nb_it != base.rva_to_index.end()) {
            const int64_t diff = static_cast<int64_t>(nb_it->second) - static_cast<int64_t>(base_it->second);
            if (diff != static_cast<int64_t>(dir) * idx) continue;
          }
        }
        r.method = "halosgate"; r.ssn = static_cast<DWORD>(inferred);
        r.neighbor_rva = cand; r.neighbor_ssn = neighbor_ssn;
        r.neighbor_idx = idx; r.neighbor_dir = dir; found = true;
        log.Emit("INFO", "halo.neighbor", 0,
                 "inferred SSN from neighbor idx=" + std::to_string(idx) +
                     " dir=" + (dir > 0 ? "+1" : "-1") +
                     " neighbor_ssn=" + std::to_string(neighbor_ssn) +
                     " ssn=" + std::to_string(r.ssn));
      }
    }
    // 放弃条件：±500 步内无干净导出邻居、间距不等距或推算越界。
    if (!found) throw CliError(3, "E_VERIFY",
                               "halosgate failed: no clean evenly-spaced export neighbor within 500 steps");
  }

  // 排序基线交叉核对：SysWhispers2/3 按 Zw* 地址排序取下标，须与桩 SSN 一致。
  if (base_it != base.rva_to_index.end() && base_it->second != r.ssn) {
    log.Emit("WARN", "ssn.crosscheck", 3,
             "SSN disagrees with sorted-export baseline: stub=" + std::to_string(r.ssn) +
                 " sorted=" + std::to_string(base_it->second));
    throw CliError(3, "E_VERIFY", "SSN conflicts with sorted-export baseline");
  }
  log.Emit("INFO", "ssn.crosscheck", 0,
           "baseline index=" + (base_it != base.rva_to_index.end()
                                    ? std::to_string(base_it->second) : "unavailable") +
               " stub ssn=" + std::to_string(r.ssn));
  return r;
}

// 只读打开 System32\ntdll.dll，按节表换算 RVA 并核对目标/邻居桩字节。
// 磁盘读取失败仅记 WARN（附加核验），不影响内存解析结论。
void CompareDiskStub(const std::wstring& path, const ResolveResult& r, Logger& log) {
  HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (h == INVALID_HANDLE_VALUE) {
    log.Emit("WARN", "disk.read", 0, "cannot open on-disk ntdll.dll; skipped", "E_PERM: disk ntdll open denied");
    return;
  }
  LARGE_INTEGER sz{};
  if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || sz.QuadPart > 64LL * 1024 * 1024) {
    CloseHandle(h); log.Emit("WARN", "disk.read", 0, "on-disk ntdll.dll size invalid; skipped"); return;
  }
  std::vector<uint8_t> buf(static_cast<size_t>(sz.QuadPart)); DWORD got = 0;
  const bool ok = ReadFile(h, buf.data(), static_cast<DWORD>(buf.size()), &got, nullptr) && got == buf.size();
  CloseHandle(h);
  if (!ok) { log.Emit("WARN", "disk.read", 0, "on-disk ntdll.dll read incomplete; skipped"); return; }
  PeImage disk; ParsePe(buf.data(), buf.size(), false, disk);
  const uint8_t* p = RvaToPtr(disk, r.target_rva, 8);
  if (!p) { log.Emit("WARN", "disk.compare", 0, "target RVA missing in on-disk image; skipped"); return; }
  DWORD disk_ssn = 0; const bool matched = MatchStubPattern(p, disk_ssn);
  log.Emit("INFO", "disk.read", 0, "on-disk ntdll.dll read and parsed", "", static_cast<long long>(buf.size()));
  log.Emit("INFO", "disk.compare", 0, "disk stub=" + HexBytes(p, 8) + " disk_ssn=" +
           (matched ? std::to_string(disk_ssn) : "unmatched") + " memory_ssn=" + std::to_string(r.ssn));
  // 磁盘原始桩是 hook 前的基准；推算结果与它不一致说明邻居推算或基线已失效。
  if (matched && disk_ssn != r.ssn) throw CliError(3, "E_VERIFY", "inferred SSN disagrees with on-disk ntdll stub");
}

void PrintUsage() {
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

}  // namespace

int main(int argc, char** argv) {
  Logger log;
  try {
    Config cfg = ParseArgs(argc, argv);
    if (cfg.help) {
      PrintUsage();
      log.Emit("INFO", "result.ok", 0, "help requested");
      return 0;
    }
    MergeConfig(cfg, log);
    if (cfg.selftest) log.Emit("INFO", "selftest.begin", 0, "read-only self-test started");

    // 仅从当前进程取已加载的 ntdll 基址，不调用 LoadLibraryW。
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll) throw CliError(3, "E_VERIFY", "ntdll.dll not present in current process");

    // 核对实际加载路径在 System32，排除进程目录被植入同名 DLL 的情形。
    wchar_t mod_path[MAX_PATH]{};
    const DWORD mod_len = GetModuleFileNameW(ntdll, mod_path, MAX_PATH);
    wchar_t sys_dir[MAX_PATH]{};
    const DWORD sys_len = GetSystemDirectoryW(sys_dir, MAX_PATH);
    if (mod_len == 0 || mod_len >= MAX_PATH || sys_len == 0 || sys_len >= MAX_PATH - 2 ||
        _wcsnicmp(mod_path, sys_dir, sys_len) != 0 || mod_path[sys_len] != L'\\') {
      log.Emit("ERROR", "module.reject", 3, "ntdll.dll loaded outside System32",
               "E_VERIFY: unexpected module path");
      throw CliError(3, "E_VERIFY", "ntdll.dll loaded outside System32");
    }
    log.Emit("INFO", "module.loaded", 0, "ntdll.dll verified in System32");

    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(reinterpret_cast<LPCVOID>(ntdll), &mbi, sizeof(mbi)) != sizeof(mbi) ||
        mbi.AllocationBase != reinterpret_cast<LPVOID>(ntdll) || mbi.RegionSize == 0) {
      throw CliError(3, "E_VERIFY", "VirtualQuery failed on ntdll base");
    }
    PeImage mem;
    ParsePe(reinterpret_cast<const uint8_t*>(ntdll), mbi.RegionSize, true, mem);
    ExportTable tab = ParseExports(mem);
    StubBaseline base;
    base.Build(tab);
    log.Emit("INFO", "export.parsed", 0,
             "export table parsed: names=" + std::to_string(tab.by_name.size()) +
                 " syscall_candidates=" + std::to_string(base.rvas.size()),
             "", static_cast<long long>(mem.export_size));

    ResolveResult r = ResolveSsn(mem, tab, base, cfg.target_function, log);
    std::wstring disk_path = std::wstring(sys_dir) + L"\\ntdll.dll";
    CompareDiskStub(disk_path, r, log);

    std::printf("target=%s rva=0x%X ssn=%u method=%s hooked=%d selftest=%d\n",
                cfg.target_function.c_str(), static_cast<unsigned int>(r.target_rva),
                static_cast<unsigned int>(r.ssn), r.method.c_str(),
                r.hooked ? 1 : 0, cfg.selftest ? 1 : 0);
    log.Emit("INFO", cfg.selftest ? "selftest.ok" : "result.ok", 0,
             "resolved: target=" + cfg.target_function +
                 " ssn=" + std::to_string(r.ssn) + " method=" + r.method);
    return 0;
  } catch (const CliError& e) {
    log.Emit("ERROR", "fatal", e.rc, e.what(), e.code + ": " + e.what());
    return e.rc;
  } catch (const std::exception& e) {
    log.Emit("ERROR", "fatal", 2, "unexpected exception",
             std::string("E_INTERNAL: ") + e.what());
    return 2;
  }
}
```
条件：仅在已授权隔离靶场、自有当前进程或自建测试虚拟机运行；`ntdll` 未被完全 hook 且保留 0x20 等距桩；不跨进程、不改页保护、不发起 syscall、不提交编译产物。
检测/噪声：进程读取 `ntdll` 导出表与代码页、按 ±0x20 步长扫描相邻桩属异常模式计算；与直接 syscall 检测合并判读，事件与字段见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /O2 /W4 SSN解析.cpp /link /MACHINE:X64 kernel32.lib`（MSVC 19.3x / VS 2022 x64 工具集，Windows SDK 10.0.22621；不提交 `.exe`/`.obj`）。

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
