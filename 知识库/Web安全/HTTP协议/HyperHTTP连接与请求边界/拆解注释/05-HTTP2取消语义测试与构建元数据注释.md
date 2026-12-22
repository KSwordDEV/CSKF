# 拆解注释 05：HTTP/2 取消语义、行为测试与构建元数据

本文件对 Hyper 标签 `v1.13.1`（提交 `16ac4b5f42b0933d95ae9782c635d5d4c7173afc`）中取消语义与响应体、HTTP/2 连接 API、HTTP/1 行为测试、升级示例与许可元数据的源码做逐段节选和讲解。全篇节选 27 处，覆盖 13 个归档文件，所有节选均从 `上游原文/hyper-1.13.1/` 按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 Hyper、Rust、Cargo、Tokio、h2、httparse 或任何测试与探测负载，所有结论未执行、未实测。

原文件 `src/lib.rs` L11-54：
```
//! # hyper
//!
//! hyper is a **fast** and **correct** HTTP implementation written in and for Rust.
//!
//! ## Features
//!
//! - HTTP/1 and HTTP/2
//! - Asynchronous design
//! - Leading in performance
//! - Tested and **correct**
//! - Extensive production use
//! - [Client](client/index.html) and [Server](server/index.html) APIs
//!
//! If just starting out, **check out the [Guides](https://hyper.rs/guides/1/)
//! first.**
//!
//! ## "Low-level"
//!
//! hyper is a lower-level HTTP library, meant to be a building block
//! for libraries and applications.
//!
//! If looking for just a convenient HTTP client, consider the
//! [reqwest](https://crates.io/crates/reqwest) crate.
//!
//! # Cancel safety
//!
//! Futures returned by hyper are cancel safe: dropping a future before it
//! completes is the supported way to cancel the operation. The protocol in
//! use changes what that cancellation actually does on the wire:
//!
//! - **HTTP/1** has no in-protocol way to abort a single request without
//!   affecting the shared connection, so dropping an in-flight request future
//!   closes the underlying TCP connection. Any subsequent call on the same
//!   `SendRequest` returns a `canceled` error; the connection cannot be
//!   reused.
//! - **HTTP/2** resets the single stream with `RST_STREAM` (`CANCEL` error
//!   code) and notifies the peer immediately rather than continuing to
//!   deliver a response body that would be discarded. The shared connection
//!   stays usable for other in-flight and future requests.
//!
//! See the documentation on individual futures — for example
//! `SendRequest::send_request` in `client::conn::http1` and the equivalent
//! in `client::conn::http2` — for the protocol-specific behavior on
//! cancellation.
```

讲解：crate 文档说明 Hyper 是低层 HTTP 实现与构建块，并专门给出 Cancel safety：drop future 是受支持的取消方式。HTTP/1 没有协议内单请求中止机制，drop 在途请求会关闭底层 TCP 且后续 SendRequest 返回 canceled；HTTP/2 则发送 RST_STREAM(CANCEL)，只重置该流，共享连接仍可供其它在途与未来请求使用。

原文件 `src/lib.rs` L96-115：
```
//! # Stability
//!
//! It's worth talking a bit about the stability of hyper. hyper's API follows
//! [SemVer](https://semver.org). Breaking changes will only be introduced in
//! major versions, if ever. New additions to the API, such as new types,
//! methods, or traits will only be added in minor versions.
//!
//! Some parts of hyper are documented as NOT being part of the stable API. The
//! following is a brief list, you can read more about each one in the relevant
//! part of the documentation.
//!
//! - Downcasting error types from `Error::source()` is not considered stable.
//! - Private dependencies use of global variables is not considered stable.
//!   So, if a dependency uses `log` or `tracing`, hyper doesn't promise it
//!   will continue to do so.
//! - Behavior from default options is not stable. hyper reserves the right to
//!   add new options that are enabled by default which might alter the
//!   behavior, for the purposes of protection. It is also possible to _change_
//!   what the default options are set to, also in efforts to protect the
//!   most people possible.
```

讲解：Stability 段列出不保证稳定的内容：从 `Error::source()` downcast 错误类型不稳定；私有依赖是否使用全局日志变量不稳定；默认选项行为也不稳定，Hyper 保留为保护目的增加或改变默认选项的权利。因此观测与配置只能以当前固定提交文档为准，不能假定跨版本不变。

原文件 `src/body/mod.rs` L46-62：
````
//! A body only advances when it is polled. Processing each frame before
//! polling for the next one preserves back-pressure on the connection.
//!
//! If a body is known to be small, it can be collected into memory instead:
//!
//! ```
//! use http_body_util::BodyExt as _;
//! use hyper::body::{Bytes, Incoming};
//!
//! /// Consider using `Limited` if the body is untrusted.
//! async fn read_entire_body(body: Incoming) -> Result<Bytes, hyper::Error> {
//!     Ok(body.collect().await?.to_bytes())
//! }
//! ```
//!
//! Collecting buffers the whole body, so it should be avoided for large or
//! untrusted bodies unless their size is limited.
````

讲解：body 模块文档强调背压：body 只在被 poll 时前进，逐帧处理后再取下一帧可把压力传回连接；若已知 body 很小可 collect 到内存，但示例注释提醒对不可信 body 应使用 `Limited`，因为 collect 会缓冲整个 body。

