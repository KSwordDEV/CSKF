# DLL 侧加载最小演示（自备宿主）（R-C2X-43）

语言/运行时：C++17（MSVC 19.3x，x64） ｜ 平台与架构：Windows 10 22H2 / Windows 11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.dll`；MSVC 19.3x（具体版本以 `cl` 输出为准） ｜ 前提与权限：已授权隔离测试机；普通用户读写自建测试目录；Sysmon 7/11 已按实验配置启用 ｜ 动作：自备宿主 `LoadLibraryW("<DLL_NAME>")` 按标准搜索顺序加载同目录代理 DLL，`DllMain(DLL_PROCESS_ATTACH)` 记录加载、导出 `<EXPORT_NAME>` 执行无害演示动作，并演示 `GetModuleFileNameW` 定位与 `SetDllDirectoryW` / `SetDefaultDllDirectories` 的影响 ｜ 占位符：`<HOST_EXE>`、`<DLL_NAME>`、`<EXPORT_NAME>`（另沿用 D02 通用 `<CONFIG_FILE>`、`<LOG_FILE>`、`<DLL_PATH>`） ｜ 证据状态：文档核对

## 用途与边界

本卡给出一组最小可编译的 C++17 自备宿主 EXE 与代理 DLL，用于解释 Windows 加载器如何按模块名命中宿主同目录的同名 DLL，以及 `DllMain` 与导出函数在加载链中的分工。宿主、代理 DLL 与测试目录均由本卡自建，属于 [D07 宿主清单与触发点](宿主清单与触发点.md) 第 2.1 节的「自建 Demo 宿主」类别，对应其中示例 A-1 的显式按名加载变体。

边界条件：

- 仅使用本卡自建的宿主 EXE 与代理 DLL，或已明确授权、源码可控的靶场自备宿主；目录与 ACL 由测试方在隔离机自建并自定，不写入系统目录或 PATH。
- 禁止把代理 DLL 放入任何第三方软件安装目录，禁止替换真实软件 DLL，不点名或针对第三方商业软件给出投毒步骤；不伪造、不改写、不冒用他人代码签名。
- `DllMain(DLL_PROCESS_ATTACH)` 中只做无害记录（保存模块句柄、自身路径、附加计数），不执行真实载荷；演示动作由 `<EXPORT_NAME>` 导出函数在加载器锁之外执行，内容仅为向 `stderr` 写一条 JSON Lines 记录，不落盘、不起线程、不联网、不改注册表。
- 只提交源码，不提交编译产物、测试 DLL 二进制、证书私钥与运行日志；证据状态为 `文档核对`，机制与事件号已对照 [D07 官方文档核对表](宿主清单与触发点.md)，自建宿主与事件组合尚未在隔离机实测。

## 调用链关键约定与易错点

### 标准 DLL 搜索顺序与已加载模块

安全 DLL 搜索模式（SafeDllSearchMode）自 Windows XP SP2 起默认开启。对未打包应用，以模块名调用 `LoadLibraryW` 时，加载器按以下顺序解析（完整顺序与例外见 [D07 第 6 节](宿主清单与触发点.md)）：

1. DLL 重定向（`<app>.exe.local` 文件或同名目录）；
2. API sets；
3. SxS 清单重定向；
4. 已加载模块列表；
5. Known DLLs（`HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\KnownDLLs`）；
6. 应用目录（宿主 EXE 所在目录）；
7. System32；
8. 16 位系统目录；
9. Windows 目录；
10. 当前目录（CWD）；
11. PATH 中的目录。

易错点：

- 应用目录在 System32、Windows、CWD、PATH 之前，因此把与 `<DLL_NAME>` 同名的自建 DLL 放在宿主同目录，通常先于系统目录或 PATH 命中；关闭 SafeDllSearchMode 时当前目录会前移到应用目录之后，但不要在生产机器关闭该模式。App Paths 只影响可执行程序查找，不参与 DLL 搜索顺序。
- 已加载同名模块不会重新加载：若进程地址空间中已存在同名基名模块，加载器直接复用该已加载模块，忽略磁盘上的新文件；`DllMain` 不会再次执行。因此每次对照实验都应启动新的宿主进程，而不是在同一进程里反复 `LoadLibraryW`。
- Known DLLs 优先于应用目录：`<DLL_NAME>` 必须选用自建、非 KnownDLLs 列表内的名称，否则加载器始终取系统副本。可用 `reg query "HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\KnownDLLs"` 核对。
- 位数与依赖必须一致：宿主与 DLL 同为 x64（或同为 x86）；位数不符时 `LoadLibraryW` 返回 NULL、`GetLastError()=193`；代理 DLL 缺少自身依赖时返回 `126`。可用 `dumpbin /dependents` 与 `dumpbin /exports` 核对。

### GetModuleFileNameW 定位与目录缓解

- 宿主在加载前调用 `GetModuleFileNameW(nullptr, ...)` 取得自身完整路径，再由路径切出应用目录：既可用于拼接 DLL 绝对路径（`absolute` 模式，绕过搜索顺序直接加载同目录文件），也可用于 `--selftest` 只读检查应用目录是否存在候选 DLL。加载成功后再次对 `LoadLibraryW` 返回的 `HMODULE` 调用 `GetModuleFileNameW`，可得到实际加载文件的全路径，用于与 Sysmon 7 的 `ImageLoaded` 对照。
- `SetDllDirectoryW(L"")` 从进程默认 DLL 搜索顺序中移除当前目录（CWD），不改变应用目录优先级；本卡 `no-cwd` 模式演示此调用的影响。进程结束前可用 `SetDllDirectoryW(nullptr)` 恢复默认搜索顺序。
- `SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)` 把进程后续默认搜索限定为应用目录、System32 与用户目录（`LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32 | LOAD_LIBRARY_SEARCH_USER_DIRS`），是当前目录与 PATH 侧加载的缓解手段，最低客户端为 Windows 8（Windows 7/Vista 需 KB2533623）。该调用在进程内不可回退到标准搜索路径，因此 `strict-dirs` 模式须在独立宿主进程中验证，每次对照都重新启动宿主。

### DllMain 加载器锁限制

OS 在执行 `DllMain` 时持有加载器锁（loader lock）。按 Microsoft《Dynamic-Link Library Best Practices》，`DllMain` 中禁止调用 `LoadLibrary`/`LoadLibraryEx`/`FreeLibrary`、禁止 `CreateThread`、禁止等待同步对象或调用可能间接请求这些操作的库函数（含 CRT 文件 I/O 与 COM），否则可能死锁或在进程初始化未完成时崩溃。

本卡的处理方式：`DllMain(DLL_PROCESS_ATTACH)` 只保存 `hModule`、调用 `GetModuleFileNameW` 读取自身路径（从进程已加载模块列表取值，不获取用户态锁）、调用 `DisableThreadLibraryCalls` 减少线程通知，并用 `InterlockedIncrement` 记录附加次数；`DLL_PROCESS_DETACH` 只做计数递减。向 `stderr` 写 JSON Lines 与全部演示动作都推迟到 `<EXPORT_NAME>` 导出函数，由宿主在 `LoadLibraryW` 返回之后、`GetProcAddress` 命中之后调用，此时已不在加载器锁内。

### 导出转发与签名校验

- PE 导出表项可写成转发器字符串（`OtherModule.ExportName`）。本卡在代理 DLL 中用 `#pragma comment(linker, "/EXPORT:CskfForwardedEntry=kernel32.GetCurrentProcessId")` 给出一个转发到系统导出的示例，`dumpbin /exports` 可看到 Forwarder 标注；宿主可用 `--call-forwarded` 验证转发入口可解析并调用。转发目标在 `GetProcAddress` 解析转发项时才被查找，与 `DllMain` 的加载器锁阶段分开。
- 转发不继承签名：Authenticode 校验作用于代理 DLL 文件自身，`Get-AuthenticodeSignature` 与 `WinVerifyTrust` 看到的仍是未签名或自签不受信的代理 PE，即使它把导出转发给 Microsoft 签名的系统 DLL 也是如此。签名宿主加载未签名或路径异常的代理 DLL，会形成 Sysmon 7 的 `Image` / `ImageLoaded` 签名与路径不一致。
- `<EXPORT_NAME>` 在代理 DLL 侧由编译宏 `CSKF_EXPORT_NAME` 决定（写入 PE 导出表，运行时不可更改），在宿主侧由命令行、环境变量、JSON 或编译宏解析后传给 `GetProcAddress`；两侧必须一致。任何对已签名 PE 的字节修改都会使签名失效，签名后不得再改文件（详见 D07 第 2.3 节与 R-C2X-50、51 规划）。

## 配置占位符与日志表

### 配置注入与优先级

按 [公共约定（R-C2X-D02）](../../../../../项目文档/代码卡组装/公共约定.md) 第 2.1、3.2、6.1 节，四层优先级由高到低为：命令行参数 > 环境变量 `CSKF_<NAME>` > JSON 配置文件字段 `<name>` > 编译期默认宏 `CSKF_<NAME>_DEFAULT`。`<DLL_NAME>`、`<EXPORT_NAME>`、`mode` 为本卡扩展占位符/选项，沿用同一合并规则；`<CONFIG_FILE>`、`<LOG_FILE>`、`<DLL_PATH>` 沿用 D02 第 2.4 节定义（默认配置路径 `./cskf.json`，默认日志路径 `./cskf.jsonl`；本卡默认把 JSON Lines 写到 `stderr`，可用 `2>` 重定向到 `<LOG_FILE>`，不主动写文件）。

