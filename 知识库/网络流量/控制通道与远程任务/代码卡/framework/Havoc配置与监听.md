# Havoc teamserver 与 Demon 监听配置（R-C2X-94）
语言/运行时：yaotl（HCL 风格配置）；Havoc teamserver（Go） ｜ 平台与架构：Linux x64 teamserver 与 Windows x64/x86 Demon（仅本地回环隔离靶场） ｜ 依赖与版本：库内 Havoc 固定提交 `c84f7755a8b1c0f737576bdd3a0e982a296012f1`（GPL-3.0，仅自用构建）；Go 1.22+ 基线，卡内离线校验另需 `jq` 1.7+、Python 3.11+ ｜ 前提与权限：仅本地隔离部署与授权测试账号；只监听 `127.0.0.1`；不提交真实口令、证书、密钥、真实域名与公网地址；库内未归档构建脚本与 GUI，实际构建步骤待核实 ｜ 动作：对照 `profiles/{havoc,http_smb}.yaotl`、`teamserver/pkg/profile/config.go`、`teamserver/pkg/handlers/http.go` 说明 yaotl 五个顶层块、`Listeners.Http`/`Listeners.Smb`/`Demon` 键与 `POST /*endpoint → request`、`GET /*endpoint → fake404` 的精确匹配顺序，给出完整 `lab.yaotl` 与 `X-Havoc: true` 等检测观测 ｜ 占位符：`<LISTENER_PORT>`、`<USER_AGENT>`、`<URI>`、`<SLEEP>`、`<JITTER>`、`<SMB_PIPE>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-94，面向防守方与学习者，用一份可在本地隔离靶场校验的 `lab.yaotl` 说明 Havoc（固定提交 `c84f7755a8b1c0f737576bdd3a0e982a296012f1`）的 teamserver 与 Demon 监听配置如何决定 HTTP/SMB 监听行为，以及这些行为在网络侧留下哪些可观测面。配置格式、结构体标签与路由分支全部依据库内归档原文：[机制与源码拆解](../../开源C2框架架构/机制与源码拆解.md) 第 5.2 节、[havoc.yaotl](../../开源C2框架架构/上游原文/Havoc/profiles/havoc.yaotl)、[http_smb.yaotl](../../开源C2框架架构/上游原文/Havoc/profiles/http_smb.yaotl)、[config.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/profile/config.go)、[http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go)、[handlers/types.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/types.go) 与 [teamserver.go](../../开源C2框架架构/上游原文/Havoc/teamserver/cmd/server/teamserver.go)。

卡内所有地址均为 `127.0.0.1`，端口为本地示例端口，操作员与服务接口的口令字段留空表示「静态结构校验、不含任何口令字面量」；`Operators` 与 `Service` 的口令须在隔离靶场未入库的本地文件中另行填入测试值，启动后轮换或删除。卡不提供 teamserver 安装、交叉编译工具链搭建、Demon 生成与投放步骤，不包含真实 C2 地址、域名、TLS 私钥、令牌与真实服务伪装头；`Headers`/`UserAgent`/`Uris` 只使用 `cskf-lab` 自建标识。上游 Havoc 源码为 GPL-3.0，按许可仅自用构建与静态学习，本卡不复制上游源码文件，只补写中文注释与靶场配置骨架。

本卡证据状态为 `文档核对`：只阅读库内固定提交源码、配置与检测映射，未安装 Go 交叉编译链、未启动 teamserver、未生成 Demon、未向任何服务发送请求，也未采集实机事件。`构建：`/`校验：` 中的 `jq`/Python 命令仅用于本地只读校验 JSON 示例与配置片段；如需运行 `curl` 对照分支，须在自建隔离靶场另行操作并自行留存证据。配置注入、日志字段与退出码沿用 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)；需求行见 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 的 R-C2X-94。

阅读边界需明确三点：① 本卡描述的是**固定提交 `c84f7755` 的归档源码**，不保证与后续 Havoc 版本的 yaotl 标签、Gin 路由或 `fake404` 响应头一致；② 卡内 `lab.yaotl` 是为教学与静态核对补写的靶场骨架，不是上游原文件，也不是可直接投产的部署模板；③ 「检测观测」中的 `X-Havoc: true`、404 分支与 `\demon_pipe` 均来自源码与库内检测映射的推导，靶场实测与规则调优须另按授权流程完成，不把静态推导写成实测结果。

### 调用链关键约定与易错点

1. **yaotl 五个顶层块与 Go 结构映射**。[config.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/profile/config.go) 第 3–10 行 `HavocConfig` 以 `yaotl:"<块名>,block"` 声明 `Teamserver`、`Operators`、`Listeners`、`Demon`、`Service`（另有可选 `WebHook`）；[profile.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/profile/profile.go) 第 17–30 行用 `yaotl.DecodeFile(path, nil, &p.Config)` 解码文件。顶层块名区分大小写，`Listeners` 下 `Http`、`Smb`、`External` 是切片块（`config.go:51-55`），可重复出现多个同名子块；`Operators` 下 `user "<标签>"` 对应 `yaotl:"user,block"`，标签写入 `UsersBlock.Name`（`config.go:42-49`）。
2. **teamserver 启动时的字段搬运**。[teamserver.go](../../开源C2框架架构/上游原文/Havoc/teamserver/cmd/server/teamserver.go) 第 230–285 行先按 `time.Parse("2006-01-02 15:04:05", listener.KillDate)` 解析终止时间（格式错则记 ERROR 并 `return`，该批监听器不启动），再把 `Listeners.Http` 逐字段装入 `handlers.HTTPConfig`（`handlers/types.go:12-46`）；`listener.Response.Headers` 在 `Response != nil` 时赋值（`teamserver.go:278-280`），`listener.Cert.Cert/Key` 存在时覆盖自动生成证书路径（`teamserver.go:258-276`），最后 `t.ListenerStart(handlers.LISTENER_HTTP, HandlerData)`。`Listeners.Smb` 的 `Name`/`PipeName`/`KillDate`/`WorkingHours` 走 `SMBConfig`（`teamserver.go:289-312`）。
3. **`HostBind`/`Hosts`/`PortBind`/`PortConn` 与 `Secure` 的分工**。`HostBind` 是 `http.Server.Addr` 的绑定网卡地址，`Hosts` 是写入 Demon 的回连主机列表，`HostRotation = "round-robin"` 决定多主机轮转策略；`PortBind` 是 teamserver 监听端口，`PortConn` 是 Demon 连接端口（`config.go:68-71` 注释与 `teamserver.go:250-251` 用 `strconv.Itoa` 转为字符串）。`Secure = true` 时 [http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go) 第 215–253 行调用 `generateCertFiles()`（第 32–77 行）按 `ListenerName` 生成 `server.crt`/`server.key`（`os.WriteFile(..., 0644)`）并 `ListenAndServeTLS`；`Secure = false` 走 `ListenAndServe`（第 254–274 行）。本卡取 `Secure = false` 以便回环上直接观察请求头与 `fake404` 响应头，不代表可部署的安全默认。
4. **Gin 路由与三层精确校验顺序**。[http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go) 第 203–213 行注册 `POST("/*endpoint", h.request)` 与 `GET("/*endpoint", h.fake404)`：`GET` 任何路径都直接 `fake404`，不进入 `request` 校验与 `logger.Warn`。`request`（第 93–201 行）先 `io.ReadAll(ctx.Request.Body)`，随后按固定顺序校验：① `Config.Headers`（第 119–147 行）；② `Config.Uris` 与 `ctx.Request.RequestURI` 精确相等（第 150–164 行）；③ `Config.UserAgent` 与 `ctx.Request.UserAgent()` 精确相等（第 167–173 行）；④ `parseAgentRequest(...)` 解析成功（第 186–197 行）。任一失败即 `h.fake404(ctx); return`，全部通过才写 `Response.Headers` 并 `ctx.AbortWithStatus(http.StatusOK)`（第 179–199 行）。
5. **请求头的匹配细节与常见写错**。请求 `Headers` 用 `strings.Split(Header, ": ")` 切分，必须带「冒号 + 空格」分隔符，否则 `len(NameValue) == 1` 时该条被静默跳过、不生效；`Connection` 与 `Accept-Encoding` 列入 `IgnoreHeaders` 不校验；其余头按 `strings.ToLower` 比较值（大小写不敏感），注意代码取的是 `Header.Get(NameValue[0])`，因此头名写法须与请求侧一致。与之不对称的是 `Response.Headers`（`http.go:179-184`）用 `strings.Split(Header, ":")` 切分并直接 `ctx.Header(hdr[0], hdr[1])`，`hdr[1]` 保留冒号后的前导空格（HTTP 解析端通常按 OWS 忽略）。更需注意：两处都只取切分后的第 2 段（`NameValue[1]` / `hdr[1]`），因此值里若再出现 `": "`（请求头）或 `:`（响应头，如 `https://...` 中的冒号），后续部分会被截断；上游 `http_smb.yaotl` 的 `Access-Control-Allow-Origin: https://teams.microsoft.com` 就会在响应侧被截成 ` https`。本卡示例值刻意不含第二个冒号。`Uris` 比对的是完整 `RequestURI`，带查询串时不会匹配不带查询串的条目；`UserAgent` 是逐字节精确比较，大小写敏感。
6. **`fake404` 的固定指纹**。[http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go) 第 80–91 行 `fake404` 先置 `http.StatusNotFound`，再读相对路径 `teamserver/pkg/handlers/404.html`，然后设置 `Server: nginx`、`Content-Type: text/html`、`X-Havoc: true` 并把 HTML 写入响应。Gin 延迟提交状态行，后置 `ctx.Header` 随 `ctx.Writer.Write(html)` 一起生效；若工作目录不含 `404.html`，日志记 `Could not read fake 404 page: ...` 并提前 `return`，只剩 404 状态、无响应体（响应头是否仍写出以实际 Gin 提交时机为准，静态阅读不断言）。`X-Havoc: true` 与固定 404 页是本节最显眼的检测面，见 [检测映射](../../开源C2框架架构/检测映射.md) 第 1、2.6、3.2 节。
7. **`BehindRedir` 与 `TrustXForwardedFor` 的实际归属**。[http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go) 第 102–106 行按 `h.Config.BehindRedir` 决定 `ExternalIP` 取值：为真时取请求头 `X-Forwarded-For`，为假时取 `strings.Split(ctx.Request.RemoteAddr, ":")[0]`。`BehindRedir` 是 `handlers.HTTPConfig` 字段（`handlers/types.go:22`），由 `Demon.TrustXForwardedFor`（`config.go:153`）赋值：`teamserver.go:249,375` 与 [dispatch.go](../../开源C2框架架构/上游原文/Havoc/teamserver/cmd/server/dispatch.go) 第 397 行均为 `t.Profile.Config.Demon.TrustXForwardedFor`。因此它**不是** `Listeners.Http` 子键，而是 `Demon` 块影响 HTTP 监听 IP 归属的跨块开关；启用后外部客户端可伪造 `X-Forwarded-For` 干扰归属记录，只应在受控反代后开启。
8. **Demon 块的编译期固化与常见误解**。`Demon.Sleep`、`Demon.Jitter` 与 `Injection.Spawn64`/`Spawn32`（`config.go:139-154`）是 teamserver 编译 Demon 时注入的配置，见 [机制与源码拆解](../../开源C2框架架构/机制与源码拆解.md) 第 4.2 节对 `builder.go` 第 561、635–636 行的说明：配置在编译期固化进二进制，**不是**运行时从 HTTP 请求读取。`Sleep` 与 `Jitter` 决定轮询节奏，`TrustXForwardedFor` 同时影响服务端 IP 归属，`Injection.Spawn64`/`Spawn32` 是 64/32 位注入的目标进程模板；本卡只给 Windows 系统自带程序路径作结构示例，不替换成第三方软件投毒或真实载荷。
9. **与自研 D03/D04 协议的边界**。Havoc 的 HTTP 请求体是自有二进制 header + job 流（[机制与源码拆解](../../开源C2框架架构/机制与源码拆解.md) 第 3.2 节），服务端日志是 `logger.Warn`/`logger.Debug` 文本行，不使用 D02 第 4 节 JSON Lines，也不返回 D04 的 `error` 信封与 `E_*` 短码。D02 的占位符、JSON/JSONL 示例与退出码在本卡只用于**本地只读配置校验器与示例文件**，不得误认为 Havoc teamserver 原生行为。
10. **上游两份 profile 的分工**。[havoc.yaotl](../../开源C2框架架构/上游原文/Havoc/profiles/havoc.yaotl)（39 行）只有 `Teamserver`、`Operators`、`Service`、`Demon` 四个块，没有 `Listeners`；它演示的是最小骨架与 `Demon` 参数（`Sleep = 2`、`Jitter = 15`、`TrustXForwardedFor = false`、`Spawn64/Spawn32 = notepad.exe`）。[http_smb.yaotl](../../开源C2框架架构/上游原文/Havoc/profiles/http_smb.yaotl)（88 行）补上 `Listeners.Http` 全套键与 `Listeners.Smb`，但其 `Hosts` 含真实外部域名示例、`Headers`/`Response.Headers` 模拟特定商业服务、`Secure = false` 配 `PortBind = 443`、`KillDate = "2024-01-02 12:00:00"` 为已过期示例日期——这些**不可照搬**进本卡。本卡 `lab.yaotl` 以 `http_smb.yaotl` 的键集合为骨架，全部取值替换为回环地址、自建标识与未过期占位日期。
11. **排障时按字段组合定位，不按单一特征定性**。响应头同时出现 `Server: nginx` 与 `X-Havoc: true` 是强指纹，但单层 `404` 本身也可能是普通反向代理或服务端错误；`POST` 三层匹配全过、`parseAgentRequest` 失败同样走 `fake404`，这时的 WARN 是 `failed to parse agent request` 而不是头/URI/UA 不符。把「方法 + URI + UA + 头集合 + 状态 + 响应头 + 服务端 WARN 文案」作为组合条件，比单独匹配 `404` 或 `X-Havoc` 更能区分探测、配置失配与真实协议流量。
12. **第三层之后的报文边界**。`http.go:186` 的 `parseAgentRequest` 对应 [handlers.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/handlers.go) 第 78–112 行的 `ParseHeader` 与按 `MagicValue == 0xDEADBEEF` 分流；请求体前 12 字节为 `Size(int32) + MagicValue(int32) + AgentID(int32)`，无任务时返回显式 `COMMAND_NOJOB`，首次 `DEMON_INIT` 重连只回 `AgentID`（详见 [机制与源码拆解](../../开源C2框架架构/机制与源码拆解.md) 第 3.2 节）。也就是说，哪怕三层匹配通过，请求体不是合法 Havoc 报文仍会落到 `fake404`；明文 HTTP 或 TLS 终止点上的 `0xDEADBEEF` 魔数可与固定 404 指纹交叉验证。

