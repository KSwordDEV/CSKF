# 拆解注释 02：http_proxy 装配与请求链（core/http_proxy.go:1-890、main.go）

原文：[上游原文/evilginx2/core/http_proxy.go](../上游原文/evilginx2/core/http_proxy.go)、[上游原文/evilginx2/main.go](../上游原文/evilginx2/main.go)。提交 `4c0988a1d9db4d172a185e979a38bfd0efdb5830`，BSD-3 风格许可（[LICENSE](../上游原文/evilginx2/LICENSE)）。响应链见 [03 号注释](03-http_proxy-响应链与会话注释.md)。

体例：行号 → 注释。引号内为原文逐字摘录（环境会把占位符还原为原始标识符）。全部为静态阅读结论，未编译、未发起任何代理请求。

## 1. main.go：装配（21-191 行）

| 行 | 原文/要点 | 注释 |
| --- | --- | --- |
| 21-26 | 六个 flag：`-p`、`-t`、`-debug`、`-developer`、`-c`、`-v` | `-p` phishlets 目录，`-t` redirectors 目录，`-c` 配置目录；`-developer` 让 TLS 走自签证书路径（1541-1579 行）。 |
| 54-60 | 版本输出 | 3.0 系列。 |
| 73-98 | 默认目录回退 | `-p`/`-t` 未给时尝试 `/usr/share/evilginx/phishlets` 等系统路径。 |
| 108-120 | 配置目录缺省 `~/.evilginx`，`os.MkdirAll(config_dir, 0700)` | 目录权限 0700；目录名 `.evilginx` 还决定 1801-1803 行的自定义头名（`X-Evilginx`）。 |
| 128-141 | `core.NewConfig(...)`；打开 `data.db`、`blacklist.txt` | 数据库存会话、用户名/口令、令牌；黑名单持久化。 |
| 147-169 | 第 154 行正则 `([a-zA-Z0-9\-\.]*)\.yaml` 从文件名取 phishlet 名；随后 `NewPhishlet`、`AddPhishlet` | 文件名去 `.yaml` 即 phishlet 名。 |
| 170-171 | `LoadSubPhishlets()`、`CleanUp()` | 子 phishlet 继承与清理。 |
| 173-174 | `NewNameserver(...)` → `Start()` | DNS 组件，为钓鱼域提供解析。 |
| 176 | `NewCertDb(crt_path)` | 证书库初始化。 |
| 182-183 | `NewHttpProxy(cfg.GetServerBindIP(), cfg.GetHttpsPort(), cfg, crt_db, db, bl, *developer_mode)`；`hp.Start()` | 代理装配与启动。 |
| 185-191 | `NewTerminal(...)`；`DoWork()` | 交互终端；主 goroutine 阻塞在此。 |

## 2. HttpProxy 装配与回调注册（core/http_proxy.go:47-155）

- 47-50：`CONVERT_TO_ORIGINAL_URLS = 0`、`CONVERT_TO_PHISHING_URLS = 1`，`patchUrls` 的方向参数。
- 53：`HOME_DIR = ".evilginx"`；1801-1803 行 `getHomeDir()` 在其长度恰为 10 时返回 `X-Evilginx`，因此 469、669 行设置的请求头实际名为 `X-Evilginx`。
- 57-59：HTTP 读写超时各 45 秒。
- 61-63：`MATCH_URL_REGEXP` / `MATCH_URL_REGEXP_WITHOUT_SCHEME`，注释写明借自 Modlishka，内嵌 TLD 列表与 IPv4 分支，用于替换正文里的主机名。
- 65-85：`HttpProxy` 字段：内嵌 `*goproxy.ProxyHttpServer`、`crt_db`、`cfg`、`db`、`bl`、`gophish`、`sniListener`、`sessions map[string]*Session`、`sids map[string]int`、`cookieName`、`ip_whitelist`、`ip_sids`、`auto_filter_mimes`、`ip_mtx`/`session_mtx`。
- 87-93：`ProxySession{SessionId, Created, PhishDomain, PhishletName, Index}`，挂在 `ctx.UserData` 上，把请求阶段的结论传给响应阶段。
- 96-107：`SetJSONVariable(body, key, value)`，为 `force_post` 改写 JSON 字段（724-760 行调用）。
- 110-124：`auto_filter_mimes` 固定为 `text/html`、`application/json`、`application/javascript`、`text/javascript`、`application/x-javascript`。
- 126-131：`http.Server` 的 `Addr` 为 `hostname:port`，`Handler` 为 `p.Proxy`，读写超时 45 秒。
- 133-141：`cfg.proxyConfig.Enabled` 时用 `setProxy` 配上游代理（1910-1951 行）。
- 143：`p.cookieName = strings.ToLower(GenRandomString(8))`。每次启动随机 8 字符，使会话 Cookie 名逐次运行变化。
- 149-153：`NonproxyHandler` 把 scheme 为空的请求 scheme 设为 `https` 后走 `p.Proxy.ServeHTTP(w, req)`；普通 HTTP 请求也进同一条 `OnRequest`。
- 155：`p.Proxy.OnRequest().HandleConnect(goproxy.AlwaysMitm)`，配合 1254-1257 行把四个 TLS 回调都指向 `TLSConfigFromCA()`，对所有 CONNECT 做解密（MITM）。

