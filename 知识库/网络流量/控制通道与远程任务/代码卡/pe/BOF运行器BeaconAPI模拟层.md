# BOF 扩展：Beacon API 模拟层（R-C2X-186）
语言/运行时：C++17（MSVC x64；`/std:c++17 /LD` 导出 DLL，同文件构建 EXE 本地运行器） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`advapi32.lib`、MSVC 19.3x（VS 2022 x64 工具集）；`shell32.dll!IsUserAnAdmin` 运行时按需解析 ｜ 前提与权限：仅已授权隔离靶场、自编 DLL 与本地运行器，当前用户权限、无需管理员、不跨进程、不监听端口、不连任何 C2；输入为自写或公开许可的无害 AMD64 BOF COFF 对象 ｜ 动作：`最小导出 12 个 Beacon* API（datap/formatp 与官方 x64 签名一致）→ 解析 BOF COFF → VirtualAlloc 各节复制与 BSS 清零 → 本模块导出表 GetProcAddress 解析 Beacon* 与 __imp_* 符号、系统 DLL 白名单解析普通外部符号 → 处理 IMAGE_REL_AMD64_REL32/ADDR64 等重定位 → 解析 IMAGE_IMPORT_DESCRIPTOR → 按 VirtualProtect 切换节保护 → 调 go(char* args, int len) 并接收解析后的打包参数；BeaconPrintf/BeaconOutput 经 vsnprintf 后本地打印并记录输出缓冲` ｜ 占位符：`<BOF_FILE>`、`<ARGS>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应 R-C2X-186，给出一份可拼接为单文件 `BOF运行器BeaconAPI模拟层.cpp`（UTF-8 无 BOM）的 C++17 教学实现，面向防守方与隔离靶场学习者，说明 Beacon Object File（BOF）运行所依赖的 **Beacon API 模拟层**由哪些导出函数、数据结构与符号绑定步骤组成，以及这些组成在进程内存中与系统遥测中留下什么可观测痕迹。同一源文件有两种构建形态：

- `/LD` 构建产出 `BOF运行器BeaconAPI模拟层.dll`，导出表仅含清单要求的 12 个 `Beacon*` 最小导出（`extern "C" __declspec(dllexport)`）；
- 默认 EXE 构建产出本地运行器 `BOF运行器BeaconAPI模拟层.exe`，使用同一份 API 实现并把相同 12 个名称从**本模块（EXE）导出表**导出，运行器解析 COFF 符号表中的 `Beacon*` 与 `__imp_*` 时直接对 `GetModuleHandle(nullptr)` 调 `GetProcAddress`，不依赖加载外部 DLL，也不加载任何真实 C2 植入体。

运行器与 [BOF/COFF 内存加载器（R-C2X-41）](../../../../检测响应/免杀与终端规避/代码卡/loader/BOF与COFF加载器.md)衔接：COFF 头/节/符号/重定位的字段口径一致，本卡把重点放在「模拟层导出面 + 符号到导出表的绑定 + 本地输出缓冲」而非重述全部加载器细节。输入 `<BOF_FILE>` 是使用者自写或公开许可的无害 AMD64 COFF 对象（典型最小 BOF 只调 `BeaconPrintf`/`BeaconOutput` 打印一行文本），`<ARGS>` 是十六进制编码的 Beacon 打包参数（可选 `--args-text` 由运行器用 `BeaconFormat*` 现场打包）。程序只操作当前进程，读本地文件、分配私有内存、写控制台/`stderr` 日志；不创建套接字、不发起 DNS/HTTP 请求、不写注册表、不创建服务或计划任务、不注入其他进程。所有路径与参数均为隔离靶场占位值，不含真实域名、公网 IP、密钥、令牌或第三方载荷。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」，写法与详尽注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡为静态撰写与文档核对，**未在编写环境编译、运行或采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **12 个最小导出与 ABI 一致性**。`datap` 为 `char* original; char* buffer; int length; int size;`（x64 下 24 字节），`formatp` 为 `char* buffer; int length; int size; int maxsz;`（x64 下 32 字节），字段顺序与官方 `beacon.h` 一致；BOF 直接按指针读写这两个结构，任何增删字段或改序都会令现成 BOF 读错偏移。12 个导出函数都用 `extern "C" __declspec(dllexport)`，x64 下名称不装饰；x64 Microsoft ABI 统一用 RCX/RDX/R8/R9 传前四个参数、栈 16 字节对齐，因此 `__cdecl`/`__stdcall` 声明差异不改变寄存器布局，但参数个数与宽度必须与 BOF 侧声明一致（`BeaconPrintf(int, const char*, ...)` 为变参，`BeaconOutput(int, char*, int)` 的 `len` 是 `int` 而非 `size_t`）。清单中的「最小导出」刻意不含 `BeaconUseToken`/`BeaconRevertToken`/`BeaconGetOutputData` 等扩展 API：包含这些符号的 BOF 会在本模拟层上解析失败并退出 3（`E_VERIFY`），这是预期边界而非缺陷。

2. **Beacon 打包参数解析口径**。`BeaconDataParse` 只初始化 `original`/`buffer`/`length=0`/`size`，不拷贝数据；`BeaconDataInt` 读 4 字节小端有符号整数、`BeaconDataShort` 读 2 字节小端短整数，两者**没有长度前缀**；`BeaconDataExtract` 先读 4 字节小端长度 `n`，再返回指向随后 `n` 字节的指针并把 `*outsize` 设为 `n`。越界时返回 `0`/`nullptr` 且不推进游标，BOF 需要自行检查返回值。`<ARGS>` 采用与 R-C2X-41 `--arg-hex` 一致的十六进制字节串，例如 `0500000068656c6c6f` 表示 `BeaconDataExtract` 可读出的 5 字节 `"hello"`；`--args-text <文本>` 则让运行器用 `BeaconFormatAlloc`/`BeaconFormatAppend`/`BeaconFormatToString`/`BeaconFormatFree` 现场拼出「4 字节长度 + UTF-8 文本」，用于演示格式化 API 与解析 API 的配对。

3. **输出缓冲只落在本地**。`BeaconPrintf` 用 `vsnprintf` 格式化到 8192 字节栈缓冲后转交 `BeaconOutput`；`BeaconOutput` 按 `type` 把字节写到 `stdout`（`CALLBACK_OUTPUT=0`、`CALLBACK_OUTPUT_UTF8=0x20`）或 `stderr`（`CALLBACK_ERROR=0x0d`），并在临界区保护下把 `(type, bytes)` 追加到进程内 `g_outLog`（总上限 1 MiB，超出只累加 `g_outDropped` 不再保存）。运行器日志只记录输出条数、总字节数与 FNV-1a 前 8 位十六进制摘要，不打印 BOF 输出全文，符合 D02 第 4.3 节脱敏规则；BOF 全程不获得任何发送函数，因此「无网络行为」由导出面与导入白名单共同保证。

4. **符号绑定顺序与 `__imp_*` 处理**。BOF 由 MinGW/GCC 或 MSVC 编译为 COFF `.obj` 时，未定义外部符号可能是 `BeaconPrintf`（直接调用）或 `__imp_BeaconPrintf`（经 `__declspec(dllimport)` 引用 IAT 槽位），也可能带 `KERNEL32$Sleep@4` 形式。本运行器先按节分配内存并清零，再遍历 18 字节符号主记录：已定义符号（`SectionNumber > 0`）算 `secBase[SectionNumber - 1] + Value`；绝对符号（`SectionNumber == -1`）取 `Value`；未定义符号（`SectionNumber == 0 && Value == 0`）先精确匹配本模块 12 个导出名，再去掉 `__imp_` 前缀匹配，最后按「库名$函数名@参数字节数」拆分并在系统 DLL 白名单内 `LoadLibraryW`/`GetProcAddress`。随后做重定位，最后才扫描数据节中的 `IMAGE_IMPORT_DESCRIPTOR` 写 IAT——因为导入描述符的 `Name`/`FirstThunk` 字段本身可能带 `ADDR32NB` 重定位。遍历符号须按 `1 + NumberOfAuxSymbols` 步进，不能逐条加 1。

5. **重定位与节保护**。`IMAGE_REL_AMD64_ADDR64`（`0x0001`）为 8 字节 `*(uint64_t*)site += target + addend`；`IMAGE_REL_AMD64_REL32`（`0x0004`）为 `*(int32_t*)site = target - (site + 4) + addend` 并检有符号 32 位范围；同时支持 `ADDR32`、`ADDR32NB`、`REL32_1`–`REL32_5`，`ABSOLUTE` 为空操作，其余类型显式报 `E_VERIFY` 而非静默跳过。`addend` 取重定位点原有值（链接器约定通常为 0）。各节按 4096 字节对齐成连续 `MEM_PRIVATE` 区域，先 `PAGE_READWRITE` 复制与重定位，再按节特征把代码节设为 `PAGE_EXECUTE_READ`、可写数据节设为 `PAGE_READWRITE`、只读数据节设为 `PAGE_READONLY`，并 `FlushInstructionCache`；不在可执行区常驻 RWX。BOF 的 `go` 为 `void` 返回，其业务成败只能从 `BeaconOutput` 输出判断；运行器用独立 `__try/__except` 包装入口调用，把 BOF 内部结构化异常转为退出码 2（`E_INTERNAL`），避免演示进程直接崩溃。

6. **安全边界与只读自检**。`--selftest` 只初始化输出临界区、核对 12 个导出名并用合成 `datap`/`formatp` 缓冲逐项断言 API 语义，不读 `<BOF_FILE>`、不分配可执行内存、不调用 `LoadLibraryW` 加载白名单 DLL、不执行 `go`。正式执行需显式 `--lab-ack`，并拒绝路径含 `..` 或位于 `System32`/`SysWOW64`/Windows 目录的 COFF 对象；导入 DLL 限制为 `kernel32.dll`、`user32.dll`、`advapi32.dll`、`ntdll.dll`、`shell32.dll` 白名单，且显式拒绝 `ws2_32.dll`、`wininet.dll`、`winhttp.dll`、`mswsock.dll` 等联网库，保证「仅靶场本地、不连任何 C2」在代码层可被审计。

## 配置、占位符与日志

本卡只列出实际使用的占位符。`<CONFIG_FILE>`、`<LOG_LEVEL>` 取 D02 第 2 节现有定义；`<BOF_FILE>`、`<ARGS>` 为清单行指定的本卡占位符（对应 D02 第 2 节的四层注入规则），尚未登记 D02 第 2 节固定表与 D18 术语表，**写卡时回填**；本卡不新增其他占位符，也不使用 `<TARGET_PID>`（只操作当前进程）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<BOF_FILE>` | path，默认 `./lab/demo.obj`；相对当前工作目录，≤260 字符，不含 `..` 段，文件 ≤16 MiB | `bof_file` | `CSKF_BOF_FILE` | `CSKF_BOF_FILE_DEFAULT` | `--bof-file` | 自写或公开许可的无害 AMD64 COFF 对象；`--selftest` 不读取 |
| `<ARGS>` | string，默认 `""`；偶数位十六进制，解码后 ≤64 KiB | `args` | `CSKF_ARGS` | `CSKF_ARGS_DEFAULT` | `--args` | 传给 `go` 的 Beacon 打包参数字节；`--args-text` 存在时由后者覆盖 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有命令行选项（不占用 D02 占位符）：`--args-text <文本>`（用 `BeaconFormat*` 打包 UTF-8 文本为 `<ARGS>` 格式，≤64 KiB，优先于 `<ARGS>`）、`--selftest`（只读自检，不读 BOF、不分配可执行内存）、`--lab-ack`（执行 BOF 入口前的靶场显式确认）、`--help`。合并顺序严格为「命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏」；默认 `./cskf.json` 不存在时跳过文件层并记 WARN，显式 `--config`/`CSKF_CONFIG` 指向的文件不存在退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`），字段类型非字符串退出 3（`E_VERIFY`），最终路径/枚举/十六进制越界退出 1（`E_ARG`）；未知 JSON 字段忽略并各记一条 WARN（只记字段名、不记值）。

隔离靶场 `cskf.json` 示例（只含本卡读取的字段，合法 JSON，可用 `jq -e . cskf.json` 校验）：

```json
{
  "log_level": "INFO",
  "bof_file": "./lab/demo.obj",
  "args": ""
}
```
条件：仅在隔离靶场临时目录使用；不含令牌、凭据、真实主机与公网地址，实验结束后删除，不提交入库。JSON 不支持注释与尾随逗号；测试对象文件在其他自建子目录时用 `--bof-file` 或 `CSKF_BOF_FILE` 临时覆盖。
检测/噪声：读取配置只产生本地文件打开/读取行为，不分配可执行内存、不执行入口；`config.loaded` 只记合并后的日志级别、相对 BOF 路径与参数字节数，不打印配置全文或参数内容。

`stderr` 按 D02 第 4 节输出 UTF-8 无 BOM 的 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `bofapi`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符并转义），可选 `err`、`bytes`、`duration_ms`。事件名：`config.loaded`、`config.unknown_field`、`config.default_missing`、`exports.bound`、`coff.verified`、`section.copied`、`symbol.external`、`api.export`、`reloc.done`、`import.done`、`protect.done`、`beacon.output`、`bof.returned`、`selftest.begin`、`selftest.ok`、`fatal`。

虚构的成功流程日志示例（时间戳与摘要为示意值，非实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"bofapi","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO bof_file=./lab/demo.obj args_bytes=0"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"bofapi","event":"exports.bound","session_id":"","task_id":"","rc":0,"msg":"12 Beacon exports resolved from current module"}
{"ts":"2026-12-23T08:00:00.145Z","level":"INFO","component":"bofapi","event":"bof.returned","session_id":"","task_id":"","rc":0,"msg":"go returned: output_entries=2 output_bytes=34 out_digest=9a7b3c1e","bytes":34,"duration_ms":12}
```
条件：仅在已授权隔离靶场运行；`stderr` 可由调用方重定向到仅当前用户可读写的临时文件（如 `2> run.jsonl`），用 `jq -c . run.jsonl` 校验每行合法性，用完删除且不提交。
检测/噪声：以上是**程序自产日志**，不是 EDR、ETW 或 Sysmon 遥测，攻击实现也可删除或伪造；防守判定必须以系统侧事件、导出表与内存扫描为主，自产 JSONL 只作实验步骤对齐辅助，`beacon.output` 只记长度与摘要、不记 BOF 输出全文。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；COFF 校验、符号绑定、重定位、`go` 调用与清理全部完成 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知/缺值参数；`--log-level` 非枚举、路径为空/超 260/含 `..` 或位于系统目录、`<ARGS>` 非法十六进制或超长、`--args-text` 超 64 KiB；缺 `--lab-ack`；显式配置文件不存在；`<BOF_FILE>` 不存在（`E_NOT_FOUND`）；入口符号 `go` 缺失（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 非权限类文件 I/O 错误；`VirtualAlloc`/`VirtualProtect`/`FlushInstructionCache` 非权限失败；`LoadLibraryW`/`GetProcAddress` 非权限失败；`go` 内结构化异常（退出 2，`E_INTERNAL`）；未预期 C++ 异常兜底 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；`log_level`/`bof_file`/`args` 类型非字符串；12 个导出名缺失、非 AMD64 COFF、可选头非 0、头/节/符号/字符串表/重定位越界、不支持的重定位类型、未定义符号无法解析、导入 DLL 不在白名单或含联网库、入口节不可执行、自检断言失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置或 `<BOF_FILE>` 读取 `ERROR_ACCESS_DENIED`；`VirtualAlloc`/`VirtualProtect`/`LoadLibraryW` 返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS` |

构建：`cl /nologo /std:c++17 /EHsc /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS /LD BOF运行器BeaconAPI模拟层.cpp kernel32.lib advapi32.lib && cl /nologo /std:c++17 /EHsc /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS BOF运行器BeaconAPI模拟层.cpp kernel32.lib advapi32.lib`（MSVC 19.3x 及以上、VS 2022 x64 Native Tools Command Prompt、Windows SDK 10.0.22621；前者产出导出 12 个 `Beacon*` 的 DLL，后者产出本地运行器 EXE；编译产物不提交）。

校验：`BOF运行器BeaconAPI模拟层.exe --selftest`（期望退出码 0 且 `stdout` 末行以 `selftest ok` 开头；另用 `dumpbin /exports BOF运行器BeaconAPI模拟层.dll` 核对恰好 12 个 `Beacon*` 导出名，有 `cskf.json` 时用 `jq -e . cskf.json` 校验）。

## 代码单元

源码按职责分为 15 段，每段依次为解析、一个代码块（块首一句「`BOF运行器BeaconAPI模拟层.cpp` 第 n/15 段：职责」标注注释）与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉块首段标注注释）即得完整单文件 `BOF运行器BeaconAPI模拟层.cpp`；全部辅助函数在匿名命名空间内定义，仅 12 个 Beacon API 带 `extern "C" __declspec(dllexport)`。

### 1. 文件头、最小导出原型、结构与全局状态

本段给出编译前提、四个编译期默认宏、全局上限常量、`datap`/`formatp`/`CardError`/`LabConfig`/`OutputEntry` 定义，以及 12 个 Beacon API 的 `extern "C"` 导出原型。它们共同确定模拟层的二进制导出面与线程安全状态；本段不执行任何加载动作。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 1/15 段：文件头、最小导出原型、结构与全局状态
// BOF运行器BeaconAPI模拟层.cpp —— R-C2X-186 本地 Beacon API 模拟层与 BOF COFF 运行器
// 输入 <BOF_FILE>（自写/公开许可 AMD64 COFF）、<ARGS>（十六进制打包参数）、D02 四层配置。
// /LD 构建产出 12 个 Beacon* 的 DLL；EXE 构建从本模块导出表解析同一组 API，无网络。
// 依赖 Windows SDK 10.0.22621、kernel32.lib、advapi32.lib、MSVC 19.3x x64；无自定义头文件。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：CheckTokenMembership 等令牌接口可用
#endif
#include <windows.h>
#include <winnt.h>
#include <algorithm>
#include <cctype>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <map>
#include <string>
#include <vector>

// 编译期默认宏只作隔离靶场占位值；实际值按「命令行 > CSKF_* > JSON > 宏」合并。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_BOF_FILE_DEFAULT
#define CSKF_BOF_FILE_DEFAULT "./lab/demo.obj"
#endif
#ifndef CSKF_ARGS_DEFAULT
#define CSKF_ARGS_DEFAULT ""
#endif

// EXE 与 DLL 构建都从本模块导出表暴露同一组最小 API 名，供 GetProcAddress 本模块解析。
#define CSKF_API_EXPORT __declspec(dllexport)
namespace {
constexpr size_t kMaxCfgBytes = 1048576;     // D02 配置文件上限 1 MiB
constexpr size_t kMaxBofBytes = 16777216;    // COFF 对象文件上限 16 MiB
constexpr size_t kMaxArgsBytes = 65536;      // 打包参数与文本参数上限 64 KiB
constexpr size_t kMaxOutputBytes = 1048576;  // 模拟层本地输出缓冲上限 1 MiB
constexpr size_t kMaxSections = 96;          // 节数上限，防损坏节表导致超大循环
constexpr size_t kMaxSymbols = 65536;        // 符号主记录数上限
constexpr size_t kMaxTotalBytes = 67108864;  // 各节按页对齐后的总跨度上限 64 MiB
constexpr DWORD kMaxRelocsPerSection = 65536;
constexpr size_t kMaxPrintfBytes = 8192;     // BeaconPrintf 单次格式化上限
constexpr int kCallbackOutput = 0;           // CALLBACK_OUTPUT：标准输出
constexpr int kCallbackError = 0x0d;         // CALLBACK_ERROR：错误输出
constexpr int kCallbackOutputUtf8 = 0x20;    // CALLBACK_OUTPUT_UTF8：UTF-8 输出

// datap 四字段顺序与官方 beacon.h 一致（x64 下 24 字节），BOF 直接按指针读写。
struct datap {
    char* original;  // 原始参数缓冲起点，便于 BOF 回溯
    char* buffer;    // 当前读取游标，每读一个字段向前推进
    int length;      // 已消费字节数
    int size;        // 参数总长度（缓冲容量）
};
// formatp 四字段顺序与官方 beacon.h 一致（x64 下 32 字节），供 BeaconFormat* 累积输出。
struct formatp {
    char* buffer;    // malloc 分配的连续缓冲
    int length;      // 当前已使用长度
    int size;        // 当前已使用字节数（与 length 同步）
    int maxsz;       // 分配的总容量
};
// CardError 把 D02 退出码 0–4 与短码携带到 main 统一写 fatal 日志。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* s, const std::string& d) : code(c), shortCode(s), detail(d) {}
};
// LabConfig 保存四层合并后的最终值；各 has* 标志区分命令行覆盖与默认回退。
struct LabConfig {
    std::string configPath; bool explicitConfig = false;
    std::string logLevel; bool hasLogLevel = false;
    std::string bofFile; bool hasBofFile = false;
    std::string args; bool hasArgs = false;
    std::string argsText; bool hasArgsText = false;
    bool selftest = false, labAck = false, help = false;
};
// OutputEntry 记录一次 BeaconOutput/BeaconPrintf 的类型与字节副本，仅用于本地统计与脱敏日志。
struct OutputEntry { int type; std::vector<char> bytes; };
// 最小导出清单：12 个函数与官方 beacon.h 的 x64 签名一致，extern "C" 保证名称不装饰。
extern "C" {
CSKF_API_EXPORT void BeaconDataParse(datap* parser, char* buffer, int size);
CSKF_API_EXPORT char* BeaconDataExtract(datap* parser, int* outsize);
CSKF_API_EXPORT int BeaconDataInt(datap* parser);
CSKF_API_EXPORT short BeaconDataShort(datap* parser);
CSKF_API_EXPORT void BeaconPrintf(int type, const char* fmt, ...);
CSKF_API_EXPORT void BeaconOutput(int type, char* data, int len);
CSKF_API_EXPORT void BeaconFormatAlloc(formatp* buf, int maxsz);
CSKF_API_EXPORT void BeaconFormatAppend(formatp* buf, char* data, int len);
CSKF_API_EXPORT void BeaconFormatPrintf(formatp* buf, char* fmt, ...);
CSKF_API_EXPORT char* BeaconFormatToString(formatp* buf, int* size);
CSKF_API_EXPORT void BeaconFormatFree(formatp* buf);
CSKF_API_EXPORT BOOL BeaconIsAdmin();
}
// 全局输出日志由临界区保护，BOF 在自身线程调用 BeaconOutput 时不与运行器日志竞争。
CRITICAL_SECTION g_outCs;
bool g_outCsReady = false;
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；默认 INFO
std::vector<OutputEntry> g_outLog;
size_t g_outTotal = 0;
size_t g_outDropped = 0;
```
条件：见卡头前提；MSVC x64 构建，包含 `windows.h` 前 `_WIN32_WINNT` 与 `WIN32_LEAN_AND_MEAN` 生效。
检测/噪声：无独立行为；导出表含 12 个 `Beacon*` 名称，是该机制最稳定的静态与内存扫描特征。

