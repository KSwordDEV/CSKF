# 拆解注释 02：Stage 1 结构索引、UTF-8 与文档切分

本篇围绕 simdjson 标签 `v5.5.0`（解引用提交 `a4d43ea3620344f64e058a896ed9c9237f57d924`）的 Stage 1 通用源码：`src/generic/stage1/` 下的结构索引器、块读取器、JSON 扫描器、字符串与转义扫描器、注释扫描器、注释剥离器、最小化器、文档切分与 UTF-8 校验算法，节选 28 处上游源码并逐段说明。所有行号均对应固定提交的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 simdjson、CMake、编译器或其任何依赖，未运行任何扫描、校验或测试，结论未执行、未实测。

## 一、结构索引器的写入、入口与快速路径

### 1. bit_indexer 的索引写入

原文件 `src/generic/stage1/json_structural_indexer.h` L94-124：
```
  simdjson_inline void write(uint32_t idx, uint64_t bits) {
    // In some instances, the next branch is expensive because it is mispredicted.
    // Unfortunately, in other cases,
    // it helps tremendously.
    if (bits == 0)
        return;

    uint32_t *dst = this->tail;
    int cnt = static_cast<int>(count_ones(bits));

#if SIMDJSON_PREFER_REVERSE_BITS
    bits = reverse_bits(bits);
#endif
#ifdef SIMDJSON_STRUCTURAL_INDEXER_STEP
    static constexpr const int STEP = SIMDJSON_STRUCTURAL_INDEXER_STEP;
#else
    static constexpr const int STEP = 4;
#endif
    static constexpr const int STEP_UNTIL = 24;

    write_indexes_stepped<0, STEP_UNTIL, STEP>(dst, idx, bits, cnt);
    SIMDJSON_IF_CONSTEXPR (STEP_UNTIL < 64) {
      if (simdjson_unlikely(STEP_UNTIL < cnt)) {
        for (int i=STEP_UNTIL; i<cnt; i++) {
          write_index(dst, idx, bits, i);
        }
      }
    }

    this->tail = dst + cnt;
  }
```

`bit_indexer::write` 在 `bits == 0` 时直接返回，否则先数置位个数，再按 `SIMDJSON_PREFER_REVERSE_BITS` 决定是否反转位序，然后以固定步长调用 `write_indexes_stepped<0, 24, STEP>` 批量写出前 24 个结构位置，超过 24 的部分回落到逐个 `write_index`，最后把 `tail` 前进 `cnt`。`STEP` 可由 `SIMDJSON_STRUCTURAL_INDEXER_STEP` 覆盖，默认为 4；第 91–92 行还允许后端定义 `SIMDJSON_GENERIC_JSON_STRUCTURAL_INDEXER_CUSTOM_BIT_INDEXER` 接管此函数，icelake 与 arm64 就采用了自定义版本。这个函数把每个 64 字节块中的结构字符掩码转成单调递增的 `structural_indexes` 数组。

### 2. 流式窗口的 UTF-8 尾部裁剪

原文件 `src/generic/stage1/json_structural_indexer.h` L160-178：
```
simdjson_inline size_t trim_partial_utf8(const uint8_t *buf, size_t len) {
  if (simdjson_unlikely(len < 3)) {
    switch (len) {
      case 2:
        if (buf[len-1] >= 0xc0) { return len-1; } // 2-, 3- and 4-byte characters with only 1 byte left
        if (buf[len-2] >= 0xe0) { return len-2; } // 3- and 4-byte characters with only 2 bytes left
        return len;
      case 1:
        if (buf[len-1] >= 0xc0) { return len-1; } // 2-, 3- and 4-byte characters with only 1 byte left
        return len;
      case 0:
        return len;
    }
  }
  if (buf[len-1] >= 0xc0) { return len-1; } // 2-, 3- and 4-byte characters with only 1 byte left
  if (buf[len-2] >= 0xe0) { return len-2; } // 3- and 4-byte characters with only 1 byte left
  if (buf[len-3] >= 0xf0) { return len-3; } // 4-byte characters with only 3 bytes left
  return len;
}
```

`trim_partial_utf8` 只检查缓冲区最后最多 3 个字节：若最后一个字节 `>= 0xc0` 则裁掉 1 字节，若倒数第二字节 `>= 0xe0` 则裁掉 2 字节，若倒数第三字节 `>= 0xf0` 则裁掉 3 字节，其余返回原长度。它的适用前提是流式切分，把窗口末尾可能被截断的多字节字符留给下一个窗口，避免把正常截断误报成 `UTF8_ERROR`。当裁剪后长度为 0 时，`index` 直接返回 `UTF8_ERROR`，这对应整个窗口只有一个不完整多字节序列的情况。

### 3. index 入口：容量、空输入、单原子与短路路径

原文件 `src/generic/stage1/json_structural_indexer.h` L197-232：
```
template<size_t STEP_SIZE>
error_code json_structural_indexer::index(const uint8_t *buf, size_t len, dom_parser_implementation &parser, stage1_mode partial) noexcept {
  if (simdjson_unlikely(len > parser.capacity())) { return CAPACITY; }
  // We guard the rest of the code so that we can assume that len > 0 throughout.
  if (len == 0) { return EMPTY; }
  // Lone atoms only on a complete (non-streaming) buffer. Streaming windows
  // have different truncation and partial-scalar rules.
  if (partial == stage1_mode::regular && len <= 64 && buf[0] != '{' && buf[0] != '[' && buf[0] != '"') {
    error_code atom = simdjson::internal::try_stage1_lone_atom(parser, buf, len);
    if (atom != UNINITIALIZED) { return atom; }
  }
  if (partial == stage1_mode::regular && !parser._unpadded && len <= 128) {
    return len <= 64 ? index_small<1>(buf, len, parser) : index_small<2>(buf, len, parser);
  }
  if (is_streaming(partial)) {
    len = trim_partial_utf8(buf, len);
    // If you end up with an empty window after trimming
    // the partial UTF-8 bytes, then chances are good that you
    // have an UTF-8 formatting error.
    if(len == 0) { return UTF8_ERROR; }
  }
  buf_block_reader<STEP_SIZE> reader(buf, len);
  json_structural_indexer indexer(parser.structural_indexes.get());

  // Read all but the last block
  while (reader.has_full_block()) {
    indexer.step<STEP_SIZE>(reader.full_block(), reader);
  }
  // Take care of the last block (will always be there unless file is empty which is
  // not supposed to happen.)
  simdjson_indeterminate uint8_t block[STEP_SIZE];
  const size_t remaining = parser._unpadded ? reader.get_remainder(block) : reader.get_remainder_padded(block);
  if (simdjson_unlikely(remaining == 0)) { return UNEXPECTED_ERROR; }
  indexer.step<STEP_SIZE>(block, reader);
  return indexer.finish(parser, reader.block_index(), len, partial);
}
```

`index<STEP_SIZE>` 先检查 `len > parser.capacity()` 返回 `CAPACITY`，再对 `len == 0` 返回 `EMPTY`，从而保证后续代码可假设 `len > 0`。常规非流式且长度不超过 64、首字节不是 `{`、`[`、`"` 的输入走 `try_stage1_lone_atom` 单原子快速路径；常规、有填充且长度不超过 128 的输入走 `index_small<1>` 或 `index_small<2>`；流式模式先用 `trim_partial_utf8` 裁剪。之后循环处理完整块，最后一块按 `parser._unpadded` 选择 `get_remainder` 或 `get_remainder_padded`，再调用 `finish`。这些短路分支解释了为什么小文档与 `parse_unpadded` 的路径和普通块循环不同。

### 4. index_small 小文档路径

