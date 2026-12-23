# InstallUtil 安装器类执行链（R-C2X-179）
语言/运行时：C# 5（.NET Framework 4.8，`csc.exe` 编译为托管类库） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：.NET Framework 4.8 `System.Configuration.Install.dll`、`System.dll`、`%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\InstallUtil.exe` ｜ 前提与权限：仅自有隔离靶场与自编程序集；无需管理员（InstallUtil 本身不要求提权；若未传 `/logfile=` 则需在 DLL 所在目录有写权限以生成 `.InstallLog`） ｜ 动作：`csc /target:library 编译安装器类 → InstallUtil.exe /i 或 /U 反射发现 [RunInstaller(true)] 且继承 Installer 的公开类 → 调用 Install/Uninstall → base.Uninstall(savedState) 后 Process.Start 以隐藏窗口启动 <COMMAND>` ｜ 占位符：`<CLASS_NAME>`、`<COMMAND>`、`<INSTALLER_DLL>`、`<CS_FILE>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-179，面向防守方与隔离靶场学习者，说明 Windows 自带 `InstallUtil.exe` 作为系统二进制代理执行（System Binary Proxy Execution）托管安装器类的完整链路：编译期条件、反射发现规则、`/i` 与 `/U` 的分派、触发逻辑落在 `Install`/`Uninstall` 的时机、隐藏窗口子进程的产生方式，以及 Sysmon 1/11、.NET ETW、`.InstallLog` 与 ATT&CK `T1218.004` 的可观测面。卡内给出单文件 C# 源码 `InstallUtil安装器类.cs`，按职责分为 8 段，按序拼合后即为可由 `csc /target:library` 直接编译的完整安装器类库。

**安全边界**：所有示例只使用本机回环、自建测试服务、测试证书与占位符；默认命令为本机 `cmd.exe /c echo cskf-lab-installutil-probe`，只在隔离靶场产生一个短生命周期子进程用于教学观测，不联网、不下载、不写注册表/服务/计划任务、不注入、不提权、不写真实域名、公网 IP、密钥、令牌或外部服务地址。`<COMMAND>` 只放自备无害测试命令；本类库没有任何沙箱校验，把 `<COMMAND>` 换成任意命令即会真实启动它，因此只能由学习者在自有隔离环境自行替换。

占位符合并、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、分段与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与观测对照 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [代码卡 README](../README.md)。**证据状态：文档核对**——编写环境未调用 `csc.exe`/`InstallUtil.exe`、未编译类库、未采集实机 Sysmon/ETW 事件，下述行为均按 .NET Framework 4.8 公开语义与清单行核对写明，不标作 `靶场实测`。

### 调用链关键约定与易错点

1. **反射发现条件（三个同时满足）**：类须 `public`、继承 `System.Configuration.Install.Installer`、标记 `[System.ComponentModel.RunInstaller(true)]`（等价于 `RunInstallerAttribute.Yes`），并有 `public` 无参构造。`InstallUtil.exe` 通过 `AssemblyInstaller` 反射扫描程序集内公开类型；缺特性或未继承 `Installer` 时报 `No public installers with the RunInstallerAttribute.Yes attribute could be found`（进程退出码 1），此时本卡的触发代码根本不会执行。标记 `[RunInstaller(false)]` 同样不会被选中。
2. **`/i` 与 `/U` 的分派及 `Install`/`Uninstall` 双入口**：不传动作开关或传 `/i` 走 `Install(IDictionary savedState)`（随后 `InstallUtil` 还会调用 `Commit`）；传 `/U`（大小写不敏感）走 `Uninstall(IDictionary savedState)`。清单行要求“两者都放触发逻辑以覆盖不同调用”，本卡在 `Install` 与 `Uninstall` 中分别调用统一入口 `RunHook`，`Commit` 与 `Rollback` 只记日志、不重复拉起子进程，避免 `/i` 的 `Install→Commit` 链把同一命令启动两次。
3. **`base.Uninstall(savedState)` 的作用与顺序**：`Installer.Uninstall` 遍历 `Installers` 子安装器集合；本类不添加子安装器，调用它保持清单行形态并预留子安装器扩展位。清单行在 `base.Uninstall(savedState)` **之后**调用 `Process.Start`，因此失败分支中若基类抛异常，触发逻辑不会执行；本卡遵循同一顺序，并在 `RunHook` 内统一捕获、记 `fatal` 后抛 `InstallException`，使 `InstallUtil` 返回 1。
4. **隐藏窗口启动的 API 约束**：`Process.Start(new ProcessStartInfo(command) { WindowStyle = ProcessWindowStyle.Hidden })` 依赖 .NET Framework 下 `UseShellExecute = true` 的默认值：此时 `WindowStyle = Hidden` 生效，shell 会解析 `FileName` 中的可执行文件路径与参数；`CreateNoWindow = true` 只在 `UseShellExecute = false` 时生效，与 `WindowStyle` 组合不能隐藏 `cmd.exe` 控制台窗口。本卡显式设 `UseShellExecute = true` 并把命令拆成 `FileName`/`Arguments`，同时拒绝控制字符与 URL 协议，避免配置文件换行注入或误把网络地址当命令。
5. **编译与位数匹配**：`csc /nologo /target:library /r:System.Configuration.Install.dll /out:<INSTALLER_DLL> <CS_FILE>` 生成托管 DLL；`csc.exe` 位于 `%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\`。64 位 `InstallUtil.exe` 不能加载 32 位（x86 / PE32、`CorFlags` 32BITREQ）程序集，报 `BadImageFormatException`（`An attempt was made to load a program with an incorrect format`）；反之用 `%SystemRoot%\Microsoft.NET\Framework\v4.0.30319\InstallUtil.exe` 加载 AnyCPU 程序集时 `IntPtr.Size` 为 4，行为会变化。本卡在日志中记录程序集 `ProcessorArchitecture` 与宿主位数用于核对，不自动尝试另一个宿主。
6. **日志开关与 `.InstallLog` 副作用**：`/logfile=`（空值）禁止 `InstallUtil` 生成默认 `<INSTALLER_DLL>.InstallLog`；`/LogToConsole=false` 禁止 `InstallUtil` 把安装日志写到控制台；两者**不改变**本卡自己的 JSON Lines 日志。若省略 `/logfile=`，`InstallUtil` 会在 DLL 同目录写入 `<DLL名>.InstallLog`，这是 Sysmon 11 与文件取证的关键落点；目录不可写时即使有 `/logfile=` 也可能影响其他安装器写日志（本类库不写该日志）。
7. **InstallUtil 自定义开关进入 `InstallContext.Parameters`**：InstallUtil 将未识别的 `/key=value` 开关写入 `InstallContext.Parameters`（大小写不敏感的 `Hashtable`），本卡据此实现 `/config=`、`/command=`、`/log-file=`、`/log-level=`、`/selftest=` 与 `/log-stderr=` 的命令行层注入，无需修改 InstallUtil 本身。`/selftest=true` 只做配置合并、JSON 解析、架构核对与日志写出，不启动子进程，供 `校验：` 使用。
8. **提权与策略前提**：InstallUtil 本身不要求管理员；但 AppLocker/WDAC 可执行规则可限制 `InstallUtil.exe` 或托管 DLL 加载，SmartScreen/ASR 规则与企业软件限制策略也可能拦截非标准目录的 DLL。防守方应把这些策略作为缓解层，而不是假定“系统自带即一定可执行”。

## 配置、占位符与日志

D02 固定占位符（本卡仅用以下三项）：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | InstallUtil 上下文参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`/config=` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `/config=` | 可选 UTF-8 JSON 对象，≤1 MiB，无 BOM、无重复键 |
| `<LOG_FILE>` | path，默认 `./cskf.jsonl`；`/log-file=` > `CSKF_LOG_FILE` > `CSKF_LOG_FILE_DEFAULT` | `log_file` | `CSKF_LOG_FILE` | `CSKF_LOG_FILE_DEFAULT` | `/log-file=` | 本卡自产 JSON Lines 日志路径，≤260 字符，父目录须存在 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `/log-level=` | 日志过滤级别，低于该级别不写 |

清单行给出的本卡专有占位符（非 D02 固定表，按交接行逐项覆盖；不写进可提交源码常量）：

| 占位符 | 含义与注入层 | 取值约束 |
| --- | --- | --- |
| `<CLASS_NAME>` | 源码中标记 `[RunInstaller(true)]` 并继承 `Installer` 的公开类名；本卡源码固定为 `CskfLabInstaller` | 合法 C# 标识符，`public`、有 `public` 无参构造；改名须同步修改源文件 |
| `<CS_FILE>` | `csc.exe` 输入的 C# 源文件路径；本卡为 `InstallUtil安装器类.cs` | UTF-8 文本，C# 5 语法，仅自编源码 |
| `<INSTALLER_DLL>` | `csc /out:` 输出并交给 `InstallUtil.exe` 的托管类库路径 | 建议放隔离靶场非标准目录；位数与所用 `InstallUtil.exe` 一致 |
| `<COMMAND>` | 触发逻辑启动的本机命令；四层注入字段 `command` / `CSKF_COMMAND` / `/command=` / `CSKF_COMMAND_DEFAULT` | ≤1024 字符、无控制字符、非 URL 协议；仅本机回环或自编测试命令，默认 `cmd.exe /c echo cskf-lab-installutil-probe` |

合并顺序（D02 第 3.2 节）：`InstallUtil` 上下文参数（`/key=value`）> `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在跳过文件层；显式 `/config=` 或 `CSKF_CONFIG` 不存在/不可读按 `E_ARG`（退出 1，拒绝访问 4）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 按 `E_JSON`（退出 3）；`<LOG_LEVEL>` 非枚举或 `<COMMAND>`/`<LOG_FILE>` 越界按 `E_ARG`（退出 1）。未知 JSON 字段忽略并记一次 `WARN`，不打印字段值。

