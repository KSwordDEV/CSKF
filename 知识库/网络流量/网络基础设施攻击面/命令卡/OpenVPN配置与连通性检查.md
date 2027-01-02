# OpenVPN 配置与连通性检查（R-NET-02，含 R-KALI-160 补写）

- 服务：OpenVPN ｜ 端口：UDP/TCP 1194（可自定义） ｜ 动作：生成静态密钥、启动服务端/客户端配置并确认握手与配置错误 ｜ 工具：`openvpn` ｜ 适用系统与版本：OpenVPN 2.6–2.7（核对 2.7.10，Kali 包 2.7.10-1，OpenSSL 3.x） ｜ 前提：本机可运行 OpenVPN；静态密钥模式仅用于授权靶场，生产应使用 TLS 模式；用户名口令认证需准备 600 权限的凭据文件，避免出现在命令行 ｜ 占位符：`<SERVER_CONF>`、`<CLIENT_CONF>`、`<TLS_CLIENT_CONF>`、`<PEER_IP>`、`<PORT>`、`<AUTH_FILE>`、`<STATUS_FILE>` ｜ 证据状态：靶场实测（既有卡）/文档核对（R-KALI-160 补写；原 R-NET-02 段落保留原靶场实测）

## 静态密钥与启动

`openvpn --genkey secret ta.key`
条件：在隔离靶场生成旧式静态预共享密钥时使用；需限制文件权限。
作用：`--genkey secret` 生成 2048 位静态密钥并写入 `ta.key`（文件权限 600）。
`openvpn --config <SERVER_CONF>`
条件：按配置文件启动 OpenVPN 服务端（静态密钥或 TLS 模式）时使用。
作用：`--config` 读取配置文件的全部指令；静态密钥模式在 2.7 需要允许弃用选项。
`openvpn --config <CLIENT_CONF>`
条件：启动客户端并与服务端建立隧道时使用；客户端配置应与服务端 `cipher`/`port` 匹配。
作用：`--config` 读取客户端配置并连接 `remote` 指定的地址。

## 配置错误示例

`openvpn --config <TLS_CLIENT_CONF>`
条件：TLS 模式缺少客户端认证材料时，用于确认报错文本。
作用：`--config` 读取配置；若未指定 `--cert`/`--key`、`--pkcs12` 或 `--auth-user-pass` 则直接报 Options error。

## 预期输出与失败分支

- 成功握手：服务端/客户端日志出现 `Peer Connection Initiated with [AF_INET]<PEER_IP>:<PORT>` 与 `Initialization Sequence Completed`。
- 静态密钥模式缺少弃用选项：`Options error: DEPRECATION: No tls-client or tls-server option in configuration detected...`；加入 `allow-deprecated-insecure-static-crypto` 后继续。
- 客户端未设置 `nobind`：`Socket bind failed on local address ...: Address already in use`（与服务端/其他实例端口冲突）。
- TLS 客户端缺少认证：`Options error: No client-side authentication method is specified. You must use either --cert/--key, --pkcs12, or --auth-user-pass`，`rc=1`。
- cipher 不匹配/超时：日志提示 `Event: cipher` 或 `TLS Error`；按服务端 `cipher`/`data-ciphers` 对齐。

## 对应检测观测

- 1194/UDP 或自定义端口的 VPN 握手流量与异常证书/静态密钥使用。
- 接入型隧道与 C2 隧道区分观测，见 [C2 流量与协议特征检测映射](../../控制通道与远程任务/C2流量与协议特征/检测映射.md)。
- 网络层连接与失败日志，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。

## 用户名口令认证与配置自检（R-KALI-160 补写）

