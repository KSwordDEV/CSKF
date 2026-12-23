# VPN/ZTNA 与网络设备会话复用（R-LAT-27）

- 服务：VPN/ZTNA 客户端与网关、网络设备管理面（SSH/HTTPS API） ｜ 端口：443/tcp、22/tcp、500/udp、4500/udp、51820/udp ｜ 动作：核对本机隧道与路由、只读查看设备会话/配置、验证会话复用条件与清理 ｜ 工具：`wg`、`openvpn`、`ssh`、`curl`、设备厂商 CLI ｜ 适用系统与版本：Linux Kali（WireGuard、OpenVPN、OpenSSH 客户端）；Cisco ASA/FortiOS 等设备命令按厂商文档核对 ｜ 前提：仅限明确授权的自有网络与设备管理面；使用已授权账号、密钥或配置；不修改生产设备配置，不导出无关用户数据 ｜ 占位符：`<VPN_CONFIG>`、`<WG_IFACE>`、`<DEVICE_HOST>`、`<DEVICE_USER>`、`<SSH_KEY>`、`<MGMT_URL>`、`<API_PATH>`、`<API_TOKEN>`、`<LOCAL_PORT>`、`<REMOTE_CIDR>` ｜ 证据状态：文档核对

## 本机隧道与设备管理面查询

`wg show`
条件：本机已安装 WireGuard 工具并已配置授权测试接口时使用。
作用：列出 WireGuard 接口、对端、最近握手与传输统计；未安装或未创建接口时会返回错误或无输出，不能据此判断远端 VPN 不可达。

`wg show <WG_IFACE> allowed-ips`
条件：已确认 `<WG_IFACE>` 是授权测试隧道接口、需要核对对端允许路由时使用。
作用：显示该接口允许的地址范围，用于判断是否存在过宽路由与会话复用风险；不要修改对端配置。

`openvpn --config <VPN_CONFIG>`
条件：已取得授权测试 OpenVPN 配置、确认配置中证书与远程网关属于授权范围时使用。
作用：按 `<VPN_CONFIG>` 建立客户端连接并在前台输出协商状态；认证失败、证书过期或路由冲突时按输出错误码处理，测试后断开。

`ssh -i <SSH_KEY> <DEVICE_USER>@<DEVICE_HOST>`
条件：已获得授权设备管理账号与密钥、管理面 SSH 可达且允许只读检查时使用。
作用：以 `<SSH_KEY>` 登录 `<DEVICE_HOST>` 进行只读会话核对；登录失败、密钥不匹配或 ACL 限制时应记录并停止，不尝试口令爆破。

`ssh -i <SSH_KEY> <DEVICE_USER>@<DEVICE_HOST> "show vpn-sessiondb summary"`
条件：仅在目标确认为 Cisco ASA/FTD 等支持该命令的设备、且授权执行只读会话查询时使用。
作用：读取设备侧 VPN 会话摘要；不同厂商/版本命令不同（如 `show vpn-sessiondb`、`display sslvpn session` 或厂商 REST API），失败时以设备实际命令树为准。

`ssh -i <SSH_KEY> <DEVICE_USER>@<DEVICE_HOST> "show running-config"`
条件：仅在授权设备、明确允许导出配置并已约定脱敏/销毁流程时使用。
作用：只读导出设备运行配置用于核对认证、会话与隧道配置；输出可能含预共享密钥、证书与用户信息，禁止写入卡片或普通日志。

`curl -s -H "Authorization: Bearer <API_TOKEN>" "<MGMT_URL><API_PATH>"`
条件：已取得授权只读 API 令牌、明确 `<MGMT_URL><API_PATH>` 属于测试设备且接口为只读查询时使用。
作用：以 Bearer 令牌调用管理 API 读取状态；401/403 表示令牌、权限或来源限制，不要对生产接口进行自动化轮询。

## 会话复用与清理边界

`ssh -L <LOCAL_PORT>:<REMOTE_CIDR>:443 -i <SSH_KEY> <DEVICE_USER>@<DEVICE_HOST>`
条件：仅限授权测试设备与明确批准的端口转发场景，且已记录本地监听端口和访问范围时使用。
作用：通过已授权 SSH 会话建立本地端口转发到 `<REMOTE_CIDR>:443`；测试结束立即关闭会话并确认本地端口不再监听。

`wg-quick down <WG_IFACE>`
条件：已确认 `<WG_IFACE>` 为本次测试创建且当前无其他业务流量依赖时使用。
作用：关闭并清理该 WireGuard 接口；清理前确认路由和 DNS 已恢复，避免影响主机其它连接。

判读：相关远程认证与端口转发背景见 [OpenSSH 认证通道与权限隔离边界](../../../../远程访问/OpenSSH认证通道与权限隔离边界/README.md)，Windows 远程会话对照见 [RDP](../Windows横向/RDP.md)。VPN/ZTNA 会话令牌、设备配置导出与管理面复用需要同时满足授权、账号权限、MFA/条件访问、来源控制与网络可达；任何会话复用都应在测试后撤销会话、轮换临时凭据并恢复配置，不把单次连接成功当作长期访问。

## 预期输出与失败分支

- `wg: command not found` 或 `No such device`：本机未安装 WireGuard 或未创建对应接口；记录环境缺失，不把它当作隧道失败。
- OpenVPN 输出 `Options error`、`AUTH_FAILED`、`TLS handshake failed` 或证书错误：配置语法、账号、证书或网关策略不匹配；按错误类型停止排查。
- SSH 返回 `Permission denied`、`Host key verification failed` 或连接超时：密钥/账号、主机指纹或网络 ACL 不满足；不要关闭指纹校验后盲目重试。
- 设备 CLI 返回 `% Invalid input`、授权不足或命令被禁用：设备型号/OS 与命令不匹配或权限受限；以厂商命令树和审计日志核对。
- 管理 API 返回 `401`/`403`：令牌过期、权限不足、MFA/来源限制或 API 路径错误；不要将 401 误判为网络不可达。
- 清理后仍存在本地监听、路由或会话：立即核对 `ssh` 转发与 WireGuard 状态并手动关闭，避免给其他测试或主机留下持久入口。

## 对应检测观测

- VPN/ZTNA：网关登录与登出、MFA 成功/失败、会话创建/复用/撤销、异常来源 IP、设备合规与条件访问拒绝；关注同一令牌短时间跨设备使用。
- 网络设备：管理面 SSH/HTTPS 登录、配置读取/导出、AAA/TACACS+/RADIUS 日志、会话表变化与配置变更审计；只读命令与配置导出应纳入基线。
- 网络流量：443/22/500/4500/51820 的异常连接、隧道建立后横向访问与 DNS 查询；结合 [Suricata 流量检测](../../../../../检测响应/Suricata流量检测/README.md)。
- 端点：SSH 配置/密钥文件变化、`curl`/`openvpn`/`wg` 进程与 API 令牌落地、清理后残留监听端口；结合 [横向检测映射](../../检测映射.md) 与 [Sigma 规则](../../../../../检测响应/Sigma规则/README.md)。

## 来源与许可

- 本机环境未连接 VPN 网关或网络设备，未执行真实 `openvpn` 连接、设备 CLI 或管理 API 查询；命令语法按 WireGuard `wg(8)`/`wg-quick(8)`、OpenVPN 手册、OpenSSH 手册与主流设备厂商只读命令文档核对。
- VPN/ZTNA 会话管理与设备审计语义参考厂商官方文档与本库远程访问章节；相关工具与设备固件按各自许可/条款使用。
