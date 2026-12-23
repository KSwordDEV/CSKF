# 拆解注释 01：URL 解析、规范化与重定向

本篇围绕 curl 标签 `curl-8_24_0`（annotated tag 对象 `c380a273054602bca11c99541e31e14b8570a5e4`，解引用提交 `e84766b621302deca6061aa5687a24e73bfaabbe`，提交日期 2026-12-09）的 URL API 实现 `lib/urlapi.c`、内部结构 `lib/urlapi-int.h`、转义入口 `lib/escape.c`、IDN 转换 `lib/idn.c`、公共头 `include/curl/urlapi.h` 与语法说明 `docs/URL-SYNTAX.md`，节选 20 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/curl-8_24_0/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；归档文件无 CR、行尾为 LF。全部内容为静态阅读，未安装、未编译、未启动或执行 curl、libcurl、任何依赖或测试，结论未执行、未实测。

## 一、URL 解析差异、语法规范化与 API 边界

### 1. URL 解析器差异为何构成安全边界

原文件 `docs/URL-SYNTAX.md` L31-60：
```md
## Security

Due to the inherent differences between URL parser implementations, it is
considered a security risk to mix different implementations and assume the
same behavior.

For example, if you use one parser to check if a URL uses a good hostname or
the correct auth field, and then pass on that same URL to a *second* parser,
there is always a risk it treats the same URL differently. There is no right
and wrong in URL land, only differences of opinions.

libcurl offers a separate API to its URL parser for this reason, among others.

Applications may at times find it convenient to allow users to specify URLs
for various purposes and that string would then end up fed to curl. Getting a
URL from an external untrusted party and using it with curl brings several
security concerns:

1. If you have an application that runs as or in a server application, getting
   an unfiltered URL can trick your application to access a local resource
   instead of a remote resource. Protecting yourself against localhost accesses
   is hard when accepting user provided URLs.

2. Such custom URLs can access other ports than you planned as port numbers
   are part of the regular URL format. The combination of a local host and a
   custom port number can allow external users to play tricks with your local
   services.

3. Such a URL might use other schemes than you thought of or planned for.

```

文档首先指出不同 URL 解析器之间的一致性差异本身就是风险来源：校验方与请求方使用不同解析器时，同一字符串可能被解释成不同主机、端口或路径。curl 明确把与浏览器解析器不一致列为已知风险而非漏洞，这要求检测与防护必须在同一解析语义上理解请求。

### 2. 空格、非 ASCII、多斜杠与无 scheme 猜测

原文件 `docs/URL-SYNTAX.md` L70-110：
```md
### Spaces

A URL provided to curl cannot contain spaces. They need to be provided URL
encoded to be accepted in a URL by curl.

An exception to this rule: `Location:` response headers that indicate to a
client where a resource has been redirected to, sometimes contain spaces. This
is a violation of RFC 3986 but is fine in the WHATWG spec. curl handles these
by re-encoding them to `%20`.

### Non-ASCII

Byte values in a provided URL that are outside of the printable ASCII range
are percent-encoded by curl.

### Multiple slashes

An absolute URL always starts with a "scheme" followed by a colon. For all the
schemes curl supports, the colon must be followed by two slashes according to
RFC 3986 but not according to the WHATWG spec - which allows one to infinity
amount.

curl allows one, two or three slashes after the colon to still be considered a
valid URL.

### "scheme-less"

curl supports "URLs" that do not start with a scheme. This is not supported by
any of the specifications. This is a shortcut to entering URLs that was
supported by browsers early on and has been mimicked by curl.

Based on what the hostname starts with, curl "guesses" what protocol to use:

- `ftp.` means FTP
- `dict.` means DICT
- `ldap.` means LDAP
- `imap.` means IMAP
- `smtp.` means SMTP
- `pop3.` means POP3
- all other means HTTP

```

curl 要求输入 URL 中的空格先做百分号编码，但接受重定向位置里的空格并在内部编码；非 ASCII 字节按 UTF-8 百分号编码；无 scheme 的字符串会按主机名前缀猜测协议。检测端看到裸字符串时必须先确认是否经过同一规范化流程，否则容易把猜测协议与实际连接协议混为一谈。

### 3. 主机名、数字 IPv4 归一化与 IPv6 zone id

原文件 `docs/URL-SYNTAX.md` L162-205：
```md
## Hostname

The hostname part of the URL contains the address of the server that you want
to connect to. This can be the fully qualified domain name of the server, the
local network name of the machine on your network or the IP address of the
server or machine represented by either an IPv4 or IPv6 address (within
brackets). For example:

    https://www.example.com/

    https://hostname.example/

    https://192.168.0.1/

    https://[2001:1890:1112:1::20]/

libcurl rejects hostnames with more than one trailing dot.

### Numerical IPv4 addresses

libcurl parses and normalizes everything that appears to be a numerical IPv4
address. Including octal and hexadecimal formats and using one, two, three or
four number groups.

This normalizing is done so that curl can properly get documents from HTTP
servers (with the correctly formatted address in the `Host:` header), so that
IP based filtering for things like the `NO_PROXY` environment variable has a
higher chance of working correctly, to increase the chances that two URLs can
be compared and to allow users to extract and visualize the address in a readable
way and to make sure libcurl works identically across different name resolver
libraries and function calls.

For a hostname that is only an IPv4 address with a trailing dot, the trailing
dot is removed in the normalizing process.

### Numerical IPv6 addresses

libcurl allows a zone id to be provided with a numerical IPv6 address,
separated with a percent character (`%`). The percent character may also be
percent-encoded as `%25`. Like this:

    http://[fe80::1%25eth0]/

    http://[fe80::1%eth0]/
```

