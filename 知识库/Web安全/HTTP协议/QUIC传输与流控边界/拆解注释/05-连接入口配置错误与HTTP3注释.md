# 05：配置、连接入口、错误码与 HTTP/3 注释

本篇对配置克隆与默认值、传输与流错误码、连接帧分发与加密级别丢弃、传输参数校验、UDP 入口与无状态重置、HTTP/3 帧/头部/连接/流/传输与 0-RTT 设置，以及若干测试文本证据做逐段静态注释，共节选 26 处，覆盖 18 个文件，行号均相对 `上游原文/quic-go-v0.67.0/`。全部内容来自静态阅读，未安装、未编译、未执行 Go 工具链、quic-go、任何测试或探测程序，未实测。

## 配置克隆、默认值与错误码

原文件 `config.go` L1-125：
```go
package quic

import (
	"fmt"
	"time"

	"github.com/quic-go/quic-go/internal/protocol"
	"github.com/quic-go/quic-go/quicvarint"
)

// Clone clones a Config.
func (c *Config) Clone() *Config {
	copy := *c
	return &copy
}

func (c *Config) handshakeTimeout() time.Duration {
	return 2 * c.HandshakeIdleTimeout
}

func (c *Config) maxRetryTokenAge() time.Duration {
	return c.handshakeTimeout()
}

func (c *Config) initialPacketSize() protocol.ByteCount {
	if c.InitialPacketSize == 0 {
		return protocol.InitialPacketSize
	}
	return protocol.ByteCount(c.InitialPacketSize)
}

func validateConfig(config *Config) error {
	if config == nil {
		return nil
	}
	// check that all QUIC versions are actually supported
	for _, v := range config.Versions {
		if !protocol.IsValidVersion(v) {
			return fmt.Errorf("invalid QUIC version: %s", v)
		}
	}
	switch config.CongestionControl {
	case CongestionControlNewReno, CongestionControlPrague:
	default:
		return fmt.Errorf("invalid congestion control algorithm: %d", config.CongestionControl)
	}
	return nil
}

// populateConfig returns a copy of the quic.Config with default values set and out-of-range values clamped
// it may be called with nil
// InitialPacketSize keeps zero to distinguish the default from an explicit packet-size floor.
func populateConfig(config *Config) *Config {
	if config == nil {
		config = &Config{}
	}
	versions := config.Versions
	if len(versions) == 0 {
		versions = protocol.SupportedVersions
	}
	handshakeIdleTimeout := protocol.DefaultHandshakeIdleTimeout
	if config.HandshakeIdleTimeout != 0 {
		handshakeIdleTimeout = config.HandshakeIdleTimeout
	}
	idleTimeout := protocol.DefaultIdleTimeout
	if config.MaxIdleTimeout != 0 {
		idleTimeout = config.MaxIdleTimeout
	}
	initialStreamReceiveWindow := config.InitialStreamReceiveWindow
	if initialStreamReceiveWindow == 0 {
		initialStreamReceiveWindow = protocol.DefaultInitialMaxStreamData
	}
	maxStreamReceiveWindow := min(config.MaxStreamReceiveWindow, quicvarint.Max)
	if maxStreamReceiveWindow == 0 {
		maxStreamReceiveWindow = protocol.DefaultMaxReceiveStreamFlowControlWindow
	}
	initialConnectionReceiveWindow := config.InitialConnectionReceiveWindow
	if initialConnectionReceiveWindow == 0 {
		initialConnectionReceiveWindow = protocol.DefaultInitialMaxData
	}
	maxConnectionReceiveWindow := min(config.MaxConnectionReceiveWindow, quicvarint.Max)
	if maxConnectionReceiveWindow == 0 {
		maxConnectionReceiveWindow = protocol.DefaultMaxReceiveConnectionFlowControlWindow
	}
	const maxStreams = 1 << 60
	maxIncomingStreams := min(config.MaxIncomingStreams, maxStreams)
	if maxIncomingStreams == 0 {
		maxIncomingStreams = protocol.DefaultMaxIncomingStreams
	} else if maxIncomingStreams < 0 {
		maxIncomingStreams = 0
	}
	maxIncomingUniStreams := min(config.MaxIncomingUniStreams, maxStreams)
	if maxIncomingUniStreams == 0 {
		maxIncomingUniStreams = protocol.DefaultMaxIncomingUniStreams
	} else if maxIncomingUniStreams < 0 {
		maxIncomingUniStreams = 0
	}
	initialPacketSize := min(config.InitialPacketSize, protocol.MaxPacketBufferSize)
	if initialPacketSize > 0 && initialPacketSize < protocol.MinInitialPacketSize {
		initialPacketSize = protocol.MinInitialPacketSize
	}
	return &Config{
		GetConfigForClient:               config.GetConfigForClient,
		Versions:                         versions,
		HandshakeIdleTimeout:             handshakeIdleTimeout,
		MaxIdleTimeout:                   idleTimeout,
		KeepAlivePeriod:                  config.KeepAlivePeriod,
		InitialStreamReceiveWindow:       initialStreamReceiveWindow,
		MaxStreamReceiveWindow:           maxStreamReceiveWindow,
		InitialConnectionReceiveWindow:   initialConnectionReceiveWindow,
		MaxConnectionReceiveWindow:       maxConnectionReceiveWindow,
		AllowConnectionWindowIncrease:    config.AllowConnectionWindowIncrease,
		MaxIncomingStreams:               maxIncomingStreams,
		MaxIncomingUniStreams:            maxIncomingUniStreams,
		RequireStreamCreditRelease:       config.RequireStreamCreditRelease,
		TokenStore:                       config.TokenStore,
		EnableDatagrams:                  config.EnableDatagrams,
		InitialPacketSize:                initialPacketSize,
		DisablePathMTUDiscovery:          config.DisablePathMTUDiscovery,
		EnableStreamResetPartialDelivery: config.EnableStreamResetPartialDelivery,
		CongestionControl:                config.CongestionControl,
		Allow0RTT:                        config.Allow0RTT,
		Tracer:                           config.Tracer,
	}
}
```

`Clone` 只做结构体浅拷贝，因此切片与映射字段在副本之间共享引用；`handshakeTimeout` 取两倍握手空闲超时，`maxRetryTokenAge` 复用该值；`initialPacketSize` 把零值解释为 1280 字节，保留零值用于区分显式下限。`validateConfig` 检查所有配置版本合法且拥塞控制算法只能是 NewReno 或 Prague。`populateConfig` 为版本、握手与最大空闲超时、初始与最大流/连接接收窗口填充默认值并钳制到 varint 上限；最大入站双向与单向流先钳制到 2 的 60 次方，零值取默认 100，负数转为 0；初始包大小先钳制到最大包缓冲，非零且小于最小初始包大小时抬高到最小初始包大小，零值继续保留为零。返回新配置时还复制回调、Token 存储、数据报、路径 MTU、可靠流重置、Tracer 等开关。

原文件 `errors.go` L79-108：
```go
type StreamError struct {
	StreamID  StreamID
	ErrorCode StreamErrorCode
	Remote    bool
}

func (e *StreamError) Is(target error) bool {
	t, ok := target.(*StreamError)
	return ok && e.StreamID == t.StreamID && e.ErrorCode == t.ErrorCode && e.Remote == t.Remote
}

func (e *StreamError) Error() string {
	pers := "local"
	if e.Remote {
		pers = "remote"
	}
	return fmt.Sprintf("stream %d canceled by %s with error code %d", e.StreamID, pers, e.ErrorCode)
}

// DatagramTooLargeError is returned from [Conn.SendDatagram] if the payload is too large to be sent.
type DatagramTooLargeError struct {
	MaxDatagramPayloadSize int64
}

func (e *DatagramTooLargeError) Is(target error) bool {
	t, ok := target.(*DatagramTooLargeError)
	return ok && e.MaxDatagramPayloadSize == t.MaxDatagramPayloadSize
}

func (e *DatagramTooLargeError) Error() string { return "DATAGRAM frame too large" }
```

`StreamError` 包含流 ID、流错误码与远端标记，`Is` 按三个字段逐一相等比较，`Error` 输出发起方为 `local` 或 `remote` 的流取消文本。`DatagramTooLargeError` 保存最大数据报载荷长度，相等判断比较该长度，错误文本固定为 `DATAGRAM frame too large`。这两类错误分别对应流取消与数据报发送失败，错误码与方向字段可直接进入应用日志。

原文件 `internal/qerr/error_codes.go` L1-91：
```go
package qerr

import (
	"crypto/tls"
	"fmt"
)

// TransportErrorCode is a QUIC transport error.
type TransportErrorCode uint64

// The error codes defined by QUIC
const (
	NoError                   TransportErrorCode = 0x0
	InternalError             TransportErrorCode = 0x1
	ConnectionRefused         TransportErrorCode = 0x2
	FlowControlError          TransportErrorCode = 0x3
	StreamLimitError          TransportErrorCode = 0x4
	StreamStateError          TransportErrorCode = 0x5
	FinalSizeError            TransportErrorCode = 0x6
	FrameEncodingError        TransportErrorCode = 0x7
	TransportParameterError   TransportErrorCode = 0x8
	ConnectionIDLimitError    TransportErrorCode = 0x9
	ProtocolViolation         TransportErrorCode = 0xa
	InvalidToken              TransportErrorCode = 0xb
	ApplicationErrorErrorCode TransportErrorCode = 0xc
	CryptoBufferExceeded      TransportErrorCode = 0xd
	KeyUpdateError            TransportErrorCode = 0xe
	AEADLimitReached          TransportErrorCode = 0xf
	NoViablePathError         TransportErrorCode = 0x10
	// RFC 9368
	VersionNegotiationErrorErrorCode TransportErrorCode = 0x11
)

func (e TransportErrorCode) IsCryptoError() bool {
	return e >= 0x100 && e < 0x200
}

// Message is a description of the error.
// It only returns a non-empty string for crypto errors.
func (e TransportErrorCode) Message() string {
	if !e.IsCryptoError() {
		return ""
	}
	return tls.AlertError(e - 0x100).Error()
}

func (e TransportErrorCode) String() string {
	switch e {
	case NoError:
		return "NO_ERROR"
	case InternalError:
		return "INTERNAL_ERROR"
	case ConnectionRefused:
		return "CONNECTION_REFUSED"
	case FlowControlError:
		return "FLOW_CONTROL_ERROR"
	case StreamLimitError:
		return "STREAM_LIMIT_ERROR"
	case StreamStateError:
		return "STREAM_STATE_ERROR"
	case FinalSizeError:
		return "FINAL_SIZE_ERROR"
	case FrameEncodingError:
		return "FRAME_ENCODING_ERROR"
	case TransportParameterError:
		return "TRANSPORT_PARAMETER_ERROR"
	case ConnectionIDLimitError:
		return "CONNECTION_ID_LIMIT_ERROR"
	case ProtocolViolation:
		return "PROTOCOL_VIOLATION"
	case InvalidToken:
		return "INVALID_TOKEN"
	case ApplicationErrorErrorCode:
		return "APPLICATION_ERROR"
	case CryptoBufferExceeded:
		return "CRYPTO_BUFFER_EXCEEDED"
	case KeyUpdateError:
		return "KEY_UPDATE_ERROR"
	case AEADLimitReached:
		return "AEAD_LIMIT_REACHED"
	case NoViablePathError:
		return "NO_VIABLE_PATH"
	case VersionNegotiationErrorErrorCode:
		return "VERSION_NEGOTIATION_ERROR"
	default:
		if e.IsCryptoError() {
			return fmt.Sprintf("CRYPTO_ERROR %#x", uint16(e))
		}
		return fmt.Sprintf("unknown error code: %#x", uint16(e))
	}
}
```

传输错误码定义覆盖 `0x0` 到 `0x10` 的标准错误与 `0x11` 的版本协商错误，其中 `0xc` 命名为 `ApplicationErrorErrorCode`、`0x10` 为 `NoViablePathError`。`IsCryptoError` 把 `0x100` 到 `0x1ff` 视为 TLS 加密错误区间；`Message` 对该区间减去 `0x100` 后调用 `tls.AlertError` 取文本，其他返回空串。`String` 对已知错误返回固定大写下划线名，对加密错误格式化为 `CRYPTO_ERROR` 十六进制，对未知错误输出 `unknown error code` 并对错误码做 16 位截断。

## 连接帧分发、加密级别清理与传输参数核对

