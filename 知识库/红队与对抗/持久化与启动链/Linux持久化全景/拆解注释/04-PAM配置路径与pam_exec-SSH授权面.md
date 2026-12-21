# 04 PAM 配置路径与 `pam_exec`、OpenSSH 授权面

对象（均属上游原文，固定提交见 [上游原文/README.md](../上游原文/README.md)）：

- [`linux-pam/doc/man/pam.conf.5.xml`](../上游原文/linux-pam/doc/man/pam.conf.5.xml) 32–66
- [`linux-pam/modules/pam_exec/pam_exec.8.xml`](../上游原文/linux-pam/modules/pam_exec/pam_exec.8.xml) 18–48、56–80、101–114、117–126、130–136、139–148、150–174、176–188、195–201、279–291
- [`openssh/sshd_config.5`](../上游原文/openssh/sshd_config.5) 271–327、738–758、1006–1018、1318–1328、1387–1440、1589–1599、1649–1662、2049–2057、2119–2132
- [`openssh/sshd.8`](../上游原文/openssh/sshd.8) 375–408、446–460、525–545、556–575、600–604、644–655、693–699

静态阅读，未在主机上执行 `pamtester`、`sshd -T` 或登录测试。linux-pam 许可为 [COPYING](../上游原文/linux-pam/COPYING) 与 [Copyright](../上游原文/linux-pam/Copyright)，OpenSSH 许可为 [LICENCE](../上游原文/openssh/LICENCE)。

## 1. PAM 配置文件的查找顺序（pam.conf.5.xml 32–66）

- **32–35 行 `/etc/pam.conf`**：单一配置文件形式。
- **38–45 行 `/etc/pam.d`**：只要这个目录存在，`/etc/pam.conf` 就被忽略（42–43 行）。多数发行版都装了 `/etc/pam.d`，所以 `/etc/pam.conf` 一般是一份“写了也不生效”的诱饵文件——检测时不要因为它在就当成活动配置。
- **48–55 行 `/usr/lib/pam.d`**：厂商配置目录；`/etc/pam.d` 下同名文件覆盖这里（52–53 行）。
- **57–66 行 `%vendordir%/pam.d`**：仅在启用 `with_vendordir` 编译条件时存在；`/etc/pam.d` 与 `/usr/lib/pam.d` 的同名文件都覆盖它（62–64 行）。

注释：

- 有效配置面有三个（`/etc/pam.d`、`/usr/lib/pam.d`、可选的 vendor 目录），优先级 `/etc/pam.d` 最高。清点服务级 PAM 栈时要看同名文件在各目录的完整覆盖关系；只读 `/etc/pam.d` 会漏掉 `/usr/lib/pam.d` 里被沿用、未被覆盖的栈。
- 服务名到文件名的映射由调用程序决定（例如 sshd 默认查 `sshd`，`PAMServiceName` 可改，见 ss d_config.5 1418 行）。`sshd_config.5:1418` 的 `PAMServiceName` 在 `Match` 允许列表（1387–1440 行）里，意味着**不同用户/来源可以命中不同 PAM 服务名**，从而落入不同的栈文件。
- 栈文件里每行是 `type control module-path module-args`；`include`/`substack` 会引到别的文件，清点时需沿引用展开（格式部分本目录未归档 pam.d.5，属规范常识）。

## 2. `pam_exec` 的调用面（pam_exec.8.xml 18–48、56–80）

- **18–48 行语法**：`pam_exec.so [debug] [expose_authtok] [seteuid] [quiet] [quiet_log] [stdout] [log=file] [type=type] command ...`。选项都是可选且不重复，末尾必带 `command` 与参数。
- **56–80 行描述**：模块运行外部命令；子进程环境由 PAM 环境列表加上 `PAM_RHOST`、`PAM_RUSER`、`PAM_SERVICE`、`PAM_TTY`、`PAM_USER`、`PAM_TYPE` 组成（62–74 行）；`PAM_TYPE` 的取值包含 `account`、`auth`、`password`、`open_session`、`close_session`。手册明确提醒：**`pam_exec` 调用的命令要意识到用户可能对它的环境有控制权**（78–79 行）。

注释：

- `pam_exec` 是 PAM 栈里最直接的“外部程序挂钩”：在 `/etc/pam.d/xxx` 任意一行写上 `pam_exec.so <脚本>`，对应操作（登录、改密、会话打开/关闭等）就会以 root 身份运行脚本。持久化上它等价于“随某类认证事件触发”。
- 触发频率与阶段取决于该行落在栈的哪个 type；`type=type` 选项（130–136 行）让同一行只在模块类型匹配时才跑。
- 环境变量里的 `PAM_USER`、`PAM_RHOST` 等来自不可信输入，脚本若把它们拼进命令行要防注入；对检测方来说这意味着 `pam_exec` 进程的命令行可能带攻击者可控内容。

