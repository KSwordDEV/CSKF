# NetBIOS 与 RPC 枚举（R-SCN-20）

- 适用系统与版本：实测 rpcclient（Samba 4.25.1）、nbtscan、nmblookup、enum4linux 0.9.1、nxc（Kali Rolling 2026.3，WSL2）。
- 前提：SMB 445 或 NetBIOS 137/139 可达；RPC 枚举需要空会话或有效凭据。
- 占位符：`<TARGET_IP>`、`<USER>`、`<PASSWORD>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run2.txt` 第 152–219 行；完整 SMB 侧见 [SMB枚举](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/SMB枚举.md)）。

靶场：Samba `127.0.0.1:445`，workgroup `LAB`，`disable netbios = yes`，共享 `public`/`finance`/`IPC$`。

## NetBIOS 名称扫描

```bash
# nbtscan 查 NetBIOS 名称表（137/UDP）
nbtscan <TARGET_IP>
# nmblookup -A 查单个 IP 的 NetBIOS 名
nmblookup -A <TARGET_IP>
```

实测（`run2.txt` 第 212–219 行）：两者都无输出。原因是靶场关闭了 NetBIOS（`disable netbios = yes`，并设置 `interfaces 127.0.0.1`），并非主机不可达。判读：先确认 137/139 是否开放或服务端是否禁用，再判断为「无 NetBIOS」。

## RPC 基础信息与用户

```bash
# 服务端信息：平台、OS 版本
rpcclient -U '<USER>%<PASSWORD>' <TARGET_IP> -c 'srvinfo'
# 域用户枚举
rpcclient -U '<USER>%<PASSWORD>' <TARGET_IP> -c 'enumdomusers'
# 别名组（内置组）枚举
rpcclient -U '<USER>%<PASSWORD>' <TARGET_IP> -c 'enumalsgroups builtin'
# 共享及路径
rpcclient -U '<USER>%<PASSWORD>' <TARGET_IP> -c 'netshareenum'
# 服务端特权
rpcclient -U '<USER>%<PASSWORD>' <TARGET_IP> -c 'enumprivs'
```

实测（`run2.txt` 第 164–198 行）：

- `srvinfo`：`LABSMB Wk Sv PrQ Unx NT SNT Lab SMB Server`，`platform_id 500`，`os version 6.1`。
- `enumdomusers`：`user:[alice] rid:[0x3e8]`、`user:[bob] rid:[0x3e9]`。
- `enumalsgroups builtin` 无输出（Samba 靶场未建内置别名）。
- `netshareenum`：`public` 与 `finance`，路径 `C:\tmp\lab2\smb\...`。
- `enumprivs`：`found 9 privileges`，含 `SeBackupPrivilege`、`SeRestorePrivilege` 等。

## 组合工具

```bash
# enum4linux 只跑用户与共享枚举
enum4linux -U -S <TARGET_IP>
# nxc 列出用户、SMV 版本与签名情况
nxc smb <TARGET_IP> -u <USER> -p <PASSWORD> --users
```

实测（`run2.txt` 第 152–162、200–210 行）：enum4linux 输出 `RID Range 500-550,1000-1050`、`index: 0x1 RID: 0x3e8 Account: alice`、`user:[alice] rid:[0x3e8]`、共享 `public`/`finance`/`IPC$`；nxc 一行 `[*] Unix - Samba (name:LABSMB) (domain:localdomain) (signing:True) (SMBv1:None) (Null Auth:True)` 加 `[*] Enumerated 2 local users: LABSMB`。

## 判读与失败分支

- `NT_STATUS_IO_TIMEOUT` / `NT_STATUS_ACCESS_DENIED`：检查 Samba 的 `ncalrpc dir` 与管道权限；或空会话被禁用，换有效凭据。
- `enumdomusers` 返回空但 `srvinfo` 正常：RID 枚举被限制（restrict anonymous），不是服务不可达。
- `enumalsgroups` 空：域或服务端没有对应别名；不要写成「权限不足」。
- 用户列表到手：转 [SMB枚举](../../网络流量/网络与内网移动/横向移动机制/命令卡/信息收集/SMB枚举.md) 看共享与凭据，随后按机制正文 [NTLM与认证中继](../../身份权限/凭据获取与身份攻击/NTLM与认证中继/README.md) 检查中继条件。
- `Null Auth:True` 且 `signing:False` 才具备 NTLM 中继条件；靶场 `signing:True`，中继到本机会被拒绝。

## 对应检测观测

- 对 `\pipe\samr`、`\pipe\lsarpc` 的连续 RPC 调用（`enumdomusers` 走 SAMR）。
- 事件 ID 4624 类型 3 的空会话登录（Windows 目标）或 Samba 审计日志中的 anonymous 连接。
- enum4linux/nxc 默认 UA（`nxc` 发送 `NXC` 等自定义 UA）。

## 来源与许可

- Samba 4.25.1 rpcclient、nbtscan、nmblookup、enum4linux 0.9.1、nxc 在 Kali Rolling 2026.3 实测；工具许可按各自上游仓库。
- 靶场脚本与输出在 `work/redteam/lab-20261222/`（本地，被 `.gitignore` 忽略）。
