# sudo 版本许可、构建元数据与 sudoers 词法文法注释

本篇围绕 sudo 标签 `v1.9.17p2` 固定提交中的版本声明与许可头、根许可正文、README 与安全披露文本、顶层 Makefile 的安装属主与 sudoers 权限占位、sudoers 文法 token 与数据结构、别名表插入、flex 生成词法器的摘要/Defaults/命令/包含文件规则，摘取 1-based 行号区间原文并逐段导读。全部内容为静态阅读；未安装、未编译、未启动或执行 sudo、sudoers 插件、logsrvd、logsrvd 相关库、flex、bison、Autoconf、Make、测试套件或任何依赖，未解析任何真实 sudoers 文件，未读写任何策略、时间戳、日志或系统文件；全部机制判断未执行、未实测。行号均相对 `上游原文/sudo-v1.9.17p2/`。本篇节选 24 处。

## 一、版本声明、许可与构建元数据

### 1. configure.ac 版本声明与 SPDX 许可头

原文件 `configure.ac` L1-30：
```m4
dnl
dnl Use the top-level autogen.sh script to generate configure and config.h.in
dnl
dnl SPDX-License-Identifier: ISC
dnl
dnl Copyright (c) 1994-1996, 1998-2025 Todd C. Miller <Todd.Miller@sudo.ws>
dnl
dnl Permission to use, copy, modify, and distribute this software for any
dnl purpose with or without fee is hereby granted, provided that the above
dnl copyright notice and this permission notice appear in all copies.
dnl
dnl THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
dnl WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
dnl MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
dnl ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
dnl WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
dnl ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
dnl OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
dnl
AC_PREREQ([2.69])
AC_INIT([sudo], [1.9.17p2], [https://bugzilla.sudo.ws/], [sudo])
AC_CONFIG_HEADERS([config.h pathnames.h])
AC_CONFIG_SRCDIR([src/sudo.c])
AC_CONFIG_AUX_DIR([scripts])
dnl
dnl Variables that get substituted in the Makefile and man pages
dnl
AC_SUBST([PROGS], [sudo])dnl
AC_SUBST([SUDO_LDFLAGS])dnl
AC_SUBST([SUDOERS_LDFLAGS])dnl
```

文件头以 `dnl` 注释写明 `SPDX-License-Identifier: ISC`、1994-1996 与 1998-2025 的版权人以及 ISC 许可正文；第 20 至 21 行 `AC_PREREQ([2.69])` 与 `AC_INIT([sudo], [1.9.17p2], ...)` 给出包名、版本 1.9.17p2 与缺陷跟踪地址，是固定标签 `v1.9.17p2` 对应的源码版本声明位置。随后 `AC_CONFIG_HEADERS([config.h pathnames.h])`、`AC_CONFIG_SRCDIR([src/sudo.c])` 与 `AC_CONFIG_AUX_DIR([scripts])` 说明构建生成的头文件与辅助脚本目录，`AC_SUBST` 把 PROGS、SUDO_LDFLAGS 等替换到 Makefile。该段只作静态文本核对，未运行 autoconf 或 configure。

### 2. LICENSE.md 根许可正文与资助说明

原文件 `LICENSE.md` L1-20：
```text
Sudo is distributed under the following license:

    Copyright (c) 1994-1996, 1998-2025
        Todd C. Miller <Todd.Miller@sudo.ws>

    Permission to use, copy, modify, and distribute this software for any
    purpose with or without fee is hereby granted, provided that the above
    copyright notice and this permission notice appear in all copies.

    THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
    WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
    MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
    ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
    WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
    ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
    OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

    Sponsored in part by the Defense Advanced Research Projects
    Agency (DARPA) and Air Force Research Laboratory, Air Force
    Materiel Command, USAF, under agreement number F39502-99-1-0512.
```

开头声明 sudo 按下述许可分发，版权行为 1994-1996、1998-2025 的 Todd C. Miller；正文为 ISC 风格许可：允许为任何目的使用、复制、修改和分发，条件是在所有副本中保留版权声明与许可声明，随后是全大写免责条款与 DARPA、美国空军研究实验室的资助说明。该段只涵盖主许可，未包含第 22 行起关于 Python 插件绑定的另一段许可。本专题只引用文本、不解释再分发义务，也未运行任何许可检查工具。

### 3. README 的项目定位、构建入口与版权声明

原文件 `README.md` L1-45：
```text
## The sudo philosophy

Sudo is a program designed to allow a sysadmin to give limited root privileges
to users and log root activity.  The basic philosophy is to give as few
privileges as possible but still allow people to get their work done.

## Where to find sudo

Before building sudo, make sure you have the current version.  The
latest sudo may always be gotten via anonymous ftp from ftp.sudo.ws
in the directory /pub/sudo/ or from the sudo web site, https://www.sudo.ws/

The distribution is sudo-M.m.tar.gz where _M_ is the major version
number and _m_ is the minor version number.  Beta versions of sudo may
also be available.  If you join the _sudo-workers_ mailing list you
will get the beta announcements (see the Mailing lists section below).

## What's new

See the NEWS file for a list of major changes in this release.  For
a complete list of changes, see the [ChangeLog](ChangeLog).
For a summary of major changes to the current stable release, see
https://www.sudo.ws/releases/stable/.

If you are upgrading from an earlier version of Sudo, read
[docs/UPGRADE.md](docs/UPGRADE.md) for information on changes in
behavior that may affect you.

For a history of sudo see [docs/HISTORY.md](docs/HISTORY.md).
You can find a list of contributors to sudo in
[docs/CONTRIBUTORS.md](docs/CONTRIBUTORS.md).

## Building the release

Read the installation guide, [INSTALL.md](INSTALL.md), before trying
to build sudo.  Pay special attention to the "OS dependent notes" section.

## How to contribute

See [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md) for information on
how you can help contribute to sudo.

## Copyright

Sudo is distributed under an ISC-style license.
```

README 先给出 sudo 哲学：以尽可能少的特权让系统管理员把有限 root 权限交给用户并记录 root 活动；随后说明发布包命名 `sudo-M.m.tar.gz`、邮件列表与 NEWS、文档入口；构建段落要求先读 `INSTALL.md` 并特别注意 OS dependent notes。末尾 Copyright 明确 sudo 采用 ISC-style license。该文件本身不含版本号常量，版本以 `configure.ac` 第 21 行为准；文本内容只作静态阅读，未按其中指引下载、构建或运行任何组件。

### 4. Makefile 的安装属主、sudoers 权限占位与子目录

原文件 `Makefile.in` L46-78：
```makefile
# User and group ids the installed files should be "owned" by
install_uid = 0
install_gid = 0

# sudoers owner and mode for package building
sudoers_uid = @SUDOERS_UID@
sudoers_gid = @SUDOERS_GID@
sudoers_mode = @SUDOERS_MODE@
shlib_mode = @SHLIB_MODE@

# Version of python detected by configure (major.minor)
python_version = @PYTHON_VERSION@

SUBDIRS = lib/util @ZLIB_SRC@ lib/eventlog lib/fuzzstub lib/iolog \
	  lib/protobuf-c @SSL_COMPAT_SRC@ @LOGSRV_SRC@ @LOGSRVD_SRC@ \
	  plugins/audit_json plugins/group_file plugins/sudoers \
	  plugins/system_group @PYTHON_PLUGIN_SRC@ src include \
	  docs examples

SAMPLES = plugins/sample plugins/sample_approval

VERSION = @PACKAGE_VERSION@
PACKAGE_TARNAME = @PACKAGE_TARNAME@

LIBTOOL_DEPS = @LIBTOOL_DEPS@

SHELL = @SHELL@

EGREP = @EGREP@
SED = @SED@

INSTALL = $(SHELL) $(scriptdir)/install-sh -c
INSTALL_OWNER = -o $(install_uid) -g $(install_gid)
```

