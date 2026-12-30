# OpenVPN 证书链校验、名称指纹与 CRL 注释

本篇围绕 OpenVPN 标签 `v2.7.9` 固定提交中的证书深度与用户名长度上限、OpenSSL 逐深度校验回调、`verify_cert()` 主流程、深度与指纹比对、证书导出与环境变量、`verify_peer_cert()` 字段判定、nsCertType/KU/EKU 三个后端函数、用户名与证书哈希锁定、重协商身份一致性检查、CRL 缺失判定与目录吊销检查、X509 环境变量清理，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 OpenVPN、OpenSSL、mbedTLS 或任何依赖，未创建证书、CRL 或运行 TLS 握手；全部机制判断未执行、未实测。行号均相对 `上游原文/openvpn-v2.7.9/`。本篇节选 18 处。

## 一、逐深度证书回调与主校验流程

### 1. 证书深度与用户名长度上限

原文件 `src/openvpn/ssl_verify.h` L45-60：
```c

/*
 * Keep track of certificate hashes at various depths
 */

/** Maximum certificate depth we will allow */
#define MAX_CERT_DEPTH 16

/** Maximum length of common name */
#define TLS_USERNAME_LEN 64

/** Structure containing the hash for a single certificate */
struct cert_hash
{
    unsigned char sha256_hash[256 / 8];
};
```

`MAX_CERT_DEPTH` 定义为 16，注释说明是允许的最大证书深度；`TLS_USERNAME_LEN` 定义为 64，是通用名或用户名的最大长度。其后 `struct cert_hash` 保存 32 字节 `sha256_hash`。这两个常量分别在后端回调与 `verify_cert()` 中作为深度拒绝阈值和用户名截断上限，是本专题证书边界的关键数值。

### 2. OpenSSL 逐深度校验回调

原文件 `src/openvpn/ssl_verify_openssl.c` L49-112：
```c
int
verify_callback(int preverify_ok, X509_STORE_CTX *ctx)
{
    int ret = 0;
    struct tls_session *session;
    SSL *ssl;
    struct gc_arena gc = gc_new();

    /* get the tls_session pointer */
    ssl = X509_STORE_CTX_get_ex_data(ctx, SSL_get_ex_data_X509_STORE_CTX_idx());
    ASSERT(ssl);
    session = (struct tls_session *)SSL_get_ex_data(ssl, mydata_index);
    ASSERT(session);

    X509 *current_cert = X509_STORE_CTX_get_current_cert(ctx);
    struct buffer cert_hash = x509_get_sha256_fingerprint(current_cert, &gc);
    cert_hash_remember(session, X509_STORE_CTX_get_error_depth(ctx), &cert_hash);

    /* did peer present cert which was signed by our root cert? */
    if (!preverify_ok && !session->opt->verify_hash_no_ca)
    {
        /* get the X509 name */
        char *subject = x509_get_subject(current_cert, &gc);
        char *serial = backend_x509_get_serial(current_cert, &gc);

        if (!subject)
        {
            subject = "(Failed to retrieve certificate subject)";
        }

        /* Log and ignore missing CRL errors */
        if (X509_STORE_CTX_get_error(ctx) == X509_V_ERR_UNABLE_TO_GET_CRL)
        {
            msg(D_TLS_DEBUG_LOW, "VERIFY WARNING: depth=%d, %s: %s",
                X509_STORE_CTX_get_error_depth(ctx),
                X509_verify_cert_error_string(X509_STORE_CTX_get_error(ctx)), subject);
            ret = 1;
            goto cleanup;
        }

        /* Remote site specified a certificate, but it's not correct */
        msg(D_TLS_ERRORS, "VERIFY ERROR: depth=%d, error=%s: %s, serial=%s",
            X509_STORE_CTX_get_error_depth(ctx),
            X509_verify_cert_error_string(X509_STORE_CTX_get_error(ctx)), subject,
            serial ? serial : "<not available>");

        ERR_clear_error();

        session->verified = false;
        goto cleanup;
    }

    if (SUCCESS != verify_cert(session, current_cert, X509_STORE_CTX_get_error_depth(ctx)))
    {
        goto cleanup;
    }

    ret = 1;

cleanup:
    gc_free(&gc);

    return ret;
}
```

`verify_callback()` 从 `X509_STORE_CTX` 取出会话，计算当前证书的 SHA256 指纹并按错误深度调用 `cert_hash_remember()`。当链校验未通过且未启用 `verify_hash_no_ca` 时：若错误为 `X509_V_ERR_UNABLE_TO_GET_CRL`，只打印 `VERIFY WARNING: depth=..., error=...` 并返回 1 放行；其他错误打印 `VERIFY ERROR: depth=..., error=...: subject, serial=...`，清空错误栈并把 `session->verified` 置假后返回 0。链校验通过或被 `verify_hash_no_ca` 豁免时调用 `verify_cert()`，成功才返回 1。

### 3. verify_cert 的 subject、用户名与深度边界

