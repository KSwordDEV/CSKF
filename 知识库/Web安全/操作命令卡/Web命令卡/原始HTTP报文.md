# 原始 HTTP 报文构造与观察（R-WEB-05）

- 服务：HTTP 服务（回显或调试端点） ｜ 端口：`<PORT>` ｜ 动作：发送自定义请求头、重复头、分块请求、路径/请求目标、重复 CL/obs-fold 与 TLS 原始报文 ｜ 工具：`curl`、`nc`、`openssl s_client`、`printf` ｜ 适用系统与版本：curl 8.x、netcat-openbsd 1.226、OpenSSL 3.x；主卡 curl 8.22.0（Kali GNU/Linux Rolling），补充分支 curl 8.5.0 / nc 1.226 / OpenSSL 3.0.13（Ubuntu 24.04.4 LTS，WSL2） ｜ 前提：目标提供可回显或可对照的授权实验端点 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PATH>`、`<HEADER_VALUE>`、`<BODY>`、`<DOMAIN>`、`<TRACE_FILE>`、`<REQUEST_FILE>`、`<DECODED_FILE>`、`<RAW_FILE>` ｜ 证据状态：靶场实测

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

## 路径、请求目标与 Host

`curl -sS --path-as-is 'http://<TARGET_IP>:<PORT>/a/../b?case=asis' -o /dev/null -w '%{http_code}\n'`
条件：需要保留 `..`、`.` 或重复斜杠，观察服务端规范化顺序时使用。
作用：`--path-as-is` 禁止 curl 在发送前压缩路径；不加时 curl 会把 `/a/../b` 发成 `/b`。
`curl -sS -D - -o /dev/null --request-target '*' -X OPTIONS http://<TARGET_IP>:<PORT>`
条件：需要发送非标准 request-target（如 `OPTIONS *`）时使用；curl 7.55+。
作用：`--request-target` 直接指定请求行目标，`-X OPTIONS` 指定方法；URL 只用于确定主机和端口。
`curl -sS --trace-ascii <TRACE_FILE> -H 'Host: <DOMAIN>' -H 'X-Dup: one' -H 'X-Dup: two' http://<TARGET_IP>:<PORT>/<PATH> -o /dev/null`
条件：目标不回显请求头，或需要核对 Host 覆盖、重复头和实际发送顺序时使用。
作用：`Host:` 覆盖 curl 自动生成的 Host；`--trace-ascii` 的 `=> Send header` 段按行记录实际请求头，`<TRACE_FILE>` 保存客户端侧证据。

## 重复 Content-Length、obs-fold 与 TLS 原始报文

`printf 'POST /<PATH> HTTP/1.1\r\nHost: <DOMAIN>\r\nContent-Length: 5\r\nContent-Length: 6\r\nConnection: close\r\n\r\nhello' | nc -N <TARGET_IP> <PORT>`
条件：需要验证服务端对重复 `Content-Length` 的处理时使用；只在授权靶场执行。
作用：两条 CL 按原样发送；不同服务器会取第一条、最后一条、返回 400 或断开，只说明解析行为，不证明请求走私。
`printf 'GET /<PATH> HTTP/1.1\r\nHost: <DOMAIN>\r\nX-Fold: part1\r\n part2\r\nConnection: close\r\n\r\n' | nc -N <TARGET_IP> <PORT>`
条件：验证服务端对 obs-fold（折行）的处理时使用；RFC 9112 已弃用。
作用：第二行以空格开头，按原样发送；不同服务器会 400、忽略或拼接，结果只说明该实现的解析行为。
`openssl s_client -quiet -connect <TARGET_IP>:<PORT> -servername <DOMAIN> < <REQUEST_FILE>`
条件：目标为 TLS，且需要发送无法用 curl 方便构造的原始字节时使用；`<REQUEST_FILE>` 保存完整请求。
作用：`-quiet` 减少握手输出，`-servername` 设置 SNI；自签证书会打印 `verify error:num=18`，加 `-verify_return_error` 可在校验失败时退出。

## 核对实际发出的字节与 --raw 的边界