| 占位符/选项 | 类型 | 默认值 | 取值范围与格式 | JSON 字段 | 环境变量 | 编译期宏 |
| --- | --- | --- | --- | --- | --- | --- |
| `<HOST_EXE>` | path | 无（编译产物） | 自建宿主 PE，x64，与 `<DLL_NAME>` 位数一致 | — | — | `/Fe:<HOST_EXE>` 指定 |
| `<DLL_NAME>` | string | 无（须注入） | 纯文件名，1–255 字符，不含 `\\`、`/`、`:`、`..`，以 `.dll` 结尾；非 KnownDLLs | `dll_name` | `CSKF_DLL_NAME` | `CSKF_DLL_NAME_DEFAULT`（宽字符串宏） |
| `<EXPORT_NAME>` | string | 无（须注入） | C 符号名，1–128 字符，`[A-Za-z_][A-Za-z0-9_]*`；DLL 侧为编译期标识符宏 | `export_name` | `CSKF_EXPORT_NAME` | `CSKF_EXPORT_NAME_DEFAULT`（宿主宽字符串宏）/ `CSKF_EXPORT_NAME`（DLL 标识符宏） |
| `mode` | enum | `relative` | `relative`、`absolute`、`no-cwd`、`strict-dirs` | `mode` | `CSKF_MODE` | `CSKF_MODE_DEFAULT` |
| `<CONFIG_FILE>` | path | `./cskf.json` | UTF-8 无 BOM JSON 对象，≤1 MiB；显式指定但不存在或不可读按 `E_ARG` 退出 | —（入口） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` |

JSON 示例（合法 JSON，不含真实地址与凭据；未知字段忽略并在 `WARN` 记一次，不打印字段值）：

```json
{
  "dll_name": "<DLL_NAME>",
  "export_name": "<EXPORT_NAME>",
  "mode": "relative"
}
```
条件：仅作字段与格式示例，不含真实模块名、路径、地址与凭据；实际使用时按四层优先级注入自建隔离靶场的值，用完删除，不提交入库。
检测/噪声：读取配置文件本身不产生系统遥测；未知字段只在 `config.warn` 记一次计数，不打印字段名与字段值。

### 退出码与错误短码

严格对齐 D02 第 5.1 节（0–4）：

| 退出码 | 短码 | 本卡触发条件 |
| --- | --- | --- |
| 0 | `E_OK` | `LoadLibraryW` 成功、`<EXPORT_NAME>` 返回 0、清理完成；或 `--selftest` 配置合法 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；显式 `--config` 路径不存在；`<DLL_NAME>` 或 `<EXPORT_NAME>` 非法；`mode` 越界；`LoadLibraryW` 返回 `GetLastError()` 2/126；`GetProcAddress` 未找到导出 |
| 2 | `E_NET` | 本卡无网络操作，不使用该分类 |
| 3 | `E_VERIFY` / `E_JSON` | JSON 语法错误、非 UTF-8、UTF-8 BOM、重复键、顶层非对象；字段类型不符；`GetLastError()=193`（位数不符）；`<EXPORT_NAME>` 返回非 0；`--selftest` 校验失败 |
| 4 | `E_PERM` | `SetDllDirectoryW`、`SetDefaultDllDirectories` 或 `LoadLibraryW` 返回 `GetLastError()=5` 等访问被拒；宿主路径或配置文件读取被拒 |

### stderr JSON Lines 字段

每行一个完整 JSON 对象，UTF-8 无 BOM，行尾 `\n`，单条 ≤4 KiB；固定字段每行必出，可选字段不适用时省略，不写 `null`。固定字段与可选字段定义见 D02 第 4.1 节；本卡声明 4 个扩展字段：`dll_name`、`export_name`、`mode`、`image_loaded`（均为占位符或本地自建路径，不含真实主机、用户名、凭据与密钥；日志不提交入库）。

| 字段 | 类型 | 约束与含义 |
| --- | --- | --- |
| `ts` | string | RFC 3339 UTC 毫秒时间戳，形如 `2026-12-22T08:00:00.123Z`，带 `Z` |
| `level` | string | `DEBUG`、`INFO`、`WARN`、`ERROR` |
| `component` | string | 宿主写 `host`，代理 DLL 写 `proxy` |
| `event` | string | 小写点分：`config.load`、`selftest.config`、`selftest.search`、`host.load`、`host.export`、`host.forward`、`host.done`、`host.cleanup`、`proxy.demo` |
| `session_id` | string | 本卡无会话上下文，固定 `""` |
| `task_id` | string | 本卡无任务上下文，固定 `""` |
| `rc` | integer | 本条事件结果码，0–4，与本卡退出码分类一致 |
| `msg` | string | 单行中文或英文短句，不含换行，≤256 字符 |
| `err` | string | 可选；错误短码加简短原因，如 `E_NOT_FOUND: LoadLibraryW failed, Win32=126` |
| `bytes` | integer | 可选；本次事件读写载荷字节数，本卡无害演示固定写 `0` |
| `dll_name` | string | 扩展；合并后的 `<DLL_NAME>` 纯文件名 |
| `export_name` | string | 扩展；合并后的 `<EXPORT_NAME>` 或固定转发入口名 |
| `mode` | string | 扩展；`relative`/`absolute`/`no-cwd`/`strict-dirs`/`standard-order`/`dll` |
| `image_loaded` | string | 扩展；`GetModuleFileNameW` 得到的宿主或实际加载 DLL 路径，只读校验时为候选路径 |

构建：MSVC 19.3x + Windows SDK 10.0.22621，`cl /nologo /EHsc /std:c++17 /W3 /DUNICODE /D_UNICODE /DCSKF_DLL_NAME_DEFAULT=L\"cskf-demo.dll\" /DCSKF_EXPORT_NAME_DEFAULT=L\"CskfDemoEntry\" /Fe:<HOST_EXE> cskf_sideload_host.cpp`（版本以 `cl` 输出为准，只产出源码不提交二进制）。
构建：MSVC 19.3x + Windows SDK 10.0.22621，`cl /nologo /EHsc /std:c++17 /W3 /LD /DUNICODE /D_UNICODE /DCSKF_EXPORT_NAME=CskfDemoEntry /Fe:<DLL_NAME> cskf_proxy_dll.cpp`；静态核对 `dumpbin /exports <DLL_NAME>`、`dumpbin /dependents <DLL_NAME>`（版本以 `cl` 输出为准，只产出源码不提交二进制）。

## 代码单元

源码按职责分为 8 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `cskf_sideload_host.cpp`（第 1–6 段）与 `cskf_proxy_dll.cpp`（第 1–2 段）。

### 1. cskf_sideload_host.cpp：文件头、编译期默认宏、配置结构体与 UTF-8/JSON/时间工具

本段给出 `cskf_sideload_host.cpp` 的编译前提、头文件、四个编译期默认宏、命令行/JSON/合并配置三组结构体，以及 `ToUtf8`、`EscapeJson`、`UtcNowIso8601` 三个基础工具。输入宽字符配置或时间戳来源，输出 UTF-8 文本与 RFC 3339 UTC 毫秒时间戳供 JSON Lines 日志使用；四个宏仅在更高优先级层未提供时兜底，宽字符转换失败返回空串使日志省略对应可选字段。

```cpp
// cskf_sideload_host.cpp 第 1/6 段：文件头、编译期默认宏、配置结构体与 UTF-8/JSON/时间工具
// =============================================================================
// 文件：cskf_sideload_host.cpp（自备宿主 EXE，编译产物 <HOST_EXE>）
// 用途：仅用于已授权隔离测试机的最小 DLL 侧加载演示宿主。
// 输入：<DLL_NAME>、<EXPORT_NAME>、mode（命令行 > CSKF_* > JSON > 编译宏）。
// 输出：stderr 上的 JSON Lines（D02 第 4.1 节字段 + 本卡 4 个扩展字段）。
// 依赖：Windows SDK 10.0.22621、MSVC 19.3x、kernel32.dll；无第三方库。
// 约束：不写真实地址/凭据/密钥；不修改系统目录、注册表与安全策略。
// =============================================================================
// windows.h 提供 Win32 API 与宽字符转换声明；以下标准库分别提供算法、定宽整数、格式化输出/日志、宽字符长度、文件流、迭代读取、字符串与字节向量。
#include <windows.h>
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

// 四个默认宏对应 D02 第 6.1 节；可由 /DCSKF_*_DEFAULT= 覆盖，空串与 L"relative" 仅作占位符，正式运行须由更高优先级层注入。
// 编译期默认宏留空：不把占位符真值硬编码进源码；宽字符串宏对应 D02 第 6.1 节注入方式。
#ifndef CSKF_DLL_NAME_DEFAULT
#define CSKF_DLL_NAME_DEFAULT L""
#endif
#ifndef CSKF_EXPORT_NAME_DEFAULT
#define CSKF_EXPORT_NAME_DEFAULT L""
#endif
#ifndef CSKF_MODE_DEFAULT
#define CSKF_MODE_DEFAULT L"relative"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT L"./cskf.json"
#endif

// CliArgs：记录命令行开关与各选项是否已显式给出，供四层配置合并识别最高优先级来源。
struct CliArgs {
    bool selftest = false, call_forwarded = false;
    bool has_config = false, has_dll_name = false, has_export_name = false, has_mode = false;
    std::wstring config, dll_name, export_name, mode;
};
// JsonVals：保存 JSON 文件层解析出的三个字符串字段及存在标记，供后续层覆盖。
struct JsonVals {
    bool has_dll_name = false, has_export_name = false, has_mode = false;
    std::wstring dll_name, export_name, mode;
};
// Config：四层合并后的运行配置，dll_name/export_name/mode 均需通过后续合法性校验。
struct Config {
    std::wstring dll_name, export_name, mode;
};

// ToUtf8：把宽字符串按 CP_UTF8 转为窄字节串，供 JSON Lines 日志与 GetProcAddress 使用。输入 std::wstring，返回 UTF-8 std::string；空输入或转换失败返回空串，调用方据此省略可选字段。
static std::string ToUtf8(const std::wstring& s) {
    if (s.empty()) return std::string();  // 空输入直接返回空串，避免无谓的系统调用
    // CP_UTF8 + 0：宽字符转 UTF-8；失败返回空串，调用方按日志字段省略处理。
    int n = WideCharToMultiByte(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0, nullptr, nullptr);  // 第一次调用取目标 UTF-8 字节数（不含结尾 NUL）
    if (n <= 0) return std::string();  // n<=0 表示转换失败，返回空串让调用方省略该字段
    std::string out(static_cast<size_t>(n), '\0');  // 按字节数分配输出缓冲并填 \0
    WideCharToMultiByte(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), &out[0], n, nullptr, nullptr);  // 第二次调用写入实际字节；失败时 out 保持全零，不影响日志结构
    return out;
}

// EscapeJson：转义 JSON 字符串内容（不含外层引号），处理反斜杠、双引号与 <0x20 控制字符，避免路径中的反斜杠破坏日志语法。输入原始字节串，返回可直接嵌入 "..." 的字符串。
static std::string EscapeJson(const std::string& s) {
    // JSON 字符串只允许转义控制字符、反斜杠与双引号；路径中的反斜杠必须转义。
    static const char kHex[] = "0123456789abcdef";  // 小写十六进制字符表，用于 \u00xx 控制字符转义
    std::string out;
    out.reserve(s.size() + 8);  // 预留 8 字节余量，减少逐字符追加时的重分配
    for (unsigned char c : s) {  // 按无符号字节遍历，避免高位字节被当作负字符
        if (c == '\\' || c == '"') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }  // 反斜杠与双引号必须加反斜杠转义
        else if (c < 0x20) {  // C0 控制字符不可直接出现在 JSON 字符串中
            out += "\\u00";  // 统一写成 \u00 加两位十六进制
            out.push_back(kHex[(c >> 4) & 0xF]);
            out.push_back(kHex[c & 0xF]);
        } else out.push_back(static_cast<char>(c));
    }
    return out;
}

// UtcNowIso8601：生成 RFC 3339 UTC 毫秒时间戳 YYYY-MM-DDTHH:MM:SS.mmmZ。输入系统时钟，返回定长字符串作为每条日志的 ts 字段。
static std::string UtcNowIso8601() {
    FILETIME ft{};  // FILETIME 为 100 ns 间隔的 UTC 时间
    GetSystemTimePreciseAsFileTime(&ft);  // GetSystemTimePreciseAsFileTime 提供毫秒精度 UTC（Windows 8+）
    SYSTEMTIME st{};  // 转换为便于取年月日与时分秒的 SYSTEMTIME
    FileTimeToSystemTime(&ft, &st);
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",  // 四位年、两位月日时分秒、三位毫秒并带 Z 后缀
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return std::string(buf);
}
```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，四个默认宏由构建行 `/DCSKF_*_DEFAULT=` 注入，未注入时仅作占位符。
检测/噪声：无独立行为，随主流程（配置合并与宿主加载）触发；本段只有编译期声明与纯内存转换，不产生文件、进程或模块加载事件。

### 2. cskf_sideload_host.cpp：JSON Lines 输出、环境变量读取与参数校验工具

