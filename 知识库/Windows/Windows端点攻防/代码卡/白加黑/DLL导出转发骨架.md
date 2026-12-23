# DLL 导出转发代理 DLL 骨架（R-C2X-44）
语言/运行时：C++17（MSVC x64，`cl /LD` / `link.exe`） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、MSVC 19.3x（VS 2022 17.x 工具集）、`kernel32.lib`；Sysmon 观测基线 v15.31 ｜ 前提与权限：仅已授权隔离测试虚拟机；自备宿主 `<HOST_EXE>`、自备原 DLL `<ORIG_DLL>`、自建代理 DLL `<DLL_NAME>` 三者同为 x64，测试目录 ACL 与快照可控；不针对第三方软件 ｜ 动作：在 `.def` 的 `EXPORTS` 或 `#pragma comment(linker, "/export:...")` 写入 `<EXPORT_NAME>=<ORIG_DLL>.<EXPORT_NAME>` 生成转发导出；代理 `DllMain` 仅做无害记录，由导出函数执行演示动作与转发目标核对 ｜ 占位符：`<ORIG_DLL>`、`<EXPORT_NAME>`、`<DLL_NAME>`、`<HOST_EXE>`、`<DLL_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡给出 DLL 导出转发（export forwarding）代理 DLL 的最小骨架，服务于 [宿主清单与触发点（R-C2X-D07）](宿主清单与触发点.md) 第 4 节「缺失 DLL / 自建 Demo A + 自建转发 DLL」行。自备宿主按模块名加载同目录的 `<DLL_NAME>`，代理导出表不写函数实现，而是写转发字符串 `<ORIG_DLL>.<EXPORT_NAME>`；加载器解析该字符串时加载 `<ORIG_DLL>` 并把调用转到其中的 `<EXPORT_NAME>`。代理的 `DllMain` 在宿主加载代理时先于转发解析执行，因此成为触发点；本卡把 `DllMain` 限制为一条无害 `stderr` 记录，演示动作放在显式调用的导出函数 `CskfProxySelfCheck` 中，避免在加载器锁内做复杂操作。

安全边界：

- 只使用自备宿主 `<HOST_EXE>`、自备原 DLL `<ORIG_DLL>` 与自建代理 DLL `<DLL_NAME>`。不针对任何第三方商业软件、系统组件或真实安装目录制造同名替换包；不写伪造签名、绕过 WDAC/AppLocker 或规避 EDR 的步骤。
- `DllMain` 只调用 `DisableThreadLibraryCalls` 与一次单行日志写出；不加载 DLL、不创建线程、不等待同步对象、不写注册表、不联网、不执行载荷。自检与演示动作由宿主显式调用导出函数触发。
- `.def` 与 `#pragma comment(linker, ...)` 中的转发字符串在链接期固定，运行时环境变量与 JSON 只影响自检和演示分支，不能改变转发目标。
- 占位符与配置注入、JSON Lines 日志、退出码 0–4 沿用 [代码卡组装公共约定（R-C2X-D02）](../../../../../项目文档/代码卡组装/公共约定.md)；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节，文风按 [写作规范](../../../../../项目文档/写作规范.md)。`<ORIG_DLL>`、`<EXPORT_NAME>`、`<DLL_NAME>` 为本卡新增占位符，尚未登记 D02 第 2 节与 D18 术语表，写卡时回填。

### 调用链关键约定与易错点

1. **`.def` 的 `EXPORTS` 语法与名称/序号导出**。官方语法为 `entryname[=internal_name|other_module.exported_name] [@ordinal [NONAME]] [[PRIVATE] | [DATA]]`。转发写法 `EXPORTS <EXPORT_NAME>=<ORIG_DLL>.<EXPORT_NAME>` 的左栏是对宿主可见的导出名，右栏是链接器写入导出表的转发字符串；代理 DLL 中不需要 `<EXPORT_NAME>` 的函数体。按名称转发到目标序号写作 `<EXPORT_NAME>=<ORIG_DLL>.#<ordinal>`；给代理导出指定序号写作 `<EXPORT_NAME>=<ORIG_DLL>.<EXPORT_NAME> @1`，只按序号导出再加 `NONAME`，此时调用方只能用 `GetProcAddress(h, MAKEINTRESOURCE(1))` 或按序号链接的导入库。`<ORIG_DLL>` 只能写模块名，不能带目录分隔符与盘符；本卡进一步约定 `<ORIG_DLL>` 不带点号和 `.dll` 扩展名（加载器会补 `.dll`），因为加载器按最后一个点拆分「模块名.导出名」，模块名内嵌点号会产生歧义。`.def` 注释用 `;`，不支持 C 预处理条件，多个构建配置要备多个 `.def`。
2. **`#pragma comment(linker, "/export:...")` 等价写法与链接器处理差异**。MSVC 四种导出方式的推荐顺序为 `__declspec(dllexport)` > `.def` `EXPORTS` > 命令行 `/EXPORT` > `#pragma comment(linker, "/export:...")`。pragma 由编译器写入 `.obj` 的 `drectve` 节，链接时由 `link.exe` 读取，因此单个 `.cpp` 不加 `/DEF` 即可 `cl /LD` 生成转发 DLL；`/EXPORT` 文档语法行只列 `entryname[,@ordinal[,NONAME]][,DATA]`，但 `link.exe` 实际接受与 `.def` 同形的 `entryname=other_module.exported_name`，所以 `#pragma comment(linker, "/export:<EXPORT_NAME>=<ORIG_DLL>.<EXPORT_NAME>")` 能生成转发条目。差异：`.def` 还能写 `LIBRARY`、`VERSION`、`SECTIONS` 并按构建配置切换，pragma 不能；pragma 随 `.obj` 传播，若同时传 `/DEF` 且两边声明同一导出，链接器会报重复导出（典型 `LNK4197`）或导出表冲突，本卡源码用 `CSKF_NO_PRAGMA_EXPORTS` 与 `.def` 二选一。四种方法可共存，以 `dumpbin /exports <DLL_PATH>` 中是否出现 `= <ORIG_DLL>.<EXPORT_NAME>` 转发条目为准；若所用工具集不接受 pragma 转发形式，退回 `.def` 构建。
3. **转发解析顺序与 `DllMain` 递归风险**。宿主加载 `<DLL_NAME>` 时，加载器先映射代理并执行代理 `DllMain(DLL_PROCESS_ATTACH)`（持有加载器锁），再在解析导入或 `GetProcAddress` 时读到转发字符串：按模块名查找 `<ORIG_DLL>`（已加载模块列表优先，其后为 KnownDLLs、应用目录、System32、16 位系统目录、Windows 目录、当前目录、PATH；App Paths 不参与 DLL 搜索），加载目标、执行目标 `DllMain`，最后在目标导出表中取 `<EXPORT_NAME>` 地址。若 `<ORIG_DLL>` 的转发字符串又指回 `<DLL_NAME>`（A→B→A 互指，或因同名文件被放进搜索路径而解析回代理），加载器在加载器锁内反复重入同一加载事务，常见结果是进程挂起、加载死锁或 `STATUS_DLL_NOT_FOUND`。避免办法：保持严格单向链、`<ORIG_DLL>` 与 `<DLL_NAME>` 不同名、`<ORIG_DLL>` 放应用目录或由自备宿主在调用转发前用全路径 `LoadLibraryExW` 预加载（使其进入已加载模块列表）；绝不在代理或目标的 `DllMain` 中调用 `LoadLibrary*`。
4. **目标 DLL 不在搜索路径时的加载失败与 `GetLastError`**。转发字符串不含路径，把 `<ORIG_DLL>` 放在代理 DLL 所在目录并不保证命中搜索顺序（该目录只有在同时是应用目录或已加载模块所在目录时才有效）。静态导入场景在进程启动期解析失败，表现为缺少 DLL 或找不到入口点；显式 `LoadLibraryW` / `LoadLibraryExW` 返回 `NULL`，`GetLastError` 常见 `ERROR_MOD_NOT_FOUND`(126)、`ERROR_PROC_NOT_FOUND`(127)、`ERROR_FILE_NOT_FOUND`(2) / `ERROR_PATH_NOT_FOUND`(3)、`ERROR_BAD_EXE_FORMAT`(193)（位数不符或不是有效 PE）、`ERROR_ACCESS_DENIED`(5)。关键易错点：代理的 `DllMain` 在转发解析之前已经跑完，即使转发失败，`DllMain` 的记录与副作用都已发生；不能用「调用方报错」推断代理未加载。
5. **导出函数签名与调用约定必须与原 DLL 一致**。转发器不做原型检查，链接期与加载期都不校验参数个数、返回类型和结构体布局。x64 上 `__cdecl`、`__stdcall`、`__fastcall` 统一为同一 ABI（前四个整型参数走 `RCX`/`RDX`/`R8`/`R9`，返回值走 `RAX`），调用约定关键字差异本身不会破坏栈；但参数宽度（32/64 位）、结构体对齐与字段顺序、`UNICODE` 宏决定的 `A`/`W` 版本、返回 `HRESULT` 还是 `BOOL` 必须与 `<ORIG_DLL>` 完全一致，否则调用方取到错误寄存器或越界读取而崩溃。本卡自备原 DLL 的演示原型固定为 `int WINAPI CskfDemoEntry(void)`，代理侧只声明同形函数指针。x86 另有 `__stdcall` 名称修饰（`_Func@N`），不在本卡 x64 基线内。
6. **签名校验失败与观测**。代理 DLL 是新编译的 PE，不含 `<ORIG_DLL>` 的 Authenticode 签名；任何对已签名 PE 的字节修改都会使原签名失效，因此把代理放到原 DLL 路径后，宿主侧按签名或哈希校验会失败。`Get-AuthenticodeSignature` 的 `Status` 与 `SignerCertificate` 相对基线变化，`WinVerifyTrust` 只有返回 `0` 才算受信；未签或仅自签且测试根不受信时常见 `NotSigned`/`NotTrusted`。Sysmon 7 的 `Signed`、`Signature`、`SignatureStatus`、`OriginalFileName`、`Hashes` 与基线不一致，且签名字段异步生成，单条事件可能出现 `Unavailable`，须以哈希与同进程后续事件补判。本卡不写签名伪造或校验绕过。
7. **搜索顺序、KnownDLLs 与目录条件**。安全 DLL 搜索模式默认开启；`<DLL_NAME>` 落在宿主应用目录才能稳定按模块名命中；位于 KnownDLLs 列表中的系统 DLL 始终取系统副本，`.local` 或清单重定向对该名单无效（见 D07 第 5.4 节）。检测侧把「模块加载树中出现非预期目录的同名 DLL」与「签名不一致」组合判读；用户可写目录、临时目录与网络共享优先级高于系统目录时噪声较高。
8. **`--selftest` 检查范围**。CLI 自检模式（同一源码以 `/DCSKF_CLI_TOOL=1` 编译）只做离线文本与配置校验：核对 `.def` 是否含 `EXPORTS` 与 `<EXPORT_NAME>=<ORIG_DLL>.<EXPORT_NAME>`、`#pragma comment(linker, "/export:...")` 是否含同一转发字符串、两处转发目标是否夹带路径分隔符或残留 `<ORIG_DLL>`/`<EXPORT_NAME>`/`<DLL_NAME>` 占位符、`<ORIG_DLL>` 与 `<DLL_NAME>` 是否同名（递归风险）、JSON 配置语法与字段类型、D02 JSON Lines 单行格式。自检不调用 `LoadLibrary*`、不加载任何 DLL、不启动宿主、不写系统状态；成功退出 0。
9. **`DllMain` 约束**。加载器锁内禁止 `LoadLibrary*`、创建线程并等待、写注册表、复杂堆分配与网络 I/O；本卡 `DllMain` 只记录一行 `dll.attach`/`dll.detach`、`DisableThreadLibraryCalls` 后返回 `TRUE`。演示动作（解析自备原 DLL 全路径、调用 `GetProcAddress`、执行无害导出）只在宿主显式调用 `CskfProxySelfCheck` 时发生，且该函数不会递归加载代理本身。

