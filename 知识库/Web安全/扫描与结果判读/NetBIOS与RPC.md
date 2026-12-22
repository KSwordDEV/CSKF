# NetBIOS 与 RPC 枚举（R-SCN-20）

- 服务：NetBIOS 名称服务与 SMB/RPC（SAMR、LSARPC、SRVSVC） ｜ 端口：137/udp、139/tcp、445/tcp ｜ 动作：枚举主机名、域用户、别名组、共享与服务端特权 ｜ 工具：`nbtscan`、`nmblookup`、`rpcclient`、`enum4linux`、`nxc` ｜ 适用系统与版本：Samba 4.x（核对 4.25.x）与 Windows SMB/RPC 服务；rpcclient（Samba 套件）、nbtscan、nmblookup、enum4linux 0.9.x、nxc（Kali Rolling） ｜ 前提：SMB 445 或 NetBIOS 137/139 可达；RPC 枚举需要空会话或有效凭据 ｜ 占位符：`<TARGET_IP>`、`<USER>`、`<PASS>` ｜ 证据状态：靶场实测

## NetBIOS 名称扫描

`nbtscan <TARGET_IP>`
条件：137/UDP 可达且目标启用 NetBIOS 名称服务时使用；先用它列出名称表，判断主机角色。
作用：向目标 137/UDP 查询 NetBIOS 名称表，输出 IP、NetBIOS 名、服务类型与 MAC 地址。
`nmblookup -A <TARGET_IP>`
条件：只查单个 IP 的 NetBIOS 名或核对 nbtscan 结果时使用。
作用：-A 按 IP 查询节点状态，列出该主机的 NetBIOS 名称与类型（如 `<00>` 工作站、`<20>` 文件服务）。

## RPC 基础信息与用户

`rpcclient -U '<USER>%<PASS>' <TARGET_IP> -c 'srvinfo'`
条件：445/tcp 可达并具备可用的 SMB 凭据（或允许空会话）时使用；先确认服务端平台与 OS 版本。
作用：-U 以 `用户%口令` 传入凭据，-c 执行单条 RPC 命令；srvinfo 返回平台 ID、OS 版本与服务器描述。
`rpcclient -U '<USER>%<PASS>' <TARGET_IP> -c 'enumdomusers'`
条件：需要列出本地/域用户及 RID 时使用；依赖 SAMR 管道权限。
作用：enumdomusers 经 SAMR 枚举账户，输出 `user:[<账户>] rid:[0x...]` 这类行。
`rpcclient -U '<USER>%<PASS>' <TARGET_IP> -c 'enumalsgroups builtin'`
条件：枚举内置别名组（如 Administrators、Backup Operators）时使用。
作用：enumalsgroups builtin 列出内置别名的成员关系；无输出表示目标没有可返回的内置别名，不等于权限不足。
`rpcclient -U '<USER>%<PASS>' <TARGET_IP> -c 'netshareenum'`
条件：需要列出共享名与磁盘路径时使用。
作用：netshareenum 经 SRVSVC 返回共享名、路径与说明。
`rpcclient -U '<USER>%<PASS>' <TARGET_IP> -c 'enumprivs'`
条件：拿到低权凭据后评估服务端特权（如备份、恢复类特权）时使用。
作用：enumprivs 列出当前账户可用的特权，用于规划凭据读取或提权路径。

## 组合工具

`enum4linux -U -S <TARGET_IP>`
条件：需要一次拿到用户清单与共享清单时使用；只开需要的项（`-a` 全量会显著增加请求与噪音）。
作用：-U 枚举用户（含 RID 区间），-S 枚举共享。
`nxc smb <TARGET_IP> -u <USER> -p <PASS> --users`
条件：已有凭据并希望同时获得 SMB 版本、签名与空会话状态时使用。
作用：nxc 的 smb 模块登录目标；--users 列出本地/域用户，输出含 `(signing:...)`、`(SMBv1:...)`、`(Null Auth:...)` 判定列。

## 预期输出与失败分支

- `srvinfo` 正常：输出含服务器描述、`platform_id` 与 `os version`（常见 `platform_id 500`）。
- `enumdomusers` 输出 `user:[<账户>] rid:[0x3e8]` 这类行（RID 为十六进制）；`enumalsgroups builtin` 无输出表示目标未建内置别名。
- `netshareenum` 输出 `netname:`、`path:`、`remark:` 字段；共享路径含内部目录结构时报告中按需脱敏。
- `enumprivs` 输出 `found N privileges` 及 `SeBackupPrivilege`、`SeRestorePrivilege` 等特权名。
- `enum4linux -U -S` 输出 `RID Range ...` 区间、`index: ... RID: ... Account: <账户>` 与共享清单；`nxc` 先打印一行 `SMB ... (name:...) (domain:...) (signing:...) (SMBv1:...) (Null Auth:...)`，再打印 `Enumerated N local users`。
- 137/UDP 未开放或服务端禁用 NetBIOS 时，`nbtscan` 与 `nmblookup -A` 均无输出；先确认 137/139 状态与 `disable netbios` 配置，再记为「无 NetBIOS」，不是主机不可达。
- `NT_STATUS_IO_TIMEOUT` / `NT_STATUS_ACCESS_DENIED`：检查 `ncalrpc dir` 与管道权限，或空会话被禁用，换有效凭据。
- `enumdomusers` 为空但 `srvinfo` 正常：用户/RID 枚举被限制（restrict anonymous），不是服务不可达。
- `enumalsgroups` 为空：域或服务端没有对应别名，不要写成「权限不足」。
- 中继线索：nxc 同时显示 `Null Auth:True` 且 `signing:False`（或签名非强制）才具备 NTLM 中继条件；`signing:True`（强制签名）时中继会被拒绝。
- 用户列表到手：转 [SMB枚举](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/SMB枚举.md) 看共享与凭据，随后按机制正文 [NTLM与认证中继](../../身份权限/凭据获取与身份攻击/NTLM与认证中继/README.md) 检查中继条件。

## 对应检测观测

- 对 `\pipe\samr`、`\pipe\lsarpc` 的连续 RPC 调用（`enumdomusers` 走 SAMR）。
- 事件 ID 4624 类型 3 的空会话登录（Windows 目标）或 Samba 审计日志中的 anonymous 连接。
- enum4linux/nxc 的默认 UA 与特征请求串（nxc 会发送自定义 UA）。

## 来源与许可

- 项目自行补写，MIT 许可；rpcclient（Samba 套件）、nbtscan、nmblookup、enum4linux 0.9.x、nxc 在 Kali Rolling 靶场实测（核对版本：Samba 4.25.x、enum4linux 0.9.1）。
- 工具许可按各自上游仓库（Samba、nbtscan、enum4linux、nxc 各自的开源许可）。
