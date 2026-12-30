# OpenSSL 版本许可、构建元数据与 SSL 对象生命周期注释

本篇围绕 OpenSSL 标签 `openssl-4.1.1` 固定提交中的版本与许可声明、顶层构建元数据、SSL_CTX 与 SSL 对象的创建与错误语义，以及初始化、错误队列、内存、ex_data 与配置装载入口，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 libssl、libcrypto、openssl 命令行工具、构建脚本或任何依赖，未建立任何 TLS 连接；全部机制判断未执行、未实测。行号均相对 `上游原文/openssl-4.1.1/`。本篇节选 20 处。

## 一、版本声明、许可与顶层构建

### 1. VERSION.dat 的版本字段

原文件 `VERSION.dat` L1-7：
```text
MAJOR=4
MINOR=1
PATCH=1
PRE_RELEASE_TAG=
BUILD_METADATA=
RELEASE_DATE="1 Dec 2026"
SHLIB_VERSION=4
```

`VERSION.dat` 用七行键值声明发行版本：MAJOR=4、MINOR=1、PATCH=1，预发布标记与构建元数据两行为空值，第 6 行 RELEASE_DATE 为 1 Dec 2026，第 7 行 SHLIB_VERSION 为 4。该文件只承担版本声明作用，不含构建指令；`Configure` 第 347-382 行读取它并要求 MAJOR、MINOR、PATCH、SHLIB_VERSION 四项全部存在，否则直接终止。空值行意味着本次构建不产生预发布后缀与构建元数据后缀。

### 2. LICENSE.txt 的 Apache 2.0 许可头部

原文件 `LICENSE.txt` L1-20：
```text

                                 Apache License
                           Version 2.0, January 2004
                        https://www.apache.org/licenses/

   TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION

   1. Definitions.

      "License" shall mean the terms and conditions for use, reproduction,
      and distribution as defined by Sections 1 through 9 of this document.

      "Licensor" shall mean the copyright owner or entity authorized by
      the copyright owner that is granting the License.

      "Legal Entity" shall mean the union of the acting entity and all
      other entities that control, are controlled by, or are under common
      control with that entity. For the purposes of this definition,
      "control" means (i) the power, direct or indirect, to cause the
      direction or management of such entity, whether by contract or
```

根许可文件是 Apache License 2.0 全文，第 2-4 行给出许可名称、版本与官方地址，第 6 行起进入使用、复制与分发条款，第 8-20 行开始定义 License、Licensor、Legal Entity、You、Source 等术语。本专题只登记许可文本与项目声明，不对许可作法律解释；归档与逐行节选的再分发需要自行核实 Apache 2.0 的署名与保留义务。

### 3. README 的项目定位与协议范围

原文件 `README.md` L13-21：
```markdown
OpenSSL is a robust, commercial-grade, full-featured Open Source Toolkit
for the Transport Layer Security (TLS, formerly SSL), Datagram TLS (DTLS), and QUIC protocols.

The protocol implementations are based on a full-strength general purpose
cryptographic library, which can also be used stand-alone. Also included is a
cryptographic module validated to conform with FIPS standards.

OpenSSL is descended from the SSLeay library developed by Eric A. Young
and Tim J. Hudson.
```

顶层 README 把 OpenSSL 描述为面向 TLS、DTLS 与 QUIC 的开源工具包，并说明协议实现建立在一个可独立使用的通用密码库之上，另含符合 FIPS 标准的密码模块；第 20-21 行指出其源自 Eric A. Young 与 Tim J. Hudson 的 SSLeay。该段是文档声明，用于确定专题的协议范围，不构成对实现细节的约束。

### 4. README-PROVIDERS 的提供者模型说明

