# 拆解注释 05：库入口、测试文本与 CLI/服务端边界

本篇围绕 nghttp2 `v1.72.0` 的公共头文件默认值与错误码、提交接口与选项位、头字段校验辅助、帧/HPACK/会话测试文本，以及 `inflatehd`、`deflatehd`、`h2load`、`HttpServer` 配置与 HPACK 教程，节选 27 处上游源码与文档并逐段说明。所有行号均对应固定提交 `f3ba7e87e1c7fa901030199c88bb519ce8f56151`（标签 `v1.72.0`，提交日期 2026-12-21）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 nghttp2 及其依赖，未运行任何测试、CLI 或服务端，结论未执行、未实测。

## 一、公共 API 默认值、错误码与 HTTP/2 语义枚举

### 1. 窗口、动态表、客户端魔数与默认 SETTINGS 条目上限

原文件 `lib/includes/nghttp2/nghttp2.h` L231-266：
```c
#define NGHTTP2_INITIAL_WINDOW_SIZE ((1 << 16) - 1)
/**
 * @macro
 *
 * The initial window size for connection level flow control.
 */
#define NGHTTP2_INITIAL_CONNECTION_WINDOW_SIZE ((1 << 16) - 1)

/**
 * @macro
 *
 * The default header table size.
 */
#define NGHTTP2_DEFAULT_HEADER_TABLE_SIZE (1 << 12)

/**
 * @macro
 *
 * The client magic string, which is the first 24 bytes byte string of
 * client connection preface.
 */
#define NGHTTP2_CLIENT_MAGIC "PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"

/**
 * @macro
 *
 * The length of :macro:`NGHTTP2_CLIENT_MAGIC`.
 */
#define NGHTTP2_CLIENT_MAGIC_LEN 24

/**
 * @macro
 *
 * The default max number of settings per SETTINGS frame
 */
#define NGHTTP2_DEFAULT_MAX_SETTINGS 32
```

公共头文件给出库的默认常量：`NGHTTP2_INITIAL_WINDOW_SIZE` 与 `NGHTTP2_INITIAL_CONNECTION_WINDOW_SIZE` 均为 `(1 << 16) - 1` 即 65,535，对应 HTTP/2 协议默认的流窗口与连接窗口；`NGHTTP2_DEFAULT_HEADER_TABLE_SIZE` 为 `1 << 12` 即 4,096 字节，对应 HPACK 动态表默认上限。`NGHTTP2_CLIENT_MAGIC` 是 24 字节的客户端连接前言魔数（以 `PRI` 开头、中间含 `SM`，夹带 CRLF 序列），`NGHTTP2_CLIENT_MAGIC_LEN` 固定为 24，服务端首次读取时据此逐字节比对。`NGHTTP2_DEFAULT_MAX_SETTINGS` 为 32，表示单个 SETTINGS 帧默认最多接受的条目数，在会话层与接收状态机中作为默认上限使用；上述常量是观测配置字段与异常阈值的直接依据。

### 2. HTTP/2 错误码枚举

原文件 `lib/includes/nghttp2/nghttp2.h` L777-834：
```c
typedef enum {
  /**
   * No errors.
   */
  NGHTTP2_NO_ERROR = 0x00,
  /**
   * PROTOCOL_ERROR
   */
  NGHTTP2_PROTOCOL_ERROR = 0x01,
  /**
   * INTERNAL_ERROR
   */
  NGHTTP2_INTERNAL_ERROR = 0x02,
  /**
   * FLOW_CONTROL_ERROR
   */
  NGHTTP2_FLOW_CONTROL_ERROR = 0x03,
  /**
   * SETTINGS_TIMEOUT
   */
  NGHTTP2_SETTINGS_TIMEOUT = 0x04,
  /**
   * STREAM_CLOSED
   */
  NGHTTP2_STREAM_CLOSED = 0x05,
  /**
   * FRAME_SIZE_ERROR
   */
  NGHTTP2_FRAME_SIZE_ERROR = 0x06,
  /**
   * REFUSED_STREAM
   */
  NGHTTP2_REFUSED_STREAM = 0x07,
  /**
   * CANCEL
   */
  NGHTTP2_CANCEL = 0x08,
  /**
   * COMPRESSION_ERROR
   */
  NGHTTP2_COMPRESSION_ERROR = 0x09,
  /**
   * CONNECT_ERROR
   */
  NGHTTP2_CONNECT_ERROR = 0x0A,
  /**
   * ENHANCE_YOUR_CALM
   */
  NGHTTP2_ENHANCE_YOUR_CALM = 0x0B,
  /**
   * INADEQUATE_SECURITY
   */
  NGHTTP2_INADEQUATE_SECURITY = 0x0C,
  /**
   * HTTP_1_1_REQUIRED
   */
  NGHTTP2_HTTP_1_1_REQUIRED = 0x0D
} nghttp2_error_code;
```

`nghttp2_error_code` 列举 RFC 9113 定义的 14 个错误码编号：`NO_ERROR` 0x00、`PROTOCOL_ERROR` 0x01、`INTERNAL_ERROR` 0x02、`FLOW_CONTROL_ERROR` 0x03、`SETTINGS_TIMEOUT` 0x04、`STREAM_CLOSED` 0x05、`FRAME_SIZE_ERROR` 0x06、`REFUSED_STREAM` 0x07、`CANCEL` 0x08、`COMPRESSION_ERROR` 0x09、`CONNECT_ERROR` 0x0A、`ENHANCE_YOUR_CALM` 0x0B、`INADEQUATE_SECURITY` 0x0C、`HTTP_1_1_REQUIRED` 0x0D。头文件只定义编号；会话层在 `error_map` 等位置把它们映射为 RST_STREAM 的流级错误或 GOAWAY 的连接级错误，观测时需注意同一底层失败在不同帧上下文可能映射为不同错误码与作用域。

### 3. `nghttp2_session_mem_recv2` 的契约与错误返回

原文件 `lib/includes/nghttp2/nghttp2.h` L3707-3746：
```c
/**
 * @function
 *
 * Processes data |in| as an input from the remote endpoint.  The
 * |inlen| indicates the number of bytes to receive in the |in|.
 *
 * This function behaves like `nghttp2_session_recv()` except that it
 * does not use :type:`nghttp2_recv_callback` to receive data; the
 * |in| is the only data for the invocation of this function.  If all
 * bytes are processed, this function returns.  The other callbacks
 * are called in the same way as they are in `nghttp2_session_recv()`.
 *
 * In the current implementation, this function always tries to
 * processes |inlen| bytes of input data unless either an error occurs or
 * :enum:`nghttp2_error.NGHTTP2_ERR_PAUSE` is returned from
 * :type:`nghttp2_on_header_callback` or
 * :type:`nghttp2_on_data_chunk_recv_callback`.  If
 * :enum:`nghttp2_error.NGHTTP2_ERR_PAUSE` is used, the return value
 * includes the number of bytes which was used to produce the data or
 * frame for the callback.
 *
 * This function returns the number of processed bytes, or one of the
 * following negative error codes:
 *
 * :enum:`nghttp2_error.NGHTTP2_ERR_NOMEM`
 *     Out of memory.
 * :enum:`nghttp2_error.NGHTTP2_ERR_CALLBACK_FAILURE`
 *     The callback function failed.
 * :enum:`nghttp2_error.NGHTTP2_ERR_BAD_CLIENT_MAGIC`
 *     Invalid client magic was detected.  This error only returns
 *     when |session| was configured as server and
 *     `nghttp2_option_set_no_recv_client_magic()` is not used with
 *     nonzero value.
 * :enum:`nghttp2_error.NGHTTP2_ERR_FLOODED`
 *     Flooding was detected in this HTTP/2 session, and it must be
 *     closed.  This is most likely caused by misbehaviour of peer.
 */
NGHTTP2_EXTERN nghttp2_ssize nghttp2_session_mem_recv2(nghttp2_session *session,
                                                       const uint8_t *in,
                                                       size_t inlen);
```

这段文档定义了内存输入接口的行为：`in`/`inlen` 是远端数据的唯一来源，不经 `nghttp2_recv_callback` 拉取；其他回调调用方式与 `nghttp2_session_recv()` 相同。实现会尽量处理完 `inlen` 字节，除非发生错误或 `on_header_callback`、`on_data_chunk_recv_callback` 返回 `NGHTTP2_ERR_PAUSE`；使用 PAUSE 时返回值包含为产生该次回调数据而消耗的字节数。正常返回已处理字节数，负值返回包括 `NGHTTP2_ERR_NOMEM`、`NGHTTP2_ERR_CALLBACK_FAILURE`、`NGHTTP2_ERR_BAD_CLIENT_MAGIC`（仅服务端且未启用 `nghttp2_option_set_no_recv_client_magic()` 时）以及 `NGHTTP2_ERR_FLOODED`（检测到泛洪，调用方必须关闭会话）。返回值与负错误码是库调用方最直接的观测面。

### 4. HPACK 解码器输出标志

原文件 `lib/includes/nghttp2/nghttp2.h` L6391-6404：
```c
typedef enum {
  /**
   * No flag set.
   */
  NGHTTP2_HD_INFLATE_NONE = 0,
  /**
   * Indicates all headers were inflated.
   */
  NGHTTP2_HD_INFLATE_FINAL = 0x01,
  /**
   * Indicates a header was emitted.
   */
  NGHTTP2_HD_INFLATE_EMIT = 0x02
} nghttp2_hd_inflate_flag;
```

`nghttp2_hd_inflate_flag` 定义三个位：`NGHTTP2_HD_INFLATE_NONE` 为 0，`NGHTTP2_HD_INFLATE_FINAL` 为 0x01（表示所有报头已解压完毕），`NGHTTP2_HD_INFLATE_EMIT` 为 0x02（表示本次调用产出了一个报头字段）。这两个标志按位或组合输出，是 `nghttp2_hd_inflate_hd3()` 调用方循环推进、收集报头并判断何时 `end_headers` 的状态依据；本组解读中 `inflatehd.cc` 与教程均围绕这两个标志组织循环。

### 5. 流协议状态枚举与 `nghttp2_stream_get_state`