主机名最多允许一个尾随点；看起来是数字 IPv4 的输入会被归一化成点分形式，从而覆盖十六进制、八进制与缩写写法；IPv6 字面量允许 `%25` 编码或原始 `%` 引入 zone id。这样归一化的目的是让连接目标与文本主机名一致，但也意味着审计日志里的原始主机串不等于最终连接地址。

### 4. IDNA 版本差异与路径点段规范化

原文件 `docs/URL-SYNTAX.md` L221-255：
```md
### IDNA

If curl was built with International Domain Name (IDN) support, it can also
handle hostnames using non-ASCII characters.

When built with libidn2, curl uses the IDNA 2008 standard. This is equivalent
to the WHATWG URL spec, but differs from certain browsers that use IDNA 2003
Transitional Processing. The two standards have a huge overlap but differ
slightly, perhaps most famously in how they deal with the
[German "double s"](https://en.wikipedia.org/wiki/%c3%9f).

When WinIDN is used, curl uses IDNA 2003 Transitional Processing, like the rest
of Windows.

## Port number

If there is a colon after the hostname, that should be followed by the port
number to use. 1 - 65535. curl also supports a blank port number field - but
only if the URL starts with a scheme.

If the port number is not specified in the URL, curl uses a default port
number based on the provide scheme:

DICT 2628, FTP 21, FTPS 990, GOPHER 70, GOPHERS 70, HTTP 80, HTTPS 443, IMAP
143, IMAPS 993, LDAP 389, LDAPS 636, MQTT 1883, POP3 110, POP3S 995, RTSP 554,
SCP 22, SFTP 22, SMTP 25, SMTPS 465, TELNET 23, TFTP 69

## Path

By default, libcurl removes sequences of `/./` and `/../` from the path as per
RFC 3986.

libcurl might also normalize percent-encoded sequences to use uppercase
hexadecimal letters.

```

libidn2 构建使用 IDNA 2008，WinIDN 使用 IDNA 2003 Transitional，相同 Unicode 主机名在两个构建上可能得到不同 ASCII 名；路径默认按 RFC 3986 去除 `/./` 与 `/../` 点段并可能把百分号序列改成大写。检测时需记录构建所用 IDN 后端，并注意路径规范化会改变同源判断与缓存键。

### 5. URL API 错误码分类

原文件 `include/curl/urlapi.h` L35-68：
```c
  CURLUE_OK,
  CURLUE_BAD_HANDLE,          /* 1 */
  CURLUE_BAD_PARTPOINTER,     /* 2 */
  CURLUE_MALFORMED_INPUT,     /* 3 */
  CURLUE_BAD_PORT_NUMBER,     /* 4 */
  CURLUE_UNSUPPORTED_SCHEME,  /* 5 */
  CURLUE_URLDECODE,           /* 6 */
  CURLUE_OUT_OF_MEMORY,       /* 7 */
  CURLUE_USER_NOT_ALLOWED,    /* 8 */
  CURLUE_UNKNOWN_PART,        /* 9 */
  CURLUE_NO_SCHEME,           /* 10 */
  CURLUE_NO_USER,             /* 11 */
  CURLUE_NO_PASSWORD,         /* 12 */
  CURLUE_NO_OPTIONS,          /* 13 */
  CURLUE_NO_HOST,             /* 14 */
  CURLUE_NO_PORT,             /* 15 */
  CURLUE_NO_QUERY,            /* 16 */
  CURLUE_NO_FRAGMENT,         /* 17 */
  CURLUE_NO_ZONEID,           /* 18 */
  CURLUE_BAD_FILE_URL,        /* 19 */
  CURLUE_BAD_FRAGMENT,        /* 20 */
  CURLUE_BAD_HOSTNAME,        /* 21 */
  CURLUE_BAD_IPV6,            /* 22 */
  CURLUE_BAD_LOGIN,           /* 23 */
  CURLUE_BAD_PASSWORD,        /* 24 */
  CURLUE_BAD_PATH,            /* 25 */
  CURLUE_BAD_QUERY,           /* 26 */
  CURLUE_BAD_SCHEME,          /* 27 */
  CURLUE_BAD_SLASHES,         /* 28 */
  CURLUE_BAD_USER,            /* 29 */
  CURLUE_LACKS_IDN,           /* 30 */
  CURLUE_TOO_LARGE,           /* 31 */
  CURLUE_BACKSLASH,           /* 32 */
  CURLUE_LAST
```

`CURLUE_*` 把失败细分为缺少 scheme、主机、端口非法、用户信息非法、坏 IPv6、端口超界、坏 octet、过长输入、路径转义非法、输入格式错误等。这些错误码是可稳定观测的入口信号，能区分“解析器拒绝”与“解析成功但语义异常”，适合作为 URL 处理层日志的判据。

### 6. URL 解析与设置标志位

原文件 `include/curl/urlapi.h` L85-106：
```c
#define CURLU_DEFAULT_PORT (1 << 0)       /* return default port number */
#define CURLU_NO_DEFAULT_PORT (1 << 1)    /* act as if no port number was set,
                                             if the port number matches the
                                             default for the scheme */
#define CURLU_DEFAULT_SCHEME (1 << 2)     /* return default scheme if
                                             missing */
#define CURLU_NON_SUPPORT_SCHEME (1 << 3) /* allow non-supported scheme */
#define CURLU_PATH_AS_IS (1 << 4)         /* leave dot sequences */
#define CURLU_DISALLOW_USER (1 << 5)      /* no user+password allowed */
#define CURLU_URLDECODE (1 << 6)          /* URL decode on get */
#define CURLU_URLENCODE (1 << 7)          /* URL encode on set */
#define CURLU_APPENDQUERY (1 << 8)        /* append a form style part */
#define CURLU_GUESS_SCHEME (1 << 9)       /* legacy curl-style guessing */
#define CURLU_NO_AUTHORITY (1 << 10)      /* Allow empty authority when the
                                             scheme is unknown. */
#define CURLU_ALLOW_SPACE (1 << 11)       /* Allow spaces in the URL */
#define CURLU_PUNYCODE (1 << 12)          /* get the hostname in punycode */
#define CURLU_PUNY2IDN (1 << 13)          /* punycode => IDN conversion */
#define CURLU_GET_EMPTY (1 << 14)         /* allow empty queries and fragments
                                             when extracting the URL or the
                                             components */
#define CURLU_NO_GUESS_SCHEME (1 << 15)   /* for get, do not accept a guess */
```

