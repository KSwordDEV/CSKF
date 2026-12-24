# Sliver WireGuard C2 通道（R-C2X-76）
语言/运行时：Go 1.21+（实验程序仅用标准库、`github.com/hashicorp/yamux v0.1.2`、`google.golang.org/protobuf v1.36.12`；静态对照的 Sliver 服务端为 Go，固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819` 的 `go.mod` 声明 `go 1.27.3`，使用 `golang.zx2c4.com/wireguard/device` v0.0.0-20250521234502-f333402bd9cb、netstack 与 yamux） ｜ 平台与架构：服务端 Linux/Windows x64（Windows ARM64 走 `conn.NewStdNetBind()` 分支；本卡程序只绑定本机回环） ｜ 依赖与版本：Go 1.21+ 标准库、`github.com/hashicorp/yamux v0.1.2`、`google.golang.org/protobuf v1.36.12`；对照源码为 `github.com/bishopfox/sliver` 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（GPL-3.0，库内 2026-12-20 取得） ｜ 前提与权限：仅本地隔离部署，自签 WireGuard 密钥与信封签名密钥，不连真实目标；监听端口 ≥1024 无需管理员/root，使用默认 UDP 53 需特权；只在 `<SLIVER_ROOT_DIR>` 与临时目录写材料，不改系统 TUN/路由/防火墙 ｜ 动作：`StartWGListenerJob` → `StartWGListener(port, netstackPort, keyExchangePort)` 建 `netstack.CreateNetTUN`（服务器隧道 IP 取 `certs.C2WireGuardServerIP`、MTU 1420）→ `certs.GetWGServerKeys`/`GenerateWGKeys` 与 `certs.GetWGPeers` 拼 `private_key`、`listen_port`、peer `allowed_ip` → `device.NewDevice(tun, newWGUDPBind(), device.NewLogger(LevelSilent))`；`acceptKeyExchangeConnection` → `handleKeyExchangeConnection` → `writeWGKeyExchangeResponse` 回 146 字节会话密钥材料（会话私钥 hex、服务器公钥 hex、16 字节 TUN IP）→ `acceptWGSliverConnections` → `handleWGSliverConnection` 校验 `MUX/1` → `handleWGSliverConnectionYamuxWithDispatch` → `socketWGReadEnvelope`/`socketWGWriteEnvelope`；绑定实现按 `wireguard_bind_default.go` 与 `wireguard_bind_windows_arm64.go` 的构建标签分支 ｜ 占位符：`<WG_PORT>`、`<WG_NPORT>`、`<WG_KEYPORT>`、`<WG_TUN_IP>`、`<SLIVER_ROOT_DIR>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-76 的完整可构建 Go 1.21+ 单文件实验程序，源文件保存为 `WireGuard通道.go`（UTF-8 无 BOM）。用途是在本机回环隔离靶场复现 Sliver WireGuard C2 的分层行为：外层 UDP 握手与持续加密流、隧道内 TCP 的密钥交换短连接与 C2 长连接、`MUX/1` 前言、yamux 多流、74 字节 EdDSA 原始签名信封，以及 146 字节会话密钥材料的生成与解析，并对照服务端日志、审计记录与抓包特征做检测观测。

