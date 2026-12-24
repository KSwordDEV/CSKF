# Linux 持久化检测

对 cron、systemd unit（含 drop-in 覆盖目录）与 timer、`/etc/ld.so.preload`、SSH `authorized_keys` 及 PAM 配置做文件现状、变更时间与 auditd/FIM 审计核查。默认命令全部只读，不添加 audit 规则、不改文件权限。

适用系统与版本：Linux（systemd 发行版：Ubuntu 20.04+/22.04/24.04、Debian 11/12、RHEL/CentOS/Rocky/Alma 8/9）；auditd 3.x、systemctl、rpm 或 dpkg/debsums、OpenSSH ｜ 权限与前提：root 或 sudo 读取权限（`/var/spool/cron`、`/etc/ld.so.preload` 权限、其他用户 `authorized_keys`、audit 日志）；audit 事件依赖事先配置的 `-w`/`perm` 规则 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：auditd SYSCALL/PATH（`key` 自定义，如 `persist_*`）、`<EVENT_ID>` 为 SIEM 映射事件号 ｜ 来源与许可：Linux man-pages（auditctl/ausearch/systemd/sshd/ld.so/pam）＋项目补写 MIT ｜ 证据状态：文档核对

## 适用系统与版本

- cron 目录因发行版不同分两套路径：Debian/Ubuntu 用户 crontab 在 `/var/spool/cron/crontabs/`，RHEL 系在 `/var/spool/cron/`；`/etc/crontab` 与 `/etc/cron.d/` 为系统级 cron，`/etc/cron.hourly|daily|weekly|monthly/` 为周期脚本目录。
- systemd 持久化不仅看 `.service`，还包括 `.timer`、`.socket`、`.path` 以及 drop-in 目录 `/etc/systemd/system/<UNIT>.d/*.conf`（`systemctl edit` 产生的覆盖不会改原 unit 主文件）。
- `/etc/ld.so.preload` 中的路径会在动态链接进程启动时被 `ld.so` 预加载；文件本身为空或不存在属常见默认状态，存在非空行即需复核。
- `sshd -T`（扩展测试配置并打印生效值）在 OpenSSH 各版本通用，但解析 `AuthorizedKeysFile` 通配符（如 `.ssh/authorized_keys` 或自定义路径）仍需按实际 home 目录展开核对。

## 权限与前提

- 建议以 root 只读执行（`sudo bash` 后逐段运行，或逐条加 `sudo`）；非 root 用户读不到他人 crontab、`authorized_keys` 与 `/var/log/audit/audit.log` 时会静默跳过或报权限拒绝。
- auditd 文件监控（FIM）必须在事件发生前已配置 `-w <路径> -p wa -k <键名>` 规则（`w`=写、`a`=属性变更）；未配置时 `ausearch -k` 查不到历史写入，只能用 `find`/`stat` 时间戳与软件包完整性核查补位。
- 占位符：`<USER>`（目标账户）、`<HOSTNAME>`（主机名）、`<LOG_PATH>`（导出的 audit 日志路径）、`<RULE_PATH>`（audit 规则文件，如 `/etc/audit/rules.d/persist.rules`）、`<KEY>`（audit 规则 `key` 名）、`<START_TIME>`（如 `2026-12-20 00:00:00`）、`<EVENT_ID>`（SIEM 侧告警/事件编号，Linux 本地 audit 无 Windows 式事件 ID）。

## 完整命令

