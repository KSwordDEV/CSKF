# CORS 与跨源配置

适用系统与版本：curl 8.x ｜ 权限与前提：仅对授权自有站点发送带 `Origin` 的只读请求与预检请求，不携带真实凭据；`<HOST>`、`<API_PATH>`、`<OTHER_ORIGIN>`、`<TRUSTED_ORIGIN>`、`<COOKIE_JAR>` 为占位符 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-WEB-09`；机制解释见 [CORS与跨域消息](../Web安全/CORS与跨域消息/README.md)、[CORS测试命令卡](../Web安全/操作命令卡/CORS测试.md) 与 [CORS Security 速查](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/CORS_Security_Cheat_Sheet.md)。

## 适用系统与版本

- curl 8.x：`-H 'Origin: ...'` 模拟跨源简单请求；`-X OPTIONS` 加 `Access-Control-Request-Method` 与 `Access-Control-Request-Headers` 模拟预检。
- 占位符 `<OTHER_ORIGIN>` 为非信任源（合成值，如 `https://untrusted.example`），`<TRUSTED_ORIGIN>` 为已登记白名单源（合成值，如 `https://app.example`）；示例域名仅用于文档说明，不指向真实资产。
- 检查凭据场景时 `<COOKIE_JAR>` 仅含授权测试会话，不写真实 Cookie 值。

## 权限与前提

- 目标为授权自有接口；分别检查简单跨源 GET、预检 OPTIONS、带凭据请求三种路径。
- 网关与应用可能同时追加 `Access-Control-Allow-Origin`，需对比直连后端与经网关访问的结果，判断是否发生覆盖或重复。
- 浏览器同源策略与 curl 不同：curl 只显示响应头，不执行浏览器的拦截判定，需按 CORS 规则人工判读。

## 完整命令

非信任源简单请求与预检：

```bash
# 非信任源的简单 GET：期望不返回 Access-Control-Allow-Origin
curl -sS -D - -o /dev/null --max-time <TIMEOUT> \
  -H 'Origin: https://<OTHER_ORIGIN>' \
  https://<HOST>/<API_PATH> \
  | grep -iE '^(HTTP/|access-control-|vary:|content-type:)'

# 预检请求：核对允许的方法、请求头与缓存时长
curl -sS -D - -o /dev/null -X OPTIONS --max-time <TIMEOUT> \
  -H 'Origin: https://<OTHER_ORIGIN>' \
  -H 'Access-Control-Request-Method: POST' \
  -H 'Access-Control-Request-Headers: authorization,content-type' \
  https://<HOST>/<API_PATH> \
  | grep -iE '^(HTTP/|access-control-|vary:)'
```

白名单源与凭据场景：

```bash
# 受信任源 + 测试会话：核对精确 Origin、Allow-Credentials 与 Vary: Origin
curl -sS -D - -o /dev/null --max-time <TIMEOUT> \
  -H 'Origin: https://<TRUSTED_ORIGIN>' -b <COOKIE_JAR> \
  https://<HOST>/<API_PATH> \
  | grep -iE '^(HTTP/|access-control-|vary:)'

# 网关覆盖核对：直连后端 IP 并指定 Host 头，与经网关响应头比较
curl -sS -D - -o /dev/null --max-time <TIMEOUT> \
  -H 'Host: <HOST>' -H 'Origin: https://<TRUSTED_ORIGIN>' \
  "https://<BACKEND_IP>:<BACKEND_PORT>/<API_PATH>" \
  | grep -iE '^(HTTP/|access-control-|vary:|server:)'
```

`grep -iE` 筛选 `Access-Control-*` 与 `Vary`；`-X OPTIONS` 与 `Access-Control-Request-*` 组成预检；`-H 'Host: <HOST>'` 用于直连后端时保持虚拟主机名。直连后端需网络可达且有授权，否则跳过该条并记「网关覆盖未核对」。

## 预期输出或字段样例

```text
# 非信任源
HTTP/2 403
（无 Access-Control-Allow-Origin）

# 受信任源 + 凭据
HTTP/2 200
Access-Control-Allow-Origin: https://<TRUSTED_ORIGIN>
Access-Control-Allow-Credentials: true
Vary: Origin

# 预检（受信任源）
HTTP/2 204
Access-Control-Allow-Origin: https://<TRUSTED_ORIGIN>
Access-Control-Allow-Methods: GET, POST, OPTIONS
Access-Control-Allow-Headers: authorization,content-type
Access-Control-Max-Age: 600
Vary: Origin
```

判读基线：仅登记白名单源出现在 `Access-Control-Allow-Origin`，且不使用通配符 `*` 反射任意源；带凭据响应同时满足精确 Origin、`Access-Control-Allow-Credentials: true` 与 `Vary: Origin`；`Access-Control-Allow-Methods`/`Headers` 与 `Access-Control-Max-Age` 在授权范围内；预检缓存时长不过长；经网关与直连后端不出现重复或相互覆盖的 `Access-Control-*` 头。

## 失败或空结果判据

- 非信任源也无任何 `Access-Control-*` 头：接口仅允许同源访问，通常符合预期；同时确认不存在默认反射 `Origin` 的网关规则。
- `Access-Control-Allow-Origin: *` 与 `Access-Control-Allow-Credentials: true` 同时出现：浏览器会拒绝该组合，属于配置错误；若改为反射请求 `Origin` 则构成凭据跨源风险，需重点核对。
- 预检返回 `405`/`404`：网关或应用未处理 OPTIONS，浏览器将无法发起需要预检的跨源请求，需核对网关与后端配置。
- 响应中出现多行 `Access-Control-Allow-Origin`：通常由应用与网关重复追加导致，浏览器按多值处理会拒绝，需检查合并策略。
- 缺少 `Vary: Origin` 且响应经 CDN 缓存：存在跨源响应被缓存并复用到其他源的风险，需核对缓存键与 `Vary` 配置。
- 直连 `<BACKEND_IP>` 连接失败：按授权范围跳过网关覆盖对比，不把失败记为「网关未覆盖」。

## 对应事件与日志字段

- Web 服务器访问日志 `<LOG_PATH>`：`request_method`、`uri`、`status`、`http_origin`、`http_access_control_request_method`、`http_access_control_request_headers`、`request_id`。
- 网关/CDN 日志 `<LOG_PATH>`：`route`、`upstream_addr`、`status`、`request.headers.origin`、`response.headers.access-control-allow-origin`、`cache_status`、`request_id`。
- 数值 `<EVENT_ID>` 不适用；写卡时核对网关日志字段名称。

## 来源与许可

来源：项目补写，对照库内 [CORS Security Cheat Sheet](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/CORS_Security_Cheat_Sheet.md)（OWASP Cheat Sheet Series，CC BY-SA 4.0）、[CORS与跨域消息](../Web安全/CORS与跨域消息/README.md) 与 [CORS测试](../Web安全/操作命令卡/CORS测试.md) 及 curl 官方文档；工具版本写卡时核对；取得时间 2026-12-24；许可：原创补写部分 MIT，引用 OWASP 内容按 CC BY-SA 4.0，工具文档按原许可；适用条件：仅对授权自有接口发送合成 `Origin` 与测试会话，不携带真实用户凭据。

证据状态：文档核对