隔离靶场 `cskf.json` 示例（仅本卡字段，`command` 为本卡自有 JSON 字段；不加注释、无尾随逗号，可用 `jq -e . cskf.json >/dev/null` 校验）：

```json
{
  "command": "cmd.exe /c echo cskf-lab-installutil-probe",
  "log_file": "./cskf.jsonl",
  "log_level": "INFO",
  "selftest": false,
  "log_stderr": false
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据、主机与外部地址，测试后删除，不提交入库。
检测/噪声：读取配置不产生目标侧改动；`config.loaded` 只记合并后的日志级别、模式标记与程序集位数，不打印配置原文或 `<COMMAND>` 全文；`WARN` 只记被忽略字段个数。

`stderr` 或 `log_file` 按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `installutil_lab`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`；单条 ≤4 KiB。事件名：`config.load`、`config.loaded`、`install.begin`、`uninstall.begin`、`commit.begin`、`rollback.begin`、`hook.selftest`、`hook.launch`、`hook.child`、`fatal`。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"installutil_lab","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO selftest=0 host_bits=64 arch=MSIL"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"installutil_lab","event":"uninstall.begin","session_id":"","task_id":"","rc":0,"msg":"Uninstall called after base.Uninstall"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"installutil_lab","event":"hook.launch","session_id":"","task_id":"","rc":0,"msg":"hidden child process started by installer hook"}
{"ts":"2026-12-23T08:00:00.136Z","level":"INFO","component":"installutil_lab","event":"hook.child","session_id":"","task_id":"","rc":0,"msg":"child exited: code=0"}
```
条件：仅在已授权隔离靶场运行；日志输出到当前用户可读写的文件，用完删除、不提交入库；每行一个完整 JSON 对象，可用 `jq -c . cskf.jsonl` 校验。
检测/噪声：日志为本类库自产记录，不是系统遥测；`msg` 不含 `<COMMAND>` 全文、路径、令牌或凭据，子进程命令行以系统进程创建事件（Sysmon 1）为准。

| 退出码（D02 / 日志 `rc`） | 短码 | `InstallUtil.exe` 进程退出码与触发场景 |
| --- | --- | --- |
| 0 | `E_OK` | 0：`/selftest=true` 核对通过，或 `Install`/`Uninstall` 触发逻辑成功启动并等到子进程退出 |
| 1 | `E_ARG` | 1：显式配置文件不存在；`/log-level` 非枚举；`/selftest` 非布尔；`<COMMAND>` 为空/含控制字符/长度越界；`<LOG_FILE>` 路径越界或含 `..`；`base.Install`/`base.Uninstall` 抛出 `InstallException` |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 1：未预期异常，或等待子进程退出超时（本卡限 30 秒）；均由 `RunHook` 包装为 `InstallException` 向 InstallUtil 报错 |
| 3 | `E_JSON` / `E_VERIFY` | 1：JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（`E_JSON`）；`RunInstaller(true)` 缺失、未继承 `Installer`、程序集位数与宿主不匹配由 InstallUtil/CLR 在加载阶段直接报错（`E_VERIFY`，本类库日志可能未产生） |
| 4 | `E_PERM` | 1：配置文件或日志读取/写入被拒、`Process.Start` 返回 `ERROR_ACCESS_DENIED`（`Win32Exception` 带拒绝访问） |

构建：`%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe /nologo /target:library /r:System.Configuration.Install.dll /out:<INSTALLER_DLL> <CS_FILE>`（.NET Framework 4.8 自带 `csc.exe`；C# 5 语法，只引用 `System.dll` 与 `System.Configuration.Install.dll`；编译产物不提交）。

校验：`%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\InstallUtil.exe /logfile= /LogToConsole=false /U /selftest=true <INSTALLER_DLL>`（只读核对配置合并、JSON 解析、架构与日志写出，不启动 `<COMMAND>`；`rc=0` 且日志含 `hook.selftest` 为通过；随后用 `Get-Content <INSTALLER_DLL>.InstallLog` 核对开关生效时注意 `/logfile=` 已禁止生成该文件）。

## 代码单元

源码按职责分为 8 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `InstallUtil安装器类.cs`，可由上方 `构建：` 命令编译为 `<INSTALLER_DLL>`。

### 1. 文件头、编译期默认宏与配置/错误类型

本段声明 C# 5 兼容的编译期默认宏与头文件集合，并定义集中上限常量 `Limits`、合并结果 `LabConfig` 和携带 D02 退出码/短码的 `CardError`。所有默认值仅指向本机回环靶场，不含真实地址与凭据；命名空间从本段开始，至第 8 段闭合。

```csharp
// InstallUtil安装器类.cs 第 1/8 段：文件头、编译期默认宏与配置/错误类型
// InstallUtil 安装器类执行链 —— R-C2X-179；仅自有隔离靶场、自编程序集。
// 输入：InstallUtil 上下文参数（/key=value）、CSKF_* 环境变量、./cskf.json（D02 四层合并）。
// 输出：JSON Lines 日志（D02 第 4 节）与隐藏窗口启动的本机测试子进程；异常抛 InstallException。
// 依赖：.NET Framework 4.8 的 System.dll 与 System.Configuration.Install.dll；C# 5 语法。
// 编译期默认宏按 D02 第 2 节命名；下列值仅用于本机靶场，不含真实地址与凭据。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_COMMAND_DEFAULT
#define CSKF_COMMAND_DEFAULT "cmd.exe /c echo cskf-lab-installutil-probe"
#endif
#ifndef CSKF_LOG_FILE_DEFAULT
#define CSKF_LOG_FILE_DEFAULT "./cskf.jsonl"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
using System;
using System.Collections;
using System.Collections.Generic;
using System.ComponentModel;
using System.Configuration.Install;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Text;

namespace CskfLab.Installer
{
    // Limits：集中声明输入上限与日志组件短名，防止配置超长、路径越界或单条日志超过 4 KiB。
    internal static class Limits
    {
        internal const int MaxConfigBytes = 1048576;        // D02 配置文件上限 1 MiB
        internal const int MaxCommandChars = 1024;          // 本机测试命令最大长度
        internal const int MaxLogEntryChars = 4096;         // D02 单条 JSON Lines 上限
        internal const int MaxPathChars = 260;              // D02 文件路径长度上限
        internal const int ChildWaitMs = 30000;             // 等待子进程退出的教学上限，避免挂死
        internal const string Component = "installutil_lab"; // 日志 component 固定短名
    }

    // LabConfig：四层合并后的配置快照；各 Explicit* 标记仅用于说明来源，不进入日志原文。
    internal sealed class LabConfig
    {
        internal string ConfigPath;      // 解析出的配置文件入口路径
        internal string Command;         // 最终要启动的本机命令
        internal string LogFile;         // 本类库自产 JSON Lines 路径
        internal string LogLevel;        // 日志过滤级别
        internal bool Selftest;          // 只读自检开关，为 true 时不启动子进程
        internal bool LogToStdErr;       // 是否同时向 stderr 输出一行
        internal bool ExplicitConfig;    // 配置文件入口是否由命令行或环境变量显式指定
        internal bool UnknownJsonKeys;   // 是否遇到需忽略并 WARN 的未知字段
        internal int UnknownKeyCount;    // 未知字段个数，仅记数量不记字段名与值
    }

