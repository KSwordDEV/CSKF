# Linux 本地认证与 PAM 检查（R-IDN-23）

- 服务：Linux 本地账号、PAM 与 OpenSSH 认证配置 ｜ 端口：22/tcp（SSH） ｜ 动作：检查口令状态、影子文件权限、PAM 堆栈、失败锁定、SSSD 配置分支、SSH 有效认证参数与配置语法 ｜ 工具：`passwd`、`chage`、`stat`、`grep`、`faillock`、`sshd`、`getent` ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2），OpenSSH 10.x；PAM/SSSD 与 `/etc/login.defs` 按 Linux 发行版实际配置 ｜ 前提：本机或获得书面授权的测试主机；读取 `/etc/shadow`、`sshd -T` 和 `faillock` 可能需要 root 或目标账号权限；不修改认证配置 ｜ 占位符：`<USER>`、`<SSHD_CONFIG>` ｜ 证据状态：靶场实测

## 账号口令状态与影子文件

`passwd -S <USER>`
条件：需要查看指定本地账号的口令状态、最近修改日期与 aging 字段时使用；本地以当前测试账号执行，检查其他账号通常需要 root。
作用：输出 `<USER> <状态> <最近修改> <最小天数> <最大天数> <警告天数> <不活跃天数>`；状态 `P` 表示已设置可登录口令，`L` 为锁定，`NP` 为无口令。字段异常或长期未轮换应结合策略判断。
`chage -l <USER>`
条件：需要查看口令最后修改、过期、不活跃和账号过期时间等详细 aging 信息时使用。
作用：输出 `上次口令更改时间`、`Password expires`、`Password inactive`、`Account expires`、最大天数、警告天数等；`never` 表示未设置对应期限，应结合账号用途核对。
`stat -c '%a %U:%G %n' /etc/shadow /etc/pam.d/sshd`
条件：需要核对影子文件和 PAM 配置文件权限与属主，排查普通用户可读或组权限过宽时使用。
作用：本地 `/etc/shadow` 为 `640 root:shadow`，`/etc/pam.d/sshd` 为 `644 root:root`；若 `/etc/shadow` 对其他用户可读，或 PAM 配置被非 root 可写，应记录为高优先级配置问题。
`grep -E '^(UID_MIN|UID_MAX|ENCRYPT_METHOD|PASS_MAX_DAYS|PASS_MIN_LEN|SHA_CRYPT_MIN_ROUNDS)' /etc/login.defs`
条件：需要核对普通用户 UID 区间、口令哈希算法和默认口令策略时使用。
作用：本地输出 `PASS_MAX_DAYS`、`UID_MIN/UID_MAX`、`ENCRYPT_METHOD` 等字段；缺失的项不会输出，需结合发行版默认值和 PAM 配置解读。

## PAM 与失败锁定

`grep -RInE 'pam_(tally2|faillock|pwquality)|pam_unix' /etc/pam.d`
条件：需要检查认证/账号/口令堆栈中是否使用 pam_unix、口令质量模块或失败锁定模块时使用；结果行较多时可限定到 `sshd`、`login`、`common-auth`。
作用：本地输出 common-auth 的 `pam_unix.so nullok`、口令修改堆栈的 `pam_unix.so obscure yescrypt` 等行；出现 `pam_faillock`/`pam_tally2` 时需进一步核对 `deny`、`unlock_time` 和 `even_deny_root` 参数。
`faillock --user <USER>`
条件：需要查看指定账号的失败登录计数和锁定状态时使用；读取其他账号记录通常需要 root，旧系统若无 `faillock` 则改用 `pam_tally2`（本机未安装旧版工具）。
作用：本地无失败记录时无输出；账号被锁定时输出失败时间、来源和失败次数。若确认存在锁定，应结合 `faillock --reset` 的授权流程处理，不在测试中随意重置。
`test -f /etc/sssd/sssd.conf && grep -E '^(ldap_uri|ldap_search_base|use_fully_qualified_names|access_provider)' /etc/sssd/sssd.conf || echo 'sssd.conf not present'`
条件：需要检查主机是否使用 SSSD 目录认证并核对 LDAP URI、搜索基址和访问提供方时使用；本机未安装 SSSD，文件缺失分支已实测。
作用：文件存在时输出关键 SSSD 配置行，缺失时输出 `sssd.conf not present`；若存在配置，还需检查文件权限和 `sssd` 服务日志，不要把缺失文件直接判断为无目录认证。