原文件 `lib/includes/nghttp2/nghttp2.h` L6763-6802：
```c
typedef enum {
  /**
   * idle state.
   */
  NGHTTP2_STREAM_STATE_IDLE = 1,
  /**
   * open state.
   */
  NGHTTP2_STREAM_STATE_OPEN,
  /**
   * reserved (local) state.
   */
  NGHTTP2_STREAM_STATE_RESERVED_LOCAL,
  /**
   * reserved (remote) state.
   */
  NGHTTP2_STREAM_STATE_RESERVED_REMOTE,
  /**
   * half closed (local) state.
   */
  NGHTTP2_STREAM_STATE_HALF_CLOSED_LOCAL,
  /**
   * half closed (remote) state.
   */
  NGHTTP2_STREAM_STATE_HALF_CLOSED_REMOTE,
  /**
   * closed state.
   */
  NGHTTP2_STREAM_STATE_CLOSED
} nghttp2_stream_proto_state;

/**
 * @function
 *
 * Returns state of |stream|.  The root stream retrieved by
 * `nghttp2_session_get_root_stream()` will have stream state
 * :enum:`nghttp2_stream_proto_state.NGHTTP2_STREAM_STATE_IDLE`.
 */
NGHTTP2_EXTERN nghttp2_stream_proto_state
nghttp2_stream_get_state(nghttp2_stream *stream);
```

`nghttp2_stream_proto_state` 给出 RFC 9113 的流状态集合：`IDLE` 为 1、`OPEN`、`RESERVED_LOCAL`、`RESERVED_REMOTE`、`HALF_CLOSED_LOCAL`、`HALF_CLOSED_REMOTE`、`CLOSED`。`nghttp2_stream_get_state()` 返回指定流的状态，文档特别说明根流（由 `nghttp2_session_get_root_stream()` 取得）处于 `IDLE`。该枚举把内部分支状态（含关闭后保留记录与只向内部维护的发送/接收关闭标志）归并成协议公开状态，是应用层诊断流生命周期的可观测接口。

## 二、提交接口、选项位与头字段校验辅助

### 6. `nghttp2_submit_settings` 与 `nghttp2_submit_push_promise`

原文件 `lib/nghttp2_submit.c` L217-286：
```c
int nghttp2_submit_settings(nghttp2_session *session, uint8_t flags,
                            const nghttp2_settings_entry *iv, size_t niv) {
  (void)flags;
  return nghttp2_session_add_settings(session, NGHTTP2_FLAG_NONE, iv, niv);
}

int32_t nghttp2_submit_push_promise(nghttp2_session *session, uint8_t flags,
                                    int32_t stream_id, const nghttp2_nv *nva,
                                    size_t nvlen,
                                    void *promised_stream_user_data) {
  nghttp2_outbound_item *item;
  nghttp2_frame *frame;
  nghttp2_nv *nva_copy;
  uint8_t flags_copy;
  int32_t promised_stream_id;
  int rv;
  nghttp2_mem *mem;
  (void)flags;

  mem = &session->mem;

  if (stream_id <= 0 || nghttp2_session_is_my_stream_id(session, stream_id)) {
    return NGHTTP2_ERR_INVALID_ARGUMENT;
  }

  if (!session->server) {
    return NGHTTP2_ERR_PROTO;
  }

  /* All 32bit signed stream IDs are spent. */
  if (session->next_stream_id > INT32_MAX) {
    return NGHTTP2_ERR_STREAM_ID_NOT_AVAILABLE;
  }

  item = nghttp2_mem_malloc(mem, sizeof(nghttp2_outbound_item));
  if (item == NULL) {
    return NGHTTP2_ERR_NOMEM;
  }

  nghttp2_outbound_item_init(item);

  item->aux_data.headers.stream_user_data = promised_stream_user_data;

  frame = &item->frame;

  rv = nghttp2_nv_array_copy(&nva_copy, nva, nvlen, mem);
  if (rv < 0) {
    nghttp2_mem_free(mem, item);
    return rv;
  }

  flags_copy = NGHTTP2_FLAG_END_HEADERS;

  promised_stream_id = (int32_t)session->next_stream_id;
  session->next_stream_id += 2;

  nghttp2_frame_push_promise_init(&frame->push_promise, flags_copy, stream_id,
                                  promised_stream_id, nva_copy, nvlen);

  rv = nghttp2_session_add_item(session, item);

  if (rv != 0) {
    nghttp2_frame_push_promise_free(&frame->push_promise, mem);
    nghttp2_mem_free(mem, item);

    return rv;
  }

  return promised_stream_id;
}
```

`nghttp2_submit_settings` 直接忽略调用方传入的 `flags`（`(void)flags;`），以 `NGHTTP2_FLAG_NONE` 把条目加入会话队列，说明库不允许应用自行设置 SETTINGS 的 ACK 位。`nghttp2_submit_push_promise` 首先要求 `stream_id > 0` 且不是本端发起的流 ID，否则返回 `NGHTTP2_ERR_INVALID_ARGUMENT`；非服务端调用返回 `NGHTTP2_ERR_PROTO`；`next_stream_id > INT32_MAX` 时返回 `NGHTTP2_ERR_STREAM_ID_NOT_AVAILABLE`。随后复制 nva、固定只置 `NGHTTP2_FLAG_END_HEADERS`，承诺流 ID 取 `next_stream_id` 并将 `next_stream_id` 加 2，最后 `nghttp2_session_add_item` 入队，失败时释放 nva 与条目；成功则返回承诺流 ID。

### 7. `nghttp2_submit_window_update` 的正负增量处理

原文件 `lib/nghttp2_submit.c` L288-364：
```c
int nghttp2_submit_window_update(nghttp2_session *session, uint8_t flags,
                                 int32_t stream_id,
                                 int32_t window_size_increment) {
  int rv;
  nghttp2_stream *stream = 0;
  int increase;
  int32_t recv_size;
  (void)flags;

  if (window_size_increment == 0) {
    return 0;
  }

  increase = window_size_increment > 0;

  if (stream_id == 0) {
    recv_size = session->recv_window_size;

    rv = nghttp2_adjust_local_window_size(
      &session->local_window_size, &session->recv_window_size,
      &session->recv_reduction, &window_size_increment);
    if (rv != 0) {
      return rv;
    }
  } else {
    stream = nghttp2_session_get_stream(session, stream_id);
    if (!stream) {
      return 0;
    }

    recv_size = stream->recv_window_size;

    rv = nghttp2_adjust_local_window_size(
      &stream->local_window_size, &stream->recv_window_size,
      &stream->recv_reduction, &window_size_increment);
    if (rv != 0) {
      return rv;
    }
  }

  if (window_size_increment > 0) {
    /* Only the received bytes which this WINDOW_UPDATE returns to the
       remote peer are deducted from consumed_size.  The rest of the
       increment enlarges the local window, and must not be deducted.
       consumed_size may include the bytes which paid for the earlier
       window size reduction.  That reduction has just been moved back
       to recv_window_size, and those consumed bytes are needed to
       return it to the remote peer. */
    recv_size =
      nghttp2_min_int32(nghttp2_max_int32(0, recv_size), window_size_increment);

    if (stream_id == 0) {
      session->consumed_size =
        nghttp2_max_int32(0, session->consumed_size - recv_size);
    } else {
      stream->consumed_size =
        nghttp2_max_int32(0, stream->consumed_size - recv_size);
    }

    return nghttp2_session_add_window_update(session, 0, stream_id,
                                             window_size_increment);
  }

  if (!increase) {
    return 0;
  }

  /* The whole increment was paid by the earlier window size
     reduction and is now accounted in recv_window_size.  Submit
     WINDOW_UPDATE if necessary, otherwise if the remote endpoint has
     exhausted its window, it cannot send any more data and stalls. */
  if (stream_id == 0) {
    return nghttp2_session_update_recv_connection_window_size(session, 0);
  }

  return nghttp2_session_update_recv_stream_window_size(session, stream, 0, 1);
}
```

`window_size_increment == 0` 直接返回 0；`increase` 在调整前按原增量的正负记录。流 ID 为 0 时操作连接级 `local_window_size`/`recv_window_size`/`recv_reduction`，否则先取流对象，流不存在也返回 0。核心调用 `nghttp2_adjust_local_window_size` 会把负增量先抵扣已接收但未消耗的窗口。调整后若增量变为正数，按 `min(max(0, recv_size), window_size_increment)` 扣减 `consumed_size`，再排队 WINDOW_UPDATE；若增量不为正且原本不是增加，静默返回 0；若原增量为正但被历史缩减全部吸收（调整后不再为正），则改走连接或流的接收窗口更新函数，必要时自动补发 WINDOW_UPDATE。这段分支是理解“增大本地窗口”与“退还接收窗口”两类 WINDOW_UPDATE 观测差异的关键。

### 8. `nghttp2_option` 选项位掩码

原文件 `lib/nghttp2_option.h` L45-76：
```c
#define NGHTTP2_OPT_NO_AUTO_WINDOW_UPDATE 0x01U
/**
 * This option sets the SETTINGS_MAX_CONCURRENT_STREAMS value of
 * remote endpoint as if it is received in SETTINGS frame. Without
 * specifying this option, before the local endpoint receives
 * SETTINGS_MAX_CONCURRENT_STREAMS in SETTINGS frame from remote
 * endpoint, SETTINGS_MAX_CONCURRENT_STREAMS is unlimited. This may
 * cause problem if local endpoint submits lots of requests initially
 * and sending them at once to the remote peer may lead to the
 * rejection of some requests. Specifying this option to the sensible
 * value, say 100, may avoid this kind of issue. This value will be
 * overwritten if the local endpoint receives
 * SETTINGS_MAX_CONCURRENT_STREAMS from the remote endpoint.
 */
#define NGHTTP2_OPT_PEER_MAX_CONCURRENT_STREAMS 0x02U
#define NGHTTP2_OPT_NO_RECV_CLIENT_MAGIC 0x04U
#define NGHTTP2_OPT_NO_HTTP_MESSAGING 0x08U
#define NGHTTP2_OPT_MAX_RESERVED_REMOTE_STREAMS 0x10U
#define NGHTTP2_OPT_USER_RECV_EXT_TYPES 0x20U
#define NGHTTP2_OPT_NO_AUTO_PING_ACK 0x40U
#define NGHTTP2_OPT_BUILTIN_RECV_EXT_TYPES 0x80U
#define NGHTTP2_OPT_MAX_SEND_HEADER_BLOCK_LENGTH 0x0100U
#define NGHTTP2_OPT_MAX_DEFLATE_DYNAMIC_TABLE_SIZE 0x0200U
#define NGHTTP2_OPT_NO_CLOSED_STREAMS 0x0400U
#define NGHTTP2_OPT_MAX_OUTBOUND_ACK 0x0800U
#define NGHTTP2_OPT_MAX_SETTINGS 0x1000U
#define NGHTTP2_OPT_SERVER_FALLBACK_RFC7540_PRIORITIES 0x2000U
#define NGHTTP2_OPT_NO_RFC9113_LEADING_AND_TRAILING_WS_VALIDATION 0x4000U
#define NGHTTP2_OPT_STREAM_RESET_RATE_LIMIT 0x8000U
#define NGHTTP2_OPT_MAX_CONTINUATIONS 0x010000U
#define NGHTTP2_OPT_GLITCH_RATE_LIMIT 0x020000U
#define NGHTTP2_OPT_MAX_OUTBOUND_QUEUE_SIZE 0x040000U
```

