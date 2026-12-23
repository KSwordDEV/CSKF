# SSH 隧道（R-C2-07）

- 服务：SSH 隧道与动态代理 ｜ 端口：`<SSH_PORT>`、`<JUMP_PORT>`、`<LOCAL_PORT>`、`<REMOTE_PORT>`、`<SOCKS_PORT>`、`<TARGET_PORT>` ｜ 动作：在自建隔离 sshd 上验证公钥登录、`-L`/`-R`/`-D`、ProxyJump、authorized_keys 限制、失败分支与日志 ｜ 工具：`ssh`、`sshd`、`ssh-keygen`（`autossh` 文档对照） ｜ 适用系统与版本：Kali GNU/Linux Rolling（WSL2），OpenSSH_10.6p1 Debian-1；autossh 未安装（文档核对） ｜ 前提：获得授权且仅在隔离实验环境运行自有 sshd；独立 host key 与 authorized_keys，禁止对公网开放测试端口；ProxyJump 两端主机可达 ｜ 占位符：`<SSH_HOST>`、`<SSH_PORT>`、`<SSH_USER>`、`<KEY_PATH>`、`<CLIENT_KEY_PUB>`、`<HOST_KEY_PATH>`、`<SSH_CONFIG>`、`<SSHD_CONFIG>`、`<AUTHORIZED_KEYS>`、`<SSHD_LOG>`、`<JUMP_ALIAS>`、`<TARGET_ALIAS>`、`<LOCAL_IP>`、`<LOCAL_PORT>`、`<REMOTE_BIND_IP>`、`<REMOTE_BIND_PORT>`、`<TARGET_IP>`、`<TARGET_PORT>`、`<DENIED_IP>`、`<DENIED_PORT>`、`<SOCKS_PORT>`、`<PATH>` ｜ 证据状态：靶场实测

## 启动隔离 sshd 与公钥登录

`ssh-keygen -q -t ed25519 -N '' -f <KEY_PATH>`
条件：首次搭建隔离靶场时生成测试客户端密钥对；`-N ''` 仅用于隔离测试，真实环境应设置口令或使用受保护的密钥。
作用：生成 Ed25519 客户端密钥与 `<KEY_PATH>.pub`，后者写入实验 sshd 的 authorized_keys。
`/usr/sbin/sshd -D -e -f <SSHD_CONFIG>`
条件：`<SSHD_CONFIG>` 指向自建隔离配置，包含自有 host key、`ListenAddress <LOCAL_IP>`、`PubkeyAuthentication yes`、`PasswordAuthentication no`、`UsePAM no`、`AuthorizedKeysFile <AUTHORIZED_KEYS>`、`AllowUsers <SSH_USER>`、`LogLevel VERBOSE`；非 root 使用非特权端口。
作用：前台启动实验 sshd 并把日志写到标准错误；日志出现 `Server listening on <LOCAL_IP> port <SSH_PORT>.`，便于记录和排查认证失败。
`ssh -i <KEY_PATH> -p <SSH_PORT> -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null <SSH_USER>@<SSH_HOST> 'id -u'`
条件：仅在隔离实验环境且已确认主机指纹时使用；`StrictHostKeyChecking=no` 与 `/dev/null` 不得用于生产主机验证。
作用：以指定私钥完成公钥登录并输出远端数字 UID，确认 sshd、密钥权限与用户授权配置正常。

## 本地、远程与动态转发

