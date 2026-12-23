# WebSocket C2 服务端与子协议帧（R-C2X-60）
语言/运行时：Go 1.21+（gorilla/websocket 服务端） ｜ 平台与架构：Linux/Windows x64（仅本机回环或已授权隔离靶场） ｜ 依赖与版本：Go 1.21+ 工具链（建议按 D02 基线用 Go 1.22+ 构建）、`github.com/gorilla/websocket` v1.5.x（建议锁定 v1.5.3 并以 `go.sum` 固定校验和）、Go 标准库 `net/http` ｜ 前提与权限：仅自建服务端与隔离靶场；能绑定 `<C2_HOST>:<C2_PORT>`（默认回环高端口普通用户即可）；客户端握手带 `Sec-WebSocket-Version: 13`、`Sec-WebSocket-Key` 与 `Sec-WebSocket-Protocol: <WS_SUBPROTOCOL>` ｜ 动作：`http.HandleFunc("/<WS_PATH>", handler)` → `websocket.Upgrader{Subprotocols, CheckOrigin}` 升级并回显子协议 → 仅收 `websocket.BinaryMessage` 并解析 seq(4B 大端)+type(1B)+len(2B 大端)+payload，超限 Close → 发送队列写 `WriteMessage` 并 `SetWriteDeadline` → 周期发 `PingMessage`，连续 2 次超时未收 Pong 发 `CloseMessage` 并清队列 ｜ 占位符：`<C2_HOST>`、`<C2_PORT>`、`<WS_PATH>`、`<WS_SUBPROTOCOL>`、`<PING_INTERVAL_S>`、`<PONG_TIMEOUT_S>`、`<MAX_FRAME_BYTES>`、`<LOG_LEVEL>`、`<CONFIG_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-60 的完整可构建 Go 单文件 WebSocket C2 服务端实现，源文件保存为 `WebSocket服务端.go`（UTF-8 无 BOM）。用途是在本机回环或已授权的隔离靶场中复现并观察以下服务端行为：HTTP Upgrade 101 与子协议（`Sec-WebSocket-Protocol`）协商、仅二进制业务消息承载的 `seq(4B)+type(1B)+len(2B)+payload` 自定义帧、带发送队列的单写者下行写出、协议层 Ping/Pong 心跳与连续 2 次漏 Pong 的关闭清理，以及与 [R-C2X-08 WinHTTP WebSocket 客户端](../channel/WebSocketC2.md) 的握手配对面与差异面。

边界与安全前提：

- 仅用于自建服务端和已授权隔离靶场。默认监听 `127.0.0.1:8443`；代码拒绝 `0.0.0.0`/`::` 通配监听地址，也拒绝公网 IP 与非回环/非私网主机（仅放行 `localhost`、回环 IP 或 RFC 1918/`fc00::/7` 私网 IP）。服务端本身不执行命令、不读写任务结果文件，收到的业务载荷只记长度与事件，不写日志原文。
- 默认明文 `ws://`，不读取 `<TLS_CERT>`/`<TLS_KEY>`，也不提供 `insecure` 开关；需要 `wss://` 观测时，在隔离靶场前挂测试证书反代或按「来源与许可」中的说明改用测试证书监听。TLS 终结方式直接决定网络侧能否看到 `Sec-WebSocket-*` 头与 Ping/Pong 帧。
- 本卡只实现传输与帧承载骨架，不含 D04 `/register` 令牌鉴权流程，子协议名不是秘密也不是身份凭据。`CheckOrigin` 按清单行要求固定为 `return true`，仅限无 Cookie 会话的隔离靶场；不得直接套用到浏览器可访问且带登录态的站点。
- 只依赖外部 Go 模块 `github.com/gorilla/websocket`；库内已归档的 [WebSocket 机制与源码拆解](../../../../Web安全/WebSocket连接与消息/机制与源码拆解.md) 研究对象是 `coder/websocket`（原 `nhooyr.io/websocket` 的新模块名），两者 API 不同，替代关系见下文，源码不能直接互换。
- 本次写卡只核对官方文档、RFC 6455 库内归档与库内检测映射，未安装 gorilla 模块、未编译运行程序、未抓包或采集 Sysmon/Zeek 日志，因此证据状态为 `文档核对`，不是 `靶场实测`。

## 调用链关键约定与易错点

### 握手、子协议协商与 `Sec-WebSocket-Protocol` 回显

调用链与关键参数按需求行落实：

1. 路由注册：`http.HandleFunc("/"+cfg.WSPath, st.wsHandler)`，等价于清单行的 `http.HandleFunc("/<WS_PATH>", handler)`。`<WS_PATH>` 是不带前导斜杠的路径段（默认 `ws`，对应实际 URL 路径 `/ws`），这样 `"/"+cfg.WSPath` 才不会出现双斜杠。Go 1.22+ 的 `ServeMux` 会把 `{`、方法名空格等解释成路由模式语法，因此代码只允许 `[A-Za-z0-9._~-]` 与单 `/` 分隔的非 `.`/`..` 段，拒绝以 `/` 开头或结尾、含连续 `//` 或 `..` 段的路径。
2. 升级器：在 handler 内构造 `upgrader := websocket.Upgrader{Subprotocols: []string{st.cfg.WSSubprotocol}, CheckOrigin: func(*http.Request) bool { return true }}`，另显式关闭压缩（`EnableCompression: false`，避免 `permessage-deflate` 改变线上载荷长度与熵）并设 `HandshakeTimeout: 10s`。`CheckOrigin` 为 `nil` 时 gorilla 默认做同源 `Origin`/`Host` 比较；显式返回 `true` 会放行任意 `Origin` 或无 `Origin` 的非浏览器客户端（WinHTTP 默认就不发 `Origin`）。非浏览器客户端看不到浏览器 SOP 保护，CSWSH 风险只在使用 Cookie 鉴权的浏览器场景成立，但靶场外仍不应照搬 `return true`。
3. `conn, err := upgrader.Upgrade(w, r, nil)`：gorilla 在升级前依次检查请求方法为 `GET`（否则回 `405`）、`Connection` 含 `upgrade`、`Upgrade` 含 `websocket`（否则 `400`）、`Sec-WebSocket-Version` 为 `13`（否则回 `426` 并带响应头 `Sec-WebSocket-Version: 13`）、`Sec-WebSocket-Key` 非空与 `CheckOrigin` 通过（失败 `403`/`400`）。通过后服务端计算 `Sec-WebSocket-Accept = base64(SHA1(key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"))` 并返回 `101 Switching Protocols`，随后 `http.Hijacker` 接管底层 TCP 连接。SHA-1 在这里只是 RFC 6455 规定的派生函数，不是身份认证（见库内 `rfc6455.txt` §4.2、§10.8）。
4. 子协议选择与回显规则（RFC 6455 §4.2.2，`rfc6455.txt` §11.3.4 附近条款）：
   - 客户端在请求头 `Sec-WebSocket-Protocol` 里提供 `1#token` 候选列表；服务端 `Upgrader.Subprotocols` 非空时，gorilla 按**服务端列表顺序**优先匹配客户端也提供的 token。命中时服务端在 `101` 响应里写 `Sec-WebSocket-Protocol: <选中值>`，且 `conn.Subprotocol()` 返回该值。
   - 如果客户端没发 `Sec-WebSocket-Protocol`，或双方列表无交集，RFC 6455 要求服务端**不发送**该响应头（空值语义是「无子协议」null，**空字符串不是合法子协议值**）。gorilla 遇到这种情况不会拒绝升级，而是仍完成 `101`，`conn.Subprotocol()` 返回 `""`。
   - 本卡要求业务帧格式绑定在 `<WS_SUBPROTOCOL>` 上，因此 `Upgrade` 成功后立即检查 `conn.Subprotocol() != st.cfg.WSSubprotocol`：不一致或未协商出子协议时，以 WebSocket `Close`（状态码 `1008` Policy Violation、原因 `subprotocol required`）关闭连接，记 `subprotocol.mismatch`（`rc=3`、`E_TYPE`）。所以防守方抓包会看到「101 已回、紧跟一条 Close 1008」，不能把 `101` 等同于会话可用。
   - 子协议 token 只能是 RFC 6455 `token` 字符集，长度 1–128，不允许空格、逗号、`/`、`:`；默认示例值 `cskf-ws` 只是靶场标识，可随时通过配置改掉，检测规则不能只写死这一个字符串。
5. 版本与密钥头：`Sec-WebSocket-Version: 13` 与 `Sec-WebSocket-Key`（16 字节随机数的 Base64）由客户端发送，服务端**不会**也不应在响应里回显 `Sec-WebSocket-Key`；服务端响应对应头是 `Sec-WebSocket-Accept` 与（协商成功时）`Sec-WebSocket-Protocol`。gorilla 只检查 `Sec-WebSocket-Key` 非空，客户端若随意填非 16 字节 Base64 字符串 gorilla 也可能放行——严格按 RFC 6455 §4.1 检查 16 字节 nonce 属于客户端/网关校验职责（`coder/websocket` 默认校验 16 字节，gorilla 此处更宽松）。

### 与 R-C2X-08 WinHTTP 客户端的配对矩阵

需求行要求「与 R-C2X-08 WinHTTP 客户端配对：客户端需 `Sec-WebSocket-Version: 13`、`Sec-WebSocket-Key`，服务端回显 `Sec-WebSocket-Protocol: <WS_SUBPROTOCOL>`」。对照已交付的 [channel/WebSocketC2.md](../channel/WebSocketC2.md)（按官方文档核对其行为，本次未实机联调），配对面与未改动代码时的差异如下：

| 维度 | 本卡（R-C2X-60 服务端） | R-C2X-08（`WebSocketC2.md`）原始行为 | 直接互连结果与配对条件 |
| --- | --- | --- | --- |
| HTTP 方法与版本头 | `GET`、HTTP/1.1，`Sec-WebSocket-Version` 必须为 `13` | WinHTTP 设 `WINHTTP_OPTION_UPGRADE_TO_WEB_SOCKET` 后自动补 `Upgrade: websocket`、`Connection: Upgrade`、`Sec-WebSocket-Version: 13`、`Sec-WebSocket-Key` | 握手请求头兼容；客户端不要手工重复添加 `Upgrade`/`Connection`/`Sec-WebSocket-Key`/`Sec-WebSocket-Version` |
| 密钥与 101 校验 | gorilla 校验 `Key` 非空并回 `Sec-WebSocket-Accept` 与 `101` | WinHTTP 栈自动校验响应 `Sec-WebSocket-Accept`，`WinHttpQueryHeaders` 确认 `101` 后调 `WinHttpWebSocketCompleteUpgrade` | `101` 与 `Accept` 校验链路配对成立；本卡默认 `ws://` 明文，R-C2X-08 原文默认 `wss://` 走 `WINHTTP_FLAG_SECURE`，联调时需改用测试 CA 反代或同步改客户端 scheme |
| 子协议请求头 | `Subprotocols: []string{<WS_SUBPROTOCOL>}`，客户端提供同名 token 才在 101 回显 `Sec-WebSocket-Protocol` | 原文明确「`Sec-WebSocket-Protocol` 不发送」 | **原版 R-C2X-08 不会收到子协议回显**，本卡随后发 Close `1008` 断开；要让服务端回显 `<WS_SUBPROTOCOL>`，客户端请求必须先带上该子协议 token |
| WinHTTP 指定子协议的方式 | — | `WinHttpWebSocket...` API 本身无子协议参数；能否经 `WinHttpAddRequestHeaders` 透传 `Sec-WebSocket-Protocol` 取决于 WinHTTP 版本对受管握手的处理 | 本卡未在 WinHTTP 下实测手工加 `Sec-WebSocket-Protocol` 的结果（**写卡时回填**）；若要确定验证服务端子协议回显，可在隔离靶场用 gorilla `Dialer{Subprotocols: ...}` 写 20 行测试客户端，或在反代层核对头部是否到达 |
| 首条业务消息 | 升级后只接受 `websocket.BinaryMessage`（opcode `0x2`） | 原版首帧发 **文本帧** register JSON，并期待文本 register 响应（10s 超时） | 原版文本帧一到本卡即触发 `1003`（`E_TYPE`）关闭；配对需客户端跳过文本 register 直接发本卡二进制帧，或在服务端另开兼容模式（本卡不混用两套首帧语义） |
| 二进制载荷格式 | 7B 头 `seq(4B 大端)+type(1B)+len(2B 大端)` + `payload`，`type` 为本卡单字节枚举 | D03 方案 B：`4B 大端 N` + N 字节信封 UTF-8 JSON，opcode `0x2` | 线缆格式不同，不能直接互解；把 D03 信封 JSON 作为 `payload` 塞进本卡 7B 头内即可同时保留 7B 帧头和 D03 字段（受 `len` ≤65535 与 `<MAX_FRAME_BYTES>` 双重限制） |
| 掩码方向 | 客户端→服务端帧必须 `MASK=1`（gorilla 栈强制检查，未掩码由 gorilla 判协议错误并关 `1002`）；服务端→客户端 `MASK=0` | WinHTTP 栈自动给上行帧加掩码，接收时校验服务端帧不带掩码 | 掩码层完全兼容，无需手工处理掩码密钥 |
| 协议心跳 Ping/Pong | 服务端每 `<PING_INTERVAL_S>` 主动 `WriteMessage(PingMessage, ...)`，读循环 `SetPongHandler` 续期读截止；连续 2 个周期未见 Pong 发 Close 并清队列 | WinHTTP 栈自动回应收到的 Ping（内部回 Pong，不上抛给 `WinHttpWebSocketReceive`）；自身每 30s 发协议保活 Ping（`WINHTTP_OPTION_WEB_SOCKET_KEEPALIVE_INTERVAL`） | WinHTTP 栈能自动回答服务端 Ping，因此在 <1s 内回 Pong 的场景下本卡不会误判超时；反向由客户端发出的 Ping 由本卡 `SetPingHandler` 显式回 Pong |
| 关闭码 | 主动正常停服用 `1000`；子协议不符 `1008`；结构错误 `1002`；类型不符 `1003`；超限 `1009` | R-C2X-08 把 `1000` 当重连信号；`1002`/`1009` 记 `E_FRAME` 后重连；`1003` 记 `E_TYPE` 后重连；`1008` 记 `E_AUTH` 且**不重连** | 注意 `1008` 在 R-C2X-08 里会触发「鉴权失败退出 4」语义，子协议测试客户端若基于 R-C2X-08 修改，要把 `1008` 分支改为子协议告警重试 |

### Ping/Pong、读截止时间与「连续 2 次超时」的关系

清单行同时要求「`conn.SetReadDeadline(now+<PONG_TIMEOUT_S>)`，`SetPongHandler` 内续期」与「每 `<PING_INTERVAL_S>` 发 `PingMessage`，连续 2 次超时未收 Pong 则 `CloseMessage` 并清队列」。这两者必须拆开理解，否则会写出第一个漏 Pong 就断连、或读超时后死循环读坏连接的程序：

- **gorilla 读超时是粘性的**：gorilla/websocket 官方文档规定，一次读超时发生后连接读状态即视为损坏，必须关闭连接，不能指望下一次 `ReadMessage` 恢复正常。因此读循环捕获到 `net.Error.Timeout()` 时，本卡直接记 `read.timeout`（`E_TIMEOUT`）并主动关闭、清队列，绝不继续 `ReadMessage`。
- **双超时分工**：`<PING_INTERVAL_S>` 驱动**软心跳计数**（写泵内实现）：写泵每到一个 Ping 周期，先比较自上次周期以来 `SetPongHandler` 是否递增过 `pongSeq` 计数器——没递增则 `missed++`（第 1 次记 `pong.missed` WARN 并继续发 Ping），递增过则 `missed` 清零；当 `missed >= 2` 时发送 `CloseMessage`（状态码 `1000`、原因 `pong timeout`）、排空发送队列并 `conn.Close()`。默认 `PING_INTERVAL_S=10`、`PONG_TIMEOUT_S=25` 时，客户端完全不回 Pong 的典型断连时刻是第 2 个 Ping 周期边界（约 `2×<PING_INTERVAL_S>` 秒），`SetReadDeadline` 不会抢在第 2 次软判定之前误伤。
- **`<PONG_TIMEOUT_S>` 硬兜底**：升级后立即执行一次 `conn.SetReadDeadline(time.Now().Add(pongTimeout))`，之后每次 `SetPongHandler` 回调里续期为 `now + <PONG_TIMEOUT_S>`（同时 `pongSeq` 加一并返回续期错误给读循环）。它是针对「写泵卡死或节拍未触发但底层长期无任何 Pong」的硬截止时间。代码只强制 `pong_timeout_s >= ping_interval_s`；若实验者把 `PONG_TIMEOUT_S` 配得小于 `2×<PING_INTERVAL_S>`（例如 ping=10s、pong=15s），硬读超时会在第 2 次软计数之前触发并关闭，这属于配置语义本身，日志里看事件名 `read.timeout`（硬截止）还是 `pong.timeout`（2 次软计数）即可区分。
- **为什么超时 Close 用 `1000` 而不是 `1005`/`1006`**：`1005`（No Status Received）和 `1006`（Abnormal Closure）按 RFC 6455 只能作为本地记录值，绝不能写入线上 Close 帧载荷；超时是服务端主动关闭，故用合法可发送的 `1000` 并在 2 字节状态码后的 UTF-8 reason 中写明 `pong timeout`（reason ≤123 字节，保证控制帧总载荷 ≤125 字节），方便抓包在 Wireshark `websocket.close.reason` 与日志中同时定位原因。选择 `1000` 也避免把 R-C2X-08 的 `1001`/未知关闭码映射引入混淆；它的代价是原版 R-C2X-08 看到 `1000` 会按重连处理，靶场判读时要结合 reason 与本端 `pong.timeout` 日志。

### gorilla 并发模型、队列清理与读写锁边界