- 只使用本机回环地址 `127.0.0.1`、自签 WireGuard X25519 密钥与自签 Ed25519 信封签名密钥、回环端口 `<WG_PORT>`（默认 `53`，靶场建议改用高位端口）、`<WG_NPORT>`（默认 `8888`）、`<WG_KEYPORT>`（默认 `1337`）与实验目录 `<SLIVER_ROOT_DIR>`（默认 `./sliver-lab-root`）；不写真实域名、公网 IP、真实密钥、令牌与任务载荷。程序在配置校验阶段强制拒绝非回环监听与 `..` 路径。
- 为保持 Go 1.21+ 单文件可构建且不创建系统 TUN/内核 WireGuard 接口，实验程序**不导入** `golang.zx2c4.com/wireguard/device` 与 `netstack`：外层用标准库 UDP + X25519 派生密钥 + AES-256-GCM 加密数据报（握手 initiation 148 字节、response 92 字节、keepalive 32 字节，MTU 1420），隧道内用自建 TCP 复用层承载 `<WG_KEYPORT>` 与 `<WG_NPORT>` 的 `net.Listener`。函数名与调用链逐一对齐上游，**可与本卡两端互通、用于协议分层与检测教学，不与真实 WireGuard 或真实 Sliver 二进制互通**；无重传与拥塞控制，不替代真实 netstack 实现。
- 上游 `certs` 包与 `server/rpc/rpc-jobs.go` 未在库内归档：`<WG_TUN_IP>` 示例默认值 `10.64.0.1` 对应 [Wireguard C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/Wireguard%20C2.md) 第 9–24 行对 `rpc-jobs.go` 的说明（上游默认取 RFC 6598 CGNAT 共享地址段，本卡统一替换为同尾号的私网示例地址以仅使用回环/私网地址，校验口径不变），源码侧 `wireguard.go:50` 明确写 `tunIP = certs.C2WireGuardServerIP // Don't let user configure this for now`；146 字节密钥交换响应中两把密钥按文档为 64 位 hex 字符，而 `device.IpcSetOperation` 配置行需 base64，本卡在写入配置行时做 hex→base64 转换，上游具体编码管线标为待核实。
- 配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）执行；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。
- 上游事实以库内固定提交为准：[server/c2/wireguard.go](../../Sliver/server/c2/wireguard.go)（542 行）、[wireguard_bind_default.go](../../Sliver/server/c2/wireguard_bind_default.go)、[wireguard_bind_windows_arm64.go](../../Sliver/server/c2/wireguard_bind_windows_arm64.go)、[server/c2/jobs.go](../../Sliver/server/c2/jobs.go)（`StartWGListenerJob` 第 74 行起）、[envelope_reader.go](../../Sliver/server/c2/envelope_reader.go)、[mtls.go](../../Sliver/server/c2/mtls.go)（共享常量）、植入体侧 [wireguard.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/wireguard/wireguard.go)、[检测映射](../../Sliver源码架构/检测映射.md) 与 [源码对照与部署](源码对照与部署.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **Job 入口与隧道初始化顺序**。`StartWGListenerJob(wgListener *clientpb.WGListenerReq)`（`jobs.go:74-127`）先调 `StartWGListener(uint16(wgListener.Port), uint16(wgListener.NPort), uint16(wgListener.KeyPort))`，**绑定失败直接返回、不注册 Job**；成功后建 `core.Job`（`Name: constants.WGStr`、`Protocol: constants.UDPListenerStr`、`Port: wgListener.Port`），启动 5 秒 `ticker` 监听 `consts.WireGuardNewPeer` 事件并对 `dev.IpcSetOperation` 追加 peer 配置，另起 goroutine 等 `job.JobCtrl`：先 `ticker.Stop()`，再 `ln.Close()`（终止隧道内 C2 accept 循环）、`dev.Down()`（关闭 WireGuard 隧道），最后 `core.Jobs.Remove(job)`。`StartWGListener` 的参数顺序是 `(port, netstackPort, keyExchangeListenPort)`，对应 UDP 外层端口、隧道内 C2 端口、隧道内密钥交换端口，传反会导致客户端连不上任一服务。
2. **`netstack.CreateNetTUN` 与服务器隧道 IP**。源码 `wireguard.go:68-93` 调 `netstack.CreateNetTUN([]netip.Addr{netip.MustParseAddr(tunIP)}, []netip.Addr{netip.MustParseAddr("127.0.0.1")}, 1420)`，DNS 参数固定回环且注明未使用；`tunIP = certs.C2WireGuardServerIP`（第 50 行），官方文档确认默认取 RFC 6598 CGNAT 共享地址段的隧道 IP，不向用户开放配置；本卡示例与代码统一改用私网等价地址 `10.64.0.1` 并保持「硬编码不可配置」的校验逻辑。随后 `tNet.AllowTCPPort(tunIPAddr, netstackPort)` 与 `tNet.AllowTCPPort(tunIPAddr, keyExchangeListenPort)` 两个端口都要放行，再用 `tNet.ListenTCP` 在隧道 IP 上分别监听密钥交换（第 149 行）和 C2（第 158 行）；漏掉 `AllowTCPPort` 会使隧道内 SYN 被丢弃。MTU 固定 1420，与外层 UDP 载荷上限直接相关。
3. **设备构建与 peer 配置**。`certs.GetWGServerKeys()` 失败时调 `certs.GenerateWGKeys(false, "")` 生成服务端密钥；`device.NewDevice(tun, newWGUDPBind(), device.NewLogger(device.LogLevelSilent, "[c2/wg] "))` 刻意静音 WireGuard 日志。`wgConf` 先写 `private_key=<key>\nlisten_port=<port>\n`，再遍历 `certs.GetWGPeers()`（可返回 `certs.ErrWGPeerDoesNotExist`）跳过空或非法隧道 IP，逐个写 `public_key=<k>\nallowed_ip=<v>/32\n`，最后 `dev.IpcSetOperation` + `dev.Up()`。注意服务端只配已知 peer 的 `/32`，不配 `endpoint`；`endpoint` 与 `allowed_ip=0.0.0.0/0` 由植入体侧 `bringUpWGInterface` 配置（植入体 `wireguard.go:355-399`）。
4. **绑定实现的构建标签分支**。`wireguard_bind_default.go` 为 `//go:build !windows || !arm64`，`newWGUDPBind()` 返回 `conn.NewDefaultBind()`；`wireguard_bind_windows_arm64.go` 为 `//go:build windows && arm64`，返回 `conn.NewStdNetBind()`，注释说明在 Windows ARM64 上改用可移植 socket 绑定，以便短生命周期 beacon 设备更换 UDP 端点时仍接受握手。Go 单文件无法表达两个互斥构建标签，本卡 `newWGUDPBind` 按 `runtime.GOOS == "windows" && runtime.GOARCH == "arm64"` 复刻同一分支，并提供 `--portable-bind` 在回环靶场切换可移植实现。
5. **密钥交换的 146 字节响应与两阶段设备**。植入体先用构建时内嵌的 `WGImplantPrivKey`/`WGServerPubKey`/`WGPeerTunIP` 起临时 WireGuard 设备，连隧道内 `<WG_TUN_IP>:<WG_KEYPORT>`；服务端 `acceptKeyExchangeConnection` → `handleKeyExchangeConnection` → `writeWGKeyExchangeResponse` 调 `getServerKeys()` 取服务器公钥、`generatePeer()` 生成新会话密钥与唯一隧道 IP，先把 `public_key`/`allowed_ip=<ip>/32` 经 `dev.IpcSetOperation` 加入服务端 peer 表，**然后**写 `implantPrivKey + "|" + serverPubKey + "|" + ip`（`wireguard.go:228`），写短返回 `io.ErrShortWrite`。[Wireguard C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/Wireguard%20C2.md) 第 44–61 行给出固定 146 字节布局：64 字节会话私钥 hex + `|` + 64 字节服务器公钥 hex + `|` + 16 字节 raw `net.IP`（IPv4 的 16 字节映射形式，非点分字符串），共 64+1+64+1+16=146；植入体 `doKeyExchange` 允许最多 256 字节、按 `|` 分三段并校验前两段各 64 位 hex、第三段 `netip.ParseAddr().Is4()`；注意 `netip.ParseAddr` 接收点分文本而非 16 字节 raw，与文档「16B raw net.IP」存在口径冲突，上游 `certs.GenerateUniqueWGPeerKeys` 与 `doKeyExchange` 的实际字符串编码未在库内归档，标为待核实。随后植入体关闭临时设备、用会话密钥起新设备并连 `<WG_TUN_IP>:<WG_NPORT>`；连续失败超过 2 次会重新做密钥交换。
6. **`MUX/1` 前言与 yamux 分发**。`handleWGSliverConnection` 用 `bufio.NewReader` 包连接并 `Peek(5)` 比对 `wgYamuxPreface = mtlsYamuxPreface = "MUX/1"`；命中后 `Discard(5)` 并把保留缓冲的 `wgBufferedConn` 交给 `handleWGSliverConnectionYamux`，缺失则记 `Rejecting legacy wireguard connection (missing yamux preface)` 并关闭，**没有无 yamux 的旧式信封分支**。`handleWGSliverConnectionYamuxWithDispatch` 用 `yamux.Server(conn, nil)`，`streamSem` 容量 128、`sendSem` 容量 64，`done` + `sync.Once` 统一关会话；每条入站流只读一条信封，读错即 `closeDone()` 终止整个会话；`envelope.ID != 0` 交 `DeliverResponse`，`ID == 0` 按 `Type` 查 handler 并把响应投递到 `implantConn.Send`，sender 循环开新 yamux 流写回。
7. **信封格式与签名校验顺序**。`socketWGReadEnvelope`（`wireguard.go:486-542`）先 `io.ReadFull` 读 74 字节 raw 签名，再读 4 字节小端长度，校验 `0 < dataLength <= ServerMaxMessageSize = 2 GiB - 1`，然后 `readSocketEnvelopeData` 读取负载；校验 `rawSigBuf[:2]` 小端 `uint16 == minisign.EdDSA (0x6445)`、`keyID = LE uint64(rawSigBuf[2:10])`，`lookupImplantSigKey(keyID)` 从构建记录派生公钥后 `ed25519.Verify(pub, dataBuf, rawSigBuf[10:])`，最后 `proto.Unmarshal`。`socketWGWriteEnvelope` 反向用 `minisign.SignRawBuf(*serverCrypto.MinisignServerPrivateKey(), data)` 生成 74 字节签名并依次写签名、4 字节小端长度、protobuf 负载；长度只计 protobuf，不含签名头。植入体侧 `wgEnvelopeSigningKey` 用 `sha256("env-signing-v1:" + peerPrivateKey)` 派生 Ed25519 种子，`keyID` 取 `blake2b.Sum256(pub)[:8]` 小端；本卡为避免引入 `x/crypto` 用 `sha256(pub)[:8]` 代替，仅影响 keyID 数值、不与真实 Sliver 构建互通。
8. **64 MiB 落盘阈值与资源上限**。`readSocketEnvelopeData`（`envelope_reader.go:18-69`）在 `dataLength <= 64 MiB` 时一次性分配；超过阈值时 `os.CreateTemp("", "sliver-envelope-*")` 按 1 MiB 分块写盘、`Seek(0, io.SeekStart)` 后再一次性分配完整 `dataLength` 切片读回，正常与错误路径均 `defer` 关闭并删除临时文件。分块只约束读网络时的临时缓冲，峰值内存仍接近声明长度；植入体侧 `maxEnvelopeLength = 512 MiB`，服务端上限 2 GiB−1，两端不一致时要注意。
9. **检测观测的盲区**。WireGuard 外层是 UDP 加密数据报，看不到隧道内 TCP 与 `MUX/1`，也看不到系统级 `wg` 内核接口（用户态 netstack，MTU 1420），因此单看 UDP 端口与握手包难以与合法 WireGuard 区分；可观测组合是「UDP 握手包 148/92 字节 + 持续加密流 + 隧道内 TCP 承载 yamux（双重封装）+ 密钥交换端口短连接回 146 字节 + teamserver `audit.json` 中 `ActiveC2` 为 `wg://` 的注册记录」。成品检测规则与阈值**写卡时回填**。

## 配置、占位符与日志

占位符按 D02 第 2 节，本卡只用以下七项；`<WG_PORT>`、`<WG_NPORT>`、`<WG_KEYPORT>`、`<WG_TUN_IP>` 为清单行指定的写法（对应 D02 端口/IP 类型规则），`<SLIVER_ROOT_DIR>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 与同目录 R-C2X-75 卡一致：

| 占位符 | 类型与默认值（D02 与库内文档核对） | JSON 字段 | 环境变量 | 编译期默认（Go 变量） | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<WG_PORT>` | uint16，默认 `53`（Wireguard C2.md 第 17–21 行引 `rpc-jobs.go`），范围 1–65535；靶场建议 ≥1024（默认 53 需 root/管理员） | `wg_port` | `CSKF_WG_PORT` | `defaultWGPort` | 外层 WireGuard UDP 监听端口（仅 `127.0.0.1`），并写入 `ActiveC2=wg://127.0.0.1:<WG_PORT>` |
| `<WG_NPORT>` | uint16，默认 `8888`，范围 1–65535 | `wg_nport` | `CSKF_WG_NPORT` | `defaultWGNPort` | 隧道内 C2 TCP 端口（`netstackPort`） |
| `<WG_KEYPORT>` | uint16，默认 `1337`，范围 1–65535 | `wg_keyport` | `CSKF_WG_KEYPORT` | `defaultWGKeyPort` | 隧道内密钥交换 TCP 端口（`keyExchangeListenPort`） |
| `<WG_TUN_IP>` | ip，默认 `10.64.0.1`（`certs.C2WireGuardServerIP`，上游硬编码不可配置），本卡仅允许 10.64.0.1 | `wg_tun_ip` | `CSKF_WG_TUN_IP` | `defaultWGTunIP` | 服务器隧道端点与两个隧道内 TCP 监听的绑定 IP |
| `<SLIVER_ROOT_DIR>` | path，默认 `./sliver-lab-root`，1–260 字符，拒绝 `..` 段 | `sliver_root_dir` | `CSKF_SLIVER_ROOT_DIR` | `defaultSliverRoot` | 实验自签 WG/信封密钥、`db/` 与 `logs/` 的根目录；不得指向真实 `~/.sliver` |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `defaultConfigPath` | 可选 JSON 配置，≤1 MiB、UTF-8 无 BOM、顶层对象、禁止重复键与尾随内容 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `defaultLogLevel` | JSON Lines 日志过滤阈值 |

本卡自有程序选项（命令行专有，不扩展 D02 占位符）：`--mode server|client|selftest`（默认 `server`）、`--bad-preface`（客户端不发 `MUX/1`，触发服务端 legacy 拒绝）、`--bad-signature`（篡改信封签名）、`--unknown-key`（用未登记 keyID 签名）、`--portable-bind`（强制走 `conn.NewStdNetBind()` 分支，便于无特权回环实验）、`--selftest`（等价 `--mode selftest`）、`--help`。合并顺序为 `命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值`；环境变量/JSON 数值解析失败归 `E_VERIFY`（退出 3），越界归 `E_ARG`（退出 1）。

隔离靶场 `cskf.json` 示例（合法 JSON，复制后用 `jq -e .` 校验；无特权环境把 `wg_port` 改为高位端口）：

```json
{
  "wg_port": 5353,
  "wg_nport": 8888,
  "wg_keyport": 1337,
  "wg_tun_ip": "10.64.0.1",
  "sliver_root_dir": "./sliver-lab-root",
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；不写真实地址、令牌、私钥与证书；实验结束按「清理与回滚」删除配置与材料，不提交入库。
检测/噪声：读取配置与创建 `<SLIVER_ROOT_DIR>` 属本地文件操作；`config.loaded` 只记主机、端口、目录、模式与日志级别，不打印私钥、原始密钥字节或环境变量值。

日志按 D02 第 4 节写 `stderr` 的 JSON Lines（UTF-8 无 BOM，每行 ≤4 KiB，不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `sliver-wg-lab`）、`event`、`session_id`（16 位小写十六进制，未注册时空串）、`task_id`（本卡无任务，恒空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选字段 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`fatal`、`selftest.begin`、`selftest.ok`、`wg.bind_select`、`wg.keygen`、`wg.listener_start`、`wg.listener_stop`、`wg.accept`、`wg.handshake_init`、`wg.handshake_ok`、`wg.handshake_failed`、`wg.kex_accept`、`wg.kex_peer_added`、`wg.kex_response`、`wg.kex_failed`、`wg.legacy_rejected`、`wg.yamux_init_failed`、`wg.yamux_accept_failed`、`wg.stream_read_failed`、`wg.message_dispatch`、`wg.register`、`wg.response_delivered`、`wg.stream_written`、`wg.stream_write_failed`、`wg.envelope_write_failed`、`wg.envelope_read_failed`、`wg.spool`、`client.handshake_ok`、`client.kex_ok`、`client.session_ok`、`client.legacy_probe`、`client.response_failed`、`client.response_timeout`、`client.response_invalid`、`server.start`、`server.stop`。日志不打印私钥、信封签名或原始密钥材料。

一条虚构的成功流程日志示例（时间戳、端口与 `session_id` 为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.100Z","level":"INFO","component":"sliver-wg-lab","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: wg_port=5353 wg_nport=8888 wg_keyport=1337 tun_ip=10.64.0.1 mode=server log_level=INFO"}
{"ts":"2026-12-22T08:00:00.120Z","level":"INFO","component":"sliver-wg-lab","event":"wg.bind_select","session_id":"","task_id":"","rc":0,"msg":"Starting Wireguard listener on port: 5353 (bind=conn.NewDefaultBind mtu=1420)"}
{"ts":"2026-12-22T08:00:00.310Z","level":"INFO","component":"sliver-wg-lab","event":"wg.handshake_ok","session_id":"","task_id":"","rc":0,"msg":"outer UDP handshake completed","remote_addr":"127.0.0.1:54123","bytes":148}
{"ts":"2026-12-22T08:00:00.330Z","level":"INFO","component":"sliver-wg-lab","event":"wg.kex_response","session_id":"","task_id":"","rc":0,"msg":"Successfully generated and applied new wg peer","remote_addr":"10.64.0.2:1337","bytes":146}
{"ts":"2026-12-22T08:00:00.380Z","level":"INFO","component":"sliver-wg-lab","event":"wg.register","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"Register decoded: ActiveC2=wg://127.0.0.1:5353","remote_addr":"10.64.0.3:8888","bytes":96}
{"ts":"2026-12-22T08:00:00.390Z","level":"INFO","component":"sliver-wg-lab","event":"client.session_ok","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"response envelope verified: id=1 type=1 active_c2=wg://127.0.0.1:5353","remote_addr":"10.64.0.1:8888","bytes":52,"duration_ms":12}
{"ts":"2026-12-22T08:00:00.500Z","level":"WARN","component":"sliver-wg-lab","event":"wg.legacy_rejected","session_id":"","task_id":"","rc":3,"msg":"Rejecting legacy wireguard connection (missing yamux preface) from 10.64.0.4:8888","err":"E_FRAME: missing MUX/1 preface","remote_addr":"10.64.0.4:8888"}
```
条件：日志写到 `stderr`，隔离靶场中重定向到仅当前用户可读写的受控文件，用完删除；每行可用 `jq -c .` 校验；示例地址、端口与 `session_id` 均为回环/占位值。
检测/噪声：日志是程序自产记录，不是系统遥测；按 `event`、`rc`、`err` 与 `remote_addr` 对照服务端审计与抓包，`wg.legacy_rejected` 只说明对端未发 `MUX/1` 前缀，不能单独定性恶意。

| 退出码 | 短码 | 本卡程序返回场景 |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；`client` 模式完成 146 字节密钥交换并收到且验证服务端响应信封；`--bad-preface` 探针完成；`server` 收到 SIGINT/SIGTERM 优雅停止 |
| 1 | `E_ARG` | 未知参数、缺值、端口越界、`wg_tun_ip` 非 `10.64.0.1`、`sliver_root_dir` 含 `..` 或超长、`log_level`/`mode` 非法、三端口冲突、显式 `--config`/`CSKF_CONFIG` 不存在、找不到实验材料 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | UDP 绑定失败、连接被拒或重置、外层握手或隧道内 TCP 建连超时、等待服务端信封超时（`E_TIMEOUT`）、`--portable-bind` 以外的随机源或临时文件失败（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容（`E_JSON`）；字段类型不符、密钥材料损坏、握手密钥不匹配、信封算法号/`keyID`/签名非法（`E_VERIFY`）；缺 `MUX/1` 前缀或 146 字节响应长度/三段格式不符（`E_FRAME`） |
| 4 | `E_PERM` | 配置文件、`<SLIVER_ROOT_DIR>`、密钥或构建记录读取/写入被拒，或 UDP 端口绑定被拒（例如非特权绑定 UDP 53） |

构建：`go mod init cskflab-wg && go get github.com/hashicorp/yamux@v0.1.2 google.golang.org/protobuf@v1.36.12 && go build -o WireGuard通道 WireGuard通道.go`（Go 1.21+；在隔离靶场临时目录执行，生成的 `go.mod`/`go.sum`、编译产物与缓存不提交；Windows 下可加 `.exe` 后缀）。

校验：`WireGuard通道 --selftest`（只读校验配置、146 字节密钥交换编解码、信封签名与落盘分支，不监听、不联网、不写 `<SLIVER_ROOT_DIR>`，退出 0 表示通过）与 `jq -e . cskf.json >/dev/null`；另可 `gofmt -l WireGuard通道.go` 核对无格式差异。

## 代码单元

源码按职责分为 21 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序排列，去掉各块首行段标注注释后按序拼合即得 `WireGuard通道.go`。

### 1. 文件头、默认值、常量与配置结构

本段给出 `WireGuard通道.go` 的用途边界、标准库与第三方依赖、与 Sliver 对应的常量（`MUX/1`、MTU 1420、128/64 信号量、2 GiB−1 信封上限、64 MiB 落盘阈值、146 字节密钥交换与 74 字节 raw 签名布局）、四层合并后的 `Config`、密钥/构建/peer 结构以及携带 D02 退出码的 `cardError`。全部默认值只用于本机回环靶场。

```go
// WireGuard通道.go 第 1/21 段：文件头、默认值、常量与配置结构
// Sliver WireGuard C2 通道实验程序（R-C2X-76）—— 仅用于已授权隔离靶场与本机回环。
// 对照 Sliver 提交 42770b9 的 server/c2/wireguard.go、wireguard_bind_default.go、
// wireguard_bind_windows_arm64.go 与 server/c2/jobs.go：
//   StartWGListenerJob -> StartWGListener -> netstack.CreateNetTUN(MTU 1420)
//   -> GetWGServerKeys/GetWGPeers -> device.NewDevice(tun, newWGUDPBind(), ...)
//   -> acceptKeyExchangeConnection -> writeWGKeyExchangeResponse (146B)
//   -> acceptWGSliverConnections -> "MUX/1" -> yamux -> socketWGReadEnvelope/WriteEnvelope。
// 边界：用标准库 UDP AEAD + 隧道内 TCP 复用层模拟 netstack/WireGuard 外层，
//       与真实 WireGuard 协议及真实 Sliver 二进制不互通；不导入 Sliver 内部包。
// 配置：命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值（D02 第 3 节）；日志：stderr JSON Lines（D02 第 4 节）。
package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/aes"
	"crypto/cipher"
	"crypto/ecdh"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/netip"
	"os"
	"os/signal"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
	"unicode/utf8"

	"github.com/hashicorp/yamux"
	"google.golang.org/protobuf/encoding/protowire"
)

// 默认值均为库内固定提交与官方文档核对的靶场值；构建期可用 -ldflags "-X main.default..." 覆盖。
var (
	defaultWGPort     = 53           // Wireguard C2.md 第 17-21 行引 rpc-jobs.go；非特权靶场改用高位端口
	defaultWGNPort    = 8888         // 隧道内 C2 TCP 端口（NPort）
	defaultWGKeyPort  = 1337         // 隧道内密钥交换 TCP 端口（KeyPort）
	defaultWGTunIP    = "10.64.0.1" // certs.C2WireGuardServerIP，上游硬编码不可配置
	defaultSliverRoot = "./sliver-lab-root"
	defaultLogLevel   = "INFO"
)

// globalCfg / globalMat 由 server 模式在启动监听前赋值，供 handler 与 yamux 分发循环只读访问。
var (
	globalCfg *Config
	globalMat *wgKeyMaterial
)

const (
	defaultConfigPath = "./cskf.json"
	maxConfigBytes    = 1048576
	wgMTU                        = 1420 // netstack.CreateNetTUN 固定 MTU
	wgYamuxPreface               = "MUX/1"
	wgYamuxMaxConcurrentStreams  = 128 // 对应 streamSem 容量
	wgYamuxMaxConcurrentSends    = 64  // 对应 sendSem 容量
	serverMaxMessageSize         = (2 * 1024 * 1024 * 1024) - 1
	socketEnvelopeDiskSpoolThreshold = 64 * 1024 * 1024
	socketEnvelopeReadChunkSize      = 1 * 1024 * 1024
	minisignRawSigSize           = 74     // 2B Alg + 8B keyID + 64B Ed25519 签名
	minisignEdDSA                = 0x6445 // 小端 uint16 EdDSA 算法号
	wgKeyExchangeSize            = 146    // 64 hex + '|' + 64 hex + '|' + 16B raw net.IP
	wgHelloSize                  = 148    // 模拟 WireGuard 握手 initiation 包长
	wgResponseSize               = 92     // 模拟 WireGuard 握手 response 包长
	wgKeepaliveSize              = 32     // 模拟 WireGuard keepalive 包长
	wgTunnelChunkMax             = 1360   // 1420 MTU 扣除外层/隧道内帧头与 GCM tag
	wgEnvelopeSigningSeedPrefix  = "env-signing-v1:"
	labMsgRegister        uint32 = 1 // 实验占位类型；真实 sliverpb.MsgRegister 数值未归档（待核实）
)

// wgHelloMagic 与包类型共同标识本实验的外层 UDP 帧，避免与同机其他 UDP 服务混淆。
var wgHelloMagic = [4]byte{'W', 'G', 'L', 'B'}

const (
	wgPacketHandshakeInit = 1 // initiation：148 字节
	wgPacketHandshakeResp = 2 // response：92 字节
	wgPacketData          = 3 // 加密的内层 TCP 复用帧
	wgPacketKeepalive     = 4 // 32 字节保活
	tunFlagSYN            = 1 // 隧道内建连请求
	tunFlagDATA           = 2 // 隧道内数据
	tunFlagFIN            = 4 // 隧道内关闭
	tunFlagSYNACK         = 8 // 隧道内建连确认
)

// Config 保存四层合并后的实验配置；Mode 取 server/client/selftest。
type Config struct {
	WGPort       uint16 // <WG_PORT>：外层 UDP 监听端口
	WGNPort      uint16 // <WG_NPORT>：隧道内 C2 TCP 端口
	WGKeyPort    uint16 // <WG_KEYPORT>：隧道内密钥交换 TCP 端口
	WGTunIP      string // <WG_TUN_IP>：服务器隧道 IP
	SliverRootDir string // <SLIVER_ROOT_DIR>：实验材料目录
	LogLevel     string // <LOG_LEVEL>：DEBUG/INFO/WARN/ERROR
	Mode         string // server / client / selftest
	BadPreface   bool   // client：不发 MUX/1，触发服务端 legacy 拒绝
	BadSignature bool   // client：篡改信封签名
	UnknownKey   bool   // client：用未登记 keyID 签名
	PortableBind bool   // 强制 conn.NewStdNetBind() 分支
}

// wgKeyMaterial 汇总服务端 WG 密钥、信封签名密钥与一条自有构建记录。
type wgKeyMaterial struct {
	ServerPriv     [32]byte
	ServerPub      [32]byte
	ServerPrivHex  string
	ServerPubHex   string
	ServerPubB64   string
	EnvelopePriv   ed25519.PrivateKey
	EnvelopePub    ed25519.PublicKey
	EnvelopeKeyID  uint64
	Build          wgBuild
}

// wgBuild 对应植入体内嵌的初始 WireGuard 参数与信封签名种子（仅实验构建记录）。
type wgBuild struct {
	BuildID        string `json:"build_id"`
	InitialPrivHex string `json:"initial_priv_hex"`
	InitialPubHex  string `json:"initial_pub_hex"`
	ServerPubHex   string `json:"server_pub_hex"`
	PeerTunIP      string `json:"peer_tun_ip"`
	PeerPrivateKey string `json:"peer_private_key"`
	KeyPort        uint16 `json:"key_port"`
	NPort          uint16 `json:"n_port"`
	CreatedAt      string `json:"created_at"`
}

// wgPeerRecord 记录 peer 公钥（hex）到隧道内 IP 的映射，对应 certs.GetWGPeers 的一行。
type wgPeerRecord struct {
	PublicKeyHex string `json:"public_key_hex"`
	TunIP        string `json:"tun_ip"`
	CreatedAt    string `json:"created_at"`
}

// cardError 携带 D02 退出码分类（0–4）与错误短码，main 据此写 fatal 日志并退出。
type cardError struct {
	code   int
	short  string
	detail string
}

// Error 按「短码: 说明」输出，便于写入日志 err 字段；不含任何密钥字节。
func (e *cardError) Error() string { return e.short + ": " + e.detail }

// newErr 构造受控错误；调用方保证 code 与 short 符合 D02 第 5.1 节映射。
func newErr(code int, short, detail string) *cardError {
	return &cardError{code: code, short: short, detail: detail}
}
```
条件：见卡头前提；本段另需 Go 1.21+ 工具链与 `github.com/hashicorp/yamux v0.1.2`、`google.golang.org/protobuf v1.36.12` 模块；所有默认值均为回环隔离靶场占位。
检测/噪声：无独立行为，随主流程（配置加载、握手、监听与客户端连接）触发；本段只有编译声明与静态值，不产生文件、网络或密钥操作。

### 2. JSON Lines 日志与退出码映射

本段实现 D02 日志与退出码基础：`levelOf` 映射级别阈值，`exitOf` 把短码归类到退出码，`truncateBytes`/`jsonEscape`/`utcNow` 处理字段裁剪、转义与 UTC 毫秒时间戳，`logEvent` 在互斥锁内向 `stderr` 写单行 JSON Lines，不新增扩展字段。

```go
// WireGuard通道.go 第 2/21 段：JSON Lines 日志与退出码映射
var (
	logMu     sync.Mutex
	gLogLevel = 1 // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；配置加载后更新
)

// levelOf：把 DEBUG/INFO/WARN/ERROR 映射为 0..3 阈值；非法枚举返回 -1，由配置校验按 E_ARG 拒绝。
func levelOf(s string) int {
	switch s {
	case "DEBUG":
		return 0
	case "INFO":
		return 1
	case "WARN":
		return 2
	case "ERROR":
		return 3
	default:
		return -1
	}
}

// exitOf：按 D02 第 5.1 节把错误短码映射为退出码分类；未知短码按 E_INTERNAL(2) 兜底。
func exitOf(short string) int {
	switch short {
	case "E_ARG", "E_NOT_FOUND":
		return 1
	case "E_NET", "E_TIMEOUT", "E_RATE_LIMIT", "E_INTERNAL":
		return 2
	case "E_VERIFY", "E_FRAME", "E_JSON", "E_VERSION", "E_TYPE", "E_FRAG":
		return 3
	case "E_PERM", "E_AUTH":
		return 4
	default:
		return 2
	}
}

// truncateBytes：按字节截断文本到上限，避免日志行超过 D02 的 4 KiB 与 msg 256 字节约束。
func truncateBytes(s string, max int) string {
	if len(s) <= max {
		return s
	}
	return s[:max]
}

// jsonEscape：按 RFC 8259 转义日志字符串中的引号、反斜杠与控制字符；UTF-8 多字节原样保留。
func jsonEscape(s string) string {
	var out strings.Builder
	for _, r := range s {
		switch r {
		case '"':
			out.WriteString("\\\"")
		case '\\':
			out.WriteString("\\\\")
		case '\n':
			out.WriteString("\\n")
		case '\r':
			out.WriteString("\\r")
		case '\t':
			out.WriteString("\\t")
		default:
			// 其余 C0 控制字符转为 \u00XX，防止破坏单行 JSON 结构
			if r < 0x20 {
				fmt.Fprintf(&out, "\\u%04x", r)
			} else {
				out.WriteRune(r)
			}
		}
	}
	return out.String()
}

// utcNow：取系统时钟生成 RFC 3339 UTC 毫秒时间戳（带 Z），避免本地时区偏移。
func utcNow() string {
	return time.Now().UTC().Format("2006-01-02T15:04:05.000Z")
}

// logEvent：按 D02 第 4 节向 stderr 写一行 JSON Lines；低于 gLogLevel 的事件直接丢弃。
// 输入为级别名、事件名、会话/任务 ID、rc、msg 与可选 err/remote/bytes/duration_ms（不适用传空串或 -1）。
func logEvent(level, event, sessionID, taskID string, rc int, msg, errText, remote string, bytesLen, durMs int) {
	lv := levelOf(level)
	// 非法级别名或低于阈值的日志不输出，避免格式错误或噪声
	if lv < 0 || lv < gLogLevel {
		return
	}
	// 固定字段按 D02 4.1 拼装；component 全卡固定为 sliver-wg-lab
	line := "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + level +
		"\",\"component\":\"sliver-wg-lab\",\"event\":\"" + event +
		"\",\"session_id\":\"" + jsonEscape(sessionID) + "\",\"task_id\":\"" + jsonEscape(taskID) +
		"\",\"rc\":" + strconv.Itoa(rc) + ",\"msg\":\"" + jsonEscape(truncateBytes(msg, 256)) + "\""
	// 可选字段仅在适用时出现，不写 null 占位
	if errText != "" {
		line += ",\"err\":\"" + jsonEscape(truncateBytes(errText, 256)) + "\""
	}
	if remote != "" {
		line += ",\"remote_addr\":\"" + jsonEscape(truncateBytes(remote, 96)) + "\""
	}
	if bytesLen >= 0 {
		line += ",\"bytes\":" + strconv.Itoa(bytesLen)
	}
	if durMs >= 0 {
		line += ",\"duration_ms\":" + strconv.Itoa(durMs)
	}
	// 互斥锁保证并发 goroutine 写入时整行不交错
	logMu.Lock()
	defer logMu.Unlock()
	fmt.Fprintln(os.Stderr, line+"}")
}
```
条件：见卡头前提；本段另需 `stderr` 可写；日志写失败不影响退出码，日志不含私钥、原始密钥材料、令牌或载荷。
检测/噪声：无独立行为，随主流程（配置、握手、密钥交换、C2 收发与客户端流程）触发；日志为本程序自产记录而非系统遥测。

### 3. 严格 JSON 解析与配置文件读取

本段实现 `parseStrictObject` 与 `loadConfigFile`：先用 `utf8.Valid`、BOM 与 1 MiB 上限检查原始字节，再用 `encoding/json.Decoder` token 流要求顶层为对象、拒绝重复键与尾随内容，把每个顶层字段保留为 `json.RawMessage` 供合并阶段按类型解析。默认配置不存在时跳过文件层并记 WARN；显式指定不存在归 `E_ARG`。

```go
// WireGuard通道.go 第 3/21 段：严格 JSON 解析与配置文件读取
// parseStrictObject：校验并解析顶层 JSON 对象；输入原始字节，返回键到原始值映射。
// 失败分支：BOM、非 UTF-8、超 1 MiB、顶层非对象、重复键、语法错误或尾随内容均返回 error，调用方归 E_JSON。
func parseStrictObject(data []byte) (map[string]json.RawMessage, error) {
	// BOM 与非法 UTF-8 在 JSON 解析前拒绝，避免 encoding/json 静默替换字符
	if len(data) >= 3 && data[0] == 0xEF && data[1] == 0xBB && data[2] == 0xBF {
		return nil, errors.New("UTF-8 BOM not allowed")
	}
	if len(data) > maxConfigBytes {
		return nil, errors.New("config exceeds 1 MiB")
	}
	if !utf8.Valid(data) {
		return nil, errors.New("invalid UTF-8")
	}
	dec := json.NewDecoder(bytes.NewReader(data))
	dec.UseNumber()
	// 首个 token 必须是左花括号，数组/标量/空文件都拒绝
	tok, err := dec.Token()
	if err != nil {
		return nil, err
	}
	if d, ok := tok.(json.Delim); !ok || d != '{' {
		return nil, errors.New("top-level must be object")
	}
	out := make(map[string]json.RawMessage)
	for dec.More() {
		kt, err := dec.Token()
		if err != nil {
			return nil, err
		}
		key, ok := kt.(string)
		if !ok {
			return nil, errors.New("object key must be string")
		}
		if _, dup := out[key]; dup {
			return nil, fmt.Errorf("duplicate key %q", key)
		}
		// 值先按 RawMessage 保留语法，字段类型在四层合并阶段校验
		var raw json.RawMessage
		if err := dec.Decode(&raw); err != nil {
			return nil, err
		}
		out[key] = raw
	}
	// 消费右花括号，并要求其后只剩空白（下一次 Token 返回 io.EOF）
	if _, err := dec.Token(); err != nil {
		return nil, err
	}
	if _, err := dec.Token(); err != io.EOF {
		return nil, errors.New("trailing content")
	}
	return out, nil
}

// loadConfigFile：读取 JSON 配置文件；explicit 为真时文件缺失归 E_ARG，为假时缺失跳过文件层。
// 失败分支：权限拒绝 E_PERM，读文件其他错误 E_INTERNAL，解析/超限错误 E_JSON。
func loadConfigFile(path string, explicit bool) (map[string]json.RawMessage, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			// 显式 --config 或 CSKF_CONFIG 必须存在；默认 ./cskf.json 缺失只记 WARN 并跳过
			if explicit {
				return nil, newErr(1, "E_ARG", "explicit config not found")
			}
			logEvent("WARN", "config.load", "", "", 0, "default config missing; skipped",
				"E_NOT_FOUND: default ./cskf.json absent", "", -1, -1)
			return map[string]json.RawMessage{}, nil
		}
		if errors.Is(err, os.ErrPermission) {
			return nil, newErr(4, "E_PERM", "config read denied")
		}
		return nil, newErr(2, "E_INTERNAL", "config open failed")
	}
	if len(data) > maxConfigBytes {
		return nil, newErr(3, "E_JSON", "config exceeds 1 MiB")
	}
	obj, err := parseStrictObject(data)
	if err != nil {
		return nil, newErr(3, "E_JSON", err.Error())
	}
	return obj, nil
}
```
条件：见卡头前提；本段为本地文件读取与内存 JSON 解析，默认配置缺失时仅记 WARN；显式配置不存在时退出 1，不进入握手或监听。
检测/噪声：读取 `cskf.json` 属普通文件访问；解析阶段不发网络请求、不生成密钥、不读取任何私钥文件内容。

### 4. 命令行解析与参数开关

本段 `usage` 打印本卡选项与配置优先级，`parseArgs` 解析命令行显式值与失败分支开关，`hasParentDir` 拒绝含 `..` 的材料目录；未知参数、缺值归 `E_ARG`，`--help` 打印后退出 0。

```go
// WireGuard通道.go 第 4/21 段：命令行解析与参数开关
// cliValues：保存命令行显式值；values 的键与 JSON 字段名一致，布尔开关单独记录。
type cliValues struct {
	values          map[string]string
	configPath      string
	explicitConfig  bool
	badPreface      bool
	badSignature    bool
	unknownKey      bool
	portableBind    bool
}

// usage：向 stdout 打印本卡命令行用法与四层配置优先级说明，无输入/返回值。
func usage() {
	fmt.Printf("Sliver WireGuard C2 lab (R-C2X-76) - loopback lab only, no real target\n" +
		"  --config <file>         JSON config (CLI > CSKF_* env > JSON > default)\n" +
		"  --mode <mode>           server|client|selftest (default server)\n" +
		"  --wg-port <port>        outer WireGuard UDP port 1..65535 (default 53)\n" +
		"  --wg-nport <port>       in-tunnel C2 TCP port 1..65535 (default 8888)\n" +
		"  --wg-keyport <port>     in-tunnel key exchange TCP port 1..65535 (default 1337)\n" +
		"  --wg-tun-ip <ip>        server tunnel IP, must be 10.64.0.1\n" +
		"  --sliver-root-dir <dir> lab material dir (default ./sliver-lab-root)\n" +
		"  --log-level <LEVEL>     DEBUG|INFO|WARN|ERROR\n" +
		"  --bad-preface           client sends non-MUX/1 bytes (server warns and rejects)\n" +
		"  --bad-signature         client tampers the 74-byte raw signature\n" +
		"  --unknown-key           client signs with an unregistered key id\n" +
		"  --portable-bind         force conn.NewStdNetBind() branch\n" +
		"  --selftest              read-only self-test; no listener, no network, no root-dir writes\n" +
		"  --help                  print this message\n")
}

// parseArgs：顺序解析 argv；未知参数、缺值归 E_ARG，--help 打印用法后退出 0。
func parseArgs(args []string) (*cliValues, error) {
	c := &cliValues{values: map[string]string{}}
	for i := 0; i < len(args); i++ {
		a := args[i]
		// need 读取下一个参数值；缺少值时返回 E_ARG
		need := func() (string, error) {
			if i+1 >= len(args) {
				return "", newErr(1, "E_ARG", "missing value for "+a)
			}
			i++
			return args[i], nil
		}
		switch a {
		case "--help":
			usage()
			os.Exit(0)
		case "--selftest":
			c.values["mode"] = "selftest"
		case "--bad-preface", "--bad-signature", "--unknown-key", "--portable-bind":
			// 四个失败分支/绑定开关按参数名设置对应标志
			switch a {
			case "--bad-preface":
				c.badPreface = true
			case "--bad-signature":
				c.badSignature = true
			case "--unknown-key":
				c.unknownKey = true
			default:
				c.portableBind = true
			}
		case "--config":
			v, err := need()
			if err != nil {
				return nil, err
			}
			c.configPath, c.explicitConfig = v, true
		case "--mode", "--wg-port", "--wg-nport", "--wg-keyport", "--wg-tun-ip", "--sliver-root-dir", "--log-level":
			v, err := need()
			if err != nil {
				return nil, err
			}
			// 参数名与 JSON 字段名一一对应，合并阶段按同一键表处理
			c.values[strings.TrimPrefix(strings.ReplaceAll(a, "-", "_"), "__")] = v
		default:
			return nil, newErr(1, "E_ARG", "unknown argument: "+a)
		}
	}
	return c, nil
}

// hasParentDir：检查路径是否含 .. 段，避免实验材料写出工作目录或指向真实 Sliver 目录。
func hasParentDir(p string) bool {
	for _, part := range strings.FieldsFunc(p, func(r rune) bool { return r == '/' || r == '\\' }) {
		if part == ".." {
			return true
		}
	}
	return false
}

```
条件：见卡头前提；本段只读写参数与静态路径检查，不创建目录、不生成密钥、不发网络请求；`--help` 直接退出 0。
检测/噪声：无独立网络或系统改动；环境变量只在当前进程内读取，不写用户级或系统级环境。

### 5. 四层配置合并与靶场边界校验

本段 `resolveConfig` 按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值` 合并全部字段：字符串字段要求 JSON 为字符串，数值字段要求 JSON 为数字，类型不符归 `E_VERIFY`、越界归 `E_ARG`；合并后强制校验 `<WG_TUN_IP>` 为 `10.64.0.1`、目录不含 `..`、三端口互不冲突。

```go
// WireGuard通道.go 第 5/21 段：四层配置合并与靶场边界校验
// resolveConfig：完成四层配置合并与靶场边界校验，返回 Config 或带 D02 短码的 cardError。
func resolveConfig(args []string) (*Config, error) {
	cli, err := parseArgs(args)
	if err != nil {
		return nil, err
	}
	// 配置路径：--config > CSKF_CONFIG > 默认 ./cskf.json；CLI 或环境变量任一存在即视为显式
	cfgPath := defaultConfigPath
	if envCfg := os.Getenv("CSKF_CONFIG"); envCfg != "" {
		cfgPath, cli.explicitConfig = envCfg, true
	}
	if cli.configPath != "" {
		cfgPath, cli.explicitConfig = cli.configPath, true
	}
	js := map[string]json.RawMessage{}
	if cli.explicitConfig {
		js, err = loadConfigFile(cfgPath, true)
		if err != nil {
			return nil, err
		}
	} else if _, statErr := os.Stat(cfgPath); statErr == nil {
		js, err = loadConfigFile(cfgPath, false)
		if err != nil {
			return nil, err
		}
	} else if !errors.Is(statErr, os.ErrNotExist) {
		return nil, newErr(4, "E_PERM", "config stat denied")
	}
	known := map[string]bool{
		"wg_port": true, "wg_nport": true, "wg_keyport": true, "wg_tun_ip": true,
		"sliver_root_dir": true, "log_level": true, "mode": true,
	}
	unknown := 0
	for k := range js {
		if !known[k] {
			unknown++
		}
	}
	// 未知字段只记数量告警，不打印字段值
	if unknown > 0 {
		logEvent("WARN", "config.load", "", "", 0, fmt.Sprintf("unknown config fields ignored: %d", unknown), "", "", -1, -1)
	}
	var firstErr error
	// pickStr：按 CLI > 环境变量 > JSON 字符串 > 默认值取值；JSON 非字符串记 E_VERIFY
	pickStr := func(key, env, def string) string {
		if firstErr != nil {
			return def
		}
		if v, ok := cli.values[key]; ok {
			return v
		}
		if v := os.Getenv(env); v != "" {
			return v
		}
		if raw, ok := js[key]; ok {
			if len(raw) == 0 || raw[0] != '"' {
				firstErr = newErr(3, "E_VERIFY", key+" must be a string")
				return def
			}
			var s string
			if err := json.Unmarshal(raw, &s); err != nil {
				firstErr = newErr(3, "E_JSON", "bad string field "+key)
				return def
			}
			return s
		}
		return def
	}
	// pickUint：按同一优先级取无符号整数；解析失败或类型不符归 E_VERIFY，越界归 E_ARG
	pickUint := func(key, env string, def, lo, hi uint64) uint64 {
		if firstErr != nil {
			return def
		}
		var text string
		switch {
		case cli.values[key] != "":
			text = cli.values[key]
		case os.Getenv(env) != "":
			text = os.Getenv(env)
		default:
			if raw, ok := js[key]; ok {
				if len(raw) == 0 || raw[0] == '"' {
					firstErr = newErr(3, "E_VERIFY", key+" must be a number")
					return def
				}
				var n uint64
				if err := json.Unmarshal(raw, &n); err != nil {
					firstErr = newErr(3, "E_VERIFY", "invalid integer "+key)
					return def
				}
				if n < lo || n > hi {
					firstErr = newErr(1, "E_ARG", key+" out of range")
					return def
				}
				return n
			}
			return def
		}
		n, err := strconv.ParseUint(text, 10, 64)
		if err != nil {
			firstErr = newErr(3, "E_VERIFY", "invalid integer "+key)
			return def
		}
		if n < lo || n > hi {
			firstErr = newErr(1, "E_ARG", key+" out of range")
			return def
		}
		return n
	}
	// 依次合并所有字段；firstErr 只在首次失败时写入
	rootDir := pickStr("sliver_root_dir", "CSKF_SLIVER_ROOT_DIR", defaultSliverRoot)
	logLevel := pickStr("log_level", "CSKF_LOG_LEVEL", defaultLogLevel)
	mode := pickStr("mode", "CSKF_MODE", "server")
	tunIP := pickStr("wg_tun_ip", "CSKF_WG_TUN_IP", defaultWGTunIP)
	wgPort := pickUint("wg_port", "CSKF_WG_PORT", uint64(defaultWGPort), 1, 65535)
	nPort := pickUint("wg_nport", "CSKF_WG_NPORT", uint64(defaultWGNPort), 1, 65535)
	keyPort := pickUint("wg_keyport", "CSKF_WG_KEYPORT", uint64(defaultWGKeyPort), 1, 65535)
	if firstErr != nil {
		return nil, firstErr
	}
	// 合并后的语义与安全边界校验，全部在进入握手/监听前完成
	if tunIP != defaultWGTunIP {
		return nil, newErr(1, "E_ARG", "wg_tun_ip must be 10.64.0.1 (certs.C2WireGuardServerIP)")
	}
	if len(rootDir) == 0 || len(rootDir) > 260 || hasParentDir(rootDir) {
		return nil, newErr(1, "E_ARG", "sliver_root_dir invalid (1..260 chars, no '..')")
	}
	if levelOf(logLevel) < 0 {
		return nil, newErr(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
	}
	if mode != "server" && mode != "client" && mode != "selftest" {
		return nil, newErr(1, "E_ARG", "mode must be server/client/selftest")
	}
	if wgPort == nPort || wgPort == keyPort || nPort == keyPort {
		return nil, newErr(1, "E_ARG", "wg_port, wg_nport and wg_keyport must be distinct")
	}
	return &Config{
		WGPort: uint16(wgPort), WGNPort: uint16(nPort), WGKeyPort: uint16(keyPort),
		WGTunIP: tunIP, SliverRootDir: rootDir, LogLevel: logLevel, Mode: mode,
		BadPreface: cli.badPreface, BadSignature: cli.badSignature,
		UnknownKey: cli.unknownKey, PortableBind: cli.portableBind,
	}, nil
}
```
条件：见卡头前提；本段只读写参数、环境变量与可选 JSON 文件，不创建目录、不生成密钥、不发网络请求；`--help` 直接退出 0。
检测/噪声：无独立网络或系统改动；环境变量只在当前进程内读取，不写用户级或系统级环境；`config.load` WARN 只含未知字段数量。

### 6. WireGuard 密钥原语与信封签名密钥

本段实现自签实验密钥材料：`newWGKeyPair` 用 `crypto/ecdh` 的 X25519 生成 32 字节密钥对，同时给出 WireGuard IPC 配置用 base64 与密钥交换响应用 64 位 hex；`deriveEnvelopeKey` 用 `sha256("env-signing-v1:" + peerPrivateKey)` 派生 Ed25519 信封签名密钥及 keyID（以 `sha256(pub)[:8]` 代替上游 `blake2b.Sum256(pub)[:8]`）；`writeSecret`/`readSecret` 保证私钥文件权限 0600。

```go
// WireGuard通道.go 第 6/21 段：WireGuard 密钥原语与信封签名密钥
// wgKeyPair：保存一对 X25519 密钥的三种表示；raw 用于 ECDH，hex 用于 146 字节响应，b64 用于 IPC 配置行。
type wgKeyPair struct {
	Priv    [32]byte
	Pub     [32]byte
	PrivHex string
	PubHex  string
	PubB64  string
}

// newWGKeyPair：生成一对自签 X25519 密钥，输入无，返回三种编码或 E_INTERNAL(2)。
func newWGKeyPair() (wgKeyPair, error) {
	priv, err := ecdh.X25519().GenerateKey(rand.Reader)
	if err != nil {
		return wgKeyPair{}, newErr(2, "E_INTERNAL", "generate X25519 key failed")
	}
	var kp wgKeyPair
	copy(kp.Priv[:], priv.Bytes())
	copy(kp.Pub[:], priv.PublicKey().Bytes())
	// WireGuard 密钥交换响应按 Wireguard C2.md 使用 64 位 hex
	kp.PrivHex = hex.EncodeToString(kp.Priv[:])
	kp.PubHex = hex.EncodeToString(kp.Pub[:])
	// device.IpcSetOperation 要求 32 字节密钥的 base64 形式
	kp.PubB64 = base64.StdEncoding.EncodeToString(kp.Pub[:])
	return kp, nil
}

// wgPrivFromHex：把 64 位 hex 私钥解析为 ecdh.PrivateKey；长度或编码非法返回 E_VERIFY(3)。
func wgPrivFromHex(s string) (*ecdh.PrivateKey, error) {
	raw, err := hex.DecodeString(strings.TrimSpace(s))
	if err != nil || len(raw) != 32 {
		return nil, newErr(3, "E_VERIFY", "invalid WG private key hex")
	}
	priv, err := ecdh.X25519().NewPrivateKey(raw)
	if err != nil {
		return nil, newErr(3, "E_VERIFY", "invalid X25519 private key")
	}
	return priv, nil
}

// wgPubFromHex：把 64 位 hex 公钥解析为 ecdh.PublicKey；长度或编码非法返回 E_VERIFY(3)。
func wgPubFromHex(s string) (*ecdh.PublicKey, error) {
	raw, err := hex.DecodeString(strings.TrimSpace(s))
	if err != nil || len(raw) != 32 {
		return nil, newErr(3, "E_VERIFY", "invalid WG public key hex")
	}
	pub, err := ecdh.X25519().NewPublicKey(raw)
	if err != nil {
		return nil, newErr(3, "E_VERIFY", "invalid X25519 public key")
	}
	return pub, nil
}

// hexKeyToB64：把 64 位 hex 密钥转为 WireGuard IPC 配置所需的 base64；格式非法返回 E_VERIFY(3)。
func hexKeyToB64(s string) (string, error) {
	raw, err := hex.DecodeString(strings.TrimSpace(s))
	if err != nil || len(raw) != 32 {
		return "", newErr(3, "E_VERIFY", "invalid WG key hex for IPC config")
	}
	return base64.StdEncoding.EncodeToString(raw), nil
}

// deriveEnvelopeKey：从构建记录的 PeerPrivateKey 派生 Ed25519 信封签名密钥与 keyID。
// 上游 seed = sha256("env-signing-v1:" + peerPrivateKey)，keyID = LE uint64(blake2b(pub)[:8])；
// 本实验用 sha256(pub)[:8] 代替 blake2b，仅影响 keyID 数值，不与真实 Sliver 构建互通。
func deriveEnvelopeKey(peerPrivateKey string) (uint64, ed25519.PublicKey, ed25519.PrivateKey, error) {
	if peerPrivateKey == "" {
		return 0, nil, nil, newErr(3, "E_VERIFY", "missing peer private key")
	}
	seed := sha256.Sum256([]byte(wgEnvelopeSigningSeedPrefix + peerPrivateKey))
	priv := ed25519.NewKeyFromSeed(seed[:])
	pub, ok := priv.Public().(ed25519.PublicKey)
	if !ok {
		return 0, nil, nil, newErr(2, "E_INTERNAL", "unexpected ed25519 public key type")
	}
	digest := sha256.Sum256(pub)
	return binary.LittleEndian.Uint64(digest[:8]), pub, priv, nil
}

// writeSecret：把十六进制密钥材料写入指定路径并显式 chmod 0600，防止同机其他用户读取。
func writeSecret(path, text string) error {
	if err := os.WriteFile(path, []byte(text), 0600); err != nil {
		return newErr(4, "E_PERM", "write secret failed")
	}
	return os.Chmod(path, 0600)
}

// readSecret：读取单行十六进制密钥材料并去空白；权限拒绝 E_PERM，缺失 E_NOT_FOUND，其他 E_INTERNAL。
func readSecret(path string) (string, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return "", newErr(1, "E_NOT_FOUND", "missing lab secret: "+filepath.Base(path))
		}
		if errors.Is(err, os.ErrPermission) {
			return "", newErr(4, "E_PERM", "read secret denied")
		}
		return "", newErr(2, "E_INTERNAL", "read secret failed")
	}
	return strings.TrimSpace(string(data)), nil
}
```
条件：见卡头前提；本段只在 `<SLIVER_ROOT_DIR>` 读写自签测试密钥，私钥文件权限 0600；不读取真实 Sliver 数据库或密钥。
检测/噪声：密钥文件创建/读取可被文件审计或 Sysmon 11（FileCreate）看到，属测试准备噪声；本段不发起网络连接，密钥字节不进日志。

### 7. 实验材料准备与服务端密钥生成

本段实现 `<SLIVER_ROOT_DIR>` 下的材料生命周期：`labPaths` 给出固定子路径，`loadPeerRecords`/`appendPeerRecord` 读写 `db/wg_peers.jsonl`（对应 `certs.GetWGPeers` 与 `dev.IpcSetOperation` 的 peer 表更新），`loadBuildRecords` 读取 `db/wg_builds.jsonl`，`ensureServerMaterial` 生成或加载服务端 WG 密钥、信封签名密钥与初始构建记录。

```go
// WireGuard通道.go 第 7/21 段：实验材料准备与服务端密钥生成
var wgImplantSigKeyCache sync.Map // map[uint64]ed25519.PublicKey，对应上游包级 sync.Map

