# 拆解注释 04：DOM、On-Demand 深度与查询边界

本篇围绕 simdjson 标签 `v5.5.0`（解引用提交 `a4d43ea3620344f64e058a896ed9c9237f57d924`）的输入填充、DOM 分配与文档流、On-Demand 迭代状态机、`validate()` 与单遍校验、路径遍历深度检查、`key_selector` 匹配限制、`raw_json_string` 语义以及 `minify`/`strip_comments` 接口，节选 27 处上游源码并逐段说明。所有行号均对应固定提交的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 simdjson、CMake、编译器或其任何依赖，未运行任何解析、构建或测试，结论未执行、未实测。

## 一、填充输入、DOM 分配与解析入口

### 1. 填充缓冲区的分配

原文件 `include/simdjson/padded_string-inl.h` L35-56：
```
inline char *allocate_padded_buffer(size_t length) noexcept {
  const size_t totalpaddedlength = length + SIMDJSON_PADDING;
  if(totalpaddedlength<length) {
    // overflow
    return nullptr;
  }
#ifdef FUZZING_BUILD_MODE_UNSAFE_FOR_PRODUCTION
  // avoid getting out of memory
  if (totalpaddedlength>(1UL<<20)) {
    return nullptr;
  }
#endif

  char *padded_buffer = new (std::nothrow) char[totalpaddedlength];
  if (padded_buffer == nullptr) {
    return nullptr;
  }
  // We write nulls in the padded region to avoid having uninitialized
  // content which may trigger warning for some sanitizers
  std::memset(padded_buffer + length, 0, totalpaddedlength - length);
  return padded_buffer;
} // allocate_padded_buffer()
```

`allocate_padded_buffer(length)` 计算 `totalpaddedlength = length + SIMDJSON_PADDING`，若相加回绕则返回 `nullptr` 以报告溢出；在 fuzzing 构建下还会把总长限制在 1 MiB 以内。随后用 `new (std::nothrow)` 分配，失败返回 `nullptr`，成功则把 `length` 之后的 `SIMDJSON_PADDING` 字节全部置 0。这个函数是 `padded_string` 各构造与加载路径的公共分配器，返回原始指针由调用方负责释放；注释强调调用方必须检查空指针。置零 padding 主要是为了避免 sanitizer 报告未初始化读取，并不是解析语义所必需。

### 2. document::allocate 的容量与溢出检查

原文件 `include/simdjson/dom/document-inl.h` L28-65：
```
simdjson_warn_unused
inline error_code document::allocate(size_t capacity, const buffer_allocator *allocator) noexcept {
  if (capacity == 0) {
    string_buf.reset();
    tape.reset();
    allocated_capacity = 0;
    return SUCCESS;
  }
  if (capacity > SIMDJSON_MAXSIZE_BYTES) {
    return CAPACITY;
  }

  // a pathological input like "[[[[..." would generate capacity tape elements, so
  // need a capacity of at least capacity + 1, but it is also possible to do
  // worse with "[7,7,7,7,6,7,7,7,6,7,7,6,[7,7,7,7,6,7,7,7,6,7,7,6,7,7,7,7,7,7,6"
  //where capacity + 1 tape elements are
  // generated, see issue https://github.com/simdjson/simdjson/issues/345
  if(capacity + 3 < capacity) {
    return CAPACITY; // overflow, only happen on legacy 32-bit systems with very large capacity
  }
  size_t tape_capacity = SIMDJSON_ROUNDUP_N(capacity + 3, 64);
  // a document with only zero-length strings... could have capacity/3 string
  // and we would need capacity/3 * 5 bytes on the string buffer
  if(5 * (capacity / 3) + SIMDJSON_PADDING < SIMDJSON_PADDING) {
    return CAPACITY; // overflow, only happen on legacy 32-bit systems with very large capacity
  }
  size_t string_capacity = SIMDJSON_ROUNDUP_N(5 * (capacity / 3) + SIMDJSON_PADDING, 64);
  if(!string_buf.allocate(string_capacity, allocator) || !tape.allocate(tape_capacity, allocator)) {
    allocated_capacity = 0;
    string_buf.reset();
    tape.reset();
    return MEMALLOC;
  }
  // Technically the allocated_capacity might be larger than capacity
  // so the next line is pessimistic.
  allocated_capacity = capacity;
  return SUCCESS;
}
```

`document::allocate(capacity, allocator)` 对 `capacity == 0` 重置 `string_buf`、`tape` 并把 `allocated_capacity` 置 0；对超过 `SIMDJSON_MAXSIZE_BYTES` 的容量返回 `CAPACITY`。磁带容量取 `ROUNDUP_N(capacity + 3, 64)`，注释引用 issue 345 说明某些病态输入会让磁带元素比容量多几个；字符串缓冲容量取 `ROUNDUP_N(5 * (capacity / 3) + SIMDJSON_PADDING, 64)`，对应“全是零长度字符串时每 3 字节容量需要 5 字节字符串条目”的最坏估算。两处都先检查加法回绕，任一分配失败都会把两个缓冲区重置并把容量清零后返回 `MEMALLOC`，避免留下半分配状态。

### 3. parse_many 的右值删除重载与 allocate 文档

原文件 `include/simdjson/dom/parser.h` L584-600：
```
  /** @private An rvalue input is destroyed at the end of the full-expression, while
   * the returned document_stream only holds a pointer to it: iterating the stream would
   * then read freed memory. These deleted overloads also catch a std::string_view
   * argument, which would otherwise convert implicitly to a padded_string temporary. */
  inline simdjson_result<document_stream> parse_many(const std::string &&s, size_t batch_size, stream_format format) = delete;// unsafe
  /** @private @overload parse_many(const std::string &&s, size_t batch_size, stream_format format) */
  inline simdjson_result<document_stream> parse_many(const padded_string &&s, size_t batch_size, stream_format format) = delete;// unsafe

  /**
   * Ensure this parser has enough memory to process JSON documents up to `capacity` bytes in length
   * and `max_depth` depth.
   *
   * @param capacity The new capacity.
   * @param max_depth The new max_depth. Defaults to DEFAULT_MAX_DEPTH.
   * @return The error, if there is one.
   */
  simdjson_warn_unused inline error_code allocate(size_t capacity, size_t max_depth = DEFAULT_MAX_DEPTH) noexcept;
```

`parse_many(std::string &&, ...)` 与 `parse_many(padded_string &&, ...)` 被显式声明为 `= delete`；注释解释右值输入在完整表达式结束时销毁，而返回的 `document_stream` 只保存指向它的指针，迭代时会读到已释放内存，删除重载同时拦截会隐式转换为临时 `padded_string` 的 `std::string_view` 实参。紧随其后的 `allocate(capacity, max_depth = DEFAULT_MAX_DEPTH)` 文档说明其作用是确保解析器有足够内存处理该容量和深度的文档。该头文件还在 28 行附近注明 DOM 解析器不是线程安全的。

### 4. padded_string_view 的 padding 检查与 parse_unpadded

原文件 `include/simdjson/dom/parser-inl.h` L192-207：
```
simdjson_inline simdjson_result<element> parser::parse(const padded_string_view &v) & noexcept {
  if (!v.has_sufficient_padding()) { return INSUFFICIENT_PADDING; }
  padded_string_view json(v);
  json.use_trailing_whitespace_as_padding();
  return parse(json.data(), json.length(), false);
}

inline simdjson_result<element> parser::parse_unpadded(const uint8_t *buf, size_t len) & noexcept {
  return parse_into_document_unpadded(doc, buf, len);
}
simdjson_inline simdjson_result<element> parser::parse_unpadded(const char *buf, size_t len) & noexcept {
  return parse_unpadded(reinterpret_cast<const uint8_t *>(buf), len);
}
simdjson_inline simdjson_result<element> parser::parse_unpadded(std::string_view s) & noexcept {
  return parse_unpadded(reinterpret_cast<const uint8_t *>(s.data()), s.size());
}
```