- gorilla/websocket 硬性约束是**同一时刻最多 1 个 goroutine 读、1 个 goroutine 写**，允许多个 goroutine 并发调用的例外只有 `Close` 和 `WriteControl`。本卡读循环在 HTTP handler 当前 goroutine 跑（`ReadMessage` 同时负责驱动控制帧回调）；`WriteMessage(BinaryMessage, ...)`、周期 `WriteMessage(PingMessage, ...)` 和对应的 `SetWriteDeadline` **全部集中在同一个写泵 goroutine `runWriter`** 中，绝不在读循环或 HTTP 入队接口里直接调 `WriteMessage`，从结构上消除 gorilla 常见的 `concurrent write to websocket connection` panic。
- 连接主动关闭、发送 `CloseMessage` 与清队列统一收敛到 `Session.cleanup`（`sync.Once` 保证只执行一次）：先 `cancel()` 关闭会话 `ctx` 让写泵优先退出循环，再在 `queueMu` 保护下**非阻塞排空** `sendQ` 统计丢弃条数与字节，随后用并发安全的 `conn.WriteControl(CloseMessage, ...)` 发送关闭帧（仅在需要主动发 Close 时），最后 `conn.Close()` 关闭底层 TCP 连接以解除任何阻塞中的读写。
- `sendQ` 通道只排空、不 `close`：HTTP 操作端 `enqueue` 与清理并发时，若关闭通道可能引发 `send on closed channel` panic；本卡用 `closed` 标志（与 `queueMu` 同步）+ 非阻塞投递（`select ... default`）保证「关闭后入队立即返回错误、通道满立即返回限流而不是无限阻塞」。队列满时不把整条连接打死，操作端 HTTP 接口回 `429`（`E_RATE_LIMIT`）。
- `SetPongHandler` 与 `SetPingHandler` 的回调都在读循环 goroutine 内同步执行：回调里只做原子计数、`SetReadDeadline`、短日志与并发安全的 `WriteControl(PongMessage, ...)`，绝不调用 `conn.WriteMessage` 或阻塞写 `sendQ`。`SetCloseHandler` 保持 gorilla 默认实现（自动按 RFC 回 Close 帧），对端 Close 的状态码和原因从 `ReadMessage` 返回的 `*websocket.CloseError` 里读取；自己重写 `SetCloseHandler` 若不补回 Close 帧会破坏关闭握手。

### 7 字节帧结构、字段校验顺序与关闭码

帧布局（单条 WebSocket 消息 = 恰好一帧，不跨消息拼半帧，也不在一消息里连发多帧）：

- 字节偏移 `[0:4]`：`seq`，`uint32` 大端；同一连接上客户端上行的 `seq` 必须严格递增（读循环单 goroutine 内用局部变量 `lastSeq` 检查，出现重复、回退或跳跃回退都判 `seq` 非法；不处理 `2^32` 回绕）。服务端下行 `seq` 在 `queueMu` 内分配并编码入队，保证队列先进先出顺序与 `seq` 递增顺序一致。
- 字节偏移 `[4]`：`type`，1 字节应用层类型（本卡自定义枚举，**不是** WebSocket opcode，也不是 D03 JSON 里的 `type` 字符串）：`0x01` task（仅服务端→客户端，客户端发来判方向错误）、`0x02` result（客户端→服务端，收到后服务端自动入队一条 `0x03` ack 便于观察下行）、`0x03` ack（双向，允许 0 字节载荷）、`0x04` beacon（客户端→服务端）。Ping/Pong/Close 走 RFC 6455 控制帧，不占 `type` 字节。
- 字节偏移 `[5:7]`：`len`，`uint16` 大端，**只表示 payload 字节数，不含 7 字节头**。因此必须满足 `int(len) == len(msg)-7`；声明值与实际载荷不一致（无论多报还是少报）都判 `E_FRAME` 并以 `1002` 关闭。
- 字节偏移 `[7:7+len]`：`payload` 原始字节。本卡不强制解析 JSON，但要求 `0x02` result 与 `0x04` beacon 的 `len > 0`（`len=0` 判 `E_FRAME` 关闭 `1002`），`0x03` ack 允许 `len=0`。

校验顺序与关闭码映射：先过 gorilla 栈层校验（客户端帧掩码、RSV/opcode、控制帧长度、读限额 `SetReadLimit(7+effectiveMaxPayload)`）→ 再判 WebSocket 消息类型必须 `websocket.BinaryMessage`（否则 `1003` / `E_TYPE`）→ 再判 7B 头长度、`declared len ≤ min(<MAX_FRAME_BYTES>, 65535)`（超限 `1009` / `E_FRAME`）与 `declared len == 实际 payload 长`（不符 `1002` / `E_FRAME`）→ 再判 `type` 与方向（`1003` / `E_TYPE`）→ 最后判 `seq` 单调递增（违反 `1002` / `E_FRAME`）。注意当整条 WS 消息长度超过 `SetReadLimit` 时，gorilla 会在把消息交给应用前**自己发出 `1009` 并返回读限额错误**（错误文本含 `read limit exceeded`），所以超限日志事件是 `frame.oversize`、底层已经发过一次 Close 1009，本卡不再重复写第二条 Close。这也解释了为什么测试 `<MAX_FRAME_BYTES>` 的应用层 `len` 分支时，最好把 `<MAX_FRAME_BYTES>` 配成 `4096` 之类小于 65535 的值：让 `len` 声明值在「超过 4096 但未超过整条消息上限」或接近阈值的路径上更容易单独观察；默认 1048576 下，uint16 物理上限 65535 先生效，有效载荷上限就是 65535。

### 占位符与替代库说明

- 需求行列出的 7 个占位符中，`<C2_HOST>`、`<C2_PORT>` 是 D02 固定表占位符；`<MAX_FRAME_BYTES>` 对应 D02 `<MAX_FRAME>` 的单帧字节上限语义（本卡键名用 `max_frame_bytes` 以与清单一字对应）；`<WS_PATH>`、`<WS_SUBPROTOCOL>`、`<PING_INTERVAL_S>`、`<PONG_TIMEOUT_S>` 是本通道专有参数，按 D02 同一命名规律派生 JSON 键与 `CSKF_*` 环境变量。另使用 D02 固定的 `<LOG_LEVEL>` 与入口 `<CONFIG_FILE>`（`<LOG_LEVEL>` 控制 stderr 日志过滤，`<CONFIG_FILE>` 只决定配置文件路径，不新增日志文件落盘）。本卡不读 `<AUTH_TOKEN>`、`<TLS_*>`、`<SESSION_ID>` 入参；会话 `sid` 由服务端每次升级为每条连接生成 8 字节随机数的 16 位小写 hex。
- `github.com/gorilla/websocket` v1.5.x 是 BSD-2-Clause 许可的成熟 Go 模块，不在 D02 第 8 节外部工具表内，获取方式与校验见下方 `构建：` 行；离线靶场应在联网构建机用 `go mod download` + `go mod verify` 验证后做 `go mod vendor` 或打包模块缓存拷入，不在本库提交 `vendor/` 或二进制。
- 替代选项 `nhooyr.io/websocket`（旧名）已迁移为 `github.com/coder/websocket`，其 API 不是 `Upgrader/ReadMessage/SetPongHandler` 这一套：服务端入口是 `websocket.Accept(w, r, &websocket.AcceptOptions{Subprotocols: ...})`，收发是 `conn.Read(ctx)` / `conn.Write(ctx, websocket.MessageBinary, b)`（返回消息类型枚举），超时与 Pong 等待主要依赖 `context` 取消和 `conn.Ping(ctx)`，**没有**同名 `SetReadDeadline`/`SetPongHandler`。且库内归档的 `coder/websocket` 固定提交 `a3ffca62...` 的 `go.mod` 写的是 `go 1.26`（高于本卡 Go 1.21+ 基线）。因此若改用该库，需要按「context 超时 + 读循环 ctx + Ping 回执」重写并发模型，本卡源码不能直接替换 import 路径。

## 配置、占位符与日志

配置按 D02 四层优先级合并：**命令行参数 > `CSKF_*` 环境变量 > JSON 配置文件字段 > 编译期默认变量**。配置文件路径按 `--config` > `CSKF_CONFIG` > `./cskf.json`（默认变量 `defaultConfigFile`）解析；显式指定（命令行或环境变量）但文件不存在退出 1（`E_ARG`），默认路径 `./cskf.json` 不存在则跳过文件层。Go 的编译期覆盖用 `-ldflags "-X main.变量名=字符串值"`（`default*` 变量全部是字符串类型以便 `-X` 覆盖），对应 D02 的 `CSKF_<NAME>_DEFAULT` 宏。空字符串环境变量视为未设置（不覆盖下层值）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 编译期默认变量（`-X` 名） | 约束与本卡说明 |
| --- | --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，`127.0.0.1`（D02） | `c2_host` | `CSKF_C2_HOST` | `--c2-host` | `main.defaultC2Host` | 仅 `localhost`、回环 IP 或私网 IP；拒绝 `0.0.0.0`/`::` 与公网地址；非法退出 1 `E_ARG` |
| `<C2_PORT>` | uint16，`8443`（D02） | `c2_port` | `CSKF_C2_PORT` | `--c2-port` | `main.defaultC2Port` | 1–65535 十进制整数；越界退出 1 `E_ARG` |
| `<WS_PATH>` | string，`ws`（专有，映射 `/<WS_PATH>`） | `ws_path` | `CSKF_WS_PATH` | `--ws-path` | `main.defaultWSPath` | 不带前导/末尾 `/`，长 1–256，非 `.`/`..` 段、无连续 `//`，字符集 `[A-Za-z0-9._~-/]`；非法退出 1 `E_ARG` |
| `<WS_SUBPROTOCOL>` | string，`cskf-ws`（专有） | `ws_subprotocol` | `CSKF_WS_SUBPROTOCOL` | `--ws-subprotocol` | `main.defaultWSSubprotocol` | RFC 6455 token 1–128 字符；非 token 或空串退出 1 `E_ARG` |
| `<PING_INTERVAL_S>` | uint32 秒，`10`（专有） | `ping_interval_s` | `CSKF_PING_INTERVAL_S` | `--ping-interval-s` | `main.defaultPingIntervalS` | 1–300 秒；决定写泵 Ping 周期与漏 Pong 计数周期 |
| `<PONG_TIMEOUT_S>` | uint32 秒，`25`（专有） | `pong_timeout_s` | `CSKF_PONG_TIMEOUT_S` | `--pong-timeout-s` | `main.defaultPongTimeoutS` | 2–600 秒，且 `>= ping_interval_s`；为读截止与 `SetPongHandler` 续期窗口；小于 `2×ping_interval_s` 时硬读超时先触发 |
| `<MAX_FRAME_BYTES>` | uint32 字节，`1048576`（映射 D02 `<MAX_FRAME>`） | `max_frame_bytes` | `CSKF_MAX_FRAME_BYTES` | `--max-frame-bytes` | `main.defaultMaxFrameBytes` | 1024–4194304；单帧实际 payload 上限取 `min(本值, 65535)`（2 字节 `len` 字段物理上限） |
| `<LOG_LEVEL>` | enum，`INFO`（D02） | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `main.defaultLogLevel` | 大写 `DEBUG`/`INFO`/`WARN`/`ERROR`；低于该级别不写 stderr |
| `<CONFIG_FILE>` | path，`./cskf.json`（D02 入口） | —（入口不在 JSON 内） | `CSKF_CONFIG` | `--config` | `main.defaultConfigFile` | UTF-8 JSON 对象，≤1 MiB、无 BOM、无重复键、无尾随数据；路径长 ≤260 |

补充校验规则：JSON 中字符串字段必须真是 JSON 字符串（写 `null`、数字或布尔判类型不符退出 3 `E_VERIFY`）；整数字段必须真是无小数点/无指数的 JSON 整数（写 `"8443"` 字符串退出 3 `E_VERIFY`）。合并后做十进制解析时，环境变量值非纯十进制数字退出 3 `E_VERIFY`（D02 第 3.2 节第 4 步），命令行/JSON 数值越界退出 1 `E_ARG`。未知 JSON 字段忽略并记一次 `WARN config.ignored_fields`，日志只写未知字段个数，不打印键值。`--selftest` 是命令行自检开关（非占位符），只做配置合并与纯内存帧编解码断言，不读网络、不监听端口、不写文件。

配置文件示例（保存为 `cskf.json`，合法 RFC 8259 JSON；所有值均为隔离靶场默认值）：

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "ws_path": "ws",
  "ws_subprotocol": "cskf-ws",
  "ping_interval_s": 10,
  "pong_timeout_s": 25,
  "max_frame_bytes": 1048576,
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场或本机回环使用；若临时改端口、路径或子协议做规避对照，保持监听地址为回环/私网且两端 `ws_path`、`ws_subprotocol` 一致；不要将真实内网服务地址写入该文件。
检测/噪声：配置文件落盘本身在 Windows 上可对应 Sysmon 11（FileCreate，需配置启用）与 EDR 文件事件；JSON 文件内容不含令牌，但若实验者自行扩展鉴权字段则不入库、不进日志。

JSON Lines 日志示例（程序固定写到 `stderr`，每条一行 UTF-8 JSON；会话 ID、对端临时端口、时间戳均为虚构示例；前 7 行是正常链路，后 5 行是各自独立的异常分支摘录，不表示同一次会话连续发生）：

```jsonl
{"ts":"2026-12-23T08:00:00.101Z","level":"INFO","component":"ws-server","event":"server.start","session_id":"","task_id":"","rc":0,"msg":"listening: addr=127.0.0.1:8443 route=/ws subprotocol=cskf-ws ping_s=10 pong_s=25 max_frame_bytes=1048576 effective_max_payload=65535","remote_addr":"127.0.0.1:8443"}
{"ts":"2026-12-23T08:00:01.205Z","level":"INFO","component":"ws-server","event":"handshake.ok","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"upgrade 101 and subprotocol negotiated: subprotocol=cskf-ws version=13","remote_addr":"127.0.0.1:51234","duration_ms":3}
{"ts":"2026-12-23T08:00:03.210Z","level":"INFO","component":"ws-server","event":"enqueue.ok","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"operator enqueued frame: type=1","remote_addr":"127.0.0.1:51234","bytes":16}
{"ts":"2026-12-23T08:00:03.211Z","level":"INFO","component":"ws-server","event":"frame.sent","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"binary frame written: seq=1 type=1","remote_addr":"127.0.0.1:51234","bytes":16,"duration_ms":0}
{"ts":"2026-12-23T08:00:10.102Z","level":"INFO","component":"ws-server","event":"ping.sent","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"PingMessage written","remote_addr":"127.0.0.1:51234","bytes":13}
{"ts":"2026-12-23T08:00:10.115Z","level":"DEBUG","component":"ws-server","event":"pong.recv","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"Pong received; read deadline extended","remote_addr":"127.0.0.1:51234"}
{"ts":"2026-12-23T08:00:14.300Z","level":"INFO","component":"ws-server","event":"frame.recv_result","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"result frame accepted: seq=41 type=2","remote_addr":"127.0.0.1:51234","bytes":18}
{"ts":"2026-12-23T08:01:00.000Z","level":"WARN","component":"ws-server","event":"subprotocol.mismatch","session_id":"","task_id":"","rc":3,"msg":"negotiated subprotocol mismatch or empty; sending Close 1008","err":"E_TYPE: subprotocol required","remote_addr":"127.0.0.1:51301"}
{"ts":"2026-12-23T08:01:05.000Z","level":"WARN","component":"ws-server","event":"frame.type_rejected","session_id":"a1b2c3d4e5f60719","task_id":"","rc":3,"msg":"non-binary WS message rejected (opcode=1); Close 1003","err":"E_TYPE: only BinaryMessage accepted","remote_addr":"127.0.0.1:51302"}
{"ts":"2026-12-23T08:01:20.000Z","level":"WARN","component":"ws-server","event":"frame.oversize","session_id":"a1b2c3d4e5f6071a","task_id":"","rc":3,"msg":"WS message exceeded read limit or declared len too big","err":"E_FRAME: payload exceeds max","remote_addr":"127.0.0.1:51303","bytes":0}
{"ts":"2026-12-23T08:02:20.000Z","level":"WARN","component":"ws-server","event":"pong.timeout","session_id":"a1b2c3d4e5f6071b","task_id":"","rc":2,"msg":"missed 2 consecutive ping intervals without Pong; Close and drain queue","err":"E_TIMEOUT: missed 2 pongs","remote_addr":"127.0.0.1:51304"}
{"ts":"2026-12-23T08:02:20.004Z","level":"INFO","component":"ws-server","event":"session.closed","session_id":"a1b2c3d4e5f6071b","task_id":"","rc":2,"msg":"session closed: code=1000 reason=pong timeout dropped_frames=2","err":"E_TIMEOUT","remote_addr":"127.0.0.1:51304","bytes":64}
```
条件：日志固定写 `stderr`，实验时用 shell 重定向到当前用户可读写的临时文件（如 `./ws.jsonl`）供离线分析；程序不主动创建日志文件。`pong.recv` 为 `DEBUG` 级，需将 `log_level` 设为 `DEBUG` 才出现。`session.closed` 的 `rc` 跟随触发关闭的错误分类（正常对端关闭 `rc=0`、Pong 超时 `rc=2`、帧非法 `rc=3`），`bytes` 为本次清理丢弃队列载荷字节数。
检测/噪声：这些 JSONL 是服务端自产应用日志，不是 Windows 或 EDR 遥测，防守方只有在能采集服务端主机文件或 `stderr` 时才看得到；每条 `session.closed` 前一个或多个事件（`pong.timeout`、`frame.invalid`、`subprotocol.mismatch`）解释了断因。日志不含 `Authorization`、Cookie、完整 `Sec-WebSocket-Key` 或帧 payload 原文；分析时用 `jq -e . ws.jsonl` 验证单行 JSON 格式，别把 `session_id` 误当成 D04 `/register` 注册的会话（本卡 `session_id` 是每次 WS 连接的随机连接标识）。

退出码与进程/会话作用域（严格对齐 D02 第 5.1 节，退出码只取 `0`–`4`）：

| 退出码 | 含义与短码覆盖 | 进程级触发场景（影响整个服务端进程退出码） | 会话级对应 `rc`（只关闭该连接、进程继续运行） |
| --- | --- | --- | --- |
| 0 | 成功，`E_OK` | `--help`；`--selftest` 通过；收到 SIGINT/Ctrl+C 或 SIGTERM 完成优雅关停 | 对端发来正常 Close 帧、服务端正常关停主动 Close 1000 |
| 1 | 参数错误，`E_ARG`、`E_NOT_FOUND` | 未知命令行参数、位置参数、缺值；显式 `--config`/`CSKF_CONFIG` 不存在或不可读（非权限原因）；host/port/URI/子协议/周期/上限取值越界或违反约束 | `rc=1` 用于帧内参数语义拒绝（本卡二进制帧结构问题统一归 `E_FRAME` 为 3；`E_NOT_FOUND` 只出现在 HTTP 入队接口查无 `sid` 的响应与日志） |
| 2 | 网络或超时错误，`E_NET`、`E_TIMEOUT`、`E_INTERNAL` | `net.Listen` 绑定失败（非权限原因，如 `EADDRINUSE` 地址已占用）；`Serve` 非 `ErrServerClosed` 异常退出 | 读/写网络断开（`E_NET`）、Pong 连续 2 次超时或硬读超时（`E_TIMEOUT`）、会话 panic 兜底（`E_INTERNAL`） |
| 3 | 校验/解析失败，`E_JSON`、`E_VERIFY`、`E_FRAME`、`E_TYPE` | 配置文件 >1 MiB、带 BOM、非 UTF-8、JSON 语法错误、重复键、顶层非对象、尾随内容（`E_JSON`）；JSON 字段类型不符或环境变量数值非十进制（`E_VERIFY`）；`--selftest` 内存帧断言失败（`E_VERIFY`） | 非二进制消息、未知/方向不符 `type`、子协议未协商成功（`E_TYPE`）；payload 超限、`len` 与实收不符、头不足 7B、空 result/beacon、seq 非递增（`E_FRAME`） |
| 4 | 权限不足，`E_PERM`、`E_AUTH` | 配置文件读取被操作系统拒绝（`EACCES`/`EPERM`）；绑定端口或地址被拒（如 Linux 普通用户绑 `<1024` 特权端口无 `CAP_NET_BIND_SERVICE`，`EACCES`） | 本卡二进制帧层不启用令牌鉴权，不产生会话级 `E_AUTH` |

