# h11 读取定界：`_readers.py` 拆解

- 原文件：`上游原文/h11/h11/_readers.py`
- 固定提交：`db194cfc436a6f803cc5f0640029f5453d025f0e`（2026-12-16T07:38:18Z）
- 行范围：`122-142`、`148-210`、`213-221`、`235-250`
- 许可：MIT（`上游原文/h11/LICENSE.txt`）
- 说明：代码为归档文件节选，语句保持原样；为排版删除了部分空行和英文注释，中文注释为本库补写；行号对应归档文件。

## 1. 读取器的三种返回值

文件开头的注释（`_readers.py:1-17`）定义了协议：

- 返回一个事件：消费了缓冲中的部分字节。
- 抛 `LocalProtocolError`：输入非法。
- 返回 `None`：需要更多数据。

读取器还可能有 `read_eof` 属性，在收到 EOF 时调用；无论是否有该属性，`Connection` 之后都会生成 `ConnectionClosed` 事件。这个约定让“数据不够”和“数据非法”分开处理，避免把半条消息当成完整消息。

## 2. ContentLengthReader：按剩余字节读取

`_readers.py:122-142`：

```python
class ContentLengthReader:
    def __init__(self, length: int) -> None:
        self._length = length       # 声明的总长度，仅用于错误信息
        self._remaining = length    # 还剩多少字节要读

    def __call__(self, buf: ReceiveBuffer) -> Union[Data, EndOfMessage, None]:
        if self._remaining == 0:
            return EndOfMessage()   # 长度耗尽：消息体结束
        data = buf.maybe_extract_at_most(self._remaining)  # 最多取剩余长度
        if data is None:
            return None             # 缓冲不够：等更多数据
        self._remaining -= len(data)
        return Data(data=data)

    def read_eof(self) -> NoReturn:
        raise RemoteProtocolError(
            "peer closed connection without sending complete message body "
            "(received {} bytes, expected {})".format(
                self._length - self._remaining, self._length
            )
        )
```

要点：

- `maybe_extract_at_most(n)` 不会越过声明长度去读下一条请求；即使缓冲里已经有更多字节，也只取剩余部分。
- 读满后返回 `EndOfMessage()`，下一条消息从缓冲剩余处开始。
- 提前 EOF 直接报 `RemoteProtocolError`，不会把不完整 body 当作完整消息。错误信息包含已收/预期字节数，便于定位截断。

## 3. ChunkedReader：chunk-size、扩展、尾部和 trailer

`_readers.py:148-210` 的状态比 CL 读取器多：

```python
class ChunkedReader:
    def __init__(self) -> None:
        self._bytes_in_chunk = 0        # 当前 chunk 还剩多少数据
        self._bytes_to_discard = b""    # chunk 数据后要匹配并丢弃的 CRLF
        self._reading_trailer = False   # 是否已进入 trailer 段

    def __call__(self, buf: ReceiveBuffer) -> Union[Data, EndOfMessage, None]:
        if self._reading_trailer:
            lines = buf.maybe_extract_lines()   # trailer 按行读取
            if lines is None:
                return None
            return EndOfMessage(headers=list(_decode_header_lines(lines)))

        if self._bytes_to_discard:
            data = buf.maybe_extract_at_most(len(self._bytes_to_discard))
            if data is None:
                return None
            if data != self._bytes_to_discard[: len(data)]:
                raise LocalProtocolError(
                    f"malformed chunk footer: {data!r} (expected {self._bytes_to_discard!r})")
            self._bytes_to_discard = self._bytes_to_discard[len(data):]
            if self._bytes_to_discard:
                return None
            # 继续读下一个 chunk

        if self._bytes_in_chunk == 0:
            chunk_header = buf.maybe_extract_next_line()  # 读 chunk-size 行
            if chunk_header is None:
                return None
            matches = validate(
                chunk_header_re, chunk_header,
                "illegal chunk header: {!r}", chunk_header)
            # XX FIXME: we discard chunk extensions. Does anyone care?
            self._bytes_in_chunk = int(matches["chunk_size"], base=16)
            if self._bytes_in_chunk == 0:
                self._reading_trailer = True   # 0 号 chunk：进入 trailer
                return self(buf)
            chunk_start = True
        else:
            chunk_start = False

        data = buf.maybe_extract_at_most(self._bytes_in_chunk)
        if data is None:
            return None
        self._bytes_in_chunk -= len(data)
        if self._bytes_in_chunk == 0:
            self._bytes_to_discard = b"\r\n"  # 数据后必须是 CRLF
            chunk_end = True
        else:
            chunk_end = False
        return Data(data=data, chunk_start=chunk_start, chunk_end=chunk_end)
```

