# Linux auditd 字段表

适用系统与版本：Linux 内核审计子系统（Linux 4.x–6.x）与用户态工具 `auditd`、`auditctl`、`ausearch`（audit-userspace 2.8–3.x 系列） ｜ 权限与前提：读取 `/var/log/audit/audit.log` 与运行 `auditctl`/`ausearch` 通常需 root（或 `CAP_AUDIT_CONTROL`/`CAP_AUDIT_READ` 能力，视内核与工具实现而定）；目标系统调用必须已有审计规则命中才会产生记录 ｜ 完整命令：`auditctl -s`（查 `enabled` 与 `lost`）、`auditctl -l`（列规则）、`ausearch -if <LOG_PATH> -ts <START> -te <END> -k <KEY>`、加 `-i` 解释枚举与十六进制 ｜ 预期输出或字段样例：`type=SYSCALL msg=audit(1700000000.123:456): arch=c000003e syscall=59 success=yes exit=0 ... pid=1234 ppid=1000 auid=1000 uid=0 comm="bash" exe="/usr/bin/bash"` ｜ 失败或空结果判据：`enabled=0` 未启用审计，`enabled=2` 为不可变模式；`lost` 增长表示内核 backlog 丢弃；未命中规则、时间戳单位错误或只搜当前 `audit.log` 漏掉轮转文件都会导致空结果 ｜ 对应事件与日志字段：以 `type` 区分记录类型（`SYSCALL`、`EXECVE`、`PATH`、`CWD`、`PROCTITLE`、`SOCKADDR` 等），同一事件靠 `msg=audit(epoch.msec:serial)` 的序列号归组；日志文件占位 `<LOG_PATH>` ｜ 来源与许可：Linux man-pages（`auditctl`、`ausearch`、`audit.rules`、系统调用 man）与 audit-userspace 项目文档，2026-12-24 取得，man-pages 按各页 GPL/自由文档许可；项目补写部分 MIT，详见文末 ｜ 证据状态：文档核对

## 适用系统与版本

- 组件：Linux Kernel Audit 子系统（内核产生审计记录并写入 netlink 队列）+ `auditd` 守护进程（从内核接收记录并写盘到 `log_file`，默认 `/var/log/audit/audit.log`）+ 客户端工具 `auditctl`、`ausearch`、`aureport`、`ausyscall`。
- 版本：audit-userspace 2.8.x–3.x 与主流发行版（RHEL/CentOS/Rocky/Alma 8–9、Debian 11–12、Ubuntu 20.04–24.04、openSUSE/SLES 15 等）内核 4.x–6.x。`ausearch --format json` 等输出格式选项在较新 audit 版本提供，老版本若不支持会报参数错误，需回退纯文本解析。
- 一条「auditd 事件」与一条「文本行」的区别：内核针对一次系统调用常一次写入多行记录（`SYSCALL` 一行、`EXECVE` 一行或多行、`CWD` 一行、`PATH` 多行、`PROCTITLE` 一行、`SOCKADDR` 一行），它们共享相同的 `type=...`（各自类型不同）和同一个 **`msg=audit(<epoch秒>.<毫秒>:<serial序列号>)`**。解析时必须按 `serial` 把多行合并成一个逻辑事件（若日志采集端按单行转发且乱序/丢弃，关联键就是 `<node>` 前缀 + `serial` + 时间戳）。

## 权限与前提

- 权限：非 root 用户直接 `ausearch` 常报 `You must be root to run this program` 或无法打开审计日志文件。远程日志平台抓取需确认 agent 以 root 运行并能读取 `log_file` 目录。
- 审计规则前提（规则未配置则不产生对应记录）：
  * 系统调用审计规则语法：`-a <list>,<action>`（或 `-A` 追加到列表尾）`-S <syscall1>[,<syscall2>]` `-F <field>=<value>` `-k <key>`。常用列表 `exit`（系统调用退出时记录）或 `entry`；常用 action `always`（记录）或 `never`（排除）。
  * 文件监控（watch）等价规则：`-w <PATH> -p <perms> -k <KEY>`，其中 `-p` 权限字母 `r`（open 读）、`w`（open 写/截断）、`x`（execve 执行）、`a`（属性变更，如 chmod/chown）。`-p x` 实际对应执行系统调用（`execve`/`execveat`），不是每次打开文件都记录。
  * `auditctl -R <RULE_FILE>` 批量加载规则文件（写操作，本卡仅说明语法不执行修改）；`-l` 只读列出已加载规则。注意持久化规则文件（`/etc/audit/rules.d/*.rules` 经 augenrules 编译到 `/etc/audit/audit.rules`）与当前内核已加载规则可能不一致——重启或规则重载后才同步，核查时以 `auditctl -l` 输出为准。
