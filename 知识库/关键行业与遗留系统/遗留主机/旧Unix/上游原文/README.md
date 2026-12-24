# 上游原文归档说明：AIX、Solaris、HP-UX 认证口令机制与 PAM 配置

本目录保存 [认证与口令机制.md](../认证与口令机制.md) 与 [拆解注释/PAM配置注释.md](../拆解注释/PAM配置注释.md) 引用与核对的散列模块、系统头文件/man 页、PAM 模块源码、配置语法文档、提供方代码与 HP-UX man 页 HTML。除两处注明外均按原字节复制，未做翻译或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线核对。

- 版权与分发边界：
  - `hashcat` 为 MIT（许可文件为上游 `docs/license.txt`）；
  - `illumos-gate` 为 Common Development and Distribution License（CDDL，`usr/src/OPENSOLARIS.LICENSE`，文件头 `CDDL HEADER`）；
  - `linux-pam` 按其 `Copyright`/`COPYING` 采用 BSD 风格三条件许可，或选择按 GNU GPL 条款分发（非单一 MIT）；
  - `puppet` 为 Apache License 2.0；
  - HP-UX man 页 HTML 版权归 Hewlett-Packard（HP），本目录文件取自 `unix.com` 公开 man 页镜像。
  以上非 MIT 上游与 HP-UX 手册 HTML **独立归档，不并入自写 MIT 内容**，保留原许可文本、版权头与文件内条件。

- 证据状态：`静态摘录` / `文档核对`（未在 AIX、Solaris、HP-UX 或运行 PAM 的真实主机上执行登录、改密或散列破解；hashcat 模块仅作算法与格式静态对照，不表示对现场散列执行破解）。

## 来源 URL、固定版本与许可

| 子目录或文件 | 上游项目与 URL | 固定分支与 commit | 许可与许可文件 | 源文件数（不含许可） |
| --- | --- | --- | --- | --- |
| `hashcat/` | hashcat/hashcat，<https://github.com/hashcat/hashcat> | 分支 `master`，commit `8d168facaf89fee10992e32f561de8943aedee2b`（`src/Makefile` 标 `PRODUCTION_VERSION := v8.1.0`） | MIT（`hashcat/docs/license.txt`） | 6 |
| `illumos-gate/` | illumos/illumos-gate，<https://github.com/illumos/illumos-gate> | 分支 `master`，commit `e9ca1bbb26cad8329c3ee8858b7c5482600f15e8` | CDDL（`illumos-gate/usr/src/OPENSOLARIS.LICENSE`） | 4 |
| `linux-pam/` | linux-pam/linux-pam，<https://github.com/linux-pam/linux-pam> | 分支 `master`，commit `5179235cc97652c68022931125382cad82d4e41e`（`meson.build` 标 `version: '1.7.4'`） | BSD 风格三条件或 GPL 可选条款（`linux-pam/COPYING`、`linux-pam/Copyright`） | 5 |
| `puppet/` | puppetlabs/puppet，<https://github.com/puppetlabs/puppet> | 分支 `main`，commit `e227c27540975c25aa22d533a52424a9d2fc886a` | Apache-2.0（`puppet/LICENSE`） | 2 |
| `hpux_prpwd_4.html`、`hpux_getprpw_1m.html`、`hpux_pwconv_1m.html` | `unix.com` 公开 HP-UX man 页镜像（逐 URL 见下表） | 页面无版本 commit；抓取日期 2026-12-24 | 版权归 Hewlett-Packard（HP）；镜像站页面 | 3（HTML 文档） |

### HP-UX man 页 HTML 原始 URL

| 归档文件 | 原始 URL | 页面主题 | 抓取日期 |
| --- | --- | --- | --- |
| `hpux_prpwd_4.html` | <https://www.unix.com/man_page/hpux/4/prpwd/> | `prpwd(4)`：trusted system 受保护口令数据库 | 2026-12-24 |
| `hpux_getprpw_1m.html` | <https://www.unix.com/man_page/hpux/1m/getprpw/> | `getprpw(1m)`：显示受保护口令数据库设置 | 2026-12-24 |
| `hpux_pwconv_1m.html` | <https://www.unix.com/man_page/hpux/1m/pwconv/> | `pwconv(1m)`：安装、更新或检查 `/etc/shadow` | 2026-12-24 |

## 各文件说明

