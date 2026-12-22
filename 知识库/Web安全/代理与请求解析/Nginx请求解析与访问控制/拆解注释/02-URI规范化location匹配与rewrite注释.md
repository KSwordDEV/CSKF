# 拆解注释 02：URI 规范化、location 匹配与 rewrite

本篇围绕 Nginx `release-1.30.9`（解引用提交 `21dca23bb2faa1addffc4ba9b8fa0ff0e41f0a25`）的 URI 复杂解析、点段与百分号处理、location 查找、`internal` 拦截、rewrite/return 与内部重定向循环保护，节选 20 处上游源码逐段说明。所有行号均对应固定提交的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Nginx，未运行任何 URI、location、重写或跳转测试，结论未执行、未实测。

## 一、URI 规范化状态机

### 1. 复杂 URI 解析入口与空路径补斜杠
原文件 `src/http/ngx_http_parse.c` L1286-1320：
```c
ngx_http_parse_complex_uri(ngx_http_request_t *r, ngx_uint_t merge_slashes)
{
    u_char  c, ch, decoded, *p, *u;
    enum {
        sw_usual = 0,
        sw_slash,
        sw_dot,
        sw_dot_dot,
        sw_quoted,
        sw_quoted_second
    } state, quoted_state;

#if (NGX_SUPPRESS_WARN)
    decoded = '\0';
    quoted_state = sw_usual;
#endif

    state = sw_usual;
    p = r->uri_start;
    u = r->uri.data;
    r->uri_ext = NULL;
    r->args_start = NULL;

    if (r->empty_path_in_uri) {
        *u++ = '/';
    }

    ch = *p++;

    while (p <= r->uri_end) {

        /*
         * we use "ch = *p++" inside the cycle, but this operation is safe,
         * because after the URI there is always at least one character:
         * the line feed
```

`ngx_http_parse_complex_uri` 从 `r->uri_start` 读取原始目标、向 `r->uri.data` 写出规范化结果，状态机包含普通、斜杠、单点、双点、百分号首字节与百分号次字节六种状态。若请求标记 `empty_path_in_uri`（例如绝对 URI 缺少路径），先把结果缓冲写入一个 `/`；循环条件允许读取到 `uri_end` 之后的一个字节，因为源码保证 URI 后至少还有换行字符。这个入口只接收已被上层判定为复杂、含转义或需要补全路径的 URI，简单路径不会进入该状态机。

### 2. 斜杠折叠与路径元字符分流
原文件 `src/http/ngx_http_parse.c` L1397-1435：
```c
        case sw_slash:

            if (usual[ch >> 5] & (1U << (ch & 0x1f))) {
                state = sw_usual;
                *u++ = ch;
                ch = *p++;
                break;
            }

            switch (ch) {
#if (NGX_WIN32)
            case '\\':
                break;
#endif
            case '/':
                if (!merge_slashes) {
                    *u++ = ch;
                }
                break;
            case '.':
                state = sw_dot;
                *u++ = ch;
                break;
            case '%':
                quoted_state = state;
                state = sw_quoted;
                break;
            case '?':
                r->args_start = p;
                goto args;
            case '#':
                goto done;
            case '+':
                r->plus_in_uri = 1;
                /* fall through */
            default:
                state = sw_usual;
                *u++ = ch;
                break;
```

`sw_slash` 在普通字符出现时回到 `sw_usual` 并原样追加；遇到 `%` 记录 `quoted_state` 后进入百分号解析；遇到 `?` 把当前位置后设为 `args_start` 并转到参数处理；遇到 `#` 结束路径；遇到 `.` 进入 `sw_dot` 并先把点写入结果；遇到 `\` 仅在 Win32 分支作为分隔符处理。连续斜杠在 `merge_slashes` 为真时被丢弃，为假时才追加，因此 `merge_slashes` 直接改变输出缓冲中的路径形态，而不是在匹配阶段再修正。

### 3. 单点段删除
原文件 `src/http/ngx_http_parse.c` L1441-1483：
```c
        case sw_dot:

            if (usual[ch >> 5] & (1U << (ch & 0x1f))) {
                state = sw_usual;
                *u++ = ch;
                ch = *p++;
                break;
            }

            switch (ch) {
#if (NGX_WIN32)
            case '\\':
#endif
            case '/':
                state = sw_slash;
                u--;
                break;
            case '.':
                state = sw_dot_dot;
                *u++ = ch;
                break;
            case '%':
                quoted_state = state;
                state = sw_quoted;
                break;
            case '?':
                u--;
                r->args_start = p;
                goto args;
            case '#':
                u--;
                goto done;
            case '+':
                r->plus_in_uri = 1;
                /* fall through */
            default:
                state = sw_usual;
                *u++ = ch;
                break;
            }

            ch = *p++;
            break;
```

`sw_dot` 遇到普通字符时退回普通状态并追加该字符，因此 `/a.b` 中的点会保留；遇到 `/` 或 Win32 反斜杠时，先把刚写入的点回退掉，再转入 `sw_slash`，实现 `/./` 的删除；遇到第二个点进入 `sw_dot_dot` 并追加第二个点；遇到 `?`/`#` 时同样回退点并结束路径或转入参数。这样 `.` 只有在构成完整点段时才会被删除，作为文件名一部分的点不会被误删。

### 4. 双点段回退与越界拒绝
原文件 `src/http/ngx_http_parse.c` L1485-1520：
```c
        case sw_dot_dot:

            if (usual[ch >> 5] & (1U << (ch & 0x1f))) {
                state = sw_usual;
                *u++ = ch;
                ch = *p++;
                break;
            }

            switch (ch) {
#if (NGX_WIN32)
            case '\\':
#endif
            case '/':
            case '?':
            case '#':
                u -= 4;
                for ( ;; ) {
                    if (u < r->uri.data) {
                        return NGX_HTTP_PARSE_INVALID_REQUEST;
                    }
                    if (*u == '/') {
                        u++;
                        break;
                    }
                    u--;
                }
                if (ch == '?') {
                    r->args_start = p;
                    goto args;
                }
                if (ch == '#') {
                    goto done;
                }
                state = sw_slash;
                break;
```