`CURLU_URLENCODE`、`CURLU_DEFAULT_SCHEME`、`CURLU_GUESS_SCHEME`、`CURLU_NO_AUTHORITY`、`CURLU_PATH_AS_IS`、`CURLU_ALLOW_SPACE`、`CURLU_PUNYCODE`、`CURLU_DISALLOW_USERNAME` 等标志分别开启编码、默认协议、猜测协议、空主机、保留路径、空格容忍、Punycode 输出与用户名拒绝。不同标志组合会改变同一 URL 字符串的解析结果。

## 二、URL 部件解析、编码与重定向

### 7. CURLU 内部结构与 query 状态常量

原文件 `lib/urlapi-int.h` L29-54：
```c
/* Internal representation of CURLU. Point to URL-encoded strings. */
struct Curl_URL {
  char *scheme;
  char *user;
  char *password;
  char *options; /* IMAP only? */
  char *host;
  char *zoneid; /* for numerical IPv6 addresses */
  char *path;
  char *query;
  char *fragment;
  uint16_t portnum; /* the numerical port if present */
  BIT(port_present);    /* to support missing port */
  BIT(query_present);    /* to support blank */
  BIT(fragment_present); /* to support blank */
  BIT(guessed_scheme);   /* when a URL without scheme is parsed */
};

#define HOST_ERROR   (-1) /* out of memory */
#define HOST_NAME    1
#define HOST_IPV4    2
#define HOST_IPV6    3

#define QUERY_NO      2
#define QUERY_NOT_YET 3 /* allow to change to query */
#define QUERY_YES     4
```

`struct Curl_URL` 以 URL 编码后的字符串分别保存 scheme、user、password、options、host、zoneid、path、query、fragment，并用位域记录端口、查询、片段是否存在以及 scheme 是否为猜测所得；`QUERY_*` 常量控制编码阶段对 `?` 的判定。片段与查询是否“出现过”与字符串是否为空分开保存，避免后续 set/redirect 时误判。

### 8. urlencode_str 的编码与保留策略

原文件 `lib/urlapi.c` L107-160：
```c
/* urlencode_str() writes data into an output dynbuf and URL-encodes the
 * spaces in the source URL accordingly.
 *
 * This function re-encodes the string, meaning that it leaves already encoded
 * bytes as-is and works by encoding only what *has* to be encoded - unless it
 * has to uppercase the hex to normalize.
 *
 * Illegal percent-encoding sequences are left as-is.
 *
 * URL encoding should be skipped for hostnames, otherwise IDN resolution
 * will fail.
 *
 * 'query' tells if it is a query part or not, or if it is allowed to
 * "transition" into a query part with a question mark.
 *
 * @unittest 1675
 */
UNITTEST CURLUcode urlencode_str(struct dynbuf *o, const char *url,
                                 size_t len, bool relative,
                                 unsigned int query);
UNITTEST CURLUcode urlencode_str(struct dynbuf *o, const char *url,
                                 size_t len, bool relative,
                                 unsigned int query)
{
  /* we must add this with whitespace-replacing */
  const unsigned char *iptr;
  const unsigned char *host_sep = (const unsigned char *)url;
  CURLcode result = CURLE_OK;

  DEBUGASSERT((query >= QUERY_NO) && (query <= QUERY_YES));

  if(!relative) {
    size_t n;
    host_sep = (const unsigned char *)find_host_sep(url);

    /* output the first piece as-is */
    n = (const char *)host_sep - url;
    result = curlx_dyn_addn(o, url, n);
    len -= n;
  }

  for(iptr = host_sep; len && !result;) {
    if(*iptr == ' ') {
      if(query != QUERY_YES)
        result = curlx_dyn_addn(o, "%20", 3);
      else
        result = curlx_dyn_addn(o, "+", 1);
      iptr++;
      len--;
    }
    else if((*iptr < ' ') || (*iptr >= 0x7f)) {
      unsigned char out[3] = { '%' };
      Curl_hexbyte(&out[1], *iptr);
      result = curlx_dyn_addn(o, out, 3);
```

该函数保留已经合法的百分号序列与非法百分号原样通过，把路径中的空格编码为 `%20`、查询中的空格编码为 `+`，对控制字符与非 ASCII 字节做百分号编码，并依据 `query` 状态决定 `?` 何时切换为查询语义。主机名不经过该函数，以免破坏 IDN 处理。

### 9. badoctets 对控制字节的拒绝

