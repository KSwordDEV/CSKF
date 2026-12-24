# 缓存与 CDN 配置

适用系统与版本：CDN（Cloudflare、Fastly、Akamai、CloudFront 等）与源站缓存（Nginx `proxy_cache`/`fastcgi_cache`、Varnish、Apache `mod_cache`、应用框架缓存）；客户端/探针 `curl` 7.x–8.x ｜ 权限与前提：对已授权站点发送少量只读请求，使用授权的测试会话 Cookie；可读取 CDN/源站配置；不在生产制造大量缓存键或执行清除操作 ｜ 完整命令：见「完整命令」 ｜ 预期输出或字段样例：见「预期输出或字段样例」 ｜ 失败或空结果判据：见「失败或空结果判据」 ｜ 对应事件与日志字段：CDN 边缘日志（`cache_status`、`edge_request_id`、`client_ip`、`uri`、`status`、`age`）、源站访问日志（`$upstream_cache_status`、`$host`、`$request_uri`、`$status`、`$http_cookie` 留存策略）、WAF 日志 ｜ 来源与许可：见「来源与许可」 ｜ 证据状态：文档核对

## 适用系统与版本

- 边缘/CDN：通用 HTTP 缓存语义遵循 RFC 9111；主流 CDN 各有状态头（如 `CF-Cache-Status`、`X-Cache`、`X-Cache-Hits`、`X-Served-By`、`Age`）。
- 源站：Nginx 1.18–1.28（`proxy_cache_key`、`proxy_cache_valid`、`proxy_cache_bypass`、`proxy_no_cache`、`add_header Cache-Control`）、Varnish 6/7 VCL、Apache 2.4 `mod_cache`、应用侧框架缓存控制。
- 工具：`curl` 7.x–8.x（`-D` 响应头、`-H` 请求头、`-o /dev/null`）、`grep`、可选 `jq`。

## 权限与前提

- 仅对已授权站点/隔离环境验证；使用授权的测试账户 Cookie，禁止使用真实用户会话。
- 每次缓存验证请求保持低频率，避免用随机路径/随机 query 淹没 CDN 与源站缓存；验证前记录当前规则与清除方式。
- 需要读取 CDN 控制台/配置文件与源站配置；缓存清除（purge）与规则修改属于变更操作，本卡只读不执行。
- 区分“CDN 缓存”与“浏览器缓存”：`Cache-Control` 影响两端，`s-maxage`、`CDN-Cache-Control`、`Vary`、`Age` 与 CDN 自定义状态头反映边缘行为。

## 完整命令

### 1. 私有/认证响应缓存头核对

```bash
# 使用测试会话访问私有接口，响应应禁止共享缓存：Cache-Control: private/no-store，不应含 s-maxage/public
curl -sS -D priv_headers.txt -o priv_body.txt \
  -H "Cookie: <TEST_SESSION_COOKIE>" \
  "https://<TARGET_HOST>/<PRIVATE_PATH>"
head -n 1 priv_headers.txt
grep -iE '^(cache-control|pragma|expires|age|vary|set-cookie|x-cache|cf-cache-status|cdn-cache-control|surrogate-control)' priv_headers.txt

# 匿名对照：同一 URL 不带 Cookie，比较缓存头与内容差异（不应把认证内容缓存给匿名）
curl -sS -D anon_headers.txt -o anon_body.txt "https://<TARGET_HOST>/<PRIVATE_PATH>"
grep -iE '^(cache-control|age|vary|x-cache|cf-cache-status|set-cookie)' anon_headers.txt
cmp -s priv_body.txt anon_body.txt && echo 'SAME_BODY' || echo 'DIFFERENT_BODY'
```

### 2. 静态资源缓存命中与缓存键行为

