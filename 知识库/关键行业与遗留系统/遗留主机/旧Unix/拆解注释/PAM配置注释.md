# PAM 配置语法与认证校验链拆解注释（R-DEEP-166）

## 1. 标题与范围

本文逐行拆解 Linux-PAM 上游配置语法文档与示例 `pam.conf`、注解 `pam_unix` 认证函数链与 Solaris `authtok_get` 的对照差异，并说明哪些规则适用于 Linux-PAM、哪些不能直接套用到 Solaris 或 AIX 原生 LAM 栈。口令散列格式、各平台存储文件位置与 hashcat 对照见主文档 [../认证与口令机制.md](../认证与口令机制.md)。

证据状态：**静态摘录**（源码、XML man 源文件与配置示例静态阅读；未在 Linux/Solaris/AIX/HP-UX 上执行登录栈或改密测试）。上游示例中的模块参数 `md5` 是历史参考写法，**不是现代发行版默认配置**，严禁把示例整段直接覆盖生产 `/etc/pam.conf` 或 `/etc/pam.d/*`。

## 2. 配置文件行格式与 control 控制位

### 2.1 五段式行格式

[pam.conf-syntax.xml L16–18](../上游原文/linux-pam/doc/man/pam.conf-syntax.xml) 给出的语法行为：

`<emphasis remap="B"> service  type  control  module-path  module-arguments</emphasis>`

对照上游自带示例 [conf/pam.conf L8–9](../上游原文/linux-pam/conf/pam.conf) 的四列注释 `# serv. module ctrl module [path] ...[args..]` / `# name type flag`：字段依次为：

