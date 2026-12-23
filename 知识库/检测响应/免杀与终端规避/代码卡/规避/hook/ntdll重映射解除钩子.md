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
条件：仅在已授权隔离靶场、自有测试虚拟机或自建测试进程内运行；先 `--selftest` 核对版本与差异规模，再决定是否回写；非 x64 构建、ACG 置位或跨进程目标不在本卡范围。
检测/噪声：`NtOpenSection(\KnownDlls\ntdll.dll)` / `NtCreateSection(SEC_IMAGE)` / `NtMapViewOfSection`、`.text` 页保护改为 `PAGE_EXECUTE_READWRITE` 与差异字节写回均是检测面；Sysmon 标准事件无 `.text` 改写与模块内映像视图事件，对应观测见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ntdll重映射解除钩子.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `ntdll重映射解除钩子.exe`，编译产物不提交；MinGW-w64 语法检查：`g++ -std=c++17 -Wall -Wextra -fsyntax-only ntdll重映射解除钩子.cpp`）。

## 代码单元

源码按职责分为 15 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `ntdll重映射解除钩子.cpp`。

### 1. 文件头、编译前提、全局常量与受控异常

本段给出 `ntdll重映射解除钩子.cpp` 的编译前提、Windows/标准库头文件、D02 两个编译期默认宏，以及后续各段共用的 NT 常量、安全上限和 `CardError` 受控异常。它只做编译期配置与类型声明，不执行任何系统调用；两个默认宏仅在命令行、`CSKF_*` 环境变量与 JSON 都未提供时兜底。

```cpp
// ntdll重映射解除钩子.cpp 第 1/15 段：文件头、编译前提、全局常量与受控异常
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
// 版本宏：确保 Windows 10 API（GetSystemTimePreciseAsFileTime、GetProcessMitigationPolicy）
// 与精简头文件声明可见，并屏蔽 min/max 宏以免与标准库模板冲突。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
// windows.h 提供 Win32 内存/文件/进程 API 与 PE 结构；标准库分别提供原子屏障、
// 定宽整数与 size_t、格式化与文件 I/O、环境变量、异常基类、字段表、字符串与容器。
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
// D02 两个编译期默认宏：仅在命令行、CSKF_* 环境变量与 JSON 均未提供时兜底，
// 可在 cl 命令行用 /DCSKF_*_DEFAULT=... 覆盖，不写入真实路径或凭据。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"   // D02 <CONFIG_FILE> 编译期默认宏
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"        // D02 <LOG_LEVEL> 编译期默认宏
#endif
// 匿名命名空间：内部链接，全部实现仅本翻译单元可见，避免与宿主进程符号冲突。
namespace {
// 编译期断言：x86 下 PE32 与系统调用桩布局不同，直接拒绝非 x64 构建。
static_assert(sizeof(void*) == 8, "R-C2X-35 requires an x64 build");  // x86 PE32 与桩布局不同
// 日志固定字段与两条干净来源路径：KnownDlls 为 NT 对象命名空间，System32 为 Win32 文件路径。
constexpr const char* kComponent = "ntdllremap";               // D02 日志 component
constexpr const wchar_t* kNtdllName = L"ntdll.dll";
constexpr const wchar_t* kKnownDllsPath = L"\\KnownDlls\\ntdll.dll";             // NT 对象命名空间
constexpr const wchar_t* kSystemNtdllPath = L"\\SystemRoot\\System32\\ntdll.dll"; // Win32 文件路径
constexpr const char* kDefaultBackup = "./ntdll_text_backup.txt";
// 原生 NT 常量按 Windows SDK 10.0.22621 的 winnt.h/ntstatus.h 补齐，避免依赖 WDK 头文件。
constexpr ACCESS_MASK kSectionQuery = 0x1u, kSectionMapRead = 0x4u;  // SECTION_QUERY / SECTION_MAP_READ
constexpr ULONG kSecImage = 0x01000000u, kObjCaseInsensitive = 0x40u, kPageReadonly = 0x02u;
constexpr ULONG kPageExecuteReadwrite = 0x40u;                  // PAGE_EXECUTE_READWRITE
constexpr DWORD kPageNoaccess = 0x01u, kPageGuard = 0x100u, kMemImage = 0x01000000u;
// NTSTATUS 失败码：0xC0000008 句柄无效、0xC000000D 参数非法、0xC0000018 地址冲突、
// 0xC0000017 内存不足、0xC0000022 拒绝访问、0xC0000034/3A 对象名/路径不存在、
// 0xC0000045 页保护非法、0xC0000061 未持有特权、0xC000007B 映像格式非法。
constexpr uint32_t kStatusInvalidHandle = 0xC0000008u, kStatusInvalidParameter = 0xC000000Du;
constexpr uint32_t kStatusConflictingAddresses = 0xC0000018u, kStatusNoMemory = 0xC0000017u;
constexpr uint32_t kStatusAccessDenied = 0xC0000022u, kStatusObjectNameNotFound = 0xC0000034u;
constexpr uint32_t kStatusObjectPathNotFound = 0xC000003Au, kStatusInvalidPageProtection = 0xC0000045u;
constexpr uint32_t kStatusPrivilegeNotHeld = 0xC0000061u, kStatusInvalidImageFormat = 0xC000007Bu;
// GetProcessMitigationPolicy 的策略枚举（winnt.h PROCESS_MITIGATION_POLICY 顺序）与位域值：
// 动态代码策略 2 的 ACG 位、CFG 策略 7 的启用位、用户影子栈策略 15 的启用与严格模式位。
constexpr int kPolicyDynamicCode = 2, kPolicyCfg = 7, kPolicyUserShadowStack = 15;
constexpr DWORD kAcgProhibitDynamicCode = 0x1u, kCfgEnableCfg = 0x1u;
constexpr DWORD kCetEnableUserShadowStack = 0x1u, kCetStrictMode = 0x8u;
// 安全上限：配置 1 MiB、路径 260 字符、日志 msg 256 字节、.text 单次差异 65536 字节、JSON 嵌套 16 层。
constexpr size_t kMaxConfigBytes = 1024u * 1024u, kMaxPathChars = 260, kMaxMsgBytes = 256;
constexpr size_t kMaxDiffBytes = 65536;   // 单次写回上限：过大即视为版本错配，拒绝整节覆盖
constexpr int kMaxJsonDepth = 16;
// 全局日志阈值：0=DEBUG 1=INFO 2=WARN 3=ERROR；配置合并前按 INFO 过滤。
int g_log_level = 1;  // 0=DEBUG 1=INFO 2=WARN 3=ERROR；配置合并前按 INFO 过滤
// CardError：受控异常，携带 D02 退出码 rc、短码 code 与可读原因 msg，
// 供各阶段主动抛错并由 main 统一写 fatal 日志；不直接输出 stderr。
struct CardError : std::exception {       // 受控异常：rc 与短码取 D02 第 5 节
    int rc; const char* code; std::string msg;  // 退出码、错误短码与原因文本
    // 构造函数：输入退出码、D02 短码与原因文本，保存三项供 main 的 catch 分支记录 fatal。
    CardError(int r, const char* c, const std::string& m) : rc(r), code(c), msg(m) {}
    // what：覆盖 std::exception::what，返回 msg 的 C 字符串，供 std::exception 兜底分支使用。
    const char* what() const noexcept override { return msg.c_str(); }
};
```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，四个编译期宏中本卡仅使用 `CSKF_CONFIG_DEFAULT` 与 `CSKF_LOG_LEVEL_DEFAULT`，可用 `/DCSKF_*_DEFAULT=...` 覆盖。
检测/噪声：无独立行为，随主流程（配置合并、内存写回与恢复）触发；本段只有编译期声明与宏，不产生进程、文件或网络事件。

### 2. 宽窄字符转换、UTF-8 校验与十六进制/时间格式化

本段提供编码与格式化辅助：`utf8_from_wide`/`wide_from_utf8` 在命令行路径与 `_wfopen` 宽字符路径间转换，`valid_utf8` 严格校验 UTF-8，`hex_val`/`hex_u32`/`hex_u64`/`utc_now_ms` 服务 JSON 转义与日志字段。任一编码或校验失败返回空串或 `false`，由调用方按参数错误（`E_ARG`）或 JSON 错误（`E_JSON`）处理。

```cpp
// ntdll重映射解除钩子.cpp 第 2/15 段：宽窄字符转换、UTF-8 校验与十六进制/时间格式化
// ----------------------------- 编码、时间与 D02 JSON Lines 日志 -----------------------------
// utf8_from_wide：把宽字符命令行参数或路径按 UTF-8 编码为 std::string。
// 输入 w 为以 NUL 结尾的宽字符串；输出为 UTF-8 文本；空指针或转换失败返回空串，由调用方按参数错误处理。
// 两次 WideCharToMultiByte 分别查询含 NUL 的字节长度与写出实际字节。
std::string utf8_from_wide(const wchar_t* w) {  // 命令行与路径统一按 UTF-8 处理
    if (!w) return {};  // 空指针直接返回空串，避免调用转换 API
    int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);  // 首调取含 NUL 的字节数
    if (n <= 0) return {};  // 转换失败或长度为 0：返回空串
    std::string s(static_cast<size_t>(n), '\0');  // 按查询长度分配输出缓冲
    WideCharToMultiByte(CP_UTF8, 0, w, -1, &s[0], n, nullptr, nullptr);  // 二调写入 UTF-8 字节与结尾 NUL
    s.resize(static_cast<size_t>(n - 1)); return s;  // 去掉结尾 NUL 后返回
}
// wide_from_utf8：把 UTF-8 路径转为宽字符供 _wfopen 使用，避免 ANSI 代码页破坏中文路径。
// 输入 s 为 UTF-8 字节串；MB_ERR_INVALID_CHARS 拒绝非法序列；返回宽字符串，失败返回空串。
std::wstring wide_from_utf8(const std::string& s) {  // 用于 _wfopen，避免 ANSI 代码页破坏中文路径
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);  // 先查所需 wchar_t 数
    if (n <= 0) return {};  // 非法 UTF-8 或转换失败返回空串
    std::wstring w(static_cast<size_t>(n), L'\0');  // 分配含结尾 NUL 的宽字符缓冲
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, &w[0], n);  // 写入宽字符与 NUL
    w.resize(static_cast<size_t>(n - 1)); return w;  // 去掉结尾 NUL 返回
}
// valid_utf8：逐码点校验 UTF-8 字节串，拒绝截断、非法续字节、过长编码、代理项与超出 U+10FFFF。
// 输入 s 为待校验文本；返回 true 表示全部合法；false 时配置归 E_JSON(3)、路径归 E_ARG(1)。
bool valid_utf8(const std::string& s) {  // 拒绝超长编码、代理项与非法续字节
    size_t i = 0;  // 逐码点扫描下标
    while (i < s.size()) {  // 直到消费全部字节
        unsigned char c = static_cast<unsigned char>(s[i]);  // 取首字节并按无符号比较
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接合法
        int cont = (c & 0xE0) == 0xC0 ? 1 : ((c & 0xF0) == 0xE0 ? 2 : ((c & 0xF8) == 0xF0 ? 3 : -1));  // 由首字节前缀确定续字节数
        if (cont < 0 || i + static_cast<size_t>(cont) >= s.size()) return false;  // 非法首字节或序列被截断
        uint32_t cp = c & (cont == 1 ? 0x1Fu : cont == 2 ? 0x0Fu : 0x07u);  // 取首字节有效位作为码点初值
        if ((cont == 1 && cp < 2) || (cont == 3 && cp > 4)) return false;  // 拒绝 2 字节过长编码与 4 字节超范围首码点
        for (int k = 1; k <= cont; ++k) {  // 逐续字节拼入码点
            unsigned char cc = static_cast<unsigned char>(s[i + k]);  // 读取第 k 个续字节
            if ((cc & 0xC0) != 0x80) return false;  // 续字节必须为 10xxxxxx
            cp = (cp << 6) | (cc & 0x3Fu);  // 合并低 6 位
        }
        if ((cont == 2 && (cp < 0x800u || (cp >= 0xD800u && cp <= 0xDFFFu))) ||
            (cont == 3 && (cp < 0x10000u || cp > 0x10FFFFu))) return false;  // 拒绝 3 字节过长/代理项与 4 字节过长/超范围
        i += static_cast<size_t>(cont) + 1;  // 前进一个完整码点
    }
    return true;  // 全部字节合法
}
// hex_val：把单个十六进制字符转为 0..15，输入为 ASCII 字符，非十六进制返回 -1；
// 仅用于 JSON \uXXXX 与备份文件十六进制解析，不产生日志或 I/O。
int hex_val(char c) {  // 仅用于 JSON \uXXXX 与备份文件十六进制解析
    return c >= '0' && c <= '9' ? c - '0' :
           c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}
// hex_u32/hex_u64：把无符号整数格式化为大写 0x 十六进制文本，供日志中的 RVA、保护常量与基址字段使用；
// 输入为数值，返回栈缓冲构造的 std::string，无失败分支。
std::string hex_u32(uint32_t v) { char b[24]; std::snprintf(b, sizeof(b), "0x%X", v); return b; }
std::string hex_u64(uint64_t v) { char b[32]; std::snprintf(b, sizeof(b), "0x%llX", (unsigned long long)v); return b; }
// utc_now_ms：生成 D02 要求的 RFC 3339 UTC 毫秒时间戳（带 Z 后缀）。
// 输入为系统高精度时钟；输出为格式化字符串；时间 API 在本卡目标 Windows 10/11 上视为可用，不设回退。
std::string utc_now_ms() {  // RFC 3339 UTC 毫秒，必须带 Z
    FILETIME ft; GetSystemTimePreciseAsFileTime(&ft); SYSTEMTIME st; FileTimeToSystemTime(&ft, &st);  // 取高精度 UTC 文件时间并拆成系统时间字段
    char b[40]; std::snprintf(b, sizeof(b), "%04u-%02u-%02uT%02u-%02u-%02u.%03uZ",
        st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);  // 按固定宽度补零并附 Z
    return b;  // 返回时间戳文本
}
```
条件：见卡头前提；本段为纯内存计算与系统时间读取，无额外系统前提。
检测/噪声：无独立行为，随主流程（配置合并、日志输出、备份读写）触发；不产生文件、进程或网络事件。

