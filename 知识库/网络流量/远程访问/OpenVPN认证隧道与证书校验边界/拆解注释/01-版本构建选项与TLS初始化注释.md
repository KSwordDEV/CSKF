# OpenVPN 版本构建、选项解析与 TLS 初始化注释

本篇围绕 OpenVPN 标签 `v2.7.9` 固定提交中的 README 与许可声明、版本脚本、Autoconf 版本派生、CMake 配置模板与源文件清单、选项默认值、客户端证书与用户认证选项、指纹与证书名称约束、CRL 与 TLS 验证脚本、cross-option 约束、无 CA 指纹判定、内联文件读取、推送选项过滤、TLS 上下文初始化、`tls_options` 填充与插件配置导入，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 OpenVPN、OpenSSL、mbedTLS、构建工具或任何依赖，未运行任何配置解析或握手；全部机制判断未执行、未实测。行号均相对 `上游原文/openvpn-v2.7.9/`。本篇节选 21 处。

## 一、版本声明、许可与构建能力

### 1. README 的构建与项目入口说明

原文件 `README` L1-40：
```text
OpenVPN -- A Secure tunneling daemon

Copyright (C) 2002-2026 OpenVPN Inc. This program is free software;
you can redistribute it and/or modify
it under the terms of the GNU General Public License version 2
as published by the Free Software Foundation.

*************************************************************************

To get the latest release of OpenVPN, go to:

	https://openvpn.net/community-downloads/

To Build and Install,

	tar -zxf openvpn-<version>.tar.gz
	cd openvpn-<version>
	./configure
	make
	make install

or see the file INSTALL for more info.

For information on how to build OpenVPN on/for Windows with MinGW
or MSVC see README.cmake.md.

*************************************************************************

For detailed information on OpenVPN, including examples, see the man page
  http://openvpn.net/man.html

For a sample VPN configuration, see
  http://openvpn.net/howto.html

To report an issue, see
  https://github.com/OpenVPN/openvpn/issues/new

For a description of OpenVPN's underlying protocol,
  see the file ssl.h included in the source distribution.

```

README 开头声明 OpenVPN 为安全隧道守护进程，版权年份 2002-2026 归 OpenVPN Inc，适用 GNU GPL 第 2 版；随后给出发布页、源码包解压与 `./configure`、`make`、`make install` 构建步骤，Windows 构建参考 `README.cmake.md`，并指向手册、配置示例、问题反馈与 `ssl.h` 协议说明。该文件是构建方式与上游入口的静态声明，不代表本专题执行过任何构建步骤。

### 2. COPYING 的许可、商标与链接例外

原文件 `COPYING` L1-45：
```text
OpenVPN (TM) -- An Open Source VPN daemon

Copyright (C) 2002-2026 OpenVPN Inc <sales@openvpn.net>

This distribution contains multiple components, some
of which fall under different licenses.  By using OpenVPN
or any of the bundled components enumerated below, you
agree to be bound by the conditions of the license for
each respective component.

OpenVPN trademark
-----------------

  "OpenVPN" is a trademark of OpenVPN Inc


OpenVPN license:
----------------

  OpenVPN is distributed under the GPL license version 2.

  Special exception for linking OpenVPN with OpenSSL:

  In addition, as a special exception, OpenVPN Inc gives
  permission to link the code of this program with the OpenSSL
  library (or with modified versions of OpenSSL that use the same
  license as OpenSSL), and distribute linked combinations including
  the two.  You must obey the GNU General Public License in all
  respects for all of the code used other than OpenSSL.  If you modify
  this file, you may extend this exception to your version of the
  file, but you are not obligated to do so.  If you do not wish to
  do so, delete this exception statement from your version.

Apache2 linking exception:
---------------------------
  In addition, as a special exception, OpenVPN Inc and the
  contributors give permission to link the code of this program to
  libraries (the "Libraries") licensed under the Apache License
  version 2.0 (this work and any linked library the "Combined Work")
  and copy and distribute the Combined Work without an obligation to
  license the Libraries under the GNU General Public License v2
  (GPL-2.0) as required by Section 2 of the GPL-2.0, and without an
  obligation to refrain from imposing any additional restrictions in
  the Apache License version 2 that are not in the GPL-2.0, as
  required by Section 6 of the GPL-2.0.  You must comply with the
```

COPYING 说明发行包包含多个组件，各自适用不同许可；OpenVPN 本身以 GPL 第 2 版分发，并给出 OpenSSL 链接例外与 Apache 2.0 链接例外。OpenSSL 例外允许将程序与 OpenSSL 或同许可修改版链接并分发组合，但其余代码仍须遵守 GPL；Apache 2.0 例外允许与 Apache 2.0 库链接并分发组合而无需将库改为 GPL-2.0。文件同时声明 OpenVPN 是 OpenVPN Inc 的商标。

### 3. version.m4 的版本号定义

原文件 `version.m4` L1-15：
```m4
dnl define the OpenVPN version
define([PRODUCT_NAME], [OpenVPN])
define([PRODUCT_TARNAME], [openvpn])
define([PRODUCT_VERSION_MAJOR], [2])
define([PRODUCT_VERSION_MINOR], [7])
define([PRODUCT_VERSION_PATCH], [.9])
m4_append([PRODUCT_VERSION], [PRODUCT_VERSION_MAJOR])
m4_append([PRODUCT_VERSION], [PRODUCT_VERSION_MINOR], [[.]])
m4_append([PRODUCT_VERSION], [PRODUCT_VERSION_PATCH], [[]])
define([PRODUCT_BUGREPORT], [openvpn-users@lists.sourceforge.net])
define([PRODUCT_VERSION_RESOURCE], [2,7,9,0])
dnl define the TAP version
define([PRODUCT_TAP_WIN_COMPONENT_ID], [tap0901])
define([PRODUCT_TAP_WIN_MIN_MAJOR], [9])
define([PRODUCT_TAP_WIN_MIN_MINOR], [9])
```

`PRODUCT_NAME` 为 OpenVPN，`PRODUCT_TARNAME` 为 openvpn；主版本、次版本与补丁分别定义为 `2`、`7`、`.9`，通过 `m4_append` 拼出 `PRODUCT_VERSION`；Windows 资源版本为 `2,7,9,0`，TAP 组件 ID 为 `tap0901`，最低主次版本均为 9。该文件是固定版本 `v2.7.9` 的唯一版本定义源，`configure.ac` 与 CMake 脚本都引用它。

