# 拆解注释 03：Stage 2 磁带、字符串与数字解析

本篇围绕 simdjson 标签 `v5.5.0`（解引用提交 `a4d43ea3620344f64e058a896ed9c9237f57d924`）的 Stage 2 通用源码：`src/generic/stage2/` 下的磁带构建器、磁带写入器、JSON 迭代器与字符串解析，以及 `include/simdjson/generic/` 下的原子与数字解析和字符工具，节选 27 处上游源码并逐段说明。所有行号均对应固定提交的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 simdjson、CMake、编译器或其任何依赖，未运行任何解析、构建或测试，结论未执行、未实测。

## 一、磁带构建器与磁带写入器

### 1. tape_builder 入口与无填充实现选择

原文件 `src/generic/stage2/tape_builder.h` L104-129：
```
// tape_builder::parse_document<STREAMING> unchanged. It chooses the bounds-safe
// (unpadded) or the regular (padded) tape_builder_impl ONCE per document, so the
// choice is a compile-time constant inside the walk: the padded path carries no
// extra branch or load (see tape_builder_impl::visit_string).
struct tape_builder {
  template<bool STREAMING>
  simdjson_warn_unused static simdjson_inline error_code parse_document(
      dom_parser_implementation &dom_parser, dom::document &doc) noexcept {
    dom_parser.doc = &doc;
    json_iterator iter(dom_parser, STREAMING ? dom_parser.next_structural_index : 0);
    if (dom_parser._unpadded) {
      tape_builder_impl<true> builder(doc);
      return iter.walk_document<STREAMING, true>(builder);
    } else {
      tape_builder_impl<false> builder(doc);
      return iter.walk_document<STREAMING, false>(builder);
    }
  }

  // The stage 2 entry points of dom::document_stream, which picks one per batch
  // (see internal::dom_parser_implementation::stage2_next_function). Out of
  // line, so that stage2_next() can share the code.
  simdjson_warn_unused static simdjson_never_inline error_code parse_next_document(
      internal::dom_parser_implementation &dom_parser, dom::document &doc) noexcept {
    return parse_document<true>(static_cast<dom_parser_implementation &>(dom_parser), doc);
  }
```

`tape_builder::parse_document<STREAMING>` 设置 `dom_parser.doc` 并构造从 `next_structural_index` 或 0 开始的 `json_iterator`，随后根据 `dom_parser._unpadded` 在编译期分派到 `tape_builder_impl<true>` 或 `<false>`，再调用 `iter.walk_document<STREAMING, ...>`。这样无填充路径的边界检查不会在普通路径上产生额外分支。`parse_next_document` 调用 `parse_document<true>`，供文档流中批次文档使用；133 行起的 `parse_next_bounded_document` 则对应 `_bounded_batch` 时需要按结构索引上界行走的批次。该入口决定了 Stage 2 使用的边界策略。

### 2. 原子校验与错误码映射

原文件 `src/generic/stage2/tape_builder.h` L320-361：
```
simdjson_warn_unused simdjson_inline error_code tape_builder_impl<UNPADDED>::visit_root_true_atom(json_iterator &iter, const uint8_t *value) noexcept {
  iter.log_value("true");
  if (!atomparsing::is_valid_true_atom(value, iter.remaining_len())) { return T_ATOM_ERROR; }
  tape.append(0, internal::tape_type::TRUE_VALUE);
  return SUCCESS;
}

template <bool UNPADDED>
simdjson_warn_unused simdjson_inline error_code tape_builder_impl<UNPADDED>::visit_false_atom(json_iterator &iter, const uint8_t *value) noexcept {
  iter.log_value("false");
  const bool ok = UNPADDED ? atomparsing::is_valid_false_atom(value, iter.remaining_len())
                           : atomparsing::is_valid_false_atom(value);
  if (!ok) { return F_ATOM_ERROR; }
  tape.append(0, internal::tape_type::FALSE_VALUE);
  return SUCCESS;
}

template <bool UNPADDED>
simdjson_warn_unused simdjson_inline error_code tape_builder_impl<UNPADDED>::visit_root_false_atom(json_iterator &iter, const uint8_t *value) noexcept {
  iter.log_value("false");
  if (!atomparsing::is_valid_false_atom(value, iter.remaining_len())) { return F_ATOM_ERROR; }
  tape.append(0, internal::tape_type::FALSE_VALUE);
  return SUCCESS;
}

template <bool UNPADDED>
simdjson_warn_unused simdjson_inline error_code tape_builder_impl<UNPADDED>::visit_null_atom(json_iterator &iter, const uint8_t *value) noexcept {
  iter.log_value("null");
  const bool ok = UNPADDED ? atomparsing::is_valid_null_atom(value, iter.remaining_len())
                           : atomparsing::is_valid_null_atom(value);
  if (!ok) { return N_ATOM_ERROR; }
  tape.append(0, internal::tape_type::NULL_VALUE);
  return SUCCESS;
}

template <bool UNPADDED>
simdjson_warn_unused simdjson_inline error_code tape_builder_impl<UNPADDED>::visit_root_null_atom(json_iterator &iter, const uint8_t *value) noexcept {
  iter.log_value("null");
  if (!atomparsing::is_valid_null_atom(value, iter.remaining_len())) { return N_ATOM_ERROR; }
  tape.append(0, internal::tape_type::NULL_VALUE);
  return SUCCESS;
}
```

`visit_root_true_atom`、`visit_true_atom`、`visit_root_false_atom`、`visit_false_atom`、`visit_root_null_atom`、`visit_null_atom` 各自调用 `atomparsing::is_valid_*_atom`；在 `UNPADDED` 为 true 时传入 `iter.remaining_len()`，否则调用只接受指针的重载。校验失败分别返回 `T_ATOM_ERROR`、`F_ATOM_ERROR`、`N_ATOM_ERROR`；通过后向磁带写入对应的 `TRUE_VALUE`、`FALSE_VALUE`、`NULL_VALUE` 条目（根原子走 root 版本，其余走常规版本）。`iter.log_value` 记录当前值供调试输出。这里把“原子文本校验”和“错误码选择”集中在一处，是静态追踪 `true`/`false`/`null` 拒绝路径的入口。

### 3. NaN 与 Infinity 扩展的原子路径

原文件 `src/generic/stage2/tape_builder.h` L363-405：
```
#if SIMDJSON_ENABLE_NAN_INF
template <bool UNPADDED>
simdjson_warn_unused simdjson_inline error_code tape_builder_impl<UNPADDED>::visit_nan_atom(json_iterator &iter, const uint8_t *value, error_code errc) noexcept {
  iter.log_value("nan");
  // For unpadded input use the length-aware validator so the 'infinity'-style
  // 8-byte compare cannot read past the buffer on a malformed token at the end.
  const bool ok = UNPADDED ? atomparsing::is_valid_nan_atom(value, iter.remaining_len())
                           : atomparsing::is_valid_nan_atom(value);
  if (!ok) { return errc; }
  tape.append_double(std::numeric_limits<double>::quiet_NaN());
  return SUCCESS;
}

template <bool UNPADDED>
simdjson_warn_unused simdjson_inline error_code tape_builder_impl<UNPADDED>::visit_root_nan_atom(json_iterator &iter, const uint8_t *value, error_code errc) noexcept {
  iter.log_value("nan");
  if (!atomparsing::is_valid_nan_atom(value, iter.remaining_len())) { return errc; }
  tape.append_double(std::numeric_limits<double>::quiet_NaN());
  return SUCCESS;
}

template <bool UNPADDED>
simdjson_warn_unused simdjson_inline error_code tape_builder_impl<UNPADDED>::visit_inf_atom(json_iterator &iter, const uint8_t *value) noexcept {
  iter.log_value("inf");
  // Because 'inf' is an extension, non a canonical atom, a tape error should be returned on failure.
  // For unpadded input use the length-aware validator so the 'infinity' 8-byte
  // compare cannot read past the buffer on a malformed token at the end.
  const bool ok = UNPADDED ? atomparsing::is_valid_inf_atom(value, iter.remaining_len())
                           : atomparsing::is_valid_inf_atom(value);
  if (!ok) { return TAPE_ERROR; }
  tape.append_double(std::numeric_limits<double>::infinity());
  return SUCCESS;
}

template <bool UNPADDED>
simdjson_warn_unused simdjson_inline error_code tape_builder_impl<UNPADDED>::visit_root_inf_atom(json_iterator &iter, const uint8_t *value) noexcept {
  iter.log_value("inf");
  // Because 'inf' is an extension, non a canonical atom, a tape error should be returned on failure
  if (!atomparsing::is_valid_inf_atom(value, iter.remaining_len())) { return TAPE_ERROR; }
  tape.append_double(std::numeric_limits<double>::infinity());
  return SUCCESS;
}
#endif // SIMDJSON_ENABLE_NAN_INF
```