`sw_dot_dot` 遇到 `/`、`?`、`#` 或 Win32 反斜杠时确认双点段结束，先把输出指针回退 4 个字节，再不断向左寻找前一个 `/`；若回退越过 `r->uri.data` 起点，返回非法请求。找到斜杠后指针停在斜杠后一位，若当前是 `?` 则记录参数起点并跳转参数处理，若为 `#` 则结束路径，否则进入 `sw_slash` 继续处理后续字符。这个算法使 `/a/../b` 归并为 `/b`，而 `/../b` 因越界被拒绝为 400。

### 5. 百分号解码与特殊字符的二次处理
原文件 `src/http/ngx_http_parse.c` L1537-1594：
```c
        case sw_quoted:
            r->quoted_uri = 1;

            if (ch >= '0' && ch <= '9') {
                decoded = (u_char) (ch - '0');
                state = sw_quoted_second;
                ch = *p++;
                break;
            }

            c = (u_char) (ch | 0x20);
            if (c >= 'a' && c <= 'f') {
                decoded = (u_char) (c - 'a' + 10);
                state = sw_quoted_second;
                ch = *p++;
                break;
            }

            return NGX_HTTP_PARSE_INVALID_REQUEST;

        case sw_quoted_second:
            if (ch >= '0' && ch <= '9') {
                ch = (u_char) ((decoded << 4) + (ch - '0'));

                if (ch == '%' || ch == '#') {
                    state = sw_usual;
                    *u++ = ch;
                    ch = *p++;
                    break;

                } else if (ch == '\0') {
                    return NGX_HTTP_PARSE_INVALID_REQUEST;
                }

                state = quoted_state;
                break;
            }

            c = (u_char) (ch | 0x20);
            if (c >= 'a' && c <= 'f') {
                ch = (u_char) ((decoded << 4) + (c - 'a') + 10);

                if (ch == '?') {
                    state = sw_usual;
                    *u++ = ch;
                    ch = *p++;
                    break;

                } else if (ch == '+') {
                    r->plus_in_uri = 1;
                }

                state = quoted_state;
                break;
            }

            return NGX_HTTP_PARSE_INVALID_REQUEST;
        }
```

`sw_quoted` 要求百分号后第一位是十六进制数字，否则直接返回非法请求；`sw_quoted_second` 解出完整字节，若结果是 `%` 或 `#` 则直接写入结果并回到普通状态，若是 NUL 则拒绝；若是 `?` 则在写回后回到普通状态并继续读取下一字节；解码结果若为 `+` 会置 `plus_in_uri`，其余字节回到 `quoted_state` 并在下一轮状态机中按普通字符规则处理。由此 `%2e`、`%2f` 解码后仍会被点段与斜杠逻辑处理，`%25` 与 `%23` 则作为字面 `%`/`#` 保留，编码不会绕过规范化。

### 6. 末尾点段、未完成转义与参数截断
原文件 `src/http/ngx_http_parse.c` L1601-1657：
```c
    if (state == sw_dot) {
        u--;

    } else if (state == sw_dot_dot) {
        u -= 4;

        for ( ;; ) {
            if (u < r->uri.data) {
                return NGX_HTTP_PARSE_INVALID_REQUEST;
            }

            if (*u == '/') {
                u++;
                break;
            }

            u--;
        }
    }

done:

    r->uri.len = u - r->uri.data;

    if (r->uri_ext) {
        r->exten.len = u - r->uri_ext;
        r->exten.data = r->uri_ext;
    }

    r->uri_ext = NULL;

    return NGX_OK;

args:

    while (p < r->uri_end) {
        if (*p++ != '#') {
            continue;
        }

        r->args.len = p - 1 - r->args_start;
        r->args.data = r->args_start;
        r->args_start = NULL;

        break;
    }

    r->uri.len = u - r->uri.data;

    if (r->uri_ext) {
        r->exten.len = u - r->uri_ext;
        r->exten.data = r->uri_ext;
    }

    r->uri_ext = NULL;

    return NGX_OK;
```

循环结束后若状态仍为 `sw_quoted` 或 `sw_quoted_second`，说明百分号转义不完整，返回非法请求；若以单点结尾，回退一个点；若以双点结尾，回退 4 字节并向前寻找斜杠，越界则返回非法请求。`done` 处写回 `uri.len` 与扩展名信息；`args` 标签在参数区扫描 `#`，找到时把 `#` 之前的范围设为参数并丢弃 `#` 之后内容。因此查询串中的片段标识不会进入 `r->args`，路径与参数的长度切分均以该状态机结果为准。

### 7. unsafe URI 的前缀与 `/../` 检查
原文件 `src/http/ngx_http_parse.c` L1880-1936：
```c
ngx_http_parse_unsafe_uri(ngx_http_request_t *r, ngx_str_t *uri,
    ngx_str_t *args, ngx_uint_t *flags)
{
    u_char      ch, *p, *src, *dst;
    size_t      len;
    ngx_uint_t  quoted;

    len = uri->len;
    p = uri->data;
    quoted = 0;

    if (len == 0 || p[0] == '?') {
        goto unsafe;
    }

    if (p[0] == '.' && len > 1 && p[1] == '.'
        && (len == 2 || ngx_path_separator(p[2])))
    {
        goto unsafe;
    }

    for ( /* void */ ; len; len--) {

        ch = *p++;

        if (ch == '%') {
            quoted = 1;
            continue;
        }

        if (usual[ch >> 5] & (1U << (ch & 0x1f))) {
            continue;
        }

        if (ch == '?') {
            args->len = len - 1;
            args->data = p;
            uri->len -= len;

            break;
        }

        if (ch == '\0') {
            goto unsafe;
        }

        if (ngx_path_separator(ch) && len > 2) {

            /* detect "/../" and "/.." */

            if (p[0] == '.' && p[1] == '.'
                && (len == 3 || ngx_path_separator(p[2])))
            {
                goto unsafe;
            }
        }
    }
```

