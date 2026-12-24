# Linux 主机快速排查（B-DFIR-06）

按易失性顺序采集 Linux 主机进程、服务、账户、SSH 配置、网络、挂载、日志与持久化线索的只读快照，输出到 `<OUT>`；不安装工具、不修改配置、不结束进程。

适用系统与版本：Linux（systemd 245+、util-linux 2.3x、iproute2 5.x、OpenSSH 8.x+；传统 SysVinit 与 Alpine 需按备注替换） ｜ 权限与前提：root 可读取全部进程、账户与认证日志；普通用户只能看到自身进程且 `ss -p` 隐藏其他用户 PID ｜ 完整命令：`ps`、`systemctl`、`getent`/`last`、`ss`/`ip`、`findmnt`、`journalctl`、`find` 检查 cron 与 `ld.so.preload` ｜ 预期输出或字段样例：`ps` 含 `PID/PPID/USER/LSTART/ARGS`，`ss -tunap` 含 `State/Local/Remote/Process`，`findmnt` 含 `TARGET/SOURCE/OPTIONS` ｜ 失败或空结果判据：`lastb` 无输出需核对 `/var/log/btmp`；认证日志路径随发行版不同（`auth.log` 或 `secure`）；`journalctl --since` 受时钟与保留期影响 ｜ 对应事件与日志字段：sshd `Accepted password`/`Failed password`、auditd `EXECVE`/`USER_LOGIN`、`_BOOT_ID`、`<EVENT_ID>`、`<LOG_PATH>` ｜ 来源与许可：Linux man-pages、systemd 与 OpenSSH 官方文档（2026-12-24 核对）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- 适用于 systemd 为主的 Linux 发行版（Ubuntu/Debian/RHEL 系列）；无 systemd 的环境用 `service --status-all`、`chkconfig --list` 或 `/etc/init.d/` 清单替代。
- 本卡按 man 手册与项目文档核对命令形态与字段，未在本机靶场执行。

## 权限与前提

- 建议 root 或具备 `CAP_SYS_ADMIN`/`CAP_DAC_READ_SEARCH` 的只读排查会话；采集前记录 UTC 时间与内核版本。
- 输出目录 `<OUT>` 放在独立证据盘或受控路径；不要写到被排查主机的 `/tmp` 后长期留存。
- 占位符：`<OUT>`（输出目录）、`<START_TIME>`（ISO 时间，如 `2026-12-24T00:00:00`）、`<TARGET_PID>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 完整命令

```bash
# 0) 固定时间、内核与身份；所有重定向写入 <OUT>。
mkdir -p <OUT>
date -u +%FT%TZ | tee <OUT>/utc_time.txt
{ hostname; uname -a; id; } | tee <OUT>/host.txt

# 1) 进程：完整命令行、父进程与启动时间，按启动时间排序。
ps -eo pid,ppid,user,lstart,etime,stat,args --sort=start_time | tee <OUT>/processes.txt

# 2) 服务与定时任务：运行中的单元、systemd timer、cron 与 rc.local。
systemctl list-units --type=service --state=running --no-pager | tee <OUT>/services.txt
systemctl list-timers --all --no-pager | tee <OUT>/timers.txt
for f in /etc/crontab /etc/cron.*/* /var/spool/cron/crontabs/* /etc/rc.local; do
  [ -e "$f" ] && { echo "=== $f ==="; cat "$f"; }
done | tee <OUT>/cron.txt
{ echo '=== /etc/ld.so.preload ==='; cat /etc/ld.so.preload 2>/dev/null;
  echo '=== /etc/profile.d ==='; ls -la /etc/profile.d; } | tee <OUT>/preload_profile.txt

# 3) 账户与 SSH：UID 0 账户、最近登录、失败登录、sshd 关键配置与授权公钥。
{ getent passwd; echo '=== UID 0 ==='; awk -F: '$3==0 {print}' /etc/passwd;
  echo '=== last ==='; last -a -n 50; echo '=== lastb ==='; lastb -a -n 50; } | tee <OUT>/accounts.txt
grep -nE '^\s*(Port|PermitRootLogin|PasswordAuthentication|PubkeyAuthentication|AuthorizedKeysFile|AllowUsers|DenyUsers)' \
  /etc/ssh/sshd_config | tee <OUT>/sshd_config.txt
find /root/.ssh /home/*/.ssh -maxdepth 1 -type f -printf '%p %u:%g %m\n' 2>/dev/null | tee <OUT>/ssh_keys.txt

# 4) 网络与挂载：连接、监听、路由、邻居与文件系统挂载选项。
{ ss -tunap; echo '=== ip addr ==='; ip -br addr; echo '=== ip route ==='; ip route;
  echo '=== ip neigh ==='; ip neigh show; } | tee <OUT>/network.txt
findmnt -o TARGET,SOURCE,FSTYPE,OPTIONS | tee <OUT>/mounts.txt

# 5) 日志：systemd journal 与发行版认证日志；按时间窗截取。
journalctl --since '<START_TIME>' --no-pager -o short-iso-precise -n 200 | tee <OUT>/journal.txt
for f in /var/log/auth.log /var/log/secure /var/log/syslog /var/log/messages; do
  [ -f "$f" ] && { echo "=== $f ==="; grep -E 'sshd|sudo|su:|login|session' "$f" | tail -n 100; }
