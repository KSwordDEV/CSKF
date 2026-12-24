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

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS /LD /DCSKF_NO_PRAGMA_EXPORTS /DEF:cskf-proxy.def proxy.cpp kernel32.lib`（使用 `.def` 方式）或 `cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS /LD proxy.cpp kernel32.lib`（使用 pragma 方式，不传 `/DEF`）；自检工具 `cl /nologo /EHsc /std:c++17 /utf-8 /W3 /DCSKF_CLI_TOOL=1 proxy.cpp kernel32.lib` 后运行 `proxy.exe --selftest --def cskf-proxy.def --cpp proxy.cpp`；依赖 MSVC 19.3x 及以上（VS 2022 17.x 工具集）、Windows SDK 10.0.22621；输出 DLL/EXE/`.obj`/`.lib` 不提交。
构建：`link /nologo /DLL /DEF:cskf-proxy.def /OUT:cskf-proxy.dll proxy.obj kernel32.lib`（`/DEF` 指定模块定义文件，配合 `cl /c /std:c++17 proxy.cpp` 生成 `proxy.obj`；也可直接用 `cl /LD /DEF:cskf-proxy.def /DCSKF_NO_PRAGMA_EXPORTS proxy.cpp kernel32.lib`）；依赖 MSVC 19.3x 与 Windows SDK 10.0.22621。
构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /LD /DCSKF_EXPORT_NAME_DEFAULT=\"CskfDemoEntry\" /DCSKF_ORIG_DLL_DEFAULT=\"cskf-orig\" proxy.cpp kernel32.lib`（不要同时传 `/DEF`；依赖 MSVC 19.3x、Windows SDK 10.0.22621）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得对应文件：`proxy.cpp`（第 1–10 段）、`cskf-proxy.def`（第 11 段）与 `#pragma` 等价转发片段 `proxy-pragma.cpp`（第 12 段）。

### 1. proxy.cpp：文件头、编译期默认宏与 pragma 转发声明

本段给出 `proxy.cpp` 的编译前提、标准库与 Windows 头文件、五个编译期占位符默认宏，以及在未定义 `CSKF_NO_PRAGMA_EXPORTS` 且非 CLI 自检构建时写入 `.obj` 的转发导出 pragma。默认宏只保证编译通过，正式运行须由 `CSKF_*` 环境变量或 JSON 显式覆盖；对 `CSKF_ORIG_DLL_DEFAULT`/`CSKF_EXPORT_NAME_DEFAULT` 的拼接在链接期固定转发目标，运行时配置无法改变它。

```cpp
// proxy.cpp 第 1/12 段：文件头、编译期默认宏与 pragma 转发声明
// proxy.cpp — R-C2X-44：DLL 导出转发代理 DLL 骨架（C++17 / MSVC x64）
// 输入（D02 四层合并）：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；
//   DLL 无命令行层，且转发字符串在链接期固定，运行时配置不能改转发目标。
// 输出：stderr 上的 D02 JSON Lines（component=dllfwd），不落盘、不打印凭据。
// 安全边界：仅自备宿主 <HOST_EXE>、自备原 DLL <ORIG_DLL>、自建代理 <DLL_NAME>；
//   DllMain 不执行载荷；不针对第三方软件投毒。

// 目标平台设为 Win10（0x0A00）以启用 GetSystemTimePreciseAsFileTime；仅在本文件未定义时设置。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // GetSystemTimePreciseAsFileTime 需要 Win8+
#endif
// 精简 windows.h 展开内容以缩短编译时间；不影响 Win32 DLL 入口与文件 API。
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
// 禁止 windows.h 引入 min/max 宏，避免与标准库 std::min/std::max 冲突。
#ifndef NOMINMAX
#define NOMINMAX
#endif
// windows.h 提供 Win32 类型与 DLL/文件/时间 API；后续标准库分别提供 min、定宽整数、
// 时间格式化与 stderr 输出、环境变量、字符串比较、字典序字段表、字段白名单与字符串容器。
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
// 下列五个 #ifndef 均允许 /D 命令行覆盖；前三个直接参与链接期转发字符串拼接。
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
#define CSKF_LOG_LEVEL_DEFAULT "INFO"            // <LOG_LEVEL>：默认仅输出 INFO 及以上事件
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"        // <CONFIG_FILE>：可选 JSON 配置默认路径
#endif

// .def 构建时传 /DCSKF_NO_PRAGMA_EXPORTS 关闭下方 pragma，防止 /DEF 与 pragma 对同一导出
// 重复声明而触发链接器重复导出错误（典型 LNK4197）；CLI 自检构建不导出函数，同样关闭。
#if !defined(CSKF_NO_PRAGMA_EXPORTS) && !defined(CSKF_CLI_TOOL)
// 两级字符串化宏：先用 CSKF_PSTR2 展开宏值，再由 CSKF_PSTR 转成字符串字面量。
#define CSKF_PSTR2(x) #x
#define CSKF_PSTR(x) CSKF_PSTR2(x)
// 等价 .def 的 EXPORTS <EXPORT_NAME>=<ORIG_DLL>.<EXPORT_NAME>：
// 右栏是写入导出目录的转发字符串，代理内不需要 <EXPORT_NAME> 的函数实现。
// 链接器把 /export 选项写入 .obj 的 drectve 节，link.exe 随后据此生成转发条目。
#pragma comment(linker, "/export:" CSKF_EXPORT_NAME_DEFAULT "=" CSKF_ORIG_DLL_DEFAULT "." CSKF_EXPORT_NAME_DEFAULT)
// 导出本地自检函数；extern "C" 保证 x64 下符号名无修饰，/export 可直接匹配。
// ,@2 指定序号 2，与 .def 中的 CskfProxySelfCheck @2 保持一致。
#pragma comment(linker, "/export:CskfProxySelfCheck,@2")
#endif
```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，五个 `CSKF_*_DEFAULT` 可在 `cl` 命令行用 `/D` 覆盖；pragma 分支仅在不使用 `/DEF` 的构建中生效。
检测/噪声：无独立行为，随主流程（DLL 加载与 pragma 转发构建）触发；本段只有编译期声明与链接期 pragma，运行时不产生独立事件。

### 2. proxy.cpp：全局常量、时间戳、JSON 文本与日志输出工具

本段定义匿名命名空间内的组件名、配置与消息上限、日志级别枚举和全局阈值，随后实现 `utc_now_ms`、`is_valid_utf8`、`json_escape`、`one_line_truncate` 及 `level_value`、`emit_log`、`err_code`。它们只做内存计算：生成 RFC 3339 UTC 毫秒时间戳、校验 UTF-8、按 RFC 8259 转义日志文本，并把 `msg`/`err` 单行化后按字节上限截断且回退到 UTF-8 字符边界。日志按 `g_log_level` 过滤并写到 `stderr` 后立即刷新；无系统状态修改，失败分支都不会向外抛出，由调用方按日志级别或 `fatal` 处理。