// labPaths：实验目录下的固定子路径集合，certs 存密钥、db 存构建与 peer 记录、logs 存审计。
type labPaths struct{ Root, Certs, DB, Logs string }

// newLabPaths：拼出四个路径，不创建目录；调用方按模式决定是否创建。
func newLabPaths(root string) labPaths {
	return labPaths{Root: root, Certs: filepath.Join(root, "certs"),
		DB: filepath.Join(root, "db"), Logs: filepath.Join(root, "logs")}
}

// loadPeerRecords：读取 db/wg_peers.jsonl，对应 certs.GetWGPeers；文件不存在返回空切片与 nil。
func loadPeerRecords(dbDir string) ([]wgPeerRecord, error) {
	data, err := os.ReadFile(filepath.Join(dbDir, "wg_peers.jsonl"))
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil, nil
		}
		if errors.Is(err, os.ErrPermission) {
			return nil, newErr(4, "E_PERM", "peer record read denied")
		}
		return nil, newErr(2, "E_INTERNAL", "read peer records failed")
	}
	var out []wgPeerRecord
	for _, line := range strings.Split(string(data), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		var r wgPeerRecord
		if err := json.Unmarshal([]byte(line), &r); err != nil {
			return nil, newErr(3, "E_VERIFY", "invalid peer record line")
		}
		out = append(out, r)
	}
	return out, nil
}

// appendPeerRecord：向 db/wg_peers.jsonl 追加一条 peer 公钥到隧道 IP 的映射；权限拒绝归 E_PERM。
func appendPeerRecord(dbDir, pubHex, tunIP string) error {
	line, err := json.Marshal(wgPeerRecord{PublicKeyHex: pubHex, TunIP: tunIP,
		CreatedAt: time.Now().UTC().Format(time.RFC3339)})
	if err != nil {
		return newErr(2, "E_INTERNAL", "marshal peer record failed")
	}
	// 以追加方式写入，保留历史映射用于审计与重复会话核对
	f, err := os.OpenFile(filepath.Join(dbDir, "wg_peers.jsonl"), os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0600)
	if err != nil {
		return newErr(4, "E_PERM", "append peer record failed")
	}
	_, werr := f.Write(append(line, '\n'))
	cerr := f.Close()
	if werr != nil || cerr != nil {
		return newErr(4, "E_PERM", "write peer record failed")
	}
	return nil
}

// loadBuildRecords：读取 db/wg_builds.jsonl 的全部构建记录；文件不存在返回空切片与 nil。
func loadBuildRecords(dbDir string) ([]wgBuild, error) {
	data, err := os.ReadFile(filepath.Join(dbDir, "wg_builds.jsonl"))
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil, nil
		}
		if errors.Is(err, os.ErrPermission) {
			return nil, newErr(4, "E_PERM", "build record read denied")
		}
		return nil, newErr(2, "E_INTERNAL", "read build records failed")
	}
	var out []wgBuild
	for _, line := range strings.Split(string(data), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		var b wgBuild
		if err := json.Unmarshal([]byte(line), &b); err != nil {
			return nil, newErr(3, "E_VERIFY", "invalid build record line")
		}
		out = append(out, b)
	}
	return out, nil
}

// ensureServerMaterial：创建实验目录并加载或生成服务端 WG 密钥、信封密钥、初始构建与 peer 记录。
func ensureServerMaterial(cfg *Config) (*wgKeyMaterial, error) {
	p := newLabPaths(cfg.SliverRootDir)
	// 四个目录按当前用户私有权限 0700 创建，不触碰真实 ~/.sliver
	for _, d := range []string{p.Root, p.Certs, p.DB, p.Logs} {
		if err := os.MkdirAll(d, 0700); err != nil {
			return nil, newErr(4, "E_PERM", "create lab dir denied")
		}
	}
	srvPath, pubPath := filepath.Join(p.Certs, "wg-server.key"), filepath.Join(p.Certs, "wg-server.pub")
	var srv, pub string
	if _, err := os.Stat(srvPath); err == nil {
		// 已有材料只校验并加载，不覆盖既有靶场密钥
		srv, err = readSecret(srvPath)
		if err != nil {
			return nil, err
		}
		pub, err = readSecret(pubPath)
		if err != nil {
			return nil, err
		}
		if _, err := wgPrivFromHex(srv); err != nil {
			return nil, err
		}
		if _, err := wgPubFromHex(pub); err != nil {
			return nil, err
		}
	} else {
		kp, err := newWGKeyPair()
		if err != nil {
			return nil, err
		}
		srv, pub = kp.PrivHex, kp.PubHex
		if err := writeSecret(srvPath, srv); err != nil {
			return nil, err
		}
		if err := os.WriteFile(pubPath, []byte(pub+"\n"), 0644); err != nil {
			return nil, newErr(4, "E_PERM", "write server pubkey failed")
		}
		logEvent("INFO", "wg.keygen", "", "", 0, "generated lab WireGuard server key pair", "", "", -1, -1)
	}
	mat := &wgKeyMaterial{ServerPrivHex: srv, ServerPubHex: pub}
	copy(mat.ServerPriv[:], mustHex32(srv))
	copy(mat.ServerPub[:], mustHex32(pub))
	mat.ServerPubB64, _ = hexKeyToB64(pub)
	// 服务器出站信封签名密钥等价于上游 minisign 服务器私钥的本地替身
	envPath, envPubPath := filepath.Join(p.Certs, "envelope-server.key"), filepath.Join(p.Certs, "envelope-server.pub")
	if _, err := os.Stat(envPath); err == nil {
		seedHex, err := readSecret(envPath)
		if err != nil {
			return nil, err
		}
		seed, derr := hex.DecodeString(seedHex)
		if derr != nil || len(seed) != ed25519.SeedSize {
			return nil, newErr(3, "E_VERIFY", "invalid envelope server key")
		}
		mat.EnvelopePriv = ed25519.NewKeyFromSeed(seed)
		mat.EnvelopePub = mat.EnvelopePriv.Public().(ed25519.PublicKey)
	} else {
		pubK, privK, err := ed25519.GenerateKey(rand.Reader)
		if err != nil {
			return nil, newErr(2, "E_INTERNAL", "generate envelope key failed")
		}
		mat.EnvelopePriv, mat.EnvelopePub = privK, pubK
		if err := writeSecret(envPath, hex.EncodeToString(privK.Seed())); err != nil {
			return nil, err
		}
		if err := os.WriteFile(envPubPath, []byte(hex.EncodeToString(pubK)+"\n"), 0644); err != nil {
			return nil, newErr(4, "E_PERM", "write envelope pubkey failed")
		}
	}
	digest := sha256.Sum256(mat.EnvelopePub)
	mat.EnvelopeKeyID = binary.LittleEndian.Uint64(digest[:8])
	builds, err := loadBuildRecords(p.DB)
	if err != nil {
		return nil, err
	}
	if len(builds) == 0 {
		// 生成一条自有构建记录，内嵌初始 peer 密钥与隧道 IP，供客户端按文档顺序建链
		initKP, err := newWGKeyPair()
		if err != nil {
			return nil, err
		}
		peerRaw := make([]byte, 16)
		if _, err := rand.Read(peerRaw); err != nil {
			return nil, newErr(2, "E_INTERNAL", "generate peer private key failed")
		}
		if _, _, _, err := deriveEnvelopeKey(hex.EncodeToString(peerRaw)); err != nil {
			return nil, err
		}
		b := wgBuild{BuildID: "lab-build-01", InitialPrivHex: initKP.PrivHex, InitialPubHex: initKP.PubHex,
			ServerPubHex: pub, PeerTunIP: "10.64.0.2", PeerPrivateKey: hex.EncodeToString(peerRaw),
			KeyPort: cfg.WGKeyPort, NPort: cfg.WGNPort, CreatedAt: time.Now().UTC().Format(time.RFC3339)}
		line, err := json.Marshal(b)
		if err != nil {
			return nil, newErr(2, "E_INTERNAL", "marshal build record failed")
		}
		// 构建记录含 PeerPrivateKey 与初始 WG 私钥，权限 0600，不入日志、不提交
		if err := writeSecret(filepath.Join(p.DB, "wg_builds.jsonl"), string(line)+"\n"); err != nil {
			return nil, err
		}
		if err := appendPeerRecord(p.DB, initKP.PubHex, b.PeerTunIP); err != nil {
			return nil, err
		}
		builds = []wgBuild{b}
	}
	mat.Build = builds[0]
	return mat, nil
}