- 排除规则优先级陷阱：`-a never` 排除规则（如对某高噪声 `exe` 或 `uid` 的排除）命中后会直接抑制审计，即使后面还有 `always` 规则匹配，查询出现「部分路径/用户有记录、另一部分全空」时先检查 `auditctl -l` 里是否有 `-a never` 或 `-S ... -F exe=...` 的排除规则。
- 占位符：`<LOG_PATH>`（审计日志文件路径，默认 `/var/log/audit/audit.log`，以 `/etc/audit/auditd.conf` 中 `log_file` 为准）、`<KEY>`（规则 `-k` 键名）、`<TARGET_PID>`、`<USER>`、`<HOSTNAME>`、`<START_TIME>`、`<END_TIME>`、`<EVENT_ID>`（auditd 没有数字事件 ID，用 `type` 值与 `serial` 区分，下文对应表说明）。

## 完整命令

### 1. 只读检查内核审计状态与已加载规则

```bash
# 查看 enabled（0 关闭 / 1 启用 / 2 不可变模式，重启才能改规则）、lost（内核丢弃计数）、backlog 等
auditctl -s

# 列出当前内核中的全部审计规则（含 -S syscall、-F 过滤条件、-k key）
auditctl -l

# 查看 auditd 配置中的日志路径、max_log_file_action（轮转/保留策略）与 backlog 参数（不修改）
grep -E '^(log_file|log_group|max_log_file|num_logs|max_log_file_action|space_left_action|action_mail_acct|admin_space_left_action|backlog)' /etc/audit/auditd.conf

# 检查 auditd 进程与 systemd 单元状态（注意 auditd 常配置 RefuseManualStop=yes，systemctl 显示与进程需结合）
ps -eo pid,ppid,user,comm,args | grep -E '[a]uditd|[s]ystemd-journald'
```

参数就地说明：`auditctl -s` 的 `lost` 是**自开机累计**的内核审计丢弃消息数，非零表示历史上发生过丢弃（基线对比看增量，而不是看到非 0 就判定当前仍在丢）；`pid`/`ppid` 关系可发现异常替换的 `auditd` 进程。

### 2. 用 ausearch 从指定日志文件检索并解释字段

```bash
# -if 显式指定审计日志文件（避免默认文件列表漏掉自定义路径或轮转文件）
# -ts / -te 指定时间边界（格式如 "12/24/2026 08:00:00" 或 epoch 秒，按 man ausearch 支持格式）
# -i (--interpret) 把 arch/syscall/exit/uid/gid 和可打印的十六进制字符串转成可读值
# -k 按审计规则 key 过滤；也可换 -m execve 类消息类型（如 -m SYSCALL,EXECVE）
ausearch -if "<LOG_PATH>" -i -k "<KEY>" -ts "<START_TIME>" -te "<END_TIME>" --format text

# 按进程 PID 检索某时间窗内的全部审计记录（用于串联同一进程的所有系统调用记录）
ausearch -if "<LOG_PATH>" -i -p "<TARGET_PID>" -ts "<START_TIME>" -te "<END_TIME>"

# 把指定记录序列号（serial）附近的原始多行记录完整取出（-i 之前先保留 raw 便于核对原始十六进制）
ausearch -if "<LOG_PATH>" -a "<SERIAL>" --format raw
```

参数就地说明：`-a <SERIAL>` 按 `msg=audit(...:serial)` 的事件序列号过滤（注意 `ausearch -a` 参数是事件序列号而不是主机地址，跨重启序列号会重置，需配合 `-ts`/`-te` 或 `-c` 节点参数锁定时间范围）；`-p <PID>` 过滤系统调用 `pid` 字段；`--format raw` 输出未经解释的原始记录，`--format text` 为带 `type=` 的标准文本，支持 `--format json` 的版本可输出便于程序消费的格式（不同版本 JSON 结构以本机输出为准）。

### 3. 系统调用号速查与原始记录合并解析（Python3 标准库，只读本地导出副本）