选项通过 `opt_set_mask` 位标记是否被显式设置，这里列出全部 19 个位：`NO_AUTO_WINDOW_UPDATE` 0x01、`PEER_MAX_CONCURRENT_STREAMS` 0x02、`NO_RECV_CLIENT_MAGIC` 0x04、`NO_HTTP_MESSAGING` 0x08、`MAX_RESERVED_REMOTE_STREAMS` 0x10、`USER_RECV_EXT_TYPES` 0x20、`NO_AUTO_PING_ACK` 0x40、`BUILTIN_RECV_EXT_TYPES` 0x80、`MAX_SEND_HEADER_BLOCK_LENGTH` 0x0100、`MAX_DEFLATE_DYNAMIC_TABLE_SIZE` 0x0200、`NO_CLOSED_STREAMS` 0x0400、`MAX_OUTBOUND_ACK` 0x0800、`MAX_SETTINGS` 0x1000、`SERVER_FALLBACK_RFC7540_PRIORITIES` 0x2000、`NO_RFC9113_LEADING_AND_TRAILING_WS_VALIDATION` 0x4000、`STREAM_RESET_RATE_LIMIT` 0x8000、`MAX_CONTINUATIONS` 0x010000、`GLITCH_RATE_LIMIT` 0x020000、`MAX_OUTBOUND_QUEUE_SIZE` 0x040000。其中 `PEER_MAX_CONCURRENT_STREAMS` 的注释说明它在收到远端 SETTINGS 之前就预设对端最大并发流，避免本端一次性提交大量请求被拒，收到对端 SETTINGS 后会被覆盖。

### 9. 前五个选项设置函数

原文件 `lib/nghttp2_option.c` L41-66：
```c
void nghttp2_option_set_no_auto_window_update(nghttp2_option *option, int val) {
  option->opt_set_mask |= NGHTTP2_OPT_NO_AUTO_WINDOW_UPDATE;
  option->no_auto_window_update = val;
}

void nghttp2_option_set_peer_max_concurrent_streams(nghttp2_option *option,
                                                    uint32_t val) {
  option->opt_set_mask |= NGHTTP2_OPT_PEER_MAX_CONCURRENT_STREAMS;
  option->peer_max_concurrent_streams = val;
}

void nghttp2_option_set_no_recv_client_magic(nghttp2_option *option, int val) {
  option->opt_set_mask |= NGHTTP2_OPT_NO_RECV_CLIENT_MAGIC;
  option->no_recv_client_magic = val;
}

void nghttp2_option_set_no_http_messaging(nghttp2_option *option, int val) {
  option->opt_set_mask |= NGHTTP2_OPT_NO_HTTP_MESSAGING;
  option->no_http_messaging = val;
}

void nghttp2_option_set_max_reserved_remote_streams(nghttp2_option *option,
                                                    uint32_t val) {
  option->opt_set_mask |= NGHTTP2_OPT_MAX_RESERVED_REMOTE_STREAMS;
  option->max_reserved_remote_streams = val;
}
```

`nghttp2_option_set_no_auto_window_update`、`nghttp2_option_set_peer_max_concurrent_streams`、`nghttp2_option_set_no_recv_client_magic`、`nghttp2_option_set_no_http_messaging`、`nghttp2_option_set_max_reserved_remote_streams` 的统一模式是：先置 `opt_set_mask` 对应位，再把参数写入结构字段。这种“掩码 + 值”设计使 `nghttp2_session_new` 能区分“未设置（沿用内部默认）”与“显式设为 0”；静态观测时应把掩码位与实际值一并记录，否则无法解释默认值是来自库内常量还是来自调用方。

### 10. 其后的选项设置函数

原文件 `lib/nghttp2_option.c` L102-170：
```c
void nghttp2_option_set_no_auto_ping_ack(nghttp2_option *option, int val) {
  option->opt_set_mask |= NGHTTP2_OPT_NO_AUTO_PING_ACK;
  option->no_auto_ping_ack = val;
}

void nghttp2_option_set_max_send_header_block_length(nghttp2_option *option,
                                                     size_t val) {
  option->opt_set_mask |= NGHTTP2_OPT_MAX_SEND_HEADER_BLOCK_LENGTH;
  option->max_send_header_block_length = val;
}

void nghttp2_option_set_max_deflate_dynamic_table_size(nghttp2_option *option,
                                                       size_t val) {
  option->opt_set_mask |= NGHTTP2_OPT_MAX_DEFLATE_DYNAMIC_TABLE_SIZE;
  option->max_deflate_dynamic_table_size = val;
}

void nghttp2_option_set_no_closed_streams(nghttp2_option *option, int val) {
  option->opt_set_mask |= NGHTTP2_OPT_NO_CLOSED_STREAMS;
  option->no_closed_streams = val;
}

void nghttp2_option_set_max_outbound_ack(nghttp2_option *option, size_t val) {
  option->opt_set_mask |= NGHTTP2_OPT_MAX_OUTBOUND_ACK;
  option->max_outbound_ack = val;
}

void nghttp2_option_set_max_settings(nghttp2_option *option, size_t val) {
  option->opt_set_mask |= NGHTTP2_OPT_MAX_SETTINGS;
  option->max_settings = val;
}

void nghttp2_option_set_server_fallback_rfc7540_priorities(
  nghttp2_option *option, int val) {
  option->opt_set_mask |= NGHTTP2_OPT_SERVER_FALLBACK_RFC7540_PRIORITIES;
  option->server_fallback_rfc7540_priorities = val;
}

void nghttp2_option_set_no_rfc9113_leading_and_trailing_ws_validation(
  nghttp2_option *option, int val) {
  option->opt_set_mask |=
    NGHTTP2_OPT_NO_RFC9113_LEADING_AND_TRAILING_WS_VALIDATION;
  option->no_rfc9113_leading_and_trailing_ws_validation = val;
}

void nghttp2_option_set_stream_reset_rate_limit(nghttp2_option *option,
                                                uint64_t burst, uint64_t rate) {
  option->opt_set_mask |= NGHTTP2_OPT_STREAM_RESET_RATE_LIMIT;
  option->stream_reset_burst = burst;
  option->stream_reset_rate = rate;
}

void nghttp2_option_set_max_continuations(nghttp2_option *option, size_t val) {
  option->opt_set_mask |= NGHTTP2_OPT_MAX_CONTINUATIONS;
  option->max_continuations = val;
}

void nghttp2_option_set_glitch_rate_limit(nghttp2_option *option,
                                          uint64_t burst, uint64_t rate) {
  option->opt_set_mask |= NGHTTP2_OPT_GLITCH_RATE_LIMIT;
  option->glitch_burst = burst;
  option->glitch_rate = rate;
}

void nghttp2_option_set_max_outbound_queue_size(nghttp2_option *option,
                                                size_t val) {
  option->opt_set_mask |= NGHTTP2_OPT_MAX_OUTBOUND_QUEUE_SIZE;
  option->max_outbound_queue_size = val;
}
```

这段覆盖剩余 12 个设置函数：`no_auto_ping_ack`、`max_send_header_block_length`、`max_deflate_dynamic_table_size`、`no_closed_streams`、`max_outbound_ack`、`max_settings`、`server_fallback_rfc7540_priorities`、`no_rfc9113_leading_and_trailing_ws_validation`、`stream_reset_rate_limit(burst, rate)`、`max_continuations`、`glitch_rate_limit(burst, rate)` 与 `max_outbound_queue_size`。限速类函数一次写两个字段（burst 与 rate），其余写入单个尺寸或开关字段，均同时置 `opt_set_mask`。其中 `max_outbound_ack`、`max_settings`、`max_continuations`、`stream_reset_rate_limit`、`glitch_rate_limit` 与第四篇注释中会话层的泛洪/续帧/重置/故障限速逻辑直接对应，是调整或观测抗滥用阈值时的入口。

### 11. 头字段名检查：`check_header_name` 与 `check_nonempty_header_name`

原文件 `lib/nghttp2_helper.c` L368-405：
```c
int nghttp2_check_header_name(const uint8_t *name, size_t len) {
  const uint8_t *last;
  if (len == 0) {
    return 0;
  }
  if (*name == ':') {
    if (len == 1) {
      return 0;
    }
    ++name;
    --len;
  }
  for (last = name + len; name != last; ++name) {
    if (VALID_HD_NAME_CHARS[*name] != 1) {
      return 0;
    }
  }
  return 1;
}

int nghttp2_check_nonempty_header_name(const uint8_t *name, size_t len) {
  const uint8_t *last;
  int rv = 1;

  for (last = name + len; name != last; ++name) {
    switch (VALID_HD_NAME_CHARS[*name]) {
    case 0:
      /* Keep scanning because a character in [A-Z] takes precedence
         over other invalid characters. */
      rv = 0;
      break;
    case 2:
      return 2;
    }
  }

  return rv;
}
```

`nghttp2_check_header_name` 对空名返回 0；首字节为冒号时仅允许长度大于 1，随后跳过多出的冒号再逐字节检查；其余字符必须满足 `VALID_HD_NAME_CHARS[*name] == 1`，全部通过返回 1。`nghttp2_check_nonempty_header_name` 不改变参数，遇到查表值 0 时把结果置 0 并继续扫描，因为 `[A-Z]` 代表的 2 优先于其他非法字符；遇到 2 立即返回 2，否则返回累计的 `rv`。因此返回 1 表示合法小写 token、0 表示含非法字符、2 表示含大写字母，调用方据此区分“忽略该头”与“协议错误”。