该段整体被 `#if SIMDJSON_ENABLE_NAN_INF` 包裹，默认编译关闭。`visit_nan_atom` 接收上层传入的错误码 `errc`：`null` 校验失败后尝试 `nan` 时沿用 `N_ATOM_ERROR`，首字符为 `N` 时则传 `TAPE_ERROR`；`visit_inf_atom` 无论常规还是根路径失败都返回 `TAPE_ERROR`，因为注释说明 `inf` 不是规范原子。校验通过后调用 `tape.append_double` 写入 `quiet_NaN()` 或 `infinity()`。无填充模式同样切换为 `(value, iter.remaining_len())` 校验，避免末尾 8 字节的 `infinity` 比较越界读。

### 4. 空容器与容器起止的磁带布局

原文件 `src/generic/stage2/tape_builder.h` L414-441：
```
template <bool UNPADDED>
simdjson_warn_unused simdjson_inline error_code tape_builder_impl<UNPADDED>::empty_container(json_iterator &iter, internal::tape_type start, internal::tape_type end) noexcept {
  auto start_index = next_tape_index(iter);
  tape.append(start_index+2, start);
  tape.append(start_index, end);
  return SUCCESS;
}

template <bool UNPADDED>
simdjson_inline void tape_builder_impl<UNPADDED>::start_container(json_iterator &iter) noexcept {
  iter.dom_parser.open_containers[iter.depth].tape_index = next_tape_index(iter);
  iter.dom_parser.open_containers[iter.depth].count = 0;
  tape.skip(); // We don't actually *write* the start element until the end.
}

template <bool UNPADDED>
simdjson_warn_unused simdjson_inline error_code tape_builder_impl<UNPADDED>::end_container(json_iterator &iter, internal::tape_type start, internal::tape_type end) noexcept {
  // Write the ending tape element, pointing at the start location
  const uint32_t start_tape_index = iter.dom_parser.open_containers[iter.depth].tape_index;
  tape.append(start_tape_index, end);
  // Write the start tape element, pointing at the end location (and including count)
  // count can overflow if it exceeds 24 bits... so we saturate
  // the convention being that a cnt of 0xffffff or more is undetermined in value (>=  0xffffff).
  const uint32_t count = iter.dom_parser.open_containers[iter.depth].count;
  const uint32_t cntsat = count > 0xFFFFFF ? 0xFFFFFF : count;
  tape_writer::write(iter.dom_parser.doc->tape[start_tape_index], next_tape_index(iter) | (uint64_t(cntsat) << 32), start);
  return SUCCESS;
}
```

`empty_container` 在当前位置写入两个条目：`start_index + 2` 指向的 `START_*` 与指回 `start_index` 的 `END_*`，就地为空容器分配两个槽位。`start_container` 不立即写开始条目，而是把当前磁带偏移和计数 0 记录在 `open_containers[depth]`，然后 `tape.skip()` 预留槽位；`end_container` 先写结束条目指回 `start_tape_index`，再用 `count > 0xFFFFFF ? 0xFFFFFF : count` 饱和计数，把开始条目写成“下一槽位索引 | (饱和计数 << 32) | 类型”。因此容器条目中 24 位以上的计数是无法精确表示的下界，元素数超过 `0xFFFFFF` 时读取方只能知道“至少这么多”。

### 5. 字符串起始的磁带条目

原文件 `src/generic/stage2/tape_builder.h` L443-448：
```
template <bool UNPADDED>
simdjson_inline uint8_t *tape_builder_impl<UNPADDED>::on_start_string(json_iterator &iter) noexcept {
  // we advance the point, accounting for the fact that we have a NULL termination
  tape.append(current_string_buf_loc - iter.dom_parser.doc->string_buf.get(), internal::tape_type::STRING);
  return current_string_buf_loc + sizeof(uint32_t);
}
```

`on_start_string` 把当前字符串缓冲区偏移写入磁带，类型为 `STRING`，然后返回 `current_string_buf_loc + sizeof(uint32_t)` 交给字符串解析流程。也就是说字符串在磁带中只保存一个指向 `string_buf` 的偏移，而偏移后的 4 字节留给长度前缀，解析器随后把解码后的 UTF-8 字节写入其后并补 NUL。这个布局与 `tape_writer::append_bigint` 的 `[4 字节长度][数字][NUL]` 一致，都是“磁带存偏移、字符串缓冲存长度与内容”的分工。

### 6. 整数、无符号与双精度的写入

原文件 `src/generic/stage2/tape_writer.h` L71-84：
```
simdjson_inline void tape_writer::append_s64(int64_t value) noexcept {
  append2(0, value, internal::tape_type::INT64);
}

simdjson_inline void tape_writer::append_u64(uint64_t value) noexcept {
  append(0, internal::tape_type::UINT64);
  *next_tape_loc = value;
  next_tape_loc++;
}

/** Write a double value to tape. */
simdjson_inline void tape_writer::append_double(double value) noexcept {
  append2(0, value, internal::tape_type::DOUBLE);
}
```

`append_s64` 与 `append_double` 都调用 `append2(0, value, 类型)`，先写一个值为 0 的磁带条目再写一个承载真实 64 位值的槽位；`append_u64` 先写类型条目再直接写 `value` 并前进指针。对照 98–101 行的 `append` 可知，每个磁带条目的高 8 位存 `tape_type`，低 56 位存值；整数与双精度因为需要完整 64 位，所以占用两个 64 位槽位。`skip_large_integer` 与 `skip_double` 都前进两个槽位，供已知类型的跳过路径使用。

### 7. append、append2 与回填 write

原文件 `src/generic/stage2/tape_writer.h` L98-113：
```
simdjson_inline void tape_writer::append(uint64_t val, internal::tape_type t) noexcept {
  *next_tape_loc = val | ((uint64_t(char(t))) << 56);
  next_tape_loc++;
}

template<typename T>
simdjson_inline void tape_writer::append2(uint64_t val, T val2, internal::tape_type t) noexcept {
  append(val, t);
  static_assert(sizeof(val2) == sizeof(*next_tape_loc), "Type is not 64 bits!");
  memcpy(next_tape_loc, &val2, sizeof(val2));
  next_tape_loc++;
}

simdjson_inline void tape_writer::write(uint64_t &tape_loc, uint64_t val, internal::tape_type t) noexcept {
  tape_loc = val | ((uint64_t(char(t))) << 56);
}
```

`append(val, t)` 把 `val | (uint64_t(char(t)) << 56)` 写入当前位置，即把类型码放进高 8 位；`append2` 先 `append`，再静态断言第二值也是 64 位并用 `memcpy` 写入下一槽位；`write(tape_loc, val, t)` 不移动指针，直接回填指定槽位的值与类型，容器开始条目和偏移修正都会用到它。`memcpy` 写入避免了对齐问题。这些函数是磁带格式的底层写接口，`tape_builder` 的所有条目都经由它们落到 `doc.tape` 数组。

### 8. 大整数字符串条目的写入