本段实现 `Emit` 与一组辅助校验函数：`GetEnvW` 读取非空环境变量，`AsciiIequals`/`IsValidDllName`/`IsValidExportName`/`IsValidMode` 约束四层合并后的取值，`ParentDir` 从宿主全路径切出应用目录，`MapWin32Error` 将 `LoadLibraryW` 的 Win32 错误码映射为 D02 退出码 1/3/4 与 `E_*` 短码。日志固定字段每行必出，可选字段非空才写、不写 `null`。

```cpp
// cskf_sideload_host.cpp 第 2/6 段：JSON Lines 输出、环境变量读取与参数校验工具
// Emit：向 stderr 输出一行 D02 第 4.1 节 JSON Lines。输入 level/event/rc/msg 与可选 err、dll_name、export_name、mode、image_loaded；固定字段每行必出，可选字段非空才追加，不写 null；无返回值，写失败不改变退出码。
static void Emit(const char* level, const char* event, int rc, const std::string& msg,
                 const char* err = nullptr, const std::string& dll_name = {},
                 const std::string& export_name = {}, const std::string& mode = {},
                 const std::string& image_loaded = {}) {
    // 固定字段每行必出；可选字段不适用时省略，不写 null（D02 第 4.1 节）。
    std::string line = "{\"ts\":\"" + UtcNowIso8601() + "\",\"level\":\"" + level +  // 固定字段按 ts、level、component=host、event、空 session_id/task_id、rc、msg 顺序拼接
        "\",\"component\":\"host\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + EscapeJson(msg) + "\"";
    if (err && *err) line += ",\"err\":\"" + EscapeJson(err) + "\"";  // err 非空才写，保留 E_*: Win32=... 便于按短码判读
    if (!dll_name.empty()) line += ",\"dll_name\":\"" + EscapeJson(dll_name) + "\"";  // 扩展字段 dll_name/export_name/mode/image_loaded 均做 JSON 转义
    if (!export_name.empty()) line += ",\"export_name\":\"" + EscapeJson(export_name) + "\"";
    if (!mode.empty()) line += ",\"mode\":\"" + EscapeJson(mode) + "\"";
    if (!image_loaded.empty()) line += ",\"image_loaded\":\"" + EscapeJson(image_loaded) + "\"";
    line += "}\n";  // 行尾 \n 保证一行一条 JSON
    std::fwrite(line.data(), 1, line.size(), stderr);  // 写 stderr（可由调用方 2> 重定向到 <LOG_FILE>）
    std::fflush(stderr);  // 立即刷新，避免进程退出前日志滞留在缓冲区
}

// GetEnvW：读取宽字符环境变量到 out。输入变量名，返回 true 表示变量存在且非空（空值按未设置处理），false 表示未设置、读取失败或长度异常。
static bool GetEnvW(const wchar_t* name, std::wstring& out) {
    DWORD n = GetEnvironmentVariableW(name, nullptr, 0);  // 先查询所需缓冲字符数（含 NUL）；0 表示未设置或空值
    if (n == 0) return false;  // 未设置或空值均视为未设置
    std::wstring buf(static_cast<size_t>(n), L'\0');
    DWORD got = GetEnvironmentVariableW(name, &buf[0], n);  // 二次调用读取实际内容；got>=n 表示被截断或失败
    if (got == 0 || got >= n) return false;
    buf.resize(got);  // 去掉结尾 NUL 占用的长度
    return !buf.empty();
}

// AsciiIequals：仅对 ASCII 字母做大小写不敏感比较。输入两个宽字符串，长度或字符不同返回 false，用于 .dll 后缀判定。
static bool AsciiIequals(const std::wstring& a, const std::wstring& b) {
    if (a.size() != b.size()) return false;  // 长度不同直接判不等
    for (size_t i = 0; i < a.size(); ++i) {
        wchar_t x = (a[i] >= L'A' && a[i] <= L'Z') ? static_cast<wchar_t>(a[i] - L'A' + L'a') : a[i];  // 仅把 A-Z 折成 a-z，其他码元原样比较
        wchar_t y = (b[i] >= L'A' && b[i] <= L'Z') ? static_cast<wchar_t>(b[i] - L'A' + L'a') : b[i];
        if (x != y) return false;
    }
    return true;
}

// IsValidDllName：校验 <DLL_NAME> 为 1–255 字符的纯 .dll 文件名，不含分隔符、盘符与 ".."，确保 relative/no-cwd/strict-dirs 真正走搜索顺序而非全路径加载；返回 bool。
static bool IsValidDllName(const std::wstring& s) {
    // 仅允许纯文件名：阻止目录穿越与全路径，使 relative/no-cwd/strict-dirs 真正走搜索顺序。
    if (s.empty() || s.size() > 255) return false;  // 拒绝空串与超长文件名
    if (s.find(L'\\') != std::wstring::npos || s.find(L'/') != std::wstring::npos) return false;  // 反斜杠与正斜杠均禁止，排除相对/绝对路径
    if (s.find(L':') != std::wstring::npos || s.find(L"..") != std::wstring::npos) return false;  // 盘符冒号与 ".." 均禁止，防止路径穿越
    if (s.size() < 4) return false;  // 长度须容纳至少 4 字符的 ".dll" 后缀与一个文件名字符
    return AsciiIequals(s.substr(s.size() - 4), L".dll");  // 后缀 .dll 不区分 ASCII 大小写
}

// IsValidExportName：校验 <EXPORT_NAME> 为 1–128 字符的 C 标识符，供 GetProcAddress 按 PE 导出名查找，避免把路径或特殊字符传入；返回 bool。
static bool IsValidExportName(const std::wstring& s) {
    // GetProcAddress 按 PE 导出名查找；限定为 C 标识符，避免把路径或特殊字符传入。
    if (s.empty() || s.size() > 128) return false;  // 长度上限 128，与卡头配置表一致
    wchar_t c0 = s[0];  // 首字符不得为数字
    if (!((c0 >= L'A' && c0 <= L'Z') || (c0 >= L'a' && c0 <= L'z') || c0 == L'_')) return false;  // 首字符限定字母或下划线
    for (size_t i = 1; i < s.size(); ++i) {
        wchar_t c = s[i];  // 其余字符限定字母、数字或下划线
        bool ok = (c >= L'A' && c <= L'Z') || (c >= L'a' && c <= L'z') ||
                  (c >= L'0' && c <= L'9') || c == L'_';
        if (!ok) return false;
    }
    return true;
}

// IsValidMode：校验 mode 属于 relative/absolute/no-cwd/strict-dirs 四种取值之一；返回 bool。
static bool IsValidMode(const std::wstring& s) {
    return s == L"relative" || s == L"absolute" || s == L"no-cwd" || s == L"strict-dirs";
}

// ParentDir：从 GetModuleFileNameW 得到的完整路径切出宿主所在目录，找不到分隔符返回 "."，盘符根 "C:\" 保留反斜杠；返回目录宽字符串。
static std::wstring ParentDir(const std::wstring& full) {
    // 由 GetModuleFileNameW 得到的应用目录切出宿主所在目录；找不到分隔符时返回 "."。
    size_t pos = full.find_last_of(L"\\/");
    if (pos == std::wstring::npos) return L".";
    if (pos == 2 && full.size() > 2 && full[1] == L':') return full.substr(0, 3);  // 查找最后一个目录分隔符
    return full.substr(0, pos);  // 盘符根（如 C:\）直接保留含反斜杠的三字符前缀
}

// MapWin32Error：把 LoadLibraryW 的 Win32 错误码映射为 D02 退出码（1/3/4）与 E_* 短码文本；输入错误码与输出 err 引用，返回 rc。
static int MapWin32Error(DWORD e, std::string& err) {
    // 按 D02 第 5.1 节把 Win32 错误映射到 0–4 退出码与 E_* 短码。
    const char* code = "E_VERIFY";  // 默认按 E_VERIFY(3) 归类（如 193 位数不符）
    int rc = 3;
    if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND || e == ERROR_MOD_NOT_FOUND) {  // 2/3/126 属文件缺失或模块/依赖未找到，归 E_NOT_FOUND(1)
        code = "E_NOT_FOUND"; rc = 1;
    } else if (e == ERROR_ACCESS_DENIED) {  // 5 为访问被拒，归 E_PERM(4)
        code = "E_PERM"; rc = 4;
    }
    err = std::string(code) + ": LoadLibraryW failed, Win32=" + std::to_string(e);  // 保留原始 Win32 数值供排查，不调用 FormatMessage
    return rc;
}
```
条件：见卡头前提；本段另需 `stderr` 可写（被 `2>` 重定向时由调用方把 `<LOG_FILE>` 放在自建测试目录），`<DLL_NAME>` 须为自建、非 KnownDLLs 的纯文件名。
检测/噪声：`Emit` 输出本程序自产 JSON Lines 而非系统遥测；`GetEnvW` 读取进程环境变量属本机操作，不产生 Sysmon 事件。

### 3. cskf_sideload_host.cpp：最小 JSON 扫描器与字符串/未知值解析

本段实现 `ParseHex4` 与 `JsonScanner`：`ParseString` 解码 JSON 字符串及 `\uXXXX` 代理对，`SkipValue` 仅做语法校验并跳过未知字段的值（不记录也不打印值）。输入已校验为 UTF-8 无 BOM 的配置文本，输出解码后的字符串或推进扫描位置；未闭合字符串、未转义控制字符、非法转义、非法数字或字面量均返回 false，由 `ParseJsonObject` 归 `E_JSON`。

