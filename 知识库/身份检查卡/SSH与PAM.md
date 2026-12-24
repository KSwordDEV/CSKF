# SSH 与 PAM 认证配置检查（B-IDN-13）

检查 Linux 主机 sshd 生效配置、PAM 认证栈、账户锁定与口令老化策略、SSSD/LDAP 集成状态。全部为只读查询，不修改 `/etc/ssh/sshd_config` 或 PAM 文件。

适用系统与版本：OpenSSH 8.x–10.x；RHEL/CentOS 8+（pam_faillock、SSSD）、Debian/Ubuntu 20.04+（pam_tally2/faillock 视版本）｜ 权限与前提：读取 `/etc/ssh/sshd_config` 与 PAM 配置需 root 或 sudo；`sshd -T` 需能执行 sshd 二进制；`sssctl` 需安装 `sssd-tools` ｜ 完整命令：`sshd -T`、`sshd -t`、`grep`、`faillock`、`passwd -S`、`chage -l`、`sssctl domain-list`、`journalctl -u sshd`、`ausearch` ｜ 预期输出或字段样例：`permitrootlogin no`、`passwordauthentication no`、`maxauthtries 3`、`authenticationmethods publickey,keyboard-interactive`、`Denied Users` ｜ 失败或空结果判据：`sshd -T` 报错指向具体配置行；`faillock` 无输出表示无锁定记录，不等于未配置锁定 ｜ 对应事件与日志字段：`/var/log/secure`、`/var/log/auth.log`、`journalctl -u sshd` 的 `Accepted publickey`/`Failed password`/`Invalid user`；audit USER_AUTH、LOGIN；Windows 4624/4625 ｜ 来源与许可：OpenSSH 与 Linux 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- OpenSSH 8.x–10.x：8.7 起 `KbdInteractiveAuthentication` 取代旧名 `ChallengeResponseAuthentication`，检查时需同时覆盖两种写法。
- RHEL 8+/9+ 使用 `pam_faillock` 与 `/etc/security/faillock.conf`；Debian/Ubuntu 不同版本可能使用 `pam_tally2` 或 `pam_faillock`，按实际加载模块判断。
- SSSD 与 LDAP/AD 集成命令需安装 `sssd`、`sssd-tools`；纯本地账户主机忽略 SSSD 部分。

## 权限与前提

- 只读排查：`sshd -T` 输出最终生效配置（合并 `Include` 与 `Match` 块），需 root 或能读取主机密钥；`sshd -t` 仅校验语法，不启动服务。
- 不执行 `systemctl restart sshd`、`pam-auth-update`、`authselect` 或 `passwd -l` 等变更。
- 占位符：`<USER>`、`<HOSTNAME>`、`<TARGET_IP>`、`<DOMAIN>`、`<GROUP>`、`<TIME>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 完整命令

```bash
# 1) sshd 生效配置（合并 Include 与 Match 块）；按具体连接上下文求值。
sudo sshd -T -C user=<USER>,host=<HOSTNAME>,addr=<TARGET_IP> |
    grep -Ei '^(permitrootlogin|passwordauthentication|pubkeyauthentication|kbdinteractiveauthentication|challengeresponseauthentication|authenticationmethods|maxauthtries|allowusers|allowgroups|denyusers|denygroups|clientaliveinterval|clientalivecountmax|loglevel|x11forwarding|authorizedkeysfile|usepam|permittty|permitemptypasswords)'

# 2) 语法校验与运行时版本/服务状态。
sudo sshd -t && echo "sshd config syntax OK"
ssh -V
systemctl status sshd --no-pager

# 3) 原始配置文件中手工核对 Include 文件与注释掉的项。
grep -RniE '^\s*(Include|PermitRootLogin|PasswordAuthentication|PubkeyAuthentication|AuthenticationMethods|AllowUsers|AllowGroups|DenyUsers|UsePAM|LogLevel)' /etc/ssh/sshd_config /etc/ssh/sshd_config.d/

# 4) 常见发行版的 PAM 栈（按实际存在的文件读取）。
for f in /etc/pam.d/sshd /etc/pam.d/system-auth /etc/pam.d/password-auth /etc/pam.d/common-auth /etc/pam.d/common-password /etc/security/faillock.conf; do
    [ -r "$f" ] && { echo "=== $f ==="; grep -vE '^\s*(#|$)' "$f"; }
done

# 5) 账户锁定、口令老化与账户属性。
sudo faillock --user <USER> 2>/dev/null || sudo pam_tally2 --user <USER> 2>/dev/null
passwd -S <USER>
chage -l <USER>
getent passwd <USER>
getent group <GROUP>

# 6) SSSD / LDAP 集成状态与域用户解析。
systemctl status sssd --no-pager
sssctl domain-list
sssctl domain-status <DOMAIN>
getent passwd <USER>@<DOMAIN>
id <USER>
```

日志与审计查询（仅读取）：

```bash
# RHEL 系默认 /var/log/secure，Debian/Ubuntu 默认 /var/log/auth.log。
journalctl -u sshd --since "<TIME>" --no-pager | grep -E 'Accepted|Failed|Invalid user|Too many authentication failures|Disconnected from' > <LOG_PATH>/sshd_events.txt

