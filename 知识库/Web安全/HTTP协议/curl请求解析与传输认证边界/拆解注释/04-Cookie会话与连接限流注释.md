# 拆解注释 04：Cookie、HSTS、连接超时与限流

本篇围绕 curl 标签 `curl-8_24_0`（annotated tag 对象 `c380a273054602bca11c99541e31e14b8570a5e4`，解引用提交 `e84766b621302deca6061aa5687a24e73bfaabbe`，提交日期 2026-12-09）的 Cookie 与 HSTS 实现 `lib/cookie.c`、`lib/hsts.c`、连接超时 `lib/connect.c` 与 `lib/connect.h`、限速 `lib/ratelimit.c`、进度检查 `lib/progress.c`、暂停写缓冲 `lib/cw-out.c`、下载写入 `lib/sendf.c`、动态缓冲 `lib/curlx/dynbuf.c`、multi 清理 `lib/multi.c` 与连接池上限 `lib/conncache.c`，节选 22 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/curl-8_24_0/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；归档文件无 CR、行尾为 LF。全部内容为静态阅读，未安装、未编译、未启动或执行 curl、libcurl、任何依赖或测试，结论未执行、未实测。

## 一、Cookie 与 HSTS 存储及匹配边界

### 1. Cookie 过期时间的 400 天上限

原文件 `lib/cookie.c` L46-76：
```c
#define COOKIES_MAXAGE (400 * 24 * 3600)

/* struct to hold information about a single cookie while parsing */
struct tempcookie {
  struct Curl_str name;
  struct Curl_str value;
  struct Curl_str domain;
  struct Curl_str path;
  curl_off_t expires;
  BIT(tailmatch);
  BIT(secure);
  BIT(httponly);
  BIT(prefix_secure);
  BIT(prefix_host);
  BIT(maxage); /* a Max-Age attribute was used */
};

/* Make sure cookies never expire further away in time than 400 days into the
   future. (from RFC6265bis draft-19)

   For the sake of easier testing, align the capped time to an even 60 second
   boundary. */
static void cap_expires(time_t now, struct tempcookie *co)
{
  if(co->expires && (TIME_T_MAX - COOKIES_MAXAGE - 30) > now) {
    timediff_t cap = now + COOKIES_MAXAGE;
    if(co->expires > cap) {
      cap += 30;
      co->expires = (cap / 60) * 60;
    }
  }
```

`COOKIES_MAXAGE` 定义为 400 天对应的秒数，`cap_expires()` 把过大的过期时间截断到 `now + COOKIES_MAXAGE`，并防止时间加法溢出。浏览器通行做法同样限制 Cookie 生命周期，避免服务端下发超长 Max-Age 使持久状态长期滞留。

### 2. 首个 name=value 对的长度上限与前缀识别

原文件 `lib/cookie.c` L414-443：
```c
static bool parse_first_pair(struct Curl_easy *data, struct tempcookie *co,
                             struct Curl_str *cookie,
                             struct Curl_str *name,
                             struct Curl_str *val,
                             bool sep)
{
  /* The first name/value pair is the actual cookie name */
  if(!sep || !curlx_strlen(name)) {
    infof(data, "invalid cookie, dropped");
    return FALSE;
  }

  /*
   * Check for too long individual name or contents. Chrome and Firefox
   * support 4095 or 4096 bytes combo
   */
  if((curlx_strlen(name) + curlx_strlen(val)) > MAX_NAME) {
    infof(data, "oversized cookie dropped, name/val %zu + %zu bytes",
          curlx_strlen(name), curlx_strlen(val));
    return FALSE;
  }

  /* Check if we have a reserved prefix set. */
  if(!strncmp("__Secure-", curlx_str(name), 9))
    co->prefix_secure = TRUE;
  else if(!strncmp("__Host-", curlx_str(name), 7))
    co->prefix_host = TRUE;

  cookie[COOKIE_NAME] = *name;
  cookie[COOKIE_VALUE] = *val;
```

`parse_first_pair()` 检查名称、值与组合长度是否超过 `MAX_NAME`，超限时丢弃该 Cookie；同时识别名称前缀 `__Secure-` 与 `__Host-`，分别记录到临时标志，供后续写入阶段执行更严格的属性要求。前缀检查发生在解析早期，避免合法外观被后续拼装掩盖。

### 3. Cookie 域匹配、前导点与无 PSL 约束

原文件 `lib/cookie.c` L447-497：
```c
static bool parse_domain(struct Curl_easy *data, struct tempcookie *co,
                         struct Curl_str *cookie_domain,
                         struct Curl_str *val,
                         const char **domainp)
{
  bool is_ip;
  const char *domain = *domainp;
  const char *v = curlx_str(val);
  /*
   * Now, we make sure that our host is within the given domain, or
   * the given domain is not valid and thus cannot be set.
   */

  if('.' == *v)
    curlx_str_nudge(val, 1);

#ifndef USE_LIBPSL
  /*
   * Without PSL we do not know when the incoming cookie is set on a
   * TLD or otherwise "protected" suffix. To reduce risk, we require a
   * dot OR the exact hostname being "localhost".
   */
  if(bad_domain(curlx_str(val), curlx_strlen(val))) {
    *domainp = ":";
    domain = ":";
  }
#endif

  is_ip = Curl_is_ipaddr(domain ? domain : curlx_str(val));

  if(!domain ||
     (is_ip &&
      !strncmp(curlx_str(val), domain, curlx_strlen(val)) &&
      (curlx_strlen(val) == strlen(domain))) ||
     (!is_ip && cookie_tailmatch(curlx_str(val),
                                 curlx_strlen(val), domain, strlen(domain)))) {
    *cookie_domain = *val;
    if(!is_ip)
      co->tailmatch = TRUE; /* we always do that if the domain name was
                               given */
  }
  else {
    /*
     * We did not get a tailmatch and then the attempted set domain is
     * not a domain to which the current host belongs. Mark as bad.
     */
    infof(data, "skipped cookie with bad tailmatch domain: %.*s",
          (int)curlx_strlen(val), curlx_str(val));
    return FALSE;
  }
  return TRUE;
```