```bash
# 把 syscall 数字转成名称（例如 59 -> execve；架构需匹配，ausyscall --help 查看用法）
ausyscall 59
ausyscall --dump | head -30

# 离线 Python 解析：按 msg=audit(epoch:serial) 归组多行记录并解码 PROCTITLE 与 SOCKADDR
python3 - <<'PY'
import re, collections, struct

path = "<LOG_PATH>"  # 替换为离线复制的 audit.log 副本路径
groups = collections.OrderedDict()
msg_re = re.compile(r"msg=audit\((\d+\.\d+):(\d+)\)")

with open(path, "r", encoding="utf-8", errors="replace") as f:
    for line in f:
        m = msg_re.search(line)
        if not m:
            continue  # 跳过非审计行或截断行
        key = (m.group(1), m.group(2))  # (epoch秒字符串, serial序列号)
        typ = line.split()[0].replace("type=", "")
        groups.setdefault(key, []).append((typ, line.strip()))

for (ts, serial), recs in list(groups.items())[:5]:
    types = [t for t, _ in recs]
    if "SYSCALL" in types and "EXECVE" in types:
        print(f"=== serial={serial} epoch={ts} types={types} ===")
        for t, text in recs:
            if t == "PROCTITLE" and "proctitle=" in text:
                # proctitle= 后若是 hex 字符串，解码后把 NUL(\x00) 替换为空格
                hexval = text.split("proctitle=", 1)[1].strip().strip('"')
                try:
                    decoded = bytes.fromhex(hexval).replace(b"\x00", b" ").decode("utf-8", "replace").strip()
                    print("  decoded PROCTITLE:", decoded)
                except ValueError:
                    print("  raw PROCTITLE:", hexval)
            elif t == "SOCKADDR" and "saddr=" in text:
                hexval = text.split("saddr=", 1)[1].strip().strip('"')
                raw = bytes.fromhex(hexval)
                # AF_INET(2) 时：前2字节 family(主机序/原生端序)，第3-4字节端口(网络大端)，第5-8字节 IPv4
                fam = int.from_bytes(raw[0:2], "little")
                if fam == 2 and len(raw) >= 8:
                    port = struct.unpack("!H", raw[2:4])[0]
                    ip = ".".join(str(b) for b in raw[4:8])
                    print(f"  decoded SOCKADDR IPv4: {ip}:{port}")
PY
```

参数就地说明：上面 Python 脚本只读取 `<LOG_PATH>` 文件，不联网、不改系统状态；`bytes.fromhex` 要求十六进制串长度为偶数且无空格，截断的记录会抛 `ValueError` 并被脚本捕获降级输出；`msg_re` 只抓 `epoch.msec:serial` 作为合并主键（若日志跨主机汇总，还需在外层把 `<HOSTNAME>` 或日志内 `<node>` 字段加入 key，避免不同主机相同 serial 串组）。

## 预期输出或字段样例

### 1. 多行审计事件合成样例（execve 场景）

下面是一段合成的 `execve` 审计记录组（时间戳、PID、哈希无关值均为示例，`192.0.2.x` 为文档网段）：

```text
type=SYSCALL msg=audit(1766599200.123:4567): arch=c000003e syscall=59 success=yes exit=0 a0=55f1c2a0b000 a1=7ffd9e000100 a2=7ffd9e000200 a3=0 items=1 ppid=1200 pid=3481 auid=1000 uid=0 gid=0 euid=0 suid=0 fsuid=0 egid=0 sgid=0 fsgid=0 tty=pts0 ses=3 comm="bash" exe="/usr/bin/bash" subj=unconfined key="exec_log"
type=EXECVE msg=audit(1766599200.123:4567): argc=3 a0="bash" a1="-c" a2="curl http://<TARGET_IP>/lab"
type=CWD msg=audit(1766599200.123:4567): cwd="/tmp"
type=PATH msg=audit(1766599200.123:4567): item=0 name="/usr/bin/bash" inode=131234 mode=0100755 ouid=0 ogid=0 dev=08:01 nametype=NORMAL OUID="root" OGID="root"
type=PROCTITLE msg=audit(1766599200.123:4567): proctitle=62617368002D63006375726C20687474703A2F2F...
```

加 `-i` 后 `ausearch` 会把 `arch=c000003e` 显示为 `arch=x86_64`、`syscall=59` 显示为 `syscall=execve`、`success=yes exit=0` 保持或解释返回码、`auid`/`uid` 若本地存在该用户会附加显示用户名（但括号里仍保留 UID 语义，写规则勿依赖 `-i` 的本地用户名解析——采集端 UID 在日志平台查不到远端本地用户库时仍是数字）。

### 2. 通用头部与 SYSCALL 记录字段