### 4. configure.ac 中的版本派生

原文件 `configure.ac` L20-50：
```m4
dnl  You should have received a copy of the GNU General Public License along
dnl  with this program; if not, see <https://www.gnu.org/licenses/>.

dnl Process this file with autoconf to produce a configure script.

AC_PREREQ(2.60)

m4_include(version.m4)
AC_INIT([PRODUCT_NAME], [PRODUCT_VERSION], [PRODUCT_BUGREPORT], [PRODUCT_TARNAME])
m4_include(compat.m4)
AC_DEFINE([OPENVPN_VERSION_RESOURCE], [PRODUCT_VERSION_RESOURCE], [Version in windows resource format])
AC_SUBST([OPENVPN_VERSION_MAJOR], [PRODUCT_VERSION_MAJOR], [OpenVPN major version])
AC_SUBST([OPENVPN_VERSION_MINOR], [PRODUCT_VERSION_MINOR], [OpenVPN minor version])
AC_SUBST([OPENVPN_VERSION_PATCH], [PRODUCT_VERSION_PATCH], [OpenVPN patch level - may be a string or integer])
AC_DEFINE([OPENVPN_VERSION_MAJOR], [PRODUCT_VERSION_MAJOR], [OpenVPN major version - integer])
AC_DEFINE([OPENVPN_VERSION_MINOR], [PRODUCT_VERSION_MINOR], [OpenVPN minor version - integer])
AC_DEFINE([OPENVPN_VERSION_PATCH], ["PRODUCT_VERSION_PATCH"], [OpenVPN patch level - may be a string or integer])

AC_CONFIG_AUX_DIR([.])
AC_CONFIG_HEADERS([config.h include/openvpn-plugin.h])
AC_CONFIG_SRCDIR([src/openvpn/syshead.h])
AC_CONFIG_MACRO_DIR([m4])

# This foreign option prevents autoreconf from overriding our COPYING and
# INSTALL targets:
AM_INIT_AUTOMAKE(foreign subdir-objects 1.16) dnl NB: Do not [quote] this parameter.
AM_SILENT_RULES([yes])
AC_CANONICAL_HOST
AC_PROG_CC
# AC_PROG_CC doesn't output any useful information
AC_MSG_CHECKING([compiler version])
```

文件在第 27 行包含 `version.m4`，第 28 行用 `AC_INIT` 以产品名、产品版本、问题反馈地址与包名初始化；第 30-33 行把 Windows 资源版本、主次版本与补丁导出为 `AC_SUBST` 变量，第 34-36 行再以 `AC_DEFINE` 生成整数或字符串宏。第 38-41 行设置配置辅助目录、配置头 `config.h` 与 `include/openvpn-plugin.h`、源目录与 m4 宏目录。该段说明编译期版本宏来自同一份 `version.m4`。

### 5. CMake 配置模板中的能力开关

原文件 `config.h.cmake.in` L1-56：
```c

/* Configuration settings */
#define CONFIGURE_DEFINES "N/A"

/* Enable async push */
#cmakedefine ENABLE_ASYNC_PUSH

/* Use mbed TLS library */
#cmakedefine ENABLE_CRYPTO_MBEDTLS

/* Use Openssl */
#cmakedefine ENABLE_CRYPTO_OPENSSL

/* Use wolfSSL crypto library */
#cmakedefine ENABLE_CRYPTO_WOLFSSL

/* Enable shared data channel offload */
#cmakedefine ENABLE_DCO

/* Enable debugging support (needed for verb>=4) */
#define ENABLE_DEBUG 1

/* Enable internal fragmentation support */
#define ENABLE_FRAGMENT 1

/* Enable linux data channel offload */
#cmakedefine ENABLE_LINUXDCO

/* Enable LZ4 compression library */
#cmakedefine ENABLE_LZ4

/* Enable LZO compression library */
#cmakedefine ENABLE_LZO

/* Enable dns-updown script hook */
#cmakedefine ENABLE_DNS_UPDOWN

/* Enable NTLMv2 proxy support */
#define ENABLE_NTLM 1

/* Enable management server capability */
#define ENABLE_MANAGEMENT 1

/* Enable OFB and CFB cipher modes */
#define ENABLE_OFB_CFB_MODE

/* Enable PKCS11 */
#cmakedefine ENABLE_PKCS11

/* Enable plug-in support */
#define ENABLE_PLUGIN 1

/* Enable TCP Server port sharing */
#cmakedefine ENABLE_PORT_SHARE

/* SELinux support */
```

模板以 `#cmakedefine` 声明可选能力：`ENABLE_ASYNC_PUSH`、`ENABLE_CRYPTO_MBEDTLS`、`ENABLE_CRYPTO_OPENSSL`、`ENABLE_CRYPTO_WOLFSSL`、`ENABLE_DCO`、`ENABLE_LINUXDCO`、`ENABLE_LZ4`、`ENABLE_LZO`、`ENABLE_DNS_UPDOWN`、`ENABLE_PKCS11`、`ENABLE_PORT_SHARE` 等；同时无条件定义 `ENABLE_DEBUG 1`、`ENABLE_FRAGMENT 1`、`ENABLE_NTLM 1`、`ENABLE_MANAGEMENT 1`、`ENABLE_OFB_CFB_MODE`、`ENABLE_PLUGIN 1`。这解释了源码中管理接口、插件、异步推送与 DCO 分支的编译前提；具体二进制是否启用某宏仍取决于实际构建配置。

### 6. Makefile.am 的源文件清单与宏定义

