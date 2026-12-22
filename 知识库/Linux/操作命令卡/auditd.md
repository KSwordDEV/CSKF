# auditd 规则与查询（R-LDIAG-07）

- 服务：Linux auditd（内核审计子系统与 auditctl/ausearch/aureport） ｜ 端口：— ｜ 动作：查看审计状态、增删文件监视规则、按 key/类型/时间查询并汇总审计事件 ｜ 工具：`auditctl`、`ausearch`、`aureport` ｜ 适用系统与版本：Linux audit 4.x（核对版本 auditd 4.2.1），内核启用 `CONFIG_AUDIT` ｜ 前提：`auditctl -s`/`-v` 与查询普通用户可读；增删规则需 root 且内核提供可写审计接口 ｜ 占位符：`<PATH>`、`<KEY>`、`<MESSAGE_TYPE>` ｜ 证据状态：文档核对

## 查看审计状态与版本

`auditctl -s`
条件：确认审计子系统是否启用、审计进程 pid、backlog 与丢失计数时使用。
作用：-s 打印内审 `enabled`、`pid`、`backlog`、`lost` 等状态；受限内核（部分容器或轻量虚拟化）可能返回 `There was an error while processing parameters`，不是参数写错。
`auditctl -v`
条件：确认用户态工具版本时使用。
作用：-v 打印 `auditctl version 4.x` 后退出。

## 添加文件监视规则

`auditctl -w <PATH> -p wa -k <KEY>`
条件：需要监视某个文件的写入与属性变更时使用；需 root 且内核允许写规则。
作用：-w 指定被监视路径，-p wa 在写入(w)与属性变更(a)时记录，-k 打标签便于之后按 key 查询。
`auditctl -l`
条件：确认刚添加的规则是否进入内核规则表时使用。
作用：-l 列出当前全部规则；出现 `-w <PATH> -p wa -k <KEY>` 即已生效。
`echo "ldiag-write" > <PATH>`
条件：在另一终端触发一次被监视改动时使用；仅对测试用路径操作。
作用：向 `<PATH>` 写入一行，触发 inode 修改事件，供 `ausearch` 验证规则命中。
`auditctl -W <PATH> -p wa -k <KEY>`
条件：测试结束撤销监视规则时使用。
作用：-W 撤销规则，路径、`-p`、`-k` 必须与添加时完全一致，任一字段不同都删不掉；`-p` 也可取 `r`（读）、`x`（执行，对可执行文件用 `-p x`），需持久化时把规则写入 `/etc/audit/rules.d/audit.rules` 再用 `augenrules --load` 加载。

## 查询与汇总

`ausearch -k <KEY> -i`
条件：按规则 key 回查事件时使用。
作用：-k 按 key 搜索，-i 把 uid/auid/syscall 等解析成可读名称。
`ausearch -m <MESSAGE_TYPE> -i`
条件：按消息类型（如 `AVC`、`USER_LOGIN`）检索时使用。
作用：-m 匹配审计记录 type 字段，-i 解析字段值。
`ausearch -k <KEY> -ts today -te now`
条件：限定时间范围查询时使用；start 与 end 均需给出（日期或 `now`）。
作用：-ts 起始时间，-te 结束时间。
`aureport -k -i`
条件：需要按 key 汇总命中次数报表时使用。
作用：-k 生成 key 命中报表，-i 解析为可读名称。
`aureport --summary`
条件：需要按事件类型总览计数时使用。
作用：--summary 输出各类型计数总览。

## 预期输出与失败分支

- 正常状态：`auditctl -s` 输出 `enabled 1`、`pid`（审计进程号）、`backlog ...`、`lost 0`；`auditctl -v` 输出工具版本。
- 受限内核：`auditctl -s` 返回 `There was an error while processing parameters`，规则写入返回 `Error sending add rule data request (Operation not permitted)`、`rc=255`，`/var/log/audit/` 可能为空、`/proc/self/audit*` 不存在；这是内核未提供可写审计接口，不是规则写错。
- `Error sending add rule data request (Operation not permitted)`：内核拒绝（受限容器、轻量虚拟化或能力受限）；换完整 Linux 主机/虚拟机，或改用 eBPF（见 [bpftrace观测](../bpftrace观测/README.md)）。
- `ausearch: <no matches>`：规则未命中。先 `auditctl -l` 确认规则在，再用 `ausearch -m` 看是否有任意事件（确认 auditd 在写 `/var/log/audit/audit.log`）。
- `Error sending delete rule data request`：删除时字段与添加时不完全一致（路径、权限位、key 任一不同都删不掉）。
- `aureport -k -i` 无事件时输出 `<no events of interest were found>`，表头为 `Key Report` / `# date time key success exe auid event`。
- `aureport` 时间范围显示 1969：系统时钟未同步或审计日志为空，先 `timedatectl` 查时间。

## 对应检测观测

- auditd 事件的关键字段：`type=SYSCALL`（`syscall`、`success`、`exit`、`auid`、`exe`）、`type=PATH`（被操作路径与 `nametype=CREATE/DELETE/NORMAL`）、`type=PROCTITLE`（完整命令行）。`auid=4294967295` 表示调用者非登录会话（`-1`），要结合 `exe`/`ppid` 判断。
- 常见规则方向：监视 `/etc/passwd`、`/etc/shadow`、`/etc/sudoers`、`/etc/cron*`、`/etc/ssh/sshd_config` 的写与属性变更；监视 `execve` 的特定路径（如 `/tmp` 下可执行文件）。与 [Linux审计规则与说明-Neo23x0](../审计日志/Linux审计规则与说明-Neo23x0/README.md) 对照。
- 与 [审计日志](../../检测响应/审计日志/README.md) 的检测规则配套：`ausearch` 字段可转成 Sigma 规则条件。

## 来源与许可

- 命令语法按 `man auditctl(8)` / `man ausearch(8)` 与 auditd 4.x（auditd 项目 GPL-2.0）核对；规则写入被内核拒绝的行为在隔离环境实测。
- 项目补写部分采用 MIT 许可。