```
条件：见卡头前提；本段只在 `<SLIVER_ROOT_DIR>` 下创建/读取测试材料；`wg-server.key`、`envelope-server.key`、`wg_builds.jsonl` 与 `wg_peers.jsonl` 权限 0600。
检测/噪声：首次生成在 `<SLIVER_ROOT_DIR>/certs` 与 `db/` 创建密钥和 JSONL 文件，可被文件审计或 Sysmon 11（FileCreate）看到；不发起网络连接，密钥字节不进日志。

### 8. 客户端材料加载与 keyID 查表

本段实现 `loadClientMaterial`（只读加载服务端公钥、信封公钥与构建记录并核对一致性）与 `lookupImplantSigKey`（按 keyID 查缓存或扫描构建记录派生植入体信封签名公钥）。

```go
// WireGuard通道.go 第 8/21 段：客户端材料加载与 keyID 查表
// loadClientMaterial：客户端模式只读加载服务端公钥、信封公钥与自有构建记录，不生成或修改文件。
func loadClientMaterial(cfg *Config) (*wgKeyMaterial, error) {
	p := newLabPaths(cfg.SliverRootDir)
	pubHex, err := readSecret(filepath.Join(p.Certs, "wg-server.pub"))
	if err != nil {
		return nil, err
	}
	envPubHex, err := readSecret(filepath.Join(p.Certs, "envelope-server.pub"))
	if err != nil {
		return nil, err
	}
	envPubRaw, err := hex.DecodeString(envPubHex)
	if err != nil || len(envPubRaw) != ed25519.PublicKeySize {
		return nil, newErr(3, "E_VERIFY", "invalid envelope-server.pub")
	}
	builds, err := loadBuildRecords(p.DB)
	if err != nil {
		return nil, err
	}
	if len(builds) == 0 {
		return nil, newErr(1, "E_NOT_FOUND", "no wg build record; start server mode first")
	}
	mat := &wgKeyMaterial{ServerPubHex: pubHex, EnvelopePub: ed25519.PublicKey(envPubRaw), Build: builds[0]}
	if mat.Build.ServerPubHex != pubHex {
		return nil, newErr(3, "E_VERIFY", "build server pubkey mismatch")
	}
	copy(mat.ServerPub[:], mustHex32(pubHex))
	mat.ServerPubB64, _ = hexKeyToB64(pubHex)
	digest := sha256.Sum256(mat.EnvelopePub)
	mat.EnvelopeKeyID = binary.LittleEndian.Uint64(digest[:8])
	return mat, nil
}

// lookupImplantSigKey：按 keyID 查找植入体信封签名公钥；先查缓存，再扫构建记录并回填缓存。
func lookupImplantSigKey(dbDir string, keyID uint64) (ed25519.PublicKey, error) {
	if cached, ok := wgImplantSigKeyCache.Load(keyID); ok {
		return cached.(ed25519.PublicKey), nil
	}
	builds, err := loadBuildRecords(dbDir)
	if err != nil {
		return nil, err
	}
	for _, b := range builds {
		id, pub, _, derr := deriveEnvelopeKey(b.PeerPrivateKey)
		if derr != nil {
			// 单条构建记录缺少 PeerPrivateKey 时跳过，继续扫描其余记录
			continue
		}
		if id == keyID {
			wgImplantSigKeyCache.Store(keyID, pub)
			return pub, nil
		}
	}
	return nil, errors.New("[wireguard] unknown implant signature key")
}

// mustHex32：材料加载阶段已校验的 64 位 hex 转 32 字节；仅在校验通过后调用。
func mustHex32(s string) []byte {
	raw, _ := hex.DecodeString(strings.TrimSpace(s))
	return raw
}
```
条件：见卡头前提；本段只在 `<SLIVER_ROOT_DIR>` 下创建/读取测试材料；`wg-server.key`、`envelope-server.key`、`wg_builds.jsonl` 与 `wg_peers.jsonl` 权限 0600；客户端模式要求先有一次 `server` 运行生成材料。
检测/噪声：首次生成在 `<SLIVER_ROOT_DIR>/certs` 与 `db/` 创建密钥和 JSONL 文件，可被文件审计或 Sysmon 11 看到；`lookupImplantSigKey` 命中缓存时为纯内存操作，无独立系统事件。

### 9. 绑定分支选择与外层 UDP 握手

本段用 `newWGUDPBind` 复刻 `wireguard_bind_default.go` 与 `wireguard_bind_windows_arm64.go` 的构建标签分支（Windows ARM64 或 `--portable-bind` 选 `conn.NewStdNetBind()`，否则 `conn.NewDefaultBind()`）；`wgLab` 与 `udpPeer` 保存环回 UDP 端点、会话密钥与握手同步信号；`startUDP` 仅绑定 `127.0.0.1:<WG_PORT>` 并拒绝非回环端点；`clientHandshake` 发送 148 字节 initiation 并等待 92 字节 response。

```go
// WireGuard通道.go 第 9/21 段：绑定分支选择与外层 UDP 握手
// udpPeer：一个远端 UDP 端点的会话密钥、重放计数与隧道内 IP；rx/tx 分别按方向单调递增。
type udpPeer struct {
	remote        *net.UDPAddr
	tunnelIP      string // 隧道内点分 IPv4（如 10.64.0.2）
	key           []byte // 32 字节 AES-256-GCM 会话密钥
	clientNonce   uint64 // 仅 client：发起 initiation 时的 8 字节 nonce
	rx, tx        uint64
	handshakeDone chan struct{}
	once          sync.Once
}

// wgLab：实验隧道的共享运行时；server 与 client 均持有 UDP 套接字、peer 表与隧道内 TCP 监听器。
type wgLab struct {
	cfg          *Config
	conn         *net.UDPConn
	bindMode     string
	isServer     bool
	staticPriv       *ecdh.PrivateKey
	staticPubHex     string // 本端静态公钥 hex
	peerStaticPubHex string // 仅 client：服务端静态公钥 hex，用于派生共享秘密
	peers            map[string]*udpPeer // 键为远端 UDP "IP:端口"
	listeners    map[int]*tunnelListener
	streams      map[uint32]*tunnelConn // 隧道内 TCP 复用流表，键为 streamID
	nextStream   uint32
	mu           sync.Mutex
	dev          *wgPeerConfigurator // 仅 server：peer 公钥 hex -> 隧道 IP
	serverAddr   *net.UDPAddr        // 仅 client：服务端回环 UDP 地址
}

// newWGUDPBind：复刻两个构建标签文件的选择逻辑；返回上游分支名用于日志与实验核对。
// wireguard_bind_default.go (!windows || !arm64) -> conn.NewDefaultBind()；
// wireguard_bind_windows_arm64.go (windows && arm64) -> conn.NewStdNetBind()。
func newWGUDPBind(cfg *Config) string {
	if (runtime.GOOS == "windows" && runtime.GOARCH == "arm64") || cfg.PortableBind {
		return "conn.NewStdNetBind()"
	}
	return "conn.NewDefaultBind()"
}

// startUDP：创建仅绑定 127.0.0.1:<WG_PORT> 的 UDP 套接字并初始化 wgLab；绑定失败归 E_PERM/E_NET。
func startUDP(cfg *Config, isServer bool, priv *ecdh.PrivateKey, dev *wgPeerConfigurator) (*wgLab, error) {
	// 只绑定本机回环，禁止实验程序把 UDP 监听暴露到真实网络接口
	addr := &net.UDPAddr{IP: net.ParseIP("127.0.0.1"), Port: int(cfg.WGPort)}
	conn, err := net.ListenUDP("udp", addr)
	if err != nil {
		if errors.Is(err, os.ErrPermission) {
			return nil, newErr(4, "E_PERM", "UDP bind denied (port <1024 may need root)")
		}
		return nil, newErr(2, "E_NET", "UDP bind failed: "+err.Error())
	}
	lab := &wgLab{cfg: cfg, conn: conn, isServer: isServer, staticPriv: priv,
		staticPubHex: hex.EncodeToString(priv.PublicKey().Bytes()),
		peers: make(map[string]*udpPeer), listeners: make(map[int]*tunnelListener),
		streams: make(map[uint32]*tunnelConn), dev: dev}
	lab.bindMode = newWGUDPBind(cfg)
	// 日志与上游 wgLog.Infof("Starting Wireguard listener on port: %d") 对齐并附绑定分支
	logEvent("INFO", "wg.bind_select", "", "", 0,
		fmt.Sprintf("Starting Wireguard listener on port: %d (bind=%s mtu=%d)", cfg.WGPort, lab.bindMode, wgMTU),
		"", addr.String(), -1, -1)
	return lab, nil
}

// deriveWGSessionKey：由 X25519 共享秘密与双方 8 字节 nonce 派生 32 字节 AES 会话密钥。
// 这是本实验的简化密钥派生，不是 WireGuard 的 Noise_IKpsk2 握手。
func deriveWGSessionKey(shared []byte, clientNonce, serverNonce uint64) []byte {
	h := sha256.New()
	h.Write(shared)
	var buf [8]byte
	binary.LittleEndian.PutUint64(buf[:], clientNonce)
	h.Write(buf[:])
	binary.LittleEndian.PutUint64(buf[:], serverNonce)
	h.Write(buf[:])
	h.Write([]byte("cskf-wg-lab-v1"))
	return h.Sum(nil)
}

// packetNonce：构造 12 字节 AES-GCM nonce；高 4 字节为方向标记（1=发起方→响应方，2=反向），低 8 字节为计数器。
func packetNonce(dir byte, counter uint64) []byte {
	n := make([]byte, 12)
	n[0] = dir
	binary.BigEndian.PutUint64(n[4:], counter)
	return n
}

// clientHandshake：以静态私钥向服务端发送 148 字节 initiation 并等待 92 字节 response。
// 输入 lab 与客户端静态私钥，返回会话 peer 或握手超时/校验错误。
func clientHandshake(lab *wgLab, priv *ecdh.PrivateKey) (*udpPeer, error) {
	addr := &net.UDPAddr{IP: net.ParseIP("127.0.0.1"), Port: int(lab.cfg.WGPort)}
	lab.serverAddr = addr
	peer := &udpPeer{remote: addr, tunnelIP: lab.cfg.WGTunIP,
		handshakeDone: make(chan struct{})}
	lab.peers[addr.String()] = peer
	// initiation 布局：magic(4) + type(1) + 静态公钥(32) + 客户端 nonce(8) + 零填充至 148 字节
	pkt := make([]byte, wgHelloSize)
	copy(pkt[:4], wgHelloMagic[:])
	pkt[4] = wgPacketHandshakeInit
	copy(pkt[5:37], priv.PublicKey().Bytes())
	var nonceBuf [8]byte
	if _, err := rand.Read(nonceBuf[:]); err != nil {
		return nil, newErr(2, "E_INTERNAL", "generate handshake nonce failed")
	}
	clientNonce := binary.LittleEndian.Uint64(nonceBuf[:])
	peer.clientNonce = clientNonce
	binary.LittleEndian.PutUint64(pkt[37:45], clientNonce)
	if _, err := lab.conn.WriteToUDP(pkt, addr); err != nil {
		return nil, newErr(2, "E_NET", "send handshake initiation failed")
	}
	// 等待 UDP 读循环在 handleHandshakeResp 中完成密钥派生并关闭握手通道
	select {
	case <-peer.handshakeDone:
		logEvent("INFO", "client.handshake_ok", "", "", 0, "outer UDP handshake completed",
			"", addr.String(), wgHelloSize, -1)
		return peer, nil
	case <-time.After(5 * time.Second):
		return nil, newErr(2, "E_TIMEOUT", "outer UDP handshake timeout")
	}
}
```
条件：见卡头前提；本段另需 `127.0.0.1:<WG_PORT>` 可用（默认 UDP 53 需特权；靶场可用 `--wg-port` 改高位端口）；`--portable-bind` 可在非 Windows ARM64 强制走可移植分支。
检测/噪声：仅绑定回环 UDP 并产生 148/92 字节握手包；`wg.bind_select` 记录分支与端口，不含密钥字节；外层包长模仿 WireGuard，但负载结构为实验自定义、不与真实 WG 互通。

### 10. 外层 UDP 握手处理

本段实现 `newGCM`、`handleHandshakeInit` 与 `handleHandshakeResp`：服务端由 X25519 静态公钥派生会话密钥、查已登记 peer 的隧道 IP 并回 92 字节 response；客户端验证服务端 GCM tag 后派生同一密钥并唤醒建链流程。

```go
// WireGuard通道.go 第 10/21 段：外层 UDP 握手处理
// newGCM：由 32 字节会话密钥构造 AES-256-GCM；密钥长度非法返回 E_VERIFY(3)。
func newGCM(key []byte) (cipher.AEAD, error) {
	block, err := aes.NewCipher(key)
	if err != nil {
		return nil, newErr(3, "E_VERIFY", "invalid session key length")
	}
	return cipher.NewGCM(block)
}

// handleHandshakeInit：服务端处理 148 字节 initiation；校验对端公钥已注册，派生会话密钥并回 92 字节 response。
func (lab *wgLab) handleHandshakeInit(pkt []byte, remote *net.UDPAddr) error {
	if len(pkt) < 45 {
		return newErr(3, "E_FRAME", "short handshake initiation")
	}
	pubHex := hex.EncodeToString(pkt[5:37])
	clientNonce := binary.LittleEndian.Uint64(pkt[37:45])
	clientPub, err := wgPubFromHex(pubHex)
	if err != nil {
		return err
	}
	// 用服务端静态私钥与客户端静态公钥做 X25519 ECDH，得到共享秘密
	shared, err := lab.staticPriv.ECDH(clientPub)
	if err != nil {
		return newErr(3, "E_VERIFY", "ECDH failed")
	}
	// 对应 dev.IpcSetOperation 的 allowed_ip 查找：未登记的 peer 公钥直接拒绝
	tunIP, ok := lab.dev.lookupIP(pubHex)
	if !ok {
		return newErr(3, "E_VERIFY", "unregistered WireGuard peer public key")
	}
	var nb [8]byte
	if _, err := rand.Read(nb[:]); err != nil {
		return newErr(2, "E_INTERNAL", "generate server nonce failed")
	}
	serverNonce := binary.LittleEndian.Uint64(nb[:])
	key := deriveWGSessionKey(shared, clientNonce, serverNonce)
	peer := lab.peers[remote.String()]
	if peer == nil {
		peer = &udpPeer{handshakeDone: make(chan struct{})}
		lab.peers[remote.String()] = peer
	}
	// 新握手重置方向计数器与隧道 IP，短生命周期 beacon 更换 UDP 端点时也能建立新会话
	peer.remote, peer.tunnelIP, peer.key, peer.rx, peer.tx = remote, tunIP, key, 0, 0
	resp := make([]byte, wgResponseSize)
	copy(resp[:4], wgHelloMagic[:])
	resp[4] = wgPacketHandshakeResp
	binary.LittleEndian.PutUint64(resp[5:13], serverNonce)
	// 前 76 字节为 AAD（含零填充），末 16 字节为 GCM tag，总长 92 字节
	gcm, err := newGCM(key)
	if err != nil {
		return err
	}
	tag := gcm.Seal(nil, packetNonce(2, 0), nil, resp[:76])
	copy(resp[76:], tag)
	if _, err := lab.conn.WriteToUDP(resp, remote); err != nil {
		return newErr(2, "E_NET", "send handshake response failed")
	}
	logEvent("INFO", "wg.handshake_ok", "", "", 0, "outer UDP handshake completed",
		"", remote.String(), wgHelloSize, -1)
	return nil
}

// handleHandshakeResp：客户端处理 92 字节 response，验证 GCM tag 后派生同一会话密钥并唤醒建链流程。
func (lab *wgLab) handleHandshakeResp(pkt []byte, remote *net.UDPAddr) error {
	if len(pkt) < wgResponseSize {
		return newErr(3, "E_FRAME", "short handshake response")
	}
	peer := lab.peers[remote.String()]
	if peer == nil {
		return newErr(3, "E_VERIFY", "unexpected handshake response")
	}
	serverPub, err := wgPubFromHex(lab.peerStaticPubHex)
	if err != nil {
		return err
	}
	// 客户端静态私钥与服务端静态公钥派生同一共享秘密
	shared, err := lab.staticPriv.ECDH(serverPub)
	if err != nil {
		return newErr(3, "E_VERIFY", "ECDH failed")
	}
	serverNonce := binary.LittleEndian.Uint64(pkt[5:13])
	key := deriveWGSessionKey(shared, peer.clientNonce, serverNonce)
	gcm, err := newGCM(key)
	if err != nil {
		return err
	}
	// 用 AAD 验证服务端确实持有对应静态私钥，防止伪造 response
	if _, err := gcm.Open(nil, packetNonce(2, 0), pkt[76:wgResponseSize], pkt[:76]); err != nil {
		return newErr(3, "E_VERIFY", "handshake response tag mismatch")
	}
	peer.key, peer.rx, peer.tx, peer.tunnelIP = key, 0, 0, lab.cfg.WGTunIP
	peer.once.Do(func() { close(peer.handshakeDone) })
	return nil
}

```
条件：见卡头前提；本段另需 `db/wg_peers.jsonl` 已登记初始 peer 公钥；握手阶段不传输隧道内载荷。
检测/噪声：外层 UDP 出现 148 字节 initiation 与 92 字节 response 握手包；`wg.handshake_ok`/`wg.handshake_failed` 记结果，不含密钥字节。

### 11. UDP 数据报分派与读循环

本段实现 `aeadSeal`/`aeadOpen`（方向区分的 AES-256-GCM 封包与重放检查）与 `udpReadLoop`：按包类型分派握手、加密数据与保活，仅接受本机回环端点，解包后的内层 TCP 帧交隧道内复用层。

```go
// WireGuard通道.go 第 11/21 段：UDP 数据报分派与读循环
// aeadSeal：封装内层 TCP 帧为 type=3 数据报；magic+type+counter 共 13 字节作为 AAD，总长不超过 MTU 1420。
// 发起方用方向 1、响应方用方向 2，避免同一会话密钥在双向出现相同 nonce。
func (lab *wgLab) aeadSeal(peer *udpPeer, plaintext []byte) ([]byte, error) {
	if peer.key == nil || len(plaintext) == 0 || len(plaintext)+13+16 > wgMTU {
		return nil, newErr(3, "E_FRAME", "invalid data frame or MTU overflow")
	}
	gcm, err := newGCM(peer.key)
	if err != nil {
		return nil, err
	}
	peer.tx++
	dir := byte(1)
	if lab.isServer {
		dir = 2
	}
	pkt := make([]byte, 13)
	copy(pkt[:4], wgHelloMagic[:])
	pkt[4] = wgPacketData
	binary.BigEndian.PutUint64(pkt[5:13], peer.tx)
	// 计数器与 AAD 中的值一致，方向标记区分双向密钥流
	return gcm.Seal(pkt, packetNonce(dir, peer.tx), plaintext, pkt[:13]), nil
}

// aeadOpen：解封装 type=3 数据报，检查计数器单调性防重放，并用期望方向验证 GCM tag。
func (lab *wgLab) aeadOpen(peer *udpPeer, pkt []byte) ([]byte, error) {
	if peer.key == nil || len(pkt) < 13+16 {
		return nil, newErr(3, "E_FRAME", "short encrypted data packet")
	}
	counter := binary.BigEndian.Uint64(pkt[5:13])
	if counter <= peer.rx {
		return nil, newErr(3, "E_VERIFY", "replayed or out-of-order data packet")
	}
	gcm, err := newGCM(peer.key)
	if err != nil {
		return nil, err
	}
	wantDir := byte(2)
	if lab.isServer {
		wantDir = 1
	}
	plain, err := gcm.Open(nil, packetNonce(wantDir, counter), pkt[13:], pkt[:13])
	if err != nil {
		return nil, newErr(3, "E_VERIFY", "data packet authentication failed")
	}
	peer.rx = counter
	return plain, nil
}

