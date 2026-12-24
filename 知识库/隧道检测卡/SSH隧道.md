# SSH 隧道与 sshd 转发配置核查

核对 SSH 端口转发限制、当前转发会话与连接、`authorized_keys` 选项及指纹，给出 Linux 与 Windows OpenSSH 的只读命令和判据。仅检查已授权主机的配置、套接字与日志，不主动登录或建立隧道。

适用系统与版本：Linux（OpenSSH 8.9–9.x、iproute2 `ss`、PAM/auditd 视发行版）；Windows 10/11、Windows Server 2019+（Win32-OpenSSH 8.x–9.x、PowerShell 5.1+）｜ 权限与前提：Linux `sshd -T`/`ss -p` 读取其他用户进程与 `authorized_keys` 需 root；Windows 查询 `sshd` 服务与配置需管理员，读取其它用户配置/密钥目录按 ACL ｜ 完整命令：`sshd -T`、`sshd -T -C`、`ss -ltnp`/`ss -tnp`、`ps`、`journalctl -u ssh`、`ssh-keygen -lf`、`stat`、`awk`；Windows `sshd.exe -T`、`Get-Content`、`icacls`、`Get-WinEvent` ｜ 预期输出或字段样例：`allowtcpforwarding no`、`gatewayports no`、`permittunnel no`、`permitopen` 白名单；`sshd` 监听额外回环端口或向内部主机建连；`authorized_keys` 行含 `restrict,from=...` 或空白选项 ｜ 失败或空结果判据：`sshd -T` 失败多因配置语法/权限或缺少 privilege separation 目录；默认 INFO 级 sshd 日志不记录每条转发通道，无日志不等于无转发；`authorized_keys` 空或路径不在默认位置 ｜ 对应事件与日志字段：Linux `auth.log`/`secure`/`journalctl -u ssh`（`Accepted publickey`、`session opened`）、auditd `USER_AUTH`/`USER_LOGIN`、Zeek `ssh.log`；Windows `OpenSSH/Operational`（事件号按版本核对）、Security 4624/4625 ｜ 来源与许可：OpenSSH `sshd_config(5)`/`sshd(8)`、Microsoft Learn（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- Linux：OpenSSH `sshd -T` 输出合并主配置、`Include` 文件与默认值后的生效配置，8.x/9.x 支持 `-T -C user=...,host=...,addr=...` 按 `Match` 上下文求值；`sshd_config.d/` 的阅读顺序按发行版打包规则（常见 `Include` 先匹配优先，具体以主配置的 `Include` 位置为准）。`sshd -T` 需要读取 host key 与配置权限，通常需 root。
- Windows：Win32-OpenSSH 的配置文件常见于 `<SSHD_CONFIG_PATH>`（安装路径常见 `C:\ProgramData\ssh\sshd_config`），管理员密钥文件 `<AUTHORIZED_KEYS_PATH>`（常见 `C:\ProgramData\ssh\administrators_authorized_keys`），普通用户密钥在其 `.ssh\authorized_keys`。`sshd.exe -T` 的参数支持随 OpenSSH for Windows 版本变化，若报错则改为只读检查 `sshd_config` 与 `Match` 块。
- 只做配置与日志核对，不修改 `sshd_config`、不重启服务、不添加/删除密钥、不执行 `ssh`/`socat` 转发命令。

## 权限与前提

- Linux root 读取全部 `sshd` 进程、其它用户 `authorized_keys` 与 `sshd -T`；非 root 仅能查看自身进程与文件。Windows 管理员可查看服务、配置、`Administrators` 密钥文件 ACL 和 `OpenSSH/Operational` 日志；普通用户仅能读自己的 `.ssh`。
- 占位符：`<LOG_PATH>`（auth.log/secure 或导出的日志）、`<USER>`、`<HOSTNAME>`、`<TARGET_IP>`、`<PID>`、`<PORT>`、`<SSHD_CONFIG_PATH>`、`<AUTHORIZED_KEYS_PATH>`、`<OUT>`、`<EVENT_ID>`、`<RULE_PATH>`。
- 审计日志可能含密钥指纹与登录用户名，采集与转存时按组织数据分级脱敏；本卡示例只用合成指纹与文档网段。

