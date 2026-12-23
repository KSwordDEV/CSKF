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

## 代码单元

源码按职责分为 17 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `ReflectiveDllLoad.cpp`。

### 1. 文件头、编译期常量、日志级别与宽窄字符转换

本段给出 `ReflectiveDllLoad.cpp` 的 Windows SDK 依赖、三组编译期占位符默认宏与大小/页大小上限常量，并实现日志级别映射和 UTF-8/UTF-16 双向转换。输入为级别名或宽/窄字符串，输出为比较值、级别名或转换后的字符串；转换失败一律返回空串或 -1，由配置合并阶段按 `E_ARG`/`E_VERIFY` 拒绝，日志仅用于 `stderr` 文本。

```cpp
// ReflectiveDllLoad.cpp 第 1/17 段：文件头、编译期常量、日志级别与宽窄字符转换
// 反射式 DLL 加载器骨架（R-C2X-28）：当前进程内把自备无害 x64 DLL 的 RAW 字节手工映射，
// 依次做 PE 校验、VirtualAlloc 连续分配、头与逐节复制/BSS 清零、重定位、导入（名称/序号）、
// 节保护、.pdata 异常表注册与 DllMain 调用。输入 <DLL_PATH>（≤64 MiB），输出 stderr JSON Lines。
// 依赖 Windows SDK 10.0.22621 与 kernel32.lib；RtlAddFunctionTable/Delete 从 ntdll.dll 动态取址。
// 边界：仅隔离靶场；执行前须 --lab-ack；不提供远程注入与恶意 DLL。
// 头文件分两组：windows.h/winnt.h 提供 Win32 API、PE 结构与 NT 相关定义；标准库分别提供定宽整数、格式化与 stderr 输出、字符转换、内存比较、字符串与容器/算法。
#include <windows.h>
#include <winnt.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <algorithm>
// 编译期默认宏对应 D02 占位符 <DLL_PATH>、<LOG_LEVEL>、<CONFIG_FILE>（四层注入最底层）；可在 cl 命令行用 /DCSKF_*_DEFAULT=... 覆盖，靶场测试应显式提供自备 DLL 路径。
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
// MAX_DLL_BYTES=64 MiB 对齐 D02 <PAYLOAD_PE> 上限；MAX_CONFIG_BYTES=1 MiB 对齐 <CONFIG_FILE> 上限；read_utf8_file 超过 cap 时返回 ERROR_FILE_TOO_LARGE。
static const size_t MAX_DLL_BYTES = 64ull * 1024 * 1024, MAX_CONFIG_BYTES = 1024 * 1024;
// MAX_SECTIONS 限制 validate_pe 遍历的节表项数；MAX_PATH_CHARS=260 对应 D02 path 长度上限。
static const size_t MAX_SECTIONS = 96, MAX_PATH_CHARS = 260; // PE 节数上限；D02 path 长度上限
// PAGE_SIZE_ASSUMED 在 GetSystemInfo 失败或 dwPageSize 为 0 时兜底为 4 KiB。
static const DWORD PAGE_SIZE_ASSUMED = 0x1000;               // x64 Windows 最小页大小
// 1. 日志与字符串工具（D02 第 4 节：UTF-8 无 BOM JSON Lines 写 stderr）
// g_log_level：全局日志过滤阈值，0=DEBUG、1=INFO、2=WARN、3=ERROR；resolve_config 成功解析 <LOG_LEVEL> 后覆盖，低于阈值的事件在 log_line 入口直接丢弃。
static int g_log_level = 1; // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
// level_value：把级别名映射为 0..3 的比较值。输入 s 为配置值或日志调用常量；返回 0..3，未知字符串返回 -1，resolve_config 据此判定 <LOG_LEVEL> 非法（命令行归 1，其余层归 3）。
static int level_value(const std::string& s) {
    // DEBUG=0（全部输出）、INFO=1（默认阈值）
    if (s == "DEBUG") return 0; if (s == "INFO") return 1;
    // WARN=2、ERROR=3；均不匹配返回 -1 供调用方拒绝非法级别。
    if (s == "WARN") return 2; if (s == "ERROR") return 3; return -1;
}
// level_name：把已校验的数值级别 0..3 转回名称供 config.loaded 日志使用；输入 v，返回级别名字符串，未知值兜底为 "INFO"，无失败分支。
static const char* level_name(int v) { return v == 0 ? "DEBUG" : v == 2 ? "WARN" : v == 3 ? "ERROR" : "INFO"; }
// utf8_from_wide：把 UTF-16 宽字符串编码为 UTF-8，供宽字符路径与导入 DLL 名写入 stderr 日志。输入 w，返回 UTF-8 字符串；空串或 WideCharToMultiByte 失败返回空串，仅影响日志文本。
static std::string utf8_from_wide(const std::wstring& w) {
    if (w.empty()) return std::string();
    // 首次以 nullptr 缓冲探测所需字节数（含结尾 NUL）；WC_ERR_INVALID_CHARS 拒绝非法 UTF-16 代理序列。
    int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), -1, nullptr, 0, nullptr, nullptr);
    // 探测失败（n<=0）直接返回空串，避免后续缓冲构造。
    if (n <= 0) return std::string();
    // 按 n-1 分配有效字符长度并初始化，为第二次调用准备含 NUL 的空间。
    std::string s(static_cast<size_t>(n - 1), '\0');
    // 实际转换写入 s；长度与字符合法性已由首次探测确认，故不再检查本次返回值。
    WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, w.c_str(), -1, &s[0], n, nullptr, nullptr);
    return s;
}
// wide_from_utf8：把 UTF-8 字符串解码为 UTF-16，供 JSON 字段与编译期默认宏转成 Win32 宽字符路径。输入 s，返回宽字符串；空串或 MultiByteToWideChar 失败返回空串，调用方随后按路径非法处理。
static std::wstring wide_from_utf8(const std::string& s) {
    if (s.empty()) return std::wstring();
    // 以 MB_ERR_INVALID_CHARS 探测所需 wchar_t 数（含 NUL），非法 UTF-8 序列返回 0。
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    // 探测失败返回空宽串，使后续路径/配置校验能够发现转换失败。
    if (n <= 0) return std::wstring();
    // 按 n-1 分配宽字符缓冲并清零；n 含结尾 NUL，故有效字符数为 n-1。
    std::wstring w(static_cast<size_t>(n - 1), L'\0');
    // 第二次调用完成解码；长度与合法性已由首次探测保证。
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, &w[0], n);
    return w;
}
// json_escape：把任意字节串转义为 JSON 字符串内容（不含外层引号），保证单行 JSON Lines。输入 s，返回转义结果；引号、反斜杠与 <0x20 控制字符按 \u00XX 转义，其余含 UTF-8 多字节原样保留，无失败分支。
static std::string json_escape(const std::string& s) { // 控制字符写 \u00XX，保证单行 JSON Lines
    static const char hex[] = "0123456789abcdef";
    // 预留 16 字节额外空间，减少逐字节追加时的重分配。
    std::string out; out.reserve(s.size() + 16);
    // 按无符号字节遍历，避免高位字节被当作负 char 参与比较。
    for (unsigned char c : s) {
        // 双引号转义为 \" ，防止破坏 JSON 字符串边界。
        if (c == '"')  { out += "\\\""; continue; }
        // 反斜杠转义为 \\ ，防止后续字符被误读为转义序列。
        if (c == '\\') { out += "\\\\"; continue; }
        // C0 控制字符统一写成 \u00XX（含制表/换行/回车），保证一行一条 JSON。
        if (c < 0x20) { out += "\\u00"; out += hex[(c >> 4) & 0xF]; out += hex[c & 0xF]; continue; }
        // 可打印 ASCII 与 UTF-8 多字节序列原样追加。
        out += static_cast<char>(c);
    }
    // 返回不含外层引号的转义文本。
    return out;
}
```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，可用 `/DCSKF_*_DEFAULT=...` 覆盖三个默认宏，正式测试应由命令行、环境变量或 JSON 显式提供自备 DLL 路径。
检测/噪声：无独立行为，随主流程（配置合并与日志输出）触发；本段只有编译期声明与纯内存转换，不产生文件、进程或网络事件。

### 2. JSON Lines 输出、失败日志与 Win32 错误分类

本段实现 D02 第 4 节的 `stderr` JSON Lines 输出：`log_line` 固定输出 `ts`/`level`/`component`/`event`/`session_id`/`task_id`/`rc`/`msg`，可选追加 `err`/`bytes`/`duration_ms`；`log_fail` 组装短码与 Win32 错误，`is_perm_err` 系列把访问被拒归 4（`E_PERM`），其余归 2（`E_INTERNAL`）。输入为事件名、级别、退出码与消息，输出为一行 JSON；`stderr` 写失败不改变程序退出码。

```cpp
// ReflectiveDllLoad.cpp 第 2/17 段：JSON Lines 输出、失败日志与 Win32 错误分类
// ---------- 日志输出（D02 第 4 节：固定字段全出，可选字段不适用时省略，不写 null） ----------
// 固定字段全出；可选字段不适用时省略，不写 null（D02 第 4.1 节）
// log_line：向 stderr 输出一行 D02 JSON Lines。输入 level/event/rc/msg 及可选 err/bytes/duration_ms；无返回值。级别低于 g_log_level 或级别名非法时直接丢弃，stderr 写失败不改变程序退出码。
static void log_line(const char* level, const char* event, int rc, const std::string& msg,
                     const char* err = nullptr, long long bytes = -1, long long duration_ms = -1) {
    // level 为空时按 INFO 处理；非法级别字符串回退为 1(INFO)，避免漏记关键事件。
    int lv = level_value(level ? level : "INFO"); if (lv < 0) lv = 1;
    // 级别过滤：低于全局阈值的事件不输出。
    if (lv < g_log_level) return;
    // GetSystemTime 取 UTC 系统时间（毫秒精度），不使用本地时区。
    SYSTEMTIME st = {}; GetSystemTime(&st); // UTC，毫秒精度
    // 定长时间戳缓冲，配合 %04u-%02u...Z 格式足够容纳 RFC 3339 UTC 毫秒串。
    char ts[32] = {};
    // 格式化为 YYYY-MM-DDTHH:MM:SS.mmmZ；各时间分量直接取自 SYSTEMTIME（无需 +1900/+1）。
    std::snprintf(ts, sizeof(ts), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    // 按固定字段顺序拼装 ts、level、component=refl-load、event、空 session_id/task_id、rc、msg。
    std::string line = "{\"ts\":\"" + std::string(ts) + "\",\"level\":\"" + level +
                       "\",\"component\":\"refl-load\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
                       // msg 截断到 256 字节并做 JSON 转义，保证单行且不写载荷字节。
                       ",\"msg\":\"" + json_escape(msg.substr(0, 256)) + "\"";
    // 可选 err：非空才追加并转义。
    if (err) line += ",\"err\":\"" + json_escape(err) + "\"";
    // 可选 bytes：非负才追加，-1 表示本事件不带字节数。
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    // 可选 duration_ms：非负才追加，-1 表示本事件不带耗时。
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    // 补右花括号与换行后一次写入 stderr；写失败不影响主流程。
    std::fwrite((line + "}\n").c_str(), 1, line.size() + 2, stderr);
    // 立即刷新，便于重定向时实时落盘与事件对齐。
    std::fflush(stderr);
}
// log_fail：ERROR 级别失败日志的统一入口。输入 rc、短码 short_code、事件名、消息与可选 Win32 错误码；无返回值，仅把 err 组装为「短码: Win32=<十进制>」并转交 log_line。
static void log_fail(int rc, const char* short_code, const char* event,
                     const std::string& msg, DWORD win32 = 0) {
    // 以 D02 短码作为 err 字段起始。
    std::string err = short_code;
    // 有 Win32 错误码时追加十进制原值供排查（不调用 FormatMessage，避免本地化差异）。
    if (win32) err += ": Win32=" + std::to_string(win32);
    // 固定以 ERROR 级别输出；bytes/duration_ms 不填。
    log_line("ERROR", event, rc, msg, err.c_str());
}
// D02 第 5.1 节：文件/内存访问被拒归 4（E_PERM），其余运行时失败归 2（E_INTERNAL）
// is_perm_err：判断 Win32 错误码是否属于权限拒绝（ERROR_ACCESS_DENIED 或 ERROR_PRIVILEGE_NOT_HELD）。输入 e，返回布尔值，供下面两个分类函数共用。
static bool is_perm_err(DWORD e) { return e == ERROR_ACCESS_DENIED || e == ERROR_PRIVILEGE_NOT_HELD; }
// rc_from_win32：把 Win32 错误码映射为退出码 4（权限类）或 2（其他内部失败）。
static int rc_from_win32(DWORD e) { return is_perm_err(e) ? 4 : 2; }
// short_from_win32：把 Win32 错误码映射为 D02 短码 "E_PERM" 或 "E_INTERNAL"。
static const char* short_from_win32(DWORD e) { return is_perm_err(e) ? "E_PERM" : "E_INTERNAL"; }
```
条件：见卡头前提；本段另需 `stderr` 可写（留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除）。
检测/噪声：日志为本程序自产记录，不是系统遥测；不含 DLL 内容与凭据，但可能含本机测试路径与临时基址，属于本机操作留痕。

### 3. 配置结构、UTF-8 校验与码点编码

本段定义只保存 `dll_path`/`log_level` 与未知键计数的 `JsonCfg`，实现 `valid_utf8` 严格校验配置文本（拒绝过长编码、超范围码点与代理项）及 `append_utf8` 把 `\uXXXX` 解码码点重新编码回 UTF-8。输入为 JSON 文本或码点，返回布尔合法性或原地追加字符串；任一非法序列由 `parse_config` 归 `E_JSON`（退出 3）。