## 3. `pam_exec` 各选项的语义（pam_exec.8.xml 101–188）

| 行号 | 选项 | 含义 | 失配时的后果（注释） |
|---|---|---|---|
| 101–114 | `expose_authtok` | 认证与改密阶段把密码从 stdin 交给命令，只给前 `PAM_MAX_RESP_SIZE` 字节 | 命令可读到明文口令；启用即属高危配置 |
| 117–126 | `log=file` | 命令输出追加到 `file` | 日志写到外部文件，不进入 auth.log/journal 的常规路径，容易漏看 |
| 130–136 | `type=type` | 只有模块类型匹配时才运行 | 不为该阶段时不触发 |
| 139–148 | `stdout` | 默认输出写 `/dev/null`；指定后重定向回调用程序 | 不指定时命令输出不可见，检测上无 stdout 线索 |
| 150–161 | `quiet` | 默认失败时回显外部命令的退出状态；指定后不显示 | 失败不给人看，但不消除日志 |
| 163–174 | `quiet_log` | 默认失败时日志记录退出状态；指定后不写这条日志 | `quiet_log` 会压掉失败日志，是日志盲区来源 |
| 176–188 | `seteuid` | 默认用 real UID；指定后用 effective UID | 以谁的身份执行影响脚本能改哪些文件 |
| 195–201 | 模块类型 | 支持全部四种 PAM 类型（account/auth/password/session 族） | — |
| 203–277 | 返回值 | `PAM_SUCCESS`、`PAM_BUF_ERR`、`PAM_CONV_ERR`、`PAM_INCOMPLETE`、`PAM_SERVICE_ERR`、`PAM_SYSTEM_ERR`、`PAM_IGNORE` | control 写成 `required`/`requisite` 时命令失败会直接拒绝登录 |

注释：

- 失败条件：`required` 的 `pam_exec` 行命令返回非零会让整个认证失败——这是“误配导致锁死”与“故意阻断”都可能出现的形态；`optional` 则静默继续（control 语义属 pam.d.5 的规范常识，本目录未归档）。
- 官方示例（279–291 行）在 `/etc/pam.d/passwd` 写 `password optional pam_exec.so seteuid /usr/bin/make -C /var/yp`：说明用 `optional` + 改密阶段触发外部命令是手册认可的正常用法，因此单凭“存在 pam_exec 行”不能定性为恶意，要看命令指向什么程序、落在哪个服务文件与哪个阶段。

## 4. OpenSSH：`AuthorizedKeysCommand` 与 `AuthorizedKeysFile`（sshd_config.5 271–327）

- **271–294 行 `AuthorizedKeysCommand`**：程序须 `root` 所有、组与其他不可写、绝对路径（273–274 行）；参数可用 TOKENS 里的令牌；不带参数时用目标用户名；程序在 stdout 输出 authorized_keys 行；**在 `AuthorizedKeysFile` 之后才尝试，若文件里已找到匹配键就不执行**（287–290 行）；默认不运行（291–293 行）；只对有效用户执行（294 行）。
- **295–307 行 `AuthorizedKeysCommandUser`**：以该用户身份运行命令；建议用专用低权用户；**指定了 `AuthorizedKeysCommand` 却没有 `AuthorizedKeysCommandUser` 时 sshd 拒绝启动**（301–307 行）。
- **308–327 行 `AuthorizedKeysFile`**：可含通配与 TOKENS；展开后是绝对路径或相对家目录路径；可空格分隔多个；可设 `none` 完全跳过文件（322–324 行）；默认 `.ssh/authorized_keys .ssh/authorized_keys2`（325–326 行）；只对有效用户检查。

注释：

- 公钥持久化有两条入口：文件（`AuthorizedKeysFile` 默认两份，含易被忽略的 `authorized_keys2`）与命令（`AuthorizedKeysCommand`）。前者看家目录里的文件是否被改；后者是一段**配置里的可执行挂钩**，每次公钥登录都会以指定用户身份跑，程序只要在 `/etc/ssh/sshd_config` 或某个 `Include`/`Match` 片段里加进来，就不必往家目录写 `authorized_keys`。
- 检测要点：`sshd -T`（规范常识）可打印生效值，但不会展开 `Match` 下所有分支；需直接读 `Include` 展开后的文件（见下节）。`AuthorizedKeysCommand` 指向的脚本即便文件名无害，也要核对其内容与修改时间。

