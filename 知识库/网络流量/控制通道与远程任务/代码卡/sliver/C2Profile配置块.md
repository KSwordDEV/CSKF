# Sliver C2 Profile 配置块（R-C2X-78）
语言/运行时：Go 1.21+（本卡辅助单元仅用标准库且语法兼容 Go 1.21；D02 Go 基线为 1.22+；上游 Sliver 固定提交 `go.mod` 声明 `go 1.27.3`），Sliver 服务端/操作端配置；配置格式：YAML（`server.yaml` 与 `JobConfig` 键名）、JSON（HTTP C2 profile 导出/导入与 `cskf.json`）、`generate` 命令 flag ｜ 平台与架构：Linux/Windows（上游服务端与客户端；辅助单元跨平台且只绑定 `127.0.0.1` 回环临时端口） ｜ 依赖与版本：辅助单元零第三方模块（Go 标准库）；上游 Sliver 固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（GPL-3.0） ｜ 前提与权限：仅本机或授权隔离靶场离线使用，只填回环地址、`.test` 保留域名与自签测试证书，不填真实域名、公网 IP、真实证书或令牌；普通用户权限即可（不启动 Sliver、不绑 1024 以下端口、不申请 ACME） ｜ 动作：离线复现 HTTP C2 profile 校验/coercion/导入导出与 `default` 回退状态机、`JobConfig` YAML 片段、六类 C2 `generate` 解析计划、URI/nonce/响应头/JARM 与心跳抖动模拟及可选回环探针，并输出 D02 JSONL 日志 ｜ 占位符：`<C2_HOST>`、`<HTTP_PORT>`、`<PROFILE_NAME>`、`<USER_AGENT>`、`<BEACON_INTERVAL>`、`<JITTER>`，另用 D02 `<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡供离线部署与短上下文查询核对 Sliver HTTP C2 Profile（HTTP C2 配置档案）从生成、校验、导入导出、数据库保存到 `generate` 消费与监听器运行的完整链路，区分 **profile 导出 JSON**、**`server.yaml` 服务端 YAML**、**`JobConfig` 任务键名**、**操作端 `*.cfg` JSON** 与 **`generate` flag** 五种容易混淆的配置载体，并给出可在隔离环境独立构建的纯标准库 Go 辅助单元 `c2profile_lab.go`。

- 上游依据为固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（见 [go.mod](../../Sliver源码架构/上游原文/sliver/go.mod)、[LICENSE](../../Sliver/LICENSE)），库内取得日期 2026-12-20；背景阅读见 [Sliver架构与C2配置拆解](../../Sliver架构与C2配置拆解.md)、[源码对照与部署](源码对照与部署.md)、[HTTP会话与信封](HTTP会话与信封.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。
- 本卡辅助程序**不连接 Sliver RPC、不启动 Sliver teamserver、不生成真实 implant、不操作 `sliver.db`、不写证书与私钥**；除可选 `--probe` 绑定 `127.0.0.1` 临时端口外全部为纯内存计算。上游“文档说法”与固定提交源码不一致处以源码为准，并逐项标出未归档部分。

## 调用链关键约定与易错点

下表给出清单要求的调用链落点；行号以固定提交归档文件为准，`rpc-c2profile.go`、`rpc-generate.go`、`rpc-beacons.go` 等路径属于 `Sliver源码架构/上游原文/` 快照。

| 环节 | 文件与函数/结构 | 核对结论 |
| --- | --- | --- |
| 默认 profile 初始化 | [server/c2/c2profile.go](../../Sliver/server/c2/c2profile.go) `SetupDefaultC2Profiles`（第 30–46 行） | 按名 `default` 查库，不存在或 `Name==""` 时生成并保存；**不覆盖已有 `default`**，不调用 `CheckHTTPC2ConfigErrors`；查库/存库报错即 `os.Exit(-1)` |
| 校验与默认值 | [server/configs/http-c2.go](../../Sliver/server/configs/http-c2.go) `CheckHTTPC2ConfigErrors`（36–43）、`checkHTTPC2Config`（59–68）、`checkServerConfig`（90–95）、`checkImplantConfig`（97–139）、`GenerateDefaultHTTPC2Config`（141–194） | 先 coercion header 概率，再查 `cookies` ≥1，再收敛 implant min/max 并查 `extensions` 与 UA 反引号；默认 `ChromeBaseVersion=106`（文档写 100，源码为准） |
| 导出 JSON 结构 | [client/assets/c2profiles.go](../../Sliver/client/assets/c2profiles.go) `HTTPC2Config` 等 | 顶层只有 `implant_config`、`server_config`，**无 `name`**；字段 tag 全部无 `omitempty` |
| 客户端导入导出 | [client/command/c2profiles/c2profiles.go](../../Sliver/client/command/c2profiles/c2profiles.go) `ImportC2ProfileCmd`（77–113）、`ExportC2ProfileCmd`（115–169）、`C2ConfigToJSON`（243–323）、`C2ConfigToProtobuf`（326–412）、`GenerateC2ProfileCmd`（171–240） | `-n/--name` 默认 `"default"`（[commands.go](../../Sliver/client/command/c2profiles/commands.go)）；转换含两处上游缺陷；`GenerateC2ProfileCmd` 要求 `len(paths)>=5` 且 `len(filenames)>=5` |
| 常量 | [client/constants/constants.go](../../Sliver/client/constants/constants.go) `DefaultC2Profile = "default"`（第 343 行） | `consts.DefaultC2Profile` 与 `constants.DefaultC2Profile` 同为字符串 `"default"` |
| 保存 RPC | [rpc-c2profile.go](../../Sliver源码架构/上游原文/sliver/server/rpc/rpc-c2profile.go) `SaveHTTPC2Profile`（58–93） | 校验失败 `InvalidArgument`；重名不覆盖 `AlreadyExists`；`Overwrite=true` 但目标不存在 `NotFound`（**不是 upsert**）；DB 写失败 `os.Exit(-1)` |
| 监听器 YAML 结构 | [server/configs/server.go](../../Sliver/server/configs/server.go) `JobConfig`/`HTTPJobConfig` 等（111–168）与 `ServerConfig`（224–241） | `JobConfig` 含 `multiplayer`/`mtls`/`wg`/`dns`/`http` 键，但 **`ServerConfig` 没有 `JobConfig` 字段**；`WGJobConfig` 端口键是 `nport`（无下划线） |
| 监听器启动 | [server/c2/jobs.go](../../Sliver/server/c2/jobs.go) `StartMTLSListenerJob`（46–71）、`StartWGListenerJob`（74–127）、`StartDNSListenerJob`（130–170）、`StartHTTPListenerJob`（173–229） | mTLS/WG 绑定失败在注册 Job 前返回；DNS 先注册 Job 再异步 `ListenAndServe`；HTTP 运行期 TLS 失败在 goroutine 内异步清理 |
| HTTP 服务端行为 | [server/c2/http.go](../../Sliver/server/c2/http.go) `getServerHeader`（158–168）、`getCookieName`（170–179）、`getHTTPSConfig`（240–343）、`router`（368–383）、`DefaultRespHeaders` | `randomize_jarm` 与 `Server` 版本头在**进程/监听器启动时选定一次**，不是每响应变化；响应头取 `s.c2Config[0]` 而非会话所属 profile |
| 植入体请求构造 | [httpclient.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/httpclient.go) `NonceQueryArgument`（201–231）、`newHTTPRequest`（248–321）、`randomPath`（653–674） | 路径段数取 `MinPathLength`/`MaxPathLength`；`ext==""` 时不追加文件名；header/URL 参数 `probability<=0` 反而 100% 发送 |
| generate 解析 | [generate.go](../../Sliver源码架构/上游原文/sliver/client/command/generate/generate.go) `parseCompileFlags`、`ParseMTLSc2`/`ParseWGc2`（1194–1261）、`hasValidC2AdvancedOptions`（1263–1331）、`ParseHTTPc2`（1345–1388）、`ParseDNSc2`/`ParseNamedPipec2`/`ParseTCPPivotc2`（1391–1505）、`uriWithoutProxyOptions` | 仅 HTTP 与 DNS 调用高级选项校验；HTTP 缺省补 `https://`；proxy+fallback 追加无代理直连条目；`--limit-domainjoined` 是 bool，其余五个 limit 是 string |
| 生成消费 profile | [rpc-generate.go](../../Sliver源码架构/上游原文/sliver/server/rpc/rpc-generate.go) `Generate`（61–129） | `Include*` 与 `models.IsC2Enabled(config.C2)` 取 **逻辑或**；按 `req.Config.HTTPC2ConfigName` 查 profile 失败返回 `rpcError(err)`，**不回退 `default`** |
| 心跳 interval/jitter | [sliver.proto](../../Sliver/protobuf/sliverpb/sliver.proto) `BeaconRegister`、[beacon.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/beacon.go) `Duration`（108–122）、[transports.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/transports.go) `GetInterval`/`GetJitter`（178–221）、[runner.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/runner/runner.go) `beaconMainLoop`、[handlers/beacons.go](../../Sliver源码架构/上游原文/sliver/server/handlers/beacons.go) | `Interval`/`Jitter` 单位为**纳秒**，`NextCheckin` 为**秒**；抖动是 `[Interval, Interval+Jitter)` 单边区间，不是 D02 对称 `±jitter%` |

关键易错点与“default/默认值回退”边界（按固定提交源码，未归档处明确标注）：

1. **`http-c2.json` 不是固定提交的 profile 存储位置**：[HTTPS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/HTTPS%20C2.md) 第 122 行提到 `~/.sliver/configs/http-c2.json`，但固定提交 Go 源码中无 `http-c2.json` 引用；profile 通过 `db.SaveHTTPC2Config`/`LoadHTTPC2ConfigByName` 存数据库。`SetupDefaultC2Profiles` 的调用方也未在归档文件中检索到（待核实，通常在 teamserver 启动序列）。DB load/save 失败时上游 `os.Exit(-1)`，POSIX shell 看到退出码 **255**，不是 1。
2. **导入导出语义**：`ImportC2ProfileCmd` 只查 `-n` 与 `-f` 非空、`json.Unmarshal` 到 `*assets.HTTPC2Config`（非严格，未知字段忽略），**不在客户端调 `CheckHTTPC2ConfigErrors`**，名字取 `-n` 而非 JSON 内容；RPC 失败在交互 console 内 `PrintErrorf` 后 `return`，Sliver 客户端进程退出码仍为 0，自动化脚本须解析输出。`ExportC2ProfileCmd` 用 `json.Marshal` 写**单行紧凑 JSON**，权限 `0644`、直接覆盖同名文件；nil 切片导出为 `null`。导入时 `c2profiles import/export/c2profile` 在 `-n default` 且 `len(GetHTTPC2Profiles().Configs) != 1` 时弹出交互选择（取消返回 `ErrNoSelection`）；若库里只有 1 个非 default profile，仍按 `"default"` 查名并报错。
3. **两处上游转换 bug（`c2profiles.go:254,271-279`）**：导出时 `MinPathGen` 被赋成 `profile.ImplantConfig.MinFileGen`（丢失真正的 `MinPathGen`）；`ExtraURLParameters` 转 `URLParameters` 时漏拷 `Method`，导致导出→再导入后 URL 参数的 `Method` 变成 `""`（对所有 HTTP 方法生效），而 headers 与 server headers 保留了 `Method`。`profileName` 参数在 `C2ConfigToJSON` 函数体内未使用。
4. **校验/coercion 顺序与漏检**：`coerceHeaderProbability` 只处理 server 与 implant 的 `Headers`，**不处理 `url_parameters`**；`probability==0` 改 100，`>100` 或负数不动。`cookies` 为空直接返回 `ErrMissingCookies`，此时 implant min/max **尚未收敛**。`checkImplantConfig` 收敛 6 个范围后先查 `extensions` 非空，再查 UA 反引号——含反引号时**先把内存里的 `UserAgent` 置 `""` 再返回 `ErrUserAgentIllegalCharacters`**（RPC 因报错不落库，但忽略错误继续使用该内存对象的调用方会拿到空 UA）。`ErrMissingFiles`、`ErrMissingPaths`、`fileNameExp`/`coerceFileExt` 均已定义但未被校验链调用；`NonceMode`、`NonceQueryLength`、`NonceQueryArgChars`、`ChromeBaseVersion`、`files`/`paths` 是否为空均不校验（`files` 为空时 `httpclient.go:664` 会下标越界 panic，空 `NonceQueryArgChars` 会让 `util.Intn(0)` panic）。`assets/c2profiles.go` 注释提到的扩展名用途（`.txt` rsakey、`.css` start、`.php` session、`.js` poll 等）属于早期设计注释，当前 `router` 是 `/{rpath:.*}` 通配路由，不凭扩展名分发业务。
5. **概率符号两端不一致**：implant `newHTTPRequest` 用 `if 0 < probability { roll := Intn(99)+1; if probability < roll { continue } }`，因此 `probability<=0` 是**每次必发**，同名 header 用 `Header.Set` 后者覆盖前者；服务端 `DefaultRespHeaders` 用 `0 < p && p < 100` 判断掷骰，结果 `p<=0` 或 `p>=100` 也都必发，但**完全不检查 `header.Method`**，且 profile 分支循环的是 `s.c2Config[0]` 的 headers 与 `RandomVersionHeaders`——会话绑定 profile 在握手时记为 `httpSession.C2Profile = implantConfig.HTTPC2ConfigName`，其 profile 的响应头只有非首个 profile 场景才暴露差异；已认证会话按名查 profile 出错时中间件直接 `return`（不调 `next.ServeHTTP`，请求挂起直到超时）。匿名请求走 `server.yaml` 的 `http_default.headers`，不设置随机 `Server` 头。`getNoncesFromURL` 按**参数名长度**匹配 `NonceQueryLength`（为 0 时匹配任意长度），取 `values[0]` 滤除非数字字符后十进制解析，无候选报 `ErrMissingNonce` 并打 `Nonce not found in request` 服务端日志。
6. **`randomPath` 与 UA 的文档/代码差异**：运行时 `randomPath` 用 `MinPathLength`/`MaxPathLength` 决定**目录段个数**（默认 2–4 个），`MinFileGen`/`MaxFileGen`/`MinPathGen`/`MaxPathGen` 在 `httpclient.go` 运行时完全不被引用；抽中 `ext == ""`（默认 `extensions` 为 `["js","","php"]`，约 1/3 概率）时**不把文件名放进 URL**，路径以纯目录段结尾。`NonceQueryArgument` 的 `for i := 0; i < util.Intn(3); i++` 每次循环都重掷上限，往十进制 nonce 中插入 0–3 个随机字母；`NonceMode=="UrlParam"` 用 `values.Add` 加随机参数名，其他模式把路径按 `/` 切开后替换随机下标段（末段补回原 `path.Ext`；若随机中 `index==0`，会替换掉前导空串从而丢失开头的 `/`）。默认 `UserAgent` 为 `""`，归档的 [binaries.go](../../Sliver源码架构/上游原文/sliver/server/generate/binaries.go) `GenerateUserAgent` 直接返回 `pbC2Implant.UserAgent` 字符串，`httpclient.go` 执行 `req.Header.Set("User-Agent", userAgent)`（Go `net/http` 对空 UA 值不发送 User-Agent 头）；文档所述“空 UA 时按平台与 ChromeBaseVersion 随机生成 UA”的具体模板/生成器内部未在归档代码中体现，标 **待核实**，不得把 `chrome_base_version` 当成 UA 随机化已生效的证据。
7. **六种 default/默认值回退必须分开记**：(a) `--c2profile ""` 在 `parseCompileFlags` 显式替换为 `"default"`（真回退）；(b) `Generate`/`Generate` 以外多处 `LoadHTTPC2ConfigByName` 失败都返回 `rpcError(err)`，**不回退 default**；(c) profile 导入校验/重名/NotFound 报错不回退，DB 写失败直接杀 teamserver；(d) `getCookieName` 按 profile 查库失败时回退 Cookie 名 `"SESSIONID"`（`cookies` 为空导致的 `Intn(0)` panic 已被 ≥1 校验挡住）；(e) `LongPollTimeout==0` 时 `router()` 同时写入默认 `LongPollTimeout=1s`、`LongPollJitter=1s`（`DefaultLongPollTimeout`/`DefaultLongPollJitter` 均为 `time.Second`），`getServerPollTimeout` 在 `[LongPollTimeout, LongPollTimeout+LongPollJitter)` 取随机值且最小不小于 `minPollTimeout`（1s）；`loadServerHTTPC2Configs` 出错返回 nil 时 `router` 的 `c2Configs.Configs` 会 nil 指针 panic（上游健壮性缺陷）。(f) TLS 证书回退：`getHTTPSConfig` 在 `req.Cert==nil || req.Key==nil` 且非 ACME 时按 `req.Domain`（空则 `"localhost"`）生成自签 RSA 证书并原地写回 `req.Cert`/`req.Key`；`getHTTPSConfig` 内部生成或 `X509KeyPair` 失败返回 nil 时，`StartHTTPListener` 仍可能返回 server（TLSConfig 未正确设置或后续在 `jobs.go` goroutine 里 `listenAndServeTLS` 失败），形成“Job 先出现后异步消失”。`randomize_jarm` 的 `MinVersion` 25% 是 TLS 1.0、75% 是 TLS 1.1（case 0/1 fallthrough 到 TLS 1.1），cipher 先打乱 22 个再截前 `Intn(14)+8`（8–21 个），缺现代 ECDHE-RSA 套件时追加 1 个（最终 8–22 个）；不勾 `randomize_jarm` 用 Go 默认 TLS 配置。运行时连接参数回退：`GetJitter` 解析失败回退 `30s`；`GetReconnectInterval` 回退 `60s`；`GetMaxConnectionErrors` 回退 `1000`；**`GetInterval` 有覆盖 bug**——解析失败先赋 `30s`，下一行 `interval = time.Duration(configInterval)` 又无条件覆盖为模板配置整数值（常见为 0）。
8. **`server.yaml` 与 `JobConfig` 的边界**：`GetServerConfig`（`server.go:267-339`）读取 `~/.sliver/configs/server.yaml`（或自定义 Sliver 根目录下的 `configs/server.yaml`），兼容旧 `server.json` 迁移；文件缺失打 warn 用默认，读取或 YAML 解析失败也回退 `getDefaultServerConfig()` 并调用 `config.Save()` 回写。真实 `ServerConfig` 键包括 `disable_host_metrics`、`daemon_mode`、`daemon`（`host`、`port` 默认 31337、`enable_wg` 可选 bool 指针，旧 `disable_wg` 归一化为 `enable_wg:false`，`WireGuardEnabled()` 在未显式设置时返回 false）、`logs`（`level` 夹到 0–6；布尔 `tls_key_logger` 会把 TLS 会话密钥写盘，另有布尔 `grpc_unary_payloads`/`grpc_stream_payloads` 记录 gRPC 载荷，均属高敏开关，轮转参数 `max_size_mb`/`max_backups`/`max_age_days`/`compress` 零值走内置默认）、`http_default`（`headers`，`HttpDefaultHeader` 自定义反序列化丢弃旧 `id` 等字段）、`grpc`（keepalive 默认修正）。`JobConfig` 虽有 `// JobConfig - Restart Jobs on Load` 注释和 `mtls`/`wg`/`dns`/`http` 等 tag，但在本提交可检索代码里**没有挂进 `ServerConfig`**（`rpc-jobs.go` 未归档）；把这些键直接写进 `server.yaml` 不会被 `ServerConfig` 识别，且 `GetServerConfig` 末尾 `Save()` 用 `yaml.Marshal` 重写文件时未知顶层键会丢失。`JobID` 类型是 `string`；`cert`/`key` 是 `[]byte`（序列化为 base64 字符串）；`long_poll_timeout`/`long_poll_jitter` 是 `int64` 纳秒（`http.go` 直接转 `time.Duration`）。
9. **四个 `Start*ListenerJob` 失败时机不同**：mTLS（`Job.Name="mtls"`）与 WG（UDP `StartWGListener(Port,NPort,KeyPort)`）先绑定/建 listener，失败返回 `(nil, err)` 不注册 Job；WG 另订阅 `EventBroker` 的 `WireGuardNewPeer` 做 `IpcSetOperation`，停止时关 ticker、`ln.Close()`、`dev.Down()`、`core.Jobs.Remove`（未缓冲 `done <- true` 无接收者，停止 goroutine 有阻塞泄漏风险）。DNS 调 `StartDNSListener(Host,Port,Domains,Canaries)` 后**先注册 Job（Protocol `udp`）再在 goroutine 里 `ListenAndServe`**，绑定失败只记 `DNS listener error` 并发 `job.JobCtrl` 异步清理，RPC/创建方可能短暂看到 Job 成功；`jobs.go` 全文**未引用 `EnforceOTP`**（HTTP 与 DNS 的 `enforce_otp` 字段都没在 `jobs.go` 转发，是否在未归档 RPC 层处理待核实）。HTTP `StartHTTPListener` 在 setup 失败时先返回错误不建 Job，`req.ACME=true` 会额外在 **`:80`** 起 HTTP ACME 服务并调用外部 ACME 管理器（`req.Domain = filepath.Base(req.Domain)`），**隔离靶场严禁开启 ACME**；非 ACME 成功路径在 `jobs.go` 里按 `Secure` 选择 `ListenAndServeTLS("", "")` 或 `listenAndServeTLS(server, req.Cert, req.Key)`（后者 `tls.X509KeyPair` 校验 PEM，非空时设置 `NextProtos=["http/1.1"]`；`StartHTTPListener` 本身设置 `TLSNextProto` 空 map 禁 HTTP/2）。Job 名是 `http` 或 `https`（按 `Secure`），`Protocol` 为 `tcp`，`Domains` 只含 `req.Domain`，清理用 `sync.Once` 做 `server.Cleanup()`、`core.Jobs.Remove` 并发 `JobStoppedEvent`。`ln.Close()` 只停新连接监听，不主动断开既有连接。
10. **`generate` flag 与 URL 解析细节**：6 个主 C2 flag（`--mtls`、`--wg`、`--http`、`--dns`、`--named-pipe`、`--tcp-pivot`）全空报 `Must specify at least one of ...`；`--named-pipe` 在目标 `targetOS` 非 Windows 时报 `Named pipe pivoting can only be used in Windows.`。`ParseMTLSc2`（默认端口 8888）与 `ParseWGc2`（默认端口 53）整体 `ToLower`，逗号分隔，各条 `Priority` 从 0 递增，**不校验高级 query 选项**；`--key-exchange`（`WGKeyExchangePort`）与 `--tcp-comms`（`WGTcpCommsPort`）是 `ImplantConfig` 级字段（来自 `GetUint32` flag 读取，flag 默认注册值在未归档 `client/command/flags`，标待核实），不在 `ParseWGc2` URL 里。`ParseHTTPc2` 保留原始大小写（只把副本转小写判断前缀），缺 `http(s)://` 时补 **`https://`**，`uri.Path` 去掉末尾一个 `/`；`hasValidC2AdvancedOptions` 拒绝同一 key `len(value)>1`（0 值切片会越界 panic，URL 正常解析至少 1 个），duration 键用 `time.ParseDuration`，int 键用 `strconv.Atoi`（未额外查负数），`driver` 非空值若不为 `"wininet"` 直接报错（注意报错文案提到 empty，但代码只放行 `"wininet"`），四个 bool 键只认字面 `"true"`/`"false"`，`proxy` 必须带 `http`/`https`/`socks5` scheme 且非空端口在 1–65535（`proxy-username`/`proxy-password`/`host-header`/`force-resolv-conf`/`resolvers` 原样透传）；`fallback=true`（`checkOptionValue` 内 `ToLower` 比较，大小写不敏感）且有 `proxy` 且 `driver` 非 wininet 时，追加 `Priority=index+len(allArguments)` 的无代理 URL（`uriWithoutProxyOptions` 删除 5 个 proxy 相关 key）。`ParseDNSc2` 整体 `ToLower`（**query 参数值也被转小写**）但会跑高级选项校验；`ParseNamedPipec2` 小写化、`\`→`/`、去掉开头两个 `/`，非 `/pipe/` 前缀弹 `forms.Confirm`（非交互或拒绝则 `invalid namedpipe path`）；`ParseTCPPivotc2` 把 `tcp-pivot://` 改成 `tcppivot://`，默认端口 9898。
11. **`--strategy`、`--include-*`、limit 与 ns 换算**：`--strategy` 允许 `""`、`s`、`r`、`rd`（其他报 `Invalid connection strategy`）；`transports.go` 中 `strategySequential="s"`、`strategyRandom="r"`、`strategyRandomDomain="rd"`，`""` 落入 default 分支与 `"s"` 一样按 `c2Servers[c2Counter % len]` 顺序取，`"rd"` 先随机选 C2 再在同 scheme 的 URL 里随机选域名。`--all-protocols` 与 6 个 `--include-mtls/http/wg/dns/named-pipe/tcp-pivot` 写客户端 `ImplantConfig`（注意字段拼写 `IncludeNamePipe` 无 d），服务端 `Generate` 再与 `models.IsC2Enabled` 取 OR。`--reconnect`（int64 秒，常量默认 60）乘 `time.Second` 写 `ReconnectInterval` ns；`--poll-timeout`（int64 秒，常量 `DefaultPollTimeout=360` 秒）乘 `time.Second` 写 `PollTimeout` ns（注意与 `ParseHTTPc2` URL 参数 `poll-timeout` 默认 30s 不是一回事；URL `max-errors` 在 `httpclient.go` 解析失败或 <0 时默认 10，而全局 `--max-errors` 为 uint32 默认 1000）。6 个 `--limit-*` 中 `limit-domainjoined` 是 `GetBool`，其余 5 个是 `GetString`，`parseCompileFlags` 不校验字符串格式。`--exports` 为空在 `parseCompileFlags` 报 `Shared libraries need at least one export`（共享库格式下），其默认值取决于未归档 flag 注册。`BeaconInterval`/`BeaconJitter` 在 `ImplantConfig` 中为 int64 纳秒（`profiles.go` 显示时除以 `math.Pow10(9)`；`--beacon-interval`/`--beacon-jitter` 到这两个字段的 flag 绑定在未归档文件，本卡代码只演示按秒/百分比换算到 ns）。另外 `c2profiles generate` 子命令的 `-t` 模板默认 `"default"`、`-n` 默认 `""`（要求非空），从 URL 提取目录/文件名（去扩展名）/扩展名并排序去重，`len(paths)<5` 或 `len(filenames)<5` 报错（两条错误文案都写 `got %d paths need at least 5`），`-i/--import` 构造 `HTTPC2ConfigReq` 时**不带 `Overwrite:true`**（重名即 `AlreadyExists`），不带 `-i` 只打印表格。
12. **心跳落库、操作端配置与审计记录位置**：`BeaconRegister`（`sliver.proto`）字段为 `ID`、`Interval`、`Jitter`、`Register`、`NextCheckin`；`sliver.pb.go` tag 是 `json:"Interval,omitempty"`、`json:"Jitter,omitempty"`，ProtoJSON 小驼峰键为 `interval`、`jitter`，数值来自 `GetInterval()`/`GetJitter()`（**纳秒**）；`NextCheckin` 是 `int64(beacon.Duration().Seconds())`（**秒**）。`beacon.Duration()` = `Interval + [0, Jitter)` 单边正抖动（`0<Jitter` 时 `Int63n(Jitter)`），所以本卡把 D02 `<JITTER>`（百分比，对称语义）换算为 `JitterNs = BeaconIntervalNs * jitter / 100`，映射到 Sliver 后实际间隔落在 `[I, I+I*jitter/100)`，区间下界语义与 D02 不同。服务端 `handlers/beacons.go` 用注册消息更新 `beacon.Interval`、`beacon.Jitter`、`beacon.NextCheckin = time.Now().Unix() + beaconReg.NextCheckin`，执行 `db.Session().Save(beacon)` 持久化到 `sliver.db`（默认 `~/.sliver/sliver.db`，`database.yaml` 默认 `dialect: sqlite3`、`journal_mode: WAL`），并 `go auditLogBeacon(...)` 写 `logs/audit.json`（`logrus.JSONFormatter`，默认轮转 50 MB/20 备份/90 天）；表/列名按 GORM 默认命名惯例是 `interval`/`jitter`，但 `db/models` 未归档，靶场应以 `sqlite3 sliver.db '.schema'` 实测为准。操作端身份文件在 `~/.sliver-client/configs/*.cfg`（见 [Configuration Files.md](../../Sliver/docs/sliver-docs/pages/docs/md/Configuration%20Files.md)，**JSON 不是 YAML**）：`operator`、`token`（等同口令，禁入日志与卡片）、`lhost`、`lport`（默认 31337）、`ca_certificate`、`private_key`、`certificate`、可选 `wg`（`enabled` opt-in，与服务端 `daemon.enable_wg` 及 `--enable-wg`/`--disable-wg` 互斥覆盖配合）；服务端认定操作者主要依据客户端证书 `CommonName` 与服务端 token，`operator` 字段偏本地标签，改操作者名需重新生成配置。[Audit Log.md](../../Sliver/docs/sliver-docs/pages/docs/md/Audit%20Log.md) 描述 RPC 记录为 `level:"info"`、`msg` 内嵌字符串化 JSON（含 `request`/`method`/`user`/`remote_ip`），新会话/Beacon 注册为 `level:"warning"`（按 `"warn"` 字符串精确过滤会漏掉注册记录）；但 [检测映射.md](../../Sliver源码架构/检测映射.md) 指出归档快照仅两处 `AuditLogger` 写入点（`sessions.go:118`、`beacons.go:120`），RPC `info` 日志对应的拦截器未归档（待核实）。审计在 RPC 执行**前**写入，不证明执行成功，交互 shell 内输入不逐条审计。