## 配置占位符与日志

占位符按 D02 第 2 节四层优先级 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并。DLL 没有命令行层，因此 DLL 模式实际顺序为 `CSKF_* > JSON > 编译期默认宏`；`--selftest` 的命令行参数只用于指定 `--def`、`--cpp`、`--config` 与 `--log-level`。编译期默认值只是隔离靶场占位，正式运行必须由环境变量或 JSON 显式提供；仅靠编译期默认值时 `CskfProxySelfCheck` 返回 1（`E_ARG`），`--selftest` 例外。

| 占位符 | 类型与默认值（D02 / 本卡） | JSON 字段 | 环境变量 | 编译期宏 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<ORIG_DLL>` | string，示例 `cskf-orig`（模块名，不带扩展名、路径与点号），≤260 字符 | `orig_dll` | `CSKF_ORIG_DLL` | `CSKF_ORIG_DLL_DEFAULT` | 转发目标模块名，写入 `.def`/pragma 右栏；与 `<DLL_NAME>` 大小写不敏感比较不得相同 |
| `<EXPORT_NAME>` | string，示例 `CskfDemoEntry`；`[A-Za-z_][A-Za-z0-9_]*` | `export_name` | `CSKF_EXPORT_NAME` | `CSKF_EXPORT_NAME_DEFAULT` | 对外导出名与转发目标函数名，须与 `<ORIG_DLL>` 导出表一致 |
| `<DLL_NAME>` | string，示例 `cskf-proxy`（不带扩展名、路径与点号） | `dll_name` | `CSKF_DLL_NAME` | `CSKF_DLL_NAME_DEFAULT` | 代理 DLL 文件名，用于自检递归判定与日志标识 |
| `<HOST_EXE>` | path，D02 默认 `./host/demo-host.exe` | `host_exe` | `CSKF_HOST_EXE` | `CSKF_HOST_EXE_DEFAULT` | 自备宿主；本卡不生成宿主源码，见 D07 示例 A，仅用于说明加载链 |
| `<DLL_PATH>` | path，D02 默认 `C:\lab\app\proxy.dll`，≤260 字符 | `dll_path` | `CSKF_DLL_PATH` | `CSKF_DLL_PATH_DEFAULT` | 代理 DLL 落盘路径，供 `dumpbin /exports` 与 `Get-AuthenticodeSignature` 核对 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | 可选 JSON 配置，≤1 MiB，UTF-8 无 BOM，顶层对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | 日志过滤级别，低于该级别不输出 |

本卡自有程序选项（不是 D02 占位符）：`--def <file>`（`.def` 路径，默认 `./cskf-proxy.def`）、`--cpp <file>`（源码路径，默认 `./proxy.cpp`）、`--selftest`（离线文本与配置自检）、`--help`（打印用法退出 0）；另有演示用 `CSKF_ORIG_DLL_PATH` 环境变量（自备原 DLL 的全路径，仅 `CskfProxySelfCheck` 读取，不写进源码常量）。

隔离靶场用的 `cskf.json` 示例（仅本卡字段，合法 JSON）：

```json
{
  "orig_dll": "cskf-orig",
  "export_name": "CskfDemoEntry",
  "dll_name": "cskf-proxy",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场的临时测试目录使用；三项名称与 `.def`、pragma 编译期宏一致，不含真实路径、地址、凭据与密钥，测试后删除，不提交入库。
检测/噪声：读取配置文件本身不产生系统遥测；未知字段只计数并在 `config.unknown` WARN 中记一次，不打印字段名与字段值。

日志字段按 D02 第 4 节，固定字段每行必出，可选字段不适用时省略：`ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `dllfwd`）、`event`、`session_id`（固定 `""`）、`task_id`（固定 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`、`bytes`。日志统一写到 `stderr`，不落盘。事件名：`dll.attach`、`dll.detach`、`config.loaded`、`config.unknown`、`forward.check`、`forward.load_fail`、`forward.proc_fail`、`forward.invoke`、`selftest.begin`、`selftest.def`、`selftest.pragma`、`selftest.log`、`selftest.ok`、`fatal`。

一条虚构的自检成功日志示例（时间戳为示意值，不是实测输出；实际路径中的反斜杠按 JSON 转义为 `\\`）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"dllfwd","event":"selftest.begin","session_id":"","task_id":"","rc":0,"msg":"selftest start: orig=cskf-orig export=CskfDemoEntry dll=cskf-proxy"}
{"ts":"2026-12-22T08:00:00.124Z","level":"INFO","component":"dllfwd","event":"selftest.def","session_id":"","task_id":"","rc":0,"msg":"def forwarder matched: CskfDemoEntry=cskf-orig.CskfDemoEntry"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"dllfwd","event":"selftest.pragma","session_id":"","task_id":"","rc":0,"msg":"pragma forwarder matched: /export:CskfDemoEntry=cskf-orig.CskfDemoEntry"}
{"ts":"2026-12-22T08:00:00.126Z","level":"INFO","component":"dllfwd","event":"selftest.ok","session_id":"","task_id":"","rc":0,"msg":"selftest passed: no unresolved placeholders, no recursion, no path separators in forwarder"}
```
条件：仅作格式与字段示例，不写真实主机、路径与运行记录；需要留存时由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库。
检测/噪声：日志是本程序自产记录，不是系统遥测；DLL 模式下 `DllMain` 写出的 `dll.attach` 会出现在继承了 `stderr` 的宿主进程控制台或重定向文件中，属于本机操作留痕。

| 退出码 | 短码 | 触发场景 |
| --- | --- | --- |
| 0 | `E_OK` | `.def`/pragma 文本、占位符、递归与 JSON 校验通过；`--help`；`CskfProxySelfCheck` 成功调用自备原 DLL 的无害演示函数 |
| 1 | `E_ARG`、`E_NOT_FOUND` | 未知参数或缺值；显式 `--config`/`--def`/`--cpp` 不存在；正式运行仅靠编译期默认值；`<ORIG_DLL>`/`<EXPORT_NAME>`/`<DLL_NAME>` 为空、含未解析占位符或非法字符；`<ORIG_DLL>` 与 `<DLL_NAME>` 同名；`--selftest` 未找到匹配的转发文本；`CSKF_ORIG_DLL_PATH` 未设置或目标模块/导出不存在（`ERROR_FILE_NOT_FOUND`/`ERROR_PATH_NOT_FOUND`/`ERROR_MOD_NOT_FOUND`/`ERROR_PROC_NOT_FOUND`） |
| 2 | `E_INTERNAL` | `CskfProxySelfCheck` 中 `LoadLibraryExW` 返回非上述分类的 Win32 错误、演示函数返回非 0 或意外异常；本卡无网络动作，不产生 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON`、`E_VERIFY` | JSON 配置为空、超 1 MiB、带 UTF-8 BOM、非 UTF-8、语法错误、重复键、顶层非对象、字段类型不符；转发目标含路径分隔符或点号；`<EXPORT_NAME>` 不是合法 C 标识符；`<DLL_PATH>` 位数不符（`ERROR_BAD_EXE_FORMAT`=193） |
| 4 | `E_PERM` | 配置文件、`.def`、`.cpp` 或 `CSKF_ORIG_DLL_PATH` 指定文件读取被拒（`ERROR_ACCESS_DENIED`=5） |

