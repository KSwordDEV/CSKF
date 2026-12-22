# 握手与 Origin 校验：`accept.go` 与 `dial.go` 拆解

本文逐段注释 `上游原文/coder-websocket/` 中 `accept.go`、`dial.go`、`hijack.go` 与 RFC 6455 §4 对应的握手实现。行号以固定提交 `a3ffca62f6219180c2a75ec8dd1dd2b051df3d05` 的归档文件为准。

## 1. 选项模型（`accept.go:24-91`）

`AcceptOptions`（`accept.go:25-83`）把安全性相关的开关放在最前面：

| 字段 | 行号 | 语义 | 安全提示 |
| --- | --- | --- | --- |
| `Subprotocols` | `accept.go:26-29` | 服务端支持的子协议列表，空子协议始终可协商 | 子协议不等于授权，仅协议变体 |
| `InsecureSkipVerify` | `accept.go:31-34` | 关闭 Origin 校验 | 注释建议改用 `OriginPatterns`，不要静默全放行 |
| `OriginPatterns` | `accept.go:36-54` | 允许跨源的 host 或 `scheme://host` 模式，按 `path.Match` 匹配 | 注释明确警告：配置错误会让服务端暴露于 CSRF；不要用 `*` |
| `CompressionMode` | `accept.go:56-60` | 是否协商 `permessage-deflate` | 默认关闭 |
| `CompressionThreshold` | `accept.go:62-66` | 起压阈值，默认 512/128 字节 | 与 CPU/延迟权衡 |
| `OnPingReceived` / `OnPongReceived` | `accept.go:68-82` | Ping/Pong 同步回调 | 回调内不要做耗时操作（注释建议异步） |

`cloneWithDefaults` 只是浅拷贝，零值 `AcceptOptions` 即可工作（`accept.go:85-91`）。

## 2. 服务端握手主流程（`accept.go:103-183`）

```go
func accept(w http.ResponseWriter, r *http.Request, opts *AcceptOptions) (_ *Conn, err error) {
	defer errd.Wrap(&err, "failed to accept WebSocket connection")

	errCode, err := verifyClientRequest(w, r)
	if err != nil {
		http.Error(w, err.Error(), errCode)
		return nil, err
	}

	opts = opts.cloneWithDefaults()
	if !opts.InsecureSkipVerify {
		err = authenticateOrigin(r, opts.OriginPatterns)
		...
	}
```

（`accept.go:107-127`，原文含省略）

按行号顺序：

1. `verifyClientRequest` 先校验 HTTP 方法与头字段（`accept.go:110-114`，实现见第 3 节）。
2. 默认执行来源校验；`Origin` 不被接受时回 403，若错误来自非法 `path.Match` 模式还会记录日志并把错误文本换成通用描述，避免向客户端泄露模式细节（`accept.go:116-127`）。
3. 要求 `http.ResponseWriter` 或其 `Unwrap()` 链上存在 `http.Hijacker`，否则回 501（`accept.go:129-134`；`hijack.go:22-32` 循环拆包 `Unwrap()` 查找 `Hijack`）。反向代理/中间件包装 `ResponseWriter` 导致升级失败，通常就是这里返回 501。
4. 写握手响应头：`Upgrade: websocket`、`Connection: Upgrade`、`Sec-WebSocket-Accept`、可选的 `Sec-WebSocket-Protocol` 与 `Sec-WebSocket-Extensions`（`accept.go:136-150`）。
5. 先 `WriteHeader(http.StatusSwitchingProtocols)` 再 `Hijack()`（`accept.go:152-165`）；Gin 的 `WriteHeaderNow` 兼容分支在 `153-158`。
6. 接管连接后，把 `bufio.Reader` 中已经缓冲、尚未被 `net/http` 消费的字节拼回连接（`accept.go:167-169`），避免首个 WebSocket 帧的字节丢失。
7. 以协商结果构造 `Conn`，记录子协议、压缩选项、回调与缓冲（`accept.go:171-182`）。

## 3. 客户端请求校验（`accept.go:185-227`）

逐项条件与失败码见 [机制与源码拆解](../机制与源码拆解.md) 第 2.2 节的表。值得单独标注的两点：

- `Sec-WebSocket-Version` 必须精确等于 `"13"`（`accept.go:206-209`），不接受逗号列表；失败时回写 `Sec-WebSocket-Version: 13`，对应 RFC 6455 §4.2.2 的版本协商提示。
- `Sec-WebSocket-Key` 拒绝重复头（`accept.go:211-218`），trim 后必须能 base64 解码且长度为 16 字节（`accept.go:220-224`）；这比“只检查头存在”更严格，能挡住空 key、错误长度与重复注入。

## 4. Origin 校验（`accept.go:229-265`）

```go
func authenticateOrigin(r *http.Request, originHosts []string) error {
	origin := r.Header.Get("Origin")
	if origin == "" {
		return nil
	}
	u, err := url.Parse(origin)
	...
	if strings.EqualFold(r.Host, u.Host) {
		return nil
	}
	for _, hostPattern := range originHosts {
		target := u.Host
		if strings.Contains(hostPattern, "://") {
			target = u.Scheme + "://" + u.Host
		}
		matched, err := match(hostPattern, target)
		...
```

