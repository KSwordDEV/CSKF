# Run 键与启动文件夹启动链（R-C2X-234）
语言/运行时：C++17（MSVC x64；默认仅当前用户 HKCU 与当前用户启动目录） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`advapi32.lib`、`ole32.lib`、`shell32.lib`、`shlwapi.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：已授权隔离靶场与自备 `<HOST_EXE>`；默认只写当前用户 HKCU 与用户 Startup 目录，无需管理员；写 HKLM 或公共启动目录需管理员，非管理员返回 `ERROR_ACCESS_DENIED` ｜ 动作：`RegOpenKeyExW/RegCreateKeyExW → RegSetValueExW(HKCU, "Software\Microsoft\Windows\CurrentVersion\Run", <VALUE_NAME>, REG_SZ, <HOST_EXE>)（或 RunOnce；HKLM 同名键需管理员）→ SHGetKnownFolderPath(FOLDERID_Startup) 解析实际启动目录 → IShellLinkW::SetPath(<HOST_EXE>) → SetWorkingDirectory → IPersistFile::Save 写 <LNK_NAME>.lnk → RegQueryValueExW 与 IShellLinkW::GetPath 读回核对；靶场直接执行登记命令验证宿主侧加载；清理用 RegDeleteValueW 与 DeleteFileW 并核对无残留` ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<HOST_EXE>`、`<VALUE_NAME>`、`<LNK_NAME>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-234 的完整可编译 C++17 单文件实现，源文件保存为 `Run键与启动文件夹.cpp`（UTF-8 无 BOM）。面向防守方与学习者，在已授权隔离靶场内演示 Windows 登录自启动的两种基础位置：注册表 `Run`/`RunOnce` 键值与用户 `Startup` 文件夹快捷方式（`.lnk`）。程序把「登记（install）→ 读回核对与直接执行登记命令（verify）→ 删除并复验（cleanup）→ 只读状态自检（selftest）」做成同一可执行文件的四个动作，便于对照登记前后注册表、启动目录与进程创建遥测的差异。

程序默认只写当前用户的 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 与 `FOLDERID_Startup` 指向的用户启动目录；`<HOST_EXE>` 必须是隔离靶场内自备的可执行宿主，路径经绝对化后写入 `REG_SZ` 值，含空格时按命令行规则加引号，长度受官方文档 260 字符上限约束。`--hive hklm` 与 `--startup-dir` 仅用于说明管理员情形和组策略重定向情形，不在真实主机、第三方软件或他人账户上使用；不下载、不解密、不执行任何外部载荷，不写真实域名、公网 IP、令牌与凭据。`verify --launch` 只是由本程序按登记的命令直接拉起自备宿主，用于验证「登记内容可被系统解析并执行」，**不模拟注销重登**；真实登录触发需要 `explorer.exe` 在交互登录时处理 Run 键与 Startup 目录，该阶段的父进程观测需另行在靶场重登采集。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制语义核对库内 [Run 与 RunOnce 注册表键逐段注释](../../../../检测响应/持久化与启动链/Windows启动链全景/拆解注释/Run键与RunOnce语义.md)、[注册表 Run 键与启动目录：T1547.001 片段注释](../../../../检测响应/持久化与启动链/注册表Run键与启动目录-T1547.001.md) 与 [Windows 启动链全景：检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md)；检测观测另见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **四个基本键与权限边界**。官方列出 `HKLM`/`HKCU` 下的 `Software\Microsoft\Windows\CurrentVersion\Run` 与 `...\RunOnce` 四个键（见库内 [Run 与 RunOnce 语义](../../../../检测响应/持久化与启动链/Windows启动链全景/拆解注释/Run键与RunOnce语义.md) 第 3 节）。`Run` 每次用户登录执行，`RunOnce` 只执行一次并默认在命令运行**前**删除值。默认写 HKCU 无需管理员；写 HKLM 同名键需管理员令牌，非管理员调用 `RegCreateKeyExW`/`RegSetValueExW` 返回 `ERROR_ACCESS_DENIED`（5），本卡映射为退出码 4、`E_PERM`。32 位进程写 HKLM 会受 WOW64 重定向落到 `WOW6432Node`，本卡固定 x64 构建以避免视图混淆。
2. **值数据格式与 RunOnce 易错点**。值数据是命令行而非单纯路径，长度不超过 260 字符；多个值之间执行顺序不确定，不能用顺序推断父子关系。`RunOnce` 值名前缀 `!` 表示「命令运行后再删」，无前缀则「先删后跑」，失败不再重试；前缀 `*` 可在安全模式执行（原文仅对 RunOnce 说明，勿外推到 Run）；`HKLM\...\RunOnce` 仅在重启后由管理员组成员登录时执行。因此用 `RunOnce` 重复验证时必须**重新写入值**，且检测规则匹配值名时应允许前导 `!` 与 `*` 而不要用精确等值。
3. **启动目录必须动态解析**。`IShellLinkW::SetPath` 只设置快捷方式目标，真正落盘依赖 `IPersistFile::Save(<绝对路径>, TRUE)`。默认用户路径常写作 `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`，但组策略可重定向 Startup 文件夹，硬编码路径会写到错误位置。本卡用 `SHGetKnownFolderPath(FOLDERID_Startup)`（HKLM 变体用 `FOLDERID_CommonStartup`）取系统实际路径，并允许 `--startup-dir` 显式覆盖；把解析结果与默认路径尾部对比，记录 `redirected` 布尔提示（非英文系统的本地化名称也可能触发该提示，需按实际环境核实）。
4. **`IShellLinkW` 的接口顺序与读回核对**。接口顺序为 `CoCreateInstance(CLSID_ShellLink, ..., IID_IShellLinkW)` → `SetPath(宿主绝对路径)` → `SetWorkingDirectory(宿主所在目录)` → `QueryInterface(IID_IPersistFile)` → `Save(lnk 绝对路径, TRUE)`；读回用 `IPersistFile::Load` + `IShellLinkW::GetPath(..., SLGP_RAWPATH)`。只写目标不设工作目录会让依赖相对路径的自备宿主启动失败；`Save` 传相对路径或 `CoInitializeEx` 未成功会直接失败。注册表侧用 `RegQueryValueExW` 核对 `REG_SZ` 类型与命令原文，快捷方式侧核对解析出的目标与宿主路径一致（忽略大小写）。
5. **登录触发与直接执行验证的差别**。交互登录时由 `explorer.exe` 处理 Run 键与 Startup `.lnk`，Sysmon 1 中可见父进程为 `explorer.exe`；系统还可能**延迟**执行 Run 项，故登录后短时间内无子进程不能证明无持久化。本卡 `verify --launch` 用 `CreateProcessW` 直接执行登记值中的命令，父进程是本工具而非 `explorer.exe`，只用于验证「路径与引号可被系统正确拉起」，不能替代重登实测。
6. **清理幂等与前提**。清理需同时删除注册表值（`RegDeleteValueW`）与 lnk（`DeleteFileW`），再分别复查「值不存在」「文件不存在」；`RunOnce` 值可能已在登录后自动删除，`ERROR_FILE_NOT_FOUND` 按已删除处理。若登记时使用了非默认的 `<VALUE_NAME>`、`<LNK_NAME>`、`--hive` 或 `--run-key`，清理必须传入相同参数；`--selftest` 只读列出当前状态，不改动注册表与文件。

## 配置、占位符与日志

本卡只列用到的 D02 第 2 节占位符；`<VALUE_NAME>` 与 `<LNK_NAME>` 是清单行指定的**本卡专有选项**，通过命令行或 `CSKF_*` 环境变量注入，不扩展 D02 跨卡占位符表：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别不写 |
| `<HOST_EXE>` | path，默认 `./host/demo-host.exe`；自备或合法公开签名宿主 PE，≤260 字符；不提交二进制 | `host_exe` | `CSKF_HOST_EXE` | `CSKF_HOST_EXE_DEFAULT` | `--host-exe` | 写入 Run/RunOnce 值与 `.lnk` 目标的自备宿主，运行时绝对化 |

本卡专有选项与清单行占位符（不扩展 D02 表）：`--value-name <VALUE_NAME>`（默认 `cskf-lab-run`，1–256 字符，不含 `\`；环境变量 `CSKF_VALUE_NAME`，编译宏 `CSKF_VALUE_NAME_DEFAULT`）、`--lnk-name <LNK_NAME>`（默认 `cskf-lab-startup`，仅文件名、不含路径分隔符、自动补 `.lnk`；环境变量 `CSKF_LNK_NAME`，编译宏 `CSKF_LNK_NAME_DEFAULT`）、`--action install|verify|cleanup|selftest`（默认 `install`）、`--hive hkcu|hklm`（默认 `hkcu`）、`--run-key run|runonce`（默认 `run`）、`--startup-dir <path>`（绝对路径覆盖实际启动目录）、`--launch`（仅 `verify` 时直接执行登记命令）、`--timeout-ms <ms>`（1000–60000，默认 10000）、`--help`。

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认 `./cskf.json` 不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 不存在/不可读退出 1（`E_ARG`/`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；`<LOG_LEVEL>` 非枚举、数值越界、值名或链接名非法、宿主路径超 260 字符退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡 D02 字段，路径写自备宿主的相对或绝对路径）：