`ngx_http_parse_unsafe_uri` 拒绝空 URI 与以 `?` 开头的目标，拒绝以 `..` 或 `../` 开头的路径；随后逐字节扫描，遇到 `%` 只记录 `quoted` 标志，遇到 `?` 在此切分参数并结束路径扫描，遇到 NUL 判为不安全，遇到路径分隔符且后面紧跟 `..` 且再后是结尾或分隔符时判为不安全。普通字符通过 `usual[]` 位图快速跳过。该函数用于内部重定向、错误页与上游重定向头等非原始请求行入口，重点是阻止危险的相对上跳与空字节。

### 8. 百分号解码后的二次检查与不安全日志
原文件 `src/http/ngx_http_parse.c` L1938-1997：
```c
    if (quoted) {
        ngx_log_debug1(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                       "escaped URI: \"%V\"", uri);

        src = uri->data;

        dst = ngx_pnalloc(r->pool, uri->len);
        if (dst == NULL) {
            return NGX_ERROR;
        }

        uri->data = dst;

        ngx_unescape_uri(&dst, &src, uri->len, 0);

        uri->len = dst - uri->data;

        ngx_log_debug1(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                       "unescaped URI: \"%V\"", uri);

        len = uri->len;
        p = uri->data;

        if (p[0] == '.' && len > 1 && p[1] == '.'
            && (len == 2 || ngx_path_separator(p[2])))
        {
            goto unsafe;
        }

        for ( /* void */ ; len; len--) {

            ch = *p++;

            if (ch == '\0') {
                goto unsafe;
            }

            if (ngx_path_separator(ch) && len > 2) {

                /* detect "/../" and "/.." */

                if (p[0] == '.' && p[1] == '.'
                    && (len == 3 || ngx_path_separator(p[2])))
                {
                    goto unsafe;
                }
            }
        }
    }

    return NGX_OK;

unsafe:

    if (*flags & NGX_HTTP_LOG_UNSAFE) {
        ngx_log_error(NGX_LOG_ERR, r->connection->log, 0,
                      "unsafe URI \"%V\" was detected", uri);
    }

    return NGX_ERROR;
```

若扫描中出现过 `%`，函数在请求池分配新缓冲并调用 `ngx_unescape_uri` 解码，随后用解码结果再检查一次：若以 `..` 开头且为末尾或后接分隔符则判为不安全；遍历中若出现 NUL 或 `/../` 形态同样判为不安全。失败路径在调用者传入 `NGX_HTTP_LOG_UNSAFE` 标志时记录 `unsafe URI "..." was detected` 并返回错误。这里没有做完整的路径规范化或 `alias` 映射检查，安全效果依赖调用点与后续路径拼接。

## 二、location 匹配与 internal

### 9. find config：internal 拒绝与请求体长度预检
原文件 `src/http/ngx_http_core_module.c` L970-1019：
```c
ngx_http_core_find_config_phase(ngx_http_request_t *r,
    ngx_http_phase_handler_t *ph)
{
    u_char                    *p;
    size_t                     len;
    ngx_int_t                  rc;
    ngx_http_core_loc_conf_t  *clcf;

    r->content_handler = NULL;
    r->uri_changed = 0;

    rc = ngx_http_core_find_location(r);

    if (rc == NGX_ERROR) {
        ngx_http_finalize_request(r, NGX_HTTP_INTERNAL_SERVER_ERROR);
        return NGX_OK;
    }

    clcf = ngx_http_get_module_loc_conf(r, ngx_http_core_module);

    if (!r->internal && clcf->internal) {
        ngx_http_finalize_request(r, NGX_HTTP_NOT_FOUND);
        return NGX_OK;
    }

    ngx_log_debug2(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                   "using configuration \"%s%V\"",
                   (clcf->noname ? "*" : (clcf->exact_match ? "=" : "")),
                   &clcf->name);

    ngx_http_update_location_config(r);

    ngx_log_debug2(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                   "http cl:%O max:%O",
                   r->headers_in.content_length_n, clcf->client_max_body_size);

    if (r->headers_in.content_length_n != -1
        && !r->discard_body
        && clcf->client_max_body_size
        && clcf->client_max_body_size < r->headers_in.content_length_n)
    {
        ngx_log_error(NGX_LOG_ERR, r->connection->log, 0,
                      "client intended to send too large body: %O bytes",
                      r->headers_in.content_length_n);

        r->expect_tested = 1;
        (void) ngx_http_discard_request_body(r);
        ngx_http_finalize_request(r, NGX_HTTP_REQUEST_ENTITY_TOO_LARGE);
        return NGX_OK;
    }
```

`ngx_http_core_find_config_phase` 清空内容处理器与 `uri_changed`，调用 `ngx_http_core_find_location` 选择 location；查找出错返回 500。取得当前配置后，若请求不是内部请求而 location 配置了 `internal`，立即以 404 结束；否则更新 location 配置，并在 `Content-Length` 非负、未丢弃请求体、`client_max_body_size` 非 0 且小于请求长度时记录 `client intended to send too large body`、尝试丢弃请求体并返回 413。该阶段位于 rewrite 与 access 之前，因此 `internal` 对外部请求的拒绝早于访问控制与内容处理。