### 12. 头字段值检查与 RFC 9113 首尾空白检查

原文件 `lib/nghttp2_helper.c` L448-469：
```c
int nghttp2_check_header_value(const uint8_t *value, size_t len) {
  const uint8_t *last;
  for (last = value + len; value != last; ++value) {
    if (!VALID_HD_VALUE_CHARS[*value]) {
      return 0;
    }
  }
  return 1;
}

int nghttp2_check_header_value_rfc9113(const uint8_t *value, size_t len) {
  if (len == 0) {
    return 1;
  }

  if (*value == ' ' || *value == '\t' || *(value + len - 1) == ' ' ||
      *(value + len - 1) == '\t') {
    return 0;
  }

  return nghttp2_check_header_value(value, len);
}
```

`nghttp2_check_header_value` 逐字节查 `VALID_HD_VALUE_CHARS`，只要遇到非法值即返回 0。`nghttp2_check_header_value_rfc9113` 对空值直接放行，若首字节或末字节为空格或水平制表符则返回 0，否则回落到通用值检查。这一首尾空白拒绝正是 RFC 9113 对字段值的收紧要求，可通过选项 `NO_RFC9113_LEADING_AND_TRAILING_WS_VALIDATION` 关闭；观测上，含首尾空白的普通字段在默认配置下会被忽略，而构造异常的伪头/大写名则可能升级为流级或连接级错误。

### 13. `nghttp2_http_on_header` 的伪头与普通头处理策略

原文件 `lib/nghttp2_http.c` L503-545：
```c
int nghttp2_http_on_header(nghttp2_session *session, nghttp2_stream *stream,
                           const nghttp2_frame *frame, nghttp2_hd_nv *nv,
                           int trailer) {
  /* We are strict for pseudo header field.  One bad character should
     lead to fail.  OTOH, we should be a bit forgiving for regular
     headers, since existing public internet has so much illegal
     headers floating around and if we kill the stream because of
     this, we may disrupt many web sites and/or libraries.  So we
     become conservative here, and just ignore those illegal regular
     headers. */
  if (nv->name->len == 0) {
    stream->http_flags |= NGHTTP2_HTTP_FLAG_PSEUDO_HEADER_DISALLOWED;
    return NGHTTP2_ERR_IGN_HTTP_HEADER;
  }

  if (nv->name->base[0] == ':') {
    /* pseudo header must have a valid token. */
    if (nv->token == -1 || trailer ||
        (stream->http_flags & NGHTTP2_HTTP_FLAG_PSEUDO_HEADER_DISALLOWED)) {
      return NGHTTP2_ERR_HTTP_HEADER;
    }
  } else {
    stream->http_flags |= NGHTTP2_HTTP_FLAG_PSEUDO_HEADER_DISALLOWED;

    switch (check_nonempty_header_name(nv->name)) {
    case 0:
      return NGHTTP2_ERR_IGN_HTTP_HEADER;
    case 2:
      /* header field name must be lower-cased without exception */
      return NGHTTP2_ERR_HTTP_HEADER;
    }
  }

  assert(nv->name->len > 0);

  if (session->server || frame->hd.type == NGHTTP2_PUSH_PROMISE) {
    return http_request_on_header(stream, nv, trailer,
                                  session->server &&
                                    session->pending_enable_connect_protocol);
  }

  return http_response_on_header(stream, nv);
}
```

函数注释明确写出设计取舍：对伪头严格，对普通头宽容，因为公网存在大量不合规普通头，若直接杀流会破坏站点。名长度为 0 时置 `NGHTTP2_HTTP_FLAG_PSEUDO_HEADER_DISALLOWED` 并返回 `NGHTTP2_ERR_IGN_HTTP_HEADER`。名字以冒号开头时，若 `nv->token == -1`、处于 trailer、或此前已出现普通头，则返回 `NGHTTP2_ERR_HTTP_HEADER`；普通头会先置同一个禁止伪头标志，再调用 `check_nonempty_header_name`：返回 0 则忽略，返回 2（含大写）则报 `NGHTTP2_ERR_HTTP_HEADER`。最后按方向分派：服务端或 PUSH_PROMISE 帧走 `http_request_on_header`（并传入服务端且待处理 `enable_connect_protocol` 的状态），否则走 `http_response_on_header`。观测时可据此区分“被忽略的非法普通头”与“导致 RST/GOAWAY 的伪头或大写名”。

## 三、测试文本中的边界证据

### 14. `test_nghttp2_frame_pack_settings`

原文件 `tests/nghttp2_frame_test.c` L298-341：
```c
void test_nghttp2_frame_pack_settings(void) {
  nghttp2_settings frame, oframe;
  nghttp2_bufs bufs;
  int i;
  int rv;
  static const nghttp2_settings_entry iv[] = {
    {
      .settings_id = NGHTTP2_SETTINGS_MAX_CONCURRENT_STREAMS,
      .value = 256,
    },
    {
      .settings_id = NGHTTP2_SETTINGS_INITIAL_WINDOW_SIZE,
      .value = 16384,
    },
    {
      .settings_id = NGHTTP2_SETTINGS_HEADER_TABLE_SIZE,
      .value = 4096,
    }};
  nghttp2_mem *mem;

  mem = nghttp2_mem_default();
  frame_pack_bufs_init(&bufs);

  nghttp2_frame_settings_init(&frame, NGHTTP2_FLAG_NONE,
                              nghttp2_frame_iv_copy(iv, 3, mem), 3);
  rv = nghttp2_frame_pack_settings(&bufs, &frame);

  assert_int(0, ==, rv);
  assert_size(NGHTTP2_FRAME_HDLEN + 3 * NGHTTP2_FRAME_SETTINGS_ENTRY_LENGTH, ==,
              nghttp2_bufs_len(&bufs));

  assert_int(0, ==, unpack_framebuf((nghttp2_frame *)&oframe, &bufs));
  check_frame_header(3 * NGHTTP2_FRAME_SETTINGS_ENTRY_LENGTH, NGHTTP2_SETTINGS,
                     NGHTTP2_FLAG_NONE, 0, &oframe.hd);
  assert_size(3, ==, oframe.niv);
  for (i = 0; i < 3; ++i) {
    assert_int32(iv[i].settings_id, ==, oframe.iv[i].settings_id);
    assert_uint32(iv[i].value, ==, oframe.iv[i].value);
  }

  nghttp2_bufs_free(&bufs);
  nghttp2_frame_settings_free(&frame, mem);
  nghttp2_frame_settings_free(&oframe, mem);
}
```

测试构造 3 条 SETTINGS 条目：`MAX_CONCURRENT_STREAMS` 256、`INITIAL_WINDOW_SIZE` 16384、`HEADER_TABLE_SIZE` 4096；`nghttp2_frame_pack_settings` 后断言缓冲总长度为 `NGHTTP2_FRAME_HDLEN + 3 * NGHTTP2_FRAME_SETTINGS_ENTRY_LENGTH`，即 9 字节帧头加每条 6 字节载荷。随后 `unpack_framebuf` 并 `check_frame_header` 断言载荷长度 18、类型 SETTINGS、标志 NONE、流 ID 0，`niv` 为 3 且逐项 `settings_id` 与 `value` 往返一致。这是 SETTINGS 线格式与帧头字段的文本证据，测试本身未在此函数内运行。

### 15. `test_nghttp2_hd_inflate_expect_table_size_update` 的六种情形

原文件 `tests/nghttp2_hd_test.c` L612-701：
```c
void test_nghttp2_hd_inflate_expect_table_size_update(void) {
  nghttp2_hd_inflater inflater;
  nghttp2_bufs bufs;
  nghttp2_mem *mem;
  /* Indexed Header: :method: GET */
  static const uint8_t data[] = {0x82};
  nva_out out;

  mem = nghttp2_mem_default();
  frame_pack_bufs_init(&bufs);
  nva_out_init(&out);

  nghttp2_bufs_add(&bufs, data, sizeof(data));
  nghttp2_hd_inflate_init(&inflater, mem);
  /* This will make inflater require table size update in the next
     inflation. */
  nghttp2_hd_inflate_change_table_size(&inflater, 4095);
  nghttp2_hd_inflate_change_table_size(&inflater, 4096);
  assert_ptrdiff(NGHTTP2_ERR_HEADER_COMP, ==,
                 inflate_hd(&inflater, &out, &bufs, 0, mem));

  nva_out_reset(&out, mem);
  nghttp2_hd_inflate_free(&inflater);

  /* This does not require for encoder to emit table size update since
   * size is not changed. */
  nghttp2_hd_inflate_init(&inflater, mem);
  nghttp2_hd_inflate_change_table_size(&inflater, 4096);
  assert_ptrdiff((nghttp2_ssize)nghttp2_bufs_len(&bufs), ==,
                 inflate_hd(&inflater, &out, &bufs, 0, mem));

  nva_out_reset(&out, mem);
  nghttp2_hd_inflate_free(&inflater);

  /* This does not require for encodre to emit table size update since
     new size is larger than current size. */
  nghttp2_hd_inflate_init(&inflater, mem);
  nghttp2_hd_inflate_change_table_size(&inflater, 4097);
  assert_ptrdiff((nghttp2_ssize)nghttp2_bufs_len(&bufs), ==,
                 inflate_hd(&inflater, &out, &bufs, 0, mem));

  nva_out_reset(&out, mem);
  nghttp2_hd_inflate_free(&inflater);

  /* Received table size is strictly larger than minimum table size */
  nghttp2_hd_inflate_init(&inflater, mem);
  nghttp2_hd_inflate_change_table_size(&inflater, 111);
  nghttp2_hd_inflate_change_table_size(&inflater, 4096);

  nghttp2_bufs_reset(&bufs);
  nghttp2_hd_emit_table_size(&bufs, 112);

  assert_ptrdiff(NGHTTP2_ERR_HEADER_COMP, ==,
                 inflate_hd(&inflater, &out, &bufs, 0, mem));

  nva_out_reset(&out, mem);
  nghttp2_hd_inflate_free(&inflater);

  /* Receiving 2 table size updates, min and last value */
  nghttp2_hd_inflate_init(&inflater, mem);
  nghttp2_hd_inflate_change_table_size(&inflater, 111);
  nghttp2_hd_inflate_change_table_size(&inflater, 4096);

  nghttp2_bufs_reset(&bufs);
  nghttp2_hd_emit_table_size(&bufs, 111);
  nghttp2_hd_emit_table_size(&bufs, 4096);

  assert_ptrdiff((nghttp2_ssize)nghttp2_bufs_len(&bufs), ==,
                 inflate_hd(&inflater, &out, &bufs, 0, mem));

  nva_out_reset(&out, mem);
  nghttp2_hd_inflate_free(&inflater);

  /* 2nd update is larger than last value */
  nghttp2_hd_inflate_init(&inflater, mem);
  nghttp2_hd_inflate_change_table_size(&inflater, 111);
  nghttp2_hd_inflate_change_table_size(&inflater, 4095);

  nghttp2_bufs_reset(&bufs);
  nghttp2_hd_emit_table_size(&bufs, 111);
  nghttp2_hd_emit_table_size(&bufs, 4096);

  assert_ptrdiff(NGHTTP2_ERR_HEADER_COMP, ==,
                 inflate_hd(&inflater, &out, &bufs, 0, mem));

  nva_out_reset(&out, mem);
  nghttp2_hd_inflate_free(&inflater);

  nghttp2_bufs_free(&bufs);
}
```