原文件 `src/body/incoming.rs` L110-128：
```
    #[cfg(all(feature = "http2", any(feature = "client", feature = "server")))]
    pub(crate) fn h2(
        recv: h2::RecvStream,
        mut content_length: DecodedLength,
        ping: ping::Recorder,
    ) -> Self {
        // If the stream is already EOS, then the "unknown length" is clearly
        // actually ZERO.
        if !content_length.is_exact() && recv.is_end_stream() {
            content_length = DecodedLength::ZERO;
        }

        Incoming::new(Kind::H2 {
            data_done: false,
            ping,
            content_length,
            recv,
        })
    }
```

讲解：`Incoming::h2` 在 content_length 不是精确长度且 RecvStream 已处于 EOS 时把长度改为 ZERO，避免把已结束的空流报告为未知长度；随后构造 H2 类型保存 data_done、ping recorder、content_length 与 recv。

原文件 `src/body/incoming.rs` L218-250：
```
    fn is_end_stream(&self) -> bool {
        match &self.kind {
            Kind::Empty => true,
            #[cfg(all(feature = "http1", any(feature = "client", feature = "server")))]
            Kind::Chan {
                content_length,
                rx: _,
            } => *content_length == DecodedLength::ZERO,
            #[cfg(all(feature = "http2", any(feature = "client", feature = "server")))]
            Kind::H2 {
                recv: h2,
                content_length: _,
                data_done: _,
                ping: _,
            } => h2.is_end_stream(),
            #[cfg(feature = "ffi")]
            Kind::Ffi(..) => false,
        }
    }

    fn size_hint(&self) -> SizeHint {
        #[cfg(all(
            any(feature = "http1", feature = "http2"),
            any(feature = "client", feature = "server")
        ))]
        fn opt_len(decoded_length: DecodedLength) -> SizeHint {
            if let Some(content_length) = decoded_length.into_opt() {
                SizeHint::with_exact(content_length)
            } else {
                SizeHint::default()
            }
        }

```

讲解：`is_end_stream` 对 Chan 只在 content_length 为 ZERO 时为真，对 H2 直接委托 `recv.is_end_stream()`；`size_hint` 内部的 `opt_len` 仅在 `DecodedLength::into_opt()` 返回 Some 时给出 `with_exact`，chunked 与 close-delimited 返回默认未知 hint。

原文件 `src/client/conn/http2.rs` L97-107：
```
impl<B> SendRequest<B> {
    /// Polls to determine whether this sender can be used yet for a request.
    ///
    /// If the associated connection is closed, this returns an Error.
    pub fn poll_ready(&mut self, _cx: &mut Context<'_>) -> Poll<crate::Result<()>> {
        if self.is_closed() {
            Poll::Ready(Err(crate::Error::new_closed()))
        } else {
            Poll::Ready(Ok(()))
        }
    }
```

讲解：HTTP/2 `SendRequest::poll_ready` 与 HTTP/1 不同：只要 `is_closed()` 为 false 就返回 Ready(Ok(()))，不检查是否有单请求在途。这是因为 HTTP/2 连接可并发多流，`SendRequest` 内部是 `UnboundedSender` 且可 Clone。

原文件 `src/client/conn/http2.rs` L143-156：
```
    /// `req` must have a `Host` header.
    ///
    /// Absolute-form `Uri`s are not required. If received, they will be serialized
    /// as-is.
    ///
    /// # Cancel safety
    ///
    /// Dropping the returned future is the supported way to cancel an
    /// in-flight HTTP/2 request. The stream is reset with `RST_STREAM`
    /// (`CANCEL` error code); the shared connection remains usable for
    /// other in-flight and future requests. The peer is notified
    /// immediately rather than continuing to send a response body that
    /// would be discarded.
    ///
```

讲解：HTTP/2 `send_request` 文档同样要求 Host 头并说明 absolute-form Uri 不要求、收到时原样序列化；取消语义明确：drop future 会发送 RST_STREAM(CANCEL) 通知对端并立即停止交付将被丢弃的响应体，而共享连接继续可用。

原文件 `src/client/conn/http2.rs` L235-246：
```
    /// Returns whether the [extended CONNECT protocol][1] is enabled or not.
    ///
    /// This setting is configured by the server peer by sending the
    /// [`SETTINGS_ENABLE_CONNECT_PROTOCOL` parameter][2] in a `SETTINGS` frame.
    /// This method returns the currently acknowledged value received from the
    /// remote.
    ///
    /// [1]: https://datatracker.ietf.org/doc/html/rfc8441#section-4
    /// [2]: https://datatracker.ietf.org/doc/html/rfc8441#section-3
    pub fn is_extended_connect_protocol_enabled(&self) -> bool {
        self.inner.1.is_extended_connect_protocol_enabled()
    }
```

讲解：`Connection::is_extended_connect_protocol_enabled` 返回对端通过 SETTINGS 的 `SETTINGS_ENABLE_CONNECT_PROTOCOL` 参数已确认的值，用于调用方决定能否发送 extended CONNECT（RFC 8441）；这是协商后的状态查询，不是本地单方面开关。