    // CardError：把 D02 退出码与错误短码从配置/日志层传到 Install/Uninstall 统一转成 InstallException。
    internal sealed class CardError : Exception
    {
        internal readonly int Code;         // D02 退出码分类 0–4
        internal readonly string ShortCode; // E_ARG / E_JSON / E_VERIFY / E_PERM / E_INTERNAL 等

        // 构造函数：输入退出码、短码与简短原因；原因不得含令牌、配置原文或真实地址。
        internal CardError(int code, string shortCode, string detail) : base(detail)
        {
            Code = code;
            ShortCode = shortCode;
        }
    }
```
条件：见卡头前提；使用 C# 5 语法编译，不引入 `System.Web.Extensions` 或第三方 JSON 库；编译期宏可在 `csc` 命令行用 `/D` 覆盖为本机靶场值。
检测/噪声：本段只有类型与常量声明，无独立运行时行为，随 `ConfigLoader.Load` 与 `RunHook` 触发；配置默认值不含真实地址、域名或凭据。

### 2. 扁平严格 JSON 对象读取器

本段实现不依赖额外程序集的扁平 JSON 对象解析器，只接受字符串、数字、布尔与 `null` 值；拒绝 UTF-8 BOM、重复键、非对象顶层、尾随内容与嵌套对象/数组。解析失败统一抛 `CardError(3, "E_JSON", ...)`，以对齐 D02 第 3.2 节的校验口径。

```csharp
// InstallUtil安装器类.cs 第 2/8 段：扁平严格 JSON 对象读取器
// FlatJsonReader：解析本卡配置用的扁平 JSON 对象（键→标量字符串），不依赖第三方库与额外程序集。
// 输入：UTF-8 无 BOM 的 JSON 文本；输出：大小写不敏感的键值对字典；
// 失败分支：语法错误、重复键、嵌套结构或非法转义一律抛 CardError(3, "E_JSON")。
internal sealed class FlatJsonReader
{
    private readonly string _text;
    private int _pos;

    // 构造函数：保存待解析文本并把游标置于起始位置；仅由 Parse 内部调用。
    private FlatJsonReader(string text)
    {
        _text = text;
        _pos = 0;
    }

    // Parse：入口；要求顶层为单个 JSON 对象且其后只有空白；返回解析出的扁平字典。
    internal static Dictionary<string, string> Parse(string text)
    {
        FlatJsonReader reader = new FlatJsonReader(text);
        reader.SkipWhitespace();
        reader.Expect('{'); // 顶层必须是对象，数组与标量在此拒绝
        Dictionary<string, string> map = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        reader.SkipWhitespace();
        if (reader.Peek() == '}')
        {
            reader.Pos++; // 空对象合法，直接返回空字典
            return map;
        }
        while (true)
        {
            reader.SkipWhitespace();
            string key = reader.ReadString(); // 键必须是带双引号的 JSON 字符串
            if (map.ContainsKey(key))
                throw new CardError(3, "E_JSON", "duplicate key in JSON object"); // D02 拒绝重复键
            reader.SkipWhitespace();
            reader.Expect(':');
            reader.SkipWhitespace();
            map[key] = reader.ReadScalar(); // 值只接受标量，逗号与右括号由循环处理
            reader.SkipWhitespace();
            char sep = reader.Peek();
            if (sep == ',') { reader.Pos++; continue; } // 继续读取下一对
            if (sep == '}') { reader.Pos++; break; }     // 对象结束
            throw new CardError(3, "E_JSON", "expected ',' or '}' in JSON object");
        }
        reader.SkipWhitespace();
        if (reader.Pos != _text.Length)
            throw new CardError(3, "E_JSON", "trailing content after JSON object");
        return map;
    }

    // Pos / Peek：游标属性与前瞻字符；到达末尾时返回 '\0' 哨兵，供 Expect 与分支判断。
    private int Pos { get { return _pos; } set { _pos = value; } }
    private char Peek() { return _pos < _text.Length ? _text[_pos] : '\0'; }

    // SkipWhitespace：跳过 RFC 8259 允许的四种空白，不跳过其他控制字符。
    private void SkipWhitespace()
    {
        while (_pos < _text.Length)
        {
            char c = _text[_pos];
            if (c == ' ' || c == '\t' || c == '\r' || c == '\n') _pos++;
            else break;
        }
    }

    // Expect：要求当前字符等于期望字符并前进游标，否则按 E_JSON 拒绝。
    private void Expect(char expected)
    {
        if (_pos >= _text.Length || _text[_pos] != expected)
            throw new CardError(3, "E_JSON", "unexpected JSON character");
        _pos++;
    }

    // ReadString：读取 JSON 字符串，处理标准转义与 \uXXXX；原始控制字符按 E_JSON 拒绝。
    private string ReadString()
    {
        Expect('"');
        StringBuilder sb = new StringBuilder();
        while (_pos < _text.Length)
        {
            char c = _text[_pos++];
            if (c == '"') return sb.ToString(); // 闭合引号，返回解码后的字符串
            if (c < 0x20) throw new CardError(3, "E_JSON", "unescaped control character in string");
            if (c != '\\') { sb.Append(c); continue; } // 普通字符原样追加
            if (_pos >= _text.Length) throw new CardError(3, "E_JSON", "unterminated escape");
            char e = _text[_pos++];
            if (e == '"' || e == '\\' || e == '/') sb.Append(e);
            else if (e == 'b') sb.Append('\b');
            else if (e == 'f') sb.Append('\f');
            else if (e == 'n') sb.Append('\n');
            else if (e == 'r') sb.Append('\r');
            else if (e == 't') sb.Append('\t');
            else if (e == 'u') sb.Append(ReadUnicodeEscape());
            else throw new CardError(3, "E_JSON", "invalid JSON escape");
        }
        throw new CardError(3, "E_JSON", "unterminated JSON string");
    }

    // ReadUnicodeEscape：读取 \u 后的 4 位十六进制并转为 UTF-16 码元；非法十六进制按 E_JSON 拒绝。
    private char ReadUnicodeEscape()
    {
        if (_pos + 4 > _text.Length) throw new CardError(3, "E_JSON", "truncated unicode escape");
        string hex = _text.Substring(_pos, 4);
        int code;
        if (!int.TryParse(hex, NumberStyles.HexNumber, CultureInfo.InvariantCulture, out code))
            throw new CardError(3, "E_JSON", "invalid unicode escape");
        _pos += 4;
        return (char)code;
    }

    // ReadScalar：读取字符串/布尔/null/数字标量；对象与数组不在扁平配置支持范围内。
    private string ReadScalar()
    {
        char c = Peek();
        if (c == '"') return ReadString();
        if (c == '{' || c == '[') throw new CardError(3, "E_JSON", "nested JSON value not supported");
        if (StartsWith("true")) { _pos += 4; return "true"; }
        if (StartsWith("false")) { _pos += 5; return "false"; }
        if (StartsWith("null")) { _pos += 4; return ""; } // null 视为未设置，等价于空串
        int start = _pos;
        while (_pos < _text.Length && "0123456789+-.eE".IndexOf(_text[_pos]) >= 0) _pos++;
        if (_pos == start) throw new CardError(3, "E_JSON", "invalid JSON value");
        string number = _text.Substring(start, _pos - start);
        double parsed;
        if (!double.TryParse(number, NumberStyles.Float, CultureInfo.InvariantCulture, out parsed))
            throw new CardError(3, "E_JSON", "invalid JSON number"); // 数字仅做语法校验
        return number;
    }

    // StartsWith：从当前游标比较字面量，用于 true/false/null 三种无引号标量。
    private bool StartsWith(string literal)
    {
        return _pos + literal.Length <= _text.Length &&
               string.CompareOrdinal(_text, _pos, literal, 0, literal.Length) == 0;
    }
}
```
条件：见卡头前提；仅解析顶层扁平 JSON 对象，配置文件≤1 MiB、UTF-8 无 BOM；不解析嵌套数组/对象，本卡也不需要。
检测/噪声：本段为纯内存解析，无独立文件与进程行为；`E_JSON` 失败只写 `fatal` 日志与短码，不把配置文件内容回显到日志或控制台。

### 3. JSON Lines 日志写入器

本段按 D02 第 4 节实现 `LabLogger`：输出 UTF-8 无 BOM、每行一个完整 JSON 对象、行尾 `\n`；固定字段必出、可选 `err` 仅在非空时追加；按 `<LOG_LEVEL>` 过滤，单条截断到 4 KiB 以内。写文件被拒按 `E_PERM` 抛出，避免日志失败掩盖真实触发结果。

```csharp
// InstallUtil安装器类.cs 第 3/8 段：JSON Lines 日志写入器
// LabLogger：按 D02 第 4 节把本类库事件写成 JSON Lines；固定字段 ts/level/component/event/session_id/task_id/rc/msg，
// 可选 err；输入：日志路径、级别阈值、是否回显 stderr；输出：追加写入日志文件；失败抛 CardError(4,"E_PERM")。
internal sealed class LabLogger
{
    private readonly string _path;
    private readonly int _minLevel;
    private readonly bool _toStdErr;