构建：`mkdir -p build-ws && cd build-ws`（在临时构建目录保存拼合后的 `WebSocket服务端.go`）后执行 `go mod init lab/ws-server`（首次）与 `go get github.com/gorilla/websocket@v1.5.3`（在线拉取模块；完全离线环境改为配置 `GOPROXY=file:///path/to/modcache/cache/download` 或拷贝已 `go mod vendor` 的依赖目录，禁止来历不明二进制模块），再 `go build -trimpath -o ws-server WebSocket服务端.go`（Go 1.21+，建议按 D02 用 Go 1.22+ 工具链；只提交源码，不提交 `ws-server`/`.exe`、`vendor/` 与 `go.sum` 以外的构建缓存——`go.sum` 也只在临时构建目录使用，不入库）。

校验：`go vet . && jq -e . cskf.json >/dev/null && ./ws-server --selftest`（在 `build-ws` 目录执行；依赖 Go 1.21+、`github.com/gorilla/websocket` v1.5.x、`go.mod`/`go.sum` 已由上一步生成，jq 1.7+；`--selftest` 退出 0 表示四层配置合并与帧编解码内存断言通过，Windows PowerShell 下改用 `go vet .; if ($LASTEXITCODE -eq 0) { jq -e . cskf.json | Out-Null; if ($LASTEXITCODE -eq 0) { ./ws-server.exe --selftest } }`）。离线替换编译期默认值示例：`go build -ldflags "-X main.defaultWSPath=ws2 -X main.defaultMaxFrameBytes=4096" -o ws-server WebSocket服务端.go`。

## 代码单元

以下 10 段按源码顺序排列，每段块首注释标明「文件名 + 第 n/N 段：职责」；按 1→10 顺序拼合（去掉段标注注释行后亦可）即为完整可构建的 `WebSocket服务端.go`（UTF-8 无 BOM）。所有函数与关键分支均在注释中说明输入、输出、失败去向与字节/协议约束。

### 1. 基础声明、编译期默认值与帧常量

本段给出 `package main` 与全部 import（仅标准库和 `github.com/gorilla/websocket`）、对应 D02 默认宏的字符串变量、7 字节帧头偏移与关闭码/应用类型常量、`Config` 结构体及派生参数方法，以及携带退出码分类和短码的 `CardError` 错误类型。默认值只指向回环靶场，编译期覆盖变量统一用字符串是为了兼容 Go `-ldflags -X`。

`WebSocket服务端.go` 第 1/10 段代码如下：

```go
// WebSocket服务端.go 第 1/10 段：基础声明、编译期默认值与帧常量
package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"os/signal"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"syscall"
	"time"
	"unicode/utf8"

	"github.com/gorilla/websocket"
)

// 编译期默认变量对应 D02 的 CSKF_<NAME>_DEFAULT 宏；Go 的 -ldflags -X 只能覆盖字符串变量，
// 因此端口、周期和字节上限也用字符串保存，合并后再做十进制解析；默认值只用于隔离靶场回环。
var (
	defaultC2Host        = "127.0.0.1"
	defaultC2Port        = "8443"
	defaultWSPath        = "ws"
	defaultWSSubprotocol = "cskf-ws"
	defaultPingIntervalS = "10"
	defaultPongTimeoutS  = "25"
	defaultMaxFrameBytes = "1048576"
	defaultLogLevel      = "INFO"
	defaultConfigFile    = "./cskf.json"
)

// 固定 7 字节帧头：seq[0:4](4B 大端) + type[4](1B) + len[5:7](2B 大端) + payload[7:]。
// len 只有 16 位，所以单帧 payload 物理上限是 65535 字节，与 <MAX_FRAME_BYTES> 取小。
const (
	frameHeaderLen      = 7
	maxU16Payload       = 65535
	maxCloseReasonBytes = 123 // RFC 6455 控制帧 <=125B，Close 帧前 2 字节是状态码，reason 最多 123B
	sendQueueCap        = 64 // 每会话待发二进制帧队列容量，满时拒绝新入队而不阻塞调用方
	maxSessions         = 256 // 靶场并发 WS 会话硬上限，防无界 goroutine 与内存增长
	maxConfigBytes      = 1 << 20 // 配置文件上限 1 MiB（D02 约定）

	// 本卡应用层 type 字节（不是 RFC 6455 opcode，也不是 D03 JSON 字符串 type）。
	typeTask   byte = 0x01 // 服务端 -> 客户端任务（由 operator HTTP 接口入队）
	typeResult byte = 0x02 // 客户端 -> 服务端结果（服务端回入队 ack 便于观察下行）
	typeAck    byte = 0x03 // 双向确认（允许 0 字节 payload）
	typeBeacon byte = 0x04 // 客户端 -> 服务端应用状态帧

	// 自定义关闭码常量（数值对应 RFC 6455 标准码），避免在示例里写错库内常量拼写。
	closeNormal      = 1000 // Normal Closure；Pong 超时也用 1000 + reason "pong timeout"
	closeProtocolErr = 1002 // Protocol Error：结构/长度/seq 错误
	closeUnsupported = 1003 // Unsupported Data：文本帧、未知 type、type 方向不符
	closePolicyViol  = 1008 // Policy Violation：子协议未协商成功或会话数达上限
	closeTooBig      = 1009 // Message Too Big：声明长度或整条消息超限
	closeInternal    = 1011 // Internal Error：会话未预期 panic 的兜底关闭码
)

// Config 是四层合并并校验后的最终配置；源码任何位置都不写尖括号占位符字面量。
type Config struct {
	C2Host        string
	C2Port        int
	WSPath        string // 不带前导 "/"，如 "ws"；route() 拼成 "/ws"
	WSSubprotocol string
	PingIntervalS int
	PongTimeoutS  int
	MaxFrameBytes int
	LogLevel      string
	ConfigFile    string
	SelfTest      bool
}

// addr 返回 host:port 监听地址，IPv6 地址自动加方括号；host 已限制为回环或私网。
func (c Config) addr() string { return net.JoinHostPort(c.C2Host, strconv.Itoa(c.C2Port)) }

// route 返回 ServeMux 精确匹配路径 "/" + WSPath；末尾无 "/" 所以不吞掉子路径路由。
func (c Config) route() string { return "/" + c.WSPath }

// effectiveMaxPayload 取 uint16 len 上限 65535 与配置上限的较小者，作为单帧 payload 硬上限。
func (c Config) effectiveMaxPayload() int {
	if c.MaxFrameBytes < maxU16Payload {
		return c.MaxFrameBytes
	}
	return maxU16Payload
}

// 秒到 Duration 的换算集中在此处，避免把毫秒误传进 SetReadDeadline/SetWriteDeadline。
func (c Config) pingInterval() time.Duration { return time.Duration(c.PingIntervalS) * time.Second }
func (c Config) pongTimeout() time.Duration  { return time.Duration(c.PongTimeoutS) * time.Second }

// writeTimeout 是每次 SetWriteDeadline 的写窗口，上限 5s 防止慢客户端把写泵长期挂住。
func (c Config) writeTimeout() time.Duration {
	if d := c.pongTimeout(); d < 5*time.Second {
		return d
	}
	return 5 * time.Second
}

// CardError 同时保存 D02 退出码分类（0-4）、短码和单行原因；实现 error 接口便于跨函数返回。
type CardError struct {
	Code  int
	Short string
	Msg   string
}

// Error 输出 "短码: 原因"，供拼接日志 msg 或 stderr 诊断；日志另写独立 err 字段。
func (e *CardError) Error() string { return e.Short + ": " + e.Msg }

// fail 构造受控错误；调用方只传 D02 允许的退出码 0-4 与对应短码。
func fail(code int, short, msg string) *CardError {
	return &CardError{Code: code, Short: short, Msg: msg}
}
```
条件：仅标准库与 `github.com/gorilla/websocket` v1.5.x；`WebSocket服务端.go` 必须以 UTF-8 无 BOM 保存，`package main` 只能出现一次（即第 1 段开头），拼合时第 2–10 段不得再带 `package` 或 `import`。
检测/噪声：纯声明段本身无运行时行为；`default*` 字符串若被编译期 `-X` 覆盖为敏感值会编进二进制只读数据段（本卡只允许覆盖地址/路径/周期等非秘密项），离线检测或 YARA 扫描二进制可见这些默认字符串，故不要把真实地址或凭据做成编译期默认值。

### 2. JSONL 日志、短码分类与通用解析辅助

本段实现符合 D02 第 4 节的 stderr JSON Lines 输出：固定字段齐全，`session_id`/`task_id` 若不是 16 位小写 hex 一律置空，消息与错误文本截断到合法 UTF-8 ≤256 字节，互斥锁保证多 goroutine 写日志不串行交错。另给出短码到 `rc`（0–4）的映射、纯十进制数字解析与超时错误判断函数，所有日志都不输出载荷原文与凭据。

`WebSocket服务端.go` 第 2/10 段代码如下：

```go
// WebSocket服务端.go 第 2/10 段：JSONL 日志、短码分类与通用解析辅助

// rcOfShort 把 D02 错误短码映射为分类值 rc/退出码（0-4）；未识别短码按 E_INTERNAL 兜底为 2。
func rcOfShort(short string) int {
	switch short {
	case "E_OK":
		return 0
	case "E_ARG", "E_NOT_FOUND":
		return 1
	case "E_NET", "E_TIMEOUT", "E_RATE_LIMIT", "E_INTERNAL":
		return 2
	case "E_VERIFY", "E_FRAME", "E_JSON", "E_VERSION", "E_TYPE", "E_FRAG":
		return 3
	case "E_PERM", "E_AUTH":
		return 4
	default:
		return 2
	}
}

// logLevels 与 D02 枚举一致；minLevel 在 resolveConfig 完成校验后设置一次，之后并发只读。
var logLevels = map[string]int{"DEBUG": 1, "INFO": 2, "WARN": 3, "ERROR": 4}
var logState = struct {
	mu       sync.Mutex
	minLevel int
}{minLevel: 2}

// reWSPath 限制路径为若干非 "." 段（另在 validateWSPath 排除 "."/".." 段）组成的斜杠分隔串；
// reToken 对应 RFC 6455 token 语法（子协议名），不能含空格、逗号、引号、冒号或反斜杠。
var (
	reWSPath = regexp.MustCompile(`^[A-Za-z0-9._~-]+(/[A-Za-z0-9._~-]+)*$`)
	reToken  = regexp.MustCompile("^[!#$%&'*+\\-.^_`|~0-9A-Za-z]{1,128}$")
	reHex16  = regexp.MustCompile(`^[0-9a-f]{16}$`)
)

// errHelp 作为 --help/-h 的内部哨兵错误，让 main 以退出码 0 结束而不是误报 E_ARG。
var errHelp = errors.New("help requested")

// jstr 返回带外层双引号的合法 JSON 字符串（json.Marshal 会转义换行与控制字符）。
func jstr(s string) string {
	b, _ := json.Marshal(s)
	return string(b)
}

// clipUTF8 将字符串按字节截断到 max 以内，并逐字节回退尾部残缺的 UTF-8 序列直到重新合法。
func clipUTF8(s string, max int) string {
	if len(s) > max {
		s = s[:max]
	}
	for len(s) > 0 && !utf8.ValidString(s) {
		s = s[:len(s)-1]
	}
	return s
}

// logEvent 输出一行 JSONL 到 stderr：byteCount/durMS 传 -1 表示省略对应可选字段，不写 null。
// 入参 sid/tid 非 16 位小写 hex 时强制写空串；rc 只应传 0-4；errText 为空时不写 err 字段。
func logEvent(level, event, sid, tid string, rc int, msg, errText, remote string, byteCount, durMS int) {
	lv, ok := logLevels[level]
	if !ok {
		lv, level = 2, "INFO"
	}
	if lv < logState.minLevel {
		return
	}
	// 防御性过滤 ID 格式，确保 session_id/task_id 永远满足 D02 的 ^[0-9a-f]{16}$ 或空串。
	if !reHex16.MatchString(sid) {
		sid = ""
	}
	if !reHex16.MatchString(tid) {
		tid = ""
	}
	if rc < 0 || rc > 4 {
		rc = 2
	}
	msg = clipUTF8(msg, 256)
	errText = clipUTF8(errText, 256)
	// 字段顺序固定便于人工阅读；可选字段按适用性追加，绝不输出 null。
	var b strings.Builder
	b.Grow(256)
	b.WriteString(`{"ts":` + jstr(time.Now().UTC().Format("2006-01-02T15:04:05.000Z")))
	b.WriteString(`,"level":` + jstr(level) + `,"component":"ws-server"`)
	b.WriteString(`,"event":` + jstr(event) + `,"session_id":` + jstr(sid) + `,"task_id":` + jstr(tid))
	b.WriteString(`,"rc":` + strconv.Itoa(rc) + `,"msg":` + jstr(msg))
	if errText != "" {
		b.WriteString(`,"err":` + jstr(errText))
	}
	if remote != "" {
		b.WriteString(`,"remote_addr":` + jstr(remote))
	}
	if byteCount >= 0 {
		b.WriteString(`,"bytes":` + strconv.Itoa(byteCount))
	}
	if durMS >= 0 {
		b.WriteString(`,"duration_ms":` + strconv.Itoa(durMS))
	}
	b.WriteString("}\n")
	// 互斥锁覆盖单次完整写行，避免 handler、写泵和读循环并发时两条 JSON 粘连到同一行。
	logState.mu.Lock()
	_, _ = io.WriteString(os.Stderr, b.String())
	logState.mu.Unlock()
}

// parseUint 只接受非空纯十进制数字（拒绝 "+"、"-"、空格、小数点和指数写法），并做闭区间检查。
func parseUint(s string, minV, maxV uint64) (int, error) {
	if s == "" {
		return 0, errors.New("empty number")
	}
	for i := 0; i < len(s); i++ {
		if s[i] < '0' || s[i] > '9' {
			return 0, errors.New("non-digit character")
		}
	}
	v, err := strconv.ParseUint(s, 10, 32)
	if err != nil || v < minV || v > maxV {
		return 0, errors.New("number out of range")
	}
	return int(v), nil
}

// isTimeoutErr 判断错误链中是否带 net.Error 超时（SetReadDeadline/SetWriteDeadline 触发）。
func isTimeoutErr(err error) bool {
	var ne net.Error
	return errors.As(err, &ne) && ne.Timeout()
}
```
条件：日志统一写 `os.Stderr`（未重定向时直接出现在控制台，不额外落盘）；`logState.minLevel` 在监听与启动会话 goroutine 前一次性赋值，之后不再修改。
检测/噪声：本段是所有事件的输出底座，固定 `component="ws-server"`、事件名为 `^[a-z0-9_.-]` 小写点分字符串；每条日志 ≤4 KiB（msg/err 限长后远小于上限），不记录 `Sec-WebSocket-Key`、`Origin` 全文或业务 payload，降低靶场日志外泄面。

### 3. 二进制帧编解码与关闭原因截断

本段实现 7 字节头的编码与严格解码，都是纯内存函数、不触碰网络或磁盘。解码按「头长 → 声明长度上限 → 声明长度与实际剩余字节一致 → type 与方向白名单/非空约束」顺序返回对应的 WebSocket 关闭码（`1002`/`1003`/`1009`）与 D02 短码（`E_FRAME`/`E_TYPE`）；`closeReason` 保证任何 Close 帧 reason 都 ≤123 字节且为合法 UTF-8。

`WebSocket服务端.go` 第 3/10 段代码如下：

```go
// WebSocket服务端.go 第 3/10 段：二进制帧编解码与关闭原因截断

// DecodedFrame 是一条通过结构校验的二进制帧；Payload 直接引用输入 msg 的切片（零拷贝），
// 调用方只能在当次循环内同步使用，不得修改内容或跨连接保留后当作独立副本。
type DecodedFrame struct {
	Seq     uint32
	Type    byte
	Payload []byte
}

// encodeFrame 把下行载荷编码为 seq(4B BE)+type(1B)+len(2B BE)+payload；输入非法时不分配返回。
// 返回的 error 固定为 *CardError（E_FRAME，分类 3），供 HTTP 入队接口映射为 413 响应。
func encodeFrame(seq uint32, typ byte, payload []byte, maxPayload int) ([]byte, error) {
	if maxPayload <= 0 || maxPayload > maxU16Payload {
		maxPayload = maxU16Payload
	}
	// uint16 len 字段装不下超过 65535 的长度，提前拒绝而不是让 uint16(len) 静默截断成错误长度。
	if len(payload) == 0 && typ != typeAck {
		return nil, fail(3, "E_FRAME", "empty payload only allowed for ack")
	}
	if len(payload) > maxPayload || len(payload) > maxU16Payload {
		return nil, fail(3, "E_FRAME", "payload exceeds max_frame_bytes or uint16 limit")
	}
	// 按精确长度分配整帧缓冲，再按固定偏移写入大端整数与类型字节。
	buf := make([]byte, frameHeaderLen+len(payload))
	binary.BigEndian.PutUint32(buf[0:4], seq)
	buf[4] = typ
	binary.BigEndian.PutUint16(buf[5:7], uint16(len(payload)))
	copy(buf[frameHeaderLen:], payload)
	return buf, nil
}