`parse_domain()` 去掉前导点并处理 IP 与域名区别：IP 地址只能精确匹配，域名通过 `cookie_tailmatch()` 做后缀匹配。未启用 PSL 时用 `bad_domain()` 要求域名至少包含一个点或为 localhost，拒绝过宽域；不匹配时记录 `skipped cookie with bad tailmatch domain` 并丢弃。

### 4. cookie_accept 阻止非安全 Cookie 覆盖安全 Cookie

原文件 `lib/cookie.c` L954-1015：
```c
static bool cookie_accept(struct Curl_easy *data,
                          const struct tempcookie *co,
                          const struct CookieInfo *ci,
                          const size_t myhash,
                          const int flags,
                          struct Cookie **replacep)
{
  bool replace_old = FALSE;
  struct Curl_llist_node *replace_n = NULL;
  struct Curl_llist_node *n;
  const char *name = curlx_str(&co->name);
  const size_t nlen = curlx_strlen(&co->name);
  const char *domain = curlx_str(&co->domain);
  const size_t dlen = curlx_strlen(&co->domain);
  for(n = Curl_llist_head(&ci->cookielist[myhash]); n; n = Curl_node_next(n)) {
    struct Cookie *clist = Curl_node_elem(n);
    if((clist->name[0] == name[0]) && (nlen == strlen(clist->name)) &&
       !memcmp(clist->name, name, nlen)) {
      /* the names are identical */
      if(clist->secure && !co->secure && !(flags & COOKIE_SECURE) &&
         clist->path && curlx_strlen(&co->path)) {
        bool matching_domains = FALSE;

        if(clist->domain && dlen) {
          if(cookie_tailmatch(clist->domain, strlen(clist->domain),
                              domain, dlen) ||
             cookie_tailmatch(domain, dlen,
                              clist->domain, strlen(clist->domain)))
            /* The existing one is a tail of the new or vice versa */
            matching_domains = TRUE;
        }
        else if(!clist->domain && !dlen)
          matching_domains = TRUE;

        if(matching_domains) {
          size_t cllen;
          const char *sep = NULL;

          /*
           * A non-secure cookie may not overlay an existing secure cookie.
           * For an existing cookie "a" with path "/login", refuse a new
           * cookie "a" with for example path "/login/en", while the path
           * "/loginhelper" is ok.
           */

          DEBUGASSERT(clist->path[0]);
          if(clist->path[0])
            sep = strchr(clist->path + 1, '/');
          if(sep)
            cllen = sep - clist->path;
          else
            cllen = strlen(clist->path);

          if((cllen <= curlx_strlen(&co->path)) &&
             !strncmp(clist->path, curlx_str(&co->path), cllen)) {
            infof(data, "cookie '%s' for domain '%.*s' dropped, would "
                  "overlay an existing cookie", clist->name,
                  (int)dlen, domain);
            return FALSE;
          }
        }
      }
```

当已有同名同域同路径的 secure Cookie 时，来自非安全上下文的 Set-Cookie 不得覆盖它；函数比较 secure 位、创建时间与过期状态，决定替换、保留或丢弃。还处理 HttpOnly 与 live/file 来源差异，使磁盘加载的旧 Cookie 不会压过本次会话中新收到的值。

### 5. Curl_cookie_add 的前缀、PSL 与属性校验

原文件 `lib/cookie.c` L1118-1217：
```c
                         const char *domain,  /* default domain */
                         const char *path,    /* full path used when this
                                                 cookie is set, used to get
                                                 default path for the cookie
                                                 unless set */
                         const int flags)
{
  struct tempcookie cookie;
  struct Cookie *real;
  struct Cookie *replace = NULL;
  size_t myhash;
  CURLcode result;
  unsigned int replacetime = 0;
  bool okay;
  bool iponly;

  DEBUGASSERT(data);
  DEBUGASSERT(MAX_SET_COOKIE_AMOUNT <= 255); /* counter is an unsigned char */
  if(data->req.setcookies >= MAX_SET_COOKIE_AMOUNT)
    return CURLE_OK; /* silently ignore */

  memset(&cookie, 0, sizeof(cookie));

  if(flags & COOKIE_HTTPHEADER)
    result = parse_cookie_header(data, &cookie, &okay,
                                 lineptr, domain, path,
                                 flags & COOKIE_SECURE);
  else
    result = parse_netscape(&cookie, ci, &okay, lineptr,
                            flags & COOKIE_SECURE);

  if(result || !okay)
    return result;

  if(cookie.prefix_secure && !cookie.secure)
    /* The __Secure- prefix only requires that the cookie be set secure */
    return result;

  iponly = curlx_strlen(&cookie.domain) ? host_is_ipnum(&cookie.domain) :
    FALSE;

  if(!iponly && !(flags & COOKIE_NOPSL) &&
     is_public_suffix(data, &cookie, domain))
    return result;

  if(cookie.prefix_host) {
    /*
     * The __Host- prefix requires the cookie to be secure, have a "/" path
     * and not have a domain set.
     */
    if(cookie.secure && curlx_strlen(&cookie.path) &&
       curlx_str_cmp(&cookie.path, "/") && !cookie.tailmatch)
      ;
    else
      return result;
  }

  if(!ci->running &&                /* read from a file */
     (flags & COOKIE_NOSESSION) &&  /* clean session cookies */
     !cookie.expires)               /* this is a session cookie */
    return result;

  /*
   * Now we have parsed the incoming line, we must now check if this supersedes
   * an already existing cookie, which it may if the previous have the same
   * domain and path as this.
   */
  if(ci->running)
    remove_expired(ci);

  myhash = iponly ? 0 : cookiehash(&cookie.domain);
  if(!cookie_accept(data, &cookie, ci, myhash, flags |
                    (ci->running ? COOKIE_LIVE : 0), &replace))
    return result;

  /* clone the temp cookie into a real one */
  real = cookiedup(&cookie);
  if(!real)
    return CURLE_OUT_OF_MEMORY;

  if(replace) {
    replacetime = replace->creationtime;
    Curl_node_remove(&replace->node);
    curlx_free(replace);
  }

  real->livecookie = ci->running || (flags & COOKIE_LIVE);

  /* use the time from the cookie this replaces, or get a new one */
  real->creationtime = replacetime ? replacetime : ++ci->lastct;

  /* add this cookie to the list */
  Curl_llist_append(&ci->cookielist[myhash], real, &real->node);

  if(ci->running)
    /* Only show this when NOT reading the cookies from a file */
    infof(data, "%s cookie %s=\"%s\" for domain %s, path %s, "
          "expire %" FMT_OFF_T,
          replacetime ? "Replaced" : "Added", real->name, real->value,
          real->domain, real->path, real->expires);
```