1. `service`：服务名（如 `login`、`ftp`、`sshd` 等，具体服务名由应用调用 `pam_start` 时传入）；`/etc/pam.conf` 单文件模式下首列写服务名，而在 `/etc/pam.d/<服务>` 分文件模式下首列服务名通常省略、行首从 `type` 开始（分文件行格式以现场 PAM 版本 man `pam.d` 核对，写卡时核对）。
2. `type`：管理组类型，示例中出现 `auth`（认证口令/凭据）、`account`（账户有效期/时间/登录限制检查）、`password`（口令更新栈）、`session`（会话建立/清理，如 `login session required pam_unix.so` L45）。注意同名服务在四种 `type` 下的栈是**独立调用**的：改 `auth` 栈放行不等于 `account` 栈允许（例如 `account` 的 `pam_time.so` 仍可拒绝登录）。
3. `control`：控制标记（见下节），或 `[value1=action1 ...]` 扩展语法；若使用扩展方括号形式，方括号内部空格与键值对需按 PAM 解析器规则书写。
4. `module-path`：模块名或路径（示例为 `pam_unix.so` 等；是否写绝对路径取决于系统 PAM 搜索路径配置，写卡时核对）。
5. `module-arguments`：传给模块的空格分隔参数（如 `shadow md5 use_authtok`、`item=user sense=deny file=/etc/ftpusers onerr=succeed`）；示例中反斜杠 `\` 行末续行（如 [pam.conf L26–27](../上游原文/linux-pam/conf/pam.conf)）表示一条配置逻辑行跨两行书写，解析时拼接为同一模块参数列表。

### 2.2 四个基本控制关键字与 `include`/`substack`

来源：[pam.conf-syntax.xml L125–193](../上游原文/linux-pam/doc/man/pam.conf-syntax.xml)：

| 关键字 | 上游原文行为（段落核心） | 注解与栈交互后果 |
| --- | --- | --- |
| `required` | 失败「will ultimately lead to the PAM-API returning failure but only after the remaining stacked modules ... have been invoked」（L128–132） | 本行失败**不会立即中断**后续同类型栈，后续模块仍会被调用（可用于让审计/计数模块记录到本次尝试），最终返回失败 |
| `requisite` | 失败时「control is directly returned to the application or to the superior PAM stack」；返回值取第一个失败的 required/requisite 模块（L140–144） | **立即短路返回**。放在 `pam_unix` 之前（如 `pam_listfile`/`pam_securetty`/`pam_shells`）可在进入口令模块前拦截禁入用户/受限终端；但也可能暴露「用户存在性差异」（上游 L145–150 专门提示了密码暴露风险与账户枚举信息权衡） |
| `sufficient` | 成功且之前无 `required` 失败时立即向应用返回成功、不再调用后续模块；失败则被忽略，继续处理栈（L158–163） | 经典误配点：若放在 `pam_unix` **之前**且可被绕过（例如误加的匿名/信任模块），会直接跳过后续口令验证；放在 `pam_unix` 之后通常用于「本机口令成功后忽略额外二次检查」，需逐个审查其失败分支 |
| `optional` | 成功或失败「is only important if it is the only module in the stack associated with this service+type」（L171–173） | 栈里还有其他非 optional 模块时，单行成败不影响最终返回码；但如果整栈只剩 `optional` 模块且它失败，结果仍可能失败——不能因为写了 `optional` 就默认一定放行 |

**`include` 与 `substack` 的区别**：`include`（L178–185）把参数指定配置文件中的同类型行纳入当前栈；XML 中两者都说明包含给定类型行，但 `substack` 条目（L187–195）额外解释：`done` 和 `die` 动作在 substack 中只跳过/结束 **substack 内部**的求值，不会跳过整个完整模块栈，而 `include` 语境下不享受这一隔离边界（核对复杂跳转配置时须区分）。

**高级 `[...]` 等价表达式**：`control` 也可写成 `[value1=action1 value2=action2 ...]`（L211）。`valueN` 对应模块函数返回值（如 `success`、`auth_err`、`user_unknown`、`cred_insufficient`、`maxtries`、`new_authtok_reqd` 等，L218–237），其中 `default` 表示「all valueN's not mentioned explicitly」（L240–241）；`actionN` 常见值有 `ignore`（模块返回状态不计入应用拿到的总返回码，L248–253）、`bad`（记为失败，若是第一个失败的模块则总返回码用它的状态值；所有返回码的默认动作即 `bad`，L258–265）、`die`（相当于 `bad` 的副作用是**立即终止模块栈并返回应用**，L270–275）以及 `ok`/`done`。

XML L343–375 给出的四个关键字精确等价表达式（写规则审计脚本时可直接按此展开比较）：

- `required` → `[success=ok new_authtok_reqd=ok ignore=ignore default=bad]`（L349–352）
- `requisite` → `[success=ok new_authtok_reqd=ok ignore=ignore default=die]`（L357–360）
- `sufficient` → `[success=done new_authtok_reqd=done default=ignore]`（L365–368）
- `optional` → `[success=ok new_authtok_reqd=ok default=ignore]`（L373–376）

注意 `requisite` 与 `required` 的展开式差异只在 `default` 是 `die` 还是 `bad`；`sufficient` 与 `optional` 对 `success`/`new_authtok_reqd` 的动作是 `done` 还是 `ok`——把 `done` 错改成 `ok` 就丧失了「成功立即返回、不再执行后续模块」的语义。

## 3. 上游 `pam.conf` 示例逐行注释

以下行取自上游 [conf/pam.conf](../上游原文/linux-pam/conf/pam.conf)，保留原顺序并解释为什么这样排栈；行号指向归档文件。

### 3.1 `chfn` 口令修改栈（L12–16）

`chfn auth required pam_unix.so`（L14）
条件与前提说明：用户执行修改个人信息（finger 信息）类工具时触发 `chfn` 服务的 PAM 认证。
作用与注释：先通过 `pam_unix.so` 校验当前用户口令；`required` 意味着若后面还有其他 `chfn auth` 模块也会跑完再报失败（本示例该 type 只有一行）。

`chfn account required pam_unix.so`（L15）
作用与注释：进入账户管理阶段，检查账户是否过期、口令是否到期需更换等（具体 `account` 检查项由 `pam_unix` 账户逻辑处理）；`auth` 通过但 `account` 拒绝时，用户仍无法完成该服务动作。

`chfn password required pam_unix.so shadow md5 use_authtok`（L16）
作用与注释：修改口令阶段调用 `pam_unix` 改密钩子。三个参数的含义须按本版本 PAM 源码与现场 man 核对：`shadow` 指示使用 shadow 口令文件相关接口；`use_authtok` 通常表示复用栈中上游模块已通过 `PAM_AUTHTOK` 设置的新口令 token 而不再次交互询问；`md5` 是早期发行版选择 MD5-crypt（`$1$`）的遗留参数——**在 hashcat 对照里 `$1$` 与 AIX `{smd5}`（`-m 6300`）不是同一种格式**，更不能因为示例写 `md5` 就以为现代系统口令用裸 MD5。现代系统默认往往已改为 `yescrypt` 或 `sha512` 等（具体算法按现场 `crypt` 实现与 PAM 参数核对，本批未归档 yescrypt 源码，写卡时核对）。

### 3.2 `ftp` 认证栈的拦截顺序（L24–30）

`ftp auth requisite pam_listfile.so item=user sense=deny file=/etc/ftpusers onerr=succeed`（L26–27）
作用与注释：`pam_listfile` 按列表判定用户。参数 `item=user` 取用户名，`sense=deny` 表示**在列表中即拒绝**，`file=/etc/ftpusers` 指定黑名单文件（FTP 系统服务常见封禁 root 等账户的机制即源于此类配置）。`onerr=succeed` 是极易忽略的放行分支：**当模块内部发生错误（例如 `/etc/ftpusers` 文件不存在或不可读）时返回成功**——从可用性角度避免 FTP 全挂，从安全角度意味着黑名单文件丢失时拒绝列表失效，攻击者若导致该文件不可读，列表防护就被旁路。审计基线必须把 `/etc/ftpusers` 的存在性、属主权限与内容纳入文件完整性监控。

`ftp auth requisite pam_shells.so`（L28）
作用与注释：检查用户登录 shell 是否在系统合法 shell 列表（如 `/etc/shells` 文件内容，具体路径按模块手册核对）中；`requisite` 保证非法 shell 账户在输入口令前就立即终止栈。这解释了 FTP 日志中出现「尚未到口令校验就失败」的现象——可能是 shell 被拒，而非口令错。

`ftp auth required pam_unix.so` 与 `ftp account required pam_unix.so`（L29–30）
作用与注释：前两道 `requisite` 都通过后才进入 Unix 口令认证，再由 `account` 检查账户/口令时效。若前面黑名单模块配成了 `sufficient` 之类异常值或把顺序颠倒，行为都会改变——核对 PAM 问题必须看**同服务、同 type 的完整有序序列**，不能只看某一行参数。

### 3.3 `login` 栈的 `securetty`、`pam_time` 与 `optional pam_group`（L37–45）

`login auth requisite pam_securetty.so`（L39）+ `login auth required pam_unix.so`（L40）
作用与注释：root 等受 `securetty` 约束的账户只能来自允许的 tty 设备；在 `pam_unix` 之前以 `requisite` 拦截，防止从非授权终端直接尝试 root 口令。误报边界：应急 Console、串口或特定终端类型未在 `securetty` 列表时，即使 root 口令完全正确也会登录失败，排查「root 密码错误」前先核对 `securetty` 日志。

`login auth optional pam_group.so`（L41）
作用与注释：按组成员资格在认证通过后动态补充组成员关系（模块功能说明以现场 man 为准）；标为 `optional` 表示其成败通常不左右整体认证结论。

`login account requisite pam_time.so`（L42）+ `login account required pam_unix.so`（L43）
作用与注释：`account` 栈先用 `pam_time` 做时间/终端/用户访问时段限制（`requisite` 拒绝即终止账户检查），再做 `pam_unix` 账户检查。这解释了「白天能登、夜间同口令登录失败」的正常策略现象，不属于口令泄露事件。

## 4. `pam_unix` 认证代码链与口令比对细节

### 4.1 `pam_sm_authenticate` 调用顺序

来源：[pam_unix_auth.c](../上游原文/linux-pam/modules/pam_unix/pam_unix_auth.c)：

1. **参数与上下文初始化**：L92 函数入口；L101 `ctrl = _set_ctrl(pamh, flags, NULL, NULL, NULL, argc, argv)` 解析 `nullok`、`md5` 等模块参数到控制位 `ctrl`；L105 分配 `ret_data`（传给后续 `pam_sm_setcred`/`pam_sm_acct_mgmt` 用），分配失败记 `LOG_CRIT` 并返回 `PAM_BUF_ERR`（L107–110）。
2. **取用户名并过滤特殊首字符**：L115 `pam_get_user(pamh, &name, NULL)`；L122–125 若用户名首字符是 `'-'` 或 `'+'`，记 `pam_syslog(pamh, LOG_NOTICE, "bad username [%s]", name)` 并置 `retval = PAM_USER_UNKNOWN` 返回（L118–121 注释说明历史上相关库对以 `+`/`-` 开头的用户名存在漏洞，故显式拒绝——这对应 NIS `+`/`-` 兼容语法攻击面）。`PAM_CONV_AGAIN` 被映射为 `PAM_INCOMPLETE`（L130–135），供非阻塞对话重入恢复。
3. **空口令快速通道（`nullok` 风险点）**：L144–149 调用 `_unix_blankpasswd(pamh, ctrl, name)`，若返回真则记 `LOG_DEBUG` 日志 `"user [%s] has blank password; authenticated without it"` 并直接 `retval = PAM_SUCCESS` 返回——**连口令提示都不弹**。是否允许空口令走此快速通道由 `ctrl` 中的空口令选项（`nullok` 类开关）决定；因此审计配置时应重点检索所有 `pam_unix.so` 行是否带 `nullok`/`nullok_secure` 之类参数（`nullok_secure` 具体可用性按现场 PAM 版本核对，写卡时核对）。
4. **取认证 token**：L152 `pam_get_authtok(pamh, PAM_AUTHTOK, &p, NULL)` 取得用户输入或上游模块已写入的口令；若返回码非成功，非 `PAM_CONV_AGAIN` 时记 `LOG_CRIT` `"auth could not identify password for [%s]"`（L154–156），`PAM_CONV_AGAIN` 映射为 `PAM_INCOMPLETE`（L157–164）。
5. **执行口令比对并返回**：L171 `retval = _unix_verify_password(pamh, name, p, ctrl)`，随后把局部指针 `name = p = NULL`（L172）清引用并经 `AUTH_RETURN` 宏收尾返回。

### 4.2 `verify_pwd_hash` 分支判定顺序（`passverify.c`）

来源：[passverify.c L56–196](../上游原文/linux-pam/modules/pam_unix/passverify.c)：

1. **预处理 HP-UX 老化后缀**：L80 先调用 `strip_hpux_aging(hash)`（定义于 L56–70）。逻辑为：仅当 `*hash != '$'` 且 `strlen(hash) > 13` 时，从 `hash + 13` 开始逐字符检查是否属于传统 crypt 字母表 `A-Za-z0-9./`（L59–61），遇到第一个不在该字母表的字符就写 `'\0'` 截断（L63–67）。注意它的条件是「非 `$` 开头」——`$5$`/`$6$` 等模块化散列不会进入截断分支，而 13 位之后的非字母表符号（如逗号 `,` 之类 HP-UX 传统老化分隔符，具体符号以平台 man 为准）会被切掉。
2. **空候选口令与空存储散列判定**：L83–85 若候选口令非空指针但首字符为 `'\0'` 且 `!nullok`，返回 `PAM_AUTH_ERR`；L86–94 若存储散列为空串（`hash_len == 0`），仅当候选口令也是空且 `nullok` 为真才 `PAM_SUCCESS`，否则 `PAM_AUTH_ERR`（存储空口令但候选非空同样拒绝）。
3. **锁定/禁用散列一票否决**：L95–96 `!p || *hash == '*' || *hash == '!'` 直接 `PAM_AUTH_ERR`。这解释了为什么 `/etc/shadow` 里以 `*` 开头（含 Solaris `*LK*`、`*NP*`、`!` 前缀）的值无论什么口令都过不了 `verify_pwd_hash`；但**注意它不会阻止上游 `pam_succeed_if` 或配错的 `sufficient` 旁路模块把整栈判为成功**——锁定语义依赖整栈顺序，不只看这一行。
4. **算法分支选择**：
   - `$1$` 前缀（L98–103）：走 `Goodcrypt_md5(p, hash)`，若不匹配再试一次兼容旧实现的 `Brokencrypt_md5(p, hash)` 并用 `pam_consttime_streq` 比较——为兼容历史上 MD5-crypt 实现缺陷保留的兼容路径。
   - 非 `$` 且长度 `>= 13`（L104–108）：调用 `bigcrypt(p, hash)`；若原 `hash_len == 13` 而返回串更长，调用 `pam_overwrite_string(pp + hash_len)` 覆写尾部多余字符以兼容传统 13 位比较长度。
   - 其余情况（L109 起，走通用 `crypt`/`crypt_r`）：支持 `$5$`/`$6$` 等模块化算法；若构建时启用 `CRYPT_CHECKSALT_AVAILABLE` 还含对禁用算法的检查分支（该外部库宏未在本批源码展开，具体行为写卡时核对）。
5. **常量时间比较与内存清理**：L169–173 `pp && pam_consttime_streq(pp, hash)` 相等才返回 `PAM_SUCCESS`，否则 `PAM_AUTH_ERR`；L176–177 对计算出的口令散列缓冲 `pp` 调 `_pam_delete(pp)` 清理后再返回。`is_pwd_shadowed`（L184–196）判断 `pw_passwd` 是否为 `"x"` 或 `"##<用户名>"`（L187–193）——前者是标准 shadow 占位，后者是部分传统系统的 shadow 引用形态，解析自写工具遇到这两种值时不应当成可破解散列。
6. **统一校验辅助入口**：归档 `README.md` 标出的 `helper_verify_password`（L1043–1055，本批核对行存在）同样调用 `verify_pwd_hash`，保证 `pam_unix` 认证与口令更新栈复用同一判定语义。

### 4.3 `bigcrypt`：8 字符分块链式加密

[bigcrypt.c](../上游原文/linux-pam/modules/pam_unix/bigcrypt.c) 头注释 L13–16 原文说明算法：「The cleartext is divided into blocks of SEGMENT_SIZE=8 characters or less. Each block is encrypted using the standard UNIX libc crypt function. The result of the encryption for one block provides the salt for the succeeding block.」L1–11 自述其实现 Digital UNIX C2 安全实现的 `algorithm 0`（默认算法），且声明基于公开接口与合理推测编写、与 Digital Equipment Corp 无关联；入口 `bigcrypt(const char *key, const char *salt)` 位于 L52。

机制含义：传统 13 位 `crypt` 只取口令前 8 字节有效位，而 `bigcrypt` 为了支持更长的口令，把长口令按 8 字符切成若干段，前一段的输出串充当后一段 `crypt` 的 salt（链条式串联），最终拼出远超 13 字符的结果。因此超过 13 位、`!`/`$` 之外的传统长散列若被错误地只取前 13 位比对，会忽略后段校验；反之把普通 DES 13 位串拿给不支持 `bigcrypt` 的工具也无法覆盖长口令分支。`bigcrypt` 结果缓冲区为静态分配（L18–20 注释提示返回指针指向会被下次调用覆盖的 static 数据），多线程调用需注意互斥保护。

## 5. Solaris `authtok_get` 与 Linux-PAM 取口令路径对照

来源：[authtok_get.c](../上游原文/illumos-gate/usr/src/lib/pam_modules/authtok_get/authtok_get.c)（illumos-gate，Solaris 系 PAM 模块）：

| 对比维度 | Solaris / illumos `authtok_get` | Linux-PAM `pam_unix`（`pam_unix_auth.c`） |
| --- | --- | --- |
| 模块职责 | 专司取得认证 token（口令），放入 PAM handle 供后续认证模块消费 | 自己完成取用户名、取 token 与口令比对全流程 |
| 已有 token 时的处理 | L258 `pam_get_item(pamh, PAM_AUTHTOK, ...)`；若 `password != NULL` 直接 `return PAM_IGNORE`（L262–263） | `pam_get_authtok(PAM_AUTHTOK, ...)`（L152）复用已有 token 或发起对话取新值 |
| 仓库信息读取 | L270 `pam_get_item(pamh, PAM_REPOSITORY, ...)` 读取 `PAM_REPOSITORY`（用于区分文件/LDAP 等仓库上下文） | Linux-PAM `pam_unix` 主链未见 `PAM_REPOSITORY` 读取分支 |
| 空口令拒绝与日志 | 空口令不被允许时置 `fail = 1`（L321），记 `__pam_log(LOG_AUTH \| LOG_NOTICE, "pam_authtok_get: %s: empty password not allowed for %s from %s.", service, user, rhost)`（L318–320，其中 `PAM_RHOST` 空时取 `"localhost"`，L312–317） | `verify_pwd_hash` 对空口令按 `nullok` 静默返回 `PAM_AUTH_ERR` 或 `PAM_SUCCESS`（L83–94）；`pam_unix` 在 `nullok` 空口令快速通道下甚至不打密码提示（L144–149） |
| 掩盖失败的面板提示 | L310–311 注释「We will ask for a password to mask the failure however」：即使上面已判 `fail = 1`，仍调用 `__pam_get_authtok(..., "Password: ", ...)`（L328–329）弹提示再判失败 | 无同等 `authtok_get` 式的「先置 fail 再统一弹提示」外层结构（外层 PAM 模块栈也可自行组装类似行为） |
| 敏感缓冲清理 | L323–326 与 L335–336 两次用 `memset(..., 0, strlen(...))` 后 `free` 清空临时口令缓冲，并在取得有效口令后 `pam_set_item(pamh, PAM_AUTHTOK, ...)`（L333–334） | 局部 `p` 由 PAM 框架管理，比对临时结果 `pp` 用 `_pam_delete`（`passverify.c` L176–177）清理 |

**平台适用边界结论**：
- 上述 XML 语法与 `[value=action]` 表达式是 **Linux-PAM** 文档（1.7.4 对应 commit）口径；Solaris 的 `/etc/pam.conf` 历史上同样采用四/五列控制标记形式，但 Solaris 支持的 control 关键字集合与 `authtok_get`、`pam_authtok` 等模块参数**不能直接按 Linux-PAM 1.7.4 语法照搬**（如 `include`/`substack` 或方括号细粒度动作在特定 Solaris 版本的可用性须查现场 `man pam.conf`，写卡时核对）。
- AIX 原生认证主要走 LAM `SYSTEM` 路由（`/etc/security/login.cfg`，IBM 文档 403 未取得，见主文档第 2.3 节），AIX 也可配置 AIX PAM；不能把 Linux `/etc/pam.d/common-auth` 结构直接套到 AIX 的认证排查上。现场排障第一步应先判断目标服务实际链接的是哪个 PAM 实现与配置文件路径（写卡时核对）。

## 6. 检测观测与核对清单

- **配置审计核对清单**：
  1. 导出目标系统全部 PAM 配置（`/etc/pam.conf` 或 `/etc/pam.d/` 下各服务文件，以及 `include` 引用的嵌套文件），按 `type` 分组并按行顺序展开 `include`，警惕只看顶层文件漏看被 `include` 文件末尾的 `sufficient`。
  2. 对每个服务检查 `auth` 栈中是否出现：第一个有效校验模块就是 `sufficient` 且无前置 `required`/`requisite` 失败约束；`pam_unix.so` 携带 `nullok` 参数；`pam_permit.so` 出现在 `auth` 非 `optional` 分支（`pam_permit` 模块源码未归档，其固定返回成功语义按 man 页核对，写卡时核对）。
  3. 检查 `pam_listfile` 是否带 `onerr=succeed`（L27），以及对应列表文件（如 `/etc/ftpusers`）是否存在、非软链接指向异常位置、权限是否仅 root 可写。
  4. 核对 `required` 是否被误改成 `[success=ok default=ignore]`（等价于忽略该模块所有失败结果）或 `sufficient`（与 L368 的 `[success=done ...]` 差异用脚本展开比对）。
- **日志与事件字段**：
  - syslog `authpriv`/`auth`（或 Solaris `LOG_AUTH`，`authtok_get.c` L318 直接指定 `LOG_AUTH`）facility；字段取时间戳、主机名、`service`（`pam_unix` 或 `authtok_get` 标识）、消息正文（`bad username`、`empty password not allowed`、`authentication failure` 等）与用户名/远端 IP。
  - Linux-PAM 审计消息（若应用开启 audit 回调，事件字段含 `pid`、`uid`/`auid`、`terminal`、`rhost`、`user` 等，具体键名按现场 `auditd` 版本核对）。
  - 文件完整性监控路径：PAM 配置文件目录、`/etc/ftpusers`、`/etc/shells`、`/etc/securetty`（具体文件名随发行版核对）与 PAM 模块 `.so` 二进制路径及 SHA-256。
- **ATT&CK 与误报边界**：
  - T1556.003（Modify Authentication Process: Pluggable Authentication Modules）：非变更窗口修改 PAM 配置、插入 `pam_permit`/`sufficient` 旁路或替换 `.so` 文件；常见误报为 LDAP/SSO 接入变更、系统大版本升级替换 `pam.d` 模板——必须关联包管理器校验与变更单。
  - T1078（Valid Accounts）：弱口令/空口令账户在 `nullok` 配置下成功登录；空口令快速通道的 `LOG_DEBUG` 日志（`pam_unix_auth.c` L145）在生产 syslog 默认级别（通常 info/notice）下可能根本不落盘，不能靠 grep 该字符串确认是否发生过空口令放行，应以配置静态核查为准。
  - T1110（Brute Force）：`authpriv` 中同一 `rhost` 短时多次口令失败；误报边界包括用户在多个 SSH/终端会话中挂着重试旧口令、监控探针错误配置凭据；`requisite` 在口令提示前拦截（如 `pam_shells`/`pam_securetty`）的失败记录形态与口令错误不同，需分开统计。
  - T1087.001（Account Discovery: Local Account，仅在已确认通过本地账户枚举行为采集时采用）或写卡时核对：`requisite` 与 `required` 的提前/延后失败在时间差和提示行为上不同（XML L145–150 亦讨论此类权衡），单次登录失败时间差异不能单独定性为枚举攻击。

## 来源与许可

- 来源：linux-pam（linux-pam/linux-pam），<https://github.com/linux-pam/linux-pam>；固定 commit `5179235cc97652c68022931125382cad82d4e41e`（`master`，`meson.build` 标注版本 `1.7.4`）；取得时间 2026-12-24；许可 BSD 风格三条件许可或 GNU GPL 可选条款（见 [COPYING](../上游原文/linux-pam/COPYING) 与 [Copyright](../上游原文/linux-pam/Copyright)，非单一 MIT）。库内归档文件：[pam.conf](../上游原文/linux-pam/conf/pam.conf)、[pam.conf-syntax.xml](../上游原文/linux-pam/doc/man/pam.conf-syntax.xml)、[pam_unix_auth.c](../上游原文/linux-pam/modules/pam_unix/pam_unix_auth.c)、[passverify.c](../上游原文/linux-pam/modules/pam_unix/passverify.c)、[bigcrypt.c](../上游原文/linux-pam/modules/pam_unix/bigcrypt.c)。适用条件：本文按 Linux-PAM 源码注释其配置语法与 `pam_unix` 逻辑，不等同于 Solaris、HP-UX 或 AIX 原生 PAM 的全部实现；上游配置示例中的 `md5` 参数为历史样例，不作为现行推荐。Linux-PAM 材料**独立归档，不并入自写 MIT 内容**。
- 来源：illumos-gate（illumos/illumos-gate），<https://github.com/illumos/illumos-gate>；固定 commit `e9ca1bbb26cad8329c3ee8858b7c5482600f15e8`（`master`）；取得时间 2026-12-24；许可 Common Development and Distribution License（CDDL，见 [OPENSOLARIS.LICENSE](../上游原文/illumos-gate/usr/src/OPENSOLARIS.LICENSE)）。库内归档文件：[authtok_get.c](../上游原文/illumos-gate/usr/src/lib/pam_modules/authtok_get/authtok_get.c)。适用条件：作为 Solaris/illumos PAM 认证 token 模块的静态实现参照，现场 Solaris 版本参数与日志路径以本机 man 页核对。CDDL 材料**独立归档，不并入自写 MIT 内容**。
- 未覆盖缺口：本批未归档 `pam_listfile.so`、`pam_shells.so`、`pam_securetty.so`、`pam_group.so`、`pam_time.so` 各自模块源码与 man XML（仅按配置行与上游通用语义说明，参数边界已注明以现场 man 核对）；AIX `/etc/security/login.cfg` LAM 官方页因 IBM 站点 HTTP 403 未归档；所有行均未经真机 PAM 栈执行验证。
- 自写注释、对照表与核对清单由项目补写，采用 MIT 许可；仅用于授权环境的配置审计与防御排查，修改 PAM 栈前必须在隔离环境验证并保留控制台回退手段。
- 证据状态：`静态摘录`。
