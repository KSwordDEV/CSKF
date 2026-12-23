# ntdll 重映射解除用户态钩子（R-C2X-35）
语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`ntdll.dll`、MSVC 19.3x（VS 2022 17.x x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程内对照实验；当前进程已加载 `ntdll.dll`；打开 `\KnownDlls\ntdll.dll` 需 `SECTION_QUERY`(0x1)|`SECTION_MAP_READ`(0x4)，或打开 `\SystemRoot\System32\ntdll.dll` 需 `GENERIC_READ|FILE_EXECUTE`；回写自身 `.text` 页受 ACG/CET/EDR 缓解与内核回调约束 ｜ 动作：`NtOpenSection(\KnownDlls\ntdll.dll)` 或 `CreateFileW(\SystemRoot\System32\ntdll.dll)` → `NtCreateSection(SEC_IMAGE)` → `NtMapViewOfSection(PAGE_READONLY)` 得干净只读副本 → 按 PE 节表逐节比对 → 保存原字节并只回写有差异的 `.text` → `VirtualProtect(PAGE_EXECUTE_READWRITE)` + `FlushInstructionCache` + 恢复基线保护；`--selftest` 只读比对；`--restore` 恢复原字节 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对
## 用途与边界
本卡是 R-C2X-35 的完整可编译 C++17 单文件实现，源文件保存为 `ntdll重映射解除钩子.cpp`（UTF-8 无 BOM）。程序在当前进程内取一份未被用户态改写过的 `ntdll.dll` 映像视图，按 PE 节表逐节比对，把差异字节限定在 `.text` 并回写到当前进程已加载的 `ntdll`，同时保存回写前的原字节以便 `--restore` 恢复。用途是验证「ntdll 代码段改写」「本进程视角与磁盘/已知 DLL 副本不一致」「EDR 对 KnownDlls/Section 映射的监控」三类检测观测在自有靶场中的表现，以及 CFG/CET/ACG 下的写入失败条件。

只在已授权隔离靶场、自有测试虚拟机或自建测试进程内做对照实验；不跨进程打开或改写他人进程，不提供针对第三方安全产品的部署步骤，不修改磁盘 `ntdll.dll`，不写真实地址、凭据、密钥或恶意载荷，不提交二进制。`--selftest` 是只读比对模式，不修改任何代码页。

证据状态为 `文档核对`：本文依据 Windows 原生 API 契约、库内 [用户态钩子与解除：机制与源码拆解](../../../../终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md) 与 [检测映射](../../../../终端检测机制深挖/用户态钩子与解除/检测映射.md) 静态整理，未在实机编译、运行或采集事件；所有事件号、字段名与缓解策略实际返回值须在目标 Windows 构建上按 manifest 核对。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：`<CONFIG_FILE>`、`<LOG_LEVEL>` 按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，短码取 D02 第 5.2 节。卡头、代码单元与收尾四节按 [数据契约](../../../../../../项目文档/数据契约.md)「代码卡」一节，写法与注释按 [写作规范](../../../../../../项目文档/写作规范.md)。

### 调用链关键约定与易错点
1. **两条干净来源的差别与权限前提**。`\KnownDlls\ntdll.dll` 是 NT 对象命名空间中的节对象，由会话管理器在系统启动时按已知 DLL 列表创建，应通过 `NtOpenSection` 以 `SECTION_QUERY|SECTION_MAP_READ`（`0x1|0x4`）打开，再直接 `NtMapViewOfSection`；清单行里的 `CreateFileW("\\KnownDlls\\ntdll.dll")` 按 Win32 路径语义无法打开该对象目录，实现上要么改为 `NtOpenSection`，要么改用 `\SystemRoot\System32\ntdll.dll`。`\SystemRoot\System32\ntdll.dll` 是 Win32 文件路径，由 `CreateFileW` 以 `GENERIC_READ|FILE_EXECUTE`、`FILE_SHARE_READ|FILE_SHARE_DELETE`、`OPEN_EXISTING` 打开，再 `NtCreateSection(..., SEC_IMAGE, hFile)` 建节。两者差别在于：KnownDlls 反映会话启动时的映像，不受运行时对磁盘文件的后续替换影响，但受节对象 DACL 约束（ACL 收紧时返回 `STATUS_ACCESS_DENIED` `0xC0000022`）；System32 文件可被文件过滤驱动记录或拦截（`ERROR_ACCESS_DENIED` 5），也可能与已加载映像版本不一致。无论哪条来源，都必须先核对两侧 PE 的 `Machine=0x8664`、`OptionalHeader.Magic=0x20B`、`SizeOfImage` 与节表布局一致，不一致即拒绝写回（退出 3）。
2. **`NtCreateSection(SEC_IMAGE)` + `NtMapViewOfSection` 得到只读干净副本**。`SEC_IMAGE`（`0x01000000`）要求文件句柄指向有效 PE 映像，建节后按映像节属性（而非 `PageAttributes`）决定页权限；`DesiredAccess` 用 `SECTION_QUERY|SECTION_MAP_READ`，`PageAttributes` 传 `PAGE_READONLY`(0x02)，`NtMapViewOfSection` 的 `Win32Protect` 传 `PAGE_READONLY`(0x02)、`InheritDisposition=ViewUnmap`(2)。这样得到的视图只读、不向子进程继承、不进入 PEB 模块列表，仅作为比对基准，不额外制造可执行匿名映像；`AllocationType=0`、`SectionOffset=0`、`BaseAddress=nullptr` 由内核选择 64 KiB 对齐基址。注意自指限制：获取 ntdll 函数指针仍要通过 `GetProcAddress(GetModuleHandleW(L"ntdll.dll"), ...)`，而当前进程 ntdll 的入口可能已被挂钩；这些 `Nt*` 入口通常仍会经跳板进入真实系统调用，解析成功不等于「解析路径未被钩」。此外新视图基址与原 ntdll 不同，RIP 相对寻址结果一致，但 `.text` 中若存在绝对地址重定位项，两侧字节会天然不同；必须先跑 `--selftest` 查看差异规模与范围，不要把大范围差异误当作钩子。
3. **按 PE 节表逐节比对与只回写有差异的 `.text` 字节**。程序按 `IMAGE_DOS_HEADER.e_lfanew` → `IMAGE_NT_HEADERS64` → `IMAGE_SECTION_HEADER[]` 解析两侧映像，逐节取 `min(VirtualSize, SizeOfRawData)` 字节比较，记录每节差异字节数与首尾 RVA；只对名为 `.text` 且带 `IMAGE_SCN_CNT_CODE|IMAGE_SCN_MEM_EXECUTE` 的节生成写回操作，且只写当前字节与干净字节不同的位置。写回前把每个差异字节的 `RVA、原字节、干净字节` 写入备份文件。参考 pe-sieve 的合法差异清理（[pe-sieve 拆解注释](../../../../终端检测机制深挖/用户态钩子与解除/拆解注释/pe-sieve-内存代码比对与钩子识别.md) 第 2 节）：IAT thunk、代码节内的导出 `AddressOfFunctions` 与 LoadConfig 的 `GuardCFCheckFunctionPointer` 属于加载器写定的正常差异，比较结论需排除这些类别；ntdll 的 `Nt*` 桩以相对/寄存器寻址为主，但整节字节比对仍受基址相关绝对地址影响。多钩子叠加时，用干净视图覆盖 `.text` 会一次抹掉全部层，包括安全产品自己的钩子；`PAGE_GUARD`、VEH、硬件断点、instrumentation callback 不改字节，节级比对看不到。
4. **本进程写回与跨进程写回的权限差别**。本进程路径用 `VirtualQuery` 取基线保护 → `VirtualProtect(PAGE_EXECUTE_READWRITE)` → 逐字节写 → `FlushInstructionCache(GetCurrentProcess(), ...)` → 按页恢复基线保护；不需要 `OpenProcess` 句柄，也不产生 Sysmon 10 `ProcessAccess`。跨进程路径须先 `OpenProcess` 取得 `PROCESS_VM_READ`(0x10)|`PROCESS_VM_WRITE`(0x20)|`PROCESS_VM_OPERATION`(0x8)|`PROCESS_QUERY_INFORMATION`(0x400)（合计 `0x43A`；远程线程另需 `PROCESS_CREATE_THREAD` 0x2），再 `VirtualProtectEx` 改目标页保护、`WriteProcessMemory`/`NtWriteVirtualMemory` 写字节、`FlushInstructionCache(hProcess, ...)` 刷目标指令缓存；对 PPL、受保护进程或权限不足的目标会在打开或改保护阶段失败，并留下 Sysmon 10 `GrantedAccess`/`CallTrace` 与 ETW-TI 跨进程事件。本卡只实现本进程写回，不提供跨进程选项。系统 DLL 的 `MEM_IMAGE` 共享页改为可写会触发写时复制，使被改页变为进程私有页，页面归属与 VAD 属性同时变化。
5. **「新映射私有副本并切换调用」与「覆盖现有 ntdll `.text`」对照**。
| 对照项 | 覆盖现有 `ntdll` `.text`（本卡） | 新映射私有副本并切换调用 |
| --- | --- | --- |
| 内存形态 | 原 `ntdll` 的 `.text` 页变私有、字节与干净副本一致；`--selftest` 不产生新映射 | 额外保留一份 `SEC_IMAGE` 视图或私有可执行映射，函数指针改指新视图导出 |
| 检测面 | `VirtualProtect`/`NtProtectVirtualMemory` 改页保护 + `.text` 改写窗口；去钩后节级比对可能无差异 | 保护调用更少，但 VAD 中多出不在 PEB 模块列表的 `SEC_IMAGE` 视图、`MEM_PRIVATE` 可执行页或第二份 `MZ`/`PE` 头 |
| 钩子生效范围 | 当前进程内所有经原 `ntdll` 入口的调用都不再经过被覆盖的入口钩 | 仅显式改用新视图函数指针的调用路径改变；原 `ntdll` 钩子仍在 |
| 加载器状态 | 保留原模块的 `.data`、IAT、已初始化全局与加载器状态 | 新视图未经常规加载器初始化，依赖导入表或 `ntdll` 全局数据的函数可能失败；`Nt*` 系统调用桩通常可直接调用 |
| CFG/CET/ACG | ACG 禁止动态代码时改保护失败；CFG/CET 不直接阻止字节写回，但影响跳板与间接调用 | 新地址作为间接调用目标需落在 CFG 有效目标表内，CET IBT 要求目标以 `endbr64` 开头，否则触发控制保护异常 |
| 恢复方式 | `--restore` 按备份原字节写回并恢复基线保护 | 解除新视图映射并把调用指针切回原导出；不还原被覆盖的旧钩 |
6. **CFG/CET/ACG 下写回系统模块的失败条件**。用 `GetProcessMitigationPolicy` 查询三类策略：`ProcessDynamicCodePolicy`(2) 的 `ProhibitDynamicCode`(bit0) 即 ACG，置位时 `VirtualProtect`/`NtProtectVirtualMemory` 把映像页改为 `PAGE_EXECUTE_READWRITE` 通常返回 `ERROR_ACCESS_DENIED`(5) 或 `STATUS_ACCESS_DENIED`(`0xC0000022`)，本卡在打补丁模式直接拒绝并退出 3，仅允许 `--selftest` 只读比对；`ProcessControlFlowGuardPolicy`(7) 的 `EnableControlFlowGuard`(bit0) 只约束间接调用目标，不直接阻止 `.text` 写回，但手写跳板或切换到新视图的间接调用可能触发 CFG 检查；`ProcessUserShadowStackPolicy`(15) 的 `EnableUserShadowStack`(bit0)/`EnableUserShadowStackStrictMode`(bit3) 关注 `ret` 与影子栈匹配及 IBT `endbr64`，同样不直接禁止改页，但影响接管控制流的兼容性。HVCI/VBS、内核回调与 EDR 钩子自检也可能在 `VirtualProtect` 阶段拒绝或事后重挂钩；具体返回码与产品行为未在本卡实测。`VirtualProtect` 返回 `ERROR_ACCESS_DENIED` 时退出 4（`E_PERM`），其他 Win32 错误退出 2。
7. **`--selftest` 只读比对模式**。只做配置合并、映射干净只读副本、解析两侧 PE、逐节比对与缓解策略查询，向 `stdout` 输出来源、节数、`.text` RVA 与长度、差异字节数与差异区间数；不调用 `VirtualProtect`、不写内存、不创建备份文件。用于先确认干净来源与已加载 `ntdll` 是否为同一版本、差异是否局限在少量钩子入口，再决定是否进入写回模式。
## 配置、占位符与日志
占位符按 D02 第 2 节，只列本卡用到的项：
| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、禁止重复键 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别不写 |
本卡自有程序选项（不是 D02 占位符，仅从命令行读取）：`--source auto|known|system`（默认 `auto`，先试 KnownDlls 再退回 System32）、`--backup <file>`（原字节备份与恢复输入，路径 ≤260 字符，默认 `./ntdll_text_backup.txt`）、`--selftest`（只读比对，不写内存）、`--restore`（按备份恢复原字节，校验当前字节等于备份中的干净字节后才写）、`--help`（打印用法退出 0）。

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在或不可读退出 1；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；`<LOG_LEVEL>` 非枚举或 `--backup` 路径非法退出 1；未知字段忽略并只记一次计数告警，不打印字段名与值。

