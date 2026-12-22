# HTTP 方法枚举（R-WEB-23）

- 服务：HTTP Web 应用（路由方法处理） ｜ 端口：HTTP `<PORT>` ｜ 动作：枚举允许的 HTTP 方法，探测 TRACE/PUT 等回显与写方法 ｜ 工具：`curl` ｜ 适用系统与版本：curl 8.x；核对 curl 8.22.0（Kali Rolling 2026.3）；目标 Werkzeug 3.1.x / Flask ｜ 前提：可访问目标 URL；仅在授权范围执行 ｜ 占位符：`<TARGET_IP>`、`<PORT>` ｜ 证据状态：靶场实测

## OPTIONS 获取允许方法

`curl -sS -i -X OPTIONS --max-time 10 http://<TARGET_IP>:<PORT>/`
条件：需要获取某路由允许的方法清单时使用。
作用：-X OPTIONS 发送 OPTIONS 请求，-i 打印响应头，重点看 `Allow`。

典型响应为 `HTTP/1.1 200 OK`，带 `Allow: OPTIONS, GET, HEAD` 与 `Content-Length: 0`。

判读：`Allow` 头列出该路由实际接受的方法；没有正文。Werkzeug/Flask 对未显式定义 OPTIONS 的路由自动返回 200 + `Allow`。

## TRACE 与 PUT

`curl -sS -i -X TRACE --max-time 10 http://<TARGET_IP>:<PORT>/`
条件：验证服务端是否回显请求（XST 历史风险）时使用。
作用：-X TRACE 发送 TRACE 请求，若响应回显请求行/请求头则需进一步评估影响。

`curl -sS -i -X PUT --data test --max-time 10 http://<TARGET_IP>:<PORT>/`
条件：确认写方法是否被路由接受时使用。
作用：-X PUT 指定方法，--data 提供请求体，观察状态码与 `Allow`。

典型拒绝响应为 `HTTP/1.1 405 METHOD NOT ALLOWED`，并带 `Allow: OPTIONS, GET, HEAD`。

判读：405 且响应带 `Allow` 表示路由存在但不接受该方法；这与 404 不同，可用于确认路径存在。TRACE/PUT 返回 200 才需要进一步验证是否造成影响。

## 预期输出与失败分支

- OPTIONS 返回 403/405：可能被前置代理拦截，仍用 `curl -i` 观察是否有 `Allow`。
- `Allow` 中出现 `PUT`/`DELETE`/`TRACE`：在授权范围内验证是否允许匿名写或回显，再判断影响。
- 任意方法返回 200 但正文为错误页：结合 [手工指纹.md](手工指纹.md) 识别统一错误页。

## 对应检测观测

- 访问日志中的 `OPTIONS`/`TRACE`/`PUT` 请求；WAF/IDS 对 `TRACE`、`PUT` 有常见规则。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 curl 8.22.0（Kali Rolling 2026.3）与授权靶场核对；Werkzeug 路由默认行为见 [HTTP协议](../HTTP协议/README.md)。