## 3. 身份与黑名单（157-203 行）

```
170  from_ip := strings.SplitN(req.RemoteAddr, ":", 2)[0]
173  proxyHeaders := []string{"X-Forwarded-For", "X-Real-IP", "X-Client-IP", "Connecting-IP", "True-Client-IP", "Client-IP"}
174  for _, h := range proxyHeaders {
175      origin_ip := req.Header.Get(h)
176      if origin_ip != "" {
177          from_ip = strings.SplitN(origin_ip, ":", 2)[0]
178          break
180  }
```

- 159-166：每个请求新建 `ProxySession` 存入 `ctx.UserData`。
- 170-180：先取 `RemoteAddr`，再按固定顺序看 6 个代理头，首个非空即覆盖并 `break`；IP 截断规则是按 `:` 切第一段（对 IPv6 会截短）。这使黑名单/白名单/“同 IP 已授权”判断使用请求方可控的头。
- 182-203：`blacklistMode` 不为 `off` 时：已黑名单 → `blockRequest`；模式为 `all` 且不在白名单 → `bl.AddIP` 后仍 `blockRequest`（199-201 行）。

## 4. 内置端点 `/s/...`（205-288 行）

- 205-212：拼出 `req_url`、`o_host=req.Host`、`lure_url`、`req_path`。
- 214：`pl := p.getPhishletByPhishHost(req.Host)`。
- 217-218：两个正则 `^\/s\/([^\/]*)` 与 `^\/s\/([^\/]*)\/([^\/]*)`。
- 220-244：命中 `/s/<sid>/<jsid>.js` 时按会话取 `GetScriptInjectById(js_id, &s.Params)`，返回 `application/javascript`；会话不存在只记日志。
- 245-262：`/s/<sid>.js`：仅当会话未完成且 `RedirectURL` 非空时，把 `DYNAMIC_REDIRECT_JS` 里的 `{session_id}` 换成 `s.Id` 返回；否则返回空体 200。
- 266-285：`/s/<sid>`：`waitForRedirectUrl(session_id)` 等到会话完成（最多 30 秒，1262-1280 行）；成功返回 JSON 含 `redirect_url` 字段，超时返回空体 408；会话不存在只记日志并继续走普通处理。

## 5. 会话建立与 lure（290-470 行）

- 290-297：`getPhishDomain(req.Host)` 命中则算 `session_cookie := getSessionCookieName(pl_name, p.cookieName)`；1994-1998 行对 `pl_name + "-" + cookie_name` 做 SHA-256，取哈希前 4 字节的 16 位 hex，在第 4 位后插入 `-`（形如 `abcd-ef01`）。
- 302-306：`handleSession(req.Host) && pl != nil` 时先 `GetLureByPath`。
- 308-337：读会话 Cookie。命中 `p.sids` → 复用会话（`create_session=false`）并刷新 IP 白名单；否则若当前不是 lure 路径且 IP 在白名单内 → `create_session=false, req_ok=true`（324 行 TODO 说想限制为仅静态资源）。
- 339-373：需要新建会话且站点未隐藏：有 lure 时先检查 `PausedUntil`（暂停中直接阻止）与 `UserAgentFilter` 正则（不匹配且黑名单模式为 `unauth` 时把 IP 加黑名单再阻止）。
- 375-438：`NewSession(pl.Name)`；`extractParams(session, req.URL)`；若配置 GoPhish 且参数 `o=track`、`rid` 非空，上报邮件打开并返回追踪像素（`trackerImage`，1302-1308 行）；否则分配自增 `sid`，登记 `p.sessions`/`p.sids`，可选上报链接点击，`db.CreateSession`，写 `RemoteAddr`/`UserAgent`，`RedirectURL` 取 `pl.RedirectUrl`、可被 `l.RedirectUrl` 覆盖、非空则 `replaceUrlWithPhished`，`PhishLure=l`，`ps.SessionId`、`ps.Created=true`，刷新 IP 白名单。
- 440-456：无 lure 的新建会话请求 → 告警；`blacklistMode == "unauth"` 时加黑名单，再 `blockRequest`。
- 457-459：隐藏的 phishlet 只告警，不建会话。
- 464-468：`ps.SessionId == ""` 且 `handleSession` 为真且 `!req_ok` → 阻止。
- 469：`req.Header.Set(p.getHomeDir(), o_host)`，给回源请求加 `X-Evilginx: <原请求主机名>`；669 行在带 body 的路径再设一次。