原文件 `src/client/conn/http2.rs` L497-560：
```
    /// Set the maximum write buffer size for each HTTP/2 stream.
    ///
    /// Default is currently 1MB, but may change.
    ///
    /// # Panics
    ///
    /// The value must be no larger than `u32::MAX`.
    pub fn max_send_buf_size(&mut self, max: usize) -> &mut Self {
        assert!(max <= u32::MAX as usize);
        self.h2_builder.max_send_buffer_size = max;
        self
    }

    /// Configures the maximum number of pending reset streams allowed before a GOAWAY will be sent.
    ///
    /// This will default to the default value set by the [`h2` crate](https://crates.io/crates/h2).
    /// As of v0.4.0, it is 20.
    ///
    /// See <https://github.com/hyperium/hyper/issues/2877> for more information.
    pub fn max_pending_accept_reset_streams(&mut self, max: impl Into<Option<usize>>) -> &mut Self {
        self.h2_builder.max_pending_accept_reset_streams = max.into();
        self
    }

    /// Configures the maximum number of local resets due to protocol errors made by the remote end.
    ///
    /// See the documentation of [`h2::client::Builder::max_local_error_reset_streams`] for more
    /// details.
    ///
    /// The default value is 1024.
    pub fn max_local_error_reset_streams(&mut self, max: impl Into<Option<usize>>) -> &mut Self {
        self.h2_builder.max_local_error_reset_streams = max.into();
        self
    }

    /// Sets the duration to remember locally reset streams.
    ///
    /// When a stream is explicitly reset by either the client or the server,
    /// the HTTP/2 specification requires that any further frames received for
    /// that stream must be ignored for "some time".
    ///
    /// In order to satisfy the specification, internal state must be maintained
    /// to implement the behavior. This state grows linearly with the number of
    /// streams that are locally reset.
    ///
    /// The `reset_stream_duration` setting configures the max amount of time
    /// this state will be maintained in memory. Once the duration elapses, the
    /// stream state is purged from memory.
    ///
    /// Once the stream has been fully purged from memory, any additional frames
    /// received for that stream will result in a connection level protocol
    /// error, forcing the connection to terminate.
    ///
    /// The default value is determined by the `h2` crate, and is currently
    /// 1 second.
    ///
    /// See the documentation of [`h2::client::Builder::reset_stream_duration`] for more
    /// details.
    ///
    /// [`h2::client::Builder::reset_stream_duration`]: https://docs.rs/h2/client/struct.Builder.html#method.reset_stream_duration
    pub fn reset_stream_duration(&mut self, dur: Duration) -> &mut Self {
        self.h2_builder.reset_stream_duration = Some(dur);
        self
    }
```

讲解：客户端 HTTP/2 Builder 文档：`max_send_buf_size` 默认 1MB、上限 u32::MAX；`max_pending_accept_reset_streams` 默认沿用 h2 crate（0.4 起为 20）；`max_local_error_reset_streams` 默认 1024；`reset_stream_duration` 决定本地重置流状态保留时长，默认由 h2 决定、当前约 1 秒，超时后再收到该流帧会导致连接级协议错误。

原文件 `src/server/conn/http2.rs` L128-152：
```
    /// Configures the maximum number of pending reset streams allowed before a GOAWAY will be sent.
    ///
    /// This will default to the default value set by the [`h2` crate](https://crates.io/crates/h2).
    /// As of v0.4.0, it is 20.
    ///
    /// See <https://github.com/hyperium/hyper/issues/2877> for more information.
    pub fn max_pending_accept_reset_streams(&mut self, max: impl Into<Option<usize>>) -> &mut Self {
        self.h2_builder.max_pending_accept_reset_streams = max.into();
        self
    }

    /// Configures the maximum number of local reset streams allowed before a GOAWAY will be sent.
    ///
    /// If not set, hyper will use a default, currently of 1024.
    ///
    /// If `None` is supplied, hyper will not apply any limit.
    /// This is not advised, as it can potentially expose servers to DOS vulnerabilities.
    ///
    /// See <https://rustsec.org/advisories/RUSTSEC-2024-0003.html> for more information.
    #[cfg(feature = "http2")]
    #[cfg_attr(docsrs, doc(cfg(feature = "http2")))]
    pub fn max_local_error_reset_streams(&mut self, max: impl Into<Option<usize>>) -> &mut Self {
        self.h2_builder.max_local_error_reset_streams = max.into();
        self
    }
```

讲解：服务端 Builder 文档：`max_pending_accept_reset_streams` 默认沿用 h2（0.4 起 20）；`max_local_error_reset_streams` 默认 1024，且警告传 None 会取消限制、可能暴露拒绝服务风险（引用 RUSTSEC-2024-0003）；这些限制会在本地重置流堆积到阈值时触发 GOAWAY。

