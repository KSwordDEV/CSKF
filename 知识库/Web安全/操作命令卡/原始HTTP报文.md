# 原始 HTTP 报文发送（R-WEB-05）

- 服务：HTTP/HTTPS 服务 ｜ 端口：`<PORT>`（HTTP 或 TLS） ｜ 动作：发送自定义或原始 HTTP 报文，核对服务端实际收到的请求行、头顺序、重复头与请求体 ｜ 工具：`curl`、`nc`、`openssl s_client`、`printf` ｜ 适用系统与版本：curl 8.x（`--request-target` 需 7.55+）、OpenBSD netcat 1.226、OpenSSL 3.x；核对 curl 8.5.0、nc 1.226、OpenSSL 3.0.13（Ubuntu 24.04.4 LTS，WSL2） ｜ 前提：目标可达且已书面授权；原始报文可能被代理、WAF 或应用服务器拒绝 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<DOMAIN>`、`<PATH>`、`<BODY_FILE>`、`<REQUEST_FILE>`、`<TRACE_FILE>` ｜ 证据状态：靶场实测

## 先核对工具能力

`curl --version`
条件：开工前确认本地 curl 版本与支持的选项时使用。
作用：第一行给出 curl 与 libcurl 版本，第二行给出 OpenSSL 等依赖版本；`--request-target`、`--path-as-is`、`--raw`、`--trace-ascii` 的可用性以本机 `--help all` 为准。
`curl --help all | grep -E 'raw|path-as-is|request-target|trace-ascii'`
条件：需要确认本机 curl 是否具备本文用到的四个选项时使用；Windows PowerShell 用 `Select-String` 代替 `grep`。
作用：在完整帮助中筛出选项名与一行说明，避免凭记忆使用低版本不存在的参数。

## 自定义头、重复头与 Host

`curl -sS -D - -o /dev/null -H 'X-Lab: raw' -H 'X-Dup: a' -H 'X-Dup: b' -H 'Host: <DOMAIN>' -H 'Connection: close' http://<TARGET_IP>:<PORT>/<PATH>`
条件：需要确认自定义头、重复头和 Host 覆盖是否按写入顺序到达目标时使用；只在授权目标或本地回显靶场执行。
作用：多个 `-H` 按命令行顺序追加，`X-Dup` 会发成两条独立头；`Host:` 覆盖 curl 自动生成的 `Host: <TARGET_IP>:<PORT>`，不是追加第二条；`-D -` 打印响应头，`-o /dev/null` 丢弃正文。
`curl -sS --trace-ascii <TRACE_FILE> -H 'X-Lab: raw' -H 'X-Dup: a' -H 'X-Dup: b' -H 'Host: <DOMAIN>' -H 'Connection: close' http://<TARGET_IP>:<PORT>/<PATH> -o /dev/null`
条件：目标不回显请求头，或需要留下“实际发出了什么”的客户端证据时使用。
作用：`--trace-ascii` 把发送与接收内容写入 `<TRACE_FILE>`；`=> Send header` 段按行列出请求行与每条头，可直接核对重复头和 Host。

## HTTP/1.0、请求目标与路径

`curl -sS -D - -o /dev/null --http1.0 -H 'X-Probe: http10' -H 'Connection: close' http://<TARGET_IP>:<PORT>/<PATH>`
条件：需要强制 HTTP/1.0 观察降级、连接关闭或代理兼容行为时使用。
作用：`--http1.0` 把请求行写成 `HTTP/1.0`；curl 仍会发送 `Host`，目标可能返回 `HTTP/1.0 200 OK` 或 `505 HTTP Version Not Supported`。
`curl -sS -D - -o /dev/null --request-target '*' -X OPTIONS http://<TARGET_IP>:<PORT>`
条件：需要发送非标准 request-target（如 `OPTIONS *`）或绕过 URL 路径拼接时使用；curl 7.55+。
作用：`--request-target` 直接指定请求行中的目标，`-X OPTIONS` 指定方法；URL 只用于确定主机和端口。
`curl -sS --path-as-is 'http://<TARGET_IP>:<PORT>/a/../b?case=asis' -o /dev/null -w '%{http_code}\n'`
条件：需要保留 `..`、`.` 或重复斜杠，观察服务端规范化顺序时使用。
作用：`--path-as-is` 禁止 curl 在发送前压缩路径；不加时 curl 会把 `/a/../b` 发成 `/b`，目标看到的路径不同。

## 分块请求体

