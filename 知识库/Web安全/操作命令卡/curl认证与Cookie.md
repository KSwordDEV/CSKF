# curl 认证与 Cookie（R-WEB-02）

- 适用系统与版本：实测 curl 8.22.0（Kali Rolling 2026.3）。
- 前提：目标使用 HTTP Basic 或 Cookie 会话认证。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<PATH>`、`<USER>`、`<PASS>`、`<COOKIEFILE>`。
- 证据状态：靶场实测（`raw/run1.txt`，靶场 `/admin` Basic 为 `admin:lab-pass`，失败返回 401）。

## Basic 认证成功与失败

```bash
# -u 生成 Authorization: Basic base64(<USER>:<PASS>)；只在 HTTPS 或授权靶场内使用，避免密码明文过网络
curl -sS -i -u <USER>:<PASS> --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/<PATH>
```

实测成功输出：

```text
HTTP/1.1 200 OK
Content-Type: text/html; charset=utf-8
Content-Length: 14

welcome admin
```

实测失败输出：

```text
HTTP/1.1 401 UNAUTHORIZED
Content-Type: text/plain; charset=utf-8
Content-Length: 13
WWW-Authenticate: Basic realm="lab"

Unauthorized
```

判读：失败时响应带 `WWW-Authenticate: Basic realm="..."`，可以确认认证方式为 Basic；`-i` 里不要把含真实凭据的请求头贴进公开文档。

## Cookie 会话保存与复用

```bash
# -c 把响应 Set-Cookie 写入文件；-b 从文件回传 Cookie；先让服务端种 Cookie 再用会话访问
curl -sS -i -c <COOKIEFILE> -b <COOKIEFILE> --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/<PATH>
```

实测输出（靶场 `/headers`）：

```text
HTTP/1.1 200 OK
Content-Length: 11
X-Cache: HIT
Cache-Control: public, max-age=60

headers ok
```

注意：实测该路由没有 `Set-Cookie`，`cookies.txt` 仍为空壳；要验证会话复用，先访问会种 Cookie 的登录接口再带 `-b` 访问受保护页。

## Bearer 头

```bash
# -H 自定义请求头；值来自登录响应或配置，不写进命令历史可改用 curl -H @file
curl -sS -i -H 'Authorization: Bearer <TOKEN>' --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/<PATH>
```

## 401/403 判别与下一分支

- 401 带 `WWW-Authenticate`：认证缺失或错误，核对凭据来源与认证方式。
- 403 且无 `WWW-Authenticate`：已认证但无权限，转看 [对象权限](../对象权限/README.md) 与路径枚举。
- 200 但正文是登录页：服务端未执行鉴权而是前端重定向，检查响应正文与 Cookie。

## 对应检测观测

- 同一 IP 反复 401：应用访问日志中的认证失败计数；Basic 认证失败记录在反向代理层。

## 来源与许可

- curl 官方帮助与实测输出；靶场为用户提供的本地授权环境。