原文件 `src/server/conn/http2.rs` L211-245：
```
    /// Sets the [`SETTINGS_MAX_CONCURRENT_STREAMS`][spec] option for HTTP2
    /// connections.
    ///
    /// Default is 200, but not part of the stability of hyper. It could change
    /// in a future release. You are encouraged to set your own limit.
    ///
    /// Passing `None` will remove any limit.
    ///
    /// [spec]: https://httpwg.org/specs/rfc9113.html#SETTINGS_MAX_CONCURRENT_STREAMS
    pub fn max_concurrent_streams(&mut self, max: impl Into<Option<u32>>) -> &mut Self {
        self.h2_builder.max_concurrent_streams = max.into();
        self
    }

    /// Sets an interval for HTTP2 Ping frames should be sent to keep a
    /// connection alive.
    ///
    /// Pass `None` to disable HTTP2 keep-alive.
    ///
    /// Default is currently disabled.
    pub fn keep_alive_interval(&mut self, interval: impl Into<Option<Duration>>) -> &mut Self {
        self.h2_builder.keep_alive_interval = interval.into();
        self
    }

    /// Sets a timeout for receiving an acknowledgement of the keep-alive ping.
    ///
    /// If the ping is not acknowledged within the timeout, the connection will
    /// be closed. Does nothing if `keep_alive_interval` is disabled.
    ///
    /// Default is 20 seconds.
    pub fn keep_alive_timeout(&mut self, timeout: Duration) -> &mut Self {
        self.h2_builder.keep_alive_timeout = timeout;
        self
    }
```

讲解：服务端 Builder 文档：`max_concurrent_streams` 默认 200 且明确不保证跨版本稳定，建议调用方显式设置；`keep_alive_interval` 默认禁用；`keep_alive_timeout` 默认 20 秒，只在对 ping 的 ACK 超时后关闭连接，且 interval 禁用时该项不起作用。

原文件 `src/server/conn/http2.rs` L247-305：
```
    /// Set the maximum write buffer size for each HTTP/2 stream.
    ///
    /// Default is currently ~400KB, but may change.
    ///
    /// # Panics
    ///
    /// The value must be no larger than `u32::MAX`.
    pub fn max_send_buf_size(&mut self, max: usize) -> &mut Self {
        assert!(max <= u32::MAX as usize);
        self.h2_builder.max_send_buffer_size = max;
        self
    }

    /// Enables the [extended CONNECT protocol].
    ///
    /// [extended CONNECT protocol]: https://datatracker.ietf.org/doc/html/rfc8441#section-4
    pub fn enable_connect_protocol(&mut self) -> &mut Self {
        self.h2_builder.enable_connect_protocol = true;
        self
    }

    /// Sets the header table size.
    ///
    /// This setting informs the peer of the maximum size of the header compression
    /// table used to encode header blocks, in octets. The encoder may select any value
    /// equal to or less than the header table size specified by the sender.
    ///
    /// The default value of crate `h2` is 4,096.
    pub fn header_table_size(&mut self, size: impl Into<Option<u32>>) -> &mut Self {
        self.h2_builder.header_table_size = size.into();
        self
    }

    /// Sets the max size of received header frames.
    ///
    /// Default is currently 16KB, but can change.
    pub fn max_header_list_size(&mut self, max: u32) -> &mut Self {
        self.h2_builder.max_header_list_size = max;
        self
    }

    /// Set the timer used in background tasks.
    pub fn timer<M>(&mut self, timer: M) -> &mut Self
    where
        M: Timer + Send + Sync + 'static,
    {
        self.timer = Time::Timer(Arc::new(timer));
        self
    }

    /// Set whether the `date` header should be included in HTTP responses.
    ///
    /// Note that including the `date` header is recommended by RFC 9110.
    ///
    /// Default is true.
    pub fn auto_date_header(&mut self, enabled: bool) -> &mut Self {
        self.h2_builder.date_header = enabled;
        self
    }
```

讲解：服务端 HTTP/2 Builder：`max_send_buf_size` 默认约 400KB 且不超过 u32::MAX；`enable_connect_protocol` 开启 RFC 8441 extended CONNECT；`max_header_list_size` 默认 16KB；`auto_date_header` 默认 true，为响应自动补 Date。

原文件 `tests/h1_ready_in_flight.rs` L1-13：
```
// Test: an HTTP/1 client connection must not report ready while a request is
// in flight on it.
//
// Re-granting `want` on every `Pending` poll from the dispatch channel can
// falsely mark the connection as ready while a request is already in flight
// (eg, during a concurrent send or when Tokio's coop budget runs out with
// a buffered request)
// Revoking readiness when the request is dequeued is too late, as the caller
// may have already seen `Ready` and will fail on send
//
// Deterministically trigger coop exhaustion and verify readiness state both
// before and after dequeuing the buffered request

```

讲解：该测试文件开头注释解释问题背景：如果 dispatch 通道每次返回 Pending 都重新授予 want，在请求仍在途、发生并发发送或 Tokio 合作式预算耗尽时，连接会被误报为 ready；等请求出队后再撤销已太晚。测试目标是确定性触发 coop 预算耗尽，并在出队前后验证 readiness。