测试用同一段 0x82（索引 `:method: GET`）覆盖六种表尺寸更新期待：先降到 4095 再回到 4096，解码器期待块首出现尺寸更新，仅有 0x82 时报 `NGHTTP2_ERR_HEADER_COMP`；仅设为 4096（未变化）或设为 4097（变大）均不需要编码器发更新，0x82 正常解完；先 111 再 4096 时若块首只发 112 则报错；发 111 与 4096 两次更新则通过；先 111 再 4095 时若块首发 111 与 4096，因 4096 超过最终值 4095 而报错。测试注释还保留了上游的拼写笔误；其文本证明接收端在报头块起始处执行“最小值 + 最终值”的更新校验。

### 16. `test_nghttp2_hd_inflate_unexpected_table_size_update`

原文件 `tests/nghttp2_hd_test.c` L703-724：
```c
void test_nghttp2_hd_inflate_unexpected_table_size_update(void) {
  nghttp2_hd_inflater inflater;
  nghttp2_bufs bufs;
  nghttp2_mem *mem;
  /* Indexed Header: :method: GET, followed by table size update.
     This violates RFC 7541. */
  static const uint8_t data[] = {0x82, 0x20};
  nva_out out;

  mem = nghttp2_mem_default();
  frame_pack_bufs_init(&bufs);
  nva_out_init(&out);

  nghttp2_bufs_add(&bufs, data, sizeof(data));
  nghttp2_hd_inflate_init(&inflater, mem);
  assert_ptrdiff(NGHTTP2_ERR_HEADER_COMP, ==,
                 inflate_hd(&inflater, &out, &bufs, 0, mem));

  nva_out_reset(&out, mem);
  nghttp2_bufs_free(&bufs);
  nghttp2_hd_inflate_free(&inflater);
}
```

测试输入为 `{0x82, 0x20}`，即先一个索引头字段 `:method: GET`，再跟一个表尺寸更新（0x20 表示动态表尺寸置 0）。注释指出这违反 RFC 7541：动态表尺寸更新必须只出现在报头块开头。`inflate_hd` 以 `in_final=1` 调用后断言返回 `NGHTTP2_ERR_HEADER_COMP`。这条文本证据直接对应观测点“块中或块尾出现 0x20 类更新字节即视为压缩错误”。

### 17. `test_nghttp2_hd_decode_length` 的前缀整数边界

原文件 `tests/nghttp2_hd_test.c` L1578-1639：
```c
void test_nghttp2_hd_decode_length(void) {
  uint32_t out;
  size_t shift;
  int fin;
  uint8_t buf[16];
  uint8_t *bufp;
  size_t len;
  nghttp2_ssize rv;
  size_t i;

  memset(buf, 0, sizeof(buf));
  len = encode_length(buf, UINT32_MAX, 7);

  rv = nghttp2_hd_decode_length(&out, &shift, &fin, 0, 0, buf, buf + len, 7);

  assert_ptrdiff((nghttp2_ssize)len, ==, rv);
  assert_true(fin);
  assert_uint32(UINT32_MAX, ==, out);

  /* Make sure that we can decode integer if we feed 1 byte at a
     time */
  out = 0;
  shift = 0;
  fin = 0;
  bufp = buf;

  for (i = 0; i < len; ++i, ++bufp) {
    rv = nghttp2_hd_decode_length(&out, &shift, &fin, out, shift, bufp,
                                  bufp + 1, 7);

    assert_ptrdiff(1, ==, rv);

    if (fin) {
      break;
    }
  }

  assert_size(len - 1, ==, i);
  assert_true(fin);
  assert_size(UINT32_MAX, ==, out);

  /* Check overflow case */
  memset(buf, 0, sizeof(buf));
  len = encode_length(buf, 1ll << 32, 7);

  rv = nghttp2_hd_decode_length(&out, &shift, &fin, 0, 0, buf, buf + len, 7);

  assert_ptrdiff(-1, ==, rv);

  /* Check the case that shift goes beyond 32 bits */
  buf[0] = 255;
  buf[1] = 128;
  buf[2] = 128;
  buf[3] = 128;
  buf[4] = 128;
  buf[5] = 128;
  buf[6] = 1;

  rv = nghttp2_hd_decode_length(&out, &shift, &fin, 0, 0, buf, buf + 7, 8);

  assert_ptrdiff(-1, ==, rv);
}
```

测试分四段：其一用 7 位前缀编码 `UINT32_MAX`，一次调用应返回所耗字节数、`fin` 为真且结果等于 `UINT32_MAX`；其二把同一编码逐字节喂入，借助 `out`、`shift`、`fin` 跨调用累积，断言除最后一字节外每次返回 1，最终 `fin` 置位且值为 `UINT32_MAX`；其三编码 `1 << 32` 后解码应返回 -1，证明超过 32 位无符号上限即拒绝；其四构造 `255,128,128,128,128,128,1` 并以 8 位前缀解码，断言返回 -1，覆盖移位计数跨越 32 位的溢出路径。这为 HPACK 整数解码的增量状态与溢出判定提供文本边界。

### 18. `test_nghttp2_hd_huff_encode`

原文件 `tests/nghttp2_hd_test.c` L1641-1669：
```c
void test_nghttp2_hd_huff_encode(void) {
  int rv;
  nghttp2_ssize len;
  nghttp2_buf outbuf;
  nghttp2_bufs bufs;
  nghttp2_hd_huff_decode_context ctx;
  static const uint8_t t1[] = {22, 21, 20, 19, 18, 17, 16, 15, 14, 13, 12, 11,
                               10, 9,  8,  7,  6,  5,  4,  3,  2,  1,  0};
  uint8_t b[256];

  nghttp2_buf_wrap_init(&outbuf, b, sizeof(b));
  frame_pack_bufs_init(&bufs);

  rv = nghttp2_hd_huff_encode(&bufs, t1, sizeof(t1));

  assert_int(0, ==, rv);

  nghttp2_hd_huff_decode_context_init(&ctx);

  len = nghttp2_hd_huff_decode(&ctx, &outbuf, bufs.cur->buf.pos,
                               nghttp2_bufs_len(&bufs), 1);

  assert_ptrdiff((nghttp2_ssize)nghttp2_bufs_len(&bufs), ==, len);
  assert_size(sizeof(t1), ==, nghttp2_buf_len(&outbuf));

  assert_memory_equal(sizeof(t1), t1, outbuf.pos);

  nghttp2_bufs_free(&bufs);
}
```

测试准备 23 字节、取值为 22 到 0 的逆序数组 `t1`，调用 `nghttp2_hd_huff_encode` 写入缓冲，断言返回 0；再用 `nghttp2_hd_huff_decode_context_init` 初始化上下文并以 `in_final=1` 解码全部编码字节，断言解码读取字节数等于编码长度、输出长度等于 23 且内容与 `t1` 逐字节相等。该用例只验证低编号单字节符号集的编码/解码往返一致性，不断言具体码字比特串；它是 Huffman 路径的基础回归文本。

### 19. `test_nghttp2_hd_huff_decode` 的四组调用

原文件 `tests/nghttp2_hd_test.c` L1671-1706：
```c
void test_nghttp2_hd_huff_decode(void) {
  static const uint8_t e[] = {0x1F, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
  nghttp2_hd_huff_decode_context ctx;
  nghttp2_buf outbuf;
  uint8_t b[256];
  nghttp2_ssize len;

  nghttp2_buf_wrap_init(&outbuf, b, sizeof(b));
  nghttp2_hd_huff_decode_context_init(&ctx);
  len = nghttp2_hd_huff_decode(&ctx, &outbuf, e, 1, 1);

  assert_ptrdiff(1, ==, len);
  assert_memory_equal(1, "a", outbuf.pos);

  /* Premature sequence must elicit decoding error */
  nghttp2_buf_wrap_init(&outbuf, b, sizeof(b));
  nghttp2_hd_huff_decode_context_init(&ctx);
  len = nghttp2_hd_huff_decode(&ctx, &outbuf, e, 2, 1);

  assert_ptrdiff(NGHTTP2_ERR_HEADER_COMP, ==, len);

  /* Fully decoding EOS is error */
  nghttp2_buf_wrap_init(&outbuf, b, sizeof(b));
  nghttp2_hd_huff_decode_context_init(&ctx);
  len = nghttp2_hd_huff_decode(&ctx, &outbuf, e, 2, 6);

  assert_ptrdiff(NGHTTP2_ERR_HEADER_COMP, ==, len);

  /* Check failure state */
  nghttp2_buf_wrap_init(&outbuf, b, sizeof(b));
  nghttp2_hd_huff_decode_context_init(&ctx);
  len = nghttp2_hd_huff_decode(&ctx, &outbuf, e, 5, 0);

  assert_ptrdiff(5, ==, len);
  assert_true(nghttp2_hd_huff_decode_failure_state(&ctx));
}
```