```cpp
// cskf_sideload_host.cpp 第 3/6 段：最小 JSON 扫描器与字符串/未知值解析
// -----------------------------------------------------------------------------
// 最小 JSON 对象扫描器：只用于读取本卡用到的顶层字符串字段。
// D02 第 3.2 节要求：BOM/非 UTF-8/语法错/重复键 → E_JSON(3)；字段类型不符 → E_VERIFY(3)。
// -----------------------------------------------------------------------------
// ParseHex4：从 s[i] 起读取 \uXXXX 的 4 位十六进制码元写入 cp。输入字符串与位置引用，成功返回 true 且 i 前进 4 位；不足 4 位或遇非法字符返回 false。
static bool ParseHex4(const std::wstring& s, size_t& i, unsigned& cp) {
    // 读取 \uXXXX 的 4 位十六进制；失败返回 false，i 不保证回滚。
    cp = 0;  // 先清零码元，失败时 i 不保证回滚，调用方随即终止解析
    if (i + 4 > s.size()) return false;  // 剩余字符不足 4 位直接失败
    for (int k = 0; k < 4; ++k) {  // 逐位左移 4 位拼装 16 位码元
        wchar_t h = s[i++];
        cp <<= 4;
        if (h >= L'0' && h <= L'9') cp |= static_cast<unsigned>(h - L'0');  // '0'..'9' 直接减去字符零
        else if (h >= L'a' && h <= L'f') cp |= static_cast<unsigned>(h - L'a' + 10);  // 'a'..'f' 加 10
        else if (h >= L'A' && h <= L'F') cp |= static_cast<unsigned>(h - L'A' + 10);  // 'A'..'F' 同样加 10
        else return false;
    }
    return true;
}

// JsonScanner：单遍扫描本卡 JSON 顶层字符串字段的轻量词法器，持有文本引用与当前位置 i；只解码字符串值，数字/布尔/null/对象/数组仅跳过并做语法校验。
struct JsonScanner {
    const std::wstring& s;
    size_t i = 0;
    // 构造函数：保存待解析文本的引用，不复制内容；调用期间 text 须保持有效。
    explicit JsonScanner(const std::wstring& text) : s(text) {}

    // SkipWs：跳过 JSON 允许的空格、制表、回车与换行；无返回值。
    void SkipWs() {
        while (i < s.size() && (s[i] == L' ' || s[i] == L'\t' || s[i] == L'\r' || s[i] == L'\n')) ++i;  // 只跳过 RFC 8259 的四种空白字符
    }

    // ParseString：从当前双引号起解析 JSON 字符串并解码转义写入 out。返回 true 表示遇到闭合引号；未闭合、未转义控制字符或非法转义返回 false。
    bool ParseString(std::wstring& out) {
        if (i >= s.size() || s[i] != L'"') return false;  // 字符串必须以双引号起始
        ++i;  // 消费起始引号
        out.clear();  // 清空输出，避免残留上次解析结果
        while (i < s.size()) {
            wchar_t c = s[i++];
            if (c == L'"') return true;  // 未转义双引号标志字符串结束
            if (static_cast<unsigned>(c) < 0x20) return false;  // 未转义控制字符（<0x20）在 JSON 中非法
            if (c != L'\\') {
                out.push_back(c);
                continue;  // 普通字符原样写入（含 UTF-8 多字节序列）
            }
            if (i >= s.size()) return false;  // 反斜杠后必须有转义字符
            wchar_t e = s[i++];  // 读取转义类别
            switch (e) {
            case L'"': out.push_back(L'"'); break;  // 简单单字符转义：引号、反斜杠、斜杠、退格、换页、换行、回车、制表
            case L'\\': out.push_back(L'\\'); break;
            case L'/': out.push_back(L'/'); break;
            case L'b': out.push_back(L'\b'); break;
            case L'f': out.push_back(L'\f'); break;  // \n/\r/\t 等转义还原为对应宽字符
            case L'n': out.push_back(L'\n'); break;
            case L'r': out.push_back(L'\r'); break;
            case L't': out.push_back(L'\t'); break;
            case L'u': {
                // \uXXXX 直接作为 UTF-16 码元写入 std::wstring；高代理后紧跟低代理即构成增补字符。
                unsigned cp = 0;
                if (!ParseHex4(s, i, cp)) return false;  // 4 位十六进制非法则整个字符串失败
                out.push_back(static_cast<wchar_t>(cp));  // 写入高代理或 BMP 码元
                if (cp >= 0xD800 && cp <= 0xDBFF && i + 6 <= s.size() &&  // 高代理后紧跟 \u 时才尝试配对低代理
                    s[i] == L'\\' && s[i + 1] == L'u') {
                    size_t save = i;  // 保存位置，低代理非法时回滚
                    i += 2;
                    unsigned low = 0;
                    if (ParseHex4(s, i, low) && low >= 0xDC00 && low <= 0xDFFF)  // 仅当低代理落在 DC00..DFFF 才追加，组成增补字符
                        out.push_back(static_cast<wchar_t>(low));
                    else i = save;  // 配对失败回滚到 \u 之前，避免错误消费后续字符
                }
                break;
            }
            default: return false;  // 未知转义字符按语法错误拒绝
            }
        }
        return false;  // 文本耗尽仍未闭合引号
    }

    // SkipValue：跳过未知字段的值（字符串/对象/数组/数字/true/false/null），只校验语法、不解析内容也不记录值，满足 D02 第 4.3 节脱敏要求；返回 true 表示值合法。
    bool SkipValue() {
        // 未知字段的值跳过，不解析内容也不打印值（D02 第 4.3 节脱敏要求）。
        SkipWs();  // 跳过值前空白
        if (i >= s.size()) return false;
        wchar_t c = s[i];
        if (c == L'"') {  // 字符串值由 ParseString 校验并丢弃解码结果
            std::wstring tmp;
            return ParseString(tmp);
        }
        if (c == L'{' || c == L'[') {  // 对象或数组：按括号深度跳过并保持字符串感知
            const wchar_t open = c;  // 记录起始括号与期望的闭合括号
            const wchar_t close = (c == L'{') ? L'}' : L']';
            int depth = 0;  // 同类型括号嵌套深度计数
            while (i < s.size()) {
                wchar_t x = s[i];
                if (x == L'"') {  // 字符串内部括号不参与深度计数
                    std::wstring tmp;
                    if (!ParseString(tmp)) return false;
                    continue;
                }
                if (x == open) { ++depth; ++i; }  // 同类型起始符使深度加一
                else if (x == close) {  // 闭合符使深度减一
                    --depth;
                    ++i;
                    if (depth == 0) return true;  // 深度归零即完整跳过该嵌套值
                } else {
                    ++i;
                }
            }
            return false;
        }
        if (c == L'-' || (c >= L'0' && c <= L'9')) {  // 数字词法：可选负号、整数、可选小数与可选指数
            size_t start = i;  // 记录起始位置用于确认确实消费了数字字符
            if (s[i] == L'-') ++i;
            while (i < s.size() && (s[i] >= L'0' && s[i] <= L'9')) ++i;
            if (i < s.size() && s[i] == L'.') { ++i; while (i < s.size() && s[i] >= L'0' && s[i] <= L'9') ++i; }  // 小数点后至少一个数字
            if (i < s.size() && (s[i] == L'e' || s[i] == L'E')) {  // 指数标记 e/E
                ++i;
                if (i < s.size() && (s[i] == L'+' || s[i] == L'-')) ++i;
                while (i < s.size() && s[i] >= L'0' && s[i] <= L'9') ++i;
            }
            return i > start;
        }
        for (const wchar_t* lit : { L"true", L"false", L"null" }) {  // 字面量 true/false/null
            size_t n = std::wcslen(lit);
            if (s.compare(i, n, lit) == 0) { i += n; return true; }  // 前缀匹配即整体消费该字面量
        }
        return false;  // 以上均不匹配则值非法
    }
};
```
条件：见卡头前提；本段另需输入文本已由 `LoadConfigFile` 限制在 1 MiB 内且为合法 UTF-8 无 BOM。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生文件、进程或网络事件。

### 4. cskf_sideload_host.cpp：顶层 JSON 对象解析与配置文件读取

本段实现 `ParseJsonObject` 与 `LoadConfigFile`：按二进制读取配置文件，限制 ≤1 MiB、拒绝 UTF-8 BOM 与非法 UTF-8，再解析顶层对象并把 `dll_name`/`export_name`/`mode` 三个已知字符串字段写入 `JsonVals`，未知字段仅计数并跳过其值。显式 `--config` 或 `CSKF_CONFIG` 路径不可读返回 1（`E_ARG`），默认路径不存在时跳过文件层；语法/重复键/编码错误与字段类型不符返回 3（`E_JSON`/`E_VERIFY`）。

```cpp
// cskf_sideload_host.cpp 第 4/6 段：顶层 JSON 对象解析与配置文件读取
// ParseJsonObject：解析顶层 JSON 对象并把已知字符串字段写入 jv，统计未知字段数。输入宽字符文本与输出 jv/err/unknown_count；返回 0 成功，3 表示语法错误/重复键（E_JSON）或已知字段类型不符（E_VERIFY）。
static int ParseJsonObject(const std::wstring& text, JsonVals& jv, std::string& err,
                           int& unknown_count) {
    // 顶层必须是单个 JSON 对象；重复键按 E_JSON(3)，已知字段类型不符按 E_VERIFY(3)。
    JsonScanner js(text);  // 构造扫描器，位置从 0 开始
    js.SkipWs();
    if (js.i >= text.size() || text[js.i] != L'{') { err = "E_JSON: top level is not an object"; return 3; }  // 顶层必须是单个对象，否则 E_JSON(3)
    ++js.i;
    std::vector<std::wstring> keys;  // 记录已出现的键以检测重复键
    while (true) {
        js.SkipWs();
        if (js.i < text.size() && text[js.i] == L'}') { ++js.i; break; }  // 空对象 {} 直接合法结束
        std::wstring key;
        if (!js.ParseString(key)) { err = "E_JSON: invalid member key"; return 3; }  // 键必须是合法 JSON 字符串
        if (std::find(keys.begin(), keys.end(), key) != keys.end()) { err = "E_JSON: duplicate key"; return 3; }  // 重复键按 E_JSON 拒绝
        keys.push_back(key);
        js.SkipWs();
        if (js.i >= text.size() || text[js.i] != L':') { err = "E_JSON: missing colon"; return 3; }  // 键后必须紧跟冒号
        ++js.i;
        js.SkipWs();
        bool known = (key == L"dll_name" || key == L"export_name" || key == L"mode");  // 白名单：仅本卡三个配置字段
        if (known) {
            std::wstring val;
            if (!js.ParseString(val)) { err = "E_VERIFY: field must be a string"; return 3; }  // 已知字段必须是字符串，否则按 E_VERIFY(3) 拒绝且不打印字段值
            if (key == L"dll_name") { jv.dll_name = val; jv.has_dll_name = true; }  // 分别写入 JsonVals 并置存在标记
            else if (key == L"export_name") { jv.export_name = val; jv.has_export_name = true; }
            else { jv.mode = val; jv.has_mode = true; }
        } else {
            ++unknown_count; // 未知字段忽略且其值不打印（D02 第 4.3 节）
            if (!js.SkipValue()) { err = "E_JSON: invalid value"; return 3; }  // 未知字段的值仍需语法合法，否则 E_JSON(3)
        }
        js.SkipWs();
        if (js.i >= text.size()) { err = "E_JSON: unexpected end of object"; return 3; }  // 值后缺少逗号或右花括号即提前结束
        if (text[js.i] == L',') { ++js.i; continue; }  // 逗号分隔下一成员
        if (text[js.i] == L'}') { ++js.i; break; }  // 右花括号结束对象
        err = "E_JSON: expected comma or closing brace";
        return 3;
    }
    js.SkipWs();
    if (js.i != text.size()) { err = "E_JSON: trailing content after object"; return 3; }  // 对象后只允许空白，尾随内容归 E_JSON
    return 0;
}

// LoadConfigFile：读取并校验 JSON 配置文件。输入路径与 required（显式指定为 true）、输出 jv/err/unknown_count；返回 0 成功、1 表示显式路径不可读（E_ARG）、3 表示超 1 MiB/BOM/非法 UTF-8/JSON 错误（E_JSON/E_VERIFY）。
static int LoadConfigFile(const std::wstring& path, bool required, JsonVals& jv,
                          std::string& err, int& unknown_count) {
    // 显式指定的路径不存在按 E_ARG(1)；默认路径不存在时跳过文件层（D02 第 3.2 节）。
    std::ifstream f(path, std::ios::binary);  // 二进制模式读取，避免换行转换破坏字节校验
    if (!f) {
        if (required) { err = "E_ARG: explicit --config path not readable"; return 1; }  // 显式指定的路径不可读按 E_ARG(1)
        return 0;  // 默认路径不存在时跳过文件层，交由更低优先级层兜底
    }
    std::string bytes((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());  // 一次性读入全部字节，随后按大小与编码校验
    if (bytes.size() > 1024ULL * 1024ULL) { err = "E_JSON: config exceeds 1 MiB"; return 3; }  // <CONFIG_FILE> 上限 1 MiB
    if (bytes.size() >= 3 &&  // 拒绝 UTF-8 BOM（EF BB BF）
        static_cast<unsigned char>(bytes[0]) == 0xEF &&
        static_cast<unsigned char>(bytes[1]) == 0xBB &&
        static_cast<unsigned char>(bytes[2]) == 0xBF) {
        err = "E_JSON: UTF-8 BOM is not allowed";
        return 3;
    }
    int wlen = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes.data(),  // MB_ERR_INVALID_CHARS 严格校验 UTF-8，拒绝非法字节序列
                                   static_cast<int>(bytes.size()), nullptr, 0);
    if (wlen <= 0) { err = "E_JSON: invalid UTF-8"; return 3; }  // 转换失败归 E_JSON(3)
    std::wstring text(static_cast<size_t>(wlen), L'\0');  // 按所需宽字符数分配缓冲
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes.data(),
                        static_cast<int>(bytes.size()), &text[0], wlen);
    return ParseJsonObject(text, jv, err, unknown_count);  // 交给对象解析器提取字段并统计未知字段
}
```
条件：见卡头前提；本段另需显式 `--config`/`CSKF_CONFIG` 路径存在且可读，配置文件为 UTF-8 无 BOM JSON 对象且 ≤1 MiB。
检测/噪声：读取 JSON 配置属于本机文件访问，不产生目标侧改动；未知字段只记一次计数 WARN 且不打印字段值，本段不调用 `LoadLibraryW`。

