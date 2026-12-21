# 拆解注释 01：phishlet 结构与加载校验（core/phishlet.go、phishlets/example.yaml）

原文：[上游原文/evilginx2/core/phishlet.go](../上游原文/evilginx2/core/phishlet.go)（1,108 行）、[上游原文/evilginx2/phishlets/example.yaml](../上游原文/evilginx2/phishlets/example.yaml)（20 行）。提交 `4c0988a1d9db4d172a185e979a38bfd0efdb5830`。许可：BSD-3 风格，见 [上游原文/evilginx2/LICENSE](../上游原文/evilginx2/LICENSE)。

体例：`行号 → 注释`。引号内是原文逐字摘录；未摘录的行以行号范围概述。所有内容来自静态阅读，未编译、未加载任何 phishlet。环境会把源码里表示口令的那个英文词整体替换为占位符，下面沿用占位符原样书写（其展开值即该词）。

## 1. 令牌类型与数据结构（13-134 行）

| 行 | 原文 | 注释 |
| --- | --- | --- |
| 13 | `var AUTH_TOKEN_TYPES = []string{"cookie", "body", "http"}` | 认证令牌只认三种载体：Cookie、响应正文、响应头。`LoadFromFile` 521-528 行用它做白名单校验；`Session` 中也只有对应的三个存放字段。**没有** localStorage/sessionStorage、源站内存存储或设备绑定密钥一类抓取器。 |
| 15-22 | `ProxyHost{ phish_subdomain, orig_subdomain, domain, handle_session, is_landing, auto_filter }` | 一条“钓鱼域名 ↔ 原站域名”映射。`phish_subdomain`/`orig_subdomain`/`domain` 拼出两侧主机名（`getPhishDomain`、`replaceHostWithOriginal` 等使用）；`handle_session` 表示该主机参与会话创建与拦截；`is_landing` 表示用其 `login.path` 作为入口；`auto_filter` 控制是否自动把正文中的原站 URL 替换成钓鱼域（1151-1159 行）。 |
| 24-32 | `SubFilter{ subdomain, domain, mime, regexp, replace, redirect_only, with_params }` | 一条响应正文替换规则。`subdomain`+`domain` 是触发替换的原站主机；`mime` 是生效的内容类型；`regexp`/`replace` 是查找与替换；`redirect_only` 表示只在会话已有 `RedirectURL` 时生效；`with_params` 要求 lure 参数至少命中其一（1103-1111 行）。 |
| 34-41 | `CookieAuthToken{ domain, name, re, http_only, optional, always }` | 一个待捕获的认证 Cookie。`name` 精确名或 `re` 正则；`optional` 不参与“是否抓齐”判定（session.go:93-130）；`always` 让 `OnResponse` 在令牌已完成后仍继续复制（1001 行附近）。 |
| 43-48 | `BodyAuthToken{ domain, path, name, search }` | 从响应正文提取的令牌：`domain` 是来源主机，`path` 是路径正则，`search` 是取值正则（取第一个捕获组），`name` 是 `Session.BodyTokens` 的键。 |
| 50-55 | `HttpAuthToken{ domain, path, name, header }` | 从响应请求的请求头取值的令牌，`header` 指定头名，`name` 是 `Session.HttpTokens` 的键（1020-1041 行用 `resp.Request.Header.Get`）。 |
| 57-61 | `PhishletVersion{ major, minor, build }` | 语义化版本的三段，`parseVersion` 解析 `min_ver`。 |
| 63-68 | `PostField{ tp, key_s, key, search }` | 表单凭据字段：`tp` 为 `post` 或 `json`，`key_s` 是未编译的键名文本，`key` 是键名正则，`search` 是值正则。用于 `username`、口令字段与 `custom`。 |
| 70-78 | `ForcePostSearch{ key, search }`、`ForcePostForce{ key, value }` | `force_post` 的条件（键名正则+取值正则）与强制写入的键值。 |
| 80-85 | `ForcePost{ path, search, force, tp }` | 对特定路径的请求：全部 `search` 条件成立时，把 `force` 里的键改成给定值；`tp` 只允许 `post`（702-704 行）。 |
| 87-90 | `LoginUrl{ domain, path }` | 入口主机与路径；`domain` 必须是某个代理主机的原站主机名（635-659 行）。 |
| 92-98 | `JsInject{ id, trigger_domains, trigger_paths, trigger_params, script }` | 满足触发域名/路径/参数时注入的脚本；`id` 用于 `/s/<sid>/<jsid>.js` 动态脚本端点（http_proxy.go:217-244）。 |
| 100-106 | `Intercept{ domain, path, http_status, body, mime }` | 命中域名与路径正则时直接返回配置的状态码和正文（http_proxy.go:863-874）。 |
| 108-134 | `Phishlet{ ... }` | 运行时对象。要点：`cookieAuthTokens` 是 `map[string][]*CookieAuthToken`（按域名分组），而 body/http 是 `map[string]*…`（按名称索引）；`username` 与口令字段是 `PostField`；`landing_path []string` 是旧字段（755-760 行仍会读入）；`customParams` 与 `isTemplate` 支撑参数化模板。 |