原文件 `src/generic/stage1/json_structural_indexer.h` L243-275：
```
template<size_t BLOCKS>
simdjson_inline error_code json_structural_indexer::index_small(const uint8_t *buf, size_t len, dom_parser_implementation &parser) noexcept {
  json_structural_indexer indexer(parser.structural_indexes.get());
  alignas(64) uint8_t block[64 * BLOCKS];
  buf_block_reader<64 * BLOCKS> reader(buf, len);
  reader.get_remainder_padded(block);
  simd::simd8x64<uint8_t> in_1(block);
  json_block block_1 = indexer.scanner.next(in_1);
  SIMDJSON_IF_CONSTEXPR (BLOCKS == 1) {
    indexer.next(in_1, block_1, 0);
  } else {
    simd::simd8x64<uint8_t> in_2(block + 64);
    json_block block_2 = indexer.scanner.next(in_2);
    indexer.next(in_1, block_1, 0);
    indexer.next(in_2, block_2, 64);
  }
  indexer.indexer.write(uint32_t(64 * BLOCKS - 64), indexer.prev_structurals);
  const error_code error = indexer.scanner.finish();
  const uint32_t n = uint32_t(indexer.indexer.tail - parser.structural_indexes.get());
  parser.n_structural_indexes = n;
  parser.structural_indexes[n] = uint32_t(len);
  parser.structural_indexes[n + 1] = uint32_t(len);
  parser.structural_indexes[n + 2] = 0;
  parser.next_structural_index = 0;
  if (simdjson_unlikely(error != SUCCESS)) {
    return unclosed_string_error(buf, len, indexer.unescaped_chars_error != 0, indexer.checker.errors() != SUCCESS);
  }
  if (indexer.unescaped_chars_error) { return UNESCAPED_CHARS; }
  // The bytes past len are spaces: no index exceeds len, unlike in finish().
  if (simdjson_unlikely(n == 0)) { return EMPTY; }
  indexer.checker.check_eof();
  return indexer.checker.errors();
}
```

`index_small<BLOCKS>` 把不足一个或两个 64 字节块的输入放进栈上的对齐缓冲区，用 `get_remainder_padded` 补齐成 64 或 128 字节，随即调用扫描器与 `next`，写出最后一个块的 `prev_structurals`，然后检查 `scanner.finish()`。注意它把 `structural_indexes[n]`、`[n+1]` 写成 `len`、`[n+2]` 写成 0 作为哨兵，`n == 0` 返回 `EMPTY`，最后调用 `check_eof()` 并返回 UTF-8 检查器结果。因为 padding 字节被替换为空格，`index_small` 的注释强调不会有索引越过 `len`；这一点与完整块循环末尾的哨兵处理不同。

### 5. 块步进与结构掩码延迟写出

原文件 `src/generic/stage1/json_structural_indexer.h` L277-304：
```
template<>
simdjson_inline void json_structural_indexer::step<128>(const uint8_t *block, buf_block_reader<128> &reader) noexcept {
  simd::simd8x64<uint8_t> in_1(block);
  simd::simd8x64<uint8_t> in_2(block+64);
  json_block block_1 = scanner.next(in_1);
  json_block block_2 = scanner.next(in_2);
  this->next(in_1, block_1, reader.block_index());
  this->next(in_2, block_2, reader.block_index()+64);
  reader.advance();
}

template<>
simdjson_inline void json_structural_indexer::step<64>(const uint8_t *block, buf_block_reader<64> &reader) noexcept {
  simd::simd8x64<uint8_t> in_1(block);
  json_block block_1 = scanner.next(in_1);
  this->next(in_1, block_1, reader.block_index());
  reader.advance();
}

simdjson_inline void json_structural_indexer::next(const simd::simd8x64<uint8_t>& in, const json_block& block, size_t idx) {
  uint64_t unescaped = in.lteq(0x1F);
#if SIMDJSON_UTF8VALIDATION
  checker.check_next_input(in);
#endif
  indexer.write(uint32_t(idx-64), prev_structurals); // Output *last* iteration's structurals to the parser
  prev_structurals = block.structural_start();
  unescaped_chars_error |= block.non_quote_inside_string(unescaped);
}
```

`step<128>` 与 `step<64>` 分别一次处理两个或一个 64 字节块：先扫描器 `scanner.next`，再调用 `next`，然后 `reader.advance()`。`next` 计算当前块中 `<= 0x1F` 的控制字符掩码，选择性地送入 UTF-8 检查器，然后把上一轮累积的 `prev_structurals` 写入 `idx - 64` 位置，并用当前块的 `block.structural_start()` 更新它，最后把控制字符中位于字符串内的位置累加到 `unescaped_chars_error`。因为结构掩码延迟一个块写出，`finish` 必须再补写一次最后一个块，这个设计也是栈上 `index_small` 结尾要手动 `write` 的原因。

## 二、扫描器与字符串、转义、注释状态

### 6. 结构起点与潜在结构起点

原文件 `src/generic/stage1/json_scanner.h` L39-71：
```
  /**
   * The start of structurals.
   * In simdjson prior to v0.3, these were called the pseudo-structural characters.
   **/
  simdjson_inline uint64_t structural_start() const noexcept { return potential_structural_start() & _string.not_string_tail(); }
  /** All JSON whitespace (i.e. not in a string) */
  simdjson_inline uint64_t whitespace() const noexcept { return non_quote_outside_string(_characters.whitespace()); }

  // Helpers

  /** Whether the given characters are inside a string (only works on non-quotes) */
  simdjson_inline uint64_t non_quote_inside_string(uint64_t mask) const noexcept { return _string.non_quote_inside_string(mask); }
  /** Whether the given characters are outside a string (only works on non-quotes) */
  simdjson_inline uint64_t non_quote_outside_string(uint64_t mask) const noexcept { return _string.non_quote_outside_string(mask); }

  // string and escape characters
  json_string_block _string;
  // whitespace, structural characters ('operators'), scalars
  json_character_block _characters;
  // whether the previous character is an operator, white space or a quote (or the start of the document)
  uint64_t _follows_scalar_end;
private:
  // Potential structurals (i.e. disregarding strings)

  /**
   * structural elements ([,],{,},:, comma) plus scalar starts like 123, true and "abc".
   * They may reside inside a string.
   **/
  simdjson_inline uint64_t potential_structural_start() const noexcept {
    // A scalar (anything but operators and white space, so letters, numbers, quotes) starts after an
    // operator, white space or a quote. The operators are kept anyway, so only white space is removed.
    return _characters.op() | (_follows_scalar_end & ~_characters.whitespace());
  }
```

`structural_start()` 等于 `potential_structural_start() & _string.not_string_tail()`，即先取所有潜在结构位置，再剔除字符串内部和起始引号，但保留结束引号。`potential_structural_start()` 是操作符掩码 `_characters.op()` 与“前一字符是操作符、空白或引号（或文档开头）”且不是空白的掩码的并集，注释说明这样标量（数字、字母、引号）的起始位置也会进入候选，之后由字符串状态过滤。`whitespace()`、`non_quote_inside_string()` 与 `non_quote_outside_string()` 都只是对字符串位图的简单掩码组合。

### 7. 块扫描器 next 与结束检查

原文件 `src/generic/stage1/json_scanner.h` L109-144：
```
simdjson_inline uint64_t follows(const uint64_t match, uint64_t &overflow) {
  const uint64_t result = match << 1 | overflow;
  overflow = match >> 63;
  return result;
}

simdjson_inline json_block json_scanner::next(const simd::simd8x64<uint8_t>& in) {
  json_string_block strings = string_scanner.next(in);
  // identifies the white-space and the structural characters
  json_character_block characters = json_character_block::classify(in);
  // The term "scalar" refers to anything except structural characters and white space
  // (so letters, numbers, quotes). A scalar starts right after the end of something else:
  // an operator, white space or a quote. follows_scalar_end marks every character in that
  // position; potential_structural_start() removes the white space from it and adds the
  // operators, which leaves the operators and the scalar starts.
  //
  // A terminal quote should either be followed by a structural character (comma, brace, bracket, colon)
  // or nothing. However, we still want ' "a string"true ' to mark the 't' of 'true' as a potential
  // pseudo-structural character just like we would if we had  ' "a string" true '; otherwise we
  // may need to add an extra check when parsing strings.
  //
  // Performance: there are many ways to skin this cat.
  const uint64_t scalar_end = characters.op() | characters.whitespace() | strings.quote();
  uint64_t follows_scalar_end = follows(scalar_end, prev_scalar_end);
  // We are returning a function-local object so either we get a move constructor
  // or we get copy elision.
  return json_block(
    strings,// strings is a function-local object so either it moves or the copy is elided.
    characters,
    follows_scalar_end
  );
}

simdjson_warn_unused simdjson_inline error_code json_scanner::finish() {
  return string_scanner.finish();
}
```

`follows(match, overflow)` 把 64 位掩码左移一位并带入上一块溢出的最高位，实现跨块“紧随前一字符”的掩码。`json_scanner::next` 依次调用 `string_scanner.next(in)` 与 `json_character_block::classify(in)`，再用 `characters.op()`、`characters.whitespace()`、`strings.quote()` 的并集算出 `scalar_end`，经过 `follows` 得到 `follows_scalar_end`，最后把三个部分封成 `json_block`。注释提到结束引号后紧跟 `true` 时仍会把 `t` 标成潜在结构起点，这样 stage 2 不必在字符串解析里额外加判断。`finish()` 直接转发给字符串扫描器的 `finish()`。