原文件 `tests/h1_ready_in_flight.rs` L63-100：
```
#[tokio::test]
async fn h1_connection_is_not_ready_while_a_request_is_in_flight() {
    let (mut sender, mut conn) = http1::handshake(SilentIo).await.unwrap();

    // Idle, the connection finds its queue empty and signals it is ready.
    poll_fn(|cx| poll_conn(&mut conn, cx)).await;
    assert!(sender.is_ready());

    // Kept alive: dropping the response future cancels the request.
    let _response = sender.send_request(Request::new(Empty::new()));
    assert!(!sender.is_ready());

    // With the coop budget exhausted, polling the queue yields `Pending` even
    // though a request is buffered
    // Readiness must not be re-signaled here
    poll_fn(|cx| {
        while let Poll::Ready(restore) = tokio::task::coop::poll_proceed(cx) {
            restore.made_progress();
        }
        let _ = poll_conn(&mut conn, cx);
        assert!(
            sender.poll_ready(cx).is_pending(),
            "dispatcher should not report ready while a request is still buffered"
        );
        assert!(!sender.is_ready());
        Poll::Ready(())
    })
    .await;
    tokio::task::yield_now().await;

    // With a fresh budget it takes and writes the request, which then waits
    // for a response that never comes.
    poll_fn(|cx| poll_conn(&mut conn, cx)).await;
    assert!(
        !sender.is_ready(),
        "connection reports ready with a request in flight"
    );
}
```

讲解：测试用永不回包的 SilentIo 建立 HTTP/1 客户端连接：空闲时 `sender.is_ready()` 为真；发送请求后立刻为假；耗尽 Tokio coop 预算并 poll 连接后，`sender.poll_ready` 仍 Pending 且 `is_ready` 为假；恢复预算后 poll 连接把请求写出，但对端不回包，sender 仍不 ready。它固定了“在途请求期间不授予下一次准备就绪”的复用边界。

原文件 `tests/h1_flush_before_yield.rs` L1-17：
```
// Test: `poll_loop` must never yield leaving buffered bytes unflushed.
//
// `poll_loop`'s main path always calls `poll_flush` after `poll_write`. The
// "wants_write_again" re-check added a *second* `poll_write` whose `Pending`
// returned straight out of the loop, skipping that flush.
//
// That second write can buffer bytes before it pends. A response body that
// reaches end-of-stream between the two write polls has its end-of-message
// buffered by `end_body()`, and the write then pends on the *next* message
// (`poll_msg`). Returning there strands the terminating chunk in the write
// buffer: the wake-ups the connection then waits on are for reads, so nothing
// flushes it and the peer waits for a response that is already written but
// never sent.
//
// The body below drives exactly that interleaving deterministically: one data
// frame, then `Pending`, then end-of-stream on the very next poll, both of
// which happen inside a single `poll_loop` iteration.
```

讲解：该测试注释说明 poll_loop 不能留下未 flush 的缓冲字节：当 wants_write_again 触发第二次 poll_write 并在缓冲结尾数据后 Pending 时，旧实现直接返回跳过了 flush；body 在两次写轮询之间到 EOS 时，结尾块会滞留写缓冲，而对端等待永远收不到的响应。测试用确定性 body 在单次 poll_loop 内复现这一交错。

原文件 `tests/h1_flush_before_yield.rs` L36-62：
```
/// Yields one data frame, then pends once, then ends the stream.
///
/// The `Pending` deliberately arranges no wake-up: it stands in for a body
/// whose readiness changes between hyper's two write polls of the same
/// `poll_loop` iteration, which is what leaves the end of the message buffered
/// by the re-check write.
#[derive(Default)]
struct PendOnceThenEnd {
    polls: u8,
}

impl Body for PendOnceThenEnd {
    type Data = Bytes;
    type Error = Infallible;

    fn poll_frame(
        mut self: Pin<&mut Self>,
        _cx: &mut Context<'_>,
    ) -> Poll<Option<Result<Frame<Self::Data>, Self::Error>>> {
        self.polls += 1;
        match self.polls {
            1 => Poll::Ready(Some(Ok(Frame::data(Bytes::from_static(b"hello"))))),
            2 => Poll::Pending,
            _ => Poll::Ready(None),
        }
    }
}
```

讲解：自定义 body `PendOnceThenEnd` 第一次 poll 返回 “hello” 数据帧，第二次故意返回 Pending（且不安排 wake-up），第三次返回 None 表示流结束；它模拟 body 就绪状态恰好在同一轮 poll_loop 的两次写轮询之间变化，从而迫使结尾由第二次写轮询缓冲。

原文件 `tests/h1_flush_before_yield.rs` L64-118：
```
#[tokio::test]
async fn h1_server_flushes_end_of_body_buffered_by_write_recheck() {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();

    tokio::spawn(async move {
        let (socket, _) = listener.accept().await.unwrap();
        let service = service_fn(|_req| async {
            Ok::<_, Infallible>(Response::new(PendOnceThenEnd::default()))
        });
        let _ = http1::Builder::new()
            .serve_connection(TokioIo::new(socket), service)
            .await;
    });

    let mut client = TcpStream::connect(addr).await.unwrap();
    client
        .write_all(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        .await
        .unwrap();

    // The whole response must arrive, terminating chunk included. Before the
    // fix the body's chunk arrives but `0\r\n\r\n` never does, so this read
    // waits forever.
    let mut received = Vec::new();
    let read = timeout(Duration::from_secs(5), async {
        let mut buf = [0u8; 256];
        loop {
            let n = client.read(&mut buf).await.unwrap();
            if n == 0 {
                break;
            }
            received.extend_from_slice(&buf[..n]);
            if received.ends_with(b"\r\n0\r\n\r\n") {
                break;
            }
        }
    })
    .await;

    assert!(
        read.is_ok(),
        "response never completed; got {:?}",
        String::from_utf8_lossy(&received)
    );
    let received = String::from_utf8_lossy(&received);
    assert!(
        received.ends_with("\r\n0\r\n\r\n"),
        "missing terminating chunk; got {received:?}"
    );
    assert!(
        received.contains("hello"),
        "missing body content; got {received:?}"
    );
}
```