```bash
#!/usr/bin/env bash
# 只读排查脚本：直接保存后在授权主机用 sudo bash 运行；占位符在脚本顶部赋值（引号避免 < 被当作重定向）。
START_TIME='<START_TIME>'     # 例如 '2026-12-20 00:00:00'；不填则用最近 7 天
KEY='<KEY>'                   # 已配置的 audit 规则键名，如 persist_ld

# 1) cron 文件清单、属主权限与最近修改内容线索
for d in /etc/crontab /etc/cron.d /var/spool/cron /var/spool/cron/crontabs /etc/cron.hourly /etc/cron.daily /etc/cron.weekly /etc/cron.monthly; do
  [ -e "$d" ] && ls -la --time-style=full-iso "$d"
done
echo '--- 最近新增或修改的 cron 相关文件 ---'
find /etc/cron* /var/spool/cron* -type f -newermt "${START_TIME:-7 days ago}" -printf '%TY-%Tm-%Td %TH:%TM %u:%g %m %p\n' 2>/dev/null

# 2) systemd 启用单元、非软件包目录单元与近期变更（含 drop-in .d 目录）
systemctl list-unit-files --type=service --type=timer --type=socket --state=enabled --no-pager 2>/dev/null
find /etc/systemd/system -type f \( -name '*.service' -o -name '*.timer' -o -name '*.socket' -o -name '*.conf' -o -type l \) \
  -printf '%TY-%Tm-%Td %TH:%TM %u:%g %p -> %l\n' 2>/dev/null | sort -r | head -n 60
echo '--- 非软件包管理或已修改的 systemd 文件（按发行版二选一） ---'
if command -v rpm >/dev/null 2>&1; then
  rpm -V $(rpm -qa 'systemd*') 2>/dev/null | head -n 80
elif command -v dpkg >/dev/null 2>&1; then
  dpkg -V systemd 2>/dev/null | head -n 80
fi

# 3) ld.so.preload 内容与属性
ls -la --time-style=full-iso /etc/ld.so.preload 2>/dev/null
if [ -s /etc/ld.so.preload ]; then
  echo 'WARNING: /etc/ld.so.preload 非空，内容如下：'
  nl -ba /etc/ld.so.preload
  # 对列出的预加载路径核对属主与权限
  grep -vE '^\s*(#|$)' /etc/ld.so.preload | while IFS= read -r so; do ls -la "$so" 2>&1; done
fi

# 4) SSH authorized_keys：遍历 passwd 中有真实 shell 的用户，列出 authorized_keys 及其公钥行数（不打印完整私钥，公钥指纹足够对照）
echo '--- AuthorizedKeysFile 生效配置 ---'
sshd -T 2>/dev/null | grep -Ei '^(authorizedkeysfile|permitrootlogin|authorizedkeyscommand|pubkeyauthentication) '
getent passwd | awk -F: '$7 !~ /(nologin|false|sync)$/ {print $1, $6, $7}' | while read -r u home sh; do
  f="$home/.ssh/authorized_keys"
  if [ -f "$f" ]; then
    printf '%s %s lines=%s mtime=%s\n' "$u" "$f" "$(grep -cvE '^\s*(#|$)' "$f")" "$(stat -c '%y' "$f" 2>/dev/null)"
    # 打印每个公钥的注释与类型，便于和运维登记指纹对照（ssh-keygen -lf 只读解析单行）
    grep -vE '^\s*(#|$)' "$f" | awk '{print "    line_type="$1" comment="$NF}'
    ls -ld "$home/.ssh" "$f"
  fi
done

# 5) PAM 配置近期改动、可疑模块引用及软件包完整性校验
find /etc/pam.d -type f -newermt "${START_TIME:-7 days ago}" -ls 2>/dev/null
grep -RInE 'pam_(exec|permit)\.so' /etc/pam.d/ 2>/dev/null
if command -v rpm >/dev/null 2>&1; then
  rpm -Vf /etc/pam.d 2>/dev/null
elif command -v dpkg >/dev/null 2>&1; then
  dpkg -V libpam-modules libpam-runtime 2>/dev/null
fi

# 6) 已配置 auditd 规则核查（只读 -l）与按 key 检索历史事件；<LOG_PATH> 存在时读离线日志，否则读本机审计日志
auditctl -l 2>&1
LOG_FILE='<LOG_PATH>'    # 例：'/tmp/exported/audit.log'；留空则读本机审计日志
if [ -n "$LOG_FILE" ] && [ -f "$LOG_FILE" ]; then
  ausearch -if "$LOG_FILE" -k "$KEY" -i 2>/dev/null | head -n 100
elif [ "$KEY" != '<KEY>' ]; then
  ausearch --start recent -k "$KEY" -i 2>/dev/null | tail -n 100
fi

# 7) 常见持久化目录的近期变动汇总（含 PAM 模块目录与动态库目录写入）
find /etc/pam.d /usr/lib/security /lib/security /lib64/security -maxdepth 2 -type f -newermt "${START_TIME:-7 days ago}" -ls 2>/dev/null
```