写入 Cookie 时，`__Secure-` 前缀要求带 secure 属性；`__Host-` 前缀要求 secure、路径为 `/` 且不设 Domain；启用 libpsl 时查询公开后缀列表，若域本身是公后缀则禁止域后缀匹配或直接拒绝，PSL 查询失败也按失败关闭处理。上述规则在真正插入 Cookie 列表前执行。

### 6. 安全上下文定义与 Cookie 发送匹配

原文件 `lib/cookie.c` L1435-1506：
```c
bool Curl_secure_context(struct Curl_easy *data, const char *host,
                         const size_t hlen)
{
  return Curl_xfer_is_secure(data) ||
    (!data->info.used_proxy &&
     (((hlen == 9) && curl_strnequal("localhost", host, 9)) ||
      ((hlen == 9) && !memcmp(host, "127.0.0.1", 9)) ||
      ((hlen == 3) && !memcmp(host, "::1", 3))));
}

/*
 * Curl_cookie_getlist
 *
 * For a given host and path, return a linked list of cookies that the client
 * should send to the server if used now.
 *
 * This MUST be a read-only operation, do NOT update the cookie list in this
 * function. For example. this function must not expire old cookies, just
 * avoid them.
 *
 * It shall only return cookies that have not expired.
 *
 * 'okay' is TRUE when there is a list returned.
 */
CURLcode Curl_cookie_getlist(struct Curl_easy *data,
                             bool *okay,
                             const char *hostp,
                             struct Curl_llist *list)
{
  size_t matches = 0;
  bool is_ip = FALSE;
  size_t myhash = 0;
  struct Curl_llist_node *n;
  bool secure;
  const struct CookieInfo *ci = data->cookies;
  const char *path = data->state.up.path;
  CURLcode result = CURLE_OK;
  struct Curl_str host;
  curl_off_t now;
  *okay = FALSE;

  Curl_llist_init(list, NULL);

  curlx_str_assign(&host, hostp, strlen(hostp));
  secure = Curl_secure_context(data, hostp, curlx_strlen(&host));
  if(!host_is_ipnum(&host))
    myhash = cookiehash(&host);
  else
    is_ip = TRUE;

  if(!ci || !Curl_llist_count(&ci->cookielist[myhash]))
    return CURLE_OK; /* no cookie struct or no cookies in the struct */

  now = (curl_off_t)time(NULL);

  for(n = Curl_llist_head(&ci->cookielist[myhash]); n; n = Curl_node_next(n)) {
    struct Cookie *co = Curl_node_elem(n);

    if(co->expires && (co->expires < now))
      continue;

    /* if the cookie requires we are secure we must only continue if we are! */
    if(co->secure ? secure : TRUE) {

      /* now check if the domain is correct */
      if(!co->domain[0] ||
         (co->tailmatch && !is_ip &&
          cookie_tailmatch(co->domain, strlen(co->domain),
                           curlx_str(&host), curlx_strlen(&host))) ||
         ((!co->tailmatch || is_ip) && curl_strequal(hostp, co->domain))) {
        /*
         * the right part of the host matches the domain stuff in the
```

`Curl_secure_context()` 判断传输是否安全：安全连接或主机为 localhost 时返回真；`Curl_cookie_getlist()` 仅在这个安全上下文里允许发送 secure Cookie，再按域名、路径与过期时间筛选并输出匹配列表。因此明文 HTTP 请求即使主机名相同也拿不到 secure Cookie，localhost 例外是文档明示的行为。

### 7. Netscape Cookie 文件格式输出

原文件 `lib/cookie.c` L1652-1672：
```c
static char *get_netscape_format(const struct Cookie *co)
{
  return curl_maprintf(
    "%s"               /* httponly preamble */
    "%s%s\t"           /* domain */
    "%s\t"             /* tailmatch */
    "%s\t"             /* path */
    "%s\t"             /* secure */
    "%" FMT_OFF_T "\t" /* expires */
    "%s\t"             /* name */
    "%s",              /* value */
    co->httponly ? "#HttpOnly_" : "",
    /*
     * Make sure all domains are prefixed with a dot if they allow
     * tailmatching. This is Mozilla-style.
     */
    (co->tailmatch && co->domain && co->domain[0] != '.') ? "." : "",
    co->domain ? co->domain : "unknown",
    co->tailmatch ? "TRUE" : "FALSE",
    co->path ? co->path : "/",
    co->secure ? "TRUE" : "FALSE",
```

`get_netscape_format()` 生成制表符分隔的 Netscape Cookie 行，按域、子域标志、路径、安全标志、过期、名称、值七个字段输出，并在 HttpOnly 标志存在时给域加上 `#HttpOnly_` 前缀。写出与重新加载共享该格式，使 HttpOnly 信息在持久化往返后仍可恢复。

