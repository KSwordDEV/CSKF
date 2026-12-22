# h11 帧选择与连接复用：`_connection.py` 与 `_headers.py` 拆解

- 原文件：`上游原文/h11/h11/_connection.py`、`上游原文/h11/h11/_headers.py`
- 固定提交：`db194cfc436a6f803cc5f0640029f5453d025f0e`（2026-12-16T07:38:18Z）
- 行范围：`_connection.py:84-90`、`93-141`、`235-253`、`299-308`、`364-430`；`_headers.py:152-206`
- 许可：MIT（`上游原文/h11/LICENSE.txt`）
- 说明：代码为归档文件节选，语句保持原样；为排版删除了部分空行和英文注释，中文注释为本库补写；行号对应归档文件。

## 1. 头部规范化先决定“哪些值可以接受”

`_headers.py:152-206` 的 `normalize_and_validate` 在 `_parsed=True` 时跳过字段名/值的正则校验，但仍做语义归一化：

```python
def normalize_and_validate(headers, _parsed=False):
    new_headers = []
    seen_content_length = None
    saw_transfer_encoding = False

    for name, value in headers:
        raw_name = name
        name = name.lower()

        if name == b"content-length":
            lengths = {length.strip() for length in value.split(b",")}
            if len(lengths) != 1:
                raise LocalProtocolError("conflicting Content-Length headers")
            value = lengths.pop()
            validate(_content_length_re, value, "bad Content-Length")
            if len(value) > CONTENT_LENGTH_MAX_DIGITS:
                raise LocalProtocolError("bad Content-Length")

            if seen_content_length is None:
                seen_content_length = value
                new_headers.append((raw_name, name, value))
            elif seen_content_length != value:
                raise LocalProtocolError("conflicting Content-Length headers")

        elif name == b"transfer-encoding":
            if saw_transfer_encoding:
                raise LocalProtocolError(
                    "multiple Transfer-Encoding headers", error_status_hint=501)
            value = value.lower()
            if value != b"chunked":
                raise LocalProtocolError(
                    "Only Transfer-Encoding: chunked is supported",
                    error_status_hint=501)
            saw_transfer_encoding = True
            new_headers.append((raw_name, name, value))

        else:
            new_headers.append((raw_name, name, value))
```

要点：

- `Content-Length` 先按逗号拆成集合；值不唯一就报冲突。
- 重复的相同 `Content-Length` 被接受，只保留第一个；不同值报冲突。这与 llhttp 的“任何重复都拒绝”不同。
- 多个 `Transfer-Encoding` 字段被拒绝；单个值必须是 `chunked`（大小写不敏感）；其他编码返回 501 提示。
- 该函数**不检查 CL 与 TE 是否同时存在**。两者可以同时通过规范化，进入 `_body_framing`。

## 2. `_body_framing` 的优先级

`_connection.py:93-141`：

```python
def _body_framing(request_method, event):
    # 1. 无 body 的响应：HEAD、1xx、204、304、CONNECT 2xx
    if type(event) is Response:
        if (event.status_code in (204, 304)
                or request_method == b"HEAD"
                or (request_method == b"CONNECT" and 200 <= event.status_code < 300)):
            return ("content-length", (0,))

    # 2. Transfer-Encoding 优先于 Content-Length
    transfer_encodings = get_comma_header(event.headers, b"transfer-encoding")
    if transfer_encodings:
        assert transfer_encodings == [b"chunked"]
        return ("chunked", ())

    # 3. 没有 TE 才看 CL
    content_lengths = get_comma_header(event.headers, b"content-length")
    if content_lengths:
        return ("content-length", (int(content_lengths[0]),))

    # 4. 都没有：请求视为 0，响应读到关闭
    if type(event) is Request:
        return ("content-length", (0,))
    else:
        return ("http/1.0", ())
```

要点：

- TE 存在时直接选 chunked，不检查 CL 是否也存在；这是 RFC 9112 §6.3 第 3 条的“TE 覆盖 CL”路径。
- 重复 CL 在 `_headers.py` 已合并为第一个值；这里直接 `int(content_lengths[0])`。
- 请求没有 CL/TE 时视为 0 字节 body；响应没有 CL/TE 时用 `http/1.0` 读取器（读到关闭）。
- `assert transfer_encodings == [b"chunked"]` 是内部一致性断言；因为 `_headers.py` 已拒绝非 chunked 和多个 TE 字段，正常路径不会触发。自定义头部来源或绕过 `normalize_and_validate` 时可能触发 `AssertionError`，这属于上层误用。

