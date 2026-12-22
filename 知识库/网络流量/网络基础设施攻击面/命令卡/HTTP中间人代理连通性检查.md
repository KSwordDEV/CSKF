# HTTP 中间人代理连通性检查（R-NET-02）

- 服务：HTTP/HTTPS 中间人代理（mitmproxy）
- 端口：代理监听端口（如 `<PROXY_PORT>`）
- 动作：验证明文 HTTP 转发、HTTPS 拦截与自签上游的失败分支
- 工具：`mitmdump`、`curl`、`ss`
- 适用系统与版本：mitmproxy 12.x；靶场实测 12.2.3
- 前提：本机可运行 mitmdump；仅对授权目标做代理测试
- 占位符：`<PROXY_HOST>`、`<PROXY_PORT>`、`<TARGET_IP>`、`<PORT>`、`<TLS_PORT>`
- 证据状态：靶场实测

## 启动监听

```bash
mitmdump -p <PROXY_PORT> --mode regular
```
条件：需要在本地启动普通 HTTP 代理（支持 CONNECT 与 HTTPS 拦截）时使用。
作用：-p 指定监听端口，--mode regular 以显式 HTTP 代理模式运行（而非透明模式）。

```bash
ss -ltnp | grep <PROXY_PORT>
```
条件：确认代理进程监听 IPv4/IPv6 端口时使用。
作用：-l 仅监听，-t TCP，-n 数字，-p 显示进程，grep 过滤端口。

## HTTP 与 HTTPS 请求

```bash
curl -x http://<PROXY_HOST>:<PROXY_PORT> http://<TARGET_IP>:<PORT>/
```
条件：验证明文 HTTP 是否能经代理到达目标时使用。
作用：-x 指定 HTTP 代理地址，其余为常规 URL 请求。

```bash
curl -k -x http://<PROXY_HOST>:<PROXY_PORT> --proxy-insecure https://<TARGET_IP>:<TLS_PORT>/ -o /dev/null -w '%{http_code}\n'
```
条件：测试 HTTPS 经中间人代理、且跳过客户端与代理侧的证书校验时使用。
作用：-k 忽略目标/中间人证书校验，--proxy-insecure 忽略 HTTPS 代理证书校验，-o /dev/null 丢弃正文，-w 输出 HTTP 状态码。

```bash
curl -x http://<PROXY_HOST>:<PROXY_PORT> https://<TARGET_IP>:<TLS_PORT>/ -o /dev/null -w '%{http_code}\n'
```
条件：验证客户端不信任 mitmproxy CA 时的失败行为。
作用：-x 指定代理，不提供 --cacert/-k，-o 与 -w 只输出状态码。

```bash
curl --cacert mitmproxy-ca-cert.pem -x http://<PROXY_HOST>:<PROXY_PORT> https://<TARGET_IP>:<TLS_PORT>/ -o /dev/null -w '%{http_code}\n'
```
条件：已导出 mitmproxy CA 证书，需验证信任 CA 后客户端侧的连接行为。
作用：--cacert 指定 mitmproxy CA 证书作为信任根，其余同代理请求。

## 预期输出与失败分支

- 明文 HTTP：返回目标正文（如 `200` 内容）；代理不处理 TLS。
- HTTPS 且上游自签不被 mitmproxy 信任：客户端拿到 `HTTP 502`；mitmproxy 日志出现 `Server TLS handshake failed. Certificate verify failed: self-signed certificate` 与 `GET https://... HTTP/2.0`。
- 客户端不信任 MITM CA：curl 状态码 `HTTP 000`（TLS 校验失败）；信任 CA 后仍可能因上游失败得到 502。
- 端口被占用：`Address already in use`；防火墙拦截：连接超时或拒绝。
- 代理日志会记录请求方法、URL 与上游握手错误，可按需保存供排障。

## 对应检测观测

- 代理进程监听与网络连接异常；TLS 握手失败与证书指纹突变。
- 中间人 CA 在终端被信任、异常 HTTPS 出站，见 [C2 流量与协议特征检测映射](../../控制通道与远程任务/C2流量与协议特征/检测映射.md)。
- 证书错误/代理连接日志，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 mitmproxy 12.2.3 与 curl 8.22.0 靶场实测及 `mitmdump --help`。