### 5. cskf_sideload_host.cpp：命令行解析与标准搜索顺序只读自检

本段实现 `ParseCli` 与 `SelfTestSearch`：前者解析 `--selftest`、`--call-forwarded` 及四个带值选项，未知参数或缺值返回 1（`E_ARG`）；后者按标准 DLL 搜索顺序列出应用目录、System32、Windows 目录、CWD 与 PATH 下的候选路径，只用 `GetFileAttributesW` 做存在性检查。不调用 `LoadLibraryW`、不写文件，也不模拟 KnownDLLs 与进程内已加载模块列表；命中候选记 `WARN` 并附候选路径，未命中记 `WARN`/`rc=1`。

```cpp
// cskf_sideload_host.cpp 第 5/6 段：命令行解析与标准搜索顺序只读自检
// ParseCli：解析命令行开关与带值选项到 CliArgs。输入 argc/argv 与输出 cli/err；返回 0 成功，1 表示未知参数或缺值（E_ARG），err 记录原因。
static int ParseCli(int argc, wchar_t** argv, CliArgs& cli, std::string& err) {
    // 只解析本卡使用的参数；未知参数、缺值按 E_ARG(1) 退出。
    for (int i = 1; i < argc; ++i) {  // 从第一个用户参数开始逐项解析
        const std::wstring a = argv[i];
        // need_value lambda：读取当前选项的下一个参数到 dst 并前移循环下标 i；缺值时写入 E_ARG 错误并返回 false。
        auto need_value = [&](std::wstring& dst) -> bool {
            if (i + 1 >= argc) { err = "E_ARG: missing value for " + ToUtf8(a); return false; }
            dst = argv[++i];
            return true;
        };
        if (a == L"--selftest") { cli.selftest = true; continue; }  // --selftest：只做配置与候选路径只读检查
        if (a == L"--call-forwarded") { cli.call_forwarded = true; continue; }  // --call-forwarded：加载后额外解析转发导出
        std::wstring* dst = nullptr;  // dst 指向待写入的字符串字段，flag 标记显式来源
        bool* flag = nullptr;
        if (a == L"--config") { dst = &cli.config; flag = &cli.has_config; }  // 四个带值选项分别对应配置入口、DLL 名、导出名与加载模式
        else if (a == L"--dll-name") { dst = &cli.dll_name; flag = &cli.has_dll_name; }
        else if (a == L"--export-name") { dst = &cli.export_name; flag = &cli.has_export_name; }
        else if (a == L"--mode") { dst = &cli.mode; flag = &cli.has_mode; }
        else { err = "E_ARG: unknown argument " + ToUtf8(a); return 1; }  // 其他参数一律按 E_ARG 拒绝
        if (!need_value(*dst)) return 1;  // 缺值直接返回 1
        *flag = true;  // 取到值后标记该选项已显式给出
    }
    return 0;
}

// SelfTestSearch：--selftest 的只读候选搜索检查。输入 <DLL_NAME>，按标准搜索顺序列出候选并用 GetFileAttributesW 检查存在性；不调用 LoadLibraryW、不写文件，也不模拟 KnownDLLs 与已加载模块列表；无返回值，仅输出 selftest.search 日志。
static void SelfTestSearch(const std::wstring& dll_name) {
    // 只读校验：按标准搜索顺序列出候选路径并用 GetFileAttributesW 检查存在性。
    // 不调用 LoadLibraryW、不写文件；不模拟 KnownDLLs 与进程内已加载模块列表。
    std::vector<std::wstring> candidates;  // 候选路径列表与 MAX_PATH 缓冲
    wchar_t buf[MAX_PATH] = {};
    // add lambda：把目录与 dll_name 拼成候选路径加入列表；不校验目录是否存在。
    auto add = [&](const std::wstring& dir) { candidates.push_back(dir + L"\\" + dll_name); };
    if (GetModuleFileNameW(nullptr, buf, MAX_PATH) > 0) add(ParentDir(buf));  // 应用目录（标准搜索顺序第 6 项）
    if (GetSystemDirectoryW(buf, MAX_PATH) > 0) add(buf);  // System32（第 7 项）
    if (GetWindowsDirectoryW(buf, MAX_PATH) > 0) add(buf);  // Windows 目录（第 9 项）
    if (GetCurrentDirectoryW(MAX_PATH, buf) > 0) add(buf);  // 当前目录（第 10 项，SafeDllSearchMode 默认开启时）
    DWORD plen = GetEnvironmentVariableW(L"PATH", nullptr, 0);  // 先取 PATH 长度以分配缓冲
    if (plen > 0) {
        std::wstring path(static_cast<size_t>(plen), L'\0');
        if (GetEnvironmentVariableW(L"PATH", &path[0], plen) > 0) {  // 读取 PATH 环境变量，按分号拆分
            size_t start = 0;
            while (start < path.size()) {  // 逐段处理 PATH 目录
                size_t sep = path.find(L';', start);  // 查找下一个分号；末尾无分号时取到字符串结尾
                if (sep == std::wstring::npos) sep = path.size();
                if (sep > start) add(path.substr(start, sep - start));  // 跳过空段，加入非空的 PATH 目录
                start = sep + 1;
            }
        }
    }
    for (const auto& c : candidates) {  // 按候选顺序检查首个存在且非目录的文件
        DWORD attr = GetFileAttributesW(c.c_str());  // 只查文件属性，不打开、不加载
        if (attr != INVALID_FILE_ATTRIBUTES && !(attr & FILE_ATTRIBUTE_DIRECTORY)) {  // 排除目录项，命中即记录候选路径并结束
            Emit("WARN", "selftest.search", 0, "candidate found in standard search order (read-only)",  // mode=standard-order，image_loaded 为只读候选路径
                 nullptr, ToUtf8(dll_name), {}, "standard-order", ToUtf8(c));
            return;
        }
    }
    Emit("WARN", "selftest.search", 1, "no candidate DLL found in standard search order",  // 未发现候选时记 WARN/rc=1，但 --selftest 仍返回 0
         "E_NOT_FOUND: no candidate DLL", ToUtf8(dll_name), {}, "standard-order", {});
}
```
条件：见卡头前提；本段另需命令行参数合法，`--selftest` 只读检查不要求候选 DLL 存在。
检测/噪声：`--selftest` 只产生宿主进程创建与目录/文件属性读取，不产生 Sysmon 7（`ImageLoaded`）；`selftest.search` 为本程序自产 WARN 日志，`image_loaded` 为只读候选路径而非实际加载路径。

### 6. cskf_sideload_host.cpp：宿主入口：四层配置合并、模式准备、加载与清理

`wmain` 串联自备宿主完整调用链：命令行解析与四层配置合并校验 → `GetModuleFileNameW(nullptr)` 定位宿主目录 → `--selftest` 只读分派 → `no-cwd`/`strict-dirs` 搜索目录准备 → 按 `relative`/`absolute` 选定目标并 `LoadLibraryW` → 对返回 `HMODULE` 再取实际加载路径 → `GetProcAddress` 调用 `<EXPORT_NAME>`，可选验证转发入口 `CskfForwardedEntry` → `cleanup` 统一 `FreeLibrary` 与目录恢复。配置/加载/导出/权限失败分别返回 1/3/4，成功返回 0。