## 配置、占位符与日志

本卡使用的 D02 占位符与任务清单指定的卡内占位符如下。`<HTTP_PORT>`、`<PROFILE_NAME>`、`<USER_AGENT>` 是 R-C2X-78 清单指定的尖括号占位符，尚未列入 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md) 第 2 节固定表；按“只写本目标文件”约束，本卡不改公共表与 D18 术语表，合并时由维护者登记。`<HTTP_PORT>` 对应 HTTP C2 监听器端口（不复用 D02 通用 `<C2_PORT>` 的 8443 默认值）。`<C2_HOST>` 在本卡辅助程序中被进一步收紧为仅允许 `127.0.0.1` 或 `::1`（窄于 D02 通用 host 约束，属本卡隔离安全边界）。

| 占位符 | 类型 | 编译默认值 | 取值范围与约束 | JSON 字段 | 环境变量 | 命令行 | D02 宏名 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path | `./cskf.json` | UTF-8 JSON 对象、无 BOM、无重复顶层键、≤1 MiB；`--config` > `CSKF_CONFIG` > 默认路径 | —（入口参数） | `CSKF_CONFIG` | `--config` | `CSKF_CONFIG_DEFAULT` |
| `<C2_HOST>` | host | `127.0.0.1` | 本卡仅允许 `127.0.0.1` 或 `::1`，不含 scheme/端口/路径 | `c2_host` | `CSKF_C2_HOST` | `--c2-host` | `CSKF_C2_HOST_DEFAULT` |
| `<HTTP_PORT>`（清单指定） | uint16 | `18080` | 1–65535；用于 profile/生成预览端口（探针另用回环随机临时端口避免冲突） | `http_port` | `CSKF_HTTP_PORT` | `--http-port` | `CSKF_HTTP_PORT_DEFAULT`（建议登记） |
| `<PROFILE_NAME>`（清单指定） | string | `cskf-lab-http` | 1–64 字符，匹配 `^[A-Za-z0-9_-]{1,64}$`（Sliver 服务端本身只查非空，正则属本卡收紧） | `profile_name` | `CSKF_PROFILE_NAME` | `--profile-name` | `CSKF_PROFILE_NAME_DEFAULT`（建议登记） |
| `<USER_AGENT>`（清单指定） | string | `""`（空） | 任意非反引号字符串；空串表示抑制 UA 头，禁止反引号 `` ` `` | `user_agent` | `CSKF_USER_AGENT` | `--user-agent` | `CSKF_USER_AGENT_DEFAULT`（建议登记） |
| `<BEACON_INTERVAL>` | uint32 | `60` | 单位秒，1–86400；换算 `BeaconInterval` ns 输入 | `beacon_interval` | `CSKF_BEACON_INTERVAL` | `--beacon-interval` | `CSKF_BEACON_INTERVAL_DEFAULT` |
| `<JITTER>` | int | `20` | 百分比 0–90；本卡换算 `JitterNs = intervalNs*jitter/100`（单边 `[I, I+J)`，非 D02 对称） | `jitter` | `CSKF_JITTER` | `--jitter` | `CSKF_JITTER_DEFAULT` |
| `<LOG_LEVEL>` | enum | `INFO` | `DEBUG`、`INFO`、`WARN`、`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `CSKF_LOG_LEVEL_DEFAULT` |

未使用 `<LOG_FILE>`、`<OUTPUT_FILE>`、`<AUTH_TOKEN>`、`<C2_PORT>`：JSONL 日志固定写 `stderr`（`component` 统一为 `"tool"`），stdout 只输出一份汇总 JSON，因此程序默认**不在磁盘创建或修改任何文件**（也不修改 `sliver.db`、`server.yaml`、`~/.sliver-client/configs/`）。

示例配置文件 `./cskf.json`（合法 JSON、不含注释；`user_agent` 显式给了一个带 `Chrome/106` 的靶场字符串以演示覆盖默认空值，也可写 `""`）：

```json
{
  "c2_host": "127.0.0.1",
  "http_port": 18080,
  "profile_name": "cskf-lab-http",
  "user_agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/106.0.0.0 Safari/537.36",
  "beacon_interval": 60,
  "jitter": 20,
  "log_level": "INFO"
}
```

条件：文件为 UTF-8 无 BOM 且顶层为 JSON 对象，所有整数字段必须是 JSON 数字而非字符串；四层合并优先级为 CLI > 环境变量 > JSON > 编译默认值。
检测/噪声：配置加载本身不产生网络流量；未知 JSON 字段被忽略并写一条 `WARN` `config.unknown_key`（只记数量不记字段名和值）；语法/类型错误写一条 `ERROR` JSONL 后按退出码 3 或 1 退出。

下面是一个最小但完整的 HTTP C2 profile 导出/导入 JSON（键名与 `client/assets/c2profiles.go` 完全一致；注意无 `name`，参数名/URL 参数都带 `method`）：

```json
{
  "implant_config": {
    "user_agent": "",
    "chrome_base_version": 106,
    "macos_version": "10_15_7",
    "nonce_query_args": "abcdefghijklmnopqrstuvwxyz",
    "url_parameters": [
      {"name": "utm_source", "value": "lab", "probability": 0, "method": "GET"}
    ],
    "headers": [
      {"name": "X-Lab-Header", "value": "lab", "probability": 50, "method": "GET"}
    ],
    "nonce_query_length": 1,
    "nonce_mode": "UrlParam",
    "max_files": 4,
    "min_files": 2,
    "max_paths": 4,
    "min_paths": 7,
    "max_path_length": 4,
    "min_path_length": 2,
    "extensions": ["js", "", "php"],
    "files": ["bootstrap", "app"],
    "paths": ["assets", "static"]
  },
  "server_config": {
    "random_version_headers": false,
    "headers": [
      {"name": "Cache-Control", "value": "no-store, no-cache, must-revalidate", "probability": 100, "method": "GET"}
    ],
    "cookies": ["JSESSIONID", "rememberMe", "authToken"]
  }
}
```

条件：在真实 Sliver 里用 `c2profiles import -n <PROFILE_NAME> -f <文件路径>` 导入时仍需通过服务端 `SaveHTTPC2Profile` 的 `CheckHTTPC2ConfigErrors`；示例里 `url_parameters` 的 `probability: 0` 不会被服务端改成 100（只有 `headers` 会被改）。
检测/噪声：按此示例导入后再次导出，`min_paths` 会从 7 变成 `min_files` 的值 2，`url_parameters[0].method` 会变成 `""`；`probability:0` 的 `utm_source` 参数在植入体请求里反而**每次必发**，而 `X-Lab-Header` 约 50% 出现（仅 GET），这些都是可直接在抓包中验证的配置指纹。

`server.yaml` 真实顶层键与 `JobConfig` 键名对照（下例上半部是 `ServerConfig` 会读的键；下半部 `job_config` 只是展示 `JobConfig` 字段名的注释包装，**固定提交 `ServerConfig` 不会读取该键**）：

```yaml
# ~/.sliver/configs/server.yaml 的 ServerConfig 真实键（节选）
daemon_mode: false
daemon:
  host: "127.0.0.1"
  port: 31337
  enable_wg: false
logs:
  level: 4
  tls_key_logger: false
http_default:
  headers:
    - method: "GET"
      name: "Cache-Control"
      value: "no-store, no-cache, must-revalidate"
      probability: 100
# 以下是 JobConfig 结构体的 YAML 键名示意，不是 ServerConfig 顶层字段：
# mtls: [{host, port, job_id}]
# wg: [{port, nport, key_port, job_id}]
# dns: [{domains, canaries, host, port, job_id, enforce_otp}]
# http: [{domain, host, port, secure, website, cert, key, acme, job_id, enforce_otp, long_poll_timeout, long_poll_jitter, randomize_jarm}]
```

条件：仅核对固定提交 `server.go` 字段映射；隔离靶场不要开启 `acme`（会触发 `:80` 监听与外部 ACME）或 `tls_key_logger`（落盘 TLS 会话密钥）。
检测/噪声：`GetServerConfig` 启动时读不到或解析失败会打 warn/error 日志、回退默认配置并 `config.Save()` 回写 `server.yaml`；把未知顶层键写入 `server.yaml` 后，保存动作可能将其静默抹掉。

辅助单元的 JSONL 日志示例（写往 `stderr`，每行一个完整 JSON 对象；时间戳为格式示意，不代表单机实测记录）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"WARN","component":"tool","event":"config.unknown_key","session_id":"","task_id":"","rc":0,"msg":"ignored 1 unknown config fields"}
{"ts":"2026-12-23T08:00:00.456Z","level":"ERROR","component":"tool","event":"profile.check","session_id":"","task_id":"","rc":1,"msg":"profile validation failed","err":"E_ARG: server config must specify at least one cookie"}
```

条件：`log_level` 门槛过滤低于该级别的记录；`msg` 单行且截断到 ≤256 字符；`err` 形如 `E_*: 简短原因`。
检测/噪声：本辅助程序日志不含 Cookie 值、令牌、私钥或完整 URL 查询串，`session_id` 与 `task_id` 恒为 `""`；真实 Sliver teamserver 自身的日志不遵循 D02 字段（如 `Nonce not found in request` 文本日志、`logs/audit.json` 的 logrus 格式），检测规则不可混用字段假设。

本卡辅助程序退出码与上游 Sliver 自身退出行为对照如下（不要把上游 `os.Exit(-1)` 或 console 退出码 0 当成 D02 退出码）：

| 退出码 | 短码 | 本卡辅助程序触发条件 | 对应上游行为（非本程序退出码） |
| --- | --- | --- | --- |
| 0 | `E_OK` | 配置合并校验通过、正常输出汇总 JSON；`--selftest` 全部断言通过 | Sliver 正常完成 profile 保存/导出 RPC |
| 1 | `E_ARG`、`E_NOT_FOUND` | 未知/缺值 CLI 参数；显式 `--config` 不存在或不可读；端口/间隔/jitter 越界；枚举、UA 反引号或 profile 名不合法；指定 `--c2profile` 不在已知集合（模拟 `Generate` 不静默回退）；`SaveHTTPC2Profile` 的 `InvalidArgument`/`AlreadyExists`/`NotFound` | gRPC `codes.InvalidArgument`、`AlreadyExists`、`NotFound`；`ImportC2ProfileCmd` 在 console 内打印错误并 `return`（Sliver 客户端进程退出码仍为 0）；`-n default` 交互取消 `ErrNoSelection` |
| 2 | `E_INTERNAL` | 模型中 `SaveHTTPC2Profile` 模拟 DB 读失败（`rpcError` 类别）或 DB 写失败被辅助层拦截后返回（防止本机自杀） | `SaveHTTPC2Profile` DB 写失败与 `SetupDefaultC2Profiles` 查/写库失败在真实 teamserver 调 `os.Exit(-1)`，shell 退出码 **255**（本程序只模拟标记 `SIMULATED_OS_EXIT_255` / `-1`，不执行 `os.Exit(-1)`） |
| 3 | `E_JSON`、`E_VERIFY` | 配置文件非 UTF-8、含 BOM、重复顶层键、语法错误或顶层非对象（`E_JSON`）；JSON 字段类型不符、env 整数解析失败、JSON 导入类型错误（`E_VERIFY`）；自检断言失败（`E_VERIFY`） | `json.Unmarshal` 失败被 console 打印；`Generate` RPC 输出格式非法返回 `codes.InvalidArgument`（上游无 D02 退出码） |
| 4 | `E_PERM` | `--probe` 回环监听绑定被拒；stdout 汇总 JSON 写出失败 | 非 root 绑定特权端口失败（mTLS/WG 同步返回错误不建 Job；HTTP setup 失败不建 Job；DNS 可能先建 Job 再异步失败） |

构建：把下方 16 个 `go` 代码块按 `###` 段号顺序拼接为单个文件 `c2profile_lab.go`（块首 `// c2profile_lab.go ...` 注释可保留），在 Go 1.22+ 环境（代码未使用 1.22 专有语法，Go 1.21 亦可编译；上游 Sliver 自身构建须按其 `go.mod` 的 `go 1.27.3`）执行 `go build -o c2profile_lab c2profile_lab.go`，无第三方依赖，用 `go version` 记录工具链版本。
校验：先按需执行 `gofmt -w c2profile_lab.go` 规范化手工对齐，再执行 `go vet c2profile_lab.go && go build -o c2profile_lab c2profile_lab.go && ./c2profile_lab --selftest | jq -e '.selftest == "pass"'`（退出码 0；Windows 把可执行文件换成 `c2profile_lab.exe`，`jq` 1.7+ 按官方发行版获取），再执行 `./c2profile_lab --config ./cskf.json --probe` 验证回环探针；本卡证据状态为 `文档核对`，**未在本机实际执行上述编译与 Sliver 靶场实测**，命令供隔离环境复核。

## 代码单元

以下 16 段按顺序属于同一个文件 `c2profile_lab.go`，每段边界都在完整顶层声明（函数/类型/常量组）处结束，拼合后即为 `构建：` 命令处理的单文件程序。

### 1. 包、导入、常量与运行配置错误类型

本段声明程序包、标准库导入与全局常量（退出码、短码、默认宏值、协议默认端口）以及运行配置结构 `cardConfig` 和携带退出码的错误类型 `labError`。输入是进程级参数与常量，不执行任何外部动作；失败分支由 `newErr` 统一封装退出码与短码，供 `main` 统一写 JSONL 并按 `rc` 退出。

下面代码块为 `c2profile_lab.go` 第 1/16 段：全局声明与基础错误类型。

```go
// c2profile_lab.go 第 1/16 段：包、标准库导入、退出码与默认宏常量
package main

import (
	"bytes"
	"crypto/tls"
	"encoding/json"
	"fmt"
	"io"
	"math/rand"
	"net"
	"net/http"
	"net/url"
	"os"
	"path"
	"regexp"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"
)

// 进程退出码只取 D02 第 5.1 节的 0–4 分类值。
const (
	rcOK     = 0 // E_OK：成功
	rcArg    = 1 // E_ARG / E_NOT_FOUND：参数或指定对象错误
	rcNet    = 2 // E_NET / E_TIMEOUT / E_INTERNAL：网络或服务内部错误分类
	rcVerify = 3 // E_VERIFY / E_JSON：解析或类型校验失败
	rcPerm   = 4 // E_PERM：权限或写出失败
)

// D02 错误短码字符串，与上面的退出码分类一一对应。
const (
	sOK       = "E_OK"
	sArg      = "E_ARG"
	sNotFound = "E_NOT_FOUND"
	sNet      = "E_NET"
	sInternal = "E_INTERNAL"
	sVerify   = "E_VERIFY"
	sJSON     = "E_JSON"
	sPerm     = "E_PERM"
)

// 编译期默认宏值（对应 CSKF_<NAME>_DEFAULT）；空 UA 对应上游默认 profile 的 UserAgent。
const (
	defC2Host          = "127.0.0.1"
	defHTTPPort        = 18080
	defProfileName     = "cskf-lab-http"
	defUserAgent       = ""
	defBeaconInterval  = 60
	defJitter          = 20
	defLogLevel        = "INFO"
	defConfigPath      = "./cskf.json"
	defProfileConst    = "default"
	defaultMTLSLPort   = 8888 // generate.go 中 mTLS 默认端口常量
	defaultWGLPort     = 53   // generate.go 中 WG 默认端口常量
	defaultTCPPivotPort = 9898 // generate.go 中 TCP pivot 默认端口常量
)

// 全局正则与日志级别门槛；logFloor 在配置校验通过后由 <LOG_LEVEL> 更新，默认 INFO。
var (
	logFloor       = 2
	profileNameExp = regexp.MustCompile(`^[A-Za-z0-9_-]{1,64}$`)
	fileNameExp    = regexp.MustCompile(`[^a-zA-Z0-9\\._-]+`) // 与 http-c2.go:55 原样一致（校验链未调用）
)

// cardConfig 是 cskf.json 的 7 个受支持字段；JSON tag 与 D02 snake_case 约定一致。
type cardConfig struct {
	C2Host         string `json:"c2_host"`         // 回环监听/预览地址
	HTTPPort       int    `json:"http_port"`       // HTTP C2 端口 <HTTP_PORT>
	ProfileName    string `json:"profile_name"`    // 目标 profile 名 <PROFILE_NAME>
	UserAgent      string `json:"user_agent"`      // 植入体 UA <USER_AGENT>，允许空串
	BeaconInterval int    `json:"beacon_interval"` // 心跳基准秒数 <BEACON_INTERVAL>
	Jitter         int    `json:"jitter"`          // 抖动百分比 <JITTER>
	LogLevel       string `json:"log_level"`       // JSONL 日志级别 <LOG_LEVEL>
}

// labError 携带 D02 退出码与短码；Error 方法保证 err.Error() 单行可读。
type labError struct {
	rc   int
	code string
	msg  string
}

// Error 输出 "E_*: 原因" 形式字符串；输入为接收者，无返回值参数外的输出；失败分支不存在。
func (e *labError) Error() string { return e.code + ": " + e.msg }

// newErr 构造携带指定退出码与短码的错误；输入 rc/code/msg，返回 *labError；纯内存操作无失败分支。
func newErr(rc int, code, msg string) *labError { return &labError{rc: rc, code: code, msg: msg} }
```

条件：仅在隔离环境作为单文件程序首段参与编译；不需要 Sliver 运行时或数据库。
检测/噪声：纯类型与常量声明，无独立网络或文件行为，随主流程触发。

### 2. Profile 导出 JSON 与 Protobuf 镜像类型

本段定义与 `assets/c2profiles.go` 完全一致的 JSON 导出结构（tag 无 `omitempty`）以及供转换、校验模拟使用的 protobuf 镜像结构。输入输出均为内存结构体；`clonePB` 用 JSON 往返做深拷贝以避免自测共享底层切片，仅辅助测试隔离、不代表 Sliver wire 编码。

下面代码块为 `c2profile_lab.go` 第 2/16 段：JSON/PB 镜像数据结构与深拷贝。

