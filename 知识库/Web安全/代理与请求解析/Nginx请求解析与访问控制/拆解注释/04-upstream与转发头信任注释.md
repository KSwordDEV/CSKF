# 拆解注释 04：upstream 与转发头信任

本篇围绕 Nginx `release-1.30.9`（解引用提交 `21dca23bb2faa1addffc4ba9b8fa0ff0e41f0a25`）的 proxy 默认头与请求构造、`$proxy_add_x_forwarded_for`、proxy_set_header 合并、upstream 初始化与重试、`X-Accel-Redirect`、响应头过滤、realip 与转发地址解析、PROXY protocol 以及 FastCGI 参数样例，节选 20 处上游源码/配置逐段说明。所有行号均对应固定提交的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Nginx，未运行任何代理、上游、转发头或真实 IP 测试，结论未执行、未实测。

## 一、proxy 请求构造与默认头

### 1. 默认转发头、隐藏头与缓存头表
原文件 `src/http/modules/ngx_http_proxy_module.c` L747-785：
```c
static ngx_keyval_t  ngx_http_proxy_headers[] = {
    { ngx_string("Host"), ngx_string("$proxy_internal_host") },
    { ngx_string("Connection"), ngx_string("") },
    { ngx_string("Content-Length"), ngx_string("$proxy_internal_body_length") },
    { ngx_string("Transfer-Encoding"), ngx_string("$proxy_internal_chunked") },
    { ngx_string("TE"), ngx_string("") },
    { ngx_string("Keep-Alive"), ngx_string("") },
    { ngx_string("Expect"), ngx_string("") },
    { ngx_string("Upgrade"), ngx_string("") },
    { ngx_null_string, ngx_null_string }
};


static ngx_str_t  ngx_http_proxy_hide_headers[] = {
    ngx_string("Date"),
    ngx_string("Server"),
    ngx_string("X-Pad"),
    ngx_string("X-Accel-Expires"),
    ngx_string("X-Accel-Redirect"),
    ngx_string("X-Accel-Limit-Rate"),
    ngx_string("X-Accel-Buffering"),
    ngx_string("X-Accel-Charset"),
    ngx_null_string
};


#if (NGX_HTTP_CACHE)

static ngx_keyval_t  ngx_http_proxy_cache_headers[] = {
    { ngx_string("Host"), ngx_string("$proxy_internal_host") },
    { ngx_string("Connection"), ngx_string("") },
    { ngx_string("Content-Length"), ngx_string("$proxy_internal_body_length") },
    { ngx_string("Transfer-Encoding"), ngx_string("$proxy_internal_chunked") },
    { ngx_string("TE"), ngx_string("") },
    { ngx_string("Keep-Alive"), ngx_string("") },
    { ngx_string("Expect"), ngx_string("") },
    { ngx_string("Upgrade"), ngx_string("") },
    { ngx_string("If-Modified-Since"),
      ngx_string("$upstream_cache_last_modified") },
```

默认头表 `ngx_http_proxy_headers` 为 `Host`、`Content-Length`、`Transfer-Encoding` 绑定内部变量，并把 `Connection`、`TE`、`Keep-Alive`、`Expect`、`Upgrade` 设为空字符串；后续求值时空值头会被整体跳过，从而实现“不向上游发送这些逐跳头”。隐藏头表包含 `Date`、`Server`、`X-Pad` 以及 `X-Accel-Expires`、`X-Accel-Redirect`、`X-Accel-Limit-Rate`、`X-Accel-Buffering`、`X-Accel-Charset`，其中 `X-Accel-Redirect` 已在 upstream 阶段被消费，隐藏表防止它继续出现在最终响应。缓存模式另有一套默认头表，增加 `If-Modified-Since` 等缓存条件头。

### 2. 方法覆盖、URI 三种拼接路径与零长度拒绝
原文件 `src/http/modules/ngx_http_proxy_module.c` L1174-1257：
```c
ngx_http_proxy_create_request(ngx_http_request_t *r)
{
    size_t                        len, uri_len, loc_len, body_len, headers_len,
                                  key_len, val_len;
    uintptr_t                     escape;
    ngx_buf_t                    *b;
    ngx_str_t                     method;
    ngx_uint_t                    i, unparsed_uri;
    ngx_chain_t                  *cl, *body;
    ngx_list_part_t              *part;
    ngx_table_elt_t              *header;
    ngx_http_upstream_t          *u;
    ngx_http_proxy_ctx_t         *ctx;
    ngx_http_script_code_pt       code;
    ngx_http_proxy_headers_t     *headers;
    ngx_http_script_engine_t      e, le;
    ngx_http_proxy_loc_conf_t    *plcf;
    ngx_http_script_len_code_pt   lcode;

    u = r->upstream;

    plcf = ngx_http_get_module_loc_conf(r, ngx_http_proxy_module);

#if (NGX_HTTP_CACHE)
    headers = u->cacheable ? &plcf->headers_cache : &plcf->headers;
#else
    headers = &plcf->headers;
#endif

    if (u->method.len) {
        /* HEAD was changed to GET to cache response */
        method = u->method;

    } else if (plcf->method) {
        if (ngx_http_complex_value(r, plcf->method, &method) != NGX_OK) {
            return NGX_ERROR;
        }

    } else {
        method = r->method_name;
    }

    ctx = ngx_http_get_module_ctx(r, ngx_http_proxy_module);

    if (method.len == 4
        && ngx_strncasecmp(method.data, (u_char *) "HEAD", 4) == 0)
    {
        ctx->head = 1;
    }

    len = method.len + 1 + sizeof(ngx_http_proxy_version) - 1
          + sizeof(CRLF) - 1;

    escape = 0;
    loc_len = 0;
    unparsed_uri = 0;
    body_len = 0;
    headers_len = 0;

    if (plcf->proxy_lengths && ctx->vars.uri.len) {
        uri_len = ctx->vars.uri.len;

    } else if (ctx->vars.uri.len == 0 && r->valid_unparsed_uri) {
        unparsed_uri = 1;
        uri_len = r->unparsed_uri.len;

    } else {
        loc_len = (r->valid_location && ctx->vars.uri.len)
                  ? ngx_min(plcf->location.len, r->uri.len) : 0;

        if (r->quoted_uri || r->internal) {
            escape = 2 * ngx_escape_uri(NULL, r->uri.data + loc_len,
                                        r->uri.len - loc_len, NGX_ESCAPE_URI);
        }

        uri_len = ctx->vars.uri.len + r->uri.len - loc_len + escape
                  + sizeof("?") - 1 + r->args.len;
    }

    if (uri_len == 0) {
        ngx_log_error(NGX_LOG_ERR, r->connection->log, 0,
                      "zero length URI to proxy");
        return NGX_ERROR;
    }
```

