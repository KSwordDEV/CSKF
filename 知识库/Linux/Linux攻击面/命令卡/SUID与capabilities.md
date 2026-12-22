# SUID/SGID 与 capabilities 核对（R-LNX2-03）

服务：Linux 文件权限与进程能力 ｜ 端口：— ｜ 动作：枚举 SUID/SGID 与文件 capabilities，核对能力位图与提权前提 ｜ 工具：`find`、`stat`、`getcap`、`setcap`、`getpcaps`、`capsh`、`setpriv`、`su`、`passwd` ｜ 适用系统与版本：Linux util-linux/iproute2/libcap；靶场实测 Kali Rolling 2026.3 ｜ 前提：只读枚举无需特权；验证 setcap 仅在自建测试副本上操作并及时清理 ｜ 占位符：`<BIN>`、`<PID>`、`<HEX_CAP>`、`<USER>` ｜ 证据状态：靶场实测

## 查找特殊权限文件

`find / -xdev -perm -4000 -type f 2>/dev/null | sort`
条件：枚举 SUID 文件时使用。
作用：-xdev 限制本地文件系统，-perm -4000 匹配 SUID。
`find / -xdev -perm -2000 -type f 2>/dev/null | sort`
条件：枚举 SGID 文件时使用。
作用：-perm -2000 匹配 SGID。
`stat -c "%A %a %U:%G %n" <BIN>`
条件：确认某个 SUID/SGID 文件的具体权限位与属主时使用。
作用：-c 指定格式：权限串、八进制、属主属组、路径。
`getcap -r / 2>/dev/null`
条件：递归查找带文件 capabilities 的程序时使用。
作用：-r 递归，输出文件及能力集合。

## 能力位图与进程状态

`capsh --print`
条件：查看当前进程的 Current/Bounding/Ambient 能力集合时使用。
作用：打印 caps 集合与 securebits。
`getpcaps <PID>`
条件：核对指定进程实际生效能力时使用。
作用：输出该进程的能力集合，空集合显示 `=`。
`capsh --decode=<HEX_CAP>`
条件：把 /proc 中的十六进制 CapEff 位图翻译成能力名时使用。
作用：--decode 按 capability 编号展开位图。
`grep -E "Cap|Seccomp" /proc/self/status`
条件：查看当前进程的 CapInh/CapPrm/CapEff/CapBnd/CapAmb 与 seccomp 状态时使用。
作用：直接读取进程状态中的能力与过滤字段。

## 文件能力验证（仅自建副本）

`setcap cap_net_raw+ep <BIN>`
条件：在自建测试副本上验证文件能力设定时使用。
作用：+ep 添加有效位与许可位；需要 CAP_SETFCAP，副本应可被目标用户执行。
`getcap <BIN>`
条件：确认能力是否写入文件扩展属性时使用。
作用：输出路径与能力集合，无能力时无输出。
`setcap -r <BIN>`
条件：清除测试副本上的文件能力时使用。
作用：-r 移除全部 capability 扩展属性。
`setpriv --dump`
条件：查看当前进程的 uid/euid、组与 no_new_privs 状态时使用。
作用：输出进程安全属性快照。
`su - <USER> -c "id; <BIN>"`
条件：以低权用户验证 SUID/能力程序实际身份变化时使用。
作用：先打印身份，再运行目标程序。
`passwd -S <USER>`
条件：核对账户口令状态字段时使用。
作用：-S 输出账户、状态码与口令期限字段。

## 预期输出与失败分支

- root 进程 `capsh --print` 常见 `Current: =ep`；低权用户通常为空集。
- 默认普通进程 CapEff 形如 `00000000a80425fb`（不含 SYS_ADMIN、SYS_PTRACE 等），解码需用 `capsh --decode`。
- `setcap` 无权限时输出 `Failed to set capabilities on file ...: Operation not permitted`。
- 交互式 `sudo -l`/`su` 无口令时分别输出 `sudo: a password is required` 与 `su: Authentication failure`，`rc=1`。
- 普通账户 `passwd -S` 输出 `<USER> P <日期> <min> <max> <warn> <inactive>`。

## 判读要点

- SUID/SGID 文件是否可利用要结合程序行为、调用参数与配置，可对照 GTFOBins 等公开清单逐项核对。
- capabilities 只授予具体能力，例如 `cap_net_raw`、`cap_dac_read_search`，不等同于完整 root。
- 能力位图需结合 Bounding set 与 no_new_privs 判读；容器内默认能力不同，见 [容器逃逸](容器逃逸.md)。

## 对应检测观测

- 提权链观察与命令审计见 [Linux 提权检测映射](../../Linux与内核攻防/Linux提权/检测映射.md)。
- 文件能力变更可作为持久化线索，见 [Linux 持久化全景检测映射](../../../检测响应/持久化与启动链/Linux持久化全景/检测映射.md)。

## 相关

- 上级索引：[命令卡 README](README.md)；同批：[本地枚举](本地枚举.md)、[内核提权核对](内核提权核对.md)。

## 来源与许可

库内出处：项目补写（MIT）；命令依据隔离靶场中对应发行版工具实测与 `man` 页整理。