```go
// c2profile_lab.go 第 2/16 段：Profile 导出 JSON 结构与 Protobuf 镜像类型

// NameValueProbability 对应 assets.NameValueProbability；method 在 URL 参数转换丢失后为 ""。
type NameValueProbability struct {
	Name        string `json:"name"`
	Value       string `json:"value"`
	Probability int    `json:"probability"`
	Method      string `json:"method"`
}

// HTTPC2ServerConfig 对应 server_config：随机版本头开关、响应头列表与 Cookie 名候选列表。
type HTTPC2ServerConfig struct {
	RandomVersionHeaders bool                   `json:"random_version_headers"`
	Headers              []NameValueProbability `json:"headers"`
	Cookies              []string               `json:"cookies"`
}

// HTTPC2ImplantConfig 对应 implant_config 的全部 17 个导出字段（JSON tag 与上游一致）。
type HTTPC2ImplantConfig struct {
	UserAgent         string                 `json:"user_agent"`
	ChromeBaseVersion int                    `json:"chrome_base_version"`
	MacOSVersion      string                 `json:"macos_version"`
	NonceQueryArgChars string                `json:"nonce_query_args"`
	URLParameters     []NameValueProbability `json:"url_parameters"`
	Headers           []NameValueProbability `json:"headers"`
	NonceQueryLength  int                    `json:"nonce_query_length"`
	NonceMode         string                 `json:"nonce_mode"`
	MaxFileGen        int                    `json:"max_files"`
	MinFileGen        int                    `json:"min_files"`
	MaxPathGen        int                    `json:"max_paths"`
	MinPathGen        int                    `json:"min_paths"`
	MaxPathLength     int                    `json:"max_path_length"`
	MinPathLength     int                    `json:"min_path_length"`
	Extensions        []string               `json:"extensions"`
	Files             []string               `json:"files"`
	Paths             []string               `json:"paths"`
}

// HTTPC2Export 对应 assets.HTTPC2Config：导出文件顶层只有 implant_config 和 server_config，没有 name。
type HTTPC2Export struct {
	ImplantConfig HTTPC2ImplantConfig `json:"implant_config"`
	ServerConfig  HTTPC2ServerConfig  `json:"server_config"`
}

// 以下 pb* 结构为纯标准库测试镜像（不实现 protobuf wire，只镜像字段语义与转换关系）。
type pbNameValue struct {
	Name, Value, Method string
	Probability         int
}

type pbPathSegment struct {
	IsFile bool
	Value  string
}

type pbCookie struct{ Name string }

type pbImplantConfig struct {
	UserAgent, MacOSVersion, NonceQueryArgChars, NonceMode string
	ChromeBaseVersion, NonceQueryLength                     int
	ExtraURLParameters, Headers                             []pbNameValue
	MaxFileGen, MinFileGen, MaxPathGen, MinPathGen          int
	MaxPathLength, MinPathLength                            int
	Extensions                                              []string
	PathSegments                                            []pbPathSegment
}

type pbServerConfig struct {
	RandomVersionHeaders bool
	Headers              []pbNameValue
	Cookies              []pbCookie
}

type pbHTTPC2Config struct {
	Name         string
	ImplantConfig *pbImplantConfig
	ServerConfig  *pbServerConfig
}

// rpcSaveRequest 镜像 clientpb.HTTPC2ConfigReq 的 C2Config 与 Overwrite 两个本卡关心字段。
type rpcSaveRequest struct {
	Overwrite bool
	C2Config  *pbHTTPC2Config
}

// clonePB 深拷贝一份 pbHTTPC2Config；输入源指针，返回独立副本；nil 或编码异常返回 nil。
func clonePB(src *pbHTTPC2Config) *pbHTTPC2Config {
	// 仅对纯基础类型做 JSON 往返，避免不同自测分支之间共享 Headers/Cookies 切片
	if src == nil {
		return nil
	}
	raw, err := json.Marshal(src)
	if err != nil {
		return nil // 结构只含基础类型，正常不可达
	}
	var dst pbHTTPC2Config
	// 解码失败同样返回 nil，由调用方断言拦截
	if err := json.Unmarshal(raw, &dst); err != nil {
		return nil
	}
	return &dst
}
```

条件：与第 1 段在同一 `package main` 中编译；不需要 `protobuf` 第三方包。
检测/噪声：无独立可观测行为，随 profile 转换与自检流程触发；深拷贝用 JSON 字符串仅在内存中存在，不落盘。

### 3. JSONL 日志与严格 JSON 读取

本段实现 D02 第 4 节 JSONL 日志写入（`stderr`、`ts` 为 UTC 毫秒 `Z`、`component` 固定 `"tool"`、`msg` 去换行并截断到 256 字符，扩展字段白名单仅允许 `remote_addr`/`bytes`/`duration_ms`），以及配置文件严格读取（1 MiB 上限、拒 BOM/非 UTF-8/顶层非对象/重复顶层键/尾随数据）。输入为日志参数或文件路径，输出为写往 stderr 的单行日志或 `map[string]json.RawMessage`；缺失文件在显式指定时返回退出码 1 `E_ARG`，未显式指定时返回 nil map 表示跳过文件层；编码问题返回退出码 3 `E_JSON`。

下面代码块为 `c2profile_lab.go` 第 3/16 段：日志输出与配置文件解析门禁。

```go
// c2profile_lab.go 第 3/16 段：JSONL 日志与严格 JSON 配置读取

// levelRank 把 D02 日志级别映射为数值门槛；输入级别字符串，返回 1–4，未知返回 0。
func levelRank(level string) int {
	switch level {
	case "DEBUG":
		return 1
	case "INFO":
		return 2
	case "WARN":
		return 3
	case "ERROR":
		return 4
	}
	return 0
}

// logJSON 写一条 D02 JSONL 到 stderr；输入级别/事件/rc/消息/错误串/可选数值字段，无返回值。
// 失败分支：低于 logFloor 直接丢弃；序列化或 stderr 写失败静默忽略，绝不改变业务退出码。
func logJSON(level, event string, rc int, msg, errText string, extra map[string]any) {
	// 按当前全局级别门槛过滤日志
	if levelRank(level) < logFloor {
		return
	}
	// 压缩空白并去掉换行，保证 msg 与 err 均为单行
	msg = strings.Join(strings.Fields(msg), " ")
	if r := []rune(msg); len(r) > 256 {
		msg = string(r[:256]) // 按字符截断，避免切断 UTF-8 多字节序列
	}
	// 固定字段每次必出；session_id/task_id 无会话上下文时写空串
	rec := map[string]any{
		"ts": time.Now().UTC().Format("2006-01-02T15:04:05.000Z"), "level": level,
		"component": "tool", "event": event, "session_id": "", "task_id": "",
		"rc": rc, "msg": msg,
	}
	// 可选 err 只在非空时写入，同样限制长度且不包含凭据
	if errText != "" {
		et := strings.Join(strings.Fields(errText), " ")
		if r := []rune(et); len(r) > 200 {
			et = string(r[:200])
		}
		rec["err"] = et
	}
	// 扩展字段只放行白名单，防止调用方误传 Cookie、token 或原始载荷
	for k, v := range extra {
		if k == "remote_addr" || k == "bytes" || k == "duration_ms" {
			rec[k] = v
		}
	}
	// 单行编码并追加换行后写入 stderr，让 stdout 保持纯 JSON
	if b, err := json.Marshal(rec); err == nil {
		_, _ = os.Stderr.Write(append(b, '\n'))
	}
}

// readStrictJSONObject 读取配置文件并执行 D02 第 3 节门禁；输入路径与是否显式指定，输出顶层字段 map。
// 返回与失败分支：默认路径不存在返回 (nil,nil) 跳过文件层；显式路径缺失/不可读 rc=1 E_ARG；BOM/非 UTF-8/>1MiB/非对象/重复键/语法或尾随数据 rc=3 E_JSON。
func readStrictJSONObject(filePath string, explicit bool) (map[string]json.RawMessage, *labError) {
	// 先读文件内容；不存在时按显式与默认两条路径分流
	data, err := os.ReadFile(filePath)
	if err != nil {
		if os.IsNotExist(err) && !explicit {
			return nil, nil
		}
		return nil, newErr(rcArg, sArg, "config file missing or unreadable")
	}
	// 体积、BOM、UTF-8 编码与顶层 '{' 形状检查（trim 后首字符判对象）
	trimmed := bytes.TrimSpace(data)
	if len(data) > 1<<20 || bytes.HasPrefix(data, []byte{0xEF, 0xBB, 0xBF}) || !utf8.Valid(data) || len(trimmed) == 0 || trimmed[0] != '{' {
		return nil, newErr(rcVerify, sJSON, "config must be UTF-8 JSON object <=1MiB without BOM")
	}
	// 用 Token 流跟踪嵌套深度，只在顶层 depth==1 检查重复键
	dec := json.NewDecoder(bytes.NewReader(data))
	depth, expectKey, rootClosed := 0, false, false
	seen := map[string]bool{}
	for {
		tok, err := dec.Token()
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil, newErr(rcVerify, sJSON, "json token syntax error")
		}
		// 根对象闭合后不允许再出现任何 token
		if rootClosed {
			return nil, newErr(rcVerify, sJSON, "trailing data after root object")
		}
		// 分隔符维护深度；回到 depth==1 说明前一个字段的值已结束，下一个是键
		if d, ok := tok.(json.Delim); ok {
			switch d {
			case '{', '[':
				depth++
				if d == '{' && depth == 1 {
					expectKey = true
				}
			case '}', ']':
				depth--
				if depth == 0 {
					rootClosed = true
				} else if depth == 1 {
					expectKey = true
				}
			}
			continue
		}
		// 顶层字符串在非 expectKey 位置是值，在 expectKey 位置才是键
		if depth == 1 {
			if !expectKey {
				expectKey = true
			} else if key, ok := tok.(string); ok {
				if seen[key] {
					return nil, newErr(rcVerify, sJSON, "duplicate top-level key")
				}
				seen[key], expectKey = true, false
			}
		}
	}
	// 必须完整闭合，再由标准 Unmarshal 复核整体语法
	out := map[string]json.RawMessage{}
	if depth != 0 || !rootClosed || json.Unmarshal(data, &out) != nil {
		return nil, newErr(rcVerify, sJSON, "incomplete or invalid json object")
	}
	return out, nil
}

// countUnknownJSON 统计不在本卡 7 个已知字段内的顶层键数量；输入字段 map，返回未知键个数，无失败分支。
func countUnknownJSON(fields map[string]json.RawMessage) int {
	known := map[string]bool{"c2_host": true, "http_port": true, "profile_name": true, "user_agent": true, "beacon_interval": true, "jitter": true, "log_level": true}
	n := 0
	for k := range fields {
		if !known[k] {
			n++
		}
	}
	return n
}
```

条件：配置文件 ≤1 MiB；日志只写 stderr 且内容已通过调用方脱敏约束。
检测/噪声：读取配置文件产生只读文件打开事件（Sysmon EID 11/ETW 文件访问视审计策略而定），无网络行为；日志本身在 stderr 上可被终端或重定向捕获，不含敏感值。

### 4. CLI 解析与 JSON/环境/命令行层合并

本段实现 D02 四层注入中的参数层读取与类型解码：命令行支持 `--flag value` 与 `--flag=value` 以及布尔开关 `--selftest`、`--probe`，环境层读取 `CSKF_*`。输入参数切片、环境查找函数或 JSON 字段 map，输出写入 `cardConfig` 指针；环境变量整数解析失败或 JSON 字段类型不符返回退出码 3 `E_VERIFY`，CLI 未知参数、缺值或 CLI 整数无法解析返回退出码 1 `E_ARG`。

下面代码块为 `c2profile_lab.go` 第 4/16 段：四层配置的解析与类型门禁。

```go
// c2profile_lab.go 第 4/16 段：CLI 参数与 JSON、环境变量层解码

// cliOptions 保存解析出的命令行键值（键为内部字段名）与两个布尔动作开关。
type cliOptions struct {
	values   map[string]string
	selftest bool
	probe    bool
}

// cliFlagKeys 把允许的命令行 flag 映射到内部字段键；--config 也走同一张表便于统一做显式判定。
var cliFlagKeys = map[string]string{
	"--config": "config", "--c2-host": "c2_host", "--http-port": "http_port",
	"--profile-name": "profile_name", "--user-agent": "user_agent",
	"--beacon-interval": "beacon_interval", "--jitter": "jitter", "--log-level": "log_level",
}

// parseCLI 解析 os.Args[1:] 形式的参数；输入参数切片，输出 *cliOptions；未知 flag 或缺值返回 rc=1 E_ARG。
func parseCLI(args []string) (*cliOptions, *labError) {
	opt := &cliOptions{values: map[string]string{}}
	for i := 0; i < len(args); i++ {
		a := args[i]
		// 布尔开关单独处理，不接值，避免误吞下一个 flag
		if a == "--selftest" {
			opt.selftest = true
			continue
		}
		if a == "--probe" {
			opt.probe = true
			continue
		}
		// 支持 --flag=value 与 --flag value 两种写法；等号后允许空串（如 --user-agent=）
		name, val := a, ""
		if eq := strings.Index(a, "="); eq >= 0 {
			name, val = a[:eq], a[eq+1:]
		} else {
			if i+1 >= len(args) {
				return nil, newErr(rcArg, sArg, "missing value for flag "+a)
			}
			i++
			val = args[i]
		}
		// 只允许白名单 flag，其余一律按参数错误退出 1
		key, ok := cliFlagKeys[name]
		if !strings.HasPrefix(name, "--") || !ok {
			return nil, newErr(rcArg, sArg, "unknown flag: "+name)
		}
		opt.values[key] = val
	}
	return opt, nil
}

// fieldPointers 返回字符串字段和整数字段在 cardConfig 中的可写指针映射；输入配置指针，输出两张映射表，无失败分支。
func fieldPointers(cfg *cardConfig) (map[string]*string, map[string]*int) {
	sm := map[string]*string{"c2_host": &cfg.C2Host, "profile_name": &cfg.ProfileName, "user_agent": &cfg.UserAgent, "log_level": &cfg.LogLevel}
	im := map[string]*int{"http_port": &cfg.HTTPPort, "beacon_interval": &cfg.BeaconInterval, "jitter": &cfg.Jitter}
	return sm, im
}

// applyTextLayer 把字符串形式的键值应用到配置（供 env 与 CLI 两层复用）；parseRC 决定数字解析失败的退出码。
// 失败分支：env 调用方传 rcVerify（短码 E_VERIFY），CLI 调用方传 rcArg（短码 E_ARG）。
func applyTextLayer(cfg *cardConfig, kv map[string]string, parseRC int) *labError {
	sm, im := fieldPointers(cfg)
	short := sArg
	if parseRC == rcVerify {
		short = sVerify // env 类型解析失败对应 D02 E_VERIFY
	}
	for k, v := range kv {
		if p, ok := sm[k]; ok {
			*p = v // 字符串字段原样覆盖，包含空 UA
		} else if p, ok := im[k]; ok {
			n, err := strconv.Atoi(v) // 十进制整数解析，拒绝浮点与垃圾后缀
			if err != nil {
				return newErr(parseRC, short, "integer parse failed for "+k)
			}
			*p = n
		}
	}
	return nil
}

// applyJSONLayer 把 JSON 原始字段按声明类型解码进配置；输入字段 map，无返回值，类型不符返回 rc=3 E_VERIFY。
func applyJSONLayer(cfg *cardConfig, fields map[string]json.RawMessage) *labError {
	sm, im := fieldPointers(cfg)
	for k, raw := range fields {
		if p, ok := sm[k]; ok {
			// JSON 字符串字段遇到数字等非字符串类型会报错
			if err := json.Unmarshal(raw, p); err != nil {
				return newErr(rcVerify, sVerify, "json field must be string: "+k)
			}
		} else if p, ok := im[k]; ok {
			// 直接解进 int，拒绝 "18080" 字符串与 80.5 小数（D02 字段类型不符退出 3）
			if err := json.Unmarshal(raw, p); err != nil {
				return newErr(rcVerify, sVerify, "json field must be integer: "+k)
			}
		}
	}
	return nil
}

// envLayer 收集 7 个 CSKF_* 环境变量；输入 LookupEnv 兼容函数，输出字段键值 map，无失败分支（解析交给 applyTextLayer）。
func envLayer(lookup func(string) (string, bool)) map[string]string {
	pairs := [][2]string{
		{"CSKF_C2_HOST", "c2_host"}, {"CSKF_HTTP_PORT", "http_port"},
		{"CSKF_PROFILE_NAME", "profile_name"}, {"CSKF_USER_AGENT", "user_agent"},
		{"CSKF_BEACON_INTERVAL", "beacon_interval"}, {"CSKF_JITTER", "jitter"},
		{"CSKF_LOG_LEVEL", "log_level"},
	}
	kv := map[string]string{}
	// 仅收集显式设置的变量；空字符串也算已设置（与 user_agent 显式置空语义一致）
	for _, p := range pairs {
		if v, ok := lookup(p[0]); ok {
			kv[p[1]] = v
		}
	}
	return kv
}
```

条件：只接收本段列出的命令行参数名；未列出的 `--exports` 等 Sliver 原生参数属于被模拟的 `generate` flag 模型（见第 10–11 段），不是辅助程序自身的 CLI。
检测/噪声：只读进程环境变量与 `os.Args`，无网络与文件写入；非法参数在日志里只写通用原因与字段名，不回显可能夹带敏感内容的原始值。

### 5. 四层优先级合并与最终边界校验

本段把编译默认值、JSON 文件层、环境层、CLI 层按 D02 顺序合并并做最终合法性校验。配置路径按 `--config` > `CSKF_CONFIG`（非空）> `./cskf.json` 解析；显式指定的路径不存在退出 1 `E_ARG`，默认路径不存在跳过文件层。输入参数切片与 `LookupEnv` 函数，输出已验证配置、CLI 开关或错误；未知 JSON 字段先记一条 `WARN`（数量不记键值），其余校验失败返回退出码 1 `E_ARG`。

下面代码块为 `c2profile_lab.go` 第 5/16 段：配置加载主流程与参数校验。

```go
// c2profile_lab.go 第 5/16 段：四层优先级合并与最终配置校验

// defaultCardConfig 构造仅含编译默认值的配置；无输入输出失败分支，返回 *cardConfig。
func defaultCardConfig() *cardConfig {
	return &cardConfig{
		C2Host: defC2Host, HTTPPort: defHTTPPort, ProfileName: defProfileName,
		UserAgent: defUserAgent, BeaconInterval: defBeaconInterval, Jitter: defJitter,
		LogLevel: defLogLevel,
	}
}

// validateConfig 校验合并后的最终配置；输入配置指针，失败返回 rc=1 E_ARG（本卡将 c2_host 收紧到回环）。
func validateConfig(cfg *cardConfig) *labError {
	// 回环硬约束：防止示例程序误连外部主机；端口/间隔/jitter 按 D02 边界检查
	if cfg.C2Host != "127.0.0.1" && cfg.C2Host != "::1" {
		return newErr(rcArg, sArg, "c2_host restricted to 127.0.0.1 or ::1 in this lab")
	}
	if cfg.HTTPPort < 1 || cfg.HTTPPort > 65535 || cfg.BeaconInterval < 1 || cfg.BeaconInterval > 86400 {
		return newErr(rcArg, sArg, "http_port or beacon_interval out of range")
	}
	if cfg.Jitter < 0 || cfg.Jitter > 90 {
		return newErr(rcArg, sArg, "jitter must be within 0..90")
	}
	// profile 名本卡收紧到安全字符集；UA 反引号提前拦截以免破坏植入体 Go 模板字面量
	if !profileNameExp.MatchString(cfg.ProfileName) {
		return newErr(rcArg, sArg, "profile_name must match ^[A-Za-z0-9_-]{1,64}$")
	}
	if strings.Contains(cfg.UserAgent, "`") {
		return newErr(rcArg, sArg, "user_agent cannot contain the ` character")
	}
	// 日志级别白名单校验，与 D02 <LOG_LEVEL> 一致
	switch cfg.LogLevel {
	case "DEBUG", "INFO", "WARN", "ERROR":
		return nil
	}
	return newErr(rcArg, sArg, "log_level must be DEBUG, INFO, WARN or ERROR")
}

// loadConfig 按 默认值<JSON<env<CLI 顺序合并并校验；输入 args 与 env 查找函数，输出配置与 CLI 开关。
// 失败分支：CLI/显式配置文件缺失为 rc=1 E_ARG；JSON/字段类型/env 整数解析错误为 rc=3 E_JSON 或 E_VERIFY。
func loadConfig(args []string, lookup func(string) (string, bool)) (*cardConfig, *cliOptions, *labError) {
	// 先解析 CLI，以便确定配置文件路径与显式性（--config 优先于 CSKF_CONFIG）
	opt, lerr := parseCLI(args)
	if lerr != nil {
		return nil, nil, lerr
	}
	cfgPath, explicit := defConfigPath, false
	if v, ok := opt.values["config"]; ok {
		cfgPath, explicit = v, true
	} else if v, ok := lookup("CSKF_CONFIG"); ok && v != "" {
		cfgPath, explicit = v, true
	}
	// 读取文件层：默认路径缺失返回 fields=nil，显式缺失已在函数内返回 E_ARG
	fields, lerr := readStrictJSONObject(cfgPath, explicit)
	if lerr != nil {
		return nil, nil, lerr
	}
	cfg := defaultCardConfig()
	if fields != nil {
		// 未知键在应用前计数，应用后只记一次 WARN（不输出键名与字段值）
		unk := countUnknownJSON(fields)
		if lerr := applyJSONLayer(cfg, fields); lerr != nil {
			return nil, nil, lerr
		}
		if unk > 0 {
			logJSON("WARN", "config.unknown_key", rcOK, fmt.Sprintf("ignored %d unknown config fields", unk), "", nil)
		}
	}
	// env 层整数解析失败退出 3（E_VERIFY）；CLI 层整数解析失败退出 1（E_ARG）
	if lerr := applyTextLayer(cfg, envLayer(lookup), rcVerify); lerr != nil {
		return nil, nil, lerr
	}
	cliKV := map[string]string{}
	for k, v := range opt.values {
		if k != "config" { // config 路径已消费，不是 cardConfig 字段
			cliKV[k] = v
		}
	}
	if lerr := applyTextLayer(cfg, cliKV, rcArg); lerr != nil {
		return nil, nil, lerr
	}
	// 合并结束后统一做边界校验，再更新日志门槛
	if lerr := validateConfig(cfg); lerr != nil {
		return nil, nil, lerr
	}
	logFloor = levelRank(cfg.LogLevel)
	return cfg, opt, nil
}
```

条件：显式 `--config` 指向可读本地文件或省略走默认 `./cskf.json`；调用方在测试不同用例时注意 `logFloor` 为包级变量会随成功加载更新。
检测/噪声：除读取配置文件外无其他副作用；显式文件不存在与 JSON 解析失败分别对应退出码 1 和 3，可直接供外层脚本断言。

### 6. Protobuf 与导出 JSON 双向转换及导入导出语义

本段镜像 `C2ConfigToJSON`、`C2ConfigToProtobuf`、`ImportC2ProfileCmd` 的预检/请求构造和 `ExportC2ProfileCmd` 的紧凑序列化，刻意保留上游两处缺陷（`MinPathGen` 被赋成 `MinFileGen`、`url_parameters` 丢失 `Method`）以便用测试证明。输入 PB 或 JSON 结构，输出另一侧结构或紧凑 JSON 字符串；空指针或非法名字/文件参数返回 `E_ARG`，JSON 类型错误返回退出码 3 `E_VERIFY`，序列化失败返回退出码 3 `E_JSON`。

下面代码块为 `c2profile_lab.go` 第 6/16 段：双向转换与导入导出函数。

```go
// c2profile_lab.go 第 6/16 段：C2ConfigToJSON / C2ConfigToProtobuf / 导入导出语义

// c2ConfigToJSONUpstream 镜像 C2ConfigToJSON（c2profiles.go:243-323），含上游 MinPathGen 与 Method 两处缺陷。
// 输入 PB profile（名字参数在上游未使用故省略），返回导出结构与 nil 错误；嵌套指针为空时返回 rc=1 E_ARG（上游会直接 panic）。
func c2ConfigToJSONUpstream(profile *pbHTTPC2Config) (*HTTPC2Export, *labError) {
	// 上游未做 nil 防御；本卡改为返回参数错误以保证自检进程不被 panic 终止
	if profile == nil || profile.ImplantConfig == nil || profile.ServerConfig == nil {
		return nil, newErr(rcArg, sArg, "nil profile sub-config")
	}
	p := profile.ImplantConfig
	// 标量字段照搬，唯独 MinPathGen 故意取 p.MinFileGen 复现第 254 行缺陷
	im := HTTPC2ImplantConfig{
		UserAgent: p.UserAgent, ChromeBaseVersion: p.ChromeBaseVersion, MacOSVersion: p.MacOSVersion,
		NonceQueryArgChars: p.NonceQueryArgChars, NonceQueryLength: p.NonceQueryLength, NonceMode: p.NonceMode,
		MaxFileGen: p.MaxFileGen, MinFileGen: p.MinFileGen, MaxPathGen: p.MaxPathGen,
		MinPathGen: p.MinFileGen, MaxPathLength: p.MaxPathLength, MinPathLength: p.MinPathLength,
		Extensions: p.Extensions,
	}
	// URL 参数转换故意不拷 Method（保持零值 ""），复现第 271–279 行缺陷；headers 则完整拷 Method
	var urls, headers []NameValueProbability
	for _, u := range p.ExtraURLParameters {
		urls = append(urls, NameValueProbability{Name: u.Name, Value: u.Value, Probability: u.Probability})
	}
	for _, h := range p.Headers {
		headers = append(headers, NameValueProbability{Name: h.Name, Value: h.Value, Probability: h.Probability, Method: h.Method})
	}
	im.URLParameters, im.Headers = urls, headers
	// PathSegments 按 IsFile 拆回 files 与 paths；空切片保持 nil 使导出 JSON 为 null（与上游一致）
	var files, paths []string
	for _, seg := range p.PathSegments {
		if seg.IsFile {
			files = append(files, seg.Value)
		} else {
			paths = append(paths, seg.Value)
		}
	}
	im.Files, im.Paths = files, paths
	// 服务端 headers 同样保留 Method；Cookies 由 pbCookie 取 Name 还原成字符串列表
	var svHeaders []NameValueProbability
	for _, h := range profile.ServerConfig.Headers {
		svHeaders = append(svHeaders, NameValueProbability{Name: h.Name, Value: h.Value, Probability: h.Probability, Method: h.Method})
	}
	var cookies []string
	for _, c := range profile.ServerConfig.Cookies {
		cookies = append(cookies, c.Name)
	}
	sv := HTTPC2ServerConfig{RandomVersionHeaders: profile.ServerConfig.RandomVersionHeaders, Headers: svHeaders, Cookies: cookies}
	return &HTTPC2Export{ImplantConfig: im, ServerConfig: sv}, nil
}