### 3. Win32/NTSTATUS 描述、退出码归类与 JSON Lines 日志

本段实现 `win32_desc`/`ntstatus_desc` 错误文本映射、`nt_ok`/`nt_perm`/`status_exit_code` 状态归类，以及 `log_event` 的 `stderr` JSON Lines 输出。输入是各阶段事件名、级别、结果码、消息与可选 `err`/`bytes`，输出为单行 JSON 对象；低于 `g_log_level` 的日志直接丢弃，`msg` 中的换行被替换为空格并截断到 256 字节。

```cpp
// ntdll重映射解除钩子.cpp 第 3/15 段：Win32/NTSTATUS 描述、退出码归类与 JSON Lines 日志
// win32_desc：把常见 Win32 错误码映射为符号名加十进制，未知码输出 win32=<n>；
// 输入 GetLastError 结果，返回用于日志 err/msg 的单行文本，不调用 FormatMessage。
std::string win32_desc(DWORD e) {  // 常见错误码转名称，未知码输出 win32=<n>
    static const struct { DWORD code; const char* name; } k[] = {  // 静态对照表：仅收录本卡常见错误码
        {ERROR_SUCCESS, "ERROR_SUCCESS"}, {ERROR_FILE_NOT_FOUND, "ERROR_FILE_NOT_FOUND"},
        {ERROR_PATH_NOT_FOUND, "ERROR_PATH_NOT_FOUND"}, {ERROR_ACCESS_DENIED, "ERROR_ACCESS_DENIED"},
        {ERROR_INVALID_PARAMETER, "ERROR_INVALID_PARAMETER"}, {ERROR_NOACCESS, "ERROR_NOACCESS"},
        {ERROR_NOT_ENOUGH_MEMORY, "ERROR_NOT_ENOUGH_MEMORY"}};
    for (const auto& x : k) if (x.code == e) return std::string(x.name) + " (" + std::to_string(e) + ")";  // 命中返回「符号名 (十进制)」
    return "win32=" + std::to_string(e);  // 未命中保留原始十进制数值
}
// ntstatus_desc：把 NTSTATUS 映射为符号名加十六进制，未知码输出 ntstatus=0x...；
// 负责权限判定与失败原因日志，输入为原生 32 位状态值，不修改进程状态。
std::string ntstatus_desc(uint32_t st) {  // NTSTATUS 负责权限判定与失败原因日志
    static const struct { uint32_t code; const char* name; } k[] = {  // 静态对照表：覆盖打开/建节/映射阶段的常见状态
        {0, "STATUS_SUCCESS"}, {kStatusInvalidHandle, "STATUS_INVALID_HANDLE"},
        {kStatusInvalidParameter, "STATUS_INVALID_PARAMETER"}, {kStatusNoMemory, "STATUS_NO_MEMORY"},
        {kStatusAccessDenied, "STATUS_ACCESS_DENIED"}, {kStatusObjectNameNotFound, "STATUS_OBJECT_NAME_NOT_FOUND"},
        {kStatusObjectPathNotFound, "STATUS_OBJECT_PATH_NOT_FOUND"},
        {kStatusInvalidPageProtection, "STATUS_INVALID_PAGE_PROTECTION"},
        {kStatusPrivilegeNotHeld, "STATUS_PRIVILEGE_NOT_HELD"}, {kStatusInvalidImageFormat, "STATUS_INVALID_IMAGE_FORMAT"},
        {kStatusConflictingAddresses, "STATUS_CONFLICTING_ADDRESSES"}};
    for (const auto& x : k) if (x.code == st) return std::string(x.name) + " (" + hex_u32(st) + ")";  // 命中返回「符号名 (0x十六进制)」
    return "ntstatus=" + hex_u32(st);  // 未命中保留原始十六进制值
}
// nt_ok/nt_perm/status_exit_code：NTSTATUS 成功判定为最高位为 0；
// 仅 STATUS_ACCESS_DENIED 与 STATUS_PRIVILEGE_NOT_HELD 归权限类退出码 4（E_PERM），其余失败归 2（E_INTERNAL）。
bool nt_ok(uint32_t st) { return st < 0x80000000u; }  // NT_SUCCESS：最高位为 0
bool nt_perm(uint32_t st) { return st == kStatusAccessDenied || st == kStatusPrivilegeNotHeld; }
int status_exit_code(uint32_t st) { return nt_perm(st) ? 4 : 2; }
// level_from_str：把日志级别名转为 0..3 比较值，输入为配置字符串；
// 非 DEBUG/INFO/WARN/ERROR 返回 -1，由配置合并与参数校验归 E_ARG/E_VERIFY。
int level_from_str(const std::string& s) {
    return s == "DEBUG" ? 0 : s == "INFO" ? 1 : s == "WARN" ? 2 : s == "ERROR" ? 3 : -1;
}
// json_escape：把 msg/err 文本转义为单行合法 JSON 字符串内容（不含外层引号）；
// 按 RFC 8259 转义引号、反斜杠、换行、回车、制表与其余 <0x20 控制字符，UTF-8 字节原样保留。
std::string json_escape(const std::string& s) {  // 保证 msg/err 为单行合法 JSON 字符串
    std::string out;  // 逐字节累积转义结果
    for (unsigned char c : s) {  // 按无符号字节遍历，避免高位字节被当作负数
        if (c == '"') out += "\\\""; else if (c == '\\') out += "\\\\";  // 双引号与反斜杠加反斜杠转义
        else if (c == '\n') out += "\\n"; else if (c == '\r') out += "\\r";  // 换行与回车转成两字符转义
        else if (c == '\t') out += "\\t";  // 制表符转义
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof(b), "\\u%04X", c); out += b; }  // 其他 C0 控制字符转成 \u00XX
        else out += static_cast<char>(c);  // 可打印字节与 UTF-8 多字节序列原样保留
    }
    return out;  // 返回转义后的字符串内容
}
// log_event：按 D02 第 4 节向 stderr 输出一行 JSON Lines。输入 level（0..3）、event、rc（0..4）、
// msg（短句）、可选 err（非空才写）与 bytes（>=0 才写）；无返回值。
// 失败分支：level 低于 g_log_level 直接丢弃；msg 中 CR/LF 替换为空格并截断到 256 字节；
// stderr 写失败不改变程序退出码与流程。
void log_event(int level, const char* event, int rc, const std::string& msg,
               const std::string& err = "", long long bytes = -1) {
    if (level < g_log_level) return;  // 固定字段每行必出，可选字段不适用时省略，不写 null
    std::string safe = msg;  // 复制 msg 做单行净化
    for (char& c : safe) if (c == '\r' || c == '\n') c = ' ';  // 替换换行避免破坏 JSON Lines 一行一条
    if (safe.size() > kMaxMsgBytes) safe.resize(kMaxMsgBytes);  // 超长截断到 256 字节
    std::string line = "{\"ts\":\"" + utc_now_ms() + "\",\"level\":\"" +  // 按固定顺序拼 ts、level、component=ntdllremap、event、空 session_id/task_id、rc、msg
        (level == 0 ? "DEBUG" : level == 1 ? "INFO" : level == 2 ? "WARN" : "ERROR") +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + json_escape(safe) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(err) + "\"";  // 可选 err：非空才追加并转义
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);  // 可选 bytes：非负才追加，-1 表示省略
    std::fprintf(stderr, "%s\n", (line + "}").c_str()); std::fflush(stderr);  // 闭合对象并即时刷新 stderr
}
```
条件：见卡头前提；本段另需 `stderr` 可写（被重定向时由调用方把文件放在仅当前用户可读写的隔离目录，测试后删除）。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 含视图地址、RVA、保护常量与差异字节数，属于本机操作留痕，不含凭据与载荷。

### 4. 严格 JSON 解析器与字符串/转义解码

本段实现 `JsonParser` 的构造、空白跳过、位置查询与 `parse_string`：逐字节解析 JSON 字符串并解码简单转义与 `\uXXXX`，不构造 DOM。输入为完整配置文本引用，输出为解码后的字符串；未闭合字符串、未转义控制字符、非法转义或 `\uXXXX` 位数不足返回 `false`，由 `parse_json_object` 归 `E_JSON`（退出 3）。

```cpp
// ntdll重映射解除钩子.cpp 第 4/15 段：严格 JSON 解析器与字符串/转义解码
// ----------------------------- 严格 JSON 对象解析（只消费 log_level，拒绝 BOM/重复键等） -----------------------------
// JsonParser：单遍递归下降 RFC 8259 子集解析器，保存输入文本引用与当前下标 p_，
// 不构造 DOM；构造时不复制文本，调用期间 text 必须保持有效。
class JsonParser {
public:
    // 构造函数：输入完整 JSON 文本引用，初始化解析位置为 0；无失败分支。
    explicit JsonParser(const std::string& s) : s_(s) {}
    // skip_ws：跳过 JSON 允许的四种空白（空格、制表、回车、换行）；不修改其他字符。
    void skip_ws() { while (p_ < s_.size() && (s_[p_] == ' ' || s_[p_] == '\t' || s_[p_] == '\r' || s_[p_] == '\n')) ++p_; }
    // pos：返回当前解析下标，供外层判断顶层对象与尾随内容；无副作用。
    size_t pos() const { return p_; }
    // parse_string：解析起始于当前位置的 JSON 字符串，解码转义后写入 out。
    // 返回 true 表示遇到闭合引号；未闭合、未转义控制字符、非法转义或 \uXXXX 位数不足返回 false。
    // \uXXXX 按码点直出 1–3 字节 UTF-8，代理对不合并，合法性由外层 valid_utf8 兜底。
    bool parse_string(std::string& out) {
        if (p_ >= s_.size() || s_[p_] != '"') return false;  // 起始字符必须是双引号
        ++p_;  // 消费起始引号
        while (p_ < s_.size()) {  // 逐字节扫描到闭合引号或文本耗尽
            unsigned char c = static_cast<unsigned char>(s_[p_++]);  // 取当前字节并前移
            if (c == '"') return true;  // 未转义引号结束字符串
            if (c < 0x20) return false;  // 控制字符必须转义
            if (c != '\\') { out += static_cast<char>(c); continue; }  // 普通字节（含 UTF-8 多字节）原样写入
            if (p_ >= s_.size()) return false;  // 反斜杠后缺字符
            char e = s_[p_++];  // 读取转义类型字符
            if (e == '"' || e == '\\' || e == '/') out += e;  // 简单单字符转义
            else if (e == 'b') out += '\b'; else if (e == 'f') out += '\f';  // 退格与换页
            else if (e == 'n') out += '\n'; else if (e == 'r') out += '\r';  // 换行与回车
            else if (e == 't') out += '\t';  // 制表符
            else if (e == 'u') {  // \uXXXX 转 UTF-8；代理项按码点直出，合法 UTF-8 由外层校验
                if (p_ + 4 > s_.size()) return false;  // 剩余字节不足 4 位十六进制
                unsigned cp = 0;  // 累加 4 位十六进制码元
                for (int k = 0; k < 4; ++k) { int h = hex_val(s_[p_ + k]); if (h < 0) return false; cp = (cp << 4) | h; }  // 逐位校验并拼入码点
                p_ += 4;  // 前移 4 位
                if (cp < 0x80) out += static_cast<char>(cp);  // 1 字节：ASCII
                else if (cp < 0x800) { out += char(0xC0 | (cp >> 6)); out += char(0x80 | (cp & 0x3F)); }  // 2 字节：0xC0 起始 + 续字节
                else { out += char(0xE0 | (cp >> 12)); out += char(0x80 | ((cp >> 6) & 0x3F)); out += char(0x80 | (cp & 0x3F)); }  // 3 字节：0xE0 起始 + 两个续字节
            } else return false;  // 未知转义字符非法
        }
        return false;  // 未闭合字符串
    }
```
条件：见卡头前提；本段另需输入文本已由外层限制在 1 MiB 内且为合法 UTF-8 无 BOM。
检测/噪声：无独立行为，随主流程（配置合并）触发；内存解析不产生文件或进程事件。
### 5. JSON 值递归校验与顶层对象解析

