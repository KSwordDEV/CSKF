# SMB 共享与版本枚举（R-REC-05）

- 服务：SMB/CIFS（Samba、Windows 文件共享） ｜ 端口：445/tcp、139/tcp（NetBIOS） ｜ 动作：列共享与版本线索、批量枚举权限、空会话与 RPC 信息 ｜ 工具：`smbclient`、`smbmap`、`rpcclient`、`nxc`、`enum4linux`、`nbtscan`、`nmblookup` ｜ 适用系统与版本：Samba 4.25.x 客户端/服务端、smbmap 1.10.x、nxc 1.5.x、enum4linux 0.9.x（Kali Rolling 验证） ｜ 前提：445/139 可达；匿名或来宾访问需要服务端允许；认证枚举需要有效凭据或空会话 ｜ 占位符：`<TARGET_IP>`、`<USER>`、`<PASS>`、`<SHARE>` ｜ 证据状态：靶场实测

## 列共享与版本线索

`smbclient -L //<TARGET_IP> -N`
条件：服务端允许匿名/来宾会话时列出共享与协议协商信息。
作用：`-L` 列共享，`-N` 不提示口令（空会话）；输出头部会带协议协商信息。
`smbclient //<TARGET_IP>/<SHARE> -N -c 'ls'`
条件：匿名/来宾对某共享有读权限时，读取该共享根目录列表。
作用：`-N` 空会话，`-c 'ls'` 执行单条命令并退出；列出的文件名与大小可用于后续判断。
`smbclient //<TARGET_IP>/<SHARE> -U '<USER>%<PASS>' -c 'ls'`
条件：需要凭据访问受限共享时使用；`-U 用户%口令`，或只写 `-U 用户` 交互输入口令。
作用：认证后以同一 `ls` 列出目录内容。

判读：`-L` 先打印 `Sharename` 表；若 SMB1 已禁用会随后报 `smbXcli_negprot_smb1_done: No compatible protocol selected by server.` 与 `Unable to connect with SMB1 -- no workgroup available`，这两行不是共享枚举失败，是 SMB1 协议协商回退提示。错误口令报 `session setup failed: NT_STATUS_LOGON_FAILURE`；不存在的共享报 `tree connect failed: NT_STATUS_BAD_NETWORK_NAME`，两个错误码分别对应认证失败与共享不存在，不要混为一谈。

## 批量权限枚举

`smbmap -H <TARGET_IP>`
条件：匿名枚举各共享权限时使用。
作用：`-H` 指定目标，只看每个共享的权限列。
`smbmap -H <TARGET_IP> -u <USER> -p <PASS>`
条件：有凭据时按该账户逐共享看权限。
作用：`-u`/`-p` 指定账号口令，结果逐共享显示 `READ ONLY` / `WRITE ONLY` / `READ, WRITE` / `NO ACCESS`。
`smbmap -H <TARGET_IP> -u <USER> -p <PASS> -s <SHARE> -r .`
条件：需要递归列出指定共享内文件时使用。
作用：`-s` 指定共享名，`-r` 指定递归目录（`.` 为共享根）；`-R` 不是 smbmap 参数（会被 argparse 拒绝为 `unrecognized arguments`）。

## 空会话与 RPC 枚举

`rpcclient -U '<USER>%<PASS>' <TARGET_IP> -c 'srvinfo'`
条件：有空会话或有效凭据时读取服务端基本信息。
作用：`-c` 执行单条 RPC 命令；`srvinfo` 返回 NetBIOS 名、平台标识与 OS 版本。
`rpcclient -U '<USER>%<PASS>' <TARGET_IP> -c 'enumdomusers'`
条件：需要枚举域/本机用户与 RID 时使用。
作用：输出 `user:[...] rid:[0x...]` 形式的用户与 RID。
`rpcclient -U '<USER>%<PASS>' <TARGET_IP> -c 'netshareenum'`
条件：需要获取共享及其服务端路径时使用。
作用：列出共享名与说明/路径；Samba 在 Unix 上默认以 `C:\...` 形式格式化路径。
`rpcclient -U '<USER>%<PASS>' <TARGET_IP> -c 'enumprivs'`
条件：需要查看服务端对当前会话暴露的特权列表时使用。
作用：列出特权名；工具兼容层下为模拟特权，不代表可被利用。

判读：`srvinfo` 的 `platform_id`、`os version` 以及输出中的 `Unx` 等字样可用于判断服务端实现（Samba 常表现为 NT 风格 + `Unx`），不要直接当成 Windows 主机。

## 识别工具

`nxc smb <TARGET_IP> -u <USER> -p <PASS>`
条件：需要用 netexec 登录一次并观察 SMB 版本/签名/空会话状态时使用。
作用：`-u`/`-p` 指定凭据；描述行给出系统、名称、签名与 `SMBv1`/`Null Auth` 状态，随后认证行给出 `[+]/[-]` 结果。
`nxc smb <TARGET_IP> -u <USER> -p <PASS> --users`
条件：需要经 SMB 枚举用户及最近改密时间时使用。
作用：`--users` 走 SAMR 枚举用户。
`enum4linux -U -S <TARGET_IP>`
条件：需要另一工具交叉验证用户与共享时使用。
作用：`-U` 只枚举用户，`-S` 只枚举共享。
`nbtscan <TARGET_IP>`
条件：需要按 NetBIOS 名称发现主机时使用。
作用：向目标发 NetBIOS 名称查询；服务端禁用 NetBIOS 时无输出。
`nmblookup -A <TARGET_IP>`
条件：需要查询某 IP 对应的 NetBIOS 名称时使用。
作用：`-A` 按地址查名称表；同样依赖服务端启用 NetBIOS。

判读：`Null Auth:True` 表示空会话被接受，`signing:True` 表示签名要求开启（影响 NTLM 中继）；这两项决定后续走 [NTLM中继条件](../../../../../身份权限/凭据获取与身份攻击/命令卡/身份命令卡/NTLM中继条件.md) 还是口令攻击。`nbtscan`/`nmblookup` 无输出时先确认服务端是否禁用了 NetBIOS（如 `disable netbios = yes`），再判断主机不在线。

## 预期输出与失败分支

- `NT_STATUS_LOGON_FAILURE`：口令或用户名错误；口令来自收集时先核对大小写与域前缀。
- `NT_STATUS_BAD_NETWORK_NAME`：共享名不存在或权限拒绝（部分服务端把拒绝伪装成不存在）；对照 `-L` 的列表。
- `NT_STATUS_IO_TIMEOUT` 伴随 RPC 枚举超时：检查 Samba 的 ncalrpc 目录权限等本机配置问题。
- 只有匿名访问且无读权限：转 RPC 的空会话枚举（`enumdomusers`）；仍无结果则转其他协议。
- 拿到用户列表：转 [口令攻击与凭据复用](../../../../../身份权限/凭据获取与身份攻击/README.md) 和 [NetBIOS与RPC](../../../../../Web安全/扫描与结果判读/NetBIOS与RPC.md)。

## 对应检测观测

- 445 上 `IPC$` 的 `srvs`/`SAMR` 管道大量调用（enumdomusers 类）。
- SMB1 协商失败记录（Samba/Windows 日志）与随后成功的 SMB2 会话，常见于老工具。
- `nxc`/`smbmap` 默认 User-Agent 与固定工作流（先 `-L` 再逐共享 `ls`）。

## 来源与许可

- smbclient、rpcclient、smbmap、nxc、enum4linux、nbtscan、nmblookup 均在 Kali Rolling 2026.x 实测；工具许可按各自上游仓库；项目补写部分许可 MIT。