### 10. 自动重定向 301 的 Location 构造
原文件 `src/http/ngx_http_core_module.c` L1021-1057：
```c
    if (rc == NGX_DONE) {
        ngx_http_clear_location(r);

        r->headers_out.location = ngx_list_push(&r->headers_out.headers);
        if (r->headers_out.location == NULL) {
            ngx_http_finalize_request(r, NGX_HTTP_INTERNAL_SERVER_ERROR);
            return NGX_OK;
        }

        r->headers_out.location->hash = 1;
        r->headers_out.location->next = NULL;
        ngx_str_set(&r->headers_out.location->key, "Location");

        if (r->args.len == 0) {
            r->headers_out.location->value = clcf->escaped_name;

        } else {
            len = clcf->escaped_name.len + 1 + r->args.len;
            p = ngx_pnalloc(r->pool, len);

            if (p == NULL) {
                ngx_http_clear_location(r);
                ngx_http_finalize_request(r, NGX_HTTP_INTERNAL_SERVER_ERROR);
                return NGX_OK;
            }

            r->headers_out.location->value.len = len;
            r->headers_out.location->value.data = p;

            p = ngx_cpymem(p, clcf->escaped_name.data, clcf->escaped_name.len);
            *p++ = '?';
            ngx_memcpy(p, r->args.data, r->args.len);
        }

        ngx_http_finalize_request(r, NGX_HTTP_MOVED_PERMANENTLY);
        return NGX_OK;
    }
```

当静态 location 查找返回 `NGX_DONE`（请求 URI 比带斜杠的 location 恰好少一个结尾斜杠，且节点带自动重定向标记）时，本阶段清除旧 Location、分配新的响应头并设置键为 `Location`。若请求没有参数，Location 直接使用已转义的 `clcf->escaped_name`；有参数时分配足够长度，拼接 `escaped_name + ? + args`。最后以 `301 Moved Permanently` 结束请求。参数被原样追加，不再做第二次转义，因此 Location 的形态取决于 `escaped_name` 与参数处理结果。

### 11. post rewrite 的 URI 变化与循环截断
原文件 `src/http/ngx_http_core_module.c` L1065-1105：
```c
ngx_http_core_post_rewrite_phase(ngx_http_request_t *r,
    ngx_http_phase_handler_t *ph)
{
    ngx_http_core_srv_conf_t  *cscf;

    ngx_log_debug1(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                   "post rewrite phase: %ui", r->phase_handler);

    if (!r->uri_changed) {
        r->phase_handler++;
        return NGX_AGAIN;
    }

    ngx_log_debug1(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                   "uri changes: %d", r->uri_changes);

    /*
     * gcc before 3.3 compiles the broken code for
     *     if (r->uri_changes-- == 0)
     * if the r->uri_changes is defined as
     *     unsigned  uri_changes:4
     */

    r->uri_changes--;

    if (r->uri_changes == 0) {
        ngx_log_error(NGX_LOG_ERR, r->connection->log, 0,
                      "rewrite or internal redirection cycle "
                      "while processing \"%V\"", &r->uri);

        ngx_http_finalize_request(r, NGX_HTTP_INTERNAL_SERVER_ERROR);
        return NGX_OK;
    }

    r->phase_handler = ph->next;

    cscf = ngx_http_get_module_srv_conf(r, ngx_http_core_module);
    r->loc_conf = cscf->ctx->loc_conf;

    return NGX_AGAIN;
}
```

`ngx_http_core_post_rewrite_phase` 检查 `r->uri_changed`：若未变化则直接进入下一阶段；若变化则递减 `uri_changes`，归零时记录 `rewrite or internal redirection cycle while processing "..."` 并返回 500。未归零时把阶段处理器重置到 `ph->next`，并把当前 location 配置恢复为 server 级默认，以便重新执行 location 查找。源码注释说明这里刻意避免依赖无符号位域后减的写法，保证循环计数判定稳定。

### 12. 静态 location 树查找与正则顺序
原文件 `src/http/ngx_http_core_module.c` L1417-1483：
```c
ngx_http_core_find_location(ngx_http_request_t *r)
{
    ngx_int_t                  rc;
    ngx_http_core_loc_conf_t  *pclcf;
#if (NGX_PCRE)
    ngx_int_t                  n;
    ngx_uint_t                 noregex;
    ngx_http_core_loc_conf_t  *clcf, **clcfp;

    noregex = 0;
#endif

    pclcf = ngx_http_get_module_loc_conf(r, ngx_http_core_module);

    rc = ngx_http_core_find_static_location(r, pclcf->static_locations);

    if (rc == NGX_AGAIN) {

#if (NGX_PCRE)
        clcf = ngx_http_get_module_loc_conf(r, ngx_http_core_module);

        noregex = clcf->noregex;
#endif

        /* look up nested locations */

        rc = ngx_http_core_find_location(r);
    }

    if (rc == NGX_OK || rc == NGX_DONE) {
        return rc;
    }

    /* rc == NGX_DECLINED or rc == NGX_AGAIN in nested location */

#if (NGX_PCRE)

    if (noregex == 0 && pclcf->regex_locations) {

        for (clcfp = pclcf->regex_locations; *clcfp; clcfp++) {

            ngx_log_debug1(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                           "test location: ~ \"%V\"", &(*clcfp)->name);

            n = ngx_http_regex_exec(r, (*clcfp)->regex, &r->uri);

            if (n == NGX_OK) {
                r->loc_conf = (*clcfp)->loc_conf;

                /* look up nested locations */

                rc = ngx_http_core_find_location(r);

                return (rc == NGX_ERROR) ? rc : NGX_OK;
            }

            if (n == NGX_DECLINED) {
                continue;
            }

            return NGX_ERROR;
        }
    }
#endif

    return rc;
}
```

`ngx_http_core_find_location` 先调用静态 location 树查找；若返回 `NGX_AGAIN`（命中包含前缀），记录 `noregex` 标志并递归查找嵌套 location；若返回 `NGX_OK`（精确精确命中）或 `NGX_DONE`（自动重定向）则直接返回。只有在静态查找未得到精确命中且未被 `^~` 抑制时，才按配置顺序遍历同层正则 location：首个匹配项设置 `loc_conf` 并继续查找其嵌套 location，匹配失败则继续，正则执行报错则返回错误。正则的“首个命中即停止”与静态前缀的“最长匹配”是两种不同优先级规则。