本段补齐 `JsonParser::parse_value`，对字符串、嵌套对象/数组、字面量与数字做 RFC 8259 语法校验（仅字符串值被消费，其余值只判类型），并由 `parse_json_object` 完成 UTF-8/BOM/顶层对象/重复键/尾随内容检查。输入为已限长的配置文本，输出为字段表与 `dup` 标记；任何语法或重复键错误返回 `false`，由 `load_config` 归 `E_JSON`（退出 3）。

```cpp
// ntdll重映射解除钩子.cpp 第 5/15 段：JSON 值递归校验与顶层对象解析
    // parse_value：解析并校验一个 JSON 值。字符串值解码写入 out 并置 is_string=true；
    // 对象/数组/字面量/数字只做语法校验并置 is_string=false（本卡不消费其值），返回 false 表示值非法。
    // 输入 depth 为嵌套层数，超过 kMaxJsonDepth(16) 直接拒绝，防止恶意深嵌套。
    bool parse_value(std::string* out, bool* is_string, int depth) {
        if (depth > kMaxJsonDepth) return false;  // 嵌套深度上限保护
        skip_ws();  // 跳过值前空白
        if (p_ >= s_.size()) return false;  // 文本结束仍缺少值
        if (s_[p_] == '"') {  // 字符串值：解码并标记
            std::string v; if (!parse_string(v)) return false;  // 解析失败即语法错误
            if (out) *out = v;  // 可选写回解码文本
            if (is_string) *is_string = true;  // 标记为字符串，供 log_level 类型校验
            return true;
        }
        if (s_[p_] == '{' || s_[p_] == '[') {  // 嵌套对象/数组递归校验，本卡不消费其值
            char close = s_[p_] == '{' ? '}' : ']';  // 记录匹配的结束括号
            ++p_; skip_ws();  // 消费起始括号并跳过空白
            if (p_ < s_.size() && s_[p_] == close) { ++p_; return true; }  // 空对象/空数组直接合法
            for (;;) {  // 逐成员/逐元素校验到结束括号
                if (close == '}') {  // 对象成员需 "key": value
                    std::string k; if (!parse_string(k)) return false;  // 键必须是合法字符串
                    skip_ws(); if (p_ >= s_.size() || s_[p_] != ':') return false;  // 键后必须是冒号
                    ++p_;  // 消费冒号
                }
                std::string d; bool ds = false;  // 子值解析结果为临时缓冲
                if (!parse_value(&d, &ds, depth + 1)) return false;  // 递归校验，深度加一
                skip_ws();  // 跳到分隔符或结束括号
                if (p_ < s_.size() && s_[p_] == ',') { ++p_; continue; }  // 逗号后处理下一项
                if (p_ < s_.size() && s_[p_] == close) { ++p_; return true; }  // 匹配结束括号则成功
                return false;  // 既非逗号也非结束括号即语法错误
            }
        }
        for (const char* lit : {"true", "false", "null"}) {  // 字面量前缀匹配
            size_t n = std::strlen(lit);  // 取字面量长度
            if (s_.compare(p_, n, lit) == 0) { p_ += n; if (is_string) *is_string = false; return true; }  // 匹配则前移并标记非字符串
        }
        size_t start = p_; bool digits = false;  // 数字按 RFC 8259 校验，不消费
        if (s_[p_] == '-') ++p_;  // 可选负号
        while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') { ++p_; digits = true; }  // 整数部分
        if (p_ < s_.size() && s_[p_] == '.') { ++p_; while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') { ++p_; digits = true; } }  // 可选小数部分必须有数字
        if (p_ < s_.size() && (s_[p_] == 'e' || s_[p_] == 'E')) {  // 可选指数部分
            ++p_; if (p_ < s_.size() && (s_[p_] == '+' || s_[p_] == '-')) ++p_;  // 指数可选正负号
            bool ed = false;  // 指数数字标记
            while (p_ < s_.size() && s_[p_] >= '0' && s_[p_] <= '9') { ++p_; ed = true; }  // 指数数字
            if (!ed) return false;  // 指数后无数字即非法
        }
        if (!digits) return false;  // 整数字段至少一位数字
        if (out) *out = s_.substr(start, p_ - start);  // 可选写回数字词法原文
        if (is_string) *is_string = false;  // 标记非字符串
        return true;  // 数字合法
    }
private:
    const std::string& s_;  // 输入文本引用（非拥有）
    size_t p_ = 0;  // 当前解析下标
};
// parse_json_object：把配置文本解析成顶层对象字段表 out（键 -> 值文本与是否字符串），
// 并置 dup 标记重复键；输入 text，输出 out/dup，返回 true 表示语法合法。
// 失败分支：空文件、超 1 MiB、非法 UTF-8、UTF-8 BOM、顶层非对象、语法错误、重复键或尾随内容。
bool parse_json_object(const std::string& text,
                       std::map<std::string, std::pair<std::string, bool>>& out, bool& dup) {
    dup = false;  // 先清零重复键标记
    if (text.empty() || text.size() > kMaxConfigBytes || !valid_utf8(text)) return false;  // 空/超限/非法 UTF-8 一律拒绝
    if (text.size() >= 3 && (unsigned char)text[0] == 0xEF && (unsigned char)text[1] == 0xBB &&
        (unsigned char)text[2] == 0xBF) return false;  // D02 拒绝 BOM
    JsonParser jp(text); jp.skip_ws();  // 构造解析器并跳过前导空白
    if (jp.pos() >= text.size() || text[jp.pos()] != '{') return false;  // 顶层须为对象
    ++jp.pos(); jp.skip_ws();  // 消费左花括号并跳过空白
    if (jp.pos() < text.size() && text[jp.pos()] == '}') { ++jp.pos(); jp.skip_ws(); return jp.pos() == text.size(); }  // 空对象 {} 仅允许尾随空白
    for (;;) {  // 逐个解析 "key": value 成员
        std::string k; if (!jp.parse_string(k)) return false;  // 键必须是合法字符串
        jp.skip_ws(); if (jp.pos() >= text.size() || text[jp.pos()] != ':') return false;  // 键后必须有冒号
        std::string v; bool is_str = false;  // 接收值文本与字符串标记
        if (!jp.parse_value(&v, &is_str, 1)) return false;  // 解析值并计入第一层嵌套
        if (!out.emplace(k, std::make_pair(v, is_str)).second) dup = true;  // 重复键按 E_JSON 拒绝
        jp.skip_ws();  // 跳过值后空白
        if (jp.pos() < text.size() && text[jp.pos()] == ',') { ++jp.pos(); continue; }  // 逗号继续下一成员
        if (jp.pos() < text.size() && text[jp.pos()] == '}') { ++jp.pos(); break; }  // 右花括号结束对象
        return false;  // 分隔符非法
    }
    jp.skip_ws(); return jp.pos() == text.size();  // 拒绝尾随内容
}
```
条件：见卡头前提；本段另需输入文本已由调用方限制在 1 MiB 内，且调用方对 `dup` 与解析失败统一归 `E_JSON`（退出 3）。
检测/噪声：无独立行为，随主流程（配置合并）触发；内存解析不产生文件或进程事件。

### 6. ntdll 原生函数原型、导出解析与 OBJECT_ATTRIBUTES 初始化

本段声明 `NtOpenSection` 等六个运行时函数指针类型并汇总为 `NtdllApi`，用 `get_export`/`resolve_api` 从当前进程已加载的 `ntdll.dll` 与 `kernel32.dll` 按名取址（不链接 `ntdll.lib`），再由 `init_obj_attr` 构造 NT 对象属性。输入为模块句柄与 NT 路径，输出为函数指针表或初始化后的 `OBJECT_ATTRIBUTES`；任一导出缺失抛 `CardError(2, "E_INTERNAL")`。取到的入口可能已被挂钩，这是本方法的固有自指限制。

```cpp
// ntdll重映射解除钩子.cpp 第 6/15 段：ntdll 原生函数原型、导出解析与 OBJECT_ATTRIBUTES 初始化
// ----------------------------- ntdll 函数动态原型与解析 -----------------------------
// 不链接 ntdll.lib；按导出名在当前已加载 ntdll 上取地址。若入口已被挂钩，取到的是钩子入口，
// 通常仍经跳板进入真实系统调用；这是本方法固有的自指限制，解析成功不代表解析路径干净。
using FN_NtOpenSection = LONG (WINAPI*)(PHANDLE, ACCESS_MASK, POBJECT_ATTRIBUTES);
using FN_NtCreateSection = LONG (WINAPI*)(PHANDLE, ACCESS_MASK, POBJECT_ATTRIBUTES, PLARGE_INTEGER, ULONG, ULONG, HANDLE);
using FN_NtMapViewOfSection = LONG (WINAPI*)(HANDLE, HANDLE, PVOID*, ULONG_PTR, SIZE_T, PLARGE_INTEGER, PSIZE_T, ULONG, ULONG, ULONG);
using FN_NtUnmapViewOfSection = LONG (WINAPI*)(HANDLE, PVOID);
using FN_NtClose = LONG (WINAPI*)(HANDLE);
using FN_GetProcessMitigationPolicy = BOOL (WINAPI*)(HANDLE, int, PVOID, SIZE_T);
// NtdllApi：运行时解析出的六个导出指针集合，供干净视图获取、清理与缓解策略查询复用；
// 任一成员为 nullptr 表示解析未完成，调用方不得解引用。
struct NtdllApi {
    FN_NtOpenSection open_section = nullptr; FN_NtCreateSection create_section = nullptr;
    FN_NtMapViewOfSection map_view = nullptr; FN_NtUnmapViewOfSection unmap_view = nullptr;
    FN_NtClose close = nullptr; FN_GetProcessMitigationPolicy get_mitigation = nullptr;
};
// get_export：按导出名从模块 mod 取函数指针。模板参数 Fn 指定目标函数指针类型；
// 返回转换后的函数指针；GetProcAddress 返回 nullptr 时抛 CardError(2, "E_INTERNAL")。
template <typename Fn> Fn get_export(HMODULE mod, const char* name) {
    FARPROC p = GetProcAddress(mod, name);  // 在当前已加载模块中按名查导出
    if (!p) throw CardError(2, "E_INTERNAL", std::string("GetProcAddress failed: ") + name);  // 缺失导出按内部错误退出 2
    return reinterpret_cast<Fn>(p);  // 转为调用方声明的原生原型
}
// resolve_api：解析 ntdll 的五个 NT 导出与 kernel32 的 GetProcessMitigationPolicy。
// 无输入参数，返回填齐的 NtdllApi；模块句柄或任一导出缺失均抛 CardError(2, "E_INTERNAL")。
NtdllApi resolve_api() {
    HMODULE nt = GetModuleHandleW(kNtdllName), k32 = GetModuleHandleW(L"kernel32.dll");  // 取系统已加载模块，不增加引用计数
    if (!nt || !k32) throw CardError(2, "E_INTERNAL", "GetModuleHandleW(ntdll/kernel32) failed");  // 模块缺失直接失败
    NtdllApi api;  // 默认所有指针为空
    api.open_section = get_export<FN_NtOpenSection>(nt, "NtOpenSection");  // 打开 \KnownDlls\ntdll.dll 节对象
    api.create_section = get_export<FN_NtCreateSection>(nt, "NtCreateSection");  // 以 SEC_IMAGE 建节
    api.map_view = get_export<FN_NtMapViewOfSection>(nt, "NtMapViewOfSection");  // 映射只读干净视图
    api.unmap_view = get_export<FN_NtUnmapViewOfSection>(nt, "NtUnmapViewOfSection");  // 清理时解除视图
    api.close = get_export<FN_NtClose>(nt, "NtClose");  // 清理时关闭 Section 句柄
    api.get_mitigation = get_export<FN_GetProcessMitigationPolicy>(k32, "GetProcessMitigationPolicy");  // 查询 ACG/CFG/CET 策略
    return api;  // 返回完整函数表
}
// init_obj_attr：填充 UNICODE_STRING 与 OBJECT_ATTRIBUTES 供 NtOpenSection 使用。
// 输入 oa/us 引用与 NT 对象路径 name；无返回值；Length 以字节计且不含 NUL，
// OBJ_CASE_INSENSITIVE(0x40) 用于 NT 对象名不区分大小写比较；name 必须在调用期内有效。
void init_obj_attr(OBJECT_ATTRIBUTES& oa, UNICODE_STRING& us, PCWSTR name) {
    // UNICODE_STRING.Length 以字节计且不含结尾 NUL；OBJ_CASE_INSENSITIVE 用于 NT 对象名。
    us.Length = (USHORT)(std::wcslen(name) * sizeof(wchar_t));  // 计算不含 NUL 的字节长度
    us.MaximumLength = (USHORT)(us.Length + sizeof(wchar_t)); us.Buffer = const_cast<PWSTR>(name);  // 最大长度含 NUL，缓冲区指向只读常量路径
    oa = {sizeof(OBJECT_ATTRIBUTES), nullptr, &us, kObjCaseInsensitive, nullptr, nullptr};  // RootDirectory/SecurityDescriptor 等留空
}
```
条件：见卡头前提；本段另需当前进程已加载 `ntdll.dll` 与 `kernel32.dll`（Windows 默认状态），且 `GetProcAddress` 可取到六个导出。
检测/噪声：`GetModuleHandleW`/`GetProcAddress` 在正常进程加载中普遍存在，不单独对应解除钩子行为；解析失败退出 2 时尚未映射干净视图或改写内存。

