# 拆解注释 03：响应链、会话与辅助函数（core/http_proxy.go:892-1999、core/session.go）

原文：[上游原文/evilginx2/core/http_proxy.go](../上游原文/evilginx2/core/http_proxy.go)、[上游原文/evilginx2/core/session.go](../上游原文/evilginx2/core/session.go)。提交 `4c0988a1d9db4d172a185e979a38bfd0efdb5830`，BSD-3 风格许可（[LICENSE](../上游原文/evilginx2/LICENSE)）。请求链见 [02 号注释](02-http_proxy-请求链注释.md)。全部为静态阅读，未运行。

## 1. 响应入口与会话 Cookie（892-912 行）

```
899  ck := &http.Cookie{}
900  ps := ctx.UserData.(*ProxySession)
901  if ps.SessionId != "" {
902      if ps.Created {
903          ck = &http.Cookie{
904              Name:    getSessionCookieName(ps.PhishletName, p.cookieName),
905              Value:   ps.SessionId,
906              Path:    "/",
907              Domain:  p.cfg.GetBaseDomain(),
908              Expires: time.Now().Add(60 * time.Minute),
909          }
910      }
911  }
```

- 894-896：`resp == nil` 直接返回。
- 899-911：仅当本请求新建了会话（`ps.Created`）时构造一个 Cookie：名称为 phishlet 名与随机 `cookieName` 的哈希形态（1994-1998 行），值为会话 ID，`Path=/`，`Domain` 为配置的基础域（`p.cfg.GetBaseDomain()`），一小时后过期。结构体未设 `Secure`、`HttpOnly`、`SameSite`，因此 `Set-Cookie` 没有这些属性。该 Cookie 在 1010-1012 行追加到响应。
- `ps` 来自请求阶段存入的 `ProxySession`；响应阶段据此知道“这个响应属于哪个会话、是不是刚建立”。

## 2. CORS 与安全响应头（913-952 行）

```
924  var rm_headers = []string{
925      "Content-Security-Policy",
926      "Content-Security-Policy-Report-Only",
927      "Strict-Transport-Security",
928      "X-XSS-Protection",
929      "X-Content-Type-Options",
930      "X-Frame-Options",
931  }
932  for _, hdr := range rm_headers { resp.Header.Del(hdr) }
```

- 913-923：若 `Access-Control-Allow-Origin` 非空且不是 `*`，解析为 URL 后把主机换成钓鱼域；解析失败记告警；无论如何都设置 `Access-Control-Allow-Credentials: true`。
- 924-934：删除 6 个响应头（上列）。删 CSP 使注入脚本不被浏览器拦截；删 HSTS 让浏览器不沿用对原站域名的强制 HTTPS 状态（源码目的可见于效果，属解读）。
- 936-941：若会话存在且 `RedirectURL` 非空，置 `redirect_set=true`，供 sub_filter 的 `redirect_only` 使用。
- 943：`req_hostname := strings.ToLower(resp.Request.Host)`——注意这是请求阶段已换成原站的 Host。
- 946-952：若响应有 `Location`，把其中的主机从原站换成钓鱼域，保持跳转留在代理上。

## 3. Cookie 处理与认证 Cookie 复制（954-1012 行）

- 955-959：`pl := p.getPhishletByOrigHost(req_hostname)`，取 `pl.cookieAuthTokens`。
- 963-964：先取 `cookies := resp.Cookies()`，再 `resp.Header.Del("Set-Cookie")`，之后逐个重写。
- 969-971：`if ck.Secure { ck.SameSite = http.SameSiteNoneMode }`——只对上游标记了 `Secure` 的 Cookie 改 SameSite；其他 Cookie 原样。
- 973-982：`RawExpires` 非空而 `Expires` 为零值时，依次按 RFC850、ANSIC、`Monday, 02-Jan-2006 15:04:05 MST` 尝试解析并写回 `ck.Expires`。
- 984-1005：若 `pl != nil && ps.SessionId != ""`：
  - `c_domain` 缺省为 `req_hostname`，否则确保以 `.` 开头（含子域）；
  - `at := pl.getAuthToken(c_domain, ck.Name)`；
  - 命中后取会话 `s`，要求 `s.IsAuthUrl || !s.IsDone`、`ck.Value != ""`、且 `at.always || ck.Expires.IsZero() || now.Before(ck.Expires)`；
  - `s.AddCookieAuthToken(c_domain, ck.Name, ck.Value, ck.Path, ck.HttpOnly, ck.Expires)`。
  即：只有被 phishlet 标为认证令牌的 Cookie、且在会话完成（或以 `auth_urls` 标记的授权态）之前才复制；空值、已过期（且非 `always`）的跳过。