原文件 `src/openvpn/Makefile.am` L34-95：
```makefile
	-DPLUGIN_LIBDIR=\"${plugindir}\" \
	-DDEFAULT_DNS_UPDOWN=\"${scriptdir}/dns-updown\"

if WIN32
# we want unicode entry point but not the macro
AM_CFLAGS += -municode -UUNICODE
endif

sbin_PROGRAMS = openvpn

openvpn_SOURCES = \
	argv.c argv.h \
	auth_token.c auth_token.h \
	base64.c base64.h \
	basic.h \
	buffer.c buffer.h \
	circ_list.h \
	clinat.c clinat.h \
	common.h \
	comp.c comp.h compstub.c \
	comp-lz4.c comp-lz4.h \
	crypto.c crypto.h crypto_backend.h \
	crypto_openssl.c crypto_openssl.h \
	crypto_mbedtls_legacy.c crypto_mbedtls_legacy.h \
	crypto_mbedtls.c crypto_mbedtls.h \
	crypto_epoch.c crypto_epoch.h \
	dco.c dco.h dco_internal.h \
	dco_freebsd.c dco_freebsd.h \
	dco_linux.c dco_linux.h \
	dco_win.c dco_win.h \
	dhcp.c dhcp.h \
	dns.c dns.h \
	domain_helper.h \
	env_set.c env_set.h \
	errlevel.h \
	error.c error.h \
	event.c event.h \
	fdmisc.c fdmisc.h \
	forward.c forward.h \
	fragment.c fragment.h \
	gremlin.c gremlin.h \
	helper.c helper.h \
	httpdigest.c httpdigest.h \
	lladdr.c lladdr.h \
	init.c init.h \
	integer.h \
	interval.c interval.h \
	list.c list.h \
	lzo.c lzo.h \
	manage.c manage.h \
	mbuf.c mbuf.h \
	memdbg.h \
	misc.c misc.h \
	ovpn_dco_freebsd.h \
	ovpn_dco_linux.h \
	ovpn_dco_win.h \
	platform.c platform.h \
	console.c console.h console_builtin.c console_systemd.c \
	mbedtls_compat.h \
	mroute.c mroute.h \
	mss.c mss.h \
	mtcp.c mtcp.h \
```

第 34-35 行把插件目录与默认 `dns-updown` 脚本目录以 `-DPLUGIN_LIBDIR` 与 `-DDEFAULT_DNS_UPDOWN` 固化进编译参数；第 42 行声明 `sbin_PROGRAMS = openvpn`，第 44 行起的 `openvpn_SOURCES` 列出全部源文件，包括 `auth_token.c`、`crypto.c`、`crypto_openssl.c`、`crypto_mbedtls.c`、`crypto_epoch.c`、`dco.c` 及各平台 DCO、`init.c`、`manage.c` 等。该清单说明归档中哪些核心模块属于主程序构建输入，也显示本专题未归档的 `dco_linux.c` 等文件位于构建清单内。

## 二、选项默认值、认证与证书配置解析

### 7. 选项默认值与 X.509 用户名字段

原文件 `src/openvpn/options.c` L880-905：
```c
    o->renegotiate_bytes = -1;
    o->renegotiate_seconds = 3600;
    o->renegotiate_seconds_min = -1;
    o->handshake_window = 60;
    o->transition_window = 3600;
    o->tls_cert_profile = NULL;
    o->ecdh_curve = NULL;
    o->x509_username_field[0] = X509_USERNAME_FIELD_DEFAULT;
#ifdef ENABLE_PKCS11
    o->pkcs11_pin_cache_period = -1;
#endif /* ENABLE_PKCS11 */

    /* P2MP server context features */
    o->auth_token_generate = false;

    /* Set default --tmp-dir */
#ifdef _WIN32
    /* On Windows, find temp dir via environment variables */
    o->tmp_dir = win_get_tempdir();

    if (!o->tmp_dir)
    {
        /* Error out if we can't find a valid temporary directory, which should
         * be very unlikely. */
        msg(M_USAGE, "Could not find a suitable temporary directory."
                     " (GetTempPath() failed).  Consider using --tmp-dir");
```

`init_options()` 把 `renegotiate_bytes` 置 -1、`renegotiate_seconds` 置 3600、`renegotiate_seconds_min` 置 -1、`handshake_window` 置 60、`transition_window` 置 3600；`x509_username_field[0]` 取 `X509_USERNAME_FIELD_DEFAULT`，PKCS#11 PIN 缓存周期为 -1，`auth_token_generate` 默认为假。随后按平台设置 `tmp_dir`，Windows 通过 `win_get_tempdir()` 获取。该段决定后续所有认证窗口与超时的默认尺度。

### 8. verify-client-cert 与相关认证标志

原文件 `src/openvpn/options.c` L7432-7466：
```c
    else if (streq(p[0], "verify-client-cert") && !p[2])
    {
        VERIFY_PERMISSION(OPT_P_GENERAL);

        /* Reset any existing flags */
        options->ssl_flags &= ~SSLF_CLIENT_CERT_OPTIONAL;
        options->ssl_flags &= ~SSLF_CLIENT_CERT_NOT_REQUIRED;
        if (p[1])
        {
            if (streq(p[1], "none"))
            {
                options->ssl_flags |= SSLF_CLIENT_CERT_NOT_REQUIRED;
            }
            else if (streq(p[1], "optional"))
            {
                options->ssl_flags |= SSLF_CLIENT_CERT_OPTIONAL;
            }
            else if (!streq(p[1], "require"))
            {
                msg(msglevel,
                    "parameter to --verify-client-cert must be 'none', 'optional' or 'require'");
                goto err;
            }
        }
    }
    else if (streq(p[0], "username-as-common-name") && !p[1])
    {
        VERIFY_PERMISSION(OPT_P_GENERAL);
        options->ssl_flags |= SSLF_USERNAME_AS_COMMON_NAME;
    }
    else if (streq(p[0], "auth-user-pass-optional") && !p[1])
    {
        VERIFY_PERMISSION(OPT_P_GENERAL);
        options->ssl_flags |= SSLF_AUTH_USER_PASS_OPTIONAL;
    }
```

`--verify-client-cert` 只接受 `none`、`optional`、`require` 三种取值，解析前先清除 `SSLF_CLIENT_CERT_OPTIONAL` 与 `SSLF_CLIENT_CERT_NOT_REQUIRED`；`none` 置 `SSLF_CLIENT_CERT_NOT_REQUIRED`，`optional` 置 `SSLF_CLIENT_CERT_OPTIONAL`，`require` 不加标志，其他值报参数错误并跳到错误处理。`--username-as-common-name` 置 `SSLF_USERNAME_AS_COMMON_NAME`，`--auth-user-pass-optional` 置 `SSLF_AUTH_USER_PASS_OPTIONAL`。该段显示客户端证书要求与用户名映射在配置层如何落成标志位。

### 9. auth-user-pass-verify 与 auth-gen-token 参数解析

