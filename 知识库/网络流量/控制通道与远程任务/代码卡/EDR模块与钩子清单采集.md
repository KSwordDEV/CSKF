# EDR 用户态模块与钩子清单采集（R-C2X-254）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`wintrust.lib`、`crypt32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：Windows 10/11 x64 隔离虚拟机；用户态读取自有进程或管理员权限；目标进程非 PPL/受保护进程；只读、不改内存 ｜ 动作：`CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, <TARGET_PID>) → Module32FirstW/Module32NextW` 枚举模块路径、基址、大小 → `WinVerifyTrust` 记录签名者 → `GetModuleHandleW("ntdll.dll")` 解析 `IMAGE_DOS_HEADER`、`IMAGE_NT_HEADERS64`、`IMAGE_DIRECTORY_ENTRY_EXPORT` 定位 `Nt*`/`Zw*`/`Ldr*` 导出 → `ReadProcessMemory` 读取各导出前 16 字节，按 `E9`/`EB`/`FF 25` 跳转与 `mov r10, rcx; mov eax, imm32` 序言判疑似 inline hook → 输出 JSON/CSV 报告 ｜ 占位符：`<TARGET_PID>`、`<MODULE_NAME>`、`<REPORT_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-254 的完整可编译 C++17 单文件实现，源文件保存为 `EDR模块与钩子清单采集.cpp`（UTF-8 无 BOM）。程序只在**自备隔离靶场 VM** 中对**自有进程**做只读基线采集：用 `CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, <TARGET_PID>)` 与 `Module32FirstW`/`Module32NextW` 列出模块名、路径、加载基址与映像大小；用 `WinVerifyTrust` 与 `WTHelperGetProvCertFromChain` 记录 Authenticode 签名状态、签名者与是否微软签名；用本地 `GetModuleHandleW("ntdll.dll")` 解析 `IMAGE_DOS_HEADER` → `IMAGE_NT_HEADERS64` → `IMAGE_DIRECTORY_ENTRY_EXPORT` 得到 `Nt*`/`Zw*`/`Ldr*` 导出的 RVA，再对目标进程中 `ntdll.dll` 的对应地址用 `ReadProcessMemory` 只读前 16 字节，按 `E9`/`EB`/`FF 25` 跳转与 `4C 8B D1 B8`（`mov r10, rcx; mov eax, imm32`）序言差异标记疑似 inline hook；最后按 `<REPORT_PATH>` 后缀输出 JSON 或 CSV 报告。用途是让防守方与学习者理解**用户态模块清单与导出序言差异**这类观测数据的采集条件、字段含义与误报边界，不提供任何绕过或卸载能力。

只读约束：本程序只调用 `OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION)`、`ReadProcessMemory`、Toolhelp32 与 `WinVerifyTrust`；**不写目标内存、不调用 `VirtualProtect`/`WriteProcessMemory`、不卸载或恢复任何钩子、不注入线程、不加载额外 DLL、不联网、不访问注册表**。不针对第三方安全产品或生产主机实际部署，不采集真实凭据、令牌或外部服务信息；报告只落在隔离靶场受控目录，不提交入库。`<MODULE_NAME>` 只作为报告中的关注模块标记与筛选提示，不用于定位或干扰第三方产品；ntdll 导出序言基线采集固定针对目标进程内的 `ntdll.dll`。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../项目文档/写作规范.md)。观测层次与判据参照库内 [检测映射：用户态钩子与解除](../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md) 第 1–3 节与 [检测映射：Windows审计与Sysmon](../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)；`ERROR_PARTIAL_COPY`、`ERROR_ACCESS_DENIED`、`ERROR_BAD_LENGTH` 与 `WinVerifyTrust` 语义按 Windows SDK 文档核对，具体事件号与字段以目标 Windows 版本清单为准。

### 调用链关键约定与易错点

1. **快照与句柄权限面**。`CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, <TARGET_PID>)` 只枚举目标进程的 64 位模块；跨位数（32 位 WOW64 模块）需要 `TH32CS_SNAPMODULE32`，本卡不覆盖，因为 32 位 `ntdll.dll` 的 syscall 序言与导出 RVA 均不同。`OpenProcess` 只申请 `PROCESS_VM_READ`（`0x0010`）与 `PROCESS_QUERY_LIMITED_INFORMATION`（`0x1000`），不申请写或操作权限；对 PPL/受保护进程或系统关键进程，快照与 `OpenProcess` 通常返回 `ERROR_ACCESS_DENIED(5)`，此时以 `E_PERM`（退出 4）终止，不反复重试。`Module32FirstW` 前必须把 `MODULEENTRY32W.dwSize` 设为 `sizeof(MODULEENTRY32W)`，否则返回 `ERROR_BAD_LENGTH(24)`；把该错误与权限、参数错误分开记录，避免误判为“目标无模块”。

2. **导出 RVA 来源与目标地址计算**。`GetModuleHandleW("ntdll.dll")` 取**采集进程自身**加载的 ntdll，解析 `IMAGE_DOS_HEADER.e_lfanew` → `IMAGE_NT_HEADERS64.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT]` → `IMAGE_EXPORT_DIRECTORY` 的 `AddressOfFunctions`/`AddressOfNames`/`AddressOfNameOrdinals`，得到每个 `Nt*`/`Zw*`/`Ldr*` 导出 RVA 与“含 `System32` 路径”校验（防 DLL 搜索顺序劫持）。目标进程地址 = 目标模块清单中 `ntdll.dll` 的 `modBaseAddr` + 该 RVA。该算法仅在**同一台机器、同为 x64、同一 ntdll 版本**下成立，因为导出表 RVA 由目标进程内实际加载的 ntdll 决定；若目标加载了不同路径或不同版本的 ntdll（例如手工映射或重映射），计算结果不再有效，`ReadProcessMemory` 常返回 `ERROR_PARTIAL_COPY(299)` 或读出非预期字节，必须按“跳过”记录而不能当作钩子证据。转发导出（RVA 落在导出目录区间内）直接跳过。

3. **序言判据与误报边界**。Windows 10/11 x64 的 `Nt*`/`Zw*` 系统调用桩通常以 `4C 8B D1 B8 xx xx xx xx`（`mov r10, rcx; mov eax, imm32`）开头，`Zw*` 与同名 `Nt*` 一般指向同一地址。对 `Nt*`/`Zw*`：入口为 `E9`（rel32 近跳转）、`EB`（rel8 短跳转）、`FF 25`（rip 相对间接跳转）或 `CC`（`int 3`）判为 `suspected_inline_hook`；前 6 字节与 `4C 8B D1 B8` 不符亦判 `suspected_inline_hook`（`prologue_mismatch`）。对 `Ldr*` 导出：它们是没有固定 syscall 序言的普通 C 函数，只把入口 `E9`/`EB`/`FF 25` 记为 `jump_at_non_syscall_entry`（低置信线索），其余记 `not_checked`，避免把合法编译序言当成钩子。**安全产品自身的 inline hook 本身就会表现为 `E9`/`FF 25`，不能单凭该字节判恶意**；`PAGE_GUARD`、硬件断点、VEH、函数中间打补丁、入口写回原字节均不会留下 16 字节差异，故“无差异”不等于“无钩子”。更完整的节级比对与跳转目标归属需结合 pe-sieve 类工具，见上文检测映射第 3 节。

4. **Authenticode 签名与离线语义**。`WinVerifyTrust` 使用 `WINTRUST_ACTION_GENERIC_VERIFY_V2`，`fdwRevocationChecks = WTD_REVOKE_NONE`、`dwProvFlags = WTD_CACHE_ONLY_URL_RETRIEVAL`，避免在离线靶场触发吊销列表网络请求；`dwStateAction = WTD_STATEACTION_VERIFY` 后通过 `WTHelperProvDataFromStateData` → `WTHelperGetProvSignerFromChain` → `WTHelperGetProvCertFromChain` → `CertGetNameStringW(CERT_NAME_SIMPLE_DISPLAY_TYPE)` 取签名者主题，退出前用 `WTD_STATEACTION_CLOSE` 释放状态。`TRUST_E_NOSIGNATURE(0x800B0100)` 记为 `unsigned`，其余非成功码记为 `untrusted` 并保留数值码。`microsoft_signed` 只是对签名者主题的 `"Microsoft"` 子串启发式判断，用于生成“非微软签名模块清单”，不是完整的证书链策略判定；自签测试证书可被 `WinVerifyTrust` 判为 `untrusted`，此时签名者可能为空，属预期行为。

5. **只读失败按项跳过**。`ReadProcessMemory` 每次只读 16 字节；`ERROR_PARTIAL_COPY(299)`（跨位数、保护页或页边界）、`ERROR_ACCESS_DENIED(5)`、`ERROR_NOACCESS(998)` 或实际读取不足 16 字节时，向报告 `errors` 数组追加一条 `{stage, item, short_code, win32_error, detail}`、对应导出记 `verdict="skipped"`，继续扫描其余导出；同样，`WinVerifyTrust` 返回 `ERROR_ACCESS_DENIED(5)` 或 `ERROR_FILE_NOT_FOUND(2)` 时该模块签名记 `skipped` 并继续。只有顶层快照/打开进程失败、配置非法、本地 ntdll 解析失败或报告写失败才以非 0 退出。程序内无内存写、无钩子改动，因此不需要内存回滚。

6. **`--selftest` 只读自检**。仅做四层配置合并、`x64` 与页大小核对、本地 `ntdll.dll` 的 PE64 头与导出表解析、`<TARGET_PID>`/`<MODULE_NAME>`/`<REPORT_PATH>` 格式校验，向 `stdout` 打印 `selftest ok: ... no_process_open=1 no_memory_write=1`；**不调用 `OpenProcess`、`CreateToolhelp32Snapshot`、`ReadProcessMemory`、`WinVerifyTrust`，不写报告文件**。

## 配置、占位符与日志

