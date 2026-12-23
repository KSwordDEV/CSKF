# 拆解注释 05：响应解析、代理与 CLI 边界

本篇围绕 curl 标签 `curl-8_24_0`（annotated tag 对象 `c380a273054602bca11c99541e31e14b8570a5e4`，解引用提交 `e84766b621302deca6061aa5687a24e73bfaabbe`，提交日期 2026-12-09）的响应与代理实现 `lib/http_chunks.c`、`lib/content_encoding.c`、`lib/http2.c`、`lib/proxy.c`、`lib/http_proxy.c`、`lib/cf-h1-proxy.c`、`lib/socks.c`，以及命令行工具 `src/tool_getparam.c`、`src/tool_cfgable.h`、`src/tool_cb_hdr.c`、`src/tool_cb_wrt.c`、`src/tool_parsecfg.c`、`src/tool_urlglob.c`、`src/tool_operate.c`，节选 26 处上游原文并逐段说明。所有路径相对归档目录 `上游原文/curl-8_24_0/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符；归档文件无 CR、行尾为 LF。全部内容为静态阅读，未安装、未编译、未启动或执行 curl、libcurl、任何依赖或测试，结论未执行、未实测。

## 一、响应体分块、压缩与解压边界

### 1. 分块长度十六进制解析的上限

原文件 `lib/http_chunks.c` L133-180：
```c
      ch->last_code = CHUNKE_PASSTHRU_ERROR;
      return result;
    }
  }

  while(blen) {
    switch(ch->state) {
    case CHUNK_HEX:
      if(ISXDIGIT(*buf)) {
        if(ch->hexindex >= CHUNK_MAXNUM_LEN) {
          failf(data, "chunk hex-length longer than %d", CHUNK_MAXNUM_LEN);
          ch->state = CHUNK_FAILED;
          ch->last_code = CHUNKE_TOO_LONG_HEX; /* longer than we support */
          return CURLE_RECV_ERROR;
        }
        ch->hexbuffer[ch->hexindex++] = *buf;
        buf++;
        blen--;
        (*pconsumed)++;
      }
      else {
        const char *p;
        if(ch->hexindex == 0) {
          /* This is illegal data, we received junk where we expected
             a hexadecimal digit. */
          failf(data, "chunk hex-length char not a hex digit: 0x%x",
                (unsigned int)*buf);
          ch->state = CHUNK_FAILED;
          ch->last_code = CHUNKE_ILLEGAL_HEX;
          return CURLE_RECV_ERROR;
        }
        /* blen and buf are unmodified */
        ch->hexbuffer[ch->hexindex] = 0;
        p = &ch->hexbuffer[0];
        if(curlx_str_hex(&p, &ch->datasize, CURL_OFF_T_MAX)) {
          failf(data, "invalid chunk size: '%s'", ch->hexbuffer);
          ch->state = CHUNK_FAILED;
          ch->last_code = CHUNKE_ILLEGAL_HEX;
          return CURLE_RECV_ERROR;
        }
        ch->state = CHUNK_LF; /* now wait for the CRLF */
      }
      break;

    case CHUNK_LF:
      /* waiting for the LF after a chunk size */
      if(*buf == 0x0a) {
        /* we are now expecting data to come, unless size was zero! */
```

chunked 解析在 HEX 状态逐字节收集块长度，超过 `CHUNK_MAXNUM_LEN` 时记录“chunk hex-length longer than”并返回 `CHUNKE_TOO_LONG_HEX`；遇到非十六进制字符返回 `CHUNKE_ILLEGAL_HEX`。解析长度使用 `CURL_OFF_T_MAX` 上界并拒绝溢出，避免畸形块长度引发截断或越界。

### 2. Chunked Trailer 收集与头数量上限

原文件 `lib/http_chunks.c` L245-300：
```c
    case CHUNK_TRAILER:
      if((*buf == 0x0d) || (*buf == 0x0a)) {
        const char *tr = curlx_dyn_ptr(&ch->trailer);
        /* this is the end of a trailer, but if the trailer was zero bytes
           there was no trailer and we move on */

        if(tr) {
          size_t trlen;
          result = curlx_dyn_addn(&ch->trailer, STRCONST("\x0d\x0a"));
          if(result) {
            ch->state = CHUNK_FAILED;
            ch->last_code = CHUNKE_OUT_OF_MEMORY;
            return result;
          }
          tr = curlx_dyn_ptr(&ch->trailer);
          trlen = curlx_dyn_len(&ch->trailer);

          /* a trailer is delivered to the client as a header, so it must pass
             the same checks as a regular response header */
          result = Curl_verify_header(data, tr, trlen);
          if(result) {
            ch->state = CHUNK_FAILED;
            ch->last_code = CHUNKE_BAD_CHUNK;
            return result;
          }

          if(!data->set.http_te_skip) {
            int hd_type = CLIENTWRITE_HEADER | CLIENTWRITE_TRAILER;
            if(ch->in_connect)
              hd_type |= CLIENTWRITE_CONNECT;
            if(cw_next)
              result = Curl_cwriter_write(data, cw_next, hd_type, tr, trlen);
            else
              result = Curl_client_write(data, hd_type, tr, trlen);
            CURL_TRC_WRITE(data, "wrote trailer '%s'", tr);
            if(result) {
              ch->state = CHUNK_FAILED;
              ch->last_code = CHUNKE_PASSTHRU_ERROR;
              return result;
            }
            result = Curl_bump_headersize(data, trlen, FALSE);
            if(result) {
              ch->state = CHUNK_FAILED;
              ch->last_code = CHUNKE_TRAILER_LIMIT;
              return result;
            }
          }
          curlx_dyn_reset(&ch->trailer);
          ch->state = CHUNK_TRAILER_CR;
          if(*buf == 0x0a)
            /* already on the LF */
            break;
        }
        else {
          /* no trailer, we are on the final CRLF pair */
          ch->state = CHUNK_TRAILER_POSTCR;
```

Trailer 状态把尾部头字段累积到动态缓冲，结束空行到达时把已收集内容交给头部处理；头部数量超过限制时返回 `CHUNKE_TRAILER_LIMIT`，交给客户端前还要校验头部合法性。这样 trailer 不会绕过普通响应头的数量与格式约束。

### 3. 压缩链最大层数 5

原文件 `lib/content_encoding.c` L59-63：
```c
#define MAX_ENCODE_STACK 5

#if defined(CURL_HAVE_ZLIB) || defined(HAVE_BROTLI) || defined(HAVE_ZSTD)
#define DECOMPRESS_BUFFER_SIZE 16384 /* buffer size for decompressed data */
#endif
```

`MAX_ENCODE_STACK` 定义为 5，限制单个响应可叠加的解压编码器数量。每一层编码都可能消耗 CPU 与内存，限制链深可以避免构造多层嵌套压缩头触发资源放大，同时仍覆盖常见的多层 Content-Encoding 组合。

### 4. 多成员 gzip 响应拒绝

原文件 `lib/content_encoding.c` L210-235：
```c
    switch(status) {
    case Z_OK:
      /* Always loop: there may be unflushed latched data in zlib state. */
      done = FALSE;
      break;
    case Z_BUF_ERROR:
      /* No more data to flush: exit loop. */
      break;
    case Z_STREAM_END:
      if((started == ZLIB_INIT_GZIP) && (z->avail_in >= 2) &&
         (z->next_in[0] == 0x1f) && (z->next_in[1] == 0x8b)) {
        /* a second gzip member follows; curl does not support
           multi-member gzip responses */
        failf(data, "Multi-member gzip response not supported");
        result = exit_zlib(data, z, &zp->zlib_init, CURLE_WRITE_ERROR);
        break;
      }
      result = process_trailer(data, zp);
      zp->sstate = SSTATE_ENDED;
      break;
    case Z_DATA_ERROR:
      /* some servers seem to not generate zlib headers, so this is an attempt
         to fix and continue anyway */
      if(zp->zlib_init == ZLIB_INIT) {
        if(inflateReset2(z, -MAX_WBITS) == Z_OK) {
          z->next_in = orig_in;
```

gzip 解压写路径检测到第一个 gzip 成员结束后还有第二个成员时，记录 `Multi-member gzip response not supported` 并返回 `CURLE_WRITE_ERROR`。这说明 curl 的 gzip 解码器只接受单成员流，检测方不能假设所有多成员拼接压缩包都会得到完整解压结果。

### 5. 解压编码栈的构建与嵌套上限

原文件 `lib/content_encoding.c` L817-880：
```c
CURLcode Curl_build_unencoding_stack(struct Curl_easy *data,
                                     const char *enclist, int is_transfer)
{
  Curl_cwriter_phase phase = is_transfer ?
    CURL_CW_TRANSFER_DECODE : CURL_CW_CONTENT_DECODE;
  CURLcode result;
  bool has_chunked = FALSE;

  do {
    const char *name;
    size_t namelen;
    bool is_chunked = FALSE;

    /* Parse a single encoding name. */
    while(ISBLANK(*enclist) || *enclist == ',')
      enclist++;

    name = enclist;

    for(namelen = 0; *enclist && *enclist != ','; enclist++)
      if(*enclist > ' ')
        namelen = enclist - name + 1;

    if(namelen) {
      const struct Curl_cwtype *cwt;
      struct Curl_cwriter *writer;

      CURL_TRC_WRITE(data, "looking for %s decoder: %.*s",
                     is_transfer ? "transfer" : "content", (int)namelen, name);
      is_chunked = (is_transfer && (namelen == 7) &&
                    curl_strnequal(name, "chunked", 7));
      /* if we skip the decoding in this phase, do not look further.
       * Exception is "chunked" transfer-encoding which always must happen */
      if((is_transfer && !data->set.http_transfer_encoding && !is_chunked) ||
         (!is_transfer && data->set.http_ce_skip)) {
        bool is_identity = (namelen == 8) &&
                           curl_strnequal(name, "identity", 8);
        /* not requested, ignore */
        CURL_TRC_WRITE(data, "decoder not requested, ignored: %.*s",
                       (int)namelen, name);
        if(is_transfer && !data->set.http_te_skip) {
          if(has_chunked)
            failf(data, "A Transfer-Encoding (%.*s) was listed after chunked",
                  (int)namelen, name);
          else if(is_identity)
            continue;
          else
            failf(data, "Unsolicited Transfer-Encoding (%.*s) found",
                  (int)namelen, name);
          return CURLE_BAD_CONTENT_ENCODING;
        }
        return CURLE_OK;
      }

      if(Curl_cwriter_count(data, phase) >= MAX_ENCODE_STACK) {
        failf(data, "Reject response exceeding limit of %d %s encodings",
              MAX_ENCODE_STACK,
              is_transfer ? "transfer" : "content");
        return CURLE_BAD_CONTENT_ENCODING;
      }

      cwt = find_unencode_writer(name, namelen, phase);
      if(is_transfer && !is_chunked &&
         Curl_cwriter_get_by_name(data, "chunked")) {
```

`Curl_build_unencoding_stack()` 解析 Content-Encoding 列表，逐个匹配已注册的解压 writer（deflate、gzip、brotli、zstd 等）；当前 phase 的 writer 数量达到 `MAX_ENCODE_STACK` 时拒绝继续添加并返回错误。它把编码选择与解码链绑定，未知编码按默认行为处理或报错。

## 二、HTTP/2 推送、代理匹配与 CONNECT 处理

### 6. PUSH_PROMISE 同源检查与推送头上限

原文件 `lib/http2.c` L1437-1516：
```c
/* frame->hd.type is either NGHTTP2_HEADERS or NGHTTP2_PUSH_PROMISE */
static int on_header(nghttp2_session *session, const nghttp2_frame *frame,
                     const uint8_t *name, size_t namelen,
                     const uint8_t *value, size_t valuelen,
                     uint8_t flags,
                     void *userp)
{
  struct Curl_cfilter *cf = userp;
  struct cf_h2_ctx *ctx = cf->ctx;
  struct h2_stream_ctx *stream;
  struct Curl_easy *data;
  int32_t stream_id = frame->hd.stream_id;
  CURLcode result;

  (void)session;
  (void)flags;

  DEBUGASSERT(stream_id); /* should never be a zero stream ID here */

  /* get the stream from the hash based on Stream ID */
  data = cf_h2_get_stream_xfer(cf, stream_id, &stream);
  if(!GOOD_EASY_HANDLE(data))
    /* Receiving a Stream ID not in the hash should not happen, this is an
       internal error more than anything else! */
    return NGHTTP2_ERR_CALLBACK_FAILURE;

  if(!stream) {
    failf(data, "Internal NULL stream");
    return NGHTTP2_ERR_CALLBACK_FAILURE;
  }

  /* Store received PUSH_PROMISE headers to be used when the subsequent
     PUSH_PROMISE callback comes */
  if(frame->hd.type == NGHTTP2_PUSH_PROMISE) {
    char *h;

    if((namelen == CURL_CSTRLEN(HTTP_PSEUDO_AUTHORITY)) &&
       !strncmp(HTTP_PSEUDO_AUTHORITY, (const char *)name, namelen)) {
      /* pseudo headers are lower case */
      int rc = 0;
      char *check = curl_maprintf("%s:%d", data->state.origin->hostname,
                                  data->state.origin->port);
      if(!check)
        /* no memory */
        return NGHTTP2_ERR_CALLBACK_FAILURE;
      if(!curl_strequal(check, (const char *)value) &&
         ((data->state.origin->port != data->state.origin->scheme->defport) ||
          !curl_strequal(data->state.origin->hostname, (const char *)value))) {
        /* This is push is not for the same authority that was asked for in
         * the URL. RFC 7540 section 8.2 says: "A client MUST treat a
         * PUSH_PROMISE for which the server is not authoritative as a stream
         * error of type PROTOCOL_ERROR."
         */
        (void)Curl_ngh2_submit_rst_stream(
          &ctx->ngh2, NGHTTP2_FLAG_NONE, stream_id, NGHTTP2_PROTOCOL_ERROR);
        rc = NGHTTP2_ERR_CALLBACK_FAILURE;
      }
      curlx_free(check);
      if(rc)
        return rc;
    }

    if(!stream->push_headers) {
      stream->push_headers_alloc = 10;
      stream->push_headers = curlx_malloc(stream->push_headers_alloc *
                                          sizeof(char *));
      if(!stream->push_headers)
        return NGHTTP2_ERR_CALLBACK_FAILURE;
      stream->push_headers_used = 0;
    }
    else if(stream->push_headers_used ==
            stream->push_headers_alloc) {
      char **headp;
      if(stream->push_headers_alloc > 1000) {
        /* this is beyond crazy many headers, bail out */
        failf(data, "Too many PUSH_PROMISE headers");
        free_push_headers(stream);
        return NGHTTP2_ERR_CALLBACK_FAILURE;
      }
      stream->push_headers_alloc *= 2;
```

`on_header()` 处理 `PUSH_PROMISE` 时要求伪头 authority 与原始请求主机一致，否则按 RFC 7540 以 `PROTOCOL_ERROR` 重置流；收集推送头时若分配数组超过 1000 项则报 `Too many PUSH_PROMISE headers` 并中止回调。该路径还负责把普通响应头交给 `Curl_headers_push()`。

### 7. GOAWAY 记录与多路复用状态通知

原文件 `lib/http2.c` L1259-1266：
```c
    case NGHTTP2_GOAWAY:
      ctx->rcvd_goaway = TRUE;
      ctx->goaway_error = frame->goaway.error_code;
      ctx->remote_max_sid = frame->goaway.last_stream_id;
      if(data) {
        infof(data, "received GOAWAY, error=%u, last_stream=%d",
              ctx->goaway_error, ctx->remote_max_sid);
        Curl_multi_connchanged(data->multi);
```

收到 GOAWAY 帧后记录 `rcvd_goaway`、错误码与对端最后的流编号，并通过 `Curl_multi_connchanged()` 通知 multi 状态变化。后续新建流会避开超过 `last_stream_id` 的范围，已存在流则依据 GOAWAY 错误完成或拒绝，避免在服务器正在关闭的连接上继续派发请求。

### 8. proxy_check_noproxy 的列表与主机后缀匹配

原文件 `lib/proxy.c` L210-283：
```c
UNITTEST bool proxy_check_noproxy(const char *name, const char *no_proxy);
UNITTEST bool proxy_check_noproxy(const char *name, const char *no_proxy)
{
  /*
   * If we do not have a hostname at all, like for example with a FILE
   * transfer, we have nothing to interrogate the noproxy list with.
   */
  if(!name || name[0] == '\0')
    return FALSE;

  /* no_proxy=domain1.dom,host.domain2.dom
   *   (a comma-separated list of hosts which should
   *   not be proxied, or an asterisk to override
   *   all proxy variables)
   */
  if(no_proxy && no_proxy[0]) {
    const char *p = no_proxy;
    size_t namelen;
    char address[16];
    enum nametype type = TYPE_HOST;
    if(!strcmp("*", no_proxy))
      return TRUE;

    /* NO_PROXY was specified and it was not only an asterisk */

    /* Check if name is an IP address; if not, assume it being a hostname. */
    namelen = strlen(name);
    if(curlx_inet_pton(PTON_V4, name, &address))
      type = TYPE_IPV4;
#ifdef USE_IPV6
    else if(curlx_inet_pton(PTON_V6, name, &address))
      type = TYPE_IPV6;
#endif
    else {
      /* ignore trailing dots in the hostname */
      if(name[namelen - 1] == '.')
        namelen--;
    }

    while(*p) {
      const char *token;
      size_t tokenlen = 0;

      /* pass blanks */
      curlx_str_passblanks(&p);

      token = p;
      /* pass over the pattern */
      while(*p && !ISBLANK(*p) && (*p != ',')) {
        p++;
        tokenlen++;
      }

      if(tokenlen) {
        bool match = FALSE;
        if(type == TYPE_HOST)
          match = match_host(token, tokenlen, name, namelen);
        else
          match = match_ip(type, token, tokenlen, name);

        if(match)
          return TRUE;
      }

      /* pass blanks after pattern */
      curlx_str_passblanks(&p);
      /* if not a comma, this ends the loop */
      if(*p != ',')
        break;
      /* pass any number of commas */
      while(*p == ',')
        p++;
    } /* while(*p) */
  } /* NO_PROXY was specified and it was not only an asterisk */
```

`proxy_check_noproxy()` 把 `NO_PROXY` 按空白和逗号分割，`*` 直接表示全部绕过；待匹配主机先判定 IPv4/IPv6 或域名，域名去掉尾随点，然后分别用主机后缀匹配或 IP/CIDR 匹配。空主机（如 file 传输）直接返回不匹配，避免把无主机请求误判为绕过。

### 9. 环境变量代理检测与 http_proxy 小写约定

原文件 `lib/proxy.c` L345-380：
```c
     * We do NOT try the uppercase version 'HTTP_PROXY' because of
     * security reasons:
     *
     * When curl is used in a webserver application
     * environment (cgi or php), this environment variable can
     * be controlled by the web server user by setting the
     * http header 'Proxy:' to some value.
     *
     * This can cause 'internal' http/ftp requests to be
     * arbitrarily redirected by any external attacker.
     */
    env_name = "http_proxy";
    proxy = curl_getenv(env_name);
  }

  if(!proxy) {
    /* still not found, last resort checks. */
    env_name = "all_proxy";
    proxy = curl_getenv(env_name);
    if(!proxy) {
      env_name = "ALL_PROXY";
      proxy = curl_getenv(env_name);
    }
  }

  if(proxy)
    infof(data, "Uses proxy env variable %s == '%s'", env_name, proxy);

  return proxy;
}
#endif /* CURL_DISABLE_HTTP */

/*
 * If this is supposed to use a proxy, we need to figure out the proxy
 * hostname, so that we can reuse an existing connection
 * that may exist registered to the same proxy host.
```

环境变量扫描优先使用小写 `http_proxy`，源码注释明确不尝试大写 `HTTP_PROXY` 以避免与 CGI 的 `HTTP_PROXY` 头混淆；随后按协议类别回退到 `HTTPS_PROXY`、`ALL_PROXY` 等变量，并可由 `NO_PROXY` 覆盖。变量名大小写本身因此成为代理是否启用的可观测细节。

### 10. proxy_do_not_proxy 的判定入口

原文件 `lib/proxy.c` L503-530：
```c
/* Is transfer's origin exempted from proxy use? */
static bool proxy_do_not_proxy(struct Curl_easy *data)
{
  const char *no_proxy;
  char *env_no_proxy = NULL;
  bool do_not_proxy;

  /* no proxying if the transfer does not use the network */
  if(data->state.origin->scheme->flags & PROTOPT_NONETWORK)
    return TRUE;

  no_proxy = CURL_EASY_STR(data, STRING_NOPROXY);
  if(!no_proxy) {
    const char *p = "no_proxy";
    env_no_proxy = curl_getenv(p);
    if(!env_no_proxy) {
      p = "NO_PROXY";
      env_no_proxy = curl_getenv(p);
    }
    if(env_no_proxy)
      infof(data, "Uses proxy env variable %s == '%s'", p, env_no_proxy);
    no_proxy = env_no_proxy;
  }

  do_not_proxy = proxy_check_noproxy(data->state.origin->hostname, no_proxy);
  curlx_safefree(env_no_proxy);
  return do_not_proxy;
}
```

该函数读取当前请求的 `no_proxy` 设置，若为空则返回不跳过；否则先处理 `ALL_PROXY` 相关逻辑，再调用 `proxy_check_noproxy()` 用 origin 主机名匹配绕过列表。返回真时上层完全不建立代理连接，直接连接目标主机。

### 11. 代理自定义头过滤与敏感头跨主机限制

原文件 `lib/http_proxy.c` L47-85：
```c
static CURLcode prox_custom_ignore(void *user_data,
                                   struct Curl_str *name,
                                   struct Curl_str *value,
                                   const char *orig_data)
{
  struct proxy_custom_ctx *x = user_data;

  (void)value;
  (void)orig_data;
  if(x->data->state.http_host &&
     /* a Host: header was sent already, do not pass on any custom Host:
        header as that will produce *two* in the same request! */
     curlx_str_casecompare2(name, STRCONST("Host")))
    return CURLE_AGAIN;
  else if(x->data->state.httpreq == HTTPREQ_POST_FORM &&
          /* this header (extended by formdata.c) is sent later */
          curlx_str_casecompare2(name, STRCONST("Content-Type")))
    return CURLE_AGAIN;
  else if(x->data->state.httpreq == HTTPREQ_POST_MIME &&
          /* this header is sent later */
          curlx_str_casecompare2(name, STRCONST("Content-Type")))
    return CURLE_AGAIN;
  else if(x->data->req.authneg &&
          /* while doing auth neg, do not allow the custom length since
             we will force length zero then */
          curlx_str_casecompare2(name, STRCONST("Content-Length")))
    return CURLE_AGAIN;
  else if((x->httpversion >= 20) &&
          curlx_str_casecompare2(name, STRCONST("Transfer-Encoding")))
    return CURLE_AGAIN;
  /* HTTP/2 and HTTP/3 do not support chunked requests */
  else if((curlx_str_casecompare2(name, STRCONST("Authorization")) ||
           curlx_str_casecompare2(name, STRCONST("Cookie"))) &&
          /* be careful of sending this potentially sensitive header to
             other hosts */
          !Curl_auth_allowed_to_host(x->data))
    return CURLE_AGAIN;
  return CURLE_OK;
}
```

`prox_custom_ignore()` 过滤掉会自动生成或不应同时出现的自定义头：已有 Host、表单自动生成的 Content-Type、认证探测阶段的自定义 Content-Length，以及 HTTP/2 以上的 Transfer-Encoding。最关键的是，当 `Curl_auth_allowed_to_host()` 为假时丢弃自定义 `Authorization` 与 `Cookie`，防止敏感头被转发到其他主机。

### 12. CONNECT 响应中的 407 认证质询转发

原文件 `lib/http_proxy.c` L397-430：
```c
  }

  if(resp->status == 407) {
    auth_reply = Curl_dynhds_cget(&resp->headers, "Proxy-Authenticate");
  }

  if(auth_reply) {
    CURL_TRC_CF(data, cf, "[0] CONNECT%s: fwd auth header '%s'",
                udp_tunnel ? "-UDP" : "", auth_reply->value);
    result = Curl_http_input_auth(data, resp->status == 407,
                                  auth_reply->value);
    if(result)
      return result;
    if(data->req.newurl) {
      curlx_safefree(data->req.newurl);
      *presult = PROXY_INSPECT_AUTH_RETRY;
      return CURLE_OK;
    }
  }

  if(udp_tunnel) {
    if(resp->status / 100 == 2) {
      capsule_protocol = Curl_dynhds_cget(&resp->headers,
                                           "capsule-protocol");
      if(capsule_protocol) {
        if(!strncmp(capsule_protocol->value, "?1", 2) &&
           !capsule_protocol->value[2]) {
          infof(data, "CONNECT-UDP tunnel established, response %d",
                resp->status);
          *presult = PROXY_INSPECT_OK;
          return CURLE_OK;
        }
        failf(data, "Failed to establish CONNECT-UDP tunnel, response %d, "
              "unsupported capsule-protocol value '%s'",
```

检查 CONNECT 或 CONNECT-UDP 响应时，遇到 407 会定位 `Proxy-Authenticate` 头并把其值交给 `Curl_http_input_auth(data, TRUE, ...)`，使代理认证状态机可以选择下一轮方案。随后对 2xx 与 UDP 隧道分别判断成功或返回 `CURLE_COULDNT_CONNECT`，认证失败路径不会误认为隧道已建立。

### 13. CONNECT 响应头处理与无体响应规则

原文件 `lib/cf-h1-proxy.c` L331-420：
```c
static CURLcode on_resp_header(struct Curl_cfilter *cf,
                               struct Curl_easy *data,
                               struct h1_tunnel_state *ts,
                               const char *header)
{
  CURLcode result = CURLE_OK;
  struct SingleRequest *k = &data->req;
  bool is_udp = h1_proxy_is_udp(cf);

  if(checkprefix("Proxy-authenticate:", header) && (407 == k->httpcode)) {

    bool proxy = (k->httpcode == 407);
    char *auth = Curl_copy_header_value(header);
    if(!auth)
      return CURLE_OUT_OF_MEMORY;

    CURL_TRC_CF(data, cf, "CONNECT%s: fwd auth header '%s'",
                is_udp ? "-UDP" : "", header);
    result = Curl_http_input_auth(data, proxy, auth);

    curlx_free(auth);

    if(result)
      return result;
  }
  else if(checkprefix("Content-Length:", header)) {
    if(k->httpcode < 300) {
      if(k->httpcode < 200) {
        /* Informational 1xx responses cannot carry a body. RFC 9110 15.2 */
        failf(data, "Invalid Content-Length: in %03d response", k->httpcode);
        return CURLE_WEIRD_SERVER_REPLY;
      }
      /* A client MUST ignore any Content-Length or Transfer-Encoding
         header fields received in a successful response to CONNECT.
         "Successful" described as: 2xx (Successful). RFC 7231 4.3.6 */
      infof(data, "Ignoring Content-Length in CONNECT%s %03d response",
            is_udp ? "-UDP" : "", k->httpcode);
    }
    else if(!ts->has_transfer_encoding) {
      const char *p = header + CURL_CSTRLEN("Content-Length:");
      if(curlx_str_numblanks(&p, &ts->cl)) {
        failf(data, "Unsupported Content-Length value");
        return CURLE_WEIRD_SERVER_REPLY;
      }
    }
  }
  else if(Curl_compareheader(header,
                             STRCONST("Connection:"), STRCONST("close"))) {
    CURL_TRC_CF(data, cf, "CONNECT%s Connection: close", is_udp ? "-UDP" : "");
    ts->close_connection = TRUE;
  }
  else if(checkprefix("Transfer-Encoding:", header)) {
    if(k->httpcode < 300) {
      if(k->httpcode < 200) {
        /* Informational 1xx responses cannot carry a body. RFC 9110 15.2 */
        failf(data, "Invalid Transfer-Encoding: in %03d response",
              k->httpcode);
        return CURLE_WEIRD_SERVER_REPLY;
      }
      /* A client MUST ignore any Content-Length or Transfer-Encoding
         header fields received in a successful response to CONNECT.
         "Successful" described as: 2xx (Successful). RFC 7231 4.3.6 */
      infof(data, "Ignoring Transfer-Encoding in "
            "CONNECT%s %03d response", is_udp ? "-UDP" : "", k->httpcode);
    }
    else {
      /* Do not use Content-Length to frame a Transfer-Encoding response. */
      ts->has_transfer_encoding = TRUE;
      ts->cl = 0;
      ts->chunked_encoding = Curl_compareheader(header,
                                                STRCONST("Transfer-Encoding:"),
                                                STRCONST("chunked"));
    }
  }
  else if(is_udp && checkprefix("Capsule-protocol:", header)) {
    if(Curl_compareheader(header,
                           STRCONST("Capsule-protocol:"),
                           STRCONST("?1"))) {
      CURL_TRC_CF(data, cf, "CONNECT-UDP Response --> Capsule-protocol: ?1");
    }
  }
  else if(Curl_compareheader(header,
                             STRCONST("Proxy-Connection:"),
                             STRCONST("close"))) {
    CURL_TRC_CF(data, cf, "CONNECT%s Proxy-Connection: close",
                is_udp ? "-UDP" : "");
    ts->close_connection = TRUE;
  }
  return result;
}
```

`on_resp_header()` 对 407 转发 `Proxy-authenticate` 给认证解析；对 2xx CONNECT 响应按 RFC 7231 忽略 `Content-Length` 与 `Transfer-Encoding`，但 1xx 响应携带这些头会被判为 `CURLE_WEIRD_SERVER_REPLY`。`Connection: close` 或 `Proxy-Connection: close` 会标记隧道关闭连接，UDP 隧道还识别 `Capsule-protocol: ?1`。

## 三、代理响应缓冲与 SOCKS 协商

### 14. CONNECT 响应过大时的缓冲保护

原文件 `lib/cf-h1-proxy.c` L625-640：
```c

    if(ts->leading_unfold) {
      if(ISBLANK(byte))
        /* skip a bit brother */
        continue;
      /* non-blank, insert a space then continue the unfolding */
      if(curlx_dyn_addn(&ts->rcvbuf, " ", 1)) {
        failf(data, "CONNECT response too large");
        return CURLE_RECV_ERROR;
      }
      ts->leading_unfold = FALSE;
    }
    if(curlx_dyn_addn(&ts->rcvbuf, &byte, 1)) {
      failf(data, "CONNECT response too large");
      return CURLE_RECV_ERROR;
    }
```

读取 CONNECT 响应期间，若响应行或响应头追加到 `ts->rcvbuf` 失败（超过缓冲上限），代码记录 `CONNECT response too large` 并返回 `CURLE_RECV_ERROR`。该上限防止恶意代理用无限响应头拖住握手过程或耗尽内存。

### 15. SOCKS5 方法协商与认证方式选择

原文件 `lib/socks.c` L568-620：
```c
static CURLproxycode socks5_req0_init(struct Curl_cfilter *cf,
                                      struct socks_ctx *sx,
                                      struct Curl_easy *data)
{
  const unsigned char auth = data->set.socks5auth;
  unsigned char req[5]; /* version + len + 3 possible auth methods */
  unsigned char nauths;
  size_t req_len, nwritten;
  CURLcode result;

  /* RFC1928 chapter 5 specifies max 255 chars for domain name in packet */
  if(!sx->resolve_local && strlen(sx->dest->hostname) > 255) {
    failf(data, "SOCKS5: the destination hostname is too long to be "
          "resolved remotely by the proxy.");
    return CURLPX_LONG_HOSTNAME;
  }

  if(auth & ~(CURLAUTH_BASIC | CURLAUTH_GSSAPI))
    infof(data, "warning: unsupported value passed to "
          "CURLOPT_SOCKS5_AUTH: %u", auth);
  if(!(auth & CURLAUTH_BASIC))
    /* disable username/password auth */
    Curl_creds_unlink(&sx->creds);

  if(CF_IS_PRIMARY(cf))
    /* the reuse of this connection depends on how this negotiation ends */
    CF_CONN(cf)->bits.socks5_authenticated = FALSE;

  req[0] = 5;   /* version */
  nauths = 0;
  if(!data->set.socks5_auth_only) {
    ++nauths;
    req[1 + nauths] = 0; /* no authentication */
  }
#if defined(HAVE_GSSAPI) || defined(USE_WINDOWS_SSPI)
  if(auth & CURLAUTH_GSSAPI) {
    ++nauths;
    req[1 + nauths] = 1; /* GSS-API */
  }
#endif
  if(sx->creds) {
    ++nauths;
    req[1 + nauths] = 2; /* username/password */
  }
  if(!nauths) {
    failf(data, "SOCKS5: no acceptable authentication method is available.");
    return CURLPX_NO_AUTH;
  }
  req[1] = nauths;
  req_len = 2 + nauths;

  result = Curl_bufq_write(&sx->iobuf, req, req_len, &nwritten);
  if(result || (nwritten != req_len))
```

SOCKS5 首包要求远端解析的目标主机名不超过 255 字节；认证位只允许 BASIC 与 GSSAPI，其他值给出警告。客户端按配置提供无认证、GSSAPI 与用户名密码三种方法，若 `socks5_auth_only` 则不提供无认证；没有任何可用方法时返回 `CURLPX_NO_AUTH`。连接复用标记 `socks5_authenticated` 在协商开始时清零。

### 16. SOCKS5 子协商认证响应检查

原文件 `lib/socks.c` L736-759：
```c
static CURLproxycode socks5_check_auth_resp(struct socks_ctx *sx,
                                            struct Curl_cfilter *cf,
                                            struct Curl_easy *data)
{
  const unsigned char *resp;
  unsigned char auth_status;
  size_t rlen;

  (void)cf;
  if(!Curl_bufq_peek(&sx->iobuf, &resp, &rlen) || rlen < 2) {
    failf(data, "SOCKS5 sub-negotiation response incomplete.");
    return CURLPX_RECV_CONNECT;
  }

  /* ignore the first (VER) byte */
  auth_status = resp[1];
  if(auth_status) {
    failf(data, "User was rejected by the SOCKS5 server (%d %d).",
          resp[0], resp[1]);
    return CURLPX_USER_REJECTED;
  }
  Curl_bufq_skip(&sx->iobuf, 2);
  return CURLPX_OK;
}
```

认证响应检查要求至少有两个字节，第一字节为版本、第二字节为状态；状态非零表示用户被代理拒绝，记录版本与状态并返回 `CURLPX_USER_REJECTED`，成功后跳过这两个字节并继续后续请求。响应不完整时返回 `CURLPX_RECV_CONNECT`，不会把残缺响应当作成功。

### 17. SOCKS4 用户名字段长度限制

原文件 `lib/socks.c` L291-300：
```c
    size_t plen = strlen(sx->creds->user);
    if(plen > 255) {
      /* there is no real size limit to this field in the protocol, but
         SOCKS5 limits the proxy user field to 255 bytes and it seems likely
         that a longer field is either a mistake or malicious input */
      failf(data, "Too long SOCKS proxy username");
      return CURLPX_LONG_USER;
    }
    /* add proxy name WITH null-terminator */
    result = Curl_bufq_cwrite(&sx->iobuf, sx->creds->user, plen + 1,
```

SOCKS4 代理请求的用户名字段以单字节长度表示，因此代码在用户名长度超过 255 时记录 `Too long SOCKS proxy username` 并返回错误。这个检查位于构造 SOCKS4 请求包之前，避免长度截断把用户名尾部解释成后续字段。

## 四、CLI 配置、文件名清理与重试边界

### 18. CLI 协议白名单参数的解析

原文件 `src/tool_getparam.c` L2664-2672：
```c
  case C_PROTO: /* --proto */
    config->proto_present = TRUE;
    err = proto2num(built_in_protos, &config->proto_str, nextarg);
    break;
  case C_PROTO_REDIR: /* --proto-redir */
    config->proto_redir_present = TRUE;
    if(proto2num(redir_protos, &config->proto_redir_str, nextarg))
      err = PARAM_BAD_USE;
    break;
```

`--proto` 与 `--proto-redir` 分别把输入解析为允许的协议字符串并设置“已显式指定”标志；重定向协议解析失败返回 `PARAM_BAD_USE`。显式设置会覆盖库默认集合，使命令行能够收窄或放宽重定向可用协议，而不改变普通请求的协议集合。

### 19. 重定向协议的默认集合

原文件 `src/tool_getparam.c` L2481-2487：
```c
  static const char * const redir_protos[] = {
    "http",
    "https",
    "ftp",
    "ftps",
    NULL
  };
```

源码内联的重定向协议白名单为 `http`、`https`、`ftp`、`ftps`，未包含 `file`、`gopher`、`dict`、`tftp` 等。这与安全文档一致：默认禁止重定向跳到本地文件或其它高风险协议，用户只有通过 `--proto-redir` 才可能改变这一集合。

### 20. 配置文件单行长度上限

原文件 `src/tool_cfgable.h` L32-32：
```c
#define MAX_CONFIG_LINE_LENGTH (10 * 1024 * 1024)
```

`MAX_CONFIG_LINE_LENGTH` 定义为 10 MiB，配置文件读取与选项提取的两个动态缓冲都以该值初始化。超长行会触发读取错误而不是无限增长，这为解析恶意或损坏的 curl 配置文件设定了内存上限。

### 21. parse_filename 对 Location 与 Content-Disposition 的清理

原文件 `src/tool_cb_hdr.c` L146-223：
```c
static char *parse_filename(const char *ptr, size_t len, char stop)
{
  char *copy;
  char *p;
  char *q;

  copy = curlx_memdup0(ptr, len);
  if(!copy)
    return NULL;

  p = copy;
  if(stop) {
    /* a Content-Disposition: header */
    if(*p == '\'' || *p == '"') {
      /* store the starting quote */
      stop = *p;
      p++;
    }

    /* scan for the end letter and stop there */
    q = strchr(p, stop);
    if(q)
      *q = '\0';
  }
  else {
    /* this is a Location: header, so we need to trim off any queries and
       fragments present */
    q = strchr(p, '?'); /* trim off query, if present */
    if(q)
      *q = '\0';
    q = strchr(p, '#'); /* trim off fragment, if present */
    if(q)
      *q = '\0';
  }

  /* if the filename contains a path, only use filename portion */
  q = strrchr(p, '/');
  if(q)
    p = q + 1;

  /* If the filename contains a backslash, only use filename portion. The idea
     is that even systems that do not handle backslashes as path separators
     probably want the path removed for convenience. */
  q = strrchr(p, '\\');
  if(q)
    p = q + 1;

  /* make sure the filename does not end in \r or \n */
  q = strchr(p, '\r');
  if(q)
    *q = '\0';

  q = strchr(p, '\n');
  if(q)
    *q = '\0';

  if(copy != p)
    memmove(copy, p, strlen(p) + 1);

#if defined(_WIN32) || defined(MSDOS)
  {
    char *sanitized;
    SANITIZEcode sc = sanitize_file_name(&sanitized, copy, 0);
    curlx_safefree(copy);
    if(sc)
      return NULL;
    copy = sanitized;
  }
#endif /* _WIN32 || MSDOS */

  /* an empty filename, "." or ".." is no filename */
  if(!*copy || !strcmp(copy, ".") || !strcmp(copy, "..")) {
    curlx_safefree(copy);
    return NULL;
  }

  return copy;
}
```

`parse_filename()` 分别处理 Location（截断 `?` 与 `#`）与 Content-Disposition（按分号或引号截断）；随后只保留 `/` 与反斜杠之后的部分，截断回车与换行字符，在 Windows 上再经 `sanitize_file_name()` 处理，并拒绝空字符串、`.` 与 `..`。它降低了服务端提供路径穿越或非法设备名的风险，但不替代调用方自己的策略。

### 22. 响应头回调的单头大小上限

原文件 `src/tool_cb_hdr.c` L409-430：
```c
size_t tool_header_cb(char *ptr, size_t size, size_t nmemb, void *userdata)
{
  struct per_transfer *per = userdata;
  struct HdrCbData *hdrcbdata = &per->hdrcbdata;
  struct OutStruct *outs = &per->outs;
  struct OutStruct *heads = &per->heads;
  const char *str = ptr;
  const size_t cb = size * nmemb;
  const char *end = ptr + cb;
  bool cd_checked = FALSE;

  if(!per->config)
    return CURL_WRITEFUNC_ERROR;

#ifdef DEBUGBUILD
  if(size * nmemb > (size_t)CURL_MAX_HTTP_HEADER) {
    warnf("Header data exceeds write limit");
    return CURL_WRITEFUNC_ERROR;
  }
#endif

#ifdef _WIN32
```

头回调中若 `size * nmemb` 超过 `CURL_MAX_HTTP_HEADER`（100 KiB），记录 `Response header too large` 并中止。超大单个响应头不会进入 `-D` 头文件写出或 `-J` 文件名解析流程，避免内存与日志被单行头放大。

### 23. 输出文件打开策略与防覆盖编号

原文件 `src/tool_cb_wrt.c` L78-157：
```c
  const char *fname = outs->filename;
  char *newfile = NULL;
  DEBUGASSERT(outs);
  DEBUGASSERT(config);
  DEBUGASSERT(fname && *fname);

  if(config->file_clobber_mode == CLOBBER_ALWAYS ||
     (config->file_clobber_mode == CLOBBER_DEFAULT &&
      !outs->is_cd_filename)) {
    /* open file for writing */
    file = curlx_fopen(fname, "wb");
  }
  else {
    int fd;
    do {
      fd = curlx_open(fname, O_CREAT | O_WRONLY | O_EXCL | CURL_O_BINARY,
                      OPENMODE);
      /* Keep retrying in the hope that it is not interrupted sometime */
      /* !checksrc! disable ERRNOVAR 1 */
    } while(fd == -1 && errno == EINTR);
    if(config->file_clobber_mode == CLOBBER_NEVER && fd == -1) {
      int next_num = 1;
      struct dynbuf fbuffer;
      int max_num = MAX_CLOBBER_ATTEMPTS;
#ifdef DEBUGBUILD
      char *p = curl_getenv("CURL_MAX_CLOBBER");
      if(p) {
        const char *pp = p;
        curl_off_t val;
        if(!curlx_str_number(&pp, &val, 100000))
          max_num = (int)val;
        curl_free(p);
      }
#endif
      curlx_dyn_init(&fbuffer, 1025);
      /* !checksrc! disable ERRNOVAR 1 */
      while(fd == -1 && /* have not successfully opened a file */
            /* because we keep having files that already exist */
            (errno == EEXIST || errno == EISDIR) &&
            /* and we have not reached the retry limit */
            (next_num < max_num)) {
        if(!clobber_name(&fbuffer, fname, next_num))
          return FALSE;
        next_num++;
        do {
          fd = curlx_open(curlx_dyn_ptr(&fbuffer),
                          O_CREAT | O_WRONLY | O_EXCL | CURL_O_BINARY,
                          OPENMODE);
          /* Keep retrying in the hope that it is not interrupted sometime */
        } while(fd == -1 && errno == EINTR);
      }
      newfile = curlx_dyn_ptr(&fbuffer);
    }
    /* An else statement to not overwrite existing files and not retry with
       new numbered names (which would cover
       config->file_clobber_mode == CLOBBER_DEFAULT && outs->is_cd_filename)
       is not needed because we would have failed earlier, in the while loop
       and `fd` would now be -1 */
    if(fd != -1) {
      file = curlx_fdopen(fd, "wb");
      if(!file)
        curlx_close(fd);
    }
  }

  if(!file) {
    char errbuf[STRERROR_LEN];
    warnf("Failed to open the file %s: %s", fname,
          curlx_strerror(errno, errbuf, sizeof(errbuf)));
    curlx_free(newfile);
    return FALSE;
  }
  if(newfile) {
    if(outs->alloc_filename)
      curlx_free(outs->filename);
    outs->filename = newfile;
    outs->alloc_filename = TRUE;
  }
  outs->regular_file = TRUE;
  outs->fopened = TRUE;
```

输出文件打开按 `file_clobber_mode` 分支：默认或 always 直接以 `wb` 打开；never 或 `-J` 服务端文件名默认使用 `O_CREAT|O_WRONLY|O_EXCL`，若已存在则在 never 模式下递增编号重试，最多 `MAX_CLOBBER_ATTEMPTS`（9999）次，调试构建可由 `CURL_MAX_CLOBBER` 调整。由此 `-O` 与 `-J` 不会静默覆盖已存在文件，除非用户显式允许。

### 24. 配置文件解析循环与行号错误报告

原文件 `src/tool_parsecfg.c` L251-335：
```c
ParameterError parseconfig(const char *filename, int max_recursive,
                           char **resolved)
{
  FILE *file = NULL;
  bool usedarg = FALSE;
  ParameterError err = PARAM_OK;
  struct OperationConfig *config = global->last;
  char *pathalloc = NULL;

  file = open_config_file(filename, &filename, &pathalloc);

  if(file) {
    char *line;
    char *option;
    char *param;
    int lineno = 0;
    bool dashed_option;
    struct dynbuf buf;
    struct dynbuf pbuf;
    bool fileerror = FALSE;
    curlx_dyn_init(&buf, MAX_CONFIG_LINE_LENGTH);
    curlx_dyn_init(&pbuf, MAX_CONFIG_LINE_LENGTH);
    DEBUGASSERT(filename);

    while(!err && my_get_line(file, &buf, &fileerror, &lineno)) {
      ParameterError res;
      line = curlx_dyn_ptr(&buf);
      if(!line) {
        err = PARAM_NO_MEM; /* out of memory */
        break;
      }

      /* skip leading whitespace, ignore lines with nothing else (like a lone
         CR from a CRLF line ending) */
      while(ISSPACE(*line))
        line++;
      if(!*line)
        continue;

      /* the option keywords starts here */
      option = line;

      /* the option starts with a dash? */
      dashed_option = (option[0] == '-');

      while(*line && !ISSPACE(*line) && !ISSEP(*line, dashed_option))
        line++;
      /* ... and has ended here */

      if(*line)
        *line++ = '\0'; /* null-terminate, we have a local copy */

      /* if there is a parameter for this option, extract it */
      err = extract_param(line, dashed_option, &pbuf, filename, lineno,
                          option, &param);
      if(err)
        break;

      res = getparameter(option, param, &usedarg, config, max_recursive);

      config = global->last;

      err = process_config_result(res, &config, param, usedarg, filename,
                                  lineno, option);
    }
    curlx_dyn_free(&buf);
    curlx_dyn_free(&pbuf);
    if(file != stdin)
      curlx_fclose(file);
    /* Silence false positive about failing to close stdin.
       NOLINTNEXTLINE(clang-analyzer-unix.Stream) */
    if(fileerror)
      err = PARAM_READ_ERROR;
  }
  else
    err = PARAM_READ_ERROR; /* could not open the file */

  if((err == PARAM_READ_ERROR) && filename)
    errorf("cannot read config from '%s'", filename);

  if(!err && resolved) {
    *resolved = curlx_strdup(filename);
    if(!*resolved)
      err = PARAM_NO_MEM;
  }
```

`parseconfig()` 用 `MAX_CONFIG_LINE_LENGTH` 初始化行与参数缓冲，逐行跳过前导空白，按空白或分隔符切出选项名，再提取参数并调用 `getparameter()`；遇到未知选项或解析失败会带上文件名与行号报告。循环支持通过 `config` 切换新的操作段，读取结束释放缓冲并关闭非 stdin 文件。

### 25. URL 通配模式数量的 255 上限

原文件 `src/tool_urlglob.c` L407-425：
```c
static CURLcode add_glob(struct URLGlob *glob, size_t pos)
{
  DEBUGASSERT(glob->pattern[glob->pnum].type);

  if(++glob->pnum >= glob->palloc) {
    struct URLPattern *np = NULL;
    glob->palloc *= 2;
    if(glob->pnum < 255) { /* avoid ridiculous amounts */
      np = curlx_realloc(glob->pattern,
                         glob->palloc * sizeof(struct URLPattern));
      if(!np)
        return globerror(glob, NULL, pos, CURLE_OUT_OF_MEMORY);
    }
    else
      return globerror(glob, "too many {} sets", pos, CURLE_URL_MALFORMAT);
    glob->pattern = np;
  }
  return CURLE_OK;
}
```

`add_glob()` 在模式数量翻倍时检查 `glob->pnum < 255`，否则返回 `CURLE_URL_MALFORMAT` 并记录 `too many {} sets`。该上限防止 `{a,b}`、`[1-999]` 等组合被恶意构造为海量模式，导致一次性生成过多 URL 或分配过大模式数组。

### 26. 命令行重试判定的错误与状态码集合

原文件 `src/tool_operate.c` L437-520：
```c
static CURLcode retrycheck(struct OperationConfig *config,
                           struct per_transfer *per,
                           CURLcode result,
                           bool *retryp,
                           uint32_t *delayms)
{
  CURL *curl = per->curl;
  struct OutStruct *outs = &per->outs;
  enum retryreason reason = RETRY_NO;
  if((result == CURLE_OPERATION_TIMEDOUT) ||
     (result == CURLE_COULDNT_RESOLVE_HOST) ||
     (result == CURLE_COULDNT_RESOLVE_PROXY) ||
     (result == CURLE_FTP_ACCEPT_TIMEOUT))
    /* retry timeout always */
    reason = RETRY_TIMEOUT;
  else if(config->retry_connrefused &&
          (result == CURLE_COULDNT_CONNECT)) {
    long oserrno = 0;
    curl_easy_getinfo(curl, CURLINFO_OS_ERRNO, &oserrno);
    if(SOCKECONNREFUSED == oserrno)
      reason = RETRY_CONNREFUSED;
  }
  else if((result == CURLE_OK) ||
          (config->fail && (result == CURLE_HTTP_RETURNED_ERROR))) {
    /* If it returned OK. _or_ failonerror was enabled and it
       returned due to such an error, check for HTTP transient
       errors to retry on. */
    const char *scheme;
    curl_easy_getinfo(curl, CURLINFO_SCHEME, &scheme);
    scheme = proto_token(scheme);
    if(scheme == proto_http || scheme == proto_https) {
      /* This was HTTP(S) */
      long response = 0;
      curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &response);

      switch(response) {
      case 408: /* Request Timeout */
      case 429: /* Too Many Requests (RFC6585) */
      case 500: /* Internal Server Error */
      case 502: /* Bad Gateway */
      case 503: /* Service Unavailable */
      case 504: /* Gateway Timeout */
      case 522: /* Connection Timed Out (Cloudflare) */
      case 524: /* Proxy Read Timeout (Cloudflare) */
        reason = RETRY_HTTP;
        /*
         * At this point, we have already written data to the output
         * file (or terminal). If we write to a file, we must rewind
         * or close/re-open the file so that the next attempt starts
         * over from the beginning.
         *
         * For the upload case, we might need to start over reading from a
         * previous point if we have uploaded something when this was
         * returned.
         */
        break;
      }
    }
  } /* if CURLE_OK */
  else if(result) {
    const char *scheme;
    long response = 0;

    curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, &response);
    curl_easy_getinfo(curl, CURLINFO_SCHEME, &scheme);
    scheme = proto_token(scheme);

    if((scheme == proto_ftp || scheme == proto_ftps) && response / 100 == 4)
      /*
       * This is typically when the FTP server only allows a certain
       * amount of users and we are not one of them. All 4xx codes
       * are transient.
       */
      reason = RETRY_FTP;
  }

  if(result && !reason && config->retry_all_errors)
    reason = RETRY_ALL_ERRORS;

  if(reason) {
    bool truncate = TRUE; /* truncate output file */

    /* how long to wait until next attempt */
    uint32_t sleeptime;
```

`retrycheck()` 对超时、DNS 解析失败、FTP 超时等错误总是重试，配置 `retry_connrefused` 时对明确的连接拒绝重试；HTTP(S) 响应中 408、429、500、502、503、504、522、524 被视为可重试，`retry_all_errors` 可扩大到任意错误。重试前还会处理输出文件截断与上传回退，避免把两次响应拼接成错误文件。