### 13. 静态 location 树的前缀、精确、自动重定向语义
原文件 `src/http/ngx_http_core_module.c` L1494-1570：
```c
ngx_http_core_find_static_location(ngx_http_request_t *r,
    ngx_http_location_tree_node_t *node)
{
    u_char     *uri;
    size_t      len, n;
    ngx_int_t   rc, rv;

    len = r->uri.len;
    uri = r->uri.data;

    rv = NGX_DECLINED;

    for ( ;; ) {

        if (node == NULL) {
            return rv;
        }

        ngx_log_debug2(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                       "test location: \"%*s\"",
                       (size_t) node->len, node->name);

        n = (len <= (size_t) node->len) ? len : node->len;

        rc = ngx_filename_cmp(uri, node->name, n);

        if (rc != 0) {
            node = (rc < 0) ? node->left : node->right;

            continue;
        }

        if (len > (size_t) node->len) {

            if (node->inclusive) {

                r->loc_conf = node->inclusive->loc_conf;
                rv = NGX_AGAIN;

                node = node->tree;
                uri += n;
                len -= n;

                continue;
            }

            /* exact only */

            node = node->right;

            continue;
        }

        if (len == (size_t) node->len) {

            if (node->exact) {
                r->loc_conf = node->exact->loc_conf;
                return NGX_OK;

            } else {
                r->loc_conf = node->inclusive->loc_conf;
                return NGX_AGAIN;
            }
        }

        /* len < node->len */

        if (len + 1 == (size_t) node->len && node->auto_redirect) {

            r->loc_conf = (node->exact) ? node->exact->loc_conf:
                                          node->inclusive->loc_conf;
            rv = NGX_DONE;
        }

        node = node->left;
    }
}
```

`ngx_http_core_find_static_location` 用基数树按最长公共前缀下降；请求长度大于节点长度且节点是包含型时，保存该节点配置并沿子树继续寻找更长匹配。请求长度等于节点长度时，若存在精确节点则返回 `NGX_OK`，否则保存包含节点并返回 `NGX_AGAIN`。请求比节点少一个字符且节点标记自动重定向时，返回 `NGX_DONE` 并记录对应配置；普通前缀节点不会匹配比自身更短的 URI。返回的四种状态分别对应精确、自动重定向、包含匹配和未匹配，驱动上层递归与正则阶段。

### 14. 内部重定向的重置与计数
原文件 `src/http/ngx_http_core_module.c` L2565-2616：
```c
ngx_http_internal_redirect(ngx_http_request_t *r,
    ngx_str_t *uri, ngx_str_t *args)
{
    ngx_http_core_srv_conf_t  *cscf;

    r->uri_changes--;

    if (r->uri_changes == 0) {
        ngx_log_error(NGX_LOG_ERR, r->connection->log, 0,
                      "rewrite or internal redirection cycle "
                      "while internally redirecting to \"%V\"", uri);

        r->main->count++;
        ngx_http_finalize_request(r, NGX_HTTP_INTERNAL_SERVER_ERROR);
        return NGX_DONE;
    }

    r->uri = *uri;

    if (args) {
        r->args = *args;

    } else {
        ngx_str_null(&r->args);
    }

    ngx_log_debug2(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                   "internal redirect: \"%V?%V\"", uri, &r->args);

    ngx_http_set_exten(r);

    /* clear the modules contexts */
    ngx_memzero(r->ctx, sizeof(void *) * ngx_http_max_module);

    cscf = ngx_http_get_module_srv_conf(r, ngx_http_core_module);
    r->loc_conf = cscf->ctx->loc_conf;

    ngx_http_update_location_config(r);

#if (NGX_HTTP_CACHE)
    r->cache = NULL;
#endif

    r->internal = 1;
    r->valid_unparsed_uri = 0;
    r->add_uri_to_alias = 0;
    r->main->count++;

    ngx_http_handler(r);

    return NGX_DONE;
}
```

`ngx_http_internal_redirect` 首先递减 `uri_changes`，归零时记录 `rewrite or internal redirection cycle` 并以 500 结束；否则替换 `r->uri`、按参数指针替换或清空 `r->args`，更新扩展名、清空所有模块请求上下文、恢复默认 location 配置。随后置 `r->internal=1`、清除 `valid_unparsed_uri` 与 `add_uri_to_alias`、递增主请求引用计数并调用 `ngx_http_handler` 重新进入阶段链。内部请求从 server rewrite 阶段重新开始，不重新读取客户端请求行。

### 15. 命名 location 的线性查找与内部进入
原文件 `src/http/ngx_http_core_module.c` L2620-2692：
```c
ngx_http_named_location(ngx_http_request_t *r, ngx_str_t *name)
{
    ngx_http_core_srv_conf_t    *cscf;
    ngx_http_core_loc_conf_t   **clcfp;
    ngx_http_core_main_conf_t   *cmcf;

    r->main->count++;
    r->uri_changes--;

    if (r->uri_changes == 0) {
        ngx_log_error(NGX_LOG_ERR, r->connection->log, 0,
                      "rewrite or internal redirection cycle "
                      "while redirect to named location \"%V\"", name);

        ngx_http_finalize_request(r, NGX_HTTP_INTERNAL_SERVER_ERROR);
        return NGX_DONE;
    }

    if (r->uri.len == 0) {
        ngx_log_error(NGX_LOG_ERR, r->connection->log, 0,
                      "empty URI in redirect to named location \"%V\"", name);

        ngx_http_finalize_request(r, NGX_HTTP_INTERNAL_SERVER_ERROR);
        return NGX_DONE;
    }

    cscf = ngx_http_get_module_srv_conf(r, ngx_http_core_module);

    if (cscf->named_locations) {

        for (clcfp = cscf->named_locations; *clcfp; clcfp++) {

            ngx_log_debug1(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                           "test location: \"%V\"", &(*clcfp)->name);

            if (name->len != (*clcfp)->name.len
                || ngx_strncmp(name->data, (*clcfp)->name.data, name->len) != 0)
            {
                continue;
            }

            ngx_log_debug3(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                           "using location: %V \"%V?%V\"",
                           name, &r->uri, &r->args);

            r->internal = 1;
            r->content_handler = NULL;
            r->uri_changed = 0;
            r->loc_conf = (*clcfp)->loc_conf;

            /* clear the modules contexts */
            ngx_memzero(r->ctx, sizeof(void *) * ngx_http_max_module);

            ngx_http_update_location_config(r);

            cmcf = ngx_http_get_module_main_conf(r, ngx_http_core_module);

            r->phase_handler = cmcf->phase_engine.location_rewrite_index;

            r->write_event_handler = ngx_http_core_run_phases;
            ngx_http_core_run_phases(r);

            return NGX_DONE;
        }
    }

    ngx_log_error(NGX_LOG_ERR, r->connection->log, 0,
                  "could not find named location \"%V\"", name);

    ngx_http_finalize_request(r, NGX_HTTP_INTERNAL_SERVER_ERROR);

    return NGX_DONE;
}
```

