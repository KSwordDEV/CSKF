# HTTP 方法枚举（R-WEB-23）

- 适用系统与版本：实测 curl 8.22.0（Kali Rolling 2026.3）；目标 Werkzeug 3.1.9。
- 前提：可访问目标 URL；授权范围内执行。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<PATH>`。
- 证据状态：靶场实测（`raw/run4.txt` 的 `curl_options`、`curl_trace`、`curl_put` 段）。

## OPTIONS 获取允许方法

```bash
# -X OPTIONS 请求方法清单；-i 打印响应头，重点看 Allow
curl -sS -i -X OPTIONS --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/
```

实测输出：

```text
HTTP/1.1 200 OK
Allow: OPTIONS, GET, HEAD
Content-Length: 0
```

判读：`Allow` 头列出该路由实际接受的方法；没有 `Content-Length` 正文。Werkzeug/Flask 对未显式定义 OPTIONS 的路由自动返回 200 + `Allow`。

## TRACE 与 PUT

```bash
# -X TRACE 验证服务端是否回显请求（XST 历史风险）；-X PUT 验证写方法是否被允许
curl -sS -i -X TRACE --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/
curl -sS -i -X PUT --data test --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/
```

实测两者均返回：

```text
HTTP/1.1 405 METHOD NOT ALLOWED
Allow: OPTIONS, GET, HEAD
Content-Type: text/html; charset=utf-8
Content-Length: 153
```

判读：405 且响应带 `Allow` 表示路由存在但不接受该方法；这与 404 不同，可用于确认路径存在。TRACE/PUT 返回 200 才需要进一步验证是否造成影响。

## 失败输出与下一分支

- OPTIONS 返回 403/405：可能被前置代理拦截，仍用 `curl -i` 观察是否有 `Allow`。
- `Allow` 中出现 `PUT`/`DELETE`/`TRACE`：在授权范围内验证是否允许匿名写/回显，再判断影响。
- 任意方法返回 200 但正文为错误页：结合 [手工指纹.md](手工指纹.md) 识别统一错误页。

## 对应检测观测

- 访问日志中的 `OPTIONS`/`TRACE`/`PUT` 请求；WAF/IDS 对 `TRACE`、`PUT` 有常见规则。

## 来源与许可

- curl 8.22.0 实测；Werkzeug 路由默认行为见 [HTTP协议](../HTTP协议/README.md)。