#### 关键 token 与源码行号索引

按报错文案、响应头或字段名反查时可直接跳到下列位置（行号相对库内固定提交归档文件）：

| token / 字段名 | 文件与行号 | 在分支中的作用 |
| --- | --- | --- |
| `POST("/*endpoint", h.request)` | `teamserver/pkg/handlers/http.go:211` | POST 任意路径进入三层校验 |
| `GET("/*endpoint", h.fake404)` | `teamserver/pkg/handlers/http.go:212` | GET 任意路径直接 404 |
| `X-Havoc` / `Server: nginx` / `404.html` | `teamserver/pkg/handlers/http.go:80-91` | `fake404` 固定指纹与页面来源 |
| `IgnoreHeaders` / `Connection` / `Accept-Encoding` | `teamserver/pkg/handlers/http.go:121` | 请求头白名单中的忽略项 |
| `got a request with an invalid header` | `teamserver/pkg/handlers/http.go:144` | 头值或头名不符时的 WARN 文案 |
| `got a request with an invalid request path` | `teamserver/pkg/handlers/http.go:160` | `RequestURI` 不在 `Uris` 中的 WARN 文案 |
| `got a request with an invalid user agent` | `teamserver/pkg/handlers/http.go:169` | `UserAgent` 精确比较失败的 WARN 文案 |
| `failed to parse agent request` | `teamserver/pkg/handlers/http.go:194` | 三层通过但报文解析失败的 WARN 文案 |
| `BehindRedir` / `X-Forwarded-For` | `teamserver/pkg/handlers/http.go:102-106` | 外部 IP 归属双分支 |
| `Demon.TrustXForwardedFor` → `BehindRedir` | `teamserver/cmd/server/teamserver.go:249,375`、`dispatch.go:397` | 跨块赋值链 |
| `yaotl:"Http,block"` / `yaotl:"Smb,block"` | `teamserver/pkg/profile/config.go:52-53` | 监听器切片块声明 |
| `Spawn64` / `Spawn32` | `teamserver/pkg/profile/config.go:135-136` | 注入目标进程模板键 |

#### 与自研 D02–D04 口径的逐项差异

为避免把库内自研协议约定误套到 Havoc 上，下表列出关键差异；本卡只在本地只读校验器与示例文件层遵循 D02，不改动 Havoc 原生行为。

| 维度 | Havoc 固定提交 `c84f7755` | 自研 [D03](../协议与帧格式约定.md) / [D04](../server/API契约.md)（D02 为公共约定） |
| --- | --- | --- |
| 配置格式 | yaotl（HCL 风格）顶层块，字段由 Go struct tag 解码 | D02：UTF-8 JSON `cskf.json` + `CSKF_*` 环境变量四层合并 |
| 占位符 | `<LISTENER_PORT>` 等 6 个仅用于说明与本地校验；yaotl 中写具体回环示例值 | `<NAME>` 只出现在卡头与说明，源码读合并后配置值 |
| HTTP 端点 | 单一通配 `POST /*endpoint` 与 `GET /*endpoint`；端点由 `Uris` 精确匹配决定 | `/register`、`/poll`、`/result` 分立，路径由 D04 固定 |
| 请求体 | 自有二进制 header + job 流（12 字节头含 `0xDEADBEEF` 魔数） | D03 信封（`v`/`type`/`sid`/`tid`/`seq`/`total`/`enc`/`ts`/`data`）或长度前缀帧 |
| 准入控制 | `Headers` / `RequestURI` / `UserAgent` 精确匹配 + `parseAgentRequest` 成功 | `Authorization: Bearer <AUTH_TOKEN>` 恒定时间比较 |
| 失败响应 | 统一 `fake404`（404 + `Server: nginx` + `X-Havoc: true` + `404.html`） | D03 `error` 信封与 D02 第 5.2 节 `E_*` 短码、HTTP 400/401/404/413 等 |
| 空轮询 | 无任务时返回显式 `NOJOB` 响应 | `GET /poll` 无任务返回 204 空响应 |
| 日志 | `logger.Warn`/`logger.Debug` 文本行，含客户端原始头值/URI/UA | D02 第 4 节 JSON Lines，固定字段与脱敏规则 |

表中「D02」链接见 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)；Havoc 不输出 D02 JSON Lines，也不使用 D02 进程退出码。

#### 配置键到 Go 字段与生效位置对照

按题检索时可直接从 yaotl 键跳到解码字段与消费位置；下表只列本卡用到的键，`config.go` 中其余可选键（`WorkingHours`、`Method`、`Cert`、`Proxy`、`IndirectSyscall`、`StackDuplication`、`SleepTechnique`、`ProxyLoading`、`AmsiEtwPatching`、`Binary`、`WebHook`）不在本卡骨架内启用，行号相对库内固定提交。

| yaotl 块与键 | 解码字段（`config.go`） | 搬运或消费位置 | 本卡取值与失败分支 |
| --- | --- | --- | --- |
| `Teamserver.Host` / `Port` | `ServerProfile.Host`/`Port`（:34-35） | teamserver 管理面绑定（具体启动代码未在归档文件中逐行核对） | `127.0.0.1` / `40056`；端口冲突则管理面启动失败 |
| `Teamserver.Build.{Compiler64,Compiler86,Nasm}` | `BuildConfig`（:22-26） | Demon 构建期工具链，`optional` | 保留上游示例路径；本卡不编译，缺工具不影响解码 |
| `Operators.user "<标签>".Password` | `OperatorsBlock.Users`/`UsersBlock`（:42-49） | 操作员认证（实现未归档） | 空串占位；缺键解码失败，空串认证失败 |
| `Listeners.Http.Name` | `ListenerHTTP.Name`（:58） | `HTTPConfig.Name`（`teamserver.go:242`）；`http.go:45` 生成 logr 目录名 | `cskf-lab-http`；仅字母数字与连字符 |
| `Listeners.Http.Hosts` | `ListenerHTTP.Hosts`（:65） | `HTTPConfig.Hosts`（`teamserver.go:245`）；写入 Demon 回连列表 | `["127.0.0.1"]`；不含公网地址 |
| `Listeners.Http.HostBind` | `ListenerHTTP.HostBind`（:66） | `http.go:60,231,263` 绑定与自签证书 SAN 推导 | `127.0.0.1`；仅回环 |
| `Listeners.Http.HostRotation` | `ListenerHTTP.HostRotation`（:67） | `HTTPConfig.HostRotation`（`teamserver.go:247`） | `round-robin`；单主机下不改变目标 |
| `Listeners.Http.PortBind` | `ListenerHTTP.PortBind`（:69） | `strconv.Itoa` 后 `http.Server.Addr`（`teamserver.go:250`、`http.go:231,263`） | `40080`（`<LISTENER_PORT>`）；占用则 `h.Active=false` |
| `Listeners.Http.PortConn` | `ListenerHTTP.PortConn`（:71，`optional`） | `HTTPConfig.PortConn`（`teamserver.go:251`），Demon 连接端口 | `40080`；反代场景可与 `PortBind` 不同 |
| `Listeners.Http.Secure` | `ListenerHTTP.Secure`（:79，`optional`） | `http.go:215-274` 选 `ListenAndServeTLS` 或 `ListenAndServe` | `false`（回环明文观察）；非隔离网不可关闭 TLS |
| `Listeners.Http.KillDate` | `ListenerHTTP.KillDate`（:61，`optional`） | `time.Parse("2006-01-02 15:04:05")` 与 `EpochTimeToSystemTime`（`teamserver.go:230-239`） | `2027-01-01 00:00:00`；格式错中止装载 |
| `Listeners.Http.UserAgent` | `ListenerHTTP.UserAgent`（:76，`optional`） | `HTTPConfig.UserAgent`（`teamserver.go:252`）；`http.go:167-173` 精确比较 | `cskf-lab-demon/1.0`（`<USER_AGENT>`）；不符即 `fake404` |
| `Listeners.Http.Uris` | `ListenerHTTP.Uris`（:78，`optional`） | `HTTPConfig.Uris`（`teamserver.go:254`）；`http.go:150-164` 精确比较 `RequestURI` | `["/lab/collector/"]`（`<URI>`）；不符即 `fake404` |
| `Listeners.Http.Headers` | `ListenerHTTP.Headers`（:77，`optional`） | `HTTPConfig.Headers`（`teamserver.go:253`）；`http.go:119-147` 逐条比较 | 3 条 `": "` 头；少空格静默跳过，值不符即 `fake404` |
| `Listeners.Http.Response.Headers` | `ListenerHttpResponse.Headers`（:102-104） | `teamserver.go:278-280`；`http.go:179-184` 仅在成功分支写 | 200 头集合；与 `fake404` 头互斥 |
| `Listeners.Smb.Name` / `PipeName` | `ListenerSMB`（:87-95） | `SMBConfig`（`teamserver.go:301-306`）→ `ListenerStart(LISTENER_PIVOT_SMB, ...)` | `cskf-lab-smb` / `demon_pipe`（`<SMB_PIPE>`） |
| `Service.Endpoint` / `Password` | `ServiceConfig`（:28-31） | 服务接口（实现未归档） | `cskf-lab-service` / 空串；不写真实口令 |
| `Demon.Sleep` / `Jitter` | `Demon`（:139-141） | `builder.go:561,635-636` 编译期注入 Demon | `2` / `15`（`<SLEEP>`/`<JITTER>`）；改值需重编译 Demon |
| `Demon.TrustXForwardedFor` | `Demon`（:153） | `teamserver.go:249,375`、`dispatch.go:397` → `HTTPConfig.BehindRedir` → `http.go:102-106` | `false`；为真取 `X-Forwarded-For` |
| `Demon.Injection.Spawn64`/`Spawn32` | `ProcessInjectionBlock`（:134-137） | Demon 注入目标模板（构建期注入） | 系统 `notepad.exe` 路径形式；位数须匹配 |

#### 监听器生命周期与启动检查的易错点

- [http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go) 第 203–213 行 `Start()` 的守卫是 `if len(h.Config.Hosts) == 0 && h.Config.PortBind == "" && h.Config.Name == ""`——三个条件用 `&&` 相连，意味着**只要任一字段非空就继续启动**，不能指望它拦住「有名字但没填 Hosts」的配置；本卡三个字段均显式填写。
- `Start()` 在注册路由后置 `h.Active = true`，随后按 `Secure` 分支调用 `ListenerAdd`、`EventAppend`、`EventBroadcast` 并在 goroutine 中启动 `http.Server`；若 `ListenAndServe` 返回非 `http.ErrServerClosed` 错误，则记 ERROR、置 `h.Active = false` 并调用 `h.Teamserver.EventListenerError(h.Config.Name, err)`。因此 `h.Active` 短暂为真不代表端口已成功绑定，排障时应以端口监听与错误事件为准。
- `Stop()`（[http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go) 第 277–290 行）用 `context.WithTimeout(..., 5*time.Second)` 调 `h.Server.Shutdown(ctx)`，超时返回错误；其中 `select { case <-ctx.Done(): ... }` 只记一条 Debug 日志，不额外取消或强制关闭连接。停止监听后应复查端口释放。
- `generateCertFiles()`（第 32–77 行）按正则 `[^a-zA-Z0-9]+` 去掉 `Name` 中非字母数字字符，拼到 `logr.LogrInstance.ListenerPath` 下建目录，写入 `server.crt`/`server.key` 时用 `0644` 权限；本卡 `Secure = false` 不触发该路径。若靶场临时启用 TLS 又未配 `Cert`，清理步骤必须删除这两个文件。