```bash
# 连续两次请求静态资源：第二次应命中缓存（状态头 HIT 且 Age 增长）
curl -sS -D hit1.txt -o /dev/null "https://<TARGET_HOST>/<STATIC_PATH>"
sleep 1
curl -sS -D hit2.txt -o /dev/null "https://<TARGET_HOST>/<STATIC_PATH>"
grep -iE '^(cache-control|age|vary|etag|last-modified|x-cache|cf-cache-status|x-cache-hits)' hit1.txt hit2.txt

# 查询串与路径差异是否进入缓存键：不同 query 的私有/动态接口不应互相命中
for u in "/<API_PATH>?id=1" "/<API_PATH>?id=2" "/<API_PATH>?id=1&cb=<CACHE_BUSTER>"; do
  curl -sS -D - -o /dev/null -H "Cookie: <TEST_SESSION_COOKIE>" "https://<TARGET_HOST>${u}" \
    | grep -iE '^(HTTP/|cache-control|age|x-cache|cf-cache-status|x-cache-hits)' | tr '\n' ' '
  echo " <- ${u}"
done
```

### 3. 路径/扩展名欺骗与 Vary 检查（低强度）

```bash
# 仅对已授权路径做 3 个变体；观察私有页面是否因附加扩展名被 CDN 当作静态资源缓存
for u in "/<PRIVATE_PATH>" "/<PRIVATE_PATH>/<ANY_NAME>.css" "/<PRIVATE_PATH>/<ANY_NAME>.js"; do
  curl -sS -D - -o /dev/null -H "Cookie: <TEST_SESSION_COOKIE>" "https://<TARGET_HOST>${u}" \
    | grep -iE '^(HTTP/|cache-control|age|vary|x-cache|cf-cache-status|content-type|x-cache-hits)' | tr '\n' ' '
  echo " <- ${u}"
done

# 第二次匿名请求上述变体：若仍返回认证内容或 200 且 HIT，说明私有内容进入共享缓存
curl -sS -o /dev/null -w 'anon_variant=%{http_code} size=%{size_download}\n' \
  "https://<TARGET_HOST>/<PRIVATE_PATH>/<ANY_NAME>.css"
```

### 4. 配置只读核对

```bash
# Nginx 缓存键与绕过规则：键应包含 host、规范化 URI 与 query（按业务），认证响应应有 no-store 或 bypass
grep -rnE 'proxy_cache_key|proxy_cache_valid|proxy_cache_bypass|proxy_no_cache|proxy_cache_use_stale|proxy_cache_lock|proxy_cache_methods|add_header\s+Cache-Control|fastcgi_cache_key|expires\s' "<CONFIG_DIR>" | head -n 60

# Varnish VCL：核对 vcl_hash 中的 req.url/req.http.Host 与缓存策略
grep -rnE 'sub vcl_hash|hash_data|set resp\.http\.Cache-Control|beresp\.ttl|beresp\.uncacheable|return \(hash\)' "<CONFIG_DIR>"/<VCL_FILE> 2>/dev/null | head -n 60

# CDN 边缘规则无法本地读取时，记录控制台中的缓存规则导出的配置/截图到 work/ 作为证据
```

## 预期输出或字段样例

```text
# 私有接口（使用测试会话）
HTTP/2 200
cache-control: private, no-store, max-age=0
vary: Accept-Encoding
# 无 set-cookie 缓存、无 age 增长、CDN 状态为 DYNAMIC/BYPASS

# 静态资源第二次请求
HTTP/2 200
cache-control: public, max-age=31536000, immutable
age: 2
x-cache: HIT
vary: Accept-Encoding
```

- 私有/认证接口：`Cache-Control: private` 或 `no-store`，不出现 `public`/`s-maxage`；CDN 状态为 `DYNAMIC`/`BYPASS`/`MISS`；不缓存 `Set-Cookie`。
- 公开静态资源：长 `max-age` + 内容哈希文件名、`Age` 递增、`HIT`；`Vary` 至少覆盖内容协商维度（常见 `Accept-Encoding`）；如按语言/地域变化需包含相应维度。
- 缓存键核对：`vcl_hash`/`proxy_cache_key` 包含 `Host` 与规范化 `URI`/查询串，不忽略影响响应的头（如 `Accept-Encoding` 对应压缩变体需有正确处理）。

## 失败或空结果判据

