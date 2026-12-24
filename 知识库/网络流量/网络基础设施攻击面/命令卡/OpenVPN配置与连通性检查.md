# OpenVPN 配置与连通性检查（R-NET-02）

- 服务：OpenVPN ｜ 端口：UDP/TCP 1194（可自定义） ｜ 动作：生成静态密钥、启动服务端/客户端配置并确认握手与配置错误 ｜ 工具：`openvpn` ｜ 适用系统与版本：OpenVPN 2.6–2.7（核对 2.7.8，OpenSSL 3.6.5） ｜ 前提：本机可运行 OpenVPN；静态密钥模式仅用于授权靶场，生产应使用 TLS 模式 ｜ 占位符：`<SERVER_CONF>`、`<CLIENT_CONF>`、`<TLS_CLIENT_CONF>`、`<PEER_IP>`、`<PORT>` ｜ 证据状态：靶场实测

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

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 OpenVPN 2.7.8 靶场实测及 `openvpn --version`、OpenVPN 手册。