测试用六个字节 `{0x1F, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF}` 与共享上下文验证：第一组传入 1 字节且 `final=1`，应返回 1、输出单字符 `a`（0x1F 对应 5 位码字加 3 个 1 填充）；第二组传 2 字节 `final=1`，注释称为过早结束序列，应报 `NGHTTP2_ERR_HEADER_COMP`；第三组调用写作 `e, 2, 6`（`srclen=2`，`final=6`），由于实现只把 `final` 当非零判断，它与第二组同样以非接受态结束并报同一错误，本处只如实记录上游调用与注释的差异，不断言其设计意图；第四组传 5 字节且 `final=0`，返回 5 且 `nghttp2_hd_huff_decode_failure_state` 为真，覆盖进入终止失败节点的路径。

### 20. `test_nghttp2_session_flooding`

原文件 `tests/nghttp2_session_test.c` L10993-11050：
```c
void test_nghttp2_session_flooding(void) {
  nghttp2_session *session;
  static const nghttp2_session_callbacks callbacks = {0};
  nghttp2_bufs bufs;
  nghttp2_buf *buf;
  nghttp2_frame frame;
  nghttp2_mem *mem;
  size_t i;

  mem = nghttp2_mem_default();

  frame_pack_bufs_init(&bufs);

  /* PING ACK */
  nghttp2_session_server_new(&session, &callbacks, NULL);

  nghttp2_frame_ping_init(&frame.ping, NGHTTP2_FLAG_NONE, NULL);
  nghttp2_frame_pack_ping(&bufs, &frame.ping);
  nghttp2_frame_ping_free(&frame.ping);

  buf = &bufs.head->buf;

  for (i = 0; i < NGHTTP2_DEFAULT_MAX_OBQ_FLOOD_ITEM; ++i) {
    assert_ptrdiff(
      (nghttp2_ssize)nghttp2_buf_len(buf), ==,
      nghttp2_session_mem_recv2(session, buf->pos, nghttp2_buf_len(buf)));
  }

  assert_ptrdiff(
    NGHTTP2_ERR_FLOODED, ==,
    nghttp2_session_mem_recv2(session, buf->pos, nghttp2_buf_len(buf)));

  nghttp2_session_del(session);

  /* SETTINGS ACK */
  nghttp2_bufs_reset(&bufs);

  nghttp2_session_server_new(&session, &callbacks, NULL);

  nghttp2_frame_settings_init(&frame.settings, NGHTTP2_FLAG_NONE, NULL, 0);
  nghttp2_frame_pack_settings(&bufs, &frame.settings);
  nghttp2_frame_settings_free(&frame.settings, mem);

  buf = &bufs.head->buf;

  for (i = 0; i < NGHTTP2_DEFAULT_MAX_OBQ_FLOOD_ITEM; ++i) {
    assert_ptrdiff(
      (nghttp2_ssize)nghttp2_buf_len(buf), ==,
      nghttp2_session_mem_recv2(session, buf->pos, nghttp2_buf_len(buf)));
  }

  assert_ptrdiff(
    NGHTTP2_ERR_FLOODED, ==,
    nghttp2_session_mem_recv2(session, buf->pos, nghttp2_buf_len(buf)));

  nghttp2_session_del(session);
  nghttp2_bufs_free(&bufs);
}
```

测试为零回调的服务端会话准备两种输入：先是无标志的 PING 帧，再是无标志的空 SETTINGS 帧。每次都用 `nghttp2_session_mem_recv2` 喂入完整帧，连续 `NGHTTP2_DEFAULT_MAX_OBQ_FLOOD_ITEM` 次都返回帧字节数，紧接着的下一次调用断言返回 `NGHTTP2_ERR_FLOODED`。结合 `lib/nghttp2_session.h` 中该常量取值为 1000，以及 `lib/nghttp2_session.c` 里 `max_outbound_ack` 默认取同一常量，可知这是对“对端持续发 PING/SETTINGS 触发自动应答 ACK，而应用不排出出站队列”导致队列堆积的静态防线证据；测试只覆盖默认阈值，未覆盖自定义 `max_outbound_ack` 或 `max_outbound_queue_size`。

### 21. `test_nghttp2_session_max_header_list_size`

原文件 `tests/nghttp2_session_test.c` L12631-12750：
```c
void test_nghttp2_session_max_header_list_size(void) {
  static const nghttp2_session_callbacks callbacks = {0};
  nghttp2_mem *mem = nghttp2_mem_default();
  nghttp2_bufs bufs;
  nghttp2_buf *buf;
  nghttp2_session *session;
  nghttp2_settings_entry iv[1];
  nghttp2_nv *nva;
  nghttp2_frame frame;
  nghttp2_hd_deflater deflater;
  nghttp2_ssize nread, nwrite;
  nghttp2_outbound_item *item;
  size_t nvlen;
  uint8_t rawbuf[4096];
  nghttp2_buf frbuf;
  const uint8_t *data;
  int rv;
  size_t header_size = 0;
  size_t i;
  nghttp2_frame_hd hd;

  for (i = 0; i < ARRLEN(reqnv); ++i) {
    header_size += reqnv[i].namelen + reqnv[i].valuelen + 32;
  }

  frame_pack_bufs_init(&bufs);
  nghttp2_buf_wrap_init(&frbuf, rawbuf, sizeof(rawbuf));

  /* Exact max_header_list_size in HEADERS */
  nghttp2_session_server_new(&session, &callbacks, NULL);
  nghttp2_hd_deflate_init(&deflater, mem);

  iv[0] = (nghttp2_settings_entry){
    .settings_id = NGHTTP2_SETTINGS_MAX_HEADER_LIST_SIZE,
    .value = (uint32_t)header_size,
  };

  rv = nghttp2_submit_settings(session, NGHTTP2_FLAG_NONE, iv, 1);

  assert_int(0, ==, rv);

  nwrite = nghttp2_session_mem_send2(session, &data);

  assert_ptrdiff(0, <, nwrite);

  nvlen = ARRLEN(reqnv);
  nghttp2_nv_array_copy(&nva, reqnv, nvlen, mem);
  nghttp2_frame_headers_init(&frame.headers, NGHTTP2_FLAG_END_HEADERS, 1,
                             NGHTTP2_HCAT_HEADERS, NULL, nva, nvlen);

  nghttp2_bufs_reset(&bufs);
  rv = nghttp2_frame_pack_headers(&bufs, &frame.headers, &deflater);

  assert_ptrdiff(0, ==, rv);
  assert_size(0, <, nghttp2_bufs_len(&bufs));

  nghttp2_frame_headers_free(&frame.headers, mem);

  buf = &bufs.head->buf;

  assert_size(nghttp2_bufs_len(&bufs), ==, nghttp2_buf_len(buf));

  nread = nghttp2_session_mem_recv2(session, buf->pos, nghttp2_buf_len(buf));

  assert_ptrdiff((nghttp2_ssize)nghttp2_buf_len(buf), ==, nread);

  item = nghttp2_session_get_next_ob_item(session);

  assert_null(item);

  nghttp2_hd_deflate_free(&deflater);
  nghttp2_session_del(session);

  /* Exceed max_header_list_size in HEADERS */
  nghttp2_session_server_new(&session, &callbacks, NULL);
  nghttp2_hd_deflate_init(&deflater, mem);

  iv[0] = (nghttp2_settings_entry){
    .settings_id = NGHTTP2_SETTINGS_MAX_HEADER_LIST_SIZE,
    .value = (uint32_t)header_size - 1,
  };

  rv = nghttp2_submit_settings(session, NGHTTP2_FLAG_NONE, iv, 1);

  assert_int(0, ==, rv);

  nwrite = nghttp2_session_mem_send2(session, &data);

  assert_ptrdiff(0, <, nwrite);

  nvlen = ARRLEN(reqnv);
  nghttp2_nv_array_copy(&nva, reqnv, nvlen, mem);
  nghttp2_frame_headers_init(&frame.headers, NGHTTP2_FLAG_END_HEADERS, 1,
                             NGHTTP2_HCAT_HEADERS, NULL, nva, nvlen);

  nghttp2_bufs_reset(&bufs);
  rv = nghttp2_frame_pack_headers(&bufs, &frame.headers, &deflater);

  assert_ptrdiff(0, ==, rv);
  assert_size(0, <, nghttp2_bufs_len(&bufs));

  nghttp2_frame_headers_free(&frame.headers, mem);

  buf = &bufs.head->buf;

  assert_size(nghttp2_bufs_len(&bufs), ==, nghttp2_buf_len(buf));

  nread = nghttp2_session_mem_recv2(session, buf->pos, nghttp2_buf_len(buf));

  assert_ptrdiff((nghttp2_ssize)nghttp2_buf_len(buf), ==, nread);

  item = nghttp2_session_get_next_ob_item(session);

  assert_not_null(item);
  assert_uint8(NGHTTP2_RST_STREAM, ==, item->frame.hd.type);
  assert_int32(1, ==, item->frame.hd.stream_id);
  assert_uint32(NGHTTP2_PROTOCOL_ERROR, ==, item->frame.rst_stream.error_code);

  nghttp2_hd_deflate_free(&deflater);
  nghttp2_session_del(session);
```

测试先对请求头数组 `reqnv` 求和 `namelen + valuelen + 32` 得到 `header_size`。第一种情形由服务端提交 `MAX_HEADER_LIST_SIZE = header_size`，打包 HEADERS 后经 `mem_recv2` 全部消费，`nghttp2_session_get_next_ob_item` 为空，说明恰好等于上限时接受；第二种情形把上限设为 `header_size - 1`，同样接收后队列里出现帧类型为 `RST_STREAM`、流 ID 为 1、错误码为 `NGHTTP2_PROTOCOL_ERROR` 的条目，证明超限一个字节即触发流重置。由于回调全为零，测试通过出站队列而不是回调验证结果，同时印证 RFC 9113 中每个字段按名称长度加值长度再加 32 字节统计的口径。

## 四、CLI 工具、服务端配置与 HPACK 教程文档

### 22. `inflate_hd` 的 JSON 输入校验与解码循环