原文件 `connection.go` L1861-2044：
```go
func (c *Conn) handleFrames(
	data []byte,
	destConnID protocol.ConnectionID,
	encLevel protocol.EncryptionLevel,
	log func([]qlog.Frame),
	rcvTime monotime.Time,
) (isAckEliciting, isNonProbing bool, pathChallenge *wire.PathChallengeFrame, _ error) {
	// Only used for tracing.
	// If we're not tracing, this slice will always remain empty.
	var frames []qlog.Frame
	if log != nil {
		frames = make([]qlog.Frame, 0, 4)
	}
	handshakeWasComplete := c.handshakeComplete
	var handleErr error
	var skipHandling bool

	for len(data) > 0 {
		frameType, l, err := c.frameParser.ParseType(data, encLevel)
		if err != nil {
			return false, false, nil, err
		}
		data = data[l:]

		if frameType == wire.FrameTypePadding {
			if log != nil {
				frames = append(frames, qlog.Frame{Frame: &qlog.PaddingFrame{Length: int64(l)}})
			}
			continue
		}

		if ackhandler.IsFrameTypeAckEliciting(frameType) {
			isAckEliciting = true
		}
		if !wire.IsProbingFrameType(frameType) {
			isNonProbing = true
		}

		// We're inlining common cases, to avoid using interfaces
		// Fast path: STREAM, DATAGRAM and ACK
		if frameType.IsStreamFrameType() {
			streamFrame, l, err := c.frameParser.ParseStreamFrame(frameType, data, c.version)
			if err != nil {
				return false, false, nil, err
			}
			data = data[l:]

			if log != nil {
				frames = append(frames, toQlogFrame(streamFrame))
			}
			// an error occurred handling a previous frame, don't handle the current frame
			if skipHandling {
				continue
			}
			wire.LogFrame(c.logger, streamFrame, false)
			handleErr = c.streamsMap.HandleStreamFrame(streamFrame, rcvTime)
		} else if frameType.IsAckFrameType() {
			ackFrame, l, err := c.frameParser.ParseAckFrame(frameType, data, encLevel, c.version)
			if err != nil {
				return false, false, nil, err
			}
			data = data[l:]
			if log != nil {
				frames = append(frames, toQlogFrame(ackFrame))
			}
			// an error occurred handling a previous frame, don't handle the current frame
			if skipHandling {
				continue
			}
			wire.LogFrame(c.logger, ackFrame, false)
			handleErr = c.handleAckFrame(ackFrame, encLevel, rcvTime)
		} else if frameType.IsDatagramFrameType() {
			datagramFrame, l, err := c.frameParser.ParseDatagramFrame(frameType, data, c.version)
			if err != nil {
				return false, false, nil, err
			}
			data = data[l:]

			if log != nil {
				frames = append(frames, toQlogFrame(datagramFrame))
			}
			// an error occurred handling a previous frame, don't handle the current frame
			if skipHandling {
				continue
			}
			wire.LogFrame(c.logger, datagramFrame, false)
			handleErr = c.handleDatagramFrame(datagramFrame)
		} else {
			frame, l, err := c.frameParser.ParseLessCommonFrame(frameType, data, c.version)
			if err != nil {
				return false, false, nil, err
			}
			data = data[l:]

			if log != nil {
				frames = append(frames, toQlogFrame(frame))
			}
			// an error occurred handling a previous frame, don't handle the current frame
			if skipHandling {
				continue
			}
			pc, err := c.handleFrame(frame, encLevel, destConnID, rcvTime)
			if pc != nil {
				pathChallenge = pc
			}
			handleErr = err
		}

		if handleErr != nil {
			// if we're logging, we need to keep parsing (but not handling) all frames
			skipHandling = true
			if log == nil {
				return false, false, nil, handleErr
			}
		}
	}

	if log != nil {
		log(frames)
		if handleErr != nil {
			return false, false, nil, handleErr
		}
	}

	// Handle completion of the handshake after processing all the frames.
	// This ensures that we correctly handle the following case on the server side:
	// We receive a Handshake packet that contains the CRYPTO frame that allows us to complete the handshake,
	// and an ACK serialized after that CRYPTO frame. In this case, we still want to process the ACK frame.
	if !handshakeWasComplete && c.handshakeComplete {
		if err := c.handleHandshakeComplete(rcvTime); err != nil {
			return false, false, nil, err
		}
	}
	return
}

func (c *Conn) handleFrame(
	f wire.Frame,
	encLevel protocol.EncryptionLevel,
	destConnID protocol.ConnectionID,
	rcvTime monotime.Time,
) (pathChallenge *wire.PathChallengeFrame, _ error) {
	var err error
	wire.LogFrame(c.logger, f, false)
	switch frame := f.(type) {
	case *wire.CryptoFrame:
		err = c.handleCryptoFrame(frame, encLevel, rcvTime)
	case *wire.ConnectionCloseFrame:
		err = c.handleConnectionCloseFrame(frame)
	case *wire.ResetStreamFrame:
		err = c.streamsMap.HandleResetStreamFrame(frame, rcvTime)
	case *wire.MaxDataFrame:
		c.framer.UpdateSendWindow(frame.MaximumData)
	case *wire.MaxStreamDataFrame:
		err = c.streamsMap.HandleMaxStreamDataFrame(frame)
	case *wire.MaxStreamsFrame:
		c.streamsMap.HandleMaxStreamsFrame(frame)
	case *wire.DataBlockedFrame:
	case *wire.StreamDataBlockedFrame:
		err = c.streamsMap.HandleStreamDataBlockedFrame(frame)
	case *wire.StreamsBlockedFrame:
	case *wire.StopSendingFrame:
		err = c.streamsMap.HandleStopSendingFrame(frame)
	case *wire.PingFrame:
	case *wire.PathChallengeFrame:
		pathChallenge = frame
	case *wire.PathResponseFrame:
		err = c.handlePathResponseFrame(frame)
	case *wire.NewTokenFrame:
		err = c.handleNewTokenFrame(frame)
	case *wire.NewConnectionIDFrame:
		err = c.connIDManager.Add(frame)
	case *wire.RetireConnectionIDFrame:
		err = c.connIDGenerator.Retire(frame.SequenceNumber, destConnID, rcvTime.Add(3*c.rttStats.PTO(false)))
	case *wire.HandshakeDoneFrame:
		err = c.handleHandshakeDoneFrame(rcvTime)
	default:
		err = fmt.Errorf("unexpected frame type: %s", reflect.ValueOf(&frame).Elem().Type().Name())
	}
	return pathChallenge, err
}

// queuePacket queues a packet received by the pathReceiver source,
// i.e. on the Transport that source is registered with.
```

`handleFrames` 循环解析帧类型，解析失败立即返回；PADDING 合并后直接跳过并记录 qlog。它根据帧类型设置是否确认触发与是否非探测帧；STREAM、ACK、DATAGRAM 走内联路径，其余交 `ParseLessCommonFrame` 与 `handleFrame`。任一帧处理出错会把 `skipHandling` 置真：未开启日志时立即返回错误，开启日志时仍继续解析后续帧以记录完整帧序列，但不再处理它们；循环结束后若握手状态由未完成变为完成，则调用握手完成处理。`handleFrame` 按类型分派 CRYPTO、连接关闭、重置流、连接与流窗口更新、流数上限、停止发送、PING、路径挑战与响应、新 Token、连接 ID 注册与退订、握手完成等；退订连接 ID 时传当前目的连接 ID 与 3 倍 PTO 的过期时间，未知类型返回错误。

原文件 `connection.go` L2439-2545：
```go
func (c *Conn) dropEncryptionLevel(encLevel protocol.EncryptionLevel, now monotime.Time) {
	c.sentPacketHandler.DropPackets(encLevel, now)
	c.receivedPacketHandler.DropPackets(encLevel)
	//nolint:exhaustive // 1-RTT is never dropped
	switch encLevel {
	case protocol.EncryptionInitial:
		c.droppedInitialKeys = true
		c.cryptoStreamHandler.DiscardInitialKeys()
		c.cryptoStreamManager.Drop(protocol.EncryptionInitial)
	case protocol.EncryptionHandshake:
		c.cryptoStreamManager.Drop(protocol.EncryptionHandshake)
	case protocol.Encryption0RTT:
		c.streamsMap.ResetFor0RTT()
		c.framer.Handle0RTTRejection()
		c.connFlowController.Reset()
	}
}

// is called for the client, when restoring transport parameters saved for 0-RTT
func (c *Conn) restoreTransportParameters(params *wire.TransportParameters) {
	if c.logger.Debug() {
		c.logger.Debugf("Restoring Transport Parameters: %s", params)
	}
	if c.qlogger != nil {
		c.qlogger.RecordEvent(qlog.ParametersRestored{
			ActiveConnectionIDLimit:        params.ActiveConnectionIDLimit,
			InitialMaxData:                 params.InitialMaxData,
			InitialMaxStreamDataBidiLocal:  params.InitialMaxStreamDataBidiLocal,
			InitialMaxStreamDataBidiRemote: params.InitialMaxStreamDataBidiRemote,
			InitialMaxStreamDataUni:        params.InitialMaxStreamDataUni,
			InitialMaxStreamsBidi:          int64(params.MaxBidiStreamNum),
			InitialMaxStreamsUni:           int64(params.MaxUniStreamNum),
			MaxDatagramFrameSize:           params.MaxDatagramFrameSize,
			EnableResetStreamAt:            params.EnableResetStreamAt,
		})
	}

	c.peerParams.Store(params)
	c.packer.SetMaxDatagramFrameSize(params.MaxDatagramFrameSize)
	// Connection IDs are issued when the handshake completes, since 0-RTT might be rejected.
	c.framer.UpdateSendWindow(params.InitialMaxData)
	c.streamsMap.HandleTransportParameters(params)
}

func (c *Conn) handleTransportParameters(params *wire.TransportParameters) error {
	if c.qlogger != nil {
		c.qlogTransportParameters(params, c.perspective.Opposite())
	}
	if err := c.checkTransportParameters(params); err != nil {
		return &qerr.TransportError{
			ErrorCode:    qerr.TransportParameterError,
			ErrorMessage: err.Error(),
		}
	}
	if err := c.checkVersionInformation(params.VersionInformation); err != nil {
		return &qerr.TransportError{
			ErrorCode:    qerr.VersionNegotiationErrorErrorCode,
			ErrorMessage: err.Error(),
		}
	}

	c.peerParams.Store(params)
	c.packer.SetMaxDatagramFrameSize(params.MaxDatagramFrameSize)
	// On the client side we have to wait for handshake completion.
	// During a 0-RTT connection, we are only allowed to use the new transport parameters for 1-RTT packets.
	if c.perspective == protocol.PerspectiveServer {
		c.applyTransportParameters()
		// On the server side, the early connection is ready as soon as we processed
		// the client's transport parameters.
		close(c.earlyConnReadyChan)
	}
	return nil
}

func (c *Conn) checkTransportParameters(params *wire.TransportParameters) error {
	if c.logger.Debug() {
		c.logger.Debugf("Processed Transport Parameters: %s", params)
	}

	// check the initial_source_connection_id
	if params.InitialSourceConnectionID != c.handshakeDestConnID {
		return fmt.Errorf("expected initial_source_connection_id to equal %s, is %s", c.handshakeDestConnID, params.InitialSourceConnectionID)
	}

	if c.perspective == protocol.PerspectiveServer {
		return nil
	}
	// check the original_destination_connection_id
	if params.OriginalDestinationConnectionID != c.origDestConnID {
		return fmt.Errorf("expected original_destination_connection_id to equal %s, is %s", c.origDestConnID, params.OriginalDestinationConnectionID)
	}
	if c.retrySrcConnID.Valid() { // a Retry was performed
		if !params.RetrySourceConnectionID.Valid() {
			return errors.New("missing retry_source_connection_id")
		}
		if params.RetrySourceConnectionID != c.retrySrcConnID {
			return fmt.Errorf("expected retry_source_connection_id to equal %s, is %s", c.retrySrcConnID, params.RetrySourceConnectionID)
		}
	} else if params.RetrySourceConnectionID.Valid() {
		return errors.New("received retry_source_connection_id, although no Retry was performed")
	}
	// A server that chooses a zero-length connection ID must not provide a preferred address.
	if params.PreferredAddress != nil && c.handshakeDestConnID.Len() == 0 {
		return errors.New("received preferred_address, although the server uses a zero-length connection ID")
	}
	return nil
}
```

`dropEncryptionLevel` 丢弃该级别发送与接收包处理器状态：Initial 标记密钥已丢弃、释放 Initial 密钥并清空加密流缓冲；Handshake 清空加密流缓冲；0-RTT 被拒时重置流映射、通知帧控制器并重置连接流控器。`restoreTransportParameters` 用于客户端恢复 0-RTT 票据参数，记录 qlog、保存对端参数、设置最大数据报帧大小、更新发送窗口并把初始窗口与流上限应用到流映射。`handleTransportParameters` 先检查传输参数与版本信息，分别把错误包装为 `TransportParameterError` 与 `VersionNegotiationErrorErrorCode`，保存参数与数据报上限；服务端立即应用参数并关闭早期连接就绪通道，客户端要等握手完成。`checkTransportParameters` 要求初始源连接 ID 等于握手目的连接 ID；服务端随后直接通过；客户端还要求原始目的连接 ID 匹配，若执行过 Retry 则重试源连接 ID 必须存在且匹配，未执行时不能出现该参数，零长度连接 ID 的服务端不能同时提供首选地址。

