# API 认证与令牌检查

适用系统与版本：REST/GraphQL/HTTP API、OAuth 2.0/OIDC 登录与令牌签发端；检查工具 `curl` 7.x–8.x、`python3` 3.8+、`jq` 1.6+ ｜ 权限与前提：使用已授权的测试账户、测试客户端与短期令牌；只在隔离或授权环境做篡改/过期验证，不操作生产账户 ｜ 完整命令：见「完整命令」 ｜ 预期输出或字段样例：见「预期输出或字段样例」 ｜ 失败或空结果判据：见「失败或空结果判据」 ｜ 对应事件与日志字段：API 网关/应用访问日志（`status`、`path`、`auth_scheme`、`subject`、`reason`、`client_ip`）、认证服务日志（登录成功/失败、刷新、撤销）、审计日志 ｜ 来源与许可：见「来源与许可」 ｜ 证据状态：文档核对

## 适用系统与版本

- 令牌：JWT（RFC 7519，常见 JWS 签名算法 HS256/RS256/ES256/EdDSA）与不透明令牌（opaque token，需 introspection/查询）；OAuth 2.0 访问令牌与刷新令牌（RFC 6749/9700）；OIDC ID Token。
- 目标：API 网关、Ingress、Spring Security、ASP.NET Core Authentication、Express/Passport、FastAPI、Keycloak/Entra ID/Auth0 等签发与校验组件。
- 工具：`curl` 7.x–8.x（`-D` 响应头、`-o` 输出文件）、`python3` 3.8+ 标准库、可选 `jq` 1.6+ 解析 JSON。

## 权限与前提

- 仅检查已授权 API 与测试租户；令牌只能使用测试账户签发的短有效期令牌，禁止写入真实令牌、密钥或用户数据到仓库。
- 解码 JWT 只是本地 base64url 解析，不校验签名；签名/声明校验由服务端完成，本卡只核对响应与配置。
- 过期、算法、受众与刷新重放验证会改变会话状态，仅在隔离环境或明确授权的测试窗口进行，并记录清理/撤销步骤。
- 抓包与日志检查需遵守目标隐私与留存要求，不在工单中粘贴完整令牌。

## 完整命令

### 1. 调用受保护接口并记录响应

```bash
# -H 传入测试令牌；<TOKEN> 为测试环境签发的短期值，不写入仓库
curl -sS -D api_headers.txt -o api_body.txt \
  -H "Authorization: Bearer <TOKEN>" \
  "https://<TARGET_HOST>/api/<RESOURCE>"

head -n 1 api_headers.txt
grep -iE '^(www-authenticate|cache-control|set-cookie|content-type)' api_headers.txt

# 对照：不带令牌与带无效令牌（合成字符串）都应返回 401，且错误信息不泄露内部细节
curl -sS -o /dev/null -w 'no_token=%{http_code}\n' "https://<TARGET_HOST>/api/<RESOURCE>"
curl -sS -o /dev/null -w 'bad_token=%{http_code}\n' \
  -H "Authorization: Bearer invalid.token.value" \
  "https://<TARGET_HOST>/api/<RESOURCE>"
```

### 2. 解码 JWT 头部与载荷（不校验签名）

