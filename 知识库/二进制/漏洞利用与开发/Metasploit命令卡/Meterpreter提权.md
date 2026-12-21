# Meterpreter 提权入口（R-MSF-16）

- 适用系统与版本：Linux 目标；实测 Metasploit Framework 6.5.7-dev。
- 前提：Meterpreter 会话；先 `getuid` 确认当前权限。
- 占位符：`<SESSION_ID>`。
- 证据状态：靶场实测（`work/redteam/lab-20261224/raw/run7.txt` 第 38–40、326–328 行）；getsystem 属文档核对（Linux 目标不支持）。

## 查看当前权限上下文

```bash
# getuid 返回当前会话用户；非 root 时大部分系统级动作不可行
sessions -i 1 -C "getuid"
# getprivs 在 Windows Meterpreter 上列出令牌特权；Linux 版不支持
sessions -i 1 -C "getprivs"
```

实测输出：

```text
Server username: WangWei-CM
```

```text
[-] The "getprivs" command is not supported by this Meterpreter type (x64/linux)
```

判读：Linux Meterpreter 没有 `getprivs`/`getsystem` 这类 Windows 令牌模型命令；是否处于 sudo 组要看会话内 `id` 输出（`groups=1000(WangWei-CM),...,27(sudo),...`）。

## Linux 的提权思路（文档核对）

```bash
# 先枚举本机可提权面：sudo 规则、SUID、cron、可写服务配置；确认后选已知本地提权路径
sessions -i 1 -C "shell"
# 在 shell 里（或直接命令）执行枚举
# id; sudo -l 2>&1 | head; find / -perm -4000 -type f 2>/dev/null | head
```

判读：本地提权需逐项核实版本与配置（如内核 CVE、sudo 版本、SUID 程序），不能仅凭“在 sudo 组/有 SUID 文件”下结论；授权范围内实测。

## Windows 的 getsystem（文档核对）

```bash
# Windows Meterpreter 下先看 getsystem 的可选技术，再尝试
sessions -i 1 -C "getsystem -h"
sessions -i 1 -C "getsystem"
```

判读：`getsystem` 只在 Windows 目标有效，基于令牌复制/命名管道等；提升失败会回显原因（如已最高权限、服务创建被拒），失败不等于失败模块可无条件换用，需要看日志。

## 失败输出与下一分支

- `not supported by this Meterpreter type`：Linux 版无该命令，转用 shell 内枚举命令。
- 权限未提升但会话仍在：保留现有会话，按枚举结果评估具体路径（sudo -l / SUID / 内核版本）。

## 对应检测观测

- Windows 侧：令牌操纵/特权提升方式的 4672、4624（特殊特权）事件；Linux 侧：sudo 日志、SUID 执行与内核痕迹。

## 来源与许可

- 实测来自 MSF 6.5.7-dev（BSD）；`getsystem` 说明来自 Metasploit 文档。