只列本卡用到的占位符：`<TARGET_PID>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 第 2 节已有项；`<MODULE_NAME>`、`<REPORT_PATH>` 来自本卡需求行，按 D02 命名规则在本卡声明（跨卡复用前应先登记 D02 第 2 节并同步 D18 术语表）。未用占位符不列。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>`（D02 2.5） | uint32，默认 `1234`；十进制正整数，1–2147483647 且不为 4 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--target-pid` | 自有靶场进程 PID；运行前用 `Get-Process -Id <TARGET_PID>` 确认，避开系统进程与 PPL/受保护进程 |
| `<MODULE_NAME>`（本卡新增） | string，默认 `ntdll.dll`；1–64 字符 `[A-Za-z0-9._-]`，不含 `..` 与路径分隔符 | `module_name` | `CSKF_MODULE_NAME` | `CSKF_MODULE_NAME_DEFAULT` | `--module-name` | 报告中标记的关注模块名；只写入报告 `module_filter` 字段，不改变 ntdll 导出扫描目标 |
| `<REPORT_PATH>`（本卡新增） | path，默认 `./edr_baseline.json`；长度 ≤260 字符，无 `..` 段，父目录须存在，后缀 `.json` 或 `.csv` | `report_path` | `CSKF_REPORT_PATH` | `CSKF_REPORT_PATH_DEFAULT` | `--report-path` | 报告输出路径；后缀决定 JSON 或 CSV 格式；已存在文件以 `CREATE_ALWAYS` 覆盖 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 编译默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层对象，拒绝重复键与 `NaN/Infinity` |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤级别，低于该级别不写 |

本卡程序自有选项：`--selftest`（只读配置与本地 ntdll 导出表自检）、`--help`。合并顺序：命令行 > `CSKF_*` 环境变量（空值视为未设置）> JSON 字段 > 编译期默认宏。错误分类：未知/缺值参数、`<TARGET_PID>` 越界或为系统 PID、`<MODULE_NAME>`/`<REPORT_PATH>` 格式不符、`<LOG_LEVEL>` 非枚举、显式配置不存在或报告父目录不存在退出 1（`E_ARG`）；配置读取权限被拒或目标进程 `ERROR_ACCESS_DENIED` 退出 4（`E_PERM`）；JSON 语法/BOM/非 UTF-8/重复键/顶层非对象退出 3（`E_JSON`）；JSON 字段类型不符、环境变量 PID 非数字、本地 ntdll 非 PE64/不在 System32/导出目录缺失退出 3（`E_VERIFY`）；快照、打开进程、报告写入等其他系统错误退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "target_pid": 1234,
  "module_name": "ntdll.dll",
  "report_path": "./edr_baseline.json",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；JSON 按 RFC 8259 不支持注释与尾随逗号；默认配置不存在时跳过文件层并记 WARN。
检测/噪声：读取配置不产生进程访问或模块读取；`config.loaded` 只记合并后的 PID、关注模块名、报告路径与日志级别，不打印配置原文；未知字段只记字段名。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `edrscan`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.unknown_field`（WARN）、`config.default_missing`（WARN）、`config.loaded`、`ntdll.exports`（DEBUG）、`modules.enumerated`、`signature.checked`（DEBUG）、`export.scan`、`export.suspect`（DEBUG）、`export.skip`（WARN）、`report.written`、`selftest.ok`、`fatal`。日志为本程序自产记录，不是系统遥测；`bytes` 仅用于报告文件实际写入字节数，`msg` 不含签名者原文、模块路径清单或导出字节序列（前 16 字节十六进制仅写入报告）。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"edrscan","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: target_pid=1234 module=ntdll.dll report=./edr_baseline.json log_level=INFO"}
{"ts":"2026-12-23T08:00:00.126Z","level":"INFO","component":"edrscan","event":"modules.enumerated","session_id":"","task_id":"","rc":0,"msg":"modules enumerated: count=42"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"edrscan","event":"export.scan","session_id":"","task_id":"","rc":0,"msg":"export scan finished: checked=318 suspected_hooks=0 jump_only_hits=0 skipped=0"}
{"ts":"2026-12-23T08:00:00.145Z","level":"INFO","component":"edrscan","event":"report.written","session_id":"","task_id":"","rc":0,"msg":"report written: format=json","bytes":38512}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`signature.checked` 与 `export.suspect` 需 `--log-level DEBUG` 才出现。
检测/噪声：日志为本程序自产记录，不含真实主机、域名、令牌、凭据或密钥；实际系统侧可观测行为见「对应检测观测」。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；报告生成成功（含按项记录跳过的只读失败） |
| 1 | `E_ARG` | 未知参数或缺值；`<TARGET_PID>` 越界或为系统 PID 4；`<MODULE_NAME>`/`<REPORT_PATH>`/`--log-level` 格式不符；显式 `--config` 不存在；报告父目录不存在；`CreateToolhelp32Snapshot` 返回 `ERROR_INVALID_PARAMETER` |
| 2 | `E_INTERNAL` | `CreateToolhelp32Snapshot`、`OpenProcess`、`WriteFile` 或本地 `ntdll.dll` 加载失败（非权限）；`Module32FirstW` 非常见错误；未预期 C++ 异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型不符、环境变量 PID 非数字、本地 ntdll 非 PE64/不在 System32/导出目录异常、`MODULEENTRY32W.dwSize` 导致的 `ERROR_BAD_LENGTH(24)`、报告超 16 MiB（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件读取被拒；报告写入 `ERROR_ACCESS_DENIED(5)`；`CreateToolhelp32Snapshot` 或 `OpenProcess(PROCESS_VM_READ)` 返回 `ERROR_ACCESS_DENIED(5)`（PPL/受保护进程） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS EDR模块与钩子清单采集.cpp kernel32.lib wintrust.lib crypt32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `EDR模块与钩子清单采集.exe`，编译产物不提交）。

校验：`EDR模块与钩子清单采集.exe --selftest`（只读核对配置、x64 环境、本地 ntdll PE64 导出表与报告路径格式；期望 `stdout` 输出 `selftest ok: ... no_process_open=1 no_memory_write=1`、退出 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验）。

## 代码单元

源码按职责分为 15 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// EDR模块与钩子清单采集.cpp 第 n/15 段` 标注注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `EDR模块与钩子清单采集.cpp`。

### 1. 文件头、编译期开关、常量与受控错误

本段给出 `EDR模块与钩子清单采集.cpp` 的编译前提、头文件与链接库、匿名命名空间内的容量/错误码常量、`CardError` 受控异常类型与两个全局状态。`CardError` 把 D02 退出码与短码携带到 `main` 统一记日志；所有常量仅用于上限与错误码判定，不含真实地址、主机或凭据。

