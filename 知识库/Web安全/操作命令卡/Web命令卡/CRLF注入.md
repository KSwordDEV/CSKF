# CRLF 注入与响应拆分测试（R-WEB-52）

- 服务：HTTP 服务 ｜ 端口：`<PORT>` ｜ 动作：测试响应头 CRLF 注入、双重编码与框架拒绝行为 ｜ 工具：`curl` ｜ 适用系统与版本：curl 8.22.0（Linux）；目标覆盖原始 HTTP 服务与 Flask/Werkzeug ｜ 前提：获得授权；参数被拼入响应头且未过滤 CR/LF 时使用 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PATH>`、`<PARAM>`、`<VALUE>` ｜ 证据状态：靶场实测

## 原始响应头注入与编码观察

`curl -sS -D - -o /dev/null 'http://<TARGET_IP>:<PORT>/<PATH>?<PARAM>=<VALUE>%0d%0aX-Injected:%20yes'`
条件：怀疑参数被拼入响应头、需要验证是否可注入新响应头时使用。
作用：`-D -` 只输出响应头；URL 编码的 `%0d%0a` 若被解码后写入响应头，会出现独立的 `X-Injected: yes` 头。
`curl -sS -D - 'http://<TARGET_IP>:<PORT>/<PATH>?<PARAM>=<VALUE>%250d%250aX-Injected:%20yes'`
条件：需要判断是否只做了一次 URL 解码（双编码是否保留为字面量）时使用。
作用：双重编码发送 `%250d%250a`，若服务端只解码一次，注入文本保留在头部值中而不会拆分响应头。

## 框架拒绝行为

`curl -sS -i 'http://<TARGET_IP>:<PORT>/<PATH>?<PARAM>=<VALUE>%0d%0aX-Injected:%20yes'`
条件：需要确认 Web 框架/服务器是否拒绝含 CR/LF 的响应头时使用。
作用：`-i` 显示状态行、响应头与正文；Werkzeug 在设置含换行的头时抛出 `ValueError` 并返回 `500` 与 `header_rejected=ValueError`（实验端点实现）。

## 预期输出与失败分支

- 原始服务返回 `HTTP/1.0 200 OK`，响应头可见 `X-Echo: abc` 后跟注入的 `X-Injected: yes` 独立头，响应体为 `ok`；这证明响应拆分成立。
- 双重编码时响应头为单行 `X-Echo: abc%0d%0aX-Injected: yes`，没有拆分出新头，说明只解码一次或未在头解析前解码。
- Flask/Werkzeug 对同一载荷返回 `HTTP/1.1 500 INTERNAL SERVER ERROR` 与正文 `header_rejected=ValueError`，说明框架在设置头时拒绝换行；不同框架/版本可能改为 400 或静默清理。
- 若参数没有真正进入响应头，注入文本只出现在正文或 URL 日志中；代理/WAF 也可能提前规范化 `%0d%0a`。应使用 `-D -` 单独核对响应头，避免把正文回显误判为头注入。

## 对应检测观测

- 响应头中出现非预期头名、重复 `X-Echo` 附近的多余头，或应用返回 500 且日志含响应头设置的 `ValueError`。
- 访问日志与 WAF 日志中的 `%0d%0a`、`%250d%250a`、CR/LF 字符和 `X-Injected` 类关键字；反向代理可能记录原始 URI 并在解码后记录。
- 与 [HTTP协议](../../HTTP协议/README.md) 和 [代理与请求解析](../../代理与请求解析/README.md) 结合，区分请求行拆分、响应头拆分与缓存投毒链路。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 curl 8.22.0（Kali GNU/Linux Rolling，WSL2）的本地授权靶场对原始 HTTP 回显服务与 Flask/Werkzeug 端点实测；curl 使用 curl 许可证，Flask/Werkzeug 为 BSD-3-Clause（以各自仓库为准）。
