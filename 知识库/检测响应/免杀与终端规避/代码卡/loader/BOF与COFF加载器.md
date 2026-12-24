# BOF/COFF 内存加载器（R-C2X-41）
语言/运行时：C++17（MSVC x64；仅 Windows SDK） ｜ 平台与架构：Windows 10/11 x64（AMD64；仅当前进程） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 17.x 工具集） ｜ 前提与权限：已授权隔离靶场或自有测试虚拟机；当前用户权限；输入为自写或公开许可的无害 x64 COFF 对象（`.obj`），不跨进程、不需管理员、不写系统目录 ｜ 动作：读 COFF 对象 → 校验 `IMAGE_FILE_HEADER`/节表/符号表/字符串表 → 按各节对齐分配连续内存并复制节数据与 BSS 清零 → 处理 AMD64 重定位并绑定 Beacon API 函数指针表与外部符号 → 解析 `IMAGE_IMPORT_DESCRIPTOR` 按 DLL 名 `LoadLibraryW` 与按名称/序号 `GetProcAddress` → 按节特征切换内存保护并刷指令缓存 → 计算 `go` 入口并调用 → 清零与异常清理；`--selftest` 只校验头与重定位表不执行入口 ｜ 占位符：`<COFF_OBJECT>`、`<ENTRY_SYMBOL>`、`<ARG_HEX>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对
## 用途与边界
本卡给出 R-C2X-41 的完整可编译 C++17 单文件 BOF/COFF 内存加载器，源文件保存为 `BofCoffLoader.cpp`（UTF-8 无 BOM），只依赖 Windows SDK 头文件与 `kernel32.lib`，不依赖自定义头文件。输入 `<COFF_OBJECT>` 是自写或公开许可的无害 AMD64 COFF 对象文件，典型最小 BOF 只调用 `BeaconPrintf`/`BeaconOutput` 输出一行可控文本；不提供真实恶意 BOF，不提交 `.o`、`.obj` 或编译产物。
加载器在**当前进程**内完成节复制、重定位、导入解析与入口调用，不调用 `LoadLibraryW(<COFF_OBJECT>)`，不把 COFF 对象当作 PE 映像映射，也不执行远程进程注入。Beacon 自定义 API 由本加载器以函数指针表提供，BOF 通过外部符号引用它们；输出进入加载器内部的输出缓冲，日志只记输出长度不记内容。
配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，短码取 D02 第 5.2 节取值。卡头、代码单元、构建/校验与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md) 的「代码卡」一节；注释写法按 [写作规范](../../../../../项目文档/写作规范.md)。`<COFF_OBJECT>`、`<ENTRY_SYMBOL>`、`<ARG_HEX>` 为本卡新增占位符，尚未登记 D02 第 2 节与 D18 术语表，**写卡时回填**。

安全边界与证据状态：仅在已授权隔离靶场、自有测试虚拟机或自有测试进程运行；执行映射前必须显式传 `--lab-ack`，拒绝位于 `System32`/`SysWOW64`/Windows 目录的对象文件，导入 DLL 名限定为系统库白名单且不允许路径分隔符。`--selftest` 只合并配置、读文件并校验 COFF 头/节表/符号表/字符串表/重定位表与外部符号名的可分类性，不分配可执行内存、不调用 `LoadLibraryW`/`GetProcAddress`、不执行入口。证据状态为「文档核对」：静态撰写与核对，未编译、未运行、未采集 Sysmon/ETW/EDR 事件；ACG（`ProcessDynamicCodePolicy`）、HVCI、CFG/CET 与第三方 EDR 的拦截结果、规则命中率与误报基线均**写卡时回填**。
## 调用链关键约定与易错点
清单行调用链：`读取 COFF 对象 → 解析符号表与节表 → VirtualAlloc 内存分配并复制各节 → 处理重定位 → 解析导入（Beacon/KERNEL32）→ 计算入口并调用`。以下逐项给出字段与顺序约束。
1. **`IMAGE_FILE_HEADER`（20 字节，文件偏移 0）**：`Machine` 必须为 `IMAGE_FILE_MACHINE_AMD64`（`0x8664`），与加载器位宽一致；`NumberOfSections` 为节数（本卡限制 1–96）；`SizeOfOptionalHeader` 必须为 **0**，这是 COFF 对象与 PE 映像的分界（PE 映像此处为 240 字节的 `IMAGE_OPTIONAL_HEADER64`，且文件以 `MZ` 开头）；`PointerToSymbolTable` 为符号表文件偏移，`NumberOfSymbols` 为符号记录总数（含辅助符号）。节表紧随文件头，起点固定 `20 + SizeOfOptionalHeader`，即偏移 20，每项 40 字节。任何 `偏移 + 数量 * 记录长度` 超过文件长度都必须按 `E_VERIFY` 拒绝，不能用未校验的指针直接解引用。
2. **`IMAGE_SECTION_HEADER`（40 字节）**：`Name[8]` 为节名（`.text`/`.rdata`/`.data`/`.bss`）；`VirtualSize`（+0x08）在 COFF 对象中通常为 0，PE 映像中才是虚拟长度；`VirtualAddress`（+0x0C）在 COFF 对象中通常为 0，**不是**可用来定位的内存 RVA；`SizeOfRawData`（+0x10）为该节在文件中的已初始化字节数；`PointerToRawData`（+0x14）为文件偏移；`PointerToRelocations`（+0x20）与 `NumberOfRelocations`（+0x28，WORD）给出 10 字节重定位记录数组；`Characteristics`（+0x2C）给出 `IMAGE_SCN_CNT_CODE`/`IMAGE_SCN_CNT_UNINITIALIZED_DATA` 与 `IMAGE_SCN_MEM_EXECUTE|READ|WRITE` 等标志。判断已初始化数据长度以 `SizeOfRawData` 为准，判断虚拟跨度用 `max(VirtualSize, SizeOfRawData)`，两者混用会越界读文件或漏掉 BSS。
3. **按各节对齐分配连续内存、复制与 BSS 清零**：COFF 对象没有 `SizeOfImage`，本卡对每节计算 `span = align_up(max(VirtualSize, SizeOfRawData), 0x1000)`，累加为总长后调用一次 `VirtualAlloc(nullptr, total, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)` 得到连续区域，各节基址为 `regionBase + 本节之前各 span 之和`。每节从 `file + PointerToRawData` 复制 `SizeOfRawData` 字节，再把 `[SizeOfRawData, span)` 显式清零（未初始化 BSS 与页对齐尾部）；`VirtualAlloc` 新页本已清零，显式 `memset` 防止内存复用残留。连续按页对齐布局保证跨节引用与 `ADDR32NB` 有确定原点，也允许后续按节 `VirtualProtect` 而不共享页；上游 COFFLoader 采用逐节独立 `VirtualAlloc(PAGE_EXECUTE_READWRITE)`，内存形态不同，见 [COFFLoader-BOF 加载与重定位](../../../内存与执行环境/进程注入家族/拆解注释/COFFLoader-BOF加载与重定位.md)。
4. **AMD64 重定位记录与运算**：每条记录 10 字节：`VirtualAddress`（+0x00，重定位点在本节内的字节偏移）、`SymbolTableIndex`（+0x04，目标符号下标）、`Type`（+0x08）。本卡处理 `IMAGE_REL_AMD64_ADDR64`（`0x0001`，8 字节 `*(uint64_t*)site += target`）、`IMAGE_REL_AMD64_ADDR32`（`0x0002`，4 字节加 target 并检 32 位截断）、`IMAGE_REL_AMD64_ADDR32NB`（`0x0003`，`target - regionBase + addend`，因 COFF 对象无映像基址，本卡以连续区域基址作原点）、`IMAGE_REL_AMD64_REL32`（`0x0004`）与 `IMAGE_REL_AMD64_REL32_1`–`REL32_5`（`0x0005`–`0x0009`，`target - (site + 4 + n) + addend`，检有符号 32 位范围）；`ABSOLUTE`（`0x0000`）为空操作；`SECTION`/`SECREL`/`SECREL7`/`TOKEN`/`SREL32`/`PAIR`/`SSPAN32` 显式报错而非静默跳过。`addend` 是重定位点原有值（链接器约定通常为 0）。先做重定位再解析导入，因为导入描述符中的 `Name`/`FirstThunk` 字段本身可能带重定位。
5. **符号表 18 字节与 STRING 表短/长名**：符号表自 `PointerToSymbolTable` 起，每主记录 18 字节，后跟 `NumberOfAuxSymbols` 条辅助记录；遍历符号时必须按 `1 + NumberOfAuxSymbols` 步进。字符串表紧跟符号表末尾（`PointerToSymbolTable + NumberOfSymbols * 18`），前 4 字节为小端总长度（含这 4 字节，最小 4）。短名：`Name[0] != 0`，取 8 字节内联名，第 8 字节可能为 NUL 或无 NUL，需复制到 9 字节缓冲补 `'\0'`；长名：`Name[0..3]` 全 0，`Name[4..7]` 为字符串表内偏移，从该偏移读到 NUL 且不得越过字符串表边界。
6. **外部符号、`IMAGE_IMPORT_DESCRIPTOR` 与 Beacon 自定义 API 绑定**：已定义符号（`SectionNumber > 0`）目标为 `secBase[SectionNumber - 1] + Value`；未定义外部符号（`SectionNumber == 0 && Value == 0`）按三类解析：(a) 去掉 `__imp_` 前缀后精确匹配 Beacon API 函数指针表；(b) `lib$func@N`（如 `KERNEL32$Sleep@4`）拆分库名与函数名；(c) 其余 `__imp_*` 尝试从 `KERNEL32.dll` 取址。另扫描数据节中的 `IMAGE_IMPORT_DESCRIPTOR`（20 字节，以全零项终止；在 COFF 对象中 `Name`/`OriginalFirstThunk`/`FirstThunk` 解释为**本节内偏移**，不是 PE RVA），按 DLL 名经 `MultiByteToWideChar` 后 `LoadLibraryW`，遍历 `OriginalFirstThunk`（为 0 时退回 `FirstThunk`）：`IMAGE_SNAP_BY_ORDINAL64` 置位则 `GetProcAddress(h, MAKEINTRESOURCEA(IMAGE_ORDINAL64(...)))` 按序号取址，否则读取 `IMAGE_IMPORT_BY_NAME`（2 字节 `Hint` + ANSI 函数名）按名称取址，结果写入 `FirstThunk` 对应槽位；所有 `HMODULE` 记录并在清理时逆序 `FreeLibrary`。**签名一致性**：`BeaconPrintf(int, char*, ...)`、`BeaconOutput(int, char*, int)`、`BeaconDataParse(datap*, char*, int)`、`BeaconDataInt`/`BeaconDataShort`/`BeaconDataLength`/`BeaconDataExtract`、`BeaconFormat*`、`BeaconIsAdmin`/`BeaconUseToken`/`BeaconRevertToken`、`toWideChar`、`BeaconGetOutputData` 由加载器实现并与上游 `beacon.h` 签名逐项一致（x64 下 `__cdecl`/`__stdcall` 统一为 RCX/RDX/R8/R9 与栈对齐 16 字节）；若 BOF 用不同签名声明或结构体 `datap`/`formatp` 布局不一致，调用会因栈失衡或野指针直接崩溃。x64 BOF 使用 `__try` 时还会引用 `__C_specific_handler`，本卡从 `ntdll.dll` 动态取址。
7. **入口 `go` 的调用约定与返回**：在符号表主记录中查找名为 `<ENTRY_SYMBOL>`（默认 `go`）的已定义符号，入口地址为 `secBase[SectionNumber - 1] + Value`，按 `void go(char* argumentdata, int argumentSize)` 调用（x64：RCX 为参数字节缓冲指针，RDX 为长度）。参数不是 NUL 结尾字符串，而是 Beacon 打包格式，由 BOF 内 `BeaconDataParse` 解析；`--arg-hex` 提供十六进制字节。函数为 `void` 返回，加载器无法从返回值判断 BOF 逻辑成败，只能依靠 `BeaconOutput` 输出；入口所在节须具备 `IMAGE_SCN_MEM_EXECUTE`。BOF 内部起的后台线程或回调在 `LoaderGuard` 释放节内存后会访问已释放内存，BOF 须自行同步等待。
8. **与反射 DLL 加载的差别**：反射 DLL 加载输入是完整 PE32+ 映像，按 `OptionalHeader.SizeOfImage` 一次映射，处理 `IMAGE_DIRECTORY_ENTRY_BASERELOC` 与 `IMAGE_DIRECTORY_ENTRY_IMPORT`，注册 `.pdata` 并调用 `DllMain(DLL_PROCESS_ATTACH)`；BOF/COFF 加载输入是未链接的 COFF `.obj`，无 DOS/PE 头、无可选头、无 `SizeOfImage`、无 `DllMain`、无 PE 基址重定位目录，重定位靠 10 字节 COFF 记录，外部符号靠符号表和 Beacon 函数指针表。两者共同点是手工分配私有可执行内存、不进入 PEB `Ldr` 模块链表、Sysmon 7 不产生主体模块加载事件；对照 [反射式 DLL 加载（R-C2X-28）](../注入/反射式DLL加载.md)。
9. **`--selftest` 的边界**：只做配置合并、文件读取、`validate_coff`（头、节表、符号表、字符串表、重定位表边界与类型、外部符号名可分类性）与日志 `selftest.ok`；不调用 `VirtualAlloc`、不复制节、不 `LoadLibraryW`/`GetProcAddress`、不调用入口。它验证的是输入结构与静态约束，不证明 BOF 逻辑或运行时环境可用。
## 配置占位符与日志
占位符按 D02 第 2 节与第 6 节四层注入；`--coff`、`--entry`、`--arg-hex`、`--log-level`、`--config` 为命令行选项名，`--selftest`、`--lab-ack`、`--help` 只从命令行读取，不设环境变量与 JSON 字段。`<COFF_OBJECT>`、`<ENTRY_SYMBOL>`、`<ARG_HEX>` 为本卡占位符，待登记 D02 第 2 节后同步 D18。
| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<COFF_OBJECT>` | path，默认 `./lab/demo.o`（相对当前工作目录，路径 ≤260 字符，文件 ≤16 MiB） | `coff_object` | `CSKF_COFF_OBJECT` | `CSKF_COFF_OBJECT_DEFAULT` | `--coff` | 自写或公开许可的无害 AMD64 COFF 对象路径 |
| `<ENTRY_SYMBOL>` | string，默认 `go`；`[A-Za-z_][A-Za-z0-9_@$]*`，≤128 字符 | `entry_symbol` | `CSKF_ENTRY_SYMBOL` | `CSKF_ENTRY_SYMBOL_DEFAULT` | `--entry` | COFF 符号表中的入口函数名 |
| `<ARG_HEX>` | string，默认 `""`；偶数位十六进制，解码后 ≤64 KiB | `arg_hex` | `CSKF_ARG_HEX` | `CSKF_ARG_HEX_DEFAULT` | `--arg-hex` | 传给入口的打包参数字节 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置，≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` 日志过滤级别 |

隔离靶场用的 `cskf.json` 示例（仅本卡字段，`coff_object` 指向自备无害对象文件）：

```json
{
  "coff_object": "./lab/demo.o",
  "entry_symbol": "go",
  "arg_hex": "",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据与主机信息，测试后删除，不提交入库；源码用 `wmain` 读取宽字符路径，JSON 按 UTF-8 解析后转宽字符。
检测/噪声：读取配置本身不产生目标侧改动；配置内容不写入日志，未知字段只在 `WARN` 级别记一次计数告警 `config.unknown`，不打印字段值。
优先级示例：`--coff <路径A>` 覆盖 `CSKF_COFF_OBJECT=<路径B>`，后者覆盖 JSON 的 `coff_object`，再回退 `CSKF_COFF_OBJECT_DEFAULT`。`--log-level TRACE` 退出 1（`E_ARG`）；`CSKF_LOG_LEVEL=TRACE` 退出 3（`E_VERIFY`）；显式 `--config` 指向不存在的文件退出 1（`E_ARG`）。编译宏示例（cmd.exe）：`cl /nologo /EHsc /std:c++17 /utf-8 /DCSKF_COFF_OBJECT_DEFAULT=\"C:\\CSKF\\lab\\demo.o\" BofCoffLoader.cpp kernel32.lib`。
日志字段按 D02 第 4 节：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `bof-coff`）、`event`、`session_id`（固定空串 `""`）、`task_id`（固定空串 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`coff.read`、`coff.verified`、`selftest.ok`、`lab.ack`、`image.alloc`、`section.copied`、`reloc.done`、`import.done`、`protect.done`、`bof.entry`、`bof.returned`、`cleanup.done`、`fatal`。
虚构的 `stderr` 日志示例（时间戳与地址为示意值，不是实测输出；`msg` 中的基址与入口为进程内临时值，仅用于靶场核对，不写载荷字节）：
```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"bof-coff","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO entry=go"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"bof-coff","event":"coff.verified","session_id":"","task_id":"","rc":0,"msg":"COFF AMD64 verified: sections=3 symbols=42 relocs=19 strtab=112","bytes":4096}
{"ts":"2026-12-22T08:00:00.170Z","level":"INFO","component":"bof-coff","event":"bof.returned","session_id":"","task_id":"","rc":0,"msg":"go returned: entry=0x0000000000041000 output_bytes=34","bytes":34}
{"ts":"2026-12-22T08:00:00.172Z","level":"INFO","component":"bof-coff","event":"cleanup.done","session_id":"","task_id":"","rc":0,"msg":"sections and args zeroed, region freed, loaded modules released"}
```
条件：日志写到 `stderr`，需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志是本程序自产记录，不是系统遥测；不含对象文件字节与凭据，但 `msg` 含本机测试路径与临时内存地址，属于本机操作留痕。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--selftest` 校验通过；`--help`；加载、入口调用与清理全部完成 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、`--log-level` 非法、路径为空或超 260 字符、缺 `--lab-ack`、显式 `--config` 不存在、`<ARG_HEX>` 非法十六进制或超长、`<ENTRY_SYMBOL>` 非法、输入对象不存在（`E_NOT_FOUND`）、对象位于系统目录 |
| 2 | `E_INTERNAL` | 文件读取 I/O 错误、`VirtualAlloc`/`VirtualProtect`/`FlushInstructionCache` 非权限错误、意外异常（BOF 内非 C++ 结构化异常可能不被 `/EHsc` 的 `catch(...)` 捕获） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 空、超 1 MiB、BOM、非 UTF-8、语法错误、重复键、顶层非对象、尾随内容（`E_JSON`）；`CSKF_LOG_LEVEL`/JSON `log_level` 非法；非 AMD64 COFF、可选头非 0、头/节/符号/字符串表/重定位越界、不支持的重定位类型、外部符号或导入 DLL/函数无法解析、入口缺失或入口节不可执行（`E_VERIFY`） |
| 4 | `E_PERM` | 读 `<COFF_OBJECT>`、读显式配置、`VirtualAlloc`/`VirtualProtect` 或导入 `LoadLibraryW` 返回 `ERROR_ACCESS_DENIED`/`ERROR_SHARING_VIOLATION` |
条件：仅在已授权隔离靶场、自有测试虚拟机或自有测试进程使用；`<COFF_OBJECT>` 为自写或公开许可的无害 AMD64 COFF 对象且通过 `--lab-ack` 确认，`--selftest` 不分配内存、不加载依赖、不执行入口；系统目录对象与白名单外导入 DLL 被源码拒绝。
检测/噪声：进程内出现 `VirtualAlloc(PAGE_READWRITE)`、逐节写入与 `VirtualProtect` 保护变更、`FlushInstructionCache`、按导入表/外部符号触发的 `LoadLibraryW` 与 `GetProcAddress`、手动调用 `go`；COFF 主体无 Sysmon 7 模块加载事件，详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 BofCoffLoader.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `BofCoffLoader.exe`，编译产物不提交；仅静态撰写与核对，本次未执行编译或运行）。

## 代码单元

源码按职责分为 16 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `BofCoffLoader.cpp`。

### 1. 文件头、COFF 紧凑结构与全局上限

本段给出 `BofCoffLoader.cpp` 的编译前提、头文件、按 1 字节对齐的 COFF 重定位/符号记录定义与编译期尺寸断言，以及全局上限常量、Beacon 输出缓冲和 `datap`/`formatp` 参数结构。它只提供编译期布局与默认值，不执行任何加载动作；五个 `CSKF_*_DEFAULT` 宏是隔离靶场占位值，正式运行由命令行/环境变量/JSON 覆盖。

```cpp
// BofCoffLoader.cpp 第 1/16 段：文件头、COFF 紧凑结构与全局上限
// BofCoffLoader.cpp —— 进程内加载自写/公开许可的无害 AMD64 COFF 对象（仅隔离靶场）
// 输入 <COFF_OBJECT>（默认 ./lab/demo.o）；依赖仅 Windows SDK/CLIENT：kernel32.lib；MSVC 19.3x / C++17 / x64
// 输出 stderr JSON Lines（D02 第 4 节），退出码 0–4；默认不执行入口，需显式 --lab-ack
// 仅引入 Win32 核心 API 与 C/C++ 标准库；WIN32_LEAN_AND_MEAN 缩减 windows.h 体积，减少编译依赖。
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winnt.h>
#include <algorithm>
#include <cctype>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <map>
#include <string>
#include <vector>
// COFF 重定位记录固定 10 字节：+0x00 VirtualAddress(DWORD, 本节内偏移)、
// +0x04 SymbolTableIndex(DWORD, 符号表下标)、+0x08 Type(WORD, IMAGE_REL_AMD64_*)。
// 不用 winnt.h 的 IMAGE_RELOCATION：SDK 按 4 字节对齐时 sizeof 可能为 12，文件实际为 10。
// COFF 符号主记录固定 18 字节：+0x00 Name[8]（短名内联无 NUL；长名时前 4 字节为 0、
// 后 4 字节为 STRING 表偏移）、+0x08 Value(DWORD)、+0x0C SectionNumber(SHORT, >0 节号 / 0 未定义)、
// +0x0E Type(WORD)、+0x10 StorageClass(BYTE)、+0x11 NumberOfAuxSymbols(BYTE, 遍历时跳过)。
// 按 1 字节紧凑对齐声明 COFF 文件记录：磁盘布局为 10/18 字节，SDK 默认对齐会产生填充而读错字段。
#pragma pack(push, 1)
struct CoffReloc { uint32_t VirtualAddress; uint32_t SymbolTableIndex; uint16_t Type; };
struct CoffSymbol {
    union { char Short[8]; uint32_t Long[2]; } Name;
    uint32_t Value; int16_t SectionNumber; uint16_t Type;
    uint8_t StorageClass; uint8_t NumberOfAuxSymbols;
};
#pragma pack(pop)
// 编译期断言锁定文件记录、COFF 头与导入描述符的磁盘尺寸，防止 SDK 版本或编译器对齐变化破坏偏移计算。
static_assert(sizeof(CoffReloc) == 10 && sizeof(CoffSymbol) == 18, "COFF record sizes");
static_assert(sizeof(IMAGE_FILE_HEADER) == 20 && sizeof(IMAGE_SECTION_HEADER) == 40, "COFF header sizes");
static_assert(sizeof(IMAGE_IMPORT_DESCRIPTOR) == 20 && sizeof(IMAGE_THUNK_DATA64) == 8, "import sizes");
// 全局上限常量：页对齐 0x1000、对象 16 MiB、配置 1 MiB、参数 64 KiB、节数 96、符号数 200000，避免畸形输入耗尽内存。
static const uint32_t kPage = 0x1000, kMaxCoff = 16u << 20, kMaxCfg = 1u << 20;
static const uint32_t kMaxArg = 64u << 10, kMaxSections = 96, kMaxSymbols = 200000;
static const uint64_t kMaxRegion = 256ull << 20;
// g_output 累积 BeaconOutput/BeaconPrintf 的靶场输出，只用于核对长度与内容，不回传 C2，也不含结尾 NUL。
static std::vector<char> g_output; // BeaconOutput/BeaconPrintf 的输出缓冲，不含结尾 NUL
// Beacon 自定义 API 参数结构，布局须与上游 beacon.h 的 datap/formatp 逐字段一致（各 16 字节），
// 否则 BOF 读写 parser 游标时会越界或栈失衡崩溃。
// 两个 16 字节参数结构必须与上游 beacon.h 的 datap/formatp 逐字段一致；BOF 直接读写游标，布局不符会越界崩溃。
struct LabDatap { char* original; char* buffer; int length; int size; };
struct LabFormatp { char* original; char* buffer; int length; int size; };
```
条件：见卡头前提；本段另需以 MSVC 19.3x / C++17 / x64 与 Windows SDK 10.0.22621 编译，仅依赖 `kernel32.lib`；外部 `/D` 覆盖默认宏时须同时定义全部五个。
检测/噪声：无独立行为，随主流程（配置合并与 COFF 加载）触发；本段只有编译期声明与全局对象，运行时不产生文件、进程或网络事件。

### 2. Beacon 输出与打包参数解析桩

本段实现 Beacon 自定义 API 中的输出汇聚、格式化与打包参数读取：`LabBeaconOutput`/`LabBeaconPrintf` 把输出累积到 `g_output`，`LabBeaconData*` 按小端定长读取 BOF 参数。传入 `datap` 与长度决定读取起点，参数不足时返回 0 或 `nullptr` 而不越界读；`fmt` 通过 `lab_vformat` 截断到 8192 字节栈缓冲。

```cpp
// BofCoffLoader.cpp 第 2/16 段：Beacon 输出与打包参数解析桩
// 1) Beacon API 实现：签名逐项对齐 beacon.h；x64 统一 Microsoft ABI（RCX/RDX/R8/R9）
// LabBeaconOutput：Beacon 自定义 API 的输出汇聚点。输入 type（靶场忽略）、data 与 len；把 len 字节追加到 g_output，无返回值；data 为空或 len<=0 时直接丢弃。
static void LabBeaconOutput(int type, char* data, int len) {
// type 对应 Beacon 输出类型（如 CALLBACK_OUTPUT），靶场不回传 C2，仅以 (void) 显式忽略。
    (void)type; // 靶场不回传 C2，只累积输出供核对
// 先判 data 非空且 len>0 再做迭代器区间插入，保证负长度或空指针不会造成未定义行为。
    if (data && len > 0) g_output.insert(g_output.end(), data, data + len);
}
// lab_vformat：统一格式化变参到定长缓冲。输入 buf/cap/fmt/ap，返回实际写入长度（不含 NUL）；_TRUNCATE 强制 NUL 结尾，vsnprintf_s 失败时回退 strlen(buf)，超长时截断到 cap-1。
static int lab_vformat(char* buf, size_t cap, char* fmt, va_list ap) { // _TRUNCATE 保证 NUL
// fmt 为空时用空串代替，避免 vsnprintf_s 对 nullptr 格式串崩溃。
    int n = vsnprintf_s(buf, cap, _TRUNCATE, fmt ? fmt : "", ap);
// 返回负值表示格式化失败，此时以 strlen(buf) 兜底统计已写入字节，防止后续按负值计算长度。
    int len = (n < 0) ? static_cast<int>(strlen(buf)) : n;
// 把长度钳制在 cap-1 以内，确保随后把 buf 当 C 字符串使用时不会越过缓冲末尾。
    return (len > static_cast<int>(cap) - 1) ? static_cast<int>(cap) - 1 : len;
}
// LabBeaconPrintf：对应 beacon.h 的 printf 风格输出。输入 type 与 fmt/...；格式化到 8192 字节栈缓冲后转交 LabBeaconOutput，无返回值；超长输出被截断，不动态分配。
static void LabBeaconPrintf(int type, char* fmt, ...) {
// 8192 字节栈缓冲容纳常见 BOF 输出，va_start/va_end 成对调用以符合 x64 变参 ABI。
    char buf[8192]; va_list ap; va_start(ap, fmt);
// 先完成格式化并 va_end 释放变参状态，再按实际长度调用输出汇聚函数。
    int len = lab_vformat(buf, sizeof(buf), fmt, ap); va_end(ap);
    LabBeaconOutput(type, buf, len);
}
// LabBeaconDataParse：初始化 Beacon 打包参数解析器。输入 p（datap）、b（参数缓冲）与 sz（长度）；把 original/buffer 指向 b、length/size 设为非负 sz，无返回值；p 为空时静默忽略。
static void LabBeaconDataParse(LabDatap* p, char* b, int sz) {
// 负长度按 0 处理，避免后续游标检查出现负数比较；original 保留起点供其他 BeaconData* 使用。
    if (p) { p->original = p->buffer = b; p->length = p->size = (sz > 0) ? sz : 0; }
}
// LabBeaconDataInt：从打包参数读取 4 字节小端有符号整数。输入 p；返回 int32_t 并前进 4 字节；p 为空、buffer 为空或剩余不足 4 字节时返回 0 且不移动游标。
static int LabBeaconDataInt(LabDatap* p) { // Beacon 打包参数为小端定长整数
// 长度不足直接返回 0，是 BOF 参数耗尽的约定兜底，不抛异常也不越界读。
    if (!p || !p->buffer || p->length < 4) return 0; // 参数不足返回 0，不越界读
// memcpy 到 int32_t 后按小端原生布局解释（x64 为小端），随后同步推进游标与剩余长度。
    int32_t v = 0; memcpy(&v, p->buffer, 4); p->buffer += 4; p->length -= 4; return v;
}
// LabBeaconDataShort：读取 2 字节小端有符号短整数。输入 p；返回 int16_t 并前进 2 字节；参数不足返回 0 且不移动游标。
static short LabBeaconDataShort(LabDatap* p) {
// 剩余不足 2 字节或指针为空时返回 0，不修改游标。
    if (!p || !p->buffer || p->length < 2) return 0;
// 按小端读取 2 字节并扣减剩余长度。
    int16_t v = 0; memcpy(&v, p->buffer, 2); p->buffer += 2; p->length -= 2; return v;
}
// LabBeaconDataLength：返回解析器剩余未读字节数。输入 p；p 为空或 length<=0 返回 0，不修改游标。
static int LabBeaconDataLength(LabDatap* p) { return (p && p->length > 0) ? p->length : 0; }
// LabBeaconDataExtract：读取「4 字节长度 + 字节内容」的打包数据块。输入 p 与可选 size；返回数据起始指针并推进游标；长度前缀越界或剩余不足时返回 nullptr 且 size 置 0。
static char* LabBeaconDataExtract(LabDatap* p, int* size) { // 前 4 字节为数据长度，随后为字节内容
// 先将输出参数 size 归零，保证失败路径不会把旧值留给 BOF。
    if (size) *size = 0;
// 缓冲或长度字段不足 4 字节时拒绝读取，避免把长度前缀读成越界值。
    if (!p || !p->buffer || p->length < 4) return nullptr;
// 读取 4 字节小端长度 n 并先跳过前缀，随后用剩余 length 校验 n 是否合法。
    uint32_t n = 0; memcpy(&n, p->buffer, 4); p->buffer += 4; p->length -= 4;
// n 超过剩余字节即视为畸形参数，返回 nullptr；此时游标已跳过前缀，BOF 不应继续使用该解析器。
    if (n > static_cast<uint32_t>(p->length)) return nullptr; // 长度越界拒绝
// 校验通过后返回当前 buffer 作为数据指针，再把游标推进 n 字节并扣减长度。
    char* r = p->buffer; p->buffer += n; p->length -= static_cast<int>(n);
// 仅在成功时回填 size，与失败路径的 0 区分。
    if (size) *size = static_cast<int>(n); return r;
}
```
条件：见卡头前提；本段为纯内存计算，另需 BOF 按 beacon.h 的 `datap`/`formatp` 布局与 `__cdecl` 签名调用。
检测/噪声：无独立行为，随主流程（入口调用 go）触发；输出只进入进程内 `g_output`，不回传 C2、不产生网络事件。

### 3. Beacon 格式化缓冲与内存管理桩

本段提供 `LabFormatEnsure` 与 `LabBeaconFormat*` 系列，实现 beacon.h 中 `formatp` 的分配、扩容、追加、格式化、整数写入、复位与释放。所有追加操作先确保 `length + 需求 + 1` 容量以保留结尾 NUL，扩容或参数非法时静默返回而不抛异常。

```cpp
// BofCoffLoader.cpp 第 3/16 段：Beacon 格式化缓冲与内存管理桩
// LabFormatEnsure：为格式化缓冲保证 need+1 字节容量（留 1 字节 NUL）。输入 f/need；成功返回 true；f 为空或 need<0 返回 false；realloc 失败返回 false 且原缓冲内容不变。
static bool LabFormatEnsure(LabFormatp* f, int need) { // 留 1 字节 NUL；失败返回 false
// 空指针或负需求直接拒绝，避免后续 size 计算溢出。
    if (!f || need < 0) return false;
// 已有缓冲且容量足够时无需扩容，直接复用。
    if (f->original && need + 1 <= f->size) return true;
// 初始容量 256，不足时按 2 倍扩容直到容纳 need+1 字节。
    int cap = f->size ? f->size : 256; while (cap < need + 1) cap *= 2;
// realloc 保留已有内容；失败返回 nullptr，不覆盖 f->original。
    char* p = static_cast<char*>(realloc(f->original, static_cast<size_t>(cap)));
// 扩容失败返回 false，由调用方静默跳过本次写入。
    if (!p) return false;
// 将新增容量区间清零，避免旧堆数据残留。
    memset(p + f->size, 0, static_cast<size_t>(cap - f->size));
// 更新指针、写入游标与容量后返回成功。
    f->original = p; f->buffer = p + f->length; f->size = cap; return true;
}
// LabBeaconFormatAlloc：按 maxsz 分配并零初始化格式化缓冲。输入 f/maxsz；f 为空或 maxsz<1 直接返回；calloc 失败时 original=nullptr、size=0，后续 LabFormatEnsure 可再次扩容。
static void LabBeaconFormatAlloc(LabFormatp* f, int maxsz) {
// 非法参数直接忽略，不修改 f 的既有状态。
    if (!f || maxsz < 1) return;
// calloc 一次性分配并清零 maxsz 字节。
    f->original = static_cast<char*>(calloc(static_cast<size_t>(maxsz), 1)); // 失败时 original=nullptr
// 同步设置游标与容量；分配失败时两者均为 0。
    f->buffer = f->original; f->length = 0; f->size = f->original ? maxsz : 0;
}
// LabBeaconFormatReset：清空格式化缓冲的游标与内容。仅 original 非空时把 length 归零、buffer 回到起点并整块清零，不释放内存。
static void LabBeaconFormatReset(LabFormatp* f) {
// 清零整块 size 字节，防止格式化内容残留在堆中。
    if (f && f->original) { f->length = 0; f->buffer = f->original; memset(f->original, 0, static_cast<size_t>(f->size)); }
}
// LabBeaconFormatFree：释放格式化缓冲并复位所有字段。free(nullptr) 合法，重复调用安全。
static void LabBeaconFormatFree(LabFormatp* f) {
// 释放后清空指针与长度/容量，避免悬垂指针。
    if (f) { free(f->original); f->original = f->buffer = nullptr; f->length = f->size = 0; }
}
// LabBeaconFormatAppend：追加定长文本到格式化缓冲。输入 f/text/len；参数非法或 LabFormatEnsure 扩容失败时静默返回；成功后写 NUL 并推进 buffer/length。
static void LabBeaconFormatAppend(LabFormatp* f, char* text, int len) {
// 先校验参数并确保 length+len+1 容量，任一失败即放弃追加。
    if (!f || !text || len <= 0 || !LabFormatEnsure(f, f->length + len)) return;
// 复制 len 字节、推进游标与长度，并在末尾补 NUL 保持 C 串可读。
    memcpy(f->buffer, text, static_cast<size_t>(len)); f->buffer += len; f->length += len; *f->buffer = '\0';
}
// LabBeaconFormatPrintf：格式化变参并追加到格式化缓冲。先经 lab_vformat 截断到 8192 字节栈缓冲，再复用 LabBeaconFormatAppend，无返回值。
static void LabBeaconFormatPrintf(LabFormatp* f, char* fmt, ...) {
// 8192 字节栈缓冲与 va_start/va_end 成对使用。
    char buf[8192]; va_list ap; va_start(ap, fmt);
// 完成格式化并结束变参访问后再追加。
    int len = lab_vformat(buf, sizeof(buf), fmt, ap); va_end(ap);
// 追加结果由 LabBeaconFormatAppend 负责容量检查与 NUL 结尾。
    LabBeaconFormatAppend(f, buf, len);
}
// LabBeaconFormatToString：取得以 NUL 结尾的格式化结果。输入 f 与可选 size；成功返回 original 并把 size 设为 length，失败返回 nullptr 且 size=0；返回指针归 f 所有，扩容后失效。
static char* LabBeaconFormatToString(LabFormatp* f, int* size) {
// 失败路径先归零输出长度。
    if (size) *size = 0;
// 确保至少能容纳当前内容与结尾 NUL。
    if (!f || !LabFormatEnsure(f, f->length)) return nullptr;
// 写入 NUL 并返回起始指针，同时回填实际长度。
    *f->buffer = '\0'; if (size) *size = f->length; return f->original;
}
```
条件：见卡头前提；本段为进程内堆内存操作，另需 BOF 使用与本加载器一致的 16 字节 `formatp` 布局。
检测/噪声：无独立行为，随主流程（入口调用 go）触发；不产生系统遥测事件，失败静默返回。

### 4. 格式整数写入、权限桩与 Beacon 绑定表

本段补齐 `LabBeaconFormatInt` 与三个权限/转换靶场桩，并构造 `ApiBinding` 函数指针表：把 19 个 Beacon 自定义 API 映射到本加载器的实现，再从已加载的 `ntdll.dll` 动态解析 `__C_specific_handler` 供 x64 `__try` 使用。该表在 `validate_coff` 与 `apply_relocations` 两处复用，决定外部符号能否被分类与绑定。

```cpp
// BofCoffLoader.cpp 第 4/16 段：格式整数写入、权限桩与 Beacon 绑定表
// LabBeaconFormatInt：追加 4 字节小端整数到格式化缓冲。先确保 length+4+1 容量，再写入 uint32_t 并补 NUL；扩容失败则静默跳过。
static void LabBeaconFormatInt(LabFormatp* f, int value) {
// 容量检查包含结尾 NUL 所需的 1 字节。
    if (f && LabFormatEnsure(f, f->length + 4)) {
// 转为 uint32_t 后按小端原生布局写入 4 字节。
        uint32_t v = static_cast<uint32_t>(value); memcpy(f->buffer, &v, 4);
// 推进游标与长度并补 NUL。
        f->buffer += 4; f->length += 4; *f->buffer = '\0';
    }
}
// 以下三个为靶场权限桩：固定返回 FALSE / 空操作，不提权、不切换令牌，避免影响宿主进程状态。
static BOOL LabBeaconIsAdmin(void) { return FALSE; }             // 靶场桩：不提权
static BOOL LabBeaconUseToken(HANDLE) { return FALSE; }          // 靶场桩：不切换令牌
static void LabBeaconRevertToken(void) {}                         // 靶场桩：空操作
// LabToWideChar：按 CP_ACP 把 ANSI 字符串转为宽字符。输入 src/dst/max；仅当三者有效且转换字符数>0 时返回 TRUE，否则 FALSE（目标缓冲容量由 BOF 自管）。
static BOOL LabToWideChar(char* src, wchar_t* dst, int max) {
// src 以 NUL 结尾（-1），max 为 dst 的 wchar_t 容量；转换失败不修改调用方流程。
    return (src && dst && max > 0 && MultiByteToWideChar(CP_ACP, 0, src, -1, dst, max) > 0) ? TRUE : FALSE;
}
// LabBeaconGetOutputData：返回 g_output 累积数据的 C 串视图。输入可选 outsize；临时追加 NUL 保证可读后立刻 pop_back，保持 g_output 不含结尾 NUL；返回指针在后续任何输出调用后可能失效。
static char* LabBeaconGetOutputData(int* outsize) {
// 回填当前累计字节数，供 BOF 按长度读取二进制输出。
    if (outsize) *outsize = static_cast<int>(g_output.size());
// 追加并移除 NUL 的成对操作使 g_output.data() 在 C 串意义上可读，且不改变向量逻辑长度。
    g_output.push_back('\0'); char* p = g_output.data(); g_output.pop_back(); // 保证 C 串可读
// 返回内部缓冲指针；调用方不得跨后续输出调用持有该指针。
    return p; // 调用方不得跨后续输出调用持有该指针
}
// ApiBinding：Beacon 内建 API 名称到函数指针的绑定项，供外部符号分类与取址复用。
struct ApiBinding { const char* name; void* addr; };
// build_beacon_table：构造 Beacon 函数指针表。无输入，返回绑定向量；从已加载的 ntdll.dll 动态解析 __C_specific_handler 供 x64 __try 使用，缺失时不加入表项且不报错。
static std::vector<ApiBinding> build_beacon_table() {
// 取当前进程已加载的 ntdll.dll 句柄，不增加引用计数、无需释放。
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
// x64 BOF 使用 __try 时会引用 __C_specific_handler，仅在存在时提供绑定。
    void* csh = ntdll ? GetProcAddress(ntdll, "__C_specific_handler") : nullptr; // x64 __try 依赖
// 逐项登记 19 个与 beacon.h 签名一致的内建 API 实现。
    std::vector<ApiBinding> t = {
        {"BeaconPrintf", (void*)&LabBeaconPrintf}, {"BeaconOutput", (void*)&LabBeaconOutput},
        {"BeaconDataParse", (void*)&LabBeaconDataParse}, {"BeaconDataInt", (void*)&LabBeaconDataInt},
        {"BeaconDataShort", (void*)&LabBeaconDataShort}, {"BeaconDataLength", (void*)&LabBeaconDataLength},
        {"BeaconDataExtract", (void*)&LabBeaconDataExtract}, {"BeaconFormatAlloc", (void*)&LabBeaconFormatAlloc},
        {"BeaconFormatReset", (void*)&LabBeaconFormatReset}, {"BeaconFormatFree", (void*)&LabBeaconFormatFree},
        {"BeaconFormatAppend", (void*)&LabBeaconFormatAppend}, {"BeaconFormatPrintf", (void*)&LabBeaconFormatPrintf},
        {"BeaconFormatToString", (void*)&LabBeaconFormatToString}, {"BeaconFormatInt", (void*)&LabBeaconFormatInt},
        {"BeaconIsAdmin", (void*)&LabBeaconIsAdmin}, {"BeaconUseToken", (void*)&LabBeaconUseToken},
        {"BeaconRevertToken", (void*)&LabBeaconRevertToken}, {"toWideChar", (void*)&LabToWideChar},
        {"BeaconGetOutputData", (void*)&LabBeaconGetOutputData},
    };
// 仅在成功解析到异常处理函数时追加对应绑定项。
    if (csh) t.push_back({"__C_specific_handler", csh});
// 返回完整绑定表，供 selftest 分类与运行期重定位共用。
    return t;
}
```
条件：见卡头前提；本段另需系统已加载 `ntdll.dll`（Windows 默认状态）；缺失 `__C_specific_handler` 时仅省略该表项，不按错误终止。
检测/噪声：`GetModuleHandleW`/`GetProcAddress` 查询 ntdll 导出在正常进程加载中普遍存在，不单独对应注入行为；权限桩固定返回 FALSE，不切换令牌或提权。

### 5. JSON Lines 日志与错误文本转义

本段实现 D02 第 4 节的 `stderr` JSON Lines 输出：`json_escape` 按 RFC 8259 转义文本，`Logger::emit` 按阈值过滤并用 `GetSystemTimeAsFileTime` 生成 RFC 3339 UTC 毫秒时间戳。`msg` 截断到 256 字节并把换行替换为空格，可选 `err`/`bytes` 按条件追加；写失败不影响程序退出码。

```cpp
// BofCoffLoader.cpp 第 5/16 段：JSON Lines 日志与错误文本转义
// 2) D02 第 4 节 JSON Lines 日志（stderr；不含载荷字节、令牌与真实地址）
// json_escape：把文本转义为单行 JSON 字符串内容（不含外层引号）。输入任意字节串，返回转义后字符串；按 RFC 8259 处理引号、反斜杠与控制字符，UTF-8 多字节原样保留。
static std::string json_escape(const std::string& s) { // D02：单行 JSON 字符串转义
// 预留输出串，避免逐字节追加时反复重分配。
    std::string o;
// 按无符号字节遍历，避免高位字节被当作负 char。
    for (unsigned char c : s) {
// 双引号与反斜杠前补反斜杠。
        if (c == '"' || c == '\\') { o += '\\'; o += static_cast<char>(c); }
// 换行、回车、制表符用转义序列表示，保持单行 JSON。
        else if (c == '\n') o += "\\n"; else if (c == '\r') o += "\\r"; else if (c == '\t') o += "\\t";
// 其余 C0 控制字符转成 \u00xx 形式。
        else if (c < 0x20) { char b[8]; snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
// 可打印字节与 UTF-8 多字节序列原样保留。
        else o += static_cast<char>(c);
    }
// 返回转义结果，供日志字段拼接使用。
    return o;
}
// Logger：D02 第 4 节 JSON Lines 日志器，threshold 为级别阈值（0=DEBUG、1=INFO、2=WARN、3=ERROR），由合并后的 log_level 设置。
struct Logger {
    int threshold; // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
// Logger::emit：向 stderr 输出一行 JSON。输入 level（0..3）、event、rc（0..4）、msg、可选 err 与 bytes；低于 threshold 直接返回；msg 截断到 256 字节并替换换行以保持单行，写失败不改变流程。
    void emit(int level, const char* event, int rc, const std::string& msg,
              const char* err = nullptr, long long bytes = -1) const {
// 级别过滤：低于阈值的事件完全丢弃。
        if (level < threshold) return;
// 级别名数组顺序与 emit 的 level 下标一一对应。
        const char* lv[] = {"DEBUG", "INFO", "WARN", "ERROR"};
// GetSystemTimeAsFileTime 取 UTC 100ns 间隔的 FILETIME，避免本地时区影响。
        FILETIME ft; GetSystemTimeAsFileTime(&ft); // UTC，100ns 单位
// 合并高/低 32 位为 64 位计数，再换算为毫秒。
        ULARGE_INTEGER u; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
// 100ns → ms：除以 10000，用于生成秒数与毫秒余数。
        uint64_t ms100 = u.QuadPart / 10000ull;
// 毫秒转秒级 time_t 并用 gmtime_s 拆出 UTC 日历字段（MSVC CRT 线程安全版本）。
        time_t sec = static_cast<time_t>(ms100 / 1000ull); struct tm utc; gmtime_s(&utc, &sec);
// strftime 输出前 19 字符 YYYY-MM-DDTHH:MM:SS，剩余缓冲留给毫秒与 Z。
        char ts[40]; strftime(ts, sizeof(ts), "%Y-%m-%dT%H:%M:%S", &utc);
// 在偏移 19 处追加 .mmmZ，组成 RFC 3339 UTC 毫秒时间戳。
        snprintf(ts + 19, sizeof(ts) - 19, ".%03uZ", static_cast<unsigned>(ms100 % 1000ull)); // RFC 3339 毫秒 + Z
// msg 截断到 256 字节，满足 D02 单行长度约束。
        std::string m = msg.substr(0, 256); // D02：msg ≤256 字符且单行
// 显式替换 CR/LF 为空格，防止日志注入破坏一行一条 JSON 格式。
        for (char& ch : m) if (ch == '\n' || ch == '\r') ch = ' ';
// 按 D02 固定字段顺序拼装 ts/level/component=bof-coff/event/session_id/task_id/rc/msg，文本经 json_escape 转义。
        fprintf(stderr, "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"bof-coff\","
                        "\"event\":\"%s\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"",
                ts, lv[level], event, rc, json_escape(m).c_str());
// 可选 err 仅非空时追加，用于承载 E_xxx 短码与原因。
        if (err) fprintf(stderr, ",\"err\":\"%s\"", json_escape(err).c_str());
// 可选 bytes 仅在 >=0 时追加，-1 表示本次事件不带字节数。
        if (bytes >= 0) fprintf(stderr, ",\"bytes\":%lld", bytes);
// 结束对象并立即 fflush，保证重定向时实时落盘；写失败不影响退出码。
        fprintf(stderr, "}\n"); fflush(stderr);
    }
};
```
条件：见卡头前提；本段另需 `stderr` 可写（重定向时由调用方把文件放在仅当前用户可读写的隔离目录，测试后删除）。
检测/噪声：日志为本程序自产记录，不是系统遥测；只含路径、元信息、长度与错误短码，不含对象文件字节与凭据。

### 6. RAII 清理守卫 LoaderGuard

本段定义 `LoaderGuard`，统一持有连续区域、各节基址/跨度、公共符号块、已加载 DLL 句柄与参数缓冲。清理顺序为：先恢复各节 `PAGE_READWRITE` 再 `SecureZeroMemory` 清零 → 清零并释放整块区域与公共块 → 逆序 `FreeLibrary` → 清零 `args` 与 `g_output`；正常路径可提前显式调用，析构时再次调用仍安全。

```cpp
// BofCoffLoader.cpp 第 6/16 段：RAII 清理守卫 LoaderGuard
// 3) RAII 清理：任意失败或异常都恢复 RW、清零私有页并释放已加载 DLL
// LoaderGuard：RAII 清理守卫，持有连续区域、各节基址/跨度、公共符号块、导入模块与参数缓冲。
struct LoaderGuard {
// region/regionSize 为一次 VirtualAlloc 得到的连续私有区域，失败或异常路径需整块清零并释放。
    uint8_t* region = nullptr; size_t regionSize = 0;
// secBases/secSpans 与各节一一对应，供 cleanup 恢复保护属性后逐节清零。
    std::vector<uint8_t*> secBases; std::vector<size_t> secSpans;
// commonBase/commonSize 记录公共符号（SectionNumber==0 && Value>0）的独立清零块。
    uint8_t* commonBase = nullptr; size_t commonSize = 0;
// modNames/mods 一一对应，按加载顺序记录白名单 DLL，清理时逆序释放以匹配依赖与引用计数。
    std::vector<std::wstring> modNames; std::vector<HMODULE> mods; // 一一对应，逆序 FreeLibrary
// args 保存 --arg-hex 解码后的入口参数字节，退出前清零以防明文残留。
    std::vector<uint8_t> args;
// LoaderGuard::cleanup：统一回滚入口。无输入/返回值；恢复各节 RW 后逐节与整块清零、释放区域与公共块、逆序卸载 DLL、清零 args 与 g_output；可被正常路径提前显式调用，析构时再次调用因字段已清空而幂等。
    void cleanup() {
// 仅在 region 仍有效时执行页清理，避免重复调用造成二次释放。
        if (region) {
// 逐节恢复并清零：保护切换后可能只读或可执行，必须先改回 PAGE_READWRITE 才能写入。
            for (size_t i = 0; i < secBases.size() && i < secSpans.size(); ++i) {
// old 接收旧保护属性；本函数不恢复旧值，而是直接清零并释放整块区域。
                DWORD old = 0; // 保护切换后可能只读/可执行，先恢复 RW 再用 SecureZeroMemory 清零
// VirtualProtect 恢复 RW 后再 SecureZeroMemory 清零，防止编译器优化掉擦除动作。
                VirtualProtect(secBases[i], secSpans[i], PAGE_READWRITE, &old); SecureZeroMemory(secBases[i], secSpans[i]);
            }
// 整块区域再清零一次并 MEM_RELEASE 释放（dwSize 必须为 0），随后清空登记字段。
            SecureZeroMemory(region, regionSize); VirtualFree(region, 0, MEM_RELEASE); region = nullptr; regionSize = 0;
        }
// 公共符号块同样先清零再释放，并清空指针避免重复释放。
        if (commonBase) { SecureZeroMemory(commonBase, commonSize); VirtualFree(commonBase, 0, MEM_RELEASE); commonBase = nullptr; }
// 逆序 FreeLibrary 释放导入 DLL，跳过可能为空的句柄。
        for (size_t i = mods.size(); i > 0; --i) if (mods[i - 1]) FreeLibrary(mods[i - 1]); // 逆序释放导入 DLL
// 清空模块名与句柄表，使 cleanup 幂等。
        mods.clear(); modNames.clear();
// 参数字节清零后清空向量，避免 BOF 打包参数残留在堆中。
        if (!args.empty()) { SecureZeroMemory(args.data(), args.size()); args.clear(); }
// BeaconOutput 累积缓冲同样清零，退出前不保留 BOF 输出内容。
        SecureZeroMemory(g_output.data(), g_output.size()); g_output.clear();
    }
// 析构函数调用 cleanup，保证提前 return、异常与正常退出都执行同一回滚。
    ~LoaderGuard() { cleanup(); }
};
```
条件：见卡头前提；本段为进程内内存与模块清理，另需后续加载阶段把分配与加载结果登记到守卫。
检测/噪声：无独立行为，随主流程（加载与清理、失败回滚）触发；`VirtualProtect`/`VirtualFree`/`FreeLibrary` 在失败与退出路径产生常规内存与模块状态变更。

### 7. UTF-8 校验与 JSON 字符串解析

本段提供 `utf8_valid` 与 `JsonConfigParser` 的前半部分（构造、空白跳过、`hex4`、`parse_string`），为配置文本提供严格 UTF-8 与字符串词法校验。输入是原始配置文本，输出为解码后的 UTF-8 字符串；非法首字节、截断序列、过长编码、代理项、未转义控制字符或未知转义均返回 `false` 并由 `parse()` 归 `E_JSON`。

```cpp
// BofCoffLoader.cpp 第 7/16 段：UTF-8 校验与 JSON 字符串解析
// 4) 配置：JSON 最小严格解析（拒绝 BOM/非法 UTF-8/重复键/尾随内容；未知字段忽略）
// utf8_valid：严格校验字节串是否为合法 UTF-8。输入 s，返回 true 表示全部码点合法；拒绝非法首字节、截断序列、错误续字节、过长编码、UTF-16 代理项与超 U+10FFFF 码点。
static bool utf8_valid(const std::string& s) {
// 按码点逐段扫描，i 指向当前码点首字节。
    for (size_t i = 0; i < s.size();) {
// 转为 unsigned char 比较，避免高位字节被解释为负 char。
        unsigned char c = static_cast<unsigned char>(s[i]);
// ASCII 单字节直接合法，前进一位。
        if (c < 0x80) { ++i; continue; }
// 按首字节范围确定 2/3/4 字节序列长度；C0/C1、F5..FF 等非法前缀映射为 0。
        size_t n = (c >= 0xC2 && c <= 0xDF) ? 2 : (c >= 0xE0 && c <= 0xEF) ? 3 : (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
// 序列长度非法或剩余字节不足即拒绝截断编码。
        if (!n || i + n > s.size()) return false;
// 每个续字节必须为 10xxxxxx，否则拒绝。
        for (size_t k = 1; k < n; ++k) if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
// 3 字节序列排除 E0 A0 之前的过长编码与 ED A0 之后的 UTF-16 代理区码点。
        if (n == 3 && ((c == 0xE0 && static_cast<unsigned char>(s[i + 1]) < 0xA0) ||
                       (c == 0xED && static_cast<unsigned char>(s[i + 1]) >= 0xA0))) return false; // 过短/代理项
// 4 字节序列排除 F0 90 之前的过长编码与 F4 90 之后超过 U+10FFFF 的码点。
        if (n == 4 && ((c == 0xF0 && static_cast<unsigned char>(s[i + 1]) < 0x90) ||
                       (c == 0xF4 && static_cast<unsigned char>(s[i + 1]) >= 0x90))) return false;
// 当前码点全部合法，前移 n 字节继续扫描。
        i += n;
    }
// 全部字节扫描完毕且无非法序列。
    return true;
}
// JsonConfigParser：仅解析本卡四个字符串字段的最小严格 JSON 对象解析器；拒绝 BOM、非法 UTF-8、重复键与尾随内容，未知字段忽略并计数，嵌套深度上限 32。
struct JsonConfigParser {
// s 为外部配置文本引用（调用期间须有效），i 为扫描位置，unknown 统计被忽略的未知字段数。
    const std::string& s; size_t i = 0; int unknown = 0;
// fields 保存已识别的字符串字段；err 保存首个 E_JSON/E_VERIFY 错误文本。
    std::map<std::string, std::string> fields; std::string err;
// 构造函数仅保存文本引用，不复制内容，避免 1 MiB 配置被二次拷贝。
    explicit JsonConfigParser(const std::string& t) : s(t) {}
// ws：跳过 RFC 8259 允许的四种空白（空格、制表、回车、换行），不修改其他位置。
    void ws() { while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\r' || s[i] == '\n')) ++i; }
// hex4：读取 \uXXXX 的 4 位十六进制码元。输入引用 v，成功写入 v 并前移 4 位返回 true；不足 4 位或出现非十六进制字符返回 false。
    bool hex4(uint32_t& v) { // \uXXXX 四位十六进制
// 剩余字节不足 4 位时直接失败，不部分前移。
        if (i + 4 > s.size()) return false;
        v = 0;
// 逐位左移 4 位拼入 v；遇到非法字符立即返回 false。
        for (int k = 0; k < 4; ++k) {
            char c = s[i++]; v <<= 4;
            if (c >= '0' && c <= '9') v |= static_cast<uint32_t>(c - '0');
            else if (c >= 'a' && c <= 'f') v |= static_cast<uint32_t>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') v |= static_cast<uint32_t>(c - 'A' + 10);
            else return false;
        }
        return true;
    }
// parse_string：解析以当前位置双引号起始的 JSON 字符串，解码转义后写入 out。返回 true 表示遇到闭合引号；未闭合、未转义控制字符、非法转义或孤立代理项返回 false。\u 仅编码 BMP 码点为 UTF-8 并拒绝 D800..DFFF 代理码元。
    bool parse_string(std::string& out) {
// 起始字符必须是双引号，读取后前移。
        if (i >= s.size() || s[i++] != '"') return false;
// 清空输出，避免复用时残留旧值。
        out.clear();
// 逐字节扫描到闭合引号或文本耗尽。
        while (i < s.size()) {
// 取当前字节并前移扫描位置。
            unsigned char c = static_cast<unsigned char>(s[i++]);
// 未转义的双引号结束字符串。
            if (c == '"') return true;
// 小于 0x20 的控制字符必须转义，否则 JSON 非法。
            if (c < 0x20) return false; // JSON 控制字符必须转义
// 普通字节（含 UTF-8 多字节序列）原样追加。
            if (c != '\\') { out += static_cast<char>(c); continue; }
// 反斜杠后必须还有转义字符，否则字符串截断。
            if (i >= s.size()) return false;
// 读取转义类型字符。
            char e = s[i++];
// 按 RFC 8259 处理简单转义、\u 码点与未知转义；未知转义直接失败。
            switch (e) {
            case '"': case '\\': case '/': out += e; break;
            case 'b': out += '\b'; break; case 'f': out += '\f'; break;
            case 'n': out += '\n'; break; case 'r': out += '\r'; break; case 't': out += '\t'; break;
// \uXXXX：拒绝未配对代理项，按码点范围编码为 1/2/3 字节 UTF-8。
            case 'u': {
// D800..DFFF 代理码元单独出现时无法组成合法字符，按语法错误拒绝。
                uint32_t cp = 0; if (!hex4(cp) || (cp >= 0xD800 && cp <= 0xDFFF)) return false; // 拒绝未配对代理项
// 1 字节 UTF-8：0x00..0x7F 原样写入。
                if (cp < 0x80) out += static_cast<char>(cp);
// 2 字节 UTF-8：0xC0 起始位 + 5 位与 0x80 续字节。
                else if (cp < 0x800) { out += static_cast<char>(0xC0 | (cp >> 6)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
// 3 字节 UTF-8：0xE0 起始位 + 两个 0x80 续字节（本解析器不接受 4 字节代理对）。
                else { out += static_cast<char>(0xE0 | (cp >> 12)); out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
                break;
            }
// 未知转义字符非法。
            default: return false;
            }
        }
// 文本耗尽仍未遇到闭合引号。
        return false;
    }
```
条件：见卡头前提；本段为纯内存解析，无额外系统前提，配置文本由 `parse()` 限制在 1 MiB 内。
检测/噪声：无独立行为，随主流程（配置合并与命令行解析）触发；不产生文件、进程或网络事件。

### 8. JSON 值跳过与顶层对象解析

本段完成 `JsonConfigParser` 的 `skip_value` 与 `parse`：校验 BOM、UTF-8、顶层对象、重复键与尾随内容，对四个已知字段要求字符串值，其余字段忽略并计数。输入为完整配置文本，输出为 `fields` 字段表；空文件、超 1 MiB、BOM、语法错误或尾随内容归 `E_JSON`，已知字段类型不符归 `E_VERIFY`。

```cpp
// BofCoffLoader.cpp 第 8/16 段：JSON 值跳过与顶层对象解析
// skip_value：跳过未知字段的值（字符串、嵌套对象/数组、字面量与数字）。输入 depth；返回 true 表示语法合法；depth>32 或任一层级非法返回 false。
    bool skip_value(int depth) { // 跳过未知字段的值（含嵌套对象/数组）
// 嵌套深度上限 32，防止畸形配置导致栈溢出。
        if (depth > 32) return false;
// 跳过值前空白并确认仍有内容。
        ws(); if (i >= s.size()) return false;
// 字符串值交给 parse_string 做转义校验。
        if (s[i] == '"') { std::string tmp; return parse_string(tmp); }
// 对象/数组值：记录配对括号并跳过空白。
        if (s[i] == '{' || s[i] == '[') {
// 记录起始符与匹配的结束符。
            char open = s[i++], close = (open == '{') ? '}' : ']'; ws();
// 空对象/空数组直接合法返回。
            if (i < s.size() && s[i] == close) { ++i; return true; }
// 非空复合值按成员/元素循环解析。
            for (;;) {
// 对象成员需先解析字符串键与冒号；数组元素直接进入值解析。
                if (open == '{') { std::string k; if (!parse_string(k)) return false; ws(); if (i >= s.size() || s[i++] != ':') return false; }
// 递归解析成员值，深度加 1。
                if (!skip_value(depth + 1)) return false;
// 值后必须还有逗号或闭合括号。
                ws(); if (i >= s.size()) return false;
// 逗号表示还有后续成员/元素。
                if (s[i] == ',') { ++i; continue; }
// 配对闭合括号表示复合值结束。
                if (s[i] == close) { ++i; return true; }
// 既非逗号也非闭合括号即语法错误。
                return false;
            }
        }
// 标量词法：扫描到分隔符或空白为止。
        size_t b = i;
// 仅允许 true/false/null 与十进制数字字符集，不做数值范围转换。
        while (i < s.size() && s[i] != ',' && s[i] != '}' && s[i] != ']' && s[i] != ' ' && s[i] != '\t' && s[i] != '\r' && s[i] != '\n') ++i;
// 截取标量文本。
        std::string lit = s.substr(b, i - b);
// 字面量或数字字符集匹配才算合法标量，未知词返回 false。
        return lit == "true" || lit == "false" || lit == "null" ||
               (!lit.empty() && lit.find_first_not_of("0123456789+-.eE") == std::string::npos);
    }
// parse：解析完整配置文本。无输入（使用成员 s），成功填充 fields 并返回 true；失败在 err 写入 E_JSON/E_VERIFY 前缀原因并返回 false。
    bool parse() {
// 空配置与超过 1 MiB 的配置在解析前拒绝。
        if (s.empty() || s.size() > kMaxCfg) { err = "E_JSON: empty or oversize config"; return false; }
// 拒绝 UTF-8 BOM（EF BB BF），D02 要求配置无 BOM。
        if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
            static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF) { err = "E_JSON: UTF-8 BOM"; return false; }
// 严格 UTF-8 校验，非法字节序列归 E_JSON。
        if (!utf8_valid(s)) { err = "E_JSON: invalid UTF-8"; return false; }
// 顶层必须是 JSON 对象。
        ws(); if (i >= s.size() || s[i] != '{') { err = "E_JSON: top level is not object"; return false; }
// 跳过左花括号后的空白。
        ++i; ws();
// 空对象 {} 合法，之后只允许空白。
        if (i < s.size() && s[i] == '}') { ++i; ws(); return i == s.size(); }
// 逐个读取顶层键值对。
        for (;;) {
// 键名缓冲。
            std::string key;
// 键必须是合法 JSON 字符串。
            if (!parse_string(key)) { err = "E_JSON: bad key"; return false; }
// 键后必须有冒号。
            ws(); if (i >= s.size() || s[i++] != ':') { err = "E_JSON: missing colon"; return false; }
// 重复键直接拒绝（即使值属于未知字段）。
            ws(); if (fields.count(key)) { err = "E_JSON: duplicate key"; return false; }
// 仅识别本卡四个字符串配置字段，其余按未知字段跳过。
            if (key == "coff_object" || key == "entry_symbol" || key == "arg_hex" || key == "log_level") {
// 已知字段必须是 JSON 字符串，类型不符归 E_VERIFY。
                std::string val;
// 类型不符写 E_VERIFY 原因，不打印字段值。
                if (!parse_string(val)) { err = "E_VERIFY: expected string for " + key; return false; }
// 保存已解码的 UTF-8 字段值。
                fields[key] = val;
// 未知字段计数并跳过其值；skip_value 失败归 E_JSON。
            } else { ++unknown; if (!skip_value(0)) { err = "E_JSON: bad value"; return false; } }
// 值后不得直接到达文本末尾。
            ws(); if (i >= s.size()) { err = "E_JSON: unexpected EOF"; return false; }
// 逗号则继续读取下一字段。
            if (s[i] == ',') { ++i; ws(); continue; }
// 右花括号结束顶层对象。
            if (s[i] == '}') { ++i; break; }
// 既非逗号也非右花括号即分隔符非法。
            err = "E_JSON: bad separator"; return false;
        }
// 对象结束后只允许空白，其余视为尾随内容。
        ws(); if (i != s.size()) { err = "E_JSON: trailing content"; return false; }
// 全部检查通过。
        return true;
    }
};
```
条件：见卡头前提；本段另需输入文本已由文件读取限制长度，且内存解析不触碰目标系统。
检测/噪声：无独立行为，随主流程（配置合并与命令行解析）触发；未知字段只记一次 WARN 计数，不打印字段名与值。

### 9. 编码转换、环境变量与合并辅助函数

本段把 UTF-8 与 UTF-16 互转、读写宽/窄环境变量、定义五个编译期默认宏，并提供 `log_level_index` 与 `hex_nibble`。它们是四层配置合并的基础设施：转换失败或变量为空统一返回空串，由上层以 `E_ARG`/`E_VERIFY` 分类；`hex_nibble` 为 `--arg-hex` 提供逐字符十六进制校验。

```cpp
// BofCoffLoader.cpp 第 9/16 段：编码转换、环境变量与合并辅助函数
// utf8_to_wide：把 UTF-8 字符串转换为 UTF-16LE 宽串供 Win32 宽字符 API 使用。输入 s，返回宽串；输入为空或 MultiByteToWideChar 失败返回空串，调用方需自行区分空值场景。
static std::wstring utf8_to_wide(const std::string& s) { // UTF-8 → UTF-16LE 宽字符
// 空串直接返回，避免对空缓冲取地址。
    if (s.empty()) return L"";
// 第一次调用以 nullptr 缓冲查询所需 wchar_t 数（含结尾 NUL）。
    int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, nullptr, 0); if (n <= 0) return L"";
// 按查询长度分配并执行转换。
    std::wstring w(static_cast<size_t>(n), L'\0'); MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, &w[0], n);
// n 包含 NUL，resize 掉最后一位得到实际宽字符长度。
    w.resize(static_cast<size_t>(n - 1)); return w;
}
// wide_to_utf8：把宽串转换为 UTF-8，用于把宽字符模块名与配置文本比较。输入 w，返回 UTF-8 串；空输入或转换失败返回空串。
static std::string wide_to_utf8(const std::wstring& w) {
// 空宽串直接返回空串。
    if (w.empty()) return "";
// 先查询所需字节数（含结尾 NUL）。
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, nullptr, 0, nullptr, nullptr); if (n <= 0) return "";
// 分配并按 UTF-8 转换。
    std::string s(static_cast<size_t>(n), '\0'); WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, &s[0], n, nullptr, nullptr);
// 去掉转换结果末尾的 NUL。
    s.resize(static_cast<size_t>(n - 1)); return s;
}
// get_env_w：读取宽字符环境变量。输入 name，返回内容宽串；未设置或为空串返回 L""，不区分「未设置」与「空值」。
static std::wstring get_env_w(const wchar_t* name) { // 读取宽字符环境变量，未设置返回空串
// 第一次调用取长度；n<=1 说明未设置或仅含 NUL。
    DWORD n = GetEnvironmentVariableW(name, nullptr, 0); if (n <= 1) return L"";
// 按长度分配后再次读取，失败返回空串。
    std::wstring v(static_cast<size_t>(n), L'\0'); if (GetEnvironmentVariableW(name, &v[0], n) == 0) return L"";
// 去掉结尾 NUL。
    v.resize(static_cast<size_t>(n - 1)); return v;
}
// get_env_a：读取 ANSI 环境变量，语义与 get_env_w 相同；用于 CSKF_ENTRY_SYMBOL/CSKF_ARG_HEX/CSKF_LOG_LEVEL 等纯 ASCII 变量。
static std::string get_env_a(const char* name) {
    DWORD n = GetEnvironmentVariableA(name, nullptr, 0); if (n <= 1) return "";
    std::string v(static_cast<size_t>(n), '\0'); if (GetEnvironmentVariableA(name, &v[0], n) == 0) return "";
    v.resize(static_cast<size_t>(n - 1)); return v;
}
// 编译期默认宏（隔离靶场占位值）：仅当命令行、CSKF_* 环境变量与 JSON 均未提供时兜底；五个宏放在同一个 #ifndef 内，外部 /D 覆盖时须同时定义全部。
// 编译期默认宏（隔离靶场值）；外部 /D 覆盖时须同时定义全部五个
// 以首个宏作为总开关，保证五个默认值整体启用或整体外部覆盖。
#ifndef CSKF_COFF_OBJECT_DEFAULT
#define CSKF_COFF_OBJECT_DEFAULT "./lab/demo.o"
#define CSKF_ENTRY_SYMBOL_DEFAULT "go"
#define CSKF_ARG_HEX_DEFAULT ""
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
// log_level_index：把日志级别名映射为 0..3 阈值下标。输入 s，返回 0=DEBUG/1=INFO/2=WARN/3=ERROR；无法识别返回 -1，wmain 据此归 E_VERIFY(3)。
static int log_level_index(const std::string& s) {
// 严格精确匹配四个合法级别名，其余一律 -1。
    if (s == "DEBUG") return 0; if (s == "INFO") return 1; if (s == "WARN") return 2; if (s == "ERROR") return 3; return -1;
}
// hex_nibble：把单个十六进制字符解码为 0..15。输入 c 与输出引用 v；合法返回 true 并写入 v，否则返回 false 且不修改 v。
static bool hex_nibble(char c, uint8_t& v) {
// 0-9 直接减去字符 0。
    if (c >= '0' && c <= '9') { v = static_cast<uint8_t>(c - '0'); return true; }
// a-f 加 10。
    if (c >= 'a' && c <= 'f') { v = static_cast<uint8_t>(c - 'a' + 10); return true; }
// A-F 加 10。
    if (c >= 'A' && c <= 'F') { v = static_cast<uint8_t>(c - 'A' + 10); return true; }
// 非十六进制字符返回 false，供 --arg-hex 校验拒绝非法输入。
    return false;
}
```
条件：见卡头前提；本段为纯本地编码计算与环境变量读取，另需 `/D` 覆盖默认宏时五个宏同时定义。
检测/噪声：无独立行为，随主流程（配置合并与命令行解析）触发；读取环境变量属于本机操作，不产生文件或进程事件。

### 10. COFF 只读视图与符号名/外部符号分类

本段定义 `CoffView` 与边界/对齐/重定位类型辅助函数，实现 `get_symbol_name`（短名内联或 STRING 表长名）与 `classify_external`（`__imp_`、Beacon 内建、`LIB$Func@N`、`__imp_*` 内核 API 分类）。输入为已读入的文件字节与视图，输出为符号名或分类结果；越界、无 NUL 结尾或无法分类均返回失败，供 `validate_coff` 归 `E_VERIFY`。

```cpp
// BofCoffLoader.cpp 第 10/16 段：COFF 只读视图与符号名/外部符号分类
// 5) COFF 静态校验与视图：--selftest 在此止步，不分配内存、不加载 DLL
// CoffView：指向已读入 COFF 字节的只读视图，汇总节表、STRING 表范围与各节按页跨度。
struct CoffView {
// hdr/secs 为文件缓冲内 IMAGE_FILE_HEADER 与 IMAGE_SECTION_HEADER 的指针，仅在输入缓冲存活期间有效。
    const IMAGE_FILE_HEADER* hdr = nullptr; const IMAGE_SECTION_HEADER* secs = nullptr;
// strtabOff/strtabSize 定位 STRING 表；span 为逐节对齐跨度，totalSpan 为连续区域总长。
    uint32_t strtabOff = 0, strtabSize = 0; std::vector<uint32_t> span; uint64_t totalSpan = 0;
};
// rd_u32：从偏移 off 按小端读取 4 字节无符号整数（x64 小端直接 memcpy）；调用方已保证 off+4 在文件范围内。
static uint32_t rd_u32(const std::vector<uint8_t>& d, size_t off) { uint32_t v = 0; memcpy(&v, d.data() + off, 4); return v; }
// align_up：把 v 向上对齐到 2 的幂 a；要求 a 为 2 的幂且调用方确保不溢出，用于节跨度与公共符号块 16 字节对齐。
static uint64_t align_up(uint64_t v, uint64_t a) { return (v + a - 1) & ~(a - 1); }
// range_ok：检查 [off, off+len) 是否完全落在 total 内，用减法避免 off+len 溢出；用于所有文件与节内偏移校验。
static bool range_ok(uint64_t off, uint64_t len, uint64_t total) { return off <= total && len <= total - off; }
// supported_reloc：仅接受静态校验所需的重定位类型集合（ABSOLUTE 与 ADDR64/ADDR32/ADDR32NB/REL32..REL32_5）。
static bool supported_reloc(uint16_t t) { return t == 0 || (t >= 0x0001 && t <= 0x0009); }
// get_symbol_name：按符号下标 idx 读取短名或 STRING 表长名。输入 d/v/idx 与输出 out；返回 true 表示取得非空符号名；idx 越界、长名偏移非法或 STRING 表内无 NUL 结尾返回 false。
static bool get_symbol_name(const std::vector<uint8_t>& d, const CoffView& v, uint32_t idx, std::string& out) {
// 下标必须小于符号总数。
    if (idx >= v.hdr->NumberOfSymbols) return false;
// 符号表起点 + idx*18 定位主记录；sizeof(CoffSymbol) 已由 static_assert 锁定为 18。
    const CoffSymbol* s = reinterpret_cast<const CoffSymbol*>(
        d.data() + static_cast<size_t>(v.hdr->PointerToSymbolTable) + static_cast<size_t>(idx) * sizeof(CoffSymbol));
// 长名标志：Name.Long[0]==0 时 Name.Long[1] 为 STRING 表内偏移，须 >=4（跳过长度字段）且 < strtabSize。
    if (s->Name.Long[0] == 0) { // 长名：后 4 字节为 STRING 表偏移，须在表内 NUL 结尾
// 越界偏移直接拒绝。
        uint32_t off = s->Name.Long[1]; if (off < 4 || off >= v.strtabSize) return false;
// 从 STRING 表偏移处取 C 串起始指针。
        const char* p = reinterpret_cast<const char*>(d.data() + v.strtabOff + off);
// lim 为到 STRING 表末尾的可用字节数，n 统计到 NUL 的长度。
        size_t lim = static_cast<size_t>(v.strtabSize - off), n = 0;
// 在 STRING 表边界内查找 NUL 终止符。
        while (n < lim && p[n] != '\0') ++n;
// 未在表内找到 NUL 说明长名截断，拒绝。
        if (n == lim) return false;
// 拷贝长名内容。
        out.assign(p, n);
// 短名：8 字节内联，第 8 字节可能为 NUL 或无 NUL。
    } else { // 8 字节短名可能无 NUL，补终止符
// 先按 8 字节拷贝，再截断到首个 NUL。
        out.assign(s->Name.Short, 8);
// 找到 NUL 时截断，无 NUL 时保留完整 8 字节短名。
        size_t nul = out.find('\0'); if (nul != std::string::npos) out.resize(nul);
    }
// 空符号名无意义，按解析失败处理。
    return !out.empty();
}
// ExtKind：外部符号分类枚举，Beacon 内建 / LIB$Func@N / __imp_ 内核 API / 无法分类。
enum class ExtKind { Beacon, LibFunc, ImpKernel32, Unknown };
// 外部符号分类（selftest 只分类不取址）：Beacon 内建 / LIB$Func@N / __imp_ 内核 API
// classify_external：解析外部符号名。输入 raw 与 Beacon 绑定表，输出 lib/func；返回 ExtKind：剥离 __imp_ 后精确匹配绑定表为 Beacon，匹配 LIB$Func@N 为 LibFunc，剩余 __imp_* 归 ImpKernel32（kernel32.dll），其余 Unknown。
static ExtKind classify_external(const std::string& raw, const std::vector<ApiBinding>& table,
                                 std::string& lib, std::string& func) {
// bare 为剥离前缀后的待匹配名，hasImp 记录是否带有 __imp_。
    std::string bare = raw; bool hasImp = false;
// 剥离 __imp_ 前缀（导入地址表约定），仅剥离一次。
    if (bare.compare(0, 6, "__imp_") == 0) { bare = bare.substr(6); hasImp = true; }
// 剥离后为空串无法分类。
    if (bare.empty()) return ExtKind::Unknown;
// 先精确匹配 Beacon 函数指针表，且要求表项地址非空。
    for (const auto& e : table) if (bare == e.name && e.addr != nullptr) return ExtKind::Beacon;
// 定位 LIB$Func@N 形式的 $ 与 @ 分隔符。
    size_t dollar = bare.find('$'), at = bare.rfind('@');
// 要求 $ 在 @ 之前且两侧库名/函数名非空，@ 后还有数字。
    if (dollar != std::string::npos && at != std::string::npos && at > dollar + 1 && at + 1 < bare.size()) {
// 拆出库名 l 与函数名 f。
        std::string l = bare.substr(0, dollar), f = bare.substr(dollar + 1, at - dollar - 1);
// 校验 @ 后全为十进制数字（stdcall 栈字节数）。
        bool digits = true;
// 出现非数字字符则不是 LIB$Func@N 形式。
        for (size_t k = at + 1; k < bare.size(); ++k) if (!isdigit(static_cast<unsigned char>(bare[k]))) digits = false;
// 格式合法则输出 lib/func 并返回 LibFunc。
        if (digits && !l.empty() && !f.empty()) { lib = l; func = f; return ExtKind::LibFunc; }
    }
// 带 __imp_ 但未匹配前两类时，按 kernel32.dll 的同名导出处理。
    if (hasImp) { lib = "kernel32.dll"; func = bare; return ExtKind::ImpKernel32; }
// 其余无法分类的符号归 Unknown，由 validate_coff 归 E_VERIFY。
    return ExtKind::Unknown;
}
```
条件：见卡头前提；本段为纯内存只读计算，输入符号表与 STRING 表须已通过 `validate_coff` 的范围检查。
检测/噪声：无独立行为，随主流程（COFF 静态校验与重定位）触发；不产生系统遥测事件。

### 11. COFF 静态校验 validate_coff

本段校验 `IMAGE_FILE_HEADER`、节表、符号表、STRING 表及每条 10 字节重定位记录，并计算各节按页跨度与总跨度。输入为文件字节与 Beacon 绑定表，输出 `CoffView`；任何越界、非 AMD64、可选头非 0、跨度超限或不支持的重定位/外部符号都写 `E_VERIFY` 原因并返回 `false`，`--selftest` 在此止步。

```cpp
// BofCoffLoader.cpp 第 11/16 段：COFF 静态校验 validate_coff
static bool validate_coff(const std::vector<uint8_t>& d, const std::vector<ApiBinding>& table,
                          CoffView& v, const Logger& log, std::string& err) {
// 文件至少要容纳 20 字节 IMAGE_FILE_HEADER。
    if (d.size() < sizeof(IMAGE_FILE_HEADER)) { err = "E_VERIFY: file smaller than COFF header"; return false; }
// 文件头位于偏移 0，视作 IMAGE_FILE_HEADER 只读视图。
    v.hdr = reinterpret_cast<const IMAGE_FILE_HEADER*>(d.data());
// Machine 必须为 AMD64（0x8664），与加载器位宽一致。
    if (v.hdr->Machine != IMAGE_FILE_MACHINE_AMD64) { err = "E_VERIFY: Machine is not AMD64"; return false; }
// SizeOfOptionalHeader 必须为 0：这是 COFF 对象与 PE 映像的分界。
    if (v.hdr->SizeOfOptionalHeader != 0) { err = "E_VERIFY: SizeOfOptionalHeader must be 0"; return false; } // 区分 PE 映像
// 节数须在 1–96。
    uint32_t ns = v.hdr->NumberOfSections; // 节数须在 1–96
// 拒绝 0 节或超过 kMaxSections 的异常对象。
    if (ns == 0 || ns > kMaxSections) { err = "E_VERIFY: NumberOfSections out of range"; return false; }
// 节表紧随文件头，起点固定 20（20 + SizeOfOptionalHeader）。
    uint64_t secOff = sizeof(IMAGE_FILE_HEADER) + v.hdr->SizeOfOptionalHeader; // 对象文件固定为 20
// 节表总字节数 = 节数 × 40。
    uint64_t secBytes = static_cast<uint64_t>(ns) * sizeof(IMAGE_SECTION_HEADER);
// 节表范围必须在文件内，防止后续解引用越界。
    if (!range_ok(secOff, secBytes, d.size())) { err = "E_VERIFY: section table out of bounds"; return false; }
// 保存经范围校验的节表指针。
    v.secs = reinterpret_cast<const IMAGE_SECTION_HEADER*>(d.data() + secOff);
// 初始化逐节跨度数组与总跨度。
    v.span.assign(ns, 0); v.totalSpan = 0;
// 读取符号表总数与文件偏移。
    uint32_t nSym = v.hdr->NumberOfSymbols, symOff = v.hdr->PointerToSymbolTable;
// 符号数上限 200000，防止超大符号表导致遍历或内存开销失控。
    if (nSym > kMaxSymbols) { err = "E_VERIFY: NumberOfSymbols too large"; return false; }
// 有符号表时才校验符号表与 STRING 表。
    if (nSym > 0) {
// 符号表必须在文件内且位于节表之后，18 字节每条。
        if (!range_ok(symOff, static_cast<uint64_t>(nSym) * sizeof(CoffSymbol), d.size()) || symOff < secOff + secBytes)
// 符号表范围或位置非法归 E_VERIFY。
            { err = "E_VERIFY: symbol table invalid"; return false; }
// STRING 表紧随符号表末尾。
        v.strtabOff = symOff + static_cast<uint32_t>(nSym) * sizeof(CoffSymbol); // STRING 表紧随符号表
// 至少要能读出 STRING 表 4 字节长度字段。
        if (!range_ok(v.strtabOff, 4, d.size())) { err = "E_VERIFY: missing STRING table size"; return false; }
// 前 4 字节为含自身在内的总长度。
        v.strtabSize = rd_u32(d, v.strtabOff); // 前 4 字节为含自身在内的总长度
// 长度至少 4 且整个 STRING 表落在文件内。
        if (v.strtabSize < 4 || !range_ok(v.strtabOff, v.strtabSize, d.size())) { err = "E_VERIFY: STRING table invalid"; return false; }
    }
// 阶段 1：逐节核对原始数据与重定位表文件范围，并计算按页对齐跨度。
    for (uint32_t i = 0; i < ns; ++i) { // 节边界与按页对齐跨度
// 当前节头。
        const IMAGE_SECTION_HEADER& s = v.secs[i];
// 有已初始化数据时，PointerToRawData + SizeOfRawData 不得越出文件。
        if (s.SizeOfRawData && !range_ok(s.PointerToRawData, s.SizeOfRawData, d.size())) { err = "E_VERIFY: raw data out of bounds"; return false; }
// 有重定位记录时，10 字节 × 条数的表不得越出文件。
        if (s.NumberOfRelocations && !range_ok(s.PointerToRelocations, static_cast<uint64_t>(s.NumberOfRelocations) * sizeof(CoffReloc), d.size()))
// 重定位表越界归 E_VERIFY。
            { err = "E_VERIFY: reloc table out of bounds"; return false; }
// 虚拟跨度取 VirtualSize 与 SizeOfRawData 较大者，再按 0x1000 向上对齐。
        uint64_t sp = align_up(std::max(s.VirtualSize, s.SizeOfRawData), kPage);
// 单节跨度不能为 0 或超过 64 MiB。
        if (sp == 0 || sp > 64ull << 20) { err = "E_VERIFY: section span invalid"; return false; }
// 记录本节跨度并累加总跨度。
        v.span[i] = static_cast<uint32_t>(sp); v.totalSpan += sp;
// 总跨度超过 256 MiB 拒绝，防止物理内存耗尽。
        if (v.totalSpan > kMaxRegion) { err = "E_VERIFY: total span exceeds 256 MiB"; return false; }
    }
// 阶段 2：逐条核对重定位类型、重定位点范围、符号下标与符号目标合法性。
    for (uint32_t i = 0; i < ns; ++i) { // 逐条核对重定位记录
// 当前节头。
        const IMAGE_SECTION_HEADER& s = v.secs[i];
// 遍历本节的每条 10 字节重定位记录。
        for (uint32_t j = 0; j < s.NumberOfRelocations; ++j) {
// 按 PointerToRelocations + j*10 定位记录，避免未对齐直接解引用。
            const CoffReloc* r = reinterpret_cast<const CoffReloc*>(
                d.data() + static_cast<size_t>(s.PointerToRelocations) + static_cast<size_t>(j) * sizeof(CoffReloc));
// ADDR64 占 8 字节，ABSOLUTE 占 0 字节，其余支持类型占 4 字节。
            uint32_t width = (r->Type == 0x0001) ? 8 : (r->Type == 0x0000 ? 0 : 4);
// 类型必须受支持，且重定位点及写入宽度必须落在本节跨度内。
            if (!supported_reloc(r->Type) || !range_ok(r->VirtualAddress, width, v.span[i]))
// 不支持的类型或越界重定位点归 E_VERIFY。
                { err = "E_VERIFY: unsupported relocation or site out of section"; return false; }
// 目标符号下标必须小于符号总数。
            if (r->SymbolTableIndex >= nSym) { err = "E_VERIFY: SymbolTableIndex out of range"; return false; }
// 定位目标符号主记录（18 字节）。
            const CoffSymbol* sym = reinterpret_cast<const CoffSymbol*>(
                d.data() + static_cast<size_t>(symOff) + static_cast<size_t>(r->SymbolTableIndex) * sizeof(CoffSymbol));
// 符号名缓冲。
            std::string name;
// 短名/长名解析失败归 E_VERIFY。
            if (!get_symbol_name(d, v, r->SymbolTableIndex, name)) { err = "E_VERIFY: bad symbol name"; return false; }
// 已定义符号：SectionNumber > 0，目标须落在本节跨度内。
            if (sym->SectionNumber > 0) {
// 节号从 1 开始，转为 0 基下标。
                uint32_t sn = static_cast<uint32_t>(sym->SectionNumber);
// 节号越界或 Value 超出目标节跨度即拒绝。
                if (sn > ns || sym->Value >= v.span[sn - 1]) { err = "E_VERIFY: defined symbol outside section"; return false; }
// 未定义外部符号：SectionNumber==0 且 Value==0，须可分类到三类约定来源。
            } else if (sym->SectionNumber == 0 && sym->Value == 0) {
// 接收分类输出的库名与函数名。
                std::string lib, func;
// 无法分类的外部符号归 E_VERIFY，错误文本只保留前 64 字符。
                if (classify_external(name, table, lib, func) == ExtKind::Unknown)
// 分类失败返回 false。
                    { err = "E_VERIFY: unresolvable external symbol " + name.substr(0, 64); return false; }
// common/debug/absolute 等本卡不支持的符号形式直接拒绝。
            } else { err = "E_VERIFY: unsupported common/debug/absolute symbol"; return false; }
        }
    }
// 全部静态校验通过：输出 coff.verified 摘要（仅文件字节数），不打印符号内容。
    log.emit(1, "coff.verified", 0, "COFF AMD64 verified", nullptr, static_cast<long long>(d.size()));
// 返回结构合法。
    return true;
}
```
条件：见卡头前提；本段另需输入为已读入且 ≤16 MiB 的对象文件；纯内存只读校验，不分配可执行内存、不调用 `LoadLibraryW`/`GetProcAddress`、不执行入口。
检测/噪声：无独立行为，随主流程（COFF 静态校验与 `--selftest`）触发；仅输出 `coff.verified` 自产日志（bytes 为文件字节数），不产生文件、进程或模块加载事件。

### 12. 导入 DLL 白名单与外部符号取址

本段实现 `dll_allowed`/`load_allowed_dll` 系统库白名单护栏与 `resolve_external` 外部符号解析，另提供 `cstr_in_span` 节内 C 串边界检查。输入是外部符号名或 DLL 名，输出为 `HMODULE`/函数地址或错误文本；白名单仅允许五个系统 DLL 的裸名且禁止路径分隔符与 `..`，所有加载句柄登记到守卫并在退出时逆序释放。

```cpp
// BofCoffLoader.cpp 第 12/16 段：导入 DLL 白名单与外部符号取址
// 6) 外部符号与 IMAGE_IMPORT_DESCRIPTOR 解析（仅非 selftest 路径）
// dll_allowed：导入 DLL 白名单护栏。输入 dll 名，返回 true 仅当不含路径分隔符与 ".." 且小写后属于五个系统库之一，防止加载任意路径模块。
static bool dll_allowed(const std::string& name) { // 白名单：禁止任意路径加载
// 拒绝绝对路径、相对路径与目录穿越，只允许裸 DLL 名。
    if (name.find_first_of("\\/") != std::string::npos || name.find("..") != std::string::npos) return false;
// 转小写做不区分大小写的白名单比较。
    std::string low = name;
// 逐字符转小写（unsigned char 避免负数下标）。
    for (char& c : low) c = static_cast<char>(tolower(static_cast<unsigned char>(c)));
// 仅允许 kernel32/user32/advapi32/msvcrt/ucrtbase 这五个系统 DLL。
    return low == "kernel32.dll" || low == "user32.dll" || low == "advapi32.dll" ||
           low == "msvcrt.dll" || low == "ucrtbase.dll";
}
// load_allowed_dll：经白名单校验后加载 DLL 并登记到守卫。输入 name 与 g；返回 HMODULE，白名单拒绝或加载失败返回 nullptr；同名已加载模块直接复用，所有句柄由 guard 逆序 FreeLibrary。
static HMODULE load_allowed_dll(const std::string& name, LoaderGuard& g) {
// 白名单不通过直接拒绝，不调用 LoadLibraryW。
    if (!dll_allowed(name)) return nullptr;
// 按宽字符模块名与已记录名逐个比对，避免重复加载与重复释放。
    for (size_t k = 0; k < g.modNames.size(); ++k) if (wide_to_utf8(g.modNames[k]) == name) return g.mods[k];
// 名称转 UTF-16 供 LoadLibraryW 使用。
    std::wstring w = utf8_to_wide(name);
// 仅系统库裸名到达此调用；句柄交由 guard 管理。
    HMODULE h = LoadLibraryW(w.c_str()); // 由 guard 记录并在结束时逆序 FreeLibrary
// 成功时同时记录宽名与句柄，供去重与逆序释放。
    if (h) { g.modNames.push_back(w); g.mods.push_back(h); }
// 返回句柄或 nullptr。
    return h;
}
// resolve_external：把外部符号名解析为运行时地址。输入 raw/table/g 与输出 err；Beacon 类直接返回函数指针表项；其他按 classify_external 结果加载白名单 DLL 并 GetProcAddress；任一失败写 E_VERIFY 原因并返回 nullptr。
static void* resolve_external(const std::string& raw, const std::vector<ApiBinding>& table,
                              LoaderGuard& g, std::string& err) {
// 接收分类输出的库名与函数名。
    std::string lib, func;
// 先按与 selftest 相同的规则分类。
    ExtKind k = classify_external(raw, table, lib, func);
// Beacon 内建 API：不加载 DLL，直接绑定加载器实现的桩函数。
    if (k == ExtKind::Beacon) {
// 去掉 __imp_ 前缀再匹配绑定表。
        std::string bare = (raw.compare(0, 6, "__imp_") == 0) ? raw.substr(6) : raw;
// 命中即返回表内函数指针。
        for (const auto& e : table) if (bare == e.name) return e.addr;
    }
// 其他类型按 lib/func 加载 DLL（ImpKernel32 的 lib 已设为 kernel32.dll）。
    HMODULE h = load_allowed_dll(lib, g);
// 加载失败写 E_VERIFY（错误文本截断到 64 字符）。
    if (!h) { err = "E_VERIFY: LoadLibraryW failed for " + lib.substr(0, 64); return nullptr; }
// @N 已在分类时剥离，此处按 ANSI 函数名取址。
    void* p = GetProcAddress(h, func.c_str()); // @N 已在分类时剥离
// 导出缺失写 E_VERIFY（错误文本截断到 64 字符）。
    if (!p) { err = "E_VERIFY: GetProcAddress failed for " + func.substr(0, 64); return nullptr; }
// 返回解析到的函数地址。
    return p;
}
// cstr_in_span：校验节内偏移 off 处存在以 NUL 结尾的 C 字符串。输入 base/off/span，返回节内安全指针或 nullptr。
static const char* cstr_in_span(uint8_t* base, uint32_t off, uint32_t span) {
// 偏移不得越过本节跨度。
    if (off >= span) return nullptr;
// 定位到节内偏移处。
    const char* p = reinterpret_cast<const char*>(base + off);
// memchr 在剩余字节内查找 NUL，未找到说明字符串越界，返回 nullptr。
    return memchr(p, '\0', span - off) ? p : nullptr; // 字符串必须在节内 NUL 结尾
}
```
条件：见卡头前提；本段仅在非 `--selftest` 且已通过 `--lab-ack` 的路径执行，另需导入 DLL 属于五个系统库白名单且导出存在。
检测/噪声：按导入表或外部符号触发 `LoadLibraryW`/`GetProcAddress`（Sysmon 7 仅对导入的系统 DLL 产生 ImageLoad，COFF 主体无模块加载事件）；白名单拒绝时不触发加载。

### 13. IMAGE_IMPORT_DESCRIPTOR 解析与 IAT 填充

本段扫描各节中的 20 字节 `IMAGE_IMPORT_DESCRIPTOR` 数组，按白名单 DLL 名 `LoadLibraryW`，再遍历 `OriginalFirstThunk`（为 0 时退回 `FirstThunk`）按序号或 `IMAGE_IMPORT_BY_NAME` 名称 `GetProcAddress`，结果写入 `FirstThunk` 对应槽位。COFF 对象中描述符的 `Name`/`Thunk` 字段均解释为本节内偏移而非 PE RVA；全零描述符或全零 thunk 为终止项。

```cpp
// BofCoffLoader.cpp 第 13/16 段：IMAGE_IMPORT_DESCRIPTOR 解析与 IAT 填充
static bool resolve_import_descriptors(const CoffView& v, const std::vector<uint8_t*>& bases,
                                       LoaderGuard& g, const Logger& log, std::string& err) {
// 累计已解析的导入函数个数，供 import.done 日志使用。
    uint32_t procs = 0;
// 逐节扫描可容纳 20 字节描述符的节。
    for (uint32_t si = 0; si < v.hdr->NumberOfSections; ++si) {
// 小于单个描述符长度的节跳过。
        if (v.span[si] < sizeof(IMAGE_IMPORT_DESCRIPTOR)) continue;
// 取本节运行时基址，描述符字段相对该基址按节内偏移解释。
        uint8_t* base = bases[si]; // COFF 对象中描述符 Name/Thunk 均解释为本节内偏移
// 按 20 字节步长遍历本节，直到终止项或节尾。
        for (uint32_t off = 0; off + sizeof(IMAGE_IMPORT_DESCRIPTOR) <= v.span[si]; off += sizeof(IMAGE_IMPORT_DESCRIPTOR)) {
// 按 20 字节 IMAGE_IMPORT_DESCRIPTOR 视图读取当前描述符。
            const IMAGE_IMPORT_DESCRIPTOR* desc = reinterpret_cast<const IMAGE_IMPORT_DESCRIPTOR*>(base + off);
// 五个字段全零为导入表终止项。
            if (desc->Name == 0 && desc->OriginalFirstThunk == 0 && desc->FirstThunk == 0 &&
// 全零终止项：结束本节扫描。
                desc->TimeDateStamp == 0 && desc->ForwarderChain == 0) break; // 全零终止项
// 读取节内 NUL 结尾的 DLL 名。
            const char* dllName = cstr_in_span(base, desc->Name, v.span[si]);
// 名称缺失或不在白名单时视为非导入表数据，停止扫描本节而不报错。
            if (!dllName || !dll_allowed(dllName)) break; // 非导入表数据，停止扫描本节
// 经白名单校验加载 DLL 并登记到 guard。
            HMODULE h = load_allowed_dll(dllName, g);
// 加载失败归 E_VERIFY。
            if (!h) { err = "E_VERIFY: import LoadLibraryW failed"; return false; }
// 查名字表优先使用 OriginalFirstThunk，为 0 时退回 FirstThunk。
            uint32_t intOff = desc->OriginalFirstThunk ? desc->OriginalFirstThunk : desc->FirstThunk;
// IAT 写入目标固定为 FirstThunk。
            uint32_t iatOff = desc->FirstThunk;
// 两个 thunk 数组起始处须能容纳至少一个 8 字节项。
            if (!range_ok(intOff, 8, v.span[si]) || !range_ok(iatOff, 8, v.span[si])) {
// thunk 偏移越界归 E_VERIFY。
                err = "E_VERIFY: import thunk offset out of section"; return false;
            }
// INT 只读视图与 IAT 可写视图。
            const IMAGE_THUNK_DATA64* ints = reinterpret_cast<const IMAGE_THUNK_DATA64*>(base + intOff);
// 同上，指向 FirstThunk 对应的可写槽位。
            IMAGE_THUNK_DATA64* iats = reinterpret_cast<IMAGE_THUNK_DATA64*>(base + iatOff);
// 以较小的起始偏移计算本节内最多可容纳的 8 字节 thunk 数，防止越界循环。
            uint32_t maxThunks = (v.span[si] - std::min(intOff, iatOff)) / sizeof(IMAGE_THUNK_DATA64);
// 逐 thunk 解析，直到全零终止项。
            for (uint32_t k = 0; k < maxThunks; ++k) {
// 读取 8 字节 thunk 值。
                uint64_t ord = ints[k].u1.Ordinal;
// 全零 thunk 表示本描述符结束。
                if (ord == 0) break; // INT/IAT 以全零 thunk 终止
// 函数地址缓冲。
                FARPROC proc = nullptr;
// 最高位（IMAGE_SNAP_BY_ORDINAL64）置位表示按序号导入，低 16 位为序号。
                if (IMAGE_SNAP_BY_ORDINAL64(ord)) { // 最高位置位按序号，低 16 位为序号
// 用 MAKEINTRESOURCEA 把序号传给 GetProcAddress。
                    proc = GetProcAddress(h, MAKEINTRESOURCEA(IMAGE_ORDINAL64(ord)));
// 否则按名称导入：AddressOfData 为节内偏移，指向 2 字节 Hint + ANSI 函数名。
                } else {
// 读取 IMAGE_IMPORT_BY_NAME 的节内偏移。
                    uint32_t ibnOff = static_cast<uint32_t>(ints[k].u1.AddressOfData);
// 至少要有 2 字节 Hint 与名称起始字节，越界归 E_VERIFY。
                    if (!range_ok(ibnOff, sizeof(IMAGE_IMPORT_BY_NAME), v.span[si])) { err = "E_VERIFY: IMAGE_IMPORT_BY_NAME out of section"; return false; }
// 跳过 2 字节 Hint 后校验函数名在节内 NUL 结尾。
                    const char* fn = cstr_in_span(base, ibnOff + 2, v.span[si]); // 先校验边界；Hint 占 2 字节，名称自 +2 起
// 名称未终止归 E_VERIFY。
                    if (!fn) { err = "E_VERIFY: import function name not terminated"; return false; }
// 按 ANSI 函数名取址。
                    proc = GetProcAddress(h, fn);
                }
// 按序号或按名称取址失败均归 E_VERIFY。
                if (!proc) { err = "E_VERIFY: import GetProcAddress failed"; return false; }
// 把解析到的函数地址写入 FirstThunk 对应 IAT 槽位。
                iats[k].u1.Function = reinterpret_cast<uint64_t>(proc); // 填充 IAT 槽位
// 累计成功解析的函数数。
                ++procs;
            }
        }
    }
// 仅在确有解析到函数时输出 import.done，bytes 为函数个数。
    if (procs) log.emit(1, "import.done", 0, "import descriptors resolved", nullptr, procs);
// 全部描述符解析成功。
    return true;
}
```
条件：见卡头前提；本段另需已通过 `--lab-ack`、重定位已完成（描述符字段可能带重定位），且所有导入 DLL/函数均在白名单与系统导出中存在。
检测/噪声：按导入表触发 `LoadLibraryW`/`GetProcAddress`（Sysmon 7 可对白名单系统 DLL 记录 ImageLoad）；成功时输出 `import.done`，bytes 为已解析函数个数，不打印 DLL 名或函数名。

### 14. 节保护映射与 AMD64 重定位应用

本段把节特征映射为 `PAGE_*` 保护常量，并逐条应用 AMD64 COFF 重定位：已定义符号取 `bases[SectionNumber-1] + Value`，外部符号经 `resolve_external` 取运行时地址，再按 `ADDR64`（8 字节）、`ADDR32`/`ADDR32NB`（4 字节并检 32 位截断）、`REL32..REL32_5`（有符号 32 位位移并检溢出）改写重定位点；`ABSOLUTE` 为空操作。重定位在解析导入之前执行，因为导入描述符字段本身可能带重定位。

```cpp
// BofCoffLoader.cpp 第 14/16 段：节保护映射与 AMD64 重定位应用
// 7) 重定位应用与节保护切换
// protection_from_characteristics：把节特征 IMAGE_SCN_MEM_* 映射为 VirtualProtect 保护常量。输入 ch，返回 PAGE_* 组合；可执行节仅在其同时声明可写时返回 PAGE_EXECUTE_READWRITE，IMAGE_SCN_MEM_NOT_CACHED 追加 PAGE_NOCACHE。
static DWORD protection_from_characteristics(uint32_t ch) {
// 拆解执行、读、写三个内存权限位。
    bool x = (ch & IMAGE_SCN_MEM_EXECUTE) != 0, r = (ch & IMAGE_SCN_MEM_READ) != 0, w = (ch & IMAGE_SCN_MEM_WRITE) != 0;
// 可执行时按写/读位选 PAGE_EXECUTE_READWRITE/READ/EXECUTE；其余进入不可执行分支。
    DWORD p = x ? (w ? PAGE_EXECUTE_READWRITE : (r ? PAGE_EXECUTE_READ : PAGE_EXECUTE))
// 不可执行时按写/读位选 PAGE_READWRITE/PAGE_READONLY/PAGE_NOACCESS。
                : (w ? PAGE_READWRITE : (r ? PAGE_READONLY : PAGE_NOACCESS));
// 不缓存标志追加 PAGE_NOCACHE，不改变执行/读写位。
    if (ch & IMAGE_SCN_MEM_NOT_CACHED) p |= PAGE_NOCACHE;
// 返回最终保护常量。
    return p;
}
// apply_relocations：对已复制的各节应用 AMD64 COFF 重定位。输入 d（文件字节）、v（视图）、bases（各节基址）、region（连续区域基址）、table（Beacon 绑定表）与 guard，输出 err；返回 true 表示全部成功，失败写 E_VERIFY 原因并返回 false。
static bool apply_relocations(const std::vector<uint8_t>& d, const CoffView& v,
                              const std::vector<uint8_t*>& bases, uint8_t* region,
                              const std::vector<ApiBinding>& table, LoaderGuard& g,
                              const Logger& log, std::string& err) {
// 累计已应用的重定位条数，供 reloc.done 日志使用。
    uint64_t count = 0;
// 逐节遍历。
    for (uint32_t si = 0; si < v.hdr->NumberOfSections; ++si) {
// 当前节头。
        const IMAGE_SECTION_HEADER& s = v.secs[si];
// 逐条处理本节的 10 字节重定位记录。
        for (uint32_t j = 0; j < s.NumberOfRelocations; ++j) {
// 从文件缓冲按 PointerToRelocations + j*10 读取记录。
            const CoffReloc* r = reinterpret_cast<const CoffReloc*>(
                d.data() + static_cast<size_t>(s.PointerToRelocations) + static_cast<size_t>(j) * sizeof(CoffReloc));
// 按 SymbolTableIndex 定位目标符号主记录（18 字节）。
            const CoffSymbol* sym = reinterpret_cast<const CoffSymbol*>(
                d.data() + static_cast<size_t>(v.hdr->PointerToSymbolTable) + static_cast<size_t>(r->SymbolTableIndex) * sizeof(CoffSymbol));
// 重定位点地址 = 本节运行时基址 + VirtualAddress（节内偏移）。
            uint8_t* site = bases[si] + r->VirtualAddress; // VirtualAddress 为节内偏移
// 目标地址（节内符号或外部函数地址）。
            uintptr_t target = 0;
// 已定义符号：目标在对应节基址 + Value。
            if (sym->SectionNumber > 0) {
// SectionNumber 从 1 开始，Value 为节内偏移。
                target = reinterpret_cast<uintptr_t>(bases[sym->SectionNumber - 1] + sym->Value);
// 未定义外部符号：须解析符号名并取运行时地址。
            } else {
// 符号名缓冲。
                std::string name;
// 短名/长名解析失败归 E_VERIFY。
                if (!get_symbol_name(d, v, r->SymbolTableIndex, name)) { err = "E_VERIFY: bad external symbol"; return false; }
// 按 Beacon / LIB$Func@N / __imp_ 三类解析外部地址。
                void* addr = resolve_external(name, table, g, err);
// 解析失败时 err 已写入原因，直接返回 false。
                if (!addr) return false;
// 转为无符号地址便于后续加法运算。
                target = reinterpret_cast<uintptr_t>(addr);
            }
// 按 COFF 重定位类型分派；validate_coff 已保证类型受支持且写入宽度在本节内。
            switch (r->Type) {
// ABSOLUTE(0x0000)：填充/绝对值，不改目标字节。
            case 0x0000: break; // IMAGE_REL_AMD64_ABSOLUTE：填充/绝对值，不改
// ADDR64(0x0001)：8 字节绝对 VA；读原 addend 加 target 后写回，64 位无符号加法按 2^64 环绕。
            case 0x0001: { // ADDR64：8 字节绝对 VA；64 位无符号加法按 2^64 环绕
// memcpy 避免对可能未对齐的 site 做直接 8 字节解引用。
                uint64_t a = 0; memcpy(&a, site, 8); a += static_cast<uint64_t>(target); memcpy(site, &a, 8); break;
            }
// ADDR32(0x0002) 与 ADDR32NB(0x0003)：4 字节绝对地址；ADDR32NB 以连续区域基址作 RVA 原点，因为 COFF 对象无映像基址。
            case 0x0002: case 0x0003: { // ADDR32 / ADDR32NB（后者以连续区域基址作 RVA 原点）
// 读取 4 字节原 addend。
                uint32_t a = 0; memcpy(&a, site, 4);
// 计算加数：ADDR32NB 为 target - region，ADDR32 为 target。
                uint64_t baseVal = (r->Type == 0x0003) ? (static_cast<uint64_t>(target) - reinterpret_cast<uintptr_t>(region)) : static_cast<uint64_t>(target);
// 相加并做 32 位截断检查。
                uint64_t res = static_cast<uint64_t>(a) + baseVal;
// 超过 UINT32_MAX 说明无法用 32 位表示，归 E_VERIFY。
                if (res > UINT32_MAX) { err = "E_VERIFY: ADDR32/ADDR32NB target truncated"; return false; }
// 写回 4 字节结果。
                uint32_t v32 = static_cast<uint32_t>(res); memcpy(site, &v32, 4); break;
            }
// REL32(0x0004) 与 REL32_1..REL32_5(0x0005..0x0009)：相对重定位点之后 4+n 字节的有符号 32 位位移。
            case 0x0004: case 0x0005: case 0x0006: case 0x0007: case 0x0008: case 0x0009: {
// n 为类型相对 REL32 的偏移，对应指令末尾额外跳过的字节数。
                // REL32(_1.._5)：相对重定位点之后 4+n 字节的有符号 32 位位移，溢出即失败
// 读取原有 4 字节有符号 addend。
                uint32_t n = static_cast<uint32_t>(r->Type - 0x0004);
// 位移 = addend + target - (site + 4 + n)，用 64 位有符号计算避免中间溢出。
                int32_t a = 0; memcpy(&a, site, 4);
// 续上行：减去重定位点之后 4+n 字节的地址。
                int64_t disp = static_cast<int64_t>(a) + static_cast<int64_t>(target)
// 有符号 32 位溢出则归 E_VERIFY。
                             - static_cast<int64_t>(reinterpret_cast<uintptr_t>(site) + 4 + n);
// 溢出检查失败直接返回 false。
                if (disp < INT32_MIN || disp > INT32_MAX) { err = "E_VERIFY: REL32 displacement overflow"; return false; }
// 写回 4 字节有符号位移。
                int32_t v32 = static_cast<int32_t>(disp); memcpy(site, &v32, 4); break;
            }
// 未列出的类型均不支持，归 E_VERIFY。
            default: err = "E_VERIFY: unsupported relocation type"; return false;
            }
// 累计成功处理的重定位条数。
            ++count;
        }
    }
// 输出 reloc.done，bytes 为已应用重定位条数。
    log.emit(1, "reloc.done", 0, "AMD64 relocations applied", nullptr, static_cast<long long>(count));
// 全部重定位完成。
    return true;
}
```
条件：见卡头前提；本段另需已通过 `--lab-ack`、各节已复制到连续区域、重定位点范围已在 `validate_coff` 校验，且外部符号可解析。
检测/噪声：无独立系统 API 调用，随主流程（COFF 加载）触发；成功时输出 `reloc.done`（bytes 为重定位条数），外部符号解析可能伴随白名单 DLL 的 `LoadLibraryW`/`GetProcAddress`。

### 15. 失败出口、COFF 读文件、系统目录护栏与入口查找

本段提供统一失败出口 `fail`、16 MiB 内一次读入 COFF 的 `read_coff_file`（按打开/大小/读取错误分类为 `E_NOT_FOUND`/`E_PERM`/`E_VERIFY`/`E_INTERNAL`）、系统目录护栏 `path_in_system_dir` 与入口符号查找 `find_entry`。`find_entry` 按 `1 + NumberOfAuxSymbols` 跳过辅助记录，要求入口符号已定义、落在节跨度内且入口节具备 `IMAGE_SCN_MEM_EXECUTE`。

```cpp
// BofCoffLoader.cpp 第 15/16 段：失败出口、COFF 读文件、系统目录护栏与入口查找
// 8) 读文件、查入口与主流程
// fail：统一失败出口。输入 Logger、退出码 rc、短码 code、事件名 event 与消息 msg；写一条 ERROR 日志（err 为「短码: 消息」）并原样返回 rc，供调用方直接 return。
static int fail(const Logger& log, int rc, const char* code, const char* event, const std::string& msg) {
// msg 截断到 200 字符并同时写入 err 字段；事件名由调用方按失败阶段给出。
    log.emit(3, event, rc, msg.substr(0, 200), (std::string(code) + ": " + msg).c_str());
// 返回退出码，资源清理由 LoaderGuard 析构完成。
    return rc;
}
// read_coff_file：把 COFF 对象一次读入字节向量。输入宽字符路径、Logger 与输出 out/rc/err；返回 true 表示读取完整；失败按来源设置 rc（1=E_NOT_FOUND、2=E_INTERNAL、3=E_VERIFY、4=E_PERM）与 err 短码。
static bool read_coff_file(const std::wstring& path, std::vector<uint8_t>& out, const Logger& log, int& rc, std::string& err) {
// 只读打开并共享读；CreateFileW 失败时句柄为 INVALID_HANDLE_VALUE。
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
// 打开失败按 Win32 错误码分类退出码与短码。
    if (h == INVALID_HANDLE_VALUE) {
// 保存 GetLastError 供分类。
        DWORD e = GetLastError();
// 文件/路径不存在归 1（E_NOT_FOUND）。
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) { rc = 1; err = "E_NOT_FOUND: coff object missing"; }
// 拒绝访问或共享冲突归 4（E_PERM）。
        else if (e == ERROR_ACCESS_DENIED || e == ERROR_SHARING_VIOLATION) { rc = 4; err = "E_PERM: read denied"; }
// 其他 I/O 错误归 2（E_INTERNAL）。
        else { rc = 2; err = "E_INTERNAL: CreateFileW failed"; }
// 返回读取失败。
        return false;
    }
// 查询文件大小；空文件、超过 16 MiB 或查询失败均归 3（E_VERIFY）。
    LARGE_INTEGER sz;
// 上限比较转成 LONGLONG 避免符号比较歧义。
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || sz.QuadPart > static_cast<LONGLONG>(kMaxCoff))
// 关闭句柄并返回 E_VERIFY。
        { CloseHandle(h); rc = 3; err = "E_VERIFY: coff file empty or over 16 MiB"; return false; }
// 按文件大小分配输出缓冲。
    out.resize(static_cast<size_t>(sz.QuadPart));
// 单次读取全部字节（大小已限制在 16 MiB 内），记录实际读取字节数。
    DWORD done = 0; BOOL ok = ReadFile(h, out.data(), static_cast<DWORD>(out.size()), &done, nullptr);
// 先保存读取错误码并关闭句柄，再判断结果。
    DWORD lastErr = ok ? 0 : GetLastError(); CloseHandle(h);
// 读取失败或短读都不能当作完整 COFF 使用。
    if (!ok || done != out.size()) {
// ERROR_ACCESS_DENIED 归 4（E_PERM），其余归 2（E_INTERNAL）。
        rc = (lastErr == ERROR_ACCESS_DENIED) ? 4 : 2;
// 按 rc 生成对应短码文本。
        err = (rc == 4) ? "E_PERM: read denied" : "E_INTERNAL: ReadFile failed"; return false;
// 返回读取失败。
    }
// 读取成功输出 coff.read，bytes 为实际读取字节数。
    log.emit(1, "coff.read", 0, "coff object bytes read", nullptr, done); return true;
// 返回读取成功。
}
// path_in_system_dir：系统目录护栏，拒绝 System32 与 Windows\SysWOW64 下的对象文件。输入宽路径，命中前缀返回 true。
static bool path_in_system_dir(const std::wstring& path) {
// 三个定长缓冲分别接收系统目录、Windows 目录与拼接出的 SysWOW64 路径。
    wchar_t sys[MAX_PATH], win[MAX_PATH], wow[MAX_PATH];
// 查询系统目录与 Windows 目录。
    GetSystemDirectoryW(sys, MAX_PATH); GetWindowsDirectoryW(win, MAX_PATH);
// 拼接 Windows\SysWOW64，供路径前缀比较。
    swprintf_s(wow, MAX_PATH, L"%ls\\SysWOW64", win);
// 不区分大小写前缀比较，命中即视为系统目录对象。
    return _wcsnicmp(path.c_str(), sys, wcslen(sys)) == 0 || _wcsnicmp(path.c_str(), wow, wcslen(wow)) == 0;
// 返回是否命中系统目录。
}
// find_entry：在符号表主记录中查找名为 name 的已定义入口符号并计算运行时地址。输入 d/v/name/bases，输出 fn 与 err；返回 true 表示找到且入口节可执行；入口缺失、越界或入口节不可执行返回 false 并写 E_VERIFY 原因。
static bool find_entry(const std::vector<uint8_t>& d, const CoffView& v, const std::string& name,
                       const std::vector<uint8_t*>& bases, void*& fn, std::string& err) {
// 按 1 + NumberOfAuxSymbols 步进遍历主记录，跳过辅助符号。
    for (uint32_t i = 0; i < v.hdr->NumberOfSymbols;) {
// 定位当前符号主记录（18 字节）。
        const CoffSymbol* s = reinterpret_cast<const CoffSymbol*>(
            d.data() + static_cast<size_t>(v.hdr->PointerToSymbolTable) + static_cast<size_t>(i) * sizeof(CoffSymbol));
// 符号名缓冲。
        std::string symName;
// 仅匹配无辅助记录且名字等于 name 的主记录。
        if (s->NumberOfAuxSymbols == 0 && get_symbol_name(d, v, i, symName) && symName == name) {
// 入口须为已定义符号且 Value 落在目标节跨度内。
            if (s->SectionNumber <= 0 || static_cast<uint32_t>(s->SectionNumber) > v.hdr->NumberOfSections ||
// 越界入口归 E_VERIFY。
                s->Value >= v.span[s->SectionNumber - 1]) { err = "E_VERIFY: entry symbol outside section"; return false; }
// 节号从 1 开始，转为 0 基下标。
            uint32_t sn = static_cast<uint32_t>(s->SectionNumber);
// 入口所在节必须具备 IMAGE_SCN_MEM_EXECUTE，否则归 E_VERIFY。
            if ((v.secs[sn - 1].Characteristics & IMAGE_SCN_MEM_EXECUTE) == 0) { err = "E_VERIFY: entry section not executable"; return false; }
// 计算入口运行时地址：节基址 + Value。
            fn = reinterpret_cast<void*>(bases[sn - 1] + s->Value); return true;
// 找到合法入口。
        }
// 跳过本主记录及其辅助记录。
        i += 1u + s->NumberOfAuxSymbols; // 跳过辅助符号记录
    }
// 未找到入口符号时写 E_VERIFY 原因（名字截断到 64 字符）。
    err = "E_VERIFY: entry symbol not found: " + name.substr(0, 64); return false;
// 返回查找失败。
}
```
条件：见卡头前提；本段另需 `<COFF_OBJECT>` 为自备无害 AMD64 COFF 对象且不在 `System32`/`Windows\SysWOW64` 下；读文件失败不调用任何入口。
检测/噪声：打开并读取对象文件属于本地文件访问，可被文件审计或 EDR 文件读取遥测记录；成功时输出 `coff.read`（bytes 为文件字节数），护栏拒绝时不读取文件。

### 16. 主流程 wmain：配置合并、加载、执行与清理

`wmain` 串联完整调用链：解析命令行并合并四层配置 → 校验路径/入口/参数 → 读 COFF 与 `validate_coff` → `--selftest` 在此返回 0 → 检查 `--lab-ack` → 分配公共符号块与连续区域、逐节复制并清零 BSS → `apply_relocations` 与 `resolve_import_descriptors` → 按节 `VirtualProtect` 与 `FlushInstructionCache` → `find_entry` 并以 `(char*, int)` 调用入口 → `LoaderGuard` 清零释放。返回 0 成功，1/2/3/4 分别对应 `E_ARG`/`E_INTERNAL`/`E_VERIFY`/`E_PERM` 类失败。

```cpp
// BofCoffLoader.cpp 第 16/16 段：主流程 wmain：配置合并、加载、执行与清理
// wmain：程序入口。接收宽字符命令行，合并四层配置并校验参数、读取并静态校验 COFF 对象；--selftest 在此止步，带 --lab-ack 时分配连续区域、复制节、重定位、解析导入、切换保护并调用入口 go，最后由 LoaderGuard 统一清零清理。返回 0 成功，1/2/3/4 分别对应 E_ARG/E_INTERNAL/E_VERIFY/E_PERM 类失败。
int wmain(int argc, wchar_t** argv) {
// 守卫置于最前，覆盖参数解析至入口调用后的全部失败与异常路径。
    LoaderGuard guard; // 异常与所有失败路径的统一清理
    std::wstring cliCoff, cliConfig, coffPath;
    std::string cliEntry, cliArgHex, cliLog, entry, argHex, logLevel;
    bool selftest = false, labAck = false, help = false, hasLogCli = false;
    Logger log(1); // 默认 INFO，读取配置后更新
// 扫描命令行；未知选项或缺值按 D02 归 1（E_ARG），cfg/arg/entry/log 的命令行原值先各自暂存。
    for (int i = 1; i < argc; ++i) {
        std::wstring a = argv[i]; // 未知选项或缺值按 D02 退出 1（E_ARG）
// need lambda：读取当前选项的下一个参数到 dst，按引用捕获 i；缺值返回 false，成功时前移 i 跳过已消费的值。
        auto need = [&](std::wstring& dst) -> bool { if (i + 1 >= argc) return false; dst = argv[++i]; return true; };
        std::wstring w;
// --help/--selftest/--lab-ack 只置位开关，不读取后续参数。
        if (a == L"--help") help = true;
        else if (a == L"--selftest") selftest = true;
        else if (a == L"--lab-ack") labAck = true;
// --coff / --config 直接保留宽字符路径，无需代码页转换；缺值按 E_ARG 退出 1。
        else if (a == L"--coff") { if (!need(cliCoff)) return fail(log, 1, "E_ARG", "fatal", "missing --coff value"); }
        else if (a == L"--config") { if (!need(cliConfig)) return fail(log, 1, "E_ARG", "fatal", "missing --config value"); }
// --entry / --arg-hex / --log-level 经 wide_to_utf8 转 UTF-8 后参与四层合并；hasLogCli 标记命令行显式提供日志级别。
        else if (a == L"--entry") { if (!need(w)) return fail(log, 1, "E_ARG", "fatal", "missing --entry value"); cliEntry = wide_to_utf8(w); }
        else if (a == L"--arg-hex") { if (!need(w)) return fail(log, 1, "E_ARG", "fatal", "missing --arg-hex value"); cliArgHex = wide_to_utf8(w); }
        else if (a == L"--log-level") { if (!need(w)) return fail(log, 1, "E_ARG", "fatal", "missing --log-level value"); cliLog = wide_to_utf8(w); hasLogCli = true; }
// 未知参数一律按 E_ARG 退出 1。
        else return fail(log, 1, "E_ARG", "fatal", "unknown argument");
    }
// --help 分支：打印用法后退出 0，不校验选项、不读取文件。
    if (help) {
        fwprintf(stdout, L"usage: BofCoffLoader [--coff <OBJ>] [--entry go] [--arg-hex <HEX>] [--config <JSON>] [--log-level INFO] [--selftest] [--lab-ack]\n");
        return 0;
    }
    // D02 四层注入优先级：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏
// 先读配置文件路径：--config > CSKF_CONFIG > 默认 ./cskf.json。
    std::wstring envCfg = get_env_w(L"CSKF_CONFIG");
// 逐层回退决定最终配置路径。
    std::wstring cfgPath = !cliConfig.empty() ? cliConfig : (!envCfg.empty() ? envCfg : utf8_to_wide(CSKF_CONFIG_DEFAULT));
// explicitCfg 决定默认配置缺失时是否报错（显式指定必须存在）。
    bool explicitCfg = !cliConfig.empty() || !envCfg.empty();
    std::map<std::string, std::string> jf;
// 以只读共享方式打开配置文件。
    HANDLE cf = CreateFileW(cfgPath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
// 显式配置打不开归 1（E_ARG）；默认配置缺失则跳过文件层，否则进入读取分支。
    if (cf == INVALID_HANDLE_VALUE) { if (explicitCfg) return fail(log, 1, "E_ARG", "config.load", "explicit config not found"); }
    else {
        LARGE_INTEGER sz; GetFileSizeEx(cf, &sz);
// 配置文件超过 1 MiB 归 3（E_JSON）。
        if (sz.QuadPart > static_cast<LONGLONG>(kMaxCfg)) { CloseHandle(cf); return fail(log, 3, "E_JSON", "config.load", "config over 1 MiB"); }
        if (sz.QuadPart > 0) {
// 空文件跳过解析；非空文件按大小一次读入，短读或读失败归 2（E_INTERNAL）。
            std::string text(static_cast<size_t>(sz.QuadPart), '\0'); DWORD got = 0;
            if (!ReadFile(cf, &text[0], static_cast<DWORD>(text.size()), &got, nullptr) || got != text.size()) {
                CloseHandle(cf); return fail(log, 2, "E_INTERNAL", "config.load", "read config failed");
            }
// 用最小严格 JSON 解析器解析配置文本，语法/编码/重复键错误按 jp.err 短码前缀归 3。
            JsonConfigParser jp(text);
            if (!jp.parse()) { CloseHandle(cf); return fail(log, 3, jp.err.substr(0, 7).c_str(), "config.load", jp.err); }
// 保存已识别字段；未知字段只记一次 WARN 计数，不打印字段名与值。
            jf = jp.fields;
            if (jp.unknown) log.emit(2, "config.unknown", 0, "unknown JSON field(s) ignored");
        }
// 关闭配置文件句柄。
        CloseHandle(cf);
    }
// 合并 <COFF_OBJECT>：--coff > CSKF_COFF_OBJECT > JSON coff_object > 编译宏。
    std::wstring envCoff = get_env_w(L"CSKF_COFF_OBJECT");
    coffPath = !cliCoff.empty() ? cliCoff : (!envCoff.empty() ? envCoff :
               (jf.count("coff_object") ? utf8_to_wide(jf["coff_object"]) : utf8_to_wide(CSKF_COFF_OBJECT_DEFAULT)));
    std::string envEntry = get_env_a("CSKF_ENTRY_SYMBOL"), envArg = get_env_a("CSKF_ARG_HEX"), envLog = get_env_a("CSKF_LOG_LEVEL");
// 合并 <ENTRY_SYMBOL>（命令行 > 环境变量 > JSON > 默认 go）与 <ARG_HEX>（同优先级，默认空串）。
    entry = !cliEntry.empty() ? cliEntry : (!envEntry.empty() ? envEntry : (jf.count("entry_symbol") ? jf["entry_symbol"] : CSKF_ENTRY_SYMBOL_DEFAULT));
    argHex = !cliArgHex.empty() ? cliArgHex : (!envArg.empty() ? envArg : (jf.count("arg_hex") ? jf["arg_hex"] : CSKF_ARG_HEX_DEFAULT));
// 合并 <LOG_LEVEL>：命令行已提供时不受环境变量/JSON 覆盖。
    logLevel = hasLogCli ? cliLog : (!envLog.empty() ? envLog : (jf.count("log_level") ? jf["log_level"] : CSKF_LOG_LEVEL_DEFAULT));
    int lv = log_level_index(logLevel); if (lv < 0) return fail(log, 3, "E_VERIFY", "config.loaded", "invalid log_level");
    log.threshold = lv;
// 对象路径非空且 ≤260 字符，否则归 1（E_ARG）。
    if (coffPath.empty() || coffPath.size() > 260) return fail(log, 1, "E_ARG", "config.loaded", "coff path invalid");
// 入口符号须非空、≤128 字符且首字符为字母或下划线，随后逐字符校验合法字符集。
    if (entry.empty() || entry.size() > 128 || !(isalpha(static_cast<unsigned char>(entry[0])) || entry[0] == '_'))
        return fail(log, 1, "E_ARG", "config.loaded", "invalid entry symbol");
// 其余字符只允许字母、数字、下划线、@ 与 $，非法字符归 1（E_ARG）。
    for (char c : entry) if (!(isalnum(static_cast<unsigned char>(c)) || c == '_' || c == '@' || c == '$'))
        return fail(log, 1, "E_ARG", "config.loaded", "invalid entry symbol character");
// arg_hex 须为偶数位十六进制且解码后 ≤64 KiB，否则归 1（E_ARG）。
    if (argHex.size() % 2 || argHex.size() / 2 > kMaxArg) return fail(log, 1, "E_ARG", "config.loaded", "arg_hex length invalid");
    guard.args.reserve(argHex.size() / 2);
// 每两字符解码为一个字节；任一非十六进制字符归 1（E_ARG），解码结果存入 guard.args。
    for (size_t i = 0; i < argHex.size(); i += 2) {
        uint8_t hi = 0, lo = 0;
        if (!hex_nibble(argHex[i], hi) || !hex_nibble(argHex[i + 1], lo)) return fail(log, 1, "E_ARG", "config.loaded", "arg_hex not hex");
        guard.args.push_back(static_cast<uint8_t>((hi << 4) | lo));
    }
// 配置合并完成，输出摘要（级别与入口名），不打印配置原文。
    log.emit(1, "config.loaded", 0, "config loaded: log_level=" + logLevel + " entry=" + entry);
// 系统目录护栏：拒绝 System32 与 SysWOW64 下的对象，归 1（E_ARG）。
    if (path_in_system_dir(coffPath)) return fail(log, 1, "E_ARG", "fatal", "coff object in system directory refused");
    std::vector<uint8_t> data; int rc = 0; std::string err;
// 读 COFF 文件，失败按 err 中的短码与 rc 直出。
    if (!read_coff_file(coffPath, data, log, rc, err)) return fail(log, rc, err.substr(0, 7).c_str(), "coff.read", err);
    std::vector<ApiBinding> beacon = build_beacon_table();
    CoffView view;
// 构造 Beacon 函数指针表并静态校验头/节/符号/STRING/重定位与外部符号可分类性，失败归 3（E_VERIFY）。
    if (!validate_coff(data, beacon, view, log, err)) return fail(log, 3, "E_VERIFY", "coff.verified", err);
    // --selftest 只校验头与重定位表，不分配可执行内存、不加载依赖、不执行入口
// --selftest 只校验头与重定位表；输出 selftest.ok 并返回 0，不分配内存、不加载依赖、不执行入口。
    if (selftest) { log.emit(1, "selftest.ok", 0, "COFF header and relocations validated; entry not executed", nullptr, data.size()); return 0; }
// 执行映射前必须显式 --lab-ack，否则归 1（E_ARG）。
    if (!labAck) return fail(log, 1, "E_ARG", "lab.ack", "--lab-ack required to map and execute COFF");
    // 公共符号（SectionNumber==0 && Value>0）按 16 字节对齐汇总并分配清零块
// 公共符号（SectionNumber==0 && Value>0）按 16 字节对齐汇总，遍历符号表主记录并跳过辅助符号。
    uint64_t commonNeed = 0;
    for (uint32_t i = 0; i < view.hdr->NumberOfSymbols;) {
        const CoffSymbol* s = reinterpret_cast<const CoffSymbol*>(data.data() +
            static_cast<size_t>(view.hdr->PointerToSymbolTable) + static_cast<size_t>(i) * sizeof(CoffSymbol));
// 仅统计 IMAGE_SYM_CLASS_EXTERNAL 的公共符号并按 16 字节对齐累加；超过 64 MiB 归 3（E_VERIFY）。
        if (s->SectionNumber == 0 && s->Value > 0 && s->StorageClass == IMAGE_SYM_CLASS_EXTERNAL)
            commonNeed = align_up(commonNeed + s->Value, 16);
        i += 1u + s->NumberOfAuxSymbols;
    }
    if (commonNeed > 64ull << 20) return fail(log, 3, "E_VERIFY", "image.alloc", "common block too large");
// 有公共符号才分配独立清零块，分配失败归 2（E_INTERNAL）。
    if (commonNeed) {
        guard.commonBase = static_cast<uint8_t*>(VirtualAlloc(nullptr, static_cast<size_t>(commonNeed), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
        if (!guard.commonBase) return fail(log, 2, "E_INTERNAL", "image.alloc", "VirtualAlloc common failed");
        guard.commonSize = static_cast<size_t>(commonNeed);
    }
    // 一次分配按页对齐的连续区域（先 RW），再逐节复制并清零 BSS/对齐尾部
// 一次分配按页对齐的连续区域（先 RW），再逐节复制并清零 BSS/尾部
    guard.region = static_cast<uint8_t*>(VirtualAlloc(nullptr, static_cast<size_t>(view.totalSpan), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
// VirtualAlloc 失败按 GetLastError 区分拒绝访问（4/E_PERM）与其他（2/E_INTERNAL）。
    if (!guard.region) {
        DWORD e = GetLastError();
        return fail(log, (e == ERROR_ACCESS_DENIED) ? 4 : 2, (e == ERROR_ACCESS_DENIED) ? "E_PERM" : "E_INTERNAL",
                    "image.alloc", "VirtualAlloc region failed");
    }
// 登记区域大小供保护切换与清理，并初始化各节基址数组与偏移游标。
    guard.regionSize = static_cast<size_t>(view.totalSpan);
    std::vector<uint8_t*> bases(view.hdr->NumberOfSections, nullptr);
    uint64_t cursor = 0;
// 依次定位各节基址并登记到 guard：本节基址 = 区域基址 + 之前各节跨度之和。
    for (uint32_t i = 0; i < view.hdr->NumberOfSections; ++i) {
        const IMAGE_SECTION_HEADER& s = view.secs[i];
        bases[i] = guard.region + cursor; guard.secBases.push_back(bases[i]); guard.secSpans.push_back(view.span[i]);
// 复制 SizeOfRawData 字节已初始化数据。
        if (s.SizeOfRawData) memcpy(bases[i], data.data() + s.PointerToRawData, s.SizeOfRawData);
// 显式清零 [SizeOfRawData, span) 覆盖 BSS 与页对齐尾部，防止内存复用残留。
        if (view.span[i] > s.SizeOfRawData) memset(bases[i] + s.SizeOfRawData, 0, view.span[i] - s.SizeOfRawData); // BSS 清零
        cursor += view.span[i];
    }
// 输出 section.copied，bytes 为总跨度。
    log.emit(1, "section.copied", 0, "sections copied and BSS zeroed", nullptr, static_cast<long long>(view.totalSpan));
    // 先重定位（描述符字段可能带重定位），再解析导入描述符填充 IAT
// 先重定位（描述符字段可能带重定位），再解析导入描述符填充 IAT
    if (!apply_relocations(data, view, bases, guard.region, beacon, guard, log, err)) return fail(log, 3, "E_VERIFY", "reloc.done", err);
// 应用 AMD64 重定位并绑定 Beacon/外部符号，失败归 3（E_VERIFY）。
    if (!resolve_import_descriptors(view, bases, guard, log, err)) return fail(log, 3, "E_VERIFY", "import.done", err);
// 解析导入表按白名单加载 DLL 并填充 IAT，失败归 3（E_VERIFY）；随后逐节切换保护。
    for (uint32_t i = 0; i < view.hdr->NumberOfSections; ++i) {
        DWORD old = 0;
// 按 IMAGE_SCN_MEM_* 映射 PAGE_*，避免留下多余可执行权限；拒绝访问归 4/E_PERM，其余归 2/E_INTERNAL。
        if (!VirtualProtect(bases[i], view.span[i], protection_from_characteristics(view.secs[i].Characteristics), &old)) {
            DWORD e = GetLastError();
            return fail(log, (e == ERROR_ACCESS_DENIED) ? 4 : 2, (e == ERROR_ACCESS_DENIED) ? "E_PERM" : "E_INTERNAL",
                        "protect.done", "VirtualProtect failed");
        }
    }
// 刷新当前进程指令缓存，确保新写入的节代码生效，并输出 protect.done。
    FlushInstructionCache(GetCurrentProcess(), guard.region, guard.regionSize);
    log.emit(1, "protect.done", 0, "section protections applied and instruction cache flushed");
    void* entryFn = nullptr;
// 查找 <ENTRY_SYMBOL> 并校验入口节可执行，失败归 3（E_VERIFY）；随后输出 bof.entry。
    if (!find_entry(data, view, entry, bases, entryFn, err)) return fail(log, 3, "E_VERIFY", "bof.entry", err);
    log.emit(1, "bof.entry", 0, "calling BOF entry " + entry);
// BofEntry：x64 下 RCX=参数缓冲、RDX=长度，go 返回 void；无法从返回值判断 BOF 逻辑成败，只能依靠 BeaconOutput 输出。
    typedef void (*BofEntry)(char*, int); // x64：RCX=参数缓冲，RDX=长度；go 返回 void
// 以 Beacon 打包参数调用 BOF 入口。
    reinterpret_cast<BofEntry>(entryFn)(reinterpret_cast<char*>(guard.args.data()), static_cast<int>(guard.args.size()));
// 入口返回，只记录输出缓冲长度，不写输出内容。
    log.emit(1, "bof.returned", 0, "BOF entry returned", nullptr, static_cast<long long>(g_output.size())); // 只记输出长度
// 显式执行清理，guard 析构时再次调用是幂等的；输出 cleanup.done 并返回 0。
    guard.cleanup();
    log.emit(1, "cleanup.done", 0, "sections and args zeroed, region freed, loaded modules released");
    return 0;
}
```
条件：见卡头前提；正式执行映射须显式 `--lab-ack`，对象文件不在系统目录且所有导入在白名单内；`--selftest` 不分配内存、不加载依赖、不执行入口。
检测/噪声：进程内出现 `VirtualAlloc(PAGE_READWRITE)`、逐节写入与 `VirtualProtect` 保护变更、`FlushInstructionCache`、按导入表/外部符号触发的 `LoadLibraryW`/`GetProcAddress`、手动调用入口；COFF 主体无 Sysmon 7 模块加载事件，详见「对应检测观测」。

## 预期行为与失败分支
正常链路：`wmain` 合并配置并校验参数 → 读 COFF 文件 → `validate_coff` 校验头、节表、符号表、STRING 表与重定位表 → `--selftest` 在此止步并返回 0；带 `--lab-ack` 时分配公共符号块与连续区域 → 逐节复制并清零 BSS/尾部 → `apply_relocations` 绑定 Beacon 函数指针表、外部符号并应用 AMD64 重定位 → `resolve_import_descriptors` 用 `LoadLibraryW`/`GetProcAddress` 填充 IAT → 按节特征 `VirtualProtect` 与 `FlushInstructionCache` → 查找 `go` 并以 `(char*, int)` 调用 → `LoaderGuard` 清零私有页、释放内存、逆序 `FreeLibrary` → 退出 0。最小 BOF 仅调用 `BeaconPrintf`/`BeaconOutput` 时，`bof.returned` 的 `bytes` 为输出缓冲长度。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 权限不足（读对象、读显式配置、`VirtualAlloc`/`VirtualProtect` 或导入 `LoadLibraryW` 返回 `ERROR_ACCESS_DENIED`/`ERROR_SHARING_VIOLATION`） | 记对应阶段失败，`LoaderGuard` 释放已分配内存与已加载模块 | 4 | `E_PERM` |
| 未知参数、缺值、`--log-level` 非法、路径为空或超 260 字符、缺 `--lab-ack`、显式 `--config` 不存在、对象文件不存在、对象位于系统目录、`<ENTRY_SYMBOL>` 或 `--arg-hex` 非法 | 校验阶段拒绝，不分配可执行内存、不加载依赖 | 1 | `E_ARG`／`E_NOT_FOUND`（`fatal`、`lab.ack`、`config.load`） |
| 默认 `./cskf.json` 不存在 | 跳过文件层，继续按环境变量与编译宏合并 | 不影响 | `config.loaded` |
| JSON 空、超 1 MiB、BOM、非 UTF-8、语法错误、重复键、顶层非对象、尾随内容 | 配置层拒绝；显式配置不存在归 1，其余归 3 | 3 | `E_JSON` |
| `CSKF_LOG_LEVEL` 或 JSON `log_level` 非法 | 合并校验拒绝 | 3 | `E_VERIFY` |
| 文件读取 I/O 错误、非权限类 `VirtualAlloc`/`VirtualProtect` 失败、意外 C++ 异常 | `LoaderGuard` 清零并释放后返回 | 2 | `E_INTERNAL`（`coff.read`/`image.alloc`/`protect.done`/`fatal`） |
| 非 AMD64 COFF、`SizeOfOptionalHeader != 0`、头/节/符号/STRING/重定位越界、不支持的重定位类型、外部符号或导入无法解析、`ADDR32`/`REL32` 溢出、入口符号缺失或入口节不可执行 | 不调用入口，`LoaderGuard` 清理 | 3 | `E_VERIFY`（`coff.verified`/`reloc.done`/`import.done`/`bof.entry`） |
| `--selftest` | 只做配置合并、文件读取与 COFF 头/重定位表校验 | 0/1/2/3/4 | `selftest.ok` 或对应失败短码 |
| 日志级别过滤 | 低于 `<LOG_LEVEL>` 的日志不输出；`--log-level ERROR` 时成功路径 `stderr` 无输出但退出码仍为 0 | — | — |
## 对应检测观测
以下观测点按 Microsoft 官方文档与库内检测资料整理；本卡只做静态撰写与核对，未在真实 Sysmon、ETW、内存扫描器或 EDR 上采集事件，字段命中条件、阈值与规则编号需在隔离靶场按 D15/D16 核对后回填。库内衔接：[COFFLoader-BOF 加载与重定位](../../../内存与执行环境/进程注入家族/拆解注释/COFFLoader-BOF加载与重定位.md)、[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[PE 格式与加载器：检测映射](../../../内存与执行环境/PE格式与加载器/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[Sigma 规则 README](../../../Sigma规则/README.md)、[YARA 文件规则 README](../../../YARA文件规则/README.md)。

- **无文件 COFF 对象内存加载与私有可执行页**：`VirtualAlloc(MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE)` 分配按页对齐的连续私有区域，随后逐节 `VirtualProtect` 为 `PAGE_EXECUTE_READ`/`PAGE_EXECUTE_READWRITE` 并 `FlushInstructionCache`。`VirtualQueryEx` 可见 `Type == MEM_PRIVATE`、`Protect` 为 `PAGE_EXECUTE*` 的匿名区域，无对应磁盘文件路径、无 PEB `Ldr` 记录；Volatility 的 `vadinfo`/`malfind` 可对照 `PrivateMemory`、`Protection` 与 PEB 三链表。与反射 DLL 不同，这里内存中不出现完整 `MZ`/PE 头，而是按页排列的 COFF 节数据，**不能用「私有页含 MZ」作为唯一判据**。
- **进程内存中的 COFF 特征**：私有可执行页相邻的 `.text`/`.rdata`/`.data` 节中存在已修正的 AMD64 重定位位点、指向 `KERNEL32.dll` 导出与 Beacon API 函数指针的 8 字节绝对地址、以及由 `IMAGE_IMPORT_DESCRIPTOR` 填充的 IAT；符号名字符串如 `BeaconPrintf`、`BeaconOutput`、`BeaconDataParse`、`__C_specific_handler` 可能在原始 `.obj` 或调试信息中出现。库内 [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md) 第 3 节给出 BOF 产物的 COFF 对象头与 Beacon 兼容符号串方向；文件侧 `IMAGE_FILE_MACHINE_AMD64`、节数少且无 `IMAGE_FILE_EXECUTABLE_IMAGE` 标志可作静态线索。本卡未生成样本，具体 YARA 规则 ID 与误报率**写卡时回填**。
- **Sysmon 事件与缺失判据**：`Microsoft-Windows-Sysmon/Operational` 中事件 1（ProcessCreate，`CommandLine` 含 `--coff`/`--lab-ack`）、事件 7（ImageLoad，仅导入白名单 DLL 如 `ImageLoaded` 为 `KERNEL32.dll` 时出现；COFF 主体无 `ImageLoaded`、`Hashes`、`Signed`）、事件 8（CreateRemoteThread，本进程内加载不产生；远程投递变体可产生且 `StartAddress` 落在 `MEM_PRIVATE`）、事件 10（ProcessAccess，本进程模式不产生；远程投递变体含 `SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`）、事件 11（FileCreate，读取输入对象一般不触发）。具体字段取值与组合阈值**写卡时回填**。
- **ETW-TI 与内核回调**：受保护提供程序 `Microsoft-Windows-Threat-Intelligence` 可观察 `NtAllocateVirtualMemory`、`NtProtectVirtualMemory`、`NtWriteVirtualMemory`、`NtFlushInstructionCache` 序列及调用栈；同进程短时间多次小块 RWX→RX 切换与 `LoadLibraryW`/`GetProcAddress` 紧邻是行为线索。ETW-TI 默认不可由普通 ETW 会话消费，需 EDR 专用消费者或内核回调；事件 ID 精确映射、调用频率阈值与规则名**写卡时回填**。
- **EDR 内存扫描与 ATT&CK**：EDR 内存扫描通常组合「匿名私有可执行页」「无 `ImageLoad` 的调用栈落在私有内存」「IAT 指向合法系统模块」「Beacon API 指针表特征」判断，并关联 `T1620`（Reflective Code Loading，本进程手工装载代码）；若经远程线程投递 COFF 字节再执行，则另关联 `T1055`（Process Injection）及其子技术，见库内 [AtomicRedTeam T1620](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1620/T1620.md) 与 [T1055 进程注入子技术对照](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)。具体厂商规则名、告警字段、白名单与命中率、库内 Sigma 规则 ID 及检测映射条目编号**写卡时回填**。
- **误报边界**：JIT、.NET、脚本引擎与加壳程序同样会产生私有可执行页与 `VirtualProtect` 切换；单独以「RWX 分配」告警误报高，应结合调用栈来源、PEB 模块表差异与 Beacon/COFF 特征联合判读。
## 清理与回滚
- 正常路径与所有可恢复失败路径由 `LoaderGuard` 统一处理：把各节保护恢复为 `PAGE_READWRITE` → `SecureZeroMemory` 清零各节与连续区域 → `VirtualFree(region, 0, MEM_RELEASE)`；公共符号块同样清零后释放；`args` 与 `g_output` 缓冲清零；已加载导入 DLL 按逆序 `FreeLibrary`。析构函数保证异常路径也执行清理。
- 输入对象文件、配置、`--arg-hex` 参数与 `BeaconOutput` 输出均不写入仓库；如需留存 `stderr` 日志，仅重定向到当前用户可读写的临时文件，测试后删除。不提交编译产物、`.o`/`.obj` 与样例二进制。
- 测试环境变量 `CSKF_COFF_OBJECT`、`CSKF_ENTRY_SYMBOL`、`CSKF_ARG_HEX`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG` 只在测试 shell 临时设置，用 `Remove-Item Env:CSKF_*`（PowerShell）或 `unset CSKF_COFF_OBJECT CSKF_ENTRY_SYMBOL CSKF_ARG_HEX CSKF_LOG_LEVEL CSKF_CONFIG`（Bash）清除，并在新开 shell 中核对不存在。
- 若 BOF 自行创建线程、文件、注册表项或加载了白名单外模块且未回滚，加载器无法代其恢复；结束自建测试进程或恢复虚拟机快照回收地址空间，再按该自写 BOF 的约定删除产物。不对系统进程执行 `FreeLibrary` 或内存释放。
- 复验：若采集事件临时调整 Sysmon 配置，用备份配置重新加载（`sysmon -c <备份配置>`）或恢复虚拟机快照；核对测试进程已退出、临时文件不存在、环境变量为空、Sysmon 配置与测试前一致，并由 `cleanup.done` 日志与 `VirtualFree` 返回确认私有页已释放。
## 来源与许可
### 库内文件
- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、构建/校验与收尾四节。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-41 清单行、使用说明与完成标准。
- [免杀与终端规避代码卡 README](../README.md)：`loader/` 子目录用途与 R-C2X-41 行（本次交付按限制只写卡文件，未改 README 与交接表）。
- [COFFLoader-BOF 加载与重定位](../../../内存与执行环境/进程注入家族/拆解注释/COFFLoader-BOF加载与重定位.md)、[上游原文/COFFLoader/COFFLoader.c](../../../内存与执行环境/进程注入家族/上游原文/COFFLoader/COFFLoader.c)、[beacon.h](../../../内存与执行环境/进程注入家族/上游原文/COFFLoader/beacon.h)、[COFFLoader.h](../../../内存与执行环境/进程注入家族/上游原文/COFFLoader/COFFLoader.h)：COFF 节/符号/重定位与 Beacon API 签名、外部符号约定的静态核对。
- [反射式 DLL 加载（R-C2X-28）](../注入/反射式DLL加载.md)：手工映射 PE 与 COFF 加载的模型差别。
- [Microsoft PE COFF 格式：DOS 头、PE 标记和 COFF 字段](<../../../../../知识库/参考资料/来源说明/Microsoft PE COFF 格式：DOS 头、PE 标记和 COFF 字段.md>)：COFF 文件头字段偏移核对。
- [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[PE 格式与加载器：检测映射](../../../内存与执行环境/PE格式与加载器/检测映射.md)、[内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)、[AtomicRedTeam T1620](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1620/T1620.md)、[T1055 进程注入子技术对照](../../../内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[Sigma 规则 README](../../../Sigma规则/README.md)、[YARA 文件规则 README](../../../YARA文件规则/README.md)：检测观测与 ATT&CK 映射。

### 官方文档、上游项目与标准（取得日期 2026-12-22）
| 标题 | 发布者 | 原始地址 | 版本 | 许可／说明 |
| --- | --- | --- | --- | --- |
| PE Format；COFF File Header (Object and Image)；COFF Relocations；COFF Symbol Table | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | 在线文档，2026-12-22 取得 | COFF 头、节表、18 字节符号记录、10 字节重定位记录与 `IMAGE_REL_AMD64_*` 语义核对 |
| VirtualAlloc / VirtualProtect / FlushInstructionCache / SecureZeroMemory | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> | 在线文档，2026-12-22 取得 | 连续私有内存分配、按页保护与指令缓存刷新约定 |
| LoadLibraryW / GetProcAddress / FreeLibrary | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryw> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getprocaddress> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-freelibrary> | 在线文档，2026-12-22 取得 | 按名称与 `MAKEINTRESOURCEA` 序号解析导入、引用计数释放 |
| Sysmon Events；Sysmon 下载页 | Microsoft | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> ；<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 在线文档，2026-12-22 取得 | 事件 1/7/8/10/11 覆盖范围；完整字段用 `sysmon64 -s` 核对 |
| MITRE ATT&CK：T1620 Reflective Code Loading；T1055 Process Injection | MITRE | <https://attack.mitre.org/techniques/T1620/> ；<https://attack.mitre.org/techniques/T1055/> | 在线文档，2026-12-22 取得 | 反射代码加载与进程注入分类；仅用于检测映射 |
| COFFLoader（含 beacon.h 与 beacon_compatibility.c） | TrustedSec | <https://github.com/trustedsec/COFFLoader> | 提交 `edfa7639a137bee639e535732a1aa67cc2b33549` | BSD 风格（`COFFLoader/LICENSE.txt`，TrustedSec 2020）；库内原文见 [上游原文/COFFLoader](../../../内存与执行环境/进程注入家族/上游原文/COFFLoader/COFFLoader.c) |
| BOF/COFF 内存加载器（R-C2X-41） | 本项目（项目补写） | 本卡文件 | 文档核对稿，2026-12-22 取得 | 原创 C++17 单文件实现、配置与日志适配、检测观测映射；许可：MIT（项目补写） |

未在官方文档或库内材料中取得稳定结论的事项：`<COFF_OBJECT>`、`<ENTRY_SYMBOL>`、`<ARG_HEX>` 在 D02 第 2 节与 D18 的登记；本卡在启用 ACG/CFG/CET/HVCI 与第三方 EDR 时的具体拦截点、返回码和异常形态；Sysmon 7/8/10/11、ETW-TI、内存中 COFF 特征与 EDR 内存扫描的精确命中率、误报基线与规则名；库内 Sigma/YARA 规则 ID 与检测映射条目编号。以上均**写卡时回填**。

### 许可
本文与所附源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、Win32 API 名称、PE/COFF 结构字段与重定位常量、Sysmon 事件编号、MITRE ATT&CK 编号、上游仓库名称与 URL 归各自发布方所有，仅作出处标注与事实核对；上游源码的完整内容与分发条款以对应仓库许可文件为准。本文不包含真实 C2 地址、令牌、凭据、密钥与真实恶意 BOF，示例输入为自备无害 COFF 对象文件。

取得日期：2026-12-22。
