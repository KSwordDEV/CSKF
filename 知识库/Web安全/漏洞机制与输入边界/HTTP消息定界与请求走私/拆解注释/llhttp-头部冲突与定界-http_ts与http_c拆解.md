# llhttp 头部冲突与定界：`http.ts` 与 `http.c` 拆解

- 原文件：`上游原文/llhttp/src/llhttp/http.ts`、`上游原文/llhttp/src/native/http.c`
- 固定提交：`485eb19ecd469c37e40e3d5ae444415c7c4b2eae`（2026-12-21T09:03:27Z）
- 行范围：`http.ts:596-630`、`710-770`、`783-799`；`http.c:37-113`
- 许可：MIT（`上游原文/llhttp/LICENSE`）
- 说明：以下为归档文件节选，代码语句保持原样；为排版删除了部分空行和英文注释，中文注释为本库补写，行号对应归档文件。llhttp 的状态机由 TypeScript DSL 生成 C，`http.ts` 是更易读的源定义，`http.c` 是 headers complete 之后的运行时决策。

## 1. 头部字段名先小写，再分派

`http.ts:590-594` 先把字段名转小写，再用 `SPECIAL_HEADERS` 选择需要特殊处理的字段：

```ts
n('header_field')
  .transform(p.transform.toLower())          // 字段名统一小写，后续比较不受大小写影响
  .select(SPECIAL_HEADERS, this.store('header_state', 'header_field_colon')) // 命中 CL/TE/Connection 等特殊头
  .otherwise(this.resetHeaderState('header_field_general')); // 其他字段走通用路径
```

这一步决定了 `Content-Length` 与 `Transfer-Encoding` 是否进入专门的状态。通用字段只做语法校验，不参与 body 定界；特殊字段会设置 `FLAGS.CONTENT_LENGTH`、`FLAGS.TRANSFER_ENCODING` 等标志位。

## 2. CL 与 TE 同现：默认直接报错

`http.ts:596-630` 的注释先引用 RFC 7230 §3.3.3，然后给出两个镜像检查：

```ts
const checkInvalidTransferEncoding = (otherwise: Node) => {
  return this.testFlags(FLAGS.CONTENT_LENGTH, {      // 已经见过 Content-Length？
    1: this.testLenientFlags(LENIENT_FLAGS.CHUNKED_LENGTH, {
      0: p.error(ERROR.INVALID_TRANSFER_ENCODING,
        'Transfer-Encoding can\'t be present with Content-Length'), // 默认：报错
    }).otherwise(otherwise),                          // 打开 lenient：放行
  }).otherwise(otherwise);
};

const checkInvalidContentLength = (otherwise: Node) => {
  return this.testFlags(FLAGS.TRANSFER_ENCODING, {    // 已经见过 Transfer-Encoding？
    1: this.testLenientFlags(LENIENT_FLAGS.CHUNKED_LENGTH, {
      0: p.error(ERROR.INVALID_CONTENT_LENGTH,
        'Content-Length can\'t be present with Transfer-Encoding'),  // 默认：报错
    }).otherwise(otherwise),
  }).otherwise(otherwise);
};
```

两个函数分别挂在 `onHeaderFieldComplete` 的 `HEADER_STATE.TRANSFER_ENCODING` 与 `HEADER_STATE.CONTENT_LENGTH` 分支（`http.ts:624-630`）。因此无论先出现哪个字段，第二个字段一完成就会触发检查。默认配置下，Node 不会进入“TE 覆盖 CL”的运行时路径，而是在头部阶段就返回解析错误。

`LENIENT_CHUNKED_LENGTH` 是给旧客户端或特殊部署的兼容开关；打开后检查被跳过，后续 `http.c` 的 `F_CHUNKED` 分支才会按 TE 处理。把 lenient 开关当作默认安全边界，会重新引入本文讨论的差异。

## 3. 重复 Content-Length：第二次直接报错

`http.ts:783-799`：

```ts
n('header_value_content_length_once')
  .otherwise(this.testFlags(FLAGS.CONTENT_LENGTH, {   // 第一次解析 CL 时 flag 为 0
    0: n('header_value_content_length'),              // 进入数字解析
  }, p.error(ERROR.UNEXPECTED_CONTENT_LENGTH, 'Duplicate Content-Length'))); // 已设置：重复

n('header_value_content_length')
  .select(NUM_MAP, this.mulAdd('content_length', {    // 逐位十进制累加，带溢出检查
    overflow: invalidContentLength('Content-Length overflow'),
    success: 'header_value_content_length',
  }))
  .otherwise(n('header_value_content_length_ws'));

n('header_value_content_length_ws')
  .match([ ' ', '\t' ], n('header_value_content_length_ws')) // 允许值尾空白
  .peek([ '\r', '\n' ],
    this.setFlag(FLAGS.CONTENT_LENGTH, 'header_value_otherwise')) // 行尾：置 flag
  .otherwise(invalidContentLength('Invalid character in Content-Length'));
```

要点：

- 第一次解析完才设置 `FLAGS.CONTENT_LENGTH`；第二次遇到同名字段时直接 `UNEXPECTED_CONTENT_LENGTH`。
- 数字逐位乘 10 累加，溢出单独报错；值尾允许空格/制表符，其他字符报 `Invalid character in Content-Length`。
- 该实现不接受“重复但相同”的 CL；RFC 9112 §6.3 第 5 条允许的逗号列表合并路径在这里没有生效。