### 7. 命令行解析与路径/来源参数校验

本段定义 `Options` 并解析 `--help`/`--selftest`/`--restore`/`--config`/`--log-level`/`--source`/`--backup`，由 `validate_path` 拒绝空路径、超 260 字符、含 `..` 或非法 UTF-8 的备份/配置路径。输入为宽字符命令行，输出为已校验的选项结构；未知选项、缺值、非法 `--source`/`--log-level` 或非法路径抛 `CardError(1, "E_ARG")`。

```cpp
// ntdll重映射解除钩子.cpp 第 7/15 段：命令行解析与路径/来源参数校验
// ----------------------------- 命令行与 D02 四层配置 -----------------------------
// Options：合并前的命令行选项。开关 help/selftest/restore 与显式配置标记 explicit_config；
// cli_config/cli_log_level 保存命令行覆盖值，source（默认 auto）与 backup（默认 kDefaultBackup）
// 为本卡自有选项，不从 JSON 或环境变量读取。
struct Options {
    bool help = false, selftest = false, restore = false, explicit_config = false;
    std::string cli_config, cli_log_level, source = "auto", backup = kDefaultBackup;
};
// validate_path：校验配置与备份路径，输入 UTF-8 字符串，返回 true 表示 1..260 字符、
// 合法 UTF-8、不含 NUL 与 ".."；失败由 parse_args 归 E_ARG(1)，防止目录穿越与截断。
bool validate_path(const std::string& p) {
    return !p.empty() && p.size() <= kMaxPathChars && valid_utf8(p) &&
           p.find('\0') == std::string::npos && p.find("..") == std::string::npos;
}
// env_or：读取环境变量；输入变量名与未设置/空串时的回退值。
// 返回非空环境变量文本或 fallback，用于确定默认配置文件路径（D02 空环境变量不覆盖）。
std::string env_or(const char* name, const char* fallback) {
    const char* v = std::getenv(name);  // 读取当前进程环境变量
    return (v && *v) ? std::string(v) : std::string(fallback);  // 空串按未设置处理
}
// parse_args：解析宽字符命令行并写入 Options。输入 argc/argv，返回已填充的 Options；
// 每轮先转 UTF-8 再比对；未知选项、缺值、非法 source/log-level 或路径均抛 CardError(1, "E_ARG")。
Options parse_args(int argc, wchar_t** argv) {
    Options o;  // 以默认 source=auto 与默认备份路径初始化
    for (int i = 1; i < argc; ++i) {  // 跳过 argv[0] 逐个扫描选项
        std::string a = utf8_from_wide(argv[i]);  // 转为 UTF-8 便于比较与错误文本
        // value lambda：读取当前选项的下一个参数并转 UTF-8；按引用捕获 i/argc/argv，
        // 缺值时抛 CardError(1, "E_ARG") 并带上选项名，成功时前移 i 跳过已消费值。
        auto value = [&](const char* opt) -> std::string {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string("missing value for ") + opt);  // 缺值直接失败
            return utf8_from_wide(argv[++i]);  // 取下一参数并前进下标
        };
        if (a == "--help") o.help = true;  // 仅置位，main 打印用法后退出 0
        else if (a == "--selftest") o.selftest = true;  // 只读比对模式
        else if (a == "--restore") o.restore = true;  // 按备份恢复原字节模式
        else if (a == "--config") { o.cli_config = value("--config"); o.explicit_config = true; }  // 显式 JSON 路径必须可读
        else if (a == "--log-level") o.cli_log_level = value("--log-level");  // 合法性在参数尾部统一校验
        else if (a == "--source") o.source = value("--source");  // 干净来源选择
        else if (a == "--backup") o.backup = value("--backup");  // 备份文件路径
        else throw CardError(1, "E_ARG", "unknown option: " + a);  // 其他参数一律拒绝
    }
    if (o.source != "auto" && o.source != "known" && o.source != "system")
        throw CardError(1, "E_ARG", "--source must be auto, known or system");  // 来源超出枚举
    if (!validate_path(o.backup) || (o.explicit_config && !validate_path(o.cli_config)))
        throw CardError(1, "E_ARG", "--backup/--config path invalid");  // 备份与显式配置路径校验
    if (!o.cli_log_level.empty() && level_from_str(o.cli_log_level) < 0)
        throw CardError(1, "E_ARG", "--log-level must be DEBUG/INFO/WARN/ERROR");  // 命令行日志级别枚举校验
    return o;  // 返回选项
}
```
条件：见卡头前提；本段另需命令行由 `CommandLineToArgvW` 解析为 UTF-16 参数，路径不含目录穿越片段 `..`。
检测/噪声：无独立行为，随主流程（参数校验）触发；只读命令行与环境变量，不产生文件或进程事件；`--help` 分支不创建映射、不写内存。

### 8. 配置文件读取与四层配置合并

本段实现 `read_config_text` 与 `load_config`：先按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」定位并读取配置，再合并 `<LOG_LEVEL>` 并更新 `g_log_level`。输入为已解析的 `Options`，输出为 `config.load`/`config.unknown`/`config.loaded` 日志；显式配置不可读归 1、权限拒绝归 4、超限或 JSON 错误归 3、字段类型或枚举不符归 3（`E_VERIFY`）。

```cpp
// ntdll重映射解除钩子.cpp 第 8/15 段：配置文件读取与四层配置合并
// read_config_text：按 UTF-16 路径分块读取配置文件文本，限制最大 1 MiB。
// 输入 path 与 explicit_path（是否显式 --config/CSKF_CONFIG），返回文本；默认文件不存在返回空串跳过文件层，
// 显式路径不存在归 E_ARG(1)，拒绝访问归 E_PERM(4)，其他读取错误归 2，超限归 E_JSON(3)。
std::string read_config_text(const std::string& path, bool explicit_path) {
    // 显式 --config/CSKF_CONFIG 不存在退出 1；默认 ./cskf.json 不存在跳过文件层继续合并。
    std::wstring wp = wide_from_utf8(path);  // 转宽字符以支持中文路径
    if (wp.empty()) throw CardError(1, "E_ARG", "config path cannot be decoded");  // 非法 UTF-8 路径归参数错误
    FILE* f = _wfopen(wp.c_str(), L"rb");  // 二进制模式打开，避免换行转换影响 UTF-8 校验
    if (!f) {  // 打开失败按来源与 Win32 错误码分类
        DWORD e = GetLastError();  // 保留原始错误码
        if (!explicit_path && (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)) return {};  // 默认路径缺失跳过文件层
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");  // 拒绝访问归权限类退出 4
        throw CardError(1, "E_ARG", "config open failed: " + win32_desc(e));  // 其他打开失败归 E_ARG
    }
    std::string text; char buf[4096];  // 文本累积缓冲与 4 KiB 读取块
    for (;;) {  // 分块读到 EOF 或超限
        size_t n = std::fread(buf, 1, sizeof(buf), f);  // 单次最多读 4096 字节
        if (n > 0) {  // 本轮有数据才追加
            if (text.size() + n > kMaxConfigBytes) { std::fclose(f); throw CardError(3, "E_JSON", "config > 1 MiB"); }  // 超过 1 MiB 关闭文件并归 E_JSON
            text.append(buf, n);  // 追加本块字节
        }
        if (n < sizeof(buf)) {  // 短读意味着 EOF 或错误
            DWORD e = GetLastError();  // 取最近错误码
            if (std::ferror(f)) { std::fclose(f);
                throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                                e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "config read failed"); }  // 读取错误按权限 4 / 其他 2 分类
            break;  // 正常 EOF 结束循环
        }
    }
    std::fclose(f); return text;  // 关闭句柄并返回完整文本
}
// load_config：按 D02 四层优先级合并 <LOG_LEVEL> 并更新全局 g_log_level。
// 输入已解析选项 o；无返回值；输出 config.load/config.unknown/config.loaded 日志；
// 失败分支：JSON 错误 E_JSON(3)、字段类型或枚举不符 E_VERIFY(3)，显式配置错误直接透传 read_config_text 的退出码。
void load_config(const Options& o) {
    std::string path = o.explicit_config ? o.cli_config : env_or("CSKF_CONFIG", CSKF_CONFIG_DEFAULT);  // 入口路径：命令行 > CSKF_CONFIG > 编译宏
    bool explicit_path = o.explicit_config || std::getenv("CSKF_CONFIG") != nullptr;  // 环境变量非空或命令行显式即视为显式路径
    log_event(1, "config.load", 0, "resolving config by D02 priority", "", 0);  // 记录开始按优先级解析配置
    std::map<std::string, std::pair<std::string, bool>> fields;  // 顶层字段表（值文本与是否字符串）
    std::string text = read_config_text(path, explicit_path);  // 读取配置；默认文件缺失时为空串
    if (!text.empty()) {  // 仅对非空文件做 JSON 解析
        bool dup = false;  // 重复键标记
        if (!parse_json_object(text, fields, dup) || dup) throw CardError(3, "E_JSON", "invalid JSON or duplicate key");  // 语法错误或重复键归 E_JSON
        if (fields.size() > 1) log_event(2, "config.unknown", 0, "unknown JSON fields ignored",
                                         "", (long long)(fields.size() - 1));  // 未知字段只记一次计数 WARN，不打印字段名与值
    }
    std::string level = CSKF_LOG_LEVEL_DEFAULT;  // 第 4 层：编译期默认宏
    auto it = fields.find("log_level");          // 第 3 层：JSON 字段
    if (it != fields.end()) {  // JSON 中提供 log_level
        if (!it->second.second) throw CardError(3, "E_VERIFY", "log_level must be a string");  // 非字符串类型不符
        level = it->second.first;  // 采用 JSON 值
    }
    if (const char* e = std::getenv("CSKF_LOG_LEVEL")) if (*e) level = e;  // 第 2 层：环境变量（非空才覆盖）
    if (!o.cli_log_level.empty()) level = o.cli_log_level;                 // 第 1 层：命令行（最高优先级）
    int lv = level_from_str(level);  // 校验最终级别枚举
    if (lv < 0) throw CardError(3, "E_VERIFY", "log_level not in DEBUG/INFO/WARN/ERROR");  // 非法枚举归 E_VERIFY
    g_log_level = lv;  // 更新全局日志阈值，影响此后所有 log_event
    log_event(1, "config.loaded", 0, "config loaded: log_level=" + level +
              " source=" + o.source + " selftest=" + (o.selftest ? "1" : "0") +
              " restore=" + (o.restore ? "1" : "0"), "", 0);  // 摘要只记日志级别与模式标记，不打印配置内容
}
```
条件：见卡头前提；本段另需可选 `cskf.json`（≤1 MiB、UTF-8 无 BOM、顶层对象、禁止重复键）；显式 `--config`/`CSKF_CONFIG` 指向的文件必须存在且可读。
检测/噪声：读取配置文件本身不产生目标侧改动；`config.loaded` 只记日志级别与模式标记，不打印配置内容；默认配置文件读取被拒时退出 4。
### 9. PE 头/节表解析与 .text 节定位

本段定义 `PeInfo` 与节名/节跨度辅助，并实现 `parse_pe`：按 `IMAGE_DOS_HEADER.e_lfanew` → `IMAGE_NT_HEADERS64` → `IMAGE_SECTION_HEADER[]` 校验已加载 `ntdll` 与干净视图的 PE32+/AMD64 结构，同时记录可读可执行的 `.text` 节索引与跨度并输出 `pe.parsed`。输入为映射基址与视图长度，输出为 `PeInfo`；任何结构越界或 `.text` 缺失抛 `CardError(3, "E_VERIFY")`。