原文件 `README-PROVIDERS.md` L15-35：
```markdown
Providers are containers for algorithm implementations. Whenever a cryptographic
algorithm is used via the high level APIs a provider is selected. It is that
provider implementation that actually does the required work. There are five
providers distributed with OpenSSL. In the future, we expect third parties to
distribute their own providers which can be added to OpenSSL dynamically.
Documentation about writing providers is available on the [provider(7)]
manual page.

 [provider(7)]: https://docs.openssl.org/master/man7/provider

The Default Provider
--------------------

The default provider collects together all of the standard built-in OpenSSL
algorithm implementations. If an application doesn't specify anything else
explicitly (e.g. in the application or via config), then this is the provider
that will be used. It is loaded automatically the first time that we try to
get an algorithm from a provider if no other provider has been loaded yet.
If another provider has already been loaded then it won't be loaded
automatically. Therefore, if you want to use it in conjunction with other
providers, then you must load it explicitly.
```

文档把提供者定义为算法实现的容器：任何通过高层 API 使用算法时都会选中某个提供者，实际工作由该提供者完成；随 OpenSSL 分发五个提供者，并预期第三方动态加入自己的提供者。第 25-35 行说明默认提供者汇集全部内建标准算法实现，若应用未显式指定则在首次取用算法时自动加载，且一旦其它提供者已被加载就不再自动加载。

### 5. Configure 的版本解析与缺失即终止

原文件 `Configure` L344-382：
```perl
# Collect version numbers
my %version = ();

collect_information(
    collect_from_file(catfile($srcdir,'VERSION.dat')),
    qr/\s*(\w+)\s*=\s*(.*?)\s*$/ =>
        sub {
            # Only define it if there is a value at all
            if ($2 ne '') {
                my $k = $1;
                my $v = $2;
                # Some values are quoted.  Trim the quotes
                $v = $1 if $v =~ /^"(.*)"$/;
                $version{uc $k} = $v;
            }
        },
    "OTHERWISE" =>
        sub { die "Something wrong with this line:\n$_\nin $srcdir/VERSION.dat" },
    );

$config{major} = $version{MAJOR} // 'unknown';
$config{minor} = $version{MINOR} // 'unknown';
$config{patch} = $version{PATCH} // 'unknown';
$config{prerelease} =
    defined $version{PRE_RELEASE_TAG} ? "-$version{PRE_RELEASE_TAG}" : '';
$config{build_metadata} =
    defined $version{BUILD_METADATA} ? "+$version{BUILD_METADATA}" : '';
$config{shlib_version} = $version{SHLIB_VERSION} // 'unknown';
$config{release_date} = $version{RELEASE_DATE} // 'xx XXX xxxx';

$config{version} = "$config{major}.$config{minor}.$config{patch}";
$config{full_version} = "$config{version}$config{prerelease}$config{build_metadata}";

die "erroneous version information in VERSION.dat: ",
    "$config{version}, $config{shlib_version}\n"
    unless (defined $version{MAJOR}
            && defined $version{MINOR}
            && defined $version{PATCH}
            && defined $version{SHLIB_VERSION});
```

`Configure` 用 `collect_from_file` 读取 `VERSION.dat`，按 `键=值` 正则收集到 `%version`，并对无法匹配的行直接终止；带引号的值会去掉引号。随后把 major、minor、patch、prerelease、build_metadata、shlib_version、release_date 写入 `%config`，拼出 `version` 与 `full_version`，最后在 MAJOR、MINOR、PATCH、SHLIB_VERSION 任一缺失时报错退出。这说明版本号不是从标签名推断的，而是以该文件为唯一来源。

### 6. build.info 的子目录与库依赖

原文件 `build.info` L34-46：
```text
SUBDIRS=crypto ssl apps util fuzz providers doc
IF[{- !$disabled{tests} -}]
  SUBDIRS=test
ENDIF
IF[{- !$disabled{demos} -}]
  SUBDIRS=demos
ENDIF
SUBDIRS=exporters

LIBS=libcrypto libssl
INCLUDE[libcrypto]=. include
INCLUDE[libssl]=. include
DEPEND[libssl]=libcrypto
```

顶层 `build.info` 把 `crypto ssl apps util fuzz providers doc` 设为无条件子目录，`test` 与 `demos` 分别受 `tests` 与 `demos` 开关控制，`exporters` 单独列出；第 43-46 行声明两个库 `libcrypto`、`libssl`，以及 libssl 对 libcrypto 的依赖。该文件是构建元数据，本专题未执行任何配置或构建。