## 4. Transfer-Encoding 的词法与顺序

`http.ts:710-770` 先处理多个 TE 字段的合并，再解析逗号列表：

```ts
const toTransferEncoding = this.unsetFlag(
  FLAGS.CHUNKED,
  'header_value_te_chunked');       // 新 TE 字段开始时先清掉 chunked 标志

const forbidAfterChunkedInRequest = (otherwise: Node) => {
  return this.load('type', {
    [TYPE.REQUEST]: this.testLenientFlags(LENIENT_FLAGS.TRANSFER_ENCODING, {
      0: span.headerValue.end().skipTo(
        p.error(ERROR.INVALID_TRANSFER_ENCODING, 'Invalid `Transfer-Encoding` header value')),
    }).otherwise(otherwise),        // 请求中 chunked 之后还有编码：默认报错
  }, otherwise);
};

n('header_value_te_chunked')
  .transform(p.transform.toLowerUnsafe())   // 值转小写，大小写不敏感
  .match('chunked', n('header_value_te_chunked_last'))
  .otherwise(n('header_value_te_token'));    // 不是 chunked：按 token 继续

n('header_value_te_chunked_last')
  .match([ ' ', '\t' ], n('header_value_te_chunked_last'))
  .peek([ '\r', '\n' ], this.update('header_state',
    HEADER_STATE.TRANSFER_ENCODING_CHUNKED, 'header_value_otherwise')) // 行尾：确认 chunked
  .peek(',', forbidAfterChunkedInRequest(n('header_value_te_chunked'))) // 逗号后还有编码
  .otherwise(n('header_value_te_token'));
```

`chunked` 必须是请求中的最后一个编码；`chunked, gzip` 会在 `forbidAfterChunkedInRequest` 处报错。`xchunked` 不会被 `match('chunked')` 命中，进入 token 路径，最终按未知编码处理。大小写变体 `Chunked` 先被 `toLowerUnsafe()` 归一化，因此可以接受。

## 5. headers complete 之后的定界分支

`http.c:37-113` 的 `llhttp__after_headers_complete` 按顺序判断：

```c
int llhttp__after_headers_complete(llhttp_t* parser, const char* p,
                                   const char* endp) {
  int hasBody;

  hasBody = parser->flags & F_CHUNKED || parser->content_length > 0;

  // 1. 协议升级 / CONNECT：暂停，把剩余字节交给上层
  if ((parser->upgrade && (parser->method == HTTP_CONNECT ||
                          (parser->flags & F_SKIPBODY) || !hasBody)) ||
      (parser->type == HTTP_RESPONSE && parser->status_code == 101)) {
    return 1;
  }

  // 2. 100 Continue：没有 body，消息完成
  if (parser->type == HTTP_RESPONSE && parser->status_code == 100) {
    return 0;
  }

  // 3. HEAD 响应、1xx、204、304：没有 body
  if (parser->flags & F_SKIPBODY ||
      (parser->type == HTTP_RESPONSE && (
        parser->status_code == 102 || parser->status_code == 103 ||
        parser->status_code == 204 || parser->status_code == 304))) {
    return 0;
  } else if (parser->flags & F_CHUNKED) {
    // 4. chunked：忽略 CL，进入 chunk_size_start
    return 2;
  } else if (parser->flags & F_TRANSFER_ENCODING) {
    if (parser->type == HTTP_REQUEST &&
        (parser->lenient_flags & LENIENT_CHUNKED_LENGTH) == 0 &&
        (parser->lenient_flags & LENIENT_TRANSFER_ENCODING) == 0) {
      // 5. 请求中的 TE 不是最终 chunked：400
      return 5;
    } else {
      // 6. 响应中的非最终 chunked：读到连接关闭
      return 4;
    }
  } else {
    if (!(parser->flags & F_CONTENT_LENGTH)) {
      if (!llhttp_message_needs_eof(parser)) {
        return 0;      // 请求没有 body，或响应不需要 EOF
      } else {
        return 4;      // 响应读到 EOF
      }
    } else if (parser->content_length == 0) {
      return 0;        // Content-Length: 0
    } else {
      return 3;        // 定长 body
    }
  }
}
```

返回值 `1` 的分支还会设置 `parser->upgrade`，把控制权交给上层；`return 5` 由调用方转换为 400 并关闭连接。默认配置下，CL+TE 到不了这里，因为头部阶段已经报错；只有 lenient 开关打开时，`F_CHUNKED` 与 `F_TRANSFER_ENCODING` 的组合才会走到第 4/6 分支。

## 6. 对检测与修复的含义

- 看到 `HPE_UNEXPECTED_CONTENT_LENGTH`、`HPE_INVALID_TRANSFER_ENCODING`、`HPE_INVALID_HEADER_TOKEN` 时，先区分是恶意探测、旧客户端兼容问题，还是代理改写导致的正常流量；不要只看单条错误。
- 严格拒绝 CL+TE 的实现不会产生“TE 覆盖 CL”的运行时差异，但仍可能被上游的宽松代理绕过；修复要放在转发链的每一条边界上。
- `LENIENT_CHUNKED_LENGTH`、`LENIENT_TRANSFER_ENCODING` 等开关会改变本文结论；核查生产配置时要把这些开关一并记录。

出处与许可见 [机制与源码拆解](../机制与源码拆解.md) 与 [来源说明](../../../../参考资料/来源说明/红队与对抗/HTTP消息定界与请求走私.md)。