### 2. UTF-8 校验与精简 JSON 解析

本段实现 D02 第 3.2 节要求的无 BOM UTF-8 校验与仅覆盖本卡字符串字段的扁平 JSON 对象解析。它拒绝重复键、非字符串值、非法转义与尾随内容，失败时由 `err` 携带 `E_JSON` 或 `E_VERIFY` 短码，避免把配置错误误判为 COFF 错误。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 2/15 段：UTF-8 校验与精简 JSON 解析
// isValidUtf8：拒绝 BOM 与非法 UTF-8 字节序列；输入为配置文件原始字节串，返回是否合法。
bool isValidUtf8(const std::string& s) {
    // BOM（EF BB BF）在 D02 第 5.2 节判为 E_JSON，先单独拒绝
    if (s.size() >= 3 && (unsigned char)s[0] == 0xEF && (unsigned char)s[1] == 0xBB && (unsigned char)s[2] == 0xBF)
        return false;
    // 按 RFC 3629 校验首字节范围、续字节数与续字节取值
    for (size_t i = 0; i < s.size();) {
        unsigned char c = (unsigned char)s[i];
        size_t need = 0;
        if (c < 0x80) { ++i; continue; }
        else if (c >= 0xC2 && c <= 0xDF) need = 1;
        else if (c >= 0xE0 && c <= 0xEF) need = 2;
        else if (c >= 0xF0 && c <= 0xF4) need = 3;
        else return false;
        if (i + need >= s.size()) return false;  // 续字节不足
        for (size_t k = 1; k <= need; ++k) {
            unsigned char d = (unsigned char)s[i + k];
            if ((d & 0xC0) != 0x80) return false;  // 续字节必须形如 10xxxxxx
            // 首字节对第二字节的附加约束，排除超长编码与代理码位
            if (k == 1 && ((c == 0xE0 && d < 0xA0) || (c == 0xED && d > 0x9F) ||
                           (c == 0xF0 && d < 0x90) || (c == 0xF4 && d > 0x8F))) return false;
        }
        i += need + 1;
    }
    return true;
}
// parseConfigJson：解析扁平字符串字段到 out；失败返回 false 并填 err（"<短码>: <原因>"）。
// 仅接受 JSON 对象与字符串值，拒绝数字/布尔/数组/对象值以免与 D02 数值字段语义冲突。
bool parseConfigJson(const std::string& text, std::map<std::string, std::string>& out, std::string& err) {
    size_t i = 0, n = text.size();
    auto skipWs = [&]() { while (i < n && (text[i] == ' ' || text[i] == '\t' || text[i] == '\r' || text[i] == '\n')) ++i; };
    auto readString = [&](std::string& s) -> bool {
        if (i >= n || text[i] != '"') return false;
        ++i; s.clear();
        while (i < n) {
            unsigned char c = (unsigned char)text[i++];
            if (c == '"') return true;
            if (c < 0x20) return false;  // 未转义控制字符非法
            if (c != '\\') { s.push_back((char)c); continue; }
            if (i >= n) return false;
            char e = text[i++];
            if (e == '"' || e == '\\' || e == '/') s.push_back(e);
            else if (e == 'b') s.push_back('\b');
            else if (e == 'f') s.push_back('\f');
            else if (e == 'n') s.push_back('\n');
            else if (e == 'r') s.push_back('\r');
            else if (e == 't') s.push_back('\t');
            else if (e == 'u') {
                // 仅解码 BMP 的 \uXXXX；代理对与非法十六进制拒绝，避免静默丢字符
                if (i + 4 > n) return false;
                uint32_t cp = 0;
                for (int k = 0; k < 4; ++k) {
                    char h = text[i++]; cp <<= 4;
                    if (h >= '0' && h <= '9') cp |= (uint32_t)(h - '0');
                    else if (h >= 'a' && h <= 'f') cp |= (uint32_t)(h - 'a' + 10);
                    else if (h >= 'A' && h <= 'F') cp |= (uint32_t)(h - 'A' + 10);
                    else return false;
                }
                if (cp >= 0xD800 && cp <= 0xDFFF) return false;
                if (cp < 0x80) s.push_back((char)cp);
                else if (cp < 0x800) { s.push_back((char)(0xC0 | (cp >> 6))); s.push_back((char)(0x80 | (cp & 0x3F))); }
                else { s.push_back((char)(0xE0 | (cp >> 12))); s.push_back((char)(0x80 | ((cp >> 6) & 0x3F))); s.push_back((char)(0x80 | (cp & 0x3F))); }
            } else return false;
        }
        return false;  // 未遇到闭合引号
    };
    skipWs();
    if (i >= n || text[i] != '{') { err = "E_JSON: top-level object required"; return false; }
    ++i; skipWs();
    if (i < n && text[i] == '}') { ++i; skipWs(); if (i != n) { err = "E_JSON: trailing content"; return false; } return true; }
    while (i < n) {
        std::string key, val;
        if (!readString(key)) { err = "E_JSON: invalid object key"; return false; }
        skipWs();
        if (i >= n || text[i] != ':') { err = "E_JSON: colon required"; return false; }
        ++i; skipWs();
        if (i >= n || text[i] != '"') { err = "E_VERIFY: only string fields are supported"; return false; }
        if (!readString(val)) { err = "E_JSON: invalid string value"; return false; }
        if (out.count(key)) { err = "E_JSON: duplicate key"; return false; }
        out[key] = val;
        skipWs();
        if (i < n && text[i] == ',') { ++i; skipWs(); continue; }
        if (i < n && text[i] == '}') { ++i; break; }
        err = "E_JSON: comma or closing brace required"; return false;
    }
    skipWs();
    if (i != n) { err = "E_JSON: trailing content"; return false; }
    return true;
}
```
条件：配置文件须为 UTF-8 无 BOM、≤1 MiB；本卡读取的字段均为字符串类型。
检测/噪声：无独立行为，随主流程（配置合并）触发，不产生可执行内存或外联。

### 3. JSON Lines 日志与通用工具

本段提供 `nowUtc`、`jsonEscape`、`emitLog`、`isSafeRelPath`、`readFileBytes`、`hexDecode` 与 `fnv8`。日志严格按 D02 第 4 节固定字段输出，`msg`/`err` 转义后单行 ≤256 字符；路径与十六进制校验在解析 COFF 之前完成，避免把不可信输入带进内存分配阶段。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 3/15 段：JSON Lines 日志与通用工具
// nowUtc：生成 RFC 3339 UTC 毫秒时间戳（带 Z），供 D02 日志 ts 字段使用。
std::string nowUtc() {
    SYSTEMTIME st; GetSystemTime(&st);
    char buf[32];
    snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
             st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return buf;
}
// jsonEscape：把单行文本转义为合法 JSON 字符串内容，并截断到 256 字符（含省略标记）。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (size_t i = 0; i < s.size() && out.size() < 240; ++i) {
        unsigned char c = (unsigned char)s[i];
        if (c == '"') out += "\\\"";
        else if (c == '\\') out += "\\\\";
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) { char b[8]; snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
        else out.push_back((char)c);
    }
    if (s.size() > 240) out += "...";
    return out;
}
// emitLog：按 <LOG_LEVEL> 过滤后向 stderr 写一行 D02 JSONL；bytes/duration_ms 为 -1 时省略。
void emitLog(int rc, const char* level, const char* event, const char* msg,
             const char* err = nullptr, long long bytes = -1, int durationMs = -1) {
    const char* order[] = {"DEBUG", "INFO", "WARN", "ERROR"};
    int lvl = 3;
    for (int i = 0; i < 4; ++i) if (strcmp(level, order[i]) == 0) { lvl = i; break; }
    if (lvl < g_logLevel) return;  // 低于当前阈值的日志不写
    std::string line = "{\"ts\":\"" + nowUtc() + "\",\"level\":\"" + level +
                       "\",\"component\":\"bofapi\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
                       ",\"msg\":\"" + jsonEscape(msg) + "\"";
    if (err) line += ",\"err\":\"" + jsonEscape(err) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}\n";
    fwrite(line.data(), 1, line.size(), stderr);
    fflush(stderr);
}
// isSafeRelPath：拒绝空串、控制字符、绝对路径、盘符、UNC 与 .. 段，仅允许本地相对路径。
bool isSafeRelPath(const std::string& p) {
    if (p.empty() || p.size() > 260) return false;
    if (p[0] == '\\' || p[0] == '/' || (p.size() >= 2 && p[1] == ':')) return false;
    for (size_t i = 0; i < p.size(); ++i) {
        unsigned char c = (unsigned char)p[i];
        if (c < 0x20 || c == 0x7f) return false;
        if (c == '/' || c == '\\') {
            // 检查下一路径段是否为 .. 或空段（连续分隔符）
            if (i + 1 >= p.size() || p[i + 1] == '/' || p[i + 1] == '\\') return false;
            if (i + 2 < p.size() && p[i + 1] == '.' && p[i + 2] == '.') {
                if (i + 3 == p.size() || p[i + 3] == '/' || p[i + 3] == '\\') return false;
            }
        }
    }
    return true;
}
// readFileBytes：读取本地文件大小不超过 cap 的字节；explicit 控制文件缺失是否按 E_ARG 退出。
std::string readFileBytes(const std::string& path, size_t cap, bool explicitPath) {
    HANDLE h = CreateFileA(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED || e == ERROR_SHARING_VIOLATION) throw CardError(4, "E_PERM", "file access denied");
        if (explicitPath || e != ERROR_FILE_NOT_FOUND) throw CardError(1, "E_NOT_FOUND", "file not found or unreadable");
        return "";
    }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || (uint64_t)sz.QuadPart > cap) {
        CloseHandle(h);
        throw CardError(3, "E_VERIFY", "file size invalid or exceeds cap");
    }
    std::string data((size_t)sz.QuadPart, '\0');
    DWORD done = 0;
    // 循环读至 EOF，防止单次 ReadFile 短读导致内容截断
    while (done < data.size()) {
        DWORD chunk = 0;
        if (!ReadFile(h, &data[done], (DWORD)(data.size() - done), &chunk, nullptr) || chunk == 0) {
            CloseHandle(h);
            throw CardError(2, "E_INTERNAL", "file read failed or shortened");
        }
        done += chunk;
    }
    CloseHandle(h);
    return data;
}
// hexDecode：解码偶数位十六进制串到 out；非法字符或超 cap 返回 false。
bool hexDecode(const std::string& s, std::vector<uint8_t>& out) {
    out.clear();
    if (s.size() % 2 || s.size() / 2 > kMaxArgsBytes) return false;
    auto nib = [](char c) -> int {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        return -1;
    };
    for (size_t i = 0; i < s.size(); i += 2) {
        int hi = nib(s[i]), lo = nib(s[i + 1]);
        if (hi < 0 || lo < 0) return false;
        out.push_back((uint8_t)((hi << 4) | lo));
    }
    return true;
}
// fnv8：返回字节序列的 32 位 FNV-1a 摘要前 8 位十六进制，供日志脱敏引用输出内容。
std::string fnv8(const std::vector<OutputEntry>& entries) {
    uint32_t h = 0x811C9DC5u;
    for (const auto& e : entries) for (char c : e.bytes) {
        h ^= (unsigned char)c; h *= 16777619u;
    }
    char buf[16]; snprintf(buf, sizeof(buf), "%08x", h);
    return buf;
}
```
条件：见卡头前提；`stderr` 由调用方按需重定向到受控文件。
检测/噪声：日志为程序自产记录，不含输出全文与绝对地址；`config.default_missing` 与 `config.unknown_field` 只在对应分支出现。