### 7. INSTALL.md 的 enable-ktls 选项

原文件 `INSTALL.md` L610-618：
```markdown
### enable-ktls

Build with Kernel TLS support.

This option will enable the use of the Kernel TLS data-path, which can improve
performance and allow for the use of sendfile and splice system calls on
TLS sockets.  The Kernel may use TLS accelerators if any are available on the
system.  This option will be forced off on systems that do not support the
Kernel TLS data-path.
```

`enable-ktls` 选项用于构建内核 TLS 数据路径支持，文档称其可提升性能并允许在 TLS 套接字上使用 sendfile 与 splice，内核可使用可用的 TLS 加速器，并在不支持该数据路径的系统上被强制关闭。此处只登记构建选项的文档声明，未核对内核接口实现。

## 二、SSL_CTX 与 SSL 对象生命周期

### 8. SSL_new 的前置检查

原文件 `ssl/ssl_lib.c` L756-767：
```c
SSL *SSL_new(SSL_CTX *ctx)
{
    if (ctx == NULL) {
        ERR_raise(ERR_LIB_SSL, SSL_R_NULL_SSL_CTX);
        return NULL;
    }
    if (ctx->method == NULL) {
        ERR_raise(ERR_LIB_SSL, SSL_R_SSL_CTX_HAS_NO_DEFAULT_SSL_VERSION);
        return NULL;
    }
    return ctx->method->ssl_new(ctx);
}
```

`SSL_new` 先拒绝空上下文并抛出 `SSL_R_NULL_SSL_CTX`，再拒绝没有默认方法的上下文并抛出 `SSL_R_SSL_CTX_HAS_NO_DEFAULT_SSL_VERSION`，两者都返回 NULL；通过检查后才把创建工作交给 `ctx->method->ssl_new`。因此方法对象是 SSL 实例化的必要前提，缺方法与空指针是两种不同的失败原因。

### 9. SSL_accept 与 SSL_connect 的入口分流

原文件 `ssl/ssl_lib.c` L2395-2435：
```c
int SSL_accept(SSL *s)
{
    SSL_CONNECTION *sc = SSL_CONNECTION_FROM_SSL(s);

#ifndef OPENSSL_NO_QUIC
    if (IS_QUIC(s)) {
        return s->method->ssl_accept(s);
    }
#endif

    if (sc == NULL)
        return 0;

    if (sc->handshake_func == NULL) {
        /* Not properly initialized yet */
        SSL_set_accept_state(s);
    }

    return SSL_do_handshake(s);
}

int SSL_connect(SSL *s)
{
    SSL_CONNECTION *sc = SSL_CONNECTION_FROM_SSL(s);

#ifndef OPENSSL_NO_QUIC
    if (IS_QUIC(s)) {
        return s->method->ssl_connect(s);
    }
#endif

    if (sc == NULL)
        return 0;

    if (sc->handshake_func == NULL) {
        /* Not properly initialized yet */
        SSL_set_connect_state(s);
    }

    return SSL_do_handshake(s);
}
```

两个入口都先取 `SSL_CONNECTION_FROM_SSL`，QUIC 对象直接走方法表里的 `ssl_accept` 或 `ssl_connect`；非 QUIC 时若连接对象为空立即返回 0，若 `handshake_func` 尚未初始化则分别调用 `SSL_set_accept_state` 或 `SSL_set_connect_state` 补齐，最后统一进入 `SSL_do_handshake`。这解释了为什么忘记设置状态时握手仍能按预期方向启动。

### 10. ssl_method_st 的方法表结构