```cpp
// proxy.cpp 第 2/12 段：全局常量、时间戳、JSON 文本与日志输出工具
namespace {
// 匿名命名空间：内部链接，避免污染 DLL 导出表；以下常量与函数仅本翻译单元可见。
// kComponent 固定为 D02 日志字段 component 的值；三个上限分别对应配置文件、路径与 msg 长度。
constexpr const char* kComponent = "dllfwd";
constexpr size_t kMaxConfigBytes = 1024u * 1024u;  // D02 <CONFIG_FILE> 上限 1 MiB
constexpr size_t kMaxPathChars = 260;              // D02 path 上限
constexpr size_t kMaxMsgBytes = 256;               // D02 msg 单行上限
// 对应 DEBUG/INFO/WARN/ERROR 四级；数值小于 g_log_level 的日志被 emit_log 丢弃。
enum LogLevelValue { kDebug = 0, kInfo = 1, kWarn = 2, kError = 3 };
// 全局日志过滤阈值，DllMain 按 CSKF_LOG_LEVEL 或 load_config 解析结果覆盖。
int g_log_level = kInfo;

// utc_now_ms：生成 D02 要求的 RFC 3339 UTC 毫秒时间戳（YYYY-MM-DDTHH:MM:SS.mmmZ）。
// 输入为系统 UTC 时钟，返回定长缓冲格式化后的字符串；100ns 精度的 FILETIME 转 SYSTEMTIME
// 后已是 UTC，无需时区换算；snprintf 固定在 40 字节缓冲内，无失败分支。
std::string utc_now_ms() {
    FILETIME ft; SYSTEMTIME st;  // 接收高精度 UTC 文件时间与拆分后的年月日时分秒毫秒
    GetSystemTimePreciseAsFileTime(&ft);  // UTC，100ns 精度
    FileTimeToSystemTime(&ft, &st);       // 已为 UTC，无需换算时区
    char buf[40];  // 足够容纳 24 字符时间戳与结尾 NUL
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return std::string(buf);
}

// is_valid_utf8：逐码点校验输入是否为合法 UTF-8，供配置编码校验与 json_escape 分支使用。
// 输入为字节串 s，返回 true 表示全部字节合法；返回 false 表示首字节非法、续字节缺失或错误、
// 过长编码、UTF-16 代理区码点或超出 U+10FFFF。不转换、不修改输入，也不输出原因。
bool is_valid_utf8(const std::string& s) {
    size_t i = 0;  // 按字节下标扫描完整输入
    while (i < s.size()) {
        const unsigned char c = static_cast<unsigned char>(s[i]);  // 先取首字节，按无符号处理避免高位为负
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接通过
        // 按首字节高位模式确定所需续字节数 cont 并提取码点高位；拒绝 0x80..0xBF 与 0xF8+。
        int cont = 0; uint32_t cp = 0;
        if ((c & 0xE0) == 0xC0) { cont = 1; cp = c & 0x1Fu; if (cp < 2) return false; }  // 2 字节序列：拒绝过长编码
        else if ((c & 0xF0) == 0xE0) { cont = 2; cp = c & 0x0Fu; }  // 3 字节序列
        else if ((c & 0xF8) == 0xF0) { cont = 3; cp = c & 0x07u; if (cp > 4) return false; }  // 4 字节序列：拒绝 > U+10FFFF
        else return false;
        if (i + static_cast<size_t>(cont) >= s.size()) return false;  // 余下字节不足，序列被截断
        for (int k = 1; k <= cont; ++k) {  // 逐续字节校验 10xxxxxx 并拼入低 6 位
            const unsigned char cc = static_cast<unsigned char>(s[i + k]);
            if ((cc & 0xC0) != 0x80) return false;  // 续字节高两位必须为 10
            cp = (cp << 6) | (cc & 0x3Fu);
        }
        // 3 字节序列不得短于 0x800 或落在 D800..DFFF 代理区；4 字节序列不得短于 0x10000。
        if (cont == 2 && (cp < 0x800u || (cp >= 0xD800u && cp <= 0xDFFFu))) return false;
        if (cont == 3 && (cp < 0x10000u || cp > 0x10FFFFu)) return false;
        i += static_cast<size_t>(cont) + 1;  // 前移整个码点的字节数继续扫描
    }
    return true;  // 全部字节通过校验
}

// json_escape：把 msg/err 文本转义为 JSON 字符串内容（不含外层引号）。
// 输入任意字节串，先以 is_valid_utf8 探测合法性；返回转义后的字符串，无失败分支。
// 引号、反斜杠与 C0 控制字符按 RFC 8259 转义；非法 UTF-8 的高位字节转 \u00XX 保证单行合法 JSON。
std::string json_escape(const std::string& s) {
    const bool ok = is_valid_utf8(s);  // 先判定整串是否为合法 UTF-8，决定高位字节的处理方式
    std::string out;  // 转义结果缓冲
    for (unsigned char c : s) {  // 按无符号字节遍历，避免高位字节被当作负字符
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }  // 双引号与反斜杠前加反斜杠
        else if (c == '\n') out += "\\n";  // 换行转 \n，避免破坏单行 JSON Lines
        else if (c == '\r') out += "\\r";  // 回车转 \r
        else if (c == '\t') out += "\\t";  // 制表符转 \t
        else if (c < 0x20 || (!ok && c >= 0x80)) {  // 其余 C0 控制字符，或非法 UTF-8 的高位字节
            char b[8]; std::snprintf(b, sizeof(b), "\\u%04X", static_cast<unsigned>(c)); out += b;  // 统一转成 \u00XX
        } else out.push_back(static_cast<char>(c));  // 合法可打印字节与 UTF-8 多字节原样保留
    }
    return out;
}

// one_line_truncate：将文本中的 CR/LF 替换为空格，并按字节上限截断，截断处回退到 UTF-8 字符边界。
// 输入 s 与 max_bytes，返回不超过 max_bytes+3 字节的单行文本；超限时在截断点追加 "..."。
// 回退避免把多字节 UTF-8 字符切成半个，从而保证 emit_log 写出的仍是合法 JSON。
std::string one_line_truncate(const std::string& s, size_t max_bytes) {
    std::string t;  // 单行化临时缓冲
    for (char ch : s) {  // 逐字符替换换行并提前停止，避免拷贝超长原文
        t.push_back((ch == '\r' || ch == '\n') ? ' ' : ch);  // CR/LF 转空格，保持单行
        if (t.size() > max_bytes + 1) break;  // 超过上限 1 字节即可提前结束扫描
    }
    if (t.size() > max_bytes) {  // 仅在超限时截断
        size_t cut = max_bytes >= 3 ? max_bytes - 3 : 0;  // 为末尾 "..." 预留 3 字节
        while (cut > 0 && (static_cast<unsigned char>(t[cut]) & 0xC0) == 0x80) --cut;  // 回退到 UTF-8 首字节边界
        t.resize(cut);  // 丢弃尾部多余字节
        t += "...";  // 标记被截断
    }
    return t;
}

// level_value：把级别名映射到 0..3 比较值。输入 level 为配置值、环境变量或日志调用常量；
// 返回 kDebug/kInfo/kWarn/kError；未识别字符串按 kError 兜底（与 DllMain 的显式白名单校验配合）。
int level_value(const char* level) {
    if (std::strcmp(level, "DEBUG") == 0) return kDebug;  // DEBUG：全部事件输出
    if (std::strcmp(level, "INFO") == 0) return kInfo;  // INFO：默认级别，输出 INFO 及以上
    if (std::strcmp(level, "WARN") == 0) return kWarn;  // WARN：仅告警与错误
    return kError;  // ERROR 或未知级别一律按最高阈值处理
}

// emit_log：按 D02 第 4 节向 stderr 输出一行 JSON Lines，不落盘、不打印凭据。
// 输入 level、event、rc（0..4）、msg，可选 err（非空才写）与 bytes（非负才写）；无返回值。
// 失败分支：级别低于 g_log_level 直接返回；fwrite/fputc 失败不改变调用方退出码。
// D02 固定字段每行必出；可选字段不适用时省略，不写 null。
void emit_log(const char* level, const char* event, int rc, const std::string& msg,
              const std::string& err = std::string(), int bytes = -1) {
    if (level_value(level) < g_log_level) return;  // 级别过滤：低于全局阈值的事件不输出
    // 按固定顺序拼出 ts、level、component、event、空 session_id/task_id 与 rc，再拼 msg 键名。
    std::string line = "{\"ts\":\"" + utc_now_ms() + "\",\"level\":\"" + level +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) + ",\"msg\":\"";
    line += json_escape(one_line_truncate(msg, kMaxMsgBytes)) + "\"";  // msg 先单行截断再 JSON 转义
    if (!err.empty()) line += ",\"err\":\"" + json_escape(one_line_truncate(err, 400)) + "\"";  // 可选 err：截断到 400 字节后转义
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);  // 可选 bytes：-1 表示不带字节数
    line += "}";  // 闭合 JSON 对象，换行由下一行 fputc 单独写入
    std::fwrite(line.data(), 1, line.size(), stderr);  // 写 stderr；调用方重定向时由其控制落盘
    std::fputc('\n', stderr);  // 补换行，保证一条事件一行
    std::fflush(stderr);  // 避免宿主退出或 stderr 重定向时丢尾行
}

// err_code：把短码与原因文本拼成「短码: 原因」形式，供日志 err 字段使用。
// 输入 code 与 reason，返回拼接串；不校验短码是否属于 D02 表，由调用方负责。
std::string err_code(const char* code, const std::string& reason) {
    return std::string(code) + ": " + reason;  // 冒号加空格分隔，便于检测侧按短码过滤
}
```
条件：见卡头前提；本段另需 `stderr` 可写（DLL 模式下由继承它的宿主进程提供，日志不落盘）。
检测/噪声：日志为本程序自产记录，不是系统遥测；`dll.attach` 等事件可出现在宿主继承的 `stderr` 控制台或调用方重定向文件中，只含名称、路径与错误码，不写凭据或 PE 内容。纯内存计算部分不产生独立系统事件。

### 3. proxy.cpp：名称校验与 UTF-8/UTF-16 转换

本段提供 `ascii_lower`、`valid_module_name`、`valid_export_name`、`utf8_to_wide` 与 `wide_to_utf8`。前三者把模块名限制为不含 `<>`、`"`、`/`、`:`、`.` 的 1–260 字符安全字符集，把导出名限制为合法 C 标识符，并用于自检递归判定；后两者用 Win32 `MultiByteToWideChar`/`WideCharToMultiByte` 在 UTF-8 与 UTF-16 间转换，供文件读取和 `LoadLibraryExW` 使用。校验失败返回 `false`，调用方分别按 `E_ARG`(1)、`E_VERIFY`(3) 或 `E_NOT_FOUND`(1) 处理。