原文件 `src/openvpn/ssl_verify.c` L587-672：
```c
result_t
verify_cert(struct tls_session *session, openvpn_x509_cert_t *cert, int cert_depth)
{
    /* need to define these variables here so goto cleanup will always have
     * them defined */
    result_t ret = FAILURE;
    struct gc_arena gc = gc_new();
    const char *pem_export_fname = NULL;

    const struct tls_options *opt = session->opt;
    ASSERT(opt);

    session->verified = false;

    /* get the X509 name */
    char *subject = x509_get_subject(cert, &gc);
    if (!subject)
    {
        msg(D_TLS_ERRORS,
            "VERIFY ERROR: depth=%d, could not extract X509 "
            "subject string from certificate",
            cert_depth);
        goto cleanup;
    }

    /* enforce character class restrictions in X509 name */
    string_mod_remap_name(subject);
    string_replace_leading(subject, '-', '_');

    /* extract the username (default is CN) */
    struct buffer buf = alloc_buf_gc(256, &gc);
    for (int i = 0; opt->x509_username_field[i] != NULL; i++)
    {
        char username[TLS_USERNAME_LEN + 1] = { 0 }; /* null-terminated */

        if (SUCCESS
            != backend_x509_get_username(username, sizeof(username), opt->x509_username_field[i],
                                         cert))
        {
            if (!cert_depth)
            {
                msg(D_TLS_ERRORS,
                    "VERIFY ERROR: could not extract %s from X509 "
                    "subject string ('%s') -- note that the field length is "
                    "limited to %d characters",
                    opt->x509_username_field[i], subject, TLS_USERNAME_LEN);
                goto cleanup;
            }
            break;
        }
        if (!buf_printf(&buf, i ? "_%s" : "%s", username))
        {
            if (!cert_depth)
            {
                msg(D_TLS_ERRORS,
                    "VERIFY ERROR: could not append %s from X509 "
                    "certificate -- note that the username length is "
                    "limited to %d characters",
                    opt->x509_username_field[i], buf.capacity - 1);
                goto cleanup;
            }
            break;
        }
    }

    char *common_name = BSTR(&buf);
    if (!common_name)
    {
        msg(D_TLS_ERRORS,
            "VERIFY ERROR: depth=%d, could not extract X509 "
            "username string from certificate",
            cert_depth);
        goto cleanup;
    }

    /* enforce character class restrictions in common name */
    string_mod_remap_name(common_name);

    /* warn if cert chain is too deep */
    if (cert_depth >= MAX_CERT_DEPTH)
    {
        msg(D_TLS_ERRORS,
            "TLS Error: Convoluted certificate chain detected with depth [%d] greater than %d",
            cert_depth, MAX_CERT_DEPTH);
        goto cleanup; /* Reject connection */
    }
```

`verify_cert()` 先把 `session->verified` 置假，再取 subject，失败打印 `could not extract X509 subject string`；subject 经 `string_mod_remap_name()` 重映射并把前导 `-` 替换为 `_`。随后按 `x509_username_field` 逐字段提取用户名，长度上限为 `TLS_USERNAME_LEN`（64），各字段以下划线连接；深度 0 提取失败或拼接失败直接拒绝。通用名再做字符类重映射。第 666-672 行检查 `cert_depth >= MAX_CERT_DEPTH`（16），超过时打印 `Convoluted certificate chain detected with depth [%d] greater than %d` 并拒绝。

### 4. 指纹比对、通用名保存与导出证书环境

原文件 `src/openvpn/ssl_verify.c` L674-753：
```c
    if (cert_depth == opt->verify_hash_depth && opt->verify_hash)
    {
        struct buffer cert_fp = { 0 };

        switch (opt->verify_hash_algo)
        {
            case MD_SHA1:
                cert_fp = x509_get_sha1_fingerprint(cert, &gc);
                break;

            case MD_SHA256:
                cert_fp = x509_get_sha256_fingerprint(cert, &gc);
                break;

            default:
                /* This should normally not happen at all; the algorithm used
                 * is parsed by add_option() [options.c] and set to a predefined
                 * value in an enumerated type.  So if this unlikely scenario
                 * happens, consider this a failure
                 */
                msg(M_WARN,
                    "Unexpected invalid algorithm used with "
                    "--verify-hash (%i)",
                    opt->verify_hash_algo);
                ret = FAILURE;
                goto cleanup;
        }

        struct verify_hash_list *current_hash = opt->verify_hash;

        while (current_hash)
        {
            if (memcmp_constant_time(BPTR(&cert_fp), current_hash->hash, BLEN(&cert_fp)) == 0)
            {
                break;
            }
            current_hash = current_hash->next;
        }

        if (!current_hash)
        {
            const char *hex_fp = format_hex_ex(BPTR(&cert_fp), BLEN(&cert_fp), 0, 1, ":", &gc);
            msg(D_TLS_ERRORS,
                "TLS Error: --tls-verify/--peer-fingerprint "
                "certificate hash verification failed. (got certificate "
                "fingerprint: %s)",
                hex_fp);
            goto cleanup;
        }
    }

    /* save common name in session object */
    if (cert_depth == 0)
    {
        set_common_name(session, common_name);
    }

    session->verify_maxlevel = max_int(session->verify_maxlevel, cert_depth);

    if (opt->export_peer_cert_dir)
    {
        pem_export_fname = platform_create_temp_file(opt->export_peer_cert_dir, "pef", &gc);

        if (!pem_export_fname || !verify_cert_cert_export_env(opt->es, cert, pem_export_fname))
        {
            msg(D_TLS_ERRORS,
                "TLS Error: Failed to export certificate for "
                "--tls-export-cert in %s",
                opt->export_peer_cert_dir);
            goto cleanup;
        }
    }
    /* export certificate values to the environment */
    verify_cert_set_env(opt->es, cert, cert_depth, subject, opt->x509_track);

    /* export current untrusted IP */
    setenv_untrusted(session);

    /* If this is the peer's own certificate, verify it */
    if (cert_depth == 0 && SUCCESS != verify_peer_cert(opt, cert, subject, common_name))
```