`curl -sS -H 'Transfer-Encoding: chunked' -H 'Content-Type:' -H 'Connection: close' --data-binary 'hello' http://<TARGET_IP>:<PORT>/<PATH> -o /dev/null -w '%{http_code}\n'`
条件：需要构造分块请求体并确认目标是否接受 `Transfer-Encoding: chunked` 时使用；目标须为 HTTP/1.1。
作用：`-H` 设置分块头，`--data-binary` 提供请求体；curl 不再发送 `Content-Length`，线上体为 `5\r\nhello\r\n0\r\n\r\n`；`Content-Type:` 为空值可去掉 `--data-binary` 自动添加的表单类型。
`printf 'hello' | curl -sS -H 'Transfer-Encoding: chunked' -H 'Connection: close' -T - http://<TARGET_IP>:<PORT>/<PATH> -o /dev/null -w '%{http_code}\n'`
条件：请求体来自管道、长度未知，或需要观察 `Expect: 100-continue` 时使用；`-T -` 使用 PUT。
作用：`-T -` 从标准输入流式上传，curl 会加 `Expect: 100-continue`；通常等服务端返回 `100 Continue` 再发送分块体，不返回时可能先等待，超时后仍可能继续，具体以 `--trace-ascii` 和服务端日志为准。
`curl -sS -H 'Transfer-Encoding: chunked' -H 'Connection: close' -T <BODY_FILE> http://<TARGET_IP>:<PORT>/<PATH> -o /dev/null -w '%{http_code}\n'`
条件：请求体已保存在文件、需要分块上传时使用；仍是 PUT。
作用：`-T` 读取 `<BODY_FILE>` 并配合 `Transfer-Encoding: chunked` 分块发送；文件内容原样进入 chunk，不做表单编码。

## 完全原始报文与 TLS

`printf 'POST /<PATH> HTTP/1.1\r\nHost: <DOMAIN>\r\nContent-Length: 5\r\nX-Raw: nc\r\nConnection: close\r\n\r\nhello' | nc -N <TARGET_IP> <PORT>`
条件：需要完全控制请求行、头顺序、重复头、空行和请求体字节时使用。
作用：`printf` 产生 CRLF 分隔的原始字节，`nc -N` 在标准输入结束后关闭写方向；`-N` 是 OpenBSD netcat 的选项，其他 netcat 实现可能用 `-q` 或 `-c`。
`printf 'POST /<PATH> HTTP/1.1\r\nHost: <DOMAIN>\r\nContent-Length: 5\r\nContent-Length: 6\r\nConnection: close\r\n\r\nhello' | nc -N <TARGET_IP> <PORT>`
条件：需要验证服务端对重复 `Content-Length` 的处理时使用；只在授权靶场执行，不要据单次响应判断可利用性。
作用：两条 `Content-Length` 按原样发送；不同服务器会取第一条、取最后一条、返回 400 或直接断开，结果只说明该实现的解析行为。
`printf 'GET /<PATH> HTTP/1.1\r\nHost: <DOMAIN>\r\nX-Fold: part1\r\n part2\r\nConnection: close\r\n\r\n' | nc -N <TARGET_IP> <PORT>`
条件：验证服务端对 obs-fold（以空格或制表符开头的续行）的处理时使用；RFC 9112 已弃用该写法。
作用：第二行以空格开头，按原样发送；不同服务器会返回 400、忽略该行或把它拼接到前一条头，结果只说明该实现的解析行为。
`openssl s_client -quiet -connect <TARGET_IP>:<PORT> -servername <DOMAIN> < <REQUEST_FILE>`
条件：目标为 TLS，且需要发送无法用 curl 方便构造的原始字节时使用；`<REQUEST_FILE>` 保存完整请求。
作用：`-quiet` 减少握手输出，`-servername` 设置 SNI；自签证书会打印 `verify error:num=18:self-signed certificate`，加 `-verify_return_error` 可让校验失败直接退出，实验室可用 `-CAfile` 指定自签 CA。

## 核对实际发出的字节

`curl -sS --trace-ascii <TRACE_FILE> -H 'X-Trace: yes' http://<TARGET_IP>:<PORT>/<PATH> -o /dev/null -w '%{http_code}\n'`
条件：需要把“我写的参数”和“线上实际字节”分开核对时使用。
作用：`--trace-ascii` 记录 `=> Send header`、`<= Recv header` 和数据段，能看出 curl 是否改写了路径、是否补了 `Host`、是否加了 `Content-Type`；它只是客户端侧证据，不能替代服务端访问日志。

## --raw 的真实作用