## 完整命令

Linux：生效配置、活跃转发连接、日志与 `authorized_keys` 核对：

```bash
# 1) 生效 sshd 配置（合并 Include 与默认值；按关键安全项过滤）
sudo sshd -T | grep -iE '^(allowtcpforwarding|gatewayports|permittunnel|allowagentforwarding|allowstreamlocalforwarding|x11forwarding|permitopen|permitlisten|maxsessions|maxstartups|logingracetime|clientaliveinterval|clientalivecountmax|strictmodes|passwordauthentication|pubkeyauthentication|permitrootlogin|authorizedkeysfile) '
# 按指定连接上下文求值 Match 块（占位符按实际用户/主机/来源地址替换）
sudo sshd -T -C 'user=<USER>,host=<HOSTNAME>,addr=<TARGET_IP>' | \
  grep -iE '^(allowtcpforwarding|gatewayports|permittunnel|permitopen|permitlisten|allowagentforwarding|forcecommand|authorizedkeysfile) '

# 2) 活跃 SSH 会话、sshd 监听与端口转发连接
sudo ss -ltnp | grep -E 'sshd|:22\b'            # sshd 额外监听（如 127.0.0.1:<PORT>）常来自 -R 远程转发（GatewayPorts=no 时只绑回环）
sudo ss -tnp | grep -E 'sshd|ssh '              # 服务器侧 sshd 向内部目标的连接（-L 转发）与客户端到 22 的连接
sudo ps -eo pid,ppid,user,lstart,etime,args --sort=start_time | grep -E '[s]shd|[s]sh ' | tail -n 30
sudo who -a 2>/dev/null | head -n 20            # 已登录会话概览（与 ss/日志交叉核对）

# 3) 登录、断开与会话日志（按发行版路径：Debian/Ubuntu auth.log，RHEL/SUSE secure）
sudo journalctl -u ssh --since '24 hours ago' --no-pager | \
  grep -E 'Accepted |Authenticated|session (opened|closed)|Disconnected|Connection closed|Invalid user|maximum authentication attempts' | tail -n 80
sudo grep -E 'Accepted |session (opened|closed)|Disconnected|Connection closed|Invalid user' '<LOG_PATH>' 2>/dev/null | tail -n 80

# 4) authorized_keys 文件位置、权限与安全选项核对（只读）
sudo sshd -T | grep -i '^authorizedkeysfile '
while IFS= read -r f; do
  [ -f "$f" ] || continue
  sudo stat -c '%a %U:%G %n' "$f"
  echo "== $f =="
  sudo ssh-keygen -lf "$f" 2>&1 | head -n 20
  # 行号、选项（空选项显示 (none)）与密钥前 12 字符；不输出完整公钥
  sudo awk 'NF>=2 && $1 !~ /^#/ {
      if ($1 ~ /^(ssh-|ecdsa-|sk-)/) { opt="(none)"; k=$2 } else { opt=$1; k=$3 }
      print FILENAME ":" FNR, opt, substr(k,1,12) "..."
    }' "$f"
done < <(sudo find /root /home -maxdepth 3 \( -name 'authorized_keys' -o -name 'authorized_keys2' \) -type f 2>/dev/null)
# 查看最近修改的授权文件（按时间排序定位新增/改动）
sudo find /root /home -maxdepth 4 \( -name 'authorized_keys' -o -name 'authorized_keys2' \) -type f -printf '%TY-%Tm-%Td %TH:%TM %m %u:%g %p\n' 2>/dev/null | sort -r | head -n 20
```

Windows OpenSSH（授权主机管理员只读检查）：