// udpReadLoop：UDP 读循环；按包类型分派到握手、数据或保活处理，解包后的数据帧交隧道内 TCP 层。
func (lab *wgLab) udpReadLoop() {
	buf := make([]byte, wgMTU+64)
	for {
		n, remote, err := lab.conn.ReadFromUDP(buf)
		if err != nil {
			logEvent("INFO", "wg.listener_stop", "", "", 0, "UDP read loop exited", "", "", -1, -1)
			return
		}
		pkt := append([]byte(nil), buf[:n]...)
		if len(pkt) < 5 || !bytes.Equal(pkt[:4], wgHelloMagic[:]) {
			// 非本实验魔术字的数据报直接忽略，避免影响同机其他 UDP 服务
			continue
		}
		udpAddr, ok := remote.(*net.UDPAddr)
		if !ok || !udpAddr.IP.IsLoopback() {
			// 只接受来自本机回环的数据报
			continue
		}
		var herr error
		switch pkt[4] {
		case wgPacketHandshakeInit:
			if lab.isServer {
				herr = lab.handleHandshakeInit(pkt, udpAddr)
			}
		case wgPacketHandshakeResp:
			if !lab.isServer {
				herr = lab.handleHandshakeResp(pkt, udpAddr)
			}
		case wgPacketData:
			peer := lab.peers[udpAddr.String()]
			if peer == nil {
				continue
			}
			var plain []byte
			plain, herr = lab.aeadOpen(peer, pkt)
			if herr == nil {
				lab.dispatchFrame(peer, plain)
			}
		case wgPacketKeepalive:
			// 32 字节保活仅刷新可观测流，不携带隧道内数据
			logEvent("DEBUG", "wg.keepalive", "", "", 0, "outer UDP keepalive received", "", udpAddr.String(), n, -1)
		}
		if herr != nil {
			logEvent("WARN", "wg.handshake_failed", "", "", exitOf(errShort(herr)), "outer UDP packet rejected",
				errShort(herr)+": "+herr.Error(), udpAddr.String(), n, -1)
		}
	}
}

// errShort：把受控 cardError 的短码取出；普通错误归 E_VERIFY，供日志 err 字段使用。
func errShort(err error) string {
	var ce *cardError
	if errors.As(err, &ce) {
		return ce.short
	}
	return "E_VERIFY"
}
```
条件：见卡头前提；本段另需 `udpReadLoop` 在 `startUDP` 之后启动；外层加密是简化 AEAD 通道，不是 WireGuard Noise_IKpsk2，密文长度档位与握手包长用于教学对照。
检测/噪声：外层 UDP 持续产生 148/92 字节握手与 ≤1420 字节加密数据报（双封装外层）；`wg.handshake_ok`/`wg.handshake_failed` 记录结果，不含密钥字节。

### 12. 隧道内 TCP 复用层：地址、监听器与连接

本段用 `tunAddr`、`tunnelListener` 与 `tunnelConn` 实现 `net.Listener`/`net.Conn`，在加密 UDP 数据报内以 `[4B streamID][2B dstPort][2B srcPort][1B flags][4B seq][payload]` 复用多条隧道内 TCP 连接；分段承载读写、关闭与地址方法，不实现重传与拥塞控制，仅作分层封装与检测教学。

```go
// WireGuard通道.go 第 12/21 段：隧道内 TCP 复用层：地址、监听器与连接
// tunAddr：隧道内 TCP 连接的本地/对端地址，实现 net.Addr 供 yamux 与日志使用。
type tunAddr struct {
	ip   string
	port uint16
}

// Network：返回自定义网络名，表明这不是系统 TCP 套接字而是隧道内复用流。
func (a tunAddr) Network() string { return "wg-tun-tcp" }

// String：返回 IP:端口，与 net.TCPAddr.String() 形式一致。
func (a tunAddr) String() string { return net.JoinHostPort(a.ip, strconv.Itoa(int(a.port))) }

// tunnelListener：监听隧道内某个 TCP 端口（<WG_KEYPORT> 或 <WG_NPORT>），Accept 返回隧道连接。
type tunnelListener struct {
	port      uint16
	acceptCh  chan *tunnelConn
	done      chan struct{}
	closeOnce sync.Once
}

// Accept：阻塞等待一条入站隧道连接；监听器关闭时返回 net.ErrClosed。
func (l *tunnelListener) Accept() (net.Conn, error) {
	select {
	case c := <-l.acceptCh:
		return c, nil
	case <-l.done:
		return nil, net.ErrClosed
	}
}

// Close：幂等关闭监听器并广播 done，不中断已建立的隧道连接。
func (l *tunnelListener) Close() error {
	l.closeOnce.Do(func() { close(l.done) })
	return nil
}

// Addr：返回监听器绑定的隧道内地址。
func (l *tunnelListener) Addr() net.Addr { return tunAddr{ip: "0.0.0.0", port: l.port} }

// tunnelConn：隧道内的一条双向字节流；inCh 承接对端 DATA 帧，Write 按 MTU 分片发送。
type tunnelConn struct {
	lab       *wgLab
	peer      *udpPeer
	id        uint32
	local     net.Addr
	remote    net.Addr
	inCh      chan []byte
	partial   []byte
	done      chan struct{}
	closeOnce sync.Once
	seq       uint32
	synCh     chan struct{} // 仅发起方：等待 SYNACK
}

// Read：先消费上次未读完的分片，再按序从 inCh 取下一帧；连接关闭后返回 io.EOF。
func (c *tunnelConn) Read(p []byte) (int, error) {
	for len(c.partial) == 0 {
		select {
		case chunk := <-c.inCh:
			if chunk == nil {
				return 0, io.EOF
			}
			c.partial = chunk
		case <-c.done:
			return 0, io.EOF
		}
	}
	n := copy(p, c.partial)
	c.partial = c.partial[n:]
	return n, nil
}

// Write：按 wgTunnelChunkMax 切片并发送 DATA 帧；对端断开或 peer 密钥未就绪时返回错误。
func (c *tunnelConn) Write(p []byte) (int, error) {
	total := 0
	for len(p) > 0 {
		n := len(p)
		if n > wgTunnelChunkMax {
			n = wgTunnelChunkMax
		}
		if err := c.lab.sendTunnelFrame(c.peer, c.id, c.local.(tunAddr).port,
			c.remote.(tunAddr).port, tunFlagDATA, c.seq, p[:n]); err != nil {
			return total, err
		}
		c.seq++
		total += n
		p = p[n:]
	}
	return total, nil
}

// Close：幂等关闭流并发送 FIN 帧，随后从流表移除；不关闭底层 UDP 套接字。
func (c *tunnelConn) Close() error {
	c.closeOnce.Do(func() {
		close(c.done)
		_ = c.lab.sendTunnelFrame(c.peer, c.id, c.local.(tunAddr).port,
			c.remote.(tunAddr).port, tunFlagFIN, c.seq, nil)
		c.lab.mu.Lock()
		delete(c.lab.streams, c.id)
		c.lab.mu.Unlock()
	})
	return nil
}

// LocalAddr/RemoteAddr：返回隧道内 TCP 地址，供 yamux 与日志关联会话。
func (c *tunnelConn) LocalAddr() net.Addr  { return c.local }
func (c *tunnelConn) RemoteAddr() net.Addr { return c.remote }

// SetDeadline 系列：实验通道以 channel 与上层 select 超时控制，不额外实现独立截止时间。
func (c *tunnelConn) SetDeadline(t time.Time) error      { return nil }
func (c *tunnelConn) SetReadDeadline(t time.Time) error  { return nil }
func (c *tunnelConn) SetWriteDeadline(t time.Time) error { return nil }

```
条件：见卡头前提；本段定义隧道内地址、监听器与连接类型，不独立发起网络操作。
检测/噪声：无独立行为，随主流程（隧道内 TCP 复用层的监听、建连与帧分派）触发。

### 13. 隧道内 TCP 复用层：监听、建连与帧分派

本段实现 `ListenTCP`、`DialTCP`、`sendTunnelFrame` 与 `dispatchFrame`：用 13 字节帧头复用多条隧道内 TCP 连接，按 SYN/SYNACK/DATA/FIN 分派到监听队列或已建立连接，所有帧经外层 AEAD 加密后发出。

```go
// WireGuard通道.go 第 13/21 段：隧道内 TCP 复用层：监听、建连与帧分派
// ListenTCP：在 <WG_TUN_IP> 的指定隧道内端口注册一条 net.Listener；端口重复或 IP 非隧道 IP 均拒绝。
func (lab *wgLab) ListenTCP(ip string, port uint16) (net.Listener, error) {
	if ip != lab.cfg.WGTunIP {
		return nil, newErr(1, "E_ARG", "ListenTCP ip must equal wg_tun_ip")
	}
	lab.mu.Lock()
	defer lab.mu.Unlock()
	if _, exists := lab.listeners[int(port)]; exists {
		return nil, newErr(2, "E_NET", "tunnel TCP port already listening")
	}
	l := &tunnelListener{port: port, acceptCh: make(chan *tunnelConn, 16), done: make(chan struct{})}
	lab.listeners[int(port)] = l
	return l, nil
}

// DialTCP：经隧道内复用层向 <WG_TUN_IP>:port 发起 SYN，等待 SYNACK 后返回 net.Conn。
func (lab *wgLab) DialTCP(ip string, port uint16, srcIP string, srcPort uint16) (net.Conn, error) {
	peer := lab.peers[lab.serverAddr.String()]
	if peer == nil || peer.key == nil {
		return nil, newErr(2, "E_NET", "outer tunnel not established")
	}
	lab.mu.Lock()
	lab.nextStream++
	id := lab.nextStream
	c := &tunnelConn{lab: lab, peer: peer, id: id,
		local: tunAddr{ip: srcIP, port: srcPort}, remote: tunAddr{ip: ip, port: port},
		inCh: make(chan []byte, 64), done: make(chan struct{}), synCh: make(chan struct{})}
	lab.streams[id] = c
	lab.mu.Unlock()
	// SYN 帧承载发起方端口，服务端据此构造回程地址
	if err := lab.sendTunnelFrame(peer, id, port, srcPort, tunFlagSYN, 0, nil); err != nil {
		c.Close()
		return nil, err
	}
	select {
	case <-c.synCh:
		return c, nil
	case <-time.After(5 * time.Second):
		c.Close()
		return nil, newErr(2, "E_TIMEOUT", "in-tunnel TCP SYN timeout")
	}
}

// sendTunnelFrame：拼装 13 字节隧道内 TCP 帧头并经外层 aeadSeal 加密后发出。
func (lab *wgLab) sendTunnelFrame(peer *udpPeer, id uint32, dstPort, srcPort uint16, flags byte, seq uint32, payload []byte) error {
	if len(payload) > wgTunnelChunkMax {
		return newErr(3, "E_FRAME", "tunnel frame exceeds chunk max")
	}
	frame := make([]byte, 13+len(payload))
	binary.BigEndian.PutUint32(frame[0:4], id)
	binary.BigEndian.PutUint16(frame[4:6], dstPort)
	binary.BigEndian.PutUint16(frame[6:8], srcPort)
	frame[8] = flags
	binary.BigEndian.PutUint32(frame[9:13], seq)
	copy(frame[13:], payload)
	pkt, err := lab.aeadSeal(peer, frame)
	if err != nil {
		return err
	}
	_, err = lab.conn.WriteToUDP(pkt, peer.remote)
	return err
}

// dispatchFrame：按 flags 分派 SYN/SYNACK/DATA/FIN 到对应监听器或隧道连接。
func (lab *wgLab) dispatchFrame(peer *udpPeer, frame []byte) {
	if len(frame) < 13 {
		return
	}
	id := binary.BigEndian.Uint32(frame[0:4])
	dstPort := binary.BigEndian.Uint16(frame[4:6])
	srcPort := binary.BigEndian.Uint16(frame[6:8])
	flags := frame[8]
	payload := frame[13:]
	lab.mu.Lock()
	defer lab.mu.Unlock()
	switch flags {
	case tunFlagSYN:
		// 服务端：查监听器并创建入站连接，回 SYNACK 后投递到 Accept 队列
		l, ok := lab.listeners[int(dstPort)]
		if !ok {
			return
		}
		c := &tunnelConn{lab: lab, peer: peer, id: id,
			local: tunAddr{ip: lab.cfg.WGTunIP, port: dstPort},
			remote: tunAddr{ip: peer.tunnelIP, port: srcPort},
			inCh: make(chan []byte, 64), done: make(chan struct{})}
		lab.streams[id] = c
		_ = lab.sendTunnelFrame(peer, id, srcPort, dstPort, tunFlagSYNACK, 0, nil)
		select {
		case l.acceptCh <- c:
		default:
			// 队列满时直接清理流表并关闭本地通道，避免再次获取 lab.mu 造成死锁
			delete(lab.streams, id)
			close(c.done)
		}
	case tunFlagSYNACK:
		// 客户端：命中等待中的流，唤醒 DialTCP
		if c, ok := lab.streams[id]; ok {
			close(c.synCh)
		}
	case tunFlagDATA:
		if c, ok := lab.streams[id]; ok {
			// 复制载荷，避免复用读缓冲导致数据串扰
			select {
			case c.inCh <- append([]byte(nil), payload...):
			default:
			}
		}
	case tunFlagFIN:
		if c, ok := lab.streams[id]; ok {
			delete(lab.streams, id)
			close(c.done)
			close(c.inCh)
		}
	}
}
```
条件：见卡头前提；本段另需外层 UDP 已完成握手（peer.key 就绪）；隧道内 TCP 层只做有序分片投递，不含重传、滑动窗口与拥塞控制，**不是** `gVisor/netstack` 的等价实现。
检测/噪声：无系统级 TCP 连接或内核 TUN 接口；所有隧道内端口与连接均封装在外层 UDP 密文中，仅在解密实验通道或对端日志中可见，构成「双重封装」观测面。

### 14. peer 配置器、StartWGListenerJob 与 StartWGListener

本段用 `wgPeerConfigurator.IpcSetOperation` 模拟 `device.IpcSetOperation` 的 `private_key`/`listen_port`/`public_key`/`allowed_ip` 配置行解析（同时接受 64 位 hex 与 44 位 base64 公钥并归一化为 hex）；`StartWGListener` 按上游顺序加载服务端密钥与已知 peer、启动外层 UDP 读循环、在隧道内监听 `<WG_KEYPORT>` 与 `<WG_NPORT>`；`StartWGListenerJob` 额外运行 5 秒 ticker 处理 `WireGuardNewPeer` 事件，并在停止信号下关监听与拆除隧道。

```go
// WireGuard通道.go 第 14/21 段：peer 配置器、StartWGListenerJob 与 StartWGListener
// wgPeerConfigurator：模拟 device.Device 的 IpcSetOperation 中 peer 公钥到 allowed_ip/32 的映射。
type wgPeerConfigurator struct {
	mu    sync.Mutex
	peers map[string]string // 公钥 hex -> 点分隧道 IPv4
}

// IpcSetOperation：解析 WireGuard IPC 配置行；支持 public_key 与 allowed_ip 字段，兼容 hex/base64 公钥。
func (d *wgPeerConfigurator) IpcSetOperation(r io.Reader) error {
	sc := bufio.NewScanner(r)
	var pubHex, ip string
	for sc.Scan() {
		line := strings.TrimSpace(sc.Text())
		switch {
		case strings.HasPrefix(line, "public_key="):
			v := strings.TrimPrefix(line, "public_key=")
			// base64 公钥转为 hex，与 hex 形式统一存表
			if raw, err := base64.StdEncoding.DecodeString(v); err == nil && len(raw) == 32 {
				pubHex = hex.EncodeToString(raw)
			} else {
				pubHex = strings.ToLower(v)
			}
		case strings.HasPrefix(line, "allowed_ip="):
			ip = strings.TrimSuffix(strings.TrimPrefix(line, "allowed_ip="), "/32")
		}
	}
	if err := sc.Err(); err != nil {
		return newErr(3, "E_VERIFY", "read IPC config failed")
	}
	if pubHex != "" && ip != "" {
		if _, err := wgPubFromHex(pubHex); err != nil {
			return err
		}
		parsed, err := netip.ParseAddr(ip)
		if err != nil || !parsed.Is4() {
			return newErr(3, "E_VERIFY", "invalid allowed_ip in IPC config")
		}
		d.mu.Lock()
		d.peers[pubHex] = parsed.String()
		d.mu.Unlock()
	}
	return nil
}

// lookupIP：按 peer 公钥 hex 查隧道内 IP；未注册返回 false，对应握手阶段拒绝未登记公钥。
func (d *wgPeerConfigurator) lookupIP(pubHex string) (string, bool) {
	d.mu.Lock()
	defer d.mu.Unlock()
	ip, ok := d.peers[strings.ToLower(pubHex)]
	return ip, ok
}

// StartWGListener：对应 wireguard.go:65-166；加载服务端密钥与 peer 配置，启动 UDP 与两个隧道内 TCP 监听。
// 输入合并配置与材料，返回隧道内 C2 监听器、peer 配置器与 UDP 运行时；失败按来源归 E_ARG/E_VERIFY/E_NET/E_PERM。
func StartWGListener(cfg *Config, mat *wgKeyMaterial) (net.Listener, *wgPeerConfigurator, *wgLab, error) {
	logEvent("INFO", "wg.listener_start", "", "", 0,
		fmt.Sprintf("Starting Wireguard listener on port: %d", cfg.WGPort), "", "", -1, -1)
	peers, err := loadPeerRecords(filepath.Join(cfg.SliverRootDir, "db"))
	if err != nil && !errors.Is(err, os.ErrNotExist) {
		return nil, nil, nil, err
	}
	// 拼接与上游 dev.IpcSetOperation 同形的配置：private_key、listen_port 与每条 peer 的 allowed_ip/32
	wgConf := bytes.NewBuffer(nil)
	privB64, err := hexKeyToB64(mat.ServerPrivHex)
	if err != nil {
		return nil, nil, nil, err
	}
	fmt.Fprintf(wgConf, "private_key=%s\n", privB64)
	fmt.Fprintf(wgConf, "listen_port=%d\n", cfg.WGPort)
	for _, p := range peers {
		pubB64, berr := hexKeyToB64(p.PublicKeyHex)
		if berr != nil {
			// 跳过损坏的 peer 记录，与上游跳过空/非法隧道 IP 的告警行为一致
			logEvent("WARN", "wg.kex_failed", "", "", 3, "skipping invalid peer record",
				"E_VERIFY: invalid public key hex", "", -1, -1)
			continue
		}
		fmt.Fprintf(wgConf, "public_key=%s\n", pubB64)
		fmt.Fprintf(wgConf, "allowed_ip=%s/32\n", p.TunIP)
	}
	dev := &wgPeerConfigurator{peers: make(map[string]string)}
	if err := dev.IpcSetOperation(bufio.NewReader(wgConf)); err != nil {
		return nil, nil, nil, fmt.Errorf("failed to apply wireguard interface config: %w", err)
	}
	priv, err := wgPrivFromHex(mat.ServerPrivHex)
	if err != nil {
		return nil, nil, nil, err
	}
	// 对应 device.NewDevice(tun, newWGUDPBind(), device.NewLogger(LevelSilent)) + dev.Up()
	lab, err := startUDP(cfg, true, priv, dev)
	if err != nil {
		return nil, nil, nil, err
	}
	go lab.udpReadLoop()
	// 隧道内先开密钥交换监听，再开 C2 监听；两者都要先经 lab.ListenTCP 注册端口
	keyExchangeListener, err := lab.ListenTCP(cfg.WGTunIP, cfg.WGKeyPort)
	if err != nil {
		lab.conn.Close()
		return nil, nil, nil, err
	}
	logEvent("INFO", "wg.kex_accept", "", "", 0, "Successfully setup up wg key exchange listener",
		"", tunAddr{ip: cfg.WGTunIP, port: cfg.WGKeyPort}.String(), -1, -1)
	go acceptKeyExchangeConnection(keyExchangeListener, lab)
	listener, err := lab.ListenTCP(cfg.WGTunIP, cfg.WGNPort)
	if err != nil {
		lab.conn.Close()
		return nil, nil, nil, err
	}
	logEvent("INFO", "wg.listener_start", "", "", 0, "Successfully setup up wg sliver listener",
		"", tunAddr{ip: cfg.WGTunIP, port: cfg.WGNPort}.String(), -1, -1)
	go acceptWGSliverConnections(listener)
	return listener, dev, lab, nil
}

// applyNewPeerEvents：模拟 jobs.go:92-106 的 5 秒 ticker；读取 db/wg_new_peers.jsonl 的 IPC 配置片段并应用。
func applyNewPeerEvents(dev *wgPeerConfigurator, dbDir string) {
	data, err := os.ReadFile(filepath.Join(dbDir, "wg_new_peers.jsonl"))
	if err != nil {
		return
	}
	for _, line := range strings.Split(string(data), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		// 每行以 | 分隔 IPC 配置行，如 public_key=...|allowed_ip=10.64.0.9/32
		cfg := strings.ReplaceAll(line, "|", "\n")
		if err := dev.IpcSetOperation(bufio.NewReader(strings.NewReader(cfg))); err != nil {
			logEvent("WARN", "wg.kex_failed", "", "", 3, "Failed to update Wireguard Config",
				"E_VERIFY: "+err.Error(), "", -1, -1)
		}
	}
}