讲解：测试起本地监听与 HTTP/1 服务，响应 body 为该自定义流；客户端手工写入 GET 请求并读取响应，要求在超时内收到以 `\r\n0\r\n\r\n` 结尾的完整 chunked 响应且包含 hello。它把 poll_loop 第二次写后补 flush 的行为固定为端到端文本断言；本专题只做静态阅读，没有运行该测试。

原文件 `tests/h1_shutdown_while_buffered.rs` L1-13：
```
// Test: Ensures poll_shutdown() is never called with buffered data
//
// Reproduces rare timing bug where HTTP/1.1 server calls shutdown() on a socket while response
// data is still buffered (not flushed), leading to data loss.
//
// Scenario:
// 1. Request fully received and read.
// 2. Server computes a "large" response with Full::new()
// 3. Socket accepts only a chunk of response and then pends
// 3. Flush returns Pending (remaining data still buffered), result ignored
// 4. self.conn.wants_read_again() is false and poll_loop returns Ready
// 5. BUG: poll_shutdown called despite body remaining and buffered body is lost
// 6. FIX: Ideally never try to shutdown without body being flushed completely.
```

讲解：该测试注释描述关闭竞态：服务端算出较大响应，底层 socket 只接受一部分后 Pending，flush 仍 Pending 但结果被忽略，随后 poll_loop 返回 Ready，旧实现可能在响应数据仍有缓冲时调用 shutdown 造成数据丢失；修复目标是不在缓冲未清空时 shutdown。

原文件 `tests/h1_shutdown_while_buffered.rs` L34-50：
```
#[derive(Debug, Default)]
struct PendingStreamStatistics {
    bytes_written: usize,
    total_attempted: usize,
    shutdown_called_with_buffered: bool,
    buffered_at_shutdown: usize,
}

// Simple struct that simply does one write and then pends perpetually
struct PendingStream {
    inner: TcpStream,
    // Keep track of how many times we entered poll_write so as to be able to write only the first
    // time out
    write_count: usize,
    // Only write this chunk size out of full buffer
    write_chunk_size: usize,
    stats: Arc<Mutex<PendingStreamStatistics>>,
```

讲解：`PendingStreamStatistics` 记录已写字节、尝试总字节、shutdown 是否在仍有缓冲时被调用以及当时缓冲量；`PendingStream` 包装 TcpStream，限制写操作先只写出 `write_chunk_size` 字节之后永久 Pending，用来控制大响应只被部分写出。

原文件 `tests/h1_shutdown_while_buffered.rs` L142-205：
```
#[tokio::test]
async fn test_no_premature_shutdown_while_buffered() {
    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let addr = listener.local_addr().unwrap();
    let stats = Arc::new(Mutex::new(PendingStreamStatistics::default()));

    let stats_clone = stats.clone();
    let server = tokio::spawn(async move {
        let (stream, _) = listener.accept().await.unwrap();
        let pending_stream = PendingStream::new(stream, 212_992, stats_clone);
        let io = TokioIo::new(pending_stream);

        let service = service_fn(|_req: Request<Incoming>| async move {
            // Larger Full response than write_chunk_size
            let body = Full::new(Bytes::from(vec![b'X'; 500_000]));
            Ok::<_, hyper::Error>(Response::new(body))
        });

        hyper::server::conn::http1::Builder::new()
            .serve_connection(io, service)
            .await
    });

    // Wait for server to be ready
    sleep(Duration::from_millis(50)).await;

    // Client sends request
    tokio::spawn(async move {
        let mut stream = TcpStream::connect(addr).await.unwrap();

        use tokio::io::AsyncWriteExt;

        stream
            .write_all(
                b"POST / HTTP/1.1\r\n\
            Host: localhost\r\n\
            Transfer-Encoding: chunked\r\n\
            \r\n",
            )
            .await
            .unwrap();

        stream.write_all(b"A\r\nHello World\r\n").await.unwrap();
        stream.write_all(b"0\r\n\r\n").await.unwrap();
        stream.flush().await.unwrap();

        // keep connection open
        sleep(Duration::from_secs(2)).await;
    });

    // Wait for completion
    let result = timeout(Duration::from_millis(900), server).await;

    let stats = stats.lock().unwrap();

    assert!(
        !stats.shutdown_called_with_buffered,
        "shutdown() called with {} bytes still buffered (wrote {} of {} bytes)",
        stats.buffered_at_shutdown, stats.bytes_written, stats.total_attempted
    );
    if let Ok(Ok(conn_result)) = result {
        conn_result.ok();
    }
}
```

讲解：测试构造 500,000 字节响应并让 PendingStream 每次只写 212,992 字节后 Pending；客户端发送 chunked POST 并保持连接；服务端任务在 900ms 超时内应结束，断言统计中的 `shutdown_called_with_buffered` 为 false。验证的是调度器在缓冲未 flush 前不会走 shutdown 收尾。

