# llhttp 执行与 EOF：`api.c` 与 `http.c` 拆解

- 原文件：`上游原文/llhttp/src/native/api.c`、`上游原文/llhttp/src/native/http.c`
- 固定提交：`485eb19ecd469c37e40e3d5ae444415c7c4b2eae`（2026-12-21T09:03:27Z）
- 行范围：`api.c:110-122`、`145-158`、`166-188`；`http.c:129-170`
- 许可：MIT（`上游原文/llhttp/LICENSE`）
- 说明：代码为归档文件节选，语句保持原样；为排版删除了部分空行和英文注释，中文注释为本库补写；行号对应归档文件。

## 1. 一次 execute 只负责把字节交给状态机

`api.c:145-158`：

```c
llhttp_errno_t llhttp_execute(llhttp_t* parser, const char* data, size_t len) {
#ifdef LLHTTP_SSE42_DISPATCH
  if (__builtin_cpu_supports("sse4.2")) {
    return llhttp__internal_execute_sse42(parser, data, data + len); // SSE4.2 版本
  }
#endif
  return llhttp__internal_execute(parser, data, data + len);         // 基线版本
}
```

`llhttp_execute` 不分配缓冲，也不保证一次调用消费完所有字节；状态机在 `llhttp__internal_execute` 中按当前状态推进，遇到 `HPE_PAUSED`、`HPE_PAUSED_UPGRADE` 或错误时返回。调用方要用 `llhttp_get_errno`、`parser->error` 和回调判断消费位置。SSE4.2 分派只影响性能，不改变定界语义。

## 2. reset 保留类型、回调、data 与 lenient 配置

`api.c:110-122`：

```c
void llhttp_reset(llhttp_t* parser) {
  llhttp_type_t type = parser->type;
  const llhttp_settings_t* settings = parser->settings;
  void* data = parser->data;
  uint16_t lenient_flags = parser->lenient_flags;

  llhttp__internal_init(parser);   // 清空状态机内部字段

  parser->type = type;             // 保留请求/响应类型
  parser->settings = (void*) settings; // 保留回调表
  parser->data = data;             // 保留用户数据指针
  parser->lenient_flags = lenient_flags; // 保留兼容开关
}
```

`reset` 不会把 `lenient_flags` 清回默认值。复用 parser 对象时，如果上一次请求打开过 `LENIENT_CHUNKED_LENGTH` 或 `LENIENT_TRANSFER_ENCODING`，下一次请求仍会继承。这是配置层面的风险点：连接池复用 parser 时，要显式设置每次请求的策略。

## 3. finish 把 EOF 状态分成安全与不安全

`api.c:166-188`：

```c
llhttp_errno_t llhttp_finish(llhttp_t* parser) {
  int err;

  if (parser->error != 0) {
    return 0;   // 已经处于错误/暂停状态，不再处理
  }

  switch (parser->finish) {
    case HTTP_FINISH_SAFE_WITH_CB:
      CALLBACK_MAYBE(parser, on_message_complete); // 补发完成回调
      if (err != HPE_OK) return err;
      /* FALLTHROUGH */
    case HTTP_FINISH_SAFE:
      return HPE_OK;                                // 消息完整

    case HTTP_FINISH_UNSAFE:
      parser->reason = "Invalid EOF state";         // 头部结束但消息未完成
      return HPE_INVALID_EOF_STATE;

    default:
      abort();
  }
}
```

`HTTP_FINISH_UNSAFE` 覆盖“消息体没有读完”“chunked 没有终止”“头部结束后还有未满足的定界”等状态。调用方收到 `HPE_INVALID_EOF_STATE` 时，应关闭连接，而不是把当前缓冲留给下一条消息。`abort()` 分支表示内部状态机出现未定义状态，属于实现错误，不是正常输入路径。

## 4. 请求永不需要 EOF，响应才可能需要

`http.c:129-153`：

```c
int llhttp_message_needs_eof(const llhttp_t* parser) {
  if (parser->type == HTTP_REQUEST) {
    return 0;   // 请求总是由 CL、chunked 或“无 body”显式界定
  }

  if (parser->status_code / 100 == 1 ||  // 1xx
      parser->status_code == 204 ||      // No Content
      parser->status_code == 304 ||      // Not Modified
      (parser->flags & F_SKIPBODY)) {    // HEAD 响应
    return 0;
  }

  if ((parser->flags & F_TRANSFER_ENCODING) &&
      (parser->flags & F_CHUNKED) == 0) {
    return 1;   // TE 存在但不是 chunked：读到关闭
  }

  if (parser->flags & (F_CHUNKED | F_CONTENT_LENGTH)) {
    return 0;   // 已有明确长度
  }

  return 1;     // 响应没有长度：读到关闭
}
```

请求分支直接返回 0，意味着“请求不能靠关闭连接来定界”。这与 RFC 9112 §6.3 的注释一致：请求要么有 CL，要么有 chunked，要么在头部后立即结束。若请求解析到 EOF 仍未完成，`llhttp_finish` 会报 `HPE_INVALID_EOF_STATE`，不会把它当作“读到关闭的请求”。

## 5. keep-alive 判定把 EOF 定界排除在外

`http.c:156-170`：

```c
int llhttp_should_keep_alive(const llhttp_t* parser) {
  if (parser->http_major > 0 && parser->http_minor > 0) {
    // HTTP/1.1：默认复用，除非 Connection: close
    if (parser->flags & F_CONNECTION_CLOSE) {
      return 0;
    }
  } else {
    // HTTP/1.0 或更早：默认关闭，除非 Connection: keep-alive
    if (!(parser->flags & F_CONNECTION_KEEP_ALIVE)) {
      return 0;
    }
  }

  return !llhttp_message_needs_eof(parser); // 需要 EOF 的消息不能复用
}
```

最后一行是关键：即使 HTTP/1.1 默认 keep-alive，只要消息需要读到关闭才能确定结束，就不复用连接。CL+TE 在默认配置下已在头部阶段报错，不会走到这里；但 lenient 模式下如果选择了“响应读到关闭”，这一行仍会阻止复用。解析器的 keep-alive 判定与上层框架的连接池策略要一起核对，不能只看 `Connection` 头。

## 6. 对排查的提示

- `HPE_INVALID_EOF_STATE` 表示输入在消息未完成时结束；结合 `Content-Length`、`Transfer-Encoding` 和实际字节数，可以判断是客户端提前关闭、代理截断还是 chunked 终止缺失。
- 复用 parser 时记录 `lenient_flags`；同一进程内不同虚拟主机/租户不应共享带有宽松开关的 parser。
- `llhttp_finish` 返回 OK 只说明当前消息完成；是否复用连接还要看 `llhttp_should_keep_alive` 和上层的 `Connection` 策略。

出处与许可见 [机制与源码拆解](../机制与源码拆解.md) 与 [来源说明](../../../../参考资料/来源说明/红队与对抗/HTTP消息定界与请求走私.md)。