原文件 `transport.go` L576-727：
```go
func (t *Transport) handlePacket(p receivedPacket) {
	if len(p.data) == 0 {
		return
	}
	switch {
	case wire.IsLongHeaderPacket(p.data[0]):
		t.handleLongHeaderPacket(p)
	case wire.IsPotentialQUICPacket(p.data[0]):
		t.handleShortHeaderPacket(p)
	default:
		t.handleNonQUICPacket(p)
	}
}

func (t *Transport) handleShortHeaderPacket(p receivedPacket) {
	connID, err := wire.ParseConnectionID(p.data, t.connIDLen)
	if err != nil {
		t.dropUnparseablePacket(p, err)
		return
	}
	// If there's a connection associated with the connection ID, pass the packet there.
	if handler, ok := (*packetHandlerMap)(t).Get(connID); ok {
		handler.handlePacket(p)
		return
	}
	// RFC 9000 section 10.3.1 requires that the stateless reset detection logic is run for both
	// packets that cannot be associated with any connections, and for packets that can't be decrypted.
	// We deviate from the RFC and ignore the latter: If a packet's connection ID is associated with an
	// existing connection, it is dropped there if if it can't be decrypted.
	// Stateless resets use random connection IDs, and at reasonable connection ID lengths collisions are
	// exceedingly rare. In the unlikely event that a stateless reset is misrouted to an existing connection,
	// it is to be expected that the next stateless reset will be correctly detected.
	if isStatelessReset := t.maybeHandleStatelessReset(p.data); isStatelessReset {
		return
	}
	if statelessResetQueued := t.maybeSendStatelessReset(p); !statelessResetQueued {
		if t.Tracer != nil {
			t.Tracer.RecordEvent(qlog.PacketDropped{
				Header:  qlog.PacketHeader{PacketNumber: protocol.InvalidPacketNumber, PacketType: qlog.PacketType1RTT},
				Raw:     qlog.RawInfo{Length: int(p.Size()), PayloadLength: qlog.OmitLength},
				Trigger: qlog.PacketDropUnknownConnectionID,
			})
		}
		p.buffer.Release()
	}
}

func (t *Transport) handleLongHeaderPacket(p receivedPacket) {
	connID, err := wire.ParseConnectionID(p.data, t.connIDLen)
	switch {
	case errors.Is(err, protocol.ErrInvalidConnectionIDLen):
		// Packets of other QUIC versions can use connection IDs longer than 20 bytes.
		// They can't belong to any connection, but the server needs them to send a Version Negotiation packet.
	case err != nil:
		t.dropUnparseablePacket(p, err)
		return
	default:
		// If there's a connection associated with the connection ID, pass the packet there.
		if handler, ok := (*packetHandlerMap)(t).Get(connID); ok {
			handler.handlePacket(p)
			return
		}
	}

	t.mutex.Lock()
	defer t.mutex.Unlock()
	if t.server == nil { // no server set
		t.logger.Debugf("received a long header packet from %s without a matching connection", p.remoteAddr)
		if t.Tracer != nil {
			t.Tracer.RecordEvent(qlog.PacketDropped{
				Raw:     qlog.RawInfo{Length: int(p.Size()), PayloadLength: qlog.OmitLength},
				Trigger: qlog.PacketDropUnknownConnectionID,
			})
		}
		p.buffer.MaybeRelease()
		return
	}
	t.server.handlePacket(p)
}

func (t *Transport) dropUnparseablePacket(p receivedPacket, err error) {
	t.logger.Debugf("error parsing connection ID on packet from %s: %s", p.remoteAddr, err)
	if t.Tracer != nil {
		t.Tracer.RecordEvent(qlog.PacketDropped{
			Raw:     qlog.RawInfo{Length: int(p.Size()), PayloadLength: qlog.OmitLength},
			Trigger: qlog.PacketDropHeaderParseError,
		})
	}
	p.buffer.MaybeRelease()
}

func (t *Transport) maybeSendStatelessReset(p receivedPacket) (statelessResetQueued bool) {
	if t.StatelessResetKey == nil {
		return false
	}

	// Don't send a stateless reset in response to very small packets.
	// This includes packets that could be stateless resets.
	if len(p.data) <= protocol.MinStatelessResetSize {
		return false
	}

	select {
	case t.statelessResetQueue <- p:
		return true
	default:
		// it's fine to not send a stateless reset when we're busy
		return false
	}
}

func (t *Transport) sendStatelessReset(p receivedPacket) {
	defer p.buffer.Release()

	connID, err := wire.ParseConnectionID(p.data, t.connIDLen)
	if err != nil {
		t.logger.Errorf("error parsing connection ID on packet from %s: %s", p.remoteAddr, err)
		return
	}
	token := t.statelessResetter.GetStatelessResetToken(connID)
	t.logger.Debugf("Sending stateless reset to %s (connection ID: %s). Token: %#x", p.remoteAddr, connID, token)
	data := make([]byte, protocol.MinStatelessResetSize-16, protocol.MinStatelessResetSize)
	rand.Read(data)
	data[0] = (data[0] & 0x7f) | 0x40
	data = append(data, token[:]...)
	if _, err := t.conn.WritePacket(data, p.remoteAddr, p.info.OOB(), 0, protocol.ECNUnsupported); err != nil {
		t.logger.Debugf("Error sending Stateless Reset to %s: %s", p.remoteAddr, err)
	}
}

func (t *Transport) maybeHandleStatelessReset(data []byte) bool {
	// stateless resets are always short header packets
	if wire.IsLongHeaderPacket(data[0]) {
		return false
	}
	if len(data) < protocol.MinReceivedStatelessResetSize {
		return false
	}

	token := protocol.StatelessResetToken(data[len(data)-16:])
	t.mutex.Lock()
	conn, ok := t.resetTokens[token]
	t.mutex.Unlock()

	if ok {
		t.logger.Debugf("Received a stateless reset with token %#x. Closing connection.", token)
		go conn.destroy(&StatelessResetError{})
		return true
	}
	return false
}

```

`handlePacket` 忽略空包，按首字节依次分派长头、带固定位的潜在 QUIC 短头与普通非 QUIC 数据。短头路径用配置的连接 ID 长度解析连接 ID，解析失败直接丢弃；命中连接则转交，否则先尝试识别无状态重置，再按配置尝试发送无状态重置，未处理就记录丢弃事件并释放缓冲。长头路径允许“连接 ID 超长”错误继续进入服务端，以便对未知版本发送版本协商；其它解析错误丢弃；命中连接则转交，否则锁内交给服务端，未配置服务端则释放。`maybeSendStatelessReset` 要求配置密钥、忽略不超过最小重置尺寸的包，并以非阻塞队列投递，队列满即放弃；发送时按接收连接 ID 计算 Token，随机前缀首字节与 `0x7f` 后置 `0x40`，追加 16 字节 Token 发回。`maybeHandleStatelessReset` 只接受足够长的短头，以末尾 16 字节查 Token 表，命中后异步销毁对应连接。

## HTTP/3 帧解析、SETTINGS 与头部字段校验

原文件 `http3/frames.go` L82-193：
```go
func (p *frameParser) ParseNext(qlogger qlogwriter.Recorder) (frame, error) {
	p.isData = false
	r := &countingByteReader{Reader: quicvarint.NewReader(p.r)}
	for {
		t, err := quicvarint.Read(r)
		if err != nil {
			// the stream may only end between two frames
			if errors.Is(err, io.EOF) && r.NumRead > 0 {
				return nil, p.truncated()
			}
			return nil, err
		}
		l, err := quicvarint.Read(r)
		if err != nil {
			if errors.Is(err, io.EOF) {
				return nil, p.truncated()
			}
			return nil, err
		}
		p.remaining = l

		// We don't support server push, so we skip CANCEL_PUSH, PUSH_PROMISE and MAX_PUSH_ID frames,
		// the same way we skip unknown frame types.
		// In some cases, RFC 9114 requires these frames to be treated as a connection error.
		// We deliberately don't implement these checks, since they'd only catch a misbehaving peer.
		switch t {
		case 0x0: // DATA
			p.isData = true
			if qlogger != nil {
				qlogger.RecordEvent(qlog.FrameParsed{
					StreamID: p.streamID,
					Raw: qlog.RawInfo{
						Length:        int(l) + r.NumRead,
						PayloadLength: int(l),
					},
					Frame: qlog.Frame{Frame: qlog.DataFrame{}},
				})
			}
			return &dataFrame{Length: l}, nil
		case 0x1: // HEADERS
			return &headersFrame{
				Length:    l,
				headerLen: r.NumRead,
			}, nil
		case 0x4: // SETTINGS
			f, err := parseSettingsFrame(p, l, r.NumRead, p.streamID, qlogger)
			if err != nil {
				if errors.Is(err, errSettings) {
					p.closeConn(quic.ApplicationErrorCode(ErrCodeSettingsError), "")
				}
				return nil, err
			}
			return f, nil
		case 0x3: // unsupported: CANCEL_PUSH
			if qlogger != nil {
				qlogger.RecordEvent(qlog.FrameParsed{
					StreamID: p.streamID,
					Raw:      qlog.RawInfo{Length: r.NumRead + int(l), PayloadLength: int(l)},
					Frame:    qlog.Frame{Frame: qlog.CancelPushFrame{}},
				})
			}
		case 0x5: // unsupported: PUSH_PROMISE
			if qlogger != nil {
				qlogger.RecordEvent(qlog.FrameParsed{
					StreamID: p.streamID,
					Raw:      qlog.RawInfo{Length: r.NumRead + int(l), PayloadLength: int(l)},
					Frame:    qlog.Frame{Frame: qlog.PushPromiseFrame{}},
				})
			}
		case 0x7: // GOAWAY
			return parseGoAwayFrame(p, l, r.NumRead, p.streamID, qlogger)
		case 0xf0700: // PRIORITY_UPDATE for a request stream
			return parsePriorityUpdateFrame(p, l, r.NumRead, p.streamID, qlogger)
		case 0xf0701: // PRIORITY_UPDATE for a push stream
			return nil, errPriorityUpdateForPush
		case 0xd: // unsupported: MAX_PUSH_ID
			if qlogger != nil {
				qlogger.RecordEvent(qlog.FrameParsed{
					StreamID: p.streamID,
					Raw:      qlog.RawInfo{Length: r.NumRead + int(l), PayloadLength: int(l)},
					Frame:    qlog.Frame{Frame: qlog.MaxPushIDFrame{}},
				})
			}
		case 0x2, 0x6, 0x8, 0x9: // reserved frame types
			if qlogger != nil {
				qlogger.RecordEvent(qlog.FrameParsed{
					StreamID: p.streamID,
					Raw:      qlog.RawInfo{Length: r.NumRead + int(l), PayloadLength: int(l)},
					Frame:    qlog.Frame{Frame: qlog.ReservedFrame{Type: t}},
				})
			}
			p.closeConn(quic.ApplicationErrorCode(ErrCodeFrameUnexpected), "")
			return nil, fmt.Errorf("http3: reserved frame type: %d", t)
		default:
			// unknown frame types
			if qlogger != nil {
				qlogger.RecordEvent(qlog.FrameParsed{
					StreamID: p.streamID,
					Raw:      qlog.RawInfo{Length: r.NumRead + int(l), PayloadLength: int(l)},
					Frame:    qlog.Frame{Frame: qlog.UnknownFrame{Type: t}},
				})
			}
		}

		// skip over the payload
		if _, err := io.CopyN(io.Discard, p, int64(l)); err != nil {
			return nil, err
		}
		r.Reset()
	}
}

```

`ParseNext` 用计数读取器读取 varint 帧类型与长度；若在帧头阶段已读若干字节后遇到 EOF，则判定为截断帧。DATA 标记为数据帧并返回长度；HEADERS 返回总长度与头部长度；SETTINGS 解析失败且为设置错误时以 `H3_SETTINGS_ERROR` 关闭连接。CANCEL_PUSH、PUSH_PROMISE 与 MAX_PUSH_ID 只记录 qlog 后跳过载荷，源码注释说明当前不支持服务端推送并有意省略部分 RFC 错误检查；GOAWAY 与请求流 PRIORITY_UPDATE 有专门解析，推送流 PRIORITY_UPDATE 返回特定错误；保留帧类型 `0x2`、`0x6`、`0x8`、`0x9` 以 `H3_FRAME_UNEXPECTED` 关闭连接；其他未知帧记录后跳过载荷。