当 `cert_depth` 等于 `verify_hash_depth` 且配置了指纹时，按 `verify_hash_algo` 计算 SHA1 或 SHA256 指纹，遇到未知算法打印告警并失败；随后遍历 `verify_hash` 链表，使用 `memcmp_constant_time()` 做常量时间比较，全部不匹配时打印 `certificate hash verification failed` 并附实际指纹。深度 0 时把通用名写入会话；更新 `verify_maxlevel`；若配置导出目录，则创建临时文件并写出 PEM、设置 `peer_cert` 环境变量，失败打印 `Failed to export certificate for --tls-export-cert`；随后调用 `verify_cert_set_env()` 导出证书字段并设置不可信来源地址环境变量。

### 5. 字段校验、tls-verify、CRL 分派与成功清理

原文件 `src/openvpn/ssl_verify.c` L753-806：
```c
    if (cert_depth == 0 && SUCCESS != verify_peer_cert(opt, cert, subject, common_name))
    {
        goto cleanup;
    }

    /* call --tls-verify plug-in(s), if registered */
    if (SUCCESS != verify_cert_call_plugin(opt->plugins, opt->es, cert_depth, cert, subject))
    {
        goto cleanup;
    }

    /* run --tls-verify script */
    if (opt->verify_command
        && SUCCESS != verify_cert_call_command(opt->verify_command, opt->es, cert_depth, subject))
    {
        goto cleanup;
    }

    /* check peer cert against CRL */
    if (opt->crl_file)
    {
        if (opt->ssl_flags & SSLF_CRL_VERIFY_DIR)
        {
            if (SUCCESS != verify_check_crl_dir(opt->crl_file, cert, subject, cert_depth))
            {
                goto cleanup;
            }
        }
        else
        {
            if (tls_verify_crl_missing(opt))
            {
                msg(D_TLS_ERRORS, "VERIFY ERROR: CRL not loaded");
                goto cleanup;
            }
        }
    }

    msg(D_HANDSHAKE, "VERIFY OK: depth=%d, %s", cert_depth, subject);
    session->verified = true;
    ret = SUCCESS;

cleanup:
    verify_cert_cert_delete_env(opt->es, pem_export_fname);
    if (ret != SUCCESS)
    {
        tls_clear_error();         /* always? */
        session->verified = false; /* double sure? */
    }

    gc_free(&gc);

    return ret;
}
```

深度 0 时调用 `verify_peer_cert()` 校验 nsCertType、KU、EKU 与名称；随后调用 `--tls-verify` 插件与脚本，任一失败跳到清理。若配置 `crl_file`，目录模式调用 `verify_check_crl_dir()`，文件模式调用 `tls_verify_crl_missing()`，后者为真时打印 `VERIFY ERROR: CRL not loaded` 并拒绝。全部通过打印 `VERIFY OK: depth=%d, %s`、置 `session->verified=true` 并返回成功；清理段无条件调用 `verify_cert_cert_delete_env()` 删除导出证书文件，失败时再清错误栈并把 `verified` 置假。

## 二、字段校验与后端实现

### 6. verify_peer_cert 的四类字段判定