## 5. `Include`、`Match` 与可被局部覆盖的关键字（sshd_config.5 1006–1018、1318–1328、1387–1440）

- **1006–1018 行 `Include`**：可给多个路径、支持 glob 通配；**按字典序展开处理**（1008–1010 行）；非绝对路径视为相对 `/etc/ssh`（1011–1012 行）；**可以出现在 `Match` 块内**做条件包含（1013–1018 行）。
- **1318–1328 行 `Match`**：条件全部满足后，后续文件里的关键字覆盖全局段，直到下一个 `Match` 或文件结束（1318–1325 行）；**关键字出现在多个满足条件的 `Match` 块里时，只有第一个实例生效**（1326–1328 行）。
- **1387–1440 行 Match 可用关键字表**：与持久化/授权直接相关的有 `AuthorizedKeysCommand`（1388）、`AuthorizedKeysCommandUser`（1389）、`AuthorizedKeysFile`（1390）、`ForceCommand`（1404）、`Include`（1411）、`PAMServiceName`（1418）、`PermitRootLogin`（1423）、`PermitUserRC`（1426）、`TrustedUserCAKeys`（1437）等。

注释：

- `Include` + `Match` 让授权面可以分散在很多小文件里且**只在特定条件（用户、来源地址等）下生效**。只读 `/etc/ssh/sshd_config` 主文件会漏；只对照主文件做基线会误报“未变更”。清点应按 `/etc/ssh/sshd_config.d/*.conf` 之类的通配把全部片段找出（`/etc/ssh/sshd_config.d` 是发行版约定，本目录未归档该约定，属规范常识）。
- `Include` 按字典序处理意味着可通过文件名前缀控制先后（例如 `00-` 开头的片段先读）；字典序靠前的同名关键字优先。

## 6. `ForceCommand` 与登录会话钩子（sshd_config.5 738–758、sshd.8 375–408）

- **sshd_config.5 738–758 行 `ForceCommand`**：强制运行指定命令，**忽略客户端提供的命令与 `~/.ssh/rc`**（741–743 行）；用用户的 login shell 加 `-c` 调用（744 行）；适用于 shell、命令与子系统执行；在 `Match` 块里最有用（746–748 行）；客户端原命令放在 `SSH_ORIGINAL_COMMAND`（749–751 行）；写 `internal-sftp` 可强制使用进程内 SFTP 服务（752–756 行）；默认 `none`（757–758 行）。
- **sshd.8 375–408 行登录步骤**：在改家目录等步骤后，若 `~/.ssh/rc` 存在且 `PermitUserRC` 打开则运行它，否则若 `/etc/ssh/sshrc` 存在则运行它，两者都不运行才运行 `xauth`（378–387 行）；rc 文件从标准输入得到 X11 认证协议与 cookie（388–391 行）；**rc 文件不得向 stdout 输出，须改用 stderr**（407–408 行）。

注释：

- 每用户可写的持久化入口是 `~/.ssh/rc`（受 `PermitUserRC` 控制，sshd_config.5 1426 行把它列为 Match 可覆盖项）。系统级对应物是 `/etc/ssh/sshrc`。二者是每次登录执行的 shell 脚本，比改 `authorized_keys` 的 `command=` 更隐蔽的地方在于不留在密钥行里。
- `ForceCommand` 与 `~/.ssh/rc` 互斥（`ForceCommand` 存在时不跑 `~/.ssh/rc`），这一点在研判“登录后总是执行某程序”是要分清的两条路径。

## 7. `authorized_keys` 行内选项（sshd.8 446–460、525–545、556–575、600–604、644–655、693–699）

- **446–460 行文件格式**：每行一把钥匙，空行与 `#` 开头行忽略；字段为 选项、密钥类型、base64 密钥、注释（459–460 行）。
- **525–545 行 `command="command"`**：该密钥认证时执行指定命令，客户端命令被忽略；客户端请求 pty 则命令在 pty 上跑（529–530 行）；客户端原本的命令在 `SSH_ORIGINAL_COMMAND`（544–545 行）；客户端仍可开 TCP/X11 转发，除非用 `restrict` 之类禁止（539–542 行）。
- **556–565 行 `environment="NAME=value"`**：给该密钥登录的环境加变量，覆盖默认环境；**默认关闭，受 `PermitUserEnvironment` 控制**（562–565 行）。
- **566–570 行 `expiry-time="timespec"`**：钥匙过期时间，格式 `YYYYMMDD[Z]` 或 `YYYYMMDDHHMM[SS][Z]`，不带 `Z` 按系统时区。
- **571–575 行 `from="pattern-list"`**：限定来源主机名/IP 列表。
- **600–604 行 `no-pty`、`no-user-rc`**。
- **644–655 行 `permitopen="host:port"`**：限制 `-L` 本地转发目标。
- **693–699 行 `restrict`**：启用全部限制，含禁止端口/代理/X11 转发、禁止 pty 分配、**禁止执行 `~/.ssh/rc`**（693–697 行）。