`parse(const padded_string_view &v)` 先检查 `v.has_sufficient_padding()`，不足直接返回 `INSUFFICIENT_PADDING`；否则复制视图、调用 `use_trailing_whitespace_as_padding()` 并把长度、指针交给更底层的 `parse`。随后三个 `parse_unpadded` 重载分别接收 `const uint8_t *`、`const char *`、`std::string_view`，统一转给 `parse_into_document_unpadded(doc, buf, len)`。这段把“带 padding 的可信视图”和“完全无 padding、走边界安全路径”分开，前者在 padding 不足时立刻拒绝，后者不要求 padding。

### 5. parse_many 的批大小、BOM 与数组剥离

原文件 `include/simdjson/dom/parser-inl.h` L228-253：
```
inline simdjson_result<document_stream> parser::parse_many(const uint8_t *buf, size_t len, size_t batch_size, stream_format format) noexcept {
  if(batch_size < MINIMAL_BATCH_SIZE) { batch_size = MINIMAL_BATCH_SIZE; }
  if((len >= 3) && (std::memcmp(buf, "\xEF\xBB\xBF", 3) == 0)) {
    buf += 3;
    len -= 3;
  }
  if (format == stream_format::comma_delimited_array) {
    // Strip leading JSON whitespace.
    while (len > 0 && (buf[0] == ' ' || buf[0] == '\t' || buf[0] == '\n' || buf[0] == '\r')) {
      buf++; len--;
    }
    // Expect the opening '['.
    if (len == 0 || buf[0] != '[') { return TAPE_ERROR; }
    buf++; len--;
    // Strip trailing JSON whitespace.
    while (len > 0 && (buf[len-1] == ' ' || buf[len-1] == '\t' || buf[len-1] == '\n' || buf[len-1] == '\r')) {
      len--;
    }
    // Expect the closing ']'.
    if (len == 0 || buf[len-1] != ']') { return TAPE_ERROR; }
    len--;
    // Fall through to comma_delimited over the array contents.
    format = stream_format::comma_delimited;
  }
  return document_stream(*this, buf, len, batch_size, format);
}
```

`parse_many(buf, len, batch_size, format)` 先把小于 `MINIMAL_BATCH_SIZE` 的批大小提升到下限；若输入以 UTF-8 BOM `EF BB BF` 开头则跳过 3 字节。格式为 `comma_delimited_array` 时，它先剥离首部 JSON 空白，要求下一字节是 `[`，剥离尾部空白后要求末字节是 `]`，任何一步不满足都返回 `TAPE_ERROR`；成功后切向 `comma_delimited` 并把剩余区间交给 `document_stream`。同文件 209–226 行的各重载最终都汇聚到这里，`padded_string_view` 版本同样先检查 padding。

### 6. ensure_capacity 与 set_max_capacity

原文件 `include/simdjson/dom/parser-inl.h` L314-342：
```
inline error_code parser::ensure_capacity(document& target_document, size_t desired_capacity) noexcept {
  // 1. It is wasteful to allocate a document and a parser for documents spanning less than MINIMAL_DOCUMENT_CAPACITY bytes.
  // 2. If we allow desired_capacity = 0 then it is possible to exit this function with implementation == nullptr.
  if(desired_capacity < MINIMAL_DOCUMENT_CAPACITY) { desired_capacity = MINIMAL_DOCUMENT_CAPACITY; }
  // If we don't have enough capacity, (try to) automatically bump it.
  // If the document needs allocation, do it too.
  // Both in one if statement to minimize unlikely branching.
  //
  // Note: we must make sure that this function is called if capacity() == 0. We do so because we
  // ensure that desired_capacity > 0.
  if (simdjson_unlikely(capacity() < desired_capacity || target_document.capacity() < desired_capacity)) {
    if (desired_capacity > max_capacity()) {
      return error = CAPACITY;
    }
    error_code err1 = target_document.capacity() < desired_capacity ? target_document.allocate(desired_capacity, _allocator) : SUCCESS;
    error_code err2 = capacity() < desired_capacity ? allocate(desired_capacity, max_depth()) : SUCCESS;
    if(err1 != SUCCESS) { return error = err1; }
    if(err2 != SUCCESS) { return error = err2; }
  }
  return SUCCESS;
}

simdjson_inline void parser::set_max_capacity(size_t max_capacity) noexcept {
  if(max_capacity > MINIMAL_DOCUMENT_CAPACITY) {
    _max_capacity = max_capacity;
  } else {
    _max_capacity = MINIMAL_DOCUMENT_CAPACITY;
  }
}
```

`ensure_capacity(target_document, desired_capacity)` 先把低于 `MINIMAL_DOCUMENT_CAPACITY` 的期望容量提升到该下限，避免出现 `implementation == nullptr` 或为极小文档分配的开销；当解析器容量或目标文档容量不足时，先检查是否超过 `max_capacity()`，超过即返回 `CAPACITY`，否则分别调用 `target_document.allocate` 与解析器 `allocate`，任一错误都回写 `error` 并返回。`set_max_capacity` 在传入值大于 `MINIMAL_DOCUMENT_CAPACITY` 时采用该值，否则强制设为该下限，因此最大容量不能设置到比最小文档容量更小。

## 二、文档流批次边界

### 7. truncated_bytes 与 bounded batch 判定