原文件 `src/generic/stage2/tape_writer.h` L115-125：
```
simdjson_inline void tape_writer::append_bigint(const uint8_t *src, size_t len, uint8_t *&string_buf) noexcept {
  // Write to string buffer: [4-byte LE length][digits][null]
  uint32_t str_len = uint32_t(len);
  memcpy(string_buf, &str_len, sizeof(uint32_t));
  memcpy(string_buf + sizeof(uint32_t), src, len);
  string_buf[sizeof(uint32_t) + len] = 0;
  // Tape entry: offset into string buffer
  // The caller must set the offset relative to doc.string_buf base
  append(0, internal::tape_type::BIGINT); // placeholder offset, caller patches
  string_buf += sizeof(uint32_t) + len + 1;
}
```

`append_bigint(src, len, string_buf)` 先在字符串缓冲区写入 4 字节小端长度、原始数字字节和结尾 0，再向磁带写入一个类型为 `BIGINT` 的占位条目，注释说明调用方随后要把该条目的偏移改成相对 `doc.string_buf` 起点的真实偏移。写入完成后 `string_buf` 前进 `4 + len + 1` 字节。因为原始数字文本被原样保存，开启 `number_as_string` 时 `get_bigint()` 可以返回与输入相同的数字串，序列化时也不加引号；这条路径与普通 `uint64`/`int64`/`double` 磁带条目分离。

## 二、JSON 迭代器与原子分派

### 9. walk_document 的起始检查与括号配对

原文件 `src/generic/stage2/json_iterator.h` L125-147：
```
  // Start the document
  //
  if (at_eof()) { return EMPTY; }
  // Only used when BOUNDED (see advance()); a local, so that it can stay in a
  // register, and vanishes from the other walks.
  const uint32_t *const batch_end = &dom_parser.structural_indexes[dom_parser.n_structural_indexes];
  log_start_value("document");
  SIMDJSON_TRY( visitor.visit_document_start(*this) );

  //
  // Read first value
  //
  {
    auto value = advance<UNPADDED, BOUNDED>(batch_end);

    // Make sure the outer object or array is closed before continuing; otherwise, there are ways we
    // could get into memory corruption. See https://github.com/simdjson/simdjson/issues/906
    if (!STREAMING) {
      switch (*value) {
        case '{': if (last_structural() != '}') { log_value("starting brace unmatched"); return TAPE_ERROR; }; break;
        case '[': if (last_structural() != ']') { log_value("starting bracket unmatched"); return TAPE_ERROR; }; break;
      }
    }
```

`walk_document` 在 `at_eof()` 时返回 `EMPTY`，把指向结构索引数组末尾的 `batch_end` 局部保存为批次上界，记录文档开始并通知 visitor，然后 `advance` 读取第一个值。非流式模式下，如果首值是 `{`，要求 `last_structural()` 为 `}`，否则记录 `"starting brace unmatched"` 并返回 `TAPE_ERROR`；首值是 `[` 同理检查 `]`。注释引用 issue 906 说明这项检查防止越界读导致内存破坏。随后按首字符分派空对象、空数组或根原始值，空容器直接跳转到 `document_end`。

### 10. 对象开始时的深度检查与键检查

原文件 `src/generic/stage2/json_iterator.h` L160-172：
```
object_begin:
  log_start_value("object");
  depth++;
  if (depth >= dom_parser.max_depth()) { log_error("Exceeded max depth!"); return DEPTH_ERROR; }
  dom_parser.is_array[depth] = false;
  SIMDJSON_TRY( visitor.visit_object_start(*this) );

  {
    auto key = advance<UNPADDED, BOUNDED>(batch_end);
    if (*key != '"') { log_error("Object does not start with a key"); return TAPE_ERROR; }
    SIMDJSON_TRY( visitor.increment_count(*this) );
    SIMDJSON_TRY( visitor.visit_key(*this, key) );
  }
```

标签 `object_begin` 处先记录开始值，`depth++` 后执行 `if (depth >= dom_parser.max_depth()) { log_error("Exceeded max depth!"); return DEPTH_ERROR; }`，然后把 `dom_parser.is_array[depth]` 设为 false 并通知 visitor。接着读取第一个 token，若它不是 `"` 则记录 `"Object does not start with a key"` 并返回 `TAPE_ERROR`；否则增加计数并调用 `visit_key`。注意这里是先深入一级再和 `max_depth()` 比较，所以只有 `depth >= max_depth` 才报错，最大允许嵌套层数与 `max_depth` 的设置含义由此确定。

### 11. 数组开始、数组续接与文档结束

原文件 `src/generic/stage2/json_iterator.h` L205-235：
```
//
// Array parser states
//
array_begin:
  log_start_value("array");
  depth++;
  if (depth >= dom_parser.max_depth()) { log_error("Exceeded max depth!"); return DEPTH_ERROR; }
  dom_parser.is_array[depth] = true;
  SIMDJSON_TRY( visitor.visit_array_start(*this) );
  SIMDJSON_TRY( visitor.increment_count(*this) );

array_value:
  {
    auto value = advance<UNPADDED, BOUNDED>(batch_end);
    switch (*value) {
      case '{': if (*peek<UNPADDED, BOUNDED>(batch_end) == '}') { advance<UNPADDED, BOUNDED>(batch_end); log_value("empty object"); SIMDJSON_TRY( visitor.visit_empty_object(*this) ); break; } goto object_begin;
      case '[': if (*peek<UNPADDED, BOUNDED>(batch_end) == ']') { advance<UNPADDED, BOUNDED>(batch_end); log_value("empty array"); SIMDJSON_TRY( visitor.visit_empty_array(*this) ); break; } goto array_begin;
      default: SIMDJSON_TRY( visitor.visit_primitive(*this, value) ); break;
    }
  }

array_continue:
  switch (*advance<UNPADDED, BOUNDED>(batch_end)) {
    case ',': SIMDJSON_TRY( visitor.increment_count(*this) ); goto array_value;
    case ']': log_end_value("array"); SIMDJSON_TRY( visitor.visit_array_end(*this) ); goto scope_end;
    default: log_error("Missing comma between array values"); return TAPE_ERROR;
  }

document_end:
  log_end_value("document");
  SIMDJSON_TRY( visitor.visit_document_end(*this) );
```

`array_begin` 与对象路径对称：`depth++` 后若 `depth >= dom_parser.max_depth()` 记录 `"Exceeded max depth!"` 并返回 `DEPTH_ERROR`，否则标记 `is_array[depth] = true`、通知 visitor 并增加计数。`array_continue` 在读到 `,` 时增加计数继续读值，读到 `]` 时通知数组结束并跳到 `scope_end`，其他字符记录 `"Missing comma between array values"` 返回 `TAPE_ERROR`。`document_end` 通知 visitor、把 `next_structural_index` 更新为当前位置，并在非流式模式且未走到全部结构索引时由 239 行起继续判断尾随内容。这些标签与 goto 组成的扁平状态机避免了递归。

### 12. visit_root_primitive 的根值分派

原文件 `src/generic/stage2/json_iterator.h` L327-355：
```
template<typename V>
simdjson_warn_unused simdjson_inline error_code json_iterator::visit_root_primitive(V &visitor, const uint8_t *value) noexcept {
  switch (*value) {
    case '"': return visitor.visit_root_string(*this, value);
    case 't': return visitor.visit_root_true_atom(*this, value);
    case 'f': return visitor.visit_root_false_atom(*this, value);
#if SIMDJSON_ENABLE_NAN_INF
    case 'n': {
      auto err = visitor.visit_root_null_atom(*this, value);
      if (err == SUCCESS) { return err; }
      // propagate the error value returned by a bad 'null' atom if parsing 'nan' fails
      return visitor.visit_root_nan_atom(*this, value, err);
    }
    // 'N' isn't a canonically recognized atom, so we return a TAPE_ERROR if failure occurs
    case 'N': return visitor.visit_root_nan_atom(*this, value, TAPE_ERROR);
    case 'i':
    case 'I': return visitor.visit_root_inf_atom(*this, value);
#else
    case 'n': return visitor.visit_root_null_atom(*this, value);
#endif
    case '-':
    case '0': case '1': case '2': case '3': case '4':
    case '5': case '6': case '7': case '8': case '9':
      return visitor.visit_root_number(*this, value);
    default:
      log_error("Document starts with a non-value character");
      return TAPE_ERROR;
  }
}
```