```cpp
// ReflectiveDllLoad.cpp 第 3/17 段：配置结构、UTF-8 校验与码点编码
// 2. 最小严格 JSON 解析（只取 dll_path/log_level；拒绝 BOM、非 UTF-8、超 1 MiB、重复键、尾随内容）
// JsonCfg：JSON 配置解析结果。dll_path/log_level 保存字符串字段值，has_dll/has_level 标记字段是否出现，unknown 累计未知键数量（只输出计数，不打印字段名与值）。
struct JsonCfg { std::string dll_path, log_level; bool has_dll = false, has_level = false; int unknown = 0; };
// valid_utf8：完整校验字节串是否为合法 UTF-8。输入 s，返回 true 表示全部码点合法；非法首字节、截断序列、非法续字节、过长编码、超 U+10FFFF 或 UTF-16 代理区码点均返回 false（归 E_JSON）。
static bool valid_utf8(const std::string& s) {
    size_t i = 0;
    // 逐码点扫描；i 指向当前码点首字节。
    while (i < s.size()) {
        // 按无符号字节读取首字节，避免高位字节为负导致位运算异常。
        unsigned char c = static_cast<unsigned char>(s[i]);
        // ASCII 单字节直接合法，前移一位。
        if (c < 0x80) { ++i; continue; }
        // need 表示续字节个数，cp 累积码点值。
        size_t need = 0; uint32_t cp = 0;
        // 110xxxxx：2 字节序列，首字节低 5 位并入码点。
        if ((c & 0xE0) == 0xC0) { need = 1; cp = c & 0x1F; }
        // 1110xxxx：3 字节序列，首字节低 4 位并入码点。
        else if ((c & 0xF0) == 0xE0) { need = 2; cp = c & 0x0F; }
        // 11110xxx：4 字节序列，首字节低 3 位并入码点。
        else if ((c & 0xF8) == 0xF0) { need = 3; cp = c & 0x07; }
        // 其余前缀（孤立续字节 10xxxxxx、0xF8+）非法。
        else return false;
        // 剩余字节不足 need 个续字节：截断序列非法。
        if (i + need >= s.size()) return false;
        // 逐个校验续字节并拼入低 6 位。
        for (size_t k = 1; k <= need; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            // 续字节必须形如 10xxxxxx，否则非法。
            if ((d & 0xC0) != 0x80) return false;
            // 低 6 位并入码点。
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码（overlong）、超过 U+10FFFF 与 UTF-16 代理区 D800..DFFF。
        if ((need == 1 && cp < 0x80) || (need == 2 && cp < 0x800) ||
            (need == 3 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        // 前移「1 个首字节 + need 个续字节」，继续下一码点。
        i += need + 1;
    }
    // 全部字节通过校验。
    return true;
}
// append_utf8：把单个 Unicode 码点按 UTF-8 编码追加到 o（由 parse_str 的 \uXXXX 解码调用）。输入引用 o 与码点 cp（调用方已排除代理区与超范围值），无返回值与失败分支。
static void append_utf8(std::string& o, uint32_t cp) { // 码点编码为 UTF-8
    // 1 字节：0x00..0x7F 原样写入。
    if (cp <= 0x7F) o.push_back(static_cast<char>(cp));
    // 2 字节：0xC0 起始位 + 5 位数据；后续补 0x80 续字节。
    else if (cp <= 0x7FF) { o.push_back(static_cast<char>(0xC0 | (cp >> 6)));
        o.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
    // 3 字节：0xE0 起始位 + 两个续字节分摊余下 12 位。
    else if (cp <= 0xFFFF) { o.push_back(static_cast<char>(0xE0 | (cp >> 12)));
        o.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
        o.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
    // 4 字节：0xF0 起始位 + 三个续字节（补充平面 U+10000..U+10FFFF）。
    else { o.push_back(static_cast<char>(0xF0 | (cp >> 18)));
        o.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
        o.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
        o.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
}
```
条件：见卡头前提；本段为纯内存计算，输入文本需已由调用方限制在 1 MiB 内。
检测/噪声：无独立行为，随主流程（配置合并）触发；不产生文件或进程事件。

### 4. JSON 词法辅助与字符串解析

本段提供 `skip_ws`、`hex4` 与 `parse_str`，完成 JSON 空白跳过、4 位十六进制码元读取和字符串解码（含 `\uXXXX` 与常见转义）。输入为当前解析指针与结束边界，输出为游标前移与解码文本；未闭合引号、裸控制字符、非法转义或代理码元均返回 `false`，由 `parse_config` 归 `E_JSON`。

```cpp
// ReflectiveDllLoad.cpp 第 4/17 段：JSON 词法辅助与字符串解析
// skip_ws：跳过 JSON 允许的四种空白（空格、制表、回车、换行）。输入为游标 p 与结束指针 e，原地前移 p；无返回值，不修改其他字符。
static void skip_ws(const char*& p, const char* e) {
    while (p < e && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')) ++p;
}
// hex4：从 p 读取 4 位十六进制数字（大小写均可）写入 v 并前移 p。返回 true 表示读满 4 位；剩余不足 4 位或遇非法字符返回 false，调用方随后按 JSON 语法错误终止。
static bool hex4(const char*& p, const char* e, uint32_t& v) {
    // 剩余字节不足 4 位，无法构成 \uXXXX 码元。
    if (e - p < 4) return false;
    v = 0;
    // 逐位处理 4 个十六进制字符；每次先左移 4 位再并入低 4 位。
    for (int i = 0; i < 4; ++i) {
        // 取当前字符并前移游标，先为高位腾出 4 位。
        char c = *p++; v <<= 4;
        // 数字 0-9 转为 0..9。
        if (c >= '0' && c <= '9') v |= static_cast<uint32_t>(c - '0');
        // 小写 a-f 转为 10..15。
        else if (c >= 'a' && c <= 'f') v |= static_cast<uint32_t>(c - 'a' + 10);
        // 大写 A-F 转为 10..15。
        else if (c >= 'A' && c <= 'F') v |= static_cast<uint32_t>(c - 'A' + 10);
        // 非十六进制字符直接失败（游标可能已部分前移，调用方终止解析）。
        else return false;
    }
    // 4 位全部合法。
    return true;
}
// parse_str：解析一个 JSON 字符串并解码转义序列。输入游标 p、结束指针 e 与输出 o；返回 true 表示遇到闭合引号，未闭合、裸控制字符、非法转义或 '\u' 高代理码元（>=0xD800）返回 false。
static bool parse_str(const char*& p, const char* e, std::string& o) { // 字符串解析与转义
    // 清空输出并要求起始字符为双引号。
    o.clear(); if (p >= e || *p != '"') return false;
    // 从起始引号之后逐字节扫描至结束或文本耗尽。
    while (++p < e) {
        // 取当前字节并前移游标。
        unsigned char c = static_cast<unsigned char>(*p++);
        // 未转义双引号结束字符串。
        if (c == '"') return true;
        // 裸控制字符（<0x20，含换行/制表）在 JSON 字符串中非法。
        if (c < 0x20) return false; // 裸控制字符非法
        // 普通字节（含 UTF-8 多字节序列）原样写入输出。
        if (c != '\\') { o.push_back(static_cast<char>(c)); continue; }
        // 反斜杠后必须还有转义类型字符。
        if (p >= e) return false;
        // 读取转义类型字符。
        char esc = *p++;
        // \uXXXX：读 4 位十六进制码点，拒绝 D800..DFFF 代理项（本解析器不支持代理对），再编码为 UTF-8。
        if (esc == 'u') { uint32_t cp = 0; if (!hex4(p, e, cp) || cp >= 0xD800) return false; append_utf8(o, cp); }
        // 简单转义对照表：sw 为转义字符集合，dv 为对应控制字符（索引一一对应）。
        else { const char* sw = "\"\\/bfnrt", *dv = "\"\\/\b\f\n\r\t";
            // 在 sw 中查找当前转义字符；esc 为 0 时直接视为非法。
            const char* hit = esc ? std::strchr(sw, esc) : nullptr;
            // 未命中返回 false；命中则按相同偏移取 dv 中的实际字符。
            if (!hit) return false; o.push_back(dv[hit - sw]); }
    }
    // 到文本末尾仍未遇到闭合引号。
    return false;
}
```
条件：见卡头前提；本段为纯内存解析，无额外系统前提。
检测/噪声：无独立行为，随主流程（配置合并）触发；不产生文件或进程事件。

### 5. 未知字段值跳过与数字词法校验

本段 `skip_val` 递归校验并跳过非本卡字段的合法 JSON 值（含嵌套对象/数组、字符串、字面量与数字），不打印其内容，深度上限 32。输入为游标、结束边界与当前深度，成功时前移游标并返回 `true`；深度超限、非法字面量或数字语法错误返回 `false`（`E_JSON`）。

```cpp
// ReflectiveDllLoad.cpp 第 5/17 段：未知字段值跳过与数字词法校验
// 未知字段的值按合法 JSON 跳过（深度 ≤32），不打印其内容
// skip_val：递归语法校验并跳过一个 JSON 值（字符串/对象/数组/字面量/数字），不保存内容。输入游标 p、结束指针 e 与当前深度 d；返回 true 表示值完整合法并前移游标，深度超过 32、括号未闭合、字面量或数字词法非法均返回 false（归 E_JSON）。
static bool skip_val(const char*& p, const char* e, int d) {
    // 深度上限 32，防止畸形嵌套 JSON 造成栈溢出。
    if (d > 32) return false;
    // 跳过值前空白并确保尚未到达文本末尾。
    skip_ws(p, e); if (p >= e) return false;
    // 字符串值直接交给 parse_str 校验与跳过。
    if (*p == '"') { std::string tmp; return parse_str(p, e, tmp); }
    // 识别对象/数组起始符并确定配对的结束符；其他字符进入字面量/数字分支。
    char open = *p, close = (*p == '{') ? '}' : (*p == '[' ? ']' : 0);
    // 容器值：先消费起始符与随后空白。
    if (close) {
        // 消费 '{' 或 '['，并跳过内部前导空白。
        ++p; skip_ws(p, e);
        // 空对象 {} 或空数组 [] 直接合法结束。
        if (p < e && *p == close) { ++p; return true; }
        // 非空容器：循环解析成员/元素直至匹配结束符。
        while (true) {
            // 对象成员先解析字符串键，再要求冒号分隔；数组元素无需键。
            if (open == '{') { std::string k; if (!parse_str(p, e, k)) return false;
                // 跳过冒号前空白、消费冒号。
                skip_ws(p, e); if (p >= e || *p != ':') return false; ++p; }
            // 递归校验成员值/元素，深度加 1。
            if (!skip_val(p, e, d + 1)) return false;
            // 值后跳空白并确保文本未耗尽。
            skip_ws(p, e); if (p >= e) return false;
            // 逗号表示还有后续成员/元素，继续循环。
            if (*p == ',') { ++p; continue; }
            // 匹配结束符则消费并返回成功。
            if (*p == close) { ++p; return true; }
            // 既非逗号也非结束符即语法非法。
            return false;
        }
    }
    // 依次尝试 true/false/null 三个字面量（长度分别为 4/5/4）。
    const char* lit = (e - p >= 4 && std::memcmp(p, "true", 4) == 0) ? p + 4 :
                      (e - p >= 5 && std::memcmp(p, "false", 5) == 0) ? p + 5 :
                      (e - p >= 4 && std::memcmp(p, "null", 4) == 0) ? p + 4 : nullptr;
    // 命中字面量则把游标前移到其后并返回成功。
    if (lit) { p = lit; return true; }
    // 数字语法：[-]?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?（仅词法校验，不转数值）。
    // 数字：[-]?[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?
    // 从 p 复制游标到 q，先消费可选负号。
    const char* q = p; if (q < e && *q == '-') ++q;
    // digits 统计当前段的整数位数。
    size_t digits = 0;
    // 扫描整数部分数字。
    while (q < e && *q >= '0' && *q <= '9') { ++q; ++digits; }
    // 无整数数字（如 "-" 或空）非法。
    if (digits == 0) return false;
    // 可选小数部分：小数点后必须至少一位数字。
    if (q < e && *q == '.') { ++q; digits = 0;
        // 扫描小数部分数字。
        while (q < e && *q >= '0' && *q <= '9') { ++q; ++digits; }
        // 小数点后无数字非法。
        if (digits == 0) return false; }
    // 可选指数部分：e/E 后可带正负号，随后必须至少一位数字。
    if (q < e && (*q == 'e' || *q == 'E')) { ++q;
        // 消费可选指数符号。
        if (q < e && (*q == '+' || *q == '-')) ++q;
        // 重置位数计数用于校验指数数字。
        digits = 0;
        // 扫描指数数字。
        while (q < e && *q >= '0' && *q <= '9') { ++q; ++digits; }
        // 指数部分无数字非法。
        if (digits == 0) return false; }
    // 词法全部通过：提交游标 q 并返回成功。
    p = q; return true;
}
```
条件：见卡头前提；本段为纯内存解析，无额外系统前提。
检测/噪声：无独立行为，随主流程（配置合并）触发；未知字段仅累计一次 `config.unknown` 计数告警，不打印字段值。

### 6. 最小严格 JSON 配置对象解析

本段 `parse_config` 在 `valid_utf8` 与 BOM 检查之后解析顶层对象，只提取必须为字符串的 `dll_path`/`log_level`，其余键交给 `skip_val` 计入 `unknown`。输入为配置文本与输出 `JsonCfg`，返回 `true` 表示配置合法；空文件、超 1 MiB、BOM、重复键、类型不符、顶层非对象或尾随内容均返回 `false`，由 `resolve_config` 归 `E_JSON`（退出 3）。