`ngx_http_proxy_create_request` 先确定方法：上游对象已有方法（如缓存把 HEAD 改为 GET）时优先使用，否则使用 `proxy_method` 复杂值或客户端方法。URI 长度计算分三种：配置了带变量的 `proxy_pass` 且求值 URI 非空时直接使用该 URI；未配置 URI 且 `valid_unparsed_uri` 为真时使用原始 `unparsed_uri`；否则取 location 前缀后的路径，在 `quoted_uri` 或内部重定向时按 `NGX_ESCAPE_URI` 估算转义长度，再拼接目标 URI、参数与转义结果。最终 URI 长度为 0 时记录 `zero length URI to proxy` 并返回错误，由上层转为 500。

### 3. 请求体长度与 chunked 状态判定
原文件 `src/http/modules/ngx_http_proxy_module.c` L1279-1310：
```c
    } else if (r->headers_in.chunked && r->reading_body) {
        ctx->internal_body_length = -1;
        ctx->internal_chunked = 1;

    } else {
        ctx->internal_body_length = r->headers_in.content_length_n;
    }

    le.ip = headers->lengths->elts;
    le.request = r;
    le.flushed = 1;

    while (*(uintptr_t *) le.ip) {

        lcode = *(ngx_http_script_len_code_pt *) le.ip;
        key_len = lcode(&le);

        for (val_len = 0; *(uintptr_t *) le.ip; val_len += lcode(&le)) {
            lcode = *(ngx_http_script_len_code_pt *) le.ip;
        }
        le.ip += sizeof(uintptr_t);

        if (val_len == 0) {
            continue;
        }

        headers_len += key_len + sizeof(": ") - 1 + val_len + sizeof(CRLF) - 1;
    }

    len += headers_len;


```

当没有配置 `proxy_set_body` 长度且客户端使用 chunked、仍在读取请求体时，代理设置 `internal_body_length=-1` 并置 `internal_chunked=1`，由默认头脚本据此生成 `Transfer-Encoding: chunked`；否则把客户端 `content_length_n` 作为内部长度。随后遍历编译后的头长度脚本，计算每条头键、`": "`、值与 `CRLF` 的长度；长度为 0 的条目在长度阶段被跳过，避免为空值头预留空间。该状态决定上游看到的请求体定长还是分块，也影响后续上游读取与连接复用。

### 4. 头脚本求值为空时整条跳过
原文件 `src/http/modules/ngx_http_proxy_module.c` L1417-1459：
```c
        if (val_len == 0) {
            e.skip = 1;

            while (*(uintptr_t *) e.ip) {
                code = *(ngx_http_script_code_pt *) e.ip;
                code((ngx_http_script_engine_t *) &e);
            }
            e.ip += sizeof(uintptr_t);

            e.skip = 0;

            continue;
        }

        code = *(ngx_http_script_code_pt *) e.ip;
        code((ngx_http_script_engine_t *) &e);

        if (e.status) {
            return NGX_ERROR;
        }

        if (ngx_http_script_check_length(&e, 2) != NGX_OK) {
            return NGX_ERROR;
        }

        *e.pos++ = ':'; *e.pos++ = ' ';

        while (*(uintptr_t *) e.ip) {
            code = *(ngx_http_script_code_pt *) e.ip;
            code((ngx_http_script_engine_t *) &e);
        }
        e.ip += sizeof(uintptr_t);

        if (e.status) {
            return NGX_ERROR;
        }

        if (ngx_http_script_check_length(&e, 2) != NGX_OK) {
            return NGX_ERROR;
        }

        *e.pos++ = CR; *e.pos++ = LF;
    }
```

写头阶段再次遍历头脚本，先求值值长度；若值为 0，则设置 `e.skip=1` 跳过该条头剩余取值代码，不写出头名、冒号与 CRLF。否则写入头名、`: `，执行所有值片段代码并写入 CRLF。这解释了默认表中把 `Connection`、`TE`、`Expect` 等设为空字符串的行为：它们不是发送空头，而是完全不发送。用户若显式把某个 `proxy_set_header` 值写成空字符串，也会得到同样的移除效果。

### 5. 客户端头透传与同名覆盖
原文件 `src/http/modules/ngx_http_proxy_module.c` L1464-1503：
```c
    if (plcf->upstream.pass_request_headers) {
        part = &r->headers_in.headers.part;
        header = part->elts;

        for (i = 0; /* void */; i++) {

            if (i >= part->nelts) {
                if (part->next == NULL) {
                    break;
                }

                part = part->next;
                header = part->elts;
                i = 0;
            }

            if (ngx_hash_find(&headers->hash, header[i].hash,
                              header[i].lowcase_key, header[i].key.len))
            {
                continue;
            }

            b->last = ngx_copy(b->last, header[i].key.data, header[i].key.len);

            *b->last++ = ':'; *b->last++ = ' ';

            b->last = ngx_copy(b->last, header[i].value.data,
                               header[i].value.len);

            *b->last++ = CR; *b->last++ = LF;

            ngx_log_debug2(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                           "http proxy header: \"%V: %V\"",
                           &header[i].key, &header[i].value);
        }
    }


    /* add "\r\n" at the header end */
    *b->last++ = CR; *b->last++ = LF;
```

`proxy_pass_request_headers` 为真时，模块遍历客户端 `headers_in.headers`，对每个头用 `headers->hash` 查询最终头名集合；命中则跳过，说明该头已由 `proxy_set_header` 或默认头处理，未命中则把原始头名、`: `、原始值与 CRLF 原样复制到上游请求。最后写入一个空 CRLF 结束头块。默认不改变值、不重新转义、不校验重复头，因此客户端头透传是否安全取决于显式头覆盖集合、后端解析差异与入口过滤；这一分支也是头走私与身份头污染分析的关注点。

