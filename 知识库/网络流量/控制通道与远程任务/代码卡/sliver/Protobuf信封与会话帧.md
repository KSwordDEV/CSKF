# Sliver Protobuf 信封与会话帧（R-C2X-80）
语言/运行时：Go 1.21+（单文件实验程序仅标准库与 `google.golang.org/protobuf v1.36.12`；静态对照的 Sliver 服务端与植入体为 Go，库内 `go.mod` 声明 `go 1.27.3`） ｜ 平台与架构：Linux/Windows/macOS（Go 跨平台；程序不监听端口，只读写本地文件） ｜ 依赖与版本：Go 1.21+ 标准库、`google.golang.org/protobuf v1.36.12`（与库内 Sliver 提交 `42770b9` 的 `go.mod` 一致）；重新生成 `.pb.go` 需 `protoc` 3.x 与 `protoc-gen-go`（库内未归档生成器，默认构建不调用 `protoc`）；静态对照 BishopFox/sliver 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（GPL-3.0，库内 2026-12-20 取得） ｜ 前提与权限：仅本地隔离靶场或本机离线学习；只读库内 `.proto` 与自造测试消息，不连真实 C2、不启动 Sliver、不执行载荷；写 `<ENVELOPE_FILE>` 需工作目录写权限（父目录由程序以 0700 创建、文件 0600） ｜ 动作：用动态描述符按 `.proto` 字段号重建 `Envelope`/`Register`/`BeaconRegister`/`BeaconTasks`/`SessionRegister`/`OpenSession`/`Ping`/`Request`/`Response`/`DNSMessage` 与 `DNSMessageType`，经 `proto.Marshal`/`proto.Unmarshal` 封装会话消息，按 mTLS/WireGuard 形态加“签名 + uint32 小端长度前缀”、按 HTTP 编码器形态做 gzip+Base64、按 DNS 形态把 `DNSMessage` 编码为 Base32 子域标签，并演示未知 `Type` 的 `UnknownMessageType` 回执 ｜ 占位符：`<MESSAGE_TYPE>`、`<ENVELOPE_ID>`、`<ENVELOPE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-80 的完整可构建 Go 1.21+ 单文件实验程序，源文件保存为 `Protobuf信封与会话帧.go`（UTF-8 无 BOM）。用途是在本机离线隔离环境复现 Sliver 的 protobuf `Envelope` 外层消息、会话控制消息（`Register`、`BeaconRegister`、`BeaconTasks`、`SessionRegister`、`OpenSession`、`Ping` 及公共 `Request`/`Response`）、DNS 侧 `DNSMessage` 的字段复用，并把 `proto.Marshal` 后的信封装入三种传输形态的帧：mTLS/WireGuard 的“签名 + uint32 小端长度前缀 + protobuf”、HTTP 的“gzip + Base64 编码器”和 DNS 的“`DNSMessage` → Base32 小写子域标签”。程序同时写出并回读 `<ENVELOPE_FILE>`，演示 `Envelope{ID, Type, Data, UnknownMessageType}` 的配对与未知类型回执，便于对照 `audit.json`、`sliver.db` 与流量侧长度/类型分布做检测练习。

- 只使用本机回环示例地址（`127.0.0.1:8888`、`mtls://127.0.0.1:8888`）与 RFC 2606 保留测试域（`c2.lab.test.`）；不写真实域名、公网 IP、真实令牌、私钥与任务载荷。程序不调用 `net.Dial`/`net.Listen`，只读写本地文件。
- 实验程序不导入 Sliver 服务端内部包、不启动 `sliver-server`/`sliver-client`，也不声称与真实 Sliver 逐字节互通：库内 `util/encoders` 未归档，本卡 HTTP 编码器用 Go 标准库 `compress/gzip` + `encoding/base64`；DNS 用 RFC 4648 标准 Base32；mTLS/WireGuard 帧用 42 字节“实验算法号 + keyID + HMAC-SHA256”签名头代替真实的 74 字节 minisign Ed25519 原始签名；动态描述符包名为 `labpb`（wire format 不含包名），`<MESSAGE_TYPE>` 的 1–6 是本卡自定的实验类型号，**真实 `sliverpb.MsgRegister` 等数值来自未归档的生成常量，待核实**。
- 上游事实以库内固定提交为准：[sliverpb/sliver.proto](../../Sliver/protobuf/sliverpb/sliver.proto)（`Envelope` 第 33–39 行、`BeaconTasks` 第 42–46 行、`Register` 第 49–68 行、`BeaconRegister` 第 70–76 行、`SessionRegister` 第 78–81 行、`OpenSession` 第 84–90 行、`Ping` 第 102–108 行）、[commonpb/common.proto](../../Sliver/protobuf/commonpb/common.proto)（`Request` 第 12–18 行、`Response` 第 23–28 行）、[dnspb/dns.proto](../../Sliver/protobuf/dnspb/dns.proto)（枚举第 5–16 行、`DNSMessage` 第 22–29 行）、[server/c2/mtls.go](../../Sliver/server/c2/mtls.go)（`socketWriteEnvelope`/`socketReadEnvelope` 第 341–427 行）、[server/c2/wireguard.go](../../Sliver/server/c2/wireguard.go)（第 500–541 行）、[server/c2/dns.go](../../Sliver/server/c2/dns.go)、官方说明 [mTLS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/mTLS%20C2.md)（第 26–59 行）、[任务模型与 Envelope](../../Sliver源码架构/拆解注释/任务模型与Envelope.md)、[Sliver 源码架构：机制与源码拆解](../../Sliver源码架构/机制与源码拆解.md) 第 3–5 节与 [Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md)。配置、日志、退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02），卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」，写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`Envelope` 是植入体与服务端之间唯一外层消息**。`Envelope{int64 ID = 1; uint32 Type = 2; bytes Data = 3; bool UnknownMessageType = 4}`（`sliver.proto:33-39`）。`ID` 由服务端 `EnvelopeID()` 以 8 字节 `crypto/rand` 小端解释为 `int64`，同步请求靠它把回包投递给 `Resp[reqID]` 里容量为 1 的 channel；`ID != 0` 时服务端按响应处理，迟到或重复回包会被丢弃。`Type` 不是 RPC 名手写常量，而是 `sliverpb.MsgNumber(req)` 从 protobuf 消息全名推导的整数；生成代码未随库内快照完整归档，**本卡 1–6 仅作实验映射，不可当作真实 Sliver 数值**。`Data` 是业务消息再序列化后的 protobuf 字节。响应信封通常只带 `ID` 与 `Data`（`Type` 保持 0），所以配对只看 `ID`；植入体遇到不认识的 `Type` 时在 `default` 分支回 `Envelope{ID: 原 ID, UnknownMessageType: true}`，上层据此返回未知消息类型错误而不是挂起（见 [任务模型与Envelope](../../Sliver源码架构/拆解注释/任务模型与Envelope.md) 第 3、5 节与 [机制与源码拆解](../../Sliver源码架构/机制与源码拆解.md) 第 3.3、3.5 节）。
2. **会话控制消息的字段职责**。`Register`（1 `Name`、2 `Hostname`、3 `Uuid`、4 `Username`、5 `Uid`、6 `Gid`、7 `Os`、8 `Arch`、9 `Pid`、10 `Filename`、11 `ActiveC2`、12 `Version`、13 `ReconnectInterval`、14 `ProxyURL`、16 `ConfigID`、17 `PeerID`、18 `Locale`、19 `Capabilities`，字段 15 保留未用）；`BeaconRegister{ID=1, Interval=2, Jitter=3, Register=4, NextCheckin=5}` 首次回连发送；`BeaconTasks{ID=1, repeated Envelope Tasks=2, NextCheckin=3}` 注意不是 `clientpb.BeaconTasks`，服务端返回时把待执行任务塞进 `Tasks`、植入体回报时把结果信封塞进 `Tasks`；`SessionRegister{ID=1, Register=2}`；`OpenSession{C2s=1, Delay=2, Response=8, Request=9}` 用于 beacon 切换成交互式 session；`Ping{Nonce=1, Response=8, Request=9}` 只是应用层往返，不是 ICMP。`Request`（9 号字段）与 `Response`（8 号字段）在多个消息里复用，是 `sliver.proto:15-29` 注释保留的编号约定。
3. **`commonpb.Request` / `Response` 是任务上下文**。`Request{bool Async=1, int64 Timeout=2, string BeaconID=8, string SessionID=9}`；`Response{string Err=1, bool Async=2, string BeaconID=8, string TaskID=9}`（`common.proto:12-28`）。`Err` 只在植入体向服务端回传错误时使用，错误文本来自目标主机，可能带路径/用户名，属于敏感信息；服务端 `getTimeout` 对小于 1 秒的 `Timeout` 取 30 秒下限，避免永不返回的等待。`Envelope.ID`、`Request.SessionID`、`BeaconTasks.ID`、`Response.TaskID` 是四套不同标识，不能与 D02 的 16 位十六进制 `session_id`/`task_id` 混为一谈；本卡日志只把 `Register.Uuid` 回填到 `session_id`。
4. **protobuf 线缆与动态描述符**。proto3 标量零值默认不编码、消息字段顺序不保证、解析器必须接受任意顺序与未知字段；`proto.Unmarshal` 保留未知字段到 unknown fields，不会静默报错。本卡为避免提交约 40 万字节的生成文件与引入 `protoc` 构建步骤，用 `descriptorpb.FileDescriptorProto` + `protodesc.NewFile` + `dynamicpb.NewMessage` 在运行时重建字段号与 wire type 与库内 `.proto` 一致的消息，再用 `proto.MarshalOptions{Deterministic:true}.Marshal` / `proto.Unmarshal` 编解码；`gofmt` 与 `go vet` 只检查本文件。若要用生成代码，可在隔离目录执行 `protoc -I Sliver/protobuf --go_out=. Sliver/protobuf/sliverpb/sliver.proto Sliver/protobuf/commonpb/common.proto Sliver/protobuf/dnspb/dns.proto`（需 `protoc-gen-go`，生成产物不提交）。
5. **mTLS/WireGuard 的“签名 + 长度前缀”帧**。库内 `socketWriteEnvelope`（`mtls.go:344-370`）先 `proto.Marshal(envelope)`，再写 74 字节 raw minisign 签名（`[alg uint16 LE][keyID uint64 LE][64B Ed25519 signature]`，`alg` 为 `0x6445` EdDSA，`minisign.RawSigSize=74`），再写 `uint32` 小端长度（只计 protobuf 负载）与负载；`socketReadEnvelope`（`mtls.go:374-427`）先读 74 字节、再读 4 字节长度，校验 `0 < dataLength <= ServerMaxMessageSize`（`(2 GiB)-1`），超 64 MiB 时由 `readSocketEnvelopeData` 落临时文件按 1 MiB 分块读，随后校验算法号、按 `keyID` 查植入体构建公钥并验证签名，最后 `proto.Unmarshal`。植入体签名密钥由 `sha256("env-signing-v1:" + peerPrivateKey)` 派生 Ed25519，`keyID = LE64(blake2b.Sum256(pub)[:8])`；WireGuard 监听器（`wireguard.go:500-541`）走同样的签名头 + 长度 + 信封格式。**本卡替身**：因为库内未归档 minisign 实现，实验帧改用 42 字节签名头 `[alg uint16 LE=0x4c01][keyID uint64 LE][HMAC-SHA256 32B]` + 同样的 4 字节小端长度 + 负载，密钥每次运行用 `crypto/rand` 生成、不落盘；算法号/`keyID`/HMAC 不符归 `E_VERIFY`，长度/截断归 `E_FRAME`。
6. **HTTP 编码器帧**。真实 Sliver HTTP 写入顺序是 `proto.Marshal` → 会话密钥加密（`SessionCtx.Encrypt`）→ `RandomEncoder` 随机选编码器（Base64/gzip 等）并编码 → HTTP 请求；读取逆序解码、解密、`proto.Unmarshal`。编码器编号在数据库 `resource_id` 表里动态生成，`util/encoders` 未归档，抓包只能看到编码后的高熵请求体/响应体。本卡使用 Go 标准库 `compress/gzip` + `encoding/base64` 演示“先压缩再编码、读取时先解码再解压”的顺序，**不做会话加密、不与真实 Sliver 互通**；更多 HTTP 细节见同目录 [HTTP会话与信封](HTTP会话与信封.md)。
7. **DNS 侧 `DNSMessage` 按类型复用字段**。`DNSMessage{DNSMessageType Type=1; uint32 ID=2; uint32 Start=3; uint32 Stop=4; uint32 Size=5; bytes Data=6}`，枚举 `NOP=0`、保留 1、`INIT=2`、`POLL=3`、`CLOSE=4`、`MANIFEST=6`、`DATA_TO_IMPLANT=7`、`DATA_FROM_IMPLANT=8`、`CLEAR=9`（`dns.proto:5-29`）。`ID` 低 24 位是 DNS 会话 ID、高 8 位是消息 ID；`DATA_FROM_IMPLANT` 用 `Start`/`Stop`/`Size`/`Data` 切片，`POLL` 只把 `Data` 当随机 nonce、`Start/Stop/Size` 留零，`MANIFEST` 用 `Size` 报待读长度，`INIT` 同时用 `Start/Stop/Size/Data` 累积握手材料。本卡把一个 `Envelope` 的序列化字节切成 16 字节片，逐片填入 `DATA_FROM_IMPLANT` 的 `Start/Stop/Size/Data`，每片 `proto.Marshal` 后 Base32 编码为小写标签（≤63 字符/标签）并拼接 `.c2.lab.test.`，总长 ≤254；Base32 编码器与边界细节见 [DNS标签编码与分片](DNS标签编码与分片.md)。
8. **与 D03/D04 的关系**。[D03 协议与帧格式约定](../协议与帧格式约定.md) 的自研信封是紧凑 UTF-8 JSON（`v/type/sid/tid/seq/total/enc/ts/data`）加长度前缀，[D04 server/API契约](../server/API契约.md) 用 `<AUTH_TOKEN>` 请求头；**Sliver 使用 protobuf 二进制 `Envelope` 与各传输自定义帧，两者不兼容**。本卡仅复用 D02 的占位符注入、JSON Lines 日志与退出码约定，不复用 D03 的信封字段，也不实现 D04 的认证头。
9. **明文 protobuf 在哪里可见**。`Envelope` 明文只存在于 mTLS/WireGuard 加密通道内层、HTTP 会话密钥+编码器内层或服务端/植入体进程内存；被动抓包在 mTLS 下只见 TLS 密文，在 WireGuard 下只见 UDP 密文，在 HTTP/DNS 下只见编码后的高熵字节。检测应落在可获得的元数据：`Type` 分布（解密后或服务端日志/数据库）、消息与帧长度分布、会话审计字段（`Register`/`Beacon`）与 DNS 查询名长度/标签结构；`UnknownMessageType=true` 表示版本或类型表不匹配，可能来自新旧版本共存或探测。
10. **本卡的实验替身边界**。`<MESSAGE_TYPE>` 1–6 对应 `Register`/`BeaconRegister`/`BeaconTasks`/`SessionRegister`/`OpenSession`/`Ping`，其他值触发 `UnknownMessageType` 分支并返回 `E_TYPE`；`Register.Uuid` 固定为 16 位小写十六进制 `a1b2c3d4e5f60718` 以便回填 D02 `session_id`；`BeaconRegister.ID`/`BeaconTasks.ID` 用 `b1b2c3d4e5f60718`、`Response.TaskID` 用 `0f1e2d3c4b5a6978`；`ActiveC2` 用 `mtls://127.0.0.1:8888`；日志、测试域名、文件路径均只用于隔离环境，不能把实验字节当作真实 Sliver 样本的 IOC。

## 配置、占位符与日志

