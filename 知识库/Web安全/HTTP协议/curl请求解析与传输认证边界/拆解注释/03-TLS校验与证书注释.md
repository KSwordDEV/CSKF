# 拆解注释 03：TLS 后端、证书与主机名校验

本篇围绕 curl 标签 `curl-8_24_0`（annotated tag 对象 `c380a273054602bca11c99541e31e14b8570a5e4`，解引用提交 `e84766b621302deca6061aa5687a24e73bfaabbe`，提交日期 2026-12-09）的 TLS 配置与校验实现 `lib/vtls/vtls_config.c`、`lib/vtls/vtls.c`、`lib/vtls/hostcheck.c`、`lib/vtls/openssl.c`、`lib/vtls/schannel.c`、`lib/vtls/schannel_verify.c`、`lib/vtls/x509asn1.c`、`lib/vtls/gtls.c`、`lib/vtls/vtls_scache.c` 与 `lib/vtls/cipher_suite.c`，节选 22 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/curl-8_24_0/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；归档文件无 CR、行尾为 LF。全部内容为静态阅读，未安装、未编译、未启动或执行 curl、libcurl、任何 TLS 后端或测试，结论未执行、未实测。

## 一、TLS 默认校验、SNI 与主机名匹配

### 1. TLS 默认开启对端与主机名校验

原文件 `lib/vtls/vtls_config.c` L100-109：
```c
void Curl_ssl_config_init(struct ssl_easy_config *sslc)
{
  /*
   * libcurl 7.10 introduced SSL verification *by default*! This needs to be
   * switched off unless wanted.
   */
  sslc->verifypeer = TRUE;
  sslc->verifyhost = TRUE;
  sslc->cache_session = TRUE; /* caching by default */
}
```

`Curl_ssl_config_init()` 明确把 `verifypeer`、`verifyhost` 与 `cache_session` 默认置为 TRUE：从 curl 7.10 起证书验证默认开启，除非应用显式关闭。因此当流量中出现校验失败错误却仍完成传输，通常意味着调用方设置了跳过校验选项，而不是库默认行为。

### 2. 连接复用前的 TLS 配置一致性比较

原文件 `lib/vtls/vtls_config.c` L141-180：
```c
static bool match_ssl_primary_config(struct Curl_easy *data,
                                     struct ssl_filter_config *c1,
                                     struct ssl_filter_config *c2)
{
  (void)data;
  if((c1->version == c2->version) &&
     (c1->version_max == c2->version_max) &&
     (c1->ssl_options == c2->ssl_options) &&
     (c1->native_ca_store == c2->native_ca_store) &&
     (c1->verifypeer == c2->verifypeer) &&
     (c1->verifyhost == c2->verifyhost) &&
     (c1->verifystatus == c2->verifystatus) &&
     (c1->auto_client_cert == c2->auto_client_cert) &&
#ifdef USE_ECH
     (c1->ech == c2->ech) &&
     Curl_safecmp(c1->ech_config, c2->ech_config) &&
     Curl_safecmp(c1->ech_public, c2->ech_public) &&
#endif
     blobcmp(c1->cert_blob, c2->cert_blob) &&
     blobcmp(c1->ca_info_blob, c2->ca_info_blob) &&
     blobcmp(c1->issuercert_blob, c2->issuercert_blob) &&
     blobcmp(c1->key_blob, c2->key_blob) &&
     Curl_safecmp(c1->CApath, c2->CApath) &&
     Curl_safecmp(c1->CAfile, c2->CAfile) &&
     Curl_safecmp(c1->issuercert, c2->issuercert) &&
     Curl_safecmp(c1->clientcert, c2->clientcert) &&
     curl_strequal(c1->cipher_list, c2->cipher_list) &&
     curl_strequal(c1->cipher_list13, c2->cipher_list13) &&
     curl_strequal(c1->curves, c2->curves) &&
     curl_strequal(c1->signature_algorithms, c2->signature_algorithms) &&
     Curl_safecmp(c1->CRLfile, c2->CRLfile) &&
     Curl_safecmp(c1->pinned_key, c2->pinned_key) &&
     curl_strequal(c1->cert_type, c2->cert_type) &&
     Curl_safecmp(c1->key, c2->key) &&
     curl_strequal(c1->key_type, c2->key_type) &&
     !Curl_timestrcmp(c1->key_passwd, c2->key_passwd))
    return TRUE;

  return FALSE;
}
```

复用连接时会比较 `verifypeer`、`verifyhost`、`verifystatus`、CA 配置、客户端证书等安全相关选项；只有这些配置一致，已有 TLS 会话才能被新请求复用。否则新建握手与校验，避免“先以宽松配置建立连接，再以严格配置复用”的校验绕过或相反的信息泄露。

### 3. ssl_prefs_check 拒绝非法版本组合

原文件 `lib/vtls/vtls.c` L163-186：
```c
static bool ssl_prefs_check(struct Curl_cfilter *cf,
                            struct Curl_easy *data)
{
  struct ssl_filter_config *conn_config = Curl_ssl_cf_get_filter_config(cf);
  /* check for CURLOPT_SSLVERSION invalid parameter value */
  if(conn_config->version >= CURL_SSLVERSION_LAST) {
    failf(data, "Unrecognized parameter value passed via CURLOPT_SSLVERSION");
    return FALSE;
  }

  switch(conn_config->version_max) {
  case CURL_SSLVERSION_MAX_NONE:
  case CURL_SSLVERSION_MAX_DEFAULT:
    break;

  default:
    if((conn_config->version_max >> 16) < conn_config->version) {
      failf(data, "CURL_SSLVERSION_MAX incompatible with CURL_SSLVERSION");
      return FALSE;
    }
  }

  return TRUE;
}
```

`ssl_prefs_check()` 检查应用设置的 SSL 版本偏好：不支持的版本位或最大值小于最小值时返回 `CURLE_BAD_FUNCTION_ARGUMENT`。该前置校验使下层 TLS 库不会收到含糊的版本范围，也避免因无效位被忽略而意外使用比预期更旧的协议版本。

### 4. Curl_pin_peer_pubkey 公钥固定校验

