# Sliver DNS C2 标签编码与分片
语言/运行时：Go 1.21+（本卡校验单元仅标准库；对照的 Sliver 服务端为 Go，使用 `github.com/miekg/dns`、`google.golang.org/protobuf`） ｜ 平台与架构：Linux/Windows/macOS（Go 跨平台；Sliver DNS 监听为 UDP 53，源码平台无关） ｜ 依赖与版本：校验单元为 Go 1.21+ 标准库、无第三方模块；静态对照 Sliver 提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（其 `go.mod` 记录 `miekg/dns v1.1.70`、`protobuf v1.36.12`） ｜ 前提与权限：仅授权隔离靶场；自建测试权威域（NS 委派到本地测试解析器）或本地解析器；能向 `<DNS_SERVER>` 发 DNS 查询；绑定 53 端口需管理员/root 或按靶场改用高端口；不配置真实公网域名 ｜ 动作：对照 `server/c2/dns.go` 与 `dnsclient.go` 说明 DNSMessage 标签编码、按 63 字符切标签构造 FQDN、A/AAAA/TXT 查询应答、按 Start/Stop/Size 重组，并给出纯标准库校验辅助单元 ｜ 占位符：`<DNS_DOMAIN>`、`<DNS_SERVER>`、`<CHUNK_SIZE>`、`<CHARACTER_STRING>` ｜ 证据状态：文档核对

## 用途与 Sliver DNS C2 协议要点

本卡用于离线理解 Sliver 的 DNS C2 线缆格式，并给自研 DNS/HTTP 混合服务端（R-C2X-96）或 DNS 权威服务端卡（R-C2X-61）提供对照与可编译的辅助校验代码。上游事实以库内归档源码为准：服务端监听器与处理器在 [Sliver/server/c2/dns.go](../../Sliver/server/c2/dns.go)（1217 行），植入体客户端在 [dnsclient.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/dnsclient/dnsclient.go)（1086 行），消息定义在 [dns.proto](../../Sliver/protobuf/dnspb/dns.proto)（第 5–29 行）与 [sliver.proto](../../Sliver/protobuf/sliverpb/sliver.proto)（第 33–39 行 `Envelope`）。两者同属 BishopFox/sliver 固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0，库内取得日期 2026-12-20（见 [上游原文 README](../../Sliver源码架构/上游原文/README.md)）；本卡只作静态阅读与文档核对，未编译、未运行 Sliver 服务端或植入体。

### 消息与标识

`DNSMessage` 只有六个字段：`Type`（枚举）、`ID`（`uint32`，低 24 位是 DNS 会话 ID、高 8 位是消息 ID）、`Start`、`Stop`、`Size`、`Data`（[dns.proto](../../Sliver/protobuf/dnspb/dns.proto) 第 22–29 行）。枚举 `NOP=0`、`INIT=2`、`POLL=3`、`CLOSE=4`、`MANIFEST=6`、`DATA_TO_IMPLANT=7`、`DATA_FROM_IMPLANT=8`、`CLEAR=9`，编号 1 被 `reserved`（第 5–16 行）。服务端掩码 `sessionIDBitMask = 0x00ffffff`、`messageIDBitMask = 0xff000000`（`dns.go:63-66`）；服务端 `msgID(id)` 与客户端 `msgID(id)` 都是 `uint32(id<<24) | sessionID`，`nextMsgID` 以 `% 255` 回绕（`dns.go:148-155`、`dnsclient.go:1049-1056`），服务端在分配外发消息 ID 时会跳过仍在保留缓冲中的 ID（`dns.go:169-180`）。**这里的 8 位 message ID 只是 Sliver 的外发消息编号，不是 D03 的 `tid`，24 位 DNS 会话 ID 也不是 D03 的 64 位十六进制 `sid`。**

### 编码、标签切分与 FQDN 构造

- 客户端 `NewDNSClient` 把父域规范成带前导点与末尾根点的形式（如 `.c2.lab.test.`），并算出一个查询名可用的“子域字符空间”：`254 - len(parent) - (1 + (254-len(parent))/64)`（`dnsclient.go:155-171`；[DNS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/DNS%20C2.md) 第 117–127 行给出同一公式与推导）。
- `SplitBuffer` 对每个分片 `proto.Marshal(DNSMessage)` 后 Base32 编码，逐字节扩大 `Data` 直到编码长度接近 `subdataSpace-1`；若 protobuf varint 边界让编码多出 2–4 个字符而越界，就回退 `stop--` 重编码（`dnsclient.go:723-774`）。
- `joinSubdataToParent` 每 63 个字符切一个标签、用 `.` 连接后拼接父域，并在总长超过 254（含末尾根点）时返回 `errMsgTooLong`（`dnsclient.go:895-913`）。展示形式总长 ≤254 时，RFC 1035 线缆编码（标签长度字节 + 根零字节）≤255 字节；单个标签 ≤63 字节（RFC 1035 §2.3.4、§3.1）。
- 服务端解码见 `decodeSubdata`：先去点并转小写，再调用 `encoders.Base32{}.Decode`，然后 `proto.Unmarshal`，最后对 **protobuf 原始字节**算 IEEE CRC32 供 A 记录回填（`dns.go:677-692`）。
- 客户端源码只出现 `encoders.Base32Encoder{}`（`dnsclient.go:170,198,320,567,615,923,935,1006`）；`util/encoders` 的源码与字母表没有随库内快照归档，因此“Base32 具体字母表、是否自定义、有无填充”只能标为 **待核实**，不能据注释直接等同 RFC 4648 §6。官方 [DNS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/DNS%20C2.md) 第 103–115 行写的是“先探测 Base58，异常时回退 Base32”，与本提交客户端只写 Base32 并做解析器指纹剔除的代码不一致；写卡与实现对照以库内固定提交源码为准，文档描述只作设计背景。
- 服务端 TXT 应答使用 `implantBase64 = encoders.Base64{}`（`dns.go:91`，注释写“custom alphabet”），同样因 `util/encoders` 未归档，具体字母表待核实；TXT 的每个字符串按 `MaxTXTLength`（默认 254）切分后放进同一条 TXT 记录（`dns.go:885-900`、`966-980`、`1068-1083`、`1114-1129`）。RFC 1035 §3.3/§3.3.14 规定每个 `<CHARACTER_STRING>` 为 1 字节长度前缀加内容，总长最多 256 字节，即内容最多 255 字节。

### 查询与记录类型

| 阶段 | 客户端请求 | 服务端应答（按 QTYPE 分支） | 源码位置 |
| --- | --- | --- | --- |
| 会话初始化 INIT | 默认 TXT；`notxt=true` 时 AAAA；`INIT` 数据可跨多个子域分片 | TXT：自定义 Base64 的 `DNSMessage`（加密后的 4 字节小端会话 ID）；AAAA：16 字节分片、末片补零；未收齐 INIT 时返回空 NOERROR | `dnsclient.go:269-383,385-428`；`dns.go:781-904,1198-1217` |
| 解析器指纹 NOP | A 查询；`Data` 为 8 字节随机数，`ID` 高 8 位为测试编号、低 24 位为会话 ID | A 记录：4 字节小端 CRC32（对解码后的 protobuf 计算） | `dnsclient.go:996-1046`；`dns.go:1135-1153` |
| 上行数据 `DATA_FROM_IMPLANT` | A 查询，每片一个 FQDN，`parallelSend` 不读取应答 | A 记录：4 字节小端 CRC32；`handleDataFromImplant` 只处理 `TypeA`，其他 QTYPE 得到空 NOERROR | `dnsclient.go:560-584`；`dns.go:987-1023,1006-1021` |
| 轮询 `POLL` | 默认 TXT；`notxt` 时 AAAA；`Data` 为 8 字节随机 nonce | `MANIFEST` 的 `DNSMessage{Type: MANIFEST, ID: msgID, Size: msgLen}`；无待发消息时 `Size=0`；支持按相同请求复用上次映射的 msgID | `dnsclient.go:451-506,915-925`；`dns.go:906-985` |
| 下行读取 `DATA_TO_IMPLANT` | 默认 TXT；`notxt` 时 AAAA；每片约 182 字节（TXT）或 192 字节（AAAA）原始响应 | 按 `Start`/`Stop` 读外发缓冲，应答 `DNSMessage{Start, Data}`（`Type` 未赋值即 0） | `dnsclient.go:586-707`；`dns.go:233-247,1025-1087` |
| 清除 `CLEAR` | A 查询，`Data` 为 8 字节随机 nonce，`ID` 为消息 ID | A 记录：4 字节小端 CRC32，同时删除服务端外发缓冲与该 msgID 的 DNS 请求映射 | `dnsclient.go:523-541,927-937`；`dns.go:249-285,1089-1133` |

`handlePoll` 的 AAAA 应答把 `chunkIdx<<8` 异或进 TTL（`dns.go:949-963`）；`handleDNSSessionInit` 与 `handleDataToImplant` 同样如此（`dns.go:869-883`、`1052-1066`），而 A、TXT 记录统一用 `s.TTL`（`StartDNSListener` 默认 0，`dns.go:106`）。`splitToChunks` 每次分配固定 `chunkSize` 并复制，因此 AAAA 末片会补零（`dns.go:1198-1217`）。服务端写出应答前设 `resp.Compress = true`（`dns.go:580-585`），但本快照 `StartDNSListener` 只创建 `Net: "udp"` 的 `dns.Server`（`dns.go:102-108`），库内未见 TCP 53 监听；UDP 报文超过 512 字节时按 RFC 1035 §4.2.1 应被截断并置 TC 位，而 TCP 回退需要服务端同时监听 TCP（§4.2.2），这是该提交的实现缺口/风险点。

### 分片、重组与丢片处理