参数就地说明：`find -newermt '<时间>'` 按文件最后修改时间筛选（`mtime`），注意攻击者可用 `touch -d`/`touch -r` 伪造 mtime，因此同时列出属主与软链接目标并配合 audit 日志交叉；`ls -la` 看权限是否对世界可写；`sshd -T` 输出 sshd 合并后的生效配置（需 root 读取 host key 路径验证，某些版本非 root 加 `-T` 会报权限错）；`rpm -V` / `dpkg -V` 对比包管理器记录的校验和与当前文件，输出首列 `S` 表示大小变化、`5` 表示 MD5/SHA 摘要不符、`M` 权限不符、`T` 时间戳变化；`ausearch -k` 按规则 `key` 过滤，`-i` 把 `syscall`/`auid` 数字解释成可读名称，`-if` 指定离线日志文件路径。

关于 auditd 监控规则（供审计部署参考，本卡不自动执行）：Linux 本地 `auditctl -l` 常可看到类似 `-w /etc/ld.so.preload -p wa -k persist_ld`、`-w /etc/pam.d/ -p wa -k persist_pam`、`-w /etc/systemd/system/ -p wa -k persist_systemd` 的文件监控规则；其中 `-w` 指定监控文件或目录，`-p wa` 监控写入和属性变更，`-k` 命名规则键供检索分组。若 `auditctl -l` 为空说明未部署文件级审计覆盖。

## 预期输出或字段样例

合成样例：

```text
WARNING: /etc/ld.so.preload 非空，内容如下：
     1  /tmp/.cache/<SYNTH_LIB>.so

<USER> /home/<USER> lines=2 mtime=2026-12-23 02:14:09.123456789 +0000
    line_type=ssh-ed25519 comment=<SYNTH_COMMENT>

# ausearch -i 合成样例（一条 PATH 事件紧跟对应 SYSCALL）
type=PATH msg=audit(1766486400.123:45678): item=1 name="/etc/ld.so.preload" nametype=CREATE OUID="<USER>" ogid=<GROUP>
type=SYSCALL msg=audit(1766486400.123:45678): arch=c000003e syscall=257 success=yes exit=3 ppid=<PPID> pid=<PID> ppid_comm=... comm="bash" exe="/usr/bin/bash" subj=... key="persist_ld" auid=<USER> ses=<SESSION_ID>
```

判读要点：
- `/etc/ld.so.preload` 非空且指向 `/tmp`、隐藏目录或属主非 root/权限 `0777` 的 `.so`，配合 `SYSCALL` 写入者 `exe`/`comm` 可定位植入进程。
- audit `nametype` 取值 `CREATE`、`NORMAL`（修改已有文件）或 `DELETE`；结合同一 `msg=audit(...:serial)` 下的 `SYSCALL`（`syscall=openat`/`257`、行内 `exe` 与 `auid`）判断是人工脚本修改还是软件包升级。
- `sshd -T` 中 `authorizedkeysfile` 若指向非默认共享目录（如 `/etc/ssh/keys`），该目录同样需纳入排查；`authorizedkeyscommand` 非空说明公钥可由外部程序动态返回，属重点复核配置。

## 失败或空结果判据