`ngx_http_named_location` 同样先递减 `uri_changes` 并拒绝空 URI；它在 server 的命名 location 数组里线性比较名称长度与字节，命中后设置 `r->internal=1`、清空内容处理器与 `uri_changed`、选择对应 `loc_conf`、清空模块上下文并更新 location 配置。随后把握手处理器设为 `location_rewrite_index` 并立即运行阶段链，最后返回 `NGX_DONE`。未找到时记录 `could not find named location` 并返回 500；命名 location 不参与普通 URI 匹配。

## 三、rewrite、return 与脚本运行时

### 16. rewrite 空替换拒绝
原文件 `src/http/modules/ngx_http_rewrite_module.c` L319-330：
```c
    value = cf->args->elts;

    if (value[2].len == 0) {
        ngx_conf_log_error(NGX_LOG_EMERG, cf, 0, "empty replacement");
        return NGX_CONF_ERROR;
    }

    ngx_memzero(&rc, sizeof(ngx_regex_compile_t));

    rc.pattern = value[1];
    rc.err.len = NGX_MAX_CONF_ERRSTR;
    rc.err.data = errstr;
```

`ngx_http_rewrite` 从指令参数中取正则与替换串；若替换串长度为 0，配置加载阶段直接报 `empty replacement` 并返回失败。随后才初始化正则编译参数并调用 `ngx_http_regex_compile`。把空替换拒绝放在最前面，避免生成一个永远无法构造有效 URI 的脚本代码；该检查属于配置期错误，不会在请求运行时才暴露。

### 17. rewrite 参数、自动重定向与脚本编译
原文件 `src/http/modules/ngx_http_rewrite_module.c` L334-438：
```c
    regex->regex = ngx_http_regex_compile(cf, &rc);
    if (regex->regex == NULL) {
        return NGX_CONF_ERROR;
    }

    regex->code = ngx_http_script_regex_start_code;
    regex->uri = 1;
    regex->name = value[1];

    if (value[2].data[value[2].len - 1] == '?') {

        /* the last "?" drops the original arguments */
        value[2].len--;

    } else {
        regex->add_args = 1;
    }

    last = 0;

    if (ngx_strncmp(value[2].data, "http://", sizeof("http://") - 1) == 0
        || ngx_strncmp(value[2].data, "https://", sizeof("https://") - 1) == 0
        || ngx_strncmp(value[2].data, "$scheme", sizeof("$scheme") - 1) == 0)
    {
        regex->status = NGX_HTTP_MOVED_TEMPORARILY;
        regex->redirect = 1;
        last = 1;
    }

    if (cf->args->nelts == 4) {
        if (ngx_strcmp(value[3].data, "last") == 0) {
            last = 1;

        } else if (ngx_strcmp(value[3].data, "break") == 0) {
            regex->break_cycle = 1;
            last = 1;

        } else if (ngx_strcmp(value[3].data, "redirect") == 0) {
            regex->status = NGX_HTTP_MOVED_TEMPORARILY;
            regex->redirect = 1;
            last = 1;

        } else if (ngx_strcmp(value[3].data, "permanent") == 0) {
            regex->status = NGX_HTTP_MOVED_PERMANENTLY;
            regex->redirect = 1;
            last = 1;

        } else {
            ngx_conf_log_error(NGX_LOG_EMERG, cf, 0,
                               "invalid parameter \"%V\"", &value[3]);
            return NGX_CONF_ERROR;
        }
    }

    ngx_memzero(&sc, sizeof(ngx_http_script_compile_t));

    sc.cf = cf;
    sc.source = &value[2];
    sc.lengths = &regex->lengths;
    sc.values = &lcf->codes;
    sc.variables = ngx_http_script_variables_count(&value[2]);
    sc.main = regex;
    sc.complete_lengths = 1;
    sc.compile_args = !regex->redirect;

    if (ngx_http_script_compile(&sc) != NGX_OK) {
        return NGX_CONF_ERROR;
    }

    regex = sc.main;

    regex->size = sc.size;
    regex->args = sc.args;

    if (sc.variables == 0 && !sc.dup_capture) {
        regex->lengths = NULL;
    }

    regex_end = ngx_http_script_add_code(lcf->codes,
                                      sizeof(ngx_http_script_regex_end_code_t),
                                      &regex);
    if (regex_end == NULL) {
        return NGX_CONF_ERROR;
    }

    regex_end->code = ngx_http_script_regex_end_code;
    regex_end->uri = regex->uri;
    regex_end->args = regex->args;
    regex_end->add_args = regex->add_args;
    regex_end->redirect = regex->redirect;

    if (last) {
        code = ngx_http_script_add_code(lcf->codes, sizeof(uintptr_t), &regex);
        if (code == NULL) {
            return NGX_CONF_ERROR;
        }

        *code = NULL;
    }

    regex->next = (u_char *) lcf->codes->elts + lcf->codes->nelts
                                              - (u_char *) regex;

    return NGX_CONF_OK;
}
```