- 1007-1008：`ck.Domain` 经 `replaceHostWithPhished` 改成钓鱼域后写回 `Set-Cookie`。
- 1010-1012：外层变量 `ck` 仍是 §1 的会话 Cookie；`ck.String() != ""` 时把它追加为又一条 `Set-Cookie`。

## 4. 正文与响应头令牌（1015-1055 行）

- 1015：`body, err := ioutil.ReadAll(resp.Body)`。
- 1017-1042：`pl != nil` 且会话存在时：
  - 1020-1031：遍历 `bodyAuthTokens`，仅当 `s.BodyTokens[k]` 不存在时，检查 `req_hostname == v.domain && v.path.MatchString(resp.Request.URL.Path)`，用 `v.search.FindStringSubmatch(string(body))` 取第 1 个捕获组存入 `s.BodyTokens[k]`；
  - 1034-1041：遍历 `httpAuthTokens`，仅当 `s.BodyTokens[k]` 不存在时取 `resp.Request.Header.Get(v.header)`，非空则存 `s.HttpTokens[k]`（值是整个头字段文本）。
- 1044-1055：仅当 `len(pl.authUrls) == 0`：`is_cookie_auth = s.AllCookieAuthTokensCaptured(auth_tokens)`；`len(pl.bodyAuthTokens) == len(s.BodyTokens)` 即 body 齐；`len(pl.httpAuthTokens) == len(s.HttpTokens)` 即 http 齐。

## 5. 令牌抓齐后的完成动作（1058-1087 行）

```
1058  if is_cookie_auth && is_body_auth && is_http_auth {
1061      if !s.IsDone {
1062          log.Success("[%d] all authorization tokens intercepted!", ps.Index)
1064          p.db.SetSessionCookieTokens(ps.SessionId, s.CookieTokens)
1067          p.db.SetSessionBodyTokens(ps.SessionId, s.BodyTokens)
1070          p.db.SetSessionHttpTokens(ps.SessionId, s.HttpTokens)
1073          s.Finish(false)
```

- 条件要求三类同时满足（没有配置的类别按空 map 处理自然成立）。
- 未完成时：三类令牌落库 → `Finish(false)` → 若配置 GoPhish 且 lure 参数有 `rid`，上报 `ReportCredentialsSubmitted`。
- 注意完成点是**响应阶段**：此时响应还没回到浏览器，停止条件被满足后，本响应在 1235-1249 行可能直接被替换为重定向。

## 6. 正文改写（1089-1192 行）

- 1089：`mime := strings.Split(resp.Header.Get("Content-type"), ";")[0]`。
- 1090-1162：遍历 `p.cfg.phishlets` 中启用的站点：
  - 1094-1148 `sub_filters`：按 `req_hostname` 取规则；`with_params` 非空时要求会话 `Params` 至少命中一个（否则跳过）；`mime` 命中且（非 `redirect_only` 或有 `redirect_set`）时，展开 `search`/`replace` 里的占位符（`{hostname}`、`{subdomain}`、`{domain}`、`{basedomain}`、`{hostname_regexp}` 等）与原域名称替换，`regexp.Compile` 后 `ReplaceAllString(body, ...)`。
  - 1151-1159 `auto_filter`：MIME 属于 `auto_filter_mimes`，且 `req_hostname` 等于某代理主机的原站主机，且该项 `auto_filter` 为真 → `body = patchUrls(pl, body, CONVERT_TO_PHISHING_URLS)`。
  - 1160：`removeObfuscatedDots` 处理形如 `example[.]com` 的混淆。
- 1164-1189：`text/html` 且会话存在时：有 `PhishLure` 则 `injectOgHeaders`；`pl.GetScriptInject(req_hostname, resp.Request.URL.Path, js_params)` 成功则以 `/s/<sid>/<js_id>.js` 注入；**随后无条件**再以 `/s/<sid>.js` 注入一次（1182、1186 行）。
- 1191：`resp.Body = ioutil.NopCloser(bytes.NewBuffer([]byte(body)))`。

## 7. auth_urls 模式与收尾（1194-1252 行）