隔离靶场 `cskf.json` 示例（仅本卡字段）：
```json
{
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时目录使用；该文件不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件本身不产生目标侧改动；`config.loaded` 只记日志级别与模式标记，不打印配置内容。
日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `ntdllremap`）、`event`、`session_id`（固定空串）、`task_id`（固定空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`（比对或写入的字节数）、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`mitigation.query`、`selftest.begin`、`selftest.ok`、`section.open`、`section.create`、`view.map`、`pe.parsed`、`section.diff`、`protect.baseline`、`protect.set`、`patch.written`、`patch.flush`、`patch.restore_protect`、`patch.verify`、`patch.rollback`、`backup.written`、`backup.read`、`restore.mismatch`、`restore.applied`、`cleanup`、`fatal`。
一条虚构的成功流程日志示例（地址、RVA、时间与字节数均为示意值，不是实测输出）：
```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"ntdllremap","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO source=auto selftest=0 restore=0"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"ntdllremap","event":"section.open","session_id":"","task_id":"","rc":0,"msg":"KnownDlls section opened: \\KnownDlls\\ntdll.dll"}
{"ts":"2026-12-22T08:00:00.126Z","level":"INFO","component":"ntdllremap","event":"view.map","session_id":"","task_id":"","rc":0,"msg":"clean view mapped read-only: base=0x7FFB12000000 size=0x1E0000"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"ntdllremap","event":"section.diff","session_id":"","task_id":"","rc":0,"msg":".text diff_bytes=12 diff_ranges=2 first_rva=0x61200 last_rva=0x6A400","bytes":12}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"ntdllremap","event":"patch.written","session_id":"","task_id":"","rc":0,"msg":"12 differing bytes written and verified; baseline protection restored","bytes":12}
```
条件：仅在已授权隔离靶场运行；`stderr` 日志由调用方按需重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；`msg` 含视图地址、RVA、保护常量与差异字节数，属于本机操作留痕，不含凭据与载荷。
| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；回写、回读校验与保护恢复均成功；差异为 0 时幂等退出；`--restore` 成功 |
| 1 | `E_ARG` | 未知参数或缺值、`--log-level` 非枚举、`--source` 非法、`--backup` 路径为空/超 260 字符/含 `..`、显式 `--config` 不存在或不可读 |
| 2 | `E_INTERNAL` | `GetModuleHandleW`/`GetProcAddress` 失败；`CreateFileW` 非权限错误；`NtCreateSection`/`NtMapViewOfSection` 非权限状态；备份文件非权限 I/O 失败；`VirtualProtect`/`VirtualQuery`/`FlushInstructionCache` 非权限失败；回滚失败；未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型不符、非 x64 构建、PE 头或节表非法、两侧 `SizeOfImage`/节布局不一致、`.text` 缺失、差异字节超过安全上限、ACG `ProhibitDynamicCode` 置位、回读校验不符、备份文件与当前 `.text` 不匹配（`E_VERIFY`） |
| 4 | `E_PERM` | `NtOpenSection`/`NtCreateSection`/`NtMapViewOfSection` 返回 `STATUS_ACCESS_DENIED`/`STATUS_PRIVILEGE_NOT_HELD`；`CreateFileW`、`VirtualProtect` 或备份文件写入返回 `ERROR_ACCESS_DENIED`；默认配置文件读取被拒 |
## 代码单元：完整可编译源码
下面一个代码块是完整可编译单元，保存为 `ntdll重映射解除钩子.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 的 `windows.h` 与 `kernel32.lib`，不依赖自定义头文件、脚本或二进制；注释逐段解释四层配置合并、ntdll 函数动态原型、PE 节解析、只读干净视图获取、差异统计、原字节备份、`VirtualProtect`/`FlushInstructionCache` 写回、回滚与资源清理。
```cpp
// ntdll重映射解除钩子.cpp — R-C2X-35：ntdll 重映射解除用户态钩子（C++17，MSVC x64，仅当前进程）
// 调用链：NtOpenSection(\KnownDlls\ntdll.dll) 或 CreateFileW(\SystemRoot\System32\ntdll.dll)
//   -> NtCreateSection(SEC_IMAGE) -> NtMapViewOfSection(PAGE_READONLY) -> 按 PE 节表逐节比对
//   -> 保存 .text 原字节 -> VirtualProtect(PAGE_EXECUTE_READWRITE) -> 仅写差异字节
//   -> FlushInstructionCache -> 按页恢复基线保护 -> 回读校验
// 选项：--selftest（只读比对，不调用 VirtualProtect/不写内存/不写备份）、
//       --restore（按 --backup 恢复原字节，先核对当前字节等于备份中的干净字节）、
//       --source auto|known|system、--backup <file>、--help
// 配置（R-C2X-D02）：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；stderr JSON Lines；退出码 0–4。
// 安全边界：仅限已授权隔离靶场/自有测试虚拟机/自建测试进程；不跨进程、不改磁盘 ntdll、
//           不提供绕过第三方安全产品的部署步骤。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <map>
#include <string>
#include <utility>
#include <vector>
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"   // D02 <CONFIG_FILE> 编译期默认宏
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"        // D02 <LOG_LEVEL> 编译期默认宏
#endif
namespace {
static_assert(sizeof(void*) == 8, "R-C2X-35 requires an x64 build");  // x86 PE32 与桩布局不同
constexpr const char* kComponent = "ntdllremap";               // D02 日志 component
constexpr const wchar_t* kNtdllName = L"ntdll.dll";
constexpr const wchar_t* kKnownDllsPath = L"\\KnownDlls\\ntdll.dll";             // NT 对象命名空间
constexpr const wchar_t* kSystemNtdllPath = L"\\SystemRoot\\System32\\ntdll.dll"; // Win32 文件路径
constexpr const char* kDefaultBackup = "./ntdll_text_backup.txt";
// 原生常量按 Windows SDK 10.0.22621 的 winnt.h/ntstatus.h 补齐，避免依赖 WDK 头文件。
constexpr ACCESS_MASK kSectionQuery = 0x1u, kSectionMapRead = 0x4u;  // SECTION_QUERY / SECTION_MAP_READ
constexpr ULONG kSecImage = 0x01000000u, kObjCaseInsensitive = 0x40u, kPageReadonly = 0x02u;
constexpr ULONG kPageExecuteReadwrite = 0x40u;                  // PAGE_EXECUTE_READWRITE
constexpr DWORD kPageNoaccess = 0x01u, kPageGuard = 0x100u, kMemImage = 0x01000000u;
constexpr uint32_t kStatusInvalidHandle = 0xC0000008u, kStatusInvalidParameter = 0xC000000Du;
constexpr uint32_t kStatusConflictingAddresses = 0xC0000018u, kStatusNoMemory = 0xC0000017u;
constexpr uint32_t kStatusAccessDenied = 0xC0000022u, kStatusObjectNameNotFound = 0xC0000034u;
constexpr uint32_t kStatusObjectPathNotFound = 0xC000003Au, kStatusInvalidPageProtection = 0xC0000045u;
constexpr uint32_t kStatusPrivilegeNotHeld = 0xC0000061u, kStatusInvalidImageFormat = 0xC000007Bu;
// GetProcessMitigationPolicy 的策略枚举（winnt.h PROCESS_MITIGATION_POLICY 顺序）与位域值。
constexpr int kPolicyDynamicCode = 2, kPolicyCfg = 7, kPolicyUserShadowStack = 15;
constexpr DWORD kAcgProhibitDynamicCode = 0x1u, kCfgEnableCfg = 0x1u;
constexpr DWORD kCetEnableUserShadowStack = 0x1u, kCetStrictMode = 0x8u;
constexpr size_t kMaxConfigBytes = 1024u * 1024u, kMaxPathChars = 260, kMaxMsgBytes = 256;
constexpr size_t kMaxDiffBytes = 65536;   // 单次写回上限：过大即视为版本错配，拒绝整节覆盖
constexpr int kMaxJsonDepth = 16;
int g_log_level = 1;  // 0=DEBUG 1=INFO 2=WARN 3=ERROR；配置合并前按 INFO 过滤
struct CardError : std::exception {       // 受控异常：rc 与短码取 D02 第 5 节
    int rc; const char* code; std::string msg;
    CardError(int r, const char* c, const std::string& m) : rc(r), code(c), msg(m) {}
    const char* what() const noexcept override { return msg.c_str(); }
};
// ----------------------------- 编码、时间与 D02 JSON Lines 日志 -----------------------------
std::string utf8_from_wide(const wchar_t* w) {  // 命令行与路径统一按 UTF-8 处理
    if (!w) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, -1, &s[0], n, nullptr, nullptr);
    s.resize(static_cast<size_t>(n - 1)); return s;
}
std::wstring wide_from_utf8(const std::string& s) {  // 用于 _wfopen，避免 ANSI 代码页破坏中文路径
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1)); return w;
}
bool valid_utf8(const std::string& s) {  // 拒绝超长编码、代理项与非法续字节
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        int cont = (c & 0xE0) == 0xC0 ? 1 : ((c & 0xF0) == 0xE0 ? 2 : ((c & 0xF8) == 0xF0 ? 3 : -1));
        if (cont < 0 || i + static_cast<size_t>(cont) >= s.size()) return false;
        uint32_t cp = c & (cont == 1 ? 0x1Fu : cont == 2 ? 0x0Fu : 0x07u);
        if ((cont == 1 && cp < 2) || (cont == 3 && cp > 4)) return false;
        for (int k = 1; k <= cont; ++k) {
            unsigned char cc = static_cast<unsigned char>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3Fu);
        }
        if ((cont == 2 && (cp < 0x800u || (cp >= 0xD800u && cp <= 0xDFFFu))) ||
            (cont == 3 && (cp < 0x10000u || cp > 0x10FFFFu))) return false;
        i += static_cast<size_t>(cont) + 1;
    }
    return true;
}
int hex_val(char c) {  // 仅用于 JSON \uXXXX 与备份文件十六进制解析
    return c >= '0' && c <= '9' ? c - '0' :
           c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}
