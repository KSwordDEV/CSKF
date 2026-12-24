# 拆解注释 01：quic-go 握手、0-RTT 与密钥安装

依据固定标签 `v0.67.0`（提交 `a5535ff8c5dc8ebbd030f62134720f7cbab85353`，归档根 `上游原文/quic-go/`）的 `internal/handshake/crypto_setup.go`、`initial_aead.go`、`updatable_aead.go`。以下为静态阅读摘录，未编译或运行 quic-go；行号指归档原文件。

## 1. 会话票据与 0-RTT 接受条件（`crypto_setup.go` L405-450）

```text
// 原文件 crypto_setup.go L405-433
func (h *cryptoSetup) handleSessionTicket(data []byte, using0RTT bool) (allowEarlyData bool) {
	var t sessionTicket
	if err := t.Unmarshal(data); err != nil {
		h.logger.Debugf("Unmarshalling session ticket failed: %s", err.Error())
		return false
	}
	if !using0RTT {
		return false
	}
	// Session tickets are specific to the QUIC version of the connection that issued them.
	if t.Version != h.version {
		h.logger.Debugf("Session ticket was issued for %s. Rejecting 0-RTT.", t.Version)
		return false
	}
	valid := h.ourParams.ValidFor0RTT(t.Parameters)
	if !valid {
		h.logger.Debugf("Transport parameters changed. Rejecting 0-RTT.")
		return false
	}
	if !h.allow0RTT {
		h.logger.Debugf("0-RTT not allowed. Rejecting 0-RTT.")
		return false
	}
	return true
}

// 原文件 crypto_setup.go L436-449
func (h *cryptoSetup) rejected0RTT() {
	h.logger.Debugf("0-RTT was rejected. Dropping 0-RTT keys.")

	had0RTTKeys := h.zeroRTTSealer != nil
	h.zeroRTTSealer = nil

	if had0RTTKeys {
		h.events = append(h.events, Event{Kind: EventDiscard0RTTKeys})
		if h.qlogger != nil {
			h.qlogger.RecordEvent(qlog.KeyDiscarded{KeyType: qlog.KeyTypeClient0RTT})
		}
	}
}
```

注释要点：`handleSessionTicket` 的四个失败分支分别对应“票据不可解析”“客户端未使用 0-RTT”“票据版本与当前 QUIC 版本不同”“传输参数已变化”“本端不允许 0-RTT”，漏掉任何一项都可能让服务端接受不可重放或参数不一致的 early data。`rejected0RTT` 只清 `zeroRTTSealer` 并发事件，不清 `zeroRTTOpener`，说明拒绝是对客户端方向的写密钥处理；客户端在收到服务端拒绝后还必须清理自己已排队的 0-RTT 包，检测时要同时看客户端与服务端事件。

## 2. 按加密级别安装密钥（`crypto_setup.go` L448-520）

```text
// 原文件 crypto_setup.go L448-506（节选）
func (h *cryptoSetup) setReadKey(el tls.QUICEncryptionLevel, suiteID uint16, trafficSecret []byte) {
	suite := getCipherSuite(suiteID)
	var ev EventKind
	//nolint:exhaustive // The TLS stack doesn't export Initial keys.
	switch el {
	case tls.QUICEncryptionLevelEarly:
		ev = EventReceived0RTTReadKeys
		if h.perspective == protocol.PerspectiveClient {
			panic("Received 0-RTT read key for the client")
		}
		h.zeroRTTOpener = newLongHeaderOpener(
			createAEAD(suite, trafficSecret, h.version),
			newHeaderProtector(suite, trafficSecret, true, h.version),
		)
		h.used0RTT.Store(true)
		...
	case tls.QUICEncryptionLevelHandshake:
		ev = EventReceivedHandshakeReadKeys
		h.handshakeOpener = newLongHeaderOpener(
			createAEAD(suite, trafficSecret, h.version),
			newHeaderProtector(suite, trafficSecret, true, h.version),
		)
		...
	case tls.QUICEncryptionLevelApplication:
		ev = EventReceived1RTTReadKeys
		h.aead.SetReadKey(suite, trafficSecret)
		h.has1RTTOpener = true
		...
	default:
		panic("unexpected read encryption level")
	}
	h.events = append(h.events, Event{Kind: ev})
	if h.qlogger != nil {
		h.qlogger.RecordEvent(qlog.KeyUpdated{
			Trigger: qlog.KeyUpdateTLS,
			KeyType: encLevelToKeyType(protocol.FromTLSEncryptionLevel(el), h.perspective.Opposite()),
		})
	}
}
```