正则编译成功后，代码设置 `regex_start_code`、`uri=1` 并保存正则名；若替换串以 `?` 结尾则去掉末尾 `?` 且不设置 `add_args`，否则设置 `add_args=1` 以保留原参数。替换串以 `http://`、`https://` 或 `$scheme` 开头时自动标记为 302 重定向；第四个参数 `last`、`break`、`redirect`、`permanent` 分别设置停止、跳过循环或 301/302 标志，非法参数报错。随后把替换串编译为长度计算与取值代码，并在末尾写入结束代码；带 `last`/`break` 的指令额外写入空指针停止码。

### 18. return 指令的状态码与响应文本
原文件 `src/http/modules/ngx_http_rewrite_module.c` L442-510：
```c
ngx_http_rewrite_return(ngx_conf_t *cf, ngx_command_t *cmd, void *conf)
{
    ngx_http_rewrite_loc_conf_t  *lcf = conf;

    u_char                            *p;
    ngx_str_t                         *value, *v;
    ngx_http_script_return_code_t     *ret;
    ngx_http_compile_complex_value_t   ccv;

    ret = ngx_http_script_start_code(cf->pool, &lcf->codes,
                                     sizeof(ngx_http_script_return_code_t));
    if (ret == NULL) {
        return NGX_CONF_ERROR;
    }

    value = cf->args->elts;

    ngx_memzero(ret, sizeof(ngx_http_script_return_code_t));

    ret->code = ngx_http_script_return_code;

    p = value[1].data;

    ret->status = ngx_atoi(p, value[1].len);

    if (ret->status == (uintptr_t) NGX_ERROR) {

        if (cf->args->nelts == 2
            && (ngx_strncmp(p, "http://", sizeof("http://") - 1) == 0
                || ngx_strncmp(p, "https://", sizeof("https://") - 1) == 0
                || ngx_strncmp(p, "$scheme", sizeof("$scheme") - 1) == 0))
        {
            ret->status = NGX_HTTP_MOVED_TEMPORARILY;
            v = &value[1];

        } else {
            ngx_conf_log_error(NGX_LOG_EMERG, cf, 0,
                               "invalid return code \"%V\"", &value[1]);
            return NGX_CONF_ERROR;
        }

    } else {

        if (ret->status > 999) {
            ngx_conf_log_error(NGX_LOG_EMERG, cf, 0,
                               "invalid return code \"%V\"", &value[1]);
            return NGX_CONF_ERROR;
        }

        if (cf->args->nelts == 2) {
            ngx_str_set(&ret->text.value, "");
            return NGX_CONF_OK;
        }

        v = &value[2];
    }

    ngx_memzero(&ccv, sizeof(ngx_http_compile_complex_value_t));

    ccv.cf = cf;
    ccv.value = v;
    ccv.complex_value = &ret->text;

    if (ngx_http_compile_complex_value(&ccv) != NGX_OK) {
        return NGX_CONF_ERROR;
    }

    return NGX_CONF_OK;
}
```

`ngx_http_rewrite_return` 尝试把第一个参数解析为状态码。若不是数字且只有一个参数且以 `http://`、`https://` 或 `$scheme` 开头，则按 302 重定向处理；否则报非法返回码。数字状态码大于 999 时同样报错；只有状态码而无第二个参数时把响应文本设为空串并返回配置成功；否则把第二个参数编译为复杂值，供运行时求值。解析结果写入脚本返回码结构，真正发送响应或设置内部状态在脚本运行阶段完成。

### 19. rewrite 正则运行起点与 URI 变化标记
原文件 `src/http/ngx_http_script.c` L1085-1190：
```c
ngx_http_script_regex_start_code(ngx_http_script_engine_t *e)
{
    int                           *cap;
    u_char                        *p;
    size_t                         len;
    ngx_int_t                      rc;
    ngx_uint_t                     n;
    ngx_http_request_t            *r;
    ngx_http_script_engine_t       le;
    ngx_http_script_len_code_pt    lcode;
    ngx_http_script_regex_code_t  *code;

    code = (ngx_http_script_regex_code_t *) e->ip;

    r = e->request;

    ngx_log_debug1(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                   "http script regex: \"%V\"", &code->name);

    if (code->uri) {
        e->line = r->uri;
    } else {
        e->sp--;
        e->line.len = e->sp->len;
        e->line.data = e->sp->data;
    }

    rc = ngx_http_regex_exec(r, code->regex, &e->line);

    if (rc == NGX_DECLINED) {
        if (e->log || (r->connection->log->log_level & NGX_LOG_DEBUG_HTTP)) {
            ngx_log_error(NGX_LOG_NOTICE, r->connection->log, 0,
                          "\"%V\" does not match \"%V\"",
                          &code->name, &e->line);
        }

        r->ncaptures = 0;

        if (code->test) {
            if (code->negative_test) {
                e->sp->len = 1;
                e->sp->data = (u_char *) "1";

            } else {
                e->sp->len = 0;
                e->sp->data = (u_char *) "";
            }

            e->sp++;

            e->ip += sizeof(ngx_http_script_regex_code_t);
            return;
        }

        e->ip += code->next;
        return;
    }

    if (rc == NGX_ERROR) {
        e->ip = ngx_http_script_exit;
        e->status = NGX_HTTP_INTERNAL_SERVER_ERROR;
        return;
    }

    if (e->log || (r->connection->log->log_level & NGX_LOG_DEBUG_HTTP)) {
        ngx_log_error(NGX_LOG_NOTICE, r->connection->log, 0,
                      "\"%V\" matches \"%V\"", &code->name, &e->line);
    }

    if (code->test) {
        if (code->negative_test) {
            e->sp->len = 0;
            e->sp->data = (u_char *) "";

        } else {
            e->sp->len = 1;
            e->sp->data = (u_char *) "1";
        }

        e->sp++;

        e->ip += sizeof(ngx_http_script_regex_code_t);
        return;
    }

    if (code->status) {
        e->status = code->status;

        if (!code->redirect) {
            e->ip = ngx_http_script_exit;
            return;
        }
    }

    if (code->uri) {
        r->internal = 1;
        r->valid_unparsed_uri = 0;

        if (code->break_cycle) {
            r->valid_location = 0;
            r->uri_changed = 0;

        } else {
            r->uri_changed = 1;
        }
    }
```