### 8. json_string_block 的位含义

原文件 `src/generic/stage1/json_string_scanner.h` L14-38：
```
struct json_string_block {
  // We spell out the constructors in the hope of resolving inlining issues with Visual Studio 2017
  simdjson_really_inline json_string_block(uint64_t escaped, uint64_t quote, uint64_t outside_string) :
  _escaped(escaped), _quote(quote), _outside_string(outside_string) {}

  // Escaped characters (characters following an escape() character)
  simdjson_really_inline uint64_t escaped() const { return _escaped; }
  // Real (non-backslashed) quotes
  simdjson_really_inline uint64_t quote() const { return _quote; }
  // Only characters inside the string (not including the quotes)
  simdjson_really_inline uint64_t string_content() const { return ~(_outside_string | _quote); }
  // Return a mask of whether the given characters are inside a string (only works on non-quotes)
  simdjson_really_inline uint64_t non_quote_inside_string(uint64_t mask) const { return mask & ~_outside_string; }
  // Return a mask of whether the given characters are inside a string (only works on non-quotes)
  simdjson_really_inline uint64_t non_quote_outside_string(uint64_t mask) const { return mask & _outside_string; }
  // The characters that are neither inside a string nor its end quote
  simdjson_really_inline uint64_t not_string_tail() const { return _outside_string ^ _quote; }

  // escaped characters (backslashed--does not include the hex characters after \u)
  uint64_t _escaped;
  // real quotes (non-escaped ones)
  uint64_t _quote;
  // all characters outside a string plus the end quotes
  uint64_t _outside_string;
};
```

结构体保存三个 64 位掩码：`_escaped` 表示前一个字符是反斜杠而自身未必被转义的位置，`_quote` 表示未被转义的真实引号，`_outside_string` 表示字符串外部加上结束引号的位置。基于这三者，`string_content()` 返回既不在字符串外也不在引号中的位置；`non_quote_inside_string(mask)` 取 `mask & ~_outside_string`；`not_string_tail()` 取 `_outside_string ^ _quote`，即只排除字符串内部但把结束引号保留为结构字符。注释强调这三个掩码对“非引号字符”的语义最准确，引号本身的处理由专门的几个方法承担。

### 9. 字符串状态推进与未闭合判定

原文件 `src/generic/stage1/json_string_scanner.h` L62-93：
```
simdjson_really_inline json_string_block json_string_scanner::next(const simd::simd8x64<uint8_t>& in) {
  const uint64_t backslash = in.eq('\\');
  const uint64_t escaped = escape_scanner.next(backslash).escaped;
  const uint64_t quote = in.eq('"') & ~escaped;

  //
  // prefix_xor flips on bits inside the string (and flips off the end quote).
  //
  // Then we xor with prev_outside_string (all ones when the previous block ended outside a string):
  // the result marks the characters outside strings plus the end quotes. Keeping this complement
  // spares the later masks a NOT.
  //
  const uint64_t outside_string = prefix_xor(quote) ^ prev_outside_string;

  //
  // Check whether we are outside a string at the end of the block so the next block will know
  //
  prev_outside_string = uint64_t(static_cast<int64_t>(outside_string) >> 63);

  // Use ^ to turn the beginning quote off, and the end quote on.

  // We are returning a function-local object so either we get a move constructor
  // or we get copy elision.
  return json_string_block(escaped, quote, outside_string);
}

simdjson_really_inline error_code json_string_scanner::finish() {
  if (~prev_outside_string) {
    return UNCLOSED_STRING;
  }
  return SUCCESS;
}
```

`json_string_scanner::next` 先求反斜杠掩码，交给 `escape_scanner.next` 得到被转义位置，再取 `in.eq('"') & ~escaped` 作为真实引号；`prefix_xor(quote)` 在引号之间翻转，得到字符串内部状态，再与上一块保留的 `prev_outside_string` 异或，形成 `outside_string`。块尾状态由算术右移 63 位保存到 `prev_outside_string`。`finish()` 在 `~prev_outside_string` 非零即仍处于字符串内部时返回 `UNCLOSED_STRING`，否则返回 `SUCCESS`。这段是流式解析中“字符串跨块延续”和“引号成对性”的核心状态机。

### 10. 转义扫描的掩码算法

原文件 `src/generic/stage1/json_escape_scanner.h` L50-74：
```
  simdjson_really_inline escaped_and_escape next(uint64_t backslash) noexcept {

#if !SIMDJSON_SKIP_BACKSLASH_SHORT_CIRCUIT
    if (!backslash) { return {next_escaped_without_backslashes(), 0}; }
#endif

    // |                                | Mask (shows characters instead of 1's) | Depth | Instructions        |
    // |--------------------------------|----------------------------------------|-------|---------------------|
    // | string                         | `\\n_\\\n___\\\n___\\\\___\\\\__\\\`   |       |                     |
    // |                                | `    even   odd    even   odd   odd`   |       |                     |
    // | potential_escape               | ` \  \\\    \\\    \\\\   \\\\  \\\`   | 1     | 1 (backslash & ~first_is_escaped)
    // | escape_and_terminal_code       | ` \n \ \n   \ \n   \ \    \ \   \ \`   | 5     | 5 (next_escape_and_terminal_code())
    // | escaped                        | `\    \ n    \ n    \ \    \ \   \ ` X | 6     | 7 (escape_and_terminal_code ^ (potential_escape | first_is_escaped))
    // | escape                         | `    \ \    \ \    \ \    \ \   \ \`   | 6     | 8 (escape_and_terminal_code & backslash)
    // | first_is_escaped               | `\                                 `   | 7 (*) | 9 (escape >> 63) ()
    //                                                                               (*) this is not needed until the next iteration
    uint64_t escape_and_terminal_code = next_escape_and_terminal_code(backslash & ~this->next_is_escaped);
    uint64_t escaped = escape_and_terminal_code ^ (backslash | this->next_is_escaped);
    uint64_t escape = escape_and_terminal_code & backslash;
    this->next_is_escaped = escape >> 63;
    return {escaped, escape};
  }

private:
  static constexpr const uint64_t ODD_BITS = 0xAAAAAAAAAAAAAAAAULL;
```

`next(backslash)` 在未启用短路径时有反斜杠才进入计算，调用 `next_escape_and_terminal_code(backslash & ~next_is_escaped)` 得到“转义字符与终止码”掩码，再异或 `backslash | next_is_escaped` 得 `escaped`，与 `backslash` 相与得真正的 `escape`，并把最高位移出保存为下一块的 `next_is_escaped`。`ODD_BITS` 固定为 `0xAAAAAAAAAAAAAAAAULL`，用于后面对齐奇偶位置的连续反斜杠。注意这里只处理反斜杠的转义奇偶性，`\uXXXX` 的十六进制内容校验留给 stage 2 的字符串解析。

### 11. 注释扫描器的状态与尾随逗号记录

原文件 `src/generic/stage1/json_comment_scanner.h` L31-65：
```
  enum state : uint8_t {
    NORMAL,
    NORMAL_ESCAPED,
    IN_STRING,
    IN_STRING_ESCAPED,
    SLASH, // A slash outside of strings, at slash_index.
    LINE_COMMENT,
    BLOCK_COMMENT,
    BLOCK_COMMENT_STAR
  };

  static constexpr int NO_CHARACTER = -1;
  static constexpr size_t NO_COMMA = SIZE_MAX;

  state current{NORMAL};
  size_t slash_index{0};
  // The last character outside of strings and comments that is not white space.
  int last{NO_CHARACTER};
  // A comma that follows a value, and that only white space and comments follow.
  size_t comma{NO_COMMA};

  static simdjson_inline bool is_space(uint8_t c) noexcept {
    return c == ' ' || c == '\t' || c == '\n' || c == '\r';
  }
  static simdjson_inline bool follows_value(int c) noexcept {
    return c != NO_CHARACTER && c != '[' && c != '{' && c != ',' && c != ':';
  }

  // Records the character c at i, outside of strings and comments, which is
  // not white space. An escaped character is neither a comma nor a bracket.
  simdjson_inline void significant(uint8_t *buf, size_t i, uint8_t c, bool escaped) noexcept {
    if (!escaped && (c == ']' || c == '}') && comma != NO_COMMA) { buf[comma] = ' '; }
    comma = (!escaped && c == ',' && follows_value(last)) ? i : NO_COMMA;
    last = c;
  }
```