原文件 `ssl/ssl_local.h` L491-528：
```c
struct ssl_method_st {
    int version;
    unsigned flags;
    uint64_t mask;
    SSL *(*ssl_new)(SSL_CTX *ctx);
    void (*ssl_free)(SSL *s);
    int (*ssl_reset)(SSL *s);
    int (*ssl_init)(SSL *s);
    int (*ssl_clear)(SSL *s);
    void (*ssl_deinit)(SSL *s);
    int (*ssl_accept)(SSL *s);
    int (*ssl_connect)(SSL *s);
    int (*ssl_read)(SSL *s, void *buf, size_t len, size_t *readbytes);
    int (*ssl_peek)(SSL *s, void *buf, size_t len, size_t *readbytes);
    int (*ssl_write)(SSL *s, const void *buf, size_t len, size_t *written);
    int (*ssl_shutdown)(SSL *s);
    int (*ssl_renegotiate)(SSL *s);
    int (*ssl_renegotiate_check)(SSL *s, int);
    int (*ssl_read_bytes)(SSL *s, uint8_t type, uint8_t *recvd_type,
        unsigned char *buf, size_t len, int peek,
        size_t *readbytes);
    int (*ssl_write_bytes)(SSL *s, uint8_t type, const void *buf_, size_t len,
        size_t *written);
    int (*ssl_dispatch_alert)(SSL *s);
    long (*ssl_ctrl)(SSL *s, int cmd, long larg, void *parg);
    long (*ssl_ctx_ctrl)(SSL_CTX *ctx, int cmd, long larg, void *parg);
    const SSL_CIPHER *(*get_cipher_by_char)(const unsigned char *ptr);
    int (*put_cipher_by_char)(const SSL_CIPHER *cipher, WPACKET *pkt,
        size_t *len);
    size_t (*ssl_pending)(const SSL *s);
    int (*num_ciphers)(void);
    const SSL_CIPHER *(*get_cipher)(unsigned ncipher);
    OSSL_TIME (*get_timeout)(void);
    const struct ssl3_enc_method *ssl3_enc; /* Extra TLS stuff */
    int (*ssl_version)(void);
    long (*ssl_callback_ctrl)(SSL *s, int cb_id, void (*fp)(void));
    long (*ssl_ctx_callback_ctrl)(SSL_CTX *s, int cb_id, void (*fp)(void));
};
```

`struct ssl_method_st` 以 `version`、`flags`、`mask` 描述协议版本与能力位，并列出一组函数指针：创建、释放、重置、初始化、清理、接受、连接、读、窥读、写、关闭、重协商、读字节、写字节、告警分发、控制与回调控制，以及按字符或序号取密码套件、待处理字节数、超时与 `ssl3_enc` 记录方法。方法表是 `SSL_new`、`SSL_accept`、`SSL_connect` 等入口的实际分派点，也是 QUIC 与 TLS 分流的实现位置。

### 11. ssl_verify_internal 的存储与上下文初始化

原文件 `ssl/ssl_cert.c` L427-471：
```c
static int ssl_verify_internal(SSL_CONNECTION *s, STACK_OF(X509) *sk, EVP_PKEY *rpk)
{
    X509 *x;
    int i = 0;
    X509_STORE *verify_store;
    X509_STORE_CTX *ctx = NULL;
    X509_VERIFY_PARAM *param;
    SSL_CTX *sctx;
#ifndef OPENSSL_NO_OCSP
    SSL *ssl;
    const int version1_3 = SSL_CONNECTION_IS_DTLS(s) ? DTLS1_3_VERSION : TLS1_3_VERSION;
#endif

    /* Something must be passed in */
    if ((sk == NULL || sk_X509_num(sk) == 0) && rpk == NULL)
        return 0;

    /* Only one can be set */
    if (sk != NULL && rpk != NULL)
        return 0;

    sctx = SSL_CONNECTION_GET_CTX(s);
    if (s->cert->verify_store)
        verify_store = s->cert->verify_store;
    else
        verify_store = sctx->cert_store;

    ctx = X509_STORE_CTX_new_ex(sctx->libctx, sctx->propq);
    if (ctx == NULL) {
        ERR_raise(ERR_LIB_SSL, ERR_R_X509_LIB);
        return 0;
    }

    if (sk != NULL) {
        x = sk_X509_value(sk, 0);
        if (!X509_STORE_CTX_init(ctx, verify_store, x, sk)) {
            ERR_raise(ERR_LIB_SSL, ERR_R_X509_LIB);
            goto end;
        }
    } else {
        if (!X509_STORE_CTX_init_rpk(ctx, verify_store, rpk)) {
            ERR_raise(ERR_LIB_SSL, ERR_R_X509_LIB);
            goto end;
        }
    }
```