- 带测试 Cookie 的私有响应出现 `Cache-Control: public`/`s-maxage` 或 CDN 返回 `HIT`：私有内容可能被共享缓存，是高风险缺陷；立即记录并在授权下评估清除方式。
- 静态资源两次都 `MISS`/无 `Age`：缓存未生效或被源站 `Set-Cookie`/`Cache-Control: no-store`、边缘规则绕过；核对 CDN 规则、TTL 与请求头（Cookie、Authorization）。
- 匿名请求与认证请求响应体相同（`SAME_BODY`）：可能接口本就不返回用户数据，也可能是认证未生效；结合状态码与登录态检查，不直接判定缓存缺陷。
- 路径变体 `/<PRIVATE_PATH>/<ANY_NAME>.css` 返回 200 且响应含用户数据、后续匿名请求命中 200/HIT：Web Cache Deception 风险；记录路径、请求头、缓存状态与 `Content-Type`，在授权范围通知负责人并评估缓存清除。
- 缓存状态头缺失：可能是自建缓存未输出 `$upstream_cache_status`、CDN 状态头被剥离或走直连；从响应 `Age`、ETag、时间差与配置核实，不能单凭无头判断未缓存。
- `Vary` 缺失或只有 `Accept-Encoding` 但响应随 `Cookie`/`Origin`/`Accept-Language` 变化：共享缓存可能错误复用响应；核对实际响应差异。
- 源站返回 `Cache-Control: no-store` 但 CDN 仍命中：边缘规则覆盖或忽略源站头，检查 CDN 缓存规则优先级与“尊重源站头”设置。
- 测试导致 429/403：降低频率、检查 WAF/CDN 拦截，记录为边缘策略而非缓存结论。
- 控制台规则无法导出：记录为配置证据缺口，附规则截图/导出到 work/，不写真实凭据。

## 对应事件与日志字段

- CDN 边缘日志：`timestamp`、`edge_request_id`/`ray_id`、`client_ip`、`method`、`host`、`uri`、`query_string`、`status`、`cache_status`（HIT/MISS/DYNAMIC/BYPASS/EXPIRED）、`age`、`origin_response_time`、`user_agent`、`waf_action`、`response_bytes`。
- 源站/Nginx 日志：`$remote_addr`、`$host`、`$request_method`、`$request_uri`、`$status`、`$upstream_cache_status`、`$upstream_response_time`、`$request_time`、`$http_cookie`（建议脱敏或不记录）、`$request_id`。
- Varnish/Apache 日志：缓存命中标记（`Hit`/`Miss`、`X-Cache`）、`X-Cache-Hits`、请求 ID；与应用日志通过 `X-Request-ID` 关联。
- 告警建议：私密路径的 200 响应出现 `HIT`、含 `Set-Cookie` 的响应被缓存、异常扩展名访问私有路径后出现匿名 `HIT`。

## 来源与许可

- 来源：IETF RFC 9111「HTTP Caching」，`https://www.rfc-editor.org/rfc/rfc9111.html`；版本：2022 年 6 月发布，取得时间 2026-12-24；许可：IETF Trust 文档许可（引用核对）。
- 来源：OWASP Cheat Sheet Series，「Web Cache Deception」「Content Security Policy」「HTTP Strict Transport Security」相关条目，`https://cheatsheetseries.owasp.org/cheatsheets/Web_Cache_Deception_Cheat_Sheet.html`；版本：在线文档，取得时间 2026-12-24；许可：CC BY-SA 4.0。
- 来源：Nginx 官方文档，`ngx_http_proxy_module`（`proxy_cache_key`、`proxy_cache_bypass`、`proxy_cache_valid`）与 `ngx_http_headers_module`，`https://nginx.org/en/docs/`；版本：Nginx 1.18–1.28 文档，取得时间 2026-12-24；许可：Nginx 文档站点使用条款（引用核对）。
- 来源：Varnish Cache 文档「VCL」「Caching」「vcl_hash」，`https://varnish-cache.org/docs/`；版本：Varnish 6/7 文档，取得时间 2026-12-24；许可：BSD-2-Clause（文档引用核对）。
- 来源：MDN Web Docs，「Cache-Control」「Vary」「Age」，`https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers`；取得时间 2026-12-24；许可：CC BY-SA 2.5。
- 本卡命令与判据为项目补写，按 MIT 许可；仅用于授权站点与隔离环境。相关机制见库内 [缓存与 CDN](../Web安全/缓存与CDN/README.md)。

证据状态：文档核对