# 若启用 auditd，查询用户认证与登录相关审计记录。
sudo ausearch -m USER_AUTH,LOGIN -ts <TIME> -i | tee <LOG_PATH>/auth_audit.txt
```

参数就地说明：`sshd -T -C user=...,host=...,addr=...` 按真实连接上下文展开 `Match` 块，避免漏看针对用户或源网段的覆盖配置；`sshd -t` 只做语法检查、不重载服务；`grep -vE '^\s*(#|$)'` 去掉注释与空行以查看实际生效的 PAM 规则；`faillock --user` 显示 `Denied Users` 与失败计数，`pam_tally2` 为旧版替代；`sssctl domain-status <DOMAIN>` 显示域连接在线状态；`ausearch -m USER_AUTH,LOGIN -ts <TIME> -i` 按时间窗筛选并解释审计记录。

## 预期输出或字段样例

```text
permitrootlogin no
passwordauthentication no
pubkeyauthentication yes
kbdinteractiveauthentication yes
authenticationmethods publickey,keyboard-interactive
maxauthtries 3
usepam yes
loglevel verbose
```

```text
<USER>:
Valid:           Y  Locked: 0  Failures: 0
```

```text
Last password change                                    : <DATE>
Password expires                                        : <DATE>
Password inactive                                       : never
Account expires                                         : never
```

```text
<DATE> <HOSTNAME> sshd[1234]: Failed password for invalid user <USER> from <TARGET_IP> port <PORT> ssh2
<DATE> <HOSTNAME> sshd[1235]: Accepted publickey for <USER> from <TARGET_IP> port <PORT> ssh2: ED25519 SHA256:<FINGERPRINT>
```

判读要点：
- `permitrootlogin no`、`passwordauthentication no`、`permitemptypasswords no`、`x11forwarding no` 与 `maxauthtries` 收敛是常见基线；`authenticationmethods publickey,keyboard-interactive` 表示多因素组合认证。
- PAM 栈中 `pam_faillock.so`（或 `pam_tally2.so`）需同时出现在 `auth` 与 `account` 阶段且顺序正确，否则锁定不生效；`pam_unix.so` 与 `pam_sss.so` 的顺序决定本地/域认证优先级。
- `passwd -S` 的 `L` 表示锁定、`NP` 表示无密码；`chage -l` 中 `Password expires: never` 且 `Maximum number of days...: 99999` 表示无口令老化约束。
- `sssctl domain-status` 显示 `Online status: Offline` 时域认证可能依赖缓存凭据，需结合缓存与日志核对。

## 失败或空结果判据

- `sshd -T` 报 `Bad configuration option` 或 `Missing privilege separation directory` → 配置语法或目录问题，按报错行定位；先 `sshd -t` 复核，不贸然重启服务。
- `sshd -T` 报 `Unable to load host key` → 当前用户无权读取主机私钥，用 root 或 sudo 执行；不是配置错误。
- `sudo faillock --user <USER>` 无输出 → 该用户无锁定记录或模块未启用；检查 `authselect`/PAM 栈与 `/etc/security/faillock.conf`，不能据此判定「无锁定策略」。
- `passwd -S <USER>` 报 `user does not exist` → 本地账户不存在；用 `getent passwd <USER>@<DOMAIN>` 核对是否为域账户。
- `sssctl` 命令不存在 → 未安装 `sssd-tools` 或主机未加入域；用 `realm list`、`getent passwd <USER>` 与 `/etc/sssd/sssd.conf` 核对。
- `/var/log/secure` 与 `/var/log/auth.log` 均不存在 → 发行版日志位置不同或日志由 systemd-journald 单独管理，改用 `journalctl -u sshd`。
- auditd 未运行 → `ausearch` 返回 `No matches`，改用 sshd 日志，不据此判定「无认证事件」。

## 对应事件与日志字段

- sshd 日志：`/var/log/secure`（RHEL 系）、`/var/log/auth.log`（Debian/Ubuntu 系）及 `journalctl -u sshd`，统一归档 `<LOG_PATH>`；关键文本为 `Accepted publickey`、`Accepted password`、`Failed password`、`Failed publickey`、`Invalid user`、`Too many authentication failures`、`Disconnected from`，含 `ruser`/`user`、`src IP`、`port`、`ssh2` 与密钥指纹。无固定事件号，按消息模式与 `<EVENT_ID>` 占位符在 SIEM 中归类。
- Linux audit：`USER_AUTH`、`LOGIN`、`CRED_ACQ`、`USER_MGMT` 类记录，字段 `auid`、`uid`、`msg='op=PAM:authentication acct="<USER>" exe="/usr/sbin/sshd" ...'`、`addr`、`res=success|failed`，归档 `<LOG_PATH>`。
- Windows OpenSSH/AD 对照：安全日志 `<EVENT_ID>` 4624（登录类型 3/10）、4625（失败）、4768/4769（Kerberos）；字段 `TargetUserName`、`IpAddress`、`LogonType`、`Status`、`SubStatus`。

## 来源与许可

- 来源：OpenSSH `sshd(8)` 与 `sshd_config(5)` <https://man.openbsd.org/sshd_config>、Red Hat 文档 `sssd.conf(5)` 与 pam_faillock 配置 <https://access.redhat.com/documentation/>、Linux man-pages `faillock(8)`、`chage(1)`、`passwd(1)` <https://www.kernel.org/pub/linux/docs/man-pages/>。版本：OpenSSH 8.x–10.x、RHEL 8+/9+；取得时间：2026-12-24；许可：OpenSSH 与 Linux man-pages 按各自开源许可提供、Red Hat 文档按其站点条款提供，仅作事实核对；适用条件：已授权 Linux 主机只读检查。
- 项目补写部分：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关：[目录审计日志](目录审计日志.md)、[MFA与条件访问](MFA与条件访问.md)。

## 证据状态

证据状态：文档核对。配置关键字、PAM 模块与日志格式按 OpenSSH 及 Linux 官方文档核对，未在本机执行 sshd 配置变更或采集真实登录日志。