```cpp
// proxy.cpp 第 3/12 段：名称校验与 UTF-8/UTF-16 转换
// ascii_lower：把 ASCII 大写字母转为小写，供 <ORIG_DLL> 与 <DLL_NAME> 同名判定。
// 输入字符串 s，返回新串；非 ASCII 字节原样保留，不改变原字符串。
std::string ascii_lower(const std::string& s) {
    std::string r = s;  // 复制输入，避免修改调用方的配置值
    for (char& c : r) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');  // 仅处理 ASCII A..Z
    return r;
}

// 模块名校验：拒绝占位符残留、路径分隔符、盘符冒号与点号。
// 转发字符串按最后一个点拆分「模块名.导出名」，模块名含点会产生歧义；
// <ORIG_DLL> 与 <DLL_NAME> 同名或互指会让加载器在加载器锁内递归，可能死锁。
// valid_module_name：输入待校验的模块名，返回 true 表示可直接用于转发字符串或 .def。
// 失败分支：空串、超 260 字符、含 <>"\/:. 或含非 [A-Za-z0-9_-] 字符均返回 false。
bool valid_module_name(const std::string& s) {
    if (s.empty() || s.size() > kMaxPathChars ||
        s.find_first_of("<>\"/\\:.") != std::string::npos) return false;  // 先挡空串、超长与占位符/路径/点号
    for (char c : s) {  // 白名单逐字符检查，排除空格与控制字符
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
              (c >= '0' && c <= '9') || c == '_' || c == '-')) return false;  // 仅字母、数字、下划线与连字符
    }
    return true;  // 字符集与长度均合法
}

// valid_export_name：校验导出名是否为合法 C 标识符（[A-Za-z_][A-Za-z0-9_]*）且不超过 256 字符。
// 输入 s；返回 false 时空串、超长、首字符为数字或含非标识符字符，调用方按 E_ARG 退出 1。
bool valid_export_name(const std::string& s) {
    if (s.empty() || s.size() > 256) return false;  // 空串与超长拒绝
    if (!((s[0] >= 'A' && s[0] <= 'Z') || (s[0] >= 'a' && s[0] <= 'z') || s[0] == '_')) return false;  // 首字符不得为数字
    for (size_t i = 1; i < s.size(); ++i) {  // 逐字符检查后续位置
        const char c = s[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
              (c >= '0' && c <= '9') || c == '_')) return false;  // 不接受点号或修饰符
    }
    return true;  // 合法导出名
}

// utf8_to_wide：把 UTF-8 字节串转换为 Win32 宽字符路径（MB_ERR_INVALID_CHARS 拒绝非法序列）。
// 输入 s，输出 out（成功时覆盖，失败时内容不保证）；返回 true 表示转换完成。
// 失败分支：空串或首次调用返回长度 <=0 时返回 false，调用方按参数错误或 E_NOT_FOUND 处理。
bool utf8_to_wide(const std::string& s, std::wstring& out) {
    if (s.empty()) return false;  // 空路径非法
    // 第一次调用只查询所需 wchar_t 数量，MB_ERR_INVALID_CHARS 拒绝非法 UTF-8 字节。
    const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                                      static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return false;  // 转换失败或无法表示
    out.resize(static_cast<size_t>(n));  // 按查询结果分配输出缓冲
    // 第二次调用写入 UTF-16 数据；长度已由第一次调用确定，不检查返回值。
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                        static_cast<int>(s.size()), &out[0], n);
    return true;
}

// wide_to_utf8：把以 NUL 结尾的 UTF-16 字符串转为 UTF-8，供 wmain 处理宽字符命令行参数。
// 输入 w（可空），返回 UTF-8 字符串；w 为空或转换失败返回空串，调用方据此判参数错误。
std::string wide_to_utf8(const wchar_t* w) {
    if (!w) return std::string();  // 空指针按空串处理
    const int n = WideCharToMultiByte(CP_UTF8, 0, w, -1, nullptr, 0, nullptr, nullptr);  // -1 含结尾 NUL，先查长度
    if (n <= 0) return std::string();  // 转换失败
    std::string s(static_cast<size_t>(n), '\0');  // 按含 NUL 的长度分配缓冲
    WideCharToMultiByte(CP_UTF8, 0, w, -1, &s[0], n, nullptr, nullptr);  // 写入转换结果
    if (!s.empty() && s.back() == '\0') s.pop_back();  // 去掉转换带入的结尾 NUL，便于与 std::string 比较
    return s;
}
```
条件：见卡头前提；本段为纯内存字符串与 Win32 代码页转换，无额外系统前提。
检测/噪声：无独立行为，随主流程（配置合并、受限文件读取、CLI 参数解析与转发演示）触发；不产生文件、进程或网络事件。

### 4. proxy.cpp：受限文件读取与结果分类

本段定义 `FileResult` 枚举并实现 `read_file_limited`，统一供 JSON 配置、`.def`/`.cpp` 自检文本读取使用。输入为 UTF-8 路径与字节上限，先把路径转成 UTF-16 并校验不超过 260 字符，再用 `CreateFileW` 只读打开、`GetFileSizeEx` 限长，最后循环 `ReadFile` 直到读满；输出文件内容与 Win32 错误码。按 `NotFound`/`AccessDenied`/`TooLarge`/`IoError` 分类返回，调用方据此退出 1、3 或 4，绝不把不完整内容交给解析器。

```cpp
// proxy.cpp 第 4/12 段：受限文件读取与结果分类
// 文件读取结果分类，供配置加载与 --selftest 映射退出码（1=NOT_FOUND/ARG、3=JSON、4=PERM）。
enum class FileResult { Ok, NotFound, AccessDenied, TooLarge, IoError };

// read_file_limited：以只读方式将文件完整读入 out，并限制在 max_bytes 之内。
// 输入 path_utf8（UTF-8 路径）与 max_bytes，输出 out 与 winerr（Win32 错误码）；
// 返回 FileResult::Ok 表示读满；NotFound/AccessDenied/TooLarge/IoError 时 out 被清空或保持空，
// 调用方按各自阶段映射退出码，不会用部分内容继续解析。
FileResult read_file_limited(const std::string& path_utf8, size_t max_bytes,
                             std::string& out, DWORD& winerr) {
    out.clear(); winerr = 0;  // 先清空输出与错误码，避免沿用上一次调用的残留
    std::wstring wpath;  // 接收 UTF-16 路径
    if (!utf8_to_wide(path_utf8, wpath) || wpath.size() > kMaxPathChars) {  // 路径非法或超 260 字符
        winerr = ERROR_INVALID_PARAMETER; return FileResult::IoError;  // 合成参数错误并退出
    }
    // 只读打开、允许共享读，不写文件、不创建文件；失败时按 Win32 错误码分类。
    HANDLE h = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {  // 打开失败：保存错误码并区分缺失与拒绝访问
        winerr = GetLastError();
        if (winerr == ERROR_FILE_NOT_FOUND || winerr == ERROR_PATH_NOT_FOUND) return FileResult::NotFound;  // 文件/路径不存在
        return (winerr == ERROR_ACCESS_DENIED) ? FileResult::AccessDenied : FileResult::IoError;  // 拒绝访问归 4，其余归 IO 错误
    }
    // Closer：局部 RAII 守卫，保证所有后续返回路径都关闭文件句柄，避免句柄泄漏。
    struct Closer { HANDLE h; ~Closer() { if (h != INVALID_HANDLE_VALUE) CloseHandle(h); } } closer{h};
    LARGE_INTEGER sz;  // 接收 64 位文件大小
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0) { winerr = GetLastError(); return FileResult::IoError; }  // 查询失败或负大小
    if (static_cast<uint64_t>(sz.QuadPart) > max_bytes) return FileResult::TooLarge;  // 超过上限直接拒绝，不分配大缓冲
    out.resize(static_cast<size_t>(sz.QuadPart));  // 按文件大小一次性分配
    size_t done = 0;  // 已读字节数，循环推进直到读满
    while (done < out.size()) {  // 分块读取，单次最多 1 MiB，避免 DWORD 截断
        DWORD want = static_cast<DWORD>(std::min<size_t>(out.size() - done, 1u << 20));  // 本次请求长度
        DWORD got = 0;  // 实际读取长度
        if (!ReadFile(h, &out[done], want, &got, nullptr) || got == 0) {  // 读取失败或提前 EOF
            winerr = GetLastError(); out.clear(); return FileResult::IoError;  // 清空部分内容，防止误用不完整文本
        }
        done += got;  // 累加已读字节，继续下一块
    }
    return FileResult::Ok;  // 文件内容完整读入
}
```
条件：见卡头前提；本段另需目标路径可读，且文件大小不超过调用方传入的 `max_bytes`（配置为 1 MiB，自检文本同为 1 MiB）。
检测/噪声：读取配置、`.def`、`.cpp` 属于本地文件访问，可被文件审计或 EDR 文件读取遥测记录；不创建进程、不修改磁盘文件、不联网。

### 5. proxy.cpp：JSON 扁平对象解析器

本段定义 `FlatJson` 与 `FlatParser`，实现只依赖标准库的最小严格 JSON 对象解析。输入为已通过大小与 UTF-8/BOM 校验的配置文本，输出为已知字符串字段表与未知字段计数；`parse` 接受顶层对象、`key: value` 与逗号分隔，仅解码已知字段的字符串值，对其余值调用 `skip_value` 做语法跳过并限制嵌套深度 16。BOM、重复键、顶层非对象、非法字符串/转义、尾随内容或深度超限均返回 `false` 并写入原因，由 `load_config` 归 `E_JSON`(3)。