// c2ConfigToProtobuf 镜像 C2ConfigToProtobuf（c2profiles.go:326-412）；输入 profile 名与导出结构，返回 PB 镜像。
// 失败分支：无错误返回（上游签名即无 error）；空 cfg 由调用方保证非 nil（import 预检已保证地址有效）。
func c2ConfigToProtobuf(profileName string, cfg *HTTPC2Export) *pbHTTPC2Config {
	in := cfg.ImplantConfig
	// URL 参数与 headers 列表初始化为非 nil 空切片，与上游 make/字面量 {} 行为一致
	urls := []pbNameValue{}
	headers := []pbNameValue{}
	for _, u := range in.URLParameters {
		// 此处拷 Method；若数据来自上一轮导出，Method 已经是 ""
		urls = append(urls, pbNameValue{Name: u.Name, Value: u.Value, Probability: u.Probability, Method: u.Method})
	}
	for _, h := range in.Headers {
		headers = append(headers, pbNameValue{Name: h.Name, Value: h.Value, Probability: h.Probability, Method: h.Method})
	}
	// 先合并 Files（IsFile=true）再合并 Paths（IsFile=false），保留上游写入顺序
	segs := []pbPathSegment{}
	for _, f := range in.Files {
		segs = append(segs, pbPathSegment{IsFile: true, Value: f})
	}
	for _, s := range in.Paths {
		segs = append(segs, pbPathSegment{IsFile: false, Value: s})
	}
	im := &pbImplantConfig{
		UserAgent: in.UserAgent, ChromeBaseVersion: in.ChromeBaseVersion, MacOSVersion: in.MacOSVersion,
		NonceQueryArgChars: in.NonceQueryArgChars, NonceQueryLength: in.NonceQueryLength, NonceMode: in.NonceMode,
		MaxFileGen: in.MaxFileGen, MinFileGen: in.MinFileGen, MaxPathGen: in.MaxPathGen, MinPathGen: in.MinPathGen,
		MaxPathLength: in.MaxPathLength, MinPathLength: in.MinPathLength,
		Extensions: in.Extensions, PathSegments: segs, ExtraURLParameters: urls, Headers: headers,
	}
	svHeaders := []pbNameValue{}
	for _, h := range cfg.ServerConfig.Headers {
		svHeaders = append(svHeaders, pbNameValue{Name: h.Name, Value: h.Value, Probability: h.Probability, Method: h.Method})
	}
	cookies := []pbCookie{}
	for _, c := range cfg.ServerConfig.Cookies {
		cookies = append(cookies, pbCookie{Name: c})
	}
	sv := &pbServerConfig{RandomVersionHeaders: cfg.ServerConfig.RandomVersionHeaders, Headers: svHeaders, Cookies: cookies}
	// Name 来自 -n 命令行参数，而不是 JSON 文件内字段（导出 JSON 本身也没有 name）
	return &pbHTTPC2Config{Name: profileName, ImplantConfig: im, ServerConfig: sv}
}

// importC2ProfilePrecheck 复现 ImportC2ProfileCmd 的客户端预检：查 name 与 file 非空、非严格 Unmarshal 后直接组 Save 请求。
// 输入 -n 名、-f 路径、文件内容与 Overwrite，返回 RPC 请求；失败分支：空名/空路径 rc=1 E_ARG，JSON 类型或语法错 rc=3 E_VERIFY；不在客户端跑服务端校验。
func importC2ProfilePrecheck(profileName, filePath, fileText string, overwrite bool) (rpcSaveRequest, *labError) {
	// 与上游两条 if 对应："Invalid c2 profile name" 和 "Missing file path"
	if profileName == "" {
		return rpcSaveRequest{}, newErr(rcArg, sArg, "Invalid c2 profile name")
	}
	if filePath == "" {
		return rpcSaveRequest{}, newErr(rcArg, sArg, "Missing file path")
	}
	var cfg HTTPC2Export
	// json.Unmarshal 忽略未知字段，但字段类型不符（如 min_files 为字符串）会返回错误
	if err := json.Unmarshal([]byte(fileText), &cfg); err != nil {
		return rpcSaveRequest{}, newErr(rcVerify, sVerify, "profile json unmarshal failed")
	}
	// 不在此处调用 checkHTTPC2ConfigErrorsSim，交由模拟的服务端 SaveHTTPC2Profile 处理
	return rpcSaveRequest{Overwrite: overwrite, C2Config: c2ConfigToProtobuf(profileName, &cfg)}, nil
}

// exportC2ProfileCompact 用 json.Marshal 输出紧凑单行导出 JSON；输入导出结构，返回字符串；编码失败返回 rc=3 E_JSON。
func exportC2ProfileCompact(cfg *HTTPC2Export) (string, *labError) {
	// 上游 ExportC2ProfileCmd 写文件权限 0644 且直接覆盖；本卡只返回字符串，由调用方决定是否落盘
	b, err := json.Marshal(cfg)
	if err != nil {
		return "", newErr(rcVerify, sJSON, "profile marshal failed")
	}
	return string(b), nil
}
```

条件：只做内存转换与序列化；导入时若把结果真正交给 `saveHTTPC2ProfileSim` 仍需通过服务端校验。
检测/噪声：导出 JSON 不含 `name` 字段且空切片为 `null`；`url_parameters` 在往返后 `method` 变为 `""` 是识别“导过再导入”档案的可观测配置痕迹（仅内存计算，自身不发包）。

### 7. CheckHTTPC2ConfigErrors、coercion 与文件扩展名清洗镜像

本段复现 `server/configs/http-c2.go` 的校验链与错误原文：header 概率 coercion、server `cookies` 门槛、implant 6 个 min/max 收敛、`extensions` 非空、UA 反引号置空后报错，并提供上游定义但未接线的 `coerceFileExt`。输入 `pbHTTPC2Config` 指针，输出 header 收敛计数与错误对象；`cookies` 为空时在 implant 收敛前短路返回（退出码 1 `E_ARG`），反引号 UA 在返回错误前已被改写为 `""`。

下面代码块为 `c2profile_lab.go` 第 7/16 段：服务端校验与 coercion 状态变化。

```go
// c2profile_lab.go 第 7/16 段：CheckHTTPC2ConfigErrors 与 coercion 镜像

// 上游 http-c2.go:45-53 的错误原文；ErrMissingFiles/ErrMissingPaths 虽定义但未在校验链返回，故不列入必检路径。
const (
	msgMissingCookies    = "server config must specify at least one cookie"
	msgMissingExtensions = "implant config must specify at least one file extension"
	msgUAIllegal         = "user agent cannot contain the ` character"
	msgDupName           = "C2 Profile name is already in use"
	msgMissingName       = "C2 Profile name is required"
	msgNotFound          = "C2 Profile does not exist"
)

// coerceHeaderProbabilitySim 把 probability==0 的 header 原地改为 100；输入切片（改底层数组），返回修改条数，无失败分支。
func coerceHeaderProbabilitySim(headers []pbNameValue) int {
	changed := 0
	for i := range headers {
		if headers[i].Probability == 0 {
			// 上游打 Warnf 并置 100；>100 与负数均不在此处收敛
			headers[i].Probability = 100
			changed++
		}
	}
	return changed
}

// checkImplantConfigSim 复现 checkImplantConfig（http-c2.go:97-139）的收敛与两项报错。
// 输入可写的 implant 子配置，失败返回 rc=1 E_ARG：先收敛范围再查 extensions，反引号 UA 先清空内存值再返回错误。
func checkImplantConfigSim(c *pbImplantConfig) *labError {
	// min/max 生成范围收敛；注意这些值在植入体 httpclient.go 运行时并不参与路径段数计算
	if c.MinFileGen < 1 {
		c.MinFileGen = 1
	}
	if c.MaxFileGen < c.MinFileGen {
		c.MaxFileGen = c.MinFileGen
	}
	if c.MinPathGen < 0 {
		c.MinPathGen = 0
	}
	if c.MaxPathGen < c.MinPathGen {
		c.MaxPathGen = c.MinPathGen
	}
	// MinPathLength/MaxPathLength 才是植入体运行时实际使用的路径段数上下界
	if c.MinPathLength < 1 {
		c.MinPathLength = 1
	}
	if c.MaxPathLength < c.MinPathLength {
		c.MaxPathLength = c.MinPathLength
	}
	// 扩展名只查切片长度 ≥1，不检查空串元素或非法字符（默认就含空串 ""）
	if len(c.Extensions) < 1 {
		return newErr(rcArg, sArg, msgMissingExtensions)
	}
	// 反引号会破坏植入体模板字符串字面量；上游先置空再返回错误
	if strings.Contains(c.UserAgent, "`") {
		c.UserAgent = ""
		return newErr(rcArg, sArg, msgUAIllegal)
	}
	return nil
}

// checkHTTPC2ConfigErrorsSim 镜像 checkHTTPC2Config 调用顺序；返回收敛 header 总数与首个错误。
// 失败分支：空指针或 cookies 不足或 implant 校验失败返回 rc=1 E_ARG；cookies 失败时 implant 收敛尚未执行。
func checkHTTPC2ConfigErrorsSim(cfg *pbHTTPC2Config) (int, *labError) {
	if cfg == nil || cfg.ServerConfig == nil || cfg.ImplantConfig == nil {
		return 0, newErr(rcArg, sArg, "nil profile sub-config")
	}
	// 第 1 步：只对 server 与 implant 的 Headers 做 0→100 coercion，不含 ExtraURLParameters
	n := coerceHeaderProbabilitySim(cfg.ServerConfig.Headers) + coerceHeaderProbabilitySim(cfg.ImplantConfig.Headers)
	// 第 2 步：server cookies ≥1；失败立即返回，后续 implant min/max 收敛不会发生
	if len(cfg.ServerConfig.Cookies) < 1 {
		return n, newErr(rcArg, sArg, msgMissingCookies)
	}
	// 第 3 步：implant 范围收敛、extensions 与 UA 反引号检查
	if lerr := checkImplantConfigSim(cfg.ImplantConfig); lerr != nil {
		return n, lerr
	}
	return n, nil
}

// coerceFileExtSim 原样实现 http-c2.go:82-88 的扩展名清洗；输入原始扩展名，返回去掉非法字符与前导点的字符串。
// 本函数仅由自检调用以证明“规则存在但 checkHTTPC2ConfigErrors 未调用”，没有错误返回分支。
func coerceFileExtSim(value string) string {
	// 先按上游 fileNameExp 去掉非法字符（注意上游字符类里有两个反斜杠，含义是排除反斜杠本身）
	v := fileNameExp.ReplaceAllString(value, "")
	// 循环剥离开头所有 '.'，避免 '..hidden' 之类结果残留前导点
	for strings.HasPrefix(v, ".") {
		v = strings.TrimPrefix(v, ".")
	}
	return v
}
```

条件：只操作内存中的配置副本；测试反引号 UA 或越界收敛时若需保留原始输入，应先 `clonePB`。
检测/噪声：上游 `CheckHTTPC2ConfigErrors` 失败打 `Invalid http c2 config: %s` 错误日志，`coerceHeaderProbability` 把 0 改 100 时打 `Header %q is missing a probability, defaulting to 100` WARN 日志（含 header 名）；本段自身不写日志，由主流程或调用方决定是否记录。

### 8. 默认 Profile 生成、Save RPC 顺序与 default 回退状态机

本段生成与上游字段一致的默认 profile（`Cookies` 完整 81 项含重复项；`Files`/`Paths` 池为标注过的代表性子集，上游完整池在 `http-c2.go:319-497`），并用纯内存 map 模拟 `SaveHTTPC2Profile` 的 gRPC 判定顺序和 `SetupDefaultC2Profiles` 的补缺逻辑。输入内存存储 map 与请求参数，输出 gRPC 结果码/动作描述与错误对象；上游 `os.Exit(-1)` 在模型里以 `SIMULATED_OS_EXIT_255` 或返回码 `-1` 表示，**本程序绝不真的退出 255**。

下面代码块为 `c2profile_lab.go` 第 8/16 段：默认生成与数据库/RPC 状态机模拟。

```go
// c2profile_lab.go 第 8/16 段：默认 Profile 生成与 Save/SetupDefault 状态机

// defaultHTTPC2Cookies 完整列出 http-c2.go:236-318 的 81 个默认 Cookie 名（故意保留 authToken 等重复项，不擅自去重）。
func defaultHTTPC2Cookies() []string {
	return []string{
		"JSESSIONID", "rememberMe", "authToken", "userId", "userName", "language", "theme", "locale", "currency",
		"lastVisited", "loggedIn", "userRole", "cartId", "accessToken", "refreshToken", "consent", "notificationPreference",
		"userSettings", "sessionTimeout", "error", "errorMessage", "successMessage", "infoMessage", "warningMessage",
		"errorMessageKey", "successMessageKey", "infoMessageKey", "warningMessageKey", "sessionID", "userID", "username",
		"authToken", "rememberMe", "language", "theme", "locale", "currency", "lastVisit", "loggedIn", "userRole",
		"cartID", "accessToken", "refreshToken", "consent", "notificationPref", "userSettings", "sessionTimeout",
		"visitedPages", "favoriteItems", "searchHistory", "basketID", "promoCode", "campaignID", "referrer", "source",
		"utmCampaign", "utmSource", "utmMedium", "utmContent", "utmTerm", "deviceType", "OSVersion", "browser",
		"screenResolution", "timezone", "firstVisit", "feedbackGiven", "surveyID", "errorAlerts", "successAlerts",
		"infoAlerts", "warningAlerts", "darkMode", "emailSubscription", "privacyConsent", "PHPSESSID", "SID",
		"SSID", "APISID", "csrf-state", "AWSALBCORS",
	}
}

// generateDefaultHTTPC2ConfigSim 镜像 GenerateDefaultHTTPC2Config（141–194 行）的标量默认值。
// 输入无，返回新分配的默认 PB profile（Name="default"）；无失败分支。PathSegments 取自 8+8 代表性子集而非全量池。
func generateDefaultHTTPC2ConfigSim() *pbHTTPC2Config {
	// 教学辅助单元只放代表性子集以控制卡篇幅；上游完整 Files/Paths 池见 http-c2.go:319-497
	files := []string{"bootstrap", "static", "assets", "app", "main", "bundle", "vendor", "runtime"}
	paths := []string{"assets", "static", "public", "js", "app", "dist", "content", "media"}
	segs := make([]pbPathSegment, 0, len(files)+len(paths))
	// 与 GenerateHTTPC2DefaultPathSegment 相同：先 files(IsFile=true) 后 paths(IsFile=false)
	for _, f := range files {
		segs = append(segs, pbPathSegment{IsFile: true, Value: f})
	}
	for _, p := range paths {
		segs = append(segs, pbPathSegment{IsFile: false, Value: p})
	}
	cookies := []pbCookie{}
	for _, name := range defaultHTTPC2Cookies() {
		cookies = append(cookies, pbCookie{Name: name})
	}
	// 注意默认 Headers 只配了 GET 的 Cache-Control，ExtraURLParameters 与 implant Headers 为空非 nil 切片
	im := &pbImplantConfig{
		UserAgent: "", ChromeBaseVersion: 106, MacOSVersion: "10_15_7",
		NonceQueryArgChars: "abcdefghijklmnopqrstuvwxyz", NonceQueryLength: 1, NonceMode: "UrlParam",
		ExtraURLParameters: []pbNameValue{}, Headers: []pbNameValue{},
		MaxFileGen: 4, MinFileGen: 2, MaxPathGen: 4, MinPathGen: 2, MaxPathLength: 4, MinPathLength: 2,
		Extensions: []string{"js", "", "php"}, PathSegments: segs,
	}
	sv := &pbServerConfig{
		RandomVersionHeaders: false,
		Headers:              []pbNameValue{{Method: "GET", Name: "Cache-Control", Value: "no-store, no-cache, must-revalidate", Probability: 100}},
		Cookies:              cookies,
	}
	return &pbHTTPC2Config{Name: defProfileConst, ImplantConfig: im, ServerConfig: sv}
}

// saveHTTPC2ProfileSim 模拟 rpc-c2profile.go SaveHTTPC2Profile（58–93 行）的判定顺序与 store 写入。
// 输入内存库、保存请求与故障注入模式（"" 正常 / "load" 读库失败 / "save" 写库失败），返回 gRPC 风格码与错误。
// 失败分支：InvalidArgument（校验错或 Overwrite 空名）、AlreadyExists、NotFound（Overwrite 非 upsert）、Internal(rpcError)；写库失败返回 SIMULATED_OS_EXIT_255 而不杀进程。
func saveHTTPC2ProfileSim(store map[string]*pbHTTPC2Config, req rpcSaveRequest, failMode string) (string, *labError) {
	// 第 1 步：服务端校验与 coercion（会先改 req.C2Config 里的概率和范围）
	if req.C2Config == nil {
		return "InvalidArgument", newErr(rcArg, sArg, "nil C2Config")
	}
	if _, lerr := checkHTTPC2ConfigErrorsSim(req.C2Config); lerr != nil {
		return "InvalidArgument", lerr
	}
	// 第 2 步：req.Overwrite 且 Name 为空 → InvalidArgument（ErrMissingC2ProfileName）
	if req.Overwrite && req.C2Config.Name == "" {
		return "InvalidArgument", newErr(rcArg, sArg, msgMissingName)
	}
	// 第 3 步：LoadHTTPC2ConfigByName 的 DB 错误走 rpcError（不是 InvalidArgument）
	if failMode == "load" {
		return "Internal(rpcError)", newErr(rcNet, sInternal, "simulated db load error -> rpcError")
	}
	_, exists := store[req.C2Config.Name]
	// 第 4 步：已存在且 !Overwrite → AlreadyExists（ErrDuplicateC2ProfileName）
	if exists && !req.Overwrite {
		return "AlreadyExists", newErr(rcArg, sArg, msgDupName)
	}
	// 第 5 步：Overwrite 但不存在 → NotFound（ErrC2ProfileNotFound），覆盖不是 upsert
	if req.Overwrite && !exists {
		return "NotFound", newErr(rcArg, sArg, msgNotFound)
	}
	// 第 6 步：DB 写失败上游 log 后 os.Exit(-1) 杀掉整个 teamserver；本模拟只返回标记
	if failMode == "save" {
		return "SIMULATED_OS_EXIT_255", newErr(rcNet, sInternal, "upstream os.Exit(-1) on db save suppressed in lab")
	}
	// 正常分支：Overwrite 走上游 HTTPC2ConfigUpdate，新建走 SaveHTTPC2Config，这里统一写内存 map 副本
	store[req.C2Config.Name] = clonePB(req.C2Config)
	return "OK", nil
}

// setupDefaultC2ProfilesSim 模拟 SetupDefaultC2Profiles（server/c2/c2profile.go:30-46）。
// 输入内存库与故障模式，返回动作描述与模拟进程退出码（0 正常，-1 代表上游 os.Exit(-1)，shell 中为 255）。
func setupDefaultC2ProfilesSim(store map[string]*pbHTTPC2Config, failMode string) (string, int) {
	// 上游查库失败打 Error 后 os.Exit(-1)；本函数只把 -1 作为返回值交给测试断言
	if failMode == "load" {
		return "load-error -> os.Exit(-1)", -1
	}
	// 只有查不到或 config.Name=="" 才生成并保存；已有 default（哪怕被改过且未过 Check）原样保留
	existing, ok := store[defProfileConst]
	if ok && existing != nil && existing.Name != "" {
		return "kept-existing-default", 0
	}
	if failMode == "save" {
		return "save-error -> os.Exit(-1)", -1
	}
	// 直接写默认配置，不走 SaveHTTPC2Profile RPC 的 Overwrite 检查
	store[defProfileConst] = generateDefaultHTTPC2ConfigSim()
	return "generated-and-saved-default", 0
}
```

条件：内存 map 模拟数据库，不接触真实 `sliver.db`；测试写库失败分支必须传入 `failMode="save"` 并断言返回标记而非进程退出。
检测/噪声：真实 `SaveHTTPC2Profile` 写库失败会打 `Error:\n%s` 并终止 teamserver 进程（服务可用性层面最显著的信号），`SetupDefaultC2Profiles` 同理；正常保存只有 RPC 审计记录（受未归档拦截器与日志级别影响）。

### 9. JobConfig 结构映射、YAML 渲染与监听器生命周期模型

本段按 `server.go:111-168` 的 YAML/JSON tag 定义 `MultiplayerJobConfig`、`MTLSJobConfig`、`WGJobConfig`、`DNSJobConfig`、`HTTPJobConfig`、`JobConfig`，并提供隔离靶场单元素示例构造、安全校验（强制回环、`acme` 禁止）与 YAML 键名渲染。输入 `JobConfig`，输出 YAML 字符串或 `E_ARG`；`jobLifecycleFacts` 记录 `jobs.go` 四个 `Start*ListenerJob` 的同步/异步失败边界供自检与汇总输出引用。

下面代码块为 `c2profile_lab.go` 第 9/16 段：JobConfig YAML 键与监听器行为模型。

```go
// c2profile_lab.go 第 9/16 段：server.yaml 相关 JobConfig 结构与监听器生命周期模型

// 以下 5 个 Job 配置结构镜像 server.go:112-168；JobID 为 string，cert/key 为 []byte（序列化为 base64），
// long_poll_timeout/long_poll_jitter 为 int64 纳秒，WG 的 nport 没有下划线。
type MultiplayerJobConfig struct {
	Host      string `json:"host" yaml:"host"`
	Port      uint16 `json:"port" yaml:"port"`
	JobID     string `json:"job_id" yaml:"job_id"`
	Tailscale bool   `json:"tailscale" yaml:"tailscale"`
	WireGuard bool   `json:"wire_guard" yaml:"wire_guard"`
}

type MTLSJobConfig struct {
	Host  string `json:"host" yaml:"host"`
	Port  uint16 `json:"port" yaml:"port"`
	JobID string `json:"job_id" yaml:"job_id"`
}

type WGJobConfig struct {
	Port    uint16 `json:"port" yaml:"port"`
	NPort   uint16 `json:"nport" yaml:"nport"`
	KeyPort uint16 `json:"key_port" yaml:"key_port"`
	JobID   string `json:"job_id" yaml:"job_id"`
}

type DNSJobConfig struct {
	Domains    []string `json:"domains" yaml:"domains"`
	Canaries   bool     `json:"canaries" yaml:"canaries"`
	Host       string   `json:"host" yaml:"host"`
	Port       uint16   `json:"port" yaml:"port"`
	JobID      string   `json:"job_id" yaml:"job_id"`
	EnforceOTP bool     `json:"enforce_otp" yaml:"enforce_otp"`
}

type HTTPJobConfig struct {
	Domain          string `json:"domain" yaml:"domain"`
	Host            string `json:"host" yaml:"host"`
	Port            uint16 `json:"port" yaml:"port"`
	Secure          bool   `json:"secure" yaml:"secure"`
	Website         string `json:"website" yaml:"website"`
	Cert            []byte `json:"cert" yaml:"cert"`
	Key             []byte `json:"key" yaml:"key"`
	ACME            bool   `json:"acme" yaml:"acme"`
	JobID           string `json:"job_id" yaml:"job_id"`
	EnforceOTP      bool   `json:"enforce_otp" yaml:"enforce_otp"`
	LongPollTimeout int64  `json:"long_poll_timeout" yaml:"long_poll_timeout"`
	LongPollJitter  int64  `json:"long_poll_jitter" yaml:"long_poll_jitter"`
	RandomizeJARM   bool   `json:"randomize_jarm" yaml:"randomize_jarm"`
}