`install_uid` 与 `install_gid` 固定为 0，表示安装产物默认取 root 属主；`sudoers_uid`、`sudoers_gid`、`sudoers_mode`、`shlib_mode` 由 configure 替换，决定 sudoers 文件属主与权限以及共享库权限；`SUBDIRS` 列出 lib/util、lib/eventlog、lib/iolog、lib/protobuf-c、logsrvd 相关占位、plugins/sudoers、plugins/audit_json 等子目录，呈现前端、库与插件的源码分布。`VERSION = @PACKAGE_VERSION@`、`INSTALL` 与 `INSTALL_OWNER` 说明版本与安装属主在构建期的传递路径。该文件只作静态阅读，未执行 make 或安装。

### 5. SECURITY 安全披露流程文本

原文件 `docs/SECURITY.md` L1-43：
```text
Sudo Security Policy
====================

The Sudo Project takes security seriously.  If you believe you have found a security vulnerability in Sudo, you can report it to us as described below.

## Reporting Security Issues

**Do not report security vulnerabilities through public GitHub issues or Bugzilla.**

Instead, report them via email to <Todd.Miller@sudo.ws>.  You may encrypt your message with PGP if you would like.  The current PGP key has the fingerprint 59D1 E9CC BA2B 3767 04FD D35B A9F4 C021 CEA4 70FB and may be downloaded from [the sudo.ws web site](https://www.sudo.ws/dist/PGPKEYS) or the [OpenPGP Key Server](https://keys.openpgp.org/search?q=0xa9f4c021cea470fb).

We try to respond to security issues in a timely manner but understand that Sudo is a volunteer project.

Include as much of the following information as possible to help us better understand the nature and scope of the potential issue:

  * Type of issue (e.g., buffer overflow, privilege escalation, etc.)
  * Full paths of source file(s) related to the issue
  * The location of the affected source code (tag/branch/commit or direct URL)
  * Any special configuration required to reproduce the issue
  * The operating system and/or distro affected
  * Step-by-step instructions to reproduce the issue
  * Proof-of-concept or exploit code (if possible)
  * Impact of the issue, including how an attacker might exploit the issue

This information will help us triage your report more quickly.

As a volunteer-led project, we are not able to offer bug bounties.
However, we'd be happy to send you Sudo stickers as a way of saying
thank you!

## Preferred Languages

We prefer all communications to be in English.

## Disclosure Policy

The Sudo Project follows the principle of [Coordinated Vulnerability Disclosure](https://vuls.cert.org/confluence/display/CVD/Executive+Summary).  Disclosure is usually coordinated using the [distros mailing list](https://oss-security.openwall.org/wiki/mailing-lists/distros).

## Security Advisories

The Sudo web site contains an archive of [sudo security advisories](https://www.sudo.ws/security/advisories/).
Additionally, information about vulnerabilities in sudo is sent to the
[oss-security mailing list](https://oss-security.openwall.org/wiki/mailing-lists/oss-security) once the information becomes public.
```

文档要求不要通过公开 GitHub issue 或 Bugzilla 报告安全漏洞，而是发往 `Todd.Miller@sudo.ws` 并给出 PGP 指纹；列出问题类型、相关源码路径、受影响配置、系统与发行版、复现步骤与影响等应报告的信息，说明志愿者项目不发赏金。后半规定英文沟通、按协调漏洞披露原则经 distros 邮件列表协调，并给出公告归档与 oss-security 渠道。该文件是流程文本而非代码，未据此发送邮件或访问任何外部页面。

## 二、sudoers 文法规则与 token 定义

### 6. gram.y 的 token 声明与语义值类型

原文件 `plugins/sudoers/gram.y` L107-162：
```yacc
%token <command> COMMAND		/* absolute pathname w/ optional args */
%token <string>  ALIAS			/* an UPPERCASE alias name */
%token <string>	 DEFVAR			/* a Defaults variable name */
%token <string>  NTWKADDR		/* ipv4 or ipv6 address */
%token <string>  NETGROUP		/* a netgroup (+NAME) */
%token <string>  USERGROUP		/* a usergroup (%NAME) */
%token <string>  WORD			/* a word */
%token <string>  DIGEST			/* a SHA-2 digest */
%token <tok>	 INCLUDE		/* @include */
%token <tok>	 INCLUDEDIR		/* @includedir */
%token <tok>	 DEFAULTS		/* Defaults entry */
%token <tok>	 DEFAULTS_HOST		/* Host-specific defaults entry */
%token <tok>	 DEFAULTS_USER		/* User-specific defaults entry */
%token <tok>	 DEFAULTS_RUNAS		/* Runas-specific defaults entry */
%token <tok>	 DEFAULTS_CMND		/* Command-specific defaults entry */
%token <tok> 	 NOPASSWD		/* no passwd req for command */
%token <tok> 	 PASSWD			/* passwd req for command (default) */
%token <tok> 	 NOEXEC			/* preload fake execve() for cmnd */
%token <tok> 	 EXEC			/* don't preload fake execve() */
%token <tok>	 SETENV			/* user may set environment for cmnd */
%token <tok>	 NOSETENV		/* user may not set environment */
%token <tok>	 LOG_INPUT		/* log user's cmnd input */
%token <tok>	 NOLOG_INPUT		/* don't log user's cmnd input */
%token <tok>	 LOG_OUTPUT		/* log cmnd output */
%token <tok>	 NOLOG_OUTPUT		/* don't log cmnd output */
%token <tok>	 MAIL			/* mail log message */
%token <tok>	 NOMAIL			/* don't mail log message */
%token <tok>	 FOLLOWLNK		/* follow symbolic links */
%token <tok>	 NOFOLLOWLNK		/* don't follow symbolic links */
%token <tok>	 INTERCEPT		/* intercept children of command */
%token <tok>	 NOINTERCEPT		/* disable intercepting of children */
%token <tok>	 ALL			/* ALL keyword */
%token <tok>	 HOSTALIAS		/* Host_Alias keyword */
%token <tok>	 CMNDALIAS		/* Cmnd_Alias keyword */
%token <tok>	 USERALIAS		/* User_Alias keyword */
%token <tok>	 RUNASALIAS		/* Runas_Alias keyword */
%token <tok>	 ':' '=' ',' '!' '+' '-' /* union member tokens */
%token <tok>	 '(' ')'		/* runas tokens */
%token <tok>	 '\n'			/* newline (with optional comment) */
%token <tok>	 ERROR			/* error from lexer */
%token <tok>	 NOMATCH		/* no match from lexer */
%token <tok>	 CHROOT			/* root directory for command */
%token <tok>	 CWD			/* working directory for command */
%token <tok>	 TYPE			/* SELinux type */
%token <tok>	 ROLE			/* SELinux role */
%token <tok>	 APPARMOR_PROFILE	/* AppArmor profile */
%token <tok>	 PRIVS			/* Solaris privileges */
%token <tok>	 LIMITPRIVS		/* Solaris limit privileges */
%token <tok>	 CMND_TIMEOUT		/* command timeout */
%token <tok>	 NOTBEFORE		/* time restriction */
%token <tok>	 NOTAFTER		/* time restriction */
%token <tok>	 MYSELF			/* run as myself, not another user */
%token <tok>	 SHA224_TOK		/* sha224 token */
%token <tok>	 SHA256_TOK		/* sha256 token */
%token <tok>	 SHA384_TOK		/* sha384 token */
%token <tok>	 SHA512_TOK		/* sha512 token */
```