```cpp
// proxy.cpp 第 5/12 段：JSON 扁平对象解析器
// FlatJson：扁平解析结果。str 保存已知字符串字段的键值对，unknown 只计未知字段数量，
// 不保存字段名或字段值，避免后续日志泄露配置原文。
struct FlatJson { std::map<std::string, std::string> str; size_t unknown = 0; };

// 最小 JSON 扁平对象解析：只收集已知字符串字段，未知字段仅计数；
// 拒绝 BOM、非 UTF-8、空文件、重复键、顶层非对象与尾随内容（D02 第 3.2 节）。
// FlatParser：单遍递归下降解析器，构造时保存文本与已知字段白名单的引用；
// parse 返回 bool 并通过 out/err 输出字段表与首个错误原因，调用期间输入必须保持有效。
class FlatParser {
public:
    // 构造函数：仅保存引用，不复制 JSON 文本与字段白名单。
    FlatParser(const std::string& s, const std::set<std::string>& known) : s_(s), known_(known) {}
    // parse：解析顶层 JSON 对象并写入 out；成功返回 true，失败写入 err 并返回 false。
    // 失败分支：顶层非对象、非法键、重复键、缺冒号、非法值、分隔符错误或尾随字符。
    bool parse(FlatJson& out, std::string& err) {
        ws();  // 跳过对象前空白
        if (!consume('{')) return fail("top-level value is not an object", err);  // 顶层必须是对象
        ws();  // 跳过左花括号后的空白
        if (consume('}')) return finish(out, err);  // 空对象 {} 直接做尾随字符检查后返回
        for (;;) {  // 逐对解析 key: value
            ws(); std::string key;  // 读取下一个键
            if (!parse_string(key)) return fail("invalid key", err);  // 键必须是合法 JSON 字符串
            if (!seen_.insert(key).second) return fail("duplicate key", err);  // seen_ 去重，重复键按 E_JSON 拒绝
            ws(); if (!consume(':')) return fail("expected ':'", err);  // 键值之间必须有冒号
            ws(); if (pos_ >= s_.size()) return fail("unexpected end", err);  // 冒号后缺少值
            if (s_[pos_] == '"') {  // 字符串值：解码后按白名单决定是否保存
                std::string val;
                if (!parse_string(val)) return fail("invalid string value", err);  // 解码失败即语法错误
                if (known_.count(key)) out.str[key] = val; else ++out.unknown;  // 已知字段保存，未知字段只计数
            } else {  // 非字符串值：只做语法跳过，不解析具体类型
                if (!skip_value()) return fail("invalid value", err);  // 数值/布尔/null/容器语法非法
                if (!known_.count(key)) ++out.unknown;  // 未知字段同样只计数
            }
            ws();  // 跳过值后空白，准备检查分隔符
            if (consume(',')) continue;  // 逗号：继续读取下一个键值对
            if (consume('}')) return finish(out, err);  // 右花括号：结束对象并检查尾随内容
            return fail("expected ',' or '}'", err);  // 既非逗号也非右花括号即非法
        }
    }
private:
    const std::string& s_;  // 输入文本引用
    const std::set<std::string>& known_;  // 已知字段白名单引用
    std::set<std::string> seen_;  // 已出现键集合，用于重复键检测
    size_t pos_ = 0;  // 当前解析位置
    int depth_ = 0;  // 嵌套容器深度，上限 16
    // consume：当前位置匹配 c 则前移并返回 true，否则不改变位置返回 false。
    bool consume(char c) { if (pos_ < s_.size() && s_[pos_] == c) { ++pos_; return true; } return false; }
    // ws：跳过 JSON 允许的空格、制表、回车与换行四种空白。
    void ws() { while (pos_ < s_.size() && (s_[pos_] == ' ' || s_[pos_] == '\t' ||
                                           s_[pos_] == '\r' || s_[pos_] == '\n')) ++pos_; }
    // fail：把首个错误原因写入 err 并返回 false，便于直接 return fail(...)。
    bool fail(const char* m, std::string& err) { err = m; return false; }
    // finish：对象闭合后只允许空白，否则报 trailing characters。
    bool finish(FlatJson&, std::string& err) {
        ws();  // 跳过末尾空白
        return (pos_ == s_.size()) ? true : fail("trailing characters", err);  // 有额外字符则拒绝
    }
    // parse_string：解析双引号字符串并解码转义，写入 out；返回 false 表示未闭合或非法转义。
    // 支持 \" \\ \/ \b \f \n \r \t 与 \uXXXX（按 BMP 直接编码为 1–3 字节 UTF-8）。
    bool parse_string(std::string& out) {
        if (!consume('"')) return false;  // 起始必须是双引号
        out.clear();  // 清空输出避免残留
        while (pos_ < s_.size()) {  // 逐字节扫描到闭合引号或文本结束
            const unsigned char c = static_cast<unsigned char>(s_[pos_++]);  // 取当前字节并前移一位
            if (c == '"') return true;  // 未转义引号结束字符串
            if (c < 0x20) return false;  // 未转义控制字符非法
            if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }  // 普通字节含 UTF-8 多字节原样写入
            if (pos_ >= s_.size()) return false;  // 反斜杠后缺转义字符
            const char e = s_[pos_++];  // 读取转义类型字符
            if (e == '"' || e == '\\' || e == '/') out.push_back(e);  // 简单三字符转义
            else if (e == 'b') out.push_back('\b');  // 退格
            else if (e == 'f') out.push_back('\f');  // 换页
            else if (e == 'n') out.push_back('\n');  // 换行
            else if (e == 'r') out.push_back('\r');  // 回车
            else if (e == 't') out.push_back('\t');  // 制表符
            else if (e == 'u') {  // \uXXXX：读取 4 位十六进制码点
                unsigned cp = 0;
                for (int k = 0; k < 4 && pos_ < s_.size(); ++k) {  // 逐位转换 4 个十六进制数字
                    const char h = s_[pos_++]; cp <<= 4;  // 先左移 4 位再并入新值
                    if (h >= '0' && h <= '9') cp |= static_cast<unsigned>(h - '0');
                    else if (h >= 'a' && h <= 'f') cp |= static_cast<unsigned>(h - 'a' + 10);
                    else if (h >= 'A' && h <= 'F') cp |= static_cast<unsigned>(h - 'A' + 10);
                    else return false;  // 非十六进制字符，语法错误
                }
                // 按码点范围选择 1/2/3 字节 UTF-8 模板，与 append_utf8 逻辑等价。
                if (cp < 0x80) out.push_back(static_cast<char>(cp));
                else if (cp < 0x800) {
                    out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
                    out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
                } else {
                    out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
                    out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
                    out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
                }
            } else return false;  // 未知转义字符非法
        }
        return false;  // 到文本末尾仍未遇到闭合引号
    }
    // 跳过未知字段的数值、布尔、null 或嵌套容器（控制深度，不打印字段值）
    // skip_value：递归跳过一个非字符串 JSON 值，用 depth_ 限制容器嵌套不超过 16 层。
    // 返回 true 表示词法与括号配对合法；失败时调用方按 E_JSON 拒绝整个文档。
    bool skip_value() {
        ws();  // 跳过值前空白
        if (pos_ >= s_.size()) return false;  // 文本结束，缺少值
        const char c = s_[pos_];  // 查看首字符决定值类型
        if (c == '"') { std::string tmp; return parse_string(tmp); }  // 字符串值直接交给 parse_string 校验
        if (c == '{' || c == '[') {  // 对象或数组：按配对括号递归跳过
            if (++depth_ > 16) return false;  // 深度超限，防止恶意深嵌套
            const char close = (c == '{') ? '}' : ']';  // 选择匹配的结束符
            ++pos_; ws();  // 消费起始符并跳过空白
            if (consume(close)) { --depth_; return true; }  // 空容器直接闭合
            for (;;) {  // 逐元素或逐键值对跳过
                if (c == '{') {  // 对象元素先读键与冒号
                    std::string key;
                    if (!parse_string(key)) { --depth_; return false; }  // 键非法：回退深度后失败
                    ws(); if (!consume(':')) { --depth_; return false; }  // 缺冒号：回退深度后失败
                }
                if (!skip_value()) { --depth_; return false; }  // 递归跳过元素值
                ws();  // 跳过元素后空白
                if (consume(',')) continue;  // 逗号：继续下一个元素
                if (consume(close)) { --depth_; return true; }  // 匹配结束符：本层成功
                --depth_; return false;  // 其他字符即非法容器
            }
        }
        // 数值/true/false/null：扫描到分隔符或空白为止，仅做粗略词法跳过。
        while (pos_ < s_.size() && s_[pos_] != ',' && s_[pos_] != '}' &&
               s_[pos_] != ']' && s_[pos_] != ' ' && s_[pos_] != '\n') ++pos_;
        return pos_ > 0;  // 至少消费了一个字符才算有效字面量
    }
};
```
条件：见卡头前提；本段另需输入文本已由 `read_file_limited` 限制在 1 MiB 内，并在 `load_config` 中完成无 BOM 与合法 UTF-8 校验。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生文件或进程事件。

### 6. proxy.cpp：配置结构与四层配置合并

本段定义 `Config` 与 `env_or`，实现 `load_config`：先按 `--config`/`CSKF_CONFIG`/默认路径读取并解析 JSON（显式路径不存在退出 1，读取被拒退出 4，编码/语法/大小错误退出 3），再按 `CSKF_* > JSON > 编译期默认宏` 合并三项名称与 `log_level`，记录是否显式提供。随后校验 `export_name`、`log_level`、模块名字符与递归同名，更新 `g_log_level` 并输出 `config.loaded` 与可选的 `config.unknown` 计数告警。仅靠编译期默认值时 `explicit_values` 为 false，由 `run_forward_check` 拒绝。

