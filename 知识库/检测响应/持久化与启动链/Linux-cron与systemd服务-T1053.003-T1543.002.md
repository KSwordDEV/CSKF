# Linux 的 cron 与 systemd 自启动：T1053.003、T1543.002 片段注释

T1053.003（Scheduled Task/Job: Cron）的 4 个原子分别改写当前用户 crontab、向 `/etc/cron.daily|hourly|monthly|weekly` 写脚本、向 `/etc/cron.d` 写条目、向 `/var/spool/cron/crontabs` 追加；T1543.002（Create or Modify System Process: Systemd Service）的 4 个原子覆盖系统级 systemd 单元、FreeBSD `rc.d` 脚本、`/etc/init.d` 脚本，以及不依赖 root 的用户级 systemd 单元加 `loginctl enable-linger`。

原文位置：[T1053.003.yaml](AtomicRedTeam/atomics/T1053.003/T1053.003.yaml)（100 行）、[T1543.002.yaml](AtomicRedTeam/atomics/T1543.002/T1543.002.yaml)（213 行）。行号为固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` 的 YAML 行号；代码块摘自上游 `command` 字段，属于测试定义，未在本机执行。上游只标 `supported_platforms` 为 linux/macos 或 linux，不限定发行版；cron 实现（cronie、Debian cron、busybox crond）与 systemd 版本差异未逐项核实。

## 原子：当前用户 crontab 被替换（T1053.003 第 4 行定义，第 22 行命令）

```sh
crontab -l > /tmp/notevil
echo "* * * * * #{command}" > #{tmp_cron} && crontab #{tmp_cron}
```

- 用途：先把当前用户的 crontab 导出到 `/tmp/notevil` 作为备份，再把只含一条每分钟任务的临时文件装回 crontab。不是追加，而是整体替换。
- 适用与前提：sh、linux 与 macos，`elevation_required` 未设（只操作当前用户自己的工作表）。默认 `command=/tmp/evil.sh`、`tmp_cron=/tmp/persistevil`，二者都是占位路径。依赖 cron 守护进程运行。
- 参数：`crontab -l` 列出当前表，`> /tmp/notevil` 覆盖写入固定文件名；`* * * * *` 为分、时、日、月、周五个字段，表示每分钟；`crontab <文件>` 用文件内容替换当前用户的表。
- 预期观察：`crontab -l` 只剩一条每分钟执行的行；原有条目在下一次 `crontab /tmp/notevil` 前不再生效。`/tmp/notevil` 是固定路径，若之前已存在会被覆盖。
- 检测线索：`/var/spool/cron/crontabs/<user>`（Debian 系）或 `/var/spool/cron/<user>`（RHEL 系）的内容变化；`crontab` 命令执行可经 `execve` 审计（[Linux 审计规则与说明](../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md)）；文件完整性监控见 [osquery 文件完整性监控](../../检测响应/基础与实践/osquery文件完整性监控/README.md)；`/tmp` 下的临时文件与 `CRON` 日志行。
- 清理与回滚：第 26 行 `crontab /tmp/notevil` 用备份还原。清理命令不删除 `/tmp/persistevil` 与 `/tmp/notevil`；若原用户没有 crontab，`crontab -l` 会报错并留下空文件，还原后为空表。

## 原子：写入 /etc/cron.d 条目（T1053.003 第 56 行定义，第 74 行命令）

```sh
echo "#{command}" > /etc/cron.d/#{cron_script_name}
```

- 用途：在 `/etc/cron.d/` 下新建一个文件名固定为 `persistevil` 的 cron 片段，由系统 cron 读取。
- 适用与前提：sh、linux，`elevation_required` 为 true，需要 root 写 `/etc/cron.d`。默认 `cron_script_name=persistevil`，`command` 默认是带 `root` 用户字段的整行 `*/5 * * * * root echo "Hello from Atomic Red Team" > /tmp/atomic.log`。上游注释之外的实际要求：`/etc/cron.d` 下的文件通常需要属主 root、权限不能对组或其他用户可写，否则 cron 会忽略；文件名不应含点号（部分实现会跳过）。
- 参数：与用户 crontab 不同，`/etc/cron.d` 每行在五个时间字段后多一个运行用户字段（示例为 `root`）。
- 预期观察：`/etc/cron.d/persistevil` 出现，cron 每 5 分钟把 `Hello from Atomic Red Team` 追加到 `/tmp/atomic.log`。
- 检测线索：`/etc/cron.d` 新文件（osquery FIM、inotify、AIDE）；cron 日志会记录 `(root) CMD (...)`；文件时间戳与属主异常；[Linux 审计规则](../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md) 可监控该目录的写入与改名。
- 清理与回滚：第 77 行 `rm /etc/cron.d/#{cron_script_name} -f`；原子 2（第 27 行定义）同法写入 `/etc/cron.daily`、`.hourly`、`.monthly`、`.weekly`，清理逐目录 `rm ... -f`，留下的 `/tmp/atomic.log` 不在清理范围。原子 4（第 78 行）向 `/var/spool/cron/crontabs/#{cron_script_name}` 追加，属于按用户文件直接写入，清理 `rm /var/spool/cron/crontabs/#{cron_script_name} -f`。