验证入口要求证书栈或原始公钥二者之一非空且不能同时给出，否则直接返回 0；验证存储优先取连接级的 `cert->verify_store`，否则回退到上下文的 `cert_store`。随后用上下文的库上下文与属性查询串创建 `X509_STORE_CTX`，按证书链或原始公钥分别调用 `X509_STORE_CTX_init` 与 `X509_STORE_CTX_init_rpk`，失败统一抛 `ERR_R_X509_LIB`。

### 12. 默认参数、回调与验证结果回填

原文件 `ssl/ssl_cert.c` L516-551：
```c
    X509_STORE_CTX_set_default(ctx, s->server ? "ssl_client" : "ssl_server");
    /*
     * Anything non-default in "s->param" should overwrite anything in the ctx.
     */
    X509_VERIFY_PARAM_set1(param, s->param);

    if (s->verify_callback)
        X509_STORE_CTX_set_verify_cb(ctx, s->verify_callback);

    if (sctx->app_verify_callback != NULL) {
        i = sctx->app_verify_callback(ctx, sctx->app_verify_arg);
    } else {
        i = X509_verify_cert(ctx);
        /* We treat an error in the same way as a failure to verify */
        if (i < 0)
            i = 0;
    }

    s->verify_result = X509_STORE_CTX_get_error(ctx);
    OSSL_STACK_OF_X509_free(s->verified_chain);
    s->verified_chain = NULL;

    if (sk != NULL && X509_STORE_CTX_get0_chain(ctx) != NULL) {
        s->verified_chain = X509_STORE_CTX_get1_chain(ctx);
        if (s->verified_chain == NULL) {
            ERR_raise(ERR_LIB_SSL, ERR_R_X509_LIB);
            i = 0;
        }
    }

    /* Move peername from the store context params to the SSL handle's */
    X509_VERIFY_PARAM_move_peername(s->param, param);

end:
    X509_STORE_CTX_free(ctx);
    return i;
```

第 516 行按角色设置默认目的：服务端验证客户端时用 `ssl_client`，客户端验证服务端时用 `ssl_server`；随后用连接级参数覆盖上下文参数，并在存在连接级回调时设置验证回调。应用层若注册了 `app_verify_callback` 则由它决定结果，否则调用 `X509_verify_cert`，并把负返回值同样视为失败。验证后把错误码写入 `s->verify_result`，重建 `verified_chain`，并把对端名称从存储上下文参数迁移到连接参数。

### 13. ssl_conf 的 VerifyMode 取值表

原文件 `ssl/ssl_conf.c` L421-439：
```c
static int cmd_VerifyMode(SSL_CONF_CTX *cctx, const char *value)
{
    static const ssl_flag_tbl ssl_vfy_list[] = {
        SSL_FLAG_VFY_CLI("Peer", SSL_VERIFY_PEER),
        SSL_FLAG_VFY_SRV("Request", SSL_VERIFY_PEER),
        SSL_FLAG_VFY_SRV("Require",
            SSL_VERIFY_PEER | SSL_VERIFY_FAIL_IF_NO_PEER_CERT),
        SSL_FLAG_VFY_SRV("Once", SSL_VERIFY_PEER | SSL_VERIFY_CLIENT_ONCE),
        SSL_FLAG_VFY_SRV("RequestPostHandshake",
            SSL_VERIFY_PEER | SSL_VERIFY_POST_HANDSHAKE),
        SSL_FLAG_VFY_SRV("RequirePostHandshake",
            SSL_VERIFY_PEER | SSL_VERIFY_POST_HANDSHAKE | SSL_VERIFY_FAIL_IF_NO_PEER_CERT),
    };
    if (value == NULL)
        return -3;
    cctx->tbl = ssl_vfy_list;
    cctx->ntbl = OSSL_NELEM(ssl_vfy_list);
    return CONF_parse_list(value, ',', 1, ssl_set_option_list, cctx);
}
```

