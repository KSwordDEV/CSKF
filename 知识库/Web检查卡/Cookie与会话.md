# Cookie 属性与会话配置

适用系统与版本：curl 8.x、Python 3.9+（`http.cookies`）、PowerShell 7（可选） ｜ 权限与前提：对授权测试账号与自有站点执行只读或登录流程检查；登录口令由交互输入或凭据管理器注入，不写入命令与历史 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-WEB-02`；机制解释见 [Cookie与会话](../Web安全/Cookie与会话/README.md)、[Session Management 速查](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Session_Management_Cheat_Sheet.md) 与 [Cookie Theft Mitigation 速查](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Cookie_Theft_Mitigation_Cheat_Sheet.md)。

## 适用系统与版本

- curl 8.x：`-D <HEADER_FILE>` 保存响应头（含全部 `Set-Cookie` 行），`-c <COOKIE_JAR>` 保存 Cookie 容器，`-b` 发送 Cookie 容器。
- Python 3.9+ 的 `http.cookies.SimpleCookie` 解析单条 `Set-Cookie` 的属性键；`SameSite`、`Partitioned` 等属性的解析随 Python 版本略有差异，以实际版本核对。
- 占位符：`<HOST>`、`<LOGIN_PATH>`、`<PROFILE_PATH>`、`<HEADER_FILE>`、`<SET_COOKIE_FILE>`、`<COOKIE_JAR>`、`<TEST_USER>`、`<TIMEOUT>`。

## 权限与前提

- 仅使用授权测试账号；登录请求示例中的 `<TEST_USER>` 与 `<TEST_WRONG_OR_LAB_PASS>` 是占位符，真实口令不得写入命令行、脚本或仓库。
- 同时检查未认证访问（获取初始会话 Cookie）与认证后访问（会话轮换、属性是否保持一致）。
- `<COOKIE_JAR>` 与 `<HEADER_FILE>` 可能含会话标识，按敏感临时文件处理，检查后删除。

## 完整命令

采集并解析响应头中的 `Set-Cookie`：

```bash
# 首次访问保存全部响应头与 Cookie 容器
curl -sS -D <HEADER_FILE> -c <COOKIE_JAR> -o /dev/null --max-time <TIMEOUT> \
  https://<HOST>/<LOGIN_PATH>

# 提取全部 Set-Cookie 行供人工核对与脚本解析
grep -i '^set-cookie:' <HEADER_FILE> | tee <SET_COOKIE_FILE>

# 逐条打印 Cookie 名与 Secure/HttpOnly/SameSite/Path/Domain/Max-Age/Expires 属性
python3 - <<'PY'
from http.cookies import SimpleCookie
for line in open('<SET_COOKIE_FILE>', encoding='utf-8'):
    if not line.lower().startswith('set-cookie:'):
        continue
    jar = SimpleCookie()
    jar.load(line.split(':', 1)[1].strip())
    for name, morsel in jar.items():
        attrs = {k: morsel[k] for k in ('secure', 'httponly', 'samesite', 'path',
                                       'domain', 'max-age', 'expires') if morsel[k]}
        print(name, attrs)
PY
```

登录后再采集一次（在授权测试账号上使用，口令由交互方式输入）：

```bash
# 携带初始会话 Cookie 提交登录表单，比较登录前后 Set-Cookie 是否轮换
curl -sS -D <HEADER_FILE> -b <COOKIE_JAR> -c <COOKIE_JAR> -o /dev/null \
  --max-time <TIMEOUT> -X POST https://<HOST>/<LOGIN_PATH> \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'username=<TEST_USER>' --data-urlencode 'password=<LAB_PASSWORD_FROM_PROMPT>'
grep -i '^set-cookie:' <HEADER_FILE>

# 携带会话访问受保护页面，确认会话 Cookie 持续有效
curl -sS -D - -o /dev/null -b <COOKIE_JAR> --max-time <TIMEOUT> https://<HOST>/<PROFILE_PATH> \
  | grep -iE '^(HTTP/|set-cookie:|cache-control:)'