原文件 `src/openvpn/options.c` L7472-7533：
```c
    else if (streq(p[0], "auth-user-pass-verify") && p[1])
    {
        VERIFY_PERMISSION(OPT_P_SCRIPT);
        if (!no_more_than_n_args(msglevel, p, 3, NM_QUOTE_HINT))
        {
            goto err;
        }
        if (p[2])
        {
            if (streq(p[2], "via-env"))
            {
                options->auth_user_pass_verify_script_via_file = false;
            }
            else if (streq(p[2], "via-file"))
            {
                options->auth_user_pass_verify_script_via_file = true;
            }
            else
            {
                msg(msglevel,
                    "second parm to --auth-user-pass-verify must be 'via-env' or 'via-file'");
                goto err;
            }
        }
        else
        {
            msg(msglevel,
                "--auth-user-pass-verify requires a second parameter ('via-env' or 'via-file')");
            goto err;
        }
        set_user_script(options, &options->auth_user_pass_verify_script, p[1],
                        "auth-user-pass-verify", true);
    }
    else if (streq(p[0], "auth-gen-token"))
    {
        VERIFY_PERMISSION(OPT_P_GENERAL);
        options->auth_token_generate = true;
        options->auth_token_lifetime = p[1] ? positive_atoi(p[1], msglevel) : 0;

        for (int i = 2; i < MAX_PARMS && p[i] != NULL; i++)
        {
            /* the second parameter can be the renewal time */
            if (i == 2 && valid_integer(p[i], true))
            {
                options->auth_token_renewal = positive_atoi(p[i], msglevel);
            }
            else if (streq(p[i], "external-auth"))
            {
                options->auth_token_call_auth = true;
            }
            else
            {
                msg(msglevel, "Invalid argument to auth-gen-token: %s (%d)", p[i], i);
            }
        }
    }
    else if (streq(p[0], "auth-gen-token-secret") && p[1] && !p[2])
    {
        VERIFY_PERMISSION(OPT_P_GENERAL | OPT_P_INLINE);
        options->auth_token_secret_file = p[1];
        options->auth_token_secret_file_inline = is_inline;
    }
```

`--auth-user-pass-verify` 要求第二个参数必须为 `via-env` 或 `via-file`，否则报 `second parm ... must be 'via-env' or 'via-file'` 或缺少第二参数错误，随后通过 `set_user_script()` 注册脚本。`--auth-gen-token` 把 `auth_token_generate` 置真，第一参数解析为 lifetime（缺省 0），从索引 2 开始的参数中第二个位置若为整数则解析为 renewal，遇到 `external-auth` 置 `auth_token_call_auth`，其余值报 `Invalid argument to auth-gen-token`。`--auth-gen-token-secret` 记录密钥文件路径与是否内联。

### 10. verify-hash 与 peer-fingerprint 的互斥与摘要选择

原文件 `src/openvpn/options.c` L8668-8733：
```c
    else if ((streq(p[0], "verify-hash") && p[1] && !p[3])
             || (streq(p[0], "peer-fingerprint") && p[1] && !p[2]))
    {
        VERIFY_PERMISSION(OPT_P_GENERAL | OPT_P_INLINE);

        int verify_hash_depth = 0;
        if (streq(p[0], "verify-hash"))
        {
            msg(M_WARN, "DEPRECATED OPTION: The option --verify-hash is deprecated. "
                        "You should switch to the either use the level 1 certificate as "
                        "--ca option, use --tls-verify or use --peer-fingerprint");
            /* verify level 1 cert, i.e. the CA that signed the leaf cert */
            verify_hash_depth = 1;
        }

        options->verify_hash_algo = MD_SHA256;

        int digest_len = SHA256_DIGEST_LENGTH;

        if (options->verify_hash && options->verify_hash_depth != verify_hash_depth)
        {
            msg(msglevel,
                "ERROR: Setting %s not allowed. --verify-hash and"
                " --peer-fingerprint are mutually exclusive",
                p[0]);
            goto err;
        }

        if (streq(p[0], "verify-hash"))
        {
            if ((!p[2] && !is_inline) || (p[2] && streq(p[2], "SHA1")))
            {
                options->verify_hash_algo = MD_SHA1;
                digest_len = SHA_DIGEST_LENGTH;
            }
            else if (p[2] && !streq(p[2], "SHA256"))
            {
                msg(msglevel,
                    "invalid or unsupported hashing algorithm: %s "
                    "(only SHA1 and SHA256 are supported)",
                    p[2]);
                goto err;
            }
        }

        struct verify_hash_list *newlist;
        newlist = parse_hash_fingerprint_multiline(p[1], digest_len, msglevel, &options->gc);

        /* Append the new list to the end of our current list */
        if (!options->verify_hash)
        {
            options->verify_hash = newlist;
            options->verify_hash_depth = verify_hash_depth;
        }
        else
        {
            /* since both the old and new list can have multiple entries
             * we need to go to the end of one of them to concatenate them  */
            struct verify_hash_list *listend = options->verify_hash;
            while (listend->next)
            {
                listend = listend->next;
            }
            listend->next = newlist;
        }
    }
```

`--verify-hash` 被打印弃用告警，并把 `verify_hash_depth` 固定为 1；`--peer-fingerprint` 深度为 0。两者共享解析分支：若已存在指纹列表且深度不同，报 `--verify-hash and --peer-fingerprint are mutually exclusive`；默认算法为 SHA256，`--verify-hash` 在无第二参数且非内联或第二参数为 `SHA1` 时改用 SHA1，其它算法报 `only SHA1 and SHA256 are supported`。指纹经 `parse_hash_fingerprint_multiline()` 解析后追加到链表尾部，首次设置时记录深度。

### 11. crl-verify、tls-verify 与 tls-export-cert 解析

原文件 `src/openvpn/options.c` L8856-8880：
```c
    else if (streq(p[0], "crl-verify") && p[1] && ((p[2] && streq(p[2], "dir")) || !p[2]))
    {
        VERIFY_PERMISSION(OPT_P_GENERAL | OPT_P_INLINE);
        if (p[2] && streq(p[2], "dir"))
        {
            options->ssl_flags |= SSLF_CRL_VERIFY_DIR;
        }
        options->crl_file = p[1];
        options->crl_file_inline = is_inline;
    }
    else if (streq(p[0], "tls-verify") && p[1])
    {
        VERIFY_PERMISSION(OPT_P_SCRIPT);
        if (!no_more_than_n_args(msglevel, p, 2, NM_QUOTE_HINT))
        {
            goto err;
        }
        set_user_script(options, &options->tls_verify,
                        string_substitute(p[1], ',', ' ', &options->gc), "tls-verify", true);
    }
    else if (streq(p[0], "tls-export-cert") && p[1] && !p[2])
    {
        VERIFY_PERMISSION(OPT_P_SCRIPT);
        options->tls_export_peer_cert_dir = p[1];
    }
```

