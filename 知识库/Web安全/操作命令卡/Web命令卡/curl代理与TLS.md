# curl 代理、DNS 与 TLS 测试（R-WEB-04）

- 服务：HTTP/HTTPS 服务 ｜ 端口：`<PORT>` 或 `<TLS_PORT>` ｜ 动作：固定域名解析、代理请求、协议版本固定、限速超时与 TLS 证书核对 ｜ 工具：`curl` ｜ 适用系统与版本：curl 8.22.0（Linux；8.x 参数基本一致） ｜ 前提：获得目标授权；本地解析、代理与 TLS 端点为自建隔离实验环境 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<TLS_PORT>`、`<HOST>`、`<PROXY_IP>`、`<PROXY_PORT>`、`<PATH>`、`<CA_FILE>`、`<OUTPUT_FILE>` ｜ 证据状态：靶场实测

## 固定解析与协议版本

`curl -sS --resolve <HOST>:<PORT>:<TARGET_IP> http://<HOST>:<PORT>/`
条件：目标按域名做虚拟主机或需要绕过本地 DNS 时使用。
作用：把指定域名与端口固定解析到目标地址，发出的请求中 Host 仍为 `<HOST>`。
`curl -sS --http1.0 http://<TARGET_IP>:<PORT>/<PATH>`
条件：需要观察服务端对 HTTP/1.0 请求的响应差异时使用。
作用：强制使用 HTTP/1.0 发送请求，原始 HTTP 回显端点会显示请求行版本为 `HTTP/1.0`。

## 代理与限速

`curl -sS --proxy http://<PROXY_IP>:<PROXY_PORT> http://<HOST>/<PATH>`
条件：通过 HTTP 代理调试请求行形式或验证代理转发行为时使用。
作用：请求行变为绝对 URL 形式（如 `GET http://<HOST>/<PATH> HTTP/1.1`），可由代理或回显服务确认。
`curl -sS --limit-rate 1k --max-time 1 http://<TARGET_IP>:<PORT>/<PATH> -o <OUTPUT_FILE>`
条件：需要验证限速、观察超时分支或避免大响应占满本地存储时使用。
作用：限速 1 KiB/s 且 1 秒超时；响应体较大时 curl 以退出码 28 中断，并保留已下载的部分字节。

## TLS 校验

`curl -k -sS https://<TARGET_IP>:<TLS_PORT>/`
条件：目标为自签证书的实验 HTTPS 服务、且已确认无需校验证书时使用。
作用：跳过证书链与主机名校验，只验证 TLS 握手和 HTTP 响应。
`curl --cacert <CA_FILE> --resolve <HOST>:<TLS_PORT>:<TARGET_IP> https://<HOST>:<TLS_PORT>/`
条件：已有自签证书的 CA 文件、需要在保持证书与主机名校验的同时测试 HTTPS 时使用。
作用：指定信任的 CA 并固定域名解析，使 `--resolve` 后的 SNI 与证书主机名匹配。

## 预期输出与失败分支

- `--resolve` 成功时返回业务响应（如本地实验根路径返回 200 与根页面正文）；回显端点显示 Host 为指定域名而目标连接指向 `<TARGET_IP>`。
- `--http1.0` 的回显 JSON 中 `version` 为 `HTTP/1.0`；代理请求的回显 `requestline` 为绝对 URL 形式，并可见 `Proxy-Connection` 等代理头。
- 限速分支返回 `curl: (28) Operation timed out after 1002 milliseconds with ... bytes received`，退出码 28，`<OUTPUT_FILE>` 中保留部分正文。
- HTTPS 访问自签证书服务时，不加 `-k` 或 `--cacert` 会报 `curl: (60) SSL certificate problem: self-signed certificate`；对明文 HTTP 端口发起 HTTPS 请求可见 `curl: (56) Recv failure: Connection reset by peer` 或协议版本错误。
- 代理不可达时返回 `curl: (7) Failed to connect to <PROXY_IP> port <PROXY_PORT>`；域名与证书不匹配时返回证书主机名校验错误，需核对 `<HOST>` 与 `--resolve` 参数。

## 对应检测观测

- 访问日志中 `User-Agent: curl/8.22.0`、HTTP/1.0 请求、短时间超时中断及对同一路径的重复请求；代理日志中出现绝对 URI 请求行和 `Proxy-Connection`。
- 目标日志出现 `Host` 与连接目标 IP 不一致（`--resolve` 或伪造 Host 特征），或 TLS 握手 SNI 与证书校验失败记录；WAF/代理日志可关联 `--limit-rate` 导致的慢速读取。
- 对同一地址频繁切换协议与证书校验方式可能是资产识别或 TLS 探测，见 [TLS与证书：mbedTLS握手与证书校验边界](../../TLS与证书/mbedTLS握手与证书校验边界/README.md) 与 [代理与请求解析](../../代理与请求解析/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 curl 8.22.0（Kali GNU/Linux Rolling，WSL2）的本地授权靶场实测，参数释义以 `curl --help` 为准；curl 使用 curl 许可证（以仓库为准）。