`msg=audit(...)` 之外，行首或尾部常见字段如下：

| 字段 | 含义与格式 | 解析与陷阱 |
| --- | --- | --- |
| `type` | 记录类型（`SYSCALL`、`EXECVE`、`PATH`、`CWD`、`PROCTITLE`、`SOCKADDR`、`USER_CMD`、`USER_ACCT`、`DAEMON_START` 等） | 一行只有一个 `type`；同一逻辑事件的各行 `type` 不同，靠 `msg` 的 serial 合并 |
| `msg=audit(epoch.msec:serial)` | 括号内冒号前是 UTC epoch 秒（带毫秒小数，如 `1766599200.123`），冒号后是内核为该事件分配的 64 位序列号 `serial` | **冒号前是秒不是毫秒**（`1766599200.123` 秒 = `1766599200123` 毫秒）；`serial` 在系统重启后重置，跨主机也不唯一，不能单独当全局 ID |
| `<node>`（可选，行首或 `msg` 附近） | 由 auditd `name_format` 配置写入的主机名/节点名前缀 | 集中采集多主机日志时务必保留此字段或 agent 主机名，否则无法区分不同主机的 `pid`/`serial` |
| `arch` | 系统调用 ABI 架构（十六进制值：x86_64 为 `0xC000003E` 常打印 `c000003e`，i386 为 `0x40000003` 打印 `40000003`，ARM64 常为 `c00000b7` 等） | `syscall` 号码按架构解释！x86_64 `59` = `execve`，而 i386（32 位兼容进程在 x86_64 内核上运行）的 `execve` 是 `11`、网络 `socketcall` 是 `102`（`connect` 是 socketcall 子功能 `a0` 区分子命令）——**写 syscall 数字白名单规则时最容易漏掉 32 位 ABI 或多架构**，优先写 `syscall=execve,execveat`（内核 `auditctl` 会自动按架构展开规则） |
| `syscall` | 系统调用号（十六进制或十进制打印形态由版本/工具决定，raw 常打印十进制数字如 `59`） | 用 `ausearch -i` 或 `ausyscall` 转名称；`execve`（59）、`execveat`（322）、`openat`（257）、`connect`（42，INET socket）、`setuid`（105）均为 **x86_64** 调用号，其他架构必须查对应表 |
| `success` | `yes` 或 `no`：系统调用是否成功返回（依据返回值符号判断） | `success=no` 时 `exit` 为负 errno（如 `-13` = `-EACCES` 权限拒绝，`-2` = `-ENOENT` 文件不存在）；监控「成功提权」要加 `success=yes` |
| `exit` | 系统调用返回值（十进制，含负数错误码） | 对 `openat` 成功时 `exit` 是新文件描述符 fd 号（如 `3`、`5`），不是「退出码 3」；对 `execve` 成功不返回原程序，故成功时 `exit=0` |
| `a0`–`a5` | 系统调用的 6 个寄存器参数原始值（十六进制字符串，指针或整数） | `execve`/`openat` 的 `a0` 是**路径指针地址**（十六进制虚拟地址，不是文件路径字符串！文件路径要看 `PATH` 记录或 `EXECVE` 的 `a0`）；`setuid` 的 `a0` 是目标 UID 数值的十六进制（如 `a0=0` 即 `setuid(0)`）；`connect` 的 `a1` 指向 `SOCKADDR` 记录给出的地址结构 |
| `pid` / `ppid` | 调用进程 PID 与父进程 PID（十进制） | 进程退出后 PID 可复用，跨长窗口关联需结合时间、`ppid`、`comm`/`exe` |
| `auid` | 登录时由 PAM 审计模块（`pam_loginuid`）设置的 **Audit UID（初始登录用户 ID）**，跨 `su`/`sudo`/`setuid` 保持不变 | **审计归因最重要的字段**：例如用户 `auid=1000` 执行 `sudo` 后 `uid=0`，`auid` 仍是 `1000`，能追到自然人；未设置时为 `4294967295`（即 `-1` 的无符号 32 位值，`ausearch -i` 显示 `(unset)` 或 `4294967295`），常见于开机自启服务或 systemd 非 PAM 会话，不要一律当成恶意隐藏身份 |
| `uid` / `euid` / `suid` / `fsuid` | 调用时真实 UID / 有效 UID / 保存 UID / 文件系统 UID（十进制） | 提权/降权判断：如 `auid=1000` 但 `euid=0` 表示有效权限为 root；`uid` 与 `euid` 不等常见于 SUID 程序（如 `sudo`/`passwd`）或显式 setuid 程序 |
| `gid` / `egid` / `sgid` / `fsgid` | 对应 GID 组标识（十进制） | 与 uid 组合同理 |
| `tty` | 控制终端名（如 `pts0`、`tty1`，无控制终端常为 `(none)`） | 后台守护进程或无 tty 反弹 shell 常为 `(none)`；有 `pts0` 说明有交互会话上下文 |
| `ses` | 登录会话 ID（PAM 审计会话编号，十进制） | 未设置常为 `4294967295`；结合 `auid` 与 `ses` 可关联同一 SSH 登录会话里的所有命令 |
| `comm` | 进程命令名（内核 `task->comm`，通常最长 15 字符） | 可被进程自己调用 `prctl(PR_SET_NAME)` 篡改！且不含参数；若含特殊字符可能以十六进制引号串给出。溯源不要只信 `comm` |
| `exe` | 进程可执行文件绝对路径 | 文件执行后删除时路径尾部可能带 `(deleted)` 标记（删除文件后运行内存驻留特征）；含特殊字符时内核以十六进制字符串编码（不以引号包裹或 hex 形态） |
| `subj` | 强制访问控制安全上下文（SELinux 上下文如 `system_u:system_r:sshd_t:s0`，或 AppArmor 标签） | 判断 MAC 约束上下文是否被切换（如高权限域执行未授权动作） |
| `key` | 触发本条记录的审计规则 `-k` 键名（字符串，引号包裹） | 多条件规则中 `key` 可能只显示其中一个匹配的 key；未配 `-k` 时无此字段或为 `-` |