## 原子：系统级 systemd 单元（T1543.002 第 4 行定义，第 44 行命令）

```bash
echo "[Unit]" > #{systemd_service_path}/#{systemd_service_file}
echo "Description=Atomic Red Team Systemd Service" >> #{systemd_service_path}/#{systemd_service_file}
echo "" >> #{systemd_service_path}/#{systemd_service_file}
echo "[Service]" >> #{systemd_service_path}/#{systemd_service_file}
echo "Type=simple"
echo "ExecStart=#{execstart_action}" >> #{systemd_service_path}/#{systemd_service_file}
echo "ExecStartPre=#{execstartpre_action}" >> #{systemd_service_path}/#{systemd_service_file}
echo "ExecStartPost=#{execstartpost_action}" >> #{systemd_service_path}/#{systemd_service_file}
echo "ExecReload=#{execreload_action}" >> #{systemd_service_path}/#{systemd_service_file}
echo "ExecStop=#{execstop_action}" >> #{systemd_service_path}/#{systemd_service_file}
echo "ExecStopPost=#{execstoppost_action}" >> #{systemd_service_path}/#{systemd_service_file}
echo "" >> #{systemd_service_path}/#{systemd_service_file}
echo "[Install]" >> #{systemd_service_path}/#{systemd_service_file}
echo "WantedBy=default.target" >> #{systemd_service_path}/#{systemd_service_file}
systemctl daemon-reload
systemctl enable #{systemd_service_file}
systemctl start #{systemd_service_file}
```

- 用途：在 `/etc/systemd/system` 生成一个单元文件，依次写 `[Unit]`、`[Service]`、`[Install]` 三段，然后 `daemon-reload`、`enable`、`start`，实现开机自启并立即运行。
- 适用与前提：bash、linux，`elevation_required` 为 true；目标发行版使用 systemd。默认 `systemd_service_path=/etc/systemd/system`、`systemd_service_file=art-systemd-service.service`，各 `Exec*` 参数默认是 `/bin/touch /tmp/art-systemd-*-marker` 一类的标记文件，用于观察各阶段是否被调用。`ExecStart` 等指向的程序需真实存在，否则启动失败。
- 参数：`ExecStartPre/ExecStartPost/ExecStart/ExecStop/ExecStopPost/ExecReload` 对应服务生命周期各阶段；`WantedBy=default.target` 决定 `enable` 在哪个目标下建链接；`systemctl enable` 创建符号链接，`start` 立即启动。
- 上游写法注意：第 5 条 `echo "Type=simple"` 之后没有 `>>` 重定向，这行只输出到标准输出，不进入单元文件；实际写入的单元没有 `Type=`，systemd 对简单前台进程默认按 `Type=simple` 处理，因此结果近似，但这是上游文本的笔误，阅读时不要把该行算进文件内容。
- 预期观察：`/etc/systemd/system/art-systemd-service.service` 存在，`systemctl is-enabled` 为 enabled，`/tmp` 下出现对应 marker 文件；`systemctl status` 可见各阶段执行结果。
- 检测线索：`/etc/systemd/system`、`/usr/lib/systemd/system` 下新增或修改的单元；`systemctl enable` 在 `/etc/systemd/system/*.wants/` 建链接；`daemon-reload` 后新单元首次启动；审计可记录 `systemctl` 与文件写入（[Linux 审计规则与说明](../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md)）；只读根视图下的服务状态目录说明见 [systemd 只读根视图下保留一个服务状态目录](../../Linux/systemd服务/systemd%20只读根视图下保留一个服务状态目录.md)，限制服务能力可参考 [给普通 systemd 后台服务加系统调用白名单](../../Linux/systemd服务/给普通%20systemd%20后台服务加系统调用白名单.md)。
- 清理与回滚：第 62–66 行依次 `systemctl stop`、`systemctl disable`、`rm -rf` 单元文件、`systemctl daemon-reload`；未清理 `Exec*` 产生的 marker 文件。

## 原子：用户级 systemd 单元与 linger（T1543.002 第 156 行定义，第 188 行命令）

```bash
mkdir -p $HOME/.config/systemd/user
cp "#{sysmon_script_path}" "$HOME/.config/systemd/user/sysmon.py"
echo "[Unit]" > $HOME/.config/systemd/user/sysmon.service
echo "Description=System Monitor Service" >> $HOME/.config/systemd/user/sysmon.service
echo "" >> $HOME/.config/systemd/user/sysmon.service
echo "[Service]" >> $HOME/.config/systemd/user/sysmon.service
echo "Type=simple" >> $HOME/.config/systemd/user/sysmon.service
echo "ExecStart=/usr/bin/python3 $HOME/.config/systemd/user/sysmon.py \"#{pglog_path}\"" >> $HOME/.config/systemd/user/sysmon.service
echo "Restart=always" >> $HOME/.config/systemd/user/sysmon.service
echo "" >> $HOME/.config/systemd/user/sysmon.service
echo "[Install]" >> $HOME/.config/systemd/user/sysmon.service
echo "WantedBy=default.target" >> $HOME/.config/systemd/user/sysmon.service
systemctl --user daemon-reload
systemctl --user enable sysmon.service
systemctl --user start sysmon.service
loginctl enable-linger $USER
```