## 2. 配置反序列化结构与构造/清空（221-269 行）

- 221-235 `ConfigPhishlet`：与 YAML 一一对应的指针字段（`ProxyHosts *[]ConfigProxyHost` 等）。指针用于区分“字段缺失”（nil）与“空值”，这是后面必填校验能给出精确错误信息的前提。
- 237-248 `NewPhishlet`：先 `Clear()` 再 `LoadFromFile(site, path, customParams)`，出错即返回 nil 与错误，不做部分加载。
- 250-269 `Clear`：把切片、map 重置为空，并把 `username`/口令字段的 `key`、`search` 正则置 nil；`customParams` 新建 map，`isTemplate=false`。注意 `Name`/`ParentName`/`Author` 也清空，但 `login`、`js_inject`、`intercept`、`landing_path` 未在此处重置（属于代码事实，影响仅限重复调用 `LoadFromFile` 的清空完整性，推断）。

## 3. `LoadFromFile` 逐段注释（271-762 行）

### 3.1 读取 YAML 与元数据（271-291 行）

```
271  func (p *Phishlet) LoadFromFile(site string, path string, customParams *map[string]string) error {
272      p.Clear()
274      c := viper.New()
275      c.SetConfigType("yaml")
276      c.SetConfigFile(path)
278      err := c.ReadInConfig()
283      p.Name = site
284      p.Path = path
286      p.Author = c.GetString("author")
287      p.RedirectUrl = c.GetString("redirect_url")
288      p.Version, err = p.parseVersion(c.GetString("min_ver"))
```

- `site` 是 phishlet 名（来自文件名，main.go:147-169），`path` 是 YAML 路径。`RedirectUrl` 是会话完成后默认跳转目标，可被 lure 覆盖（http_proxy.go:339-460 的摘要在 4 节）。`min_ver` 解析失败立即返回错误。

### 3.2 版本门槛与字段迁移提示（292-310 行）

- 292-304：`min_ver` 低于 `2.2.0` 时报错，并把旧格式到 2.2.0 的改名清单写进错误消息（`hostname→triggers_on`、`sub→orig_sub`、`user_regex→username`、`re→search`、凭据移入 `credentials` 段、加 `type`）。这既是兼容层，也是 phishlet 格式历史的一手说明。
- 305-310：低于 `2.3.0` 时要求把 `landing_path` 换成 `login`。因此在 3.0 代码上能加载的 phishlet 至少声明 `min_ver: 2.3.0`。

### 3.3 参数模板（312-375 行）

- 312-316：`c.Unmarshal(&fp)`。
- 318-321：`params` 非空即 `isTemplate=true`。
- 322-353：传入 `customParams` 时，按 `params` 声明的名称建默认值表；未知键告警并删除；`required: true` 且未提供的键报 `missing custom parameter values during initalization`；全部通过则 `isTemplate=false`、`customParams=params`。
- 354-365：未传 `customParams` 时，为每个参数登记值：必填的标成 `(required)`，否则取 `default`。此时 `isTemplate` 保持 true。
- 367-374 是被注释掉的旧实现（保留在源码中）。

参数值如何展开见 `paramVal`（不在本次归档范围；由 410、461、541 等调用点可知它把模板变量替换成 `customParams` 中的值）。

### 3.4 必填段与 `proxy_hosts`（377-434 行）