原文件 `src/inflatehd.cc` L98-185：
```cpp
static int inflate_hd(json_t *obj, nghttp2_hd_inflater *inflater, int seq) {
  nghttp2_nv nv;
  int inflate_flags;
  size_t old_settings_table_size =
    nghttp2_hd_inflate_get_max_dynamic_table_size(inflater);

  auto wire = json_object_get(obj, "wire");

  if (wire == nullptr) {
    std::println(stderr, "'wire' key is missing at {}", seq);
    return -1;
  }

  if (!json_is_string(wire)) {
    std::println(stderr, "'wire' value is not string at {}", seq);
    return -1;
  }

  auto table_size = json_object_get(obj, "header_table_size");

  if (table_size) {
    if (!json_is_integer(table_size)) {
      std::println(stderr,
                   "The value of 'header_table_size key' is not integer at {}",
                   seq);
      return -1;
    }

    auto size = json_integer_value(table_size);

    if (!std::in_range<size_t>(size)) {
      std::println(
        stderr,
        "The value of 'header_table_size key' is negative or too large at {}",
        seq);
      return -1;
    }

    auto rv =
      nghttp2_hd_inflate_change_table_size(inflater, static_cast<size_t>(size));
    if (rv != 0) {
      std::println(stderr,
                   "nghttp2_hd_change_table_size() failed with error {} at {}",
                   nghttp2_strerror(rv), seq);
      return -1;
    }
  }

  auto inputlen = strlen(json_string_value(wire));

  if (inputlen & 1) {
    std::println(stderr, "Badly formatted output value at {}", seq);
    exit(EXIT_FAILURE);
  }

  auto buflen = inputlen / 2;
  auto buf = std::vector<uint8_t>(buflen);

  decode_hex(buf.data(), json_string_value(wire), inputlen);

  auto headers = json_array();

  auto p = buf.data();
  for (;;) {
    inflate_flags = 0;
    auto rv =
      nghttp2_hd_inflate_hd3(inflater, &nv, &inflate_flags, p, buflen, 1);
    if (rv < 0) {
      std::println(stderr, "inflate failed with error code {} at {}", rv, seq);
      exit(EXIT_FAILURE);
    }
    p += rv;
    buflen -= as_unsigned(rv);
    if (inflate_flags & NGHTTP2_HD_INFLATE_EMIT) {
      json_array_append_new(
        headers, dump_header(nv.name, nv.namelen, nv.value, nv.valuelen));
    }
    if (inflate_flags & NGHTTP2_HD_INFLATE_FINAL) {
      break;
    }
  }
  assert(buflen == 0);
  nghttp2_hd_inflate_end_headers(inflater);
  to_json(inflater, headers, wire, seq, old_settings_table_size);
  json_decref(headers);

  return 0;
}
```

`inflate_hd` 读取 JSON 对象：`wire` 键必须存在且为字符串，否则打印错误并返回 -1；可选 `header_table_size` 必须为整数且落在 `size_t` 可表示范围内，随后调用 `nghttp2_hd_inflate_change_table_size`，失败返回 -1。十六进制串长度若为奇数则直接 `exit(EXIT_FAILURE)`，可见参数错误在不同分支上分别以“返回 -1 由外层汇总”和“立即终止进程”两种方式退出，观测时进程退出码与 stderr 文本需并列判读。之后在无限循环中调用 `nghttp2_hd_inflate_hd3(..., 1)`：负值同样退出进程，按返回推进指针并递减剩余长度，遇到 `EMIT` 用 `dump_header` 追加到结果数组，遇到 `FINAL` 跳出循环；循环后 `assert(buflen == 0)`、调用 `nghttp2_hd_inflate_end_headers`，再输出含旧表尺寸对比的 JSON。

### 23. `deflate_hd`、`deflate_hd_json` 与 `init_deflater`

原文件 `src/deflatehd.cc` L120-196：
```cpp
static void deflate_hd(nghttp2_hd_deflater *deflater,
                       const std::vector<nghttp2_nv> &nva, size_t inputlen,
                       int seq) {
  std::array<uint8_t, 64_k> buf;

  auto rv = nghttp2_hd_deflate_hd2(deflater, buf.data(), buf.size(),
                                   (nghttp2_nv *)nva.data(), nva.size());
  if (rv < 0) {
    std::println(stderr, "deflate failed with error code {} at {}", rv, seq);
    exit(EXIT_FAILURE);
  }

  input_sum += inputlen;
  output_sum += as_unsigned(rv);

  output_to_json(deflater, buf.data(), as_unsigned(rv), inputlen, nva, seq);
}

static int deflate_hd_json(json_t *obj, nghttp2_hd_deflater *deflater,
                           int seq) {
  size_t inputlen = 0;

  auto js = json_object_get(obj, "headers");
  if (js == nullptr) {
    std::println(stderr, "'headers' key is missing at {}", seq);
    return -1;
  }
  if (!json_is_array(js)) {
    std::println(stderr, "The value of 'headers' key must be an array at {}",
                 seq);
    return -1;
  }

  auto len = json_array_size(js);
  auto nva = std::vector<nghttp2_nv>(len);

  for (size_t i = 0; i < len; ++i) {
    auto nv_pair = json_array_get(js, i);
    const char *name;
    json_t *value;

    if (!json_is_object(nv_pair) || json_object_size(nv_pair) != 1) {
      std::println(stderr, "bad formatted name/value pair object at {}", seq);
      return -1;
    }

    json_object_foreach(nv_pair, name, value) {
      nva[i].name = (uint8_t *)name;
      nva[i].namelen = strlen(name);

      if (!json_is_string(value)) {
        std::println(stderr, "value is not string at {}", seq);
        return -1;
      }

      nva[i].value = (uint8_t *)json_string_value(value);
      nva[i].valuelen = strlen(json_string_value(value));

      nva[i].flags = NGHTTP2_NV_FLAG_NONE;
    }

    inputlen += nva[i].namelen + nva[i].valuelen;
  }

  deflate_hd(deflater, nva, inputlen, seq);

  return 0;
}

static nghttp2_hd_deflater *init_deflater() {
  nghttp2_hd_deflater *deflater;
  nghttp2_hd_deflate_new(&deflater, config.deflate_table_size);
  if (config.table_size != NGHTTP2_DEFAULT_HEADER_TABLE_SIZE) {
    nghttp2_hd_deflate_change_table_size(deflater, config.table_size);
  }
  return deflater;
}
```

`deflate_hd` 在栈上使用固定 64 KiB 数组 `buf` 调用 `nghttp2_hd_deflate_hd2`，负返回值直接 `exit(EXIT_FAILURE)`；成功后累加 `input_sum` 与 `output_sum` 并调用 `output_to_json`。`deflate_hd_json` 要求 `headers` 键存在、为数组且每个元素是恰有一个键值对的对象，名字来自键、值必须为字符串，所有字段的 `flags` 固定为 `NGHTTP2_NV_FLAG_NONE`，并累加名称与值长度作为 `inputlen`。`init_deflater` 用 `config.deflate_table_size` 调用 `nghttp2_hd_deflate_new`，若 `config.table_size` 不等于 默认 4096 再调用 `nghttp2_hd_deflate_change_table_size`。值得注意的是 `deflate_hd` 没有先调用 `deflate_bound` 估算上界，输出超过 64 KiB 时只能以解码函数失败并退出进程收场，这是静态可见的边界。

### 24. h2load 的 HPACK 编码表与初始 SETTINGS

原文件 `src/h2load_http2_session.cc` L213-247：
```cpp
  if (config->encoder_header_table_size != NGHTTP2_DEFAULT_HEADER_TABLE_SIZE) {
    nghttp2_option_set_max_deflate_dynamic_table_size(
      opt, config->encoder_header_table_size);
  }

  nghttp2_session_client_new2(&session_, callbacks, client_, opt);

  nghttp2_option_del(opt);

  std::array<nghttp2_settings_entry, 4> iv;
  size_t niv = 2;
  iv[0].settings_id = NGHTTP2_SETTINGS_ENABLE_PUSH;
  iv[0].value = 0;
  iv[1].settings_id = NGHTTP2_SETTINGS_INITIAL_WINDOW_SIZE;
  iv[1].value = (1 << config->window_bits) - 1;

  if (config->header_table_size != NGHTTP2_DEFAULT_HEADER_TABLE_SIZE) {
    iv[niv].settings_id = NGHTTP2_SETTINGS_HEADER_TABLE_SIZE;
    iv[niv].value = config->header_table_size;
    ++niv;
  }
  if (config->max_frame_size != 16_k) {
    iv[niv].settings_id = NGHTTP2_SETTINGS_MAX_FRAME_SIZE;
    iv[niv].value = static_cast<uint32_t>(config->max_frame_size);
    ++niv;
  }

  rv = nghttp2_submit_settings(session_, NGHTTP2_FLAG_NONE, iv.data(), niv);

  assert(rv == 0);

  auto connection_window = (1 << config->connection_window_bits) - 1;
  nghttp2_session_set_local_window_size(session_, NGHTTP2_FLAG_NONE, 0,
                                        connection_window);

```

当配置的 `encoder_header_table_size` 不是默认 4096 时，通过 `nghttp2_option_set_max_deflate_dynamic_table_size` 限制编码端动态表；创建客户端会话并释放选项后，提交 SETTINGS：固定含 `ENABLE_PUSH = 0` 与 `INITIAL_WINDOW_SIZE = (1 << window_bits) - 1`，仅当 `header_table_size` 非默认时附加 `HEADER_TABLE_SIZE`，仅当 `max_frame_size` 不是 16 KiB 时附加 `MAX_FRAME_SIZE`；`nghttp2_submit_settings` 后用 `assert(rv == 0)` 断言成功。随后以 `(1 << connection_window_bits) - 1` 调用 `nghttp2_session_set_local_window_size` 调整流 ID 0 的连接窗口。这些配置项直接决定压测流量中可见的 SETTINGS 组合与窗口尺度。

### 25. nghttp2 自带 HttpServer 的 SETTINGS 构造