```cpp
// ntdll重映射解除钩子.cpp 第 9/15 段：PE 头/节表解析与 .text 节定位
// ----------------------------- PE 节表解析与逐节比对 -----------------------------
// PeInfo：从一侧 PE 映像解析出的只读元数据。base 为映像起始地址，size_of_image/section_alignment/
// time_date_stamp 来自 NT 头；sections 按文件顺序保存节头，text_index/has_text/text_span 定位唯一可写目标节。
struct PeInfo {
    const uint8_t* base = nullptr; uint32_t size_of_image = 0, section_alignment = 0, time_date_stamp = 0;
    std::vector<IMAGE_SECTION_HEADER> sections; size_t text_index = 0; bool has_text = false; uint32_t text_span = 0;
};
// section_name：把 IMAGE_SECTION_HEADER.Name 的 8 字节非 NUL 结尾数组转为 std::string。
// 输入节头引用，返回节名；供两侧节名匹配与 .text 判定，无失败分支。
std::string section_name(const IMAGE_SECTION_HEADER& s) {  // 节名最多 8 字节，非 NUL 结尾
    std::string n;  // 逐字节累积节名
    for (size_t i = 0; i < IMAGE_SIZEOF_SHORT_NAME && s.Name[i] != 0; ++i) n += char(s.Name[i]);  // 最多取 8 字节且遇 NUL 停止
    return n;  // 返回节名
}
// section_span：计算单节参与比对的有效字节数。内存中按 VirtualSize 展开，文件有效字节不超过 SizeOfRawData，
// 取两者较小者避免读取未初始化的 BSS 或越界原始数据；输入节头，返回字节数。
uint32_t section_span(const IMAGE_SECTION_HEADER& s) {
    // 内存中按 VirtualSize 展开，文件有效字节不超过 SizeOfRawData；取较小者作为比对范围。
    if (s.SizeOfRawData == 0) return s.VirtualSize;  // 纯 BSS 节按虚拟大小
    if (s.VirtualSize == 0) return s.SizeOfRawData;  // 无虚拟大小时退回原始大小
    return s.VirtualSize < s.SizeOfRawData ? s.VirtualSize : s.SizeOfRawData;  // 常规情况取较小者
}
// parse_pe：解析并校验一侧 PE32+/AMD64 映像头与节表，定位可读可执行的 .text 节。
// 输入 base（映像起始地址）、view_size（视图字节数）、role（日志中标识 loaded/clean）；
// 返回 PeInfo；任一结构非法、越界或 .text 缺失均通过 fail lambda 抛 CardError(3, "E_VERIFY")，
// 成功时写一条 DEBUG 级 pe.parsed 日志（含 SizeOfImage、节数、.text RVA/跨度与时间戳）。
PeInfo parse_pe(const uint8_t* base, size_t view_size, const char* role) {
    PeInfo info; info.base = base;  // 记录本次解析的映像基址
    // fail lambda：按引用捕获 role，统一抛出带侧别标识的 E_VERIFY 受控异常（退出 3）。
    auto fail = [&](const char* why) { throw CardError(3, "E_VERIFY", std::string("PE parse failed (") + role + "): " + why); };
    if (view_size < sizeof(IMAGE_DOS_HEADER)) fail("view smaller than DOS header");  // 视图至少容纳完整 DOS 头
    const IMAGE_DOS_HEADER* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);  // 按 DOS 头布局解释起始字节
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew < 0) fail("bad MZ or e_lfanew");  // 校验 MZ 签名与正向 NT 头偏移
    size_t nt_off = static_cast<size_t>(dos->e_lfanew);  // 转为无符号偏移
    if (nt_off > view_size || view_size - nt_off < sizeof(IMAGE_NT_HEADERS64)) fail("NT headers out of bounds");  // 拒绝 NT 头越界或截断
    const IMAGE_NT_HEADERS64* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + nt_off);  // 定位 NT 头
    if (nt->Signature != IMAGE_NT_SIGNATURE) fail("PE signature missing");  // 校验 PE\0\0 签名
    if (nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) fail("Machine is not AMD64");  // 仅接受 AMD64
    if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) fail("optional header is not PE32+");  // 仅接受 PE32+ 可选头 0x20B
    uint16_t nsec = nt->FileHeader.NumberOfSections;  // 读取节数量
    if (nsec == 0 || nsec > 96) fail("invalid NumberOfSections");  // 拒绝空节表或异常节数
    size_t sec_off = nt_off + offsetof(IMAGE_NT_HEADERS64, OptionalHeader) + nt->FileHeader.SizeOfOptionalHeader;  // 节表紧随可选头
    if (sec_off > view_size || view_size - sec_off < size_t(nsec) * sizeof(IMAGE_SECTION_HEADER)) fail("section table out of bounds");  // 节表必须完整落在视图内
    uint32_t image_size = nt->OptionalHeader.SizeOfImage;  // 读取映像总大小
    if (image_size == 0 || image_size > view_size) fail("SizeOfImage exceeds mapped view");  // 映像大小必须为正且不超过视图
    info.size_of_image = image_size; info.section_alignment = nt->OptionalHeader.SectionAlignment;  // 保存供跨侧一致性检查
    info.time_date_stamp = nt->FileHeader.TimeDateStamp;  // 两侧时间戳仅记录，允许热补丁差异
    const IMAGE_SECTION_HEADER* raw = reinterpret_cast<const IMAGE_SECTION_HEADER*>(base + sec_off);  // 节表起始指针
    for (size_t i = 0; i < nsec; ++i) {  // 逐节校验范围并寻找 .text
        info.sections.push_back(raw[i]);  // 按文件顺序保存节头
        uint64_t end = uint64_t(raw[i].VirtualAddress) + uint64_t(section_span(raw[i]));  // 节有效范围末尾 RVA
        if (end > image_size) fail("section range exceeds SizeOfImage");  // 节范围不得越过 SizeOfImage
        DWORD f = raw[i].Characteristics;  // 取节特征位
        if (section_name(raw[i]) == ".text" && (f & IMAGE_SCN_CNT_CODE) &&
            (f & IMAGE_SCN_MEM_EXECUTE) && (f & IMAGE_SCN_MEM_READ) && !info.has_text) {  // 首个名为 .text 且代码/可执行/可读的节为写回目标
            info.has_text = true; info.text_index = i; info.text_span = section_span(raw[i]);  // 记录索引与比对跨度
        }
    }
    if (!info.has_text || info.text_span == 0) fail("readable executable .text section not found");  // 目标节缺失或为空则拒绝后续操作
    log_event(0, "pe.parsed", 0, std::string(role) + " PE parsed: SizeOfImage=" +
              hex_u32(info.size_of_image) + " sections=" + std::to_string(info.sections.size()) +
              " .text_rva=" + hex_u32(info.sections[info.text_index].VirtualAddress) +
              " .text_span=" + hex_u32(info.text_span) +
              " timestamp=" + hex_u32(info.time_date_stamp), "", 0);  // DEBUG 级解析摘要，不含映像内容
    return info;  // 返回已校验元数据
}
```
条件：见卡头前提；本段另需两侧映像均为 AMD64 PE32+ 且存在可读可执行的 `.text` 节；`role` 仅用于日志区分 loaded/clean。
检测/噪声：无独立行为，随主流程（只读自检、正常回写与 `--restore`）触发；`pe.parsed` 为 DEBUG 级日志，解析本身不产生系统遥测。

### 10. 逐节差异统计与 .text 写回字节收集

本段定义 `DiffByte`/`CompareResult` 并实现 `compare_sections`：先核对两侧 `SizeOfImage` 及每节名称、RVA、跨度一致，再逐字节比对并统计差异字节数与连续区间数。仅 `.text` 的差异字节（含 RVA、原字节、干净字节）被收集用于写回与回滚，超过 65536 字节上限抛 `E_VERIFY`（退出 3）；每节输出一条 `section.diff` 日志。

```cpp
// ntdll重映射解除钩子.cpp 第 10/15 段：逐节差异统计与 .text 写回字节收集
// DiffByte：单个差异字节记录。rva 相对模块基址，original 为已加载字节，clean 为干净副本字节，
// 两字节既用于写回与回读校验，也用于失败回滚和 --restore 备份。
struct DiffByte { uint32_t rva; uint8_t original, clean; };  // RVA 相对模块基址；两字节用于写回与回滚
// CompareResult：比对汇总。text_diffs 为 .text 差异字节清单，total_diff_bytes 为全节总差异字节数，
// text_diff_ranges 为 .text 连续差异区间数（用于 stdout 自检摘要）。
struct CompareResult { std::vector<DiffByte> text_diffs; uint64_t total_diff_bytes = 0; uint32_t text_diff_ranges = 0; };
// compare_sections：按 PE 节表逐节比对已加载与干净映像，返回差异清单与统计。
// 输入 loaded/clean 两个 PeInfo；输出 CompareResult；每节写一条 INFO 级 section.diff（bytes=该节差异数）。
// 失败分支：SizeOfImage 或任一节布局不一致、.text 差异超过 kMaxDiffBytes(65536) 均抛 CardError(3, "E_VERIFY")。
CompareResult compare_sections(const PeInfo& loaded, const PeInfo& clean) {
    if (loaded.size_of_image != clean.size_of_image)
        throw CardError(3, "E_VERIFY", "SizeOfImage mismatch between loaded ntdll and clean image");  // 版本/映像大小不同即拒绝
    CompareResult res;  // 差异清单与计数初始化为零
    for (size_t i = 0; i < loaded.sections.size(); ++i) {  // 按节索引逐节对齐比对
        const IMAGE_SECTION_HEADER& a = loaded.sections[i]; const IMAGE_SECTION_HEADER& b = clean.sections[i];  // 取两侧同序号节头
        std::string name = section_name(a); uint32_t span = section_span(a);  // 取节名与比对字节数
        if (name != section_name(b) || a.VirtualAddress != b.VirtualAddress || span != section_span(b))
            throw CardError(3, "E_VERIFY", "section layout mismatch at index " + std::to_string(i));  // 节布局不同视为版本错配
        const uint8_t* ma = loaded.base + a.VirtualAddress; const uint8_t* mb = clean.base + b.VirtualAddress;  // 计算两侧节内存起点
        uint32_t diff = 0, first = 0, last = 0, ranges = 0; bool prev = false;  // 差异计数、首末 RVA、区间数与前字节状态
        for (uint32_t k = 0; k < span; ++k) {  // 逐字节扫描本节
            bool d = ma[k] != mb[k];  // 判断当前字节是否不同
            if (d) {  // 差异字节处理
                if (diff == 0) first = a.VirtualAddress + k;  // 首次差异记录起始 RVA
                last = a.VirtualAddress + k; ++diff;  // 更新末尾 RVA 并累加差异数
                if (!prev) ++ranges;  // 由非差异转为差异时新增一个连续区间
                // 只收集 .text 的写回字节；其余节仅统计差异，不改代码。
                if (i == loaded.text_index) {  // 仅目标 .text 节产生写回记录
                    if (res.text_diffs.size() >= kMaxDiffBytes)
                        throw CardError(3, "E_VERIFY", "text diff exceeds safety cap (65536 bytes)");  // 过大视为版本错配或大范围改写
                    res.text_diffs.push_back({a.VirtualAddress + k, ma[k], mb[k]});  // 保存 RVA、原字节与干净字节
                }
            }
            prev = d;  // 更新前字节差异状态供区间计数
        }
        res.total_diff_bytes += diff;  // 累加全节差异总数
        if (i == loaded.text_index) res.text_diff_ranges = ranges;  // 记录 .text 的连续差异区间数
        log_event(1, "section.diff", 0, name + " diff_bytes=" + std::to_string(diff) +
                  " diff_ranges=" + std::to_string(ranges) +
                  (diff ? " first_rva=" + hex_u32(first) + " last_rva=" + hex_u32(last) : ""), "", diff);  // 有差异时附首末 RVA，bytes 为该节差异数
    }
    return res;  // 返回汇总与 .text 写回清单
}
```
条件：见卡头前提；本段另需两侧 `SizeOfImage` 与节表布局（名称、RVA、跨度）一致，且 `.text` 差异字节不超过 65536；差异可能包含基址相关绝对地址重定位项，须先用 `--selftest` 核对规模。
检测/噪声：纯内存比对；仅产生 `section.diff` 日志（每节一条，含节名、差异字节数、区间数与首末 RVA），无独立系统遥测；差异超上限时拒绝写回并退出 3。

### 11. 干净映像来源获取（KnownDlls/System32）与 RAII 清理

本段定义 `CleanSource`/`CleanImage`/`CleanImageGuard` 与 `map_clean_view`：优先以 `NtOpenSection(\KnownDlls\ntdll.dll)` 取节对象，`--source auto` 失败时退回 `CreateFileW(\SystemRoot\System32\ntdll.dll)` + `NtCreateSection(SEC_IMAGE)`，再以 `NtMapViewOfSection(PAGE_READONLY, ViewUnmap)` 映射只读干净副本。守卫析构统一解除视图并关闭文件/Section 句柄；权限类 NTSTATUS/Win32 错误归 `E_PERM`(4)，其余归 `E_INTERNAL`(2)。