### 8. HSTS 解析的字段与时限常量

原文件 `lib/hsts.c` L41-50：
```c
#define MAX_HSTS_LINE    4095
#define MAX_HSTS_HOSTLEN 2048
#define MAX_HSTS_DATELEN 17
#define UNLIMITED        "unlimited"

#define CAP_HSTS_MAX_AGE (2*365*24*3600) /* two years cap */

#if defined(DEBUGBUILD) || defined(UNITTESTS)
/* to play well with debug builds, we can *set* a fixed time this will
   return */
```

HSTS 头解析限制单行 4095 字节、主机名 2048 字节、日期 17 字节，并把 max-age 上限设为两年（`2*365*24*3600` 秒）。这些常量约束头值解析与存储长度，避免超长头或极大 max-age 带来资源与持久化问题。

### 9. Curl_hsts_parse 对 max-age 与 includeSubDomains 的处理

原文件 `lib/hsts.c` L235-332：
```c
CURLcode Curl_hsts_parse(struct hsts *h, const char *hostname,
                         const char *header)
{
  const char *p = header;
  curl_off_t expires = 0;
  bool gotma = FALSE;
  bool gotinc = FALSE;
  bool subdomains = FALSE;
  struct stsentry *sts;
  time_t now = time(NULL);
  size_t hlen = strlen(hostname);

  if(Curl_is_ipaddr(hostname))
    /* "explicit IP address identification of all forms is excluded."
       / RFC 6797 */
    return CURLE_OK;

  do {
    struct Curl_str word;
    struct Curl_str val = { 0 };
    int rc;
    bool assign = FALSE;

    do {
      curlx_str_passblanks(&p);
      if(*p == ';')
        p++;
      else
        break;
    } while(1);
    if(curlx_str_cspn(&p, &word, ";=\r\n \t"))
      break;

    curlx_str_passblanks(&p);
    if(!curlx_str_single(&p, '=')) {
      assign = TRUE;
      curlx_str_passblanks(&p);

      if(*p == '\"') {
        if(curlx_str_quotedword(&p, &val, MAX_HSTS_LINE))
          break;
      }
      else {
        if(curlx_str_cspn(&p, &val, ", ;\r\n"))
          break;
      }
    }

    if(assign && curlx_str_casecompare2(&word, STRCONST("max-age"))) {
      const char *vp = curlx_str(&val);
      if(gotma)
        return CURLE_BAD_FUNCTION_ARGUMENT;
      rc = curlx_str_number(&vp, &expires, CAP_HSTS_MAX_AGE);
      if(rc == STRE_OVERFLOW)
        expires = CAP_HSTS_MAX_AGE;
      else if(rc)
        /* invalid max-age */
        return CURLE_BAD_FUNCTION_ARGUMENT;

      gotma = TRUE;
    }
    else if(curlx_str_casecompare2(&word, STRCONST("includesubdomains"))) {
      if(gotinc)
        return CURLE_BAD_FUNCTION_ARGUMENT;
      subdomains = TRUE;
      gotinc = TRUE;
    }
  } while(*p);

  if(!gotma)
    /* max-age is mandatory */
    return CURLE_BAD_FUNCTION_ARGUMENT;

  if(!expires) {
    /* remove the entry if present verbatim (without subdomain match) */
    sts = hsts_check(h, hostname, hlen, FALSE);
    if(sts) {
      Curl_node_remove(&sts->node);
      hsts_free(sts);
    }
    return CURLE_OK;
  }

  if(CURL_OFF_T_MAX - now < expires)
    /* would overflow, use maximum value */
    expires = CURL_OFF_T_MAX;
  else
    expires += now;

  /* check if it already exists */
  sts = hsts_check(h, hostname, hlen, FALSE);
  if(sts) {
    /* update these fields */
    sts->expires = expires;
    sts->includeSubDomains = subdomains;
  }
  else
    return hsts_create(h, hostname, hlen, subdomains, expires);
```

解析 `Strict-Transport-Security` 时逐 token 识别 `max-age` 与 `includeSubDomains`，`max-age` 为必需项且数值被截断到上限；无效或缺失时返回错误。已有条目会被更新或合并子域标志，max-age 为零或已过期时删除现有条目，最后写入新的主机级策略。

## 二、连接超时与传输限速

### 10. 连接超时与总超时的最小值计算

原文件 `lib/connect.c` L98-157：
```c
/* Milliseconds left of the connect timeout. */
static timediff_t connect_left_ms(struct Curl_easy *data,
                                  const struct curltime *pnow)
{
  timediff_t timeout_ms = (data->set.connecttimeout > 0) ?
    data->set.connecttimeout : DEFAULT_CONNECT_TIMEOUT;
  timediff_t elapsed_ms =
    curlx_ptimediff_ms(pnow, &data->conn->created) -
    data->conn->connect_start_ms;
  timediff_t left_ms = timeout_ms - elapsed_ms;
  DEBUGASSERT(data->conn->connect_start_ms >= 0);
  return left_ms ? left_ms : -1; /* 0 is "no limit", fake 1 ms expiry */
}

/* Common code for timeleft_now_ms() and Curl_timeleft_total_now_ms():
   `with_connect` controls whether the connect timeout is considered. */
static timediff_t timeleft_now_ms_int(struct Curl_easy *data,
                                      const struct curltime *pnow,
                                      bool with_connect)
{
  struct Curl_cfchain *chain = data->conn ?
                               &data->conn->chain : NULL;
  timediff_t timeleft_ms = 0;
  timediff_t ctimeleft_ms = 0;

  if(chain && CURL_CFCHAIN_IN_SHUTDOWN(chain))
    return Curl_cshutdn_timeleft_ms(data, chain);
  else if(with_connect && Curl_is_connecting(data)) {
    /* transfer has not reached DO phase yet */
    timediff_t ctimeout_ms = (data->set.connecttimeout > 0) ?
      data->set.connecttimeout : DEFAULT_CONNECT_TIMEOUT;
    ctimeleft_ms = ctimeout_ms -
      Curl_pgrs_since_ms(data, pnow, TIMER_STARTSINGLE);
    if(!ctimeleft_ms)
      ctimeleft_ms = -1; /* 0 is "no limit", fake 1 ms expiry */
  }
  else if(with_connect && data->conn && data->conn->connect_start_ms >= 0) {
    /* ongoing connect of filters, pbly FTP second socket */
    ctimeleft_ms = connect_left_ms(data, pnow);
  }
  else if(!data->set.timeout ||
          (data->set.connect_only && !Curl_is_connecting(data))) {
    /* no timeout in place, or a CONNECT_ONLY transfer that is done
       connecting: return "no limit" */
    return 0;
  }

  if(data->set.timeout) {
    timeleft_ms = data->set.timeout -
                  Curl_pgrs_since_ms(data, pnow, TIMER_STARTOP);
    if(!timeleft_ms)
      timeleft_ms = -1; /* 0 is "no limit", fake 1 ms expiry */
  }

  if(!ctimeleft_ms)
    return timeleft_ms;
  else if(!timeleft_ms)
    return ctimeleft_ms;
  return CURLMIN(ctimeleft_ms, timeleft_ms);
}
```