`--crl-verify` 在第二参数为 `dir` 时置 `SSLF_CRL_VERIFY_DIR`，并记录 CRL 文件路径与内联标志；`--tls-verify` 最多接受一个参数，把参数中的逗号替换为空格后交给 `set_user_script()`；`--tls-export-cert` 只接受一个目录并写入 `tls_export_peer_cert_dir`。三者的权限要求均为 `OPT_P_SCRIPT` 或 `OPT_P_GENERAL|OPT_P_INLINE`，显示脚本与内联材料在权限分类上的差别。

### 12. verify-x509-name 名称类型与 ns-cert-type

原文件 `src/openvpn/options.c` L8895-8943：
```c
    else if (streq(p[0], "verify-x509-name") && p[1] && strlen(p[1]) && !p[3])
    {
        int type = VERIFY_X509_SUBJECT_DN;
        VERIFY_PERMISSION(OPT_P_GENERAL);
        if (p[2])
        {
            if (streq(p[2], "subject"))
            {
                type = VERIFY_X509_SUBJECT_DN;
            }
            else if (streq(p[2], "name"))
            {
                type = VERIFY_X509_SUBJECT_RDN;
            }
            else if (streq(p[2], "name-prefix"))
            {
                type = VERIFY_X509_SUBJECT_RDN_PREFIX;
            }
            else
            {
                msg(msglevel, "unknown X.509 name type: %s", p[2]);
                goto err;
            }
        }
        options->verify_x509_type = type;
        options->verify_x509_name = p[1];
    }
    else if (streq(p[0], "ns-cert-type") && p[1] && !p[2])
    {
#ifdef ENABLE_CRYPTO_MBEDTLS
        msg(msglevel, "--ns-cert-type is not available with mbedtls.");
        goto err;
#else
        VERIFY_PERMISSION(OPT_P_GENERAL);
        if (streq(p[1], "server"))
        {
            options->ns_cert_type = NS_CERT_CHECK_SERVER;
        }
        else if (streq(p[1], "client"))
        {
            options->ns_cert_type = NS_CERT_CHECK_CLIENT;
        }
        else
        {
            msg(msglevel, "--ns-cert-type must be 'client' or 'server'");
            goto err;
        }
#endif /* ENABLE_CRYPTO_MBEDTLS */
    }
```

`--verify-x509-name` 默认类型为 `VERIFY_X509_SUBJECT_DN`，第二参数 `subject`、`name`、`name-prefix` 分别映射为完整 subject、RDN 与 RDN 前缀，未知类型报 `unknown X.509 name type`。`--ns-cert-type` 在 mbedtls 构建下直接报 `--ns-cert-type is not available with mbedtls.`；其它构建只接受 `server` 或 `client`，否则报 `--ns-cert-type must be 'client' or 'server'`。该段说明名称约束类型与后端可用性在解析期就已区分。

### 13. remote-cert-tls 的 KU/EKU 展开

原文件 `src/openvpn/options.c` L8964-8983：
```c
    else if (streq(p[0], "remote-cert-tls") && p[1] && !p[2])
    {
        VERIFY_PERMISSION(OPT_P_GENERAL);

        if (streq(p[1], "server"))
        {
            options->remote_cert_ku[0] = OPENVPN_KU_REQUIRED;
            options->remote_cert_eku = "TLS Web Server Authentication";
        }
        else if (streq(p[1], "client"))
        {
            options->remote_cert_ku[0] = OPENVPN_KU_REQUIRED;
            options->remote_cert_eku = "TLS Web Client Authentication";
        }
        else
        {
            msg(msglevel, "--remote-cert-tls must be 'client' or 'server'");
            goto err;
        }
    }
```

`--remote-cert-tls` 只接受 `server` 或 `client`：前者把 `remote_cert_ku[0]` 置 `OPENVPN_KU_REQUIRED`（表示要求 key usage 扩展存在）并把 `remote_cert_eku` 设为 `TLS Web Server Authentication`；后者同样要求 KU 扩展存在并把 EKU 设为 `TLS Web Client Authentication`；其他值报 `--remote-cert-tls must be 'client' or 'server'`。该解析把一条快捷选项展开为 KU 与 EKU 两个独立判定条件。

### 14. x509-username-field 的扩展支持检查

原文件 `src/openvpn/options.c` L9128-9141：
```c
    else if (streq(p[0], "x509-username-field") && p[1])
    {
        VERIFY_PERMISSION(OPT_P_GENERAL);
        for (size_t j = 1; j < MAX_PARMS && p[j] != NULL; ++j)
        {
            char *s = p[j];

            if (strncmp("ext:", s, 4) == 0 && !x509_username_field_ext_supported(s + 4))
            {
                msg(msglevel, "Unsupported x509-username-field extension: %s", s);
            }
            options->x509_username_field[j - 1] = p[j];
        }
    }
```

`--x509-username-field` 逐个保存字段名到 `x509_username_field`，最多 `MAX_PARMS` 项；对以 `ext:` 开头的字段调用 `x509_username_field_ext_supported()` 检查支持性，不支持时打印 `Unsupported x509-username-field extension`，但代码仍把该值写入数组，未在此处跳到错误分支。该细节显示扩展不支持的告警与后续校验可能分处不同阶段。

### 15. 服务端模式下的跨选项约束