```json
{
  "host_exe": "./host/demo-host.exe",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`host_exe` 指向本卡自备宿主，不含真实凭据、C2 地址与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件本身不写注册表与启动目录；`config.loaded` 只记合并后的日志级别、动作与范围标记，不打印宿主绝对路径或配置原文。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `runpersist`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`。事件名：`config.load`、`config.loaded`、`state.snapshot`、`startup.path.resolved`、`registry.value.set`、`registry.value.verified`、`registry.value.absent`、`shortcut.saved`、`shortcut.target.verified`、`shortcut.absent`、`artifacts.consistent`、`host.launched`、`host.exited`、`runonce.ephemeral`、`install.ok`、`verify.ok`、`cleanup.value.deleted`、`cleanup.value.absent`、`cleanup.lnk.deleted`、`cleanup.lnk.absent`、`cleanup.verified`、`selftest.ok`、`fatal`。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"runpersist","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO action=install hive=HKCU run_key=Run"}
{"ts":"2026-12-23T08:00:00.131Z","level":"INFO","component":"runpersist","event":"startup.path.resolved","session_id":"","task_id":"","rc":0,"msg":"startup folder resolved: redirected=0 overridden=0"}
{"ts":"2026-12-23T08:00:00.135Z","level":"INFO","component":"runpersist","event":"registry.value.set","session_id":"","task_id":"","rc":0,"msg":"REG_SZ value written: value_len=11 cmd_len=38"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"runpersist","event":"shortcut.saved","session_id":"","task_id":"","rc":0,"msg":"startup shortcut saved: lnk_name_len=19"}
{"ts":"2026-12-23T08:00:00.146Z","level":"INFO","component":"runpersist","event":"install.ok","session_id":"","task_id":"","rc":0,"msg":"registry and shortcut readback verified"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只记阶段、标志位与长度，不写完整宿主路径、用户名、令牌或注册表值原文。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`install` 写入并读回一致；`verify` 读回一致（`--launch` 时宿主在超时内退出）；`cleanup` 删除并复验无残留；`selftest` 只读自检完成 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；枚举或数值越界；`<VALUE_NAME>`/`<LNK_NAME>` 非法；宿主命令行或路径超 260 字符；显式 `--config` 不存在；`<HOST_EXE>` 不存在；`verify` 时值或 lnk 不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `SHGetKnownFolderPath`/`CoInitializeEx`/`CoCreateInstance`/`IPersistFile::Save` 等非权限系统错误；未预期 C++ 异常；`--launch` 等待宿主超时（`E_TIMEOUT`，超时后调用 `TerminateProcess`） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；`log_level` 类型不符；读回的注册表值类型/内容与预期不符；lnk 目标与宿主不一致；`verify` 值与 lnk 指向不同路径；清理复验发现残留（`E_VERIFY`） |
| 4 | `E_PERM` | 写 HKLM、读/写受保护注册表值、写或删除 Startup `.lnk` 返回 `ERROR_ACCESS_DENIED`；配置文件读取被拒 |

构建：`cl /nologo /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS Run键与启动文件夹.cpp advapi32.lib ole32.lib shell32.lib shlwapi.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `Run键与启动文件夹.exe`，编译产物不提交）
校验：`jq -e . cskf.json >/dev/null && Run键与启动文件夹.exe --action selftest`（退出 0；只读核对配置与当前状态，不写注册表与文件；如需指定自备宿主与登记名，追加 `--host-exe <HOST_EXE> --value-name <VALUE_NAME> --lnk-name <LNK_NAME>`）

## 代码单元

源码按职责分为 14 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `Run键与启动文件夹.cpp`。

### 1. 文件头、编译期默认、选项结构与错误类型

本段给出编译前提、头文件集合、D02 编译期默认宏、四个注册表键/子键常量、`Options` 选项结构（`has*` 位用于四层优先级合并）、`CardError` 受控异常以及全局日志级别。默认宏只写隔离靶场值，不写真实主机与凭据；`CardError` 把 D02 退出码与短码带到 `main` 统一记日志。

```cpp
// Run键与启动文件夹.cpp 第 1/13 段：文件头、编译期默认、选项结构与错误类型
// R-C2X-234 Run 键与启动文件夹启动链 —— 仅用于已授权隔离靶场与自备宿主。
// 用途：演示 HKCU/HKLM Run/RunOnce 注册表登记与 Startup 目录 .lnk 快捷方式的
//       写入、读回核对、直接执行验证与幂等清理，并输出 D02 JSON Lines 日志。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--log-level、--host-exe、
//       --value-name、--lnk-name、--action/--hive/--run-key/--startup-dir/--launch。
// 依赖：Windows SDK 10.0.22621；advapi32.lib、ole32.lib、shell32.lib、shlwapi.lib；
//       MSVC 19.3x x64；不依赖自定义头文件。
// 输出：stderr 上 D02 第 4 节 JSON Lines；stdout 上 --help/--action selftest 摘要；
//       退出码 0–4 按 D02 第 5.1 节。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：SHGetKnownFolderPath 需要 >= 0x0600
#endif
#include <windows.h>
#include <shlobj.h>          // SHGetKnownFolderPath、FOLDERID_Startup、IShellLinkW
#include <shlwapi.h>         // PathIsRelativeW：校验启动目录覆盖是否为绝对路径
#include <knownfolders.h>    // FOLDERID_Startup / FOLDERID_CommonStartup 等已知文件夹 GUID
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <string>
#include <utility>
#include <vector>
// D02 编译期默认宏：仅为隔离靶场默认，可用 /D 覆盖，不写真实地址与凭据。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_HOST_EXE_DEFAULT
#define CSKF_HOST_EXE_DEFAULT "./host/demo-host.exe"
#endif
#ifndef CSKF_VALUE_NAME_DEFAULT
#define CSKF_VALUE_NAME_DEFAULT "cskf-lab-run"
#endif
#ifndef CSKF_LNK_NAME_DEFAULT
#define CSKF_LNK_NAME_DEFAULT "cskf-lab-startup"
#endif
namespace {
// kMaxCfgBytes=1 MiB 与 D02 配置上限一致；kMaxPathChars/kMaxCommandChars 取 Windows
// 官方文档的 Run 命令行 260 字符上限，避免写入后被系统截断或不执行。
constexpr DWORD kMaxCfgBytes = 1048576;
constexpr size_t kMaxPathChars = 260;
constexpr size_t kMaxValueChars = 256;
constexpr size_t kMaxCommandChars = 260;
// 四个基本键中的两条用户/机器子键（官方文档列表见库内 Run 与 RunOnce 语义注释第 3 节）。
const wchar_t kRunSubKey[] = L"Software\\Microsoft\\Windows\\CurrentVersion\\Run";
const wchar_t kRunOnceSubKey[] = L"Software\\Microsoft\\Windows\\CurrentVersion\\RunOnce";
// 命令行请求的动作、注册表根键与键类别；枚举化避免字符串散落各函数。
enum class Action { Install, Verify, Cleanup, Selftest };
enum class Hive { HKCU, HKLM };
enum class RunKeyKind { Run, RunOnce };
struct Options {
    // has* 位标记该项是否由命令行显式给出，供四层合并判定优先级。
    bool hasConfig = false, hasLogLevel = false, hasHostExe = false;
    bool hasValueName = false, hasLnkName = false;
    std::string configFile, logLevel, hostExe, valueName, lnkName, startupDir;
    Action action = Action::Install;   // 默认 install：写入并读回核对
    Hive hive = Hive::HKCU;            // 默认只写当前用户 HKCU
    RunKeyKind keyKind = RunKeyKind::Run;  // 默认 Run（每次登录执行）
    bool launch = false;               // 仅 verify 时直接执行登记命令
    bool help = false;
    DWORD timeoutMs = 10000;           // --launch 等待宿主退出的上限
};
// CardError：受控异常；code 取 D02 第 5.1 节退出码 0–4，shortCode 取第 5.2 节短码。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
```
条件：见卡头前提；本段另需 MSVC 19.3x x64、Windows SDK 10.0.22621；所有常量与选项结构仅本翻译单元可见。
检测/噪声：无独立行为，随主流程（配置合并、注册表写入、快捷方式落盘与清理）触发；本段只有编译期声明与静态存储，不产生文件、进程或注册表事件。

### 2. 日志级别、UTF-8 转换与 JSON Lines 输出

本段实现 `stderr` 上的 D02 JSON Lines 日志与宽/窄字符转换：`levelOf` 映射级别枚举，`jsonEscape` 按 RFC 8259 转义 `msg`/`err`，`utcNow` 生成 RFC 3339 UTC 毫秒时间戳，`emitLog` 按级别过滤并写出固定字段行，`toUtf8`/`toWide` 供配置文件路径与宿主路径使用。

```cpp
// Run键与启动文件夹.cpp 第 2/13 段：日志级别、UTF-8 转换与 JSON Lines 输出
// levelOf：把级别名字符串映射为 0..3 阈值；输入为配置值或日志调用常量，返回 -1 表示非法枚举。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：转义引号、反斜杠与 C0 控制字符，输出不含外层引号；UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：用系统 UTC 时钟生成 RFC 3339 毫秒时间戳（末尾 Z），供日志 ts 字段使用。
std::string utcNow() {
    // 取毫秒级纪元值并拆成秒与毫秒两部分
    const auto now = std::chrono::system_clock::now();
    const auto msTotal = std::chrono::duration_cast<std::chrono::milliseconds>(
        now.time_since_epoch()).count();
    const std::time_t secs = static_cast<std::time_t>(msTotal / 1000);
    const long ms = static_cast<long>(msTotal % 1000);
    // gmtime_s 为 MSVC 安全版本，不使用本地时区
    std::tm utc{};
    gmtime_s(&utc, &secs);
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03ldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, ms);
    return buf;
}
// emitLog：向 stderr 写一行 D02 固定字段 JSON；level 低于 g_logLevel 时丢弃，不抛异常。
// 固定字段 session_id/task_id 写空串；err 仅在非空时追加，不写 null 占位。
void emitLog(int level, const char* event, int rc, const char* msg,
             const char* err = nullptr) {
    if (level < g_logLevel) return;
    static const char* kLevels[] = {"DEBUG", "INFO", "WARN", "ERROR"};
    const char* lv = kLevels[(level >= 0 && level <= 3) ? level : 3];
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + lv
        + "\",\"component\":\"runpersist\",\"event\":\"" + jsonEscape(event)
        + "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc)
        + ",\"msg\":\"" + jsonEscape(msg) + "\"";
    if (err && *err) line += ",\"err\":\"" + jsonEscape(err) + "\"";
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);
    std::fflush(stderr);
}
// toUtf8 / toWide：在 UTF-8 配置文本与 Win32 UTF-16 路径之间转换；失败抛 E_VERIFY(3)。
std::string toUtf8(const std::wstring& w) {
    // 先查询所需字节数，再一次性转换，避免截断路径
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, nullptr, 0, nullptr, nullptr);
    if (n <= 0) throw CardError(3, "E_VERIFY", "UTF-16 to UTF-8 conversion failed");
    std::string s(static_cast<size_t>(n - 1), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), -1, &s[0], n, nullptr, nullptr);
    return s;
}
std::wstring toWide(const std::string& s) {
    // 先查询所需 UTF-16 单元数，再一次性转换
    int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, nullptr, 0);
    if (n <= 0) throw CardError(3, "E_VERIFY", "UTF-8 to UTF-16 conversion failed");
    std::wstring w(static_cast<size_t>(n - 1), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.c_str(), -1, &w[0], n);
    return w;
}
```
条件：见卡头前提；`stderr` 须由调用方重定向到仅当前用户可读写的受控文件；日志消息不得包含宿主绝对路径或用户目录。
检测/噪声：无独立系统行为；仅产生本程序自产 JSON Lines 记录，随后续模块触发各 `event`。

### 3. 命令行参数解析与专有选项校验

本段解析全部命令行选项并填入 `Options`，只解释本卡用到的参数；`requireValue` 统一处理缺值，`parseUnsigned` 处理十进制范围校验。对 `<VALUE_NAME>` 与 `<LNK_NAME>` 做字符限制，避免把分隔符写进注册表值名或把路径写进快捷方式文件名。

```cpp
// Run键与启动文件夹.cpp 第 3/13 段：命令行参数解析与专有选项校验
// requireValue：读取当前选项的参数值；缺失或下一个 token 也是选项时抛 E_ARG(1)。
std::string requireValue(int i, int argc, char** argv, const char* opt) {
    if (i + 1 >= argc || argv[i + 1][0] == '-')
        throw CardError(1, "E_ARG", (std::string(opt) + " requires a value").c_str());
    return argv[i + 1];
}
// parseUnsigned：把十进制字符串解析为 DWORD 并检查闭区间，越界或非数字抛 E_ARG(1)。
DWORD parseUnsigned(const std::string& s, DWORD lo, DWORD hi, const char* opt) {
    if (s.empty()) throw CardError(1, "E_ARG", (std::string(opt) + " is empty").c_str());
    unsigned long long v = 0;
    for (char c : s) {
        // 仅接受 ASCII 数字，拒绝符号、空白与十六进制前缀
        if (c < '0' || c > '9') throw CardError(1, "E_ARG", (std::string(opt) + " is not decimal").c_str());
        v = v * 10 + static_cast<unsigned long long>(c - '0');
        if (v > hi) throw CardError(1, "E_ARG", (std::string(opt) + " out of range").c_str());
    }
    if (v < lo) throw CardError(1, "E_ARG", (std::string(opt) + " out of range").c_str());
    return static_cast<DWORD>(v);
}
// parseArgs：解析命令行到 Options；输入 argc/argv，输出 Options；未知参数、缺值与非法枚举抛 E_ARG(1)。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        const std::string a = argv[i];
        if (a == "--help" || a == "-h") { o.help = true; continue; }
        if (a == "--config") {
            o.configFile = requireValue(i, argc, argv, "--config"); o.hasConfig = true; ++i;
        } else if (a == "--log-level") {
            o.logLevel = requireValue(i, argc, argv, "--log-level"); o.hasLogLevel = true; ++i;
        } else if (a == "--host-exe") {
            o.hostExe = requireValue(i, argc, argv, "--host-exe"); o.hasHostExe = true; ++i;
        } else if (a == "--value-name") {
            o.valueName = requireValue(i, argc, argv, "--value-name"); o.hasValueName = true; ++i;
        } else if (a == "--lnk-name") {
            o.lnkName = requireValue(i, argc, argv, "--lnk-name"); o.hasLnkName = true; ++i;
        } else if (a == "--startup-dir") {
            o.startupDir = requireValue(i, argc, argv, "--startup-dir"); ++i;
        } else if (a == "--action") {
            // 四种动作互斥，默认 install；输入非法枚举立即拒绝
            const std::string v = requireValue(i, argc, argv, "--action"); ++i;
            if (v == "install") o.action = Action::Install;
            else if (v == "verify") o.action = Action::Verify;
            else if (v == "cleanup") o.action = Action::Cleanup;
            else if (v == "selftest") o.action = Action::Selftest;
            else throw CardError(1, "E_ARG", "unknown --action");
        } else if (a == "--hive") {
            // HKLM 需管理员，仅用于靶场对照默认 HKCU 边界
            const std::string v = requireValue(i, argc, argv, "--hive"); ++i;
            if (v == "hkcu") o.hive = Hive::HKCU;
            else if (v == "hklm") o.hive = Hive::HKLM;
            else throw CardError(1, "E_ARG", "unknown --hive");
        } else if (a == "--run-key") {
            const std::string v = requireValue(i, argc, argv, "--run-key"); ++i;
            if (v == "run") o.keyKind = RunKeyKind::Run;
            else if (v == "runonce") o.keyKind = RunKeyKind::RunOnce;
            else throw CardError(1, "E_ARG", "unknown --run-key");
        } else if (a == "--launch") {
            o.launch = true;
        } else if (a == "--timeout-ms") {
            o.timeoutMs = parseUnsigned(requireValue(i, argc, argv, "--timeout-ms"),
                                        1000, 60000, "--timeout-ms"); ++i;
        } else {
            throw CardError(1, "E_ARG", "unknown option");
        }
    }
    // 校验值名：长度受限于注册表值名上限，且不允许路径分隔符与控制字符
    if (!o.hasValueName) o.valueName = CSKF_VALUE_NAME_DEFAULT;
    if (o.valueName.empty() || o.valueName.size() > kMaxValueChars)
        throw CardError(1, "E_ARG", "value name length invalid");
    for (unsigned char c : o.valueName) {
        // 反斜杠会暗示嵌套子键，控制字符会破坏日志可读性，均拒绝
        if (c == '\\' || c < 0x20 || c == 0x7f)
            throw CardError(1, "E_ARG", "value name contains illegal character");
    }
    // 校验链接名：只允许文件名，屏蔽路径穿越；后缀 .lnk 在写快捷方式时统一补齐
    if (!o.hasLnkName) o.lnkName = CSKF_LNK_NAME_DEFAULT;
    if (o.lnkName.empty() || o.lnkName.size() > 200)
        throw CardError(1, "E_ARG", "lnk name length invalid");
    if (o.lnkName.find('\\') != std::string::npos ||
        o.lnkName.find('/') != std::string::npos || o.lnkName == "." || o.lnkName == "..")
        throw CardError(1, "E_ARG", "lnk name must be a file name");
    // --launch 只在 verify 动作中有意义，避免误以为 install 会直接拉起宿主
    if (o.launch && o.action != Action::Verify)
        throw CardError(1, "E_ARG", "--launch requires --action verify");
    return o;
}
```
条件：见卡头前提；`--launch` 仅在 `verify` 动作中允许；`--value-name`/`--lnk-name` 的默认值来自编译宏，随后仍参与四层合并。
检测/噪声：命令行被 Windows 进程创建遥测（Sysmon 1 / 安全日志 4688，若开启命令行采集）记录，含动作、值名与链接名，不含凭据；本段本身不写注册表与文件。

### 4. JSON 扁平对象解析与 UTF-8 校验

本段实现最小严格 JSON 对象解析：拒绝 BOM、非法 UTF-8、注释、尾随逗号、重复键与顶层非对象，只接受字符串/数字/布尔/null 值的扁平对象，供读取 D02 的 `host_exe` 与 `log_level` 字段；不接受数组与嵌套对象，从而保持配置结构可核对。

```cpp
// Run键与启动文件夹.cpp 第 4/13 段：JSON 扁平对象解析与 UTF-8 校验
// JsonObject：保存扁平对象中的字符串字段与其余标量原始文本；用于读取 D02 配置字段。
struct JsonObject {
    std::map<std::string, std::string> strings;   // 字符串字段（已解转义）
    std::map<std::string, std::string> scalars;   // 数字/true/false/null 原始文本
};
// isValidUtf8：严格校验 UTF-8 字节序列（1–4 字节、拒绝代理区与超长编码），防止非法配置进入路径转换。
bool isValidUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        size_t need = (c < 0x80) ? 1 : (c >= 0xC2 && c <= 0xDF) ? 2
                    : (c >= 0xE0 && c <= 0xEF) ? 3 : (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
        if (need == 0 || i + need > s.size())
            return false;
        for (size_t k = 1; k < need; ++k)
            if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
        // 拒绝 UTF-16 代理码点（U+D800..U+DFFF）与 > U+10FFFF
        if (need == 3 && c == 0xE0 && static_cast<unsigned char>(s[i + 1]) < 0xA0) return false;
        if (need == 3 && c == 0xED && static_cast<unsigned char>(s[i + 1]) >= 0xA0) return false;
        if (need == 4 && c == 0xF0 && static_cast<unsigned char>(s[i + 1]) < 0x90) return false;
        if (need == 4 && c == 0xF4 && static_cast<unsigned char>(s[i + 1]) > 0x8F) return false;
        i += need;
    }
    return true;
}
// appendUtf8CodePoint：把 \uXXXX 解读出的码点编码为 UTF-8；非 BMP 代理对按 U+FFFD 处理。
void appendUtf8CodePoint(std::string& out, unsigned cp) {
    if (cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) cp = 0xFFFD;
    if (cp < 0x80) out += static_cast<char>(cp);
    else if (cp < 0x800) {
        out += static_cast<char>(0xC0 | (cp >> 6));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    } else if (cp < 0x10000) {
        out += static_cast<char>(0xE0 | (cp >> 12));
        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    } else {
        out += static_cast<char>(0xF0 | (cp >> 18));
        out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    }
}
```
条件：见卡头前提；本段只解析 ≤1 MiB 的 UTF-8 无 BOM 扁平 JSON 对象，不处理数组或嵌套对象。
检测/噪声：无独立行为，随 `config.load` 读取配置文件触发；解析失败只写 `fatal` 日志，不打印配置正文。

### 5. 扁平 JSON 解析器主体与文件读取

本段实现递归下降解析：拒绝 BOM、尾随内容、重复键、嵌套对象/数组与非法数字，并把字符串值放入 `strings`、其余标量原始文本放入 `scalars`，使 `log_level` 与 `host_exe` 的类型可被后续严格判定；`loadJsonFile` 按显式/默认路径区分缺失语义。

```cpp
// Run键与启动文件夹.cpp 第 5/14 段：扁平 JSON 解析器主体与文件读取
// FlatJsonParser：只接受顶层对象且值为字符串/数字/true/false/null 的扁平 JSON；
// 输入为配置文件全文，输出 JsonObject；任何格式错误抛 E_JSON(3)，不返回部分结果。
class FlatJsonParser {
public:
    explicit FlatJsonParser(const std::string& text) : s_(text) {}
    JsonObject parse() {
        // 空文件、UTF-8 BOM（EF BB BF）与非 UTF-8 均按 D02 E_JSON 拒绝
        if (s_.empty()) throw CardError(3, "E_JSON", "empty JSON");
        if (s_.size() >= 3 && static_cast<unsigned char>(s_[0]) == 0xEF &&
            static_cast<unsigned char>(s_[1]) == 0xBB &&
            static_cast<unsigned char>(s_[2]) == 0xBF)
            throw CardError(3, "E_JSON", "UTF-8 BOM not allowed");
        if (!isValidUtf8(s_)) throw CardError(3, "E_JSON", "invalid UTF-8");
        // 顶层必须是对象；空对象直接收尾
        skipWs(); expect('{'); skipWs();
        if (peek() == '}') { ++pos_; finish(); return obj_; }
        for (;;) {
            skipWs();
            const std::string key = parseString();  // 键必须为 JSON 字符串
            skipWs(); expect(':'); skipWs();
            parseValue(key);
            skipWs();
            if (peek() == ',') { ++pos_; continue; }
            expect('}');
            break;
        }
        finish();
        return obj_;
    }
private:
    const std::string& s_;
    size_t pos_ = 0;
    JsonObject obj_;
    std::map<std::string, bool> seen_;  // 重复键检测，避免后面的值静默覆盖前面的值
    char peek() const { return pos_ < s_.size() ? s_[pos_] : '\0'; }
    void expect(char c) {
        if (peek() != c) throw CardError(3, "E_JSON", "unexpected token");
        ++pos_;
    }
    void skipWs() {
        // RFC 8259 只允许空格、制表、CR、LF 四种空白
        while (pos_ < s_.size() && (s_[pos_] == ' ' || s_[pos_] == '\t' ||
               s_[pos_] == '\r' || s_[pos_] == '\n')) ++pos_;
    }
    void finish() {
        skipWs();
        if (pos_ != s_.size()) throw CardError(3, "E_JSON", "trailing content");
    }
    unsigned parseHex4() {
        // 读取恰好 4 位十六进制，用于 \uXXXX 转义
        unsigned v = 0;
        for (int i = 0; i < 4; ++i) {
            if (pos_ >= s_.size()) throw CardError(3, "E_JSON", "short unicode escape");
            char c = s_[pos_++];
            v <<= 4;
            if (c >= '0' && c <= '9') v += static_cast<unsigned>(c - '0');
            else if (c >= 'a' && c <= 'f') v += static_cast<unsigned>(c - 'a' + 10);
            else if (c >= 'A' && c <= 'F') v += static_cast<unsigned>(c - 'A' + 10);
            else throw CardError(3, "E_JSON", "invalid unicode escape");
        }
        return v;
    }
    std::string parseString() {
        // 解析带双引号的字符串；控制字符未转义时拒绝
        expect('"');
        std::string out;
        while (pos_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[pos_++]);
            if (c == '"') return out;
            if (c < 0x20) throw CardError(3, "E_JSON", "unescaped control char");
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (pos_ >= s_.size()) throw CardError(3, "E_JSON", "unterminated escape");
            const char e = s_[pos_++];
            switch (e) {
                case '"': out += '"'; break;
                case '\\': out += '\\'; break;
                case '/': out += '/'; break;
                case 'b': out += '\b'; break;
                case 'f': out += '\f'; break;
                case 'n': out += '\n'; break;
                case 'r': out += '\r'; break;
                case 't': out += '\t'; break;
                case 'u': {
                    // 高代理与低代理组合为补充平面码点；单独代理输出替换字符
                    unsigned cp = parseHex4();
                    if (cp >= 0xD800 && cp <= 0xDBFF && pos_ + 1 < s_.size() &&
                        s_[pos_] == '\\' && s_[pos_ + 1] == 'u') {
                        pos_ += 2;
                        const unsigned low = parseHex4();
                        if (low >= 0xDC00 && low <= 0xDFFF)
                            cp = 0x10000 + ((cp - 0xD800) << 10) + (low - 0xDC00);
                    }
                    appendUtf8CodePoint(out, cp);
                    break;
                }
                default: throw CardError(3, "E_JSON", "invalid escape");
            }
        }
        throw CardError(3, "E_JSON", "unterminated string");
    }
    void parseValue(const std::string& key) {
        // 重复键直接拒绝；嵌套对象/数组不在本卡扁平配置允许范围
        if (!seen_.emplace(key, true).second)
            throw CardError(3, "E_JSON", "duplicate key");
        const char c = peek();
        if (c == '"') {
            obj_.strings[key] = parseString();
        } else if (c == '{' || c == '[') {
            throw CardError(3, "E_JSON", "nested value not supported");
        } else if (c == 't' || c == 'f' || c == 'n') {
            // 逐字匹配三个字面量，避免把 trueX 误当作 true
            const char* lit = (c == 't') ? "true" : (c == 'f') ? "false" : "null";
            const size_t n = std::strlen(lit);
            if (s_.compare(pos_, n, lit) != 0)
                throw CardError(3, "E_JSON", "invalid literal");
            obj_.scalars[key] = lit;
            pos_ += n;
        } else {
            parseNumber(key);
        }
    }
    void parseNumber(const std::string& key) {
        // RFC 8259 数字语法：可选负号、整数部分、可选小数与指数
        const size_t start = pos_;
        if (peek() == '-') ++pos_;
        if (peek() == '0') ++pos_;
        else if (peek() >= '1' && peek() <= '9') {
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        } else throw CardError(3, "E_JSON", "invalid number");
        if (peek() == '.') {
            ++pos_;
            if (!(peek() >= '0' && peek() <= '9')) throw CardError(3, "E_JSON", "invalid fraction");
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        }
        if (peek() == 'e' || peek() == 'E') {
            ++pos_;
            if (peek() == '+' || peek() == '-') ++pos_;
            if (!(peek() >= '0' && peek() <= '9')) throw CardError(3, "E_JSON", "invalid exponent");
            while (pos_ < s_.size() && s_[pos_] >= '0' && s_[pos_] <= '9') ++pos_;
        }
        obj_.scalars[key] = s_.substr(start, pos_ - start);
    }
};
// loadJsonFile：读取配置文件并解析；显式路径缺失抛 E_ARG(1)，默认路径缺失返回空对象；
// 不可读抛 E_PERM(4)，超 1 MiB 或语法错误抛 E_JSON(3)。
JsonObject loadJsonFile(const std::string& path, bool explicitPath) {
    std::error_code ec;
    if (!std::filesystem::exists(path, ec)) {
        if (explicitPath) throw CardError(1, "E_ARG", "config file not found");
        return JsonObject{};
    }
    std::ifstream f(path, std::ios::binary);
    if (!f) throw CardError(4, "E_PERM", "config file unreadable");
    const std::string text((std::istreambuf_iterator<char>(f)),
                           std::istreambuf_iterator<char>());
    if (text.size() > kMaxCfgBytes) throw CardError(3, "E_JSON", "config exceeds 1 MiB");
    return FlatJsonParser(text).parse();
}
```
条件：见卡头前提；仅解析扁平对象且不处理数组/嵌套对象；显式 `--config`/`CSKF_CONFIG` 缺失按 `E_ARG` 退出 1。
检测/噪声：无独立行为，随 `config.load` 触发；不打印配置正文或字段值。

### 6. 四层配置合并与最终校验

本段按 D02 优先级「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并 `log_level`、`host_exe` 与两个本卡专有值名，随后校验枚举、长度与字符约束；JSON 中未知字段只记一次 `WARN` 且不输出字段值或内容。

```cpp
// Run键与启动文件夹.cpp 第 6/14 段：四层配置合并与最终校验
// envOr：读取环境变量；未设置或空串时回退到 fallback（D02 中 auth_token 空串另有语义，本卡不用）。
std::string envOr(const char* key, const std::string& fallback) {
    const char* v = std::getenv(key);
    return (v && *v) ? std::string(v) : fallback;
}
// pickValue：按 CLI > 环境变量 > JSON 字符串 > 编译期默认宏选出最终值。
std::string pickValue(bool hasCli, const std::string& cli, const char* envKey,
                      const JsonObject& json, const char* field, const char* macroDefault) {
    if (hasCli) return cli;
    const char* env = std::getenv(envKey);
    if (env && *env) return env;
    auto it = json.strings.find(field);
    if (it != json.strings.end()) return it->second;
    return macroDefault;
}
// loadConfig：解析配置路径、合并四层取值并校验，结果写回 Options；失败抛 1/3/4 类 CardError。
void loadConfig(Options& o) {
    // D02 第 3.2 节：配置入口优先级 --config > CSKF_CONFIG > 编译默认
    const bool explicitCfg = o.hasConfig || (std::getenv("CSKF_CONFIG") != nullptr &&
                                             std::getenv("CSKF_CONFIG")[0] != '\0');
    const std::string cfgPath = o.hasConfig ? o.configFile
                              : envOr("CSKF_CONFIG", CSKF_CONFIG_DEFAULT);
    emitLog(1, "config.load", 0, "loading layered configuration");
    const JsonObject json = loadJsonFile(cfgPath, explicitCfg);
    // 未知字段记一次 WARN，不打印键名与值，防止配置内容进入日志
    for (const auto& kv : json.strings) {
        if (kv.first != "log_level" && kv.first != "host_exe") {
            emitLog(2, "config.unknown_field", 0, "unknown JSON field ignored");
            break;
        }
    }
    for (const auto& kv : json.scalars) {
        if (kv.first != "log_level" && kv.first != "host_exe") {
            emitLog(2, "config.unknown_field", 0, "unknown JSON scalar ignored");
            break;
        }
    }
    // log_level 若来自 JSON 却不是字符串类型，按 D02 第 3.2 节字段类型不符退出 3
    if (!o.hasLogLevel && !(std::getenv("CSKF_LOG_LEVEL") && std::getenv("CSKF_LOG_LEVEL")[0])) {
        auto it = json.scalars.find("log_level");
        if (it != json.scalars.end())
            throw CardError(3, "E_VERIFY", "log_level must be a string");
    }
    // host_exe 同理须为字符串（非 JSON 数字/布尔/null）
    if (!o.hasHostExe && !(std::getenv("CSKF_HOST_EXE") && std::getenv("CSKF_HOST_EXE")[0])) {
        auto it = json.scalars.find("host_exe");
        if (it != json.scalars.end())
            throw CardError(3, "E_VERIFY", "host_exe must be a string");
    }
    o.logLevel = pickValue(o.hasLogLevel, o.logLevel, "CSKF_LOG_LEVEL",
                           json, "log_level", CSKF_LOG_LEVEL_DEFAULT);
    o.hostExe = pickValue(o.hasHostExe, o.hostExe, "CSKF_HOST_EXE",
                          json, "host_exe", CSKF_HOST_EXE_DEFAULT);
    o.valueName = pickValue(o.hasValueName, o.valueName, "CSKF_VALUE_NAME",
                            json, "value_name", CSKF_VALUE_NAME_DEFAULT);
    o.lnkName = pickValue(o.hasLnkName, o.lnkName, "CSKF_LNK_NAME",
                          json, "lnk_name", CSKF_LNK_NAME_DEFAULT);
    // 应用最终日志级别并校验枚举合法性
    const int lv = levelOf(o.logLevel.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "invalid log_level");
    g_logLevel = lv;
    // 值名与链接名可能被环境变量或编译宏覆盖，合并后再做一次与 parseArgs 相同的约束校验
    if (o.valueName.empty() || o.valueName.size() > kMaxValueChars)
        throw CardError(1, "E_ARG", "value name length invalid");
    for (unsigned char c : o.valueName) {
        if (c == '\\' || c < 0x20 || c == 0x7f)
            throw CardError(1, "E_ARG", "value name contains illegal character");
    }
    if (o.lnkName.empty() || o.lnkName.size() > 200 ||
        o.lnkName.find('\\') != std::string::npos ||
        o.lnkName.find('/') != std::string::npos ||
        o.lnkName == "." || o.lnkName == "..")
        throw CardError(1, "E_ARG", "lnk name invalid");
    // <HOST_EXE> 经合并后仍须非空且不超过 D02 path 类型的 260 字符约束
    if (o.hostExe.empty() || o.hostExe.size() > kMaxPathChars)
        throw CardError(1, "E_ARG", "host_exe length invalid");
    const char* actionTag = (o.action == Action::Install) ? "install"
        : (o.action == Action::Verify) ? "verify"
        : (o.action == Action::Cleanup) ? "cleanup" : "selftest";
    // 只记合并后的级别与范围标记，不打印宿主路径或配置内容
    emitLog(1, "config.loaded", 0,
            (std::string("config loaded: log_level=") + o.logLevel + " action=" + actionTag +
             " hive=" + (o.hive == Hive::HKCU ? "HKCU" : "HKLM") +
             " run_key=" + (o.keyKind == RunKeyKind::Run ? "Run" : "RunOnce")).c_str());
}
```
条件：见卡头前提；四层合并顺序按 D02 第 3 节；本卡专有值名/链接名只走 CLI > `CSKF_*` > 编译宏，不新增 D02 JSON 字段。
检测/噪声：只产生 `config.load`/`config.loaded` 与可能的 `config.unknown_field` 自产日志，无系统级改动。

### 7. 路径绝对化、命令行引号与启动目录解析

本段把自备宿主路径转为绝对路径（Run 值必须为系统可独立解析的命令行），按需给含空格路径加引号，并用 `SHGetKnownFolderPath` 解析用户或公共 Startup 的真实位置；与默认路径尾部比对得到 `redirected` 提示，用于识别组策略重定向或本地化目录名。

```cpp
// Run键与启动文件夹.cpp 第 7/14 段：路径绝对化、命令行引号与启动目录解析
// toAbsolutePath：用 GetFullPathNameW 把相对/绝对输入规范为绝对路径；超 260 字符抛 E_ARG(1)。
std::wstring toAbsolutePath(const std::wstring& in) {
    if (in.empty()) throw CardError(1, "E_ARG", "empty path");
    std::vector<wchar_t> buf(kMaxPathChars + 1, L'\0');
    const DWORD n = GetFullPathNameW(in.c_str(), static_cast<DWORD>(buf.size()),
                                     buf.data(), nullptr);
    // 返回 0 或缓冲区不足表示路径非法/超长
    if (n == 0 || n >= buf.size()) throw CardError(3, "E_VERIFY", "GetFullPathNameW failed");
    if (n > kMaxPathChars) throw CardError(1, "E_ARG", "absolute path too long");
    return std::wstring(buf.data(), n);
}
// registryCommandFromExe：把宿主绝对路径包装为 Run 值命令行；含空格或制表时加双引号，
// 避免 explorer.exe 按空白拆分导致路径被截断（Windows 命令行解析约定）。
std::wstring registryCommandFromExe(const std::wstring& exe) {
    std::wstring cmd = exe;
    if (cmd.find(L' ') != std::string::npos || cmd.find(L'\t') != std::string::npos)
        cmd = L"\"" + cmd + L"\"";
    if (cmd.size() > kMaxCommandChars)
        throw CardError(1, "E_ARG", "Run command line exceeds 260 characters");
    return cmd;
}
// exeFromCommand：从 Run 值命令式中取出可执行文件路径（本卡值只含路径与可选引号），
// 供 GetFileAttributesW 与 CreateProcessW 使用；不解析参数与环境变量。
std::wstring exeFromCommand(const std::wstring& cmd) {
    size_t first = 0;
    while (first < cmd.size() && (cmd[first] == L' ' || cmd[first] == L'\t')) ++first;
    if (first >= cmd.size()) throw CardError(3, "E_VERIFY", "empty command line");
    if (cmd[first] == L'"') {
        const size_t end = cmd.find(L'"', first + 1);
        if (end == std::wstring::npos) throw CardError(3, "E_VERIFY", "unbalanced quote");
        return cmd.substr(first + 1, end - first - 1);
    }
    size_t end = first;
    while (end < cmd.size() && cmd[end] != L' ' && cmd[end] != L'\t') ++end;
    return cmd.substr(first, end - first);
}
// knownFolderPath：封装 SHGetKnownFolderPath 并在返回后释放 CoTaskMem 分配的字符串。
std::wstring knownFolderPath(REFKNOWNFOLDERID fid) {
    PWSTR p = nullptr;
    const HRESULT hr = SHGetKnownFolderPath(fid, 0, nullptr, &p);
    if (FAILED(hr) || !p) throw CardError(2, "E_INTERNAL", "SHGetKnownFolderPath failed");
    std::wstring out(p);
    CoTaskMemFree(p);
    return out;
}
// startupDirectory：解析实际 Startup 目录；输出 redirected（与默认尾部不同）与
// overridden（--startup-dir 手动覆盖）；失败抛 1/2 类 CardError。
std::wstring startupDirectory(const Options& o, bool& redirected, bool& overridden) {
    std::wstring actual;
    if (!o.startupDir.empty()) {
        // 手动覆盖仅接受绝对路径，避免依靠当前工作目录造成落盘位置漂移
        const std::wstring custom = toWide(o.startupDir);
        if (PathIsRelativeW(custom.c_str()))
            throw CardError(1, "E_ARG", "--startup-dir must be absolute");
        actual = toAbsolutePath(custom);
        overridden = true;
        redirected = true;
    } else {
        // HKLM 对应公共启动目录，HKCU 对应用户启动目录；系统返回已应用重定向的路径
        actual = knownFolderPath(o.hive == Hive::HKLM ? FOLDERID_CommonStartup
                                                      : FOLDERID_Startup);
        const std::wstring base = knownFolderPath(o.hive == Hive::HKLM
            ? FOLDERID_ProgramData : FOLDERID_RoamingAppData);
        const std::wstring tail = (o.hive == Hive::HKLM)
            ? L"\\Microsoft\\Windows\\Start Menu\\Programs\\StartUp"
            : L"\\Microsoft\\Windows\\Start Menu\\Programs\\Startup";
        // 与默认拼接结果做不区分大小写比较；不同即提示重定向或本地化名称
        redirected = (_wcsicmp(actual.c_str(), (base + tail).c_str()) != 0);
        overridden = false;
    }
    if (actual.size() > kMaxPathChars)
        throw CardError(1, "E_ARG", "startup directory too long");
    // 日志只记布尔状态，不输出含用户名的完整目录
    emitLog(1, "startup.path.resolved", 0,
            (std::string("startup folder resolved: redirected=") +
             (redirected ? "1" : "0") + " overridden=" + (overridden ? "1" : "0")).c_str());
    return actual;
}
```
条件：见卡头前提；`--startup-dir` 须为绝对路径且位于隔离靶场；默认路径经 `SHGetKnownFolderPath` 获取，不硬编码 `%APPDATA%`。
检测/噪声：`SHGetKnownFolderPath` 不写注册表或文件；`startup.path.resolved` 只提示是否重定向/覆盖，不泄露目录原文。

### 8. Run / RunOnce 注册表读写与删除

本段封装 `openRunKey`、`readRunValue`、`writeRunValue` 与 `deleteRunValue`：按 `--hive` 与 `--run-key` 选择根键和子键，统一把 `ERROR_ACCESS_DENIED` 映射为退出码 4、`E_PERM`；写值固定 `REG_SZ` 并遵守 260 字符命令行上限，删除按不存在视为幂等成功。

```cpp
// Run键与启动文件夹.cpp 第 8/14 段：Run / RunOnce 注册表读写与删除
// runSubKey：按键类别返回官方四键中对应的子键路径。
std::wstring runSubKey(RunKeyKind kind) {
    return (kind == RunKeyKind::Run) ? std::wstring(kRunSubKey) : std::wstring(kRunOnceSubKey);
}
// openRunKey：打开或创建目标 Run/RunOnce 键；返回 HKEY，键不存在且非创建时返回 nullptr；
// 访问被拒抛 E_PERM(4)，其余 API 失败抛 E_INTERNAL(2)。
HKEY openRunKey(Hive hive, RunKeyKind kind, DWORD access, bool create) {
    HKEY root = (hive == Hive::HKCU) ? HKEY_CURRENT_USER : HKEY_LOCAL_MACHINE;
    const std::wstring sub = runSubKey(kind);
    HKEY h = nullptr;
    // 写 HKLM 需要管理员令牌；非管理员在此即收到 ERROR_ACCESS_DENIED
    const LONG rc = create
        ? RegCreateKeyExW(root, sub.c_str(), 0, nullptr, REG_OPTION_NON_VOLATILE,
                          access, nullptr, &h, nullptr)
        : RegOpenKeyExW(root, sub.c_str(), 0, access, &h);
    if (rc == ERROR_FILE_NOT_FOUND && !create) return nullptr;
    if (rc == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", "registry access denied (HKLM requires admin)");
    if (rc != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", ("RegOpenKeyExW/RegCreateKeyExW failed: " +
                                          std::to_string(rc)).c_str());
    return h;
}
// readRunValue：读取指定值名；返回是否存在，并输出 REG_SZ 数据与实际类型；
// 类型不是 REG_SZ 时仍返回 true 由调用方核对并判 E_VERIFY，不静默转换。
bool readRunValue(Hive hive, RunKeyKind kind, const std::wstring& name,
                  std::wstring& out, DWORD& outType) {
    HKEY h = openRunKey(hive, kind, KEY_QUERY_VALUE, false);
    if (!h) { out.clear(); outType = 0; return false; }
    DWORD type = 0, bytes = 0;
    // 第一遍查询类型与字节数，避免固定缓冲截断长值
    LONG rc = RegQueryValueExW(h, name.c_str(), nullptr, &type, nullptr, &bytes);
    if (rc == ERROR_FILE_NOT_FOUND) { RegCloseKey(h); out.clear(); outType = 0; return false; }
    if (rc != ERROR_SUCCESS) {
        RegCloseKey(h);
        if (rc == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "registry query denied");
        throw CardError(2, "E_INTERNAL", ("RegQueryValueExW size failed: " +
                                          std::to_string(rc)).c_str());
    }
    outType = type;
    // 额外补 4 字节零，确保按 wchar_t 读取时一定有终止符
    std::vector<BYTE> buf(bytes + sizeof(wchar_t), 0);
    rc = RegQueryValueExW(h, name.c_str(), nullptr, nullptr, buf.data(), &bytes);
    RegCloseKey(h);
    if (rc != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", ("RegQueryValueExW data failed: " +
                                          std::to_string(rc)).c_str());
    if (type != REG_SZ || (bytes % sizeof(wchar_t)) != 0) {
        out.clear();
        return true;
    }
    out.assign(reinterpret_cast<const wchar_t*>(buf.data()), bytes / sizeof(wchar_t));
    // 去掉末尾 NUL，保留与写入前一致的命令行文本
    while (!out.empty() && out.back() == L'\0') out.pop_back();
    return true;
}
// writeRunValue：以 REG_SZ 写入命令行；超 260 字符抛 E_ARG(1)，权限不足抛 E_PERM(4)。
void writeRunValue(Hive hive, RunKeyKind kind, const std::wstring& name,
                   const std::wstring& command) {
    if (command.empty() || command.size() > kMaxCommandChars)
        throw CardError(1, "E_ARG", "Run command length invalid");
    HKEY h = openRunKey(hive, kind, KEY_SET_VALUE | KEY_QUERY_VALUE, true);
    // REG_SZ 字节数含结尾 NUL；REG_SZ 类型固定，不写 REG_EXPAND_SZ
    const DWORD bytes = static_cast<DWORD>((command.size() + 1) * sizeof(wchar_t));
    const LONG rc = RegSetValueExW(h, name.c_str(), 0, REG_SZ,
                                   reinterpret_cast<const BYTE*>(command.c_str()), bytes);
    RegCloseKey(h);
    if (rc == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", "RegSetValueExW denied (HKLM requires admin)");
    if (rc != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", ("RegSetValueExW failed: " +
                                          std::to_string(rc)).c_str());
}
// deleteRunValue：用 RegDeleteValueW 删除值；键或值不存在返回 false（幂等），权限不足抛 E_PERM(4)。
bool deleteRunValue(Hive hive, RunKeyKind kind, const std::wstring& name) {
    HKEY h = openRunKey(hive, kind, KEY_SET_VALUE, false);
    if (!h) return false;
    const LONG rc = RegDeleteValueW(h, name.c_str());
    RegCloseKey(h);
    if (rc == ERROR_FILE_NOT_FOUND) return false;
    if (rc == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", "RegDeleteValueW denied");
    if (rc != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", ("RegDeleteValueW failed: " +
                                          std::to_string(rc)).c_str());
    return true;
}
```
条件：见卡头前提；写 HKLM 需管理员；`RegQueryValueExW` 只接受 `REG_SZ` 读回核对；不递归删除整个 Run 键。
检测/噪声：`RegSetValueExW` 命中 Sysmon 13（`RegistryValueSet`）与 12（键创建时），`RegDeleteValueW` 命中 Sysmon 13 删除类作；须配置采集对应注册表路径。

### 9. COM 初始化与 Startup 快捷方式读写删

本段用 `IShellLinkW::SetPath` → `SetWorkingDirectory` → `IPersistFile::Save` 写入 `<LNK_NAME>.lnk`，用 `IPersistFile::Load` + `IShellLinkW::GetPath(SLGP_RAWPATH)` 读回目标，用 `DeleteFileW` 删除。`ComGuard` 负责线程 COM 初始化与配对注销，所有接口指针在返回或抛错前释放。

```cpp
// Run键与启动文件夹.cpp 第 9/14 段：COM 初始化与 Startup 快捷方式读写删
// ComGuard：构造时 CoInitializeEx(COINIT_APARTMENTTHREADED)，析构时按 owns 决定是否
// CoUninitialize；RPC_E_CHANGED_MODE/S_FALSE 表示线程已有其他套间或已初始化，不重复注销。
struct ComGuard {
    bool owns = false;
    ComGuard() {
        const HRESULT hr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
        if (hr == S_OK) owns = true;
        else if (hr == S_FALSE || hr == RPC_E_CHANGED_MODE) owns = false;
        else throw CardError(2, "E_INTERNAL", "CoInitializeEx failed");
    }
    ~ComGuard() { if (owns) CoUninitialize(); }
};
// ensureLnkSuffix：链接名统一补 .lnk 后缀（已有时不重复补），避免 Save 写成无扩展名文件。
std::wstring ensureLnkSuffix(const std::string& name) {
    std::wstring w = toWide(name);
    const std::wstring suffix = L".lnk";
    if (w.size() >= suffix.size() &&
        _wcsicmp(w.c_str() + w.size() - suffix.size(), suffix.c_str()) == 0)
        return w;
    return w + suffix;
}
// lnkAbsolutePath：拼接实际启动目录与链接文件名，长度超 260 抛 E_ARG(1)。
std::wstring lnkAbsolutePath(const std::wstring& dir, const std::string& name) {
    const std::wstring full = dir + L"\\" + ensureLnkSuffix(name);
    if (full.size() > kMaxPathChars)
        throw CardError(1, "E_ARG", "shortcut path exceeds 260 characters");
    return full;
}
// mapHrError：把 COM HRESULT 映射为 D02 退出码与短码并抛出；访问拒绝归 4，其余归 2。
[[noreturn]] void mapHrError(HRESULT hr, const char* op) {
    if (hr == E_ACCESSDENIED || hr == HRESULT_FROM_WIN32(ERROR_ACCESS_DENIED))
        throw CardError(4, "E_PERM", (std::string(op) + " access denied").c_str());
    throw CardError(2, "E_INTERNAL", (std::string(op) + " failed").c_str());
}
// writeStartupShortcut：在 lnkAbs 创建指向 hostAbs 的快捷方式并设置工作目录；
// 输入为绝对路径，无返回值；COM 或 Save 失败抛 2/4 类 CardError。
void writeStartupShortcut(const std::wstring& lnkAbs, const std::wstring& hostAbs) {
    ComGuard com;
    IShellLinkW* link = nullptr;
    IPersistFile* file = nullptr;
    HRESULT hr = CoCreateInstance(CLSID_ShellLink, nullptr, CLSCTX_INPROC_SERVER,
                                  IID_IShellLinkW, reinterpret_cast<void**>(&link));
    if (FAILED(hr)) mapHrError(hr, "CoCreateInstance(CLSID_ShellLink)");
    // 工作目录取宿主所在目录，保证宿主使用相对路径读取同目录文件时仍能启动
    const std::wstring workDir = std::filesystem::path(hostAbs).parent_path().wstring();
    if (SUCCEEDED(hr)) hr = link->SetPath(hostAbs.c_str());
    if (SUCCEEDED(hr)) hr = link->SetWorkingDirectory(workDir.c_str());
    if (SUCCEEDED(hr)) hr = link->SetDescription(L"CSKF lab startup shortcut");
    if (SUCCEEDED(hr))
        hr = link->QueryInterface(IID_IPersistFile, reinterpret_cast<void**>(&file));
    // fRemember=TRUE 表示立即把快捷方式状态持久化到磁盘
    if (SUCCEEDED(hr)) hr = file->Save(lnkAbs.c_str(), TRUE);
    if (file) file->Release();
    if (link) link->Release();
    if (FAILED(hr)) mapHrError(hr, "IPersistFile::Save");
}
// readStartupShortcutTarget：解析 lnkAbs 的目标路径到 target；文件不存在返回 false，
// 权限不足抛 E_PERM(4)，其他解析失败抛 E_INTERNAL(2)。
bool readStartupShortcutTarget(const std::wstring& lnkAbs, std::wstring& target) {
    ComGuard com;
    IShellLinkW* link = nullptr;
    IPersistFile* file = nullptr;
    HRESULT hr = CoCreateInstance(CLSID_ShellLink, nullptr, CLSCTX_INPROC_SERVER,
                                  IID_IShellLinkW, reinterpret_cast<void**>(&link));
    if (SUCCEEDED(hr))
        hr = link->QueryInterface(IID_IPersistFile, reinterpret_cast<void**>(&file));
    if (SUCCEEDED(hr)) hr = file->Load(lnkAbs.c_str(), STGM_READ);
    const bool missing = (hr == HRESULT_FROM_WIN32(ERROR_FILE_NOT_FOUND));
    wchar_t buf[MAX_PATH + 1] = {};
    // SLGP_RAWPATH 返回原始路径而非 UNC/短路径，便于与注册表值逐字核对
    if (SUCCEEDED(hr)) hr = link->GetPath(buf, MAX_PATH, nullptr, SLGP_RAWPATH);
    if (file) file->Release();
    if (link) link->Release();
    if (missing) { target.clear(); return false; }
    if (FAILED(hr)) mapHrError(hr, "IShellLinkW::GetPath");
    target = buf;
    return true;
}
// deleteStartupShortcut：DeleteFileW 删除 lnk；不存在返回 false（幂等），
// 访问拒绝抛 E_PERM(4)，其他错误抛 E_INTERNAL(2)。
bool deleteStartupShortcut(const std::wstring& lnkAbs) {
    if (DeleteFileW(lnkAbs.c_str())) return true;
    const DWORD err = GetLastError();
    if (err == ERROR_FILE_NOT_FOUND) return false;
    if (err == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", "DeleteFileW denied");
    throw CardError(2, "E_INTERNAL", ("DeleteFileW failed: " +
                                      std::to_string(err)).c_str());
}
```
条件：见卡头前提；`IPersistFile::Save` 与 `Load` 必须传入绝对路径；本段只操作实际启动目录内由 `<LNK_NAME>` 指定的单个快捷方式。
检测/噪声：`Save` 命中 Sysmon 11（`FileCreate`，`TargetFilename` 含 `\\Startup\\` 与 `.lnk`）；`Load` 读快捷方式通常无独立 Sysmon 事件；`DeleteFileW` 删除行为取决于文件审计配置。

### 10. install 编排：写 Run/RunOnce 值、建 lnk 与读回核对

本段按「绝对路径与宿主存在校验 → 实际启动目录解析 → 写前状态快照 → 写注册表值 → 写快捷方式 → 两路读回核对」顺序执行；快照只记录长度与存在标志，读回不一致抛 `E_VERIFY(3)`，`RunOnce` 分支记一次性生命周期提示。

```cpp
// Run键与启动文件夹.cpp 第 10/14 段：install 编排、写前快照与读回核对
// doInstall：登记 Run/RunOnce 值与 Startup 快捷方式并核对读回结果；输入 Options，
// 返回 0；宿主缺失抛 E_NOT_FOUND(1)，读回不一致抛 E_VERIFY(3)，写被拒抛 E_PERM(4)。
int doInstall(const Options& o) {
    // 自备宿主必须存在且为文件（非目录）；绝对路径化保证 Run 值可脱离当前工作目录解析
    const std::wstring hostAbs = toAbsolutePath(toWide(o.hostExe));
    const DWORD attr = GetFileAttributesW(hostAbs.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES)
        throw CardError(1, "E_NOT_FOUND", "host_exe not found");
    if (attr & FILE_ATTRIBUTE_DIRECTORY)
        throw CardError(1, "E_ARG", "host_exe is a directory");
    const std::wstring command = registryCommandFromExe(hostAbs);
    const std::wstring name = toWide(o.valueName);
    bool redirected = false, overridden = false;
    const std::wstring dir = startupDirectory(o, redirected, overridden);
    const std::wstring lnk = lnkAbsolutePath(dir, o.lnkName);
    // 写前只读快照：记录是否已有同名值与快捷方式及其长度，不打印值内容或完整路径
    std::wstring prevValue; DWORD prevType = 0;
    const bool hadValue = readRunValue(o.hive, o.keyKind, name, prevValue, prevType);
    std::wstring prevTarget;
    const bool hadLnk = readStartupShortcutTarget(lnk, prevTarget);
    emitLog(1, "state.snapshot", 0,
            (std::string("pre-write state: value_existed=") + (hadValue ? "1" : "0") +
             " value_len=" + std::to_string(prevValue.size()) +
             " lnk_existed=" + (hadLnk ? "1" : "0")).c_str());
    // 第一步：RegSetValueExW 写 REG_SZ 命令行；HKLM 无管理员时在此抛 E_PERM
    writeRunValue(o.hive, o.keyKind, name, command);
    emitLog(1, "registry.value.set", 0,
            (std::string("REG_SZ value written: value_len=") + std::to_string(name.size()) +
             " cmd_len=" + std::to_string(command.size())).c_str());
    // 第二步：IShellLinkW/IPersistFile 在解析出的实际启动目录落盘 .lnk
    writeStartupShortcut(lnk, hostAbs);
    emitLog(1, "shortcut.saved", 0,
            (std::string("startup shortcut saved: lnk_name_len=") +
             std::to_string(ensureLnkSuffix(o.lnkName).size())).c_str());
    // 读回核对注册表：类型必须仍为 REG_SZ 且命令原文逐字一致
    std::wstring readValue; DWORD readType = 0;
    const bool exists = readRunValue(o.hive, o.keyKind, name, readValue, readType);
    if (!exists || readType != REG_SZ || readValue != command)
        throw CardError(3, "E_VERIFY", "registry value readback mismatch");
    emitLog(1, "registry.value.verified", 0, "REG_SZ value readback matched");
    // 读回核对快捷方式目标（大小写不敏感，避免盘符或路径大小写差异造成误判）
    std::wstring readTarget;
    if (!readStartupShortcutTarget(lnk, readTarget) ||
        _wcsicmp(readTarget.c_str(), hostAbs.c_str()) != 0)
        throw CardError(3, "E_VERIFY", "shortcut target readback mismatch");
    emitLog(1, "shortcut.target.verified", 0, "shortcut target readback matched");
    // RunOnce 默认先删后跑，登录后值即消失；重复验证必须重新执行 install 写回
    if (o.keyKind == RunKeyKind::RunOnce)
        emitLog(2, "runonce.ephemeral", 0,
                "RunOnce value is deleted before execution; re-write before repeat verify");
    emitLog(1, "install.ok", 0, "registry and shortcut readback verified");
    return 0;
}
```
条件：见卡头前提；写 HKLM 需管理员；写前若已有同名值或同名 `.lnk` 会被覆盖，须先按「清理与回滚」导出备份。
检测/噪声：`RegSetValueExW` → Sysmon 13（Run/RunOnce 值设置）与 12（建键时）；`IPersistFile::Save` → Sysmon 11（Startup `.lnk` 落盘）；本段日志均不含宿主绝对路径。

### 11. verify 编排与直接执行登记命令

本段先读回注册表值与快捷方式目标并核对两者指向同一宿主；`--launch` 时用 `CreateProcessW` 按登记命令行直接拉起自备宿主，在 `--timeout-ms` 内等待退出并在超时后终止该自建进程。直接执行的父进程是本工具，不是登录流程中的 `explorer.exe`。

```cpp
// Run键与启动文件夹.cpp 第 11/14 段：verify 编排与直接执行登记命令
// doVerify：只读核对两处登记一致性，按需直接执行登记命令；输入 Options，返回 0；
// 值或快捷方式缺失抛 E_NOT_FOUND(1)，指向不一致抛 E_VERIFY(3)，启动超时抛 E_TIMEOUT(2)。
int doVerify(const Options& o) {
    const std::wstring name = toWide(o.valueName);
    bool redirected = false, overridden = false;
    const std::wstring dir = startupDirectory(o, redirected, overridden);
    const std::wstring lnk = lnkAbsolutePath(dir, o.lnkName);
    // 第一步：读取注册表值；RunOnce 可能已在登录后自动删除，缺失按 E_NOT_FOUND 报告
    std::wstring value; DWORD type = 0;
    if (!readRunValue(o.hive, o.keyKind, name, value, type)) {
        emitLog(2, "registry.value.absent", 1,
                "Run value missing (RunOnce may have been consumed)");
        throw CardError(1, "E_NOT_FOUND", "Run value missing");
    }
    if (type != REG_SZ)
        throw CardError(3, "E_VERIFY", "Run value type is not REG_SZ");
    emitLog(1, "registry.value.verified", 0, "REG_SZ value present");
    // 第二步：读取快捷方式目标并核对与注册表值中的可执行路径一致
    std::wstring target;
    if (!readStartupShortcutTarget(lnk, target)) {
        emitLog(2, "shortcut.absent", 1, "Startup shortcut missing");
        throw CardError(1, "E_NOT_FOUND", "Startup shortcut missing");
    }
    if (_wcsicmp(exeFromCommand(value).c_str(), target.c_str()) != 0)
        throw CardError(3, "E_VERIFY", "registry command and shortcut target differ");
    emitLog(1, "shortcut.target.verified", 0, "shortcut target present");
    emitLog(1, "artifacts.consistent", 0, "registry value and shortcut point to same host");
    // 第三步：--launch 仅验证登记命令行可被系统拉起，不模拟 explorer.exe 登录触发
    if (o.launch) {
        // CreateProcessW 在调用中可能改写命令行缓冲，故使用可写副本
        std::vector<wchar_t> cmd(value.begin(), value.end());
        cmd.push_back(L'\0');
        STARTUPINFOW si{}; si.cb = sizeof(si);
        PROCESS_INFORMATION pi{};
        // CREATE_NO_WINDOW 只隐藏新建控制台窗口；子进程权限与当前靶场令牌一致
        if (!CreateProcessW(nullptr, cmd.data(), nullptr, nullptr, FALSE,
                            CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi))
            throw CardError(2, "E_INTERNAL", ("CreateProcessW failed: " +
                                              std::to_string(GetLastError())).c_str());
        const DWORD wait = WaitForSingleObject(pi.hProcess, o.timeoutMs);
        if (wait == WAIT_TIMEOUT) {
            // 超时后终止自建测试宿主，避免靶场残留子进程
            TerminateProcess(pi.hProcess, 1);
            WaitForSingleObject(pi.hProcess, 1000);
            CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
            throw CardError(2, "E_TIMEOUT", "launched host timed out");
        }
        if (wait != WAIT_OBJECT_0) {
            CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
            throw CardError(2, "E_INTERNAL", "WaitForSingleObject failed");
        }
        DWORD exitCode = 0;
        GetExitCodeProcess(pi.hProcess, &exitCode);
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        emitLog(1, "host.launched", 0, "registered command launched directly");
        emitLog(1, "host.exited", 0,
                ("launched host exited: code=" + std::to_string(exitCode)).c_str());
    }
    emitLog(1, "verify.ok", 0, "startup artifacts verified");
    return 0;
}
```
条件：见卡头前提；`--launch` 仅对隔离靶场自备宿主使用，且需在 `--action verify` 下；真实登录触发须在靶场注销重登另行观察。
检测/噪声：读回本身无独立系统事件；`--launch` 命中 Sysmon 1（本工具为 `ParentImage`，`Image`/`CommandLine` 为自备宿主）与 Sysmon 7（宿主加载模块）；不等同于登录阶段 `explorer.exe` 为父进程的事件。

### 12. cleanup 编排：删值、删 lnk 与残留复验

本段按 `RegDeleteValueW` 与 `DeleteFileW` 幂等删除登记项，随后重新读取注册表值并检查 `.lnk` 文件不存在；若仍有残留抛 `E_VERIFY(3)`。`RunOnce` 值已被登录流程消费时按已达成处理，避免把不存在误报为失败。

```cpp
// Run键与启动文件夹.cpp 第 12/14 段：cleanup 编排、幂等删除与残留复验
// doCleanup：删除指定 Run/RunOnce 值与 Startup 快捷方式并复验无残留；输入 Options，
// 返回 0；删除被拒抛 E_PERM(4)，复验仍有残留抛 E_VERIFY(3)。
int doCleanup(const Options& o) {
    const std::wstring name = toWide(o.valueName);
    bool redirected = false, overridden = false;
    const std::wstring dir = startupDirectory(o, redirected, overridden);
    const std::wstring lnk = lnkAbsolutePath(dir, o.lnkName);
    // 第一步：删值；RunOnce 值可能已在登录后自动删除，返回 false 即视为已达成
    const bool valDeleted = deleteRunValue(o.hive, o.keyKind, name);
    emitLog(1, valDeleted ? "cleanup.value.deleted" : "cleanup.value.absent", 0,
            valDeleted ? "Run value deleted" : "Run value already absent");
    // 第二步：删快捷方式；不存在视为幂等成功
    const bool lnkDeleted = deleteStartupShortcut(lnk);
    emitLog(1, lnkDeleted ? "cleanup.lnk.deleted" : "cleanup.lnk.absent", 0,
            lnkDeleted ? "Startup shortcut deleted" : "Startup shortcut already absent");
    // 第三步：重新读取两处状态，确认清理真正生效而不只依赖删除 API 返回值
    std::wstring afterValue; DWORD afterType = 0;
    const bool valRemains = readRunValue(o.hive, o.keyKind, name, afterValue, afterType);
    const bool lnkRemains = (GetFileAttributesW(lnk.c_str()) != INVALID_FILE_ATTRIBUTES);
    if (valRemains || lnkRemains)
        throw CardError(3, "E_VERIFY", "cleanup incomplete: residual artifact");
    emitLog(1, "cleanup.verified", 0, "registry value and shortcut absent after cleanup");
    return 0;
}
```
条件：见卡头前提；清理须传入与登记时相同的 `<VALUE_NAME>`、`<LNK_NAME>`、`--hive`、`--run-key` 及（如有）`--startup-dir`；不删除其他启动项。
检测/噪声：`RegDeleteValueW` 命中 Sysmon 13 的删除类作；`.lnk` 删除是否产生 Sysmon 11 取决于过滤配置，文件审计需另行开启；`cleanup.verified` 为本程序自产记录。

### 13. selftest 只读状态自检

本段在**不写注册表与文件、不初始化 COM 写接口、不启动进程**的前提下，合并配置并只读检查宿主存在性、实际启动目录是否重定向，以及当前 `<VALUE_NAME>` 与 `<LNK_NAME>` 是否已存在；`stdout` 只输出布尔摘要与标志位，便于清理前核对。

```cpp
// Run键与启动文件夹.cpp 第 13/14 段：selftest 只读状态自检
// doSelftest：只读核对配置与当前登记状态；输入 Options，返回 0；
// 路径非法抛 1/3 类 CardError，绝不在本函数写注册表、写文件或创建进程。
int doSelftest(const Options& o) {
    // 只规范路径与查询属性，不要求宿主存在，便于安装前核对目标路径
    const std::wstring hostAbs = toAbsolutePath(toWide(o.hostExe));
    const DWORD attr = GetFileAttributesW(hostAbs.c_str());
    const int hostExists = (attr != INVALID_FILE_ATTRIBUTES &&
                            !(attr & FILE_ATTRIBUTE_DIRECTORY)) ? 1 : 0;
    bool redirected = false, overridden = false;
    const std::wstring dir = startupDirectory(o, redirected, overridden);
    const std::wstring lnk = lnkAbsolutePath(dir, o.lnkName);
    const std::wstring name = toWide(o.valueName);
    // 只读查询：RegOpenKeyExW/RegQueryValueExW 与 IPersistFile::Load(STGM_READ)
    std::wstring curValue; DWORD curType = 0;
    const int valueExists = readRunValue(o.hive, o.keyKind, name, curValue, curType) ? 1 : 0;
    std::wstring curTarget;
    const int lnkExists = readStartupShortcutTarget(lnk, curTarget) ? 1 : 0;
    // stdout 摘要只含布尔与范围标记，不打印完整目录、值数据或宿主路径
    std::printf("selftest ok: action=selftest hive=%s run_key=%s host_exists=%d "
                "startup_redirected=%d startup_overridden=%d value_exists=%d "
                "lnk_exists=%d no_write=1\n",
                (o.hive == Hive::HKCU) ? "HKCU" : "HKLM",
                (o.keyKind == RunKeyKind::Run) ? "Run" : "RunOnce",
                hostExists, redirected ? 1 : 0, overridden ? 1 : 0,
                valueExists, lnkExists);
    emitLog(1, "selftest.ok", 0, "read-only state check finished; no registry or file write");
    return 0;
}
```
条件：见卡头前提；自检只读，不要求管理员权限，但读取 HKLM 或受保护目录仍可能因 ACL 返回 `E_PERM(4)`。
检测/噪声：无写入行为，不产生 Sysmon 11/12/13 写事件；`startup.path.resolved` 与 `selftest.ok` 仅为程序自产日志。

### 14. run 编排、帮助输出与 main 异常兜底

本段给出 `--help` 用法、`run` 的四动作分发，以及 `main` 对 `CardError`、`std::exception` 与未知异常的统一兜底：受控错误原样透传退出码 0–4 与短码，非受控异常按 `E_INTERNAL(2)` 返回，避免在日志中泄漏异常细节以外的敏感信息。

```cpp
// Run键与启动文件夹.cpp 第 14/14 段：run 编排、帮助输出与 main 异常兜底
// printHelp：向 stdout 打印本卡参数摘要，不解析配置、不访问注册表与文件。
void printHelp() {
    std::printf(
        "Run键与启动文件夹 (R-C2X-234) — 隔离靶场自用\n"
        "用法: Run键与启动文件夹.exe [--action install|verify|cleanup|selftest]\n"
        "  --config <path>       JSON 配置（D02：<CONFIG_FILE>）\n"
        "  --log-level <level>   DEBUG|INFO|WARN|ERROR（D02：<LOG_LEVEL>）\n"
        "  --host-exe <path>     自备宿主路径（D02：<HOST_EXE>）\n"
        "  --value-name <name>   注册表值名（<VALUE_NAME>）\n"
        "  --lnk-name <name>     启动目录快捷方式名（<LNK_NAME>）\n"
        "  --hive hkcu|hklm      默认 hkcu；hklm 需管理员\n"
        "  --run-key run|runonce 默认 run\n"
        "  --startup-dir <path>  覆盖实际启动目录（绝对路径）\n"
        "  --launch              仅 verify：直接执行登记命令\n"
        "  --timeout-ms <ms>     --launch 等待上限，1000–60000\n"
        "  --help\n");
}
// run：解析参数与四层配置，再分发到四个动作；输入 argc/argv，返回 D02 退出码 0–4。
int run(int argc, char** argv) {
    // 先解析命令行；--help 直接返回，不触碰配置文件
    Options o = parseArgs(argc, argv);
    if (o.help) { printHelp(); return 0; }
    loadConfig(o);
    // 四个动作均返回 0 或抛出 CardError，由 main 统一记 fatal 日志
    switch (o.action) {
        case Action::Install:  return doInstall(o);
        case Action::Verify:   return doVerify(o);
        case Action::Cleanup:  return doCleanup(o);
        case Action::Selftest: return doSelftest(o);
    }
    throw CardError(1, "E_ARG", "unknown action");
}
}  // namespace
// main：程序入口；捕获受控 CardError 与标准/未知异常，统一输出 fatal 日志并返回退出码。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        // 受控错误按自带退出码与「短码: 详情」写 fatal，详情不含路径或敏感值
        emitLog(3, "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常统一归 E_INTERNAL(2)
        emitLog(3, "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不输出内容，同样归 E_INTERNAL(2)
        emitLog(3, "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；各段按序拼合（去掉段标注注释）后由 `构建：` 命令生成单一 `Run键与启动文件夹.exe`。
检测/噪声：无独立系统行为；`main` 的 `fatal` 日志按 D02 输出 `rc=1–4` 与 `E_*` 短码，不写完整路径与配置原文。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读取配置、不访问注册表与文件 | 0 | `E_OK` |
| `--action selftest` | 只读合并配置、规范宿主路径、查询实际启动目录与当前登记状态，`stdout` 输出布尔摘要（`no_write=1`） | 0 | `E_OK`（`startup.path.resolved`/`selftest.ok`） |
| `--action install`（默认） | 写 `REG_SZ` 值与 Startup `.lnk`，读回核对类型、命令行与快捷方式目标一致；`RunOnce` 记一次性提示 | 0 | `E_OK`（`registry.value.set`/`shortcut.saved`/`install.ok`） |
| `--action verify` | 读回两处登记并核对指向同一宿主；`--launch` 时按登记命令行直接拉起自备宿主并等待退出 | 0 | `E_OK`（`artifacts.consistent`/`verify.ok`；`--launch` 另有 `host.launched`/`host.exited`） |
| `--action cleanup` | `RegDeleteValueW` 删值、`DeleteFileW` 删 lnk，复查两处均不存在 | 0 | `E_OK`（`cleanup.value.deleted`/`cleanup.lnk.deleted`/`cleanup.verified`） |
| 写 HKLM 但当前令牌非管理员 | `RegCreateKeyExW`/`RegSetValueExW` 返回 `ERROR_ACCESS_DENIED`，不落盘；清理/读取 HKLM 同理 | 4 | `E_PERM`（`fatal`） |
| `--run-key runonce` 后重复 `verify` | 值已在登录后执行前自动删除，`verify` 报值缺失；须重新执行 `install` 再验证；`!` 前缀可延迟到运行后删除；`cleanup` 对不存在值幂等 | 1 | `E_NOT_FOUND`（`registry.value.absent`） |
| 启动文件夹被组策略重定向 | `SHGetKnownFolderPath(FOLDERID_Startup)` 返回实际路径，`startup.path.resolved` 记 `redirected=1`；可用 `--startup-dir` 显式覆盖，清理须用同一路径 | 0 | `E_OK`（`startup.path.resolved`） |
| `<HOST_EXE>` 不存在、为目录，或绝对路径/命令行超 260 字符 | 写入前拒绝，不修改注册表与启动目录 | 1 | `E_ARG` / `E_NOT_FOUND`（`fatal`） |
| `verify` 时值与 lnk 指向不同路径，或注册表值类型非 `REG_SZ` | 判定登记不一致，不执行 `--launch` | 3 | `E_VERIFY`（`fatal`） |
| `--launch` 等待宿主超时 | `TerminateProcess` 终止自建测试宿主后退出，不留后台子进程 | 2 | `E_TIMEOUT`（`fatal`） |
| COM 初始化、`CoCreateInstance`、`IPersistFile::Save`/`Load` 失败 | 释放已获取接口后退出；访问拒绝归 4，其余归 2 | 2 或 4 | `E_INTERNAL` / `E_PERM` |
| 清理复验仍有值或 `.lnk` 残留 | 不报成功，提示残留；按权限或占用排查后重试 | 3 | `E_VERIFY`（`cleanup incomplete`） |
| 未知参数、缺值、非法枚举、`--launch` 未配 `verify`、显式 `--config` 不存在 | 参数校验阶段拒绝 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB；`log_level`/`host_exe` 类型不符 | 文件层或类型校验拒绝 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |

## 对应检测观测

以下观测点按库内 [Windows 启动链全景：检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.3 节、[注册表 Run 键与启动目录：T1547.001 片段注释](../../../../检测响应/持久化与启动链/注册表Run键与启动目录-T1547.001.md)、[Run 与 RunOnce 语义](../../../../检测响应/持久化与启动链/Windows启动链全景/拆解注释/Run键与RunOnce语义.md) 与 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡只做文档核对，未在实机采集事件，字段名以目标 Windows 版本与 Sysmon 配置为准，具体规则名与阈值**写卡时回填**。

- **Sysmon 13（RegistryValueSet）与 12（RegistryKeyCreate/Delete）**：`RegSetValueExW` 写 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`（或 `RunOnce`）产生事件 13，关键字段为 `EventType`（`CreateValue`/`SetValue`）、`TargetObject`、`Details`（`REG_SZ` 命令行原文），`Image` 为写入进程。`RegCreateKeyExW` 在键尚不存在时另产生事件 12。检测侧对 `TargetObject` 匹配 `\\CurrentVersion\\Run` 与 `\\RunOnce`，并同时覆盖 `HKLM` 与 `HKU\<SID>` 视图；32 位进程写 HKLM 时留意 `WOW6432Node`。清理时的 `RegDeleteValueW` 产生 13 的删除类记录（若配置采集）。详见库内 [检测映射第 2.3 节](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 的 Sigma 规则方向。
- **Sysmon 11（FileCreate）与启动目录文件基线**：`IPersistFile::Save` 在 `FOLDERID_Startup`（用户级默认 `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`）或 `FOLDERID_CommonStartup` 落盘 `<LNK_NAME>.lnk`，事件 11 记录 `TargetFilename`、`Image` 与 `Hashes`。组策略重定向时路径不再是默认 `%APPDATA%` 尾部，规则应基于实际已知文件夹路径或 `\\Startup\\` 片段并排除业务白名单。`.lnk` 为二进制 Shell Link 结构，解析目标与工作目录可对照 [Windows 取证痕迹手册](../../../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/README.md) 与 [YARA 文件规则](../../../../检测响应/YARA文件规则/README.md)；误报来自正常安装程序自启动项。
- **Sysmon 1（ProcessCreate）与安全日志 4688**：真实交互登录时由 `explorer.exe` 处理 Run 值与 Startup `.lnk`，可见 `ParentImage` 为 `explorer.exe`、`CommandLine` 等于 Run 值命令行；系统可能**延迟**执行，登录后短时间内无子进程不能排除持久化。本卡 `verify --launch` 的父进程是本工具，按 `ParentImage` 区分「直接执行验证」与「登录触发」。开启命令行采集的 4688 可作等价数据源；注册表 SACL 审计（安全日志 4657/4663，需事先给键设置 SACL）可补充谁在何时改写键值，见库内 [Windows 审计证据](../../../../检测响应/Windows审计证据/README.md)。
- **Sysmon 7（Image loaded）与宿主侧行为**：宿主进程被拉起后加载自身所需模块与 DLL，事件 7 记录 `ImageLoaded`、`Signed` 与进程关联；可结合自建宿主加载自备 DLL 的行为识别测试链路。宿主不执行真实载荷、不连接外部地址，因此无 C2 流量特征；若把同一机制替换为真实宿主需另按对应模块与网络观测分析。
- **RunOnce 生命周期与值名前缀**：`RunOnce` 默认在命令执行**前**删除值，事后注册表可能无残留，须依靠实时 Sysmon 13/进程创建记录回推；值名前缀 `!`（运行后再删、失败重试）与 `*`（安全模式执行）是正常机制但需结合语境判断，规则匹配值名时不要做精确等值。`HKLM\...\RunOnce` 仅在重启后由管理员组成员登录时执行，单看「值存在」不能推断已运行。
- **ATT&CK 与误报**：对应 **`T1547.001` Boot or Logon Autostart Execution: Registry Run Keys / Startup Folder**（<https://attack.mitre.org/techniques/T1547/001/>），库内映射见 [Windows 启动链全景：检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 与 [注册表 Run 键与启动目录-T1547.001.md](../../../../检测响应/持久化与启动链/注册表Run键与启动目录-T1547.001.md)；Sigma 规则写法见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)，本卡专属规则名与阈值**写卡时回填**。误报面：合法软件安装器、更新程序与用户自启工具都会写 Run 键与 Startup `.lnk`；应以「写入进程 + 值内容指向用户可写目录或未签名自备宿主 + 启动目录新增 `.lnk` + 登录时 `explorer.exe` 子进程」多源关联，而非单点判定。

## 清理与回滚

- 程序内清理：在隔离靶场执行 `Run键与启动文件夹.exe --action cleanup`，参数需与登记时完全一致（含 `--value-name`、`--lnk-name`、`--hive`、`--run-key` 与 `--startup-dir`）；程序依次调用 `RegDeleteValueW` 与 `DeleteFileW`，并复查值与 `.lnk` 均不存在，输出 `cleanup.verified`。`RunOnce` 值已被登录流程消费时按幂等成功处理。
- 覆盖前备份：若登记时目标 Run 值或同名 `.lnk` 已存在，先导出备份再覆盖。注册表可用 `reg export "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" <BACKUP_REG>`（HKLM 同名路径需管理员）；同名 `.lnk` 先复制到不入库的临时备份目录，清理后用 `reg import <BACKUP_REG>` 与回拷文件恢复。本卡默认 `<VALUE_NAME>` 与 `<LNK_NAME>` 使用 `cskf-` 前缀，降低覆盖既有项的概率。
- 复验方法：执行 `--action selftest` 只读核对 `value_exists=0`、`lnk_exists=0`；另用 `reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\Run" /v <VALUE_NAME>`（应返回「找不到指定的注册表项或值」）与 `Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\<LNK_NAME>.lnk"`（组策略重定向时改用 `--startup-dir` 的实际路径，应无输出）核对无残留；再检查 Sysmon 1 中不再出现自备宿主的登录触发记录。
- 删除测试产物：删除编译产生的 `Run键与启动文件夹.exe`、`.obj`、临时 `cskf.json` 与重定向的 `stderr` 日志，以及隔离靶场自备宿主/备份注册表文件；清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_HOST_EXE`、`CSKF_VALUE_NAME`、`CSKF_LNK_NAME`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset`）；若为采集临时调整 Sysmon 配置或审计策略，用备份配置恢复。不提交二进制、真实凭据、注册表导出或日志入库。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-234 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（本目录用途；本次按任务限制只写目标卡文件，未改 README 与交接表）。
- [Run 与 RunOnce 注册表键逐段注释](../../../../检测响应/持久化与启动链/Windows启动链全景/拆解注释/Run键与RunOnce语义.md)（四个基本键、260 字符上限、RunOnce 删除时机与 `!`/`*` 前缀、HKLM RunOnce 管理员登录限制）、[注册表 Run 键与启动目录：T1547.001 片段注释](../../../../检测响应/持久化与启动链/注册表Run键与启动目录-T1547.001.md)（HKCU Run 与启动目录 `.lnk` 原子注释）、[Windows 启动链全景：检测映射](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.3 节（Sysmon 12/13、Sysmon 1 延迟执行、Sigma 规则方向与盲区）。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 审计证据 README](../../../../检测响应/Windows审计证据/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)、[Windows 取证痕迹手册-Psmths README](../../../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/README.md)：事件字段、规则方向与离线痕迹对照。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Run and RunOnce Registry Keys | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/setupapi/run-and-runonce-registry-keys> | 库内归档 `desktop-src/SetupApi/run-and-runonce-registry-keys.md`，文档 `ms.date 07/19/2024` | 文档 CC BY 4.0 |
| RegSetValueExW / RegQueryValueExW / RegDeleteValueW function | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regsetvalueexw> ；<https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regqueryvalueexw> ；<https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regdeletevaluew> | 按 Windows SDK 10.0.22621 头文件语义 | 文档 CC BY 4.0 |
| IShellLinkW interface / IPersistFile::Save | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nn-shobjidl_core-ishelllinkw> ；<https://learn.microsoft.com/en-us/windows/win32/api/objidl/nf-objidl-ipersistfile-save> | 按 Windows SDK 10.0.22621 头文件语义 | 文档 CC BY 4.0 |
| SHGetKnownFolderPath function（FOLDERID_Startup / FOLDERID_CommonStartup） | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shgetknownfolderpath> | 按 Windows SDK 10.0.22621 头文件语义 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1547.001 Boot or Logon Autostart Execution: Registry Run Keys / Startup Folder | The MITRE Corporation | <https://attack.mitre.org/techniques/T1547/001/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| RFC 8259 | IETF | <https://www.rfc-editor.org/rfc/rfc8259> | STD 90，2017-12 | IETF Trust 许可（用于 JSON 解析规则核对） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、GUID、ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。本文不包含真实 C2 地址、令牌、凭据、密钥、真实恶意代码或第三方软件投毒步骤；示例配置、时间戳与值名均为隔离靶场占位或虚构值。本卡为静态撰写与文档核对，未在本机编译、运行或采集事件。
取得日期：2026-12-23。


