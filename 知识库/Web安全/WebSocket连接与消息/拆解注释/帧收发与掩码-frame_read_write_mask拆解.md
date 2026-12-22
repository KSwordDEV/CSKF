# 帧收发与掩码：`frame.go`、`read.go`、`write.go`、`mask.go` 拆解

本文对应 RFC 6455 §5.1–§5.6、§10.3–§10.4 与 `上游原文/coder-websocket/` 的帧处理实现，固定提交 `a3ffca62f6219180c2a75ec8dd1dd2b051df3d05`。

## 1. 帧头结构（`frame.go:16-48`）

```go
type header struct {
	fin    bool
	rsv1   bool
	rsv2   bool
	rsv3   bool
	opcode opcode

	payloadLength int64

	masked  bool
	maskKey uint32
}
```

（`frame.go:37-48`）

opcode 常量按 RFC 6455 §11.8 排列（`frame.go:18-33`）：`0x0` 续帧、`0x1` 文本、`0x2` 二进制，`0x8` 关闭、`0x9` Ping、`0xA` Pong；3–7 与 11–16 保留，读循环对未实现 opcode 直接报错（`read.go:214-218`）。

## 2. 读帧头（`frame.go:52-101`）

| 行号 | 动作 |
| --- | --- |
| `55-65` | 读首字节，取 FIN（bit7）、RSV1–3（bit6–4）、opcode（低 4 位） |
| `67-74` | 读次字节，取 MASK（bit7）与 7 位长度 |
| `75-84` | 长度 `<126` 直接取值；`==126` 读 2 字节大端；`==127` 读 8 字节大端 |
| `89-91` | 64 位长度转 `int64` 后为负则拒绝，挡住最高位为 1 的超长长度 |
| `93-99` | MASK=1 时读 4 字节 masking key，按小端存放（与 RFC 的字节序写法对应） |

读循环在拿到帧头后做三项协议校验（`read.go:185-220`）：

1. **RSV 位**：`readRSV1Illegal` 仅在协商了压缩且当前帧是文本/二进制首帧时才允许 RSV1，其余情况（未协商压缩、RSV1 出现在控制帧或续帧）以及任何 RSV2/RSV3 都报违规并排队 1002（`read.go:173-183`、`192-196`）。
2. **掩码方向**：服务端读到未掩码的客户端帧立即报错（`read.go:198-200`）。RFC 6455 §5.1 要求服务端关闭连接，但该分支只返回读取错误，没有排队发送 1002。
3. **控制帧优先处理**：`0x8`/`0x9`/`0xA` 交给 `handleControl`（`read.go:202-211`），数据帧才返回给上层（`read.go:212-213`）。

## 3. 写帧头（`frame.go:106-168`）

`writeFrameHeader` 是读帧头的逆过程：先拼 FIN/RSV/opcode 字节（`109-125`），再拼 MASK 位与长度选择（`130-143`）：长度 `> 65535` 记 127 并写 8 字节大端，`> 125` 记 126 并写 2 字节大端，否则直接写 7 位长度（`148-155`）。MASK=1 时写 4 字节小端 key（`160-166`）。长度阈值与 RFC 6455 §5.2 的 7/7+16/7+64 编码一致。

## 4. 控制帧处理（`read.go:292-358`）

`handleControl` 的防线全部先于业务回调：

- 负载长度必须落在 0–125，否则报错并排队 1002（`read.go:293-297`），对应 RFC 6455 §5.5“控制帧负载不超过 125 字节且不得分片”（`rfc6455.txt:1971-1976`）。
- `fin` 必须为真，分片的控制帧直接报错（`read.go:299-303`）。
- 读取控制帧负载使用独立的 5 秒上下文超时（`read.go:305-306`、`309-312`），避免慢速对端拖住读循环。
- MASK 位为 1 时先卸载掩码（`read.go:314-316`）。
- Ping：先调用可选回调，回调返回 `false` 则不回 Pong（`read.go:319-324`）；否则发 Pong 原样带回负载（`read.go:325`）。Ping 负载会被回显，故不应携带秘密。
- Pong：回调后按负载匹配 `activePings` 中的通道并唤醒等待者（`read.go:326-339`）；`Ping()` 的负载是自增计数器 `pingCounter` 的十进制字符串（`conn.go:224-260`）。
- Close：调用 `parseClosePayload` 解析并校验状态码（`read.go:342-357`），失败时排队 1002；成功则记录关闭原因并安排回送关闭帧（`read.go:351-357`）。

## 5. 消息分片重组（`read.go:405-541`）

- `reader` 每次只允许一个未读完的消息：上一个消息未读完就取下一个 `Reader` 会报 `previous message not read to completion`（`read.go:414-416`）；首帧为续帧时直接报错（`read.go:423-427`）。
- `msgReader.read` 的循环（`read.go:500-541`）：
  - 当前帧负载读尽且 FIN=0 时，继续读下一帧头（`510-513`）；若下一帧不是续帧，说明消息未结束就开始了新消息，报违规并排队 1002（`514-518`）；否则 `setFrame` 切换负载长度与掩码 key 继续（`519`）。
  - 当前帧负载读尽且 FIN=1 时：未压缩消息返回 `io.EOF` 表示消息结束（`503-507`）；压缩消息先返回尾部 4 字节（`504-506`，见第 7 节）。
  - 每次读负载时把 `p` 截到不超过剩余 `payloadLength`，调用 `readFramePayload` 读满，扣减剩余长度；服务端才卸载掩码（`524-539`）。