```cpp
// proxy.cpp 第 6/12 段：配置结构与四层配置合并
// Config：合并后的运行配置。orig_dll/export_name/dll_name 对应本卡三个新增占位符，
// log_level 为日志阈值，config_path 为实际读取的配置路径，explicit_values 标记三项名称
// 是否至少有一项来自环境变量或 JSON（决定是否满足正式运行要求），unknown_fields 仅计数。
struct Config {
    std::string orig_dll, export_name, dll_name, log_level, config_path;
    bool explicit_values = false;
    size_t unknown_fields = 0;
};

// env_or：读取环境变量；输入变量名与回退值，变量存在且非空时返回其值，否则返回 fallback。
// 空串按未设置处理，避免空环境变量覆盖 JSON 或编译期默认宏；指针指向 CRT 内部存储，只读使用。
const char* env_or(const char* name, const char* fallback) {
    const char* v = std::getenv(name);  // 读取当前进程环境变量
    return (v && v[0] != '\0') ? v : fallback;  // 空串按未设置处理
}

// load_config：读取并校验 JSON 配置、按 D02 优先级合并四层配置，是 DLL 自检与 CLI 自检的共同入口。
// 输入 cli_config/cli_level（CLI 传入，DLL 模式均为空串）与输出 cfg；返回 0 成功，
// 失败返回 1（E_ARG 显式配置缺失/名称或级别非法/递归同名）、3（E_JSON/E_VERIFY 编码语法或模块名非法）、
// 4（E_PERM 配置文件读取被拒），并由 emit_log 写出一条 fatal 事件。
int load_config(const std::string& cli_config, const std::string& cli_level, Config& cfg) {
    cfg.config_path = cli_config.empty() ? env_or("CSKF_CONFIG", CSKF_CONFIG_DEFAULT) : cli_config;  // 决定配置路径：命令行 > 环境变量 > 默认
    std::string text; DWORD winerr = 0;  // 配置文本与 Win32 错误码
    const FileResult fr = read_file_limited(cfg.config_path, kMaxConfigBytes, text, winerr);  // 受限读取，上限 1 MiB
    FlatJson jcfg;  // 扁平字段表；文件不存在时保持空
    if (fr == FileResult::NotFound) {
        // D02：显式指定的配置不存在退出 1；默认路径不存在时跳过文件层
        if (!cli_config.empty() || std::getenv("CSKF_CONFIG") != nullptr) {  // 仅显式来源才视为错误
            emit_log("ERROR", "fatal", 1, "explicit config file not found", err_code("E_ARG", "config not found"));  // 写 fatal 并返回 1
            return 1;
        }
    } else if (fr == FileResult::AccessDenied) {  // 读取被拒归 E_PERM(4)
        emit_log("ERROR", "fatal", 4, "config file access denied", err_code("E_PERM", "config read denied"));
        return 4;
    } else if (fr != FileResult::Ok || text.empty() ||  // 空文件、过大、IO 错误统一归 E_JSON(3)
               (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&  // 检查 UTF-8 BOM 头 EF BB BF
                static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF) ||
               !is_valid_utf8(text)) {  // 非 UTF-8 同样拒绝
        emit_log("ERROR", "fatal", 3, "config invalid: empty, BOM, non-UTF-8 or exceeds 1 MiB",
                 err_code("E_JSON", "config encoding or size"));  // 不打印配置内容
        return 3;
    } else {  // 文件存在且编码合法：解析 JSON
        const std::set<std::string> known = {"orig_dll", "export_name", "dll_name", "log_level", "orig_dll_path"};  // 允许字段白名单
        std::string perr;  // 解析错误原因
        if (!FlatParser(text, known).parse(jcfg, perr)) {  // 严格语法与重复键检查
            emit_log("ERROR", "fatal", 3, "config JSON rejected: " + perr, err_code("E_JSON", perr));  // 归 E_JSON(3)
            return 3;
        }
        cfg.unknown_fields = jcfg.unknown;  // 仅保留未知字段计数，供后续 WARN 输出
    }
    // D02 优先级：命令行（DLL 无此层）> CSKF_* > JSON > 编译期默认宏
    // pick lambda：按环境变量 > JSON > 默认值顺序取一个名称字段，并写回是否显式设置的标记。
    // 输入 env 环境变量值、j 字段表、key 字段名、def 默认宏与 explicit_flag 引用；返回选中值。
    auto pick = [](const char* env, const std::map<std::string, std::string>& j, const char* key,
                   const char* def, bool& explicit_flag) {
        if (env && env[0] != '\0') { explicit_flag = true; return std::string(env); }  // 非空环境变量优先
        auto it = j.find(key);  // 其次查 JSON 字段
        if (it != j.end()) { explicit_flag = true; return it->second; }  // 字段存在即视为显式来源
        return std::string(def);  // 三层均无则回退编译期占位符
    };
    bool f1 = false, f2 = false, f3 = false;  // 三项名称各自的显式来源标记
    cfg.orig_dll = pick(std::getenv("CSKF_ORIG_DLL"), jcfg.str, "orig_dll", CSKF_ORIG_DLL_DEFAULT, f1);  // 合并转发目标模块名
    cfg.export_name = pick(std::getenv("CSKF_EXPORT_NAME"), jcfg.str, "export_name", CSKF_EXPORT_NAME_DEFAULT, f2);  // 合并导出名
    cfg.dll_name = pick(std::getenv("CSKF_DLL_NAME"), jcfg.str, "dll_name", CSKF_DLL_NAME_DEFAULT, f3);  // 合并代理模块名
    cfg.explicit_values = (f1 || f2 || f3);  // 任一名称显式提供才算脱离纯占位符默认
    if (!cli_level.empty()) cfg.log_level = cli_level;  // CLI --log-level 最高优先
    else {  // DLL 模式或无 --log-level 时按环境变量 > JSON > 默认宏合并
        const char* env_level = std::getenv("CSKF_LOG_LEVEL");
        auto it = jcfg.str.find("log_level");  // 查 JSON 中的 log_level
        if (env_level && env_level[0] != '\0') cfg.log_level = env_level;  // 非空环境变量覆盖 JSON
        else if (it != jcfg.str.end()) cfg.log_level = it->second;  // 其次采用 JSON 值
        else cfg.log_level = CSKF_LOG_LEVEL_DEFAULT;  // 回退编译期默认 INFO
    }
    // 导出名须为合法 C 标识符；日志级别须为四个枚举名之一，否则按 E_ARG(1) 拒绝。
    if (!valid_export_name(cfg.export_name) ||
        (cfg.log_level != "DEBUG" && cfg.log_level != "INFO" &&
         cfg.log_level != "WARN" && cfg.log_level != "ERROR")) {
        emit_log("ERROR", "fatal", 1, "export_name or log_level invalid",
                 err_code("E_ARG", "invalid export_name or log_level"));
        return 1;
    }
    // 模块名不得含路径分隔符、点号或占位符残留，否则转发字符串歧义，按 E_VERIFY(3) 拒绝。
    if (!valid_module_name(cfg.orig_dll) || !valid_module_name(cfg.dll_name)) {
        emit_log("ERROR", "fatal", 3, "module name has path separators, dots or unresolved placeholders",
                 err_code("E_VERIFY", "invalid ORIG_DLL or DLL_NAME"));
        return 3;
    }
    // 不区分大小写同名会让转发链指回代理自身，属于递归风险，按 E_ARG(1) 拒绝。
    if (ascii_lower(cfg.orig_dll) == ascii_lower(cfg.dll_name)) {
        emit_log("ERROR", "fatal", 1, "ORIG_DLL equals DLL_NAME: recursive forwarder rejected",
                 err_code("E_ARG", "forwarder recursion"));
        return 1;
    }
    g_log_level = level_value(cfg.log_level.c_str());  // 更新全局日志阈值，影响后续所有事件
    emit_log("INFO", "config.loaded", 0,  // 记录合并后的名称摘要，不含配置原文与凭据
             "config loaded: orig=" + cfg.orig_dll + " export=" + cfg.export_name +
                 " dll=" + cfg.dll_name + " log_level=" + cfg.log_level);
    if (cfg.unknown_fields > 0) {  // 未知字段仅计数告警，不打印字段名与字段值
        emit_log("WARN", "config.unknown", 0,
                 "config: " + std::to_string(cfg.unknown_fields) + " unknown field(s) ignored");
    }
    return 0;  // 配置合并与校验通过
}
```
条件：见卡头前提；本段另需默认路径 `./cskf.json` 可不存在，但显式 `--config`/`CSKF_CONFIG` 必须存在可读；三项名称须为不含路径与点号的自建模块名，且 `<ORIG_DLL>` 不得与 `<DLL_NAME>` 同名。
检测/噪声：读取配置文件本身不产生系统遥测；`config.loaded` 与 `config.unknown` 为程序自产日志，未知字段只记一次计数 WARN，不打印字段名与值。

### 7. proxy.cpp：转发演示执行与 DLL 模式入口

本段声明自备原 DLL 的演示函数指针类型 `CskfDemoEntryFn`，实现 `run_forward_check` 并闭合匿名命名空间，随后在 `#ifndef CSKF_CLI_TOOL` 分支实现 `DllMain` 与 `CskfProxySelfCheck`。它先拒绝仅靠编译期默认值的调用，再取 `CSKF_ORIG_DLL_PATH` 全路径，用 `LoadLibraryExW` 预加载自备原 DLL 使其进入已加载模块列表，经 `GetProcAddress` 取 `<EXPORT_NAME>` 并调用 `int WINAPI CskfDemoEntry(void)` 同签名函数，最后 `FreeLibrary` 释放本函数增加的引用。加载失败按 126/193/5 等 Win32 错误码映射退出码 1/3/4/2，缺导出返回 1，演示函数返回非 0 返回 2；绝不在 `DllMain` 中调用 `LoadLibraryExW`；`DllMain` 只调用 `DisableThreadLibraryCalls` 并写一行 `dll.attach`/`dll.detach`，`CskfProxySelfCheck` 串联 `load_config` 与 `run_forward_check` 并透传退出码。