原文件 `lib/vtls/vtls.c` L426-470：
```c
CURLcode Curl_pin_peer_pubkey(struct Curl_easy *data,
                              const char *pinnedpubkey,
                              const unsigned char *pubkey, size_t pubkeylen)
{
  CURLcode result = CURLE_SSL_PINNEDPUBKEYNOTMATCH;

  /* if a path was not specified, do not pin */
  if(!pinnedpubkey)
    return CURLE_OK;
  if(!pubkey || !pubkeylen)
    return result;

  /* only do this if pinnedpubkey starts with "sha256//", length 8 */
  if(!strncmp(pinnedpubkey, "sha256//", 8)) {
    CURLcode encode;
    char *cert_hash = NULL;
    const char *pinned_hash, *end_pos;
    size_t cert_hash_len = 0, pinned_hash_len;
    uint8_t *sha256_digest;

    /* compute sha256sum of public key */
    sha256_digest = curlx_malloc(CURL_SHA256_DIGEST_LEN);
    if(!sha256_digest)
      return CURLE_OUT_OF_MEMORY;
    encode = Curl_sha256it(sha256_digest, pubkey, pubkeylen);
    if(!encode)
      encode = curlx_base64_encode(sha256_digest, CURL_SHA256_DIGEST_LEN,
                                   &cert_hash, &cert_hash_len);
    curlx_safefree(sha256_digest);

    if(encode)
      return encode;

    infof(data, " public key hash: sha256//%s", cert_hash);

    pinned_hash = pinnedpubkey;
    while(pinned_hash &&
          !strncmp(pinned_hash, "sha256//", CURL_CSTRLEN("sha256//"))) {
      pinned_hash = pinned_hash + CURL_CSTRLEN("sha256//");
      end_pos = strchr(pinned_hash, ';');
      pinned_hash_len = end_pos ?
                        (size_t)(end_pos - pinned_hash) : strlen(pinned_hash);

      /* compare base64 sha256 digests */
      if(cert_hash_len == pinned_hash_len &&
```

未配置 pin 时直接成功；配置了 pin 时要求提供公钥数据。对以 `sha256//` 开头的配置，函数计算公钥的 SHA-256 再做 Base64，并与分号分隔的多个哈希逐一比较；无匹配返回 `CURLE_SSL_PINNEDPUBKEYNOTMATCH`。这把身份信任从 CA 链扩展到具体公钥。

### 5. Curl_ssl_peer_init 的 peer 类型与 SNI 生成

原文件 `lib/vtls/vtls.c` L841-914：
```c
void Curl_ssl_peer_cleanup(struct ssl_peer *peer)
{
  Curl_peer_unlink(&peer->origin);
  Curl_peer_unlink(&peer->peer);
  curlx_safefree(peer->sni);
  curlx_safefree(peer->scache_key);
  peer->transport = TRNSPRT_NONE;
  peer->type = CURL_SSL_PEER_DNS;
}

static ssl_peer_type get_peer_type(const char *hostname)
{
  if(hostname && hostname[0]) {
#ifdef USE_IPV6
    struct in6_addr addr;
#else
    struct in_addr addr;
#endif
    if(curlx_inet_pton(PTON_V4, hostname, &addr))
      return CURL_SSL_PEER_IPV4;
#ifdef USE_IPV6
    else if(curlx_inet_pton(PTON_V6, hostname, &addr)) {
      return CURL_SSL_PEER_IPV6;
    }
#endif
  }
  return CURL_SSL_PEER_DNS;
}

CURLcode Curl_ssl_peer_init(struct ssl_peer *ssl_peer,
                            struct Curl_peer *origin,
                            struct Curl_peer *peer,
                            struct ssl_filter_config *sslc,
                            const char *tls_id,
                            uint8_t transport)
{
  CURLcode result = CURLE_OUT_OF_MEMORY;

  /* We expect a clean struct, e.g. called only ONCE */
  if(!ssl_peer || !origin) {
    DEBUGASSERT(0);
    return CURLE_FAILED_INIT;
  }
  DEBUGASSERT(!ssl_peer->origin);
  DEBUGASSERT(!ssl_peer->peer);
  DEBUGASSERT(!ssl_peer->sni);
  ssl_peer->transport = transport;

  Curl_peer_link(&ssl_peer->origin, origin);
  Curl_peer_link(&ssl_peer->peer, peer);
  ssl_peer->type = get_peer_type(origin->hostname);
  if(ssl_peer->type == CURL_SSL_PEER_DNS) {
    /* not an IP address, normalize according to RCC 6066 ch. 3,
     * max len of SNI is 2^16-1, no trailing dot */
    size_t len = strlen(origin->hostname);
    if(len && (origin->hostname[len - 1] == '.'))
      len--;
    if(len < USHRT_MAX) {
      ssl_peer->sni = curlx_calloc(1, len + 1);
      if(!ssl_peer->sni)
        goto out;
      Curl_strntolower(ssl_peer->sni, origin->hostname, len);
      ssl_peer->sni[len] = 0;
    }
  }

  result = Curl_ssl_peer_key_make(ssl_peer, sslc, tls_id,
                                  &ssl_peer->scache_key);

out:
  if(result)
    Curl_ssl_peer_cleanup(ssl_peer);
  return result;
}
```

`Curl_ssl_peer_init()` 根据主机名判定 IPv4、IPv6 或 DNS 类型；仅域名生成 SNI：去掉一个尾随点、转换为小写，且长度必须小于 `USHRT_MAX`。IP 地址不生成 SNI，因为 TLS 规范中的 SNI 只允许 DNS 名。函数最后构造包含配置与 peer 信息的会话缓存键。

### 6. hostmatch 的通配、IP 与尾点规则

原文件 `lib/vtls/hostcheck.c` L42-117：
```c
static bool pmatch(const char *hostname, size_t hostlen,
                   const char *pattern, size_t patternlen)
{
  if(hostlen != patternlen)
    return FALSE;
  return curl_strnequal(hostname, pattern, hostlen);
}

/*
 * Match a hostname against a wildcard pattern.
 * E.g.
 *  "foo.host.com" matches "*.host.com".
 *
 * We use the matching rule described in RFC6125, section 6.4.3.
 * https://datatracker.ietf.org/doc/html/rfc6125#section-6.4.3
 *
 * In addition: ignore a trailing dot in the hostname. A trailing dot in the
 * certificate name is not ignored, since the TLS library verified the name
 * constraints of the chain against that name exactly as it is encoded.
 *
 * Do not allow wildcard matching on IP numbers. There are apparently
 * certificates being used with an IP address in the CN field, thus making no
 * apparent distinction between a name and an IP. We need to detect the use of
 * an IP address and not wildcard match on such names.
 *
 * Only match on "*" being used for the leftmost label, not "a*", "a*b" nor
 * "*b".
 *
 * The pattern string does not necessarily need to be null-terminated.
 *
 * Return TRUE on a match. FALSE if not.
 *
 */
static bool hostmatch(const char *hostname,
                      size_t hostlen,
                      const char *pattern,
                      size_t patternlen)
{
  const char *pattern_label_end;

  DEBUGASSERT(pattern);
  DEBUGASSERT(patternlen);
  DEBUGASSERT(hostname);
  DEBUGASSERT(hostlen);

  /* normalize the hostname by stripping off a trailing dot. The pattern is
     the name from the certificate and is used as is: a trailing dot there
     would escape the issuers' name constraints (which the TLS library checked
     against the encoded name) while still matching the normalized host */
  if(hostlen > 0 && hostname[hostlen - 1] == '.')
    hostlen--;

  if(patternlen > 2 && strncmp(pattern, "*.", 2))
    return pmatch(hostname, hostlen, pattern, patternlen);

  /* detect host as IP address or starting with a dot and fail if so */
  else if(Curl_is_ipaddr(hostname) || (hostlen > 0 && hostname[0] == '.'))
    return FALSE;

  /* We require at least 2 dots in the pattern to avoid too wide wildcard
     match. */
  pattern_label_end = memchr(pattern, '.', patternlen);
  if(!pattern_label_end ||
     (memrchr(pattern, '.', patternlen) == pattern_label_end))
    return pmatch(hostname, hostlen, pattern, patternlen);
  else {
    const char *hostname_label_end = memchr(hostname, '.', hostlen);
    if(hostname_label_end) {
      size_t skiphost = hostname_label_end - hostname;
      size_t skiplen = pattern_label_end - pattern;
      return pmatch(hostname_label_end, hostlen - skiphost,
                    pattern_label_end, patternlen - skiplen);
    }
  }
  return FALSE;
}
```