// JobConfig 对应注释 "Restart Jobs on Load" 的结构；固定提交 ServerConfig 未包含此字段。
type JobConfig struct {
	Multiplayer []*MultiplayerJobConfig `json:"multiplayer" yaml:"multiplayer"`
	MTLS        []*MTLSJobConfig        `json:"mtls,omitempty" yaml:"mtls,omitempty"`
	WG          []*WGJobConfig          `json:"wg,omitempty" yaml:"wg,omitempty"`
	DNS         []*DNSJobConfig         `json:"dns,omitempty" yaml:"dns,omitempty"`
	HTTP        []*HTTPJobConfig        `json:"http,omitempty" yaml:"http,omitempty"`
}

// sampleJobConfig 生成仅供离线展示的四类单元素 JobConfig；输入运行配置取回环地址与 <HTTP_PORT>，返回 JobConfig。
func sampleJobConfig(cfg *cardConfig) JobConfig {
	httpJob := &HTTPJobConfig{
		Domain: "cskf-lab.test", Host: cfg.C2Host, Port: uint16(cfg.HTTPPort), Secure: false,
		Website: "", Cert: nil, Key: nil, ACME: false, JobID: "lab-http-1", EnforceOTP: false,
		LongPollTimeout: 0, LongPollJitter: 0, RandomizeJARM: true,
	}
	return JobConfig{
		Multiplayer: []*MultiplayerJobConfig{},
		MTLS:        []*MTLSJobConfig{{Host: cfg.C2Host, Port: 18443, JobID: "lab-mtls-1"}},
		WG:          []*WGJobConfig{{Port: 18060, NPort: 18061, KeyPort: 18062, JobID: "lab-wg-1"}},
		DNS:         []*DNSJobConfig{{Domains: []string{"cskf-lab.test"}, Canaries: true, Host: cfg.C2Host, Port: 18053, JobID: "lab-dns-1", EnforceOTP: false}},
		HTTP:        []*HTTPJobConfig{httpJob},
	}
}

// validateJobBlock 校验辅助渲染器要求的非空与靶场安全约束；输入 JobConfig，非法返回 rc=1 E_ARG。
func validateJobBlock(jc JobConfig) *labError {
	// 本卡渲染器每类渲染第一项，故要求四类切片非空（上游 JobConfig 本身除 multiplayer 外允许 omitempty 缺省）
	if len(jc.MTLS) == 0 || len(jc.WG) == 0 || len(jc.DNS) == 0 || len(jc.HTTP) == 0 {
		return newErr(rcArg, sArg, "lab renderer requires one mtls/wg/dns/http entry")
	}
	// 靶场禁 ACME（外部申请 + :80 监听），HTTP 绑定地址仅允许回环
	if jc.HTTP[0].ACME {
		return newErr(rcArg, sArg, "acme forbidden in isolated lab")
	}
	h := jc.HTTP[0]
	if h.Host != "127.0.0.1" && h.Host != "::1" {
		return newErr(rcArg, sArg, "http job host must be loopback")
	}
	// 域名只允许 .test 保留后缀或显式回环 localhost，端口均不得为 0
	if !(strings.HasSuffix(h.Domain, ".test") || h.Domain == "localhost") || h.Port == 0 || jc.MTLS[0].Port == 0 || jc.WG[0].Port == 0 || jc.DNS[0].Port == 0 {
		return newErr(rcArg, sArg, "invalid .test domain or zero listener port")
	}
	return nil
}

// renderJobConfigYAML 把 JobConfig 单元素组合渲染为纯 YAML 键名文本；输入 JobConfig，输出字符串（先经校验返回 E_ARG）。
func renderJobConfigYAML(jc JobConfig) (string, *labError) {
	// 先过安全校验，确保任何路径都不会把非回环 host 或 acme:true 渲染成可粘贴配置
	if lerr := validateJobBlock(jc); lerr != nil {
		return "", lerr
	}
	m, w, d, h := jc.MTLS[0], jc.WG[0], jc.DNS[0], jc.HTTP[0]
	// %q 生成双引号字符串（简单 ASCII 下与 YAML 双引号标量兼容），%d 兼容 uint16/int64，%t 输出布尔
	out := fmt.Sprintf(`# JobConfig YAML tags (not a ServerConfig field in fixed commit)
mtls:
  - host: %q
    port: %d
    job_id: %q
wg:
  - port: %d
    nport: %d
    key_port: %d
    job_id: %q
dns:
  - domains: [%q]
    canaries: %t
    host: %q
    port: %d
    job_id: %q
    enforce_otp: %t
http:
  - domain: %q
    host: %q
    port: %d
    secure: %t
    website: %q
    cert: null
    key: null
    acme: %t
    job_id: %q
    enforce_otp: %t
    long_poll_timeout: %d
    long_poll_jitter: %d
    randomize_jarm: %t
`, m.Host, m.Port, m.JobID, w.Port, w.NPort, w.KeyPort, w.JobID, d.Domains[0], d.Canaries, d.Host, d.Port, d.JobID, d.EnforceOTP,
		h.Domain, h.Host, h.Port, h.Secure, h.Website, h.ACME, h.JobID, h.EnforceOTP, h.LongPollTimeout, h.LongPollJitter, h.RandomizeJARM)
	return out, nil
}

// jobLifecycleFacts 汇总 jobs.go 四类监听器的创建/失败时机；输入无，返回说明 map，无失败分支。
func jobLifecycleFacts() map[string]string {
	return map[string]string{
		"mtls": "StartMutualTLSListener 绑定失败同步返回 (nil,err)，不建 Job；JobCtrl 关闭只停监听不断既有连接",
		"wg":   "StartWGListener(UDP Port/NPort/KeyPort) 失败同步返回不建 Job；订阅 WireGuardNewPeer；停止 done 无缓冲有阻塞风险",
		"dns":  "先注册 Protocol=udp 的 Job 再 goroutine ListenAndServe；失败记日志并发 JobCtrl 异步移除；jobs.go 未引用 EnforceOTP",
		"http": "StartHTTPListener setup 失败同步返回；ACME 额外起 :80 禁用于靶场；证书/ListenAndServeTLS 失败在 goroutine 内 sync.Once 清理并 Jobs.Remove",
	}
}
```

条件：仅渲染与校验内存中的 `JobConfig` 示例；不要把输出顶层 `mtls:`/`http:` 直接贴进 `server.yaml` 期望 `ServerConfig` 自动重启监听器。
检测/噪声：真实执行这些 Job 时，失败分别表现为 gRPC 同步错误（mTLS/WG/HTTP setup）或先建后删的 Job 短暂存在加内部 `DNS listener error`/`http listener error` 日志；`acme` 启用还会带来 `:80` 监听与出站 ACME 连接。

### 10. generate 高级选项校验与 HTTP C2 解析（含代理回退）

本段定义 `generate` flag 的离线模型 `genFlags`（含 6 个协议地址、`--key-exchange`/`--tcp-comms`、`--reconnect`/`--poll-timeout`/`--max-errors`、`--strategy`、`--c2profile`、`--all-protocols`/`--include-*` 与 6 个 `--limit-*`）和输出计划 `genPlan`，并实现 `hasValidC2AdvancedOptions` 与 `ParseHTTPc2`（含 `fallback=true` 追加直连 URL）。输入参数字符串，输出端点列表；scheme 非法、高级选项格式错误、代理 scheme/端口非法返回退出码 1 `E_ARG`。

下面代码块为 `c2profile_lab.go` 第 10/16 段：generate 模型与 HTTP C2 URL 解析。

```go
// c2profile_lab.go 第 10/16 段：generate flag 模型与 ParseHTTPc2 高级选项解析

// genFlags 对应 generate 命令相关 flag；Reconnect/PollTimeout 单位秒，MaxErrors 与 WG 两端口为无符号整数。
type genFlags struct {
	MTLS, WG, HTTP, DNS, NamedPipe, TCPPivot string
	Strategy, C2Profile, TargetOS             string
	KeyExchange, TCPComms                     uint32
	Reconnect, PollTimeout                    int64
	MaxErrors                                 uint32
	AllProtocols, IncMTLS, IncHTTP, IncWG      bool
	IncDNS, IncNamePipe, IncTCP               bool
	LimitDomainJoined                         bool
	LimitHostname, LimitUsername              string
	LimitDatetime, LimitFileExists, LimitLocale string
}

// c2Endpoint 对应 clientpb.ImplantC2 的 URL 与 Priority 两字段；URL 存字符串快照避免回退逻辑改写指针内容。
type c2Endpoint struct {
	URL      string
	Priority int
}

// genPlan 汇总离线生成计划；字段名对齐 ImplantConfig（含 IncludeNamePipe、BeaconInterval/Jitter 纳秒）。
type genPlan struct {
	IncludeMTLS, IncludeHTTP, IncludeWG, IncludeDNS, IncludeNamePipe, IncludeTCP bool
	HTTPC2ConfigName, ConnectionStrategy, PreviewCmd                             string
	WGKeyExchangePort, WGTcpCommsPort                                            uint32
	ReconnectInterval, PollTimeout                                               int64
	MaxConnectionErrors                                                          uint32
	BeaconInterval, BeaconJitter                                                 int64
	Endpoints                                                                    []c2Endpoint
	Limits                                                                       map[string]any
}

// defaultGenFlags 给出本卡演示初值；reconnect/poll-timeout/max-errors 与 generate.go 常量一致，WG 端口默认以未归档 flag 注册为准（待核实）。
func defaultGenFlags() genFlags {
	// KeyExchange/TCPComms 这里填 1337/8888 仅作演示，不宣称是 cobra flag 默认值
	return genFlags{TargetOS: "linux", Reconnect: 60, PollTimeout: 360, MaxErrors: 1000, KeyExchange: 1337, TCPComms: 8888}
}

// hasValidC2AdvancedOptionsSim 镜像 generate.go:1263-1331；输入查询参数，非法选项返回 rc=1 E_ARG。
func hasValidC2AdvancedOptionsSim(options url.Values) *labError {
	for key, value := range options {
		// 上游拒绝 len(value)>1 并直接取 value[0]；本卡对合成 0 长切片做保护性跳过
		if len(value) > 1 {
			return newErr(rcArg, sArg, "too many values for advanced option "+key)
		}
		if len(value) == 0 {
			continue
		}
		v := value[0]
		switch key {
		case "net-timeout", "tls-timeout", "poll-timeout", "timeout", "retry-wait":
			if _, err := time.ParseDuration(v); err != nil {
				return newErr(rcArg, sArg, "invalid duration option "+key)
			}
		case "max-errors", "retry-count", "workers-per-resolver":
			if _, err := strconv.Atoi(v); err != nil {
				return newErr(rcArg, sArg, "invalid int option "+key)
			}
		case "driver":
			// 上游代码只放行 "wininet"（即便报错文案提到 empty）；未指定 key 时不会进入本 case
			if v != "wininet" {
				return newErr(rcArg, sArg, "driver option must be wininet")
			}
		case "force-http", "disable-accept-header", "disable-upgrade-header", "ask-proxy-creds":
			if v != "true" && v != "false" {
				return newErr(rcArg, sArg, "boolean option must be true or false: "+key)
			}
		case "proxy":
			pu, err := url.Parse(v)
			if err != nil || (pu.Scheme != "http" && pu.Scheme != "https" && pu.Scheme != "socks5") {
				return newErr(rcArg, sArg, "proxy scheme must be http, https or socks5")
			}
			if pu.Port() != "" {
				pn, perr := strconv.Atoi(pu.Port())
				if perr != nil || pn <= 0 || pn > 65535 {
					return newErr(rcArg, sArg, "proxy port out of range")
				}
			}
		default:
			// proxy-username/password、host-header、force-resolv-conf、resolvers 等原样透传
		}
	}
	return nil
}

// uriWithoutProxyOptionsSim 原地移除 5 个代理相关查询键；输入 *url.URL，无返回值，无失败分支。
func uriWithoutProxyOptionsSim(u *url.URL) {
	// 上游删除 proxy、proxy-username、proxy-password、ask-proxy-creds、fallback 后重新编码 RawQuery
	q := u.Query()
	for _, k := range []string{"proxy", "proxy-username", "proxy-password", "ask-proxy-creds", "fallback"} {
		q.Del(k)
	}
	u.RawQuery = q.Encode()
}

// parseHTTPc2Sim 镜像 ParseHTTPc2（generate.go:1345-1388）；输入逗号分隔参数，返回端点切片。
// 失败分支：url.Parse 错误、非 http/https scheme 或高级选项不合法均返回 rc=1 E_ARG。
func parseHTTPc2Sim(args string) ([]c2Endpoint, *labError) {
	out := []c2Endpoint{}
	if args == "" {
		return out, nil
	}
	all := strings.Split(args, ",")
	for index, arg := range all {
		var u *url.URL
		var err error
		// 仅用小写副本判断前缀；真正 Parse 原始 arg 以保留路径与参数大小写，缺省补 https://
		low := strings.ToLower(arg)
		if strings.HasPrefix(low, "http://") || strings.HasPrefix(low, "https://") {
			u, err = url.Parse(arg)
		} else {
			u, err = url.Parse("https://" + arg)
		}
		if err != nil {
			return nil, newErr(rcArg, sArg, "http c2 url parse failed")
		}
		// 去掉路径末尾一个 '/' 并校验 scheme
		u.Path = strings.TrimSuffix(u.Path, "/")
		if u.Scheme != "http" && u.Scheme != "https" {
			return nil, newErr(rcArg, sArg, "invalid http(s) scheme: "+u.Scheme)
		}
		if lerr := hasValidC2AdvancedOptionsSim(u.Query()); lerr != nil {
			return nil, lerr
		}
		// 先快照带代理的 URL 字符串，再按需原地改 u 生成回退直连 URL（顺序与上游一致）
		out = append(out, c2Endpoint{URL: u.String(), Priority: index})
		q := u.Query()
		if strings.ToLower(q.Get("fallback")) == "true" && q.Has("proxy") && strings.ToLower(q.Get("driver")) != "wininet" {
			uriWithoutProxyOptionsSim(u)
			out = append(out, c2Endpoint{URL: u.String(), Priority: index + len(all)})
		}
	}
	return out, nil
}
```

条件：只解析字符串，不发起代理或 C2 连接；示例代理地址仅用回环或 `.test`。
检测/噪声：高级选项非法在真实客户端 `generate` 时返回报错而不生成载荷；配置 `fallback=true` 的 implant 在代理失败时可能产生绕过重定向的**直连回环/内网 C2 流量**（直连 URL 剥离了 proxy 参数但保留其他高级参数）。

### 11. 其余五类 C2 解析器与 buildGeneratePlan 计划汇总

本段用一个共享小写 URL 列表解析器承载 `ParseMTLSc2`/`ParseWGc2`/`ParseDNSc2`/`ParseTCPPivotc2`（默认端口与高级选项开关各不相同），单独实现 `ParseNamedPipec2`（双次去前导 `/`、非 `/pipe/` 需确认），并由 `buildGeneratePlan` 汇总客户端校验、服务端 `Include*` 逻辑或、`HTTPC2ConfigName` 默认值与 ns 换算。输入 `genFlags` 与已知 profile 集合，输出 `genPlan`；失败分支覆盖 6 协议全空、非 Windows 命名管道、非法 strategy、指定 profile 不存在（`E_NOT_FOUND` 退出 1，不静默回退 `default`）。

下面代码块为 `c2profile_lab.go` 第 11/16 段：六类 C2 解析器与生成计划汇总。

```go
// c2profile_lab.go 第 11/16 段：mTLS/WG/DNS/命名管道/TCP pivot 解析与生成计划

// parseLowerC2ListSim 抽取 MTLS/WG/DNS/TCPPivot 的共同小写解析逻辑；输入逗号串、scheme、默认端口与是否校验高级选项。
// 返回端点列表；URL 解析失败、scheme 不符或高级选项失败返回 rc=1 E_ARG。
func parseLowerC2ListSim(args, scheme string, defPort int, checkOpts bool) ([]c2Endpoint, *labError) {
	out := []c2Endpoint{}
	if args == "" {
		return out, nil
	}
	for index, raw := range strings.Split(args, ",") {
		// 上游对整段 arg 做 ToLower（DNS 因此连查询参数值也变小写）
		arg := strings.ToLower(raw)
		text := arg
		if !strings.HasPrefix(arg, scheme+"://") {
			text = scheme + "://" + arg
		}
		u, err := url.Parse(text)
		if err != nil || u.Scheme != scheme {
			return nil, newErr(rcArg, sArg, "invalid "+scheme+" c2 url")
		}
		if defPort > 0 && u.Port() == "" {
			// 与上游一致用 fmt.Sprintf 拼接 Hostname；IPv6 无括号拼接的上游格式风险不在此处改写
			u.Host = fmt.Sprintf("%s:%d", u.Hostname(), defPort)
		}
		if checkOpts {
			if lerr := hasValidC2AdvancedOptionsSim(u.Query()); lerr != nil {
				return nil, lerr
			}
		}
		out = append(out, c2Endpoint{URL: u.String(), Priority: index})
	}
	return out, nil
}

// parseMTLSc2 解析 --mtls（默认端口 8888、不查高级选项）；输入参数串，返回端点或 rc=1 E_ARG。
func parseMTLSc2(args string) ([]c2Endpoint, *labError) {
	return parseLowerC2ListSim(args, "mtls", defaultMTLSLPort, false)
}

// parseWGc2 解析 --wg（默认端口 53、不查高级选项）；输入参数串，返回端点或 rc=1 E_ARG。
func parseWGc2(args string) ([]c2Endpoint, *labError) {
	return parseLowerC2ListSim(args, "wg", defaultWGLPort, false)
}

// parseDNSc2Sim 解析 --dns（scheme dns、无默认端口补齐、校验高级选项）；输入参数串，返回端点或 rc=1 E_ARG。
func parseDNSc2Sim(args string) ([]c2Endpoint, *labError) {
	return parseLowerC2ListSim(args, "dns", 0, true)
}

// parseTCPPivotSim 解析 --tcp-pivot：先把 tcp-pivot:// 换成 tcppivot:// 再走共享解析器（默认端口 9898）。
func parseTCPPivotSim(args string) ([]c2Endpoint, *labError) {
	if args == "" {
		return []c2Endpoint{}, nil
	}
	parts := strings.Split(strings.ToLower(args), ",")
	for i := range parts {
		parts[i] = strings.Replace(parts[i], "tcp-pivot://", "tcppivot://", 1)
	}
	return parseLowerC2ListSim(strings.Join(parts, ","), "tcppivot", defaultTCPPivotPort, false)
}

// parseNamedPipeSim 镜像 ParseNamedPipec2（1426–1467 行）；输入参数串与是否同意非标准路径（代替上游 forms.Confirm 交互）。
// 失败分支：解析/scheme 错误或路径不以 /pipe/ 开头且未确认时返回 rc=1 E_ARG；空参数返回空切片。
func parseNamedPipeSim(args string, confirmNonStd bool) ([]c2Endpoint, *labError) {
	out := []c2Endpoint{}
	if args == "" {
		return out, nil
	}
	for index, raw := range strings.Split(args, ",") {
		// 上游小写化后替换反斜杠并连续 TrimPrefix 两次 '/'，非 /pipe/ 前缀走交互确认
		arg := strings.ToLower(raw)
		arg = strings.TrimPrefix(strings.TrimPrefix(strings.ReplaceAll(arg, "\\", "/"), "/"), "/")
		text := arg
		if !strings.HasPrefix(arg, "namedpipe://") {
			text = "namedpipe://" + arg
		}
		u, err := url.Parse(text)
		if err != nil || u.Scheme != "namedpipe" {
			return nil, newErr(rcArg, sArg, "invalid namedpipe url")
		}
		if !strings.HasPrefix(u.Path, "/pipe/") && !confirmNonStd {
			return nil, newErr(rcArg, sArg, "invalid namedpipe path: "+u.Path)
		}
		out = append(out, c2Endpoint{URL: u.String(), Priority: index})
	}
	return out, nil
}

// buildGeneratePlan 复现 parseCompileFlags 主要分支与服务端 Include* 逻辑或；输入配置、flag 模型与已知 profile 名集合。
// 返回 genPlan；失败分支：6 协议全空、命名管道非 Windows 目标、非法 strategy 为 rc=1 E_ARG；指定 profile 不在集合为 rc=1 E_NOT_FOUND（不回退 default）。
func buildGeneratePlan(cfg *cardConfig, gf genFlags, knownProfiles map[string]bool) (genPlan, *labError) {
	// 六个主 C2 参数全空直接拒绝
	if gf.MTLS == "" && gf.WG == "" && gf.HTTP == "" && gf.DNS == "" && gf.NamedPipe == "" && gf.TCPPivot == "" {
		return genPlan{}, newErr(rcArg, sArg, "must specify at least one C2 protocol flag")
	}
	if gf.NamedPipe != "" && strings.ToLower(gf.TargetOS) != "windows" {
		return genPlan{}, newErr(rcArg, sArg, "Named pipe pivoting can only be used in Windows.")
	}
	switch gf.Strategy {
	case "", "s", "r", "rd": // 空串在运行时走 default 分支，与顺序策略 "s" 一致
	default:
		return genPlan{}, newErr(rcArg, sArg, "Invalid connection strategy: "+gf.Strategy)
	}
	// --c2profile 空才回退 default；非空但服务端查不到时 Generate 返回 rpcError，不回退 default
	prof := gf.C2Profile
	if prof == "" {
		prof = defProfileConst
	}
	if knownProfiles != nil && !knownProfiles[prof] {
		return genPlan{}, newErr(rcArg, sNotFound, "HTTPC2ConfigName not found (no default fallback): "+prof)
	}
	// 顺序调用 6 个解析器；命名管道在非交互离线模式一律传 confirmNonStd=false
	mtls, lerr := parseMTLSc2(gf.MTLS)
	if lerr != nil { return genPlan{}, lerr }
	wg, lerr := parseWGc2(gf.WG)
	if lerr != nil { return genPlan{}, lerr }
	ht, lerr := parseHTTPc2Sim(gf.HTTP)
	if lerr != nil { return genPlan{}, lerr }
	dns, lerr := parseDNSc2Sim(gf.DNS)
	if lerr != nil { return genPlan{}, lerr }
	pipe, lerr := parseNamedPipeSim(gf.NamedPipe, false)
	if lerr != nil { return genPlan{}, lerr }
	tcp, lerr := parseTCPPivotSim(gf.TCPPivot)
	if lerr != nil { return genPlan{}, lerr }
	// 客户端 --include-*/--all-protocols 与 C2 列表按服务端 rpc-generate.go 的 || 语义合并
	all := gf.AllProtocols
	incMTLS, incHTTP, incWG := all || gf.IncMTLS || len(mtls) > 0, all || gf.IncHTTP || len(ht) > 0, all || gf.IncWG || len(wg) > 0
	incDNS, incPipe, incTCP := all || gf.IncDNS || len(dns) > 0, all || gf.IncNamePipe || len(pipe) > 0, all || gf.IncTCP || len(tcp) > 0
	eps := append(append(append(append(append(mtls, wg...), ht...), dns...), pipe...), tcp...)
	// 时间参数换算：Reconnect/PollTimeout 秒转 ns；BeaconInterval 秒转 ns，BeaconJitter 按百分比折算成单边抖动幅度 ns
	bNs := int64(cfg.BeaconInterval) * int64(time.Second)
	preview := fmt.Sprintf("generate --http http://%s --c2profile %s --strategy %s --reconnect %d --poll-timeout %d --max-errors %d",
		net.JoinHostPort(cfg.C2Host, strconv.Itoa(cfg.HTTPPort)), prof, gf.Strategy, gf.Reconnect, gf.PollTimeout, gf.MaxErrors)
	return genPlan{
		IncludeMTLS: incMTLS, IncludeHTTP: incHTTP, IncludeWG: incWG, IncludeDNS: incDNS, IncludeNamePipe: incPipe, IncludeTCP: incTCP,
		HTTPC2ConfigName: prof, ConnectionStrategy: gf.Strategy, PreviewCmd: preview,
		WGKeyExchangePort: gf.KeyExchange, WGTcpCommsPort: gf.TCPComms,
		ReconnectInterval: gf.Reconnect * int64(time.Second), PollTimeout: gf.PollTimeout * int64(time.Second), MaxConnectionErrors: gf.MaxErrors,
		BeaconInterval: bNs, BeaconJitter: bNs * int64(cfg.Jitter) / 100, Endpoints: eps,
		Limits: map[string]any{"limit-domainjoined": gf.LimitDomainJoined, "limit-hostname": gf.LimitHostname,
			"limit-username": gf.LimitUsername, "limit-datetime": gf.LimitDatetime, "limit-fileexists": gf.LimitFileExists, "limit-locale": gf.LimitLocale},
	}, nil
}
```

条件：只生成离线计划与一条预览命令字符串（绝不执行 `generate` 或连接 RPC）；`named-pipe` 目标平台由 `TargetOS` 指定（默认 `linux`，非 Windows 拒绝）。
检测/噪声：真实 `generate` 会在团队服务器审计里留下 RPC 调用记录（若 RPC 拦截器存在，见来源说明差异）并加载对应 `HTTPC2ConfigName` 的 profile；`Include*` 为 OR 语义，仅传 `--include-http` 不能替代 `--http` 地址产生 HTTP C2 URL。

### 12. URI 路径、nonce 与植入体请求头概率模拟

本段用显式种子 `rand.Rand` 复现植入体 `randomPath`（按 `MinPathLength`/`MaxPathLength` 抽**段数**，`ext==""` 不拼文件名）、`NonceQueryArgument`（UrlParam 与路径替换两种模式、动态循环上限插字母）与 `newHTTPRequest` 的 header/url_parameter 概率与 `Method` 过滤逻辑。输入确定性随机源与配置，输出路径段、URI 字符串或 header/query 集合；空 `files`/`extensions`/`NonceQueryArgChars` 或 `max<min` 在上游会 panic，本卡改为返回 `E_ARG` 保护自检进程。

下面代码块为 `c2profile_lab.go` 第 12/16 段：植入体侧路径、nonce 与请求头生成模拟。

```go
// c2profile_lab.go 第 12/16 段：植入体 URI、nonce 与 header/url_parameter 概率模拟