`connect_left_ms()` 使用连接超时（未配置则为 `DEFAULT_CONNECT_TIMEOUT`）减去已消耗的连接时间；`timeleft_now_ms_int()` 同时计算总超时剩余，并在两者都存在时取较小值。若处于关闭链状态则改查关闭超时；无超时或仅连接且已完成连接时返回 0 表示无限制。

### 11. 连接超时触发与错误码映射

原文件 `lib/connect.c` L419-435：
```c
      timediff_t timeout_ms = Curl_timeleft_now_ms(data, pnow);
      curl_socket_t sockfd = cf->chain->sock;
      int rc;

      if(timeout_ms < 0) {
        /* no need to continue if time already is up */
        failf(data, "connect timeout");
        result = CURLE_OPERATION_TIMEDOUT;
        goto out;
      }

      CURL_TRC_CF(data, cf, "Curl_conn_connect(block=1), do poll");
      Curl_pollset_reset(&ps);
      Curl_pollfds_reset(&cpfds);
      /* In general, we want to send after connect, wait on that. */
      if(sockfd != CURL_SOCKET_BAD)
        result = Curl_pollset_set_out_only(data, &ps, sockfd);
```

连接循环中每次检查剩余毫秒数，小于零时记录 `connect timeout` 并返回 `CURLE_OPERATION_TIMEDOUT`。后续等待时间取剩余时间与 1000 毫秒中的较小值，使超时能在下一次轮询及时被检测，而不是睡到完整一秒。

### 12. 默认连接超时 300000 毫秒

原文件 `lib/connect.h` L45-45：
```c
#define DEFAULT_CONNECT_TIMEOUT 300000 /* milliseconds == five minutes */
```

头文件定义 `DEFAULT_CONNECT_TIMEOUT` 为 300000 毫秒（五分钟）。当应用没有设置 `CURLOPT_CONNECTTIMEOUT` 或相关选项时，连接建立阶段按该默认值计时；它不是总传输超时，总超时由 `CURLOPT_TIMEOUT` 单独控制。

### 13. 限速令牌更新的最小步长

原文件 `lib/ratelimit.c` L29-75：
```c
#define CURL_RLIMIT_MIN_RATE    (4 * 1024)  /* minimum step rate */
#define CURL_RLIMIT_STEP_MIN_MS 2  /* minimum step duration */

static void rlimit_update(struct Curl_rlimit *r,
                          const struct curltime *pts)
{
  timediff_t elapsed_us, elapsed_steps;
  int64_t token_gain;

  DEBUGASSERT(r->rate_per_step);
  if((r->ts.tv_sec == pts->tv_sec) && (r->ts.tv_usec == pts->tv_usec))
    return;

  elapsed_us = curlx_ptimediff_us(pts, &r->ts);
  if(elapsed_us < 0) { /* not going back in time */
    DEBUGASSERT(0);
    return;
  }

  elapsed_us += r->spare_us;
  if(elapsed_us < r->step_us)
    return;

  /* we do the update */
  r->ts = *pts;
  elapsed_steps = elapsed_us / r->step_us;
  r->spare_us = elapsed_us % r->step_us;

  /* How many tokens did we gain since the last update? */
  if(r->rate_per_step > (INT64_MAX / elapsed_steps))
    token_gain = INT64_MAX;
  else {
    token_gain = r->rate_per_step * elapsed_steps;
  }

  if((INT64_MAX - token_gain) > r->tokens)
    r->tokens += token_gain;
  else
    r->tokens = INT64_MAX;

  /* Limit the token again by the burst rate (if set), so we
   * do not suddenly have a huge number of tokens after inactivity. */
  if(r->burst_per_step && (r->tokens > r->burst_per_step)) {
    r->tokens = r->burst_per_step;
  }
}

```

限速实现要求每次更新至少发放 `CURL_RLIMIT_MIN_RATE`（4 KiB）对应令牌，最小步进时间为 2 毫秒；`rlimit_update()` 依据经过时间补充令牌并把 `spare_us` 中不足一步的部分留下来。该设计用较大令牌步长减少高频计时开销，代价是短窗口内速率可能略高于目标。

### 14. 令牌排空、等待时间与负余额

