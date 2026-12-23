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
## 加载器源码
以下是完整自包含单文件 C++17 源码，含 COFF 头/节/符号/重定位/导入解析、Beacon API 函数指针表绑定、连续内存分配与保护切换、`go` 入口调用、`--selftest` 与 RAII 清零清理。

```cpp
// BofCoffLoader.cpp —— 进程内加载自写/公开许可的无害 AMD64 COFF 对象（仅隔离靶场）
// 输入 <COFF_OBJECT>（默认 ./lab/demo.o）；依赖仅 Windows SDK/CLIENT：kernel32.lib；MSVC 19.3x / C++17 / x64
// 输出 stderr JSON Lines（D02 第 4 节），退出码 0–4；默认不执行入口，需显式 --lab-ack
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
#pragma pack(push, 1)
struct CoffReloc { uint32_t VirtualAddress; uint32_t SymbolTableIndex; uint16_t Type; };
struct CoffSymbol {
    union { char Short[8]; uint32_t Long[2]; } Name;
    uint32_t Value; int16_t SectionNumber; uint16_t Type;
    uint8_t StorageClass; uint8_t NumberOfAuxSymbols;
};
#pragma pack(pop)
static_assert(sizeof(CoffReloc) == 10 && sizeof(CoffSymbol) == 18, "COFF record sizes");
static_assert(sizeof(IMAGE_FILE_HEADER) == 20 && sizeof(IMAGE_SECTION_HEADER) == 40, "COFF header sizes");
static_assert(sizeof(IMAGE_IMPORT_DESCRIPTOR) == 20 && sizeof(IMAGE_THUNK_DATA64) == 8, "import sizes");
static const uint32_t kPage = 0x1000, kMaxCoff = 16u << 20, kMaxCfg = 1u << 20;
static const uint32_t kMaxArg = 64u << 10, kMaxSections = 96, kMaxSymbols = 200000;
static const uint64_t kMaxRegion = 256ull << 20;
static std::vector<char> g_output; // BeaconOutput/BeaconPrintf 的输出缓冲，不含结尾 NUL
// Beacon 自定义 API 参数结构，布局须与上游 beacon.h 的 datap/formatp 逐字段一致（各 16 字节），
// 否则 BOF 读写 parser 游标时会越界或栈失衡崩溃。
struct LabDatap { char* original; char* buffer; int length; int size; };
struct LabFormatp { char* original; char* buffer; int length; int size; };
// 1) Beacon API 实现：签名逐项对齐 beacon.h；x64 统一 Microsoft ABI（RCX/RDX/R8/R9）
static void LabBeaconOutput(int type, char* data, int len) {
    (void)type; // 靶场不回传 C2，只累积输出供核对
    if (data && len > 0) g_output.insert(g_output.end(), data, data + len);
}
static int lab_vformat(char* buf, size_t cap, char* fmt, va_list ap) { // _TRUNCATE 保证 NUL
    int n = vsnprintf_s(buf, cap, _TRUNCATE, fmt ? fmt : "", ap);
    int len = (n < 0) ? static_cast<int>(strlen(buf)) : n;
    return (len > static_cast<int>(cap) - 1) ? static_cast<int>(cap) - 1 : len;
}
static void LabBeaconPrintf(int type, char* fmt, ...) {
    char buf[8192]; va_list ap; va_start(ap, fmt);
    int len = lab_vformat(buf, sizeof(buf), fmt, ap); va_end(ap);
    LabBeaconOutput(type, buf, len);
}
static void LabBeaconDataParse(LabDatap* p, char* b, int sz) {
    if (p) { p->original = p->buffer = b; p->length = p->size = (sz > 0) ? sz : 0; }
}
static int LabBeaconDataInt(LabDatap* p) { // Beacon 打包参数为小端定长整数
    if (!p || !p->buffer || p->length < 4) return 0; // 参数不足返回 0，不越界读
    int32_t v = 0; memcpy(&v, p->buffer, 4); p->buffer += 4; p->length -= 4; return v;
}
static short LabBeaconDataShort(LabDatap* p) {
    if (!p || !p->buffer || p->length < 2) return 0;
    int16_t v = 0; memcpy(&v, p->buffer, 2); p->buffer += 2; p->length -= 2; return v;
}
static int LabBeaconDataLength(LabDatap* p) { return (p && p->length > 0) ? p->length : 0; }
static char* LabBeaconDataExtract(LabDatap* p, int* size) { // 前 4 字节为数据长度，随后为字节内容
    if (size) *size = 0;
    if (!p || !p->buffer || p->length < 4) return nullptr;
    uint32_t n = 0; memcpy(&n, p->buffer, 4); p->buffer += 4; p->length -= 4;
    if (n > static_cast<uint32_t>(p->length)) return nullptr; // 长度越界拒绝
    char* r = p->buffer; p->buffer += n; p->length -= static_cast<int>(n);
    if (size) *size = static_cast<int>(n); return r;
}
static bool LabFormatEnsure(LabFormatp* f, int need) { // 留 1 字节 NUL；失败返回 false
    if (!f || need < 0) return false;
    if (f->original && need + 1 <= f->size) return true;
    int cap = f->size ? f->size : 256; while (cap < need + 1) cap *= 2;
    char* p = static_cast<char*>(realloc(f->original, static_cast<size_t>(cap)));
    if (!p) return false;
    memset(p + f->size, 0, static_cast<size_t>(cap - f->size));
    f->original = p; f->buffer = p + f->length; f->size = cap; return true;
}
static void LabBeaconFormatAlloc(LabFormatp* f, int maxsz) {
    if (!f || maxsz < 1) return;
    f->original = static_cast<char*>(calloc(static_cast<size_t>(maxsz), 1)); // 失败时 original=nullptr
    f->buffer = f->original; f->length = 0; f->size = f->original ? maxsz : 0;
}
static void LabBeaconFormatReset(LabFormatp* f) {
    if (f && f->original) { f->length = 0; f->buffer = f->original; memset(f->original, 0, static_cast<size_t>(f->size)); }
}
static void LabBeaconFormatFree(LabFormatp* f) {
    if (f) { free(f->original); f->original = f->buffer = nullptr; f->length = f->size = 0; }
}
static void LabBeaconFormatAppend(LabFormatp* f, char* text, int len) {
    if (!f || !text || len <= 0 || !LabFormatEnsure(f, f->length + len)) return;
    memcpy(f->buffer, text, static_cast<size_t>(len)); f->buffer += len; f->length += len; *f->buffer = '\0';
}
static void LabBeaconFormatPrintf(LabFormatp* f, char* fmt, ...) {
    char buf[8192]; va_list ap; va_start(ap, fmt);
    int len = lab_vformat(buf, sizeof(buf), fmt, ap); va_end(ap);
    LabBeaconFormatAppend(f, buf, len);
}
static char* LabBeaconFormatToString(LabFormatp* f, int* size) {
    if (size) *size = 0;
    if (!f || !LabFormatEnsure(f, f->length)) return nullptr;
    *f->buffer = '\0'; if (size) *size = f->length; return f->original;
}
static void LabBeaconFormatInt(LabFormatp* f, int value) {
    if (f && LabFormatEnsure(f, f->length + 4)) {
        uint32_t v = static_cast<uint32_t>(value); memcpy(f->buffer, &v, 4);
        f->buffer += 4; f->length += 4; *f->buffer = '\0';
    }
}
static BOOL LabBeaconIsAdmin(void) { return FALSE; }             // 靶场桩：不提权
static BOOL LabBeaconUseToken(HANDLE) { return FALSE; }          // 靶场桩：不切换令牌
static void LabBeaconRevertToken(void) {}                         // 靶场桩：空操作
static BOOL LabToWideChar(char* src, wchar_t* dst, int max) {
    return (src && dst && max > 0 && MultiByteToWideChar(CP_ACP, 0, src, -1, dst, max) > 0) ? TRUE : FALSE;
}
static char* LabBeaconGetOutputData(int* outsize) {
    if (outsize) *outsize = static_cast<int>(g_output.size());
    g_output.push_back('\0'); char* p = g_output.data(); g_output.pop_back(); // 保证 C 串可读
    return p; // 调用方不得跨后续输出调用持有该指针
}
struct ApiBinding { const char* name; void* addr; };
static std::vector<ApiBinding> build_beacon_table() {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    void* csh = ntdll ? GetProcAddress(ntdll, "__C_specific_handler") : nullptr; // x64 __try 依赖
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
    if (csh) t.push_back({"__C_specific_handler", csh});
    return t;
}
// 2) D02 第 4 节 JSON Lines 日志（stderr；不含载荷字节、令牌与真实地址）
static std::string json_escape(const std::string& s) { // D02：单行 JSON 字符串转义
    std::string o;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { o += '\\'; o += static_cast<char>(c); }
        else if (c == '\n') o += "\\n"; else if (c == '\r') o += "\\r"; else if (c == '\t') o += "\\t";
        else if (c < 0x20) { char b[8]; snprintf(b, sizeof(b), "\\u%04x", c); o += b; }
        else o += static_cast<char>(c);
    }
    return o;
}
struct Logger {
    int threshold; // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
    void emit(int level, const char* event, int rc, const std::string& msg,
              const char* err = nullptr, long long bytes = -1) const {
        if (level < threshold) return;
        const char* lv[] = {"DEBUG", "INFO", "WARN", "ERROR"};
        FILETIME ft; GetSystemTimeAsFileTime(&ft); // UTC，100ns 单位
        ULARGE_INTEGER u; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
        uint64_t ms100 = u.QuadPart / 10000ull;
        time_t sec = static_cast<time_t>(ms100 / 1000ull); struct tm utc; gmtime_s(&utc, &sec);
        char ts[40]; strftime(ts, sizeof(ts), "%Y-%m-%dT%H:%M:%S", &utc);
        snprintf(ts + 19, sizeof(ts) - 19, ".%03uZ", static_cast<unsigned>(ms100 % 1000ull)); // RFC 3339 毫秒 + Z
        std::string m = msg.substr(0, 256); // D02：msg ≤256 字符且单行
        for (char& ch : m) if (ch == '\n' || ch == '\r') ch = ' ';
        fprintf(stderr, "{\"ts\":\"%s\",\"level\":\"%s\",\"component\":\"bof-coff\","
                        "\"event\":\"%s\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"",
                ts, lv[level], event, rc, json_escape(m).c_str());
        if (err) fprintf(stderr, ",\"err\":\"%s\"", json_escape(err).c_str());
        if (bytes >= 0) fprintf(stderr, ",\"bytes\":%lld", bytes);
        fprintf(stderr, "}\n"); fflush(stderr);
    }
};
// 3) RAII 清理：任意失败或异常都恢复 RW、清零私有页并释放已加载 DLL
struct LoaderGuard {
    uint8_t* region = nullptr; size_t regionSize = 0;
    std::vector<uint8_t*> secBases; std::vector<size_t> secSpans;
    uint8_t* commonBase = nullptr; size_t commonSize = 0;
    std::vector<std::wstring> modNames; std::vector<HMODULE> mods; // 一一对应，逆序 FreeLibrary
    std::vector<uint8_t> args;
    void cleanup() {
        if (region) {
            for (size_t i = 0; i < secBases.size() && i < secSpans.size(); ++i) {
                DWORD old = 0; // 保护切换后可能只读/可执行，先恢复 RW 再用 SecureZeroMemory 清零
                VirtualProtect(secBases[i], secSpans[i], PAGE_READWRITE, &old); SecureZeroMemory(secBases[i], secSpans[i]);
            }
            SecureZeroMemory(region, regionSize); VirtualFree(region, 0, MEM_RELEASE); region = nullptr; regionSize = 0;
        }
        if (commonBase) { SecureZeroMemory(commonBase, commonSize); VirtualFree(commonBase, 0, MEM_RELEASE); commonBase = nullptr; }
        for (size_t i = mods.size(); i > 0; --i) if (mods[i - 1]) FreeLibrary(mods[i - 1]); // 逆序释放导入 DLL
        mods.clear(); modNames.clear();
        if (!args.empty()) { SecureZeroMemory(args.data(), args.size()); args.clear(); }
        SecureZeroMemory(g_output.data(), g_output.size()); g_output.clear();
    }
    ~LoaderGuard() { cleanup(); }
};
// 4) 配置：JSON 最小严格解析（拒绝 BOM/非法 UTF-8/重复键/尾随内容；未知字段忽略）
static bool utf8_valid(const std::string& s) {
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c >= 0xC2 && c <= 0xDF) ? 2 : (c >= 0xE0 && c <= 0xEF) ? 3 : (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        for (size_t k = 1; k < n; ++k) if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        if (n == 3 && ((c == 0xE0 && static_cast<unsigned char>(s[i + 1]) < 0xA0) ||
                       (c == 0xED && static_cast<unsigned char>(s[i + 1]) >= 0xA0))) return false; // 过短/代理项
        if (n == 4 && ((c == 0xF0 && static_cast<unsigned char>(s[i + 1]) < 0x90) ||
                       (c == 0xF4 && static_cast<unsigned char>(s[i + 1]) >= 0x90))) return false;
        i += n;
    }
    return true;
}
struct JsonConfigParser {
    const std::string& s; size_t i = 0; int unknown = 0;
    std::map<std::string, std::string> fields; std::string err;
    explicit JsonConfigParser(const std::string& t) : s(t) {}
    void ws() { while (i < s.size() && (s[i] == ' ' || s[i] == '\t' || s[i] == '\r' || s[i] == '\n')) ++i; }
    bool hex4(uint32_t& v) { // \uXXXX 四位十六进制
        if (i + 4 > s.size()) return false;
        v = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s[i++]; v <<= 4;
            if (c >= '0' && c <= '9') v |= static_cast<uint32_t>(c - '0');
            else if (c >= 'a' && c <= 'f') v |= static_cast<uint32_t>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') v |= static_cast<uint32_t>(c - 'A' + 10);
            else return false;
        }
        return true;
    }
    bool parse_string(std::string& out) {
        if (i >= s.size() || s[i++] != '"') return false;
        out.clear();
        while (i < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[i++]);
            if (c == '"') return true;
            if (c < 0x20) return false; // JSON 控制字符必须转义
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (i >= s.size()) return false;
            char e = s[i++];
            switch (e) {
            case '"': case '\\': case '/': out += e; break;
            case 'b': out += '\b'; break; case 'f': out += '\f'; break;
            case 'n': out += '\n'; break; case 'r': out += '\r'; break; case 't': out += '\t'; break;
            case 'u': {
                uint32_t cp = 0; if (!hex4(cp) || (cp >= 0xD800 && cp <= 0xDFFF)) return false; // 拒绝未配对代理项
                if (cp < 0x80) out += static_cast<char>(cp);
                else if (cp < 0x800) { out += static_cast<char>(0xC0 | (cp >> 6)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
                else { out += static_cast<char>(0xE0 | (cp >> 12)); out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
                break;
            }
            default: return false;
            }
        }
        return false;
    }
    bool skip_value(int depth) { // 跳过未知字段的值（含嵌套对象/数组）
        if (depth > 32) return false;
        ws(); if (i >= s.size()) return false;
        if (s[i] == '"') { std::string tmp; return parse_string(tmp); }
        if (s[i] == '{' || s[i] == '[') {
            char open = s[i++], close = (open == '{') ? '}' : ']'; ws();
            if (i < s.size() && s[i] == close) { ++i; return true; }
            for (;;) {
                if (open == '{') { std::string k; if (!parse_string(k)) return false; ws(); if (i >= s.size() || s[i++] != ':') return false; }
                if (!skip_value(depth + 1)) return false;
                ws(); if (i >= s.size()) return false;
                if (s[i] == ',') { ++i; continue; }
                if (s[i] == close) { ++i; return true; }
                return false;
            }
        }
        size_t b = i;
        while (i < s.size() && s[i] != ',' && s[i] != '}' && s[i] != ']' && s[i] != ' ' && s[i] != '\t' && s[i] != '\r' && s[i] != '\n') ++i;
        std::string lit = s.substr(b, i - b);
        return lit == "true" || lit == "false" || lit == "null" ||
               (!lit.empty() && lit.find_first_not_of("0123456789+-.eE") == std::string::npos);
    }
    bool parse() {
        if (s.empty() || s.size() > kMaxCfg) { err = "E_JSON: empty or oversize config"; return false; }
        if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
            static_cast<unsigned char>(s[1]) == 0xBB && static_cast<unsigned char>(s[2]) == 0xBF) { err = "E_JSON: UTF-8 BOM"; return false; }
        if (!utf8_valid(s)) { err = "E_JSON: invalid UTF-8"; return false; }
        ws(); if (i >= s.size() || s[i] != '{') { err = "E_JSON: top level is not object"; return false; }
        ++i; ws();
        if (i < s.size() && s[i] == '}') { ++i; ws(); return i == s.size(); }
        for (;;) {
            std::string key;
            if (!parse_string(key)) { err = "E_JSON: bad key"; return false; }
            ws(); if (i >= s.size() || s[i++] != ':') { err = "E_JSON: missing colon"; return false; }
            ws(); if (fields.count(key)) { err = "E_JSON: duplicate key"; return false; }
            if (key == "coff_object" || key == "entry_symbol" || key == "arg_hex" || key == "log_level") {
                std::string val;
                if (!parse_string(val)) { err = "E_VERIFY: expected string for " + key; return false; }
                fields[key] = val;
            } else { ++unknown; if (!skip_value(0)) { err = "E_JSON: bad value"; return false; } }
            ws(); if (i >= s.size()) { err = "E_JSON: unexpected EOF"; return false; }
            if (s[i] == ',') { ++i; ws(); continue; }
            if (s[i] == '}') { ++i; break; }
            err = "E_JSON: bad separator"; return false;
        }
        ws(); if (i != s.size()) { err = "E_JSON: trailing content"; return false; }
        return true;
    }
};
static std::wstring utf8_to_wide(const std::string& s) { // UTF-8 → UTF-16LE 宽字符
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, nullptr, 0); if (n <= 0) return L"";
    std::wstring w(static_cast<size_t>(n), L'\0'); MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1)); return w;
}
static std::string wide_to_utf8(const std::wstring& w) {
    if (w.empty()) return "";
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, nullptr, 0, nullptr, nullptr); if (n <= 0) return "";
    std::string s(static_cast<size_t>(n), '\0'); WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, &s[0], n, nullptr, nullptr);
    s.resize(static_cast<size_t>(n - 1)); return s;
}
static std::wstring get_env_w(const wchar_t* name) { // 读取宽字符环境变量，未设置返回空串
    DWORD n = GetEnvironmentVariableW(name, nullptr, 0); if (n <= 1) return L"";
    std::wstring v(static_cast<size_t>(n), L'\0'); if (GetEnvironmentVariableW(name, &v[0], n) == 0) return L"";
    v.resize(static_cast<size_t>(n - 1)); return v;
}
static std::string get_env_a(const char* name) {
    DWORD n = GetEnvironmentVariableA(name, nullptr, 0); if (n <= 1) return "";
    std::string v(static_cast<size_t>(n), '\0'); if (GetEnvironmentVariableA(name, &v[0], n) == 0) return "";
    v.resize(static_cast<size_t>(n - 1)); return v;
}
// 编译期默认宏（隔离靶场值）；外部 /D 覆盖时须同时定义全部五个
#ifndef CSKF_COFF_OBJECT_DEFAULT
#define CSKF_COFF_OBJECT_DEFAULT "./lab/demo.o"
#define CSKF_ENTRY_SYMBOL_DEFAULT "go"
#define CSKF_ARG_HEX_DEFAULT ""
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
static int log_level_index(const std::string& s) {
    if (s == "DEBUG") return 0; if (s == "INFO") return 1; if (s == "WARN") return 2; if (s == "ERROR") return 3; return -1;
}
static bool hex_nibble(char c, uint8_t& v) {
    if (c >= '0' && c <= '9') { v = static_cast<uint8_t>(c - '0'); return true; }
    if (c >= 'a' && c <= 'f') { v = static_cast<uint8_t>(c - 'a' + 10); return true; }
    if (c >= 'A' && c <= 'F') { v = static_cast<uint8_t>(c - 'A' + 10); return true; }
    return false;
}
// 5) COFF 静态校验与视图：--selftest 在此止步，不分配内存、不加载 DLL
struct CoffView {
    const IMAGE_FILE_HEADER* hdr = nullptr; const IMAGE_SECTION_HEADER* secs = nullptr;
    uint32_t strtabOff = 0, strtabSize = 0; std::vector<uint32_t> span; uint64_t totalSpan = 0;
};
static uint32_t rd_u32(const std::vector<uint8_t>& d, size_t off) { uint32_t v = 0; memcpy(&v, d.data() + off, 4); return v; }
static uint64_t align_up(uint64_t v, uint64_t a) { return (v + a - 1) & ~(a - 1); }
static bool range_ok(uint64_t off, uint64_t len, uint64_t total) { return off <= total && len <= total - off; }
static bool supported_reloc(uint16_t t) { return t == 0 || (t >= 0x0001 && t <= 0x0009); }
static bool get_symbol_name(const std::vector<uint8_t>& d, const CoffView& v, uint32_t idx, std::string& out) {
    if (idx >= v.hdr->NumberOfSymbols) return false;
    const CoffSymbol* s = reinterpret_cast<const CoffSymbol*>(
        d.data() + static_cast<size_t>(v.hdr->PointerToSymbolTable) + static_cast<size_t>(idx) * sizeof(CoffSymbol));
    if (s->Name.Long[0] == 0) { // 长名：后 4 字节为 STRING 表偏移，须在表内 NUL 结尾
        uint32_t off = s->Name.Long[1]; if (off < 4 || off >= v.strtabSize) return false;
        const char* p = reinterpret_cast<const char*>(d.data() + v.strtabOff + off);
        size_t lim = static_cast<size_t>(v.strtabSize - off), n = 0;
        while (n < lim && p[n] != '\0') ++n;
        if (n == lim) return false;
        out.assign(p, n);
    } else { // 8 字节短名可能无 NUL，补终止符
        out.assign(s->Name.Short, 8);
        size_t nul = out.find('\0'); if (nul != std::string::npos) out.resize(nul);
    }
    return !out.empty();
}
enum class ExtKind { Beacon, LibFunc, ImpKernel32, Unknown };
// 外部符号分类（selftest 只分类不取址）：Beacon 内建 / LIB$Func@N / __imp_ 内核 API
static ExtKind classify_external(const std::string& raw, const std::vector<ApiBinding>& table,
                                 std::string& lib, std::string& func) {
    std::string bare = raw; bool hasImp = false;
    if (bare.compare(0, 6, "__imp_") == 0) { bare = bare.substr(6); hasImp = true; }
    if (bare.empty()) return ExtKind::Unknown;
    for (const auto& e : table) if (bare == e.name && e.addr != nullptr) return ExtKind::Beacon;
    size_t dollar = bare.find('$'), at = bare.rfind('@');
    if (dollar != std::string::npos && at != std::string::npos && at > dollar + 1 && at + 1 < bare.size()) {
        std::string l = bare.substr(0, dollar), f = bare.substr(dollar + 1, at - dollar - 1);
        bool digits = true;
        for (size_t k = at + 1; k < bare.size(); ++k) if (!isdigit(static_cast<unsigned char>(bare[k]))) digits = false;
        if (digits && !l.empty() && !f.empty()) { lib = l; func = f; return ExtKind::LibFunc; }
    }
    if (hasImp) { lib = "kernel32.dll"; func = bare; return ExtKind::ImpKernel32; }
    return ExtKind::Unknown;
}
static bool validate_coff(const std::vector<uint8_t>& d, const std::vector<ApiBinding>& table,
                          CoffView& v, const Logger& log, std::string& err) {
    if (d.size() < sizeof(IMAGE_FILE_HEADER)) { err = "E_VERIFY: file smaller than COFF header"; return false; }
    v.hdr = reinterpret_cast<const IMAGE_FILE_HEADER*>(d.data());
    if (v.hdr->Machine != IMAGE_FILE_MACHINE_AMD64) { err = "E_VERIFY: Machine is not AMD64"; return false; }
    if (v.hdr->SizeOfOptionalHeader != 0) { err = "E_VERIFY: SizeOfOptionalHeader must be 0"; return false; } // 区分 PE 映像
    uint32_t ns = v.hdr->NumberOfSections; // 节数须在 1–96
    if (ns == 0 || ns > kMaxSections) { err = "E_VERIFY: NumberOfSections out of range"; return false; }
    uint64_t secOff = sizeof(IMAGE_FILE_HEADER) + v.hdr->SizeOfOptionalHeader; // 对象文件固定为 20
    uint64_t secBytes = static_cast<uint64_t>(ns) * sizeof(IMAGE_SECTION_HEADER);
    if (!range_ok(secOff, secBytes, d.size())) { err = "E_VERIFY: section table out of bounds"; return false; }
    v.secs = reinterpret_cast<const IMAGE_SECTION_HEADER*>(d.data() + secOff);
    v.span.assign(ns, 0); v.totalSpan = 0;
    uint32_t nSym = v.hdr->NumberOfSymbols, symOff = v.hdr->PointerToSymbolTable;
    if (nSym > kMaxSymbols) { err = "E_VERIFY: NumberOfSymbols too large"; return false; }
    if (nSym > 0) {
        if (!range_ok(symOff, static_cast<uint64_t>(nSym) * sizeof(CoffSymbol), d.size()) || symOff < secOff + secBytes)
            { err = "E_VERIFY: symbol table invalid"; return false; }
        v.strtabOff = symOff + static_cast<uint32_t>(nSym) * sizeof(CoffSymbol); // STRING 表紧随符号表
        if (!range_ok(v.strtabOff, 4, d.size())) { err = "E_VERIFY: missing STRING table size"; return false; }
        v.strtabSize = rd_u32(d, v.strtabOff); // 前 4 字节为含自身在内的总长度
        if (v.strtabSize < 4 || !range_ok(v.strtabOff, v.strtabSize, d.size())) { err = "E_VERIFY: STRING table invalid"; return false; }
    }
    for (uint32_t i = 0; i < ns; ++i) { // 节边界与按页对齐跨度
        const IMAGE_SECTION_HEADER& s = v.secs[i];
        if (s.SizeOfRawData && !range_ok(s.PointerToRawData, s.SizeOfRawData, d.size())) { err = "E_VERIFY: raw data out of bounds"; return false; }
        if (s.NumberOfRelocations && !range_ok(s.PointerToRelocations, static_cast<uint64_t>(s.NumberOfRelocations) * sizeof(CoffReloc), d.size()))
            { err = "E_VERIFY: reloc table out of bounds"; return false; }
        uint64_t sp = align_up(std::max(s.VirtualSize, s.SizeOfRawData), kPage);
        if (sp == 0 || sp > 64ull << 20) { err = "E_VERIFY: section span invalid"; return false; }
        v.span[i] = static_cast<uint32_t>(sp); v.totalSpan += sp;
        if (v.totalSpan > kMaxRegion) { err = "E_VERIFY: total span exceeds 256 MiB"; return false; }
    }
    for (uint32_t i = 0; i < ns; ++i) { // 逐条核对重定位记录
        const IMAGE_SECTION_HEADER& s = v.secs[i];
        for (uint32_t j = 0; j < s.NumberOfRelocations; ++j) {
            const CoffReloc* r = reinterpret_cast<const CoffReloc*>(
                d.data() + static_cast<size_t>(s.PointerToRelocations) + static_cast<size_t>(j) * sizeof(CoffReloc));
            uint32_t width = (r->Type == 0x0001) ? 8 : (r->Type == 0x0000 ? 0 : 4);
            if (!supported_reloc(r->Type) || !range_ok(r->VirtualAddress, width, v.span[i]))
                { err = "E_VERIFY: unsupported relocation or site out of section"; return false; }
            if (r->SymbolTableIndex >= nSym) { err = "E_VERIFY: SymbolTableIndex out of range"; return false; }
            const CoffSymbol* sym = reinterpret_cast<const CoffSymbol*>(
                d.data() + static_cast<size_t>(symOff) + static_cast<size_t>(r->SymbolTableIndex) * sizeof(CoffSymbol));
            std::string name;
            if (!get_symbol_name(d, v, r->SymbolTableIndex, name)) { err = "E_VERIFY: bad symbol name"; return false; }
            if (sym->SectionNumber > 0) {
                uint32_t sn = static_cast<uint32_t>(sym->SectionNumber);
                if (sn > ns || sym->Value >= v.span[sn - 1]) { err = "E_VERIFY: defined symbol outside section"; return false; }
            } else if (sym->SectionNumber == 0 && sym->Value == 0) {
                std::string lib, func;
                if (classify_external(name, table, lib, func) == ExtKind::Unknown)
                    { err = "E_VERIFY: unresolvable external symbol " + name.substr(0, 64); return false; }
            } else { err = "E_VERIFY: unsupported common/debug/absolute symbol"; return false; }
        }
    }
    log.emit(1, "coff.verified", 0, "COFF AMD64 verified", nullptr, static_cast<long long>(d.size()));
    return true;
}
// 6) 外部符号与 IMAGE_IMPORT_DESCRIPTOR 解析（仅非 selftest 路径）
static bool dll_allowed(const std::string& name) { // 白名单：禁止任意路径加载
    if (name.find_first_of("\\/") != std::string::npos || name.find("..") != std::string::npos) return false;
    std::string low = name;
    for (char& c : low) c = static_cast<char>(tolower(static_cast<unsigned char>(c)));
    return low == "kernel32.dll" || low == "user32.dll" || low == "advapi32.dll" ||
           low == "msvcrt.dll" || low == "ucrtbase.dll";
}
static HMODULE load_allowed_dll(const std::string& name, LoaderGuard& g) {
    if (!dll_allowed(name)) return nullptr;
    for (size_t k = 0; k < g.modNames.size(); ++k) if (wide_to_utf8(g.modNames[k]) == name) return g.mods[k];
    std::wstring w = utf8_to_wide(name);
    HMODULE h = LoadLibraryW(w.c_str()); // 由 guard 记录并在结束时逆序 FreeLibrary
    if (h) { g.modNames.push_back(w); g.mods.push_back(h); }
    return h;
}
static void* resolve_external(const std::string& raw, const std::vector<ApiBinding>& table,
                              LoaderGuard& g, std::string& err) {
    std::string lib, func;
    ExtKind k = classify_external(raw, table, lib, func);
    if (k == ExtKind::Beacon) {
        std::string bare = (raw.compare(0, 6, "__imp_") == 0) ? raw.substr(6) : raw;
        for (const auto& e : table) if (bare == e.name) return e.addr;
    }
    HMODULE h = load_allowed_dll(lib, g);
    if (!h) { err = "E_VERIFY: LoadLibraryW failed for " + lib.substr(0, 64); return nullptr; }
    void* p = GetProcAddress(h, func.c_str()); // @N 已在分类时剥离
    if (!p) { err = "E_VERIFY: GetProcAddress failed for " + func.substr(0, 64); return nullptr; }
    return p;
}
static const char* cstr_in_span(uint8_t* base, uint32_t off, uint32_t span) {
    if (off >= span) return nullptr;
    const char* p = reinterpret_cast<const char*>(base + off);
    return memchr(p, '\0', span - off) ? p : nullptr; // 字符串必须在节内 NUL 结尾
}
static bool resolve_import_descriptors(const CoffView& v, const std::vector<uint8_t*>& bases,
                                       LoaderGuard& g, const Logger& log, std::string& err) {
    uint32_t procs = 0;
    for (uint32_t si = 0; si < v.hdr->NumberOfSections; ++si) {
        if (v.span[si] < sizeof(IMAGE_IMPORT_DESCRIPTOR)) continue;
        uint8_t* base = bases[si]; // COFF 对象中描述符 Name/Thunk 均解释为本节内偏移
        for (uint32_t off = 0; off + sizeof(IMAGE_IMPORT_DESCRIPTOR) <= v.span[si]; off += sizeof(IMAGE_IMPORT_DESCRIPTOR)) {
            const IMAGE_IMPORT_DESCRIPTOR* desc = reinterpret_cast<const IMAGE_IMPORT_DESCRIPTOR*>(base + off);
            if (desc->Name == 0 && desc->OriginalFirstThunk == 0 && desc->FirstThunk == 0 &&
                desc->TimeDateStamp == 0 && desc->ForwarderChain == 0) break; // 全零终止项
            const char* dllName = cstr_in_span(base, desc->Name, v.span[si]);
            if (!dllName || !dll_allowed(dllName)) break; // 非导入表数据，停止扫描本节
            HMODULE h = load_allowed_dll(dllName, g);
            if (!h) { err = "E_VERIFY: import LoadLibraryW failed"; return false; }
            uint32_t intOff = desc->OriginalFirstThunk ? desc->OriginalFirstThunk : desc->FirstThunk;
            uint32_t iatOff = desc->FirstThunk;
            if (!range_ok(intOff, 8, v.span[si]) || !range_ok(iatOff, 8, v.span[si])) {
                err = "E_VERIFY: import thunk offset out of section"; return false;
            }
            const IMAGE_THUNK_DATA64* ints = reinterpret_cast<const IMAGE_THUNK_DATA64*>(base + intOff);
            IMAGE_THUNK_DATA64* iats = reinterpret_cast<IMAGE_THUNK_DATA64*>(base + iatOff);
            uint32_t maxThunks = (v.span[si] - std::min(intOff, iatOff)) / sizeof(IMAGE_THUNK_DATA64);
            for (uint32_t k = 0; k < maxThunks; ++k) {
                uint64_t ord = ints[k].u1.Ordinal;
                if (ord == 0) break; // INT/IAT 以全零 thunk 终止
                FARPROC proc = nullptr;
                if (IMAGE_SNAP_BY_ORDINAL64(ord)) { // 最高位置位按序号，低 16 位为序号
                    proc = GetProcAddress(h, MAKEINTRESOURCEA(IMAGE_ORDINAL64(ord)));
                } else {
                    uint32_t ibnOff = static_cast<uint32_t>(ints[k].u1.AddressOfData);
                    if (!range_ok(ibnOff, sizeof(IMAGE_IMPORT_BY_NAME), v.span[si])) { err = "E_VERIFY: IMAGE_IMPORT_BY_NAME out of section"; return false; }
                    const char* fn = cstr_in_span(base, ibnOff + 2, v.span[si]); // 先校验边界；Hint 占 2 字节，名称自 +2 起
                    if (!fn) { err = "E_VERIFY: import function name not terminated"; return false; }
                    proc = GetProcAddress(h, fn);
                }
                if (!proc) { err = "E_VERIFY: import GetProcAddress failed"; return false; }
                iats[k].u1.Function = reinterpret_cast<uint64_t>(proc); // 填充 IAT 槽位
                ++procs;
            }
        }
    }
    if (procs) log.emit(1, "import.done", 0, "import descriptors resolved", nullptr, procs);
    return true;
}
// 7) 重定位应用与节保护切换
static DWORD protection_from_characteristics(uint32_t ch) {
    bool x = (ch & IMAGE_SCN_MEM_EXECUTE) != 0, r = (ch & IMAGE_SCN_MEM_READ) != 0, w = (ch & IMAGE_SCN_MEM_WRITE) != 0;
    DWORD p = x ? (w ? PAGE_EXECUTE_READWRITE : (r ? PAGE_EXECUTE_READ : PAGE_EXECUTE))
                : (w ? PAGE_READWRITE : (r ? PAGE_READONLY : PAGE_NOACCESS));
    if (ch & IMAGE_SCN_MEM_NOT_CACHED) p |= PAGE_NOCACHE;
    return p;
}
static bool apply_relocations(const std::vector<uint8_t>& d, const CoffView& v,
                              const std::vector<uint8_t*>& bases, uint8_t* region,
                              const std::vector<ApiBinding>& table, LoaderGuard& g,
                              const Logger& log, std::string& err) {
    uint64_t count = 0;
    for (uint32_t si = 0; si < v.hdr->NumberOfSections; ++si) {
        const IMAGE_SECTION_HEADER& s = v.secs[si];
        for (uint32_t j = 0; j < s.NumberOfRelocations; ++j) {
            const CoffReloc* r = reinterpret_cast<const CoffReloc*>(
                d.data() + static_cast<size_t>(s.PointerToRelocations) + static_cast<size_t>(j) * sizeof(CoffReloc));
            const CoffSymbol* sym = reinterpret_cast<const CoffSymbol*>(
                d.data() + static_cast<size_t>(v.hdr->PointerToSymbolTable) + static_cast<size_t>(r->SymbolTableIndex) * sizeof(CoffSymbol));
            uint8_t* site = bases[si] + r->VirtualAddress; // VirtualAddress 为节内偏移
            uintptr_t target = 0;
            if (sym->SectionNumber > 0) {
                target = reinterpret_cast<uintptr_t>(bases[sym->SectionNumber - 1] + sym->Value);
            } else {
                std::string name;
                if (!get_symbol_name(d, v, r->SymbolTableIndex, name)) { err = "E_VERIFY: bad external symbol"; return false; }
                void* addr = resolve_external(name, table, g, err);
                if (!addr) return false;
                target = reinterpret_cast<uintptr_t>(addr);
            }
            switch (r->Type) {
            case 0x0000: break; // IMAGE_REL_AMD64_ABSOLUTE：填充/绝对值，不改
            case 0x0001: { // ADDR64：8 字节绝对 VA；64 位无符号加法按 2^64 环绕
                uint64_t a = 0; memcpy(&a, site, 8); a += static_cast<uint64_t>(target); memcpy(site, &a, 8); break;
            }
            case 0x0002: case 0x0003: { // ADDR32 / ADDR32NB（后者以连续区域基址作 RVA 原点）
                uint32_t a = 0; memcpy(&a, site, 4);
                uint64_t baseVal = (r->Type == 0x0003) ? (static_cast<uint64_t>(target) - reinterpret_cast<uintptr_t>(region)) : static_cast<uint64_t>(target);
                uint64_t res = static_cast<uint64_t>(a) + baseVal;
                if (res > UINT32_MAX) { err = "E_VERIFY: ADDR32/ADDR32NB target truncated"; return false; }
                uint32_t v32 = static_cast<uint32_t>(res); memcpy(site, &v32, 4); break;
            }
            case 0x0004: case 0x0005: case 0x0006: case 0x0007: case 0x0008: case 0x0009: {
                // REL32(_1.._5)：相对重定位点之后 4+n 字节的有符号 32 位位移，溢出即失败
                uint32_t n = static_cast<uint32_t>(r->Type - 0x0004);
                int32_t a = 0; memcpy(&a, site, 4);
                int64_t disp = static_cast<int64_t>(a) + static_cast<int64_t>(target)
                             - static_cast<int64_t>(reinterpret_cast<uintptr_t>(site) + 4 + n);
                if (disp < INT32_MIN || disp > INT32_MAX) { err = "E_VERIFY: REL32 displacement overflow"; return false; }
                int32_t v32 = static_cast<int32_t>(disp); memcpy(site, &v32, 4); break;
            }
            default: err = "E_VERIFY: unsupported relocation type"; return false;
            }
            ++count;
        }
    }
    log.emit(1, "reloc.done", 0, "AMD64 relocations applied", nullptr, static_cast<long long>(count));
    return true;
}
// 8) 读文件、查入口与主流程
static int fail(const Logger& log, int rc, const char* code, const char* event, const std::string& msg) {
    log.emit(3, event, rc, msg.substr(0, 200), (std::string(code) + ": " + msg).c_str());
    return rc;
}
static bool read_coff_file(const std::wstring& path, std::vector<uint8_t>& out, const Logger& log, int& rc, std::string& err) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) { rc = 1; err = "E_NOT_FOUND: coff object missing"; }
        else if (e == ERROR_ACCESS_DENIED || e == ERROR_SHARING_VIOLATION) { rc = 4; err = "E_PERM: read denied"; }
        else { rc = 2; err = "E_INTERNAL: CreateFileW failed"; }
        return false;
    }
    LARGE_INTEGER sz;
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || sz.QuadPart > static_cast<LONGLONG>(kMaxCoff))
        { CloseHandle(h); rc = 3; err = "E_VERIFY: coff file empty or over 16 MiB"; return false; }
    out.resize(static_cast<size_t>(sz.QuadPart));
    DWORD done = 0; BOOL ok = ReadFile(h, out.data(), static_cast<DWORD>(out.size()), &done, nullptr);
    DWORD lastErr = ok ? 0 : GetLastError(); CloseHandle(h);
    if (!ok || done != out.size()) {
        rc = (lastErr == ERROR_ACCESS_DENIED) ? 4 : 2;
        err = (rc == 4) ? "E_PERM: read denied" : "E_INTERNAL: ReadFile failed"; return false;
    }
    log.emit(1, "coff.read", 0, "coff object bytes read", nullptr, done); return true;
}
static bool path_in_system_dir(const std::wstring& path) {
    wchar_t sys[MAX_PATH], win[MAX_PATH], wow[MAX_PATH];
    GetSystemDirectoryW(sys, MAX_PATH); GetWindowsDirectoryW(win, MAX_PATH);
    swprintf_s(wow, MAX_PATH, L"%ls\\SysWOW64", win);
    return _wcsnicmp(path.c_str(), sys, wcslen(sys)) == 0 || _wcsnicmp(path.c_str(), wow, wcslen(wow)) == 0;
}
static bool find_entry(const std::vector<uint8_t>& d, const CoffView& v, const std::string& name,
                       const std::vector<uint8_t*>& bases, void*& fn, std::string& err) {
    for (uint32_t i = 0; i < v.hdr->NumberOfSymbols;) {
        const CoffSymbol* s = reinterpret_cast<const CoffSymbol*>(
            d.data() + static_cast<size_t>(v.hdr->PointerToSymbolTable) + static_cast<size_t>(i) * sizeof(CoffSymbol));
        std::string symName;
        if (s->NumberOfAuxSymbols == 0 && get_symbol_name(d, v, i, symName) && symName == name) {
            if (s->SectionNumber <= 0 || static_cast<uint32_t>(s->SectionNumber) > v.hdr->NumberOfSections ||
                s->Value >= v.span[s->SectionNumber - 1]) { err = "E_VERIFY: entry symbol outside section"; return false; }
            uint32_t sn = static_cast<uint32_t>(s->SectionNumber);
            if ((v.secs[sn - 1].Characteristics & IMAGE_SCN_MEM_EXECUTE) == 0) { err = "E_VERIFY: entry section not executable"; return false; }
            fn = reinterpret_cast<void*>(bases[sn - 1] + s->Value); return true;
        }
        i += 1u + s->NumberOfAuxSymbols; // 跳过辅助符号记录
    }
    err = "E_VERIFY: entry symbol not found: " + name.substr(0, 64); return false;
}
int wmain(int argc, wchar_t** argv) {
    LoaderGuard guard; // 异常与所有失败路径的统一清理
    std::wstring cliCoff, cliConfig, coffPath;
    std::string cliEntry, cliArgHex, cliLog, entry, argHex, logLevel;
    bool selftest = false, labAck = false, help = false, hasLogCli = false;
    Logger log(1); // 默认 INFO，读取配置后更新
    for (int i = 1; i < argc; ++i) {
        std::wstring a = argv[i]; // 未知选项或缺值按 D02 退出 1（E_ARG）
        auto need = [&](std::wstring& dst) -> bool { if (i + 1 >= argc) return false; dst = argv[++i]; return true; };
        std::wstring w;
        if (a == L"--help") help = true;
        else if (a == L"--selftest") selftest = true;
        else if (a == L"--lab-ack") labAck = true;
        else if (a == L"--coff") { if (!need(cliCoff)) return fail(log, 1, "E_ARG", "fatal", "missing --coff value"); }
        else if (a == L"--config") { if (!need(cliConfig)) return fail(log, 1, "E_ARG", "fatal", "missing --config value"); }
        else if (a == L"--entry") { if (!need(w)) return fail(log, 1, "E_ARG", "fatal", "missing --entry value"); cliEntry = wide_to_utf8(w); }
        else if (a == L"--arg-hex") { if (!need(w)) return fail(log, 1, "E_ARG", "fatal", "missing --arg-hex value"); cliArgHex = wide_to_utf8(w); }
        else if (a == L"--log-level") { if (!need(w)) return fail(log, 1, "E_ARG", "fatal", "missing --log-level value"); cliLog = wide_to_utf8(w); hasLogCli = true; }
        else return fail(log, 1, "E_ARG", "fatal", "unknown argument");
    }
    if (help) {
        fwprintf(stdout, L"usage: BofCoffLoader [--coff <OBJ>] [--entry go] [--arg-hex <HEX>] [--config <JSON>] [--log-level INFO] [--selftest] [--lab-ack]\n");
        return 0;
    }
    // D02 四层注入优先级：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏
    std::wstring envCfg = get_env_w(L"CSKF_CONFIG");
    std::wstring cfgPath = !cliConfig.empty() ? cliConfig : (!envCfg.empty() ? envCfg : utf8_to_wide(CSKF_CONFIG_DEFAULT));
    bool explicitCfg = !cliConfig.empty() || !envCfg.empty();
    std::map<std::string, std::string> jf;
    HANDLE cf = CreateFileW(cfgPath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (cf == INVALID_HANDLE_VALUE) { if (explicitCfg) return fail(log, 1, "E_ARG", "config.load", "explicit config not found"); }
    else {
        LARGE_INTEGER sz; GetFileSizeEx(cf, &sz);
        if (sz.QuadPart > static_cast<LONGLONG>(kMaxCfg)) { CloseHandle(cf); return fail(log, 3, "E_JSON", "config.load", "config over 1 MiB"); }
        if (sz.QuadPart > 0) {
            std::string text(static_cast<size_t>(sz.QuadPart), '\0'); DWORD got = 0;
            if (!ReadFile(cf, &text[0], static_cast<DWORD>(text.size()), &got, nullptr) || got != text.size()) {
                CloseHandle(cf); return fail(log, 2, "E_INTERNAL", "config.load", "read config failed");
            }
            JsonConfigParser jp(text);
            if (!jp.parse()) { CloseHandle(cf); return fail(log, 3, jp.err.substr(0, 7).c_str(), "config.load", jp.err); }
            jf = jp.fields;
            if (jp.unknown) log.emit(2, "config.unknown", 0, "unknown JSON field(s) ignored");
        }
        CloseHandle(cf);
    }
    std::wstring envCoff = get_env_w(L"CSKF_COFF_OBJECT");
    coffPath = !cliCoff.empty() ? cliCoff : (!envCoff.empty() ? envCoff :
               (jf.count("coff_object") ? utf8_to_wide(jf["coff_object"]) : utf8_to_wide(CSKF_COFF_OBJECT_DEFAULT)));
    std::string envEntry = get_env_a("CSKF_ENTRY_SYMBOL"), envArg = get_env_a("CSKF_ARG_HEX"), envLog = get_env_a("CSKF_LOG_LEVEL");
    entry = !cliEntry.empty() ? cliEntry : (!envEntry.empty() ? envEntry : (jf.count("entry_symbol") ? jf["entry_symbol"] : CSKF_ENTRY_SYMBOL_DEFAULT));
    argHex = !cliArgHex.empty() ? cliArgHex : (!envArg.empty() ? envArg : (jf.count("arg_hex") ? jf["arg_hex"] : CSKF_ARG_HEX_DEFAULT));
    logLevel = hasLogCli ? cliLog : (!envLog.empty() ? envLog : (jf.count("log_level") ? jf["log_level"] : CSKF_LOG_LEVEL_DEFAULT));
    int lv = log_level_index(logLevel); if (lv < 0) return fail(log, 3, "E_VERIFY", "config.loaded", "invalid log_level");
    log.threshold = lv;
    if (coffPath.empty() || coffPath.size() > 260) return fail(log, 1, "E_ARG", "config.loaded", "coff path invalid");
    if (entry.empty() || entry.size() > 128 || !(isalpha(static_cast<unsigned char>(entry[0])) || entry[0] == '_'))
        return fail(log, 1, "E_ARG", "config.loaded", "invalid entry symbol");
    for (char c : entry) if (!(isalnum(static_cast<unsigned char>(c)) || c == '_' || c == '@' || c == '$'))
        return fail(log, 1, "E_ARG", "config.loaded", "invalid entry symbol character");
    if (argHex.size() % 2 || argHex.size() / 2 > kMaxArg) return fail(log, 1, "E_ARG", "config.loaded", "arg_hex length invalid");
    guard.args.reserve(argHex.size() / 2);
    for (size_t i = 0; i < argHex.size(); i += 2) {
        uint8_t hi = 0, lo = 0;
        if (!hex_nibble(argHex[i], hi) || !hex_nibble(argHex[i + 1], lo)) return fail(log, 1, "E_ARG", "config.loaded", "arg_hex not hex");
        guard.args.push_back(static_cast<uint8_t>((hi << 4) | lo));
    }
    log.emit(1, "config.loaded", 0, "config loaded: log_level=" + logLevel + " entry=" + entry);
    if (path_in_system_dir(coffPath)) return fail(log, 1, "E_ARG", "fatal", "coff object in system directory refused");
    std::vector<uint8_t> data; int rc = 0; std::string err;
    if (!read_coff_file(coffPath, data, log, rc, err)) return fail(log, rc, err.substr(0, 7).c_str(), "coff.read", err);
    std::vector<ApiBinding> beacon = build_beacon_table();
    CoffView view;
    if (!validate_coff(data, beacon, view, log, err)) return fail(log, 3, "E_VERIFY", "coff.verified", err);
    // --selftest 只校验头与重定位表，不分配可执行内存、不加载依赖、不执行入口
    if (selftest) { log.emit(1, "selftest.ok", 0, "COFF header and relocations validated; entry not executed", nullptr, data.size()); return 0; }
    if (!labAck) return fail(log, 1, "E_ARG", "lab.ack", "--lab-ack required to map and execute COFF");
    // 公共符号（SectionNumber==0 && Value>0）按 16 字节对齐汇总并分配清零块
    uint64_t commonNeed = 0;
    for (uint32_t i = 0; i < view.hdr->NumberOfSymbols;) {
        const CoffSymbol* s = reinterpret_cast<const CoffSymbol*>(data.data() +
            static_cast<size_t>(view.hdr->PointerToSymbolTable) + static_cast<size_t>(i) * sizeof(CoffSymbol));
        if (s->SectionNumber == 0 && s->Value > 0 && s->StorageClass == IMAGE_SYM_CLASS_EXTERNAL)
            commonNeed = align_up(commonNeed + s->Value, 16);
        i += 1u + s->NumberOfAuxSymbols;
    }
    if (commonNeed > 64ull << 20) return fail(log, 3, "E_VERIFY", "image.alloc", "common block too large");
    if (commonNeed) {
        guard.commonBase = static_cast<uint8_t*>(VirtualAlloc(nullptr, static_cast<size_t>(commonNeed), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
        if (!guard.commonBase) return fail(log, 2, "E_INTERNAL", "image.alloc", "VirtualAlloc common failed");
        guard.commonSize = static_cast<size_t>(commonNeed);
    }
    // 一次分配按页对齐的连续区域（先 RW），再逐节复制并清零 BSS/对齐尾部
    guard.region = static_cast<uint8_t*>(VirtualAlloc(nullptr, static_cast<size_t>(view.totalSpan), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    if (!guard.region) {
        DWORD e = GetLastError();
        return fail(log, (e == ERROR_ACCESS_DENIED) ? 4 : 2, (e == ERROR_ACCESS_DENIED) ? "E_PERM" : "E_INTERNAL",
                    "image.alloc", "VirtualAlloc region failed");
    }
    guard.regionSize = static_cast<size_t>(view.totalSpan);
    std::vector<uint8_t*> bases(view.hdr->NumberOfSections, nullptr);
    uint64_t cursor = 0;
    for (uint32_t i = 0; i < view.hdr->NumberOfSections; ++i) {
        const IMAGE_SECTION_HEADER& s = view.secs[i];
        bases[i] = guard.region + cursor; guard.secBases.push_back(bases[i]); guard.secSpans.push_back(view.span[i]);
        if (s.SizeOfRawData) memcpy(bases[i], data.data() + s.PointerToRawData, s.SizeOfRawData);
        if (view.span[i] > s.SizeOfRawData) memset(bases[i] + s.SizeOfRawData, 0, view.span[i] - s.SizeOfRawData); // BSS 清零
        cursor += view.span[i];
    }
    log.emit(1, "section.copied", 0, "sections copied and BSS zeroed", nullptr, static_cast<long long>(view.totalSpan));
    // 先重定位（描述符字段可能带重定位），再解析导入描述符填充 IAT
    if (!apply_relocations(data, view, bases, guard.region, beacon, guard, log, err)) return fail(log, 3, "E_VERIFY", "reloc.done", err);
    if (!resolve_import_descriptors(view, bases, guard, log, err)) return fail(log, 3, "E_VERIFY", "import.done", err);
    for (uint32_t i = 0; i < view.hdr->NumberOfSections; ++i) {
        DWORD old = 0;
        if (!VirtualProtect(bases[i], view.span[i], protection_from_characteristics(view.secs[i].Characteristics), &old)) {
            DWORD e = GetLastError();
            return fail(log, (e == ERROR_ACCESS_DENIED) ? 4 : 2, (e == ERROR_ACCESS_DENIED) ? "E_PERM" : "E_INTERNAL",
                        "protect.done", "VirtualProtect failed");
        }
    }
    FlushInstructionCache(GetCurrentProcess(), guard.region, guard.regionSize);
    log.emit(1, "protect.done", 0, "section protections applied and instruction cache flushed");
    void* entryFn = nullptr;
    if (!find_entry(data, view, entry, bases, entryFn, err)) return fail(log, 3, "E_VERIFY", "bof.entry", err);
    log.emit(1, "bof.entry", 0, "calling BOF entry " + entry);
    typedef void (*BofEntry)(char*, int); // x64：RCX=参数缓冲，RDX=长度；go 返回 void
    reinterpret_cast<BofEntry>(entryFn)(reinterpret_cast<char*>(guard.args.data()), static_cast<int>(guard.args.size()));
    log.emit(1, "bof.returned", 0, "BOF entry returned", nullptr, static_cast<long long>(g_output.size())); // 只记输出长度
    guard.cleanup();
    log.emit(1, "cleanup.done", 0, "sections and args zeroed, region freed, loaded modules released");
    return 0;
}
```
条件：仅在已授权隔离靶场、自有测试虚拟机或自有测试进程使用；`<COFF_OBJECT>` 为自写或公开许可的无害 AMD64 COFF 对象且通过 `--lab-ack` 确认，`--selftest` 不分配内存、不加载依赖、不执行入口；系统目录对象与白名单外导入 DLL 被源码拒绝。
检测/噪声：进程内出现 `VirtualAlloc(PAGE_READWRITE)`、逐节写入与 `VirtualProtect` 保护变更、`FlushInstructionCache`、按导入表/外部符号触发的 `LoadLibraryW` 与 `GetProcAddress`、手动调用 `go`；COFF 主体无 Sysmon 7 模块加载事件，详见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 BofCoffLoader.cpp kernel32.lib`（MSVC 19.3x，VS 2022 17.x x64 开发者命令提示符；Windows SDK 10.0.22621；输出 `BofCoffLoader.exe`，编译产物不提交；仅静态撰写与核对，本次未执行编译或运行）。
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
