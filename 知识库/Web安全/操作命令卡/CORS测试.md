# CORS 测试（R-WEB-51）

- 服务：HTTP Web 应用（CORS 跨域接口） ｜ 端口：HTTP `<PORT>` ｜ 动作：探测 CORS 响应头回显、凭据组合与 OPTIONS 预检 ｜ 工具：`curl` ｜ 适用系统与版本：curl 8.x；核对 curl 8.22.0（Kali Rolling 2026.3） ｜ 前提：目标接口返回 CORS 响应头；仅在授权范围测试 ｜ 占位符：`<TARGET_IP>`、`<PORT>`、`<ATTACK_ORIGIN>` ｜ 证据状态：靶场实测

## Origin 回显与凭据组合

`curl -sS -i -H 'Origin: <ATTACK_ORIGIN>' --max-time 10 http://<TARGET_IP>:<PORT>/cors`
条件：需要确认接口是否原样回显任意 Origin、以及是否允许携带凭据时使用。
作用：-H 发送指定 Origin 请求头，-i 打印响应头；观察 `Access-Control-Allow-Origin` 是否回显该来源，以及 `Access-Control-Allow-Credentials` 是否为 `true`。

典型响应为 `HTTP/1.1 200 OK`，携带 `Access-Control-Allow-Origin: <ATTACK_ORIGIN>` 与 `Access-Control-Allow-Credentials: true`。

判读：`Access-Control-Allow-Origin` 直接回显任意 Origin 且 `Access-Control-Allow-Credentials: true`，说明带 Cookie 的跨站请求可能被浏览器接受（实际利用还需接口返回敏感数据且 Cookie 满足 `SameSite` 等条件）。若只回显但 `Access-Control-Allow-Credentials` 不出现，只能做无需凭据的读取。

## null 源与其他变体

`curl -sS -i -H 'Origin: null' --max-time 10 http://<TARGET_IP>:<PORT>/cors`
条件：验证 `null` 源（sandbox iframe、data URL 等）是否被错误放行时使用。
作用：-H 以 `Origin: null` 发起请求，若回显 `Access-Control-Allow-Origin: null` 且允许凭据，说明来源校验缺失。

若服务端配置白名单，用白名单内来源的前缀/后缀变体（把受信域嵌在子域或前缀位置，如 `受信域.evil.tld`、`evil-受信域`）验证是否做精确匹配，仅在授权范围。

## 预检请求

`curl -sS -i -X OPTIONS -H 'Origin: <ATTACK_ORIGIN>' -H 'Access-Control-Request-Method: GET' -H 'Access-Control-Request-Headers: authorization' --max-time 10 http://<TARGET_IP>:<PORT>/cors`
条件：需要确认浏览器预检是否允许自定义头或非简单方法时使用。
作用：-X OPTIONS 模拟预检，`Access-Control-Request-Method`/`Access-Control-Request-Headers` 声明待验证的方法与头，看响应是否返回对应的 `Access-Control-Allow-Methods`/`Access-Control-Allow-Headers`。

若响应只带 `Allow: OPTIONS, GET, HEAD` 而未返回 `Access-Control-Allow-Headers`，说明自定义头预检会被浏览器拒绝。

## 预期输出与失败分支

- 不返回 `Access-Control-Allow-Origin`：非 CORS 接口或来源不在白名单，无需继续。
- 回显 `Access-Control-Allow-Origin` 但无 `Access-Control-Allow-Credentials: true`：仅可无凭据读取，属低风险配置错误，记录即可。
- 回显且允许凭据：再验证接口是否返回会话相关数据，评估影响并记录证据。
- 预检未返回 `Access-Control-Allow-Headers`/`Access-Control-Allow-Methods`：浏览器会拒绝该自定义头或方法，按响应实际值记录。
- 返回 403/405：可能被前置代理拦截，结合原始响应头判断。

## 对应检测观测

- 异常 `Origin` 头（外部来源、`null`）的跨域请求与预检 `OPTIONS`；见 [CORS与跨域消息](../CORS与跨域消息/README.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令在 curl 8.22.0（Kali Rolling 2026.3）与授权靶场核对，参数以 `curl --help`、man 为准；curl 为 MIT/类似许可（以仓库为准）。