文法头声明各 token 的语义值类型与注释：`COMMAND`（带可选参数的绝对路径）、`ALIAS`、`DEFVAR`、`NTWKADDR`、`NETGROUP`、`USERGROUP`、`WORD`、`DIGEST`、`INCLUDE` 与 `INCLUDEDIR`；`DEFAULTS` 及 `DEFAULTS_HOST/USER/RUNAS/CMND` 对应不同绑定；`NOPASSWD`、`NOEXEC`、`SETENV`、`LOG_INPUT`、`LOG_OUTPUT`、`MAIL`、`FOLLOWLNK`、`INTERCEPT` 及各自否定形式构成命令标签；`CHROOT`、`CWD`、`TYPE`、`ROLE`、`APPARMOR_PROFILE`、`PRIVS`、`LIMITPRIVS`、`CMND_TIMEOUT`、`NOTBEFORE`、`NOTAFTER`、`MYSELF` 与四种 SHA-2 token 覆盖扩展选项。该段只作静态阅读，未运行 bison 或生成任何解析器。

### 7. gram.h 中生成的 token 数值表

原文件 `plugins/sudoers/gram.h` L57-110：
```c
    COMMAND = 258,                 /* COMMAND  */
    ALIAS = 259,                   /* ALIAS  */
    DEFVAR = 260,                  /* DEFVAR  */
    NTWKADDR = 261,                /* NTWKADDR  */
    NETGROUP = 262,                /* NETGROUP  */
    USERGROUP = 263,               /* USERGROUP  */
    WORD = 264,                    /* WORD  */
    DIGEST = 265,                  /* DIGEST  */
    INCLUDE = 266,                 /* INCLUDE  */
    INCLUDEDIR = 267,              /* INCLUDEDIR  */
    DEFAULTS = 268,                /* DEFAULTS  */
    DEFAULTS_HOST = 269,           /* DEFAULTS_HOST  */
    DEFAULTS_USER = 270,           /* DEFAULTS_USER  */
    DEFAULTS_RUNAS = 271,          /* DEFAULTS_RUNAS  */
    DEFAULTS_CMND = 272,           /* DEFAULTS_CMND  */
    NOPASSWD = 273,                /* NOPASSWD  */
    PASSWD = 274,                  /* PASSWD  */
    NOEXEC = 275,                  /* NOEXEC  */
    EXEC = 276,                    /* EXEC  */
    SETENV = 277,                  /* SETENV  */
    NOSETENV = 278,                /* NOSETENV  */
    LOG_INPUT = 279,               /* LOG_INPUT  */
    NOLOG_INPUT = 280,             /* NOLOG_INPUT  */
    LOG_OUTPUT = 281,              /* LOG_OUTPUT  */
    NOLOG_OUTPUT = 282,            /* NOLOG_OUTPUT  */
    MAIL = 283,                    /* MAIL  */
    NOMAIL = 284,                  /* NOMAIL  */
    FOLLOWLNK = 285,               /* FOLLOWLNK  */
    NOFOLLOWLNK = 286,             /* NOFOLLOWLNK  */
    INTERCEPT = 287,               /* INTERCEPT  */
    NOINTERCEPT = 288,             /* NOINTERCEPT  */
    ALL = 289,                     /* ALL  */
    HOSTALIAS = 290,               /* HOSTALIAS  */
    CMNDALIAS = 291,               /* CMNDALIAS  */
    USERALIAS = 292,               /* USERALIAS  */
    RUNASALIAS = 293,              /* RUNASALIAS  */
    ERROR = 294,                   /* ERROR  */
    NOMATCH = 295,                 /* NOMATCH  */
    CHROOT = 296,                  /* CHROOT  */
    CWD = 297,                     /* CWD  */
    TYPE = 298,                    /* TYPE  */
    ROLE = 299,                    /* ROLE  */
    APPARMOR_PROFILE = 300,        /* APPARMOR_PROFILE  */
    PRIVS = 301,                   /* PRIVS  */
    LIMITPRIVS = 302,              /* LIMITPRIVS  */
    CMND_TIMEOUT = 303,            /* CMND_TIMEOUT  */
    NOTBEFORE = 304,               /* NOTBEFORE  */
    NOTAFTER = 305,                /* NOTAFTER  */
    MYSELF = 306,                  /* MYSELF  */
    SHA224_TOK = 307,              /* SHA224_TOK  */
    SHA256_TOK = 308,              /* SHA256_TOK  */
    SHA384_TOK = 309,              /* SHA384_TOK  */
    SHA512_TOK = 310               /* SHA512_TOK  */
  };
```

生成头把每个 token 映射为枚举值：`COMMAND = 258`、`ALIAS = 259`、`DEFVAR = 260` 依次递增，`ALL = 289`、`ERROR = 294`、`NOMATCH = 295`，最后 `SHA224_TOK = 307` 至 `SHA512_TOK = 310`；下方同时生成同名 `#define` 宏供外部代码使用。词法器 `toke.c` 返回的正是这些编号，语法分析器按编号分派规则，因此枚举顺序与文法声明顺序一致。该文件为生成产物，本专题只读取原始字节，未重新运行生成器。

### 8. Defaults 列表与五种条目形态

原文件 `plugins/sudoers/gram.y` L295-351：
```yacc
defaults_list	:	defaults_entry
		|	defaults_list ',' defaults_entry {
			    parser_leak_remove(LEAK_DEFAULTS, $3);
			    HLTQ_CONCAT($1, $3, entries);
			    $$ = $1;
			}
		;

defaults_entry	:	DEFVAR {
			    $$ = new_default($1, NULL, true);
			    if ($$ == NULL) {
				sudoerserror(N_("unable to allocate memory"));
				YYERROR;
			    }
			    parser_leak_remove(LEAK_PTR, $1);
			    parser_leak_add(LEAK_DEFAULTS, $$);
			}
		|	'!' DEFVAR {
			    $$ = new_default($2, NULL, false);
			    if ($$ == NULL) {
				sudoerserror(N_("unable to allocate memory"));
				YYERROR;
			    }
			    parser_leak_remove(LEAK_PTR, $2);
			    parser_leak_add(LEAK_DEFAULTS, $$);
			}
		|	DEFVAR '=' WORD {
			    $$ = new_default($1, $3, true);
			    if ($$ == NULL) {
				sudoerserror(N_("unable to allocate memory"));
				YYERROR;
			    }
			    parser_leak_remove(LEAK_PTR, $1);
			    parser_leak_remove(LEAK_PTR, $3);
			    parser_leak_add(LEAK_DEFAULTS, $$);
			}
		|	DEFVAR '+' WORD {
			    $$ = new_default($1, $3, '+');
			    if ($$ == NULL) {
				sudoerserror(N_("unable to allocate memory"));
				YYERROR;
			    }
			    parser_leak_remove(LEAK_PTR, $1);
			    parser_leak_remove(LEAK_PTR, $3);
			    parser_leak_add(LEAK_DEFAULTS, $$);
			}
		|	DEFVAR '-' WORD {
			    $$ = new_default($1, $3, '-');
			    if ($$ == NULL) {
				sudoerserror(N_("unable to allocate memory"));
				YYERROR;
			    }
			    parser_leak_remove(LEAK_PTR, $1);
			    parser_leak_remove(LEAK_PTR, $3);
			    parser_leak_add(LEAK_DEFAULTS, $$);
			}
		;
```