std::string hex_u32(uint32_t v) { char b[24]; std::snprintf(b, sizeof(b), "0x%X", v); return b; }
std::string hex_u64(uint64_t v) { char b[32]; std::snprintf(b, sizeof(b), "0x%llX", (unsigned long long)v); return b; }
std::string utc_now_ms() {  // RFC 3339 UTC 毫秒，必须带 Z
    FILETIME ft; GetSystemTimePreciseAsFileTime(&ft); SYSTEMTIME st; FileTimeToSystemTime(&ft, &st);
    char b[40]; std::snprintf(b, sizeof(b), "%04u-%02u-%02uT%02u-%02u-%02u.%03uZ",
        st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return b;
}
std::string win32_desc(DWORD e) {  // 常见错误码转名称，未知码输出 win32=<n>
    static const struct { DWORD code; const char* name; } k[] = {
        {ERROR_SUCCESS, "ERROR_SUCCESS"}, {ERROR_FILE_NOT_FOUND, "ERROR_FILE_NOT_FOUND"},
        {ERROR_PATH_NOT_FOUND, "ERROR_PATH_NOT_FOUND"}, {ERROR_ACCESS_DENIED, "ERROR_ACCESS_DENIED"},
        {ERROR_INVALID_PARAMETER, "ERROR_INVALID_PARAMETER"}, {ERROR_NOACCESS, "ERROR_NOACCESS"},
        {ERROR_NOT_ENOUGH_MEMORY, "ERROR_NOT_ENOUGH_MEMORY"}};
    for (const auto& x : k) if (x.code == e) return std::string(x.name) + " (" + std::to_string(e) + ")";
    return "win32=" + std::to_string(e);
}
std::string ntstatus_desc(uint32_t st) {  // NTSTATUS 负责权限判定与失败原因日志
    static const struct { uint32_t code; const char* name; } k[] = {
        {0, "STATUS_SUCCESS"}, {kStatusInvalidHandle, "STATUS_INVALID_HANDLE"},
        {kStatusInvalidParameter, "STATUS_INVALID_PARAMETER"}, {kStatusNoMemory, "STATUS_NO_MEMORY"},
        {kStatusAccessDenied, "STATUS_ACCESS_DENIED"}, {kStatusObjectNameNotFound, "STATUS_OBJECT_NAME_NOT_FOUND"},
        {kStatusObjectPathNotFound, "STATUS_OBJECT_PATH_NOT_FOUND"},
        {kStatusInvalidPageProtection, "STATUS_INVALID_PAGE_PROTECTION"},
        {kStatusPrivilegeNotHeld, "STATUS_PRIVILEGE_NOT_HELD"}, {kStatusInvalidImageFormat, "STATUS_INVALID_IMAGE_FORMAT"},
        {kStatusConflictingAddresses, "STATUS_CONFLICTING_ADDRESSES"}};
    for (const auto& x : k) if (x.code == st) return std::string(x.name) + " (" + hex_u32(st) + ")";
    return "ntstatus=" + hex_u32(st);
}
bool nt_ok(uint32_t st) { return st < 0x80000000u; }  // NT_SUCCESS：最高位为 0
bool nt_perm(uint32_t st) { return st == kStatusAccessDenied || st == kStatusPrivilegeNotHeld; }
int status_exit_code(uint32_t st) { return nt_perm(st) ? 4 : 2; }
int level_from_str(const std::string& s) {
    return s == "DEBUG" ? 0 : s == "INFO" ? 1 : s == "WARN" ? 2 : s == "ERROR" ? 3 : -1;
}
std::string json_escape(const std::string& s) {  // 保证 msg/err 为单行合法 JSON 字符串
    std::string out;
    for (unsigned char c : s) {
        if (c == '"') out += "\\\""; else if (c == '\\') out += "\\\\";
        else if (c == '\n') out += "\\n"; else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04X", c); out += b; }
        else out += static_cast<char>(c);
    }
    return out;
}
void log_event(int level, const char* event, int rc, const std::string& msg,
               const std::string& err = "", long long bytes = -1) {
    if (level < g_log_level) return;  // 固定字段每行必出，可选字段不适用时省略，不写 null
    std::string safe = msg;
    for (char& c : safe) if (c == '\r' || c == '\n') c = ' ';
    if (safe.size() > kMaxMsgBytes) safe.resize(kMaxMsgBytes);
    std::string line = "{\"ts\":\"" + utc_now_ms() + "\",\"level\":\"" +
        (level == 0 ? "DEBUG" : level == 1 ? "INFO" : level == 2 ? "WARN" : "ERROR") +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + json_escape(safe) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(err) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    std::fprintf(stderr, "%s\n", (line + "}").c_str()); std::fflush(stderr);
}
// ----------------------------- 严格 JSON 对象解析（只消费 log_level，拒绝 BOM/重复键等） -----------------------------
class JsonParser {
public:
    explicit JsonParser(const std::string& s) : s_(s) {}
    void skip_ws() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\r' || s_[p_] == '\n')) ++p_; }
    size_t pos() const { return p_; }
    bool parse_string(std::string& out) {
        if (p_ >= s_.size() || s_[p_] != '"') return false;
        ++p_;
        while (p_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // 控制字符必须转义
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p_ >= s_.size()) return false;
            char e = s_[p_++];
            if (e == '"' || e == '\\' || e == '/') out += e;
            else if (e == 'b') out += '\b'; else if (e == 'f') out += '\f';
            else if (e == 'n') out += '\n'; else if (e == 'r') out += '\r';
            else if (e == 't') out += '\t';
            else if (e == 'u') {  // \uXXXX 转 UTF-8；代理项按码点直出，合法 UTF-8 由外层校验
                if (p_ + 4 > s_.size()) return false;
                unsigned cp = 0;
                for (int k = 0; k < 4; ++k) { int h = hex_val(s_[p_ + k]); if (h < 0) return false; cp = (cp << 4) | h; }
                p_ += 4;
                if (cp < 0x80) out += static_cast<char>(cp);
                else if (cp < 0x800) { out += char(0xC0 | (cp >> 6)); out += char(0x80 | (cp & 0x3F)); }
                else { out += char(0xE0 | (cp >> 12)); out += char(0x80 | ((cp >> 6) & 0x3F)); out += char(0x80 | (cp & 0x3F)); }
            } else return false;
        }
        return false;  // 未闭合字符串
    }
    bool parse_value(std::string* out, bool* is_string, int depth) {
        if (depth > kMaxJsonDepth) return false;
        skip_ws();
        if (p_ >= s_.size()) return false;
        if (s_[p_] == '"') {
            std::string v; if (!parse_string(v)) return false;
            if (out) *out = v;
            if (is_string) *is_string = true;
            return true;
        }
        if (s_[p_] == '{' || s_[p_] == '[') {  // 嵌套对象/数组递归校验，本卡不消费其值
            char close = s_[p_] == '{' ? '}' : ']';
            ++p_; skip_ws();
            if (p_ < s_.size() && s_[p_] == close) { ++p_; return true; }
            for (;;) {
                if (close == '}') {  // 对象成员需 "key": value
                    std::string k; if (!parse_string(k)) return false;
                    skip_ws(); if (p_ >= s_.size() || s_[p_] != ':') return false;
                    ++p_;
                }
                std::string d; bool ds = false;
                if (!parse_value(&d, &ds, depth + 1)) return false;
                skip_ws();
                if (p_ < s_.size() && s_[p_] == ',') { ++p_; continue; }
                if (p_ < s_.size() && s_[p_] == close) { ++p_; return true; }
                return false;
            }
        }
        for (const char* lit : {"true", "false", "null"}) {
            size_t n = std::strlen(lit);
            if (s_.compare(p_, n, lit) == 0) { p_ += n; if (is_string) *is_string = false; return true; }
        }
        size_t start = p_; bool digits = false;  // 数字按 RFC 8259 校验，不消费
        if (s_[p_] == '-') ++p_;
        while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') { ++p_; digits = true; }
        if (p_ < s_.size() && s_[p_] == '.') { ++p_; while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') { ++p_; digits = true; } }
        if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {
            ++p_; if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;
            bool ed = false;
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') { ++p_; ed = true; }
            if (!ed) return false;
        }
        if (!digits) return false;
        if (out) *out = s_.substr(start, p_ - start);
        if (is_string) *is_string = false;
        return true;
    }
private:
    const std::string& s_;
    size_t p_ = 0;
};
bool parse_json_object(const std::string& text,
                       std::map<std::string, std::pair<std::string, bool>>& out, bool& dup) {
    dup = false;
    if (text.empty() || text.size() > kMaxConfigBytes || !valid_utf8(text)) return false;
    if (text.size() >= 3 && (unsigned char)text[0] == 0xEF && (unsigned char)text[1] == 0xBB &&
        (unsigned char)text[2] == 0xBF) return false;  // D02 拒绝 BOM
    JsonParser jp(text); jp.skip_ws();
    if (jp.pos() >= text.size() || text[jp.pos()] != '{') return false;  // 顶层须为对象
    ++jp.pos(); jp.skip_ws();
    if (jp.pos() < text.size() && text[jp.pos()] == '}') { ++jp.pos(); jp.skip_ws(); return jp.pos() == text.size(); }
    for (;;) {
        std::string k; if (!jp.parse_string(k)) return false;
        jp.skip_ws(); if (jp.pos() >= text.size() || text[jp.pos()] != ':') return false;
        std::string v; bool is_str = false;
        if (!jp.parse_value(&v, &is_str, 1)) return false;
        if (!out.emplace(k, std::make_pair(v, is_str)).second) dup = true;  // 重复键按 E_JSON 拒绝
        jp.skip_ws();
        if (jp.pos() < text.size() && text[jp.pos()] == ',') { ++jp.pos(); continue; }
        if (jp.pos() < text.size() && text[jp.pos()] == '}') { ++jp.pos(); break; }
        return false;
    }
    jp.skip_ws(); return jp.pos() == text.size();  // 拒绝尾随内容
}
// ----------------------------- ntdll 函数动态原型与解析 -----------------------------
// 不链接 ntdll.lib；按导出名在当前已加载 ntdll 上取地址。若入口已被挂钩，取到的是钩子入口，
// 通常仍经跳板进入真实系统调用；这是本方法固有的自指限制，解析成功不代表解析路径干净。
using FN_NtOpenSection = LONG (WINAPI*)(PHANDLE, ACCESS_MASK, POBJECT_ATTRIBUTES);
using FN_NtCreateSection = LONG (WINAPI*)(PHANDLE, ACCESS_MASK, POBJECT_ATTRIBUTES, PLARGE_INTEGER, ULONG, ULONG, HANDLE);
using FN_NtMapViewOfSection = LONG (WINAPI*)(HANDLE, HANDLE, PVOID*, ULONG_PTR, SIZE_T, PLARGE_INTEGER, PSIZE_T, ULONG, ULONG, ULONG);
using FN_NtUnmapViewOfSection = LONG (WINAPI*)(HANDLE, PVOID);
using FN_NtClose = LONG (WINAPI*)(HANDLE);
using FN_GetProcessMitigationPolicy = BOOL (WINAPI*)(HANDLE, int, PVOID, SIZE_T);
struct NtdllApi {
    FN_NtOpenSection open_section = nullptr; FN_NtCreateSection create_section = nullptr;
    FN_NtMapViewOfSection map_view = nullptr; FN_NtUnmapViewOfSection unmap_view = nullptr;
    FN_NtClose close = nullptr; FN_GetProcessMitigationPolicy get_mitigation = nullptr;
};
template <typename Fn> Fn get_export(HMODULE mod, const char* name) {
    FARPROC p = GetProcAddress(mod, name);
    if (!p) throw CardError(2, "E_INTERNAL", std::string("GetProcAddress failed: ") + name);
    return reinterpret_cast<Fn>(p);
}
NtdllApi resolve_api() {
    HMODULE nt = GetModuleHandleW(kNtdllName), k32 = GetModuleHandleW(L"kernel32.dll");
    if (!nt || !k32) throw CardError(2, "E_INTERNAL", "GetModuleHandleW(ntdll/kernel32) failed");
    NtdllApi api;
    api.open_section = get_export<FN_NtOpenSection>(nt, "NtOpenSection");
    api.create_section = get_export<FN_NtCreateSection>(nt, "NtCreateSection");
    api.map_view = get_export<FN_NtMapViewOfSection>(nt, "NtMapViewOfSection");
    api.unmap_view = get_export<FN_NtUnmapViewOfSection>(nt, "NtUnmapViewOfSection");
    api.close = get_export<FN_NtClose>(nt, "NtClose");
    api.get_mitigation = get_export<FN_GetProcessMitigationPolicy>(k32, "GetProcessMitigationPolicy");
    return api;
}
void init_obj_attr(OBJECT_ATTRIBUTES& oa, UNICODE_STRING& us, PCWSTR name) {
    // UNICODE_STRING.Length 以字节计且不含结尾 NUL；OBJ_CASE_INSENSITIVE 用于 NT 对象名。
    us.Length = (USHORT)(std::wcslen(name) * sizeof(wchar_t));
    us.MaximumLength = (USHORT)(us.Length + sizeof(wchar_t)); us.Buffer = const_cast<PWSTR>(name);
    oa = {sizeof(OBJECT_ATTRIBUTES), nullptr, &us, kObjCaseInsensitive, nullptr, nullptr};
}
// ----------------------------- 命令行与 D02 四层配置 -----------------------------
struct Options {
    bool help = false, selftest = false, restore = false, explicit_config = false;
    std::string cli_config, cli_log_level, source = "auto", backup = kDefaultBackup;
};
bool validate_path(const std::string& p) {
    return !p.empty() && p.size() <= kMaxPathChars && valid_utf8(p) &&
           p.find('\0') == std::string::npos && p.find("..") == std::string::npos;
}
std::string env_or(const char* name, const char* fallback) {
    const char* v = std::getenv(name);
    return (v && *v) ? std::string(v) : std::string(fallback);
}
Options parse_args(int argc, wchar_t** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a = utf8_from_wide(argv[i]);
        auto value = [&](const char* opt) -> std::string {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string("missing value for ") + opt);
            return utf8_from_wide(argv[++i]);
        };
        if (a == "--help") o.help = true;
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--restore") o.restore = true;
        else if (a == "--config") { o.cli_config = value("--config"); o.explicit_config = true; }
        else if (a == "--log-level") o.cli_log_level = value("--log-level");
        else if (a == "--source") o.source = value("--source");
        else if (a == "--backup") o.backup = value("--backup");
        else throw CardError(1, "E_ARG", "unknown option: " + a);
    }
    if (o.source != "auto" && o.source != "known" && o.source != "system")
        throw CardError(1, "E_ARG", "--source must be auto, known or system");
    if (!validate_path(o.backup) || (o.explicit_config && !validate_path(o.cli_config)))
        throw CardError(1, "E_ARG", "--backup/--config path invalid");
    if (!o.cli_log_level.empty() && level_from_str(o.cli_log_level) < 0)
        throw CardError(1, "E_ARG", "--log-level must be DEBUG/INFO/WARN/ERROR");
    return o;
}
std::string read_config_text(const std::string& path, bool explicit_path) {
    // 显式 --config/CSKF_CONFIG 不存在退出 1；默认 ./cskf.json 不存在跳过文件层继续合并。
    std::wstring wp = wide_from_utf8(path);
    if (wp.empty()) throw CardError(1, "E_ARG", "config path cannot be decoded");
    FILE* f = _wfopen(wp.c_str(), L"rb");
    if (!f) {
        DWORD e = GetLastError();
        if (!explicit_path && (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)) return {};
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        throw CardError(1, "E_ARG", "config open failed: " + win32_desc(e));
    }
    std::string text; char buf[4096];
    for (;;) {
        size_t n = std::fread(buf, 1, sizeof(buf), f);
        if (n > 0) {
            if (text.size() + n > kMaxConfigBytes) { std::fclose(f); throw CardError(3, "E_JSON", "config > 1 MiB"); }
            text.append(buf, n);
        }
        if (n < sizeof(buf)) {
            DWORD e = GetLastError();
            if (std::ferror(f)) { std::fclose(f);
                throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                                e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "config read failed"); }
            break;
        }
    }
    std::fclose(f); return text;
}
void load_config(const Options& o) {
    std::string path = o.explicit_config ? o.cli_config : env_or("CSKF_CONFIG", CSKF_CONFIG_DEFAULT);
    bool explicit_path = o.explicit_config || std::getenv("CSKF_CONFIG") != nullptr;
    log_event(1, "config.load", 0, "resolving config by D02 priority", "", 0);
    std::map<std::string, std::pair<std::string, bool>> fields;
    std::string text = read_config_text(path, explicit_path);
    if (!text.empty()) {
        bool dup = false;
        if (!parse_json_object(text, fields, dup) || dup) throw CardError(3, "E_JSON", "invalid JSON or duplicate key");
        if (fields.size() > 1) log_event(2, "config.unknown", 0, "unknown JSON fields ignored",
                                         "", (long long)(fields.size() - 1));
    }
    std::string level = CSKF_LOG_LEVEL_DEFAULT;  // 第 4 层：编译期默认宏
    auto it = fields.find("log_level");          // 第 3 层：JSON 字段
    if (it != fields.end()) {
        if (!it->second.second) throw CardError(3, "E_VERIFY", "log_level must be a string");
        level = it->second.first;
    }
    if (const char* e = std::getenv("CSKF_LOG_LEVEL")) if (*e) level = e;  // 第 2 层：环境变量
    if (!o.cli_log_level.empty()) level = o.cli_log_level;                 // 第 1 层：命令行
    int lv = level_from_str(level);
    if (lv < 0) throw CardError(3, "E_VERIFY", "log_level not in DEBUG/INFO/WARN/ERROR");
    g_log_level = lv;
    log_event(1, "config.loaded", 0, "config loaded: log_level=" + level +
              " source=" + o.source + " selftest=" + (o.selftest ? "1" : "0") +
              " restore=" + (o.restore ? "1" : "0"), "", 0);
}
// ----------------------------- PE 节表解析与逐节比对 -----------------------------
struct PeInfo {
    const uint8_t* base = nullptr; uint32_t size_of_image = 0, section_alignment = 0, time_date_stamp = 0;
    std::vector<IMAGE_SECTION_HEADER> sections; size_t text_index = 0; bool has_text = false; uint32_t text_span = 0;
};
std::string section_name(const IMAGE_SECTION_HEADER& s) {  // 节名最多 8 字节，非 NUL 结尾
    std::string n;
    for (size_t i = 0; i < IMAGE_SIZEOF_SHORT_NAME && s.Name[i] != 0; ++i) n += char(s.Name[i]);
    return n;
}
uint32_t section_span(const IMAGE_SECTION_HEADER& s) {
    // 内存中按 VirtualSize 展开，文件有效字节不超过 SizeOfRawData；取较小者作为比对范围。
    if (s.SizeOfRawData == 0) return s.VirtualSize;
    if (s.VirtualSize == 0) return s.SizeOfRawData;
    return s.VirtualSize < s.SizeOfRawData ? s.VirtualSize : s.SizeOfRawData;
}
PeInfo parse_pe(const uint8_t* base, size_t view_size, const char* role) {
    PeInfo info; info.base = base;
    auto fail = [&](const char* why) { throw CardError(3, "E_VERIFY", std::string("PE parse failed (") + role + "): " + why); };
    if (view_size < sizeof(IMAGE_DOS_HEADER)) fail("view smaller than DOS header");
    const IMAGE_DOS_HEADER* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew < 0) fail("bad MZ or e_lfanew");
    size_t nt_off = static_cast<size_t>(dos->e_lfanew);
    if (nt_off > view_size || view_size - nt_off < sizeof(IMAGE_NT_HEADERS64)) fail("NT headers out of bounds");
    const IMAGE_NT_HEADERS64* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + nt_off);
    if (nt->Signature != IMAGE_NT_SIGNATURE) fail("PE signature missing");
    if (nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) fail("Machine is not AMD64");
    if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) fail("optional header is not PE32+");
    uint16_t nsec = nt->FileHeader.NumberOfSections;
    if (nsec == 0 || nsec > 96) fail("invalid NumberOfSections");
    size_t sec_off = nt_off + offsetof(IMAGE_NT_HEADERS64, OptionalHeader) + nt->FileHeader.SizeOfOptionalHeader;
    if (sec_off > view_size || view_size - sec_off < size_t(nsec) * sizeof(IMAGE_SECTION_HEADER)) fail("section table out of bounds");
    uint32_t image_size = nt->OptionalHeader.SizeOfImage;
    if (image_size == 0 || image_size > view_size) fail("SizeOfImage exceeds mapped view");
    info.size_of_image = image_size; info.section_alignment = nt->OptionalHeader.SectionAlignment;
    info.time_date_stamp = nt->FileHeader.TimeDateStamp;  // 两侧时间戳仅记录，允许热补丁差异
    const IMAGE_SECTION_HEADER* raw = reinterpret_cast<const IMAGE_SECTION_HEADER*>(base + sec_off);
    for (size_t i = 0; i < nsec; ++i) {
        info.sections.push_back(raw[i]);
        uint64_t end = uint64_t(raw[i].VirtualAddress) + uint64_t(section_span(raw[i]));
        if (end > image_size) fail("section range exceeds SizeOfImage");
        DWORD f = raw[i].Characteristics;
        if (section_name(raw[i]) == ".text" && (f & IMAGE_SCN_CNT_CODE) &&
            (f & IMAGE_SCN_MEM_EXECUTE) && (f & IMAGE_SCN_MEM_READ) && !info.has_text) {
            info.has_text = true; info.text_index = i; info.text_span = section_span(raw[i]);
        }
    }
    if (!info.has_text || info.text_span == 0) fail("readable executable .text section not found");
    log_event(0, "pe.parsed", 0, std::string(role) + " PE parsed: SizeOfImage=" +
              hex_u32(info.size_of_image) + " sections=" + std::to_string(info.sections.size()) +
              " .text_rva=" + hex_u32(info.sections[info.text_index].VirtualAddress) +
              " .text_span=" + hex_u32(info.text_span) +
              " timestamp=" + hex_u32(info.time_date_stamp), "", 0);
    return info;
}
struct DiffByte { uint32_t rva; uint8_t original, clean; };  // RVA 相对模块基址；两字节用于写回与回滚
struct CompareResult { std::vector<DiffByte> text_diffs; uint64_t total_diff_bytes = 0; uint32_t text_diff_ranges = 0; };
CompareResult compare_sections(const PeInfo& loaded, const PeInfo& clean) {
    if (loaded.size_of_image != clean.size_of_image)
        throw CardError(3, "E_VERIFY", "SizeOfImage mismatch between loaded ntdll and clean image");
    CompareResult res;
    for (size_t i = 0; i < loaded.sections.size(); ++i) {
        const IMAGE_SECTION_HEADER& a = loaded.sections[i]; const IMAGE_SECTION_HEADER& b = clean.sections[i];
        std::string name = section_name(a); uint32_t span = section_span(a);
        if (name != section_name(b) || a.VirtualAddress != b.VirtualAddress || span != section_span(b))
            throw CardError(3, "E_VERIFY", "section layout mismatch at index " + std::to_string(i));
        const uint8_t* ma = loaded.base + a.VirtualAddress; const uint8_t* mb = clean.base + b.VirtualAddress;
        uint32_t diff = 0, first = 0, last = 0, ranges = 0; bool prev = false;
        for (uint32_t k = 0; k < span; ++k) {
            bool d = ma[k] != mb[k];
            if (d) {
                if (diff == 0) first = a.VirtualAddress + k;
                last = a.VirtualAddress + k; ++diff;
                if (!prev) ++ranges;
                // 只收集 .text 的写回字节；其余节仅统计差异，不改代码。
                if (i == loaded.text_index) {
                    if (res.text_diffs.size() >= kMaxDiffBytes)
                        throw CardError(3, "E_VERIFY", "text diff exceeds safety cap (65536 bytes)");
                    res.text_diffs.push_back({a.VirtualAddress + k, ma[k], mb[k]});
                }
            }
            prev = d;
        }
        res.total_diff_bytes += diff;
        if (i == loaded.text_index) res.text_diff_ranges = ranges;
        log_event(1, "section.diff", 0, name + " diff_bytes=" + std::to_string(diff) +
                  " diff_ranges=" + std::to_string(ranges) +
                  (diff ? " first_rva=" + hex_u32(first) + " last_rva=" + hex_u32(last) : ""), "", diff);
    }
    return res;
}
// ----------------------------- 干净映像来源与 RAII 清理 -----------------------------
enum class CleanSource { KnownDlls, System32 };
struct CleanImage { HANDLE section = nullptr, file = nullptr; uint8_t* view = nullptr;
                    SIZE_T view_size = 0; CleanSource source = CleanSource::KnownDlls; };