注释要点：读密钥按 `QUICEncryptionLevelEarly/Handshake/Application` 分成三类，每个级别同时创建 AEAD 与 header protector；客户端收到 0-RTT 读密钥会 `panic`，服务端收到 0-RTT 写密钥也会 `panic`（L503 附近），这直接约束调用方的方向。`handleEvent` 把 TLS 导出的 traffic secret 转成上述安装调用；`StartHandshake`（L185-210）在 `h.conn.NextEvent()` 循环里处理事件，因此 TLS 失败会经 `handleEvent` 返回并由 `StartHandshake` 包装为错误，而不是等应用层超时。

## 3. 0-RTT 密钥丢弃与 1-RTT 关系（`crypto_setup.go` L680-700）

```text
// 原文件 crypto_setup.go L684-696（节选）
// After receiving a 1-RTT packet, servers MUST discard 0-RTT keys within a short time.
...
h.logger.Debugf("Dropping 0-RTT keys.")
```

注释要点：这与 RFC 9001 第 4.9.3 节对应：服务端收到首个 1-RTT 包后必须在短时间内丢弃 0-RTT 密钥，防止早期密钥长期可解密；实现把丢弃放在握手状态检查处而不是 TLS 事件回调里，因此测试时“0-RTT 密钥仍存在”可能与实际包处理交错，观测 qlog `key_discarded` 比轮询内部字段可靠。

## 4. Initial 密钥是公开可解的（`initial_aead.go` L12-85）

```text
// 原文件 initial_aead.go L12-33（节选）
var (
	quicSaltV1 = []byte{0x38, 0x76, 0x2c, 0xf7, 0xf5, 0x59, 0x34, 0xb3, 0x4d, 0x17, 0x9a, 0xe6, 0xa4, 0xc8, 0x0c, 0xad, 0xcc, 0xbb, 0x7f, 0x0a}
	quicSaltV2 = []byte{0x0d, 0xed, 0xe3, 0xde, 0xf7, 0x00, 0xa6, 0xdb, 0x81, 0x93, 0x81, 0xbe, 0x6e, 0x26, 0x9d, 0xcb, 0xf9, 0xbd, 0x2e, 0xd9}
)
...
// The keys for the Initial AEAD are derived from the connection ID and constants defined in RFC 9001, Section 5.2.
// By design, the Initial encryption level provides no confidentiality against any attacker who has read the RFC.
// Its sole purpose is integrity protection.
...
func NewInitialAEAD(connID protocol.ConnectionID, pers protocol.Perspective, v protocol.Version) (LongHeaderSealer, LongHeaderOpener) {
```

注释要点：Initial 使用固定盐 + DCID 派生，客户端/服务端方向仅用 `client in`/`server in` 区分，因此任何读到 RFC 的人都能解密 Initial 包（包括 ClientHello）。`computeSecrets`（L61-75）与 `computeInitialKeyAndIV`（L77-85）分别扩展出 secret 与 `quic key`/`quic iv`；检测/取证只能把 Initial 中的 SNI/ALPN/传输参数当作“公开明文”，不能据此认为后续 1-RTT 也可解。

## 5. Key update 与旧密钥保留（`updatable_aead.go` L20-90）

```text
// 原文件 updatable_aead.go L20-37（节选）
// defaultKeyUpdateInterval is the maximum number of packets we send or receive before initiating a key update.
const defaultKeyUpdateInterval = 100 * 1000
...
// FirstKeyUpdateInterval is the maximum number of packets we send or receive before initiating the first key update.
var FirstKeyUpdateInterval uint64 = 100

type updatableAEAD struct {
	suite cipherSuite
	keyPhase protocol.KeyPhase
	largestAcked protocol.PacketNumber
	firstPacketNumber protocol.PacketNumber
	handshakeConfirmed bool
...
	prevRcvAEADExpiry monotime.Time
	prevRcvAEAD cipher.AEAD
...
	nextRcvTrafficSecret []byte
	nextSendTrafficSecret []byte
```

注释要点：达到包数上限时发送方翻转 key phase 并用 `nextSendTrafficSecret` 派生下一轮密钥；接收方保留 `prevRcvAEAD` 直到 `prevRcvAEADExpiry`，用于处理乱序到达的旧 phase 包；`handshakeConfirmed` 之前不应主动更新。qlog 的 `key_updated`（`Trigger` 为 `tls` 或 `key_update`）与包数统计可用于区分握手装密钥和 1-RTT 轮换，检测时不要把正常轮换当异常。