`cmd_VerifyMode` 定义配置串可用的验证模式：客户端侧只有 `Peer` 对应 `SSL_VERIFY_PEER`；服务端侧 `Request` 为 `SSL_VERIFY_PEER`，`Require` 追加 `SSL_VERIFY_FAIL_IF_NO_PEER_CERT`，`Once` 追加 `SSL_VERIFY_CLIENT_ONCE`，另有 `RequestPostHandshake` 与 `RequirePostHandshake` 两个握手后认证变体。取值经 `CONF_parse_list` 解析，说明配置串与头文件常量是同一组语义。

### 14. ssl.h.in 的验证模式常量

原文件 `include/openssl/ssl.h.in` L1158-1166：
```c
/*
 * use either SSL_VERIFY_NONE or SSL_VERIFY_PEER, the last 3 options are
 * 'ored' with SSL_VERIFY_PEER if they are desired
 */
#define SSL_VERIFY_NONE 0x00
#define SSL_VERIFY_PEER 0x01
#define SSL_VERIFY_FAIL_IF_NO_PEER_CERT 0x02
#define SSL_VERIFY_CLIENT_ONCE 0x04
#define SSL_VERIFY_POST_HANDSHAKE 0x08
```

公共头文件给出五个验证模式常量：`SSL_VERIFY_NONE` 为 0x00，`SSL_VERIFY_PEER` 为 0x01，`SSL_VERIFY_FAIL_IF_NO_PEER_CERT` 为 0x02，`SSL_VERIFY_CLIENT_ONCE` 为 0x04，`SSL_VERIFY_POST_HANDSHAKE` 为 0x08；上方注释说明只应使用前两个，后三个需要与 `SSL_VERIFY_PEER` 按位或。客户端状态机第 2714-2735 行说明实现上只要设置了任意标志就会触发验证，这是文档声明与实现行为之间的一处已知差异。

## 三、初始化、错误队列、内存与配置装载

### 15. OPENSSL_init_crypto 的快速路径与基础初始化

原文件 `crypto/init.c` L348-395：
```c
int OPENSSL_init_crypto(uint64_t opts, const OPENSSL_INIT_SETTINGS *settings)
{
    uint64_t tmp;
    uint64_t optsdone_bits = opts;
    int aloaddone = 0;

    /* Applications depend on 0 being returned when cleanup was already done */
    if (ossl_unlikely(stopped)) {
        if (!(opts & OPENSSL_INIT_BASE_ONLY))
            ERR_raise(ERR_LIB_CRYPTO, ERR_R_INIT_FAIL);
        return 0;
    }

    /*
     * We ignore failures from this function. It is probably because we are
     * on a platform that doesn't support lockless atomic loads (we may not
     * have created optsdone_lock yet so we can't use it). This is just an
     * optimisation to skip the full checks in this function if we don't need
     * to, so we carry on regardless in the event of failure.
     *
     * There could be a race here with other threads, so that optsdone has not
     * been updated yet, even though the options have in fact been initialised.
     * This doesn't matter - it just means we will run the full function
     * unnecessarily - but all the critical code is contained in RUN_ONCE
     * functions anyway so we are safe.
     */
    if (ossl_likely(CRYPTO_atomic_load(&optsdone, &tmp, NULL))) {
        if ((tmp & opts) == opts)
            return 1;
        aloaddone = 1;
    }

    /*
     * At some point we should look at this function with a view to moving
     * most/all of this into OSSL_LIB_CTX.
     *
     * When the caller specifies OPENSSL_INIT_BASE_ONLY, that should be the
     * *only* option specified.  With that option we return immediately after
     * doing the requested limited initialization.
     *
     * If we remain the only caller of err_shelve_state() the recursion should
     * perhaps be removed, but if in doubt, it can be left in place.
     */
    if (ossl_unlikely(!RUN_ONCE(&base, ossl_init_base)))
        return 0;

    if (opts & OPENSSL_INIT_BASE_ONLY)
        return 1;
```