### 3. `execve` 相关记录（EXECVE / CWD / PROCTITLE）

| 记录 `type` | 关键字段 | 含义与解析要点 |
| --- | --- | --- |
| `EXECVE` | `argc`（命令行参数个数，整数）、`a0`、`a1`、…、`aN`（第 0 到第 N 个参数值，索引从 0 开始，`a0` 通常是程序名，`a1` 起是参数） | 参数值若含空格、引号或非 ASCII 字符，内核用**十六进制字符串**（无引号或带引号纯 hex 形态，如 `a1=2D632...`）表示以防引号截断歧义——看到纯十六进制值时用 `ausearch -i` 或 `bytes.fromhex` 解码。**参数截断/丢失**：内核审计对参数总长度和单个参数长度有限制（长参数会被截断，超出支持数量的参数可能只记录部分并在 `argc` 与实收参数数间体现差异）；完整原始 argv 也常可从 `PROCTITLE` 补充。注意：这里的键是 `a0..aN`，而 `SYSCALL` 里也有 `a0..a5`——**把两类记录合并进同一个 dict 时 `EXECVE` 的 `a0` 会覆盖 `SYSCALL` 的 `a0` 指针地址**！写解析器必须按 `type` 分命名空间存放。 |
| `CWD` | `cwd`（系统调用发生时进程的当前工作目录绝对路径） | 解析 `PATH` 记录里的相对路径 `name`（如 `name="config.txt"`）时必须拼上 `cwd`（`/dir/` + `name`），否则无法知道操作的是哪个目录下的文件。 |
| `PROCTITLE` | `proctitle`（完整 argv 的 hex 编码，参数之间以 `\x00` 分隔） | 解码：`bytes.fromhex(proctitle).replace(b"\x00", b" ")`。很多环境设置了审计 `proctitle` 或没有 `EXECVE` 完整参数时，这是还原带空格完整参数的重要手段；含不可见字节时打印安全处理。 |

### 4. `openat` 与文件访问相关记录（PATH）