```cpp
// ReflectiveDllLoad.cpp 第 6/17 段：最小严格 JSON 配置对象解析
// parse_config：解析顶层 JSON 对象并只提取 dll_path/log_level（值必须为字符串）。输入配置文本与输出 JsonCfg，返回 true 表示合法；空文件、超 1 MiB、UTF-8 BOM、非 UTF-8、顶层非对象、重复键、字段类型不符、语法错误或尾随内容均返回 false（由 resolve_config 归 E_JSON/3）。
static bool parse_config(const std::string& text, JsonCfg& o) {
    // 拒绝空文本、超过 1 MiB 与非 UTF-8 字节序列。
    if (text.empty() || text.size() > MAX_CONFIG_BYTES || !valid_utf8(text)) return false;
    // 检查 UTF-8 BOM（EF BB BF），D02 要求配置无 BOM。
    if (text.size() >= 3 && (unsigned char)text[0] == 0xEF &&
        (unsigned char)text[1] == 0xBB && (unsigned char)text[2] == 0xBF) return false; // BOM
    // 建立游标 p 与结束指针 e。
    const char* p = text.c_str(); const char* e = p + text.size();
    // 顶层必须是对象；跳过前导空白后要求 '{'。
    skip_ws(p, e); if (p >= e || *p != '{') return false; // 顶层须为对象
    // 消费 '{' 并跳过空白。
    ++p; skip_ws(p, e);
    // 空对象 {} 合法，但要求右花括号后只有空白（无尾随内容）。
    if (p < e && *p == '}') { ++p; skip_ws(p, e); return p == e; }
    // 逐字段解析直至遇到 '}'。
    while (true) {
        // 临时保存当前键与字符串值。
        std::string key, val;
        // 键必须是合法 JSON 字符串。
        if (!parse_str(p, e, key)) return false;
        // 仅 dll_path 与 log_level 为本卡识别字段。
        bool known = (key == "dll_path" || key == "log_level");
        // 同一已知键重复出现按 D02 第 3.2 节直接拒绝。
        if (known && ((key == "dll_path" && o.has_dll) || (key == "log_level" && o.has_level)))
            return false; // 重复键直接拒绝（D02 第 3.2 节）
        // 未知键只累计计数，不打印键名与值。
        if (!known) ++o.unknown;
        // 键后必须有冒号分隔。
        skip_ws(p, e); if (p >= e || *p != ':') return false;
        // 消费冒号。
        ++p;
        // 已知字段：值必须是 JSON 字符串。
        if (known) {
            // 类型不符（数字/布尔/null/对象/数组）直接拒绝。
            if (!parse_str(p, e, val)) return false; // 字段类型必须为 string
            // 保存 dll_path 并标记已出现。
            if (key == "dll_path") { o.dll_path = val; o.has_dll = true; }
            // 保存 log_level 并标记已出现。
            else { o.log_level = val; o.has_level = true; }
        // 未知字段按合法 JSON 跳过，不保存其内容。
        } else if (!skip_val(p, e, 0)) return false;
        // 值后跳空白并确保文本未耗尽。
        skip_ws(p, e); if (p >= e) return false;
        // 逗号表示还有后续键，继续循环。
        if (*p == ',') { ++p; continue; }
        // 右花括号结束对象。
        if (*p == '}') { ++p; break; }
        // 其他字符均为语法错误。
        return false;
    }
    // 对象结束后只允许空白，防止尾随内容被忽略。
    skip_ws(p, e); return p == e; // 对象结束后不得有多余内容
}
```
条件：见卡头前提；本段另需输入已通过 `read_utf8_file` 的 1 MiB 上限与大小检查。
检测/噪声：无独立行为，随主流程（配置合并）触发；内存解析不产生文件或进程事件。

### 7. 命令行结构与选项解析

本段定义 `Cli`（命令行原始值及显式标记）与 `Opt`（合并后运行选项），`parse_cli` 逐项解析 `--dll`/`--config`/`--log-level`/`--lab-ack`/`--selftest`/`--help|-h`。输入为 wmain 宽字符参数与输出 `Cli`，返回 0 表示语法合法；未知选项、缺值或显式空值返回 1（`E_ARG`），并写入失败原因 `why`。

```cpp
// ReflectiveDllLoad.cpp 第 7/17 段：命令行结构与选项解析
// 3. 命令行、配置合并与安全护栏
// Cli：命令行原始选项与显式标记，用于四层合并的最高优先级层；dll/config/log_level 保存原始宽字符值，has_* 标记是否由命令行提供，lab_ack/selftest/help 为本卡自有开关。
struct Cli {
    std::wstring dll, config, log_level;
    bool has_dll = false, has_config = false, has_level = false;
    bool lab_ack = false, selftest = false, help = false;
};
// Opt：四层合并后的运行选项；dll 为规范化后的完整宽字符路径，log_level 为 0..3 数值（默认 INFO=1）。
struct Opt { std::wstring dll; int log_level = 1; };
// parse_cli：解析 wmain 的宽字符命令行参数并写入 Cli。输入 argc/argv 与输出 c、why；返回 0 表示语法合法，未知选项、缺值或显式空值返回 1（E_ARG），why 保存原因供 log_fail 输出。
static int parse_cli(int argc, wchar_t** argv, Cli& c, std::string& why) {
    // 跳过 argv[0] 逐个扫描选项。
    for (int i = 1; i < argc; ++i) {
        // 复制当前参数为宽字符串，便于比较与错误文本转换。
        std::wstring a = argv[i];
        // need lambda：读取当前选项的下一个参数到 dst 并置 flag；缺值时写 why 并返回 false。按引用捕获循环下标 i，成功时前移 i 跳过已消费的值。
        auto need = [&](std::wstring& dst, bool& flag, const char* name) -> bool {
            // 缺值：记录选项名并返回失败。
            if (i + 1 >= argc) { why = std::string(name) + " requires a value"; return false; }
            // 取下一个参数并前移下标，标记该选项已显式提供。
            dst = argv[++i]; flag = true; return true;
        };
        // --dll：显式指定自备无害 x64 DLL 路径（<DLL_PATH> 命令行层）。
        if (a == L"--dll") { if (!need(c.dll, c.has_dll, "--dll")) return 1; }
        // --config：显式指定 JSON 配置文件路径（<CONFIG_FILE> 命令行层，必须可读）。
        else if (a == L"--config") { if (!need(c.config, c.has_config, "--config")) return 1; }
        // --log-level：显式指定日志级别，字符串合法性留待 resolve_config 校验。
        else if (a == L"--log-level") { if (!need(c.log_level, c.has_level, "--log-level")) return 1; }
        // --lab-ack：显式确认隔离靶场授权；执行反射映射前强制要求（--selftest/--help 不需要）。
        else if (a == L"--lab-ack") c.lab_ack = true;
        // --selftest：仅做配置合并、文件读取与 PE 校验，不分配内存、不加载依赖、不调用 DllMain。
        else if (a == L"--selftest") c.selftest = true;
        // --help/-h：打印用法后退出 0。
        else if (a == L"--help" || a == L"-h") c.help = true;
        // 其他参数一律按未知选项拒绝，并把宽字符选项名转 UTF-8 写入 why。
        else { why = "unknown option: " + utf8_from_wide(a); return 1; }
    }
    // 已提供但为空串的命令行值直接拒绝，避免绕过后续默认宏回退。
    if ((c.has_dll && c.dll.empty()) || (c.has_config && c.config.empty()) ||
        (c.has_level && c.log_level.empty())) { why = "empty option value"; return 1; }
    // 参数语法与空值检查通过。
    return 0;
}
```
条件：见卡头前提；本段仅解析命令行，路径长度、UTF-8 与日志级别合法性留待 `resolve_config` 校验。
检测/噪声：进程启动命令行会被 Sysmon 1/Security 4688 记录（`CommandLine` 含本卡选项）；本段自身不创建进程或文件。

### 8. 文件读取、环境变量读取与系统目录护栏

本段 `read_utf8_file` 用 `CreateFileW`/`GetFileSizeEx`/`ReadFile` 一次读入配置或 DLL 字节并按 `cap` 限制大小，`get_env_wide` 读取宽字符环境变量，`has_prefix_i`/`is_system_path` 把输入路径规范化后大小写不敏感地比对系统目录与 `SysWOW64`。输入为路径与容量上限，输出为字节串或规范化完整路径；打开/读取失败、`ERROR_FILE_TOO_LARGE` 或命中系统目录返回 `false` 并给出 Win32 错误码。

```cpp
// ReflectiveDllLoad.cpp 第 8/17 段：文件读取、环境变量读取与系统目录护栏
// ---------- 通用文件读取与路径安全护栏（配置与 DLL 共用） ----------
// 通用 UTF-8 文件读取（配置与 DLL 共用），超 cap 时返回 ERROR_FILE_TOO_LARGE
// read_utf8_file：按字节读入完整文件，配置与 DLL 共用。输入宽字符路径、容量上限 cap、输出字符串 out 与 Win32 错误码 err；返回 true 表示读取完整且 err=0，打开/查询大小/读取失败写出 GetLastError（或 ERROR_READ_FAULT），超过 cap 写 ERROR_FILE_TOO_LARGE。
static bool read_utf8_file(const std::wstring& path, size_t cap, std::string& out, DWORD& err) {
    // 只读打开并允许共享读；失败时句柄为 INVALID_HANDLE_VALUE。
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    // 打开失败（含不存在、拒绝访问）保留 Win32 错误码返回。
    if (h == INVALID_HANDLE_VALUE) { err = GetLastError(); return false; }
    // LARGE_INTEGER 接收 64 位文件大小。
    LARGE_INTEGER sz = {};
    // 查询大小失败或负数长度视为读取故障；先保存错误码再关闭句柄。
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0) {
        // GetLastError 为 0 时补 ERROR_READ_FAULT，避免调用方误判成功。
        err = GetLastError() ? GetLastError() : ERROR_READ_FAULT; CloseHandle(h); return false;
    }
    // 超过 cap（配置 1 MiB / DLL 64 MiB）拒绝整文件，不分配大缓冲。
    if (static_cast<uint64_t>(sz.QuadPart) > cap) {
        // 统一以 ERROR_FILE_TOO_LARGE 通知调用方。
        err = ERROR_FILE_TOO_LARGE; CloseHandle(h); return false;
    }
    // 按文件大小一次分配输出缓冲（已确认长度 <= cap）。
    out.resize(static_cast<size_t>(sz.QuadPart));
    // done 累计已读字节数，循环处理短读。
    size_t done = 0;
    // 直到读满 out.size() 字节。
    while (done < out.size()) {
        // got 接收本次实际读取字节数。
        DWORD got = 0;
        // ReadFile 失败或 got==0（意外 EOF）均视为读取失败，保存错误码并关闭句柄。
        if (!ReadFile(h, &out[done], static_cast<DWORD>(out.size() - done), &got, nullptr) || got == 0) {
            // GetLastError 为 0 时补 ERROR_READ_FAULT。
            err = GetLastError() ? GetLastError() : ERROR_READ_FAULT; CloseHandle(h); return false;
        }
        // 累加实读字节数继续下一轮。
        done += got;
    }
    // 读满后关闭句柄、清零 err 并返回成功。
    CloseHandle(h); err = 0; return true;
}
// get_env_wide：读取宽字符环境变量。输入变量名 name 与输出 out；返回 true 表示变量存在且已写入 out（不含结尾 NUL），未设置或为空（n==0）返回 false。
static bool get_env_wide(const wchar_t* name, std::wstring& out) {
    // 首次以 nullptr 缓冲区查询所需字符数（含 NUL）。
    DWORD n = GetEnvironmentVariableW(name, nullptr, 0);
    // n==0 表示变量未设置或为空串，按未提供处理。
    if (n == 0) return false;
    // 按 n-1 分配宽字符缓冲并二次调用写入；长度由首次查询保证。
    out.resize(n - 1); GetEnvironmentVariableW(name, &out[0], n); return true;
}
// 大小写不敏感路径前缀比较，用于拒绝加载系统目录 DLL
// has_prefix_i：判断宽字符串 s 是否以 pfx 开头（只比较 ASCII 字母大小写）。输入 s 与 pfx，返回 true 表示命中前缀；长度不足或任一字符不等返回 false。
static bool has_prefix_i(const std::wstring& s, const std::wstring& pfx) {
    // 长度小于前缀直接不可能匹配。
    if (s.size() < pfx.size()) return false;
    // 逐字符比较前缀长度范围。
    for (size_t i = 0; i < pfx.size(); ++i) {
        // 分别取待比较字符与前缀字符副本。
        wchar_t a = s[i], b = pfx[i];
        // 小写 ASCII 字母统一转大写（不处理非 ASCII 字符）。
        if (a >= L'a' && a <= L'z') a -= L'a' - L'A';
        // 前缀侧同样归一化大小写。
        if (b >= L'a' && b <= L'z') b -= L'a' - L'A';
        // 任一位置不等即不匹配。
        if (a != b) return false;
    }
    // 全部前缀字符一致。
    return true;
}
// is_system_path：把输入路径规范化为完整路径并拒绝系统目录 DLL。输入原始路径 raw 与输出 full；返回 true 表示规范化路径位于系统目录、SysWOW64 或 Windows 目录之下，GetFullPathNameW 失败或超 MAX_PATH 时回退 full=raw 并返回 false（由操作者与后续校验兜底）。
static bool is_system_path(const std::wstring& raw, std::wstring& full) {
    // 三个定长宽字符缓冲分别接收完整路径、System32 与 Windows 目录。
    wchar_t buf[MAX_PATH + 1] = {}, sd[MAX_PATH + 1] = {}, wd[MAX_PATH + 1] = {};
    // 规范化相对路径与 ".."，MAX_PATH+1 为输出容量。
    DWORD n = GetFullPathNameW(raw.c_str(), MAX_PATH + 1, buf, nullptr);
    // 转换失败或结果超 MAX_PATH：保留原路径并放弃目录判定。
    if (n == 0 || n > MAX_PATH) { full = raw; return false; }
    // 保存规范化完整路径供后续读取与加载使用。
    full = buf;
    // 分别取系统目录（System32）与 Windows 根目录。
    GetSystemDirectoryW(sd, MAX_PATH + 1); GetWindowsDirectoryW(wd, MAX_PATH + 1);
    // 转为宽字符串便于拼接与前缀比较。
    std::wstring s = sd, w = wd;
    // 补齐目录尾反斜杠，防止把同前缀的其他目录误判为系统目录。
    if (!s.empty() && s.back() != L'\\') s += L'\\';
    // Windows 根目录同样补齐尾反斜杠。
    if (!w.empty() && w.back() != L'\\') w += L'\\';
    // 命中系统目录、其下 SysWOW64 或 Windows 目录即返回 true（比较不区分大小写）。
    return has_prefix_i(full, s) || has_prefix_i(full, s + L"SysWOW64\\") || has_prefix_i(full, w);
}
```
条件：见卡头前提；本段另需对目标路径具有读权限；`is_system_path` 依赖 `GetFullPathNameW`/`GetSystemDirectoryW`/`GetWindowsDirectoryW` 返回未截断的路径。
检测/噪声：打开本地文件属于本机文件访问，可被文件审计或 EDR 文件读取遥测记录；目录与环境变量查询属常规进程行为，不创建进程或远程线程。

### 9. 四层配置合并、路径校验与日志级别落定

