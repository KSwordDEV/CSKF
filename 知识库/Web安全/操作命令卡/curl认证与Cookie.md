# curl 认证与 Cookie（R-WEB-02）

- 服务：HTTP Web 应用（Basic、Bearer 与 Cookie 会话认证） ｜ 端口：HTTP `<PORT>` ｜ 动作：验证 Basic/Bearer 认证，保存并复用 Cookie 会话 ｜ 工具：`curl` ｜ 适用系统与版本：curl 8.x；核对 curl 8.22.0（Kali Rolling 2026.3） ｜ 前提：目标使用 HTTP Basic、Bearer 或 Cookie 会话认证 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<PATH>`、`<USER>`、`<PASS>`、`<TOKEN>`、`<COOKIEFILE>`、`<FILE>` ｜ 证据状态：靶场实测

## Basic 认证成功与失败

`curl -sS -i -u <USER>:<PASS> --max-time 10 http://<TARGET_IP>:<PORT>/<PATH>`
条件：目标使用 HTTP Basic 认证且已取得测试凭据时使用；只在 HTTPS 或授权靶场内发送，避免口令明文过网。
作用：-u 生成 `Authorization: Basic base64(<USER>:<PASS>)`；-i 查看状态码与响应头。

成功响应为 `HTTP/1.1 200 OK` 与受保护正文；凭据错误时为 `HTTP/1.1 401 UNAUTHORIZED`，并带 `WWW-Authenticate: Basic realm="..."`，可据此确认认证方式为 Basic。

## Cookie 会话保存与复用

`curl -sS -i -c <COOKIEFILE> -b <COOKIEFILE> --max-time 10 http://<TARGET_IP>:<PORT>/<PATH>`
条件：需要保存服务端 `Set-Cookie` 并在后续请求回传会话时使用。
作用：-c 把响应 `Set-Cookie` 写入文件，-b 从文件回传 Cookie。

注意：若所访问的路由不返回 `Set-Cookie`，`<COOKIEFILE>` 为空壳；要验证会话复用，先访问会种 Cookie 的登录接口，再用 `-b <COOKIEFILE>` 访问受保护页。`-i` 输出中不要把含真实凭据或会话值的请求/响应头贴进公开文档。

## Bearer 头

`curl -sS -i -H 'Authorization: Bearer <TOKEN>' --max-time 10 http://<TARGET_IP>:<PORT>/<PATH>`
条件：接口使用 Bearer Token 认证时使用；Token 来自登录响应或配置，不写入命令历史时可改用 `-H @<FILE>`。
作用：-H 添加自定义请求头；-i 查看响应状态码与正文。

## 预期输出与失败分支

- 401 带 `WWW-Authenticate`：认证缺失或错误，核对凭据来源与认证方式。
- 403 且无 `WWW-Authenticate`：已认证但无权限，转看 [对象权限](../对象权限/README.md) 与路径枚举。
- 200 但正文是登录页：服务端未执行鉴权而是前端重定向，检查响应正文与 Cookie。
- 同一来源 IP 反复出现 401：应用访问日志中的认证失败计数；Basic 认证失败记录在反向代理层。

## 对应检测观测

- 同一 IP 反复 401：应用访问日志中的认证失败计数；Basic 认证失败记录在反向代理层。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 curl 8.22.0（Kali Rolling 2026.3）与授权靶场核对；参数以 `curl --help` 与 man 为准，curl 为 MIT/类似许可（以仓库为准）。
