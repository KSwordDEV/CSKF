# sshuttle 与 SSH 隧道（R-TOOL-10，含 R-KALI-141 补写）

- 服务：OpenSSH 客户端端口转发（`-L`/`-R`/`-D`）与 sshuttle 网段透明转发 ｜ 端口：`<PORT>`（SSH 服务端口）、`<LOCAL_PORT>`（本地监听） ｜ 动作：建立本地转发、远程转发、动态 SOCKS 代理，或用 sshuttle 转发整个网段 ｜ 工具：`ssh`、`sshuttle` ｜ 适用系统与版本：Linux；OpenSSH 9.x–10.x、sshuttle 2.1.0（Kali 包 2.1.0-1，源码核对） ｜ 前提：`ssh` 隧道只需可登录的 SSH 凭据；`sshuttle` 通过 iptables NAT REDIRECT 转发，需要 root；`--dns` 还需远端 DNS 可达，`-x` 默认会自动排除 SSH 端点 ｜ 占位符：`<USER>`、`<SSH_HOST>`、`<PORT>`、`<KEY>`、`<LOCAL_PORT>`、`<TARGET_PORT>`、`<CIDR>`、`<EXCLUDE_CIDR>`、`<CIDR1>`、`<CIDR2>`、`<SUBNET_FILE>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-141 补写；原 R-TOOL-10 段落保留原靶场实测）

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

## 子网排除、多网段与 DNS（R-KALI-141 补写）

`sudo sshuttle -r <USER>@<SSH_HOST>:<PORT> <CIDR> -x <EXCLUDE_CIDR>`
条件：需要转发整个网段、但排除某些地址（跳板机、管理网或本地网段）时使用。
作用：`-r` 指定 SSH 端点；位置参数是要捕获的子网；`-x` 可重复出现，用来排除不转发的子网；默认会自动排除 SSH 端点本身，`--no-auto-exclude` 可关闭该保护。
`sudo sshuttle -r <USER>@<SSH_HOST>:<PORT> --dns <CIDR>`
条件：需要把本地 DNS 查询也经隧道交给远端解析时使用。
作用：`--dns` 捕获本地 DNS 并转发到远端 DNS；`--to-ns` 指定远端 DNS 服务器（不给时用远端 `/etc/resolv.conf`），`--ns-hosts` 限定只捕获发往哪些 DNS 服务器的请求。
`sudo sshuttle -r <USER>@<SSH_HOST>:<PORT> <CIDR1> <CIDR2>`
条件：一次需要转发多个互不包含的网段时使用。
作用：位置参数可给多个子网（空格分隔），每项支持 `IP/MASK`、`IP/MASK:PORT`、`IP/MASK:PORT-PORT` 与域名形式；也可以把子网写进文件，用 `-s <SUBNET_FILE>` 读取。
`sudo sshuttle -e 'ssh -i <KEY>' -r <USER>@<SSH_HOST> <CIDR>`
条件：需要自定义 SSH 命令（私钥、ProxyJump、非默认选项）时使用。
作用：`-e/--ssh-cmd` 替换默认的 `ssh` 命令，整段命令要加引号；`-r` 只给主机时使用默认端口，给 `主机:端口` 则覆盖端口。
`sudo sshuttle -r <USER>@<SSH_HOST>:<PORT> -N --dns`
条件：不确定远端有哪些网段、需要自动推断并同时转发 DNS 时使用。
作用：`-N/--auto-nets` 自动探测远端路由生成捕获子网；`-H/--auto-hosts` 可同步远端主机名到本地 hosts；与 `--dns` 组合时 DNS 也走隧道。

## 参数核对与勘误（R-KALI-141）

- sshuttle 2.1.0 选项表（`sshuttle/options.py`）：位置参数 `IP/MASK[:PORT[-PORT]]...` 可多个；`-r/--remote` 格式为 `[USERNAME[:PASSWORD]@]ADDR[:PORT]`；`-x/--exclude` 可重复，`-X/--exclude-from` 从文件读排除项；`--no-auto-exclude` 关闭自动排除 SSH 端点。
- DNS 相关：`--dns` 捕获本地 DNS；`--to-ns IP[:PORT]` 指定远端 DNS；`--ns-hosts IP[,IP]` 限定捕获目标；`--no-flush-dns` 跳过硬刷新 systemd-resolved 缓存。默认 DNS 转发是关闭的（原卡 `DNS: off` 与此一致），只加 `--dns` 才会接管。
- 其他常用项：`-N/--auto-nets`、`-H/--auto-hosts`、`--seed-hosts`、`-s/--subnets` 子网文件、`-l/--listen`、`--method`（默认 auto）、`--python`、`-e/--ssh-cmd`（默认 ssh）、`--remote-shell`（Windows 目标）、`-D/--daemon`、`-v`（可重复）。
- `-r` 支持在参数里带 SSH 口令，但口令会出现在进程列表与 shell 历史；卡内只使用密钥/agent 形式，不写真实凭据。
- 运行前提：sshuttle 需要 root 安装 nat 规则（原卡已记录 iptables `sshuttle-*` 链）；`-x` 的自动排除可避免 SSH 连接自身被转发导致环路，手动 `--no-auto-exclude` 时要自己保证不包含 SSH 端点。
- 原卡版本写 2.0.x；Kali 当前包为 2.1.0，选项名与语义一致，新增 `--remote-shell`、`--no-cmd-delimiter` 等项，按本机 `sshuttle --help` 核对即可。

## 补写失败分支与检测观测（R-KALI-141）

- 既没给子网也没加 `-N`：不会建立转发；至少给一个 CIDR 或用 `-N` 自动推断。
- `-x` 值不是合法 `IP/MASK[:PORT]`：解析阶段报 `not a valid address/mask:port format`；先检查掩码与端口范围（端口 0 不能作范围起点）。
- 加了 `--dns` 但远端 DNS 不可达：本地解析失败或超时；用 `--to-ns` 指定可达的远端 DNS，或先不加 `--dns` 验证基础转发。
- 访问 SSH 端点自身或本地网段出现环路/断连：自动排除被 `--no-auto-exclude` 关闭，或子网覆盖了 SSH 端点；恢复自动排除并显式 `-x` 排除本地网段。
- `-e` 命令含空格未加引号：sshuttle 把参数拆开导致 ssh 启动失败；整段 `-e` 值加单引号。
- 检测观测：本机出现 `sshuttle` 进程与 nat 表 `sshuttle-*` 链（退出后应清理）；sshd 侧出现来自分析机的长连接与端口转发；目标网段看到的来源是 SSH 主机地址，而不是分析机；`--dns` 开启后远端会收到大量 DNS 查询，解析日志与隧道流量时间窗一致。

## 来源与许可

- OpenSSH 9.x–10.x（OpenBSD，BSD 许可）；sshuttle 2.0.x（apenwarr），LGPL-2.1；项目自行补写，MIT 许可。
- 卡片只保留命令与判读，不含靶场输出记录。
- 补写来源（R-KALI-141）：Kali `sshuttle` `2.1.0-1`（`pool/main/s/sshuttle/sshuttle_2.1.0-1_all.deb`，SHA-256 `aa20af350ef6ae8ea1aef6358b5003b3f71237f0a19a1f8d80495ce4329ff4df`）包内 `sshuttle/options.py` 的 argparse 选项表与 `parse_subnetport` 校验；取得 2026-12-31 UTC；仅静态核对，未运行 sshuttle、未建立隧道；sshuttle 为 LGPL-2.1，项目补写部分采用 MIT。