### 6. `$proxy_add_x_forwarded_for` 的纯追加语义
原文件 `src/http/modules/ngx_http_proxy_module.c` L2757-2800：
```c
ngx_http_proxy_add_x_forwarded_for_variable(ngx_http_request_t *r,
    ngx_http_variable_value_t *v, uintptr_t data)
{
    size_t            len;
    u_char           *p;
    ngx_table_elt_t  *h, *xfwd;

    v->valid = 1;
    v->no_cacheable = 0;
    v->not_found = 0;

    xfwd = r->headers_in.x_forwarded_for;

    len = 0;

    for (h = xfwd; h; h = h->next) {
        len += h->value.len + sizeof(", ") - 1;
    }

    if (len == 0) {
        v->len = r->connection->addr_text.len;
        v->data = r->connection->addr_text.data;
        return NGX_OK;
    }

    len += r->connection->addr_text.len;

    p = ngx_pnalloc(r->pool, len);
    if (p == NULL) {
        return NGX_ERROR;
    }

    v->len = len;
    v->data = p;

    for (h = xfwd; h; h = h->next) {
        p = ngx_copy(p, h->value.data, h->value.len);
        *p++ = ','; *p++ = ' ';
    }

    ngx_memcpy(p, r->connection->addr_text.data, r->connection->addr_text.len);

    return NGX_OK;
}
```

变量处理函数遍历客户端 `headers_in.x_forwarded_for` 链表，累计每个值长度加 `, ` 的长度；若没有任何 XFF 头，直接返回当前连接 `addr_text`；否则分配新缓冲，按头链出现顺序复制每个 XFF 值并追加 `, `，最后追加当前连接地址文本。它不解析、不去重、不验证已有片段，也不推断哪些代理可信；因此客户端自带的 XFF 左侧内容会原样保留。若入口启用了 realip，当前 `addr_text` 可能已是改写后的地址；否则它就是 TCP 对端地址。

### 7. proxy_set_header 合并、Host 标记与最终头哈希
原文件 `src/http/modules/ngx_http_proxy_module.c` L4150-4231：
```c
ngx_http_proxy_init_headers(ngx_conf_t *cf, ngx_http_proxy_loc_conf_t *conf,
    ngx_http_proxy_headers_t *headers, ngx_keyval_t *default_headers)
{
    u_char                       *p;
    size_t                        size;
    uintptr_t                    *code;
    ngx_uint_t                    i;
    ngx_array_t                   headers_names, headers_merged;
    ngx_keyval_t                 *src, *s, *h;
    ngx_hash_key_t               *hk;
    ngx_hash_init_t               hash;
    ngx_http_script_compile_t     sc;
    ngx_http_script_copy_code_t  *copy;

    if (headers->hash.buckets) {
        return NGX_OK;
    }

    if (ngx_array_init(&headers_names, cf->temp_pool, 4, sizeof(ngx_hash_key_t))
        != NGX_OK)
    {
        return NGX_ERROR;
    }

    if (ngx_array_init(&headers_merged, cf->temp_pool, 4, sizeof(ngx_keyval_t))
        != NGX_OK)
    {
        return NGX_ERROR;
    }

    headers->lengths = ngx_array_create(cf->pool, 64, 1);
    if (headers->lengths == NULL) {
        return NGX_ERROR;
    }

    headers->values = ngx_array_create(cf->pool, 512, 1);
    if (headers->values == NULL) {
        return NGX_ERROR;
    }

    if (conf->headers_source) {

        src = conf->headers_source->elts;
        for (i = 0; i < conf->headers_source->nelts; i++) {

            if (src[i].key.len == 4
                && ngx_strncasecmp(src[i].key.data, (u_char *) "Host", 4) == 0)
            {
                conf->host_set = 1;
            }

            s = ngx_array_push(&headers_merged);
            if (s == NULL) {
                return NGX_ERROR;
            }

            *s = src[i];
        }
    }

    h = default_headers;

    while (h->key.len) {

        src = headers_merged.elts;
        for (i = 0; i < headers_merged.nelts; i++) {
            if (ngx_strcasecmp(h->key.data, src[i].key.data) == 0) {
                goto next;
            }
        }

        s = ngx_array_push(&headers_merged);
        if (s == NULL) {
            return NGX_ERROR;
        }

        *s = *h;

    next:

        h++;
    }
```

`ngx_http_proxy_init_headers` 先收集用户配置的 `proxy_set_header`，遍历时若头名为 `Host`（不区分大小写）则把 `conf->host_set` 置 1；随后遍历默认头表，若最终头集合中已存在同名头（大小写不敏感比较）则跳过默认项，否则追加默认头。合并后的头集合构建名称哈希，供写头阶段判断客户端头是否已被覆盖。由于默认头在合并阶段排在用户头之后且按名称去重，显式 `proxy_set_header Host ...` 会替换内部 Host；未显式设置时 `host_set` 为 0，由默认 `$proxy_internal_host` 生成 Host。

## 二、upstream 初始化、重试与响应处理

### 8. 重试状态码表与可忽略头掩码
原文件 `src/http/ngx_http_upstream.c` L469-500：
```c
static ngx_http_upstream_next_t  ngx_http_upstream_next_errors[] = {
    { 500, NGX_HTTP_UPSTREAM_FT_HTTP_500 },
    { 502, NGX_HTTP_UPSTREAM_FT_HTTP_502 },
    { 503, NGX_HTTP_UPSTREAM_FT_HTTP_503 },
    { 504, NGX_HTTP_UPSTREAM_FT_HTTP_504 },
    { 403, NGX_HTTP_UPSTREAM_FT_HTTP_403 },
    { 404, NGX_HTTP_UPSTREAM_FT_HTTP_404 },
    { 429, NGX_HTTP_UPSTREAM_FT_HTTP_429 },
    { 0, 0 }
};


ngx_conf_bitmask_t  ngx_http_upstream_cache_method_mask[] = {
    { ngx_string("GET"), NGX_HTTP_GET },
    { ngx_string("HEAD"), NGX_HTTP_HEAD },
    { ngx_string("POST"), NGX_HTTP_POST },
    { ngx_null_string, 0 }
};


ngx_conf_bitmask_t  ngx_http_upstream_ignore_headers_masks[] = {
    { ngx_string("X-Accel-Redirect"), NGX_HTTP_UPSTREAM_IGN_XA_REDIRECT },
    { ngx_string("X-Accel-Expires"), NGX_HTTP_UPSTREAM_IGN_XA_EXPIRES },
    { ngx_string("X-Accel-Limit-Rate"), NGX_HTTP_UPSTREAM_IGN_XA_LIMIT_RATE },
    { ngx_string("X-Accel-Buffering"), NGX_HTTP_UPSTREAM_IGN_XA_BUFFERING },
    { ngx_string("X-Accel-Charset"), NGX_HTTP_UPSTREAM_IGN_XA_CHARSET },
    { ngx_string("Expires"), NGX_HTTP_UPSTREAM_IGN_EXPIRES },
    { ngx_string("Cache-Control"), NGX_HTTP_UPSTREAM_IGN_CACHE_CONTROL },
    { ngx_string("Set-Cookie"), NGX_HTTP_UPSTREAM_IGN_SET_COOKIE },
    { ngx_string("Vary"), NGX_HTTP_UPSTREAM_IGN_VARY },
    { ngx_null_string, 0 }
};
```