- 服务端入站消息用 `IncomingPendingEnvelope(msg.ID, msg.Size)` 建 `PendingEnvelope`，`Insert` 把 `Data` 存入 `messages[Start]`，累计已收字节数，`received >= Size` 即标记 `complete`；`Reassemble` 对 `Start` 升序排序后拼接，并校验拼接长度是否等于 `Size`（`dns.go:301-317,388-437`）。**没有 `seq/total` 字段，分片边界由 `Start`/`Stop` 偏移和 `Size` 给出；同一 `Start` 的再次插入直接覆盖 map 值，不比较内容，也不检测重叠区间。**
- `ForwardCompletedEnvelope` 删除 pending、解密、反序列化 `sliverpb.Envelope`，按 `Envelope.ID != 0` 投递响应，否则按 `Envelope.Type` 查 handler 执行（`dns.go:319-370`）。
- INIT 的未完成重组有独立上限与回收：`defaultMaxPendingDNSInits=1024`、`defaultMaxDNSInitSize=16 KiB`、`defaultPendingDNSInitTTL=2 分钟`、GC 间隔 30 秒（`dns.go:70-86,511-561,715-779`）；但普通数据消息的 `incomingEnvelopes` 在 `dns.go` 中没有按消息的 TTL 或条数回收，会话结束才随对象释放（`dns.go:473-482` 仅清外发缓冲，`clearOutgoingEnvelopes` 也不清 `incomingEnvelopes`）。
- 客户端 `ReadEnvelope` 先发 `POLL`，解出 `MANIFEST`；`Size == 0` 返回 `(nil, nil)`；否则 `parallelRecv` 按 `bytesPerTxt`（TXT 182、`notxt` 192）并行发 `DATA_TO_IMPLANT`，收集器校验 `manifest.Size < Start` 或 `manifest.Size < Start+len(Data)` 时记 `ErrInvalidIndex`，否则 `copy(recvDataBuf[Start:], Data)`（`dnsclient.go:451-506,586-707`）。**`parallelRecv` 没有显式的“分片齐套”校验：缺失到达的数据区保持零值；空响应触发 `proto.Unmarshal` 失败时追加的是 `result.Err`（此时可能为 nil），见 `dnsclient.go:659-667`，调用方需自行检查，不能把返回的切片长度当作收齐依据。**
- 客户端超时/重试参数集中在 `ParseDNSOptions`：`timeout` 默认 5 秒、`retry-wait` 1 秒、`retry-count` 3、`workers-per-resolver` 2、`max-errors` 10，另支持 `notxt`、`force-resolv-conf`、`resolvers`（`dnsclient.go:101-138`）；它们传给 `NewGenericResolver`（`dnsclient.go:283-285`），但 resolver 实现未随快照归档，实际重试等待与超时分支 **待核实**。`parallelSend` 的 `DNSWork.Results` 为 nil，worker 不检查单次 A 查询错误，`parallelSend` 只等 `wg.Wait()`（`dnsclient.go:551-583,243-257`），所以发送丢片在该层不会被发现。

### TTL 与缓存影响

服务端记录 TTL 默认 `s.TTL = 0`（`dns.go:106`）；A 与 TXT 应答都写 0，而 AAAA 应答写 `uint32(msg_len) ^ (uint32(i)<<8)`（`dns.go:875-877,955-957,1058-1060`），这个值通常为非零，并非 RFC 1035 意义上的合理缓存时长，而是借 TTL 字段携带长度/片序信息。按 RFC 1035 §3.2.1、§4.1.3，TTL=0 表示该 RR 只用于当前事务、不应被缓存；因此同一 A/TXT 查询被解析器重传时通常会再次到达权威服务器，Sliver 的“重复查询即重传”才成立。但 DNS C2.md 第 79–81 行明确说解析器可能忽略 TTL、改写查询或丢包：若递归解析器不遵守 TTL=0，或 AAAA 应答按非零计算 TTL 被缓存，同一 `<QNAME, QTYPE, QCLASS>` 的重传会在 TTL 内命中缓存而不到达 `SliverDNSServer`，造成客户端认为重传成功但服务端未收到，或反过来拿到旧分片。`POLL` 与 `CLEAR` 的 `Data` 带 8 字节随机 nonce（`dnsclient.go:915-937`），每次 QNAME 不同，缓存命中面较小；`DATA_FROM_IMPLANT`、`DATA_TO_IMPLANT` 的确定性分片 QNAME 在缓存场景下风险更高。NXDOMAIN 由 `nameErrorResp` 返回且不带 SOA（`dns.go:694-699`）；按 RFC 2308 §3、§5，权威服务器报告 NXDOMAIN 应在 Authority 段带 SOA 才可负缓存，无 SOA 的负响应 SHOULD NOT 被缓存，但个别解析器仍可能自行做短暂负缓存，部署时要按实际递归/出口解析器验证。父域的委派与 NS/A 记录按 DNS C2.md 第 5–12 行建议约 5 分钟 TTL，这与“应答记录 TTL=0 避免缓存旧任务”是两件事。

### 与 D03/D04 的差异及适配对齐

[D03 协议与帧格式约定.md](../协议与帧格式约定.md) 的 DNS 约束（§4.3，第 127–132 行）和 [D04 server/API契约.md](../server/API契约.md) 的 §10.1（第 725–745 行）定义的是自研信封：紧凑 UTF-8 JSON 信封（`v/type/sid/tid/seq/total/enc/ts/data`，`result`/`error` 带 `rc`/`err`），Base32 用 RFC 4648 §6 字母表 `A–Z2–7`、标签内统一小写且可省略填充，标签 ≤63 字节、域名 ≤255 字节（含后缀），TXT 上行承载 `register/beacon/result`、TXT 下行承载 `register` 响应/`task`/`ack`/`error`，A 记录只用于短确认，无任务为空 TXT 或 `NXDOMAIN`（不得用 `SERVFAIL` 当无任务），应答 TTL 建议 0 或 ≤5 秒，重组超时 120 秒并按 `(sid, tid)` 与 `seq` 幂等去重。**Sliver 的线缆格式与 D03/D04 不兼容**：它用 protobuf `Envelope{ID,Type,Data,UnknownMessageType}` 与 `DNSMessage{Type,ID,Start,Stop,Size,Data}`，用 Start/Stop 偏移而不是 `seq/total`，A 记录承载 4 字节 CRC32，TXT 用自定义 Base64，AAAA 用固定 16 字节分片与 TTL 编码，且没有 JSON 信封字段。

若要把 D03 信封适配到 Sliver 风格的 DNS 承载（只作映射设计，不是声称现有 Sliver 兼容；具体标签布局与 TTL 以 R-C2X-61/96 写卡为准）：

- 外层仍可用“会话/消息标识 + 偏移”的记录头承载 D03 信封字节：先把 D03 信封序列化为紧凑 UTF-8 JSON 字节，再按 `<CHUNK_SIZE>` 切片并 Base32（RFC 4648 §6，小写、无填充）编码；每个分片记录头保留 `ID`、`Start`、`Stop`、`Size`，`Data` 放该片信封字节。D03 的 `seq`/`total` 留在信封 JSON 内，`seq` 与 `Start` 必须一致（例如固定分片大小时 `seq = Start / 分片字节数`），接收端先按 DNS 标签还原信封 JSON，再按 D03 §5 以 `(sid, tid)` 和 `seq` 重组；不得用 DNS 8 位消息 ID 代替 `tid`（D03 §4.3 第 131 行）。
- D03 `sid` 是 16 位小写十六进制（64 位随机数），Sliver DNS 只有 24 位会话 ID；适配层必须维护 `sid ↔ dnsSessionID` 映射表并在日志/应答中回显完整 `sid`，不能把 24 位值直接当 `sid` 输出。`tid`、`type`、`rc`、`err` 全部保留在信封 JSON 或 `data` 内。
- 重复 `seq`/重复分片：相同字节按幂等重传忽略；相同 `seq` 不同内容或头部字段冲突返回 `E_FRAG` 并丢弃该 `(sid, tid)` 缓冲（D03 §5.2）。D03 的 120 秒重组超时从首片到达起算，超时删缓冲并记 `E_TIMEOUT`；Sliver 普通数据消息在 `dns.go` 中没有该计时器，适配层必须自行加。DNS 重传可能导致重复到达，不能依赖底层去重。
- 编码字母表冲突：D03 要求 RFC 4648 §6 标准字母表，而 Sliver 快照的 `util/encoders` 字母表未归档；适配时应显式选用 RFC 4648 并在两端固定同一实现，或先核对实际 `util/encoders` 源码再决定，不能仅凭“Base32”名称假定一致。
- 记录类型与空任务：按 D04 §10.1，上行 `beacon`/`result` 与下行 `task`/`ack`/`error` 用 TXT，短确认才用 A；无任务回空 TXT 或 `NXDOMAIN`，客户端两者都视为本轮无任务；`E_AUTH`/`E_PERM` 可映射 `REFUSED`，`E_NOT_FOUND` 可映射 `NXDOMAIN`，其余错误在 TXT 内回 `error` 信封；TTL 取 0 或 ≤5 秒。
- 占位符补全说明（按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md) 命名规则，因本任务只允许修改本卡，D02 第 2 节与 D18 术语表的登记由维护者合并）：`<DNS_SERVER>` 沿用 D02 §2.6（默认 `127.0.0.1:53`，JSON 字段 `dns_server`，环境变量 `CSKF_DNS_SERVER`）。`<DNS_DOMAIN>` 为新增项：类型 host，默认 `c2.lab.test.`（RFC 2606 保留 `.test`），JSON 字段 `dns_domain`，环境变量 `CSKF_DNS_DOMAIN`，编译期默认宏 `CSKF_DNS_DOMAIN_DEFAULT`，写法为不带 `http://`、端口与路径的测试 FQDN，末尾可带根点。`<CHUNK_SIZE>` 为新增项：类型 uint32，默认 `32`，取值范围 `1–128`（DNS 专用单片原始字节上限，不是 D02 的 `<MAX_CHUNK>` 65536），JSON 字段 `chunk_size`，环境变量 `CSKF_CHUNK_SIZE`，编译期默认宏 `CSKF_CHUNK_SIZE_DEFAULT`。三个占位符均应通过配置注入，不把真实域名或地址写入源码常量。

## 上游关键代码摘录