- 1194-1229：`pl != nil && len(pl.authUrls) > 0 && ps.SessionId != ""`，会话 `s.IsDone`（由请求阶段 876-886 行置位）且响应请求路径匹配任一 `authUrls` 时：三类令牌落库（错误仅记日志）；三个都成功才打印 `detected authorization URL - tokens intercepted`；随后按 GoPhish 配置上报 `ReportCredentialsSubmitted`；`break`。
- 1231-1233：对 `text/html`、`application/javascript`、`text/javascript`、`application/json` 设置 `Cache-Control: no-cache, no-store`。
- 1235-1249：`s.IsDone`、`s.RedirectURL != ""`、`s.RedirectCount == 0`、`text/html`、`resp.StatusCode == 200`、`len(body) > 0` 且正文含 `</head>` 或 `</body>` → `RedirectCount += 1`，`javascriptRedirect(resp.Request, s.RedirectURL)` 并返回替换后的响应。
- 1251：返回 `resp`。


## 8. 辅助函数（1262-1999 行）

### 8.1 短响应帮手（1282-1332 行）

- `waitForRedirectUrl`（1262-1280）：取会话；`s.IsDone` 为真立即返回 `s.RedirectURL, true`；否则 `time.NewTicker(30 * time.Second)` 与 `s.DoneSignal` 二选一等待，收到信号返回重定向地址；超时或会话不存在返回空、false。供请求阶段（redirector 路径）阻塞等待会话完成。
- `blockRequest`（1282-1300）：按 `getPhishletByPhishHost(req.Host)` 取 phishlet 级 `UnauthUrl`，为空再取全局 `general.UnauthUrl`；有地址就输出 `javascriptRedirect`（200 HTML），没有就返回 403 空页。
- `trackerImage`（1302-1308）：返回 `image/png` 200 空响应，用于追踪像素。
- `interceptRequest`（1310-1323）：MIME 缺省 `text/plain`；构造指定状态码与正文的响应，若请求带 `Origin` 则回写 `Access-Control-Allow-Origin: <origin>`（带凭据的跨域读取）。
- `javascriptRedirect`（1325-1332）：固定输出 `<meta name='referrer' content='no-referrer'><script>top.location.href='…'</script>` 的 200 HTML；`no-referrer` 抑制 Referer 外泄，`top.location` 跳出 iframe。

### 8.2 脚本注入（1334-1352 行）

- `injectJavascriptIntoBody(body, script, src_url)`：
  - 1335-1340：用正则 `(?i)<script.*nonce=['"]([^'"]*)` 取页面中第一个脚本 nonce，拼成 ` nonce="…"`；
  - 1341：匹配 `(?i)(<\s*/body\s*>)`；
  - 1343-1346：`script` 非空时插入内联 `<script nonce=…>…</script>`；否则 `src_url` 非空时插入外链 `<script nonce=… type="application/javascript" src="…">`；二者都空原样返回；
  - 1350：`ReplaceAllString` 在每个 `</body>` 前插入脚本。复用 nonce 是为了让注入脚本在启用 CSP nonce 校验的页面上仍可执行（解读）。注意 1164-1189 行调用时 `script` 为空、`src_url` 为 `/s/<sid>/<js_id>.js` 与 `/s/<sid>.js`。

### 8.3 转发参数与 lure 占位符（1354-1491 行）

- `isForwarderUrl`（1354-1369）：遍历查询参数值，`base64.RawURLEncoding.DecodeString` 解出 5 字节且首字节等于后 4 字节之和则判为转发器 URL。
- `extractParams`（1371-1448）：对长度大于 8 的参数值，前 8 字符作 RC4 密钥，余下 base64url 解码；`enc_vals[0]` 作为校验字节，`enc_vals[1:]` 经 `rc4.NewCipher` 异或解密后累加和必须等于校验字节；`url.ParseQuery` 解析后逐个写入 `session.Params`，成功即返回 true。1375 行的 `enc_key` 只作用于本次循环体，参数名不参与（1412-1446 行为注释掉的旧实现）。
- `replaceHtmlParams`（1450-1491）：取 5 字节随机数组（1453-1459：`rand.Read(t[1:])`，`t[0]` 为后 4 字节和），base64url 编码为 `fwd_param`，以随机小写单字母参数名追加到 `lure_url`（1462）；随后 `{k}` 占位符用 `html.EscapeString(v)` 替换（1464-1467）；`{lure_url_html}` 替换为原文，`{lure_url_js}` 替换为把 URL 按 1-3 字符随机切片后用 ` + ` 拼接的 JS 表达式（1468-1488），规避在 JS 源码中出现的完整 URL 字符串。