原文件 `lib/urlapi.c` L273-330：
```c
/* scan for byte values <= 31, 127 and maybe space */
static bool badoctets(const char *input, size_t n, int flags)
{
  const uint8_t *p = (const unsigned char *)input;
  const uint8_t control = (flags & CURLU_ALLOW_SPACE) ? 0x1f : 0x20;
  /* SWAR (SIMD within a register) 64-bit comparison:
     Process 8 bytes at a time in 64-bit words to quickly detect bad octets
     (byte <= control or byte == 127) without byte-by-byte branches.

     1. Detect byte <= control:
        'sub' contains (control + 1) in each byte (0x20 or 0x21). For any
        byte < (control + 1), subtracting 'sub' borrows into the high bit
        (0x80). Masking with (~w) ensures the byte had bit 7 clear initially,
        so (~w) & (w - sub) has bit 7 set if and only if byte <= control.

     2. Detect byte == 127 (0x7f):
        XORing with 0x7f turns 0x7f bytes into 0x00. We then detect zero bytes
        in 'x' using the standard zero-byte test: (~x) & (x - 0x0101...).

     If any high bit is set in (low | del), at least one bad byte was found;
     break out to the byte-by-byte loop to confirm and return TRUE. */
  const uint64_t sub = (flags & CURLU_ALLOW_SPACE) ?
    0x2020202020202020ULL : 0x2121212121212121ULL;

  while(n >= 16) {
    uint64_t w1, w2;
    uint64_t low, x1, x2, del;
    memcpy(&w1, p, sizeof(w1));
    memcpy(&w2, p + 8, sizeof(w2));
    /* check for bytes <= control */
    low = ((~w1) & (w1 - sub)) | ((~w2) & (w2 - sub));
    /* check for 0x7f */
    x1 = w1 ^ 0x7f7f7f7f7f7f7f7fULL;
    x2 = w2 ^ 0x7f7f7f7f7f7f7f7fULL;
    del = ((~x1) & (x1 - 0x0101010101010101ULL)) |
          ((~x2) & (x2 - 0x0101010101010101ULL));
    if((low | del) & 0x8080808080808080ULL)
      break;
    p += 16;
    n -= 16;
  }
  while(n >= 8) {
    uint64_t w;
    uint64_t low;
    uint64_t x;
    uint64_t del;
    memcpy(&w, p, sizeof(w));
    /* check for bytes <= control */
    low = (~w) & (w - sub);
    /* check for 0x7f (DEL) */
    x = w ^ 0x7f7f7f7f7f7f7f7fULL;
    del = (~x) & (x - 0x0101010101010101ULL);
    if((low | del) & 0x8080808080808080ULL)
      break;
    p += 8;
    n -= 8;
  }
  while(n--) {
```

`badoctets()` 扫描路径、查询和片段中的原始字节，拒绝小于 32 的控制字符、127 等坏 octet；当允许空格标志开启时对空格另行处理。这项检查位于解析阶段，能在进入请求行拼装之前拦住会破坏行结构或代理链路的裸控制字节。

### 10. parse_authority 的登录、端口与主机归一化

原文件 `lib/urlapi.c` L820-868：
```c
static CURLUcode parse_authority(struct Curl_URL *u,
                                 const char *auth, size_t authlen,
                                 unsigned int flags,
                                 struct dynbuf *host,
                                 bool has_scheme)
{
  size_t offset;
  CURLUcode uc;
  CURLcode result;

  /*
   * Parse the login details and strip them out of the hostname.
   */
  uc = parse_hostname_login(u, auth, authlen, flags, &offset);
  if(uc)
    return uc;

  result = curlx_dyn_addn(host, auth + offset, authlen - offset);
  if(result) {
    uc = cc2cu(result);
    return uc;
  }

  /* parse_port() also sets the hostname length correctly */
  uc = parse_port(u, host, has_scheme);

  if(!curlx_dyn_len(host))
    /* this makes no-host errors override port number problems */
    uc = CURLUE_NO_HOST;
  if(!uc)
    uc = urldecode_host(host);
  if(uc)
    ;
  else if(auth[offset] == '[')
    uc = ipv6_parse(u, curlx_dyn_ptr(host), curlx_dyn_len(host), host);
  else {
    const char *hptr = curlx_dyn_ptr(host);
    size_t hlen = curlx_dyn_len(host);
    /* ipv4_normalize() returns *NAME, *IPV4 or *ERROR */
    int type = ISDIGIT(hptr[0]) ? ipv4_normalize(host) : HOST_NAME;

    if(type == HOST_NAME)
      uc = Curl_hostname_check(hptr, hlen);
    else if(type == HOST_ERROR)
      uc = CURLUE_OUT_OF_MEMORY;
  }

  return uc;
}
```

解析权威段时先剥离并校验 user/password，再把剩余部分交给端口解析；空主机优先报 `CURLUE_NO_HOST`。方括号主机走 IPv6 解析，纯数字开头的主机走 `ipv4_normalize()`，普通主机走 `Curl_hostname_check()`。因此十六进制或缩写 IPv4 会在这一步被规范化，最终连接目标与原始文本可能不同。

### 11. 点段识别包含百分号编码形式

原文件 `lib/urlapi.c` L890-940：
```c
/*
 * "Remove Dot Segments"
 * https://datatracker.ietf.org/doc/html/rfc3986#section-5.2.4
 */

static bool is_dot(const char **str, size_t *clen)
{
  const char *p = *str;
  if(*p == '.') {
    (*str)++;
    (*clen)--;
    return TRUE;
  }
  else if((*clen >= 3) &&
          (p[0] == '%') && (p[1] == '2') && ((p[2] | 0x20) == 'e')) {
    *str += 3;
    *clen -= 3;
    return TRUE;
  }
  return FALSE;
}

#define ISSLASH(x) ((x) == '/')

/* prescan the string to see if it needs work */
static bool needs_dedotdot(const char *p, size_t pn)
{
  /* a single byte path cannot be cleaned up */
  if(pn < 2)
    return FALSE;
  if(!memchr(p, '.', pn) && !memchr(p, '%', pn))
    return FALSE;
  while(pn) {
    while(pn && *p != '.' && *p != '%') {
      p++;
      pn--;
    }
    if(!pn)
      break;
    if(is_dot(&p, &pn)) {
      /* "./" or dot before end of string */
      if(!pn || ISSLASH(*p))
        return TRUE;
      /* "../" or ".." before end of string */
      else if(is_dot(&p, &pn) && (!pn || ISSLASH(*p)))
        return TRUE;
    }
    else {
      p++;
      pn--;
    }
```