```cpp
// EDR模块与钩子清单采集.cpp 第 1/15 段：文件头、编译期开关、常量与受控错误
// EDR 用户态模块与钩子清单采集 —— R-C2X-254 源文件头（仅只读基线采集）。
// 用途：在自备隔离靶场 VM 对自有进程枚举模块、校验 Authenticode 签名、读取 ntdll 导出前 16 字节判疑似 inline hook，输出 JSON/CSV 报告。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--target-pid、--module-name、--report-path、--log-level、--selftest、--help。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、wintrust.lib、crypt32.lib、MSVC 19.3x x64。
// 输出：UTF-8 JSON 或 CSV 报告到 <REPORT_PATH>；stderr 上 D02 JSON Lines 日志；退出码 0–4。
// 只读约束：不写目标内存、不修改保护、不卸载钩子、不注入线程、不联网。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：PROCESS_QUERY_LIMITED_INFORMATION 等定义需要 >= 0x0601
#endif
#include <windows.h>
#include <tlhelp32.h>        // CreateToolhelp32Snapshot / MODULEENTRY32W / Module32FirstW/NextW
#include <wincrypt.h>        // CERT_NAME_SIMPLE_DISPLAY_TYPE / CertGetNameStringW
#include <wintrust.h>        // WinVerifyTrust / WINTRUST_DATA / WTHelper* 证书链辅助
#include <softpub.h>         // WINTRUST_ACTION_GENERIC_VERIFY_V2
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwctype>
#include <ctime>
#include <exception>
#include <string>
#include <vector>
#pragma comment(lib, "kernel32.lib")
#pragma comment(lib, "wintrust.lib")
#pragma comment(lib, "crypt32.lib")
namespace {
// 容量上限：配置 1 MiB 与默认宏对齐；报告 16 MiB 防失控写出；导出与模块数限制防异常膨胀。
constexpr DWORD kMaxCfgBytes = 1048576;
constexpr DWORD kMaxReportBytes = 16777216;
constexpr DWORD kMaxExports = 4096;
constexpr DWORD kMaxModules = 2048;
constexpr DWORD kMaxPathChars = 260;
constexpr int kHeadBytes = 16;  // 每个导出只读前 16 字节
// Win32 与 WinVerifyTrust 错误码：与需求行失败分支逐一对应。
constexpr DWORD kErrBadLength = ERROR_BAD_LENGTH;        // 24：MODULEENTRY32W.dwSize 不匹配
constexpr DWORD kErrPartialCopy = ERROR_PARTIAL_COPY;    // 299：跨位数或保护页导致部分复制
constexpr DWORD kErrAccessDenied = ERROR_ACCESS_DENIED;  // 5：PPL/受保护进程或文件拒绝访问
constexpr LONG kTrustNoSignature = static_cast<LONG>(0x800B0100L);  // TRUST_E_NOSIGNATURE
constexpr LONG kTrustFormUnknown = static_cast<LONG>(0x800B0003L);  // TRUST_E_SUBJECT_FORM_UNKNOWN
// CardError：受控错误；code 为 D02 退出码 0–4，shortCode 为第 5.2 节短码，detail 写入 fatal 日志 err 字段。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
int g_logLevel = 1;        // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
SYSTEM_INFO g_sysInfo{};   // 运行时由 GetSystemInfo 填充，用于 x64 与页大小核对
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，`kernel32.lib`/`wintrust.lib`/`crypt32.lib` 为系统库。
检测/噪声：无独立行为，随主流程触发；本段只有编译期声明与静态存储，不产生进程访问、模块读取或文件事件。

### 2. 日志级别、JSON Lines 输出与字符串辅助

本段实现 D02 第 4 节 `stderr` JSON Lines 输出与跨字符编码辅助：`levelOf` 解析级别名，`jsonEscape` 按 RFC 8259 转义消息，`toUtf8`/`toWide` 在 UTF-8 与 UTF-16 间转换，`utcNow` 生成 RFC 3339 UTC 毫秒时间戳，`emitLog` 按级别阈值写固定字段并按需附加 `err`/`bytes`，`winErr` 与 `hexBytes` 分别格式化 Win32 错误码与导出前导字节。

```cpp
// EDR模块与钩子清单采集.cpp 第 2/15 段：日志级别、JSON Lines 输出与字符串辅助
// levelOf：把级别名映射为 0..3 阈值；输入级别字符串，返回 -1 表示非法枚举，由配置校验归 E_ARG。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义 JSON 字符串内容，不含外层引号；UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// toUtf8：把 UTF-16 宽字符串转为 UTF-8；输入模块路径或签名者主题，转换失败返回空串。
std::string toUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    // 先查询所需 UTF-8 字节数（含结尾 NUL）
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, &s[0], n, nullptr, nullptr);
    // 去掉结尾 NUL，保留纯文本
    s.resize(static_cast<size_t>(n - 1));
    return s;
}
// toWide：把 ANSI 代码页命令行/配置字符串转为 UTF-16 供 Win32 宽字符 API 使用，失败返回空 wstring。
std::wstring toWide(const char* s) {
    if (!s || !*s) return {};
    int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
// utcNow：取系统时钟生成 YYYY-MM-DDTHH:MM:SS.mmmZ 的 UTC 毫秒时间戳，gmtime_s 失败概率极低故不设回退。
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
// emitLog：按 D02 第 4 节输出单行 JSON Lines 到 stderr；输入级别、事件、rc、msg 与可选 err/bytes，无返回值。
// 失败分支：低于阈值直接返回；msg 截断到 256 字符；写失败不影响退出码；session_id/task_id 恒空串，不新增扩展字段。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    if (lvl < g_logLevel) return;  // 阈值过滤：低于当前级别的消息直接丢弃
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"edrscan\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());  // 写 stderr，失败不改变流程
    std::fflush(stderr);
}
// winErr：把 Win32 错误码格式化为固定英文文本，避免 FormatMessage 本地化差异。
std::string winErr(DWORD e) {
    char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// hexBytes：把前导字节缓冲转为小写十六进制字符串，用于报告中的 head_hex 字段。
std::string hexBytes(const BYTE* p, int n) {
    static const char* kDigits = "0123456789abcdef";
    std::string out;
    out.reserve(static_cast<size_t>(n) * 2);
    for (int i = 0; i < n; ++i) {
        // 每个字节输出两位十六进制，保持固定 32 字符便于前后基线比对
        out += kDigits[p[i] >> 4]; out += kDigits[p[i] & 0x0F];
    }
    return out;
}
```
条件：见卡头前提；本段另需 `stderr` 可写；`emitLog` 写失败不改变程序退出码，日志不含签名者原文与导出字节序列。
检测/噪声：无独立行为，随各阶段触发；日志为本程序自产记录而非系统遥测，重定向到文件时由调用方 shell 创建与写入。

### 3. UTF-8 校验、十进制解析与用法文本

本段提供配置加载前的三个纯内存辅助：`validUtf8` 按 RFC 3629 拒绝非法 UTF-8，`parseU32` 逐字符解析十进制无符号整数并防溢出，`usage` 输出命令行用法与 D02 四层优先级说明。

```cpp
// EDR模块与钩子清单采集.cpp 第 3/15 段：UTF-8 校验、十进制解析与用法文本
// validUtf8：按 RFC 3629 校验字节串是否为合法 UTF-8；输入配置文本，返回 false 表示截断、续字节非法、过长编码、越界或代理码点。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接跳过
        // 按首字节高位确定 2/3/4 字节序列长度，其余首字节模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;  // 剩余字节不足或首字节非法
        unsigned int cp = c & (0x7F >> n);         // 取首字节低位有效位作为码点初值
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;  // 续字节必须形如 10xxxxxx
            cp = (cp << 6) | (d & 0x3F);           // 拼入续字节低 6 位
        }
        // 拒绝过长编码、超过 U+10FFFF 与 D800..DFFF 代理区码点
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;  // 前移一个完整码点
    }
    return true;
}
// parseU32：逐字符解析无符号十进制整数并写入 out；空串、非数字或超过 UINT32_MAX 返回 false。
// 用于 --target-pid、CSKF_TARGET_PID 与 JSON target_pid，避免 strtoul 的 errno 语义差异。
bool parseU32(const char* s, UINT32& out) {
    if (!s || !*s) return false;
    UINT64 v = 0;
    for (const char* p = s; *p; ++p) {
        // 拒绝任何非十进制数字字符（含负号、空白与小数点）
        if (*p < '0' || *p > '9') return false;
        UINT64 d = static_cast<UINT64>(*p - '0');
        if (v > (UINT32_MAX - d) / 10) return false;  // 乘法前检查 32 位溢出
        v = v * 10 + d;
    }
    out = static_cast<UINT32>(v);
    return true;
}
// usage：向 stdout 打印本卡命令行用法与四层配置优先级，无输入/返回值。
void usage() {
    std::printf("EDR module and hook baseline collector (R-C2X-254, read-only, lab VM only)\n"
                "  --config <file>        JSON config (D02: CLI > env > JSON > macro)\n"
                "  --target-pid <pid>     own lab process PID (D02 <TARGET_PID>)\n"
                "  --module-name <name>   focus module name for report (<MODULE_NAME>)\n"
                "  --report-path <path>   output .json or .csv report (<REPORT_PATH>)\n"
                "  --log-level <L>        DEBUG|INFO|WARN|ERROR\n"
                "  --selftest             read-only config/PE check; no process access, no report write\n"
                "  --help                 print this message\n");
}
```
条件：见卡头前提；本段为纯内存解析，输入已由 `loadConfig` 限制在 1 MiB 内并排除 UTF-8 BOM。
检测/噪声：无独立行为，随主流程（配置合并）触发；不产生进程访问、模块读取或报告写事件。

### 4. 最小严格 JSON 对象解析器

本段以 `MiniJson` 实现 RFC 8259 子集的单遍递归下降解析，只提取 `target_pid`、`module_name`、`report_path`、`log_level` 四个字段，其余字段仅做语法校验；构造时传入配置文本引用，`parse()` 返回是否完整消费。重复键归 `E_JSON`，字段类型不符通过 `badType` 交由上层归 `E_VERIFY`。

```cpp
// EDR模块与钩子清单采集.cpp 第 4/15 段：最小严格 JSON 对象解析器
// MiniJson：仅标准库的最小严格 JSON 校验器；s 为配置文本引用，p 为解析游标，depth 限制嵌套防栈耗尽。
// hasPid/hasModule/hasReport/hasLevel 标记本卡四字段是否出现；badType 标记目标字段类型不符（归 E_VERIFY）。
// unknownKeys 记录未知字段名，供调用方按 D02 3.2 记一次 WARN（不打印字段值）。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    bool badType = false, hasPid = false, hasModule = false, hasReport = false, hasLevel = false;
    UINT32 pid = 0;
    std::string moduleName, reportPath, level;
    std::vector<std::string> unknownKeys;
    explicit MiniJson(const std::string& t) : s(t) {}
    // ws：跳过 JSON 允许的空白字符，不改变其他字符。
    void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
    // lit：在游标处匹配 true/false/null 字面量，成功时前移并返回 true。
    bool lit(const char* v) { size_t n = std::strlen(v); if (s.compare(p, n, v)) return false; p += n; return true; }
    // hex4：读取 4 位十六进制码元写入 out；字符非法或剩余不足返回 false。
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
    // appendUtf8：把 \uXXXX 解码出的码点按 1–4 字节 UTF-8 追加到 out，无返回值。
    static void appendUtf8(std::string& o, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
    // parseString：解析双引号起始的 JSON 字符串并解码转义写入 out，失败返回 false。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // 原始控制字符在 JSON 字符串中非法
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
                    if (cp >= 0xD800 && cp <= 0xDBFF) {  // 高代理必须紧跟低代理
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2; unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;  // 孤立低代理非法
                    appendUtf8(out, cp);
                    break;
                }
                default: return false;
            }
        }
        return false;  // 未遇到闭合引号
    }
    // digits：消费至少一位十进制数字并返回是否成功，供数值词法复用。
    bool digits() {
        if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
        while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        return true;
    }
    // parseNumber：按 RFC 8259 校验负号、整数、小数与指数语法；只校验词法，不转数值。
    bool parseNumber() {
        if (p < s.size() && s[p] == '-') ++p;
        if (p < s.size() && s[p] == '0') ++p;
        else if (!digits()) return false;  // 禁止前导零
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        return true;
    }
    // parseValue：解析并校验任意 JSON 值；对象分支拒绝重复键并提取本卡四字段，失败返回 false。
    bool parseValue() {
        if (++depth > 64) return false;  // 限制嵌套深度防栈耗尽
        ws(); bool ok = false;
        if (p < s.size()) {
            char c = s[p]; std::string tmp;
            if (c == '{') {
                ++p; ws(); std::vector<std::string> keys; ok = true;
                if (p < s.size() && s[p] == '}') ++p;
                else for (;;) {
                    std::string key;
                    ws(); if (!parseString(key) ||
                              std::find(keys.begin(), keys.end(), key) != keys.end()) { ok = false; break; }
                    keys.push_back(key); ws();
                    if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                    ws();
                    if (key == "target_pid") {
                        hasPid = true; size_t start = p;
                        if (!parseNumber()) { ok = false; break; }
                        // 非纯十进制整数（小数/指数/负数/溢出）按类型不符归 E_VERIFY
                        if (!parseU32(s.substr(start, p - start).c_str(), pid)) badType = true;
                    } else if (key == "module_name" || key == "report_path" || key == "log_level") {
                        std::string* slot = key == "module_name" ? &moduleName :
                                            key == "report_path" ? &reportPath : &level;
                        if (key == "module_name") hasModule = true;
                        else if (key == "report_path") hasReport = true;
                        else hasLevel = true;
                        if (p < s.size() && s[p] == '"') {
                            if (!parseString(*slot)) { ok = false; break; }
                        } else {
                            // 非字符串值仍须完成语法校验，才能区分语法错误与类型错误
                            badType = true; if (!parseValue()) { ok = false; break; }
                        }
                    } else {
                        unknownKeys.push_back(key);  // 未知字段只记键名，不打印值
                        if (!parseValue()) { ok = false; break; }
                    }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == '}') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '[') {
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == ']') ++p;
                else for (;;) {
                    if (!parseValue()) { ok = false; break; }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == ']') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '"') ok = parseString(tmp);
            else if (c == 't') ok = lit("true");
            else if (c == 'f') ok = lit("false");
            else if (c == 'n') ok = lit("null");
            else ok = parseNumber();
        }
        --depth;
        return ok;
    }
    // parse：整个配置的入口；先跳空白再解析顶层值，要求游标最终位于文本末尾。
    bool parse() { ws(); return parseValue() && (ws(), p == s.size()); }
};
```
条件：见卡头前提；本段另需输入文本已通过 BOM 与 UTF-8 校验且不超过 1 MiB；`MiniJson` 持有文本引用，调用期间文本必须保持有效。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生文件、进程或模块事件。

### 5. 选项结构、命令行解析与报告路径校验

本段定义 `Options`（命令行显式值）、`Config`（合并并校验后的运行配置），实现 `parseArgs` 逐项解析参数，并在 `validateReportPath`/`parentDirExists` 中约束 `<REPORT_PATH>` 的长度、长度上限、无 `..` 段、`.json`/`.csv` 后缀与父目录存在性。范围校验集中在合并后执行，保证四层来源口径一致。

```cpp
// EDR模块与钩子清单采集.cpp 第 5/15 段：选项结构、命令行解析与报告路径校验
// Options：合并前的命令行显式值；各 cli* 标记用于区分命令行覆盖与下层配置。
// explicitConfig 标记显式配置路径，决定文件缺失时能否静默跳过（D02 3.2）。
struct Options {
    std::string configPath, logLevel, moduleName, reportPath;
    bool explicitConfig = false, cliLogLevel = false, cliModule = false, cliReport = false;
    bool cliPid = false, selftest = false;
    UINT32 targetPid = 0;
};
// Config：合并四层来源并校验后的运行配置；configLoaded 标记是否读取了 JSON 文件层。
struct Config {
    UINT32 targetPid = 1234;
    std::string moduleName = "ntdll.dll", reportPath = "./edr_baseline.json", logLevel = "INFO";
    std::string configPath = "./cskf.json";
    bool configLoaded = false, reportIsCsv = false;
};
// parseArgs：顺序扫描 argv 返回 Options；未知参数、缺值或 PID 非十进制整数抛 CardError(1,"E_ARG")。
// --help 直接打印用法并退出 0；取值格式与范围校验留给 loadConfig 的合并后阶段。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // need lambda 捕获 i，负责取下一参数并在缺值时抛 E_ARG
        auto need = [&](const char* name) -> const char* {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(name) + " requires a value");
            return argv[++i];
        };
        if (a == "--help") { usage(); std::exit(0); }
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.cliLogLevel = true; }
        else if (a == "--module-name") { o.moduleName = need("--module-name"); o.cliModule = true; }
        else if (a == "--report-path") { o.reportPath = need("--report-path"); o.cliReport = true; }
        else if (a == "--target-pid") {
            // PID 由 parseU32 严格解析，拒绝负号、空白与超 32 位值
            if (!parseU32(need("--target-pid"), o.targetPid))
                throw CardError(1, "E_ARG", "--target-pid must be an unsigned decimal integer");
            o.cliPid = true;
        } else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    return o;
}
// validateReportPath：校验报告路径长度、字符集、无 .. 段与 .json/.csv 后缀；输出 isCsv，返回是否合法。
bool validateReportPath(const std::string& p, bool& isCsv) {
    if (p.empty() || p.size() > kMaxPathChars) return false;
    for (unsigned char c : p) if (c < 0x20 || c == 0x7F) return false;  // 拒绝控制字符
    if (p.back() == ' ' || p.back() == '.') return false;  // 避免 Windows 路径尾随空格/点规范化歧义
    // 同时支持 / 与 \ 分隔符，逐段拒绝 .. 以符合 D02 路径不越出工作目录的约束
    size_t start = 0;
    for (size_t i = 0; i <= p.size(); ++i) {
        if (i == p.size() || p[i] == '/' || p[i] == '\\') {
            if (i - start == 2 && p[start] == '.' && p[start + 1] == '.') return false;
            start = i + 1;
        }
    }
    std::string lower = p;
    std::transform(lower.begin(), lower.end(), lower.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    // 后缀决定报告格式，避免用扩展名推断失败后写出不可解析内容
    if (lower.size() >= 5 && lower.compare(lower.size() - 5, 5, ".json") == 0) { isCsv = false; return true; }
    if (lower.size() >= 4 && lower.compare(lower.size() - 4, 4, ".csv") == 0) { isCsv = true; return true; }
    return false;
}
// parentDirExists：核对报告父目录已存在；输入为已转为 UTF-16 的报告路径，返回布尔值。
// 仅文件名时父目录即当前工作目录；不负责创建目录，避免隐式改动靶场文件系统。
bool parentDirExists(const std::wstring& w) {
    size_t pos = w.find_last_of(L"\\/");
    if (pos == std::wstring::npos || pos == 0) return true;
    DWORD attr = GetFileAttributesW(w.substr(0, pos).c_str());
    return attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_DIRECTORY);
}
```
条件：见卡头前提；本段只解析 argv 与路径字符串，不打开文件、不访问进程；`<REPORT_PATH>` 父目录须预先创建。
检测/噪声：无独立行为，随主流程（配置合并）触发；`--help` 打印用法后退出 0，不产生系统遥测。

### 6. 四层配置读取、合并与最终校验

本段定义五个编译期默认宏并实现 `loadConfig`：按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并 `<TARGET_PID>`、`<MODULE_NAME>`、`<REPORT_PATH>`、`<LOG_LEVEL>`；读取 JSON 时执行 1 MiB 上限、BOM/UTF-8/重复键/尾随内容校验；合并后校验 PID 范围、模块名字符集、报告路径与日志级别，并设置 `g_logLevel`、输出 `config.loaded`。

```cpp
// EDR模块与钩子清单采集.cpp 第 6/15 段：四层配置读取、合并与最终校验
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234
#endif
#ifndef CSKF_MODULE_NAME_DEFAULT
#define CSKF_MODULE_NAME_DEFAULT "ntdll.dll"
#endif
#ifndef CSKF_REPORT_PATH_DEFAULT
#define CSKF_REPORT_PATH_DEFAULT "./edr_baseline.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
// loadConfig：完成 D02 四层配置合并与校验，返回最终 Config；失败按来源抛 CardError。
// 失败分支：显式配置缺失 E_ARG(1)、读取拒绝访问 E_PERM(4)、其他读取失败 E_INTERNAL(2)、
// JSON 语法/编码错误 E_JSON(3)、字段类型不符或环境变量 PID 非法 E_VERIFY(3)、合并后取值非法 E_ARG(1)。
Config loadConfig(const Options& o) {
    const char* envCfg = std::getenv("CSKF_CONFIG");
    bool explicitCfg = o.explicitConfig || (envCfg && *envCfg);
    std::wstring cfgPath = !o.configPath.empty() ? toWide(o.configPath.c_str()) :
        (envCfg && *envCfg) ? toWide(envCfg) : toWide(CSKF_CONFIG_DEFAULT);
    if (cfgPath.empty()) throw CardError(1, "E_ARG", "config path conversion failed");
    std::string text;  // 存活至 MiniJson 解析结束
    // 以只读共享方式打开配置文件；句柄在所有分支中关闭
    HANDLE h = CreateFileW(cfgPath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitCfg) throw CardError(1, "E_ARG", "explicit --config not found");
            emitLog(2, "WARN", "config.default_missing", 1, "default config missing; skipped", winErr(e).c_str());
        } else if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        else throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    } else {
        BYTE buf[4096]; DWORD got = 0;
        for (;;) {
            // 分块读取，避免一次性按文件大小分配大缓冲
            if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
                DWORD e = GetLastError(); CloseHandle(h);
                throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                                e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                                "config read failed: " + winErr(e));
            }
            if (got == 0) break;
            if (text.size() + got > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
            text.append(reinterpret_cast<const char*>(buf), got);
        }
        CloseHandle(h);
    }
    MiniJson j(text);
    if (!text.empty()) {
        // 拒绝 UTF-8 BOM、非法 UTF-8 与任何 RFC 8259 语法错误
        if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
            static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
            throw CardError(3, "E_JSON", "config has UTF-8 BOM");
        if (!validUtf8(text)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
        if (!j.parse()) throw CardError(3, "E_JSON", "invalid JSON config");
        if (j.badType) throw CardError(3, "E_VERIFY", "config field type mismatch");
    }
    // 合并字符串字段：命令行 > CSKF_* 环境变量（非空）> JSON 字段 > 编译期默认宏
    auto mergeStr = [&](const char* field, const std::string& cli, bool cliSet,
                        bool jsonHas, const std::string& jsonVal, const char* def) -> std::string {
        if (cliSet) return cli;
        std::string envName = std::string("CSKF_") + field;
        std::transform(envName.begin(), envName.end(), envName.begin(),
                       [](unsigned char c) { return static_cast<char>(std::toupper(c)); });
        const char* env = std::getenv(envName.c_str());
        if (env && *env) return env;
        return jsonHas ? jsonVal : std::string(def);
    };
    UINT32 pid = CSKF_TARGET_PID_DEFAULT;
    if (o.cliPid) pid = o.targetPid;
    else {
        const char* env = std::getenv("CSKF_TARGET_PID");
        if (env && *env) {
            if (!parseU32(env, pid)) throw CardError(3, "E_VERIFY", "CSKF_TARGET_PID is not a uint32");
        } else if (j.hasPid) pid = j.pid;
    }
    std::string module = mergeStr("module_name", o.moduleName, o.cliModule,
                                  j.hasModule, j.moduleName, CSKF_MODULE_NAME_DEFAULT);
    std::string report = mergeStr("report_path", o.reportPath, o.cliReport,
                                  j.hasReport, j.reportPath, CSKF_REPORT_PATH_DEFAULT);
    std::string level = mergeStr("log_level", o.logLevel, o.cliLogLevel,
                                 j.hasLevel, j.level, CSKF_LOG_LEVEL_DEFAULT);
    // 最终校验：PID 避开 0/4 系统进程，模块名限字符集，报告路径格式与父目录，日志级别枚举
    if (pid == 0 || pid == 4 || pid > 2147483647)
        throw CardError(1, "E_ARG", "target_pid out of range or system PID");
    if (module.empty() || module.size() > 64 || module.find("..") != std::string::npos)
        throw CardError(1, "E_ARG", "module_name invalid");
    for (unsigned char c : module)
        if (!std::isalnum(c) && c != '.' && c != '_' && c != '-')
            throw CardError(1, "E_ARG", "module_name contains illegal character");
    bool isCsv = false;
    if (!validateReportPath(report, isCsv)) throw CardError(1, "E_ARG", "report_path invalid");
    std::wstring reportWide = toWide(report.c_str());
    if (reportWide.empty() || !parentDirExists(reportWide))
        throw CardError(1, "E_ARG", "report parent directory missing");
    int lvl = levelOf(level.c_str());
    if (lvl < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    g_logLevel = lvl;  // 校验通过后才设置日志阈值，之前的 WARN 仍可见
    for (const auto& k : j.unknownKeys)
        emitLog(2, "WARN", "config.unknown_field", 0, "unknown config field ignored: " + k);
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: target_pid=" + std::to_string(pid) + " module=" + module +
            " report=" + report + " log_level=" + level);
    return Config{pid, module, report, level, std::string(CSKF_CONFIG_DEFAULT),
                  !text.empty(), isCsv};
}
```
条件：见卡头前提；配置路径与报告路径仅使用隔离靶场相对路径示例，合并过程只读环境与配置文件，不修改全局环境变量。
检测/噪声：读取配置文件会在主机侧产生文件访问；`config.unknown_field` 只含字段名不输出值；`config.loaded` 不含令牌、凭据或模块路径清单。

### 7. 报告数据结构与错误记录辅助

本段定义 `ModuleRecord`、`ExportRecord`、`ScanError` 与 `ReportData` 四个聚合结构，分别承载模块清单、导出前导字节判定、只读失败项与汇总计数；`pushError` 统一把失败分支记录进 `errors` 数组并写 `WARN` 日志，保证“只读失败按项跳过”不中断整卡采集。

```cpp
// EDR模块与钩子清单采集.cpp 第 7/15 段：报告数据结构与错误记录辅助
// ModuleRecord：单个模块的路径、加载基址、映像大小与 Authenticode 签名结果。
struct ModuleRecord {
    std::wstring name, path;
    ULONG_PTR base = 0;
    DWORD size = 0;
    std::string sigStatus = "skipped";      // trusted | unsigned | untrusted | skipped
    std::string signer;                     // 签名者主题 UTF-8 文本，未签名或无签名者时为空
    std::string microsoftSigned = "false";  // 签名者主题含 Microsoft 的启发式标记
    DWORD sigCode = 0;                      // WinVerifyTrust 非成功返回码（HRESULT 转 DWORD）
};
// ExportRecord：单个 ntdll 导出的 RVA、目标地址、前 16 字节与判定结论。
struct ExportRecord {
    std::string name, mode, verdict, reason, headHex;
    DWORD rva = 0;
    ULONG_PTR address = 0;
};
// ScanError：只读失败分支的一条跳过记录，保留 Win32 错误码便于基线差异分析。
struct ScanError {
    std::string stage, item, shortCode, detail;
    DWORD win32 = 0;
};
// ReportData：整份报告的聚合缓冲与汇总计数；nonMicrosoft 统计非微软签名与未签名模块。
struct ReportData {
    DWORD pid = 0;
    std::wstring moduleFilter;
    std::wstring ntdllPath;
    std::vector<ModuleRecord> modules;
    std::vector<ExportRecord> exports;
    std::vector<ScanError> errors;
    DWORD suspectedHooks = 0, jumpOnlyHits = 0, skippedExports = 0, nonMicrosoft = 0;
};
// pushError：把一次只读失败追加到 rep.errors 并写一条 WARN 日志；输入阶段、条目、短码、Win32 错误码与说明。
// 统一入口保证 JSON/CSV 报告都能反映被跳过的项，避免把“读不到”误当成“无钩子”。
void pushError(ReportData& rep, const char* stage, const std::string& item,
               const char* shortCode, DWORD win32, const std::string& detail) {
    // 记录原始 Win32 错误码与短码，供报告消费者按 ERROR_PARTIAL_COPY(299) 等分支归类
    rep.errors.push_back(ScanError{stage, item, shortCode, detail, win32});
    emitLog(2, "WARN", "export.skip", 0,
            std::string(stage) + " skipped: " + shortCode + " (" + winErr(win32) + ")",
            (std::string(shortCode) + ": " + detail).c_str());
}
// csvEscape：按 RFC 4180 转义 CSV 单元格，含逗号、引号或换行时加双引号并加倍内部引号。
std::string csvEscape(const std::string& s) {
    // 仅必要时加引号，保证报告可直接用表格工具打开且列数稳定
    if (s.find_first_of(",\"\r\n") == std::string::npos) return s;
    std::string out = "\"";
    for (char c : s) { if (c == '"') out += "\"\""; else out += c; }
    out += '"';
    return out;
}
```
条件：见卡头前提；本段仅为内存结构定义与纯字符串辅助，不调用系统 API。
检测/噪声：无独立行为，随主流程（模块枚举、签名校验、导出扫描的失败分支）触发；`pushError` 写程序自产 WARN 日志，不含导出字节或签名者原文。

### 8. Toolhelp32 模块路径、基址与大小枚举

本段用 `CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, <TARGET_PID>)` 建立 64 位模块快照，先设 `MODULEENTRY32W.dwSize` 再调用 `Module32FirstW`/`Module32NextW` 逐项记录 `szModule`、`szExePath`、`modBaseAddr`、`modBaseSize`。顶层失败按 `ERROR_ACCESS_DENIED(5)`、`ERROR_BAD_LENGTH(24)`、`ERROR_INVALID_PARAMETER(87)` 分流，遍历中途的单项错误记录跳过。

```cpp
// EDR模块与钩子清单采集.cpp 第 8/15 段：Toolhelp32 模块快照与枚举
// enumerateModules：枚举目标进程 64 位模块路径、基址与大小写入 rep.modules；输入 pid 与报告缓冲。
// 失败分支：ERROR_ACCESS_DENIED(5) 归 E_PERM(4)、ERROR_INVALID_PARAMETER(87) 归 E_ARG(1)、
// MODULEENTRY32W.dwSize 不匹配导致的 ERROR_BAD_LENGTH(24) 归 E_VERIFY(3)、其余归 E_INTERNAL(2)。
void enumerateModules(DWORD pid, ReportData& rep) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, pid);
    if (snap == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == kErrAccessDenied)
            throw CardError(4, "E_PERM", "CreateToolhelp32Snapshot denied (PPL/protected process): " + winErr(e));
        if (e == ERROR_INVALID_PARAMETER)
            throw CardError(1, "E_ARG", "invalid target PID for snapshot: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "CreateToolhelp32Snapshot failed: " + winErr(e));
    }
    MODULEENTRY32W me{};
    me.dwSize = sizeof(me);  // 必须在 Module32FirstW 前设置，否则返回 ERROR_BAD_LENGTH(24)
    if (!Module32FirstW(snap, &me)) {
        DWORD e = GetLastError(); CloseHandle(snap);
        if (e == kErrBadLength) throw CardError(3, "E_VERIFY", "MODULEENTRY32W.dwSize mismatch: " + winErr(e));
        if (e == kErrAccessDenied) throw CardError(4, "E_PERM", "module enumeration denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "Module32FirstW failed: " + winErr(e));
    }
    for (;;) {
        // 逐项复制模块元数据；不读取模块内存，只保留路径与加载范围
        ModuleRecord rec;
        rec.name = me.szModule;
        rec.path = me.szExePath;
        rec.base = reinterpret_cast<ULONG_PTR>(me.modBaseAddr);
        rec.size = me.modBaseSize;
        if (rep.modules.size() < kMaxModules) rep.modules.push_back(std::move(rec));
        else pushError(rep, "module.enum", toUtf8(me.szModule), "E_INTERNAL", 0, "module count exceeded cap");
        // 每次推进前清空 LastError，以区分 ERROR_NO_MORE_FILES 与真实遍历失败
        SetLastError(ERROR_SUCCESS);
        if (!Module32NextW(snap, &me)) {
            DWORD e = GetLastError();
            if (e == ERROR_NO_MORE_FILES) break;  // 正常结束
            pushError(rep, "module.enum", toUtf8(me.szModule),
                      e == kErrAccessDenied ? "E_PERM" : "E_INTERNAL", e,
                      "Module32NextW failed; enumeration stopped");
            break;
        }
    }
    CloseHandle(snap);  // 快照句柄在所有分支统一释放
    emitLog(1, "INFO", "modules.enumerated", 0,
            "modules enumerated: count=" + std::to_string(rep.modules.size()));
}
```
条件：见卡头前提；本段另需目标 PID 存在且允许 `TH32CS_SNAPMODULE` 快照读取；只枚举 64 位模块，不覆盖 WOW64 32 位模块。
检测/噪声：`CreateToolhelp32Snapshot` 在目标进程上产生进程句柄访问与模块枚举观测（可被 EDR 记为进程信息读取）；若目标为安全产品进程，可能触发模块清单读取告警。

### 9. Authenticode 签名状态与签名者采集

本段实现 `isMicrosoftSigner` 主题启发式判断与 `verifySignature`：对每个模块磁盘路径调用 `WinVerifyTrust(WINTRUST_ACTION_GENERIC_VERIFY_V2)`，以 `WTD_REVOKE_NONE` 与 `WTD_CACHE_ONLY_URL_RETRIEVAL` 保持离线只读；成功时经 `WTHelper*` 与 `CertGetNameStringW` 提取签名者主题，退出前以 `WTD_STATEACTION_CLOSE` 释放状态。无签名、不可信与读取被拒分别记录，不终止采集。

```cpp
// EDR模块与钩子清单采集.cpp 第 9/15 段：Authenticode 签名状态与签名者采集
// isMicrosoftSigner：对签名者主题做 "Microsoft" 子串启发式判断，返回布尔值；仅用于生成非微软签名清单。
bool isMicrosoftSigner(const std::string& subject) {
    std::string lower = subject;
    std::transform(lower.begin(), lower.end(), lower.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return lower.find("microsoft") != std::string::npos;
}
// verifySignature：对单个模块路径调用 WinVerifyTrust 并提取签名者主题，写入 rec 与 rep 汇总。
// 输入模块路径与 ModuleRecord&；失败分支：无签名标 unsigned，其他错误标 untrusted，文件读取被拒标 skipped 并记 pushError。
void verifySignature(const std::wstring& path, ModuleRecord& rec, ReportData& rep) {
    WINTRUST_FILE_INFO fileInfo{};
    fileInfo.cbStruct = sizeof(fileInfo);
    fileInfo.pcwszFilePath = path.c_str();  // 指向模块磁盘路径，由 WinVerifyTrust 只读打开
    WINTRUST_DATA wtData{};
    wtData.cbStruct = sizeof(wtData);
    wtData.dwUIChoice = WTD_UI_NONE;
    wtData.fdwRevocationChecks = WTD_REVOKE_NONE;  // 离线靶场不发起吊销列表网络查询
    wtData.dwUnionChoice = WTD_CHOICE_FILE;
    wtData.dwStateAction = WTD_STATEACTION_VERIFY;
    wtData.dwProvFlags = WTD_CACHE_ONLY_URL_RETRIEVAL;
    wtData.pFile = &fileInfo;
    GUID policy = WINTRUST_ACTION_GENERIC_VERIFY_V2;
    LONG st = WinVerifyTrust(nullptr, &policy, &wtData);
    std::string subject;
    // 仅验证成功时从状态数据提取签名者证书主题，失败时保持空串
    if (st == ERROR_SUCCESS && wtData.hWVTStateData) {
        PCRYPT_PROVIDER_DATA prov = WTHelperProvDataFromStateData(wtData.hWVTStateData);
        PCRYPT_PROVIDER_SGNR sgnr = prov ? WTHelperGetProvSignerFromChain(prov, 0, FALSE, 0) : nullptr;
        PCRYPT_PROVIDER_CERT cert = sgnr ? WTHelperGetProvCertFromChain(sgnr, 0) : nullptr;
        if (cert && cert->pCert) {
            DWORD n = CertGetNameStringW(cert->pCert, CERT_NAME_SIMPLE_DISPLAY_TYPE, 0, nullptr, nullptr, 0);
            if (n > 1) {
                std::wstring buf(static_cast<size_t>(n), L'\0');
                // 第二次调用填入主题文本，返回长度含结尾 NUL
                if (CertGetNameStringW(cert->pCert, CERT_NAME_SIMPLE_DISPLAY_TYPE, 0, nullptr, &buf[0], n) > 1) {
                    buf.resize(static_cast<size_t>(n - 1));
                    subject = toUtf8(buf);
                }
            }
        }
    }
    // 无论成功与否都释放 WTD_STATEACTION_VERIFY 建立的状态数据
    if (wtData.hWVTStateData || st == ERROR_SUCCESS) {
        WINTRUST_DATA closeData = wtData;
        closeData.dwStateAction = WTD_STATEACTION_CLOSE;
        WinVerifyTrust(nullptr, &policy, &closeData);
    }
    rec.sigCode = static_cast<DWORD>(st);
    if (st == ERROR_SUCCESS) {
        rec.sigStatus = "trusted";
        rec.signer = subject;
        rec.microsoftSigned = isMicrosoftSigner(subject) ? "true" : "false";
        emitLog(0, "DEBUG", "signature.checked", 0, "signature trusted: " + toUtf8(rec.name));
    } else if (st == kTrustNoSignature || st == kTrustFormUnknown) {
        // 靶场自制程序通常未签名，记录 unsigned 而非错误
        rec.sigStatus = "unsigned";
        emitLog(0, "DEBUG", "signature.checked", 0, "module unsigned: " + toUtf8(rec.name));
    } else if (st == ERROR_ACCESS_DENIED || st == ERROR_FILE_NOT_FOUND) {
        // 文件读取被拒或模块文件已消失，按只读失败跳过
        rec.sigStatus = "skipped";
        pushError(rep, "signature", toUtf8(rec.name), "E_PERM", rec.sigCode,
                  "WinVerifyTrust could not read module file");
    } else {
        // 自签测试证书或哈希不符均落此分支，保留 HRESULT 数值码
        rec.sigStatus = "untrusted";
        emitLog(0, "DEBUG", "signature.checked", 0, "module untrusted: " + toUtf8(rec.name));
    }
    if (rec.sigStatus == "unsigned" || (rec.sigStatus == "trusted" && rec.microsoftSigned == "false"))
        rep.nonMicrosoft++;  // 非微软签名清单含未签名与非微软有效签名两类
}
```
条件：见卡头前提；本段另需模块文件在磁盘上可读；`WTD_REVOKE_NONE` 与 `WTD_CACHE_ONLY_URL_RETRIEVAL` 保证离线靶场不发起网络请求；签名者主题匹配 `"Microsoft"` 只是启发式判断。
检测/噪声：验证磁盘映像签名会产生文件读取与证书缓存访问；不修改文件、不联网；记录 `signature.checked`（DEBUG）与失败时的 `export.skip`（WARN）。

### 10. ntdll PE64 导出目录解析

本段定义 `ExportEntry` 并实现 `loadNtdllExports`：`GetModuleHandleW(L"ntdll.dll")` 取得采集进程自身的 ntdll，先校验路径位于 `System32` 防搜索顺序劫持，再按 `IMAGE_DOS_HEADER` → `IMAGE_NT_HEADERS64` → `IMAGE_DIRECTORY_ENTRY_EXPORT` 解析三张导出表，筛选 `Nt*`/`Zw*`/`Ldr*` 并区分 `syscall_prologue` 与 `jump_only` 两种判定模式；转发导出与越界 RVA 跳过。

```cpp
// EDR模块与钩子清单采集.cpp 第 10/15 段：ntdll PE64 导出目录解析
// ExportEntry：ntdll 导出名、RVA 与序言检查模式（syscall_prologue / jump_only）。
struct ExportEntry {
    std::string name, mode;
    DWORD rva = 0;
};
// ntdllFromSystem32：核对已加载 ntdll 模块路径位于系统目录，防 DLL 搜索顺序劫持。
bool ntdllFromSystem32(HMODULE ntdll) {
    wchar_t path[MAX_PATH] = {}, sys[MAX_PATH] = {};
    if (!GetModuleFileNameW(ntdll, path, MAX_PATH) || !GetSystemDirectoryW(sys, MAX_PATH)) return false;
    std::wstring p(path), s(sys);
    auto lower = [](wchar_t c) { return static_cast<wchar_t>(std::towlower(c)); };
    std::transform(p.begin(), p.end(), p.begin(), lower);
    std::transform(s.begin(), s.end(), s.begin(), lower);
    if (s.empty() || s.back() != L'\\') s += L'\\';  // 补齐反斜杠防同前缀目录误匹配
    return p.size() > s.size() && p.compare(0, s.size(), s) == 0;
}
// hasExportPrefix：判断导出名是否以 Nt / Zw / Ldr 开头，并输出对应序言检查模式。
bool hasExportPrefix(const char* name, std::string& mode) {
    // Nt*/Zw* 在 Windows 10/11 x64 共享 syscall 桩；Ldr* 是普通函数无固定序言
    if (std::strncmp(name, "Nt", 2) == 0 || std::strncmp(name, "Zw", 2) == 0) {
        mode = "syscall_prologue"; return true;
    }
    if (std::strncmp(name, "Ldr", 3) == 0) { mode = "jump_only"; return true; }
    return false;
}
// loadNtdllExports：解析采集进程自身 ntdll 的 PE64 导出目录，输出 Nt*/Zw*/Ldr* 导出 RVA 与路径。
// 失败分支：GetModuleHandleW 失败 E_INTERNAL(2)；路径不在 System32、DOS/NT/导出表越界 E_VERIFY(3)。
void loadNtdllExports(std::vector<ExportEntry>& out, std::wstring& outPath) {
    HMODULE h = GetModuleHandleW(L"ntdll.dll");
    if (!h) throw CardError(2, "E_INTERNAL", "local ntdll.dll not loaded");
    if (!ntdllFromSystem32(h)) throw CardError(3, "E_VERIFY", "local ntdll.dll is not under System32");
    wchar_t path[MAX_PATH] = {};
    if (!GetModuleFileNameW(h, path, MAX_PATH)) throw CardError(2, "E_INTERNAL", "GetModuleFileNameW failed");
    outPath = path;
    auto* base = reinterpret_cast<const BYTE*>(h);
    auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) throw CardError(3, "E_VERIFY", "local ntdll DOS signature invalid");
    auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)
        throw CardError(3, "E_VERIFY", "local ntdll is not PE32+ image");
    DWORD imgSize = nt->OptionalHeader.SizeOfImage;
    const IMAGE_DATA_DIRECTORY& expDir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    if (expDir.VirtualAddress == 0 || expDir.Size == 0 ||
        static_cast<UINT64>(expDir.VirtualAddress) + expDir.Size > imgSize)
        throw CardError(3, "E_VERIFY", "local ntdll export directory invalid");
    auto inImage = [imgSize](DWORD rva, DWORD bytes) {
        // 校验 RVA 区间完整落在 SizeOfImage 内，避免畸形 PE 越界读
        return rva < imgSize && bytes <= imgSize - rva;
    };
    auto* exp = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(base + expDir.VirtualAddress);
    if (!inImage(exp->AddressOfFunctions, exp->NumberOfFunctions * sizeof(DWORD)) ||
        !inImage(exp->AddressOfNames, exp->NumberOfNames * sizeof(DWORD)) ||
        !inImage(exp->AddressOfNameOrdinals, exp->NumberOfNames * sizeof(WORD)))
        throw CardError(3, "E_VERIFY", "local ntdll export tables out of image bounds");
    DWORD* funcs = reinterpret_cast<DWORD*>(base + exp->AddressOfFunctions);
    DWORD* names = reinterpret_cast<DWORD*>(base + exp->AddressOfNames);
    WORD* ords = reinterpret_cast<WORD*>(base + exp->AddressOfNameOrdinals);
    DWORD endExp = expDir.VirtualAddress + expDir.Size;
    DWORD limit = std::min<DWORD>(exp->NumberOfNames, kMaxExports);
    for (DWORD i = 0; i < limit; ++i) {
        if (!inImage(names[i], 4)) continue;  // 名称 RVA 越界则跳过
        std::string mode;
        const char* name = reinterpret_cast<const char*>(base + names[i]);
        if (!hasExportPrefix(name, mode)) continue;  // 只采集 Nt*/Zw*/Ldr*
        WORD ord = ords[i];
        if (ord >= exp->NumberOfFunctions) continue;  // 序号越界跳过
        DWORD rva = funcs[ord];
        // 转发导出 RVA 落在导出目录内，不是真实函数地址
        if (rva == 0 || rva >= imgSize || (rva >= expDir.VirtualAddress && rva < endExp)) continue;
        out.push_back(ExportEntry{name, mode, rva});
    }
    // 按名称排序保证报告确定性，便于两次基线逐行比较
    std::sort(out.begin(), out.end(), [](const ExportEntry& a, const ExportEntry& b) { return a.name < b.name; });
    emitLog(0, "DEBUG", "ntdll.exports", 0, "ntdll export entries parsed: count=" + std::to_string(out.size()));
}
```
条件：见卡头前提；本段只解析采集进程自身的本地 ntdll 映像，不读取目标进程内存；`--selftest` 也会执行本段以核对 PE64 导出表。
检测/噪声：无跨进程内存读取；仅产生本地 `ntdll.dll` 模块查询与 `ntdll.exports`（DEBUG）程序日志。

### 11. 目标进程只读打开与导出前导字节判定

本段以 `OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION)` 打开 `<TARGET_PID>`（RAII 关闭句柄），从模块清单定位目标 `ntdll.dll` 基址；`isJumpHook` 与 `classifyPrologue` 按 `E9`/`EB`/`FF 25` 跳转、`CC` 断点与 `4C 8B D1 B8` syscall 序言判定；`scanExports` 对每个导出只调 `ReadProcessMemory` 读 16 字节，`ERROR_PARTIAL_COPY(299)`、`ERROR_ACCESS_DENIED(5)` 或不足 16 字节均按项记录跳过。

```cpp
// EDR模块与钩子清单采集.cpp 第 11/15 段：目标进程只读打开与导出前导字节判定
// HandleGuard：RAII 持有 HANDLE，析构时关闭，覆盖所有异常与提前返回路径。
struct HandleGuard {
    HANDLE h = nullptr;
    explicit HandleGuard(HANDLE handle) : h(handle) {}
    ~HandleGuard() { if (h) CloseHandle(h); }
    HandleGuard(const HandleGuard&) = delete;
    HandleGuard& operator=(const HandleGuard&) = delete;
};
// openTargetProcess：以最小只读权限打开目标进程；ERROR_ACCESS_DENIED(5) 归 E_PERM(4)，其余归 E_INTERNAL(2)。
HANDLE openTargetProcess(DWORD pid) {
    HANDLE h = OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!h) {
        DWORD e = GetLastError();
        if (e == kErrAccessDenied)
            throw CardError(4, "E_PERM", "OpenProcess(PROCESS_VM_READ) denied; PPL/protected process: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "OpenProcess failed: " + winErr(e));
    }
    return h;
}
// findTargetNtdll：在模块清单中定位 ntdll.dll 的加载基址与映像大小，返回是否找到。
bool findTargetNtdll(const ReportData& rep, ULONG_PTR& base, DWORD& size) {
    for (const auto& m : rep.modules) {
        // 模块名大小写不敏感匹配，避免不同 Windows 版本的名称大小写差异
        if (m.name.size() == 9 && _wcsicmp(m.name.c_str(), L"ntdll.dll") == 0) {  // "ntdll.dll" 长度 9
            base = m.base; size = m.size; return true;
        }
    }
    return false;
}
// isJumpHook：识别入口常见跳转指令 E9 rel32、EB rel8 与 FF 25 rip 相对间接跳转。
bool isJumpHook(const BYTE* h) {
    return h[0] == 0xE9 || h[0] == 0xEB || (h[0] == 0xFF && h[1] == 0x25);
}
// isStandardSyscallPrologue：识别 Windows 10/11 x64 的 4C 8B D1 (mov r10, rcx) + B8 (mov eax, imm32)。
bool isStandardSyscallPrologue(const BYTE* h) {
    return h[0] == 0x4C && h[1] == 0x8B && h[2] == 0xD1 && h[3] == 0xB8;
}
// classifyPrologue：按导出模式判定前导字节，输出 verdict 与 reason，无返回值。
// Nt*/Zw* 以标准 syscall 序言为基线；Ldr* 仅将入口跳转记为低置信线索，避免编译序言差异误报。
void classifyPrologue(const BYTE* h, const std::string& mode,
                      std::string& verdict, std::string& reason) {
    if (mode == "syscall_prologue") {
        if (isJumpHook(h)) { verdict = "suspected_inline_hook"; reason = "jump_at_syscall_entry"; }
        else if (h[0] == 0xCC) { verdict = "suspected_inline_hook"; reason = "int3_breakpoint"; }
        else if (isStandardSyscallPrologue(h)) { verdict = "standard_prologue"; reason = "mov_r10_rcx_mov_eax_imm32"; }
        else { verdict = "suspected_inline_hook"; reason = "syscall_prologue_mismatch"; }
    } else {
        // Ldr* 无统一序言，仅记录跳转线索，不计入高置信 suspected_hooks
        if (isJumpHook(h)) { verdict = "jump_at_non_syscall_entry"; reason = "low_confidence_jump"; }
        else { verdict = "not_checked"; reason = "ldr_no_fixed_prologue"; }
    }
}
// scanExports：对目标 ntdll 的每个导出只读前 16 字节并分类；失败项写入 rep.errors 后继续。
// 输入目标进程句柄、目标 ntdll 基址、本地解析的导出列表与报告缓冲，无返回值。
void scanExports(HANDLE hProc, ULONG_PTR ntdllBase,
                 const std::vector<ExportEntry>& exps, ReportData& rep) {
    for (const auto& e : exps) {
        ExportRecord rec;
        rec.name = e.name; rec.mode = e.mode; rec.rva = e.rva;
        rec.address = ntdllBase + e.rva;  // 目标地址 = 目标 ntdll 基址 + 本地导出 RVA
        BYTE head[kHeadBytes] = {};
        SIZE_T got = 0;
        // 只读 16 字节；跨位数、保护页或访问被拒时按项跳过，不终止扫描
        BOOL ok = ReadProcessMemory(hProc, reinterpret_cast<LPCVOID>(rec.address),
                                    head, sizeof(head), &got);
        if (!ok || got < sizeof(head)) {
            DWORD err = ok ? kErrPartialCopy : GetLastError();
            // ERROR_NOACCESS 与读取不足均按部分复制类跳过处理，保留原始错误码
            const char* sc = (err == kErrAccessDenied) ? "E_PERM" :
                             (err == kErrPartialCopy || err == ERROR_NOACCESS) ? "E_PARTIAL_COPY" : "E_VERIFY";
            rec.verdict = "skipped";
            rec.reason = "read_process_memory_failed";
            rep.skippedExports++;
            pushError(rep, "export.read", e.name, sc, err, "ReadProcessMemory could not read 16 bytes");
        } else {
            rec.headHex = hexBytes(head, sizeof(head));
            classifyPrologue(head, e.mode, rec.verdict, rec.reason);
            if (rec.verdict == "suspected_inline_hook") rep.suspectedHooks++;
            else if (rec.verdict == "jump_at_non_syscall_entry") rep.jumpOnlyHits++;
            if (rec.verdict == "suspected_inline_hook")
                emitLog(0, "DEBUG", "export.suspect", 0, "suspected inline hook on export: " + e.name);
        }
        rep.exports.push_back(std::move(rec));
    }
    emitLog(1, "INFO", "export.scan", 0,
            "export scan finished: checked=" + std::to_string(rep.exports.size()) +
            " suspected_hooks=" + std::to_string(rep.suspectedHooks) +
            " jump_only_hits=" + std::to_string(rep.jumpOnlyHits) +
            " skipped=" + std::to_string(rep.skippedExports));
}
```
条件：见卡头前提；`ReadProcessMemory` 须在目标 `ntdll.dll` 基址已由模块清单确认后调用；同机同位数同版本假设见「调用链关键约定与易错点」第 2 条。
检测/噪声：`OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION)` 可命中 Sysmon 10（ProcessAccess）与 EDR 进程访问告警；逐导出 `ReadProcessMemory` 可命中安全产品模块读取告警；`export.skip`（WARN）记录 `ERROR_PARTIAL_COPY(299)` 等跳过项。

### 12. JSON 报告序列化

本段提供 `hexAddr` 地址格式化与 `buildJsonReport`：把模块清单、签名状态、非微软签名模块清单、导出前导字节判定与只读失败项序列化为带 `schema` 与 `summary` 的 UTF-8 JSON 对象。所有文本字段经 `jsonEscape`，不写注释与尾随逗号，可用 `jq -e .` 直接校验。

```cpp
// EDR模块与钩子清单采集.cpp 第 12/15 段：JSON 报告序列化
// hexAddr：把地址格式化为小写 0x 前缀十六进制字符串，固定宽度便于逐行比较。
std::string hexAddr(ULONG_PTR v) {
    char b[24];
    std::snprintf(b, sizeof(b), "0x%llx", static_cast<unsigned long long>(v));
    return b;
}
// buildJsonReport：按 cskf-edr-baseline/1 结构生成 UTF-8 JSON 报告；输入运行配置与报告缓冲，返回完整文本。
// 失败分支：无（内存拼接，大小上限由 writeReport 检查）；所有字符串字段经 jsonEscape 保证 RFC 8259 合法。
std::string buildJsonReport(const Config& cfg, const ReportData& rep) {
    std::string o;
    o.reserve(rep.modules.size() * 256 + rep.exports.size() * 192 + 1024);
    o += "{\n  \"schema\": \"cskf-edr-baseline/1\",\n";
    o += "  \"target_pid\": " + std::to_string(rep.pid) + ",\n";
    o += "  \"module_filter\": \"" + jsonEscape(cfg.moduleName) + "\",\n";
    o += "  \"ntdll_rva_source\": \"" + jsonEscape(toUtf8(rep.ntdllPath)) + "\",\n";
    o += "  \"format\": \"json\",\n";
    o += "  \"summary\": {\n";
    o += "    \"module_count\": " + std::to_string(rep.modules.size()) + ",\n";
    o += "    \"export_count\": " + std::to_string(rep.exports.size()) + ",\n";
    o += "    \"suspected_hooks\": " + std::to_string(rep.suspectedHooks) + ",\n";
    o += "    \"jump_only_hits\": " + std::to_string(rep.jumpOnlyHits) + ",\n";
    o += "    \"skipped_exports\": " + std::to_string(rep.skippedExports) + ",\n";
    o += "    \"non_microsoft_modules\": " + std::to_string(rep.nonMicrosoft) + "\n";
    o += "  },\n";
    o += "  \"modules\": [";
    for (size_t i = 0; i < rep.modules.size(); ++i) {
        const auto& m = rep.modules[i];
        o += (i ? ",\n    {" : "\n    {");
        o += "\"name\": \"" + jsonEscape(toUtf8(m.name)) + "\", ";
        o += "\"path\": \"" + jsonEscape(toUtf8(m.path)) + "\", ";
        o += "\"base\": \"" + hexAddr(m.base) + "\", ";
        o += "\"size\": " + std::to_string(m.size) + ", ";
        o += "\"signature_status\": \"" + m.sigStatus + "\", ";
        o += "\"signer\": \"" + jsonEscape(m.signer) + "\", ";
        o += "\"microsoft_signed\": " + m.microsoftSigned + ", ";
        o += "\"sig_code\": " + std::to_string(m.sigCode) + "}";
    }
    o += (rep.modules.empty() ? "],\n" : "\n  ],\n");
    o += "  \"exports\": [";
    for (size_t i = 0; i < rep.exports.size(); ++i) {
        const auto& e = rep.exports[i];
        o += (i ? ",\n    {" : "\n    {");
        o += "\"name\": \"" + jsonEscape(e.name) + "\", ";
        o += "\"mode\": \"" + e.mode + "\", ";
        o += "\"rva\": \"" + hexAddr(e.rva) + "\", ";
        o += "\"address\": \"" + hexAddr(e.address) + "\", ";
        o += "\"head_hex\": \"" + e.headHex + "\", ";
        o += "\"verdict\": \"" + e.verdict + "\", ";
        o += "\"reason\": \"" + e.reason + "\"}";
    }
    o += (rep.exports.empty() ? "],\n" : "\n  ],\n");
    // 非微软签名模块清单：包含未签名与非微软有效签名两类，供防守方做基线比对
    o += "  \"non_microsoft_modules\": [";
    bool first = true;
    for (const auto& m : rep.modules) {
        if (!(m.sigStatus == "unsigned" || (m.sigStatus == "trusted" && m.microsoftSigned == "false"))) continue;
        o += (first ? "\n    {" : ",\n    {"); first = false;
        o += "\"name\": \"" + jsonEscape(toUtf8(m.name)) + "\", ";
        o += "\"path\": \"" + jsonEscape(toUtf8(m.path)) + "\", ";
        o += "\"signature_status\": \"" + m.sigStatus + "\", ";
        o += "\"signer\": \"" + jsonEscape(m.signer) + "\"}";
    }
    o += (first ? "],\n" : "\n  ],\n");
    o += "  \"errors\": [";
    for (size_t i = 0; i < rep.errors.size(); ++i) {
        const auto& e = rep.errors[i];
        o += (i ? ",\n    {" : "\n    {");
        o += "\"stage\": \"" + jsonEscape(e.stage) + "\", ";
        o += "\"item\": \"" + jsonEscape(e.item) + "\", ";
        o += "\"short_code\": \"" + e.shortCode + "\", ";
        o += "\"win32_error\": " + std::to_string(e.win32) + ", ";
        o += "\"detail\": \"" + jsonEscape(e.detail) + "\"}";
    }
    o += (rep.errors.empty() ? "]\n" : "\n  ]\n");
    o += "}\n";
    return o;
}
```
条件：见卡头前提；本段为纯内存序列化，不访问文件系统；报告文本 UTF-8 无 BOM，字符串字段已转义。
检测/噪声：无独立行为，随主流程（报告落盘）触发；报告含模块路径、签名者主题与导出前 16 字节十六进制，只用于隔离靶场基线，不提交入库。

### 13. CSV 报告序列化

本段实现 `buildCsvReport`：用固定 13 列表头与 `appendRow` 逐行写出 `module`、`export`、`error` 三类记录，所有单元格经 `csvEscape` 按 RFC 4180 转义；`error` 行把短码放在 `verdict` 列、跳过说明放在 `reason` 列、原始 Win32 错误码放在 `win32_error` 列。

```cpp
// EDR模块与钩子清单采集.cpp 第 13/15 段：CSV 报告序列化
// buildCsvReport：生成固定 13 列的 UTF-8 CSV 报告；输入报告缓冲，返回完整文本，无失败分支。
// 三类 section：module 记录模块与签名，export 记录导出前导字节与判定，error 记录只读失败与 Win32 错误码。
std::string buildCsvReport(const ReportData& rep) {
    std::string o;
    o.reserve(rep.modules.size() * 256 + rep.exports.size() * 192 + 256);
    // appendRow 统一按列拼接并转义，保证三类行的列数恒为 13
    auto appendRow = [&o](const std::vector<std::string>& cols) {
        for (size_t i = 0; i < cols.size(); ++i) {
            if (i) o += ',';
            o += csvEscape(cols[i]);
        }
        o += '\n';
    };
    // 表头固定 13 列：前三列标识记录类型与对象，base/rva/size 描述加载位置，
    // signature_status/microsoft_signed/signer 描述 Authenticode 结果，
    // head_hex/verdict/reason/win32_error 描述导出前导字节判定与只读失败原因。
    appendRow({"section", "name", "path", "base", "rva", "size", "signature_status",
               "microsoft_signed", "signer", "head_hex", "verdict", "reason", "win32_error"});
    for (const auto& m : rep.modules) {
        // 模块行：base/size 为加载基址与映像大小，导出相关列留空
        appendRow({"module", toUtf8(m.name), toUtf8(m.path), hexAddr(m.base), "",
                   std::to_string(m.size), m.sigStatus, m.microsoftSigned, m.signer,
                   "", "", "", ""});
    }
    for (const auto& e : rep.exports) {
        // 导出行：base 列为目标进程内导出地址，rva 列为 ntdll 导出 RVA
        appendRow({"export", e.name, "", hexAddr(e.address), std::to_string(e.rva), "",
                   "", "", "", e.headHex, e.verdict, e.reason, ""});
    }
    for (const auto& e : rep.errors) {
        // 只读失败行：verdict 存短码、reason 存说明、win32_error 存原始错误码；
        // 与 JSON 的 errors 数组一一对应，便于按 ERROR_PARTIAL_COPY(299) 筛选跳过项
        appendRow({"error", e.item, "", "", "", "", "", "", "", "",
                   e.shortCode, e.detail, std::to_string(e.win32)});
    }
    return o;
}
```
条件：见卡头前提；本段为纯内存序列化；`<REPORT_PATH>` 以 `.csv` 结尾时由主流程调用本段。
检测/噪声：无独立行为，随主流程（报告落盘）触发；CSV 与 JSON 报告内容等价，按靶场消费习惯二选一。

### 14. 报告落盘与只读自检

本段实现 `writeReport`（`CREATE_ALWAYS` 覆盖写、分块 `WriteFile`、写权限与容量检查、写后 `report.written` 日志）与 `runSelftest`（只读核对 x64/页大小、本地 ntdll 导出数量与已校验配置；不打开目标进程、不读目标内存、不写报告）。

```cpp
// EDR模块与钩子清单采集.cpp 第 14/15 段：报告落盘与只读自检
// writeReport：把 UTF-8 报告文本写入 <REPORT_PATH>；输入 Config 与报告内容，无返回值。
// 失败分支：超 16 MiB 归 E_VERIFY(3)、路径转换失败归 E_ARG(1)、ERROR_ACCESS_DENIED(5) 归 E_PERM(4)、其余归 E_INTERNAL(2)。
void writeReport(const Config& cfg, const std::string& content) {
    if (content.size() > kMaxReportBytes) throw CardError(3, "E_VERIFY", "report exceeds 16 MiB");
    std::wstring w = toWide(cfg.reportPath.c_str());
    if (w.empty()) throw CardError(1, "E_ARG", "report path conversion failed");
    // CREATE_ALWAYS 覆盖已有报告；靶场如需保留旧基线应先手工备份
    HANDLE h = CreateFileW(w.c_str(), GENERIC_WRITE, 0, nullptr,
                           CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == kErrAccessDenied) throw CardError(4, "E_PERM", "report write denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "report create failed: " + winErr(e));
    }
    SIZE_T off = 0;
    while (off < content.size()) {
        DWORD chunk = static_cast<DWORD>(std::min<SIZE_T>(65536, content.size() - off));
        DWORD got = 0;
        if (!WriteFile(h, content.data() + off, chunk, &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            if (e == kErrAccessDenied) throw CardError(4, "E_PERM", "report write denied: " + winErr(e));
            throw CardError(2, "E_INTERNAL", "report write failed: " + winErr(e));
        }
        if (got == 0) { CloseHandle(h); throw CardError(2, "E_INTERNAL", "report write made no progress"); }
        off += got;  // 按实际写入字节推进，避免短写丢数据
    }
    CloseHandle(h);
    emitLog(1, "INFO", "report.written", 0,
            std::string("report written: format=") + (cfg.reportIsCsv ? "csv" : "json"),
            static_cast<long long>(content.size()));
}
// runSelftest：只读核对 x64 环境、页大小与本地 ntdll 导出解析结果；输入 Config 与导出数，无返回值。
// 不调用 OpenProcess/CreateToolhelp32Snapshot/ReadProcessMemory/WinVerifyTrust，也不写报告文件。
void runSelftest(const Config& cfg, size_t exportCount) {
    if (g_sysInfo.wProcessorArchitecture != PROCESSOR_ARCHITECTURE_AMD64)
        throw CardError(3, "E_VERIFY", "selftest requires x64 host");
    if (g_sysInfo.dwPageSize != 4096)
        throw CardError(3, "E_VERIFY", "selftest expects 4096-byte page size");
    if (exportCount == 0)
        throw CardError(3, "E_VERIFY", "no Nt*/Zw*/Ldr* exports parsed from local ntdll");
    std::printf("selftest ok: target_pid=%lu module=%s report=%s exports=%zu "
                "no_process_open=1 no_memory_write=1\n",
                static_cast<unsigned long>(cfg.targetPid), cfg.moduleName.c_str(),
                cfg.reportPath.c_str(), exportCount);
    emitLog(1, "INFO", "selftest.ok", 0, "selftest ok: no process open, no memory write");
}
```
条件：见卡头前提；`--selftest` 可在无目标 PID 的任意隔离 VM 上运行；报告写入前须确保 `<REPORT_PATH>` 父目录存在。
检测/噪声：正式运行产生报告文件创建/写入与 `report.written` 程序日志；`--selftest` 只产生配置文件读取与本地 ntdll 导出表解析，不产生进程访问或报告文件。

### 15. 主流程编排与入口

本段在 `run` 中按「`GetSystemInfo` → 参数解析 → 四层配置合并 → 本地 ntdll 导出解析 → 可选 `--selftest` → 模块枚举 → 逐模块签名校验 → 目标进程只读打开与导出扫描 → 报告序列化与落盘」顺序执行，句柄由 `HandleGuard` 自动关闭；`main` 分层捕获 `CardError`、标准异常与未知异常，统一输出 `fatal` 日志并返回 D02 退出码 0–4。

```cpp
// EDR模块与钩子清单采集.cpp 第 15/15 段：主流程编排与入口
// run：整卡主流程；输入 argc/argv，返回 D02 退出码 0（成功），失败抛 CardError 交给 main 统一记日志。
// 顺序依赖：loadNtdllExports 必须先于 scanExports；enumerateModules 必须先于 findTargetNtdll 与 verifySignature。
int run(int argc, char** argv) {
    GetSystemInfo(&g_sysInfo);
    if (g_sysInfo.wProcessorArchitecture != PROCESSOR_ARCHITECTURE_AMD64)
        throw CardError(3, "E_VERIFY", "collector requires x64 host");
    Options o = parseArgs(argc, argv);  // --help 在参数解析内打印用法并退出 0
    Config cfg = loadConfig(o);         // 输出 config.loaded
    std::vector<ExportEntry> exps;
    std::wstring ntdllPath;
    loadNtdllExports(exps, ntdllPath);
    // 只读自检在打开目标进程之前返回，不触碰目标进程与报告文件
    if (o.selftest) { runSelftest(cfg, exps.size()); return 0; }
    ReportData rep;
    rep.pid = cfg.targetPid;
    rep.moduleFilter = toWide(cfg.moduleName.c_str());
    rep.ntdllPath = ntdllPath;
    enumerateModules(cfg.targetPid, rep);
    // 逐模块签名校验：文件读取被拒按项跳过，不中断导出扫描
    for (auto& m : rep.modules) verifySignature(m.path, m, rep);
    ULONG_PTR ntdllBase = 0; DWORD ntdllSize = 0;
    if (findTargetNtdll(rep, ntdllBase, ntdllSize)) {
        // 只读打开目标进程；HandleGuard 在作用域结束时关闭句柄
        HandleGuard guard(openTargetProcess(cfg.targetPid));
        scanExports(guard.h, ntdllBase, exps, rep);
    } else {
        // 目标模块清单无 ntdll.dll：仍输出模块/签名报告，导出段记跳过
        pushError(rep, "export.scan", "ntdll.dll", "E_NOT_FOUND", 0,
                  "target ntdll.dll not found in module list");
    }
    std::string content = cfg.reportIsCsv ? buildCsvReport(rep) : buildJsonReport(cfg, rep);
    writeReport(cfg, content);
    return 0;
}
}  // namespace
// main：程序入口；分层捕获 CardError、std::exception 与未知异常，统一写 fatal 日志并返回 D02 退出码 0–4。
// CardError 原样透传 code 与「shortCode: detail」；标准异常归 E_INTERNAL(2)，未知异常不泄漏细节。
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
条件：见卡头前提；`run` 依赖 `loadConfig` 已通过 D02 四层校验；正式运行的目标进程须为自有进程，且 `<REPORT_PATH>` 父目录已存在。
检测/噪声：成功路径产生 `modules.enumerated`、`export.scan`、`report.written` 与可选 `export.skip`；失败路径产生 `fatal` 日志并按 D02 退出码 0–4 返回；程序不写目标内存、不注入、不联网。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不访问进程 | 0 | `E_OK` |
| `--selftest` | 只做四层配置合并、x64/页大小核对、本地 ntdll PE64 导出解析与报告路径校验，`stdout` 输出 `selftest ok: ... no_process_open=1 no_memory_write=1`；不打开目标进程、不读目标内存、不写报告 | 0 | `E_OK`（`selftest.ok`） |
| 正常采集 | 枚举模块 → 逐模块 `WinVerifyTrust` → 目标 `ntdll.dll` 导出前 16 字节判定 → 按后缀写 JSON/CSV 报告；`summary` 给出 `suspected_hooks`、`jump_only_hits`、`skipped_exports`、`non_microsoft_modules` | 0 | `E_OK`（`modules.enumerated`/`export.scan`/`report.written`） |
| `ReadProcessMemory` 返回 `ERROR_PARTIAL_COPY(299)`、`ERROR_NOACCESS(998)`、`ERROR_ACCESS_DENIED(5)` 或读取不足 16 字节 | 对应导出记 `verdict="skipped"`，`errors` 追加 `{stage, item, short_code, win32_error, detail}`，继续扫描其余导出 | 0 | `E_PARTIAL_COPY` / `E_PERM` / `E_VERIFY`（`export.skip`，WARN） |
| `WinVerifyTrust` 返回 `ERROR_ACCESS_DENIED(5)` 或 `ERROR_FILE_NOT_FOUND(2)` | 该模块 `signature_status="skipped"`，`errors` 记一条，继续采集 | 0 | `E_PERM`（`export.skip`，WARN） |
| `WinVerifyTrust` 返回 `TRUST_E_NOSIGNATURE(0x800B0100)` 或其他非成功码 | 分别记 `unsigned` 或 `untrusted` 并保留 `sig_code`，计入 `non_microsoft_modules`（`skipped` 不计入） | 0 | `E_OK`（`signature.checked`，DEBUG） |
| 目标模块清单中无 `ntdll.dll` | 保留模块/签名清单，导出段记一条 `E_NOT_FOUND` 跳过，不执行 `ReadProcessMemory` | 0 | `E_NOT_FOUND`（`export.skip`，WARN） |
| `CreateToolhelp32Snapshot` 或 `OpenProcess(PROCESS_VM_READ)` 返回 `ERROR_ACCESS_DENIED(5)` | 判定为 PPL/受保护进程或权限不足，以顶层错误终止，不重复尝试 | 4 | `E_PERM`（`fatal`） |
| `Module32FirstW` 返回 `ERROR_BAD_LENGTH(24)` | `MODULEENTRY32W.dwSize` 与目标结构大小不匹配，不继续遍历 | 3 | `E_VERIFY`（`fatal`） |
| `CreateToolhelp32Snapshot` 返回 `ERROR_INVALID_PARAMETER(87)` | PID 无效或目标不存在，不继续 | 1 | `E_ARG`（`fatal`） |
| 本地 `ntdll.dll` 不在 `System32`、非 PE32+、导出目录越界或导出数为 0 | 拒绝后续地址计算，防止 DLL 搜索顺序劫持与越界读 | 3 | `E_VERIFY`（`fatal`） |
| 报告写入 `ERROR_ACCESS_DENIED(5)`、配置读取被拒、报告超过 16 MiB | 权限类归 4，容量类归 3，不产生半截报告以外的状态改动 | 4 或 3 | `E_PERM` / `E_VERIFY`（`fatal`） |
| 显式 `--config` 不存在、报告父目录不存在、`--target-pid` 为 0/4/越界、`<MODULE_NAME>`/`<REPORT_PATH>`/`--log-level` 非法、未知参数或缺值 | 参数校验失败，不访问目标进程 | 1 | `E_ARG`（`fatal`） |
| 配置 JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件或超 1 MiB；JSON 字段类型不符或 `CSKF_TARGET_PID` 非数字 | 文件层或字段类型层拒绝 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |

## 对应检测观测

本卡输出的模块/签名/前导字节报告本身就是防守方基线数据，同时采集动作会在端点产生可观测事件。下列字段按库内 [检测映射：用户态钩子与解除](../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md) 第 1–3 节、[检测映射：Windows审计与Sysmon](../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md) 与 [Windows审计与Sysmon README](../../../检测响应/检测工程与证据/Windows审计与Sysmon/README.md) 核对；事件号、字段与过滤配置随 Windows 版本和 Sysmon 配置变化，规则名与阈值**写卡时回填**。

- **报告侧：模块与签名清单**。`modules` 数组给出 `name`、`path`、`base`、`size`、`signature_status`、`signer`、`microsoft_signed`；`non_microsoft_modules` 与 `summary.non_microsoft_modules` 直接列出未签名和非微软有效签名模块。出现非 `System32` 路径的 `ntdll.dll`、第二份 `ntdll`、来自 `\KnownDlls\ntdll.dll` 的模块条目或未签名挂钩 DLL 时，结合 Sysmon 7（`ImageLoad`：`ImageLoaded`、`Hashes`、`Signed`、`Signature`、`SignatureStatus`、`ImageLoaded` 地址）与进程模块清单核对。仅凭“未签名”不能判恶意，靶场自制程序与自签测试证书均为 `unsigned`/`untrusted`。
- **报告侧：ntdll 导出字节差异**。`exports` 数组给出 `name`、`mode`、`rva`、`address`、`head_hex`（前 16 字节十六进制，32 字符）与 `verdict`/`reason`。`suspected_inline_hook` 对应 `Nt*`/`Zw*` 入口 `E9`/`EB`/`FF 25`/`CC` 或 `4C 8B D1 B8` 序言不符；`jump_only_hits` 只记录 `Ldr*` 入口跳转的低置信线索。与同一台机器、同一 OS build 的干净基线报告逐行比对 `head_hex` 差异，可发现入口改写；但安全产品自身的有效钩子也会命中，且 `PAGE_GUARD`、硬件断点、VEH 或函数中间补丁不会改变前 16 字节，故“无差异”不等于“无钩子”。更完整的节级比对与跳转目标归属见 [检测映射：用户态钩子与解除](../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md) 第 3 节与 [检测映射：PE格式与加载器](../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md)。
- **进程访问与模块读取告警**。`OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_LIMITED_INFORMATION)` 对应 Sysmon 10（`ProcessAccess`：`SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`），典型 `GrantedAccess` 含 `0x0010`（`PROCESS_VM_READ`）与 `0x1000`（`PROCESS_QUERY_LIMITED_INFORMATION`）；`CreateToolhelp32Snapshot` 也会在目标进程上留下句柄访问线索。逐导出 `ReadProcessMemory` 与安全产品模块路径的 `WinVerifyTrust` 文件读取可触发 EDR 的“敏感进程内存读取”或“安全产品模块读取”告警；`Microsoft-Windows-Kernel-File` 可看到对 `ntdll.dll` 等映像文件的读取，ETW-TI（`Microsoft-Windows-Threat-Intelligence`）的读内存事件是否出现与调用栈字段随版本和消费权限变化。本卡只读不写，因此**不产生** `PROCESS_VM_WRITE(0x20)`、`PROCESS_VM_OPERATION(0x8)`、`NtProtectVirtualMemory` 或 `CreateRemoteThread`（Sysmon 8）等写入类遥测；据此可与真正的去钩/挂钩写操作区分。
- **进程创建与周边关联**。直接运行采集程序可见 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）与安全日志 4688（需开启进程创建审核与命令行记录）；这些字段可用于把采集行为与后续报告文件、目标 PID 关联，但程序本身不联网，Sysmon 3/22 与防火墙日志不直接可见。对应规则名与阈值**写卡时回填**。
- **ATT&CK 回填**：`T1057`（Process Discovery，<https://attack.mitre.org/techniques/T1057/>；枚举进程模块与加载基址）、`T1082`（System Information Discovery，<https://attack.mitre.org/techniques/T1082/>；采集模块路径、签名与 OS 环境信息）、`T1518.001`（Security Software Discovery，<https://attack.mitre.org/techniques/T1518.001/>；清单中的非微软签名模块与 `ntdll.dll` 钩子字节差异对应安全软件存在性与状态探测）；相关系统调用面参见 [检测映射：直接与间接系统调用](../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md)。本卡面向防守方只读基线采集，以上编号仅用于把观测数据映射到相同数据源的攻击技术条目，不表示本程序执行了对应攻击行为；库内该卡专属检测规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 内存与进程状态：程序全程只读，**不写目标内存、不改页保护、不卸载钩子、不注入线程**，无需内存回滚；`HandleGuard` 在 `openTargetProcess` 返回后保证快照与进程句柄关闭；`WinVerifyTrust` 状态由 `WTD_STATEACTION_CLOSE` 释放。
- 报告与日志：`writeReport` 以 `CREATE_ALWAYS` 覆盖 `<REPORT_PATH>`；如需保留上一次基线，运行前先手工复制备份（例如在同一隔离靶场目录内另存一份带日期后缀的副本）。靶场结束后删除 `<REPORT_PATH>`、重定向的 `stderr` JSONL 日志、编译产物 `EDR模块与钩子清单采集.exe` 与 `.obj`，核对仓库中只保留本卡 Markdown，无二进制、报告或日志残留。
- 环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_TARGET_PID`、`CSKF_MODULE_NAME`、`CSKF_REPORT_PATH`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_TARGET_PID CSKF_MODULE_NAME CSKF_REPORT_PATH CSKF_LOG_LEVEL`）；若为采集临时启用 Sysmon 配置或 ETW 会话，用测试前备份恢复并停掉自建会话，删除采集的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集配置与测试前一致。
- 复验方法：用 `EDR模块与钩子清单采集.exe --selftest` 核对配置与本地 ntdll 导出表；正式运行后检查 `stderr` 末条 `report.written` 或 `fatal`，用 `jq -e . <REPORT_PATH>`（JSON）或列数核对（CSV）确认报告完整，并核对 `errors` 中的 `ERROR_PARTIAL_COPY(299)` 等跳过项；若目标进程随后异常，先终止自建靶场进程或恢复隔离虚拟机快照，不手工改写系统 DLL。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-254 需求行与交付约定）。
- [检测映射：用户态钩子与解除](../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md)、[检测映射：Windows审计与Sysmon](../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[检测映射：PE格式与加载器](../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md)、[检测映射：直接与间接系统调用](../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md)、[Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md)、[Windows审计与Sysmon README](../../../检测响应/检测工程与证据/Windows审计与Sysmon/README.md)：观测层次、Sysmon 事件字段、内存比对判据与误报边界（均为静态阅读，未实机验证）。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| CreateToolhelp32Snapshot / Module32FirstW / Module32NextW (tlhelp32.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-createtoolhelp32snapshot> ；<https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-module32firstw> | Windows SDK 10.0.22621；`TH32CS_SNAPMODULE`、`MODULEENTRY32W.dwSize` 与 `ERROR_BAD_LENGTH` 语义 | 文档 CC BY 4.0 |
| ReadProcessMemory / OpenProcess (memoryapi.h / processthreadsapi.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-readprocessmemory> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-openprocess> | Windows SDK 10.0.22621；`PROCESS_VM_READ`、`ERROR_PARTIAL_COPY(299)` 与 `ERROR_ACCESS_DENIED(5)` | 文档 CC BY 4.0 |
| WinVerifyTrust / WTHelperProvDataFromStateData / WTHelperGetProvSignerFromChain (wintrust.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/wintrust/nf-wintrust-winverifytrust> ；<https://learn.microsoft.com/en-us/windows/win32/api/wintrust/nf-wintrust-wthelperprovdatafromstatedata> | Windows SDK 10.0.22621；`WINTRUST_ACTION_GENERIC_VERIFY_V2`、`WTD_REVOKE_NONE`、`WTD_STATEACTION_CLOSE` | 文档 CC BY 4.0 |
| IMAGE_EXPORT_DIRECTORY / IMAGE_NT_HEADERS64（PE Format） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | `IMAGE_DIRECTORY_ENTRY_EXPORT`、导出地址表/名称表/序号表布局 | 文档 CC BY 4.0 |
| System Error Codes（Win32） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/debug/system-error-codes> | `ERROR_BAD_LENGTH(24)`、`ERROR_ACCESS_DENIED(5)`、`ERROR_PARTIAL_COPY(299)`、`ERROR_NOACCESS(998)` | 文档 CC BY 4.0 |
| Windows SDK Downloads | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads-archive> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1057 Process Discovery；T1082 System Information Discovery；T1518.001 Security Software Discovery | The MITRE Corporation | <https://attack.mitre.org/techniques/T1057/> ；<https://attack.mitre.org/techniques/T1082/> ；<https://attack.mitre.org/techniques/T1518.001/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| RFC 8259 / RFC 4180 | IETF | <https://www.rfc-editor.org/rfc/rfc8259> ；<https://www.rfc-editor.org/rfc/rfc4180> | JSON 与 CSV 文本格式 | IETF Trust 许可（仅作格式依据） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、Win32 错误码、Sysmon 事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。文中不包含真实 C2 地址、令牌、凭据、密钥、真实域名、公网 IP 或真实恶意代码；示例配置、日志时间戳与报告字段均为隔离靶场占位示例。本卡为静态撰写与文档核对，未编译、未运行、未采集实机事件，证据状态为 `文档核对`。
取得日期：2026-12-23。