注释扫描器共有 `NORMAL`、`NORMAL_ESCAPED`、`IN_STRING`、`IN_STRING_ESCAPED`、`SLASH`、`LINE_COMMENT`、`BLOCK_COMMENT`、`BLOCK_COMMENT_STAR` 八个状态，其中前四个是 SIMD 注释剥离器可以跨块承接的状态。`significant()` 在字符串和注释之外的字符上记录 `last` 与 `comma`：当遇到 `]` 或 `}` 且此前有候选逗号时，把候选逗号位置改写为空格（即去尾随逗号）；候选逗号只在它前面是“值结束”性质的非空白字符时设置。`is_space` 只认空格、制表、换行、回车，`follows_value` 明确排除了 `[`、`{`、`,`、`:` 和空状态，因此 `[,]` 与 `[1,,]` 里的逗号不会被当成尾随逗号。

### 12. 逐字节注释扫描

原文件 `src/generic/stage1/json_comment_scanner.h` L81-134：
```
  simdjson_inline void scan(uint8_t *buf, size_t start, size_t end) noexcept {
    state s = current;
    for (size_t i = start; i < end; i++) {
      const uint8_t c = buf[i];
      switch (s) {
      case NORMAL:
        s = normal(buf, i, c);
        break;
      case NORMAL_ESCAPED:
        if (!is_space(c)) { significant(buf, i, c, true); }
        s = NORMAL;
        break;
      case IN_STRING:
        if (c == '"') {
          s = NORMAL;
        } else if (c == '\\') {
          s = IN_STRING_ESCAPED;
        }
        break;
      case IN_STRING_ESCAPED:
        s = IN_STRING;
        break;
      case SLASH:
        if (c == '/' || c == '*') {
          buf[slash_index] = ' ';
          buf[i] = ' ';
          s = (c == '/') ? LINE_COMMENT : BLOCK_COMMENT;
        } else {
          significant(buf, slash_index, '/', false);
          s = normal(buf, i, c);
        }
        break;
      case LINE_COMMENT:
        if (c == '\n' || c == '\r') {
          s = NORMAL;
        } else {
          buf[i] = ' ';
        }
        break;
      case BLOCK_COMMENT:
      case BLOCK_COMMENT_STAR:
        if (c == '/' && s == BLOCK_COMMENT_STAR) {
          s = NORMAL;
        } else {
          s = (c == '*') ? BLOCK_COMMENT_STAR : BLOCK_COMMENT;
        }
        if (c != '\n' && c != '\r') {
          buf[i] = ' ';
        }
        break;
      }
    }
    current = s;
  }
```

`scan(buf, start, end)` 以 `current` 状态为起点逐字节处理区间：`NORMAL` 状态调用 `normal()`；`NORMAL_ESCAPED` 把被转义字符按非空白计入 `significant` 后回到 `NORMAL`；`IN_STRING` 识别引号与反斜杠并在转义时进入 `IN_STRING_ESCAPED`；`SLASH` 只有后随 `/` 或 `*` 才把斜杠与注释首字符改为空格，否则把斜杠当作普通字符重新处理；行注释保留换行符，块注释用 `BLOCK_COMMENT_STAR` 追踪 `*/` 结束，除换行和回车外全部写成空格。注释剥离保持文本长度不变并保留 LF、CR，目的是不改变后续偏移与行号。

### 13. 注释扫描收尾错误

原文件 `src/generic/stage1/json_comment_scanner.h` L136-147：
```
  simdjson_inline error_code finish() const noexcept {
    switch (current) {
    case IN_STRING:
    case IN_STRING_ESCAPED:
      return UNCLOSED_STRING;
    case BLOCK_COMMENT:
    case BLOCK_COMMENT_STAR:
      return UNCLOSED_COMMENT;
    default:
      return SUCCESS;
    }
  }
```

`finish()` 在结束时仍处于 `IN_STRING` 或 `IN_STRING_ESCAPED` 返回 `UNCLOSED_STRING`，处于 `BLOCK_COMMENT` 或 `BLOCK_COMMENT_STAR` 返回 `UNCLOSED_COMMENT`，其余返回 `SUCCESS`。这里没有为 `SLASH` 单独报错，说明单独的斜杠会被当作普通字符保留，而不是语法错误。行注释在文本末尾没有换行也算正常结束，因为状态已是 `LINE_COMMENT`。这与 JSONC 常见约定一致，也为后面 `strip_comments` 的错误码表提供静态依据。

## 三、Stage 1 收尾与流式文档切分

### 14. finish 前半：扫描收尾、哨兵与错误优先级

原文件 `src/generic/stage1/json_structural_indexer.h` L320-373：
```
simdjson_inline error_code json_structural_indexer::finish(dom_parser_implementation &parser, size_t idx, size_t len, stage1_mode partial) {
  // Write out the final iteration's structurals
  indexer.write(uint32_t(idx-64), prev_structurals);
  error_code error = scanner.finish();
  // We deliberately break down the next expression so that it is
  // human readable.
  const bool should_we_exit = is_streaming(partial) ?
    ((error != SUCCESS) && (error != UNCLOSED_STRING)) // when partial we tolerate UNCLOSED_STRING
    : (error != SUCCESS); // if partial is false, we must have SUCCESS
  const bool have_unclosed_string = (error == UNCLOSED_STRING);
  parser.n_structural_indexes = uint32_t(indexer.tail - parser.structural_indexes.get());
  /***
   * The On-Demand API requires special padding.
   *
   * This is related to https://github.com/simdjson/simdjson/issues/906
   * Basically, we want to make sure that if the parsing continues beyond the last (valid)
   * structural character, it quickly stops.
   * Only three structural characters can be repeated without triggering an error in JSON:  [,] and }.
   * We repeat the padding character (at 'len'). We don't know what it is, but if the parsing
   * continues, then it must be [,] or }.
   * Suppose it is ] or }. We backtrack to the first character, what could it be that would
   * not trigger an error? It could be ] or } but no, because you can't start a document that way.
   * It can't be a comma, a colon or any simple value. So the only way we could continue is
   * if the repeated character is [. But if so, the document must start with [. But if the document
   * starts with [, it should end with ]. If we enforce that rule, then we would get
   * ][[ which is invalid.
   *
   * This is illustrated with the test array_iterate_unclosed_error() on the following input:
   * R"({ "a": [,,)"
   **/
  parser.structural_indexes[parser.n_structural_indexes] = uint32_t(len); // used later in partial == stage1_mode::streaming_final
  parser.structural_indexes[parser.n_structural_indexes + 1] = uint32_t(len);
  parser.structural_indexes[parser.n_structural_indexes + 2] = 0;
  parser.next_structural_index = 0;

  // Bail out only once the count and sentinels above are set:
  // document_stream::truncated_bytes() reads them even on error.
  if (simdjson_unlikely(should_we_exit)) {
    // The error is UNCLOSED_STRING, which iterate_allow_incomplete_json()
    // accepts: it must not hide an invalid input. A character cut by the end
    // of the input belongs to the unclosed string, as when streaming.
    if (unescaped_chars_error) { return UNESCAPED_CHARS; }
    if (checker.errors() != SUCCESS &&
        !generic_validate_utf8<utf8_checker>(parser.buf, trim_partial_utf8(parser.buf, len))) {
      return UTF8_ERROR;
    }
    return error;
  }
  if (unescaped_chars_error) { return UNESCAPED_CHARS; }

  // a valid JSON file cannot have zero structural indexes - we should have found something
  if (simdjson_unlikely(parser.n_structural_indexes == 0u)) {
    return EMPTY;
  }
```

`finish` 先补写最后一个块的索引，再调用 `scanner.finish()`。流式模式下 `UNCLOSED_STRING` 被容忍，非流式则任何非 `SUCCESS` 都要退出；代码先把 `n_structural_indexes` 与三个哨兵位置写好，注释详细解释为什么在 `len` 处重复哨兵能防止 On-Demand 越界读取（issue 906），并指出必须先写哨兵再退出，因为 `document_stream::truncated_bytes()` 即使出错也会读取这些值。错误退出路径先报 `UNESCAPED_CHARS`，再检查 UTF-8 并返回 `UTF8_ERROR`，最后才返回扫描器错误；常规路径则继续判断 `EMPTY`、越界索引与流式切分，最后调用 `check_eof()`。