```bash
python3 - "<TOKEN>" <<'PY'
import base64, json, sys, time

def b64url_decode(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))

token = sys.argv[1] if len(sys.argv) > 1 else "<TOKEN>"
parts = token.split(".")
if len(parts) != 3:
    print("NOT_JWS_FORMAT parts=%d" % len(parts))
    raise SystemExit(0)

header = json.loads(b64url_decode(parts[0]))
payload = json.loads(b64url_decode(parts[1]))
print("header:", json.dumps(header, ensure_ascii=False, sort_keys=True))
print("payload:", json.dumps(payload, ensure_ascii=False, sort_keys=True))

# 判据：算法、时效、受众、签发者与作用域
alg = str(header.get("alg", "")).lower()
if alg in ("none", ""):
    print("[FAIL] alg 为 none 或缺失")
elif alg.startswith("hs") and alg not in ("hs256", "hs384", "hs512"):
    print("[WARN] 非标准 HMAC 算法:", alg)
for claim in ("exp", "iat", "iss", "aud", "sub"):
    if claim not in payload:
        print(f"[WARN] 缺少声明 {claim}")
now = int(time.time())
if "exp" in payload:
    ttl = int(payload["exp"]) - now
    print(f"expires_in_seconds={ttl}")
    if ttl < 0:
        print("[INFO] 令牌已过期（预期被服务端拒绝）")
if "exp" in payload and "iat" in payload and int(payload["exp"]) - int(payload["iat"]) > 86400:
    print("[WARN] 访问令牌有效期超过 24 小时，核对是否有意设计")
print("has_jti=", "jti" in payload, "scope=", payload.get("scope", payload.get("scp", "")))
PY
```

### 3. 刷新令牌与撤销行为

```bash
# 使用测试 refresh token 换取新访问令牌；响应头中的 Set-Cookie 应含 HttpOnly/Secure/SameSite
curl -sS -X POST "https://<TARGET_HOST>/oauth/token" \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'grant_type=refresh_token' \
  --data-urlencode "refresh_token=<REFRESH_TOKEN>" \
  -D refresh_headers.txt -o refresh_body.txt
head -n 1 refresh_headers.txt
grep -iE '^set-cookie' refresh_headers.txt || true
python3 -c "import json;d=json.load(open('refresh_body.txt'));print({k:(bool(v) if k.endswith('token') else v) for k,v in d.items()})"

# 轮换验证：同一 refresh token 再次使用（仅隔离环境）；预期返回 400/401 invalid_grant
curl -sS -o /dev/null -w 'reuse_refresh=%{http_code}\n' -X POST "https://<TARGET_HOST>/oauth/token" \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode 'grant_type=refresh_token' \
  --data-urlencode "refresh_token=<REFRESH_TOKEN>"
```

### 4. API 密钥作用域检查

```bash
# 只读权限的测试密钥访问只读资源应返回 200；访问管理/写资源应返回 403
curl -sS -o /dev/null -w 'read_scope=%{http_code}\n' \
  -H "X-API-Key: <API_KEY_READ_ONLY>" "https://<TARGET_HOST>/api/<READ_RESOURCE>"
curl -sS -o /dev/null -w 'write_scope=%{http_code}\n' \
  -H "X-API-Key: <API_KEY_READ_ONLY>" -X POST \
  -H 'Content-Type: application/json' --data '{}' "https://<TARGET_HOST>/api/<WRITE_RESOURCE>"
# 核对密钥是否被允许放进查询串（可能进入访问日志，应避免）
grep -rnE --include='*.conf' --include='*.yaml' --include='*.yml' --include='*.json' \
  'api[_-]?key|apikey' "<CONFIG_DIR>" 2>/dev/null | head -n 20 || true
```

## 预期输出或字段样例

```text
header: {"alg": "RS256", "kid": "<KEY_ID>", "typ": "JWT"}
payload: {"aud": "<API_AUDIENCE>", "exp": 1799999999, "iat": 1799996399, "iss": "https://<TARGET_HOST>", "jti": "<JTI>", "scope": "read:items", "sub": "<USER_ID>"}
expires_in_seconds=3600
has_jti= True scope= read:items
```

- 预期状态码：无令牌/格式错误/过期令牌 `401`，`WWW-Authenticate` 说明 `Bearer error="invalid_token"`；作用域不足或越权 `403`；有效只读密钥读资源 `200`，写资源 `403`。
- 理想响应不返回令牌内容；刷新令牌只放在 `HttpOnly; Secure; SameSite=Strict/Lax` Cookie 中或安全存储，不放进 URL。
- API 密钥应放在请求头，不能在访问日志、分析系统或错误响应中回显；应可吊销、可区分环境、带最小作用域与到期时间。

