# systemd 服务诊断（R-LDIAG-05）

- 服务：systemd 服务管理与 unit 单元 ｜ 端口：— ｜ 动作：查看服务状态与启用情况、unit 文件与 drop-in 覆盖、启动耗时与 unit 搜索路径 ｜ 工具：`systemctl`、`systemd-analyze`、`ls` ｜ 适用系统与版本：Linux systemd 2xx 系列（核对版本 262），非 `--user` 模式 ｜ 前提：查看状态普通用户可查；读取 `/etc/systemd/system` 部分文件、修改 unit 与 drop-in 需 root ｜ 占位符：`<UNIT>` ｜ 证据状态：靶场实测

## 服务状态与启用情况

`systemctl status <UNIT>`
条件：查看单个服务的 Loaded/Active 状态与 unit 文件路径时使用。
作用：Loaded 行给出 unit 文件路径、是否 enabled 与 preset（如 `loaded (/usr/lib/systemd/system/ssh.service; disabled; preset: disabled)`）；Active 行为 `inactive (dead)`、`active (running)` 或 `failed`。
`systemctl is-active <UNIT>; systemctl is-enabled <UNIT>`
条件：脚本化判断服务是否运行、是否开机启用时使用。
作用：前者只输出 `active`/`inactive` 等，后者输出 `enabled`/`disabled` 等状态词，异常状态时退出码非 0。
`systemctl list-units --failed --no-pager`
条件：快速列出所有失败单元时使用。
作用：--failed 只显示 failed 状态单元，--no-pager 不分页。

## 查看 unit 文件与覆盖配置

`systemctl cat <UNIT>`
条件：需要同时看主 unit 与 drop-in 覆盖来源时使用。
作用：按顺序打印 `/etc/systemd/system/<unit>.d/*.conf` 等 drop-in 与主 unit，`# 路径` 注释标明每段来源。
`systemctl show <UNIT> -p ExecStart,MainPID,FragmentPath,NeedDaemonReload`
条件：需要结构化属性或脚本取值时使用。
作用：-p 只输出指定属性：`FragmentPath` 主 unit 路径、`NeedDaemonReload` 是否有未加载改动、`MainPID` 主进程 PID、`ExecStart` 启动命令（如 `{ path=/usr/sbin/sshd ; argv[]=/usr/sbin/sshd -D $SSHD_OPTS ; ... }`）。
`ls -la /etc/systemd/system/`
条件：巡检本地覆盖 unit、drop-in 目录与 `-> /dev/null` 屏蔽链接时使用。
作用：列出 `/etc/systemd/system` 下条目及符号链接目标。
`ls -la /etc/systemd/system/<UNIT>.d/ 2>/dev/null`
条件：确认某服务是否存在 drop-in 覆盖目录时使用。
作用：目录不存在时由 2>/dev/null 抑制报错，存在时列出 `*.conf`。

## 启动耗时与 unit 搜索路径

`systemd-analyze blame`
条件：排查哪个服务拖慢开机时使用。
作用：按启动耗时从高到低列出各 unit 耗时。
`systemd-analyze unit-paths`
条件：需要确认同名 unit 的覆盖顺序与加载路径时使用。
作用：列出 systemd 实际使用的 unit 搜索路径，同名 unit 后出现者覆盖前者（`/etc/systemd/system` 优先于 `/usr/lib/systemd/system`，另含 `/run/systemd/system`）。

## 预期输出与失败分支

- `Unit <unit>.service could not be found.`：unit 名写错或未安装；用 `systemctl list-unit-files | grep <关键字>` 查实际名。
- `Loaded: masked`：unit 被指向 `/dev/null` 屏蔽，属有意禁用，不要当异常。
- `Active: failed` 同时 `MainPID=0`：服务启动即退出，看 `journalctl -u <UNIT> -n 50`（见 [日志与内核消息.md](日志与内核消息.md)）。
- `NeedDaemonReload=yes`：unit 文件改后未 `systemctl daemon-reload`，先 reload 再看状态。
- drop-in 写错没生效：用 `systemd-analyze verify <UNIT>` 校验语法。

## 对应检测观测

- 新增或修改的 systemd unit/drop-in 是 Linux 持久化高频位置（见 [持久化与启动链](../../检测响应/持久化与启动链/README.md)）；巡检比对 `/etc/systemd/system`、`/etc/systemd/system/*.d` 与包自带的 `/usr/lib/systemd/system` 差异。
- `systemctl cat` 输出的 `# /etc/systemd/system/...` 来源注释可直接指出可疑 override。

## 来源与许可

- 命令来自 systemd 262 实测与 `systemctl(1)` / `systemd-analyze(1)`；机制参照 [systemd服务](../systemd服务/README.md)。
- 项目补写部分采用 MIT 许可。