原文件 `http3/frames.go` L224-315：
```go
func isReservedSetting(id uint64) bool {
	return id >= 0x2 && id <= 0x5
}

type settingsFrame struct {
	MaxFieldSectionSize int64 // SETTINGS_MAX_FIELD_SECTION_SIZE, -1 if not set

	Datagram        bool              // HTTP Datagrams, RFC 9297
	ExtendedConnect bool              // Extended CONNECT, RFC 9220
	Other           map[uint64]uint64 // all settings that we don't explicitly recognize
}

const maxSettingsFrameSize = 8 << 10

func parseSettingsFrame(r io.Reader, l uint64, headerLen int, streamID quic.StreamID, qlogger qlogwriter.Recorder) (*settingsFrame, error) {
	if l > maxSettingsFrameSize {
		return nil, fmt.Errorf("unexpected size for SETTINGS frame: %d", l)
	}
	buf := make([]byte, l)
	if _, err := io.ReadFull(r, buf); err != nil {
		return nil, err
	}
	frame := &settingsFrame{MaxFieldSectionSize: -1}
	b := bytes.NewReader(buf)

	datagram := int64(-1)
	extendedConnect := int64(-1)
	for b.Len() > 0 {
		id, err := quicvarint.Read(b)
		if err != nil {
			return nil, errors.New("SETTINGS frame: inconsistent length")
		}
		val, err := quicvarint.Read(b)
		if err != nil {
			return nil, errors.New("SETTINGS frame: inconsistent length")
		}

		switch id {
		case settingMaxFieldSectionSize:
			if frame.MaxFieldSectionSize >= 0 {
				return nil, fmt.Errorf("%w: duplicate setting: %d", errSettings, id)
			}
			frame.MaxFieldSectionSize = int64(val)
		case settingExtendedConnect:
			if extendedConnect >= 0 {
				return nil, fmt.Errorf("%w: duplicate setting: %d", errSettings, id)
			}
			if val != 0 && val != 1 {
				return nil, fmt.Errorf("%w: invalid value for SETTINGS_ENABLE_CONNECT_PROTOCOL: %d", errSettings, val)
			}
			extendedConnect = int64(val)
			frame.ExtendedConnect = val == 1
		case settingDatagram:
			if datagram >= 0 {
				return nil, fmt.Errorf("%w: duplicate setting: %d", errSettings, id)
			}
			if val != 0 && val != 1 {
				return nil, fmt.Errorf("%w: invalid value for SETTINGS_H3_DATAGRAM: %d", errSettings, val)
			}
			datagram = int64(val)
			frame.Datagram = val == 1
		default:
			if isReservedSetting(id) {
				return nil, fmt.Errorf("%w: reserved setting: %#x", errSettings, id)
			}
			if _, ok := frame.Other[id]; ok {
				return nil, fmt.Errorf("%w: duplicate setting: %d", errSettings, id)
			}
			if frame.Other == nil {
				frame.Other = make(map[uint64]uint64)
			}
			frame.Other[id] = val
		}
	}
	if qlogger != nil {
		qlogger.RecordEvent(qlog.FrameParsed{
			StreamID: streamID,
			Raw: qlog.RawInfo{
				Length:        headerLen + int(l),
				PayloadLength: int(l),
			},
			Frame: qlog.Frame{Frame: qlog.SettingsFrame{
				MaxFieldSectionSize: frame.MaxFieldSectionSize,
				Datagram:            datagram,
				ExtendedConnect:     extendedConnect,
				Other:               maps.Clone(frame.Other),
			}},
		})
	}
	return frame, nil
}

```

`isReservedSetting` 把 `0x2` 到 `0x5` 视为保留设置 ID。`settingsFrame` 保存最大字段段大小（未提供为 -1）、数据报与扩展 CONNECT 开关以及未知设置映射，`maxSettingsFrameSize` 为 8 KiB。`parseSettingsFrame` 先拒绝超过 8 KiB 的帧并完整读取载荷，随后逐对读取设置 ID 与值；长度不一致直接报错。最大字段段大小重复时报设置错误；扩展 CONNECT 与数据报设置重复或取值不为 0、1 都报设置错误；保留 ID 与重复未知 ID 也报设置错误，未知项存入映射；最后记录 qlog 并返回结果。

原文件 `http3/headers.go` L86-254：
```go
func parseHeaders(decodeFn qpack.DecodeFunc, isRequest bool, sizeLimit int, headerFields *[]qpack.HeaderField) (header, error) {
	hdr := header{Headers: make(http.Header)}
	var readFirstRegularHeader, readContentLength, hasMethod, hasStatus bool
	var contentLengthStr string
	for {
		h, err := decodeFn()
		if err != nil {
			if err == io.EOF {
				break
			}
			return header{}, &qpackError{err}
		}
		if headerFields != nil {
			*headerFields = append(*headerFields, h)
		}
		// RFC 9114, section 4.2.2:
		// The size of a field list is calculated based on the uncompressed size of fields,
		// including the length of the name and value in bytes plus an overhead of 32 bytes for each field.
		sizeLimit -= len(h.Name) + len(h.Value) + 32
		if sizeLimit < 0 {
			return header{}, errHeaderTooLarge
		}
		if err := validateHeaderFieldNameAndValue(h); err != nil {
			return header{}, err
		}
		if h.IsPseudo() {
			if readFirstRegularHeader {
				// all pseudo headers must appear before regular header fields, see section 4.3 of RFC 9114
				return header{}, fmt.Errorf("received pseudo header %s after a regular header field", h.Name)
			}
			var isResponsePseudoHeader bool  // pseudo headers are either valid for requests or for responses
			var isDuplicatePseudoHeader bool // pseudo headers are allowed to appear exactly once
			switch h.Name {
			case ":path":
				_, isDuplicatePseudoHeader = hdr.Headers[h.Name]
				hdr.Headers[h.Name] = nil
				hdr.Path = h.Value
			case ":method":
				isDuplicatePseudoHeader = hasMethod
				hasMethod = true
				hdr.Method = h.Value
			case ":authority":
				_, isDuplicatePseudoHeader = hdr.Headers[h.Name]
				hdr.Headers[h.Name] = nil
				hdr.Authority = h.Value
			case ":protocol": // RFC 9220
				_, isDuplicatePseudoHeader = hdr.Headers[h.Name]
				hdr.Headers[h.Name] = nil
				hdr.Protocol = h.Value
			case ":scheme":
				_, isDuplicatePseudoHeader = hdr.Headers[h.Name]
				hdr.Headers[h.Name] = nil
				// URI schemes are case-insensitive and canonically lowercase, see section 3.1 of RFC 3986
				hdr.Scheme = strings.ToLower(h.Value)
			case ":status":
				isDuplicatePseudoHeader = hasStatus
				hasStatus = true
				hdr.Status = h.Value
				isResponsePseudoHeader = true
			default:
				return header{}, fmt.Errorf("unknown pseudo header: %s", h.Name)
			}
			if isDuplicatePseudoHeader {
				return header{}, fmt.Errorf("duplicate pseudo header: %s", h.Name)
			}
			if isRequest && isResponsePseudoHeader {
				return header{}, fmt.Errorf("invalid request pseudo header: %s", h.Name)
			}
			if !isRequest && !isResponsePseudoHeader {
				return header{}, fmt.Errorf("invalid response pseudo header: %s", h.Name)
			}
		} else {
			if err := validateRegularHeaderField(h, isRequest); err != nil {
				return header{}, err
			}
			readFirstRegularHeader = true
			switch h.Name {
			case "content-length":
				// Ignore duplicate Content-Length headers.
				// Fail if the duplicates differ.
				if !readContentLength {
					readContentLength = true
					contentLengthStr = h.Value
				} else if contentLengthStr != h.Value {
					return header{}, fmt.Errorf("contradicting content lengths (%s and %s)", contentLengthStr, h.Value)
				}
			default:
				hdr.Headers.Add(h.Name, h.Value)
			}
		}
	}
	hdr.ContentLength = -1
	if len(contentLengthStr) > 0 {
		// use ParseUint instead of ParseInt, so that parsing fails on negative values
		cl, err := strconv.ParseUint(contentLengthStr, 10, 63)
		if err != nil {
			return header{}, fmt.Errorf("invalid content length: %w", err)
		}
		hdr.Headers.Set("Content-Length", contentLengthStr)
		hdr.ContentLength = int64(cl)
	}
	return hdr, nil
}

func validateHeaderFieldNameAndValue(h qpack.HeaderField) error {
	// field names need to be lowercase, see section 4.2 of RFC 9114
	lowercase := strings.ToLower(h.Name) == h.Name
	invalidName := !httpguts.ValidHeaderFieldName(strings.TrimPrefix(h.Name, ":")) || !lowercase
	invalidValue := !httpguts.ValidHeaderFieldValue(h.Value)
	if !lowercase {
		return &headerFieldError{
			error:        fmt.Errorf("header field is not lower-case: %s", h.Name),
			InvalidName:  invalidName,
			InvalidValue: invalidValue,
		}
	}
	if invalidValue {
		return &headerFieldError{
			error:        fmt.Errorf("invalid header field value for %s: %q", h.Name, h.Value),
			InvalidName:  invalidName,
			InvalidValue: invalidValue,
		}
	}
	if invalidName {
		return &headerFieldError{
			error:        fmt.Errorf("invalid header field name: %q", h.Name),
			InvalidName:  invalidName,
			InvalidValue: invalidValue,
		}
	}
	return nil
}

// isForbiddenField reports whether HTTP/3 forbids a field with a lower-case name.
// Connection-specific fields are forbidden. The only exception is TE in a request header,
// which must not contain any value other than "trailers".
func isForbiddenField(name, value string, isRequestHeader bool) bool {
	switch name {
	case "connection", "keep-alive", "proxy-connection", "transfer-encoding", "upgrade":
		return true
	case "te":
		return !isRequestHeader || value != "trailers"
	}
	return false
}

func validateRegularHeaderField(h qpack.HeaderField, isRequestHeader bool) error {
	if isForbiddenField(h.Name, h.Value, isRequestHeader) {
		return fmt.Errorf("invalid connection-specific header field %s: %q", h.Name, h.Value)
	}
	return nil
}

// canSendField reports whether a field with a lower-case name is valid
// and allowed in a response header or a trailer section.
func canSendField(name, value string) bool {
	return httpguts.ValidHeaderFieldName(name) && httpguts.ValidHeaderFieldValue(value) && !isForbiddenField(name, value, false)
}

func validateTrailerHeaderField(h qpack.HeaderField) error {
	if err := validateRegularHeaderField(h, false); err != nil {
		return err
	}
	if !httpguts.ValidTrailerHeader(h.Name) {
		return fmt.Errorf("invalid trailer field name: %q", h.Name)
	}
	return nil
}

```

`parseHeaders` 通过 QPACK 解码函数循环读取字段，解码错误除 EOF 外包装为 `qpackError`；每字段按名称长度、值长度与 32 字节开销扣减限制，低于零返回头部过大错误；随后校验名称与值。伪头必须全部位于普通头之前，允许的伪头只有 `:path`、`:method`、`:authority`、`:protocol`、`:scheme`、`:status`：重复伪头、请求中的 `:status`、响应中的请求伪头与未知伪头均报错，`:scheme` 转为小写。普通字段经禁字段检查后记录首普通字段；重复 `content-length` 值相同则忽略、不同则报错，最终必须用无符号十进制解析且不超过 63 位，否则报错，成功才写入头部与长度字段。`validateHeaderFieldNameAndValue` 要求全小写、名称在去除前导冒号后符合 HTTP 字段名规则、值符合字段值规则，并返回细分错误对象。`isForbiddenField` 拒绝连接专用字段，`te` 只允许在请求中出现且值必须为 `trailers`；trailer 额外要求满足 Go 标准库的 trailer 字段名规则。

## HTTP/3 连接级流、数据报与双向流状态

原文件 `http3/conn.go` L22-87：
```go
const maxQuarterStreamID = 1<<60 - 1

// invalidStreamID is a stream ID that is invalid. The first valid stream ID in QUIC is 0.
const invalidStreamID = quic.StreamID(-1)

// rawConn is an HTTP/3 connection.
// It provides HTTP/3 specific functionality by wrapping a quic.Conn,
// in particular handling of unidirectional HTTP/3 streams, SETTINGS and datagrams.
type rawConn struct {
	conn *quic.Conn

	logger *slog.Logger

	enableDatagrams bool

	decoder             *qpack.Decoder
	maxFieldSectionSize int // the SETTINGS_MAX_FIELD_SECTION_SIZE we send

	streamMx sync.Mutex
	streams  map[quic.StreamID]*stateTrackingStream

	rcvdControlStr      atomic.Bool
	rcvdQPACKEncoderStr atomic.Bool
	rcvdQPACKDecoderStr atomic.Bool
	controlStrHandler   func(*quic.ReceiveStream, *frameParser) // is called *after* the SETTINGS frame was parsed

	onStreamsEmpty func()

	settings         *Settings
	receivedSettings chan struct{}

	qlogger          qlogwriter.Recorder
	qloggerMx        sync.Mutex
	qloggerProducers int // the open connection, and goroutines and calls that may produce qlog events
}

func newRawConn(
	quicConn *quic.Conn,
	enableDatagrams bool,
	maxFieldSectionSize int,
	onStreamsEmpty func(),
	controlStrHandler func(*quic.ReceiveStream, *frameParser),
	qlogger qlogwriter.Recorder,
	logger *slog.Logger,
) *rawConn {
	c := &rawConn{
		conn:                quicConn,
		logger:              logger,
		enableDatagrams:     enableDatagrams,
		decoder:             qpack.NewDecoder(),
		maxFieldSectionSize: maxFieldSectionSize,
		receivedSettings:    make(chan struct{}),
		streams:             make(map[quic.StreamID]*stateTrackingStream),
		qlogger:             qlogger,
		qloggerProducers:    1,
		onStreamsEmpty:      onStreamsEmpty,
		controlStrHandler:   controlStrHandler,
	}
	if qlogger != nil {
		context.AfterFunc(quicConn.Context(), c.RemoveQlogProducer)
	}
	return c
}

// ReadRequestHeader reads and decodes the request header section of hf from r.
// A non-nil fields collects the decoded fields.
```

