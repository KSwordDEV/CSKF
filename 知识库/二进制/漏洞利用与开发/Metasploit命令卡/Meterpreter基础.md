# Meterpreter 基础命令（R-MSF-14）

- 服务：Meterpreter 会话（Linux 目标） ｜ 端口：— ｜ 动作：查看会话身份、系统信息、文件、进程与网络接口 ｜ 工具：`msfconsole`（`sessions`、`sysinfo`、`getuid`、`pwd`、`ls`、`cat`、`ps`、`ifconfig`） ｜ 适用系统与版本：Linux 目标；Metasploit Framework 6.5.x（核对版本 6.5.7-dev） ｜ 前提：已获得 Meterpreter 会话；非交互下用 `sessions -i <SESSION_ID> -C "<命令>"` 执行单条命令 ｜ 占位符：`<SESSION_ID>` ｜ 证据状态：靶场实测

## 系统信息与身份

`sessions -i <SESSION_ID> -C "sysinfo"`
条件：已获得 Meterpreter 会话，想先确认目标主机、系统与架构时使用。
作用：`sysinfo` 输出 `Computer`、`OS`、`Architecture`、`BuildTuple`、`Meterpreter` 等字段。
`sessions -i <SESSION_ID> -C "getuid"`
条件：需要确认当前会话权限身份时使用；非 root 时后续需要提权或受限。
作用：`getuid` 返回 `Server username:` 后的当前会话用户。
`sessions -i <SESSION_ID> -C "pwd"`
条件：执行文件操作前定位会话当前目录。
作用：`pwd` 打印会话当前工作目录。

## 文件操作

`sessions -i <SESSION_ID> -C "ls /tmp"`
条件：需要查看目标目录内容时使用；路径按目标视角填写。
作用：`ls` 列出指定目录条目。
`sessions -i <SESSION_ID> -C "cat /etc/hostname"`
条件：读取目标上可读的文件；敏感路径可能因权限返回空或错误。
作用：`cat` 读取文件内容并回显到控制台。

## 进程与网络

`sessions -i <SESSION_ID> -C "ps"`
条件：需要找高权限或长期在线进程作为迁移候选时使用。
作用：`ps` 列出进程的 PID/PPID/名称/架构/用户/路径。
`sessions -i <SESSION_ID> -C "ifconfig"`
条件：需要从目标视角看网段与接口时使用。
作用：`ifconfig` 输出接口名、IPv4 地址与掩码。

## 预期输出与失败分支

- `sysinfo` 输出 `Computer`、`OS`、`Architecture`、`BuildTuple`、`Meterpreter` 五行；`BuildTuple` 为 `x86_64-linux-musl` 说明是静态 musl 构建的 Meterpreter。
- `getuid` 输出 `Server username:` 加当前用户；非 root 时后续需提权或动作受限。
- `ps` 表头为 `PID PPID Name Arch User Path`；从中找高权限（root 运行、长期在线）进程作为迁移目标。
- `ifconfig` 输出 `Name`、`IPv4 Address`、`IPv4 Netmask`；地址是**从目标视角**的网段，内网横向以它为准而不是攻击方看到的地址。
- `cat` 输出以追加方式回显，多命令读长文件时按需截取；敏感路径可能因权限返回空或错误。
- `The "getprivs" command is not supported by this Meterpreter type (x64/linux)`：Linux Meterpreter 不支持部分 Windows 专有命令，属预期，换 Linux 对应命令或 post 模块。
- 命令无输出：检查 `sessions -l` 会话是否还活着。

## 对应检测观测

- Meterpreter 的 `ps`/`ifconfig` 触发的是目标系统调用，无独立网络特征；其载荷本身见 [检测观测.md](../Shellcode命令卡/检测观测.md)。

## 来源与许可

- Metasploit Framework 6.5.x 靶场实测（核对版本 6.5.7-dev）；许可 BSD。