## 代码单元：完整可编译代理 DLL 源码

下面一个代码块是完整自包含单元，保存为 `proxy.cpp`（UTF-8 无 BOM）；默认编译为代理 DLL，定义 `/DCSKF_CLI_TOOL=1` 时编译为只做离线自检的控制台工具，只依赖 `windows.h` 与 C++ 标准库并链接 `kernel32.lib`，不含卡外头文件、脚本或二进制。

```cpp
// proxy.cpp — R-C2X-44：DLL 导出转发代理 DLL 骨架（C++17 / MSVC x64）
// 输入（D02 四层合并）：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；
//   DLL 无命令行层，且转发字符串在链接期固定，运行时配置不能改转发目标。
// 输出：stderr 上的 D02 JSON Lines（component=dllfwd），不落盘、不打印凭据。
// 安全边界：仅自备宿主 <HOST_EXE>、自备原 DLL <ORIG_DLL>、自建代理 <DLL_NAME>；
//   DllMain 不执行载荷；不针对第三方软件投毒。

#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // GetSystemTimePreciseAsFileTime 需要 Win8+
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <set>
#include <string>

// 编译期默认值仅是 D02 靶场占位符；正式运行须由 CSKF_* 或 JSON 覆盖。
// 必须是字符串字面量，供 #pragma comment(linker, ...) 拼接。
#ifndef CSKF_ORIG_DLL_DEFAULT
#define CSKF_ORIG_DLL_DEFAULT "cskf-orig"       // <ORIG_DLL>：模块名，不带路径与扩展名
#endif
#ifndef CSKF_EXPORT_NAME_DEFAULT
#define CSKF_EXPORT_NAME_DEFAULT "CskfDemoEntry" // <EXPORT_NAME>：与原 DLL 导出名一致
#endif
#ifndef CSKF_DLL_NAME_DEFAULT
#define CSKF_DLL_NAME_DEFAULT "cskf-proxy"       // <DLL_NAME>：代理模块名
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif

// 二选一：用 .def 构建时传 /DCSKF_NO_PRAGMA_EXPORTS，避免 /DEF 与 pragma 对同一导出
// 重复声明而触发链接器重复导出错误（典型 LNK4197）。CLI 自检构建不导出函数。
#if !defined(CSKF_NO_PRAGMA_EXPORTS) && !defined(CSKF_CLI_TOOL)
#define CSKF_PSTR2(x) #x
#define CSKF_PSTR(x) CSKF_PSTR2(x)
// 等价 .def 的 EXPORTS <EXPORT_NAME>=<ORIG_DLL>.<EXPORT_NAME>：
// 右栏是写入导出目录的转发字符串，代理内不需要 <EXPORT_NAME> 的函数实现。
#pragma comment(linker, "/export:" CSKF_EXPORT_NAME_DEFAULT "=" CSKF_ORIG_DLL_DEFAULT "." CSKF_EXPORT_NAME_DEFAULT)
// 导出本地自检函数；extern "C" 保证 x64 下符号名无修饰，/export 可直接匹配。
#pragma comment(linker, "/export:CskfProxySelfCheck,@2")
#endif

namespace {
constexpr const char* kComponent = "dllfwd";
constexpr size_t kMaxConfigBytes = 1024u * 1024u;  // D02 <CONFIG_FILE> 上限 1 MiB
constexpr size_t kMaxPathChars = 260;              // D02 path 上限
constexpr size_t kMaxMsgBytes = 256;               // D02 msg 单行上限
enum LogLevelValue { kDebug = 0, kInfo = 1, kWarn = 2, kError = 3 };
int g_log_level = kInfo;

std::string utc_now_ms() {
    FILETIME ft; SYSTEMTIME st;
    GetSystemTimePreciseAsFileTime(&ft);  // UTC，100ns 精度
    FileTimeToSystemTime(&ft, &st);       // 已为 UTC，无需换算时区
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return std::string(buf);
}

bool is_valid_utf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        const unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        int cont = 0; uint32_t cp = 0;
        if ((c & 0xE0) == 0xC0) { cont = 1; cp = c & 0x1Fu; if (cp < 2) return false; }
        else if ((c & 0xF0) == 0xE0) { cont = 2; cp = c & 0x0Fu; }
        else if ((c & 0xF8) == 0xF0) { cont = 3; cp = c & 0x07u; if (cp > 4) return false; }
        else return false;
        if (i + static_cast<size_t>(cont) >= s.size()) return false;
        for (int k = 1; k <= cont; ++k) {
            const unsigned char cc = static_cast<unsigned char>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (cc & 0x3Fu);
        }
        if (cont == 2 && (cp < 0x800u || (cp >= 0xD800u && cp <= 0xDFFFu))) return false;
        if (cont == 3 && (cp < 0x10000u || cp > 0x10FFFFu)) return false;
        i += static_cast<size_t>(cont) + 1;
    }
    return true;
}

std::string json_escape(const std::string& s) {
    const bool ok = is_valid_utf8(s);
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20 || (!ok && c >= 0x80)) {
            char b[8]; std::snprintf(b, sizeof(b), "\\u%04X", static_cast<unsigned>(c)); out += b;
        } else out.push_back(static_cast<char>(c));
    }
    return out;
}

// 单行化并按字节上限截断，截断点回退到 UTF-8 字符边界，避免半个字符
std::string one_line_truncate(const std::string& s, size_t max_bytes) {
    std::string t;
    for (char ch : s) {
        t.push_back((ch == '\r' || ch == '\n') ? ' ' : ch);
        if (t.size() > max_bytes + 1) break;
    }
    if (t.size() > max_bytes) {
        size_t cut = max_bytes >= 3 ? max_bytes - 3 : 0;
        while (cut > 0 && (static_cast<unsigned char>(t[cut]) & 0xC0) == 0x80) --cut;
        t.resize(cut);
        t += "...";
    }
    return t;
}

int level_value(const char* level) {
    if (std::strcmp(level, "DEBUG") == 0) return kDebug;
    if (std::strcmp(level, "INFO") == 0) return kInfo;
    if (std::strcmp(level, "WARN") == 0) return kWarn;
    return kError;
}

// D02 固定字段每行必出；可选字段不适用时省略，不写 null。
void emit_log(const char* level, const char* event, int rc, const std::string& msg,
              const std::string& err = std::string(), int bytes = -1) {
    if (level_value(level) < g_log_level) return;
    std::string line = "{\"ts\":\"" + utc_now_ms() + "\",\"level\":\"" + level +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) + ",\"msg\":\"";
    line += json_escape(one_line_truncate(msg, kMaxMsgBytes)) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + json_escape(one_line_truncate(err, 400)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    line += "}";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fputc('\n', stderr);
    std::fflush(stderr);  // 避免宿主退出或 stderr 重定向时丢尾行
}

std::string err_code(const char* code, const std::string& reason) {
    return std::string(code) + ": " + reason;
}

std::string ascii_lower(const std::string& s) {
    std::string r = s;
    for (char& c : r) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    return r;
}

// 模块名校验：拒绝占位符残留、路径分隔符、盘符冒号与点号。
// 转发字符串按最后一个点拆分「模块名.导出名」，模块名含点会产生歧义；
// <ORIG_DLL> 与 <DLL_NAME> 同名或互指会让加载器在加载器锁内递归，可能死锁。
bool valid_module_name(const std::string& s) {
    if (s.empty() || s.size() > kMaxPathChars ||
        s.find_first_of("<>\"/\\:.") != std::string::npos) return false;
    for (char c : s) {
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
              (c >= '0' && c <= '9') || c == '_' || c == '-')) return false;
    }
    return true;
}

bool valid_export_name(const std::string& s) {
    if (s.empty() || s.size() > 256) return false;
    if (!((s[0] >= 'A' && s[0] <= 'Z') || (s[0] >= 'a' && s[0] <= 'z') || s[0] == '_')) return false;
    for (size_t i = 1; i < s.size(); ++i) {
        const char c = s[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
              (c >= '0' && c <= '9') || c == '_')) return false;
    }
    return true;
}

bool utf8_to_wide(const std::string& s, std::wstring& out) {
    if (s.empty()) return false;
    const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                                      static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return false;
    out.resize(static_cast<size_t>(n));
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                        static_cast<int>(s.size()), &out[0], n);
    return true;
}

std::string wide_to_utf8(const wchar_t* w) {
    if (!w) return std::string();
    const int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) return std::string();
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w, -1, &s[0], n, nullptr, nullptr);
    if (!s.empty() && s.back() == '\0') s.pop_back();
    return s;
}

enum class FileResult { Ok, NotFound, AccessDenied, TooLarge, IoError };

FileResult read_file_limited(const std::string& path_utf8, size_t max_bytes,
                             std::string& out, DWORD& winerr) {
    out.clear(); winerr = 0;
    std::wstring wpath;
    if (!utf8_to_wide(path_utf8, wpath) || wpath.size() > kMaxPathChars) {
        winerr = ERROR_INVALID_PARAMETER; return FileResult::IoError;
    }
    HANDLE h = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        winerr = GetLastError();
        if (winerr == ERROR_FILE_NOT_FOUND || winerr == ERROR_PATH_NOT_FOUND) return FileResult::NotFound;
        return (winerr == ERROR_ACCESS_DENIED) ? FileResult::AccessDenied : FileResult::IoError;
    }
    struct Closer { HANDLE h; ~Closer() { if (h != INVALID_HANDLE_VALUE) CloseHandle(h); } } closer{h};
    LARGE_INTEGER sz;
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0) { winerr = GetLastError(); return FileResult::IoError; }
    if (static_cast<uint64_t>(sz.QuadPart) > max_bytes) return FileResult::TooLarge;
    out.resize(static_cast<size_t>(sz.QuadPart));
    size_t done = 0;
    while (done < out.size()) {
        DWORD want = static_cast<DWORD>(std::min<size_t>(out.size() - done, 1u << 20));
        DWORD got = 0;
        if (!ReadFile(h, &out[done], want, &got, nullptr) || got == 0) {
            winerr = GetLastError(); out.clear(); return FileResult::IoError;
        }
        done += got;
    }
    return FileResult::Ok;
}

struct FlatJson { std::map<std::string, std::string> str; size_t unknown = 0; };

// 最小 JSON 扁平对象解析：只收集已知字符串字段，未知字段仅计数；
// 拒绝 BOM、非 UTF-8、空文件、重复键、顶层非对象与尾随内容（D02 第 3.2 节）。
class FlatParser {
public:
    FlatParser(const std::string& s, const std::set<std::string>& known) : s_(s), known_(known) {}
    bool parse(FlatJson& out, std::string& err) {
        ws();
        if (!consume('{')) return fail("top-level value is not an object", err);
        ws();
        if (consume('}')) return finish(out, err);
        for (;;) {
            ws(); std::string key;
            if (!parse_string(key)) return fail("invalid key", err);
            if (!seen_.insert(key).second) return fail("duplicate key", err);
            ws(); if (!consume(':')) return fail("expected ':'", err);
            ws(); if (pos_ >= s_.size()) return fail("unexpected end", err);
            if (s_[pos_] == '"') {
                std::string val;
                if (!parse_string(val)) return fail("invalid string value", err);
                if (known_.count(key)) out.str[key] = val; else ++out.unknown;
            } else {
                if (!skip_value()) return fail("invalid value", err);
                if (!known_.count(key)) ++out.unknown;
            }
            ws();
            if (consume(',')) continue;
            if (consume('}')) return finish(out, err);
            return fail("expected ',' or '}'", err);
        }
    }
private:
    const std::string& s_;
    const std::set<std::string>& known_;
    std::set<std::string> seen_;
    size_t pos_ = 0;
    int depth_ = 0;
    bool consume(char c) { if (pos_ < s_.size() && s_[pos_] == c) { ++pos_; return true; } return false; }
    void ws() { while (pos_ < s_.size() && (s_[pos_] == ' ' || s_[pos_] == '\t' ||
                                           s_[pos_] == '\r' || s_[pos_] == '\n')) ++pos_; }
    bool fail(const char* m, std::string& err) { err = m; return false; }
    bool finish(FlatJson&, std::string& err) {
        ws();
        return (pos_ == s_.size()) ? true : fail("trailing characters", err);
    }
    bool parse_string(std::string& out) {
        if (!consume('"')) return false;
        out.clear();
        while (pos_ < s_.size()) {
            const unsigned char c = static_cast<unsigned char>(s_[pos_++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
            if (pos_ >= s_.size()) return false;
            const char e = s_[pos_++];
            if (e == '"' || e == '\\' || e == '/') out.push_back(e);
            else if (e == 'b') out.push_back('\b');
            else if (e == 'f') out.push_back('\f');
            else if (e == 'n') out.push_back('\n');
            else if (e == 'r') out.push_back('\r');
            else if (e == 't') out.push_back('\t');
            else if (e == 'u') {
                unsigned cp = 0;
                for (int k = 0; k < 4 && pos_ < s_.size(); ++k) {
                    const char h = s_[pos_++]; cp <<= 4;
                    if (h >= '0' && h <= '9') cp |= static_cast<unsigned>(h - '0');
                    else if (h >= 'a' && h <= 'f') cp |= static_cast<unsigned>(h - 'a' + 10);
                    else if (h >= 'A' && h <= 'F') cp |= static_cast<unsigned>(h - 'A' + 10);
                    else return false;
                }
                if (cp < 0x80) out.push_back(static_cast<char>(cp));
                else if (cp < 0x800) {
                    out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
                    out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
                } else {
                    out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
                    out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
                    out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
                }
            } else return false;
        }
        return false;
    }
    // 跳过未知字段的数值、布尔、null 或嵌套容器（控制深度，不打印字段值）
    bool skip_value() {
        ws();
        if (pos_ >= s_.size()) return false;
        const char c = s_[pos_];
        if (c == '"') { std::string tmp; return parse_string(tmp); }
        if (c == '{' || c == '[') {
            if (++depth_ > 16) return false;
            const char close = (c == '{') ? '}' : ']';
            ++pos_; ws();
            if (consume(close)) { --depth_; return true; }
            for (;;) {
                if (c == '{') {
                    std::string key;
                    if (!parse_string(key)) { --depth_; return false; }
                    ws(); if (!consume(':')) { --depth_; return false; }
                }
                if (!skip_value()) { --depth_; return false; }
                ws();
                if (consume(',')) continue;
                if (consume(close)) { --depth_; return true; }
                --depth_; return false;
            }
        }
        while (pos_ < s_.size() && s_[pos_] != ',' && s_[pos_] != '}' &&
               s_[pos_] != ']' && s_[pos_] != ' ' && s_[pos_] != '\n') ++pos_;
        return pos_ > 0;
    }
};

struct Config {
    std::string orig_dll, export_name, dll_name, log_level, config_path;
    bool explicit_values = false;
    size_t unknown_fields = 0;
};

const char* env_or(const char* name, const char* fallback) {
    const char* v = std::getenv(name);
    return (v && v[0] != '\0') ? v : fallback;
}

int load_config(const std::string& cli_config, const std::string& cli_level, Config& cfg) {
    cfg.config_path = cli_config.empty() ? env_or("CSKF_CONFIG", CSKF_CONFIG_DEFAULT) : cli_config;
    std::string text; DWORD winerr = 0;
    const FileResult fr = read_file_limited(cfg.config_path, kMaxConfigBytes, text, winerr);
    FlatJson jcfg;
    if (fr == FileResult::NotFound) {
        // D02：显式指定的配置不存在退出 1；默认路径不存在时跳过文件层
        if (!cli_config.empty() || std::getenv("CSKF_CONFIG") != nullptr) {
            emit_log("ERROR", "fatal", 1, "explicit config file not found", err_code("E_ARG", "config not found"));
            return 1;
        }
    } else if (fr == FileResult::AccessDenied) {
        emit_log("ERROR", "fatal", 4, "config file access denied", err_code("E_PERM", "config read denied"));
        return 4;
    } else if (fr != FileResult::Ok || text.empty() ||
               (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
                static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF) ||
               !is_valid_utf8(text)) {
        emit_log("ERROR", "fatal", 3, "config invalid: empty, BOM, non-UTF-8 or exceeds 1 MiB",
                 err_code("E_JSON", "config encoding or size"));
        return 3;
    } else {
        const std::set<std::string> known = {"orig_dll", "export_name", "dll_name", "log_level", "orig_dll_path"};
        std::string perr;
        if (!FlatParser(text, known).parse(jcfg, perr)) {
            emit_log("ERROR", "fatal", 3, "config JSON rejected: " + perr, err_code("E_JSON", perr));
            return 3;
        }
        cfg.unknown_fields = jcfg.unknown;
    }
    // D02 优先级：命令行（DLL 无此层）> CSKF_* > JSON > 编译期默认宏
    auto pick = [](const char* env, const std::map<std::string, std::string>& j, const char* key,
                   const char* def, bool& explicit_flag) {
        if (env && env[0] != '\0') { explicit_flag = true; return std::string(env); }
        auto it = j.find(key);
        if (it != j.end()) { explicit_flag = true; return it->second; }
        return std::string(def);
    };
    bool f1 = false, f2 = false, f3 = false;
    cfg.orig_dll = pick(std::getenv("CSKF_ORIG_DLL"), jcfg.str, "orig_dll", CSKF_ORIG_DLL_DEFAULT, f1);
    cfg.export_name = pick(std::getenv("CSKF_EXPORT_NAME"), jcfg.str, "export_name", CSKF_EXPORT_NAME_DEFAULT, f2);
    cfg.dll_name = pick(std::getenv("CSKF_DLL_NAME"), jcfg.str, "dll_name", CSKF_DLL_NAME_DEFAULT, f3);
    cfg.explicit_values = (f1 || f2 || f3);
    if (!cli_level.empty()) cfg.log_level = cli_level;
    else {
        const char* env_level = std::getenv("CSKF_LOG_LEVEL");
        auto it = jcfg.str.find("log_level");
        if (env_level && env_level[0] != '\0') cfg.log_level = env_level;
        else if (it != jcfg.str.end()) cfg.log_level = it->second;
        else cfg.log_level = CSKF_LOG_LEVEL_DEFAULT;
    }
    if (!valid_export_name(cfg.export_name) ||
        (cfg.log_level != "DEBUG" && cfg.log_level != "INFO" &&
         cfg.log_level != "WARN" && cfg.log_level != "ERROR")) {
        emit_log("ERROR", "fatal", 1, "export_name or log_level invalid",
                 err_code("E_ARG", "invalid export_name or log_level"));
        return 1;
    }
    if (!valid_module_name(cfg.orig_dll) || !valid_module_name(cfg.dll_name)) {
        emit_log("ERROR", "fatal", 3, "module name has path separators, dots or unresolved placeholders",
                 err_code("E_VERIFY", "invalid ORIG_DLL or DLL_NAME"));
        return 3;
    }
    if (ascii_lower(cfg.orig_dll) == ascii_lower(cfg.dll_name)) {
        emit_log("ERROR", "fatal", 1, "ORIG_DLL equals DLL_NAME: recursive forwarder rejected",
                 err_code("E_ARG", "forwarder recursion"));
        return 1;
    }
    g_log_level = level_value(cfg.log_level.c_str());
    emit_log("INFO", "config.loaded", 0,
             "config loaded: orig=" + cfg.orig_dll + " export=" + cfg.export_name +
                 " dll=" + cfg.dll_name + " log_level=" + cfg.log_level);
    if (cfg.unknown_fields > 0) {
        emit_log("WARN", "config.unknown", 0,
                 "config: " + std::to_string(cfg.unknown_fields) + " unknown field(s) ignored");
    }
    return 0;
}

// 自备原 DLL 的演示原型：int WINAPI CskfDemoEntry(void)，签名必须与 <ORIG_DLL> 一致。
typedef int (WINAPI *CskfDemoEntryFn)(void);

int run_forward_check(const Config& cfg) {
    if (!cfg.explicit_values) {
        emit_log("ERROR", "forward.check", 1,
                 "ORIG_DLL/EXPORT_NAME/DLL_NAME only from compile-time defaults; set CSKF_* or config",
                 err_code("E_ARG", "placeholder defaults only"));
        return 1;
    }
    const char* env_path = env_or("CSKF_ORIG_DLL_PATH", "");
    std::wstring wpath;
    if (!utf8_to_wide(std::string(env_path), wpath) || wpath.size() > kMaxPathChars) {
        emit_log("ERROR", "forward.check", 1, "CSKF_ORIG_DLL_PATH not set or invalid",
                 err_code("E_NOT_FOUND", "missing original DLL path"));
        return 1;
    }
    // 只在导出函数中按全路径预加载自备原 DLL，使其进入已加载模块列表；
    // 绝不在 DllMain 中调用 LoadLibraryExW，否则加载器锁内递归可能死锁。
    HANDLE h = LoadLibraryExW(wpath.c_str(), nullptr, 0);
    if (!h) {
        const DWORD e = GetLastError();  // 126=MOD_NOT_FOUND、193=BAD_EXE_FORMAT、5=ACCESS_DENIED
        const int rc = (e == ERROR_ACCESS_DENIED) ? 4 :
                       (e == ERROR_BAD_EXE_FORMAT) ? 3 :
                       (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND || e == ERROR_MOD_NOT_FOUND) ? 1 : 2;
        const char* code = (rc == 4) ? "E_PERM" : (rc == 3) ? "E_VERIFY" : (rc == 1) ? "E_NOT_FOUND" : "E_INTERNAL";
        emit_log("ERROR", "forward.load_fail", rc, "LoadLibraryExW failed for CSKF_ORIG_DLL_PATH",
                 err_code(code, "win32=" + std::to_string(e)));
        return rc;
    }
    FARPROC proc = GetProcAddress(h, cfg.export_name.c_str());  // 缺导出时常返回 ERROR_PROC_NOT_FOUND(127)
    if (!proc) {
        emit_log("ERROR", "forward.proc_fail", 1, "GetProcAddress failed on original DLL",
                 err_code("E_NOT_FOUND", "win32=" + std::to_string(GetLastError())));
        FreeLibrary(h);
        return 1;
    }
    const int demo_rc = reinterpret_cast<CskfDemoEntryFn>(proc)();
    emit_log(demo_rc == 0 ? "INFO" : "ERROR", "forward.invoke", demo_rc == 0 ? 0 : 2,
             "invoked original DLL export: " + cfg.export_name);
    FreeLibrary(h);  // 仅减少本函数增加的引用；加载器转发解析产生的引用不受影响
    return demo_rc == 0 ? 0 : 2;
}
}  // namespace

#ifndef CSKF_CLI_TOOL
// DllMain 只做无害记录，持有加载器锁期间不做任何可能递归加载的操作。
BOOL WINAPI DllMain(HINSTANCE hModule, DWORD reason, LPVOID reserved) {
    const char* env_level = std::getenv("CSKF_LOG_LEVEL");
    if (env_level && env_level[0] != '\0' &&
        (std::strcmp(env_level, "DEBUG") == 0 || std::strcmp(env_level, "INFO") == 0 ||
         std::strcmp(env_level, "WARN") == 0 || std::strcmp(env_level, "ERROR") == 0)) {
        g_log_level = level_value(env_level);
    }
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(hModule);  // 不需要每线程通知，降低加载器锁争用
        emit_log("INFO", "dll.attach", 0, "proxy DLL attached; no payload in DllMain");
    } else if (reason == DLL_PROCESS_DETACH && reserved == nullptr) {
        // reserved != nullptr 表示进程终止，CRT/堆可能已不可靠，跳过日志
        emit_log("INFO", "dll.detach", 0, "proxy DLL detached");
    }
    return TRUE;
}

// 宿主显式调用的导出：不使用 __declspec(dllexport)，导出统一由 .def 或 pragma 声明。
extern "C" int WINAPI CskfProxySelfCheck(void) {
    Config cfg;
    const int rc = load_config(std::string(), std::string(), cfg);
    return (rc != 0) ? rc : run_forward_check(cfg);
}
#else
// ---------------- CLI 自检模式（/DCSKF_CLI_TOOL=1）：纯文本校验，不加载任何 DLL ----------------
namespace {
std::string trim(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && (s[a] == ' ' || s[a] == '\t' || s[a] == '\r')) ++a;
    while (b > a && (s[b - 1] == ' ' || s[b - 1] == '\t' || s[b - 1] == '\r')) --b;
    return s.substr(a, b - a);
}
std::string strip_def_comment(const std::string& line) {
    size_t p = line.find(';');
    return (p == std::string::npos) ? line : line.substr(0, p);
}
bool clean_forward_text(const std::string& s) {
    // 转发名不得含路径分隔符、盘符冒号或未解析的 <...> 占位符
    return s.find('<') == std::string::npos && s.find('>') == std::string::npos &&
           s.find('/') == std::string::npos && s.find('\\') == std::string::npos &&
           s.find(':') == std::string::npos;
}

bool check_def_text(const std::string& text, const Config& cfg, std::string& reason) {
    const std::string want = cfg.export_name + "=" + cfg.orig_dll + "." + cfg.export_name;
    bool in_exports = false, found = false;
    size_t pos = 0, line_no = 0;
    while (pos <= text.size()) {
        size_t nl = text.find('\n', pos);
        if (nl == std::string::npos) nl = text.size();
        // 先去掉 ; 注释再检查占位符：注释里允许写 <ORIG_DLL> 等说明文字
        std::string line = trim(strip_def_comment(text.substr(pos, nl - pos)));
        ++line_no;
        if (line.find('<') != std::string::npos || line.find('>') != std::string::npos) {
            reason = "def line " + std::to_string(line_no) + " contains unresolved <...> placeholders";
            return false;
        }
        const std::string low = ascii_lower(line);
        if (!in_exports) {
            if (low == "exports" || low.compare(0, 8, "exports ") == 0) in_exports = true;
        } else if (!line.empty()) {
            // 允许尾部 @ordinal [NONAME] [PRIVATE] [DATA]，并忽略 = 两侧空格
            size_t at = line.find('@');
            std::string lhs = (at == std::string::npos) ? line : trim(line.substr(0, at));
            for (size_t i = 0; i < lhs.size();) {
                if (lhs[i] == ' ' || lhs[i] == '\t') lhs.erase(i, 1);
                else ++i;
            }
            if (!clean_forward_text(lhs)) { reason = "def line " + std::to_string(line_no) + " has path separators"; return false; }
            if (lhs.find('=') != std::string::npos && lhs == want) found = true;
        }
        if (nl == text.size()) break;
        pos = nl + 1;
    }
    if (!in_exports) { reason = "EXPORTS section not found"; return false; }
    if (!found) { reason = "forwarder line not found: " + want; return false; }
    return true;
}

bool check_pragma_text(const std::string& text, const Config& cfg, std::string& reason) {
    const std::string needle = "#pragma comment(linker, \"/export:";
    const std::string want = "=" + cfg.orig_dll + "." + cfg.export_name;
    size_t pos = text.find(needle);
    while (pos != std::string::npos) {
        const size_t q = text.find('"', pos + needle.size());
        if (q == std::string::npos) break;
        std::string opt = text.substr(pos + needle.size(), q - (pos + needle.size()));
        // 去掉前导空白后核对导出名，其余部分不得含占位符或路径分隔符
        size_t lead = 0;
        while (lead < opt.size() && (opt[lead] == ' ' || opt[lead] == '\t')) ++lead;
        std::string body = opt.substr(lead);
        if (!clean_forward_text(body)) {
            reason = "pragma export option contains placeholders or path separators"; return false;
        }
        if (body.find(want) != std::string::npos &&
            body.compare(0, cfg.export_name.size(), cfg.export_name) == 0) return true;
        pos = text.find(needle, q + 1);
    }
    reason = "matching /export pragma not found: " + cfg.export_name + want;
    return false;
}

int run_selftest(const std::string& def_path, const std::string& cpp_path, Config& cfg) {
    emit_log("INFO", "selftest.begin", 0,
             "selftest start: orig=" + cfg.orig_dll + " export=" + cfg.export_name + " dll=" + cfg.dll_name);
    const size_t kMaxTextBytes = 1024u * 1024u;
    DWORD winerr = 0;
    std::string def_text, cpp_text;
    const FileResult dr = read_file_limited(def_path, kMaxTextBytes, def_text, winerr);
    const int file_rc = (dr == FileResult::AccessDenied) ? 4 : 1;
    if (dr != FileResult::Ok) {
        emit_log("ERROR", "selftest.def", file_rc, "cannot read .def file",
                 err_code((file_rc == 4) ? "E_PERM" : "E_NOT_FOUND", "win32=" + std::to_string(winerr)));
        return file_rc;
    }
    std::string reason;
    if (!check_def_text(def_text, cfg, reason)) {
        emit_log("ERROR", "selftest.def", 1, "def check failed: " + reason, err_code("E_ARG", reason));
        return 1;
    }
    emit_log("INFO", "selftest.def", 0, "def forwarder matched: " + cfg.export_name + "=" + cfg.orig_dll + "." + cfg.export_name);
    const FileResult cr = read_file_limited(cpp_path, kMaxTextBytes, cpp_text, winerr);
    const int cpp_rc = (cr == FileResult::AccessDenied) ? 4 : 1;
    if (cr != FileResult::Ok) {
        emit_log("ERROR", "selftest.pragma", cpp_rc, "cannot read .cpp file",
                 err_code((cpp_rc == 4) ? "E_PERM" : "E_NOT_FOUND", "win32=" + std::to_string(winerr)));
        return cpp_rc;
    }
    if (!check_pragma_text(cpp_text, cfg, reason)) {
        emit_log("ERROR", "selftest.pragma", 1, "pragma check failed: " + reason, err_code("E_ARG", reason));
        return 1;
    }
    emit_log("INFO", "selftest.pragma", 0,
             "pragma forwarder matched: /export:" + cfg.export_name + "=" + cfg.orig_dll + "." + cfg.export_name);
    const std::string sample = json_escape("selftest line check");  // 单行与转义自检
    if (sample.find('\n') != std::string::npos || sample.find('\0') != std::string::npos) {
        emit_log("ERROR", "selftest.log", 3, "log escaping check failed", err_code("E_VERIFY", "log format"));
        return 3;
    }
    emit_log("INFO", "selftest.log", 0, "log line format check passed", "", static_cast<int>(sample.size()));
    emit_log("INFO", "selftest.ok", 0,
             "selftest passed: no unresolved placeholders, no recursion, no path separators in forwarder");
    return 0;
}

void print_usage() {
    std::printf("proxy_check (R-C2X-44) - offline text/config check only, loads no DLL\n"
        "Usage: proxy_check [--def <file>] [--cpp <file>] [--config <file>] "
        "[--log-level <LEVEL>] [--selftest] [--help]\n"
        "Env: CSKF_ORIG_DLL, CSKF_EXPORT_NAME, CSKF_DLL_NAME, CSKF_CONFIG, CSKF_LOG_LEVEL\n"
        "Exit: 0 OK | 1 ARG/NOT_FOUND | 2 INTERNAL | 3 JSON/VERIFY | 4 PERM\n");
}
}  // namespace

int wmain(int argc, wchar_t** argv) {
    bool selftest = false;
    std::string cli_def = "./cskf-proxy.def", cli_cpp = "./proxy.cpp", cli_config, cli_level;
    for (int i = 1; i < argc; ++i) {
        const std::string arg = wide_to_utf8(argv[i]);
        if (arg == "--help" || arg == "-h") { print_usage(); return 0; }
        if (arg == "--selftest") { selftest = true; continue; }
        std::string name = arg, value;
        const size_t eq = arg.find('=');
        if (eq != std::string::npos) { name = arg.substr(0, eq); value = arg.substr(eq + 1); }
        const bool known = (name == "--def" || name == "--cpp" || name == "--config" || name == "--log-level");
        if (!known) {
            emit_log("ERROR", "fatal", 1, "unknown argument: " + name, err_code("E_ARG", "unknown argument"));
            return 1;
        }
        if (eq == std::string::npos) {
            if (i + 1 >= argc) {
                emit_log("ERROR", "fatal", 1, "missing value for " + name, err_code("E_ARG", "missing value"));
                return 1;
            }
            value = wide_to_utf8(argv[++i]);
        }
        if (value.empty() || value.size() > kMaxPathChars) {
            emit_log("ERROR", "fatal", 1, "empty or too long value for " + name, err_code("E_ARG", "invalid value"));
            return 1;
        }
        if (name == "--def") cli_def = value;
        else if (name == "--cpp") cli_cpp = value;
        else if (name == "--config") cli_config = value;
        else cli_level = value;
    }
    if (!selftest) {
        emit_log("ERROR", "fatal", 1, "--selftest is required in CLI mode", err_code("E_ARG", "missing --selftest"));
        return 1;
    }
    Config cfg;
    const int rc = load_config(cli_config, cli_level, cfg);
    return (rc != 0) ? rc : run_selftest(cli_def, cli_cpp, cfg);
}
#endif
```
条件：仅在已授权隔离测试虚拟机使用；`<ORIG_DLL>`、`<EXPORT_NAME>`、`<DLL_NAME>` 全部替换为自建名称且位数与 `<HOST_EXE>` 一致，三名不得重复，`DllMain` 不执行载荷；`--selftest` 只做离线文本与配置校验，不加载任何 DLL。
检测/噪声：代理 DLL 首次加载产生 Sysmon 7（`Image`=宿主、`ImageLoaded`=`<DLL_PATH>`、`Hashes`/`Signed`/`SignatureStatus` 与 `<ORIG_DLL>` 基线不同），转发解析 `<ORIG_DLL>` 时再产生一条同 `ProcessGuid` 的 Sysmon 7；`DllMain` 的 `dll.attach` 与自检日志写到继承的 `stderr`，属于程序自产记录。具体观测见「对应检测观测」。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS /LD /DCSKF_NO_PRAGMA_EXPORTS /DEF:cskf-proxy.def proxy.cpp kernel32.lib`（使用 `.def` 方式）或 `cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS /LD proxy.cpp kernel32.lib`（使用 pragma 方式，不传 `/DEF`）；自检工具 `cl /nologo /EHsc /std:c++17 /utf-8 /W3 /DCSKF_CLI_TOOL=1 proxy.cpp kernel32.lib` 后运行 `proxy.exe --selftest --def cskf-proxy.def --cpp proxy.cpp`；依赖 MSVC 19.3x 及以上（VS 2022 17.x 工具集）、Windows SDK 10.0.22621；输出 DLL/EXE/`.obj`/`.lib` 不提交。

## 代码单元：`.def` 转发定义文件

下面一个代码块是完整的 `cskf-proxy.def`，把 `<EXPORT_NAME>` 声明为指向 `<ORIG_DLL>` 的转发导出，同时导出本地自检函数；把示例名替换成自建名称后传给 `link /DEF` 或 `cl /LD /DEF`。

```def
; cskf-proxy.def — R-C2X-44 代理 DLL 导出定义
; 把 cskf-proxy 换成 <DLL_NAME>（不带 .dll），cskf-orig 换成 <ORIG_DLL>（不带 .dll、不带路径与点号），
; CskfDemoEntry 换成 <EXPORT_NAME>（须与自备原 DLL 的导出名和签名一致）。
; 注释以 ; 开头；.def 不支持 #ifdef 等预处理指令，不同构建配置需各自维护 .def。
LIBRARY cskf-proxy