// httpSim 保存模拟器随机源与进程级缓存的 Server 版本头；对应 http.go 的 serverVersionHeader 包级缓存。
type httpSim struct {
	rng               *rand.Rand
	cachedServerHeader string
}

// newHTTPSim 用固定种子构造确定性模拟器（便于自检复现）；输入种子，返回 *httpSim，无失败分支。
func newHTTPSim(seed int64) *httpSim { return &httpSim{rng: rand.New(rand.NewSource(seed))} }

// simServerHeaderValue 模拟 getServerHeader（http.go:158-168）：只在首次调用时随机生成 Apache 或 nginx 字符串并缓存。
// 输入模拟器状态，返回字符串；无失败分支。注意开启 random_version_headers 后同一进程该值不变。
func simServerHeaderValue(s *httpSim) string {
	if s.cachedServerHeader == "" {
		// Intn(2)==0 选 Apache/2.4.<0..47> (Unix)，否则 nginx/1.<0..20>.<0..7> (Ubuntu)
		if s.rng.Intn(2) == 0 {
			s.cachedServerHeader = fmt.Sprintf("Apache/2.4.%d (Unix)", s.rng.Intn(48))
		} else {
			s.cachedServerHeader = fmt.Sprintf("nginx/1.%d.%d (Ubuntu)", s.rng.Intn(21), s.rng.Intn(8))
		}
	}
	return s.cachedServerHeader
}

// simRandomPath 复现 httpclient.go:653-674 randomPath；输入目录段池、文件名池、扩展名与段数范围，返回路径段切片。
// 失败分支：上游对空 files/exts 或 max<min 会 panic，本卡返回 rc=1 E_ARG 以保护进程。
func simRandomPath(rng *rand.Rand, paths, files, exts []string, minL, maxL int) ([]string, *labError) {
	if len(files) == 0 || len(exts) == 0 || maxL < minL || minL < 0 {
		return nil, newErr(rcArg, sArg, "invalid path pools or length range")
	}
	gen := []string{}
	// 关键差异：段数取 MinPathLength/MaxPathLength（不是 MinPathGen），段值从 paths（IsFile=false）抽取
	if len(paths) > 0 {
		n := rng.Intn(maxL-minL+1) + minL
		for i := 0; i < n; i++ {
			gen = append(gen, paths[rng.Intn(len(paths))])
		}
	}
	// 抽一个文件名与一个扩展名；ext 为空串时不追加文件名，URL 以目录段结尾
	filename := files[rng.Intn(len(files))]
	ext := exts[rng.Intn(len(exts))]
	if ext != "" {
		gen = append(gen, fmt.Sprintf("%s.%s", filename, ext))
	}
	return gen, nil
}

// simNonceArgument 复现 NonceQueryArgument（httpclient.go:201-231）；输入 URI、nonce、模式、字符表与参数名长度，返回新 URI。
// 失败分支：chars 为空（上游 Intn(0) panic）或 URI 解析失败返回 rc=1 E_ARG；qLen<=0 时参数名为空串（与上游循环一致）。
func simNonceArgument(s *httpSim, rawURI string, nonce uint64, nonceMode, chars string, qLen int) (string, *labError) {
	if chars == "" {
		return "", newErr(rcArg, sArg, "empty NonceQueryArgChars would panic upstream")
	}
	u, err := url.Parse(rawURI)
	if err != nil {
		return "", newErr(rcArg, sArg, "bad base uri")
	}
	// 十进制 nonce 串随机插入字母；for 条件每次重掷 Intn(3)，故循环次数为动态 0–3 次（上游原样写法）
	argVal := strconv.FormatUint(nonce, 10)
	for i := 0; i < s.rng.Intn(3); i++ {
		pos := s.rng.Intn(len(argVal))
		ch := string(chars[s.rng.Intn(len(chars))])
		argVal = argVal[:pos] + ch + argVal[pos:]
	}
	if nonceMode == "UrlParam" {
		// UrlParam 模式用 values.Add 追加新键（不与既有键去重），参数名长度 qLen 取负或 0 时键名为 ""
		q := u.Query()
		var kb strings.Builder
		for i := 0; i < qLen; i++ {
			kb.WriteByte(chars[s.rng.Intn(len(chars))])
		}
		q.Add(kb.String(), argVal)
		u.RawQuery = q.Encode() // Encode 按参数名排序并做 URL 转义
		return u.String(), nil
	}
	// 非 UrlParam（通常写 Url 或任何其他字符串）走 path 分支：切分 / 后随机替换一段，末段保留原扩展名
	segs := strings.Split(u.Path, "/")
	ext := path.Ext(segs[len(segs)-1])
	idx := s.rng.Intn(len(segs))
	segs[idx] = argVal
	if idx == len(segs)-1 {
		segs[idx] += ext
	}
	// 注意 idx==0 时替换的是前导空串，Join 结果会丢失开头的 '/'（与上游行为一致）
	u.Path = strings.Join(segs, "/")
	return u.String(), nil
}

// simImplantHeaders 复现 newHTTPRequest 的 Headers 与 ExtraURLParameters 循环；输入方法、两组列表，返回 header map 与 query values。
// 概率只在 0 < p 时掷 1..99 骰子，因此 p<=0 与 p>=100 都必发；同名用 Set 覆盖（与 req.Header.Set / queryParams.Set 一致）。
func simImplantHeaders(rng *rand.Rand, method string, headers, params []NameValueProbability) (map[string]string, url.Values) {
	hm := map[string]string{}
	q := url.Values{}
	// header 先检查 Method（空串匹配所有方法），再按概率决定是否写入
	for _, h := range headers {
		if h.Method != "" && h.Method != method {
			continue
		}
		if 0 < h.Probability && h.Probability < rng.Intn(99)+1 {
			continue // 仅当 0<p<roll 时跳过（与 if probability < roll 等价）
		}
		hm[h.Name] = h.Value
	}
	// URL 参数逻辑相同，命中后写入 query values；Encode 由调用方序列化时触发
	for _, p := range params {
		if p.Method != "" && p.Method != method {
			continue
		}
		if 0 < p.Probability && p.Probability < rng.Intn(99)+1 {
			continue
		}
		q.Set(p.Name, p.Value)
	}
	return hm, q
}
```

条件：路径池/文件名池/字符表非空、`max>=min`；本段只构造字符串，不发 HTTP 请求。
检测/噪声：真实抓包可见 2–4 个（默认）短目录段、约 1/3 概率缺少文件名的纯目录结尾、单字母或指定长度参数名的 nonce（十进制数字夹 `a-z` 字母）以及固定/概率出现的自定义头与 URL 参数。

### 13. 服务端响应头、JARM 与心跳抖动参数模拟

本段模拟服务端 `DefaultRespHeaders`（`c2Config[0]` 头来源、`Method` 不检查、匿名用 `http_default.headers`、查 profile 失败挂起）、`randomize_jarm`（启动时选定一次 TLS 1.0/1.1 下限与 8–22 个 cipher 含现代 ECDHE-RSA 保底）以及 `beacon.Duration()` 单边抖动、`GetInterval` 覆盖 bug 与 `BeaconRegister` ProtoJSON 预览。输入随机源/模拟器与配置参数，输出响应头 map、结果标签、TLS 参数或数值；无网络副作用。

下面代码块为 `c2profile_lab.go` 第 13/16 段：服务端响应头、TLS/JARM 与心跳时间模拟。

```go
// c2profile_lab.go 第 13/16 段：DefaultRespHeaders、randomize_jarm 与 beacon 时间模型

// simServerHeaders 模拟 DefaultRespHeaders 中间件；输入首个加载 profile 的 server 配置、匿名默认头、会话与查库失败标志。
// 返回 (响应头 map, 后续动作标签)；已认证但 profile 查库失败返回 (nil, "hang-no-next") 表示上游未调用 next.ServeHTTP。
func simServerHeaders(s *httpSim, firstSrv *pbServerConfig, anonHeaders []pbNameValue, hasSession, profileLoadErr bool) (map[string]string, string) {
	// 会话存在但按会话 profile 名查库失败时，上游打 Debug 后直接 return，既不写头也不进 handler
	if hasSession && (profileLoadErr || firstSrv == nil) {
		return nil, "hang-no-next"
	}
	h := map[string]string{}
	headers := anonHeaders
	// 已认证 profile 分支：上游此处读 s.c2Config[0]（首个加载的 profile）而非会话自身 profile 的配置
	if hasSession {
		headers = firstSrv.Headers
		if firstSrv.RandomVersionHeaders {
			h["Server"] = simServerHeaderValue(s) // 进程级缓存值，非每次请求重抽
		}
	}
	// 服务端循环不检查 header.Method；概率条件为 0<p<100 才掷骰，故 p<=0 或 p>=100 均发送
	for _, item := range headers {
		if item.Probability > 0 && item.Probability < 100 {
			if item.Probability < s.rng.Intn(99)+1 {
				continue
			}
		}
		h[item.Name] = item.Value
	}
	return h, "next-called"
}

// tlsSimProfile 只保存 JARM 相关的最小版本与 cipher 列表，避免复制含锁的 tls.Config。
type tlsSimProfile struct {
	MinVersion   uint16
	CipherSuites []uint16
}

// simJARM 模拟 randomize_jarm=true 时在监听器启动阶段生成一次的 TLS 参数（http.go:265-337）。
// 输入随机源，返回 tlsSimProfile；MinVersion 25% 为 TLS1.0、75% 为 TLS1.1，最终 cipher 数 8–22 且必含至少一个现代 ECDHE-RSA。
func simJARM(rng *rand.Rand) tlsSimProfile {
	// 上游 22 个候选 cipher（含 RC4、3DES 等老旧套件），数值与 crypto/tls 常量一致
	all := []uint16{
		tls.TLS_RSA_WITH_RC4_128_SHA, tls.TLS_RSA_WITH_3DES_EDE_CBC_SHA, tls.TLS_RSA_WITH_AES_128_CBC_SHA,
		tls.TLS_RSA_WITH_AES_256_CBC_SHA, tls.TLS_RSA_WITH_AES_128_CBC_SHA256, tls.TLS_RSA_WITH_AES_128_GCM_SHA256,
		tls.TLS_RSA_WITH_AES_256_GCM_SHA384, tls.TLS_ECDHE_ECDSA_WITH_RC4_128_SHA, tls.TLS_ECDHE_ECDSA_WITH_AES_128_CBC_SHA,
		tls.TLS_ECDHE_ECDSA_WITH_AES_256_CBC_SHA, tls.TLS_ECDHE_RSA_WITH_RC4_128_SHA, tls.TLS_ECDHE_RSA_WITH_3DES_EDE_CBC_SHA,
		tls.TLS_ECDHE_RSA_WITH_AES_128_CBC_SHA, tls.TLS_ECDHE_RSA_WITH_AES_256_CBC_SHA, tls.TLS_ECDHE_ECDSA_WITH_AES_128_CBC_SHA256,
		tls.TLS_ECDHE_RSA_WITH_AES_128_CBC_SHA256, tls.TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256, tls.TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256,
		tls.TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384, tls.TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384,
		tls.TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305_SHA256, tls.TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305_SHA256,
	}
	// 先 Fisher-Yates 打乱，再截前 Intn(14)+8（8..21）个元素
	rng.Shuffle(len(all), func(i, j int) { all[i], all[j] = all[j], all[i] })
	n := rng.Intn(len(all)-8) + 8
	sel := append([]uint16(nil), all[:n]...)
	// MinVersion：switch Intn(4) case 0/1/2 均落 TLS1.1（75%），default 为 TLS1.0（25%）
	minVer := uint16(tls.VersionTLS11)
	if rng.Intn(4) == 3 {
		minVer = tls.VersionTLS10
	}
	// modernCiphers 四个保底候选（0xc027、0xc02f、0xc030、0xcca8），不在选择里就随机追加一个
	modern := []uint16{tls.TLS_ECDHE_RSA_WITH_AES_128_CBC_SHA256, tls.TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256, tls.TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384, tls.TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305_SHA256}
	found := false
	for _, c := range sel {
		for _, m := range modern {
			if c == m {
				found = true
			}
		}
	}
	if !found {
		sel = append(sel, modern[rng.Intn(len(modern))]) // 追加后长度最多为 22
	}
	return tlsSimProfile{MinVersion: minVer, CipherSuites: sel}
}

// simBeaconDuration 复现 beacon.go Duration()：Interval + [0, Jitter) 单边正抖动；输入 interval/jitter 纳秒，返回时间间隔。
func simBeaconDuration(rng *rand.Rand, intervalNs, jitterNs int64) time.Duration {
	// 只有 0 < Jitter 才抽 Int63n(Jitter)，避免对 0 或负参数调用 Int63n 触发 panic
	jitter := int64(0)
	if jitterNs > 0 {
		jitter = rng.Int63n(jitterNs)
	}
	return time.Duration(intervalNs + jitter)
}

// getIntervalSim 复现 transports.go GetInterval（197-205）的覆盖 bug；输入模板解析串与配置 ns 值，返回最终纳秒。
func getIntervalSim(tmpl string, configIntervalNs int64) int64 {
	// 先尝试 time.ParseDuration，失败赋 30s；但下一行无条件用 configInterval 覆盖，导致回退失效（常见结果 0）
	interval, err := time.ParseDuration(tmpl)
	if err != nil {
		interval = 30 * time.Second
	}
	interval = time.Duration(configIntervalNs)
	return int64(interval)
}

// beaconPreviewMap 返回 BeaconRegister 关键字段的 ProtoJSON 小驼峰预览；interval/jitter 为 ns，nextCheckin 为整秒截断。
func beaconPreviewMap(intervalNs, jitterNs int64) map[string]any {
	// NextCheckin 在上游取 int64(beacon.Duration().Seconds())；预览用中点估计保证离线输出可复现
	midDur := time.Duration(intervalNs + jitterNs/2)
	return map[string]any{
		"interval": intervalNs, "jitter": jitterNs,
		"nextCheckin": int64(midDur.Seconds()),
	}
}
```

条件：只作参数与中间件分支建模；`simJARM` 返回的 TLS1.0/1.1 与弱 cipher 是上游 `randomize_jarm` 的兼容性结果，本卡不据此建立真实弱 TLS 服务。
检测/噪声：开启 `randomize_jarm` 的监听器在进程/监听器存活期内 TLS 指纹固定（MinVersion 多为 1.1、常带 RC4/3DES 候选与随机 cipher 子集），变化发生在重启监听器时；`Server` 版本头同理在进程内固定为某个 Apache 或 nginx 版本，不能按“每响应变”写检测假设。

### 14. 回环 HTTP 探针与离线汇总构造

本段用 `net.Listen("tcp", "127.0.0.1:0")` 绑定随机回环临时端口搭建内存测试 HTTP 服务，让两次模拟请求分别走匿名分支与已认证 profile 分支，核对状态码与 `Cache-Control` 响应头，并汇总默认/占位符 profile 导出、往返差异说明、`JobConfig` YAML、生成计划与 JARM/心跳预览。输入配置与 CLI 开关，输出汇总 map；绑定被拒返回退出码 4 `E_PERM`，请求/网络错误返回退出码 2 `E_NET`，摘要构建失败透传对应错误码。

下面代码块为 `c2profile_lab.go` 第 14/16 段：回环探针与汇总输出组装。

```go
// c2profile_lab.go 第 14/16 段：回环 HTTP 探针与离线汇总 JSON 构造

// runLoopbackProbe 在本机 127.0.0.1 随机临时端口起测试服务并顺序发 2 个 GET；输入配置与导出 profile。
// 返回观测指标 map；绑定失败 rc=4 E_PERM，随机路径/nonce 参数非法透传 E_ARG，请求失败或非 200 为 rc=2 网络/服务错误。
func runLoopbackProbe(cfg *cardConfig, exp *HTTPC2Export) (map[string]any, *labError) {
	// 把导出结构转为 pb 形式以复用 simServerHeaders；模拟器固定种子保证可复现
	pb := c2ConfigToProtobuf(cfg.ProfileName, exp)
	srvSim := newHTTPSim(7) // 服务端与客户端各用独立随机源，goroutine 间无共享可变随机状态
	anonHeaders := []pbNameValue{{Method: "GET", Name: "Cache-Control", Value: "no-store, no-cache, must-revalidate", Probability: 100}}
	// handler 按测试请求头 X-Lab-Round 分流第 1/2 次响应头；不读取或记录 Cookie 值
	handler := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hdrs, _ := simServerHeaders(srvSim, pb.ServerConfig, anonHeaders, r.Header.Get("X-Lab-Round") == "2", false)
		for k, v := range hdrs {
			w.Header().Set(k, v)
		}
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte("lab-ok"))
	})
	// 显式只绑 127.0.0.1:0（随机空闲端口），不使用 <HTTP_PORT> 固定端口以免端口占用；绑定失败映射 E_PERM
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		return nil, newErr(rcPerm, sPerm, "loopback bind denied")
	}
	// 直接使用自有 ln 启动 http.Server，避免额外测试包创建多余监听器；ln 已处于 Listen 状态可立即接受连接
	srv := &http.Server{Handler: handler}
	defer func() { _ = srv.Close() }() // 退出前关闭监听与所有活动连接，回滚监听状态
	go func() { _ = srv.Serve(ln) }()   // Serve 返回的关闭错误统一在请求错误分支或退出清理中体现
	// 禁用环境代理直连回环，5 秒超时兜底；探针结束关闭空闲连接
	tr := &http.Transport{Proxy: nil}
	defer tr.CloseIdleConnections()
	cl := &http.Client{Transport: tr, Timeout: 5 * time.Second}
	sim := newHTTPSim(99) // 客户端侧路径/nonce 随机源
	var statuses []int
	var lastPath string
	var totalBytes int64
	for i := 0; i < 2; i++ {
		// 按导出 profile 生成随机 URI 段并加 nonce；路径池若为空 simRandomPath 不抽目录段只抽文件名
		segs, lerr := simRandomPath(sim.rng, exp.ImplantConfig.Paths, exp.ImplantConfig.Files, exp.ImplantConfig.Extensions, exp.ImplantConfig.MinPathLength, exp.ImplantConfig.MaxPathLength)
		if lerr != nil {
			return nil, lerr
		}
		rawURI := "http://" + ln.Addr().String() + "/lab/" + strings.Join(segs, "/")
		withNonce, lerr := simNonceArgument(sim, rawURI, uint64(65537+i), exp.ImplantConfig.NonceMode, exp.ImplantConfig.NonceQueryArgChars, exp.ImplantConfig.NonceQueryLength)
		if lerr != nil {
			return nil, lerr
		}
		u, err := url.Parse(withNonce)
		if err != nil {
			return nil, newErr(rcArg, sArg, "generated probe uri invalid")
		}
		// 合并 implant url_parameters 并写入 profile headers 与 UA（空 UA 由 Go 传输层抑制发送）
		hm, qp := simImplantHeaders(sim.rng, http.MethodGet, exp.ImplantConfig.Headers, exp.ImplantConfig.URLParameters)
		uq := u.Query()
		for k := range qp {
			uq[k] = qp[k]
		}
		u.RawQuery = uq.Encode()
		req, err := http.NewRequest(http.MethodGet, u.String(), nil)
		if err != nil {
			return nil, newErr(rcArg, sArg, "new probe request failed")
		}
		for k, v := range hm {
			req.Header.Set(k, v)
		}
		req.Header.Set("User-Agent", cfg.UserAgent)
		req.Header.Set("X-Lab-Round", strconv.Itoa(i+1)) // 仅供内存测试 handler 区分第 1/2 轮，不记录进日志
		resp, err := cl.Do(req)
		if err != nil {
			return nil, newErr(rcNet, sNet, "loopback http request failed")
		}
		// 只读取并丢弃响应体、累计字节数用于 D02 bytes 字段，不记录响应体内容
		n, _ := io.Copy(io.Discard, resp.Body)
		_ = resp.Body.Close()
		totalBytes += n
		statuses = append(statuses, resp.StatusCode)
		lastPath = u.Path // 只保留 URL.Path，不带 RawQuery 查询串
		if resp.StatusCode != http.StatusOK {
			return nil, newErr(rcNet, sInternal, "unexpected loopback status")
		}
	}
	// 记录脱敏探针日志：remote_addr 是 127.0.0.1:临时端口，bytes 为响应体累计字节
	hostPort := ln.Addr().String()
	logJSON("INFO", "probe.done", rcOK, "loopback probe finished", "", map[string]any{"remote_addr": hostPort, "bytes": totalBytes})
	return map[string]any{"statuses": statuses, "sample_path": lastPath, "remote_addr": hostPort}, nil
}