## SSH 有效认证参数

`sshd -T -f <SSHD_CONFIG> | grep -iE '^(port|permitrootlogin|passwordauthentication|pubkeyauthentication|kbdinteractiveauthentication|usepam|x11forwarding|maxauthtries|allowtcpforwarding) '`
条件：需要读取指定 sshd 配置的有效参数、确认密码登录、root 登录、PAM、转发和尝试次数时使用；配置文件需包含可读的 HostKey 或使用真实主机配置，读取主机配置通常需要 root。
作用：本地输出 `Port`、`PermitRootLogin no`、`PasswordAuthentication no`、`PubkeyAuthentication yes`、`KbdInteractiveAuthentication no`、`UsePAM yes`、`X11Forwarding no`、`MaxAuthTries 3`、`AllowTcpForwarding remote` 等有效值；缺少 HostKey 时会报 `sshd: no hostkeys available -- exiting`。
`sshd -t -f <SSHD_CONFIG>`
条件：修改或复核 sshd 配置后，需要在重载服务前做语法检查时使用；仅检查配置，不重启服务。
作用：有效配置无输出且退出码为 0；本机用错误选项测试时返回 `unsupported option "maybe"` 并以非零状态退出。存在错误时先修复配置，禁止直接 reload 生产 sshd。
`getent passwd <USER>`
条件：需要核对账号是否存在、UID/GID、家目录和登录 Shell 时使用。
作用：输出 `/etc/passwd` 对应行；无输出表示本地 NSS 未找到该账号，若目标使用 LDAP/SSSD，应同时检查 NSS 与 SSSD 状态后再判断账号不存在。

## 预期输出与失败分支

- 本地口令状态与 aging 字段可读，`/etc/shadow` 为 `640 root:shadow`；`/etc/pam.d` 能检索到 `pam_unix` 行；`faillock --user` 在无失败记录时无输出；SSSD 配置文件缺失分支输出 `sssd.conf not present`；sshd 有效参数和语法检查可返回预期结果。
- 常见失败包括非 root 读取 `/etc/shadow` 或 `faillock` 被拒绝、`sshd -T` 在无主机密钥时退出、配置文件不存在、`sshd -t` 发现不支持的选项，以及 `getent passwd` 因 NSS/SSSD 未运行而无输出；同时核对命令退出码与标准错误。
- 若系统使用 `pam_tally2` 而非 `faillock`，可按 `pam_tally2 -u <USER>` 核对锁定记录；本机未安装该旧版工具，未执行。修改 PAM、SSSD 或 sshd 配置前必须备份并保留回滚路径，禁止为测试而关闭认证或放宽 root 登录。
- 本卡只做读取和语法检查，不模拟口令爆破、不解锁账号、不更改 SSH 配置；认证策略的实际效果需在隔离测试主机上验证。

## 对应检测观测

- 主机审计日志出现对 `/etc/passwd`、`/etc/shadow`、`/etc/pam.d`、`/etc/sssd/sssd.conf` 的读取，或 `passwd`、`chage`、`faillock`、`sshd -T` 等命令执行，可通过进程审计和 shell 历史观察。
- PAM/认证日志中的登录失败、`faillock` 锁定、sshd 认证拒绝、密码登录尝试和 root 登录失败，可用于复核配置是否符合预期；集中日志中关注同一账号多次失败后成功。
- SSH 配置语法错误、sshd 重载失败、PAM 配置被修改或 `/etc/shadow` 权限变化，应纳入配置完整性与文件变更监控。

## 来源与许可

- 项目自行补写，MIT 许可；在 Kali GNU/Linux Rolling（WSL2）本地隔离环境用 passwd、chage、stat、grep、faillock、getent 与 OpenSSH `sshd -T/-t` 实测账号状态、PAM 检索、SSSD 缺失分支和 sshd 配置检查。
- 工具来源与许可：OpenSSH、PAM、shadow-utils 按各自上游许可证；Linux-PAM 的 pam_faillock/pam_tally2 选项与 SSSD 配置字段按官方文档核对。卡片不包含真实用户名、口令哈希或主机配置。