EXPORTS
    ; 核心转发行：EXPORTS <EXPORT_NAME>=<ORIG_DLL>.<EXPORT_NAME>
    ; 右栏是写入导出表的转发字符串，代理 DLL 不需要 CskfDemoEntry 的函数体；
    ; @1 给代理导出指定序号，若宿主按序号导入则序号须与原 DLL 一致；
    ; 不需要序号时删去 @1，链接器自动分配。
    CskfDemoEntry = cskf-orig.CskfDemoEntry @1

    ; 目标按序号导出的写法（取消注释并按需替换 1 为目标序号）：
    ; CskfDemoEntry = cskf-orig.#1
    ; 仅按序号导出、不向导出表写名称时追加 NONAME：
    ; CskfDemoEntry = cskf-orig.CskfDemoEntry @1 NONAME

    ; 本地自检函数，由宿主通过 GetProcAddress("CskfProxySelfCheck") 显式调用；
    ; x64 下 extern "C" 无名称修饰，因此无需写修饰名。
    CskfProxySelfCheck @2
```
条件：仅在隔离靶场使用自建 DLL 名称；`<ORIG_DLL>` 不得与 `<DLL_NAME>` 同名，转发目标不得夹带目录分隔符或 `.dll` 扩展名；若宿主静态导入原 DLL 的多个函数，本文件须逐个补出对应的 `<Func>=<ORIG_DLL>.<Func>` 行，否则宿主启动报缺少入口点。
检测/噪声：`dumpbin /exports <DLL_PATH>` 可见转发条目（左栏导出名、`= cskf-orig.CskfDemoEntry` 转发字符串与序号）；`dumpbin /imports <HOST_EXE>` 显示宿主仍只导入 `<DLL_NAME>`，转发解析发生在加载期而非链接期。`.def` 本身不产生运行时事件。
构建：`link /nologo /DLL /DEF:cskf-proxy.def /OUT:cskf-proxy.dll proxy.obj kernel32.lib`（`/DEF` 指定模块定义文件，配合 `cl /c /std:c++17 proxy.cpp` 生成 `proxy.obj`；也可直接用 `cl /LD /DEF:cskf-proxy.def /DCSKF_NO_PRAGMA_EXPORTS proxy.cpp kernel32.lib`）；依赖 MSVC 19.3x 与 Windows SDK 10.0.22621。

## 代码单元：`#pragma comment(linker, ...)` 等价转发片段