注释：

- 每把钥匙行都可以带一套独立选项，因此同一份 `authorized_keys` 里不同行的“能力”不同。清点时不能只统计钥匙指纹，要把行内选项一起记下来：`command=` 是命令执行挂钩，`environment=` 在 `PermitUserEnvironment` 打开时可注入环境（影响 `LD_PRELOAD` 一类路径），`from=` 的缺失意味着任意来源可用。
- 官方建议在 `command=` 场景配 `restrict`，因为单独 `command=` 并不禁止转发（539–542 行）。反过来，攻击者留下的钥匙往往不带限制选项——“无任何选项的钥匙”本身不是证据，但配在意外位置时值得关注。

## 8. sshd_config 其余相关关键字（sshd_config.5 1589–1599、1649–1662、2049–2057、2119–2132）

- **1589–1599 行 `PermitRootLogin`**：取值 `yes`、`prohibit-password`、`forced-commands-only`、`no`，默认 `prohibit-password`。
- **1649–1668 行 `PermitUserEnvironment`**：控制是否处理 `~/.ssh/environment` 与 `authorized_keys` 里的 `environment=`；取值 `yes`、`no` 或变量名模式列表；手册提醒：启用后用户可能通过 `LD_PRELOAD` 一类机制绕过访问限制（1666–1668 行）。
- **1669–1674 行 `PermitUserRC`**：是否执行 `~/.ssh/rc`；**默认 `yes`**（1673–1674 行）。即默认配置下任何能登录并写自己家目录的用户都可以放一个登录时执行的 `~/.ssh/rc`。
- **2049–2057 行 `StrictModes`**：登录前检查用户文件与家目录的权限属主，默认 `yes`。若关闭，家目录/密钥文件被其他用户可写也不会被拒。
- **2119–2132 1392–1437 行 `TrustedUserCAKeys`**：指定信任的 CA 公钥文件（或 `none`），文件里的 CA 签发的证书可为证书 principals 列表中的任意用户认证；**没有 principals 列表的证书不允许用这种方式认证**（2130–2132 行）。它处于 `Match` 可覆盖列表（1437 行）。

注释：

- `TrustedUserCAKeys` 是一条“批量授权”路径：一张被信任的 CA 钥匙可以对多个用户生效。检测上，信任 CA 文件本身（通常是 `/etc/ssh/ssh_host_*` 之外的独立文件）内容变化，比单看 `authorized_keys` 更难被发现。
- `PermitUserEnvironment` 为 `yes` 时可注环境变量，属应当单独核对的配置项；`StrictModes no` 会让家目录写权限检查形同虚设。

## 9. 小结（与检测映射的关系）

| 面 | 位置 | 触发 | 默认状态 |
|---|---|---|---|
| PAM 外部命令 | `/etc/pam.d/*` 的 `pam_exec.so` 行 | 对应 PAM 类型事件 | 发行版栈不含自定义 `pam_exec` |
| PAM 覆盖 | `/etc/pam.d` 覆盖 `/usr/lib/pam.d` | 每次 PAM 调用 | 存在同名覆盖即生效 |
| 公钥文件 | `AuthorizedKeysFile` 默认两份 | 公钥登录 | 两份都查 |
| 公钥命令 | `AuthorizedKeysCommand` + `…CommandUser` | 有效用户公钥登录、文件无匹配后 | 默认不运行 |
| CA 信任 | `TrustedUserCAKeys` | 证书登录 | 需显式配置 |
| 会话脚本 | `~/.ssh/rc`、`/etc/ssh/sshrc` | 每次登录、`PermitUserRC` 开、无 `ForceCommand` 时 | `PermitUserRC` 默认 `yes`（1669–1674 行） |
| 强制命令 | `ForceCommand` | 登录/子系统执行 | `none` |

对应观测点与盲区见 [检测映射.md](../检测映射.md)；SSH 配置的逐行判定需在 `sshd -T` 生效值之外再做文件基线比对。