- 归档版本的读取路径没有 `unicode/utf8` 校验代码，文本帧的 UTF-8 合法性需要应用层自行保证（见 [机制与源码拆解](../机制与源码拆解.md) 第 6 节）。

## 6. 读限额（`read.go:88-118`、`543-584`）

- 默认每消息 32768 字节（`read.go:107`），构造 `msgReader` 时以 `defaultReadLimit+1` 初始化 `limitReader`（`read.go:109-117`），`SetReadLimit(n)` 同样存 `n+1`，多出的一字节用于判断“恰好读满”与“越界”（`read.go:97-105`）。
- `limitReader.Read` 在剩余额度为 0 时排队 `StatusMessageTooBig`（1009）并返回包装 `ErrMessageTooBig` 的错误（`read.go:564-573`）；额度为负表示不限制（`read.go:565-567`）。读取后若额度变负归零，防止无符号回转（`read.go:579-582`）。
- 压缩协商时 `limitReader.r` 指向解压后的 `flate.Reader`（`read.go:131-138`），因此限额计量的是解压后的字节数，对压缩炸弹类放大同样生效。

## 7. 写路径（`write.go:29-406`）

- `Write(ctx, typ, p)` 是单帧快捷路径：若未启用压缩或长度低于阈值，直接 `writeFrame(..., fin=true, ..., p)`（`write.go:103-115`）；`Writer` 返回的流式写入每片先以 `fin=false` 发送，`Close` 时补空 FIN 帧（`write.go:191-264`）。
- 压缩发送时 `writeCompressedFrame` 把压缩输出写入池化缓冲，先 flush 再裁掉尾部 4 字节，最后以单帧发出（`write.go:140-188`）；`rsv1` 只在压缩的文本/二进制帧上置位（`write.go:341-344`）。
- `writeFrame`（`write.go:290-370`）：
  - 关闭已发送后仅允许继续写 Pong（`write.go:311-317`），与 RFC 6455 §5.5.2 允许关闭后回应 Ping 的语义对应；
  - 客户端方向强制 `masked=true` 且每次写帧都从 `crypto/rand` 取 4 字节 key（`write.go:332-339`）；
  - 写完负载且 FIN=1 时刷新缓冲（`write.go:356-361`）；发送 close 帧后记录 `closeSentErr`（`write.go:363-367`）。
- `writeFramePayload` 在 `bufio.Writer` 可用缓冲上就地掩码，缓冲满时先刷出再继续（`write.go:372-406`），避免为掩码额外分配整段拷贝。

## 8. 掩码算法（`mask.go:19-127`）

```go
func maskGo(b []byte, key uint32) uint32 {
	if len(b) >= 8 {
		key64 := uint64(key)<<32 | uint64(key)
		for len(b) >= 128 { ... }
		...
	}
	for len(b) >= 4 {
		v := binary.LittleEndian.Uint32(b)
		binary.LittleEndian.PutUint32(b, v^key)
		b = b[4:]
	}
	for i := range b {
		b[i] ^= byte(key)
		key = bits.RotateLeft32(key, -8)
	}
	return key
}
```

（`mask.go:19-24`、`115-127`，大段展开以省略号带过）

- 32 位 key 复制成 64 位 `key64` 后按 8 字节异或，循环按 128/64/32/16/8 字节分档递减（`mask.go:20-112`）。
- 尾部不足 4 字节时按字节异或并旋转 key（`mask.go:122-125`），返回旋转后的 key 供跨缓冲续用（`mask.go:8-18` 注释）。
- 该函数在读取路径被 `msgReader.read` 调用（`read.go:535-537`），在写入路径被 `writeFramePayload` 调用（`write.go:379-399`）；另有汇编实现与纯 Go 回退分别位于 `mask_asm.go`、`mask_go.go`。
- RFC 6455 §5.3（`rfc6455.txt:1785-1816`）要求每帧使用新的、来自强熵源的不可预测 key；实现中客户端写帧时按帧取随机 key（`write.go:332-339`），服务端不生成 key，只校验并卸载客户端掩码。掩码防的是代理/缓存被恶意字节污染（`rfc6455.txt:2813-2856`），不是内容保密。

## 9. 小结：实现与规范的对照

| 规范要求 | 规范位置 | 实现位置 | 备注 |
| --- | --- | --- | --- |
| FIN/RSV/opcode/长度 7-16-64 位 | RFC 6455 §5.2 | `frame.go:52-168` | 负载长度含负数检查 |
| 控制帧 ≤125 字节且不分片 | RFC 6455 §5.5 | `read.go:292-303` | 违规发 1002 |
| 服务端拒绝未掩码帧 | RFC 6455 §5.1、§5.3 | `read.go:198-200`、`535-537` | 客户端侧未见对应拒绝检查 |
| 文本帧 UTF-8 非法应失败 | RFC 6455 §8.1 | 未在归档源码中发现消息层校验 | 应用层需自行校验 |
| 帧与重组消息长度上限 | RFC 6455 §10.4 | `read.go:97-117`、`543-584` | 默认 32 KiB，计量解压后字节 |