原文件 `src/openvpn/ssl_verify.c` L322-401：
```c
static result_t
verify_peer_cert(const struct tls_options *opt, openvpn_x509_cert_t *peer_cert, const char *subject,
                 const char *common_name)
{
    /* verify certificate nsCertType */
    if (opt->ns_cert_type != NS_CERT_CHECK_NONE)
    {
        if (SUCCESS == x509_verify_ns_cert_type(peer_cert, opt->ns_cert_type))
        {
            msg(D_HANDSHAKE, "VERIFY OK: nsCertType=%s", print_nsCertType(opt->ns_cert_type));
        }
        else
        {
            msg(D_HANDSHAKE, "VERIFY nsCertType ERROR: %s, require nsCertType=%s", subject,
                print_nsCertType(opt->ns_cert_type));
            return FAILURE; /* Reject connection */
        }
    }

    /* verify certificate ku */
    if (opt->remote_cert_ku[0] != 0)
    {
        if (SUCCESS == x509_verify_cert_ku(peer_cert, opt->remote_cert_ku, MAX_PARMS))
        {
            msg(D_HANDSHAKE, "VERIFY KU OK");
        }
        else
        {
            msg(D_HANDSHAKE, "VERIFY KU ERROR");
            return FAILURE; /* Reject connection */
        }
    }

    /* verify certificate eku */
    if (opt->remote_cert_eku != NULL)
    {
        if (SUCCESS == x509_verify_cert_eku(peer_cert, opt->remote_cert_eku))
        {
            msg(D_HANDSHAKE, "VERIFY EKU OK");
        }
        else
        {
            msg(D_HANDSHAKE, "VERIFY EKU ERROR");
            return FAILURE; /* Reject connection */
        }
    }

    /* verify X509 name or username against --verify-x509-[user]name */
    if (opt->verify_x509_type != VERIFY_X509_NONE)
    {
        const char *err_fmt = "VERIFY X509NAME ERROR: %s, must be %s";
        const char *match_str = common_name;
        bool verified = false;
        switch (opt->verify_x509_type)
        {
            case VERIFY_X509_SUBJECT_DN:
                match_str = subject;
                verified = !strcmp(opt->verify_x509_name, match_str);
                break;
            case VERIFY_X509_SUBJECT_RDN:
                verified = !strcmp(opt->verify_x509_name, match_str);
                break;
            case VERIFY_X509_SUBJECT_RDN_PREFIX:
                err_fmt = "VERIFY X509NAME ERROR: %s, must start with %s";
                verified = !strncmp(opt->verify_x509_name, match_str, strlen(opt->verify_x509_name));
                break;
            default:
                ASSERT(0); /* should not happen */
                break;
        }
        if (!verified)
        {
            msg(D_HANDSHAKE, err_fmt, match_str, opt->verify_x509_name);
            return FAILURE;
        }
        msg(D_HANDSHAKE, "VERIFY X509NAME OK: %s", subject);
    }

    return SUCCESS;
}
```

`verify_peer_cert()` 依次处理四类判定：`ns_cert_type` 非空时调用 `x509_verify_ns_cert_type()`，成功打印 `VERIFY OK: nsCertType=%s`，失败打印 `VERIFY nsCertType ERROR` 并拒绝；`remote_cert_ku[0]` 非零时调用 `x509_verify_cert_ku()`，成功打印 `VERIFY KU OK`，失败打印 `VERIFY KU ERROR`；`remote_cert_eku` 非空时调用 `x509_verify_cert_eku()`，成功打印 `VERIFY EKU OK`，失败打印 `VERIFY EKU ERROR`；配置 `verify_x509_type` 时在完整 subject、通用名或前缀三种模式间比较，失败分别打印 `VERIFY X509NAME ERROR: ..., must be ...` 或 `must start with ...`，成功打印 `VERIFY X509NAME OK`。

### 7. nsCertType 的通用 purpose 优先判定

原文件 `src/openvpn/ssl_verify_openssl.c` L641-716：
```c
result_t
x509_verify_ns_cert_type(openvpn_x509_cert_t *peer_cert, const int usage)
{
    if (usage == NS_CERT_CHECK_NONE)
    {
        return SUCCESS;
    }
    if (usage == NS_CERT_CHECK_CLIENT)
    {
        /*
         * Unfortunately, X509_check_purpose() before OpenSSL 4.0 does some weird thing that
         * prevent it to take a const argument
         */
        result_t result =
            X509_check_purpose(peer_cert, X509_PURPOSE_SSL_CLIENT, 0) ? SUCCESS : FAILURE;
        /*
         * Note that we did not check for netscape certificate type here but
         * instead a general SSL/TLS client purpose. These nscert attributes
         * might stop being accepted by TLS libraries in the future.
         * Currently, OpenSSL 4.0 and aws-lc 1.9.0 still consider nscert client
         * as acceptable.
         *
         * So in case that this check failed, we now check if this is caused
         * by the check above no longer recognising nscert attributes.
         */
        if (result == FAILURE)
        {
            ASN1_BIT_STRING *ns;
            ns = X509_get_ext_d2i(peer_cert, NID_netscape_cert_type, NULL, NULL);
            // bit 0 is to check if certificate is the client certificate
            result = ASN1_BIT_STRING_get_bit(ns, 0) ? SUCCESS : FAILURE;
            if (result == SUCCESS)
            {
                msg(M_WARN, "X509: Certificate is a client certificate yet it's purpose "
                            "cannot be verified (check may fail in the future)");
            }
            ASN1_BIT_STRING_free(ns);
        }
        return result;
    }
    if (usage == NS_CERT_CHECK_SERVER)
    {
        /*
         * Unfortunately, X509_check_purpose() before OpenSSL 4.0 does some weird thing that
         * prevent it to take a const argument
         */
        result_t result =
            X509_check_purpose(peer_cert, X509_PURPOSE_SSL_SERVER, 0) ? SUCCESS : FAILURE;

        /*
         * Note that we did not check for netscape certificate type here but
         * instead a general SSL/TLS server purpose. These nscert attributes
         * might stop being accepted by TLS libraries in the future.
         * Currently, OpenSSL 4.0 and aws-lc 1.9.0 still consider nscert server
         * as acceptable.
         *
         * So in case that this check failed, we now check if this is caused
         * by the check above no longer recognising nscert attributes.
         */
        if (result == FAILURE)
        {
            ASN1_BIT_STRING *ns = X509_get_ext_d2i(peer_cert, NID_netscape_cert_type, NULL, NULL);
            // Server bit is 1 for ASN1_BIT_STRING_get_bit
            result = ASN1_BIT_STRING_get_bit(ns, 1) ? SUCCESS : FAILURE;
            if (result == SUCCESS)
            {
                msg(M_WARN, "X509: Certificate is a server certificate yet it's purpose "
                            "cannot be verified (check may fail in the future)");
            }
            ASN1_BIT_STRING_free(ns);
        }
        return result;
    }

    return FAILURE;
}
```

