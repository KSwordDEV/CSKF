# 原始 HTTP 报文构造与观察（R-WEB-05）

- 服务：HTTP 服务（回显或调试端点） ｜ 端口：`<PORT>` ｜ 动作：发送自定义请求头、重复头与分块请求，观察原始分块响应 ｜ 工具：`curl` ｜ 适用系统与版本：curl 8.22.0（Linux） ｜ 前提：目标提供可回显请求行/请求头/正文的实验端点，且已获得授权 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PATH>`、`<HEADER_VALUE>`、`<BODY>` ｜ 证据状态：靶场实测

## 自定义与重复请求头

`curl -sS --http1.0 -H 'X-Custom: <HEADER_VALUE>' -H 'X-Dup: one' -H 'X-Dup: two' http://<TARGET_IP>:<PORT>/<PATH>`
条件：需要确认服务端是否保留自定义头、重复头及其顺序时使用。
作用：发送 HTTP/1.0 请求并附加两个同名头；回显端点按原始顺序返回头列表，可观察重复头是否被合并或覆盖。

## 分块请求与原始响应

`curl -sS -H 'Transfer-Encoding: chunked' --data-binary '<BODY>' http://<TARGET_IP>:<PORT>/<PATH>`
条件：需要构造分块传输请求、检查服务端对 `Transfer-Encoding` 的处理时使用。
作用：curl 以分块方式发送正文；回显端点在解码后把 body 还原为 `<BODY>`。
`curl -sS --raw http://<TARGET_IP>:<PORT>/<PATH>`
条件：需要观察服务端实际发送的分块帧格式时使用。
作用：`--raw` 关闭 curl 的解码，原样输出 `6\r\nCHUNK1\r\n...0\r\n\r\n` 形式的分块数据。
`curl -sS http://<TARGET_IP>:<PORT>/<PATH>`
条件：只需要分块解码后的正文时使用。
作用：curl 自动解码分块响应，输出拼接后的正文（例如 `CHUNK1CHUNK2`）。

## 预期输出与失败分支

- 回显 JSON 包含 `requestline`、`method`、`path`、`version`、`headers`（键值对数组）与 `body`；重复头按发送顺序逐个列出（如 `["X-Dup","one"]`、`["X-Dup","two"]`），`--http1.0` 时 `version` 为 `HTTP/1.0`。
- 分块请求的回显 `headers` 含 `Transfer-Encoding: chunked`，`body` 为解码后的 `<BODY>`；`--raw` 输出中可见 `6`、`CHUNK1`、`6`、`CHUNK2`、`0` 等分块标记，未加 `--raw` 时这些标记被合并为正文。
- 若代理或框架合并重复请求头，回显中只剩一个头值；若目标不接受分块请求，可能返回 400/411，此时改用 `--http1.0` 或普通 `--data` 对照。
- 若目标不支持分块响应或连接被中途关闭，curl 可能返回 `curl: (18) transfer closed with outstanding read data remaining`，应检查服务端是否真的发送了分块帧。

## 对应检测观测

- 访问日志与反向代理日志中的 `curl/8.22.0` User-Agent、HTTP/1.0 请求、重复请求头、`Transfer-Encoding: chunked` 与异常连接关闭。
- 回显端点的请求表或代理审计中，重复头、未声明长度请求和绝对 URI 请求行常与请求走私/缓存测试相关，见 [HTTP协议](../../HTTP协议/README.md) 与 [缓存与CDN](../../缓存与CDN/README.md)。
- 若对同一端点交替发送原始请求与常规请求，可按时间顺序关联日志中的分块帧或异常响应长度。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 curl 8.22.0（Kali GNU/Linux Rolling，WSL2）的本地授权靶场对回显与分块响应端点实测；curl 使用 curl 许可证（以仓库为准）。