| 字段 | 含义与格式 | 解析与陷阱 |
| --- | --- | --- |
| `items`（在 `SYSCALL` 行） | 本次系统调用涉及的文件路径对象个数（如 `openat` 通常为 `1`，`rename`/`link`/`execve` 等涉及多个路径或目标项时数量更多） | `PATH` 记录行数与 `items` 对应（`item=0` 到 `item=items-1`） |
| `item`（在 `PATH` 行） | 该 PATH 记录的序号（从 `0` 开始） | 多路径操作中区分源路径与目标路径（如 `renameat` 第 0 项源、第 1 项目标） |
| `name` | 文件路径或文件名参数（引号包裹） | **可能是相对路径**（如 `"passwd"` 或 `"./a.txt"`）或绝对路径（如 `"/etc/passwd"`）；当系统调用通过已打开目录 fd（`openat` 的 dirfd）解析且非 AT_FDCWD 时，`cwd` 拼接结果也不总是真实绝对路径——以 `/` 开头的 `name` 才是绝对路径；个别场景 `name="(null)"` 或省略 |
| `inode` | 文件的 inode 号，**auditd 原始输出通常以八进制字符串打印**（如 `inode=131234`） | 经典坑：把 `131234` 当十进制去和 `stat` 的 inode 对比会不一致！核对时用八进制转换（Python `int(val, 8)`，或在 `ausearch -i` 下查看） |
| `mode` | 文件模式/权限位（八进制字符串，如 `0100755`：前导 `0100000` 表示普通文件 `S_IFREG`，`0755` 是权限位；目录为 `040xxx`） | 以 `0o` 八进制规则解释（`int(mode, 8)`），不要当十进制文件权限数字直接比较 |
| `ouid` / `ogid`（大写别名 `OUID`/`OGID` 解释值） | 文件属主 UID/GID（`ouid` 为数字字符串；`-i` 后带 `OUID="root"` 用户名解释字段） | 区分文件属主 `ouid` 与操作者 `uid`/`auid` |
| `dev` / `rdev` | `dev` 为文件所在设备号（主:次，如 `08:01`），`rdev` 为特殊设备文件的设备号（普通文件常 `-`） | `dev` 辅助区分容器 overlayfs 与宿主机文件路径来源 |
| `nametype` | 审计对该路径项的操作分类：`NORMAL`（已存在对象被访问）、`CREATE`（本次创建）、`DELETE`（本次删除/解链） | 例如监控「创建 SSH key 文件」时可用 `nametype="CREATE"` 结合 `openat`/`O_CREAT` 语义减少纯读取噪声（注意 `openat` 成功打开写入后 `nametype` 是否为 `CREATE` 依内核判定对象是否新建，以实际记录为准） |

### 5. `connect`（网络外联）相关字段与 `setuid` 提权字段

| 场景 | 所在记录类型与字段 | 说明与解析要点 |
| --- | --- | --- |
| `connect`（连接套接字，syscall `42` on x86_64） | `SYSCALL`：`syscall=42`、`success=yes/no`、`a0`=套接字 fd 号（十六进制）、`a2`=地址结构长度（十六进制，如 `0x10` IPv4）；`SOCKADDR`：`saddr`（`sockaddr` 结构体的十六进制字节串） | `SOCKADDR` 的 `saddr` 解码（AF_INET，family 首两字节小端 `0200`）：第 3–4 字节是**网络字节序（大端）端口**，第 5–8 字节是 4 个 IPv4 字节。例如 `saddr=02001F90C0000205...`：`family=0x0002`、`port=0x1F90=8080`、IPv4 `C0 00 02 05` = `192.0.2.5`。AF_INET6（`0A00` 开头，小端 family 10）则第 3–4 字节端口、第 9–24 字节 IPv6 地址；AF_UNIX（`0100`）第 3 字节起为 socket 路径字符串。 |
| `connect` 的审计规则前提 | 规则示例语义：`-a always,exit -F arch=b64 -S connect -F a0!=...`（实际常按 `a2`/`saddr` 不可直接过滤而全量记录后解析，或用 `socket`/`connect` 规则过滤本地套接字噪声） | 直接记录全部 `connect` 会包含大量本地 Unix socket、127.0.0.1 回环连接与 DNS 套接字，必须结合 `SOCKADDR` family（只保留 AF_INET/AF_INET6）和目的 IP 过滤回环地址，否则日志量爆炸。 |
| `setuid`（提权/降权切换用户，x86_64 syscall `105`；相关还有 `setreuid` 113、`setresuid` 117） | `SYSCALL`：`syscall=105`、`a0`（目标 UID 的十六进制，如 `0x0` 即请求切到 root）、`success=yes/no`、`exit`、`uid`/`euid`（**调用前**的旧有效身份）、`auid`（初始登录身份） | 判断提权成功：`success=yes` 且目标 `a0` 为 `0`（root）且调用前 `uid`/`euid` 非 0；正常 `sudo`（执行前 `sudo` 进程本身是 SUID root）也会触发 `setuid` 记录，所以需配合 `exe`（`/usr/bin/sudo` 等白名单）或 `auid` 与 `uid` 突变模式筛出非预期 `setuid(0)`（如被利用的 SUID 二进制或内核提权 EXP 直接调用 `setuid(0)`，常表现为 `comm`/`exe` 不是 `sudo`/`su`/`login` 却 `success=yes`）。 |