原文件 `lib/ratelimit.c` L218-272：
```c
void Curl_rlimit_drain(struct Curl_rlimit *r, size_t tokens,
                       const struct curltime *pts)
{
  struct curltime ts;

  if(r->blocked || !r->rate_per_step)
    return;

  if(!pts) {
    curlx_pnow(&ts);
    pts = &ts;
  }
  rlimit_update(r, pts);
#if 8 <= SIZEOF_SIZE_T
  if(tokens > INT64_MAX) {
    r->tokens = INT64_MAX;
  }
  else
#endif
  {
    int64_t val = (int64_t)tokens;
    if((INT64_MIN + val) < r->tokens)
      r->tokens -= val;
    else
      r->tokens = INT64_MIN;
  }
}

/* @unittest 3216 */
timediff_t Curl_rlimit_wait_ms(struct Curl_rlimit *r,
                               const struct curltime *pts)
{
  timediff_t wait_us, elapsed_us;

  if(r->blocked || !r->rate_per_step)
    return 0;
  rlimit_update(r, pts);
  if(r->tokens > 0)
    return 0;

  /* How much time will it take tokens to become positive again?
   * Deduct `spare_us` and check against already elapsed time */
  wait_us = r->step_us - r->spare_us;
  if(r->tokens < 0) {
    curl_off_t debt_pct = ((-r->tokens) * 100 / r->rate_per_step);
    if(debt_pct)
      wait_us += (r->step_us * debt_pct / 100);
  }

  elapsed_us = curlx_ptimediff_us(pts, &r->ts);
  if(elapsed_us >= wait_us)
    return 0;
  wait_us -= elapsed_us;
  return (wait_us + 999) / 1000; /* in milliseconds */
}
```

`Curl_rlimit_drain()` 在未阻塞且速率非零时扣减令牌，并把极端值夹到 64 位边界；`Curl_rlimit_wait_ms()` 在令牌仍为正时返回 0，否则按步长剩余时间加上负令牌折算的债务时间计算等待，最后扣除已经流逝的时间并向上取整为毫秒。

### 15. 阻塞与解除阻塞对令牌的影响

原文件 `lib/ratelimit.c` L290-305：
```c
void Curl_rlimit_block(struct Curl_rlimit *r,
                       bool activate,
                       const struct curltime *pts)
{
  if(!activate == !r->blocked)
    return;

  r->ts = *pts;
  r->blocked = activate;
  if(!r->blocked) {
    /* Start rate limiting fresh. The amount of time this was blocked
     * does not generate extra tokens. */
    Curl_rlimit_start(r, pts, -1);
  }
  else {
    r->tokens = 0;
```

`Curl_rlimit_block()` 在状态未变化时直接返回；激活阻塞时把令牌清空，解除阻塞时重新开始限速周期。注释明确阻塞期间经过的时间不会积累额外令牌，因此暂停再恢复不会产生突发流量，也不会把暂停期间的额度补发出来。

### 16. 低速判定与每秒重查

原文件 `lib/progress.c` L130-166：
```c
UNITTEST CURLcode pgrs_speedcheck(struct Curl_easy *data,
                                  const struct curltime *pnow);
UNITTEST CURLcode pgrs_speedcheck(struct Curl_easy *data,
                                  const struct curltime *pnow)
{
  if(!data->set.low_speed_time || !data->set.low_speed_limit ||
     Curl_xfer_recv_is_paused(data) || Curl_xfer_send_is_paused(data))
    /* A paused transfer is not qualified for speed checks */
    return CURLE_OK;

  if(data->progress.current_speed >= 0) {
    if(data->progress.current_speed < data->set.low_speed_limit) {
      if(!data->state.keeps_speed.tv_sec)
        /* under the limit at this moment */
        data->state.keeps_speed = *pnow;
      else {
        /* how long has it been under the limit */
        timediff_t howlong =
          curlx_ptimediff_ms(pnow, &data->state.keeps_speed);

        if(howlong >= data->set.low_speed_time * 1000) {
          /* too long */
          failf(data, "Operation too slow. Less than %" FMT_OFF_T
                " bytes/sec transferred the last %u seconds",
                data->set.low_speed_limit, data->set.low_speed_time);
          return CURLE_OPERATION_TIMEDOUT;
        }
      }
    }
    else
      /* faster right now */
      data->state.keeps_speed.tv_sec = 0;
  }

  /* since low speed limit is enabled, set the expire timer to make this
     connection's speed get checked again in a second */
  Curl_expire_set(data, EXPIRE_SPEEDCHECK, 1000, pnow);
```

`pgrs_speedcheck()` 仅在低速时间与低速阈值都非零、且速度确实低于阈值时累计低速时长；达到阈值后记录失败原因并返回 `CURLE_OPERATION_TIMEDOUT`。每次检查都会以 1000 毫秒间隔重新调度 `EXPIRE_SPEEDCHECK`，使传输停顿时也能持续评估。

## 三、传输截断、缓冲与连接池回收

### 17. 交付字节的 max_filesize 检查

原文件 `lib/progress.c` L375-382：
```c
CURLcode Curl_pgrs_deliver_check(struct Curl_easy *data, size_t delta)
{
  if(data->set.max_filesize &&
     ((curl_off_t)delta > data->set.max_filesize - data->progress.deliver)) {
    failf(data, "Would have exceeded max file size");
    return CURLE_FILESIZE_EXCEEDED;
  }
  return CURLE_OK;
```

`Curl_pgrs_deliver_check()` 在配置了 `max_filesize` 时，把本步交付字节与已交付总量相加，超过上限立即返回 `CURLE_FILESIZE_EXCEEDED`。这项检查位于进度与交付路径中，与写入侧对 `maxdownload` 的截断配合，防止大响应绕过上限继续累计。

### 18. 暂停写缓冲超过上限返回 TOO_LARGE