```cpp
// proxy.cpp 第 7/12 段：转发演示执行与 DLL 模式入口
// 自备原 DLL 的演示原型：int WINAPI CskfDemoEntry(void)，签名必须与 <ORIG_DLL> 一致。
// 转发器不做原型检查，参数宽度或返回类型不符会导致调用方寄存器错位，须人工核对。
typedef int (WINAPI *CskfDemoEntryFn)(void);

// run_forward_check：由导出函数 CskfProxySelfCheck 调用，演示按全路径预加载自备原 DLL 并调用其导出。
// 输入 cfg（已完成配置合并与名称校验），返回值：0 成功；1 仅占位符/路径缺失/缺导出（E_ARG/E_NOT_FOUND）；
// 3 位数不符（E_VERIFY）；4 读取被拒（E_PERM）；2 其他 LoadLibraryExW 错误或演示函数返回非 0（E_INTERNAL）。
// 本函数只在宿主显式调用时执行，不递归加载代理自身，也不修改系统状态。
int run_forward_check(const Config& cfg) {
    if (!cfg.explicit_values) {  // 仅靠编译期占位符默认值时拒绝正式运行
        emit_log("ERROR", "forward.check", 1,
                 "ORIG_DLL/EXPORT_NAME/DLL_NAME only from compile-time defaults; set CSKF_* or config",
                 err_code("E_ARG", "placeholder defaults only"));  // 写 forward.check 失败并返回 1
        return 1;
    }
    const char* env_path = env_or("CSKF_ORIG_DLL_PATH", "");  // 自备原 DLL 全路径，不写进源码常量
    std::wstring wpath;  // 接收 UTF-16 路径
    if (!utf8_to_wide(std::string(env_path), wpath) || wpath.size() > kMaxPathChars) {  // 未设置或路径非法/超长
        emit_log("ERROR", "forward.check", 1, "CSKF_ORIG_DLL_PATH not set or invalid",
                 err_code("E_NOT_FOUND", "missing original DLL path"));  // 写 forward.check 失败并返回 1
        return 1;
    }
    // 只在导出函数中按全路径预加载自备原 DLL，使其进入已加载模块列表；
    // 绝不在 DllMain 中调用 LoadLibraryExW，否则加载器锁内递归可能死锁。
    HANDLE h = LoadLibraryExW(wpath.c_str(), nullptr, 0);  // 按全路径加载，不传特殊标志
    if (!h) {  // 加载失败：按 Win32 错误码分类
        const DWORD e = GetLastError();  // 126=MOD_NOT_FOUND、193=BAD_EXE_FORMAT、5=ACCESS_DENIED
        const int rc = (e == ERROR_ACCESS_DENIED) ? 4 :  // 拒绝访问归 E_PERM
                       (e == ERROR_BAD_EXE_FORMAT) ? 3 :  // 位数不符或非 PE 归 E_VERIFY
                       (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND || e == ERROR_MOD_NOT_FOUND) ? 1 : 2;  // 找不到归 1，其余归 2
        const char* code = (rc == 4) ? "E_PERM" : (rc == 3) ? "E_VERIFY" : (rc == 1) ? "E_NOT_FOUND" : "E_INTERNAL";  // 选错误短码
        emit_log("ERROR", "forward.load_fail", rc, "LoadLibraryExW failed for CSKF_ORIG_DLL_PATH",
                 err_code(code, "win32=" + std::to_string(e)));  // 保留原始 Win32 错误码便于排查
        return rc;
    }
    FARPROC proc = GetProcAddress(h, cfg.export_name.c_str());  // 缺导出时常返回 ERROR_PROC_NOT_FOUND(127)
    if (!proc) {  // 目标模块存在但缺 <EXPORT_NAME>
        emit_log("ERROR", "forward.proc_fail", 1, "GetProcAddress failed on original DLL",
                 err_code("E_NOT_FOUND", "win32=" + std::to_string(GetLastError())));  // 记录错误码并释放刚加载的模块
        FreeLibrary(h);  // 释放本函数增加的引用
        return 1;
    }
    // 按与 <ORIG_DLL> 一致的同形原型调用无害演示函数，返回值 0 表示演示成功。
    const int demo_rc = reinterpret_cast<CskfDemoEntryFn>(proc)();
    emit_log(demo_rc == 0 ? "INFO" : "ERROR", "forward.invoke", demo_rc == 0 ? 0 : 2,  // 非 0 视为 E_INTERNAL(2)
             "invoked original DLL export: " + cfg.export_name);  // 只记录导出名，不打印返回细节
    FreeLibrary(h);  // 仅减少本函数增加的引用；加载器转发解析产生的引用不受影响
    return demo_rc == 0 ? 0 : 2;  // 成功返回 0，否则返回 2
}
}  // namespace

#ifndef CSKF_CLI_TOOL
// DllMain 只做无害记录，持有加载器锁期间不做任何可能递归加载的操作。
// DllMain：代理 DLL 入口。输入 hModule（模块句柄）、reason（加载/卸载原因）、reserved（保留参数）；
// 返回 TRUE 表示加载/卸载成功。失败分支：进程终止路径 reserved != nullptr 时跳过日志，
// 因为 CRT/堆可能已不可靠；不调用 LoadLibrary*、创建线程、写注册表或联网。
BOOL WINAPI DllMain(HINSTANCE hModule, DWORD reason, LPVOID reserved) {
    const char* env_level = std::getenv("CSKF_LOG_LEVEL");  // 仅接受白名单级别，避免非法值影响阈值
    if (env_level && env_level[0] != '\0' &&  // 环境变量非空
        (std::strcmp(env_level, "DEBUG") == 0 || std::strcmp(env_level, "INFO") == 0 ||
         std::strcmp(env_level, "WARN") == 0 || std::strcmp(env_level, "ERROR") == 0)) {  // 四个合法级别之一
        g_log_level = level_value(env_level);  // 在加载阶段尽早生效，保证 dll.attach 按阈值过滤
    }
    if (reason == DLL_PROCESS_ATTACH) {  // 宿主映射代理时触发，早于转发解析
        DisableThreadLibraryCalls(hModule);  // 不需要每线程通知，降低加载器锁争用
        emit_log("INFO", "dll.attach", 0, "proxy DLL attached; no payload in DllMain");  // 唯一加载期副作用：一行 stderr 日志
    } else if (reason == DLL_PROCESS_DETACH && reserved == nullptr) {
        // reserved != nullptr 表示进程终止，CRT/堆可能已不可靠，跳过日志
        emit_log("INFO", "dll.detach", 0, "proxy DLL detached");  // 仅动态卸载时记录
    }
    return TRUE;  // 任何原因都返回 TRUE，不阻断宿主加载或卸载
}

// 宿主显式调用的导出：不使用 __declspec(dllexport)，导出统一由 .def 或 pragma 声明。
// CskfProxySelfCheck：代理侧自检导出。无输入参数，返回 0 成功，否则透传 load_config
// 或 run_forward_check 的退出码 1/2/3/4；不在 DllMain 中执行，避免加载器锁内复杂操作。
extern "C" int WINAPI CskfProxySelfCheck(void) {
    Config cfg;  // 局部配置对象，每次调用重新合并配置
    const int rc = load_config(std::string(), std::string(), cfg);  // DLL 无命令行层，两参数均为空串
    return (rc != 0) ? rc : run_forward_check(cfg);  // 配置失败直接返回，成功再执行转发演示
}
```
条件：见卡头前提；本段另需 `CSKF_*` 或 JSON 显式提供三项名称、`CSKF_ORIG_DLL_PATH` 指向自建 x64 原 DLL 全路径且其导出与 `int WINAPI CskfDemoEntry(void)` 同签名；宿主按模块名加载 `<DLL_NAME>`，导出表含 `CskfProxySelfCheck`（`@2`）或按名称可解析，`DllMain` 不执行载荷。
检测/噪声：代理首次加载产生 Sysmon 7（`Image`=`<HOST_EXE>`、`ImageLoaded`=`<DLL_PATH>`、`Hashes`/`Signed`/`SignatureStatus` 与 `<ORIG_DLL>` 基线不同），转发解析 `<ORIG_DLL>` 时再产生一条同 `ProcessGuid` 的 Sysmon 7；`LoadLibraryExW`/`FreeLibrary` 产生自备原 DLL 的模块加载与卸载记录，`forward.*` 与 `dll.attach`/`dll.detach` 写到继承的 `stderr`，属于程序自产记录，具体观测见「对应检测观测」。

### 8. proxy.cpp：CLI 文本校验辅助与 .def/pragma 核对

本段进入 `#else`（`/DCSKF_CLI_TOOL=1`）离线自检分支，实现 `trim`、`strip_def_comment`、`clean_forward_text`、`check_def_text` 与 `check_pragma_text`。它们只读取文本、不加载任何 DLL：`check_def_text` 逐行剥离 `;` 注释后检查 `EXPORTS` 节、占位符残留与 `want` 转发行；`check_pragma_text` 扫描 `#pragma comment(linker, "/export:` 选项，核对导出名与 `=<ORIG_DLL>.<EXPORT_NAME>` 目标。发现占位符或路径分隔符即返回 `false` 并写入原因，由 `run_selftest` 归 `E_ARG`(1)。