// decodeFrame 解析一条从客户端收到的完整 WS BinaryMessage；返回 (帧, 0, nil) 或 (零值, WS关闭码, *CardError)。
// 返回的关闭码可直接传给 websocket.FormatCloseMessage；调用方负责在失败后立即结束连接。
func decodeFrame(msg []byte, maxPayload int) (DecodedFrame, int, *CardError) {
	if maxPayload <= 0 || maxPayload > maxU16Payload {
		maxPayload = maxU16Payload
	}
	// 不足 7 字节连长度字段都不全，属于协议结构错误（1002）。
	if len(msg) < frameHeaderLen {
		return DecodedFrame{}, closeProtocolErr, fail(3, "E_FRAME", "header shorter than 7 bytes")
	}
	// 按固定偏移读取字段；len 只表示其后 payload 的字节数，不含 7 字节头。
	seq := binary.BigEndian.Uint32(msg[0:4])
	typ := msg[4]
	declared := int(binary.BigEndian.Uint16(msg[5:7]))
	bodyLen := len(msg) - frameHeaderLen

	// 先判上限再判一致性：声明超长对应 RFC 6455 的 1009 Message Too Big。
	if declared > maxPayload {
		return DecodedFrame{}, closeTooBig, fail(3, "E_FRAME",
			fmt.Sprintf("declared payload %d exceeds max %d", declared, maxPayload))
	}
	// 单消息单帧规则：声明长度与实收字节必须精确相等，杜绝半帧跨消息拼接或尾部夹带。
	if declared != bodyLen {
		return DecodedFrame{}, closeProtocolErr, fail(3, "E_FRAME",
			fmt.Sprintf("declared len %d != actual body %d", declared, bodyLen))
	}

	// 最后按本卡入站白名单判 type 与方向：客户端不得下发 task(0x01)，不得发未知 type。
	switch typ {
	case typeResult, typeBeacon:
		if declared == 0 {
			return DecodedFrame{}, closeProtocolErr, fail(3, "E_FRAME", "result/beacon payload len=0")
		}
	case typeAck:
		// ack 允许空载荷（纯确认）或短确认文本。
	default:
		// typeTask(0x01) 出现在客户端上行方向时也在此落入拒绝，返回 1003 + E_TYPE。
		return DecodedFrame{}, closeUnsupported, fail(3, "E_TYPE",
			fmt.Sprintf("inbound type 0x%02x not allowed", typ))
	}
	return DecodedFrame{Seq: seq, Type: typ, Payload: msg[frameHeaderLen:]}, 0, nil
}

// closeReason 把任意关闭原因裁剪到 <=123 字节且是合法 UTF-8，保证 Close 帧总载荷 <=125 字节。
// RFC 6455 禁止发送 1005/1006/1015 等保留码；调用处传入的 code 均限定为线上合法码。
func closeReason(s string) string {
	s = clipUTF8(s, maxCloseReasonBytes)
	if !utf8.ValidString(s) {
		return "close"
	}
	return s
}
```
条件：仅处理单条完整 `BinaryMessage` 的载荷字节；调用前必须先排除文本消息（由第 7 段读循环检查 `messageType`），因为 `decodeFrame` 只看字节不区分 WS opcode。
检测/噪声：`decodeFrame` 本身无独立日志，失败时由调用方写 `frame.invalid`（`rc=3`、`E_FRAME` 或 `E_TYPE`）并发出对应 Close 码（`1002`/`1003`/`1009`）；攻击者或测试脚本反复发送短头、长度不符、未知 type 或超大声明会在这几组 Close 码上形成显著分布。

### 4. 严格 JSON 配置读取与字段格式校验

本段实现配置文件有界读取与严格语法检查：限制最大 1 MiB，拒绝 UTF-8 BOM、非法 UTF-8、重复键（用 `json.Decoder.Token` 逐个键检查，避免标准 `Unmarshal` 后值覆盖前值）、非对象顶层与对象后的尾随内容，并区分「显式路径缺失退出 1」与「默认路径缺失跳过」。同时实现字符串/整数的 JSON 类型提取与 host、`<WS_PATH>`、子协议、`log_level` 的格式校验。

`WebSocket服务端.go` 第 4/10 段代码如下：

```go
// WebSocket服务端.go 第 4/10 段：严格 JSON 配置读取与字段格式校验

// loadJSONMap 读取 JSON 对象配置并返回键到原始 JSON 值的映射。
// explicit 为 true 表示路径来自 --config 或 CSKF_CONFIG，不存在即 E_ARG(1)；默认路径不存在返回 (nil, nil)。
func loadJSONMap(path string, explicit bool) (map[string]json.RawMessage, error) {
	f, err := os.Open(path)
	if err != nil {
		// 默认配置文件不存在允许继续走环境变量与默认值；显式指定文件缺失按 D02 退出 1。
		if os.IsNotExist(err) && !explicit {
			return nil, nil
		}
		if errors.Is(err, syscall.EACCES) || errors.Is(err, syscall.EPERM) {
			return nil, fail(4, "E_PERM", "permission denied opening config file")
		}
		return nil, fail(1, "E_ARG", "config file missing or unreadable")
	}
	defer f.Close()
	// LimitReader 最多读 1 MiB+1 字节，既限制内存又能在超长时可靠识别超限。
	raw, err := io.ReadAll(io.LimitReader(f, maxConfigBytes+1))
	if err != nil {
		return nil, fail(1, "E_ARG", "config file read failed")
	}
	if len(raw) > maxConfigBytes {
		return nil, fail(3, "E_JSON", "config file exceeds 1 MiB")
	}
	// D02/D03 不接受 BOM；UTF-8 不合法单独前置检查，避免解码器跳过坏字节。
	if bytes.HasPrefix(raw, []byte{0xEF, 0xBB, 0xBF}) {
		return nil, fail(3, "E_JSON", "config must not have UTF-8 BOM")
	}
	if !utf8.Valid(raw) {
		return nil, fail(3, "E_JSON", "config is not valid UTF-8")
	}

	dec := json.NewDecoder(bytes.NewReader(raw))
	// 顶层必须是 '{'；空文件、数组、字符串或 null 在这里直接判 E_JSON(3)。
	tok, err := dec.Token()
	if err != nil || tok != json.Delim('{') {
		return nil, fail(3, "E_JSON", "config top level must be a JSON object")
	}
	m := make(map[string]json.RawMessage)
	for dec.More() {
		kt, err := dec.Token()
		key, ok := kt.(string)
		if err != nil || !ok {
			return nil, fail(3, "E_JSON", "invalid object key")
		}
		// json.Unmarshal 默认对重复键后值覆盖前值，这里显式拒绝重复键以消除解析歧义。
		if _, dup := m[key]; dup {
			return nil, fail(3, "E_JSON", "duplicate key in config object")
		}
		var val json.RawMessage
		if err := dec.Decode(&val); err != nil {
			return nil, fail(3, "E_JSON", "invalid JSON value in config")
		}
		m[key] = val
	}
	// 收尾确认读到 '}'，且之后只剩空白直到 EOF（防止拼接第二个 JSON 或尾随垃圾）。
	if end, err := dec.Token(); err != nil || end != json.Delim('}') {
		return nil, fail(3, "E_JSON", "unclosed config object")
	}
	if _, err := dec.Token(); !errors.Is(err, io.EOF) {
		return nil, fail(3, "E_JSON", "trailing data after config object")
	}
	return m, nil
}

// jsonStringField 只接受 JSON 字符串字面量；特别拒绝 null（Unmarshal 进 string 对 null 不报错）。
func jsonStringField(raw json.RawMessage) (string, error) {
	t := strings.TrimSpace(string(raw))
	if len(t) == 0 || t[0] != '"' {
		return "", fail(3, "E_VERIFY", "expected JSON string field")
	}
	var s string
	if err := json.Unmarshal([]byte(t), &s); err != nil {
		return "", fail(3, "E_VERIFY", "invalid JSON string value")
	}
	return s, nil
}

// jsonIntField 只接受无正负号、无小数点、无指数形式的 JSON 整数文本，返回十进制字符串供后续解析。
func jsonIntField(raw json.RawMessage) (string, error) {
	t := strings.TrimSpace(string(raw))
	if t == "" {
		return "", fail(3, "E_VERIFY", "expected integer field")
	}
	for i := 0; i < len(t); i++ {
		if t[i] < '0' || t[i] > '9' {
			return "", fail(3, "E_VERIFY", "expected unsigned integer JSON number")
		}
	}
	return t, nil
}

// validateHost 落实靶场边界：只允许 localhost、回环 IP 或私网 IP，禁止通配监听与公网地址。
func validateHost(host string) error {
	if host == "localhost" {
		return nil
	}
	ip := net.ParseIP(host)
	if ip == nil || ip.IsUnspecified() || !(ip.IsLoopback() || ip.IsPrivate()) {
		return fail(1, "E_ARG", "c2_host must be localhost, loopback or private IP (no wildcard)")
	}
	return nil
}

// validateWSPath 校验不带前后斜杠的路径段；正则不允许多余斜杠，再显式排除 "." 与 ".." 段防路径清洗跳路由。
func validateWSPath(p string) error {
	if len(p) < 1 || len(p) > 256 || !reWSPath.MatchString(p) {
		return fail(1, "E_ARG", "ws_path must be 1-256 chars without leading/trailing slash")
	}
	for _, seg := range strings.Split(p, "/") {
		if seg == "." || seg == ".." {
			return fail(1, "E_ARG", "ws_path segments must not be dot segments")
		}
	}
	return nil
}

// validateSubprotocol 校验 RFC 6455 token 子协议名（非空，1-128 个合法 token 字符）。
func validateSubprotocol(s string) error {
	if !reToken.MatchString(s) {
		return fail(1, "E_ARG", "ws_subprotocol must be a single RFC token of 1-128 chars")
	}
	return nil
}

// validateLogLevel 校验 D02 日志级别枚举，只接受大写四个值，防止拼写错误静默关闭全部日志。
func validateLogLevel(s string) error {
	if _, ok := logLevels[s]; !ok {
		return fail(1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR")
	}
	return nil
}
```
条件：配置文件必须是 UTF-8 无 BOM 的单一 JSON 对象（≤1 MiB），字段类型必须与占位符表一致（整数不得加引号、字符串不得为 `null`）；`localhost` 在本机 hosts 解析到回环时使用，直接写 `127.0.0.1` 不触发 DNS 请求。
检测/噪声：启动期文件读取可在主机侧产生 Sysmon 11/FileCreate（若测试脚本写配置）或进程文件访问审计记录；读取失败按 `E_ARG`/`E_PERM` 退出，不会把配置原文打印到 stderr。

### 5. 四层优先级合并与配置组装

本段按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认变量」把 8 个配置项合并进 `Config` 并做类型、范围与交叉约束校验。用 `FlagSet` 的 `Visit` 只收集用户显式传过的命令行参数，避免把命令行默认值误当成最高优先级覆盖环境变量。成功合并后一次性设置日志过滤级别。

`WebSocket服务端.go` 第 5/10 段代码如下：

```go
// WebSocket服务端.go 第 5/10 段：四层优先级合并与配置组装

// mergeRaw 按 CLI > env > JSON > 默认 顺序取出原始字符串表示及来源标签；JSON 层先做类型检查。
// 非空字符串环境变量才视为已设置（D02 envOr 语义）；返回值第二项为来源（cli/env/json/default）。
func mergeRaw(cli map[string]string, cliKey, envKey, jsonKey, def string, numeric bool, jm map[string]json.RawMessage) (string, string, error) {
	if v, ok := cli[cliKey]; ok {
		return v, "cli", nil
	}
	if v := os.Getenv(envKey); v != "" {
		return v, "env", nil
	}
	if jm != nil {
		if raw, ok := jm[jsonKey]; ok {
			var s string
			var err error
			if numeric { s, err = jsonIntField(raw) } else { s, err = jsonStringField(raw) }
			if err != nil { return "", "json", err }
			return s, "json", nil
		}
	}
	return def, "default", nil
}

// pickStr 提取字符串型配置；空值合法性留给各字段自己的 validate* 函数判断。
func pickStr(cli map[string]string, cliKey, envKey, jsonKey, def string, jm map[string]json.RawMessage) (string, error) {
	v, _, err := mergeRaw(cli, cliKey, envKey, jsonKey, def, false, jm)
	return v, err
}

// pickInt 提取整型配置并做范围检查：环境变量解析失败按 D02 归 E_VERIFY(3)，CLI/JSON/默认越界归 E_ARG(1)。
func pickInt(cli map[string]string, cliKey, envKey, jsonKey, def string, minV, maxV int, jm map[string]json.RawMessage) (int, error) {
	raw, src, err := mergeRaw(cli, cliKey, envKey, jsonKey, def, true, jm)
	if err != nil {
		return 0, err
	}
	n, err := parseUint(raw, uint64(minV), uint64(maxV))
	if err != nil {
		if src == "env" {
			return 0, fail(3, "E_VERIFY", cliKey+" env value is not valid decimal in range")
		}
		return 0, fail(1, "E_ARG", cliKey+" must be decimal integer within allowed range")
	}
	return n, nil
}

// resolveConfig 解析命令行、加载 JSON、合并环境变量并返回校验后的 Config。
// 返回 errHelp 表示用户请求帮助（退出码 0）；其余 *CardError 直接决定进程退出码。
func resolveConfig(args []string) (Config, error) {
	fs := flag.NewFlagSet("ws-server", flag.ContinueOnError)
	fs.SetOutput(io.Discard) // 关闭 flag 包默认英文报错输出，统一由本卡错误码与日志表达
	// 数字型 CLI 参数也以 string 注册，保证解析失败时能按来源区分 E_ARG(1) 与 E_VERIFY(3)。
	fs.String("config", "", "")
	fs.String("c2-host", "", "")
	fs.String("c2-port", "", "")
	fs.String("ws-path", "", "")
	fs.String("ws-subprotocol", "", "")
	fs.String("ping-interval-s", "", "")
	fs.String("pong-timeout-s", "", "")
	fs.String("max-frame-bytes", "", "")
	fs.String("log-level", "", "")
	stFlag := fs.Bool("selftest", false, "")
	helpFlag := fs.Bool("help", false, "")
	hFlag := fs.Bool("h", false, "")

	if err := fs.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return Config{}, errHelp
		}
		return Config{}, fail(1, "E_ARG", "unknown command line flag or missing value")
	}
	if *helpFlag || *hFlag {
		return Config{}, errHelp
	}
	if fs.NArg() > 0 {
		return Config{}, fail(1, "E_ARG", "unexpected positional arguments")
	}
	// Visit 只遍历用户真正写进命令行的 flag，未传的 flag 不进入 cli map，不会遮蔽 env 与 JSON。
	cli := map[string]string{}
	fs.Visit(func(f *flag.Flag) { cli[f.Name] = f.Value.String() })

	// 配置文件入口路径解析：--config > CSKF_CONFIG > defaultConfigFile，前两者显式指定。
	configPath, explicit := defaultConfigFile, false
	if v, ok := cli["config"]; ok {
		if v == "" {
			return Config{}, fail(1, "E_ARG", "empty --config value")
		}
		configPath, explicit = v, true
	} else if v := os.Getenv("CSKF_CONFIG"); v != "" {
		configPath, explicit = v, true
	}
	if len(configPath) > 260 {
		return Config{}, fail(1, "E_ARG", "config path exceeds 260 chars")
	}
	jm, err := loadJSONMap(configPath, explicit)
	if err != nil {
		return Config{}, err
	}

	// 未知字段忽略并记一次 WARN；只统计个数，不打印字段名对应的值（防误写敏感字段外泄）。
	known := map[string]bool{
		"c2_host": true, "c2_port": true, "ws_path": true, "ws_subprotocol": true,
		"ping_interval_s": true, "pong_timeout_s": true, "max_frame_bytes": true, "log_level": true,
	}
	unknown := 0
	for k := range jm {
		if !known[k] {
			unknown++
		}
	}
	if unknown > 0 {
		logEvent("WARN", "config.ignored_fields", "", "", 0, fmt.Sprintf("ignored unknown config keys: count=%d", unknown), "", "", -1, -1)
	}

	cfg := Config{ConfigFile: configPath, SelfTest: *stFlag}
	// 8 个字段逐个按四层优先级取值；任一字段类型或数值解析失败立即返回对应 *CardError。
	if cfg.C2Host, err = pickStr(cli, "c2-host", "CSKF_C2_HOST", "c2_host", defaultC2Host, jm); err != nil { return Config{}, err }
	if cfg.C2Port, err = pickInt(cli, "c2-port", "CSKF_C2_PORT", "c2_port", defaultC2Port, 1, 65535, jm); err != nil { return Config{}, err }
	if cfg.WSPath, err = pickStr(cli, "ws-path", "CSKF_WS_PATH", "ws_path", defaultWSPath, jm); err != nil { return Config{}, err }
	if cfg.WSSubprotocol, err = pickStr(cli, "ws-subprotocol", "CSKF_WS_SUBPROTOCOL", "ws_subprotocol", defaultWSSubprotocol, jm); err != nil { return Config{}, err }
	if cfg.PingIntervalS, err = pickInt(cli, "ping-interval-s", "CSKF_PING_INTERVAL_S", "ping_interval_s", defaultPingIntervalS, 1, 300, jm); err != nil { return Config{}, err }
	if cfg.PongTimeoutS, err = pickInt(cli, "pong-timeout-s", "CSKF_PONG_TIMEOUT_S", "pong_timeout_s", defaultPongTimeoutS, 2, 600, jm); err != nil { return Config{}, err }
	if cfg.MaxFrameBytes, err = pickInt(cli, "max-frame-bytes", "CSKF_MAX_FRAME_BYTES", "max_frame_bytes", defaultMaxFrameBytes, 1024, 4194304, jm); err != nil { return Config{}, err }
	if cfg.LogLevel, err = pickStr(cli, "log-level", "CSKF_LOG_LEVEL", "log_level", defaultLogLevel, jm); err != nil { return Config{}, err }

	// 格式与交叉约束：硬读超时窗口至少覆盖一个 Ping 周期；默认 25s >= 2*10s 保证 2 次软判定先执行。
	if err := validateHost(cfg.C2Host); err != nil { return Config{}, err }
	if err := validateWSPath(cfg.WSPath); err != nil { return Config{}, err }
	if err := validateSubprotocol(cfg.WSSubprotocol); err != nil { return Config{}, err }
	if err := validateLogLevel(cfg.LogLevel); err != nil { return Config{}, err }
	if cfg.PongTimeoutS < cfg.PingIntervalS { return Config{}, fail(1, "E_ARG", "pong_timeout_s must be >= ping_interval_s") }
	logState.minLevel = logLevels[cfg.LogLevel]
	return cfg, nil
}
```
条件：命令行参数名必须完全匹配已注册的 12 个名字（含 `--selftest`/`--help`），多余位置参数或拼错的 flag 一律退出 1；若用户同时传 `--ping-interval-s` 与 `CSKF_PONG_TIMEOUT_S` 导致交叉约束不满足，也按 `E_ARG(1)` 拒绝启动。
检测/噪声：`resolveConfig` 不写网络包；若发生 `config.ignored_fields` WARN，说明本地配置混入了其他卡的 JSON 字段（D02 公共字段并存属预期，不必当告警处置）；进程启动命令行参数（`--ws-path`、`--ws-subprotocol` 等）可被 Sysmon 1 `CommandLine` 采集，环境变量注入的值不出现在命令行里。

### 6. 会话对象、Hub 注册表、入队与统一清理

本段定义每连接会话 `Session` 与并发安全的会话表 `Hub`，以及入队 `enqueue` 和幂等清理 `cleanup`。`enqueue` 在 `queueMu` 内编码并做非阻塞通道投递，只有真正入队成功才推进 `outSeq`，保证下行 `seq` 从 1 起连续无跳号且与发送顺序一致；`cleanup` 通过 `closeOnce` 只跑一次「取消 ctx → 置 closed → 排空队列统计 → 按需 WriteControl Close → 关 TCP → 从 Hub 移除 → 记 `session.closed`」流程。

`WebSocket服务端.go` 第 6/10 段代码如下：

```go
// WebSocket服务端.go 第 6/10 段：会话对象、Hub 注册表、入队与统一清理