### 8.4 URL 与主机名改写（1493-1539、1708-1799 行）

- `patchUrls`（1493-1539）：为启用的 phishlet 构建 `sub_map`：`CONVERT_TO_ORIGINAL_URLS` 时 phish→orig，否则 orig→phish；把所有主机放进 `hosts` 并按长度降序排序（1512-1514），避免短主机名先替换了长主机名的前缀。两步替换：1516-1527 用 `MATCH_URL_REGEXP` 得到带 scheme 的 URL，`url.Parse` 后若 `u.Host` 精确等于某主机则替换；1528-1536 用 `MATCH_URL_REGEXP_WITHOUT_SCHEME` 处理无 scheme 形式（`Contains(s_url, h)` 且不含目标值）。
- `replaceHostWithOriginal`（1708-1731）：去掉前导 `.` 记忆后，按启用的 phishlet 把“钓主子域+钓域”映射回“原子域+原域”。
- `replaceHostWithPhished`（1733-1759）：反向映射，并额外匹配裸原域 `ph.domain → phishDomain`（1752-1754）。
- `replaceUrlWithPhished`（1761-1770）：对完整 URL 解析后只改 Host。
- `getPhishDomain`（1772-1799）：输入钓鱼主机返回其基础钓域，也会匹配 lure 自定义主机名。
- `getPhishSub`（1805-1820）：返回该钓鱼主机对应的 `phish_subdomain`。
- `getPhishletByOrigHost`（1666-1677）、`getPhishletByPhishHost`（1679-1706）、`handleSession`（1822-1846）：按原站/钓鱼主机（以及 lure 主机名）查 phishlet；均只考虑 `IsSiteEnabled` 为真的站点。

### 8.5 TLS 与 HTTPS 监听（1541-1579、1611-1664 行）

- `TLSConfigFromCA`（1541-1579）：
  - 1543-1548：把 `host:port` 拆开，缺省端口 443；
  - 1551-1556：非 developer 模式返回 `GetCertificate: p.crt_db.magic.GetCertificate`，`NextProtos` 为 `http/1.1` 与 `tlsalpn01.ACMETLS1Protocol`——即上游 goproxy 用名为 `magic` 的证书生成器按 SNI 现签证书；
  - 1557-1576：developer 模式用 `getSelfSignedCertificate(hostname, phish_host, port)`，并设 `InsecureSkipVerify: true`；取不到映射则报错。
  这解释了“浏览器地址栏显示真实域名却由代理终止 TLS”：代理对每个 SNI 动态签发被客户端信任的证书（前提是客户端已信任该 CA，如安装根证书）。
- `httpsWorker`（1611-1664）：在 `p.Server.Addr` 上 `net.Listen("tcp", ...)`；每连接一个 goroutine，设读写超时后 `vhost.TLS(c)` 完成 SNI 解析，`IsActiveHostname` 不在配置内则丢弃；随后 `replaceHostWithOriginal(hostname)` 把钓域换回原域，构造一个伪 `CONNECT <orig>:443` 请求，交给 `p.Proxy.ServeHTTP(dumbResponseWriter{tlsConn}, req)` 走与 HTTP 代理相同的 OnRequest/OnResponse 链路。
- `dumbResponseWriter`（1953-1974）：嵌入 `net.Conn`；`Write` 丢弃 `HTTP/1.0 200 OK\r\n\r\n` 这条伪 CONNECT 响应，其余直接写回连接；`Hijack` 返回自身。`Header()`/`WriteHeader()` 直接 panic，说明该路径只支持 goproxy 的 hijack 分支。
- `setProxy`（1910-1951）：上游出口代理设置，支持 `http`/`https`/`socks5`/`socks5h`，设置 `p.Proxy.Tr.Dial`；关闭时置 nil。该设置决定代理到真实站点的出站流量是否再经一层代理。

### 8.6 会话、白名单与杂项（1581-1609、1848-1908、1982-1998 行）