struct CleanImageGuard {
    NtdllApi api; CleanImage img;
    ~CleanImageGuard() {  // 统一解除视图、关闭文件与 Section 句柄，避免句柄泄漏
        if (img.view) { uint32_t st = (uint32_t)api.unmap_view(GetCurrentProcess(), img.view);
            log_event(0, "cleanup", st ? 2 : 0, "clean view unmapped: " + ntstatus_desc(st)); }
        if (img.file) CloseHandle(img.file);
        if (img.section) { uint32_t st = (uint32_t)api.close(img.section);
            if (st) log_event(2, "cleanup", 2, "section close failed: " + ntstatus_desc(st)); }
    }
};
void map_clean_view(CleanImageGuard& g, const Options& o) {
    // 来源一：NT 对象命名空间 \KnownDlls\ntdll.dll；不需要 CreateFileW，句柄权限 SECTION_QUERY|SECTION_MAP_READ。
    if (o.source == "auto" || o.source == "known") {
        UNICODE_STRING us; OBJECT_ATTRIBUTES oa; init_obj_attr(oa, us, kKnownDllsPath);
        HANDLE hSec = nullptr;
        uint32_t st = (uint32_t)g.api.open_section(&hSec, kSectionQuery | kSectionMapRead, &oa);
        if (nt_ok(st)) { g.img.section = hSec; g.img.source = CleanSource::KnownDlls;
            log_event(1, "section.open", 0, "KnownDlls section opened: \\KnownDlls\\ntdll.dll", "", 0); }
        else {
            log_event(2, "section.open", status_exit_code(st), "KnownDlls open failed: " + ntstatus_desc(st),
                      "E_NTSTATUS:" + ntstatus_desc(st));
            if (o.source == "known") throw CardError(status_exit_code(st), nt_perm(st) ? "E_PERM" : "E_INTERNAL",
                                                    "NtOpenSection(KnownDlls) failed: " + ntstatus_desc(st));
        }
    }
    // 来源二：Win32 路径 + SEC_IMAGE 建节。FILE_SHARE_DELETE 允许与已加载映像共存；
    // MaximumSize=nullptr 由映像大小决定，PageAttributes 对 SEC_IMAGE 在现代 Windows 被忽略，权限来自 DesiredAccess。
    if (!g.img.section) {
        HANDLE hFile = CreateFileW(kSystemNtdllPath, GENERIC_READ | FILE_EXECUTE,
                                   FILE_SHARE_READ | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (hFile == INVALID_HANDLE_VALUE) { DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "CreateFileW(System32 ntdll) failed: " + win32_desc(e)); }
        g.img.file = hFile; HANDLE hSec = nullptr;
        uint32_t st = (uint32_t)g.api.create_section(&hSec, kSectionQuery | kSectionMapRead, nullptr,
                                                    nullptr, kPageReadonly, kSecImage, hFile);
        if (!nt_ok(st)) throw CardError(status_exit_code(st), nt_perm(st) ? "E_PERM" : "E_INTERNAL",
                                        "NtCreateSection(SEC_IMAGE) failed: " + ntstatus_desc(st));
        g.img.section = hSec; g.img.source = CleanSource::System32;
        log_event(1, "section.create", 0, "SEC_IMAGE section created from System32 ntdll.dll", "", 0);
    }
    PVOID base = nullptr; LARGE_INTEGER offset = {}; SIZE_T view_size = 0;
    // SectionOffset=0 满足 64 KiB 分配粒度；InheritDisposition=2 (ViewUnmap) 不向子进程继承；
    // Win32Protect=PAGE_READONLY 只读基准，不制造额外可执行映射；失败常见 STATUS_INVALID_PAGE_PROTECTION。
    uint32_t st = (uint32_t)g.api.map_view(g.img.section, GetCurrentProcess(), &base, 0, 0,
                                           &offset, &view_size, 2, 0, kPageReadonly);
    if (!nt_ok(st)) throw CardError(status_exit_code(st), nt_perm(st) ? "E_PERM" : "E_INTERNAL",
                                    "NtMapViewOfSection failed: " + ntstatus_desc(st));
    g.img.view = static_cast<uint8_t*>(base); g.img.view_size = view_size;
    log_event(1, "view.map", 0, "clean view mapped read-only: base=" + hex_u64((uint64_t)base) +
              " size=" + hex_u64(view_size), "", (long long)view_size);
}
struct Mitigations { bool acg = false, cfg = false, cet = false; };
Mitigations query_mitigations(const NtdllApi& api) {
    Mitigations m; DWORD dyn = 0, cfg = 0, shs = 0;
    api.get_mitigation(GetCurrentProcess(), kPolicyDynamicCode, &dyn, sizeof(dyn));
    api.get_mitigation(GetCurrentProcess(), kPolicyCfg, &cfg, sizeof(cfg));
    api.get_mitigation(GetCurrentProcess(), kPolicyUserShadowStack, &shs, sizeof(shs));
    m.acg = (dyn & kAcgProhibitDynamicCode) != 0;                 // ACG：直接阻断改页为 RWX
    m.cfg = (cfg & kCfgEnableCfg) != 0;                           // CFG：约束间接调用目标
    m.cet = (shs & (kCetEnableUserShadowStack | kCetStrictMode)) != 0;  // CET：影子栈/IBT
    log_event(1, "mitigation.query", 0, "ACG=" + std::string(m.acg ? "1" : "0") +
              " CFG=" + (m.cfg ? "1" : "0") + " CET=" + (m.cet ? "1" : "0"), "", 0);
    return m;
}
// ----------------------------- 原字节备份与 --restore 读取 -----------------------------
const char* kBackupHeader = "R-C2X-35 ntdll text backup v1";
std::wstring backup_wide_path(const std::string& p) {
    std::wstring w = wide_from_utf8(p);
    if (w.empty()) throw CardError(1, "E_ARG", "backup path cannot be decoded");
    return w;
}
void write_backup(const std::string& path, const PeInfo& loaded, const std::vector<DiffByte>& diffs) {
    FILE* f = _wfopen(backup_wide_path(path).c_str(), L"wb");
    if (!f) { DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "backup create failed: " + win32_desc(e)); }
    std::string s = kBackupHeader + std::string("\nmodule=ntdll.dll\ntext_rva=") +
                    hex_u32(loaded.sections[loaded.text_index].VirtualAddress) +
                    "\ntext_span=" + hex_u32(loaded.text_span) + "\n";
    char line[96];
    for (const auto& d : diffs) { std::snprintf(line, sizeof(line), "%X %02X %02X\n", d.rva, d.original, d.clean); s += line; }
    size_t n = std::fwrite(s.data(), 1, s.size(), f); int cr = std::fclose(f);
    if (n != s.size() || cr != 0) { DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "backup write failed: " + win32_desc(e)); }
    log_event(1, "backup.written", 0, "original .text bytes saved to backup", "", (long long)diffs.size());
}
std::vector<DiffByte> read_backup(const std::string& path, const PeInfo& loaded) {
    FILE* f = _wfopen(backup_wide_path(path).c_str(), L"rb");
    if (!f) { DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 1, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_ARG",
                        "backup open failed: " + win32_desc(e)); }
    auto fail = [&](const char* why) { std::fclose(f); throw CardError(3, "E_VERIFY", std::string("backup invalid: ") + why); };
    auto trim_eol = [](std::string s) { while (s.size() && (s.back() == '\n' || s.back() == '\r')) s.pop_back(); return s; };
    char buf[256];
    if (!std::fgets(buf, sizeof(buf), f) || trim_eol(buf) != kBackupHeader) fail("bad header");
    auto read_kv = [&](const char* key) -> std::string {
        if (!std::fgets(buf, sizeof(buf), f)) fail("missing header line");
        std::string s(buf);
        if (s.compare(0, std::strlen(key), key) != 0) fail("unexpected header line");
        return trim_eol(s.substr(std::strlen(key)));
    };
    std::string mod = read_kv("module="), rs = read_kv("text_rva="), ss = read_kv("text_span=");
    uint32_t brva = 0, bspan = 0;
    if (mod != "ntdll.dll" || std::sscanf(rs.c_str(), "%x", &brva) != 1 ||
        std::sscanf(ss.c_str(), "%x", &bspan) != 1 ||
        brva != loaded.sections[loaded.text_index].VirtualAddress || bspan != loaded.text_span)
        fail("module or .text layout does not match loaded ntdll");
    std::vector<DiffByte> diffs; uint32_t prev = 0;
    while (std::fgets(buf, sizeof(buf), f)) {
        unsigned int r = 0, o = 0, c = 0;
        if (std::sscanf(buf, "%x %x %x", &r, &o, &c) != 3) fail("bad data line");
        if (r <= prev || r < brva || r >= brva + bspan || diffs.size() >= kMaxDiffBytes)
            fail("RVA out of order or out of range");
        diffs.push_back({(uint32_t)r, (uint8_t)o, (uint8_t)c}); prev = r;
    }
    std::fclose(f);
    if (diffs.empty()) fail("no byte records");
    log_event(1, "backup.read", 0, "original .text bytes loaded from backup", "", (long long)diffs.size());
    return diffs;
}
// ----------------------------- 页保护写回与异常回滚守卫 -----------------------------
// 不变量：写字节前记录每页基线保护；写入后任何失败都在析构中写回原字节并恢复基线保护。
struct CodeWriteGuard {
    uint8_t* module_base = nullptr; uint32_t rva = 0, span = 0; DWORD page_size = 0;
    std::vector<uintptr_t> pages; std::vector<DWORD> baselines;
    const std::vector<DiffByte>* diffs = nullptr;
    bool use_original = false;   // true=--restore；此时回滚写 clean 字节
    bool protect_changed = false, written = false, committed = false;
    void protect_rwx() {
        uintptr_t begin = (uintptr_t)(module_base + rva) & ~((uintptr_t)page_size - 1);
        uintptr_t end = ((uintptr_t)(module_base + rva + span) + page_size - 1) & ~((uintptr_t)page_size - 1);
        for (uintptr_t p = begin; p < end; p += page_size) {
            MEMORY_BASIC_INFORMATION mbi = {};
            if (VirtualQuery((LPCVOID)p, &mbi, sizeof(mbi)) != sizeof(mbi))
                throw CardError(2, "E_INTERNAL", "VirtualQuery failed at " + hex_u64(p));
            if (mbi.Type != kMemImage || mbi.Protect == kPageNoaccess || (mbi.Protect & kPageGuard))
                throw CardError(3, "E_VERIFY", "unexpected baseline protection: " + hex_u32(mbi.Protect));
            DWORD old_prot = 0;
            if (!VirtualProtect((LPVOID)p, page_size, kPageExecuteReadwrite, &old_prot)) {
                DWORD e = GetLastError();
                throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                                "VirtualProtect(RWX) failed: " + win32_desc(e));
            }
            pages.push_back(p); baselines.push_back(old_prot);  // 逐页保存，避免多页保护不一致
        }
        protect_changed = true;
        log_event(1, "protect.set", 0, "ntdll .text pages set to PAGE_EXECUTE_READWRITE; pages=" + std::to_string(pages.size()));
    }
    void restore_baseline() {
        DWORD tmp = 0;
        for (size_t i = 0; i < pages.size(); ++i)
            if (!VirtualProtect((LPVOID)pages[i], page_size, baselines[i], &tmp)) {
                DWORD e = GetLastError();
                throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                                "VirtualProtect(restore baseline) failed: " + win32_desc(e));
            }
        protect_changed = false;
        log_event(1, "patch.restore_protect", 0, "baseline page protection restored", "", (long long)pages.size());
    }
    ~CodeWriteGuard() {
        if (committed) return;
        try {
            DWORD tmp = 0;
            if (protect_changed) for (uintptr_t p : pages) VirtualProtect((LPVOID)p, page_size, kPageExecuteReadwrite, &tmp);
            if (written && diffs) {  // volatile 逐字节写 + 全屏障，防止合并与重排
                volatile uint8_t* p = (volatile uint8_t*)(module_base + rva);
                for (const auto& d : *diffs) p[d.rva - rva] = use_original ? d.clean : d.original;
                std::atomic_thread_fence(std::memory_order_seq_cst);
                FlushInstructionCache(GetCurrentProcess(), module_base + rva, span);
            }
            if (protect_changed) for (size_t i = 0; i < pages.size(); ++i)
                VirtualProtect((LPVOID)pages[i], page_size, baselines[i], &tmp);
            log_event(2, "patch.rollback", 0, "rolled back .text bytes and restored baseline protection",
                      "", written && diffs ? (long long)diffs->size() : 0);
        } catch (...) {}  // 析构不抛异常；回滚失败时建议重启自建测试进程或恢复快照
    }
};
void apply_diff_bytes(CodeWriteGuard& g) {
    g.protect_rwx();
    volatile uint8_t* wp = (volatile uint8_t*)(g.module_base + g.rva);
    const uint8_t* rp = g.module_base + g.rva;
    for (const auto& d : *g.diffs) wp[d.rva - g.rva] = g.use_original ? d.original : d.clean;
    std::atomic_thread_fence(std::memory_order_seq_cst);
    g.written = true;
    if (!FlushInstructionCache(GetCurrentProcess(), g.module_base + g.rva, g.span)) {
        DWORD e = GetLastError();
        throw CardError(2, "E_INTERNAL", "FlushInstructionCache failed: " + win32_desc(e));
    }
    log_event(1, "patch.flush", 0, "instruction cache flushed", "", (long long)g.diffs->size());
    for (const auto& d : *g.diffs) {  // 回读校验不符则抛 E_VERIFY，由析构守卫回滚
        uint8_t want = g.use_original ? d.original : d.clean;
        if (rp[d.rva - g.rva] != want) throw CardError(3, "E_VERIFY", "readback mismatch at RVA " + hex_u32(d.rva));
    }
    g.restore_baseline(); g.committed = true;
}
void print_usage() {
    std::printf("R-C2X-35 ntdll remap (current process only, isolated lab):\n"
                "  --source auto|known|system | --backup <file> | --selftest | --restore |\n"
                "  --config <file> | --log-level DEBUG|INFO|WARN|ERROR | --help\n");
}
}  // namespace
int main() {
    int argc = 0; LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &argc);
    if (!argv) { log_event(3, "fatal", 2, "CommandLineToArgvW failed"); return 2; }
    try {
        Options o = parse_args(argc, argv); LocalFree(argv); argv = nullptr;
        if (o.help) { print_usage(); return 0; }
        load_config(o);
        NtdllApi api = resolve_api(); Mitigations mit = query_mitigations(api);
        HMODULE mod = GetModuleHandleW(kNtdllName);
        if (!mod) throw CardError(2, "E_INTERNAL", "loaded ntdll.dll not found");
        const uint8_t* loaded_base = reinterpret_cast<const uint8_t*>(mod);
        PeInfo loaded = parse_pe(loaded_base, loaded.size_of_image, "loaded");
        SYSTEM_INFO si; GetSystemInfo(&si);
        CodeWriteGuard guard;
        guard.module_base = const_cast<uint8_t*>(loaded_base);
        guard.rva = loaded.sections[loaded.text_index].VirtualAddress;
        guard.span = loaded.text_span; guard.page_size = si.dwPageSize;
        if (o.restore) {
            // --restore 不映射干净副本；逐字节核对当前内存等于备份中的干净字节，避免冲掉外部新钩子。
            std::vector<DiffByte> diffs = read_backup(o.backup, loaded);
            for (const auto& d : diffs)
                if (loaded_base[d.rva] != d.clean)
                    throw CardError(3, "E_VERIFY", "current byte differs from backup clean byte at RVA " + hex_u32(d.rva));
            if (mit.acg) throw CardError(3, "E_VERIFY", "ACG prohibits dynamic code; restore requires RWX");
            guard.diffs = &diffs; guard.use_original = true; apply_diff_bytes(guard);
            log_event(1, "restore.applied", 0, "original .text bytes restored", "", (long long)diffs.size());
            return 0;
        }
        if (o.selftest) log_event(1, "selftest.begin", 0, "read-only compare mode");
        CleanImageGuard img{api, {}};      // 析构统一解除视图并关闭文件与 Section 句柄
        map_clean_view(img, o);
        PeInfo clean = parse_pe(img.img.view, img.img.view_size, "clean");
        CompareResult cmp = compare_sections(loaded, clean);
        if (o.selftest) {  // 只读模式：不调用 VirtualProtect、不写内存、不写备份
            std::printf("source=%s sections=%zu text_rva=%s text_span=%s diff_bytes=%llu diff_ranges=%u acg=%d cfg=%d cet=%d\n",
                        img.img.source == CleanSource::KnownDlls ? "knowndlls" : "system32",
                        loaded.sections.size(), hex_u32(loaded.sections[loaded.text_index].VirtualAddress).c_str(),
                        hex_u32(loaded.text_span).c_str(), (unsigned long long)cmp.total_diff_bytes,
                        cmp.text_diff_ranges, mit.acg ? 1 : 0, mit.cfg ? 1 : 0, mit.cet ? 1 : 0);
            log_event(1, "selftest.ok", 0, "read-only compare finished; no memory modified", "", (long long)cmp.total_diff_bytes);
            return 0;
        }
        if (mit.acg) throw CardError(3, "E_VERIFY", "ACG ProhibitDynamicCode is enabled; use --selftest only");
        if (cmp.text_diffs.empty()) {
            log_event(1, "patch.not_needed", 0, "loaded .text matches clean image; nothing written", "", 0);
            return 0;
        }
        write_backup(o.backup, loaded, cmp.text_diffs);  // 备份必须在改内存之前完成
        guard.diffs = &cmp.text_diffs; apply_diff_bytes(guard);
        log_event(1, "patch.written", 0, "differing .text bytes written and verified; baseline protection restored",
                  "", (long long)cmp.text_diffs.size());
        return 0;
    } catch (const CardError& e) {
        if (argv) LocalFree(argv);
        log_event(3, "fatal", e.rc, e.msg, std::string(e.code) + ": " + e.msg); return e.rc;
    } catch (const std::exception& e) {
        if (argv) LocalFree(argv);
        log_event(3, "fatal", 2, e.what(), std::string("E_INTERNAL: ") + e.what()); return 2;
    }
}
```
条件：仅在已授权隔离靶场、自有测试虚拟机或自建测试进程内运行；先 `--selftest` 核对版本与差异规模，再决定是否回写；非 x64 构建、ACG 置位或跨进程目标不在本卡范围。
检测/噪声：`NtOpenSection(\KnownDlls\ntdll.dll)` / `NtCreateSection(SEC_IMAGE)` / `NtMapViewOfSection`、`.text` 页保护改为 `PAGE_EXECUTE_READWRITE` 与差异字节写回均是检测面；Sysmon 标准事件无 `.text` 改写与模块内映像视图事件，对应观测见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ntdll重映射解除钩子.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `ntdll重映射解除钩子.exe`，编译产物不提交；MinGW-w64 语法检查：`g++ -std=c++17 -Wall -Wextra -fsyntax-only ntdll重映射解除钩子.cpp`）。
## 预期行为与失败分支
| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不映射、不改内存 | 0 | `E_OK` |
| `--selftest` | 只读解析配置、映射干净视图、逐节比对与缓解策略查询，`stdout` 输出 `source=... sections=... text_rva=... text_span=... diff_bytes=... diff_ranges=... acg=... cfg=... cet=...`；不调用 `VirtualProtect`、不写内存、不写备份 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常回写 | 保存原字节到备份 → 逐页 `VirtualProtect(RWX)` → 仅写差异 `.text` 字节 → `FlushInstructionCache` → 恢复逐页基线保护 → 回读校验；差异为 0 时不写内存 | 0 | `E_OK`（`section.diff`/`backup.written`/`patch.written`） |
| `--restore` 成功 | 读备份并核对当前 `.text` 每个目标字节等于备份中的干净字节，再写回原字节、刷缓存、恢复基线保护 | 0 | `E_OK`（`backup.read`/`restore.applied`） |
| `--restore` 当前字节与备份干净字节不符 | 拒绝写入，避免冲掉运行期间其它组件新装的钩子 | 3 | `E_VERIFY`（`restore.mismatch` 类 `fatal`） |
| KnownDlls 打开失败且 `--source auto` | 记 WARN `section.open`，退回 System32 文件 + `NtCreateSection(SEC_IMAGE)` | 0（回退成功）或按失败码 | `E_OK` 或 `E_PERM`/`E_INTERNAL` |
| `NtOpenSection`/`NtCreateSection`/`NtMapViewOfSection` 返回 `STATUS_ACCESS_DENIED` 或 `STATUS_PRIVILEGE_NOT_HELD` | 不写内存，记 NTSTATUS | 4 | `E_PERM` |
| `CreateFileW(System32 ntdll)` 返回 `ERROR_ACCESS_DENIED` | 不建节、不写内存 | 4 | `E_PERM` |
| PE 头非法、非 AMD64/PE32+、两侧 `SizeOfImage` 或节表布局不一致、`.text` 缺失 | 拒绝比对与写回 | 3 | `E_VERIFY` |
| 差异字节超过 65536 | 视为版本错配或大范围改写，拒绝写回 | 3 | `E_VERIFY` |
| ACG `ProhibitDynamicCode` 置位（打补丁或 `--restore` 模式） | 任何写内存前直接拒绝；`--selftest` 仍可完成只读比对 | 3 | `E_VERIFY` |
| `VirtualProtect(RWX)` 返回 `ERROR_ACCESS_DENIED` | 尚未写字节，记保护常量后退出；CFG/CET/HVCI/EDR 保护页的预期失败面，具体返回码未实测 | 4 | `E_PERM` |
| `VirtualProtect` 返回其他错误、基线 `VirtualQuery` 异常、`FlushInstructionCache` 失败、备份文件非权限 I/O 错误 | 已写字节时由 `CodeWriteGuard` 回滚并恢复基线保护，回滚成功返回原错误码，回滚失败记 WARN | 2 | `E_INTERNAL`（`patch.rollback`） |
| 回读校验不符 | 抛 `E_VERIFY`，析构守卫回滚原字节与基线保护 | 3（或回滚错误码） | `E_VERIFY`（`patch.rollback`） |
| 显式 `--config` 或 `CSKF_CONFIG` 不存在 | 不继续合并，退出 1 | 1 | `E_ARG` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| JSON `log_level` 非字符串或不在枚举内 | 校验失败 | 3 | `E_VERIFY` |
| `--log-level`/`--source` 非法、`--backup` 路径为空/超 260 字符/含 `..` | 参数校验失败 | 1 | `E_ARG` |
| 低于 `<LOG_LEVEL>` 的事件 | 不写 `stderr`，成功流程仍退出 0 | — | — |
## 对应检测观测
以下观测点按库内 [用户态钩子与解除：检测映射](../../../../终端检测机制深挖/用户态钩子与解除/检测映射.md)、[机制与源码拆解](../../../../终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md) 第 5、6 节与 [遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md) 整理；本卡只做文档核对，未在实机采集事件，具体事件号与字段名以目标 Windows 构建 manifest 为准，规则命中与误报阈值**写卡时回填**。
- **ntdll `.text` 代码段改写与页保护变化**：回写路径先 `VirtualQuery` 核对 `Type=MEM_IMAGE` 与基线保护，再对逐页调用 `VirtualProtect(PAGE_EXECUTE_READWRITE)`（`0x20` → `0x40`）并写差异字节、调用 `FlushInstructionCache`；具备内核回调/ETW-TI 消费能力的 EDR 可看到 `NtProtectVirtualMemory` 与目标为 `ntdll` 代码页的保护变更，写时复制使共享映像页变为进程私有页。ETW provider `Microsoft-Windows-Threat-Intelligence`（ETW-TI）的内存保护与内存写入事件可覆盖这一步，Task/Keyword 与字段随版本变化，**写卡时回填**；ETW-TI 需 ELAM + PPL/Antimalware-Light 准入，普通 Sysmon 会话收不到（见 [遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)）。Sysmon 没有 `.text` 改写与页保护变更的通用事件；轮询 RWX 窗口不可靠，应以入口字节与干净副本比对为准。对应的 Sigma/YARA 规则名与阈值**写卡时回填**。
- **跨视角钩子检测（本进程视角与磁盘/已知 DLL 副本不一致）**：内存扫描按 PE 节表对可执行节逐节与磁盘 `\SystemRoot\System32\ntdll.dll` 或 `\KnownDlls\ntdll.dll` 的干净副本比对，需按实际加载基址重定位并排除 IAT thunk、代码节内导出 `AddressOfFunctions` 与 LoadConfig `GuardCFCheckFunctionPointer` 三类合法差异（[pe-sieve 拆解注释](../../../../终端检测机制深挖/用户态钩子与解除/拆解注释/pe-sieve-内存代码比对与钩子识别.md) 第 2 节、[UnhookMe 拆解注释](../../../../终端检测机制深挖/用户态钩子与解除/拆解注释/UnhookMe-动态解析与按文件去钩.md)）。差异区间可按 `E9 rel32`、`FF 25`、`EB rel8`、`68 imm32 C3` 分类并反查跳转目标所属模块；回写成功后 `.text` 与干净副本一致，节级差异消失，因此「钩子消失」需与 EDR 自检日志、`kernelbase` 层钩子及内核回调/ETW-TI 的跨视角对照结合。Sysmon 7 `ImageLoad` 的 `ImageLoaded`、`Hashes`、`Signed`、`Signature`、`SignatureStatus` 用于识别挂钩模块与异常路径副本；Sysmon 10 `ProcessAccess` 的 `SourceImage`、`TargetImage`、`GrantedAccess`（`PROCESS_VM_WRITE` 0x20、`PROCESS_VM_OPERATION` 0x8）、`CallTrace` 与 Sysmon 8 `CreateRemoteThread` 的 `StartModule`、`StartAddress` 只覆盖跨进程场景，本卡为进程内自改，不应据此判为无改写。字段与配置见 [Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md) 与 [Windows 审计与 Sysmon：检测映射](../../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)。
- **EDR 对 KnownDlls / Section 映射的监控**：`NtOpenSection(\KnownDlls\ntdll.dll)` 或 `CreateFileW(\SystemRoot\System32\ntdll.dll)` + `NtCreateSection(SEC_IMAGE)` + `NtMapViewOfSection(PAGE_READONLY)` 会在进程 VAD 中多出一份 `SEC_IMAGE` 映像视图，且该视图不在 PEB 模块列表内；`VirtualQuery`/`NtQueryVirtualMemory` 可枚举到同一文件的多个视图，模块元数据出现路径为空或来自 `\KnownDlls\ntdll.dll` 的条目时可疑。可观测通道包括 ETW `Microsoft-Windows-Kernel-File`（文件读）、`Microsoft-Windows-Kernel-Process`（映像/进程）、`Microsoft-Windows-Threat-Intelligence`（映射与内存操作）以及节对象句柄审计（若启用）；具体事件 ID 与字段名**写卡时回填**。合法安全产品也会重映射系统 DLL，需要以模块签名、加载时间与已知产品进程建立基线。内存侧 YARA 可查私有可执行区中的 `MZ`/`PE` 头与第二份 ntdll 特征，误报来源见 [PE 格式与加载器：检测映射](../../../../内存与执行环境/PE格式与加载器/检测映射.md)。
- **ATT&CK 回填**：`T1562.001`（Impair Defenses: Disable or Modify Tools，[官方页](https://attack.mitre.org/techniques/T1562/001/)；Windows，战术 Defense Evasion/TA0005），对应「削弱或禁用安全产品用户态遥测钩子」这一类防御削弱；库内该补丁专属检测规则映射条目**写卡时回填**。
## 清理与回滚
- 程序内回滚：`CodeWriteGuard` 在进入写回前保存每页基线保护与每个差异字节的原字节；任何一步失败或受控/未预期异常发生时，析构分支把原字节写回、`FlushInstructionCache` 并恢复逐页基线保护，记 `patch.rollback`。备份文件写入失败时尚未改内存。
- `--restore` 手工恢复：`ntdll重映射解除钩子.exe --restore --backup ./ntdll_text_backup.txt` 先核对当前 `.text` 目标字节等于备份中的干净字节，再写回备份的 `ORIGINAL` 列并恢复基线保护；若其间有其它组件安装了新钩子，程序拒绝写回，需在隔离靶场重新评估。复验方式：重跑 `--selftest`，确认差异来源与规模已回到预期，并用只读内存比对工具确认基线保护无 RWX 残留。
- 进程与虚拟机：回写只作用于当时运行的自有靶场进程；结束该自建测试进程，或关闭隔离测试虚拟机并恢复测试前快照；新进程加载干净的 `ntdll.dll`。若回滚失败导致页面处于不可预期状态，优先重启自建测试进程或恢复快照，不手工改写系统 DLL 文件。
- 删除测试产物：删除编译产生的 `ntdll重映射解除钩子.exe`、`.obj`，备份文件 `ntdll_text_backup.txt`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志和备份残留在提交范围。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL`）；若为采集临时启用 ETW-TI 会话或调整 Sysmon 配置，用备份配置恢复，并删除采集到的 evtx 副本；复验 `Get-ChildItem Env:CSKF_*` 为空、事件采集配置与测试前一致。
## 来源与许可
### 库内文件
- [数据契约](../../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../../RED-C2X-HANDOFF.md)：R-C2X-35 需求行与交付约定。
- [免杀与终端规避代码卡 README](../../README.md)：`规避/hook/` 子目录用途与 R-C2X-35 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [用户态钩子与解除：机制与源码拆解](../../../../终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md)、[检测映射](../../../../终端检测机制深挖/用户态钩子与解除/检测映射.md)、[pe-sieve 内存代码比对与钩子识别](../../../../终端检测机制深挖/用户态钩子与解除/拆解注释/pe-sieve-内存代码比对与钩子识别.md)、[UnhookMe 动态解析与按文件去钩](../../../../终端检测机制深挖/用户态钩子与解除/拆解注释/UnhookMe-动态解析与按文件去钩.md)：系统调用桩、合法差异清理、重映射步骤、观测点与盲区；[UnhookMe README](../../../../终端检测机制深挖/用户态钩子与解除/上游原文/UnhookMe/README.md)（MIT）与 [pe-sieve README](../../../../终端检测机制深挖/用户态钩子与解除/上游原文/pe-sieve/README.md)（BSD-2-Clause）仅作链接引用，不复制源码。
- [Sysmon 日志采集 README](../../../../Sysmon日志采集/README.md)、[Windows 审计与 Sysmon：检测映射](../../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[遥测覆盖与盲区：机制与源码拆解](../../../../检测工程与证据/遥测覆盖与盲区/机制与源码拆解.md)、[PE 格式与加载器：检测映射](../../../../内存与执行环境/PE格式与加载器/检测映射.md)、[直接与间接系统调用：检测映射](../../../../终端检测机制深挖/直接与间接系统调用/检测映射.md)：事件字段、ETW-TI 准入、PE 节与系统调用桩判据。
### 官方文档与上游出处
| 标题 | 发布者 | 原始地址 | 版本 | 取得日期 | 许可 |
| --- | --- | --- | --- | --- | --- |
| NtCreateSection function (ntdll.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/ntdll/nf-ntdll-ntcreatesection> | Windows SDK 10.0.22621 | 2026-12-22 | 文档 CC BY 4.0 |
| NtMapViewOfSection / NtUnmapViewOfSection / NtOpenSection | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntmapviewofsection> ；<https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntunmapviewofsection> ；<https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntopensection> | Windows SDK 10.0.22621（WinTERNL 原生 API 契约，以 WDK 文档为准） | 2026-12-22 | 文档 CC BY 4.0 |
| GetProcessMitigationPolicy function (processthreadsapi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocessmitigationpolicy> | Windows SDK 10.0.22621 | 2026-12-22 | 文档 CC BY 4.0 |
| VirtualProtect / VirtualQuery / FlushInstructionCache / CreateFileW | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualquery> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> ；<https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew> | Windows SDK 10.0.22621 | 2026-12-22 | 文档 CC BY 4.0 |
| PE Format / Dynamic-Link Library Search Order（KnownDLLs） | Microsoft（MicrosoftDocs） | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> ；<https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-search-order> | 官方文档现行版本 | 2026-12-22 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 2026-12-22 | 官方文档与工具许可见对应页面 |
| Sysmon / ETW Threat-Intelligence 观测说明 | Microsoft（MicrosoftDocs / Sysinternals） | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> ；<https://learn.microsoft.com/en-us/windows/win32/etw/about-event-tracing> | 以目标 Windows 与 Sysmon 版本为准 | 2026-12-22 | 文档 CC BY 4.0；Sysmon 许可见对应页面 |
| UnhookMe / pe-sieve | Mariusz Banach（mgeeky）/ hasherezade | <https://github.com/mgeeky/UnhookMe> ；<https://github.com/hasherezade/pe-sieve> | 库内归档提交 `ff8dc75967381e6bdfb6820cca564ee5250cce58` / `7517ed395b2cc26cff8069f2b819417aaf8d5d11` | 2026-12-22 | MIT / BSD-2-Clause（仅链接引用，不复制代码） |
| MITRE ATT&CK：T1562.001 Impair Defenses: Disable or Modify Tools | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/001/> | 页面版本以官方站点为准 | 2026-12-22 | CC BY-SA 4.0（编号与名称仅作出处标注） |
### 许可
本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游 MIT 与 BSD-2-Clause 源码仅以库内相对链接引用，不并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，示例地址、RVA、日志时间戳均为虚构。

取得日期：2026-12-22。