## 失败或空结果判据

- `ausearch` 报权限错误或打不开文件：非 root 运行，或 `auditd.conf` 的 `log_file`/`log_group` 权限不允许当前用户读取。切到授权 root shell 或用 `-if` 指向已授权导出的日志副本 `<LOG_PATH>`。
- `ausearch` 0 结果，但日志文件存在且很大：最常见是**搜索了错的文件**或**时间格式/时区错位**。
  * 默认情况下 `ausearch` 只搜索 auditd 配置的 `log_file`（默认 `/var/log/audit/audit.log`）相关文件，不自动遍历你放在别的目录的副本——离线副本必须加 `-if <LOG_PATH>`。
  * `-ts`/`-te` 不带时间或格式不符时默认窗口行为依版本（如默认当天/最近一段或报错）；`msg=audit(epoch.msec:serial)` 的 epoch 是 **UTC** epoch（epoch 本身无时不区概念，绝对时刻固定），但 `-ts 12/24/2026 08:00:00` 是按**本机本地时区**解释这个墙钟时间！若主机 TZ 是 UTC 而事发时间按北京时间 08:00 查，窗口会偏 8 小时。用 `date -u` 核对当前系统时区，或直接用 epoch 秒作为起止参数（支持的版本可用 `ausearch -ts <epoch_sec>`，不支持该语法的版本先换算成本地时间字符串）。
- 所有命令都没有审计记录（连登录 `USER_ACCT` 都没有）：
  1. `auditctl -s` 中 `enabled=0`：内核审计被关闭（如启动参数 `audit=0` 或显式停用）。
  2. `auditctl -l` 为空：没有任何 `-S` 或 `-w` 规则，只有默认系统审计事件（登录、AVC SELinux 等）记录，普通 `execve`/`openat`/`connect`/`setuid` **没有规则就不会产生 SYSCALL 记录**。这是「未发生」判据里最关键的反例：没记录是因为没配采集规则，不是没执行命令。
- 有零星记录但量明显偏少、`auditctl -s` 的 `lost` 持续增长：内核审计 backlog 溢出丢弃（高并发 `execve`/fork 风暴、审计写盘慢、`backlog_limit` 太小或 `backlog_wait_time` 导致进程阻塞后丢弃）。此时**事件缺失不可用作排除攻击的证据**，需记录丢失窗口并扩充 backlog/调整规则降噪。
- `enabled=2`：不可变模式（immutable mode，`auditctl -e 2` 设置，常用于防攻击者关闭审计）。此时改规则返回 `-EPERM` 或报错，**只能重启生效**；如果攻击前管理员已设 `enabled=2`，攻击者无法动态加载 `never` 排除规则，但若系统原本就没配 execve 规则，`enabled=2` 同样只保护空规则集。
- 磁盘满导致 auditd 停止写日志：检查 `auditd.conf` 的 `space_left_action` / `admin_space_left_action`（可配置为 `suspend`、`single`、`halt` 等）。`df -h /var/log/audit` 看空间；`max_log_file_action` 若为 `ignore` 或轮转数 `num_logs` 太小，事发日志可能已被新日志循环覆盖（看现存最旧文件的第一行时间戳）。
- `auditd` 日志被写入 `journald` 而非文件（部分 systemd 发行版配置）：若 `auditd` 未独立落盘或有人改用 `audisp-syslog`/`systemd` 转发，日志可能在 `journalctl _TRANSPORT=audit` 或 `journalctl -k` 相关条目中；检查 `ps` 是否有 `audisp` 插件及 `/etc/audit/plugins.d/` 配置（只读 `cat`）。

## 对应事件与日志字段

Linux auditd 不使用 Windows 那样的数字 `<EVENT_ID>` 概念；在日志映射、SIEM 字段或 Sigma 规则中对应的字段体系如下：