`defaults_list` 以逗号连接多个 `defaults_entry`，把新条目节点拼接到 HLTQ 链并调用 `parser_leak_remove` 处理临时节点；`defaults_entry` 覆盖 `DEFVAR`、`'!' DEFVAR`、`DEFVAR '=' WORD`、`DEFVAR '+' WORD`、`DEFVAR '-' WORD` 五种形态，分别以 `new_default(name, NULL, true)`、`false`、`$3`、`'+'`、`'-'` 构造节点，用于设置、取反、赋值、追加与删除。分配失败时报 `unable to allocate memory` 并触发 `YYERROR`。词法层如何识别绑定类型由 `toke.c` 的 Defaults 规则完成，语义求值则在 `defaults.c`。

### 9. privileges 的冒号串联与错误恢复

原文件 `plugins/sudoers/gram.y` L353-380：
```yacc
privileges	:	privilege
		|	privileges ':' privilege {
			    parser_leak_remove(LEAK_PRIVILEGE, $3);
			    HLTQ_CONCAT($1, $3, entries);
			    $$ = $1;
			}
		|	privileges ':' error {
			    yyerrok;
			    $$ = $1;
			}
		;

privilege	:	hostlist '=' cmndspeclist {
			    struct privilege *p = calloc(1, sizeof(*p));
			    if (p == NULL) {
				sudoerserror(N_("unable to allocate memory"));
				YYERROR;
			    }
			    parser_leak_add(LEAK_PRIVILEGE, p);
			    TAILQ_INIT(&p->defaults);
			    parser_leak_remove(LEAK_MEMBER, $1);
			    HLTQ_TO_TAILQ(&p->hostlist, $1, entries);
			    parser_leak_remove(LEAK_CMNDSPEC, $3);
			    HLTQ_TO_TAILQ(&p->cmndlist, $3, entries);
			    HLTQ_INIT(p, entries);
			    $$ = p;
			}
		;
```

`privileges` 既可以是一个 `privilege`，也可以用 `':'` 串联多个 `privilege`，拼接时把节点链合并；`privileges ':' error` 调用 `yyerrok` 丢弃出错的一段并保留已有结果，体现解析器的局部恢复策略。`privilege` 由 `hostlist '=' cmndspeclist` 构成，动作分配 `struct privilege`、初始化 defaults 队列、把 hostlist 与 cmndlist 从 HLTQ 转成 TAILQ 并登记到内存管理链。这段说明 hosts 与命令列表在语法树的绑定层级，未执行任何解析或求值。

### 10. cmndspeclist 逗号继承与 cmndspec 组成

原文件 `plugins/sudoers/gram.y` L438-470：
```yacc
cmndspeclist	:	cmndspec
		|	cmndspeclist ',' cmndspec {
			    const struct cmndspec *prev =
				HLTQ_LAST($1, cmndspec, entries);
			    propagate_cmndspec($3, prev);
			    parser_leak_remove(LEAK_CMNDSPEC, $3);
			    HLTQ_CONCAT($1, $3, entries);
			    $$ = $1;
			}
		;

cmndspec	:	runasspec options cmndtag digcmnd {
			    struct cmndspec *cs = calloc(1, sizeof(*cs));
			    if (cs == NULL) {
				sudoerserror(N_("unable to allocate memory"));
				YYERROR;
			    }
			    parser_leak_add(LEAK_CMNDSPEC, cs);
			    if ($1 != NULL) {
				if ($1->runasusers != NULL) {
				    cs->runasuserlist =
					malloc(sizeof(*cs->runasuserlist));
				    if (cs->runasuserlist == NULL) {
					free(cs);
					sudoerserror(N_("unable to allocate memory"));
					YYERROR;
				    }
				    /* g/c done via runas container */
				    HLTQ_TO_TAILQ(cs->runasuserlist,
					$1->runasusers, entries);
				}
				if ($1->runasgroups != NULL) {
				    cs->runasgrouplist =
```

逗号分隔的 `cmndspeclist` 在把新 `cmndspec` 加入链之前调用 `propagate_cmndspec($3, prev)`，把前一条命令的 runas 等设置向后续条目继承；`cmndspec` 由 `runasspec options cmndtag digcmnd` 四部分构成，动作分配 `struct cmndspec`，在 runas 容器包含用户或组列表时为其分配 `runasuserlist`、`runasgrouplist` 尾队列并转移成员。由此可见标签与 runas 的继承在语法层完成，后续语义检查在 lookup 阶段进行；本段为静态阅读，未构造任何解析树。

### 11. hostlist 与 Cmnd_Alias 规则

原文件 `plugins/sudoers/gram.y` L980-1013：
```yacc
hostlist	:	ophost
		|	hostlist ',' ophost {
			    parser_leak_remove(LEAK_MEMBER, $3);
			    HLTQ_CONCAT($1, $3, entries);
			    $$ = $1;
			}
		;

cmndaliases	:	cmndalias
		|	cmndaliases ':' cmndalias
		;

cmndalias	:	ALIAS {
			    alias_line = this_lineno;
			    alias_column = (int)sudolinebuf.toke_start + 1;
			} '=' cmndlist {
			    if (!alias_add(&parsed_policy, $1, CMNDALIAS,
				sudoers, alias_line, alias_column, $4)) {
				alias_error($1, CMNDALIAS, errno);
				YYERROR;
			    }
			    parser_leak_remove(LEAK_PTR, $1);
			    parser_leak_remove(LEAK_MEMBER, $4);
			}
		|	reserved_alias '=' cmndlist
		;

cmndlist	:	digcmnd
		|	cmndlist ',' digcmnd {
			    parser_leak_remove(LEAK_MEMBER, $3);
			    HLTQ_CONCAT($1, $3, entries);
			    $$ = $1;
			}
		;
```

`hostlist` 是以逗号连接的 `ophost` 链；`cmndalias` 规则在读到 `ALIAS` 时记录 `alias_line` 与 `alias_column` 作为报错位置，等于 `cmndlist` 后调用 `alias_add(&parsed_policy, $1, CMNDALIAS, ...)` 写入别名表，失败则调用 `alias_error` 并以 `YYERROR` 中止当前规则；另一分支 `reserved_alias '=' cmndlist` 处理与保留字冲突的别名。`cmndlist` 是 `digcmnd` 的逗号链。该结构决定别名重复与保留字冲突在解析期即被报告。

### 12. 解析配置读取函数：文件属主、模式与严格模式

原文件 `plugins/sudoers/gram.y` L1886-1914：
```c
uid_t
sudoers_file_uid(void)
{
    return parser_conf.sudoers_uid;
}

gid_t
sudoers_file_gid(void)
{
    return parser_conf.sudoers_gid;
}

mode_t
sudoers_file_mode(void)
{
    return parser_conf.sudoers_mode;
}

bool
sudoers_error_recovery(void)
{
    return parser_conf.recovery;
}

bool
sudoers_strict(void)
{
    return parser_conf.strict;
}
```

四个短函数把解析器配置暴露给词法器和语义代码：`sudoers_file_uid`、`sudoers_file_gid`、`sudoers_file_mode` 返回 `parser_conf` 中期望的 sudoers 文件属主与权限；`sudoers_error_recovery` 返回是否允许错误恢复；`sudoers_strict` 返回是否启用严格检查，该开关在 `toke.c` 中决定正则命令是否预编译、以及词法层是否把异常直接判错。它们只读取配置结构，不含校验逻辑；实际限制来自 `toke.c` 打开包含文件时的比较与 `sudoers_policy_deserialize_info` 传入的插件参数。

## 三、解析树数据结构与别名表

### 13. command_digest、cmndtag 与 command_options