`OPENSSL_init_crypto` 在库已清理后返回 0（除非只请求 `OPENSSL_INIT_BASE_ONLY`），随后尝试用原子读取判断所需选项是否已完成，完成则直接返回 1；否则执行一次性的基础初始化 `ossl_init_base`，失败返回 0，若只请求基础初始化则到此返回。注释说明原子读取失败只是失去优化，关键初始化仍由一次性函数保证。

### 16. 错误队列的清空与弹出

原文件 `crypto/err/err.c` L330-355：
```c
void ERR_clear_error(void)
{
    int i;
    ERR_STATE *es;

    es = ossl_err_get_state_int(0);
    if (es == NULL)
        return;

    for (i = 0; i < ERR_NUM_ERRORS; i++) {
        err_clear(es, i, 0);
    }
    es->top = es->bottom = 0;
}

unsigned long ERR_get_error(void)
{
    return get_error_values(EV_POP, NULL, NULL, NULL, NULL, NULL);
}

unsigned long ERR_get_error_all(const char **file, int *line,
    const char **func,
    const char **data, int *flags)
{
    return get_error_values(EV_POP, file, line, func, data, flags);
}
```

`ERR_clear_error` 取线程局部错误状态，遍历 `ERR_NUM_ERRORS` 个槽位逐个清除并把栈顶与栈底复位为空；取不到状态时直接返回。`ERR_get_error` 与 `ERR_get_error_all` 都通过 `get_error_values` 以弹出方式取错误，后者额外带回文件名、行号、函数名与附加数据。握手代码里常见的 `ERR_set_mark` 与 `ERR_pop_to_mark` 正是建立在这种队列语义之上。

### 17. 错误状态的保存与接管

原文件 `crypto/err/err_save.c` L24-42：
```c
void OSSL_ERR_STATE_save(ERR_STATE *es)
{
    int i;
    ERR_STATE *thread_es;

    if (es == NULL)
        return;

    for (i = 0; i < ERR_NUM_ERRORS; i++)
        err_clear(es, i, 1);

    thread_es = ossl_err_get_state_int(1);
    if (thread_es == NULL)
        return;

    memcpy(es, thread_es, sizeof(*es));
    /* Taking over the pointers, just clear the thread state. */
    memset(thread_es, 0, sizeof(*thread_es));
}
```

`OSSL_ERR_STATE_save` 先清空传入的目标状态，再取线程局部状态；若线程状态不可用则返回，否则用整块拷贝接管指针并把线程状态清零。注释明确这是接管指针而非复制内容，因此保存之后线程错误队列即被转移，调用方需要自行恢复。

### 18. 内存函数替换的窗口

原文件 `crypto/mem.c` L62-87：
```c
int CRYPTO_set_mem_functions(CRYPTO_malloc_fn malloc_fn,
    CRYPTO_realloc_fn realloc_fn,
    CRYPTO_free_fn free_fn)
{
    if (!allow_customize)
        return 0;
    if (malloc_fn != NULL)
        malloc_impl = malloc_fn;
    if (realloc_fn != NULL)
        realloc_impl = realloc_fn;
    if (free_fn != NULL)
        free_impl = free_fn;
    return 1;
}

void CRYPTO_get_mem_functions(CRYPTO_malloc_fn *malloc_fn,
    CRYPTO_realloc_fn *realloc_fn,
    CRYPTO_free_fn *free_fn)
{
    if (malloc_fn != NULL)
        *malloc_fn = malloc_impl;
    if (realloc_fn != NULL)
        *realloc_fn = realloc_impl;
    if (free_fn != NULL)
        *free_fn = free_impl;
}
```

`CRYPTO_set_mem_functions` 只在 `allow_customize` 为真时生效，否则直接返回 0；三个函数指针各自按非空参数覆盖默认实现，替换后返回 1。对应的取值函数把当前实现写回调用方。这说明自定义内存分配器只能在首次分配之前安装，属于一次性配置边界。

### 19. ex_data 索引分配与保留的零号槽