// newID16 用 crypto/rand 生成 8 字节随机数的 16 位小写 hex，满足 D02 session_id/task_id 格式。
func newID16() (string, error) {
	var b [8]byte
	if _, err := rand.Read(b[:]); err != nil {
		return "", fail(2, "E_INTERNAL", "crypto/rand failed")
	}
	return hex.EncodeToString(b[:]), nil
}

// Session 表示一条已升级的 WebSocket 连接；outSeq/closed 只在 queueMu 保护下读写，
// pongSeq 由读 goroutine 的 SetPongHandler 递增、写泵原子读取；closeOnce 保证清理只执行一次。
type Session struct {
	id        string
	conn      *websocket.Conn
	remote    string // r.RemoteAddr（IP:端口），直接用于日志 remote_addr
	cfg       Config
	hub       *Hub
	ctx       context.Context
	cancel    context.CancelFunc
	sendQ     chan []byte // 存放已编码好的完整 7B 头二进制帧；只排空、不 close 通道
	queueMu   sync.Mutex
	closed    bool
	outSeq    uint32
	pongSeq   atomic.Uint32
	closeOnce sync.Once
}

// Hub 是按会话随机 ID 索引的并发安全连接表，供操作端入队查找与优雅关停遍历。
type Hub struct {
	mu       sync.Mutex
	sessions map[string]*Session
}

// newHub 初始化空连接表。
func newHub() *Hub {
	return &Hub{sessions: make(map[string]*Session)}
}

// add 在未满 maxSessions 时登记新会话；返回 false 表示靶场并发会话数已达上限。
func (h *Hub) add(s *Session) bool {
	h.mu.Lock()
	defer h.mu.Unlock()
	if len(h.sessions) >= maxSessions {
		return false
	}
	h.sessions[s.id] = s
	return true
}

// remove 从表中删除指定会话 ID（重复删除是空操作，供 cleanup 幂等调用）。
func (h *Hub) remove(id string) {
	h.mu.Lock()
	delete(h.sessions, id)
	h.mu.Unlock()
}

// get 查找活跃会话指针；找到后不额外加会话锁，生命周期由 s.ctx/closeOnce 保护。
func (h *Hub) get(id string) *Session {
	h.mu.Lock()
	defer h.mu.Unlock()
	return h.sessions[id]
}

// all 返回当前会话快照切片，供 SIGINT/SIGTERM 关停时逐个触发 cleanup 而不持有 Hub 锁清理。
func (h *Hub) all() []*Session {
	h.mu.Lock()
	defer h.mu.Unlock()
	out := make([]*Session, 0, len(h.sessions))
	for _, s := range h.sessions {
		out = append(out, s)
	}
	return out
}

// enqueue 编码一帧并尝试投入该会话发送队列；成功返回分配的 seq（从 1 开始连续递增），失败返回 *CardError。
// 持锁期间只做非阻塞 select，绝不因队列满而阻塞 HTTP 处理线程或读循环；通道满返回 E_RATE_LIMIT(2)（HTTP 429）。
func (s *Session) enqueue(typ byte, payload []byte) (uint32, error) {
	s.queueMu.Lock()
	defer s.queueMu.Unlock()
	if s.closed || s.ctx.Err() != nil {
		return 0, fail(1, "E_NOT_FOUND", "session is closed")
	}
	// 先算出候选 seq，只有入队成功才写回 outSeq，避免队列满拒绝后在线缆上留下 seq 空洞。
	seq := s.outSeq + 1
	frame, err := encodeFrame(seq, typ, payload, s.cfg.effectiveMaxPayload())
	if err != nil {
		return 0, err
	}
	select {
	case s.sendQ <- frame:
		s.outSeq = seq
		return seq, nil
	default:
		return 0, fail(2, "E_RATE_LIMIT", "send queue full")
	}
}

// cleanup 幂等终止会话并清理队列：sendClose 为 true 时用并发安全的 WriteControl 发送 CloseMessage，
// 为 false 时只关底层连接（用于对端已发 Close 且默认 handler 已回 Close、或 gorilla 已发 1009 的场景）。
// shortCode 决定 session.closed 日志的 rc 分类；errText 只在 rc != 0 时写短码。
func (s *Session) cleanup(closeCode int, reason, shortCode string, sendClose bool) {
	s.closeOnce.Do(func() {
		// 先取消 ctx，让写泵在下一次 select 立即感知并停止写出新数据帧。
		s.cancel()
		// 持锁置 closed 并排空 sendQ；非阻塞循环直到队列为空，统计丢弃帧数与载荷总字节。
		s.queueMu.Lock()
		s.closed = true
		dropped, droppedBytes := 0, 0
		// 用带标签的循环实现「select default 立即退出排空循环」。
	drainLoop:
		for {
			select {
			case f := <-s.sendQ:
				dropped++
				if len(f) > frameHeaderLen {
					droppedBytes += len(f) - frameHeaderLen
				}
			default:
				break drainLoop
			}
		}
		s.queueMu.Unlock()

		// WriteControl 是 gorilla 明确允许与其它读写并发调用的方法；Close 帧 reason 已限长且为合法 UTF-8。
		if sendClose {
			deadline := time.Now().Add(2 * time.Second)
			_ = s.conn.WriteControl(websocket.CloseMessage, websocket.FormatCloseMessage(closeCode, closeReason(reason)), deadline)
		}
		// 关闭底层 TCP 连接，解除可能仍阻塞在 ReadMessage/WriteMessage 里的 goroutine。
		_ = s.conn.Close()
		s.hub.remove(s.id)

		rc := rcOfShort(shortCode)
		errText := ""
		if rc != 0 {
			errText = shortCode
		}
		msg := fmt.Sprintf("session closed: code=%d reason=%s dropped_frames=%d", closeCode, clipUTF8(reason, 64), dropped)
		logEvent("INFO", "session.closed", s.id, "", rc, msg, errText, s.remote, droppedBytes, -1)
	})
}
```
条件：`Session` 必须先填入非空 `hub`、`conn`、`ctx`、`cancel`、`sendQ` 后再投入 `Hub` 和 goroutine；`enqueue` 返回的 `*CardError` 由调用方根据 `Short` 决定 HTTP 状态码或是否忽略。
检测/噪声：每次清理只产生一条 `session.closed`（幂等），若排空了未发出的下行队列，日志 `dropped_frames` 与 `bytes` 非零——在「Pong 超时」或「帧非法断连」时看到非零 `dropped_frames`，说明断连瞬间队列里还有未送达任务/下行帧，这是连接状态丢弃的关联证据。

### 7. 读循环、Pong 续期、seq 检查与帧分发

本段实现连接读循环 `runReader`：初始 `SetReadDeadline(now+<PONG_TIMEOUT_S>)` 并注册 `SetPongHandler`（递增 `pongSeq`、续期读截止、返回续期错误），自定义 `SetPingHandler` 用 `WriteControl` 回 Pong。循环只接受 `websocket.BinaryMessage`，随后依次过 `decodeFrame`、严格递增 `seq` 检查与 type 分发，对 `result` 自动入队一个 `ack` 帧供下行观察；所有退出分支都调用幂等 `cleanup`。

`WebSocket服务端.go` 第 7/10 段代码如下：

```go
// WebSocket服务端.go 第 7/10 段：读循环、Pong 续期、seq 检查与帧分发

// runReader 在当前 goroutine 中阻塞读取 WS 消息直到连接关闭或协议违规；退出前必定完成 cleanup。
// 只有本 goroutine 读写局部 lastSeq/haveLast，无需原子操作；返回值由 cleanup 的 closeOnce 去重。
func (s *Session) runReader() {
	conn := s.conn
	// 初始读截止时间为 now + PONG_TIMEOUT_S；每次收到协议 Pong 帧由下方回调续期。
	if err := conn.SetReadDeadline(time.Now().Add(s.cfg.pongTimeout())); err != nil {
		logEvent("WARN", "ws.deadline_fail", s.id, "", 2, "initial SetReadDeadline failed", "E_NET: SetReadDeadline", s.remote, -1, -1)
		s.cleanup(closeNormal, "deadline error", "E_NET", false)
		return
	}

	// SetPongHandler 在读 goroutine 内触发：递增 pongSeq 供写泵软计数清零，并续期读截止时间。
	// 返回非 nil 错误会让 gorilla ReadMessage 立即中止，因此 SetReadDeadline 失败直接 return err。
	conn.SetPongHandler(func(appData string) error {
		s.pongSeq.Add(1)
		if err := conn.SetReadDeadline(time.Now().Add(s.cfg.pongTimeout())); err != nil {
			return err
		}
		logEvent("DEBUG", "pong.recv", s.id, "", 0, "Pong received; read deadline extended", "", s.remote, -1, -1)
		return nil
	})
	// 收到客户端主动 Ping 时显式回 Pong（WriteControl 允许与写泵并发；回显相同 appData 符合 RFC 6455 §5.5.3）。
	conn.SetPingHandler(func(appData string) error {
		return conn.WriteControl(websocket.PongMessage, []byte(appData), time.Now().Add(s.cfg.writeTimeout()))
	})

	var lastSeq uint32
	haveLast := false
	for {
		mt, msg, err := conn.ReadMessage()
		if err != nil {
			// 分支 1：对端发来 Close 帧。gorilla 默认 CloseHandler 已自动回 Close，故 sendClose=false 不重复发。
			var ce *websocket.CloseError
			if errors.As(err, &ce) {
				logEvent("INFO", "close.recv", s.id, "", 0, fmt.Sprintf("peer Close frame received: code=%d", ce.Code), "", s.remote, -1, -1)
				replyCode := ce.Code
				// 1005/1006/1015 等保留状态码禁止写入线上 Close 帧；仅用于本地日志，线上回退码设为 1000。
				if replyCode == 1005 || replyCode == 1006 || replyCode == 1015 || replyCode == 0 {
					replyCode = closeNormal
				}
				s.cleanup(replyCode, closeReason(ce.Text), "E_OK", false)
				return
			}
			// 分支 2：硬读超时（PONG_TIMEOUT_S 内连 Pong 都没收到，或配置窗口小于 2 个 Ping 周期先触发）。
			// gorilla 读超时后读状态已损坏，必须关闭连接并清队列，绝不继续下一轮 ReadMessage。
			if isTimeoutErr(err) {
				logEvent("WARN", "read.timeout", s.id, "", 2, "read deadline exceeded (PONG_TIMEOUT_S)", "E_TIMEOUT: read deadline", s.remote, -1, -1)
				s.cleanup(closeNormal, "pong timeout", "E_TIMEOUT", true)
				return
			}
			// 分支 3：整条 WS 消息超过 SetReadLimit；gorilla 此时已自行发出 Close 1009，本卡只记日志关连接。
			if strings.Contains(err.Error(), "read limit exceeded") {
				logEvent("WARN", "frame.oversize", s.id, "", 3, "WS message exceeded read limit", "E_FRAME: read limit exceeded", s.remote, 0, -1)
				s.cleanup(closeTooBig, "message too big", "E_FRAME", false)
				return
			}
			// 分支 4：其他 TCP 断开/重置或掩码违规（未掩码客户端帧 gorilla 已发 1002）。统一按 E_NET 清理。
			s.closeWithReadError("ws.read_fail", "E_NET: connection read closed or protocol error")
			return
		}

		// 仅接受 BinaryMessage（opcode 0x2）；文本帧 TextMessage(0x1) 直接回 1003 并记 E_TYPE。
		if mt != websocket.BinaryMessage {
			logEvent("WARN", "frame.type_rejected", s.id, "", 3,
				fmt.Sprintf("non-binary WS message rejected (opcode=%d); Close 1003", mt),
				"E_TYPE: only BinaryMessage accepted", s.remote, -1, -1)
			s.cleanup(closeUnsupported, "binary frames only", "E_TYPE", true)
			return
		}

		// 7 字节头与长度/type 校验；失败时 cerr.Code 为 3，关闭码来自 decodeFrame 的 1002/1003/1009。
		df, closeCode, cerr := decodeFrame(msg, s.cfg.effectiveMaxPayload())
		if cerr != nil {
			logEvent("WARN", "frame.invalid", s.id, "", cerr.Code, "frame rejected: "+cerr.Msg, cerr.Short, s.remote, len(msg)-minInt(len(msg), frameHeaderLen), -1)
			s.cleanup(closeCode, cerr.Msg, cerr.Short, true)
			return
		}

		// seq 必须严格递增：拒绝重放、乱序或与上一帧相同的 seq（不处理 uint32 回绕）。
		if haveLast && df.Seq <= lastSeq {
			logEvent("WARN", "frame.invalid", s.id, "", 3, "frame seq not strictly increasing", "E_FRAME: non-increasing seq", s.remote, len(df.Payload), -1)
			s.cleanup(closeProtocolErr, "bad seq", "E_FRAME", true)
			return
		}
		lastSeq, haveLast = df.Seq, true

		// 业务分发：只记录事件与载荷长度，绝不执行命令、写结果文件或打印 payload 内容。
		switch df.Type {
		case typeResult:
			_, aerr := s.enqueue(typeAck, []byte("ack"))
			if aerr != nil {
				// 自动 ack 只是靶场观测辅助；队列满时不因此断开正常业务连接，只记 WARN 丢弃本次 ack。
				logEvent("WARN", "queue.full", s.id, "", 2, "auto ack dropped: send queue full or closed", "E_RATE_LIMIT: enqueue failed", s.remote, -1, -1)
			}
			logEvent("INFO", "frame.recv_result", s.id, "", 0, fmt.Sprintf("result frame accepted: seq=%d type=2", df.Seq), "", s.remote, len(df.Payload), -1)
		case typeAck:
			logEvent("INFO", "frame.recv_ack", s.id, "", 0, fmt.Sprintf("ack frame accepted: seq=%d", df.Seq), "", s.remote, len(df.Payload), -1)
		case typeBeacon:
			logEvent("INFO", "frame.recv_beacon", s.id, "", 0, fmt.Sprintf("beacon frame accepted: seq=%d", df.Seq), "", s.remote, len(df.Payload), -1)
		}
	}
}

// closeWithReadError 记录非预期读失败并执行非主动 Close 帧清理（底层连接已不可用）。
func (s *Session) closeWithReadError(event, errText string) {
	logEvent("WARN", event, s.id, "", 2, "connection read terminated", errText, s.remote, -1, -1)
	s.cleanup(closeNormal, "read closed", "E_NET", false)
}

// minInt 返回两整数较小值，用于异常日志中计算非负 body 字节数。
func minInt(a, b int) int {
	if a < b {
		return a
	}
	return b
}
```
条件：`runReader` 须在 `hub.add(s)` 成功与 `go s.runWriter()` 启动后调用（由第 9 段 `wsHandler` 保证）；对端 Close 帧 reason 通过 `closeReason` 清洗后才传给日志，日志不输出未截断的多行文本。
检测/噪声：读循环产生的可观测事件包括 `frame.type_rejected`（1003/`E_TYPE`）、`frame.invalid`（1002/1003/1009，对应 `E_FRAME`/`E_TYPE`）、`frame.oversize`（1009/`E_FRAME`）、`read.timeout`（Close 1000 reason `pong timeout`）与 `close.recv`；`SetPongHandler` 成功时记 `DEBUG pong.recv`。业务 `result` 帧处理后服务端自动入队一条下行 `typeAck(0x03)` 帧，抓包时可在下行二进制消息的偏移 4（第 5 字节）看到 `type=0x03`。

### 8. 写泵、WriteMessage 发送与周期 Ping / 漏 Pong 判定

本段是每连接**唯一的 `WriteMessage` 调用者**（写泵 `runWriter`），同时从 `sendQ` 取业务二进制帧用 `WriteMessage(BinaryMessage, ...)` 发出，并按 `time.NewTicker(PING_INTERVAL_S)` 周期发 `PingMessage`。每次写出前先 `SetWriteDeadline`；每个 Ping 周期检查一次 `pongSeq` 是否有增长，连续第 2 个周期未见 Pong 即记 `pong.timeout` 并调用 `cleanup` 发 `CloseMessage`、清队列。

`WebSocket服务端.go` 第 8/10 段代码如下：

```go
// WebSocket服务端.go 第 8/10 段：写泵、WriteMessage 发送与周期 Ping / 漏 Pong 判定

// failWrite 统一处理 SetWriteDeadline/WriteMessage 失败：超时归 E_TIMEOUT(2)，其余写失败归 E_NET(2)。
// 底层连接可能半开，cleanup 传 sendClose=false 只关 TCP、清队列并通知读循环退出。
func (s *Session) failWrite(event string, err error) {
	short := "E_NET"
	if isTimeoutErr(err) {
		short = "E_TIMEOUT"
	}
	logEvent("WARN", event, s.id, "", 2, "websocket write failed: "+short, short+": write error", s.remote, -1, -1)
	s.cleanup(closeNormal, "write error", short, false)
}