- `setSessionUsername`/`SetPassword`/`setSessionCustom`（1581-1609）：仅当 sid 非空且会话存在时写入，供 `/s` 端点从凭据请求中调用。
- `injectOgHeaders`（1848-1869）：lure 配置了 og:title/description/image/url 任一字段时，在首个 `<head>` 后插入对应 `<meta property=…>`。
- `Start`（1871-1874）：`go p.httpsWorker()` 后立即返回。
- `whitelistIP`（1876-1883）：以 `ip_addr-pl_name` 为键记录到期时间 `now+10min` 与会话 ID；`isWhitelistedIP`（1885-1896）按 `time.Now().Before(到期)` 判断；`getSessionIdByIP`（1898-1908）经 pishlet 名找到该 IP 对应会话。用于 lure 会话建立后短暂放行同一 IP 的请求，不依赖 Cookie。
- `getContentType`（1982-1992）：按扩展名处理 css/js/svg，否则 `http.DetectContentType`。
- `getSessionCookieName`（1994-1998）：`sha256(pl_name + "-" + cookie_name)` 取前 4 字节的 hex（8 个字符），在第 4 位后插入 `-`，形如 `a1b2-c3d4`。

## 9. core/session.go 逐段注释（9-141 行）

### 9.1 结构体字段（9-31 行）

- 身份与凭据：`Id`、`Name`、`Username`、`Password`、`Custom map[string]string`。
- lure 参数：`Params map[string]string`（`extractParams` 与重定向器写入）。
- 令牌：`BodyTokens`、`HttpTokens`、`CookieTokens map[string]map[string]*database.CookieToken`（域名 → Cookie 名 → 记录）。
- 流程状态：`RedirectURL`、`IsDone`、`IsAuthUrl`、`IsForwarded`、`ProgressIndex`、`RedirectCount`。
- 其它：`PhishLure`、`RedirectorName`、`LureDirPath`、`DoneSignal chan struct{}`、`RemoteAddr`、`UserAgent`。

### 9.2 构造与写入口（33-71 行）

- `NewSession`（33-59）：`Id: GenRandomToken()`；每个 map 都初始化为空 map；`DoneSignal: make(chan struct{})`。不设用户名口令初值，均为空串。
- `SetUsername`/`SetPassword`/`SetCustom`（61-71）：直接赋值，无锁——会话在请求 goroutine 间共享，同步依赖 `p.sessions` 与 mtx 的使用位置（此处本身不加锁）。

### 9.3 认证 Cookie 记录（73-91 行）

```
73  func (s *Session) AddCookieAuthToken(domain string, key string, value string, path string, http_only bool, expires time.Time) {
74      if _, ok := s.CookieTokens[domain]; !ok { s.CookieTokens[domain] = make(map[string]*database.CookieToken) }
78      if tk, ok := s.CookieTokens[domain][key]; ok {
79          tk.Name = key; tk.Value = value; tk.Path = path; tk.HttpOnly = http_only
83      } else {
84          s.CookieTokens[domain][key] = &database.CookieToken{ Name: key, Value: value, HttpOnly: http_only }
89      }
```

- 已存在同名 Cookie 时更新 Name/Value/Path/HttpOnly（未更新过期时间）；首次记录时只写 Name/Value/HttpOnly，未写 `Path` 与过期时间——所以仅凭 Session 中的记录重放时，Cookie 的 Path/过期需要由重放脚本或数据库默认值补齐（解读）。

### 9.4 抓齐判定（93-130 行）

- 94-102：为每个域名建一个空切片，把 `authTokens` 中 `!at.optional` 的令牌复制进去（optional 不参与判定）；
- 104-124：遍历已捕获的 `s.CookieTokens`，若该域在 `tcopy` 中存在，则逐个比对：`at.re != nil` 用正则匹配 Cookie 名，否则精确相等；命中即从 `tcopy[domain]` 删除该条，删空则删除整个域名键，然后 `break`；
- 126-129：`len(tcopy) == 0` 才为 true。
- 代码层可推断的边界：如果某域名下的令牌全部标了 optional，`tcopy[domain]` 会是空切片且永不删除，函数返回 false；即“全 optional”配置不会因此判为抓齐。另：任一必需域名始终没被捕获，也不可能清空。

### 9.5 完成（132-141 行）

- `Finish(is_auth_url)`：幂等，只在 `!IsDone` 时置 `IsDone = true`、`IsAuthUrl = is_auth_url`、关闭并置空 `DoneSignal`。关闭 channel 唤醒所有等待 `waitForRedirectUrl` 的请求 goroutine。

## 10. 许可与版本

- 来源：kgretzky/evilginx2，提交 `4c0988a1d9db4d172a185e979a38bfd0efdb5830`（2026-12-20 归档）。LICENSE 为 BSD 风格三条款（保留版权声明与署名）。本注释为原创拆解，采用 MIT。
- 本文只做机制说明与防御分析，未执行上游二进制、脚本或任何探测；所有引用行为均是静态源码阅读结论，不构成“本机实测”。