以下摘录均来自库内归档的固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`（GPL-3.0，取得 2026-12-20），只保留解释本卡所需片段并加中文注；完整上下文请打开对应相对链接与行号。摘录不是可编译整体，不随本卡构建。

第一段摘录 [server/c2/dns.go](../../Sliver/server/c2/dns.go) 第 63–86、677–692 行（固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`）的常量与 `decodeSubdata` 解码、CRC32 路径，说明子域如何变成 `DNSMessage` 以及校验和按哪份字节计算：
```go
// 摘自 ../../Sliver/server/c2/dns.go 第 63–86、677–692 行（提交 42770b9b…，GPL-3.0；中文注为补写）
const (
	sessionIDBitMask = 0x00ffffff // 低 24 位取 DNS 会话 ID
	messageIDBitMask = 0xff000000 // 高 8 位取消息 ID
	defaultMaxTXTLength = 254     // 单条 TXT 字符串内容上限；RFC 1035 允许到 255
	defaultMaxPendingDNSInits = 1024
	defaultPendingDNSInitTTL = 2 * time.Minute // 仅 INIT 的未完成重组计时
	defaultMaxDNSInitSize = 16 * 1024
	defaultMaxDNSOutgoingMessages = 128
	defaultMaxDNSOutgoingBytes = 16 * 1024 * 1024
	dnsMessageIDCount = 255       // 外发消息 ID 取值数，回绕时避开仍在缓冲的 ID
)

func (s *SliverDNSServer) decodeSubdata(subdomain string) (*dnspb.DNSMessage, uint32, error) {
	// 去掉标签分隔点并转小写，消除 DNS 大小写不敏感带来的差异；随后才做 Base32 解码
	subdata := strings.ToLower(strings.Join(strings.Split(subdomain, "."), ""))
	data, err := encoders.Base32{}.Decode([]byte(subdata)) // util/encoders 字母表未归档，待核实
	if err != nil {
		return nil, 0, ErrInvalidMsg
	}
	msg := &dnspb.DNSMessage{}
	if err := proto.Unmarshal(data, msg); err != nil {
		return nil, 0, ErrInvalidMsg
	}
	// 校验和按解码后的 protobuf 原始字节算，不按业务明文；用于 A 记录应答回填与客户端指纹比对
	return msg, crc32.ChecksumIEEE(data), nil
}
```
条件：仅用于静态对照固定提交源码，需同时保留 GPL-3.0 许可与出处；不把该摘录编译或部署到非授权环境。
检测/噪声：静态源码证据本身不产生流量；`dns.go:682` 的 `dnsLog.Debugf("subdata = %s", subdata)` 会在 DEBUG 日志打印子域编码串，采集调试日志会暴露密文分片，属于敏感噪声。
第二段摘录 [dnsclient.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/dnsclient/dnsclient.go) 第 169–170、743–774、895–913 行（固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`）中 `SplitBuffer` 的逐字节试探、varint 越界回退与 `joinSubdataToParent` 的 63 字符标签切分，说明 `<CHUNK_SIZE>` 与子域空间如何决定每片大小：
```go
// 摘自 ../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/dnsclient/dnsclient.go 第 169–170、743–774、895–913 行（固定提交 42770b9b…，GPL-3.0；节选，省略错误分支）
// NewDNSClient 中计算子域空间并固定使用 Base32Encoder：
// subdataSpace: 254 - len(parent) - (1 + (254-len(parent))/64), base32: encoders.Base32Encoder{}
for len(encoded) < (s.subdataSpace-1) && stop < len(data) {
	stop++                                 // 每轮多纳入 1 字节载荷
	msg.Data = data[start:stop]            // msg.Start 已设为当前 start
	encoded, err = encodeDNSMessage(msg, encoder) // proto.Marshal(DNSMessage) 后 Base32 编码
	if err != nil { return nil, err }
}
// protobuf varint 在 Data 长度 127→128 等多字节边界会让编码突增，逐字节退回直到放得下
for s.subdataSpace < len(encoded) && stop > start {
	stop--
	msg.Data = data[start:stop]
	encoded, err = encodeDNSMessage(msg, encoder)
	if err != nil { return nil, err }
}
if stop <= start { return nil, errMsgTooLong } // 1 字节都放不下才算超长
lastLen = len(msg.Data)                       // 记录本片装入字节数，供下一轮估算起点

func (s *SliverDNSClient) joinSubdataToParent(subdata string) (string, error) {
	if s.subdataSpace < len(subdata) { return "", errMsgTooLong } // 加分隔点前先查空间
	subdomains := []string{}
	for index := 0; index < len(subdata); index += 63 { // 每 63 字符一个 DNS 标签
		stop := index + 63
		if len(subdata) < stop { stop = len(subdata) }
		subdomains = append(subdomains, subdata[index:stop])
	}
	domain := strings.Join(subdomains, ".") + s.parent // s.parent 形如 ".c2.lab.test."
	if 254 < len(domain) { return "", errMsgTooLong }  // 254 字符含末尾根点，对应线缆 ≤255 字节
	return domain, nil
}
```
条件：只读对照 Go 源码，不要求本地具备 `miekg/dns`、protobuf 与 Sliver 完整仓库；不执行该客户端。
检测/噪声：单个 QNAME 的编码子域接近 `subdataSpace`、标签多为 63 字符且高熵；`Start`/`Stop`/`Size` 等 protobuf 字段进入查询名，DNS 日志可见固定父域后缀下的异常长查询。
第三段摘录 [server/c2/dns.go](../../Sliver/server/c2/dns.go) 第 301–317、388–437 行（固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`）中 `PendingEnvelope` 的按偏移重组，说明“按 seq 重组”在 Sliver 中实际是对 `Start` 排序并核对 `Size`：
```go
// 摘自 ../../Sliver/server/c2/dns.go 第 301–317、388–437 行（固定提交 42770b9b…，GPL-3.0；节选）
func (s *DNSSession) IncomingPendingEnvelope(msgID uint32, size uint32) *PendingEnvelope {
	s.incomingMutex.Lock()
	defer s.incomingMutex.Unlock()
	if pendingMsg, ok := s.incomingEnvelopes[msgID]; ok { return pendingMsg } // 以完整 msgID 为键
	pendingMsg := &PendingEnvelope{Size: size, received: 0, messages: map[uint32][]byte{}, mutex: &sync.Mutex{}, complete: false}
	s.incomingEnvelopes[msgID] = pendingMsg
	return pendingMsg
}

func (p *PendingEnvelope) Reassemble() ([]byte, error) {
	p.mutex.Lock()
	defer p.mutex.Unlock()
	if !p.complete { return nil, fmt.Errorf("pending message not complete %d of %d", p.received, p.Size) }
	buffer := []byte{}
	keys := []uint32{}
	for k := range p.messages { keys = append(keys, k) }
	if 1 < len(keys) { sort.Slice(keys, func(i, j int) bool { return keys[i] < keys[j] }) } // 按 Start 升序
	for _, k := range keys { buffer = append(buffer, p.messages[k]...) }
	if len(buffer) != int(p.Size) { return nil, fmt.Errorf("invalid data size %d expected %d", len(buffer), p.Size) }
	return buffer, nil
}

func (p *PendingEnvelope) Insert(dnsMsg *dnspb.DNSMessage) bool {
	p.mutex.Lock()
	defer p.mutex.Unlock()
	if p.complete { return false } // 已完成后再到分片直接忽略
	p.messages[dnsMsg.Start] = bytes.NewBuffer(dnsMsg.Data).Bytes() // 相同 Start 覆盖旧值，不比较内容
	total := uint32(0)
	for k := range p.messages { total += uint32(len(p.messages[k])) } // 按已存分片键重新累计
	p.received = total
	p.complete = p.received >= p.Size // 收到字节数达到声明 Size 即认为完整
	return p.complete
}
```
条件：仅隔离靶场对照；普通数据消息的 pending 在 `dns.go` 中没有按消息的 TTL/条数上限，不能把该实现直接暴露在不可信网络。
检测/噪声：缺片时服务端不产生 NXDOMAIN/错误应答（A 查询仍回 CRC32），只在内存保留 pending；长时间大量不同 msgID 会形成内存驻留，属于资源类检测/噪声点。
第四段摘录 [server/c2/dns.go](../../Sliver/server/c2/dns.go) 第 1006–1022、944–985、1198–1217 行（固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`）中按 QTYPE 编码应答的分支，说明 A 记录回填 CRC32、TXT 用自定义 Base64 与 254 字符切片、AAAA 用 16 字节补零并把片序/长度写入 TTL：
```go
// 摘自 ../../Sliver/server/c2/dns.go 第 1006–1022、944–985、1198–1217 行（固定提交 42770b9b…，GPL-3.0；节选，省略错误分支）
// handleDataFromImplant：仅对 A 查询给出应答，其他 QTYPE 不在 switch 中处理
case dns.TypeA:
	resp.Authoritative = true
	respBuf := make([]byte, 4)
	binary.LittleEndian.PutUint32(respBuf, checksum) // 4 字节小端 CRC32 作为 IPv4 地址
	resp.Answer = append(resp.Answer, &dns.A{
		Hdr: dns.RR_Header{Name: q.Name, Rrtype: dns.TypeA, Class: dns.ClassINET, Ttl: s.TTL},
		A:   respBuf,
	})

// handlePoll：按请求类型组装 MANIFEST 应答
case dns.TypeAAAA:
	chunks := splitToChunks(respData, 16) // 每片固定 16 字节，末片补零
	msg_len := len(respData)
	for i, chunk := range chunks {
		ttl := uint32(msg_len)
		chunkIdx := uint32(i) << 8
		ttl = ttl ^ chunkIdx // 借 TTL 字段携带消息长度与片序，非普通缓存时长
		a_record := &dns.AAAA{Hdr: dns.RR_Header{Name: q.Name, Rrtype: dns.TypeAAAA, Class: dns.ClassINET, Ttl: ttl}, AAAA: chunk}
		resp.Answer = append(resp.Answer, a_record)
	}
case dns.TypeTXT:
	rawTxt, _ := implantBase64.Encode(respData) // 自定义字母表 Base64，未归档
	respTxt := string(rawTxt)
	txts := []string{}
	for start, stop := 0, 0; stop < len(respTxt); start = stop {
		stop += s.MaxTXTLength // 默认 254，每个字符串放进同一条 TXT 的 Txt 切片
		if len(respTxt) < stop { stop = len(respTxt) }
		txts = append(txts, respTxt[start:stop])
	}
	txt := &dns.TXT{Hdr: dns.RR_Header{Name: q.Name, Rrtype: dns.TypeTXT, Class: dns.ClassINET, Ttl: s.TTL}, Txt: txts}
	resp.Answer = append(resp.Answer, txt)