`x509_verify_ns_cert_type()` 在未配置时返回成功。客户端模式下先用 `X509_check_purpose(peer_cert, X509_PURPOSE_SSL_CLIENT, 0)` 判断通用 SSL 客户端用途，失败时才回退读取 `NID_netscape_cert_type` 扩展的第 0 位，回退成功打印告警 `Certificate is a client certificate yet it's purpose cannot be verified (check may fail in the future)`；服务端模式对称地先判断 `X509_PURPOSE_SSL_SERVER`，失败时读取扩展第 1 位并给出对应告警。该实现说明文档所称“依赖 nsCertType”与实际“优先通用 purpose”的差异。

### 8. key usage 扩展存在性与位掩码匹配

原文件 `src/openvpn/ssl_verify_openssl.c` L718-775：
```c
result_t
x509_verify_cert_ku(X509 *x509, const unsigned int *const expected_ku, size_t expected_len)
{
    ASN1_BIT_STRING *ku = X509_get_ext_d2i(x509, NID_key_usage, NULL, NULL);

    if (ku == NULL)
    {
        msg(D_TLS_ERRORS, "Certificate does not have key usage extension");
        return FAILURE;
    }

    if (expected_ku[0] == OPENVPN_KU_REQUIRED)
    {
        /* Extension required, value checked by TLS library */
        ASN1_BIT_STRING_free(ku);
        return SUCCESS;
    }

    unsigned int nku = 0;
    for (int i = 0; i < 8; i++)
    {
        if (ASN1_BIT_STRING_get_bit(ku, i))
        {
            nku |= 1 << (7 - i);
        }
    }

    /*
     * Fixup if no LSB bits
     */
    if ((nku & 0xff) == 0)
    {
        nku >>= 8;
    }

    msg(D_HANDSHAKE, "Validating certificate key usage");
    result_t fFound = FAILURE;
    for (size_t i = 0; fFound != SUCCESS && i < expected_len; i++)
    {
        if (expected_ku[i] != 0 && (nku & expected_ku[i]) == expected_ku[i])
        {
            fFound = SUCCESS;
        }
    }

    if (fFound != SUCCESS)
    {
        msg(D_TLS_ERRORS, "ERROR: Certificate has key usage %04x, expected one of:", nku);
        for (size_t i = 0; i < expected_len && expected_ku[i]; i++)
        {
            msg(D_TLS_ERRORS, " * %04x", expected_ku[i]);
        }
    }

    ASN1_BIT_STRING_free(ku);

    return fFound;
}
```

`x509_verify_cert_ku()` 读取 `NID_key_usage` 扩展，缺失时打印 `Certificate does not have key usage extension` 并失败。若期望值为 `OPENVPN_KU_REQUIRED`（0xFFFF），只要扩展存在即返回成功，具体内容交给 TLS 库校验；否则把 8 个位重新拼成网络语义的掩码 `nku`，并对期望列表逐项检查“至少匹配其中一项”才成功；全部不匹配时打印实际 `key usage %04x` 与期望列表并返回失败。

### 9. extended key usage 的文本与 OID 双形式比较

原文件 `src/openvpn/ssl_verify_openssl.c` L777-824：
```c
result_t
x509_verify_cert_eku(X509 *x509, const char *const expected_oid)
{
    EXTENDED_KEY_USAGE *eku = NULL;
    result_t fFound = FAILURE;

    if ((eku = (EXTENDED_KEY_USAGE *)X509_get_ext_d2i(x509, NID_ext_key_usage, NULL, NULL)) == NULL)
    {
        msg(D_HANDSHAKE, "Certificate does not have extended key usage extension");
    }
    else
    {
        int i;

        msg(D_HANDSHAKE, "Validating certificate extended key usage");
        for (i = 0; SUCCESS != fFound && i < sk_ASN1_OBJECT_num(eku); i++)
        {
            ASN1_OBJECT *oid = sk_ASN1_OBJECT_value(eku, i);
            char szOid[1024];

            if (SUCCESS != fFound && OBJ_obj2txt(szOid, sizeof(szOid), oid, 0) != -1)
            {
                msg(D_HANDSHAKE, "++ Certificate has EKU (str) %s, expects %s", szOid,
                    expected_oid);
                if (!strcmp(expected_oid, szOid))
                {
                    fFound = SUCCESS;
                }
            }
            if (SUCCESS != fFound && OBJ_obj2txt(szOid, sizeof(szOid), oid, 1) != -1)
            {
                msg(D_HANDSHAKE, "++ Certificate has EKU (oid) %s, expects %s", szOid,
                    expected_oid);
                if (!strcmp(expected_oid, szOid))
                {
                    fFound = SUCCESS;
                }
            }
        }
    }

    if (eku != NULL)
    {
        sk_ASN1_OBJECT_pop_free(eku, ASN1_OBJECT_free);
    }

    return fFound;
}
```

