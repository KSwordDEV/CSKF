# net 与 net1 命令（R-WTOOL-08）

- 适用系统与版本：Windows 10/11（含 `net1` 变体）；实测 Windows 10 专业工作站版 10.0.19045。
- 前提：查看用户/组/共享一般需要管理员；`net session` 需管理员。
- 占位符：`<OUT>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run2.txt:106-221`。

## 账户与组

```powershell
net user
net user Administrator
net localgroup
net localgroup administrators
```

实测（`run2.txt:106-139`）：`net user` 列出 6 个本地账户；`net user Administrator` 输出 `Password last set 2026/6/10 9:38:50`、`Last logon 2026/12/21 22:10:26`、`Password required No`、`Account active Yes`；`net localgroup` 28 行别名；`net localgroup administrators` 仅 `Administrator`（`run2.txt:163-173`）。

## 共享、会话与时间

```powershell
net share
net session
net use
net time /domain
```

实测（`run2.txt:174-210`）：`net share` 列出 `C$``D$`~`G$`/`IPC$`/`ADMIN$`，另有 `speed`（`D:\temp`）；`net session` 返回 `System error 5 Access is denied`（非提权）；`net use` 无映射；`net time /domain` 报 `Could not find the domain controller for domain WORKGROUP`（无域环境）；`net1 user` 输出与 `net user` 一致（`run2.txt:211-221`）。

## 失败输出与下一分支

- `net session` 拒绝访问 → 确认是否管理员；普通用户看不到会话列表是正常现象。
- 域命令在 WORKGROUP 主机上失败是预期，不是错误；要查本地共享权限，用 `accesschk -h *` 或 `Get-SmbShare`。
- 想枚举远程已建立会话 → 非管理员受限，可在管理员会话重试。

## 对应检测观测

- 本地用户/组变更对应 4720/4726/4732 等事件；共享创建对应 5140/5142 或 SMB 客户端日志。
- `net user` 等命令行常出现在横向移动侦察里；结合进程创建日志（父进程、账户上下文）判断。

## 来源与许可

- Microsoft net 命令参考；本机实测 `run2.txt:106-221`。
- 项目自行补写，许可 MIT。