`ssh -N -o ExitOnForwardFailure=yes -o IdentitiesOnly=yes -i <KEY_PATH> -p <SSH_PORT> -L <LOCAL_IP>:<LOCAL_PORT>:<TARGET_IP>:<TARGET_PORT> <SSH_USER>@<SSH_HOST>`
条件：需要从本地端口经 SSH 连接访问目标服务时使用；`<LOCAL_IP>` 使用回环地址，`-N` 不打开远程 Shell。
作用：启动本地端口转发；`ExitOnForwardFailure=yes` 在本地端口无法绑定时立即退出，便于发现端口冲突。
`curl -sS --max-time 3 http://<LOCAL_IP>:<LOCAL_PORT>/<PATH>`
条件：目标服务为 HTTP 且 `-L` 隧道仍在运行时用于验证转发；服务端返回的内容随目标变化。
作用：经本地转发端口请求目标路径，返回目标服务正文；隔离靶场中返回目标服务响应即表示隧道畅通。
`ssh -N -o ExitOnForwardFailure=yes -o IdentitiesOnly=yes -i <KEY_PATH> -p <SSH_PORT> -R <REMOTE_BIND_IP>:<REMOTE_BIND_PORT>:<TARGET_IP>:<TARGET_PORT> <SSH_USER>@<SSH_HOST>`
条件：需要把本地可达的目标服务反向暴露到 SSH 服务端监听端口时使用；sshd 未启用 `GatewayPorts` 时 `<REMOTE_BIND_IP>` 只能为服务端回环。
作用：在服务端监听 `<REMOTE_BIND_IP>:<REMOTE_BIND_PORT>`，把连接转发回客户端视角的 `<TARGET_IP>:<TARGET_PORT>`；从服务端请求该监听端口可返回目标服务正文。
`ssh -N -o ExitOnForwardFailure=yes -o IdentitiesOnly=yes -i <KEY_PATH> -p <SSH_PORT> -D <LOCAL_IP>:<SOCKS_PORT> <SSH_USER>@<SSH_HOST>`
条件：需要本地 SOCKS5/SOCKS4 动态代理时使用；`-D` 仅通过 SSH 传动，仍受目标授权与 sshd 转发策略约束。
作用：在 `<LOCAL_IP>:<SOCKS_PORT>` 启动 SOCKS 动态转发，供 `curl --socks5-hostname` 等客户端使用。
`curl -sS --socks5-hostname <LOCAL_IP>:<SOCKS_PORT> http://<TARGET_IP>:<TARGET_PORT>/<PATH>`
条件：`-D` 动态转发已建立时使用；`--socks5-hostname` 让代理端解析目标域名。
作用：通过 SOCKS 代理访问目标路径，返回目标服务正文；也可用 `curl --socks5` 验证本地解析差异。

## ProxyJump、保活与重连策略

`ssh -F <SSH_CONFIG> <TARGET_ALIAS> 'id -u'`
条件：`<SSH_CONFIG>` 中定义 `<JUMP_ALIAS>` 与 `<TARGET_ALIAS>`，后者设置 `ProxyJump <JUMP_ALIAS>`，两者均设置 `IdentityFile`、`IdentitiesOnly yes`、端口与主机名；仅在隔离网络使用。
作用：通过跳板主机完成多跳登录；配置别名可将私钥和连接参数传给跳板与目标主机，隔离靶场中返回远端 UID。
`ssh -F <SSH_CONFIG> -J <JUMP_ALIAS> <TARGET_ALIAS> 'id -u'`
条件：需要在命令行显式指定跳板且 `<SSH_CONFIG>` 已为两个别名配置身份文件时使用；裸 `-J user@host:port` 不会自动把命令行 `-i` 传给跳板，容易落入口令提示或失败。
作用：按别名建立 ProxyJump 并执行远端命令；隔离靶场中返回远端 UID。
`ssh -N -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -o IdentitiesOnly=yes -i <KEY_PATH> -p <SSH_PORT> -L <LOCAL_IP>:<LOCAL_PORT>:<TARGET_IP>:<TARGET_PORT> <SSH_USER>@<SSH_HOST>`
条件：需要发现链路静默断开或跨 NAT/代理长时间保持转发时使用；保活间隔需遵守演练网络策略，避免高频探测。
作用：启用 SSH 心跳与端口绑定失败退出；隔离靶场中隧道建立后经本地端口仍可取得目标服务正文。
`autossh -M 0 -N -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes -i <KEY_PATH> -p <SSH_PORT> -L <LOCAL_IP>:<LOCAL_PORT>:<TARGET_IP>:<TARGET_PORT> <SSH_USER>@<SSH_HOST>`
条件：本机未安装 autossh，按官方文档核对；真实使用需安装 autossh 并由进程管理器控制，`-M 0` 依赖 SSH 自身保活。
作用：在断线后自动重连本地端口转发；未安装时命令返回 `command not found`，本卡不将其计入本地实测结论。

## authorized_keys 限制与拒绝日志