    // 构造函数：输入日志路径与级别字符串，换算级别阈值；级别非法由 ConfigLoader 提前拒绝。
    internal LabLogger(string path, string level, bool toStdErr)
    {
        _path = path;
        _minLevel = LevelToInt(level);
        _toStdErr = toStdErr;
    }

    // LevelToInt：把 D02 四级日志名换算为可比较整数；未知级别按 E_ARG 拒绝。
    private static int LevelToInt(string level)
    {
        if (level == "DEBUG") return 0;
        if (level == "INFO") return 1;
        if (level == "WARN") return 2;
        if (level == "ERROR") return 3;
        throw new CardError(1, "E_ARG", "invalid log_level enum");
    }

    // Write：写一条日志；先按级别过滤，再截断 msg/err 保证整行 ≤4 KiB，最后追加写文件。
    internal void Write(string level, string eventName, int rc, string msg, string err)
    {
        if (LevelToInt(level) < _minLevel) return; // 低于阈值的事件不写
        string safeMsg = Clip(msg ?? "", 256);     // D02 限定 msg ≤256 字符
        string safeErr = Clip(err ?? "", 256);     // 错误原因同样限长，防止超长路径进入日志
        StringBuilder sb = new StringBuilder(512); // 预分配减少拼接开销
        sb.Append("{\"ts\":\"").Append(UtcNowIso()).Append('"');
        sb.Append(",\"level\":\"").Append(Escape(level)).Append('"');
        sb.Append(",\"component\":\"").Append(Limits.Component).Append('"');
        sb.Append(",\"event\":\"").Append(Escape(eventName)).Append('"');
        sb.Append(",\"session_id\":\"\",\"task_id\":\"\""); // 本卡无会话/任务上下文，固定空串
        sb.Append(",\"rc\":").Append(rc.ToString(CultureInfo.InvariantCulture));
        sb.Append(",\"msg\":\"").Append(Escape(safeMsg)).Append('"');
        if (safeErr.Length > 0)
            sb.Append(",\"err\":\"").Append(Escape(safeErr)).Append('"'); // 可选字段为空时省略，不写 null
        sb.Append('}');
        string line = sb.ToString();
        if (line.Length > Limits.MaxLogEntryChars)
            line = line.Substring(0, Limits.MaxLogEntryChars) + "\"}"; // 极端情况下保持单行合法
        try
        {
            File.AppendAllText(_path, line + "\n", new UTF8Encoding(false)); // UTF-8 无 BOM 追加写
        }
        catch (UnauthorizedAccessException)
        {
            throw new CardError(4, "E_PERM", "log file write denied");
        }
        catch (IOException)
        {
            throw new CardError(4, "E_PERM", "log file write failed");
        }
        if (_toStdErr) Console.Error.WriteLine(line); // 显式开启时才回显，默认不污染 InstallUtil 控制台
    }

    // UtcNowIso：返回 RFC 3339 UTC 毫秒时间戳（形如 2026-12-23T08:00:00.123Z），不带本地时区。
    internal static string UtcNowIso()
    {
        return DateTime.UtcNow.ToString("yyyy-MM-ddTHH:mm:ss.fffZ", CultureInfo.InvariantCulture);
    }

    // Clip：按字符数截断字符串，避免异常详情把日志撑破上限。
    private static string Clip(string text, int max)
    {
        return text.Length <= max ? text : text.Substring(0, max);
    }

    // Escape：转义 JSON 字符串中的引号、反斜杠与控制字符，保证每行是合法 JSON 对象。
    private static string Escape(string text)
    {
        StringBuilder sb = new StringBuilder(text.Length);
        for (int i = 0; i < text.Length; i++)
        {
            char c = text[i];
            if (c == '"') sb.Append("\\\"");
            else if (c == '\\') sb.Append("\\\\");
            else if (c < 0x20) sb.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
            else sb.Append(c);
        }
        return sb.ToString();
    }
}
```
条件：见卡头前提；`<LOG_FILE>` 父目录须已存在且当前用户可写；`/log-stderr=true` 才向 stderr 回显。
检测/噪声：日志写入产生 Sysmon 11（`<LOG_FILE>` 追加）或文件审计事件；日志内容本身不是系统遥测，不含 `<COMMAND>` 全文、配置原文、令牌与凭据。

### 4. 四层配置合并与校验

本段实现 D02 第 3.2 节的合并流程：从 `InstallUtil` 的 `Context.Parameters` 读取 `/key=value`，依次覆盖 `CSKF_*` 环境变量、JSON 文件字段与编译期默认宏；随后校验日志级别、命令长度/控制字符、路径上限与 `..` 越界、`/selftest` 布尔值，并对未知 JSON 字段记一次 `WARN`。

```csharp
// InstallUtil安装器类.cs 第 4/8 段：四层配置合并与校验
// ConfigLoader.Load：输入 InstallUtil 上下文参数 Hashtable（可为 null），输出合并并校验后的 LabConfig。
// 优先级：/key=value（Context.Parameters）> CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；
// 失败分支：显式配置缺失/参数非法抛 E_ARG(1)，JSON 非法抛 E_JSON(3)，读取被拒抛 E_PERM(4)。
internal static class ConfigLoader
{
    // 本卡允许的 JSON 字段名；未知字段忽略并在日志中只记数量，不打印字段值。
    private static readonly string[] KnownJsonKeys = new string[]
    {
        "config", "log_file", "log_level", "command", "selftest", "log_stderr"
    };

    // Load：按四层优先级合并配置，读取 JSON 与环境变量，完成格式与取值校验。
    internal static LabConfig Load(IDictionary parameters)
    {
        LabConfig cfg = new LabConfig();
        string cliConfig = Param(parameters, "config");
        string envConfig = Env("CSKF_CONFIG");
        cfg.ConfigPath = Pick(cliConfig, envConfig, null, CSKF_CONFIG_DEFAULT); // 入口层：CLI > 环境 > 默认
        cfg.ExplicitConfig = cliConfig != null || envConfig != null;            // 显式指定时缺文件即失败
        Dictionary<string, string> json = ReadJsonFile(cfg.ConfigPath, cfg.ExplicitConfig);
        cfg.Command = Pick(Param(parameters, "command"), Env("CSKF_COMMAND"), JsonValue(json, "command"), CSKF_COMMAND_DEFAULT);
        cfg.LogFile = Pick(Param(parameters, "log-file"), Env("CSKF_LOG_FILE"), JsonValue(json, "log_file"), CSKF_LOG_FILE_DEFAULT);
        cfg.LogLevel = Pick(Param(parameters, "log-level"), Env("CSKF_LOG_LEVEL"), JsonValue(json, "log_level"), CSKF_LOG_LEVEL_DEFAULT);
        string selftest = Pick(Param(parameters, "selftest"), Env("CSKF_SELFTEST"), JsonValue(json, "selftest"), "false");
        string logStdErr = Pick(Param(parameters, "log-stderr"), Env("CSKF_LOG_STDERR"), JsonValue(json, "log_stderr"), "false");
        if (cfg.LogLevel != "DEBUG" && cfg.LogLevel != "INFO" && cfg.LogLevel != "WARN" && cfg.LogLevel != "ERROR")
            throw new CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
        cfg.Selftest = ParseBool(selftest, "selftest");       // 非法布尔按 E_ARG 拒绝
        cfg.LogToStdErr = ParseBool(logStdErr, "log_stderr"); // 非法布尔按 E_ARG 拒绝
        ValidateCommand(cfg.Command);                        // 拒绝空值、控制字符与超长命令
        ValidatePath(cfg.LogFile, "log_file");               // 拒绝空值、超长与 .. 路径穿越
        cfg.UnknownJsonKeys = CountUnknownKeys(json, out cfg.UnknownKeyCount);
        return cfg;
    }