`hostmatch()` 遵循 RFC 6125 6.4.3：主机名先去掉尾随点，证书模式保留原样；IP 地址与点开头主机禁止通配；只允许最左标签整段为 `*`；证书模式至少包含两个点才允许通配。不满足通配条件时退化为大小写不敏感精确比较。这些规则避免 `*.com` 之类过宽证书匹配。

### 7. Curl_cert_hostcheck 的统一入口

原文件 `lib/vtls/hostcheck.c` L119-130：
```c
/*
 * Curl_cert_hostcheck() returns TRUE if a match and FALSE if not.
 *
 * @unittest 1397
 */
bool Curl_cert_hostcheck(const char *match, size_t matchlen,
                         const char *hostname, size_t hostlen)
{
  if(matchlen > 0 && hostlen > 0)
    return hostmatch(hostname, hostlen, match, matchlen);
  return FALSE;
}
```

`Curl_cert_hostcheck()` 仅在证书名与主机名长度都大于零时调用 `hostmatch()`，否则直接返回 FALSE。各 TLS 后端都通过这一入口做 DNS 名匹配，使 OpenSSL、GnuTLS、Schannel 等对通配符与尾点的判断保持一致。

### 8. ossl_verifyhost 基于 SAN 的主机名校验

原文件 `lib/vtls/openssl.c` L2052-2160：
```c
static CURLcode ossl_verifyhost(struct Curl_easy *data,
                                struct connectdata *conn,
                                struct ssl_peer *peer,
                                X509 *server_cert)
{
  bool matched = FALSE;
  int target; /* target type, GEN_DNS or GEN_IPADD */
  size_t addrlen = 0;
  STACK_OF(GENERAL_NAME) *altnames;
#ifdef USE_IPV6
  struct in6_addr addr;
#else
  struct in_addr addr;
#endif
  CURLcode result = CURLE_OK;
  size_t hostlen = strlen(peer->origin->hostname);

  (void)conn;
  switch(peer->type) {
  case CURL_SSL_PEER_IPV4:
    if(!curlx_inet_pton(PTON_V4, peer->origin->hostname, &addr))
      return CURLE_PEER_FAILED_VERIFICATION;
    target = GEN_IPADD;
    addrlen = sizeof(struct in_addr);
    break;
#ifdef USE_IPV6
  case CURL_SSL_PEER_IPV6:
    if(!curlx_inet_pton(PTON_V6, peer->origin->hostname, &addr))
      return CURLE_PEER_FAILED_VERIFICATION;
    target = GEN_IPADD;
    addrlen = sizeof(struct in6_addr);
    break;
#endif
  case CURL_SSL_PEER_DNS:
    target = GEN_DNS;
    break;
  default:
    DEBUGASSERT(0);
    failf(data, "unexpected SSL peer type: %d", (int)peer->type);
    return CURLE_PEER_FAILED_VERIFICATION;
  }

  /* get a "list" of alternative names */
  altnames = X509_get_ext_d2i(server_cert, NID_subject_alt_name, NULL, NULL);

  if(altnames) {
#ifdef HAVE_BORINGSSL_LIKE
    size_t numalts;
    size_t i;
#else
    int numalts;
    int i;
#endif

    /* get amount of alternatives, RFC2459 claims there MUST be at least
       one, but we do not depend on it... */
    numalts = sk_GENERAL_NAME_num(altnames);

    /* loop through all alternatives - until a dnsmatch */
    for(i = 0; (i < numalts) && !matched; i++) {
      /* get a handle to alternative name number i */
      const GENERAL_NAME *check = sk_GENERAL_NAME_value(altnames, i);

      /* only check alternatives of the same type the target is */
      if(check->type == target) {
        /* get data and length */
        const char *altptr = (const char *)ASN1_STRING_get0_data(check->d.ia5);
        size_t altlen = ossl_ASN1_STRING_get_length(check->d.ia5);

        switch(target) {
        case GEN_DNS: /* name/pattern comparison */
          if(!memchr(altptr, '\0', altlen) &&
             Curl_cert_hostcheck(altptr, altlen,
                                 peer->origin->hostname, hostlen)) {
            matched = TRUE;
            infof(data, "  subjectAltName: \"%s\" matches cert's \"%.*s\"",
                  peer->origin->user_hostname, (int)altlen, altptr);
          }
          break;

        case GEN_IPADD: /* IP address comparison */
          /* compare alternative IP address if the data chunk is the same size
             our server IP address is */
          if((altlen == addrlen) && !memcmp(altptr, &addr, altlen)) {
            matched = TRUE;
            infof(data, "  subjectAltName: \"%s\" matches cert's IP address!",
                  peer->origin->user_hostname);
          }
          break;
        }
      }
    }
    GENERAL_NAMES_free(altnames);
  }

  if(matched)
    /* an alternative name matched */
    ;
  else {
    const char *tname = (peer->type == CURL_SSL_PEER_DNS) ? "hostname" :
                        (peer->type == CURL_SSL_PEER_IPV4) ?
                        "IPv4 address" : "IPv6 address";
    infof(data, " subjectAltName does not match %s %s", tname,
          peer->origin->user_hostname);
    failf(data, "SSL: no alternative certificate subject name matches "
          "target %s '%s'", tname, peer->origin->user_hostname);
    result = CURLE_PEER_FAILED_VERIFICATION;
  }

```

OpenSSL 后端按 peer 类型选择目标：IPv4/IPv6 使用 `GEN_IPADD` 做字节长度与内容比较，DNS 使用 `GEN_DNS` 并拒绝嵌入 NUL 的名字，然后调用 `Curl_cert_hostcheck()`。只检查 subjectAltName 中的匹配类型，不匹配时记录 SAN 并返回 `CURLE_PEER_FAILED_VERIFICATION`；不再回退到 CN。

## 二、证书链、OCSP 与后端校验实现

### 9. SSL_CTX_set_verify 的校验模式设置

原文件 `lib/vtls/openssl.c` L3957-3970：
```c
  {
    int (*verify_cb)(int, X509_STORE_CTX *) = NULL;
    int verify_mode = conn_config->verifypeer ?
                      SSL_VERIFY_PEER : SSL_VERIFY_NONE;
#ifdef USE_APPLE_SECTRUST
    if(conn_config->native_ca_store) {
      /* We want to verify via SecTrust should OpenSSL's own verify fail.
       * For this, we want SSL_connect() to succeed in spite of a verify
       * fail. So we install a callback that is always happy. */
      verify_cb = ossl_verify_cb_continue;
    }
#endif
    SSL_CTX_set_verify(octx->ssl_ctx, verify_mode, verify_cb);
  }
```