`rawConn` 以 `quic.Conn` 为核心，保存日志器、数据报开关、QPACK 解码器、本端最大字段段大小、活跃流表及其互斥锁、控制流与 QPACK 编解码流是否已出现的原子标记、控制流后续处理回调、设置对象与设置就绪通道以及 qlog 状态。`maxQuarterStreamID` 为 2 的 60 次方减 1，保证乘 4 后仍可表示流 ID。构造时初始化解码器、通道、流表与 qlog 生产者计数，并在连接上下文结束时通过 `context.AfterFunc` 移除生产者。

原文件 `http3/conn.go` L237-340：
```go
func (c *rawConn) handleUnidirectionalStream(str *quic.ReceiveStream, isServer bool) {
	// HTTP/3 handles this stream, so the peer can replace it as soon as it completes.
	str.ReleaseStreamCredit()
	c.AddQlogProducer()
	defer c.RemoveQlogProducer()

	streamType, err := quicvarint.Read(quicvarint.NewReader(str))
	if err != nil {
		if c.logger != nil {
			c.logger.Debug("reading stream type on stream failed", "stream ID", str.StreamID(), "error", err)
		}
		return
	}
	if c.qlogger != nil {
		c.qlogger.RecordEvent(qlog.StreamTypeSet{
			Initiator:       qlog.InitiatorRemote,
			StreamID:        str.StreamID(),
			StreamType:      qlogStreamType(streamType),
			StreamTypeBytes: streamType,
		})
	}
	// We're only interested in the control stream here.
	switch streamType {
	case streamTypeControlStream:
	case streamTypeQPACKEncoderStream:
		if isFirst := c.rcvdQPACKEncoderStr.CompareAndSwap(false, true); !isFirst {
			c.CloseWithError(quic.ApplicationErrorCode(ErrCodeStreamCreationError), "duplicate QPACK encoder stream")
		}
		// Our QPACK implementation doesn't use the dynamic table yet.
		return
	case streamTypeQPACKDecoderStream:
		if isFirst := c.rcvdQPACKDecoderStr.CompareAndSwap(false, true); !isFirst {
			c.CloseWithError(quic.ApplicationErrorCode(ErrCodeStreamCreationError), "duplicate QPACK decoder stream")
		}
		// Our QPACK implementation doesn't use the dynamic table yet.
		return
	case streamTypePushStream:
		if isServer {
			// only the server can push
			c.CloseWithError(quic.ApplicationErrorCode(ErrCodeStreamCreationError), "")
		} else {
			// we never increased the Push ID, so we don't expect any push streams
			c.CloseWithError(quic.ApplicationErrorCode(ErrCodeIDError), "")
		}
		return
	default:
		str.CancelRead(quic.StreamErrorCode(ErrCodeStreamCreationError))
		return
	}
	// Only a single control stream is allowed.
	if isFirstControlStr := c.rcvdControlStr.CompareAndSwap(false, true); !isFirstControlStr {
		c.conn.CloseWithError(quic.ApplicationErrorCode(ErrCodeStreamCreationError), "duplicate control stream")
		return
	}
	c.handleControlStream(str)
}

func (c *rawConn) handleControlStream(str *quic.ReceiveStream) {
	fp := &frameParser{closeConn: c.conn.CloseWithError, r: str, streamID: str.StreamID()}
	f, err := fp.ParseNext(c.qlogger)
	if err != nil {
		if errors.Is(err, errPriorityUpdateForPush) {
			c.conn.CloseWithError(quic.ApplicationErrorCode(ErrCodeMissingSettings), "")
			return
		}
		_, isStreamError := errors.AsType[*quic.StreamError](err)
		if err == io.EOF || isStreamError {
			c.conn.CloseWithError(quic.ApplicationErrorCode(ErrCodeClosedCriticalStream), "")
			return
		}
		c.conn.CloseWithError(quic.ApplicationErrorCode(ErrCodeFrameError), "")
		return
	}
	sf, ok := f.(*settingsFrame)
	if !ok {
		c.conn.CloseWithError(quic.ApplicationErrorCode(ErrCodeMissingSettings), "")
		return
	}
	c.settings = &Settings{
		EnableDatagrams:       sf.Datagram,
		EnableExtendedConnect: sf.ExtendedConnect,
		Other:                 sf.Other,
	}
	close(c.receivedSettings)
	if sf.Datagram {
		// If datagram support was enabled on our side as well as on the server side,
		// we can expect it to have been negotiated both on the transport and on the HTTP/3 layer.
		// Note: ConnectionState() will block until the handshake is complete (relevant when using 0-RTT).
		if c.enableDatagrams && !c.ConnectionState().SupportsDatagrams.Remote {
			c.CloseWithError(quic.ApplicationErrorCode(ErrCodeSettingsError), "missing QUIC Datagram support")
			return
		}
		c.AddQlogProducer()
		go func() {
			defer c.RemoveQlogProducer()
			err := c.receiveDatagrams()
			if c.logger != nil {
				c.logger.Debug("receiving datagrams failed", "error", err)
			}
		}()
	}

	c.controlStrHandler(str, fp)
}
```

`handleUnidirectionalStream` 先立即释放流信用并增加 qlog 生产者，再读取流类型；控制流之外，QPACK 编码器与解码器流各只允许出现一次，重复时以 `H3_STREAM_CREATION_ERROR` 关闭连接；当前 QPACK 实现不使用动态表，因此读到类型后不继续消费。推送流若由服务端收到以流创建错误关闭，若由客户端收到以 `H3_ID_ERROR` 关闭；未知流类型以流创建错误取消读取。控制流同样只允许一次，重复时关闭连接。`handleControlStream` 解析首帧：推送流优先级更新按缺少设置关闭，首帧前 EOF 或流错误按关键流关闭，其他解析错误按帧错误关闭；首帧不是 SETTINGS 同样按缺少设置关闭。成功后保存设置并关闭就绪通道；若双方启用数据报但 QUIC 层远端不支持数据报，则按设置错误关闭，否则启动数据报接收循环。

原文件 `http3/conn.go` L360-393：
```go
func (c *rawConn) receiveDatagrams() error {
	for {
		b, err := c.conn.ReceiveDatagram(context.Background())
		if err != nil {
			return err
		}
		quarterStreamID, n, err := quicvarint.Parse(b)
		if err != nil {
			c.CloseWithError(quic.ApplicationErrorCode(ErrCodeDatagramError), "")
			return fmt.Errorf("could not read quarter stream id: %w", err)
		}
		if c.qlogger != nil {
			c.qlogger.RecordEvent(qlog.DatagramParsed{
				QuarterStreamID: quarterStreamID,
				Raw: qlog.RawInfo{
					Length:        len(b),
					PayloadLength: len(b) - n,
				},
			})
		}
		if quarterStreamID > maxQuarterStreamID {
			c.CloseWithError(quic.ApplicationErrorCode(ErrCodeDatagramError), "")
			return fmt.Errorf("invalid quarter stream id: %w", err)
		}
		streamID := quic.StreamID(4 * quarterStreamID)
		c.streamMx.Lock()
		dg, ok := c.streams[streamID]
		c.streamMx.Unlock()
		if !ok {
			continue
		}
		dg.enqueueDatagram(b[n:])
	}
}
```

`receiveDatagrams` 在循环中读取 QUIC 数据报；接收失败直接返回。解析数据报前缀的 Quarter Stream ID 失败时以 `H3_DATAGRAM_ERROR` 关闭连接并返回错误；记录 qlog 后若 Quarter Stream ID 超过最大值同样关闭连接。流 ID 按 Quarter Stream ID 乘 4 计算，在流表中查找；找不到流时静默丢弃数据报，找到则把前缀之后的载荷加入该流的数据报队列。

原文件 `http3/stream.go` L82-167：
```go
func (s *Stream) Read(b []byte) (int, error) {
	s.addQlogProducer()
	defer s.removeQlogProducer()

	if !s.frameParser.HasMoreData() {
	parseLoop:
		for {
			frame, err := s.frameParser.ParseNext(s.qlogger)
			if err != nil {
				if errors.Is(err, errPriorityUpdateForPush) {
					s.conn.CloseWithError(quic.ApplicationErrorCode(ErrCodeFrameUnexpected), "")
				}
				return 0, maybeReplaceError(err)
			}
			switch f := frame.(type) {
			case *dataFrame:
				if s.parsedTrailer {
					s.conn.CloseWithError(quic.ApplicationErrorCode(ErrCodeFrameUnexpected), "")
					return 0, errors.New("DATA frame received after trailers")
				}
				if f.Length == 0 { // no payload to read
					continue
				}
				break parseLoop
			case *headersFrame:
				// Once the CONNECT method has completed, only DATA frames are allowed,
				// and a HEADERS frame is a connection error of type H3_FRAME_UNEXPECTED (RFC 9114, Section 4.4).
				if s.onlyData {
					maybeQlogInvalidHeadersFrame(s.qlogger, s.StreamID(), f.Length)
					s.conn.CloseWithError(quic.ApplicationErrorCode(ErrCodeFrameUnexpected), "")
					return 0, errors.New("HEADERS frame received on a CONNECT stream")
				}
				if s.parsedTrailer {
					maybeQlogInvalidHeadersFrame(s.qlogger, s.StreamID(), f.Length)
					s.conn.CloseWithError(quic.ApplicationErrorCode(ErrCodeFrameUnexpected), "")
					return 0, errors.New("additional HEADERS frame received after trailers")
				}
				s.parsedTrailer = true
				return 0, maybeReplaceError(s.readTrailer(f))
			default:
				s.conn.CloseWithError(quic.ApplicationErrorCode(ErrCodeFrameUnexpected), "")
				// parseNextFrame skips over unknown frame types
				// Therefore, this condition is only entered when we parsed another known frame type.
				return 0, fmt.Errorf("peer sent an unexpected frame: %T", f)
			}
		}
	}

	n, err := s.frameParser.Read(b)
	return n, maybeReplaceError(err)
}

// readTrailer reads and decodes the trailer section of hf.
func (s *Stream) readTrailer(hf *headersFrame) error {
	var fields *[]qpack.HeaderField
	if s.qlogger != nil {
		f := make([]qpack.HeaderField, 0, 16)
		fields = &f
	}
	trailer, err := s.conn.ReadTrailer(s.frameParser, hf, fields)
	if _, ok := errors.AsType[*fieldSectionReadError](err); ok {
		if errors.Is(err, errHeadersFrameTooLarge) {
			maybeQlogInvalidHeadersFrame(s.qlogger, s.StreamID(), hf.Length)
		}
		return err
	}
	if err != nil {
		maybeQlogInvalidHeadersFrame(s.qlogger, s.StreamID(), hf.Length)
		// Malformed trailers are a stream error of type H3_MESSAGE_ERROR.
		// Trailers exceeding the size limit are not malformed.
		_, isQPACKErr := errors.AsType[*qpackError](err)
		if !isQPACKErr && !errors.Is(err, errHeaderTooLarge) {
			s.CancelRead(quic.StreamErrorCode(ErrCodeMessageError))
			s.CancelWrite(quic.StreamErrorCode(ErrCodeMessageError))
		}
		return err
	}
	if s.qlogger != nil {
		qlogParsedHeadersFrame(s.qlogger, s.StreamID(), hf, *fields, nil)
	}
	s.trailer = trailer
	return nil
}

// nextHeadersFrame parses the frame that starts a request or response, which must be a HEADERS frame.
// On error, it resets the stream with errCode or closes the connection.
```

`Stream.Read` 在没有已解析数据时循环调用帧解析器：推送流优先级更新会以 `H3_FRAME_UNEXPECTED` 关闭连接；trailers 之后出现 DATA 帧、CONNECT 流上出现 HEADERS 帧、trailers 之后再次出现 HEADERS 帧都以帧意外错误关闭连接；零长度 DATA 跳过，非零 DATA 跳出循环供读取；HEADERS 被当作 trailers，标记已读并返回 `readTrailer` 结果；其他已解析的已知帧类型同样按帧意外错误关闭连接。`readTrailer` 调用连接层读取 trailer，字段段读取错误原样返回，头部过大仅记录 qlog；其余错误若不是 QPACK 错误且不是头部过大，就同时以 `H3_MESSAGE_ERROR` 取消读取与写入，因为畸形 trailers 属于流消息错误，而超限 trailers 不属于畸形。