`is_dot()` 同时识别字面上的 `.` 与大小写不敏感的 `%2e`，`needs_dedotdot()` 先做快速扫描，只有出现点或百分号且长度足够时才进入完整的 RFC 3986 点段移除流程。该细节说明仅检查原始路径字符串里的 `..` 文本会漏掉 `%2e` 形式的遍历尝试，而 curl 本身在规范化阶段会处理它。

### 12. parseurl 主流程与失败清理

原文件 `lib/urlapi.c` L1361-1453：
```c
static CURLUcode parseurl(const char *url, CURLU *u, unsigned int flags)
{
  const char *path;
  size_t pathlen;
  char schemebuf[MAX_SCHEME_LEN + 1];
  size_t schemelen;
  size_t urllen;
  CURLUcode ures = CURLUE_OK;
  struct dynbuf host;
  bool is_file = FALSE;
  bool badoctets_clean = FALSE;

  DEBUGASSERT(url);

  urllen = strlen(url);
  if(urllen > CURL_MAX_INPUT_LENGTH)
    return CURLUE_MALFORMED_INPUT;

  curlx_dyn_init(&host, CURL_MAX_INPUT_LENGTH);

  schemelen = Curl_is_absolute_url(url, schemebuf, sizeof(schemebuf),
                                   flags & (CURLU_GUESS_SCHEME |
                                            CURLU_DEFAULT_SCHEME));

  /* handle the file: scheme */
  if(schemelen == 4 && schemebuf[0] == 'f' && !memcmp(schemebuf, "file", 4)) {
    is_file = TRUE;
    ures = parse_file(url, urllen, u, &path, &pathlen);
  }
  else {
    const char *hostp = NULL;
    size_t hostlen;
    ures = parse_scheme(url, u, schemebuf, schemelen, flags, &hostp);
    if(ures)
      goto fail;

    /* find the end of the hostname + port number */
    hostlen = strcspn(hostp, "/?#");
    path = hostp + hostlen;

    /* this pathlen also contains the query and the fragment */
    pathlen = urllen - (path - url);
    if(hostlen) {
      ures = parse_authority(u, hostp, hostlen, flags, &host, !!u->scheme);
      if(!ures && (flags & CURLU_GUESS_SCHEME) && !u->scheme)
        ures = guess_scheme(u, &host);
    }
    else if(flags & CURLU_NO_AUTHORITY) {
      /* allowed to be empty. */
      if(curlx_dyn_add(&host, ""))
        ures = CURLUE_OUT_OF_MEMORY;
    }
    else
      ures = CURLUE_NO_HOST;
  }
  if(!ures) {
    const char *fragment;
    if(pathlen && !(flags & CURLU_URLENCODE) &&
       !badoctets(path, pathlen, flags))
      /* there is a bad octet in there, but we do not know in which component
         so we just set the boolean for now */
      badoctets_clean = TRUE;

    /* The path might at this point contain a fragment and/or a query to
       handle */
    fragment = memchr(path, '#', pathlen);
    if(fragment) {
      size_t fraglen = pathlen - (fragment - path);
      ures = handle_fragment(u, fragment, fraglen, flags, badoctets_clean);
      /* after this, pathlen still contains the query */
      pathlen -= fraglen;
    }
  }
  if(!ures) {
    const char *query = memchr(path, '?', pathlen);
    if(query) {
      size_t qlen = pathlen - (query - path);
      ures = handle_query(u, query, qlen, flags, badoctets_clean);
      pathlen -= qlen;
    }
  }
  if(!ures)
    /* the fragment and query parts are trimmed off from the path */
    ures = handle_path(u, path, pathlen, flags, is_file, badoctets_clean);
  if(!ures) {
    u->host = curlx_dyn_ptr(&host);
    return CURLUE_OK;
  }
fail:
  curlx_dyn_free(&host);
  free_urlhandle(u);
  return ures;
}
```

`parseurl()` 首先以 `CURL_MAX_INPUT_LENGTH` 限制总长度，`file:` 走单独解析路径，其余协议依次拆分权威段、片段、查询和路径，最后把主机缓冲区交给 URL 句柄。任一步失败都会跳转到 `fail:` 释放临时 dynbuf 并调用 `free_urlhandle()`，避免部分解析状态泄漏。片段的 `#` 与查询的 `?` 都在路径之前切走。

### 13. redirect_url 对相对引用的基址解析