| 归档相对路径 | 原仓库路径或原始 URL | 选取内容与关键位置 |
| --- | --- | --- |
| `hashcat/src/modules/module_06300.c` | `src/modules/module_06300.c` | `HASH_NAME = "AIX {smd5}"`、`KERN_TYPE = 6300`（L21–22），`ROUNDS_MD5CRYPT = 1000`（L36），签名 `{smd5}`（L37），测试样例 `ST_HASH`（L28），token 解析（L167–192：签名长 6、`$` 分隔、盐长 0–8、摘要长 22、默认 1000 轮及可选 `rounds=` 覆盖） |
| `hashcat/src/modules/module_40015.c` | `src/modules/module_40015.c` | `AIX {ssha256}`、`KERN_TYPE = 40015`、`HASH_RECIPE = "pbkdf2_sha256(pass, salt, iter, 32)"`（L21–23），`ST_HASH`（L31），迭代字段解析（L276–289：`iter` 上限 31，`salt_iter = (1u << iter) - 1`） |
| `hashcat/src/modules/module_40016.c` | `src/modules/module_40016.c` | `AIX {ssha512}`、`KERN_TYPE = 40016`、`HASH_RECIPE = "pbkdf2_sha512(pass, salt, iter, 64)"`（L21–23、L22），`ST_HASH`（L31），`iter` 上限 31 与 `salt_iter` 公式（L452–456） |
| `hashcat/src/modules/module_01800.c` | `src/modules/module_01800.c` | `sha512crypt $6$, SHA512 (Unix)`、`-m 1800`（L21–22），`ST_HASH`（L29），`ROUNDS_SHA512CRYPT = 5000`（L52），签名 `$6$`（L53、L479），`salt_iter` 赋值（L499） |
| `hashcat/src/modules/module_07400.c` | `src/modules/module_07400.c` | `sha256crypt $5$, SHA256 (Unix)`、`-m 7400`（L21–22），`ST_HASH`（L29），默认 5000 轮与 `$5$` 签名（L46–47、L294、L314） |
| `hashcat/tools/test_modules/lib/aix.py` | `tools/test_modules/lib/aix.py` | AIX `{ssha1}`/`{ssha256}`/`{ssha512}` 测试生成参考：`ITOA64` 字母表（L13）、3 字节高位在前编码 `encode()`（L16–41）、`generate_hash()` 迭代字段为 `iterations.bit_length() - 1`（L44–47）、`verify_hash()` 以 `1 << int(data[0])` 还原迭代次数（L50–68）。许可头为 MIT |
| `illumos-gate/usr/src/head/shadow.h` | `usr/src/head/shadow.h` | `LOCKSTRING "*LK*"`（L54）、`NOLOGINSTRING "NP"`（L55）、`struct spwd` 字段定义 `sp_namp`…`sp_flag`（L61–72）与 `getspnam`/`getspent` 声明（L82–92） |
| `illumos-gate/usr/src/man/man5/shadow.5` | `usr/src/man/man5/shadow.5` | `/etc/shadow` 九冒号分隔字段（L18、L27），password 字段为 `crypt(3C)` 值或 lock 串或空串（L46–51）、`*LK*` 锁串定义（L53–54），`min`/`max`/`warn` 为 `-1` 禁用口令老化（L131），NSS `/etc/nsswitch.conf` `passwd:` 策略与口令老化关系（L221–229） |
| `illumos-gate/usr/src/lib/crypt_modules/sha256/crypt_sha.c` | `usr/src/lib/crypt_modules/sha256/crypt_sha.c` | `ROUNDS_DEFAULT 5000`、`ROUNDS_MIN 1000`、`ROUNDS_MAX 999999999`（L66–68），SHA-256 `$5` 与 SHA-512 `$6` `crypt_alg_magic`（L70–94），`rounds=` 参数名与 `getrounds()`（L120–145） |
| `illumos-gate/usr/src/lib/pam_modules/authtok_get/authtok_get.c` | `usr/src/lib/pam_modules/authtok_get/authtok_get.c` | Solaris PAM `authtok_get` 模块：`pam_sm_authenticate`（L222 起）、读取 `PAM_AUTHTOK` 与 `PAM_REPOSITORY`（L258、L270）、空口令拒绝并记 `LOG_AUTH` 日志（L318–321）、提示 `"Password: "` 取口令后写入 `PAM_AUTHTOK` 并 `memset` 清零临时缓冲（L328–336） |
| `linux-pam/conf/pam.conf` | `conf/pam.conf` | 传统 `/etc/pam.conf` 四列布局注释（`service type control module-path ...args`，L8–9）及 `chfn`/`ftp`/`login` 示例行（L14–45），含 `required`/`requisite`/`optional` 和 `pam_listfile`/`pam_securetty`/`pam_unix` 组合 |
| `linux-pam/doc/man/pam.conf-syntax.xml` | `doc/man/pam.conf-syntax.xml` | `service type control module-path module-arguments` 语法行（L17），`required`/`requisite`/`sufficient`/`optional`/`include` 词条（L125–193），高级 `[value1=action1 ...]` 语法（L211–243）及四关键字等价表达式（L343–375） |
| `linux-pam/modules/pam_unix/pam_unix_auth.c` | `modules/pam_unix/pam_unix_auth.c` | `pam_sm_authenticate`（L92 起）：`pam_get_user`（L115）、`pam_get_authtok` 取 `PAM_AUTHTOK`（L152）、`_unix_verify_password` 校验（L171） |
| `linux-pam/modules/pam_unix/passverify.c` | `modules/pam_unix/passverify.c` | `strip_hpux_aging`（L56–70，非 `$` 且长度大于 13 时截去 13 位之后的 HP-UX 老化后缀，L80 调用），`verify_pwd_hash`（L72–181）：空口令与 `nullok` 判定（L83–94）、`*`/`!` 拒绝（L95–96）、`$1$` 与 `bigcrypt`/`crypt` 分支（L98–162）、`pam_consttime_streq` 常量时间比较（L169–173）；`helper_verify_password` 调 `verify_pwd_hash`（L1043–1055） |
| `linux-pam/modules/pam_unix/bigcrypt.c` | `modules/pam_unix/bigcrypt.c` | `bigcrypt` 算法说明（L1–22：Digital UNIX C2 algorithm 0 风格，8 字符分块、前块结果作后块 salt），入口 `bigcrypt()`（L52） |
| `puppet/lib/puppet/provider/user/aix.rb` | `lib/puppet/provider/user/aix.rb` | AIX provider 注释：最大口令周期单位是 WEEKs 不是天（L10）；命令 `/usr/sbin/lsuser` 等（L26 起）；`parse_password` 按 `<user>:` stanza 与 `password = <value>` 解析 `/etc/security/passwd`（L166–188）；`password` 读取 ASCII 文件 `/etc/security/passwd`（L197–204）；`password=` 使用加密口令与清 flags 选项经 `chpasswd` 设置（L206–223） |
| `puppet/lib/puppet/provider/user/hpux.rb` | `lib/puppet/provider/user/hpux.rb` | HP-UX provider：`Etc.getpwnam` 口令字段为 `*` 时检查 `/tcb/files/auth/<首字母>/<用户名>` 并解析 `u_pwd` 字段（L62–76）；`trusted` 方法用 `exec_getprpw('root', '-m uid')` 检查 `uid=0`（L83–88）；`exec_getprpw` 调用 `/usr/lbin/getprpw`（L90–92） |
| `hpux_prpwd_4.html` | <https://www.unix.com/man_page/hpux/4/prpwd/> | 受保护口令库与 `/etc/passwd` 并存且用户须先定义于 `/etc/passwd`，用户名/UID 不一致则账户无效；按首字母目录组织；字段用户值覆盖系统默认值；包含示例 `:u_pwd=aZXtu1kmSpEzm:`。注：该镜像页部分 `<dt>` 关键字标签为空，正文引用时结合 `hpux.rb` 的 `u_pwd` 解析与示例字段交叉核对 |
| `hpux_getprpw_1m.html` | <https://www.unix.com/man_page/hpux/1m/getprpw/> | `getprpw` 仅受信系统超级用户可用；`-m` 参数说明；提及未指定数据库配置时参照 `nsswitch.conf(4)`；列出 `u_pwd`/`uid`/锁定原因位等返回字段说明（数值时间以天返回等约定） |
| `hpux_pwconv_1m.html` | <https://www.unix.com/man_page/hpux/1m/pwconv/> | `pwconv` 将 `/etc/passwd` 非 `x` 口令项迁入 `/etc/shadow` 并把 `/etc/passwd` 口令位写为 `x`（非可信系统 `/etc/shadow` 流程）；`WARNINGS` 明确「HP-UX 11i Version 3 is the last release to support trusted systems functionality」 |