`ngx_http_upstream_next_errors` 列出可作为错误重试依据的上游状态码：500、502、503、504、403、404、429，分别对应不同 `next_upstream` 标志位；是否真正重试还取决于 `proxy_next_upstream` 配置、已尝试次数与是否已向上游发送请求体等条件。`ngx_http_upstream_ignore_headers_masks` 列出可被 `proxy_ignore_headers` 忽略的头：`X-Accel-Redirect`、`X-Accel-Expires`、`X-Accel-Limit-Rate`、`X-Accel-Buffering`、`X-Accel-Charset`、`Expires`、`Cache-Control`、`Set-Cookie`、`Vary`。忽略 `X-Accel-Redirect` 会阻止内建内部跳转处理，但其余响应头仍可能进入普通复制阶段。

### 9. upstream 初始化中的缓存分支与 create_request
原文件 `src/http/ngx_http_upstream.c` L581-666：
```c
ngx_http_upstream_init_request(ngx_http_request_t *r)
{
    ngx_str_t                      *host;
    ngx_uint_t                      i;
    ngx_resolver_ctx_t             *ctx, temp;
    ngx_http_cleanup_t             *cln;
    ngx_http_upstream_t            *u;
    ngx_http_core_loc_conf_t       *clcf;
    ngx_http_upstream_srv_conf_t   *uscf, **uscfp;
    ngx_http_upstream_main_conf_t  *umcf;

    if (r->aio) {
        return;
    }

    u = r->upstream;

#if (NGX_HTTP_CACHE)

    if (u->conf->cache) {
        ngx_int_t  rc;

        rc = ngx_http_upstream_cache(r, u);

        if (rc == NGX_BUSY) {
            r->write_event_handler = ngx_http_upstream_init_request;
            return;
        }

        r->write_event_handler = ngx_http_request_empty_handler;

        if (rc == NGX_ERROR) {
            ngx_http_finalize_request(r, NGX_HTTP_INTERNAL_SERVER_ERROR);
            return;
        }

        if (rc == NGX_OK) {
            rc = ngx_http_upstream_cache_send(r, u);

            if (rc == NGX_DONE) {
                return;
            }

            if (rc == NGX_HTTP_UPSTREAM_INVALID_HEADER) {
                rc = NGX_DECLINED;
                r->cached = 0;
                u->buffer.start = NULL;
                u->cache_status = NGX_HTTP_CACHE_MISS;
                u->request_sent = 1;
            }
        }

        if (rc != NGX_DECLINED) {
            ngx_http_finalize_request(r, rc);
            return;
        }
    }

#endif

    u->store = u->conf->store;

    if (!u->store && !r->post_action && !u->conf->ignore_client_abort) {

        if (r->connection->read->ready) {
            ngx_post_event(r->connection->read, &ngx_posted_events);

        } else {
            if (ngx_handle_read_event(r->connection->read, 0) != NGX_OK) {
                ngx_http_finalize_request(r, NGX_HTTP_INTERNAL_SERVER_ERROR);
                return;
            }
        }

        r->read_event_handler = ngx_http_upstream_rd_check_broken_connection;
        r->write_event_handler = ngx_http_upstream_wr_check_broken_connection;
    }

    if (r->request_body) {
        u->request_bufs = r->request_body->bufs;
    }

    if (u->create_request(r) != NGX_OK) {
        ngx_http_finalize_request(r, NGX_HTTP_INTERNAL_SERVER_ERROR);
        return;
    }
```

`ngx_http_upstream_init_request` 在异步子请求场景直接返回；启用缓存时先走缓存读取/发送分支，缓存忙则保留写事件处理器等待，缓存未命中或无效头回落继续。随后配置是否检测客户端断开：未启用 store、非 post action 且未忽略客户端中断时，会注册读写断开检测处理器。保存请求体链后调用模块的 `u->create_request(r)` 生成上游请求缓冲，失败则返回 500；这一步把 proxy/fastcgi/uwsgi/scgi/grpc 各自请求序列化逻辑接入通用 upstream 生命周期。

### 10. 上游配置绑定、peer 初始化与尝试次数截断
原文件 `src/http/ngx_http_upstream.c` L820-848：
```c
    if (uscf == NULL) {
        ngx_log_error(NGX_LOG_ALERT, r->connection->log, 0,
                      "no upstream configuration");
        ngx_http_upstream_finalize_request(r, u,
                                           NGX_HTTP_INTERNAL_SERVER_ERROR);
        return;
    }

    u->upstream = uscf;

#if (NGX_HTTP_SSL)
    u->ssl_name = uscf->host;
#endif

    if (uscf->peer.init(r, uscf) != NGX_OK) {
        ngx_http_upstream_finalize_request(r, u,
                                           NGX_HTTP_INTERNAL_SERVER_ERROR);
        return;
    }

    u->peer.start_time = ngx_current_msec;

    if (u->conf->next_upstream_tries
        && u->peer.tries > u->conf->next_upstream_tries)
    {
        u->peer.tries = u->conf->next_upstream_tries;
    }

    ngx_http_upstream_connect(r, u);
```

若未能解析到 upstream 配置，记录 `no upstream configuration` 警报并返回 500。取得配置后保存 `u->upstream`，复制 SSL 名称，调用 `uscf->peer.init` 初始化负载均衡/对等体选择器，失败返回 500；记录开始时间后，若配置了 `next_upstream_tries` 且当前 peer 允许尝试次数大于该值，则把 `peer.tries` 截断到配置上限，最后调用 `ngx_http_upstream_connect` 发起连接。该顺序表明重试次数上限在首次连接前就已写入 peer 状态，之后的失败重试都受其约束。