要点：

- chunk-size 用 `int(..., base=16)` 解析；`chunk_header_re` 来自 `_abnf.py` 的 `chunk_header`，只接受合法十六进制和可选的 chunk-ext。它不额外限制前导零。
- 注释明确写了“丢弃 chunk extensions”；扩展内容不会进入事件，也不会参与后续校验。对需要审计扩展的场景，这是一个盲区。
- chunk 数据后要求精确的 `\r\n`；不匹配就报 `malformed chunk footer`。它分片比对，允许一次只收到部分 CRLF。
- 0 号 chunk 后切到 trailer 模式，按行读取并 `_decode_header_lines`；trailer 头部会作为 `EndOfMessage.headers` 返回。
- 提前 EOF 报 `RemoteProtocolError("... incomplete chunked read")`。

## 4. Http10Reader：读到关闭

`_readers.py:213-221`：

```python
class Http10Reader:
    def __call__(self, buf: ReceiveBuffer) -> Optional[Data]:
        data = buf.maybe_extract_at_most(999999999)  # 取当前缓冲的所有数据
        if data is None:
            return None
        return Data(data=data)

    def read_eof(self) -> EndOfMessage:
        return EndOfMessage()   # EOF 即消息结束
```

HTTP/1.0 没有 CL/TE 时只能靠关闭连接定界。`read_eof` 返回 `EndOfMessage`，与 CL/chunked 读取器的“提前 EOF 报错”形成对比：同样是 EOF，在不同 framing 下含义完全不同。

## 5. READERS 分派

`_readers.py:235-250`：

```python
READERS: ReadersType = {
    (CLIENT, IDLE): maybe_read_from_IDLE_client,          # 客户端读响应行/头
    (SERVER, IDLE): maybe_read_from_SEND_RESPONSE_server, # 服务端读请求行/头
    (SERVER, SEND_RESPONSE): maybe_read_from_SEND_RESPONSE_server,
    (CLIENT, DONE): expect_nothing,
    (CLIENT, MUST_CLOSE): expect_nothing,
    (CLIENT, CLOSED): expect_nothing,
    (SERVER, DONE): expect_nothing,
    (SERVER, MUST_CLOSE): expect_nothing,
    (SERVER, CLOSED): expect_nothing,
    SEND_BODY: {
        "chunked": ChunkedReader,          # _body_framing 选出的 framing
        "content-length": ContentLengthReader,
        "http/1.0": Http10Reader,
    },
}
```

`SEND_BODY` 的键不是头部原始值，而是 `_connection.py` 的 `_body_framing` 计算出的 framing 类型。读取器本身不决定“用 CL 还是 TE”；它只负责在已经选定的 framing 下读取。因此 CL+TE 的处理差异发生在 `_body_framing`，而不是这里。

## 6. 对排查的提示

- 看到 `incomplete chunked read` 或 `peer closed connection without sending complete message body` 时，先确认是客户端/代理截断、超时，还是 chunked 终止缺失；不要只看应用层 500。
- h11 丢弃 chunk extensions，审计扩展内容需要额外的原始字节采集。
- trailer 会进入 `EndOfMessage.headers`；如果应用只读 body 不读 trailer，可能漏掉 `Content-MD5`、签名或审计字段。
- `Http10Reader` 的 EOF 语义与 CL/chunked 不同；混合 HTTP/1.0 与 HTTP/1.1 的链路要单独核对。

出处与许可见 [机制与源码拆解](../机制与源码拆解.md) 与 [来源说明](../../../../参考资料/来源说明/红队与对抗/HTTP消息定界与请求走私.md)。