`curl -sS --trace-ascii <TRACE_FILE> -H 'X-Trace: yes' http://<TARGET_IP>:<PORT>/<PATH> -o /dev/null -w '%{http_code}\n'`
条件：需要把“我写的参数”和“线上实际字节”分开核对时使用。
作用：`--trace-ascii` 记录 `=> Send header`、`<= Recv header` 和数据段，能看出 curl 是否改写路径、补 Host、加 Content-Type；它只是客户端侧证据，不能替代服务端日志。
`curl -sS --compressed http://<TARGET_IP>:<PORT>/<PATH> -o <DECODED_FILE>`
条件：目标返回 gzip 压缩响应，需要正常解码时使用。
作用：`--compressed` 请求并解码压缩响应；`<DECODED_FILE>` 是解压后的内容。
`curl -sS --compressed --raw http://<TARGET_IP>:<PORT>/<PATH> -o <RAW_FILE>`
条件：需要保留压缩字节、确认 `--raw` 是否影响响应解码时使用。
作用：`--raw` 禁止内部内容/传输解码；同一 gzip 响应会得到压缩字节而不是明文，请求侧的 URL、方法和头不受影响。

## 预期输出与失败分支

- 回显 JSON 包含 `requestline`、`method`、`path`、`version`、`headers`（键值对数组）与 `body`；重复头按发送顺序逐个列出（如 `["X-Dup","one"]`、`["X-Dup","two"]`），`--http1.0` 时 `version` 为 `HTTP/1.0`。
- 分块请求的回显 `headers` 含 `Transfer-Encoding: chunked`，`body` 为解码后的 `<BODY>`；`--raw` 输出中可见 `6`、`CHUNK1`、`6`、`CHUNK2`、`0` 等分块标记，未加 `--raw` 时这些标记被合并为正文。
- 若代理或框架合并重复请求头，回显中只剩一个头值；若目标不接受分块请求，可能返回 400/411，此时改用 `--http1.0` 或普通 `--data` 对照。
- 若目标不支持分块响应或连接被中途关闭，curl 可能返回 `curl: (18) transfer closed with outstanding read data remaining`，应检查服务端是否真的发送了分块帧。
- `--path-as-is`：默认请求行是 `/b?...`，加选项后是 `/a/../b?...`；目标返回 400/404 时记录它是在哪一层拒绝。
- `--request-target '*'`：请求行应为 `OPTIONS * HTTP/1.1`；返回 400 可能只是目标不接受星号目标，不代表命令失败。
- Host 覆盖：回显或 `--trace-ascii` 中只有一条 `Host: <DOMAIN>`；仍看到 `<TARGET_IP>:<PORT>` 说明未生效或被代理改写。
- 重复 Content-Length 或 obs-fold：目标可能 200、400 或直接断开；只证明解析行为，不证明请求走私。走私需要前后端解析差异和授权靶场。
- TLS：`verify error:num=18:self-signed certificate` 是自签证书提示，不是请求失败；加 `-verify_return_error` 才会因校验失败中止，实验室可用 `-CAfile`。
- `--raw`：只影响响应内容/传输解码，不会把请求变成分块发送；比较 gzip 时要加 `--compressed`，否则 curl 默认不解压。

## 对应检测观测

- 访问日志与反向代理日志中的 `curl/8.22.0` User-Agent、HTTP/1.0 请求、重复请求头、`Transfer-Encoding: chunked` 与异常连接关闭。
- 回显端点的请求表或代理审计中，重复头、未声明长度请求和绝对 URI 请求行常与请求走私/缓存测试相关，见 [HTTP协议](../../HTTP协议/README.md) 与 [缓存与CDN](../../缓存与CDN/README.md)。
- 若对同一端点交替发送原始请求与常规请求，可按时间顺序关联日志中的分块帧或异常响应长度。
- `OPTIONS *`、HTTP/1.0、重复 `Content-Length`、obs-fold、异常 Host 与 TLS SNI 是访问日志、代理审计和 NDR 的补充观测点；重复头可能被中间件合并，需客户端 trace 与服务端日志两边对照。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 curl 8.22.0（Kali GNU/Linux Rolling，WSL2）的本地授权靶场对回显与分块响应端点实测；curl 使用 curl 许可证（以仓库为准）。
- 补充分支在 Ubuntu 24.04.4 LTS（WSL2）的 `127.0.0.1` 原始套接字靶场核对，curl 8.5.0、netcat-openbsd 1.226、OpenSSL 3.0.13；原始输出与脚本不提交。
- netcat-openbsd 与 OpenSSL 按各自发行版许可；参数释义以 `man nc`、`man s_client` 为准。