原文件 `http3/stream.go` L280-328：
```go
func (s *Stream) Write(b []byte) (int, error) {
	if !s.addQlogProducer() {
		return s.writeUnframed(nil)
	}
	defer s.removeQlogProducer()

	if s.missingHeader {
		return 0, errors.New("http3: invalid use of Stream.Write before sending the response header")
	}
	// complete the DATA frame left unfinished by a Write that failed partway (e.g. when the write deadline expired)
	var n int
	if s.bytesUnwrittenInFrame > 0 {
		var err error
		if n, err = s.continueDataFrame(b); err != nil {
			return n, err
		}
	}
	if n == len(b) {
		return n, nil
	}

	l := len(b) - n
	hdr := (&dataFrame{Length: uint64(l)}).Append(s.frameHeader[:0])
	m, err := s.writeUnframed(hdr)
	// if nothing was written, the next Write starts a new DATA frame
	if err != nil && m == 0 {
		return n, err
	}
	s.frameHeader = hdr[m:]
	s.bytesUnwrittenInFrame = uint64(l)
	if s.qlogger != nil {
		s.qlogger.RecordEvent(qlog.FrameCreated{
			StreamID: s.StreamID(),
			Raw: qlog.RawInfo{
				Length:        len(hdr) + l,
				PayloadLength: l,
			},
			Frame: qlog.Frame{Frame: qlog.DataFrame{}},
		})
	}
	if err != nil {
		return n, err
	}
	m, err = s.continueDataFrame(b[n:])
	return n + m, err
}

// continueDataFrame writes the unwritten part of the DATA frame header,
// followed by as much of b as fits into the frame's payload.
```

`Stream.Write` 在 qlog 不可用时直接写无帧数据；正常路径先拒绝在响应头之前写入。若上一次写入在 DATA 帧中途失败并留下未写帧头或载荷，就优先调用续写逻辑补完旧 DATA 帧；全部写完则返回。否则按剩余数据长度构造 DATA 帧头并写入底层流：如果连帧头都未写出任何字节就立即返回错误，下次写入会重新开新帧；如果帧头部分写出，则保存剩余帧头与未写载荷长度，记录 qlog 后继续写入载荷。该逻辑只负责 HTTP/3 DATA 分帧与断点续写，实际流控仍由底层 QUIC 流写入承担。

## HTTP/3 传输初始化、重试条件与拨号

原文件 `http3/transport.go` L143-186：
```go
func (t *Transport) init() error {
	if t.newClientConn == nil {
		t.newClientConn = func(conn *quic.Conn) clientConn {
			return newClientConn(
				conn,
				t.EnableDatagrams,
				t.AdditionalSettings,
				t.MaxResponseHeaderBytes,
				t.DisableCompression,
				t.Logger,
			)
		}
	}
	if t.QUICConfig == nil {
		t.QUICConfig = defaultQuicConfig.Clone()
		t.QUICConfig.EnableDatagrams = t.EnableDatagrams
	} else {
		t.QUICConfig = t.QUICConfig.Clone()
	}
	if t.EnableDatagrams && !t.QUICConfig.EnableDatagrams {
		return errors.New("HTTP Datagrams enabled, but QUIC Datagrams disabled")
	}
	if len(t.QUICConfig.Versions) == 0 {
		t.QUICConfig.Versions = []quic.Version{quic.SupportedVersions()[0]}
	}
	if len(t.QUICConfig.Versions) != 1 {
		return errors.New("can only use a single QUIC version for dialing a HTTP/3 connection")
	}
	// RFC 9114, Section 6.1 requires closing the connection when the server opens a bidirectional stream.
	// Disallowing them makes QUIC do that, saving a goroutine per connection that would accept them.
	if t.QUICConfig.MaxIncomingStreams == 0 {
		t.QUICConfig.MaxIncomingStreams = -1
	}
	if t.Dial == nil {
		udpConn, err := net.ListenUDP("udp", nil)
		if err != nil {
			return err
		}
		t.transport = &quic.Transport{Conn: udpConn}
	}
	return nil
}

// RoundTripOpt is like [Transport.RoundTrip], but takes options.
```

`init` 构造默认客户端连接工厂；若未提供 QUIC 配置就克隆默认配置并同步数据报开关，否则克隆调用方配置。HTTP 数据报启用但 QUIC 配置禁用时直接报错；QUIC 版本列表为空时只取本端支持列表第一个版本，若非恰好一个版本则拒绝拨号，错误文本为只能为 HTTP/3 连接使用单一 QUIC 版本。为遵循 RFC 9114 要求服务端不能打开双向流，代码把最大入站双向流的零值改为 -1，让 QUIC 层直接拒绝。未提供自定义拨号器时监听任意本地 UDP 地址并创建传输对象。

原文件 `http3/transport.go` L233-306：
```go
func (t *Transport) doRoundTripOpt(req *http.Request, opt RoundTripOpt, isRetried bool) (*http.Response, error) {
	hostname := authorityAddr(hostnameFromURL(req.URL))
	trace := httptrace.ContextClientTrace(req.Context())
	traceGetConn(trace, hostname)
	cl, isReused, err := t.getClient(req.Context(), hostname, opt.OnlyCachedConn)
	if err != nil {
		return nil, err
	}
	defer cl.useCount.Add(-1)

	select {
	case <-cl.dialing:
	case <-req.Context().Done():
		return nil, context.Cause(req.Context())
	}

	if cl.dialErr != nil {
		t.removeClient(hostname)
		return nil, cl.dialErr
	}
	traceGotConn(trace, cl.conn, isReused)
	rsp, err := cl.clientConn.RoundTrip(req)
	if err != nil {
		// request aborted due to context cancellation
		select {
		case <-req.Context().Done():
			return nil, err
		default:
		}
		if isRetried {
			return nil, err
		}

		t.removeClient(hostname)
		req, err = canRetryRequest(err, req)
		if err != nil {
			return nil, err
		}
		return t.doRoundTripOpt(req, opt, true)
	}
	return rsp, nil
}

func canRetryRequest(err error, req *http.Request) (*http.Request, error) {
	// error occurred while opening the stream, we can be sure that the request wasn't sent out
	if _, ok := errors.AsType[*errConnUnusable](err); ok {
		return req, nil
	}

	// If the request stream is reset, we can only be sure that the request wasn't processed
	// if the error code is H3_REQUEST_REJECTED.
	e, ok := errors.AsType[*Error](err)
	if !ok || e.ErrorCode != ErrCodeRequestRejected {
		return nil, err
	}
	// if the body is nil (or http.NoBody), it's safe to reuse this request and its body
	if req.Body == nil || req.Body == http.NoBody {
		return req, nil
	}
	// if the request body can be reset back to its original state via req.GetBody, do that
	if req.GetBody != nil {
		newBody, err := req.GetBody()
		if err != nil {
			return nil, err
		}
		reqCopy := *req
		reqCopy.Body = newBody
		req = &reqCopy
		return &reqCopy, nil
	}
	return nil, fmt.Errorf("http3: Transport: cannot retry err [%w] after Request.Body was written; define Request.GetBody to avoid this error", err)
}

// RoundTrip does a round trip.
```

`doRoundTripOpt` 解析主机名并读取客户端追踪，获取或建立复用客户端连接，等待拨号完成或上下文结束；拨号失败会移除缓存连接。请求失败且不是上下文取消时，若已经重试过就直接返回，否则先移除缓存连接、调用 `canRetryRequest` 判断能否安全重试一次。`canRetryRequest` 只接受两类错误：连接不可用错误说明请求尚未写入流，可直接重试；应用错误必须是 `H3_REQUEST_REJECTED`，此时若请求体为空或 `http.NoBody` 可复用原请求，若提供 `GetBody` 则复制请求并重建请求体，否则拒绝重试。其他流重置错误即使请求体为空也不重试。

原文件 `http3/transport.go` L364-419：
```go
func (t *Transport) dial(ctx context.Context, hostname string) (*quic.Conn, clientConn, error) {
	var tlsConf *tls.Config
	if t.TLSClientConfig == nil {
		tlsConf = &tls.Config{}
	} else {
		tlsConf = t.TLSClientConfig.Clone()
	}
	if tlsConf.ServerName == "" {
		sni, _, err := net.SplitHostPort(hostname)
		if err != nil {
			// It's ok if net.SplitHostPort returns an error - it could be a hostname/IP address without a port.
			sni = hostname
		}
		tlsConf.ServerName = sni
	}
	// Replace existing ALPNs by H3
	tlsConf.NextProtos = []string{NextProtoH3}

	dial := t.Dial
	if dial == nil {
		dial = func(ctx context.Context, addr string, tlsCfg *tls.Config, cfg *quic.Config) (*quic.Conn, error) {
			network := "udp"
			udpAddr, err := t.resolveUDPAddr(ctx, network, addr)
			if err != nil {
				return nil, err
			}
			trace := httptrace.ContextClientTrace(ctx)
			traceConnectStart(trace, network, udpAddr.String())
			traceTLSHandshakeStart(trace)
			conn, err := t.transport.DialEarly(ctx, udpAddr, tlsCfg, cfg)
			var state tls.ConnectionState
			if conn != nil {
				state = conn.ConnectionState().TLS
			}
			traceTLSHandshakeDone(trace, state, err)
			traceConnectDone(trace, network, udpAddr.String(), err)
			return conn, err
		}
	}
	conn, err := dial(ctx, hostname, tlsConf, t.QUICConfig)
	if err != nil {
		return nil, nil, err
	}
	clientConn := t.newClientConn(conn)
	go func() {
		for {
			str, err := conn.AcceptUniStream(context.Background())
			if err != nil {
				return
			}
			go clientConn.handleUnidirectionalStream(str)
		}
	}()
	return conn, clientConn, nil
}

```

`dial` 克隆或新建 TLS 配置，服务器名为空时从主机名提取主机名部分作为 SNI，并把 ALPN 强制替换为唯一的 `h3`。默认拨号函数解析 UDP 地址、记录连接与 TLS 握手追踪事件，并调用 `DialEarly` 允许 0-RTT；之后创建 HTTP/3 客户端连接对象，并启动一个 goroutine 循环接受服务端发起的单向流，每个单向流再启动独立 goroutine 处理流类型与后续解析。连接建立失败直接返回错误，成功则返回 QUIC 连接与客户端连接包装。

## HTTP/3 错误码、0-RTT 设置与测试文本证据

原文件 `http3/error_codes.go` L9-84：
```go
type ErrCode quic.ApplicationErrorCode

const (
	ErrCodeNoError                  ErrCode = 0x100
	ErrCodeGeneralProtocolError     ErrCode = 0x101
	ErrCodeInternalError            ErrCode = 0x102
	ErrCodeStreamCreationError      ErrCode = 0x103
	ErrCodeClosedCriticalStream     ErrCode = 0x104
	ErrCodeFrameUnexpected          ErrCode = 0x105
	ErrCodeFrameError               ErrCode = 0x106
	ErrCodeExcessiveLoad            ErrCode = 0x107
	ErrCodeIDError                  ErrCode = 0x108
	ErrCodeSettingsError            ErrCode = 0x109
	ErrCodeMissingSettings          ErrCode = 0x10a
	ErrCodeRequestRejected          ErrCode = 0x10b
	ErrCodeRequestCanceled          ErrCode = 0x10c
	ErrCodeRequestIncomplete        ErrCode = 0x10d
	ErrCodeMessageError             ErrCode = 0x10e
	ErrCodeConnectError             ErrCode = 0x10f
	ErrCodeVersionFallback          ErrCode = 0x110
	ErrCodeDatagramError            ErrCode = 0x33
	ErrCodeQPACKDecompressionFailed ErrCode = 0x200
)

func (e ErrCode) String() string {
	s := e.string()
	if s != "" {
		return s
	}
	return fmt.Sprintf("unknown error code: %#x", uint16(e))
}

func (e ErrCode) string() string {
	switch e {
	case ErrCodeNoError:
		return "H3_NO_ERROR"
	case ErrCodeGeneralProtocolError:
		return "H3_GENERAL_PROTOCOL_ERROR"
	case ErrCodeInternalError:
		return "H3_INTERNAL_ERROR"
	case ErrCodeStreamCreationError:
		return "H3_STREAM_CREATION_ERROR"
	case ErrCodeClosedCriticalStream:
		return "H3_CLOSED_CRITICAL_STREAM"
	case ErrCodeFrameUnexpected:
		return "H3_FRAME_UNEXPECTED"
	case ErrCodeFrameError:
		return "H3_FRAME_ERROR"
	case ErrCodeExcessiveLoad:
		return "H3_EXCESSIVE_LOAD"
	case ErrCodeIDError:
		return "H3_ID_ERROR"
	case ErrCodeSettingsError:
		return "H3_SETTINGS_ERROR"
	case ErrCodeMissingSettings:
		return "H3_MISSING_SETTINGS"
	case ErrCodeRequestRejected:
		return "H3_REQUEST_REJECTED"
	case ErrCodeRequestCanceled:
		return "H3_REQUEST_CANCELLED"
	case ErrCodeRequestIncomplete:
		return "H3_INCOMPLETE_REQUEST"
	case ErrCodeMessageError:
		return "H3_MESSAGE_ERROR"
	case ErrCodeConnectError:
		return "H3_CONNECT_ERROR"
	case ErrCodeVersionFallback:
		return "H3_VERSION_FALLBACK"
	case ErrCodeDatagramError:
		return "H3_DATAGRAM_ERROR"
	case ErrCodeQPACKDecompressionFailed:
		return "QPACK_DECOMPRESSION_FAILED"
	default:
		return ""
	}
}
```