（`accept.go:229-256`，原文含省略）

- 无 `Origin` 直接放行（`accept.go:230-233`）：浏览器发起的手 WebSocket 请求通常会带 `Origin`，非浏览器客户端一般不发送；因此“缺少 Origin”不能作为阻断条件，也不能作为信任依据。
- `Origin` 与 `Host` 相等（`EqualFold`）即视同源（`accept.go:240-242`）。这里比较的是 `r.Host`，若前置代理改写了 `Host` 或透传了攻击者可控的 Host，会直接影响判断。
- `OriginPatterns` 的模式匹配前统一转小写（`accept.go:263-265`），使用 `path.Match` 语义，因此 `*`、`?`、`[...]` 都在模式语法内；`AcceptOptions` 注释已警告不要用 `*`（`accept.go:49-53`）。
- `Origin` 解析失败或 Host 为空都会报错（`accept.go:235-238`、`257-259`），最终在 `accept` 里映射成 403。

## 5. 子协议与 Accept 计算（`accept.go:267-286`、`389-397`）

`selectSubprotocol` 按服务端偏好顺序扫描客户端 token：客户端 token 命中服务端第 0 项立即返回；否则记住当前匹配并把候选范围截断到 `[:i]`，只有更高优先级的服务端项能翻盘（`accept.go:267-286`）。该实现只做大小写不敏感匹配，不做内容校验，应用需自行确保所选子协议对应的处理逻辑符合预期。

`secWebSocketAccept` 是 RFC 6455 §4.2.2 的直译：

```go
var keyGUID = []byte("258EAFA5-E914-47DA-95CA-C5AB0DC85B11")

func secWebSocketAccept(secWebSocketKey string) string {
	h := sha1.New()
	h.Write([]byte(secWebSocketKey))
	h.Write(keyGUID)
	return base64.StdEncoding.EncodeToString(h.Sum(nil))
}
```

（`accept.go:389-397`）它只用于证明服务端正确理解了 WebSocket 握手；不要把它当作会话凭证或身份标识。

## 6. 客户端发起与响应校验（`dial.go:69-353`）

### 6.1 选项与客户端准备（`dial.go:69-106`）

- `HTTPClient.Timeout` 被转换成上下文超时并把客户端本身的 `Timeout` 清零（`dial.go:79-85`），避免升级后的长连接被 `http.Client` 的总超时误杀。
- 默认 `CheckRedirect` 会把重定向目标中的 `ws`/`wss` 改回 `http`/`https`，未提供自定义 `CheckRedirect` 时按 Go 默认策略继续跟随（`dial.go:89-103`）。是否允许重定向、是否携带自定义认证头，属于调用方需要显式审查的配置。
- `HTTPHeader` 会被克隆后叠加握手必需字段（`dial.go:229-239`），调用方不要在其中重复放入 `Sec-WebSocket-Key` 等由库生成的字段。

### 6.2 发起握手与校验应答

`dial` 先调用 `secWebSocketKey` 生成 16 字节随机 key（`dial.go:142-145`、`248-258`），再发请求（`dial.go:152`、`206-246`）。应答校验在 `verifyServerResponse`（`dial.go:260-286`）：

| 检查 | 行号 |
| --- | --- |
| 状态码必须为 101 Switching Protocols | `dial.go:261-263` |
| `Connection` 含 `Upgrade`，`Upgrade` 含 `WebSocket` | `dial.go:265-271` |
| 响应 `Sec-WebSocket-Accept` 与本地推导值完全相等 | `dial.go:273-278` |
| 服务端返回的子协议必须是客户端请求过的 | `dial.go:303-316` |
| 扩展只能是客户端请求过的 `permessage-deflate`，参数必须可识别 | `dial.go:318-353` |

注意 `verifyServerExtensions` 在未请求压缩却收到任何扩展、或收到多个扩展、或参数未知时一律报错（`dial.go:318-350`）。`dial` 失败时会把响应体最多保留 1024 字节、超时 3 秒关闭（`dial.go:158-181`），避免错误路径卡在未升级的连接上。

## 7. 小结

| 机制 | 规范依据 | 实现位置 | 安全含义 |
| --- | --- | --- | --- |
| 握手字段校验 | RFC 6455 §4.1–§4.2 | `accept.go:185-227`、`dial.go:260-286` | 挡住畸形握手，不等于认证 |
| Origin 校验 | RFC 6455 §10.2、§10.5 | `accept.go:229-265` | 仅约束浏览器来源；缺 Origin 放行，需结合应用层鉴权 |
| 子协议协商 | RFC 6455 §4.1–§4.2、§11.3.4 | `accept.go:267-286`、`dial.go:303-316` | 变体协商，不是授权 |
| Accept 派生 | RFC 6455 §4.2.2、§10.8 | `accept.go:389-397` | 握手完整性校验，不是凭证 |