```
377  if fp.ProxyHosts == nil { return fmt.Errorf("missing `proxy_hosts` section") }
380  if fp.AuthTokens == nil { return fmt.Errorf("missing `auth_tokens` section") }
383  if fp.Credentials == nil { return fmt.Errorf("missing `credentials` section") }
389  if fp.Credentials.Password == nil { return fmt.Errorf("credentials: missing `...` section") }
392  if fp.LoginItem == nil { return fmt.Errorf("missing `login` section") }
```

- 377-394：依次要求 `proxy_hosts`、`auth_tokens`、`credentials`（含 `username` 与口令两段）、`login`。
- 396-411：每个 `proxy_hosts` 项必须有 `phish_sub`、`orig_sub`、`domain`；`auto_filter` 缺省 `true`；所有字符串经 `paramVal` 后交给 `addProxyHost(..., ph.Session, ph.IsLanding, auto_filter)`。
- 412-414：列表为空报错。
- 415-424：若没有任何项显式声明 `handle_session`，**第一个**代理主机被设为 `handle_session=true`。
- 425-434：若没有任何项声明 `is_landing`，第一个代理主机被设为 `is_landing=true`。

这两条缺省规则意味着“只写一个 proxy_hosts 项也能工作”，同时决定了会话 Cookie 会挂在哪个子域（见 http_proxy.go 会话逻辑）。

### 3.5 `sub_filters` 与 `js_inject`（436-488 行）

- 436-465：`sub_filters` 可缺省；每项必填 `triggers_on`（存入 `sf.Hostname`）、`orig_sub`（`sf.Sub`）、`domain`、`mimes`、`search`、`replace`；`with_params` 缺省为空切片；每个 `mimes` 元素和其余字符串均过 `paramVal`，最后交 `addSubFilter`。
- 466-488：`js_inject` 可缺省；每项要求 `trigger_domains` 非 nil（468-470 行）；另有 `trigger_paths`、`trigger_params`、`script`、`id`，交 `addJsInject`。

### 3.6 `intercept`（489-519 行）

- 每项必填非空 `domain`（原站方向主机名）、正则 `path`、整数 `http_status`；可选 `body`、`mime`。该规则在请求阶段生效（http_proxy.go:863-874），即**不需要**回源就能替换某个接口的响应。

### 3.7 `auth_tokens`（521-582 行）

```
521  for _, at := range *fp.AuthTokens {
522      ttype := "cookie"
523      if at.Type != nil { ttype = *at.Type }
526      if !stringExists(ttype, AUTH_TOKEN_TYPES) { return fmt.Errorf("auth_tokens: invalid token type: %s", ttype) }
529      switch ttype {
530      case "cookie": ... p.addCookieAuthTokens(p.paramVal(*at.Domain), *at.Keys)
545      case "body":   ... p.addBodyAuthToken(p.paramVal(*at.Domain), p.paramVal(*at.Path), p.paramVal(*at.Name), p.paramVal(*at.Search))
563      case "http":   ... p.addHttpAuthToken(p.paramVal(*at.Domain), p.paramVal(*at.Path), p.paramVal(*at.Name), p.paramVal(*at.Header))
```

- 默认类型 `cookie`；cookie 变体要求 `domain`+`keys`（每个 key 过 `paramVal` 编译为正则）；body 变体要求 `domain`/`path`/`name`/`search`；http 变体要求 `domain`/`path`/`name`/`header`。任何必填缺失都返回带变体名的错误。`addCookieAuthTokens` 等三个函数体不在本次归档文件内，它们决定编译后的正则/域名归一化细节，本文不展开。

### 3.8 `auth_urls` 与凭据字段（583-633 行）

- 583-589：`auth_urls` 每条经 `paramVal` 后 `regexp.Compile`，存入 `p.authUrls`。它决定“以授权完成 URL 判定会话完成”这条路径（http_proxy.go:876-886、1194-1229）。
- 591-602：`credentials.username` 与口令字段的 `key`、`search` 必须存在。
- 604-622：四个值分别经 `paramVal` 编译为正则，存入 `PostField.key`/`.search`。
- 624-631：`tp` 缺省 `"post"`；另有 `"json"` 分支在请求链处理（http_proxy.go:686-721）。
- 632-633：`key_s` 保存 `paramVal` 后的原始键名文本。请求链对表单/JSON 键名的匹配用的是正则 `key`（http_proxy.go:770、780 行），`key_s` 只用于自定义凭据的日志与落库字段名（http_proxy.go:794-796）。