### 11. 轮询选择器：单 peer 与多 peer
原文件 `src/http/ngx_http_upstream_round_robin.c` L696-770：
```c
ngx_int_t
ngx_http_upstream_get_round_robin_peer(ngx_peer_connection_t *pc, void *data)
{
    ngx_http_upstream_rr_peer_data_t  *rrp = data;

    ngx_int_t                      rc;
    ngx_uint_t                     i, n;
    ngx_http_upstream_rr_peer_t   *peer;
    ngx_http_upstream_rr_peers_t  *peers;

    ngx_log_debug1(NGX_LOG_DEBUG_HTTP, pc->log, 0,
                   "get rr peer, try: %ui", pc->tries);

    pc->cached = 0;
    pc->connection = NULL;

    peers = rrp->peers;
    ngx_http_upstream_rr_peers_wlock(peers);

#if (NGX_HTTP_UPSTREAM_ZONE)
    if (peers->config && rrp->config != *peers->config) {
        goto busy;
    }
#endif

    if (peers->single) {
#if (NGX_HTTP_UPSTREAM_SID)
        peer = ngx_http_upstream_get_rr_peer_by_sid(rrp, pc->hint, &i, 0);

        if (peer == NULL) {
#endif
            peer = peers->peer;

            if (peer->down) {
                goto failed;
            }

            if (peer->max_conns && peer->conns >= peer->max_conns) {
                goto failed;
            }
#if (NGX_HTTP_UPSTREAM_SID)
        }
#endif

        rrp->current = peer;
        ngx_http_upstream_rr_peer_ref(peers, peer);

    } else {

        /* there are several peers */

        peer = ngx_http_upstream_get_peer(rrp, pc);

        if (peer == NULL) {
            goto failed;
        }

        ngx_log_debug2(NGX_LOG_DEBUG_HTTP, pc->log, 0,
                       "get rr peer, current: %p %i",
                       peer, peer->current_weight);
    }

    pc->sockaddr = peer->sockaddr;
    pc->socklen = peer->socklen;
    pc->name = &peer->name;

#if (NGX_HTTP_UPSTREAM_SID)
    pc->sid = &peer->sid;
#endif

    peer->conns++;

    ngx_http_upstream_rr_peers_unlock(peers);

    return NGX_OK;
```

`ngx_http_upstream_get_round_robin_peer` 获取共享 peer 锁后，如果配置同时启用了共享区且配置指针版本不一致，跳到 `busy` 让上层重新处理。只有单个 peer 时直接检查 `down` 与 `max_conns`，不可用则走失败路径；多 peer 时调用 `ngx_http_upstream_get_peer` 按权重计算选择。成功后保存当前 peer、增加引用计数、填充连接地址与名称，并执行 `peer->conns++` 表示占用一个连接；最后释放锁并返回成功。失败路径会尝试 backup 组，切换后清空尝试位图并递归选择。

### 12. 失败切换 backup 组
原文件 `src/http/ngx_http_upstream_round_robin.c` L772-790：
```c
failed:

    if (peers->next) {

        ngx_log_debug0(NGX_LOG_DEBUG_HTTP, pc->log, 0, "backup servers");

        rrp->peers = peers->next;

        n = (rrp->peers->number + (8 * sizeof(uintptr_t) - 1))
                / (8 * sizeof(uintptr_t));

        for (i = 0; i < n; i++) {
            rrp->tried[i] = 0;
        }

        ngx_http_upstream_rr_peers_unlock(peers);

        rc = ngx_http_upstream_get_round_robin_peer(pc, rrp);

```

当主 peer 组选择失败且存在 `peers->next` 时，选择器记录 `backup servers`，把当前 peer 集合切换为 backup 组，按 backup 组节点数量重新计算并清空 `tried` 位图，然后释放主组锁并递归调用自身。该机制允许在主组全部不可用或达到连接上限时使用备用服务器；重试次数仍受最初 `peer.tries` 限制，切组不会自动重置已用尝试次数。后续代码还会检查 backup 组锁与选择结果，本段只展示切组入口。

### 13. `X-Accel-Redirect` 的消费顺序
原文件 `src/http/ngx_http_upstream.c` L3060-3137：
```c
ngx_http_upstream_process_headers(ngx_http_request_t *r, ngx_http_upstream_t *u)
{
    ngx_str_t                       uri, args;
    ngx_uint_t                      i, flags;
    ngx_list_part_t                *part;
    ngx_table_elt_t                *h;
    ngx_http_upstream_header_t     *hh;
    ngx_http_upstream_main_conf_t  *umcf;

    umcf = ngx_http_get_module_main_conf(r, ngx_http_upstream_module);

    if (u->headers_in.no_cache || u->headers_in.expired) {
        u->cacheable = 0;
    }

    if (u->headers_in.x_accel_redirect
        && !(u->conf->ignore_headers & NGX_HTTP_UPSTREAM_IGN_XA_REDIRECT))
    {
        if (u->cleanup) {
            ngx_http_upstream_finalize_request(r, u, NGX_DECLINED);
        }

        part = &u->headers_in.headers.part;
        h = part->elts;

        for (i = 0; /* void */; i++) {

            if (i >= part->nelts) {
                if (part->next == NULL) {
                    break;
                }

                part = part->next;
                h = part->elts;
                i = 0;
            }

            if (h[i].hash == 0) {
                continue;
            }

            hh = ngx_hash_find(&umcf->headers_in_hash, h[i].hash,
                               h[i].lowcase_key, h[i].key.len);

            if (hh && hh->redirect) {
                if (hh->copy_handler(r, &h[i], hh->conf) != NGX_OK) {
                    ngx_http_finalize_request(r,
                                              NGX_HTTP_INTERNAL_SERVER_ERROR);
                    return NGX_DONE;
                }
            }
        }

        uri = u->headers_in.x_accel_redirect->value;

        if (uri.data[0] == '@') {
            ngx_http_named_location(r, &uri);

        } else {
            ngx_str_null(&args);
            flags = NGX_HTTP_LOG_UNSAFE;

            if (ngx_http_parse_unsafe_uri(r, &uri, &args, &flags) != NGX_OK) {
                ngx_http_finalize_request(r, NGX_HTTP_NOT_FOUND);
                return NGX_DONE;
            }

            if (r->method != NGX_HTTP_HEAD) {
                r->method = NGX_HTTP_GET;
                r->method_name = ngx_http_core_get_method;
            }

            ngx_http_internal_redirect(r, &uri, &args);
        }

        ngx_http_finalize_request(r, NGX_DONE);
        return NGX_DONE;
    }
```