done | tee <OUT>/auth_summary.txt
```

参数就地说明：`ps -eo` 选择完整字段、`--sort=start_time` 把新进程排在后面便于查看；`systemctl list-units --type=service --state=running` 只列运行中服务；`ss -tunap` 依次为 TCP/UDP、数字端口、显示进程；`findmnt -o` 输出挂载选项（核对 `noexec`/`nosuid`/`rw`）；`journalctl -o short-iso-precise` 输出带时区与精度的 ISO 时间；`last -a`/`lastb -a` 读取 `wtmp`/`btmp` 并显示来源主机。

## 预期输出或字段样例

合成样例（不含真实主机、用户或地址）：

```text
  PID  PPID  USER      START                          STAT  COMMAND
<PID> <PPID> <USER>    2026-12-24 <HH>:<MM>:<SS>      Ss    /usr/sbin/<DAEMON> -c <CONF>
```

```text
State   Local Address:Port      Peer Address:Port      Process
LISTEN  0.0.0.0:<PORT>          0.0.0.0:*              users:(("<BIN>",pid=<PID>,fd=<FD>))
ESTAB   <HOST_IP>:<PORT>        <TARGET_IP>:<PORT>     users:(("<BIN>",pid=<PID>,fd=<FD>))
```

```text
Dec 24 <HH>:<MM>:<SS> <HOSTNAME> sshd[PID]: Failed password for <USER> from <TARGET_IP> port <PORT> ssh2
```

判读要点：核对 UID 0 账户清单、异常时间的新服务/定时任务、非预期监听端口与外联、SSH 允许 root 口令登录及新增 `.ssh/authorized_keys`、`ld.so.preload` 内容、挂载选项被放宽与认证日志中的失败登录激增。

## 失败或空结果判据

- `ss -tunap` 的 `Process` 列为空 → 非 root 权限或连接属于其他用户，改用 root；短连接已关闭时只能从流量/防火墙日志回溯。
- `lastb` 空输出 → `/var/log/btmp` 不存在、轮转或被清理，记录为日志缺口，不判定为「无失败登录」。
- `/var/log/auth.log` 与 `/var/log/secure` 均无内容 → 发行版日志路径不同或 rsyslog/journald 未落盘，以 `journalctl` 与 `ls /var/log` 为准。
- `journalctl` 返回空或报 `--since` 无效 → 核对时间格式、系统时钟与 `journalctl --list-boots` 覆盖区间；容器常无持久化 journal。
- `systemctl: command not found` → 非 systemd 系统，改用 SysVinit/`service`/`chkconfig` 清单；`/etc/ld.so.preload` 为空属正常，文件存在且含未知 `.so` 才需核查。
- `awk`/`find` 权限拒绝 → root 复核；仍被拒绝说明受 SELinux/AppArmor 或文件系统保护限制，按「权限受限」记录。

## 对应事件与日志字段

- 认证：sshd 写入 `/var/log/auth.log`（Debian/Ubuntu）或 `/var/log/secure`（RHEL 系），关键文本为 `Accepted password`/`Accepted publickey`/`Failed password`/`Invalid user`/`Disconnected`，含 `rhost`/`user`/`port`；统一记 `<LOG_PATH>`。
- systemd journal：字段 `_BOOT_ID`、`_SYSTEMD_UNIT`、`PRIORITY`、`MESSAGE`，用 `journalctl --since '<START_TIME>'` 按时间窗读取。
- auditd（若启用）：`EXECVE`、`USER_LOGIN`、`USER_AUTH` 类记录（具体 syscall 号与事件类型按本机 `auditctl -l`/`ausearch` 核对，写卡时核对）；用 `<EVENT_ID>` 与 `RecordId` 关联到事件清单。
- 持久化线索对应的文件时间戳用 `stat <FILE>` 记录，纳入 [时间线.md](时间线.md)。

## 来源与许可

- 来源：Linux man-pages（`ps(1)`、`ss(8)`、`last(1)`、`findmnt(8)`、`journalctl(1)`）<https://man7.org/linux/man-pages/>；systemd 官方文档 <https://www.freedesktop.org/wiki/Software/systemd/>；OpenSSH `sshd_config(5)` <https://man.openbsd.org/sshd_config>。版本：现行公开手册；取得时间：2026-12-24；许可：各上游按其许可提供（Linux man-pages 为 GPL/相关自由许可，OpenSSH 为 BSD 类），仅作事实核对；适用条件：仅用于授权主机的只读排查。
- 项目补写部分（命令组合、判据与字段映射）：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。
- 库内相关：[Linux持久化排查.md](../数字取证/操作命令卡/Linux持久化排查.md)、[Linux内存采集.md](../数字取证/操作命令卡/Linux内存采集.md)、[持久化排查.md](持久化排查.md)、[应急排查清单.md](../数字取证/操作命令卡/应急排查清单.md)。

## 证据状态

证据状态：文档核对。命令、字段与日志路径按官方手册核对，未运行真实主机命令或采集真实日志。