根据 `conn_config->verifypeer` 选择 `SSL_VERIFY_PEER` 或 `SSL_VERIFY_NONE` 传给 `SSL_CTX_set_verify()`；当启用 Apple SecTrust 作为原生 CA 回退时，安装一个总是继续的校验回调，让 OpenSSL 自身失败后仍能进入 SecTrust 二次验证分支。该回调并不意味着跳过最终校验。

### 10. Curl_ossl_check_peer_cert 的校验顺序

原文件 `lib/vtls/openssl.c` L4790-4885：
```c
CURLcode Curl_ossl_check_peer_cert(struct Curl_cfilter *cf,
                                   struct Curl_easy *data,
                                   struct ossl_ctx *octx,
                                   struct ssl_peer *peer)
{
  struct connectdata *conn = CF_CONN(cf);
  struct ssl_easy_config *ssl_config = Curl_ssl_cf_get_easy_config(cf, data);
  struct ssl_filter_config *conn_config = Curl_ssl_cf_get_filter_config(cf);
  CURLcode result = CURLE_OK;
  long ossl_verify;
  X509 *server_cert;
  bool verified = FALSE;

  /* we may have offered a session, but the server decides if it resumes */
  if(octx->reused_session && !SSL_session_reused(octx->ssl)) {
    infof(data, "SSL session not resumed by server, doing full checks");
    octx->reused_session = FALSE;
  }

  if(data->set.ssl.certinfo && !octx->reused_session) {
    /* asked to gather certificate info. Reused sessions do not have cert
       chains */
    result = ossl_certchain(data, octx->ssl);
    if(result)
      return result;
  }

  server_cert = SSL_get1_peer_certificate(octx->ssl);
  if(!server_cert) {
    /* no verification at all, this maybe acceptable */
    if(!(conn_config->verifypeer || conn_config->verifyhost) &&
       !conn_config->pinned_key)
      goto out;

    failf(data, "SSL: could not get peer certificate");
    result = CURLE_PEER_FAILED_VERIFICATION;
    goto out;
  }

#ifdef CURLVERBOSE
  result = ossl_infof_cert(cf, data, server_cert);
  if(result)
    goto out;
  infof_certstack(data, octx->ssl);
#endif

  if(conn_config->verifyhost) {
    result = ossl_verifyhost(data, conn, peer, server_cert);
    if(result)
      goto out;
  }
  /* `verifyhost` is either OK or not requested from here on */

  ossl_verify = SSL_get_verify_result(octx->ssl);
  ssl_config->certverifyresult = ossl_verify;
  infof(data, "OpenSSL verify result: %lx", (unsigned long)ossl_verify);

  verified = (ossl_verify == X509_V_OK);
  if(verified)
    infof(data, "SSL certificate verified via OpenSSL.");

#ifdef USE_APPLE_SECTRUST
  if(!verified && conn_config->verifypeer && conn_config->native_ca_store) {
    /* we verify using Apple SecTrust *unless* OpenSSL already verified.
     * This may happen if the application intercepted the OpenSSL callback
     * and installed its own. */
    result = ossl_apple_verify(cf, data, octx, peer);
    if(result && (result != CURLE_PEER_FAILED_VERIFICATION))
      goto out; /* unexpected error */
    if(octx->sectrust_verified) {
      infof(data, "SSL certificate verified via Apple SecTrust.");
      ssl_config->certverifyresult = X509_V_OK;
      verified = TRUE;
    }
  }
#endif

  if(!verified) {
    /* no trust established, report the OpenSSL status */
    if(conn_config->verifypeer) {
      failf(data, "SSL certificate OpenSSL verify result: %s (%ld)",
            X509_verify_cert_error_string(ossl_verify), ossl_verify);
      result = CURLE_PEER_FAILED_VERIFICATION;
      goto out;
    }
    infof(data, " SSL certificate verification failed, continuing anyway!");
  }

#ifndef OPENSSL_NO_OCSP
  if(conn_config->verifystatus &&
#ifdef USE_APPLE_SECTRUST
    /* When SecTrust did the verify and has the capability, no need. */
     !(octx->sectrust_verified && Curl_vtls_apple_verifies_ocsp(cf, data)) &&
#endif
     !octx->reused_session) {
    result = verifystatus(cf, data, octx);
```

若声称复用会话但服务器未真正恢复，会清除复用标志并执行完整检查；随后取对端证书，若既未要求 verifypeer/verifyhost 也无公钥 pin 才允许无证书通过。开启 verifyhost 时先做主机名校验，再读取 `SSL_get_verify_result()` 判断是否 `X509_V_OK`，必要时回退 Apple SecTrust；verifypeer 开启且仍未通过时返回 `CURLE_PEER_FAILED_VERIFICATION`，之后才进入 OCSP 校验。

### 11. 公钥 pin 的 DER 提取与比对

原文件 `lib/vtls/openssl.c` L4425-4467：
```c
static CURLcode ossl_pkp_pin_peer_pubkey(struct Curl_easy *data, X509 *cert,
                                         const char *pinnedpubkey)
{
  /* Scratch */
  int len1 = 0, len2 = 0;
  unsigned char *buff1 = NULL, *temp = NULL;

  /* Result is returned to caller */
  CURLcode result = CURLE_SSL_PINNEDPUBKEYNOTMATCH;

  /* if a path was not specified, do not pin */
  if(!pinnedpubkey)
    return CURLE_OK;

  if(!cert)
    return result;

  do {
    /* Get the subjectPublicKeyInfo */
    /* https://groups.google.com/group/mailing.openssl.users/browse_thread/thread/d61858dae102c6c7 */
    len1 = i2d_X509_PUBKEY(X509_get_X509_PUBKEY(cert), NULL);
    if(len1 < 1)
      break; /* failed */

    buff1 = temp = curlx_malloc(len1);
    if(!buff1)
      break; /* failed */

    /* https://docs.openssl.org/master/man3/d2i_X509/ */
    len2 = i2d_X509_PUBKEY(X509_get_X509_PUBKEY(cert), &temp);

    /*
     * These checks are verifying we got back the same values as when we
     * sized the buffer. it is pretty weak since they should always be the
     * same, but it gives us something to test.
     */
    if((len1 != len2) || !temp || ((temp - buff1) != len1))
      break; /* failed */

    /* End Gyrations */

    /* The one good exit point */
    result = Curl_pin_peer_pubkey(data, pinnedpubkey, buff1, len1);
```

该段从对端证书链提取叶子证书的公钥，经 OpenSSL 接口导出为 DER 后调用 `Curl_pin_peer_pubkey()`；返回值若非成功即为证书错误或 pin 不匹配。它把 pin 校验收束在证书校验链路中，与 hostname、CA 链校验共同决定连接是否可继续。

### 12. OCSP 响应解析与签名校验