```cpp
// proxy.cpp 第 8/12 段：CLI 文本校验辅助与 .def/pragma 核对
#else
// ---------------- CLI 自检模式（/DCSKF_CLI_TOOL=1）：纯文本校验，不加载任何 DLL ----------------
namespace {
// trim：去掉行首尾的空格、制表符与回车，便于 .def 行比对；不处理换行符（调用方按行切分）。
std::string trim(const std::string& s) {
    size_t a = 0, b = s.size();  // 左右下标
    while (a < b && (s[a] == ' ' || s[a] == '\t' || s[a] == '\r')) ++a;  // 收缩左端空白
    while (b > a && (s[b - 1] == ' ' || s[b - 1] == '\t' || s[b - 1] == '\r')) --b;  // 收缩右端空白
    return s.substr(a, b - a);  // 返回去空白后的子串
}
// strip_def_comment：按 .def 语法以 ; 起注释，返回首个 ; 之前的内容。
std::string strip_def_comment(const std::string& line) {
    size_t p = line.find(';');  // 查找第一个分号
    return (p == std::string::npos) ? line : line.substr(0, p);  // 无分号则原样返回
}
// clean_forward_text：检查转发文本是否夹带未解析 <...> 占位符、路径分隔符或盘符冒号。
// 输入 s，返回 true 表示文本干净；false 由调用方归 E_ARG(1) 并报具体原因。
bool clean_forward_text(const std::string& s) {
    // 转发名不得含路径分隔符、盘符冒号或未解析的 <...> 占位符
    return s.find('<') == std::string::npos && s.find('>') == std::string::npos &&
           s.find('/') == std::string::npos && s.find('\\') == std::string::npos &&
           s.find(':') == std::string::npos;
}

// check_def_text：核对 .def 文本含 EXPORTS 节与 <EXPORT_NAME>=<ORIG_DLL>.<EXPORT_NAME> 转发行。
// 输入 text、cfg 与输出 reason；返回 true 表示匹配且无占位符/路径分隔符，
// 返回 false 时 reason 写明行号与原因（未找到 EXPORTS、残留占位符、含路径分隔符或转发行不匹配）。
bool check_def_text(const std::string& text, const Config& cfg, std::string& reason) {
    const std::string want = cfg.export_name + "=" + cfg.orig_dll + "." + cfg.export_name;  // 期望的转发文本
    bool in_exports = false, found = false;  // 是否已进入 EXPORTS 节、是否找到匹配行
    size_t pos = 0, line_no = 0;  // 当前行起点与行号（用于报错定位）
    while (pos <= text.size()) {  // 逐行扫描整个 .def 文本
        size_t nl = text.find('\n', pos);  // 查找下一个换行
        if (nl == std::string::npos) nl = text.size();  // 末行无换行时取到文本末尾
        // 先去掉 ; 注释再检查占位符：注释里允许写 <ORIG_DLL> 等说明文字
        std::string line = trim(strip_def_comment(text.substr(pos, nl - pos)));  // 去注释再去首尾空白
        ++line_no;  // 行号从 1 开始计数
        if (line.find('<') != std::string::npos || line.find('>') != std::string::npos) {  // 有效内容仍有尖括号即占位符残留
            reason = "def line " + std::to_string(line_no) + " contains unresolved <...> placeholders";  // 记录行号
            return false;
        }
        const std::string low = ascii_lower(line);  // 节名大小写不敏感
        if (!in_exports) {  // 尚未进入 EXPORTS 节
            if (low == "exports" || low.compare(0, 8, "exports ") == 0) in_exports = true;  // 匹配 EXPORTS 或其带参数形式
        } else if (!line.empty()) {  // 节内非空行：核对转发行
            // 允许尾部 @ordinal [NONAME] [PRIVATE] [DATA]，并忽略 = 两侧空格
            size_t at = line.find('@');  // 序号起始位置
            std::string lhs = (at == std::string::npos) ? line : trim(line.substr(0, at));  // 去掉序号及修饰符
            for (size_t i = 0; i < lhs.size();) {  // 移除 = 两侧与词内空白空格
                if (lhs[i] == ' ' || lhs[i] == '\t') lhs.erase(i, 1);  // 原地删除空白
                else ++i;  // 非空白继续
            }
            if (!clean_forward_text(lhs)) { reason = "def line " + std::to_string(line_no) + " has path separators"; return false; }  // 拒绝路径分隔符
            if (lhs.find('=') != std::string::npos && lhs == want) found = true;  // 仅转发行含 =，与期望值完全一致即命中
        }
        if (nl == text.size()) break;  // 已到最后一行的末尾
        pos = nl + 1;  // 跳过换行继续下一行
    }
    if (!in_exports) { reason = "EXPORTS section not found"; return false; }  // 缺失 EXPORTS 节
    if (!found) { reason = "forwarder line not found: " + want; return false; }  // 未找到匹配转发行
    return true;  // .def 校验通过
}

// check_pragma_text：核对 .cpp 文本含与 cfg 一致的 /export pragma 转发字符串。
// 输入 text、cfg 与输出 reason；返回 true 表示找到匹配 pragma，否则写入原因并返回 false。
bool check_pragma_text(const std::string& text, const Config& cfg, std::string& reason) {
    const std::string needle = "#pragma comment(linker, \"/export:";  // 待定位的 pragma 前缀
    const std::string want = "=" + cfg.orig_dll + "." + cfg.export_name;  // 期望的转发目标后缀
    size_t pos = text.find(needle);  // 从首个 pragma 开始扫描
    while (pos != std::string::npos) {  // 逐个检查所有匹配前缀
        const size_t q = text.find('"', pos + needle.size());  // 找选项字符串结束引号
        if (q == std::string::npos) break;  // 引号未闭合则不再检查后续
        std::string opt = text.substr(pos + needle.size(), q - (pos + needle.size()));  // 取 /export: 后的选项正文
        // 去掉前导空白后核对导出名，其余部分不得含占位符或路径分隔符
        size_t lead = 0;  // 前导空白长度
        while (lead < opt.size() && (opt[lead] == ' ' || opt[lead] == '\t')) ++lead;  // 跳过宏展开可能带来的空白
        std::string body = opt.substr(lead);  // 有效选项正文
        if (!clean_forward_text(body)) {  // 含占位符或路径分隔符即拒绝
            reason = "pragma export option contains placeholders or path separators"; return false;
        }
        if (body.find(want) != std::string::npos &&  // 转发目标匹配 <ORIG_DLL>.<EXPORT_NAME>
            body.compare(0, cfg.export_name.size(), cfg.export_name) == 0) return true;  // 且左栏导出名匹配
        pos = text.find(needle, q + 1);  // 继续查找下一个 pragma
    }
    reason = "matching /export pragma not found: " + cfg.export_name + want;  // 全部不匹配时记录期望文本
    return false;
}
```
条件：见卡头前提；本段另需以 `/DCSKF_CLI_TOOL=1` 编译，且仅做离线文本核对、不调用 `LoadLibrary*`、不加载任何 DLL。
检测/噪声：无独立行为，随主流程（CLI 自检 run_selftest）触发；文本扫描不产生文件、进程或模块加载事件。

### 9. proxy.cpp：CLI 自检流程与用法输出

本段实现 `run_selftest` 与 `print_usage` 并闭合 CLI 匿名命名空间。`run_selftest` 依次记录 `selftest.begin`，读取并检查 `.def` 与 `.cpp`（各限 1 MiB），分别调用 `check_def_text` 与 `check_pragma_text`，最后做日志单行与转义样例检查并输出 `selftest.ok`；读取被拒退出 4，文件缺失或文本核对失败退出 1，日志格式检查失败退出 3，全部通过退出 0。`print_usage` 只打印用法文本，由 `--help` 调用。

```cpp
// proxy.cpp 第 9/12 段：CLI 自检流程与用法输出
// run_selftest：离线自检主流程，只读 .def 与 .cpp 文本，不加载任何 DLL、不启动宿主。
// 输入 def_path/cpp_path 与已合并的 cfg，输出 selftest.begin/def/pragma/log/ok 事件；
// 返回 0 全部通过；1 表示文件未找到或 .def/pragma 校验失败（E_NOT_FOUND/E_ARG）；
// 3 表示日志格式样例检查失败（E_VERIFY）；4 表示文件读取被拒（E_PERM）。
int run_selftest(const std::string& def_path, const std::string& cpp_path, Config& cfg) {
    emit_log("INFO", "selftest.begin", 0,  // 起始事件仅记录三项名称摘要
             "selftest start: orig=" + cfg.orig_dll + " export=" + cfg.export_name + " dll=" + cfg.dll_name);
    const size_t kMaxTextBytes = 1024u * 1024u;  // 自检文本上限 1 MiB，与配置一致
    DWORD winerr = 0;  // 复用 Win32 错误码
    std::string def_text, cpp_text;  // 分别保存 .def 与 .cpp 文本
    const FileResult dr = read_file_limited(def_path, kMaxTextBytes, def_text, winerr);  // 读取 .def
    const int file_rc = (dr == FileResult::AccessDenied) ? 4 : 1;  // 拒绝访问 4，其余读取失败 1
    if (dr != FileResult::Ok) {  // .def 读取失败：记录 selftest.def 错误并返回
        emit_log("ERROR", "selftest.def", file_rc, "cannot read .def file",
                 err_code((file_rc == 4) ? "E_PERM" : "E_NOT_FOUND", "win32=" + std::to_string(winerr)));
        return file_rc;
    }
    std::string reason;  // 复用的校验失败原因
    if (!check_def_text(def_text, cfg, reason)) {  // 核对 EXPORTS 与转发行
        emit_log("ERROR", "selftest.def", 1, "def check failed: " + reason, err_code("E_ARG", reason));
        return 1;
    }
    emit_log("INFO", "selftest.def", 0, "def forwarder matched: " + cfg.export_name + "=" + cfg.orig_dll + "." + cfg.export_name);  // 记录匹配结果
    const FileResult cr = read_file_limited(cpp_path, kMaxTextBytes, cpp_text, winerr);  // 读取 .cpp
    const int cpp_rc = (cr == FileResult::AccessDenied) ? 4 : 1;  // 同样按拒绝访问与其他错误分类
    if (cr != FileResult::Ok) {  // .cpp 读取失败：记录 selftest.pragma 错误并返回
        emit_log("ERROR", "selftest.pragma", cpp_rc, "cannot read .cpp file",
                 err_code((cpp_rc == 4) ? "E_PERM" : "E_NOT_FOUND", "win32=" + std::to_string(winerr)));
        return cpp_rc;
    }
    if (!check_pragma_text(cpp_text, cfg, reason)) {  // 核对 /export pragma 转发字符串
        emit_log("ERROR", "selftest.pragma", 1, "pragma check failed: " + reason, err_code("E_ARG", reason));
        return 1;
    }
    emit_log("INFO", "selftest.pragma", 0,  // 记录匹配的 pragma 转发目标
             "pragma forwarder matched: /export:" + cfg.export_name + "=" + cfg.orig_dll + "." + cfg.export_name);
    const std::string sample = json_escape("selftest line check");  // 单行与转义自检
    if (sample.find('\n') != std::string::npos || sample.find('\0') != std::string::npos) {  // 转义结果不得含裸换行或 NUL
        emit_log("ERROR", "selftest.log", 3, "log escaping check failed", err_code("E_VERIFY", "log format"));
        return 3;
    }
    emit_log("INFO", "selftest.log", 0, "log line format check passed", "", static_cast<int>(sample.size()));  // 样例日志带 bytes 字段
    emit_log("INFO", "selftest.ok", 0,  // 全部通过后的结束事件
             "selftest passed: no unresolved placeholders, no recursion, no path separators in forwarder");
    return 0;  // 离线校验成功
}

// print_usage：向 stdout 打印 CLI 自检工具用法、环境变量与退出码说明；无输入与返回值。
void print_usage() {
    std::printf("proxy_check (R-C2X-44) - offline text/config check only, loads no DLL\n"
        "Usage: proxy_check [--def <file>] [--cpp <file>] [--config <file>] "
        "[--log-level <LEVEL>] [--selftest] [--help]\n"
        "Env: CSKF_ORIG_DLL, CSKF_EXPORT_NAME, CSKF_DLL_NAME, CSKF_CONFIG, CSKF_LOG_LEVEL\n"
        "Exit: 0 OK | 1 ARG/NOT_FOUND | 2 INTERNAL | 3 JSON/VERIFY | 4 PERM\n");
}
}  // namespace
```
条件：见卡头前提；本段另需以 `/DCSKF_CLI_TOOL=1` 编译，且 `--def`/`--cpp` 指向可读的 `.def` 与 `.cpp` 文本；自检不调用 `LoadLibrary*`、不加载任何 DLL。
检测/噪声：只产生本程序自产日志（`selftest.*`）与本地文件读取；工具进程启动可见 Sysmon 1/4688 且命令行含 `--selftest`，不产生模块加载或进程注入事件。