```powershell
# 1) sshd 服务状态与生效配置（若 sshd.exe -T 不可用则直接只读读取配置）
Get-Service sshd | Select-Object Name, Status, StartType
Get-Content -LiteralPath '<SSHD_CONFIG_PATH>' |
  Select-String -Pattern '^\s*(AllowTcpForwarding|GatewayPorts|PermitTunnel|AllowAgentForwarding|AllowStreamLocalForwarding|PermitOpen|PermitListen|X11Forwarding|PasswordAuthentication|PubkeyAuthentication|PermitRootLogin|AuthorizedKeysFile|Match)\b'
& "$env:ProgramFiles\OpenSSH\sshd.exe" -T 2>$null | Select-String -Pattern '^(allowtcpforwarding|gatewayports|permittunnel|permitopen|permitlisten|passwordauthentication|pubkeyauthentication) '

# 2) 授权密钥文件 ACL 与公钥指纹（只读）
icacls '<AUTHORIZED_KEYS_PATH>'
ssh-keygen.exe -lf '<AUTHORIZED_KEYS_PATH>'
Get-Content -LiteralPath '<AUTHORIZED_KEYS_PATH>' | ForEach-Object {
  if ($_ -notmatch '^\s*#|^\s*$') { ($_ -split '\s+')[0..2] -join ' ' }
}

# 3) OpenSSH 运行日志（日志名与事件 ID 随 Win32-OpenSSH 版本核对）
Get-WinEvent -LogName 'OpenSSH/Operational' -MaxEvents 100 -ErrorAction SilentlyContinue |
  Select-Object TimeCreated, Id, LevelDisplayName, Message | Format-Table -Wrap
```

参数就地说明：

- `sshd -T` 只输出生效值不启动服务；若某项非法配置，先改在测试环境验证，不在生产直接编辑。`-C` 的 `user/host/addr` 用于命中 `Match User`/`Match Address` 规则，不存在的用户也可能被接受为字符串上下文；若报参数错误，核对 OpenSSH 版本是否支持 `-C`。
- `ss -ltnp | grep sshd` 发现额外监听端口时，需注意 `-R` 远程转发（服务器端监听）与 `-L`（客户端本地监听）；`GatewayPorts no` 时远程转发仅绑定 `127.0.0.1`/`::1`，仍可被同主机或通过其它跳板访问。
- `ss -tnp | grep sshd` 看到 sshd 连向内部主机时，可能是 `-L` 本地转发或 `-D` 动态转发的服务器侧出口；结合 sshd 子进程 PID 与登录会话日志核对，`ss -tnp` 不含每条连接对应的 SSH 用户。
- `journalctl -u ssh` 的 unit 名按发行版可能是 `ssh` 或 `sshd`；旧系统日志路径为 `/var/log/auth.log` 或 `/var/log/secure`，用 `<LOG_PATH>` 占位。
- `ssh-keygen -lf` 输出密钥位宽、指纹（如 `SHA256:...`）、注释与类型；`authorized_keys` 选项在密钥类型字段之前，常见 `from=`、`command=`、`restrict`、`no-port-forwarding`、`no-agent-forwarding`、`no-X11-forwarding`、`permitopen=`/`permitlisten=`；`restrict` 禁用多数转发与 PTY，允许显式 `permitopen`/`permitlisten` 覆盖。`awk` 输出只截取密钥前 12 字符，避免把完整公钥写入日志。
- Windows 的 `icacls '<AUTHORIZED_KEYS_PATH>'` 应只允许 `SYSTEM`、`Administrators`（管理员密钥文件）或对应用户及必要系统账户；若出现 `Everyone`、`Users` 写权限，需按安全基线整改并在报告注明。Win32-OpenSSH 通常在 `OpenSSH/Operational` 记录连接/认证事件，但事件 ID 与字段随版本不同（写卡时核对）。

## 预期输出或字段样例

合成样例（路径、用户、指纹均为占位）：

```text
# sshd -T 生效配置（合成）
allowtcpforwarding no
gatewayports no
permittunnel no
allowagentforwarding no
allowstreamlocalforwarding no
x11forwarding no
permitopen 10.0.0.0/8
maxsessions 10
maxstartups 10:30:100
logingracetime 120
strictmodes yes
passwordauthentication no
pubkeyauthentication yes
permitrootlogin no
```