原文件 `plugins/sudoers/parse.h` L132-165：
```c
struct command_digest {
    TAILQ_ENTRY(command_digest) entries;
    unsigned int digest_type;
    char *digest_str;
};

/*
 * Tags associated with a command.
 * Possible values: true, false, IMPLIED, UNSPEC.
 */
struct cmndtag {
    signed int follow: 3;
    signed int intercept: 3;
    signed int log_input: 3;
    signed int log_output: 3;
    signed int noexec: 3;
    signed int nopasswd: 3;
    signed int send_mail: 3;
    signed int setenv: 3;
};

/*
 * Per-command option container struct.
 */
struct command_options {
    time_t notbefore;			/* time restriction */
    time_t notafter;			/* time restriction */
    int timeout;			/* command timeout */
    char *runcwd;			/* working directory */
    char *runchroot;			/* root directory */
    char *role, *type;			/* SELinux role and type */
    char *apparmor_profile;		/* AppArmor profile */
    char *privs, *limitprivs;		/* Solaris privilege sets */
};
```

`command_digest` 保存摘要算法标识、摘要字节与长度；`cmndtag` 用位域分别保存 `follow`、`intercept`、`log_input`、`log_output`、`noexec`、`nopasswd`、`send_mail`、`setenv` 以及各自 `explicit` 标志，因此可以区分“继承默认值”与“在命令后显式写出标签”。`command_options` 则保存 chroot/runchroot、role、type、apparmor_profile、cwd/runcwd、privs/limitprivs、timeout、notbefore/notafter 等命令级设置。该段决定后续 lookup 与 match 判断的输入字段。

### 14. userspec、privilege、sudo_command 与 cmndspec 结构

原文件 `plugins/sudoers/parse.h` L197-266：
```c
struct userspec {
    TAILQ_ENTRY(userspec) entries;
    struct member_list users;		/* list of users */
    struct privilege_list privileges;	/* list of privileges */
    struct comment_list comments;	/* optional comments */
    int line;				/* line number in sudoers */
    int column;				/* column number in sudoers */
    char *file;				/* name of sudoers file */
};

/*
 * Structure describing a privilege specification.
 */
struct privilege {
    TAILQ_ENTRY(privilege) entries;
    char *ldap_role;			/* LDAP sudoRole */
    struct member_list hostlist;	/* list of hosts */
    struct cmndspec_list cmndlist;	/* list of Cmnd_Specs */
    struct defaults_list defaults;	/* list of sudoOptions */
};

/*
 * A command with option args and digest.
 * XXX - merge into struct member
 */
struct sudo_command {
    char *cmnd;
    char *args;
    struct command_digest_list digests;
};

/*
 * Structure describing a linked list of Cmnd_Specs.
 * XXX - include struct command_options instead of its contents inline
 */
struct cmndspec {
    TAILQ_ENTRY(cmndspec) entries;
    struct member_list *runasuserlist;	/* list of runas users */
    struct member_list *runasgrouplist;	/* list of runas groups */
    struct member *cmnd;		/* command to allow/deny */
    struct cmndtag tags;		/* tag specification */
    int timeout;			/* command timeout */
    time_t notbefore;			/* time restriction */
    time_t notafter;			/* time restriction */
    char *runcwd;			/* working directory */
    char *runchroot;			/* root directory */
    char *role, *type;			/* SELinux role and type */
    char *apparmor_profile;		/* AppArmor profile */
    char *privs, *limitprivs;		/* Solaris privilege sets */
};

/*
 * Generic structure to hold users, hosts, commands.
 */
struct member {
    TAILQ_ENTRY(member) entries;
    char *name;				/* member name */
    short type;				/* type (see gram.h) */
    short negated;			/* negated via '!'? */
};

struct runascontainer {
    struct member *runasusers;
    struct member *runasgroups;
};

struct defaults_binding {
    struct member_list members;
    unsigned int refcnt;
};
```

`userspec` 保存用户列表与权限列表；`privilege` 挂 hostlist 与 cmndlist；`sudo_command` 保存命令行与参数；`cmndspec` 聚合 runas 用户/组列表、`cmndtag`、`command_options`、摘要与命令成员，体现一条命令规则的全部属性。`member` 是通用链表节点，`runascontainer` 把 runas 列表与标志打包成容器，`defaults_binding` 定义 DAEMON、DEFAULTS、GROUP、HOST、RUNAS、CMND 等默认值绑定类型。这些结构体共同构成 `sudoers_lookup` 遍历的解析树节点，未在本地实例化。

### 15. alias、defaults、匹配信息与 sudoers_parse_tree

原文件 `plugins/sudoers/parse.h` L277-320：
```c
struct alias {
    char *name;				/* alias name */
    short type;				/* {USER,HOST,RUNAS,CMND}ALIAS */
    short used;				/* "used" flag for cycle detection */
    int line;				/* line number of alias entry */
    int column;				/* column number of alias entry */
    char *file;				/* file the alias entry was in */
    struct member_list members;		/* list of alias members */
};

/*
 * Structure describing a Defaults entry in sudoers.
 */
struct defaults {
    TAILQ_ENTRY(defaults) entries;
    char *var;				/* variable name */
    char *val;				/* variable value */
    struct defaults_binding *binding;	/* user/host/runas binding */
    char *file;				/* file Defaults entry was in */
    int type;				/* DEFAULTS{,_USER,_RUNAS,_HOST} */
    int op;				/* true, false, '+', '-' */
    int line;				/* line number of Defaults entry */
    int column;				/* column number of Defaults entry */
};

struct sudoers_match_info {
    const struct sudoers_parse_tree *parse_tree;
    const struct userspec *us;		/* matching userspec */
    const struct privilege *priv;	/* matching privilege */
    const struct cmndspec *cs;		/* matching cmndspec */
};

/*
 * Parsed sudoers policy.
 */
struct sudo_nss;
struct sudoers_parse_tree {
    TAILQ_ENTRY(sudoers_parse_tree) entries;
    struct userspec_list userspecs;
    struct defaults_list defaults;
    struct rbtree *aliases;
    char *shost, *lhost;
    struct sudo_nss *nss;
    struct sudoers_context *ctx;
```

`alias` 保存别名名称、类型、使用标记、成员链、defaults 链以及成本行号列号；`defaults` 保存变量名、值、操作符、类型、绑定类型与定义位置；`sudoers_match_info` 记录最终匹配的 `cmnd_match`、来源与选项；`sudoers_parse_tree` 汇总 aliases 红黑树、userspecs 链、defaults 链等其他成员。解析产物、查询结果与错误定位都落在这些结构上，后续 `lookup.c`、`sudoers.c` 直接按这些字段判断；本段仅静态阅读。

### 16. 别名插入与重复检测

原文件 `plugins/sudoers/alias.c` L117-156：
```c
alias_add(struct sudoers_parse_tree *parse_tree, char *name,
    short type, char *file, int line, int column,
    struct member *members)
{
    struct alias *a;
    debug_decl(alias_add, SUDOERS_DEBUG_ALIAS);

    if (parse_tree->aliases == NULL) {
	if ((parse_tree->aliases = alloc_aliases()) == NULL)
	    debug_return_bool(false);
    }

    a = calloc(1, sizeof(*a));
    if (a == NULL)
	debug_return_bool(false);

    /* Only set elements used by alias_compare() in case there is a dupe. */
    a->name = name;
    a->type = type;
    switch (rbinsert(parse_tree->aliases, a, NULL)) {
    case 1:
	free(a);
	errno = EEXIST;
	debug_return_bool(false);
    case -1:
	free(a);
	debug_return_bool(false);
    }

    /*
     * It is now safe to fill in the rest of the alias.  We do this last
     * since it modifies "file" (adds a ref) and "members" (tailq conversion).
     */
    /* a->used = false; */
    a->file = sudo_rcstr_addref(file);
    a->line = line;
    a->column = column;
    HLTQ_TO_TAILQ(&a->members, members, entries);
    debug_return_bool(true);
}
```