下面一个代码片段展示不依赖 `.def` 时的等价写法，与完整源码中的 pragma 段一致，使用 `CSKF_NO_PRAGMA_EXPORTS` 与 `.def` 构建互斥。

```cpp
// 与 .def 中 EXPORTS <EXPORT_NAME>=<ORIG_DLL>.<EXPORT_NAME> 等价的 pragma 写法。
// 编译器把 /export 选项写入 .obj 的 drectve 节，link.exe 在链接时读取，
// 因此 cl /LD 不传 /DEF 也能生成转发导出；宏必须是字符串字面量。
#ifndef CSKF_NO_PRAGMA_EXPORTS
#define CSKF_PSTR2(x) #x
#define CSKF_PSTR(x) CSKF_PSTR2(x)
// 替换 CSKF_EXPORT_NAME_DEFAULT 与 CSKF_ORIG_DLL_DEFAULT 为自建名称；
// 目标不含路径与 .dll 扩展名，且不得指回 <DLL_NAME>。
#pragma comment(linker, "/export:" CSKF_EXPORT_NAME_DEFAULT "=" CSKF_ORIG_DLL_DEFAULT "." CSKF_EXPORT_NAME_DEFAULT)
// 本地自检函数；,@2 指定序号，若 .def 已导出同一符号必须定义 CSKF_NO_PRAGMA_EXPORTS
#pragma comment(linker, "/export:CskfProxySelfCheck,@2")
#endif
```
条件：仅用于自备 DLL 且不与 `/DEF` 同时导出同名符号，避免 `LNK4197` 重复导出；官方 `/EXPORT` 语法行未列出 `=` 转发形式，若所用 MSVC 工具集不接受该 pragma 则退回 `.def` 构建，写卡时未在本机编译核对。
检测/噪声：编译链接成功本身不产生主机遥测；生成 DLL 后用 `dumpbin /exports` 核对转发字符串，加载后的 Sysmon 7 与 `.def` 构建一致。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /LD /DCSKF_EXPORT_NAME_DEFAULT=\"CskfDemoEntry\" /DCSKF_ORIG_DLL_DEFAULT=\"cskf-orig\" proxy.cpp kernel32.lib`（不要同时传 `/DEF`；依赖 MSVC 19.3x、Windows SDK 10.0.22621）。