```

`-D` 保留多行 `Set-Cookie` 而不合并；`-b`/`-c` 复用与更新 Cookie 容器；`--data-urlencode` 对表单值做 URL 编码；`SimpleCookie.load` 只解析属性，不在本机执行Cookie 值。

Windows PowerShell 替代：

```powershell
# PS7 中 Set-Cookie 可能为字符串数组，逐条输出
(Invoke-WebRequest -Uri "https://<HOST>/<LOGIN_PATH>" -MaximumRedirection 0 -SkipHttpErrorCheck).Headers['Set-Cookie']
```

## 预期输出或字段样例

```text
# grep -i '^set-cookie:'
set-cookie: sessionid=<SESSION_TOKEN>; Path=/; Secure; HttpOnly; SameSite=Lax
set-cookie: __Host-csrf=<CSRF_TOKEN>; Path=/; Secure; HttpOnly; SameSite=Strict

# python3 解析（合成）
sessionid {'secure': True, 'httponly': True, 'samesite': 'Lax', 'path': '/'}
__Host-csrf {'secure': True, 'httponly': True, 'samesite': 'Strict', 'path': '/'}
```

判读基线：认证会话 Cookie 同时具备 `Secure` 与 `HttpOnly`；跨站请求不需要携带时 `SameSite=Lax` 或 `Strict`，需要跨站子域集成时核对 `SameSite=None; Secure` 的必要性；`Path` 限定到实际作用域（常见 `/`）；`Domain` 不宽于必要父域；无 `Max-Age`/`Expires` 为会话 Cookie，有则为持久 Cookie 并需核对保留期限；`__Host-` 前缀要求 `Secure`、`Path=/` 且无 `Domain`；登录成功后会话标识应轮换，认证响应宜带 `Cache-Control: no-store`。示例中的 `<SESSION_TOKEN>` 为占位符，不写真实令牌。

## 失败或空结果判据

- `grep` 无输出：登录页未下发 Cookie（可能采用纯 Bearer 令牌或前端异步设置），需核对 `/<PROFILE_PATH>` 的 `Authorization` 与浏览器存储，不能判定为「无会话风险」。
- 属性中缺 `Secure` 且站点通过 HTTPS 提供：浏览器可能拒绝或降级保护，记录为配置缺口；若仅 HTTP 内网使用，需核对实际访问协议。
- 属性中缺 `HttpOnly`：前端脚本可读会话标识，需核对是否由设计需要（如 CSRF 令牌）并区分会话 Cookie 与非敏感 Cookie。
- `SameSite=None` 未同时带 `Secure`：现代浏览器会拒绝该 Cookie，属于配置错误。
- 登录前后 `Set-Cookie` 完全一致：未做会话轮换，需结合会话固定防护核对。
- `curl: (60) SSL certificate problem`：证书链问题阻断握手，先按 [TLS部署](TLS部署.md) 核对，不在本卡中加 `-k` 绕过校验。

## 对应事件与日志字段

- Web 服务器访问日志 `<LOG_PATH>`：`time_local`、`remote_addr`、`request`、`status`、`set-cookie`（默认常不记录响应体与响应头，需确认日志格式）。
- 应用会话存储审计日志 `<LOG_PATH>`：`session_id`（应存哈希而非明文）、`user_id`、`created_at`、`last_seen_at`、`expires_at`、`src_ip`、`rotation_reason`。
- 数值 `<EVENT_ID>` 不适用；写卡时核对应用日志字段与脱敏策略。

## 来源与许可

来源：项目补写，对照库内 [Session Management Cheat Sheet](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Session_Management_Cheat_Sheet.md)、[Cookie Theft Mitigation Cheat Sheet](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Cookie_Theft_Mitigation_Cheat_Sheet.md)（OWASP Cheat Sheet Series，CC BY-SA 4.0）、[Cookie与会话](../Web安全/Cookie与会话/README.md) 及 curl、Python `http.cookies`、PowerShell 官方文档；工具版本写卡时核对；取得时间 2026-12-24；许可：原创补写部分 MIT，引用 OWASP 内容按 CC BY-SA 4.0，工具文档按原许可；适用条件：仅对授权测试账号与自有站点执行，Cookie 容器按敏感临时文件清理。

证据状态：文档核对