`alias_add` 先用 `alias_find` 检查同名同类型别名是否已存在，若存在则设 `errno = EEXIST` 并返回 0，因此别名重复在解析阶段即被拒绝；否则分配 `struct alias`，保存名称与类型、行号列号，把成员链接到 `members` 尾队并合并默认值链，然后调用 `rbinsert` 插入红黑树并返回 1。调用方 `gram.y` 的别名规则依据返回值决定报错与 `YYERROR`。这说明别名空间是“类型加名称”的命名空间，本段只作静态阅读，未运行别名解析。

## 四、词法器 toke.c 与包含文件处理

### 17. flex 生成代码的符号重命名宏

原文件 `plugins/sudoers/toke.c` L14-37：
```c
#define yy_create_buffer sudoers_create_buffer
#define yy_delete_buffer sudoers_delete_buffer
#define yy_scan_buffer sudoers_scan_buffer
#define yy_scan_string sudoers_scan_string
#define yy_scan_bytes sudoers_scan_bytes
#define yy_init_buffer sudoers_init_buffer
#define yy_flush_buffer sudoers_flush_buffer
#define yy_load_buffer_state sudoers_load_buffer_state
#define yy_switch_to_buffer sudoers_switch_to_buffer
#define yypush_buffer_state sudoerspush_buffer_state
#define yypop_buffer_state sudoerspop_buffer_state
#define yyensure_buffer_stack sudoersensure_buffer_stack
#define yy_flex_debug sudoers_flex_debug
#define yyin sudoersin
#define yyleng sudoersleng
#define yylex sudoerslex
#define yylineno sudoerslineno
#define yyout sudoersout
#define yyrestart sudoersrestart
#define yytext sudoerstext
#define yywrap sudoerswrap
#define yyalloc sudoersalloc
#define yyrealloc sudoersrealloc
#define yyfree sudoersfree
```

文件开头直接把 flex 运行时的符号以宏改名：`yy_create_buffer`、`yy_delete_buffer`、`yy_scan_buffer`、`yy_scan_string`、`yy_scan_bytes`、`yy_init_buffer`、`yy_flush_buffer`、`yy_load_buffer_state`、`yy_switch_to_buffer`、`yypush_buffer_state`、`yypop_buffer_state`、`yyensure_buffer_stack` 映射到 `sudoers*`，`yyin`、`yyleng`、`yylex`、`yylineno`、`yyout`、`yyrestart`、`yytext`、`yywrap`、`yyalloc`、`yyrealloc`、`yyfree` 也加同一前缀。这样生成的词法扫描器不与其它 flex 扫描器符号冲突。该文件为提交的生成产物，本专题只读不重生成。

### 18. 十六进制与 base64 摘要的词法校验

原文件 `plugins/sudoers/toke.c` L3904-3946：
```c
case 22:
YY_RULE_SETUP
#line 319 "toke.l"
{
			    /* Only return DIGEST if the length is correct. */
			    size_t digest_len =
				sudo_digest_getlen(digest_type);
			    if ((size_t)sudoersleng == digest_len * 2) {
				if (!fill(sudoerstext, sudoersleng))
				    yyterminate();
				BEGIN INITIAL;
				LEXTRACE("DIGEST ");
				return DIGEST;
			    }
			    BEGIN INITIAL;
			    sudoersless(sudoersleng);
			} /* hex digest */
	YY_BREAK
case 23:
YY_RULE_SETUP
#line 334 "toke.l"
{
			    /* Only return DIGEST if the length is correct. */
			    size_t len, digest_len =
				sudo_digest_getlen(digest_type);
			    if (sudoerstext[sudoersleng - 1] == '=') {
				/* use padding */
				len = 4 * ((digest_len + 2) / 3);
			    } else {
				/* no padding */
				len = (4 * digest_len + 2) / 3;
			    }
			    if ((size_t)sudoersleng == len) {
				if (!fill(sudoerstext, sudoersleng))
				    yyterminate();
				BEGIN INITIAL;
				LEXTRACE("DIGEST ");
				return DIGEST;
			    }
			    BEGIN INITIAL;
			    sudoersless(sudoersleng);
			} /* base64 digest */
	YY_BREAK
```

两条 flex 规则只在与当前 `digest_type` 长度匹配时才返回 `DIGEST`：十六进制规则要求 `sudoersleng == digest_len * 2`，不匹配时把已扫描字符回退并回到 `INITIAL` 状态，交给其它规则重新识别；base64 规则区分末尾是否带 `=` 填充，分别用 `4 * ((digest_len + 2) / 3)` 与 `(4 * digest_len + 2) / 3` 计算预期长度。匹配时调用 `fill()` 保存文本、切回 `INITIAL` 并返回 `DIGEST`。具体的 SHA-224/256/384/512 类型由前面的 token 规则设置，摘要在解析后由 `match_digest.c` 时校验。

### 19. Defaults 绑定类型的词法分派

原文件 `plugins/sudoers/toke.c` L4017-4060：
```c
case 28:
YY_RULE_SETUP
#line 412 "toke.l"
{
			    char deftype;
			    size_t n;

			    if (continued) {
				sudoers_errstr = N_("invalid line continuation");
				LEXTRACE("ERROR ");
				return ERROR;
			    }

			    for (n = 0; isblank((unsigned char)sudoerstext[n]); n++)
				continue;
			    n += sizeof("Defaults") - 1;
			    if ((deftype = sudoerstext[n++]) != '\0') {
				while (isblank((unsigned char)sudoerstext[n]))
				    n++;
			    }
			    BEGIN GOTDEFS;
			    switch (deftype) {
				case ':':
				    sudoersless(n);
				    LEXTRACE("DEFAULTS_USER ");
				    return DEFAULTS_USER;
				case '>':
				    sudoersless(n);
				    LEXTRACE("DEFAULTS_RUNAS ");
				    return DEFAULTS_RUNAS;
				case '@':
				    sudoersless(n);
				    LEXTRACE("DEFAULTS_HOST ");
				    return DEFAULTS_HOST;
				case '!':
				    sudoersless(n);
				    LEXTRACE("DEFAULTS_CMND ");
				    return DEFAULTS_CMND;
				default:
				    LEXTRACE("DEFAULTS ");
				    return DEFAULTS;
			    }
			}
	YY_BREAK
```

识别到 `Defaults` 的规则先检查是否处于续行状态，若是则返回 `ERROR` 并给出 `invalid line continuation`；随后跳过空白并读取 `Defaults` 后的第一个字符作为绑定类型：`:` 返回 `DEFAULTS_USER`、`>` 返回 `DEFAULTS_RUNAS`、`@` 返回 `DEFAULTS_HOST`、`!` 返回 `DEFAULTS_CMND`，其余情况返回无绑定的 `DEFAULTS`。返回前都进入 `GOTDEFS` 状态并通过 `sudoersless(n)` 把类型字符之前的文本回退给后续匹配。该分支决定 `user@host` 形式默认值的绑定归属。

### 20. SHA-2 摘要类型 token 设置