下表把 `http.go` 的分支折叠成可对照的观测表（以 `lab.yaotl` 的示例值为例，仅用于说明匹配语义）：

| 方法 | 请求条件（对照 `lab.yaotl`） | 进入分支 | HTTP 响应 | teamserver 文本日志 |
| --- | --- | --- | --- | --- |
| `GET` | 任意路径与头，即使与 `Uris`/`UserAgent`/`Headers` 完全一致 | `fake404`（`http.go:212`） | 404 + `Server: nginx`、`Content-Type: text/html`、`X-Havoc: true`、404 页 | 无 `request` 内 WARN |
| `POST` | `Headers` 任一条不符（除忽略项） | `request` → `fake404`（:143-147） | 同上 404 + `fake404` | `got a request with an invalid header: <头名>: <实际值>` |
| `POST` | 头全过但 `RequestURI` 不等于 `Uris` 任一元素 | `request` → `fake404`（:159-163） | 同上 404 + `fake404` | `got a request with an invalid request path: <RequestURI>` |
| `POST` | 头与 URI 全过但 `UserAgent` 不等于配置串 | `request` → `fake404`（:167-172） | 同上 404 + `fake404` | `got a request with an invalid user agent: <UA>` |
| `POST` | 三层匹配全过但 `parseAgentRequest` 失败 | `request` → `fake404`（:193-197） | 同上 404 + `fake404` | `failed to parse agent request` |
| `POST` | 三层匹配与报文解析均成功 | `request` → 写响应（:179-200） | 200 + `Response.Headers` + 二进制 agent 响应 | 无上述 WARN；由 `logr`/agent 层记录会话 |

## 配置、占位符与日志

本卡只列 R-C2X-94 指定的 6 个占位符。`<URI>`、`<JITTER>` 沿用 D02 第 2.2 节定义；`<LISTENER_PORT>`、`<USER_AGENT>`、`<SLEEP>`、`<SMB_PIPE>` 为 yaotl 键专用的本卡占位符（按 D02 第 2.1 节尖括号写法与四层注入顺序组织，未新增 D02 错误短码或帧类型）。占位符只写在卡头与说明文字中，不写进 `lab.yaotl` 的值字面量；配置文件使用 `127.0.0.1`、`40080`、`cskf-lab-demon/1.0` 等本地回环示例值。

| 占位符 | 类型与默认值 | 取值范围与格式 | JSON 字段 | 环境变量 | 编译期宏 | 本卡用途与 yaotl 键 |
| --- | --- | --- | --- | --- | --- | --- |
| `<LISTENER_PORT>` | uint16，示例 `40080` | 1–65535；非特权建议 1024–65535；0 与 ≥65536 非法 | `listener_port` | `CSKF_LISTENER_PORT` | `CSKF_LISTENER_PORT_DEFAULT` | `Listeners.Http.PortBind`（teamserver 绑定）与 `PortConn`（Demon 回连），本卡两值相同 |
| `<USER_AGENT>` | string，示例 `cskf-lab-demon/1.0` | 1–256 字符，无换行与控制字符；与 `UserAgent()` 逐字节精确比较 | `user_agent` | `CSKF_USER_AGENT` | `CSKF_USER_AGENT_DEFAULT` | `Listeners.Http.UserAgent`，Demon 请求头精确匹配项 |
| `<URI>` | string，示例 `/lab/collector/` | 以 `/` 开头，1–256 字符，仅 `[A-Za-z0-9._~/-]`；不含 `?`、`#`、空格与连续 `//` | `uri` | `CSKF_URI` | `CSKF_URI_DEFAULT` | `Listeners.Http.Uris` 列表元素；比对完整 `RequestURI` |
| `<SLEEP>` | uint32，示例 `2` | 单位秒，1–86400；轮询节奏 = `<SLEEP>` ×（1 ± `<JITTER>`/100） | `sleep` | `CSKF_SLEEP` | `CSKF_SLEEP_DEFAULT` | `Demon.Sleep`，编译期注入 Demon |
| `<JITTER>` | int，示例 `15` | 单位百分比，0–90（Havoc 构建器另限 0–100，见 D02 口径）；0 为固定周期 | `jitter` | `CSKF_JITTER` | `CSKF_JITTER_DEFAULT` | `Demon.Jitter`，编译期注入 Demon |
| `<SMB_PIPE>` | string，示例 `demon_pipe` | 1–64 字符，`[A-Za-z0-9._-]`；不含路径分隔符与空白；Windows 管道名区分大小写 | `smb_pipe` | `CSKF_SMB_PIPE` | `CSKF_SMB_PIPE_DEFAULT` | `Listeners.Smb.PipeName`，SMB 命名管道名 |

合并顺序按 D02 第 3.2 节：命令行 > `CSKF_*` > JSON 字段 > 编译期默认宏；本卡 JSON/JSONL 示例只用于本地只读校验与日志口径对照，不替代 yaotl 解码。JSON 合法且不含真实口令、证书或地址：

```json
{
  "listener_port": 40080,
  "user_agent": "cskf-lab-demon/1.0",
  "uri": "/lab/collector/",
  "sleep": 2,
  "jitter": 15,
  "smb_pipe": "demon_pipe"
}
```
条件：仅在隔离靶场临时目录保存；`listener_port` 与本地已占用端口冲突时换端口并同步改动 `lab.yaotl` 的 `PortBind`/`PortConn`；测试后删除，不提交入库。
检测/噪声：读取 JSON 不产生网络行为，也不启动 teamserver；`config.loaded` 只记端口、URI 与校验状态，不打印口令、令牌或证书内容。

本地只读校验器的 `stderr` 日志按 D02 第 4 节输出 JSON Lines，固定字段 `ts`、`level`、`component`（固定 `havoccheck`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`，可选 `err`、`duration_ms`；不新增扩展字段。事件名：`config.load`、`config.loaded`、`profile.checked`、`branch.expected`、`fatal`。Havoc teamserver 自身不输出该格式，其 `logger.Warn` 文本行见「对应检测观测」。

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"havoccheck","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: listener_port=40080 uri=/lab/collector/ smb_pipe=demon_pipe"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"havoccheck","event":"profile.checked","session_id":"","task_id":"","rc":0,"msg":"yaotl blocks=5 http_keys=13 demon_keys=5","duration_ms":2}
{"ts":"2026-12-23T08:00:00.127Z","level":"WARN","component":"havoccheck","event":"branch.expected","session_id":"","task_id":"","rc":0,"msg":"GET any path and mismatched POST yield HTTP 404 with X-Havoc: true"}
```
条件：日志示例为虚构示意值，不是实机采集；团队服务端真实 `logger.Warn` 会包含客户端提交的原始头值、URI 与 UA，靶场归档前须按 D02 第 4.3 节脱敏，不写入正式卡。
检测/噪声：上述 JSONL 由本地校验器产生，不是网络遥测；`X-Havoc: true` 的观测须来自代理、Zeek/Suricata 或 TLS 终止点的响应头，不能把本地校验日志当成命中证据。

| 退出码 | 短码 | 触发场景（`校验：` 命令与配置约束） |
| --- | --- | --- |
| 0 | `E_OK` | JSON 示例合法、6 个取值在允许范围；`lab.yaotl` 五个顶层块与关键键齐全、括号与引号配对 |
| 1 | `E_ARG` | `<LISTENER_PORT>` 越界或端口冲突、`<URI>` 不以 `/` 开头、`<JITTER>` 越界、`<SMB_PIPE>` 含非法字符、显式指定的校验文件不存在 |
| 2 | `E_NET` | 隔离靶场内 `curl` 探测回环监听时连接被拒或重置（本卡未执行，仅列口径） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、顶层非对象（`E_JSON`）；字段类型不符或 yaotl 括号/引号不配对、块名或键名缺失（`E_VERIFY`） |
| 4 | `E_PERM` | 读取校验文件或写入临时目录被拒；绑定 <1024 端口被拒（本卡不绑定特权端口） |

#### 四层注入与 yaotl 键的对照口径

D02 第 2.1、6 节规定合并顺序为命令行 > `CSKF_*` > JSON 字段 > 编译期默认宏；Havoc 的 yaotl 解码器本身不读取 `cskf.json` 或 `CSKF_*`，因此本卡把这套顺序用于**本地只读校验器与靶场部署前的参数对照**，不声称 teamserver 原生支持这些环境变量。下表给出 6 个占位符在三层载体中的对应关系，便于按名检索：

| 占位符 | 本地校验 JSON 字段 | 环境变量（校验器） | `lab.yaotl` 对应键与示例值 |
| --- | --- | --- | --- |
| `<LISTENER_PORT>` | `listener_port` | `CSKF_LISTENER_PORT` | `Listeners.Http.PortBind` / `PortConn` = `40080` |
| `<USER_AGENT>` | `user_agent` | `CSKF_USER_AGENT` | `Listeners.Http.UserAgent` = `cskf-lab-demon/1.0` |
| `<URI>` | `uri` | `CSKF_URI` | `Listeners.Http.Uris[0]` = `/lab/collector/` |
| `<SLEEP>` | `sleep` | `CSKF_SLEEP` | `Demon.Sleep` = `2` |
| `<JITTER>` | `jitter` | `CSKF_JITTER` | `Demon.Jitter` = `15` |
| `<SMB_PIPE>` | `smb_pipe` | `CSKF_SMB_PIPE` | `Listeners.Smb.PipeName` = `demon_pipe` |

示例值仅用于隔离靶场与静态核对：端口不得与 `Teamserver.Port` 或本机既有服务冲突；`<USER_AGENT>`/`<URI>` 改动须与 Demon 构建参数一致，否则回连落入 `fake404`；`<SLEEP>`/`<JITTER>` 改动须重新生成 Demon；`<SMB_PIPE>` 改动须同步更新 Sysmon 包含规则。

构建：本卡为配置卡，无需编译；上游 Havoc 按固定提交 `c84f7755a8b1c0f737576bdd3a0e982a296012f1` 与 GPL-3.0 仅自用构建，库内未归档安装器、构建脚本与交叉编译工具链，实际构建步骤待核实；卡内只产出可校验的 `lab.yaotl` 配置。
校验：`jq -e . cskf.json >/dev/null && python3 -c 'import json; d=json.load(open("cskf.json",encoding="utf-8")); assert 1<=d["listener_port"]<=65535 and d["uri"].startswith("/") and 1<=d["sleep"]<=86400 and 0<=d["jitter"]<=90 and "/" not in d["smb_pipe"]; print("config ok")'`（jq 1.7+、Python 3.11+，仅校验 JSON 示例；`lab.yaotl` 按下一节各段顺序拼合后对照 `config.go` 与 `http.go` 核对块名和键名，静态核对不启动服务）。

## 代码单元

`lab.yaotl` 按职责分为 9 段，下方每段依次给出解析、代码块与 `条件：`/`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行 `# lab.yaotl 第 n/9 段：...` 段标注注释）即得完整 `lab.yaotl`。`#` 为 yaotl/HCL 行注释，卡内注释说明每个键对应 `config.go` 的哪个字段、对应哪个占位符、被 `http.go` 如何使用以及写错时的失败分支；示例值全部为本地回环与 `cskf-lab` 自建标识，不含真实口令、证书或外部地址。

拼合自检的关键锚点：第 1 段出现 `Teamserver {` 并闭合；第 2 段出现 `Operators {` 并闭合；第 3 段出现 `Listeners {` 与 `Http {`（不闭合）；第 4 段续写 `Http` 匹配键；第 5 段写 `Response { ... }` 并闭合 `Http`；第 6 段写 `Smb { ... }` 并闭合 `Listeners`；第 7 段写 `Service { ... }`；第 8 段写 `Demon { ... }`；第 9 段只含注释。任一段边界错放闭合括号都会导致后续键落到顶层而被解码器拒绝（本地校验退出 3，`E_VERIFY`）。

### 1. 文件头与 Teamserver 块

本段给出 `lab.yaotl` 的文件头与 `Teamserver` 顶层块，对应 [config.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/profile/config.go) 第 3–10、33–40 行 `HavocConfig.Server`（`yaotl:"Teamserver,block"`）与 `ServerProfile`。`Host`/`Port` 是 teamserver 管理面监听，`Build` 子块给出交叉编译器路径字段；本卡不执行编译，只保留上游示例键位并改为本地说明。