// runWriter 是本会话唯一调用 conn.WriteMessage 的 goroutine（gorilla 禁止并发写数据帧）。
// 退出条件：ctx 被取消、写队列/心跳写失败，或连续 missed >= 2 个 Ping 周期没有收到 Pong。
func (s *Session) runWriter() {
	ticker := time.NewTicker(s.cfg.pingInterval())
	defer ticker.Stop()
	lastPong := s.pongSeq.Load()
	missed := 0

	for {
		// 优先检查取消标志，防止 cleanup 已开始排空队列后 select 仍随机选中 sendQ 继续发包。
		if s.ctx.Err() != nil {
			return
		}
		select {
		case <-s.ctx.Done():
			return

		case frame := <-s.sendQ:
			start := time.Now()
			// 每次写前设置写截止时间（窗口 min(5s, PONG_TIMEOUT_S)），避免慢客户端无限阻塞写泵。
			if err := s.conn.SetWriteDeadline(time.Now().Add(s.cfg.writeTimeout())); err != nil {
				s.failWrite("ws.write_fail", err)
				return
			}
			// frame 由 enqueue 经 encodeFrame 产生，长度恒 >= 7 字节，偏移 0-3 是 seq、4 是 type。
			if err := s.conn.WriteMessage(websocket.BinaryMessage, frame); err != nil {
				s.failWrite("ws.write_fail", err)
				return
			}
			seq := binary.BigEndian.Uint32(frame[0:4])
			logEvent("INFO", "frame.sent", s.id, "", 0,
				fmt.Sprintf("binary frame written: seq=%d type=%d", seq, frame[4]),
				"", s.remote, len(frame)-frameHeaderLen, int(time.Since(start).Milliseconds()))

		case <-ticker.C:
			// 比较上次周期以来的 Pong 计数快照：无新增说明上一周期 Pong 未到，missed 加一。
			cur := s.pongSeq.Load()
			if cur == lastPong {
				missed++
			} else {
				missed = 0
			}
			lastPong = cur

			// 第 2 次漏 Pong：发 CloseMessage（1000 + reason "pong timeout"）、清队列并关闭连接。
			if missed >= 2 {
				logEvent("WARN", "pong.timeout", s.id, "", 2,
					"missed 2 consecutive ping intervals without Pong; Close and drain queue",
					"E_TIMEOUT: missed 2 pongs", s.remote, -1, -1)
				s.cleanup(closeNormal, "pong timeout", "E_TIMEOUT", true)
				return
			}

			// 发送周期 PingMessage；载荷为 Unix 毫秒十进制串（13 字节 <= 125B 控制帧上限），Pong 会原样回显。
			pingData := []byte(strconv.FormatInt(time.Now().UnixMilli(), 10))
			if err := s.conn.SetWriteDeadline(time.Now().Add(s.cfg.writeTimeout())); err != nil {
				s.failWrite("ping.send_fail", err)
				return
			}
			if err := s.conn.WriteMessage(websocket.PingMessage, pingData); err != nil {
				s.failWrite("ping.send_fail", err)
				return
			}
			if missed == 1 {
				logEvent("WARN", "pong.missed", s.id, "", 2, "no Pong since previous Ping interval (1/2)", "E_TIMEOUT: missed pong 1/2", s.remote, -1, -1)
			} else {
				logEvent("INFO", "ping.sent", s.id, "", 0, "PingMessage written", "", s.remote, len(pingData), -1)
			}
		}
	}
}
```
条件：必须在 `wsHandler` 里以 `go s.runWriter()` 恰好启动一次，不可对同一 `*websocket.Conn` 启动两个写泵；`sendQ` 中的元素只能是 `enqueue` 产出的 `7+len` 字节完整帧。
检测/噪声：写泵周期性产生 `ping.sent`（`INFO`）和 `frame.sent`（`INFO`），是网络侧「固定周期协议 Ping、二进制任务下行」的最直接服务端对应日志；第 1 次漏 Pong 出现 `pong.missed` WARN，第 2 次出现 `pong.timeout` WARN 并紧跟 `session.closed`（`dropped_frames` 可能 >0）。对端若只回业务数据不回协议 Pong（不符合 RFC 6455），也会按 `missed` 计数断连，因为写泵只看 Pong 计数器不看业务帧。

### 9. HTTP 错误信封、Upgrade 处理器与操作端入队

本段包含 HTTP 层辅助：按 D03/D04 输出完整 `error` 信封的 `writeHTTPErr`、`wsHandler`（落实 `websocket.Upgrader`、`Upgrade`、子协议强校验、`SetReadLimit` 与会话装配）以及靶场操作端 `enqueueHandler`（`POST /<WS_PATH>/operator/enqueue?sid=<16hex>` 把测试文本作为 `typeTask` 二进制帧投入该会话发送队列）。操作端接口只是观测注入口，不是 D04 正式管理 API，也没有鉴权，因此只能开在回环/私网靶场。

`WebSocket服务端.go` 第 9/10 段代码如下：

```go
// WebSocket服务端.go 第 9/10 段：HTTP 错误信封、Upgrade 处理器与操作端入队

// serverState 保存全局只读 Config 与并发会话表 Hub。
type serverState struct {
	cfg Config
	hub *Hub
}

// httpStatusByShort 落实 D02 第 5.2 节「每个短码只对应一个 HTTP 状态码」（操作端错误响应只用非 E_NET 短码）。
var httpStatusByShort = map[string]int{
	"E_ARG": 400, "E_VERIFY": 400, "E_TYPE": 400, "E_JSON": 400,
	"E_FRAME": 413, "E_NOT_FOUND": 404, "E_RATE_LIMIT": 429,
	"E_PERM": 401, "E_AUTH": 401, "E_FRAG": 409, "E_TIMEOUT": 409,
}

// writeHTTPErr 返回 D03 规定的完整 error 信封（v/type/sid/tid/seq/total/enc/ts/rc/err/data），并记一条本地日志。
func writeHTTPErr(w http.ResponseWriter, sid, short, detail string) {
	st, ok := httpStatusByShort[short]
	if !ok { st = 503 }
	if !reHex16.MatchString(sid) { sid = "" }
	w.Header().Set("Content-Type", "application/json;charset=utf-8")
	w.WriteHeader(st)
	_ = json.NewEncoder(w).Encode(map[string]any{
		"v": 1, "type": "error", "sid": sid, "tid": "", "seq": 0, "total": 1,
		"enc": "utf8", "ts": time.Now().UnixMilli(), "rc": rcOfShort(short), "err": short, "data": clipUTF8(detail, 256),
	})
	logEvent("WARN", "http.error", sid, "", rcOfShort(short), "operator/handshake HTTP error: "+detail, short, "", -1, -1)
}

// wsHandler 处理 "/<WS_PATH>" 的 HTTP Upgrade；升级成功后阻塞运行读循环直到会话结束。
func (st *serverState) wsHandler(w http.ResponseWriter, r *http.Request) {
	t0 := time.Now()
	// 按需求行配置 Upgrader：Subprotocols 只放本卡子协议，CheckOrigin 固定返回 true（仅限靶场）。
	upgrader := websocket.Upgrader{
		Subprotocols:      []string{st.cfg.WSSubprotocol},
		CheckOrigin:       func(*http.Request) bool { return true },
		EnableCompression: false, // 关闭 permessage-deflate，保证线上帧字节与 payload 一一对应
		HandshakeTimeout:  10 * time.Second,
	}
	// conn, err := upgrader.Upgrade(w, r, nil)：gorilla 自动完成 101、Accept 计算与子协议回显头写入。
	// 第三个参数传 nil 表示不额外注入自定义响应头，Sec-WebSocket-Protocol 由 Upgrader 协商生成。
	conn, err := upgrader.Upgrade(w, r, nil)
	if err != nil {
		// gorilla 已根据失败原因写好 HTTP 405/400/426/403 响应体，此处只记服务端日志不再写 HTTP 响应。
		logEvent("WARN", "handshake.fail", "", "", 1, "websocket Upgrade rejected by gorilla", "E_ARG: upgrade rejected", r.RemoteAddr, -1, -1)
		return
	}
	// 传输层先设读限额（7B 头 + 有效 payload 上限），超长消息由 gorilla 在分配前截断并发 Close 1009。
	conn.SetReadLimit(int64(st.cfg.effectiveMaxPayload() + frameHeaderLen))

	// 子协议强校验：gorilla 在客户端未带子协议时也会回 101（无 Sec-WebSocket-Protocol 响应头），这里检查 conn.Subprotocol()。
	if neg := conn.Subprotocol(); neg != st.cfg.WSSubprotocol {
		logEvent("WARN", "subprotocol.mismatch", "", "", 3,
			"negotiated subprotocol mismatch or empty; sending Close 1008",
			"E_TYPE: subprotocol required", r.RemoteAddr, -1, -1)
		_ = conn.WriteControl(websocket.CloseMessage, websocket.FormatCloseMessage(closePolicyViol, "subprotocol required"), time.Now().Add(2*time.Second))
		_ = conn.Close()
		return
	}

	sid, err := newID16()
	if err != nil {
		_ = conn.WriteControl(websocket.CloseMessage, websocket.FormatCloseMessage(closeInternal, "id error"), time.Now().Add(2*time.Second))
		_ = conn.Close()
		logEvent("ERROR", "handshake.fail", "", "", 2, "failed to allocate session id", "E_INTERNAL: crypto/rand", r.RemoteAddr, -1, -1)
		return
	}
	ctx, cancel := context.WithCancel(context.Background())
	s := &Session{id: sid, conn: conn, remote: r.RemoteAddr, cfg: st.cfg, hub: st.hub,
		ctx: ctx, cancel: cancel, sendQ: make(chan []byte, sendQueueCap)}
	if !st.hub.add(s) {
		cancel()
		_ = conn.WriteControl(websocket.CloseMessage, websocket.FormatCloseMessage(closePolicyViol, "session limit"), time.Now().Add(2*time.Second))
		_ = conn.Close()
		logEvent("WARN", "session.limit", sid, "", 2, "max sessions reached", "E_RATE_LIMIT: max sessions", s.remote, -1, -1)
		return
	}
	logEvent("INFO", "handshake.ok", s.id, "", 0,
		"upgrade 101 and subprotocol negotiated: subprotocol="+st.cfg.WSSubprotocol+" version="+r.Header.Get("Sec-WebSocket-Version"),
		"", s.remote, -1, int(time.Since(t0).Milliseconds()))

	// defer 兜底 recover 和幂等 cleanup：即使子流程出现未预期 panic 也只终止该会话（1011），不拖垮整个服务端进程。
	defer func() {
		if rec := recover(); rec != nil {
			logEvent("ERROR", "session.panic", s.id, "", 2, "session handler panic recovered", "E_INTERNAL: recovered panic", s.remote, -1, -1)
			s.cleanup(closeInternal, "internal error", "E_INTERNAL", true)
			return
		}
		s.cleanup(closeNormal, "handler exit", "E_OK", false)
	}()
	go s.runWriter() // 唯一写泵 goroutine
	s.runReader()    // 当前 handler goroutine 专职读
}

// enqueueHandler 处理 POST /<WS_PATH>/operator/enqueue?sid=<id>，JSON 体为 {"type":1,"text":"..."}。
// 把 text 的 UTF-8 字节作为 typeTask(0x01) 帧入队，供靶场客户端接收；服务端本身不生成或执行真实命令。
func (st *serverState) enqueueHandler(w http.ResponseWriter, r *http.Request) {
	sid := r.URL.Query().Get("sid")
	if r.Method != http.MethodPost { writeHTTPErr(w, sid, "E_ARG", "method must be POST"); return }
	if !reHex16.MatchString(sid) { writeHTTPErr(w, "", "E_ARG", "sid query must be 16 lowercase hex chars"); return }
	s := st.hub.get(sid)
	if s == nil { writeHTTPErr(w, sid, "E_NOT_FOUND", "session not found or already closed"); return }

	// MaxBytesReader 限制请求体上限，避免操作端大请求占满内存；非法/空 JSON 归 E_JSON(400, rc=3)。
	body, err := io.ReadAll(http.MaxBytesReader(w, r.Body, maxConfigBytes))
	if err != nil { writeHTTPErr(w, sid, "E_ARG", "failed to read request body"); return }
	var req struct {
		Type int    `json:"type"`
		Text string `json:"text"`
	}
	dec := json.NewDecoder(bytes.NewReader(body))
	var extra any
	if err := dec.Decode(&req); err != nil { writeHTTPErr(w, sid, "E_JSON", "body must be a JSON object"); return }
	if err := dec.Decode(&extra); err != io.EOF { writeHTTPErr(w, sid, "E_JSON", "trailing data after JSON body"); return }

	if req.Type == 0 { req.Type = int(typeTask) } // 省略 type 时默认下发 task(1)
	if req.Type != int(typeTask) { writeHTTPErr(w, sid, "E_TYPE", "only type 1 (task) may be enqueued by operator"); return }
	payload := []byte(req.Text)
	if len(payload) == 0 { writeHTTPErr(w, sid, "E_ARG", "text field must not be empty"); return }
	if len(payload) > s.cfg.effectiveMaxPayload() { writeHTTPErr(w, sid, "E_FRAME", "payload exceeds effective max_frame_bytes"); return }

	seq, err := s.enqueue(typeTask, payload)
	if err != nil {
		var ce *CardError
		if !errors.As(err, &ce) { ce = fail(2, "E_INTERNAL", "enqueue failed") }
		writeHTTPErr(w, sid, ce.Short, ce.Msg)
		return
	}
	tid, _ := newID16() // tid 生成失败时返回空串，logEvent 允许 "" 表示无任务 ID
	w.Header().Set("Content-Type", "application/json;charset=utf-8")
	logEvent("INFO", "enqueue.ok", s.id, tid, 0, "operator enqueued frame: type=1", "", r.RemoteAddr, len(payload), -1)
	_ = json.NewEncoder(w).Encode(map[string]any{"rc": 0, "err": "E_OK", "data": "enqueued", "sid": s.id, "task_id": tid, "seq": seq})
}
```
条件：`wsHandler` 只在路由 `/<WS_PATH>` 精确匹配时被 ServeMux 调用；`enqueueHandler` 须通过 `POST /<WS_PATH>/operator/enqueue?sid=<握手后日志给出的 session_id>` 调用，且 `Content-Type` 建议 `application/json`，JSON 里 `type` 只能省略或写整数 `1`。
检测/噪声：`enqueueHandler` 是普通 HTTP POST（**不是** WebSocket Upgrade），在同一监听端口上会产生一条带 `status_code=200`/`400`/`404`/`413`/`429` 的短连接 HTTP 事务，进入代理与 Zeek `http.log`；而 `wsHandler` 产生 `101` 长连接。分析网络流量时要把「操作端入队的 POST」和「C2 客户端的 WS 101 长连接」分开关联，不要把操作端 HTTP 请求误判成客户端重连。

### 10. 自检、路由注册、监听启动、优雅退出与 `main`

本段把整卡组装成进程入口：`selfTest` 做纯内存配置与帧编解码正反向断言；`runServer` 先 `net.Listen` 再注册 `http.HandleFunc("/"+cfg.WSPath, ...)` 路由，用 `signal.NotifyContext` 捕获 Ctrl+C/SIGINT/SIGTERM，关停时逐个对会话发 Close 1000、清队列并 `srv.Shutdown`；`main` 统一把 `*CardError` 转成 D02 退出码与 `fatal` JSONL 日志。

`WebSocket服务端.go` 第 10/10 段代码如下：

```go
// WebSocket服务端.go 第 10/10 段：自检、路由注册、监听启动、优雅退出与 main

// usageText 是 --help/-h 的标准输出文本，只列本卡实际注册的参数。
const usageText = `Usage: WebSocket服务端 [options]
  --config <path>            JSON config path (default ./cskf.json or CSKF_CONFIG)
  --c2-host <ip>             listen host, loopback/private only (default 127.0.0.1)
  --c2-port <1..65535>       listen port (default 8443)
  --ws-path <segment>        path without leading slash, e.g. ws -> /ws (default ws)
  --ws-subprotocol <token>   subprotocol token (default cskf-ws)
  --ping-interval-s <1..300> PingMessage interval seconds (default 10)
  --pong-timeout-s <2..600>  read deadline / Pong renewal seconds (default 25, >= ping)
  --max-frame-bytes <n>      max frame payload config 1024..4194304 (effective min with 65535)
  --log-level <LEVEL>        DEBUG|INFO|WARN|ERROR (default INFO)
  --selftest                 merge config and run in-memory frame codec self-test, then exit 0
  --help, -h                 show this help and exit 0
Env overrides: CSKF_CONFIG and CSKF_<JSON_KEY_UPPER> for each JSON field.`

// selfTest 做不触碰网络/磁盘文件的内存自检：正常编码解码往返、短头拒绝、超长 payload 拒绝。
// 任一断言不成立返回 E_VERIFY(3) 的 *CardError；全部通过记 selftest.ok 并返回 nil。
func selfTest(cfg Config) error {
	payload := []byte("cskf-selftest")
	frame, err := encodeFrame(7, typeBeacon, payload, cfg.effectiveMaxPayload())
	if err != nil { return fail(3, "E_VERIFY", "selftest encode failed") }
	df, _, cerr := decodeFrame(frame, cfg.effectiveMaxPayload())
	if cerr != nil || df.Seq != 7 || df.Type != typeBeacon || string(df.Payload) != string(payload) {
		return fail(3, "E_VERIFY", "selftest roundtrip mismatch")
	}
	// 负向断言 1：不足 7 字节必须返回 1002 与 E_FRAME。
	if _, code, ce := decodeFrame([]byte{1, 2, 3}, cfg.effectiveMaxPayload()); ce == nil || code != closeProtocolErr {
		return fail(3, "E_VERIFY", "selftest short-header check failed")
	}
	// 负向断言 2：payload 超上限时编码器必须返回非 nil 错误而不是截断长度字段。
	if _, err := encodeFrame(1, typeResult, make([]byte, cfg.effectiveMaxPayload()+1), cfg.effectiveMaxPayload()); err == nil {
		return fail(3, "E_VERIFY", "selftest oversize encode check failed")
	}
	logEvent("INFO", "selftest.ok", "", "", 0, "config and 7B frame codec selftest passed", "", "", -1, -1)
	return nil
}

// runServer 绑定监听端口、注册路由、启动 HTTP 服务并等待退出信号或 Serve 致命错误。
// 正常优雅关停返回 nil（main 退出 0）；监听/运行错误返回 *CardError。
func runServer(cfg Config) error {
	// 在注册路由与启动 goroutine 之前先绑定端口，绑定失败直接返回，不留下半启动状态。
	ln, err := net.Listen("tcp", cfg.addr())
	if err != nil {
		if errors.Is(err, syscall.EACCES) || errors.Is(err, syscall.EPERM) {
			return fail(4, "E_PERM", "listen permission denied on "+cfg.addr())
		}
		return fail(2, "E_NET", "listen failed on "+cfg.addr())
	}
	ctx, stopSignal := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stopSignal()

	st := &serverState{cfg: cfg, hub: newHub()}
	// http.HandleFunc("/<WS_PATH>", handler)：精确匹配 "/"+WSPath，不含尾斜杠，因此不吞 operator 子路径。
	http.HandleFunc("/"+cfg.WSPath, st.wsHandler)
	// 操作端入队路由与 WS 路由同端口，便于单机回环观测；明文 HTTP 仅限隔离靶场。
	http.HandleFunc("/"+cfg.WSPath+"/operator/enqueue", st.enqueueHandler)

	// ReadHeaderTimeout 只约束握手前读请求头阶段；不设 http.Server 全局 ReadTimeout/WriteTimeout，
	// 防止 HTTP 层整连接超时干扰已升级的 WebSocket 长连接（升级后由 WS SetRead/WriteDeadline 管理）。
	srv := &http.Server{Addr: cfg.addr(), Handler: http.DefaultServeMux, ReadHeaderTimeout: 10 * time.Second}
	errCh := make(chan error, 1)
	go func() { errCh <- srv.Serve(ln) }()

	logEvent("INFO", "server.start", "", "", 0,
		fmt.Sprintf("listening: addr=%s route=%s subprotocol=%s ping_s=%d pong_s=%d max_frame_bytes=%d effective_max_payload=%d",
			cfg.addr(), cfg.route(), cfg.WSSubprotocol, cfg.PingIntervalS, cfg.PongTimeoutS, cfg.MaxFrameBytes, cfg.effectiveMaxPayload()),
		"", cfg.addr(), -1, -1)

	select {
	case serveErr := <-errCh:
		// Serve 返回非 ErrServerClosed 说明监听器或 HTTP 栈异常终止；网络类失败退出码为 2。
		if serveErr == nil || errors.Is(serveErr, http.ErrServerClosed) { return nil }
		logEvent("ERROR", "server.fail", "", "", 2, "http Serve exited unexpectedly", "E_NET: http serve failed", cfg.addr(), -1, -1)
		return fail(2, "E_NET", "http server failed")

	case <-ctx.Done():
		// 收到 SIGINT/SIGTERM：先逐个对已连接会话发 Close(1000) 并排空队列，再优雅停止 HTTP 监听。
		logEvent("INFO", "server.stopping", "", "", 0, "stop signal received; closing sessions and draining queues", "", cfg.addr(), -1, -1)
		for _, s := range st.hub.all() {
			s.cleanup(closeNormal, "server shutdown", "E_OK", true)
		}
		shCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		shErr := srv.Shutdown(shCtx)
		cancel()
		if shErr != nil {
			_ = srv.Close()
			return fail(2, "E_TIMEOUT", "graceful shutdown timed out")
		}
		<-errCh // 读取已缓冲的 Serve 退出结果（http.ErrServerClosed），确保监听器已释放。
		logEvent("INFO", "server.stop", "", "", 0, "server stopped cleanly", "", cfg.addr(), -1, -1)
		return nil
	}
}