    // Param：从 InstallUtil 传入的上下文参数中取 /key=value；空值视为未设置。
    private static string Param(IDictionary parameters, string key)
    {
        if (parameters == null) return null;
        object value = parameters[key]; // InstallContext.Parameters 默认大小写不敏感
        if (value == null) return null;
        string text = Convert.ToString(value, CultureInfo.InvariantCulture);
        return string.IsNullOrEmpty(text) ? null : text;
    }

    // Env：读取当前进程环境变量；空串按未设置处理，不覆盖下层配置。
    private static string Env(string name)
    {
        string text = Environment.GetEnvironmentVariable(name);
        return string.IsNullOrEmpty(text) ? null : text;
    }

    // JsonValue：从扁平 JSON 字典取字段；空串视为未设置，让下一层默认宏生效。
    private static string JsonValue(Dictionary<string, string> json, string key)
    {
        string text;
        return json.TryGetValue(key, out text) && text.Length > 0 ? text : null;
    }

    // Pick：四层优先级合并；前三层任一非 null 即命中，否则使用编译期默认宏。
    private static string Pick(string cli, string env, string json, string macroDefault)
    {
        if (cli != null) return cli;
        if (env != null) return env;
        if (json != null) return json;
        return macroDefault;
    }

    // ReadJsonFile：读取并解析配置文件；显式缺失按 E_ARG，权限问题按 E_PERM，语法问题按 E_JSON。
    private static Dictionary<string, string> ReadJsonFile(string path, bool explicitPath)
    {
        byte[] raw;
        try
        {
            raw = File.ReadAllBytes(path);
        }
        catch (FileNotFoundException)
        {
            if (explicitPath) throw new CardError(1, "E_ARG", "explicit config file not found");
            return new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        }
        catch (DirectoryNotFoundException)
        {
            if (explicitPath) throw new CardError(1, "E_ARG", "explicit config directory not found");
            return new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        }
        catch (UnauthorizedAccessException)
        {
            throw new CardError(4, "E_PERM", "config file read denied");
        }
        catch (IOException)
        {
            throw new CardError(4, "E_PERM", "config file read failed");
        }
        if (raw.Length > Limits.MaxConfigBytes) throw new CardError(3, "E_JSON", "config exceeds 1 MiB");
        if (raw.Length >= 3 && raw[0] == 0xEF && raw[1] == 0xBB && raw[2] == 0xBF)
            throw new CardError(3, "E_JSON", "UTF-8 BOM not allowed"); // D02 明确拒绝 BOM
        string text;
        try
        {
            text = new UTF8Encoding(false, true).GetString(raw); // 抛异常即非合法 UTF-8
        }
        catch (DecoderFallbackException)
        {
            throw new CardError(3, "E_JSON", "config is not valid UTF-8");
        }
        return FlatJsonReader.Parse(text);
    }

    // ParseBool：解析 true/false（大小写不敏感）；其他取值按 E_ARG 拒绝。
    private static bool ParseBool(string value, string field)
    {
        if (string.Equals(value, "true", StringComparison.OrdinalIgnoreCase)) return true;
        if (string.Equals(value, "false", StringComparison.OrdinalIgnoreCase)) return false;
        throw new CardError(1, "E_ARG", field + " must be true or false");
    }

    // ValidateCommand：限制命令长度并禁止 NUL/CR/LF，防止配置文件换行拼接出附加命令。
    private static void ValidateCommand(string command)
    {
        if (string.IsNullOrEmpty(command) || command.Length > Limits.MaxCommandChars)
            throw new CardError(1, "E_ARG", "command missing or too long");
        if (command.IndexOf('\0') >= 0 || command.IndexOf('\r') >= 0 || command.IndexOf('\n') >= 0)
            throw new CardError(1, "E_ARG", "command contains control characters");
    }

    // ValidatePath：限制路径长度并禁止 .. 段，避免日志写到工作目录之外。
    private static void ValidatePath(string path, string field)
    {
        if (string.IsNullOrEmpty(path) || path.Length > Limits.MaxPathChars)
            throw new CardError(1, "E_ARG", field + " missing or too long");
        if (path.IndexOf("..", StringComparison.Ordinal) >= 0)
            throw new CardError(1, "E_ARG", field + " must not contain '..'");
    }

    // CountUnknownKeys：统计未登记的 JSON 字段个数；只返回布尔与数量，不返回字段名或值。
    private static bool CountUnknownKeys(Dictionary<string, string> json, out int count)
    {
        count = 0;
        foreach (KeyValuePair<string, string> pair in json)
        {
            bool known = false;
            for (int i = 0; i < KnownJsonKeys.Length; i++)
                if (string.Equals(pair.Key, KnownJsonKeys[i], StringComparison.OrdinalIgnoreCase)) { known = true; break; }
            if (!known) count++;
        }
        return count > 0;
    }
}
```
条件：见卡头前提；仅接受 `/key=value` 形式的 InstallUtil 自定义开关；JSON 与环境变量按 D02 第 3 节校验，不支持嵌套结构。
检测/噪声：读配置产生文件读取审计；`config.loaded` 与未知字段 `WARN` 只写级别、模式、位数与忽略个数，不打印 `<COMMAND>` 全文、配置原文或字段值。

### 5. 安装器类声明与 Install/Uninstall 入口

本段给出 `InstallUtil.exe` 反射发现所需类形态：`[RunInstaller(true)]`、`public`、继承 `Installer`、公开无参构造。`Install` 与 `Uninstall` 分别对应 `/i` 与 `/U`，都在 `base` 调用后进入统一入口 `RunHook`；`Commit` 与 `Rollback` 只记日志以避免重复拉起子进程。`Prepare` 完成四层配置合并、日志器初始化，并记录只读发现核对摘要。

```csharp
// InstallUtil安装器类.cs 第 5/8 段：安装器类声明与 Install/Uninstall 入口
// RunInstaller(true) 是 InstallUtil 发现本类的必要条件；类须 public、继承 Installer 且有 public 无参构造。
// 输入：InstallUtil 传入的 IDictionary savedState 与 Context.Parameters；输出：调用 RunHook 触发本机测试命令。
// 失败分支：基类抛出 InstallException 时触发逻辑不执行；R-C2X-179 对应 <CLASS_NAME> 在本源中为 CskfLabInstaller。
[RunInstaller(true)]
public class CskfLabInstaller : Installer
{
    private LabConfig _cfg;   // 四层合并后的配置快照
    private LabLogger _log;   // JSON Lines 日志器；在 Prepare 中初始化

    // 构造函数：InstallUtil 通过反射调用公开无参构造；不在此执行任何触发逻辑。
    public CskfLabInstaller()
    {
    }

    // Install：/i 或不传动作开关时由 InstallUtil 调用；先基类子安装器链，再进入统一触发入口。
    public override void Install(IDictionary savedState)
    {
        base.Install(savedState);
        RunHook("install", savedState);
    }

    // Uninstall：/U 时由 InstallUtil 调用；按清单行在 base.Uninstall(savedState) 之后进入触发入口。
    public override void Uninstall(IDictionary savedState)
    {
        base.Uninstall(savedState);
        RunHook("uninstall", savedState);
    }

    // Commit：/i 的 Install 成功后调用；只记日志，避免 Install→Commit 链重复启动 <COMMAND>。
    public override void Commit(IDictionary savedState)
    {
        base.Commit(savedState);
        if (_log != null)
            _log.Write("INFO", "commit.begin", 0, "Commit called; no duplicate hook launch", "");
    }

    // Rollback：Install 失败时由 InstallUtil 调用；只记日志，避免失败分支放大副作用。
    public override void Rollback(IDictionary savedState)
    {
        base.Rollback(savedState);
        if (_log != null)
            _log.Write("WARN", "rollback.begin", 0, "Rollback called; no hook launch", "");
    }