```yaotl
# lab.yaotl 第 1/9 段：文件头与 Teamserver 块
# 文件：lab.yaotl（R-C2X-94 本地隔离靶场配置骨架，UTF-8 无 BOM）
# 格式：yaotl（HCL 风格）；由 teamserver/pkg/profile/profile.go:17-30 的
#       yaotl.DecodeFile(path, nil, &p.Config) 解码到 HavocConfig（config.go:3-10）。
# 边界：只写 127.0.0.1 与本地端口；不含真实域名、公网地址、口令、令牌与私钥。
# 用法：将本文件 1–9 段按序拼合（去掉各段首行段标注注释）后得到完整 lab.yaotl；
#       本卡只做静态核对，未启动 teamserver、未编译 Demon。
# 顶层块对照（config.go:4-9）：Teamserver / Operators / Listeners / Demon / Service，
#       WebHook 为可选块（config.go:9），本卡不配置也不外发任何通知。
# 语法约定（HCL 风格）：块名后接 { ... }；键值用 " = " 赋值；字符串用双引号，
#       Windows 路径中的反斜杠须写 "\\"；列表用 [ ... ] 且允许尾随逗号；
#       行注释以 # 开头，与上游 profiles/*.yaotl 一致。
# 易错点：本卡示例值需与本地校验 JSON 的 6 个占位符含义一致（端口、URI、UA、
#       Sleep、Jitter、SMB 管道名）；改动其中任一项时两边同步，避免校验口径漂移。

Teamserver {
    # ServerProfile.Host（config.go:34, yaotl:"Host"）：teamserver 管理面绑定地址。
    # 固定 127.0.0.1 限制管理接口只在本机可达；改为 0.0.0.0 会把管理面暴露给同网段，
    # 属本卡禁止的部署形态。管理面端口与监听端口须分开规划，避免冲突。
    Host = "127.0.0.1"

    # ServerProfile.Port（config.go:35, yaotl:"Port"）：teamserver 管理面端口。
    # 40056 为 upstream profiles/*.yaotl 的示例端口；与下方 Listeners.Http.PortBind
    # 的 40080 不同，若复用同一端口会导致监听启动失败（E_NET / bind 冲突）。
    Port = 40056

    # BuildConfig（config.go:22-26, yaotl:"Build,block"）：编译 Demon 时的工具链路径。
    # 三个字段在结构体中均标 optional；本卡不构建，仅保留键名以对照 http_smb.yaotl:5-9。
    # 上游默认把编译器放在 data/ 下，实际路径随安装方式变化，写卡时按本机安装核对。
    Build {
        # Compiler64：64 位 MinGW-w64 gcc 路径；用于编译 x64 Demon。
        # 不在卡内安装或调用；若本机无该工具，编译时报错，不影响 yaotl 静态解码。
        Compiler64 = "data/x86_64-w64-mingw32-cross/bin/x86_64-w64-mingw32-gcc"

        # Compiler86：32 位 MinGW-w64 gcc 路径；用于编译 x86 Demon。
        # 与 Compiler64 位数须分别对应，混用会在链接阶段失败。
        Compiler86 = "data/i686-w64-mingw32-cross/bin/i686-w64-mingw32-gcc"

        # Nasm：汇编器路径；Demon 启动链含汇编源，构建期调用。
        # 本卡不调用；路径仅作字段占位对照，不假定目标机已安装。
        Nasm = "/usr/bin/nasm"
    }
}
# Teamserver 块结束：Host/Port/Build 三个键中 Host、Port 为必填，缺键时解码阶段报错。
# 关注点：管理面 40056 与监听面 40080 分属不同进程入口，防火墙与本地端口检查须分别核对；
#         Demon 回连另用 PortConn（本卡同为 40080），三处端口概念不可混写。
# 结构体对照：HavocConfig.Server 为指针 *ServerProfile（config.go:4），
#         若整块 Teamserver 缺失则该指针为 nil，ServerHost()/ServerPort() 返回空串/0
#         （profile.go:32-44），而非解码报错——排障时须区分「缺键报错」与「缺块返回零值」。
```
条件：见卡头前提；本段另需 `lab.yaotl` 以 UTF-8 保存，`Teamserver.Port` 与后续 `Listeners.Http.PortBind` 不冲突；所有路径只作字段对照，本卡不调用编译器。
检测/噪声：无独立网络行为，随 teamserver 解析配置触发；若实际部署，管理面 `127.0.0.1:40056` 的连接属于管理面遥测，与 Demon 的 HTTP 回连面分开记录，勿混为一类告警。

### 2. Operators 块与授权测试账号边界

本段对应 `OperatorsBlock` 与 `UsersBlock`（`config.go:42-49`）以及上游 `http_smb.yaotl:12-20`。`user "<标签>"` 是带标签的重复子块，解码后进入 `Operators.Users` 切片；口令字段在卡内留空，避免把任何口令字面量写入仓库。

```yaotl
# lab.yaotl 第 2/9 段：Operators 块与授权测试账号边界
# Operators（config.go:5, yaotl:"Operators,block"）→ OperatorsBlock.Users
#   （config.go:43, yaotl:"user,block"）；每个 user "标签" 对应 UsersBlock：
#   Name（yaotl:"Name,label"）取引号内的标签，Password（yaotl:"Password"）必填键。
# 安全边界：授权测试账号只存在于隔离靶场；卡内 Password 留空表示静态结构校验，
#           不提供任何默认口令，也不复用 upstream profiles 中的示例口令。
# 与监听面的关系：Operators 管的是 teamserver 操作员登录（管理面 127.0.0.1:40056），
#           不是 Demon 的回连鉴权；Demon 请求靠 Headers/Uris/UserAgent 与报文解析准入。
# 因此不能通过替换 Operators 口令来修正 HTTP 404 分支，也不能把操作员口令写进 yaotl
# 并入库；上线前只从本地未入库文件读入或通过受控交互注入。

Operators {
    # user "lab-operator"：带标签的子块，标签写入 UsersBlock.Name。
    # 仅用于说明 Operators 块的语法与字段；实际账号名按靶场授权记录替换，
    # 不写真实个人用户名、邮箱或域账号。
    user "lab-operator" {
        # Password 对应 UsersBlock.Password（config.go:48），无 optional 标记。
        # 留空字符串保证 yaotl 解码时有该键但卡内不含口令字面量；
        # 空口令不满足认证，实际启动前须在未入库的本地配置中单独注入测试口令，
        # 实验结束后轮换或删除该本地文件，禁止提交入库、写入日志或抓包归档。
        Password = ""
    }

    # 第二个 user 子块用于说明 Operators.Users 是切片，可有多个授权测试账号。
    # 若不需要第二个账号，可在本地副本中删掉本子块，不影响其余四个顶层块。
    user "lab-observer" {
        # 同样留空：观测/复核账号的口令单独注入，遵循最小权限与一次性使用原则。
        # 注意：teamserver 日志与操作审计应能区分不同标签来源，因此标签保持可读，
        # 但标签本身不是凭据，不承载认证强度。
        Password = ""
    }
}
# Operators 块结束：空 Password 只会让认证失败，不会阻止 yaotl 解码；
#       上线前注入的口令不得与真实账号口令复用，也不得出现在命令行参数中。
# 易错点：upstream 的 user "5pider" / user "Neo" 是上游示例，本卡不照抄其标签与口令；
#       把 Password 整行删除会因缺必填键导致解码失败（校验退出 3，E_VERIFY）。
# 字段名陷阱：config.go:47 的 UsersBlock.Name 标签是 "Name,label"，值来自
#       user "标签" 的引号内容，而不是在子块内再写一行 Name = "..."；
#       若在子块内补写 Name 键，会被 yaotl 视为未知键或产生解码不一致。
# 最小权限：两个标签只用于演示声明顺序与最小账号集合；实际靶场按授权范围保留一个即可，
#       不因示例写了两个子块就创建多余账号。
```
条件：见卡头前提；本段另需靶场授权账号清单明确，且本地注入的测试口令只写入未入库文件，不进命令行与日志。
检测/噪声：无独立网络行为，随 teamserver 启动解码触发；实际登录失败/成功会产生管理面认证日志（库内未归档认证实现，具体日志格式未核实），不得与 40080 端口上的 Demon 回连观测混淆。

### 3. Listeners.Http 标识、绑定与回连地址

本段进入 `Listeners.Http` 顶层子块，覆盖 `Name`、`Hosts`、`HostBind`、`HostRotation`、`PortBind`、`PortConn`、`Secure`、`KillDate` 八个键，对应 [config.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/profile/config.go) 第 57–85 行与 [teamserver.go](../../开源C2框架架构/上游原文/Havoc/teamserver/cmd/server/teamserver.go) 第 230–256 行。`PortBind`/`PortConn` 对应占位符 `<LISTENER_PORT>`。

```yaotl
# lab.yaotl 第 3/9 段：Listeners.Http 标识、绑定与回连地址
# Listeners（config.go:6, yaotl:"Listeners,block"）→ Listeners.Http
#   （config.go:52, yaotl:"Http,block"，[]*ListenerHTTP 切片，可写多个 Http 子块）。
# 本段与第 4、5 段同属一个 Http { ... } 块；第 5 段末尾关闭 Http 块。
# 地址字段速记：HostBind/PortBind 决定 teamserver 在哪收包（入站监听语义），
#       Hosts/PortConn 决定 Demon 向哪里发包（出站回连语义）；反向代理或 DNAT
#       场景下两者可以不同，本卡回环直连所以统一为 127.0.0.1 与 40080。
# 规则关联：PortBind 对应 <LISTENER_PORT>，是本地端口核对与防火墙回滚的锚点；
#       KillDate 与 Demon.Sleep/Jitter 一起影响空轮询出现的时间窗口，
#       观察节奏时应先确认 KillDate 未过期，否则心跳会停止而非变成 404。

Listeners {
    Http {
        # ListenerHTTP.Name（config.go:58, yaotl:"Name"）：监听器名，必填。
        # 用于 teamserver 事件广播、日志与 logr 目录命名；http.go:45 会去掉非字母数字
        # 字符拼出 ListenerPath，因此命名只用字母数字与连字符，避免生成含空格的目录。
        Name = "cskf-lab-http"

        # ListenerHTTP.Hosts（config.go:65, yaotl:"Hosts"）：写入 Demon 的回连主机列表。
        # 必须是本地回环或隔离靶场地址；本卡只写 127.0.0.1，不写真实域名与公网 IP。
        # 多个 Hosts 配合 HostRotation 轮转；Hosts 为空时 http.go:206-209 的启动检查
        # 仅在 Hosts、PortBind、Name 三者同时为空时才拒绝，因此不能依赖该检查兜底。
        Hosts = [
            "127.0.0.1",
        ]

        # ListenerHTTP.HostBind（config.go:66, yaotl:"HostBind"）：teamserver 绑定地址。
        # http.go:231/263 与 generateCertFiles（http.go:60）用它推导监听网卡 IPv4；
        # 固定 127.0.0.1 保证回环可达且不暴露给外部网络。
        HostBind = "127.0.0.1"

        # ListenerHTTP.HostRotation（config.go:67, yaotl:"HostRotation"）：多主机轮转策略。
        # upstream http_smb.yaotl:29 用 "round-robin"；本卡单主机场景下它不改变连接目标，
        # 保留该键以对照配置结构，其他取值与语义未在归档源码中核对。
        HostRotation = "round-robin"

        # ListenerHTTP.PortBind（config.go:69, yaotl:"PortBind"）：teamserver 实际监听端口。
        # 对应占位符 <LISTENER_PORT>；teamserver.go:250 用 strconv.Itoa 转成 HTTPConfig.PortBind，
        # http.go:231/263 拼成 "HostBind:PortBind" 交给 http.Server.Addr。
        # 40080 仅作本地示例；端口被占用时 ListenAndServe 报错并置 h.Active=false。
        PortBind = 40080

        # ListenerHTTP.PortConn（config.go:71, yaotl:"PortConn,optional"）：Demon 连接端口。
        # teamserver.go:251 同样转字符串；当反向代理/端口转发改变外部端口时，
        # 本键与 PortBind 可不同。本卡回环直连，二者取同一 <LISTENER_PORT> 值。
        PortConn = 40080

        # ListenerHTTP.Secure（config.go:79, yaotl:"Secure,optional"）：是否启用 TLS。
        # http.go:215 为真时要求 generateCertFiles() 成功并 ListenAndServeTLS；
        # 为假时 ListenAndServe 明文 HTTP。本卡取 false 以便在回环上直接核对
        # 请求头匹配与 fake404 响应头；禁用 TLS 绝不可用于非隔离网络。
        Secure = false

        # ListenerHTTP.KillDate（config.go:61, yaotl:"KillDate,optional"）：终止日期字符串。
        # teamserver.go:230-239 严格按 "2006-01-02 15:04:05" 解析；格式不符记 ERROR
        # 并中止该监听器装载。示例日期仅作结构占位，靶场测试前按授权窗口调整。
        KillDate = "2027-01-01 00:00:00"

        # 可选键 WorkingHours（config.go:63, yaotl:"WorkingHours,optional"）：
        # 上游注释示例为 "8:00-17:00"；本卡不启用，避免授权窗口之外的行为差异。
        # 与 KillDate 一样由 teamserver.go:244 装入 HTTPConfig，具体生效逻辑
        # 不在归档的 http.go 中，写卡时按实际运行版本核对。
        # Secure = true 时的证书主体由 common.GetInterfaceIpv4Addr(HostBind) 推导
        # （http.go:60），因此自签证书与 Hosts 中的回环地址是否匹配需单独核对；
        # 本卡 Secure = false，不依赖证书信任链。
        # 后续第 4 段填 UserAgent / Uris / Headers，第 5 段填 Response 后关闭本块。
    }
```
条件：见卡头前提；本段另需 `40080` 在本机空闲，`Secure = false` 只限回环，`KillDate` 必须匹配 `2006-01-02 15:04:05`；`<LISTENER_PORT>` 变化时需同步改 `PortBind` 与 `PortConn`。
检测/噪声：`HostBind:PortBind` 决定本地监听套接字（回环 `127.0.0.1:40080`），可用 netstat/ss 核对；`Name` 影响 logr 目录名与 teamserver 事件广播文本，不直接影响 HTTP 响应头。