// fatalExit 将任意错误归类为 CardError（未知错误兜底 E_INTERNAL/rc=2），写 fatal 日志后按 D02 退出码退出。
func fatalExit(err error) {
	code, short := 2, "E_INTERNAL"
	var ce *CardError
	if errors.As(err, &ce) { code, short = ce.Code, ce.Short }
	logEvent("ERROR", "fatal", "", "", code, "server aborted: "+short, short+": "+clipUTF8(err.Error(), 120), "", -1, -1)
	os.Exit(code)
}

// main 程序入口：解析合并配置 -> 分支 --help/--selftest -> 运行监听服务；成功路径返回即退出 0。
func main() {
	cfg, err := resolveConfig(os.Args[1:])
	if errors.Is(err, errHelp) {
		_, _ = fmt.Fprintln(os.Stdout, usageText)
		return
	}
	if err != nil { fatalExit(err) }
	if cfg.SelfTest {
		if err := selfTest(cfg); err != nil { fatalExit(err) }
		_, _ = fmt.Fprintln(os.Stdout, "selftest ok: config merged and 7B binary frame codec verified; no listener opened")
		return
	}
	if err := runServer(cfg); err != nil { fatalExit(err) }
}
```
条件：直接运行拼合后的完整源码（前 10 段无遗漏、无乱序）；`http.HandleFunc` 注册在 `http.DefaultServeMux` 上，进程内只允许调用一次 `runServer`（`--selftest` 在 `runServer` 之前返回，不会注册路由或监听端口）。
检测/噪声：`--help` 与 `--selftest` 只读取本地配置并输出 stdout/stderr，无网络连接（因此测试环境产生 0 条 Sysmon 3 连接）；正式运行时监听 `<C2_HOST>:<C2_PORT>`，Windows 主机上可触发 Sysmon 3（若配置包含服务端入站监听/接受连接）与 Sysmon 1（服务进程启动命令行）；收到 Ctrl+C/SIGTERM 后所有会话发 Close 1000、释放端口并以退出码 0 退出。

## 预期行为与失败分支

「进程退出码」只在服务进程自身退出时发生；「会话级关闭」只断开当前一条 WS 连接，服务端进程继续监听并服务其它连接。日志示例中的 `sid`/`tid`、端口与时间戳均为虚构值，正式运行按各环境生成的值判读。

| 场景 | 程序行为与线上帧表现 | 进程退出码 / 会话日志 rc | 短码与关键事件 |
| --- | --- | --- | --- |
| `--help` / `-h` | 打印 `usageText` 到 stdout，不读配置文件、不开端口 | 0 | `E_OK`（无 `fatal`） |
| `--selftest` | 四层合并配置 → 内存编码/解码往返 + 短头/超长负向断言 → stdout 打印 `selftest ok...`，不调用 `net.Listen` | 通过 0；断言失败 3 | `E_OK`（`selftest.ok`）/ `E_VERIFY`（`fatal`） |
| 正常握手（客户端带 `Sec-WebSocket-Version: 13`、非空 `Sec-WebSocket-Key`、`Sec-WebSocket-Protocol: <WS_SUBPROTOCOL>`） | `101 Switching Protocols`，响应回显 `Sec-WebSocket-Protocol: <WS_SUBPROTOCOL>` 与 `Sec-WebSocket-Accept`；`conn.Subprotocol()` 等于配置值；注册 `SetReadLimit(7+effectiveMax)` 并进入读写循环 | —（进程继续运行）/ `rc=0` | `E_OK`（`handshake.ok`） |
| 客户端未发 `Sec-WebSocket-Protocol` 或子协议不含 `<WS_SUBPROTOCOL>` | gorilla 仍回 `101` 但不回 `Sec-WebSocket-Protocol` 响应头；本卡紧接其后发 Close `1008`（reason `subprotocol required`）并关闭 TCP | — / `rc=3` | `E_TYPE`（`subprotocol.mismatch`） |
| 非 GET、非 Upgrade 请求、`Sec-WebSocket-Version` 非 13、`Sec-WebSocket-Key` 缺失 | `Upgrade` 阶段直接拒绝并写 HTTP `405`/`400`/`426`（`426` 带响应头 `Sec-WebSocket-Version: 13`），不建立 WS 连接 | —（不产生会话）/ `rc=1` | `E_ARG`（`handshake.fail`）；HTTP 访问日志可见 4xx |
| 任意 `Origin` 或无 `Origin` | `CheckOrigin` 固定 `return true`，均不在 Origin 环节拒绝；是否放行仍取决于其它握手检查 | — / — | 无专门拒绝日志（弱来源校验是清单行设计，靶场外需收紧） |
| 发送 7B 二进制帧 `seq` 递增、`type=0x04` beacon / `0x03` ack（含 0 字节 ack） | 接受帧并记载荷长度，连接保持 | — / `rc=0` | `E_OK`（`frame.recv_beacon`、`frame.recv_ack`） |
| 客户端发 `type=0x02` result（`len>0` 且 `seq` 递增） | 接受并记 `frame.recv_result`，同时入队一条服务端 `typeAck(0x03)` 帧由写泵发出；队列满时丢这条自动 ack 并记 WARN，不断连 | — / `rc=0`（入队 ack 失败 WARN 为 `rc=2`） | `E_OK`（`frame.recv_result`、`frame.sent`）/ `E_RATE_LIMIT`（`queue.full`） |
| 客户端发 `TextMessage`（如原版 R-C2X-08 首帧文本 register） | 记 `frame.type_rejected`，发送 Close `1003`（reason `binary frames only`）并清队列关连接 | — / `rc=3` | `E_TYPE` |
| 客户端发 `type=0x01`（方向不符）或未知 `type` 字节 | `decodeFrame` 返回 `1003`，发送 Close `1003` 并关闭连接 | — / `rc=3` | `E_TYPE`（`frame.invalid`） |
| `len` 声明值 > `min(<MAX_FRAME_BYTES>, 65535)` 或整条 WS 消息超过 `SetReadLimit` | 应用层分支发 Close `1009`；若整条消息先触发 gorilla `SetReadLimit`，由 gorilla 直接发 `1009`，本卡只关 TCP 不重复发 Close | — / `rc=3` | `E_FRAME`（`frame.invalid` 或 `frame.oversize`） |
| 帧不足 7B、`len` 声明值 ≠ 实际载荷字节数、`type` 为 result/beacon 但 `len=0`、`seq` 重复或非递增 | 发送对应 Close `1002` 并清队列关连接；载荷字节与 7B 头不符时不做半帧缓存重同步 | — / `rc=3` | `E_FRAME`（`frame.invalid`） |
| 操作端入队接口异常（非 POST、`sid` 非法/不存在、空 text、超上限、队列满） | 返回 HTTP `400`（`E_ARG`/`E_JSON`）、`404`（`E_NOT_FOUND`）、`413`（`E_FRAME`）或 `429`（`E_RATE_LIMIT`）及完整 D03 `error` 信封；WS 会话本身不断 | — / HTTP 日志 `rc=1`（E_ARG/NOT_FOUND）或 `2`（RATE_LIMIT）或 `3`（JSON/FRAME） | `http.error`（服务端 stderr 同步记录） |
| 每 `<PING_INTERVAL_S>` 周期到、有 Pong 到达 | `SetPongHandler` 把 `pongSeq` +1、续期 `SetReadDeadline(now+PONG_TIMEOUT_S)`，写泵下一周期 `missed` 清零 | — / `rc=0` | `pong.recv`（DEBUG）；有 Ping 周期无漏报则 `ping.sent`（INFO） |
| 第 1 个周期未见 Pong，下一周期前 Pong 恢复 | 第一次记 `pong.missed`（1/2）并发 Ping；Pong 一到 `missed` 归零，不关闭 | — / WARN `rc=2` → 恢复 `rc=0` | `E_TIMEOUT`（`pong.missed`，仅 1/2 一次） |
| 连续 2 个 Ping 周期均未收到 Pong | 第 2 个周期边界记 `pong.timeout`，`cleanup` 排空队列并发 `CloseMessage`（`1000`，reason `pong timeout`）后 `conn.Close()` | — / `rc=2` | `E_TIMEOUT`（`pong.timeout` → `session.closed`，含 `dropped_frames`） |
| `<PONG_TIMEOUT_S>` 硬读超时先触发（如 `pong_timeout_s < 2×ping_interval_s`） | `ReadMessage` 返回 `net.Error` 超时；记 `read.timeout` 后发 Close `1000` reason `pong timeout` 并关连接（不复用 gorilla 已损坏读状态） | — / `rc=2` | `E_TIMEOUT`（`read.timeout`） |
| 对端主动发 Close 帧（如 1000/1001）或 TCP 异常断开（无 Close，gorilla 报 `CloseError` 1006） | 前者由 gorilla 默认 CloseHandler 回 Close，本卡记 `close.recv` 后只关 TCP 与清队列（`sendClose=false`）；后者直接记读失败清理 | — / `rc=0`（收到 Close）或 `rc=2`（异常断开） | `E_OK`（`close.recv`）/ `E_NET`（`ws.read_fail`） |
| 发送队列积压导致写超时（超 `min(5s, PONG_TIMEOUT_S)`）或写连接已断 | `SetWriteDeadline`/`WriteMessage` 报错 → 记 `ws.write_fail` 或 `ping.send_fail`，清队列关 TCP | — / `rc=2` | `E_TIMEOUT` 或 `E_NET`（`ws.write_fail`、`ping.send_fail`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在、非法 flag、越界配置、非回环/私网 host、非法 `ws_path` 或子协议 token | 启动前拒绝，不绑定端口；写 `fatal` 到 stderr | 1 | `E_ARG`（`fatal`） |
| 配置文件 >1 MiB、BOM、非 UTF-8、重复键、顶层非对象、尾随数据、字段类型错误、env 数字非纯十进制 | 启动前拒绝；JSON 语法层归 `E_JSON`，字段类型/env 解析归 `E_VERIFY` | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |
| 配置文件 `EACCES`/`EPERM` 读取被拒、绑定端口 `EACCES`/`EPERM`（如 Linux 普通用户绑 <1024 端口） | 启动前拒绝，不进入 Serve | 4 | `E_PERM`（`fatal`） |
| 端口已被其它进程监听（`EADDRINUSE`）或 `Serve` 非预期退出 | 启动期 `net.Listen` 失败退出 2；运行期异常退出记 `server.fail` | 2 | `E_NET`（`fatal` 或 `server.fail`） |
| SIGINT / Ctrl+C / SIGTERM | 先对所有活跃会话发 Close `1000`（reason `server shutdown`）并排空队列，再 `srv.Shutdown`（5s 上限）释放端口 | 0（5s 未清完则为 2） | `E_OK`（`server.stopping` → `server.stop`）/ 超时 `E_TIMEOUT` |

与 D03/D04 及 R-C2X-08 的保留差异（按事实写明，不混称为完全兼容）：

- **帧封装**：本卡是清单行指定的 `seq(4B 大端)+type(1B)+len(2B 大端)+payload` 7B 头二进制帧，一条 WS 二进制消息恰好一帧；D03 方案 B 是 `4B 大端 N` 前缀且允许一条二进制消息多帧/半帧流式拼接。两者不是同一格式；若要让载荷复用 D03 信封，可把 D03 JSON 字节作为 `payload` 放进 7B 头内，并自行保证其长度不超过 `min(<MAX_FRAME_BYTES>, 65535)`。
- **鉴权与会话**：本卡未实现 D04 第 10.2 节的 `Authorization: Bearer` 或首帧文本 `register` 注册流程，也不返回 register JSON；`session_id` 只是每条 WS 连接的本地随机标识，WS 断开即从内存 `Hub` 删除，没有 D04 的租约/`stale` 语义。因此原版 R-C2X-08 必须改首帧与帧编码逻辑（见配对矩阵）才能与本卡交换业务帧；仅测握手 101、子协议回显、Ping/Pong 与 Close 行为时，用支持子协议列表与二进制自定义载荷的靶场测试客户端最直接。
- **TLS 与端口**：本卡默认 `ListenAndServe` 明文 `ws://`（代码直接 `srv.Serve(ln)`），而 R-C2X-08 原文固定 `wss://`。若要在隔离靶场加 TLS 配对，推荐在 `ws://` 服务端前放自签测试证书的本地反代（客户端信任测试 CA），并在反代配置中透传 `Upgrade`/`Connection` 与 `Sec-WebSocket-Protocol`；直接改本卡源码为 `srv.ServeTLS` 时还需限制 ALPN 为 `http/1.1`（RFC 6455 经典 Upgrade 走 HTTP/1.1，HTTP/2 下应使用 RFC 8441 Extended CONNECT，gorilla `Upgrader` 不支持 HTTP/2 Extended CONNECT）。

## 对应检测观测

以下为写卡时按 RFC 6455、gorilla/websocket 公开 API 文档与库内检测资料整理的观测点；本卡未在靶场采集流量或日志，具体规则名、阈值与未核对字段一律标「写卡时回填」。总入口参考 [C2 流量与协议特征：检测映射](../../C2流量与协议特征/检测映射.md)、[WebSocket 连接与消息：检测映射](../../../../Web安全/WebSocket连接与消息/检测映射.md) 与 [WebSocket 机制与源码拆解](../../../../Web安全/WebSocket连接与消息/机制与源码拆解.md)（后者基于 `coder/websocket` 源码与 RFC 文本，握手/关闭/RFC 机制共通，gorilla 具体分支以官方 godoc 为准）。

- **HTTP Upgrade `101` 与请求/响应头**：握手请求为 `GET /<WS_PATH> HTTP/1.1`，头含 `Host: <C2_HOST>:<C2_PORT>`、`Upgrade: websocket`、`Connection: Upgrade`（或含 token `Upgrade` 的列表）、`Sec-WebSocket-Version: 13`、`Sec-WebSocket-Key`（16 字节随机数 Base64，本卡客户端若实现应每次随机）与 `Sec-WebSocket-Protocol: <WS_SUBPROTOCOL>`；本卡不发浏览器式 `Origin`（其它客户端可带）。响应为 `101 Switching Protocols` + `Upgrade: websocket` + `Connection: Upgrade` + `Sec-WebSocket-Accept` + `Sec-WebSocket-Protocol: <WS_SUBPROTOCOL>`。网关/反向代理/Nginx 访问日志若在 `log_format` 里加了 `$http_upgrade`、`$http_sec_websocket_protocol`、`$upstream_http_sec_websocket_protocol`、`$status`，能看到握手 101 与协商的子协议；注意**升级完成后帧与 Ping/Pong 不再出现在 HTTP 访问日志的请求行/状态码里**，不能把「没有后续 HTTP 请求」判成无通信。`Sec-WebSocket-Key` 本身不是认证秘密，但归档抓包/网关日志时仍建议按测试数据管理。
- **Zeek `http.log`、`websocket.log` 与 `conn.log`**：
  - `http.log`（明文 `ws://` 或在采集点已解密的 TLS）：标准字段含 `ts`、`uid`、`id.orig_h`/`id.orig_p`/`id.resp_h`/`id.resp_p`、`method="GET"`、`uri`（等于 `/<WS_PATH>`）、`version="1.1"`、`status_code`（`101` 或升级失败时的 `400`/`405`/`426`/`403`）、`user_agent`。字段口径见库内 [Zeek HTTP 请求响应字段](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md)（[原文](../../../Zeek日志/ZeekHTTP请求响应字段/原文.md) 示例给出了 `uid`、`status_code` 等字段）。Zeek 默认 `http.log` **不**逐字段输出 `Sec-WebSocket-Protocol`、`Sec-WebSocket-Version`、`Sec-WebSocket-Key` 与 `Origin`；需要这些头时在隔离靶场 Zeek 脚本里挂 `http_header` 事件扩展自定义字段（脚本字段名**写卡时回填**），且 101 后协议切换是否让 Zeek 的 `http.log` 立即结束该事务受 Zeek 版本与分析器影响，应以实测 `uid` 关联为准。
  - `websocket.log`：Zeek 自带 WebSocket 协议分析器用于记录 WebSocket 握手/会话元数据（日志名与 `Sec-WebSocket-Protocol` 协商概念对应需求行）；其精确字段集（如版本、子协议字段名）和默认开启版本本库未归档脚本源码核对，**写卡时按部署版本 `WebSocket::Info` 文档回填**，不要把猜测字段名写成成品查询。若开启 `permessage-deflate`（本卡显式关闭）或 TLS 未终结，内容层特征与部分元数据可用性会下降。
  - `conn.log` 兜底：无论 `ws://` 还是 `wss://`，`conn.log` 的 `uid`、`duration`、`orig_bytes`、`resp_bytes`、`orig_pkts`、`resp_pkts`、`conn_state` 都可见。典型表现是一条 TCP 连接从 SYN 后紧跟一次 HTTP 升级、随后 `duration` 很长，期间双向小字节包按 `<PING_INTERVAL_S>` 周期交替出现（下行 Ping + 上行 Pong 或反向），无任务时字节增长缓慢而规律。字段见 [Zeek 连接方向与计数](../../../Zeek日志/Zeek连接方向与计数/说明.md)。用 `uid` 把 `http.log`（101 记录）与 `conn.log`（整条 TCP 持续时间）关联，正是 [用 Zeek uid 回查同一连接的 DNS 事务](../../../DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md) 所述同一关联思路。