占位符按 D02 第 2 节，本卡只列用到的五项；其中 `<CONFIG_FILE>` 与 `<LOG_LEVEL>` 沿用 D02 通用项，`<MESSAGE_TYPE>`、`<ENVELOPE_ID>`、`<ENVELOPE_FILE>` 是本卡清单指定的新增项（类型与默认值按本卡用途给出，D02 第 2 节与 D18 术语表的登记由维护者合并，本任务不改其他文件）：

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期默认（Go 变量） | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<MESSAGE_TYPE>` | uint32，默认 `1`，范围 0–4294967295；`1` Register、`2` BeaconRegister、`3` BeaconTasks、`4` SessionRegister、`5` OpenSession、`6` Ping，其余值走未知类型分支 | `message_type` | `CSKF_MESSAGE_TYPE` | `defaultMessageType`（`-X main.defaultMessageType` 不支持非字符串常量时以源码变量为准） | 写入 `Envelope.Type` 并选择载荷构造器；未知值触发 `UnknownMessageType` 回执 |
| `<ENVELOPE_ID>` | int64，默认 `1`，范围 int64 全值（0 表示不配对；真实 `EnvelopeID()` 为随机 8 字节） | `envelope_id` | `CSKF_ENVELOPE_ID` | `defaultEnvelopeID` | 写入 `Envelope.ID`，响应信封必须原样带回该 ID |
| `<ENVELOPE_FILE>` | path，默认 `./out/envelope.bin`，1–260 字符，禁止 `..` 段与目录结尾分隔符 | `envelope_file` | `CSKF_ENVELOPE_FILE` | `defaultEnvelopeFile` | 写出签名+长度前缀帧并从文件回读、验签、解码 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `defaultConfigPath` | 可选 JSON 配置，≤1 MiB、UTF-8 无 BOM、顶层对象、禁止重复键与尾随内容 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `defaultLogLevel` | JSON Lines 日志过滤阈值 |

本卡自有程序选项（命令行专有）：`--config <path>`、`--message-type <uint32>`、`--envelope-id <int64>`、`--envelope-file <path>`、`--log-level <LEVEL>`、`--selftest`（离线自检，不写 `<ENVELOPE_FILE>`，只写系统临时目录并删除）、`--help`/`-h`。合并顺序为 `命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值`（与 D02 第 3.2 节一致）；JSON 语法错、BOM、非 UTF-8、顶层非对象、重复键、空文件、超 1 MiB、尾随内容归 `E_JSON`（退出 3）；字段类型不符、环境变量数字解析失败归 `E_VERIFY`（退出 3）；`log_level` 非枚举、`envelope_file` 路径非法、显式配置文件不存在、命令行数字语法错归 `E_ARG`（退出 1）；读写被拒归 `E_PERM`（退出 4）。

隔离靶场 `cskf.json` 示例（合法 JSON，复制后用 `jq -e . cskf.json >/dev/null` 校验）：

```json
{
  "message_type": 1,
  "envelope_id": 1,
  "envelope_file": "./out/envelope.bin",
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；不含真实令牌、地址、私钥与主机信息；实验结束按「清理与回滚」删除配置与输出文件，不提交入库。
检测/噪声：读取配置与创建 `<ENVELOPE_FILE>` 父目录属本地文件操作；`config.loaded` 只记合并后的数值与路径，`config.unknown_fields` 只记未知字段名、不打印字段值。

日志按 D02 第 4 节写 `stderr` 的 JSON Lines（UTF-8 无 BOM，每行一个完整对象，≤4 KiB，不写 `null` 占位）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `sliver-proto-frame`）、`event`、`session_id`（16 位小写十六进制，未建立会话时写 `""`）、`task_id`（本卡用 `0f1e2d3c4b5a6978` 或无任务时 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选字段 `err`、`bytes`、`duration_ms`（本卡不写 `remote_addr`）。事件名：`config.loaded`、`config.unknown_fields`、`schema.loaded`、`envelope.marshal`、`envelope.write`、`envelope.verify`、`dispatch.response`、`dispatch.unknown_type`、`transport.frame`、`dns.frame`、`run.ok`、`selftest.begin`、`selftest.ok`、`fatal`。日志不打印完整 `Envelope.Data`、帧字节、测试密钥或载荷，只记长度与 SHA-256 前 8 位十六进制。

一条虚构的成功流程日志示例（时间戳、摘要前缀与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.100Z","level":"INFO","component":"sliver-proto-frame","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: message_type=1 envelope_id=1 envelope_file=./out/envelope.bin log_level=INFO selftest=false"}
{"ts":"2026-12-22T08:00:00.110Z","level":"INFO","component":"sliver-proto-frame","event":"schema.loaded","session_id":"","task_id":"","rc":0,"msg":"lab descriptors loaded: 10 messages (field numbers match sliver/common/dns .proto)"}
{"ts":"2026-12-22T08:00:00.120Z","level":"INFO","component":"sliver-proto-frame","event":"envelope.marshal","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"proto.Marshal Envelope ok: id=1 type=1(Register) data=164B sha256_prefix=8c1f0a2b","bytes":172}
{"ts":"2026-12-22T08:00:00.130Z","level":"INFO","component":"sliver-proto-frame","event":"envelope.write","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"signed length-prefix frame written: path=./out/envelope.bin bytes=218","bytes":218,"duration_ms":1}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"sliver-proto-frame","event":"envelope.verify","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"file frame verified and Envelope decoded: id=1 type=1(Register) data=164B unknown_type=false","bytes":172,"duration_ms":1}
{"ts":"2026-12-22T08:00:00.150Z","level":"INFO","component":"sliver-proto-frame","event":"dispatch.response","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"paired response envelope id=1 type=0 Response.Err=\"\" TaskID=0f1e2d3c4b5a6978","bytes":32}
{"ts":"2026-12-22T08:00:00.160Z","level":"INFO","component":"sliver-proto-frame","event":"transport.frame","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"HTTP encoder frame gzip+base64: plain=172B encoded=156B (lab stand-in for Sliver random encoder)","bytes":156}
{"ts":"2026-12-22T08:00:00.170Z","level":"INFO","component":"sliver-proto-frame","event":"dns.frame","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"DNS frame: envelope 172B -> 11 DATA_FROM_IMPLANT chunks -> 11 base32 query names (first len=75)","bytes":75}
{"ts":"2026-12-22T08:00:00.180Z","level":"INFO","component":"sliver-proto-frame","event":"run.ok","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"protobuf envelope and transport frames ok","bytes":172,"duration_ms":9}
{"ts":"2026-12-22T08:00:00.200Z","level":"WARN","component":"sliver-proto-frame","event":"dispatch.unknown_type","session_id":"","task_id":"","rc":3,"msg":"implant did not understand Type=9999; returned Envelope{ID:1, UnknownMessageType:true}","err":"E_TYPE: unknown message type"}
```
条件：日志重定向到仅当前用户可读写的受控文件，用完删除；每行可用 `jq -c .` 校验；示例中的会话/任务 ID、回环地址与摘要均为占位值，最后一条 `dispatch.unknown_type` 为 `--message-type 9999` 等未知类型分支的单独示意，不与前面的成功流程同时出现。
检测/噪声：日志是实验程序自产记录，不是系统遥测；按 `event`、`session_id`、`bytes` 与 `err` 对照抓包和 Sliver 服务端审计，`dispatch.unknown_type` 只说明本实验的类型表不认识该数值，真实环境需结合版本判断。

| 退出码 | 短码 | 本卡程序返回场景 |
| --- | --- | --- |
| 0 | `E_OK` | `--help`/`-h`；`--selftest` 全部断言通过；正常模式完成消息封包、落盘回读、验签、分发回执与三种传输帧往返 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、多余位置参数；`--message-type`/`--envelope-id` 语法错；`log_level` 非枚举；`envelope_file` 为空、超 260 字符、含 `..` 或以分隔符结尾；显式 `--config`/`CSKF_CONFIG` 不存在；回读 `<ENVELOPE_FILE>` 时文件不存在 |
| 2 | `E_INTERNAL` | `crypto/rand` 生成实验密钥失败、gzip 写入/关闭内部错误、创建系统临时文件失败；本卡无网络调用，不产生 `E_NET` |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_TYPE` | 配置 JSON 语法错/BOM/非 UTF-8/顶层非对象/重复键/空文件/超 1 MiB/尾随内容（`E_JSON`）；配置字段类型不符、环境变量数字解析失败、帧算法号/`keyID`/HMAC 不符、Base64/Base32 非法、响应 ID 或 Type 不符、自检断言失败（`E_VERIFY`）；proto 序列化/反序列化失败、帧过短、长度为 0 或越界、声明长度与实际不符、`Envelope.Data` 为空（`E_FRAME`）；收到 `UnknownMessageType=true` 或本实验类型表不认识 `<MESSAGE_TYPE>`（`E_TYPE`） |
| 4 | `E_PERM` | 配置、`<ENVELOPE_FILE>` 读取/写入/创建父目录被拒（`E_PERM`）；`Response.Err` 非空按远端错误归 `E_INTERNAL`（退出 2） |

构建：`go mod init cskf-protobuf-frame && go get google.golang.org/protobuf@v1.36.12 && go build -o Protobuf信封与会话帧 Protobuf信封与会话帧.go`（Go 1.21+；在隔离靶场临时目录执行，生成的 `go.mod`/`go.sum`、编译产物与缓存不提交；Windows 可加 `.exe` 后缀）。

校验：`gofmt -l Protobuf信封与会话帧.go`（应无输出）、`go vet Protobuf信封与会话帧.go`、`Protobuf信封与会话帧 --selftest`（纯内存与系统临时文件自检，不监听、不联网、不写 `<ENVELOPE_FILE>`，退出 0 表示通过）与 `jq -e . cskf.json >/dev/null`；正常模式可用 `Protobuf信封与会话帧 --config cskf.json` 在临时目录验证 `<ENVELOPE_FILE>` 落盘回读（结束后删除输出）。

## 代码单元

源码按职责分为 15 段，下方每段依次给出解析、代码块与紧邻的条件/检测说明；各段按源码顺序排列，去掉每个代码块首行段标注注释后按序拼合即得 `Protobuf信封与会话帧.go`。

### 1. 文件头、依赖、常量与 D02 错误/日志基础

本段给出文件用途边界、标准库与 `google.golang.org/protobuf` 依赖、实验消息类型号与 DNS 枚举常量、签名/长度帧常量，以及携带 D02 退出码的 `cardError` 与 JSON Lines 日志函数。日志固定写 `stderr`，`component` 为 `sliver-proto-frame`，按 `--log-level` 过滤；所有常量只用于本机离线实验。

```go
// Protobuf信封与会话帧.go 第 1/15 段：文件头、依赖、常量与 D02 错误/日志基础
// Sliver Protobuf 信封与会话帧实验程序（R-C2X-80）——仅用于已授权隔离靶场与本地离线学习。
// 对照库内 Sliver 提交 42770b9 的 sliver.proto / common.proto / dns.proto 与 server/c2/mtls.go、dns.go：
//   用动态描述符重建消息字段号，经 proto.Marshal / proto.Unmarshal 封装业务消息，
//   再演示签名+长度前缀、HTTP gzip+Base64 编码器、DNS Base32 子域三种传输帧。
// 输出：stdout 自检摘要；stderr JSON Lines 日志（D02 第 4 节）；<ENVELOPE_FILE> 落盘签名长度帧。
// 边界：不监听端口、不连网络、不启动 Sliver、不执行载荷；所有值只用回环与 RFC 2606 .test。
package main

import (
	"bytes"
	"compress/gzip"
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base32"
	"encoding/base64"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"time"
	"unicode/utf8"

	"google.golang.org/protobuf/proto"
	"google.golang.org/protobuf/reflect/protodesc"
	"google.golang.org/protobuf/reflect/protoreflect"
	"google.golang.org/protobuf/reflect/protoregistry"
	"google.golang.org/protobuf/types/descriptorpb"
	"google.golang.org/protobuf/types/dynamicpb"
)

const (
	componentName    = "sliver-proto-frame" // D02 日志 component 固定短名
	defaultConfigPath  = "./cskf.json"     // <CONFIG_FILE> 默认值
	defaultLogLevel    = "INFO"            // <LOG_LEVEL> 默认值
	defaultMessageType = uint32(1)         // <MESSAGE_TYPE> 默认 1 = 实验 Register
	defaultEnvelopeID  = int64(1)          // <ENVELOPE_ID> 默认 1
	defaultEnvelopeFile = "./out/envelope.bin" // <ENVELOPE_FILE> 默认输出路径
	maxConfigBytes     = 1 << 20            // D02 配置上限 1 MiB
	maxEnvelopeBytes   = 1048576            // 单条 Envelope protobuf 负载实验上限 1 MiB

	// 本卡自定的实验消息类型号，仅用于 Envelope.Type 与本地分发，不是真实 sliverpb.Msg* 常量。
	labMsgRegister        uint32 = 1 // Register
	labMsgBeaconRegister  uint32 = 2 // BeaconRegister
	labMsgBeaconTasks     uint32 = 3 // BeaconTasks
	labMsgSessionRegister uint32 = 4 // SessionRegister
	labMsgOpenSession     uint32 = 5 // OpenSession
	labMsgPing            uint32 = 6 // Ping

	// dnspb.DNSMessageType 枚举值，与库内 dns.proto 第 5-16 行一致；编号 1 被 reserved。
	dnsTypeNOP            uint32 = 0
	dnsTypeInit           uint32 = 2
	dnsTypePoll           uint32 = 3
	dnsTypeClose          uint32 = 4
	dnsTypeManifest       uint32 = 6
	dnsTypeDataToImplant  uint32 = 7
	dnsTypeDataFromImplant uint32 = 8
	dnsTypeClear          uint32 = 9

	// DNS 帧实验参数：RFC 2606 保留域 + 63 字符标签 + 254 字符展示长度上限 + 16 字节切片。
	labDNSDomain      = "c2.lab.test."
	labDNSMaxDomainLen = 254
	labDNSLabelLen    = 63
	labDNSChunkBytes  = 16

	// 实验签名帧：算法号 0x4c01（非 Sliver 的 minisign EdDSA 0x6445）+ 8B keyID + 32B HMAC-SHA256。
	labSigAlgHMACSHA256 uint16 = 0x4c01
	labSigKeyLen        = 32
	labSigHeaderLen     = 2 + 8 + labSigKeyLen // 42 字节
	labFrameLenPrefix   = 4                    // uint32 小端长度字段
)

// cardError 携带 D02 退出码（0-4）与错误短码（E_*），在 main 统一写 fatal 日志并决定退出码。
type cardError struct {
	code  int    // 进程退出码：0 成功、1 参数、2 网络/内部、3 校验、4 权限
	short string // D02 短码，如 E_FRAME、E_VERIFY、E_TYPE
	err   error  // 具体原因，不包含载荷与密钥
}

// Error 返回“短码: 原因”文本，便于写入 JSON Lines 的 err 字段。
func (e *cardError) Error() string { return e.short + ": " + e.err.Error() }

// Unwrap 让 errors.As/errors.Is 能取回底层错误，保留错误链。
func (e *cardError) Unwrap() error { return e.err }

// fail 构造带 D02 退出码与短码的错误；参数按 fmt.Errorf 格式化。
func fail(code int, short, format string, args ...any) *cardError {
	return &cardError{code: code, short: short, err: fmt.Errorf(format, args...)}
}

// errParts 从错误中取退出码与短码；非 cardError 默认归为内部错误（退出码 2）。
func errParts(err error) (int, string) {
	var ce *cardError
	if errors.As(err, &ce) {
		return ce.code, ce.short
	}
	return 2, "E_INTERNAL"
}

// logThreshold 为当前过滤阈值（levelRank 返回值），配置加载前默认 INFO。
var logThreshold = 1

// levelRank 把日志级别映射为可比较整数；非枚举返回 -1 供配置校验拒绝。
func levelRank(level string) int {
	switch level {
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

// sanitizeMsg 去掉换行并截断到 256 字节，保证每条日志是单行且不膨胀。
func sanitizeMsg(s string) string {
	s = strings.ReplaceAll(s, "\n", " ")
	s = strings.ReplaceAll(s, "\r", " ")
	if len(s) > 256 {
		s = s[:256]
	}
	return s
}

// logRecord 是 D02 第 4 节的 JSON Lines 单行结构；可选字段用指针以便省略而不是写 null。
type logRecord struct {
	TS         string `json:"ts"`         // RFC 3339 UTC 毫秒，带 Z
	Level      string `json:"level"`      // DEBUG/INFO/WARN/ERROR
	Component  string `json:"component"`  // 固定 sliver-proto-frame
	Event      string `json:"event"`      // 小写点分事件名
	SessionID  string `json:"session_id"` // 16 位小写十六进制或空串
	TaskID     string `json:"task_id"`    // 16 位小写十六进制或空串
	RC         int    `json:"rc"`         // 0-4 结果分类
	Msg        string `json:"msg"`        // 单行短句
	Err        string `json:"err,omitempty"`
	Bytes      *int64 `json:"bytes,omitempty"`
	DurationMS *int64 `json:"duration_ms,omitempty"`
}

// logEvent 按阈值写一条 JSON Lines 到 stderr；bytesN/durMS 传 -1 表示不写该可选字段。
func logEvent(level, event, sessionID, taskID string, rc int, msg, errStr string, bytesN, durMS int64) {
	rank := levelRank(level) // 未知级别按 INFO 处理，避免日志静默丢失
	if rank < 0 {
		rank = 1
	}
	if rank < logThreshold {
		return // 低于 <LOG_LEVEL> 的事件不写
	}
	rec := logRecord{
		TS:        time.Now().UTC().Format("2006-01-02T15:04:05.000Z"),
		Level:     level,
		Component: componentName,
		Event:     event,
		SessionID: sessionID,
		TaskID:    taskID,
		RC:        rc,
		Msg:       sanitizeMsg(msg),
		Err:       errStr,
	}
	// 可选数值字段只在调用方给出时写入；0 也允许出现，用于表达空载荷或零耗时。
	if bytesN >= 0 {
		v := bytesN
		rec.Bytes = &v
	}
	if durMS >= 0 {
		v := durMS
		rec.DurationMS = &v
	}
	raw, err := json.Marshal(rec) // JSON 编码失败或超过 4 KiB 时放弃该条，不破坏其余行
	if err != nil || len(raw) > 4096 {
		return
	}
	_, _ = os.Stderr.Write(append(raw, '\n'))
}

// fatalLog 记录配置/运行失败事件并返回 D02 退出码；err 字段始终带“短码: 原因”。
func fatalLog(event string, err error) int {
	code, short := errParts(err)
	detail := err.Error()
	if !strings.HasPrefix(detail, short+":") {
		detail = short + ": " + detail
	}
	logEvent("ERROR", "fatal", "", "", code, event, detail, -1, -1)
	return code
}
```

条件：见卡头前提；本段只定义常量、错误与日志函数，不读取配置、不写文件、不发网络请求。
检测/噪声：无独立行为，随主流程触发；日志只写 `stderr`，不包含载荷、密钥或真实地址。

### 2. 动态 protobuf 描述符（字段号与库内 `.proto` 对齐）

本段把 `sliver.proto`、`common.proto`、`dns.proto` 中本卡用到的消息写成 `FieldDescriptorProto` 规格，并用 `protodesc.NewFile` 构造一个无依赖的文件描述符。字段号、标量类型、`repeated` 标志与嵌套消息类型名逐项对照上游 `.proto`；包名设为 `labpb` 只为避免与真实 `sliverpb`/`commonpb`/`dnspb` 全名混淆，wire format 不携带包名。构造失败（描述符非法）返回 `E_VERIFY`。

```go
// Protobuf信封与会话帧.go 第 2/15 段：动态 protobuf 描述符（字段号与库内 .proto 对齐）
// fieldSpec 描述单个 protobuf 字段：名称、字段号、标量/枚举/消息类型与是否 repeated。
type fieldSpec struct {
	name     string
	num      int32
	typ      descriptorpb.FieldDescriptorProto_Type
	typeName string // 仅 TYPE_MESSAGE/TYPE_ENUM 使用，写成 ".labpb.<Message>" 全名
	repeated bool
}

// msgSpec 描述一条消息及其字段列表，供 buildLabFileDescriptor 统一转成 DescriptorProto。
type msgSpec struct {
	name   string
	fields []fieldSpec
}

// strF 构造 string 字段规格（proto3 wire type 2）。
func strF(name string, num int32) fieldSpec {
	return fieldSpec{name: name, num: num, typ: descriptorpb.FieldDescriptorProto_TYPE_STRING}
}

// bytesF 构造 bytes 字段规格（wire type 2）。
func bytesF(name string, num int32) fieldSpec {
	return fieldSpec{name: name, num: num, typ: descriptorpb.FieldDescriptorProto_TYPE_BYTES}
}

// boolF 构造 bool 字段规格（wire type 0）。
func boolF(name string, num int32) fieldSpec {
	return fieldSpec{name: name, num: num, typ: descriptorpb.FieldDescriptorProto_TYPE_BOOL}
}

// i32F 构造 int32 字段规格（Envelope 外的 Pid、Nonce 等）。
func i32F(name string, num int32) fieldSpec {
	return fieldSpec{name: name, num: num, typ: descriptorpb.FieldDescriptorProto_TYPE_INT32}
}

// i64F 构造 int64 字段规格（Envelope.ID、Timeout、Interval 等）。
func i64F(name string, num int32) fieldSpec {
	return fieldSpec{name: name, num: num, typ: descriptorpb.FieldDescriptorProto_TYPE_INT64}
}

// u32F 构造 uint32 字段规格（Envelope.Type、DNSMessage.ID/Start/Stop/Size）。
func u32F(name string, num int32) fieldSpec {
	return fieldSpec{name: name, num: num, typ: descriptorpb.FieldDescriptorProto_TYPE_UINT32}
}

// u64F 构造 uint64 字段规格（Register.Capabilities）。
func u64F(name string, num int32) fieldSpec {
	return fieldSpec{name: name, num: num, typ: descriptorpb.FieldDescriptorProto_TYPE_UINT64}
}

// enumF 构造枚举字段规格；typeName 指向 ".labpb.DNSMessageType"。
func enumF(name string, num int32, typeName string) fieldSpec {
	return fieldSpec{name: name, num: num, typ: descriptorpb.FieldDescriptorProto_TYPE_ENUM, typeName: typeName}
}

// msgF 构造嵌套消息字段规格；typeName 指向 ".labpb.Register" 等全名。
func msgF(name string, num int32, typeName string) fieldSpec {
	return fieldSpec{name: name, num: num, typ: descriptorpb.FieldDescriptorProto_TYPE_MESSAGE, typeName: typeName}
}

// repStrF 构造 repeated string 字段规格（OpenSession.C2s）。
func repStrF(name string, num int32) fieldSpec {
	return fieldSpec{name: name, num: num, typ: descriptorpb.FieldDescriptorProto_TYPE_STRING, repeated: true}
}

// repMsgF 构造 repeated message 字段规格（BeaconTasks.Tasks）。
func repMsgF(name string, num int32, typeName string) fieldSpec {
	return fieldSpec{name: name, num: num, typ: descriptorpb.FieldDescriptorProto_TYPE_MESSAGE, typeName: typeName, repeated: true}
}

// buildLabFileDescriptor 按库内 .proto 的字段号构造 labpb 文件描述符；失败返回 E_VERIFY。
func buildLabFileDescriptor() (protoreflect.FileDescriptor, error) {
	// 消息规格与 sliver.proto、common.proto、dns.proto 中本卡用到的定义逐字段对应，
	// 省略的只有消息尾部的无关字段；commonpb.Request/Response 与 dnspb.DNSMessage 复制同一字段号。
	specs := []msgSpec{
		{name: "Envelope", fields: []fieldSpec{
			i64F("ID", 1), u32F("Type", 2), bytesF("Data", 3), boolF("UnknownMessageType", 4),
		}},
		{name: "Request", fields: []fieldSpec{
			boolF("Async", 1), i64F("Timeout", 2), strF("BeaconID", 8), strF("SessionID", 9),
		}},
		{name: "Response", fields: []fieldSpec{
			strF("Err", 1), boolF("Async", 2), strF("BeaconID", 8), strF("TaskID", 9),
		}},
		{name: "Register", fields: []fieldSpec{
			strF("Name", 1), strF("Hostname", 2), strF("Uuid", 3), strF("Username", 4),
			strF("Uid", 5), strF("Gid", 6), strF("Os", 7), strF("Arch", 8),
			i32F("Pid", 9), strF("Filename", 10), strF("ActiveC2", 11), strF("Version", 12),
			i64F("ReconnectInterval", 13), strF("ProxyURL", 14), strF("ConfigID", 16),
			i64F("PeerID", 17), strF("Locale", 18), u64F("Capabilities", 19),
		}},
		{name: "BeaconRegister", fields: []fieldSpec{
			strF("ID", 1), i64F("Interval", 2), i64F("Jitter", 3),
			msgF("Register", 4, ".labpb.Register"), i64F("NextCheckin", 5),
		}},
		{name: "BeaconTasks", fields: []fieldSpec{
			strF("ID", 1), repMsgF("Tasks", 2, ".labpb.Envelope"), i64F("NextCheckin", 3),
		}},
		{name: "SessionRegister", fields: []fieldSpec{
			strF("ID", 1), msgF("Register", 2, ".labpb.Register"),
		}},
		{name: "OpenSession", fields: []fieldSpec{
			repStrF("C2s", 1), i64F("Delay", 2), msgF("Response", 8, ".labpb.Response"),
			msgF("Request", 9, ".labpb.Request"),
		}},
		{name: "Ping", fields: []fieldSpec{
			i32F("Nonce", 1), msgF("Response", 8, ".labpb.Response"), msgF("Request", 9, ".labpb.Request"),
		}},
		{name: "DNSMessage", fields: []fieldSpec{
			enumF("Type", 1, ".labpb.DNSMessageType"), u32F("ID", 2), u32F("Start", 3),
			u32F("Stop", 4), u32F("Size", 5), bytesF("Data", 6),
		}},
	}
	// 逐消息生成 DescriptorProto，proto3 统一用 LABEL_OPTIONAL，repeated 字段改为 LABEL_REPEATED。
	msgs := make([]*descriptorpb.DescriptorProto, 0, len(specs))
	for _, ms := range specs {
		dp := &descriptorpb.DescriptorProto{Name: proto.String(ms.name)}
		for _, fs := range ms.fields {
			label := descriptorpb.FieldDescriptorProto_LABEL_OPTIONAL
			if fs.repeated {
				label = descriptorpb.FieldDescriptorProto_LABEL_REPEATED
			}
			fdProto := &descriptorpb.FieldDescriptorProto{
				Name:   proto.String(fs.name),
				Number: proto.Int32(fs.num),
				Type:   fs.typ.Enum(),
				Label:  label.Enum(),
			}
			if fs.typeName != "" {
				fdProto.TypeName = proto.String(fs.typeName) // 必须带前导点，按文件内全名解析
			}
			dp.Field = append(dp.Field, fdProto)
		}
		msgs = append(msgs, dp)
	}
	// DNSMessageType 枚举：编号 1 在 dns.proto 中 reserved，这里同样不定义值 1。
	dnsEnum := &descriptorpb.EnumDescriptorProto{
		Name: proto.String("DNSMessageType"),
		Value: []*descriptorpb.EnumValueDescriptorProto{
			{Name: proto.String("NOP"), Number: proto.Int32(0)},
			{Name: proto.String("INIT"), Number: proto.Int32(2)},
			{Name: proto.String("POLL"), Number: proto.Int32(3)},
			{Name: proto.String("CLOSE"), Number: proto.Int32(4)},
			{Name: proto.String("MANIFEST"), Number: proto.Int32(6)},
			{Name: proto.String("DATA_TO_IMPLANT"), Number: proto.Int32(7)},
			{Name: proto.String("DATA_FROM_IMPLANT"), Number: proto.Int32(8)},
			{Name: proto.String("CLEAR"), Number: proto.Int32(9)},
		},
	}
	// 单个无 import 的文件：包名 labpb，语法 proto3；protoregistry.GlobalFiles 仅作为空依赖解析器。
	fdp := &descriptorpb.FileDescriptorProto{
		Name:        proto.String("cskf_lab_sliver.proto"),
		Package:     proto.String("labpb"),
		Syntax:      proto.String("proto3"),
		MessageType: msgs,
		EnumType:    []*descriptorpb.EnumDescriptorProto{dnsEnum},
	}
	fd, err := protodesc.NewFile(fdp, protoregistry.GlobalFiles)
	if err != nil {
		return nil, fail(3, "E_VERIFY", "build lab file descriptor: %v", err)
	}
	return fd, nil
}
```

条件：见卡头前提；本段是纯内存描述符构造，不读 `.proto` 文件、不调用 `protoc`、不产生网络或文件事件。
检测/噪声：无独立行为，随主流程（schema 加载）触发；描述符仅含字段号与类型，没有业务数据。

### 3. 描述符查找、消息实例与字段读写助手

本段封装 `dynamicpb` 的常用操作：按消息名创建动态消息、确定性 `proto.Marshal`、`proto.Unmarshal`、按字段名读写标量/字节/嵌套消息/`repeated` 列表，以及启动时加载全部消息描述符。所有 `proto.Marshal`/`proto.Unmarshal` 都集中在 `marshal`/`unmarshal` 两个方法，失败统一返回 `E_FRAME`，字段名写错会在开发自检中立即暴露。

```go
// Protobuf信封与会话帧.go 第 3/15 段：描述符查找、消息实例与字段读写助手
// schema 持有 labpb 文件描述符与“消息名 → MessageDescriptor”表，避免每次构造重复解析描述符。
type schema struct {
	file protoreflect.FileDescriptor
	msgs map[string]protoreflect.MessageDescriptor
}

// loadSchema 构造并索引全部 labpb 消息；描述符非法时返回 E_VERIFY。
func loadSchema() (*schema, error) {
	fd, err := buildLabFileDescriptor()
	if err != nil {
		return nil, err
	}
	s := &schema{file: fd, msgs: map[string]protoreflect.MessageDescriptor{}}
	list := fd.Messages() // 文件内消息按规格顺序排列，这里逐个登记名称
	for i := 0; i < list.Len(); i++ {
		md := list.Get(i)
		s.msgs[string(md.Name())] = md
	}
	return s, nil
}

// newMsg 按消息名创建空动态消息；未登记的消息名返回 E_VERIFY，属于编程错误。
func (s *schema) newMsg(name string) (*dynamicpb.Message, error) {
	md, ok := s.msgs[name]
	if !ok {
		return nil, fail(3, "E_VERIFY", "descriptor missing message %s", name)
	}
	return dynamicpb.NewMessage(md), nil
}

// marshal 用 Deterministic 选项执行 proto.Marshal，保证同消息多次编码字节一致便于比较与摘要。
func (s *schema) marshal(m proto.Message) ([]byte, error) {
	raw, err := proto.MarshalOptions{Deterministic: true}.Marshal(m)
	if err != nil {
		return nil, fail(3, "E_FRAME", "proto.Marshal: %v", err)
	}
	return raw, nil
}

// unmarshal 按消息名创建目标消息后执行 proto.Unmarshal；未知字段由 proto3 保留，损坏返回 E_FRAME。
func (s *schema) unmarshal(raw []byte, name string) (*dynamicpb.Message, error) {
	m, err := s.newMsg(name)
	if err != nil {
		return nil, err
	}
	if err := proto.Unmarshal(raw, m); err != nil {
		return nil, fail(3, "E_FRAME", "proto.Unmarshal %s: %v", name, err)
	}
	return m, nil
}

// fieldOf 按字段名取 FieldDescriptor；字段名均来自本卡固定字符串，找不到时返回 nil 会在 Set/Get 处 panic，由自检覆盖。
func fieldOf(m *dynamicpb.Message, name string) protoreflect.FieldDescriptor {
	return m.Descriptor().Fields().ByName(protoreflect.Name(name))
}

// setStr 写入 string 字段；proto3 零值即使写入也会在 Marshal 时省略。
func setStr(m *dynamicpb.Message, name, v string) {
	m.Set(fieldOf(m, name), protoreflect.ValueOfString(v))
}

// setBytes 写入 bytes 字段，供 Envelope.Data 与 DNSMessage.Data 使用。
func setBytes(m *dynamicpb.Message, name string, v []byte) {
	m.Set(fieldOf(m, name), protoreflect.ValueOfBytes(v))
}

// setBool 写入 bool 字段，供 Envelope.UnknownMessageType 与 Request/Response.Async 使用。
func setBool(m *dynamicpb.Message, name string, v bool) {
	m.Set(fieldOf(m, name), protoreflect.ValueOfBool(v))
}

// setI32 写入 int32 字段，如 Register.Pid、Ping.Nonce。
func setI32(m *dynamicpb.Message, name string, v int32) {
	m.Set(fieldOf(m, name), protoreflect.ValueOfInt32(v))
}

// setI64 写入 int64 字段，如 Envelope.ID、Timeout、NextCheckin。
func setI64(m *dynamicpb.Message, name string, v int64) {
	m.Set(fieldOf(m, name), protoreflect.ValueOfInt64(v))
}

// setU32 写入 uint32 字段，如 Envelope.Type、DNSMessage 的 ID/Start/Stop/Size。
func setU32(m *dynamicpb.Message, name string, v uint32) {
	m.Set(fieldOf(m, name), protoreflect.ValueOfUint32(v))
}

// setU64 写入 uint64 字段，如 Register.Capabilities。
func setU64(m *dynamicpb.Message, name string, v uint64) {
	m.Set(fieldOf(m, name), protoreflect.ValueOfUint64(v))
}

// setEnum 写入枚举字段；proto3 枚举以 int32 数值表示，DNSMessage.Type 使用它。
func setEnum(m *dynamicpb.Message, name string, v int32) {
	m.Set(fieldOf(m, name), protoreflect.ValueOfEnum(protoreflect.EnumNumber(v)))
}

// setMsg 写入嵌套消息字段；ValueOfMessage 要求子消息描述符与字段描述符一致。
func setMsg(m *dynamicpb.Message, name string, sub *dynamicpb.Message) {
	m.Set(fieldOf(m, name), protoreflect.ValueOfMessage(sub.ProtoReflect()))
}

// appendStr 向 repeated string 字段追加元素，如 OpenSession.C2s。
func appendStr(m *dynamicpb.Message, name, v string) {
	m.Mutable(fieldOf(m, name)).List().Append(protoreflect.ValueOfString(v))
}

// appendMsg 向 repeated message 字段追加消息，如 BeaconTasks.Tasks。
func appendMsg(m *dynamicpb.Message, name string, sub *dynamicpb.Message) {
	m.Mutable(fieldOf(m, name)).List().Append(protoreflect.ValueOfMessage(sub.ProtoReflect()))
}

// getStr 读取 string 字段；未设置时返回空串（proto3 默认值）。
func getStr(m *dynamicpb.Message, name string) string {
	return m.Get(fieldOf(m, name)).String()
}

// getBytes 读取 bytes 字段并复制一份，避免调用方修改动态消息内部缓冲。
func getBytes(m *dynamicpb.Message, name string) []byte {
	return append([]byte(nil), m.Get(fieldOf(m, name)).Bytes()...)
}

// getBool 读取 bool 字段；未设置时为 false。
func getBool(m *dynamicpb.Message, name string) bool {
	return m.Get(fieldOf(m, name)).Bool()
}

// getI32 读取有符号整数字段并转成 int32（protoreflect.Value.Int 返回 int64）。
func getI32(m *dynamicpb.Message, name string) int32 {
	return int32(m.Get(fieldOf(m, name)).Int())
}

// getI64 读取 int64 字段。
func getI64(m *dynamicpb.Message, name string) int64 {
	return m.Get(fieldOf(m, name)).Int()
}

// getU32 读取无符号整数字段并转成 uint32（protoreflect.Value.Uint 返回 uint64）。
func getU32(m *dynamicpb.Message, name string) uint32 {
	return uint32(m.Get(fieldOf(m, name)).Uint())
}

// getU64 读取 uint64 字段。
func getU64(m *dynamicpb.Message, name string) uint64 {
	return m.Get(fieldOf(m, name)).Uint()
}

// getEnum 读取枚举字段数值；未设置时为 0（NOP）。
func getEnum(m *dynamicpb.Message, name string) int32 {
	return int32(m.Get(fieldOf(m, name)).Enum())
}

// getMsg 读取嵌套消息字段；字段未出现时返回 nil，避免对无效消息取值。
func getMsg(m *dynamicpb.Message, name string) *dynamicpb.Message {
	f := fieldOf(m, name)
	if !m.Has(f) {
		return nil
	}
	sub, _ := m.Get(f).Message().Interface().(*dynamicpb.Message)
	return sub
}

// getList 读取 repeated 字段列表，供自检检查 Tasks/C2s 元素数量与内容。
func getList(m *dynamicpb.Message, name string) protoreflect.List {
	return m.Get(fieldOf(m, name)).List()
}
```

条件：见卡头前提；本段只操作内存中的动态消息，不读写磁盘、不联网。
检测/噪声：无独立行为，随主流程（消息构造、信封编解码、自检）触发。

### 4. 配置结构与严格 JSON 解析

本段定义合并后配置 `config`、默认值、严格 JSON 顶层对象解析（拒绝 BOM 由后续加载段做、重复顶层键、非对象顶层、尾随内容）、字段类型解码与 `<ENVELOPE_FILE>` 路径校验。JSON 语法类失败归 `E_JSON`（退出 3），字段类型不符或 `null` 归 `E_VERIFY`（退出 3），路径校验失败归 `E_ARG`（退出 1）；未知字段名收集到 `config.UnknownFields` 供加载后写 WARN 日志，不打印字段值。

```go
// Protobuf信封与会话帧.go 第 4/15 段：配置结构与严格 JSON 解析
// config 保存合并后的本卡配置；Selftest/Help/UnknownFields 不进入 JSON 层。
type config struct {
	MessageType   uint32   `json:"message_type"`
	EnvelopeID    int64    `json:"envelope_id"`
	EnvelopeFile  string   `json:"envelope_file"`
	LogLevel      string   `json:"log_level"`
	Selftest      bool     `json:"-"`
	Help          bool     `json:"-"`
	UnknownFields []string `json:"-"`
}

// defaultConfig 返回 D02 与卡头约定的隔离靶场默认值。
func defaultConfig() config {
	return config{
		MessageType:  defaultMessageType,
		EnvelopeID:   defaultEnvelopeID,
		EnvelopeFile: defaultEnvelopeFile,
		LogLevel:     defaultLogLevel,
	}
}

// envOr 读取非空环境变量，空字符串视为未设置以便回退到下一层。
func envOr(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

// parseStrictObject 只接受顶层 JSON 对象，拒绝重复键、嵌套语法错误与尾随内容，返回键顺序供未知字段日志。
func parseStrictObject(raw []byte) (map[string]json.RawMessage, []string, error) {
	dec := json.NewDecoder(bytes.NewReader(raw))
	tok, err := dec.Token()
	if err != nil {
		return nil, nil, fail(3, "E_JSON", "json syntax: %v", err)
	}
	delim, ok := tok.(json.Delim)
	if !ok || delim != '{' {
		return nil, nil, fail(3, "E_JSON", "top-level JSON must be an object")
	}
	fields := map[string]json.RawMessage{}
	var order []string
	for dec.More() {
		kt, err := dec.Token() // 逐键读取，保持原始顺序
		if err != nil {
			return nil, nil, fail(3, "E_JSON", "json key: %v", err)
		}
		key, ok := kt.(string)
		if !ok {
			return nil, nil, fail(3, "E_JSON", "json key is not a string")
		}
		if _, dup := fields[key]; dup {
			return nil, nil, fail(3, "E_JSON", "duplicate JSON key %q", key) // D02 要求拒绝重复键
		}
		var val json.RawMessage
		if err := dec.Decode(&val); err != nil {
			return nil, nil, fail(3, "E_JSON", "json value for %q: %v", key, err)
		}
		fields[key] = val
		order = append(order, key)
	}
	if _, err := dec.Token(); err != nil { // 消费右花括号
		return nil, nil, fail(3, "E_JSON", "json closing brace: %v", err)
	}
	if _, err := dec.Token(); err != io.EOF { // 对象之后不允许第二段 JSON 或其它文本
		return nil, nil, fail(3, "E_JSON", "trailing data after JSON object")
	}
	return fields, order, nil
}

// decodeField 把指定键的原始 JSON 解到目标字段；null 与类型不符均按 E_VERIFY 处理。
func decodeField(fields map[string]json.RawMessage, name string, target any) error {
	raw, ok := fields[name]
	if !ok {
		return nil // 缺失字段保留默认值或前层值
	}
	if bytes.Equal(bytes.TrimSpace(raw), []byte("null")) {
		return fail(3, "E_VERIFY", "config field %s must not be null", name)
	}
	if err := json.Unmarshal(raw, target); err != nil {
		return fail(3, "E_VERIFY", "config field %s has wrong type: %v", name, err)
	}
	return nil
}

// applyJSONConfig 解析配置对象并写入 cfg，同时收集未识别字段名（只记名不记值）。
func applyJSONConfig(raw []byte, cfg *config) error {
	fields, order, err := parseStrictObject(raw)
	if err != nil {
		return err
	}
	// 先逐字段解码，类型不符立即失败，不把错误类型静默留在配置里。
	if err := decodeField(fields, "message_type", &cfg.MessageType); err != nil {
		return err
	}
	if err := decodeField(fields, "envelope_id", &cfg.EnvelopeID); err != nil {
		return err
	}
	if err := decodeField(fields, "envelope_file", &cfg.EnvelopeFile); err != nil {
		return err
	}
	if err := decodeField(fields, "log_level", &cfg.LogLevel); err != nil {
		return err
	}
	known := map[string]bool{"message_type": true, "envelope_id": true, "envelope_file": true, "log_level": true}
	for _, k := range order {
		if !known[k] {
			cfg.UnknownFields = append(cfg.UnknownFields, k)
		}
	}
	return nil
}

// validateEnvelopeFile 校验 <ENVELOPE_FILE>：1-260 字符、非目录、不含 ".." 路径段。
func validateEnvelopeFile(p string) error {
	p = strings.TrimSpace(p)
	if p == "" {
		return fail(1, "E_ARG", "envelope_file is empty")
	}
	if len(p) > 260 {
		return fail(1, "E_ARG", "envelope_file length %d exceeds 260", len(p))
	}
	if strings.HasSuffix(p, "/") || strings.HasSuffix(p, "\\") {
		return fail(1, "E_ARG", "envelope_file must name a file, not a directory")
	}
	for _, seg := range strings.FieldsFunc(filepath.ToSlash(p), func(r rune) bool { return r == '/' }) {
		if seg == ".." {
			return fail(1, "E_ARG", "envelope_file must not contain '..'")
		}
	}
	return nil
}
```

条件：见卡头前提；本段只做内存解析与字符串校验，不读配置文件、不访问文件系统。
检测/噪声：无独立行为，随主流程（配置加载）触发；未知字段只记录名称，不记录值。

### 5. 配置加载：命令行、JSON、环境变量合并与校验

本段实现 D02 第 3 节的加载流程：解析命令行与 `--config`/`CSKF_CONFIG` 路径，按显式/默认规则读取配置文件（默认文件不存在时跳过文件层；显式指定或不可读时退出 1，权限拒绝退出 4），拒绝空文件、超 1 MiB、BOM、非 UTF-8，再按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值` 合并，最后校验日志级别枚举与 `<ENVELOPE_FILE>` 路径。环境变量数字解析失败归 `E_VERIFY`（退出 3），命令行数字语法错与非枚举值归 `E_ARG`（退出 1）。

```go
// Protobuf信封与会话帧.go 第 5/15 段：配置加载（命令行、JSON、环境变量合并与校验）
// parseUint32Flag 解析命令行 uint32 十进制参数，语法错按 E_ARG 返回。
func parseUint32Flag(flagName, v string) (uint32, error) {
	n, err := strconv.ParseUint(v, 10, 32)
	if err != nil {
		return 0, fail(1, "E_ARG", "%s: %v", flagName, err)
	}
	return uint32(n), nil
}

// parseI64Flag 解析命令行 int64 十进制参数，语法错按 E_ARG 返回。
func parseI64Flag(flagName, v string) (int64, error) {
	n, err := strconv.ParseInt(v, 10, 64)
	if err != nil {
		return 0, fail(1, "E_ARG", "%s: %v", flagName, err)
	}
	return n, nil
}

// loadConfig 解析命令行、JSON、环境变量并完成校验；返回最终配置或携带 D02 退出码的错误。
func loadConfig(args []string) (config, error) {
	fs := flag.NewFlagSet("protobuf-frame", flag.ContinueOnError)
	fs.SetOutput(io.Discard) // 用法错误由本函数统一转成 E_ARG，不打印 flag 默认文本
	configPath := fs.String("config", envOr("CSKF_CONFIG", defaultConfigPath), "JSON config path")
	msgTypeFlag := fs.String("message-type", "", "override <MESSAGE_TYPE>")
	envIDFlag := fs.String("envelope-id", "", "override <ENVELOPE_ID>")
	envFileFlag := fs.String("envelope-file", "", "override <ENVELOPE_FILE>")
	logLevelFlag := fs.String("log-level", "", "override <LOG_LEVEL>")
	selftestFlag := fs.Bool("selftest", false, "run offline self-test")
	helpFlag := fs.Bool("help", false, "show usage")
	hFlag := fs.Bool("h", false, "show usage")
	if err := fs.Parse(args); err != nil {
		return config{}, fail(1, "E_ARG", "flag parse: %v", err)
	}
	if fs.NArg() > 0 { // 不接受位置参数，避免误传路径或真实地址
		return config{}, fail(1, "E_ARG", "unexpected positional argument: %s", fs.Arg(0))
	}
	cfg := defaultConfig()
	cfg.Selftest = *selftestFlag
	cfg.Help = *helpFlag || *hFlag
	// 显式配置路径：命令行 --config 或非空 CSKF_CONFIG；显式指定但文件不存在时退出 1。
	cliConfig := false
	fs.Visit(func(f *flag.Flag) {
		if f.Name == "config" {
			cliConfig = true
		}
	})
	explicit := cliConfig || os.Getenv("CSKF_CONFIG") != ""
	raw, err := os.ReadFile(*configPath)
	if err == nil {
		if len(raw) == 0 {
			return config{}, fail(3, "E_JSON", "config file is empty")
		}
		if len(raw) > maxConfigBytes {
			return config{}, fail(3, "E_JSON", "config file exceeds 1 MiB")
		}
		if bytes.HasPrefix(raw, []byte{0xEF, 0xBB, 0xBF}) {
			return config{}, fail(3, "E_JSON", "config file has UTF-8 BOM")
		}
		if !utf8.Valid(raw) {
			return config{}, fail(3, "E_JSON", "config file is not valid UTF-8")
		}
		if err := applyJSONConfig(raw, &cfg); err != nil {
			return config{}, err
		}
	} else if explicit || !os.IsNotExist(err) {
		if errors.Is(err, os.ErrPermission) {
			return config{}, fail(4, "E_PERM", "read config %s: %v", *configPath, err)
		}
		if explicit {
			return config{}, fail(1, "E_ARG", "read config %s: %v", *configPath, err)
		}
		return config{}, fail(1, "E_ARG", "read config %s: %v", *configPath, err)
	}
	// 环境变量层：空字符串视为未设置，数字解析失败归 E_VERIFY（D02 第 3.2 节第 4 步）。
	if v := os.Getenv("CSKF_MESSAGE_TYPE"); v != "" {
		n, err := strconv.ParseUint(v, 10, 32)
		if err != nil {
			return config{}, fail(3, "E_VERIFY", "CSKF_MESSAGE_TYPE: %v", err)
		}
		cfg.MessageType = uint32(n)
	}
	if v := os.Getenv("CSKF_ENVELOPE_ID"); v != "" {
		n, err := strconv.ParseInt(v, 10, 64)
		if err != nil {
			return config{}, fail(3, "E_VERIFY", "CSKF_ENVELOPE_ID: %v", err)
		}
		cfg.EnvelopeID = n
	}
	if v := os.Getenv("CSKF_ENVELOPE_FILE"); v != "" {
		cfg.EnvelopeFile = v
	}
	if v := os.Getenv("CSKF_LOG_LEVEL"); v != "" {
		cfg.LogLevel = v
	}
	// 命令行层优先于环境变量与 JSON 字段。
	if *msgTypeFlag != "" {
		n, err := parseUint32Flag("--message-type", *msgTypeFlag)
		if err != nil {
			return config{}, err
		}
		cfg.MessageType = n
	}
	if *envIDFlag != "" {
		n, err := parseI64Flag("--envelope-id", *envIDFlag)
		if err != nil {
			return config{}, err
		}
		cfg.EnvelopeID = n
	}
	if *envFileFlag != "" {
		cfg.EnvelopeFile = *envFileFlag
	}
	if *logLevelFlag != "" {
		cfg.LogLevel = *logLevelFlag
	}
	cfg.LogLevel = strings.ToUpper(strings.TrimSpace(cfg.LogLevel))
	if levelRank(cfg.LogLevel) < 0 {
		return config{}, fail(1, "E_ARG", "log_level %q not in DEBUG/INFO/WARN/ERROR", cfg.LogLevel)
	}
	if err := validateEnvelopeFile(cfg.EnvelopeFile); err != nil {
		return config{}, err
	}
	return cfg, nil
}
```

条件：见卡头前提；配置读取只访问 `--config`/`CSKF_CONFIG` 指定或默认的本地 `cskf.json`，不存在且非显式时跳过文件层。
检测/噪声：正常运行时只产生一次配置文件读取；`config.loaded` 只记合并结果，未知字段名通过 `config.unknown_fields` WARN 记录，不打印字段值。

### 6. 会话控制消息构造（`Register`、Beacon 族、`OpenSession`、`Ping`、`Request`/`Response`）

本段按 `sliver.proto` 与 `common.proto` 的字段构造本卡六类会话消息的基础构件：`Register` 填写主机名/用户/系统等测试值并把 `ActiveC2` 设为回环 `mtls://127.0.0.1:8888`；`BeaconRegister` 嵌套 `Register` 并带 `Interval`/`Jitter`/`NextCheckin`；`BeaconTasks` 用 `repeated Envelope` 放任务，演示服务端下发与植入体回传结果的共用容器；`SessionRegister`、`OpenSession`、`Ping` 复用 `commonpb.Request`/`Response` 的 9/8 号字段。所有字段值仅为隔离靶场占位，不写真实主机信息。

```go
// Protobuf信封与会话帧.go 第 6/15 段：会话控制消息构造（Register/Beacon 族/OpenSession/Ping/Request/Response）
const (
	labSessionID = "a1b2c3d4e5f60718" // 16 位小写十六进制，回填 D02 session_id 与 Register.Uuid
	labBeaconID  = "b1b2c3d4e5f60718" // 实验 beacon 标识，BeaconRegister/BeaconTasks.ID 共用
	labTaskID    = "0f1e2d3c4b5a6978" // 实验任务标识，写入 Response.TaskID 与日志 task_id
	labActiveC2  = "mtls://127.0.0.1:8888" // 仅本机回环示例，不得换成真实 C2 地址
	labPid       = int32(1234)             // 占位 PID，仅用于演示字段编码
)

// buildRegister 构造 Register：字段覆盖任务清单列出的 Name/Hostname/Uuid/Username/Os/Arch/Pid/ActiveC2/Version/ConfigID/PeerID/Capabilities 等。
func (s *schema) buildRegister() (*dynamicpb.Message, error) {
	reg, err := s.newMsg("Register")
	if err != nil {
		return nil, err
	}
	// 字段 1-8：名称、主机名、UUID、用户与系统架构；均为自造测试值。
	setStr(reg, "Name", "lab-implant")
	setStr(reg, "Hostname", "lab-host")
	setStr(reg, "Uuid", labSessionID)
	setStr(reg, "Username", "lab-user")
	setStr(reg, "Uid", "1000")
	setStr(reg, "Gid", "1000")
	setStr(reg, "Os", "windows")
	setStr(reg, "Arch", "amd64")
	// 字段 9-12：PID、可执行文件名、当前传输 URL、植入体版本。
	setI32(reg, "Pid", labPid)
	setStr(reg, "Filename", "lab-implant")
	setStr(reg, "ActiveC2", labActiveC2)
	setStr(reg, "Version", "1.0.0-lab")
	// 字段 13-19：重连间隔、代理、配置 ID、对端 ID、区域与能力位（1|2 = BOF_V1|TUNNEL_TERMINAL_V1）。
	setI64(reg, "ReconnectInterval", 60)
	setStr(reg, "ProxyURL", "")
	setStr(reg, "ConfigID", "cskf-lab-config")
	setI64(reg, "PeerID", 0)
	setStr(reg, "Locale", "en-US")
	setU64(reg, "Capabilities", 1|2)
	return reg, nil
}

// buildRequest 构造 commonpb.Request：Async/Timeout 与 BeaconID（字段 8）/SessionID（字段 9）。
func (s *schema) buildRequest(beaconID, sessionID string, async bool, timeout int64) (*dynamicpb.Message, error) {
	req, err := s.newMsg("Request")
	if err != nil {
		return nil, err
	}
	setBool(req, "Async", async)
	setI64(req, "Timeout", timeout)
	if beaconID != "" {
		setStr(req, "BeaconID", beaconID)
	}
	if sessionID != "" {
		setStr(req, "SessionID", sessionID)
	}
	return req, nil
}

// buildResponse 构造 commonpb.Response：Err（字段 1）/Async/BeaconID（8）/TaskID（9）。
func (s *schema) buildResponse(errMsg, beaconID, taskID string, async bool) (*dynamicpb.Message, error) {
	resp, err := s.newMsg("Response")
	if err != nil {
		return nil, err
	}
	if errMsg != "" {
		setStr(resp, "Err", errMsg)
	}
	setBool(resp, "Async", async)
	if beaconID != "" {
		setStr(resp, "BeaconID", beaconID)
	}
	if taskID != "" {
		setStr(resp, "TaskID", taskID)
	}
	return resp, nil
}

// buildBeaconRegister 构造 BeaconRegister：ID/Interval/Jitter 与嵌套 Register、NextCheckin（字段 4、5）。
func (s *schema) buildBeaconRegister(reg *dynamicpb.Message) (*dynamicpb.Message, error) {
	m, err := s.newMsg("BeaconRegister")
	if err != nil {
		return nil, err
	}
	setStr(m, "ID", labBeaconID)
	setI64(m, "Interval", 60)
	setI64(m, "Jitter", 20)
	setMsg(m, "Register", reg) // 嵌套消息字段，字段 4
	setI64(m, "NextCheckin", 1766380800)
	return m, nil
}

// buildPing 构造 Ping：Nonce 字段 1，并可选嵌入 Request（9）/Response（8）。
func (s *schema) buildPing(nonce int32, req, resp *dynamicpb.Message) (*dynamicpb.Message, error) {
	m, err := s.newMsg("Ping")
	if err != nil {
		return nil, err
	}
	setI32(m, "Nonce", nonce)
	if resp != nil {
		setMsg(m, "Response", resp)
	}
	if req != nil {
		setMsg(m, "Request", req)
	}
	return m, nil
}

// buildBeaconTasks 构造 BeaconTasks：ID、repeated Envelope Tasks（字段 2）与 NextCheckin（字段 3）。
func (s *schema) buildBeaconTasks(tasks []*dynamicpb.Message, nextCheckin int64) (*dynamicpb.Message, error) {
	m, err := s.newMsg("BeaconTasks")
	if err != nil {
		return nil, err
	}
	setStr(m, "ID", labBeaconID)
	for _, task := range tasks {
		appendMsg(m, "Tasks", task) // 每个任务是一条完整的 sliverpb.Envelope
	}
	setI64(m, "NextCheckin", nextCheckin)
	return m, nil
}

// buildSessionRegister 构造 SessionRegister：ID（会话标识）与嵌套 Register（字段 2）。
func (s *schema) buildSessionRegister(reg *dynamicpb.Message) (*dynamicpb.Message, error) {
	m, err := s.newMsg("SessionRegister")
	if err != nil {
		return nil, err
	}
	setStr(m, "ID", labSessionID)
	setMsg(m, "Register", reg)
	return m, nil
}

// buildOpenSession 构造 OpenSession：C2s 列表、Delay、Response（8）与 Request（9）。
func (s *schema) buildOpenSession(req, resp *dynamicpb.Message) (*dynamicpb.Message, error) {
	m, err := s.newMsg("OpenSession")
	if err != nil {
		return nil, err
	}
	appendStr(m, "C2s", labActiveC2) // 仅回环示例地址，供 beacon 切换交互式 session 的教学演示
	setI64(m, "Delay", 0)
	if resp != nil {
		setMsg(m, "Response", resp)
	}
	if req != nil {
		setMsg(m, "Request", req)
	}
	return m, nil
}

// buildPingPayload 组装完整 Ping 消息：Nonce=31337（Sliver mTLS 心跳同款数值）并带 Request/Response。
func (s *schema) buildPingPayload() (*dynamicpb.Message, error) {
	req, err := s.buildRequest(labBeaconID, labSessionID, false, 30)
	if err != nil {
		return nil, err
	}
	resp, err := s.buildResponse("", labBeaconID, labTaskID, false)
	if err != nil {
		return nil, err
	}
	return s.buildPing(31337, req, resp)
}
```

条件：见卡头前提；本段只构造内存中的测试消息，`ActiveC2` 与 `C2s` 固定为回环地址，不触发连接或命令执行。
检测/噪声：无独立行为，随主流程（信封封装与自检）触发；构造出的消息序列化后才在内存/帧中使用，不落地真实主机信息。

### 7. 按 `<MESSAGE_TYPE>` 选择业务消息与类型名映射

本段把实验 `<MESSAGE_TYPE>`（1–6）映射到具体构造器：已知类型返回消息实例与消息名，未知类型返回 `(nil, "", nil)`，让上层生成空 `Data` 的 `Envelope` 并在分发时走 `UnknownMessageType` 分支。`BeaconTasks` 构造时内嵌两条 `Envelope{ID: 101/102, Type: 6(Ping), Data: Ping 序列化字节}` 作为 `Tasks`，体现 `sliverpb.BeaconTasks.Tasks` 与 `sliverpb.Envelope` 的嵌套关系；`messageNameForType` 同时供日志与分发器复用，避免两处映射不一致。

```go
// Protobuf信封与会话帧.go 第 7/15 段：按 MESSAGE_TYPE 选择业务消息与类型名映射
// buildControlMessage 按实验类型号构造对应业务消息；未知类型返回 (nil, "", nil) 由上层走 UnknownMessageType。
func (s *schema) buildControlMessage(msgType uint32) (*dynamicpb.Message, string, error) {
	switch msgType {
	case labMsgRegister:
		m, err := s.buildRegister()
		return m, "Register", err
	case labMsgBeaconRegister:
		reg, err := s.buildRegister()
		if err != nil {
			return nil, "", err
		}
		m, err := s.buildBeaconRegister(reg)
		return m, "BeaconRegister", err
	case labMsgBeaconTasks:
		// BeaconTasks 内嵌两条 Envelope 任务：ID=101/102、Type=6(Ping)、Data=Ping 序列化字节。
		ping, err := s.buildPingPayload()
		if err != nil {
			return nil, "", err
		}
		pingRaw, err := s.marshal(ping)
		if err != nil {
			return nil, "", err
		}
		env101, err := s.makeEnvelope(101, labMsgPing, pingRaw, false)
		if err != nil {
			return nil, "", err
		}
		env102, err := s.makeEnvelope(102, labMsgPing, pingRaw, false)
		if err != nil {
			return nil, "", err
		}
		m, err := s.buildBeaconTasks([]*dynamicpb.Message{env101, env102}, 1766380800)
		return m, "BeaconTasks", err
	case labMsgSessionRegister:
		reg, err := s.buildRegister()
		if err != nil {
			return nil, "", err
		}
		m, err := s.buildSessionRegister(reg)
		return m, "SessionRegister", err
	case labMsgOpenSession:
		req, err := s.buildRequest(labBeaconID, labSessionID, false, 30)
		if err != nil {
			return nil, "", err
		}
		resp, err := s.buildResponse("", labBeaconID, "", false)
		if err != nil {
			return nil, "", err
		}
		m, err := s.buildOpenSession(req, resp)
		return m, "OpenSession", err
	case labMsgPing:
		m, err := s.buildPingPayload()
		return m, "Ping", err
	default:
		return nil, "", nil // 未知 Type：不构造 Data，交给分发器返回 UnknownMessageType
	}
}

// messageNameForType 返回实验类型号对应的消息名；未知类型返回 ("", false)。
func messageNameForType(t uint32) (string, bool) {
	switch t {
	case labMsgRegister:
		return "Register", true
	case labMsgBeaconRegister:
		return "BeaconRegister", true
	case labMsgBeaconTasks:
		return "BeaconTasks", true
	case labMsgSessionRegister:
		return "SessionRegister", true
	case labMsgOpenSession:
		return "OpenSession", true
	case labMsgPing:
		return "Ping", true
	default:
		return "", false
	}
}
```

条件：见卡头前提；本段只在内存中按实验类型号分派构造器与消息名，不写文件、不联网；`BeaconTasks` 内嵌任务 ID 为实验占位值 101/102。
检测/噪声：无独立行为，随主流程（信封构造、分发与自检）触发；未知类型返回空构造，不执行任何真实任务。

### 8. `Envelope` 封装/解析与 `DNSMessage` 字段复用

本段封装 `sliverpb.Envelope` 的构造与解析（`ID`/`Type`/`Data`/`UnknownMessageType`），并构造 DNS 侧 `DNSMessage` 的 `INIT`/`POLL`/`MANIFEST`/`DATA_TO_IMPLANT`/`DATA_FROM_IMPLANT` 形态，演示同一组字段按 `Type` 复用：`DATA_FROM_IMPLANT` 用 `Start`/`Stop`/`Size`/`Data`，`POLL` 只把 `Data` 当 nonce 而 `Start/Stop/Size` 为零，`MANIFEST` 用 `Size` 报长度，`INIT` 同时用偏移与数据。`ID` 按 dns.proto 注释组合为“高 8 位消息 ID + 低 24 位 DNS 会话 ID”，与 D02 `session_id` 无关。

```go
// Protobuf信封与会话帧.go 第 8/15 段：Envelope 封装/解析与 DNSMessage 字段复用
// makeEnvelope 构造 sliverpb.Envelope；零值字段不显式写入，由 proto3 编码规则省略。
func (s *schema) makeEnvelope(id int64, typ uint32, data []byte, unknown bool) (*dynamicpb.Message, error) {
	env, err := s.newMsg("Envelope")
	if err != nil {
		return nil, err
	}
	// 字段 1 ID：响应按它配对；0 表示不配对/服务端无 ID 下发。
	if id != 0 {
		setI64(env, "ID", id)
	}
	// 字段 2 Type：真实 Sliver 为 MsgNumber 推导值；本卡为实验类型号，0 常用于响应信封。
	if typ != 0 {
		setU32(env, "Type", typ)
	}
	// 字段 3 Data：内层业务消息的 protobuf 字节；未知类型分支允许为空。
	if len(data) > 0 {
		setBytes(env, "Data", data)
	}
	// 字段 4 UnknownMessageType：植入体不认识 Type 时置 true 原样回执。
	if unknown {
		setBool(env, "UnknownMessageType", true)
	}
	return env, nil
}

// parseEnvelope 校验长度后执行 proto.Unmarshal 得到 Envelope；空负载或超 1 MiB 归 E_FRAME。
func (s *schema) parseEnvelope(raw []byte) (*dynamicpb.Message, error) {
	if len(raw) == 0 {
		return nil, fail(3, "E_FRAME", "empty envelope payload")
	}
	if len(raw) > maxEnvelopeBytes {
		return nil, fail(3, "E_FRAME", "envelope payload %d exceeds %d", len(raw), maxEnvelopeBytes)
	}
	env, err := s.unmarshal(raw, "Envelope")
	if err != nil {
		return nil, err // unmarshal 已归到 E_FRAME
	}
	return env, nil
}

// describeEnvelope 生成用于日志的信封摘要，只含 ID/Type/Data 长度与标志，不含 Data 内容。
func describeEnvelope(env *dynamicpb.Message) string {
	id := getI64(env, "ID")
	typ := getU32(env, "Type")
	name := "unknown"
	if n, ok := messageNameForType(typ); ok {
		name = n
	} else if typ == 0 && id != 0 {
		name = "response-or-unspecified" // Sliver 响应信封通常只带 ID/Data，Type 保持 0
	}
	return fmt.Sprintf("id=%d type=%d(%s) data=%dB unknown_type=%t",
		id, typ, name, len(getBytes(env, "Data")), getBool(env, "UnknownMessageType"))
}

// labDNSID 按 dns.proto 注释组合 DNSMessage.ID：高 8 位消息 ID，低 24 位 DNS 会话 ID。
func labDNSID(msgID, sessionID uint32) uint32 {
	return (msgID << 24) | (sessionID & 0x00ffffff)
}

// buildDNSInit 构造 INIT：ID 为会话/消息编号，Start/Stop/Size/Data 全部用于初始握手材料分片。
func (s *schema) buildDNSInit(msgID, sessionID uint32, initData []byte) (*dynamicpb.Message, error) {
	m, err := s.newMsg("DNSMessage")
	if err != nil {
		return nil, err
	}
	setEnum(m, "Type", int32(dnsTypeInit))
	setU32(m, "ID", labDNSID(msgID, sessionID))
	setU32(m, "Start", 0)
	setU32(m, "Stop", uint32(len(initData)))
	setU32(m, "Size", uint32(len(initData)))
	if len(initData) > 0 {
		setBytes(m, "Data", initData)
	}
	return m, nil
}

// buildDNSPoll 构造 POLL：Data 放 8 字节随机 nonce，Start/Stop/Size 保持零（字段按类型复用）。
func (s *schema) buildDNSPoll(msgID, sessionID uint32, nonce []byte) (*dynamicpb.Message, error) {
	m, err := s.newMsg("DNSMessage")
	if err != nil {
		return nil, err
	}
	setEnum(m, "Type", int32(dnsTypePoll))
	setU32(m, "ID", labDNSID(msgID, sessionID))
	if len(nonce) > 0 {
		setBytes(m, "Data", nonce)
	}
	return m, nil
}

// buildDNSManifest 构造 MANIFEST 应答：用 Size 报待读消息总长，Data 为空。
func (s *schema) buildDNSManifest(msgID, sessionID, size uint32) (*dynamicpb.Message, error) {
	m, err := s.newMsg("DNSMessage")
	if err != nil {
		return nil, err
	}
	setEnum(m, "Type", int32(dnsTypeManifest))
	setU32(m, "ID", labDNSID(msgID, sessionID))
	setU32(m, "Size", size)
	return m, nil
}

// buildDNSDataToImplant 构造下行读取请求：只带 ID/Start/Stop，Data 为空（告诉服务端要读哪个区间）。
func (s *schema) buildDNSDataToImplant(msgID, sessionID, start, stop uint32) (*dynamicpb.Message, error) {
	m, err := s.newMsg("DNSMessage")
	if err != nil {
		return nil, err
	}
	setEnum(m, "Type", int32(dnsTypeDataToImplant))
	setU32(m, "ID", labDNSID(msgID, sessionID))
	setU32(m, "Start", start)
	setU32(m, "Stop", stop)
	return m, nil
}

// buildDNSDataFromImplant 构造上行分片：Start/Stop 给出本片偏移、Size 为整条消息长度、Data 为本片字节。
func (s *schema) buildDNSDataFromImplant(msgID, sessionID, start, size uint32, chunk []byte) (*dynamicpb.Message, error) {
	m, err := s.newMsg("DNSMessage")
	if err != nil {
		return nil, err
	}
	setEnum(m, "Type", int32(dnsTypeDataFromImplant))
	setU32(m, "ID", labDNSID(msgID, sessionID))
	setU32(m, "Start", start)
	setU32(m, "Stop", start+uint32(len(chunk)))
	setU32(m, "Size", size) // 整条 Envelope 负载长度，不随单片变化
	if len(chunk) > 0 {
		setBytes(m, "Data", chunk)
	}
	return m, nil
}
```

条件：见卡头前提；本段只在内存中封装 `Envelope` 与 `DNSMessage`，不编码子域、不写文件、不联网。
检测/噪声：无独立行为，随主流程（信封封装与 DNS 帧）触发；`describeEnvelope` 只输出字段与长度，不泄露 `Data`。

### 9. 传输帧一：签名 + uint32 小端长度前缀（mTLS/WireGuard 形态）

本段实现与 `mtls.go`/`wireguard.go` 同布局的帧：`[签名头][uint32 小端长度][protobuf 负载]`。真实 Sliver 签名头为 74 字节 minisign Ed25519 原始签名（`alg` 2 字节 `0x6445`、`keyID` 8 字节、签名 64 字节）；本卡用每次运行随机生成的 32 字节 HMAC 密钥构造 42 字节实验头（`alg` 2 字节 `0x4c01`、`keyID` 8 字节、`HMAC-SHA256` 32 字节）。`buildFrame` 拒绝空负载与超 1 MiB 负载，`parseFrame` 依次校验最小长度、算法号、`keyID`、长度字段是否与实收一致、HMAC 签名；签名为 `E_VERIFY`，长度/截断/算法不符之外的帧结构问题为 `E_FRAME`（算法号与 `keyID` 归 `E_VERIFY`，与 D02 摘要/签名校验失败归类一致）。

```go
// Protobuf信封与会话帧.go 第 9/15 段：传输帧一（签名 + uint32 小端长度前缀，mTLS/WireGuard 形态）
// labSigner 保存单次运行的随机 HMAC 密钥与实验 keyID；密钥只在内存中，不写日志、不落盘。
type labSigner struct {
	key   []byte // 32 字节随机密钥，仅用于本进程帧签名
	keyID uint64 // sha256(key) 前 8 字节按小端解释，模拟“按 keyID 查公钥”
}

// newLabSigner 用 crypto/rand 生成实验密钥并派生 keyID；随机源失败归 E_INTERNAL。
func newLabSigner() (*labSigner, error) {
	key := make([]byte, labSigKeyLen)
	if _, err := rand.Read(key); err != nil {
		return nil, fail(2, "E_INTERNAL", "crypto/rand: %v", err)
	}
	// 真实 Sliver 的 keyID 来自 blake2b(pubKey) 前 8 字节；实验用 sha256(key) 规避未归档的 blake2b 依赖。
	digest := sha256.Sum256(key)
	return &labSigner{key: key, keyID: binary.LittleEndian.Uint64(digest[:8])}, nil
}

// mac 计算负载的 HMAC-SHA256，返回 32 字节消息认证码。
func (sg *labSigner) mac(payload []byte) []byte {
	h := hmac.New(sha256.New, sg.key)
	h.Write(payload)
	return h.Sum(nil)
}

// buildFrame 把 protobuf 负载封成“42 字节签名头 + uint32 LE 长度 + 负载”；长度只计负载本身。
func (sg *labSigner) buildFrame(payload []byte) ([]byte, error) {
	if len(payload) == 0 {
		return nil, fail(3, "E_FRAME", "refusing to frame empty envelope payload")
	}
	if len(payload) > maxEnvelopeBytes {
		return nil, fail(3, "E_FRAME", "payload %d exceeds %d", len(payload), maxEnvelopeBytes)
	}
	// 先分配容量，再按固定顺序拼接：签名头（42B）→ 长度（4B LE）→ protobuf 负载。
	frame := make([]byte, 0, labSigHeaderLen+labFrameLenPrefix+len(payload))
	header := make([]byte, labSigHeaderLen)
	binary.LittleEndian.PutUint16(header[0:2], labSigAlgHMACSHA256) // 实验算法号，区分 minisign EdDSA
	binary.LittleEndian.PutUint64(header[2:10], sg.keyID)          // 8 字节小端 keyID
	copy(header[10:labSigHeaderLen], sg.mac(payload))              // 32 字节 HMAC-SHA256
	frame = append(frame, header...)
	var lenBuf [labFrameLenPrefix]byte
	binary.LittleEndian.PutUint32(lenBuf[:], uint32(len(payload))) // 长度字段只计 protobuf 负载
	frame = append(frame, lenBuf[:]...)
	frame = append(frame, payload...)
	return frame, nil
}

// parseFrame 校验并拆出 protobuf 负载：长度/结构问题归 E_FRAME，算法/keyID/HMAC 问题归 E_VERIFY。
func (sg *labSigner) parseFrame(frame []byte) ([]byte, error) {
	minLen := labSigHeaderLen + labFrameLenPrefix
	if len(frame) < minLen {
		return nil, fail(3, "E_FRAME", "frame too short: %d < %d", len(frame), minLen)
	}
	// 先看签名头算法号；真实 Sliver mTLS 要求 0x6445，本实验要求 0x4c01。
	alg := binary.LittleEndian.Uint16(frame[0:2])
	if alg != labSigAlgHMACSHA256 {
		return nil, fail(3, "E_VERIFY", "unsupported signature algorithm 0x%04x (lab expects 0x4c01; Sliver mTLS uses minisign EdDSA 0x6445)", alg)
	}
	// 再核对 keyID 是否属于本进程签名者；真实服务端会按 keyID 查植入体构建公钥。
	keyID := binary.LittleEndian.Uint64(frame[2:10])
	if keyID != sg.keyID {
		return nil, fail(3, "E_VERIFY", "unknown signature keyID %d", keyID)
	}
	sig := frame[10:labSigHeaderLen]
	// 长度字段不得为 0 或超过实验上限；D02 中帧超限/长度非法归 E_FRAME。
	declared := binary.LittleEndian.Uint32(frame[labSigHeaderLen : labSigHeaderLen+labFrameLenPrefix])
	if declared == 0 || int(declared) > maxEnvelopeBytes {
		return nil, fail(3, "E_FRAME", "invalid frame length %d (max %d)", declared, maxEnvelopeBytes)
	}
	payload := frame[minLen:]
	if int(declared) != len(payload) {
		return nil, fail(3, "E_FRAME", "declared %d bytes, got %d", declared, len(payload))
	}
	// 用常量时间比较验 HMAC，避免按字节早退泄露签名匹配长度。
	if !hmac.Equal(sig, sg.mac(payload)) {
		return nil, fail(3, "E_VERIFY", "frame signature mismatch")
	}
	return append([]byte(nil), payload...), nil
}
```

条件：见卡头前提；本段只在内存中处理 NUL 明文帧，不加密、不写文件；实验密钥每次运行随机构造，不持久化。
检测/噪声：无独立行为，随主流程（`<ENVELOPE_FILE>` 落盘/回读与自检）触发；帧长度等于 `42 + 4 + len(Envelope)`，与真实 Sliver 的 `74 + 4 + len(Envelope)` 不同，不能作为真实样本长度指纹。

### 10. 传输帧二：HTTP 编码器（gzip+Base64）与 DNS 子域标签（Base32）

本段实现另两类传输帧。HTTP 编码器把 `proto.Marshal` 后的 `Envelope` 字节先 gzip 压缩再标准 Base64 编码，解码按逆序并限制解压大小防压缩炸弹；它对应真实 Sliver“编码器在加密内层或外层”的简化替身，**不做会话加密**。DNS 帧把 `DNSMessage` 的 `proto.Marshal` 字节用 RFC 4648 标准 Base32 无填充编码并转小写，按 63 字符切成标签后拼 `c2.lab.test.`，同时校验总长 ≤254、字符集与规范填充位；`frameEnvelopeAsDNS` 再把 `Envelope` 负载切成 16 字节片填入 `DATA_FROM_IMPLANT`。`minInt` 为切片边界小工具。

```go
// Protobuf信封与会话帧.go 第 10/15 段：HTTP 编码器帧（gzip+Base64）与 DNS 子域标签帧（Base32）
// base32NoPad 使用 Go 标准库 RFC 4648 §6 字母表（A-Z、2-7）并去掉 '=' 填充；与 Sliver 未归档的自定义字母表不保证一致。
var base32NoPad = base32.StdEncoding.WithPadding(base32.NoPadding)

// minInt 返回 a、b 中较小值，用于切片末尾与分片边界计算。
func minInt(a, b int) int {
	if a < b {
		return a
	}
	return b
}

// encodeHTTPEncoder 把 Envelope protobuf 字节压缩后做标准 Base64，模拟 HTTP 传输的编码器层。
func encodeHTTPEncoder(payload []byte) ([]byte, error) {
	if len(payload) == 0 {
		return nil, fail(3, "E_FRAME", "refusing to encode empty envelope payload")
	}
	// 先写 gzip 流到内存缓冲；写/关闭失败属于本地内部错误（退出码 2）。
	var buf bytes.Buffer
	zw := gzip.NewWriter(&buf)
	if _, err := zw.Write(payload); err != nil {
		return nil, fail(2, "E_INTERNAL", "gzip write: %v", err)
	}
	if err := zw.Close(); err != nil {
		return nil, fail(2, "E_INTERNAL", "gzip close: %v", err)
	}
	// 再对压缩字节做 Base64；真实 Sliver 的编码器可能还包含会话加密，本卡仅演示编码链顺序。
	encoded := base64.StdEncoding.EncodeToString(buf.Bytes())
	return []byte(encoded), nil
}

// decodeHTTPEncoder 逆序执行 Base64 解码与 gzip 解压；编码损坏归 E_VERIFY，解压后超限归 E_FRAME。
func decodeHTTPEncoder(body []byte) ([]byte, error) {
	raw, err := base64.StdEncoding.DecodeString(string(bytes.TrimSpace(body)))
	if err != nil {
		return nil, fail(3, "E_VERIFY", "base64 decode: %v", err)
	}
	zr, err := gzip.NewReader(bytes.NewReader(raw))
	if err != nil {
		return nil, fail(3, "E_VERIFY", "gzip header: %v", err)
	}
	defer zr.Close() // 无论读取成功与否都关闭 gzip reader
	// 限制解压上限为 maxEnvelopeBytes+1，读满即判断是否超限，避免无限展开。
	out, err := io.ReadAll(io.LimitReader(zr, int64(maxEnvelopeBytes)+1))
	if err != nil {
		return nil, fail(3, "E_VERIFY", "gzip read: %v", err)
	}
	if len(out) > maxEnvelopeBytes {
		return nil, fail(3, "E_FRAME", "decoded payload %d exceeds %d", len(out), maxEnvelopeBytes)
	}
	return out, nil
}

// buildDNSQueryName 把 DNSMessage protobuf 字节做 Base32 小写编码，按 63 字符切标签并拼测试父域。
func buildDNSQueryName(protoBytes []byte) (string, error) {
	if len(protoBytes) == 0 {
		return "", fail(3, "E_FRAME", "empty DNSMessage payload")
	}
	// DNS 查询名大小写不敏感，统一输出小写；服务端解码前也会转小写。
	encoded := strings.ToLower(base32NoPad.EncodeToString(protoBytes))
	labels := make([]string, 0, (len(encoded)+labDNSLabelLen-1)/labDNSLabelLen)
	for start := 0; start < len(encoded); start += labDNSLabelLen {
		end := start + labDNSLabelLen
		if end > len(encoded) {
			end = len(encoded)
		}
		labels = append(labels, encoded[start:end])
	}
	// 展示形式总长不超过 254（含末尾根点），对应 RFC 1035 线缆形式上限 255 字节。
	domain := strings.Join(labels, ".") + "." + labDNSDomain
	if len(domain) > labDNSMaxDomainLen {
		return "", fail(3, "E_FRAME", "DNS query name length %d exceeds %d; reduce chunk size", len(domain), labDNSMaxDomainLen)
	}
	return domain, nil
}

// decodeDNSQueryName 剥离测试父域、合并标签、校验小写 Base32 字母表与规范填充位后解码为 protobuf 字节。
func decodeDNSQueryName(domain string) ([]byte, error) {
	suffix := "." + labDNSDomain
	q := strings.ToLower(strings.TrimSpace(domain))
	if !strings.HasSuffix(q, suffix) || len(q) <= len(suffix) {
		return nil, fail(3, "E_FRAME", "query name is not under lab parent %q", labDNSDomain)
	}
	sub := strings.TrimSuffix(q, suffix)
	labels := strings.Split(sub, ".")
	for _, label := range labels {
		if len(label) < 1 || len(label) > labDNSLabelLen {
			return nil, fail(3, "E_FRAME", "DNS label length %d not in 1-%d", len(label), labDNSLabelLen)
		}
	}
	encoded := strings.Join(labels, "")
	// 逐字符校验小写 Base32 字母表；大写、0/1/8/9、连字符、下划线等都拒绝（RFC 4648 §3.3）。
	for i := 0; i < len(encoded); i++ {
		c := encoded[i]
		if !((c >= 'a' && c <= 'z') || (c >= '2' && c <= '7')) {
			return nil, fail(3, "E_VERIFY", "illegal base32 character %q at offset %d", c, i)
		}
	}
	raw, err := base32NoPad.DecodeString(strings.ToUpper(encoded))
	if err != nil {
		return nil, fail(3, "E_VERIFY", "base32 decode: %v", err)
	}
	// 规范编码回查：拒绝末尾非零填充位（RFC 4648 §3.5）。
	if strings.ToLower(base32NoPad.EncodeToString(raw)) != encoded {
		return nil, fail(3, "E_VERIFY", "non-canonical Base32 encoding (tail padding bits set)")
	}
	return raw, nil
}

// frameEnvelopeAsDNS 把 Envelope protobuf 字节切成 16 字节片，逐片装入 DATA_FROM_IMPLANT 并编码成查询名。
func (s *schema) frameEnvelopeAsDNS(envRaw []byte) ([]string, error) {
	if len(envRaw) == 0 {
		return nil, fail(3, "E_FRAME", "empty envelope payload")
	}
	var domains []string
	total := uint32(len(envRaw)) // 每片 DNSMessage.Size 都写整条 Envelope 长度
	for start := 0; start < len(envRaw); start += labDNSChunkBytes {
		end := start + labDNSChunkBytes
		if end > len(envRaw) {
			end = len(envRaw)
		}
		// 每片是独立的 DNSMessage：Type=8、ID=消息/会话编号、Start/Stop/Size 与 Data 一起表达偏移语义。
		dm, err := s.buildDNSDataFromImplant(1, 0x00a1b2c3, uint32(start), total, envRaw[start:end])
		if err != nil {
			return nil, err
		}
		raw, err := s.marshal(dm)
		if err != nil {
			return nil, err
		}
		domain, err := buildDNSQueryName(raw)
		if err != nil {
			return nil, err
		}
		domains = append(domains, domain)
	}
	return domains, nil
}
```

条件：见卡头前提；HTTP 与 DNS 帧只在内存中编码/解码，不加入任何 HTTP 客户端或 DNS 解析器调用，测试域名仅使用保留的 `.test` 后缀。
检测/噪声：无独立行为，随主流程（`transport.frame` 与 `dns.frame` 日志及自检）触发；若在真实抓包中看到类似 Base64/gzip 与高熵长查询名，需结合会话建立、周期与父域委派综合判断，不能只凭单条长度定性。

### 11. 消息分发（`UnknownMessageType` 分支）与 `<ENVELOPE_FILE>` 落盘/回读

本段实现服务端/植入体两侧分发语义与文件往返。`dispatchEnvelope` 按实验 `Type` 查找消息：已知类型用对应消息描述符做 `proto.Unmarshal` 校验 `Data`，然后返回 `Envelope{ID: 原 ID, Type: 0, Data: Response}`（响应只靠 ID 配对）；未知类型返回 `Envelope{ID: 原 ID, UnknownMessageType: true}` 且不带 `Data`，对应植入体 `default` 分支。`verifyResponseEnvelope` 检查回执：收到 `UnknownMessageType` 归 `E_TYPE`，ID 不符或 `Type != 0` 归 `E_VERIFY`，`Data` 为空归 `E_FRAME`，解析 `Response` 时 `Err` 非空归 `E_INTERNAL`（退出 2）。文件部分实现 `<ENVELOPE_FILE>` 的安全路径校验、父目录 0700 创建、0600 写入与大小受限回读，`shortDigest` 仅给出 SHA-256 前 4 字节（8 位十六进制）用于日志标记。

```go
// Protobuf信封与会话帧.go 第 11/15 段：消息分发（UnknownMessageType 分支）与 ENVELOPE_FILE 落盘/回读
// dispatchEnvelope 模拟植入体/服务端处理一条 Envelope：已知类型校验并回执，未知类型回 UnknownMessageType。
func (s *schema) dispatchEnvelope(in *dynamicpb.Message) (*dynamicpb.Message, error) {
	id := getI64(in, "ID")
	typ := getU32(in, "Type")
	// 入站信封已被对端标记 UnknownMessageType，说明上次请求不被理解；不要再当成正常请求处理。
	if getBool(in, "UnknownMessageType") {
		return nil, fail(3, "E_TYPE", "incoming envelope already flagged UnknownMessageType (type=%d)", typ)
	}
	name, ok := messageNameForType(typ)
	if !ok {
		// Sliver 植入体 default 分支：回一条只带原 ID 与 UnknownMessageType=true 的空信封。
		resp, err := s.makeEnvelope(id, 0, nil, true)
		if err != nil {
			return nil, err
		}
		return resp, nil
	}
	// 已知类型：按对应消息描述符解析 Data，验证其确为该消息的合法 wire 格式。
	data := getBytes(in, "Data")
	if _, err := s.unmarshal(data, name); err != nil {
		return nil, err
	}
	// 实验统一用 commonpb.Response 作为回执；真实 Sliver 各类 handler 返回各自的响应消息，也可能返回 nil 不回包。
	ack, err := s.buildResponse("", labBeaconID, labTaskID, false)
	if err != nil {
		return nil, err
	}
	ackRaw, err := s.marshal(ack)
	if err != nil {
		return nil, err
	}
	// 响应 Envelope 的 Type 为 0，只设置 ID 与 Data；服务端 DeliverResponse 也只按 ID 投递。
	return s.makeEnvelope(id, 0, ackRaw, false)
}

// verifyResponseEnvelope 校验回执信封并解析 commonpb.Response；映射 D02 的 E_TYPE/E_VERIFY/E_FRAME/E_INTERNAL。
func verifyResponseEnvelope(s *schema, resp *dynamicpb.Message, wantID int64) (*dynamicpb.Message, error) {
	if getBool(resp, "UnknownMessageType") {
		return nil, fail(3, "E_TYPE", "peer returned UnknownMessageType for envelope id=%d", getI64(resp, "ID"))
	}
	if getI64(resp, "ID") != wantID {
		return nil, fail(3, "E_VERIFY", "response id %d does not match request id %d", getI64(resp, "ID"), wantID)
	}
	if getU32(resp, "Type") != 0 {
		return nil, fail(3, "E_VERIFY", "response envelope Type=%d, expected 0", getU32(resp, "Type"))
	}
	data := getBytes(resp, "Data")
	if len(data) == 0 {
		return nil, fail(3, "E_FRAME", "response envelope has empty Data")
	}
	msg, err := s.unmarshal(data, "Response")
	if err != nil {
		return nil, err
	}
	// Response.Err 非空表示植入体回传了远端错误；本实验不区分具体业务码，统一归 I/O 类内部错误。
	if getStr(msg, "Err") != "" {
		return nil, fail(2, "E_INTERNAL", "remote Response.Err=%q", getStr(msg, "Err"))
	}
	return msg, nil
}

// writeEnvelopeFrame 安全写入 <ENVELOPE_FILE>：校验路径、按需创建父目录（0700）、以 0600 写文件。
func writeEnvelopeFrame(path string, frame []byte) error {
	if err := validateEnvelopeFile(path); err != nil {
		return err
	}
	dir := filepath.Dir(path)
	if dir != "." && dir != "" {
		// 只创建配置指定的父目录；权限错误归 E_PERM，其余路径问题归 E_ARG。
		if err := os.MkdirAll(dir, 0o700); err != nil {
			if errors.Is(err, os.ErrPermission) {
				return fail(4, "E_PERM", "mkdir %s: %v", dir, err)
			}
			return fail(1, "E_ARG", "mkdir %s: %v", dir, err)
		}
	}
	if err := os.WriteFile(path, frame, 0o600); err != nil {
		if errors.Is(err, os.ErrPermission) {
			return fail(4, "E_PERM", "write %s: %v", path, err)
		}
		return fail(1, "E_ARG", "write %s: %v", path, err)
	}
	return nil
}

// readEnvelopeFrame 读取 <ENVELOPE_FILE>；先按签名帧上限检查大小，缺失归 E_NOT_FOUND，越界归 E_FRAME。
func readEnvelopeFrame(path string) ([]byte, error) {
	info, err := os.Stat(path)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil, fail(1, "E_NOT_FOUND", "envelope file not found: %s", path)
		}
		if errors.Is(err, os.ErrPermission) {
			return nil, fail(4, "E_PERM", "stat %s: %v", path, err)
		}
		return nil, fail(1, "E_ARG", "stat %s: %v", path, err)
	}
	maxFrame := int64(labSigHeaderLen + labFrameLenPrefix + maxEnvelopeBytes)
	if info.Size() <= 0 || info.Size() > maxFrame {
		return nil, fail(3, "E_FRAME", "envelope file size %d not in 1-%d", info.Size(), maxFrame)
	}
	raw, err := os.ReadFile(path)
	if err != nil {
		if errors.Is(err, os.ErrPermission) {
			return nil, fail(4, "E_PERM", "read %s: %v", path, err)
		}
		return nil, fail(1, "E_ARG", "read %s: %v", path, err)
	}
	return raw, nil
}

// shortDigest 返回 SHA-256 前 4 字节的十六进制（8 字符），符合日志脱敏只记摘要前缀的要求。
func shortDigest(raw []byte) string {
	d := sha256.Sum256(raw)
	return hex.EncodeToString(d[:4])
}
```

条件：见卡头前提；正常模式会创建 `<ENVELOPE_FILE>` 的父目录并写入 0600 文件，`--selftest` 只写系统临时目录并在返回前删除；分发与校验均在内存完成。
检测/噪声：文件事件仅涉及配置指定的输出文件与临时文件；`dispatch.unknown_type` 的 `E_TYPE` 与自检中的未知类型断言属于预期分支，不产生网络、服务或注册表改动。

### 12. 自检框架、信封构造与六类会话消息往返

本段提供离线自检的计数器 `selftestState` 与 `check`（通过时打印 `PASS <名称>` 并递增，失败返回 `E_VERIFY`），以及把“业务消息构造 → `proto.Marshal` → `Envelope` 封装”合并的 `buildEnvelopeForType`。`selftestMessages` 依次验证六类已知会话消息的 `Envelope` protobuf 往返、`dispatchEnvelope` 同 ID 回执与 `Response` 解析、`Register` 关键审计字段，以及未知 `Type=9999` 触发 `UnknownMessageType=true` 并被归类为 `E_TYPE`；返回 `Register` 信封的字节供后续帧/DNS/文件自检复用。

```go
// Protobuf信封与会话帧.go 第 12/15 段：自检框架、信封构造与六类会话消息往返
// selftestState 记录已通过断言数，用于 selftest.ok 日志汇总。
type selftestState struct {
	passed int
}

// check 记录一项离线断言：通过打印一行 PASS 并计数，失败返回带 E_VERIFY 的错误。
func (st *selftestState) check(name string, cond bool, detail string) error {
	if cond {
		st.passed++
		fmt.Printf("PASS  %s\n", name)
		return nil
	}
	return fail(3, "E_VERIFY", "selftest failed: %s (%s)", name, detail)
}

// buildEnvelopeForType 构造指定实验类型的 Envelope；未知类型返回空 Data 的 Envelope 与 "unknown"。
func (s *schema) buildEnvelopeForType(id int64, typ uint32) (*dynamicpb.Message, string, error) {
	message, name, err := s.buildControlMessage(typ)
	if err != nil {
		return nil, "", err
	}
	var raw []byte
	if message != nil {
		// 已知类型先序列化业务消息，再作为 Envelope.Data。
		raw, err = s.marshal(message)
		if err != nil {
			return nil, "", err
		}
	}
	env, err := s.makeEnvelope(id, typ, raw, false)
	if err != nil {
		return nil, "", err
	}
	if name == "" {
		name = "unknown" // 未知类型保留原始 Type 数值，Data 为空
	}
	return env, name, nil
}

// selftestMessages 验证六类已知消息的 Envelope 往返、分发回执、Register 字段与 UnknownMessageType 分支。
func selftestMessages(st *selftestState, cfg config, s *schema) ([]byte, error) {
	var registerEnvRaw []byte
	// 逐个已知类型：构造 → proto.Marshal → parseEnvelope → proto.Unmarshal → dispatch → 解析 Response。
	for _, typ := range []uint32{labMsgRegister, labMsgBeaconRegister, labMsgBeaconTasks, labMsgSessionRegister, labMsgOpenSession, labMsgPing} {
		env, name, err := s.buildEnvelopeForType(cfg.EnvelopeID, typ)
		if err != nil {
			return nil, err
		}
		raw, err := s.marshal(env)
		if err != nil {
			return nil, err
		}
		if typ == labMsgRegister {
			registerEnvRaw = append([]byte(nil), raw...) // 保留 Register 信封字节供帧与 DNS 自检
		}
		back, err := s.parseEnvelope(raw)
		if err != nil {
			return nil, err
		}
		same := getI64(back, "ID") == cfg.EnvelopeID &&
			getU32(back, "Type") == typ &&
			bytes.Equal(getBytes(back, "Data"), getBytes(env, "Data"))
		if err := st.check("Envelope round-trip "+name, same, fmt.Sprintf("type=%d raw=%dB", typ, len(raw))); err != nil {
			return nil, err
		}
		// 分发已知类型：应得到同 ID、Type=0、Data 可解析为 commonpb.Response 的回执。
		resp, err := s.dispatchEnvelope(back)
		if err != nil {
			return nil, err
		}
		ack, err := verifyResponseEnvelope(s, resp, cfg.EnvelopeID)
		if err != nil {
			return nil, err
		}
		paired := getI64(resp, "ID") == cfg.EnvelopeID && getStr(ack, "Err") == ""
		if err := st.check("dispatch "+name+" returns paired Response", paired, fmt.Sprintf("resp_id=%d", getI64(resp, "ID"))); err != nil {
			return nil, err
		}
	}
	if len(registerEnvRaw) == 0 {
		return nil, fail(3, "E_VERIFY", "self-test did not capture Register envelope bytes")
	}
	// Register 审计关键字段：ActiveC2 证据、Uuid 回填 session_id、Capabilities 位与 Pid。
	reg, err := s.buildRegister()
	if err != nil {
		return nil, err
	}
	regOK := getStr(reg, "ActiveC2") == labActiveC2 &&
		getStr(reg, "Uuid") == labSessionID &&
		getU64(reg, "Capabilities") == 3 &&
		getI32(reg, "Pid") == labPid
	if err := st.check("Register audit fields", regOK, fmt.Sprintf("uuid=%s active_c2=%s", getStr(reg, "Uuid"), getStr(reg, "ActiveC2"))); err != nil {
		return nil, err
	}
	// UnknownMessageType 分支：Type=9999 不在实验类型表，分发器应回同 ID 且 UnknownMessageType=true 的空信封。
	unknownEnv, err := s.makeEnvelope(cfg.EnvelopeID, 9999, []byte{0x08, 0x01}, false)
	if err != nil {
		return nil, err
	}
	unknownResp, err := s.dispatchEnvelope(unknownEnv)
	if err != nil {
		return nil, err
	}
	_, unknownErr := verifyResponseEnvelope(s, unknownResp, cfg.EnvelopeID)
	uCode, uShort := errParts(unknownErr)
	unknownOK := getBool(unknownResp, "UnknownMessageType") &&
		getI64(unknownResp, "ID") == cfg.EnvelopeID &&
		len(getBytes(unknownResp, "Data")) == 0 &&
		uCode == 3 && uShort == "E_TYPE"
	if err := st.check("unknown Type returns UnknownMessageType=true with E_TYPE", unknownOK, fmt.Sprintf("code=%d short=%s", uCode, uShort)); err != nil {
		return nil, err
	}
	return registerEnvRaw, nil
}
```

条件：见卡头前提；本段全部在内存中执行，不写磁盘、不联网；自检消息与字段均为自造测试值。
检测/噪声：无独立行为，随 `--selftest`（或 runSelftest）触发；`PASS` 输出只含断言名称与长度，不含载荷内容。

### 13. 自检：签名长度帧、HTTP 编码器与 DNS 子域标签

本段用 `selftestFrames` 校验第 9、10 段的帧实现：签名长度帧正常往返（并核对总长度等于 `42+4+负载`），篡改负载末字节触发 `E_VERIFY`，声明长度与实际不符与截断帧触发 `E_FRAME`；HTTP 编码器 gzip+Base64 往返一致，非法 Base64 触发 `E_VERIFY`。`selftestDNS` 校验 `DNSMessage` 的 `INIT`/`POLL` 字段复用、`Envelope` 切片成 `DATA_FROM_IMPLANT` 查询名的数量与首片内容、Base32 子域长度上限；两个函数都只做内存计算。

```go
// Protobuf信封与会话帧.go 第 13/15 段：自检（签名长度帧、HTTP 编码器与 DNS 子域标签）
// selftestFrames 校验签名+长度前缀帧的正常往返与篡改/长度/截断失败分支，以及 HTTP gzip+Base64 编码器。
func selftestFrames(st *selftestState, sg *labSigner, registerEnvRaw []byte) error {
	frame, err := sg.buildFrame(registerEnvRaw)
	if err != nil {
		return err
	}
	payload, err := sg.parseFrame(frame)
	if err != nil {
		return err
	}
	// 正常往返：拆出的负载必须与原始 Envelope 字节逐字节相同，帧长符合固定开销。
	frameOK := bytes.Equal(payload, registerEnvRaw) &&
		len(frame) == labSigHeaderLen+labFrameLenPrefix+len(registerEnvRaw)
	if err := st.check("signed length-prefix frame round-trip", frameOK, fmt.Sprintf("frame=%dB", len(frame))); err != nil {
		return err
	}
	// 篡改负载最后一字节但保持长度字段不变：应命中 HMAC 校验，归 E_VERIFY。
	badSig := append([]byte(nil), frame...)
	badSig[len(badSig)-1] ^= 0x01
	_, badSigErr := sg.parseFrame(badSig)
	bsCode, bsShort := errParts(badSigErr)
	if err := st.check("tampered payload rejected with E_VERIFY", bsCode == 3 && bsShort == "E_VERIFY", fmt.Sprintf("code=%d short=%s", bsCode, bsShort)); err != nil {
		return err
	}
	// 声明长度加 3：长度字段与实际负载不一致，归 E_FRAME。
	badLen := append([]byte(nil), frame...)
	binary.LittleEndian.PutUint32(badLen[labSigHeaderLen:labSigHeaderLen+labFrameLenPrefix], uint32(len(registerEnvRaw)+3))
	_, badLenErr := sg.parseFrame(badLen)
	blCode, blShort := errParts(badLenErr)
	if err := st.check("declared length mismatch rejected with E_FRAME", blCode == 3 && blShort == "E_FRAME", fmt.Sprintf("code=%d short=%s", blCode, blShort)); err != nil {
		return err
	}
	// 只截取签名头（缺少 4 字节长度字段）：帧过短，归 E_FRAME。
	_, truncErr := sg.parseFrame(frame[:labSigHeaderLen])
	trCode, trShort := errParts(truncErr)
	if err := st.check("truncated frame rejected with E_FRAME", trCode == 3 && trShort == "E_FRAME", fmt.Sprintf("code=%d short=%s", trCode, trShort)); err != nil {
		return err
	}
	// HTTP 编码器帧：gzip+Base64 编码后再解码，应还原同一份 Envelope protobuf 字节。
	httpBody, err := encodeHTTPEncoder(registerEnvRaw)
	if err != nil {
		return err
	}
	httpBack, err := decodeHTTPEncoder(httpBody)
	if err != nil {
		return err
	}
	if err := st.check("HTTP gzip+base64 encoder round-trip", bytes.Equal(httpBack, registerEnvRaw), fmt.Sprintf("plain=%dB encoded=%dB", len(registerEnvRaw), len(httpBody))); err != nil {
		return err
	}
	// 非法 Base64 字符/长度：Base64 解码失败，归 E_VERIFY。
	_, badB64Err := decodeHTTPEncoder([]byte("!!!not-base64!!!"))
	bbCode, bbShort := errParts(badB64Err)
	if err := st.check("invalid Base64 encoder body rejected with E_VERIFY", bbCode == 3 && bbShort == "E_VERIFY", fmt.Sprintf("code=%d short=%s", bbCode, bbShort)); err != nil {
		return err
	}
	return nil
}

// selftestDNS 校验 DNSMessage 的 INIT/POLL 字段复用、Base32 子域往返与 Envelope 分片查询名。
func selftestDNS(st *selftestState, s *schema, registerEnvRaw []byte) error {
	initData := []byte("cskf-lab-init-age-material")
	// INIT：Start/Stop/Size/Data 全部参与，编码为 Base32 子域后解码应还原同一 DNSMessage。
	initMsg, err := s.buildDNSInit(1, 0x00a1b2c3, initData)
	if err != nil {
		return err
	}
	initRaw, err := s.marshal(initMsg)
	if err != nil {
		return err
	}
	initName, err := buildDNSQueryName(initRaw)
	if err != nil {
		return err
	}
	initBackRaw, err := decodeDNSQueryName(initName)
	if err != nil {
		return err
	}
	initBack, err := s.unmarshal(initBackRaw, "DNSMessage")
	if err != nil {
		return err
	}
	initOK := getEnum(initBack, "Type") == int32(dnsTypeInit) &&
		getU32(initBack, "Size") == uint32(len(initData)) &&
		bytes.Equal(getBytes(initBack, "Data"), initData) &&
		len(initName) <= labDNSMaxDomainLen
	if err := st.check("DNS INIT proto -> Base32 labels -> proto", initOK, fmt.Sprintf("qname_len=%d", len(initName))); err != nil {
		return err
	}
	// POLL：按类型只复用 Data 放 nonce，Start/Stop/Size 走 proto3 默认零值而不编码。
	pollNonce := []byte{1, 2, 3, 4, 5, 6, 7, 8}
	pollMsg, err := s.buildDNSPoll(2, 0x00a1b2c3, pollNonce)
	if err != nil {
		return err
	}
	pollRaw, err := s.marshal(pollMsg)
	if err != nil {
		return err
	}
	pollBack, err := s.unmarshal(pollRaw, "DNSMessage")
	if err != nil {
		return err
	}
	pollOK := getEnum(pollBack, "Type") == int32(dnsTypePoll) &&
		bytes.Equal(getBytes(pollBack, "Data"), pollNonce) &&
		getU32(pollBack, "Start") == 0 &&
		getU32(pollBack, "Stop") == 0 &&
		getU32(pollBack, "Size") == 0
	if err := st.check("DNS POLL reuses Data for nonce, offsets zero", pollOK, "field reuse mismatch"); err != nil {
		return err
	}
	// Envelope 切片：每 16 字节生成一个 DATA_FROM_IMPLANT 查询名，数量等于向上取整的片数。
	names, err := s.frameEnvelopeAsDNS(registerEnvRaw)
	if err != nil {
		return err
	}
	wantChunks := (len(registerEnvRaw) + labDNSChunkBytes - 1) / labDNSChunkBytes
	if err := st.check("Envelope split into DATA_FROM_IMPLANT DNS names", len(names) == wantChunks && len(names) > 0, fmt.Sprintf("chunks=%d want=%d", len(names), wantChunks)); err != nil {
		return err
	}
	// 首片：校验 DNSMessage 的 Start/Stop/Size/Data 与 Envelope 前缀一致。
	firstRaw, err := decodeDNSQueryName(names[0])
	if err != nil {
		return err
	}
	firstDNS, err := s.unmarshal(firstRaw, "DNSMessage")
	if err != nil {
		return err
	}
	firstData := getBytes(firstDNS, "Data")
	firstOK := getEnum(firstDNS, "Type") == int32(dnsTypeDataFromImplant) &&
		getU32(firstDNS, "Start") == 0 &&
		getU32(firstDNS, "Stop") == uint32(len(firstData)) &&
		getU32(firstDNS, "Size") == uint32(len(registerEnvRaw)) &&
		bytes.Equal(firstData, registerEnvRaw[:minInt(labDNSChunkBytes, len(registerEnvRaw))])
	if err := st.check("DNS first chunk carries Start/Stop/Size and envelope prefix", firstOK, fmt.Sprintf("data=%dB", len(firstData))); err != nil {
		return err
	}
	return nil
}
```

条件：见卡头前提；本段只在内存中做帧与查询名编解码，不发送 HTTP 请求或 DNS 查询，不写文件。
检测/噪声：无独立行为，随 `--selftest` 触发；`PASS` 只记断言名、长度与计数，不打印明文信封字节。

### 14. 自检：公共 `Request`/`Response` 与 `<ENVELOPE_FILE>` 临时文件往返

本段补齐剩余自检：`selftestFile` 先检查 `OpenSession` 内嵌的 `commonpb.Request`/`Response` 字段（`SessionID`、`Timeout`、`Async`），再在系统临时目录创建 `cskf-envelope-*` 文件，用 `writeEnvelopeFrame` 写入签名长度帧、`readEnvelopeFrame` 回读、`parseFrame` 验签并比较原始 `Envelope` 字节，结束时通过 `defer` 删除文件。`runSelftest` 依次调用消息、帧、DNS、文件四组断言并写 `selftest.begin`/`selftest.ok` 日志；任一组失败直接返回，由 `main` 以 `fatal` 日志和退出码 3 结束。

```go
// Protobuf信封与会话帧.go 第 14/15 段：自检（common Request/Response 与 ENVELOPE_FILE 临时文件往返）
// selftestFile 校验 OpenSession 内嵌 commonpb.Request/Response，并用系统临时文件验证帧落盘与回读。
func selftestFile(st *selftestState, s *schema, sg *labSigner, registerEnvRaw []byte) error {
	// 直接构造 OpenSession，验证字段号 9(Request) 与 8(Response) 的嵌套消息可正确读出。
	openMsg, _, err := s.buildControlMessage(labMsgOpenSession)
	if err != nil {
		return err
	}
	openReq := getMsg(openMsg, "Request")
	openResp := getMsg(openMsg, "Response")
	commonOK := openReq != nil && openResp != nil &&
		getStr(openReq, "SessionID") == labSessionID &&
		getI64(openReq, "Timeout") == 30 &&
		!getBool(openReq, "Async") &&
		!getBool(openResp, "Async")
	if err := st.check("OpenSession embeds common Request/Response", commonOK, "commonpb fields mismatch"); err != nil {
		return err
	}
	// 用系统临时目录创建 cskf-envelope-* 文件；无论后续成功失败都 defer 删除。
	tmp, err := os.CreateTemp("", "cskf-envelope-*")
	if err != nil {
		return fail(2, "E_INTERNAL", "create temp file: %v", err)
	}
	tmpPath := tmp.Name()
	_ = tmp.Close()
	defer os.Remove(tmpPath)
	frame, err := sg.buildFrame(registerEnvRaw)
	if err != nil {
		return err
	}
	if err := writeEnvelopeFrame(tmpPath, frame); err != nil {
		return err
	}
	fileRaw, err := readEnvelopeFrame(tmpPath)
	if err != nil {
		return err
	}
	filePayload, err := sg.parseFrame(fileRaw)
	if err != nil {
		return err
	}
	if err := st.check("ENVELOPE_FILE write/read round-trip", bytes.Equal(filePayload, registerEnvRaw), fmt.Sprintf("file=%dB", len(fileRaw))); err != nil {
		return err
	}
	return nil
}

// runSelftest 串起四组离线断言并写 selftest.begin/selftest.ok；不在 <ENVELOPE_FILE> 写文件。
func runSelftest(cfg config, s *schema, sg *labSigner) error {
	logEvent("INFO", "selftest.begin", "", "", 0, "offline self-test begin (no network, temp file only)", "", -1, -1)
	st := &selftestState{}
	// 1) 消息往返与分发；返回 Register 信封字节给后续帧/DNS/文件自检复用。
	registerEnvRaw, err := selftestMessages(st, cfg, s)
	if err != nil {
		return err
	}
	// 2) 签名长度帧与 HTTP 编码器帧。
	if err := selftestFrames(st, sg, registerEnvRaw); err != nil {
		return err
	}
	// 3) DNSMessage/Base32 子域与分片查询名。
	if err := selftestDNS(st, s, registerEnvRaw); err != nil {
		return err
	}
	// 4) commonpb 嵌套字段与系统临时文件落盘回读。
	if err := selftestFile(st, s, sg, registerEnvRaw); err != nil {
		return err
	}
	logEvent("INFO", "selftest.ok", "", "", 0, fmt.Sprintf("offline self-test passed: %d checks", st.passed), "", -1, -1)
	return nil
}
```

条件：见卡头前提；`--selftest` 只写系统临时目录下的 `cskf-envelope-*` 文件并在返回前删除，不写 `<ENVELOPE_FILE>`、不监听、不联网。
检测/噪声：临时文件为短命文件（创建、写入、读取、删除），正常路径结束后仅在系统临时目录留下极短窗口；不属于系统持久化或服务变更。

### 15. 主流程：正常模式、用法输出与退出码

本段实现正常模式与入口：`runNormal` 按 `<MESSAGE_TYPE>` 构造并序列化 `Envelope`，写 `<ENVELOPE_FILE>` 后回读验签与 `proto.Unmarshal`，经分发器得到回执并校验；未知类型回执触发 `dispatch.unknown_type` 并以 `E_TYPE` 失败；随后演示 HTTP gzip+Base64 帧与 DNS 分片查询名，各步骤只写 JSON Lines 日志。`main` 处理配置错误、`--help`、日志阈值设置、`schema.loaded` 与 `--selftest` 分支，所有失败统一通过 `fatalLog` 输出带短码的 `fatal` 日志并返回 D02 退出码。

```go
// Protobuf信封与会话帧.go 第 15/15 段：主流程、用法输出与退出码
// printUsage 输出命令行用法；不打印任何默认密钥或真实地址。
func printUsage() {
	fmt.Println("用法: Protobuf信封与会话帧 [--config <path>] [--message-type N] [--envelope-id N]")
	fmt.Println("       [--envelope-file <path>] [--log-level DEBUG|INFO|WARN|ERROR] [--selftest] [--help]")
	fmt.Println("仅用于隔离靶场：不监听端口、不连接网络；--selftest 只做内存与临时文件自检。")
}

// runNormal 执行正常流程：包装 Envelope → 落盘/回读签名长度帧 → 分发校验 → HTTP/DNS 帧演示。
func runNormal(cfg config, s *schema, sg *labSigner) error {
	start := time.Now()
	// 1) 按 <MESSAGE_TYPE> 构造业务消息并包进 Envelope，再 proto.Marshal。
	env, msgName, err := s.buildEnvelopeForType(cfg.EnvelopeID, cfg.MessageType)
	if err != nil {
		return err
	}
	envRaw, err := s.marshal(env)
	if err != nil {
		return err
	}
	logEvent("INFO", "envelope.marshal", labSessionID, labTaskID, 0,
		fmt.Sprintf("proto.Marshal Envelope ok: id=%d type=%d(%s) data=%dB sha256_prefix=%s",
			cfg.EnvelopeID, cfg.MessageType, msgName, len(getBytes(env, "Data")), shortDigest(envRaw)),
		"", int64(len(envRaw)), -1)
	// 2) 封成“签名 + uint32 小端长度 + 负载”帧并写到 <ENVELOPE_FILE>。
	frame, err := sg.buildFrame(envRaw)
	if err != nil {
		return err
	}
	writeStart := time.Now()
	if err := writeEnvelopeFrame(cfg.EnvelopeFile, frame); err != nil {
		return err
	}
	logEvent("INFO", "envelope.write", labSessionID, labTaskID, 0,
		fmt.Sprintf("signed length-prefix frame written: path=%s bytes=%d", cfg.EnvelopeFile, len(frame)),
		"", int64(len(frame)), time.Since(writeStart).Milliseconds())
	// 3) 从文件回读、验签、解出 Envelope，并确认字节与内存序列化结果一致。
	readStart := time.Now()
	fileRaw, err := readEnvelopeFrame(cfg.EnvelopeFile)
	if err != nil {
		return err
	}
	payload, err := sg.parseFrame(fileRaw)
	if err != nil {
		return err
	}
	if !bytes.Equal(payload, envRaw) {
		return fail(3, "E_VERIFY", "file payload differs from marshaled envelope")
	}
	parsed, err := s.parseEnvelope(payload)
	if err != nil {
		return err
	}
	logEvent("INFO", "envelope.verify", labSessionID, labTaskID, 0,
		fmt.Sprintf("file frame verified and Envelope decoded: %s", describeEnvelope(parsed)),
		"", int64(len(payload)), time.Since(readStart).Milliseconds())
	// 4) 分发：未知 Type 回 UnknownMessageType=true，主流程按 E_TYPE 退出 3；已知 Type 校验 Response 回执。
	resp, err := s.dispatchEnvelope(parsed)
	if err != nil {
		return err
	}
	if getBool(resp, "UnknownMessageType") {
		logEvent("WARN", "dispatch.unknown_type", "", "", 3,
			fmt.Sprintf("implant did not understand Type=%d; returned Envelope{ID:%d, UnknownMessageType:true}",
				cfg.MessageType, getI64(resp, "ID")),
			"E_TYPE: unknown message type", -1, -1)
		return fail(3, "E_TYPE", "unknown message type %d; peer returned UnknownMessageType", cfg.MessageType)
	}
	respBody, err := verifyResponseEnvelope(s, resp, cfg.EnvelopeID)
	if err != nil {
		return err
	}
	logEvent("INFO", "dispatch.response", labSessionID, getStr(respBody, "TaskID"), 0,
		fmt.Sprintf("paired response envelope id=%d type=0 Response.Err=%q TaskID=%s",
			getI64(resp, "ID"), getStr(respBody, "Err"), getStr(respBody, "TaskID")),
		"", int64(len(getBytes(resp, "Data"))), -1)
	// 5) HTTP 编码器帧：gzip+Base64 编码并立即解码回验。
	httpBody, err := encodeHTTPEncoder(envRaw)
	if err != nil {
		return err
	}
	decodedHTTP, err := decodeHTTPEncoder(httpBody)
	if err != nil {
		return err
	}
	if !bytes.Equal(decodedHTTP, envRaw) {
		return fail(3, "E_VERIFY", "HTTP encoder round-trip mismatch")
	}
	logEvent("INFO", "transport.frame", labSessionID, labTaskID, 0,
		fmt.Sprintf("HTTP encoder frame gzip+base64: plain=%dB encoded=%dB (lab stand-in for Sliver random encoder)",
			len(envRaw), len(httpBody)),
		"", int64(len(httpBody)), -1)
	// 6) DNS 帧：Envelope 切片装入 DATA_FROM_IMPLANT 并编码为 Base32 查询名。
	dnsNames, err := s.frameEnvelopeAsDNS(envRaw)
	if err != nil {
		return err
	}
	logEvent("INFO", "dns.frame", labSessionID, labTaskID, 0,
		fmt.Sprintf("DNS frame: envelope %dB -> %d DATA_FROM_IMPLANT chunks -> %d base32 query names (first len=%d)",
			len(envRaw), len(dnsNames), len(dnsNames), len(dnsNames[0])),
		"", int64(len(dnsNames[0])), -1)
	logEvent("INFO", "run.ok", labSessionID, labTaskID, 0,
		"protobuf envelope and transport frames ok", "", int64(len(envRaw)), time.Since(start).Milliseconds())
	return nil
}

// main 是程序入口：配置失败按 D02 退出；--help 打印用法退出 0；--selftest 走离线自检。
func main() {
	cfg, err := loadConfig(os.Args[1:])
	if err != nil {
		code, short := errParts(err)
		detail := err.Error()
		if !strings.HasPrefix(detail, short+":") {
			detail = short + ": " + detail
		}
		logEvent("ERROR", "fatal", "", "", code, "configuration rejected", detail, -1, -1)
		os.Exit(code)
	}
	if cfg.Help {
		printUsage()
		os.Exit(0)
	}
	// 配置成功后才设置日志过滤阈值；低于 <LOG_LEVEL> 的事件从此不写。
	logThreshold = levelRank(cfg.LogLevel)
	logEvent("INFO", "config.loaded", "", "", 0,
		fmt.Sprintf("config loaded: message_type=%d envelope_id=%d envelope_file=%s log_level=%s selftest=%t",
			cfg.MessageType, cfg.EnvelopeID, cfg.EnvelopeFile, cfg.LogLevel, cfg.Selftest),
		"", -1, -1)
	if len(cfg.UnknownFields) > 0 {
		logEvent("WARN", "config.unknown_fields", "", "", 0,
			fmt.Sprintf("ignored unknown config fields: %s", strings.Join(cfg.UnknownFields, ",")),
			"", -1, -1)
	}
	// 加载动态描述符并初始化实验签名密钥；两者失败均不可继续。
	s, err := loadSchema()
	if err != nil {
		os.Exit(fatalLog("schema.load_failed", err))
	}
	logEvent("INFO", "schema.loaded", "", "", 0,
		fmt.Sprintf("lab descriptors loaded: %d messages (field numbers match sliver/common/dns .proto)", len(s.msgs)),
		"", -1, -1)
	sg, err := newLabSigner()
	if err != nil {
		os.Exit(fatalLog("signer.init_failed", err))
	}
	if cfg.Selftest {
		if err := runSelftest(cfg, s, sg); err != nil {
			os.Exit(fatalLog("selftest.failed", err))
		}
		os.Exit(0)
	}
	if err := runNormal(cfg, s, sg); err != nil {
		os.Exit(fatalLog("run.failed", err))
	}
}
```

条件：见卡头前提；正常模式写 `<ENVELOPE_FILE>`（默认 `./out/envelope.bin`，父目录 0700、文件 0600），不监听、不联网；`--selftest` 不进入 `runNormal`。
检测/噪声：正常模式产生日志事件 `config.loaded`、`schema.loaded`、`envelope.marshal`、`envelope.write`、`envelope.verify`、`dispatch.response`、`transport.frame`、`dns.frame`、`run.ok`，未知 `<MESSAGE_TYPE>` 额外产生 `dispatch.unknown_type` 并以退出码 3 结束；日志与文件均为本机实验自产。

## 预期行为与失败分支

**正常流程（文档核对，未运行程序）**

1. 在隔离靶场临时目录执行 `Protobuf信封与会话帧 --selftest`：程序解析配置（默认值可通过 `--config`/`CSKF_*` 覆盖），加载 `labpb` 动态描述符（10 条消息与 8 个 DNS 枚举值），随机生成实验 HMAC 密钥并派生 `keyID`；随后依次验证六类会话控制消息的 `Envelope` 往返、`unknown type` 触发 `UnknownMessageType=true` 并被归为 `E_TYPE`、`Register` 审计字段、签名长度帧正常/篡改/长度不符/截断四条分支、HTTP gzip+Base64 往返与非法 Base64、DNS `INIT`/`POLL` 字段复用与 16 字节分片查询名、`OpenSession` 的 `commonpb.Request`/`Response` 嵌套字段，以及系统临时目录下 `cskf-envelope-*` 的写入/回读/验签/删除；每条断言输出 `PASS`，退出码 0。
2. 正常模式执行 `Protobuf信封与会话帧 --config cskf.json`：按 `<MESSAGE_TYPE>`（默认 `1`）构造 `Register`，填 `ActiveC2=mtls://127.0.0.1:8888`、`Uuid=a1b2c3d4e5f60718`、`Capabilities=3` 等测试值，`proto.Marshal` 成 `Envelope{ID=1, Type=1, Data=<Register>}`；加 42 字节实验签名头与 4 字节小端长度后写入 `./out/envelope.bin`，立即回读、验 HMAC、`proto.Unmarshal` 回 `Envelope`，经分发器得到 `Envelope{ID=1, Type=0, Data=<Response{TaskID=0f1e2d3c4b5a6978}>}` 并校验 `Response.Err` 为空；再输出 HTTP gzip+Base64 编码长度与 DNS `DATA_FROM_IMPLANT` 查询名数量（每 16 字节一片），退出码 0。
3. 切换 `<MESSAGE_TYPE>` 为 `2`–`6` 时分别构造 `BeaconRegister`（嵌套 `Register`、`Interval=60`、`Jitter=20`）、`BeaconTasks`（`repeated Envelope` 内含两条 `ID=101/102` 的 `Ping` 任务）、`SessionRegister`、`OpenSession`（`C2s=["mtls://127.0.0.1:8888"]`）与 `Ping`（`Nonce=31337`），同样完成封装、落盘回读与回执校验。

**失败分支**

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `-h` | 打印用法后退出，不读后续流程、不写文件 | 0 | `E_OK` |
| `--selftest` 全部断言通过 | 输出 `PASS` 摘要，写 `selftest.begin`/`selftest.ok`，删除临时文件 | 0 | `E_OK` |
| 未知命令行参数、缺值、多余位置参数、`--message-type`/`--envelope-id` 非法十进制 | 配置阶段拒绝，不创建目录、不写文件 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在 | 拒绝继续合并，不读默认文件 | 1 | `E_ARG`（`fatal`） |
| 配置 JSON 语法错、BOM、非 UTF-8、顶层非对象、重复键、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符（如 `message_type` 为字符串、`envelope_file` 为数字、`null`）或 `CSKF_MESSAGE_TYPE`/`CSKF_ENVELOPE_ID` 数字解析失败 | 合并阶段拒绝 | 3 | `E_VERIFY`（`fatal`） |
| `log_level` 非 `DEBUG/INFO/WARN/ERROR`；`envelope_file` 为空、超 260 字符、以 `/` 或 `\` 结尾、含 `..` 段 | 校验失败，不写文件 | 1 | `E_ARG`（`fatal`） |
| 配置或 `<ENVELOPE_FILE>` 读取/写入/创建父目录被拒 | 本地 I/O 失败 | 4 | `E_PERM`（`fatal`） |
| 回读 `<ENVELOPE_FILE>` 时文件不存在 | 缺失文件 | 1 | `E_NOT_FOUND`（`fatal`） |
| 帧长度小于 46 字节、声明长度为 0 或超过 1 MiB、声明长度与实际负载不符 | `parseFrame` 拒绝，主流程不进入分发 | 3 | `E_FRAME`（`fatal`/`run.failed`） |
| 帧算法号不是 `0x4c01`、`keyID` 不匹配、负载被篡改导致 HMAC 不符 | 验签失败，不解析 protobuf | 3 | `E_VERIFY`（`fatal`/`run.failed`） |
| `Envelope` 负载为空、超过 1 MiB 或 `proto.Unmarshal` 失败；已知类型 `Data` 不是对应消息的合法 wire 格式；响应 `Data` 为空 | 编解码/帧校验失败 | 3 | `E_FRAME`（`fatal`/`run.failed`） |
| `<MESSAGE_TYPE>` 不在 1–6（如 `--message-type 9999`）：分发返回 `Envelope{ID, UnknownMessageType:true}`，响应校验识别 | 写 `WARN dispatch.unknown_type`，主流程按 `E_TYPE` 结束 | 3 | `E_TYPE`（`dispatch.unknown_type`/`fatal`） |
| 响应信封 `ID` 不等于请求、`Type != 0` | 响应配对校验失败 | 3 | `E_VERIFY`（`fatal`/`run.failed`） |
| `Response.Err` 非空 | 视为远端返回错误 | 2 | `E_INTERNAL`（`fatal`/`run.failed`） |
| HTTP 编码器非法 Base64、gzip 头损坏、解压超 1 MiB；DNS 子域含非 Base32 字符、非规范填充位、总长超 254 | 编码器/DNS 帧校验失败（超限为 `E_FRAME`，编码损坏为 `E_VERIFY`） | 3 | `E_FRAME`/`E_VERIFY`（`fatal`/`run.failed`） |
| `crypto/rand` 失败、gzip 内部写失败、临时文件创建失败 | 本地内部错误 | 2 | `E_INTERNAL`（`fatal`） |
| `--selftest` 任一断言失败 | 立即停止后续断言，写 `fatal` 日志（`selftest.failed`） | 3 | `E_VERIFY`（`fatal`） |

## 对应检测观测

以下观测点按清单行要求、库内 [Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md)、[机制与源码拆解](../../Sliver源码架构/机制与源码拆解.md)、[任务模型与 Envelope](../../Sliver源码架构/拆解注释/任务模型与Envelope.md)、[mTLS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/mTLS%20C2.md)、[Audit Log.md](../../Sliver/docs/sliver-docs/pages/docs/md/Audit%20Log.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 与 [Sysmon 日志采集 README](../../../../../检测响应/Sysmon日志采集/README.md) 整理；本卡只做静态撰写与文档核对，未在真实网络、EDR 或真实 Sliver 部署下采集，规则名、阈值与未归档字段细节标「写卡时回填」。

- **明文 protobuf 的可见范围**：`Envelope` 与内层业务消息在传输层加密/编码内层才以明文存在。mTLS/WireGuard 路径下被动抓包只见 TLS 1.3 密文（TLS 1.3 握手证书与 alert 也加密）或 WireGuard UDP 密文，必须依赖服务端端点日志、数据库、内存取证或靶场配置的 TLS 密钥日志才能解析；HTTP(S) 路径下请求体先会话加密再经随机编码器（gzip/Base64 等），仅能看到 URL/头部形态与高熵体长度；DNS 路径下仅能看到查询名、QTYPE、应答 TTL/记录。`util/encoders`、`cryptography` 与 mTLS 签名密钥派生细节未随库内快照完整归档，具体编码字母表与加密参数**写卡时回填**。检测重点因此是元数据而非直接匹配 `Envelope` 字节。
- **`Type` 分布**：真实 Sliver 的 `Type` 是 `sliverpb.MsgNumber` 对消息全名推导的数值，`server/handlers/handlers.go:237-255` 的 `GetHandlers()` 只把 `MsgRegister`、`MsgTunnelData`、`MsgTunnelClose`、`MsgPing`、`MsgSocksData`、`MsgBeaconRegister`、`MsgBeaconTasks`、`MsgPivotPeerEnvelope`、`MsgPivotPeerFailure` 等固定消息分发给会话/beacon 处理器，非 pivot 列表进一步剔除 pivot 消息；其余 `MsgLsReq` 等通过植入体系统处理器表分派。`Type` 分布可在解密后流量、服务端调试日志（`sliver.json`）或 `sliver.db` 的 `BeaconTask.Type` 行观察到。判读：统计同一 `Uuid` 下 `Type` 的发散度，突然出现大量不在已知消息表中的类型或收到 `UnknownMessageType=true` 回执，提示版本不匹配或探测行为；具体 `MsgNumber` 数值需从对应版本生成代码或固定提交重新生成后核对，**写卡时回填**。
- **消息长度与帧长**：`Envelope` 的线上开销为字段 tag+varint，`Register` 因 18 个字段可达百余字节，`BeaconRegister` 额外嵌套 `Register` + `Interval/Jitter/NextCheckin`，`BeaconTasks` 随 `Tasks` 数量增长；mTLS/WireGuard 帧长 = `74 + 4 + len(Envelope)`（实验替身为 `42 + 4 + len(Envelope)`，不可混用），HTTP 体长为会话加密后编码器输出长度（gzip 占位符本卡自检为 `plain/encoded` 两组字节数），DNS 查询名为 `DNSMessage` 的 Base32 长度按 63 字符切标签并拼父域。观测字段：服务端日志/PCAP 的应用数据长度分布、HTTP `Content-Length` 或 chunked 体量、DNS `dns.log` 的 `query` 长度/标签数/`qtype_name`；Suricata `eve.json` 的 `http`/`dns` 字段与 Zeek `http.log`/`dns.log`。单看长度误报高（CDN、WebSocket、备份流量都会产生大/长随机数据），需与周期、目的地址和主机进程联判。
- **会话审计字段（`Register`/`Beacon`）**：真实 Sliver 把新会话、新 beacon 两类注册事件以 `Warn` 级写 `<SLIVER_ROOT_DIR>/logs/audit.json`（默认 `~/.sliver/logs/audit.json`），每行一个 JSON 对象：顶层 `level` 为 `warning`（RPC 条目为 `info`，只筛 `warn` 会漏掉注册），`msg` 是编码成字符串的 JSON，注册事件内含 `Session` 或 `Beacon` 与 `Register`（[sessions.go:105-120](../../Sliver源码架构/上游原文/sliver/server/handlers/sessions.go)、[beacons.go:107-122](../../Sliver源码架构/上游原文/sliver/server/handlers/beacons.go)）。`Register` 字段含 `Name`、`Hostname`、`Uuid`、`Username`、`Uid`、`Gid`、`Os`、`Arch`、`Pid`、`Filename`、`ActiveC2`、`Version`、`ReconnectInterval`、`ProxyURL`、`ConfigID`、`PeerID`、`Locale`、`Capabilities`；其中 `ActiveC2` 的 scheme（`mtls://`、`wg://`、`https://`、`dns://` 等）是传输类型最直接的落地证据，`Uuid` 用于与会话/任务聚合，`Filename`/`Pid` 可与主机进程表对账。`Beacon` 含 `Interval`、`Jitter`、`NextCheckin`、`Transport`、`RemoteAddress`。`audit.json` 只记录注册与（按官方 Audit Log 文档）一元 gRPC 请求，不含任务参数与结果，且请求条目在执行前写入；轮转默认 50 MB、20 个备份、90 天。实验程序日志使用 D02 JSON Lines 的 `session_id`/`task_id`/`bytes` 字段（`component=sliver-proto-frame`），不等同真实 `audit.json`。
- **`sliver.db` 任务行**：真实服务端数据库 `sliver.db` 的 beacon 任务表含 `Type`（消息类型号）、`Request`（任务 `Envelope` 的序列化请求）、`State`（PENDING/SENT/COMPLETED）、`SentAt`、`CompletedAt`、`Response`（结果 `Envelope.Data`），`beacons.go:124-217` 的 `beaconTasksHandler` 负责从 `BeaconTasks.Tasks` 反查任务行并更新状态；`server/rpc/rpc.go:217-260` 的异步路径在落库时保存 `Envelope{Type, Data}` 与从消息全名截取的任务描述。检测判据：同一 `Uuid` 的任务行出现非常规 `Type`、`SentAt` 与本机网络活动时间对齐、`Response` 长度异常、任务状态长时间停留在 SENT；数据库属服务端取证，读取需授权，不在正式卡写入真实查询结果。本卡不创建 `sliver.db`，自检只覆盖序列化与字段语义。
- **`UnknownMessageType` 与类型不匹配**：`Envelope.UnknownMessageType=true` 由植入体在 `default` 分支返回（`runner.go` 的 session/beacon 循环），服务端 `RequestContext` 收到后返回未知消息类型错误而不是超时；它说明双方消息表版本不一致或对端发送了植入体不认识的类型。观测：解密后流量中 `ID` 相同但 `Data` 为空、`UnknownMessageType` 置位的信封；本卡 `dispatch.unknown_type` 日志与 `E_TYPE` 退出码用于教学复现。误报面：自定义扩展、实验版本或代理篡改都可能造成类似现象，需结合版本与后续行为。
- **HTTP 编码器与 DNS 帧的流量侧特征**：HTTP 传输会话初始化用随机编码器与非对称密钥交换，之后 POST/GET 请求体高熵且 URL 随机路径段/参数名，不能靠单一 UA 或固定 URL 正则；可观测同一 Host 的 POST 体长度分布、204 空响应序列与随机编码器统计（[HTTP会话与信封](HTTP会话与信封.md) 与 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 第 2.2、2.5 节）。DNS 传输可见长 QNAME、63 字符标签、高熵子域与父域委派不匹配，以及 TXT 多条 ~254 字符高熵应答或 AAAA 的 16 字节块/TTL 跳变；检测须保留完整查询名并结合父域委派、查询频率与解析器日志（[DNS标签编码与分片](DNS标签编码与分片.md)）。Host 侧可按需开启 Sysmon 3（NetworkConnect，默认未启用需按目标端口选择性开启，记 `Image`/`DestinationIp`/`DestinationPort`）、Sysmon 22（DnsQuery，记录 `QueryName` 与进程关联，见 [Sysmon 日志采集 README](../../../../../检测响应/Sysmon日志采集/README.md)）；本卡程序本身不产生网络连接。
- **ATT&CK 回填与库内映射**：清单行要求写卡时回填 ATT&CK ID，本卡按官方页面核对口径（2026-12-22）回填——HTTP 应用层协议承载对应 `T1071.001`（Application Layer Protocol: Web Protocols）、DNS 承载对应 `T1071.004`（Application Layer Protocol: DNS），父技术 `T1071`；mTLS/WireGuard 与 HTTP 会话加密、DNS Age 会话密钥对应 `T1573`（Encrypted Channel）下的 `T1573.001`（Symmetric Cryptography）与 `T1573.002`（Asymmetric Cryptography）；protobuf 二进制信封与自定义帧可关联 `T1132`（Data Encoding）的二进制/非文本编码线索（按命中依据取舍）。库内衔接材料为 [Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)；库内尚无针对 Sliver protobuf 信封的成品 Sigma/Suricata/YARA 规则与精确阈值，**写卡时回填**，不虚构规则文件。

## 清理与回滚

- 本卡交付只新增目标 Markdown 文件，不修改系统配置、不启动服务、不提交二进制。验证时若把代码块另存为 `Protobuf信封与会话帧.go` 并在临时目录执行 `go mod init`/`go get`/`go build`：结束后删除临时目录内的 `Protobuf信封与会话帧`（Windows 加 `.exe`）、`go.mod`、`go.sum` 与编译缓存产生的本卡条目，确认仓库内只保留 Markdown。
- 删除实验输出：默认 `<ENVELOPE_FILE>` 为 `./out/envelope.bin`，清理时删除该文件；若父目录 `out/` 是本卡创建且为空，一并删除（Windows `Remove-Item -Recurse -Force .\out`，Bash `rm -rf ./out`）。若运行中手工指定了其它路径，按该路径删除，不删除工作目录外的文件。
- 清理临时文件与日志：`--selftest` 在系统临时目录创建 `cskf-envelope-*` 并 `defer` 删除；异常终止时检查 `%TEMP%`（Windows）或 `/tmp`（Linux）是否残留本卡生成的 `cskf-envelope-*`，确认归属后删除。重定向到文件的 JSON Lines 日志只保留在隔离临时目录，用完删除；临时 `cskf.json` 一并删除，不提交入库。
- 清理环境变量：若临时设置过 `CSKF_CONFIG`、`CSKF_MESSAGE_TYPE`、`CSKF_ENVELOPE_ID`、`CSKF_ENVELOPE_FILE`、`CSKF_LOG_LEVEL`，执行 `Remove-Item Env:CSKF_CONFIG,Env:CSKF_MESSAGE_TYPE,Env:CSKF_ENVELOPE_ID,Env:CSKF_ENVELOPE_FILE,Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`（PowerShell）或 `unset CSKF_CONFIG CSKF_MESSAGE_TYPE CSKF_ENVELOPE_ID CSKF_ENVELOPE_FILE CSKF_LOG_LEVEL`（Bash），再开新会话确认 `Get-ChildItem Env:CSKF_*` 为空。
- 回滚与复验：本卡不监听端口、不写注册表、不安装服务/计划任务、不改系统证书或 DNS 配置，因此无需服务/证书回滚；复验确认无残留 `Protobuf信封与会话帧(.exe)` 进程与文件、无 `out/envelope.bin`、无 `cskf-envelope-*` 临时文件、无指向本卡输出路径的环境变量、仓库仅新增本卡文档。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：卡头 7 字段、代码卡分段、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层配置注入、JSON Lines 日志、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-80 清单行与完成标准（本次只写目标卡，未修改清单与 README）。
- [控制通道与远程任务代码卡 README](../README.md)；[协议与帧格式约定](../协议与帧格式约定.md)（D03）；[server/API契约](../server/API契约.md)（D04）。
- 同目录已交付参考：[Sliver HTTP C2 会话与信封编解码](HTTP会话与信封.md)、[Sliver DNS C2 标签编码与分片](DNS标签编码与分片.md)、[Sliver mTLS C2 会话与证书](mTLS会话与证书.md)、[Sliver 源码对照与部署](源码对照与部署.md)。
- 上游源码与文档（均属 BishopFox/sliver 固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0，库内取得 2026-12-20）：[protobuf/sliverpb/sliver.proto](../../Sliver/protobuf/sliverpb/sliver.proto)、[protobuf/commonpb/common.proto](../../Sliver/protobuf/commonpb/common.proto)、[protobuf/dnspb/dns.proto](../../Sliver/protobuf/dnspb/dns.proto)、[server/c2/mtls.go](../../Sliver/server/c2/mtls.go)、[server/c2/wireguard.go](../../Sliver/server/c2/wireguard.go)、[server/c2/dns.go](../../Sliver/server/c2/dns.go)、[server/c2/http.go](../../Sliver/server/c2/http.go)、[server/c2/envelope_reader.go](../../Sliver/server/c2/envelope_reader.go)、[server/handlers/handlers.go](../../Sliver源码架构/上游原文/sliver/server/handlers/handlers.go)、[server/handlers/beacons.go](../../Sliver源码架构/上游原文/sliver/server/handlers/beacons.go)、[server/handlers/sessions.go](../../Sliver源码架构/上游原文/sliver/server/handlers/sessions.go)、[server/log/audit.go](../../Sliver源码架构/上游原文/sliver/server/log/audit.go)、[implant/sliver/runner/runner.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/runner/runner.go)、[mTLS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/mTLS%20C2.md)、[Audit Log.md](../../Sliver/docs/sliver-docs/pages/docs/md/Audit%20Log.md)、[Transport Encryption.md](../../Sliver/docs/sliver-docs/pages/docs/md/Transport%20Encryption.md)、[上游原文 README](../../Sliver源码架构/上游原文/README.md)。
- 库内拆解与对照：[Sliver 源码架构：机制与源码拆解](../../Sliver源码架构/机制与源码拆解.md)（第 3–5 节）、[任务模型与 Envelope](../../Sliver源码架构/拆解注释/任务模型与Envelope.md)、[传输层与信封编码](../../Sliver源码架构/拆解注释/传输层与信封编码.md)、[Sliver 源码架构检测映射](../../Sliver源码架构/检测映射.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集 README](../../../../../检测响应/Sysmon日志采集/README.md)。

### 官方文档与标准（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Protocol Buffers：Encoding | <https://protobuf.dev/programming-guides/encoding/> | proto3 wire type、varint、LEN 前缀、字段顺序与未知字段语义 |
| Go Documentation：google.golang.org/protobuf/proto | <https://pkg.go.dev/google.golang.org/protobuf/proto> | `MarshalOptions.Deterministic`、`Marshal`、`Unmarshal`、`Reset` |
| Go Documentation：google.golang.org/protobuf/types/dynamicpb | <https://pkg.go.dev/google.golang.org/protobuf/types/dynamicpb> | `NewMessage`、动态消息与 `protoreflect` 字段访问 |
| Go Documentation：google.golang.org/protobuf/reflect/protodesc | <https://pkg.go.dev/google.golang.org/protobuf/reflect/protodesc> | `NewFile` 由 `FileDescriptorProto` 构造文件描述符 |
| Go Documentation：descriptorpb | <https://pkg.go.dev/google.golang.org/protobuf/types/descriptorpb> | `FileDescriptorProto`、`DescriptorProto`、`FieldDescriptorProto`、`EnumDescriptorProto` |
| Go Documentation：encoding/base32、compress/gzip、crypto/hmac | <https://pkg.go.dev/encoding/base32> / <https://pkg.go.dev/compress/gzip> / <https://pkg.go.dev/crypto/hmac> | 标准 Base32 无填充、gzip 读写、HMAC-SHA256 常量时间比较 |
| RFC 4648（Base16/Base32/Base64 编码） | <https://www.rfc-editor.org/rfc/rfc4648> | §6 Base32 字母表、§3.3 字母表外字符拒绝、§3.5 填充位必须为零 |
| RFC 1952（GZIP 文件格式） | <https://www.rfc-editor.org/rfc/rfc1952> | gzip 头、压缩流与 CRC 校验格式 |
| RFC 1035（DNS 实现与规范） | <https://www.rfc-editor.org/rfc/rfc1035> | §2.3.4 标签 ≤63 octets、§3.1 域名 ≤255 octets |
| RFC 2606（保留示例域名） | <https://www.rfc-editor.org/rfc/rfc2606> | `.test` 保留用于测试与示例，不指向真实资产 |
| Go Documentation：bootstrap/minisign raw signature（Sliver 依赖概念） | <https://github.com/BishopFox/sliver> | 固定提交源码 `mtls.go:351-356` 说明 74 字节 raw 签名布局；本卡不复制其实现 |
| MITRE ATT&CK：T1071、T1071.001、T1071.004 | <https://attack.mitre.org/techniques/T1071/> / <https://attack.mitre.org/techniques/T1071/001/> / <https://attack.mitre.org/techniques/T1071/004/> | Application Layer Protocol（Web Protocols / DNS），2026-12-22 核对 |
| MITRE ATT&CK：T1573、T1573.001、T1573.002 | <https://attack.mitre.org/techniques/T1573/> / <https://attack.mitre.org/techniques/T1573/001/> / <https://attack.mitre.org/techniques/T1573/002/> | Encrypted Channel（Symmetric / Asymmetric Cryptography），2026-12-22 核对 |
| MITRE ATT&CK：T1132 | <https://attack.mitre.org/techniques/T1132/> | Data Encoding（protobuf 二进制与自定义帧的非文本编码关联），2026-12-22 核对 |
| BishopFox/sliver（GPL-3.0） | <https://github.com/BishopFox/sliver> | 固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（库内归档），本卡未复制其为可编译实现 |

### 许可

- 上游 BishopFox/sliver 源码及文档采用 GPL-3.0（SPDX `GPL-3.0-or-later`，许可证见 [Sliver/LICENSE](../../Sliver/LICENSE)），库内归档取得日期 2026-12-20；本卡只作字段号/布局的静态对照与短句引用，未复制大段上游代码，实验程序为自行编写、不导入上游包。
- 本卡原创部分（说明、对照整理、动态描述符实验程序、自检与注释）采用 MIT 许可，编写日期 2026-12-23。程序使用 Go 标准库与 `google.golang.org/protobuf`（BSD-3-Clause），均遵守各自原许可；`util/encoders` 字母表、`cryptography` 加密细节与真实 `sliverpb.Msg*` 常数因库内快照未归档标为待核实。


