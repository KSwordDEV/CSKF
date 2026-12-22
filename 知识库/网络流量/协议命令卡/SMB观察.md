# SMB 观察与版本协商（R-PROTO-21）

- 适用系统与版本：Linux；实测 smbclient（Samba 4.25.1 客户端）、tshark 4.6.9、nmap 7.95 的 smb2-security-mode NSE（Kali GNU/Linux Rolling 2026.3，WSL2）。
- 前提：可达的 SMB 服务（本靶场 `127.0.0.1:445`，Samba 4.25.1，`server min protocol = SMB2_02`，针对回环）。
- 占位符：`<HOST>`、`<SHARE>`、`<PCAP>`。
- 证据状态：靶场实测（`work/redteam/lab-20261226/raw/run6.txt` 第 81–101 行；`raw/run3b.txt`；`raw/run3.txt` 第 48–60 行）。

## smbclient 列共享与读文件

```bash
# -N 匿名会话，-L 列出共享与协议信息，--option='client min protocol=...' 控制客户端协议
smbclient -N -L //<HOST>/ --option='client min protocol=SMB2'
# 进入共享并列出内容：-c 'ls' 或交互；-U 用户名%口令
smbclient //<HOST>/<SHARE> -N -c 'ls'
# 指定协议版本的交互式会话
smbclient //<HOST>/<SHARE> -N --option='client min protocol=SMB2_02' -c 'ls; get readme.txt /tmp/readme.txt; exit'
# 认证用户读共享
smbclient //<HOST>/<SHARE> -U 'alice%<PASSWORD>' -c 'ls'
# 错误的共享名应返回 NT_STATUS_BAD_NETWORK_NAME / NT_STATUS_ACCESS_DENIED
smbclient //<HOST>/nonexist -N -c 'ls'
```

实测（`run6.txt:81-101`）：

```text
smbXcli_negprot_smb1_done: No compatible protocol selected by server.
        Sharename       Type      Comment
        ---------       ----      -------
        public          Disk
        IPC$            IPC       IPC Service (Samba 4.25.1)
Reconnecting with SMB1 for workgroup listing.
Protocol negotiation to server 127.0.0.1 (a protocol like SMB1 or NTLMv1) failed: NT_STATUS_INVALID_NETWORK_RESPONSE
Unable to connect with SMB1 -- no workgroup available
```

判读：Samba 关闭了 SMB1，`smbclient -L` 仍会尝试用 SMB1 列工作组 → 这两行报错是**预期**的，共享列表本身是正常的。`ls` 在 `public` 里看到 `.`、`..`、`readme.txt 19 bytes`。

## 协议协商与签名（nmap NSE）

```bash
# 查看服务端支持的 SMB 版本与签名要求（无需认证）
nmap -Pn -p 139,445 --script smb2-security-mode,smb-os-discovery <HOST>
# 也可看 smb2-capabilities；--script-help 查脚本参数
nmap --script-help 'smb2-security-mode'
```

实测（`run3b.txt`）：

```text
| smb2-security-mode:
|   3.1.1:
|_    Message signing enabled but not required
```

判读：`signing enabled but not required` = 服务端支持签名但客户端可不签；这是 SMB 中继可利用的必要条件之一（见 R-IDN-07）。如果 `required` 则不能中继。

## 在 pcap 里观察 SMB

```bash
# SMB2 命令分布：TreeConnect=3, Create=5, Read=8, Write=11, Close=6
tshark -r <PCAP> -Y 'smb2' -T fields -e frame.number -e ip.src -e ip.dst -e smb2.cmd -e smb2.tree | head
# 只看协商（Negotiate Protocol）
tshark -r <PCAP> -Y 'smb2.cmd == 0' -V | grep -E 'Dialect|Capabilities|Security' | head -20
# 统计 SMB 协议流数量
tshark -r <PCAP> -q -z io,phs | grep -E 'smb|nbss|dcerpc'
```

实测（`run3.txt:48-60`）：SMB2 帧的 `smb2.cmd=5`（TreeConnect）且 `smb2.tree=srvsvc`（对 IPC$ 服务调用的 DCE-RPC），层次统计里 `nbss` 下有 `smb 4 / smb2 52 / dcerpc 4 / srvsvc 2`。

## 失败输出与下一分支

- `NT_STATUS_CONNECTION_DISCONNECTED` / `failed to connect` → 445 未开或仅允许特定子网；用 [端口连通性.md](端口连通性.md) 确认。
- `NT_STATUS_BAD_NETWORK_NAME` → 共享名不存在（或对匿名会话不可见）；用 `smbmap -H <HOST> -u '' -p ''` 枚举。
- `NT_STATUS_LOGON_FAILURE` → 用户名/口令错误或禁匿名。
- `smbXcli_negprot_smb1_done: No compatible protocol` → 服务端禁 SMB1 且客户端只试 SMB1；加 `--option='client min protocol=SMB2'`。
- `smbclient -L` 后 `Reconnecting with SMB1 for workgroup listing` 报错 → 忽略；改 `smbmap`/`nxc smb` 看共享与用户。

## 对应检测观测

- SMB 版本协商、签名要求与方言列表是主机基线核查项；未强制签名（`signing enabled but not required`）配合 NTLM 认证会产生可中继身份。
- 445 上短时间内大量 TreeConnect（`smb2.cmd == 3`）与共享枚举 → 内网横向前的共享探测特征；可对比 Windows 事件日志 5140/5145。

## 来源与许可

- 命令来自 smbclient（Samba 4.25.1）、nmap smb2-security-mode 脚本、tshark 实测与各自文档；Samba 为 GPL-3.0，nmap 为 GPL-2.0。
- 原始输出在 `work/redteam/lab-20261226/raw/run6.txt`、`raw/run3b.txt`、`raw/run3.txt`（本地）。