```text
# ss 监听与连接片段（合成）
tcp LISTEN 0 128 127.0.0.1:<PORT> 0.0.0.0:* users:(("sshd",pid=<PID>,fd=9))
tcp ESTAB  0 0 192.0.2.10:22 198.51.100.7:54321 users:(("sshd",pid=<PID>,fd=3))
tcp ESTAB  0 0 192.0.2.10:51234 10.0.0.25:3389 users:(("sshd",pid=<PID>,fd=11))
```

```text
# authorized_keys 核对（合成）
600 <USER>:<USER> /home/<USER>/.ssh/authorized_keys
2048 SHA256:<SYNTH_FINGERPRINT> <KEY_COMMENT> (ED25519)
/home/<USER>/.ssh/authorized_keys:1 restrict,from="192.0.2.0/24",command="/usr/local/bin/<CMD>" ssh-ed25519 AAAAC3Nza...
/home/<USER>/.ssh/authorized_keys:2 (none) ssh-ed25519 AAAAC3Nza...
```

```text
# auth.log 片段（合成）
Accepted publickey for <USER> from 192.0.2.10 port 54321 ssh2: ED25519 SHA256:<SYNTH_FINGERPRINT>
session opened for user <USER> by (uid=0)
Disconnected from user <USER> 192.0.2.10 port 54321
```

判读要点：

- 配置层优先看：`AllowTcpForwarding`（`yes`/`all` 允许全部；`local`/`remote` 单向；`no` 禁用）、`GatewayPorts`（应为 `no` 或限定地址）、`PermitTunnel`（应为 `no`）、`AllowAgentForwarding`、`AllowStreamLocalForwarding`、`X11Forwarding`、`PermitOpen` 是否仅白名单目的地；`Match` 块可对特定用户/组放宽或收紧，务必用 `sshd -T -C` 针对实际登录上下文核对，不能只看主配置文件前几行。
- 活跃连接层：sshd 额外监听在非 22 端口/回环端口，或 sshd 子进程连向业务内网非管理端口，结合 `-L`/`-R`/`-D` 客户端参数、登录日志与来源 IP 判断是否未经批准的转发；合法运维跳板机/Jump Host 也会有此形态，按资产角色设基线。
- `authorized_keys`：检查文件权限（应为 `600`/`644` 且属主正确，目录 `700`，不可被组/其他用户写；`StrictModes yes` 时 sshd 会拒绝不安全权限）、选项是否缺失（无 `restrict`/`no-port-forwarding`/`from=`/`command=` 的高权限密钥风险更高）、未知指纹/近期新增/注释异常的密钥。
- 日志层限制：OpenSSH 默认 `LogLevel INFO` 通常记录认证与 `session opened/closed`，但不记录每一条 `direct-tcpip`/转发通道的源与目的（更高 `LogLevel DEBUG1` 才有更多线索且日志量大）；无转发日志不代表无转发，需依赖 `ss`、网络流量日志（Zeek `ssh.log` 仅元数据，不含转发目标）、防火墙与端点进程。
- 误报与例外：系统管理员合法维护隧道、自动化部署使用 SSH、CI Runner、备份/监控走 SSH 均可能命中；以批准工具/源 IP/密钥指纹/变更窗口做白名单，不能仅凭“存在 127.0.0.1 监听”定性。

## 失败或空结果判据