## 3. keep-alive 只看 Connection 与 HTTP 版本

`_connection.py:84-90`：

```python
def _keep_alive(event):
    connection = get_comma_header(event.headers, b"connection")
    if b"close" in connection:
        return False          # 任一端要求关闭
    if getattr(event, "http_version", b"1.1") < b"1.1":
        return False          # HTTP/1.0 默认关闭
    return True               # HTTP/1.1 默认复用
```

这段逻辑没有检查 CL+TE、重复 CL 或未知 TE。也就是说，h11 不会因为头部歧义自动关闭连接；是否关闭由使用 h11 的服务器框架决定。RFC 9112 §6.1 要求服务器在响应 CL+TE 请求后关闭连接；只依赖 h11 的默认 `_keep_alive` 不足以满足该要求。

`_connection.py:299-308` 在发送 Request/Response 时调用 `_keep_alive`，如果返回 False 就执行 `self._cstate.process_keep_alive_disabled()`，把连接标为必须关闭。这个判断只看头部，不看 framing 是否歧义。

## 4. 接收缓冲与 PAUSED

`_connection.py:364-408` 的 `receive_data` 只追加字节：

```python
def receive_data(self, data):
    if data:
        if self._receive_buffer_closed:
            raise RuntimeError("received close, then received more data?")
        self._receive_buffer += data   # 只缓冲，不解析
    else:
        self._receive_buffer_closed = True  # 空 bytes 表示 EOF
```

`_connection.py:410-430` 的 `_extract_next_receive_event` 在 `DONE` 且缓冲仍有数据时返回 `PAUSED`：

```python
state = self.their_state
if state is DONE and self._receive_buffer:
    return PAUSED   # 当前响应未处理完，不能继续解析下一条请求
```

这个设计防止“上一条响应还没发完就解析下一条请求”，但也意味着：如果应用不调用 `start_next_cycle()`，缓冲里的后续请求不会被解析；如果调用了，后续请求就会在同一条连接上继续。

## 5. start_next_cycle 重置连接状态

`_connection.py:235-253`：

```python
def start_next_cycle(self):
    old_states = dict(self._cstate.states)
    self._cstate.start_next_cycle()   # 双方都在 DONE 才允许
    self._request_method = None       # 清掉上一条请求的方法
    # http_version 保留，连接级别属性延续
    assert not self.client_is_waiting_for_100_continue
    self._respond_to_state_changes(old_states)
```

`start_next_cycle` 只检查状态机是否双方 `DONE`，不检查上一条请求是否带 CL+TE 或重复 CL。服务器框架如果在歧义请求后调用它，就会把连接交给下一条请求。修复应在框架层：检测到歧义时不要调用 `start_next_cycle`，直接关闭连接。

## 6. 响应头清理

`_connection.py:602-652` 的 `_clean_up_response_headers_for_sending` 负责在发送响应时补 `Connection: close`、删除不允许的 `Content-Length`、在 HTTP/1.1 下使用 chunked。它处理的是**响应**方向的 framing，不是请求方向；请求方向的 CL+TE 策略仍在 `_body_framing` 和上层应用。

## 7. 对修复的提示

- 在使用 h11 的服务器中，增加请求级策略：CL+TE、重复 CL（即使相同）、未知 TE、冒号前空白等，一律 400 并在响应后关闭，不调用 `start_next_cycle`。
- 不要只依赖 `_keep_alive`；它只表达 HTTP/1.1 的默认复用规则，不表达 RFC 9112 §6.1 的“CL+TE 后必须关闭”。
- 如果应用自己构造 `Headers` 或调用 `normalize_and_validate(_parsed=True)`，要确保传入的字段已经过与解析器一致的校验；否则可能触发 `_body_framing` 的断言或绕过 TE 限制。
- 记录 `start_next_cycle` 的调用点与连接池复用策略；这是把“解析差异”变成“可复用连接上的第二条请求”的关键一步。

出处与许可见 [机制与源码拆解](../机制与源码拆解.md) 与 [来源说明](../../../../参考资料/来源说明/红队与对抗/HTTP消息定界与请求走私.md)。