### 4. Listeners.Http 请求匹配：UserAgent、Uris、Headers

本段对应 [http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go) 第 119–173 行的三层精确校验，覆盖 `UserAgent`、`Uris`、`Headers` 三个键（`config.go:76-78`）。占位符 `<USER_AGENT>` 与 `<URI>` 分别映射到 `UserAgent` 与 `Uris` 元素；示例值全部使用 `cskf-lab` 自建标识，不复刻真实服务指纹。

```yaotl
# lab.yaotl 第 4/9 段：Listeners.Http 请求匹配（UserAgent / Uris / Headers）
# 承接第 3 段未关闭的 Http { ... } 块；校验顺序见 http.go:93-173：
#   Headers（:119-147）→ RequestURI ∈ Uris（:150-164）→ UserAgent（:167-173）。
# 任一层失败即 h.fake404(ctx) 并返回，不再执行后续校验或 parseAgentRequest。
# 为什么按 Headers → Uris → UserAgent 的顺序记：三层的 WARN 文案各不相同
# （invalid header / invalid request path / invalid user agent），防守方可按首个
# 命中的 WARN 反推探测者改动了哪一层的字段，但只能看到最先失败的那一项。
# 路径陷阱：Uris 比较的是原始 RequestURI（含查询串、大小写敏感、不做路径规范化），
#       末尾斜杠 "/lab/collector/" 与 "/lab/collector" 是两个不同字符串；
#       客户端若自动跟随重定向或在路径后附参数，都会落入 fake404。
# 脱敏提醒：http.go:135 把客户端实际头值拼进 WARN，故这三条头不可放真实令牌，
#       靶场日志归档前需按 D02 第 4.3 节清除原始头值、URI 与 UA。

        # ListenerHTTP.UserAgent（config.go:76, yaotl:"UserAgent,optional"）：
        # 对应占位符 <USER_AGENT>；http.go:167-173 在非空时做逐字节精确比较
        # （h.Config.UserAgent != ctx.Request.UserAgent()），大小写敏感，不支持通配。
        # 使用自建标识而非浏览器 UA，避免误把真实产品 UA 写进靶场配置或误伤日志检索。
        # 改动该值时须同步改动 Demon 构建配置中的 UA，否则所有合法回连都走 fake404。
        UserAgent = "cskf-lab-demon/1.0"

        # ListenerHTTP.Uris（config.go:78, yaotl:"Uris,optional"）：URI 白名单。
        # 对应占位符 <URI>；http.go:150-164 用 ctx.Request.RequestURI == Uri 精确比对，
        # 因此查询串也算在比较范围内；当且仅当列表只有一个空字符串时跳过 URI 检查。
        # 多个元素表示任一匹配即通过；任一不匹配记 WARN 并走 fake404。
        Uris = [
            "/lab/collector/",
        ]

        # ListenerHTTP.Headers（config.go:77, yaotl:"Headers,optional"）：请求头白名单。
        # 每条必须是 "<头名>: <值>"（冒号后恰好一个空格）：http.go:123 用
        # strings.Split(Header, ": ") 切分，缺少 ": " 的条目 len<=1 会被静默跳过，
        # 不会报错也不会生效——这是最常见的静默配置错误。
        # 值比较用 strings.ToLower，大小写不敏感；Connection 与 Accept-Encoding
        # 在 IgnoreHeaders（http.go:121）中，即便写进本列表也不参与校验。
        # 空 Uris 列表或全空元素时，http.go:150 的条件
        # "len(Uris) > 0 && !(len == 1 && Uris[0] == "")" 为假，URI 检查被禁用；
        # 本卡保留一个非空 URI，保证三层校验均处于启用状态便于检测对照。
        Headers = [
            # Accept：示例要求值为 application/json；发送端大小写可不同。
            # 多条 Headers 的校验顺序按列表顺序执行，首个不符即 break 并写 WARN，
            # 因此调整列表顺序会改变日志里首先暴露的头名，不影响最终 404 结果。
            "Accept: application/json",

            # X-Lab-Session：自建会话头，不写真实服务会话 ID 或令牌。
            # http.go:135 在失败时会把客户端实际头值拼进 logger.Warn，
            # 因此靶场调试不得在此或请求中放入真实凭据。
            "X-Lab-Session: cskf-lab",

            # X-Lab-Client：自建客户端标识，与 UserAgent 一同构成精确匹配集合。
            "X-Lab-Client: demo",
        ]
```
条件：见卡头前提；本段另需所有 `Headers` 元素均含 `": "` 分隔符、`<URI>` 与 `<USER_AGENT>` 在客户端构建配置中一致；三层匹配属于「全部通过才放行」，不是任一项命中即放行。
检测/噪声：精确匹配失败产生 HTTP 404、`X-Havoc: true` 固定响应头及 `logger.Warn` 文本行（分别含实际头值、RequestURI 或 UA）；三层都匹配才进入 `parseAgentRequest`，此时响应头切换为第 5 段的 `Response.Headers`。

### 5. Listeners.Http Response.Headers 与可选 Cert/Proxy

本段给出 `Response` 子块（`config.go:83,102-104`）并闭合 `Http` 块。`Response.Headers` 只在三层校验与 `parseAgentRequest` 都成功后由 [http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go) 第 179–184 行写入，与失败分支的 `fake404` 响应头互斥；随后简要说明本卡未启用的 `Cert`、`Proxy` 可选子块。

```yaotl
# lab.yaotl 第 5/9 段：Listeners.Http 的 Response.Headers 与可选子块说明
# 承接第 4 段；本段末尾关闭 Http { ... } 块，第 6 段再开启 Listeners.Smb。

        # Response（config.go:83, yaotl:"Response,block"）→ ListenerHttpResponse.Headers
        # （config.go:103, yaotl:"Headers,optional"）。
        # 写入时机：http.go:179-184，位于 Headers/Uris/UserAgent 三层校验之后、
        #           parseAgentRequest（:186）之前；任一校验失败或解析失败都不会写这些头，
        #           而是由 fake404 写 Server: nginx / Content-Type: text/html / X-Havoc: true。
        # 语法差异：请求 Headers 用 strings.Split(Header, ": ")（:123），
        #           响应 Response.Headers 用 strings.Split(Header, ":")（:180），
        #           hdr[1] 含冒号后的前导空格；HTTP 解析端通常按可选空白忽略它。
        # 截断陷阱：两处都只取切分结果的第 2 段，值内若再出现 ": "（请求头）或
        #           ":"（响应头，例如 URL 的 "https://..."）会被截掉后半段；
        #           本卡示例值均不含第二个冒号，写自定义头时须先核对这一行为。
        # 注意写入顺序：Response.Headers 在 parseAgentRequest 之前设置（:179-184），
        # 但若请求体解析失败，:195 的 fake404 会再设置 Server/Content-Type/X-Havoc；
        # 同名键（如 Content-Type）由 ctx.Header 覆盖，从而切换为 404 响应头组合。
        # 因 Gin 延迟提交状态行，这种「先写 200 头、失败再改 404 头」的最终结果
        # 取决于 fake404 与 Write 的先后，静态核对以最终状态 404 + X-Havoc: true 为准。
        Response {
            Headers = [
                # Content-Type：200 成功分支的示例响应类型；与 fake404 的 text/html 区分。
                "Content-Type: application/json; charset=utf-8",

                # X-Lab-Environment：自建环境标记，便于靶场代理日志区分成功分支与 404 分支。
                # 不写真实服务内部头或真实区域/机房标识。
                "X-Lab-Environment: local",

                # Cache-Control：降低中间缓存改写响应体的可能；不改变路由与校验行为。
                "Cache-Control: no-store",
            ]
        }

        # 可选子块说明（本卡不启用，避免引入真实证书与代理凭据）：
        # - Cert（config.go:82,113-116）：Cert/Key 指向自签 PEM 文件路径，
        #   存在时覆盖 generateCertFiles 的随机证书（teamserver.go:258-276, http.go:235-238）。
        #   若启用 Secure = true 而不配 Cert，http.go:62/68 会以 0644 权限写出
        #   server.crt/server.key 到 logr 监听目录，靶场结束后须删除。
        # - Proxy（config.go:84,106-111）：Host/Port/Username/Password，
        #   本卡不写任何代理口令或上游地址，也不在回环直连场景中启用。
    }
    # Http 子块结束：承接第 3、4、5 段；下一段在 Listeners 内开启 Smb 子块。
```
条件：见卡头前提；本段另需 `Response.Headers` 每条含 `:`；`Secure = false` 时不读取 `Cert` 子块；`Proxy` 未配置表示直连回环监听。
检测/噪声：成功分支的 `Content-Type: application/json; charset=utf-8` 与 `X-Lab-Environment: local` 只出现在三层匹配且报文解析成功的 200 响应上；`fake404` 分支的 `Server: nginx` + `X-Havoc: true` 与之互斥，可按响应头组合区分两种分支。

### 6. Listeners.Smb 块与 External 对照

本段在同属 `Listeners` 的 `Smb` 子块中给出 `Name` 与 `PipeName`，对应 [config.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/profile/config.go) 第 87–95 行 `ListenerSMB` 与 [teamserver.go](../../开源C2框架架构/上游原文/Havoc/teamserver/cmd/server/teamserver.go) 第 289–312 行。`PipeName` 对应占位符 `<SMB_PIPE>`，上游示例值为 `demon_pipe`；SMB 通道不走 `http.go` 的路由与 `fake404`。

```yaotl
# lab.yaotl 第 6/9 段：Listeners.Smb 命名管道配置与 External 对照
# 承接第 3–5 段的 Listeners { ... }，关闭 Http 后开启 Smb 子块，末尾关闭 Listeners。
# ListenerSMB（config.go:87-95）：Name/PipeName 为必填，KillDate/WorkingHours 可选。
# 通道差异：Http 走 http.go 的 Gin 路由与 fake404；Smb 走 ListenerStart 的
#       LISTENER_PIVOT_SMB 分支，监听 Windows 命名管道，不产生 HTTP 状态行与响应头。
#       因此「Headers/Uris/UserAgent 精确匹配失败即 404」仅适用于 Http 监听器，
#       不能把 HTTP 404 判据套到 SMB 管道连接上。
# 归属提示：Windows 命名管道名在 Sysmon 17/18 中通常带前导反斜杠（如 \demon_pipe），
#       而 yaotl 的 PipeName 字段写不带前缀的名字；写检测规则时须注意这一差异。

    Smb {
        # ListenerSMB.Name（config.go:88, yaotl:"Name"）：SMB 监听器名，必填。
        # teamserver.go:301-306 把它与 PipeName 一起装入 handlers.SMBConfig，
        # 供事件广播与监听器管理使用；与 HTTP 监听名 cskf-lab-http 区分开。
        Name = "cskf-lab-smb"

        # ListenerSMB.PipeName（config.go:89, yaotl:"PipeName"）：命名管道名，必填。
        # 对应占位符 <SMB_PIPE>；上游 profiles/http_smb.yaotl:67 示例为 "demon_pipe"，
        # 库内 Sysmon 规则 include_Havoc_C2.xml:5 也以 "\demon_pipe" 为匹配前缀。
        # 本卡保留该示例值以说明检测面，不用于真实部署；改动后须同步核对 Sysmon 规则。
        # 不含路径分隔符与空白，长度受 Windows 管道名约束（本卡限 1–64 字符）。
        PipeName = "demon_pipe"

        # KillDate / WorkingHours 在 config.go:92-94 声明为 optional：
        # 与 HTTP 块一样按 "2006-01-02 15:04:05" 解析 KillDate（teamserver.go:290-299），
        # 格式错误会中止 SMB 监听器装载；本卡留空使用默认 0（不设终止时间）。
    }

    # ListenerExternal（config.go:97-100, yaotl:"External,block"）只有 Name/Endpoint，
    # 用于 ExternalC2 第三方转换场景；本卡不配置，避免把外部服务地址写入靶场配置。
}
# Listeners 块结束：本文件包含 1 个 Http 子块与 1 个 Smb 子块。
# 易错点：SMB 管道的可见性依赖主机侧 Sysmon 17/18（PipeEvent）与 SMB 协议日志；
#         在只抓 HTTP 流量的代理上观察不到 demon_pipe，需与网络侧观测分开布点。
# 命名约束：PipeName 不含 "\\" 与空白，大小写按 Windows 命名管道语义保留；
#         在 Sysmon 规则里写 "\demon_pipe" 时，前导反斜杠是内核对象路径前缀，
#         与 yaotl 中 PipeName 的字面值不是同一个字符串。
# 与 HTTP 的端口关系：Smb 监听器不占用 PortBind（本卡 40080），但它依赖 SMB 端口
#         与文件共享可达性；靶场清理时须分别核对 HTTP 端口与 SMB 监听状态。
```
条件：见卡头前提；本段另需仅在隔离靶场内使用 `demon_pipe` 示例，若启用 SMB 管道须按 Windows 命名管道权限与靶场防火墙核对；`<SMB_PIPE>` 变更需同步检测规则。
检测/噪声：SMB 命名管道创建/连接对应 Windows Sysmon Event ID 17（PipeCreated）与 18（PipeConnected），库内 [include_Havoc_C2.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/17_18_pipe_event/include_Havoc_C2.xml) 以 `\demon_pipe` 为 `begin with` 条件；HTTP 代理不会记录此行为。