`ngx_http_upstream_process_headers` 首先把后端 `no_cache`/`expired` 标记转为不可缓存；若存在 `X-Accel-Redirect` 且未被 `proxy_ignore_headers` 忽略，则先结束当前 upstream 清理，再遍历后端头，把带 `redirect` 标记的头（如 `Set-Cookie`、`Location` 等）按各自复制处理器写入响应。随后取 `X-Accel-Redirect` 值：以 `@` 开头走命名 location；其他值先经 `ngx_http_parse_unsafe_uri` 校验（带 `NGX_HTTP_LOG_UNSAFE` 标志），失败返回 404；方法不是 HEAD 时强制改为 GET，再调用 `ngx_http_internal_redirect`，最终以 `NGX_DONE` 结束当前处理。信任边界由后端可信性与该忽略配置决定。

### 14. 隐藏头过滤、专用头处理与状态/长度赋值
原文件 `src/http/ngx_http_upstream.c` L3139-3209：
```c
    part = &u->headers_in.headers.part;
    h = part->elts;

    for (i = 0; /* void */; i++) {

        if (i >= part->nelts) {
            if (part->next == NULL) {
                break;
            }

            part = part->next;
            h = part->elts;
            i = 0;
        }

        if (h[i].hash == 0) {
            continue;
        }

        if (ngx_hash_find(&u->conf->hide_headers_hash, h[i].hash,
                          h[i].lowcase_key, h[i].key.len))
        {
            continue;
        }

        hh = ngx_hash_find(&umcf->headers_in_hash, h[i].hash,
                           h[i].lowcase_key, h[i].key.len);

        if (hh) {
            if (hh->copy_handler(r, &h[i], hh->conf) != NGX_OK) {
                return NGX_ERROR;
            }

            continue;
        }

        if (ngx_http_upstream_copy_header_line(r, &h[i], 0) != NGX_OK) {
            return NGX_ERROR;
        }
    }

    if (r->headers_out.server && r->headers_out.server->value.data == NULL) {
        r->headers_out.server->hash = 0;
    }

    if (r->headers_out.date && r->headers_out.date->value.data == NULL) {
        r->headers_out.date->hash = 0;
    }

    r->headers_out.status = u->headers_in.status_n;
    r->headers_out.status_line = u->headers_in.status_line;

    r->headers_out.content_length_n = u->headers_in.content_length_n;

    r->disable_not_modified = !u->cacheable;

    if (u->conf->force_ranges) {
        r->allow_ranges = 1;
        r->single_range = 1;

#if (NGX_HTTP_CACHE)
        if (r->cached) {
            r->single_range = 0;
        }
#endif
    }

    u->length = -1;

    return NGX_OK;
}
```

普通响应头处理阶段遍历上游头：`hash=0` 的已移除头跳过；在 `hide_headers_hash` 中命中的头跳过；在内建头表中命中的头调用专用处理器（例如 Location 重写、Content-Length 解析、Transfer-Encoding 处理等），未命中的头调用通用复制函数。遍历后把 `Server`/`Date` 中已置空的头取消，再设置响应状态码、状态行与 `content_length_n`，最后处理范围请求配置并初始化 `u->length=-1`。因此 upstream 的原始状态行与长度并不必然原样透传，隐藏表与专用处理器会改变最终响应头。

## 三、真实 IP、转发地址与 PROXY protocol

### 15. realip 头来源分支与前置检查
原文件 `src/http/modules/ngx_http_realip_module.c` L130-179：
```c
ngx_http_realip_handler(ngx_http_request_t *r)
{
    u_char                      *p;
    size_t                       len;
    ngx_str_t                   *value;
    ngx_uint_t                   i, hash;
    ngx_addr_t                   addr;
    ngx_list_part_t             *part;
    ngx_table_elt_t             *header, *xfwd;
    ngx_connection_t            *c;
    ngx_http_realip_ctx_t       *ctx;
    ngx_http_realip_loc_conf_t  *rlcf;

    rlcf = ngx_http_get_module_loc_conf(r, ngx_http_realip_module);

    if (rlcf->from == NULL) {
        return NGX_DECLINED;
    }

    ctx = ngx_http_realip_get_module_ctx(r);

    if (ctx) {
        return NGX_DECLINED;
    }

    switch (rlcf->type) {

    case NGX_HTTP_REALIP_XREALIP:

        if (r->headers_in.x_real_ip == NULL) {
            return NGX_DECLINED;
        }

        value = &r->headers_in.x_real_ip->value;
        xfwd = NULL;

        break;

    case NGX_HTTP_REALIP_XFWD:

        xfwd = r->headers_in.x_forwarded_for;

        if (xfwd == NULL) {
            return NGX_DECLINED;
        }

        value = NULL;

        break;

```

`ngx_http_realip_handler` 在 `from` 未配置或当前请求已记录 realip 上下文时返回 `NGX_DECLINED`。按配置类型分支：`X-Real-IP` 取对应请求头，缺失则退出；`X-Forwarded-For` 取 XFF 头链，缺失则退出；`proxy_protocol` 取连接对象的 PROXY protocol 源地址，缺失则退出；自定义头类型遍历请求头链表，按哈希、长度与小写键匹配首个同名头，未命中则退出。只有取得候选值后才进入可信地址解析与改写步骤；所有未命中都返回 `NGX_DECLINED`，不会回退成任意头值。