`curl -sS --compressed http://<TARGET_IP>:<PORT>/gzip -o <DECODED_FILE>`
条件：目标返回 `Content-Encoding: gzip`，需要正常解码时使用。
作用：`--compressed` 请求压缩响应并让 curl 解码，`<DECODED_FILE>` 是解压后的内容。
`curl -sS --compressed --raw http://<TARGET_IP>:<PORT>/gzip -o <RAW_FILE>`
条件：需要保留压缩字节、确认 `--raw` 是否影响响应解码时使用。
作用：`--raw` 禁止 curl 的内部内容/传输解码；同一 gzip 响应会得到压缩字节而不是明文，请求侧的 URL、方法和头不受影响。
`curl -sS --raw http://<TARGET_IP>:<PORT>/chunked -o <RAW_FILE>`
条件：目标返回 `Transfer-Encoding: chunked`，需要保留 chunk 框架时使用。
作用：默认 curl 会解码 chunk，`--raw` 则保留 `5\r\nhello\r\n6\r\n world\r\n0\r\n\r\n` 的框架；请求并没有因此变成分块发送。

## 预期输出与失败分支

- 重复头：在回显靶场或 `--trace-ascii` 中出现两条 `X-Dup`，说明按写入顺序到达；只剩一条时，中间代理或框架可能合并、覆盖或丢弃，需在目标侧日志复核。
- Host 覆盖：请求头中只有一条 `Host: <DOMAIN>`；若仍看到 `<TARGET_IP>:<PORT>`，说明 `-H 'Host: ...'` 未生效或被代理改写。
- HTTP/1.0：响应状态行为 `HTTP/1.0 200 OK`；目标返回 `505 HTTP Version Not Supported` 表示不接受降级，返回 400 时先检查 Host 与请求头格式。
- `--request-target '*'`：请求行为 `OPTIONS * HTTP/1.1`；目标返回 400 不代表命令失败，可能是该服务器不接受星号目标。
- 路径：不加 `--path-as-is` 时目标看到 `/b`；加后看到 `/a/../b`。目标返回 400/404 时，记录它是在哪一层拒绝，不要直接当成漏洞。
- 分块：请求头有 `Transfer-Encoding: chunked` 且没有 `Content-Length`，线上体为 `5\r\nhello\r\n0\r\n\r\n`；目标返回 `400 Bad Request`、`411 Length Required` 或 `501 Not Implemented` 时，可能是不接受分块或要求 CL，换用带 CL 的普通 POST 对照。
- `-T -`：出现 `Expect: 100-continue` 时，服务端不回 `100 Continue` 可能让 curl 等待；用 `--trace-ascii` 看请求体是否发出，必要时改用 `--data-binary @-` 或文件上传。
- `nc` 重复 Content-Length 或 obs-fold：目标可能 200、400 或直接断开；这只证明“服务端收到了什么”，不证明请求走私。走私需要前后端解析差异和授权靶场，见 [代理与请求解析](../代理与请求解析/README.md)。
- TLS：`verify error:num=18:self-signed certificate` 是证书校验提示，不是请求失败；加 `-verify_return_error` 才会因自签证书中止。
- `curl: (52) Empty reply from server`：目标在读完请求前关闭连接，常见于畸形报文、TLS 未握手或端口不是 HTTP；先用 `curl -v` 与 `openssl s_client -connect` 分离协议层。
- `curl: (55) Send failure` 或 `curl: (56) Recv failure`：连接被重置或代理提前关闭，降低并发、检查 MTU/代理超时后再重试。

## 对应检测观测

- Web 访问日志：请求行中的方法、路径（含 `..`、重复斜杠）、HTTP 版本与状态码；`OPTIONS *`、HTTP/1.0 和异常路径适合做基线对比。
- 代理/WAF/NDR：重复 `Content-Length`、`Transfer-Encoding` 与 `Content-Length` 并存、obs-fold、异常头顺序；Suricata 可用 `http.request_header` 等请求头缓冲，Zeek `http` 日志通常只保留规范化后的 `method`/`uri`/`host`，重复头可能被合并，不能只看 Zeek。
- 客户端侧：`--trace-ascii` 与 `openssl s_client` 输出用于证明实际发送内容；服务端访问日志用于证明实际接收内容，两者分开保存。
- 检测规则与盲区见 [Suricata流量检测](../../检测响应/Suricata流量检测/README.md) 与 [威胁狩猎](../../检测响应/威胁狩猎/README.md)；HTTP 消息定界与请求走私的机制见 [HTTP协议](../HTTP协议/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 Ubuntu 24.04.4 LTS（WSL2）的 `127.0.0.1` 原始套接字靶场核对，curl 8.5.0、OpenBSD netcat 1.226、OpenSSL 3.0.13；原始输出与靶场脚本只在本地保存，不提交。
- 参数释义以 `curl --help all`、`man curl`、`man nc`、`man s_client` 为准；HTTP 消息体长度与传输编码见 RFC 9112 §6–§7，HTTP 语义见 RFC 9110。
- 未复制上游源码或文档；本文只登记官方文档与规范链接。