原文件 `lib/vtls/openssl.c` L2165-2240：
```c
static CURLcode verifystatus(struct Curl_cfilter *cf,
                             struct Curl_easy *data,
                             struct ossl_ctx *octx)
{
  int i, ocsp_status;
#ifdef HAVE_BORINGSSL_LIKE
  const uint8_t *status;
#else
  unsigned char *status;
#endif
  const unsigned char *p;
  CURLcode result = CURLE_OK;
  OCSP_RESPONSE *rsp = NULL;
  OCSP_BASICRESP *br = NULL;
  X509_STORE     *st = NULL;
  STACK_OF(X509) *ch = NULL;
  X509 *cert;
  OCSP_CERTID *id = NULL;
  int cert_status, crl_reason;
  ASN1_GENERALIZEDTIME *rev, *thisupd, *nextupd;
  int ret;
  long len;

  (void)cf;
  DEBUGASSERT(octx);

  len = (long)SSL_get_tlsext_status_ocsp_resp(octx->ssl, &status);

  if(!status) {
    failf(data, "No OCSP response received");
    result = CURLE_SSL_INVALIDCERTSTATUS;
    goto end;
  }
  p = status;
  rsp = d2i_OCSP_RESPONSE(NULL, &p, len);
  if(!rsp) {
    failf(data, "Invalid OCSP response");
    result = CURLE_SSL_INVALIDCERTSTATUS;
    goto end;
  }

  ocsp_status = OCSP_response_status(rsp);
  if(ocsp_status != OCSP_RESPONSE_STATUS_SUCCESSFUL) {
    failf(data, "Invalid OCSP response status: %s (%d)",
          OCSP_response_status_str(ocsp_status), ocsp_status);
    result = CURLE_SSL_INVALIDCERTSTATUS;
    goto end;
  }

  br = OCSP_response_get1_basic(rsp);
  if(!br) {
    failf(data, "Invalid OCSP response");
    result = CURLE_SSL_INVALIDCERTSTATUS;
    goto end;
  }

#if !defined(HAVE_BORINGSSL_LIKE) && \
  !(defined(LIBRESSL_VERSION_NUMBER) && LIBRESSL_VERSION_NUMBER < 0x3060000fL)
  ch = SSL_get0_verified_chain(octx->ssl);
#else
  ch = SSL_get_peer_cert_chain(octx->ssl);
#endif
  if(!ch) {
    failf(data, "Could not get peer certificate chain");
    result = CURLE_SSL_INVALIDCERTSTATUS;
    goto end;
  }
  st = SSL_CTX_get_cert_store(octx->ssl_ctx);

  if(OCSP_basic_verify(br, ch, st, 0) <= 0) {
    failf(data, "OCSP response verification failed");
    result = CURLE_SSL_INVALIDCERTSTATUS;
    goto end;
  }

  /* Compute the certificate's ID */
```

`verifystatus()` 读取 TLS 扩展中的 OCSP 响应，缺失或 ASN.1 解码失败返回 `CURLE_SSL_INVALIDCERTSTATUS`；响应状态必须为 `SUCCESSFUL`，并取得 basic response。随后取已验证证书链，调用 `OCSP_basic_verify()` 校验响应签名与签发者关系，失败同样以无效证书状态终止。

### 13. OCSP 时效与撤销状态判断

原文件 `lib/vtls/openssl.c` L2280-2310：
```c
   * - 3rd param: how many seconds of clock skew we allow between
   *   our clock and the instance that issued the OCSP response
   * - 4th param: how many seconds in the past `thisupd` may be, with
   *   -1 meaning there is no limit. 345600 is four days. */
  if(!OCSP_check_validity(thisupd, nextupd, 300L, 345600)) {
    failf(data, "OCSP response has expired");
    result = CURLE_SSL_INVALIDCERTSTATUS;
    goto end;
  }

  infof(data, "SSL certificate status: %s (%d)",
        OCSP_cert_status_str(cert_status), cert_status);

  switch(cert_status) {
  case V_OCSP_CERTSTATUS_GOOD:
    break;

  case V_OCSP_CERTSTATUS_REVOKED:
    result = CURLE_SSL_INVALIDCERTSTATUS;
    failf(data, "SSL certificate revocation reason: %s (%d)",
          OCSP_crl_reason_str(crl_reason), crl_reason);
    goto end;

  case V_OCSP_CERTSTATUS_UNKNOWN:
  default:
    result = CURLE_SSL_INVALIDCERTSTATUS;
    goto end;
  }

end:
  if(br)
```

`OCSP_check_validity()` 允许 300 秒时钟偏差，并限制 `thisupd` 最多回溯 345600 秒（四天）；过期响应被拒绝。随后按 `cert_status` 分支处理：GOOD 继续，REVOKED 与 UNKNOWN 均返回 `CURLE_SSL_INVALIDCERTSTATUS`，其中 REVOKED 附带撤销原因日志。

### 14. Schannel 的 verifypeer、撤销与主机名检查开关

原文件 `lib/vtls/schannel.c` L765-800：
```c
  if(conn_config->verifypeer) {
    if(backend->use_manual_cred_validation)
      flags = SCH_CRED_MANUAL_CRED_VALIDATION;
    else
      flags = SCH_CRED_AUTO_CRED_VALIDATION;

    if(conn_config->no_revoke) {
      flags |= SCH_CRED_IGNORE_NO_REVOCATION_CHECK |
               SCH_CRED_IGNORE_REVOCATION_OFFLINE;

      DEBUGF(infof(data, "schannel: disabled server certificate revocation "
                         "checks"));
    }
    else if(conn_config->revoke_best_effort) {
      flags |= SCH_CRED_IGNORE_NO_REVOCATION_CHECK |
               SCH_CRED_IGNORE_REVOCATION_OFFLINE |
               SCH_CRED_REVOCATION_CHECK_CHAIN;

      DEBUGF(infof(data, "schannel: ignore revocation offline errors"));
    }
    else {
      flags |= SCH_CRED_REVOCATION_CHECK_CHAIN;

      DEBUGF(infof(data, "schannel: checking server certificate revocation"));
    }
  }
  else {
    flags = SCH_CRED_MANUAL_CRED_VALIDATION |
            SCH_CRED_IGNORE_NO_REVOCATION_CHECK |
            SCH_CRED_IGNORE_REVOCATION_OFFLINE;
    DEBUGF(infof(data, "schannel: disabled server cert revocation checks"));
  }

  if(!conn_config->verifyhost) {
    flags |= SCH_CRED_NO_SERVERNAME_CHECK;
    DEBUGF(infof(data, "schannel: verifyhost setting prevents Schannel from "
```

Schannel 在 `verifypeer` 开启时按配置选择自动或手动凭据验证：`no_revoke` 忽略全部撤销检查，`revoke_best_effort` 忽略离线/无响应但保留链检查，默认设置 `SCH_CRED_REVOCATION_CHECK_CHAIN`。关闭 `verifyhost` 时追加 `SCH_CRED_NO_SERVERNAME_CHECK`，意味着主机名不匹配不会被系统层拦截，只可能在后续显式检查中体现。

### 15. Schannel 会话复用与 SNI 主机名警告