// buildSummaryMap 组装 main 输出的全部离线结果；输入已验证配置与开关，输出 map 或对应失败错误。
func buildSummaryMap(cfg *cardConfig, opt *cliOptions) (map[string]any, *labError) {
	// 基于默认 profile 应用 <PROFILE_NAME> 与 <USER_AGENT>，跑一遍服务端校验确认配置合法
	pb := generateDefaultHTTPC2ConfigSim()
	pb.Name = cfg.ProfileName
	pb.ImplantConfig.UserAgent = cfg.UserAgent
	if _, lerr := checkHTTPC2ConfigErrorsSim(pb); lerr != nil {
		return nil, lerr
	}
	exp, lerr := c2ConfigToJSONUpstream(pb)
	if lerr != nil {
		return nil, lerr
	}
	compact, lerr := exportC2ProfileCompact(exp)
	if lerr != nil {
		return nil, lerr
	}
	// 用非对称输入演示两处往返 bug：MinPathGen=9 而 MinFileGen=2，URL 参数带 Method=GET 与 Probability=0
	rtIn := clonePB(pb)
	rtIn.ImplantConfig.MinPathGen = 9
	rtIn.ImplantConfig.ExtraURLParameters = []pbNameValue{{Name: "utm_source", Value: "lab", Probability: 0, Method: "GET"}}
	rtExp, lerr := c2ConfigToJSONUpstream(rtIn)
	if lerr != nil {
		return nil, lerr
	}
	notes := []string{
		fmt.Sprintf("min_paths %d -> exported %d (upstream MinFileGen copy bug)", rtIn.ImplantConfig.MinPathGen, rtExp.ImplantConfig.MinPathGen),
		fmt.Sprintf("url_parameters method %q -> %q; probability stays %d (not coerced, implant sends it always)", rtIn.ImplantConfig.ExtraURLParameters[0].Method, rtExp.ImplantConfig.URLParameters[0].Method, rtExp.ImplantConfig.URLParameters[0].Probability),
	}
	// JobConfig YAML 片段与 generate 计划（C2 预览使用 http://<C2_HOST>:<HTTP_PORT> 回环地址）
	jc := sampleJobConfig(cfg)
	yml, lerr := renderJobConfigYAML(jc)
	if lerr != nil {
		return nil, lerr
	}
	gf := defaultGenFlags()
	gf.HTTP = "http://" + net.JoinHostPort(cfg.C2Host, strconv.Itoa(cfg.HTTPPort))
	plan, lerr := buildGeneratePlan(cfg, gf, map[string]bool{defProfileConst: true, cfg.ProfileName: true})
	if lerr != nil {
		return nil, lerr
	}
	jarm := simJARM(rand.New(rand.NewSource(42)))
	dur := simBeaconDuration(rand.New(rand.NewSource(3)), plan.BeaconInterval, plan.BeaconJitter)
	out := map[string]any{
		"profile_name": cfg.ProfileName, "export_json": compact, "export": exp,
		"roundtrip_notes": notes, "job_config_yaml": yml, "generate_plan": plan,
		"jarm_sample":    map[string]any{"min_version": jarm.MinVersion, "cipher_count": len(jarm.CipherSuites)},
		"beacon_preview": beaconPreviewMap(plan.BeaconInterval, plan.BeaconJitter),
		"beacon_sample_ns": int64(dur),
	}
	// 只有显式传 --probe 才发起本机回环 HTTP 请求；自检 --selftest 本身不依赖任何监听权限
	if opt.probe {
		probe, lerr := runLoopbackProbe(cfg, exp)
		if lerr != nil {
			return nil, lerr
		}
		out["probe"] = probe
	}
	return out, nil
}
```

条件：`--probe` 只绑定 `127.0.0.1` 临时端口，禁用环境代理，不访问 `<HTTP_PORT>` 固定端口或任何外部地址；汇总 JSON 不含 Cookie 值、令牌或私钥。
检测/噪声：不带 `--probe` 时无网络行为；带 `--probe` 时在回环接口产生 2 个 GET（路径为随机目录段/文件名形态、带 nonce 查询参数，两次响应分别带匿名默认与 profile 响应头），主机侧若对回环抓包可见，但不会触发 Sliver teamserver 的真实会话注册。

### 15. 离线自检（profile 校验、转换与状态机）

本段提供环境变量查找适配 `mapLookup` 与 profile 侧自检函数 `selftestProfilePart`，用固定种子数据覆盖默认生成、coercion 顺序、两处导出 bug、导入预检与 Save/SetupDefault 状态机。输入无，输出首个断言失败的 `error` 或 nil；全程在内存完成，不读写文件也不访问网络。

下面代码块为 `c2profile_lab.go` 第 15/16 段：profile 侧离线自检函数。

```go
// c2profile_lab.go 第 15/16 段：profile 校验、转换与状态机自检

// mapLookup 把普通 map 包装成 LookupEnv 兼容函数；输入键值 map，返回查找闭包，无失败分支。
func mapLookup(kv map[string]string) func(string) (string, bool) {
	return func(k string) (string, bool) { v, ok := kv[k]; return v, ok }
}

// selftestProfilePart 执行 A–D 组 profile 自检；无输入，失败返回首个失败原因 error，全部通过返回 nil。
func selftestProfilePart() error {
	var firstErr error
	// 统一收集首个失败信息但不提前 panic，保证断言写法紧凑且可读
	check := func(ok bool, msg string) {
		if !ok && firstErr == nil {
			firstErr = fmt.Errorf("selftest failed: %s", msg)
		}
	}
	// A. 默认生成、cookie 池与校验短路顺序
	pb := generateDefaultHTTPC2ConfigSim()
	_, lerr := checkHTTPC2ConfigErrorsSim(pb)
	check(lerr == nil && len(pb.ServerConfig.Cookies) == 81, "default profile passes and has 81 cookies")
	cookies := defaultHTTPC2Cookies()
	check(cookies[2] == "authToken" && cookies[31] == "authToken", "duplicate default cookie names kept")
	bc := clonePB(pb)
	bc.ServerConfig.Cookies, bc.ImplantConfig.MinFileGen = nil, -5
	_, lerr = checkHTTPC2ConfigErrorsSim(bc)
	check(lerr != nil && lerr.code == sArg && bc.ImplantConfig.MinFileGen == -5, "missing cookies stops before implant coercion")
	// B. 6 个范围收敛、header 与 url_parameter 概率 0 的差异、扩展名与反引号 UA
	cc := clonePB(pb)
	cc.ImplantConfig.MinFileGen, cc.ImplantConfig.MaxFileGen, cc.ImplantConfig.MinPathGen, cc.ImplantConfig.MaxPathGen = 0, -2, -1, -4
	cc.ImplantConfig.MinPathLength, cc.ImplantConfig.MaxPathLength = 0, -3
	cc.ImplantConfig.Headers, cc.ImplantConfig.ExtraURLParameters = []pbNameValue{{Name: "X-Zero", Probability: 0}}, []pbNameValue{{Name: "q0", Probability: 0}}
	_, lerr = checkHTTPC2ConfigErrorsSim(cc)
	check(lerr == nil && cc.ImplantConfig.MinFileGen == 1 && cc.ImplantConfig.MaxFileGen == 1 && cc.ImplantConfig.MinPathGen == 0 && cc.ImplantConfig.MaxPathGen == 0, "file/path gen coercions")
	check(cc.ImplantConfig.MinPathLength == 1 && cc.ImplantConfig.MaxPathLength == 1 && cc.ImplantConfig.Headers[0].Probability == 100 && cc.ImplantConfig.ExtraURLParameters[0].Probability == 0, "path length and prob coercions")
	ce := clonePB(pb)
	ce.ImplantConfig.Extensions, ce.ImplantConfig.UserAgent = []string{".bad ext"}, "ok"
	_, lerr = checkHTTPC2ConfigErrorsSim(ce)
	check(lerr == nil && ce.ImplantConfig.Extensions[0] == ".bad ext" && coerceFileExtSim("..a b.js") == "ab.js", "extension cleaning helper not wired")
	cu := clonePB(pb)
	cu.ImplantConfig.Extensions = nil
	_, lerr = checkHTTPC2ConfigErrorsSim(cu)
	check(lerr != nil && lerr.msg == msgMissingExtensions, "missing extensions error text")
	cu.ImplantConfig.Extensions, cu.ImplantConfig.UserAgent = []string{"js"}, "bad`ua"
	_, lerr = checkHTTPC2ConfigErrorsSim(cu)
	check(lerr != nil && lerr.msg == msgUAIllegal && cu.ImplantConfig.UserAgent == "", "backtick UA blanked in memory then error")
	// C. 导出往返两处 bug、导出无 name、导入客户端不预校验
	rt := clonePB(pb)
	rt.ImplantConfig.MinFileGen, rt.ImplantConfig.MinPathGen = 3, 9
	rt.ImplantConfig.ExtraURLParameters = []pbNameValue{{Name: "k", Value: "v", Probability: 0, Method: "POST"}}
	ex, lerr := c2ConfigToJSONUpstream(rt)
	back := c2ConfigToProtobuf("rt-name", ex)
	check(lerr == nil && ex.ImplantConfig.MinPathGen == 3 && back.ImplantConfig.MinPathGen == 3, "MinPathGen overwritten by MinFileGen")
	check(ex.ImplantConfig.URLParameters[0].Method == "" && back.ImplantConfig.ExtraURLParameters[0].Method == "" && back.Name == "rt-name", "url param Method lost and name from -n")
	compact, _ := exportC2ProfileCompact(ex)
	var topKeys map[string]json.RawMessage
	_ = json.Unmarshal([]byte(compact), &topKeys)
	_, hasName := topKeys["name"]
	check(!hasName && len(topKeys) == 2, "export JSON has only implant_config and server_config")
	_, lerr = importC2ProfilePrecheck("", "p.json", "{}", false)
	check(lerr != nil && lerr.rc == rcArg, "import empty name rejected")
	_, lerr = importC2ProfilePrecheck("p", "", "{}", false)
	check(lerr != nil && lerr.rc == rcArg, "import empty file path rejected")
	invReq, lerr := importC2ProfilePrecheck("p", "p.json", `{"implant_config":{"extensions":["js"]}}`, true)
	check(lerr == nil && invReq.Overwrite, "import precheck ignores invalid cookies (server validates later)")
	// D. SaveHTTPC2Profile 判定顺序与 SetupDefaultC2Profiles 状态机（DB 错误不真退出进程）
	store := map[string]*pbHTTPC2Config{}
	okReq := rpcSaveRequest{Overwrite: false, C2Config: generateDefaultHTTPC2ConfigSim()}
	code, _ := saveHTTPC2ProfileSim(store, okReq, "")
	check(code == "OK", "save new profile OK")
	dupCode, _ := saveHTTPC2ProfileSim(store, okReq, "")
	check(dupCode == "AlreadyExists", "duplicate without overwrite AlreadyExists")
	owGhost := rpcSaveRequest{Overwrite: true, C2Config: generateDefaultHTTPC2ConfigSim()}
	owGhost.C2Config.Name = "ghost"
	nfCode, _ := saveHTTPC2ProfileSim(store, owGhost, "")
	check(nfCode == "NotFound", "overwrite nonexistent is NotFound not upsert")
	owDef := rpcSaveRequest{Overwrite: true, C2Config: generateDefaultHTTPC2ConfigSim()}
	owCode, _ := saveHTTPC2ProfileSim(store, owDef, "")
	check(owCode == "OK", "overwrite existing OK")
	emptyName := rpcSaveRequest{Overwrite: true, C2Config: clonePB(pb)}
	emptyName.C2Config.Name = ""
	enCode, _ := saveHTTPC2ProfileSim(store, emptyName, "")
	check(enCode == "InvalidArgument", "overwrite empty name InvalidArgument")
	saveFailCode, _ := saveHTTPC2ProfileSim(store, rpcSaveRequest{C2Config: func() *pbHTTPC2Config { c := clonePB(pb); c.Name = "new2"; return c }()}, "save")
	check(saveFailCode == "SIMULATED_OS_EXIT_255", "db write failure simulated without killing helper")
	loadFailCode, _ := saveHTTPC2ProfileSim(store, okReq, "load")
	check(loadFailCode == "Internal(rpcError)", "db load failure maps to rpcError")
	custom := generateDefaultHTTPC2ConfigSim()
	custom.ImplantConfig.UserAgent = "custom"
	st2 := map[string]*pbHTTPC2Config{defProfileConst: custom}
	act, rcSim := setupDefaultC2ProfilesSim(st2, "")
	check(act == "kept-existing-default" && rcSim == 0 && st2[defProfileConst].ImplantConfig.UserAgent == "custom", "SetupDefault preserves existing default")
	act2, _ := setupDefaultC2ProfilesSim(map[string]*pbHTTPC2Config{}, "")
	_, rcLoad := setupDefaultC2ProfilesSim(map[string]*pbHTTPC2Config{}, "load")
	check(act2 == "generated-and-saved-default" && rcLoad == -1, "SetupDefault creates missing and simulates load os.Exit(-1)")
	return firstErr
}
```

条件：仅做内存 profile 转换与状态机断言，不读写磁盘、不访问网络；需要单跑该组时在临时入口调用 `selftestProfilePart()`。
检测/噪声：无网络与文件行为；断言失败由调用方 `runSelftest` 汇总为 `E_VERIFY`（退出码 3），日志里只输出不含敏感值的失败标签。

### 16. 离线自检（配置层、generate、流量模型）与 main 入口

本段用两个函数边界完成剩余自检（`selftestConfigAndRuntimePart` 覆盖四层配置与 D02 退出码、generate 解析器、路径/nonce/响应头/JARM/心跳与 Job YAML），再由 `runSelftest` 串起两组检查，`main` 负责 D02 退出码落地。输入为 `os.Args[1:]` 与 `os.LookupEnv`；自检临时目录通过 `defer os.RemoveAll` 清理，成功向 stdout 输出一行汇总 JSON 并退出 0。

下面代码块为 `c2profile_lab.go` 第 16/16 段：其余自检与程序入口。

```go
// c2profile_lab.go 第 16/16 段：配置层/generate/流量自检与 main 入口

// selftestConfigAndRuntimePart 执行 E–G 组自检（含临时配置文件读写与自动清理）；无输入，失败返回首个 error。
func selftestConfigAndRuntimePart() error {
	var firstErr error
	// 与 A–D 组相同：仅保留首个失败原因，所有断言共享同一失败汇聚点
	check := func(ok bool, msg string) {
		if !ok && firstErr == nil {
			firstErr = fmt.Errorf("selftest failed: %s", msg)
		}
	}
	// E. 四层合并优先级与 D02 文件/类型/env 退出码（临时目录自动清理）
	dir, err := os.MkdirTemp("", "cskf-lab-selftest-")
	check(err == nil, "create temp dir")
	if dir != "" {
		defer os.RemoveAll(dir)
	}
	cfgFile := dir + "/c.json"
	_ = os.WriteFile(cfgFile, []byte(`{"http_port":18081,"jitter":30,"unknown":1}`), 0600)
	merged, _, lerr := loadConfig([]string{"--config", cfgFile, "--jitter", "40"}, mapLookup(map[string]string{"CSKF_JITTER": "35"}))
	check(lerr == nil && merged.Jitter == 40 && merged.HTTPPort == 18081, "CLI > env > JSON priority")
	_, _, lerr = loadConfig([]string{"--config", dir + "/missing.json"}, mapLookup(nil))
	check(lerr != nil && lerr.rc == rcArg && lerr.code == sArg, "explicit missing config exits 1 E_ARG")
	_ = os.WriteFile(cfgFile, []byte(`{"http_port":80,"http_port":81}`), 0600)
	_, _, lerr = loadConfig([]string{"--config", cfgFile}, mapLookup(nil))
	check(lerr != nil && lerr.rc == rcVerify && lerr.code == sJSON, "duplicate JSON keys rejected E_JSON")
	_ = os.WriteFile(cfgFile, []byte(`{"http_port":"80"}`), 0600)
	_, _, lerr = loadConfig([]string{"--config", cfgFile}, mapLookup(nil))
	check(lerr != nil && lerr.rc == rcVerify && lerr.code == sVerify, "JSON wrong field type E_VERIFY")
	_, _, lerrEnv := loadConfig(nil, mapLookup(map[string]string{"CSKF_HTTP_PORT": "abc", "CSKF_CONFIG": cfgFile}))
	check(lerrEnv != nil && lerrEnv.rc == rcVerify && lerrEnv.code == sVerify, "env bad int E_VERIFY")
	_ = os.WriteFile(cfgFile, []byte(`{}`), 0600)
	_, _, lerrCLI := loadConfig([]string{"--config", cfgFile, "--http-port", "abc"}, mapLookup(nil))
	check(lerrCLI != nil && lerrCLI.rc == rcArg, "CLI bad int E_ARG")
	_, _, lerr = loadConfig([]string{"--config", cfgFile, "--c2-host", "other.test"}, mapLookup(nil))
	check(lerr != nil && lerr.rc == rcArg, "non-loopback c2_host rejected by card boundary")
	// F. generate 解析器、策略、profile 不回退与命名管道平台约束
	gf0 := defaultGenFlags()
	_, lerrG := buildGeneratePlan(defaultCardConfig(), gf0, nil)
	check(lerrG != nil && lerrG.code == sArg, "six empty C2 flags rejected")
	gfH := defaultGenFlags()
	gfH.HTTP = "127.0.0.1:18080/app/"
	gfH.HTTP += "?proxy=http://127.0.0.1:8080&fallback=TRUE"
	planH, lerrH := buildGeneratePlan(defaultCardConfig(), gfH, nil)
	check(lerrH == nil && len(planH.Endpoints) == 2 && !strings.Contains(planH.Endpoints[1].URL, "proxy") && planH.Endpoints[1].Priority == 1, "http default scheme + proxy fallback direct URL")
	_, lerrBadQ := parseHTTPc2Sim("http://127.0.0.1:18080/?poll-timeout=bad")
	_, lerrDrv := parseHTTPc2Sim("http://127.0.0.1:18080/?driver=")
	check(lerrBadQ != nil && lerrDrv != nil, "bad poll-timeout and empty driver rejected")
	gfS := defaultGenFlags()
	gfS.HTTP, gfS.Strategy, gfS.C2Profile = "127.0.0.1:18080", "x", ""
	_, lerrS := buildGeneratePlan(defaultCardConfig(), gfS, nil)
	gfS.Strategy, gfS.C2Profile = "s", "missing"
	_, lerrP := buildGeneratePlan(defaultCardConfig(), gfS, map[string]bool{defProfileConst: true})
	check(lerrS != nil && lerrP != nil && lerrP.code == sNotFound, "bad strategy E_ARG and missing profile E_NOT_FOUND without default fallback")
	gfP := defaultGenFlags()
	gfP.NamedPipe, gfP.TargetOS = "host/pipe/lab", "windows"
	planP, lerrP2 := buildGeneratePlan(defaultCardConfig(), gfP, nil)
	gfP.TargetOS = "linux"
	_, lerrP3 := buildGeneratePlan(defaultCardConfig(), gfP, nil)
	check(lerrP2 == nil && planP.IncludeNamePipe && lerrP3 != nil, "named pipe allowed on windows with IncludeNamePipe and blocked on linux")
	mtlsE, _ := parseMTLSc2("127.0.0.1")
	dnsE, _ := parseDNSc2Sim("Ex.test?resolvers=RES")
	tcpE, _ := parseTCPPivotSim("tcp-pivot://127.0.0.1")
	check(mtlsE[0].URL == "mtls://127.0.0.1:8888" && strings.Contains(dnsE[0].URL, "resolvers=res") && tcpE[0].URL == "tcppivot://127.0.0.1:9898", "mtls/wg/dns/tcppivot defaults and lowercasing")
	// G. 路径段、nonce、概率头、服务端响应头/JARM、心跳与 Job YAML 模型
	sim := newHTTPSim(11)
	p0, _ := simRandomPath(sim.rng, []string{"a", "b"}, []string{"index"}, []string{""}, 2, 2)
	p1, _ := simRandomPath(sim.rng, []string{"a", "b"}, []string{"index"}, []string{"js"}, 2, 2)
	check(len(p0) == 2 && len(p1) == 3, "empty extension omits filename; non-empty appends filename.ext")
	nu, _ := simNonceArgument(sim, "http://127.0.0.1/a/b/c.js", 123456, "UrlParam", "abcdefghijklmnopqrstuvwxyz", 1)
	uq, _ := url.Parse(nu)
	oneKeyLen := false
	for k := range uq.Query() {
		oneKeyLen = len(k) == 1
	}
	check(oneKeyLen && len(uq.Query()) == 1, "UrlParam nonce adds one 1-char key with digits/letters value")
	hm, _ := simImplantHeaders(sim.rng, "GET", []NameValueProbability{{Name: "X-Zero", Value: "1", Probability: 0}, {Name: "X-Post", Value: "1", Probability: 100, Method: "POST"}}, nil)
	check(len(hm) == 1 && hm["X-Zero"] == "1", "implant probability 0 header always sent and Method filter applied")
	srvCfg := &pbServerConfig{RandomVersionHeaders: true, Headers: []pbNameValue{{Name: "X-Srv", Value: "v", Probability: 100, Method: "POST"}}}
	anon := []pbNameValue{{Name: "Cache-Control", Value: "no-store", Probability: 100}}
	h1, _ := simServerHeaders(sim, srvCfg, anon, true, false)
	h2, _ := simServerHeaders(sim, srvCfg, anon, true, false)
	ha, _ := simServerHeaders(sim, srvCfg, anon, false, false)
	_, hang := simServerHeaders(sim, srvCfg, anon, true, true)
	_, hasSrvAnon := ha["Server"]
	check(h1["X-Srv"] == "v" && h1["Server"] != "" && h1["Server"] == h2["Server"] && !hasSrvAnon && hang == "hang-no-next", "server header caching, Method ignored, c2Config[0] and hang branch")
	jarmOK := true
	for i := 0; i < 30; i++ {
		jp := simJARM(sim.rng)
		if (jp.MinVersion != tls.VersionTLS10 && jp.MinVersion != tls.VersionTLS11) || len(jp.CipherSuites) < 8 || len(jp.CipherSuites) > 22 {
			jarmOK = false
		}
	}
	check(jarmOK, "jarm min version 1.0/1.1 and cipher count 8..22")
	bOK := true
	for i := 0; i < 50; i++ {
		d := simBeaconDuration(sim.rng, int64(60*time.Second), int64(12*time.Second))
		if d < 60*time.Second || d >= 72*time.Second {
			bOK = false
		}
	}
	check(bOK && getIntervalSim("bad-dur", 0) == 0, "one-sided beacon jitter [I,I+J) and GetInterval overwrite bug")
	jc := sampleJobConfig(defaultCardConfig())
	yml, lerrJ := renderJobConfigYAML(jc)
	jc.HTTP[0].ACME = true
	_, lerrACME := renderJobConfigYAML(jc)
	check(lerrJ == nil && strings.Contains(yml, "key_port") && strings.Contains(yml, "long_poll_jitter") && lerrACME != nil, "JobConfig YAML keys and ACME lab block")
	return firstErr
}

// runSelftest 依次运行两组离线自检并汇总结果；输入无，全部通过返回 nil，任一失败返回其 error。
func runSelftest() error {
	// 先跑不接触磁盘的 profile 组；失败即返回，避免在已异常状态下继续写临时文件
	if err := selftestProfilePart(); err != nil {
		return err
	}
	// 再跑配置文件与运行时模型组（内部自行清理临时目录）
	return selftestConfigAndRuntimePart()
}