### 7. Service 块（可选服务接口）

本段对应 [config.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/profile/config.go) 第 8、28–31 行 `ServiceConfig` 与上游 `http_smb.yaotl:71-75`。`HavocConfig.Service`（`config.go:8`）的标签未带 `optional`，而上游 `havoc.yaotl:22` 与 `http_smb.yaotl:71` 的注释写明「this is optional. if you dont use it you can remove it」；两处口径存在差异，本卡保留该块并留空口令，仅作结构对照，删除该块是否可解码按实际运行版本核对。

```yaotl
# lab.yaotl 第 7/9 段：Service 块（可选服务接口）
# ServiceConfig（config.go:28-31）：Endpoint string（yaotl:"Endpoint"）、
#   Password string（yaotl:"Password"）。上游 profiles/http_smb.yaotl:71-75
#   与 havoc.yaotl:22-26 注释均说明该块可整体删除。
# 卡内只保留键位与空口令，不写真实服务地址、令牌或任何口令字面量。
# 与 Operators 的区别：Service 面向外部服务/集成调用，Operators 面向人工操作员；
# 二者口令都应一次性注入并在靶场结束后轮换，不共用、不进日志与抓包归档。
# 位置说明：本卡顶层块顺序为 Teamserver → Operators → Listeners → Service → Demon，
#           与 config.go:4-9 的结构字段顺序一致；yaotl 解码按块名匹配，
#           块顺序本身不影响解码结果，但保持一致便于逐行对照上游文件。

Service {
    # Endpoint：服务接口路径标识，仅作本地示例，不是 URL 或公网地址。
    # 上游示例为 "service-endpoint"；本卡改用 cskf-lab 前缀以便与靶场资产区分。
    # 若实际启用，须先核对 teamserver 对应服务监听与鉴权逻辑（库内未归档该实现）。
    Endpoint = "cskf-lab-service"

    # Password：对应 ServiceConfig.Password，无 optional 标记但卡内留空。
    # 留空导致静态解码通过、服务认证不可用；真实测试口令在未入库本地文件注入，
    # 且不得与 Operators 账号口令或真实凭据复用，实验结束删除或轮换。
    Password = ""
}
# Service 块结束：本块与 HTTP/SMB 回连面不是同一入口；
#       不要把 Service.Endpoint 当作 Demon 的 Uris 或心跳路径写入规则。
# 易错点：若删除整个 Service 块，须按所运行 Havoc 版本的解码器行为确认是否允许
#         （上游配置注释说可选，但 config.go:8 的标签未带 optional，写卡时按实际版本核对）。
# 与 WebHook 的取舍：HavocConfig.WebHook（config.go:9）同样可整体省略；
#         本卡不配置 WebHook，避免把通知目标、Discord 风格 URL 或回调地址写进靶场配置。
# 检测含义：Service.Endpoint 不是 HTTP 路由命中条件，出现在代理日志中的
#         "cskf-lab-service" 字符串不应与 Listeners.Http.Uris 的 <URI> 混为一谈。
```
条件：见卡头前提；本段另需不把 `Service.Endpoint` 暴露到回环之外，不填任何真实口令；静态解码阶段只要求键存在。
检测/噪声：无 HTTP `/*endpoint` 路由行为，随 teamserver 管理面触发；本卡未启动服务，不编造服务接口的状态码或日志字段。

### 8. Demon 块：Sleep、Jitter、TrustXForwardedFor 与 Injection

本段对应 [config.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/profile/config.go) 第 134–154 行 `Demon`、`ProcessInjectionBlock` 与上游 `http_smb.yaotl:77-87`。`<SLEEP>`、`<JITTER>` 映射到编译期注入的 `Sleep`/`Jitter`；`TrustXForwardedFor` 通过 `teamserver.go:249,375` 与 `dispatch.go:397` 变成 `HTTPConfig.BehindRedir`，决定 `http.go:102-106` 的 `ExternalIP` 来源。

```yaotl
# lab.yaotl 第 8/9 段：Demon 块（Sleep / Jitter / TrustXForwardedFor / Injection）
# Demon（config.go:7, yaotl:"Demon,block"）→ Demon 结构（config.go:139-154）。
# 该块参与 Demon 编译期配置注入（机制与源码拆解.md 第 4.2 节：builder.go:561,635-636），
# 不是 HTTP 请求头；轮询周期由编译进二进制的 Sleep/Jitter 决定。
# 编译期与运行期分界：改 Sleep/Jitter/Injection 后必须重新生成 Demon 才会生效；
#       改 Listeners.Http 的匹配键（UserAgent/Uris/Headers）则只影响 teamserver 侧，
#       已生成的 Demon 若不匹配新键，其请求会全部落入 fake404（HTTP 404）。
# 检测关联：Sleep/Jitter 决定 POST 周期分布，TrustXForwardedFor 决定后端 IP 归属，
#       Injection 决定注入目标进程模板；三者分别落在网络节奏、代理日志与主机遥测上。

Demon {
    # Demon.Sleep（config.go:140, yaotl:"Sleep,optional"）：对应占位符 <SLEEP>。
    # 单位秒；示例 2 与上游 profiles/http_smb.yaotl:78 一致，仅作靶场节奏示例。
    # builder.go:635-636 把 Sleep 与 Jitter 写入 DemonConfig（DemonConfig.AddInt），
    # 因此修改本值后必须重新生成 Demon，已生成的二进制不会随配置热更新。
    # 取值范围 1–86400；实测观察轮询周期至少覆盖数个间隔，避免把抖动误判为失联。
    Sleep = 2

    # Demon.Jitter（config.go:141, yaotl:"Jitter,optional"）：对应占位符 <JITTER>。
    # 单位百分比；示例 15 表示实际间隔约在 Sleep × (1 ± 0.15) 附近波动。
    # D02 统一口径限 0–90（下限保持间隔的 10%），Havoc 构建器另限 0–100；
    # 0 为固定周期，最易被周期检测命中，靶场可用非零值观察间隔分布。
    Jitter = 15

    # Demon.TrustXForwardedFor（config.go:153, yaotl:"TrustXForwardedFor,optional"）：
    # 布尔值，示例 false 表示不信任 X-Forwarded-For。
    # 关键跨块映射：teamserver.go:249,375 与 dispatch.go:397 把它赋给
    #   handlers.HTTPConfig.BehindRedir（handlers/types.go:22）；
    #   http.go:102-106 据此在 BehindRedir=true 时取 X-Forwarded-For 作为 ExternalIP，
    #   否则取 RemoteAddr 的主机部分。它不属于 Listeners.Http 子键。
    # 误开风险：中间无可信反代时，外部客户端可伪造 X-Forwarded-For 污染归属记录。
    TrustXForwardedFor = false

    # ProcessInjectionBlock（config.go:134-137, yaotl:"Injection,block"）：
    # Spawn64/Spawn32 为 64/32 位注入目标进程模板，均标 optional。
    # 仅使用 Windows 系统自带程序路径作结构示例；不替换为第三方软件投毒，
    # 也不在本卡中给出生成或注入 Demon 的步骤。位数须与目标进程一致。
    Injection {
        # Spawn64：x64 模板路径；上游 havoc.yaotl:35 与 http_smb.yaotl:84 分别用
        #   notepad.exe / Werfault.exe，本卡只保留系统路径形式作字段对照。
        # 注意：路径字符串里的反斜杠在 yaotl 中需写成双反斜杠转义。
        Spawn64 = "C:\\Windows\\System32\\notepad.exe"

        # Spawn32：x86 模板路径；对应 SysWOW64 下的 32 位系统程序。
        # 与 Spawn64 分开配置是因为 32/64 位进程不能互相加载对应位数的镜像。
        Spawn32 = "C:\\Windows\\SysWOW64\\notepad.exe"
    }

    # TrustXForwardedFor 的判读要点：开启后 ExternalIP 完全取自客户端可提交的
    #   X-Forwarded-For（http.go:102-106），不校验证链与可信代理跳数；
    #   仅在 teamserver 前面有受控反代且反代会覆盖该头时才可设 true。
    #   关闭时取 RemoteAddr 主机部分，注意此处用 strings.Split(ctx.Request.RemoteAddr, ":")[0]，
    #   对 IPv6 字面量地址不适用，靶场统一使用 IPv4 回环。
    # Demon 块其余可选键（config.go:142-151）：IndirectSyscall、StackDuplication、
    #   SleepTechnique、ProxyLoading、AmsiEtwPatching、DotNetNamePipe、Binary，
    #   以及 Binary.Header/ReplaceStrings-*；本卡不配置，不在未核对语法时扩展骨架。
}
# Demon 块结束：该文件顶层块依次为 Teamserver、Operators、Listeners、Service、Demon。
# 检测关联：Sleep/Jitter 决定空轮询（NOJOB）的时间分布；Injection.Spawn* 关联
#           Sysmon 1（ProcessCreate）与 8（CreateRemoteThread）等主机遥测，
#           具体字段与规则名写卡时回填。
```
条件：见卡头前提；本段另需 `<SLEEP>`/`<JITTER>` 在 D02 范围（1–86400 秒、0–90%），`TrustXForwardedFor` 仅在可信反代后改为 `true`，`Spawn64`/`Spawn32` 只作结构示例且不在本卡执行注入。
检测/噪声：`Sleep`/`Jitter` 在网络侧表现为 `POST <URI>` 的周期与抖动（无任务时返回显式 `NOJOB`），是节奏类检测的依据；`TrustXForwardedFor = true` 时，反代与后端日志中的来源 IP 取 `X-Forwarded-For`，归属判读须同时核对代理配置；本卡未生成 Demon，不产生进程创建事件。

### 9. 路由与校验顺序的配置侧对照注释

本段只追加注释，不引入新的顶层块，用于把 `lab.yaotl` 中的匹配键与 [http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go) 的分支一一对应，便于对照排查与写检测规则。拼合后文件在语法上仍以第 8 段 `Demon` 块结束，本段注释不影响 yaotl 解码。

```yaotl
# lab.yaotl 第 9/9 段：路由与校验顺序的配置侧对照注释（仅注释，无新块）
# ---------------------------------------------------------------------------
# http.go:203-213 路由注册：
#   h.GinEngine.POST("/*endpoint", h.request)
#   h.GinEngine.GET("/*endpoint", h.fake404)
#   即 POST 任意路径进入 request 三层校验；GET 任意路径一律 fake404。
#
# http.go:93-201 request 的顺序与配置键对照（任一失败即 h.fake404(ctx); return）：
#   1) :97-100  io.ReadAll(ctx.Request.Body) 读取请求体，读错仅 Debug 记录。
#   2) :102-106 ExternalIP 来源：BehindRedir（= Demon.TrustXForwardedFor）为真
#              取 X-Forwarded-For；否则取 RemoteAddr 以 ":" 切分后的主机部分。
#   3) :119-147 Config.Headers 逐条比对（忽略 Connection、Accept-Encoding，
#              值 toLower 比较；缺少 ": " 的条目被静默跳过）→ 失败 WARN 头名与实际值。
#   4) :150-164 ctx.Request.RequestURI 与 Config.Uris 精确相等（单元素空串禁用该检查）
#               → 失败 WARN invalid request path。
#   5) :167-173 Config.UserAgent 与 Request.UserAgent() 逐字节相等 → 失败 WARN UA。
#   6) :179-184 写 Response.Headers（在 parseAgentRequest 之前，但仅本分支可达）。
#   7) :186-197 parseAgentRequest 成功写响应；失败 WARN "failed to parse agent request"
#              并走 fake404；写响应出错也走 fake404。
#   8) :199     ctx.AbortWithStatus(http.StatusOK)。
#
# http.go:80-91 fake404 固定指纹：
#   状态 404；读 "teamserver/pkg/handlers/404.html"；
#   Server: nginx / Content-Type: text/html / X-Havoc: true；写 HTML 体。
#   文件读取失败时记 Debug 并 return，无响应体。
#
# 本地核对顺序（不启动服务）：
#   1) 按 1–9 段顺序拼合为 lab.yaotl，去掉各段首行段标注注释；
#      拼合时不要改动 # 注释与缩进：yaotl 注释以行首 # 起效，缩进仅为可读性，
#      但块嵌套关系（Teamserver/Build、Listeners/Http/Response、Listeners/Smb、
#      Operators/user、Demon/Injection）必须与括号配对一致。
#   2) 用 jq/Python 校验 cskf.json 的 6 个键，确认端口、URI、UA、Sleep、Jitter、
#      SMB 管道名与下方 yaotl 的示例值语义一致；
#   3) 逐块对照 config.go 的 yaotl 标签和 http.go 的校验顺序，重点核对
#      "Headers" 的 ": " 分隔符、"Response.Headers" 的 ":" 分隔符与 KillDate 格式；
#   4) 靶场实测另按授权流程采集代理响应头、GET/POST 方法差异与 teamserver 文本日志，
#      按 D02 第 4.3 节脱敏后存入受控交接位置，不把原始含头值日志写进本卡。
# 复查顺序（排障时）：先看响应头是否含 X-Havoc: true，再按方法区分 GET/POST，
#       再看服务端 WARN 属于哪一层，最后核对 yaotl 对应键与 Demon 构建参数是否同步。
# ---------------------------------------------------------------------------
```
条件：见卡头前提；本段为纯注释，不改变拼合后的 `lab.yaotl` 配置语义；本地核对不监听端口、不生成 Demon。
检测/噪声：无独立行为，随主流程（第 1–8 段配置装载与 HTTP 分支）触发；本段注释中出现的 `X-Havoc: true` 与 `404.html` 须在靶场代理或 TLS 终止点实测确认，不把注释当作采集结果。