### 16. 地址解析后的端口处理与 set_addr
原文件 `src/http/modules/ngx_http_realip_module.c` L228-295：
```c
    c = r->connection;

    addr.sockaddr = c->sockaddr;
    addr.socklen = c->socklen;
    /* addr.name = c->addr_text; */

    if (ngx_http_get_forwarded_addr(r, &addr, xfwd, value, rlcf->from,
                                    rlcf->recursive)
        != NGX_DECLINED)
    {
        if (rlcf->type == NGX_HTTP_REALIP_PROXY) {
            ngx_inet_set_port(addr.sockaddr, c->proxy_protocol->src_port);
        }

        return ngx_http_realip_set_addr(r, &addr);
    }

    return NGX_DECLINED;
}


static ngx_int_t
ngx_http_realip_set_addr(ngx_http_request_t *r, ngx_addr_t *addr)
{
    size_t                  len;
    u_char                 *p;
    u_char                  text[NGX_SOCKADDR_STRLEN];
    ngx_connection_t       *c;
    ngx_pool_cleanup_t     *cln;
    ngx_http_realip_ctx_t  *ctx;

    cln = ngx_pool_cleanup_add(r->pool, sizeof(ngx_http_realip_ctx_t));
    if (cln == NULL) {
        return NGX_HTTP_INTERNAL_SERVER_ERROR;
    }

    ctx = cln->data;

    c = r->connection;

    len = ngx_sock_ntop(addr->sockaddr, addr->socklen, text,
                        NGX_SOCKADDR_STRLEN, 0);
    if (len == 0) {
        return NGX_HTTP_INTERNAL_SERVER_ERROR;
    }

    p = ngx_pnalloc(c->pool, len);
    if (p == NULL) {
        return NGX_HTTP_INTERNAL_SERVER_ERROR;
    }

    ngx_memcpy(p, text, len);

    cln->handler = ngx_http_realip_cleanup;
    ngx_http_set_ctx(r, ctx, ngx_http_realip_module);

    ctx->connection = c;
    ctx->sockaddr = c->sockaddr;
    ctx->socklen = c->socklen;
    ctx->addr_text = c->addr_text;

    c->sockaddr = addr->sockaddr;
    c->socklen = addr->socklen;
    c->addr_text.len = len;
    c->addr_text.data = p;

    return NGX_DECLINED;
}
```

找到候选值后，以当前连接地址构造 `ngx_addr_t` 并调用 `ngx_http_get_forwarded_addr`；若返回 `NGX_DECLINED` 则不改写。若解析成功且来源为 PROXY protocol，会用协议解析出的源端口覆盖地址端口，然后调用 `ngx_http_realip_set_addr`。该函数把当前连接 `sockaddr`、`socklen` 与 `addr_text` 保存到请求池清理上下文，随后替换连接上的这三个字段；请求池销毁时由清理回调恢复原值。因此 realip 的改变只在当前请求生命周期内可见，不会污染后续连接复用；已被其他模块缓存的地址字符串则需另行判断。

### 17. 多条 XFF 头反序与递归遍历
原文件 `src/http/ngx_http_core_module.c` L2780-2838：
```c
ngx_http_get_forwarded_addr(ngx_http_request_t *r, ngx_addr_t *addr,
    ngx_table_elt_t *headers, ngx_str_t *value, ngx_array_t *proxies,
    int recursive)
{
    ngx_int_t         rc;
    ngx_uint_t        found;
    ngx_table_elt_t  *h, *next;

    if (headers == NULL) {
        return ngx_http_get_forwarded_addr_internal(r, addr, value->data,
                                                    value->len, proxies,
                                                    recursive);
    }

    /* revert headers order */

    for (h = headers, headers = NULL; h; h = next) {
        next = h->next;
        h->next = headers;
        headers = h;
    }

    /* iterate over all headers in reverse order */

    rc = NGX_DECLINED;

    found = 0;

    for (h = headers; h; h = h->next) {
        rc = ngx_http_get_forwarded_addr_internal(r, addr, h->value.data,
                                                  h->value.len, proxies,
                                                  recursive);

        if (!recursive) {
            break;
        }

        if (rc == NGX_DECLINED && found) {
            rc = NGX_DONE;
            break;
        }

        if (rc != NGX_OK) {
            break;
        }

        found = 1;
    }

    /* restore headers order */

    for (h = headers, headers = NULL; h; h = next) {
        next = h->next;
        h->next = headers;
        headers = h;
    }

    return rc;
}
```

`ngx_http_get_forwarded_addr` 在只有单值输入时直接调用内部解析；面对多条 X-Forwarded-For 头时，先把头链表反转，使最后出现的头最先检查（也即最靠近当前代理的那条），遍历时对每条头调用内部函数。非递归模式检查第一条后立即停止；递归模式下若已找到地址（`found=1`）而下一次解析返回 `NGX_DECLINED`，则返回 `NGX_DONE` 并停止；若返回非 `NGX_OK` 也停止，否则继续下一条头并置 `found=1`。遍历结束后再把头链反转恢复原顺序，避免修改请求本身；这解释了为何该函数能在不破坏原始头顺序的情况下按“从右向左”处理 XFF。

### 18. CIDR 命中、右侧取址与递归停止
原文件 `src/http/ngx_http_core_module.c` L2842-2883：
```c
ngx_http_get_forwarded_addr_internal(ngx_http_request_t *r, ngx_addr_t *addr,
    u_char *xff, size_t xfflen, ngx_array_t *proxies, int recursive)
{
    u_char      *p;
    ngx_addr_t   paddr;
    ngx_uint_t   found;

    found = 0;

    do {

        if (ngx_cidr_match(addr->sockaddr, proxies) != NGX_OK) {
            return found ? NGX_DONE : NGX_DECLINED;
        }

        for (p = xff + xfflen - 1; p > xff; p--, xfflen--) {
            if (*p != ' ' && *p != ',') {
                break;
            }
        }

        for ( /* void */ ; p > xff; p--) {
            if (*p == ' ' || *p == ',') {
                p++;
                break;
            }
        }

        if (ngx_parse_addr_port(r->pool, &paddr, p, xfflen - (p - xff))
            != NGX_OK)
        {
            return found ? NGX_DONE : NGX_DECLINED;
        }

        *addr = paddr;
        found = 1;
        xfflen = p - 1 - xff;

    } while (recursive && p > xff);

    return NGX_OK;
}
```

内部函数循环开始时先用 `ngx_cidr_match` 检查当前地址是否属于受信代理 CIDR；不命中则返回 `NGX_DONE`（若之前已取到地址）或 `NGX_DECLINED`。命中后从 XFF 值末尾跳过空格与逗号，再向左找到最后一个分隔符，截取最右侧地址片段并调用 `ngx_parse_addr_port` 解析；解析失败同样停止。成功时把当前地址替换为该片段地址、置 `found=1`，并把剩余 XFF 长度截到该片段之前；若递归为真且前面还有内容则继续循环。默认 `real_ip_recursive` 为关闭，因此通常只取最右侧一个地址片段，配置递归前必须确认每一跳都可信。