    // Prepare：合并四层配置、初始化日志器并记录发现条件核对结果；失败抛 CardError 由 RunHook 归类。
    private void Prepare()
    {
        IDictionary parameters = Context != null ? Context.Parameters : null; // InstallContext 在调用前由宿主设置
        _cfg = ConfigLoader.Load(parameters);
        _log = new LabLogger(_cfg.LogFile, _cfg.LogLevel, _cfg.LogToStdErr);
        _log.Write("INFO", "config.load", 0, "loading installer configuration", "");
        if (_cfg.UnknownJsonKeys)
            _log.Write("WARN", "config.loaded", 0,
                "unknown json fields ignored: " + _cfg.UnknownKeyCount.ToString(CultureInfo.InvariantCulture), "");
        string discovery = InstallerContractCheck.Describe(Assembly.GetExecutingAssembly()); // 只读反射核对
        string message = "config loaded: log_level=" + _cfg.LogLevel +
                         " selftest=" + (_cfg.Selftest ? "1" : "0") +
                         " host_bits=" + (IntPtr.Size * 8).ToString(CultureInfo.InvariantCulture) +
                         " " + discovery;
        _log.Write("INFO", "config.loaded", 0, message, "");
    }
```
条件：见卡头前提；`Context` 由 `InstallUtil` 在调用 `Install`/`Uninstall` 前设置，直接以独立宿主反射调用时需自行提供 `InstallContext`。
检测/噪声：`Install`/`Uninstall` 产生 `install.begin`/`uninstall.begin` 事件；`Commit`/`Rollback` 仅产生各自日志事件，不产生子进程，随主触发链一并出现。

### 6. 统一触发入口与异常归类

本段把 `Install`/`Uninstall` 的公共流程收敛到 `RunHook`：初始化配置与日志、核对位数、`/selftest=true` 早退、启动子进程；任何 `CardError`、`Win32Exception` 或未预期异常都写一条 `fatal` 并抛 `InstallException`，使 `InstallUtil.exe` 以退出码 1 报告失败，同时保留 `rc` 0–4 与 `E_*` 短码对应关系。

```csharp
// InstallUtil安装器类.cs 第 6/8 段：统一触发入口与异常归类
// RunHook：Install/Uninstall 共用入口；输入 phase 与 savedState，输出为隐藏子进程或自检日志。
// 失败分支：CardError 按自带退出码/短码写成 fatal；Win32Exception 按本机错误码区分 E_PERM/E_INTERNAL；
//           其他异常归 E_INTERNAL(2)；所有失败均抛 InstallException 由 InstallUtil 返回 1。
    private void RunHook(string phase, IDictionary savedState)
    {
        try
        {
            Prepare();
            string stateTag = savedState == null ? "null" : "present"; // 仅记状态，不序列化 savedState 内容
            _log.Write("INFO", phase + ".begin", 0,
                phase + " called after base." + phase + "; savedState=" + stateTag, "");
            CheckArchitecture(); // 位数核对只记日志，不自动切换 32/64 位宿主
            if (_cfg.Selftest)
            {
                _log.Write("INFO", "hook.selftest", 0,
                    "selftest ok: config and discovery checked; hook not launched", "");
                return; // 只读校验早退，不产生子进程
            }
            Launch(phase);
        }
        catch (CardError error)
        {
            Fail(error.Code, error.ShortCode, error.Message); // 配置、JSON、路径与校验错误统一归类
        }
        catch (Win32Exception error)
        {
            // ERROR_ACCESS_DENIED(5) 表示启动被拒，归 E_PERM(4)；其他 Win32 启动失败归 E_INTERNAL(2)
            int code = error.NativeErrorCode == 5 ? 4 : 2;
            Fail(code, code == 4 ? "E_PERM" : "E_INTERNAL",
                "process start failed: win32=" + error.NativeErrorCode.ToString(CultureInfo.InvariantCulture));
        }
        catch (Exception error)
        {
            // 未预期异常只记类型名，避免异常消息携带本机路径或配置片段进入日志
            Fail(2, "E_INTERNAL", "unexpected exception: " + error.GetType().Name);
        }
    }

    // Fail：写一条 ERROR 级 fatal 日志并抛 InstallException，让 InstallUtil 输出错误且进程退出码为 1。
    // 输入：D02 退出码、短码与简短原因；输出：无返回值（总是抛出）；detail 不含令牌与真实地址。
    private void Fail(int code, string shortCode, string detail)
    {
        if (_log != null)
            _log.Write("ERROR", "fatal", code, "installer hook aborted", shortCode + ": " + detail);
        throw new InstallException("Installer hook failed [" + shortCode + "]: " + detail);
    }
```
条件：见卡头前提；`/selftest=true` 在 `Prepare` 成功后立即早退；`InstallUtil` 自身捕获 `InstallException` 并返回 1，D02 的 `rc` 0–4 写入本类库 JSONL 日志。
检测/噪声：`fatal` 事件与 `InstallUtil` 控制台/`.InstallLog` 错误行同时出现；`msg` 和 `err` 不含 `<COMMAND>` 全文、配置原文、令牌或真实地址。

### 7. 架构核对、隐藏窗口启动与子进程等待

本段实现三件与清单行直接对应的操作：核对程序集与宿主位数（解释 x86 程序集在 64 位 `InstallUtil.exe` 下的加载失败）、把配置命令拆成 `FileName`/`Arguments` 并显式设置 `UseShellExecute = true` 与 `WindowStyle = Hidden`、启动后等待子进程退出并记录结果码。

```csharp
// InstallUtil安装器类.cs 第 7/8 段：架构核对、隐藏窗口启动与子进程等待
// CheckArchitecture：只记录宿主位数与程序集 ProcessorArchitecture；x86 程序集在 64 位宿主下通常在加载阶段即失败。
// BuildProcessStartInfo：把已校验的命令拆为 FileName/Arguments，拒绝 URL 协议与未闭合引号，设置隐藏窗口。
// Launch：用 Process.Start(psi) 启动本机测试子进程并等待退出；失败按 E_ARG/E_PERM/E_INTERNAL/E_TIMEOUT 抛出。
    private void CheckArchitecture()
    {
        int hostBits = IntPtr.Size * 8; // 宿主 InstallUtil.exe 的指针宽度
        ProcessorArchitecture asmArch = Assembly.GetExecutingAssembly().GetName().ProcessorArchitecture;
        if (asmArch == ProcessorArchitecture.X86 && hostBits == 64)
            _log.Write("WARN", "hook.arch", 3, "x86 assembly under 64-bit InstallUtil fails at load",
                "E_VERIFY: bad image format"); // 正常情况下 CLR 先于本方法拒绝加载
        else
            _log.Write("DEBUG", "hook.arch", 0,
                "architecture check passed: host_bits=" + hostBits.ToString(CultureInfo.InvariantCulture) +
                " asm_arch=" + asmArch, "");
    }

    // BuildProcessStartInfo：输入已去控制字符的命令，输出隐藏窗口启动参数；URL 协议与空可执行文件按 E_ARG 拒绝。
    private static ProcessStartInfo BuildProcessStartInfo(string command)
    {
        string trimmed = command.TrimStart(); // 去掉前导空白，避免空命令误判
        string exe;
        string args = "";
        if (trimmed.StartsWith("\"", StringComparison.Ordinal))
        {
            int close = trimmed.IndexOf('"', 1); // 带引号的可执行文件路径
            if (close < 0) throw new CardError(1, "E_ARG", "unterminated quote in command");
            exe = trimmed.Substring(1, close - 1);
            args = trimmed.Substring(close + 1).TrimStart();
        }
        else
        {
            int split = trimmed.IndexOf(' '); // 首个空格之前为可执行文件，其后整体作为参数
            if (split < 0) exe = trimmed;
            else { exe = trimmed.Substring(0, split); args = trimmed.Substring(split + 1).TrimStart(); }
        }
        if (exe.Length == 0) throw new CardError(1, "E_ARG", "empty executable in command");
        if (Uri.IsWellFormedUriString(exe, UriKind.Absolute) ||
            exe.StartsWith("http:", StringComparison.OrdinalIgnoreCase) ||
            exe.StartsWith("https:", StringComparison.OrdinalIgnoreCase))
            throw new CardError(1, "E_ARG", "URL command is outside lab boundary"); // 仅允许本机命令
        ProcessStartInfo psi = new ProcessStartInfo();
        psi.FileName = exe;
        psi.Arguments = args;
        psi.UseShellExecute = true;                  // .NET Framework 下 WindowStyle=Hidden 需此开关生效
        psi.WindowStyle = ProcessWindowStyle.Hidden; // 隐藏 cmd.exe 控制台窗口，对应清单行写法
        psi.CreateNoWindow = false;                  // UseShellExecute=true 时该字段被忽略，保持默认
        return psi;
    }