`visit_root_primitive` 按首字符分派根值：`"` 调用 `visit_root_string`；`t`、`f` 调用对应根原子；默认关闭 `SIMDJSON_ENABLE_NAN_INF` 时 `n` 直接调用 `visit_root_null_atom`，开启时先试 `null`，失败再以原错误码调用 `visit_root_nan_atom`，而 `N` 与 `I`/`i` 走额外扩展分支；`-` 与 `0` 到 `9` 调用 `visit_root_number`；其他字符记录 `"Document starts with a non-value character"` 并返回 `TAPE_ERROR`。根值与嵌套值分派不同，便于根数字、根字符串使用额外的边界检查。

### 13. visit_primitive 的嵌套值分派

原文件 `src/generic/stage2/json_iterator.h` L357-386：
```
simdjson_warn_unused simdjson_inline error_code json_iterator::visit_primitive(V &visitor, const uint8_t *value) noexcept {
  // Use the fact that most scalars are going to be either strings or numbers.
  if(*value == '"') {
    return visitor.visit_string(*this, value);
  } else if (((*value - '0')  < 10) || (*value == '-')) {
    return visitor.visit_number(*this, value);
  }
  // true, false, null are uncommon.
  switch (*value) {
    case 't': return visitor.visit_true_atom(*this, value);
    case 'f': return visitor.visit_false_atom(*this, value);
#if SIMDJSON_ENABLE_NAN_INF
    case 'n': {
      auto err = visitor.visit_null_atom(*this, value);
      if (err == SUCCESS) { return err; }
      // propagate the error value returned by a bad 'null' atom if parsing 'nan' fails
      return visitor.visit_nan_atom(*this, value, err);
    }
    // 'N' isn't a canonically recognized atom, so we return a TAPE_ERROR if failure occurs
    case 'N': return visitor.visit_nan_atom(*this, value, TAPE_ERROR);
    case 'i':
    case 'I': return visitor.visit_inf_atom(*this, value);
#else
    case 'n': return visitor.visit_null_atom(*this, value);
#endif
    default:
      log_error("Non-value found when value was expected!");
      return TAPE_ERROR;
  }
}
```

`visit_primitive` 先快速判断最常见情形：首字符为 `"` 交给 `visit_string`；`*value - '0' < 10` 或 `-` 交给 `visit_number`；其余再按 `t`、`f`、`n` 分派原子。开启 `SIMDJSON_ENABLE_NAN_INF` 时，`n` 的 `null` 失败会继续尝试 `nan`，`N` 与 `i`/`I` 走扩展分支；其他字符记录 `"Non-value found when value was expected!"` 并返回 `TAPE_ERROR`。与根版本相比，这里把数字与字符串的快速判断放在前面，因为嵌套值中字符串和数字占绝大多数。

## 三、字符串与原子解析

### 14. 简单转义映射表

原文件 `src/generic/stage2/stringparsing.h` L23-43：
```
static const uint8_t escape_map[256] = {
    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0, // 0x0.
    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0,
    0, 0, 0x22, 0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0x2f,
    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0,

    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0, // 0x4.
    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0x5c, 0, 0,    0, // 0x5.
    0, 0, 0x08, 0, 0,    0, 0x0c, 0, 0, 0, 0, 0, 0,    0, 0x0a, 0, // 0x6.
    0, 0, 0x0d, 0, 0x09, 0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0, // 0x7.

    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0,
    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0,
    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0,
    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0,

    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0,
    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0,
    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0,
    0, 0, 0,    0, 0,    0, 0,    0, 0, 0, 0, 0, 0,    0, 0,    0,
};
```

`escape_map[256]` 把简单转义字符映射为输出字节：`"` 对应 `0x22`、`/` 对应 `0x2F`、`\` 对应 `0x5C`、`b` 对应 `0x08`、`f` 对应 `0x0C`、`n` 对应 `0x0A`、`r` 对应 `0x0D`、`t` 对应 `0x09`，其他值为 0。`\u` 不在此表内，注释说明它由更复杂的 Unicode 处理函数负责。由于 0 同时表示“非转义字符”和“非法转义”，`parse_string` 用 `escape_result == 0u` 判断非法转义；合法转义不会映射到 0，因此这个哨兵值是安全的。

### 15. Unicode 码点处理与代理对

原文件 `src/generic/stage2/stringparsing.h` L51-99：
```
simdjson_warn_unused
simdjson_inline bool handle_unicode_codepoint(const uint8_t **src_ptr,
                                            uint8_t **dst_ptr, bool allow_replacement) {
  // Use the default Unicode Character 'REPLACEMENT CHARACTER' (U+FFFD)
  constexpr uint32_t substitution_code_point = 0xfffd;
  // jsoncharutils::hex_to_u32_nocheck fills high 16 bits of the return value with 1s if the
  // conversion is not valid; we defer the check for this to inside the
  // multilingual plane check.
  uint32_t code_point = jsoncharutils::hex_to_u32_nocheck(*src_ptr + 2);
  *src_ptr += 6;

  // If we found a high surrogate, we must
  // check for low surrogate for characters
  // outside the Basic
  // Multilingual Plane.
  if (code_point >= 0xd800 && code_point < 0xdc00) {
    const uint8_t *src_data = *src_ptr;
    /* Compiler optimizations convert this to a single 16-bit load and compare on most platforms */
    if (((src_data[0] << 8) | src_data[1]) != ((static_cast<uint8_t> ('\\') << 8) | static_cast<uint8_t> ('u'))) {
      if(!allow_replacement) { return false; }
      code_point = substitution_code_point;
    } else {
      uint32_t code_point_2 = jsoncharutils::hex_to_u32_nocheck(src_data + 2);

      // We have already checked that the high surrogate is valid and
      // (code_point - 0xd800) < 1024.
      //
      // Check that code_point_2 is in the range 0xdc00..0xdfff
      // and that code_point_2 was parsed from valid hex.
      uint32_t low_bit = code_point_2 - 0xdc00;
      if (low_bit >> 10) {
        if(!allow_replacement) { return false; }
        code_point = substitution_code_point;
      } else {
        code_point =  (((code_point - 0xd800) << 10) | low_bit) + 0x10000;
        *src_ptr += 6;
      }

    }
  } else if (code_point >= 0xdc00 && code_point <= 0xdfff) {
      // If we encounter a low surrogate (not preceded by a high surrogate)
      // then we have an error.
      if(!allow_replacement) { return false; }
      code_point = substitution_code_point;
  }
  size_t offset = jsoncharutils::codepoint_to_utf8(code_point, *dst_ptr);
  *dst_ptr += offset;
  return offset > 0;
}
```

`handle_unicode_codepoint` 先对 `\u` 后四个十六进制字符调用 `hex_to_u32_nocheck`（高位被置 1 表示非法），把源指针推进 6 字节。如果码点在 `0xD800` 到 `0xDBFF` 之间，检查紧随其后的 6 字节是否为另一个 `\u`：不是或低位代理值不在 `0xDC00..0xDFFF` 时，若 `allow_replacement` 为 false 返回 false，否则用 `U+FFFD` 替代；配对成功则按公式合成为 `0x10000` 以上码点并把源指针再推进 6 字节。若遇到孤立的低位代理同样拒绝或用 `U+FFFD` 替代。最后调用 `codepoint_to_utf8` 写入目标缓冲区，写入长度为 0 时返回 false。

### 16. parse_string 的扫描循环与内联转义批处理

原文件 `src/generic/stage2/stringparsing.h` L151-207：
```
simdjson_warn_unused simdjson_inline uint8_t *parse_string(const uint8_t *src, uint8_t *dst, bool allow_replacement) {
  while (1) {
    // Copy the next n bytes, and find the backslash and quote in them.
    auto b = backslash_and_quote{};
    auto bs_quote = b.copy_and_find(src, dst);
    // If the next thing is the end quote, copy and return
    if (bs_quote.has_quote_first()) {
      // we encountered quotes first. Move dst to point to quotes and exit
      return dst + bs_quote.quote_index();
    }
    if (bs_quote.has_backslash()) {
      /* find out where the backspace is */
      auto bs_dist = bs_quote.backslash_index();
      uint8_t escape_char = src[bs_dist + 1];
      /* we encountered backslash first. Handle backslash */
      if (escape_char == 'u') {
        /* move src/dst up to the start; they will be further adjusted
           within the unicode codepoint handling code. */
        src += bs_dist;
        dst += bs_dist;
        // Decode adjacent Unicode escapes without returning to the
        // quote-and-backslash scanner between code points.
        do {
          if (!handle_unicode_codepoint(&src, &dst, allow_replacement)) {
            return nullptr;
          }
        } while (src[0] == '\\' && src[1] == 'u');
      } else {
        /* simple 1:1 conversion. Will eat bs_dist+2 characters in input and
         * write bs_dist+1 characters to output
         * note this may reach beyond the part of the buffer we've actually
         * seen. I think this is ok */
        uint8_t escape_result = escape_map[escape_char];
        if (escape_result == 0u) {
          return nullptr; /* bogus escape value is an error */
        }
        dst[bs_dist] = escape_result;
        src += bs_dist + 2;
        dst += bs_dist + 1;
        // Decode adjacent simple escapes without going back to the scanner.
        while (src[0] == '\\' && src[1] != 'u') {
          escape_result = escape_map[src[1]];
          if (escape_result == 0u) {
            return nullptr; /* bogus escape value is an error */
          }
          *dst++ = escape_result;
          src += 2;
        }
      }
    } else {
      /* they are the same. Since they can't co-occur, it means we
       * encountered neither. */
      src += backslash_and_quote::BYTES_PROCESSED;
      dst += backslash_and_quote::BYTES_PROCESSED;
    }
  }
}
```

`parse_string` 循环调用 `backslash_and_quote::copy_and_find` 批量复制并定位下一处反斜杠或引号：如果先遇到引号则返回指向该引号的输出指针；如果先遇到反斜杠，读到 `\u` 时连续解码相邻的 `\uXXXX`，读到简单转义时用 `escape_map` 查表并连续解码后续相邻简单转义，遇到非法映射返回 `nullptr`；如果两者都未遇到则前后推进 `BYTES_PROCESSED` 字节。函数注释强调调用方必须提供足够大的输出缓冲，至少是源串有效内容加 4 字节再加 `SIMDJSON_PADDING` 字节。连续转义的内联循环减少了回到扫描器的次数，同时仍由 `allow_replacement` 决定孤立代理是报错还是替换。

### 17. parse_string_safe 的边界保护

原文件 `src/generic/stage2/stringparsing.h` L209-235：
```
/**
 * Bounds-safe variant of parse_string for input buffers that are NOT padded to
 * len + SIMDJSON_PADDING bytes. `buf_end` is one past the last readable input
 * byte (buf + len). It behaves exactly like parse_string while we are at least
 * SIMDJSON_PADDING bytes away from buf_end (so every speculative SIMD read stays
 * in bounds); once within the final SIMDJSON_PADDING bytes it copies the few
 * remaining bytes into a space-padded scratch buffer and finishes with the
 * regular parse_string. This keeps the delicate escape/Unicode handling in one
 * place (the proven parse_string) rather than duplicating it.
 *
 * Correctness relies on stage 1 having validated the string, i.e. there is an
 * unescaped closing quote within [src, buf_end); that quote is therefore inside
 * the copied scratch, so parse_string finds it without running off the scratch.
 */