- 用途：不写系统目录，把脚本复制到用户配置目录并注册 `systemd --user` 单元，`Restart=always` 保持常驻；最后 `loginctl enable-linger` 让该用户的用户级实例在未登录时也保持运行，使单元随系统启动。
- 适用与前提：bash、linux，`elevation_required` 为 false（只写当前用户目录，但 `enable-linger` 在某些发行版受 polkit 策略限制）。YAML 的 dependency 要求 `python3` 存在，且 `#{sysmon_script_path}` 默认指向 `src/sysmon.py`，该脚本未随本主题归档；`#{pglog_path}` 默认 `/tmp/pglog`。需 systemd 支持用户级实例，上游未限定版本。
- 参数：`systemctl --user` 操作用户级实例（`~/.config/systemd/user`）；`Restart=always` 使进程退出后自动重启；`enable-linger` 为指定用户开启 linger。
- 预期观察：`~/.config/systemd/user/sysmon.service` 存在，`systemctl --user status sysmon.service` 显示 active（running），`loginctl show-user <user> -p Linger` 为 `Linger=yes`。
- 检测线索：`~/.config/systemd/user/` 下新增单元（尤其不在桌面发行版默认列表中）；`loginctl enable-linger` 写入 `/var/lib/systemd/linger/<user>` 文件，该文件可被 FIM 或 osquery 文件查询发现；用户级 `systemd --user` 下的 `python3` 常驻进程，进程树父进程为 `systemd` 用户实例；`Restart=always` 会产生重复的启动记录。
- 清理与回滚：第 205–210 行 `systemctl --user stop/disable sysmon.service`、`rm -f` 单元文件、`sysmon.py` 与 `#{pglog_path}`；未关闭 linger，回滚时需另行 `loginctl disable-linger $USER` 并核对 `/var/lib/systemd/linger/`。

## 其余原子

- T1543.002 原子 2（第 69 行定义，第 85 行命令）：向 `/usr/local/etc/rc.d/art-test` 写 FreeBSD 风格的 `rc.subr` 脚本（默认 `rc_service_path=/usr/local/etc/rc.d`、`rc_service_file=art-test`），清理用 `sysrc -x art_test_enable` 与 `rm -f`。首行写作 `echo '#\!/bin/sh'`，反斜杠是否被写入文件取决于 shell 的 `echo` 实现（FreeBSD `sh` 与部分 Linux `sh` 行为不同），未核实。
- T1543.002 原子 3（第 116 行定义，第 133 行命令）：写 `/etc/init.d/T1543.002` 这种 LSB 风格 init 脚本，再 `enable`、修改并 `daemon-reload`，清理删除脚本并 `daemon-reload`。
- 凭据方向的对应主题见 [凭据获取与身份攻击 README](../../身份权限/凭据获取与身份攻击/README.md)。

## 关联检测与防御资料

- [Linux 审计规则与说明](../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md)：auditd 规则样例，可挂到 `/etc/cron.d`、`/etc/systemd/system`。
- [systemd 服务](../../Linux/systemd服务/README.md)：[只读根视图下保留一个服务状态目录](../../Linux/systemd服务/systemd%20只读根视图下保留一个服务状态目录.md)、[给普通 systemd 后台服务加系统调用白名单](../../Linux/systemd服务/给普通%20systemd%20后台服务加系统调用白名单.md)。
- [osquery 文件完整性监控](../../检测响应/基础与实践/osquery文件完整性监控/README.md)、[osquery 主机查询](../../检测响应/osquery主机查询/README.md)：文件和进程类观测。
- [威胁狩猎数据工程教程](../../检测响应/威胁狩猎/威胁狩猎数据工程教程-OTRF/README.md)：把 crontab、单元文件与进程启动记录做时间线关联。

## 来源与加工说明

- 上游：Atomic Red Team（Red Canary, Inc.），<https://github.com/redcanaryco/atomic-red-team>，提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得日期 2026-12-20，MIT；[AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)。
- 原文：[T1053.003.yaml](AtomicRedTeam/atomics/T1053.003/T1053.003.yaml)、[T1543.002.yaml](AtomicRedTeam/atomics/T1543.002/T1543.002.yaml)。本篇为补写注释，未执行测试；`src/sysmon.py` 等脚本未归档，发行版与 systemd 版本差异未核实。
- 统一来源说明：[AtomicRedTeam-持久化与凭据.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-持久化与凭据.md)。