原文件 `lib/cw-out.c` L347-360：
```c
static CURLcode cw_out_append(struct cw_out_ctx *ctx,
                              struct Curl_easy *data,
                              cw_out_type otype,
                              const char *buf, size_t blen)
{
  CURLcode result;

  CURL_TRC_WRITE(data, "[OUT] paused, buffering %zu more bytes (%zu/%d)",
                 blen, ctx->buffered_len, DYN_PAUSE_BUFFER);
  if(ctx->buffered_len + blen > DYN_PAUSE_BUFFER) {
    failf(data, "pause buffer not large enough -> CURLE_TOO_LARGE");
    return CURLE_TOO_LARGE;
  }

```

当写回调返回暂停而客户端缓冲还有数据时，`cw_out_append()` 追加新数据并检查累计长度是否超过 `DYN_PAUSE_BUFFER`；超出则记录 `pause buffer not large enough` 并返回 `CURLE_TOO_LARGE`。这把“应用暂停读取但服务器继续推送”的内存增长限制在有界范围。

### 19. 下载写入对 maxdownload 与 max_filesize 的截断

原文件 `lib/sendf.c` L227-291：
```c
  if(data->req.maxdownload != -1) {
    size_t wmax = get_max_body_write_len(data, data->req.maxdownload);
    if(nwrite > wmax) {
      excess_len = nbytes - wmax;
      nwrite = wmax;
    }

    if(nwrite == wmax) {
      data->req.download_done = TRUE;
    }

    if((type & CLIENTWRITE_EOS) && !data->req.no_body &&
       (data->req.size > data->req.bytecount)) {
      failf(data, "end of response with %" FMT_OFF_T " bytes missing",
            data->req.size - data->req.bytecount);
      return CURLE_PARTIAL_FILE;
    }
  }

  /* Error on too large filesize is handled below, after writing
   * the permitted bytes */
  if(data->set.max_filesize && !data->req.ignorebody) {
    size_t wmax = get_max_body_write_len(data, data->set.max_filesize);
    if(nwrite > wmax) {
      nwrite = wmax;
    }
  }

  if(!data->req.ignorebody && (nwrite || (type & CLIENTWRITE_EOS))) {
    result = Curl_cwriter_write(data, writer->next, type, buf, nwrite);
    CURL_TRC_WRITE(data, "download_write body(type=%x, blen=%zu) -> %d",
                   (unsigned int)type, nbytes, (int)result);
    if(result)
      return result;
  }

  /* Update stats, write and report progress */
  if(nwrite) {
    data->req.bytecount += nwrite;
    Curl_pgrs_download_inc(data, nwrite);
  }

  if(excess_len) {
    if(!data->req.ignorebody) {
      infof(data,
            "Excess found writing body:"
            " excess = %zu"
            ", size = %" FMT_OFF_T
            ", maxdownload = %" FMT_OFF_T
            ", bytecount = %" FMT_OFF_T,
            excess_len, data->req.size, data->req.maxdownload,
            data->req.bytecount);
      connclose(data->conn);
    }
  }
  else if((nwrite < nbytes) && !data->req.ignorebody) {
    failf(data, "Exceeded the maximum allowed file size "
          "(%" FMT_OFF_T ") with %" FMT_OFF_T " bytes",
          data->set.max_filesize, data->req.bytecount);
    return CURLE_FILESIZE_EXCEEDED;
  }

  return CURLE_OK;
}

```

`cw_download_write()` 分别按请求剩余 `maxdownload` 和 `max_filesize` 计算本次最多写入量，超过部分被截断或仅计数；当声明长度不符或超过文件大小上限时返回 `CURLE_FILESIZE_EXCEEDED` 或相应错误。这样即使服务器持续发送数据，回调也不会无限收到超出上限的正文。

### 20. 动态缓冲初始化、释放与超限失败

原文件 `lib/curlx/dynbuf.c` L39-125：
```c
void curlx_dyn_init(struct dynbuf *s, size_t toobig)
{
  DEBUGASSERT(s);
  DEBUGASSERT(toobig);
  DEBUGASSERT(toobig <= MAX_DYNBUF_SIZE); /* catch crazy mistakes */
  s->bufr = NULL;
  s->leng = 0;
  s->allc = 0;
  s->toobig = toobig;
#ifdef DEBUGBUILD
  s->init = DYNINIT;
#endif
}

/*
 * free the buffer and re-init the necessary fields. It does not touch the
 * 'init' field and thus this buffer can be reused to add data to again.
 * @unittest 1653
 */
void curlx_dyn_free(struct dynbuf *s)
{
  DEBUGASSERT(s);
  DEBUGASSERT(s->init == DYNINIT);
  curlx_safefree(s->bufr);
  s->leng = s->allc = 0;
}

/*
 * Store/append an chunk of memory to the dynbuf.
 */
static CURLcode dyn_nappend(struct dynbuf *s,
                            const unsigned char *mem, size_t len)
{
  size_t idx = s->leng;
  size_t a = s->allc;
  size_t fit = len + idx + 1; /* new string + old string + zero byte */

  /* try to detect if there is rubbish in the struct */
  DEBUGASSERT(s->init == DYNINIT);
  DEBUGASSERT(s->toobig);
  DEBUGASSERT(idx < s->toobig);
  DEBUGASSERT(!s->leng || s->bufr);
  DEBUGASSERT(a <= s->toobig);
  DEBUGASSERT(!len || mem);

  if(fit > s->toobig) {
    curlx_dyn_free(s);
    return CURLE_TOO_LARGE;
  }
  else if(!a) {
    DEBUGASSERT(!idx);
    /* first invoke */
    if(MIN_FIRST_ALLOC > s->toobig)
      a = s->toobig;
    else if(fit < MIN_FIRST_ALLOC)
      a = MIN_FIRST_ALLOC;
    else
      a = fit;
  }
  else {
    while(a < fit)
      a *= 2;
    if(a > s->toobig)
      /* no point in allocating a larger buffer than this is allowed to use */
      a = s->toobig;
  }

  if(a != s->allc) {
    void *p = curlx_realloc(s->bufr, a);
    if(!p) {
      curlx_dyn_free(s);
      return CURLE_OUT_OF_MEMORY;
    }
    s->bufr = p;
    s->allc = a;
  }

  if(len)
    memcpy(&s->bufr[idx], mem, len);
  s->leng = idx + len;
  s->bufr[s->leng] = 0;
  return CURLE_OK;
}

/*
 * Clears the string, keeps the allocation. This can also be called on a
 * buffer that already was freed.
```

