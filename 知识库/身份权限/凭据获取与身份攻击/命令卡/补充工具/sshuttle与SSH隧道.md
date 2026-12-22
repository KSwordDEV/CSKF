# sshuttle 与 SSH 隧道（R-TOOL-10）

- 服务：OpenSSH 客户端端口转发（`-L`/`-R`/`-D`）与 sshuttle 网段透明转发 ｜ 端口：`<PORT>`（SSH 服务端口）、`<LOCAL_PORT>`（本地监听） ｜ 动作：建立本地转发、远程转发、动态 SOCKS 代理，或用 sshuttle 转发整个网段 ｜ 工具：`ssh`、`sshuttle` ｜ 适用系统与版本：Linux；OpenSSH 9.x–10.x、sshuttle 2.0.x（Kali） ｜ 前提：`ssh` 隧道只需可登录的 SSH 凭据；`sshuttle` 通过 iptables NAT REDIRECT 转发，需要 root ｜ 占位符：`<USER>`、`<SSH_HOST>`、`<PORT>`、`<KEY>`、`<LOCAL_PORT>`、`<TARGET_PORT>`、`<CIDR>` ｜ 证据状态：靶场实测

## SSH 端口转发

`ssh -i <KEY> -p <PORT> -N -f -L <LOCAL_PORT>:127.0.0.1:<TARGET_PORT> <USER>@<SSH_HOST>`
条件：需要把本地 `<LOCAL_PORT>` 转发到 SSH 主机侧回环 `<TARGET_PORT>` 时使用。
作用：`-i` 指定私钥、`-p` SSH 端口、`-N` 不执行远程命令、`-f` 认证后转后台、`-L` 本地监听并转发到远端 `127.0.0.1:<TARGET_PORT>`（`127.0.0.1` 相对 SSH 主机）。私钥权限过宽（如 0644）会被拒，需 `chmod 600 <KEY>`。
`ssh -i <KEY> -p <PORT> -N -f -R <LOCAL_PORT>:127.0.0.1:<TARGET_PORT> <USER>@<SSH_HOST>`
条件：需要让 SSH 主机上的端口转发回本地目标（反向）时使用；取决于服务端 `AllowTcpForwarding` 与 `GatewayPorts`。
作用：`-R` 在远端监听 `<LOCAL_PORT>` 并转回发起端本地 `127.0.0.1:<TARGET_PORT>`；`-N -f` 同上。远端监听默认只绑回环。
`ssh -i <KEY> -p <PORT> -N -f -D <LOCAL_PORT> <USER>@<SSH_HOST>`
条件：需要本地 SOCKS5/SOCKS4 动态代理时使用；可配合 proxychains。
作用：`-D` 在本地 `<LOCAL_PORT>` 提供 SOCKS 代理，流量经 SSH 主机出站；`ss -lntp` 可见 ssh 进程监听该端口。

## sshuttle

`sudo sshuttle -r <USER>@<SSH_HOST>:<PORT> <CIDR>`
条件：需要把 `<CIDR>` 网段的 TCP 流量透明地经 SSH 转发时使用；需 root 安装 iptables NAT 规则。
作用：`-r` 指定 SSH 目标和端口；启动后日志 `Starting sshuttle proxy (version ...)`、`fw: ready method name nat.`、`Method: nat`，并添加 `iptables -w -t nat -A sshuttle-... -j REDIRECT --to-ports ...` 规则；退出时 `undoing changes.` 自动清理规则。默认 `UDP: off DNS: off`，UDP 与 DNS 转发需另加参数并确认目标支持。

## 预期输出与失败分支

- `ssh: connect to host <SSH_HOST> port <PORT>: Connection refused`：确认 sshd 端口与可达性，先 `nc -vz <SSH_HOST> <PORT>`。
- 私钥权限过宽：报 `Permissions 0644 for '<KEY>' are too open` 或 `UNPROTECTED PRIVATE KEY FILE`，执行 `chmod 600 <KEY>`。
- `sshuttle` 无输出即退出，或 `sudo: a password is required`：当前身份不能免密 sudo；需显式 `sudo` 输入口令或以 root 运行。
- `sshuttle` 已启动但目标访问失败：确认目标在 `<CIDR>` 内且使用 TCP；UDP/DNS 默认未代理；检查 SSH 账号是否允许转发（`AllowTcpForwarding`）。
- 需要 TUN 或 UDP 转发：改用 [ligolo-ng.md](ligolo-ng.md)。
- 反向转发未监听：检查服务端 `AllowTcpForwarding`、`GatewayPorts` 及远端端口占用。

## 对应检测观测

- sshd 日志 `Accepted publickey`/`Accepted password` 与长会话；转发流量在目标网段表现为来自 SSH 主机（或网关）的新来源。
- 本机出现 `ssh -N -f -L/-R/-D` 进程及新增本地监听端口；`sshuttle` 会留下 nat 表 `sshuttle-*` 链（退出后应消失）。

## 来源与许可

- OpenSSH 9.x–10.x（OpenBSD，BSD 许可）；sshuttle 2.0.x（apenwarr），LGPL-2.1；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含靶场输出记录。