`x509_verify_cert_eku()` 读取 `NID_ext_key_usage` 扩展，缺失时打印 `Certificate does not have extended key usage extension` 并返回失败。遍历扩展内每个 OID，先以 `OBJ_obj2txt(..., 0)` 得到文本形式并打印 `++ Certificate has EKU (str) ...`，与期望字符串比较；若未命中再以 `OBJ_obj2txt(..., 1)` 得到数字 OID 形式并打印 `++ Certificate has EKU (oid) ...` 再比较。任一形式命中即成功，最后释放扩展对象并返回结果。

## 三、指纹锁定、CRL 路径与环境变量

### 10. 用户名锁定与隧道去认证

原文件 `src/openvpn/ssl_verify.c` L144-169：
```c
static bool
tls_lock_username(struct tls_multi *multi, const char *username)
{
    if (multi->locked_username)
    {
        /* If the username has been overridden, we accept both the original
         * username and the changed username */
        if (strcmp(username, multi->locked_username) != 0
            && (!multi->locked_original_username
                || strcmp(username, multi->locked_original_username) != 0))
        {
            msg(D_TLS_ERRORS,
                "TLS Auth Error: username attempted to change from '%s' to '%s' -- tunnel disabled",
                multi->locked_username, username);

            /* disable the tunnel */
            tls_deauthenticate(multi);
            return false;
        }
    }
    else
    {
        multi->locked_username = string_alloc(username, NULL);
    }
    return true;
}
```

`tls_lock_username()` 在 `locked_username` 已存在时比较新用户名：若与锁定用户名不同且与 `locked_original_username` 也不同，打印 `username attempted to change from '%s' to '%s' -- tunnel disabled`，调用 `tls_deauthenticate()` 并返回假；若存在 `--override-username` 允许的原始用户名则放行。首次调用时把用户名复制到 `locked_username`。该函数是重协商时禁止更换用户身份的代码位置。

### 11. 按深度记录证书 SHA256 指纹

原文件 `src/openvpn/ssl_verify.c` L193-212：
```c
void
cert_hash_remember(struct tls_session *session, const int error_depth,
                   const struct buffer *cert_hash)
{
    if (error_depth >= 0 && error_depth < MAX_CERT_DEPTH)
    {
        if (!session->cert_hash_set)
        {
            ALLOC_OBJ_CLEAR(session->cert_hash_set, struct cert_hash_set);
        }
        if (!session->cert_hash_set->ch[error_depth])
        {
            ALLOC_OBJ(session->cert_hash_set->ch[error_depth], struct cert_hash);
        }

        struct cert_hash *ch = session->cert_hash_set->ch[error_depth];
        ASSERT(sizeof(ch->sha256_hash) == BLEN(cert_hash));
        memcpy(ch->sha256_hash, BPTR(cert_hash), sizeof(ch->sha256_hash));
    }
}
```

`cert_hash_remember()` 在深度非负且小于 `MAX_CERT_DEPTH` 时，按需分配 `cert_hash_set` 与对应深度槽位，断言传入缓冲区长度等于 `sha256_hash` 长度后复制指纹。超出深度上限的证书不会被记录，这与 `verify_cert()` 的深度上限共同限制可保存的链长度。

### 12. 证书哈希集合逐深度比较

原文件 `src/openvpn/ssl_verify.c` L228-263：
```c
bool
cert_hash_compare(const struct cert_hash_set *chs1, const struct cert_hash_set *chs2)
{
    if (chs1 && chs2)
    {
        int i;
        for (i = 0; i < MAX_CERT_DEPTH; ++i)
        {
            const struct cert_hash *ch1 = chs1->ch[i];
            const struct cert_hash *ch2 = chs2->ch[i];

            if (!ch1 && !ch2)
            {
                continue;
            }
            else if (ch1 && ch2
                     && !memcmp(ch1->sha256_hash, ch2->sha256_hash, sizeof(ch1->sha256_hash)))
            {
                continue;
            }
            else
            {
                return false;
            }
        }
        return true;
    }
    else if (!chs1 && !chs2)
    {
        return true;
    }
    else
    {
        return false;
    }
}
```

`cert_hash_compare()` 对两个哈希集合从深度 0 到 `MAX_CERT_DEPTH-1` 逐槽位比较：两者都为空的槽位跳过；两者都非空且 32 字节内容相等则继续；只有一方存在或内容不等即返回假。若两个集合都为空返回真，仅一方为空返回假。该函数要求整条链的深度结构完全一致，不接受长度变化或某深度缺失。

### 13. 首次连接锁定证书哈希集合

原文件 `src/openvpn/ssl_verify.c` L285-293：
```c
void
tls_lock_cert_hash_set(struct tls_multi *multi)
{
    const struct cert_hash_set *chs = multi->session[TM_ACTIVE].cert_hash_set;
    if (chs && !multi->locked_cert_hash_set)
    {
        multi->locked_cert_hash_set = cert_hash_copy(chs);
    }
}
```