### 4. 命令行解析与四层配置合并

本段按 D02 第 3 节实现「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」的合并与最终校验，包括日志级别枚举、相对路径安全约束、十六进制 `<ARGS>` 与文本参数长度检查。配置错误在进入 COFF 解析之前即以退出码 1 或 3 返回。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 4/15 段：命令行解析与四层配置合并
// parseArgs：解析本卡命令行开关，未知参数或缺值抛 CardError(1,"E_ARG")。
// 输入 argc/argv；输出带 has* 标志的 LabConfig，供 loadConfig 按优先级合并。
LabConfig parseArgs(int argc, char** argv) {
    LabConfig c;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto value = [&](const char* opt) -> std::string {
            // 缺值时立即退出 1，不把下一个开关误当作参数值
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string("missing value for ") + opt);
            return argv[++i];
        };
        if (a == "--help") c.help = true;
        else if (a == "--selftest") c.selftest = true;
        else if (a == "--lab-ack") c.labAck = true;
        else if (a == "--config") { c.configPath = value("--config"); c.explicitConfig = true; }
        else if (a == "--log-level") { c.logLevel = value("--log-level"); c.hasLogLevel = true; }
        else if (a == "--bof-file") { c.bofFile = value("--bof-file"); c.hasBofFile = true; }
        else if (a == "--args") { c.args = value("--args"); c.hasArgs = true; }
        else if (a == "--args-text") { c.argsText = value("--args-text"); c.hasArgsText = true; }
        else throw CardError(1, "E_ARG", "unknown option: " + a.substr(0, 64));
    }
    return c;
}
// loadConfig：按 D02 四层优先级合并配置并校验最终值；修改 c 与全局 g_logLevel。
// 显式配置路径缺失退出 1（E_ARG），读取被拒退出 4（E_PERM），JSON 非法退出 3（E_JSON）。
void loadConfig(LabConfig& c) {
    // 配置入口优先级：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT
    const char* envCfg = std::getenv("CSKF_CONFIG");
    bool explicitCfg = c.explicitConfig || (envCfg && *envCfg);
    std::string path = c.explicitConfig ? c.configPath : (envCfg && *envCfg ? envCfg : CSKF_CONFIG_DEFAULT);
    std::map<std::string, std::string> jf;
    // 把 "<短码>: <原因>" 拆成 CardError 的 shortCode 与 detail，避免按固定下标截取
    auto throwCfgErr = [](const std::string& err) -> void {
        size_t colon = err.find(':');
        std::string code = (colon == std::string::npos) ? "E_JSON" : err.substr(0, colon);
        std::string detail = (colon == std::string::npos) ? err : err.substr(colon + 1);
        throw CardError(3, code.c_str(), detail);
    };
    if (explicitCfg) {
        std::string raw = readFileBytes(path, kMaxCfgBytes, true);
        if (!isValidUtf8(raw)) throw CardError(3, "E_JSON", "config is not UTF-8 without BOM");
        std::string err;
        if (!parseConfigJson(raw, jf, err)) throwCfgErr(err);
    } else if (GetFileAttributesA(path.c_str()) != INVALID_FILE_ATTRIBUTES) {
        // 默认路径存在才读取；不存在时跳过文件层并记 WARN
        std::string raw = readFileBytes(path, kMaxCfgBytes, false);
        if (!isValidUtf8(raw)) throw CardError(3, "E_JSON", "config is not UTF-8 without BOM");
        std::string err;
        if (!parseConfigJson(raw, jf, err)) throwCfgErr(err);
    } else emitLog(0, "WARN", "config.default_missing", "default config not found; using env and macros");
    // 未知字段只记录字段名（不记录值），防止把配置内容写进日志
    for (const auto& kv : jf)
        if (kv.first != "log_level" && kv.first != "bof_file" && kv.first != "args")
            emitLog(0, "WARN", "config.unknown_field", "unknown config field ignored: " + kv.first.substr(0, 64));
    // 环境层仅非空值生效；命令行层优先级最高，最后覆盖合并结果
    const char* envLevel = std::getenv("CSKF_LOG_LEVEL");
    const char* envBof = std::getenv("CSKF_BOF_FILE");
    const char* envArgs = std::getenv("CSKF_ARGS");
    const char* jLevel = jf.count("log_level") ? jf["log_level"].c_str() : nullptr;
    const char* jBof = jf.count("bof_file") ? jf["bof_file"].c_str() : nullptr;
    const char* jArgs = jf.count("args") ? jf["args"].c_str() : nullptr;
    c.logLevel = c.hasLogLevel ? c.logLevel : (envLevel && *envLevel ? envLevel : (jLevel ? jLevel : CSKF_LOG_LEVEL_DEFAULT));
    c.bofFile = c.hasBofFile ? c.bofFile : (envBof && *envBof ? envBof : (jBof ? jBof : CSKF_BOF_FILE_DEFAULT));
    c.args = c.hasArgs ? c.args : (envArgs && *envArgs ? envArgs : (jArgs ? jArgs : CSKF_ARGS_DEFAULT));
    // 校验最终日志级别枚举
    if (c.logLevel == "DEBUG") g_logLevel = 0;
    else if (c.logLevel == "INFO") g_logLevel = 1;
    else if (c.logLevel == "WARN") g_logLevel = 2;
    else if (c.logLevel == "ERROR") g_logLevel = 3;
    else throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    // 校验 BOF 路径安全边界与可选参数长度/编码
    if (!isSafeRelPath(c.bofFile)) throw CardError(1, "E_ARG", "bof_file must be a safe relative path <=260 chars");
    if (c.hasArgsText) {
        if (c.argsText.size() > kMaxArgsBytes) throw CardError(1, "E_ARG", "args-text exceeds 64 KiB");
    } else {
        std::vector<uint8_t> tmp;
        if (!hexDecode(c.args, tmp)) throw CardError(1, "E_ARG", "args must be even-length hex <=64 KiB");
    }
}
```
条件：见卡头前提；`--selftest` 与 `--help` 同样走配置合并，用于核对四层注入逻辑。
检测/噪声：无独立行为，随主流程（配置合并）触发；`config.loaded` 只记日志级别、相对路径与参数字节数。

### 5. BeaconOutput 与 BeaconPrintf：本地输出缓冲

本段实现模拟层的输出汇聚：`BeaconPrintf` 用 `vsnprintf` 格式化后转交 `BeaconOutput`，后者按回调类型写控制台并把字节副本追加到进程内 `g_outLog`。临界区保证多线程 BOF 不破坏缓冲；超过 1 MiB 后只累加丢弃计数，不无限增长内存。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 5/15 段：BeaconOutput 与 BeaconPrintf 本地输出缓冲
// initOutput：初始化输出临界区并清空统计；在 --selftest 与正式运行前各调用一次。
// 无返回值；重复调用会先释放旧临界区，避免进程内二次初始化导致未定义行为。
void initOutput() {
    if (g_outCsReady) { DeleteCriticalSection(&g_outCs); g_outCsReady = false; }
    InitializeCriticalSection(&g_outCs); g_outCsReady = true;
    g_outLog.clear(); g_outTotal = 0; g_outDropped = 0;
}
// BeaconOutput：把 BOF 输出写到本地控制台并记录到输出缓冲；不做任何网络发送。
// 输入 type 为 CALLBACK_* 常量、data/len 为字节缓冲；len<=0 或 data 为空时直接返回。
extern "C" CSKF_API_EXPORT void BeaconOutput(int type, char* data, int len) {
    if (!data || len <= 0 || !g_outCsReady) return;
    EnterCriticalSection(&g_outCs);
    // 按回调类型分流到 stdout/stderr：仅本地打印与调试输出，不建立任何连接
    FILE* sink = (type == kCallbackError) ? stderr : stdout;
    fwrite(data, 1, (size_t)len, sink);
    if (type == kCallbackOutput || type == kCallbackOutputUtf8 || type == kCallbackError)
        fputc('\n', sink);  // 文本类型补换行，便于靶场控制台阅读
    fflush(sink);
    // 超限后仅累加丢弃计数，避免恶意或异常 BOF 输出把进程内存耗尽
    if (g_outTotal + (size_t)len <= kMaxOutputBytes)
        g_outLog.push_back({type, std::vector<char>(data, data + len)});
    else ++g_outDropped;
    g_outTotal += (size_t)len;
    LeaveCriticalSection(&g_outCs);
    emitLog(0, "DEBUG", "beacon.output", "local output recorded", nullptr, len);
}
// BeaconPrintf：按官方变参签名格式化文本并转交 BeaconOutput；fmt 为空时返回。
// 输入 type、fmt 与可变参数；单次格式化上限 8192 字节，截断部分自动丢弃。
extern "C" CSKF_API_EXPORT void BeaconPrintf(int type, const char* fmt, ...) {
    if (!fmt) return;
    char buf[kMaxPrintfBytes];
    va_list ap;
    va_start(ap, fmt);
    // vsnprintf 返回「若缓冲足够本应写入的长度」，按 C99/MSVC 2015+ 语义截断并保证 NUL
    int n = vsnprintf(buf, sizeof(buf), fmt, ap);
    va_end(ap);
    if (n <= 0) return;
    int written = (n < (int)sizeof(buf)) ? n : (int)sizeof(buf) - 1;
    BeaconOutput(type, buf, written);
}
```
条件：见卡头前提；`BeaconOutput` 依赖 `initOutput` 已调用，临界区未初始化时静默不记录。
检测/噪声：仅控制台/调试输出与 `DEBUG` 级 `beacon.output` 日志，无 socket、DNS 或 HTTP 行为；输出全文不进 JSONL。