`curlx_dyn_init()` 记录最大允许长度，`dyn_nappend()` 在追加前检查是否会超过该上限或 `MAX_DYNBUF_SIZE`；失败时记录错误并释放缓冲，避免留下部分增长状态。动态缓冲是头部收集、路径拼接、认证质询解析等路径的通用内存容器，其上限决定了这些解析的内存边界。

### 21. multi_done_locked 决定连接关闭或回池

原文件 `lib/multi.c` L644-675：
```c
static cpool_do_result multi_done_locked(struct Curl_easy *data,
                                         struct connectdata *conn,
                                         void *userdata,
                                         const struct curltime *pnow)
{
  struct multi_done_ctx *mdctx = userdata;

  (void)pnow;
  CURL_TRC_M(data, "multi_done_locked, in use=%u", conn->attached_xfers);
  if(CONN_INUSE(conn)) {
    /* Stop if still used. */
    CURL_TRC_M(data, "Connection still in use %u, no more multi_done now!",
               conn->attached_xfers);
    return CPOOL_DO_KEEP;
  }

  if(multi_conn_should_close(conn, data, (bool)mdctx->premature)) {
    CURL_TRC_M(data, "multi_done, terminating conn #%" FMT_OFF_T " to %s:%u, "
               "forbid=%d, close=%d, premature=%d, conn_multiplex=%d",
               conn->connection_id, conn->origin->user_hostname,
               conn->origin->port,
               data->set.reuse_forbid, conn->bits.close, mdctx->premature,
               Curl_conn_is_multiplex(conn));
    connclose(conn);
    return mdctx->premature ? CPOOL_DO_TERMINATE : CPOOL_DO_CLOSE;
  }
  else if(!Curl_conn_get_max_concurrent(data, conn)) {
    CURL_TRC_M(data, "multi_done, conn #%" FMT_OFF_T " to %s:%u was shutdown"
               " by server, not reusing", conn->connection_id,
               conn->origin->user_hostname, conn->origin->port);
    connclose(conn);
    return mdctx->premature ? CPOOL_DO_TERMINATE : CPOOL_DO_CLOSE;
```

传输结束时 `multi_done_locked()` 根据连接标志、复用条件与错误状态判断是否关闭连接；需要关闭时记录连接编号与对端，并标记关闭原因，否则把连接交还连接池。该决策影响 keep-alive 复用，也决定错误或认证失败后敏感连接是否继续留在池中。

### 22. 连接池总数与单主机上限淘汰

原文件 `lib/conncache.c` L473-540：
```c
static int cpool_check_limits(struct Curl_easy *data,
                              uint32_t max_total,
                              struct connectdata *to_add,
                              uint32_t max_host,
                              struct cpool_bundle *bundle,
                              const struct curltime *pnow)
{
  struct cpool *cpool = cpool_get_instance(data);
  struct cshutdn *cshutdn = data->multi ? &data->multi->cshutdn : NULL;
  struct Curl_easy *admin = NULL;

  if(!cpool)
    return CPOOL_LIMIT_OK;

  if(!max_total && !max_host)
    return CPOOL_LIMIT_OK;

  if(max_host) {
    size_t live = 0, shutdowns = 0;
    /* if we are at or above `dest_limit`, try to get rid of connections
     * in shutdown and, if that does not lower it, evict idle connections
     * from the pool. */
    admin = Curl_get_admin(data);
    if(bundle) {
      live = Curl_uint32_spbset_count(&bundle->ids);
      if(live >= max_host) {
        size_t over = live - max_host + 1;
        for(; over; --over) {
          struct connectdata *oldest_idle =
            cpool_bundle_get_oldest_idle(cpool, bundle, pnow);
          if(!oldest_idle)
            break;
          /* disconnect the old conn and continue */
          CURL_TRC_M(admin, "Shutting down connection #%" FMT_OFF_T
                     " to '%s' due to destination limit of %u",
                     oldest_idle->connection_id, oldest_idle->destination,
                     max_host);
          cpool_evict_conn(cpool, admin, oldest_idle);
        }
        live = Curl_uint32_spbset_count(&bundle->ids);
      }
    }
    if(cshutdn) {
      shutdowns = Curl_cshutdn_dest_count(cshutdn, to_add->destination);
      if(shutdowns && ((live + shutdowns) >= max_host)) {
        size_t over = live + shutdowns - max_host + 1;
        shutdowns -= Curl_cshutdn_close_oldest(cshutdn, admin,
                                               to_add->destination, over);
      }
    }
    /* We may not have gotten rid of as many connections as we wanted to */
    if((live + shutdowns) >= max_host)
      return CPOOL_LIMIT_DEST;
  }

  /* Internal transfers are outside the total limit */
  if(max_total && !data->state.internal) {
    size_t shutdowns = 0;
    uint32_t num_conns = Curl_uint32_tbl_count(&cpool->conns);

    if(!admin)
      admin = Curl_get_admin(data);
    if(num_conns >= max_total) {
      size_t over = num_conns - max_total + 1;
      for(; over; --over) {
        struct connectdata *oldest_idle =
          cpool_get_oldest_idle(cpool, pnow, 0);
        if(!oldest_idle)
```

`cpool_check_limits()` 在超过单主机或总连接上限时，优先关闭处于关闭流程中的连接，再淘汰最老的 idle 连接，直到计数低于上限；若无法腾出空间则返回对应上限错误。内部传输不计入总连接上限，避免管理类传输挤占用户连接池。