simdjson_warn_unused simdjson_inline uint8_t *parse_string_safe(const uint8_t *src, uint8_t *dst, bool allow_replacement, const uint8_t *buf_end) {
  // Far from the end: identical to parse_string's loop. The guard uses
  // SIMDJSON_PADDING (>= BYTES_PROCESSED) so copy_and_find never reads past
  // buf_end; escape/Unicode look-aheads read within the string (before the
  // closing quote, which is < buf_end), so they are in bounds here too.
  // We add margin (+12) for handle_unicode_codepoint's worst-case lookahead:
  // after seeing a high surrogate, it does hex_to_u32_nocheck on the immediate
  // following bytes (+6 from the '\'), then (if it sees \u) another
  // hex_to_u32_nocheck at +8..+11 relative to the backslash that started the
  // escape. With bs_dist up to BYTES_PROCESSED-1 this reaches +11 from the
  // chunk start. The +12 margin ensures that even on kernels where
  // BYTES_PROCESSED == SIMDJSON_PADDING (e.g. icelake) the 4-byte read stays
  // in-bounds. The scratch fallback (3*PAD) is already safe.
```

`parse_string_safe` 是面向无填充输入的变体，注释说明它在距离 `buf_end` 至少 `SIMDJSON_PADDING` 字节时与 `parse_string` 行为完全一致，进入最后 `SIMDJSON_PADDING` 字节后把剩余内容复制到以空格补齐的临时缓冲，再交给 `parse_string` 完成。之所以需要额外 `+12` 字节余量，是 `handle_unicode_codepoint` 最坏情况下会从块起点读到相对反斜杠 `+8..+11` 的位置，而反斜杠最远出现在 `BYTES_PROCESSED-1`；仅在 icelake 等 `BYTES_PROCESSED == SIMDJSON_PADDING` 的平台上这个余量才显得必要。该函数的正确性还依赖 stage 1 已保证在 `buf_end` 之前存在一个未转义的结束引号。

### 18. 规范原子的长度无关与长度感知校验

原文件 `include/simdjson/generic/atomparsing.h` L61-95：
```
simdjson_warn_unused
simdjson_inline bool is_valid_true_atom(const uint8_t *src) {
  return (str4ncmp(src, "true") | jsoncharutils::is_not_structural_or_whitespace(src[4])) == 0;
}

simdjson_warn_unused
simdjson_inline bool is_valid_true_atom(const uint8_t *src, size_t len) {
  if (len > 4) { return is_valid_true_atom(src); }
  else if (len == 4) { return !str4ncmp(src, "true"); }
  else { return false; }
}

simdjson_warn_unused
simdjson_inline bool is_valid_false_atom(const uint8_t *src) {
  return (str4ncmp(src+1, "alse") | jsoncharutils::is_not_structural_or_whitespace(src[5])) == 0;
}

simdjson_warn_unused
simdjson_inline bool is_valid_false_atom(const uint8_t *src, size_t len) {
  if (len > 5) { return is_valid_false_atom(src); }
  else if (len == 5) { return !str4ncmp(src+1, "alse"); }
  else { return false; }
}

simdjson_warn_unused
simdjson_inline bool is_valid_null_atom(const uint8_t *src) {
  return (str4ncmp(src, "null") | jsoncharutils::is_not_structural_or_whitespace(src[4])) == 0;
}

simdjson_warn_unused
simdjson_inline bool is_valid_null_atom(const uint8_t *src, size_t len) {
  if (len > 4) { return is_valid_null_atom(src); }
  else if (len == 4) { return !str4ncmp(src, "null"); }
  else { return false; }
}
```

`is_valid_true_atom` 用 `str4ncmp(src, "true")` 比较前四字节，并要求第五字节 `is_not_structural_or_whitespace` 为 0；带长度重载在 `len > 4` 时走前者，`len == 4` 时只比较前四字节，否则返回 false。`false` 与 `null` 结构相同，分别比较 `alse` 与 `null`。这种拆分是为了普通有 padding 输入可以无条件读取 4 或 5 字节，而无填充输入在 token 正好到达缓冲区末尾时只用长度判断，不会越界读取结束标记。`str4ncmp` 内部用 `memcpy` 读 32 位再与 `string_to_uint32` 异或，避免未对齐访问。

### 19. inf 与 infinity 的大小写不敏感校验

原文件 `include/simdjson/generic/atomparsing.h` L120-160：
```
// This function will accept any case-insensitive 3-character spelling of
// infinity: 'inf', 'INF', and 'Inf' are all accepted.
//
// Any capitalization of 'infinity' is also accepted.
simdjson_warn_unused
simdjson_inline bool is_valid_inf_atom(const uint8_t *src) {
  bool is_short_inf = (str3ncmp_case_insensitive(src, "inf")
                     | jsoncharutils::is_not_structural_or_whitespace(src[3])) == 0;
  if(is_short_inf) return true;

  // Check for 'infinity' (any capitalization)
  return (str8ncmp_case_insensitive(src, "infinity") | jsoncharutils::is_not_structural_or_whitespace(src[8])) == 0;
}

simdjson_warn_unused
simdjson_inline bool is_valid_inf_in_string(const uint8_t *src) {
  bool is_short_inf = (str3ncmp_case_insensitive(src, "inf") | (src[3] ^ '"')) == 0;
  if(is_short_inf) return true;

  return (str8ncmp_case_insensitive(src, "infinity") | (src[8] ^ '"')) == 0;
}


// This function will accept any case-insensitive 3-character spelling of
// infinity: 'inf', 'INF', and 'Inf' are all accepted.
//
// Any capitalization of 'infinity' is also accepted.
simdjson_warn_unused
simdjson_inline bool is_valid_inf_atom(const uint8_t *src, size_t len) {
  if (len > 8) { return is_valid_inf_atom(src); }
  if (len == 8 && str8ncmp_case_insensitive(src, "infinity") == 0) {
    return true;
  }
  if (len > 3) {
    return (str3ncmp_case_insensitive(src, "inf")
          | jsoncharutils::is_not_structural_or_whitespace(src[3])) == 0;
  }
  if (len == 3) { return str3ncmp_case_insensitive(src, "inf") == 0; }
  return false;
}
#endif // SIMDJSON_ENABLE_NAN_INF
```

这段属于 `SIMDJSON_ENABLE_NAN_INF` 扩展。注释说明 `inf`、`INF`、`Inf` 以及任意大小写的 `infinity` 都被接受；无长度版本先检查三字符 `inf` 后紧跟结构或空白，再检查八字符 `infinity` 加结束判断，两者都通过 `| 0x20` 做大小写折叠。带长度版本在 `len > 8` 时复用无长度逻辑，`len == 8` 时只比较 `infinity`，`len > 3` 时检查短 `inf`，`len == 3` 时只比较三字符，其余 false。`is_valid_nan` 与 `*_in_string` 变体在 97–118 行，同样采用大小写折叠与结构字符后继判断。

## 四、数字解析与字符工具

### 20. Clinger 快速路径

原文件 `include/simdjson/generic/numberparsing.h` L66-103：
```
simdjson_inline bool compute_float_64(int64_t power, uint64_t i, bool negative, double &d) {
  // we start with a fast path
  // It was described in
  // Clinger WD. How to read floating point numbers accurately.
  // ACM SIGPLAN Notices. 1990
#ifndef FLT_EVAL_METHOD
#error "FLT_EVAL_METHOD should be defined, please include cfloat."
#endif
#if (FLT_EVAL_METHOD != 1) && (FLT_EVAL_METHOD != 0)
  // We cannot be certain that x/y is rounded to nearest.
  if (0 <= power && power <= 22 && i <= 9007199254740991)
#else
  if (-22 <= power && power <= 22 && i <= 9007199254740991)
#endif
  {
    // convert the integer into a double. This is lossless since
    // 0 <= i <= 2^53 - 1.
    d = double(i);
    //
    // The general idea is as follows.
    // If 0 <= s < 2^53 and if 10^0 <= p <= 10^22 then
    // 1) Both s and p can be represented exactly as 64-bit floating-point
    // values
    // (binary64).
    // 2) Because s and p can be represented exactly as floating-point values,
    // then s * p
    // and s / p will produce correctly rounded values.
    //
    if (power < 0) {
      d = d / simdjson::internal::power_of_ten[-power];
    } else {
      d = d * simdjson::internal::power_of_ten[power];
    }
    if (negative) {
      d = -d;
    }
    return true;
  }
```

`compute_float_64(power, i, negative, d)` 首先尝试 Clinger 描述的精确快速路径：当 `FLT_EVAL_METHOD` 为 1 或 0 时要求 `-22 <= power <= 22` 且 `i <= 9007199254740991`（2 的 53 次方减 1），其他环境只允许 `0 <= power <= 22`。满足条件时 `double(i)` 无损，再乘以或除以预计算的 `power_of_ten[|power|]`，因为 `i` 与 `10^p` 都能被 binary64 精确表示，乘除结果可正确舍入；最后根据 `negative` 取负并返回 true。若快速路径不适用则返回 false，由后续算法或慢路径处理。

### 21. 慢路径与拒绝无穷

原文件 `include/simdjson/generic/numberparsing.h` L536-559：
```
static bool parse_float_fallback(const uint8_t *ptr, double *outDouble) {
  *outDouble = simdjson::internal::from_chars(reinterpret_cast<const char *>(ptr));
  // We do not accept infinite values.

  // Detecting finite values in a portable manner is ridiculously hard, ideally
  // we would want to do:
  // return !std::isfinite(*outDouble);
  // but that mysteriously fails under legacy/old libc++ libraries, see
  // https://github.com/simdjson/simdjson/issues/1286
  //
  // Therefore, fall back to this solution (the extra parens are there
  // to handle that max may be a macro on windows).
  return !(*outDouble > (std::numeric_limits<double>::max)() || *outDouble < std::numeric_limits<double>::lowest());
}

// Same as parse_float_fallback, but for binary32 (float) values. Going through
// the binary64 fallback and then rounding to binary32 would be subject to
// double rounding, so we run the fallback algorithm directly on binary32.
static bool parse_float_fallback(const uint8_t *ptr, float *outFloat) {
  *outFloat = simdjson::internal::from_chars_float(reinterpret_cast<const char *>(ptr));
  // We do not accept infinite values. See the binary64 version above for why we
  // do not use std::isfinite.
  return !(*outFloat > (std::numeric_limits<float>::max)() || *outFloat < std::numeric_limits<float>::lowest());
}
```

`parse_float_fallback` 用于有效数字超过 19 位或快速路径无法保证结果的场合，调用 `simdjson::internal::from_chars` 把字符串转成 double；注释说明它不做 JSON 语法检查，调用前必须已完成文法验证，且至少存在一个数字。它拒绝无穷值的判断没有使用 `std::isfinite`，而是比较是否大于 `numeric_limits<double>::max()` 或小于 `lowest()`，注释引用 issue 1286 说明旧版 libc++ 上 `std::isfinite` 曾异常失败。554–559 行还有个 float 版本，直接走 `from_chars_float` 以避免 double 再舍入到 float 的双重舍入。

### 22. 指数解析与溢出截断

原文件 `include/simdjson/generic/numberparsing.h` L721-769：
```
simdjson_warn_unused simdjson_inline error_code parse_exponent(simdjson_unused const uint8_t *const src, const uint8_t *&p, int64_t &exponent) {
  // Exp Sign: -123.456e[-]78
  bool neg_exp = ('-' == *p);
  if (neg_exp || '+' == *p) { p++; } // Skip + as well

  // Exponent: -123.456e-[78]
  auto start_exp = p;
  uint64_t exp_number = 0;
  while (parse_digit(*p, exp_number)) { ++p; }
  // parse_digit can wrap this uint64_t. The cap below runs before the
  // conversion to int64_t, because a wrapped value must not be negated.

  // Performance notes: it may seem like combining the two "simdjson_unlikely checks" below into
  // a single simdjson_unlikely path would be faster. The reasoning is sound, but the compiler may
  // not oblige and may, in fact, generate two distinct paths in any case. It might be
  // possible to do uint64_t(p - start_exp - 1) >= 18 but it could end up trading off
  // instructions for a simdjson_likely branch, an unconclusive gain.

  // If there were no digits, it's an error.
  if (simdjson_unlikely(p == start_exp)) {
    return INVALID_NUMBER(src);
  }
  // We have a valid positive exponent in exp_number at this point, except that
  // it may have overflowed.

  // If there were more than 18 digits, we may have overflowed the integer. We have to do
  // something!!!!
  if (simdjson_unlikely(p > start_exp+18)) {
    // Skip leading zeroes: 1e000000000000000000001 is technically valid and does not overflow
    while (*start_exp == '0') { start_exp++; }
    // 19 digits could overflow int64_t and is kind of absurd anyway. We don't
    // support exponents smaller than -999,999,999,999,999,999 and bigger
    // than 999,999,999,999,999,999.
    // We can truncate.
    // Note that 999999999999999999 is assuredly too large. The maximal ieee64 value before
    // infinity is ~1.8e308. The smallest subnormal is ~5e-324. So, actually, we could
    // truncate at 324.
    // Note that there is no reason to fail per se at this point in time.
    // E.g., 0e999999999999999999999 is a fine number.
    if (p > start_exp+18) { exp_number = 999999999999999999; }
  }
  // At this point, exp_number fits in a positive int64_t.
  // It is <= 999,999,999,999,999,999. As long as 'exponent' is in
  // [-8223372036854775808, 8223372036854775808], we won't overflow. Because 'exponent'
  // is bounded in magnitude by the size of the JSON input, we are fine in this universe.
  // To sum it up: the next line should never overflow.
  exponent += (neg_exp ? -int64_t(exp_number) : int64_t(exp_number));
  return SUCCESS;
}
```

`parse_exponent` 先读取可选正负号，随后用 `parse_digit` 累加指数到 `uint64_t`；若一个数字都没有则返回 `INVALID_NUMBER(src)`。指数数字超过 18 位时，先跳过前导零（因此 `1e000000000000000000001` 仍合法），若仍超过 18 位则把指数截断到 `999999999999999999`，注释说明这个上界远超 double 的有限范围与次正规数下界，并且注释还特别指出 `0e999...` 本身仍是合法数字。最后把指数按符号加到 `int64_t exponent` 上并返回 `SUCCESS`。因为 `exp_number` 已限制在 18 位以内，取负与相加不会溢出。

### 23. write_float 的多路写回与范围拒绝

原文件 `include/simdjson/generic/numberparsing.h` L808-860：
```
template<typename W>
simdjson_warn_unused simdjson_inline error_code write_float(const uint8_t *const src, bool negative, uint64_t i, const uint8_t * start_digits, size_t digit_count, int64_t exponent, W &writer) {
  // If we frequently had to deal with long strings of digits,
  // we could extend our code by using a 128-bit integer instead
  // of a 64-bit integer. However, this is uncommon in practice.
  //
  // 9999999999999999999 < 2**64 so we can accommodate 19 digits.
  // If we have a decimal separator, then digit_count - 1 is the number of digits, but we
  // may not have a decimal separator!
  if (simdjson_unlikely(digit_count > 19 && significant_digits(start_digits, digit_count) > 19)) {
    // Ok, chances are good that we had an overflow!
    // this is almost never going to get called!!!
    // we start anew, going slowly!!!
    // This will happen in the following examples:
    // 10000000000000000000000000000000000000000000e+308
    // 3.1415926535897932384626433832795028841971693993751
    //
    // NOTE: We do not pass a reference to the to slow_float_parsing. If we passed our writer
    // reference to it, it would force it to be stored in memory, preventing the compiler from
    // picking it apart and putting into registers. i.e. if we pass it as reference,
    // it gets slow.
    double d;
    error_code error = slow_float_parsing(src, &d);
    writer.append_double(d);
    return error;
  }
  // NOTE: it's weird that the simdjson_unlikely() only wraps half the if, but it seems to get slower any other
  // way we've tried: https://github.com/simdjson/simdjson/pull/990#discussion_r448497331
  // To future reader: we'd love if someone found a better way, or at least could explain this result!
  if (simdjson_unlikely(exponent < simdjson::internal::smallest_power) || (exponent > simdjson::internal::largest_power)) {
    //
    // Important: smallest_power is such that it leads to a zero value.
    // Observe that 18446744073709551615e-343 == 0, i.e. (2**64 - 1) e -343 is zero
    // so something x 10^-343 goes to zero, but not so with  something x 10^-342.
    static_assert(simdjson::internal::smallest_power <= -342, "smallest_power is not small enough");
    //
    if((exponent < simdjson::internal::smallest_power) || (i == 0)) {
      // E.g. Parse "-0.0e-999" into the same value as "-0.0". See https://en.wikipedia.org/wiki/Signed_zero
      WRITE_DOUBLE(negative ? -0.0 : 0.0, src, writer);
      return SUCCESS;
    } else { // (exponent > largest_power) and (i != 0)
      // We have, for sure, an infinite value and simdjson refuses to parse infinite values.
      return INVALID_NUMBER(src);
    }
  }
  double d;
  if (!compute_float_64(exponent, i, negative, d)) {
    // we are almost never going to get here.
    if (!parse_float_fallback(src, &d)) { return INVALID_NUMBER(src); }
  }
  WRITE_DOUBLE(d, src, writer);
  return SUCCESS;
}
```

`write_float` 先判断 `digit_count > 19` 且 `significant_digits(start_digits, digit_count) > 19`，若成立则转入 `slow_float_parsing` 调用 `parse_float_fallback` 并把结果写入 double 条目，失败返回 `INVALID_NUMBER`。否则当 `exponent < smallest_power` 或 `exponent > largest_power` 时：指数过小或有效数字 `i == 0` 写入带符号的 0（包含 `-0.0`），指数过大且 `i != 0` 说明必为无穷，返回 `INVALID_NUMBER` 拒绝。其余情形调用 `compute_float_64`，失败再走 `parse_float_fallback`，最后写入 double。`smallest_power` 的静态断言保证它至少小到 `-342`，因此 `18446744073709551615e-343` 会安全归零。

### 24. parse_number 前半：整数部分、前导零与浮点分派

原文件 `include/simdjson/generic/numberparsing.h` L905-961：
```
template<typename W>
simdjson_warn_unused simdjson_inline error_code parse_number(const uint8_t *const src, W &writer) {
  //
  // Check for minus sign
  //
  bool negative = (*src == '-');
  const uint8_t *p = src + uint8_t(negative);

  //
  // Parse the integer part.
  //
  // PERF NOTE: we don't use is_made_of_eight_digits_fast because large integers like 123456789 are rare
  const uint8_t *const start_digits = p;
  uint64_t i = 0;
  while (parse_digit(*p, i)) { p++; }

  // If there were no digits, or if the integer starts with 0 and has more than one digit, it's an error.
  // Optimization note: size_t is expected to be unsigned.
  size_t digit_count = size_t(p - start_digits);
  if (digit_count == 0 || ('0' == *start_digits && digit_count > 1)) {

#if SIMDJSON_ENABLE_NAN_INF
    // By this point, we know that our input does not begin with a digit. We will attempt
    // to handle NaN/Infinity.

    double d;
    if (compute_nan_inf(p, negative, d)) {
      writer.append_double(d);
      return SUCCESS;
    }
#endif

    return INVALID_NUMBER(src);
  }

  //
  // Handle floats if there is a . or e (or both)
  //
  int64_t exponent = 0;
  bool is_float = false;
  if ('.' == *p) {
    is_float = true;
    ++p;
    SIMDJSON_TRY( parse_decimal_after_separator(src, p, i, exponent) );
    digit_count = int(p - start_digits); // used later to guard against overflows
  }
  if (('e' == *p) || ('E' == *p)) {
    is_float = true;
    ++p;
    SIMDJSON_TRY( parse_exponent(src, p, exponent) );
  }
  if (is_float) {
    const bool dirty_end = jsoncharutils::is_not_structural_or_whitespace(*p);
    SIMDJSON_TRY( write_float(src, negative, i, start_digits, digit_count, exponent, writer) );
    if (dirty_end) { return INVALID_NUMBER(src); }
    return SUCCESS;
  }
```

`parse_number` 先识别负号并让指针前进一位，然后用 `parse_digit` 读取整数部分。若一个数字都没有，或者以 `0` 开头且位数大于 1，就进入错误分支：开启 NaN/Infinity 扩展时尝试 `compute_nan_inf`，成功写入 double 返回 `SUCCESS`，否则返回 `INVALID_NUMBER`。这说明前导零多位数（例如 `01`）在数字解析层被直接拒绝。遇到小数点或指数符号时标记 `is_float` 并分别调用 `parse_decimal_after_separator`、`parse_exponent`；浮点路径先记录下一字符 `dirty_end` 是否为非结构非空白，再执行 `write_float`，最后若 `dirty_end` 为真返回 `INVALID_NUMBER`，用于拒绝 `3.14abc` 之类的尾随字符。

### 25. parse_number 后半：64 位整数、BIGINT 与尾随检查

原文件 `include/simdjson/generic/numberparsing.h` L963-1007：
```
  // The longest negative 64-bit number is 19 digits.
  // The longest positive 64-bit number is 20 digits.
  // We do it this way so we don't trigger this branch unless we must.
  size_t longest_digit_count = negative ? 19 : 20;
  if (digit_count > longest_digit_count) { return BIGINT_NUMBER(src); }
  if (digit_count == longest_digit_count) {
    if (negative) {
      // Anything negative above INT64_MAX+1 is invalid
      if (i > uint64_t(INT64_MAX)+1) { return BIGINT_NUMBER(src);  }
      WRITE_INTEGER(~i+1, src, writer);
      if (jsoncharutils::is_not_structural_or_whitespace(*p)) { return INVALID_NUMBER(src); }
      return SUCCESS;
    // Positive overflow check:
    // - A 20 digit number starting with 2-9 is overflow, because 18,446,744,073,709,551,615 is the
    //   biggest uint64_t.
    // - A 20 digit number starting with 1 is overflow if it is less than INT64_MAX.
    //   If we got here, it's a 20 digit number starting with the digit "1".
    // - If a 20 digit number starting with 1 overflowed (i*10+digit), the result will be smaller
    //   than 1,553,255,926,290,448,384.
    // - That is smaller than the smallest possible 20-digit number the user could write:
    //   10,000,000,000,000,000,000.
    // - Therefore, if the number is positive and lower than that, it's overflow.
    // - The value we are looking at is less than or equal to INT64_MAX.
    //
    }  else if (src[0] != uint8_t('1') || i <= uint64_t(INT64_MAX)) { return BIGINT_NUMBER(src); }
  }

  // Write unsigned if it does not fit in a signed integer.
  if (i > uint64_t(INT64_MAX)) {
    WRITE_UNSIGNED(i, src, writer);
  } else {
#if SIMDJSON_MINUS_ZERO_AS_FLOAT
    if(i == 0 && negative) {
      // We have to write -0.0 instead of 0
      WRITE_DOUBLE(-0.0, src, writer);
    } else {
      WRITE_INTEGER(negative ? (~i+1) : i, src, writer);
    }
#else
  WRITE_INTEGER(negative ? (~i+1) : i, src, writer);
#endif
  }
  if (jsoncharutils::is_not_structural_or_whitespace(*p)) { return INVALID_NUMBER(src); }
  return SUCCESS;
}
```

整数路径先取最长位数：负数 19 位、正数 20 位，超过即返回 `BIGINT_NUMBER`（宏映射为 `BIGINT_ERROR`）。恰好等于最长位数时，负数检查 `i > INT64_MAX + 1`，正数检查首位不是 `1` 或 `i <= INT64_MAX`，溢出都视为 BIGINT。随后如果 `i > INT64_MAX` 写无符号条目，否则在 `SIMDJSON_MINUS_ZERO_AS_FLOAT` 开启且 `i == 0 && negative` 时写 `-0.0`，其他情况写补码负整数或正整数。最后再检查 `*p` 是否为结构或空白，不是则返回 `INVALID_NUMBER`。这解释了为什么同为大整数，超过 64 位的输入在默认构建报 `BIGINT_ERROR`，而开启 `number_as_string` 后可以按 `BIGINT` 元素保留原文本。

### 26. codepoint_to_utf8 的编码分支

原文件 `include/simdjson/generic/jsoncharutils.h` L52-79：
```
simdjson_inline size_t codepoint_to_utf8(uint32_t cp, uint8_t *c) {
  if (cp <= 0x7F) {
    c[0] = uint8_t(cp);
    return 1; // ascii
  }
  if (cp <= 0x7FF) {
    c[0] = uint8_t((cp >> 6) + 192);
    c[1] = uint8_t((cp & 63) + 128);
    return 2; // universal plane
    //  Surrogates are treated elsewhere...
    //} //else if (0xd800 <= cp && cp <= 0xdfff) {
    //  return 0; // surrogates // could put assert here
  } else if (cp <= 0xFFFF) {
    c[0] = uint8_t((cp >> 12) + 224);
    c[1] = uint8_t(((cp >> 6) & 63) + 128);
    c[2] = uint8_t((cp & 63) + 128);
    return 3;
  } else if (cp <= 0x10FFFF) { // if you know you have a valid code point, this
                               // is not needed
    c[0] = uint8_t((cp >> 18) + 240);
    c[1] = uint8_t(((cp >> 12) & 63) + 128);
    c[2] = uint8_t(((cp >> 6) & 63) + 128);
    c[3] = uint8_t((cp & 63) + 128);
    return 4;
  }
  // will return 0 when the code point was too large.
  return 0; // bad r
}
```

`codepoint_to_utf8(cp, c)` 按码点范围写出 1 到 4 字节 UTF-8 并返回字节数：`<= 0x7F` 写 1 字节；`<= 0x7FF` 写两字节；`<= 0xFFFF` 写三字节（注释说代理区已在调用方处理，所以这里不特别拦截）；`<= 0x10FFFF` 写四字节；超过 `0x10FFFF` 返回 0 表示非法。它被 `handle_unicode_codepoint` 调用，后者的返回条件就是“写入长度大于 0”。由于高位非法十六进制经过 `hex_to_u32_nocheck` 后会在高 16 位置 1，合成出的码点必然超过 `0x10FFFF`，从而在此函数返回 0，形成非法 `\uXXXX` 的统一兜底。

### 27. ASCII 快路径与十六进制转换的辅助函数

原文件 `include/simdjson/generic/jsoncharutils.h` L17-38：
```
simdjson_inline uint32_t is_not_structural_or_whitespace(uint8_t c) {
  return internal::structural_or_whitespace_negated[c];
}

simdjson_inline uint32_t is_structural_or_whitespace(uint8_t c) {
  return internal::structural_or_whitespace[c];
}

// returns a value with the high 16 bits set if not valid
// otherwise returns the conversion of the 4 hex digits at src into the bottom
// 16 bits of the 32-bit return register
//
// see
// https://lemire.me/blog/2019/04/17/parsing-short-hexadecimal-strings-efficiently/
static inline uint32_t hex_to_u32_nocheck(
    const uint8_t *src) { // strictly speaking, static inline is a C-ism
  uint32_t v1 = internal::digit_to_val32[630 + src[0]];
  uint32_t v2 = internal::digit_to_val32[420 + src[1]];
  uint32_t v3 = internal::digit_to_val32[210 + src[2]];
  uint32_t v4 = internal::digit_to_val32[0 + src[3]];
  return v1 | v2 | v3 | v4;
}
```

`is_not_structural_or_whitespace(c)` 与 `is_structural_or_whitespace(c)` 直接查询 `internal::structural_or_whitespace_negated` 和 `structural_or_whitespace` 两张 256 项表，供原子与数字的尾随字符检查使用。`hex_to_u32_nocheck(src)` 用四张 `digit_to_val32` 表分别读取四个十六进制字符，按 `630`、`420`、`210`、`0` 的偏移量查表并或出结果；如果某个字符不是十六进制数字，对应表项的高位为 1，于是返回值高 16 位被置 1，注释称之为“高位被设置表示非法”。它不做范围判断，把合法性检查留给调用方，例如 `handle_unicode_codepoint` 会看结果是否落在允许码点范围内。