func splitToChunks(data []byte, chunkSize int) [][]byte {
	var chunks [][]byte
	for i := 0; i < len(data); i += chunkSize {
		end := i + chunkSize
		if end > len(data) { end = len(data) }
		chunk := make([]byte, chunkSize) // 分配完整 chunkSize，末片剩余字节为 0
		copy(chunk, data[i:end])
		chunks = append(chunks, chunk)
	}
	return chunks
}
```
条件：只作源码对照；实际部署要校验 TXT/AAAA 响应是否超过 UDP 512 字节、解析器是否按 TTL=0 不缓存，以及本快照缺少 TCP 53 回退的限制。
检测/噪声：TXT 应答含多条 254 字符左右的高熵字符串；AAAA 应答出现多个 16 字节块且 TTL 值随长度/片序跳变；A 应答把 CRC32 当 IP，单看 IP 值可能像任意公网地址，属于易误报字段，应结合查询名长度与周期。
第五段摘录 [dnsclient.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/dnsclient/dnsclient.go) 第 473–506、591–638、659–701 行（固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`）中清单读取与并行读取的索引检查，说明响应如何解析、按 182/192 字节切请求、以及缺片/越界检查的实际边界：
```go
// 摘自 ../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/dnsclient/dnsclient.go 第 473–506、591–638、659–701 行（固定提交 42770b9b…，GPL-3.0；节选）
if s.noTXT {
	respData, _, err = resolver.AAAA(domain) // 默认分支走 resolver.TXT(domain)
} else {
	respData, _, err = resolver.TXT(domain)
}
if len(respData) < 1 { return nil, nil } // 空应答直接返回 nil
dnsMsg := &dnspb.DNSMessage{}
err = proto.Unmarshal(respData, dnsMsg)
if dnsMsg.Type != dnspb.DNSMessageType_MANIFEST { return nil, ErrInvalidResponse }
if dnsMsg.Size == 0 { return nil, nil } // 空清单表示本轮无待读消息
ciphertext, err := s.parallelRecv(dnsMsg)
...
bytesPerTxt := uint32(182) // noTXT 时取 192
for start := uint32(0); start < manifest.Size; start += bytesPerTxt {
	stop := start + bytesPerTxt
	if manifest.Size < stop { stop = manifest.Size }
	recvMsg, _ := proto.Marshal(&dnspb.DNSMessage{ID: manifest.ID, Type: dnspb.DNSMessageType_DATA_TO_IMPLANT, Start: start, Stop: stop})
	encodedMsg, _ := s.base32.Encode(recvMsg) // 请求元数据本身也编码成子域
	domain, err := s.joinSubdataToParent(string(encodedMsg))
	...
	s.recvQueue <- &DNSWork{QueryType: dns.TypeTXT, Domain: domain, Wg: wg, Results: results} // noTXT 用 TypeAAAA
}
...
recvMsg := &dnspb.DNSMessage{}
err := proto.Unmarshal(result.Data, recvMsg)
if err != nil {
	errors = append(errors, result.Err) // 注意此处追加的是 result.Err，可能为 nil
	continue
}
if manifest.Size < recvMsg.Start || int(manifest.Size) < int(recvMsg.Start)+len(recvMsg.Data) {
	errors = append(errors, ErrInvalidIndex) // 只检查上界/越界，不检查 Stop 与是否收齐
	continue
}
copy(recvDataBuf[recvMsg.Start:], recvMsg.Data) // 未到达区间保持零值
```
条件：静态对照，不运行植入体、不向任何解析器发查询；空/缺片处理的真实行为依赖未归档的 resolver 实现。
检测/噪声：读阶段会产生一批几乎同时发出的 TXT（或 AAAA）查询，子域编码的是 `Start`/`Stop` 元数据而非随机 nonce，长度固定且可预测；与 `POLL` 的随机 nonce 查询形成节奏差异。
第六段摘录 [dnsclient.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/dnsclient/dnsclient.go) 第 101–138、996–1034 行（固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`）中解析器指纹与超时选项，说明 A 记录 CRC32 如何校验、哪些默认值决定重试与 worker 数：
```go
// 摘自 ../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/dnsclient/dnsclient.go 第 101–138、996–1034 行（固定提交 42770b9b…，GPL-3.0；节选）
// ParseDNSOptions 默认值：timeout=5s、retry-wait=1s、retry-count=3、workers-per-resolver=2（<1 回退）、max-errors=10（<0 回退）
data, rtt, err := resolver.A(domain) // fingerprintMsg 构造 NOP + 8 字节随机 Data，ID 高 8 位为测试编号
if err != nil || len(data) < 1 {
	meta.Errors++
	continue
}
if fingerChecksum != binary.LittleEndian.Uint32(data) { // 服务端 A 记录回填 CRC32，按小端比对
	meta.Errors++
	continue
}
s.recordMetrics(meta, rtt) // 记录 RTT；随后只要 Errors>0，该解析器就从 resolvers 剔除
```
条件：仅用作理解解析器指纹与客户端超时默认值；`NewGenericResolver` 的重试实现未归档，不能据默认参数推断每次重试的具体间隔。
检测/噪声：会话建立后立刻出现一串 NOP 查询（短子域、A 类型、每次 8 字节随机数），随后是周期性 `POLL`；NOP 高频短查询是客户端行为特征，但 CDN/健康检查也常见类似短查询，需与父域委派和后续 TXT/A 流量联合判断。

## 独立校验单元（Go 1.21+ 纯标准库）

下面单元把 Sliver 的“记录字段语义”（`Type/ID/Start/Stop/Size/Data`）与“标签编码→分片→FQDN→解码→按 Start 重组”流程压缩为一个可独立 `go build` 的离线程序。它使用标准库 `encoding/base32` 的 RFC 4648 §6 字母表（不是 Sliver 未归档的自定义字母表），记录头用 17 字节固定小端格式代替 protobuf；这不影响演示标签长度、字符集校验、超长/非法字符、乱序/重复/缺片/重叠等分支。单元不调用 `net.Dial` 或 DNS 解析，只对 `<DNS_SERVER>` 做格式校验；占位符通过命令行、`CSKF_*` 环境变量、`cskf.json` 字段与默认值注入。
```go
// dnscheck.go — Sliver DNS C2 标签编码、分片与重组的纯标准库校验单元。
// 仅做本地字符串/字节运算，不解析域名、不连接 DNS 服务器、不发送任何网络报文。
package main

import (
	"bytes"
	"encoding/base32"
	"encoding/binary"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"net"
	"os"
	"sort"
	"strconv"
	"strings"
)

const (
	// 与 Sliver protobuf/dnspb/dns.proto 的枚举值保持一致：NOP=0、DATA_TO_IMPLANT=7、DATA_FROM_IMPLANT=8。
	msgTypeNOP     = 0
	msgTypeToImp   = 7
	msgTypeFromImp = 8

	// RFC 1035 展示形式上限：单标签 63 字符；Sliver joinSubdataToParent 用 254 字符（含末尾根点）判超长。
	maxLabelLen  = 63
	maxDomainLen = 254
	// 本单元的简化记录头：1 字节 Type + 4×uint32 小端（ID/Start/Stop/Size）= 17 字节；
	// 与 Sliver 的 protobuf DNSMessage 字段语义相同，但不是它的线缆字节。
	recordHeaderLen = 17
	// 默认值取 RFC 2606 保留的 .test 与回环地址，只用于离线自检。
	defaultDNSDomain = "c2.lab.test."
	defaultDNSServer = "127.0.0.1:53"
	defaultChunkSize = 32
	maxChunkSize     = 128
	maxMessageSize   = 1 << 20 // 校验单元自设的单条消息上限 1 MiB（Sliver 本身没有此常量）
	maxFragments     = 1024
)

var (
	ErrTooLong    = errors.New("E_VERIFY 超长")
	ErrInvalid    = errors.New("E_VERIFY 非法输入")
	ErrConflict   = errors.New("E_VERIFY 重复分片内容冲突")
	ErrOverlap    = errors.New("E_VERIFY 分片区间重叠")
	ErrIncomplete = errors.New("E_VERIFY 缺片未收齐")
)

// base32NoPad 是 RFC 4648 §6 的 Base32（A–Z、2–7）无填充编码。
// 注意：Sliver 使用自带的 util/encoders.Base32 / Base32Encoder，其字母表未随库内快照归档；
// 本单元为可编译自足而使用标准库 RFC 4648 字母表，不宣称与 Sliver 线缆逐字节兼容。
var base32NoPad = base32.StdEncoding.WithPadding(base32.NoPadding)

// dnsRecord 对应 Sliver protobuf 的 DNSMessage 字段语义：按 Start/Stop 字节偏移分片，Size 为完整消息长度。
type dnsRecord struct {
	Type  uint32
	ID    uint32
	Start uint32
	Stop  uint32
	Size  uint32
	Data  []byte
}

func marshalRecord(r dnsRecord) ([]byte, error) {
	if r.Type > 255 {
		return nil, fmt.Errorf("%w: Type=%d 超出 1 字节", ErrInvalid, r.Type)
	}
	if r.Stop <= r.Start || r.Stop > r.Size || uint32(len(r.Data)) != r.Stop-r.Start {
		return nil, fmt.Errorf("%w: 分片边界 Start=%d Stop=%d Size=%d len=%d 不一致", ErrInvalid, r.Start, r.Stop, r.Size, len(r.Data))
	}
	buf := make([]byte, recordHeaderLen+len(r.Data))
	buf[0] = byte(r.Type)
	binary.LittleEndian.PutUint32(buf[1:5], r.ID)
	binary.LittleEndian.PutUint32(buf[5:9], r.Start)
	binary.LittleEndian.PutUint32(buf[9:13], r.Stop)
	binary.LittleEndian.PutUint32(buf[13:17], r.Size)
	copy(buf[recordHeaderLen:], r.Data)
	return buf, nil
}

func unmarshalRecord(raw []byte) (dnsRecord, error) {
	if len(raw) < recordHeaderLen {
		return dnsRecord{}, fmt.Errorf("%w: 记录仅 %d 字节", ErrInvalid, len(raw))
	}
	r := dnsRecord{
		Type:  uint32(raw[0]),
		ID:    binary.LittleEndian.Uint32(raw[1:5]),
		Start: binary.LittleEndian.Uint32(raw[5:9]),
		Stop:  binary.LittleEndian.Uint32(raw[9:13]),
		Size:  binary.LittleEndian.Uint32(raw[13:17]),
		Data:  append([]byte(nil), raw[recordHeaderLen:]...),
	}
	if r.Stop <= r.Start || r.Stop > r.Size || uint32(len(r.Data)) != r.Stop-r.Start {
		return dnsRecord{}, fmt.Errorf("%w: 记录边界不一致", ErrInvalid)
	}
	return r, nil
}

func encodeSubdata(raw []byte) string {
	// DNS 大小写不敏感：统一输出小写，服务端解码前也转小写（server/c2/dns.go:681）。
	return strings.ToLower(base32NoPad.EncodeToString(raw))
}

func decodeSubdata(sub string) ([]byte, error) {
	if sub == "" {
		return nil, fmt.Errorf("%w: 空子域数据", ErrInvalid)
	}
	// 逐字符校验 Base32 小写字母表；字母表外字符一律拒绝（RFC 4648 §3.3）。
	for i := 0; i < len(sub); i++ {
		c := sub[i]
		if !((c >= 'a' && c <= 'z') || (c >= '2' && c <= '7')) {
			return nil, fmt.Errorf("%w: 非法字符 %q 位于偏移 %d", ErrInvalid, c, i)
		}
	}
	raw, err := base32NoPad.DecodeString(strings.ToUpper(sub))
	if err != nil {
		return nil, fmt.Errorf("%w: Base32 解码失败: %v", ErrInvalid, err)
	}
	// 规范编码校验：拒绝末尾非零填充位（RFC 4648 §3.5）。
	if encodeSubdata(raw) != sub {
		return nil, fmt.Errorf("%w: 非规范 Base32 编码（尾部填充位非零）", ErrInvalid)
	}
	return raw, nil
}