### 6. BeaconDataParse / Int / Short / Extract：打包参数解析

本段实现 `datap` 的四个数据读取 API，口径与官方 `beacon.h` 一致：`BeaconDataInt`/`BeaconDataShort` 直接读 4/2 字节小端值，`BeaconDataExtract` 先读 4 字节长度前缀再返回数据指针。所有越界读取都返回 `0`/`nullptr` 且不推进游标，避免越界访问 COFF/参数缓冲。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 6/15 段：BeaconDataParse / Int / Short / Extract
// BeaconDataParse：初始化 datap 游标而不拷贝参数；size<0 按 0 处理，失败仅当 parser 为空。
extern "C" CSKF_API_EXPORT void BeaconDataParse(datap* parser, char* buffer, int size) {
    if (!parser) return;
    parser->original = buffer;  // 保留原始起点，便于 BOF 回溯整个参数块
    parser->buffer = buffer;    // 当前游标，后续四个 API 只推进它
    parser->length = 0;         // 已消费字节数
    parser->size = (size > 0) ? size : 0;
}
// readLe：从游标按小端读取 n 字节（n=2 或 4），越界返回 false 且不推进游标。
bool readLe(datap* parser, int n, uint32_t& val) {
    if (!parser || !parser->buffer || n < 2 || n > 4) return false;
    if (parser->length < 0 || parser->size < n || parser->length > parser->size - n) return false;
    const unsigned char* p = (const unsigned char*)parser->buffer;
    val = 0;
    // Beacon 打包参数统一小端序，逐字节拼装避免对未对齐地址做强制类型转换
    for (int i = 0; i < n; ++i) val |= (uint32_t)p[i] << (8 * i);
    parser->buffer += n;
    parser->length += n;
    return true;
}
// BeaconDataInt：读 4 字节小端有符号整数；越界返回 0。
extern "C" CSKF_API_EXPORT int BeaconDataInt(datap* parser) {
    uint32_t v = 0;
    return readLe(parser, 4, v) ? (int)v : 0;
}
// BeaconDataShort：读 2 字节小端有符号短整数；越界返回 0。
extern "C" CSKF_API_EXPORT short BeaconDataShort(datap* parser) {
    uint32_t v = 0;
    return readLe(parser, 2, v) ? (short)v : 0;
}
// BeaconDataExtract：读 4 字节长度前缀并返回随后 n 字节的指针；outsize 输出实际长度。
// 越界返回 nullptr 且 outsize=0；返回指针指向原参数缓冲，不另行分配内存。
extern "C" CSKF_API_EXPORT char* BeaconDataExtract(datap* parser, int* outsize) {
    if (outsize) *outsize = 0;
    uint32_t n = 0;
    if (!readLe(parser, 4, n)) return nullptr;  // 先读长度前缀（4 字节小端）
    // 用剩余容量比较，避免把 n 转成 int 后溢出为负数绕过边界检查
    if (n > (uint32_t)(parser->size - parser->length)) return nullptr;
    char* ret = parser->buffer;
    parser->buffer += n;
    parser->length += (int)n;
    if (outsize) *outsize = (int)n;
    return ret;
}
```
条件：见卡头前提；`<ARGS>` 或 `--args-text` 构造的字节须按上述 BEACON 打包格式排列。
检测/噪声：无独立行为，随 BOF 调用 `BeaconData*` 触发；纯进程内指针运算，不产生独立系统事件。

### 7. BeaconFormat* 与 BeaconIsAdmin：格式化缓冲与权限查询

本段实现五个 `BeaconFormat*` API 与 `BeaconIsAdmin`。`formatp` 布局与官方一致，`BeaconFormatPrintf` 受 `maxsz` 上限约束并用 `vsnprintf` 保留 NUL；`BeaconIsAdmin` 优先运行时调用 `shell32.dll!IsUserAnAdmin`，不可用时以 `CheckTokenMembership` 检查内置 Administrators 组。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 7/15 段：BeaconFormat* 与 BeaconIsAdmin
// BeaconFormatAlloc：为 formatp 分配 maxsz 字节并清零；maxsz<=0 或分配失败时字段全 0。
extern "C" CSKF_API_EXPORT void BeaconFormatAlloc(formatp* buf, int maxsz) {
    if (!buf) return;
    buf->buffer = nullptr; buf->length = 0; buf->size = 0; buf->maxsz = 0;
    if (maxsz <= 0) return;
    buf->buffer = (char*)calloc((size_t)maxsz, 1);
    if (buf->buffer) buf->maxsz = maxsz;  // 仅分配成功才登记容量
}
// formatAppendRaw：把 len 字节追加到 formatp 并受 maxsz 限制，返回实际写入长度。
int formatAppendRaw(formatp* buf, const char* data, int len) {
    if (!buf || !buf->buffer || !data || len <= 0 || buf->size < 0 || buf->maxsz <= 0) return 0;
    int room = buf->maxsz - buf->size;
    if (room <= 0) return 0;
    int n = (len < room) ? len : room;  // 超出容量时截断而非溢出
    memcpy(buf->buffer + buf->size, data, (size_t)n);
    buf->size += n; buf->length = buf->size;
    return n;
}
// BeaconFormatAppend：追加原始字节；长度按 4 字节长度前缀写入时由调用方自行组装。
extern "C" CSKF_API_EXPORT void BeaconFormatAppend(formatp* buf, char* data, int len) {
    (void)formatAppendRaw(buf, data, len);
}
// BeaconFormatPrintf：在剩余空间内格式化追加文本；vsnprintf 截断时保留 NUL。
extern "C" CSKF_API_EXPORT void BeaconFormatPrintf(formatp* buf, char* fmt, ...) {
    if (!buf || !buf->buffer || !fmt || buf->maxsz <= 0) return;
    int room = buf->maxsz - buf->size;
    if (room <= 0) return;
    va_list ap; va_start(ap, fmt);
    int n = vsnprintf(buf->buffer + buf->size, (size_t)room, fmt, ap);
    va_end(ap);
    if (n > 0) {
        int written = (n < room) ? n : room - 1;  // 返回值为所需长度，截断时只计 room-1
        buf->size += written; buf->length = buf->size;
    }
}
// BeaconFormatToString：返回累积缓冲并输出长度；若尚有余量则补 NUL 便于当 C 字符串读。
extern "C" CSKF_API_EXPORT char* BeaconFormatToString(formatp* buf, int* size) {
    if (size) *size = 0;
    if (!buf || !buf->buffer) return nullptr;
    if (buf->size < buf->maxsz) buf->buffer[buf->size] = '\0';
    if (size) *size = buf->size;
    return buf->buffer;
}
// BeaconFormatFree：释放 formatp 缓冲并把字段归零，防止释放后误用。
extern "C" CSKF_API_EXPORT void BeaconFormatFree(formatp* buf) {
    if (!buf) return;
    free(buf->buffer);
    buf->buffer = nullptr; buf->length = 0; buf->size = 0; buf->maxsz = 0;
}
// checkAdminByToken：IsUserAnAdmin 不可用时用内置 Administrators 别名 SID 做成员检查。
// 返回 BOOL；令牌打开或 SID 初始化失败返回 FALSE，属保守降级而非错误。
BOOL checkAdminByToken() {
    HANDLE tok = nullptr;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &tok)) return FALSE;
    SID_IDENTIFIER_AUTHORITY nt = SECURITY_NT_AUTHORITY;
    PSID sid = nullptr;
    BOOL member = FALSE;
    // CheckTokenMembership 同时覆盖 UAC 过滤令牌，避免仅凭 TokenElevation 误判
    if (AllocateAndInitializeSid(&nt, 2, SECURITY_BUILTIN_DOMAIN_RID, DOMAIN_ALIAS_RID_ADMINS,
                                 0, 0, 0, 0, 0, 0, &sid)) {
        CheckTokenMembership(nullptr, sid, &member);
        FreeSid(sid);
    }
    CloseHandle(tok);
    return member;
}
// BeaconIsAdmin：优先调 shell32.dll!IsUserAnAdmin，缺失或解析失败时回退令牌检查。
extern "C" CSKF_API_EXPORT BOOL BeaconIsAdmin() {
    HMODULE h = LoadLibraryW(L"shell32.dll");
    if (h) {
        // 运行时按名解析，避免把 IsUserAnAdmin 固定写入链接期导入表
        using PFN = BOOL (WINAPI*)();
        PFN p = (PFN)GetProcAddress(h, "IsUserAnAdmin");
        if (p) { BOOL r = p(); FreeLibrary(h); return r; }
        FreeLibrary(h);
    }
    return checkAdminByToken();
}
```
条件：见卡头前提；`BeaconIsAdmin` 的 `shell32.dll` 按需加载属本地模块加载，不联网。
检测/噪声：若 BOF 调用 `BeaconIsAdmin`，首次可能出现 Sysmon 7 的 `shell32.dll` 映像加载（若进程先前未加载）；其余 API 仅堆分配与内存拷贝，无独立系统事件。

### 8. COFF 紧凑结构、读文件与头/节边界校验

本段按 1 字节对齐定义 10/18/40 字节的 COFF 重定位、符号与节记录，读取 `<BOF_FILE>` 并校验 `Machine=AMD64`、`SizeOfOptionalHeader=0`、节表/符号表/字符串表及重定位表边界。所有偏移采用「`off + count * size <= n`」的无溢出写法，与 R-C2X-41 的 COFF 口径一致。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 8/15 段：COFF 紧凑结构、读文件与头/节边界校验
#pragma pack(push, 1)
// CoffReloc：COFF 重定位记录固定 10 字节（SDK 默认对齐会补齐，故自定义紧凑结构）。
struct CoffReloc { uint32_t VirtualAddress; uint32_t SymbolTableIndex; uint16_t Type; };
// CoffSym：COFF 符号主记录固定 18 字节；长名时前 4 字节为 0、后 4 字节是字符串表偏移。
struct CoffSym {
    union { char Short[8]; struct { uint32_t Zeroes; uint32_t Offset; } Long; } Name;
    uint32_t Value;
    int16_t SectionNumber;
    uint16_t Type;
    uint8_t StorageClass;
    uint8_t NumberOfAuxSymbols;
};
// CoffSection：COFF 节表项固定 40 字节；对象中 VirtualAddress 通常为 0，不可当内存 RVA。
struct CoffSection {
    char Name[8];
    uint32_t VirtualSize, VirtualAddress, SizeOfRawData, PointerToRawData;
    uint32_t PointerToRelocations, PointerToLinenumbers;
    uint16_t NumberOfRelocations, NumberOfLinenumbers;
    uint32_t Characteristics;
};
#pragma pack(pop)
static_assert(sizeof(CoffReloc) == 10, "COFF relocation must be 10 bytes");
static_assert(sizeof(CoffSym) == 18, "COFF symbol must be 18 bytes");
static_assert(sizeof(CoffSection) == 40, "COFF section must be 40 bytes");