```cpp
// ntdll重映射解除钩子.cpp 第 11/15 段：干净映像来源获取（KnownDlls/System32）与 RAII 清理
// ----------------------------- 干净映像来源与 RAII 清理 -----------------------------
// CleanSource：标识干净副本来自 NT 对象命名空间的 KnownDlls 节对象还是 System32 文件建节。
enum class CleanSource { KnownDlls, System32 };
// CleanImage：集中持有文件句柄、Section 句柄、只读视图基址与长度以及来源标记，供守卫统一释放。
struct CleanImage { HANDLE section = nullptr, file = nullptr; uint8_t* view = nullptr;
                    SIZE_T view_size = 0; CleanSource source = CleanSource::KnownDlls; };
// CleanImageGuard：RAII 资源守卫，持有 NtdllApi 与 CleanImage；析构时按映射顺序反向清理。
// 析构不抛异常：先 NtUnmapViewOfSection 解除视图并记 DEBUG cleanup，再关闭文件句柄与 Section 句柄，
// Section 关闭失败记 WARN cleanup，避免句柄与视图泄漏影响后续进程内操作。
struct CleanImageGuard {
    NtdllApi api; CleanImage img;  // 函数指针表与资源集合
    ~CleanImageGuard() {  // 统一解除视图、关闭文件与 Section 句柄，避免句柄泄漏
        if (img.view) { uint32_t st = (uint32_t)api.unmap_view(GetCurrentProcess(), img.view);  // 在当前进程解除只读视图
            log_event(0, "cleanup", st ? 2 : 0, "clean view unmapped: " + ntstatus_desc(st)); }  // 记录解除结果，失败按 rc=2 记 DEBUG
        if (img.file) CloseHandle(img.file);  // 关闭 System32 文件路径句柄
        if (img.section) { uint32_t st = (uint32_t)api.close(img.section);  // 通过 NtClose 关闭 Section 句柄
            if (st) log_event(2, "cleanup", 2, "section close failed: " + ntstatus_desc(st)); }  // 关闭失败记 WARN
    }
};
// map_clean_view：按 o.source 选择干净来源并映射只读视图，结果写入 g.img。
// 输入 CleanImageGuard 引用（含已解析 api）与 Options（source）；无返回值。
// 失败分支：KnownDlls 打开失败在 --source known 下直接抛错，auto 下记 WARN 并退回 System32；
// 建节/映射的权限类状态归 E_PERM(4)，其余归 E_INTERNAL(2)，均由守卫析构释放已获取的句柄。
void map_clean_view(CleanImageGuard& g, const Options& o) {
    // 来源一：NT 对象命名空间 \KnownDlls\ntdll.dll；不需要 CreateFileW，句柄权限 SECTION_QUERY|SECTION_MAP_READ。
    if (o.source == "auto" || o.source == "known") {  // auto 与 known 都先尝试 KnownDlls
        UNICODE_STRING us; OBJECT_ATTRIBUTES oa; init_obj_attr(oa, us, kKnownDllsPath);  // 构造不区分大小写的 NT 对象属性
        HANDLE hSec = nullptr;  // 接收节对象句柄
        uint32_t st = (uint32_t)g.api.open_section(&hSec, kSectionQuery | kSectionMapRead, &oa);  // 仅请求查询与只读映射权限
        if (nt_ok(st)) { g.img.section = hSec; g.img.source = CleanSource::KnownDlls;  // 成功则登记句柄与来源
            log_event(1, "section.open", 0, "KnownDlls section opened: \\KnownDlls\\ntdll.dll", "", 0); }  // INFO 记录打开成功
        else {  // 打开失败：按来源决定是否可退回
            log_event(2, "section.open", status_exit_code(st), "KnownDlls open failed: " + ntstatus_desc(st),
                      "E_NTSTATUS:" + ntstatus_desc(st));  // WARN 记录 NTSTATUS 与归类退出码
            if (o.source == "known") throw CardError(status_exit_code(st), nt_perm(st) ? "E_PERM" : "E_INTERNAL",
                                                    "NtOpenSection(KnownDlls) failed: " + ntstatus_desc(st));  // 强制 known 时直接失败
        }
    }
    // 来源二：Win32 路径 + SEC_IMAGE 建节。FILE_SHARE_DELETE 允许与已加载映像共存；
    // MaximumSize=nullptr 由映像大小决定，PageAttributes 对 SEC_IMAGE 在现代 Windows 被忽略，权限来自 DesiredAccess。
    if (!g.img.section) {  // KnownDlls 未成功时退回 System32 文件
        HANDLE hFile = CreateFileW(kSystemNtdllPath, GENERIC_READ | FILE_EXECUTE,
                                   FILE_SHARE_READ | FILE_SHARE_DELETE, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);  // 只读+执行权限打开系统文件
        if (hFile == INVALID_HANDLE_VALUE) { DWORD e = GetLastError();  // 记录打开失败错误码
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "CreateFileW(System32 ntdll) failed: " + win32_desc(e)); }  // 拒绝访问归 4，其余归 2
        g.img.file = hFile; HANDLE hSec = nullptr;  // 先登记文件句柄供守卫关闭
        uint32_t st = (uint32_t)g.api.create_section(&hSec, kSectionQuery | kSectionMapRead, nullptr,
                                                    nullptr, kPageReadonly, kSecImage, hFile);  // 以 SEC_IMAGE(0x01000000) 建节
        if (!nt_ok(st)) throw CardError(status_exit_code(st), nt_perm(st) ? "E_PERM" : "E_INTERNAL",
                                        "NtCreateSection(SEC_IMAGE) failed: " + ntstatus_desc(st));  // 建节失败按权限/内部错误分类
        g.img.section = hSec; g.img.source = CleanSource::System32;  // 登记节句柄与来源
        log_event(1, "section.create", 0, "SEC_IMAGE section created from System32 ntdll.dll", "", 0);  // INFO 记录建节成功
    }
    PVOID base = nullptr; LARGE_INTEGER offset = {}; SIZE_T view_size = 0;  // 映射输出：基址、0 偏移与实际视图长度
    // SectionOffset=0 满足 64 KiB 分配粒度；InheritDisposition=2 (ViewUnmap) 不向子进程继承；
    // Win32Protect=PAGE_READONLY 只读基准，不制造额外可执行映射；失败常见 STATUS_INVALID_PAGE_PROTECTION。
    uint32_t st = (uint32_t)g.api.map_view(g.img.section, GetCurrentProcess(), &base, 0, 0,
                                           &offset, &view_size, 2, 0, kPageReadonly);  // 映射只读视图，基址由内核选择
    if (!nt_ok(st)) throw CardError(status_exit_code(st), nt_perm(st) ? "E_PERM" : "E_INTERNAL",
                                    "NtMapViewOfSection failed: " + ntstatus_desc(st));  // 映射失败按权限/内部错误分类
    g.img.view = static_cast<uint8_t*>(base); g.img.view_size = view_size;  // 登记视图供比对与析构解除
    log_event(1, "view.map", 0, "clean view mapped read-only: base=" + hex_u64((uint64_t)base) +
              " size=" + hex_u64(view_size), "", (long long)view_size);  // INFO 记录视图基址与长度
}
```
条件：见卡头前提；本段另需打开 `\KnownDlls\ntdll.dll` 具备 `SECTION_QUERY|SECTION_MAP_READ`，或打开 `\SystemRoot\System32\ntdll.dll` 具备 `GENERIC_READ|FILE_EXECUTE`；`--source auto` 在 KnownDlls 失败时退回 System32，`--source known`/`system` 则限定单一来源。
检测/噪声：`NtOpenSection(\KnownDlls\ntdll.dll)` / `CreateFileW(\SystemRoot\System32\ntdll.dll)` + `NtCreateSection(SEC_IMAGE)` + `NtMapViewOfSection(PAGE_READONLY)` 会在进程 VAD 中多出一份不在 PEB 模块列表的 `SEC_IMAGE` 视图；对应 `section.open`/`section.create`/`view.map`/`cleanup` 日志与文件读、节对象句柄审计观测，详见「对应检测观测」。

### 12. 缓解策略查询与 .text 原字节备份写入

本段用 `query_mitigations` 查询 ACG/CFG/CET 三项策略并输出 `mitigation.query`，再由 `backup_wide_path`/`write_backup` 将每个差异字节的 `RVA、原字节、干净字节` 写成文本备份。输入为 `NtdllApi`、已加载 `PeInfo` 与差异清单，输出 `Mitigations` 标记或备份文件；备份创建/写入被拒归 `E_PERM`(4)，其他 I/O 失败归 `E_INTERNAL`(2)。

```cpp
// ntdll重映射解除钩子.cpp 第 12/15 段：缓解策略查询与 .text 原字节备份写入
// Mitigations：三项进程缓解策略的开关汇总，acg 直接决定能否进入写回模式，cfg/cet 仅记录供对照。
struct Mitigations { bool acg = false, cfg = false, cet = false; };
// query_mitigations：通过 GetProcessMitigationPolicy 查询当前进程的 ACG、CFG、用户影子栈策略。
// 输入已解析的 NtdllApi，返回 Mitigations；输出一条 INFO 级 mitigation.query 日志（acg/cfg/cet 各 0/1）。
// 只查询当前进程，不修改策略；API 返回值未显式检查，失败时相应位域保持默认 false。
Mitigations query_mitigations(const NtdllApi& api) {
    Mitigations m; DWORD dyn = 0, cfg = 0, shs = 0;  // 三项策略的位域缓冲清零
    api.get_mitigation(GetCurrentProcess(), kPolicyDynamicCode, &dyn, sizeof(dyn));  // 策略 2：动态代码（ACG）
    api.get_mitigation(GetCurrentProcess(), kPolicyCfg, &cfg, sizeof(cfg));  // 策略 7：控制流防护
    api.get_mitigation(GetCurrentProcess(), kPolicyUserShadowStack, &shs, sizeof(shs));  // 策略 15：用户影子栈
    m.acg = (dyn & kAcgProhibitDynamicCode) != 0;                 // ACG：直接阻断改页为 RWX
    m.cfg = (cfg & kCfgEnableCfg) != 0;                           // CFG：约束间接调用目标
    m.cet = (shs & (kCetEnableUserShadowStack | kCetStrictMode)) != 0;  // CET：影子栈/IBT
    log_event(1, "mitigation.query", 0, "ACG=" + std::string(m.acg ? "1" : "0") +
              " CFG=" + (m.cfg ? "1" : "0") + " CET=" + (m.cet ? "1" : "0"), "", 0);  // 记录三项策略开关
    return m;  // 返回策略汇总
}
// ----------------------------- 原字节备份与 --restore 读取 -----------------------------
// kBackupHeader：备份文件首行魔数，防止把无关文本当作本卡备份恢复。
const char* kBackupHeader = "R-C2X-35 ntdll text backup v1";
// backup_wide_path：把 UTF-8 备份路径转为 _wfopen 所需的宽字符路径。
// 输入 UTF-8 路径，返回宽字符串；解码失败抛 CardError(1, "E_ARG")，避免 ANSI 代码页破坏中文路径。
std::wstring backup_wide_path(const std::string& p) {
    std::wstring w = wide_from_utf8(p);  // 执行 UTF-8 -> UTF-16 转换
    if (w.empty()) throw CardError(1, "E_ARG", "backup path cannot be decoded");  // 非法路径按参数错误退出 1
    return w;  // 返回宽字符路径
}
// write_backup：把备份头（模块名、.text RVA/跨度）与差异字节清单写入备份文件，供 --restore 使用。
// 输入 path、loaded（提供 .text 布局）与 diffs（RVA/原字节/干净字节）；无返回值；
// 必须在改内存之前调用；创建或写入被拒归 E_PERM(4)，其他 I/O 失败归 E_INTERNAL(2)，
// 成功写一条 INFO 级 backup.written（bytes=差异字节数）。
void write_backup(const std::string& path, const PeInfo& loaded, const std::vector<DiffByte>& diffs) {
    FILE* f = _wfopen(backup_wide_path(path).c_str(), L"wb");  // 二进制覆写模式创建备份
    if (!f) { DWORD e = GetLastError();  // 打开失败取 Win32 错误码
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "backup create failed: " + win32_desc(e)); }  // 拒绝访问归 4，其余归 2
    std::string s = kBackupHeader + std::string("\nmodule=ntdll.dll\ntext_rva=") +
                    hex_u32(loaded.sections[loaded.text_index].VirtualAddress) +
                    "\ntext_span=" + hex_u32(loaded.text_span) + "\n";  // 拼头行、模块名与 .text 布局供恢复时校验
    char line[96];  // 单行格式化缓冲（RVA + 两字节十六进制）
    for (const auto& d : diffs) { std::snprintf(line, sizeof(line), "%X %02X %02X\n", d.rva, d.original, d.clean); s += line; }  // 每差异字节一行「RVA 原字节 干净字节」
    size_t n = std::fwrite(s.data(), 1, s.size(), f); int cr = std::fclose(f);  // 一次写出并关闭，同时取写入长度与关闭状态
    if (n != s.size() || cr != 0) { DWORD e = GetLastError();  // 短写或关闭失败均视为失败
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "backup write failed: " + win32_desc(e)); }  // 按拒绝访问/其他错误分类
    log_event(1, "backup.written", 0, "original .text bytes saved to backup", "", (long long)diffs.size());  // INFO 记录原字节已落盘
}
```
条件：见卡头前提；本段另需备份路径已通过 `validate_path` 校验且目标目录可写；写回模式在改内存前写备份，`--restore` 与 `--selftest` 不写备份。
检测/噪声：备份文件创建与写入属于本地文件操作，可被文件审计记录，路径由 `--backup` 指定；`mitigation.query` 与 `backup.written` 为本程序自产日志，不含凭据或 PE 内容。
### 13. 备份文件解析与 --restore 输入校验