- `auditctl: Operation not permitted` 或 `/proc` 容器环境 `auditctl` 报操作不允许 → 容器未具备 `CAP_AUDIT_CONTROL` 或内核审计由宿主机统一持有；在宿主机执行 `auditctl -l`/`ausearch`，或查容器内其他文件完整性证据。
- `ausearch: <no matches>` 或 `ausearch` 无输出 → 未配置对应 `-w` 规则和 `key`（先用 `auditctl -l` 核实），或 `auditd` 未运行/日志已轮转；转查 `/var/log/audit/audit.log*` 压缩历史或文件 mtime/包校验。
- `ausearch` 报 `Permission denied` / 非 root `auditctl -l` 失败 → 权限不足，换 root；非 root 读 `audit.log` 也可能因 `log_group` 配置被拒。
- `/etc/ld.so.preload` `No such file` 或文件 0 字节 → 常见默认状态（不存在即无全局预加载），不等于完全排除持久化；继续检查单个程序的 `LD_PRELOAD` 环境注入或 systemd `Environment=`。
- `rpm -V` / `dpkg -V` 输出为空 → 该软件包文件与安装包记录一致；注意自行编译或第三方非包安装的 `pam_*.so`、`lib*.so` 不在包数据库覆盖内。
- `find` 按 `-newermt` 查不到但怀疑被植入 → 时间戳可能被 `timestomp` 回填；改用 inode 变更时间（`stat` 的 `Change`/`ctime` 不可被普通 `touch -d` 修改，但仍可被 root 改时钟欺骗）与 audit `SYSCALL` 日志核对。

## 对应事件与日志字段

- auditd 日志路径：默认 `/var/log/audit/audit.log`（离线导出与 SIEM 记录统一以 `<LOG_PATH>` 表示）；Linux audit 没有固定数字 `<EVENT_ID>`，若接入 SIEM 需自定义映射编号 `<EVENT_ID>`（字段名 `event.id` 或 `event.code` 以平台为准，写卡时核对现场映射）。
- `type=SYSCALL` 关键字段：`syscall`（`openat`=257、`creat`=85、`rename`=82、`unlink`=87 等，可用 `-i` 转符号名）、`success`（`yes`/`no`）、`exit`、`pid`、`ppid`、`comm`（进程名）、`exe`（可执行文件完整路径）、`auid`（发起登录用户审计 UID，`4294967295` 表示未设置/无登录会话）、`ses`（审计会话 ID）、`key`（规则键名）、`subj`（SELinux 上下文，仅启用 SELinux 时）。
- `type=PATH` 关键字段：`item`、`name`（被操作文件路径）、`nametype`（`CREATE`/`NORMAL`/`DELETE`）、`mode`（权限八进制）、`ouid`/`ogid`（属主属组）、`inode`、`dev`。
- cron/systemd 服务运行侧佐证：journald（`journalctl -u cron` 或 `-u crond`、`-u <UNIT>`，路径 `<LOG_PATH>`）中任务实际触发记录与 unit `ExecStart` 修改时间对照，字段 `MESSAGE`、`_PID`、`_COMM`、`_SYSTEMD_UNIT`。

## 来源与许可

- 来源：Linux man-pages `auditctl(8)` <https://man7.org/linux/man-pages/man8/auditctl.8.html>、`ausearch(8)` <https://man7.org/linux/man-pages/man8/ausearch.8.html>、`ld.so(8)` <https://man7.org/linux/man-pages/man8/ld.so.8.html>；OpenSSH `sshd_config(5)` <https://man.openbsd.org/sshd_config>；freedesktop `systemd.unit(5)` <https://www.freedesktop.org/software/systemd/man/latest/systemd.unit.html>。版本：上游现行 man 页（发行版包版本以现场 `rpm -q audit`/`dpkg -l auditd` 为准）；取得时间：2026-12-24；许可：man-pages 项目为 GPL-2.0+ 或各页单独标注的 BSD 类许可，OpenSSH 为 BSD 类许可，systemd 文档为 CC0/LGPL 依上游说明；本卡仅引用参数事实与自写命令；适用条件：授权 Linux 主机只读排查。
- 相关检查卡：[账户变更](账户变更.md)、[清理操作](清理操作.md)、[时间线关联](时间线关联.md)。
- 项目补写部分：MIT，见 [来源及许可说明](../参考资料/来源说明/本项目自写片段.md)。

## 证据状态

证据状态：文档核对。命令参数、路径与 audit 字段按 man 页及官方文档核对，未在 Linux 靶场执行或采集实测 audit 事件。