原文件 `lib/urlapi.c` L1475-1549：
```c
static CURLUcode redirect_url(const char *base, const char *relurl,
                              CURLU *u, unsigned int flags)
{
  struct dynbuf urlbuf;
  bool host_changed = FALSE;
  const char *useurl = relurl;
  const char *cutoff = NULL;
  size_t prelen;
  CURLUcode uc;
  /* this can get here with a NULL u->scheme only if asked to use the default
     scheme, so allow fallback to that */
  const char *scheme = u->scheme ? u->scheme : DEFAULT_SCHEME;

  /* protsep points to the start of the hostname, after [scheme]:// */
  const char *protsep = base + strlen(scheme) + 3;
  DEBUGASSERT(base && relurl && u); /* all set here */
  if(!base)
    return CURLUE_MALFORMED_INPUT; /* should never happen */

  /* handle different relative URL types */
  switch(relurl[0]) {
  case '/':
    if(relurl[1] == '/') {
      /* protocol-relative URL: //example.com/path */
      cutoff = protsep;
      useurl = &relurl[2];
      host_changed = TRUE;
    }
    else
      /* absolute /path */
      cutoff = strchr(protsep, '/');
    break;

  case '#':
    /* fragment-only change */
    if(u->fragment_present)
      cutoff = strchr(protsep, '#');
    break;

  default:
    /* path or query-only change */
    if(u->query_present)
      /* remove existing query */
      cutoff = strchr(protsep, '?');
    else if(u->fragment_present)
      /* Remove existing fragment */
      cutoff = strchr(protsep, '#');

    if(relurl[0] != '?') {
      /* append a relative path after the last slash */
      cutoff = memrchr(protsep, '/',
                       cutoff ? (size_t)(cutoff - protsep) : strlen(protsep));
      if(cutoff)
        cutoff++; /* truncate after last slash */
    }
    break;
  }

  prelen = cutoff ? (size_t)(cutoff - base) : strlen(base);

  /* build new URL */
  curlx_dyn_init(&urlbuf, CURL_MAX_INPUT_LENGTH);

  if(!curlx_dyn_addn(&urlbuf, base, prelen) &&
     !urlencode_str(&urlbuf, useurl, strlen(useurl), !host_changed,
                    QUERY_NOT_YET)) {
    uc = parseurl_and_replace(curlx_dyn_ptr(&urlbuf), u,
                              flags & ~U_CURLU_PATH_AS_IS);
  }
  else
    uc = CURLUE_OUT_OF_MEMORY;

  curlx_dyn_free(&urlbuf);
  return uc;
}
```

重定向解析区分 `//host/path` 协议相对引用、绝对路径 `/path`、仅片段 `#`、查询与相对路径，并按基址截断后拼接；新 URL 重新进入 `parseurl_and_replace()`，且强制清除 `U_CURLU_PATH_AS_IS`，使重定向目标仍执行点段清理。该函数只构造并解析新 URL，是否允许跨协议或跨主机由上层策略另行判定。

## 三、libcurl URL API、同源判定与转义边界

### 14. curl_url_set 的长度限制与部件覆盖

原文件 `lib/urlapi.c` L2335-2415：
```c
CURLUcode curl_url_set(CURLU *u, CURLUPart what,
                       const char *part, unsigned int flags)
{
  char **storep = NULL;
  bool urlencode = (flags & CURLU_URLENCODE) ? 1 : 0;
  bool plusencode = FALSE;
  bool pathmode = FALSE;
  bool leadingslash = FALSE;
  bool appendquery = FALSE;
  bool equalsencode = FALSE;
  size_t nalloc;

  if(!u)
    return CURLUE_BAD_HANDLE;
  if(!part)
    /* setting a part to NULL clears it */
    return urlset_clear(u, what);

  nalloc = strlen(part);
  if(nalloc > CURL_MAX_INPUT_LENGTH)
    /* excessive input length */
    return CURLUE_MALFORMED_INPUT;

  switch(what) {
  case CURLUPART_SCHEME: {
    CURLUcode status = set_url_scheme(u, part, flags);
    if(status)
      return status;
    storep = &u->scheme;
    urlencode = FALSE; /* never */
    break;
  }
  case CURLUPART_USER:
    storep = &u->user;
    break;
  case CURLUPART_PASSWORD:
    storep = &u->password;
    break;
  case CURLUPART_OPTIONS:
    storep = &u->options;
    break;
  case CURLUPART_HOST:
    storep = &u->host;
    curlx_safefree(u->zoneid);
    break;
  case CURLUPART_ZONEID:
    storep = &u->zoneid;
    break;
  case CURLUPART_PORT:
    return set_url_port(u, part);
  case CURLUPART_PATH:
    pathmode = TRUE;
    leadingslash = TRUE; /* enforce */
    storep = &u->path;
    break;
  case CURLUPART_QUERY:
    plusencode = urlencode;
    appendquery = (flags & CURLU_APPENDQUERY) ? 1 : 0;
    equalsencode = appendquery;
    storep = &u->query;
    u->query_present = TRUE;
    break;
  case CURLUPART_FRAGMENT:
    storep = &u->fragment;
    u->fragment_present = TRUE;
    break;
  case CURLUPART_URL:
    return set_url(u, part, nalloc, flags);
  default:
    return CURLUE_UNKNOWN_PART;
  }
  DEBUGASSERT(storep);
  {
    const char *newp = NULL;
    struct dynbuf enc;
    CURLUcode status;
    curlx_dyn_init(&enc, (what == CURLUPART_HOST) ?
                   CURLMAX((nalloc * 3) + 1, MAX_IPADR_LEN + 2) :
                   (nalloc * 3) + 1 + leadingslash);

    if(leadingslash && (part[0] != '/')) {
```

`curl_url_set()` 对非法句柄返回 `CURLUE_BAD_HANDLE`，传入 NULL 则清除对应部件，部件长度超过 `CURL_MAX_INPUT_LENGTH` 返回 `CURLUE_MALFORMED_INPUT`。设置主机时释放旧 zoneid，设置端口走独立校验函数，路径与查询按标志编码；覆盖旧字符串前会先清零旧内容，减少凭据或旧值残留。

### 15. Curl_url_same_origin 的组成判定