`ngx_http_script_regex_start_code` 按 `code->uri` 决定匹配 `r->uri` 或栈顶变量；匹配未命中时按测试正负返回空串/`"1"` 或跳过整个指令块，匹配出错则以 500 退出。若指令带状态码，写入 `e->status`，非重定向时立即退出脚本。对 `code->uri` 的匹配，运行期会置 `r->internal=1`、清 `valid_unparsed_uri`，并在 `break_cycle` 时清 `valid_location` 与 `uri_changed`，否则置 `uri_changed=1`；后面的长度计算会为 capture 及参数估算转义与拼接空间。

### 20. rewrite 结束代码：重定向转义与 URI/参数写回
原文件 `src/http/ngx_http_script.c` L1250-1362：
```c
ngx_http_script_regex_end_code(ngx_http_script_engine_t *e)
{
    u_char                            *dst, *src;
    ngx_http_request_t                *r;
    ngx_http_script_regex_end_code_t  *code;

    code = (ngx_http_script_regex_end_code_t *) e->ip;

    r = e->request;

    e->is_args = 0;
    e->quote = 0;

    ngx_log_debug0(NGX_LOG_DEBUG_HTTP, r->connection->log, 0,
                   "http script regex end");

    if (code->redirect) {

        dst = e->buf.data;
        src = e->buf.data;

        ngx_unescape_uri(&dst, &src, e->pos - e->buf.data,
                         NGX_UNESCAPE_REDIRECT);

        if (src < e->pos) {
            dst = ngx_movemem(dst, src, e->pos - src);
        }

        e->pos = dst;

        if (code->add_args && r->args.len) {

            if (ngx_http_script_check_length(e, r->args.len + 1) != NGX_OK) {
                return;
            }

            *e->pos++ = (u_char) (code->args ? '&' : '?');
            e->pos = ngx_copy(e->pos, r->args.data, r->args.len);
        }

        e->buf.len = e->pos - e->buf.data;

        if (e->log || (r->connection->log->log_level & NGX_LOG_DEBUG_HTTP)) {
            ngx_log_error(NGX_LOG_NOTICE, r->connection->log, 0,
                          "rewritten redirect: \"%V\"", &e->buf);
        }

        ngx_http_clear_location(r);

        r->headers_out.location = ngx_list_push(&r->headers_out.headers);
        if (r->headers_out.location == NULL) {
            e->ip = ngx_http_script_exit;
            e->status = NGX_HTTP_INTERNAL_SERVER_ERROR;
            return;
        }

        r->headers_out.location->hash = 1;
        r->headers_out.location->next = NULL;
        ngx_str_set(&r->headers_out.location->key, "Location");
        r->headers_out.location->value = e->buf;

        e->ip += sizeof(ngx_http_script_regex_end_code_t);
        return;
    }

    if (e->args) {
        e->buf.len = e->args - e->buf.data;

        if (code->add_args && r->args.len) {

            if (ngx_http_script_check_length(e, r->args.len + 1) != NGX_OK) {
                return;
            }

            *e->pos++ = '&';
            e->pos = ngx_copy(e->pos, r->args.data, r->args.len);
        }

        r->args.len = e->pos - e->args;
        r->args.data = e->args;

        e->args = NULL;

    } else {
        e->buf.len = e->pos - e->buf.data;

        if (!code->add_args) {
            r->args.len = 0;
        }
    }

    if (e->log || (r->connection->log->log_level & NGX_LOG_DEBUG_HTTP)) {
        ngx_log_error(NGX_LOG_NOTICE, r->connection->log, 0,
                      "rewritten data: \"%V\", args: \"%V\"",
                      &e->buf, &r->args);
    }

    if (code->uri) {
        r->uri = e->buf;

        if (r->uri.len == 0) {
            ngx_log_error(NGX_LOG_ERR, r->connection->log, 0,
                          "the rewritten URI has a zero length");
            e->ip = ngx_http_script_exit;
            e->status = NGX_HTTP_INTERNAL_SERVER_ERROR;
            return;
        }

        ngx_http_set_exten(r);
    }

    e->ip += sizeof(ngx_http_script_regex_end_code_t);
}
```

`ngx_http_script_regex_end_code` 先清参数/引用状态。重定向分支用 `NGX_UNESCAPE_REDIRECT` 对结果缓冲区解码，仅还原 `%` 到 `~` 范围的字符；若保留原参数则追加 `&` 或 `?` 与原参数，随后清除旧 Location、构造新的 `Location` 响应头并返回。非重定向分支按是否存在显式参数切分，必要时追加原参数，写回 `r->args`/`r->uri` 并更新扩展名；若改写后的 URI 为空，记录 `the rewritten URI has a zero length` 并返回 500。该处决定 rewrite 结果是内部重定向、外部跳转还是空 URI 错误。

## 静态观察与未执行声明

本篇 20 处节选覆盖 URI 复杂解析、点段与百分号处理、unsafe URI 校验、location 静态树/正则/嵌套顺序、`internal` 与自动 301、内部重定向与命名 location、rewrite/return 配置解析及运行时代码。所有行为均来自固定提交源码的静态阅读，未安装、未编译、未启动或执行 Nginx，未运行任何 URI 规范化、location 匹配、重写或跳转测试，未执行、未实测。