| 逻辑概念 | auditd 原始/解析字段 | 对应 SIEM / ECS 常见映射（供参考，以管道配置为准） |
| --- | --- | --- |
| 事件类别标识（替代 `<EVENT_ID>`） | `type`（`SYSCALL`、`EXECVE`、`PATH`、`SOCKADDR` 等）+ `syscall`（解释后名称如 `execve`、`openat`、`connect`、`setuid`，或原始 syscall 号） | `event.dataset`（如 `auditd.log`）、`event.action`（或规则中 `type`/`syscall`）、`event.code`（部分映射用 syscall 号或 message type 名，以管道为准） |
| 事件发生时间 | `msg=audit(<epoch秒>.<毫秒小数>:<serial>)` 中 `epoch秒`（UTC 绝对时间） | `@timestamp` / `event.created`（由管道转成 ISO 8601 UTC） |
| 事件唯一键（单机单次启动内） | `serial`（`msg` 冒号后整数）+ `epoch` + 节点名 `<node>`/主机名 | 关联键 `(host.name, serial, event_time_window)` |
| 主机标识 | 行首 `<node>`（取决于 `auditd.conf` `name_format`/`name`）或采集 agent 附加 `host.name`/`Computer` | `host.name` / `host.hostname` |
| 原始登录身份 / 当前身份 | `auid`（`4294967295` 未设置）/ `uid`、`euid` | `user.id`（常映射 `auid` 或 `uid`，务必看管道约定！）与 `process.user.id` / `user.effective.id`；保留 `auditd` 原始 `auid`/`uid` 字段最稳妥 |
| 进程与命令行 | `pid`、`ppid`、`exe`、`comm`、`subj`；参数来自 `EXECVE` 的 `argc`+`a0..aN` 或 `PROCTITLE` 解码 | `process.pid`、`process.parent.pid`、`process.executable`（`exe`）、`process.name`（`comm`）、`process.command_line`（由 `EXECVE`/`PROCTITLE` 拼接） |
| 文件路径 | `PATH.name` + `CWD.cwd`（相对路径需拼 CWD）、`PATH.nametype`、`PATH.inode` | `file.path` / `file.name` / `file.inode`（注意 inode 八进制） |
| 网络目的地址与端口 | `SOCKADDR.saddr` 解码出的 IPv4/IPv6 与端口（family 判断） | `destination.ip` / `destination.port` |
| 调用结果 | `success`（`yes`/`no`）与 `exit`（负数 errno 或返回值） | `event.outcome`（常映射 `success` → `success`/`failure`）与错误码字段 |

库内相关卡片：[Linux auditd 操作命令卡](../../../Linux/操作命令卡/auditd.md)（检查与检索命令用法）与 [跨源时间与主体对齐](跨源对齐.md)（PID/auid/epoch 与其他日志关联陷阱）。

## 证据状态

文档核对：字段名、syscall 号（x86_64：execve 59、connect 42、openat 257、setuid 105）、`SOCKADDR`/`PROCTITLE` 编码格式依据 Linux man-pages、内核审计 ABI 与 audit-userspace 工具文档整理；未在靶场 Linux 主机加载规则触发实测，合成日志中的十六进制地址、inode 与时间仅为格式示例。

## 来源与许可

- 来源：Linux man-pages 项目（Michael Kerrisk 及贡献者），`auditctl(8)`、`ausearch(8)`、`audit.rules(7)`、`auditd.conf(5)`：`https://man7.org/linux/man-pages/man8/auditctl.8.html`、`https://man7.org/linux/man-pages/man8/ausearch.8.html`、`https://man7.org/linux/man-pages/man7/audit.rules.7.html`；版本随发行版 audit 2.8–3.x；取得时间 2026-12-24；许可：各 man 页标注的 GPL-2.0+ 或自由文档许可（以页面头部说明为准）；适用条件：具体输出格式与 `--format` 支持以目标机 `man` 与 `--help` 为准。
- 来源：Linux man-pages 系统调用页（`execve(2)`、`openat(2)`、`connect(2)`、`setuid(2)`）：`https://man7.org/linux/man-pages/man2/execve.2.html`、`https://man7.org/linux/man-pages/man2/openat.2.html`、`https://man7.org/linux/man-pages/man2/connect.2.html`、`https://man7.org/linux/man-pages/man2/setuid.2.html`；取得时间 2026-12-24；许可：各页标注的版权与自由文档许可；适用条件：系统调用号随 CPU 架构（x86_64 与 i386/ARM64 不同）变化。
- 来源：Linux Audit 官方文档与源码（Linux Audit Project / Red Hat 等贡献者），`https://github.com/linux-audit/audit-userspace`；版本 audit-userspace 2.8–3.x；取得时间 2026-12-24；许可：GPL-2.0+（具体文件见仓库 LICENSE/COPYING）；适用条件：内核版本决定部分审计字段（如 `subj`、新 syscall）是否输出。
- 本文表格、判据与只读解析脚本为本项目补写（原创部分 MIT，参见 [本项目自写片段说明](../../../参考资料/来源说明/本项目自写片段.md)）。