## 预期行为与失败分支

正常链路：自备宿主按模块名加载 `<DLL_NAME>` → 加载器映射代理并执行代理 `DllMain(DLL_PROCESS_ATTACH)`（`dll.attach`，仅无害记录）→ 宿主解析 `<EXPORT_NAME>` 时加载器读到转发字符串 `<ORIG_DLL>.<EXPORT_NAME>` → 按标准搜索顺序加载 `<ORIG_DLL>` 并执行其 `DllMain` → 在 `<ORIG_DLL>` 导出表取 `<EXPORT_NAME>` 地址交给宿主调用（原 DLL 的演示动作）→ 宿主显式调用 `CskfProxySelfCheck` 时，按四层配置合并校验名称、按全路径预加载 `<ORIG_DLL>`、`GetProcAddress` 并调用同签名函数，成功后返回 0。

| 情况 | 程序/加载器行为 | 退出码 | 短码与日志 |
| --- | --- | --- | --- |
| 转发目标正常且签名与基线不同 | 同一宿主进程出现两条 Sysmon 7：先 `<DLL_NAME>`（代理，未签或自签），后 `<ORIG_DLL>`（转发解析）；`dumpbin /exports` 显示转发字符串 | 0 | `E_OK`（`dll.attach`、`forward.invoke`） |
| `<ORIG_DLL>` 不在搜索路径 | 转发解析失败；宿主隐式导入启动失败或 `LoadLibraryW` 返回 `NULL`，`GetLastError` 常见 `ERROR_MOD_NOT_FOUND`(126)、`ERROR_FILE_NOT_FOUND`(2)；代理 `DllMain` 已先执行 | 宿主侧失败 | `E_NOT_FOUND`（`forward.load_fail`） |
| 目标存在但缺 `<EXPORT_NAME>` | `GetProcAddress` 返回 `NULL`，`GetLastError` 常见 `ERROR_PROC_NOT_FOUND`(127)；宿主启动报找不到入口点 | 1 | `E_NOT_FOUND`（`forward.proc_fail`） |
| `<ORIG_DLL>` 与 `<DLL_NAME>` 同名或互指 | `--selftest` 与 `load_config` 直接拒绝同名；若构建出互指 DLL，加载器在加载器锁内递归加载，可能挂起或报 `STATUS_DLL_NOT_FOUND` | 1 或宿主挂起 | `E_ARG`（`fatal`）；互指需按快照回滚 |
| 位数不符或文件不是有效 PE | `LoadLibraryExW` 返回 `NULL`，`GetLastError`=`ERROR_BAD_EXE_FORMAT`(193)；加载器不产生有效转发解析 | 3 | `E_VERIFY`（`forward.load_fail`） |
| 文件读取被拒 | `ERROR_ACCESS_DENIED`(5) | 4 | `E_PERM`（`fatal`/`forward.load_fail`） |
| 导出函数签名与 `<ORIG_DLL>` 不一致 | 链接与加载均不报错；调用时寄存器/栈参数错位，宿主可能崩溃或得到错误返回值 | 取决于宿主 | 无可靠自检，靠 `dumpbin /exports` 与原型人工核对 |
| 代理 DLL 无原签名或签名失效 | `Get-AuthenticodeSignature` 状态与基线不同，`WinVerifyTrust` 非 0；Sysmon 7 `Signed`/`SignatureStatus`/`Hashes` 不一致；启用代码完整性策略时可能被拒加载 | 取决于策略 | 见「对应检测观测」 |
| `.def` 与 pragma 同时声明同一导出 | 链接器报重复导出（典型 `LNK4197`）或导出表冲突 | 构建失败 | 用 `CSKF_NO_PRAGMA_EXPORTS` 二选一 |
| JSON 配置语法/编码/类型错误 | 空文件、BOM、非 UTF-8、超 1 MiB、重复键、顶层非对象、尾随内容归 `E_JSON`；字段类型不符归 `E_VERIFY`；未知字段忽略并计数告警 | 3 | `E_JSON`/`E_VERIFY`（`fatal`） |
| 显式 `--config`/`--def`/`--cpp` 不存在 | 校验阶段退出，不加载 DLL | 1 | `E_ARG`（`fatal`） |
| `--selftest` 发现占位符残留、转发文本不匹配或含路径分隔符 | 逐项输出 `selftest.def`/`selftest.pragma` 错误后退出，不加载 DLL | 1 | `E_ARG` |
| 日志级别过滤 | 低于 `<LOG_LEVEL>` 的事件不输出；`--log-level ERROR` 时成功自检在 `stderr` 无输出但退出码仍为 0 | — | — |