### 15. streaming_partial 与 streaming_final 分支

原文件 `src/generic/stage1/json_structural_indexer.h` L377-430：
```
  if (partial == stage1_mode::streaming_partial) {
    // If we have an unclosed string, then the last structural
    // will be the quote and we want to make sure to omit it.
    if(have_unclosed_string) {
      parser.n_structural_indexes--;
      if (simdjson_unlikely(parser.n_structural_indexes == 0u)) {
        return parser.structural_indexes[0] == 0 ? CAPACITY : EMPTY;
      }
    }
    // We truncate the input to the end of the last complete document (or zero).
    const bool partial_scalar = !have_unclosed_string && ends_with_partial_scalar(parser, len);
    const bool unfinished = ends_with_unfinished_document(parser);
    auto new_structural_indexes = find_next_document_index(parser, partial_scalar || unfinished);
    if (new_structural_indexes == 0 && parser.n_structural_indexes > 0) {
      // The batch holds a single document, whose brackets balance but which
      // cannot be valid JSON: it is not too big, it is invalid.
      if (unfinished && find_next_document_index(parser, partial_scalar) != 0) { return TAPE_ERROR; }
      if(parser.structural_indexes[0] == 0) {
        // If the buffer is partial and we started at index 0 but the document is
        // incomplete, it's too big to parse.
        return CAPACITY;
      } else {
        // It is possible that the document could be parsed, we just had a lot
        // of white space.
        parser.n_structural_indexes = 0;
        return EMPTY;
      }
    }
    parser.n_structural_indexes = new_structural_indexes;
  } else if (partial == stage1_mode::streaming_final) {
    if(have_unclosed_string) { parser.n_structural_indexes--; }
    // We truncate the input to the end of the last complete document (or zero).
    // Because partial == stage1_mode::streaming_final, it means that we may
    // silently ignore trailing garbage. Though it sounds bad, we do it
    // deliberately because many people who have streams of JSON documents
    // will truncate them for processing. E.g., imagine that you are uncompressing
    // the data from a size file or receiving it in chunks from the network. You
    // may not know where exactly the last document will be. Meanwhile the
    // document_stream instances allow people to know the JSON documents they are
    // parsing (see the iterator.source() method).
    parser.n_structural_indexes = find_next_document_index(parser);
    // We store the initial n_structural_indexes so that the client can see
    // whether we used truncation. If initial_n_structural_indexes == parser.n_structural_indexes,
    // then this will query parser.structural_indexes[parser.n_structural_indexes] which is len,
    // otherwise, it will copy some prior index.
    parser.structural_indexes[parser.n_structural_indexes + 1] = parser.structural_indexes[parser.n_structural_indexes];
    // This next line is critical, do not change it unless you understand what you are
    // doing.
    parser.structural_indexes[parser.n_structural_indexes] = uint32_t(len);
    if (simdjson_unlikely(parser.n_structural_indexes == 0u)) {
        // We tolerate an unclosed string at the very end of the stream. Indeed, users
        // often load their data in bulk without being careful and they want us to ignore
        // the trailing garbage.
        return EMPTY;
```

`streaming_partial` 下，若存在未闭合字符串就先递减结构索引数，再判断是否为空；接着通过 `ends_with_partial_scalar` 与 `ends_with_unfinished_document` 识别批末尾的未完成文档，并调用 `find_next_document_index` 找到可提交的最后完整文档边界。若边界为 0 且存在结构索引：若括号括号平衡但文档不完整返回 `TAPE_ERROR`，若首个结构索引在 0 则返回 `CAPACITY`，否则返回 `EMPTY`。`streaming_final` 下则把未闭合字符串的起始引号去掉，用 `find_next_document_index` 截断，改写哨兵并允许尾随垃圾被忽略；注释明确说这是为了流式解压或分块接收时容忍末尾被截断内容。

### 16. json_sequence_partial 的 RFC 7464 切分

原文件 `src/generic/stage1/json_structural_indexer.h` L432-460：
```
  } else if (partial == stage1_mode::json_sequence_partial) {
    // RFC 7464: use RS positions for batch boundaries
    // A discarded unclosed string also caps how far the filter may scan.
    size_t scan_len = len;
    if(have_unclosed_string) {
      drop_json_sequence_unclosed_string(parser, len);
      if (simdjson_unlikely(parser.n_structural_indexes == 0u)) { return CAPACITY; }
      scan_len = parser.structural_indexes[parser.n_structural_indexes];
    }
    uint32_t next_batch_start = uint32_t(len);
    auto new_structural_indexes = find_next_document_index_json_sequence(parser, len, false, next_batch_start, scan_len);
    if (new_structural_indexes == DOCUMENT_TOO_LARGE) {
      return CAPACITY;
    }
    if (new_structural_indexes == 0) {
      // An EMPTY batch must still advance next_batch_start, or document_stream
      // re-parses the same bytes forever. CAPACITY when it cannot.
      if (next_batch_start == 0) { return CAPACITY; }
      parser.n_structural_indexes = 0;
      parser.structural_indexes[0] = next_batch_start;
      return EMPTY;
    }
    parser.n_structural_indexes = new_structural_indexes;
    parser.structural_indexes[parser.n_structural_indexes] = next_batch_start;
    // The next batch starts at an RS, which the On-Demand API never reads as a
    // string, a container or a separator. But an invalid last document may make
    // it skip that RS as a value: repeat it, so that the index past it is not
    // the next record, which can be a string that does not close in this batch.
    parser.structural_indexes[parser.n_structural_indexes + 1] = next_batch_start;
```

`json_sequence_partial` 走 RFC 7464 专用分支：如果存在未闭合字符串，先调用 `drop_json_sequence_unclosed_string` 丢弃该字符串并把它起始引号保留为下一个批次的起点，同时把扫描上限 `scan_len` 压到该位置；然后调用 `find_next_document_index_json_sequence` 计算下一个批次起点。返回 `DOCUMENT_TOO_LARGE` 映射为 `CAPACITY`；返回 0 时仍必须设置 `next_batch_start`，否则文档流会在同一段字节上反复解析，若无法推进则返回 `CAPACITY`；成功时把 `next_batch_start` 写入哨兵及其后一位，重复写入是为了让无效文档或下一个 RS 不会被误当成值继续前进。

### 17. comma_delimited 分支与统一收尾

原文件 `src/generic/stage1/json_structural_indexer.h` L477-511：
```
  } else if (partial == stage1_mode::comma_delimited_partial) {
    // Comma-delimited: filter root-level commas, use comma positions for batch boundaries
    if(have_unclosed_string) {
      parser.n_structural_indexes--;
      if (simdjson_unlikely(parser.n_structural_indexes == 0u)) {
        return parser.structural_indexes[0] == 0 ? CAPACITY : EMPTY;
      }
    }
    uint32_t next_batch_start = uint32_t(len);
    auto new_structural_indexes = filter_comma_delimited(parser, len, false, next_batch_start);
    if (new_structural_indexes == DOCUMENT_TOO_LARGE) {
      return CAPACITY;
    }
    if (new_structural_indexes == 0) {
      // An EMPTY batch must still advance next_batch_start, or document_stream
      // re-parses the same bytes forever. CAPACITY when it cannot.
      if (next_batch_start == 0) { return CAPACITY; }
      parser.n_structural_indexes = 0;
      parser.structural_indexes[0] = next_batch_start;
      return EMPTY;
    }
    parser.n_structural_indexes = new_structural_indexes;
    parser.structural_indexes[parser.n_structural_indexes] = next_batch_start;
  } else if (partial == stage1_mode::comma_delimited_final) {
    // Comma-delimited: final batch, last document extends to EOF
    if(have_unclosed_string) { parser.n_structural_indexes--; }
    uint32_t next_batch_start = uint32_t(len);
    parser.n_structural_indexes = filter_comma_delimited(parser, len, true, next_batch_start);
    parser.structural_indexes[parser.n_structural_indexes + 1] = parser.structural_indexes[parser.n_structural_indexes];
    parser.structural_indexes[parser.n_structural_indexes] = uint32_t(len);
    if (simdjson_unlikely(parser.n_structural_indexes == 0u)) { return EMPTY; }
  }
  checker.check_eof();
  return checker.errors();
}
```

