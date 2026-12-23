# 反向 SSH 隧道与自动重连脚本（R-C2X-107）
语言/运行时：Bash 5.x（GNU Bash 5.1+；单文件脚本 `reverse_ssh_tunnel.sh`） ｜ 平台与架构：Linux x86_64/aarch64（systemd 主机或隔离测试跳板机；GNU coreutils） ｜ 依赖与版本：OpenSSH 9.x 客户端（`ssh`、`ssh -G`、`ssh -V`）、jq 1.7+（JSON 解析）、Bash 5.x、GNU coreutils（`realpath`、`date`、`stat`、`mktemp`、`od`）与 `awk`/`sed`/`grep`/`tr` ｜ 前提与权限：仅授权隔离靶场与自有测试主机、测试跳板机；服务端 sshd 仅放行专用测试用户远程转发（`AllowTcpForwarding remote`、`GatewayPorts no`、`PermitListen 127.0.0.1:<REMOTE_PORT>`），`authorized_keys` 以 `restrict,port-forwarding,permitlisten="127.0.0.1:<REMOTE_PORT>"` 与 `from=` 限制；专用测试私钥为普通文件且权限恰为 `0600`，`known_hosts` 预置测试主机公钥且非空；配置与日志目录仅当前用户可读写 ｜ 动作：`set -Eeuo pipefail`、`umask 077`、`trap` 清理子进程与临时文件 → 启动前 `ssh -G -F <SSH_CONFIG> <SSH_ALIAS>` 核对有效参数、`ssh -V` 核对客户端版本，`bash -n` 校验语法 → 主循环执行 `ssh -N -T -F <SSH_CONFIG> -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 -o ServerAliveCountMax=3 -o ConnectTimeout=10 -o StrictHostKeyChecking=yes -o UserKnownHostsFile=<KNOWN_HOSTS> -i <SSH_KEY> -p <SSH_PORT> -R 127.0.0.1:<REMOTE_PORT>:<LOCAL_HOST>:<LOCAL_PORT> <SSH_USER>@<SSH_HOST>` → 退出后记录状态，按 `<RECONNECT_MIN>` 起每次翻倍至 `<RECONNECT_MAX>` 并加 ±20% 抖动重连；退出码 255 与转发失败统一走重连，认证/主机密钥失败连续计数到阈值后抑制重复告警 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>`、`<SSH_CONFIG>`、`<KNOWN_HOSTS>`、`<SSH_KEY>`、`<SSH_USER>`、`<SSH_HOST>`、`<SSH_PORT>`、`<SSH_ALIAS>`、`<REMOTE_PORT>`、`<LOCAL_HOST>`、`<LOCAL_PORT>`、`<RECONNECT_MIN>`、`<RECONNECT_MAX>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-107，面向防守方与学习者，说明「OpenSSH 客户端保持反向远程转发隧道 + Bash 自动重连守护脚本」的组成、运行条件、预检方法、失败分支与检测观测面。交付物只有一份单文件 Bash 脚本 `reverse_ssh_tunnel.sh`：脚本读取四层配置，先做私钥权限、`known_hosts`、`ssh -V` 与 `ssh -G -F <SSH_CONFIG> <SSH_ALIAS>` 预检，再在循环里启动 `ssh -N -T ... -R 127.0.0.1:<REMOTE_PORT>:<LOCAL_HOST>:<LOCAL_PORT> <SSH_USER>@<SSH_HOST>`；会话退出后按退出码与受控 stderr 关键字分类，记录 D02 JSON Lines 日志，做带 ±20% 抖动的指数退避并重新拉起。

数据流向：访问者在跳板机（SSH 服务端 `<SSH_HOST>`）上连接 `127.0.0.1:<REMOTE_PORT>` → 服务端 `sshd` 在该回环地址监听并接受入站连接 → 通过已建立的 SSH 会话把连接请求交给客户端 `ssh` 进程 → 客户端 `ssh` 进程在本机侧连接 `<LOCAL_HOST>:<LOCAL_PORT>`（默认 `127.0.0.1:8080` 的自建测试服务）。被转发服务不需要对跳板机开放入站端口；跳板机到客户端之间只有一条客户端主动发起的持久出站 TCP 连接（目的端口 `<SSH_PORT>`，默认 `2222`）。本卡只描述这一机制的运行条件、脚本实现、排错分支与观测线索，不针对真实第三方系统。

