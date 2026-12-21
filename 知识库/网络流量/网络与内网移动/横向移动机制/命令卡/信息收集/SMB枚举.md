# SMB 共享与版本枚举（R-REC-05）

- 适用系统与版本：实测 smbclient 4.25.1-Debian、smbmap v1.10.7、rpcclient（Samba 4.25.1）、nxc、enum4linux 0.9.1、nbtscan、nmblookup（Kali Rolling 2026.3，WSL2）。
- 前提：445/139 可达；匿名或来宾访问需要服务端允许；认证枚举需要有效凭据或空会话。
- 占位符：`<TARGET_IP>`、`<USER>`、`<PASSWORD>`、`<SHARE>`。
- 证据状态：靶场实测（`work/redteam/lab-20261222/raw/run2.txt`；count 行号见下）。

靶场：Samba 监听 `127.0.0.1:445`，workgroup `LAB`，netbios 名 `LABSMB`，`map to guest = Bad User`，共享 `public`（来宾可读）、`finance`（仅 alice 可读）、`IPC$`，`disable netbios = yes`。

## 列共享与版本线索

```bash
# -L 列共享，-N 匿名；协议协商信息也会打印在头部
smbclient -L //<TARGET_IP> -N
# 匿名/来宾读取共享目录
smbclient //<TARGET_IP>/public -N -c 'ls'
# 带凭据读取受限共享：-U 用户%口令，或用 -U 用户 交互输入
smbclient //<TARGET_IP>/finance -U '<USER>%<PASSWORD>' -c 'ls'
```

实测输出（`run2.txt` 第 79–109 行）：

- `-L` 打印 `Sharename public/finance/IPC$`，随后因 SMB1 已禁用报 `smbXcli_negprot_smb1_done: No compatible protocol selected by server.` 和 `Unable to connect with SMB1 -- no workgroup available`。这两行不是共享枚举失败，是 SMB1 协议协商回退的提示。
- `public` 列出 `readme.txt 14`，`finance` 列出 `q4.txt 18`。
- 错误口令：`session setup failed: NT_STATUS_LOGON_FAILURE`；不存在的共享：`tree connect failed: NT_STATUS_BAD_NETWORK_NAME`。两个错误码分别对应认证失败和共享不存在，不要混为一谈。

## 批量权限枚举

```bash
# 匿名：只看权限列
smbmap -H <TARGET_IP>
# 认证（-u 用户 -p 口令）：逐共享列 READ ONLY / WRITE ONLY / READ, WRITE / NO ACCESS
smbmap -H <TARGET_IP> -u <USER> -p <PASSWORD>
# 递归列出指定共享内的文件：-r 目录，-s 共享名（-R 不是 smbmap 参数）
smbmap -H <TARGET_IP> -u <USER> -p <PASSWORD> -s public -r .
```

实测（`run2.txt` 第 111–150 行）：匿名显示 `public READ ONLY`、`finance NO ACCESS`、`IPC$ NO ACCESS`；认证后 `finance READ ONLY`。`-R public` 会被 argparse 拒绝（`unrecognized arguments: -R public`），参数是 `-r` 与 `-s`。

## 空会话与 RPC 枚举

```bash
# 服务端基本信息（平台、OS 版本）
rpcclient -U '<USER>%<PASSWORD>' <TARGET_IP> -c 'srvinfo'
# 枚举域用户：用户名与 RID
rpcclient -U '<USER>%<PASSWORD>' <TARGET_IP> -c 'enumdomusers'
# 共享路径（含服务端本地路径）
rpcclient -U '<USER>%<PASSWORD>' <TARGET_IP> -c 'netshareenum'
# 服务端特权列表
rpcclient -U '<USER>%<PASSWORD>' <TARGET_IP> -c 'enumprivs'
```

实测（`run2.txt` 第 164–198 行）：

- `srvinfo`：`LABSMB Wk Sv PrQ Unx NT SNT Lab SMB Server`，`platform_id 500`，`os version 6.1`。NT 风格 srvinfo 是 Samba 的已知特征，不是 Windows 主机。
- `enumdomusers`：`user:[alice] rid:[0x3e8]`、`user:[bob] rid:[0x3e9]`。
- `netshareenum` 同时泄露服务端路径 `C:\tmp\lab2\smb\public` 与 `C:\tmp\lab2\smb\finance`（Samba 在 Unix 上默认这样格式化路径）。
- `enumprivs` 列出 9 个特权（SeBackupPrivilege、SeRestorePrivilege 等），这是工具兼容层的模拟特权，不代表能利用。

## 识别工具

```bash
# nxc 登录并显示 SMB 版本/签名/空会话状态
nxc smb <TARGET_IP> -u <USER> -p <PASSWORD>
# 枚举用户
nxc smb <TARGET_IP> -u <USER> -p <PASSWORD> --users
# enum4linux 只跑用户和共享
enum4linux -U -S <TARGET_IP>
```

实测（`run2.txt` 第 200–219 行）：nxc 行 `[*] Unix - Samba (name:LABSMB) (domain:localdomain) (signing:True) (SMBv1:None) (Null Auth:True)`，随后 `[+] localdomain\<USER>:<PASSWORD>`；`--users` 给出 alice/bob 最近改密时间。`nbtscan 127.0.0.1` 与 `nmblookup -A 127.0.0.1` 无输出，因为靶场 `disable netbios = yes`；看到空结果先确认服务端是否禁用了 NetBIOS，再判断主机不在线。

判读：`Null Auth:True` 表示空会话被接受，`signing:True` 表示签名要求开启（影响 NTLM 中继）；这两项决定后续走 [NTLM中继条件](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/NTLM中继条件.md) 还是口令攻击。

## 失败输出与下一分支

- `NT_STATUS_LOGON_FAILURE`：口令或用户名错误；口令来自收集时先核对大小写与域前缀。
- `NT_STATUS_BAD_NETWORK_NAME`：共享名不存在或权限拒绝（部分服务端把拒绝伪装成不存在）；对照 `-L` 的列表。
- `NT_STATUS_IO_TIMEOUT` 伴随 RPC 枚举超时：靶场曾因 `ncalrpc dir` 权限问题出现，检查 Samba 的 ncalrpc 目录。
- 只有匿名访问且无读权限：转 RPC 的空会话枚举（`enumdomusers`）；仍无结果则不在此赛道，转其他协议。
- 拿到用户列表：转 [口令攻击与凭据复用](../../../../../身份权限/凭据获取与身份攻击/README.md) 和 [NetBIOS与RPC](../../../../../Web安全/扫描与结果判读/NetBIOS与RPC.md)。

## 对应检测观测

- 445 上 `IPC$` 的 `srvs`/`SAMR` 管道大量调用（enumdomusers 类）。
- SMB1 协商失败记录（Samba/Windows 日志）与随后成功的 SMB2 会话，常见于老工具。
- `NXC`/`smbmap` 默认 User-Agent 与固定工作流（先 `-L` 再逐共享 `ls`）。

## 来源与许可

- smbclient、rpcclient、smbmap、nxc、enum4linux、nbtscan、nmblookup 均在 Kali Rolling 2026.3 实测；工具许可按各自上游仓库。
- 靶场脚本与输出在 `work/redteam/lab-20261222/`（本地，被 `.gitignore` 忽略）。