### 3.9 `login`（635-667 行）

- 635-644：`domain` 必填且非空。
- 645-659：`login.domain` 必须不区分大小写地等于某个 `proxyHost` 的 `orig_subdomain + "." + domain`（`orig_subdomain` 为空时就是 `domain`）。因此登录入口必须落在已声明的原站主机上。
- 661-667：`path` 经 `paramVal`，空则 `/`，无前导 `/` 则补上。

### 3.10 `custom` 与 `force_post`（669-760 行）

- 669-694：`custom` 凭据字段每项必填 `key`、`search`，编译为正则，`tp` 缺省 `post`，`key_s` 保存原文，追加到 `p.custom`。
- 696-753：`force_post`：`path` 非空（699-701）；`type` 必须为 `"post"`（702-704，其他值直接报 `unknown type - only 'post' is currently supported`）；`force` 非空（705-707）；`path` 编译为正则；`search` 每项要有 `key`、`search` 并编译；`force` 每项要有 `key`、`value`，均过 `paramVal`（746-747），追加到 `p.forcePost`。
- 755-760：旧的 `landing_path` 仍被读入并逐个 `paramVal`。

## 4. 示例配置逐行注释（phishlets/example.yaml）

归档副本共 20 行，逐行如下（行号据归档文件，原文照录）：

```yaml
1  min_ver: '3.0.0'
2  proxy_hosts:
3    - {phish_sub: 'academy', orig_sub: 'academy', domain: 'breakdev.org', session: true, is_landing: true, auto_filter: true}
4  sub_filters:
5    - {triggers_on: 'breakdev.org', orig_sub: 'academy', domain: 'breakdev.org', search: 'something_to_look_for', replace: 'replace_it_with_this', mimes: ['text/html']}
6  auth_tokens:
7    - domain: '.academy.breakdev.org'
8      keys: ['cookie_name']
9  credentials:
10   username:
11     key: 'email'
12     search: '(.*)'
13     type: 'post'
14   <口令字段>:
15     key: '<口令字段>'
16     search: '(.*)'
17     type: 'post'
18 login:
19   domain: 'academy.breakdev.org'
20   path: '/evilginx-mastery'
```

（第 14-15 行的 YAML 键在原文件中是表示口令的英文单词，本环境会自动替换为占位符，故用 `<口令字段>` 表示；`type` 的值都是 `post`，说明示例只演示表单编码路径。）

- 1：`min_ver: '3.0.0'`，通过 292-310 行的 2.2.0 与 2.3.0 两个门槛。
- 2-3：单个代理主机，一行流式映射；钓鱼侧与原站侧都是 `academy.breakdev.org`；`session`/`is_landing`/`auto_filter` 全为 true。由于只有一个主机，与 415-434 行的缺省规则结果一致。
- 4-5：一条 `text/html` 替换规则：在触发主机 `breakdev.org`、原站子域 `academy` 的 HTML 中把 `something_to_look_for` 换成 `replace_it_with_this`。这是 SubFilter 机制的最小演示，不是真实站点规则。
- 6-8：`auth_tokens` 缺省类型 `cookie`，捕获域 `.academy.breakdev.org` 下名为 `cookie_name` 的 Cookie（前导点表示含子域）。捕获后由 session.go:73-91 存入 `Session.CookieTokens`，并参与 93-130 行的“抓齐”判定。
- 9-17：`credentials` 的 `username` 与口令两段：`key` 分别为 `email` 与口令字段名，`search` 都是 `(.*)`，`type` 都是 `post`；对应 591-633 行的校验与编译。
- 18-20：`login.domain: 'academy.breakdev.org'` 等于代理主机的 `orig_subdomain+"."+domain`（635-659 行校验通过）；`path: '/evilginx-mastery'` 是入口路径。

## 5. 许可与版本

- 原文：kgretzky/evilginx2 @ `4c0988a1d9db4d172a185e979a38bfd0efdb5830`，BSD-3 风格许可（[上游原文/evilginx2/LICENSE](../上游原文/evilginx2/LICENSE)）。
- 本注释为原创分析，按项目约定采用 MIT 许可；取得日期 2026-12-20。