- `sshd -T` 报 `Missing privilege separation directory: /run/sshd` 或读取权限错误：旧版 OpenSSH/服务未启动/容器缺少运行目录，或非 root 无法读取 host key；优先以 root 在维护窗口只读执行，或在授权测试环境核对；不要为了查询在生产创建目录或改权限，记录错误并回退到读取 `<SSHD_CONFIG_PATH>`、`sshd_config.d/` 与 `sshd -t` 语法检查（若可用）。
- `sshd -T -C` 报参数错误或结果不含 `Match` 预期项：版本不支持 `-C`、`Match` 语法/顺序导致未命中，或 `user/host/addr` 占位未替换；核对 `sshd -V` 版本与主配置中的 `Match` 块，逐项用实际值重试，不能忽略 `Match` 后的放宽配置。
- `sshd`/`ss` 无额外监听或无向内部连接：可能当前确无活跃转发，也可能转发只在客户端本机（`-L` 的本地监听在客户端而非服务器）、或连接位于其它网络命名空间/容器；在客户端与服务器两侧分别核对，并结合 Zeek/防火墙日志判断历史行为。
- 默认 `LogLevel INFO` 下 `journalctl`/`auth.log` 只有认证与 session 行，无 `direct-tcpip` 等转发记录：这是 OpenSSH 日志设计限制，不代表未发生转发；可核对 `sshd -T | grep -i loglevel`，需要时在授权变更窗口临时提高日志级别并配套采集，本卡不修改配置。
- `authorized_keys` 找不到或为空：可能依赖 `AuthorizedKeysFile` 自定义路径（如 `%h/.ssh/authorized_keys`、`/etc/ssh/authorized_keys/%u`）、`AuthorizedKeysCommand`、证书认证（`TrustedUserCAKeys`）或用户不存在；先看 `sshd -T` 的 `authorizedkeysfile`/`authorizedkeyscommand`/`trusteduserca`（字段名按版本核对），再按实际路径检查，空结果不能证明无密钥登录。
- `find /home` 返回 `Permission denied` 或漏掉 NFS/LDAP 家目录：非 root、挂载点未包含、用户家目录不在 `/home`（如 `/var/lib/...`、`/srv`）或目录 ACL 限制；使用 root 只读执行并补充 `getent passwd` 枚举家目录，记录未覆盖范围。
- `sshd -T` 显示 `allowtcpforwarding yes` 但业务确需转发：这是配置基线偏离而非命令失败；按变更记录/资产角色确认是否经批准，或通过 `PermitOpen`/`PermitListen`/`Match` 收紧后验证（整改另行授权），不要把“未报错”当作合规。
- `authorized_keys` 指纹读取失败：文件为空、格式非法（损坏行/缺少密钥类型）、权限阻止或 `ssh-keygen` 版本差异；记录文件名与行号，看 `sshd -T` 的 `StrictModes` 与日志中的 `Authentication refused: bad ownership or modes`，不篡改样本文件。
- Windows `sshd.exe -T` 不可用/路径不存在：OpenSSH 安装位置或版本不同；先定位 `Get-Command sshd.exe`/`Get-Service sshd` 的 `Path`（服务 BinaryPathName），按只读配置检查，不把不同版本的默认值当成配置生效值。`Get-WinEvent` 无 `OpenSSH/Operational` 日志：服务未运行、版本未注册该日志名、日志被清理或权限不足；核对 `Get-WinEvent -ListLog *OpenSSH*`，空结果仅表示无日志，不代表无登录。
- 时间与来源：`journalctl --since` 与日志文件轮转、时区（本地/UTC）可能偏差；跨主机关联前统一时间基准；NAT/跳板会使 `Accepted ... from <TARGET_IP>` 显示为上一跳地址而非真实客户端。
- 误判风险：多个 `sshd` 子进程共享连接/端口、`ss` 快照时连接已关闭、`sshd` 进程由 systemd socket activation/容器托管、非 OpenSSH 实现的 SSH/SFTP 服务不适用本卡配置路径；用多时刻快照与网络日志交叉验证。

## 对应事件与日志字段

- Linux 认证日志（路径占位 `<LOG_PATH>`，常见 `/var/log/auth.log`、`/var/log/secure` 或 `journalctl -u ssh`/`sshd`）：
  - `Accepted publickey for <USER> from <TARGET_IP> port <PORT> ssh2: <KEY_TYPE> <FINGERPRINT>`（部分版本带 `SHA256:...` 与注释）；`Accepted password`；`Failed password`/`Invalid user`/`maximum authentication attempts exceeded`。
  - `session opened for user <USER> by (uid=0)`、`session closed for user <USER>`、`Disconnected from user <USER> <TARGET_IP> port <PORT>`、`Connection closed by authenticating user`；`received request to connect to ...` 等调试级转发日志需非 INFO 级别。
  - journald 字段：`_SYSTEMD_UNIT=ssh.service` 或 `sshd.service`、`SYSLOG_IDENTIFIER=sshd`、`_PID`、`_HOSTNAME`、`MESSAGE`。