安全边界：所有示例只使用本机回环地址 `127.0.0.1`、自建测试服务、自建测试 `sshd` 与临时生成的测试密钥及尖括号占位符；不写真实域名、公网 IP、密钥、口令、令牌或外部服务地址。脚本默认拒绝含空白或前导 `-` 的主机/用户/别名，私钥强制 `0600`，日志与临时 stderr 文件在 `umask 077` 下创建或收紧为仅当前用户可读写；`BatchMode=yes` 禁用密码与口令交互，`StrictHostKeyChecking=yes` 禁止自动信任新主机密钥，`UserKnownHostsFile=<KNOWN_HOSTS>` 固定为预置测试文件。所有测试账号、私钥、`known_hosts` 条目与 `authorized_keys` 限制只存在于隔离靶场，实验结束按 [清理与回滚](#清理与回滚) 删除或吊销。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元分段与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。同目录的 [frp隧道与系统服务封装.md](frp隧道与系统服务封装.md) 提供隧道类配置卡的排版与离线自检参考；[Chisel封装与认证配置.md](Chisel封装与认证配置.md)、[ligolo-ng证书与代理配置.md](ligolo-ng证书与代理配置.md)、[CloudflareTunnel与访问策略.md](CloudflareTunnel与访问策略.md) 与 [DNS与ICMP备用隧道切换脚本.md](DNS与ICMP备用隧道切换脚本.md) 是同组隧道卡；本文按任务限制只写目标文件，未改动目录 `README.md`、交接清单或认领状态。

证据状态：**文档核对**。脚本结构、OpenSSH 选项语义、sshd 侧 `PermitListen`/`GatewayPorts`/`authorized_keys` 限制与检测观测按交接行、库内文档、OpenSSH 手册与 D02 约定静态撰写并交叉核对；本次**未在实机启动 sshd、未连接测试跳板机、未生成或使用真实密钥、未运行脚本做靶场实测、未采集实机日志与抓包**。`ssh -G` 输出字段在不同 OpenSSH 9.x 小版本间措辞可能有差异，`sshd` 转发拒绝与认证日志的具体文本也随版本与发行版配置变化，须在目标测试虚拟机上用 `--check`、`bash -n` 与 sshd 日志复核，因此不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`-R 127.0.0.1:<REMOTE_PORT>:<LOCAL_HOST>:<LOCAL_PORT>` 是「远端监听、客户端回源」，且显式绑定地址不可省略**。`-R` 让服务端 sshd 在远端（服务端）指定地址端口监听，把来自访问者的 TCP 连接经 SSH 通道送回客户端，由客户端 `ssh` 进程去连接 `<LOCAL_HOST>:<LOCAL_PORT>`；`-N` 不执行远程命令、`-T` 不分配 TTY，会话只承担认证与转发。把绑定地址写成 `127.0.0.1` 而不是空值或 `*`，配合服务端 `GatewayPorts no`，才能让 `ss -lntp` 只出现 `127.0.0.1:<REMOTE_PORT>` 而不是 `0.0.0.0:<REMOTE_PORT>`。`ExitOnForwardFailure=yes` 使服务端拒绝转发或远端端口已被占用时 `ssh` 以非零退出而不是静默保持连接；不加该选项时脚本会误判「会话仍在运行」而实际上转发面已失效。
2. **`ssh -G -F <SSH_CONFIG> <SSH_ALIAS>` 的预检不能只看退出码**。`ssh -G` 对未在配置中定义的别名也会成功退出 0，并输出 `hostname <SSH_ALIAS>` 等默认值；因此脚本逐项比对 `hostname`、`port`、`user`、`batchmode`、`exitonforwardfailure`、`stricthostkeychecking` 三个布尔开关，以及 `identityfile`、`userknownhostsfile` 的全部 token 是否与配置值一致，任一不符退出 3（`E_VERIFY`）。同时注意实际连接命令的目标是 `<SSH_USER>@<SSH_HOST>` 而非 `<SSH_ALIAS>`：`Host` 块必须写成 `Host <SSH_ALIAS> <SSH_HOST>` 这类同时匹配别名与真实目标的模式，否则只在 `Host <SSH_ALIAS>` 中写的 `ProxyJump`/`IdentitiesOnly` 等不会作用于实际连接；连接命令中显式 `-o` 参数优先级高于配置文件，预检用来保证配置文件本身可解析且语义一致，不替代命令行的显式安全选项。
3. **`BatchMode=yes` + `StrictHostKeyChecking=yes` 把自动化失败变成确定性失败**。非交互环境下口令、密钥 passphrase 与未知主机密钥提示都会被 `BatchMode` 直接拒绝，表现为退出 255 与 `Permission denied`；未知主机密钥或主机密钥变更在 `StrictHostKeyChecking=yes` 下直接失败并提示 `Host key verification failed` 或 `REMOTE HOST IDENTIFICATION HAS CHANGED`，不会写入 `known_hosts`。靶场需提前用 `ssh-keyscan` 或从测试 sshd 主机公钥生成 `<KNOWN_HOSTS>` 并核对指纹；测试私钥应无 passphrase（只在隔离靶场使用临时密钥，`ssh-keygen -t ed25519 -N "" -f <SSH_KEY>`），且权限必须恰为 `0600`——ssh 对组/其他可读的私钥会直接报 `UNPROTECTED PRIVATE KEY FILE` / `are too open` 拒绝使用，本脚本在启动预检就会以 `E_VERIFY` 拦下，防止把权限问题误判成网络故障。
4. **服务端 sshd 与 `authorized_keys` 必须同时收紧远程转发，两边限制缺一不可**。sshd 侧在 `Match User <SSH_USER>` 块中设 `AllowTcpForwarding remote`（只放行远程转发，禁止本地 `-L` 与动态转发）、`GatewayPorts no`（强制监听在回环而非全部网卡）、`PermitListen 127.0.0.1:<REMOTE_PORT>`（仅允许客户端请求这一个监听地址与端口）、`PubkeyAuthentication yes` 与 `PasswordAuthentication no`（仅测试公钥），可再加 `ClientAliveInterval 15`/`ClientAliveCountMax 3` 与 `AllowAgentForwarding no`、`X11Forwarding no`。`authorized_keys` 行使用 `restrict,port-forwarding,permitlisten="127.0.0.1:<REMOTE_PORT>"`（`restrict` 先关闭全部能力，再用 `port-forwarding` 重新只放开转发，`permitlisten` 限定监听地址端口），并加 `from="127.0.0.1"`（单机回环靶场；双机时写客户端隔离网卡地址，不写公网段）。如果只写 `restrict` 忘了 `port-forwarding`，或 `PermitListen` 与客户端请求的端口不一致，服务端会拒绝转发；在 `ExitOnForwardFailure=yes` 下客户端 `ssh` 以 255 退出并在 stderr 出现 `remote port forwarding failed` / `administratively prohibited` 类关键字，脚本归入 forward 分支持续重连。若 `GatewayPorts yes` 或丢了显式 `127.0.0.1` 绑定，`ss -lntp` 会暴露 `0.0.0.0:<REMOTE_PORT>` 或 `*:<REMOTE_PORT>`，属于配置漂移而非正常状态。
5. **退出码 255 的几种原因必须结合受控 stderr 关键字区分，日志不记录原始 stderr**。`ssh` 把连接超时、连接拒绝、认证失败、主机密钥失败、远程转发失败统一以 255 结束；脚本把 `ssh` 的 stderr 重定向到 `0600` 临时文件，仅用固定正则归类为 `auth`（`E_AUTH`，rc=4）、`hostkey`（`E_VERIFY`，rc=3）、`forward`（`E_NET`，rc=2）、`network`（`E_NET`，rc=2）或兜底 `unknown255`（`E_NET`，rc=2），日志只写固定原因文本，不把可能包含路径、主机名或环境细节的原始 stderr 拼进日志。无论哪一类都走重连；`forward` 多由远端端口占用或 `PermitListen` 拒绝引起，需修服务端原因，单靠退避重连不会恢复；`auth`/`hostkey` 通常不会自行恢复，计数到阈值后仅保留 DEBUG 级记录，避免日志与告警被刷屏。
6. **退避是「基值封顶、再加 ±20% 抖动」的整秒级节奏**。首次退出后休眠 `<RECONNECT_MIN>`（默认 2 秒），每次连续失败把基值翻倍直到 `<RECONNECT_MAX>`（默认 60 秒），每次休眠的实际秒数为 `base × (100 ± 20) / 100` 并向 1 秒取整下限（整数除法向下取整，短基值时抖动粒度约 1 秒）；抖动在封顶后施加，因此实际 sleep 可在 `0.8×base` 到 `1.2×base` 之间，基值为上限时可能短暂超过 `<RECONNECT_MAX>`。会话持续达到 `STABLE_SECONDS`（脚本常量 60 秒）才判定稳定并复位基值与认证失败计数；因此短命但已认证的连接（例如建立 10 秒后网络断开）不会立即复位告警计数，这是为避免不稳定链路反复重置导致的告警抖动。实际重连间隔还受 `ServerAliveInterval=20`、`ServerAliveCountMax=3`（约 60 秒无响应判定断线）与 `ConnectTimeout=10`（TCP/握手超时）影响。
7. **认证/主机密钥连续失败阈值与「停止告警」语义**。脚本常量 `AUTH_FAIL_LIMIT=5`（不新增占位符）：连续 `auth`/`hostkey` 失败第 1–4 次各记一条 `WARN auth.fail` 与 `WARN tunnel.exit`；第 5 次记 `ERROR auth.alert_suppressed`（阈值提示）并仍记该次 `WARN tunnel.exit`，随后置 `auth_alert_suppressed=1`；第 6 次起 `tunnel.exit` 与 `auth.fail_suppressed` 均降为 `DEBUG`，不再产生 WARN/ERROR 级告警，但循环与退避继续。非认证失败（网络/转发）不清零认证计数；只有在会话稳定 ≥60 秒或 `ssh` 正常以 0 退出且持续 >0 秒时才复位认证计数与抑制标志。需要恢复告警可修正密钥/known_hosts 后让会话稳定一次，或重启脚本（systemd 重启或手工重新执行）。
8. **`set -Eeuo pipefail`、后台子进程与 `trap` 的配合**。脚本把 `ssh` 与 `sleep` 都放后台并 `wait`，`INT`/`TERM`/`HUP` trap 调用统一清理函数向子进程发 `SIGTERM` 并回收，`EXIT` trap 删除 `mktemp` 创建的 stderr 临时文件、按原退出码退出，`ERR` trap 把未预期命令失败归为 `E_INTERNAL` 退出 2。这样 systemd `stop`（默认向控制组发 SIGTERM）或终端 Ctrl-C 都能在退避 sleep 期间立即停止，不会留下孤儿 `ssh`；脚本收到信号按正常停止记 `signal.stop` 并退出 0，不把「管理员停止」误报为隧道故障。修改脚本时不要去掉 `trap - ERR EXIT ...` 与 `set +e` 的清理前置保护，否则清理函数内日志/删除失败会递归触发 ERR trap。
9. **配置合并、严格 JSON 与校验顺序**。合并优先级为命令行 > `CSKF_*` 环境变量 > JSON 字段（路径由 `--config` > `CSKF_CONFIG` > `./cskf.json` 解析）> 脚本默认值；空字符串环境变量或 JSON 字符串字段视为未设置，保留低层值。JSON 以 jq 解析：BOM、语法错误、顶层非对象退出 3（`E_JSON`），已知字段类型不符（数字写字符串、字符串写数字、布尔/null）退出 3（`E_VERIFY`），未知字段只统计数量并记一条 `WARN config.unknown_fields`，不打印字段名或值；主机/用户/别名格式、端口越界、`reconnect_max < reconnect_min`、枚举非法退出 1（`E_ARG`）；`ssh_config`/`known_hosts`/`ssh_key` 缺失或 `known_hosts` 为空退出 1，不可读或日志文件不可写退出 4（`E_PERM`），私钥权限非 `0600` 退出 3（`E_VERIFY`）。
10. **路径与注入边界**。所有 `ssh` 参数以 Bash 数组元素传递，不拼成命令行交给 `eval` 或 `bash -c`；包含空白、换行或超过 260 字符的路径在预检拒绝，主机/用户/别名只允许字母数字开头加 `._-`，端口与退避参数只允许十进制数字并用 `10#` 避免前导零被当八进制；`--config` 等路径不允许以 `-` 开头，防止被 `jq`/`ssh` 当作选项。`<LOCAL_HOST>` 只接受 IPv4 或主机名（不含冒号），避免 IPv6 冒号破坏 `-R` 四段语法；单机回环靶场保持 `<REMOTE_PORT>` 与 `<LOCAL_PORT>` 不同（默认 18080 与 8080），否则同一主机上远端监听端口会与客户端回源目标相互干扰。

## 配置、占位符与日志

占位符沿用 D02 第 2 节与 R-C2X-107 清单行，只列本卡用到的项：D02 固定表内为 `<LOCAL_PORT>`、`<CONFIG_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>`；清单行特有的 `<SSH_CONFIG>`、`<KNOWN_HOSTS>`、`<SSH_KEY>`、`<SSH_USER>`、`<SSH_HOST>`、`<SSH_PORT>`、`<SSH_ALIAS>`、`<REMOTE_PORT>`、`<LOCAL_HOST>`、`<RECONNECT_MIN>`、`<RECONNECT_MAX>` 属于卡内声明（跨卡复用前应由维护者登记 D02/D18，本卡不改公共表）。脚本无编译期宏，四层优先级为「命令行 > `CSKF_*` 环境变量 > JSON 字段（`--config` > `CSKF_CONFIG` > `./cskf.json`）> 脚本顶部 `CFG_*` 默认值」。

| 占位符 | 来源、类型与默认值 | JSON 字段 | 环境变量（D02 注入） | 命令行 / 脚本默认层 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<SSH_CONFIG>` | 清单行，path，默认 `/etc/cskf-tunnel/ssh_config` | `ssh_config` | `CSKF_SSH_CONFIG` | `--ssh-config` | 传给 `ssh -F` 与 `ssh -G -F` 的配置文件；必须存在、可读、无空白；其中须定义同时匹配 `<SSH_ALIAS>` 与 `<SSH_HOST>` 的 `Host` 块 |
| `<KNOWN_HOSTS>` | 清单行，path，默认 `/etc/cskf-tunnel/known_hosts` | `known_hosts` | `CSKF_KNOWN_HOSTS` | `--known-hosts` | `-o UserKnownHostsFile=<KNOWN_HOSTS>`；必须存在、可读且非空（预置测试主机公钥）；`ssh -G` 的 `userknownhostsfile` 须包含该路径 |
| `<SSH_KEY>` | 清单行，path，默认 `/etc/cskf-tunnel/id_ed25519_lab` | `ssh_key` | `CSKF_SSH_KEY` | `--ssh-key` | 专用测试私钥；必须为普通文件、可读且权限恰为 `0600`；只传路径不读内容进日志或命令行参数以外的位置；`ssh -G` 的 `identityfile` 须包含该路径 |
| `<SSH_USER>` | 清单行，string，默认 `cskf-tunnel` | `ssh_user` | `CSKF_SSH_USER` | `--ssh-user` | 服务端专用测试账号；`[A-Za-z0-9][A-Za-z0-9._-]{0,63}`；不得以 `-` 开头；`ssh -G` 的 `user` 须一致 |
| `<SSH_HOST>` | 清单行，host，默认 `127.0.0.1` | `ssh_host` | `CSKF_SSH_HOST` | `--ssh-host` | 测试跳板机地址；IPv4 或主机名（不含冒号），仅回环或隔离网段；`ssh -G` 的 `hostname` 须一致 |
| `<SSH_PORT>` | 清单行，uint16，默认 `2222` | `ssh_port` | `CSKF_SSH_PORT` | `--ssh-port` | 测试 sshd 监听端口，1–65535；默认 2222 避免占用宿主机 22；`ssh -G` 的 `port` 须一致 |
| `<SSH_ALIAS>` | 清单行，string，默认 `cskf-tunnel-lab` | `ssh_alias` | `CSKF_SSH_ALIAS` | `--ssh-alias` | 仅用于 `ssh -G -F <SSH_CONFIG> <SSH_ALIAS>` 预检的 `Host` 别名字；不得以 `-` 开头；实际连接目标仍是 `<SSH_USER>@<SSH_HOST>` |
| `<REMOTE_PORT>` | 清单行，uint16，默认 `18080` | `remote_port` | `CSKF_REMOTE_PORT` | `--remote-port` | 跳板机侧 `127.0.0.1:<REMOTE_PORT>` 远程监听端口，1–65535；须与服务端 `PermitListen`、`permitlisten` 完全一致 |
| `<LOCAL_HOST>` | 清单行，host，默认 `127.0.0.1` | `local_host` | `CSKF_LOCAL_HOST` | `--local-host` | 客户端 `ssh` 进程在转发时连接的目标主机；IPv4 或主机名（不含冒号）；单机靶场为客户端回环 |
| `<LOCAL_PORT>` | D02 2.6，uint16，默认 `8080` | `local_port` | `CSKF_LOCAL_PORT` | `--local-port` | 客户端回源目标端口，1–65535；靶场中对应自建测试服务，`ssh` 仅在访问者连接 `<REMOTE_PORT>` 时才连接它 |
| `<RECONNECT_MIN>` | 清单行，uint，默认 `2` | `reconnect_min` | `CSKF_RECONNECT_MIN` | `--reconnect-min` | 首次重连休眠基值与复位值，1–3600 秒；实际首次休眠加 ±20% 抖动 |
| `<RECONNECT_MAX>` | 清单行，uint，默认 `60` | `reconnect_max` | `CSKF_RECONNECT_MAX` | `--reconnect-max` | 退避基值封顶上限，1–86400 秒且须 ≥ `<RECONNECT_MIN>`；连续失败翻倍到该值后保持，再施加 ±20% 抖动 |
| `<CONFIG_FILE>` | D02 2.4，path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置入口；≤1 MiB、UTF-8 无 BOM、顶层对象；显式指定但不存在退出 1（`E_ARG`） |
| `<LOG_FILE>` | D02 2.4，path，默认 `./cskf.jsonl` | `log_file` | `CSKF_LOG_FILE` | `--log-file` | 脚本 JSONL 日志追加目标；`-` 表示 stderr；创建时 `umask 077` 生成 0600，已有文件权限非 600 时尝试收紧为 600，失败退出 4；不是 sshd 或 ssh 自身日志 |
| `<LOG_LEVEL>` | D02 2.4，enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | 脚本日志过滤级别 `DEBUG`/`INFO`/`WARN`/`ERROR`；`--help` 与 `--check` 的 stdout 摘要不受其影响 |

隔离靶场 `cskf.json` 示例（合法 JSON，无注释与尾随逗号；只含本卡字段；默认全部回环地址与示意路径，端口与退避为靶场默认值）：

```json
{
  "ssh_config": "/etc/cskf-tunnel/ssh_config",
  "known_hosts": "/etc/cskf-tunnel/known_hosts",
  "ssh_key": "/etc/cskf-tunnel/id_ed25519_lab",
  "ssh_user": "cskf-tunnel",
  "ssh_host": "127.0.0.1",
  "ssh_port": 2222,
  "ssh_alias": "cskf-tunnel-lab",
  "remote_port": 18080,
  "local_host": "127.0.0.1",
  "local_port": 8080,
  "reconnect_min": 2,
  "reconnect_max": 60,
  "log_file": "./cskf.jsonl",
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；示例不含真实域名、公网地址、密钥或凭据，测试后删除，不提交入库；`ssh_config`/`known_hosts`/`ssh_key` 指向的文件需按靶场路径准备并满足权限要求。
检测/噪声：读取 JSON 只产生本机文件读访问；`config.loaded` 日志只记合并后的非敏感主机、端口、退避范围与日志级别，不打印配置原文、私钥路径内容或 ssh 原始输出；`config.unknown_fields` 只记未知字段数量。

脚本按 D02 第 4 节输出 JSON Lines（UTF-8 无 BOM、每行一个完整对象 ≤4 KiB、不美化、不写 `null`）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `sshtunnel`）、`event`、`session_id`（本卡无会话标识恒为 `""`）、`task_id`（恒为 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符，反斜杠/引号转义、控制字符剔除），可选 `err`、`remote_addr`、`duration_ms`，不新增扩展字段。事件名：`config.loaded`、`config.unknown_fields`、`preflight.ok`、`preflight.ssh_config`、`ssh.version`、`jq.version`、`tunnel.ready`、`tunnel.loop`、`tunnel.start`、`tunnel.exit`、`backoff.sleep`、`auth.fail`、`auth.fail_suppressed`、`auth.alert_suppressed`、`reconnect.reset`、`signal.stop`、`cleanup`、`fatal`。下列为**虚构的成功/失败流程示意输出**（时间戳、耗时与账号均为示意值，不是实测记录）：

```jsonl
{"ts":"2026-12-23T08:00:00.101Z","level":"INFO","component":"sshtunnel","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: user=cskf-tunnel host=127.0.0.1 port=2222 remote=127.0.0.1:18080 local=127.0.0.1:8080 backoff=2..60s log_level=INFO check=0"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"sshtunnel","event":"preflight.ok","session_id":"","task_id":"","rc":0,"msg":"preflight checks passed: alias=cskf-tunnel-lab","remote_addr":"127.0.0.1:2222"}
{"ts":"2026-12-23T08:00:00.180Z","level":"INFO","component":"sshtunnel","event":"tunnel.start","session_id":"","task_id":"","rc":0,"msg":"ssh tunnel attempt=1","remote_addr":"127.0.0.1:2222"}
{"ts":"2026-12-23T08:00:12.210Z","level":"WARN","component":"sshtunnel","event":"tunnel.exit","session_id":"","task_id":"","rc":2,"msg":"ssh exited status=255 kind=forward duration=12s","err":"E_NET: remote port forwarding failed or denied","remote_addr":"127.0.0.1:2222","duration_ms":12030}
{"ts":"2026-12-23T08:00:12.215Z","level":"INFO","component":"sshtunnel","event":"backoff.sleep","session_id":"","task_id":"","rc":0,"msg":"sleeping 2s before reconnect (base=2s)"}
{"ts":"2026-12-23T08:00:14.320Z","level":"WARN","component":"sshtunnel","event":"auth.fail","session_id":"","task_id":"","rc":4,"msg":"auth/hostkey failure count=1","err":"E_AUTH: authentication failed","remote_addr":"127.0.0.1:2222"}
{"ts":"2026-12-23T08:00:26.910Z","level":"ERROR","component":"sshtunnel","event":"auth.alert_suppressed","session_id":"","task_id":"","rc":4,"msg":"auth/hostkey failures reached 5; further alerts suppressed","err":"E_AUTH: authentication failed","remote_addr":"127.0.0.1:2222"}
```
条件：仅在隔离靶场运行脚本时查看；日志目标为 0600 文件或 stderr，用完删除且不提交；每行可用 `jq -c .` 校验，`rc` 只取 0–4，`duration_ms` 为本次 ssh 会话持续毫秒数；认证失败第 6 次起只写 `DEBUG` 级 `tunnel.exit`/`auth.fail_suppressed`。
检测/噪声：这是脚本自产记录，不是 sshd、sshd 审计日志、内核或流量侧遥测，不能单独作为「隧道已建立或转发成功」的证据；真实证据需结合服务端 `sshd` 日志、`ss -lntp` 监听与目标侧连接记录交叉核对。日志不写私钥内容、`known_hosts` 内容或 ssh 原始 stderr 全文。

| 退出码 | 短码 | 触发场景（`reverse_ssh_tunnel.sh` 进程实际返回） | 与重连日志 rc 的区别 |
| --- | --- | --- | --- |
| 0 | `E_OK` | `--help`；`--check` 预检通过；收到 `INT`/`TERM`/`HUP` 后经 `trap` 清理并正常停止 | 主循环内单次 ssh 正常退出记 `tunnel.exit rc=0` 但进程继续常驻，不退出 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知选项、缺值或位置参数；显式 `--config`/`CSKF_CONFIG` 指向文件不存在；JSON 路径非普通文件或以 `-` 开头；主机/用户/别名格式不符；端口或退避越界、`reconnect_max < reconnect_min`、`log_level` 非枚举；`ssh_config`/`known_hosts`/`ssh_key` 缺失、`known_hosts` 为空或 `log_file` 为目录；`ssh`/`jq`/`tr` 等必需工具缺失（`E_NOT_FOUND`） | 运行期 `forward`/`network` 失败的日志 `rc=2`、认证失败 `rc=4` 只影响日志与分类，不改变常驻进程退出码 |
| 2 | `E_INTERNAL` | 未预期 shell 命令失败（ERR trap）；`mktemp` 创建 `0600` 临时文件失败或其他非权限类内部错误 | `ssh` 连接超时/拒绝/重置与 `ConnectTimeout=10`、`ServerAlive` 判定断线在工具返回 255 后记日志 `rc=2`（`E_NET`）并重连，不使脚本退出 |
| 3 | `E_JSON` / `E_VERIFY` | JSON BOM、语法错误、空文件、顶层非对象（`E_JSON`）；已知字段 JSON 类型不符；jq <1.7 或版本无法解析；OpenSSH 客户端主版本 <9 或版本串无法识别；私钥权限非 `0600`；`ssh -G` 失败或 `hostname`/`port`/`user`/布尔开关/`identityfile`/`userknownhostsfile` 与配置不符（`E_VERIFY`） | 主机密钥校验失败在运行期日志中为 `rc=3`（`E_VERIFY`）并计入认证阈值，不使脚本立即退出 |
| 4 | `E_PERM` | 配置文件、`known_hosts`、`ssh_config`、`ssh_key` 不可读；`log_file` 不可写或权限无法收紧到 0600；`stat` 读取配置元数据被拒（`E_PERM`） | 运行期公钥认证失败日志为 `rc=4`（`E_AUTH`）并计入阈值；脚本继续退避重连，不直接返回 4 |

构建：无需编译；将 `## 代码单元` 中 11 段按段序拼合（保留段 1 的 shebang，去掉各段段标注注释行后即为完整文件，也可原样保存后由 `bash` 解释执行），保存为 `reverse_ssh_tunnel.sh`（UTF-8 无 BOM、LF 换行）并 `chmod 0700 reverse_ssh_tunnel.sh`；运行环境依赖 Bash 5.x、OpenSSH 9.x 客户端、jq 1.7+、GNU coreutils 与 awk/sed/grep，脚本与配置均不提交私钥、日志或测试数据。

校验：`bash -n reverse_ssh_tunnel.sh && bash reverse_ssh_tunnel.sh --check --config <CONFIG_FILE>`（`bash -n` 只做语法检查；`--check` 依次执行依赖/版本检查、配置合并校验、`ssh -G -F <SSH_CONFIG> <SSH_ALIAS>` 有效参数核对，不创建临时文件、不连接跳板机，期望 stdout 出现 `check ok:` 且退出码 0）。

## 代码单元

脚本 `reverse_ssh_tunnel.sh` 按职责分为 11 段，下方每段依次给出解析、代码块与 `条件：`/`检测/噪声：` 两行；各段按源码顺序排列，按段序拼合（去掉各段首部的段标注注释行）即为可通过 `bash -n` 的完整脚本。段 1 保留 shebang 在首行以支持直接执行。

### 1. 文件头、全局默认值、字段映射与常量

本段声明 `reverse_ssh_tunnel.sh` 的 shebang、`set -Eeuo pipefail`、`umask 077`、清单行占位符对应的默认值、JSON 字段与类型表、命令行映射、运行期全局状态与常量。所有默认值只取回环靶场示例；`KNOWN_FIELDS` 保存字段类型供 JSON 提取区分类型错误，`CLI_FLAGS` 把选项映射到字段名，`AUTH_FAIL_LIMIT`/`STABLE_SECONDS` 为脚本常量不新增占位符。

```bash
#!/usr/bin/env bash
# reverse_ssh_tunnel.sh 第 1/11 段：文件头、全局默认值、字段映射与常量
# 用途：在授权隔离靶场内以 OpenSSH 客户端维持反向远程转发隧道；本脚本只做
#       配置合并、预检、单会话 ssh 启停与指数退避重连，不实现 SSH 协议。
# 输入：--config/CSKF_CONFIG（JSON 四层合并）、CSKF_* 环境变量与命令行选项。
# 依赖：Bash 5.x、OpenSSH 9.x 客户端（ssh -G）、jq 1.7+、GNU coreutils、awk/sed/grep。
# 输出：JSON Lines 日志（D02 第 4 节，component=sshtunnel）与进程退出码 0-4；
#       标准输出仅在 --help 与 --check 时打印摘要。不写真实地址、密钥与凭据内容。
set -Eeuo pipefail
umask 077

readonly SCRIPT_NAME="reverse_ssh_tunnel.sh"
readonly COMPONENT="sshtunnel"
# AUTH_FAIL_LIMIT 是认证/主机密钥连续失败告警阈值（5 次），达到后仅保留调试日志。
readonly AUTH_FAIL_LIMIT=5
# STABLE_SECONDS 是判定会话稳定的最短持续秒数（60 秒），达到后复位退避与失败计数。
readonly STABLE_SECONDS=60
# MAX_CFG_BYTES 对应 D02 配置文件上限 1 MiB，防止 jq 读入异常大文件。
readonly MAX_CFG_BYTES=1048576

# 默认配置同时充当命令行 > 环境变量 > JSON > 默认值的最后一层，全部只取回环靶场值。
CFG_SSH_CONFIG="/etc/cskf-tunnel/ssh_config"
CFG_KNOWN_HOSTS="/etc/cskf-tunnel/known_hosts"
CFG_SSH_KEY="/etc/cskf-tunnel/id_ed25519_lab"
CFG_SSH_USER="cskf-tunnel"
CFG_SSH_HOST="127.0.0.1"
CFG_SSH_PORT="2222"
CFG_SSH_ALIAS="cskf-tunnel-lab"
CFG_REMOTE_PORT="18080"
CFG_LOCAL_HOST="127.0.0.1"
CFG_LOCAL_PORT="8080"
CFG_RECONNECT_MIN="2"
CFG_RECONNECT_MAX="60"
CFG_LOG_FILE="./cskf.jsonl"
CFG_LOG_LEVEL="INFO"

# KNOWN_FIELDS 的值保存字段类型（string/uint），供 JSON 提取时区分类型错误与语法错误。
# KNOWN_FIELD_ORDER 固定遍历顺序，保证未知字段计数与配置合并顺序稳定可复现。
declare -a KNOWN_FIELD_ORDER=(
  ssh_config known_hosts ssh_key ssh_user ssh_host ssh_port ssh_alias
  remote_port local_host local_port reconnect_min reconnect_max log_file log_level
)
declare -A KNOWN_FIELDS=(
  [ssh_config]=string [known_hosts]=string [ssh_key]=string
  [ssh_user]=string [ssh_host]=string [ssh_port]=uint
  [ssh_alias]=string [remote_port]=uint [local_host]=string
  [local_port]=uint [reconnect_min]=uint [reconnect_max]=uint
  [log_file]=string [log_level]=string
)
# CLI_FLAGS 把非凭据命令行参数映射到 JSON 字段名；--config/--check/--help 单独处理。
declare -A CLI_FLAGS=(
  [--ssh-config]=ssh_config [--known-hosts]=known_hosts [--ssh-key]=ssh_key
  [--ssh-user]=ssh_user [--ssh-host]=ssh_host [--ssh-port]=ssh_port
  [--ssh-alias]=ssh_alias [--remote-port]=remote_port [--local-host]=local_host
  [--local-port]=local_port [--reconnect-min]=reconnect_min
  [--reconnect-max]=reconnect_max [--log-file]=log_file [--log-level]=log_level
)
# CLI_VALUES 只保存命令行显式给出的字段值，空字符串表示该层未提供，避免覆盖下层。
declare -A CLI_VALUES=()
CLI_CONFIG_PATH=""
CLI_CHECK_MODE=0

# 运行期全局状态：日志目标在配置合并前先指向 stderr，配置校验后由 init_logging 切换。
LOG_TARGET="stderr"
LOG_LEVEL_NUM=1
JSON_UNKNOWN_COUNT=0
SSH_G_OUTPUT=""
SSH_CHILD_PID=""
SLEEP_PID=""
SSH_STDERR_FILE=""
SHUTDOWN_REQUESTED=0
ERR_HANDLED=0
CLEANUP_LOGGED=0
SSH_LAST_STATUS=0
SSH_LAST_DURATION=0
declare -a SSH_CMD=()
# 退出分类结果由 classify_ssh_result 写入，主循环据此决定计数、复位与日志 rc。
CLASSIFY_KIND="ok"
CLASSIFY_RC=0
CLASSIFY_SHORT="E_OK"
CLASSIFY_REASON="session ended normally"
```
条件：见卡头前提；本段另需以 Bash 5.x 解释执行（支持 nameref、关联数组与 `${var^^}`），脚本须保存为 UTF-8 无 BOM、LF 换行；段标注注释行位于 shebang 之后，拼合时可删。
检测/噪声：无独立行为，随主流程（参数解析、配置合并、预检与重连循环）触发；本段只有 shell 选项、静态变量与函数后续依赖的声明，不产生文件、进程或网络事件。

### 2. 命令行解析与帮助输出

本段实现 `usage` 与 `parse_args`，支持 `--config`、`--check`、`--help` 与 14 个字段选项（每个选项一一映射到 `CLI_VALUES` 的 JSON 字段名）。缺值、空值、未知选项或位置参数直接 `die(1, E_ARG)`；`--help` 打印用法后退出 0，不读配置、不建文件。

```bash
# reverse_ssh_tunnel.sh 第 2/11 段：命令行解析与帮助输出
# usage：向 stdout 打印脚本选项、占位符说明与 D02 四层合并顺序；无输入返回值。
usage() {
  cat <<'EOF'
reverse_ssh_tunnel.sh (R-C2X-107, isolated lab only)
  --config <file>           JSON config path (CLI > CSKF_CONFIG > ./cskf.json)
  --check                   preflight only: merge, validate, ssh -G; no tunnel
  --ssh-config <path>       ssh_config path for -F and ssh -G
  --known-hosts <path>      UserKnownHostsFile path (pre-populated, non-empty)
  --ssh-key <path>          private key path (regular file, mode 0600)
  --ssh-user <user>         test SSH user
  --ssh-host <host>         test SSH server (loopback or lab address only)
  --ssh-port <port>         sshd port, 1..65535
  --ssh-alias <alias>       Host alias checked by ssh -G
  --remote-port <port>      remote loopback listen port, 1..65535
  --local-host <host>       target host reached from the client side
  --local-port <port>       target port reached from the client side
  --reconnect-min <sec>     initial/capped backoff base, 1..3600
  --reconnect-max <sec>     maximum backoff base, 1..86400
  --log-file <path|->       JSONL log path; '-' means stderr
  --log-level <level>       DEBUG|INFO|WARN|ERROR
  --help                    print this message
EOF
}

# parse_args：顺序解析 argv，把字段值写入 CLI_VALUES，把 --config 写入 CLI_CONFIG_PATH。
# 输入为脚本参数列表；未知参数、缺值、空值或位置参数统一 die(1, E_ARG) 退出，无返回值。
parse_args() {
  local flag="" field="" val=""
  # 循环消费每个参数；shift 前先确认剩余参数足够取到值。
  while (( $# > 0 )); do
    flag="$1"
    case "$flag" in
      --help|-h)
        # 帮助路径不读取配置、不创建文件，直接退出 0（--help 输出只到 stdout）。
        usage
        exit 0
        ;;
      --check)
        # --check 只做预检，不进入隧道主循环。
        CLI_CHECK_MODE=1
        shift
        ;;
      --config)
        # --config 缺值属于参数错误，不能等到读取文件时才报 E_ARG。
        if (( $# < 2 )) || [[ -z "${2:-}" ]]; then
          die 1 "E_ARG" "--config requires a non-empty value"
        fi
        CLI_CONFIG_PATH="$2"
        shift 2
        ;;
      --ssh-config|--known-hosts|--ssh-key|--ssh-user|--ssh-host|--ssh-port|--ssh-alias|--remote-port|--local-host|--local-port|--reconnect-min|--reconnect-max|--log-file|--log-level)
        # 选项名到字段名的映射来自 CLI_FLAGS；未出现在映射中的选项不会进入本分支。
        field="${CLI_FLAGS[$flag]:-}"
        if (( $# < 2 )) || [[ -z "${2:-}" ]]; then
          die 1 "E_ARG" "${flag} requires a non-empty value"
        fi
        val="$2"
        CLI_VALUES["$field"]="$val"
        shift 2
        ;;
      --*)
        # 拒绝未知长选项，防止拼写错误被忽略后静默使用默认值。
        die 1 "E_ARG" "unknown option"
        ;;
      *)
        # 本脚本不接收位置参数（主机与用户必须走选项或配置）。
        die 1 "E_ARG" "unexpected positional argument"
        ;;
    esac
  done
}
```
条件：见卡头前提；本段另需执行环境能向 stdout 写用法、向 stderr 写兜底 JSONL 日志；`--help` 在任何配置读取前退出 0。
检测/噪声：解析阶段只读 argv，不读取配置文件、不创建临时文件、不发起网络连接；错误参数只写一条不包含参数原值的 `fatal` JSONL 到 stderr，避免把误传的路径或值写进日志。

### 3. 路径归一化、严格 JSON 提取与四层配置合并

本段实现 `abs_path`、`json_extract`、`set_config_field`、`load_json_layer` 与 `load_config`：以 jq 1.7+ 读取 JSON（检查 1 MiB 上限、UTF-8 BOM、语法、顶层对象、已知字段类型），再按环境变量层与命令行层覆盖默认值。未知顶层字段只计数；显式配置文件缺失、目录/无权限、超限、BOM 或语法错误按 D02 退出码分流。

```bash
# reverse_ssh_tunnel.sh 第 3/11 段：路径归一化、严格 JSON 提取与四层配置合并
# abs_path：把输入路径转换为绝对规范路径；realpath -m 允许目标尚不存在（日志文件），
#           失败时原样返回，供后续专用函数校验存在性与权限；输入输出均为单行字符串。
abs_path() {
  local raw="$1" out=""
  # realpath -m 只解析可解析部分，不要求末级路径已存在，适合日志文件等预检路径。
  if out=$(realpath -m -- "$raw" 2>/dev/null) && [[ -n "$out" ]]; then
    printf '%s' "$out"
  else
    printf '%s' "$raw"
  fi
}

# json_extract：从 JSON 文件顶层提取单个已知字段；输入 key/kind/path，成功输出标量文本，
#               字段不存在输出空串；jq 语法错误或字段类型不符返回非零退出码。
json_extract() {
  local key="$1" kind="$2" path="$3" expr=""
  # string 类型只接受 JSON 字符串；uint 类型要求非负整数（排除小数、负数、布尔与 null）。
  if [[ "$kind" == "string" ]]; then
    expr='if has($k) then .[$k] | if type == "string" then . else error("type") end else empty end'
  else
    expr='if has($k) then .[$k] | if (type == "number" and floor == . and . >= 0) then floor | tostring else error("type") end else empty end'
  fi
  # 路径以 '-' 开头在 load_json_layer 已被拒绝，因此这里把路径作为普通文件参数交给 jq。
  jq -r --arg k "$key" "$expr" "$path"
}

# set_config_field：把已合并的单字段字符串写入对应 CFG_* 全局变量；输入 key/value，
#                   未知 key 不写入（由未知字段计数处理），无返回值。
set_config_field() {
  local key="$1" value="$2"
  # 逐字段显式赋值，避免使用 eval 或动态变量名导致任意变量注入。
  case "$key" in
    ssh_config) CFG_SSH_CONFIG="$value" ;;
    known_hosts) CFG_KNOWN_HOSTS="$value" ;;
    ssh_key) CFG_SSH_KEY="$value" ;;
    ssh_user) CFG_SSH_USER="$value" ;;
    ssh_host) CFG_SSH_HOST="$value" ;;
    ssh_port) CFG_SSH_PORT="$value" ;;
    ssh_alias) CFG_SSH_ALIAS="$value" ;;
    remote_port) CFG_REMOTE_PORT="$value" ;;
    local_host) CFG_LOCAL_HOST="$value" ;;
    local_port) CFG_LOCAL_PORT="$value" ;;
    reconnect_min) CFG_RECONNECT_MIN="$value" ;;
    reconnect_max) CFG_RECONNECT_MAX="$value" ;;
    log_file) CFG_LOG_FILE="$value" ;;
    log_level) CFG_LOG_LEVEL="$value" ;;
    *) ;;
  esac
}

# load_json_layer：读取并校验 JSON 配置文件，覆盖默认层；输入路径与是否显式指定，
#                  默认文件缺失时跳过，显式缺失/非普通文件/无权限/超限/BOM/非对象均 die。
load_json_layer() {
  local cfg_path="$1" explicit="$2" size="0" head3="" top=""
  # 以 '-' 开头的路径会被 jq 当作选项，必须在任何 jq 调用前拒绝。
  if [[ -z "$cfg_path" || "$cfg_path" == -* ]]; then
    die 1 "E_ARG" "config path must be non-empty and not start with '-'"
  fi
  # 默认 ./cskf.json 不存在时跳过文件层；显式 --config 或 CSKF_CONFIG 缺失按 E_ARG。
  if [[ ! -e "$cfg_path" ]]; then
    if (( explicit == 1 )); then
      die 1 "E_ARG" "explicit config file not found"
    fi
    return 0
  fi
  # 配置文件必须是普通文件且可读，目录、设备文件与无权限路径都在解析前拒绝。
  if [[ ! -f "$cfg_path" ]]; then
    die 1 "E_ARG" "config path is not a regular file"
  fi
  if [[ ! -r "$cfg_path" ]]; then
    die 4 "E_PERM" "config file read denied"
  fi
  # 用 stat 读取字节数并限制在 1 MiB 内，防止 jq 读入超大配置。
  if ! size=$(stat -c %s -- "$cfg_path" 2>/dev/null); then
    die 4 "E_PERM" "cannot stat config file"
  fi
  if (( size > MAX_CFG_BYTES )); then
    die 3 "E_JSON" "config file exceeds 1 MiB"
  fi
  # 读取前三个字节的十六进制表示，命中 ef bb bf 即拒绝 UTF-8 BOM。
  head3=$(od -An -tx1 -N3 -- "$cfg_path" 2>/dev/null | tr -d ' \n' || true)
  if [[ "$head3" == "efbbbf" ]]; then
    die 3 "E_JSON" "UTF-8 BOM is not allowed in JSON config"
  fi
  # 先用 jq -e . 检查语法，再确认顶层类型为 object（JSON null/数组/标量同样拒绝）。
  if ! jq -e . "$cfg_path" >/dev/null 2>&1; then
    die 3 "E_JSON" "config is not valid JSON"
  fi
  top=$(jq -r 'type' "$cfg_path" 2>/dev/null || true)
  if [[ "$top" != "object" ]]; then
    die 3 "E_JSON" "JSON top level must be an object"
  fi
  # 逐字段按声明类型提取；提取失败归 E_VERIFY(3)，空字符串视为未设置保留默认值。
  local key="" kind="" raw=""
  for key in "${KNOWN_FIELD_ORDER[@]}"; do
    kind="${KNOWN_FIELDS[$key]}"
    if ! raw=$(json_extract "$key" "$kind" "$cfg_path" 2>/dev/null); then
      die 3 "E_VERIFY" "JSON field '${key}' has wrong type"
    fi
    if [[ -n "$raw" ]]; then
      set_config_field "$key" "$raw"
    fi
  done
  # 统计未知顶层字段数量，只记数量不记字段名与值，避免把误填的敏感值写进日志。
  local unknown_key=""
  JSON_UNKNOWN_COUNT=0
  while IFS= read -r unknown_key; do
    [[ -z "$unknown_key" ]] && continue
    # 用已知字段列表做字面匹配，避免把 JSON 键当作关联数组下标处理。
    if [[ " ${KNOWN_FIELD_ORDER[*]} " != *" ${unknown_key} "* ]]; then
      JSON_UNKNOWN_COUNT=$((JSON_UNKNOWN_COUNT + 1))
    fi
  done < <(jq -r 'keys[]' "$cfg_path" 2>/dev/null || true)
}

# load_config：执行 D02 四层合并：命令行 > CSKF_* 环境变量 > JSON 字段 > 脚本默认值。
#              输入为已解析的 CLI_* 全局状态；无返回值，失败由各层助手 die 退出。
load_config() {
  local cfg_path="./cskf.json" explicit=0 env_cfg="${CSKF_CONFIG:-}"
  # 入口路径优先级：--config > CSKF_CONFIG > ./cskf.json；前两者非空即视为显式指定。
  if [[ -n "$CLI_CONFIG_PATH" ]]; then
    cfg_path="$CLI_CONFIG_PATH"
    explicit=1
  elif [[ -n "$env_cfg" ]]; then
    cfg_path="$env_cfg"
    explicit=1
  fi
  # 第一层：JSON 文件（若存在）覆盖内置默认值。
  load_json_layer "$cfg_path" "$explicit"
  # 第二层：CSKF_<field> 环境变量非空时覆盖 JSON；空串不抹掉已有值。
  local key="" env_name="" val=""
  for key in "${KNOWN_FIELD_ORDER[@]}"; do
    env_name="CSKF_${key^^}"
    if [[ -v "$env_name" ]]; then
      val="${!env_name}"
      if [[ -n "$val" ]]; then
        set_config_field "$key" "$val"
      fi
    fi
  done
  # 第三层：命令行显式值最终覆盖环境变量与 JSON；--config 已单独处理不在 CLI_VALUES。
  if (( ${#CLI_VALUES[@]} > 0 )); then
    for key in "${!CLI_VALUES[@]}"; do
      set_config_field "$key" "${CLI_VALUES[$key]}"
    done
  fi
}
```
条件：见卡头前提；本段另需 jq 1.7+ 可用（版本在 `preflight_jq_version` 中核对）；JSON 字符串字段为空串时视为未设置，保留低层值；未知字段只计数。
检测/噪声：只读配置文件，不创建或修改文件、不联网；JSON 解析失败只输出不包含配置原文的 `fatal` JSONL 到 stderr（日志尚未初始化时）；读取配置在 auditd `open`/`openat` 规则中可能留下进程访问路径记录。

### 4. 配置格式、数值范围、路径与私钥权限校验

本段把合并后的字符串归一化并校验：主机/目标主机、SSH 用户、`ssh -G` 别名走正则校验；端口与退避参数走十进制无符号范围校验并去前导零；路径经 `realpath -m` 归一化后要求存在、可读、非空（`known_hosts`）；专用测试私钥强制为普通文件且权限恰为 `0600`。所有校验失败按 D02 退出码与短码 `die`，不进入预检与网络阶段。

```bash
# reverse_ssh_tunnel.sh 第 4/11 段：配置格式、数值范围、路径与私钥权限校验
# validate_uint：校验十进制无符号整数并写回目标全局变量；输入目标变量名、字段名、
#                上下界与原始文本，越界或非数字 die(1,E_ARG)，成功无返回值。
validate_uint() {
  local var_name="$1" field_name="$2" min="$3" max="$4" raw="$5"
  local -n target="$var_name"
  # 仅接受 1-10 位十进制数字，拒绝符号、小数、十六进制前缀与空白。
  if [[ ! "$raw" =~ ^[0-9]{1,10}$ ]]; then
    die 1 "E_ARG" "${field_name} must be a decimal integer"
  fi
  # 用 10# 强制十进制解释，避免前导零被 Bash 当作八进制导致 08 出错。
  local n=$((10#$raw))
  if (( n < min || n > max )); then
    die 1 "E_ARG" "${field_name} out of range ${min}..${max}"
  fi
  # 写回去掉前导零的规范十进制文本，供 ssh 参数与日志使用。
  target="$n"
}

# validate_token：用正则校验主机名/用户/别名等安全字符集并写回目标变量；输入目标变量名、
#                 字段名、正则与说明，失败 die(1,E_ARG)，成功无返回值。
validate_token() {
  local var_name="$1" field_name="$2" regex="$3" desc="$4"
  local -n target="$var_name"
  # 正则要求首字符为字母或数字，避免参数以 '-' 开头被 ssh/ssh -G 误当成选项。
  if [[ ! "$target" =~ $regex ]]; then
    die 1 "E_ARG" "${field_name} ${desc}"
  fi
}

# normalize_config_path：校验路径非空、≤260 字符、无空白并写回规范化绝对路径；
#                        输入目标变量名与字段名，失败 die(1,E_ARG)，成功无返回值。
normalize_config_path() {
  local var_name="$1" field_name="$2"
  local -n target="$var_name"
  local raw="$target"
  # 空路径、超长路径或含空白/换行的路径会破坏 ssh 参数与 ssh -G 分词，提前拒绝。
  if [[ -z "$raw" || ${#raw} -gt 260 ]]; then
    die 1 "E_ARG" "${field_name} path length invalid"
  fi
  if [[ "$raw" == *[[:space:]]* ]]; then
    die 1 "E_ARG" "${field_name} path must not contain whitespace"
  fi
  # 相对路径基于当前工作目录归一化，后续与 ssh -G 输出逐项比较。
  target=$(abs_path "$raw")
  if [[ -z "$target" ]]; then
    die 1 "E_ARG" "${field_name} path resolution failed"
  fi
}

# check_required_file：确认路径存在、是普通文件且可读；输入路径与标签，
#                      缺失/非普通文件 die(1,E_ARG)，不可读 die(4,E_PERM)。
check_required_file() {
  local path="$1" label="$2"
  if [[ ! -e "$path" ]]; then
    die 1 "E_ARG" "${label} not found"
  fi
  if [[ ! -f "$path" ]]; then
    die 1 "E_ARG" "${label} is not a regular file"
  fi
  if [[ ! -r "$path" ]]; then
    die 4 "E_PERM" "${label} read denied"
  fi
}

# check_private_key：在普通文件检查基础上核对专用私钥权限必须为 0600；
#                    输入私钥路径，权限不符 die(3,E_VERIFY)，避免 ssh 拒绝或权限过宽。
check_private_key() {
  local key_path="$1" mode=""
  check_required_file "$key_path" "ssh_key"
  # stat -L 跟随符号链接读取目标文件权限；读取失败时 mode 为空，按校验失败处理。
  mode=$(stat -L -c %a -- "$key_path" 2>/dev/null || true)
  if [[ "$mode" != "600" ]]; then
    die 3 "E_VERIFY" "ssh_key mode must be 0600 (got '${mode}')"
  fi
}

# validate_config：合并后配置的唯一校验入口；校验字符集、端口、退避范围、日志级别、
#                  路径与私钥权限，全部通过后无返回值，失败用对应 D02 短码 die。
validate_config() {
  # 字符集校验：主机/目标主机只允许 IPv4 或主机名，不允许冒号以免破坏 -R 四段语法。
  local host_re='^[A-Za-z0-9][A-Za-z0-9._-]{0,252}$'
  local user_re='^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$'
  local alias_re='^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$'
  validate_token CFG_SSH_HOST "ssh_host" "$host_re" "must be IPv4 or hostname"
  validate_token CFG_LOCAL_HOST "local_host" "$host_re" "must be IPv4 or hostname"
  validate_token CFG_SSH_USER "ssh_user" "$user_re" "must be a safe user name"
  validate_token CFG_SSH_ALIAS "ssh_alias" "$alias_re" "must be a safe Host alias"
  # 端口与退避参数：均按十进制无符号整数校验并规范化为无前导零形式。
  validate_uint CFG_SSH_PORT "ssh_port" 1 65535 "$CFG_SSH_PORT"
  validate_uint CFG_REMOTE_PORT "remote_port" 1 65535 "$CFG_REMOTE_PORT"
  validate_uint CFG_LOCAL_PORT "local_port" 1 65535 "$CFG_LOCAL_PORT"
  validate_uint CFG_RECONNECT_MIN "reconnect_min" 1 3600 "$CFG_RECONNECT_MIN"
  validate_uint CFG_RECONNECT_MAX "reconnect_max" 1 86400 "$CFG_RECONNECT_MAX"
  # 退避上限必须不小于下限，否则 double_backoff 的封顶语义无法成立。
  if (( CFG_RECONNECT_MAX < CFG_RECONNECT_MIN )); then
    die 1 "E_ARG" "reconnect_max must be >= reconnect_min"
  fi
  # 日志级别必须是 D02 第 4.1 节四个枚举之一。
  case "$CFG_LOG_LEVEL" in
    DEBUG|INFO|WARN|ERROR) ;;
    *) die 1 "E_ARG" "log_level must be DEBUG, INFO, WARN or ERROR" ;;
  esac
  # 文件类路径先做长度/空白检查并规范化；日志文件允许 '-' 表示 stderr，不做路径归一。
  normalize_config_path CFG_SSH_CONFIG "ssh_config"
  normalize_config_path CFG_KNOWN_HOSTS "known_hosts"
  normalize_config_path CFG_SSH_KEY "ssh_key"
  if [[ "$CFG_LOG_FILE" != "-" ]]; then
    normalize_config_path CFG_LOG_FILE "log_file"
  fi
  # 三个输入文件必须存在并可读；known_hosts 还必须非空（StrictHostKeyChecking=yes）。
  check_required_file "$CFG_SSH_CONFIG" "ssh_config"
  check_required_file "$CFG_KNOWN_HOSTS" "known_hosts"
  if [[ ! -s "$CFG_KNOWN_HOSTS" ]]; then
    die 1 "E_ARG" "known_hosts is empty; pre-populate the test host key"
  fi
  # 专用测试私钥必须是普通文件且权限恰为 0600；sshd 侧账号仅为本卡测试用户。
  check_private_key "$CFG_SSH_KEY"
}
```
条件：见卡头前提；本段另需 `realpath`/`stat`/`id` 所在的 GNU coreutils 可用；校验只读取文件元数据与路径，不读取私钥或 `known_hosts` 内容；`known_hosts` 须已由测试跳板机公钥预置。
检测/噪声：文件存在性与 `stat` 查询会在审计开启文件属性/访问规则时产生只读元数据事件，不修改权限或文件内容；私钥权限不符在启动阶段即失败，不会让 ssh 尝试使用权限过宽的密钥；无网络行为。

### 5. JSON Lines 日志、脱敏与受控退出

本段实现 D02 第 4 节的 JSON Lines 日志：`log_level_num` 把级别名映射为阈值，`utc_now` 生成 UTC 毫秒时间戳，`json_escape` 折叠控制字符并转义反斜杠与双引号，`emit_log` 按固定字段顺序输出到 stderr 或 0600 日志文件，`init_logging` 创建/收紧日志文件并设置阈值，`die` 输出 `fatal` 后带 D02 退出码退出。写入失败被吞掉，不改变业务退出码；日志内容不含私钥、配置原文或 ssh 原始 stderr。

```bash
# reverse_ssh_tunnel.sh 第 5/11 段：JSON Lines 日志、脱敏与受控退出
# log_level_num：把 D02 日志级别名映射为 0..3 阈值；输入级别名，返回数字，未知值返回 1。
log_level_num() {
  case "$1" in
    DEBUG) printf '0' ;;
    INFO) printf '1' ;;
    WARN) printf '2' ;;
    ERROR) printf '3' ;;
    *) printf '1' ;;
  esac
}

# utc_now：返回 RFC 3339 UTC 毫秒时间戳（带 Z）；无输入，date 失败时回退固定占位时间。
utc_now() {
  # GNU date 的 %3N 输出三位毫秒；失败只可能在极端环境，回退不阻塞退出码。
  date -u +%Y-%m-%dT%H:%M:%S.%3NZ 2>/dev/null || printf '%s' "1970-01-01T00:00:00.000Z"
}

# json_escape：把任意文本转为单行 JSON 字符串内容（不含外层引号）；输入原文，
#              返回去除控制字符、转义反斜杠/双引号并截断到 256 字符的文本。
json_escape() {
  local s="$1" out=""
  # 先把 CR/LF/TAB 折叠为空格，避免破坏 JSON Lines 一行一个对象的格式。
  s="${s//$'\r'/ }"
  s="${s//$'\n'/ }"
  s="${s//$'\t'/ }"
  # 按字符截断，防止异常长错误文本撑爆单条日志（D02 要求 msg ≤256 字符）。
  s="${s:0:256}"
  # 用 sed 完成反斜杠与双引号转义并剔除剩余控制字符；失败时退回原始截断文本。
  if out=$(printf '%s' "$s" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/[[:cntrl:]]//g' 2>/dev/null); then
    :
  else
    out="$s"
  fi
  printf '%s' "$out"
}

# emit_log：按 D02 第 4 节向当前日志目标输出一条 JSON Lines；输入级别名、事件名、
#           rc(0-4)、msg 与可选 err/remote_addr/duration_ms；写失败不改变退出码，无返回值。
emit_log() {
  local level="$1" event="$2" rc="$3" msg="$4"
  local err="${5:-}" remote_addr="${6:-}" duration_ms="${7:-}"
  local level_num=1 ts="" msg_esc="" line=""
  # 级别过滤：低于配置阈值的消息直接丢弃；日志写入失败被吞掉，避免掩盖业务退出码。
  level_num=$(log_level_num "$level")
  if (( level_num < LOG_LEVEL_NUM )); then
    return 0
  fi
  ts=$(utc_now)
  msg_esc=$(json_escape "$msg")
  # 固定字段严格按 D02 4.1 顺序拼接；session_id/task_id 本卡无会话上下文恒为空串。
  line="{\"ts\":\"${ts}\",\"level\":\"${level}\",\"component\":\"${COMPONENT}\",\"event\":\"${event}\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":${rc},\"msg\":\"${msg_esc}\""
  if [[ -n "$err" ]]; then
    line+=",\"err\":\"$(json_escape "$err")\""
  fi
  if [[ -n "$remote_addr" ]]; then
    line+=",\"remote_addr\":\"$(json_escape "$remote_addr")\""
  fi
  if [[ -n "$duration_ms" ]]; then
    line+=",\"duration_ms\":${duration_ms}"
  fi
  line+="}"
  # 日志目标为 stderr 或 '-' 时写标准错误；否则追加到 0600 文件，失败不抛错。
  if [[ "$LOG_TARGET" == "stderr" || "$LOG_TARGET" == "-" ]]; then
    printf '%s\n' "$line" >&2 || true
  else
    printf '%s\n' "$line" >> "$LOG_TARGET" 2>/dev/null || true
  fi
}

# init_logging：在配置校验后创建/收紧日志文件并设置阈值；输入无，失败 die(4,E_PERM)
#               或 die(1,E_ARG)；成功后 LOG_TARGET 改为文件路径或 stderr。
init_logging() {
  LOG_LEVEL_NUM=$(log_level_num "$CFG_LOG_LEVEL")
  LOG_TARGET="$CFG_LOG_FILE"
  # '-' 明确写 stderr，不触碰磁盘文件。
  if [[ "$LOG_TARGET" == "-" ]]; then
    LOG_TARGET="stderr"
    return 0
  fi
  if [[ -d "$LOG_TARGET" ]]; then
    die 1 "E_ARG" "log_file is a directory"
  fi
  # 在 umask 077 下追加打开日志文件，新建文件权限自动为 0600。
  if ! ( umask 077; : >> "$LOG_TARGET" ) 2>/dev/null; then
    die 4 "E_PERM" "log_file not writable"
  fi
  # 若文件已存在且权限不是 0600，尝试收紧到仅当前用户可读写；失败按权限错误退出。
  local mode=""
  mode=$(stat -L -c %a -- "$LOG_TARGET" 2>/dev/null || true)
  if [[ "$mode" != "600" ]]; then
    if ! chmod 600 -- "$LOG_TARGET" 2>/dev/null; then
      die 4 "E_PERM" "log_file mode cannot be tightened to 0600"
    fi
  fi
}

# die：记录 fatal 级 JSONL 日志并返回 D02 退出码；输入退出码、短码与单行说明，
#      无返回值，直接 exit 触发 EXIT trap 清理子进程与临时文件。
die() {
  local code="$1" short="$2" detail="$3"
  # 日志中的 err 只包含短码与受控说明，不写密钥、配置原文或 ssh 原始 stderr。
  emit_log ERROR fatal "$code" "tunnel script aborted" "${short}: ${detail}" "" ""
  exit "$code"
}
```
条件：见卡头前提；本段另需 `<LOG_FILE>` 的父目录已存在且当前用户可写（`init_logging` 不创建父目录）；`--help` 与配置校验失败前的日志只写 stderr；`json_escape` 截断以字符计，UTF-8 中文单条日志仍远低于 4 KiB。
检测/噪声：写日志文件或收紧权限会在 auditd/文件完整性规则中产生文件创建、chmod 或写入事件；这是脚本自有 JSONL 记录，不含系统遥测事件，也不是 sshd 日志；日志写失败不中断隧道循环。

### 6. 信号处理、子进程清理与 EXIT/ERR trap

本段实现 `stop_child`、`cleanup_on_exit`、`handle_error`、`handle_signal`、`install_traps` 与 `make_temp_file`：后台 ssh 与退避 sleep 的 PID 记录在全局变量，`INT`/`TERM`/`HUP` 触发 `handle_signal` 终止子进程并退出 0，`EXIT` 触发 `cleanup_on_exit` 删除 `mktemp` 创建的 0600 stderr 临时文件并按原退出码退出，`ERR` 触发 `handle_error` 将未预期命令失败归为 `E_INTERNAL` 退出 2。

```bash
# reverse_ssh_tunnel.sh 第 6/11 段：信号处理、子进程清理与 EXIT/ERR trap
# stop_child：向后台 ssh 与 sleep 子进程发送 SIGTERM 并回收；输入无，可重复调用，
#             无返回值；不存在或已退出的子进程忽略错误。
stop_child() {
  local pid=""
  # 两个子进程分开检测：ssh 会话与退避 sleep 任一存活都需终止，避免留下孤儿进程。
  for pid in "${SSH_CHILD_PID:-}" "${SLEEP_PID:-}"; do
    if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
      kill -TERM "$pid" 2>/dev/null || true
    fi
  done
  # 回收已发信号的子进程；wait 对非子进程或已回收 PID 返回非零，用 || true 忽略。
  for pid in "${SSH_CHILD_PID:-}" "${SLEEP_PID:-}"; do
    if [[ -n "$pid" ]]; then
      wait "$pid" 2>/dev/null || true
    fi
  done
  # 置空 PID 全局变量，防止后续 trap 重复操作旧 PID。
  SSH_CHILD_PID=""
  SLEEP_PID=""
}

# cleanup_on_exit：EXIT trap 回调；保存原退出码，清理子进程、删除临时 stderr 文件，
#                  写一条 DEBUG cleanup 日志后以原退出码退出（不覆盖业务退出码）。
cleanup_on_exit() {
  local rc=$?
  # 先摘除全部 trap 并关闭 errexit，防止清理步骤失败触发 ERR trap 递归。
  trap - ERR EXIT INT TERM HUP
  set +e
  stop_child
  if [[ -n "${SSH_STDERR_FILE:-}" && -e "$SSH_STDERR_FILE" ]]; then
    rm -f -- "$SSH_STDERR_FILE" 2>/dev/null || true
  fi
  # DEBUG 级 cleanup 仅用于调试；重复触发只记一次。
  if (( CLEANUP_LOGGED == 0 )); then
    emit_log DEBUG cleanup 0 "cleanup complete"
    CLEANUP_LOGGED=1
  fi
  exit "$rc"
}

# handle_error：ERR trap 回调，把未预期的 shell 错误归为 E_INTERNAL 并退出 2；
#               输入出错行号（仅记录行号，不记录命令原文），无返回值（直接 exit）。
handle_error() {
  local line_num="$1"
  # 防止递归：先置标志并摘除 ERR trap，再关闭 errexit 后写日志。
  if (( ERR_HANDLED == 1 )); then
    exit 2
  fi
  ERR_HANDLED=1
  trap - ERR
  set +e
  emit_log ERROR fatal 2 "unexpected shell error" "E_INTERNAL: line=${line_num}" "" ""
  exit 2
}

# handle_signal：INT/TERM/HUP trap 回调；记录 signal.stop，终止子进程并以 0 退出，
#                供 systemd stop 或交互 Ctrl-C 干净收尾；重复信号直接忽略。
handle_signal() {
  local sig="$1"
  if (( SHUTDOWN_REQUESTED == 1 )); then
    return 0
  fi
  SHUTDOWN_REQUESTED=1
  emit_log INFO signal.stop 0 "stop signal received: ${sig}"
  stop_child
  exit 0
}

# install_traps：安装 ERR/EXIT/INT/TERM/HUP 五个 trap；无输入返回值，主流程启动前调用。
install_traps() {
  # ERR trap 在 set -E 下继承到函数；仅在非条件命令失败时触发。
  trap 'handle_error "$LINENO"' ERR
  trap 'cleanup_on_exit' EXIT
  trap 'handle_signal INT' INT
  trap 'handle_signal TERM' TERM
  trap 'handle_signal HUP' HUP
}

# make_temp_file：创建仅当前用户可读写的 ssh stderr 临时文件；输入无，
#                 失败 die(2,E_INTERNAL)，成功把路径写入 SSH_STDERR_FILE。
make_temp_file() {
  # mktemp 在 umask 077 下创建 0600 临时文件；模板位于 TMPDIR 或 /tmp。
  if ! SSH_STDERR_FILE=$(mktemp "${TMPDIR:-/tmp}/cskf-ssh-tunnel.XXXXXX" 2>/dev/null); then
    die 2 "E_INTERNAL" "failed to create private temporary file"
  fi
  chmod 600 -- "$SSH_STDERR_FILE" 2>/dev/null || true
}
```
条件：见卡头前提；本段另需当前进程可向自己的子进程发送信号并可写 `TMPDIR`（或 `/tmp`）；`mktemp` 模板路径在隔离靶场可用，清理时删除临时文件；`systemctl stop` 默认发送 SIGTERM，脚本按正常停止退出 0。
检测/噪声：`trap` 清理会在停止时向子进程发 SIGTERM 并删除临时文件，auditd 中可见 `unlink`/`unlinkat` 与进程退出事件；正常运行时无额外行为，随主流程触发；`signal.stop` 为脚本自有日志而非系统遥测。

### 7. 依赖版本预检与 `ssh -G` 有效参数核对

本段先检查 Bash 5+ 与必需工具，再核对 `ssh -V`（OpenSSH 9.x 或更新）与 `jq --version`（1.7+），最后执行 `ssh -G -F <SSH_CONFIG> <SSH_ALIAS>` 并用 `awk` 解析输出，逐项比对 `hostname`、`port`、`user`、`batchmode`、`exitonforwardfailure`、`stricthostkeychecking`、`identityfile` 与 `userknownhostsfile`。由于 `ssh -G` 对未定义别名也返回 0，本段必须比对字段值而不是只看退出码；不一致退出 3（`E_VERIFY`），日志只记一致性摘要不记完整 `ssh -G` 输出。

```bash
# reverse_ssh_tunnel.sh 第 7/11 段：依赖版本预检与 ssh -G 有效参数核对
# preflight_dependencies：确认 Bash 5+ 与实际外部工具可用；无输入，缺失时
#                         die(1,E_NOT_FOUND) 或 die(3,E_VERIFY)，成功无返回值。
preflight_dependencies() {
  # Bash 5 才具备本脚本使用的 nameref、关联数组与 ${var^^} 等特性。
  if (( ${BASH_VERSINFO[0]} < 5 )); then
    die 3 "E_VERIFY" "Bash 5.x or newer is required"
  fi
  local tool=""
  # 逐个查询外部命令；任一缺失都在读取配置前退出，避免后续命令未找到变成 E_INTERNAL。
  for tool in ssh jq realpath date stat od awk mktemp grep sed tr; do
    if ! command -v "$tool" >/dev/null 2>&1; then
      die 1 "E_NOT_FOUND" "required tool not found: ${tool}"
    fi
  done
}

# preflight_ssh_version：检查 ssh 客户端为 OpenSSH 9.x 或更新；输入无，
#                        版本无法解析或主版本 <9 时 die(3,E_VERIFY)，成功记 DEBUG 日志。
preflight_ssh_version() {
  local ver="" major=""
  # ssh -V 把版本写到 stderr，合并后读取；命令失败说明客户端不可执行。
  if ! ver=$(ssh -V 2>&1); then
    die 1 "E_NOT_FOUND" "ssh -V failed"
  fi
  # 从 'OpenSSH_9.x' 提取主版本；无法识别说明不是 OpenSSH 或输出格式异常。
  if [[ ! "$ver" =~ OpenSSH_([0-9]+) ]]; then
    die 3 "E_VERIFY" "unrecognized ssh client version string"
  fi
  major="${BASH_REMATCH[1]}"
  if (( 10#$major < 9 )); then
    die 3 "E_VERIFY" "OpenSSH 9.x client required (major=${major})"
  fi
  emit_log DEBUG ssh.version 0 "ssh client accepted: ${ver}"
}

# preflight_jq_version：检查 jq 为 1.7+；输入无，缺失/过旧 die(3,E_VERIFY)，
#                        成功记 DEBUG 日志（在 JSON 解析之前调用时也可用）。
preflight_jq_version() {
  local ver="" major="" minor=""
  # jq --version 输出形如 jq-1.7.1；解析主次版本，不依赖补丁号。
  if ! ver=$(jq --version 2>/dev/null); then
    die 1 "E_NOT_FOUND" "jq --version failed"
  fi
  if [[ ! "$ver" =~ jq-([0-9]+)\.([0-9]+) ]]; then
    die 3 "E_VERIFY" "unrecognized jq version string"
  fi
  major="${BASH_REMATCH[1]}"
  minor="${BASH_REMATCH[2]}"
  if (( 10#$major < 1 || (10#$major == 1 && 10#$minor < 7) )); then
    die 3 "E_VERIFY" "jq 1.7+ required (found ${ver})"
  fi
  emit_log DEBUG jq.version 0 "jq accepted: ${ver}"
}

# ssh_g_first：从 ssh -G 输出中取首个匹配关键字的值；输入关键字，返回第二列文本，
#              未找到返回空串；用于 hostname/port/user 等单值字段。
ssh_g_first() {
  local key="$1"
  awk -v k="$key" '$1 == k { print $2; exit }' <<<"$SSH_G_OUTPUT"
}

# ssh_g_tokens：从 ssh -G 输出中按出现顺序列出某关键字后的全部空白分隔值；
#               输入关键字，返回每行一个值；用于 identityfile 与 userknownhostsfile。
ssh_g_tokens() {
  local key="$1"
  awk -v k="$key" '$1 == k { for (i = 2; i <= NF; i++) print $i }' <<<"$SSH_G_OUTPUT"
}

# preflight_ssh_g：执行 ssh -G -F <SSH_CONFIG> <SSH_ALIAS> 并逐项比对有效参数；
#                  无输入，ssh -G 失败或任一字段不符 die(3,E_VERIFY)，成功无返回值。
preflight_ssh_g() {
  local alias_name="$CFG_SSH_ALIAS" got="" want="" found=0 token=""
  # ssh -G 对未定义别名也会成功并输出默认值，因此必须比较字段而不能只看退出码。
  if ! SSH_G_OUTPUT=$(ssh -G -F "$CFG_SSH_CONFIG" "$alias_name" 2>/dev/null); then
    die 3 "E_VERIFY" "ssh -G failed for configured alias"
  fi
  # 主机名比较统一转小写；配置里的 HostName 必须与 <SSH_HOST> 一致。
  got=$(ssh_g_first hostname | tr '[:upper:]' '[:lower:]')
  want=$(printf '%s' "$CFG_SSH_HOST" | tr '[:upper:]' '[:lower:]')
  if [[ "$got" != "$want" ]]; then
    die 3 "E_VERIFY" "ssh -G hostname does not match ssh_host"
  fi
  # 端口与用户必须一致，防止别名块指向其他测试端口或账号。
  got=$(ssh_g_first port)
  if [[ "$got" != "$CFG_SSH_PORT" ]]; then
    die 3 "E_VERIFY" "ssh -G port does not match ssh_port"
  fi
  got=$(ssh_g_first user)
  if [[ "$got" != "$CFG_SSH_USER" ]]; then
    die 3 "E_VERIFY" "ssh -G user does not match ssh_user"
  fi
  # 非交互、转发失败即退出与严格主机密钥校验三个开关都必须为 yes。
  got=$(ssh_g_first batchmode)
  if [[ "$got" != "yes" ]]; then
    die 3 "E_VERIFY" "ssh -G batchmode must be yes"
  fi
  got=$(ssh_g_first exitonforwardfailure)
  if [[ "$got" != "yes" ]]; then
    die 3 "E_VERIFY" "ssh -G exitonforwardfailure must be yes"
  fi
  got=$(ssh_g_first stricthostkeychecking)
  if [[ "$got" != "yes" ]]; then
    die 3 "E_VERIFY" "ssh -G stricthostkeychecking must be yes"
  fi
  # identityfile 可有多行；逐行归一化后与配置的专用私钥绝对路径比较。
  while IFS= read -r token; do
    [[ -z "$token" ]] && continue
    if [[ "$(abs_path "$token")" == "$CFG_SSH_KEY" ]]; then
      found=1
      break
    fi
  done < <(ssh_g_tokens identityfile)
  if (( found == 0 )); then
    die 3 "E_VERIFY" "ssh -G identityfile does not include ssh_key"
  fi
  # userknownhostsfile 一行可含多个路径，逐 token 比较，任一命中即通过。
  found=0
  while IFS= read -r token; do
    [[ -z "$token" ]] && continue
    if [[ "$(abs_path "$token")" == "$CFG_KNOWN_HOSTS" ]]; then
      found=1
      break
    fi
  done < <(ssh_g_tokens userknownhostsfile)
  if (( found == 0 )); then
    die 3 "E_VERIFY" "ssh -G userknownhostsfile does not include known_hosts"
  fi
  # 预检通过只记录一致性摘要，不把完整 ssh -G 输出写入日志（其中可能含代理与身份项）。
  emit_log INFO "preflight.ssh_config" 0 "ssh -G alias resolved with expected hostname/port/user/key/known_hosts" "" "${CFG_SSH_HOST}:${CFG_SSH_PORT}"
}
```
条件：见卡头前提；本段另需 `ssh` 9.x 与 `jq` 1.7+ 在 `PATH` 中，`<SSH_CONFIG>` 已存在且其 `Host <SSH_ALIAS>`（及实际目标 `<SSH_HOST>`）块配置 `HostName <SSH_HOST>`、`User <SSH_USER>`、`Port <SSH_PORT>`、`IdentityFile <SSH_KEY>`、`UserKnownHostsFile <KNOWN_HOSTS>`、`BatchMode yes`、`ExitOnForwardFailure yes`、`StrictHostKeyChecking yes`。
检测/噪声：`ssh -G` 与 `ssh -V` 只解析配置或打印版本，不建立网络连接、不读取私钥内容；`ssh -G` 不修改任何文件；预检失败产生 `fatal` JSONL 并以 3 退出，不进入主循环。

### 8. 指数退避、±20% 抖动与可中断等待

本段实现退避数学与等待：`compute_backoff_delay` 对基值施加 `-20..20` 的整百分比抖动并保证至少 1 秒，`double_backoff` 将基值翻倍并封顶到 `<RECONNECT_MAX>`，`sleep_interruptible` 把 `sleep` 放后台再 `wait`，使 `INT`/`TERM`/`HUP` trap 能立即终止等待并退出。抖动使用 Bash 内置 `RANDOM`，不依赖外部随机源。

```bash
# reverse_ssh_tunnel.sh 第 8/11 段：指数退避、±20% 抖动与可中断等待
# compute_backoff_delay：对基值应用 ±20% 随机抖动并返回实际休眠秒数；输入基值（秒），
#                        返回整数秒（至少 1）；使用 Bash RANDOM，无需外部随机源。
compute_backoff_delay() {
  local base="$1" pct=0 jittered=0
  # pct 取 -20..20（41 个整数），等价 ±20% 抖动；RANDOM 为内置伪随机数。
  pct=$(( (RANDOM % 41) - 20 ))
  # 先做百分比缩放，整数除法向下取整；结果低于 1 秒时钳到 1 秒避免忙轮询。
  jittered=$(( base * (100 + pct) / 100 ))
  if (( jittered < 1 )); then
    jittered=1
  fi
  printf '%s' "$jittered"
}

# double_backoff：把基值翻倍并封顶到上限；输入当前基值、最小/最大基值，
#                 返回下一轮基值（不超过 max）；不修改全局变量。
double_backoff() {
  local base="$1" min="$2" max="$3" next=0
  # 翻倍后若超过 RECONNECT_MAX 则取上限；下限钳制防止 min 与调用参数不一致时越界。
  next=$(( base * 2 ))
  if (( next > max )); then
    next="$max"
  fi
  if (( next < min )); then
    next="$min"
  fi
  printf '%s' "$next"
}

# sleep_interruptible：在后台启动 sleep 并 wait，使 INT/TERM 信号能立即打断等待；
#                      输入秒数，无返回值；被信号打断时由 trap 接管退出，否则继续循环。
sleep_interruptible() {
  local seconds="$1"
  # 后台 sleep 让 wait 成为前台等待点，trap 触发时 stop_child 可准确终止它。
  sleep "$seconds" &
  SLEEP_PID=$!
  # wait 非零（信号打断/被杀）不触发 errexit；若未被信号处理接管，则忽略状态继续循环。
  if wait "$SLEEP_PID"; then
    :
  fi
  SLEEP_PID=""
}
```
条件：见卡头前提；本段另需 `sleep`（GNU coreutils）支持整数秒参数；抖动在基值封顶后施加，实际休眠可为 `0.8×base` 到 `1.2×base` 的整数秒（至少 1 秒）；`RANDOM` 为 Bash 内置变量，不保证密码学随机性，仅用于重连节律去同步。
检测/噪声：无网络与文件行为，随主循环触发；等待期间不发起 ssh 连接，终止时 `SLEEP_PID` 被子进程清理函数 kill；`backoff.sleep` 日志记录本次实际休眠秒数与基值，供与 TCP 重连周期对照。

### 9. `ssh` 参数数组构造与单次会话执行

本段实现 `build_ssh_command` 与 `run_ssh_once`：前者按清单行构造完整参数数组（`-N -T -F`、六个 `-o`、`-i`、`-p`、`-R 127.0.0.1:<REMOTE_PORT>:<LOCAL_HOST>:<LOCAL_PORT>` 与 `<SSH_USER>@<SSH_HOST>`），每个选项作为一个数组元素传递，不经过额外 shell 解析；后者在后台启动 `ssh`、把 stderr 重定向到 0600 临时文件并 `wait`，记录退出码与整秒持续时长。

```bash
# reverse_ssh_tunnel.sh 第 9/11 段：ssh 参数数组构造与单次会话执行
# build_ssh_command：按清单行构造完整 ssh 参数数组写入 SSH_CMD；无输入返回值，
#                     所有选项均以数组元素传递，不经过 shell 解析，避免路径空格或注入。
build_ssh_command() {
  # -N 不执行远程命令，-T 不分配 TTY；-F 指定经预检的配置文件。
  # -R 显式绑定服务端 127.0.0.1:<REMOTE_PORT>，经隧道转发到客户端侧 <LOCAL_HOST>:<LOCAL_PORT>。
  SSH_CMD=(
    ssh -N -T -F "$CFG_SSH_CONFIG"
    -o BatchMode=yes
    -o ExitOnForwardFailure=yes
    -o ServerAliveInterval=20
    -o ServerAliveCountMax=3
    -o ConnectTimeout=10
    -o StrictHostKeyChecking=yes
    -o "UserKnownHostsFile=${CFG_KNOWN_HOSTS}"
    -i "$CFG_SSH_KEY"
    -p "$CFG_SSH_PORT"
    -R "127.0.0.1:${CFG_REMOTE_PORT}:${CFG_LOCAL_HOST}:${CFG_LOCAL_PORT}"
    "${CFG_SSH_USER}@${CFG_SSH_HOST}"
  )
}

# run_ssh_once：在后台启动一次 ssh 会话并等待结束，收集退出码与持续秒数写入
#               SSH_LAST_STATUS/SSH_LAST_DURATION；无输入，异常由 trap/调用方处理。
run_ssh_once() {
  local start_s=0 end_s=0 rc=0
  # 清空上次 stderr 临时文件，保证本轮分类只读取本次连接输出。
  : > "$SSH_STDERR_FILE"
  start_s=$(date +%s)
  # 后台运行 ssh 并把 stderr 重定向到 0600 临时文件；trap 可据 PID 终止子进程。
  "${SSH_CMD[@]}" 2>"$SSH_STDERR_FILE" &
  SSH_CHILD_PID=$!
  # wait 在 if 条件中执行，非零退出码不会触发 errexit；统一记录到 rc。
  if wait "$SSH_CHILD_PID"; then
    rc=0
  else
    rc=$?
  fi
  SSH_CHILD_PID=""
  end_s=$(date +%s)
  # 持续秒数用于稳定判定与日志 duration_ms（整秒精度，乘 1000 得毫秒）。
  SSH_LAST_STATUS="$rc"
  SSH_LAST_DURATION=$(( end_s - start_s ))
  if (( SSH_LAST_DURATION < 0 )); then
    SSH_LAST_DURATION=0
  fi
}
```
条件：见卡头前提；本段另需 `SSH_CMD` 在启动前由 `build_ssh_command` 填充、`SSH_STDERR_FILE` 已由 `make_temp_file` 创建；`-R` 中的 `<LOCAL_HOST>:<LOCAL_PORT>` 是客户端侧视角的目标，服务端 `sshd` 只需允许 `127.0.0.1:<REMOTE_PORT>` 监听，不要求跳板机直接访问 `<LOCAL_HOST>`。
检测/噪声：每次调用产生 `ssh` 进程到 `<SSH_HOST>:<SSH_PORT>` 的出站 TCP 连接；客户端侧在访问者连接 `<REMOTE_PORT>` 后由同一 `ssh` 进程向 `<LOCAL_HOST>:<LOCAL_PORT>` 发起 TCP 连接；ssh stderr 只落在 0600 临时文件并在退出时删除，日志不保存原文。

### 10. `ssh` 退出分类与短码映射

本段实现 `classify_ssh_result`：读取 `ssh` 退出码与临时 stderr 文件，按固定关键字优先归类为 `hostkey`（`E_VERIFY`，rc=3）、`auth`（`E_AUTH`，rc=4）、`forward`（`E_NET`，rc=2）或 `network`（`E_NET`，rc=2），未命中关键字时按 255 与非 255 兜底。函数只把固定原因文本写入 `CLASSIFY_*` 全局变量，避免把 ssh 原始 stderr 中的路径或环境细节带进日志。

```bash
# reverse_ssh_tunnel.sh 第 10/11 段：ssh 退出分类与短码映射
# classify_ssh_result：根据 ssh 退出码与 stderr 关键字设置 CLASSIFY_* 全局结果；
#                      输入退出码与 stderr 文件路径，无返回值；只输出固定原因文本，
#                      不把 ssh 原始 stderr 写进日志，避免带出路径或环境细节。
classify_ssh_result() {
  local status="$1" err_file="$2"
  # 先置默认成功结果；status=0 表示 ssh 正常结束（-N 下较少见，主循环仍会继续重连）。
  CLASSIFY_KIND="ok"
  CLASSIFY_RC=0
  CLASSIFY_SHORT="E_OK"
  CLASSIFY_REASON="session ended normally"
  if (( status == 0 )); then
    return 0
  fi
  # stderr 非空时按关键字归类；grep 在 if 条件中使用，未命中不触发 errexit。
  if [[ -s "$err_file" ]]; then
    # 认证与主机密钥失败优先判断：两者都会使 ssh 以 255 退出且需要计入告警阈值。
    if grep -qiE 'Permission denied|Host key verification failed|REMOTE HOST IDENTIFICATION HAS CHANGED|Host key for .* has changed|UNPROTECTED PRIVATE KEY FILE|are too open|Too many authentication failures|No supported authentication methods|Authentication failed' -- "$err_file"; then
      # 主机密钥变更/校验失败归 E_VERIFY(3)，其余认证失败归 E_AUTH(4)；都算 auth 类。
      if grep -qiE 'Host key verification failed|REMOTE HOST IDENTIFICATION HAS CHANGED|Host key for .* has changed' -- "$err_file"; then
        CLASSIFY_KIND="hostkey"
        CLASSIFY_RC=3
        CLASSIFY_SHORT="E_VERIFY"
        CLASSIFY_REASON="host key verification failed"
      else
        CLASSIFY_KIND="auth"
        CLASSIFY_RC=4
        CLASSIFY_SHORT="E_AUTH"
        CLASSIFY_REASON="authentication failed"
      fi
      return 0
    fi
    # 远程转发失败：ExitOnForwardFailure=yes 使其退出 255，含端口占用、PermitListen 拒绝等。
    if grep -qiE 'remote port forwarding failed|remote forward failed|cannot listen to port|administratively prohibited|forwarding failed' -- "$err_file"; then
      CLASSIFY_KIND="forward"
      CLASSIFY_RC=2
      CLASSIFY_SHORT="E_NET"
      CLASSIFY_REASON="remote port forwarding failed or denied"
      return 0
    fi
    # 常规网络失败：超时、拒绝、重置、不可达、握手/横幅交换失败等。
    if grep -qiE 'Connection timed out|Connection refused|Connection reset|No route to host|Network is unreachable|kex_exchange_identification|Connection closed by|Connection to .* closed|Operation timed out|Banner exchange|Failed to connect' -- "$err_file"; then
      CLASSIFY_KIND="network"
      CLASSIFY_RC=2
      CLASSIFY_SHORT="E_NET"
      CLASSIFY_REASON="ssh connection network failure"
      return 0
    fi
  fi
  # 未命中关键字时按退出码兜底：255 仍是网络/连接类，其余非零归 E_INTERNAL 便于排查。
  if (( status == 255 )); then
    CLASSIFY_KIND="unknown255"
    CLASSIFY_RC=2
    CLASSIFY_SHORT="E_NET"
    CLASSIFY_REASON="ssh exited with status 255"
  else
    CLASSIFY_KIND="other"
    CLASSIFY_RC=2
    CLASSIFY_SHORT="E_INTERNAL"
    CLASSIFY_REASON="ssh exited with unexpected status"
  fi
}
```
条件：见卡头前提；本段另需 `SSH_STDERR_FILE` 存在或为空（`run_ssh_once` 每轮清空并写入 ssh stderr）；OpenSSH 9.x 的具体错误措辞可能随版本、locale 与发行版补丁变化，关键字按常见英文输出匹配，非英文 locale 下 `LC_ALL` 未统一时可能落入 `unknown255` 兜底（仍统一重连）。
检测/噪声：纯本地文本匹配，不产生网络、文件或进程事件；分类结果通过 `tunnel.exit` 的 `rc`、`err` 与 `kind=` 文本体现在脚本日志中；不读取或记录密钥、known_hosts 内容。

### 11. 重连主循环、告警抑制、预检模式与程序入口

本段实现 `run_tunnel_loop`、`run_preflight_only` 与 `main`：主循环每轮记录 `tunnel.start`、运行单次 `ssh`、记录 `tunnel.exit`、按稳定时长/正常退出复位退避与认证计数、对 `auth`/`hostkey` 累计失败并在达到 `AUTH_FAIL_LIMIT` 时发出一次 `auth.alert_suppressed` 后将后续相关日志降为 `DEBUG`，随后按 `compute_backoff_delay` 休眠并用 `double_backoff` 翻倍基值。`main` 依次安装 trap、解析参数、检查依赖、合并校验配置、初始化日志、执行 `ssh -V` 与 `ssh -G` 预检，`--check` 只打印 `check ok:` 并返回 0，否则创建临时文件并进入常驻循环。

```bash
# reverse_ssh_tunnel.sh 第 11/11 段：重连主循环、告警抑制、预检模式与程序入口
# run_tunnel_loop：维护 ssh 会话与指数退避重连；无输入，正常由信号 trap 退出 0，
#                   无返回值（不自行 return；持续运行直到终止）。
run_tunnel_loop() {
  local base_delay="$CFG_RECONNECT_MIN"
  local attempt=0 consecutive_auth=0 auth_alert_suppressed=0
  local duration_s=0 duration_ms=0 sleep_seconds=0
  local is_stable=0 auth_success_hint=0 is_auth_fail=0
  emit_log INFO tunnel.loop 0 "entering reconnect loop" "" "${CFG_SSH_HOST}:${CFG_SSH_PORT}"
  # 主循环每次迭代执行一次 ssh 会话并在退出后记录状态、休眠、翻倍基值。
  while (( SHUTDOWN_REQUESTED == 0 )); do
    attempt=$((attempt + 1))
    emit_log INFO tunnel.start 0 "ssh tunnel attempt=${attempt}" "" "${CFG_SSH_HOST}:${CFG_SSH_PORT}"
    # 执行单次会话并按固定关键字分类，不把 ssh 原始 stderr 直接写入日志。
    run_ssh_once
    classify_ssh_result "$SSH_LAST_STATUS" "$SSH_STDERR_FILE"
    duration_s="$SSH_LAST_DURATION"
    duration_ms=$(( duration_s * 1000 ))
    # 判断是否为认证/主机密钥类失败；抑制期内的重复认证失败也在 tunnel.exit 降级。
    is_auth_fail=0
    if [[ "$CLASSIFY_KIND" == "auth" || "$CLASSIFY_KIND" == "hostkey" ]]; then
      is_auth_fail=1
    fi
    # 每次退出都记录状态；认证失败超过阈值后仅写 DEBUG，避免重复告警刷屏。
    if [[ "$CLASSIFY_KIND" == "ok" ]]; then
      emit_log INFO tunnel.exit 0 "ssh session ended normally duration=${duration_s}s" "" "${CFG_SSH_HOST}:${CFG_SSH_PORT}" "$duration_ms"
    elif (( is_auth_fail == 1 && auth_alert_suppressed == 1 )); then
      emit_log DEBUG tunnel.exit "$CLASSIFY_RC" "ssh exited status=${SSH_LAST_STATUS} kind=${CLASSIFY_KIND} duration=${duration_s}s (alert suppressed)" "${CLASSIFY_SHORT}: ${CLASSIFY_REASON}" "${CFG_SSH_HOST}:${CFG_SSH_PORT}" "$duration_ms"
    else
      emit_log WARN tunnel.exit "$CLASSIFY_RC" "ssh exited status=${SSH_LAST_STATUS} kind=${CLASSIFY_KIND} duration=${duration_s}s" "${CLASSIFY_SHORT}: ${CLASSIFY_REASON}" "${CFG_SSH_HOST}:${CFG_SSH_PORT}" "$duration_ms"
    fi
    # 会话持续达到 STABLE_SECONDS 视为稳定；正常以 0 退出且持续 >0 也提示认证通过。
    is_stable=0
    if (( duration_s >= STABLE_SECONDS )); then
      is_stable=1
    fi
    auth_success_hint=0
    if [[ "$CLASSIFY_KIND" == "ok" ]] && (( duration_s > 0 )); then
      auth_success_hint=1
    fi
    # 稳定会话复位退避基值与认证失败计数；复位时记一条 reconnect.reset 便于观测。
    if (( is_stable == 1 )); then
      if [[ "$base_delay" != "$CFG_RECONNECT_MIN" ]] || (( consecutive_auth > 0 || auth_alert_suppressed == 1 )); then
        emit_log INFO reconnect.reset 0 "stable session; backoff and auth failure counter reset" "" "${CFG_SSH_HOST}:${CFG_SSH_PORT}"
      fi
      base_delay="$CFG_RECONNECT_MIN"
      consecutive_auth=0
      auth_alert_suppressed=0
    fi
    # rc=0 已证明认证通过，即使会话很短也清除此前的连续认证失败计数与抑制标志。
    if (( auth_success_hint == 1 && is_stable == 0 )); then
      if (( consecutive_auth > 0 || auth_alert_suppressed == 1 )); then
        emit_log INFO reconnect.reset 0 "normal session end; auth failure counter reset" "" "${CFG_SSH_HOST}:${CFG_SSH_PORT}"
      fi
      consecutive_auth=0
      auth_alert_suppressed=0
    fi
    # 认证/主机密钥失败：计数小于阈值逐次告警；等于阈值发一条 ERROR 并抑制后续告警。
    if (( is_auth_fail == 1 )); then
      consecutive_auth=$((consecutive_auth + 1))
      if (( consecutive_auth < AUTH_FAIL_LIMIT )); then
        emit_log WARN auth.fail "$CLASSIFY_RC" "auth/hostkey failure count=${consecutive_auth}" "${CLASSIFY_SHORT}: ${CLASSIFY_REASON}" "${CFG_SSH_HOST}:${CFG_SSH_PORT}"
      elif (( consecutive_auth == AUTH_FAIL_LIMIT )); then
        emit_log ERROR auth.alert_suppressed "$CLASSIFY_RC" "auth/hostkey failures reached ${AUTH_FAIL_LIMIT}; further alerts suppressed" "${CLASSIFY_SHORT}: ${CLASSIFY_REASON}" "${CFG_SSH_HOST}:${CFG_SSH_PORT}"
        auth_alert_suppressed=1
      else
        emit_log DEBUG auth.fail_suppressed "$CLASSIFY_RC" "auth/hostkey failure count=${consecutive_auth}; alert suppressed" "${CLASSIFY_SHORT}: ${CLASSIFY_REASON}" "${CFG_SSH_HOST}:${CFG_SSH_PORT}"
      fi
    fi
    # 对当前基值加 ±20% 抖动后休眠；实际秒数记入 backoff.sleep，供观测重连节律。
    sleep_seconds=$(compute_backoff_delay "$base_delay")
    emit_log INFO backoff.sleep 0 "sleeping ${sleep_seconds}s before reconnect (base=${base_delay}s)" "" "${CFG_SSH_HOST}:${CFG_SSH_PORT}"
    sleep_interruptible "$sleep_seconds"
    # 无论本轮因何退出，都为下一次连续失败翻倍基值并封顶到 RECONNECT_MAX。
    base_delay=$(double_backoff "$base_delay" "$CFG_RECONNECT_MIN" "$CFG_RECONNECT_MAX")
  done
}

# run_preflight_only：--check 模式输出一行预检摘要到 stdout；无输入返回值，
#                      不进入隧道循环、不创建临时 stderr 文件。
run_preflight_only() {
  printf 'check ok: alias=%s host=%s port=%s remote=127.0.0.1:%s local=%s:%s backoff=%s..%ss\n' \
    "$CFG_SSH_ALIAS" "$CFG_SSH_HOST" "$CFG_SSH_PORT" "$CFG_REMOTE_PORT" \
    "$CFG_LOCAL_HOST" "$CFG_LOCAL_PORT" "$CFG_RECONNECT_MIN" "$CFG_RECONNECT_MAX"
}

# main：程序入口，依次安装 trap、解析参数、预检依赖、合并校验配置、初始化日志并启动；
#       依赖各阶段 die 返回 0-4；--check 返回 0，否则进入常驻重连循环不返回。
main() {
  # trap 最先安装，确保后续任何阶段异常都能清理临时文件与已启动的子进程。
  install_traps
  # 参数解析与依赖检查在读取配置前完成，失败统一走 stderr 兜底 JSONL 日志。
  parse_args "$@"
  preflight_dependencies
  preflight_jq_version
  # 四层合并与校验；校验失败由 die 退出，成功后初始化日志目标并记录安全摘要。
  load_config
  validate_config
  init_logging
  emit_log INFO config.loaded 0 "config loaded: user=${CFG_SSH_USER} host=${CFG_SSH_HOST} port=${CFG_SSH_PORT} remote=127.0.0.1:${CFG_REMOTE_PORT} local=${CFG_LOCAL_HOST}:${CFG_LOCAL_PORT} backoff=${CFG_RECONNECT_MIN}..${CFG_RECONNECT_MAX}s log_level=${CFG_LOG_LEVEL} check=${CLI_CHECK_MODE}"
  if (( JSON_UNKNOWN_COUNT > 0 )); then
    emit_log WARN config.unknown_fields 0 "unknown JSON config fields ignored: count=${JSON_UNKNOWN_COUNT}"
  fi
  # 启动前完成 ssh 版本检查与 ssh -G 有效参数核对；不符即退出 3，不发起连接。
  preflight_ssh_version
  preflight_ssh_g
  emit_log INFO preflight.ok 0 "preflight checks passed: alias=${CFG_SSH_ALIAS}" "" "${CFG_SSH_HOST}:${CFG_SSH_PORT}"
  # --check 只输出摘要并返回 0，由 EXIT trap 收尾；正式运行才创建临时文件并进入循环。
  if (( CLI_CHECK_MODE == 1 )); then
    run_preflight_only
    return 0
  fi
  make_temp_file
  build_ssh_command
  emit_log INFO tunnel.ready 0 "tunnel prepared; starting reconnect loop" "" "${CFG_SSH_HOST}:${CFG_SSH_PORT}"
  run_tunnel_loop
}
main "$@"
```
条件：见卡头前提；本段另需主循环前已完成配置校验、日志初始化、`ssh -G` 预检与临时文件创建；`--check` 不创建临时文件、不启动 `ssh`；常驻运行建议由 systemd 封装（`Type=simple`、非 root 专用用户、`Restart=no` 以免与脚本内部重连叠加，`TimeoutStopSec` 留出 trap 清理时间），systemd 单元仅作运行承载，不在本卡范围。
检测/噪声：进入循环后每次会话产生 `tunnel.start`/`tunnel.exit`/`backoff.sleep` 日志；认证失败重试在达到阈值前有 WARN 日志、达到阈值有单条 ERROR、之后仅 DEBUG；信号停止产生 `signal.stop` 并以 0 退出；`--check` 只产生预检日志与 stdout 摘要。

## 预期行为与失败分支

靶场部署顺序以单机或双机隔离环境为准：先在服务端准备专用测试用户、sshd `Match` 限制、`authorized_keys` 限制与临时主机密钥；在客户端侧准备 `0600` 测试私钥、预置 `known_hosts` 与 `ssh_config`，再按 [配置、占位符与日志](#配置占位符与日志) 准备 JSON 与自建测试服务。单机回环示例可先生成临时测试密钥（仅在隔离靶场）：`ssh-keygen -t ed25519 -a 100 -N "" -C cskf-tunnel-lab -f <SSH_KEY>`（确认私钥权限为 `0600`，公钥内容仅追加到服务端 `/home/<SSH_USER>/.ssh/authorized_keys` 对应行）；服务端 `sshd_config` 在 `Match User <SSH_USER>` 块内设 `AllowTcpForwarding remote`、`GatewayPorts no`、`PermitListen 127.0.0.1:<REMOTE_PORT>`、`PubkeyAuthentication yes`、`PasswordAuthentication no`，改完先用 `sshd -t` 检查再重载（用 `systemctl reload sshd` 或 `kill -HUP` 其主进程，按发行版单元名调整）；`authorized_keys` 行形如 `restrict,port-forwarding,permitlisten="127.0.0.1:<REMOTE_PORT>",from="127.0.0.1" ssh-ed25519 AAAA...`（单机回环示例，`from=` 与公钥内容按靶场实际替换，双机用客户端隔离网卡地址）。`ssh_config` 示例面向 `<SSH_ALIAS>` 与 `<SSH_HOST>` 同时匹配：`Host <SSH_ALIAS> <SSH_HOST>` 下写 `HostName <SSH_HOST>`、`User <SSH_USER>`、`Port <SSH_PORT>`、`IdentityFile <SSH_KEY>`、`UserKnownHostsFile <KNOWN_HOSTS>`、`BatchMode yes`、`ExitOnForwardFailure yes`、`StrictHostKeyChecking yes`、`ServerAliveInterval 20`、`ServerAliveCountMax 3`、`ConnectTimeout 10`；然后执行 `bash reverse_ssh_tunnel.sh --check --config <CONFIG_FILE>`，通过后再前台运行 `bash reverse_ssh_tunnel.sh --config <CONFIG_FILE>`（或通过 systemd `ExecStart` 启动）。在跳板机本机用 `ss -lntp`、对自建测试服务 `curl --max-time 5 http://127.0.0.1:<REMOTE_PORT>/` 与 `curl --max-time 5 http://127.0.0.1:<LOCAL_PORT>/` 对比响应做端到端确认。

| 情况 | 预期行为与可观察现象 | 脚本退出码 / 运行态 | 短码 / 关键线索 |
| --- | --- | --- | --- |
| `--help` | stdout 打印用法后退出 0，不读配置、不建日志/临时文件、不启动 ssh | 0 | `E_OK`（不产生 JSONL 日志） |
| `--check` 预检通过 | 依赖、jq/ssh 版本、配置校验与 `ssh -G` 全部通过；stdout 输出 `check ok: alias=... host=... port=... remote=127.0.0.1:... local=... backoff=...`；不创建临时 stderr 文件、不建连接 | 0 | `E_OK`；日志有 `config.loaded`、`preflight.ssh_config`、`preflight.ok` |
| 端到端正常链表（单机回环） | `ssh` 主动连 `127.0.0.1:<SSH_PORT>` 完成公钥认证并请求远程转发；服务端 `ss -lntp` 出现 `sshd` 子进程监听 `127.0.0.1:<REMOTE_PORT>`；访问者在跳板机本机请求 `127.0.0.1:<REMOTE_PORT>` 能到达客户端侧自建测试服务 `127.0.0.1:<LOCAL_PORT>`；双方 SSH 连接为 ESTABLISHED 长连接 | 脚本常驻；首次进入 `tunnel.loop`/`tunnel.start` | `tunnel.exit` 不出现（尚未断开）；sshd 接受公钥与远程转发记录、监听套接字 |
| 远端端口已被占用（跳板机已有进程监听 `127.0.0.1:<REMOTE_PORT>`） | 认证可成功，但 sshd 拒绝或绑定失败；因 `ExitOnForwardFailure=yes`，客户端 `ssh` 立即以 255 退出，stderr 含 `remote port forwarding failed`/`cannot listen to port` 类文本；脚本归 `forward`，持续重连；若远端已有进程属于他人服务，不要杀掉它 | 脚本不退出；日志 `tunnel.exit rc=2 kind=forward` | `E_NET`；服务端 sshd 日志拒绝/绑定错误；先 `ss -lntp` 查占用者，改换靶场 `<REMOTE_PORT>` 并同步 `PermitListen`/`authorized_keys` 后重试 |
| `authorized_keys` 只有 `restrict`、缺少 `port-forwarding`，或 `permitlisten` 与客户端 `-R` 不一致 | 公钥认证可能通过，但服务端拒绝远程转发请求；`ExitOnForwardFailure=yes` 使 `ssh` 退出 255，stderr 出现 `administratively prohibited` / `remote port forwarding failed` 类文本；脚本归 `forward` 按退避重连 | 脚本不退出；重连持续 | 服务端 sshd 日志转发拒绝记录；对照 `authorized_keys` 行补齐 `port-forwarding,permitlisten="127.0.0.1:<REMOTE_PORT>"`；不要以 `AllowTcpForwarding all` 放宽替代精确限制 |
| 服务端 `GatewayPorts` 被改成 `yes` 或客户端去掉显式 `127.0.0.1` 绑定 | 转发仍可能可用，但 `ss -lntp` 显示 `0.0.0.0:<REMOTE_PORT>` 或 `*:<REMOTE_PORT>`，跳板机所有网卡暴露监听；属于暴露面扩大 | 脚本不退出 | 配置漂移告警；核对 `GatewayPorts no` 与 `-R 127.0.0.1:<REMOTE_PORT>:...` |
| 客户端私钥权限为 `0644`/`0640` 或私钥属主当前用户不可读 | 权限过宽在启动预检即被拦截（`E_VERIFY`）；不可读在启动预检归 `E_PERM`；若运行期间被改权限，`ssh` 自己报 `UNPROTECTED PRIVATE KEY FILE`/`are too open` 并退出 255，脚本归 `auth` 计入阈值 | 预检失败退出 3 或 4；运行期不退出并重连 | `E_VERIFY`/`E_PERM`/`E_AUTH`；`stat -L -c %a <SSH_KEY>` 应为 `600` |
| `known_hosts` 为空、缺少目标主机条目、或主机密钥与预置值不一致 | 空文件在启动预检退出 1；缺少条目时 `StrictHostKeyChecking=yes` 使 `ssh` 退出 255 并提示 `Host key verification failed`；密钥变更时提示 `REMOTE HOST IDENTIFICATION HAS CHANGED`；均归 `hostkey`（`E_VERIFY`，rc=3）并计入认证阈值 | 启动时退出 1；运行期常驻重连 | 先在隔离靶场核对目标 sshd 主机公钥指纹并预置到 `<KNOWN_HOSTS>`；不要用 `StrictHostKeyChecking=no` 或 `accept-new` 绕过 |
| 用户公钥未写入服务端 `authorized_keys`、私钥不匹配、`BatchMode` 下需口令/passphrase | `ssh` 退出 255，stderr 含 `Permission denied (publickey)` 或 `Too many authentication failures` 类文本；脚本归 `auth`，第 1–4 次 WARN、第 5 次单条 ERROR 后抑制告警，但继续退避重连 | 脚本不退出；日志 `tunnel.exit rc=4 kind=auth` | `E_AUTH`；服务端 sshd 日志 `Failed publickey`/`Connection closed by authenticating user`；确认测试公钥在正确用户的 `authorized_keys` 且 `sshd` 仅允许该用户 |
| 跳板机 `<SSH_PORT>` 不可达、防火墙 drop 或连接超时 | `ConnectTimeout=10` 限制握手等待，`ssh` 以 255 退出；stderr 归 `network`（`E_NET`，rc=2）；脚本按 2→4→8→…→60 秒基值加 ±20% 抖动重连 | 脚本不退出 | 包级可见重复 SYN 重传无 SYN-ACK（drop）或短连接 RST（reject）；防火墙放行源地址后恢复 |
| 已建立会话期间网络中断或跳板机重启 | 客户端每 20 秒发送 SSH keepalive（`ServerAliveInterval=20`），连续 3 次无响应（约 60 秒）后 `ssh` 退出 255；或连接重置提前退出；脚本记录 `tunnel.exit` 与 `backoff.sleep` 后重连；重连成功且稳定 ≥60 秒后 `reconnect.reset` | 脚本不退出；日志有周期 `tunnel.exit`/`backoff.sleep` | 服务端连接关闭与重新认证记录；客户端到跳板机端口的长连接断开/重建；重连周期与退避参数吻合 |
| 访问者连接 `<REMOTE_PORT>` 但客户端侧 `<LOCAL_HOST>:<LOCAL_PORT>` 无自建测试服务 | SSH 会话仍保持、服务端监听仍存在，但该转发请求在客户端侧回源失败；访问者收到连接关闭/重置，客户端 `ssh` 进程侧可能出现通道打开失败（不导致主会话退出）；服务端日志有转发连接记录 | 脚本不退出；`tunnel` 仍在运行 | 先用 `ss -lntp` 与 `curl http://127.0.0.1:<LOCAL_PORT>/` 确认客户端侧自建测试服务已监听；这是业务目标故障，不是隧道控制面故障 |
| 收到 `SIGTERM`/`SIGINT`/`SIGHUP` | `handle_signal` 记录 `signal.stop`，终止后台 `ssh`/`sleep`，`EXIT` trap 删除临时 stderr 文件后退出 0；systemd 侧 unit 进入 inactive/stopped，不触发重启（若设置 `Restart=no`） | 0 | `E_OK`；无残留 `ssh` 子进程与临时文件；服务端看到连接关闭与 `session closed` 类记录 |
| JSON 配置 BOM、语法错误、顶层非对象或字段类型不符 | 启动阶段退出：BOM/语法/非对象归 `E_JSON`(3)，类型不符/字段为布尔或 null 归 `E_VERIFY`(3)；只向 stderr 写一条 `fatal` JSONL，不创建日志文件之外的持久状态 | 3 | 用 `jq -e . <CONFIG_FILE>` 先校验合法 JSON；按占位符表核对字段类型（数字不加引号） |
| `ssh -G` 解析出的别名不匹配配置 | `hostname`/`port`/`user` 不一致或三个 `yes` 开关非 yes、`identityfile`/`userknownhostsfile` 不含配置路径时，`preflight_ssh_g` 退出 3（`E_VERIFY`），不会尝试连接；常见原因是 `Host` 模式只写别名或配置拼写错误 | 3 | 在靶场执行 `ssh -G -F <SSH_CONFIG> <SSH_ALIAS>` 人工比对字段；确认 `Host` 行同时包含 `<SSH_ALIAS>` 与 `<SSH_HOST>` |
| `ssh_config`/`known_hosts`/`ssh_key` 缺失或日志文件不可写 | 输入文件缺失退出 1（`E_ARG`），`known_hosts` 为空退出 1；路径不可读或日志文件无法创建/收紧权限退出 4（`E_PERM`）；`--check` 同样会拦截 | 1 或 4 | 检查目标路径、属主与权限；日志文件父目录须提前创建（脚本不建目录） |

## 对应检测观测

以下观测从服务端 sshd 日志、服务端/客户端套接字与进程状态、访问者到远端端口的流量、目标侧入站连接与包级时序整理。本卡证据状态为 `文档核对`，未在实机采集这些事件；具体日志格式、字段名、`ss` 输出列与抓包可见性依目标发行版、OpenSSH 9.x 小版本、systemd/journald 配置与抓包位置而变。库内专用检测规则编号与路径**写卡时回填**，不编造现成规则；ATT&CK 编号仅按官方名称标注。

- **服务端 sshd 日志的重复认证、长会话与远程转发请求（最直接证据）**：在跳板机按发行版查看 `journalctl -u sshd`（或 `sshd.service`）与 `/var/log/auth.log`/`/var/log/secure`。正常单次隧道表现为：客户端主机到 `<SSH_HOST>:<SSH_PORT>` 的公钥认证成功记录（常见关键字 `Accepted publickey for <SSH_USER>`，含来源地址与端口、密钥指纹/类型会话行）、会话打开 `session opened`/`pam_unix(sshd:session): session opened`、一段较长的会话持续，直至断开时出现 `Connection closed by ...`、`session closed` 或 `Disconnected from ...` 记录。反向转发建立时服务端 sshd 会有与远程端口转发请求/绑定相关的日志（具体措辞随版本变化；`LogLevel VERBOSE` 可增加密钥指纹与更多会话细节），转发被拒时出现拒绝或绑定失败类错误。异常/重连观测：同一 `<SSH_USER>` 与同一客户端来源或密钥指纹在短时间内多次 `Accepted publickey`、`session opened`/`session closed` 成对出现；认证失败时出现 `Failed publickey for invalid user`/`Failed publickey for <SSH_USER>`、`Connection closed by authenticating user`、`maximum authentication attempts exceeded` 等重复记录；主机密钥校验失败通常发生在客户端侧，服务端看到的是握手阶段断开或认证前关闭。误报：运维自动化、配置管理与健康检查也会用专用账号周期性 SSH 登录，需要结合测试账号白名单、来源、密钥指纹、会话是否申请远程转发与目标端口映射判断；日志可能被轮转/清理或降级，不能只依赖单一关键字。
- **`ss -lntp` 出现 sshd 监听 `127.0.0.1:<REMOTE_PORT>`**：隧道建立后，在跳板机执行 `ss -lntp`（或 `ss -lntp | grep -E ':(<REMOTE_PORT>)\b'`）应看到 `sshd` 相关进程（通常显示 `sshd: <SSH_USER>` 或 sshd 子进程）监听 `127.0.0.1:<REMOTE_PORT>`；若监听为 `0.0.0.0:<REMOTE_PORT>`、`[::]:<REMOTE_PORT>` 或 `*:<REMOTE_PORT>`，说明 `-R` 绑定地址或 `GatewayPorts no`/`authorized_keys` 限制被改动，属于暴露面扩大。结合 `ss -tnp` 可看到 `<SSH_HOST>:<SSH_PORT>` 上来自客户端地址的 ESTABLISHED 长连接（`-p` 需要 root 或相同的受限能力），以及访问者连到 `127.0.0.1:<REMOTE_PORT>` 的短连接。误报：跳板机本机其他服务也可能临时监听该端口；以进程名、用户名、`StartTime` 与端口是否在 `sshd` 进程下稳定存在区分，必要时用 `curl` 做本机回环对照确认转发是否指向自建测试服务。
- **会话建立周期、keepalive（约 20 秒）与退避重连节奏**：客户端 `ServerAliveInterval=20` 使 `ssh` 在空闲时每约 20 秒发送一次 SSH 层 keepalive 请求（`Global Request` 类加密控制消息，不是操作系统默认 2 小时一次的 TCP keepalive），`ServerAliveCountMax=3` 使连续约 60 秒无响应后判定断线，`ConnectTimeout=10` 限制 TCP/握手阶段。被动观测（客户端或跳板机 `tcpdump -i lo`/隔离网卡抓包、Zeek `conn.log`/`weird.log` 或 NetFlow 摘要）可在同一条持久 TCP 连接上看到约 20 秒周期的少量加密小包与长连接持续时间；连接断开后，下一条连接到 `<SSH_PORT>` 的起始时间间隔应落在退避基值 `2→4→8→16→32→60` 秒的 ±20% 抖动范围内（整秒取整），重连成功后再次稳定 ≥60 秒才会复位到 2 秒附近。由于 SSH 流量全部加密，抓包看不到用户名、转发请求内容与端口（TCP 负载为 SSH 二进制协议，仅能看见连接四元组、包长/时序与密钥交换前少量协议识别特征），不能从密文直接读出 `<SSH_USER>` 或 `<REMOTE_PORT>`；观测重点是周期、连接持续性、目的地与源地址关联。误报：其他长连接客户端、SSH 运维会话也可能保持 keepalive；多个正常运维会话叠加时需按进程/连接四元组拆分，不要仅凭「周期 20 秒小包」单独定性。
- **跳板机到目标的异常入站**：在客户端侧（或 `<LOCAL_HOST>` 所在主机）观察对 `<LOCAL_PORT>` 的 TCP 连接。按本卡 `-R` 语义，访问者连接跳板机 `127.0.0.1:<REMOTE_PORT>` 后，由客户端主机上的 `ssh` 进程在客户端网络侧向 `<LOCAL_HOST>:<LOCAL_PORT>` 发起连接；若 `<LOCAL_HOST>` 是与客户端主机分离的内网目标，目标侧会看到来自客户端主机地址（而不是访问者或跳板机公网地址）的入站连接，时间与访问者连接 `<REMOTE_PORT>` 一一对应，且源进程/端口随每次新通道变化；若单机回环，则仅在本机 `lo` 接口可见 `ssh` 进程到 `127.0.0.1:<LOCAL_PORT>` 的连接。观测线索：非预期主机向 `<LOCAL_PORT>` 发起的入站、短连接突发且目的端口固定、源为安装了 `ssh` 客户端的主机/服务账号、与跳板机 `<REMOTE_PORT>` 上的访问活动时间相关；同时监控跳板机 `/proc/net/tcp` 或 `ss -tnp` 中从 `ssh`/`sshd` 进程到转发目标的连接关系（在支持 `-p` 的权限下）。如果观察到跳板机直接向内网目标发起到 `<LOCAL_PORT>` 的入站而并非经客户端侧回源，则不属于本卡 `-R` 机制的预期链路，可能是本地 `-L` 转发或其他代理通道，需单独排查。误报：内网主机间正常服务调用、监控探针、其他 SSH 隧道/跳板（参考 [frp隧道与系统服务封装.md](frp隧道与系统服务封装.md)、[Chisel封装与认证配置.md](Chisel封装与认证配置.md)、[ligolo-ng证书与代理配置.md](ligolo-ng证书与代理配置.md)、[DNS与ICMP备用隧道切换脚本.md](DNS与ICMP备用隧道切换脚本.md)）也会产生类似入站，需要结合目标端口、账号、时间相关性与主机白名单区分。
- **进程与命令行/文件侧观测**：客户端侧常驻进程为 `ssh -N -T -F <SSH_CONFIG> -o BatchMode=yes -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 -o ServerAliveCountMax=3 -o ConnectTimeout=10 -o StrictHostKeyChecking=yes -o UserKnownHostsFile=<KNOWN_HOSTS> -i <SSH_KEY> -p <SSH_PORT> -R 127.0.0.1:<REMOTE_PORT>:<LOCAL_HOST>:<LOCAL_PORT> <SSH_USER>@<SSH_HOST>`，父进程为脚本 `bash reverse_ssh_tunnel.sh` 或 systemd 启动的脚本进程；`ps -eo user,pid,ppid,comm,args` 或 auditd `execve`（`type=SYSCALL` 的 `exe`/`comm`/`a0..an`）可记录 `ssh` 参数与 `-R` 转发规格，命令行中只含路径与端口，不含私钥内容或口令。若使用 systemd 承载（如自建单元），启动/停止在 journald 中留下单元启停与 `Main process exited` 日志（参考库内 systemd 诊断与日志命令卡；本卡未提供单元文件，故不虚构单元名）。文件侧可对 `<SSH_CONFIG>`、`<KNOWN_HOSTS>`、`<SSH_KEY>` 所在目录与日志目录做文件完整性监控或 auditd `-w` 监控，观察私钥权限是否被放宽、`known_hosts` 是否被追加未知主机、日志是否被清空；不要将私钥内容或 `known_hosts` 公钥全文写入工单/日志。误报：运维人员与自动化脚本长跑 `ssh -N -R` 端口转发同样符合上述形态；关键在于主机角色、测试账号白名单、`-R` 目标端口与变更记录是否一致。
- **本卡脚本自产 JSONL 的辅助价值与边界**：`component=sshtunnel` 的 `tunnel.start`/`tunnel.exit`/`backoff.sleep`/`auth.fail`/`auth.alert_suppressed`/`fatal` 日志记录了每次会话启动时间、退出码、分类（`kind=forward|auth|hostkey|network|unknown255`）、持续秒数与下次休眠秒数，可用于把服务端 sshd 认证/断开时间与客户端重连周期对齐，并定位是配置预检失败还是运行期反复认证失败。它只是客户端脚本自报状态，不证明跳板机监听已成功或业务转发可用，也不替代服务端 sshd 日志、`ss -lntp`、目标侧连接与流量观测；日志中 `auth.alert_suppressed` 之后缺少 WARN 不代表隧道恢复正常，可能只是进入告警抑制且仍在重试。
- **防火墙与访问控制边界的证据**：隔离靶场可在跳板机用专用 nftables 表或主机防火墙仅放行测试客户端到 `<SSH_PORT>`、限制访问者仅从跳板机本机回环访问 `<REMOTE_PORT>`；用规则计数器或 `nft monitor trace`（短时锁定用途）确认未授权源访问被丢弃，`ss -lntp` 仍只看到 `127.0.0.1:<REMOTE_PORT>`。若需要验证双机路径，可临时把 `<SSH_HOST>` 换成跳板机隔离网卡地址并保持 `GatewayPorts no` 与回环监听，观察访问者只能从跳板机本机访问 `<REMOTE_PORT>`；不要为测试方便改成 `GatewayPorts yes` 或放开公网。清理防火墙规则时按添加时对称删除，不执行清空整机规则的操作。

ATT&CK 回填（名称与编号仅作出处标注，战术归属以官方页面为准）：

| 编号与名称 | 本卡对应点 | 适用条件与误报/误用边界 |
| --- | --- | --- |
| [T1572 Protocol Tunneling](https://attack.mitre.org/techniques/T1572/)（Command and Control） | 通过 SSH 远程转发把跳板机 `<REMOTE_PORT>` 的 TCP 连接隧道化到客户端侧 `<LOCAL_HOST>:<LOCAL_PORT>`，用协议封装承载内部服务流量 | SSH 本身是标准远程管理协议，单看存在 SSH 长连接不构成异常；区分点是 `-N -T -R` 长驻进程、非标准测试端口、稳定 keepalive 与固定目标端口的组合，需结合资产基线与账号白名单；生产运维隧道也会命中，不单独据此定性 |
| [T1090.002 Proxy: External Proxy](https://attack.mitre.org/techniques/T1090/002/)（Command and Control） | 以独立跳板机作为外部代理节点接受访问者连接并转发到客户端侧目标，客户端仅发起出站 SSH 连接即可暴露内网服务 | 纯单机回环实验没有外部代理节点，只能按「代理转发机制」教学归类；云跳板、VPN、运维堡垒机与正常反向代理也可能呈现类似路径，需结合主机角色与流量方向、访问者来源判断 |

## 清理与回滚

以下清理只针对本卡自建实验对象；不要通配删除系统目录、不要用 `pkill -f ssh`/`killall ssh` 误停同机其他 SSH 会话，也不要清空整机防火墙规则。

- **停止脚本与子进程**：交互前台运行时在终端发送 `Ctrl-C`（SIGINT）或先 `kill -TERM <脚本PID>`（仅杀本卡启动的 `reverse_ssh_tunnel.sh`），观察日志出现 `signal.stop` 且进程退出 0；确认没有遗留子进程：`pgrep -a -P <脚本PID>` 为空，再检查 `ps -eo user,pid,ppid,comm,args | grep -E 'ssh .*-R 127\.0\.0\.1:<REMOTE_PORT>'` 无本卡残留。若由自建 systemd 单元承载，只对确认属于本实验的单元执行 `systemctl stop <实验单元名>`（先 `systemctl cat` 核对 `ExecStart` 指向本脚本），不要触碰其他 SSH 或运维单元；若脚本卡死可 `kill -KILL` 仅限本卡脚本 PID，之后仍要核对子进程已被终止。
- **服务端撤销转发授权与测试账号**：在跳板机删除或注释 `authorized_keys` 中本实验对应的那一行（先备份原文件并核对删的是 `permitlisten="127.0.0.1:<REMOTE_PORT>"` 与对应测试公钥的行，不要整文件清空）；从 `sshd_config` 的 `Match User <SSH_USER>` 块删除 `AllowTcpForwarding remote`、`GatewayPorts no`、`PermitListen 127.0.0.1:<REMOTE_PORT>` 等本实验新增行并恢复原配置，先运行 `sshd -t` 确认语法，再重载 sshd；若专用测试用户确由本次实验创建且确认无进程使用，可 `userdel <SSH_USER>`（只删本卡新建账号，不删宿主机已有账号；家目录内 `.ssh/authorized_keys` 仅在本实验专用目录内清理，避免误删共享目录）。
- **删除临时密钥、known_hosts 条目与配置**：确认没有本卡 `ssh` 子进程仍持有 `<SSH_KEY>` 后，删除本次生成的测试私钥与其 `.pub`（若原本不存在；路径按 `--ssh-key`/`CSKF_SSH_KEY` 实际值，绝不删除宿主机既有密钥），从 `<KNOWN_HOSTS>` 中移除本实验测试主机条目或删掉仅为本实验创建的 `known_hosts` 文件（若文件为既有配置则只删对应行，先备份）；删除临时 `ssh_config` 或其中本实验 `Host` 块、本卡 `cskf.json`、脚本日志 `cskf.jsonl`、`--check`/运行产生的临时文件（`/tmp/cskf-ssh-tunnel.*` 正常退出应由 trap 删除，若异常残留按 `ls -l` 核对属主与时间后逐个删除，不用通配删 `/tmp`）。测试密钥含 passphrase 为空时尤其要确认文件已被删除，且不要把测试密钥或日志副本留在仓库、压缩包或工单附件中。
- **回滚配置与复验**：恢复实验前的 `sshd_config`、`authorized_keys` 与 `ssh_config` 备份后，执行 `sshd -t` 并重载；确认跳板机 `ss -lntp` 不再出现 `127.0.0.1:<REMOTE_PORT>`（`ss -lntp | grep -E ':([0-9]+)'` 对照实验前端口快照，示例端口 `<REMOTE_PORT>` 替换为实际值），`ss -tnp` 无到 `<SSH_HOST>:<SSH_PORT>` 的本卡 ssh 残留连接；客户端 `bash reverse_ssh_tunnel.sh --check --config <CONFIG_FILE>` 若因文件已清理而失败属预期，不需要保留该配置；确认客户端的自建测试服务是本卡启动的才停止，别停宿主机既有 `127.0.0.1:<LOCAL_PORT>` 服务。若曾用防火墙规则限定端口，按添加时的对称规则删除（`nft delete table` 本卡自建表或逐条 `iptables -D`），并用 `nft list ruleset`/`iptables-save` 与实验前导出对比确认只剩原规则。若做过 systemd 承载，`systemctl disable --now <实验单元名>` 后删除自建单元文件并 `systemctl daemon-reload`。最后核对 `git status` 中未残留测试字节、日志、密钥与配置副本（本卡本身只提交 Markdown 文档）。

## 来源与许可

### 库内文件

- 规范与交接：[数据契约](../../../../../项目文档/数据契约.md)（「代码卡」卡头、分段、构建/校验与收尾四节）、[写作规范](../../../../../项目文档/写作规范.md)（详尽注释与写法）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与分段注释细则）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-107 需求行；本次按任务限制只写目标文件，未更新认领状态与交付记录，未改目录 `README.md`）。
- 同组隧道卡与排版参考：[frp隧道与系统服务封装.md](frp隧道与系统服务封装.md)（隧道类配置卡结构、检测观测与清理写法参考；本卡未照搬其证据状态）、[Chisel封装与认证配置.md](Chisel封装与认证配置.md)、[ligolo-ng证书与代理配置.md](ligolo-ng证书与代理配置.md)、[CloudflareTunnel与访问策略.md](CloudflareTunnel与访问策略.md)、[DNS与ICMP备用隧道切换脚本.md](DNS与ICMP备用隧道切换脚本.md)。
- 注释与脚本风格参考：[Ekko计时器.md](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)（新版代码卡「一段解析 + 一个代码块 + 条件/检测噪声」排布与收尾四节格式参照）。

### 官方文档与上游出处（核对日期 2026-12-23，本卡未联网重新抓取）

| 来源 | 原始地址 | 版本与核对内容 | 许可与适用条件 |
| --- | --- | --- | --- |
| OpenBSD/OpenSSH 手册：`ssh(1)`、`ssh_config(5)`、`sshd_config(5)` | <https://man.openbsd.org/ssh> ；<https://man.openbsd.org/ssh_config> ；<https://man.openbsd.org/sshd_config> | OpenSSH 9.x 客户端与 sshd 选项语义：`-N`、`-T`、`-F`、`-G`（`ssh -G` 解析并打印有效配置）、`-o` 选项、`-i`、`-p`、`-R` 远程转发、`BatchMode`、`ExitOnForwardFailure`、`ServerAliveInterval`、`ServerAliveCountMax`、`ConnectTimeout`、`StrictHostKeyChecking`、`UserKnownHostsFile`、`GatewayPorts`、`AllowTcpForwarding`、`PermitListen`、`PermitOpen`、`Match`、`authorized_keys` 的 `restrict`/`port-forwarding`/`permitlisten`/`from`；本卡按手册语义静态撰写，未在目标 9.x 小版本上实测复核 | OpenSSH 源码与手册为 BSD/ISC 风格许可（具体条款以发行版与上游 `LICENCE` 文件为准）；本卡未复制 OpenSSH 源码或手册正文，仅作机制引用与选项说明 |
| OpenSSH 发布说明 | <https://www.openssh.com/releasenotes.html> | OpenSSH 9.x 版本线、`ssh -G` 与 sshd 相关特性变化参考；具体补丁版本与发行版打包以目标主机 `ssh -V` 与 `sshd -V` 为准 | 文档与发布说明归 OpenSSH 项目所有；本卡只作版本基线与引用标注 |
| jq 官方手册与发布页 | <https://jqlang.org/manual/> ；<https://github.com/jqlang/jq/releases> | jq 1.7+ 过滤器语法（`--arg`、`has()`、`type`、`floor`、`keys`、`error()`）、`jq -e`、`--version` 输出格式；本卡用 jq 完成 JSON 语法/类型检查与字段提取 | jq 采用 MIT 风格许可（`COPYING` 以发布仓库为准）；本卡只调用命令行接口，不复制其源码 |
| Bash 官方手册（GNU Bash Reference Manual） | <https://www.gnu.org/software/bash/manual/bash.html> | Bash 5.x `set -Eeuo pipefail`、`trap`、`wait`、关联数组与数组参数、nameref、`local -n`、`RANDOM`、`${var^^}`、`[[ -v ]]` 等语义 | GNU Bash 按 GPL-3.0-or-later 分发；本卡只把 Bash 作为脚本运行时引用，未复制其源码 |
| GNU Coreutils 手册（`date`、`stat`、`realpath`、`mktemp`、`od`、`chmod`、`rm`） | <https://www.gnu.org/software/coreutils/manual/coreutils.html> | `date -u +%Y-%m-%dT%H:%M:%S.%3NZ`、`stat -L -c %a/%s`、`realpath -m`、`mktemp` 模板与权限、`od -An -tx1 -N3` 等 Linux 常用选项；不同实现（BusyBox）可能不支持部分选项，本卡以 GNU coreutils 为基线 | GNU Coreutils 按 GPL-3.0-or-later 分发；本卡只调用命令行工具 |
| MITRE ATT&CK：T1572、T1090.002 | <https://attack.mitre.org/techniques/T1572/> ；<https://attack.mitre.org/techniques/T1090/002/> | Protocol Tunneling 与 Proxy: External Proxy 编号与名称对照 | © The MITRE Corporation，CC BY-SA 4.0；编号与名称仅作出处标注与事实映射 |

### 许可

本卡文字、Bash 教学脚本 `reverse_ssh_tunnel.sh` 与示例配置均为项目原创补写，采用 MIT 许可；未复制 OpenSSH、jq、GNU Bash 或 Coreutils 源码，相关工具与手册按各自原许可使用。MITRE ATT&CK 编号与名称归 The MITRE Corporation 所有并按 CC BY-SA 4.0 标注。示例中的 `127.0.0.1`、端口 `2222`/`18080`/`8080`、测试账号 `cskf-tunnel`、别名 `cskf-tunnel-lab`、路径 `/etc/cskf-tunnel/...`、退避默认 `2..60`、合成日志时间戳与占位公钥 `AAAA...` 均为隔离靶场虚构或占位值，不含真实域名、公网 IP、密钥、口令或令牌。适用条件为 Bash 5.x、OpenSSH 9.x 客户端、jq 1.7+ 与 Linux/GNU coreutils，且只在已授权隔离靶场、自有测试主机与自建测试服务上运行；任何人不得将本卡参数指向未授权主机或公网目标。

证据状态：**文档核对**（静态阅读库内规范、OpenSSH/jq/Bash/Coreutils 手册语义与交接需求行撰写脚本；本次未执行脚本、未运行 `bash -n` 或 `--check`、未在实机启动 sshd 或跳板机、未采集实机事件与流量）。

取得日期：2026-12-23。