```cpp
// cskf_sideload_host.cpp 第 6/6 段：宿主入口：四层配置合并、模式准备、加载与清理
// wmain：自备宿主入口。依次完成命令行解析、四层配置合并与校验、宿主自身路径定位、--selftest 分派、模式相关搜索目录准备、LoadLibraryW 加载、导出调用与清理；返回 D02 退出码 0–4。
int wmain(int argc, wchar_t** argv) {
    CliArgs cli;
    std::string err;
    int rc = ParseCli(argc, argv, cli, err);  // 第一步：解析命令行，未知参数或缺值直接退出 1
    if (rc != 0) {
        Emit("ERROR", "config.load", 1, "command line parsing failed", err.c_str());  // 配置加载阶段的 ERROR 事件，err 字段携带 E_ARG 原因
        return 1;
    }

    // 配置入口路径同样按四层优先级：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT。
    std::wstring config_path = CSKF_CONFIG_DEFAULT;  // 配置入口按 --config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT 三层解析
    std::wstring env_config;
    if (GetEnvW(L"CSKF_CONFIG", env_config)) config_path = env_config;  // 环境变量非空才覆盖编译期默认路径
    if (cli.has_config) config_path = cli.config;  // 命令行显式 --config 优先级最高

    // 第 4 层：编译期默认宏；第 3 层：JSON 文件；第 2 层：环境变量；第 1 层：命令行。
    Config cfg;  // 四层合并：编译期宏(4) → JSON(3) → 环境变量(2) → 命令行(1)
    cfg.dll_name = CSKF_DLL_NAME_DEFAULT;  // 第 4 层兜底值均为占位符，正式运行需显式注入
    cfg.export_name = CSKF_EXPORT_NAME_DEFAULT;
    cfg.mode = CSKF_MODE_DEFAULT;
    JsonVals jv;
    int unknown_count = 0;
    // 显式 --config 或非空 CSKF_CONFIG 视为必读路径，不存在按 E_ARG(1)；默认路径不存在则跳过文件层
    rc = LoadConfigFile(config_path, cli.has_config || !env_config.empty(),
                        jv, err, unknown_count);
    if (rc != 0) {
        Emit("ERROR", "config.load", rc, "configuration file rejected", err.c_str());  // 配置读取/解析失败按返回码 1 或 3 退出，不进入加载流程
        return rc;
    }
    if (unknown_count > 0) Emit("WARN", "config.load", 0, "unknown JSON fields ignored");  // 未知字段只记一次 WARN 且不打印字段名与值（D02 第 4.3 节）
    if (jv.has_dll_name) cfg.dll_name = jv.dll_name;  // 第 3 层：JSON 文件层覆盖编译期默认
    if (jv.has_export_name) cfg.export_name = jv.export_name;
    if (jv.has_mode) cfg.mode = jv.mode;

    std::wstring v;  // 第 2 层：CSKF_* 环境变量覆盖 JSON 层
    if (GetEnvW(L"CSKF_DLL_NAME", v)) cfg.dll_name = v;
    if (GetEnvW(L"CSKF_EXPORT_NAME", v)) cfg.export_name = v;
    if (GetEnvW(L"CSKF_MODE", v)) cfg.mode = v;
    if (cli.has_dll_name) cfg.dll_name = cli.dll_name;  // 第 1 层：命令行覆盖此前所有层
    if (cli.has_export_name) cfg.export_name = cli.export_name;
    if (cli.has_mode) cfg.mode = cli.mode;

    const std::string u_dll = ToUtf8(cfg.dll_name);  // 转为 UTF-8 以便写入日志与传给 GetProcAddress
    const std::string u_exp = ToUtf8(cfg.export_name);
    const std::string u_mode = ToUtf8(cfg.mode);
    if (!IsValidDllName(cfg.dll_name)) {  // <DLL_NAME> 必须是纯 .dll 文件名，拒绝路径穿越与全路径
        Emit("ERROR", "config.load", 1, "invalid or missing <DLL_NAME>",
             "E_ARG: dll_name must be a bare .dll filename", u_dll, u_exp, u_mode);
        return 1;
    }
    if (!IsValidExportName(cfg.export_name)) {  // <EXPORT_NAME> 必须是 C 标识符
        Emit("ERROR", "config.load", 1, "invalid or missing <EXPORT_NAME>",
             "E_ARG: export_name must be a C identifier", u_dll, u_exp, u_mode);
        return 1;
    }
    if (!IsValidMode(cfg.mode)) {  // mode 必须是四种加载模式之一
        Emit("ERROR", "config.load", 1, "invalid mode",
             "E_ARG: mode not in allowed set", u_dll, u_exp, u_mode);
        return 1;
    }
    Emit("INFO", "config.load", 0, "configuration merged", nullptr, u_dll, u_exp, u_mode);  // 合并完成事件带三个扩展字段，不含真实主机信息

    // GetModuleFileNameW(nullptr) 定位宿主自身：应用目录是标准搜索顺序的第 6 项。
    wchar_t host_path[MAX_PATH] = {};
    if (GetModuleFileNameW(nullptr, host_path, MAX_PATH) == 0) {  // 取宿主路径失败按 E_VERIFY(3) 退出
        Emit("ERROR", "host.load", 3, "GetModuleFileNameW failed for host image",
             "E_VERIFY: host image path unavailable", u_dll, u_exp, u_mode);
        return 3;
    }
    const std::wstring host_dir = ParentDir(host_path);  // 切出应用目录供 absolute 模式拼接与 --selftest 对照

    if (cli.selftest) {
        // --selftest 只读校验：配置合法即返回 0；候选 DLL 不存在时记 WARN/rc=1，不加载、不写文件。
        Emit("INFO", "selftest.config", 0, "read-only configuration check passed",
             nullptr, u_dll, u_exp, u_mode, ToUtf8(host_path));
        SelfTestSearch(cfg.dll_name);
        return 0;
    }

    // 模式相关准备：no-cwd 与 strict-dirs 均改变进程级搜索行为，每次对照须启动新进程。
    if (cfg.mode == L"no-cwd") {  // no-cwd 模式：先从默认搜索顺序移除当前目录
        // 空字符串从默认搜索顺序中移除当前目录；可在进程内用 nullptr 恢复。
        if (!SetDllDirectoryW(L"")) {  // 空字符串仅移除 CWD；失败按 E_PERM(4) 退出
            Emit("ERROR", "host.load", 4, "SetDllDirectoryW failed",
                 "E_PERM: cannot remove current directory from search order", u_dll, u_exp, u_mode);
            return 4;
        }
    } else if (cfg.mode == L"strict-dirs") {  // strict-dirs 模式：限定搜索为应用目录、System32 与用户目录
        // 把后续默认搜索限定为应用目录、System32、用户目录；进程内不可回退到标准顺序。
        if (!SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)) {  // 进程内不可回退到标准搜索顺序，失败按 E_PERM(4) 退出
            Emit("ERROR", "host.load", 4, "SetDefaultDllDirectories failed",
                 "E_PERM: cannot apply restricted search directories", u_dll, u_exp, u_mode);
            return 4;
        }
    }

    // absolute 模式：用宿主目录拼接绝对路径，绕过搜索顺序直接验证同目录命中；
    // 其余模式：仅传纯模块名，由加载器按当前生效的搜索顺序解析。
    // 目录末尾已带分隔符时不重复拼接，避免双反斜杠
    const std::wstring sep =
        (!host_dir.empty() && (host_dir.back() == L'\\' || host_dir.back() == L'/')) ? L"" : L"\\";
    // absolute 传宿主目录+文件名的绝对路径；其余模式仅传纯模块名，由加载器解析
    const std::wstring load_target =
        (cfg.mode == L"absolute") ? (host_dir + sep + cfg.dll_name) : cfg.dll_name;
    Emit("DEBUG", "host.load", 0, "calling LoadLibraryW",  // 调用加载器前的 DEBUG 事件，便于与 Sysmon 7 时间对齐
         nullptr, u_dll, u_exp, u_mode);

    HMODULE h = LoadLibraryW(load_target.c_str());  // 按当前生效的搜索顺序加载代理 DLL（或绝对路径直接加载）
    std::string u_loaded;  // 保留实际加载路径缓存与结果码，供日志和清理阶段使用
    int result = 0;
    if (!h) {  // 加载失败：把 GetLastError() 映射为 1/3/4 并跳到统一清理
        std::string load_err;
        result = MapWin32Error(GetLastError(), load_err);  // 2/3/126 归 E_NOT_FOUND(1)，5 归 E_PERM(4)，193 归 E_VERIFY(3)
        Emit("ERROR", "host.load", result, "LoadLibraryW failed",
             load_err.c_str(), u_dll, u_exp, u_mode);
        goto cleanup;
    }
    // 对返回的 HMODULE 再取一次路径，得到实际加载文件全路径，可与 Sysmon 7 ImageLoaded 对照。
    {
        wchar_t loaded_path[MAX_PATH] = {};
        if (GetModuleFileNameW(h, loaded_path, MAX_PATH) > 0) u_loaded = ToUtf8(loaded_path);  // 取路径失败时 u_loaded 留空，日志省略该可选字段
    }

    // 块作用域避免 goto cleanup 跳过下方局部变量初始化（C++ 语法约束）。
    {
    // GetProcAddress 使用窄字节（ANSI/UTF-8）导出名；参数来自合并后的 <EXPORT_NAME>。
    FARPROC proc = GetProcAddress(h, u_exp.c_str());  // 在已加载模块的 PE 导出表中按窄字节名查找导出
    if (!proc) {
        Emit("ERROR", "host.export", 1, "export not found",  // 导出未命中按 E_NOT_FOUND(1) 退出
             "E_NOT_FOUND: GetProcAddress failed", u_dll, u_exp, u_mode, u_loaded);
        result = 1;
        goto cleanup;
    }
    // 与 DLL 侧 extern "C" int WINAPI <EXPORT_NAME>(void) 的调用约定保持一致（x64 统一，x86 需 __stdcall）。
    if (reinterpret_cast<int (WINAPI*)()>(proc)() != 0) {
        Emit("ERROR", "host.export", 3, "demo export returned non-zero",  // 导出返回非 0 表示演示动作失败，归 E_VERIFY(3)
             "E_VERIFY: proxy export reported failure", u_dll, u_exp, u_mode, u_loaded);
        result = 3;
        goto cleanup;
    }
    Emit("INFO", "host.export", 0, "demo export returned 0",  // 导出成功返回 0（E_OK）
         nullptr, u_dll, u_exp, u_mode, u_loaded);

    if (cli.call_forwarded) {  // 可选转发入口验证，由 --call-forwarded 触发
        // 可选：验证代理 DLL 的转发导出入口；不记录返回值，避免写入 PID 等单机信息。
        FARPROC fwd = GetProcAddress(h, "CskfForwardedEntry");  // 解析代理 DLL 的 PE 导出转发器 CskfForwardedEntry
        if (!fwd) {  // 转发入口未解析到按 E_NOT_FOUND(1) 退出
            Emit("ERROR", "host.forward", 1, "forwarded export not found",
                 "E_NOT_FOUND: GetProcAddress(CskfForwardedEntry) failed",
                 u_dll, "CskfForwardedEntry", u_mode, u_loaded);
            result = 1;
            goto cleanup;
        }
        (void)reinterpret_cast<DWORD (WINAPI*)()>(fwd)();  // 只验证可调用，不记录返回值，避免写入 PID 等单机信息
        Emit("INFO", "host.forward", 0, "forwarded export resolved and called",
             nullptr, u_dll, "CskfForwardedEntry", u_mode, u_loaded);
    }
    Emit("INFO", "host.done", 0, "sideload demo completed",  // 主流程完成事件
         nullptr, u_dll, u_exp, u_mode, u_loaded);
    }

cleanup:  // 正常与失败分支共用清理标签
    // 正常返回与失败分支共用清理：FreeLibrary 触发 DLL_PROCESS_DETACH（本卡仅递减计数）；
    // no-cwd 模式恢复当前目录搜索；strict-dirs 不可回退，只能随进程结束释放。
    if (h) (void)FreeLibrary(h);  // 仅在 h 非空时释放模块，避免重复卸载
    if (cfg.mode == L"no-cwd") (void)SetDllDirectoryW(nullptr);  // 仅 no-cwd 模式恢复 CWD 搜索，传 nullptr 回到默认顺序
    // 成功路径记录清理完成；失败路径沿用已输出的 ERROR 事件
    if (result == 0)
        Emit("DEBUG", "host.cleanup", 0, "library freed and process state restored",
             nullptr, u_dll, u_exp, u_mode, u_loaded);
    return result;  // 返回 0–4 退出码；局部对象随函数退出析构
}
```
条件：见卡头前提；本段另需宿主与代理 DLL 位数一致且 `<DLL_NAME>` 非 KnownDLLs；`no-cwd`/`strict-dirs` 须在独立宿主进程中验证，每次对照重新启动宿主。
检测/噪声：Sysmon 7（`Image`=宿主、`ImageLoaded`=实际加载 DLL、`Hashes`/`Signed`/`SignatureStatus`）与 Sysmon 11（DLL 落地）；`--selftest` 只产生进程创建与文件读取，不产生 7；stderr JSON Lines 为无害演示日志，含 `dll_name`、`export_name`、`mode`、`image_loaded`。

### 7. cskf_proxy_dll.cpp：文件头、导出名宏、全局状态与日志工具

本段给出 `cskf_proxy_dll.cpp` 的编译前提、编译期导出名宏 `CSKF_EXPORT_NAME` 与两层字符串化宏、由 `DllMain` 填充的三个全局状态变量，以及 `ToUtf8`、`EscapeJson`、`UtcNowIso8601`、`Emit`、`BaseName` 五个工具。输入宽字符路径与日志参数，输出 `stderr` 上的 JSON Lines（`component=proxy`，`bytes>=0` 才写）；本段不执行任何模块加载或演示动作。