原文件 `src/HttpServer.cc` L804-830：
```cpp
  auto config = sessions_->get_config();
  std::array<nghttp2_settings_entry, 4> entry;
  size_t niv = 2;

  entry[0].settings_id = NGHTTP2_SETTINGS_MAX_CONCURRENT_STREAMS;
  entry[0].value = static_cast<uint32_t>(config->max_concurrent_streams);

  entry[1].settings_id = NGHTTP2_SETTINGS_NO_RFC7540_PRIORITIES;
  entry[1].value = 1;

  if (config->header_table_size >= 0) {
    entry[niv].settings_id = NGHTTP2_SETTINGS_HEADER_TABLE_SIZE;
    entry[niv].value = static_cast<uint32_t>(config->header_table_size);
    ++niv;
  }

  if (config->window_bits != -1) {
    entry[niv].settings_id = NGHTTP2_SETTINGS_INITIAL_WINDOW_SIZE;
    entry[niv].value = (1 << config->window_bits) - 1;
    ++niv;
  }

  r = nghttp2_submit_settings(session_, NGHTTP2_FLAG_NONE, entry.data(), niv);
  if (r != 0) {
    return std::unexpected{Error::HTTP2};
  }

```

该函数从会话配置取 `max_concurrent_streams` 与 `header_table_size`、`window_bits`，构造最多 4 条 SETTINGS：固定发送 `MAX_CONCURRENT_STREAMS` 与 `NO_RFC7540_PRIORITIES = 1`（声明不采用 RFC 7540 优先级方案），`header_table_size >= 0` 时附加 `HEADER_TABLE_SIZE`，`window_bits != -1` 时附加 `INITIAL_WINDOW_SIZE = (1 << window_bits) - 1`。`nghttp2_submit_settings` 非零时返回 `std::unexpected{Error::HTTP2}`。这段文本说明示例服务端默认主动关闭 RFC 7540 优先级、按配置裁剪动态表与初始窗口，是服务端侧可观测设置字段的直接来源。

### 26. HPACK 编码教程：初始化、`NO_INDEX` 与 `deflate_bound`

原文件 `doc/sources/tutorial-hpack.rst` L10-70：
```rst
Deflating (encoding) headers
----------------------------

First we need to initialize a :type:`nghttp2_hd_deflater` object using
the `nghttp2_hd_deflate_new()` function::

    int nghttp2_hd_deflate_new(nghttp2_hd_deflater **deflater_ptr,
                               size_t deflate_hd_table_bufsize_max);

This function allocates a :type:`nghttp2_hd_deflater` object,
initializes it, and assigns its pointer to ``*deflater_ptr``. The
*deflate_hd_table_bufsize_max* is the upper bound of header table size
the deflater will use.  This will limit the memory usage by the
deflater object for the dynamic header table.  If in doubt, just
specify 4096 here, which is the default upper bound of dynamic header
table buffer size.

To encode header fields, use the `nghttp2_hd_deflate_hd2()` function::

    nghttp2_ssize nghttp2_hd_deflate_hd2(nghttp2_hd_deflater *deflater,
                                         uint8_t *buf, size_t buflen,
                                         const nghttp2_nv *nva, size_t nvlen);

The *deflater* is the deflater object initialized by
`nghttp2_hd_deflate_new()` described above. The encoded byte string is
written to the buffer *buf*, which has length *buflen*.  The *nva* is
a pointer to an array of headers fields, each of type
:type:`nghttp2_nv`.  *nvlen* is the number of header fields which
*nva* contains.

It is important to initialize and assign all members of
:type:`nghttp2_nv`. For security sensitive header fields (such as
cookies), set the :macro:`NGHTTP2_NV_FLAG_NO_INDEX` flag in
:member:`nghttp2_nv.flags`.  Setting this flag prevents recovery of
sensitive header fields by compression based attacks: This is achieved
by not inserting the header field into the dynamic header table.

`nghttp2_hd_deflate_hd2()` processes all headers given in *nva*.  The
*nva* must include all request or response header fields to be sent in
one HEADERS (or optionally following (multiple) CONTINUATION
frame(s)).  The *buf* must have enough space to store the encoded
result, otherwise the function will fail.  To estimate the upper bound
of the encoded result length, use `nghttp2_hd_deflate_bound()`::

    size_t nghttp2_hd_deflate_bound(nghttp2_hd_deflater *deflater,
                                    const nghttp2_nv *nva, size_t nvlen);

Pass this function the same parameters (*deflater*, *nva*, and
*nvlen*) which will be passed to `nghttp2_hd_deflate_hd2()`.

Subsequent calls to `nghttp2_hd_deflate_hd2()` will use the current
encoder state and perform differential encoding, which yields HPAC's
fundamental compression gain.

If `nghttp2_hd_deflate_hd2()` fails, the failure is fatal and any
further calls with the same deflater object will fail.  Thus it's very
important to use `nghttp2_hd_deflate_bound()` to determine the
required size of the output buffer.

To delete a :type:`nghttp2_hd_deflater` object, use the
`nghttp2_hd_deflate_del()` function.
```

教程说明用 `nghttp2_hd_deflate_new()` 创建编码器，参数 `deflate_hd_table_bufsize_max` 是编码器动态表缓冲上限，文档建议不确定时直接取 4096（默认上限）；用 `nghttp2_hd_deflate_hd2()` 编码，必须填写 `nghttp2_nv` 的全部成员，对 Cookie 等敏感字段应置 `NGHTTP2_NV_FLAG_NO_INDEX`，使其不进入动态表以降低压缩相关攻击的可利用性。教程强调 `nva` 必须覆盖单个 HEADERS（及后续 CONTINUATION）中的全部字段，输出缓冲不足会失败，应先用 `nghttp2_hd_deflate_bound()` 估算上界；后续调用会沿用当前编码状态做差分编码，且一旦 `deflate_hd2` 失败即成为永久性失败，因此必须按上界准备缓冲，最后用 `nghttp2_hd_deflate_del()` 释放。

### 27. HPACK 解码教程：`inflate_hd3` 的增量输出与 `FINAL`/`EMIT`

原文件 `doc/sources/tutorial-hpack.rst` L72-126：
```rst
Inflating (decoding) headers
----------------------------

A :type:`nghttp2_hd_inflater` object is used to inflate compressed
header data.  To initialize the object, use
`nghttp2_hd_inflate_new()`::

    int nghttp2_hd_inflate_new(nghttp2_hd_inflater **inflater_ptr);

To inflate header data, use `nghttp2_hd_inflate_hd3()`::

    nghttp2_ssize nghttp2_hd_inflate_hd3(nghttp2_hd_inflater *inflater,
					 nghttp2_nv *nv_out, int *inflate_flags,
					 const uint8_t *in, size_t inlen,
					 int in_final);

`nghttp2_hd_inflate_hd3()` reads a stream of bytes and outputs a
single header field at a time. Multiple calls are normally required to
read a full stream of bytes and output all of the header fields.

The *inflater* is the inflater object initialized above.  The *nv_out*
is a pointer to a :type:`nghttp2_nv` into which one header field may
be stored.  The *in* is a pointer to input data, and *inlen* is its
length.  The caller is not required to specify the whole deflated
header data via *in* at once: Instead it can call this function
multiple times as additional data bytes become available.  If
*in_final* is nonzero, it tells the function that the passed data is
the final sequence of deflated header data.

The *inflate_flags* is an output parameter; on success the function
sets it to a bitset of flags.  It will be described later.

This function returns when each header field is inflated.  When this
happens, the function sets the :macro:`NGHTTP2_HD_INFLATE_EMIT` flag
in *inflate_flags*, and a header field is stored in *nv_out*.  The
return value indicates the number of bytes read from *in* processed so
far, which may be less than *inlen*.  The caller should call the
function repeatedly until all bytes are processed. Processed bytes
should be removed from *in*, and *inlen* should be adjusted
appropriately.

If *in_final* is nonzero and all given data was processed, the
function sets the :macro:`NGHTTP2_HD_INFLATE_FINAL` flag in
*inflate_flags*.  When you see this flag set, call the
`nghttp2_hd_inflate_end_headers()` function.

If *in_final* is zero and the :macro:`NGHTTP2_HD_INFLATE_EMIT` flag is
not set, it indicates that all given data was processed.  The caller
is required to pass additional data.

Example usage of `nghttp2_hd_inflate_hd3()` is shown in the
`inflate_header_block()` function in `deflate.c`_.

Finally, to delete a :type:`nghttp2_hd_inflater` object, use
`nghttp2_hd_inflate_del()`.
```

教程说明 `nghttp2_hd_inflate_new()` 创建解码器，`nghttp2_hd_inflate_hd3()` 每次可产出一个报头字段：`nv_out` 接收输出字段，`in`/`inlen` 可分批传入而不必一次给全，`in_final` 非零表示这是最后的压缩数据；`inflate_flags` 是输出位集。解码到字段时置 `NGHTTP2_HD_INFLATE_EMIT` 并通过 `nv_out` 返回该字段，返回值是已从 `in` 处理掉的字节数，可能小于 `inlen`，调用方需循环调用并前移输入，直到全部字节处理完；当 `in_final` 非零且数据处理完时置 `NGHTTP2_HD_INFLATE_FINAL`，此时应调用 `nghttp2_hd_inflate_end_headers()`；若 `in_final` 为零且未置 `EMIT`，表示当前输入已全部处理、需继续提供数据。示例指向 `deflate.c` 中的 `inflate_header_block()`，最后用 `nghttp2_hd_inflate_del()` 释放对象。

## 静态观察与未执行声明

本篇节选把库的对外契约与外围工具放在同一条证据链上：公共头文件固定了窗口、动态表、客户端魔数、错误码、`mem_recv2` 返回值与流状态枚举，提交接口和选项位决定应用能设置哪些上限，但 `submit_settings` 忽略调用方标志、`push_promise` 只允许服务端且强制 `END_HEADERS`；头字段校验辅助按返回 0/1/2 区分忽略与致命错误，`http_on_header` 对普通头宽容、对伪头与大写名严格。测试文本提供了帧长度、表尺寸更新时序、前缀整数溢出、Huffman 终止与失败状态、PING/SETTINGS 自动应答泛洪阈值以及 `name+value+32` 报头列表上限等边界证据；外围的 `inflatehd`、`deflatehd`、`h2load`、`HttpServer` 与 HPACK 教程则展示了这些 API 在 CLI、压测与服务端中实际组装的 SETTINGS 与错误处理方式。以上全部为固定提交源码与文档的静态阅读结论，未安装、未编译、未启动或执行 nghttp2 及其依赖，未运行任何测试、CLI 或服务端，结论未执行、未实测。