`comma_delimited_partial` 先处理未闭合字符串并做同样的零边界分类，然后用 `filter_comma_delimited(parser, len, false, next_batch_start)` 过滤根级逗号并确定下一批起点；`DOCUMENT_TOO_LARGE` 转 `CAPACITY`，0 且无法推进转 `CAPACITY`，否则写回索引与哨兵。`comma_delimited_final` 在末尾调用 `filter_comma_delimited(..., true, ...)`，为最后一个文档保留到 EOF 的边界。两个分支结束后统一执行 `checker.check_eof()` 并返回 `checker.errors()`。这段说明不同流格式的切分都由 stage 1 的 `finish` 完成，stage 2 只负责逐文档建磁带。

## 四、块读取、文档边界与 UTF-8 校验

### 18. 块读取器的基础方法

原文件 `src/generic/stage1/buf_block_reader.h` L66-82：
```
template<size_t STEP_SIZE>
simdjson_inline bool buf_block_reader<STEP_SIZE>::has_full_block() const {
  return idx < lenminusstep;
}

template<size_t STEP_SIZE>
simdjson_inline const uint8_t *buf_block_reader<STEP_SIZE>::full_block() const {
  return &buf[idx];
}

template<size_t STEP_SIZE>
simdjson_inline size_t buf_block_reader<STEP_SIZE>::get_remainder(uint8_t *dst) const {
  if(len == idx) { return 0; } // memcpy(dst, null, 0) will trigger an error with some sanitizers
  std::memset(dst, 0x20, STEP_SIZE); // std::memset STEP_SIZE because it's more efficient to write out 8 or 16 bytes at once.
  std::memcpy(dst, buf + idx, len - idx);
  return len - idx;
}
```

`has_full_block()` 判断 `idx < len - STEP_SIZE`，避免把最后不足一块的部分当完整块；`full_block()` 返回当前指针；`get_remainder(dst)` 在 `len == idx` 时返回 0（避免某些 sanitizer 对 `memcpy(dst, null, 0)` 报错），否则先用 `memset(dst, 0x20, STEP_SIZE)` 把整个块填为空格，再把尾部剩余字节复制进去。这里空格填充保证最后一块的向量读取看到的是合法 JSON 空白，而不是未初始化数据；这也是 `padding_contents_tests.cpp` 要验证的性质。

### 19. get_remainder_padded 的向量拼接

原文件 `src/generic/stage1/buf_block_reader.h` L96-114：
```
template<size_t STEP_SIZE>
simdjson_inline size_t buf_block_reader<STEP_SIZE>::get_remainder_padded(uint8_t *dst) const {
  static_assert(STEP_SIZE <= 128, "keep_mask covers blocks of up to 128 bytes");
  static_assert(sizeof(simd::simd8<uint8_t>) <= SIMDJSON_PADDING, "a vector load at the last byte must stay in the padding");
  const size_t remaining = len - idx;
  if (remaining == 0) { return 0; }
  const simd::simd8<uint8_t> spaces = simd::simd8<uint8_t>::splat(0x20);
  for (size_t off = 0; off < STEP_SIZE; off += sizeof(simd::simd8<uint8_t>)) {
    simd::simd8<uint8_t> v = spaces;
    if (off < remaining) {
      // Starts before len, so it ends within the padding.
      const simd::simd8<uint8_t> in = simd::simd8<uint8_t>::load(buf + idx + off);
      const simd::simd8<uint8_t> keep = simd::simd8<uint8_t>::load(keep_mask + 128 - remaining + off);
      v = spaces ^ ((in ^ spaces) & keep);
    }
    v.store(dst + off);
  }
  return remaining;
}
```

`get_remainder_padded` 用静态断言确认 `STEP_SIZE <= 128` 与单个向量宽度不超过 `SIMDJSON_PADDING`，随后按向量宽度逐段填充 0x20 空格；对起点仍在前 `remaining` 字节内的段，直接从 `buf + idx + off` 加载向量（这里会读到 padding 区域），再用 `keep_mask + 128 - remaining + off` 选择保留哪些字节：尾部字节被空格覆盖。`keep_mask` 是一张 256 字节的对齐掩码表，其定义在 84–94 行。该函数依赖调用方确实提供了 64 字节可读 padding，但不需要 padding 内容被初始化。

### 20. get_remainder_unpadded 的无越界读取

原文件 `src/generic/stage1/buf_block_reader.h` L116-133：
```
template<size_t STEP_SIZE>
simdjson_inline size_t buf_block_reader<STEP_SIZE>::get_remainder_unpadded(uint8_t *dst) const {
  const size_t remaining = len - idx;
  constexpr size_t width = sizeof(simd::simd8<uint8_t>);
  for (size_t off = 0; off < STEP_SIZE; off += width) {
    if (off + width <= remaining) {
      const simd::simd8<uint8_t> v = simd::simd8<uint8_t>::load(buf + idx + off);
      v.store(dst + off);
    } else if (off < remaining) {
      const simd::simd8<uint8_t> v = simd::simd8<uint8_t>::load_partial(buf + idx + off, remaining - off, buf, 0x20);
      v.store(dst + off);
    } else {
      const simd::simd8<uint8_t> v = simd::simd8<uint8_t>::splat(0x20);
      v.store(dst + off);
    }
  }
  return remaining;
}
```

无填充路径用 `load_partial(buf + idx + off, remaining - off, buf, 0x20)` 读取允许跨页前的部分数据，并由 `buf` 作为上界，其余不足一个向量的字节由 `splat(0x20)` 直接补空格。与 padded 版本相比，它不读取 `len` 之后任何字节，因此可服务于 `parse_unpadded`；代价是多了边界判断与部分加载逻辑。函数把剩余字节数作为返回值，`minify` 与 `json_structural_indexer` 的最后一块都用到这个返回值来限制实际输出。

### 21. 文档边界判定与辅助函数

原文件 `src/generic/stage1/find_next_document_index.h` L14-58：
```
/**
  * This algorithm is used to quickly identify the last structural position that
  * makes up a complete document.
  *
  * It does this by going backwards and finding the last *document boundary* (a
  * place where one value follows another without a comma between them). If the
  * last document (the characters after the boundary) has an equal number of
  * start and end brackets, it is considered complete.
  *
  * Simply put, we iterate over the structural characters, starting from
  * the end. We consider that we found the end of a JSON document when the
  * first element of the pair is NOT one of these characters: '{' '[' ':' ','
  * and when the second element is NOT one of these characters: '}' ']' ':' ','.
  *
  * This simple comparison works most of the time, but it does not cover cases
  * where the batch's structural indexes contain a perfect amount of documents.
  * In such a case, we do not have access to the structural index which follows
  * the last document, therefore, we do not have access to the second element in
  * the pair, and that means we cannot identify the last document. To fix this
  * issue, we keep a count of the open and closed curly/square braces we found
  * while searching for the pair. When we find a pair AND the count of open and
  * closed curly/square braces is the same, we know that we just passed a
  * complete document, therefore the last json buffer location is the end of the
  * batch.
  */
simdjson_inline bool ends_with_partial_scalar(dom_parser_implementation &parser, size_t len) {
  const uint8_t f = parser.buf[parser.structural_indexes[parser.n_structural_indexes - 1]];
  const uint8_t e = parser.buf[len - 1];
  return f != '{' && f != '[' && f != '}' && f != ']' && f != ':' && f != ',' && f != '"' &&
         e != ' ' && e != '\t' && e != '\n' && e != '\r';
}

/**
 * The structural index past the last one of a partial batch is the end of this
 * window, not a token of it: the byte there is the first byte of the next
 * window. A finished value must not be rejected because that byte is ',', ':',
 * ']' or '}'. A last document that itself ends with '{', '[', ',' or ':' is
 * invalid JSON, yet its brackets may balance: walking it, the On-Demand API
 * could read the next batch as a value. We leave such a document to the next
 * batch, so that the batch ends between two documents.
 */
simdjson_inline bool ends_with_unfinished_document(dom_parser_implementation &parser) {
  const uint8_t last = parser.buf[parser.structural_indexes[parser.n_structural_indexes - 1]];
  return last == '{' || last == '[' || last == ',' || last == ':';
}
```