    // Launch：启动子进程、等待退出并写 hook.launch/hook.child；输入 phase 仅用于日志，不进入命令行。
    private void Launch(string phase)
    {
        ProcessStartInfo psi = BuildProcessStartInfo(_cfg.Command);
        _log.Write("INFO", "hook.launch", 0, "hidden child process started by installer hook", "");
        using (Process child = Process.Start(psi))
        {
            if (child == null)
            {
                _log.Write("ERROR", "fatal", 2, "Process.Start returned null", "E_INTERNAL: no process handle");
                throw new InstallException("Installer hook failed [E_INTERNAL]: Process.Start returned null");
            }
            if (!child.WaitForExit(Limits.ChildWaitMs))
            {
                _log.Write("ERROR", "fatal", 2, "child wait timed out",
                    "E_TIMEOUT: child exceeded " + Limits.ChildWaitMs.ToString(CultureInfo.InvariantCulture) + " ms");
                throw new InstallException("Installer hook failed [E_TIMEOUT]: child wait timed out");
            }
            int exitCode = child.ExitCode; // 子进程退出码只用于教学记录，不改变 InstallUtil 退出码
            _log.Write("INFO", "hook.child", 0,
                "child exited: code=" + exitCode.ToString(CultureInfo.InvariantCulture), "");
        }
    }
```
条件：见卡头前提；`<COMMAND>` 须为本机命令且不含 URL 协议、控制字符与未闭合引号；等待上限 30 秒，超时抛 `InstallException` 并由 `InstallUtil` 返回 1。
检测/噪声：`hook.launch` 与子进程创建时间接近；Sysmon 1 记录 `InstallUtil.exe` 为 `ParentImage`、`cmd.exe`（或 `<COMMAND>` 对应程序）为 `Image`，`WindowStyle=Hidden` 不产生窗口但不会关闭进程创建审计。

### 8. 只读发现条件核对与命名空间收尾

本段提供 `InstallerContractCheck.Describe`，用只读反射统计当前程序集中同时满足「公开、标记 `[RunInstaller(true)]`、继承 `Installer`、有公开无参构造」的类型数，并由 `Prepare` 写入 `config.loaded` 的 `discovery=` 片段。它不实例化安装器、不执行触发逻辑，用于教学解释 `No public installers with the RunInstallerAttribute.Yes attribute could be found` 的成因；随后闭合安装器类与命名空间。

```csharp
// InstallUtil安装器类.cs 第 8/8 段：只读发现条件核对与命名空间收尾
// InstallerContractCheck.Describe：只读反射核对当前程序集是否满足 InstallUtil 发现条件。
// 输入：已加载的 Assembly；输出：单行摘要（候选数、有效数、宿主位数）；不实例化类型、不执行安装器。
    } // class CskfLabInstaller