原文件 `lib/urlapi.c` L2444-2477：
```c
bool Curl_url_same_origin(CURLU *base, CURLU *href)
{
  const struct Curl_scheme *s = NULL;

  /* base must be an absolute URL */
  if(!base->scheme || !base->host)
    return FALSE;
  if(href->scheme && !curl_strequal(base->scheme, href->scheme))
    return FALSE;
  if(href->host) {
    if(!curl_strequal(base->host, href->host))
      return FALSE;

    if(base->port_present != href->port_present) {
      /* one is present, one is not */
      s = Curl_get_scheme(base->scheme);
      if(!s) /* Cannot match default port for unknown scheme */
        return FALSE;
      /* to match, the present one must be the default port */
      if((base->port_present && (base->portnum != s->defport)) ||
         (href->port_present && (href->portnum != s->defport)))
        return FALSE;
    }
    else if(base->portnum != href->portnum) /* both present or missing */
      return FALSE;

    if(!curl_strequal(base->zoneid ? base->zoneid : "",
                      href->zoneid ? href->zoneid : ""))
      return FALSE;
  }
  else if(href->port_present) /* no host in href, then there must be no port */
    return FALSE;
  return TRUE;
}
```

同源判定同时比较 scheme、host、端口与 zoneid，任一不同即返回 FALSE；空的端口与默认端口是否等价由解析阶段先归一化。该函数是重定向、认证头与 Cookie 边界判断的基础语义之一，但调用点仍需结合“是否允许跨源”这一策略开关，不能只看同源结果。

### 16. curl_easy_escape 的输出缓冲与保留字符

原文件 `lib/escape.c` L156-230：
```c
char *curl_easy_escape(CURL *curl, const char *string, int length)
{
  size_t len;
  const char *f = string;
  size_t nappend = 0;
  char *target;
  char *encoded;
  (void)curl;

  if(!string || (length < 0))
    return NULL;

  len = (length ? (size_t)length : strlen(string));
  if(!len)
    return curlx_strdup("");

  if(len > SIZE_MAX / 16)
    return NULL;

  encoded = target = curlx_malloc((len * 3) + 1);
  if(!target)
    return NULL;

  while(len--) {
    uint8_t in = (uint8_t)*string++;

    if(!(hextable[in] & 0x80))
      /* append this */
      nappend++;
    else {
      if(nappend) {
        memcpy(target, f, nappend);
        target += nappend;
        nappend = 0;
      }
      f = string;
      /* encode it */
      target[0] = '%';
      memcpy(target + 1, hexpairs[in], 2);
      target += 3;
    }
  }
  if(nappend) {
    memcpy(target, f, nappend);
    target += nappend;
  }
  *target = '\0'; /* null-terminate */

  return encoded;
}

/*
 * Curl_urldecode() URL decodes the given string.
 *
 * Returns a pointer to a malloced string in *ostring with length given in
 * *olen. If length == 0, the length is assumed to be strlen(string).
 *
 * ctrl options:
 * - REJECT_NADA: accept everything
 * - REJECT_CTRL: rejects control characters (byte codes lower than 32) in
 *                the data
 * - REJECT_ZERO: rejects decoded zero bytes
 *
 * The values for the enum starts at 2, to make the assert detect legacy
 * invokes that used TRUE/FALSE (0 and 1).
 */

CURLcode Curl_urldecode(const char *string, size_t length,
                        char **ostring, size_t *olen,
                        enum urlreject ctrl)
{
  size_t alloc;
  char *ns;
  uint8_t reject_limit;

```

`curl_easy_escape()` 先按输入长度申请最多三倍加一字节的输出空间，对不属于 URL 未保留字符集的字节逐字节写成百分号十六进制；输入为 NULL 或长度超限时返回 NULL。它常被调用方用于自行拼接参数，但库内主机名编码不使用该函数，以免把 IDN 输入提前破坏。

### 17. curl_easy_unescape 的百分号解码与非法序列

原文件 `lib/escape.c` L312-370：
```c
char *curl_easy_unescape(CURL *curl, const char *string, int inlength,
                         int *outlength)
{
  char *str = NULL;
  (void)curl;
  if(string && (inlength >= 0)) {
    size_t inputlen = (size_t)inlength;
    size_t outputlen;
    CURLcode res = Curl_urldecode(string, inputlen, &str, &outputlen,
                                  REJECT_NADA);
    if(res)
      return NULL;

    if(outlength) {
      if(outputlen <= (size_t)INT_MAX)
        *outlength = curlx_uztosi(outputlen);
      else
        /* too large to return in an int, fail! */
        curlx_safefree(str);
    }
  }
  return str;
}

/* For operating systems/environments that use different malloc/free
   systems for the app and for this library, we provide a free that uses
   the library's memory system */
void curl_free(void *p)
{
  curlx_free(p);
}

/*
 * Curl_hexencode()
 *
 * Converts binary input to lowercase hex-encoded ASCII output.
 * null-terminated.
 */
void Curl_hexencode(const unsigned char *src, size_t len, /* input length */
                    unsigned char *out, size_t olen) /* output buffer size */
{
  DEBUGASSERT(src && len && (olen >= 3));
  if(src && len && (olen >= 3)) {
    while(len-- && (olen >= 3)) {
      out[0] = Curl_ldigits[*src >> 4];
      out[1] = Curl_ldigits[*src & 0x0F];
      ++src;
      out += 2;
      olen -= 2;
    }
    *out = 0;
  }
  else if(olen)
    *out = 0;
}

/* Curl_hexbyte
 *
 * Output a single unsigned char as a two-digit UPPERCASE hex number.
```

`curl_easy_unescape()` 按输入长度申请输出缓冲，遇到 `%` 时读取随后两位十六进制，非法或不完整序列按原样或失败路径处理，遇到 `+` 是否还原为空格由 API 语义决定。调用方若把解码后数据再拼入请求，需要自行防止控制字符与分隔符注入。

### 18. idn_decode 的输入检查与转换返回