### 10. proxy.cpp：CLI 入口 wmain 与条件编译收尾

本段实现 `wmain` 并闭合 `#ifndef CSKF_CLI_TOOL` 的条件编译。它解析 `--help`、`--selftest`、`--def`/`--cpp`/`--config`/`--log-level`（支持 `--opt=value` 或 `--opt value` 两种写法），校验值非空且不超过 260 字符，未知参数或缺 `--selftest` 返回 1；随后调用 `load_config` 与 `run_selftest` 并透传退出码 0–4。CLI 模式只做离线文本与配置校验，不加载 DLL、不写系统状态。

```cpp
// proxy.cpp 第 10/12 段：CLI 入口 wmain 与条件编译收尾
// wmain：CLI 自检工具入口。输入 argc/argv（宽字符），返回 0 成功（含 --help）、
// 1 参数错误/缺 --selftest/文件缺失、3 配置 JSON 或日志格式错误、4 读取被拒，
// 其余 load_config/run_selftest 的 0–4 退出码原样透传；不加载任何 DLL。
int wmain(int argc, wchar_t** argv) {
    bool selftest = false;  // 是否启用离线自检，CLI 模式必须显式给出
    std::string cli_def = "./cskf-proxy.def", cli_cpp = "./proxy.cpp", cli_config, cli_level;  // 文件与日志级别默认值
    for (int i = 1; i < argc; ++i) {  // 逐个解析宽字符参数并转为 UTF-8
        const std::string arg = wide_to_utf8(argv[i]);  // 转换失败得到空串，随后按未知参数拒绝
        if (arg == "--help" || arg == "-h") { print_usage(); return 0; }  // 帮助优先，不校验其余参数
        if (arg == "--selftest") { selftest = true; continue; }  // 置位后继续扫描
        std::string name = arg, value;  // 拆分选项名与值
        const size_t eq = arg.find('=');  // 支持 --opt=value 形式
        if (eq != std::string::npos) { name = arg.substr(0, eq); value = arg.substr(eq + 1); }  // 按等号拆分
        const bool known = (name == "--def" || name == "--cpp" || name == "--config" || name == "--log-level");  // 四个带值选项
        if (!known) {  // 未知选项一律拒绝，不猜测
            emit_log("ERROR", "fatal", 1, "unknown argument: " + name, err_code("E_ARG", "unknown argument"));
            return 1;
        }
        if (eq == std::string::npos) {  // 未用等号时从下一个参数取值
            if (i + 1 >= argc) {  // 缺值
                emit_log("ERROR", "fatal", 1, "missing value for " + name, err_code("E_ARG", "missing value"));
                return 1;
            }
            value = wide_to_utf8(argv[++i]);  // 消费下一个参数并前移下标
        }
        if (value.empty() || value.size() > kMaxPathChars) {  // 空值或超 260 字符拒绝
            emit_log("ERROR", "fatal", 1, "empty or too long value for " + name, err_code("E_ARG", "invalid value"));
            return 1;
        }
        if (name == "--def") cli_def = value;  // 指定 .def 路径
        else if (name == "--cpp") cli_cpp = value;  // 指定 .cpp 路径
        else if (name == "--config") cli_config = value;  // 指定 JSON 配置路径，作为显式来源
        else cli_level = value;  // --log-level 最高优先级
    }
    if (!selftest) {  // CLI 模式只允许离线自检，避免误加载 DLL
        emit_log("ERROR", "fatal", 1, "--selftest is required in CLI mode", err_code("E_ARG", "missing --selftest"));
        return 1;
    }
    Config cfg;  // 局部配置对象
    const int rc = load_config(cli_config, cli_level, cfg);  // 合并配置并校验三项名称与级别
    return (rc != 0) ? rc : run_selftest(cli_def, cli_cpp, cfg);  // 配置失败透传，否则执行离线自检
}
#endif
```
条件：见卡头前提；本段另需以 `/DCSKF_CLI_TOOL=1` 编译为控制台工具，且调用方传入 `--selftest`；`stderr` 可写以输出结果。
检测/噪声：工具进程启动产生 Sysmon 1/4688，命令行含 `--selftest`/`--def`/`--cpp` 等参数；`fatal` 与 `selftest.*` 为程序自产日志，`--help` 与参数错误分支不加载 DLL、不创建子进程。

### 11. cskf-proxy.def：导出转发定义

本段给出 `cskf-proxy.def` 完整内容：`LIBRARY` 声明代理模块名，`EXPORTS` 中 `CskfDemoEntry = cskf-orig.CskfDemoEntry @1` 是核心转发条目（右栏写入导出表，代理内不需要该函数的实现，代理导出序号为 1），`CskfProxySelfCheck @2` 导出本地自检函数。注释中另给出按序号转发 `.<ordinal>` 与 `NONAME` 的等价写法；三个示例名须替换为自建 `<DLL_NAME>`、`<ORIG_DLL>`、`<EXPORT_NAME>` 后传给 `link /DEF` 或 `cl /LD /DEF`。

```def
; cskf-proxy.def 第 11/12 段：导出转发定义
; cskf-proxy.def — R-C2X-44 代理 DLL 导出定义
; 把 cskf-proxy 换成 <DLL_NAME>（不带 .dll），cskf-orig 换成 <ORIG_DLL>（不带 .dll、不带路径与点号），
; CskfDemoEntry 换成 <EXPORT_NAME>（须与自备原 DLL 的导出名和签名一致）。
; 注释以 ; 开头；.def 不支持 #ifdef 等预处理指令，不同构建配置需各自维护 .def。
; LIBRARY 指定生成的代理 DLL 内部模块名，须与 <DLL_NAME> 一致。
LIBRARY cskf-proxy

; EXPORTS 节逐行声明对外可见的导出；转发条目右栏在链接期写入导出表。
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
    ; x64 下 extern "C" 无名称修饰，因此无需写修饰名；@2 指定导出序号 2。
    CskfProxySelfCheck @2
```
条件：仅在隔离靶场使用自建 DLL 名称；`<ORIG_DLL>` 不得与 `<DLL_NAME>` 同名，转发目标不得夹带目录分隔符或 `.dll` 扩展名；若宿主静态导入原 DLL 的多个函数，本文件须逐个补出对应的 `<Func>=<ORIG_DLL>.<Func>` 行，否则宿主启动报缺少入口点。
检测/噪声：`dumpbin /exports <DLL_PATH>` 可见转发条目（左栏导出名、`= cskf-orig.CskfDemoEntry` 转发字符串与序号）；`dumpbin /imports <HOST_EXE>` 显示宿主仍只导入 `<DLL_NAME>`，转发解析发生在加载期而非链接期。`.def` 本身不产生运行时事件。

### 12. proxy-pragma.cpp：#pragma 等价转发片段

本段展示不依赖 `.def` 时的等价 `#pragma comment(linker, "/export:...")` 写法，与 `proxy.cpp` 第 1 段中的 pragma 声明一致。`CSKF_PSTR2`/`CSKF_PSTR` 两级字符串化宏把编译期默认宏拼成 `/export:<EXPORT_NAME>=<ORIG_DLL>.<EXPORT_NAME>`，由编译器写入 `.obj` 的 `drectve` 节供 `link.exe` 读取；第二条 pragma 导出本地自检函数并指定序号 2。构建时须与 `/DEF` 二选一，否则同一导出重复声明会触发 `LNK4197`。

```cpp
// proxy-pragma.cpp 第 12/12 段：#pragma 等价转发片段
// 与 .def 中 EXPORTS <EXPORT_NAME>=<ORIG_DLL>.<EXPORT_NAME> 等价的 pragma 写法。
// 编译器把 /export 选项写入 .obj 的 drectve 节，link.exe 在链接时读取，
// 因此 cl /LD 不传 /DEF 也能生成转发导出；宏必须是字符串字面量。
// 与 .def 构建互斥：若两边同时声明同一导出，链接器报 LNK4197 或导出表冲突。
#ifndef CSKF_NO_PRAGMA_EXPORTS
// 两级字符串化：CSKF_PSTR2 字符串化展开后的宏值，供 #pragma 拼接单个字符串字面量。
#define CSKF_PSTR2(x) #x
#define CSKF_PSTR(x) CSKF_PSTR2(x)
// 替换 CSKF_EXPORT_NAME_DEFAULT 与 CSKF_ORIG_DLL_DEFAULT 为自建名称；
// 目标不含路径与 .dll 扩展名，且不得指回 <DLL_NAME>。
// 右栏为链接期固定的转发字符串，代理内无需 <EXPORT_NAME> 的函数体。
#pragma comment(linker, "/export:" CSKF_EXPORT_NAME_DEFAULT "=" CSKF_ORIG_DLL_DEFAULT "." CSKF_EXPORT_NAME_DEFAULT)
// 本地自检函数；,@2 指定序号，若 .def 已导出同一符号必须定义 CSKF_NO_PRAGMA_EXPORTS
#pragma comment(linker, "/export:CskfProxySelfCheck,@2")
#endif
```
条件：仅用于自备 DLL 且不与 `/DEF` 同时导出同名符号，避免 `LNK4197` 重复导出；官方 `/EXPORT` 语法行未列出 `=` 转发形式，若所用 MSVC 工具集不接受该 pragma 则退回 `.def` 构建，写卡时未在本机编译核对。
检测/噪声：编译链接成功本身不产生主机遥测；生成 DLL 后用 `dumpbin /exports` 核对转发字符串，加载后的 Sysmon 7 与 `.def` 构建一致。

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