## 预期行为与失败分支

下表按 `lab.yaotl` 拼合后的配置给出预期分支；HTTP 行为来自 [http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go) 静态阅读，未实机运行。退出码 `0`–`4` 与 `E_*` 短码只适用于本卡 `校验：` 行的本地只读校验，不代表 Havoc teamserver 的进程退出码。

| 情况 | 预期行为 | 退出码 / 短码（本地校验） | 依据或观测 |
| --- | --- | --- | --- |
| 9 段按序拼合，去掉段标注注释，JSON 示例合法 | 得到含 `Teamserver`/`Operators`/`Listeners`/`Service`/`Demon` 五个顶层块的完整 `lab.yaotl`；`jq -e . cskf.json` 与 Python 字段断言通过 | 0 / `E_OK` | `config.go:3-10`、`config.go:57-95,139-154` |
| `POST /lab/collector/`，`User-Agent: cskf-lab-demon/1.0`，含全部三条 `Headers`，请求体可被 `parseAgentRequest` 解析 | 三层校验通过，写 `Response.Headers` 与 agent 响应体，`ctx.AbortWithStatus(http.StatusOK)` | —（teamserver 原生路径，不用 D02 退出码） | `http.go:179-200` |
| `POST` 但 `Headers` 任一条不符（除 `Connection`/`Accept-Encoding`） | 进入 `fake404`，HTTP 404 + `Server: nginx`、`Content-Type: text/html`、`X-Havoc: true` + `404.html`；记 `got a request with an invalid header: <头名>: <实际值>` | — | `http.go:119-147` |
| `POST` 但 `RequestURI` 与 `Uris` 不精确相等（含多带查询串） | `fake404`，404 + 固定指纹；记 `got a request with an invalid request path: <RequestURI>` | — | `http.go:150-164` |
| `POST` 但 `UserAgent` 与配置串不逐字节相等 | `fake404`，404 + 固定指纹；记 `got a request with an invalid user agent: <UA>` | — | `http.go:167-173` |
| 三层匹配通过但 `parseAgentRequest` 失败，或响应体写出失败 | `fake404`，404 + 固定指纹；记 `failed to parse agent request` 或 Debug `Failed to write to request: ...` | — | `http.go:186-197` |
| `GET` 任意路径（即使路径、UA、头完全匹配） | 直接 `fake404`，404 + 固定指纹；不执行 `request` 的三层 WARN 日志 | — | `http.go:212` |
| `Headers` 条目写成 `Accept:application/json`（少空格） | `strings.Split(Header, ": ")` 得到单元素，条目被静默跳过而不校验；不报错 | — | `http.go:123-124` |
| `Uris = [""]`（单元素空串） | 跳过 URI 精确匹配，仅剩 `Headers` 与 `UserAgent` 校验；本卡不使用该形态 | — | `http.go:150` |
| 工作目录缺少 `teamserver/pkg/handlers/404.html` | `fake404` 记 Debug `Could not read fake 404 page: ...` 并 `return`，无 HTML 体；状态码已置 404，响应头是否完整写出随 Gin 提交时机而定 | — | `http.go:80-91` |
| `Demon.TrustXForwardedFor = true` | `teamserver.go:249,375` 把 `HTTPConfig.BehindRedir` 置真，`http.go:102-106` 取 `X-Forwarded-For` 作为 `ExternalIP`；缺省头则为空串 | — | `teamserver.go:249,375`、`dispatch.go:397` |
| `KillDate` 不符合 `2006-01-02 15:04:05` | `teamserver.go:230-235` 记 `Failed to parse the kill date: ...` 并 `return`，该批监听器不装载 | — | `teamserver.go:230-239` |
| `Secure = true` 且 `Cert` 未配置 | `generateCertFiles()` 生成自签 `server.crt`/`server.key`（`0644`）并 `ListenAndServeTLS`；生成失败记 ERROR 且 `h.Active` 不为真 | — | `http.go:32-77,215-253` |
| `HostBind:PortBind` 已被占用 | `ListenAndServe`/`ListenAndServeTLS` 返回非 `ErrServerClosed` 错误，记 ERROR，置 `h.Active = false` 并广播监听错误 | — | `http.go:240-249,267-273` |
| `Operators`/`Service` 口令留空 | yaotl 解码通过（键存在）；实际认证无法通过，需未入库本地注入测试口令 | — | `config.go:42-49,28-31` |
| JSON 语法错误、BOM、非 UTF-8、顶层非对象 | 文件层拒绝 | 3 / `E_JSON` | D02 第 3.2、5.2 节 |
| `listener_port` 越界、`uri` 不以 `/` 开头、`jitter` 越界、`smb_pipe` 含 `/`、显式校验文件不存在 | 参数/取值校验失败 | 1 / `E_ARG` | D02 第 5.2 节 |
| 字段类型不符、yaotl 括号/引号不配对、块名或必需键缺失 | 结构校验失败 | 3 / `E_VERIFY` | D02 第 5.2 节；`config.go` 标签 |
| 读取校验文件被拒 | 权限错误 | 4 / `E_PERM` | D02 第 5.1 节 |
| 靶场 `curl` 探测回环监听连接被拒 | 网络错误（不返回 0） | 2 / `E_NET` | D02 第 5.1 节；本卡未执行 |

本地拼合与静态核对步骤（不启动服务、不执行主动探测）：

1. 从「代码单元」第 1 段到第 9 段依次复制 yaotl 代码块，删除各块首行 `# lab.yaotl 第 n/9 段：...` 段标注注释，拼成单个 `lab.yaotl`；第 1–5 段共同闭合 `Teamserver`、`Operators`、`Http`，第 6 段闭合 `Listeners`，第 7 段闭合 `Service`，第 8 段闭合 `Demon`，第 9 段仅含注释。
2. 核对括号与引号配对：5 个顶层块各有一对 `{`/`}`；`Listeners` 内含 `Http`（嵌套 `Response`）与 `Smb`；`Teamserver` 内含 `Build`，`Demon` 内含 `Injection`；`Operators` 内含两个 `user "标签"` 子块。
3. 逐行对照上文「配置键到 Go 字段与生效位置对照」表，确认块名、键名与 `config.go` 的 `yaotl` 标签一致，尤其是 `Headers` 每条含 `": "`、`Response.Headers` 每条含 `:`、`KillDate` 格式匹配 `2006-01-02 15:04:05`。
4. 运行 `校验：` 行核对 `cskf.json` 合法性与 6 个取值约束，再按「四层注入与 yaotl 键的对照口径」确认 JSON 与 yaotl 示例值语义一致；如要实测 HTTP 分支，另在隔离靶场按授权流程启动服务并采集代理响应头，证据留在受控位置，不写回本卡。

## 对应检测观测