`tls_lock_cert_hash_set()` 只在活动会话已有 `cert_hash_set` 且 `locked_cert_hash_set` 尚未设置时，用 `cert_hash_copy()` 复制一份到多个会话共享的锁定字段。该锁定只发生一次，之后重协商使用锁定集合比对，保证同一隧道生命周期内证书链不发生变化。

### 14. 重协商身份一致性最终检查

原文件 `src/openvpn/ssl_verify.c` L1798-1858：
```c
void
verify_final_auth_checks(struct tls_multi *multi, struct tls_session *session)
{
    struct key_state *ks = &session->key[KS_PRIMARY]; /* primary key */

    /* While it shouldn't really happen, don't allow the common name to be NULL */
    if (!session->common_name)
    {
        set_common_name(session, "");
    }

    /* Don't allow the CN to change once it's been locked */
    if (ks->authenticated > KS_AUTH_FALSE && multi->locked_cn)
    {
        const char *cn = session->common_name;
        if (cn && strcmp(cn, multi->locked_cn))
        {
            msg(D_TLS_ERRORS,
                "TLS Auth Error: TLS object CN attempted to change from '%s' to '%s' -- tunnel disabled",
                multi->locked_cn, cn);

            /* change the common name back to its original value and disable the tunnel */
            set_common_name(session, multi->locked_cn);
            tls_deauthenticate(multi);
        }
    }

    /* Don't allow the cert hashes to change once they have been locked */
    if (ks->authenticated > KS_AUTH_FALSE && multi->locked_cert_hash_set)
    {
        const struct cert_hash_set *chs = session->cert_hash_set;
        if (chs && !cert_hash_compare(chs, multi->locked_cert_hash_set))
        {
            msg(D_TLS_ERRORS,
                "TLS Auth Error: TLS object CN=%s client-provided SSL certs unexpectedly changed during mid-session reauth",
                session->common_name);

            /* disable the tunnel */
            tls_deauthenticate(multi);
        }
    }

    /* verify --client-config-dir based authentication */
    if (ks->authenticated > KS_AUTH_FALSE && session->opt->client_config_dir_exclusive)
    {
        struct gc_arena gc = gc_new();

        const char *cn = session->common_name;
        const char *path = platform_gen_path(session->opt->client_config_dir_exclusive, cn, &gc);
        if (!cn || !strcmp(cn, CCD_DEFAULT) || !platform_test_file(path))
        {
            ks->authenticated = KS_AUTH_FALSE;
            wipe_auth_token(multi);
            msg(D_TLS_ERRORS,
                "TLS Auth Error: --client-config-dir authentication failed for common name '%s' file='%s'",
                session->common_name, path ? path : "UNDEF");
        }

        gc_free(&gc);
    }
}
```

`verify_final_auth_checks()` 先确保通用名非空；若已认证且 `locked_cn` 存在而新通用名不同，打印 `TLS object CN attempted to change from ...`，恢复原通用名并调用 `tls_deauthenticate()`。若已认证且锁定哈希集合存在而新集合比对失败，打印 `client-provided SSL certs unexpectedly changed during mid-session reauth` 并去认证。若配置 `client_config_dir_exclusive`，还要求对应通用名的 ccd 文件存在且不是默认文件，否则把认证置假、清除令牌并打印 `--client-config-dir authentication failed`。

### 15. 证书字段环境变量导出与导出证书清理

原文件 `src/openvpn/ssl_verify.c` L407-476：
```c
static void
verify_cert_set_env(struct env_set *es, openvpn_x509_cert_t *peer_cert, int cert_depth,
                    const char *subject, const struct x509_track *x509_track)
{
    char envname[64];
    char *serial = NULL;
    struct gc_arena gc = gc_new();

    /* Save X509 fields in environment */
    if (x509_track)
    {
        x509_setenv_track(x509_track, es, cert_depth, peer_cert);
    }
    else
    {
        x509_setenv(es, cert_depth, peer_cert);
    }

    /* export subject name string as environmental variable */
    snprintf(envname, sizeof(envname), "tls_id_%d", cert_depth);
    setenv_str(es, envname, subject);

    /* export X509 cert fingerprints */
    {
        struct buffer sha1 = x509_get_sha1_fingerprint(peer_cert, &gc);
        struct buffer sha256 = x509_get_sha256_fingerprint(peer_cert, &gc);

        snprintf(envname, sizeof(envname), "tls_digest_%d", cert_depth);
        setenv_str(es, envname, format_hex_ex(BPTR(&sha1), BLEN(&sha1), 0, 1, ":", &gc));

        snprintf(envname, sizeof(envname), "tls_digest_sha256_%d", cert_depth);
        setenv_str(es, envname, format_hex_ex(BPTR(&sha256), BLEN(&sha256), 0, 1, ":", &gc));
    }

    /* export serial number as environmental variable */
    serial = backend_x509_get_serial(peer_cert, &gc);
    snprintf(envname, sizeof(envname), "tls_serial_%d", cert_depth);
    setenv_str(es, envname, serial);

    /* export serial number in hex as environmental variable */
    serial = backend_x509_get_serial_hex(peer_cert, &gc);
    snprintf(envname, sizeof(envname), "tls_serial_hex_%d", cert_depth);
    setenv_str(es, envname, serial);

    gc_free(&gc);
}

/**
 * Exports the certificate in \c peer_cert into the environment and adds
 * the filname
 */
static bool
verify_cert_cert_export_env(struct env_set *es, openvpn_x509_cert_t *peer_cert,
                            const char *pem_export_fname)
{
    /* export the path to the current certificate in pem file format */
    setenv_str(es, "peer_cert", pem_export_fname);

    return backend_x509_write_pem(peer_cert, pem_export_fname) == SUCCESS;
}

static void
verify_cert_cert_delete_env(struct env_set *es, const char *pem_export_fname)
{
    env_set_del(es, "peer_cert");
    if (pem_export_fname)
    {
        unlink(pem_export_fname);
    }
}
```