    // InstallerContractCheck：教学用只读核对辅助类；与 InstallUtil 反射发现的必要条件逐项对应。
    internal static class InstallerContractCheck
    {
        // Describe：枚举程序集内公开类型，统计 RunInstaller(true) 候选与同时继承 Installer 且有公开无参构造的有效类。
        internal static string Describe(Assembly assembly)
        {
            int candidateCount = 0;
            int validCount = 0;
            Type[] types = assembly.GetTypes(); // 只枚举当前执行程序集的类型，不加载外部 DLL
            for (int i = 0; i < types.Length; i++)
            {
                Type t = types[i];
                if (!t.IsPublic || t.IsAbstract) continue; // 非公开或抽象类不能被 InstallUtil 实例化
                RunInstallerAttribute attr =
                    (RunInstallerAttribute)Attribute.GetCustomAttribute(t, typeof(RunInstallerAttribute), false);
                if (attr == null || !attr.RunInstaller) continue; // 未标记 RunInstaller(true) 直接跳过
                candidateCount++;
                bool inherits = typeof(Installer).IsAssignableFrom(t); // 必须继承 System.Configuration.Install.Installer
                ConstructorInfo ctor = t.GetConstructor(Type.EmptyTypes);
                if (inherits && ctor != null && ctor.IsPublic) validCount++; // 公开无参构造是最后一项条件
            }
            return "discovery=" + candidateCount.ToString(CultureInfo.InvariantCulture) +
                   "/" + validCount.ToString(CultureInfo.InvariantCulture) + "_valid";
        }
    }
} // namespace CskfLab.Installer
```
条件：见卡头前提；本段只做反射元数据读取；`discovery=0/0_valid` 预示 InstallUtil 将报找不到安装器（此时 `config.loaded` 可能来不及写出，需结合 InstallUtil 报错判断）。
检测/噪声：无独立行为，随 `Prepare` 记入 `config.loaded`；反射读取不创建进程、不加载新程序集、不写文件。

## 预期行为与失败分支

标准链路（隔离靶场，命令模板中尖括号为占位符，不写真实路径）：先编译类库 `csc /nologo /target:library /r:System.Configuration.Install.dll /out:<INSTALLER_DLL> <CS_FILE>`，再以 `%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\InstallUtil.exe /logfile= /LogToConsole=false /U <INSTALLER_DLL>` 触发 `/U`，或以 `/i` 触发 `Install`。安装器被反射实例化后经 `Install`/`Uninstall` 进入 `RunHook`，四层合并出 `<COMMAND>`，通过 `Process.Start` 以 `WindowStyle = Hidden` 启动本机测试子进程并等待其退出；`/selftest=true` 只核对配置、JSON、位数与发现条件，不启动子进程。

| 情况 | 预期行为或失败结果 | `InstallUtil` 退出码 | 日志 `rc` / 短码 |
| --- | --- | --- | --- |
| `/selftest=true`（`/U` 或 `/i`） | 合并配置、解析 JSON、核对架构与发现条件，写 `hook.selftest` 后返回，不启动 `<COMMAND>` | 0 | 0 / `E_OK` |
| 正常 `/U`（或 `/i`） | `base.Uninstall(savedState)` 后启动 `<COMMAND>` 隐藏窗口子进程，写 `hook.launch`、`hook.child`，`InstallUtil` 正常返回 | 0 | 0 / `E_OK` |
| 类未标记 `[RunInstaller(true)]`、标记 `false`、未继承 `Installer` 或非 `public`/无公开无参构造 | InstallUtil 报 `No public installers with the RunInstallerAttribute.Yes attribute could be found`，触发逻辑不执行 | 1 | 本类库日志可能未产生；按 3 / `E_VERIFY` 归类 |
| x86 程序集交给 64 位 `InstallUtil.exe` | CLR 加载阶段抛 `BadImageFormatException`（`An attempt was made to load a program with an incorrect format`），类代码不执行；需改用 `%SystemRoot%\Microsoft.NET\Framework\v4.0.30319\InstallUtil.exe` 或重编译为 AnyCPU/x64 | 1 | 本类库日志可能未产生；按 3 / `E_VERIFY` 归类 |
| `csc` 缺 `/r:System.Configuration.Install.dll` | 编译报 `CS0234`/`CS0246`（找不到 `System.Configuration.Install` 或 `Installer`），无 `<INSTALLER_DLL>` 产出 | —（编译期） | 无运行日志 |
| 显式 `/config=` 或 `CSKF_CONFIG` 指向不存在的文件 | `ConfigLoader.ReadJsonFile` 抛 `E_ARG`，`RunHook` 写 `fatal` 并抛 `InstallException` | 1 | 1 / `E_ARG` |
| JSON 语法错误、UTF-8 BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB | `FlatJsonReader`/`ReadJsonFile` 抛 `E_JSON`，`fatal` 只记短码与原因 | 1 | 3 / `E_JSON` |
| `/log-level` 非枚举、`/selftest` 非布尔、`<COMMAND>` 空/超长/含 CR/LF/NUL、`<LOG_FILE>` 超长或含 `..`、命令含 `http:`/`https:` 或未闭合引号 | 参数与边界校验失败，写 `fatal`，不启动子进程 | 1 | 1 / `E_ARG` |
| 日志文件或配置文件读写被拒、`Process.Start` 返回 `ERROR_ACCESS_DENIED(5)` | 写 `fatal` 并抛 `InstallException`；InstallUtil 不要求提权，但受目录 ACL 与策略约束 | 1 | 4 / `E_PERM` |
| 子进程超过 30 秒未退出，或启动返回非拒绝类 Win32 错误 / 未预期异常 | 写 `fatal` 并抛 `InstallException`；不主动杀死已启动子进程，按「清理与回滚」手工核对 | 1 | 2 / `E_TIMEOUT` 或 `E_INTERNAL` |
| `/logfile=` 省略且 DLL 所在目录不可写 | `InstallUtil` 自身写 `<INSTALLER_DLL>.InstallLog` 失败，可能在不执行 `Install`/`Uninstall` 的情况下报错；传 `/logfile=` 可消除该副作用 | 1 | 视执行阶段而定 |

需要特别区分两种“失败”：一是 InstallUtil/CLR 在加载与发现阶段就拒绝（无本类库 JSONL、无子进程、Sysmon 1 可见 `InstallUtil.exe` 但无 `<COMMAND>` 子进程）；二是进入触发逻辑后由配置、权限或子进程超时导致的失败（有 `fatal` 日志、无子进程或子进程已启动但退出码非 0，InstallUtil 同样返回 1）。

## 对应检测观测

以下观测点按 D02 与清单行、.NET Framework 4.8 的 InstallUtil 行为及 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡仅做文档核对，**未在实机采集事件**，事件字段以目标 Windows/Sysmon 版本 manifest 为准，规则名与阈值**写卡时回填**。

- **Sysmon 1 进程创建（主判据）**：`Image` 为 `%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\InstallUtil.exe` 或 32 位 `Framework\` 路径；`CommandLine` 同时含 `/U`（或 `/i`）、`/logfile=`、`/LogToConsole=false` 与指向非标准目录（用户目录、`%TEMP%`、自建靶场目录）的 `<INSTALLER_DLL>`；`ParentImage` 常为 `cmd.exe`/`powershell.exe` 或调用脚本宿主。关键关联是同一 `ProcessGuid` 的**子进程**：`<COMMAND>` 对应程序（如 `cmd.exe`）的 `ParentImage` 为 `InstallUtil.exe`、`ParentCommandLine` 含 `/U` 与 `<INSTALLER_DLL>`，可用 `ParentProcessGuid` 与宿主进程精确串接。Windows 安全日志 4688 在开启「在进程创建事件中包括命令行」后提供同类命令行与父进程信息。规则方向：系统 LOLBIN 启动非标准目录托管 DLL + 立即派生子进程；对应规则名与阈值**写卡时回填**。
- **Sysmon 11 文件创建与 `.InstallLog`**：清单行命令传 `/logfile=`（空值）会**抑制**默认 `<INSTALLER_DLL>.InstallLog` 生成；若省略该开关，InstallUtil 在 DLL 同目录写 `<INSTALLER_DLL>.InstallLog`（文本安装日志，含条目与错误堆栈），Sysmon 11 可见 `TargetFilename` 以 `.InstallLog` 结尾，且创建者为 `InstallUtil.exe`。本类库还会按 `<LOG_FILE>` 追加写 JSON Lines（默认 `./cskf.jsonl`），Sysmon 11 中表现为 `InstallUtil.exe` 对工作目录或靶场目录 `.jsonl` 的创建/追加。若配置经 `/config=` 指向临时 JSON，亦可出现同名文件读取/写入记录。规则名与阈值**写卡时回填**。
- **.NET ETW 程序集加载**：`InstallUtil.exe` 启动 CLR 并加载 `<INSTALLER_DLL>` 与 `System.Configuration.Install.dll`；可查 ETW provider `Microsoft-Windows-DotNETRuntime`（Loader/程序集加载关键字）与 `Microsoft-Windows-DotNETRuntimeRundown` 中的程序集加载/模块事件，字段含程序集名、路径与进程 ID；事件号与关键字随 .NET Framework 版本及 manifest 变化，写卡时按采集环境核对回填。与 Sysmon 7（`ImageLoad`）的区别：托管 DLL 由 CLR 加载器映射，是否产生 Sysmon 7 及 `ImageLoaded` 值随加载方式与环境变化，不能只依赖 Sysmon 7 判无加载；.NET ETW 是更稳定的观测面。
- **ATT&CK 与库内映射**：对应 **`T1218.004` System Binary Proxy Execution: InstallUtil**（Defense Evasion 战术下的签名二进制代理执行，<https://attack.mitre.org/techniques/T1218/004/>；父技术 `T1218`，<https://attack.mitre.org/techniques/T1218/>），本卡按清单行回填该编号；规则目录与方向见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)，库内本卡专属检测规则条目**写卡时回填**。
- **误报与覆盖边界**：合法安装程序（MSI 自定义操作、.NET 服务安装、开发工具链）也会调用 `InstallUtil.exe` 并写 `.InstallLog`，因此不能单凭进程名告警；需组合「`/U` 或 `/i` + 非标准目录 DLL + 立即派生隐藏窗口子进程 + 非安装业务时段/父进程」多条件判断。若 AppLocker/WDAC 拦截 `InstallUtil.exe` 或托管 DLL，Sysmon 1 仍可见宿主启动，但 `.InstallLog`、.NET 程序集加载与子进程不会出现；仅启用 Sysmon 而关闭 .NET ETW 时，会缺失程序集加载细节。规则名、阈值与误报白名单**写卡时回填**。

## 清理与回滚

本卡未修改注册表、服务、计划任务、防火墙或网络监听，无需恢复这些系统状态；但编译器产物、DLL、日志与 InstallUtil 生成的安装日志需按下列步骤清除（命令路径按实际靶场目录替换）：

- **停止本卡相关进程**：先按 Sysmon 1 的 `ProcessGuid`/`ParentProcessGuid` 确认本卡启动的 `InstallUtil.exe` 与 `<COMMAND>` 子进程；若自检以外的测试出现子进程超时残留，仅结束该确认过的子进程与宿主 `InstallUtil.exe`，不执行宽泛的 `Stop-Process -Name InstallUtil`。
- **删除靶场产物**：删除 `<INSTALLER_DLL>`、`<CS_FILE>`（若为一次性测试副本）、`cskf.json`、`cskf.jsonl`、`<INSTALLER_DLL>.InstallLog`（若省略过 `/logfile=`）、`/logfile=<路径>` 指定的自定义安装日志，以及 `<COMMAND>` 若自建的测试输出文件；核对目录内无 `.dll`/`.InstallLog`/`.jsonl` 残留，仓库只保留本卡 Markdown，不提交编译产物、配置与日志。
- **清理环境变量**：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_COMMAND`、`CSKF_LOG_FILE`、`CSKF_LOG_LEVEL`、`CSKF_SELFTEST`、`CSKF_LOG_STDERR`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_COMMAND CSKF_LOG_FILE CSKF_LOG_LEVEL CSKF_SELFTEST CSKF_LOG_STDERR`），复验 `Get-ChildItem Env:CSKF_*` 或 `env | grep '^CSKF_'` 为空。
- **恢复采集配置与复验**：若为采集临时修改 Sysmon 配置或启用 .NET ETW 会话，用测试前备份恢复并停掉自建会话，删除采集到的 `.evtx`/`.etl` 临时副本；复验无残留 `InstallUtil.exe` 进程、无 `.InstallLog` 与 `cskf.jsonl`，必要时直接回滚隔离虚拟机快照。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段与收尾四节）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-179 需求行与交付约定）。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)（Sysmon 1/11 字段与采集配置）、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)（规则目录与回填位置）、[控制通道与远程任务 README](../../README.md)、[代码卡 README](../README.md)。

### 官方文档与外部核对

下列条目按 .NET Framework 4.8 公开文档语义核对；本次编写未联网抓取页面版本，具体发布日期与 `ms.date` 以官方站点为准，取得日期 2026-12-23。

| 标题 | 发布者 | 原始地址 | 核对内容 |
| --- | --- | --- | --- |
| InstallUtil.exe (Installer Tool) | Microsoft | <https://learn.microsoft.com/en-us/dotnet/framework/tools/installutil-exe-installer-tool> | `/i`、`/u`、`/logfile`、`/LogToConsole`、`/ShowCallStack` 语义与程序集安装器发现 |
| RunInstallerAttribute Class | Microsoft | <https://learn.microsoft.com/en-us/dotnet/api/system.componentmodel.runinstallerattribute> | `RunInstaller(true)` 与 `RunInstallerAttribute.Yes` 的发现条件 |
| Installer Class / InstallContext.Parameters | Microsoft | <https://learn.microsoft.com/en-us/dotnet/api/system.configuration.install.installer> ；<https://learn.microsoft.com/en-us/dotnet/api/system.configuration.install.installcontext.parameters> | `Install`/`Uninstall`/`Commit`/`Rollback` 调用顺序与 `/key=value` 参数传递 |
| ProcessStartInfo.WindowStyle / UseShellExecute | Microsoft | <https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.processstartinfo.windowstyle> ；<https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.processstartinfo.useshellexecute> | `WindowStyle = Hidden` 需 `UseShellExecute = true` 才隐藏控制台窗口 |
| MITRE ATT&CK T1218.004: InstallUtil | The MITRE Corporation | <https://attack.mitre.org/techniques/T1218/004/> | 系统二进制代理执行子技术编号与检测思路 |

### 许可

本文与所附 C# 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；ATT&CK 编号与名称按 CC BY-SA 4.0 引用。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，命令模板、默认命令、时间戳与日志示例均为隔离靶场占位或虚构值。

取得日期：2026-12-23。