以下观测点按 [开源C2框架架构/检测映射](../../开源C2框架架构/检测映射.md) 第 1、2.3、2.5、2.6、3.2 节、[机制与源码拆解](../../开源C2框架架构/机制与源码拆解.md) 第 3.2、4.2、5.2 节与 [网络检测与协议日志/检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 第 1、2 节整理；本卡为 `文档核对`，未在实机采集事件，规则名与阈值**写卡时回填**。

- **固定 `fake404` 响应头与页面（强指纹）**：`http.go:80-91` 在 404 分支写 `Server: nginx`、`Content-Type: text/html`、`X-Havoc: true` 与相对路径 `teamserver/pkg/handlers/404.html` 的内容。`X-Havoc: true` 与 404 状态组合是 Havoc 固定特征（[检测映射](../../开源C2框架架构/检测映射.md) 第 1、2.6、3.2 节）；正常 nginx 404 不会带 `X-Havoc` 头。代理访问日志、Zeek `http.log` 或 Suricata `eve.json` 中能读响应头的观测点可直接检索，建议在隔离靶场先用自建服务采基线再定阈值。盲区：`Secure = true` 时未做 TLS 终止的被动抓包看不到响应头；改写或重编译上游可去掉该头。
- **UA / URI / 头集合精确匹配失败即 404**：按第 4 段配置，`Headers`、`RequestURI`、`UserAgent` 三层是「全部通过才进入 `parseAgentRequest`」；任一项偏差都返回同一个 `fake404` 页与同一组响应头（[http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go) 第 119–173 行）。因此防守方在代理侧看到「同一路径/UA 的 POST 大量返回带 `X-Havoc: true` 的 404」，比单独一条 404 更有判别力；该行为也与普通 Web 应用「未知路径 404、已知路径 200」的响应头分布不同。注意 `fake404` 不是「端口不存在」，而是「服务端存在但未通过匹配」。
- **`POST` 与 `GET` 行为差异**：`http.go:211-212` 把 `POST /*endpoint` 指向 `request`，把 `GET /*endpoint` 一律指向 `fake404`。即使 GET 请求带与 `lab.yaotl` 完全一致的 `UserAgent`、`Uris` 与 `Headers`，也只会得到 404 且**不会**产生 `request` 内的 `logger.Warn` 行；而 POST 的匹配失败会分别留下 `invalid header`、`invalid request path`、`invalid user agent` 或 `failed to parse agent request` 文本日志。把代理侧方法分布与服务端 WARN 文本对照，可区分「探测流量」与「匹配失败的真实协议流量」。
- **成功分支的响应头切换**：三层匹配与报文解析成功时，`Response.Headers`（本卡示例 `Content-Type: application/json; charset=utf-8`、`X-Lab-Environment: local`、`Cache-Control: no-store`）取代 `fake404` 的 `Server: nginx` + `X-Havoc: true`，状态为 200。成功与失败两组头的互斥性给出了「同一监听端口上的双态指纹」；上游 `profiles/http_smb.yaotl` 自定义了大量业务伪装响应头，实际部署时以目标 yaotl 为准，不能把本卡示例头当固定检测条件。
- **teamserver 文本日志与 `BehindRedir` 归属**：匹配失败时 `logger.Warn` 输出 `got a request with an invalid header: <头名>: <实际值>`、`got a request with an invalid request path: <RequestURI>`、`got a request with an invalid user agent: <UA>`、`failed to parse agent request`（`http.go:144,160,169,194`），这些是文本行，不是 D02 JSON Lines，且前三条含客户端原始输入，归档前须脱敏。`Demon.TrustXForwardedFor` 映射为 `BehindRedir` 后（[teamserver.go](../../开源C2框架架构/上游原文/Havoc/teamserver/cmd/server/teamserver.go) 第 249、375 行；[dispatch.go](../../开源C2框架架构/上游原文/Havoc/teamserver/cmd/server/dispatch.go) 第 397 行），`http.go:102-106` 取 `X-Forwarded-For` 作为 `ExternalIP`；溯源时应核对前置反代是否覆盖该头，避免把伪造值当真实来源。
- **SMB 命名管道**：`Listeners.Smb.PipeName = "demon_pipe"` 对应 Windows Sysmon Event ID 17（PipeCreated）与 18（PipeConnected）；库内 [include_Havoc_C2.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/17_18_pipe_event/include_Havoc_C2.xml) 以 `<PipeName condition="begin with">\demon_pipe</PipeName>` 覆盖该名称。管道名可改，规则应结合进程父子关系与 `Image`/`CommandLine` 使用，见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Windows 审计与 Sysmon 检测映射](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)；SMB3 加密或改名会削弱仅靠管道名的检测。
- **编译期参数与节奏**：`Demon.Sleep`/`Jitter` 编译进二进制（[机制与源码拆解](../../开源C2框架架构/机制与源码拆解.md) 第 4.2 节 `builder.go:561,635-636`），与 POST 周期及空轮询显式 `NOJOB` 对应（[检测映射](../../开源C2框架架构/检测映射.md) 第 2.3、2.5 节）；明文 HTTP 或 TLS 终止后可观察请求体前 12 字节 `Size(int32) + MagicValue(int32) + AgentID(int32)` 与 `MagicValue = 0xDEADBEEF`（小端 `EF BE AD DE`），以及 4 字节 `COMMAND_GET_JOB`/`COMMAND_NOJOB`。构建侧可见 `gcc`/`nasm` 命令行含 `-nostdlib`、`-mwindows`、`-e WinMain`、`-D CONFIG_BYTES=`、`nasm -f win64/win32`（[检测映射](../../开源C2框架架构/检测映射.md) 第 3.2 节）；`Injection.Spawn64`/`Spawn32` 关联 Sysmon 1/8/10 等主机事件，具体字段与规则名**写卡时回填**。
- **Zeek / Suricata 字段入口**：Zeek `http.log` 关注 `method`、`uri`、`host`、`user_agent`、`status_code`、`request_body_len`、`response_body_len`；Suricata `eve.json` 关注 `http.uri`、`http.user_agent`、`http.stat_code`、`http.response_header` 与 `http.request_body`，字段可用性取决于部署版本与是否开启响应头记录（[网络检测与协议日志/检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 第 1、2 节、[Suricata 流量检测](../../../../检测响应/Suricata流量检测/README.md)）。Sigma/YARA 规则目录与查询入口见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。
- **ATT&CK 回填**：`T1071.001` Application Layer Protocol: Web Protocols（Command and Control，<https://attack.mitre.org/techniques/T1071/001/>）对应 `Listeners.Http` 的应用层 HTTP 通道；SMB 命名管道另可参照 `T1071`/`T1021.002` 相关观测，本卡只回填已核对的 `T1071.001`，其余编号与库内该卡专属检测规则条目**写卡时回填**。

### 响应头与请求字段速查

按 `lab.yaotl` 与 `http.go` 整理的字段表，供短上下文检索时直接对照代理日志与服务端 WARN（示例值仅属本卡靶场配置，真实部署按目标 yaotl 替换）：

| 方向 | 字段 | 分支 | 取值与来源 |
| --- | --- | --- | --- |
| 请求 | `User-Agent` | `POST` 三层校验 | `cskf-lab-demon/1.0`（`<USER_AGENT>`，`http.go:167-173` 精确比较） |
| 请求 | `Accept` / `X-Lab-Session` / `X-Lab-Client` | `POST` 三层校验 | `application/json` / `cskf-lab` / `demo`（`http.go:119-147`，值小写比较） |
| 请求 | `RequestURI` | `POST` 三层校验 | `/lab/collector/`（`<URI>`，`http.go:150-164` 精确比较） |
| 请求 | `X-Forwarded-For` | `ExternalIP` 归属 | 仅 `TrustXForwardedFor = true` 时读取（`http.go:102-106`）；本卡为 `false` |
| 响应 | 状态行 | 全部失败分支与全部 `GET` | `404 Not Found`（`http.go:81`、`http.go:212`） |
| 响应 | `Server` | `fake404` | `nginx`（`http.go:87`，伪装头） |
| 响应 | `Content-Type` | `fake404` | `text/html`（`http.go:88`，随 `404.html` 页面） |
| 响应 | `X-Havoc` | `fake404` | `true`（`http.go:89`，强指纹） |
| 响应 | `Content-Type` / `X-Lab-Environment` / `Cache-Control` | 成功分支 | `application/json; charset=utf-8` / `local` / `no-store`（`Response.Headers`，`http.go:179-184`） |
| 响应 | 状态行 | 成功分支 | `200 OK`（`ctx.AbortWithStatus(http.StatusOK)`，`http.go:199`） |
| 服务端日志 | `msg` | 各失败层 | `got a request with an invalid header: ...` / `... invalid request path: ...` / `... invalid user agent: ...` / `failed to parse agent request` |

### 与库内检测资料及自建规则的衔接

- **Sigma / YARA / Suricata 方向**：[开源C2框架架构/检测映射](../../开源C2框架架构/检测映射.md) 第 3.1–3.3 节给出方向而不提供成品规则：YARA 侧关注 `CONFIG_BYTES` 对应字节数组、`0xDEADBEEF` 魔数与小端 `Sleep`/`Jitter` 常量对（受编译器与 profile 影响，偏移会变）；Sigma 侧关注 `gcc`/`x86_64-w64-mingw32-gcc` 命令行同时含 `-nostdlib`、`-mwindows`、`-e WinMain`、`-D CONFIG_BYTES=` 以及 `nasm -f win64/win32`；Suricata 侧在明文 HTTP 或 TLS 终止后关注请求体前 4 字节 `EF BE AD DE`（`0xDEADBEEF` 小端），TLS 内部不可见。规则入口与目录见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)、[Suricata 流量检测](../../../../检测响应/Suricata流量检测/README.md)。
- **规则落地前提**：响应头类规则要求代理日志或传感器记录响应头（部分 Zeek/Suricata 默认配置只记请求头，需先核对）；构建命令类规则要求服务端主机有进程创建命令行审计；管道名类规则要求主机部署 Sysmon 17/18 并确认 `\demon_pipe` 未被业务占用。本卡未编写成品规则，规则名、阈值与误报率**写卡时回填**，先在隔离靶场采基线再启用。
- **多信号关联主键**：按 [网络检测与协议日志/检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 第 2 节，用 `community_id` 关联 Suricata 与 Zeek，用五元组加 UTC 时间窗把 404/200 响应关联到 Sysmon Event ID 3（`NetworkConnect`）或 Windows Security 5156，以定位发起请求的具体进程；不要把 404 次数直接等同于一棵会话树。

### 判读流程与误报面

1. **先看响应头组合，再看状态码**。在能读服务端响应头的代理访问日志或 TLS 终止点上，按 `status_code = 404` 且响应头同时含 `X-Havoc: true`、`Server: nginx`、`Content-Type: text/html` 筛选；单条 404 不足以定性，需确认固定 404 页内容在多请求间一致。
2. **按方法拆分**。同源同端口上 `GET` 一律返回 `fake404`，而 `POST` 存在三层精确校验与 `parseAgentRequest` 成功分支；若代理日志显示某路径的 `GET` 全部 404、`POST` 中少量 200 且响应头切换为 `Response.Headers`，更符合本卡所述 `http.go` 路由形态，而非静态资源 404。
3. **关联服务端 WARN 文案**。`invalid header` / `invalid request path` / `invalid user agent` / `failed to parse agent request` 分别对应不同失败层；日志含客户端原始头值、URI 与 UA，关联时按时间与来源 IP 对齐，归档前脱敏。若只配置 `X-Havoc: true` 检测而未采集 WARN，无法区分「探测包」与「配置失配的真实回连」。
4. **补齐主机与节奏信号**。网络侧按 `<SLEEP>`/`<JITTER>` 观察 `POST <URI>` 周期；主机侧按 Sysmon 1/8/10/17/18 关联注入目标进程与 `\demon_pipe`；构建侧按 gcc/nasm 命令行补充。多信号同时间戳出现时判据更强，单一信号（尤其是 UA 或管道名）可改名规避。
5. **误报与盲区**：`Server: nginx` 是常见头，必须与 `X-Havoc: true` 组合；固定 `X-Havoc: true` 可被上游 fork 改写或删除，`Secure = true` 且无 TLS 终止时响应头不可见；`demon_pipe` 是上游示例名，改 `<SMB_PIPE>` 后仅依赖管道名的规则失效；`Sleep = 0` 或固定周期与正常监控心跳存在重叠，须结合请求体魔数与响应头判读。所有阈值与规则名在靶场采集基线后**写卡时回填**，不把本卡静态推导写成实测命中率。

## 清理与回滚

本卡只做静态阅读与本地只读校验，未改动系统；下列步骤用于隔离靶场实际装载 `lab.yaotl` 后的清理与复验。

- **停止与监听核对**：在运行 teamserver 的终端停止自己启动的进程；按进程列表确认仅结束本次测试进程，不对宿主机做宽泛 `pkill`。核对 `40056`（管理面）与 `<LISTENER_PORT>`（本卡示例 `40080`）不再监听（如 `ss -lnt | grep -E ':(40056|40080)\b'` 无输出）；若曾启用 445/SMB 监听，同样确认已释放。
- **删除临时配置与生成物**：删除靶场目录中拼合后的 `lab.yaotl`、仅用于校验的 `cskf.json` 与临时日志；若曾设 `Secure = true` 且未配置 `Cert`，按 `http.go:46-72` 的目录规则删除生成的 `server.crt`/`server.key`（位于 logr 监听路径下），不删除仓库归档的 `teamserver/pkg/handlers/404.html` 与上游原文。
- **凭据与环境恢复**：删除所有未入库的测试口令文件（含 `Operators`、`Service` 注入值），轮换任何曾用于靶场的测试口令；清除临时设置的 `CSKF_LISTENER_PORT`、`CSKF_USER_AGENT`、`CSKF_URI`、`CSKF_SLEEP`、`CSKF_JITTER`、`CSKF_SMB_PIPE`（Bash `unset ...`，PowerShell `Remove-Item Env:CSKF_*`），在新会话确认不再存在。
- **网络与主机规则回滚**：删除靶场为 `40056`/`40080` 添加的防火墙放行、端口转发或本地反代规则；如为采集 `X-Havoc: true` 临时启用代理/Zeek/Suricata/Sysmon 配置，用部署前备份恢复并停止自建采集会话，删除含原始头值的抓包与调试日志（或按 D02 第 4.3 节脱敏后归档到受控位置）。
- **复验**：临时配置文件、生成证书与注入口令文件均不存在；上述端口未监听；`CSKF_*` 环境变量为空；检测采集配置与测试前一致；仓库中只保留本卡 Markdown，无二进制、日志、证书与含真实凭据的配置残留。

| 复验项 | 核对方法 | 通过标准 |
| --- | --- | --- |
| 管理面与监听面端口 | `ss -lnt`（或 `netstat -an`）按 `40056`、`40080` 过滤 | 两者均无本卡测试进程监听 |
| 临时配置与生成证书 | 检查靶场目录与 logr 监听目录 | `lab.yaotl`、`cskf.json`、`server.crt`、`server.key` 已删除 |
| 注入口令 | 检查本地未入库目录与进程环境 | 测试口令文件已删除或轮换，`CSKF_*` 环境变量为空 |
| 检测采集配置 | 与部署前备份比对代理/Sysmon/Zeek 配置 | 规则与采集会话恢复原状，临时抓包与含头值日志已清理 |
| 仓库状态 | 检查目标 `代码卡/framework/` 目录 | 只含本卡 Markdown，无二进制、私钥、日志与真实地址 |



## 来源与许可

### 库内文件

- 约定与规范：[数据契约](../../../../../项目文档/数据契约.md)「代码卡」、[写作规范](../../../../../项目文档/写作规范.md)、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与错误短码）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-94 需求行）。
- 机制与检测：[机制与源码拆解](../../开源C2框架架构/机制与源码拆解.md) 第 3.2、4.2、5.2 节、[开源C2框架架构/检测映射](../../开源C2框架架构/检测映射.md) 第 1、2.3–2.6、3.1–3.3 节、[网络检测与协议日志/检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md) 第 1、2 节、[Windows审计与Sysmon/检测映射](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)。
- 上游归档（固定提交 `c84f7755a8b1c0f737576bdd3a0e982a296012f1`）：[上游原文/README.md](../../开源C2框架架构/上游原文/README.md)、[上游原文/SHA256SUMS.txt](../../开源C2框架架构/上游原文/SHA256SUMS.txt)、[LICENSE](../../开源C2框架架构/上游原文/Havoc/LICENSE)、[havoc.yaotl](../../开源C2框架架构/上游原文/Havoc/profiles/havoc.yaotl)、[http_smb.yaotl](../../开源C2框架架构/上游原文/Havoc/profiles/http_smb.yaotl)、[config.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/profile/config.go)、[profile.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/profile/profile.go)、[http.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/http.go)、[handlers/types.go](../../开源C2框架架构/上游原文/Havoc/teamserver/pkg/handlers/types.go)、[teamserver.go](../../开源C2框架架构/上游原文/Havoc/teamserver/cmd/server/teamserver.go)、[dispatch.go](../../开源C2框架架构/上游原文/Havoc/teamserver/cmd/server/dispatch.go)、[include_Havoc_C2.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/17_18_pipe_event/include_Havoc_C2.xml)。行号均相对上述归档文件；归档目录声明未编译、未运行任何组件。

### 官方出处（核对日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 / 用途 | 许可 |
| --- | --- | --- | --- | --- |
| Havoc 上游仓库（仅作出处，卡内未复制其源码） | HavocFramework | <https://github.com/HavocFramework/Havoc> | 库内固定提交 `c84f7755a8b1c0f737576bdd3a0e982a296012f1`； GPL-3.0 | GPL-3.0 |
| MITRE ATT&CK：T1071.001 Application Layer Protocol: Web Protocols | The MITRE Corporation | <https://attack.mitre.org/techniques/T1071/001/> | Command and Control 战术，HTTP 应用层协议编号核对 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| RFC 9110：HTTP Semantics | IETF | <https://www.rfc-editor.org/rfc/rfc9110> | 404 Not Found 与响应头字段语义核对（STD 97，2022-06） | IETF Trust 文档许可 |

### 许可

本卡文字与 `lab.yaotl` 靶场配置骨架为项目原创补写内容，采用 MIT 许可；上游 Havoc 源码与 `profiles/*.yaotl` 版权归 HavocFramework 及各自贡献者，按 GPL-3.0 仅作静态阅读与自用构建依据，卡内未复制其文件字节，二次分发或衍生须遵守 GPL-3.0 并提供对应源码与声明。文中引用的工具名、字段名、事件编号、ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注。卡内示例地址、端口、账号标签、URI、UA、管道名与日期均为虚构或本地回环值，不含真实域名、公网 IP、口令、令牌、证书与密钥。

取得日期：2026-12-23。