// validateHostDomain 校验普通域名（去掉首尾点后）符合 [a-z0-9-] 标签规则。
func validateHostDomain(d string) error {
	if d == "" {
		return fmt.Errorf("%w: 域名为空", ErrInvalid)
	}
	if len(d)+1 > 253 {
		return fmt.Errorf("%w: 域名文本长度 %d 超过 252", ErrTooLong, len(d))
	}
	for _, label := range strings.Split(d, ".") {
		if len(label) < 1 {
			return fmt.Errorf("%w: 域 %q 含空标签", ErrInvalid, d)
		}
		if len(label) > maxLabelLen {
			return fmt.Errorf("%w: 标签 %q 长度 %d 超过 63", ErrTooLong, label, len(label))
		}
		if label[0] == '-' || label[len(label)-1] == '-' {
			return fmt.Errorf("%w: 标签 %q 以连字符开头或结尾", ErrInvalid, label)
		}
		for i := 0; i < len(label); i++ {
			c := label[i]
			if !((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-') {
				return fmt.Errorf("%w: 标签 %q 含非法字符 %q", ErrInvalid, label, c)
			}
		}
	}
	return nil
}

// normalizeParent 复现 dnsclient.go:156：把父域规范成 ".parent."（前导点用于拼接子域，末尾根点保留）。
func normalizeParent(domain string) (string, error) {
	d := strings.ToLower(strings.TrimSpace(domain))
	d = strings.TrimPrefix(d, ".")
	d = strings.TrimSuffix(d, ".")
	if err := validateHostDomain(d); err != nil {
		return "", err
	}
	parent := "." + d + "."
	if len(parent) > 254 {
		return "", fmt.Errorf("%w: 父域 %q 过长", ErrTooLong, d)
	}
	return parent, nil
}

// subdataSpace 复现 dnsclient.go:169 的容量公式：
// 254 - len(parent) - (1 + (254-len(parent))/64)，预留每 64 字符新增一个分隔点与边界余量。
func subdataSpace(parent string) int {
	return 254 - len(parent) - (1 + (254-len(parent))/64)
}

// validateEncodedLabel 校验编码标签：1–63 字节、仅小写 Base32 字符 a–z 与 2–7。
func validateEncodedLabel(label string) error {
	if len(label) < 1 || len(label) > maxLabelLen {
		return fmt.Errorf("%w: 编码标签长度 %d 不在 1–63", ErrTooLong, len(label))
	}
	for i := 0; i < len(label); i++ {
		c := label[i]
		if !((c >= 'a' && c <= 'z') || (c >= '2' && c <= '7')) {
			return fmt.Errorf("%w: 编码标签含非法字符 %q（应为小写 a–z/2–7）", ErrInvalid, c)
		}
	}
	return nil
}
```
```go

// buildFQDN 复现 dnsclient.go:895-913：按 63 字符切标签、拼父域，并检查总长 ≤254（含末尾根点）。
func buildFQDN(encoded, parent string) (string, error) {
	if len(encoded) == 0 {
		return "", fmt.Errorf("%w: 空编码串", ErrInvalid)
	}
	space := subdataSpace(parent)
	if space < 1 {
		return "", fmt.Errorf("%w: 父域 %q 未留出子域空间", ErrTooLong, parent)
	}
	if len(encoded) > space {
		return "", fmt.Errorf("%w: 编码长 %d 超过子域空间 %d", ErrTooLong, len(encoded), space)
	}
	labels := make([]string, 0, (len(encoded)+maxLabelLen-1)/maxLabelLen)
	for start := 0; start < len(encoded); start += maxLabelLen {
		end := start + maxLabelLen
		if end > len(encoded) {
			end = len(encoded)
		}
		label := encoded[start:end]
		if err := validateEncodedLabel(label); err != nil {
			return "", err
		}
		labels = append(labels, label)
	}
	domain := strings.Join(labels, ".") + parent
	if len(domain) > maxDomainLen {
		return "", fmt.Errorf("%w: FQDN 文本长 %d 超过 %d", ErrTooLong, len(domain), maxDomainLen)
	}
	return domain, nil
}

// splitAndEncode 把载荷按 <CHUNK_SIZE> 上限切分；单片编码后超过子域空间时逐字节缩小，
// 复现 Sliver SplitBuffer 的“放不下就退回更小分片”思路（但用固定上限循环，不做逐字节增长）。
func splitAndEncode(msgID uint32, payload []byte, parent string, chunkSize int) ([]string, []dnsRecord, error) {
	if chunkSize < 1 || chunkSize > maxChunkSize {
		return nil, nil, fmt.Errorf("%w: <CHUNK_SIZE>=%d 不在 1–%d", ErrInvalid, chunkSize, maxChunkSize)
	}
	if len(payload) == 0 {
		return nil, nil, fmt.Errorf("%w: 空载荷", ErrInvalid)
	}
	if len(payload) > maxMessageSize {
		return nil, nil, fmt.Errorf("%w: 载荷 %d 超过 %d", ErrTooLong, len(payload), maxMessageSize)
	}
	size := uint32(len(payload))
	space := subdataSpace(parent)
	var domains []string
	var records []dnsRecord
	for start := 0; start < len(payload); {
		limit := chunkSize
		if len(payload)-start < limit {
			limit = len(payload) - start
		}
		fitted := false
		for n := limit; n >= 1; n-- {
			rec := dnsRecord{
				Type:  msgTypeFromImp,
				ID:    msgID,
				Start: uint32(start),
				Stop:  uint32(start + n),
				Size:  size,
				Data:  payload[start : start+n],
			}
			raw, err := marshalRecord(rec)
			if err != nil {
				return nil, nil, err
			}
			encoded := encodeSubdata(raw)
			if len(encoded) > space {
				continue
			}
			domain, err := buildFQDN(encoded, parent)
			if err != nil {
				return nil, nil, err
			}
			domains = append(domains, domain)
			records = append(records, rec)
			start += n
			fitted = true
			break
		}
		if !fitted {
			return nil, nil, fmt.Errorf("%w: 子域空间 %d 连 1 字节载荷也放不下", ErrTooLong, space)
		}
	}
	return domains, records, nil
}

// decodeFQDN 复现 server/c2/dns.go:628-692 的解码路径：剥掉父域后缀、去点、小写、Base32 解码、解析记录。
func decodeFQDN(domain, parent string) (dnsRecord, error) {
	q := strings.ToLower(strings.TrimSpace(domain))
	if !strings.HasSuffix(q, parent) || len(q) <= len(parent) {
		return dnsRecord{}, fmt.Errorf("%w: %q 不是父域 %q 的子域", ErrInvalid, domain, parent)
	}
	subdomain := q[:len(q)-len(parent)]
	labels := strings.Split(subdomain, ".")
	for _, label := range labels {
		if len(label) < 1 || len(label) > maxLabelLen {
			return dnsRecord{}, fmt.Errorf("%w: FQDN 标签 %q 长度不在 1–63", ErrTooLong, label)
		}
	}
	subdata := strings.Join(labels, "")
	raw, err := decodeSubdata(subdata)
	if err != nil {
		return dnsRecord{}, err
	}
	return unmarshalRecord(raw)
}

// reassembler 按 Start 偏移收集分片并检测缺片、重叠、冲突与幂等重复。
type reassembler struct {
	size  uint32
	parts map[uint32][]byte
}

func newReassembler(size uint32) (*reassembler, error) {
	if size == 0 {
		return nil, fmt.Errorf("%w: Size=0", ErrInvalid)
	}
	if size > maxMessageSize {
		return nil, fmt.Errorf("%w: Size=%d 超过 %d", ErrTooLong, size, maxMessageSize)
	}
	return &reassembler{size: size, parts: map[uint32][]byte{}}, nil
}

func (r *reassembler) insert(rec dnsRecord) (duplicate bool, err error) {
	if rec.Type != msgTypeFromImp {
		return false, fmt.Errorf("%w: Type=%d 不是 DATA_FROM_IMPLANT", ErrInvalid, rec.Type)
	}
	if rec.Size != r.size {
		return false, fmt.Errorf("%w: Size=%d 与首片 Size=%d 不一致", ErrConflict, rec.Size, r.size)
	}
	if rec.Stop <= rec.Start || rec.Stop > r.size || uint32(len(rec.Data)) != rec.Stop-rec.Start {
		return false, fmt.Errorf("%w: 分片边界非法", ErrInvalid)
	}
	if old, ok := r.parts[rec.Start]; ok {
		if bytes.Equal(old, rec.Data) {
			return true, nil // 相同 Start 且内容一致：视为 DNS 重传，幂等忽略
		}
		return false, fmt.Errorf("%w: Start=%d 已有不同内容", ErrConflict, rec.Start)
	}
	if len(r.parts) >= maxFragments {
		return false, fmt.Errorf("%w: 分片数超过 %d", ErrTooLong, maxFragments)
	}
	for s, d := range r.parts {
		e := s + uint32(len(d))
		if rec.Start < e && s < rec.Stop {
			return false, fmt.Errorf("%w: [%d,%d) 与已存 [%d,%d) 重叠", ErrOverlap, rec.Start, rec.Stop, s, e)
		}
	}
	r.parts[rec.Start] = append([]byte(nil), rec.Data...)
	return false, nil
}

func (r *reassembler) assemble() ([]byte, uint32, error) {
	keys := make([]uint32, 0, len(r.parts))
	var got uint32
	for s, d := range r.parts {
		keys = append(keys, s)
		got += uint32(len(d))
	}
	sort.Slice(keys, func(i, j int) bool { return keys[i] < keys[j] })
	out := make([]byte, 0, r.size)
	var expect uint32
	for _, s := range keys {
		if s != expect {
			return nil, got, fmt.Errorf("%w: 期望偏移 %d，实际下一片 %d（已收 %d/%d）", ErrIncomplete, expect, s, got, r.size)
		}
		out = append(out, r.parts[s]...)
		expect += uint32(len(r.parts[s]))
	}
	if expect != r.size {
		return nil, got, fmt.Errorf("%w: 已收 %d/%d", ErrIncomplete, got, r.size)
	}
	return out, got, nil
}
```
```go

// ---- 配置加载：命令行 > 环境变量 CSKF_* > JSON 文件 > 编译默认值（对应 D02 第 2、6 节） ----

type config struct {
	DNSDomain string `json:"dns_domain"`
	DNSServer string `json:"dns_server"`
	ChunkSize int    `json:"chunk_size"`
}

func envOr(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func loadConfig(args []string) (config, error) {
	fs := flag.NewFlagSet("dnscheck", flag.ContinueOnError)
	configPath := fs.String("config", envOr("CSKF_CONFIG", "./cskf.json"), "JSON 配置文件路径")
	domainFlag := fs.String("dns-domain", "", "覆盖 <DNS_DOMAIN>（同时可用 CSKF_DNS_DOMAIN）")
	serverFlag := fs.String("dns-server", "", "覆盖 <DNS_SERVER>（同时可用 CSKF_DNS_SERVER）")
	chunkFlag := fs.Int("chunk-size", 0, "覆盖 <CHUNK_SIZE>（同时可用 CSKF_CHUNK_SIZE）")
	if err := fs.Parse(args); err != nil {
		return config{}, err
	}
	cfg := config{DNSDomain: defaultDNSDomain, DNSServer: defaultDNSServer, ChunkSize: defaultChunkSize}
	explicit := false
	fs.Visit(func(f *flag.Flag) {
		if f.Name == "config" {
			explicit = true
		}
	})
	if raw, err := os.ReadFile(*configPath); err == nil {
		if err := json.Unmarshal(raw, &cfg); err != nil {
			return config{}, fmt.Errorf("配置文件 %s 不是合法 JSON: %v", *configPath, err)
		}
	} else if explicit || !os.IsNotExist(err) {
		return config{}, fmt.Errorf("读取配置文件 %s 失败: %v", *configPath, err)
	}
	if v := os.Getenv("CSKF_DNS_DOMAIN"); v != "" {
		cfg.DNSDomain = v
	}
	if v := os.Getenv("CSKF_DNS_SERVER"); v != "" {
		cfg.DNSServer = v
	}
	if v := os.Getenv("CSKF_CHUNK_SIZE"); v != "" {
		n, err := strconv.Atoi(v)
		if err != nil {
			return config{}, fmt.Errorf("CSKF_CHUNK_SIZE 不是整数: %v", err)
		}
		cfg.ChunkSize = n
	}
	if *domainFlag != "" {
		cfg.DNSDomain = *domainFlag
	}
	if *serverFlag != "" {
		cfg.DNSServer = *serverFlag
	}
	if *chunkFlag != 0 {
		cfg.ChunkSize = *chunkFlag
	}
	return cfg, nil
}

// validateServer 只做格式校验，绝不发起 DNS 查询或建连。
func validateServer(s string) (string, error) {
	s = strings.TrimSpace(s)
	if s == "" {
		return "", fmt.Errorf("%w: <DNS_SERVER> 为空", ErrInvalid)
	}
	host, port, err := net.SplitHostPort(s)
	if err != nil {
		host, port = s, "53" // D02 2.6：可省略端口，缺省 53
	}
	host = strings.Trim(host, "[]")
	if net.ParseIP(host) == nil {
		return "", fmt.Errorf("%w: <DNS_SERVER> 主机 %q 不是 IP 字面量", ErrInvalid, host)
	}
	p, err := strconv.Atoi(port)
	if err != nil || p < 1 || p > 65535 {
		return "", fmt.Errorf("%w: <DNS_SERVER> 端口 %q 不在 1–65535", ErrInvalid, port)
	}
	return net.JoinHostPort(host, strconv.Itoa(p)), nil
}

// check 打印一项自检结果；失败时返回 ErrInvalid，由 main 按退出码 3 处理。
func check(name string, ok bool, detail string) error {
	if ok {
		fmt.Printf("PASS  %s\n", name)
		return nil
	}
	return fmt.Errorf("%w: 自检失败 %s: %s", ErrInvalid, name, detail)
}

func runSelfCheck(cfg config) error {
	parent, err := normalizeParent(cfg.DNSDomain)
	if err != nil {
		return err
	}
	server, err := validateServer(cfg.DNSServer)
	if err != nil {
		return err
	}
	fmt.Printf("配置：<DNS_DOMAIN>=%s（规范为 %q） <DNS_SERVER>=%s（只校验格式，未连接） <CHUNK_SIZE>=%d\n",
		cfg.DNSDomain, parent, server, cfg.ChunkSize)
	_ = msgTypeNOP // 枚举 0 在 Sliver 中用于 NOP/指纹探测，本单元不生成该类型

	payload := []byte("Sliver DNS C2 helper: encode -> split labels -> FQDN -> decode -> reassemble by Start offset.")
	msgID := uint32(1<<24) | 0x00a1b2c3 // 高 8 位消息 ID + 低 24 位会话 ID，同 dns.go:65-66/148-150
	domains, records, err := splitAndEncode(msgID, payload, parent, cfg.ChunkSize)
	if err != nil {
		return err
	}
	if err = check("分片后得到多个 FQDN 且每片可独立编码", len(domains) >= 2 && len(domains) == len(records), fmt.Sprintf("domains=%d records=%d", len(domains), len(records))); err != nil {
		return err
	}
	for i, d := range domains {
		hostPart := strings.TrimSuffix(strings.TrimPrefix(d, "."), ".")
		if err = validateHostDomain(hostPart); err != nil {
			return fmt.Errorf("FQDN %d (%s) 标签非法: %v", i, d, err)
		}
		if len(d) > maxDomainLen {
			return fmt.Errorf("FQDN %d 长度 %d 超过 %d", i, len(d), maxDomainLen)
		}
		subPart := strings.TrimSuffix(d[:len(d)-len(parent)], ".")
		for _, label := range strings.Split(subPart, ".") {
			if len(label) > maxLabelLen {
				return fmt.Errorf("FQDN %d 标签 %q 超过 63", i, label)
			}
		}
	}
	fmt.Printf("示例：%d 字节载荷 / <CHUNK_SIZE>=%d → %d 片；首片 FQDN 长 %d：%s\n",
		len(payload), cfg.ChunkSize, len(domains), len(domains[0]), domains[0])

	// 乱序到达：逆序解码后按 Start 排序重组。
	re, err := newReassembler(uint32(len(payload)))
	if err != nil {
		return err
	}
	for i := len(domains) - 1; i >= 0; i-- {
		rec, err := decodeFQDN(domains[i], parent)
		if err != nil {
			return err
		}
		if rec.ID != msgID {
			return fmt.Errorf("ID 不一致: %d != %d", rec.ID, msgID)
		}
		dup, err := re.insert(rec)
		if err != nil {
			return err
		}
		if dup {
			return fmt.Errorf("首轮不应出现重复片")
		}
	}
	out, got, err := re.assemble()
	if err = check("乱序分片按 Start 升序重组", err == nil && bytes.Equal(out, payload) && got == uint32(len(payload)), fmt.Sprintf("err=%v got=%d", err, got)); err != nil {
		return err
	}
```
```go

	// 幂等重复：同一分片再次到达不应报错或改变结果。
	rec0, err := decodeFQDN(domains[0], parent)
	if err != nil {
		return err
	}
	dup, err := re.insert(rec0)
	if err = check("重复相同分片幂等忽略", err == nil && dup, fmt.Sprintf("err=%v dup=%v", err, dup)); err != nil {
		return err
	}
	// 重复 Start 但内容不同：冲突。
	bad := rec0
	bad.Data = append([]byte(nil), rec0.Data...)
	bad.Data[0] ^= 0xff
	_, err = re.insert(bad)
	if err = check("重复 Start 内容冲突被拒绝", errors.Is(err, ErrConflict), fmt.Sprintf("err=%v", err)); err != nil {
		return err
	}

	// 缺片：去掉中间一片后应报缺片而不是把零值当数据。
	if len(domains) >= 3 {
		re2, _ := newReassembler(uint32(len(payload)))
		for i, d := range domains {
			if i == 1 {
				continue
			}
			rec, derr := decodeFQDN(d, parent)
			if derr != nil {
				return derr
			}
			if _, derr = re2.insert(rec); derr != nil {
				return derr
			}
		}
		_, got2, aerr := re2.assemble()
		if err = check("缺片时拒绝交付并报告已收字节", errors.Is(aerr, ErrIncomplete) && got2 < uint32(len(payload)), fmt.Sprintf("err=%v got=%d", aerr, got2)); err != nil {
			return err
		}
	}

	// 重叠分片：本单元比 Sliver 更严格，直接拒绝。
	re3, _ := newReassembler(32)
	if _, err = re3.insert(dnsRecord{Type: msgTypeFromImp, ID: msgID, Start: 0, Stop: 10, Size: 32, Data: bytes.Repeat([]byte{'a'}, 10)}); err != nil {
		return err
	}
	_, err = re3.insert(dnsRecord{Type: msgTypeFromImp, ID: msgID, Start: 5, Stop: 15, Size: 32, Data: bytes.Repeat([]byte{'b'}, 10)})
	if err = check("重叠分片区间被拒绝", errors.Is(err, ErrOverlap), fmt.Sprintf("err=%v", err)); err != nil {
		return err
	}

	// 超长编码串：超过子域空间。
	space := subdataSpace(parent)
	_, err = buildFQDN(strings.Repeat("a", space+1), parent)
	if err = check("超过子域空间的编码串被拒绝", errors.Is(err, ErrTooLong), fmt.Sprintf("err=%v space=%d", err, space)); err != nil {
		return err
	}
	// 超长单标签：64 字符直接校验失败。
	err = validateEncodedLabel(strings.Repeat("a", maxLabelLen+1))
	if err = check("单标签超过 63 被拒绝", errors.Is(err, ErrTooLong), fmt.Sprintf("err=%v", err)); err != nil {
		return err
	}
	// 非法字符：0/1/8/9/连字符/大写/下划线均报错。
	for _, badEnc := range []string{"ab0d", "ab1d", "ab8d", "ab9d", "ab-c", "ABcd", "ab_d"} {
		_, derr := decodeSubdata(badEnc)
		if err = check("非法字符被拒绝: "+badEnc, errors.Is(derr, ErrInvalid), fmt.Sprintf("err=%v", derr)); err != nil {
			return err
		}
	}
	// 非规范填充位："ab" 末位填充位非零，规范编码应解出 0x00 后再编码为 "aa"。
	_, err = decodeSubdata("ab")
	if err = check("非规范 Base32 填充位被拒绝", errors.Is(err, ErrInvalid), fmt.Sprintf("err=%v", err)); err != nil {
		return err
	}
	// 非法父域。
	for _, badDomain := range []string{"bad_label.test", "-bad.test", "bad..test"} {
		derr := validateHostDomain(badDomain)
		if err = check("非法父域被拒绝: "+badDomain, errors.Is(derr, ErrInvalid), fmt.Sprintf("err=%v", derr)); err != nil {
			return err
		}
	}
	// 非子域 FQDN。
	_, err = decodeFQDN("abc.other.test.", parent)
	if err = check("非父域子域被拒绝", errors.Is(err, ErrInvalid), fmt.Sprintf("err=%v", err)); err != nil {
		return err
	}
	// 长父域：子域空间不足时自动缩小单片字节数。
	longParent, err := normalizeParent("shrink-check.long-parent-for-chunk-sizing.lab.test")
	if err != nil {
		return err
	}
	smallDomains, smallRecs, err := splitAndEncode(msgID, bytes.Repeat([]byte("Z"), 200), longParent, maxChunkSize)
	if err != nil {
		return err
	}
	if err = check("子域空间不足时缩小单片字节数", len(smallRecs) > 0 && len(smallRecs[0].Data) < maxChunkSize && len(smallDomains) == len(smallRecs), fmt.Sprintf("firstChunk=%d", len(smallRecs[0].Data))); err != nil {
		return err
	}
	// 发送端越界配置：<CHUNK_SIZE> 超范围与空载荷。
	_, _, err = splitAndEncode(msgID, payload, parent, maxChunkSize+1)
	if err = check("越界 <CHUNK_SIZE> 被拒绝", errors.Is(err, ErrInvalid), fmt.Sprintf("err=%v", err)); err != nil {
		return err
	}
	_, _, err = splitAndEncode(msgID, nil, parent, 32)
	if err = check("空载荷被拒绝", errors.Is(err, ErrInvalid), fmt.Sprintf("err=%v", err)); err != nil {
		return err
	}
	return nil
}

func main() {
	cfg, err := loadConfig(os.Args[1:])
	if err != nil {
		fmt.Fprintf(os.Stderr, "参数错误（退出码 1）：%v\n", err)
		os.Exit(1)
	}
	if err := runSelfCheck(cfg); err != nil {
		fmt.Fprintf(os.Stderr, "校验失败（退出码 3）：%v\n", err)
		os.Exit(3)
	}
	fmt.Println("全部自检通过；本程序未发起任何网络请求。")
}
```
条件：仅在授权隔离靶场或本机离线使用；默认值只指向 RFC 2606 的 `.test` 示例域与 `127.0.0.1:53`，不配置真实域名或解析器，不发送网络报文。
检测/噪声：本单元是纯本地自检，不产生网络流量；若在生产构建中误加日志打印 FQDN/载荷，会把测试域名或编码串写入日志，应保持无日志或仅记录长度与错误码。
构建：Go 1.21+，仅标准库、无第三方依赖；将上方代码块另存为 `dnscheck.go` 后执行 `gofmt -l dnscheck.go`（应无输出）、`go vet dnscheck.go`、`go build -o <TEMP_DIR>/dnscheck dnscheck.go`（Windows 可加 `.exe`），不提交编译产物与二进制；本机 `go1.27.1 windows/amd64` 已实际执行 `gofmt -l`（无输出）、`go vet`（无输出）、`go build` 与离线自检（全部 PASS、退出码 0，未启动任何网络服务；此结果只验证辅助单元，不改变本卡“文档核对”证据状态）。

## 预期行为与失败分支

**正常流程（文档核对，未运行服务端）**

1. 植入体用 24 位非零随机会话 ID 发送 `INIT`（Age 密钥交换材料，`Size > 32`），按子域空间与 63 字符标签切分后以 TXT（`notxt` 为 AAAA）发出；服务端 `handleDNSSessionInit` 校验 `sessionID != 0`、未已存在，`accumulateInitData` 收齐后做 Age 解包、建立 `DNSSession` 并启动外发发送循环，返回以会话密钥加密的 4 字节小端会话 ID（TXT 为自定义 Base64，AAAA 为 16 字节分片）。客户端逐解析器尝试，解密后核对低 24 位等于本地会话 ID。
2. 会话建立后 `fingerprintResolvers` 对每个解析器发 `NOP` + 8 字节随机数，服务端在 A 记录返回 protobuf 字节的 CRC32；客户端与本地校验和比对并统计 RTT，`Errors > 0` 的解析器被剔除。
3. 上行：`WriteEnvelope` 把 `sliverpb.Envelope` 序列化、会话密钥加密，包进 `DATA_FROM_IMPLANT`，`parallelSend` 以多个 A 查询并行发送分片；服务端 `handleDataFromImplant` 按 `msg.ID` 收集，`Insert` 收齐后异步 `ForwardCompletedEnvelope` 解密并交 handler；每个 A 查询回 CRC32。
4. 下行：`ReadEnvelope` 发 `POLL`（8 字节随机 nonce）查询；服务端无外发消息时回 `MANIFEST{Size: 0}`（客户端返回 `nil` 表示无消息），有消息时回 `MANIFEST{ID: msgID, Size: msgLen}`。客户端按 `bytesPerTxt` 182（TXT）或 192（AAAA）并行发 `DATA_TO_IMPLANT` 查询（携带 `ID/Start/Stop`），服务端 `OutgoingRead` 按偏移切片返回 `DNSMessage{Start, Data}`；客户端按 `Start` 写入缓冲、解密，再对 `CLEAR` 发 A 查询清除服务端外发缓冲，最后反序列化 `Envelope`。
5. 辅助校验单元：配置校验通过后，载荷按 `<CHUNK_SIZE>` 切片，编码后放入不超过 `subdataSpace` 的子域并切成 ≤63 字符标签、拼成总长 ≤254 的 FQDN；逆序到达的分片按 `Start` 升序还原为原载荷；重复相同分片幂等忽略，冲突/重叠/缺片/越界/非法字符均按错误返回，成功退出码 0，参数错误退出码 1（`E_ARG`），自检失败退出码 3（`E_VERIFY`）。

**失败分支**

- 查询名不是父域子域、Base32 解码失败、protobuf 反序列化失败：`handleC2` 返回 `nameErrorResp`（NXDOMAIN，`dns.go:627-634,694-699`）；非 C2 子域且开启 canary 时也返回 NXDOMAIN（`dns.go:602-609`），未开启 canary 时 `handleDNSQuery` 返回 nil，不写响应（`dns.go:591-610,580-588`）。
- 会话 ID 不存在、会话连接已关闭、`DNSSession` 无效：服务端返回 NXDOMAIN（`dns.go:642-658`）；未知 `DNSMessageType` 的 switch 分支返回 nil，无响应（`dns.go:662-674`）。
- INIT 的 `sessionID == 0`、`Size <= 32`、会话已存在、公钥摘要查不到、Age 解包失败、会话 ID 冲突、加密失败：返回 `REFUSED`（`dns.go:781-861`）；INIT 未收齐时返回空 NOERROR（`dns.go:807-809`），客户端 `sendInit` 若全部无数据则报 `ErrInvalidResponse`（`dnsclient.go:385-428`）。INIT 重组状态达到 1024 条上限、`Size > 16 KiB`、`Size` 前后不一致或超过 2 分钟未完成会被拒绝/回收（`dns.go:70-86,715-779`）。
- `DATA_TO_IMPLANT` 的 `Start`/`Stop` 越界或 `Stop <= Start`：`OutgoingRead` 报 `invalid read boundaries`，服务端返回 `REFUSED`（`dns.go:233-247,1035-1039`）；`CLEAR` 的 `msgID` 不存在时静默忽略后仍回 CRC32（`dns.go:251-257,1089-1133`）。
- 上行数据缺片：服务端 `PendingEnvelope` 停在未完成状态，A 应答仍返回当前 CRC32，客户端 `parallelSend` 不检查错误；普通数据消息在 `dns.go` 内没有超时清理，需要部署层限制会话寿命或自行补计时器。
- 同一 `Start` 重复但内容不同：服务端 `Insert` 直接覆盖旧值，不报冲突（`dns.go:417-437`）；本卡辅助单元对此返回 `ErrConflict`。分片区间重叠：服务端不检测，本卡辅助单元返回 `ErrOverlap`。缺片：本卡辅助单元返回 `ErrIncomplete` 并报告已收字节；客户端 `parallelRecv` 未到达区间保持零值，解码失败路径存在追加 nil 错误的边界（`dnsclient.go:659-667`），不能把长度或零值当作完整数据。
- 超长/非法字符：客户端 `joinSubdataToParent` 编码串超过 `subdataSpace` 或 FQDN 超过 254 字符时报 `errMsgTooLong`（`dnsclient.go:895-913`），`SplitBuffer` 连 1 字节都放不下时报 `errMsgTooLong`（`dnsclient.go:772-774`）；本卡辅助单元对超长标签/父域/编码串、Base32 字母表外字符、大写或非规范填充位均返回 `E_VERIFY` 并以退出码 3 结束。
- TTL/缓存异常：若解析器缓存了 TTL=0 的 A/TXT 应答或非零 TTL 的 AAAA 应答，重传可能不到达服务端；若 `handlePoll` 收到被缓存的旧 MANIFEST，客户端会读到已清除的 `msgID` 并得到 `REFUSED`（`OutgoingRead` 无缓冲）或空数据。DNS C2.md 第 79–81 行提醒解析器可能丢包/改写，排障时先看递归解析器缓存与 UDP 53 可达性，再看应用层。
- UDP 长度与 TCP 回退：本快照只开 UDP 53 监听（`dns.go:102-108`），未开 TCP；当 TXT 多条字符串或长 QNAME 使应答接近/超过 512 字节，可能被截断或依赖系统/库行为，部署应按实际抓包确认，不能假设自动回退 TCP。
- 启动/清理失败：本地 53 端口被 `systemd-resolved` 等占用时监听失败（DNS C2.md 第 42–58 行给出 Ubuntu 处理但会改动系统解析配置，只可在隔离靶场按清理步骤恢复）；`<DNS_SERVER>` 格式错误、`<CHUNK_SIZE>` 不在 1–128 或配置文件非法时辅助单元退出码 1，不发起任何网络请求。

## 对应检测观测

以下为静态推导的观测方向，未在库内或本机实测，具体规则需在授权靶场按实际解析器/采集字段验证；库内 [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md) 目前只给出 dnscat2 类方向示例，**尚无 Sliver DNS 专用规则**，[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md) 也只给出长 QNAME/高熵子域与委派子域的通用检测前提，写规则时需补充 Sliver 特征并核对误报。

- DNS 查询频率与节律：同一主机向递归解析器周期性出现同一父域后缀下的 TXT/AAAA 查询（`POLL`，带 8 字节随机 nonce 使子域每次不同），随后短时间并发一批 TXT/AAAA（`DATA_TO_IMPLANT` 读取，每批约 182/192 字节原始数据一片），或以多个 A 查询并发上行（`DATA_FROM_IMPLANT`）；会话建立初期还有一串短 A 查询（NOP 指纹）。观测字段：解析器/Zeek `dns.log` 的源主机、时间间隔、`query`、`qtype_name`、`rcode_name`、同一父域的查询计数与突发并发度；主机侧可用 Sysmon Event ID 22 的 `QueryName` 与进程关联（见 [Sysmon日志采集](../../../../检测响应/Sysmon日志采集/README.md)）。
- QNAME 长度、标签结构与熵：编码子域通常接近 `subdataSpace` 上限，单标签常为 63 字符，完整 QNAME 可达约 200–254 字符；标签字符集取决于实际 `util/encoders`（待核实，不能固定假设为某种字母表），但高熵、多标签、同一父域后缀、查询名中含 protobuf 元数据编码串是组合线索。观测字段：`dns.log` 的 `query` 长度分布、标签数量、每标签长度、字符集/熵、父域与委派 NS 是否匹配；解析器日志需保留完整 QNAME（部分解析器/采集字段会截断）。
- QTYPE 分布与应答异常：TXT 查询与 A 查询混合，`notxt=true` 时变为 AAAA；TXT 应答出现一条记录内多条约 254 字符的高熵字符串（服务端自定义 Base64），长度远大于普通 TXT；AAAA 应答出现多个 16 字节块且 TTL 随消息长度/片序跳变；A 应答的 4 字节地址是 CRC32（单看 IP 值容易误报为普通公网地址）。观测字段：`dns.log` 的 `qtype_name`、`answers` 数量、TXT 字符串长度/条数、TTL、应答字节数；Suricata `eve.json` 的 `dns` 字段（`rrname`、`qtype`、`rcode`、`answers`）与 Zeek `dns.log`；Suricata 规则写法参见 [规则语法与测试导读](../../../../检测响应/网络入侵检测/Suricata官方手册/规则语法与测试导读.md)，TShark 字段导出参见 [用 TShark 导出 DNS 查询名与查询类型](../../../DNS解析/用%20TShark%20导出%20DNS%20查询名与查询类型.md)。
- NXDOMAIN / REFUSED / 空应答：非法 Base32、非父域、未知会话、已关闭会话返回 NXDOMAIN；非法 INIT、重复会话、越界读取返回 REFUSED；INIT 未收齐或无外发消息时返回空 NOERROR 或 `MANIFEST{Size: 0}`。观测字段：`dns.log`/`eve.json` 的 `rcode_name`/`rcode`、应答记录数、同一主机在长 QNAME 后的 NXDOMAIN/REFUSED 比例；区分 NXDOMAIN 与“未见响应”的方法见 [区分 DNS NXDOMAIN 响应与未见响应](../../../DNS解析/区分%20DNS%20NXDOMAIN%20响应与未见响应.md)；DNS 与连接关联见 [用 Zeek uid 回查同一连接的 DNS 事务](../../../DNS解析/用%20Zeek%20uid%20回查同一连接的%20DNS%20事务.md)。
- 解析器与权威侧日志：递归解析器/出口 DNS 日志应保留完整 QNAME、QTYPE、RCODE、应答 TTL 与缓存命中标记；Sliver 服务端 DEBUG 日志会打印 `subdata`（`dns.go:682`）以及 poll/from-implant 会话 ID（`dns.go:907,988` 等），若在隔离靶场开启调试，日志可作为内部观测但不得入库为真实运行记录。
- 主机与加密侧：Sliver DNS 会话密钥由 Age 交换后以 ChaCha20Poly1305 加密 Envelope（[Transport Encryption.md](../../Sliver/docs/sliver-docs/pages/docs/md/Transport%20Encryption.md) 第 19–25 行），因此 DNS 载荷内容不可直接读，检测以元数据与统计为主；对应 ATT&CK 技术为 `T1071.004`（Application Layer Protocol: DNS，已核对官方页面，2026-12-22）与 `T1573.001`（Encrypted Channel: Symmetric Cryptography，已核对官方页面，2026-12-22）。HTTP 通道的 `T1071.001` 不适用于本卡纯 DNS 路径，跨通道混用时另按 HTTP 卡回填。
- 误报与覆盖缺口：CDN、云服务、反恶意软件、企业网关会使用长随机子域，单看“长 QNAME”误报高；DNS over TLS/HTTPS、内网加密 DNS 会让 QNAME 不可见；解析器日志轮转/截断会丢失长 QNAME；Sliver 文档也明确 DNS C2 优先速度而非隐蔽，且会回退不同编码器（以实际源码为准）。库内检测映射只覆盖示例方向，尚无针对 Sliver 的成品规则（写卡时已核对现有链接，未虚构规则文件）。

## 清理与回滚

- 本卡交付只新增本文件，不修改系统配置、不启动服务、不提交二进制。用于验证辅助单元时，把代码块另存到系统临时目录生成 `dnscheck.go` 后，删除临时目录及 `go build` 生成的 `dnscheck`/`dnscheck.exe`；若创建了测试用 `cskf.json`，一并删除。
- 在隔离靶场按本卡思路部署测试 DNS 权威/解析器时：停止测试解析器/权威进程（或 Sliver 的 `dns` 监听任务），确认 UDP/TCP 53 已释放（例如 `ss -lunp | grep ':53'`，PowerShell 可用 `Get-NetUDPEndpoint -LocalPort 53`）；删除测试域 `<DNS_DOMAIN>` 的临时 NS/A/TXT 记录或整个测试 zone，移除解析器指向 `<DNS_SERVER>` 的临时配置；若按 DNS C2.md 第 42–58 行停用过 `systemd-resolved` 或改写 `/etc/resolv.conf`，恢复服务并还原原配置，再核对解析恢复。删除靶场生成的 Sliver 植入体、会话与 DNS canary 记录，清理抓包、日志与调试输出中的测试数据；不把运行记录写入正式文档。
- 回滚检查：确认无残留进程监听测试端口、无残留临时 Go 文件/二进制、无指向测试域的解析配置、无真实域名或令牌写入任何已提交文件；本卡不涉及注册表、服务安装或驱动改动。

## 来源与许可

- 上游仓库：BishopFox/sliver，<https://github.com/BishopFox/sliver>，固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0（SPDX `GPL-3.0-or-later`，许可证见 [Sliver/LICENSE](../../Sliver/LICENSE)），库内取得日期 2026-12-20；本卡只作静态对照与短段注释摘录，**未复制大段上游源码**，摘录与衍生说明遵守 GPL-3.0 署名与许可要求。库内归档与核对：[Sliver README](../../Sliver/README.md)、[上游原文 README](../../Sliver源码架构/上游原文/README.md)、[server/c2/dns.go](../../Sliver/server/c2/dns.go)、[dnsclient.go](../../Sliver源码架构/上游原文/sliver/implant/sliver/transports/dnsclient/dnsclient.go)、[dns.proto](../../Sliver/protobuf/dnspb/dns.proto)、[sliver.proto](../../Sliver/protobuf/sliverpb/sliver.proto)、[go.mod](../../Sliver源码架构/上游原文/sliver/go.mod)、[DNS C2.md](../../Sliver/docs/sliver-docs/pages/docs/md/DNS%20C2.md)、[Transport Encryption.md](../../Sliver/docs/sliver-docs/pages/docs/md/Transport%20Encryption.md)。
- 库内中文拆解与对照：[Sliver 架构与 C2 配置拆解](../../Sliver架构与C2配置拆解.md)（DNS C2 节，第 206–256 行）、[Sliver 源码架构：机制与源码拆解](../../Sliver源码架构/机制与源码拆解.md)（第 5.5 节 DNS 段）、[传输层与信封编码](../../Sliver源码架构/拆解注释/传输层与信封编码.md)（第 4 节 DNS 段）、[控制通道与远程任务 README](../../README.md)、[控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[代码卡 README](../README.md)。
- 配套契约与规范：[数据契约](../../../../../项目文档/数据契约.md)（代码卡节）、[写作规范](../../../../../项目文档/写作规范.md)、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02，占位符与错误短码）、[协议与帧格式约定.md](../协议与帧格式约定.md)（D03 §4.3、§5）、[server/API契约.md](../server/API契约.md)（D04 §10.1）。
- 标准与官方资料核对（均于 2026-12-22 抓取/核对）：RFC 1035《Domain Names - Implementation and Specification》<https://www.rfc-editor.org/rfc/rfc1035.html>（§2.3.4、§3.1：标签 ≤63 octets、域名 ≤255 octets；§3.2.1、§4.1.3：TTL=0 只用于当前事务、不缓存；§3.3/§3.3.14：TXT 的 `<CHARACTER_STRING>` 1 字节长度 + 内容，总长 ≤256 字节；§4.2.1：UDP 53 报文 ≤512 octets，超长截断并置 TC；§4.2.2：TCP 53 前加 2 字节长度字段）；RFC 4648《Base16, Base32, Base64 Data Encodings》<https://www.rfc-editor.org/rfc/rfc4648.html>（§6：Base32 字母表 `A–Z2–7`、填充；§3.2：除非引用规范明确声明否则必须填充；§3.3：字母表外字符必须拒绝；§3.5：填充位必须置零）；RFC 2308《Negative Caching of DNS Queries》<https://www.rfc-editor.org/rfc/rfc2308.html>（§3、§4、§5、§6、§8：NXDOMAIN 负缓存依赖 Authority 段 SOA，TTL 取 min(SOA.MINIMUM, SOA TTL)，NXDOMAIN 缓存键为 `<QNAME, QCLASS>`，无 SOA 的负响应 SHOULD NOT 缓存）；Sliver 官方 DNS C2 文档（固定提交原文）<https://raw.githubusercontent.com/BishopFox/sliver/42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819/docs/sliver-docs/pages/docs/md/DNS%20C2.md>；MITRE ATT&CK T1071.004 <https://attack.mitre.org/techniques/T1071/004/>、T1573.001 <https://attack.mitre.org/techniques/T1573/001/>。另用 WebSearch 检索 Sliver DNS C2 文档以定位资料，未采用第三方博客/百科作为事实依据，源码细节一律回到固定提交归档核对。
- 本卡原创部分（说明、对照整理、辅助校验单元与注释）：项目补写，MIT 许可；编写日期 2026-12-22；辅助校验单元使用 Go 标准库，不含上游代码；`util/encoders` 字母表、resolver 重试/超时实现与 TXT 应答在客户端的解码细节因未归档标为待核实。