本段实现 `read_backup`：按行解析备份魔数、模块名、`.text` RVA/跨度与全部 `RVA 原字节 干净字节` 记录，并核对 RVA 严格递增、落在 `.text` 跨度内且数量不超 65536。输入为备份路径与已加载 `PeInfo`，输出为 `std::vector<DiffByte>`；打开被拒归 `E_PERM`(4)、其他打开失败归 `E_ARG`(1)、格式或布局不符归 `E_VERIFY`(3)，成功写 `backup.read` 日志。

```cpp
// ntdll重映射解除钩子.cpp 第 13/15 段：备份文件解析与 --restore 输入校验
// read_backup：读取并校验 --backup 指定的备份文件，返回差异字节清单供 --restore 写回。
// 输入 path（UTF-8 路径）与 loaded（当前已加载 ntdll 的 .text 布局）；返回 DiffByte 向量。
// 失败分支：打开拒绝访问归 E_PERM(4)、其他打开失败归 E_ARG(1)；头行/键值/数据行格式错误、
// 模块或 .text 布局不符、RVA 乱序越界、无记录均经 fail lambda 归 E_VERIFY(3)；成功记 backup.read。
std::vector<DiffByte> read_backup(const std::string& path, const PeInfo& loaded) {
    FILE* f = _wfopen(backup_wide_path(path).c_str(), L"rb");  // 以宽字符路径二进制只读打开
    if (!f) { DWORD e = GetLastError();  // 保留打开失败错误码
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 1, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_ARG",
                        "backup open failed: " + win32_desc(e)); }  // 拒绝访问归 4，其余归 E_ARG(1)
    // fail lambda：按引用捕获文件指针 f，先关闭文件再抛 E_VERIFY(3) 并附具体原因。
    auto fail = [&](const char* why) { std::fclose(f); throw CardError(3, "E_VERIFY", std::string("backup invalid: ") + why); };
    // trim_eol lambda：去掉行尾 \n 与 \r，便于与魔数、键值精确比较；按值传入并按值返回。
    auto trim_eol = [](std::string s) { while (s.size() && (s.back() == '\n' || s.back() == '\r')) s.pop_back(); return s; };
    char buf[256];  // 单行读取缓冲
    if (!std::fgets(buf, sizeof(buf), f) || trim_eol(buf) != kBackupHeader) fail("bad header");  // 首行必须与备份魔数一致
    // read_kv lambda：按引用捕获 f/buf/fail，读取下一行并校验 key= 前缀，返回等号后的值文本。
    auto read_kv = [&](const char* key) -> std::string {
        if (!std::fgets(buf, sizeof(buf), f)) fail("missing header line");  // 头部行缺失即格式非法
        std::string s(buf);  // 复制当前行做前缀比较
        if (s.compare(0, std::strlen(key), key) != 0) fail("unexpected header line");  // 键名不符即格式非法
        return trim_eol(s.substr(std::strlen(key)));  // 去掉行尾并返回值部分
    };
    std::string mod = read_kv("module="), rs = read_kv("text_rva="), ss = read_kv("text_span=");  // 读取模块名与 .text 布局三项
    uint32_t brva = 0, bspan = 0;  // 解析备份中的十六进制 RVA 与跨度
    if (mod != "ntdll.dll" || std::sscanf(rs.c_str(), "%x", &brva) != 1 ||
        std::sscanf(ss.c_str(), "%x", &bspan) != 1 ||
        brva != loaded.sections[loaded.text_index].VirtualAddress || bspan != loaded.text_span)
        fail("module or .text layout does not match loaded ntdll");  // 布局与当前 ntdll 不符则拒绝恢复
    std::vector<DiffByte> diffs; uint32_t prev = 0;  // 差异清单与上一个 RVA（初值 0）
    while (std::fgets(buf, sizeof(buf), f)) {  // 逐行读取字节记录
        unsigned int r = 0, o = 0, c = 0;  // 接收 RVA、原字节、干净字节
        if (std::sscanf(buf, "%x %x %x", &r, &o, &c) != 3) fail("bad data line");  // 三列十六进制缺一即非法
        if (r <= prev || r < brva || r >= brva + bspan || diffs.size() >= kMaxDiffBytes)
            fail("RVA out of order or out of range");  // 强制递增、落在 .text 内且不超 65536 条
        diffs.push_back({(uint32_t)r, (uint8_t)o, (uint8_t)c}); prev = r;  // 保存记录并更新前值
    }
    std::fclose(f);  // 关闭备份文件
    if (diffs.empty()) fail("no byte records");  // 空记录视为无效备份
    log_event(1, "backup.read", 0, "original .text bytes loaded from backup", "", (long long)diffs.size());  // INFO 记录读入字节数
    return diffs;  // 返回备份差异清单
}
```
条件：见卡头前提；本段另需备份文件由本卡 `write_backup` 生成、路径可读，且头部 `.text` RVA/跨度与当前已加载 `ntdll` 一致；`--restore` 模式在调用本段前还会逐字节核对当前内存干净字节。
检测/噪声：读取备份文件属于本地文件访问，可被文件审计记录；失败时记 `fatal`（`E_VERIFY`/`E_PERM`/`E_ARG`），成功记 `backup.read`，不直接改写内存。

### 14. 页保护写回与异常回滚守卫

本段定义 `CodeWriteGuard`：`protect_rwx` 按页 `VirtualQuery` 记录 `MEM_IMAGE` 基线与旧保护并改 `PAGE_EXECUTE_READWRITE`，`restore_baseline` 逐页恢复基线，析构函数在 `committed=false` 时把差异字节写回原值、`FlushInstructionCache` 并恢复逐页保护。输入为模块基址、`.text` RVA/跨度、页大小与差异清单；`VirtualQuery` 异常或非 `MEM_IMAGE` 归 `E_VERIFY`(3)，`VirtualProtect` 拒绝访问归 `E_PERM`(4)、其他错误归 `E_INTERNAL`(2)。

```cpp
// ntdll重映射解除钩子.cpp 第 14/15 段：页保护写回与异常回滚守卫
// ----------------------------- 页保护写回与异常回滚守卫 -----------------------------
// 不变量：写字节前记录每页基线保护；写入后任何失败都在析构中写回原字节并恢复基线保护。
// CodeWriteGuard：RAII 写回守卫，持有所改页地址与基线保护、差异清单指针及模式/状态标记；
// use_original=true 表示 --restore 模式（回滚时写 clean 字节），否则为去钩模式（回滚写 original 字节）。
struct CodeWriteGuard {
    uint8_t* module_base = nullptr; uint32_t rva = 0, span = 0; DWORD page_size = 0;  // 目标基址、.text RVA/跨度与系统页大小
    std::vector<uintptr_t> pages; std::vector<DWORD> baselines;  // 已改保护页地址与对应旧保护，逐页一一对应
    const std::vector<DiffByte>* diffs = nullptr;  // 外部差异清单指针，调用方须保证守卫生命周期内有效
    bool use_original = false;   // true=--restore；此时回滚写 clean 字节
    bool protect_changed = false, written = false, committed = false;  // 保护已改/字节已写/提交成功三态
    // protect_rwx：把 .text 跨度覆盖到的每一页由 MEM_IMAGE 基线保护改为 PAGE_EXECUTE_READWRITE。
    // 无参数；逐页记录地址与旧保护以便恢复；输出 protect.set 日志（pages=页数）。
    // 失败分支：VirtualQuery 长度不符归 E_INTERNAL(2)，Type 非 MEM_IMAGE 或基线为 NOACCESS/PAGE_GUARD 归 E_VERIFY(3)，
    // VirtualProtect 拒绝访问归 E_PERM(4)、其他归 E_INTERNAL(2)。
    void protect_rwx() {
        uintptr_t begin = (uintptr_t)(module_base + rva) & ~((uintptr_t)page_size - 1);  // 起点向下对齐到页边界
        uintptr_t end = ((uintptr_t)(module_base + rva + span) + page_size - 1) & ~((uintptr_t)page_size - 1);  // 终点向上对齐到页边界
        for (uintptr_t p = begin; p < end; p += page_size) {  // 逐页处理，含首尾部分页
            MEMORY_BASIC_INFORMATION mbi = {};  // 接收页属性查询
            if (VirtualQuery((LPCVOID)p, &mbi, sizeof(mbi)) != sizeof(mbi))
                throw CardError(2, "E_INTERNAL", "VirtualQuery failed at " + hex_u64(p));  // 查询失败按内部错误退出 2
            if (mbi.Type != kMemImage || mbi.Protect == kPageNoaccess || (mbi.Protect & kPageGuard))
                throw CardError(3, "E_VERIFY", "unexpected baseline protection: " + hex_u32(mbi.Protect));  // 非映像页或不可写基线拒绝改写
            DWORD old_prot = 0;  // 接收该页旧保护
            if (!VirtualProtect((LPVOID)p, page_size, kPageExecuteReadwrite, &old_prot)) {  // 改页为 RWX，写时复制使共享页变私有
                DWORD e = GetLastError();  // 保留 Win32 错误码
                throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                                "VirtualProtect(RWX) failed: " + win32_desc(e));  // 拒绝访问归 4（ACG/CET/EDR 预期失败面），其他归 2
            }
            pages.push_back(p); baselines.push_back(old_prot);  // 逐页保存，避免多页保护不一致
        }
        protect_changed = true;  // 标记保护已改，供 restore_baseline 与析构使用
        log_event(1, "protect.set", 0, "ntdll .text pages set to PAGE_EXECUTE_READWRITE; pages=" + std::to_string(pages.size()));  // INFO 记录已改页数
    }
    // restore_baseline：按 pages/baselines 逐页恢复写回前的保护常量，并输出 patch.restore_protect。
    // 无参数；失败分支：VirtualProtect 拒绝访问归 E_PERM(4)、其他归 E_INTERNAL(2)，未恢复的页由析构继续尝试。
    void restore_baseline() {
        DWORD tmp = 0;  // VirtualProtect 输出参数，旧保护不再使用
        for (size_t i = 0; i < pages.size(); ++i)  // 与 protect_rwx 记录顺序一致逐页恢复
            if (!VirtualProtect((LPVOID)pages[i], page_size, baselines[i], &tmp)) {  // 恢复对应页基线保护
                DWORD e = GetLastError();  // 取失败错误码
                throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                                "VirtualProtect(restore baseline) failed: " + win32_desc(e));  // 按权限/内部错误分类
            }
        protect_changed = false;  // 标记已全部恢复
        log_event(1, "patch.restore_protect", 0, "baseline page protection restored", "", (long long)pages.size());  // INFO 记录恢复页数
    }
    // ~CodeWriteGuard：未提交（committed=false）时执行回滚，不抛出异常。
    // 先把已改页重新置为 RWX，再用 volatile 逐字节写回原字节、加全内存屏障并刷指令缓存，
    // 最后逐页恢复基线保护；written&&diffs 时记 WARN patch.rollback（bytes=回滚字节数）。
    ~CodeWriteGuard() {
        if (committed) return;  // 已提交说明写回与保护恢复均成功，无需回滚
        try {  // 析构内吞掉所有异常，避免终止进程
            DWORD tmp = 0;  // VirtualProtect 输出参数
            if (protect_changed) for (uintptr_t p : pages) VirtualProtect((LPVOID)p, page_size, kPageExecuteReadwrite, &tmp);  // 确保回滚时页可写
            if (written && diffs) {  // volatile 逐字节写 + 全屏障，防止合并与重排
                volatile uint8_t* p = (volatile uint8_t*)(module_base + rva);  // 目标 .text 起点
                for (const auto& d : *diffs) p[d.rva - rva] = use_original ? d.clean : d.original;  // 去钩写 original，--restore 写 clean
                std::atomic_thread_fence(std::memory_order_seq_cst);  // 保证字节写对其他处理器可见
                FlushInstructionCache(GetCurrentProcess(), module_base + rva, span);  // 刷新当前进程指令缓存
            }
            if (protect_changed) for (size_t i = 0; i < pages.size(); ++i)
                VirtualProtect((LPVOID)pages[i], page_size, baselines[i], &tmp);  // 逐页恢复基线保护
            log_event(2, "patch.rollback", 0, "rolled back .text bytes and restored baseline protection",
                      "", written && diffs ? (long long)diffs->size() : 0);  // WARN 记录回滚字节数
        } catch (...) {}  // 析构不抛异常；回滚失败时建议重启自建测试进程或恢复快照
    }
};
```
条件：见卡头前提；本段另需 `.text` 覆盖页均为 `MEM_IMAGE` 且基线非 `PAGE_NOACCESS`/`PAGE_GUARD`，ACG `ProhibitDynamicCode` 未置位；仅写当前进程自身内存，不调用 `OpenProcess`。
检测/噪声：`VirtualQuery` + 逐页 `VirtualProtect(PAGE_EXECUTE_READWRITE)` + 写字节 + `FlushInstructionCache` 与基线保护恢复是页保护变更与写时复制检测面（可能被 ETW-TI/内核回调观测）；回滚路径记 `patch.rollback` WARN，正常提交路径不触发回滚。