原文件 `crypto/ex_data.c` L148-200：
```c
int ossl_crypto_get_ex_new_index_ex(OSSL_LIB_CTX *ctx, int class_index,
    long argl, void *argp,
    CRYPTO_EX_new *new_func,
    CRYPTO_EX_dup *dup_func,
    CRYPTO_EX_free *free_func,
    int priority)
{
    int toret = -1;
    EX_CALLBACK *a;
    EX_CALLBACKS *ip;
    OSSL_EX_DATA_GLOBAL *global = ossl_lib_ctx_get_ex_data_global(ctx);

    if (global == NULL)
        return -1;

    ip = get_and_lock(global, class_index, 0);
    if (ip == NULL)
        return -1;

    if (ip->meth == NULL) {
        ip->meth = sk_EX_CALLBACK_new_null();
        /* We push an initial value on the stack because the SSL
         * "app_data" routines use ex_data index zero.  See RT 3710. */
        if (ip->meth == NULL
            || !sk_EX_CALLBACK_push(ip->meth, NULL)) {
            sk_EX_CALLBACK_free(ip->meth);
            ip->meth = NULL;
            ERR_raise(ERR_LIB_CRYPTO, ERR_R_CRYPTO_LIB);
            goto err;
        }
    }

    a = (EX_CALLBACK *)OPENSSL_malloc(sizeof(*a));
    if (a == NULL)
        goto err;
    a->argl = argl;
    a->argp = argp;
    a->new_func = new_func;
    a->dup_func = dup_func;
    a->free_func = free_func;
    a->priority = priority;

    if (!sk_EX_CALLBACK_push(ip->meth, NULL)) {
        ERR_raise(ERR_LIB_CRYPTO, ERR_R_CRYPTO_LIB);
        OPENSSL_free(a);
        goto err;
    }
    toret = sk_EX_CALLBACK_num(ip->meth) - 1;
    (void)sk_EX_CALLBACK_set(ip->meth, toret, a);

err:
    CRYPTO_THREAD_unlock(global->ex_data_lock);
    return toret;
```

`ossl_crypto_get_ex_new_index_ex` 先从库上下文取得全局 ex_data 结构并加锁，缺失即返回 -1；首次为某类对象建立回调栈时会先压入一个空槽，注释说明 SSL 的应用数据例程占用零号索引。回调结构记录参数、三个回调函数与优先级，最终以栈长度减一作为索引返回，失败路径统一解锁。

### 20. 配置装载的三种入口

原文件 `crypto/conf/conf_lib.c` L251-284：
```c
int NCONF_load(CONF *conf, const char *file, long *eline)
{
    if (conf == NULL) {
        ERR_raise(ERR_LIB_CONF, CONF_R_NO_CONF);
        return 0;
    }

    return conf->meth->load(conf, file, eline);
}

#ifndef OPENSSL_NO_STDIO
int NCONF_load_fp(CONF *conf, FILE *fp, long *eline)
{
    BIO *btmp;
    int ret;
    if ((btmp = BIO_new_fp(fp, BIO_NOCLOSE)) == NULL) {
        ERR_raise(ERR_LIB_CONF, ERR_R_BUF_LIB);
        return 0;
    }
    ret = NCONF_load_bio(conf, btmp, eline);
    BIO_free(btmp);
    return ret;
}
#endif

int NCONF_load_bio(CONF *conf, BIO *bp, long *eline)
{
    if (conf == NULL) {
        ERR_raise(ERR_LIB_CONF, CONF_R_NO_CONF);
        return 0;
    }

    return conf->meth->load_bio(conf, bp, eline);
}
```

`NCONF_load`、`NCONF_load_fp` 与 `NCONF_load_bio` 都把实际装载委托给 `conf->meth` 指向的方法；空配置对象统一抛 `CONF_R_NO_CONF` 并返回 0。文件指针入口会先包装成 `BIO_s_file` 的 BIO 再走 BIO 版本，装载失败时返回 0。这三个入口决定了配置文件、文件指针与 BIO 三种输入路径的共同错误边界。