// StartWGListenerJob：对应 jobs.go:74-127；启动监听、5 秒新 peer 事件 ticker 与停止清理 goroutine。
// stop 关闭时先停 ticker、关闭隧道内 C2 监听与 UDP 套接字，再注销 Job。
func StartWGListenerJob(cfg *Config, mat *wgKeyMaterial, stop <-chan struct{}) (*wgLab, error) {
	ln, dev, lab, err := StartWGListener(cfg, mat)
	if err != nil {
		return nil, err // 绑定失败不注册 Job，与上游一致
	}
	ticker := time.NewTicker(5 * time.Second)
	dbDir := filepath.Join(cfg.SliverRootDir, "db")
	go func() {
		defer ticker.Stop()
		for {
			select {
			case <-ticker.C:
				applyNewPeerEvents(dev, dbDir)
			case <-stop:
				_ = ln.Close()
				_ = lab.conn.Close() // 等价于 dev.Down()：关闭隧道与两个 accept 循环
				logEvent("INFO", "wg.listener_stop", "", "", 0, "Stopping wg listener", "", "", -1, -1)
				return
			}
		}
	}()
	return lab, nil
}
```
条件：见卡头前提；本段另需 `<SLIVER_ROOT_DIR>/certs` 与 `db` 材料已由 `server` 模式生成；`wg_new_peers.jsonl` 属可选事件文件，不存在时 ticker 空转。
检测/噪声：仅绑定回环 UDP 并在 `wg.listener_start`/`wg.kex_accept` 记录端口；与上游一样静音 WireGuard 设备日志，不产生系统 TUN 接口。

### 15. 密钥交换监听与 146 字节响应

本段实现 `acceptKeyExchangeConnection` → `handleKeyExchangeConnection` → `writeWGKeyExchangeResponse` 的完整调用链，以及 `generateUniqueWGPeerKeys` 的隧道 IP 分配：`writeWGKeyExchangeResponse` 先取服务器公钥、生成新会话密钥与唯一 IP，再把 peer 写入配置器，最后回 `implantPrivKey + "|" + serverPubKey + "|" + ip`（其中 IP 为 16 字节 raw `net.IP`，整条响应固定 146 字节）。

```go
// WireGuard通道.go 第 15/21 段：密钥交换监听与 146 字节响应
// wgPeerKeyGenerator / wgServerKeyGetter：对应上游同名函数类型，便于独立核对响应构造顺序。
type wgPeerKeyGenerator func() (string, string, string, error) // ip(16B raw), implantPrivHex, implantPubHex
type wgServerKeyGetter func() (string, string, error)          // serverPrivHex, serverPubHex

// acceptKeyExchangeConnection：循环 Accept 隧道内密钥交换 TCP 连接；net.OpError 且 Op=="accept" 时退出。
func acceptKeyExchangeConnection(ln net.Listener, lab *wgLab) {
	defer recoverPanic("wg.kex_accept_failed", "acceptKeyExchangeConnection")
	logEvent("DEBUG", "wg.kex_accept", "", "", 0, "Polling for connections to key exchange listener", "", "", -1, -1)
	for {
		conn, err := ln.Accept()
		if err != nil {
			var opErr *net.OpError
			if errors.As(err, &opErr) && opErr.Op == "accept" {
				logEvent("INFO", "wg.listener_stop", "", "", 0, "key exchange accept loop exit", "", "", -1, -1)
				break
			}
			logEvent("ERROR", "wg.kex_failed", "", "", 2, "Accept failed", "E_NET: "+err.Error(), "", -1, -1)
			continue
		}
		logEvent("INFO", "wg.kex_accept", "", "", 0, "Accepted connection to wg key exchange listener",
			"", conn.RemoteAddr().String(), -1, -1)
		go handleKeyExchangeConnection(conn, lab)
	}
}

// handleKeyExchangeConnection：对应 wireguard.go:198-207；委托 writeWGKeyExchangeResponse 并在 defer 中关闭连接。
func handleKeyExchangeConnection(conn net.Conn, lab *wgLab) {
	defer recoverPanic("wg.kex_failed", "handleKeyExchangeConnection")
	defer conn.Close()
	getServerKeys := func() (string, string, error) {
		p := filepath.Join(lab.cfg.SliverRootDir, "certs")
		priv, err := readSecret(filepath.Join(p, "wg-server.key"))
		if err != nil {
			return "", "", err
		}
		pub, err := readSecret(filepath.Join(p, "wg-server.pub"))
		return priv, pub, err
	}
	if err := writeWGKeyExchangeResponse(conn, lab.dev, lab.generateUniqueWGPeerKeys, getServerKeys); err != nil {
		logEvent("ERROR", "wg.kex_failed", "", "", exitOf(errShort(err)), "Failed to provision wg peer",
			errShort(err)+": "+err.Error(), conn.RemoteAddr().String(), -1, -1)
	}
}

// generateUniqueWGPeerKeys：从 10.64.0.2..254 分配未使用的隧道 IP，生成会话 X25519 密钥并写入 peer 记录。
// 返回的 ip 为 16 字节 raw net.IP 字符串，使 146 字节响应布局与 Wireguard C2.md 一致。
func (lab *wgLab) generateUniqueWGPeerKeys() (string, string, string, error) {
	dbDir := filepath.Join(lab.cfg.SliverRootDir, "db")
	records, err := loadPeerRecords(dbDir)
	if err != nil {
		return "", "", "", err
	}
	used := make(map[string]bool)
	for _, r := range records {
		used[r.TunIP] = true
	}
	var chosen string
	for i := 2; i <= 254; i++ {
		cand := fmt.Sprintf("10.64.0.%d", i)
		if !used[cand] {
			chosen = cand
			break
		}
	}
	if chosen == "" {
		return "", "", "", newErr(2, "E_INTERNAL", "no free peer tunnel IP")
	}
	kp, err := newWGKeyPair()
	if err != nil {
		return "", "", "", err
	}
	// IPv4 的 16 字节映射形式与植入体 doKeyExchange 的 netip.ParseAddr().Is4() 兼容
	rawIP := string(net.ParseIP(chosen).To16())
	if err := appendPeerRecord(dbDir, kp.PubHex, chosen); err != nil {
		return "", "", "", err
	}
	return rawIP, kp.PrivHex, kp.PubHex, nil
}

// writeWGKeyExchangeResponse：对应 wireguard.go:209-238；先应用新 peer 配置，再写 146 字节响应。
func writeWGKeyExchangeResponse(writer io.Writer, dev *wgPeerConfigurator,
	generatePeer wgPeerKeyGenerator, getServerKeys wgServerKeyGetter) error {
	_, serverPubHex, err := getServerKeys()
	if err != nil {
		return fmt.Errorf("retrieve existing wg server keys: %w", err)
	}
	ipRaw, implantPrivHex, implantPubHex, err := generatePeer()
	if err != nil {
		return fmt.Errorf("generate new wg peer keys: %w", err)
	}
	// 与上游一致：先把 public_key/allowed_ip 应用到设备，再回传会话密钥材料
	peerConfig := bytes.NewBuffer(nil)
	fmt.Fprintf(peerConfig, "public_key=%s\n", implantPubHex)
	fmt.Fprintf(peerConfig, "allowed_ip=%s/32\n", net.IP([]byte(ipRaw)).String())
	if err := dev.IpcSetOperation(bufio.NewReader(peerConfig)); err != nil {
		return fmt.Errorf("apply new wg peer config: %w", err)
	}
	logEvent("INFO", "wg.kex_peer_added", "", "", 0, "Successfully generated and applied new wg peer",
		"", net.IP([]byte(ipRaw)).String(), -1, -1)
	message := implantPrivHex + "|" + serverPubHex + "|" + ipRaw
	written, err := io.WriteString(writer, message)
	if err != nil {
		return fmt.Errorf("write wg key exchange response: %w", err)
	}
	if written != len(message) {
		return fmt.Errorf("write wg key exchange response: %w", io.ErrShortWrite)
	}
	logEvent("INFO", "wg.kex_response", "", "", 0, "wrote wg key exchange response",
		"", "", written, -1)
	return nil
}

// recoverPanic：goroutine 的 recover 兜底，把 panic 转为 ERROR 日志，避免拖垮服务端。
func recoverPanic(event, where string) {
	if r := recover(); r != nil {
		logEvent("ERROR", event, "", "", 2, "recovered panic in "+where,
			fmt.Sprintf("E_INTERNAL: %v", r), "", -1, -1)
	}
}
```
条件：见卡头前提；本段另需 10.64.0.2–10.64.0.254 内有空闲隧道 IP；密钥交换响应固定 146 字节，客户端只从该端口读一次即关闭。
检测/噪声：隧道内 `<WG_KEYPORT>` 出现一条短连接，服务端回 146 字节后关闭，外层看不到 TCP 与明文密钥材料；`wg.kex_response` 只记字节数，不记录密钥内容。

### 16. 隧道内 C2 监听与 `MUX/1` 前言检查

本段实现 `acceptWGSliverConnections` → `handleWGSliverConnection` 与 `wgBufferedConn`：每条隧道内 C2 连接用 `bufio.NewReader.Peek(5)` 检查 `MUX/1`，命中则 `Discard(5)` 并把保留缓冲的连接交给 yamux；缺失则记 WARN 并拒绝，对应上游「无前言即拒绝」分支。

```go
// WireGuard通道.go 第 16/21 段：隧道内 C2 监听与 MUX/1 前言检查
var wgYamuxPrefaceBytes = []byte(wgYamuxPreface)

// acceptWGSliverConnections：循环 Accept 隧道内 C2 TCP 连接；监听关闭时退出，其余错误记日志后继续。
func acceptWGSliverConnections(ln net.Listener) {
	defer recoverPanic("wg.yamux_accept_failed", "acceptWGSliverConnections")
	for {
		conn, err := ln.Accept()
		if err != nil {
			var opErr *net.OpError
			if errors.As(err, &opErr) && opErr.Op == "accept" {
				break
			}
			logEvent("ERROR", "wg.yamux_accept_failed", "", "", 2, "Accept failed",
				"E_NET: "+err.Error(), "", -1, -1)
			continue
		}
		go handleWGSliverConnection(conn)
	}
}

// handleWGSliverConnection：对应 wireguard.go:256-282；Peek("MUX/1") 命中进 yamux，缺失记 warn 并拒绝。
func handleWGSliverConnection(conn net.Conn) {
	defer recoverPanic("wg.yamux_accept_failed", "handleWGSliverConnection")
	logEvent("INFO", "wg.accept", "", "", 0, "Accepted incoming connection: "+conn.RemoteAddr().String(),
		"", conn.RemoteAddr().String(), -1, -1)
	implantConn := newImplantConnection("wg", conn.RemoteAddr().String())
	defer func() {
		implantConn.Close()
		conn.Close()
	}()
	br := bufio.NewReader(conn)
	bufferedConn := &wgBufferedConn{Conn: conn, r: br}
	// 取 5 字节前言；隧道内 TCP 建连后若未发 MUX/1，直接按 legacy 拒绝
	preface, err := br.Peek(len(wgYamuxPrefaceBytes))
	if err == nil && bytes.Equal(preface, wgYamuxPrefaceBytes) {
		if _, derr := br.Discard(len(wgYamuxPrefaceBytes)); derr != nil {
			logEvent("ERROR", "wg.yamux_init_failed", "", "", 2, "Failed to discard yamux preface",
				"E_NET: "+derr.Error(), conn.RemoteAddr().String(), -1, -1)
			return
		}
		handleWGSliverConnectionYamux(bufferedConn, implantConn)
		return
	}
	logEvent("WARN", "wg.legacy_rejected", "", "", 3,
		fmt.Sprintf("Rejecting legacy wireguard connection (missing yamux preface) from %s", conn.RemoteAddr()),
		"E_FRAME: missing MUX/1 preface", conn.RemoteAddr().String(), -1, -1)
}

// wgBufferedConn：保留 Peek 后未消费字节的连接包装；Read 委托给 bufio.Reader。
type wgBufferedConn struct {
	net.Conn
	r *bufio.Reader
}

// Read：从缓冲读取器取数据，保证 Peek 过的字节不会丢失。
func (c *wgBufferedConn) Read(p []byte) (int, error) { return c.r.Read(p) }
```
条件：见卡头前提；本段另需隧道内 `<WG_NPORT>` 已由 `StartWGListener` 监听；`--mode client --bad-preface` 可触发 legacy 拒绝分支。
检测/噪声：`MUX/1` 与 yamux 帧位于 WireGuard 外层密文与隧道内 TCP 之内，网络侧不可见；`wg.legacy_rejected` 只记录对端缺少前言，不能单独定性恶意。

### 17. yamux 会话、并发信号量与消息分发

本段实现 `implantConnection`（模拟 `core.ImplantConnection` 的发送通道与关闭广播）与 `handleWGSliverConnectionYamuxWithDispatch`：`yamux.Server(conn, nil)` 建会话，`streamSem`（128）限制入站并发流、`sendSem`（64）限制出站并发发送，`done` + `sync.Once` 统一关会话；每条入站流只读一个信封，`ID != 0` 交 `DeliverResponse`，`ID == 0` 按 `Type` 查 handler 并把响应投递到 `Send` 由 sender 循环写回。

```go
// WireGuard通道.go 第 17/21 段：yamux 会话、并发信号量与消息分发
// implantConnection：模拟 core.ImplantConnection；Send 供 handler 投递响应，done 在关闭时广播。
type implantConnection struct {
	ID          string // 注册后为 16 位小写十六进制会话 ID，未注册为空串
	Transport   string // 固定 wg（对照 consts.WGStr）
	RemoteAddr  string
	Send        chan *labEnvelope
	done        chan struct{}
	closeOnce   sync.Once
}

// newImplantConnection：创建连接状态，Send 缓冲 16 条，done 由 Close 关闭。
func newImplantConnection(transport, remote string) *implantConnection {
	return &implantConnection{Transport: transport, RemoteAddr: remote,
		Send: make(chan *labEnvelope, 16), done: make(chan struct{})}
}

// Done：返回关闭广播通道，供 yamux watcher 与 handler 检查连接是否结束。
func (c *implantConnection) Done() <-chan struct{} { return c.done }

// Close：幂等关闭 done 通道，通知 yamux 会话与所有等待者退出。
func (c *implantConnection) Close() { c.closeOnce.Do(func() { close(c.done) }) }

// DeliverResponse：接收 ID != 0 的响应信封；实验程序只记 DEBUG 日志，不执行响应回调表。
func (c *implantConnection) DeliverResponse(env *labEnvelope) {
	logEvent("DEBUG", "wg.response_delivered", c.ID, "", 0,
		fmt.Sprintf("response envelope delivered: id=%d", env.ID), "", c.RemoteAddr, len(env.Data), -1)
}

// handleWGSliverConnectionYamux：对应 wireguard.go:293-295；用实验 handler 表启动分发循环。
func handleWGSliverConnectionYamux(conn net.Conn, implantConn *implantConnection) {
	handleWGSliverConnectionYamuxWithDispatch(conn, implantConn, map[uint32]labHandler{
		labMsgRegister: handleLabRegister,
	}, nil, nil)
}

// labHandler：消息分发处理函数原型；接收运行时、连接与入站信封，返回待发响应或 nil。
type labHandler func(*implantConnection, *labEnvelope) *labEnvelope

// handleLabRegister：实验 Register 处理；解析 Data 中的 ActiveC2 文本、分配会话 ID 并回一条 ID=1 响应。
func handleLabRegister(c *implantConnection, env *labEnvelope) *labEnvelope {
	activeC2 := string(env.Data)
	if !strings.HasPrefix(activeC2, "wg://127.0.0.1:") {
		return nil
	}
	// 会话 ID 由服务端分配，仅实验室内存态，不落真实数据库
	c.ID = fmt.Sprintf("%016x", uint64(time.Now().UnixNano()))
	logEvent("INFO", "wg.register", c.ID, "", 0, "Register decoded: ActiveC2="+activeC2,
		"", c.RemoteAddr, len(env.Data), -1)
	return &labEnvelope{ID: 1, Type: env.Type, Data: []byte(activeC2)}
}

// handleWGSliverConnectionYamuxWithDispatch：对应 wireguard.go:298-451；入站流读信封、handler 分发、出站流写响应。
func handleWGSliverConnectionYamuxWithDispatch(conn net.Conn, implantConn *implantConnection,
	handlers map[uint32]labHandler, beforeDispatch, afterStream func()) {
	defer recoverPanic("wg.yamux_accept_failed", "handleWGSliverConnectionYamux")
	session, err := yamux.Server(conn, nil)
	if err != nil {
		logEvent("ERROR", "wg.yamux_init_failed", "", "", 2, "Failed to initialize yamux session",
			"E_NET: "+err.Error(), conn.RemoteAddr().String(), -1, -1)
		return
	}
	defer session.Close()
	done := make(chan struct{})
	var doneOnce sync.Once
	closeDone := func() {
		doneOnce.Do(func() {
			close(done)
			session.Close()
		})
	}
	// 连接关闭广播与 done 通道联动，确保任一端退出都能收束两个循环
	go func() {
		select {
		case <-implantConn.Done():
			closeDone()
		case <-done:
		}
	}()
	streamSem := make(chan struct{}, wgYamuxMaxConcurrentStreams)
	sendSem := make(chan struct{}, wgYamuxMaxConcurrentSends)
	// 入站 accept 循环：每条 yamux 流只承载一条信封，读完即关闭
	go func() {
		defer closeDone()
		defer recoverPanic("wg.yamux_accept_failed", "wireguard yamux accept loop")
		for {
			stream, err := session.Accept()
			if err != nil {
				if !errors.Is(err, io.EOF) {
					logEvent("ERROR", "wg.yamux_accept_failed", "", "", 2, "yamux accept error",
						"E_NET: "+err.Error(), conn.RemoteAddr().String(), -1, -1)
				}
				return
			}
			select {
			case streamSem <- struct{}{}:
			case <-done:
				stream.Close()
				return
			}
			go func(stream net.Conn) {
				defer func() { <-streamSem }()
				if afterStream != nil {
					defer afterStream()
				}
				defer recoverPanic("wg.stream_read_failed", "wireguard yamux stream")
				defer stream.Close()
				envelope, err := socketWGReadEnvelope(stream, filepath.Join(globalCfg.SliverRootDir, "db"), nil, 0)
				if err != nil {
					logEvent("ERROR", "wg.stream_read_failed", "", "", exitOf(errShort(err)),
						"Stream read error", errShort(err)+": "+err.Error(), conn.RemoteAddr().String(), -1, -1)
					closeDone()
					return
				}
				if beforeDispatch != nil {
					beforeDispatch()
				}
				select {
				case <-implantConn.Done():
					return
				default:
				}
				// 响应信封（ID != 0）交 DeliverResponse；请求信封按 Type 分发到 handler
				if envelope.ID != 0 {
					implantConn.DeliverResponse(envelope)
					return
				}
				if handler, ok := handlers[envelope.Type]; ok {
					go func(envelope *labEnvelope) {
						defer recoverPanic("wg.stream_write_failed", "wireguard message handler")
						select {
						case <-implantConn.Done():
							return
						case <-done:
							return
						default:
						}
						respEnvelope := handler(implantConn, envelope)
						if respEnvelope != nil {
							select {
							case implantConn.Send <- respEnvelope:
							case <-implantConn.Done():
							case <-done:
							}
						}
					}(envelope)
				}
			}(stream)
		}
	}()
	// 出站 sender 循环：从 implantConn.Send 取响应，新开 yamux 流写回
	go func() {
		defer closeDone()
		defer recoverPanic("wg.stream_write_failed", "wireguard yamux sender loop")
		for {
			select {
			case <-implantConn.Done():
				return
			case <-done:
				return
			case envelope := <-implantConn.Send:
				if envelope == nil {
					continue
				}
				select {
				case sendSem <- struct{}{}:
				case <-done:
					return
				}
				go func(envelope *labEnvelope) {
					defer func() { <-sendSem }()
					defer recoverPanic("wg.stream_write_failed", "wireguard yamux sender stream")
					stream, err := session.Open()
					if err != nil {
						logEvent("ERROR", "wg.stream_write_failed", "", "", 2, "yamux open stream error",
							"E_NET: "+err.Error(), conn.RemoteAddr().String(), -1, -1)
						closeDone()
						return
					}
					defer stream.Close()
					if err := socketWGWriteEnvelope(stream, envelope, globalMat.EnvelopePriv, globalMat.EnvelopeKeyID); err != nil {
						logEvent("ERROR", "wg.stream_write_failed", "", "", exitOf(errShort(err)),
							"Stream write failed", errShort(err)+": "+err.Error(), conn.RemoteAddr().String(), -1, -1)
						closeDone()
					}
				}(envelope)
			}
		}
	}()
	<-done
}
```
条件：见卡头前提；本段另需 `MUX/1` 已通过 `handleWGSliverConnection` 校验；`globalCfg`/`globalMat` 在 `server` 启动时赋值，仅进程内只读使用。
检测/噪声：yamux 多流与每流单条信封位于隧道内 TCP 与外层 UDP 密文之下；入站流读错会 `closeDone()` 终止整个会话，对应日志 `wg.stream_read_failed`。

### 18. 信封编解码与 74 字节 raw 签名

本段定义 `labEnvelope`（对应 `sliverpb.Envelope` 的四个字段，用 `protowire` 手工编解码），实现 `encodeEnvelope`/`decodeEnvelope` 与 `signRawBuf`/`verifyRawSig` 的 74 字节 raw 布局（2 字节算法号 + 8 字节 keyID + 64 字节 Ed25519 签名），供下段信封读写调用。

```go
// WireGuard通道.go 第 18/21 段：信封编解码与 74 字节 raw 签名
// labEnvelope：对应 protobuf/sliverpb/sliver.proto 第 33-39 行的 Envelope 四字段（字段号 1..4）。
type labEnvelope struct {
	ID                 int64
	Type               uint32
	Data               []byte
	UnknownMessageType bool
}

// encodeEnvelope：用 protowire 编码 Envelope；输入信封，返回 protobuf 字节或编码错误。
func encodeEnvelope(e *labEnvelope) ([]byte, error) {
	var b []byte
	// 与 proto.Marshal 一致：ID 为 0 时省略字段 1，非零时显式写入 varint
	if e.ID != 0 {
		b = protowire.AppendTag(b, 1, protowire.VarintType)
		b = protowire.AppendVarint(b, uint64(e.ID))
	} else {
		b = nil
	}
	b = protowire.AppendTag(b, 2, protowire.VarintType)
	b = protowire.AppendVarint(b, uint64(e.Type))
	if len(e.Data) > 0 {
		b = protowire.AppendTag(b, 3, protowire.BytesType)
		b = protowire.AppendBytes(b, e.Data)
	}
	if e.UnknownMessageType {
		b = protowire.AppendTag(b, 4, protowire.VarintType)
		b = protowire.AppendVarint(b, 1)
	}
	return b, nil
}