原文件 `lib/vtls/schannel.c` L904-945：
```c
  if(Curl_ssl_scache_use(cf, data)) {
    struct Curl_schannel_cred *old_cred;
    Curl_ssl_scache_lock(data);
    old_cred = Curl_ssl_scache_get_obj(cf, data, connssl->peer.scache_key);
    if(old_cred) {
      LONG updated_refcount;
      backend->cred = old_cred;
      DEBUGF(infof(data, "schannel: reusing existing credential handle"));

      /* increment the reference counter of the credential/session handle */
      updated_refcount = InterlockedIncrement(&backend->cred->refcount);
      (void)updated_refcount;
      DEBUGF(infof(data,
                   "schannel: incremented credential handle refcount = %ld",
                   updated_refcount));
    }
    Curl_ssl_scache_unlock(data);
  }

  if(!backend->cred) {
    char *snihost;
    result = schannel_acquire_credential_handle(cf, data);
    if(result || !backend->cred)
      return result;
    /* schannel_acquire_credential_handle() sets backend->cred accordingly or
       it returns error otherwise. */

    /* A hostname associated with the credential is needed by
       InitializeSecurityContext for SNI and other reasons. */
    snihost = connssl->peer.sni ?
      connssl->peer.sni : connssl->peer.origin->hostname;
    backend->cred->sni_hostname = curlx_convert_UTF8_to_tchar(snihost);
    if(!backend->cred->sni_hostname)
      return CURLE_OUT_OF_MEMORY;
  }

  /* Warn if SNI is disabled due to use of an IP address */
  if(connssl->peer.type != CURL_SSL_PEER_DNS) {
    infof(data, "schannel: using IP address, SNI is not supported by OS.");
  }

  if(backend->use_alpn) {
```

若配置允许会话缓存且命中旧凭据，Schannel 直接复用凭据句柄并递增引用计数；否则获取新的凭据句柄。新建凭据时使用 `peer.sni` 或原始主机名转成 UTF-16 作为 SNI，随后若 peer 类型不是 DNS（即 IP 地址），打印 SNI 不受操作系统支持的提示。

### 16. Curl_verify_host 的 IP SAN 与 DNS 逐一匹配

原文件 `lib/vtls/schannel_verify.c` L473-625：
```c
/* Verify the server's hostname */
CURLcode Curl_verify_host(struct Curl_cfilter *cf, struct Curl_easy *data)
{
  CURLcode result = CURLE_PEER_FAILED_VERIFICATION;
  struct ssl_connect_data *connssl = cf->ctx;
  CERT_CONTEXT *pCertContextServer = NULL;
  SECURITY_STATUS sspi_status;
  TCHAR *cert_hostname_buff = NULL;
  size_t cert_hostname_buff_index = 0;
  const char *conn_hostname = connssl->peer.origin->hostname;
  size_t hostlen = strlen(conn_hostname);
  DWORD len = 0;
  DWORD actual_len = 0;
  PCERT_ALT_NAME_INFO alt_name_info = NULL;
  DWORD alt_name_info_size = 0;
  struct num_ip_data ip_blob = { 0 };
  bool understands_ipsan;
  struct num_ip_data *p = &ip_blob;
  DWORD i;

  sspi_status =
    Curl_pSecFn->QueryContextAttributes(&BACKEND->ctxt->ctxt_handle,
                                        SECPKG_ATTR_REMOTE_CERT_CONTEXT,
                                        &pCertContextServer);

  if((sspi_status != SEC_E_OK) || !pCertContextServer) {
    char buffer[WINAPI_ERROR_LEN];
    failf(data, "schannel: Failed to read remote certificate context: %s",
          Curl_sspi_strerror(sspi_status, buffer, sizeof(buffer)));
    goto cleanup;
  }

  understands_ipsan = Curl_platform_supports(SUPPORTS_IP_SAN);

  if(get_num_host_info(p, conn_hostname) || !understands_ipsan) {
    if(!get_alt_name_info(data, pCertContextServer,
                          &alt_name_info, &alt_name_info_size)) {
      goto cleanup;
    }
  }

  if(p->size && alt_name_info) {
    for(i = 0; i < alt_name_info->cAltEntry; ++i) {
      PCERT_ALT_NAME_ENTRY entry = &alt_name_info->rgAltEntry[i];
      if(entry->dwAltNameChoice == CERT_ALT_NAME_IP_ADDRESS) {
        if(entry->IPAddress.cbData == p->size) {
          if(!memcmp(entry->IPAddress.pbData, &p->bData,
                     entry->IPAddress.cbData)) {
            result = CURLE_OK;
            infof(data,
             "schannel: connection hostname (%s) matched cert's IP address!",
             conn_hostname);
            break;
          }
        }
      }
    }
  }
  else {
    /* Determine the size of the string needed for the cert hostname */
    len = cert_get_name_string(data, pCertContextServer,
                               NULL, 0, alt_name_info, understands_ipsan);
    if(len == 0) {
      failf(data,
            "schannel: CertGetNameString() returned no "
            "certificate name information");
      goto cleanup;
    }

    /* CertGetNameString guarantees that the returned name does not contain
     * embedded NUL bytes. This appears to be undocumented behavior.
     */
    cert_hostname_buff = curlx_malloc(len * sizeof(TCHAR));
    if(!cert_hostname_buff) {
      result = CURLE_OUT_OF_MEMORY;
      goto cleanup;
    }
    actual_len = cert_get_name_string(data, pCertContextServer,
                                      (LPTSTR)cert_hostname_buff, len,
                                      alt_name_info, understands_ipsan);

    /* Sanity check */
    if(actual_len != len) {
      failf(data,
            "schannel: CertGetNameString() returned certificate "
            "name information of unexpected size");
      goto cleanup;
    }

    /* cert_hostname_buff contains all DNS names, where each name is
     * null-terminated and the last DNS name is double null-terminated. Due to
     * this encoding, use the length of the buffer to iterate over all names.
     */
    while(cert_hostname_buff_index < len &&
          cert_hostname_buff[cert_hostname_buff_index] != TEXT('\0') &&
          result == CURLE_PEER_FAILED_VERIFICATION) {
      char *cert_hostname;

      /* Comparing the cert name and the connection hostname encoded as UTF-8
       * is acceptable since both values are assumed to use ASCII
       * (or some equivalent) encoding
       */
      cert_hostname = curlx_convert_tchar_to_UTF8(
        &cert_hostname_buff[cert_hostname_buff_index]);
      if(!cert_hostname) {
        result = CURLE_OUT_OF_MEMORY;
      }
      else {
        if(Curl_cert_hostcheck(cert_hostname, strlen(cert_hostname),
                               conn_hostname, hostlen)) {
          infof(data, "schannel: connection hostname (%s) validated "
                "against certificate name (%s)",
                conn_hostname, cert_hostname);
          result = CURLE_OK;
        }
        else {
          size_t cert_hostname_len;

          infof(data,
                "schannel: connection hostname (%s) did not match "
                "against certificate name (%s)",
                conn_hostname, cert_hostname);

          cert_hostname_len =
            _tcslen(&cert_hostname_buff[cert_hostname_buff_index]);

          /* Move on to next cert name */
          cert_hostname_buff_index += cert_hostname_len + 1;

          result = CURLE_PEER_FAILED_VERIFICATION;
        }
        curlx_free(cert_hostname);
      }
    }

    if(result == CURLE_PEER_FAILED_VERIFICATION) {
      failf(data,
            "schannel: CertGetNameString() failed to match "
            "connection hostname (%s) against server certificate names",
            conn_hostname);
    }
    else if(result != CURLE_OK)
      failf(data, "schannel: server certificate name verification failed");
  }

cleanup:
  LocalFree(alt_name_info);
  curlx_safefree(cert_hostname_buff);

  if(pCertContextServer)
    CertFreeCertificateContext(pCertContextServer);

  return result;
```