`openvpn --version`
条件：连接前确认本机 OpenVPN 版本与编译特性（是否带某加密库/插件）时使用。
作用：打印版权、版本与编译特性后退出，不读取配置、不建立连接；排错时先记录该输出。
`openvpn --show-ciphers`
条件：需要确认当前构建支持哪些数据通道 cipher、与对端 `data-ciphers` 对齐时使用。
作用：独立列出可用 cipher（不联网）；TLS 套件用 `--show-tls`，摘要算法用 `--show-digests`。
`openvpn --config <CLIENT_CONF> --auth-user-pass <AUTH_FILE> --auth-nocache`
条件：服务端使用用户名/口令认证、凭据文件已按 600 权限保存时使用。
作用：`--auth-user-pass` 读取文件（第一行用户名、第二行口令），`--auth-nocache` 用后即从内存清除凭据；不要以 `--auth-user-pass 用户名/口令` 形式把口令写进命令行。
`openvpn --config <CLIENT_CONF> --auth-user-pass --auth-nocache`
条件：没有凭据文件、只能在交互终端输入用户名/口令时使用。
作用：不带文件参数时从 stdin/终端提示输入；配合 `--auth-nocache` 避免长期驻留内存，脚本化场景仍应改用受限权限的凭据文件。
`openvpn --config <CLIENT_CONF> --status <STATUS_FILE> 5`
条件：需要持续观察连接状态与流量统计、判断是否真正建立隧道时使用。
作用：`--status` 每 5 秒把运行状态写入文件；客户端/点对点模式记录流量统计，服务端多客户端模式列出客户端表，便于与日志对照。
`openvpn --test-crypto`
条件：怀疑加密库/平台兼容问题、需要先做本地自检而不连接任何服务器时使用。
作用：运行内置加密自检（可加 `--verb 9` 提升输出）；只验证本机 crypto 功能，不代表远端可达或配置正确。

## 参数核对与勘误（R-KALI-160）

- `--auth-user-pass` 的可选参数是凭据文件：第一行用户名、第二行口令；省略参数时从终端/stdin 读取。`--auth-nocache` 会立即清除 `--askpass`/`--auth-user-pass` 的凭据，配合 `--daemon`/`--chroot` 时凭据文件要用绝对路径（OpenVPN 手册 Generic Options）。
- `--version` 与 `--help` 是独立模式，不读取配置；`--show-ciphers`、`--show-digests`、`--show-tls` 也是独立列表模式，适合在连接前确认构建能力。
- 配置读取：`--config file` 读取配置；当命令行只有一个文件名时等价于 `--config file`；配置文件支持嵌套、引号与 `#`/`;` 注释。
- 常用连接项：`--remote host [port]`、`--proto udp|tcp-client|tcp-server`（含 udp4/udp6 变体）、`--dev tun|tap`（缺省 tun）、`--connect-retry n [m]` 与 `--connect-retry-max n` 控制重试与退避。
- `--status file [n]` 每 n 秒写状态文件；`--test-crypto` 是本地自检模式，不是连通性测试；真正的握手结果看日志 `Initialization Sequence Completed`。
- 凭据文件属于敏感材料：权限 600、不要提交、不要出现在命令行或脚本历史；排错日志里也不要打印文件内容。

## 补写失败分支与检测观测（R-KALI-160）

- `--auth-user-pass` 文件不存在或权限不足：启动阶段报无法打开文件/权限错误，不会进入认证；确认路径、所有者和 600 权限。
- 凭据文件格式错误（只有一行、第一行空、口令含多余空格）：认证失败 `AUTH_FAILED`；按“第一行用户名、第二行口令”逐行核对。
- 交互模式在无终端环境运行：`--auth-user-pass` 不带文件时会等待输入，脚本/服务里会挂起；改用凭据文件并配合 `--auth-nocache`。
- `--show-ciphers`/`--test-crypto` 成功但连接失败：它们只验证本机构建，不验证远端端口、证书或口令；回到 `--config` + 日志排查。
- `--status` 路径不可写：状态文件创建失败；换成运行用户可写的目录，并注意状态文件含连接元数据。
- 检测观测：VPN 网关日志出现同一账号的重复 `AUTH_FAILED` 或短时间重连；`--auth-nocache` 只会减少本机内存驻留，不改变网关侧认证日志；客户端本机可见 openvpn 进程、tun/tap 接口与状态文件写入。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 OpenVPN 2.7.8 靶场实测及 `openvpn --version`、OpenVPN 手册。
- 补写来源（R-KALI-160）：Kali `openvpn` `2.7.10-1`（`pool/main/o/openvpn/openvpn_2.7.10-1_amd64.deb`，SHA-256 `fc754d5483ecd412eb6189a497557c71f1184125156213a770c011534a6cd770`）包内 `openvpn.8` 与示例 `client.conf`；上游 `OpenVPN/openvpn` v2.7.10 的 `src/openvpn/options.c`（`--version`/`--help`/`--auth-user-pass`/`--status`/`--test-crypto` 等帮助文本）；取得 2026-12-31 UTC；仅静态核对，未运行 openvpn、未建立 VPN 连接；OpenVPN 为 GPL-2.0，项目补写部分采用 MIT。