原文件 `include/simdjson/dom/document_stream-inl.h` L348-384：
```
inline size_t document_stream::truncated_bytes() const noexcept {
  // Stage 1 returns EMPTY on zero-length input before it writes the index
  // sentinels read below, so they would still hold a previous stream's values.
  if (len == 0) { return 0; }
  if(error == CAPACITY) { return len - batch_start; }
  return parser->implementation->structural_indexes[parser->implementation->n_structural_indexes] - parser->implementation->structural_indexes[parser->implementation->n_structural_indexes + 1];
}

inline size_t document_stream::next_batch_start() const noexcept {
  return batch_start + parser->implementation->structural_indexes[parser->implementation->n_structural_indexes];
}

// Stage 1 cuts the batch after the last document that looks complete, and
// leaves a sentinel structural index past it: stage 2 validates the documents,
// and stops an invalid one at the sentinel because the byte there cannot
// continue a document. That byte is not part of the batch, though: it is the
// start of the next document, padding (which the caller need not initialize)
// or the `]` that comma_delimited_array strips. When it is ',', ':', ']' or
// '}', or when the batch ends where a value is expected, an invalid document
// such as `[2` (before a truncated `[["`) could be accepted and run past the
// batch, into stale indexes such as the quote of an unclosed string, and so
// past the buffer. Stage 2 then walks this batch with an explicit bound (see
// load_stage2). Other batches keep the unchecked walk.
//
// set_bounded_batch() makes that decision for the batch stage 1 just indexed.
// Out of line: it runs once per batch, and inlined it would weigh on next().
simdjson_never_inline void set_bounded_batch(internal::dom_parser_implementation &impl, const uint8_t *batch) noexcept {
  bool bounded = false;
  const uint32_t n = impl.n_structural_indexes;
  if (n > 0) {
    const uint8_t next = batch[impl.structural_indexes[n]];
    const uint8_t last = batch[impl.structural_indexes[n - 1]];
    bounded = next == ',' || next == ':' || next == ']' || next == '}' ||
              last == ',' || last == ':' || last == '[' || last == '{';
  }
  impl._bounded_batch = bounded;
}
```

`truncated_bytes()` 在 `len == 0` 时直接返回 0，注释说明 stage 1 对空输入会在写哨兵前返回 `EMPTY`，此时哨兵可能仍是上一个流的值；错误为 `CAPACITY` 时返回 `len - batch_start`；其他情况返回两个哨兵结构索引之差。`set_bounded_batch` 决定当前批次是否要用显式上界的 stage 2：若批次下一个字节是 `,`、`:`、`]`、`}`，或批次最后一个结构字符是 `,`、`:`、`[`、`{`，就置 `_bounded_batch = true`。注释解释若不做限制，`[2` 这类无效文档可能越过批次末尾继续读入陈旧索引甚至 padding，因此这类边界必须切换到带界限的解析。

### 8. run_stage1 的模式选择

原文件 `include/simdjson/dom/document_stream-inl.h` L390-426：
```
inline error_code document_stream::run_stage1(dom::parser &p, size_t _batch_start) noexcept {
  size_t remaining = len - _batch_start;
  stage1_mode mode;
  size_t batch_len;
  if (remaining <= batch_size) {
    // Final batch
    switch (format) {
      case stream_format::json_sequence:
        mode = stage1_mode::json_sequence_final;
        break;
      case stream_format::comma_delimited:
        mode = stage1_mode::comma_delimited_final;
        break;
      default:
        mode = stage1_mode::streaming_final;
        break;
    }
    batch_len = remaining;
  } else {
    // Partial batch
    switch (format) {
      case stream_format::json_sequence:
        mode = stage1_mode::json_sequence_partial;
        break;
      case stream_format::comma_delimited:
        mode = stage1_mode::comma_delimited_partial;
        break;
      default:
        mode = stage1_mode::streaming_partial;
        break;
    }
    batch_len = batch_size;
  }
  error_code err = p.implementation->stage1(&buf[_batch_start], batch_len, mode);
  if (!err) { set_bounded_batch(*p.implementation, &buf[_batch_start]); }
  return err;
}
```

`run_stage1` 先算剩余字节 `len - _batch_start`；若剩余不超过 `batch_size` 则使用同一批的 final 模式，否则使用 partial 模式，并分别按 `json_sequence`、`comma_delimited` 或默认格式映射到 `json_sequence_final/partial`、`comma_delimited_final/partial`、`streaming_final/partial`。`batch_len` 在 final 模式下为剩余长度，在 partial 模式下为 `batch_size`。随后调用 `implementation->stage1(&buf[_batch_start], batch_len, mode)`，若无错误则调用 `set_bounded_batch`；出错则直接返回错误而不设置 bounded 标志。

## 三、On-Demand 解析器与单遍校验

### 9. 批大小默认值与下限

原文件 `include/simdjson/generic/ondemand/parser.h` L21-30：
```
static constexpr size_t DEFAULT_BATCH_SIZE = 1000000;
/**
 * Some adversary might try to set the batch size to 0 or 1, which might cause problems.
 * We set a minimum of 32B since anything else is highly likely to be an error. In practice,
 * most users will want a much larger batch size.
 *
 * All non-negative MINIMAL_BATCH_SIZE values should be 'safe' except that, obviously, no JSON
 * document can ever span 0 or 1 byte and that very large values would create memory allocation issues.
 */
static constexpr size_t MINIMAL_BATCH_SIZE = 32;
```

`DEFAULT_BATCH_SIZE` 为 1,000,000 字节，注释提示未来版本可能调整；`MINIMAL_BATCH_SIZE` 为 32 字节，注释说明批大小为 0 或 1 容易出问题，实际上多数调用方应使用远大于下限的批大小，同时所有非负下限值在原则上都安全，只是过大值会导致内存分配压力。这两个常量在 `iterate_many` 与 `document_stream` 构造中共同决定批次窗口，静态审计批处理行为时要看调用方是否传入了过小的批大小以及实际被提升到的下限。

### 10. iterate 的校验范围、生命周期与 padding 契约

原文件 `include/simdjson/generic/ondemand/parser.h` L54-117：
```
  /**
   * Start iterating an on-demand JSON document.
   *
   *   ondemand::parser parser;
   *   document doc = parser.iterate(json);
   *
   * It is expected that the content is a valid UTF-8 file, containing a valid JSON document.
   * Otherwise the iterate method may return an error. In particular, the whole input should be
   * valid: we do not attempt to tolerate incorrect content either before or after a JSON
   * document. If there is a UTF-8 BOM, the parser skips it.
   *
   * ### IMPORTANT: Validate what you use
   *
   * Calling iterate on an invalid JSON document may not immediately trigger an error. The call to
   * iterate does not parse and validate the whole document.
   *
   * ### IMPORTANT: Buffer Lifetime
   *
   * Because parsing is done while you iterate, you *must* keep the JSON buffer around at least as
   * long as the document iteration.
   *
   * ### IMPORTANT: Document Lifetime
   *
   * Only one iteration at a time can happen per parser, and the parser *must* be kept alive during
   * iteration to ensure intermediate buffers can be accessed. Any document must be destroyed before
   * you call parse() again or destroy the parser.
   *
   * ### REQUIRED: Buffer Padding
   *
   * The buffer must have at least SIMDJSON_PADDING extra allocated bytes. It does not matter what
   * those bytes are initialized to, as long as they are allocated. These bytes will be read: if you
   * using a sanitizer that verifies that no uninitialized byte is read, then you should initialize the
   * SIMDJSON_PADDING bytes to avoid runtime warnings.
   *
   * ### std::string references
   *
   * If you pass a mutable std::string reference (std::string&), the parser will seek to extend
   * its capacity to SIMDJSON_PADDING bytes beyond the end of the string.
   *
   * Whenever you pass an std::string reference, the parser will access the bytes beyond the end of
   * the string but before the end of the allocated memory (std::string::capacity()).
   * If you are using a sanitizer that checks for reading uninitialized bytes or std::string's
   * container-overflow checks, you may encounter sanitizer warnings.
   * You can safely ignore these warnings. Or you can call simdjson::pad(std::string&) to pad the
   * string with SIMDJSON_PADDING spaces: this function returns a simdjson::padding_string_view
   * which can be be passed to the parser's iterate function:
   *
   *    std::string json = R"({ "foo": 1 } { "foo": 2 } { "foo": 3 } )";
   *    document doc = parser.iterate(simdjson::pad(json));
   *
   * @param json The JSON to parse.
   * @param len The length of the JSON.
   * @param capacity The number of bytes allocated in the JSON (must be at least len+SIMDJSON_PADDING).
   *
   * @return The document, or an error:
   *         - INSUFFICIENT_PADDING if the input has less than SIMDJSON_PADDING extra bytes.
   *         - MEMALLOC if realloc_if_needed the parser does not have enough capacity, and memory
   *           allocation fails.
   *         - EMPTY if the document is all whitespace.
   *         - UTF8_ERROR if the document is not valid UTF-8.
   *         - UNESCAPED_CHARS if a string contains control characters that must be escaped
   *         - UNCLOSED_STRING if there is an unclosed string in the document.
   */
  simdjson_warn_unused simdjson_result<document> iterate(padded_string_view json) & noexcept;
```

这段文档列出 On-Demand 的四个使用前提：只校验用到的部分（“Validate what you use”），所以非法文档可能在 `iterate` 时不立即报错；输入缓冲区必须活得比迭代久；同一解析器同一时刻只能有一个迭代，文档必须在下次 `parse` 或析构解析器前销毁；输入必须预留 `SIMDJSON_PADDING` 字节，内容可以任意但不读取未定义会被 sanitizer 警告。对可变 `std::string` 引用，文档说解析器会尝试把容量扩到末尾再加 64 字节，sanitizer 可能因访问 `capacity()` 内未初始化字节报警；也可以先调用 `simdjson::pad` 再 `iterate`。最后一行列出 `INSUFFICIENT_PADDING`、`MEMALLOC`、`EMPTY`、`UTF8_ERROR`、`UNESCAPED_CHARS`、`UNCLOSED_STRING` 等返回错误。

### 11. max_depth 文档与 DEVELOPMENT_CHECKS 的关系

原文件 `include/simdjson/generic/ondemand/parser.h` L359-393：
```
  /**
   * The maximum depth of this parser (the most deeply nested objects and arrays it can process).
   * This parameter is only relevant when the macro SIMDJSON_DEVELOPMENT_CHECKS is set to true.
   * The document's instance current_depth() method should be used to monitor the parsing
   * depth and limit it if desired.
   */
  simdjson_pure simdjson_inline size_t max_depth() const noexcept;

  /**
   * Route the allocation of the buffers that grow with the largest document
   * (the string buffer and the structural indexes) through a buffer_allocator.
   * nullptr, the default, uses new[]. The allocator must outlive the parser.
   *
   * Buffers that the parser already holds keep the allocator that allocated
   * them until the parser grows them, so set the allocator before the first
   * document or the first call to allocate(). A failed allocation makes the
   * parser return MEMALLOC and leaves its buffers as they were.
   */
  simdjson_inline void set_allocator(const buffer_allocator *allocator) noexcept;
  /** The buffer_allocator set by set_allocator(), or nullptr. */
  simdjson_pure simdjson_inline const buffer_allocator *get_allocator() const noexcept;

  /**
   * Ensure this parser has enough memory to process JSON documents up to `capacity` bytes in length
   * and `max_depth` depth.
   *
   * The max_depth parameter is only relevant when the macro SIMDJSON_DEVELOPMENT_CHECKS is set to true.
   * The document's instance current_depth() method should be used to monitor the parsing
   * depth and limit it if desired.
   *
   * @param capacity The new capacity.
   * @param max_depth The new max_depth. Defaults to DEFAULT_MAX_DEPTH.
   * @return The error, if there is one.
   */
  simdjson_warn_unused error_code allocate(size_t capacity, size_t max_depth=DEFAULT_MAX_DEPTH) noexcept;
```

`max_depth()` 的文档明确写着：该参数只在宏 `SIMDJSON_DEVELOPMENT_CHECKS` 为真时相关，建议调用方用文档实例的 `current_depth()` 自行监控并限制解析深度。`set_allocator` 文档说明缓冲区分配器必须在首次文档或首次 `allocate()` 前设置，失败分配返回 `MEMALLOC` 并保持原缓冲不变。`allocate(capacity, max_depth = DEFAULT_MAX_DEPTH)` 再次重复同一限制。这一点与 DOM 解析器路径形成对比：DOM 每进入一层容器都会无条件比较 `max_depth()`，而 On-Demand 的懒迭代路径主要靠开发检查或调用方自己用 `current_depth()` 防御深度失控。

### 12. On-Demand parser::allocate 的检查与回滚

原文件 `include/simdjson/generic/ondemand/parser-inl.h` L24-66：
```
simdjson_warn_unused simdjson_inline error_code parser::allocate(size_t new_capacity, size_t new_max_depth) noexcept {
  // Reject an invalid depth before touching anything, as the implementation
  // would: a failed allocate() leaves the parser as it was.
  if (new_max_depth == 0 || new_max_depth > SIMDJSON_MAX_DEPTH) { return CAPACITY; }
  if (new_capacity > max_capacity()) { return CAPACITY; }
  if (string_buf && new_capacity <= capacity() && new_max_depth <= max_depth()) { return SUCCESS; }

  // string_capacity copied from document::allocate
  if (5 * (new_capacity / 3) + SIMDJSON_PADDING < SIMDJSON_PADDING) {
    return CAPACITY; // overflow, only happen on legacy 32-bit systems with very large capacity
  }
  size_t string_capacity = SIMDJSON_ROUNDUP_N(5 * (new_capacity / 3) + SIMDJSON_PADDING, 64);
  simdjson::internal::allocated_array<uint8_t> new_string_buf;
  if (!new_string_buf.allocate(string_capacity, _allocator)) { return MEMALLOC; }
#if SIMDJSON_DEVELOPMENT_CHECKS
  std::unique_ptr<token_position[]> new_start_positions(new (std::nothrow) token_position[new_max_depth]);
  if (!new_start_positions) { return MEMALLOC; }
  // There is at most one structural index per byte.
  const size_t new_string_reads_size = new_capacity + 1;
  std::unique_ptr<uint32_t[]> new_string_reads(new (std::nothrow) uint32_t[new_string_reads_size]());
  if (!new_string_reads) { return MEMALLOC; }
#endif
  if (!implementation) {
    error_code err = simdjson::get_active_implementation()->create_dom_parser_implementation(0, new_max_depth, implementation);
    if (err) {
      implementation.reset();
      return err;
    }
  }
  implementation->allocator = _allocator;
  error_code err = implementation->allocate(new_capacity, new_max_depth);
  if (err) { return err; }
  string_buf = std::move(new_string_buf);
#if SIMDJSON_DEVELOPMENT_CHECKS
  start_positions = std::move(new_start_positions);
  string_reads = std::move(new_string_reads);
  string_reads_size = new_string_reads_size;
  string_pass = 1;
#endif
  _capacity = new_capacity;
  _max_depth = new_max_depth;
  return SUCCESS;
}
```

`allocate(new_capacity, new_max_depth)` 在触碰任何状态前先拒绝 `new_max_depth == 0` 或大于 `SIMDJSON_MAX_DEPTH` 的请求，也拒绝超过 `max_capacity()` 的容量，两者都返回 `CAPACITY`；若现有字符串缓冲已存在且新容量、新深度都不超过当前值则直接返回 `SUCCESS`。字符串缓冲容量同样按 `ROUNDUP_N(5 * (new_capacity / 3) + SIMDJSON_PADDING, 64)` 计算；开启 `SIMDJSON_DEVELOPMENT_CHECKS` 时额外分配长度 `new_max_depth` 的 `token_position` 数组与 `new_capacity + 1` 的 `string_reads` 数组。接着首次分配时通过当前激活实现创建 `dom_parser_implementation`，再调用其 `allocate`；只有全部成功后才提交 `string_buf`、`_capacity`、`_max_depth` 等成员，失败保留原状态。

### 13. iterate 的 padding、BOM、分配与 stage 1

原文件 `include/simdjson/generic/ondemand/parser-inl.h` L82-100：
```
simdjson_warn_unused simdjson_inline simdjson_result<document> parser::iterate(padded_string_view json) & noexcept {
  if (!json.has_sufficient_padding()) { return INSUFFICIENT_PADDING; }
  json.use_trailing_whitespace_as_padding();

  json.remove_utf8_bom();
  _document_len = json.length();

  // Allocate if needed
  if (capacity() < json.length() || !string_buf) {
    SIMDJSON_TRY( allocate(json.length(), max_depth()) );
  }

  // Run stage 1.
  SIMDJSON_TRY( implementation->stage1(reinterpret_cast<const uint8_t *>(json.data()), json.length(), stage1_mode::regular) );
#if SIMDJSON_ALLOW_TRAILING_COMMAS
  drop_trailing_commas(reinterpret_cast<const uint8_t *>(json.data()));
#endif
  return document::start({ reinterpret_cast<const uint8_t *>(json.data()), this });
}
```

`iterate(padded_string_view)` 先检查 `has_sufficient_padding()`，不足返回 `INSUFFICIENT_PADDING`；调用 `use_trailing_whitespace_as_padding()` 并 `remove_utf8_bom()`，记录去除 BOM 后的 `_document_len`。若解析器当前容量不足或字符串缓冲为空，则按当前 `max_depth()` 分配。随后调用 `implementation->stage1(..., stage1_mode::regular)`；若开启 `SIMDJSON_ALLOW_TRAILING_COMMAS` 还在 stage 1 后执行 `drop_trailing_commas`。最后返回 `document::start` 构造的文档。这一步只完成结构索引与整体 UTF-8、未转义控制字符、未闭合字符串等检查，并不执行 stage 2 建磁带。

### 14. 不完整 JSON 容忍入口与不完整容器标记

原文件 `include/simdjson/generic/ondemand/parser-inl.h` L132-156：
```
#ifdef SIMDJSON_EXPERIMENTAL_ALLOW_INCOMPLETE_JSON
simdjson_warn_unused simdjson_inline simdjson_result<document> parser::iterate_allow_incomplete_json(padded_string_view json) & noexcept {
  if (!json.has_sufficient_padding()) { return INSUFFICIENT_PADDING; }
  json.use_trailing_whitespace_as_padding();

  json.remove_utf8_bom();
  _document_len = json.length();

  // Allocate if needed
  if (capacity() < json.length() || !string_buf) {
    SIMDJSON_TRY( allocate(json.length(), max_depth()) );
  }

  // Run stage 1.
  const simdjson::error_code err = implementation->stage1(reinterpret_cast<const uint8_t *>(json.data()), json.length(), stage1_mode::regular);
  if (err) {
    if (err != UNCLOSED_STRING)
      return err;
  }
  SIMDJSON_TRY( end_incomplete_json(json) );
  const uint8_t *buf = reinterpret_cast<const uint8_t *>(json.data());
  const uint8_t first = buf[implementation->structural_indexes[0]];
  const bool lone_container = implementation->n_structural_indexes == 1 && (first == '{' || first == '[');
  return document::start({ buf, this, !lone_container });
}
```

`iterate_allow_incomplete_json` 只在实验宏 `SIMDJSON_EXPERIMENTAL_ALLOW_INCOMPLETE_JSON` 下可用。它与 `iterate` 一样检查 padding、去除 BOM、按需分配，但 stage 1 返回错误时只放行 `UNCLOSED_STRING`，其他错误（包括 `UTF8_ERROR`、`UNESCAPED_CHARS`）仍立即返回。随后调用 `end_incomplete_json` 修正末尾索引，并读取首个结构字符判断是否只有一个 `{` 或 `[` 的“孤立容器”，把 `!lone_container` 作为第三个参数传给 `document::start`。这意味着不完整模式并非跳过校验，而是在确认前面错误已暴露后再允许末尾截断。

### 15. end_incomplete_json 的尾部定位与 padding 耗尽

原文件 `include/simdjson/generic/ondemand/parser-inl.h` L162-185：
```
simdjson_warn_unused simdjson_inline error_code parser::end_incomplete_json(padded_string_view json) noexcept {
  const uint8_t *buf = reinterpret_cast<const uint8_t *>(json.data());
  const size_t len = json.length();
  uint32_t *indexes = implementation->structural_indexes.get();
  uint32_t n = implementation->n_structural_indexes;
  while (n > 1) {
    const uint8_t last = buf[indexes[n - 1]];
    if (last != ',' && last != ':' && last != '[' && last != '{') { break; }
    n--;
  }
  implementation->n_structural_indexes = n;
  indexes[n] = uint32_t(len);
  indexes[n + 1] = uint32_t(len);
  indexes[n + 2] = 0;
  const uint8_t first = buf[indexes[0]];
  if (n == 1 && first != '{' && first != '[') { return SUCCESS; }
  if (simdjson_likely(can_end_incomplete_json(buf[len]))) { return SUCCESS; }
  size_t end = len + 1;
  while (end < len + SIMDJSON_PADDING && !can_end_incomplete_json(buf[end])) { end++; }
  if (end == len + SIMDJSON_PADDING) { return INSUFFICIENT_PADDING; }
  indexes[n] = uint32_t(end);
  indexes[n + 1] = uint32_t(end);
  return SUCCESS;
}
```

`end_incomplete_json` 从结构索引末尾向前循环，去掉尾部连续的 `,`、`:`、`[`、`{`，把 `n` 调整为新的结构索引数并写入 `<len>`、`<len>`、0 三个哨兵。若 `n == 1` 且首个结构不是 `{` 或 `[` 则返回 `SUCCESS`；若 `buf[len]` 已经是可结束不完整 JSON 的字符（`can_end_incomplete_json`：不是引号、逗号、`]`、`}`）也返回成功。否则从 `len + 1` 开始在 padding 范围内向后寻找第一个可结束字符并把哨兵改写为该偏移；若走满 `SIMDJSON_PADDING` 仍未找到，返回 `INSUFFICIENT_PADDING`。可结束字符集合排除了 `]`、`}` 等，防止把不完整输入误判为已经闭合。

### 16. 单遍校验器的容器深度检查

原文件 `include/simdjson/generic/ondemand/parser-inl.h` L376-400：
```
container_start:
  p++;
  SIMDJSON_ONE_PASS_WHITESPACE();
  // As in DOM, an empty container does not count toward the maximal depth.
  if (*p == c + 2) {
    p++;
    if (c == '[') {
      SIMDJSON_ONE_PASS_CALL(visitor.on_array_start());
      SIMDJSON_ONE_PASS_CALL(visitor.on_array_end(0));
    } else {
      SIMDJSON_ONE_PASS_CALL(visitor.on_object_start());
      SIMDJSON_ONE_PASS_CALL(visitor.on_object_end(0));
    }
    if (depth == 0) { goto document_end; }
    if (p == end) { return TAPE_ERROR; }
    goto value_end;
  }
  if (++depth >= max_depth()) { return TAPE_ERROR; }
  stack[depth] = 1;
  if (c == '[') {
    stack[depth] |= ARRAY_BIT;
    SIMDJSON_ONE_PASS_CALL(visitor.on_array_start());
    goto value;
  }
  SIMDJSON_ONE_PASS_CALL(visitor.on_object_start());
```

这是 `visit_one_pass` 的容器开始部分：读到 `{` 或 `[` 后先跳过空白，如果下一个字节就是对应闭括号，则按空容器处理不计深度，回调开始与结束并跳到值结束；否则执行 `if (++depth >= max_depth()) { return TAPE_ERROR; }`，把 `stack[depth]` 置为 1 并按数组或对象继续。注意与 DOM `json_iterator` 返回 `DEPTH_ERROR` 不同，单遍校验器在超过 `max_depth()` 时返回 `TAPE_ERROR`；这属于不同校验入口对同一错误的码值差异。空容器不计数这一规则与 DOM 路径一致。

### 17. iterate_many 的 BOM 与数组剥离

原文件 `include/simdjson/generic/ondemand/parser-inl.h` L509-533：
```
inline simdjson_result<document_stream> parser::iterate_many(const uint8_t *buf, size_t len, size_t batch_size, stream_format format) noexcept {
  if(batch_size < MINIMAL_BATCH_SIZE) { batch_size = MINIMAL_BATCH_SIZE; }
  if((len >= 3) && (std::memcmp(buf, "\xEF\xBB\xBF", 3) == 0)) {
    buf += 3;
    len -= 3;
  }
  if (format == stream_format::comma_delimited_array) {
    // Strip leading JSON whitespace.
    while (len > 0 && (buf[0] == ' ' || buf[0] == '\t' || buf[0] == '\n' || buf[0] == '\r')) {
      buf++; len--;
    }
    // Expect the opening '['.
    if (len == 0 || buf[0] != '[') { return TAPE_ERROR; }
    buf++; len--;
    // Strip trailing JSON whitespace.
    while (len > 0 && (buf[len-1] == ' ' || buf[len-1] == '\t' || buf[len-1] == '\n' || buf[len-1] == '\r')) {
      len--;
    }
    // Expect the closing ']'.
    if (len == 0 || buf[len-1] != ']') { return TAPE_ERROR; }
    len--;
    // Fall through to comma_delimited over the array contents.
    format = stream_format::comma_delimited;
  }
  return document_stream(*this, buf, len, batch_size, false, format);
```

`iterate_many` 与 DOM 的 `parse_many` 采用同样的前置处理：批大小不足 `MINIMAL_BATCH_SIZE` 就提升到 32；检测到 BOM 跳过 3 字节；`comma_delimited_array` 格式下剥离首尾空白并要求首字节 `[`、末字节 `]`，不满足返回 `TAPE_ERROR`，满足则切为 `comma_delimited`。最后用 `document_stream(*this, buf, len, batch_size, false, format)` 构造流；与 DOM 版本相比这里多了一个布尔参数用于控制流式行为。这段与 DOM 入口几乎对称，便于对照两条 API 的格式处理是否一致。

## 四、validate 与容器、路径深度检查

### 18. document::validate 的分派与错误码映射

原文件 `include/simdjson/generic/ondemand/document-inl.h` L40-82：
```
simdjson_warn_unused simdjson_inline error_code document::validate() noexcept {
  SIMDJSON_TRY(iter.rewind());
  const bool check_trailing = !iter.streaming();
  const uint8_t first = *iter.peek();
  error_code error;
  switch (first) {
    case '{': case '[':
      error = iter.validate_container();
      break;
    case '"':
      error = get_root_value_iterator().get_root_string(check_trailing, false).error();
      break;
    case 't': case 'f':
      error = get_root_value_iterator().get_root_bool(check_trailing).error();
      break;
    case 'n': {
      bool null_value;
      error = get_root_value_iterator().is_root_null(check_trailing).get(null_value);
      if (!error && !null_value) { error = N_ATOM_ERROR; }
#if SIMDJSON_ENABLE_NAN_INF
      if (error && !get_root_value_iterator().get_root_double(check_trailing).error()) { error = SUCCESS; }
#endif
      break;
    }
    default:
      error = get_root_value_iterator().get_root_double(check_trailing).error();
      break;
  }
  // The root getters report a scalar of the wrong kind as INCORRECT_TYPE.
  if (error == INCORRECT_TYPE) {
    switch (first) {
      case 't': error = T_ATOM_ERROR; break;
      case 'f': error = F_ATOM_ERROR; break;
      case 'n': error = N_ATOM_ERROR; break;
      case '-': case '0': case '1': case '2': case '3': case '4':
      case '5': case '6': case '7': case '8': case '9':
        error = NUMBER_ERROR; break;
      default: error = TAPE_ERROR; break;
    }
  }
  static_cast<void>(iter.rewind());
  return error;
}
```

`document::validate()` 先 `iter.rewind()`，记录非流式才检查尾随内容，然后按首字符分派：`{`、`[` 调用 `iter.validate_container()`；`"` 调 `get_root_string`；`t`、`f` 调 `get_root_bool`；`n` 检查 `is_root_null`，不是 null 则记 `N_ATOM_ERROR`，开启 NaN/Inf 时还会再尝试 `get_root_double`；其他字符默认走数字路径 `get_root_double`。根 getter 对类型不符统一返回 `INCORRECT_TYPE`，函数把它按首字符重新映射成 `T_ATOM_ERROR`、`F_ATOM_ERROR`、`N_ATOM_ERROR`、`NUMBER_ERROR` 或 `TAPE_ERROR`，最后再次 `rewind()` 并返回错误。通过这一层，On-Demand 的 `validate()` 试图提供与 DOM 解析接近的错误码口径，但底层仍受迭代器深度检查条件影响。

### 19. started_object 的深度检查与键起始检查

原文件 `include/simdjson/generic/ondemand/value_iterator-inl.h` L60-85：
```
simdjson_warn_unused simdjson_inline simdjson_result<bool> value_iterator::started_object() noexcept {
  assert_at_container_start();
#if SIMDJSON_DEVELOPMENT_CHECKS
  // The development checks record the start of every open container in a
  // buffer of max_depth() entries: a document nested deeper than that is
  // rejected, as the DOM parser does.
  if (size_t(_depth) >= _json_iter->parser->max_depth()) { return report_error(DEPTH_ERROR, "Exceeded max depth!"); }
  _json_iter->set_start_position(_depth, start_position());
#endif
  // skip_child() relies on a started object beginning with a key.
  const uint8_t *first = _json_iter->peek();
  if (simdjson_likely(*first == '"')) { return true; }
  if (*first == '}') {
    logger::log_value(*_json_iter, "empty object");
    _json_iter->return_current_and_advance();
    SIMDJSON_TRY(end_container());
    return false;
  }
#ifdef SIMDJSON_EXPERIMENTAL_ALLOW_INCOMPLETE_JSON
  if (_json_iter->allow_incomplete_json() && _json_iter->end_position() - _json_iter->position() <= 1) {
    return report_error(INCOMPLETE_ARRAY_OR_OBJECT, "Object cut before its first key");
  }
#endif // SIMDJSON_EXPERIMENTAL_ALLOW_INCOMPLETE_JSON
  abandon();
  return report_error(TAPE_ERROR, "Object does not start with a key");
}
```

`started_object()` 断言处于容器开始位置；在 `SIMDJSON_DEVELOPMENT_CHECKS` 开启时检查 `_depth >= parser->max_depth()`，满足则报告 `DEPTH_ERROR`（消息 `"Exceeded max depth!"`）并记录起始位置。然后窥视首字符：为 `"` 返回 true；为 `}` 记录空对象并结束容器返回 false；若开启不完整 JSON 实验宏且剩余位置不足以放下首个键，返回 `INCOMPLETE_ARRAY_OR_OBJECT` 并带消息 `"Object cut before its first key"`；否则释放迭代器状态并返回 `TAPE_ERROR`，消息为 `"Object does not start with a key"`。`abandon()` 保证失败后迭代器不再继续使用。

### 20. check_root_object 的末尾检查与平衡扫描

原文件 `include/simdjson/generic/ondemand/value_iterator-inl.h` L87-117：
```
simdjson_warn_unused simdjson_inline error_code value_iterator::check_root_object() noexcept {
  // When in streaming mode, we cannot expect peek_last() to be the last structural element of the
  // current document. It only works in the normal mode where we have indexed a single document.
  // Note that adding a check for 'streaming' is not expensive since we only have at most
  // one root element.
  if ( ! _json_iter->streaming() ) {
    // The following lines do not fully protect against garbage content within the
    // object: e.g., `{"a":2} foo }`. Users concerned with garbage content should
    // call `at_end()` on the document instance at the end of the processing to
    // ensure that the processing has finished at the end.
    //
    if (*_json_iter->peek_last() != '}') {
      _json_iter->abandon();
      return report_error(INCOMPLETE_ARRAY_OR_OBJECT, "missing } at end");
    }
    // If the last character is } *and* the first gibberish character is '}', ']' or ','
    // then on-demand could accidentally go over: an unclosed inner container reads it
    // as its end or as a separator. So we need additional checks.
    // https://github.com/simdjson/simdjson/issues/1834
    // Checking that the document is balanced requires a full scan which is potentially
    // expensive, but it only happens in edge cases where the first padding character is
    // a closing bracket or a comma.
    const uint8_t after_end = *_json_iter->peek(_json_iter->end_position());
    if ((after_end == '}' || after_end == ']' || after_end == ',') && (!_json_iter->balanced())) {
      _json_iter->abandon();
      // The exact error would require more work. It will typically be an unclosed object.
      return report_error(INCOMPLETE_ARRAY_OR_OBJECT, "the document is unbalanced");
    }
  }
  return SUCCESS;
}
```

`check_root_object()` 只在非流式模式执行：先窥视文档最后一个结构字符，若不是 `}` 则放弃迭代并返回 `INCOMPLETE_ARRAY_OR_OBJECT`，消息 `"missing } at end"`；注释同时说明这并不能完全防止 `{"a":2} foo }` 这类垃圾内容，调用方应在处理结束时调用 `at_end()` 确认。接着窥视结束位置之后的 padding 字节，如果它是 `}`、`]` 或 `,`，说明不完整内部容器可能把它误读为结束或分隔符（issue 1834），此时执行 `balanced()` 做完整扫描，不平衡返回 `INCOMPLETE_ARRAY_OR_OBJECT`，消息 `"the document is unbalanced"`。这段体现了 On-Demand 在末尾边界上的防御式补丁。

### 21. end_container 的缺失父括号检查

原文件 `include/simdjson/generic/ondemand/value_iterator-inl.h` L125-132：
```
simdjson_warn_unused simdjson_inline error_code value_iterator::end_container() noexcept {
#if SIMDJSON_CHECK_EOF
    if (depth() > 1 && at_end()) { return report_error(INCOMPLETE_ARRAY_OR_OBJECT, "missing parent ] or }"); }
    // if (depth() <= 1 && !at_end()) { return report_error(INCOMPLETE_ARRAY_OR_OBJECT, "missing [ or { at start"); }
#endif // SIMDJSON_CHECK_EOF
    _json_iter->ascend_to(depth()-1);
    return SUCCESS;
}
```

`end_container()` 在 `SIMDJSON_CHECK_EOF` 宏开启时检查：如果 `depth() > 1` 且已到达文档末尾，返回 `INCOMPLETE_ARRAY_OR_OBJECT`，消息 `"missing parent ] or }"`。随后调用 `ascend_to(depth() - 1)` 回到父层。注释里还留有一行被注释掉的对称检查（`depth() <= 1 && !at_end()` 时报告缺失起始括号）。`SIMDJSON_CHECK_EOF` 是“不要求 padding”特性相关的编译开关，因此该检查是否进入编译产物需要结合编译宏判断，而不能只看源码文本。

### 22. started_array 的深度检查

原文件 `include/simdjson/generic/ondemand/value_iterator-inl.h` L495-512：
```
simdjson_warn_unused simdjson_inline simdjson_result<bool> value_iterator::started_array() noexcept {
  assert_at_container_start();
#if SIMDJSON_DEVELOPMENT_CHECKS
  // See started_object().
  if (size_t(_depth) >= _json_iter->parser->max_depth()) { return report_error(DEPTH_ERROR, "Exceeded max depth!"); }
#endif
  if (*_json_iter->peek() == ']') {
    logger::log_value(*_json_iter, "empty array");
    _json_iter->return_current_and_advance();
    SIMDJSON_TRY( end_container() );
    return false;
  }
  _json_iter->descend_to(depth()+1);
#if SIMDJSON_DEVELOPMENT_CHECKS
  _json_iter->set_start_position(_depth, start_position());
#endif
  return true;
}
```

`started_array()` 与 `started_object()` 对称：在 `SIMDJSON_DEVELOPMENT_CHECKS` 下检查 `_depth >= parser->max_depth()`，超限则报告 `DEPTH_ERROR` 并带 `"Exceeded max depth!"` 消息。随后若窥视到 `]` 则记录空数组、结束容器并返回 false；否则调用 `descend_to(depth() + 1)` 深入下一层，开发检查下再保存起始位置。这里没有对象版本的不完整 JSON 特判分支。因此 On-Demand 懒迭代的深度拒绝在源码中总是与开发检查宏绑定，默认发布构建若未定义该宏，就不会在每一层主动触发 `DEPTH_ERROR`。

### 23. 路径遍历的递归深度保护

原文件 `include/simdjson/generic/ondemand/value-inl.h` L484-507：
```
template <typename Func>
inline error_code value::for_each_at_path_segments(const std::vector<internal::json_path_segment> &path, size_t index, Func &callback) noexcept {
  // Every recursive step of for_each_at_path_with_wildcard goes through this
  // function, and each one descends one level into the document. A path with
  // many segments applied to a deeply nested document would otherwise recurse
  // without bound and overflow the stack.
  if (size_t(iter.depth()) >= iter.json_iter().parser->max_depth()) { return DEPTH_ERROR; }
  json_type t;
  SIMDJSON_TRY(type().get(t));
  switch (t) {
  case json_type::array: {
      array a;
      SIMDJSON_TRY(get_array().get(a));
      return a.for_each_at_path_segments(path, index, callback);
  }
  case json_type::object: {
      object o;
      SIMDJSON_TRY(get_object().get(o));
      return o.for_each_at_path_segments(path, index, callback);
  }
  default:
      return INVALID_JSON_POINTER;
  }
}
```

`for_each_at_path_segments` 是 `for_each_at_path_with_wildcard` 等路径接口的递归实现。注释说明每个路径段会让递归下降一层，如果路径段很多而文档又嵌套很深，递归可能无界增长并导致栈溢出，因此在函数入口无条件执行 `if (size_t(iter.depth()) >= iter.json_iter().parser->max_depth()) { return DEPTH_ERROR; }`。随后根据当前 JSON 类型分派到数组或对象的重载，其他类型返回 `INVALID_JSON_POINTER`。这个检查不依赖 `SIMDJSON_DEVELOPMENT_CHECKS`，与前面的懒迭代深度检查不同，是文档中明确承诺的路径遍历保护。

## 五、key_selector、raw_json_string 与文本接口

### 24. key_selector 的 padding 前提与键长扫描

原文件 `include/simdjson/generic/ondemand/key_selector.h` L741-798：
```
static_assert(SIMDJSON_PADDING > 63,
              "key_selector requires SIMDJSON_PADDING > 63 for its SIMD key reads");

#if SIMDJSON_KEY_SELECTOR_HAS_NEON
// True when every byte of `diff` is zero. A 32-bit-lane horizontal max is
// enough (zero iff every 32-bit word is zero) and is cheaper than a byte-wide
// reduction. Do not replace this with a floating-point compare against 0.0:
// flush-to-zero would treat a denormal as zero.
simdjson_really_inline bool neon_all_bytes_zero(uint8x16_t diff) noexcept {
    return vmaxvq_u32(vreinterpretq_u32_u8(diff)) == 0;
}
#endif

// Scan for the terminating '"' starting at p. Returns its byte offset (= key
// length). Caller guarantees SIMDJSON_PADDING (== 64) bytes past the JSON buffer,
// so reading whole 16-byte blocks up to offset 63 is always safe.
template <std::size_t MaxKeyLen>
simdjson_really_inline std::size_t scan_key_length(const char* p) noexcept {
    // The closing quote of the longest key sits at most at offset MaxKeyLen, so we
    // scan as many 16-byte blocks as it takes to cover offsets 0..MaxKeyLen. The
    // cap (63) keeps every covered offset within the 64-byte padding guarantee, so
    // the SIMD and scalar builds agree.
    static_assert(MaxKeyLen <= 63, "MaxKeyLen must be <= 63 for current SIMD implementations");
    // [[maybe_unused]]: the scalar fallback (no NEON/SSE2/LSX) does not use it.
    [[maybe_unused]] constexpr std::size_t num_blocks = MaxKeyLen / 16 + 1;
#if SIMDJSON_KEY_SELECTOR_HAS_NEON
    for (std::size_t b = 0; b < num_blocks; ++b) {
        uint8x16_t v = vld1q_u8(reinterpret_cast<const uint8_t*>(p) + b * 16);
        uint8x16_t cmp = vceqq_u8(v, vdupq_n_u8('"'));
        uint64_t m = vget_lane_u64(
            vreinterpret_u64_u8(vshrn_n_u16(vreinterpretq_u16_u8(cmp), 4)), 0);
        if (simdjson_likely(m != 0)) { return b * 16 + (std::size_t(__builtin_ctzll(m)) >> 2); }
    }
    return MaxKeyLen + 1;
#elif SIMDJSON_KEY_SELECTOR_HAS_SSE2
    for (std::size_t b = 0; b < num_blocks; ++b) {
        __m128i v   = _mm_loadu_si128(reinterpret_cast<const __m128i*>(p + b * 16));
        __m128i cmp = _mm_cmpeq_epi8(v, _mm_set1_epi8('"'));
        unsigned m  = static_cast<unsigned>(_mm_movemask_epi8(cmp));
        if (simdjson_likely(m != 0)) { return b * 16 + std::size_t(__builtin_ctz(m)); }
    }
    return MaxKeyLen + 1;
#elif SIMDJSON_KEY_SELECTOR_HAS_LSX
    for (std::size_t b = 0; b < num_blocks; ++b) {
        __m128i v   = __lsx_vld(reinterpret_cast<const void*>(p + b * 16), 0);
        __m128i cmp = __lsx_vseq_b(v, __lsx_vreplgr2vr_b('"'));
        // vmskltz_b gathers the per-byte sign bits (set where the byte equals '"')
        // into the low 16 bits of lane 0, the LSX equivalent of movemask.
        unsigned m  = static_cast<unsigned>(__lsx_vpickve2gr_w(__lsx_vmskltz_b(cmp), 0)) & 0xFFFFu;
        if (simdjson_likely(m != 0)) { return b * 16 + std::size_t(__builtin_ctz(m)); }
    }
    return MaxKeyLen + 1;
#else
    for (std::size_t i = 0; i <= MaxKeyLen; ++i)
        if (p[i] == '"') return i;
    return MaxKeyLen + 1;
#endif
}
```

静态断言 `SIMDJSON_PADDING > 63` 表明运行时匹配器最多按 16 字节块读到偏移 63，因此 padding 必须超过最大读取偏移。`scan_key_length<MaxKeyLen>` 用静态断言限制 `MaxKeyLen <= 63`，计算需要扫描的 16 字节块数为 `MaxKeyLen / 16 + 1`，并分别提供 NEON、SSE2、LSX 与标量回退实现：NEON 用 `vceqq_u8` 与 `vshrn` 压缩比较结果后取最低位，SSE2 用 `_mm_cmpeq_epi8` 加 `_mm_movemask_epi8`，LSX 用 `__lsx_vseq_b` 与符号位收集，标量版本逐字节扫描到 `MaxKeyLen`。找不到结束引号返回 `MaxKeyLen + 1`。

### 25. key_selector 的使用限制与静态断言

原文件 `include/simdjson/generic/ondemand/key_selector.h` L1095-1130：
```
/**
 * Stateless, compile-time key selector.
 *
 * Usage:
 *   using sel_t = key_selector<"id", "text", "user">;
 *   std::size_t i = sel_t::match_raw(raw_key); // returns sel_t::size() on miss
 *
 * The perfect hash is built at compile time (gperf-style, with a
 * Hash-and-Displace fallback) and only flat tables survive to runtime. All
 * tables are static constexpr, so the lookup fully inlines.
 *
 * Limitations:
 *   - Each key must be at most 63 characters long (and no longer than
 *     SIMDJSON_PADDING). Longer keys trigger a compile-time error.
 *   - The number of keys should be moderate. The hard limit is 255 keys;
 *     compilation time grows with the number of keys, so prefer a few dozen at
 *     most per selector.
 *   - Keys must be distinct, non-empty, and free of backslash, double-quote and
 *     null bytes (matching is done against the raw, unescaped JSON key bytes).
 */
template <constevalutil::fixed_string... Keys>
struct key_selector {
    static constexpr std::size_t N = sizeof...(Keys);
    static_assert(N > 0,   "key_selector requires at least one key");
    static_assert(N <= 255,"key_selector supports at most 255 keys");

    static constexpr std::array<std::string_view, N> keys{ Keys.view()... };
    static constexpr std::size_t max_key_len = key_selector_detail::compute_max_key_len<N>(keys);
    static_assert(max_key_len <= SIMDJSON_PADDING,
                  "key longer than SIMDJSON_PADDING is not supported");
    // The SIMD key-length scan covers offsets 0..63 (four 16-byte blocks), which
    // stays within the 64-byte padding guarantee. A 64-character key's closing
    // quote would land at offset 64 and be missed on NEON/SSE2/LSX while still
    // matching in scalar builds, so cap at 63 to keep implementations in agreement.
    static_assert(max_key_len <= 63,
                  "key_selector keys must be at most 63 characters long");
```

类注释给出编译期 perfect hash 键选择器的用法：`key_selector<"id", "text", "user">::match_raw(raw_key)` 命中返回索引，未命中返回 `size()`；哈希表与位移表都在编译期生成，运行时只保留扁平常量表。限制有四条：每个键最多 63 字符且不超过 `SIMDJSON_PADDING`，键数量硬上限 255 但建议只放几十个，键必须互不相同、非空，且不能包含反斜杠、双引号与 NUL 字节——因为匹配的是原始未反转义的 JSON 键字节。随后的 `static_assert` 分别检查至少有 1 个键、最多 255 个键、最长键不超过 `SIMDJSON_PADDING` 且不超过 63，并注释解释 64 字符键的结束引号会落在偏移 64 而被 SIMD 实现漏掉。

### 26. raw_json_string 的未反转义语义

原文件 `include/simdjson/generic/ondemand/raw_json_string.h` L13-35：
```
/**
 * A string escaped per JSON rules, terminated with quote ("). They are used to represent
 * unescaped keys inside JSON documents.
 *
 * (In other words, a pointer to the beginning of a string, just after the start quote, inside a
 * JSON file.)
 *
 * This class is deliberately simplistic and has little functionality. You can
 * compare a raw_json_string instance with an unescaped C string, but
 * that is nearly all you can do.
 *
 * The raw_json_string is unescaped. If you wish to write an unescaped version of it to your own
 * buffer, you may do so using the parser.unescape(string, buff) method, using an ondemand::parser
 * instance. Doing so requires you to have a sufficiently large buffer.
 *
 * The raw_json_string instances originate typically from field instance which in turn represent
 * key-value pairs from object instances. From a field instance, you get the raw_json_string
 * instance by calling key(). You can, if you want a more usable string_view instance, call
 * the unescaped_key() method on the field instance. You may also create a raw_json_string from
 * any other string value, with the value.get_raw_json_string() method. Again, you can get
 * a more usable string_view instance by calling get_string().
 *
 */
```

`raw_json_string` 表示一段按 JSON 规则转义、以引号结束的原始键或字符串内容，内部只保存指向起始引号之后位置的裸指针；注释说它被故意设计得非常简单，只能与未转义的 C 字符串比较，若需要未转义结果应调用 `parser.unescape(string, buff)` 并提供足够大的缓冲区。其典型来源是 field 的 `key()`，也可以从任意字符串值经 `get_raw_json_string()` 获得；要得到更可用的 `string_view` 应调用 field 的 `unescaped_key()` 或 value 的 `get_string()`。这解释了为什么包含转义的键在 `object[key]` 与 `key_selector` 的原始字节匹配中可能和反转义后的字面量不一致。

### 27. minify 与 strip_comments 的契约

原文件 `include/simdjson/minify.h` L12-48：
```
/**
 *
 * Minify the input string assuming that it represents a JSON string, does not parse or validate.
 * This function is much faster than parsing a JSON string and then writing a minified version of it.
 * However, it does not validate the input. It will merely return an error in simple cases (e.g., if
 * there is a string that was never terminated).
 *
 *
 * @param buf the json document to minify.
 * @param len the length of the json document.
 * @param dst the buffer to write the minified document to. *MUST* be allocated up to len bytes.
 * @param dst_len the number of bytes written. Output only.
 * @return the error code, or SUCCESS if there was no error.
 */
simdjson_warn_unused error_code minify(const char *buf, size_t len, char *dst, size_t &dst_len) noexcept;

/**
 * Overwrite the comments and the trailing commas of a JSON text (JSONC) with
 * spaces, in place, so that the text can be parsed as JSON. It does not parse
 * or validate the text.
 *
 * A line comment runs from // to the end of the line, and a block comment
 * from slash-star to star-slash. Comments are not recognized inside strings.
 * A trailing comma is a comma that follows a value and that is followed by
 * ] or }, with only white space and comments in between: in [1,] or
 * {"a":1,}, but not in [,] or [1,,]. The length of the text does not
 * change, and the line feeds and carriage returns are kept, so that offsets
 * and line numbers stay the same.
 *
 * @param buf the JSON text, modified in place.
 * @param len the length of the JSON text in bytes.
 * @return UNCLOSED_COMMENT if the text ends inside a block comment,
 *         UNCLOSED_STRING if it ends inside a string, SUCCESS otherwise.
 *         On error, the comments and commas before the end of the text are
 *         stripped.
 */
simdjson_warn_unused error_code strip_comments(char *buf, size_t len) noexcept;
```

`minify(buf, len, dst, dst_len)` 的注释明确声明它“不做解析或校验”，只移除字符串外的空白，仅在字符串未终止之类简单情况返回错误；文档对目标缓冲区的要求是至少 `len` 字节。`strip_comments(buf, len)` 则原地把 JSONC 文本中的注释与尾随逗号覆盖为空格，不改变文本长度，保留换行与回车以保持偏移和行号；注释定义了行注释（`//` 到行尾）、块注释（斜杠星号到星号斜杠）以及尾随逗号的精确条件（逗号跟随值且其后只有空白和注释再接 `]` 或 `}`，但 `[,]` 与 `[1,,]` 不算）。返回错误为块注释未闭合时的 `UNCLOSED_COMMENT` 或字符串未闭合时的 `UNCLOSED_STRING`，出错前已扫描部分的注释和逗号仍会被剥离。
