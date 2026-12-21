# Meterpreter 基础命令（R-MSF-14）

- 适用系统与版本：Linux 目标；实测 Metasploit Framework 6.5.7-dev（Kali Rolling 2026.3）。
- 前提：已获得 Meterpreter 会话；非交互下用 `sessions -i <id> -C "<命令>"` 执行单条命令。
- 占位符：`<SESSION_ID>`。
- 证据状态：靶场实测（`work/redteam/lab-20261224/raw/run7.txt` 第 31–45、176–178、223、300–322 行）。

## 系统信息与身份

```bash
# sysinfo 看主机/系统/架构；getuid 看当前会话权限；pwd 看当前工作目录
sessions -i 1 -C "sysinfo"
sessions -i 1 -C "getuid"
sessions -i 1 -C "pwd"
```

实测输出：

```text
Computer     : WangWeiCM-Workspace.localdomain
OS           : Debian  (Linux 6.18.33.2-microsoft-standard-WSL2)
Architecture : x64
BuildTuple   : x86_64-linux-musl
Meterpreter  : x64/linux
```

```text
Server username: WangWei-CM
```

判读：`BuildTuple x86_64-linux-musl` 说明是静态 musl 构建的 Meterpreter；`getuid` 非 root 时后续需要提权或能做的动作受限。

## 文件操作

```bash
# ls 列目录；cat 读文件；pwd 定位
sessions -i 1 -C "ls /tmp"
sessions -i 1 -C "cat /etc/hostname"
```

实测输出：

```text
WangWeiCM-Workspace
```

判读：输出以追加方式回显，多命令读长文件时要按需截取；敏感路径可能因权限返回空或错误。

## 进程与网络

```bash
# ps 列出进程（PID/PPID/名称/架构/用户/路径）；ifconfig 看网络接口
sessions -i 1 -C "ps"
sessions -i 1 -C "ifconfig"
```

实测输出（节选）：

```text
 PID    PPID   Name              Arch    User        Path
 ...
```

```text
Name         : eth0
IPv4 Address : 172.27.105.129
IPv4 Netmask : 255.255.240.0
```

判读：`ps` 里找出高权限进程（root 运行、长期在线）是后续迁移的目标；`ifconfig` 给的是**从目标视角**的网段，内网横向以它为准而不是攻击方看到的地址。

## 失败输出与下一分支

- `The "getprivs" command is not supported by this Meterpreter type (x64/linux)`：Linux Meterpreter 不支持部分 Windows 专有命令，属预期，换 Linux 对应命令或 post 模块。
- 命令无输出：检查 `sessions -l` 会话是否还活着。

## 对应检测观测

- Meterpreter 的 `ps`/`ifconfig` 触发的是目标系统调用，无独立网络特征；其载荷本身见 [检测观测.md](../Shellcode命令卡/检测观测.md)。

## 来源与许可

- 实测来自 MSF 6.5.7-dev（BSD）。