函数从 Schannel 上下文读取远端证书，提取 SAN 列表；对 IP 地址按字节长度和内容做精确比较，对 DNS 名逐一调用 `Curl_cert_hostcheck()`。匹配成功返回 `CURLE_OK`，否则清理后返回 `CURLE_PEER_FAILED_VERIFICATION`。这弥补了关闭系统主机名检查或平台不自动处理 IP SAN 时的校验空缺。

### 17. Curl_verify_certificate 的信任链与自定义 CA 构建

原文件 `lib/vtls/schannel_verify.c` L628-700：
```c
/* Verify the server's certificate and hostname */
CURLcode Curl_verify_certificate(struct Curl_cfilter *cf,
                                 struct Curl_easy *data)
{
  struct ssl_connect_data *connssl = cf->ctx;
  struct ssl_filter_config *conn_config = Curl_ssl_cf_get_filter_config(cf);
  SECURITY_STATUS sspi_status;
  CURLcode result = CURLE_OK;
  CERT_CONTEXT *pCertContextServer = NULL;
  const CERT_CHAIN_CONTEXT *pChainContext = NULL;
  HCERTCHAINENGINE cert_chain_engine = NULL;
  HCERTSTORE trust_store = NULL;
  HCERTSTORE own_trust_store = NULL;

  DEBUGASSERT(BACKEND);

  sspi_status =
    Curl_pSecFn->QueryContextAttributes(&BACKEND->ctxt->ctxt_handle,
                                        SECPKG_ATTR_REMOTE_CERT_CONTEXT,
                                        &pCertContextServer);

  if((sspi_status != SEC_E_OK) || !pCertContextServer) {
    char buffer[WINAPI_ERROR_LEN];
    failf(data, "schannel: Failed to read remote certificate context: %s",
          Curl_sspi_strerror(sspi_status, buffer, sizeof(buffer)));
    result = CURLE_PEER_FAILED_VERIFICATION;
  }

  if(result == CURLE_OK &&
     (conn_config->CAfile || conn_config->ca_info_blob) &&
     BACKEND->use_manual_cred_validation) {
    /*
     * Create a chain engine that uses the certificates in the CA file as
     * trusted certificates. This is only supported on Windows 7+.
     */

    if(!Curl_platform_supports(SUPPORTS_CA_BUNDLE)) {
      failf(data, "schannel: this version of Windows is too old to support "
            "certificate verification via CA bundle file.");
      result = CURLE_SSL_CACERT_BADFILE;
    }
    else {
      /* try cache */
      trust_store = Curl_schannel_get_cached_cert_store(cf, data);

      if(trust_store) {
        infof(data, "schannel: reusing certificate store from cache");
      }
      else {
        /* Open the certificate store */
        trust_store = CertOpenStore(CERT_STORE_PROV_MEMORY,
                                    0,
                                    (HCRYPTPROV)NULL,
                                    CERT_STORE_CREATE_NEW_FLAG,
                                    NULL);
        if(!trust_store) {
          char buffer[WINAPI_ERROR_LEN];
          failf(data, "schannel: failed to create certificate store: %s",
                curlx_winapi_strerror(GetLastError(), buffer, sizeof(buffer)));
          result = CURLE_SSL_CACERT_BADFILE;
        }
        else {
          const struct curl_blob *ca_info_blob = conn_config->ca_info_blob;
          own_trust_store = trust_store;

          if(ca_info_blob) {
            result = add_certs_data_to_store(trust_store,
                                             (const char *)ca_info_blob->data,
                                             ca_info_blob->len,
                                             "(memory blob)",
                                             data);
          }
          else {
```

该入口读取远端证书，若配置了 CAfile 或 CA blob 且使用手动验证，则创建独立信任存储并把 CA 证书加入其中；证书句柄读取失败、系统过旧或存储创建失败会映射到 `CURLE_PEER_FAILED_VERIFICATION` 或 `CURLE_SSL_CACERT_BADFILE`。信任链与撤销判断在此完成，随后才调用主机名校验。

## 三、ASN.1 解析、GnuTLS 与会话缓存边界

### 18. ASN.1 解析的最大结构尺寸

原文件 `lib/vtls/x509asn1.c` L45-60：
```c

/*
 * Constants.
 */

/* Largest supported ASN.1 structure. */
#define CURL_ASN1_MAX                   ((size_t)0x40000)      /* 256K */

#ifdef WANT_EXTRACT_CERTINFO

/* ASN.1 OID table entry. */
struct Curl_OID {
  const char *numoid;  /* Dotted-numeric OID. */
  const char *textoid; /* OID name. */
};

```

`CURL_ASN1_MAX` 设为 `0x40000`（256 KiB），限制单个 ASN.1 结构可接受的输入大小，用于 SCHANNEL 与证书信息提取等手写解析路径。对超大证书或畸形长度字段，解析在入口即被拒绝，避免长度声明驱动过量读取或分配。

### 19. ASN.1 递归层数与长标签拒绝

原文件 `lib/vtls/x509asn1.c` L128-165：
```c
#define CURL_ASN1_MAX_RECURSIONS    16

static const uint8_t *getASN1Element_(struct Curl_asn1Element *elem,
                                      const uint8_t *beg, const uint8_t *end,
                                      size_t lvl)
{
  uint8_t b;
  size_t len;
  struct Curl_asn1Element lelem;

  /* Get a single ASN.1 element into `elem', parse ASN.1 string at `beg'
     ending at `end'.
     Returns a pointer in source string after the parsed element, or NULL
     if an error occurs. */
  if(!beg || !end || beg >= end || !*beg ||
     ((size_t)(end - beg) > CURL_ASN1_MAX) ||
     lvl++ >= CURL_ASN1_MAX_RECURSIONS)
    return NULL;

  /* Process header byte. */
  elem->header = beg;
  b = *beg++;
  elem->constructed = (b & 0x20) != 0;
  elem->eclass = (b >> 6) & 3;
  b &= 0x1F;
  if(b == 0x1F)
    return NULL; /* Long tag values not supported here. */
  elem->tag = b;

  /* Process length. */
  if(beg >= end)
    return NULL;
  b = *beg++;
  if(!(b & 0x80))
    len = b;
  else {
    b &= 0x7F;
    if(!b) {
```