原文件 `examples/upgrades.rs` L45-80：
```
/// Our server HTTP handler to initiate HTTP upgrades.
async fn server_upgrade(mut req: Request<hyper::body::Incoming>) -> Result<Response<Empty<Bytes>>> {
    let mut res = Response::new(Empty::new());

    // Send a 400 to any request that doesn't have
    // an `Upgrade` header.
    if !req.headers().contains_key(UPGRADE) {
        *res.status_mut() = StatusCode::BAD_REQUEST;
        return Ok(res);
    }

    // Setup a future that will eventually receive the upgraded
    // connection and talk a new protocol, and spawn the future
    // into the runtime.
    //
    // Note: This can't possibly be fulfilled until the 101 response
    // is returned below, so it's better to spawn this future instead
    // waiting for it to complete to then return a response.
    tokio::task::spawn(async move {
        match hyper::upgrade::on(&mut req).await {
            Ok(upgraded) => {
                if let Err(e) = server_upgraded_io(upgraded).await {
                    eprintln!("server foobar io error: {}", e)
                };
            }
            Err(e) => eprintln!("upgrade error: {}", e),
        }
    });

    // Now return a 101 Response saying we agree to the upgrade to some
    // made-up 'foobar' protocol.
    *res.status_mut() = StatusCode::SWITCHING_PROTOCOLS;
    res.headers_mut()
        .insert(UPGRADE, HeaderValue::from_static("foobar"));
    Ok(res)
}
```

讲解：示例的服务端升级处理：先检查请求是否带 Upgrade 头，否则返回 400；随后把等待 `hyper::upgrade::on(&mut req)` 的异步任务 spawn 出去，因为该 future 只有等 101 响应真正写出后才会 fulfill；最后把响应设为 101 并写入 `Upgrade: foobar`。这里调用方负责所有升级前置条件以及方法与状态码的选择。

原文件 `examples/upgrades.rs` L97-132：
```
/// Our client HTTP handler to initiate HTTP upgrades.
async fn client_upgrade_request(addr: SocketAddr) -> Result<()> {
    let req = Request::builder()
        .uri(format!("http://{}/", addr))
        .header(UPGRADE, "foobar")
        .body(Empty::<Bytes>::new())
        .expect("uri/header parse won't error");

    let stream = TcpStream::connect(addr).await?;
    let io = TokioIo::new(stream);
    let (mut sender, conn) = hyper::client::conn::http1::handshake(io).await?;

    tokio::task::spawn(async move {
        // Don't forget to enable upgrades on the connection.
        if let Err(err) = conn.with_upgrades().await {
            println!("Connection failed: {:?}", err);
        }
    });

    let res = sender.send_request(req).await?;

    if res.status() != StatusCode::SWITCHING_PROTOCOLS {
        panic!("Our server didn't upgrade: {}", res.status());
    }

    match hyper::upgrade::on(res).await {
        Ok(upgraded) => {
            if let Err(e) = client_upgraded_io(upgraded).await {
                eprintln!("client foobar io error: {}", e)
            };
        }
        Err(e) => eprintln!("upgrade error: {}", e),
    }

    Ok(())
}
```

讲解：示例客户端构造带 `Upgrade: foobar` 的请求与 HTTP/1 handshake，必须用 `conn.with_upgrades()` 驱动连接，否则低层 Connection 收到升级结果时会以 ManualUpgrade 错误结束；收到 101 后对响应调用 `hyper::upgrade::on(res).await` 取得 Upgraded，再作为普通异步 IO 读写新协议数据。

原文件 `LICENSE` L1-19：
```
Copyright (c) 2014-2026 Sean McArthur

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```

讲解：根目录 LICENSE 为 MIT 许可全文：Copyright (c) 2014-2026 Sean McArthur；授予复制、修改、合并、发布、分发、再许可和销售等权利，条件是在所有副本中保留版权与许可声明；软件按“AS IS”提供，不含任何明示或默示担保。归档保持原文，未改动字符。

原文件 `Cargo.toml` L1-42：
```
[package]
name = "hyper"
version = "1.13.1"
description = "A protective and efficient HTTP library for all."
readme = "README.md"
homepage = "https://hyper.rs"
documentation = "https://docs.rs/hyper"
repository = "https://github.com/hyperium/hyper"
license = "MIT"
authors = ["Sean McArthur <sean@seanmonstar.com>"]
keywords = ["http", "hyper", "hyperium"]
categories = ["network-programming", "web-programming::http-client", "web-programming::http-server"]
edition = "2021"
rust-version = "1.63" # keep in sync with MSRV.md dev doc

include = [
  "Cargo.toml",
  "LICENSE",
  "src/**/*",
]

[dependencies]
bytes = "1.2"
http = "1"
http-body = "1"
tokio = { version = "1", features = ["sync"] }

# Optional

atomic-waker = { version = "1.1.2", optional = true }
futures-channel = { version = "0.3", optional = true }
futures-core = { version = "0.3.31", optional = true }
futures-util = { version = "0.3", default-features = false, features = ["alloc"], optional = true }
h2 = { version = "0.4.16", optional = true }
http-body-util = { version = "0.1", optional = true }
httparse = { version = "1.9", optional = true }
httpdate = { version = "1.0", optional = true }
itoa = { version = "1", optional = true }
pin-project-lite = { version = "0.2.4", optional = true }
smallvec = { version = "1.12", features = ["const_generics", "const_new"], optional = true }
tracing = { version = "0.1", default-features = false, features = ["std"], optional = true }
want = { version = "0.3.2", optional = true }
```