`ErrCode` 是 QUIC 应用错误码的别名，常量覆盖 `0x100` 到 `0x110` 的 HTTP/3 通用与请求错误、`0x33` 的数据报错误以及 `0x200` 的 QPACK 解压失败。`String` 对已知码返回形如 `H3_...` 或 `QPACK_DECOMPRESSION_FAILED` 的固定名称，对未知码输出 `unknown error code` 并做 16 位十六进制格式化；内部 `string` 方法只覆盖已知码，未知码返回空串。

原文件 `http3/settings_0rtt.go` L1-56：
```go
package http3

import (
	"bytes"

	"github.com/quic-go/quic-go/quicvarint"
)

const serverSettingsSessionTicketPrefix = "quic-go h3 settings v1"

type settings = settingsFrame

func settingsForSessionTicket(current *settings) []byte {
	return current.Append([]byte(serverSettingsSessionTicketPrefix))
}

func settingsDataFromSessionTicket(extras [][]byte) ([]byte, bool) {
	prefix := []byte(serverSettingsSessionTicketPrefix)
	for _, extra := range extras {
		if data, ok := bytes.CutPrefix(extra, prefix); ok {
			return data, true
		}
	}
	return nil, false
}

func settingsCompatibleFor0RTT(data []byte, current *settings) bool {
	r := bytes.NewReader(data)
	frameType, err := quicvarint.Read(r)
	if err != nil || frameType != 0x4 {
		return false
	}
	length, err := quicvarint.Read(r)
	if err != nil || uint64(r.Len()) != length {
		return false
	}
	old, err := parseSettingsFrame(r, length, 0, 0, nil)
	if err != nil {
		return false
	}
	// An unknown setting might belong to an extension that this version no longer supports.
	if len(old.Other) > 0 {
		return false
	}

	if current.MaxFieldSectionSize >= 0 && (old.MaxFieldSectionSize < 0 || old.MaxFieldSectionSize > current.MaxFieldSectionSize) {
		return false
	}
	if old.Datagram && !current.Datagram {
		return false
	}
	if old.ExtendedConnect && !current.ExtendedConnect {
		return false
	}
	return true
}
```

0-RTT 设置缓存使用固定前缀 `quic-go h3 settings v1`，把服务端 SETTINGS 帧编码后附加在前缀之后写入会话票据；恢复时从票据附加数据中按前缀查找。`settingsCompatibleFor0RTT` 先校验帧类型必须是 SETTINGS 且长度与剩余字节完全一致，再解析旧设置；若含任何未知设置则拒绝，因为未知设置可能属于旧版本支持而当前不再支持的扩展。当前设置启用有限最大字段段大小时，旧值必须存在且不大于新值；旧值启用的数据报或扩展 CONNECT 在当前配置中也必须保持启用，否则判定不兼容。

原文件 `quicvarint/varint_test.go` L14-41：
```go
func TestLimits(t *testing.T) {
	require.Equal(t, 0, Min)
	require.Equal(t, uint64(1<<62-1), uint64(Max))
}

func TestRead(t *testing.T) {
	tests := []struct {
		name     string
		input    []byte
		expected uint64
	}{
		{"1 byte", []byte{0b00011001}, 25},
		{"2 byte", []byte{0b01111011, 0xbd}, 15293},
		{"4 byte", []byte{0b10011101, 0x7f, 0x3e, 0x7d}, 494878333},
		{"8 byte", []byte{0b11000010, 0x19, 0x7c, 0x5e, 0xff, 0x14, 0xe8, 0x8c}, 151288809941952652},
		{"too long", []byte{0b01000000, 0x25}, 37},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			b := bytes.NewReader(tt.input)
			val, err := Read(b)
			require.NoError(t, err)
			require.Equal(t, tt.expected, val)
			require.Zero(t, b.Len())
		})
	}
}
```

测试文本先断言 `Min` 为 0、`Max` 为 2 的 62 次方减 1；表驱动用例给出 1、2、4、8 字节的编码样例，并特意包含名为 “too long” 的两字节编码 37。测试断言普通 `Read` 能解析该超长写法且读完全部输入，这为“普通 varint 解析不强制最短编码，最短约束只在帧类型等调用点检查”提供测试文本证据。本专题未执行该测试。

原文件 `internal/wire/frame_parser_test.go` L364-430：
```go
func TestFrameAllowedAtEncLevel(t *testing.T) {
	type testCase struct {
		name             string
		frameType        FrameType
		frame            Frame
		allowedInitial   bool
		allowedHandshake bool
		allowedZeroRTT   bool
		allowedOneRTT    bool
	}

	for _, tc := range []testCase{
		{
			name:             "CRYPTO_FRAME",
			frameType:        FrameTypeCrypto,
			frame:            &CryptoFrame{Offset: 0, Data: []byte("foo")},
			allowedInitial:   true,
			allowedHandshake: true,
			allowedZeroRTT:   false,
			allowedOneRTT:    true,
		},
		{
			name:             "ACK_FRAME",
			frameType:        FrameTypeAck,
			frame:            &AckFrame{AckRanges: []AckRange{{Smallest: 1, Largest: 1}}},
			allowedInitial:   true,
			allowedHandshake: true,
			allowedZeroRTT:   false,
			allowedOneRTT:    true,
		},
		{
			name:             "CONNECTION_CLOSE_FRAME",
			frameType:        FrameTypeConnectionClose,
			frame:            &ConnectionCloseFrame{IsApplicationError: false, ReasonPhrase: "err"},
			allowedInitial:   true,
			allowedHandshake: true,
			allowedZeroRTT:   true,
			allowedOneRTT:    true,
		},
		{
			name:             "PING_FRAME",
			frameType:        FrameTypePing,
			frame:            &PingFrame{},
			allowedInitial:   true,
			allowedHandshake: true,
			allowedZeroRTT:   true,
			allowedOneRTT:    true,
		},
		{
			name:             "NEW_TOKEN_FRAME",
			frameType:        FrameTypeNewToken,
			frame:            &NewTokenFrame{Token: []byte("tok")},
			allowedInitial:   false,
			allowedHandshake: false,
			allowedZeroRTT:   false,
			allowedOneRTT:    true,
		},
		{
			name:             "PATH_RESPONSE_FRAME",
			frameType:        FrameTypePathResponse,
			frame:            &PathResponseFrame{Data: [8]byte{1, 2, 3, 4, 5, 6, 7, 8}},
			allowedInitial:   false,
			allowedHandshake: false,
			allowedZeroRTT:   false,
			allowedOneRTT:    true,
		},
		{
```

测试文本以表驱动结构列出每种帧在 Initial、Handshake、0-RTT 与 1-RTT 四个加密级别是否允许；可见用例中 CRYPTO 与 ACK 允许 Initial、Handshake、1-RTT、不允许 0-RTT；CONNECTION_CLOSE 与 PING 四个级别都允许；NEW_TOKEN 仅允许 1-RTT；PATH_RESPONSE 仅允许 1-RTT。它对应帧类型文件中的加密级别允许矩阵，但本专题没有运行该测试，只读取其期望值。

原文件 `conn_id_manager_test.go` L70-127：
```go
func TestConnIDManagerLimit(t *testing.T) {
	m := newConnIDManager(
		protocol.ParseConnectionID([]byte{1, 2, 3, 4}),
		func(protocol.StatelessResetToken) {},
		func(protocol.StatelessResetToken) {},
	)
	for i := uint8(1); i < protocol.MaxActiveConnectionIDs; i++ {
		require.NoError(t, m.Add(&wire.NewConnectionIDFrame{
			SequenceNumber:      uint64(i),
			ConnectionID:        protocol.ParseConnectionID([]byte{i, i, i, i}),
			StatelessResetToken: protocol.StatelessResetToken{i, i, i, i, i, i, i, i, i, i, i, i, i, i, i, i},
		}))
	}
	require.ErrorIs(t,
		m.Add(&wire.NewConnectionIDFrame{
			SequenceNumber:      uint64(9999),
			ConnectionID:        protocol.ParseConnectionID([]byte{1, 2, 3, 4}),
			StatelessResetToken: protocol.StatelessResetToken{1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16},
		}),
		&qerr.TransportError{ErrorCode: qerr.ConnectionIDLimitError},
	)
}

func TestConnIDManagerRetiringConnectionIDs(t *testing.T) {
	m := newConnIDManager(
		protocol.ParseConnectionID([]byte{1, 2, 3, 4}),
		func(protocol.StatelessResetToken) {},
		func(protocol.StatelessResetToken) {},
	)
	require.NoError(t, m.Add(&wire.NewConnectionIDFrame{
		SequenceNumber: 10,
		ConnectionID:   protocol.ParseConnectionID([]byte{1, 2, 3, 4}),
	}))
	require.NoError(t, m.Add(&wire.NewConnectionIDFrame{
		SequenceNumber: 13,
		ConnectionID:   protocol.ParseConnectionID([]byte{2, 3, 4, 5}),
	}))
	require.Empty(t, sendAndAckRetireFrames(m))
	require.NoError(t, m.Add(&wire.NewConnectionIDFrame{
		RetirePriorTo:  14,
		SequenceNumber: 17,
		ConnectionID:   protocol.ParseConnectionID([]byte{3, 4, 5, 6}),
	}))
	require.Equal(t, []wire.Frame{
		&wire.RetireConnectionIDFrame{SequenceNumber: 10},
		&wire.RetireConnectionIDFrame{SequenceNumber: 13},
		&wire.RetireConnectionIDFrame{SequenceNumber: 0},
	}, sendAndAckRetireFrames(m))
	require.Equal(t, protocol.ParseConnectionID([]byte{3, 4, 5, 6}), m.Get())

	// a reordered connection ID is immediately retired
	require.NoError(t, m.Add(&wire.NewConnectionIDFrame{
		SequenceNumber: 12,
		ConnectionID:   protocol.ParseConnectionID([]byte{5, 6, 7, 8}),
	}))
	require.Equal(t, []wire.Frame{&wire.RetireConnectionIDFrame{SequenceNumber: 12}}, sendAndAckRetireFrames(m))
	require.Equal(t, protocol.ParseConnectionID([]byte{3, 4, 5, 6}), m.Get())
}
```

`TestConnIDManagerLimit` 先添加序号 1 到 3 的连接 ID，再添加一个超出活跃上限的条目，期望返回 `ConnectionIDLimitError`。`TestConnIDManagerRetiringConnectionIDs` 添加序号 10 与 13 时没有立即退订；随后收到 `RetirePriorTo` 为 14、序号为 17 的帧，期望按顺序生成对序号 10、13 与旧活跃序号 0 的退订帧，并把活跃连接 ID 切换到序号 17 的新值；此后收到的乱序序号 12 帧被立即退订，活跃连接 ID 保持不变。这些断言展示批量退订与乱序退订的静态测试期望。

原文件 `conn_id_manager_test.go` L410-444：
```go
func TestConnIDManagerSwitchToPath(t *testing.T) {
	m := newConnIDManager(
		protocol.ParseConnectionID([]byte{0, 0, 0, 0}),
		func(protocol.StatelessResetToken) {},
		func(protocol.StatelessResetToken) {},
	)
	connID := func(seq uint8) protocol.ConnectionID { return protocol.ParseConnectionID([]byte{seq, seq, seq, seq}) }
	newConnIDFrame := func(seq uint8) *wire.NewConnectionIDFrame {
		return &wire.NewConnectionIDFrame{SequenceNumber: uint64(seq), ConnectionID: connID(seq)}
	}
	require.NoError(t, m.Add(newConnIDFrame(1)))
	require.NoError(t, m.Add(newConnIDFrame(2)))
	_, ok := m.GetConnIDForPath(2)
	require.True(t, ok)

	// Switching to a path without a connection ID, e.g. because the connection switched away from it before,
	// uses a new connection ID. The previously active connection ID is retired.
	m.SwitchToPath(1)
	require.Equal(t, connID(2), m.Get())
	require.Equal(t, []wire.Frame{&wire.RetireConnectionIDFrame{SequenceNumber: 0}}, sendAndAckRetireFrames(m))

	// Switching to a probed path uses its connection ID.
	// This moves the active connection ID backwards, from 2 to 1.
	m.SwitchToPath(2)
	require.Equal(t, connID(1), m.Get())
	require.Equal(t, []wire.Frame{&wire.RetireConnectionIDFrame{SequenceNumber: 2}}, sendAndAckRetireFrames(m))
	// a retransmission of connection ID 2 is retired again instead of being queued
	require.NoError(t, m.Add(newConnIDFrame(2)))
	require.Equal(t, []wire.Frame{&wire.RetireConnectionIDFrame{SequenceNumber: 2}}, sendAndAckRetireFrames(m))

	// if the peer didn't provide a new connection ID, the active connection ID is kept
	m.SwitchToPath(1)
	require.Equal(t, connID(1), m.Get())
	require.Empty(t, sendAndAckRetireFrames(m))
}
```