```cpp
// cskf_proxy_dll.cpp 第 1/2 段：文件头、导出名宏、全局状态与日志工具
// =============================================================================
// 文件：cskf_proxy_dll.cpp（自建代理 DLL，编译产物 <DLL_NAME>）
// 用途：仅用于已授权隔离测试机的无害最小代理 DLL。
// 输入：编译宏 CSKF_EXPORT_NAME（决定 PE 导出表中的导出函数名）。
// 输出：stderr 上的 JSON Lines（D02 第 4.1 节字段 + 本卡 4 个扩展字段）。
// 边界：DllMain 只做状态记录；导出函数只写一条日志，不执行真实载荷。
// 依赖：Windows SDK 10.0.22621、MSVC 19.3x、kernel32.dll；无第三方库。
// =============================================================================
// CSKF_EXPORT_NAME 是编译期标识符宏，决定 PE 导出表中的导出函数名，须与宿主侧 <EXPORT_NAME> 一致；未定义时默认 CskfDemoEntry。
#ifndef CSKF_EXPORT_NAME
#define CSKF_EXPORT_NAME CskfDemoEntry  // 编译期标识符而非字符串；构建行 /DCSKF_EXPORT_NAME= 覆盖
#endif

// CSKF_STR / CSKF_STR2 两层宏展开：先展开 CSKF_EXPORT_NAME 为标识符，再字符串化为字面量，供日志 export_name 字段使用。
#define CSKF_STR2(x) #x
#define CSKF_STR(x) CSKF_STR2(x)  // 两层展开避免得到字面量 "CSKF_EXPORT_NAME"

// windows.h 提供 Win32 API；以下标准库提供定宽整数、snprintf/日志写入与宽字符串处理。
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <string>

// 以下全局变量由 DllMain 在加载器锁内记录，供导出函数读取；g_attach_count 用原子操作避免线程竞争。
static HMODULE g_self = nullptr;  // 保存 DllMain 收到的本模块句柄
static wchar_t g_dll_path[MAX_PATH] = {};  // DllMain 用 GetModuleFileNameW 填入的本 DLL 完整路径
static volatile LONG g_attach_count = 0;  // 原子附加计数，用于校验 DllMain 已执行

// ToUtf8：把宽字符串转为 UTF-8，供 stderr JSON Lines 输出。输入 std::wstring，返回 UTF-8 字符串，空输入或转换失败返回空串。
static std::string ToUtf8(const std::wstring& s) {
    if (s.empty()) return std::string();  // 空输入直接返回空串
    int n = WideCharToMultiByte(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0, nullptr, nullptr);  // 第一次调用取 UTF-8 所需字节数
    if (n <= 0) return std::string();  // 转换失败返回空串，调用方省略对应字段
    std::string out(static_cast<size_t>(n), '\0');  // 按字节数分配输出缓冲
    WideCharToMultiByte(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), &out[0], n, nullptr, nullptr);  // 第二次调用写入字节；失败时 out 保持全零
    return out;
}

// EscapeJson：转义 JSON 字符串内容（反斜杠、双引号与 <0x20 控制字符）。输入原始字节串，返回可嵌入 "..." 的字符串。
static std::string EscapeJson(const std::string& s) {
    static const char kHex[] = "0123456789abcdef";  // 小写十六进制表，用于 \u00xx 控制字符
    std::string out;
    out.reserve(s.size() + 8);  // 预留扩容余量
    for (unsigned char c : s) {  // 按无符号字节遍历
        if (c == '\\' || c == '"') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }  // 反斜杠与双引号必须转义
        else if (c < 0x20) {  // C0 控制字符使用 \u00xx 表示
            out += "\\u00";
            out.push_back(kHex[(c >> 4) & 0xF]);
            out.push_back(kHex[c & 0xF]);
        } else out.push_back(static_cast<char>(c));
    }  // 可打印字节与 UTF-8 多字节原样保留
    return out;
}

// UtcNowIso8601：生成 RFC 3339 UTC 毫秒时间戳 YYYY-MM-DDTHH:MM:SS.mmmZ，作为每条日志的 ts 字段。
static std::string UtcNowIso8601() {
    FILETIME ft{};  // FILETIME 为 100 ns 间隔的 UTC 时间
    GetSystemTimePreciseAsFileTime(&ft);  // 取高精度 UTC 时间（Windows 8+）
    SYSTEMTIME st{};  // 转为 SYSTEMTIME 便于格式化
    FileTimeToSystemTime(&ft, &st);
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",  // 四位年、两位月日时分秒、三位毫秒并带 Z
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return std::string(buf);
}

// Emit：向 stderr 输出一行 D02 第 4.1 节 JSON Lines。输入 level/event/rc/msg 与可选 err/dll_name/export_name/mode/image_loaded/bytes；component 固定为 proxy，bytes>=0 才写；无返回值，写失败不改变导出函数返回值。
static void Emit(const char* level, const char* event, int rc, const std::string& msg,
                 const char* err = nullptr, const std::string& dll_name = {},
                 const std::string& export_name = {}, const std::string& mode = {},
                 const std::string& image_loaded = {}, int bytes = -1) {
    // bytes 为本次事件读写的载荷字节数；本卡无害演示固定记 0（D02 第 4.1 节）。
    std::string line = "{\"ts\":\"" + UtcNowIso8601() + "\",\"level\":\"" + level +  // 固定字段：ts、level、component=proxy、event、空 session_id/task_id、rc、msg
        "\",\"component\":\"proxy\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + EscapeJson(msg) + "\"";
    if (err && *err) line += ",\"err\":\"" + EscapeJson(err) + "\"";  // 可选 err 非空才写并转义
    if (!dll_name.empty()) line += ",\"dll_name\":\"" + EscapeJson(dll_name) + "\"";  // 扩展字段非空才写
    if (!export_name.empty()) line += ",\"export_name\":\"" + EscapeJson(export_name) + "\"";
    if (!mode.empty()) line += ",\"mode\":\"" + EscapeJson(mode) + "\"";
    if (!image_loaded.empty()) line += ",\"image_loaded\":\"" + EscapeJson(image_loaded) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);  // bytes>=0 才输出；本卡无害演示固定写 0
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);  // 写 stderr，可由宿主 2> 重定向到 <LOG_FILE>
    std::fflush(stderr);  // 立即刷新，保证日志及时可见
}

// BaseName：从完整路径中取文件名部分。输入宽字符全路径，返回最后一个目录分隔符之后的子串（无分隔符时原样返回）。
static std::wstring BaseName(const std::wstring& full) {
    size_t pos = full.find_last_of(L"\\/");  // 查找最后一个目录分隔符
    return (pos == std::wstring::npos) ? full : full.substr(pos + 1);  // 无分隔符返回完整输入，否则返回文件名部分
}
```
条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，`/DCSKF_EXPORT_NAME=` 须与宿主侧 `<EXPORT_NAME>` 一致。
检测/噪声：无独立行为，随主流程（`DllMain` 与 `<EXPORT_NAME>` 导出调用）触发；本段只含编译期声明与纯内存日志工具，不产生文件、进程或模块加载事件。

### 8. cskf_proxy_dll.cpp：DllMain 状态记录、导出转发与无害演示导出

本段包含 `DllMain`、PE 导出转发器声明与 `<EXPORT_NAME>` 导出函数：`DllMain(DLL_PROCESS_ATTACH)` 在加载器锁内只保存 `hModule`、自身路径与原子附加计数并调用 `DisableThreadLibraryCalls`，`DLL_PROCESS_DETACH` 只递减计数；`CskfForwardedEntry` 转发到 `kernel32.GetCurrentProcessId`；导出函数在加载器锁之外先校验附加计数，再写一条 `proxy.demo` 日志。附加状态缺失返回 3（`E_VERIFY`），成功返回 0（`E_OK`）。

```cpp
// cskf_proxy_dll.cpp 第 2/2 段：DllMain 状态记录、导出转发与无害演示导出
// DllMain：加载器锁内的模块状态记录入口。输入 hModule、ul_reason_for_call 与保留参数；固定返回 TRUE。仅保存句柄、路径与原子计数，禁止 LoadLibrary/FreeLibrary/CreateThread/等待同步对象/CRT 文件 I/O/COM 以避免加载器锁死锁。
BOOL APIENTRY DllMain(HMODULE hModule, DWORD ul_reason_for_call, LPVOID) {
    // 加载器锁限制：此处只保存模块句柄、路径与计数。
    // 禁止在此调用 LoadLibraryW/LoadLibraryEx/FreeLibrary、CreateThread、
    // 等待同步对象、CRT 文件 I/O 或 COM，否则可能死锁。
    // GetModuleFileNameW 从进程已加载模块列表读取信息，不获取用户态锁；
    // DisableThreadLibraryCalls 减少线程附加/分离通知，也不获取用户态锁。
    switch (ul_reason_for_call) {  // 只处理进程附加与分离，线程通知已在附加时禁用
    case DLL_PROCESS_ATTACH:  // DLL_PROCESS_ATTACH：记录模块状态
        g_self = hModule;  // 保存模块句柄供本模块后续使用
        if (GetModuleFileNameW(hModule, g_dll_path, MAX_PATH) == 0) g_dll_path[0] = L'\0';  // 从已加载模块列表读取自身路径，不获取用户态锁；失败则清空缓冲
        (void)DisableThreadLibraryCalls(hModule);  // 禁用线程附加/分离通知，减少加载器锁内回调
        InterlockedIncrement(&g_attach_count);  // 原子递增附加计数，供导出函数确认 DllMain 已执行
        break;
    case DLL_PROCESS_DETACH:  // DLL_PROCESS_DETACH：仅递减计数，不做任何 I/O 或卸载调用
        // 清理阶段只递减计数，不做任何 I/O 或模块卸载调用。
        InterlockedDecrement(&g_attach_count);  // 与附加计数配对，保持计数平衡
        break;
    default:  // 线程附加/分离等其余原因无需处理
        break;
    }
    return TRUE;  // 任何原因都返回 TRUE，不阻断加载
}

// #pragma comment(linker, ...) 在 PE 导出表写入转发器 CskfForwardedEntry=kernel32.GetCurrentProcessId，仅在 GetProcAddress 解析转发项时查找目标，与 DllMain 阶段分离；转发不继承目标 DLL 的 Authenticode 签名。
// 导出转发示例：把 CskfForwardedEntry 转发到系统 kernel32.GetCurrentProcessId。
// dumpbin /exports 可观察 Forwarder 标注；宿主 --call-forwarded 可验证解析与调用。
// 转发不继承目标 DLL 的 Authenticode 签名，签名校验始终针对本代理 DLL 文件自身。
#pragma comment(linker, "/EXPORT:CskfForwardedEntry=kernel32.GetCurrentProcessId")

// CSKF_EXPORT_NAME：由宿主在加载器锁之外通过 GetProcAddress 调用的无害导出函数。输入/输出均为 void，返回 int（0=E_OK，3=E_VERIFY）。先校验 DllMain 附加计数，再向 stderr 写一条 proxy.demo JSON Lines，不落盘、不起线程、不联网、不改注册表。
extern "C" __declspec(dllexport) int WINAPI CSKF_EXPORT_NAME(void) {
    // 此函数由宿主在 LoadLibraryW 返回后、加载器锁之外通过 GetProcAddress 调用。
    // 演示动作仅为记录并输出一条 JSON Lines，不执行真实载荷、不创建线程、不联网。
    if (InterlockedCompareExchange(&g_attach_count, 0, 0) <= 0) {  // 原子读取附加计数；<=0 表明 DllMain 未记录附加，拒绝执行演示
        Emit("ERROR", "proxy.demo", 3, "DLL_PROCESS_ATTACH was not recorded",  // 校验失败日志归 E_VERIFY(3)，不写 dll_name 等字段
             "E_VERIFY: attach state missing");
        return 3;  // 返回退出码 3（E_VERIFY）
    }
    const std::wstring wpath(g_dll_path);  // 把 DllMain 记录的路径转成 std::wstring
    const std::string dll_name = ToUtf8(BaseName(wpath));  // 取纯文件名作为 dll_name 扩展字段，避免暴露完整路径之外的信息
    Emit("INFO", "proxy.demo", 0,  // export_name 用两层宏展开后的导出名字符串；mode=dll，bytes=0 表明无载荷字节
         "harmless demo action: export called outside loader lock",
         nullptr, dll_name, CSKF_STR(CSKF_EXPORT_NAME), "dll", ToUtf8(wpath), 0);
    return 0;  // 演示动作完成，返回 0（E_OK）
}
```
条件：见卡头前提；本段另需 `DllMain(DLL_PROCESS_ATTACH)` 已执行且 `<EXPORT_NAME>` 与宿主一致；转发目标仅用于观察 PE Forwarder，不指向第三方软件 DLL。
检测/噪声：Sysmon 7 记录宿主 `Image` 与本代理 DLL `ImageLoaded`（未签名或自签不受信路径，签名状态与宿主不一致）；Sysmon 11 记录 DLL 落地；stderr 的 `proxy.demo` 仅含无害日志，`bytes=0` 表明无载荷字节写入。

