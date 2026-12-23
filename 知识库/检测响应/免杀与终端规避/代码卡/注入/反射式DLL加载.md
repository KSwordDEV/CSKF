# 反射式 DLL 加载（反射加载器骨架）（R-C2X-28）
语言/运行时：C++17（MSVC x64；仅 Windows SDK） ｜ 平台与架构：Windows 10/11 x64（AMD64） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 17.x 工具集） ｜ 前提与权限：仅已授权隔离靶场、自有测试虚拟机或自有测试进程；输入为自备无害 x64 `<DLL_PATH>`，同架构；本进程反射加载不需远程进程权限，远程线程注入变体需目标 `PROCESS_CREATE_THREAD`、`PROCESS_VM_WRITE`、`PROCESS_VM_OPERATION` 权限且目标非 PPL/受保护进程 ｜ 动作：读自备 DLL 的 RAW 字节 → 按 `SizeOfImage` 用 `VirtualAlloc` 分配连续内存 → 复制 PE 头与逐节并清零 BSS → 按 `IMAGE_DIRECTORY_ENTRY_BASERELOC` 修正重定位 → 按 `IMAGE_DIRECTORY_ENTRY_IMPORT` 用 `LoadLibraryW`/`GetProcAddress` 填充 IAT → 按节恢复保护并刷指令缓存 → 注册 `.pdata`（`RtlAddFunctionTable`）→ 调用 `DllMain(DLL_PROCESS_ATTACH)` → 输出入口与基址后调用 `DllMain(DLL_PROCESS_DETACH)`、注销异常表并释放内存 ｜ 占位符：`<DLL_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出 R-C2X-28 的完整可编译 C++17 单文件反射加载器骨架，源文件保存为 `ReflectiveDllLoad.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 头文件与 `kernel32.lib`，`RtlAddFunctionTable`/`RtlDeleteFunctionTable` 从 `ntdll.dll` 动态取址。输入 `<DLL_PATH>` 必须是自备编译的无害 x64 DLL（例如 `DllMain` 只返回 `TRUE`、导出一个 `int __stdcall dummy(void){ return 0; }` 的测试 DLL），不提供真实恶意 DLL，不提交二进制或样例 DLL。

反射加载的含义是：宿主进程自行把 DLL 的 RAW 文件字节映射成可执行映像，自己完成重定位、导入解析与 `DllMain` 调用，不调用 `LoadLibraryW(<DLL_PATH>)`。目标 DLL 因此不进入 PEB 的 `Ldr` 模块链表，磁盘上也无需存在同路径文件。依赖 DLL 仍由 `LoadLibraryW` 按导入表名称正常加载并在结束后 `FreeLibrary`，所以这不是「进程内零模块加载」。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，短码取 D02 第 5.2 节取值。卡头、代码单元、构建/校验与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节；注释写法按 [写作规范](../../../../../项目文档/写作规范.md)。`<DLL_PATH>` 长度上限 260 字符、文件上限 64 MiB（对齐 D02 `<PAYLOAD_PE>`），`<CONFIG_FILE>` 上限 1 MiB。

安全边界与实测门槛：

- 仅在已授权隔离靶场、自有测试虚拟机或自有测试进程运行；程序拒绝加载 `%SystemRoot%\System32`、`SysWOW64` 与 Windows 目录下的系统 DLL，且执行映射前必须显式传 `--lab-ack`。`--selftest` 只做配置合并、文件读取与 PE 校验，不分配内存、不加载依赖、不调用 `DllMain`。
- 本卡只实现本进程反射加载骨架；跨进程与 sRDI 转换在正文中给出步骤对照，不把远程线程代码混入本文件。
- 证据状态为「文档核对」：静态撰写与核对，未编译、未运行、未采集 Sysmon/ETW/EDR 事件。_ENABLED 的 ACG（`ProcessDynamicCodePolicy`）、HVCI、CFG/CET 与第三方 EDR 对 `VirtualAlloc`/`VirtualProtect`/`RtlAddFunctionTable` 的实际拦截结果、具体返回码与规则命中率均**写卡时回填**。

## 调用链关键约定与易错点

清单行调用链：`取 ImageBase → 处理重定位 → 解析导入表并 LoadLibrary/GetProcAddress → 逐节复制到 VirtualAlloc 内存 → 调 DllMain(DLL_PROCESS_ATTACH)`。这里列出的是**计算与逻辑依赖顺序**，不是内存写入顺序。实际执行必须是 `分配连续空间 → 复制 PE 头与逐节并清零 BSS → 重定位 → 解析导入并填充 IAT → 逐节恢复保护与 FlushInstructionCache → 注册 .pdata → 调 DllMain(DLL_PROCESS_ATTACH)`：重定位补丁与 IAT 都落在已复制的节数据里，若先处理重定位或导入再复制节，补丁会被随后写入的节内容覆盖或直接写到未初始化的零页。

易错点逐项：

1. **PE 头与可选头校验**：先校验 `IMAGE_DOS_HEADER.e_magic == IMAGE_DOS_SIGNATURE`（`MZ`）、`e_lfanew` 在文件范围内且不小于 `sizeof(IMAGE_DOS_HEADER)`，再校验 `IMAGE_NT_HEADERS64.Signature == IMAGE_NT_SIGNATURE`（`PE\0\0`）、`FileHeader.Machine == IMAGE_FILE_MACHINE_AMD64`、`FileHeader.SizeOfOptionalHeader == sizeof(IMAGE_OPTIONAL_HEADER64)`、`OptionalHeader.Magic == IMAGE_NT_OPTIONAL_HDR64_MAGIC`（`0x20B`）。`SectionAlignment` 必须为不小于页大小（0x1000）的偶数且不小于 `FileAlignment`；`SizeOfImage` 须为 `SectionAlignment` 的整数倍且不小于 `SizeOfHeaders`；节表尾 `e_lfanew + sizeof(IMAGE_NT_HEADERS64) + NumberOfSections * sizeof(IMAGE_SECTION_HEADER)` 不得超过 `SizeOfHeaders` 与文件长度；`NumberOfRvaAndSizes` 决定可安全访问的数据目录下标。缺任一项校验都会把非法输入变成越界读写或不可解释的崩溃。
2. **按 `SizeOfImage` 分配连续内存**：先尝试在 `OptionalHeader.ImageBase` 首选基址用 `VirtualAlloc(..., MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE)` 分配整块 `SizeOfImage`，失败再以 `lpAddress = nullptr` 任取地址；实际基址与首选基址之差即 `delta = (ULONG_PTR)base - (ULONG_PTR)ImageBase`。必须一次分配连续 `SizeOfImage` 字节，不能逐节各自 `VirtualAlloc`：跨节 RVA、重定位偏移与 `.pdata` 的 `BeginAddress`/`EndAddress` 都以统一映像基址为原点。起始保护用 `PAGE_READWRITE` 而非 `PAGE_EXECUTE_READWRITE`，待所有写入完成后再按节降权，避免长时间存在 RWX 私有页。
3. **头部与逐节复制、BSS 清零**：先把文件前 `SizeOfHeaders` 字节复制到 `base`。逐节时内存起点为 `base + VirtualAddress`，源为 `file + PointerToRawData`，已初始化长度为 `SizeOfRawData`；虚拟跨度取 `align_up(max(Misc.VirtualSize, SizeOfRawData), SectionAlignment)`，并校验 `VirtualAddress + 跨度 <= SizeOfImage`、`PointerToRawData + SizeOfRawData <= 文件大小`。`SizeOfRawData` 是文件对齐后的已初始化字节数，`Misc.VirtualSize` 才是加载时虚拟长度；未初始化的 `.bss` 尾部 `[VirtualAddress + 已复制长度, VirtualAddress + 跨度)` 必须清零（新 `VirtualAlloc` 页本就清零，仍显式 `memset` 以防复用内存）。只按 `SizeOfRawData` 判断会漏掉 BSS，只按 `VirtualSize` 判断会越过磁盘数据。
4. **`IMAGE_DIRECTORY_ENTRY_BASERELOC` 的重定位块与 delta**：目录下标 5，内容为 `IMAGE_BASE_RELOCATION` 块序列，每块以 `VirtualAddress`（该页 RVA）与 `SizeOfBlock`（含 8 字节头 + 后续 `WORD` 项）描述；块内每个 `WORD` 高 4 位是类型、低 12 位是页内偏移，目标 `RVA = block.VirtualAddress + (entry & 0x0FFF)`。x64 常规类型是 `IMAGE_REL_BASED_DIR64`（10，对目标 8 字节加 64 位 delta）与 `IMAGE_REL_BASED_ABSOLUTE`（0，对齐填充，跳过）；`IMAGE_REL_BASED_HIGHLOW`（3，对 4 字节加 delta 低 32 位）也可能出现；`HIGH`/`LOW`/`HIGHADJ` 与 ARM 相关类型在 MSVC x64 DLL 中不生成，本骨架显式报错而不静默跳过。`delta` 用无符号 64 位加法即可实现正确的二进制补码环绕；`delta == 0`（落在首选基址）时跳过整个重定位目录。块循环须检查 `SizeOfBlock >= sizeof(IMAGE_BASE_RELOCATION)`、`SizeOfBlock <= 目录剩余长度` 与 `VirtualAddress == 0` 终止哨兵，防止越界或死循环。注意 `IMAGE_DIRECTORY_ENTRY_SECURITY`（下标 4）存的是文件偏移而非 RVA，不能按 RVA 访问。
5. **`IMAGE_DIRECTORY_ENTRY_IMPORT` 与 IAT 填充**：目录下标 1，以 `Name == 0` 的 `IMAGE_IMPORT_DESCRIPTOR` 终止。每个描述符的 `Name` 是 ANSI DLL 名 RVA，转宽字符后调用 `LoadLibraryW`；优先用 `OriginalFirstThunk`（INT）遍历，若其为 0 则退回 `FirstThunk`（IAT）。表项 `IMAGE_THUNK_DATA64.u1.Ordinal` 最高位由 `IMAGE_SNAP_BY_ORDINAL64` 判定：按序号导入时取 `IMAGE_ORDINAL64` 并以 `MAKEINTRESOURCEA(ordinal)` 调 `GetProcAddress`；按名称导入时 `u1.AddressOfData` 是 `IMAGE_IMPORT_BY_NAME` 的 RVA（`Hint` 为 2 字节 WORD，`Name` 从偏移 2 起为 NUL 结尾 ANSI 串），以该名字调 `GetProcAddress`。解析出的地址写入 `FirstThunk` 对应槽位的 `u1.Function`。加载成功的 `HMODULE` 须保存并在清理时逆序 `FreeLibrary`；解析失败必须按同样顺序卸载已加载依赖并释放映像。延迟导入（`IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT`）本骨架未实现，遇延迟导入需在首次调用前另做解析。
6. **节保护与指令缓存**：按 `IMAGE_SECTION_HEADER.Characteristics` 的 `IMAGE_SCN_MEM_EXECUTE`/`READ`/`WRITE` 三位映射到 `PAGE_NOACCESS`、`PAGE_READONLY`、`PAGE_READWRITE`、`PAGE_EXECUTE`、`PAGE_EXECUTE_READ`、`PAGE_EXECUTE_READWRITE`，`IMAGE_SCN_MEM_NOT_CACHED` 附加 `PAGE_NOCACHE`；`VirtualProtect` 按整页生效，节跨度按 `SectionAlignment` 对齐后传入。写完节、改完保护后调用 `FlushInstructionCache(GetCurrentProcess(), nullptr, 0)`，否则 CPU 可能执行旧指令缓存。
7. **`IMAGE_DIRECTORY_ENTRY_EXCEPTION` 的 `.pdata` 注册**：目录下标 3，x64 的 `IMAGE_RUNTIME_FUNCTION_ENTRY`（12 字节：`BeginAddress`、`EndAddress`、`UnwindData`）数组保存的是相对映像基址的 RVA，正是 `RtlAddFunctionTable(FunctionTable, EntryCount, BaseAddress)` 期望的格式。必须在调用 `DllMain` 之前注册，否则 `DllMain` 或 DLL 内代码触发 SEH/`throw` 时无法展开栈而直接崩溃；表尾通常有全零哨兵项，计数时裁掉尾部全零项；清理时在 `VirtualFree` 之前调用 `RtlDeleteFunctionTable`。这两个导出从 `ntdll.dll` 动态解析，缺失时记 WARN 并继续（但异常安全不再保证）。
8. **调用 `DllMain(DLL_PROCESS_ATTACH)` 的约定**：入口为 `base + OptionalHeader.AddressOfEntryPoint`，按 `BOOL (WINAPI *)(HINSTANCE, DWORD, LPVOID)` 调用，第一参数传 `(HINSTANCE)base`，第二参数 `DLL_PROCESS_ATTACH`，第三参数按 Windows 动态加载约定传 `nullptr`（sRDI 传 `(LPVOID)1` 以向 DLL 表明手工映射，二者含义不同，DLL 若检查 `lpvReserved` 须自行对齐）。`AddressOfEntryPoint == 0` 的资源 DLL 跳过调用。返回 `FALSE` 时按 Windows 加载器语义**不**调用 `DLL_PROCESS_DETACH`，只注销异常表、卸载依赖并释放内存；返回 `TRUE` 时清理阶段才调用 `DllMain(DLL_PROCESS_DETACH, nullptr)`。DLL 内的 `__ImageBase` 与 `GetModuleHandle` 拿不到本映像句柄（PEB 无记录），应从 `DllMain` 的 `hinstDLL` 保存；`DisableThreadLibraryCalls` 也因不在 PEB 模块表而不适用；TLS 回调本骨架未模拟。
9. **为什么 Sysmon 7 不产生常规模块加载事件**：Sysmon 事件 ID 7（`ImageLoad`）来自内核映像加载通知（由 Windows 加载器映射映像节时触发），对应 `LdrLoadDll`/`NtCreateSection` 建立的映像节与 `LDR_DATA_TABLE_ENTRY`。本卡用 `VirtualAlloc` + 逐节复制 + `VirtualProtect` 直接构造映像，不创建映像节对象、不向 PEB `Ldr` 链表插入记录，因此内核映像加载通知不会为 `<DLL_PATH>` 触发，Sysmon 7 中**没有该 DLL 的 `ImageLoaded` 记录**；`Process Hacker`/PEB 模块枚举也看不到它。只有导入表解析时 `LoadLibraryW` 加载的依赖 DLL 会产生正常的 Sysmon 7 事件。这就是为什么内存里存在完整 PE 节、却找不到「无文件来源的 `.dll` 映射」对应的模块加载记录。
10. **与 sRDI 的转换与远程线程注入变体对照**：本卡是「宿主进程内直接调用加载器函数」；sRDI（`ShellcodeRDI.py` + `ShellcodeRDI.c`）把同一类加载器编译成位置无关 shellcode，步骤为：(a) 按 DLL 的 `Machine` 选 32/64 位引导器；(b) 在 `rdiShellcode` 标记块中取编译好的 `LoadDLL` 字节，与 DLL 原始字节、用户数据拼接为单块 shellcode；(c) 引导器用 `call +0; pop rcx` 自定位，按 x64 调用约定传 `pbModule`、`dwFunctionHash`、`lpUserData`、`dwUserdataLen`、`pvShellcodeBase`、`dwFlags` 六个参数；(d) `LoadDLL` 自解析 PEB 哈希取 `ntdll!LdrLoadDll`/`LdrGetProcedureAddress` 再取 `VirtualAlloc` 等 API，完成镜像校验、分配、节复制、重定位、导入、延迟导入、逐节保护、TLS 回调、`RtlAddFunctionTable`、`DllMain` 与导出名哈希分发；可选 `SRDI_CLEARHEADER`（只留 `e_lfanew` 起的头，内存里看不到 `MZ`）、`SRDI_CLEARMEMORY`（释放 shellcode 自身内存）、`SRDI_OBFUSCATEIMPORTS`（打乱导入顺序并夹带 `Sleep`）。远程线程注入变体为：`VirtualAllocEx` + `WriteProcessMemory` 把 RAW DLL 或 sRDI shellcode 写入目标进程 → `CreateRemoteThread`（或 `NtCreateThreadEx`）把入口指向加载器导出 RVA 或 shellcode 起点 → 等待线程返回并读回基址/返回码 → 释放远程内存；跨进程还需同架构、非 PPL/受保护进程与目标权限。本卡不包含远程变体实现，对照资料见 [sRDI：反射加载的 Shellcode 化——拆解注释](../../../内存与执行环境/进程注入家族/拆解注释/sRDI-反射加载Shellcode转换.md) 与 [ReflectiveDLLInjection：反射加载器的逐段拆解](../../../内存与执行环境/进程注入家族/拆解注释/ReflectiveDLLInjection-反射加载器.md)。