## 对应检测观测

以下事件与字段按 Microsoft Learn、Sysinternals Sysmon 文档与库内检测资料整理；本卡只做静态撰写与核对，未在隔离靶场采集真实 Sysmon/EDR 事件，命中条件与阈值需在靶场核对后回填。库内真实相对材料：[宿主清单与触发点（D07）](宿主清单与触发点.md)（第 4 节转发代理行、第 5 节 Sysmon 配置与判读）、[Windows 端点攻防代码卡 README](../README.md)（R-C2X-44 规划行）、[Sysmon 7_image_load/include_suspicious_location.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_suspicious_location.xml)（`T1574.001` 路径规则）、[Windows 审计与 Sysmon：检测映射](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[公共约定（D02）](../../../../../项目文档/代码卡组装/公共约定.md)、[数据契约](../../../../../项目文档/数据契约.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)。白加黑专用的「模块加载树 + 导出转发 + 签名校验组合」检测映射尚未入库，写卡时回填。

- **Sysmon 事件 ID 7（ImageLoad）模块加载树与签名不一致**：默认关闭，需显式启用 `ImageLoad` 并按宿主进程过滤。字段 `Image`（加载者，即 `<HOST_EXE>`）、`ImageLoaded`、`ProcessGuid`、`Hashes`、`Signed`、`Signature`、`SignatureStatus`、`OriginalFileName`。代理加载时 `ImageLoaded` 指向非预期目录中的 `<DLL_PATH>`（与 `<ORIG_DLL>` 基线目录不同、同名或同导出集），`Hashes`/`Signed`/`SignatureStatus` 与基线不一致；转发解析 `<ORIG_DLL>` 时同一 `ProcessGuid` 再出现一条模块加载，形成「宿主 → 代理 → 原 DLL」的加载树。签名字段异步生成，可能出现 `Unavailable`，须与 `Hashes` 及后续事件关联。D07 第 4 节给出的判据与此一致。
- **非预期目录同名 DLL**：库内 `7_image_load/include_suspicious_location.xml` 对 `\appdata\`、`\temp\`、`Downloads`、`Public`、`C:\ProgramData\`、网络共享等位置标注 `technique_id=T1574.001,technique_name=DLL`，可作为「模块加载树出现非预期目录同名 DLL」的可迁移规则起点；本卡自建测试目录若在过滤名单外，须在靶场按 D07 第 5.1 节临时配置 `ImageLoad` 包含规则采集，不把该宽松配置用于生产。
- **导出转发解析观测**：Sysmon 标准事件不直接给出「转发字符串」字段；可用 `dumpbin /exports <DLL_PATH>` 静态确认 `= <ORIG_DLL>.<EXPORT_NAME>` 转发条目，再在动态侧用同一 `ProcessGuid` 的两条 Sysmon 7 顺序与 `GetProcAddress` 调用链（具备 ETW/EDR 用户态钩子的产品可见 `LdrpResolveForwarder` 相关栈）判读。若只有代理加载而缺少目标 DLL 加载，对应「目标不在搜索路径」失败分支。
- **签名校验失败**：`Get-AuthenticodeSignature -FilePath <DLL_PATH> | Format-List Status,StatusMessage,SignerCertificate` 与 `WinVerifyTrust`（返回 0 才受信）用于核对签名状态；代理 DLL 未签或仅自签且测试根不受信时状态与 `<HOST_EXE>` 或 `<ORIG_DLL>` 基线不同，`SignatureStatus` 在 Sysmon 7 中同步体现。启用 WDAC/AppLocker 的环境还可能记录代码完整性策略拒绝事件（`Microsoft-Windows-CodeIntegrity/Operational`），此项写卡时回填。
- **关联事件与噪声**：Sysmon 1（`Image`=`<HOST_EXE>`、`CommandLine`、`ParentImage`、`Hashes`）、Security 4688（`New Process Name`、`Creator Process Name`、`Process Command Line`，命令行需开启审核策略）、Sysmon 11（代理 DLL 落地与哈希），服务或计划任务宿主另见 D07 第 3.3/4 节。代理 `DllMain` 的 `dll.attach` 日志写到继承的 `stderr`，不是系统遥测；宿主本身按模块名加载测试 DLL 属于高频正常行为，单条 Sysmon 7 不构成结论。
- **ATT&CK 关联 ID**：`T1574.001`（Hijack Execution Flow: DLL Search Order Hijacking，对应非预期目录同名 DLL 与搜索顺序命中）、`T1574.002`（Hijack Execution Flow: DLL Side-Loading，对应自备合法宿主加载代理并转发执行）；`T1574` 父技术为 Hijack Execution Flow。库内 `7_image_load/include_suspicious_location.xml` 已标 `T1574.001`，`T1574.002` 的专用检测映射未入库，写卡时回填；ATT&CK 官方条目页与版本在靶场核对后回填。

## 清理与回滚

- 结束测试宿主进程：只结束已确认的自建测试进程，例如 `Stop-Process -Name <HOST_EXE>` 或 `taskkill /IM <HOST_EXE>`（按实际自建进程名核对），不要按通用系统进程名批量结束；加载中的 DLL 被文件映射占用，需进程退出后才能删除。若发生互指递归挂起，先结束宿主进程树，必要时直接恢复快照。
- 删除测试文件与编译产物：删除隔离测试目录中的 `<DLL_NAME>`、`<ORIG_DLL>` 副本、`<HOST_EXE>`、`cskf.json`、`cskf-proxy.def`、`proxy.cpp` 的本地构建副本及生成的 `.dll`/`.exe`/`.obj`/`.lib`/`.exp` 与重定向的 `stderr` 日志；仓库中只保留本卡 Markdown，不提交二进制。
- 恢复目录与签名环境：把原 `<ORIG_DLL>` 恢复到基线目录与权限；如为测试安装过自签根证书，仅删除主题与指纹已记录的测试证书；核对 PATH、App Paths、`.local` 与清单无测试残留（命令与复验步骤见 D07 第 5.3 节）。
- 清理环境变量与观测配置：`CSKF_ORIG_DLL`、`CSKF_EXPORT_NAME`、`CSKF_DLL_NAME`、`CSKF_ORIG_DLL_PATH`、`CSKF_CONFIG`、`CSKF_LOG_LEVEL` 只在测试 shell 临时设置，用 `Remove-Item Env:CSKF_*`（PowerShell）或 `unset`（Bash）清除；若临时调整过 Sysmon 配置，用备份配置 `sysmon -c <备份配置>` 恢复并删除 evtx 副本，或直接恢复测试前快照。
- 复验：`dumpbin /imports <HOST_EXE>`、`dumpbin /exports <ORIG_DLL>` 与基线一致；重新启动 `<HOST_EXE>` 不再出现代理 DLL 与转发解析的 Sysmon 7 事件；`Get-AuthenticodeSignature` 签名状态回到基线。

## 来源与许可

### 库内文件

- [宿主清单与触发点（R-C2X-D07）](宿主清单与触发点.md)：宿主选择、转发代理触发行、Sysmon 7 字段与清理复验；取得日期 2026-12-22。
- [Windows 端点攻防代码卡 README](../README.md)：R-C2X-44 规划行与依赖顺序；取得日期 2026-12-22。
- [代码卡组装公共约定（R-C2X-D02）](../../../../../项目文档/代码卡组装/公共约定.md)：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线；取得日期 2026-12-22。
- [数据契约](../../../../../项目文档/数据契约.md)、[写作规范](../../../../../项目文档/写作规范.md)：代码卡格式、卡头字段与详尽注释要求；取得日期 2026-12-22。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：清单行 R-C2X-44；取得日期 2026-12-22。
- [Sysmon 7_image_load/include_suspicious_location.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_suspicious_location.xml)（olafhartong 模块化 Sysmon 配置，`T1574.001` 路径规则）、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 审计与 Sysmon：检测映射](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)：检测字段与规则出处；取得日期 2026-12-22。

### 官方文档与标准（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 核对内容 |
| --- | --- | --- | --- | --- |
| EXPORTS（Module-Definition Files） | Microsoft | <https://learn.microsoft.com/en-us/cpp/build/reference/exports?view=msvc-180> | MSVC 文档（view=msvc-180） | `entryname[=internal_name\|other_module.exported_name] [@ordinal [NONAME]]` 语法、序号转发 `.#42`、`NONAME`、`PRIVATE`/`DATA`、C++ 名称修饰、四种导出方式优先级 |
| /EXPORT (Exports a Function) | Microsoft | <https://learn.microsoft.com/en-us/cpp/build/reference/export-exports-a-function?view=msvc-180> | MSVC 文档（view=msvc-180） | `/EXPORT` 语法与 `#pragma comment(linker, "/export:...")` 用途、不同构建配置的未修饰名导出 |
| Module-Definition (.Def) Files | Microsoft | <https://learn.microsoft.com/en-us/cpp/build/reference/module-definition-dot-def-files?view=msvc-180> | MSVC 文档（view=msvc-180） | `.def` 与 `/DEF` 的关系、可用语句 |
| Dynamic-link library search order | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-search-order> | Windows Win32 文档 | 安全搜索模式标准顺序、已加载模块列表优先、KnownDLLs、依赖 DLL 按模块名搜索、App Paths 不参与 DLL 搜索 |
| Dynamic-link library redirection | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-redirection> | Windows Win32 文档 | `.local` 文件/目录重定向与清单交互（见 D07 第 6 节核对记录） |
| Sysmon | Microsoft Sysinternals | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | v15.31 | 事件 7 默认禁用、签名异步生成、`Microsoft-Windows-Sysmon/Operational`、UTC 时间戳 |
| Sysmon events | Microsoft | <https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | Windows 安全文档 | 事件 7 Image Load、1 ProcessCreate、11 FileCreate 的适用范围与数据量说明 |
| Get-AuthenticodeSignature | Microsoft | <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.security/get-authenticodesignature> | PowerShell 文档 | 嵌入签名与目录签名优先级、未签名文件字段为空 |
| WinVerifyTrust | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/wintrust/nf-wintrust-winverifytrust> | Windows Win32 文档 | 仅返回 0 表示受信，`WINTRUST_ACTION_GENERIC_VERIFY_V2` |
| MITRE ATT&CK：T1574.001 / T1574.002 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1574/001/> ；<https://attack.mitre.org/techniques/T1574/002/> | 版本与页面最后修改日期写卡时回填 | Hijack Execution Flow: DLL Search Order Hijacking / DLL Side-Loading 编号与描述 |

未核实事项：本卡未执行编译、运行与靶场采集，`.def` 与 pragma 转发构建的实际链接器输出、`--selftest` 运行结果、Sysmon 7 完整字段取值、`T1574.002` 专用检测映射与 ATT&CK 条目版本均未实测或未入库，写卡时回填；`<ORIG_DLL>`、`<EXPORT_NAME>`、`<DLL_NAME>` 在 D02 第 2 节与 D18 术语表的登记由维护者同步。

### 许可

本文与所附源码、配置为项目原创内容，采用 MIT 许可（项目补写，取得日期 2026-12-22）。文中引用的 Microsoft 产品名称、链接器选项、API 名称、事件编号与 URL 归 Microsoft 所有，MITRE ATT&CK 编号归 The MITRE Corporation 所有，olafhartong 模块化 Sysmon 配置规则归原作者所有，仅作出处标注与事实核对；第三方文档的完整内容与使用条款以对应原始地址为准。文中不包含真实 C2 地址、凭据、密钥、主机名与真实恶意 DLL，所有文件名与配置值均为隔离靶场占位。