// main 程序入口；无显式返回参数，通过 os.Exit 给出 0–4 退出码，成功路径自然返回即 0。
func main() {
	// 1. 四层加载与校验；失败输出脱敏 ERROR JSONL 并按配置错误对应的退出码退出
	cfg, opt, lerr := loadConfig(os.Args[1:], os.LookupEnv)
	if lerr != nil {
		logJSON("ERROR", "config.load", lerr.rc, "configuration rejected", lerr.Error(), nil)
		os.Exit(lerr.rc)
	}
	// 2. --selftest 离线自检；失败映射 E_VERIFY 退出 3
	if opt.selftest {
		if err := runSelftest(); err != nil {
			logJSON("ERROR", "selftest.failed", rcVerify, "selftest failed", sVerify+": "+err.Error(), nil)
			os.Exit(rcVerify)
		}
		logJSON("INFO", "selftest.pass", rcOK, "offline selftest passed", "", nil)
	}
	// 3. 生成离线汇总（含可选 --probe 回环探针）；探针失败按其 lerr.rc 退出
	summary, lerr := buildSummaryMap(cfg, opt)
	if lerr != nil {
		logJSON("ERROR", "summary.build", lerr.rc, "summary failed", lerr.Error(), nil)
		os.Exit(lerr.rc)
	}
	if opt.selftest {
		summary["selftest"] = "pass"
	}
	// 4. stdout 写单行 JSON；序列化失败退出 3，写权限/管道错误退出 4 E_PERM
	b, err := json.Marshal(summary)
	if err != nil {
		logJSON("ERROR", "summary.encode", rcVerify, "summary marshal failed", sVerify+": json marshal", nil)
		os.Exit(rcVerify)
	}
	if _, err := os.Stdout.Write(append(b, '\n')); err != nil {
		logJSON("ERROR", "summary.write", rcPerm, "stdout write failed", sPerm+": write denied", nil)
		os.Exit(rcPerm)
	}
}
```

条件：自检使用 `os.MkdirTemp("", "cskf-lab-selftest-")` 在系统临时目录写小 JSON 文件并 `defer os.RemoveAll` 删除；自检不发起网络请求，探针仅由 `--probe` 显式触发；运行前已完成 `go build`。
检测/噪声：自检在宿主机只留下短暂临时目录创建/删除事件（正常会被 defer 清掉），stdout 只输出一份含 `"selftest":"pass"` 的汇总 JSON，stderr 为若干 D02 JSONL 记录（含一条 `config.unknown_key` WARN 测试日志）；任何断言失败以退出码 3 结束。


## 预期行为与失败分支

本卡证据状态为 `文档核对`：全部上游行为结论核对自固定提交归档源码与库内文档，**未在本机编译 `c2profile_lab.go`、未运行 `--selftest`/`--probe`，也未启动 Sliver 服务端、客户端或植入体实测**。以下为基于源码与代码逻辑推导的预期表现，供隔离环境复核对照，不能当作实测记录引用。

**本卡辅助程序预期行为**：

- 不带参数（默认 `./cskf.json` 不存在时跳过文件层）执行 `./c2profile_lab`：stdout 输出单行 JSON，含 `profile_name`（默认 `cskf-lab-http`）、顶层只有 `implant_config`/`server_config` 的紧凑 `export_json`、`job_config_yaml`（含 `mtls`/`wg`/`nport`/`key_port`/`dns`/`http` 键）、`generate_plan`、`roundtrip_notes`、`jarm_sample`（`min_version` 为 `0x0303` 即 771 或 `0x0301` 即 769，`cipher_count` 在 8–22 之间）与 `beacon_preview`（`interval` 为 `60000000000` ns，`jitter` 为 `12000000000` ns）；退出码 0。其中 `generate_plan.HTTPC2ConfigName` 是 `"default"` 而 `profile_name` 是 `<PROFILE_NAME>`，因为 `buildSummaryMap` 给 `gf.C2Profile` 留空以演示“未指定 `--c2profile` 时回退 default”与“另指定名字导出 profile”两条独立路径。
- 执行 `./c2profile_lab --selftest`：自检覆盖默认生成、cookies 短路顺序、6 个 min/max 收敛、header/url 参数 `probability:0` 差异、扩展名未清洗、反引号 UA 内存置空、两处导出 bug、导入不预检、`SaveHTTPC2Profile` 各 gRPC 分支、`SetupDefaultC2Profiles` 保留/新建/模拟 `os.Exit(-1)`、D02 四层优先级与退出码、六类解析器与代理回退、路径/nonce/header/响应头/JARM/心跳边界与 `JobConfig` YAML；全过退出码 0 且 stdout JSON 含 `"selftest":"pass"`。
- 执行 `./c2profile_lab --config ./cskf.json --probe`：额外在 `127.0.0.1` 临时端口起内存 HTTP 服务并发 2 个 GET，`probe.statuses` 预期为 `[200,200]`，stderr 多出一条 `event:"probe.done"` 的 `INFO` 日志（含 `remote_addr` 与 `bytes`），进程结束后临时监听关闭。

**上游 Sliver 失败分支与回退分类速查**（与本卡退出码对照）：

| 场景 | 上游结果（固定提交源码） | 本卡模型结果 |
| --- | --- | --- |
| 启动时 DB 无 `default` profile | `SetupDefaultC2Profiles` 生成并保存 `default`；DB 读/写错误打日志后 `os.Exit(-1)`（shell 255） | `setupDefaultC2ProfilesSim` 新建返回 0；故障注入返回动作串与 `-1`（不退出） |
| 已有 `default`（含被用户改过、未过校验） | 原样保留，不覆盖，不调 `CheckHTTPC2ConfigErrors` | `kept-existing-default` |
| 导入缺 `cookies` 或缺 `extensions` | 服务端 gRPC `InvalidArgument` + 原文错误串；`cookies` 空时不做 implant 收敛；console 打印错误后函数返回 | 模型返回 `InvalidArgument` + `E_ARG`（退出码 1 语义）；自检断言错误原文 |
| `Overwrite:true` 导入新名字 | `codes.NotFound`（`C2 Profile does not exist`），**不会创建新 profile** | 模型返回 `NotFound` |
| `Overwrite:true` 且名字为空 | 校验通过后 `codes.InvalidArgument`（`C2 Profile name is required`） | 模型返回 `InvalidArgument`（若同时配置非法，先报校验错误） |
| 保存时 DB 写失败 | teamserver 打 `Error:\n...` 后 `os.Exit(-1)`，整个团队服务器退出 | 模型返回 `SIMULATED_OS_EXIT_255` 与退出码 2 `E_INTERNAL`，本进程存活 |
| `--c2profile` 留空 / 填不存在名字 | 留空→`"default"`；填不存在名字→`Generate` 中 `LoadHTTPC2ConfigByName` 失败返回 `rpcError`，不回退 default | 模型分别落 `defProfileConst` 或返回 `E_NOT_FOUND`（rc=1） |
| `-n default` 导出/导入且库里有多个或 0 个 profile | `len(Configs) != 1` 进入交互选择；取消报 `ErrNoSelection`；库里唯一一条是非 default 时按 `"default"` 查名失败 | 文字契约列出，辅助程序不开交互终端，非交互输入缺值按 `E_ARG` 处理 |
| URL 参数/Header 概率为 0、负数或 >100 | Header 的 `0` 在服务端被改 100；负数/>100 保留；`url_parameters` 不收敛；植入体侧 `p<=0` 与 `p>=100` 均 100% 发送 | 自检断言概率收敛只作用于 `Headers` 且模拟发送结果一致 |
| 显式 `--config` 不存在 / JSON 非法 / 字段类型或 env 数字错 | —（D02 辅助程序自身约定） | 分别退出 1（`E_ARG`）、3（`E_JSON`）、3（`E_VERIFY`） |

## 对应检测观测

**ATT&CK 对应**：`T1071.001`（Application Layer Protocol: Web Protocols，战术 `TA0011` Command and Control；官方条目编号/名称按库内映射回填，离线参照 <https://attack.mitre.org/techniques/T1071/001/>，本次未在线抓取）。库内对应章节：

- [网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)：§1 矩阵中 `T1071.001 / T1105`（明文 HTTP 工具传输）与 `T1071.001 / T1573`（加密 HTTPS C2）行，关注 `http.uri`、`http.host`、`http.user_agent`、`http.request_body`、`tls.sni`、Zeek `ssl.log`/`ja3`/`conn.log` 与 HTTPS/ECH 盲区说明。
- [Sliver源码架构检测映射](../../Sliver源码架构/检测映射.md)：§1/§2.1 `logs/audit.json` 表与 §4 快照审计点差异、§HTTP（2.4 节）HTTP C2 特征与 §3.3 Suricata 规则写法、§5 盲区（重启后编码器资源 ID 变化、加密载荷、代理链）。
- [C2流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（HTTP(S) profile 与 TLS JA3/JA4 小节）及 [JA3与JA4指纹构造注释](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md)：区分**客户端 JA3/JA4** 与**服务端 JARM**。

具体可观测项与误报边界（覆盖清单三项观测重点）：

1. **HTTP 监听器响应头与 JARM（`randomize_jarm`）**：
   - 响应头：默认 profile 的服务端 header 只有 `Cache-Control: no-store, no-cache, must-revalidate`（虽然配置写了 `method:"GET"`，但服务端 `DefaultRespHeaders` **不检查 `Method`**，POST/其他方法同样可能带该头，除非概率掷骰未中）。`random_version_headers: true` 时 `Server` 头形如 `Apache/2.4.<0..47> (Unix)` 或 `nginx/1.<0..20>.<0..7> (Ubuntu)`，**进程内缓存一次**，在 Sliver 存活期内反复出现同一个精确版本字符串——“Apache 与 nginx 版本格式出现在同一 C2 的相邻时间窗响应里”不是 Sliver 该开关的特征，真正的异常是“同一 IP:端口 长时间固定一个伪造 Unix/Ubuntu Server 头，而 `404`/站点页与握手页头组合固定”。`s.c2Config[0]` 取的是加载列表第一个 profile 的 headers/`RandomVersionHeaders`，多 profile 环境下会话看到的可能不是自身绑定 profile 的响应头。匿名请求用 `server.yaml` `http_default.headers` 且不带随机 `Server` 头；已认证会话查不到 profile 时中间件直接 return 形成连接挂起（客户端 30s `net-timeout` 等超时后断开，服务端可见连接挂起时长异常）。
   - JARM 与 TLS：JARM 是对**服务端** TLS 握手行为（版本、cipher 选择、扩展/记录顺序等）的主动指纹，与客户端 JA3/JA4 方向相反（参考 [JA3与JA4指纹构造注释](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md)）。`randomize_jarm: true` 在**监听器启动时**一次性选定 `tls.Config`：75% `MinVersion=TLS1.1`、25% `TLS1.0`，cipher 从含 RC4（如 `0x0005`、`0xc007`、`0xc011`）与 3DES（`0x000a`、`0xc00a`、`0xc012`）的 22 项中截取 8–21 个并保底追加一个 ECDHE-RSA。因此观测点是：TLS 扫描看到服务端偏好老协议版本下限与非标准 cipher 子集（含 RC4/3DES 报价）；同一监听器不重启时 JARM 保持稳定，重启监听器后 JARM 跳变到另一个同样带弱套件特征的集合。`randomize_jarm: false` 时走 Go 默认 `tls.Config`（仅设证书、`NextProtos`/`KeyLogWriter`），JARM 为普通 Go 服务端形态而非特定 Sliver 指纹。另注意 `jobs.go` 的 `listenAndServeTLS` 把 `NextProtos` 设为 `["http/1.1"]` 且 `StartHTTPListener` 禁用了 HTTP/2（`TLSNextProto` 空 map），ALPN 只协商 `http/1.1` 对伪装成现代浏览器的流量是可补充的辅助特征。
2. **URI 路径段与扩展名、nonce 参数位置**：
   - 路径形态：运行时目录段个数在 `[MinPathLength, MaxPathLength]`（默认 2–4 **段**），段值来自 `paths`（`IsFile:false`）池；末尾文件名来自 `files` 池加 `extensions` 扩展名，但抽中 `ext==""`（默认 3 个扩展名 `js`、`""`、`php` 里约 1/3 概率）时**没有文件名，以普通目录段结尾**。路径段本身都是静态池词（如默认池中的常见静态资源词），单个词无特异性；有区分度的是“连续 GET/POST 打到随机组合的多级路径 + 单字符/短长度查询参数名，响应却走统一 200/202/204/404 协议码模式而非真实静态站语义”。`--http` URL 路径前缀（`PathPrefix`）和 `host-header` 覆盖（`req.Host` 改写使 HTTP `Host` 与 TLS SNI/目的 IP 分离）需在代理日志和 Zeek `http.log` 联合核对。
   - nonce 位置：`nonce_mode: "UrlParam"` 时 nonce 在 query 中，参数名长度为 `NonceQueryLength`（默认 1，字符来自 `nonce_query_args` 默认小写 `a-z`），值为十进制数字串中插入 0–3 个字母字符的混合串；`nonce_mode` 为其他值（如 `"Url"`）时 nonce 出现在**随机路径段**位置（末段时附在原扩展名前），查询串反而只有固定 `url_parameters` 或为空。参数名长度需与服务端匹配：服务端 `getNoncesFromURL` 按参数名长度筛候选并剥掉非数字字符后解析，植入体找不到有效 nonce 或参数名长度不匹配时，服务端打 `Nonce not found in request` WARN 日志；已认证会话 nonce 失效还会触发 `closeHandler` 清 Cookie 并回 `202`，随后旧 Cookie 请求落入匿名分支得 `404`/站点内容（详细序列见 [HTTP会话与信封](HTTP会话与信封.md)）。
   - 自定义头/参数与 UA：默认 `User-Agent` 为空串时 Go `net/http` 抑制 `User-Agent` 头（抓包里看不到 Go 默认的 `Go-http-client/1.1`，也看不到浏览器 UA——“HTTPS 客户端握手像现代 TLS 栈但 HTTP 请求无 UA 头”是可观测异常点；若配置了 `<USER_AGENT>` 或伪造 UA 则固定为该字符串）。`url_parameters` 里 `probability:0` 的参数每次请求必带（例如示例里的 `utm_source=lab` 且 `method` 在往返后变 `""` 而匹配所有方法）；概率 50 的自定义 header 只出现在部分请求且仅配置方法。
3. **`server.yaml` 与 `sliver.db` 中的监听器、操作端与审计记录**：
   - 文件与进程观测：`~/.sliver/configs/server.yaml`（或自定义 Sliver 根目录下的同名文件）由 `GetServerConfig` 启动读取并调用 `config.Save()` 回写补齐字段——即使没有管理员主动编辑，启动也可能触发 `server.yaml` 重写（`Saving config to ...` 日志，文件写事件 Sysmon EID 11 或 Linux audit `openat` 写标志）；未知顶层键（如手写的 `mtls:`/`http:` JobConfig 键）在回写后消失是预期行为而非入侵篡改。Windows 上若部署 Sliver，对应路径为对应用户 profile 下的 `.sliver` 目录（文档默认 `~/.sliver`），进程网络事件 Sysmon EID 3 可见 `sliver-server` 监听或本机回环连接（回环连接本身噪声大，需结合监听端口、命令行与父进程）。
   - `sliver.db`（默认 `~/.sliver/sliver.db`，SQLite WAL 模式伴随 `-wal`、`-shm` 文件写入）：保存 HTTP C2 profile（`db.SaveHTTPC2Config`/`HTTPC2ConfigUpdate`）以及 Beacon 记录（`handlers/beacons.go` `db.Session().Save(beacon)`，`Interval`/`Jitter` 纳秒、`NextCheckin` Unix 秒）。表名/列名属 GORM 映射且 `db/models` 未归档，离线核查用只读命令先核 schema：`sqlite3 -readonly ~/.sliver/sliver.db '.tables'` 与 `sqlite3 -readonly ~/.sliver/sliver.db '.schema'`，确认列名后再做 `SELECT`（禁止在 teamserver 运行时对在线库跑无锁写 SQL）。`sliver.db-wal` 在异常退出后可能残留，拷贝取证应连同 `-wal`/`-shm` 一起或先用 `.backup`。
   - 操作端记录：`~/.sliver-client/configs/*.cfg` 为 JSON（`operator`、`lhost`、`lport`、`ca_certificate` 路径等），`token`、`private_key`、`certificate` 属于凭据与证书材料——检测与取证只比对文件路径、权限、创建时间与字段是否存在，**不把 token 或私钥内容写进告警/SIEM 字段**。操作端连接默认连 `lport` 31337（`DaemonConfig.Port` 默认 31337）， mTLS 客户端证书 `CommonName` 与服务端记录关联。
   - `logs/audit.json` 与内部文本日志：`handlers/beacons.go:120` 与 `sessions.go:118` 的注册审计以 `logrus` JSON 行写入（`level` 为 `"warning"`，`msg` 内嵌序列化后的 `Beacon`/`Session` 与 `Register` 信息），按 `level == "warn"` 过滤会漏掉注册；`Audit Log.md` 所述 `level:"info"` 的 `/rpcpb.SliverRPC/...` RPC 记录对应的拦截器未在归档快照（与 [检测映射.md](../../Sliver源码架构/检测映射.md) §4 一致标为待核实）。审计写在 RPC 执行前，看到 `SaveHTTPC2Profile` 审计行不代表保存成功（随后仍可能 `InvalidArgument` 甚至 DB 失败 `os.Exit(-1)`）。交互 shell 命令不逐条进 `audit.json`。
   - Suricata/Zeek 落地：在解密可见位置（镜像明文 HTTP 或 TLS 终止点之后）用 `http.uri`、`http.method`、`http.user_agent`、`http.response` 自定义头与 JA3/JARM 组合做行为统计（单 IP/单会话多随机目录段 + 单字符查询参数名的频率与熵），规则示例结构可参考 [Sliver源码架构检测映射](../../Sliver源码架构/检测映射.md) §3.3；纯被动 HTTPS 无解密时只能依赖 `conn.log`（周期 `[I, I+J)` 心跳间隔、字节量小且稳定）、`ssl.log` TLS 版本与 `Server` 证书/`Server` 头（若终止点可见）以及主机侧 `sliver.db`/审计关联，不能把某一个 URI 扩展名或单个响应头当充分判据。

## 清理与回滚

- **本卡辅助程序自身的清理（默认几乎无副作用）**：程序不修改 Sliver 文件、数据库或注册表；自检临时目录由 `defer os.RemoveAll` 自动删除。若在自检中途被强杀，先只读列出候选目录核对名称（如 Linux/macOS `ls -d "${TMPDIR:-/tmp}"/cskf-lab-selftest-*`，PowerShell `Get-ChildItem $env:TEMP -Filter 'cskf-lab-selftest-*' -Directory`），确认是本卡前缀后逐个按完整路径删除，不要对上级临时目录做通配递归删除。删除编译产物与拼接源码用普通相对路径命令：`rm -f ./c2profile_lab ./c2profile_lab.exe`（Windows `del c2profile_lab.exe`），`cskf.json` 与提取出的 `c2profile_lab.go` 确认不再需要后单独删除；复验 `ls`/`Test-Path` 确认已不存在且无残留监听（探针随进程退出自动关闭）。
- **隔离靶场 HTTP C2 profile 回滚**：改动前先用 `c2profiles export -n <PROFILE_NAME> -f profile-backup.json` 备份目标 profile（注意导出 JSON 本身不含 `name` 字段，导入时恢复的名字完全由 `-n` 决定）；覆盖或误改后用 `c2profiles import -n <PROFILE_NAME> -f profile-backup.json --overwrite` 恢复（`--overwrite` 只对已存在名字生效：目标不存在会报 `NotFound`；不带 `--overwrite` 则按新建导入，重名报 `AlreadyExists`）。恢复后再 `c2profiles export` 到另一临时文件比对，重点核对 `min_paths` 与 `url_parameters.method`——如果备份本身来自有 bug 的导出文件，恢复会再次触发同样的导出/导入转换缺陷，必要时在 JSON 文本里手工校正 `min_paths` 与 `method` 后再导入。固定提交 `c2profiles` 组只有 `import`/`export`/`c2profile`/`generate` 四个子命令，归档源码中也未见 `DeleteHTTPC2Config`；对不再需要的临时测试 profile，优先用**靶场 VM 快照整体回滚**（最干净可靠），不建议在 teamserver 运行中对 `sliver.db` 手写 `DELETE` 猜表名。若确需离线清库，先停 teamserver、备份整个 `.sliver` 目录与 `-wal`/`-shm` 文件，再用 `sqlite3` 的 `.schema` 核实真实表主键后精确删除并 `PRAGMA integrity_check;` 复验。
- **`server.yaml` 与监听器回滚**：编辑前备份 `~/.sliver/configs/server.yaml`（连同 `.sliver` 目录内相关配置）；恢复备份或修正键名后重启 teamserver，确认启动日志没有 `Config file does not exist, using defaults` 或 YAML unmarshal 失败回退 warn（`GetServerConfig` 解析失败会静默回退默认并覆盖回写），并核对 `logs` 下未残留开启状态。若在实验期开过 `tls_key_logger`、`grpc_unary_payloads` 或 `grpc_stream_payloads`，回滚 `server.yaml` 后还要删除靶场本地生成的对应 TLS 密钥日志与载荷调试日志（先确认文件归属，仅删本次实验产物）。监听器 Job 的停止本质是 `JobCtrl`/`ln.Close()`：只停止新连接监听，**不会主动断开已建立的会话连接**；彻底停止实验还需在靶场按会话/Beacon 关闭对应测试会话或回滚快照，并用 `ss -ltnp`/`netstat -ano`（或对应工具）复验测试端口已不再监听。
- **代理/回环与审计复验**：若靶场实验给操作端或重定向器配置过代理/`--http` 参数，清理时确认没有把带 `proxy-username`/`proxy-password` 的连接字符串或 `*.cfg` 拷入归档目录；`~/.sliver-client/configs/` 下为测试生成的临时 `*.cfg`（含 token 与私钥）应按凭据销毁流程删除而非普通复制留档。复验清单：备份文件与临时 `*.cfg` 已清除或归档到受控位置、`server.yaml` 回到预期基线、目标 profile 导出与基线一致、测试 Job 不再监听、新产生的 `logs/audit.json` 只有预期的回滚操作记录。

## 来源与许可

上游项目 BishopFox/sliver，固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，许可证 **GPL-3.0**（[LICENSE](../../Sliver/LICENSE)），库内取得日期 **2026-12-20**；模块版本声明见 [上游 go.mod](../../Sliver源码架构/上游原文/sliver/go.mod)（`go 1.27.3`）。`Sliver/` 为部分归档，未在 `Sliver/` 镜像内的上游文件链接到 `Sliver源码架构/上游原文/sliver/` 快照；未归档文件（`rpc-jobs.go`、`client/command/flags`、`clientpb` 生成类型、`db/models`、RPC 审计拦截器等）均已在正文标明未归档或待核实。

**直接核对的库内源码（GPL-3.0）**：

- Profile 初始化、校验与默认配置：[server/c2/c2profile.go](../../Sliver/server/c2/c2profile.go)、[server/configs/http-c2.go](../../Sliver/server/configs/http-c2.go)。
- 导出 JSON 模型与导入导出/转换命令：[client/assets/c2profiles.go](../../Sliver/client/assets/c2profiles.go)、[client/command/c2profiles/c2profiles.go](../../Sliver/client/command/c2profiles/c2profiles.go)、[client/command/c2profiles/commands.go](../../Sliver/client/command/c2profiles/commands.go)、[client/constants/constants.go](../../Sliver/client/constants/constants.go)。
- RPC 保存与生成消费：[rpc-c2profile.go](../../Sliver源码架构/上游原文/sliver/server/rpc/rpc-c2profile.go)、[rpc-generate.go](../../Sliver源码架构/上游原文/sliver/server/rpc/rpc-generate.go)。
- `server.yaml` 配置结构与监听器任务：[server/configs/server.go](../../Sliver/server/configs/server.go)、[server/configs/database.go](../../Sliver/server/configs/database.go)、[server/c2/jobs.go](../../Sliver/server/c2/jobs.go)、[server/c2/http.go](../../Sliver/server/c2/http.go)。
- `generate` flag 解析与配置组装：[generate.go](../../Sliver源码架构/上游原文/sliver/client/command/generate/generate.go)、[profiles.go](../../Sliver源码架构/上游原文/sliver/client/command/generate/profiles.go)、[binaries.go](../../Sliver源码架构/上游原文/sliver/server/generate/binaries.go)、[console.go](../../Sliver源码架构/上游原文/sliver/client/console/console.go)。
- 植入体 HTTP 客户端与心跳/连接运行时：[httpclient.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/httpclient.go)、[beacon.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/beacon.go)、[transports.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/transports.go)、[runner.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/runner/runner.go)。
- Beacon 注册落库、审计与协议字段：[handlers/beacons.go](../../Sliver源码架构/上游原文/sliver/server/handlers/beacons.go)、[handlers/sessions.go](../../Sliver源码架构/上游原文/sliver/server/handlers/sessions.go)、[rpc-beacons.go](../../Sliver源码架构/上游原文/sliver/server/rpc/rpc-beacons.go)、[server/log/audit.go](../../Sliver源码架构/上游原文/sliver/server/log/audit.go)、[sliver.proto](../../Sliver/protobuf/sliverpb/sliver.proto)、[sliver.pb.go](../../Sliver源码架构/上游原文/sliver/protobuf/sliverpb/sliver.pb.go)。

**库内文档、拆解与项目规范**：

- Sliver 官方文档（库内副本，随上游许可）：[HTTPS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/HTTPS%20C2.md)（注意 `http-c2.json`、`ChromeBaseVersion` 100 等描述与固定提交源码的差异）、[Configuration Files.md](../../Sliver/docs/sliver-docs/pages/docs/md/Configuration%20Files.md)、[Audit Log.md](../../Sliver/docs/sliver-docs/pages/docs/md/Audit%20Log.md)、[C2 Advanced Options.md](../../Sliver/docs/sliver-docs/pages/docs/md/C2%20Advanced%20Options.md)、[DNS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/DNS%20C2.md)、[Wireguard C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/Wireguard%20C2.md)、[mTLS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/mTLS%20C2.md)。
- 库内拆解与检测映射：[Sliver架构与C2配置拆解](../../Sliver架构与C2配置拆解.md)、[源码对照与部署](源码对照与部署.md)、[HTTP会话与信封](HTTP会话与信封.md)、[Sliver源码架构检测映射](../../Sliver源码架构/检测映射.md)、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[C2流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[JA3与JA4指纹构造注释](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md)。
- 项目约定与需求来源：[数据契约](../../../../../项目文档/数据契约.md)、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-78 行）；来源登记另见 [控制通道来源说明](../../../../../知识库/参考资料/来源说明/红队与对抗/控制通道与远程任务.md)。

**许可声明**：本卡正文与自写纯标准库辅助代码 `c2profile_lab.go` 为原创实现（按行为契约独立编写，未整段复制上游代码块；常量、JSON/YAML 键名与错误消息原文为接口事实），按项目约定原创内容以 **MIT** 许可提供；其中对上游 GPL-3.0 源码函数语义、默认列表与错误串的镜像/引用部分，以及上游源码、文档摘录相关内容，仍受上游 **GPL-3.0** 约束，再分发或修改衍生部分时须保留 Bishop Fox 版权与 GPL-3.0 许可文本并履行相应开源义务。