`verify_cert_set_env()` 在配置 `x509_track` 时调用 `x509_setenv_track()`，否则调用 `x509_setenv()` 导出全部 subject 字段；随后固定设置 `tls_id_<depth>` 为 subject、`tls_digest_<depth>` 为冒号分隔的 SHA1 指纹、`tls_digest_sha256_<depth>` 为 SHA256 指纹、`tls_serial_<depth>` 为十进制序列号、`tls_serial_hex_<depth>` 为十六进制序列号。`verify_cert_cert_export_env()` 设置 `peer_cert` 并写入 PEM；`verify_cert_cert_delete_env()` 删除环境变量并 `unlink()` 临时文件。

### 16. 目录模式 CRL 的序列号文件判定

原文件 `src/openvpn/ssl_verify.c` L545-585：
```c
static result_t
verify_check_crl_dir(const char *crl_dir, openvpn_x509_cert_t *cert, const char *subject,
                     int cert_depth)
{
    result_t ret = FAILURE;
    char fn[256];
    int fd = -1;
    struct gc_arena gc = gc_new();

    char *serial = backend_x509_get_serial(cert, &gc);
    if (!serial)
    {
        msg(D_HANDSHAKE, "VERIFY CRL: depth=%d, %s, serial number is not available", cert_depth,
            subject);
        goto cleanup;
    }

    if (!checked_snprintf(fn, sizeof(fn), "%s%c%s", crl_dir, PATH_SEPARATOR, serial))
    {
        msg(D_HANDSHAKE, "VERIFY CRL: filename overflow");
        goto cleanup;
    }
    fd = platform_open(fn, O_RDONLY, 0);
    if (fd >= 0)
    {
        msg(D_HANDSHAKE, "VERIFY CRL: depth=%d, %s, serial=%s is revoked", cert_depth, subject,
            serial);
        goto cleanup;
    }

    ret = SUCCESS;

cleanup:

    if (fd != -1)
    {
        close(fd);
    }
    gc_free(&gc);
    return ret;
}
```

`verify_check_crl_dir()` 取证书十进制序列号，取不到时打印 `VERIFY CRL: ... serial number is not available` 并失败；用 `checked_snprintf()` 拼出 `<crl_dir>/<serial>`，溢出时打印 `VERIFY CRL: filename overflow` 并失败；调用 `platform_open()` 尝试以只读打开，若成功说明对应文件存在，打印 `serial=... is revoked` 并返回失败；打不开才返回成功。该逻辑是“文件存在即吊销”的目录式 CRL 语义。

### 17. 文件模式 CRL 未装载判定

原文件 `src/openvpn/ssl_verify_openssl.c` L826-835：
```c
bool
tls_verify_crl_missing(const struct tls_options *opt)
{
    if (!opt->crl_file || (opt->ssl_flags & SSLF_CRL_VERIFY_DIR))
    {
        return false;
    }

    return opt->ssl_ctx->crls == NULL || sk_X509_CRL_num(opt->ssl_ctx->crls) == 0;
}
```

`tls_verify_crl_missing()` 在未配置 `crl_file` 或启用了目录模式 `SSLF_CRL_VERIFY_DIR` 时返回假；否则检查 `ssl_ctx->crls` 是否为空或 CRL 数量是否为零，任一为空即返回真。该返回值在 `verify_cert()` 中触发 `VERIFY ERROR: CRL not loaded`，说明文件模式在 CRL 未装载时选择拒绝，而链校验阶段的 `X509_V_ERR_UNABLE_TO_GET_CRL` 仅告警放行。

### 18. 新协商前清理 X509 环境变量

原文件 `src/openvpn/ssl_verify.c` L1860-1873：
```c
void
tls_x509_clear_env(struct env_set *es)
{
    struct env_item *item = es->list;
    while (item)
    {
        struct env_item *next = item->next;
        if (item->string && 0 == strncmp("X509_", item->string, strlen("X509_")))
        {
            env_set_del(es, item->string);
        }
        item = next;
    }
}
```

`tls_x509_clear_env()` 遍历环境集合，对名称以 `X509_` 开头的条目调用 `env_set_del()` 删除，同时保存下一节点以安全遍历。该函数在 `tls_process_state()` 进入 `S_START` 时被调用，用于清除上一轮协商留下的证书环境变量，避免脚本、插件或管理接口读到过期的证书字段。
