# systemd 服务诊断（R-LDIAG-05）

- 适用系统与版本：Linux systemd 262（Kali GNU/Linux Rolling 2026.3，WSL2；未使用 `--user` 模式）。
- 前提：能运行 `systemctl` 与读取 `/etc/systemd/system`；部分只读查询普通用户即可，override 与 unit 文件需 root。
- 占位符：`<UNIT>`。
- 证据状态：靶场实测（`work/redteam/lab-20261225/raw/run3.txt` 第 1–69 行）；机制参照 [systemd服务](../systemd服务/README.md)。

## 服务状态与启用情况

```bash
# 人类可读状态：Loaded 行给出 unit 文件路径、是否 enabled、preset；Active 行给出当前状态与原因
systemctl status <UNIT>
# 脚本友好：只输出 active/inactive 与 enabled/disabled（异常时退出码非 0）
systemctl is-active <UNIT>; systemctl is-enabled <UNIT>
# 列出所有失败单元
systemctl list-units --failed --no-pager
```

实测 `ssh`（未启用）：

```text
○ ssh.service - OpenBSD Secure Shell server
     Loaded: loaded (/usr/lib/systemd/system/ssh.service; disabled; preset: disabled)
     Active: inactive (dead)
```

## 查看 unit 文件与覆盖配置

```bash
# cat 会把主 unit 与 /etc/systemd/system/<unit>.d/*.conf 的 drop-in 一起打印，注释头标明来源
systemctl cat <UNIT>
# show 取结构化属性：ExecStart、MainPID、FragmentPath、NeedDaemonReload
systemctl show <UNIT> -p ExecStart,MainPID,FragmentPath,NeedDaemonReload
# 直接列目录找 override 与自定义 unit（systemctl edit 生成的 drop-in 在 .d 子目录）
ls -la /etc/systemd/system/
ls -la /etc/systemd/system/<UNIT>.d/ 2>/dev/null
```

实测：

```text
FragmentPath=/usr/lib/systemd/system/ssh.service
NeedDaemonReload=no
MainPID=0
ExecStart={ path=/usr/sbin/sshd ; argv[]=/usr/sbin/sshd -D $SSHD_OPTS ; ... }
```

## 启动耗时与 unit 搜索路径

```bash
# 按启动耗时排序，查哪个服务拖慢开机
systemd-analyze blame
# 列出 systemd 实际使用的 unit 搜索路径顺序（同名 unit 后者覆盖前者）
systemd-analyze unit-paths
```

实测 `blame` 前几行与 `unit-paths`：

```text
3.081s apt-daily.service
2.326s postgresql@18-artex.service
/etc/systemd/system
/run/systemd/system
/usr/local/lib/systemd/system
/usr/lib/systemd/system
```

## 失败输出与下一分支

- `Unit <unit>.service could not be found.`：unit 名写错或未安装；用 `systemctl list-unit-files | grep <关键字>` 查实际名。
- `systemctl status` 显示 `Loaded: masked`：unit 被指向 `/dev/null` 屏蔽（实测 `/etc/systemd/system/` 下多条 `-> /dev/null`），属有意禁用，不要当异常。
- `Active: failed` 同时 `MainPID=0`：服务启动即退出，看 `journalctl -u <UNIT> -n 50`（见 [日志与内核消息.md](日志与内核消息.md)）。
- `NeedDaemonReload=yes`：unit 文件改后未 `systemctl daemon-reload`，先 reload 再看状态。
- 写错单位没生效：drop-in 不生成，用 `systemd-analyze verify <UNIT>` 校验语法。

## 对应检测观测

- 新增或修改的 systemd unit/drop-in 是 Linux 持久化高频位置（见 [持久化与启动链](../../检测响应/持久化与启动链/README.md)）；巡检比对 `/etc/systemd/system`、`/etc/systemd/system/*.d` 与包自带的 `/usr/lib/systemd/system` 差异。
- `systemctl cat` 输出的 `# /etc/systemd/system/...` 来源注释可直接指出可疑 override。

## 来源与许可

- 命令来自 systemd 262 实测与 `systemctl(1)` / `systemd-analyze(1)`。
- 靶场配置与原始输出在 `work/redteam/lab-20261225/`（本地，被 `.gitignore` 忽略）。