原文件 `src/openvpn/options.c` L2594-2624：
```c
        if (options->ccd_exclusive && !options->client_config_dir)
        {
            msg(M_USAGE, "--ccd-exclusive must be used with --client-config-dir");
        }
        if (options->auth_token_generate && !options->renegotiate_seconds)
        {
            msg(M_USAGE, "--auth-gen-token needs a non-infinite "
                         "--renegotiate_seconds setting");
        }
        if (options->auth_token_generate && options->auth_token_renewal
            && options->auth_token_renewal < 2 * options->handshake_window)
        {
            msg(M_USAGE,
                "--auth-gen-token renewal time needs to be at least "
                " two times --hand-window (%d).",
                options->handshake_window);
        }
        if (!options->auth_user_pass_verify_script && !PLUGIN_OPTION_LIST(options)
            && !MAN_CLIENT_AUTH_ENABLED(options))
        {
            const char *use_err =
                "--%s must be used with --management-client-auth, an --auth-user-pass-verify script, or plugin";

            MUST_BE_FALSE(options->ssl_flags
                              & (SSLF_CLIENT_CERT_NOT_REQUIRED | SSLF_CLIENT_CERT_OPTIONAL),
                          "verify-client-cert none|optional");
            MUST_BE_FALSE(options->ssl_flags & SSLF_USERNAME_AS_COMMON_NAME,
                          "username-as-common-name");
            MUST_BE_FALSE(options->ssl_flags & SSLF_AUTH_USER_PASS_OPTIONAL,
                          "auth-user-pass-optional");
        }
```

`options_postprocess_verify_ce()` 在服务端模式检查：`--ccd-exclusive` 必须配合 `--client-config-dir`；`--auth-gen-token` 需要非零的 `renegotiate_seconds`；`auth_token_renewal` 必须不小于 `2 * handshake_window`，否则报 `renewal time needs to be at least two times --hand-window`。若未配置认证脚本、插件与管理接口客户端认证，则 `verify-client-cert none|optional`、`username-as-common-name`、`auth-user-pass-optional` 均被禁止。

### 16. 无 CA 指纹模式与令牌续期默认值

原文件 `src/openvpn/options.c` L3900-3970：
```c
    if (!o->ca_file && !o->ca_path && o->verify_hash && o->verify_hash_depth == 0)
    {
        msg(M_INFO, "Using certificate fingerprint to verify peer (no CA "
                    "option set). ");
        o->verify_hash_no_ca = true;
    }

    if (o->config && streq(o->config, "stdin") && o->remap_sigusr1 == SIGHUP)
    {
        msg(M_USAGE, "Options 'config stdin' and 'remap-usr1 SIGHUP' are "
                     "incompatible with each other.");
    }

    if (dco_enabled(o))
    {
        /* check if any option should force disabling DCO */
        o->disable_dco = !dco_check_option(D_DCO, o) || !dco_check_startup_option(D_DCO, o);
    }
#ifdef USE_COMP
    if (dco_enabled(o))
    {
        o->comp.flags |= COMP_F_ALLOW_NOCOMP_ONLY;
    }
#endif

#ifdef _WIN32
    if (dco_enabled(o))
    {
        o->windows_driver = DRIVER_DCO;
    }
    else
    {
        o->windows_driver = WINDOWS_DRIVER_TAP_WINDOWS6;
    }
#else  /* _WIN32 */
    if (dco_enabled(o) && o->dev_node)
    {
        msg(M_WARN, "Note: ignoring --dev-node as it has no effect when using "
                    "data channel offload");
        o->dev_node = NULL;
    }
#endif /* _WIN32 */

    /* this depends on o->windows_driver, which is set above */
    options_postprocess_mutate_invariant(o);

    /* check that compression settings in the options are okay */
    check_compression_settings_valid(&o->comp, M_USAGE);

    /*
     * Save certain parms before modifying options during connect, especially
     * when using --pull
     */
    if (o->pull)
    {
        dns_options_preprocess_pull(&o->dns_options);
    }
    else
    {
#if defined(_WIN32) || defined(TARGET_ANDROID)
        tuntap_options_postprocess_dns(o);
#else
        dhcp_options_postprocess_dns(o, es);
#endif
    }
    if (o->auth_token_generate && !o->auth_token_renewal)
    {
        o->auth_token_renewal = o->renegotiate_seconds;
    }
#if ENABLE_MANAGEMENT
    if (o->auth_user_pass_username_only && o->sc_info.challenge_text)
```

当未设置 `ca_file` 与 `ca_path`、已配置指纹且 `verify_hash_depth==0` 时，代码打印 `Using certificate fingerprint to verify peer (no CA option set).` 并置 `verify_hash_no_ca=true`；`config stdin` 与 `remap-usr1 SIGHUP` 互斥报错；启用 DCO 时检查选项是否强制禁用 DCO，Windows 驱动随 DCO 切换；第 3965-3968 行在启用令牌且未指定 renewal 时把 renewal 设为 `renegotiate_seconds`。该段是文档与实现差异的关键证据之一。

## 三、配置导入、推送过滤与 TLS 初始化

### 17. 内联文件读取与结束标记缺失错误

原文件 `src/openvpn/options_parse.c` L261-300：
```c
read_inline_file(struct in_src *is, const char *close_tag, int *num_lines, struct gc_arena *gc)
{
    char line[OPTION_LINE_SIZE];
    struct buffer buf = alloc_buf(8 * OPTION_LINE_SIZE);
    char *ret;
    bool endtagfound = false;

    while (in_src_get(is, line, sizeof(line)))
    {
        (*num_lines)++;
        char *line_ptr = line;
        /* Remove leading spaces */
        while (isspace(*line_ptr))
        {
            line_ptr++;
        }
        if (!strncmp(line_ptr, close_tag, strlen(close_tag)))
        {
            endtagfound = true;
            break;
        }
        if (!buf_safe(&buf, strlen(line) + 1))
        {
            /* Increase buffer size */
            struct buffer buf2 = alloc_buf(buf.capacity * 2);
            ASSERT(buf_copy(&buf2, &buf));
            buf_clear(&buf);
            free_buf(&buf);
            buf = buf2;
        }
        buf_printf(&buf, "%s", line);
    }
    if (!endtagfound)
    {
        msg(M_FATAL, "ERROR: Endtag %s missing", close_tag);
    }
    ret = string_alloc(BSTR(&buf), gc);
    buf_clear(&buf);
    free_buf(&buf);
    secure_memzero(line, sizeof(line));
```

`read_inline_file()` 逐行读取内联块，先跳过行首空白，再与传入的 `close_tag` 比较；遇到结束标记置 `endtagfound` 并跳出，否则按需把缓冲区容量翻倍并追加该行。读取结束仍未找到标记时以 `M_FATAL` 打印 `ERROR: Endtag %s missing`；最后复制字符串、清空缓冲并用 `secure_memzero()` 抹除行缓冲。该函数是内联证书、密钥与配置块的安全读取出口。