## 6. Redirector 与入口跳转（471-614 行）

- 471-521：会话存在且有对应 lure 时，可输出 redirector 的 `index.html`/`index.htm`，经 `injectOgHeaders` 与 `replaceHtmlParams` 做占位符/追踪参数处理。
- 522-583：redirector 静态文件；555-562 行做路径规范化与 `base+sep` 前缀校验，越界即 `blockRequest`。
- 588-604：命中 lure 路径且 `req_path` 与 `pl.GetLoginUrl()` 的路径不同 → 返回 302，`Location` 为登录 URL（不是回源）。
- 606-614：lure 主机名上的其余请求返回 404。
## 7. 回源前的头与查询改写（616-665 行）

| 行 | 动作 | 目的/后果 |
| --- | --- | --- |
| 617-619 | `req.Host = replaceHostWithOriginal(req.Host)` | 真实站点看到自己的主机名。 |
| 622-630 | 解析 `Origin`，主机换回原站 | 通过源站对 CORS 源头的检查。 |
| 633 | `Cache-Control: no-cache` | 避免中间缓存导致页面/会话不一致。 |
| 636-641 | `Sec-Fetch-Dest: iframe` 改成 `document` | 让源站按顶层文档返回可被注入脚本的页面。 |
| 644-652 | `Referer` 主机换回原站 | 通过源站对来源的检查。 |
| 655-665 | GET 每个查询值 `patchUrls(..., CONVERT_TO_ORIGINAL_URLS)` | 把钓鱼域 URL 还原成原站 URL。 |

注意：`Cookie` 头中的 Evilginx 自身会话 Cookie 在源码中没有被删除，会随其他 Cookie 一起发往原站（469 行只加了一个头）。

## 8. 请求体与凭据（667-861 行）

- 668-676：`pl != nil && ps.SessionId != ""` 进入；再次设置 `X-Evilginx`（669 行）；读取整个 body 并回填，`patchUrls` 把正文中的钓鱼域 URL 改回原站域。
- 678-679：`log.Debug("POST: %s")` 与 `log.Debug("POST body = %s")`，调试日志会记录整个请求体（含凭据）。
- 681-684：按 `Content-type` 分流；`json_re` 为 `application/\w*\+?json`，`form_re` 为 `application/x-www-form-urlencoded`。
- 686-760 JSON 分支：`username.tp == "json"` 时用 `username.search.FindStringSubmatch(string(body))` 取第 1 组，`setSessionUsername` + `log.Success` + `db.SetSessionUsername`；口令字段同理（699 行起），日志打印口令明文；`custom` 字段同理；随后 `force_post` 各条按路径正则匹配，满足全部 `search` 后用 `SetJSONVariable` 改字段（724-760 行）。
- 762-858 表单分支：`req.ParseForm()`；遍历 `PostForm`，用 `pl.username.key.MatchString(k)` 找字段并对 `v[0]` 做 `search` 抽取（770-778 行），口令字段 780-789 行，`custom` 790-801 行（`setSessionCustom(ps.SessionId, cp.key_s, ...)` 以 `key_s` 作为字段名）；804-809 行再对每个值 `patchUrls` 回原站域；817-818 行 `PostForm.Encode()` 重建 body；820-854 行 `force_post` 表单版；859 行重设 `req.Body`。

## 9. Intercept 与 auth_urls（863-889 行）

```
864  if pl != nil {
865      if r_host, ok := p.replaceHostWithOriginal(req.Host); ok {
866          for _, ic := range pl.intercept {
869              if ic.domain == r_host && ic.path.MatchString(req.URL.Path) {
870                  return p.interceptRequest(req, ic.http_status, ic.body, ic.mime)
```

- 863-874：请求在本地被直接应答，不回源；`interceptRequest`（1310-1323 行）缺省 MIME `text/plain`，并把 `Access-Control-Allow-Origin` 设为请求的 `Origin`。
- 876-886：`len(pl.authUrls) > 0`、会话存在且未完成时，任一 `authUrls` 正则匹配当前请求路径 `req.URL.Path` → `s.Finish(true)`。这把“完成”信号放在响应处理之前，随后响应阶段 1194-1229 行才落库令牌。
- 889：返回 `req, nil`，交给 goproxy 继续转发。

## 10. 许可与版本

- 原文：kgretzky/evilginx2 @ `4c0988a1d9db4d172a185e979a38bfd0efdb5830`，BSD-3 风格许可（[上游原文/evilginx2/LICENSE](../上游原文/evilginx2/LICENSE)）。
- 本注释为原创分析，按项目约定采用 MIT 许可；取得日期 2026-12-20。
