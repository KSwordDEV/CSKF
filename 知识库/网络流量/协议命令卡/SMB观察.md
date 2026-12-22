# SMB 观察与版本协商（R-PROTO-21）

- 服务：SMB/CIFS（Samba、Windows 文件共享） ｜ 端口：445/tcp、139/tcp ｜ 动作：列共享与读文件、查看协议协商与签名要求、在 pcap 中观察 SMB2 ｜ 工具：`smbclient`、`nmap`、`tshark` ｜ 适用系统与版本：Linux 客户端，Samba 4.x（smbclient）、nmap 7.9x、TShark 4.6.x；目标为 SMB2/SMB3 服务 ｜ 前提：可达的 SMB 服务；匿名列共享需服务端允许 ｜ 占位符：`<TARGET_IP>`、`<SHARE>`、`<PCAP>`、`<USER>`、`<PASS>`、`<FILE>`、`<OUT>` ｜ 证据状态：靶场实测

## smbclient 列共享与读文件

`smbclient -N -L //<TARGET_IP>/ --option='client min protocol=SMB2'`
条件：需要匿名列出共享与协议信息时使用。
作用：`-N` 匿名会话（不提示口令），`-L` 列出共享与协议信息，`--option='client min protocol=SMB2'` 让客户端最低使用 SMB2、避免只试 SMB1。
`smbclient //<TARGET_IP>/<SHARE> -N -c 'ls'`
条件：匿名进入指定共享并列出内容时使用。
作用：`-c 'ls'` 非交互执行列目录。
`smbclient //<TARGET_IP>/<SHARE> -N --option='client min protocol=SMB2_02' -c 'ls; get <FILE> <OUT>; exit'`
条件：需要指定协议版本并下载共享中的文件时使用。
作用：`client min protocol=SMB2_02` 指定最低方言，`-c` 用分号分隔多步操作（`ls` 列表、`get` 取文件到本地 `<OUT>`、`exit` 退出）。
`smbclient //<TARGET_IP>/<SHARE> -U '<USER>%<PASS>' -c 'ls'`
条件：已有账号口令、需要认证访问共享时使用。
作用：`-U '用户%口令'` 以指定凭据登录，`-c 'ls'` 列出共享内容。
`smbclient //<TARGET_IP>/nonexist -N -c 'ls'`
条件：对照验证不存在的共享名或匿名访问受限时的返回时使用。
作用：预期返回 `NT_STATUS_BAD_NETWORK_NAME` 或 `NT_STATUS_ACCESS_DENIED`。

判读：服务端关闭 SMB1 时，`smbclient -L` 仍会尝试用 SMB1 列工作组，出现 `smbXcli_negprot_smb1_done: No compatible protocol selected by server.` 以及 `Reconnecting with SMB1 for workgroup listing.` / `Unable to connect with SMB1 -- no workgroup available` 属于预期，前面的共享列表本身正常；`IPC$` 为 IPC 服务共享（Comment 带 Samba 版本）是正常输出。

## 协议协商与签名（nmap NSE）

`nmap -Pn -p 139,445 --script smb2-security-mode,smb-os-discovery <TARGET_IP>`
条件：需要在不认证的情况下查看服务端支持的 SMB 版本、签名要求与系统信息时使用。
作用：`-Pn` 跳过主机发现，`-p 139,445` 只测 SMB 端口，`--script` 运行指定 NSE 脚本。
`nmap --script-help 'smb2-security-mode'`
条件：需要查看脚本用途与参数说明时使用。
作用：`--script-help` 只打印脚本说明，不发起扫描。

判读：`smb2-security-mode` 输出形如 `3.1.1: Message signing enabled but not required`，表示服务端支持签名但客户端可不签，这是 SMB 中继可利用的必要条件之一（见 R-IDN-07）；如果输出 `required` 则不能中继。

## 在 pcap 里观察 SMB

`tshark -r <PCAP> -Y 'smb2' -T fields -e frame.number -e ip.src -e ip.dst -e smb2.cmd -e smb2.tree | head`
条件：需要查看 pcap 中 SMB2 命令分布时使用。
作用：`-Y 'smb2'` 只保留 SMB2，`-T fields` 逐字段输出；`smb2.cmd` 命令号 3=TreeConnect、5=Create、8=Read、11=Write、6=Close，`head` 只看前几行。
`tshark -r <PCAP> -Y 'smb2.cmd == 0' -V | grep -E 'Dialect|Capabilities|Security' | head -20`
条件：只看协商（Negotiate Protocol）细节时使用。
作用：`smb2.cmd == 0` 筛协商请求/响应，`-V` 打印详细解析树，再用 `grep` 提取方言、能力与安全模式字段。
`tshark -r <PCAP> -q -z io,phs | grep -E 'smb|nbss|dcerpc'`
条件：统计 SMB 协议流数量时使用。
作用：`-q -z io,phs` 输出协议分层统计，`grep` 只保留 SMB/NBSS/DCE-RPC 相关行。

判读：`smb2.cmd=3` 且 `smb2.tree=srvsvc` 是对 IPC$ 上 srvsvc 服务的 DCE-RPC 调用；层次统计中 `nbss` 下挂 `smb`/`smb2`/`dcerpc` 是 SMB 承载在 NetBIOS 会话服务上的正常层次。

## 失败输出与下一分支

- `NT_STATUS_CONNECTION_DISCONNECTED` / `failed to connect` → 445 未开或仅允许特定子网；用 [端口连通性.md](端口连通性.md) 确认。
- `NT_STATUS_BAD_NETWORK_NAME` → 共享名不存在（或对匿名会话不可见）；用 `smbmap -H <TARGET_IP> -u '' -p ''` 枚举。
- `NT_STATUS_LOGON_FAILURE` → 用户名/口令错误或禁止匿名。
- `smbXcli_negprot_smb1_done: No compatible protocol` → 服务端禁 SMB1 且客户端只试 SMB1；加 `--option='client min protocol=SMB2'`。
- `smbclient -L` 后 `Reconnecting with SMB1 for workgroup listing` 报错 → 忽略；改 `smbmap`/`nxc smb` 看共享与用户。

## 对应检测观测

- SMB 版本协商、签名要求与方言列表是主机基线核查项；未强制签名（`signing enabled but not required`）配合 NTLM 认证会产生可中继身份。
- 445 上短时间内大量 TreeConnect（`smb2.cmd == 3`）与共享枚举 → 内网横向前的共享探测特征；可对比 Windows 事件日志 5140/5145。

## 来源与许可

- 命令来自 smbclient（Samba 4.x）、nmap smb2-security-mode 脚本、tshark 实测与各自文档；Samba 为 GPL-3.0，nmap 为 GPL-2.0；卡片为项目补写，MIT 许可。