### 19. PROXY protocol v1 读取与 CRLF 校验
原文件 `src/core/ngx_proxy_protocol.c` L100-175：
```c
ngx_proxy_protocol_read(ngx_connection_t *c, u_char *buf, u_char *last)
{
    size_t                 len;
    u_char                *p;
    ngx_proxy_protocol_t  *pp;

    static const u_char signature[] = "\r\n\r\n\0\r\nQUIT\n";

    p = buf;
    len = last - buf;

    if (len >= sizeof(ngx_proxy_protocol_header_t)
        && ngx_memcmp(p, signature, sizeof(signature) - 1) == 0)
    {
        return ngx_proxy_protocol_v2_read(c, buf, last);
    }

    if (len < 8 || ngx_strncmp(p, "PROXY ", 6) != 0) {
        goto invalid;
    }

    p += 6;
    len -= 6;

    if (len >= 7 && ngx_strncmp(p, "UNKNOWN", 7) == 0) {
        ngx_log_debug0(NGX_LOG_DEBUG_CORE, c->log, 0,
                       "PROXY protocol unknown protocol");
        p += 7;
        goto skip;
    }

    if (len < 5 || ngx_strncmp(p, "TCP", 3) != 0
        || (p[3] != '4' && p[3] != '6') || p[4] != ' ')
    {
        goto invalid;
    }

    p += 5;

    pp = ngx_pcalloc(c->pool, sizeof(ngx_proxy_protocol_t));
    if (pp == NULL) {
        return NULL;
    }

    p = ngx_proxy_protocol_read_addr(c, p, last, &pp->src_addr);
    if (p == NULL) {
        goto invalid;
    }

    p = ngx_proxy_protocol_read_addr(c, p, last, &pp->dst_addr);
    if (p == NULL) {
        goto invalid;
    }

    p = ngx_proxy_protocol_read_port(p, last, &pp->src_port, ' ');
    if (p == NULL) {
        goto invalid;
    }

    p = ngx_proxy_protocol_read_port(p, last, &pp->dst_port, CR);
    if (p == NULL) {
        goto invalid;
    }

    if (p == last) {
        goto invalid;
    }

    if (*p++ != LF) {
        goto invalid;
    }

    ngx_log_debug4(NGX_LOG_DEBUG_CORE, c->log, 0,
                   "PROXY protocol src: %V %d, dst: %V %d",
                   &pp->src_addr, pp->src_port, &pp->dst_addr, pp->dst_port);

```

`ngx_proxy_protocol_read` 先比较 12 字节 v2 魔数，长度足够且匹配则转入 v2 解析；否则要求至少 8 字节且以 `PROXY ` 开头，允许 `UNKNOWN` 后跳过协议细节；其余必须是 `TCP4` 或 `TCP6` 加空格。随后依次读取源地址、目的地址、源端口、目的端口，要求端口后恰为 CR，再要求下一字节为 LF，否则返回失败。解析结果保存在连接的 `proxy_protocol` 对象中，后续可被 `realip` 或 `$proxy_protocol_addr` 使用；若监听配置未启用 PROXY protocol，连接首部不会被当作该协议解析。

### 20. FastCGI 参数样例与转发变量
原文件 `conf/fastcgi_params` L1-25：
```nginx

fastcgi_param  QUERY_STRING       $query_string;
fastcgi_param  REQUEST_METHOD     $request_method;
fastcgi_param  CONTENT_TYPE       $content_type;
fastcgi_param  CONTENT_LENGTH     $content_length;

fastcgi_param  SCRIPT_NAME        $fastcgi_script_name;
fastcgi_param  REQUEST_URI        $request_uri;
fastcgi_param  DOCUMENT_URI       $document_uri;
fastcgi_param  DOCUMENT_ROOT      $document_root;
fastcgi_param  SERVER_PROTOCOL    $server_protocol;
fastcgi_param  REQUEST_SCHEME     $scheme;
fastcgi_param  HTTPS              $https if_not_empty;

fastcgi_param  GATEWAY_INTERFACE  CGI/1.1;
fastcgi_param  SERVER_SOFTWARE    nginx/$nginx_version;

fastcgi_param  REMOTE_ADDR        $remote_addr;
fastcgi_param  REMOTE_PORT        $remote_port;
fastcgi_param  SERVER_ADDR        $server_addr;
fastcgi_param  SERVER_PORT        $server_port;
fastcgi_param  SERVER_NAME        $server_name;

# PHP only, required if PHP was built with --enable-force-cgi-redirect
fastcgi_param  REDIRECT_STATUS    200;
```

归档的 `conf/fastcgi_params` 把 `QUERY_STRING`、`REQUEST_METHOD`、`CONTENT_TYPE`、`CONTENT_LENGTH`、`SCRIPT_NAME`、`REQUEST_URI`、`DOCUMENT_URI`、`DOCUMENT_ROOT`、`SERVER_PROTOCOL`、`REQUEST_SCHEME`、`HTTPS`、`GATEWAY_INTERFACE`、`SERVER_SOFTWARE`、`REMOTE_ADDR`、`REMOTE_PORT`、`SERVER_ADDR`、`SERVER_PORT`、`SERVER_NAME` 与 `REDIRECT_STATUS` 映射为 FastCGI 参数。这里同时出现 `$request_uri` 与 `$document_uri`，说明后端可同时获得原始目标与规范化后路径；`REMOTE_ADDR` 取当前 `$remote_addr`，因此 realip 是否启用会直接影响后端看到的来源地址。该文件只定义参数映射，不定义信任策略或头清洗规则。

## 静态观察与未执行声明

本篇 20 处节选覆盖 proxy 默认头与请求构造、头脚本空值跳过、客户端头透传、XFF 追加、`proxy_set_header` 合并、upstream 初始化与重试/轮询、`X-Accel-Redirect`、响应头处理、realip 地址改写、XFF 递归解析、PROXY protocol v1 读取与 FastCGI 参数样例。所有结论均来自固定提交源码与配置样例的静态阅读，未安装、未编译、未启动或执行 Nginx，未运行任何代理、上游、转发头或真实 IP 测试，未执行、未实测。