// CoffImage：保存 COFF 原始字节与各表视图；secOff/secSpan 由 allocAndCopySections 填充。
struct CoffImage {
    std::vector<uint8_t> file;
    IMAGE_FILE_HEADER fh{};
    std::vector<CoffSection> sections;
    size_t symOff = 0, symCount = 0, strOff = 0, strSize = 0;
    std::vector<size_t> secOff, secSpan;
};
// alignUp4k：按 4096 字节向上对齐，保证每节独占整页、后续 VirtualProtect 不共享页。
size_t alignUp4k(size_t v) { return (v + 0xFFF) & ~((size_t)0xFFF); }
// readCoff：读取并校验 COFF 文件头、节表、符号表、字符串表与各节原始数据/重定位边界。
// 输入 path 为已通过 isSafeRelPath 的相对路径；失败按阶段抛 CardError(1/3/4)。
void readCoff(const std::string& path, CoffImage& img) {
    std::string raw = readFileBytes(path, kMaxBofBytes, true);
    img.file.assign(raw.begin(), raw.end());
    const size_t n = img.file.size();
    if (n < sizeof(IMAGE_FILE_HEADER)) throw CardError(3, "E_VERIFY", "COFF file too small");
    memcpy(&img.fh, img.file.data(), sizeof(IMAGE_FILE_HEADER));
    // AMD64 且 SizeOfOptionalHeader==0 是 COFF 对象区别于 PE 映像的硬条件
    if (img.fh.Machine != IMAGE_FILE_MACHINE_AMD64 || img.fh.SizeOfOptionalHeader != 0)
        throw CardError(3, "E_VERIFY", "AMD64 COFF object required (SizeOfOptionalHeader=0)");
    if (img.fh.NumberOfSections == 0 || img.fh.NumberOfSections > kMaxSections)
        throw CardError(3, "E_VERIFY", "invalid NumberOfSections");
    if (img.fh.PointerToSymbolTable == 0 || img.fh.NumberOfSymbols == 0 || img.fh.NumberOfSymbols > kMaxSymbols)
        throw CardError(3, "E_VERIFY", "symbol table missing or too large");
    // 节表起点固定为 20 + SizeOfOptionalHeader，每项 40 字节
    size_t secTableOff = sizeof(IMAGE_FILE_HEADER) + img.fh.SizeOfOptionalHeader;
    size_t secTableBytes = (size_t)img.fh.NumberOfSections * sizeof(CoffSection);
    if (secTableOff + secTableBytes > n) throw CardError(3, "E_VERIFY", "section table out of bounds");
    img.sections.resize(img.fh.NumberOfSections);
    memcpy(img.sections.data(), img.file.data() + secTableOff, secTableBytes);
    // 符号表 18 字节/记录；字符串表紧跟其后且前 4 字节为含自身长度的总长
    img.symOff = img.fh.PointerToSymbolTable; img.symCount = img.fh.NumberOfSymbols;
    if (img.symOff > n || img.symCount > (n - img.symOff) / sizeof(CoffSym))
        throw CardError(3, "E_VERIFY", "symbol table out of bounds");
    img.strOff = img.symOff + img.symCount * sizeof(CoffSym);
    if (img.strOff + 4 > n) throw CardError(3, "E_VERIFY", "string table header out of bounds");
    uint32_t strLen = 0; memcpy(&strLen, img.file.data() + img.strOff, 4);
    if (strLen < 4 || img.strOff + strLen > n) throw CardError(3, "E_VERIFY", "string table size out of bounds");
    img.strSize = strLen;
    size_t total = 0;
    for (const auto& s : img.sections) {
        // 原始数据与重定位表均须落在文件内；用减法形式避免整数加法溢出
        if (s.SizeOfRawData > 0 && (s.PointerToRawData > n || s.SizeOfRawData > n - s.PointerToRawData))
            throw CardError(3, "E_VERIFY", "section raw data out of bounds");
        if (s.NumberOfRelocations > kMaxRelocsPerSection) throw CardError(3, "E_VERIFY", "too many relocations");
        size_t relBytes = (size_t)s.NumberOfRelocations * sizeof(CoffReloc);
        if (relBytes > 0 && (s.PointerToRelocations > n || relBytes > n - s.PointerToRelocations))
            throw CardError(3, "E_VERIFY", "relocation table out of bounds");
        // 虚拟跨度取 max(VirtualSize, SizeOfRawData)：前者覆盖 BSS，后者覆盖已初始化数据
        size_t span = alignUp4k(std::max((size_t)s.VirtualSize, (size_t)s.SizeOfRawData));
        if (span > kMaxTotalBytes - total) throw CardError(3, "E_VERIFY", "total section span exceeds 64 MiB");
        total += span;
    }
    emitLog(0, "INFO", "coff.verified", "COFF AMD64 verified", nullptr, (long long)n);
}
```
条件：见卡头前提；`--selftest` 不调用本段，`--lab-ack` 后的正式路径才读取 `<BOF_FILE>`。
检测/噪声：Sysmon 11/3 可见对本地 `.obj` 文件的读取；文件大小与路径进入 `coff.verified` 日志的 `bytes` 字段（不含内容）。

### 9. 符号表与重定位表只读校验

本段解析短名/长名、按 `1 + NumberOfAuxSymbols` 步进主记录，并校验节号范围与每个重定位点的类型、符号下标及落点宽度。它只做只读验证，为后续外部符号解析和重定位计算提前拦截损坏或恶意 COFF 输入。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 9/15 段：符号表与重定位表只读校验
// symbolAt：按索引取 18 字节符号主记录的只读引用；调用前须确认 idx < symCount。
const CoffSym& symbolAt(const CoffImage& img, size_t idx) {
    return *(const CoffSym*)(img.file.data() + img.symOff + idx * sizeof(CoffSym));
}
// symbolName：解析 18 字节符号记录的名字（短名内联或字符串表长名）；失败返回 false。
bool symbolName(const CoffImage& img, size_t idx, std::string& name) {
    if (idx >= img.symCount) return false;
    const CoffSym& sym = symbolAt(img, idx);
    if (sym.Name.Long.Zeroes == 0) {
        // 长名：Offset 为字符串表偏移，须 >=4 且在 strSize 内遇到 NUL
        uint32_t off = sym.Name.Long.Offset;
        if (off < 4 || off >= img.strSize) return false;
        const char* base = (const char*)(img.file.data() + img.strOff);
        size_t end = off;
        while (end < img.strSize && base[end] != '\0') ++end;
        if (end >= img.strSize) return false;
        name.assign(base + off, end - off);
    } else {
        // 短名：8 字节内联且未必有 NUL，复制到 9 字节缓冲补 '\0'
        char tmp[9]; memcpy(tmp, sym.Name.Short, 8); tmp[8] = '\0';
        name = tmp;
    }
    return !name.empty();
}
// validRelocType：只放行本运行器能正确计算的 AMD64 重定位类型，其余显式拒绝。
bool validRelocType(uint16_t t) {
    return t == IMAGE_REL_AMD64_ABSOLUTE || (t >= IMAGE_REL_AMD64_ADDR64 && t <= IMAGE_REL_AMD64_REL32_5);
}
// validateCoffTables：遍历主记录（跳过辅助符号）与每节重定位，校验名字、节号与重定位落点。
void validateCoffTables(const CoffImage& img) {
    for (size_t i = 0; i < img.symCount;) {
        const CoffSym& s = symbolAt(img, i);
        std::string nm;
        if (!symbolName(img, i, nm)) throw CardError(3, "E_VERIFY", "invalid symbol name");
        // SectionNumber：>0 为 1..NumberOfSections，0 未定义，-1 绝对，-2 调试
        int16_t sn = s.SectionNumber;
        if (sn > (int16_t)img.sections.size() || sn < IMAGE_SYM_DEBUG)
            throw CardError(3, "E_VERIFY", "symbol section number out of range");
        i += 1 + s.NumberOfAuxSymbols;  // 辅助符号不能按主记录解析
    }
    for (size_t si = 0; si < img.sections.size(); ++si) {
        const CoffSection& sec = img.sections[si];
        size_t span = alignUp4k(std::max((size_t)sec.VirtualSize, (size_t)sec.SizeOfRawData));
        for (size_t r = 0; r < sec.NumberOfRelocations; ++r) {
            const CoffReloc& rel = *(const CoffReloc*)(img.file.data() + sec.PointerToRelocations + r * sizeof(CoffReloc));
            if (!validRelocType(rel.Type)) throw CardError(3, "E_VERIFY", "unsupported AMD64 relocation type");
            if (rel.SymbolTableIndex >= img.symCount) throw CardError(3, "E_VERIFY", "relocation symbol index out of range");
            // ADDR64 占 8 字节，ABSOLUTE 为空操作，其余支持类型占 4 字节
            size_t width = (rel.Type == IMAGE_REL_AMD64_ADDR64) ? 8 : ((rel.Type == IMAGE_REL_AMD64_ABSOLUTE) ? 0 : 4);
            if (width && (rel.VirtualAddress > span || width > span - rel.VirtualAddress))
                throw CardError(3, "E_VERIFY", "relocation site out of section span");
        }
    }
}
```
条件：见卡头前提；符号表须包含 `go` 入口与至少一条可解析的未定义符号（最小 BOF 通常引用 `BeaconPrintf`）。
检测/噪声：无独立行为，随主流程（COFF 校验）触发；纯文件内解析，不产生独立系统事件。

### 10. 节内存分配、复制与 ExecGuard