## 已知缺口与排除范围

- AIX 官方 `/etc/security/login.cfg`（`SYSTEM`/`auth_type`）手册页与 `/etc/security/passwd` IBM 官方 HTML 未抓取：puppet 注释中的 `ibm.com/support/knowledgecenter` 旧链接会跳转至 `www.ibm.com/docs`（2026-12-24 直连返回 HTTP 403）。AIX LAM/`SYSTEM` 认证后端配置细节在主文档标为「写卡时核对」。
- HP-UX 官方文档门户未直接抓取，HP-UX 机制核对基于上述公开 man 页镜像 HTML 与 Puppet provider 源码；`getprpw` man 页部分代码字体词在 HTML 中缺失（镜像排版问题），参数名以 `hpux.rb` 实际调用（`/usr/lbin/getprpw`、`-m uid`）及现场命令 `--help`/man 为准。
- `puppet` `aix.rb` 继承的 `Puppet::Provider::AixObject` 父类与 `linux-pam` 的 `pam_modutil_*`/`_pam_types.h` 未复制，属上游未选文件；`linux-pam` `conf/pam.conf` 是源码包自带参考示例（含旧式 `md5` 参数示例），不等价于任何发行版的现行默认栈，主文档已明确提示不得直接照搬。
- 排除 vendor、二进制与超过 5 MB 文件。`SHA256SUMS.txt` 记录本目录除自身外全部文件（含本 `README.md`）的 SHA-256，每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