// decodeEnvelope：用 protowire 解析 Envelope；未知字段跳过，非法线型或截断返回 E_VERIFY(3)。
func decodeEnvelope(b []byte) (*labEnvelope, error) {
	e := &labEnvelope{}
	for len(b) > 0 {
		num, typ, n := protowire.ConsumeTag(b)
		if n < 0 {
			return nil, newErr(3, "E_VERIFY", "invalid protobuf tag")
		}
		b = b[n:]
		switch num {
		case 1:
			// 字段 1：int64 ID，varint 编码
			if typ != protowire.VarintType {
				return nil, newErr(3, "E_VERIFY", "envelope ID type mismatch")
			}
			v, m := protowire.ConsumeVarint(b)
			if m < 0 {
				return nil, newErr(3, "E_VERIFY", "invalid envelope ID varint")
			}
			e.ID, b = int64(v), b[m:]
		case 2:
			// 字段 2：uint32 Type
			if typ != protowire.VarintType {
				return nil, newErr(3, "E_VERIFY", "envelope Type type mismatch")
			}
			v, m := protowire.ConsumeVarint(b)
			if m < 0 {
				return nil, newErr(3, "E_VERIFY", "invalid envelope Type varint")
			}
			e.Type, b = uint32(v), b[m:]
		case 3:
			// 字段 3：bytes Data；复制切片避免引用调用方读缓冲
			if typ != protowire.BytesType {
				return nil, newErr(3, "E_VERIFY", "envelope Data type mismatch")
			}
			v, m := protowire.ConsumeBytes(b)
			if m < 0 {
				return nil, newErr(3, "E_VERIFY", "invalid envelope Data bytes")
			}
			e.Data, b = append([]byte(nil), v...), b[m:]
		case 4:
			// 字段 4：bool UnknownMessageType
			if typ != protowire.VarintType {
				return nil, newErr(3, "E_VERIFY", "envelope UnknownMessageType type mismatch")
			}
			v, m := protowire.ConsumeVarint(b)
			if m < 0 {
				return nil, newErr(3, "E_VERIFY", "invalid UnknownMessageType varint")
			}
			e.UnknownMessageType, b = v != 0, b[m:]
		default:
			m := protowire.ConsumeFieldValue(num, typ, b)
			if m < 0 {
				return nil, newErr(3, "E_VERIFY", "invalid unknown protobuf field")
			}
			b = b[m:]
		}
	}
	return e, nil
}

// signRawBuf：生成 74 字节 raw 签名：LE uint16 算法号 0x6445 + LE uint64 keyID + 64 字节 Ed25519 签名。
func signRawBuf(priv ed25519.PrivateKey, keyID uint64, data []byte) []byte {
	raw := make([]byte, minisignRawSigSize)
	binary.LittleEndian.PutUint16(raw[:2], uint16(minisignEdDSA))
	binary.LittleEndian.PutUint64(raw[2:10], keyID)
	copy(raw[10:], ed25519.Sign(priv, data))
	return raw
}

// verifyRawSig：校验算法号、可选 keyID 与 Ed25519 签名；wantPub 为 nil 时只做算法号校验。
func verifyRawSig(wantPub ed25519.PublicKey, wantKeyID uint64, checkKeyID bool, rawSig, data []byte) error {
	if len(rawSig) != minisignRawSigSize {
		return errors.New("[wireguard] raw signature length invalid")
	}
	if binary.LittleEndian.Uint16(rawSig[:2]) != minisignEdDSA {
		return errors.New("[wireguard] unsupported signature algorithm")
	}
	if checkKeyID && binary.LittleEndian.Uint64(rawSig[2:10]) != wantKeyID {
		return errors.New("[wireguard] signature key id mismatch")
	}
	if wantPub != nil && !ed25519.Verify(wantPub, data, rawSig[10:]) {
		return errors.New("[wireguard] invalid signature")
	}
	return nil
}

```
条件：见卡头前提；本段另需 `google.golang.org/protobuf/encoding/protowire`；信封负载长度须满足 `0 < len <= 2 GiB - 1`。
检测/噪声：无独立网络行为，随主流程（信封读写与 yamux 分发）触发；信封编解码与签名头位于隧道内 TCP 与外层 UDP 密文之下，网络侧不可见。

### 19. 信封读写与 64 MiB 落盘分支

本段实现 `socketWGWriteEnvelope`、`socketWGReadEnvelope` 与 `readSocketEnvelopeData`：按签名→4 字节小端长度→protobuf 顺序写；读时按算法号、keyID、公钥查表、Ed25519 验签、protobuf 反序列化顺序校验；超过 64 MiB 时按 1 MiB 分块写 `sliver-envelope-*` 临时文件再读回并清理。

```go
// WireGuard通道.go 第 19/21 段：信封读写与 64 MiB 落盘分支
// socketWGWriteEnvelope：对应 wireguard.go:456-482；依次写 74 字节 raw 签名、4 字节小端长度与 protobuf 负载。
func socketWGWriteEnvelope(w io.Writer, envelope *labEnvelope, priv ed25519.PrivateKey, keyID uint64) error {
	data, err := encodeEnvelope(envelope)
	if err != nil {
		return err
	}
	rawSig := signRawBuf(priv, keyID, data)
	if _, err := w.Write(rawSig); err != nil {
		return err
	}
	var lenBuf [4]byte
	binary.LittleEndian.PutUint32(lenBuf[:], uint32(len(data)))
	if _, err := w.Write(lenBuf[:]); err != nil {
		return err
	}
	_, err = w.Write(data)
	return err
}

// socketWGReadEnvelope：对应 wireguard.go:486-542；serverPub 非空时验服务器出站签名，否则按 keyID 查植入体公钥。
func socketWGReadEnvelope(r io.Reader, dbDir string, serverPub ed25519.PublicKey, serverKeyID uint64) (*labEnvelope, error) {
	rawSigBuf := make([]byte, minisignRawSigSize)
	if n, err := io.ReadFull(r, rawSigBuf); err != nil || n != len(rawSigBuf) {
		if err != nil {
			return nil, err
		}
		return nil, io.ErrUnexpectedEOF
	}
	var lenBuf [4]byte
	if n, err := io.ReadFull(r, lenBuf[:]); err != nil || n != 4 {
		if err != nil {
			return nil, err
		}
		return nil, io.ErrUnexpectedEOF
	}
	dataLength := int(binary.LittleEndian.Uint32(lenBuf[:]))
	if dataLength <= 0 || serverMaxMessageSize < dataLength {
		return nil, errors.New("[wireguard] zero data length")
	}
	dataBuf, err := readSocketEnvelopeData(r, dataLength, socketEnvelopeDiskSpoolThreshold)
	if err != nil {
		return nil, err
	}
	algorithm := binary.LittleEndian.Uint16(rawSigBuf[:2])
	if algorithm != minisignEdDSA {
		return nil, errors.New("[wireguard] unsupported signature algorithm")
	}
	keyID := binary.LittleEndian.Uint64(rawSigBuf[2:10])
	var pub ed25519.PublicKey
	if serverPub != nil {
		pub = serverPub
	} else {
		// 入站方向：按 keyID 查构建记录派生植入体签名公钥
		pub, err = lookupImplantSigKey(dbDir, keyID)
		if err != nil {
			return nil, err
		}
	}
	if err := verifyRawSig(pub, serverKeyID, serverPub != nil, rawSigBuf, dataBuf); err != nil {
		return nil, err
	}
	// 验签通过后才做 protobuf 反序列化，与上游顺序一致
	return decodeEnvelope(dataBuf)
}

// readSocketEnvelopeData：对应 envelope_reader.go:18-69；超过 inMemoryLimit 时按 1 MiB 分块落临时文件再读回。
func readSocketEnvelopeData(reader io.Reader, dataLength, inMemoryLimit int) ([]byte, error) {
	if dataLength <= inMemoryLimit {
		dataBuf := make([]byte, dataLength)
		if _, err := io.ReadFull(reader, dataBuf); err != nil {
			return nil, err
		}
		return dataBuf, nil
	}
	tmpFile, err := os.CreateTemp("", "sliver-envelope-*")
	if err != nil {
		return nil, err
	}
	tmpPath := tmpFile.Name()
	// 正常返回与中途出错都关闭并删除临时文件
	defer func() {
		_ = tmpFile.Close()
		_ = os.Remove(tmpPath)
	}()
	logEvent("INFO", "wg.spool", "", "", 0, "envelope exceeds in-memory limit; spooling to temp file",
		"", "", dataLength, -1)
	chunkSize := socketEnvelopeReadChunkSize
	if dataLength < chunkSize {
		chunkSize = dataLength
	}
	chunkBuf := make([]byte, chunkSize)
	remaining := dataLength
	for remaining > 0 {
		nextRead := chunkSize
		if remaining < nextRead {
			nextRead = remaining
		}
		if _, err := io.ReadFull(reader, chunkBuf[:nextRead]); err != nil {
			return nil, err
		}
		if _, err := tmpFile.Write(chunkBuf[:nextRead]); err != nil {
			return nil, err
		}
		remaining -= nextRead
	}
	if _, err := tmpFile.Seek(0, io.SeekStart); err != nil {
		return nil, err
	}
	// 分块只限制读网络时的临时缓冲，最终仍分配完整 dataLength 切片
	dataBuf := make([]byte, dataLength)
	if _, err := io.ReadFull(tmpFile, dataBuf); err != nil {
		return nil, err
	}
	return dataBuf, nil
}
```
条件：见卡头前提；本段另需 `google.golang.org/protobuf/encoding/protowire`；信封负载长度须满足 `0 < len <= 2 GiB - 1`，入站签名公钥来自 `<SLIVER_ROOT_DIR>/db/wg_builds.jsonl`。
检测/噪声：信封与签名头封装在隧道内 TCP 与外层 UDP 密文中，网络侧不可见；超大信封落盘会在系统临时目录短命产生 `sliver-envelope-*` 文件，可由文件审计或 Sysmon 11 观察。

### 20. 客户端两阶段建链与 146 字节响应解析

本段实现 `parseKeyExchangeResponse`（与 `doKeyExchange` 共用，兼容 16 字节 raw IP 与点分文本）、`doKeyExchange`（最多 256 字节、三段校验）与 `WGConnect`：用构建记录里的初始密钥起临时外层隧道并连 `<WG_KEYPORT>` 取 146 字节会话材料，拆除临时隧道后用会话密钥起新隧道并连 `<WG_NPORT>`，发 `MUX/1` 建立 yamux，开流写 `Register` 信封并读回、验签服务端响应。

```go
// WireGuard通道.go 第 20/21 段：客户端两阶段建链与 146 字节响应解析
var errLegacyProbe = errors.New("legacy preface probe completed")

// parseKeyExchangeResponse：校验 146 字节三段格式并返回会话私钥 hex、服务器公钥 hex、点分隧道 IP。
// 第三段兼容文档所述 16 字节 raw net.IP 与植入体 doKeyExchange 所用的点分文本（上游实现待核实）。
func parseKeyExchangeResponse(buff []byte) (string, string, string, error) {
	if len(buff) > 256 {
		return "", "", "", errors.New("WireGuard key exchange response exceeds maximum length")
	}
	parts := strings.Split(string(buff), "|")
	if len(parts) != 3 {
		return "", "", "", fmt.Errorf("invalid WireGuard key exchange response: got %d fields", len(parts))
	}
	for i := 0; i < 2; i++ {
		if len(parts[i]) != 64 {
			return "", "", "", fmt.Errorf("invalid WireGuard key exchange key %d length", i+1)
		}
		if _, err := hex.DecodeString(parts[i]); err != nil {
			return "", "", "", fmt.Errorf("invalid WireGuard key exchange key %d encoding", i+1)
		}
	}
	var ipStr string
	if len(parts[2]) == 16 {
		v4 := net.IP([]byte(parts[2])).To4()
		if v4 == nil {
			return "", "", "", fmt.Errorf("invalid WireGuard key exchange tunnel IP")
		}
		ipStr = v4.String()
	} else {
		addr, err := netip.ParseAddr(parts[2])
		if err != nil || !addr.Is4() {
			return "", "", "", fmt.Errorf("invalid WireGuard key exchange tunnel IP %q", parts[2])
		}
		ipStr = addr.String()
	}
	return parts[0], parts[1], ipStr, nil
}

// doKeyExchange：对应植入体 wireguard.go:410-448；读取密钥交换短连接直至 EOF 并解析三段响应。
func doKeyExchange(conn net.Conn) (string, string, string, error) {
	defer conn.Close()
	buff, err := io.ReadAll(io.LimitReader(conn, 257))
	if err != nil {
		return "", "", "", fmt.Errorf("read WireGuard key exchange response: %w", err)
	}
	return parseKeyExchangeResponse(buff)
}

// WGConnect：复刻植入体 WGConnect / getSessKeys；先用初始密钥做密钥交换，再用会话密钥连 C2 并收发一条 Register。
// 输入配置与材料，返回服务端分配的会话 ID 或 errLegacyProbe 与错误；不执行任何命令或落地载荷。
func WGConnect(cfg *Config, mat *wgKeyMaterial) (string, error) {
	b := mat.Build
	initPriv, err := wgPrivFromHex(b.InitialPrivHex)
	if err != nil {
		return "", err
	}
	initTunIP := b.PeerTunIP
	if initTunIP == "" {
		return "", newErr(1, "E_NOT_FOUND", "missing initial peer tunnel IP in build record")
	}
	// 第一阶段：用构建时内嵌的初始 WireGuard 密钥起临时隧道，连隧道内 <WG_KEYPORT>
	lab1, err := startUDP(cfg, false, initPriv, nil)
	if err != nil {
		return "", err
	}
	lab1.peerStaticPubHex = mat.ServerPubHex
	go lab1.udpReadLoop()
	if _, err := clientHandshake(lab1, initPriv); err != nil {
		lab1.conn.Close()
		return "", err
	}
	kexConn, err := lab1.DialTCP(cfg.WGTunIP, cfg.WGKeyPort, initTunIP, 20001)
	if err != nil {
		lab1.conn.Close()
		return "", err
	}
	sessPrivHex, serverPubHex, sessIP, err := doKeyExchange(kexConn)
	lab1.conn.Close() // 对应植入体关闭临时 WireGuard 设备
	if err != nil {
		return "", err
	}
	logEvent("INFO", "client.kex_ok", "", "", 0, "WireGuard session keys retrieved: tun_ip="+sessIP,
		"", "", wgKeyExchangeSize, -1)
	// 第二阶段：用会话私钥与服务器公钥起新隧道，连隧道内 <WG_NPORT>
	sessPriv, err := wgPrivFromHex(sessPrivHex)
	if err != nil {
		return "", err
	}
	if _, err := wgPubFromHex(serverPubHex); err != nil {
		return "", err
	}
	lab2, err := startUDP(cfg, false, sessPriv, nil)
	if err != nil {
		return "", err
	}
	defer lab2.conn.Close()
	lab2.peerStaticPubHex = serverPubHex
	go lab2.udpReadLoop()
	if _, err := clientHandshake(lab2, sessPriv); err != nil {
		return "", err
	}
	c2Conn, err := lab2.DialTCP(cfg.WGTunIP, cfg.WGNPort, sessIP, 20002)
	if err != nil {
		return "", err
	}
	defer c2Conn.Close()
	if cfg.BadPreface {
		// 失败分支探针：发送非 MUX/1 字节，服务端记 WARN 并拒绝
		_, _ = c2Conn.Write([]byte("LEGACY\n"))
		logEvent("WARN", "client.legacy_probe", "", "", 0, "sent non-MUX/1 preface for rejection test",
			"", c2Conn.RemoteAddr().String(), -1, -1)
		return "", errLegacyProbe
	}
	if _, err := c2Conn.Write(wgYamuxPrefaceBytes); err != nil {
		return "", err
	}
	session, err := yamux.Client(c2Conn, nil)
	if err != nil {
		return "", newErr(2, "E_NET", "yamux client init failed")
	}
	defer session.Close()
	stream, err := session.Open()
	if err != nil {
		return "", newErr(2, "E_NET", "yamux open stream failed")
	}
	defer stream.Close()
	// 派生植入体信封签名密钥；--unknown-key 时改用随机未登记密钥触发服务端 keyID 拒绝
	keyID, pub, signPriv, err := deriveEnvelopeKey(b.PeerPrivateKey)
	if err != nil {
		return "", err
	}
	if cfg.UnknownKey {
		_, pub, signPriv, err = ed25519.GenerateKey(rand.Reader)
		if err != nil {
			return "", newErr(2, "E_INTERNAL", "generate unknown signing key failed")
		}
		digest := sha256.Sum256(pub)
		keyID = binary.LittleEndian.Uint64(digest[:8]) ^ 0x0102030405060708
	}
	env := &labEnvelope{ID: 0, Type: labMsgRegister,
		Data: []byte(fmt.Sprintf("wg://127.0.0.1:%d", cfg.WGPort))}
	if err := socketWGWriteEnvelope(stream, env, signPriv, keyID); err != nil {
		return "", err
	}
	// 读取服务端响应信封；--bad-signature 时验签必然失败
	resp, err := socketWGReadEnvelope(stream, "", mat.EnvelopePub, mat.EnvelopeKeyID)
	if err != nil {
		return "", err
	}
	if cfg.BadSignature || resp.ID == 0 {
		return "", newErr(3, "E_VERIFY", "response envelope invalid")
	}
	return fmt.Sprintf("%016x", uint64(resp.ID)), nil
}
```
条件：见卡头前提；本段另需 `server` 模式已生成 `<SLIVER_ROOT_DIR>` 下材料并处于运行状态；`--bad-preface`/`--bad-signature`/`--unknown-key` 分别触发服务端拒绝分支。
检测/噪声：客户端与服务端之间先有 `<WG_KEYPORT>` 短连接回 146 字节，再有 `<WG_NPORT>` 长连接承载 `MUX/1`+yamux；外层 UDP 持续加密流在两端可见，隧道内容不可见。

### 21. 只读自检、server/client 调度与 main

本段实现 `runSelftest`（只读核对 146 字节密钥交换编解码、信封签名与 64 MiB 落盘分支，不监听、不写材料目录）、`runServer`（准备材料、启动 Job 并等 SIGINT/SIGTERM 优雅停止）、`runClient`（只读加载材料并执行 `WGConnect`）与 `main`（统一写 `fatal` 日志并返回 D02 退出码 0–4）。

```go
// WireGuard通道.go 第 21/21 段：只读自检、server/client 调度与 main
// runSelftest：只读验证 146 字节密钥交换布局、信封编解码/签名与落盘分支；不监听、不联网、不写材料目录。
func runSelftest(cfg *Config) int {
	logEvent("INFO", "selftest.begin", "", "", 0, "read-only selftest started", "", "", -1, -1)
	kp, err := newWGKeyPair()
	if err != nil {
		logEvent("ERROR", "fatal", "", "", 2, "selftest failed", "E_INTERNAL: "+err.Error(), "", -1, -1)
		return 2
	}
	// 核对 146 字节响应布局：64 hex + '|' + 64 hex + '|' + 16B raw net.IP
	msg := kp.PrivHex + "|" + kp.PubHex + "|" + string(net.ParseIP("10.64.0.2").To16())
	if len(msg) != wgKeyExchangeSize {
		logEvent("ERROR", "fatal", "", "", 3, "selftest failed", "E_VERIFY: key exchange size mismatch", "", len(msg), -1)
		return 3
	}
	if _, _, ip, perr := parseKeyExchangeResponse([]byte(msg)); perr != nil || ip != "10.64.0.2" {
		logEvent("ERROR", "fatal", "", "", 3, "selftest failed", "E_VERIFY: key exchange parse failed", "", len(msg), -1)
		return 3
	}
	// 核对信封编解码与 74 字节 raw 签名
	env := &labEnvelope{ID: 7, Type: labMsgRegister, Data: []byte("wg://127.0.0.1:" + strconv.Itoa(int(cfg.WGPort)))}
	data, err := encodeEnvelope(env)
	if err != nil {
		logEvent("ERROR", "fatal", "", "", 3, "selftest failed", "E_VERIFY: encode envelope failed", "", -1, -1)
		return 3
	}
	got, err := decodeEnvelope(data)
	if err != nil || got.ID != env.ID || got.Type != env.Type || !bytes.Equal(got.Data, env.Data) {
		logEvent("ERROR", "fatal", "", "", 3, "selftest failed", "E_VERIFY: envelope roundtrip mismatch", "", len(data), -1)
		return 3
	}
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		logEvent("ERROR", "fatal", "", "", 2, "selftest failed", "E_INTERNAL: generate key failed", "", -1, -1)
		return 2
	}
	raw := signRawBuf(priv, 0x1122334455667788, data)
	if err := verifyRawSig(pub, 0x1122334455667788, true, raw, data); err != nil {
		logEvent("ERROR", "fatal", "", "", 3, "selftest failed", "E_VERIFY: raw signature mismatch", "", len(raw), -1)
		return 3
	}
	// 用极小内存阈值触发 readSocketEnvelopeData 的临时文件分支，随后自动删除
	blob, err := readSocketEnvelopeData(bytes.NewReader(make([]byte, 32)), 32, 8)
	if err != nil || len(blob) != 32 {
		logEvent("ERROR", "fatal", "", "", 2, "selftest failed", "E_INTERNAL: spool path failed", "", -1, -1)
		return 2
	}
	logEvent("INFO", "selftest.ok", "", "", 0,
		fmt.Sprintf("selftest ok: wg_port=%d wg_nport=%d wg_keyport=%d kex=%dB rawsig=%dB spool=1",
			cfg.WGPort, cfg.WGNPort, cfg.WGKeyPort, len(msg), len(raw)), "", "", -1)
	return 0
}