原文件 `plugins/sudoers/toke.c` L4420-4458：
```c
case 66:
YY_RULE_SETUP
#line 699 "toke.l"
{
			    digest_type = SUDO_DIGEST_SHA224;
			    BEGIN WANTDIGEST;
			    LEXTRACE("SHA224_TOK ");
			    return SHA224_TOK;
			}
	YY_BREAK
case 67:
YY_RULE_SETUP
#line 706 "toke.l"
{
			    digest_type = SUDO_DIGEST_SHA256;
			    BEGIN WANTDIGEST;
			    LEXTRACE("SHA256_TOK ");
			    return SHA256_TOK;
			}
	YY_BREAK
case 68:
YY_RULE_SETUP
#line 713 "toke.l"
{
			    digest_type = SUDO_DIGEST_SHA384;
			    BEGIN WANTDIGEST;
			    LEXTRACE("SHA384_TOK ");
			    return SHA384_TOK;
			}
	YY_BREAK
case 69:
YY_RULE_SETUP
#line 720 "toke.l"
{
			    digest_type = SUDO_DIGEST_SHA512;
			    BEGIN WANTDIGEST;
			    LEXTRACE("SHA512_TOK ");
			    return SHA512_TOK;
			}
```

四条规则分别识别四种摘要前缀：命中 SHA224 时设 `digest_type = SUDO_DIGEST_SHA224` 并进入 `WANTDIGEST` 状态返回 `SHA224_TOK`，SHA256、SHA384、SHA512 同样处理。进入 `WANTDIGEST` 后下一条规则按长度校验十六进制或 base64 摘要并返回 `DIGEST`，因此“算法前缀 + 摘要”在词法层绑定为相邻 token。该状态切换解释了错误长度时报错发生在词法阶段而不是匹配阶段；本段仅静态阅读。

### 21. 绝对路径命令与正则命令规则

原文件 `plugins/sudoers/toke.c` L4481-4513：
```c
case 72:
YY_RULE_SETUP
#line 742 "toke.l"
{
			    /* directories can't have args... */
			    if (sudoerstext[sudoersleng - 1] == '/') {
				LEXTRACE("COMMAND ");
				if (!fill_cmnd(sudoerstext, sudoersleng))
				    yyterminate();
				return COMMAND;
			    }
			    BEGIN GOTCMND;
			    LEXTRACE("COMMAND ");
			    if (!fill_cmnd(sudoerstext, sudoersleng))
				yyterminate();
			}			/* a pathname */
	YY_BREAK
case 73:
YY_RULE_SETUP
#line 756 "toke.l"
{
			    if (sudoers_strict()) {
				if (!sudo_regex_compile(NULL, sudoerstext, &sudoers_errstr)) {
				    LEXTRACE("ERROR ");
				    return ERROR;
				}
			    }
			    BEGIN GOTCMND;
			    LEXTRACE("COMMAND ");
			    if (!fill_cmnd(sudoerstext, sudoersleng))
				yyterminate();
			}			/* a regex */
	YY_BREAK
```

绝对路径规则检查最后字符是否为 `/`：以 `/` 结尾的目录命令直接返回 `COMMAND` 且不接受参数，否则进入 `GOTCMND` 状态继续读取参数；两者都用 `fill_cmnd` 保存命令文本，失败则 `yyterminate()`。紧随其后的正则命令规则在 `sudoers_strict()` 为真时先调用 `sudo_regex_compile(NULL, sudoerstext, &sudoers_errstr)` 预编译正则，编译失败返回 `ERROR`，成功则进入 `GOTCMND` 并返回 `COMMAND`。这解释了严格模式下非法正则在解析期被拒绝，而在非严格模式下留给 `match_command.c` 处理的选择。

### 22. 包含文件压栈、深度上限与目录安全校验

原文件 `plugins/sudoers/toke.c` L6051-6185：
```c
static bool
push_include_int(const char *opath, const char *host, bool isdir,
     struct sudoers_parser_config *conf)
{
    struct path_list *pl;
    char *file = NULL, *path;
    FILE *fp;
    debug_decl(push_include, SUDOERS_DEBUG_PARSER);

    if ((path = expand_include(opath, host)) == NULL)
	debug_return_bool(false);

    /* push current state onto stack */
    if (idepth >= istacksize) {
	struct include_stack *new_istack;

	if (idepth > MAX_SUDOERS_DEPTH) {
	    if (conf->verbose > 0) {
		fprintf(stderr, U_("%s: %s"), path,
		    U_("too many levels of includes"));
		fputc('\n', stderr);
	    }
	    sudoerserror(NULL);
	    sudo_rcstr_delref(path);
	    debug_return_bool(false);
	}
	istacksize += SUDOERS_STACK_INCREMENT;
	new_istack = reallocarray(istack, istacksize, sizeof(*istack));
	if (new_istack == NULL) {
	    sudo_warnx(U_("%s: %s"), __func__, U_("unable to allocate memory"));
	    sudoerserror(NULL);
	    sudo_rcstr_delref(path);
	    debug_return_bool(false);
	}
	istack = new_istack;
    }
    SLIST_INIT(&istack[idepth].more);
    if (isdir) {
	struct stat sb;
	char dname[PATH_MAX];
	int fd, status;
	size_t count;

	fd = sudo_open_conf_path(path, dname, sizeof(dname), NULL);
	if (conf->ignore_perms) {
	    /* Skip sudoers security checks when ignore_perms is set. */
	    if (fd == -1 || fstat(fd, &sb) == -1)
		status = SUDO_PATH_MISSING;
	    else
		status = SUDO_PATH_SECURE;
	} else {
	    status = sudo_secure_fd(fd, S_IFDIR, sudoers_file_uid(),
		sudoers_file_gid(), &sb);
	}
	if (fd != -1)
	    close(fd); /* XXX use in read_dir_files? */
	if (status != SUDO_PATH_SECURE) {
	    if (conf->verbose > 0) {
		switch (status) {
		case SUDO_PATH_BAD_TYPE:
		    errno = ENOTDIR;
		    sudo_warn("%s", path);
		    break;
		case SUDO_PATH_WRONG_OWNER:
		    sudo_warnx(U_("%s is owned by uid %u, should be %u"),   
			path, (unsigned int) sb.st_uid,
			(unsigned int) sudoers_file_uid());
		    break;
		case SUDO_PATH_WORLD_WRITABLE:
		    sudo_warnx(U_("%s is world writable"), path);
		    break;
		case SUDO_PATH_GROUP_WRITABLE:
		    sudo_warnx(U_("%s is owned by gid %u, should be %u"),
			path, (unsigned int) sb.st_gid,
			(unsigned int) sudoers_file_gid());
		    break;
		default:
		    break;
		}
	    }
	    /* A missing or insecure include dir is not a fatal error. */
	    sudo_rcstr_delref(path);
	    debug_return_bool(true);
	}
	count = switch_dir(&istack[idepth], dname, conf->verbose);
	switch (count) {
	case SIZE_MAX:
	case 0:
	    /* switch_dir() called sudoerserror() for us */
	    sudo_rcstr_delref(path);
	    debug_return_bool(count ? false : true);
	}

	/* Parse the first dir entry we can open, leave the rest for later. */
	do {
	    sudo_rcstr_delref(file);
	    sudo_rcstr_delref(path);
	    if ((pl = SLIST_FIRST(&istack[idepth].more)) == NULL) {
		/* Unable to open any files in include dir, not an error. */
		debug_return_bool(true);
	    }
	    SLIST_REMOVE_HEAD(&istack[idepth].more, entries);
	    path = pl->path;
	    free(pl);
	    /* The file and path and the same for sudoers.d files. */
	    file = path;
	    sudo_rcstr_addref(file);
	} while ((fp = open_sudoers(file, NULL, false, &keepopen)) == NULL);
    } else {
	if ((fp = open_sudoers(path, &file, true, &keepopen)) == NULL) {
	    /* The error was already printed by open_sudoers() */
	    sudoerserror(NULL);
	    sudo_rcstr_delref(path);
	    debug_return_bool(false);
	}
    }
    /*
     * Push the old (current) file and open the new one.
     * We use the existing refs of sudoers and sudoers_search_path.
     */
    istack[idepth].file = sudoers;
    istack[idepth].path = sudoers_search_path;
    istack[idepth].line = sudolinebuf;
    istack[idepth].bs = YY_CURRENT_BUFFER;
    istack[idepth].lineno = sudolineno;
    istack[idepth].keepopen = keepopen;
    idepth++;
    sudolineno = 1;
    sudoers = file;
    sudoers_search_path = path;
    sudoers_switch_to_buffer(sudoers_create_buffer(fp, YY_BUF_SIZE));
    memset(&sudolinebuf, 0, sizeof(sudolinebuf));

    debug_return_bool(true);
}
```