讲解：Cargo.toml 固定包名 hyper、版本 1.13.1、MIT 许可、edition 2021、rust-version 1.63；核心依赖只有 bytes 1.2、http 1、http-body 1、tokio 1（仅 sync 特性）；可选依赖包含 h2 0.4.16、httparse 1.9、atomic-waker、futures 系列、httpdate、itoa、pin-project-lite、smallvec、tracing、want 等。这解释了 HTTP/1 与 HTTP/2 功能可分别裁剪的原因。

原文件 `Cargo.toml` L71-100：
```
[features]
# Nothing by default
default = []

# Easily turn it all on
full = [
    "client",
    "http1",
    "http2",
    "server",
]

# HTTP versions
http1 = ["dep:atomic-waker", "dep:futures-core", "dep:httparse", "dep:itoa"]
http2 = ["dep:atomic-waker", "dep:futures-channel", "dep:futures-core", "dep:h2"]

# Client/Server
client = ["dep:want", "dep:pin-project-lite", "dep:smallvec"]
server = ["dep:httpdate", "dep:pin-project-lite", "dep:smallvec"]

# C-API support (currently unstable (no semver))
ffi = ["dep:http-body-util", "dep:futures-util"]
capi = []

# Utilize tracing (currently unstable)
tracing = ["dep:tracing"]

# internal features used in CI
__deny_warnings = []
nightly = []
```

讲解：features 表默认 `default = []`，`full` 组合 client、http1、http2、server；http1 激活 httparse、itoa、atomic-waker、futures-core，http2 激活 h2、futures-channel 等；client 依赖 want、pin-project-lite、smallvec，server 依赖 httpdate、pin-project-lite、smallvec；ffi、capi、tracing 以及内部测试特性单独列出，显示各协议与角色的条件编译边界。

原文件 `README.md` L1-44：
```
# [hyper](https://hyper.rs)

[![crates.io](https://img.shields.io/crates/v/hyper.svg)](https://crates.io/crates/hyper)
[![Released API docs](https://docs.rs/hyper/badge.svg)](https://docs.rs/hyper)
[![MIT licensed](https://img.shields.io/badge/license-MIT-blue.svg)](./LICENSE)
[![CI](https://github.com/hyperium/hyper/workflows/CI/badge.svg)](https://github.com/hyperium/hyper/actions?query=workflow%3ACI)
[![Discord chat][discord-badge]][discord-url]

A protective and efficient HTTP library for all.

- HTTP/1 and HTTP/2
- Asynchronous design
- Leading in performance
- Tested and **correct**
- Extensive production use
- Client and Server APIs

**Get started** by looking over the [guides](https://hyper.rs/guides/1/).

## "Low-level"

hyper is a relatively low-level library, meant to be a building block for
libraries and applications.

If you are looking for a convenient HTTP client, then you may wish to consider
[reqwest](https://github.com/seanmonstar/reqwest).

If you are not sure what HTTP server to choose, then you may want to consider
[axum](https://github.com/tokio-rs/axum) or
[warp](https://github.com/seanmonstar/warp), the latter taking a more functional
approach. Both are built on top of this library.

## Contributing

To get involved, take a look at [CONTRIBUTING](CONTRIBUTING.md).

If you prefer chatting, there is an active community in the [Discord server][discord-url].

## License

hyper is provided under the MIT license. See [LICENSE](LICENSE).

[discord-badge]: https://img.shields.io/discord/500028886025895936.svg?logo=discord
[discord-url]: https://discord.gg/kkwpueZ
```

讲解：README 把 Hyper 定位为 “protective and efficient” 的低层 HTTP 库、库与应用的构建块，支持 HTTP/1 和 HTTP/2、异步设计、客户端与服务端 API；便捷客户端推荐 reqwest，服务端框架推荐 axum 或 warp；末尾声明 MIT 许可并指向 LICENSE。

原文件 `SECURITY.md` L1-13：
```
# Security Policy

hyper (and related projects in hyperium) take security seriously, and greatly appreciate responsible disclosure.

## Report a security issue

To report a security issue in hyper, or another crate in the hyperium organization, please [report a new draft GitHub Security Advisory](https://github.com/hyperium/hyper/security/advisories/new).

We will discuss it privately with you. hyper maintainers will determine the impact and release details. Participation in security issue coordination is at the discretion of hyper maintainers.

## Transparency

We are committed to transparency in the security issue disclosure process. Advisories will be disclosed publicly once a patch is released, and if appropriate, added to the RustSec advisory database.
```

讲解：SECURITY.md 说明漏洞报告入口为新建 GitHub Security Advisory，维护者会私下讨论影响与发布细节；披露策略是在补丁发布后公开 advisory，并在适当时同步到 RustSec 数据库。这是安全反馈渠道的文本证据，不包含运行时逻辑。
