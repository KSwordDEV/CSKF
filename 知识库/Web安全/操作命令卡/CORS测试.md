# CORS 测试（R-WEB-51）

- 适用系统与版本：实测 curl 8.22.0（Kali Rolling 2026.3）。
- 前提：目标返回 CORS 头；仅在授权范围测试。
- 占位符：`<TARGET_IP>`、`<TARGET_PORT>`、`<ATTACK_ORIGIN>`。
- 证据状态：靶场实测（`raw/run1.txt` 的 `curl_cors` 段）。

## Origin 回显与凭据组合

```bash
# -H Origin 发送任意来源；观察 Access-Control-Allow-Origin 是否回显该来源，以及 Allow-Credentials 是否为 true
curl -sS -i -H 'Origin: <ATTACK_ORIGIN>' --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/cors
```

实测输出（`Origin: http://evil.example`）：

```text
HTTP/1.1 200 OK
Content-Type: text/html; charset=utf-8
Content-Length: 8
Access-Control-Allow-Origin: http://evil.example
Access-Control-Allow-Credentials: true

cors ok
```

判读：`Access-Control-Allow-Origin` 直接回显任意 Origin，且 `Allow-Credentials: true`，说明带 Cookie 的跨站请求可能被浏览器接受（实际利用还需接口返回敏感数据且 Cookie 满足 SameSite 条件）。若只回显但 `Allow-Credentials` 不出现，只能做无需凭据的读取。

## null 源与其他变体

```bash
# Origin: null 来自 sandbox iframe/data URL；部分服务端会错误地放行
curl -sS -i -H 'Origin: null' --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/cors
```

若服务端配置白名单，用白名单内来源的前缀/后缀变体（`evil-target.com` 等）验证是否做精确匹配，仅在授权范围。

## 预检请求

```bash
# 发送 OPTIONS 预检，查看是否允许自定义头/方法
curl -sS -i -X OPTIONS -H 'Origin: <ATTACK_ORIGIN>' -H 'Access-Control-Request-Method: GET' -H 'Access-Control-Request-Headers: authorization' --max-time 10 http://<TARGET_IP>:<TARGET_PORT>/cors
```

实测该靶场对 OPTIONS 返回 `Allow: OPTIONS, GET, HEAD`，未返回 `Access-Control-Allow-Headers`，说明自定义头预检可能被浏览器拒绝。

## 失败输出与下一分支

- 不返回 `Access-Control-Allow-Origin`：非 CORS 接口或来源不在白名单，无需继续。
- 回显但无 `Allow-Credentials`：低风险配置错误，记录即可。
- 带凭据可读：验证接口是否返回会话相关数据，评估影响并记录证据。

## 对应检测观测

- 异常 Origin 头的跨域请求；见 [CORS与跨域消息](../CORS与跨域消息/README.md)。

## 来源与许可

- curl 8.22.0 实测。