文件开头的长注释给出算法定义：从结构索引末尾向前扫描，寻找“第一个元素不是 `{`、`[`、`:`、`,` 且第二个元素不是 `}`、`]`、`:`、`,`”的文档边界；同时维护 `{`、`}`、`[`、`]` 计数以处理批次恰好包含整数个文档、末尾没有后续结构索引的情形。`ends_with_partial_scalar` 判断最后一个结构是标量且输入末字节非空白，`ends_with_unfinished_document` 判断最后的结构字符是否为 `{`、`[`、`,` 或 `:`；后者注释说明这类文档本身非法却可能括号平衡，On-Demand 可能把它连同下一批读成一个值，因此必须留给下一批。

### 22. find_next_document_index 的反向计数循环

原文件 `src/generic/stage1/find_next_document_index.h` L60-119：
```
simdjson_inline uint32_t find_next_document_index(dom_parser_implementation &parser, bool defer_last = false) {
  // Variant: do not count separately, just figure out depth
  if(parser.n_structural_indexes == 0) { return 0; }
  auto arr_cnt = 0;
  auto obj_cnt = 0;
  for (auto i = parser.n_structural_indexes - 1; i > 0; i--) {
    auto idxb = parser.structural_indexes[i];
    switch (parser.buf[idxb]) {
    case ':':
    case ',':
      continue;
    case '}':
      obj_cnt--;
      continue;
    case ']':
      arr_cnt--;
      continue;
    case '{':
      obj_cnt++;
      break;
    case '[':
      arr_cnt++;
      break;
    }
    auto idxa = parser.structural_indexes[i - 1];
    switch (parser.buf[idxa]) {
    case '{':
    case '[':
    case ':':
    case ',':
      continue;
    }
    // Last document is complete, so the next document will appear after!
    if (!arr_cnt && !obj_cnt) {
      return defer_last ? i : parser.n_structural_indexes;
    }
    // Last document is incomplete; mark the document at i + 1 as the next one
    return i;
  }
  // If we made it to the end, we want to finish counting to see if we have a full document.
  switch (parser.buf[parser.structural_indexes[0]]) {
    case '}':
      obj_cnt--;
      break;
    case ']':
      arr_cnt--;
      break;
    case '{':
      obj_cnt++;
      break;
    case '[':
      arr_cnt++;
      break;
  }
  if (!arr_cnt && !obj_cnt) {
    // We have a complete document.
    return defer_last ? 0 : parser.n_structural_indexes;
  }
  return 0;
}
```

函数从 `n_structural_indexes - 1` 向下遍历，遇到 `:`、`,` 直接跳过，遇到 `}`、`]` 递减对应计数，遇到 `{`、`[` 递增并在平衡时检查前一个结构字符：若前一个字符是 `{`、`[`、`:`、`,` 说明该位置属于文档内部，继续向前；否则若当前计数均为 0 则返回延迟标记或 `n_structural_indexes` 表示最后文档完整，若不平衡返回 `i` 表示从 `i+1` 起是下一文档。循环未提前返回时，再按首结构字符调整计数，平衡则返回 0 或全部索引，否则返回 0。这是一个只后退扫描而不构造完整语法树的轻量切分器。

### 23. UTF-8 校验器的错误位定义

原文件 `src/generic/stage1/utf8_lookup4_algorithm.h` L23-42：
```
    constexpr const uint8_t TOO_SHORT   = 1<<0; // 11______ 0_______
                                                // 11______ 11______
    constexpr const uint8_t TOO_LONG    = 1<<1; // 0_______ 10______
    constexpr const uint8_t OVERLONG_3  = 1<<2; // 11100000 100_____
    constexpr const uint8_t SURROGATE   = 1<<4; // 11101101 101_____
    constexpr const uint8_t OVERLONG_2  = 1<<5; // 1100000_ 10______
    constexpr const uint8_t TWO_CONTS   = 1<<7; // 10______ 10______
    constexpr const uint8_t TOO_LARGE   = 1<<3; // 11110100 1001____
                                                // 11110100 101_____
                                                // 11110101 1001____
                                                // 11110101 101_____
                                                // 1111011_ 1001____
                                                // 1111011_ 101_____
                                                // 11111___ 1001____
                                                // 11111___ 101_____
    constexpr const uint8_t TOO_LARGE_1000 = 1<<6;
                                                // 11110101 1000____
                                                // 1111011_ 1000____
                                                // 11111___ 1000____
    constexpr const uint8_t OVERLONG_4  = 1<<6; // 11110000 1000____
```

校验器把八类字节级错误编码为位标志：`TOO_SHORT`（1）、`TOO_LONG`（2）、`OVERLONG_3`（4）、`SURROGATE`（16）、`OVERLONG_2`（32）、`TWO_CONTS`（128）、`TOO_LARGE`（8）、`TOO_LARGE_1000` 与 `OVERLONG_4`（同为 64）。每项后面用二进制注释列出了触发的首尾字节组合，例如 `OVERLONG_3` 对应 `11100000 100_____`，`SURROGATE` 对应 `11101101 101_____`，`TWO_CONTS` 对应 `10______ 10______`。这些位随后通过查表三路相与得到每字节的错误掩码，再累计到块级状态中。

### 24. UTF-8 字节分类查表

原文件 `src/generic/stage1/utf8_lookup4_algorithm.h` L44-104：
```
    const simd8<uint8_t> byte_1_high = prev1.shr<4>().lookup_16<uint8_t>(
      // 0_______ ________ <ASCII in byte 1>
      TOO_LONG, TOO_LONG, TOO_LONG, TOO_LONG,
      TOO_LONG, TOO_LONG, TOO_LONG, TOO_LONG,
      // 10______ ________ <continuation in byte 1>
      TWO_CONTS, TWO_CONTS, TWO_CONTS, TWO_CONTS,
      // 1100____ ________ <two byte lead in byte 1>
      TOO_SHORT | OVERLONG_2,
      // 1101____ ________ <two byte lead in byte 1>
      TOO_SHORT,
      // 1110____ ________ <three byte lead in byte 1>
      TOO_SHORT | OVERLONG_3 | SURROGATE,
      // 1111____ ________ <four+ byte lead in byte 1>
      TOO_SHORT | TOO_LARGE | TOO_LARGE_1000 | OVERLONG_4
    );
    constexpr const uint8_t CARRY = TOO_SHORT | TOO_LONG | TWO_CONTS; // These all have ____ in byte 1 .
    const simd8<uint8_t> byte_1_low = (prev1 & 0x0F).lookup_16<uint8_t>(
      // ____0000 ________
      CARRY | OVERLONG_3 | OVERLONG_2 | OVERLONG_4,
      // ____0001 ________
      CARRY | OVERLONG_2,
      // ____001_ ________
      CARRY,
      CARRY,

      // ____0100 ________
      CARRY | TOO_LARGE,
      // ____0101 ________
      CARRY | TOO_LARGE | TOO_LARGE_1000,
      // ____011_ ________
      CARRY | TOO_LARGE | TOO_LARGE_1000,
      CARRY | TOO_LARGE | TOO_LARGE_1000,

      // ____1___ ________
      CARRY | TOO_LARGE | TOO_LARGE_1000,
      CARRY | TOO_LARGE | TOO_LARGE_1000,
      CARRY | TOO_LARGE | TOO_LARGE_1000,
      CARRY | TOO_LARGE | TOO_LARGE_1000,
      CARRY | TOO_LARGE | TOO_LARGE_1000,
      // ____1101 ________
      CARRY | TOO_LARGE | TOO_LARGE_1000 | SURROGATE,
      CARRY | TOO_LARGE | TOO_LARGE_1000,
      CARRY | TOO_LARGE | TOO_LARGE_1000
    );
    const simd8<uint8_t> byte_2_high = input.shr<4>().lookup_16<uint8_t>(
      // ________ 0_______ <ASCII in byte 2>
      TOO_SHORT, TOO_SHORT, TOO_SHORT, TOO_SHORT,
      TOO_SHORT, TOO_SHORT, TOO_SHORT, TOO_SHORT,

      // ________ 1000____
      TOO_LONG | OVERLONG_2 | TWO_CONTS | OVERLONG_3 | TOO_LARGE_1000 | OVERLONG_4,
      // ________ 1001____
      TOO_LONG | OVERLONG_2 | TWO_CONTS | OVERLONG_3 | TOO_LARGE,
      // ________ 101_____
      TOO_LONG | OVERLONG_2 | TWO_CONTS | SURROGATE  | TOO_LARGE,
      TOO_LONG | OVERLONG_2 | TWO_CONTS | SURROGATE  | TOO_LARGE,

      // ________ 11______
      TOO_SHORT, TOO_SHORT, TOO_SHORT, TOO_SHORT
    );
    return (byte_1_high & byte_1_low & byte_2_high);
```