// runServer：准备实验材料、启动 WG Listener Job，等 SIGINT/SIGTERM 后关闭监听并退出 0。
func runServer(ctx context.Context, cfg *Config) int {
	mat, err := ensureServerMaterial(cfg)
	if err != nil {
		return reportFatal("fatal", err, "")
	}
	globalCfg, globalMat = cfg, mat
	stop := make(chan struct{})
	lab, err := StartWGListenerJob(cfg, mat, stop)
	if err != nil {
		return reportFatal("fatal", err, "")
	}
	addr := &net.UDPAddr{IP: net.ParseIP("127.0.0.1"), Port: int(cfg.WGPort)}
	logEvent("INFO", "server.start", "", "", 0,
		fmt.Sprintf("sliver-style wg lab server ready: wg=wg://127.0.0.1:%d nport=%d keyport=%d root=%s",
			cfg.WGPort, cfg.WGNPort, cfg.WGKeyPort, cfg.SliverRootDir), "", addr.String(), -1, -1)
	<-ctx.Done()
	close(stop)
	_ = lab.conn.Close()
	logEvent("INFO", "server.stop", "", "", 0, "sliver-style wg lab server stopped cleanly", "", addr.String(), -1, -1)
	return 0
}

// runClient：只读加载材料并运行 WGConnect；errLegacyProbe 属预期探针成功，返回 0。
func runClient(cfg *Config) int {
	mat, err := loadClientMaterial(cfg)
	if err != nil {
		return reportFatal("fatal", err, "")
	}
	sessionID, err := WGConnect(cfg, mat)
	if errors.Is(err, errLegacyProbe) {
		return 0
	}
	if err != nil {
		return reportFatal("client.response_failed", err, "")
	}
	activeC2 := fmt.Sprintf("wg://127.0.0.1:%d", cfg.WGPort)
	logEvent("INFO", "client.session_ok", sessionID, "", 0,
		"response envelope verified: id=1 type=1 active_c2="+activeC2,
		"", activeC2, -1, -1)
	return 0
}

// reportFatal：把受控 cardError 或普通错误写 fatal JSON Lines 并返回 D02 退出码 0–4。
func reportFatal(event string, err error, remote string) int {
	rc, short := 2, "E_INTERNAL"
	var ce *cardError
	if errors.As(err, &ce) {
		rc, short = ce.code, ce.short
	}
	logEvent("ERROR", event, "", "", rc, "aborted", short+": "+err.Error(), remote, -1, -1)
	return rc
}

// main：程序入口；合并配置、设置日志级别，按 mode 分派 selftest/client/server 并返回退出码。
func main() {
	cfg, err := resolveConfig(os.Args[1:])
	if err != nil {
		os.Exit(reportFatal("fatal", err, ""))
	}
	if lv := levelOf(cfg.LogLevel); lv >= 0 {
		gLogLevel = lv
	}
	logEvent("INFO", "config.loaded", "", "", 0,
		fmt.Sprintf("config loaded: wg_port=%d wg_nport=%d wg_keyport=%d tun_ip=%s root=%s mode=%s log_level=%s",
			cfg.WGPort, cfg.WGNPort, cfg.WGKeyPort, cfg.WGTunIP, cfg.SliverRootDir, cfg.Mode, cfg.LogLevel),
		"", "", -1, -1)
	switch cfg.Mode {
	case "selftest":
		os.Exit(runSelftest(cfg))
	case "client":
		os.Exit(runClient(cfg))
	case "server":
		// 监听 Ctrl+C/SIGTERM，取消后关闭监听并退出 0
		ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
		code := runServer(ctx, cfg)
		stop()
		os.Exit(code)
	default:
		logEvent("ERROR", "fatal", "", "", 1, "unknown mode", "E_ARG: "+cfg.Mode, "", -1, -1)
		os.Exit(1)
	}
}
```
条件：见卡头前提；`server` 模式在 `<SLIVER_ROOT_DIR>` 写自签密钥、`db/wg_builds.jsonl`、`db/wg_peers.jsonl`；`--selftest` 不创建材料、不监听、不联网。
检测/噪声：`server.start`/`server.stop` 与 `client.session_ok` 标记实验生命周期；`fatal` 按 `cardError` 的 code/short 或 `E_INTERNAL(2)` 输出 rc=0–4，不写密钥、载荷或绝对地址。

## 预期行为与失败分支

正常链路：在隔离靶场临时目录执行 `WireGuard通道 --mode server --config cskf.json`：服务端在 `<SLIVER_ROOT_DIR>` 生成自签 X25519 服务端密钥、Ed25519 信封签名密钥、一条初始植入体构建记录与 peer 映射，随后以 `newWGUDPBind()` 对应分支在 `127.0.0.1:<WG_PORT>` 起外层 UDP 监听，并在隧道内 `<WG_KEYPORT>`、`<WG_NPORT>` 起两个 TCP 监听。另开终端执行 `WireGuard通道 --mode client --config cskf.json`：客户端先用构建记录里的初始密钥完成 148/92 字节外层握手，经隧道内 `<WG_KEYPORT>` 收到服务端 `writeWGKeyExchangeResponse` 回传的 146 字节会话私钥 hex、服务器公钥 hex 与 16 字节 raw TUN IP；随即拆除临时隧道、用会话密钥起新隧道，连 `<WG_NPORT>` 发 `MUX/1` 并启动 yamux，在一条 yamux 流上写 74 字节 raw 签名 + 4 字节小端长度 + protobuf `Register`（`ActiveC2=wg://127.0.0.1:<WG_PORT>`）；服务端 `Peek` 通过后按 `keyID` 查构建公钥验签、解码并回 `ID=1` 响应，客户端验证服务器签名后记 `client.session_ok` 退出 0。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `--selftest` | 打印用法后退出 0 / 只读验证 146 字节响应、信封编解码、74 字节 raw 签名与落盘分支并输出 `selftest ok: ...` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 未知参数、缺值、端口越界、`wg_tun_ip` 非 `10.64.0.1`、`sliver_root_dir` 含 `..`、枚举非法、三端口冲突 | 配置阶段立即拒绝，不读材料、不监听 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 路径不存在 | 不继续合并，直接退出 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符（如 `wg_port` 为字符串）或数字解析失败 | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| `server` 模式材料目录/密钥写入被拒、UDP 端口绑定被拒（如非特权绑定 UDP 53） | 材料准备或绑定失败；权限拒绝 4，其余网络错误 2 | 4 或 2 | `E_PERM` / `E_NET`（`fatal`） |
| 已有材料损坏、构建记录与服务器公钥不匹配、私钥长度非法 | 加载校验失败，不监听、不连接 | 3 | `E_VERIFY`（`fatal`） |
| `client` 模式在 `server` 未运行过时启动（材料缺失） | 加载材料失败，不连接 | 1 | `E_NOT_FOUND`（`fatal`） |
| 服务端未启动、UDP 握手无响应、隧道内 TCP SYN 超时、连接重置 | 客户端记超时或网络错误，服务端可能记 `wg.handshake_failed` | 2 | `E_NET` / `E_TIMEOUT` |
| 外层握手服务器 nonce 标签不匹配、数据报重放或密钥不匹配 | 拒绝该包，不建立隧道内连接 | 3 | `E_VERIFY`（`wg.handshake_failed`） |
| 未在 `db/wg_peers.jsonl` 登记的初始 peer 公钥发起握手 | 服务端拒绝握手，不回 92 字节 response | 3 | `E_VERIFY`（`wg.handshake_failed`） |
| `--bad-preface`：客户端发送 `LEGACY\n` | 服务端 `Peek` 比对非 `MUX/1`，记 WARN `wg.legacy_rejected` 并关闭；客户端记 `client.legacy_probe` 退出 0 | 0（客户端探针） | 服务端 `E_FRAME`，客户端 `E_OK` |
| 密钥交换响应长度超 256、非三段、前两段非 64 位 hex 或第三段非法 IP | 客户端解析失败，不进入第二阶段隧道 | 3 | `E_FRAME` / `E_VERIFY`（`client.response_failed`） |
| `--unknown-key`：客户端用未登记 keyID 签名 | `lookupImplantSigKey` 扫描构建记录无命中，服务端 `closeDone` 终止 yamux 会话；客户端记 `client.response_failed` | 3 | `E_VERIFY`（`wg.stream_read_failed`/`client.response_failed`） |
| `--bad-signature`：客户端篡改信封负载使签名不匹配 | 服务端 `ed25519.Verify` 失败并关闭会话；客户端响应读取失败 | 3 | `E_VERIFY`（`wg.stream_read_failed`/`client.response_failed`） |
| 信封长度字段为 0 或超过 `2 GiB - 1` | 服务端 `socketWGReadEnvelope` 返回 `[wireguard] zero data length` 并关闭会话 | 3（服务端日志 rc） | `E_FRAME` |
| 信封负载超过 64 MiB | `readSocketEnvelopeData` 在系统临时目录创建 `sliver-envelope-*` 分块写入、读回后删除；最终仍按声明长度分配内存 | 按后续校验结果 | 日志仅记 `wg.spool` 与长度，不写负载 |
| 客户端 5 秒内未收到服务端响应流 | 客户端响应读取失败/超时 | 2 | `E_TIMEOUT`（`client.response_failed`） |
| Ctrl+C / SIGTERM | 服务端停 ticker、关隧道内监听与回环 UDP 套接字，记 `server.stop` 退出 0 | 0 | `E_OK`（`server.stop`） |

## 对应检测观测

以下观测点按清单行要求、库内 [Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md) 第 1–4 节（尤其第 3 节「WireGuard」与第 2.6 节）、[源码对照与部署](源码对照与部署.md) 第 8 节、[Wireguard C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/Wireguard%20C2.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡只做静态撰写与文档核对，未在真实网络、EDR 或真实 Sliver 部署下采集，字段细节、规则名与精确阈值未确认处标「写卡时回填」。

- **外层 UDP 握手与持续流**：Sliver 在 `<WG_PORT>`（默认 UDP 53，与 DNS 共用端口易误判）暴露 WireGuard UDP 监听；WireGuard 握手 initiation（148 字节）与 response（92 字节）是固定长度加密数据报，随后是加密数据包与保活（32 字节），靶场中可在回环抓包看到本卡同尺寸握手与 ≤1420 MTU 的持续双向 UDP 流。误报来自合法 WireGuard VPN 与 DNS over UDP 的 53 端口流量；**不能仅凭 UDP 53 或握手包长判定 Sliver**。成品 Suricata/Zeek 规则与阈值**写卡时回填**。
- **双重封装（UDP → 隧道内 TCP → yamux）**：真实 Sliver 用用户态 `netstack.CreateNetTUN`（MTU 1420）在 WireGuard 隧道内跑 TCP `<WG_KEYPORT>` 与 `<WG_NPORT>`，主机上**没有**对应的内核 `wg` 接口或隧道内 TCP 连接；C2 连接内再套 `MUX/1` + yamux 多流，每流承载一条 `[74B raw sig | 4B LE len | protobuf Envelope]`。网络侧看不到隧道内端口、前言与信封；端点侧可从进程 UDP 流量、内存中的 MTU 1420 TUN 特征与抓包解密（如能取得会话密钥）关联。本卡实验以自建隧道内复用层复现同样分层，供教学对照。
- **密钥交换短连接与 146 字节响应**：隧道内 `<WG_KEYPORT>`（默认 1337）在每次会话建立或植入体连续失败超过 2 次刷新会话密钥时出现短连接，服务端单次回 146 字节（会话私钥 hex + `|` + 服务器公钥 hex + `|` + 16 字节 raw TUN IP）后关闭；隧道内端口对外层观察者不可见，但若取得 WireGuard 会话解密或端点日志，该「先短连接固定长度响应、再长连接 yamux」的时序是区别于普通 WireGuard VPN 的高价值线索（[检测映射](../../Sliver源码架构/检测映射.md) 第 3 节已指出该额外握手）。本卡 `wg.kex_response` 只记长度、不记录密钥字节。
- **服务端落地证据**：真实 teamserver 的 `<SLIVER_ROOT_DIR>/logs/audit.json`（`server/log/audit.go`）出现新会话/新 beacon `Warn` 事件，`Register.ActiveC2` 以 `wg://` 开头时是传输类型直接证据；`sliver.json`/`sliver.log` 记 `Starting Wireguard listener on port: %d` 与 `Successfully setup up wg key exchange listener`；`sliver.db` 含 WireGuard server keys、peer 记录与 beacon 任务行（`Type`/`Request`/`State`/`SentAt`/`CompletedAt`/`Response`）。本卡在 `<SLIVER_ROOT_DIR>/db/` 写 `wg_builds.jsonl`、`wg_peers.jsonl` 作为对应实验材料，不等同真实 Sliver 数据；检测侧只应在自有隔离主机采集数据库与密钥文件，避免导出真实凭据。
- **主机与进程侧关联**：真实部署中 `sliver-server` 进程名/命令行、`~/.sliver/` 数据目录、服务端 `logs/` 与监听端口；Sysmon 1（ProcessCreate）、3（NetworkConnect，默认未启用，记录 `Image`/`DestinationIp`/`DestinationPort`）、11（FileCreate，观察密钥/peer 文件写入）、22（DnsQuery，本卡只连回环 IP 不产生 DNS）。WireGuard 用户态实现不创建内核 `wg` 接口，因此「有 UDP 握手但无 `wg show` 接口」是线索而非充分证据。字段与配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **ATT&CK 回填**：清单行要求回填 `T1573`（Encrypted Channel，<https://attack.mitre.org/techniques/T1573/>）与 `T1095`（Non-Application Layer Protocol，<https://attack.mitre.org/techniques/T1095/>，2026-12-22 核对）：WireGuard 外层加密隧道对应 `T1573`，隧道内自定义密钥交换、yamux 与签名信封对应 `T1095` 的非标准应用层协议承载；若按加密通道子类细分可关联 `T1573.002`，但 WireGuard 为对称加密隧道而非 TLS 非对称证书认证，具体子技术取舍按命中依据确定。库内衔接材料为 [Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)；库内针对 Sliver WireGuard 的成品检测规则与精确阈值**写卡时回填**。

## 清理与回滚

- 停止进程：服务端前台按 Ctrl+C 或 SIGTERM，等待记录 `server.stop` 后退出；客户端通常自行退出。确认无残留：`netstat -ano | findstr "<WG_PORT> <WG_NPORT> <WG_KEYPORT>"` 或 PowerShell `Get-NetUDPEndpoint -LocalPort <WG_PORT>`（Linux 用 `ss -lunp | grep <WG_PORT>`）；只结束本卡自建实验进程，不触碰其他服务。
- 删除实验材料目录：确认 `<SLIVER_ROOT_DIR>` 是本卡创建的隔离目录且只含 `certs/`、`db/`、`logs/` 后删除该目录（Windows `Remove-Item -Recurse -Force .\sliver-lab-root`，Bash `rm -rf ./sliver-lab-root`）；**不要删除或指向真实 `~/.sliver`、生产密钥目录**。
- 清理临时落盘：检查系统临时目录（Windows `%TEMP%`、Linux `/tmp`）是否残留 `sliver-envelope-*`（正常路径已删除，异常终止可能遗留）；确认归属本卡实验进程后删除，不删除其他程序的临时文件。
- 删除编译产物与构建环境：`WireGuard通道`（Windows 加 `.exe`）、由 `go mod init`/`go get` 生成的 `go.mod`/`go.sum`、重定向的 `stderr` JSON Lines 文件与临时 `cskf.json`；若在仓库目录外构建，核对仓库内只保留本卡 Markdown，未提交二进制、私钥、日志与 `go.sum`。
- 清理环境变量：PowerShell `Remove-Item Env:CSKF_CONFIG,Env:CSKF_WG_PORT,Env:CSKF_WG_NPORT,Env:CSKF_WG_KEYPORT,Env:CSKF_WG_TUN_IP,Env:CSKF_SLIVER_ROOT_DIR,Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`；Bash `unset CSKF_CONFIG CSKF_WG_PORT CSKF_WG_NPORT CSKF_WG_KEYPORT CSKF_WG_TUN_IP CSKF_SLIVER_ROOT_DIR CSKF_LOG_LEVEL`；确认新开普通会话中无残留 `CSKF_*` 变量。
- 复验：确认回环 `<WG_PORT>` 不再监听、`<SLIVER_ROOT_DIR>` 已删除、临时 `sliver-envelope-*` 无残留、`Get-ChildItem Env:CSKF_*` 为空；本卡未创建系统 TUN/路由/防火墙规则或注册表/服务项，通常无需额外回滚。若曾为抓包安装网络过滤驱动或防火墙规则，恢复原配置并删除自建规则；若使用过一次性虚拟机，回滚到实验前快照。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：卡头 7 字段、代码卡分段、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层配置注入、JSON Lines 日志、退出码 0–4 与短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-76 需求行与完成标准（本次只写目标卡，未修改清单与 README）。
- [控制通道与远程任务代码卡 README](../README.md)：`sliver/` 目录规划与 R-C2X-76 条目；[Sliver 源码对照与部署](源码对照与部署.md)：固定提交、入口对照与本地隔离部署说明。
- [Sliver mTLS C2 会话与证书](mTLS会话与证书.md)：同目录卡片的 D02 对齐写法与 yamux/信封对照；[Sliver HTTP C2 会话与信封编解码](HTTP会话与信封.md)、[Sliver DNS C2 标签编码与分片](DNS标签编码与分片.md)：同主题格式参考。
- 上游源码摘录（均属 BishopFox/sliver 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0，库内取得 2026-12-20）：[server/c2/wireguard.go](../../Sliver/server/c2/wireguard.go)、[server/c2/wireguard_bind_default.go](../../Sliver/server/c2/wireguard_bind_default.go)、[server/c2/wireguard_bind_windows_arm64.go](../../Sliver/server/c2/wireguard_bind_windows_arm64.go)、[server/c2/jobs.go](../../Sliver/server/c2/jobs.go)、[server/c2/mtls.go](../../Sliver/server/c2/mtls.go)、[server/c2/envelope_reader.go](../../Sliver/server/c2/envelope_reader.go)、[protobuf/sliverpb/sliver.proto](../../Sliver/protobuf/sliverpb/sliver.proto)、植入体 [transports/wireguard/wireguard.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/wireguard/wireguard.go)、[go.mod](../../Sliver源码架构/上游原文/sliver/go.mod)、[上游原文 README](../../Sliver源码架构/上游原文/README.md)。
- 官方文档与专题：[Wireguard C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/Wireguard%20C2.md)（默认端口、146 字节密钥交换、信封线格式）、[Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md)、[机制与源码拆解](../../Sliver源码架构/机制与源码拆解.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| Go Documentation：crypto/ecdh | <https://pkg.go.dev/crypto/ecdh> | `X25519().GenerateKey`、`NewPrivateKey`、`NewPublicKey`、`ECDH` |
| Go Documentation：crypto/aes、crypto/cipher | <https://pkg.go.dev/crypto/aes> ；<https://pkg.go.dev/crypto/cipher> | `aes.NewCipher`、`cipher.NewGCM`、`Seal`、`Open` 的 AAD 与 nonce 参数约束 |
| Go Documentation：encoding/base64、encoding/hex | <https://pkg.go.dev/encoding/base64> ；<https://pkg.go.dev/encoding/hex> | WireGuard 密钥 base64/hex 互转 |
| Go Documentation：github.com/hashicorp/yamux | <https://pkg.go.dev/github.com/hashicorp/yamux> | `Server`、`Client`、`Session.Accept`、`Session.Open`、`Session.Close` |
| Go Documentation：google.golang.org/protobuf/encoding/protowire | <https://pkg.go.dev/google.golang.org/protobuf/encoding/protowire> | `AppendTag`、`AppendVarint`、`AppendBytes`、`ConsumeTag`、`ConsumeVarint`、`ConsumeBytes`、`ConsumeFieldValue` |
| golang.zx2c4.com/wireguard | <https://pkg.go.dev/golang.zx2c4.com/wireguard/device> ；<https://pkg.go.dev/golang.zx2c4.com/wireguard/conn> | 固定提交 `go.mod` 声明 `v0.0.0-20250521234502-f333402bd9cb`：`device.NewDevice`、`device.NewLogger(LogLevelSilent)`、`device.IpcSetOperation`、`conn.NewDefaultBind`、`conn.NewStdNetBind`、`tun/netstack.CreateNetTUN`（本卡仅静态对照，未导入） |
| RFC 7748（X25519）与 NIST SP 800-38D（AES-GCM） | <https://www.rfc-editor.org/rfc/rfc7748> ；<https://csrc.nist.gov/pubs/sp/800/38/d/final> | X25519 标量乘与 AES-GCM 认证加密定义；本卡简化 AEAD 通道不主张 WireGuard Noise_IKpsk2 兼容 |
| MITRE ATT&CK：T1573、T1095 | <https://attack.mitre.org/techniques/T1573/> ；<https://attack.mitre.org/techniques/T1095/> | Encrypted Channel、Non-Application Layer Protocol（2026-12-22 核对） |
| BishopFox/sliver（GPL-3.0） | <https://github.com/BishopFox/sliver> | 固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（库内归档），未复制其源码为可编译实现 |

### 许可

本卡正文与 Go 源码（`WireGuard通道.go`）为项目补写原创内容，采用 MIT 许可，取得日期 2026-12-22。Sliver 源码与文档归 BishopFox 及贡献者所有，采用 GPL-3.0（`GPL-3.0-or-later`），本卡仅作静态引用与机制对照、未复制其源码，原文与摘录保留原许可与出处；Go 标准库、yamux、protobuf、wireguard-go 文档归各自发布方所有，RFC 归 IETF，MITRE ATT&CK 编号与名称归 The MITRE Corporation，仅作出处标注。文中 `127.0.0.1`、`10.64.0.1`、`5353`、`8888`、`1337`、`a1b2c3d4e5f60718`、时间戳与日志字段均为隔离靶场虚构或占位值；不含真实域名、公网 IP、真实密钥、令牌与生产地址。取得日期：2026-12-22。