### 18. 推送选项标志检查与 pull-filter

原文件 `src/openvpn/options_util.c` L206-297：
```c
check_push_update_option_flags(char *line, int *i, unsigned int *flags)
{
    *flags = 0;
    bool opt_is_updatable = false;
    char c = line[*i];

    /* We check for '?' and '-' and
     * if they are present we skip them.
     */
    if (c == '-')
    {
        if (!(line)[*i + 1])
        {
            return false;
        }
        *flags |= PUSH_OPT_TO_REMOVE;
        c = (line)[++(*i)];
    }
    if (c == '?')
    {
        if (!(line)[*i + 1] || (line)[*i + 1] == '-')
        {
            return false;
        }
        *flags |= PUSH_OPT_OPTIONAL;
        c = (line)[++(*i)];
    }

    size_t len = strlen(&line[*i]);
    int count = sizeof(updatable_options) / sizeof(char *);
    for (int j = 0; j < count; ++j)
    {
        size_t opt_len = strlen(updatable_options[j]);
        if (len < opt_len)
        {
            continue;
        }
        if (!strncmp(&line[*i], updatable_options[j], opt_len)
            && (!line[*i + opt_len] || line[*i + opt_len] == ' '))
        {
            opt_is_updatable = true;
            break;
        }
    }

    if (!opt_is_updatable)
    {
        if (*flags & PUSH_OPT_OPTIONAL)
        {
            msg(D_PUSH, "Pushed dispensable option is not updatable: '%s'. Ignoring.", line);
        }
        else
        {
            msg(M_WARN, "Pushed option is not updatable: '%s'.", line);
            return false;
        }
    }

    return true;
}

bool
apply_pull_filter(const struct options *o, char *line)
{
    if (!o->pull_filter_list)
    {
        return true;
    }

    struct pull_filter *f;

    for (f = o->pull_filter_list->head; f; f = f->next)
    {
        if (f->type == PUF_TYPE_ACCEPT && strncmp(line, f->pattern, f->size) == 0)
        {
            msg(D_LOW, "Pushed option accepted by filter: '%s'", line);
            return true;
        }
        else if (f->type == PUF_TYPE_IGNORE && strncmp(line, f->pattern, f->size) == 0)
        {
            msg(D_PUSH, "Pushed option removed by filter: '%s'", line);
            *line = '\0';
            return true;
        }
        else if (f->type == PUF_TYPE_REJECT && strncmp(line, f->pattern, f->size) == 0)
        {
            msg(M_WARN, "Pushed option rejected by filter: '%s'.", line);
            return false;
        }
    }
    return true;
}
```

`check_push_update_option_flags()` 扫描行首 `-` 与 `?`，分别置 `PUSH_OPT_TO_REMOVE` 与 `PUSH_OPT_OPTIONAL`；再在 `updatable_options` 列表中按选项名与空格边界匹配，判断是否可更新。不可更新且带可选标志时只打印 `Pushed dispensable option is not updatable` 并忽略；否则打印 `Pushed option is not updatable` 并返回假。`apply_pull_filter()` 按 `pull_filter_list` 中的规则做接受或忽略匹配，未配置过滤器时默认接受。

### 19. TLS 上下文初始化与口令失败重试

原文件 `src/openvpn/init.c` L3155-3249：
```c
static void
do_init_crypto_tls_c1(struct context *c)
{
    const struct options *options = &c->options;

    if (!tls_ctx_initialised(c->c1.ks.ssl_ctx))
    {
        /*
         * Initialize the OpenSSL library's global
         * SSL context.
         */
        ASSERT(NULL == c->c1.ks.ssl_ctx);
        c->c1.ks.ssl_ctx = init_ssl(options, c->c0 && c->c0->uid_gid_chroot_set);
        if (!tls_ctx_initialised(c->c1.ks.ssl_ctx))
        {
            switch (auth_retry_get())
            {
                case AR_NONE:
                    msg(M_FATAL, "Error: private key password verification failed");
                    break;

                case AR_INTERACT:
                    ssl_purge_auth(false);
                    /* Intentional [[fallthrough]]; */

                case AR_NOINTERACT:
                    /* SOFT-SIGUSR1 -- Password failure error */
                    register_signal(c->sig, SIGUSR1, "private-key-password-failure");
                    break;

                default:
                    ASSERT(0);
            }
            return;
        }

        /*
         * BF-CBC is allowed to be used only when explicitly configured
         * as NCP-fallback or when NCP has been disabled or explicitly
         * allowed in the in ncp_ciphers list.
         * In all other cases do not attempt to initialize BF-CBC as it
         * may not even be supported by the underlying SSL library.
         *
         * Therefore, the key structure has to be initialized when:
         * - any non-BF-CBC cipher was selected; or
         * - BF-CBC is selected, NCP is enabled and fallback is enabled
         *   (BF-CBC will be the fallback).
         * - BF-CBC is in data-ciphers and we negotiate to use BF-CBC:
         *   If the negotiated cipher and options->ciphername are the
         *   same we do not reinit the cipher
         *
         * Note that BF-CBC will still be part of the OCC string to retain
         * backwards compatibility with older clients.
         */
        const char *ciphername = options->ciphername;
        if (streq(options->ciphername, "BF-CBC")
            && !tls_item_in_cipher_list("BF-CBC", options->ncp_ciphers)
            && !options->enable_ncp_fallback)
        {
            ciphername = "none";
        }

        /* Do not warn if the cipher is used only in OCC */
        bool warn = options->enable_ncp_fallback;
        init_key_type(&c->c1.ks.key_type, ciphername, options->authname, true, warn);

        /* initialize tls-auth/crypt/crypt-v2 key */
        do_init_tls_wrap_key(c);

        /* initialise auth-token crypto support */
        if (c->options.auth_token_generate)
        {
            auth_token_init_secret(&c->c1.ks.auth_token_key, c->options.auth_token_secret_file,
                                   c->options.auth_token_secret_file_inline);
        }

#if 0 /* was: #if ENABLE_INLINE_FILES --  Note that enabling this code will break restarts */
        if (options->priv_key_file_inline)
        {
            string_clear(c->options.priv_key_file_inline);
            c->options.priv_key_file_inline = NULL;
        }
#endif
    }
    else
    {
        msg(D_INIT_MEDIUM, "Re-using SSL/TLS context");

        /*
         * tls-auth/crypt key can be configured per connection block, therefore
         * we must reload it as it may have changed
         */
        do_init_tls_wrap_key(c);
    }
}
```