`printf 'restrict,port-forwarding,permitopen="<TARGET_IP>:<TARGET_PORT>" %s\n' "$(cat <CLIENT_KEY_PUB>)" > <AUTHORIZED_KEYS>`
条件：仅对实验专用公钥写入限制项时使用；`restrict` 关闭转发以外的大部分功能，`port-forwarding` 重新启用端口转发，`permitopen` 只允许连接指定目标。
作用：生成受限 authorized_keys 条目；使用该会话的 `-L` 只允许转发到 `<TARGET_IP>:<TARGET_PORT>`，目标不在表内时连接会被 sshd 拒绝。
`ssh -N -o ExitOnForwardFailure=yes -o IdentitiesOnly=yes -i <KEY_PATH> -p <SSH_PORT> -L <LOCAL_IP>:<LOCAL_PORT>:<TARGET_IP>:<TARGET_PORT> <SSH_USER>@<SSH_HOST>`
条件：已应用上述 restricted authorized_keys 条目且目标在 permitopen 列表中时使用。
作用：建立允许的本地转发；经本地端口请求应返回目标服务正文，sshd 日志记录允许的通道请求。
`ssh -N -o ExitOnForwardFailure=yes -o IdentitiesOnly=yes -i <KEY_PATH> -p <SSH_PORT> -L <LOCAL_IP>:<LOCAL_PORT>:<DENIED_IP>:<DENIED_PORT> <SSH_USER>@<SSH_HOST>`
条件：`<DENIED_IP>:<DENIED_PORT>` 不在 permitopen 允许列表时用于验证拒绝；随后从本地访问该监听端口触发通道打开。
作用：触发 sshd 对未授权目标的连接拒绝；客户端访问转发端口得到连接重置，sshd 日志出现 `the request was denied`。
`grep -E 'Server listening|Accepted publickey|Received request|denied|Disconnected' <SSHD_LOG>`
条件：`<SSHD_LOG>` 为本次实验 sshd 的 stderr/日志文件或经授权的 journal 导出；不要查询与演练无关的主机日志。
作用：提取监听、公钥认证、转发请求、拒绝与断连记录，确认允许和拒绝分支均有审计证据。

## 预期输出与失败分支

- 直接登录返回远端的数字 UID；sshd 日志包含 `Server listening`、`Accepted publickey` 与用户会话记录。私钥权限过宽时 SSH 报 `UNPROTECTED PRIVATE KEY FILE`；密钥不匹配或用户被拒绝时报 `Permission denied (publickey)`。
- `-L`、`-R`、`-D` 转发均以 `-N` 启动后无交互提示，`curl` 经本地/远程/SOCKS 端口返回目标服务正文。`ExitOnForwardFailure=yes` 在端口冲突时输出 `Address already in use` 并以非零状态退出；目标服务关闭时客户端报连接失败或超时。
- `-R` 默认受 sshd `GatewayPorts` 约束，通常只绑定服务端回环地址；从其他接口访问会失败。ProxyJump 未为跳板配置身份文件时可能请求口令或连接失败；同一主机与端口构成跳跃环时 SSH 报跳跃循环错误。使用 `-F` 别名配置可正常多跳。
- `permitopen` 未列出的目标会在访问转发端口时被重置连接，sshd 日志出现 `the request was denied`；若 sshd 关闭 `AllowTcpForwarding`，转发请求会被拒绝并记录相应日志。autossh 未安装时直接返回 `command not found`。

## 对应检测观测

- sshd 与系统日志关注公钥认证来源 IP/端口、密钥指纹、`Received request ... connect to host ... port ...`、`the request was denied`、短时间多次认证失败、长时间无交互会话和大量频道请求；开启 `LogLevel VERBOSE` 可保留指纹和转发目标。
- 主机侧进程与网络观测关注 `ssh -N -L/-R/-D`、`ProxyJump`、`autossh` 命令行、监听端口、持续外连的 SSH 会话以及 authorized_keys 修改；结合 [主机侧痕迹](主机侧痕迹.md) 核对进程和文件。
- 网络侧关注到跳板/SSH 服务器的长连接、周期性保活和同源多次断线重连；SSH 加密载荷无法直接还原目标地址，需结合服务器端日志、连接时序和授权记录判断，检测映射见 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 与 [Suricata流量检测](../../../../检测响应/Suricata流量检测/README.md)。

## 来源与许可

- 本卡为原创，采用 MIT 许可。OpenSSH_10.6p1 的 `ssh`、`sshd`、`ssh-keygen` 在 Kali GNU/Linux Rolling（WSL2）本地授权隔离靶场中执行并记录；autossh 未安装，仅作官方文档对照。
- OpenSSH 采用 BSD 风格许可，autossh 许可以上游为准；相关封装与限制见 [反向SSH隧道与重连脚本](../../代码卡/隧道/反向SSH隧道与重连脚本.md) 与 [代码卡/隧道](../../代码卡/README.md)。