## 预期行为与失败分支

| 场景 | 预期行为 | 退出码/短码与判读 |
| --- | --- | --- |
| 默认 `relative` 模式 | 宿主 `LoadLibraryW("<DLL_NAME>")` 按标准搜索顺序命中宿主同目录代理 DLL；`DllMain(DLL_PROCESS_ATTACH)` 记录路径，宿主调用 `<EXPORT_NAME>`，代理输出 `proxy.demo`，宿主输出 `host.done` 后 `FreeLibrary` | 0 / `E_OK`；Sysmon 7 的 `ImageLoaded` 指向同目录代理 DLL，与宿主签名不一致 |
| `absolute` 模式 | 宿主用 `GetModuleFileNameW` 定位自身目录并拼接绝对路径加载同一个 DLL，绕过搜索顺序 | 0 / `E_OK`；`ImageLoaded` 相同，用于与 `relative` 对照，证明相对名命中来自应用目录优先 |
| `no-cwd` 模式 | 宿主先调用 `SetDllDirectoryW(L"")` 移除当前目录，再以纯模块名加载；DLL 在宿主目录时仍命中，若 DLL 只在 CWD 则不再命中 | 0 / `E_OK` 或 1 / `E_NOT_FOUND`；体现当前目录从搜索顺序中被移除 |
| `strict-dirs` 模式 | 宿主调用 `SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_DEFAULT_DIRS)` 后仅搜索应用目录、System32、用户目录；DLL 在宿主目录时仍命中，在 CWD 或 PATH 目录时不再命中 | 0 / `E_OK` 或 1 / `E_NOT_FOUND`；缓解路径需新进程验证，进程内不可回退 |
| `--selftest` | 只读校验配置与标准搜索顺序候选，输出 `selftest.config`、`selftest.search`；不调用 `LoadLibraryW`、不写文件 | 配置合法返回 0 / `E_OK`；未发现候选 DLL 时 `selftest.search` 记 `WARN`、`rc=1`、`E_NOT_FOUND` |
| `--call-forwarded` | 额外解析并调用 `CskfForwardedEntry`，验证 PE 导出转发可用；不记录其返回值 | 0 / `E_OK`；转发失败返回 1 / `E_NOT_FOUND` |
| DLL 缺失或 `GetProcAddress` 未命中 | `LoadLibraryW` 返回 NULL（`GetLastError()` 2/126）或导出名不一致；失败后释放已加载模块并恢复 `no-cwd` 的目录设置 | 1 / `E_NOT_FOUND`；按 stderr `err` 字段区分文件不存在与导出缺失 |
| 位数不符或自身依赖缺失 | `GetLastError()=193` 或 `126`；`dumpbin /dependents` 可定位缺失依赖 | 3 / `E_VERIFY`（193）/ 1 / `E_NOT_FOUND`（126） |
| JSON 非法、BOM、重复键、字段类型不符 | 解析阶段直接退出，不调用 `LoadLibraryW` | 3 / `E_JSON` 或 `E_VERIFY`；显式 `--config` 不存在为 1 / `E_ARG` |
| 访问被拒 | `SetDllDirectoryW`、`SetDefaultDllDirectories` 或 `LoadLibraryW` 返回 `ERROR_ACCESS_DENIED` | 4 / `E_PERM`；核对目录 ACL 与安全软件拦截记录，不关闭安全软件以保证成功 |
| `--selftest` 命中系统目录同名 DLL | 只读候选顺序显示 System32 命中而非宿主目录 | 仍返回 0（配置合法），但 `selftest.search` 的 `image_loaded` 指向系统路径；应更换 `<DLL_NAME>`，避免 KnownDLLs 或系统既有同名模块 |

## 对应检测观测

观测前按 [D07 第 5.1 节](宿主清单与触发点.md) 在隔离测试机启用 Sysmon `ImageLoad`（事件 7 默认关闭）与 `FileCreate`（事件 11），并按宿主进程名过滤；事件日志通道为 `Microsoft-Windows-Sysmon/Operational`，时间戳 UTC。

| 事件/数据源 | 关注字段 | 判读与误报条件 |
| --- | --- | --- |
| Sysmon 7（Image loaded） | `Image`（宿主 `<HOST_EXE>` 全路径）、`ImageLoaded`（实际加载 `<DLL_NAME>` 全路径）、`ProcessGuid`、`Hashes`、`Signed`、`Signature`、`SignatureStatus`、`OriginalFileName` | 宿主 `Signed=true` 而 `ImageLoaded` 为宿主同目录/可写目录下 `Signed=false` 或自签不受信 DLL，且与基线 `Hashes` 不一致；`SetDllDirectoryW("")` / `SetDefaultDllDirectories` 生效后同一加载不再出现。先用 Sysmon 1 的 `ProcessGuid` 锁定宿主再关联 7；Sysmon 7 签名字段异步生成，可能为 `Unavailable`，须结合 `Get-AuthenticodeSignature` 与哈希补判 |
| Sysmon 11（File created） | `TargetFilename`、`Image`、`Hashes` | 代理 DLL 与宿主落地到自建测试目录；若把 stderr 重定向到 `<LOG_FILE>`，日志文件落地也会产生该事件，属预期噪声 |
| Sysmon 1（Process create）与 Security 4688 | Sysmon 1：`Image`、`CommandLine`、`ParentImage`、`Hashes`、`ProcessGuid`；4688：`New Process Name`、`Creator Process Name`、`Process Command Line` | 记录宿主启动与 `--mode`/`--dll-name` 参数；4688 命令行需开启「Include command line in process creation events」否则为空 |
| DLL 签名校验（主机侧只读核对） | `Get-AuthenticodeSignature -FilePath <DLL_NAME>` 的 `Status`、`StatusMessage`、`SignerCertificate`；`WinVerifyTrust` 返回码；`dumpbin /exports` 的 Forwarder | `WinVerifyTrust` 返回 0 才受信，其余按失败处理；转发导出不继承 `kernel32` 的签名；自签测试证书仅装在隔离机测试存储，`Status=Valid` 只表示本机信任链与哈希通过，不代表安全软件放行 |
| ATT&CK 技术映射 | T1574.001（DLL Search Order Hijacking，对应纯模块名搜索顺序命中）、T1574.002（DLL Side-Loading，对应签名宿主加载未签名代理 DLL） | 库内 Windows 白加黑检测映射文件尚未入库，规则与映射位置：写卡时回填；库内已有 T1574.001 标签的筛选模块见 [7_image_load/include_suspicious_location.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_suspicious_location.xml) 与 [模块化Sysmon检测配置-olafhartong/README.md](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md) |

## 清理与回滚

本卡不改动注册表、服务、计划任务、证书与系统安全配置，清理范围限于自建目录与进程：

1. 等待宿主进程退出（本卡为短生命周期控制台进程；若进程异常挂起，在隔离机结束对应测试进程后继续）。
2. 删除自建测试目录中的 `<HOST_EXE>`、`<DLL_NAME>`、`cskf_sideload_host.cpp`、`cskf_proxy_dll.cpp`、由 `2>` 生成的 `<LOG_FILE>` 及 `./cskf.json` 配置文件；不保留编译产物与测试 DLL。
3. 复查应用目录、当前目录与用户 PATH 中没有残留测试 DLL；核对未向 System32、Windows 目录或任何第三方软件目录写入文件（本卡步骤本身不写这些目录，如曾手工复制须删除并核对哈希）。
4. 复验：重新启动宿主（此时 `<DLL_NAME>` 已不存在），应返回 1 / `E_NOT_FOUND` 且 Sysmon 7 不再出现 `ImageLoaded` 指向测试 DLL 的记录；必要时按 [D07 第 5.3 节](宿主清单与触发点.md) 恢复实验前虚拟机快照。

## 来源与许可

### 库内文件与官方文档

- [宿主清单与触发点（R-C2X-D07）](宿主清单与触发点.md)：宿主选择判据、示例 A-1 规格、事件字段速记与官方文档核对表；版本 R-C2X-D07，取得日期 2026-12-22，许可 MIT（项目补写）。
- [公共约定（R-C2X-D02）](../../../../../项目文档/代码卡组装/公共约定.md)：占位符四层注入、JSON Lines 字段、退出码 0–4 与依赖基线；版本 R-C2X-D02，取得日期 2026-12-22，许可 MIT（项目补写）。
- [数据契约](../../../../../项目文档/数据契约.md)「代码卡」节、[写作规范](../../../../../项目文档/写作规范.md)：卡头、代码单元、收尾四节与注释要求；取得日期 2026-12-22，许可 MIT（项目补写）。
- [Windows 端点攻防代码卡 README](../README.md) `白加黑/` 节：R-C2X-43 规划路径与依赖 D07；取得日期 2026-12-22，许可 MIT（项目补写）。
- [模块化Sysmon检测配置-olafhartong/README.md](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)：上游 [olafhartong/sysmon-modular](https://github.com/olafhartong/sysmon-modular)，固定提交 `a45dedb13a43c0d8ea1fc6b580a0ac396fa74457`（2026-10-14），取得日期 2026-12-20，许可 MIT；其中 [7_image_load/include_suspicious_location.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_suspicious_location.xml) 含 `technique_id=T1574.001` 标签。
- Microsoft Learn 官方文档（经 [D07 第 6 节](宿主清单与触发点.md) 于 2026-12-22 核对，取得日期 2026-12-22，许可与条款以对应 URL 为准）：`https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-search-order`、`https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-security`、`https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-setdefaultdlldirectories`、`https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon`、`https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events`。`DllMain` 加载器锁限制参考 Microsoft《Dynamic-Link Library Best Practices》`https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-best-practices`（本次未单独联网核对，版本写卡时回填）。

### 本卡出处

来源：《DLL 侧加载最小演示（自备宿主）（R-C2X-43）》（发布者：CyberSecurityKnowledgeFramework 项目），原始地址：库内 `知识库/Windows/Windows端点攻防/代码卡/白加黑/DLL侧加载最小演示.md`；版本：R-C2X-43 首次撰写，无上游版本；取得日期：2026-12-22；许可：MIT（项目补写）。文中两份 C++17 源码、JSON 示例与说明文字为项目原创补写，Microsoft 产品名称、事件编号、API 名与 URL 归 Microsoft 所有，仅作出处标注与事实核对。