本段按 4096 字节对齐计算各节偏移，一次 `VirtualAlloc(MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)` 得到连续 `MEM_PRIVATE` 区域，逐节复制原始数据并清零 BSS 与页尾。`ExecGuard` 在异常与正常返回路径中统一清零并释放该区域，避免遗留私有可执行页。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 10/15 段：节内存分配、复制与 ExecGuard
// CoffRegion：保存 VirtualAlloc 连续区域及各节偏移/跨度，供重定位与入口调用定位。
struct CoffRegion { uint8_t* base = nullptr; size_t total = 0; std::vector<size_t> secOff, secSpan; };
// ExecGuard：析构时清零并释放 COFF 区域；异常与正常路径都不留私有可执行页。
struct ExecGuard {
    CoffRegion* r;
    explicit ExecGuard(CoffRegion& region) : r(&region) {}
    ~ExecGuard() {
        // 仅释放本运行器分配的连续区域，base 为空时为空操作
        if (r && r->base) {
            SecureZeroMemory(r->base, r->total);
            VirtualFree(r->base, 0, MEM_RELEASE);
            r->base = nullptr; r->total = 0;
        }
    }
};
// allocAndCopySections：按页对齐连续分配私有内存，复制各节原始字节并清零 BSS 与对齐尾部。
// 输入已通过 readCoff 的 CoffImage；输出 CoffRegion；VirtualAlloc 失败按错误码抛 CardError(2/4)。
void allocAndCopySections(CoffImage& img, CoffRegion& region) {
    region.secOff.resize(img.sections.size());
    region.secSpan.resize(img.sections.size());
    size_t total = 0;
    // 先算好每节偏移与跨度再一次分配，保证跨节引用与 ADDR32NB 有确定原点
    for (size_t i = 0; i < img.sections.size(); ++i) {
        const CoffSection& s = img.sections[i];
        size_t span = alignUp4k(std::max((size_t)s.VirtualSize, (size_t)s.SizeOfRawData));
        region.secOff[i] = total; region.secSpan[i] = span; total += span;
    }
    region.total = total;
    region.base = (uint8_t*)VirtualAlloc(nullptr, total, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!region.base) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS) throw CardError(4, "E_PERM", "VirtualAlloc denied");
        throw CardError(2, "E_INTERNAL", "VirtualAlloc failed");
    }
    for (size_t i = 0; i < img.sections.size(); ++i) {
        const CoffSection& s = img.sections[i];
        uint8_t* dst = region.base + region.secOff[i];
        // 复制已初始化字节；SizeOfRawData 为 0 时仅清零 BSS 与页尾
        if (s.SizeOfRawData > 0) memcpy(dst, img.file.data() + s.PointerToRawData, s.SizeOfRawData);
        if (region.secSpan[i] > s.SizeOfRawData)
            memset(dst + s.SizeOfRawData, 0, region.secSpan[i] - s.SizeOfRawData);
        emitLog(0, "DEBUG", "section.copied", "section copied into private region", nullptr, (long long)region.secSpan[i]);
    }
    // 刷指令缓存，使随后写入的字节与后续执行路径一致
    FlushInstructionCache(GetCurrentProcess(), region.base, total);
}
```
条件：见卡头前提；`VirtualAlloc` 在当前进程分配 `MEM_PRIVATE` 页，ACG/HVCI 环境下可能按 `E_PERM` 失败。
检测/噪声：ETW-TI `NtAllocateVirtualMemory` 可见私有 `PAGE_READWRITE` 分配；私有页随后在保护切换段转为 RX；Sysmon 7 不产生 COFF 模块加载事件。

### 11. 本模块导出表解析与外部符号绑定

本段把 COFF 符号表中的 `Beacon*` 与 `__imp_*` 绑定到本模块导出表（`GetProcAddress(GetModuleHandle(nullptr), ...)`），其余未定义外部符号按「库名$函数名@参数字节数」或普通系统 API 形式在白名单 DLL 内解析。白名单显式排除联网库，确保运行器不具备外联能力；`ModuleJournal` 在作用域结束时逆序释放按需加载的 DLL。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 11/15 段：本模块导出表解析与外部符号绑定
// kBeaconExports：清单要求的 12 个最小导出名，顺序固定便于 dumpbin /exports 核对。
const char* const kBeaconExports[] = {
    "BeaconDataParse", "BeaconDataExtract", "BeaconDataInt", "BeaconDataShort",
    "BeaconPrintf", "BeaconOutput", "BeaconFormatAlloc", "BeaconFormatAppend",
    "BeaconFormatPrintf", "BeaconFormatToString", "BeaconFormatFree", "BeaconIsAdmin"
};
// asciiLower：把 ASCII 大写字母折叠为小写，用于 DLL 名白名单比较。
std::string asciiLower(std::string s) {
    for (char& c : s) if (c >= 'A' && c <= 'Z') c = (char)(c - 'A' + 'a');
    return s;
}
// ModuleJournal：记录按需 LoadLibraryW 的系统 DLL，析构时逆序 FreeLibrary。
struct ModuleJournal {
    std::vector<HMODULE> mods;
    ~ModuleJournal() { for (auto it = mods.rbegin(); it != mods.rend(); ++it) FreeLibrary(*it); }
};
// loadAllowedDll：仅放行系统 DLL 白名单并拒绝联网库、路径分隔符与 .. 段。
HMODULE loadAllowedDll(const std::string& dllName, ModuleJournal& journal) {
    std::string low = asciiLower(dllName);
    if (low.find('/') != std::string::npos || low.find('\\') != std::string::npos || low.find("..") != std::string::npos)
        throw CardError(3, "E_VERIFY", "DLL path not allowed");
    if (low.size() < 4 || low.compare(low.size() - 4, 4, ".dll") != 0) low += ".dll";
    // 联网库显式拒绝：即使 BOF 导入它们也无法在本模拟层执行
    static const char* const kBlocked[] = {"ws2_32.dll", "wininet.dll", "winhttp.dll", "mswsock.dll", "dnsapi.dll"};
    for (const char* b : kBlocked) if (low == b) throw CardError(3, "E_VERIFY", "network library import rejected: " + low);
    static const char* const kAllowed[] = {"kernel32.dll", "user32.dll", "advapi32.dll", "ntdll.dll", "shell32.dll"};
    bool ok = false;
    for (const char* a : kAllowed) if (low == a) ok = true;
    if (!ok) throw CardError(3, "E_VERIFY", "import DLL not in lab whitelist: " + low.substr(0, 64));
    HMODULE h = GetModuleHandleA(low.c_str());
    if (!h) {
        // 仅当目标系统库尚未加载时才 LoadLibraryW，并登记供清理
        std::wstring wide(low.begin(), low.end());
        h = LoadLibraryW(wide.c_str());
        if (!h) {
            if (GetLastError() == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "LoadLibrary denied");
            throw CardError(2, "E_INTERNAL", "LoadLibrary failed");
        }
        journal.mods.push_back(h);
    }
    return h;
}
// bindBeaconExports：对本模块调用 GetProcAddress 取得全部 12 个模拟层导出地址。
void bindBeaconExports(std::map<std::string, FARPROC>& ex) {
    HMODULE self = GetModuleHandle(nullptr);
    if (!self) throw CardError(2, "E_INTERNAL", "GetModuleHandle(nullptr) failed");
    for (const char* name : kBeaconExports) {
        FARPROC p = GetProcAddress(self, name);
        if (!p) throw CardError(3, "E_VERIFY", std::string("Beacon export missing: ") + name);
        ex[name] = p;  // 名称到函数指针的映射即 BOF 符号绑定的依据
    }
    emitLog(0, "INFO", "exports.bound", "12 Beacon exports resolved from current module");
}
// resolveByLibFunc：解析 "KERNEL32$Sleep@4" 形式的外部符号，拆分库名与函数名后取址。
uintptr_t resolveByLibFunc(const std::string& nm, ModuleJournal& journal) {
    size_t dollar = nm.find('$');
    if (dollar == std::string::npos) return 0;
    std::string lib = nm.substr(0, dollar);
    std::string func = nm.substr(dollar + 1);
    size_t at = func.find('@');
    if (at != std::string::npos) func = func.substr(0, at);  // @N 为 x86/stdcall 参数字节数，x64 忽略
    if (lib.empty() || func.empty()) return 0;
    HMODULE h = loadAllowedDll(lib, journal);
    FARPROC p = GetProcAddress(h, func.c_str());
    if (!p) throw CardError(3, "E_VERIFY", "external API not found: " + func.substr(0, 64));
    return (uintptr_t)p;
}
// resolveExternals：填充每个符号下标对应的目标地址，覆盖已定义符号、绝对符号与外部符号。
// 输入已分配的 CoffRegion 与本模块导出表；未定义符号无法解析时抛 CardError(3,"E_VERIFY")。
void resolveExternals(const CoffImage& img, CoffRegion& region, const std::map<std::string, FARPROC>& ex,
                      std::vector<uintptr_t>& resolved, ModuleJournal& journal) {
    resolved.assign(img.symCount, 0);
    size_t beaconBound = 0, systemBound = 0;
    for (size_t i = 0; i < img.symCount;) {
        const CoffSym& s = symbolAt(img, i);
        uint8_t aux = s.NumberOfAuxSymbols;
        int16_t sn = s.SectionNumber;
        if (sn > 0) {
            // 已定义符号：本节基址 + Value；Value 不得越出节跨度
            size_t si = (size_t)(sn - 1);
            if (s.Value > region.secSpan[si]) throw CardError(3, "E_VERIFY", "defined symbol value out of section");
            resolved[i] = (uintptr_t)(region.base + region.secOff[si] + s.Value);
        } else if (sn == IMAGE_SYM_ABSOLUTE) {
            resolved[i] = (uintptr_t)s.Value;  // 绝对符号直接使用 Value
        } else if (sn == 0 && s.Value == 0) {
            std::string nm;
            if (!symbolName(img, i, nm)) throw CardError(3, "E_VERIFY", "undefined symbol has invalid name");
            auto it = ex.find(nm);
            if (it != ex.end()) { resolved[i] = (uintptr_t)it->second; ++beaconBound; }
            else {
                // MinGW/MSVC 经 dllimport 引用时会带 __imp_ 前缀，剥掉后再与本模块导出表比对
                std::string base = (nm.rfind("__imp_", 0) == 0) ? nm.substr(6) : nm;
                it = ex.find(base);
                if (it != ex.end()) { resolved[i] = (uintptr_t)it->second; ++beaconBound; }
                else {
                    uintptr_t addr = resolveByLibFunc(base, journal);
                    // 无库名前缀的普通系统 API（如 Sleep）默认从 kernel32.dll 白名单解析
                    if (!addr && base.find('$') == std::string::npos) {
                        HMODULE k32 = loadAllowedDll("kernel32.dll", journal);
                        FARPROC p = GetProcAddress(k32, base.c_str());
                        if (p) addr = (uintptr_t)p;
                    }
                    if (!addr) throw CardError(3, "E_VERIFY", "unresolved external symbol: " + nm.substr(0, 64));
                    resolved[i] = addr; ++systemBound;
                }
            }
        }
        i += 1 + aux;  // 跳过辅助符号记录
    }
    emitLog(0, "INFO", "api.export", "symbols bound", nullptr, (long long)(beaconBound + systemBound));
}
```
条件：见卡头前提；`/LD` 或 EXE 构建须成功导出 12 个名称，且 BOF 外部符号限于模拟层导出与系统白名单。
检测/噪声：本模块导出表可被 `dumpbin /exports` 或内存扫描直接读出 `BeaconDataParse`/`BeaconOutput` 等名称；白名单外 DLL 或联网库导入会触发 `E_VERIFY` 提前退出。

### 12. AMD64 重定位处理

本段按 `IMAGE_REL_AMD64_*` 类型把符号表中的已解析地址写回重定位点，重点覆盖清单要求的 `REL32` 与 `ADDR64`，同时支持 `ADDR32`/`ADDR32NB`/`REL32_1`–`REL32_5`。`REL32` 检有符号 32 位范围，`ADDR32*` 检 32 位截断；开放式算术避免未定义行为。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 12/15 段：AMD64 重定位处理
// applyRelocations：按节遍历 10 字节重定位记录，将 resolved[] 中的目标地址写入重定位点。
// 输入已分配并复制的 CoffRegion 与已解析的 resolved[]；越界或截断抛 CardError(3,"E_VERIFY")。
void applyRelocations(const CoffImage& img, CoffRegion& region, const std::vector<uintptr_t>& resolved) {
    for (size_t si = 0; si < img.sections.size(); ++si) {
        const CoffSection& sec = img.sections[si];
        uint8_t* secBase = region.base + region.secOff[si];
        for (size_t r = 0; r < sec.NumberOfRelocations; ++r) {
            // 按 1 字节紧凑结构读取，避免 SDK 对齐填充导致 Type 字段偏移错误
            const CoffReloc& rel = *(const CoffReloc*)(img.file.data() + sec.PointerToRelocations + r * sizeof(CoffReloc));
            if (rel.Type == IMAGE_REL_AMD64_ABSOLUTE) continue;  // 空操作
            uint8_t* site = secBase + rel.VirtualAddress;
            uintptr_t target = resolved[rel.SymbolTableIndex];
            // addend 为重定位点原有值（链接器约定通常为 0），先读后写
            if (rel.Type == IMAGE_REL_AMD64_ADDR64) {
                uint64_t addend = 0; memcpy(&addend, site, 8);
                uint64_t val = (uint64_t)target + addend;
                memcpy(site, &val, 8);
            } else if (rel.Type == IMAGE_REL_AMD64_REL32 ||
                       (rel.Type >= IMAGE_REL_AMD64_REL32_1 && rel.Type <= IMAGE_REL_AMD64_REL32_5)) {
                int32_t addend = 0; memcpy(&addend, site, 4);
                // REL32_n 相对 RIP 再跳过 n 字节，用于跳过紧随其后的指令
                uint32_t skip = (rel.Type == IMAGE_REL_AMD64_REL32) ? 4u : (4u + (uint32_t)(rel.Type - IMAGE_REL_AMD64_REL32));
                int64_t delta = (int64_t)target - (int64_t)((uintptr_t)site + skip) + (int64_t)addend;
                if (delta < -2147483648LL || delta > 2147483647LL)
                    throw CardError(3, "E_VERIFY", "REL32 out of signed 32-bit range");
                int32_t val = (int32_t)delta;
                memcpy(site, &val, 4);
            } else if (rel.Type == IMAGE_REL_AMD64_ADDR32 || rel.Type == IMAGE_REL_AMD64_ADDR32NB) {
                uint32_t addend = 0; memcpy(&addend, site, 4);
                // ADDR32NB 以连续区域基址作原点，因为 COFF 对象没有映像基址
                uint64_t origin = (rel.Type == IMAGE_REL_AMD64_ADDR32NB) ? (uint64_t)(uintptr_t)region.base : 0;
                uint64_t val = (uint64_t)target - origin + addend;
                if (val > 0xFFFFFFFFull) throw CardError(3, "E_VERIFY", "ADDR32 truncated");
                uint32_t v32 = (uint32_t)val;
                memcpy(site, &v32, 4);
            }
        }
    }
    emitLog(0, "INFO", "reloc.done", "AMD64 relocations applied");
}
```
条件：见卡头前提；`resolveExternals` 必须先于本段完成，确保未定义符号也有确定目标。
检测/噪声：无独立系统事件；重定位全部在 `MEM_PRIVATE` 私有页内完成，不产生 Sysmon 7 模块加载。

### 13. 导入描述符、打包参数、节保护与 go 调用

本段完成 COFF 加载的最后四件事：扫描数据节中的 `IMAGE_IMPORT_DESCRIPTOR` 并按白名单填 IAT；按 `<ARGS>` 十六进制或 `--args-text` 构造 Beacon 打包参数；按节特征切换 `VirtualProtect`；定位已定义符号 `go` 并在独立 `__try/__except` 中调用 `void go(char*, int)`，把 BOF 结构化异常转为退出码 2。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 13/15 段：导入描述符、打包参数、节保护与 go 调用
// resolveImportDescriptors：按 COFF 节内偏移解析 IMAGE_IMPORT_DESCRIPTOR（20 字节，全零终止）。
// 依赖 applyRelocations 已完成（Name/FirstThunk 字段可能带 ADDR32NB 重定位）。
void resolveImportDescriptors(const CoffImage& img, CoffRegion& region, ModuleJournal& journal) {
    for (size_t si = 0; si < img.sections.size(); ++si) {
        uint8_t* sec = region.base + region.secOff[si];
        size_t span = region.secSpan[si];
        for (size_t off = 0; off + 20 <= span; off += 4) {
            const IMAGE_IMPORT_DESCRIPTOR* d = (const IMAGE_IMPORT_DESCRIPTOR*)(sec + off);
            if (d->Name == 0 && d->FirstThunk == 0) break;  // 全零描述符是终止项
            if (d->Name >= span || d->FirstThunk >= span) continue;
            // 读取 ASCII DLL 名（≤128 字节），非 .dll 文本视为普通数据跳过，避免误报
            const char* np = (const char*)(sec + d->Name);
            std::string dll;
            for (size_t k = 0; k < 128 && d->Name + k < span && np[k] != '\0'; ++k) dll.push_back(np[k]);
            if (asciiLower(dll).size() < 5 || asciiLower(dll).compare(asciiLower(dll).size() - 4, 4, ".dll") != 0) continue;
            HMODULE h = loadAllowedDll(dll, journal);
            uint32_t lookup = d->OriginalFirstThunk ? d->OriginalFirstThunk : d->FirstThunk;
            // 逐个 thunk 解析按序号或按名称导入，并写入 FirstThunk 对应 IAT 槽
            for (uint32_t k = 0; k < 4096; ++k) {
                size_t lo = (size_t)lookup + (size_t)k * 8, fo = (size_t)d->FirstThunk + (size_t)k * 8;
                if (lo + 8 > span || fo + 8 > span) throw CardError(3, "E_VERIFY", "import thunk out of section");
                uint64_t entry = 0; memcpy(&entry, sec + lo, 8);
                if (entry == 0) break;  // 空 thunk 终止
                FARPROC p = nullptr;
                if (IMAGE_SNAP_BY_ORDINAL64(entry))
                    p = GetProcAddress(h, MAKEINTRESOURCEA((WORD)IMAGE_ORDINAL64(entry)));
                else {
                    // IMAGE_IMPORT_BY_NAME：2 字节 Hint + NUL 结尾 ANSI 函数名
                    size_t no = (size_t)entry;
                    if (no + 3 > span) throw CardError(3, "E_VERIFY", "import name out of section");
                    p = GetProcAddress(h, (const char*)(sec + no + 2));
                }
                if (!p) throw CardError(3, "E_VERIFY", "import function not found");
                memcpy(sec + fo, &p, 8);
            }
        }
    }
    emitLog(0, "INFO", "import.done", "COFF import descriptors resolved");
}
// buildPackedArgs：输出 Beacon 打包参数字节；--args-text 时用 BeaconFormat* 现场拼「4 字节长度 + 文本」。
void buildPackedArgs(const LabConfig& c, std::vector<char>& out) {
    if (c.hasArgsText) {
        formatp fmt{};
        BeaconFormatAlloc(&fmt, (int)(c.argsText.size() + 8));
        if (!fmt.buffer) throw CardError(2, "E_INTERNAL", "BeaconFormatAlloc failed");
        uint32_t n = (uint32_t)c.argsText.size();
        // 先写 4 字节小端长度前缀，使 BeaconDataExtract 能直接解析这段文本
        formatAppendRaw(&fmt, (const char*)&n, 4);
        formatAppendRaw(&fmt, c.argsText.data(), (int)c.argsText.size());
        int sz = 0;
        char* buf = BeaconFormatToString(&fmt, &sz);
        if (!buf) { BeaconFormatFree(&fmt); throw CardError(2, "E_INTERNAL", "BeaconFormatToString failed"); }
        out.assign(buf, buf + sz);
        BeaconFormatFree(&fmt);
    } else {
        std::vector<uint8_t> tmp;
        if (!hexDecode(c.args, tmp)) throw CardError(1, "E_ARG", "invalid args hex");
        out.assign(tmp.begin(), tmp.end());
    }
}
// protectSections：按节特征切换保护（代码 RX、可写数据 RW、只读数据 RO）并刷指令缓存。
void protectSections(const CoffImage& img, CoffRegion& region) {
    for (size_t i = 0; i < img.sections.size(); ++i) {
        DWORD ch = img.sections[i].Characteristics;
        DWORD prot = (ch & IMAGE_SCN_MEM_EXECUTE)
                         ? ((ch & IMAGE_SCN_MEM_WRITE) ? PAGE_EXECUTE_READWRITE : PAGE_EXECUTE_READ)
                         : ((ch & IMAGE_SCN_MEM_WRITE) ? PAGE_READWRITE : PAGE_READONLY);
        DWORD old = 0;
        if (!VirtualProtect(region.base + region.secOff[i], region.secSpan[i], prot, &old)) {
            if (GetLastError() == ERROR_ACCESS_DENIED || GetLastError() == ERROR_NOACCESS)
                throw CardError(4, "E_PERM", "VirtualProtect denied");
            throw CardError(2, "E_INTERNAL", "VirtualProtect failed");
        }
    }
    FlushInstructionCache(GetCurrentProcess(), region.base, region.total);
    emitLog(0, "INFO", "protect.done", "section protections applied");
}
// findGoEntry：在符号表查找已定义入口 go，并要求其所在节具备 IMAGE_SCN_MEM_EXECUTE。
using PFN_GO = void (WINAPI*)(char*, int);
PFN_GO findGoEntry(const CoffImage& img, CoffRegion& region) {
    for (size_t i = 0; i < img.symCount;) {
        const CoffSym& s = symbolAt(img, i);
        std::string nm;
        if (!symbolName(img, i, nm)) throw CardError(3, "E_VERIFY", "invalid symbol name");
        if (nm == "go" && s.SectionNumber > 0) {
            size_t si = (size_t)(s.SectionNumber - 1);
            if (!(img.sections[si].Characteristics & IMAGE_SCN_MEM_EXECUTE))
                throw CardError(3, "E_VERIFY", "entry section not executable");
            if (s.Value > region.secSpan[si]) throw CardError(3, "E_VERIFY", "entry offset out of section");
            return (PFN_GO)(region.base + region.secOff[si] + s.Value);
        }
        i += 1 + s.NumberOfAuxSymbols;
    }
    throw CardError(1, "E_NOT_FOUND", "entry symbol go not found");
}
// invokeGoRaw：在纯 POD 函数中用 __try/__except 捕获 BOF 结构化异常，避免 C2712 与进程崩溃。
// 返回 0 表示 go 正常返回；非 0 为 GetExceptionCode() 的异常码。
int invokeGoRaw(PFN_GO fn, char* args, int len) {
    __try { fn(args, len); return 0; }
    __except (EXCEPTION_EXECUTE_HANDLER) { return (int)GetExceptionCode(); }
}
```
条件：见卡头前提；`--lab-ack` 已确认，且 `go` 在可执行节内定义；BOF 不得派生在 `ExecGuard` 释放后仍运行的后台线程。
检测/噪声：`VirtualProtect` 私有页 RW→RX、按导入表 `LoadLibraryW`/`GetProcAddress` 与手动调用 `go`；无 Sysmon 7 对应 COFF 模块加载，无 Sysmon 8/10 跨进程事件。