`getASN1Element_()` 在入口检查空指针、区间、长度超过 `CURL_ASN1_MAX` 以及递归层数达到 `CURL_ASN1_MAX_RECURSIONS`（16）时直接返回 NULL；遇到长标签（0x1F）也不支持。长度解析还检查截断与溢出。这些防护针对恶意 DER 结构可能造成的递归或长度解析问题。

### 20. GnuTLS 的 CA、CRL 与原生信任库边界

原文件 `lib/vtls/gtls.c` L495-560：
```c
      }
    }
    else
      infof(data, "  CA Blob: %d certificates", rc);
  }
  /* CURLOPT_CAINFO_BLOB overrides CURLOPT_CAINFO */
  else if(config->CAfile) {
    /* set the trusted CA cert bundle file */
    gnutls_certificate_set_verify_flags(creds,
                                        GNUTLS_VERIFY_ALLOW_X509_V1_CA_CRT);

    rc = gnutls_certificate_set_x509_trust_file(creds,
                                                config->CAfile,
                                                GNUTLS_X509_FMT_PEM);
    creds_are_empty = creds_are_empty && (rc <= 0);
    if(rc < 0) {
      infof(data, "error reading CA cert file %s (%s)%s",
            config->CAfile, gnutls_strerror(rc),
            (creds_are_empty ? "" : ", continuing anyway"));
      if(creds_are_empty) {
        ssl_config->certverifyresult = rc;
        return CURLE_SSL_CACERT_BADFILE;
      }
    }
    else
      infof(data, "  CAfile: %d certificates in %s", rc, config->CAfile);
  }

  if(config->CApath) {
    /* set the trusted CA cert directory */
    rc = gnutls_certificate_set_x509_trust_dir(creds, config->CApath,
                                               GNUTLS_X509_FMT_PEM);
    creds_are_empty = creds_are_empty && (rc <= 0);
    if(rc < 0) {
      infof(data, "error reading CA cert file %s (%s)%s",
            config->CApath, gnutls_strerror(rc),
            (creds_are_empty ? "" : ", continuing anyway"));
      if(creds_are_empty) {
        ssl_config->certverifyresult = rc;
        return CURLE_SSL_CACERT_BADFILE;
      }
    }
    else
      infof(data, "  CApath: %d certificates in %s", rc, config->CApath);
  }

  if(creds_are_empty)
    infof(data, "  no trust anchors configured");

#ifdef USE_APPLE_SECTRUST
  if(config->CRLfile && config->native_ca_store) {
    failf(data, "gnutls: CRL file not supported with native CA store; "
          "the platform verifier has no CRL attachment API");
    return CURLE_NOT_BUILT_IN;
  }
#endif
  if(config->CRLfile) {
    /* set the CRL list file */
    rc = gnutls_certificate_set_x509_crl_file(creds, config->CRLfile,
                                              GNUTLS_X509_FMT_PEM);
    if(rc < 0) {
      failf(data, "error reading CRL file %s (%s)",
            config->CRLfile, gnutls_strerror(rc));
      return CURLE_SSL_CRL_BADFILE;
    }
    else
```

GnuTLS 后端在无 CA blob 时按 CAfile 设置信任文件并启用 `GNUTLS_VERIFY_ALLOW_X509_V1_CA_CRT`；CA 读取失败且信任库为空时返回 `CURLE_SSL_CACERT_BADFILE`。若同时配置 Apple SecTrust 原生库与 CRL 文件，代码明确报错返回 `CURLE_NOT_BUILT_IN`，因为平台验证器没有 CRL 挂接接口；随后才加载 CRL 文件并对失败返回 `CURLE_SSL_CRL_BADFILE`。

### 21. TLS 会话缓存键的字段边界编码

原文件 `lib/vtls/vtls_scache.c` L67-110：
```c
static CURLcode cf_ssl_peer_key_add_string(struct dynbuf *buf,
                                           const char *name,
                                           const char *value)
{
  return curlx_dyn_addf(buf, ":%s-%zu:%s", name, strlen(value), value);
}

static CURLcode cf_ssl_peer_key_add_path(struct dynbuf *buf,
                                         const char *name,
                                         const char *path,
                                         bool *is_local)
{
  if(path && path[0]) {
    /* We try to add absolute paths, so that the session key can stay valid
     * when used in another process with different CWD. When a path does not
     * exist, this does not work. Then, we add the path as is. */
#ifdef _WIN32
    char *abspath = _fullpath(NULL, path, 0);
    if(abspath) {
      CURLcode result = cf_ssl_peer_key_add_string(buf, name, abspath);
      /* !checksrc! disable BANNEDFUNC 1 */
      free(abspath); /* allocated by CRT, use system free() */
      return result;
    }
    *is_local = TRUE;
#elif defined(HAVE_REALPATH)
    if(path[0] != '/') {
      char *abspath = realpath(path, NULL);
      if(abspath) {
        CURLcode result = cf_ssl_peer_key_add_string(buf, name, abspath);
        /* !checksrc! disable BANNEDFUNC 1 */
        free(abspath); /* allocated by libc, free without memdebug */
        return result;
      }
      *is_local = TRUE;
    }
#else
    (void)is_local;
#endif
    return cf_ssl_peer_key_add_string(buf, name, path);
  }
  return CURLE_OK;
}

```

会话缓存键构造时，每个字符串字段按“名称-长度:值”格式添加，路径尽量转为绝对路径，使不同工作目录或不同进程之间不会把不同文件误认为同一配置。长度前缀避免字段边界歧义，防止两个不同的 CA 或证书路径拼接后产生相同缓存键。

### 22. 密码套件名称映射表

原文件 `lib/vtls/cipher_suite.c` L49-90：
```c
/* Text for cipher suite parts (max 64 entries),
   keep indexes below in sync with this! */
static const char cs_txt[] =
  "\0"
  "TLS" "\0"
  "WITH" "\0"
  "128" "\0"
  "256" "\0"
  "3DES" "\0"
  "8" "\0"
  "AES" "\0"
  "AES128" "\0"
  "AES256" "\0"
  "CBC" "\0"
  "CBC3" "\0"
  "CCM" "\0"
  "CCM8" "\0"
  "CHACHA20" "\0"
  "DES" "\0"
  "DHE" "\0"
  "ECDH" "\0"
  "ECDHE" "\0"
  "ECDSA" "\0"
  "EDE" "\0" /* spellchecker:disable-line */
  "GCM" "\0"
  "MD5" "\0"
  "NULL" "\0"
  "POLY1305" "\0"
  "PSK" "\0"
  "RSA" "\0"
  "SHA" "\0"
  "SHA256" "\0"
  "SHA384" "\0"
#ifdef USE_MBEDTLS
  "ARIA" "\0"
  "ARIA128" "\0"
  "ARIA256" "\0"
  "CAMELLIA" "\0"
  "CAMELLIA128" "\0"
  "CAMELLIA256" "\0"
#endif
;
```

该文件保存 IANA 名称与 OpenSSL 名称之间的静态字符串映射，供使用 mbedtls 或 rustls 等后端的场景转换套件名称。注释提醒部件表最多 64 项且索引需保持同步；这是编译期数据而非运行时协商逻辑，但名称映射错误会影响套件报告与限制判断。