三个 `lookup_16` 表把两个相邻字节的高四位与当前字节高四位映射到错误位组合：`byte_1_high` 对首字节高四位与前一字节高四位分类，`byte_1_low` 再以当前字节低四位区分 `E0`、`F0`、`F4` 等过短或过长范围，`byte_2_high` 检查后继字节高四位是否合法连续字节；三者按位与后返回每个字节位置的错误掩码。`CARRY` 由 `TOO_SHORT | TOO_LONG | TWO_CONTS` 组成，表示该错误需要结合前一个字节继续传播。这种“查表 + 位移 + 按位与”的向量化校验避免了逐字符分支，与前面错误位注释一一对应。

### 25. generic_validate_utf8 的块循环与 ASCII 快路径

原文件 `src/generic/stage1/utf8_validator.h` L19-61：
```
bool generic_validate_utf8(const uint8_t * input, size_t length) {
    checker c{};
    buf_block_reader<64> reader(input, length);
#if SIMDJSON_UTF8_SKIP_ASCII_RUNS
    while (reader.has_full_block()) {
      if (is_ascii(simd::simd8x64<uint8_t>(reader.full_block()))) {
        c.check_ascii_input();
        reader.advance();
        while (reader.has_full_block()) {
          if (!is_ascii(simd::simd8x64<uint8_t>(reader.full_block()))) {
            goto non_ascii;
          }
          reader.advance();
          while (reader.block_index() + 128 < length) {
            if (!is_ascii(simd::simd8x64<uint8_t>(reader.full_block()),
                          simd::simd8x64<uint8_t>(reader.full_block() + 64))) {
              break;
            }
            reader.advance();
            reader.advance();
          }
        }
        break;
      }
    non_ascii:
      c.check_non_ascii_input(simd::simd8x64<uint8_t>(reader.full_block()));
      reader.advance();
    }
#else
    while (reader.has_full_block()) {
      simd::simd8x64<uint8_t> in(reader.full_block());
      c.check_next_input(in);
      reader.advance();
    }
#endif
    uint8_t block[64];
    reader.get_remainder_unpadded(block);
    simd::simd8x64<uint8_t> in(block);
    c.check_next_input(in);
    reader.advance();
    c.check_eof();
    return c.errors() == error_code::SUCCESS;
}
```

`generic_validate_utf8` 构造检查器与 `buf_block_reader<64>`；在 `SIMDJSON_UTF8_SKIP_ASCII_RUNS` 开启时，先检查当前块是否纯 ASCII，若是则调用 `check_ascii_input()` 并尝试连续跳过更多 ASCII 块，下一次非 ASCII 块用 `check_non_ascii_input` 处理；未开启时对每个完整块调用 `check_next_input`。最后用 `get_remainder_unpadded` 构造不足 64 字节的块并检查，再执行 `check_eof()`，返回 `errors() == SUCCESS`。末尾的 `char*` 重载直接转发并转换指针类型，说明独立 UTF-8 校验不需要 padding，也不受文档容量限制。

## 五、最小化器与注释剥离器

### 26. json_minifier 的压缩输出与错误处理

原文件 `src/generic/stage1/json_minifier.h` L37-52：
```
simdjson_inline void json_minifier::next(const simd::simd8x64<uint8_t>& in, const json_block& block) {
  uint64_t mask = block.whitespace();
  if (simdjson_unlikely(mask == 0)) {
    in.store(dst);
    dst += 64;
  } else {
    dst += in.compress(mask, dst);
  }
}

simdjson_warn_unused simdjson_inline error_code json_minifier::finish(uint8_t *dst_start, size_t &dst_len) {
  error_code error = scanner.finish();
  if (error) { dst_len = 0; return error; }
  dst_len = dst - dst_start;
  return SUCCESS;
}
```

`json_minifier::next` 取 `block.whitespace()` 作为待删除掩码：掩码为 0 时整块 64 字节直接 `store` 到目标，否则调用 `in.compress(mask, dst)` 把空白字节压缩掉并推进指针。`finish` 若扫描器返回错误则把 `dst_len` 清零并返回该错误，否则把已写字节数写入 `dst_len`。因此出错时调用方得到的是明确的 0 长度而不是部分输出，这与 `minify` 接口注释中“仅在简单情况返回错误、不做完整校验”一致。

### 27. minify 最后一块的本地缓冲

原文件 `src/generic/stage1/json_minifier.h` L81-110：
```
template<size_t STEP_SIZE>
error_code json_minifier::minify(const uint8_t *buf, size_t len, uint8_t *dst, size_t &dst_len) noexcept {
  buf_block_reader<STEP_SIZE> reader(buf, len);
  json_minifier minifier(dst);

  // Index the first n-1 blocks
  while (reader.has_full_block()) {
    minifier.step<STEP_SIZE>(reader.full_block(), reader);
  }

  // Index the last (remainder) block, padded with spaces
  simdjson_indeterminate uint8_t block[STEP_SIZE];
  size_t remaining_bytes = reader.get_remainder_unpadded(block);
  if (remaining_bytes > 0) {
    // We do not want to write directly to the output stream. Rather, we write
    // to a local buffer (for safety).
    simdjson_indeterminate uint8_t out_block[STEP_SIZE];
    uint8_t * const guarded_dst{minifier.dst};
    minifier.dst = out_block;
    minifier.step<STEP_SIZE>(block, reader);
    size_t to_write = minifier.dst - out_block;
    // In some cases, we could be enticed to consider the padded spaces
    // as part of the string. This is fine as long as we do not write more
    // than we consumed.
    if(to_write > remaining_bytes) { to_write = remaining_bytes; }
    memcpy(guarded_dst, out_block, to_write);
    minifier.dst = guarded_dst + to_write;
  }
  return minifier.finish(dst, dst_len);
}
```

`json_minifier::minify<STEP_SIZE>` 先对完整块循环调用 `step`，最后一块通过 `get_remainder_unpadded` 读入且不使用调用方 padding；如果还有剩余字节，它把 `minifier.dst` 暂时指向栈上 `out_block`，执行一步后再计算 `to_write`，并把它限制在 `remaining_bytes` 以内，最后复制回真正的目标缓冲区。注释说明这是为了避免把补齐用的空格误当成字符串内容写出，同时保证写出的字节不超过实际消费的字节。这也是 `minify` 文档要求目标缓冲区至少 `len` 字节、后端虚函数文档要求 `len + SIMDJSON_PADDING` 的区别所在。

### 28. json_comment_stripper 的概述与入口

原文件 `src/generic/stage1/json_comment_stripper.h` L15-35：
```
/**
 * Overwrites the comments and the trailing commas of a JSON text with spaces,
 * 64 bytes at a time, with the same result as json_comment_scanner.
 *
 * As in stage 1, the escaped characters and a prefix XOR of the quotes give
 * the bytes inside strings. A block that starts outside of comments, has no
 * slash outside of strings and no comma followed by white space and then by
 * ] or }, is copied as it is. In a block with a comment, strip_block jumps
 * from a comment start to its end and back, using the masks.
 *
 * Adding the bit after each comma to the white space mask carries it to the
 * next byte that is not white space: a trailing comma lands on ] or }. A
 * comma whose carry leaves the block is pending: the carry goes into the next
 * block, until the next byte that is neither white space nor in a comment.
 * Bytes up to 32 count as white space in the masks; blank_commas checks the
 * bytes between a comma and the bracket exactly before the comma goes.
 */
class json_comment_stripper {
public:
  // dst is src, or it does not overlap src.
  static error_code strip(const uint8_t *src, uint8_t *dst, size_t len) noexcept;
```

类注释说明该剥离器以 64 字节为块覆盖 JSON 文本中的注释与尾随逗号，语义与逐字节的 `json_comment_scanner` 相同：在字符串外的斜杠才会开启注释，块内若无注释、无字符串外斜杠且无“逗号后仅空白再接 `]` 或 `}`”则整块原样复制；有注释时通过掩码在注释起止位置间跳转。注释还解释了“逗号后一比特进位到下一个非空白字节”的掩码技巧如何处理跨块的尾随逗号，并说明最多 32 字节的空白会被掩码视为空白、`blank_commas` 在真正抹掉逗号前精确检查逗号与括号之间的字节。该类只暴露静态 `strip`，不建立对象，属于 stage 1 的注释剥离辅助。
