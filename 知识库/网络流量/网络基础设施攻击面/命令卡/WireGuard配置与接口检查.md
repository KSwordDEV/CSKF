# WireGuard 配置与接口检查（R-NET-02）

- 服务：WireGuard VPN
- 端口：UDP（默认 51820，可自定义）
- 动作：生成密钥、校验/启动配置并查看接口与对端状态
- 工具：`wg`、`wg-quick`、`ip`
- 适用系统与版本：wireguard-tools v1.0.x；靶场实测 v1.0.20260223
- 前提：本机具备 root 或 CAP_NET_ADMIN 创建 wg 接口；仅使用授权配置
- 占位符：`<INTERFACE>`、`<WG_CONF>`、`<PEER_IP>`
- 证据状态：靶场实测

## 密钥与配置校验

```bash
wg genkey > wg.key && chmod 600 wg.key && wg pubkey < wg.key > wg.pub
```
条件：需要在本地生成 WireGuard 公/私钥对时使用；私钥不要打印或提交。
作用：genkey 生成曲线 25519 私钥，chmod 600 限制权限，pubkey 从私钥推导公钥。

```bash
wg-quick strip <WG_CONF>
```
条件：启动前校验 wg-quick 配置语法并查看展开后的 wg 配置时使用。
作用：strip 读取 wg-quick 配置，输出去掉 wg-quick 专有指令后的配置文本。

## 启动与状态

```bash
wg-quick up <WG_CONF>
```
条件：在授权主机上创建 WireGuard 接口并按配置添加地址/路由时使用。
作用：wg-quick 解析配置后执行 `ip link add`、`wg addconf`、`ip address add` 等步骤。

```bash
ip link show <INTERFACE>
```
条件：确认 wg 接口已创建、UP 状态与 MTU 时使用。
作用：ip link show 显示指定接口的标志（POINTOPOINT,NOARP,UP,LOWER_UP）与 mtu。

```bash
wg show <INTERFACE>
```
条件：查看监听端口、对端公钥与最新握手信息时使用。
作用：wg show 显示接口 public key、private key (hidden) 与 peers 状态。

```bash
wg-quick down <WG_CONF>
```
条件：测试或任务结束、需要删除接口与路由时使用。
作用：wg-quick down 停止并删除配置中定义的 WireGuard 接口。

## 预期输出与失败分支

- 配置示例字段：`[Interface]` 的 `PrivateKey`/`Address`/`ListenPort`，`[Peer]` 的 `PublicKey`/`Endpoint`/`AllowedIPs`。
- `wg-quick up` 输出执行步骤（`[#] ip link add dev <INTERFACE> type wireguard`、`wg addconf`、`ip -4 address add ...`、`ip link set mtu ... up`），`rc=0`。
- `ip link show` 显示 `<POINTOPOINT,NOARP,UP,LOWER_UP> mtu ...`；`wg show` 显示 `public key: <公钥>`、`private key: (hidden)`、`listening port: <端口>`。
- 密钥长度错误：`Key is not the correct length or format`；接口已存在：`add dev <INTERFACE> failed: File exists`。
- 内核不支持/无权限：`Operation not supported` 或 `RTNETLINK answers: Operation not permitted`。
- 对端未握手时 `wg show` 的 peer 无 `latest handshake`，`transfer` 为 0。

## 对应检测观测

- 主机新增 wg 接口、UDP 高端口监听与出站 WireGuard 握手包。
- 隐藏隧道与 C2 流量特征，见 [C2 流量与协议特征检测映射](../../控制通道与远程任务/C2流量与协议特征/检测映射.md)。
- 接口/路由变更审计与网络日志，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 wireguard-tools v1.0.20260223 靶场实测及 `wg --help`、`man wg-quick`。