### 15. 差异字节写回、回读校验、用法输出与程序入口、模式分派、异常兜底

本段实现 `apply_diff_bytes`：在 `CodeWriteGuard` 保护下用 `volatile` 逐字节写差异、加顺序一致内存屏障、调用 `FlushInstructionCache` 并逐字节回读校验，最后恢复基线保护并置 `committed=true`；同时提供 `print_usage` 输出 `--help` 文本并结束匿名命名空间。随后 `main` 用 `CommandLineToArgvW` 解析宽字符命令行，依次执行参数校验、`--help` 帮助、配置合并、原生 API 解析与缓解策略查询，再按 `--restore`、`--selftest`、正常回写三种模式分派。写回失败或回读不符抛受控异常，由守卫析构回滚原字节与保护；正常返回 0，`CardError` 按自身 `rc` 写 `fatal` 并返回 1/2/3/4，`std::exception` 与其他异常兜底为 2（`E_INTERNAL`）；`LocalFree` 在所有退出路径释放命令行缓冲。

```cpp
// ntdll重映射解除钩子.cpp 第 15/15 段：差异字节写回、回读校验、用法输出与程序入口、模式分派、异常兜底
// apply_diff_bytes：在守卫已配置的页保护下写回差异字节、刷指令缓存、回读校验并恢复基线保护。
// 输入 CodeWriteGuard 引用（含 module_base/rva/span/diffs/use_original 与基线记录）；无返回值。
// 输出 patch.flush 与 patch.restore_protect 日志；FlushInstructionCache 失败归 E_INTERNAL(2)，
// 回读不符归 E_VERIFY(3)，两类失败均不置 committed，由 ~CodeWriteGuard 回滚字节与保护。
void apply_diff_bytes(CodeWriteGuard& g) {
    g.protect_rwx();  // 逐页记录基线并改为 PAGE_EXECUTE_READWRITE
    volatile uint8_t* wp = (volatile uint8_t*)(g.module_base + g.rva);  // 可写目标视图起点
    const uint8_t* rp = g.module_base + g.rva;  // 只读回读视图起点
    for (const auto& d : *g.diffs) wp[d.rva - g.rva] = g.use_original ? d.original : d.clean;  // 去钩写干净字节，--restore 写原字节
    std::atomic_thread_fence(std::memory_order_seq_cst);  // 全屏障保证写入完成后再刷缓存
    g.written = true;  // 标记已写字节，供守卫在后续失败时回滚
    if (!FlushInstructionCache(GetCurrentProcess(), g.module_base + g.rva, g.span)) {  // 刷新当前进程 .text 指令缓存
        DWORD e = GetLastError();  // 取失败错误码
        throw CardError(2, "E_INTERNAL", "FlushInstructionCache failed: " + win32_desc(e));  // 失败由守卫回滚
    }
    log_event(1, "patch.flush", 0, "instruction cache flushed", "", (long long)g.diffs->size());  // INFO 记录已刷新及字节数
    for (const auto& d : *g.diffs) {  // 回读校验不符则抛 E_VERIFY，由析构守卫回滚
        uint8_t want = g.use_original ? d.original : d.clean;  // 按模式计算期望字节
        if (rp[d.rva - g.rva] != want) throw CardError(3, "E_VERIFY", "readback mismatch at RVA " + hex_u32(d.rva));  // 不符即抛错并回滚
    }
    g.restore_baseline(); g.committed = true;  // 恢复逐页基线保护并提交，此后析构不再回滚
}
// print_usage：向 stdout 打印 --help 用法文本，列出本卡所有选项与安全边界；无参数与返回值。
void print_usage() {
    std::printf("R-C2X-35 ntdll remap (current process only, isolated lab):\n"
                "  --source auto|known|system | --backup <file> | --selftest | --restore |\n"
                "  --config <file> | --log-level DEBUG|INFO|WARN|ERROR | --help\n");  // 帮助文本不含真实路径与地址
}
// 匿名命名空间结束：以上全部实现仅在本翻译单元内可见。
}  // namespace
// main：程序入口。解析宽字符命令行，合并配置并解析原生导出，按 --restore / --selftest / 正常回写分派。
// 返回 0 表示 --help、只读自检、幂等无差异或写回/恢复成功；CardError 原样返回其 rc（1–4）；
// 未预期 std::exception 或未知异常兜底写 fatal 并返回 2（E_INTERNAL）。
// 所有失败分支均向 stderr 写一条 fatal 日志；不跨进程操作，也不修改磁盘 ntdll.dll。
int main() {
    int argc = 0; LPWSTR* argv = CommandLineToArgvW(GetCommandLineW(), &argc);  // 取宽字符命令行并拆分为参数数组
    if (!argv) { log_event(3, "fatal", 2, "CommandLineToArgvW failed"); return 2; }  // 拆分失败记 ERROR fatal 并退出 2
    try {
        Options o = parse_args(argc, argv); LocalFree(argv); argv = nullptr;  // 参数校验后立即释放命令行缓冲并清空指针
        if (o.help) { print_usage(); return 0; }  // --help 先于配置合并返回，不读取文件或映射
        load_config(o);  // 四层配置合并并更新 g_log_level
        NtdllApi api = resolve_api(); Mitigations mit = query_mitigations(api);  // 解析原生导出并查询 ACG/CFG/CET
        HMODULE mod = GetModuleHandleW(kNtdllName);  // 取当前进程已加载 ntdll 的模块基址
        if (!mod) throw CardError(2, "E_INTERNAL", "loaded ntdll.dll not found");  // 模块缺失直接退出 2
        const uint8_t* loaded_base = reinterpret_cast<const uint8_t*>(mod);  // 以字节指针解释模块基址
        PeInfo loaded = parse_pe(loaded_base, loaded.size_of_image, "loaded");  // 解析已加载 ntdll 的 PE 头与节表
        SYSTEM_INFO si; GetSystemInfo(&si);  // 取系统页大小供逐页保护操作
        CodeWriteGuard guard;  // 写回守卫，后续任何失败析构自动回滚
        guard.module_base = const_cast<uint8_t*>(loaded_base);  // 登记目标模块基址
        guard.rva = loaded.sections[loaded.text_index].VirtualAddress;  // 登记 .text 起始 RVA
        guard.span = loaded.text_span; guard.page_size = si.dwPageSize;  // 登记 .text 跨度与页大小
        if (o.restore) {  // --restore 分支：按备份恢复原字节
            // --restore 不映射干净副本；逐字节核对当前内存等于备份中的干净字节，避免冲掉外部新钩子。
            std::vector<DiffByte> diffs = read_backup(o.backup, loaded);  // 读取并校验备份文件
            for (const auto& d : diffs)  // 逐条核对备份中的干净字节与当前内存
                if (loaded_base[d.rva] != d.clean)  // 当前字节已被其他组件改动则拒绝恢复
                    throw CardError(3, "E_VERIFY", "current byte differs from backup clean byte at RVA " + hex_u32(d.rva));  // 不匹配归 E_VERIFY
            if (mit.acg) throw CardError(3, "E_VERIFY", "ACG prohibits dynamic code; restore requires RWX");  // ACG 置位时禁止写回
            guard.diffs = &diffs; guard.use_original = true; apply_diff_bytes(guard);  // 以恢复模式写回原字节并恢复基线保护
            log_event(1, "restore.applied", 0, "original .text bytes restored", "", (long long)diffs.size());  // INFO 记录恢复成功
            return 0;  // 恢复完成退出 0
        }
        if (o.selftest) log_event(1, "selftest.begin", 0, "read-only compare mode");  // 只读模式起始事件
        CleanImageGuard img{api, {}};      // 析构统一解除视图并关闭文件与 Section 句柄
        map_clean_view(img, o);  // 获取干净只读副本（KnownDlls 或 System32 退回）
        PeInfo clean = parse_pe(img.img.view, img.img.view_size, "clean");  // 解析干净副本 PE 头与 .text
        CompareResult cmp = compare_sections(loaded, clean);  // 逐节比对并收集 .text 差异字节
        if (o.selftest) {  // 只读模式：不调用 VirtualProtect、不写内存、不写备份
            std::printf("source=%s sections=%zu text_rva=%s text_span=%s diff_bytes=%llu diff_ranges=%u acg=%d cfg=%d cet=%d\n",
                        img.img.source == CleanSource::KnownDlls ? "knowndlls" : "system32",  // stdout 输出来源、节数、.text 位置与差异统计
                        loaded.sections.size(), hex_u32(loaded.sections[loaded.text_index].VirtualAddress).c_str(),
                        hex_u32(loaded.text_span).c_str(), (unsigned long long)cmp.total_diff_bytes,
                        cmp.text_diff_ranges, mit.acg ? 1 : 0, mit.cfg ? 1 : 0, mit.cet ? 1 : 0);
            log_event(1, "selftest.ok", 0, "read-only compare finished; no memory modified", "", (long long)cmp.total_diff_bytes);  // INFO 记录只读比对完成
            return 0;  // 只读模式退出 0，不写内存
        }
        if (mit.acg) throw CardError(3, "E_VERIFY", "ACG ProhibitDynamicCode is enabled; use --selftest only");  // ACG 置位时仅允许只读比对
        if (cmp.text_diffs.empty()) {  // 无差异时幂等退出，不改保护也不写备份
            log_event(1, "patch.not_needed", 0, "loaded .text matches clean image; nothing written", "", 0);  // INFO 记录无需写回
            return 0;  // 幂等成功退出 0
        }
        write_backup(o.backup, loaded, cmp.text_diffs);  // 备份必须在改内存之前完成
        guard.diffs = &cmp.text_diffs; apply_diff_bytes(guard);  // 写回差异字节、回读校验并恢复基线保护
        log_event(1, "patch.written", 0, "differing .text bytes written and verified; baseline protection restored",
                  "", (long long)cmp.text_diffs.size());  // INFO 记录写回与校验完成
        return 0;  // 正常回写成功退出 0
    } catch (const CardError& e) {  // 受控异常：按携带的 rc 与短码写 fatal
        if (argv) LocalFree(argv);  // 提前失败时释放命令行缓冲
        log_event(3, "fatal", e.rc, e.msg, std::string(e.code) + ": " + e.msg); return e.rc;  // err 为「短码: 原因」，返回原退出码
    } catch (const std::exception& e) {  // 标准异常兜底：统一按 E_INTERNAL 退出 2
        if (argv) LocalFree(argv);  // 释放命令行缓冲
        log_event(3, "fatal", 2, e.what(), std::string("E_INTERNAL: ") + e.what()); return 2;  // 记录异常文本并返回 2
    }
}
```
条件：见卡头前提；本段另需 `apply_diff_bytes` 调用前 `guard.diffs` 已指向有效差异清单、页大小与 `.text` 范围已配置，`stderr` 可写以输出帮助与日志；写回与 `--restore` 模式要求 ACG `ProhibitDynamicCode` 未置位，`--selftest` 可在 ACG 下只读运行且不调用本段写回函数；仅限当前进程，不跨进程打开或改写他人进程。
检测/噪声：工具进程启动会产生 Sysmon 1/4688 记录，命令行含 `--source`/`--backup`/`--selftest`/`--restore` 等参数；写字节与 `FlushInstructionCache` 对应 `.text` 页保护变化与写时复制检测面，详见「对应检测观测」；`print_usage` 仅打印帮助到 `stdout`，`--help` 与参数错误分支不创建干净视图、不写内存、不触发任何内存或映射操作。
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