`TestConnIDManagerSwitchToPath` 添加序号 1 与 2 的连接 ID，并先为路径 2 分配连接 ID。切换到没有专用连接的路径 1 时，管理器从队列取序号 2 成为活跃连接并退订原活跃序号 0；再切换到路径 2 时使用其早已分配的序号 1，使活跃序号从 2 回退到 1 并退订序号 2；重复收到序号 2 也会再次立即退订。最后在队列无新连接 ID 时切回路径 1，活跃连接 ID 保留原值且不生成退订帧。测试覆盖路径连接 ID 的预分配、回切与队列耗尽回退。

原文件 `streams_map_test.go` L19-92：
```go
func TestStreamsMapCreatingStreams(t *testing.T) {
	t.Run("client", func(t *testing.T) {
		testStreamsMapCreatingStreams(t, protocol.PerspectiveClient,
			protocol.FirstIncomingBidiStreamClient,
			protocol.FirstOutgoingBidiStreamClient,
			protocol.FirstIncomingUniStreamClient,
			protocol.FirstOutgoingUniStreamClient,
		)
	})
	t.Run("server", func(t *testing.T) {
		testStreamsMapCreatingStreams(t, protocol.PerspectiveServer,
			protocol.FirstIncomingBidiStreamServer,
			protocol.FirstOutgoingBidiStreamServer,
			protocol.FirstIncomingUniStreamServer,
			protocol.FirstOutgoingUniStreamServer,
		)
	})
}

func testStreamsMapCreatingStreams(t *testing.T,
	perspective protocol.Perspective,
	firstIncomingBidiStream protocol.StreamID,
	firstOutgoingBidiStream protocol.StreamID,
	firstIncomingUniStream protocol.StreamID,
	firstOutgoingUniStream protocol.StreamID,
) {
	mockCtrl := gomock.NewController(t)
	mockSender := NewMockStreamSender(mockCtrl)
	m := newStreamsMap(
		context.Background(),
		mockSender,
		func(protocol.StreamType, protocol.StreamNum, bool) {},
		func(protocol.StreamType, protocol.StreamNum) {},
		newTestStreamFlowController,
		1,
		1,
		false,
		perspective,
	)

	m.HandleTransportParameters(&wire.TransportParameters{
		MaxBidiStreamNum: protocol.MaxStreamCount,
		MaxUniStreamNum:  protocol.MaxStreamCount,
	})

	// opening streams
	str1, err := m.OpenStream()
	require.NoError(t, err)
	str2, err := m.OpenStream()
	require.NoError(t, err)
	ustr1, err := m.OpenUniStream()
	require.NoError(t, err)
	ustr2, err := m.OpenUniStream()
	require.NoError(t, err)

	assert.Equal(t, str1.StreamID(), firstOutgoingBidiStream)
	assert.Equal(t, str2.StreamID(), firstOutgoingBidiStream+4)
	assert.Equal(t, ustr1.StreamID(), firstOutgoingUniStream)
	assert.Equal(t, ustr2.StreamID(), firstOutgoingUniStream+4)

	// accepting streams is triggered by receiving a frame referencing this stream
	require.NoError(t, m.HandleStreamFrame(&wire.StreamFrame{StreamID: firstIncomingBidiStream}, monotime.Now()))
	require.NoError(t, m.HandleStreamFrame(&wire.StreamFrame{StreamID: firstIncomingUniStream}, monotime.Now()))

	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	str, err := m.AcceptStream(ctx)
	require.NoError(t, err)
	ustr, err := m.AcceptUniStream(ctx)
	require.NoError(t, err)

	assert.Equal(t, str.StreamID(), firstIncomingBidiStream)
	assert.Equal(t, ustr.StreamID(), firstIncomingUniStream)
}
```

测试文本分别以客户端与服务端视角断言首个入站与出站双向流、单向流的 ID，并创建最大入站流各为 1 的流映射。应用对端参数允许更大流数后，连续打开两条双向流与两条单向流，断言后续流 ID 按步长 4 递增；随后只向映射递交引用首个入站双向流与单向流的空 `StreamFrame`，无需数据即可触发按需创建，接受操作在超时上下文中返回这两条流。该测试为流编号公式、顺序打开与“收到帧即创建流”的行为提供文本证据。

原文件 `path_manager_test.go` L305-392：
```go
func TestPathManagerLimits(t *testing.T) {
	var connIDs []protocol.ConnectionID
	for range 2*maxPaths + 2 {
		b := make([]byte, 8)
		rand.Read(b)
		connIDs = append(connIDs, protocol.ParseConnectionID(b))
	}
	var retiredConnIDs []protocol.ConnectionID
	pm := newPathManager(
		func(id pathID) (protocol.ConnectionID, bool) { return connIDs[id], true },
		func(id pathID) { retiredConnIDs = append(retiredConnIDs, connIDs[id]) },
		utils.DefaultLogger,
	)

	now := monotime.Now()
	firstPathTime := now
	var firstPathConnID protocol.ConnectionID
	require.Greater(t, pathTimeout, maxPaths*time.Second)
	for i := range maxPaths {
		pm.GetOrCreatePath(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 1000 + i}, now)
		connID, frames, _ := pm.HandlePacket(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 1000 + i}, now, nil, true)
		require.NotEmpty(t, frames)
		require.Equal(t, connIDs[i], connID)
		if i == 0 {
			firstPathConnID = connID
		}
		now = now.Add(time.Second)
	}
	// the maximum number of paths is already being probed
	now = firstPathTime.Add(pathTimeout - time.Second)
	_, _, ok := pm.GetOrCreatePath(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 2000}, now)
	require.False(t, ok)
	connID, frames, _ := pm.HandlePacket(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 2000}, now, nil, true)
	require.Zero(t, connID)
	require.Empty(t, frames)

	// challenge the newest path so the oldest path can be evicted below
	pc := &wire.PathChallengeFrame{Data: [8]byte{1, 2, 3, 4, 5, 6, 7, 8}}
	// 1. Before the oldest path expires, respond even though all path slots are occupied.
	// 2. After it expires, respond without evicting it, since this is an existing path.
	for _, rcvTime := range []monotime.Time{now, firstPathTime.Add(pathTimeout + time.Second)} {
		connID, frames, shouldSwitch := pm.HandlePacket(
			&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 1000 + maxPaths - 1}, rcvTime, pc, false,
		)
		require.Equal(t, connIDs[maxPaths-1], connID)
		require.Len(t, frames, 2)
		require.IsType(t, &wire.PathChallengeFrame{}, frames[0].Frame)
		require.Equal(t, &wire.PathResponseFrame{Data: pc.Data}, frames[1].Frame)
		require.False(t, shouldSwitch)
		require.Empty(t, retiredConnIDs)
	}

	// receiving another packet after the pathTimeout of the first path evicts the first path
	now = firstPathTime.Add(pathTimeout + time.Second)
	connIDIndex := maxPaths
	pm.GetOrCreatePath(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 1000 + maxPaths}, now)
	connID, frames, _ = pm.HandlePacket(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 1000 + maxPaths}, now, nil, true)
	require.NotEmpty(t, frames)
	require.Equal(t, connIDs[connIDIndex], connID)
	require.Equal(t, []protocol.ConnectionID{firstPathConnID}, retiredConnIDs)
	connIDIndex++

	// switching to a new path frees is up all paths
	var f1 []ackhandler.Frame
	pm.SwitchToPath(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 1000})
	for i := range maxPaths {
		pm.GetOrCreatePath(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 3000 + i}, now)
		connID, frames, _ := pm.HandlePacket(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 3000 + i}, now, nil, true)
		if i == 0 {
			f1 = frames
		}
		require.NotEmpty(t, frames)
		require.Equal(t, connIDs[connIDIndex], connID)
		connIDIndex++
	}
	// again, the maximum number of paths is already being probed
	pm.GetOrCreatePath(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 2000}, now)
	connID, frames, _ = pm.HandlePacket(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 2000}, now, nil, true)
	require.Zero(t, connID)
	require.Empty(t, frames)

	// losing the frame doesn't free up a path
	f1[0].Handler.OnLost(f1[0].Frame)
	pm.GetOrCreatePath(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 4000}, now)
	connID, frames, _ = pm.HandlePacket(&net.UDPAddr{IP: net.IPv4(1, 2, 3, 4), Port: 4000}, now, nil, true)
	require.Zero(t, connID)
	require.Empty(t, frames)
}
```

`TestPathManagerLimits` 以最大路径数 3 填满入站路径表，在第一条路径尚未超时前请求第四条路径被拒绝，随后 `HandlePacket` 不返回连接 ID 也不生成帧；对已有路径同时携带路径挑战时，在超时前后都能返回连接 ID 并同时生成挑战与回显响应，且不淘汰旧路径。达到 5 秒超时后创建新路径会淘汰最老路径并退订其连接 ID；切换路径清空路径表后可重新占用三条路径，第四条再次被拒绝；即使探测帧报告丢失，路径槽位也不会释放。测试覆盖路径上限、超时淘汰、响应对表的影响、切换清表与丢失不回收。

原文件 `flow_controller_stream_test.go` L47-104：
```go
func TestStreamFlowControllerFinalOffset(t *testing.T) {
	newFC := func() *streamFlowController {
		return newStreamFlowController(
			42,
			newConnectionFlowController(
				protocol.MaxByteCount,
				protocol.MaxByteCount,
				nil,
				utils.NewRTTStats(),
				utils.DefaultLogger,
			),
			protocol.MaxByteCount,
			protocol.MaxByteCount,
			protocol.MaxByteCount,
			utils.NewRTTStats(),
			utils.DefaultLogger,
		)
	}

	t.Run("duplicate final offset", func(t *testing.T) {
		fc := newFC()
		require.NoError(t, fc.UpdateHighestReceived(50, true, monotime.Now()))
		// it is valid to receive the same final offset multiple times
		require.NoError(t, fc.UpdateHighestReceived(50, true, monotime.Now()))
	})

	t.Run("inconsistent final offset", func(t *testing.T) {
		fc := newFC()
		require.NoError(t, fc.UpdateHighestReceived(50, true, monotime.Now()))
		err := fc.UpdateHighestReceived(51, true, monotime.Now())
		var terr *qerr.TransportError
		require.ErrorAs(t, err, &terr)
		require.Equal(t, qerr.FinalSizeError, terr.ErrorCode)
		require.Equal(t, "received inconsistent final offset for stream 42 (old: 50, new: 51 bytes)", terr.ErrorMessage)
	})

	t.Run("non-final offset past final offset", func(t *testing.T) {
		fc := newFC()
		require.NoError(t, fc.UpdateHighestReceived(50, true, monotime.Now()))
		// No matter the ordering, it's never ok to receive an offset past the final offset.
		err := fc.UpdateHighestReceived(60, false, monotime.Now())
		var terr *qerr.TransportError
		require.ErrorAs(t, err, &terr)
		require.Equal(t, qerr.FinalSizeError, terr.ErrorCode)
		require.Equal(t, "received offset 60 for stream 42, but final offset was already received at 50", terr.ErrorMessage)
	})

	t.Run("final offset smaller than previous offset", func(t *testing.T) {
		fc := newFC()
		require.NoError(t, fc.UpdateHighestReceived(50, false, monotime.Now()))
		// If we received offset already, it's invalid to receive a smaller final offset.
		err := fc.UpdateHighestReceived(40, true, monotime.Now())
		var terr *qerr.TransportError
		require.ErrorAs(t, err, &terr)
		require.Equal(t, qerr.FinalSizeError, terr.ErrorCode)
		require.Equal(t, "received final offset 40 for stream 42, but already received offset 50 before", terr.ErrorMessage)
	})
}
```

测试用接近最大值的连接与流窗口构造控制，分别验证终态偏移不变量：相同最终偏移重复出现合法；先收到最终偏移 50 再收到不同最终偏移 51 返回 `FinalSizeError` 且错误文本指出旧值 50 与新值 51；收到最终偏移 50 后再收到普通偏移 60 同样返回 `FinalSizeError`，因为任何数据都不能越过最终偏移；先收到普通偏移 50 再收到较小最终偏移 40 也返回 `FinalSizeError`。测试文本对应流控器中终态一致性检查的三条拒绝分支。

## 静态观察与未执行声明

以上注释只依据固定提交源码与测试文本的静态阅读，覆盖了配置零值与负数的不同语义、错误码文本、连接帧错误后的解析策略、加密级别清理、传输参数一致性校验、UDP 入口与无状态重置、HTTP/3 帧与头部校验、控制流与数据报错误处理、请求重试边界以及连接 ID、流映射、路径与流控测试期望。未安装 Go 工具链或 quic-go，未编译、未执行任何测试、未启动 HTTP/3 服务或客户端、未发送 UDP 包、未构造无状态重置或畸变帧，未实测任何行为。