## 失败或空结果判据

- 过期、缺 `exp`、`aud` 不匹配或 `alg: none` 的令牌仍返回 `200`：认证校验缺失或可绕过，记为高风险缺陷；立即核对签名校验与算法白名单配置。
- 所有令牌都返回 `401`：先确认测试令牌是否复制完整（三段 base64url 且未被截断）、时钟是否同步、服务端密钥/签发者配置与测试环境是否一致，再判断校验是否过严。
- 解码输出 `NOT_JWS_FORMAT`：令牌可能是不透明令牌或加密 JWE（5 段）；改用 introspection 端点或核对签发端格式，不按 JWT 断言结论。
- 刷新令牌第二次使用仍返回新令牌：轮换/重放检测未实现或宽限期覆盖，记录为缺口；检查令牌族撤销策略。
- 刷新响应 `Set-Cookie` 缺少 `Secure`/`HttpOnly`/`SameSite` 或使用 `Path=/` 过宽：会话令牌泄露风险，按 Cookie 配置检查卡复核。
- `X-API-Key` 在查询串中生效且访问日志记录完整 URL：密钥可能进入日志与代理缓存，记录为缺陷。
- 接口返回 `403` 但错误体包含内部权限、角色或对象 ID：信息泄露，结合授权自测卡检查。
- 日志中找不到认证失败原因或 `jti`/`sub`：检测与审计缺口，检查网关是否记录 `auth_scheme`、`reason`、`subject`；注意不要把完整令牌写入日志。

## 对应事件与日志字段

- HTTP API/网关访问日志：`timestamp`、`client_ip`、`method`、`path`、`status`、`auth_scheme`（Bearer/API-Key）、`subject`（`sub`/user id）、`jti`、`reason`（invalid_token/expired/insufficient_scope）、`request_id`、`user_agent`、`latency`。
- 认证服务日志：登录成功/失败、令牌签发、刷新成功/失败/重放、撤销、`client_id`、`grant_type`、`error`（`invalid_grant` 等）。
- 审计日志：密钥创建/吊销、作用域变更、管理员操作；字段包含 `actor`、`action`、`target`、`result`、`timestamp`。
- 操作系统/主机事件 ID 仅在自建认证服务时按具体组件补充，通用 API 场景不以 Windows 事件 ID 表示。

## 来源与许可

- 来源：IETF RFC 7519「JSON Web Token (JWT)」、RFC 6750「Bearer Token Usage」、RFC 9700「Best Current Practice for OAuth 2.0 Security」、RFC 6749「OAuth 2.0」，`https://www.rfc-editor.org/`；版本：RFC 原文，取得时间 2026-12-24；许可：IETF Trust 文档许可（引用核对）。
- 来源：OWASP Cheat Sheet Series，「JSON Web Token for Java」「OAuth 2.0」「REST Security」「Authentication Cheat Sheet」，`https://cheatsheetseries.owasp.org/`；版本：在线文档，取得时间 2026-12-24；许可：CC BY-SA 4.0。
- 来源：OWASP Web Security Testing Guide，WSTG-ATHN-04「Testing for Bypassing Authentication Schema」、WSTG-ATHN-05「Testing for Vulnerable Remember Password」、WSTG-SESS 系列，`https://owasp.org/www-project-web-security-testing-guide/`；版本：WSTG v4.2（以官网当前发布版为准），取得时间 2026-12-24；许可：CC BY-SA 4.0。
- 本卡命令与判据为项目补写，按 MIT 许可；仅适用于授权 API 与隔离测试环境。相关机制见库内 [JWT 安全集成](../Web安全/JWT安全集成/README.md)、[OAuth 与 OIDC](../Web安全/OAuth与OIDC/README.md) 与 [REST 接口](../Web安全/REST接口/README.md)。

证据状态：文档核对