### 14. --selftest 离线自检

本段用合成 `datap`/`formatp` 缓冲对 12 个导出函数逐项断言，包括导出表可解析性、长度前缀与整数读取、格式化追加、输出缓冲计数与 `BeaconIsAdmin` 返回类型。它不读取 `<BOF_FILE>`、不分配可执行页、不调用 `go`，可作为纯静态构建核对（校验行）。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 14/15 段：--selftest 离线自检
// checkAssert：自检断言失败时抛 CardError(3,"E_VERIFY")，由 main 统一记 fatal。
void checkAssert(bool cond, const char* what) {
    if (!cond) throw CardError(3, "E_VERIFY", what);
}
// runSelftest：对本模块 12 个导出做语义断言；不读 BOF、不分配可执行内存、不执行入口。
// 成功向 stdout 输出一行 "selftest ok: ..." 并返回 0；任一断言失败抛 CardError(3,"E_VERIFY")。
int runSelftest() {
    emitLog(0, "INFO", "selftest.begin", "offline API export and semantics check started");
    initOutput();
    HMODULE self = GetModuleHandle(nullptr);
    checkAssert(self != nullptr, "GetModuleHandle(nullptr) failed");
    // 逐个按名取址，核对 12 个最小导出在导出表中确实可见
    for (const char* name : kBeaconExports)
        checkAssert(GetProcAddress(self, name) != nullptr, std::string("missing export: ") + name);
    auto pParse = (void (*)(datap*, char*, int))GetProcAddress(self, "BeaconDataParse");
    auto pExtract = (char* (*)(datap*, int*))GetProcAddress(self, "BeaconDataExtract");
    auto pInt = (int (*)(datap*))GetProcAddress(self, "BeaconDataInt");
    auto pShort = (short (*)(datap*))GetProcAddress(self, "BeaconDataShort");
    auto pPrintf = (void (*)(int, const char*, ...))GetProcAddress(self, "BeaconPrintf");
    auto pOutput = (void (*)(int, char*, int))GetProcAddress(self, "BeaconOutput");
    auto pAlloc = (void (*)(formatp*, int))GetProcAddress(self, "BeaconFormatAlloc");
    auto pAppend = (void (*)(formatp*, char*, int))GetProcAddress(self, "BeaconFormatAppend");
    auto pFmtPrintf = (void (*)(formatp*, char*, ...))GetProcAddress(self, "BeaconFormatPrintf");
    auto pToString = (char* (*)(formatp*, int*))GetProcAddress(self, "BeaconFormatToString");
    auto pFree = (void (*)(formatp*))GetProcAddress(self, "BeaconFormatFree");
    auto pIsAdmin = (BOOL (*)())GetProcAddress(self, "BeaconIsAdmin");
    // 用 BeaconFormat* 组装合成参数：extract("hello") + int(0x11223344) + short(0x5566) + extract("xyz")
    formatp fmt{};
    pAlloc(&fmt, 256);
    checkAssert(fmt.buffer != nullptr, "BeaconFormatAlloc failed");
    const uint32_t n1 = 5, n2 = 3;
    const int32_t iv = 0x11223344;
    const int16_t sv = 0x5566;
    pAppend(&fmt, (char*)&n1, 4); pAppend(&fmt, (char*)"hello", 5);
    pAppend(&fmt, (char*)&iv, 4); pAppend(&fmt, (char*)&sv, 2);
    pAppend(&fmt, (char*)&n2, 4); pAppend(&fmt, (char*)"xyz", 3);
    pFmtPrintf(&fmt, "!%d", 7);
    int packedLen = 0;
    char* packed = pToString(&fmt, &packedLen);
    checkAssert(packed != nullptr && packedLen == 24, "BeaconFormatToString length mismatch");
    // 按官方口径逐个解析并断言字段值与游标推进结果
    datap dp{};
    pParse(&dp, packed, packedLen);
    int sz = 0;
    char* e1 = pExtract(&dp, &sz);
    checkAssert(e1 && sz == 5 && memcmp(e1, "hello", 5) == 0, "BeaconDataExtract first failed");
    checkAssert(pInt(&dp) == 0x11223344, "BeaconDataInt failed");
    checkAssert(pShort(&dp) == 0x5566, "BeaconDataShort failed");
    char* e2 = pExtract(&dp, &sz);
    checkAssert(e2 && sz == 3 && memcmp(e2, "xyz", 3) == 0, "BeaconDataExtract second failed");
    checkAssert(dp.length == 22, "datap consumed length mismatch");
    pFree(&fmt);
    checkAssert(fmt.buffer == nullptr, "BeaconFormatFree did not clear buffer");
    // 输出 API 断言：仅本地缓冲增长，不触发任何网络调用
    pPrintf(kCallbackOutputUtf8, "selftest fmt %d", 7);
    pOutput(kCallbackOutput, (char*)"selftest out", 12);
    checkAssert(g_outLog.size() == 2 && g_outTotal >= 20, "BeaconOutput buffer accounting failed");
    BOOL admin = pIsAdmin();
    checkAssert(admin == TRUE || admin == FALSE, "BeaconIsAdmin returned invalid BOOL");
    printf("selftest ok: exports=12 data=4 format=5 output=2 admin=%d no_network=1\n", (int)admin);
    emitLog(0, "INFO", "selftest.ok", "offline API semantics check passed");
    return 0;
}
```
条件：见卡头前提；`--selftest` 需要当前模块导出表含 12 个 `Beacon*` 名称，不依赖 `<BOF_FILE>` 或 `--lab-ack`。
检测/噪声：仅控制台打印 `selftest ok` 与 `DEBUG` 级 `beacon.output` 日志；不分配可执行内存、不加载白名单 DLL、不建立网络连接。

### 15. run 编排与 main 异常兜底

本段把配置合并、导出绑定、COFF 校验、节分配、符号解析、重定位、导入、保护切换与 `go` 调用串成完整流程，并在 `bof.returned` 中只记录输出条数、字节数与 FNV 摘要（遵循 D02 脱敏规则）。`main` 分层捕获 `CardError`、`std::exception` 与未知异常，统一输出退出码 0–4。

```cpp
// BOF运行器BeaconAPI模拟层.cpp 第 15/15 段：run 编排与 main 异常兜底
// printHelp：向 stdout 打印本卡命令行用法，不读取配置或 BOF 文件。
void printHelp() {
    printf("usage: BOF运行器BeaconAPI模拟层.exe [--config <file>] [--bof-file <obj>] [--args <hex>]\n"
           "       [--args-text <text>] [--log-level <DEBUG|INFO|WARN|ERROR>] [--lab-ack]\n"
           "       [--selftest] [--help]\n"
           "local lab only: no C2, no network, no cross-process injection.\n");
}
// run：主流程编排；按顺序完成四层配置、只读自检或正式 COFF 加载与入口调用。
// 返回 0 表示成功；失败抛 CardError 并携带 D02 短码与退出码，资源由 ExecGuard/ModuleJournal 释放。
int run(int argc, char** argv) {
#ifndef _WIN64
    throw CardError(3, "E_VERIFY", "x64 build required");
#endif
    LabConfig c = parseArgs(argc, argv);
    loadConfig(c);
    initOutput();
    std::vector<uint8_t> decodedArgs;
    if (!c.hasArgsText) hexDecode(c.args, decodedArgs);
    emitLog(0, "INFO", "config.loaded", "config loaded",
            nullptr, (long long)(c.hasArgsText ? c.argsText.size() : decodedArgs.size()));
    if (c.help) { printHelp(); return 0; }
    if (c.selftest) return runSelftest();
    if (!c.labAck) throw CardError(1, "E_ARG", "explicit --lab-ack required to execute BOF");
    // 系统目录路径一律拒绝，防止误把系统文件当 COFF 对象读取
    std::string lowBof = asciiLower(c.bofFile);
    if (lowBof.find("system32") != std::string::npos || lowBof.find("syswow64") != std::string::npos ||
        lowBof.find("windows\\") != std::string::npos)
        throw CardError(1, "E_ARG", "system directory path rejected");
    CoffImage img;
    readCoff(c.bofFile, img);
    validateCoffTables(img);
    std::map<std::string, FARPROC> ex;
    bindBeaconExports(ex);
    CoffRegion region;
    ExecGuard guard(region);          // 覆盖分配之后的全部路径，异常时清零并释放
    ModuleJournal journal;            // 覆盖按需加载的系统 DLL，析构时逆序释放
    allocAndCopySections(img, region);
    std::vector<uintptr_t> resolved;
    resolveExternals(img, region, ex, resolved, journal);
    applyRelocations(img, region, resolved);
    resolveImportDescriptors(img, region, journal);
    protectSections(img, region);
    std::vector<char> args;
    buildPackedArgs(c, args);
    PFN_GO entry = findGoEntry(img, region);
    DWORD t0 = GetTickCount();
    int seh = invokeGoRaw(entry, args.empty() ? nullptr : args.data(), (int)args.size());
    int ms = (int)(GetTickCount() - t0);
    if (seh != 0) throw CardError(2, "E_INTERNAL", "BOF raised structured exception");
    // 日志只记输出条数、总字节数与摘要前 8 位，不打印 BOF 输出全文
    std::string digest = fnv8(g_outLog);
    std::string msg = "go returned: output_entries=" + std::to_string(g_outLog.size()) +
                      " output_bytes=" + std::to_string(g_outTotal) +
                      " out_dropped=" + std::to_string(g_outDropped) + " out_digest=" + digest;
    emitLog(0, "INFO", "bof.returned", msg.c_str(), nullptr, (long long)g_outTotal, ms);
    return 0;
}
}  // namespace
// main：程序入口；分层捕获 CardError、std::exception 与未知异常，统一写 fatal 并返回 D02 退出码 0–4。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        // 受控错误按 CardError 自带 code 与「shortCode: detail」输出 fatal
        emitLog(3, "ERROR", "fatal", "aborted", (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底，不泄漏对象内容
        emitLog(3, "ERROR", "fatal", "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常同样按 E_INTERNAL(2) 兜底
        emitLog(3, "ERROR", "fatal", "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；正式执行须显式 `--lab-ack`；`--help` 与 `--selftest` 不进入 COFF 加载路径。
检测/噪声：Sysmon 1 进程创建可见命令行含 `--lab-ack` 与 `<BOF_FILE>`；`bof.returned` 日志含输出长度与 FNV 摘要前 8 位，不含输出全文或绝对地址；进程退出后私有页与按需加载的 DLL 均已释放。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不读 BOF、不分配内存 | 0 | `E_OK` |
| `--selftest` | 四层配置合并、初始化输出临界区、核对本模块 12 个导出名并用合成 `datap`/`formatp` 断言全部 API 语义；`stdout` 末行以 `selftest ok` 开头；不读 `<BOF_FILE>`、不分配可执行页、不调用 `go` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `/LD` 构建产物 | 导出表含且仅含 12 个 `Beacon*` 名称（`dumpbin /exports` 可核对），无 DllMain 外联逻辑 | — | 静态构建核对 |
| 正常加载与入口调用 | 校验 COFF → 绑定导出 → 分配并复制各节 → 重定位 → 导入 → 保护切换 → 打包参数 → 调 `go` → 本地打印 BOF 输出 → `ExecGuard` 与 `ModuleJournal` 清理 | 0 | `E_OK`（`coff.verified`/`exports.bound`/`reloc.done`/`bof.returned`） |
| 缺 `--lab-ack`、未知/缺值参数、`log_level` 非枚举、路径含 `..` 或位于系统目录、`<ARGS>` 非法十六进制、`--args-text` 超 64 KiB、显式配置不存在、`<BOF_FILE>` 或 `go` 符号不存在 | 在进入 COFF 加载前拒绝，不改内存 | 1 | `E_ARG` / `E_NOT_FOUND`（`fatal`） |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| 非 AMD64 或含可选头、头/节/符号/字符串表/重定位越界、不支持的重定位类型、外部符号无法解析、导入 DLL 不在白名单或命中联网库、入口节不可执行、12 个导出名缺失、`REL32` 越界或 `ADDR32` 截断 | `ExecGuard` 释放已分配区域，`ModuleJournal` 释放已加载 DLL | 3 | `E_VERIFY`（`fatal`） |
| `go` 内触发访问违规等结构化异常 | `invokeGoRaw` 的 `__try/__except` 捕获异常码并转为退出码 2；`ExecGuard` 与 `ModuleJournal` 完成清理 | 2 | `E_INTERNAL`（`fatal`） |
| 文件读取、`VirtualAlloc`/`VirtualProtect`/`FlushInstructionCache`/`LoadLibraryW` 非权限类失败，或未预期 C++ 异常 | 异常路径释放已分配区域与该进程加载的 DLL | 2 | `E_INTERNAL`（`fatal`） |
| 配置、`BOF_FILE` 读取或 `VirtualAlloc`/`VirtualProtect`/`LoadLibraryW` 被拒（`ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`/`ERROR_SHARING_VIOLATION`） | 按权限错误退出；ACG/HVCI 环境下属预期失败面（未实测） | 4 | `E_PERM`（`fatal`） |

## 对应检测观测

以下观测点按库内 [PE 检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md) 第 1、4、5 节、[PE 机制与源码拆解](../../../../检测响应/内存与执行环境/PE格式与加载器/机制与源码拆解.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡只做静态撰写与文档核对，**未在实机采集事件**，具体规则名与阈值**写卡时回填**。

- **导出名与 COFF 符号串（最强本地特征）**：本地运行器进程内存与磁盘映像可见 12 个 `Beacon*` 导出名（`BeaconDataParse`、`BeaconDataExtract`、`BeaconDataInt`、`BeaconDataShort`、`BeaconPrintf`、`BeaconOutput`、`BeaconFormatAlloc`、`BeaconFormatAppend`、`BeaconFormatPrintf`、`BeaconFormatToString`、`BeaconFormatFree`、`BeaconIsAdmin`），`dumpbin /exports` 与进程内存 YARA 规则均可命中；COFF 节复制到私有内存后，`.rdata`/`.strtab` 中仍可见 `BeaconPrintf`、`__imp_BeaconOutput`、`go` 等符号串与 `KERNEL32$...` 形式的外部符号名。用 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md) 与 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md) 方向：「当前进程导出表含多个 `Beacon*` + 私有可执行页内出现 COFF 符号串」比单字符串更稳健，规则名与阈值**写卡时回填**。
- **无网络行为**：模拟层没有导出任何发包/recv API，运行器导入白名单显式拒绝 `ws2_32.dll`、`wininet.dll`、`winhttp.dll`、`mswsock.dll`、`dnsapi.dll`；正常路径只有本地文件读取、控制台/`stderr` 输出与按需加载白名单系统 DLL。Sysmon 3（NetworkConnect）、22（DNS query）与代理日志无对应出站；若出现外连，说明运行的是**其他加载器或外部 BOF 导入**，不属于本模拟层行为，应转按实际进程链路排查。
- **私有内存与执行链**：`VirtualAlloc(MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE)` 分配 `MEM_PRIVATE` 区域，逐节写入并按 `VirtualProtect` 把代码节切到 `PAGE_EXECUTE_READ`，`FlushInstructionCache` 后直接调用 `go`。ETW-TI `Microsoft-Windows-Threat-Intelligence` 的 `NtAllocateVirtualMemory`/`NtProtectVirtualMemory` 可见基址、长度与保护变化（字段随 build 变化，消费需相应权限）；`VirtualQuery` 连续采样可见 `RW → RX` 私有页。该 COFF 主体不进入 PEB `Ldr` 模块链表，故 **Sysmon 7（`ImageLoad`）不产生对应 COFF 模块加载事件**；同进程直接运行可见 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）与安全日志 4688（含命令行时），命令行含 `<BOF_FILE>` 与 `--lab-ack`。
- **若被真实加载器复用的判读**：本卡的导出层与符号绑定语义与真实 BOF 加载器相同；若同一组 `Beacon*` 导出名与 COFF 符号串出现在**非本靶场进程**或被跨进程注入的上下文中，转按 Sysmon 8（`CreateRemoteThread`）、Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `PROCESS_VM_WRITE` `0x20`/`PROCESS_VM_OPERATION` `0x8`）、Sysmon 7（`Image loaded`）、线程起始地址落在私有可执行页且无对应模块，以及内存扫描（pe-sieve 类）交叉判读；`BeaconIsAdmin` 首次调用可能触发 `shell32.dll` 的 Sysmon 7 加载。误报条件：合法插件系统或自研测试工具同样可能导出 `Beacon*` 风格名称，须结合私有可执行页、COFF 节布局与上游进程链确认。
- **ATT&CK 与检测映射**：关联技术方向为反射加载与本机 API 执行，见库内 [T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)；按清单要求，本卡专属 **ATT&CK ID 与检测映射条目写卡时回填**，不编造规则名或阈值。

证据状态：`文档核对`（仅静态撰写与文档核对，未编译、未运行、未采集 Sysmon/ETW/EDR 事件；ACG/HVCI/CFG/CET 拦截结果与规则命中率均待靶场实测）。

## 清理与回滚

本卡未在编写环境编译或运行程序，也未修改系统状态。以下面向在隔离虚拟机或一次性目录实际拼接编译与运行后的环境；程序本身不写注册表、不创建服务或计划任务、不改防火墙/证书、不监听端口、不修改 System32，也不写除调用方主动重定向的 `stderr`/`stdout` 以外的磁盘文件。

- **程序内自动回滚**：`ExecGuard` 在正常返回与任何 `CardError`/C++ 异常路径析构，对 `VirtualAlloc` 区域执行 `SecureZeroMemory` 与 `VirtualFree(..., MEM_RELEASE)`；`ModuleJournal` 逆序 `FreeLibrary` 按需加载的系统 DLL；`BeaconFormatFree` 释放 `--args-text` 打包缓冲。BOF 内部起的后台线程若在 `ExecGuard` 释放后仍访问已释放内存属未定义行为，因此 BOF 须自行同步等待；进程退出后由 Windows 内核回收全部私有页与句柄。
- **删除编译与测试文件（只删本次自建目标文件，勿用宽泛通配删目录）**：在实验目录的 PowerShell 中执行（文件名与 `构建：` 输出一致；源码若另有拼接副本一并列入明确文件名）：
  ```powershell
  Remove-Item -LiteralPath '.\BOF运行器BeaconAPI模拟层.dll', '.\BOF运行器BeaconAPI模拟层.lib', '.\BOF运行器BeaconAPI模拟层.exp', '.\BOF运行器BeaconAPI模拟层.exe', '.\BOF运行器BeaconAPI模拟层.obj' -Force -ErrorAction SilentlyContinue
  Remove-Item -LiteralPath '.\cskf.json', '.\run.jsonl' -Force -ErrorAction SilentlyContinue
  Remove-Item -LiteralPath '.\lab\demo.obj' -Force -ErrorAction SilentlyContinue
  ```
  若不再需要自建 `lab` 子目录，确认其为空后用 `Remove-Item -LiteralPath '.\lab'` 删除，并删除临时拼接的 `BOF运行器BeaconAPI模拟层.cpp`。仓库正式交付只保留本卡 `.md` 文档；不得把 `.exe`、`.dll`、`.obj`、`.bin`、测试 BOF、`cskf.json` 或运行日志提交入库。
- **清除测试环境变量**：若在当前 shell 临时设置过 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_BOF_FILE` 或 `CSKF_ARGS`，PowerShell 执行 `Remove-Item Env:CSKF_CONFIG,Env:CSKF_LOG_LEVEL,Env:CSKF_BOF_FILE,Env:CSKF_ARGS -ErrorAction SilentlyContinue`（或逐条删除）；cmd 用 `set CSKF_CONFIG=` 等置空。复验 `Get-ChildItem Env:CSKF_*` 无本次测试残留（若宿主存在其他项目的 `CSKF_*` 变量，只清自己设置的那几项，不批量清空他人变量）。
- **确认无残留进程与遥测配置回滚**：`Get-Process -Name 'BOF运行器BeaconAPI模拟层' -ErrorAction SilentlyContinue` 应无输出；若 BOF 内自行阻塞且进程无法返回，在确认 PID 属于本次实验后用 `Stop-Process -Id <该实验进程PID>` 结束，切勿按模糊名称杀其他程序。若为观察 ETW-TI/Sysmon 临时调整过采集配置，先恢复测试前备份的 Sysmon 配置，停止并删除本次自建的 ETW 会话，删除临时导出的 `.etl`/`.evtx` 副本，或直接回滚隔离虚拟机快照；复验 `Get-ChildItem -Force` 实验目录只剩预期保留项、再次拼接编译后的临时副本跑 `--selftest` 退出 0（在删除测试二进制前做）。

## 来源与许可

### 库内文件

- 协作、格式与注释规范：[数据契约](../../../../../项目文档/数据契约.md)「代码卡」、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：第 2 节固定占位符、第 3 节四层合并、第 4 节 JSON Lines 字段与脱敏、第 5 节退出码与短码、第 7.1 节分段与详尽注释、第 8 节 MSVC/Windows SDK 基线）、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-186 需求行；本次按任务限制只写本卡 `.md` 文件，未改清单或目录 README）。
- 机制与检测资料：[BOF/COFF 内存加载器（R-C2X-41）](../../../../检测响应/免杀与终端规避/代码卡/loader/BOF与COFF加载器.md)（COFF 头/节/符号/重定位口径与 `datap`/`formatp` 签名衔接）、[PE 机制与源码拆解](../../../../检测响应/内存与执行环境/PE格式与加载器/机制与源码拆解.md)、[PE 检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)、[T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)。

### 官方文档与规范（本卡按文档核对，未重新联网抓取）

| 标题 / 条目 | 发布者 | 原始地址 | 版本 / 核对依据 | 许可 |
| --- | --- | --- | --- | --- |
| PE Format（Microsoft PE and COFF Specification） | Microsoft（MicrosoftDocs/win32） | <https://github.com/MicrosoftDocs/win32> | 库内归档提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`；COFF 文件头、节表 40 字节、符号 18 字节、重定位 10 字节与 `IMAGE_REL_AMD64_*` 定义 | 文档 CC BY 4.0 |
| VirtualAlloc / VirtualProtect / FlushInstructionCache function | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-flushinstructioncache> | Windows SDK 10.0.22621 的 `MEM_COMMIT`/`MEM_RESERVE`、`PAGE_READWRITE`、`PAGE_EXECUTE_READ` 与页保护语义 | 文档 CC BY 4.0（以官方页标注为准） |
| GetProcAddress / GetModuleHandle / LoadLibraryW function | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getprocaddress> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryw> | 本模块导出表解析与按需系统 DLL 加载语义 | 文档 CC BY 4.0（以官方页标注为准） |
| IsUserAnAdmin function / CheckTokenMembership function | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-isuseranadmin> ；<https://learn.microsoft.com/en-us/windows/win32/api/securitybaseapi/nf-securitybaseapi-checktokenmembership> | `shell32.dll` 运行时解析与内置 Administrators 组令牌检查回退路径 | 文档 CC BY 4.0（以官方页标注为准） |
| Windows SDK / MSVC 下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621、MSVC 19.3x（VS 2022 17.x），依 D02 第 8 节基线 | 见对应官方页面 |
| MITRE ATT&CK（反射加载与本机 API 执行方向） | The MITRE Corporation | <https://attack.mitre.org/techniques/T1620/> ；<https://attack.mitre.org/techniques/T1106/> | 编号与技术名仅作关联方向标注；本卡专属 ID 与检测映射条目按清单要求**写卡时回填** | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本卡文字与第 1–15 段 C++17 源码为项目原创内容，采用 MIT 许可（项目补写，编写日期 2026-12-23）。代码按公开 PE/COFF 规范与 Windows API 文档独立编写，仅借鉴 BOF `beacon.h` 中公开的数据结构字段顺序与 API 签名约定（未复制任何第三方实现源码）。文中 Microsoft API、结构体与事件名称、MITRE ATT&CK 编号和 URL 归各自发布方所有，仅作事实说明与出处标注。示例时间戳、摘要与计数均为虚构或运行时派生示意值，不含真实 C2 地址、令牌、凭据、密钥、真实主机信息或可执行恶意样本。

取得日期：库内归档来源沿用 [PE 格式与加载器来源说明](../../../../参考资料/来源说明/红队与对抗/PE格式与加载器.md) 记录，本卡文档核对日期 2026-12-23。