## 配置、占位符与日志

占位符按 D02 第 2 节与第 6 节四层注入；`<DLL_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 均为 D02 已登记项，不新增占位符。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<DLL_PATH>` | path，本卡默认 `./lab/demo.dll`（相对进程当前工作目录，路径 ≤260 字符，RAW 文件 ≤64 MiB；D02 表中的 `C:\lab\app\proxy.dll` 仅为示意） | `dll_path` | `CSKF_DLL_PATH` | `CSKF_DLL_PATH_DEFAULT` | `--dll` | 自备无害 x64 DLL 路径 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置，≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` 日志过滤级别 |

本卡自有程序选项（不是 D02 占位符）：`--lab-ack`（执行映射前必须显式确认靶场授权，`--selftest` 与 `--help` 不需要）、`--selftest`（只合并配置、读文件、校验 PE，不分配内存、不加载依赖、不调用 `DllMain`）、`--help`（打印用法退出 0）。这些选项只从命令行读取，不设环境变量与 JSON 字段。

隔离靶场用的 `cskf.json` 示例（仅本卡字段；`dll_path` 指向自备无害文件）：

```json
{
  "dll_path": "./lab/demo.dll",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据与主机信息，测试后删除，不提交入库；源码用 `wmain` 与 `GetEnvironmentVariableW` 读取宽字符路径，JSON 按 UTF-8 读取后转宽字符。
检测/噪声：读取配置本身不产生目标侧改动；配置内容不写入日志，未知字段只记一次计数告警 `config.unknown`，不打印字段值。

优先级示例：`--dll <路径A>` 覆盖 `CSKF_DLL_PATH=<路径B>`，后者覆盖 JSON 的 `dll_path`，再回退 `CSKF_DLL_PATH_DEFAULT`。`--log-level TRACE` 退出 1（`E_ARG`）；`CSKF_LOG_LEVEL=TRACE` 退出 3（`E_VERIFY`）；显式 `--config` 指向不存在的文件退出 1（`E_ARG`）。编译宏示例（cmd.exe）：`cl /nologo /EHsc /std:c++17 /utf-8 /DCSKF_DLL_PATH_DEFAULT=\"C:\\CSKF\\lab\\demo.dll\" ReflectiveDllLoad.cpp kernel32.lib`。

日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `refl-load`）、`event`、`session_id`（固定空串 `""`）、`task_id`（固定空串 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`dll.read`、`pe.verified`、`selftest.ok`、`lab.ack`、`image.alloc`、`image.copied`、`reloc.done`、`import.loaded`、`protect.done`、`pdata.added`、`pdata.warn`、`dllmain.attach`、`dllmain.fail`、`pdata.deleted`、`cleanup.done`、`fatal`。

虚构的 `stderr` 日志示例（时间戳与地址为示意值，不是实测输出；`msg` 中的基址与入口为进程内临时值，仅用于靶场核对，不写载荷字节）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"refl-load","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"refl-load","event":"pe.verified","session_id":"","task_id":"","rc":0,"msg":"PE32+ AMD64 verified: size_of_image=0x4000 sections=5 entry_rva=0x1000","bytes":4096}
{"ts":"2026-12-22T08:00:00.155Z","level":"INFO","component":"refl-load","event":"image.alloc","session_id":"","task_id":"","rc":0,"msg":"mapped at base=0x0000000000040000 delta=0x0"}
{"ts":"2026-12-22T08:00:00.170Z","level":"INFO","component":"refl-load","event":"dllmain.attach","session_id":"","task_id":"","rc":0,"msg":"DllMain(DLL_PROCESS_ATTACH) returned TRUE: base=0x0000000000040000 entry=0x0000000000041000"}
{"ts":"2026-12-22T08:00:00.172Z","level":"INFO","component":"refl-load","event":"cleanup.done","session_id":"","task_id":"","rc":0,"msg":"DllMain(DLL_PROCESS_DETACH), pdata delete, FreeLibrary and VirtualFree completed"}
```
条件：日志写到 `stderr`，需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；不含 DLL 内容、真实地址与凭据，但 `msg` 含本机测试路径与临时内存地址，属于本机操作留痕。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | 反射加载、DllMain 调用与清理全部完成；`--help`；`--selftest` 成功 |
| 1 | `E_ARG` | 未知参数、缺值、`--log-level` 非法、路径为空或超 260 字符、缺 `--lab-ack`、显式 `--config` 不存在或不可读、输入 DLL 位于系统目录、输入 DLL 不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | 文件读取 I/O 错误、`VirtualAlloc`/`VirtualProtect`/`FlushInstructionCache` 失败、DllMain 未正常完成、意外异常；内存或文件 API 返回拒绝访问归 4 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 为空、超 1 MiB、BOM、非 UTF-8、语法错误、重复键、顶层非对象、对象结束后有多余内容（`E_JSON`）；`CSKF_LOG_LEVEL` 非法；PE 头/节/数据目录校验失败、文件超 64 MiB、重定位类型不支持或越界、导入 DLL/函数解析失败、`.pdata` 格式非法或注册失败、DllMain 返回 `FALSE`（`E_VERIFY`） |
| 4 | `E_PERM` | 读 `<DLL_PATH>`、读配置或 `VirtualAlloc`/`VirtualProtect` 返回 `ERROR_ACCESS_DENIED`，或 `LoadLibraryW` 依赖加载被拒 |

下面的单文件源码实现配置解析、PE 校验、连续内存映射、重定位、导入（含按序号）、节保护、`.pdata` 注册与注销、`DllMain` 调用和完整清理；中文注释标出关键结构字段、偏移、重定位类型与失败条件。
```cpp
// 反射式 DLL 加载器骨架（R-C2X-28）：当前进程内把自备无害 x64 DLL 的 RAW 字节手工映射，
// 依次做 PE 校验、VirtualAlloc 连续分配、头与逐节复制/BSS 清零、重定位、导入（名称/序号）、
// 节保护、.pdata 异常表注册与 DllMain 调用。输入 <DLL_PATH>（≤64 MiB），输出 stderr JSON Lines。
// 依赖 Windows SDK 10.0.22621 与 kernel32.lib；RtlAddFunctionTable/Delete 从 ntdll.dll 动态取址。
// 边界：仅隔离靶场；执行前须 --lab-ack；不提供远程注入与恶意 DLL。
#include <windows.h>
#include <winnt.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <algorithm>
// 编译期默认宏（D02 第 6 节四层注入的最底层，仅靶场示意值）
#ifndef CSKF_DLL_PATH_DEFAULT
#define CSKF_DLL_PATH_DEFAULT "./lab/demo.dll"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
static const size_t MAX_DLL_BYTES = 64ull * 1024 * 1024, MAX_CONFIG_BYTES = 1024 * 1024;
static const size_t MAX_SECTIONS = 96, MAX_PATH_CHARS = 260; // PE 节数上限；D02 path 长度上限
static const DWORD PAGE_SIZE_ASSUMED = 0x1000;               // x64 Windows 最小页大小
// 1. 日志与字符串工具（D02 第 4 节：UTF-8 无 BOM JSON Lines 写 stderr）
static int g_log_level = 1; // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
static int level_value(const std::string& s) {
    if (s == "DEBUG") return 0; if (s == "INFO") return 1;
    if (s == "WARN") return 2; if (s == "ERROR") return 3; return -1;
}
static const char* level_name(int v) { return v == 0 ? "DEBUG" : v == 2 ? "WARN" : v == 3 ? "ERROR" : "INFO"; }
static std::string utf8_from_wide(const std::wstring& w) {
    if (w.empty()) return std::string();
    int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string s(static_cast<size_t>(n - 1), '\0');
    WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), -1, &s[0], n, nullptr, nullptr);
    return s;
}
static std::wstring wide_from_utf8(const std::string& s) {
    if (s.empty()) return std::wstring();
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    if (n <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(n - 1), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, &w[0], n);
    return w;
}
static std::string json_escape(const std::string& s) { // 控制字符写 \u00XX，保证单行 JSON Lines
    static const char hex[] = "0123456789abcdef";
    std::string out; out.reserve(s.size() + 16);
    for (unsigned char c : s) {
        if (c == '"')  { out += "\\\""; continue; }
        if (c == '\\') { out += "\\\\"; continue; }
        if (c < 0x20) { out += "\\u00"; out += hex[(c >> 4) & 0xF]; out += hex[c & 0xF]; continue; }
        out += static_cast<char>(c);
    }
    return out;
}
// 固定字段全出；可选字段不适用时省略，不写 null（D02 第 4.1 节）
static void log_line(const char* level, const char* event, int rc, const std::string& msg,
                     const char* err = nullptr, long long bytes = -1, long long duration_ms = -1) {
    int lv = level_value(level ? level : "INFO"); if (lv < 0) lv = 1;
    if (lv < g_log_level) return;
    SYSTEMTIME st = {}; GetSystemTime(&st); // UTC，毫秒精度
    char ts[32] = {};
    std::snprintf(ts, sizeof(ts), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    std::string line = "{\"ts\":\"" + std::string(ts) + "\",\"level\":\"" + level +
                       "\",\"component\":\"refl-load\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
                       ",\"msg\":\"" + json_escape(msg.substr(0, 256)) + "\"";
    if (err) line += ",\"err\":\"" + json_escape(err) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    std::fwrite((line + "}\n").c_str(), 1, line.size() + 2, stderr);
    std::fflush(stderr);
}
static void log_fail(int rc, const char* short_code, const char* event,
                     const std::string& msg, DWORD win32 = 0) {
    std::string err = short_code;
    if (win32) err += ": Win32=" + std::to_string(win32);
    log_line("ERROR", event, rc, msg, err.c_str());
}
// D02 第 5.1 节：文件/内存访问被拒归 4（E_PERM），其余运行时失败归 2（E_INTERNAL）
static bool is_perm_err(DWORD e) { return e == ERROR_ACCESS_DENIED || e == ERROR_PRIVILEGE_NOT_HELD; }
static int rc_from_win32(DWORD e) { return is_perm_err(e) ? 4 : 2; }
static const char* short_from_win32(DWORD e) { return is_perm_err(e) ? "E_PERM" : "E_INTERNAL"; }
// 2. 最小严格 JSON 解析（只取 dll_path/log_level；拒绝 BOM、非 UTF-8、超 1 MiB、重复键、尾随内容）
struct JsonCfg { std::string dll_path, log_level; bool has_dll = false, has_level = false; int unknown = 0; };
static bool valid_utf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t need = 0; uint32_t cp = 0;
        if ((c & 0xE0) == 0xC0) { need = 1; cp = c & 0x1F; }
        else if ((c & 0xF0) == 0xE0) { need = 2; cp = c & 0x0F; }
        else if ((c & 0xF8) == 0xF0) { need = 3; cp = c & 0x07; }
        else return false;
        if (i + need >= s.size()) return false;
        for (size_t k = 1; k <= need; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((need == 1 && cp < 0x80) || (need == 2 && cp < 0x800) ||
            (need == 3 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += need + 1;
    }
    return true;
}
static void append_utf8(std::string& o, uint32_t cp) { // 码点编码为 UTF-8
    if (cp <= 0x7F) o.push_back(static_cast<char>(cp));
    else if (cp <= 0x7FF) { o.push_back(static_cast<char>(0xC0 | (cp >> 6)));
        o.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
    else if (cp <= 0xFFFF) { o.push_back(static_cast<char>(0xE0 | (cp >> 12)));
        o.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
        o.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
    else { o.push_back(static_cast<char>(0xF0 | (cp >> 18)));
        o.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
        o.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
        o.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
}
static void skip_ws(const char*& p, const char* e) {
    while (p < e && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')) ++p;
}
static bool hex4(const char*& p, const char* e, uint32_t& v) {
    if (e - p < 4) return false;
    v = 0;
    for (int i = 0; i < 4; ++i) {
        char c = *p++; v <<= 4;
        if (c >= '0' && c <= '9') v |= static_cast<uint32_t>(c - '0');
        else if (c >= 'a' && c <= 'f') v |= static_cast<uint32_t>(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') v |= static_cast<uint32_t>(c - 'A' + 10);
        else return false;
    }
    return true;
}
static bool parse_str(const char*& p, const char* e, std::string& o) { // 字符串解析与转义
    o.clear(); if (p >= e || *p != '"') return false;
    while (++p < e) {
        unsigned char c = static_cast<unsigned char>(*p++);
        if (c == '"') return true;
        if (c < 0x20) return false; // 裸控制字符非法
        if (c != '\\') { o.push_back(static_cast<char>(c)); continue; }
        if (p >= e) return false;
        char esc = *p++;
        if (esc == 'u') { uint32_t cp = 0; if (!hex4(p, e, cp) || cp >= 0xD800) return false; append_utf8(o, cp); }
        else { const char* sw = "\"\\/bfnrt", *dv = "\"\\/\b\f\n\r\t";
            const char* hit = esc ? std::strchr(sw, esc) : nullptr;
            if (!hit) return false; o.push_back(dv[hit - sw]); }
    }
    return false;
}
// 未知字段的值按合法 JSON 跳过（深度 ≤32），不打印其内容
static bool skip_val(const char*& p, const char* e, int d) {
    if (d > 32) return false;
    skip_ws(p, e); if (p >= e) return false;
    if (*p == '"') { std::string tmp; return parse_str(p, e, tmp); }
    char open = *p, close = (*p == '{') ? '}' : (*p == '[' ? ']' : 0);
    if (close) {
        ++p; skip_ws(p, e);
        if (p < e && *p == close) { ++p; return true; }
        while (true) {
            if (open == '{') { std::string k; if (!parse_str(p, e, k)) return false;
                skip_ws(p, e); if (p >= e || *p != ':') return false; ++p; }
            if (!skip_val(p, e, d + 1)) return false;
            skip_ws(p, e); if (p >= e) return false;
            if (*p == ',') { ++p; continue; }
            if (*p == close) { ++p; return true; }
            return false;
        }
    }
    const char* lit = (e - p >= 4 && std::memcmp(p, "true", 4) == 0) ? p + 4 :
                      (e - p >= 5 && std::memcmp(p, "false", 5) == 0) ? p + 5 :
                      (e - p >= 4 && std::memcmp(p, "null", 4) == 0) ? p + 4 : nullptr;
    if (lit) { p = lit; return true; }
    // 数字：[-]?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?
    const char* q = p; if (q < e && *q == '-') ++q;
    size_t digits = 0;
    while (q < e && *q >= '0' && *q <= '9') { ++q; ++digits; }
    if (digits == 0) return false;
    if (q < e && *q == '.') { ++q; digits = 0;
        while (q < e && *q >= '0' && *q <= '9') { ++q; ++digits; }
        if (digits == 0) return false; }
    if (q < e && (*q == 'e' || *q == 'E')) { ++q;
        if (q < e && (*q == '+' || *q == '-')) ++q;
        digits = 0;
        while (q < e && *q >= '0' && *q <= '9') { ++q; ++digits; }
        if (digits == 0) return false; }
    p = q; return true;
}
static bool parse_config(const std::string& text, JsonCfg& o) {
    if (text.empty() || text.size() > MAX_CONFIG_BYTES || !valid_utf8(text)) return false;
    if (text.size() >= 3 && (unsigned char)text[0] == 0xEF &&
        (unsigned char)text[1] == 0xBB && (unsigned char)text[2] == 0xBF) return false; // BOM
    const char* p = text.c_str(); const char* e = p + text.size();
    skip_ws(p, e); if (p >= e || *p != '{') return false; // 顶层须为对象
    ++p; skip_ws(p, e);
    if (p < e && *p == '}') { ++p; skip_ws(p, e); return p == e; }
    while (true) {
        std::string key, val;
        if (!parse_str(p, e, key)) return false;
        bool known = (key == "dll_path" || key == "log_level");
        if (known && ((key == "dll_path" && o.has_dll) || (key == "log_level" && o.has_level)))
            return false; // 重复键直接拒绝（D02 第 3.2 节）
        if (!known) ++o.unknown;
        skip_ws(p, e); if (p >= e || *p != ':') return false;
        ++p;
        if (known) {
            if (!parse_str(p, e, val)) return false; // 字段类型必须为 string
            if (key == "dll_path") { o.dll_path = val; o.has_dll = true; }
            else { o.log_level = val; o.has_level = true; }
        } else if (!skip_val(p, e, 0)) return false;
        skip_ws(p, e); if (p >= e) return false;
        if (*p == ',') { ++p; continue; }
        if (*p == '}') { ++p; break; }
        return false;
    }
    skip_ws(p, e); return p == e; // 对象结束后不得有多余内容
}
// 3. 命令行、配置合并与安全护栏
struct Cli {
    std::wstring dll, config, log_level;
    bool has_dll = false, has_config = false, has_level = false;
    bool lab_ack = false, selftest = false, help = false;
};
struct Opt { std::wstring dll; int log_level = 1; };
static int parse_cli(int argc, wchar_t** argv, Cli& c, std::string& why) {
    for (int i = 1; i < argc; ++i) {
        std::wstring a = argv[i];
        auto need = [&](std::wstring& dst, bool& flag, const char* name) -> bool {
            if (i + 1 >= argc) { why = std::string(name) + " requires a value"; return false; }
            dst = argv[++i]; flag = true; return true;
        };
        if (a == L"--dll") { if (!need(c.dll, c.has_dll, "--dll")) return 1; }
        else if (a == L"--config") { if (!need(c.config, c.has_config, "--config")) return 1; }
        else if (a == L"--log-level") { if (!need(c.log_level, c.has_level, "--log-level")) return 1; }
        else if (a == L"--lab-ack") c.lab_ack = true;
        else if (a == L"--selftest") c.selftest = true;
        else if (a == L"--help" || a == L"-h") c.help = true;
        else { why = "unknown option: " + utf8_from_wide(a); return 1; }
    }
    if ((c.has_dll && c.dll.empty()) || (c.has_config && c.config.empty()) ||
        (c.has_level && c.log_level.empty())) { why = "empty option value"; return 1; }
    return 0;
}
// 通用 UTF-8 文件读取（配置与 DLL 共用），超 cap 时返回 ERROR_FILE_TOO_LARGE
static bool read_utf8_file(const std::wstring& path, size_t cap, std::string& out, DWORD& err) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { err = GetLastError(); return false; }
    LARGE_INTEGER sz = {};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0) {
        err = GetLastError() ? GetLastError() : ERROR_READ_FAULT; CloseHandle(h); return false;
    }
    if (static_cast<uint64_t>(sz.QuadPart) > cap) {
        err = ERROR_FILE_TOO_LARGE; CloseHandle(h); return false;
    }
    out.resize(static_cast<size_t>(sz.QuadPart));
    size_t done = 0;
    while (done < out.size()) {
        DWORD got = 0;
        if (!ReadFile(h, &out[done], static_cast<DWORD>(out.size() - done), &got, nullptr) || got == 0) {
            err = GetLastError() ? GetLastError() : ERROR_READ_FAULT; CloseHandle(h); return false;
        }
        done += got;
    }
    CloseHandle(h); err = 0; return true;
}
static bool get_env_wide(const wchar_t* name, std::wstring& out) {
    DWORD n = GetEnvironmentVariableW(name, nullptr, 0);
    if (n == 0) return false;
    out.resize(n - 1); GetEnvironmentVariableW(name, &out[0], n); return true;
}
// 大小写不敏感路径前缀比较，用于拒绝加载系统目录 DLL
static bool has_prefix_i(const std::wstring& s, const std::wstring& pfx) {
    if (s.size() < pfx.size()) return false;
    for (size_t i = 0; i < pfx.size(); ++i) {
        wchar_t a = s[i], b = pfx[i];
        if (a >= L'a' && a <= L'z') a -= L'a' - L'A';
        if (b >= L'a' && b <= L'z') b -= L'a' - L'A';
        if (a != b) return false;
    }
    return true;
}
static bool is_system_path(const std::wstring& raw, std::wstring& full) {
    wchar_t buf[MAX_PATH + 1] = {}, sd[MAX_PATH + 1] = {}, wd[MAX_PATH + 1] = {};
    DWORD n = GetFullPathNameW(raw.c_str(), MAX_PATH + 1, buf, nullptr);
    if (n == 0 || n > MAX_PATH) { full = raw; return false; }
    full = buf;
    GetSystemDirectoryW(sd, MAX_PATH + 1); GetWindowsDirectoryW(wd, MAX_PATH + 1);
    std::wstring s = sd, w = wd;
    if (!s.empty() && s.back() != L'\\') s += L'\\';
    if (!w.empty() && w.back() != L'\\') w += L'\\';
    return has_prefix_i(full, s) || has_prefix_i(full, s + L"SysWOW64\\") || has_prefix_i(full, w);
}
static int resolve_config(const Cli& c, Opt& o, std::string& why, std::string& err) {
    // 配置入口优先级：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT
    std::wstring cfg_path; bool explicit_cfg = false;
    if (c.has_config) { cfg_path = c.config; explicit_cfg = true; }
    else if (get_env_wide(L"CSKF_CONFIG", cfg_path)) explicit_cfg = true;
    else cfg_path = wide_from_utf8(CSKF_CONFIG_DEFAULT);
    JsonCfg jc;
    if (!cfg_path.empty()) {
        std::string text; DWORD ioerr = 0;
        if (!read_utf8_file(cfg_path, MAX_CONFIG_BYTES, text, ioerr)) {
            if (explicit_cfg) {
                why = "explicit config file unreadable";
                bool nf = (ioerr == ERROR_FILE_NOT_FOUND || ioerr == ERROR_PATH_NOT_FOUND);
                if (ioerr == ERROR_FILE_TOO_LARGE) { err = "E_JSON"; return 3; } // 超 1 MiB 归配置校验失败
                err = nf ? "E_NOT_FOUND" : short_from_win32(ioerr);
                return nf ? 1 : rc_from_win32(ioerr);
            } // 默认配置不存在时跳过文件层继续
        } else {
            if (!parse_config(text, jc)) { why = "invalid JSON config"; err = "E_JSON"; return 3; }
            log_line("INFO", "config.loaded", 0, "config file parsed");
            if (jc.unknown > 0)
                log_line("WARN", "config.unknown", 0, "unknown JSON keys ignored: " + std::to_string(jc.unknown));
        }
    }
    // <DLL_PATH>：CLI > CSKF_DLL_PATH > JSON dll_path > CSKF_DLL_PATH_DEFAULT
    std::wstring dll, elvl;
    if (c.has_dll) dll = c.dll;
    else if (!get_env_wide(L"CSKF_DLL_PATH", dll)) dll = jc.has_dll ? wide_from_utf8(jc.dll_path) :
                                                                      wide_from_utf8(CSKF_DLL_PATH_DEFAULT);
    if (dll.empty() || dll.size() > MAX_PATH_CHARS) { why = "dll_path empty or exceeds 260 characters"; err = "E_ARG"; return 1; }
    // <LOG_LEVEL>：CLI > CSKF_LOG_LEVEL > JSON log_level > CSKF_LOG_LEVEL_DEFAULT
    std::string lvl = c.has_level ? utf8_from_wide(c.log_level) :
        (get_env_wide(L"CSKF_LOG_LEVEL", elvl) ? utf8_from_wide(elvl) :
        (jc.has_level ? jc.log_level : std::string(CSKF_LOG_LEVEL_DEFAULT)));
    int lv = level_value(lvl);
    if (lv < 0) {
        why = "invalid log_level (expected DEBUG/INFO/WARN/ERROR)";
        err = c.has_level ? "E_ARG" : "E_VERIFY"; // D02：命令行非法归 1，其余层非法归 3
        return c.has_level ? 1 : 3;
    }
    g_log_level = o.log_level = lv;
    std::wstring full;
    if (is_system_path(dll, full)) { why = "refuse to reflectively load a Windows/system directory DLL"; err = "E_ARG"; return 1; }
    o.dll = full; return 0;
}
// 4. PE 头与节表校验（只读 RAW 文件，不执行任何映射）
struct PeInfo {
    const IMAGE_NT_HEADERS64* nt = nullptr;
    const IMAGE_SECTION_HEADER* sec = nullptr;
    DWORD sec_align = 0, page_size = PAGE_SIZE_ASSUMED;
};
static DWORD align_up_dw(DWORD v, DWORD a) {
    return a ? static_cast<DWORD>(((static_cast<uint64_t>(v) + a - 1) / a) * a) : v;
}
static bool rva_in_image(const IMAGE_NT_HEADERS64& nt, DWORD rva, uint64_t len) {
    return static_cast<uint64_t>(rva) + len <= static_cast<uint64_t>(nt.OptionalHeader.SizeOfImage);
}
static bool get_data_dir(const IMAGE_NT_HEADERS64& nt, int idx, DWORD& rva, DWORD& sz) {
    if (idx < 0 || static_cast<DWORD>(idx) >= nt.OptionalHeader.NumberOfRvaAndSizes) return false;
    rva = nt.OptionalHeader.DataDirectory[idx].VirtualAddress;
    sz = nt.OptionalHeader.DataDirectory[idx].Size; return true;
}
static bool validate_pe(const std::vector<uint8_t>& f, PeInfo& p, std::string& why) {
    if (f.size() < sizeof(IMAGE_DOS_HEADER) + sizeof(IMAGE_NT_HEADERS64)) {
        why = "file smaller than DOS+NT headers"; return false;
    }
    const IMAGE_DOS_HEADER* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(f.data());
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) { why = "missing MZ signature"; return false; }
    // e_lfanew 是 NT 头相对文件起始的偏移；限制上界避免畸形值造成越界读
    if (dos->e_lfanew < sizeof(IMAGE_DOS_HEADER) ||
        dos->e_lfanew > f.size() - sizeof(IMAGE_NT_HEADERS64) || dos->e_lfanew > 0x10000000) {
        why = "e_lfanew out of range"; return false;
    }
    const IMAGE_NT_HEADERS64* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(f.data() + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) { why = "missing PE\\0\\0 signature"; return false; }
    if (nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) { why = "not AMD64 PE32+"; return false; }
    if (nt->FileHeader.SizeOfOptionalHeader != sizeof(IMAGE_OPTIONAL_HEADER64)) {
        why = "unexpected SizeOfOptionalHeader"; return false;
    }
    if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { why = "not PE32+ optional header"; return false; }
    SYSTEM_INFO si = {}; GetSystemInfo(&si);
    p.page_size = si.dwPageSize ? si.dwPageSize : PAGE_SIZE_ASSUMED;
    DWORD sa = nt->OptionalHeader.SectionAlignment, fa = nt->OptionalHeader.FileAlignment;
    if (sa < p.page_size || (sa & 1) != 0 || fa < 0x200 || sa < fa) {
        why = "invalid SectionAlignment/FileAlignment"; return false;
    }
    DWORD soh = nt->OptionalHeader.SizeOfHeaders, soi = nt->OptionalHeader.SizeOfImage;
    WORD ns = nt->FileHeader.NumberOfSections;
    if (soh == 0 || soh > f.size() || soi < soh || soi > MAX_DLL_BYTES || (soi % sa) != 0) {
        why = "invalid SizeOfHeaders/SizeOfImage"; return false;
    }
    if (ns == 0 || ns > MAX_SECTIONS || nt->OptionalHeader.NumberOfRvaAndSizes > IMAGE_NUMBEROF_DIRECTORY_ENTRIES) {
        why = "invalid NumberOfSections or NumberOfRvaAndSizes"; return false;
    }
    uint64_t tbl = static_cast<uint64_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64);
    uint64_t sec_end = tbl + static_cast<uint64_t>(ns) * sizeof(IMAGE_SECTION_HEADER);
    if (sec_end > soh || sec_end > f.size()) { why = "section table outside headers"; return false; }
    const IMAGE_SECTION_HEADER* sec = reinterpret_cast<const IMAGE_SECTION_HEADER*>(f.data() + tbl);
    for (WORD i = 0; i < ns; ++i) {
        DWORD vsz = sec[i].Misc.VirtualSize ? sec[i].Misc.VirtualSize : sec[i].SizeOfRawData;
        DWORD span = align_up_dw(vsz, sa), raw = sec[i].SizeOfRawData;
        if (span > 0 && !rva_in_image(*nt, sec[i].VirtualAddress, span)) {
            why = "section virtual span exceeds SizeOfImage"; return false;
        }
        if (raw > 0 && static_cast<uint64_t>(sec[i].PointerToRawData) + raw > f.size()) {
            why = "section raw data exceeds file size"; return false;
        }
    }
    // 只用本卡访问的数据目录必须落在 SizeOfImage 内（SECURITY 目录是文件偏移，不在此列）
    const int dirs[] = { IMAGE_DIRECTORY_ENTRY_IMPORT, IMAGE_DIRECTORY_ENTRY_BASERELOC,
                         IMAGE_DIRECTORY_ENTRY_EXCEPTION };
    for (int idx : dirs) {
        DWORD rva = 0, sz = 0;
        if (get_data_dir(*nt, idx, rva, sz) && sz > 0 && !rva_in_image(*nt, rva, sz)) {
            why = "data directory out of image bounds"; return false;
        }
    }
    p.nt = nt; p.sec = sec; p.sec_align = sa; return true;
}
// 5. 保护映射与 PE 映像操作（全部基于已复制到 base 的连续映像）
static DWORD protect_from_chars(DWORD ch) { // R/W/X 三位 → 8 种 PAGE_*，保留 NOT_CACHED
    bool x = (ch & IMAGE_SCN_MEM_EXECUTE) != 0, r = (ch & IMAGE_SCN_MEM_READ) != 0,
         w = (ch & IMAGE_SCN_MEM_WRITE) != 0;
    DWORD pr = (!x && !r && !w) ? PAGE_NOACCESS : (!x && !r &&  w) ? PAGE_READWRITE :
               (!x &&  r && !w) ? PAGE_READONLY  : (!x &&  r &&  w) ? PAGE_READWRITE :
               ( x && !r && !w) ? PAGE_EXECUTE   : ( x &&  r && !w) ? PAGE_EXECUTE_READ :
                                  PAGE_EXECUTE_READWRITE;
    if (ch & IMAGE_SCN_MEM_NOT_CACHED) pr |= PAGE_NOCACHE;
    return pr;
}
// 读取 ntdll 的异常表注册/注销函数（避免链接 ntdll.lib）
using AddFn    = BOOLEAN (NTAPI *)(PRUNTIME_FUNCTION, DWORD, DWORD64);
using DeleteFn = BOOLEAN (NTAPI *)(PRUNTIME_FUNCTION);
static AddFn g_pfn_add = nullptr; static DeleteFn g_pfn_delete = nullptr;
static void resolve_pdata_api() {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll"); if (!ntdll) return;
    g_pfn_add    = reinterpret_cast<AddFn>(GetProcAddress(ntdll, "RtlAddFunctionTable"));
    g_pfn_delete = reinterpret_cast<DeleteFn>(GetProcAddress(ntdll, "RtlDeleteFunctionTable"));
}
// 重定位：IMAGE_REL_BASED_* 的类型高 4 位、页内偏移低 12 位
static bool apply_relocations(uint8_t* base, const IMAGE_NT_HEADERS64& nt,
                              std::string& why, int& entries_done) {
    DWORD rva = 0, sz = 0;
    if (!get_data_dir(nt, IMAGE_DIRECTORY_ENTRY_BASERELOC, rva, sz) || sz == 0) return true;
    if (!rva_in_image(nt, rva, sz)) { why = "reloc directory outside image"; return false; }
    // delta 为有符号差；对 64/32 位目标用无符号加法即得到正确的补码环绕结果
    uint64_t delta = reinterpret_cast<uintptr_t>(base) - static_cast<uint64_t>(nt.OptionalHeader.ImageBase);
    if (delta == 0) return true; // 恰好落在首选 ImageBase，无需修正
    uint8_t* cur = base + rva, *end = cur + sz;
    while (cur < end) {
        if (end - cur < static_cast<ptrdiff_t>(sizeof(IMAGE_BASE_RELOCATION))) {
            why = "truncated relocation block header"; return false;
        }
        const IMAGE_BASE_RELOCATION* blk = reinterpret_cast<const IMAGE_BASE_RELOCATION*>(cur);
        if (blk->VirtualAddress == 0 && blk->SizeOfBlock == 0) break; // 结束哨兵
        if (blk->SizeOfBlock < sizeof(IMAGE_BASE_RELOCATION) || blk->SizeOfBlock > static_cast<DWORD>(end - cur)) {
            why = "invalid IMAGE_BASE_RELOCATION.SizeOfBlock"; return false;
        }
        const WORD* item = reinterpret_cast<const WORD*>(cur + sizeof(IMAGE_BASE_RELOCATION));
        const WORD* item_end = reinterpret_cast<const WORD*>(cur + blk->SizeOfBlock);
        for (; item < item_end; ++item, ++entries_done) {
            WORD type = static_cast<WORD>(*item >> 12); // 高 4 位：重定位类型
            WORD off  = static_cast<WORD>(*item & 0x0FFF); // 低 12 位：页内偏移
            DWORD trva = blk->VirtualAddress + off;
            if (type == IMAGE_REL_BASED_ABSOLUTE) continue; // 0：对齐填充，不改
            if (type == IMAGE_REL_BASED_DIR64) {
                if (!rva_in_image(nt, trva, 8)) { why = "DIR64 relocation out of image"; return false; }
                uint64_t v = 0; std::memcpy(&v, base + trva, 8);
                v += delta; // x64 绝对地址指针最常见类型
                std::memcpy(base + trva, &v, 8);
            } else if (type == IMAGE_REL_BASED_HIGHLOW) {
                if (!rva_in_image(nt, trva, 4)) { why = "HIGHLOW relocation out of image"; return false; }
                uint32_t v = 0; std::memcpy(&v, base + trva, 4);
                v += static_cast<uint32_t>(delta & 0xFFFFFFFFull);
                std::memcpy(base + trva, &v, 4);
            } else {
                // HIGH/LOW/HIGHADJ/ARM/MIPS 等类型在 MSVC x64 DLL 中不生成；
                // HIGHADJ 还需配对 LOW 项并作进位调整，显式拒绝比静默漏改更安全。
                why = "unsupported IMAGE_REL_BASED type=" + std::to_string(type); return false;
            }
        }
        cur += blk->SizeOfBlock; // 下一块紧跟本块，直到 VirtualAddress==0 或耗尽 sz
    }
    return true;
}
// 导入解析：按 DLL 名 LoadLibraryW；按名称或序号 GetProcAddress 填充 FirstThunk(IAT)
static bool resolve_imports(uint8_t* base, const IMAGE_NT_HEADERS64& nt,
                            std::vector<HMODULE>& libs, std::string& why,
                            DWORD& last_error, int& resolved) {
    DWORD rva = 0, sz = 0;
    if (!get_data_dir(nt, IMAGE_DIRECTORY_ENTRY_IMPORT, rva, sz) || sz == 0) return true;
    if (!rva_in_image(nt, rva, sz)) { why = "import directory outside image"; return false; }
    uint8_t* dir_end = base + rva + sz;
    auto cstr_in_image = [&](DWORD nrva) -> const char* {
        if (!rva_in_image(nt, nrva, 1)) return nullptr;
        const char* s = reinterpret_cast<const char*>(base + nrva);
        return std::memchr(s, 0, nt.OptionalHeader.SizeOfImage - nrva) ? s : nullptr; // 映像内 NUL 结尾
    };
    const IMAGE_IMPORT_DESCRIPTOR* desc = reinterpret_cast<const IMAGE_IMPORT_DESCRIPTOR*>(base + rva);
    for (; reinterpret_cast<uint8_t*>(desc) + sizeof(IMAGE_IMPORT_DESCRIPTOR) <= dir_end; ++desc) {
        if (desc->Name == 0) return true; // Name==0 描述符终止导入表
        const char* ansi = cstr_in_image(desc->Name);
        if (!ansi) { why = "import DLL name not NUL-terminated in image"; return false; }
        // ANSI DLL 名转 UTF-16LE 后交给 LoadLibraryW；依赖 DLL 会正常触发 Sysmon 7
        int wlen = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, ansi, -1, nullptr, 0);
        if (wlen <= 0) { why = "import DLL name is not valid UTF-8"; return false; }
        std::wstring wname(static_cast<size_t>(wlen - 1), L'\0');
        MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, ansi, -1, &wname[0], wlen);
        HMODULE h = LoadLibraryW(wname.c_str());
        if (!h) { last_error = GetLastError(); why = "LoadLibraryW failed for an imported DLL"; return false; }
        libs.push_back(h); // 成功加载的依赖入栈，失败或清理时逆序 FreeLibrary
        // INT（OriginalFirstThunk）保存原始名称/序号；IAT（FirstThunk）存解析后的实际地址
        DWORD int_rva = desc->OriginalFirstThunk ? desc->OriginalFirstThunk : desc->FirstThunk;
        DWORD iat_rva = desc->FirstThunk;
        if (!rva_in_image(nt, int_rva, sizeof(IMAGE_THUNK_DATA64)) ||
            !rva_in_image(nt, iat_rva, sizeof(IMAGE_THUNK_DATA64))) {
            why = "import thunk array outside image"; return false;
        }
        const IMAGE_THUNK_DATA64* inth = reinterpret_cast<const IMAGE_THUNK_DATA64*>(base + int_rva);
        IMAGE_THUNK_DATA64* iat = reinterpret_cast<IMAGE_THUNK_DATA64*>(base + iat_rva);
        for (size_t k = 0; ; ++k) {
            DWORD step = static_cast<DWORD>(k * sizeof(IMAGE_THUNK_DATA64));
            if (!rva_in_image(nt, int_rva + step, sizeof(IMAGE_THUNK_DATA64)) ||
                !rva_in_image(nt, iat_rva + step, sizeof(IMAGE_THUNK_DATA64))) {
                why = "import thunk array not terminated inside image"; return false;
            }
            ULONGLONG raw = inth[k].u1.AddressOfData;
            if (raw == 0) break; // 空项终止
            FARPROC fn = nullptr;
            if (IMAGE_SNAP_BY_ORDINAL64(raw)) {
                // 按序号导入：高位置 1，低 16 位为序数，MAKEINTRESOURCEA 传给 GetProcAddress
                fn = GetProcAddress(h, MAKEINTRESOURCEA(static_cast<WORD>(IMAGE_ORDINAL64(raw))));
            } else {
                // 按名称导入：AddressOfData 指向 IMAGE_IMPORT_BY_NAME（Hint[2] + Name[]）
                DWORD nb_rva = static_cast<DWORD>(raw);
                if (!rva_in_image(nt, nb_rva, sizeof(IMAGE_IMPORT_BY_NAME))) {
                    why = "IMAGE_IMPORT_BY_NAME outside image"; return false;
                }
                const char* sym = cstr_in_image(nb_rva + 2); // Name 在结构偏移 2
                if (!sym) { why = "import symbol name not NUL-terminated"; return false; }
                fn = GetProcAddress(h, sym);
            }
            if (!fn) { last_error = GetLastError(); why = "GetProcAddress failed for an imported function"; return false; }
            iat[k].u1.Function = reinterpret_cast<ULONGLONG>(reinterpret_cast<uintptr_t>(fn));
            ++resolved;
        }
    }
    why = "import directory not terminated"; return false;
}
// x64 异常处理表 .pdata（IMAGE_DIRECTORY_ENTRY_EXCEPTION，下标 3）
static bool register_pdata(uint8_t* base, const IMAGE_NT_HEADERS64& nt,
                           PRUNTIME_FUNCTION& out, DWORD& count, std::string& why) {
    out = nullptr; count = 0;
    DWORD rva = 0, sz = 0;
    if (!get_data_dir(nt, IMAGE_DIRECTORY_ENTRY_EXCEPTION, rva, sz) || sz == 0) return true;
    if (sz % sizeof(IMAGE_RUNTIME_FUNCTION_ENTRY) != 0 || !rva_in_image(nt, rva, sz)) {
        why = "invalid .pdata directory size or bounds"; return false;
    }
    count = sz / sizeof(IMAGE_RUNTIME_FUNCTION_ENTRY);
    const IMAGE_RUNTIME_FUNCTION_ENTRY* e = reinterpret_cast<const IMAGE_RUNTIME_FUNCTION_ENTRY*>(base + rva);
    while (count > 0 && e[count - 1].BeginAddress == 0 &&
           e[count - 1].EndAddress == 0 && e[count - 1].UnwindData == 0) --count; // 裁掉尾部哨兵
    if (count == 0) return true;
    resolve_pdata_api();
    if (!g_pfn_add) {
        log_line("WARN", "pdata.warn", 0, "RtlAddFunctionTable unavailable; SEH/C++ unwind in DllMain not guaranteed");
        out = nullptr; count = 0; return true;
    }
    // 表中 BeginAddress/EndAddress/UnwindData 都是 RVA，第三个参数给映像基址
    PRUNTIME_FUNCTION tbl = reinterpret_cast<PRUNTIME_FUNCTION>(base + rva);
    if (!g_pfn_add(tbl, count, static_cast<DWORD64>(reinterpret_cast<uintptr_t>(base)))) {
        why = "RtlAddFunctionTable failed"; return false;
    }
    out = tbl; return true;
}
using DllMainFn = BOOL (WINAPI *)(HINSTANCE, DWORD, LPVOID);
// RAII 清理守卫：注销 .pdata → 按 Windows 加载器语义调用 DETACH → 卸载依赖 → 释放映像
struct ImageGuard {
    uint8_t* base = nullptr; DWORD size = 0, entry_rva = 0;
    PRUNTIME_FUNCTION pdata = nullptr;
    std::vector<HMODULE> libs;
    bool attach_ok = false, active = false;
    void cleanup(bool log_events) {
        if (!active) return;
        active = false;
        if (pdata && g_pfn_delete) {
            g_pfn_delete(pdata); pdata = nullptr;
            if (log_events) log_line("INFO", "pdata.deleted", 0, "RtlDeleteFunctionTable completed");
        }
        if (attach_ok && entry_rva && base) // 仅 ATTACH 返回 TRUE 时调 DETACH；FALSE 按 Ldrp 语义不调
            reinterpret_cast<DllMainFn>(base + entry_rva)(
                reinterpret_cast<HINSTANCE>(base), DLL_PROCESS_DETACH, nullptr);
        for (auto it = libs.rbegin(); it != libs.rend(); ++it) FreeLibrary(*it);
        libs.clear();
        if (base) {
            VirtualFree(base, 0, MEM_RELEASE); base = nullptr;
            if (log_events) log_line("INFO", "cleanup.done", 0,
                "DllMain(DLL_PROCESS_DETACH), dependency unload and VirtualFree completed");
        }
    }
    ~ImageGuard() { cleanup(false); }
};
// 6. 读文件与执行链
static bool read_dll(const std::wstring& path, std::vector<uint8_t>& buf, DWORD& err) {
    std::string raw;
    if (!read_utf8_file(path, MAX_DLL_BYTES, raw, err)) return false;
    if (raw.empty()) { err = ERROR_FILE_TOO_LARGE; return false; }
    buf.assign(raw.begin(), raw.end()); err = 0; return true;
}
static int run_reflective(const std::vector<uint8_t>& file, const PeInfo& pe) {
    const IMAGE_NT_HEADERS64& nt = *pe.nt;
    ImageGuard g;
    g.size = nt.OptionalHeader.SizeOfImage;
    g.entry_rva = nt.OptionalHeader.AddressOfEntryPoint;
    std::string why; char buf[160] = {};
    // (1) 按 SizeOfImage 一次分配连续 RW 内存；首选 ImageBase 失败则任取地址
    uint8_t* mem = static_cast<uint8_t*>(VirtualAlloc(
        reinterpret_cast<LPVOID>(static_cast<uintptr_t>(nt.OptionalHeader.ImageBase)),
        g.size, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE));
    if (!mem) mem = static_cast<uint8_t*>(VirtualAlloc(nullptr, g.size, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE));
    if (!mem) {
        DWORD e = GetLastError();
        log_fail(rc_from_win32(e), short_from_win32(e), "image.alloc", "VirtualAlloc(SizeOfImage) failed", e);
        return rc_from_win32(e);
    }
    g.base = mem; g.active = true;
    uint64_t delta = reinterpret_cast<uintptr_t>(mem) - static_cast<uint64_t>(nt.OptionalHeader.ImageBase);
    std::snprintf(buf, sizeof(buf), "mapped at base=0x%016llx delta=0x%llx size=0x%x",
                  static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(mem)), static_cast<unsigned long long>(delta), g.size);
    log_line("INFO", "image.alloc", 0, buf);
    // (2) 复制 PE 头（SizeOfHeaders 字节）
    std::memcpy(mem, file.data(), nt.OptionalHeader.SizeOfHeaders);
    // (3) 逐节按 VirtualAddress/PointerToRawData/SizeOfRawData 复制，并清零 BSS 尾部
    for (WORD i = 0; i < nt.FileHeader.NumberOfSections; ++i) {
        const IMAGE_SECTION_HEADER& s = pe.sec[i];
        DWORD vsz = s.Misc.VirtualSize ? s.Misc.VirtualSize : s.SizeOfRawData;
        DWORD span = align_up_dw(vsz, pe.sec_align), copied = 0;
        if (span == 0) continue;
        if (s.SizeOfRawData > 0) {
            copied = (std::min)(s.SizeOfRawData, span); // 不越过虚拟跨度
            std::memcpy(mem + s.VirtualAddress, file.data() + s.PointerToRawData, copied);
        }
        // .bss 尾部清零：VirtualAlloc 已清零，显式 memset 防止内存复用假设
        if (copied < span) std::memset(mem + s.VirtualAddress + copied, 0, span - copied);
    }
    log_line("INFO", "image.copied", 0, "headers and all sections copied; BSS zeroed");
    // (4) 重定位：必须在节复制之后，否则补丁会被节数据覆盖
    int relocs = 0;
    if (!apply_relocations(mem, nt, why, relocs)) { log_fail(3, "E_VERIFY", "reloc.done", "relocation failed: " + why); return 3; }
    std::snprintf(buf, sizeof(buf), "relocations applied: %d entries delta=0x%llx", relocs, static_cast<unsigned long long>(delta));
    log_line("INFO", "reloc.done", 0, buf);
    // (5) 导入解析：LoadLibraryW + GetProcAddress（含按序号导入），填充 IAT
    DWORD ioerr = 0; int imports = 0;
    if (!resolve_imports(mem, nt, g.libs, why, ioerr, imports)) {
        int rc = is_perm_err(ioerr) ? 4 : 3;
        log_fail(rc, rc == 4 ? "E_PERM" : "E_VERIFY", "import.loaded", "import resolution failed: " + why, ioerr);
        return rc;
    }
    std::snprintf(buf, sizeof(buf), "IAT resolved: %d functions, %zu dependency modules", imports, g.libs.size());
    log_line("INFO", "import.loaded", 0, buf);
    // (6) 逐节恢复保护并刷指令缓存；头区域置为只读
    for (WORD i = 0; i < nt.FileHeader.NumberOfSections; ++i) {
        const IMAGE_SECTION_HEADER& s = pe.sec[i];
        DWORD vsz = s.Misc.VirtualSize ? s.Misc.VirtualSize : s.SizeOfRawData;
        DWORD span = align_up_dw(vsz, pe.sec_align), oldp = 0;
        if (span == 0) continue;
        if (!VirtualProtect(mem + s.VirtualAddress, span, protect_from_chars(s.Characteristics), &oldp)) {
            DWORD e = GetLastError();
            log_fail(rc_from_win32(e), short_from_win32(e), "protect.done", "VirtualProtect(section) failed", e);
            return rc_from_win32(e);
        }
    }
    DWORD oldp = 0;
    if (!VirtualProtect(mem, align_up_dw(nt.OptionalHeader.SizeOfHeaders, pe.page_size), PAGE_READONLY, &oldp))
        log_line("WARN", "protect.done", 0, "header PAGE_READONLY failed; continuing");
    FlushInstructionCache(GetCurrentProcess(), nullptr, 0);
    log_line("INFO", "protect.done", 0, "section protections restored and instruction cache flushed");
    // (7) 注册 .pdata 异常表，必须在 DllMain 之前
    DWORD pdata_count = 0;
    if (!register_pdata(mem, nt, g.pdata, pdata_count, why)) { log_fail(3, "E_VERIFY", "pdata.added", "pdata registration failed: " + why); return 3; }
    if (g.pdata) {
        std::snprintf(buf, sizeof(buf), "RtlAddFunctionTable registered %lu entries", static_cast<unsigned long>(pdata_count));
        log_line("INFO", "pdata.added", 0, buf);
    }
    // (8) 调用 DllMain(DLL_PROCESS_ATTACH)，第三参数按动态加载约定传 nullptr
    if (g.entry_rva != 0) {
        if (!rva_in_image(nt, g.entry_rva, 1)) { log_fail(3, "E_VERIFY", "dllmain.attach", "AddressOfEntryPoint outside image"); return 3; }
        g.attach_ok = reinterpret_cast<DllMainFn>(mem + g.entry_rva)(
            reinterpret_cast<HINSTANCE>(mem), DLL_PROCESS_ATTACH, nullptr) != FALSE;
        std::snprintf(buf, sizeof(buf), "DllMain(DLL_PROCESS_ATTACH) returned %s: base=0x%016llx entry=0x%016llx",
                      g.attach_ok ? "TRUE" : "FALSE",
                      static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(mem)),
                      static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(mem + g.entry_rva)));
        if (g.attach_ok) log_line("INFO", "dllmain.attach", 0, buf);
        else { log_line("ERROR", "dllmain.fail", 2, buf, "E_VERIFY"); g.cleanup(false); return 2; }
    } else {
        std::snprintf(buf, sizeof(buf), "no DllMain entry (AddressOfEntryPoint=0), base=0x%016llx",
                      static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(mem)));
        log_line("INFO", "dllmain.attach", 0, buf);
    }
    g.cleanup(true); return 0; // (9) 正常收尾：DETACH、注销 .pdata、卸载依赖、释放整块内存
}
int wmain(int argc, wchar_t** argv) {
    SetConsoleOutputCP(CP_UTF8); // 让 stderr 的 UTF-8 JSON Lines 在控制台正确显示
    Cli cli; std::string why, err;
    int rc = parse_cli(argc, argv, cli, why);
    if (rc != 0) { log_fail(rc, "E_ARG", "fatal", why); return rc; }
    if (cli.help) { std::fputs(
        "ReflectiveDllLoad (R-C2X-28): [--dll <DLL_PATH>] [--config <CONFIG_FILE>] "
        "[--log-level DEBUG|INFO|WARN|ERROR] [--lab-ack] [--selftest]\n", stderr); return 0; }
    Opt opt;
    rc = resolve_config(cli, opt, why, err);
    if (rc != 0) { log_fail(rc, err.c_str(), "fatal", why); return rc; }
    log_line("INFO", "config.loaded", 0, "config loaded: log_level=" + std::string(level_name(opt.log_level)));
    std::vector<uint8_t> file; DWORD ioerr = 0;
    if (!read_dll(opt.dll, file, ioerr)) {
        bool nf = (ioerr == ERROR_FILE_NOT_FOUND || ioerr == ERROR_PATH_NOT_FOUND);
        rc = nf ? 1 : rc_from_win32(ioerr);
        log_fail(rc, nf ? "E_NOT_FOUND" : short_from_win32(ioerr),
                 "dll.read", "read DLL failed: " + utf8_from_wide(opt.dll), ioerr);
        return rc;
    }
    log_line("INFO", "dll.read", 0, "DLL raw bytes loaded", nullptr, static_cast<long long>(file.size()));
    PeInfo pe; char info[160] = {};
    if (!validate_pe(file, pe, why)) { log_fail(3, "E_VERIFY", "pe.verified", "PE validation failed: " + why); return 3; }
    std::snprintf(info, sizeof(info), "PE32+ AMD64 verified: size_of_image=0x%x sections=%u entry_rva=0x%x",
                  pe.nt->OptionalHeader.SizeOfImage, pe.nt->FileHeader.NumberOfSections,
                  pe.nt->OptionalHeader.AddressOfEntryPoint);
    log_line("INFO", "pe.verified", 0, info, nullptr, static_cast<long long>(file.size()));
    if (cli.selftest) {
        log_line("INFO", "selftest.ok", 0, "selftest passed: config, file and PE header verified; no memory allocated, no DLL loaded");
        return 0;
    }
    if (!cli.lab_ack) { log_fail(1, "E_ARG", "lab.ack", "explicit --lab-ack required for isolated lab execution"); return 1; }
    log_line("INFO", "lab.ack", 0, "isolated lab authorization acknowledged");
    try { return run_reflective(file, pe); }
    catch (const std::exception& ex) { log_fail(2, "E_INTERNAL", "fatal", std::string("unexpected exception: ") + ex.what()); return 2; }
    catch (...) { log_fail(2, "E_INTERNAL", "fatal", "unexpected non-standard exception"); return 2; }
}
```
条件：仅在已授权隔离靶场、自有测试虚拟机或自有测试进程使用；`<DLL_PATH>` 为自备无害 x64 DLL 且通过 `--lab-ack` 确认，`--selftest` 不分配内存、不加载依赖、不调用 `DllMain`；系统目录 DLL 被源码拒绝。
检测/噪声：进程内产生 `VirtualAlloc(SizeOfImage, PAGE_READWRITE)`、逐节写入与 `VirtualProtect` 保护变更、`FlushInstructionCache`、`LoadLibraryW` 依赖加载（Sysmon 7）、`RtlAddFunctionTable`（若 DLL 有 `.pdata`）、手动 `DllMain` 调用；目标 DLL 自身无 Sysmon 7 事件、不在 PEB 模块列表，详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 ReflectiveDllLoad.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `ReflectiveDllLoad.exe`，编译产物不提交；仅静态撰写与核对，本次未执行编译或运行）。

## 预期行为与失败分支

正常链路：`wmain` 合并配置并校验路径 → 读 RAW 文件 → `validate_pe` 校验 DOS/NT 头、可选头、节表与数据目录 → `--lab-ack` 确认 → `VirtualAlloc` 一次分配 `SizeOfImage`（先试 `ImageBase`，失败回退任意地址）→ 复制 `SizeOfHeaders` 与逐节数据并清零 BSS → `apply_relocations` 按 `delta` 修正 → `resolve_imports` 用 `LoadLibraryW` 加载依赖并填充 IAT（按名称与按序号）→ 逐节 `VirtualProtect` 并 `FlushInstructionCache` → `RtlAddFunctionTable` 注册 `.pdata` → `DllMain(DLL_PROCESS_ATTACH)` → 调用 `DllMain(DLL_PROCESS_DETACH)`、`RtlDeleteFunctionTable`、逆序 `FreeLibrary` 与 `VirtualFree` → 退出 0。无害测试 DLL 预期 `DllMain` 返回 `TRUE`，日志 `dllmain.attach` 含进程内临时基址与入口地址，`cleanup.done` 表示回收完成。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 权限不足（读 DLL、读显式配置、`VirtualAlloc`/`VirtualProtect` 或依赖 `LoadLibraryW` 返回 `ERROR_ACCESS_DENIED`） | 记对应阶段失败，`ImageGuard` 释放已分配内存与已加载依赖 | 4 | `E_PERM` |
| 未知参数、缺值、`--log-level` 非法、路径为空或超 260 字符、缺 `--lab-ack`、显式 `--config` 不存在、dll 文件不存在、系统目录 DLL | 校验阶段拒绝，不分配内存、不加载依赖 | 1 | `E_ARG`／`E_NOT_FOUND`（`fatal`、`lab.ack`） |
| 默认 `./cskf.json` 不存在 | 跳过文件层，继续按环境变量与编译宏合并 | 不影响 | `config.loaded` |
| JSON 空文件、超 1 MiB、BOM、非 UTF-8、语法错误、重复键、顶层非对象、尾随内容、`dll_path`/`log_level` 类型非字符串 | 配置层拒绝；显式配置不存在归 1，其余归 3 | 3 | `E_JSON` |
| `CSKF_LOG_LEVEL` 非法、JSON `log_level` 非法 | 合并校验拒绝 | 3 | `E_VERIFY` |
| 文件超 64 MiB 或读 I/O 错误；`VirtualAlloc`/`VirtualProtect` 非权限错误；`DllMain` 返回 `FALSE`；意外异常 | 读失败直接返回；其余由 `ImageGuard` 清理后返回 | 2 | `E_INTERNAL`（`dllmain.fail` 带 `E_VERIFY` 描述） |
| PE 非 AMD64 PE32+、MZ/PE 头或对齐/大小/节表/目录越界、不支持的 `IMAGE_REL_BASED_*` 类型、导入 DLL 或函数解析失败、`.pdata` 表大小非法或 `RtlAddFunctionTable` 失败、`AddressOfEntryPoint` 越界 | 不调用 `DllMain`；`ImageGuard` 注销已注册 `.pdata`、卸载已加载依赖并释放映像 | 3 | `E_VERIFY`（`pe.verified`/`reloc.done`/`import.loaded`/`pdata.added`/`dllmain.attach`） |
| 落在首选 `ImageBase` 导致 `delta == 0` | 跳过重定位目录，其余步骤不变 | 0 | `reloc.done` 记 `0 entries` |
| DLL 无 `.pdata` 或 `ntdll!RtlAddFunctionTable` 解析失败 | 记 `pdata.warn` 并继续；此时 `DllMain` 内 SEH/C++ 异常展开不保证 | 0 | `WARN` |
| `VirtualProtect` 头区域到 `PAGE_READONLY` 失败 | 记 `protect.done` WARN 并继续，节保护已生效 | 0 | `WARN` |
| `--selftest` | 只做配置合并、文件读取与 PE 校验，不分配内存、不加载依赖、不调用 `DllMain` | 0/1/2/3/4 | `selftest.ok` 或对应失败短码 |
| 日志级别过滤 | 低于 `<LOG_LEVEL>` 的日志不输出；`--log-level ERROR` 时成功路径 `stderr` 无输出但退出码仍为 0 | — | — |

## 对应检测观测

以下观测点按 Microsoft 官方文档与库内检测资料整理；本卡只做静态撰写与核对，未在真实 Sysmon、ETW、内存扫描器或 EDR 上采集事件，字段命中条件、阈值与规则编号需在隔离靶场按 D15/D16 核对后回填。库内衔接文档：[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[进程注入家族：机制与源码拆解](../../../内存与执行环境/进程注入家族/机制与源码拆解.md)、[PE 格式与加载器：检测映射](../../../内存与执行环境/PE格式与加载器/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[AtomicRedTeam T1620：Reflective Code Loading](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1620/T1620.md)、[Sigma 规则 README](../../../Sigma规则/README.md)。

- **Sysmon 事件 ID 7（ImageLoad）缺失（核心判据）**：`Microsoft-Windows-Sysmon/Operational` 中事件 7 含 `Image`、`ImageLoaded`、`Hashes`、`Signed`、`SignatureStatus`、`ProcessGuid`/`ProcessId` 等字段（默认是否启用取决于配置文件，用 `sysmon64 -s` 核对）。反射加载的 `<DLL_PATH>` 不经过 `LdrLoadDll`，不触发内核映像加载通知，因此事件 7 中**不出现该 DLL 的 `ImageLoaded` 记录**，也没有可核对的 `Hashes`/`Signed`。但是导入表解析调用的 `LoadLibraryW` 会让每个依赖 DLL 产生正常事件 7，表现是「同一时间窗内出现依赖 DLL 加载，却没有宿主加载的主体 DLL 记录」。若线程入口落在无对应事件 7 的地址区间，可结合 Sysmon 8（`StartAddress`/`StartModule`；本进程内执行时未必产生事件 8）与 ETW Thread 事件判读。
- **无文件来源的 `MEM_PRIVATE`/`MEM_IMAGE` 可执行页**：`VirtualQueryEx` 可观察到一块按 `SizeOfImage` 大小对齐、`Type == MEM_PRIVATE`、`Protect` 由 `PAGE_READWRITE` 变为逐节 `PAGE_EXECUTE_READ`/`PAGE_EXECUTE_READWRITE` 的区域，区域内有完整 `MZ`、`PE\0\0`、节表与节内容，却无 PEB `Ldr` 记录、无 `LoadLibraryW` 路径、无磁盘文件来源。变体（sRDI 的 `SRDI_CLEARHEADER`、Section 映射或 Process Ghosting/Hollowing 家族）可产生 `MEM_IMAGE` 但无名、不关联文件路径或头部被清除的可执行区域；因此「`MEM_IMAGE` + 无文件路径 + 无 PEB 记录」与「`MEM_PRIVATE` + PE 结构 + 可执行」应一起检查，不以单一 `Type` 下结论。库内 [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md) 的「反射加载（ReflectiveDLLInjection）」行与 [PE 格式与加载器：检测映射](../../../内存与执行环境/PE格式与加载器/检测映射.md) 的 P2/P5 判据给出同样方向；Volatility 的 `vadinfo`、`ldrmodules`、`malfind` 可离线比对 `Protection`、`PrivateMemory`、`File` 与 PEB 三链表差异。
- **内存扫描与导入/重定位副作用特征**：扫描私有可执行区中的 PE 头、节表、`IMAGE_IMPORT_DESCRIPTOR` 与已填充的 IAT（IAT 目标地址落在 Sysmon 7 已登记模块区间内，可反推出导入依赖）；`IMAGE_DIRECTORY_ENTRY_BASERELOC` 存在说明映像曾按非首选基址修正。调用栈回溯可见 `DllMain` 的调用者位于私有内存而非 `ntdll!Ldrp*`，这是区分系统加载与手工映射的高价值线索。
- **`RtlAddFunctionTable` 与 ETW-TI 遥测**：`Microsoft-Windows-Threat-Intelligence` 在受保护会话下可观察 `NtAllocateVirtualMemory`、`NtProtectVirtualMemory`、`NtWriteVirtualMemory`、`NtFlushInstructionCache` 及 `RtlAddFunctionTable` 的调用序列与调用栈；Sysmon 标准事件没有单独的「注册异常表」事件。`RtlAddFunctionTable` 在正常进程中调用频次低，但 JIT、.NET、部分加壳/反作弊软件也会调用，需按调用栈是否落在私有内存过滤。ETW-TI 为受保护提供程序，普通 ETW 会话默认收不到，不能当作默认可见。
- **Sysmon 事件 ID 1/4688、8、10、11 的辅助边界**：本进程模式只有加载器自身进程创建（事件 1/Security 4688，`CommandLine` 含 `--dll`、`--lab-ack`）与依赖加载（事件 7）；不产生事件 8（CreateRemoteThread）、10（ProcessAccess）或 11（FileCreate，除非读取触发文件审计）。远程线程注入变体会额外产生事件 10（`SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`）、事件 8（`StartAddress` 落在 `MEM_PRIVATE` 区域、`StartModule`/`StartFunction` 常为空）与事件 11（写入 RAW DLL 或 sRDI shellcode 时）。本卡未实测具体掩码与命中率，**写卡时回填**。
- **ATT&CK 与 EDR 反射加载检测**：`T1620`（Reflective Code Loading，本进程手工映射 PE 与 sRDI 均归此类）与 `T1055`（Process Injection，远程线程注入变体）、`T1055.001`（Dynamic-link Library Injection，仅指依赖加载段或对照的 `CreateRemoteThread(LoadLibraryW)` 变体），见库内 [T1620 原文](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1620/T1620.md) 与 [T1055 子技术对照](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)。EDR 反射加载检测通常组合「私有可执行内存中的 PE 头/节表」「无 `ImageLoad` 的 `DllMain` 调用栈」「`VirtualAlloc` → `VirtualProtect` → `RtlAddFunctionTable` 序列」；具体厂商规则名、告警字段、误报白名单与命中率**写卡时回填**；对应库内 Sigma 规则 ID 与检测映射条目编号**写卡时回填**。

## 清理与回滚

- 正常路径与可恢复失败路径由 `ImageGuard` 统一处理：注销 `.pdata`（`RtlDeleteFunctionTable`）→ 仅当 `DllMain(DLL_PROCESS_ATTACH)` 返回 `TRUE` 时调用 `DllMain(DLL_PROCESS_DETACH)` → 逆序 `FreeLibrary` 已加载依赖 → `VirtualFree(base, 0, MEM_RELEASE)`。测试 DLL 应在 `DLL_PROCESS_DETACH` 中释放自己分配的资源；`DllMain` 返回 `FALSE` 时不调 `DETACH`（与 Windows 加载器一致），仅释放映像与依赖。
- 若 `DllMain` 或 DLL 内代码创建线程、注册表项、文件且未自行回滚，程序无法代其恢复；结束自建测试进程或恢复虚拟机快照回收地址空间，再按测试 DLL 自身约定的清理步骤删除产物。不对系统进程执行 `FreeLibrary` 或内存释放。
- 删除测试产物：删除自备无害 DLL、`cskf.json`、编译产生的 `ReflectiveDllLoad.exe`/`.obj` 与重定向的日志副本；确认仓库中只保留本卡 Markdown，没有二进制、日志与临时脚本。
- 清理环境变量与配置：`CSKF_DLL_PATH`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG` 只在测试 shell 中临时设置，用 `Remove-Item Env:CSKF_*`（PowerShell）或 `unset CSKF_DLL_PATH CSKF_LOG_LEVEL CSKF_CONFIG`（Bash）清除，并在新开 shell 中核对不存在。
- 复验：若为采集事件临时调整 Sysmon 配置或开启 WER LocalDumps，用备份配置重新加载（`sysmon -c <备份配置>`）或恢复虚拟机快照；核对测试进程已退出、临时文件不存在、环境变量为空、Sysmon 配置与测试前一致，并用 `VirtualQueryEx` 确认原私有可执行区已随进程退出消失（同进程内可由 `cleanup.done` 日志与 `VirtualFree` 返回证实）。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、构建/校验与收尾四节。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-28 清单行、使用说明与完成标准。
- [免杀与终端规避代码卡 README](../README.md)：`注入/` 子目录用途与 R-C2X-28 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [免杀与终端规避 README](../../README.md)、[检测响应 README](../../../README.md)：主题目录与相邻入口。
- [ReflectiveDLLInjection：反射加载器的逐段拆解](../../../内存与执行环境/进程注入家族/拆解注释/ReflectiveDLLInjection-反射加载器.md)、[sRDI：反射加载的 Shellcode 化——拆解注释](../../../内存与执行环境/进程注入家族/拆解注释/sRDI-反射加载Shellcode转换.md)：反射加载器与 sRDI 转换步骤、标志位、`.pdata` 注册与易错点。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[进程注入家族：机制与源码拆解](../../../内存与执行环境/进程注入家族/机制与源码拆解.md)、[PE 格式与加载器：检测映射](../../../内存与执行环境/PE格式与加载器/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)：Sysmon 7 缺失、`MEM_PRIVATE`/`MEM_IMAGE` 可执行页与离线内存证据等级。
- [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[T1055 进程注入子技术对照与关键命令注释](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[AtomicRedTeam T1620：Reflective Code Loading](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1620/T1620.md)、[Sigma 规则 README](../../../Sigma规则/README.md)：事件字段、ATT&CK 编号与规则方向。

### 官方文档、上游项目与标准（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可／说明 |
| --- | --- | --- | --- | --- |
| PE Format；PE Header；Section Table | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | 在线文档，2026-12-22 取得 | 结构字段、目录下标、重定位类型与节语义核对 |
| VirtualAlloc / VirtualProtect / FlushInstructionCache | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> | 在线文档，2026-12-22 取得 | 整块连续分配、按页保护与指令缓存刷新约定 |
| LoadLibraryW / GetProcAddress / FreeLibrary | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryw> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getprocaddress> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-freelibrary> | 在线文档，2026-12-22 取得 | 按名与 `MAKEINTRESOURCEA` 序号解析、依赖引用计数 |
| RtlAddFunctionTable / RtlDeleteFunctionTable | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtladdfunctiontable> ；<https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtldeletefunctiontable> | 在线文档，2026-12-22 取得 | x64 动态函数表注册与注销；本卡从 `ntdll.dll` 动态取址 |
| Sysmon Events；Sysmon 下载页 | Microsoft | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> ；<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 在线文档，2026-12-22 取得 | 事件 7/8/10/11 覆盖范围；完整字段用 `sysmon64 -s` 核对 |
| MITRE ATT&CK：T1620 Reflective Code Loading；T1055 / T1055.001 | MITRE | <https://attack.mitre.org/techniques/T1620/> ；<https://attack.mitre.org/techniques/T1055/> ；<https://attack.mitre.org/techniques/T1055/001/> | 在线文档，2026-12-22 取得 | 反射代码加载与进程注入分类；仅用于检测映射 |
| ReflectiveDLLInjection | Stephen Fewer / Harmony Security | <https://github.com/stephenfewer/ReflectiveDLLInjection> | 提交 `178ba2a6a9feee0a9d9757dcaa65168ced588c12` | BSD 风格；库内原文见 [上游原文/ReflectiveDLLInjection](../../../内存与执行环境/进程注入家族/上游原文/ReflectiveDLLInjection/dll/src/ReflectiveLoader.c) |
| sRDI（Shellcode Reflective DLL Injection） | monoxgas | <https://github.com/monoxgas/sRDI> | 提交 `9fdd5c44383039519accd1e6bac4acd5a046a92c` | 组合许可（含 PIC_BindShell/Matthew Graeber 声明）；库内原文见 [上游原文/sRDI/ShellcodeRDI.c](../../../内存与执行环境/进程注入家族/上游原文/sRDI/ShellcodeRDI/ShellcodeRDI.c) |
| 反射式 DLL 加载（反射加载器骨架）（R-C2X-28） | 本项目（项目补写） | 本卡文件 | 文档核对稿，2026-12-22 取得 | 原创 C++17 单文件实现、配置与日志适配、检测观测映射；许可：MIT（项目补写） |

未在官方文档或库内材料中取得稳定结论的事项：本卡在启用 ACG/CFG/CET/HVCI 与第三方 EDR 时的具体拦截点、返回码和异常形态；Sysmon 7 缺失、`MEM_PRIVATE`/`MEM_IMAGE` 可执行页、`RtlAddFunctionTable` 调用与 ETW-TI 事件的精确命中率及误报基线；具体 EDR 反射加载规则名与字段；库内 Sigma 规则 ID 与检测映射条目编号。以上均**写卡时回填**。

### 许可

本文与所附源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、PE/Win32 结构字段、Sysmon 事件编号、MITRE ATT&CK 编号、上游仓库名称与 URL 归各自发布方所有，仅作出处标注与事实核对；上游源码的完整内容与分发条款以对应仓库许可文件为准。本文不包含真实 C2 地址、令牌、凭据、密钥与真实恶意 DLL，示例 DLL 为自备无害测试文件。

取得日期：2026-12-22。