本段 `resolve_config` 按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏` 依次确定配置入口、`<DLL_PATH>` 与 `<LOG_LEVEL>`，更新全局 `g_log_level` 并返回规范化后的完整 DLL 路径。显式配置文件不可读或 JSON 非法返回 1/3/4，`dll_path` 为空或超 260 字符、命中系统目录返回 1（`E_ARG`），日志级别非法按来源返回 1 或 3。

```cpp
// ReflectiveDllLoad.cpp 第 9/17 段：四层配置合并、路径校验与日志级别落定
// resolve_config：按 D02 四层优先级合并配置并做最终路径与日志级别校验。输入 Cli 与输出 Opt、why（失败原因）、err（短码）；返回 0 表示成功并写入 g_log_level 与 o.dll，显式配置不可读或 JSON 非法返回 1/3/4，dll_path 空/超 260/命中系统目录返回 1（E_ARG），日志级别非法按来源返回 1（命令行 E_ARG）或 3（其他层 E_VERIFY）。
static int resolve_config(const Cli& c, Opt& o, std::string& why, std::string& err) {
    // 配置入口优先级：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT
    // cfg_path 记录最终配置文件路径；explicit_cfg 区分显式指定与默认回退。
    std::wstring cfg_path; bool explicit_cfg = false;
    // 命令行 --config 优先，按显式路径处理（不存在也必须报错）。
    if (c.has_config) { cfg_path = c.config; explicit_cfg = true; }
    // 其次取非空 CSKF_CONFIG 环境变量，同样按显式路径处理。
    else if (get_env_wide(L"CSKF_CONFIG", cfg_path)) explicit_cfg = true;
    // 最后回退编译期默认宏，默认文件不存在时跳过文件层继续。
    else cfg_path = wide_from_utf8(CSKF_CONFIG_DEFAULT);
    // JsonCfg 保存 JSON 层解析出的字段与未知键计数。
    JsonCfg jc;
    if (!cfg_path.empty()) {
        std::string text; DWORD ioerr = 0;
        // 以 1 MiB 为上限读取配置文件文本。
        if (!read_utf8_file(cfg_path, MAX_CONFIG_BYTES, text, ioerr)) {
            // 只有显式配置读取失败才返回错误；默认配置不存在时静默跳过。
            if (explicit_cfg) {
                // 记录可读性问题供 fatal 日志输出。
                why = "explicit config file unreadable";
                // 区分文件不存在/路径不存在与其他 I/O 错误。
                bool nf = (ioerr == ERROR_FILE_NOT_FOUND || ioerr == ERROR_PATH_NOT_FOUND);
                // 超 1 MiB 归 E_JSON（3），与 JSON 内容校验失败一致。
                if (ioerr == ERROR_FILE_TOO_LARGE) { err = "E_JSON"; return 3; } // 超 1 MiB 归配置校验失败
                // 不存在归 E_NOT_FOUND（1），其他按权限/内部错误分类。
                err = nf ? "E_NOT_FOUND" : short_from_win32(ioerr);
                // 按短码表返回退出码：不存在 1，权限 4，其他 2。
                return nf ? 1 : rc_from_win32(ioerr);
            // 默认配置不存在时跳过文件层，直接进入后续合并。
            } // 默认配置不存在时跳过文件层继续
        } else {
            // 语法/编码/重复键/类型错误统一归 E_JSON（3）。
            if (!parse_config(text, jc)) { why = "invalid JSON config"; err = "E_JSON"; return 3; }
            // 配置文件解析成功事件，不打印配置原文。
            log_line("INFO", "config.loaded", 0, "config file parsed");
            // 未知键仅记一次计数 WARN，不输出字段名与字段值。
            if (jc.unknown > 0)
                // config.unknown 事件：只带未知键数量。
                log_line("WARN", "config.unknown", 0, "unknown JSON keys ignored: " + std::to_string(jc.unknown));
        }
    }
    // <DLL_PATH>：CLI > CSKF_DLL_PATH > JSON dll_path > CSKF_DLL_PATH_DEFAULT
    // dll 保存最终宽字符路径；elvl 暂存环境变量中的日志级别。
    std::wstring dll, elvl;
    // 命令行 --dll 优先级最高。
    if (c.has_dll) dll = c.dll;
    // 其次 CSKF_DLL_PATH 环境变量；再次 JSON 的 dll_path；最后回退编译期默认宏。
    else if (!get_env_wide(L"CSKF_DLL_PATH", dll)) dll = jc.has_dll ? wide_from_utf8(jc.dll_path) :
                                                                      // JSON 字段与编译期默认宏均为 UTF-8，需转宽字符供 Win32 API 使用。
                                                                      wide_from_utf8(CSKF_DLL_PATH_DEFAULT);
    // 路径为空或超过 260 字符按 E_ARG（1）拒绝，避免后续长路径与目录护栏问题。
    if (dll.empty() || dll.size() > MAX_PATH_CHARS) { why = "dll_path empty or exceeds 260 characters"; err = "E_ARG"; return 1; }
    // <LOG_LEVEL>：CLI > CSKF_LOG_LEVEL > JSON log_level > CSKF_LOG_LEVEL_DEFAULT
    // 逐层选取日志级别字符串并转换宽字符层为 UTF-8。
    std::string lvl = c.has_level ? utf8_from_wide(c.log_level) :
        // 环境变量层与 JSON 层依次回退。
        (get_env_wide(L"CSKF_LOG_LEVEL", elvl) ? utf8_from_wide(elvl) :
        // 最底层回退编译期默认宏 INFO。
        (jc.has_level ? jc.log_level : std::string(CSKF_LOG_LEVEL_DEFAULT)));
    // 级别名必须是 DEBUG/INFO/WARN/ERROR 之一。
    int lv = level_value(lvl);
    // 非法级别按来源区分退出码与短码。
    if (lv < 0) {
        why = "invalid log_level (expected DEBUG/INFO/WARN/ERROR)";
        // D02：命令行非法归 1（E_ARG），环境变量/JSON/宏非法归 3（E_VERIFY）。
        err = c.has_level ? "E_ARG" : "E_VERIFY"; // D02：命令行非法归 1，其余层非法归 3
        // 返回对应退出码。
        return c.has_level ? 1 : 3;
    }
    // 级别合法：更新全局日志阈值与 Opt.log_level。
    g_log_level = o.log_level = lv;
    // full 接收 is_system_path 规范化后的完整路径。
    std::wstring full;
    // 拒绝 Windows/System32/SysWOW64 目录 DLL（E_ARG/1），防止反射加载系统模块。
    if (is_system_path(dll, full)) { why = "refuse to reflectively load a Windows/system directory DLL"; err = "E_ARG"; return 1; }
    // 输出规范化完整路径并返回成功。
    o.dll = full; return 0;
}
```
条件：见卡头前提；显式 `--config`/`CSKF_CONFIG` 必须存在可读，默认 `./cskf.json` 不存在时跳过文件层继续；系统目录与 `SysWOW64` 下的 DLL 被源码拒绝。
检测/噪声：读取配置与环境变量不产生目标侧改动；未知字段只记一次 `config.unknown` 计数 WARN，配置值不整体打印。

### 10. PE 元数据结构与边界计算辅助

本段定义只读的 `PeInfo`（NT 头、节表指针、节对齐与系统页大小），以及 `align_up_dw` 向上对齐、`rva_in_image` 判断区间是否落在 `SizeOfImage` 内、`get_data_dir` 安全读取数据目录的 RVA 与大小。输入为偏移量、NT 头与目录下标，返回对齐值、布尔结果或目录项；下标越界直接返回 `false`，避免后续越界读写。

```cpp
// ReflectiveDllLoad.cpp 第 10/17 段：PE 元数据结构与边界计算辅助
// 4. PE 头与节表校验（只读 RAW 文件，不执行任何映射）
// PeInfo：从已校验 PE32+ 提取的只读元数据，供校验、映像拼装、重定位、导入与节保护各段复用。
// nt 指向文件内的 IMAGE_NT_HEADERS64，sec 指向节表首项，
// sec_align 为节对齐，page_size 为系统实际页大小（兜底 0x1000）。
// 所有指针均指向调用方提供的 RAW 文件缓冲，本结构不拥有内存、不复制字节。
// 校验通过后由 validate_pe 一次性回填，后续阶段只读这些字段。
struct PeInfo {
    // nt：指向原始文件缓冲中的 NT 头，只读；不可在释放 file 之后使用。
    const IMAGE_NT_HEADERS64* nt = nullptr;
    // sec：指向同一缓冲内的节表首项（共 FileHeader.NumberOfSections 项）。
    const IMAGE_SECTION_HEADER* sec = nullptr;
    // sec_align 用于节虚拟跨度向上对齐；page_size 用于头区域只读保护的整页对齐。
    DWORD sec_align = 0, page_size = PAGE_SIZE_ASSUMED;
};
// align_up_dw：把 DWORD 值 v 向上对齐到 a 的整数倍，用 uint64_t 中间运算避免 32 位溢出；
// a==0 时原样返回防止除零。输入 v/a，返回对齐后的 DWORD，无失败分支。
// 用于节虚拟跨度（按 SectionAlignment）和头区域（按系统页大小）的对齐计算。
static DWORD align_up_dw(DWORD v, DWORD a) {
    // 分子为 v+a-1（64 位），除以 a 取整后乘 a 并截断回 DWORD；a==0 时直接返回 v。
    return a ? static_cast<DWORD>(((static_cast<uint64_t>(v) + a - 1) / a) * a) : v;
}
// rva_in_image：判断 [rva, rva+len) 是否完全落在 SizeOfImage 内。
// 输入 NT 头、RVA 与长度，返回布尔值；用 64 位加法防止 DWORD 回绕绕过边界检查。
// 与 validate_pe 中已校验的 SizeOfImage 配合使用，是映像内所有指针访问的前置护栏。
static bool rva_in_image(const IMAGE_NT_HEADERS64& nt, DWORD rva, uint64_t len) {
    // 严格以 SizeOfImage 为上界，适用于数据目录、thunk 数组与重定位修正目标的越界防护。
    return static_cast<uint64_t>(rva) + len <= static_cast<uint64_t>(nt.OptionalHeader.SizeOfImage);
// 转为 uint64_t 后相加，避免 rva+len 在 32 位回绕后误判为合法。
}
// get_data_dir：安全读取第 idx 项数据目录的 VirtualAddress 与 Size 到 rva/sz。
// 输入 NT 头与下标，返回 true 表示下标在 NumberOfRvaAndSizes 内且已输出两项；
// 越界返回 false，避免读取不存在的目录项。
// 供重定位、导入与异常表三处按目录编号取址，调用方仍须自行校验 rva/sz 范围。
static bool get_data_dir(const IMAGE_NT_HEADERS64& nt, int idx, DWORD& rva, DWORD& sz) {
    // 下标非负且小于 NumberOfRvaAndSizes（同时不超过 16 项容量由 validate_pe 保证）。
    if (idx < 0 || static_cast<DWORD>(idx) >= nt.OptionalHeader.NumberOfRvaAndSizes) return false;
    // 数据目录每项 8 字节：前 4 字节为 VirtualAddress（RVA）。
    rva = nt.OptionalHeader.DataDirectory[idx].VirtualAddress;
    // 后 4 字节为 Size，两项输出后返回成功。
    sz = nt.OptionalHeader.DataDirectory[idx].Size; return true;
}
```
条件：见卡头前提；`rva_in_image` 依赖 `validate_pe` 已保证 `nt->OptionalHeader.SizeOfImage` 可信，本段本身不触碰内存分配。
检测/噪声：无独立行为，随主流程（PE 校验、重定位、导入解析、节保护）触发；纯内存计算不产生系统遥测。

### 11. PE32+ DOS/NT 头、对齐、节表与数据目录校验

本段 `validate_pe` 只读校验 RAW 文件：DOS `MZ` 与 `e_lfanew` 范围、`PE  ` 签名、`AMD64` 与 `IMAGE_NT_OPTIONAL_HDR64_MAGIC`、系统页大小与对齐、`SizeOfHeaders`/`SizeOfImage`/节数与目录项数量、节表尾部位置、逐节虚拟跨度与原始文件范围，以及导入/重定位/异常三个数据目录边界。输入为文件字节与输出 `PeInfo`，失败时写入 `why` 并返回 `false`，由 `wmain` 归 `E_VERIFY`（退出 3），不执行任何映射。

```cpp
// ReflectiveDllLoad.cpp 第 11/17 段：PE32+ DOS/NT 头、对齐、节表与数据目录校验
// validate_pe：只读校验自备 DLL 的 PE32+ / AMD64 结构，不修改输入也不执行映射。输入 RAW 字节 f、输出 PeInfo p 与失败原因 why；返回 true 表示签名、e_lfanew、可选头、对齐与大小、节表范围、逐节跨度/原始文件边界及三个本卡访问的数据目录全部合法；任一不符写入英文原因并返回 false，由 wmain 归 E_VERIFY（3）。
static bool validate_pe(const std::vector<uint8_t>& f, PeInfo& p, std::string& why) {
    // 文件至少要容纳完整 IMAGE_DOS_HEADER 与 IMAGE_NT_HEADERS64，否则后续指针解引用会越界。
    if (f.size() < sizeof(IMAGE_DOS_HEADER) + sizeof(IMAGE_NT_HEADERS64)) {
        why = "file smaller than DOS+NT headers"; return false;
    }
    // 按 DOS 头布局解释文件起始字节。
    const IMAGE_DOS_HEADER* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(f.data());
    // e_magic 必须为 MZ（IMAGE_DOS_SIGNATURE）。
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) { why = "missing MZ signature"; return false; }
    // e_lfanew 是 NT 头相对文件起始的偏移；限制上界避免畸形值造成越界读。
    // e_lfanew 是 NT 头相对文件起始的偏移；限制上界避免畸形值造成越界读
    // 不得小于 DOS 头大小、不得超过「文件长度 - NT 头大小」，并限制在 256 MiB 内。
    if (dos->e_lfanew < sizeof(IMAGE_DOS_HEADER) ||
        dos->e_lfanew > f.size() - sizeof(IMAGE_NT_HEADERS64) || dos->e_lfanew > 0x10000000) {
        why = "e_lfanew out of range"; return false;
    }
    // 以 e_lfanew 为偏移定位 NT 头（已通过范围检查）。
    const IMAGE_NT_HEADERS64* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(f.data() + dos->e_lfanew);
    // NT 签名必须为 PE\0\0（IMAGE_NT_SIGNATURE）。
    if (nt->Signature != IMAGE_NT_SIGNATURE) { why = "missing PE\\0\\0 signature"; return false; }
    // 仅接受 AMD64 机器类型，保证与 x64 加载器及 RUNTIME_FUNCTION 布局一致。
    if (nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) { why = "not AMD64 PE32+"; return false; }
    // 可选头大小必须等于 IMAGE_OPTIONAL_HEADER64，防止按错误结构解释字段。
    if (nt->FileHeader.SizeOfOptionalHeader != sizeof(IMAGE_OPTIONAL_HEADER64)) {
        why = "unexpected SizeOfOptionalHeader"; return false;
    }
    // 可选头 Magic 必须为 0x20B（PE32+）。
    if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { why = "not PE32+ optional header"; return false; }
    // 查询系统真实页大小，用于校验 SectionAlignment 与后续头只读对齐。
    SYSTEM_INFO si = {}; GetSystemInfo(&si);
    // dwPageSize 为 0 时回退到 0x1000。
    p.page_size = si.dwPageSize ? si.dwPageSize : PAGE_SIZE_ASSUMED;
    // 取出节对齐与文件对齐。
    DWORD sa = nt->OptionalHeader.SectionAlignment, fa = nt->OptionalHeader.FileAlignment;
    // 节对齐须不小于系统页大小且为偶数；文件对齐不小于 0x200 且不大于节对齐。
    if (sa < p.page_size || (sa & 1) != 0 || fa < 0x200 || sa < fa) {
        why = "invalid SectionAlignment/FileAlignment"; return false;
    }
    // 取出 SizeOfHeaders、SizeOfImage 与节数量。
    DWORD soh = nt->OptionalHeader.SizeOfHeaders, soi = nt->OptionalHeader.SizeOfImage;
    // NumberOfSections 为 COFF 头字段。
    WORD ns = nt->FileHeader.NumberOfSections;
    // SizeOfHeaders 非零且不超文件长度；SizeOfImage 不小于头、不超 64 MiB 且按节对齐。
    if (soh == 0 || soh > f.size() || soi < soh || soi > MAX_DLL_BYTES || (soi % sa) != 0) {
        why = "invalid SizeOfHeaders/SizeOfImage"; return false;
    }
    // 节数限制在 1..96；NumberOfRvaAndSizes 不得超过标准 16 项目录容量。
    if (ns == 0 || ns > MAX_SECTIONS || nt->OptionalHeader.NumberOfRvaAndSizes > IMAGE_NUMBEROF_DIRECTORY_ENTRIES) {
        why = "invalid NumberOfSections or NumberOfRvaAndSizes"; return false;
    }
    // 节表紧跟 NT 头之后（DOS 头 + e_lfanew + sizeof(IMAGE_NT_HEADERS64)）。
    uint64_t tbl = static_cast<uint64_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64);
    // 节表尾 = 节表起点 + 节数 × sizeof(IMAGE_SECTION_HEADER)。
    uint64_t sec_end = tbl + static_cast<uint64_t>(ns) * sizeof(IMAGE_SECTION_HEADER);
    // 节表必须完整落在 SizeOfHeaders 与文件长度之内。
    if (sec_end > soh || sec_end > f.size()) { why = "section table outside headers"; return false; }
    // 定位节表首项（文件内只读指针）。
    const IMAGE_SECTION_HEADER* sec = reinterpret_cast<const IMAGE_SECTION_HEADER*>(f.data() + tbl);
    // 逐节校验虚拟跨度与原始文件范围。
    for (WORD i = 0; i < ns; ++i) {
        // VirtualSize 为 0 时以 SizeOfRawData 作为虚拟内容长度。
        DWORD vsz = sec[i].Misc.VirtualSize ? sec[i].Misc.VirtualSize : sec[i].SizeOfRawData;
        // 虚拟跨度按节对齐向上取整；raw 为该节在文件中的已初始化字节数。
        DWORD span = align_up_dw(vsz, sa), raw = sec[i].SizeOfRawData;
        // 虚拟跨度非零时必须完全落在 SizeOfImage 内。
        if (span > 0 && !rva_in_image(*nt, sec[i].VirtualAddress, span)) {
            why = "section virtual span exceeds SizeOfImage"; return false;
        }
        // 有原始数据时 PointerToRawData + SizeOfRawData 不得超过文件长度（64 位加法防溢出）。
        if (raw > 0 && static_cast<uint64_t>(sec[i].PointerToRawData) + raw > f.size()) {
            why = "section raw data exceeds file size"; return false;
        }
    }
    // 只用本卡访问的数据目录必须落在 SizeOfImage 内（SECURITY 目录是文件偏移，不在此列）
    // 导入(1)、重定位(5)、异常(3) 三个目录按 RVA 访问，均需校验边界。
    const int dirs[] = { IMAGE_DIRECTORY_ENTRY_IMPORT, IMAGE_DIRECTORY_ENTRY_BASERELOC,
                         IMAGE_DIRECTORY_ENTRY_EXCEPTION };
    for (int idx : dirs) {
        // 取目录下标对应的 RVA 与大小。
        DWORD rva = 0, sz = 0;
        // 目录非空时必须落在映像范围内。
        if (get_data_dir(*nt, idx, rva, sz) && sz > 0 && !rva_in_image(*nt, rva, sz)) {
            why = "data directory out of image bounds"; return false;
        }
    }
    // 校验全部通过：回填只读元数据并返回成功。
    p.nt = nt; p.sec = sec; p.sec_align = sa; return true;
}
```
条件：见卡头前提；本段另需输入为自备无害 x64 PE32+ 测试 DLL 的 RAW 字节，且不修改输入缓冲、`IMAGE_DIRECTORY_ENTRY_SECURITY` 不按 RVA 校验。
检测/噪声：无独立行为，随主流程（PE 校验与 `--selftest`）触发；只读本地字节，不分配内存、不加载依赖、不产生系统遥测。

### 12. 节保护映射、ntdll 异常表 API 与基址重定位

本段先把节 `IMAGE_SCN_MEM_*` 三位映射到 `PAGE_*`（保留 `PAGE_NOCACHE`），从已加载的 `ntdll.dll` 动态解析 `RtlAddFunctionTable`/`RtlDeleteFunctionTable` 以避免链接 `ntdll.lib`，再由 `apply_relocations` 遍历 `IMAGE_BASE_RELOCATION` 块按 `delta` 修正 `DIR64`/`HIGHLOW` 项。输入为已复制的连续映像基址与 NT 头，输出为修正后的映像和条目计数；目录越界、块头截断、不支持的重定位类型返回 `false`（`E_VERIFY`，退出 3），`delta == 0` 或缺失重定位目录时跳过。

```cpp
// ReflectiveDllLoad.cpp 第 12/17 段：节保护映射、ntdll 异常表 API 与基址重定位
// 5. 保护映射与 PE 映像操作（全部基于已复制到 base 的连续映像）
// protect_from_chars：把节 Characteristics 的 R/W/X 三位映射为 8 种 PAGE_* 常量，并保留 IMAGE_SCN_MEM_NOT_CACHED 附加 PAGE_NOCACHE。输入节特征 ch，返回 VirtualProtect 保护常量。
static DWORD protect_from_chars(DWORD ch) { // R/W/X 三位 → 8 种 PAGE_*，保留 NOT_CACHED
    // 分别提取可执行、可读、可写三个内存访问权限位。
    bool x = (ch & IMAGE_SCN_MEM_EXECUTE) != 0, r = (ch & IMAGE_SCN_MEM_READ) != 0,
         w = (ch & IMAGE_SCN_MEM_WRITE) != 0;
    // 按 3 位组合映射到 PAGE_NOACCESS..PAGE_EXECUTE_READWRITE；仅在同时声明可执行与可写时才返回 RWX，其余可执行节按读/写位降权。
    DWORD pr = (!x && !r && !w) ? PAGE_NOACCESS : (!x && !r &&  w) ? PAGE_READWRITE :
               (!x &&  r && !w) ? PAGE_READONLY  : (!x &&  r &&  w) ? PAGE_READWRITE :
               ( x && !r && !w) ? PAGE_EXECUTE   : ( x &&  r && !w) ? PAGE_EXECUTE_READ :
                                  PAGE_EXECUTE_READWRITE;
    // 不可缓存标志附加 PAGE_NOCACHE，与保护位按位或组合。
    if (ch & IMAGE_SCN_MEM_NOT_CACHED) pr |= PAGE_NOCACHE;
    return pr;
// 返回最终保护常量。
}
// 读取 ntdll 的异常表注册/注销函数（避免链接 ntdll.lib）
// AddFn：RtlAddFunctionTable(FunctionTable, EntryCount, BaseAddress) 函数指针类型，返回 BOOLEAN。
using AddFn    = BOOLEAN (NTAPI *)(PRUNTIME_FUNCTION, DWORD, DWORD64);
// DeleteFn：RtlDeleteFunctionTable(FunctionTable) 函数指针类型，返回 BOOLEAN。
using DeleteFn = BOOLEAN (NTAPI *)(PRUNTIME_FUNCTION);
// g_pfn_add/g_pfn_delete：运行时解析的 ntdll 导出指针，初始为空；任一为空时 register_pdata/ImageGuard 跳过对应调用。
static AddFn g_pfn_add = nullptr; static DeleteFn g_pfn_delete = nullptr;
// resolve_pdata_api：从当前进程已加载的 ntdll.dll 动态解析两个 .pdata 导出；无输入与返回值，ntdll 缺失时保持全局函数指针为空，由 register_pdata 记 WARN 降级。
static void resolve_pdata_api() {
    // GetModuleHandleW 不增加引用计数，因此无需 FreeLibrary；句柄为空直接返回。
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll"); if (!ntdll) return;
    // 解析 RtlAddFunctionTable（注册 x64 动态函数表）。
    g_pfn_add    = reinterpret_cast<AddFn>(GetProcAddress(ntdll, "RtlAddFunctionTable"));
    // 解析 RtlDeleteFunctionTable（注销 x64 动态函数表）。
    g_pfn_delete = reinterpret_cast<DeleteFn>(GetProcAddress(ntdll, "RtlDeleteFunctionTable"));
}
// 重定位：IMAGE_REL_BASED_* 的类型高 4 位、页内偏移低 12 位
// apply_relocations：按 delta 修正已复制连续映像中的绝对地址。输入映像基址 base、NT 头 nt，输出失败原因 why 与已处理项计数 entries_done；返回 true 表示成功或无需修正，目录越界、块头截断、SizeOfBlock 非法、修正越界或类型不支持返回 false（归 E_VERIFY/3）。
static bool apply_relocations(uint8_t* base, const IMAGE_NT_HEADERS64& nt,
                              std::string& why, int& entries_done) {
    // 取重定位目录的 RVA 与大小。
    DWORD rva = 0, sz = 0;
    // 无重定位目录或大小为 0 时直接成功。
    if (!get_data_dir(nt, IMAGE_DIRECTORY_ENTRY_BASERELOC, rva, sz) || sz == 0) return true;
    // 目录必须落在 SizeOfImage 内，防止按畸形 RVA 读写。
    if (!rva_in_image(nt, rva, sz)) { why = "reloc directory outside image"; return false; }
    // delta 为有符号差；对 64/32 位目标用无符号加法即得到正确的补码环绕结果
    // delta = 实际加载基址 - 首选 ImageBase（无符号差，二进制补码等价于有符号差）。
    uint64_t delta = reinterpret_cast<uintptr_t>(base) - static_cast<uint64_t>(nt.OptionalHeader.ImageBase);
    // 恰好落在首选 ImageBase 时无需任何修正。
    if (delta == 0) return true; // 恰好落在首选 ImageBase，无需修正
    // cur 指向当前 IMAGE_BASE_RELOCATION 块，end 为目录末尾。
    uint8_t* cur = base + rva, *end = cur + sz;
    // 顺序遍历重定位块直至耗尽目录或遇到结束哨兵。
    while (cur < end) {
        // 剩余字节不足 8 字节块头（VirtualAddress + SizeOfBlock）即结构截断。
        if (end - cur < static_cast<ptrdiff_t>(sizeof(IMAGE_BASE_RELOCATION))) {
            why = "truncated relocation block header"; return false;
        }
        // 按块头解释当前重定位页。
        const IMAGE_BASE_RELOCATION* blk = reinterpret_cast<const IMAGE_BASE_RELOCATION*>(cur);
        // VirtualAddress==0 且 SizeOfBlock==0 为结束哨兵，正常结束。
        if (blk->VirtualAddress == 0 && blk->SizeOfBlock == 0) break; // 结束哨兵
        // SizeOfBlock 至少为 8 字节且不得超过目录剩余长度，防止越界与死循环。
        if (blk->SizeOfBlock < sizeof(IMAGE_BASE_RELOCATION) || blk->SizeOfBlock > static_cast<DWORD>(end - cur)) {
            why = "invalid IMAGE_BASE_RELOCATION.SizeOfBlock"; return false;
        }
        // 块头之后的 WORD 项起点。
        const WORD* item = reinterpret_cast<const WORD*>(cur + sizeof(IMAGE_BASE_RELOCATION));
        // 块尾（cur + SizeOfBlock）作为项结束指针。
        const WORD* item_end = reinterpret_cast<const WORD*>(cur + blk->SizeOfBlock);
        // 逐项处理并累计已遍历条目数。
        for (; item < item_end; ++item, ++entries_done) {
            // 高 4 位为 IMAGE_REL_BASED_* 类型。
            WORD type = static_cast<WORD>(*item >> 12); // 高 4 位：重定位类型
            // 低 12 位为该页内字节偏移。
            WORD off  = static_cast<WORD>(*item & 0x0FFF); // 低 12 位：页内偏移
            // 目标 RVA = 块基页 RVA + 页内偏移。
            DWORD trva = blk->VirtualAddress + off;
            // ABSOLUTE(0) 为 4/2 字节对齐填充项，跳过不改。
            if (type == IMAGE_REL_BASED_ABSOLUTE) continue; // 0：对齐填充，不改
            // DIR64(10)：x64 绝对地址指针最常见的 8 字节修正。
            if (type == IMAGE_REL_BASED_DIR64) {
                // 8 字节目标必须落在 SizeOfImage 内。
                if (!rva_in_image(nt, trva, 8)) { why = "DIR64 relocation out of image"; return false; }
                // 用 memcpy 读取，避免未对齐 64 位访问。
                uint64_t v = 0; std::memcpy(&v, base + trva, 8);
                // 加 delta 得到实际基址下的绝对地址（无符号环绕）。
                v += delta; // x64 绝对地址指针最常见类型
                // 按小端内存布局写回 8 字节。
                std::memcpy(base + trva, &v, 8);
            // HIGHLOW(3)：少数 4 字节绝对地址修正。
            } else if (type == IMAGE_REL_BASED_HIGHLOW) {
                // 4 字节目标必须落在 SizeOfImage 内。
                if (!rva_in_image(nt, trva, 4)) { why = "HIGHLOW relocation out of image"; return false; }
                // 用 memcpy 读取 4 字节值。
                uint32_t v = 0; std::memcpy(&v, base + trva, 4);
                // 仅加 delta 的低 32 位（截断到 32 位目标）。
                v += static_cast<uint32_t>(delta & 0xFFFFFFFFull);
                // 写回 4 字节修正结果。
                std::memcpy(base + trva, &v, 4);
            // 其余类型显式拒绝，不静默漏改。
            } else {
                // HIGH/LOW/HIGHADJ/ARM/MIPS 等类型在 MSVC x64 DLL 中不生成；HIGHADJ 还需配对 LOW 项并作进位调整，显式拒绝比静默漏改更安全。
                // HIGH/LOW/HIGHADJ/ARM/MIPS 等类型在 MSVC x64 DLL 中不生成；
                // HIGHADJ 还需配对 LOW 项并作进位调整，显式拒绝比静默漏改更安全。
                why = "unsupported IMAGE_REL_BASED type=" + std::to_string(type); return false;
            }
        }
        // 按本块 SizeOfBlock 前进到下一块，直到哨兵或耗尽 sz。
        cur += blk->SizeOfBlock; // 下一块紧跟本块，直到 VirtualAddress==0 或耗尽 sz
    }
    // 全部块处理完成。
    return true;
}
```
条件：见卡头前提；重定位须在节复制之后执行，否则补丁会被随后写入的节内容覆盖；`delta==0` 时无需重定位表。
检测/噪声：`GetModuleHandleW`/`GetProcAddress` 查询 ntdll 导出属常规进程行为；重定位在私有内存内就地改写，无独立系统遥测，随主流程（反射加载）触发。

### 13. 导入表解析、依赖加载与 IAT 填充

本段 `resolve_imports` 遍历以 `Name==0` 终止的 `IMAGE_IMPORT_DESCRIPTOR`，用 `MultiByteToWideChar` 把 ANSI DLL 名转宽字符后 `LoadLibraryW`，并沿 `OriginalFirstThunk`（为 0 时退回 `FirstThunk`）遍历 thunk，按序号（`IMAGE_SNAP_BY_ORDINAL64`/`MAKEINTRESOURCEA`）或名称（`IMAGE_IMPORT_BY_NAME`，`Hint` 占 2 字节）调用 `GetProcAddress`，把地址写入 `FirstThunk` 对应槽位。成功加载的 `HMODULE` 入 `libs` 供守卫逆序 `FreeLibrary`；目录越界、字符串未 NUL 结尾、依赖或函数解析失败返回 `false` 并写 `last_error`（权限类归 4，其余归 3）。

```cpp
// ReflectiveDllLoad.cpp 第 13/17 段：导入表解析、依赖加载与 IAT 填充
// 导入解析：按 DLL 名 LoadLibraryW；按名称或序号 GetProcAddress 填充 FirstThunk(IAT)
// resolve_imports：解析导入目录、加载依赖并填充 IAT。输入映像基址 base、NT 头 nt，输出依赖句柄栈 libs（供守卫逆序 FreeLibrary）、失败原因 why、Win32 错误码 last_error 与已解析函数数 resolved；返回 true 表示导入表以 Name==0 正常终止，目录越界、字符串未 NUL 结尾、LoadLibraryW 或 GetProcAddress 失败均返回 false（调用方按权限 4 或 E_VERIFY 3 退出）。
static bool resolve_imports(uint8_t* base, const IMAGE_NT_HEADERS64& nt,
                            std::vector<HMODULE>& libs, std::string& why,
                            DWORD& last_error, int& resolved) {
    // 取导入目录 RVA 与大小。
    DWORD rva = 0, sz = 0;
    // 无导入目录直接成功（不产生依赖加载）。
    if (!get_data_dir(nt, IMAGE_DIRECTORY_ENTRY_IMPORT, rva, sz) || sz == 0) return true;
    // 目录必须落在 SizeOfImage 内。
    if (!rva_in_image(nt, rva, sz)) { why = "import directory outside image"; return false; }
    // dir_end 为导入描述符数组允许读到的上界。
    uint8_t* dir_end = base + rva + sz;
    // cstr_in_image lambda：校验 RVA 在映像内且从该处到 SizeOfImage 末尾存在 NUL 结尾，返回映像内 C 字符串指针，否则返回 nullptr；按引用捕获 base/nt 以便复用。
    auto cstr_in_image = [&](DWORD nrva) -> const char* {
        // 字符串首字节 RVA 必须在映像内。
        if (!rva_in_image(nt, nrva, 1)) return nullptr;
        // 定位映像内字符指针。
        const char* s = reinterpret_cast<const char*>(base + nrva);
        // 用 memchr 在映像剩余范围内查找 NUL，找不到视为畸形字符串。
        return std::memchr(s, 0, nt.OptionalHeader.SizeOfImage - nrva) ? s : nullptr; // 映像内 NUL 结尾
    };
    // 定位第一个 IMAGE_IMPORT_DESCRIPTOR。
    const IMAGE_IMPORT_DESCRIPTOR* desc = reinterpret_cast<const IMAGE_IMPORT_DESCRIPTOR*>(base + rva);
    // 只要当前描述符完整位于导入目录内就继续遍历。
    for (; reinterpret_cast<uint8_t*>(desc) + sizeof(IMAGE_IMPORT_DESCRIPTOR) <= dir_end; ++desc) {
        // Name==0 的描述符为导入表终止哨兵。
        if (desc->Name == 0) return true; // Name==0 描述符终止导入表
        // desc->Name 是 ANSI DLL 名的 RVA。
        const char* ansi = cstr_in_image(desc->Name);
        // 未在映像内找到 NUL 结尾的 DLL 名则拒绝，防止读取越界。
        if (!ansi) { why = "import DLL name not NUL-terminated in image"; return false; }
        // ANSI DLL 名转 UTF-16LE 后交给 LoadLibraryW；依赖 DLL 会正常触发 Sysmon 7
        // 先以 -1 长度探测转宽字符所需 wchar_t 数（含 NUL）。
        int wlen = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, ansi, -1, nullptr, 0);
        // 转换失败（<=0）说明 DLL 名不是合法 UTF-8，按 E_VERIFY 拒绝。
        if (wlen <= 0) { why = "import DLL name is not valid UTF-8"; return false; }
        // 按 wlen-1 分配宽字符缓冲并清零。
        std::wstring wname(static_cast<size_t>(wlen - 1), L'\0');
        // 实际转换为 UTF-16LE 字符串。
        MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, ansi, -1, &wname[0], wlen);
        // 按转换后的名称加载依赖 DLL（ Expect 产生正常的 Sysmon 7 ImageLoad 事件）。
        HMODULE h = LoadLibraryW(wname.c_str());
        // 加载失败保留 Win32 错误码，交由 run_reflective 区分权限/校验错误。
        if (!h) { last_error = GetLastError(); why = "LoadLibraryW failed for an imported DLL"; return false; }
        // 成功加载的依赖入栈，失败或清理时由 ImageGuard 逆序 FreeLibrary。
        libs.push_back(h); // 成功加载的依赖入栈，失败或清理时逆序 FreeLibrary
        // INT（OriginalFirstThunk）保存原始名称/序号；IAT（FirstThunk）存解析后的实际地址
        // 优先用 INT 遍历原始 thunk；若 OriginalFirstThunk 为 0 则退回 IAT 自身（此时原地解析）。
        DWORD int_rva = desc->OriginalFirstThunk ? desc->OriginalFirstThunk : desc->FirstThunk;
        // IAT 槽位 RVA 由 FirstThunk 给出。
        DWORD iat_rva = desc->FirstThunk;
        // 检查两个 thunk 数组首项均在映像内，防止解引用越界。
        if (!rva_in_image(nt, int_rva, sizeof(IMAGE_THUNK_DATA64)) ||
            !rva_in_image(nt, iat_rva, sizeof(IMAGE_THUNK_DATA64))) {
            why = "import thunk array outside image"; return false;
        }
        // 取得只读 INT 与可写 IAT 的起始指针。
        const IMAGE_THUNK_DATA64* inth = reinterpret_cast<const IMAGE_THUNK_DATA64*>(base + int_rva);
        IMAGE_THUNK_DATA64* iat = reinterpret_cast<IMAGE_THUNK_DATA64*>(base + iat_rva);
        // 逐项解析 thunk，直到遇到全零终止项。
        for (size_t k = 0; ; ++k) {
            // 按 8 字节 IMAGE_THUNK_DATA64 计算当前项的字节偏移。
            DWORD step = static_cast<DWORD>(k * sizeof(IMAGE_THUNK_DATA64));
            // 检查 INT 与 IAT 当前项都仍在映像内，防止未终止数组越界。
            if (!rva_in_image(nt, int_rva + step, sizeof(IMAGE_THUNK_DATA64)) ||
                !rva_in_image(nt, iat_rva + step, sizeof(IMAGE_THUNK_DATA64))) {
                why = "import thunk array not terminated inside image"; return false;
            }
            // raw 同时承载序号标志或 IMAGE_IMPORT_BY_NAME 的 RVA。
            ULONGLONG raw = inth[k].u1.AddressOfData;
            // 全零项终止当前 DLL 的导入列表。
            if (raw == 0) break; // 空项终止
            // 保存本次解析出的函数地址。
            FARPROC fn = nullptr;
            // 最高位由 IMAGE_SNAP_BY_ORDINAL64 判定是否按序号导入。
            if (IMAGE_SNAP_BY_ORDINAL64(raw)) {
                // 按序号导入：高位置 1，低 16 位为序数，MAKEINTRESOURCEA 传给 GetProcAddress
                // 取低 16 位序数并转成 MAKEINTRESOURCEA 伪名解析函数地址。
                fn = GetProcAddress(h, MAKEINTRESOURCEA(static_cast<WORD>(IMAGE_ORDINAL64(raw))));
            // 按名称导入：AddressOfData 指向 IMAGE_IMPORT_BY_NAME（Hint[2] + Name[]）
            } else {
                // 按名称导入：AddressOfData 指向 IMAGE_IMPORT_BY_NAME（Hint[2] + Name[]）
                // 低 32 位为 IMAGE_IMPORT_BY_NAME 结构的 RVA。
                DWORD nb_rva = static_cast<DWORD>(raw);
                // 结构至少 2 字节（Hint）+ NUL 结尾名称，先校验起始 2 字节在映像内。
                if (!rva_in_image(nt, nb_rva, sizeof(IMAGE_IMPORT_BY_NAME))) {
                    why = "IMAGE_IMPORT_BY_NAME outside image"; return false;
                }
                // Name 在结构偏移 2（跳过 2 字节 WORD Hint）。
                const char* sym = cstr_in_image(nb_rva + 2); // Name 在结构偏移 2
                // 未在映像内找到 NUL 结尾的符号名则拒绝。
                if (!sym) { why = "import symbol name not NUL-terminated"; return false; }
                // 以 ANSI 符号名解析函数地址。
                fn = GetProcAddress(h, sym);
            }
            // 解析失败保留 Win32 错误码并中止整个导入阶段。
            if (!fn) { last_error = GetLastError(); why = "GetProcAddress failed for an imported function"; return false; }
            // 把解析出的函数地址写入 FirstThunk(IAT) 对应槽位。
            iat[k].u1.Function = reinterpret_cast<ULONGLONG>(reinterpret_cast<uintptr_t>(fn));
            // 累计成功解析的函数数供日志输出。
            ++resolved;
        }
    }
    // 描述符数组耗尽仍未遇到 Name==0 终止项，按畸形导入表拒绝。
    why = "import directory not terminated"; return false;
}
```
条件：见卡头前提；本段另需依赖 DLL 可被正常 `LoadLibraryW` 加载；延迟导入（`IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT`）未实现。
检测/噪声：`LoadLibraryW` 加载的每个依赖 DLL 都会产生正常 Sysmon 7（ImageLoad）事件；目标 DLL 自身仍无 Sysmon 7 记录、不进入 PEB `Ldr` 模块链表。

### 14. x64 .pdata 异常表注册

本段 `register_pdata` 读取 `IMAGE_DIRECTORY_ENTRY_EXCEPTION`（下标 3），校验 `IMAGE_RUNTIME_FUNCTION_ENTRY`（12 字节）数组大小与边界、裁掉尾部全零哨兵项，并以 RVA 表形式调用 `RtlAddFunctionTable(tbl, count, base)` 在 `DllMain` 之前完成注册。输入为映像基址与 NT 头，输出为表指针与有效条目数；目录格式非法或注册失败返回 `false`（`E_VERIFY`，退出 3），导出缺失时记 `pdata.warn` 并继续但不保证 SEH/C++ 异常展开。

```cpp
// ReflectiveDllLoad.cpp 第 14/17 段：x64 .pdata 异常表注册
// x64 异常处理表 .pdata（IMAGE_DIRECTORY_ENTRY_EXCEPTION，下标 3）
// register_pdata：注册 x64 .pdata 动态函数表，必须在调用 DllMain 之前完成。输入映像基址 base、NT 头 nt，输出表指针 out 与裁掉尾部哨兵后的有效条目数 count、失败原因 why；返回 true 表示已注册或无需注册（无目录/导出缺失降级），目录大小或边界非法、RtlAddFunctionTable 失败返回 false（归 E_VERIFY/3）。
static bool register_pdata(uint8_t* base, const IMAGE_NT_HEADERS64& nt,
                           PRUNTIME_FUNCTION& out, DWORD& count, std::string& why) {
    // 先清空输出参数，保证失败/无目录路径下调用方不会使用旧值。
    out = nullptr; count = 0;
    // 取异常目录 RVA 与大小。
    DWORD rva = 0, sz = 0;
    // 无异常目录或大小为 0 时无需注册。
    if (!get_data_dir(nt, IMAGE_DIRECTORY_ENTRY_EXCEPTION, rva, sz) || sz == 0) return true;
    // 目录大小须为 IMAGE_RUNTIME_FUNCTION_ENTRY（12 字节）整数倍且落在映像内。
    if (sz % sizeof(IMAGE_RUNTIME_FUNCTION_ENTRY) != 0 || !rva_in_image(nt, rva, sz)) {
        why = "invalid .pdata directory size or bounds"; return false;
    }
    // 计算表项总数。
    count = sz / sizeof(IMAGE_RUNTIME_FUNCTION_ENTRY);
    // 定位映像内的 RUNTIME_FUNCTION 数组（表内字段均为相对基址的 RVA）。
    const IMAGE_RUNTIME_FUNCTION_ENTRY* e = reinterpret_cast<const IMAGE_RUNTIME_FUNCTION_ENTRY*>(base + rva);
    // 表尾通常有全零哨兵项，逐项裁掉 BeginAddress/EndAddress/UnwindData 全为 0 的尾部项。
    while (count > 0 && e[count - 1].BeginAddress == 0 &&
           e[count - 1].EndAddress == 0 && e[count - 1].UnwindData == 0) --count; // 裁掉尾部哨兵
    // 裁掉哨兵后没有有效表项则无需注册。
    if (count == 0) return true;
    // 按需动态解析 ntdll 的两个 .pdata 导出。
    resolve_pdata_api();
    // 导出缺失时记 WARN 并继续，但 DllMain 内 SEH/C++ 异常展开不再保证。
    if (!g_pfn_add) {
        // pdata.warn：仅告警，不改变退出码。
        log_line("WARN", "pdata.warn", 0, "RtlAddFunctionTable unavailable; SEH/C++ unwind in DllMain not guaranteed");
        // 清空输出并返回成功（降级）。
        out = nullptr; count = 0; return true;
    }
    // 表中 BeginAddress/EndAddress/UnwindData 都是 RVA，第三个参数给映像基址
    // 表指针即 base + rva，可直接作为 PRUNTIME_FUNCTION 传入。
    PRUNTIME_FUNCTION tbl = reinterpret_cast<PRUNTIME_FUNCTION>(base + rva);
    // 第三个参数为映像基址（DWORD64），ntdll 据此把 RVA 转成实际运行时地址。
    if (!g_pfn_add(tbl, count, static_cast<DWORD64>(reinterpret_cast<uintptr_t>(base)))) {
        // 注册失败返回原因，由 run_reflective 归 E_VERIFY（3）且不调用 DllMain。
        why = "RtlAddFunctionTable failed"; return false;
    }
    // 保存已注册表指针供 ImageGuard 在 VirtualFree 之前注销，返回成功。
    out = tbl; return true;
}
```
条件：见卡头前提；本段另需在调用 `DllMain` 之前完成注册；`ntdll.dll` 动态导出缺失时按 WARN 降级继续。
检测/噪声：`RtlAddFunctionTable` 可由 ETW-TI 在受保护会话下观测（Sysmon 标准事件无单独异常表事件），其调用栈落在私有内存是高价值线索；具体命中率**写卡时回填**。

### 15. DllMain 类型、RAII 清理守卫与 DLL 文件读取

本段定义 `DllMainFn` 签名与 `ImageGuard` 守卫：`cleanup` 按「注销 `.pdata` → 仅 ATTACH 返回 TRUE 时调 `DLL_PROCESS_DETACH` → 逆序 `FreeLibrary` → `VirtualFree(MEM_RELEASE)`」释放资源，析构静默调用；`read_dll` 通过 `read_utf8_file` 以 64 MiB 为上限读入 RAW 文件并拒绝空文件。输入为映像状态或 DLL 路径，输出为清理动作与字节缓冲；空文件或超限分别给出 `ERROR_FILE_TOO_LARGE`，由 `wmain` 分类退出。

```cpp
// ReflectiveDllLoad.cpp 第 15/17 段：DllMain 类型、RAII 清理守卫与 DLL 文件读取
// DllMainFn：手工映射 DLL 的入口签名 BOOL (WINAPI *)(HINSTANCE, DWORD, LPVOID)，与 Windows 动态加载约定一致（此处 lpvReserved 传 nullptr，区别于 sRDI 传 (LPVOID)1）。
using DllMainFn = BOOL (WINAPI *)(HINSTANCE, DWORD, LPVOID);
// RAII 清理守卫：注销 .pdata → 按 Windows 加载器语义调用 DETACH → 卸载依赖 → 释放映像
// ImageGuard：持有已分配映像基址、大小、入口 RVA、已注册表指针与依赖句柄栈的移动外 RAII 守卫。字段 active 表示是否已取得需回收的分配；attach_ok 表示 DllMain(DLL_PROCESS_ATTACH) 返回 TRUE。
struct ImageGuard {
    // base/size 为 VirtualAlloc 得到的连续映像；entry_rva 为入口 RVA（0 表示资源 DLL 无 DllMain）。
    uint8_t* base = nullptr; DWORD size = 0, entry_rva = 0;
    // pdata 为已注册的 RUNTIME_FUNCTION 表指针，需在 VirtualFree 之前注销。
    PRUNTIME_FUNCTION pdata = nullptr;
    // libs 保存 LoadLibraryW 成功加载的依赖 HMODULE，逆序释放。
    std::vector<HMODULE> libs;
    // attach_ok 控制是否调用 DETACH；active 保证 cleanup 幂等。
    bool attach_ok = false, active = false;
    // cleanup：按与加载相反的顺序回收资源。输入 log_events 控制是否输出 pdata.deleted/cleanup.done；无返回值且幂等，重复调用直接返回，不抛异常。
    void cleanup(bool log_events) {
        // 未激活（未分配映像或已清理）时直接返回。
        if (!active) return;
        // 先置 inactive，保证递归/重复调用不会二次释放。
        active = false;
        // 仅当 pdata 已注册且导出可用时注销异常表，必须在 VirtualFree 之前。
        if (pdata && g_pfn_delete) {
            // 调用 RtlDeleteFunctionTable 并清空指针。
            g_pfn_delete(pdata); pdata = nullptr;
            // 正常收尾路径记录 pdata.deleted（守卫析构路径不记录）。
            if (log_events) log_line("INFO", "pdata.deleted", 0, "RtlDeleteFunctionTable completed");
        }
        // 仅 ATTACH 返回 TRUE 时调 DETACH；FALSE 按 Ldrp 语义不调
        if (attach_ok && entry_rva && base) // 仅 ATTACH 返回 TRUE 时调 DETACH；FALSE 按 Ldrp 语义不调
            // 以映像基址作为 hinstDLL、DLL_PROCESS_DETACH 与 nullptr 调用入口。
            reinterpret_cast<DllMainFn>(base + entry_rva)(
                // 测试 DLL 应在 DETACH 中自行释放其资源。
                reinterpret_cast<HINSTANCE>(base), DLL_PROCESS_DETACH, nullptr);
        // 逆序 FreeLibrary 已加载依赖，匹配 LoadLibraryW 的引用计数顺序。
        for (auto it = libs.rbegin(); it != libs.rend(); ++it) FreeLibrary(*it);
        // 清空依赖句柄栈避免悬空句柄。
        libs.clear();
        // 释放整块 SizeOfImage 连续内存。
        if (base) {
            // MEM_RELEASE 时 dwSize 必须为 0；释放后立即清空 base。
            VirtualFree(base, 0, MEM_RELEASE); base = nullptr;
            // 正常收尾路径记录 cleanup.done。
            if (log_events) log_line("INFO", "cleanup.done", 0,
                // 日志说明 DETACH、依赖卸载与 VirtualFree 已完成，不含载荷内容。
                "DllMain(DLL_PROCESS_DETACH), dependency unload and VirtualFree completed");
        }
    }
    // 析构调用 cleanup(false)：异常/提前返回路径静默回收，不额外产生日志。
    ~ImageGuard() { cleanup(false); }
};
// 6. 读文件与执行链
// read_dll：把自备无害 DLL 的 RAW 字节读入向量。输入路径 path、输出 buf 与错误码 err；返回 true 表示读取成功且非空，失败时 err 透传 read_utf8_file 或为 ERROR_FILE_TOO_LARGE（空文件），由 wmain 分类退出。
static bool read_dll(const std::wstring& path, std::vector<uint8_t>& buf, DWORD& err) {
    // 先读入 std::string 字节缓冲，配置与 DLL 共用同一读取实现。
    std::string raw;
    // 以 64 MiB 为上限读文件，超限或 I/O 错误直接透传错误码。
    if (!read_utf8_file(path, MAX_DLL_BYTES, raw, err)) return false;
    // 空 DLL 无法包含 PE 头，合成 ERROR_FILE_TOO_LARGE 让调用方归为校验类失败。
    if (raw.empty()) { err = ERROR_FILE_TOO_LARGE; return false; }
    // 转为 uint8_t 向量供 PE 解析与逐节复制，清零 err 并返回成功。
    buf.assign(raw.begin(), raw.end()); err = 0; return true;
}
```
条件：见卡头前提；清理须在 `VirtualFree` 之前注销 `.pdata`，且 `DllMain` 返回 `FALSE` 时按 Windows 加载器语义不调用 `DLL_PROCESS_DETACH`。
检测/噪声：`FreeLibrary` 产生依赖模块卸载记录；`VirtualFree` 与 `DllMain(DLL_PROCESS_DETACH)` 属本进程私有内存活动，无独立 Sysmon 事件，`cleanup.done` 为本程序自产日志。

### 16. 反射加载主流程 run_reflective

本段按严格顺序执行映射：`VirtualAlloc(SizeOfImage, MEM_RESERVE|MEM_COMMIT, PAGE_READWRITE)`（先试首选 `ImageBase`，失败回退任意地址）→ 复制 `SizeOfHeaders` 与逐节 RAW 并清零 BSS → `apply_relocations` → `resolve_imports` 填充 IAT → 逐节 `VirtualProtect` 与头只读 + `FlushInstructionCache` → `register_pdata` → `DllMain(DLL_PROCESS_ATTACH, nullptr)` → `ImageGuard::cleanup` 正常收尾。输入为已校验 RAW 字节与 `PeInfo`，返回 0 表示完成；重定位/导入/`.pdata`/入口越界或 `DllMain` 返回 `FALSE` 归 3 或 2，权限类归 4，其余分配/保护失败归 2，所有失败由守卫回收资源。

```cpp
// ReflectiveDllLoad.cpp 第 16/17 段：反射加载主流程 run_reflective
// run_reflective：本进程反射加载主流程。输入已通过 validate_pe 的 RAW 字节 file 与 PeInfo pe；成功返回 0，权限拒绝返回 4（E_PERM），重定位/导入/`.pdata`/入口越界等结构校验失败返回 3（E_VERIFY），分配、保护或 DllMain 返回 FALSE 等运行期失败返回 2（E_INTERNAL）；所有失败由 ImageGuard 回收已分配资源。
static int run_reflective(const std::vector<uint8_t>& file, const PeInfo& pe) {
    // 取出已校验的 NT 头，后续各阶段均以其字段为映像布局依据。
    const IMAGE_NT_HEADERS64& nt = *pe.nt;
    // 守卫在栈上构造：任何后续 return 都会触发析构完成清理。
    ImageGuard g;
    // 登记映像总大小（SizeOfImage），供分配与日志使用。
    g.size = nt.OptionalHeader.SizeOfImage;
    // 登记入口 RVA（AddressOfEntryPoint），0 表示无 DllMain。
    g.entry_rva = nt.OptionalHeader.AddressOfEntryPoint;
    std::string why; char buf[160] = {};
    // (1) 按 SizeOfImage 一次分配连续 RW 内存；首选 ImageBase 失败则任取地址
    // 先尝试在 OptionalHeader.ImageBase 分配整块 SizeOfImage；MEM_RESERVE|MEM_COMMIT 一次保留并提交，PAGE_READWRITE 避免长时间存在 RWX 私有页。
    uint8_t* mem = static_cast<uint8_t*>(VirtualAlloc(
        reinterpret_cast<LPVOID>(static_cast<uintptr_t>(nt.OptionalHeader.ImageBase)),
        g.size, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE));
    // 首选基址被占用或不可用时以 nullptr 任取地址，后续通过重定位修正 delta。
    if (!mem) mem = static_cast<uint8_t*>(VirtualAlloc(nullptr, g.size, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE));
    // 两次分配均失败：记录 GetLastError 并按权限/内部错误分类返回。
    if (!mem) {
        DWORD e = GetLastError();
        // image.alloc 失败事件：rc 与短码由 rc_from_win32/short_from_win32 决定。
        log_fail(rc_from_win32(e), short_from_win32(e), "image.alloc", "VirtualAlloc(SizeOfImage) failed", e);
        // 分配失败无需守卫清理，直接返回对应退出码。
        return rc_from_win32(e);
    }
    // 登记分配基址并激活守卫；自此失败路径由 ImageGuard 统一 VirtualFree。
    g.base = mem; g.active = true;
    // delta = 实际基址 - 首选 ImageBase，供重定位与日志使用。
    uint64_t delta = reinterpret_cast<uintptr_t>(mem) - static_cast<uint64_t>(nt.OptionalHeader.ImageBase);
    std::snprintf(buf, sizeof(buf), "mapped at base=0x%016llx delta=0x%llx size=0x%x",
                  static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(mem)), static_cast<unsigned long long>(delta), g.size);
    log_line("INFO", "image.alloc", 0, buf);
    // (2) 复制 PE 头（SizeOfHeaders 字节）
    // 先把文件前 SizeOfHeaders 字节复制到映像起始处（覆盖 DOS/NT 头与节表）。
    std::memcpy(mem, file.data(), nt.OptionalHeader.SizeOfHeaders);
    // (3) 逐节按 VirtualAddress/PointerToRawData/SizeOfRawData 复制，并清零 BSS 尾部
    // 逐节复制已初始化数据并处理未初始化 BSS。
    for (WORD i = 0; i < nt.FileHeader.NumberOfSections; ++i) {
        const IMAGE_SECTION_HEADER& s = pe.sec[i];
        // VirtualSize 为 0 时以 SizeOfRawData 作为虚拟长度。
        DWORD vsz = s.Misc.VirtualSize ? s.Misc.VirtualSize : s.SizeOfRawData;
        // 节内存跨度按节对齐向上取整；copied 记录本节实际复制字节数。
        DWORD span = align_up_dw(vsz, pe.sec_align), copied = 0;
        if (span == 0) continue;
        // SizeOfRawData > 0 时先拷贝已初始化部分。
        if (s.SizeOfRawData > 0) {
            // 复制长度取 SizeOfRawData 与 span 的较小值，不越过虚拟跨度。
            copied = (std::min)(s.SizeOfRawData, span); // 不越过虚拟跨度
            std::memcpy(mem + s.VirtualAddress, file.data() + s.PointerToRawData, copied);
        }
        // .bss 尾部清零：VirtualAlloc 已清零，显式 memset 防止内存复用假设
        // 未复制的 BSS 与对齐尾部显式清零，避免复用内存中残留旧字节。
        if (copied < span) std::memset(mem + s.VirtualAddress + copied, 0, span - copied);
    }
    // image.copied：头与全部节已复制且 BSS 已清零。
    log_line("INFO", "image.copied", 0, "headers and all sections copied; BSS zeroed");
    // (4) 重定位：必须在节复制之后，否则补丁会被节数据覆盖
    int relocs = 0;
    // 应用重定位；失败记 reloc.done ERROR 并归 E_VERIFY（3），由守卫释放映像。
    if (!apply_relocations(mem, nt, why, relocs)) { log_fail(3, "E_VERIFY", "reloc.done", "relocation failed: " + why); return 3; }
    // 格式化已修正条目数与 delta。
    std::snprintf(buf, sizeof(buf), "relocations applied: %d entries delta=0x%llx", relocs, static_cast<unsigned long long>(delta));
    log_line("INFO", "reloc.done", 0, buf);
    // (5) 导入解析：LoadLibraryW + GetProcAddress（含按序号导入），填充 IAT
    // ioerr 保存依赖加载/函数解析的 Win32 错误码；imports 累计解析函数数。
    DWORD ioerr = 0; int imports = 0;
    // 解析导入表并把 LoadLibraryW 的 HMODULE 压入 g.libs。
    if (!resolve_imports(mem, nt, g.libs, why, ioerr, imports)) {
        // 权限类错误（ERROR_ACCESS_DENIED/ERROR_PRIVILEGE_NOT_HELD）归 4，其余归 3。
        int rc = is_perm_err(ioerr) ? 4 : 3;
        // import.loaded 失败事件：按 rc 选 E_PERM 或 E_VERIFY，附 Win32 错误码。
        log_fail(rc, rc == 4 ? "E_PERM" : "E_VERIFY", "import.loaded", "import resolution failed: " + why, ioerr);
        // 导入失败返回，守卫逆序卸载 g.libs 中已加载依赖并释放映像。
        return rc;
    }
    std::snprintf(buf, sizeof(buf), "IAT resolved: %d functions, %zu dependency modules", imports, g.libs.size());
    log_line("INFO", "import.loaded", 0, buf);
    // (6) 逐节恢复保护并刷指令缓存；头区域置为只读
    // 按节恢复最终保护，替代初始 PAGE_READWRITE。
    for (WORD i = 0; i < nt.FileHeader.NumberOfSections; ++i) {
        const IMAGE_SECTION_HEADER& s = pe.sec[i];
        // 虚拟长度按 VirtualSize 与 SizeOfRawData 取大者。
        DWORD vsz = s.Misc.VirtualSize ? s.Misc.VirtualSize : s.SizeOfRawData;
        // 跨度按节对齐向上取整；oldp 接收旧保护值。
        DWORD span = align_up_dw(vsz, pe.sec_align), oldp = 0;
        if (span == 0) continue;
        // protect_from_chars 按节 R/W/X 与 NOT_CACHED 映射到 PAGE_*，VirtualProtect 按整页生效。
        if (!VirtualProtect(mem + s.VirtualAddress, span, protect_from_chars(s.Characteristics), &oldp)) {
            DWORD e = GetLastError();
            // protect.done 失败事件：按权限/内部错误分类。
            log_fail(rc_from_win32(e), short_from_win32(e), "protect.done", "VirtualProtect(section) failed", e);
            return rc_from_win32(e);
        }
    }
    // 单独把 PE 头区域降权为 PAGE_READONLY（oldp 不再恢复）。
    DWORD oldp = 0;
    // 头跨度按系统页大小向上取整，匹配 VirtualProtect 的整页粒度。
    if (!VirtualProtect(mem, align_up_dw(nt.OptionalHeader.SizeOfHeaders, pe.page_size), PAGE_READONLY, &oldp))
        // 头只读失败仅记 WARN 并继续，节保护已生效；属可恢复降级。
        log_line("WARN", "protect.done", 0, "header PAGE_READONLY failed; continuing");
    // 刷新当前进程指令缓存（GetCurrentProcess, nullptr, 0 表示全进程），避免执行旧指令缓存。
    FlushInstructionCache(GetCurrentProcess(), nullptr, 0);
    log_line("INFO", "protect.done", 0, "section protections restored and instruction cache flushed");
    // (7) 注册 .pdata 异常表，必须在 DllMain 之前
    DWORD pdata_count = 0;
    // 注册失败记 pdata.added ERROR 并归 E_VERIFY（3），不调用 DllMain。
    if (!register_pdata(mem, nt, g.pdata, pdata_count, why)) { log_fail(3, "E_VERIFY", "pdata.added", "pdata registration failed: " + why); return 3; }
    // 仅当 .pdata 实际注册（g.pdata 非空）时输出条目数。
    if (g.pdata) {
        std::snprintf(buf, sizeof(buf), "RtlAddFunctionTable registered %lu entries", static_cast<unsigned long>(pdata_count));
        // pdata.added 成功事件；无 .pdata 或导出缺失时不产生此事件。
        log_line("INFO", "pdata.added", 0, buf);
    }
    // (8) 调用 DllMain(DLL_PROCESS_ATTACH)，第三参数按动态加载约定传 nullptr
    // 入口 RVA 为 0 的资源 DLL 跳过 DllMain 调用。
    if (g.entry_rva != 0) {
        // 入口 RVA 必须落在 SizeOfImage 内，否则归 E_VERIFY（3）。
        if (!rva_in_image(nt, g.entry_rva, 1)) { log_fail(3, "E_VERIFY", "dllmain.attach", "AddressOfEntryPoint outside image"); return 3; }
        // 以 (HINSTANCE)base、DLL_PROCESS_ATTACH、nullptr 调用入口，记录返回值到 attach_ok。
        g.attach_ok = reinterpret_cast<DllMainFn>(mem + g.entry_rva)(
            // 第三参数按动态加载约定传 nullptr（sRDI 传 (LPVOID)1 含义不同）。
            reinterpret_cast<HINSTANCE>(mem), DLL_PROCESS_ATTACH, nullptr) != FALSE;
        std::snprintf(buf, sizeof(buf), "DllMain(DLL_PROCESS_ATTACH) returned %s: base=0x%016llx entry=0x%016llx",
                      g.attach_ok ? "TRUE" : "FALSE",
                      static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(mem)),
                      static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(mem + g.entry_rva)));
        // 返回 TRUE：记录 dllmain.attach 成功事件。
        if (g.attach_ok) log_line("INFO", "dllmain.attach", 0, buf);
        // 返回 FALSE：按 Windows 加载器语义不调用 DETACH；记 dllmain.fail（E_VERIFY 描述）并手动清理后返回 2。
        else { log_line("ERROR", "dllmain.fail", 2, buf, "E_VERIFY"); g.cleanup(false); return 2; }
    // AddressOfEntryPoint==0：无 DllMain 可调用。
    } else {
        std::snprintf(buf, sizeof(buf), "no DllMain entry (AddressOfEntryPoint=0), base=0x%016llx",
                      static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(mem)));
        log_line("INFO", "dllmain.attach", 0, buf);
    }
    // (9) 正常收尾：DETACH、注销 .pdata、卸载依赖、释放整块内存；随后返回 0
    g.cleanup(true); return 0; // (9) 正常收尾：DETACH、注销 .pdata、卸载依赖、释放整块内存
}
```
条件：见卡头前提；本段仅在 `--lab-ack` 之后进入，载荷须位于自备无害 x64 DLL；起始保护用 `PAGE_READWRITE` 而非 RWX，待所有写入完成后再按节降权。
检测/噪声：产生 `VirtualAlloc(SizeOfImage, PAGE_READWRITE)`、逐节写入、`VirtualProtect` 保护变更、`FlushInstructionCache`、`LoadLibraryW` 依赖加载（Sysmon 7）、`RtlAddFunctionTable`（若有 `.pdata`）与手动 `DllMain` 调用；目标 DLL 自身无 Sysmon 7 事件、不在 PEB 模块列表；ACG/HVCI/CFG/CET 与 EDR 实际拦截结果**写卡时回填**。

### 17. 程序入口 wmain、自检分派与异常兜底

本段 `wmain` 设置控制台 UTF-8 输出，依次调用 `parse_cli`、`resolve_config`、`read_dll`、`validate_pe`，输出 `config.loaded`/`dll.read`/`pe.verified`；`--help` 打印用法退出 0，`--selftest` 记 `selftest.ok` 退出 0，正式执行前强制检查 `--lab-ack`，最后调用 `run_reflective` 并用 try/catch 兜底未捕获异常。配置/参数/读文件/PE 校验失败按 1/2/3/4 退出，`DllMain` 与清理由 `run_reflective` 内的守卫负责。

```cpp
// ReflectiveDllLoad.cpp 第 17/17 段：程序入口 wmain、自检分派与异常兜底
// wmain：程序入口。设置控制台 UTF-8 输出，合并配置 → 读取 DLL → 校验 PE → 自检/靶场确认分派 → 反射加载。输入宽字符 argc/argv；--help 打印用法后返回 0，--selftest 成功返回 0，配置/读取/PE 校验失败返回 1/2/3/4，反射加载返回 run_reflective 的结果，未捕获异常兜底为 2（E_INTERNAL）。
int wmain(int argc, wchar_t** argv) {
    // 让 stderr 的 UTF-8 JSON Lines 在 Windows 控制台正确显示。
    SetConsoleOutputCP(CP_UTF8); // 让 stderr 的 UTF-8 JSON Lines 在控制台正确显示
    // 命令行选项、失败原因与错误短码缓冲。
    Cli cli; std::string why, err;
    // 第一步：解析命令行（未知参数/缺值/空值归 1）。
    int rc = parse_cli(argc, argv, cli, why);
    // 参数不合法：写 fatal ERROR 日志并返回 1（E_ARG）。
    if (rc != 0) { log_fail(rc, "E_ARG", "fatal", why); return rc; }
    // --help：打印选项用法到 stderr 后退出 0，不合并配置、不读文件。
    if (cli.help) { std::fputs(
        // 用法文本列出本卡自有选项与 D02 占位符参数。
        "ReflectiveDllLoad (R-C2X-28): [--dll <DLL_PATH>] [--config <CONFIG_FILE>] "
        "[--log-level DEBUG|INFO|WARN|ERROR] [--lab-ack] [--selftest]\n", stderr); return 0; }
    // Opt 保存合并后的 DLL 路径与数值日志级别。
    Opt opt;
    // 第二步：四层配置合并与路径/级别校验。
    rc = resolve_config(cli, opt, why, err);
    // 合并失败：透传返回的 1/3/4 并写 fatal 日志。
    if (rc != 0) { log_fail(rc, err.c_str(), "fatal", why); return rc; }
    // config.loaded：仅记录合并后的级别名，不打印配置原文。
    log_line("INFO", "config.loaded", 0, "config loaded: log_level=" + std::string(level_name(opt.log_level)));
    // 第三步：读取自备 DLL 的 RAW 字节。
    std::vector<uint8_t> file; DWORD ioerr = 0;
    // read_dll 以 64 MiB 为上限读取文件。
    if (!read_dll(opt.dll, file, ioerr)) {
        // 区分文件/路径不存在与其他 I/O 或超限错误。
        bool nf = (ioerr == ERROR_FILE_NOT_FOUND || ioerr == ERROR_PATH_NOT_FOUND);
        // 不存在归 1（E_NOT_FOUND），其余按 Win32 错误分类为 4 或 2。
        rc = nf ? 1 : rc_from_win32(ioerr);
        // dll.read 失败事件：含 UTF-8 路径与 Win32 错误码。
        log_fail(rc, nf ? "E_NOT_FOUND" : short_from_win32(ioerr),
                 "dll.read", "read DLL failed: " + utf8_from_wide(opt.dll), ioerr);
        // 读文件失败直接返回，不进入 PE 校验或内存分配。
        return rc;
    }
    // dll.read 成功事件：bytes 记录 RAW 字节数，不写 DLL 内容。
    log_line("INFO", "dll.read", 0, "DLL raw bytes loaded", nullptr, static_cast<long long>(file.size()));
    // PeInfo 保存只读头/节表指针；info 缓冲用于格式化 PE 摘要。
    PeInfo pe; char info[160] = {};
    // 第四步：只读校验 DOS/NT 头、对齐、节表与数据目录；失败归 E_VERIFY（3）。
    if (!validate_pe(file, pe, why)) { log_fail(3, "E_VERIFY", "pe.verified", "PE validation failed: " + why); return 3; }
    // 格式化 SizeOfImage、节数与入口 RVA 摘要。
    std::snprintf(info, sizeof(info), "PE32+ AMD64 verified: size_of_image=0x%x sections=%u entry_rva=0x%x",
                  pe.nt->OptionalHeader.SizeOfImage, pe.nt->FileHeader.NumberOfSections,
                  pe.nt->OptionalHeader.AddressOfEntryPoint);
    // pe.verified 成功事件：附带 RAW 字节数。
    log_line("INFO", "pe.verified", 0, info, nullptr, static_cast<long long>(file.size()));
    // --selftest：仅配置、文件与 PE 头校验通过即结束，不分配内存、不加载依赖、不调用 DllMain。
    if (cli.selftest) {
        // selftest.ok：明确声明未分配内存、未加载 DLL。
        log_line("INFO", "selftest.ok", 0, "selftest passed: config, file and PE header verified; no memory allocated, no DLL loaded");
        return 0;
    }
    // 正式执行前必须显式传 --lab-ack 确认隔离靶场授权，否则归 E_ARG（1）。
    if (!cli.lab_ack) { log_fail(1, "E_ARG", "lab.ack", "explicit --lab-ack required for isolated lab execution"); return 1; }
    // lab.ack：记录授权确认事件。
    log_line("INFO", "lab.ack", 0, "isolated lab authorization acknowledged");
    // 第五步：进入反射加载主流程，返回其退出码 0/2/3/4。
    try { return run_reflective(file, pe); }
    // 标准异常兜底：记 fatal 并归 E_INTERNAL（2），资源已由 ImageGuard 析构回收。
    catch (const std::exception& ex) { log_fail(2, "E_INTERNAL", "fatal", std::string("unexpected exception: ") + ex.what()); return 2; }
    // 非标准异常兜底：不输出异常内容，同样归 E_INTERNAL（2）。
    catch (...) { log_fail(2, "E_INTERNAL", "fatal", "unexpected non-standard exception"); return 2; }
}
```
条件：见卡头前提；本段另需 `stderr` 可写；正式执行映射必须显式传 `--lab-ack`，`--selftest` 不分配内存、不加载依赖、不调用 `DllMain`。
检测/噪声：进程启动会产生 Sysmon 1/4688（命令行含 `--dll`/`--lab-ack` 等参数）；`--help` 与参数/自检分支不进入反射加载，只有 `lab.ack` 通过后才产生可执行内存与依赖加载事件。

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