`push_include_int` 先用 `expand_include(opath, host)` 展开 `%h` 等占位，然后检查包含栈容量：`idepth > MAX_SUDOERS_DEPTH`（宏值为 128）时打印 `too many levels of includes` 并报错返回 false，栈满时按 `SUDOERS_STACK_INCREMENT`（16）扩容。对于目录包含，函数还会校验目录与文件的属主、权限与符号链接等安全条件，再通过 `open_sudoers` 打开文件、读取内容并把缓冲压栈，使词法器从被包含文件继续扫描。具体分支显示包含深度与文件权限校验都在词法层完成，失败时是否中止取决于错误恢复配置；本段仅静态阅读。

### 23. include 目录压栈与弹栈恢复

原文件 `plugins/sudoers/toke.c` L6194-6254：
```c
bool
push_includedir(const char *opath, const char *host,
     struct sudoers_parser_config *conf)
{
    return push_include_int(opath, host, true, conf);
}

/*
 * Restore the previous sudoers file and buffer, or, in the case
 * of an includedir, switch to the next file in the dir.
 * Returns false if there is nothing to pop, else true.
 */
static bool
pop_include(void)
{
    struct path_list *pl;
    FILE *fp;
    debug_decl(pop_include, SUDOERS_DEBUG_PARSER);

    if (idepth == 0 || YY_CURRENT_BUFFER == NULL)
	debug_return_bool(false);

    if (!keepopen)
	fclose(YY_CURRENT_BUFFER->yy_input_file);
    sudoers_delete_buffer(YY_CURRENT_BUFFER);
    /* If we are in an include dir, move to the next file. */
    while ((pl = SLIST_FIRST(&istack[idepth - 1].more)) != NULL) {
	SLIST_REMOVE_HEAD(&istack[idepth - 1].more, entries);
	fp = open_sudoers(pl->path, NULL, false, &keepopen);
	if (fp != NULL) {
	    sudolinebuf.len = sudolinebuf.off = 0;
	    sudolinebuf.toke_start = sudolinebuf.toke_end = 0;
	    sudo_rcstr_delref(sudoers);
	    sudo_rcstr_delref(sudoers_search_path);
	    sudoers_search_path = pl->path;
	    sudoers = sudoers_search_path;
	    sudo_rcstr_addref(sudoers);
	    sudolineno = 1;
	    sudoers_switch_to_buffer(sudoers_create_buffer(fp, YY_BUF_SIZE));
	    free(pl);
	    break;
	}
	/* Unable to open path in include dir, go to next one. */
	sudo_rcstr_delref(pl->path);
	free(pl);
    }
    /* If no path list, just pop the last dir on the stack. */
    if (pl == NULL) {
	idepth--;
	sudoers_switch_to_buffer(istack[idepth].bs);
	free(sudolinebuf.buf);
	sudolinebuf = istack[idepth].line;
	sudo_rcstr_delref(sudoers);
	sudoers = istack[idepth].file;
	sudo_rcstr_delref(sudoers_search_path);
	sudoers_search_path = istack[idepth].path;
	sudolineno = istack[idepth].lineno;
	keepopen = istack[idepth].keepopen;
    }
    debug_return_bool(true);
}
```

`push_includedir` 与 `push_include` 是外部调用入口，包装目录或单文件包含；`pop_include` 在当前包含文件读到末尾时执行：关闭当前 FILE、释放缓冲、恢复上一层的 `sudoersin`、`sudoerslineno` 与状态，并递减 `idepth`；若已回到最外层则返回 true 结束整个扫描，否则继续读取上一层缓冲。该段与 `push_include_int` 的压栈对称，保证被包含文件的错误行号与包含位置可恢复。相关全局变量与 `init_lexer`、`sudoers_input` 一起维护扫描状态。

### 24. sudoers_input 的缓冲读取与换行补齐

原文件 `plugins/sudoers/toke.c` L6289-6354：
```c
static int
sudoers_input(char *buf, yy_size_t max_size)
{
    char *cp;
    size_t avail = sudolinebuf.len - sudolinebuf.off;
    debug_decl(sudoers_input, SUDOERS_DEBUG_PARSER);

    /* Refill line buffer if needed. */
    if (avail == 0) {
	/*
	 * Some getdelim(3) implementations write NUL to buf on EOF.
	 * We peek ahead one char to detect EOF and skip the getdelim() call.
	 * This will preserve the original value of the last line read.
	 */
	int ch = getc(sudoersin);
	if (ch == EOF)
	    goto sudoers_eof;
	ungetc(ch, sudoersin);
	avail = (size_t)getdelim(&sudolinebuf.buf, &sudolinebuf.size, '\n', sudoersin);
	if (avail == (size_t)-1) {
sudoers_eof:
	    /* EOF or error. */
	    if (feof(sudoersin))
		debug_return_int(0);
	    YY_FATAL_ERROR("input in flex scanner failed");
	}

	/* getdelim() can return embedded NULs, truncate if we find one. */
	cp = memchr(sudolinebuf.buf, '\0', avail);
	if (cp != NULL) {
	    *cp++ = '\n';
	    *cp = '\0';
	    avail = (size_t)(cp - sudolinebuf.buf);
	}

	/* Add trailing newline if it is missing. */
	if (sudolinebuf.buf[avail - 1] != '\n') {
	    if (avail + 2 >= sudolinebuf.size) {
		cp = realloc(sudolinebuf.buf, avail + 2);
		if (cp == NULL) {
		    YY_FATAL_ERROR("unable to allocate memory");
		    debug_return_int(0);
		}
		sudolinebuf.buf = cp;
		sudolinebuf.size = avail + 2;
	    }
	    sudolinebuf.buf[avail++] = '\n';
	    sudolinebuf.buf[avail] = '\0';
	}

	sudo_debug_printf(SUDO_DEBUG_DEBUG, "%s:%d: %.*s", sudoers, sudolineno,
	    (int)(avail -1), sudolinebuf.buf);

	sudolinebuf.len = avail;
	sudolinebuf.off = 0;
	sudolinebuf.toke_start = sudolinebuf.toke_end = 0;
    }

    if (avail > max_size)
	avail = max_size;
    memcpy(buf, sudolinebuf.buf + sudolinebuf.off, avail);
    sudolinebuf.off += avail;

    debug_return_int((int)avail);
}

```

`sudoers_input` 从当前输入缓冲取数据：若遇到 NUL 字节则以 `incomplete line` 报错并截断，随后把剩余内容复制到 flex 缓冲；当读到末尾且末尾没有换行时会补一个换行符，使最后一行能被词法规则正常结束。该函数还维护行号与缓冲位置，并在出错时记录 `sudoers_errstr`。这是输入层面对无末尾换行与内嵌 NUL 的防护，与归档文件本身必须有末尾换行是不同层次；本段只读文本，未调用该函数。