- auditd（`<LOG_PATH>`，若启用 PAM/SSH 审计规则）：`USER_AUTH`（`acct`、`addr`、`terminal`、`res`、`op`）、`USER_LOGIN`（`acct`、`addr`、`res`）、`USER_START`、`CRED_ACQ`、`EXECVE`（`a0`/`a1`/`cmd`）；字段名与是否存在取决于发行版 audit 规则。
- Zeek `ssh.log`（网络元数据，不记录隧道内目标）：`ts`、`uid`、`id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`version`、`client`、`server`、`cipher_alg`、`mac_alg`、`kex_alg`、`host_key_alg`、`auth_attempts`、`auth_success`、`direction`、`client_banner`、`server_banner`；字段随 Zeek 版本略有差异，`direction` 从连接发起方向判断。
- Linux 套接字/进程：`ss -ltnp`/`ss -tnp` 的 `Local Address:Port`、`Peer Address:Port`、`State`、`users:(("<PROC>",pid=<PID>,fd=<N>))`；`/proc/<PID>/cmdline` 中 `-L`/`-R`/`-D`/`-o` 等参数用于区分转发类型。
- Windows：`OpenSSH/Operational` 日志（事件号 `<EVENT_ID>`，写卡时按具体 Win32-OpenSSH 版本核对）的 `Message` 中连接、认证、session 字段；`Security` `4624`（`LogonType` 如 3/10、`IpAddress`、`TargetUserName`）与 `4625`（失败登录）在 Windows 本地账户/域账户 SSH 登录时的落点随认证方式与配置不同，按实际采集核对；`Get-NetTCPConnection` 可补充 Current 连接（`CreationTime` 仅部分版本有值）。
- 规则路径占位 `<RULE_PATH>`；日志路径占位 `<LOG_PATH>`；事件号占位 `<EVENT_ID>`。

## 来源与许可

- OpenSSH 官方文档 `sshd_config(5)`、`sshd(8)`、`ssh-keygen(1)`、`ssh(1)`：<https://www.openssh.com/manual.html>（具体行为随 OpenSSH 版本，目标主机可用 `sshd -V`/`man` 核对）。版本：现行手册与 OpenSSH 8.9–9.x 系列；取得时间：2026-12-24；许可：OpenSSH 为 BSD 风格许可；仅引用配置项、命令与字段事实。
- iproute2 `ss(8)` 手册：<https://man7.org/linux/man-pages/man8/ss.8.html>；Linux audit 用户空间工具手册（`ausearch(8)`、`auditctl(8)`）见发行版 man-pages；Zeek `ssh.log` 文档：<https://docs.zeek.org/en/master/logs/ssh.html>。版本：现行文档；取得时间：2026-12-24；许可：iproute2 GPL-2.0、audit GPL-2.0、Zeek BSD；仅引用字段与命令事实。
- Microsoft Learn：Win32-OpenSSH 文档与配置说明（<https://learn.microsoft.com/windows-server/administration/openssh/openssh-overview>）、`Get-WinEvent`（<https://learn.microsoft.com/powershell/module/microsoft.powershell.diagnostics/get-winevent>）、`icacls`（<https://learn.microsoft.com/windows-server/administration/windows-commands/icacls>）。版本：现行在线文档；取得时间：2026-12-24；许可：Microsoft 文档按站点条款；适用条件：Windows OpenSSH 版本与目标系统配置。
- 项目补写命令、`authorized_keys` 解析与判据为 MIT 许可，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)；相关卡：[监听端口与外联异常](监听与外联.md)、[代理与隧道流量特征](流量特征.md)、[进程与网络连接核查](../Windows检查卡/进程网络核查.md)。

## 证据状态

证据状态：文档核对。`sshd -T`/`sshd -T -C` 配置项、`ss` 参数、`authorized_keys` 选项、OpenSSH/auditd/Zeek 日志字段与 Windows OpenSSH 命令对照官方文档核对；未在授权主机执行 `sshd -T`、未采集真实登录或转发日志、未验证目标发行版/Windows 版本的事件号与字段。上线前需在隔离测试主机复跑并保存原始输出。