- **代理日志与 TLS 可见性**：正向代理收到显式 WS 握手时记录 `GET ... Upgrade: websocket`（部分代理日志只记方法/URI/状态码，不记子协议头，需自定义字段），若客户端走 `CONNECT` 隧道访问 `wss://`，代理只看到 `CONNECT <C2_HOST>:<C2_PORT>`、隧道存活时长与上下行字节数，看不到 101 头与 Ping/Pong opcode。TLS 终结点/内部解密代理能看到明文握手头与帧；纯被动未解密 `wss://` 时只能看到 TLS 握手（SNI=`<C2_HOST>`（若域名）、测试证书链、ALPN、JA3/JA4，见 [检测映射 §2.3](../../C2流量与协议特征/检测映射.md)）与 TLS Application Data 记录的长度/时间间隔——周期 Ping/Pong 载荷固定 13 字节左右时，密文 TLS 记录长度与周期间隔仍是统计侧信号（JA4/JA3 不固定证明具体工具，见检测映射说明）。
- **Ping/Pong 周期与异常关闭码（抓包或 TLS 终结点）**：在明文或可解密集上，Wireshark 显示帧 `websocket.opcode == 0x9`（Ping）与 `0xA`（Pong）交替，间隔约 `<PING_INTERVAL_S>`；Pong 的 payload 回显 Ping 的时间戳串（本卡客户端若实现；WinHTTP 栈自动回显 Ping payload）。未收到 Pong 时可在第 1 个周期后继续发第 2 个 Ping，随后出现 Close（`websocket.opcode == 0x8`），关闭码 2 字节大端为 `1000`（0x03E8）且 reason 为 `pong timeout`（对应 `pong.timeout`），或硬读超时触发的 `read.timeout`；其它判据 Close 码为 `1002`（0x03EA，结构/seq/`len` 不一致）、`1003`（0x03EB，文本帧或 `type` 不符）、`1008`（0x03F8，子协议未协商成功，紧跟在 101 之后几毫秒内出现）、`1009`（0x03F1，超限）。「101 后极短时间内出现 Close 1008 + 客户端重连再发 101」循环是很醒目的子协议配置错误/探测特征；「每 10 秒左右一对 Ping/Pong 小帧」在空闲业务时段是长连接保活基线特征，但正常 IM、监控、实时推送业务也大量使用 WebSocket Ping/Pong，**单看周期 Ping/Pong 或自定义子协议名误报很高**，必须与进程归因、目的地址白名单、URI 与载荷长度分布组合判读。
- **主机侧 Sysmon 3/22（与 Sysmon 1 辅助）**：字段与默认开启状态见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Microsoft Sysmon 事件文档](https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events)。
  - **事件 ID 3（NetworkConnect）**：默认禁用，需按规则启用。客户端侧表现为客户端进程对 `<C2_HOST>:<C2_PORT>` 的长连接外连（`SourceIp` 本机、`DestinationIp`/`DestinationPort` 为靶场服务端、`Image`、`ProcessGuid`、`ProcessId`），若超时重连可看到同一 `ProcessGuid` 重复建连；服务端侧若 Sysmon 3 规则也记录入站/接受连接，则 `Image` 为 Go 服务端进程（`ws-server`），源端口为客户端临时端口、目标端口为 `<C2_PORT>`（服务端进程本身 `SourcePort`/`DestinationPort` 方向按事件里发起套接字一方口径判读，规则写作用户按 `Image` + `DestinationPort`/`SourcePort` 双向核对）。**回环 `127.0.0.1` 注意**：常见 Sysmon 基础配置（含部分公开基线）默认排除 loopback 地址或只采外网目的地址，单机回环实验若没收到 Sysmon 3 先查 Sysmon 规则过滤，不能断定「无 Sysmon 3 即无连接」。
  - **事件 ID 22（DnsQuery）**：只有当 `<C2_HOST>` 是需要向 DNS 服务器查询的**域名**时，客户端进程才产生 DNS 查询事件（`Image`、`QueryName`、`QueryResults`）；本卡默认 `<C2_HOST>` 为 IP 字面量 `127.0.0.1`，或写 `localhost` 走 hosts/本机解析，通常**不会产生** Sysmon 22。不要把本卡回环实验缺少 Sysmon 22 当成异常或漏报证据。
  - **事件 ID 1（ProcessCreate）与 7（ImageLoad）**：事件 1 记录服务端可执行文件启动与 `--ws-path`/`--ws-subprotocol` 等命令行参数（若用 `CSKF_*` 环境变量注入则不在命令行里）；Go 静态编译二进制通常静态链接，不依赖 `ws2_32.dll` 之外的 Go runtime 动态 WebSocket 库（Windows 上 Go `net` 包加载系统 `ws2_32.dll`/`mswsock.dll` 属正常系统行为，不能拿「加载 ws2_32.dll」当 WebSocket 特征）。
  - **服务端进程内连接与自建操作端流量关联**：同一主机上操作端 `POST /<WS_PATH>/operator/enqueue` 也来自某 HTTP 客户端进程，归因时结合 `ProcessGuid` 与五元组区分「操作端进程 → 服务端的普通 HTTP」与「客户端进程 ↔ 服务端的 WS 101 长连接」。
- **ATT&CK 与库内检测映射回填**：本卡 WebSocket 承载 C2 控制与结果回传对应 **T1071.001**（Application Layer Protocol: Web Protocols，父技术 T1071，命令与控制战术 Command and Control / TA0011，<https://attack.mitre.org/techniques/T1071/001/>）；库内已归档 T1071 父技术页转换稿 [T1071.md](../../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1071.md)（其中 ATT&CK Detection Strategy `DET0444` 下的分析思路 AN1225/AN1226/AN1227 提到异常进程使用常见应用层协议、高外发字节或类 beacon 间隔，与本卡「非浏览器自建进程 + 周期 Web 通道」判读方向一致，子技术 T1071.001 页面未单独在库内归档，本次未重新在线抓取）。若叠加 TLS 保护通道另参考 T1573（Encrypted Channel），若经受控 Web 服务/反代中转再评估 T1090（Proxy）。库内映射衔接：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（§1 观测层次、§3.2 Sigma、§3.3 Suricata、§3.4 Zeek 方向、§4 盲区）、[WebSocket 连接与消息：检测映射](../../../../Web安全/WebSocket连接与消息/检测映射.md)（§1–4 握手字段、子协议、关闭码、非浏览器进程连接与误报治理）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。库内专门写入 `T1071.001` 的检测映射条目、Zeek `websocket.log` 字段确认与成品规则名：**写卡时回填**。

## 清理与回滚

- **正常停止进程**：在运行服务端的前台终端按 Ctrl+C（Linux 也可向自建进程发 SIGTERM），程序对所有活跃会话发 Close 1000、排空队列、执行 `srv.Shutdown` 并写 `server.stop` 后退出 0。若进程卡死（例如关停超时已返回 2 或外部原因未响应），在隔离靶场仅结束**自建测试进程**（Windows `taskkill /PID <PID> /F` 或按映像名精确结束 `ws-server.exe`；Linux `kill -TERM` 后再按需 `kill <PID>`），不碰系统进程或其它 Go 服务。
- **核对端口与会话已释放**：停止后在靶场验证 `<C2_HOST>:<C2_PORT>` 不再监听或连接被拒——PowerShell `Test-NetConnection 127.0.0.1 -Port 8443`（改为实际 `<C2_PORT>`）预期 `TcpTestSucceeded: False`；Linux `ss -ltn | grep ':8443'`（改为实际端口）无监听项；确认无残留的 `ws-server` 进程。
- **删除编译与运行产物**：在临时构建目录 `build-ws` 中删除编译出的 `ws-server`/`ws-server.exe`、测试用的 `cskf.json`、`go.mod`/`go.sum`（若不打算保留依赖锁定记录）以及重定向的 `stderr` 日志（如 `ws.jsonl`）；若构建机使用了离线 `vendor/` 或模块缓存副本，实验结束后删除临时副本（只清理本次自建目录，勿删全局唯一模块缓存影响其它离线工作）。仓库内只保留本卡 Markdown，不提交二进制、`vendor/`、日志或本地配置。
- **清除环境变量与配置覆盖**：清理当前测试 shell 里临时设置的变量——Bash：`unset CSKF_CONFIG CSKF_C2_HOST CSKF_C2_PORT CSKF_WS_PATH CSKF_WS_SUBPROTOCOL CSKF_PING_INTERVAL_S CSKF_PONG_TIMEOUT_S CSKF_MAX_FRAME_BYTES CSKF_LOG_LEVEL`；PowerShell：`Remove-Item Env:CSKF_CONFIG, Env:CSKF_C2_HOST, Env:CSKF_C2_PORT, Env:CSKF_WS_PATH, Env:CSKF_WS_SUBPROTOCOL, Env:CSKF_PING_INTERVAL_S, Env:CSKF_PONG_TIMEOUT_S, Env:CSKF_MAX_FRAME_BYTES, Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`。复验 `Get-ChildItem Env:CSKF_*`（PowerShell）或 `env | grep '^CSKF_'`（Bash）无残留。
- **回滚测试网络与观测配置**：若测试时临时改过防火墙放行规则、nginx/代理的 Upgrade 透传配置、测试客户端代码（子协议头或二进制帧编码）或 Zeek/Sysmon 采集配置，逐项按测试前备份恢复并 reload/重启对应服务；删除为排查抓取的 `.pcap`/`.pcapng`（可能含握手 `Sec-WebSocket-Key` 与测试载荷）和临时日志副本。若使用了测试 CA/证书做 `wss://` 反代，按 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 从测试机信任库移除测试 CA 并删除证书私钥文件。
- **服务端内存状态复验**：会话与任务队列全在内存 `Hub`/`sendQ` 中，进程退出即随内存释放；重启进程后旧的 `session_id` 不再存在于 `Hub`，用旧 `sid` 调 `POST /<WS_PATH>/operator/enqueue?sid=<旧id>` 应返回 HTTP `404`（`E_NOT_FOUND`），可作为清理后无残留会话状态的断言。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（「代码卡」一节：7 字段卡头、代码单元分段、构建/校验、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：四层配置注入、占位符映射、JSON Lines 字段与脱敏、退出码 0–4 与短码、第 7 节分段注释规则、第 8 节依赖基线）。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03：4B 长度前缀方案 B、D03 信封与 `error` 信封字段、短码与流式断开规则）、[server/API契约.md](../server/API契约.md)（R-C2X-D04：第 10.2 节 WebSocket 语义映射、关闭码表、控制帧 ≤125B 与 Ping/Pong 条款）——本卡自定义 7B `seq+type+len` 帧为清单行指定差异，已在正文与「预期行为与失败分支」显式列出，不冒称 D03 封装。
- [WebSocket C2 收发（WinHTTP，R-C2X-08）](../channel/WebSocketC2.md)：WinHTTP 握手头补齐（`Sec-WebSocket-Version: 13`/`Sec-WebSocket-Key`/`Sec-WebSocket-Accept`/101）、不发送 `Sec-WebSocket-Protocol`、首帧文本 register、D03 4B 前缀二进制帧、WinHTTP 内部自动 Pong 与 30s 保活、`WinHttpWebSocketQueryCloseStatus`/`Close` 关闭码处理，用于配对矩阵的事实对照。
- [控制通道与远程任务代码卡 README](../README.md)（`transport/` 下 R-C2X-60 计划行与用途说明）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-60 需求行；本次按任务要求只写本卡文件，未修改 README 与交接清单）。
- [WebSocket 连接与消息：机制与源码拆解](../../../../Web安全/WebSocket连接与消息/机制与源码拆解.md)、[WebSocket 连接与消息：检测映射](../../../../Web安全/WebSocket连接与消息/检测映射.md)、[上游原文清单](../../../../Web安全/WebSocket连接与消息/上游原文/README.md)（库内归档 RFC 6455 `rfc6455.txt`、RFC 7692、RFC 8441 与 `coder/websocket` 固定提交 `a3ffca62f6219180c2a75ec8dd1dd2b051df3d05` 源码；本卡 gorilla 调用未逐行引用 `coder/websocket` 源码，仅借用 RFC 机制与子协议/掩码/关闭语义核对）、[WebSocket连接与消息来源说明](../../../../参考资料/来源说明/红队与对抗/WebSocket连接与消息.md)。
- [C2 流量与协议特征：检测映射](../../C2流量与协议特征/检测映射.md)（观测层次、TLS 指纹局限、WebSocket 握手后流量在默认 HTTP/DNS/SSL 日志中的盲区说明、Zeek 字段方向）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Zeek HTTP 请求响应字段](../../../Zeek日志/ZeekHTTP请求响应字段/说明.md) 与 [原文](../../../Zeek日志/ZeekHTTP请求响应字段/原文.md)、[Zeek 连接方向与计数](../../../Zeek日志/Zeek连接方向与计数/说明.md)、[用 Zeek uid 回查同一连接的 DNS 事务](../../../DNS解析/用 Zeek uid 回查同一连接的 DNS 事务.md)（`uid` 跨日志关联方法）、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[MITRE ATT&CK T1071 网页转换稿](../../../../参考资料/引用原文/公开文章与工具选编/MITRE-ATTACK/网页转换稿/T1071.md)。

### 官方文档与标准（核对口径说明：2026-12-23）

| 来源 | 发布者 / 原始地址 | 版本与核对内容 | 核对方式 |
| --- | --- | --- | --- |
| RFC 6455：The WebSocket Protocol | IETF / RFC Editor，<https://www.rfc-editor.org/rfc/rfc6455.html>（库内归档 [rfc6455.txt](../../../../Web安全/WebSocket连接与消息/上游原文/RFC/rfc6455.txt)） | 2011-12（不可变正式文本）：§4 打开握手（`Sec-WebSocket-Key`/`Version: 13`/`Accept`/`Sec-WebSocket-Protocol` null 与空串区别）、§5.2 帧格式、§5.5 控制帧 ≤125B、§5.5.1–5.5.3 Ping/Pong/Close 与状态码、§7.4.1 关闭码 | 库内归档文本核对（取得日期 2026-12-21，本次静态阅读） |
| gorilla/websocket 项目与 API 文档 | The Gorilla WebSocket Authors，<https://github.com/gorilla/websocket> ；<https://pkg.go.dev/github.com/gorilla/websocket> | v1.5.x（建议锁定 v1.5.3）：`Upgrader`（`Subprotocols` 服务端优先选择、`CheckOrigin` 默认同源规则与 `nil` 差异、`Upgrade` 状态码与 `Sec-WebSocket-Accept` 写出）、`Conn` 并发约定（1 读者 + 1 写者，`Close`/`WriteControl` 可并发）、`ReadMessage`/`WriteMessage`/`SetReadLimit`/`SetReadDeadline`/`SetWriteDeadline`/`SetPongHandler`/`SetPingHandler` 语义、读超时后连接状态不可复用、`Subprotocols(r)` 与关闭码常量 | 依据官方公开文档与库内已交付卡引用口径核对；**未**克隆 gorilla 源码到库内、未在本机编译，故不引用未核实的源码行号，证据状态标 `文档核对` |
| Go 标准库 `net/http` 与 `flag` 文档 | Go 项目，<https://pkg.go.dev/net/http> ；<https://pkg.go.dev/flag> | `http.HandleFunc`（DefaultServeMux 注册与无尾斜杠精确匹配、Go 1.22 模式语法）、`http.Server` 的 `ReadHeaderTimeout`/`Serve`/`Shutdown`、`flag.NewFlagSet`/`ContinueOnError`/`Visit` | 文档核对 |
| Microsoft Learn：WinHTTP WebSocket 与 WinHttpAddRequestHeaders / Sysmon 事件 | Microsoft，<https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpwebsocketcompleteupgrade> ；<https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | WinHTTP 完成 101 升级后句柄语义、`Sec-WebSocket-Version`/`Key` 栈管理与掩码（沿用 R-C2X-08 卡 2026-12-22 核对结果；`WinHttpAddRequestHeaders` 能否透传 `Sec-WebSocket-Protocol` 本卡未实测，标写卡时回填）；Sysmon 事件 3/22/1 字段与 Sysmon 3 默认禁用 | 库内已核对链接与文档核对 |
| Zeek 官方文档（日志与 WebSocket 分析器） | Zeek Project，<https://docs.zeek.org/en/current/logs/http.html> ；<https://docs.zeek.org/> | `http.log` 字段与 `uid` 关联（库内归档 commit `13366d62...` 原文核对）；`websocket.log` 属于 Zeek WebSocket 分析器日志，其精确字段与启用版本因库内未归档对应脚本而标「写卡时按部署版本核对」 | `http.log` 库内原文核对；`websocket.log` 细节标待回填 |

`github.com/gorilla/websocket` 未列入 D02 第 8 节外部组件表：本卡按清单行指定依赖写明仓库地址 `https://github.com/gorilla/websocket`、版本 v1.5.x（锁定 `v1.5.3`）与获取/校验方式（`go mod init` + `go get`/`go mod download` + `go mod verify` 校验 `go.sum` 哈希，完全离线环境使用经校验的本地模块缓存或 `vendor/`）。本卡不臆造未抓取的 `go.sum` `h1:` 值；首次在线构建后由 Go 工具链生成 `go.sum`，离线分发模块缓存时可用 `go mod verify` 与官方 tag 签名/checksum database（`GONOSUMDB` 不要为绕过未知来源而开启，离线内网应配置内网 Athens/goproxy 缓存）核对。`coder/websocket` 库内归档提交为 `a3ffca62f6219180c2a75ec8dd1dd2b051df3d05`（其 `go.mod` 声明 `go 1.26`，故本卡代码基线仍用 gorilla 以支持 Go 1.21+）。

### 许可

本卡正文与所附 Go 单文件源码均为项目原创内容（项目补写），采用 **MIT** 许可，编写日期 2026-12-23。第三方依赖与资料按其原许可使用：gorilla/websocket 采用 **BSD-2-Clause** 许可（本卡通过 Go module 正常链接调用其公开 API，未复制其源码进本卡代码块；分发编译产物或模块副本时须保留其 LICENSE 版权声明）；`nhooyr.io/websocket`（现 `github.com/coder/websocket`）许可为 **ISC**（库内 `LICENSE.txt` 已核对，Copyright (c) 2025 Coder），本卡未使用其代码；RFC 6455 遵循 IETF Trust / BCP 78 条款；Microsoft 文档与 Sysmon 内容归 Microsoft 所有，Zeek 文档归 Zeek Project 所有，MITRE ATT&CK（T1071、T1071.001、T1573）编号与名称归 The MITRE Corporation 所有（CC BY-SA 4.0 归属标注），仅作出处与事实核对引用。文中所有地址（`127.0.0.1`）、端口、子协议示例 `cskf-ws`、时间戳、`sid`/`tid` 均为隔离靶场虚构或运行时随机生成值，不含真实 C2 地址、真实域名、公网 IP、令牌、凭据或密钥。