原文件 `lib/idn.c` L259-293：
```c
static CURLcode idn_decode(const char *input, char **output)
{
  char *decoded = NULL;
  CURLcode result = CURLE_OK;
#ifdef USE_LIBIDN2
  if(idn2_check_version(IDN2_VERSION)) {
    int flags = IDN2_NFC_INPUT
#if IDN2_VERSION_NUMBER >= 0x00140000
      /* IDN2_NFC_INPUT: Normalize input string using normalization form C.
         IDN2_NONTRANSITIONAL: Perform Unicode TR46 non-transitional
         processing. */
      | IDN2_NONTRANSITIONAL
#endif
      ;
    int rc = IDN2_LOOKUP(input, &decoded, flags);
    if(rc != IDN2_OK)
      /* fallback to TR46 Transitional mode for better IDNA2003
         compatibility */
      rc = IDN2_LOOKUP(input, &decoded, IDN2_TRANSITIONAL);
    if(rc != IDN2_OK)
      result = CURLE_URL_MALFORMAT;
  }
  else
    /* a too old libidn2 version */
    result = CURLE_NOT_BUILT_IN;
#elif defined(USE_WIN32_IDN)
  result = win32_idn_to_ascii(input, &decoded);
#elif defined(USE_APPLE_IDN)
  result = mac_idn_to_ascii(input, &decoded);
#endif
  if(!result)
    *output = decoded;
  return result;
}

```

`idn_decode()` 先检查输入长度与 NUL 终止等前置条件，再走平台对应的 IDN 转换实现；失败时返回错误码并保证输出指针不被误用。该入口用于展示或匹配国际化主机名，而实际连接与证书校验使用的 ASCII 主机名需保持来源一致。

### 19. idn_encode 到 ASCII/Punycode 的边界

原文件 `lib/idn.c` L294-345：
```c
static CURLcode idn_encode(const char *puny, char **output)
{
  char *enc = NULL;
#ifdef USE_LIBIDN2
  int rc = idn2_to_unicode_8z8z(puny, &enc, 0);
  if(rc != IDNA_SUCCESS)
    return rc == IDNA_MALLOC_ERROR ? CURLE_OUT_OF_MEMORY : CURLE_URL_MALFORMAT;
#elif defined(USE_WIN32_IDN)
  CURLcode result = win32_ascii_to_idn(puny, &enc);
  if(result)
    return result;
#elif defined(USE_APPLE_IDN)
  CURLcode result = mac_ascii_to_idn(puny, &enc);
  if(result)
    return result;
#endif
  *output = enc;
  return CURLE_OK;
}

CURLcode Curl_idn_decode(const char *input, char **output)
{
  char *d = NULL;
  CURLcode result = idn_decode(input, &d);
#ifdef USE_LIBIDN2
  if(!result) {
    char *c = curlx_strdup(d);
    idn2_free(d);
    if(c)
      d = c;
    else
      result = CURLE_OUT_OF_MEMORY;
  }
#endif
  if(!result) {
    if(!d[0]) { /* ended up zero length, not acceptable */
      result = CURLE_URL_MALFORMAT;
      curlx_free(d);
    }
    else
      *output = d;
  }
  return result;
}

CURLcode Curl_idn_encode(const char *puny, char **output)
{
  char *d = NULL;
  CURLcode result = idn_encode(puny, &d);
#ifdef USE_LIBIDN2
  if(!result) {
    char *c = curlx_strdup(d);
```

`idn_encode()` 处理从 Unicode 主机名到 ASCII 兼容编码的转换，并对空串、过长输入和平台缺失返回相应错误；转换结果再交由主机名字符合法性检查。不同 IDN 库对同一 Unicode 输入可能给出不同 ASCII 串，因此证书主机名匹配与 URL 同源比较必须以最终编码结果为准。

### 20. handle_path 的前导斜杠与点段清理

原文件 `lib/urlapi.c` L1315-1359：
```c
static CURLUcode handle_path(CURLU *u, const char *path,
                             size_t pathlen, unsigned int flags,
                             bool is_file,
                             const bool badoctets_clean)
{
  CURLUcode ures;
  if(pathlen && (flags & CURLU_URLENCODE)) {
    struct dynbuf enc;
    curlx_dyn_init(&enc, CURL_MAX_INPUT_LENGTH);
    ures = urlencode_str(&enc, path, pathlen, TRUE, QUERY_NO);
    if(ures)
      return ures;
    pathlen = curlx_dyn_len(&enc);
    path = u->path = curlx_dyn_ptr(&enc);
  }

  if(pathlen >= (size_t)(1 + !is_file)) {
    if(!badoctets_clean && badoctets(path, pathlen, flags))
      return CURLUE_BAD_PATH;

    /* paths for file:// scheme can be one byte, others need to be two */
    if(!u->path) {
      u->path = curlx_memdup0(path, pathlen);
      if(!u->path)
        return CURLUE_OUT_OF_MEMORY;
      path = u->path;
    }
    else if(flags & CURLU_URLENCODE)
      /* it might have encoded more than the path so cut it */
      u->path[pathlen] = 0;

    if(!(flags & CURLU_PATH_AS_IS)) {
      /* remove ../ and ./ sequences according to RFC3986 */
      char *dedot;
      int err = dedotdotify(path, pathlen, &dedot);
      if(err)
        return CURLUE_OUT_OF_MEMORY;
      if(dedot) {
        curlx_free(u->path);
        u->path = dedot;
      }
    }
  }
  return CURLUE_OK;
}
```

`handle_path()` 在非 file 场景为路径补齐前导 `/`，检查坏字节，并在未设置 `PATH_AS_IS` 时调用 `dedotdotify()` 移除点段；空路径会落到默认 `/`。该步骤把原始请求目标改写成规范化路径，审计时原始 URL 与最终 `Effective URL` 可能因此在点段、大小写或编码上不同。
