# 关闭握手与压缩：`close.go` 与 `compress.go` 拆解

本文对应 RFC 6455 §5.5.1、§7 与 RFC 7692 §5–§7，注释 `上游原文/coder-websocket/` 中 `close.go`、`compress.go` 及握手协商相关的 `accept.go`、`dial.go` 片段。固定提交 `a3ffca62f6219180c2a75ec8dd1dd2b051df3d05`。

## 1. 关闭状态码与错误类型（`close.go:16-85`）

- `StatusCode` 为 `int`，注释指向 RFC 6455 §7.4 与 IANA close code 注册表（`close.go:16-20`）。常量为 1000–1015 定义（`close.go:27-59`），其中 1012/1013/1014 不在 RFC 6455 首版，来自 IANA 后续登记；
- 1004 以未导出常量 `statusReserved` 占位（`close.go:33-34`）；1005（未带状态码）与 1006（异常关闭）定义上注明不能出现在线上关闭帧或仅在非 Wasm 场景作为错误指示（`close.go:36-44`）；1015 仅用于 Wasm 的 TLS 握手失败提示（`close.go:55-58`）；
- `CloseError{Code, Reason}` 实现 `error`，并有 `CloseStatus(err)` 辅助提取关闭码（`close.go:61-85`）。无效 UTF-8 在 `Reason` 中被替换为 U+FFFD 的约定见结构体注释（`close.go:61-63`）。

## 2. 主动关闭（`close.go:87-209`）

```go
func (c *Conn) Close(code StatusCode, reason string) error {
	ce, wireErr := wireCloseError(code, reason)
	err := c.closeAndWait(ce)
	if err != nil {
		return err
	}
	return wireErr
}
```

（`close.go:109-116`）

- `Close` 先用 `wireCloseError` 规范化出站状态码与原因：非法 code 替换为 1011 并生成 `wireErr`，但连接仍按替换后的关闭帧关闭（`close.go:309-320`）。`Close` 文档明确：code 合法范围为 1000–1003、1007–1014、3000–4999；原因超过 123 字节会按完整 rune 截断并返回 `ErrCloseReasonTruncated`（`close.go:96-105`）。
- `closeAndWait`（`close.go:118-147`）：用 `casClosing` 保证只执行一次关闭；重复调用等待剩余 goroutine 后返回 `net.ErrClosed`（`close.go:121-127`）；依次执行 `closeHandshake`、`close()` 释放底层连接、`waitGoroutines()`（15 秒等待 `CloseRead` 协程与上下文字段，`close.go:243-265`）。
- `closeHandshake` 先发关闭帧再等对端关闭帧，并核对对端回的关闭码与本地一致（`close.go:176-187`）。
- `writeClose` 若此前已发过关闭帧则直接返回（`close.go:190-196`），否则在 5 秒上下文内通过 `writeControl(opClose, ce.bytes())` 发送（`close.go:198-201`）。
- `waitCloseHandshake`（`close.go:211-241`）：先丢弃当前消息的剩余负载，再循环读帧并丢弃数据负载，直到收到关闭帧或发生错误。5 秒上下文传给了 `lockRead` 和 `readLoop`，两处丢弃负载的循环却直接调用 `c.br.ReadByte()`（`close.go:221-225`、`234-238`）。若对端只发送部分负载，且底层连接没有设置读取截止时间，`Close` 可能一直阻塞。

`CloseNow` 跳过关闭握手，直接关闭连接并等待协程退出（`close.go:151-174`），适用于对端不响应或需要立即止损的场景。

## 3. 入站关闭帧解析（`close.go:267-332`）

| 分支 | 行号 | 行为 |
| --- | --- | --- |
| 负载为空 | `close.go:268-272` | 返回 1005 `StatusNoStatusRcvd` |
| 负载为 1 字节 | `close.go:274-276` | 报错（容不下 2 字节状态码） |
| 解析状态码 | `close.go:278-281` | 大端读取 2 字节后交 `validWireCloseCode` 校验 |
| 解析原因 | `close.go:283-288` | `wireCloseReason` 做 UTF-8 规范化；截断错误被丢弃，因为收到的原因本来就受帧长限制 |

`validWireCloseCode`（`close.go:293-307`）拒绝 1004、1005、1006、1015，只接受 1000–1014 与 3000–4999；`bytes()` 把 2 字节大端 code 与原因拼成关闭帧负载，1005 时返回 nil（`close.go:322-332`）。

## 4. 压缩模式与协商字符串（`compress.go:11-73`）