`do_init_crypto_tls_c1()` 在 SSL 上下文未初始化时调用 `init_ssl(options, c->c0 && c->c0->uid_gid_chroot_set)`，第二个参数表明进程是否已降权或 chroot；初始化失败时按 `auth_retry_get()` 分派：`AR_NONE` 以 `M_FATAL` 报 `Error: private key password verification failed`，`AR_INTERACT` 清除认证缓存后与 `AR_NOINTERACT` 一样登记 SIGUSR1 信号并附原因 `private-key-password-failure`。成功时按 BF-CBC 兼容规则决定密钥类型并初始化，装载 tls-auth/crypt/crypt-v2 密钥，并在启用 `--auth-gen-token` 时调用 `auth_token_init_secret()`；已初始化时仅重新装载 tls 包裹密钥。

### 20. tls_options 的证书、脚本与令牌字段填充

原文件 `src/openvpn/init.c` L3350-3398：
```c
    if (to.server && (c->mode == CM_CHILD_TCP || (c->mode == CM_P2P && options->ce.proto == PROTO_TCP_SERVER)))
    {
        to.xmit_hold = true;
    }

    to.verify_command = options->tls_verify;
    to.verify_x509_type = (options->verify_x509_type & 0xff);
    to.verify_x509_name = options->verify_x509_name;
    to.crl_file = options->crl_file;
    to.crl_file_inline = options->crl_file_inline;
    to.ssl_flags = options->ssl_flags;
    to.ns_cert_type = options->ns_cert_type;
    memcpy(to.remote_cert_ku, options->remote_cert_ku, sizeof(to.remote_cert_ku));
    to.remote_cert_eku = options->remote_cert_eku;
    to.verify_hash = options->verify_hash;
    to.verify_hash_algo = options->verify_hash_algo;
    to.verify_hash_depth = options->verify_hash_depth;
    to.verify_hash_no_ca = options->verify_hash_no_ca;
    memcpy(to.x509_username_field, options->x509_username_field, sizeof(to.x509_username_field));
    to.es = c->c2.es;
    to.net_ctx = &c->net_ctx;

#ifdef ENABLE_DEBUG
    to.gremlin = c->options.gremlin;
#endif

    to.plugins = c->plugins;

#ifdef ENABLE_MANAGEMENT
    to.mda_context = &c->c2.mda_context;
#endif

    to.auth_user_pass_verify_script = options->auth_user_pass_verify_script;
    to.auth_user_pass_verify_script_via_file = options->auth_user_pass_verify_script_via_file;
    to.client_crresponse_script = options->client_crresponse_script;
    to.tmp_dir = options->tmp_dir;
    to.export_peer_cert_dir = options->tls_export_peer_cert_dir;
    if (options->ccd_exclusive)
    {
        to.client_config_dir_exclusive = options->client_config_dir;
    }
    to.auth_user_pass_file = options->auth_user_pass_file;
    to.auth_user_pass_file_inline = options->auth_user_pass_file_inline;
    to.auth_user_pass_username_only = options->auth_user_pass_username_only;
    to.auth_token_generate = options->auth_token_generate;
    to.auth_token_lifetime = options->auth_token_lifetime;
    to.auth_token_renewal = options->auth_token_renewal;
    to.auth_token_call_auth = options->auth_token_call_auth;
    to.auth_token_key = c->c1.ks.auth_token_key;
```

`do_init_crypto_tls()` 在 TCP 服务端或 P2P TCP 服务端模式设置 `xmit_hold` 后，把 `verify_command`、`verify_x509_type`、`verify_x509_name`、`crl_file`、`crl_file_inline`、`ssl_flags`、`ns_cert_type`、`remote_cert_ku`、`remote_cert_eku`、`verify_hash`、`verify_hash_algo`、`verify_hash_depth`、`verify_hash_no_ca` 与 `x509_username_field` 写入 `tls_options`，随后写入认证脚本、CRL 响应脚本、临时目录、导出证书目录、独占 client-config-dir、认证文件与令牌生成、寿命、续期、外部认证与密钥。该段是命令行到运行时判定条件的唯一汇聚点。

### 21. 插件装载与插件配置导入

原文件 `src/openvpn/init.c` L4191-4233：
```c
void
init_plugins(struct context *c)
{
    if (c->options.plugin_list && !c->plugins)
    {
        c->plugins = plugin_list_init(c->options.plugin_list);
        c->plugins_owned = true;
    }
}

void
open_plugins(struct context *c, const bool import_options, int init_point)
{
    if (c->plugins && c->plugins_owned)
    {
        if (import_options)
        {
            struct plugin_return pr, config;
            plugin_return_init(&pr);
            plugin_list_open(c->plugins, c->options.plugin_list, &pr, c->c2.es, init_point);
            plugin_return_get_column(&pr, &config, "config");
            if (plugin_return_defined(&config))
            {
                int i;
                for (i = 0; i < config.n; ++i)
                {
                    unsigned int option_types_found = 0;
                    if (config.list[i] && config.list[i]->value)
                    {
                        options_string_import(
                            &c->options, config.list[i]->value, D_IMPORT_ERRORS | M_OPTERR,
                            OPT_P_DEFAULT & ~OPT_P_PLUGIN, &option_types_found, c->es);
                    }
                }
            }
            plugin_return_free(&pr);
        }
        else
        {
            plugin_list_open(c->plugins, c->options.plugin_list, NULL, c->c2.es, init_point);
        }
    }
}
```

`init_plugins()` 在存在 `plugin_list` 且尚未初始化时创建插件列表并标记归属；`open_plugins()` 在 `import_options` 为真时打开插件、读取返回的 `config` 列，并对每条配置调用 `options_string_import()`，导入权限掩码为 `OPT_P_DEFAULT & ~OPT_P_PLUGIN`，从而阻止插件再次导入插件自身选项；非导入路径仅调用 `plugin_list_open()`。该段显示插件不仅能参与认证，还能在装载阶段向选项集合注入配置。
