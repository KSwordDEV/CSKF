# auditd 规则与查询（R-LDIAG-07）

- 适用系统与版本：Linux auditd 4.2.1；在 Kali GNU/Linux Rolling 2026.3（WSL2）验证了命令存在与内核限制，规则语法按 `man auditctl(8)` / `man ausearch(8)` 核对。
- 前提：规则增删改需要 root 且内核启用 audit 子系统（`CONFIG_AUDIT`）；WSL2 内核未提供可写审计接口，`auditctl` 调用被拒。
- 占位符：`<PATH>`、`<KEY>`、`<MESSAGE_TYPE>`。
- 证据状态：WSL 限制为靶场实测（`work/redteam/lab-20261225/raw/run5.txt` 第 1–56 行、`raw/run11.txt` 第 27–50 行）；规则语法与查询字段为文档核对。

## 查看审计状态与版本

```bash
# -s 打印 enabled/pid/backlog/丢失计数等内核状态；-v 版本
auditctl -s
auditctl -v
```

实测（WSL2，即便 root）：

```text
=== whoami
root
=== auditctl_status
There was an error while processing parameters
auditctl version 4.2.1
```

并在内核日志/系统调用层表现为 `Error sending add rule data request (Operation not permitted)`、`rc=255`，`/var/log/audit/` 目录为空；`/proc/self/audit*` 不存在。这是 WSL2 内核限制，不是规则写错。

## 添加文件监视规则（在真机/虚拟机 Linux 上）

```bash
# -w 监视路径；-p wa 在写入(w)与属性变更(a)时记录；-k 打标签便于后续搜索
auditctl -w <PATH> -p wa -k ldiag_key
# 查看当前规则列表
auditctl -l | tail -5
# 触发一次修改（在另一个终端）
echo "ldiag-write" > <PATH>
# 删除规则：同字段用 -W 撤销（-p 与 -k 必须与添加时一致）
auditctl -W <PATH> -p wa -k ldiag_key
```

`-p` 也可取 `r`（读）、`x`（执行）；对可执行文件用 `-p x`。规则也可写入 `/etc/audit/rules.d/audit.rules` 持久化（实测安装包自带该文件与 `/etc/audit/auditd.conf`）。

## 查询与汇总

```bash
# -k 按 key 搜索；-i 把 uid/auid/syscall 解析成可读文本
ausearch -k <KEY> -i
# 按消息类型搜索（例如 AVC 或 USER_LOGIN）
ausearch -m <MESSAGE_TYPE> -i
# 按时间范围（start 与 end 均需给出，日期或 now）
ausearch -k <KEY> -ts today -te now
# -k 生成 key 命中报表；--summary 输出各类型计数总览
aureport -k -i
aureport --summary
```

实测（WSL 无事件）输出 `<no matches>`；`aureport` 报表头：

```text
Key Report
===============================================
# date time key success exe auid event
===============================================
<no events of interest were found>
```

## 失败输出与下一分支

- `Error sending add rule data request (Operation not permitted)`：内核拒绝（WSL2、或 SELinux/能力受限容器）；换真机/完整 Linux 虚拟机，或改用 eBPF（见 [bpftrace观测](../bpftrace观测/README.md)）。
- `ausearch: <no matches>`：规则未命中。先 `auditctl -l` 确认规则在，再看 `ausearch -m` 是否有任意事件（确认审计服务在写 `/var/log/audit/audit.log`，且 `auditd.conf` 里 `log_format` 不是 RAW 以外的误解）。
- `Error sending delete rule data request`：删除时字段与添加时不完全一致（路径、权限位、key 任一不同都删不掉）。
- `aureport` 时间范围显示 1969：系统时钟未同步或审计日志为空，先 `timedatectl` 查时间。

## 对应检测观测

- auditd 事件的关键字段：`type=SYSCALL`（`syscall`、`success`、`exit`、`auid`、`exe`）、`type=PATH`（被操作路径与 `nametype=CREATE/DELETE/NORMAL`）、`type=PROCTITLE`（完整命令行）。`auid=4294967295` 表示调用者非登录会话（`-1`），要结合 `exe`/`ppid` 判断。
- 常见规则方向：监视 `/etc/passwd`、`/etc/shadow`、`/etc/sudoers`、`/etc/cron*`、`/etc/ssh/sshd_config` 的写与属性变更；监视 `execve` 的特定路径（如 `/tmp` 下可执行文件）。与 [Linux审计规则与说明-Neo23x0](../审计日志/Linux审计规则与说明-Neo23x0/README.md) 对照。
- 与 [审计日志](../../检测响应/审计日志/README.md) 的检测规则配套：`ausearch` 字段可转成 Sigma 规则条件。

## 来源与许可

- 命令语法按 `man auditctl(8)` / `man ausearch(8)`（auditd 项目 GPL-2.0，实测 man 页可用）；WSL 限制部分为靶场实测。
- 靶场配置与原始输出在 `work/redteam/lab-20261225/`（本地，被 `.gitignore` 忽略）。