| 模式 | 行号 | 默认阈值 | 行为 |
| --- | --- | --- | --- |
| `CompressionDisabled` | `compress.go:20-23` | — | 默认值，不协商 `permessage-deflate` |
| `CompressionContextTakeover` | `compress.go:25-36` | 128 字节 | 跨消息复用 32 KB 滑动窗口；每连接固定成本约 32 KB 窗口 + 1.2 MB `flate.Writer` + 池化 40 KB `flate.Reader` |
| `CompressionNoContextTakeover` | `compress.go:38-49` | 512 字节 | 每条消息新建/重置压缩状态，内存更省、压缩率更低 |

阈值默认值在 `newConn` 中按 `flateContextTakeover()` 结果设置为 128 或 512（`conn.go:132-137`）。`compressionOptions.String()` 生成协商头：`permessage-deflate` 加上可选的两个 `*_no_context_takeover` 参数（`compress.go:59-73`）。

## 5. 压缩/解压的 4 字节尾部（`compress.go:75-133`）

RFC 7692 规定压缩时在尾部补空 DEFLATE 块再去掉 4 字节 `0x00 0x00 0xff 0xff`，解压时补回（`rfc7692.txt:1033-1044`、`1125-1133`）。实现用一个常量与一个小型裁剪写入器对应：

- 常量 `deflateMessageTail = "\x00\x00\xff\xff"`（`compress.go:75-80`），注释说明它是为了让 `flate.Reader` 正常返回而补回的尾部。
- `trimLastFourBytesWriter`（`compress.go:82-133`）始终只保留最后 4 字节不写出：新数据到来时先算出应写出的 `extra`，把上次 `tail` 中可写的部分写出，再按长度维护新的尾 4 字节（`compress.go:98-132`）。`writeCompressedFrame` 在 `flateWriter.Flush()` 之后调用 `mw.trimWriter.reset()` 并发送缓冲内容（`write.go:140-188`）。
- 解压侧 `resetFlate` 在启用上下文接管时初始化 32 KB 滑动窗口与字典压缩读取器，把 `limitReader.r` 指向 `flate.Reader`，并把 `flateTail` 设为上述 4 字节（`read.go:120-138`）；压缩流读尽后 `msgReader.read` 先返回 `flateTail.Read(p)`（`read.go:500-507`），让 `flate.Reader` 看到完整结尾。

## 6. 滑动窗口字典（`compress.go:135-234`）

- `getFlateReader` 用 `flate.NewReaderDict(r, dict)` 或池化实例 `Reset(r, dict)` 复用解压器（`compress.go:135-148`）；`getFlateWriter` 以 `flate.BestSpeed` 创建或复用压缩器（`compress.go:150-164`）。
- `msgReader.Read` 在启用上下文接管时，把本次读出的明文字节写入字典窗口（`read.go:484-488`），即 `slidingWindow.write`：超过容量时只保留最近 `cap` 字节，空间不足时前移旧数据再追加（`compress.go:217-234`）。
- `flateContextTakeover` 按角色判断：客户端看对端是否要求 `server_no_context_takeover`，服务端看 `client_no_context_takeover`（`read.go:166-171`）。

## 7. 协商入口（`accept.go:288-328`、`dial.go:318-353`）

- 服务端 `selectDeflate` 只接受 `permessage-deflate`（`accept.go:288-304`）；`acceptDeflate` 逐项检查参数：两个 `*_no_context_takeover` 置位，`client_max_window_bits` 与 `server_max_window_bits=15` 被接受但不改变窗口（注释说明解码用更大窗口是可接受的），其余参数一律拒绝（`accept.go:306-328`）。
- 客户端 `verifyServerExtensions` 要求服务端返回的扩展必须是自己请求过的单个 `permessage-deflate`，遇到未知参数则报错（`dial.go:318-353`）。
- RFC 7692 把 `server_no_context_takeover` / `client_no_context_takeover` / `server_max_window_bits` / `client_max_window_bits` 四个参数用于限制内存占用（`rfc7692.txt:686-710`）；`client_no_context_takeover` 与 `client_max_window_bits` 在协商中是提示性参数，对端可以据此约束自身压缩器（`rfc7692.txt:757-960`、`1085-1120`）。

## 8. 安全提示

- RFC 7692 §8 直接引用历史压缩与安全传输组合的已知利用（CRIME）：启用上下文接管时，攻击者可控输入与敏感数据处于同一压缩历史会形成长度侧信道（`rfc7692.txt:1389-1394`）。对跨信任边界的消息（例如把用户输入与认证令牌拼在同一连接上下文）应评估关闭上下文接管或关闭压缩。
- 压缩会消耗 CPU 与每连接固定内存（`compress.go:25-49`），对连接数高、消息小的场景默认关闭是合理起点；解压输出受读限额约束（`read.go:131-138`、`543-584`），但压缩输入与解压 CPU 仍需容量评估。
