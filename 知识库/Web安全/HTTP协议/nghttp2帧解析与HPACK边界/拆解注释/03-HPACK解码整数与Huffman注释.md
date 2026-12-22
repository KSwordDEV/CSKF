# 拆解注释 03：HPACK 解码、整数与 Huffman 状态机边界

本篇围绕 nghttp2 `v1.72.0` 的 HPACK 解码器状态机与 Huffman 编解码，节选 21 处上游源码并逐段说明：`nghttp2_hd_inflater` 结构、带前缀整数解码 `decode_length`、表容量变更期望、Huffman 读取与长度上限、三种表示提交、`nghttp2_hd_inflate_hd_nv` 主状态机、`nghttp2_hd_inflate_end_headers`、Huffman 状态表结构与编解码函数、生成的符号表/转移表首尾、`mkhufftbl.py` 与 `mkstatichdtbl.py` 生成逻辑，以及 `examples/deflate.c` 的调用示例。所有行号对应固定提交 `f3ba7e87e1c7fa901030199c88bb519ce8f56151`（标签 `v1.72.0`，提交日期 2026-12-21）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 nghttp2 及其依赖，未运行任何 HPACK 解码或测试，结论未执行、未实测。

## 一、解码器结构与前缀整数

### 1. `nghttp2_hd_inflater` 解码器状态结构

原文件 `lib/nghttp2_hd.h` L262-292：
```c
struct nghttp2_hd_inflater {
  nghttp2_hd_context ctx;
  /* Stores current state of huffman decoding */
  nghttp2_hd_huff_decode_context huff_decode_ctx;
  /* header buffer */
  nghttp2_buf namebuf, valuebuf;
  nghttp2_rcbuf *namercbuf, *valuercbuf;
  /* Pointer to the name/value pair which are used in the current
     header emission. */
  nghttp2_rcbuf *nv_name_keep, *nv_value_keep;
  /* The number of bytes to read */
  size_t left;
  /* The index in indexed repr or indexed name */
  size_t index;
  /* The maximum header table size the inflater supports. This is the
     same value transmitted in SETTINGS_HEADER_TABLE_SIZE */
  size_t settings_hd_table_bufsize_max;
  /* Minimum header table size set by nghttp2_hd_inflate_change_table_size */
  size_t min_hd_table_bufsize_max;
  /* The number of next shift to decode integer */
  size_t shift;
  nghttp2_hd_opcode opcode;
  nghttp2_hd_inflate_state state;
  /* nonzero if string is huffman encoded */
  uint8_t huffman_encoded;
  /* nonzero if deflater requires that current entry is indexed */
  uint8_t index_required;
  /* nonzero if deflater requires that current entry must not be
     indexed */
  uint8_t no_index;
};
```

解码器把跨调用需要保持的状态集中在结构体中：`ctx` 是共享的动态表上下文；`huff_decode_ctx` 保存 Huffman 有限状态机的当前状态与标志；`namebuf`/`valuebuf` 是当前名称与值的输出缓冲，底层挂在 `namercbuf`/`valuercbuf` 引用计数字符串上；`nv_name_keep` 与 `nv_value_keep` 保存上一次成功输出字段所引用的对象，直到下一次调用 `nghttp2_hd_inflate_hd_nv` 开头或 `nghttp2_hd_inflate_end_headers` 时才释放，这解释了公共 API 中“调用方不得释放 `nv_out` 成员、且输出指针在下次调用前有效”的约束。其余字段包括待读字节数 `left`、当前索引 `index`、对端 SETTINGS 给出的上限 `settings_hd_table_bufsize_max`、块首必须遵守的最小容量 `min_hd_table_bufsize_max`、续解整数位移 `shift`、当前表示类型 `opcode` 与状态 `state`，以及记录当前表示是否 Huffman 编码、是否要求入表、是否永不索引的三个字节标志。

### 2. 带前缀整数解码 `decode_length`

原文件 `lib/nghttp2_hd.c` L888-951：
```c
static nghttp2_ssize decode_length(uint32_t *res, size_t *shift_ptr, int *fin,
                                   uint32_t initial, size_t shift,
                                   const uint8_t *in, const uint8_t *last,
                                   size_t prefix) {
  uint32_t k = (uint8_t)((1 << prefix) - 1);
  uint32_t n = initial;
  const uint8_t *start = in;

  *shift_ptr = 0;
  *fin = 0;

  if (n == 0) {
    if ((*in & k) != k) {
      *res = (*in) & k;
      *fin = 1;
      return 1;
    }

    n = k;

    if (++in == last) {
      *res = n;
      return (nghttp2_ssize)(in - start);
    }
  }

  for (; in != last; ++in, shift += 7) {
    uint32_t add = *in & 0x7F;

    if (shift >= 32) {
      DEBUGF("inflate: shift exponent overflow\n");
      return -1;
    }

    if ((UINT32_MAX >> shift) < add) {
      DEBUGF("inflate: integer overflow on shift\n");
      return -1;
    }

    add <<= shift;

    if (UINT32_MAX - add < n) {
      DEBUGF("inflate: integer overflow on addition\n");
      return -1;
    }

    n += add;

    if ((*in & (1 << 7)) == 0) {
      break;
    }
  }

  *shift_ptr = shift;

  if (in == last) {
    *res = n;
    return (nghttp2_ssize)(in - start);
  }

  *res = n;
  *fin = 1;
  return (nghttp2_ssize)(in + 1 - start);
}
```

`decode_length` 支持分段续解：`initial` 为 0 时从首个字节的 `prefix` 位开始，若前缀位未满 `k = (1 << prefix) - 1` 则一次性得到结果；若等于 `k`，则把 `n` 设为 `k` 并继续读取后续字节。后续每字节取低 7 位作为 `add`，依次检查 `shift >= 32`、`(UINT32_MAX >> shift) < add`、`UINT32_MAX - add < n` 三个溢出条件，任一成立返回 -1；把 `add << shift` 累加到 `n`，遇到最高位为 0 的字节结束并置 `*fin = 1`。输入提前耗尽时把当前结果写回 `*res`、把下一段需要的位移写入 `*shift_ptr`，但不置 `fin`，由调用方在后续数据到来时以 `initial = left`、`shift = shift` 继续。测试 `test_nghttp2_hd_decode_length` 用编码后的 `UINT32_MAX` 验证了逐字节续解、`1 << 32` 溢出与位移越界三种情形，均为文本证据，未运行。

### 3. 解码器表容量调整 `nghttp2_hd_inflate_change_table_size`

原文件 `lib/nghttp2_hd.c` L1296-1327：
```c
int nghttp2_hd_inflate_change_table_size(
  nghttp2_hd_inflater *inflater, size_t settings_max_dynamic_table_size) {
  switch (inflater->state) {
  case NGHTTP2_HD_STATE_EXPECT_TABLE_SIZE:
  case NGHTTP2_HD_STATE_INFLATE_START:
    break;
  default:
    return NGHTTP2_ERR_INVALID_STATE;
  }

  inflater->settings_hd_table_bufsize_max = settings_max_dynamic_table_size;

  /* It seems that encoder is not required to send dynamic table size
     update if the table size is not changed after applying
     SETTINGS_HEADER_TABLE_SIZE.  RFC 7541 is ambiguous here, but this
     is the intention of the editor.  If new maximum table size is
     strictly smaller than the current negotiated maximum size,
     encoder must send dynamic table size update.  In other cases, we
     cannot expect it to do so. */
  if (inflater->ctx.hd_table_bufsize_max > settings_max_dynamic_table_size) {
    inflater->state = NGHTTP2_HD_STATE_EXPECT_TABLE_SIZE;
    /* Remember minimum value, and validate that encoder sends the
       value less than or equal to this. */
    inflater->min_hd_table_bufsize_max = settings_max_dynamic_table_size;

    inflater->ctx.hd_table_bufsize_max = settings_max_dynamic_table_size;

    hd_context_shrink_table_size(&inflater->ctx, NULL);
  }

  return 0;
}
```

该函数只能在解码器处于 `EXPECT_TABLE_SIZE` 或 `INFLATE_START` 状态时调用，否则返回 `NGHTTP2_ERR_INVALID_STATE`。它先更新 `settings_hd_table_bufsize_max`，随后仅在当前生效上限严格大于新设置值时，把状态切到 `EXPECT_TABLE_SIZE`、把新值同时记入 `min_hd_table_bufsize_max` 与 `ctx.hd_table_bufsize_max` 并立即收缩动态表；若新设置值不小于当前上限，则只更新期望上限，不改变当前容量，也不要求编码器发出表尺寸更新。源码注释专门说明 RFC 7541 在此处含糊：若应用新设置后表容量没有变化，编码器不被要求发送更新；只有新上限严格变小时才必须发送。因此“期望表尺寸更新”状态出现与否取决于比较结果，而 `EXPECT_TABLE_SIZE` 下首字节必须是 0x20 前缀，否则解码立即失败并置 `bad`。

## 二、长度读取、Huffman 读取与三种表示提交

### 4. Huffman 标志、受限长度读取 `hd_inflate_read_len`

原文件 `lib/nghttp2_hd.c` L1686-1731：
```c
static void hd_inflate_set_huffman_encoded(nghttp2_hd_inflater *inflater,
                                           const uint8_t *in) {
  inflater->huffman_encoded = (*in & (1 << 7)) != 0;
}

/*
 * Decodes the integer from the range [in, last).  The result is
 * assigned to |inflater->left|.  If the |inflater->left| is 0, then
 * it performs variable integer decoding from scratch. Otherwise, it
 * uses the |inflater->left| as the initial value and continues to
 * decode assuming that [in, last) begins with intermediary sequence.
 *
 * This function returns the number of bytes read if it succeeds, or
 * one of the following negative error codes:
 *
 * NGHTTP2_ERR_HEADER_COMP
 *   Integer decoding failed
 */
static nghttp2_ssize hd_inflate_read_len(nghttp2_hd_inflater *inflater,
                                         int *rfin, const uint8_t *in,
                                         const uint8_t *last, size_t prefix,
                                         size_t maxlen) {
  nghttp2_ssize rv;
  uint32_t out;

  *rfin = 0;

  rv = decode_length(&out, &inflater->shift, rfin, (uint32_t)inflater->left,
                     inflater->shift, in, last, prefix);

  if (rv == -1) {
    DEBUGF("inflatehd: integer decoding failed\n");
    return NGHTTP2_ERR_HEADER_COMP;
  }

  if (out > maxlen) {
    DEBUGF("inflatehd: integer exceeded the maximum value %zu\n", maxlen);
    return NGHTTP2_ERR_HEADER_COMP;
  }

  inflater->left = out;

  DEBUGF("inflatehd: decoded integer is %u\n", out);

  return rv;
}
```

`hd_inflate_set_huffman_encoded` 取当前首字节最高位（`1 << 7`）写入 `inflater->huffman_encoded`，用于字符串长度字段前的前缀标志。`hd_inflate_read_len` 以 `inflater->left` 作为 `initial`、`inflater->shift` 作为位移调用 `decode_length`，失败（-1）直接转成 `NGHTTP2_ERR_HEADER_COMP`；解出的值若大于调用方传入的 `maxlen` 同样返回 `HEADER_COMP`；否则把结果写回 `inflater->left` 并返回消耗字节数。调用方给出的 `maxlen` 因字段而异：表尺寸更新用 `min(min_hd_table_bufsize_max, settings_hd_table_bufsize_max)`，索引表示用 `get_max_index(&inflater->ctx)`（动态表长度加 61），名称与值长度用 `NGHTTP2_HD_MAX_NV`（65536）。这是解码侧限制超长表容量、越界索引与超长字段的三道静态上限。

### 5. 分段 Huffman 读取与原始字节读取

原文件 `lib/nghttp2_hd.c` L1746-1792：
```c
static nghttp2_ssize hd_inflate_read_huff(nghttp2_hd_inflater *inflater,
                                          nghttp2_buf *buf, const uint8_t *in,
                                          const uint8_t *last) {
  nghttp2_ssize readlen;
  int fin = 0;
  if ((size_t)(last - in) >= inflater->left) {
    last = in + inflater->left;
    fin = 1;
  }
  readlen = nghttp2_hd_huff_decode(&inflater->huff_decode_ctx, buf, in,
                                   (size_t)(last - in), fin);

  if (readlen < 0) {
    DEBUGF("inflatehd: huffman decoding failed\n");
    return readlen;
  }
  if (nghttp2_hd_huff_decode_failure_state(&inflater->huff_decode_ctx)) {
    DEBUGF("inflatehd: huffman decoding failed\n");
    return NGHTTP2_ERR_HEADER_COMP;
  }

  inflater->left -= (size_t)readlen;
  return readlen;
}

/*
 * Reads |inflater->left| bytes from the range [in, last) and copies
 * them into the |buffer|.
 *
 * This function returns the number of bytes read if it succeeds, or
 * one of the following negative error codes:
 *
 * NGHTTP2_ERR_NOMEM
 *   Out of memory
 * NGHTTP2_ERR_HEADER_COMP
 *   Header decompression failed
 */
static nghttp2_ssize hd_inflate_read(nghttp2_hd_inflater *inflater,
                                     nghttp2_buf *buf, const uint8_t *in,
                                     const uint8_t *last) {
  size_t len = nghttp2_min_size((size_t)(last - in), inflater->left);

  buf->last = nghttp2_cpymem(buf->last, in, len);

  inflater->left -= len;
  return (nghttp2_ssize)len;
}
```

`hd_inflate_read_huff` 判断当前可读字节是否已覆盖 `inflater->left`：若是则把 `last` 截到 `in + left` 并把 `fin` 置 1，表示这是该字符串的最后一个分段；然后调用 `nghttp2_hd_huff_decode` 解码，负返回值直接上抛，若解码器进入失败状态 `0x100` 则返回 `NGHTTP2_ERR_HEADER_COMP`，否则从 `left` 中扣除本次处理字节数。因为状态机可跨输入块保持 `huff_decode_ctx`，字符串被拆成多次 `mem_recv` 传入也能连续解码，只有最后一段的 `fin = 1` 才检查接受状态。`hd_inflate_read` 处理未压缩字符串，只复制 `min(可用字节, left)` 到目标缓冲并扣减 `left`，不做其他校验。

### 6. 索引表示与带新名称字面量的提交

原文件 `lib/nghttp2_hd.c` L1798-1848：
```c
static void hd_inflate_commit_indexed(nghttp2_hd_inflater *inflater,
                                      nghttp2_hd_nv *nv_out) {
  nghttp2_hd_nv nv = nghttp2_hd_table_get(&inflater->ctx, inflater->index);

  emit_header(nv_out, &nv);
}

/*
 * Finalize literal header representation - new name- reception. If
 * header is emitted, |*nv_out| is filled with that value and 0 is
 * returned.
 *
 * This function returns 0 if it succeeds, or one of the following
 * negative error codes:
 *
 * NGHTTP2_ERR_NOMEM
 *   Out of memory
 */
static int hd_inflate_commit_newname(nghttp2_hd_inflater *inflater,
                                     nghttp2_hd_nv *nv_out) {
  nghttp2_hd_nv nv;
  int rv;

  if (inflater->no_index) {
    nv.flags = NGHTTP2_NV_FLAG_NO_INDEX;
  } else {
    nv.flags = NGHTTP2_NV_FLAG_NONE;
  }

  nv.name = inflater->namercbuf;
  nv.value = inflater->valuercbuf;
  nv.token = lookup_token(inflater->namercbuf->base, inflater->namercbuf->len);

  if (inflater->index_required) {
    rv = add_hd_table_incremental(&inflater->ctx, &nv, NULL, 0);

    if (rv != 0) {
      return rv;
    }
  }

  emit_header(nv_out, &nv);

  inflater->nv_name_keep = nv.name;
  inflater->nv_value_keep = nv.value;

  inflater->namercbuf = NULL;
  inflater->valuercbuf = NULL;

  return 0;
}
```

`hd_inflate_commit_indexed` 直接按 `inflater->index` 从动态表或静态表取出 `nv` 交给 `emit_header`，不写入动态表。`hd_inflate_commit_newname` 根据 `no_index` 决定 `NGHTTP2_NV_FLAG_NO_INDEX` 或 `NGHTTP2_NV_FLAG_NONE`，把 `namercbuf` 与 `valuercbuf` 挂到 `nv`，用 `lookup_token` 查名称 token；若 `index_required` 为真则调用 `add_hd_table_incremental` 写动态表（解码器不传哈希桶，`map` 为 NULL、`hash` 为 0），失败直接返回错误（可能为 `NGHTTP2_ERR_NOMEM`）；随后输出字段，把 `nv_name_keep` 与 `nv_value_keep` 指向这两个 `rcbuf` 并清空 `namercbuf`/`valuercbuf`，把所有权交给保持指针。由此可见带增量索引的新名称字面量在解码时先入表再输出，且 `no_index`（永不索引）字段虽带 `NO_INDEX` 标志却不会入表，因为其首位模式不是 0x40。

### 7. 带索引名称字面量的提交

原文件 `lib/nghttp2_hd.c` L1861-1894：
```c
static int hd_inflate_commit_indname(nghttp2_hd_inflater *inflater,
                                     nghttp2_hd_nv *nv_out) {
  nghttp2_hd_nv nv;
  int rv;

  nv = nghttp2_hd_table_get(&inflater->ctx, inflater->index);

  if (inflater->no_index) {
    nv.flags = NGHTTP2_NV_FLAG_NO_INDEX;
  } else {
    nv.flags = NGHTTP2_NV_FLAG_NONE;
  }

  nghttp2_rcbuf_incref(nv.name);

  nv.value = inflater->valuercbuf;

  if (inflater->index_required) {
    rv = add_hd_table_incremental(&inflater->ctx, &nv, NULL, 0);
    if (rv != 0) {
      nghttp2_rcbuf_decref(nv.name);
      return NGHTTP2_ERR_NOMEM;
    }
  }

  emit_header(nv_out, &nv);

  inflater->nv_name_keep = nv.name;
  inflater->nv_value_keep = nv.value;

  inflater->valuercbuf = NULL;

  return 0;
}
```

`hd_inflate_commit_indname` 先按 `inflater->index` 从表取名称对应的 `nv`，按 `no_index` 设置输出标志，然后对名称 `rcbuf` 执行 `nghttp2_rcbuf_incref`，把值替换为 `inflater->valuercbuf`。若 `index_required` 为真，则调用 `add_hd_table_incremental` 把“表中已有名称 + 字面量值”的组合写入动态表，失败时释放刚增加的名称引用并返回 `NGHTTP2_ERR_NOMEM`；成功时输出字段，保留名称和值的引用，并只清空 `valuercbuf`（名称引用保留在 `nv_name_keep` 与动态表条目中）。与带新名称路径相比，这条路径不会为名称重新分配内存，而是复用静态表或动态表中已有的 `rcbuf`，因此名称的校验标志缓存也自然得到复用。

## 三、解码主状态机 `nghttp2_hd_inflate_hd_nv`

### 8. 入口检查与表示类型分派

原文件 `lib/nghttp2_hd.c` L1937-2005：
```c
nghttp2_ssize nghttp2_hd_inflate_hd_nv(nghttp2_hd_inflater *inflater,
                                       nghttp2_hd_nv *nv_out,
                                       int *inflate_flags, const uint8_t *in,
                                       size_t inlen, int in_final) {
  nghttp2_ssize rv = 0;
  const uint8_t *first = in;
  const uint8_t *last = in + inlen;
  int rfin = 0;
  int busy = 0;
  nghttp2_mem *mem;

  mem = inflater->ctx.mem;

  if (inflater->ctx.bad) {
    return NGHTTP2_ERR_HEADER_COMP;
  }

  DEBUGF("inflatehd: start state=%d\n", inflater->state);
  hd_inflate_keep_free(inflater);
  *inflate_flags = NGHTTP2_HD_INFLATE_NONE;
  for (; in != last || busy;) {
    busy = 0;
    switch (inflater->state) {
    case NGHTTP2_HD_STATE_EXPECT_TABLE_SIZE:
      if ((*in & 0xE0U) != 0x20U) {
        DEBUGF("inflatehd: header table size change was expected, but saw "
               "0x%02x as first byte",
               *in);
        rv = NGHTTP2_ERR_HEADER_COMP;
        goto fail;
      }
    /* fall through */
    case NGHTTP2_HD_STATE_INFLATE_START:
    case NGHTTP2_HD_STATE_OPCODE:
      if ((*in & 0xE0U) == 0x20U) {
        DEBUGF("inflatehd: header table size change\n");
        if (inflater->state == NGHTTP2_HD_STATE_OPCODE) {
          DEBUGF("inflatehd: header table size change must appear at the head "
                 "of header block\n");
          rv = NGHTTP2_ERR_HEADER_COMP;
          goto fail;
        }
        inflater->opcode = NGHTTP2_HD_OPCODE_INDEXED;
        inflater->state = NGHTTP2_HD_STATE_READ_TABLE_SIZE;
      } else if (*in & 0x80U) {
        DEBUGF("inflatehd: indexed repr\n");
        inflater->opcode = NGHTTP2_HD_OPCODE_INDEXED;
        inflater->state = NGHTTP2_HD_STATE_READ_INDEX;
      } else {
        if (*in == 0x40U || *in == 0 || *in == 0x10U) {
          DEBUGF("inflatehd: literal header repr - new name\n");
          inflater->opcode = NGHTTP2_HD_OPCODE_NEWNAME;
          inflater->state = NGHTTP2_HD_STATE_NEWNAME_CHECK_NAMELEN;
        } else {
          DEBUGF("inflatehd: literal header repr - indexed name\n");
          inflater->opcode = NGHTTP2_HD_OPCODE_INDNAME;
          inflater->state = NGHTTP2_HD_STATE_READ_INDEX;
        }
        inflater->index_required = (*in & 0x40) != 0;
        inflater->no_index = (*in & 0xF0U) == 0x10U;
        DEBUGF("inflatehd: indexing required=%d, no_index=%d\n",
               inflater->index_required, inflater->no_index);
        if (inflater->opcode == NGHTTP2_HD_OPCODE_NEWNAME) {
          ++in;
        }
      }
      inflater->left = 0;
      inflater->shift = 0;
      break;
```

函数开头若 `ctx.bad` 为 1 直接返回 `HEADER_COMP`，实现错误粘滞；随后调用 `hd_inflate_keep_free` 释放上一次输出保留的引用，把 `*inflate_flags` 初始化为 `NONE`，进入 `for (; in != last || busy;)` 循环，允许在消费一个表示后由 `busy = 1` 在同一轮继续处理下一状态。`EXPECT_TABLE_SIZE` 要求当前首字节高三位为 `0x20`，否则失败；落入 `INFLATE_START`/`OPCODE` 后按首字节分类：高三位为 0x20 是表尺寸更新，但若当前已是 `OPCODE`（即块中已出现过字段）则返回 `HEADER_COMP`，因为更新只能出现在报头块开头；最高位为 1（`0x80`）是索引表示，转入 `READ_INDEX`；否则若首字节为 `0x40`、`0x00` 或 `0x10` 则是带新名称字面量，转入 `NEWNAME_CHECK_NAMELEN`，其余是带索引名称字面量，转入 `READ_INDEX`。同时计算 `index_required = (*in & 0x40) != 0` 与 `no_index = (*in & 0xF0) == 0x10`；新名称表示会在分派时把输入指针前移 1 字节（已消费首字节），最后把 `left` 与 `shift` 清零。

### 9. 表尺寸更新读取与索引表示读取

原文件 `lib/nghttp2_hd.c` L2006-2071：
```c
    case NGHTTP2_HD_STATE_READ_TABLE_SIZE:
      rfin = 0;
      rv = hd_inflate_read_len(
        inflater, &rfin, in, last, 5,
        nghttp2_min_size(inflater->min_hd_table_bufsize_max,
                         inflater->settings_hd_table_bufsize_max));
      if (rv < 0) {
        goto fail;
      }
      in += rv;
      if (!rfin) {
        goto almost_ok;
      }
      DEBUGF("inflatehd: table_size=%zu\n", inflater->left);
      inflater->min_hd_table_bufsize_max = UINT32_MAX;
      inflater->ctx.hd_table_bufsize_max = inflater->left;
      hd_context_shrink_table_size(&inflater->ctx, NULL);
      inflater->state = NGHTTP2_HD_STATE_INFLATE_START;
      break;
    case NGHTTP2_HD_STATE_READ_INDEX: {
      size_t prefixlen;

      if (inflater->opcode == NGHTTP2_HD_OPCODE_INDEXED) {
        prefixlen = 7;
      } else if (inflater->index_required) {
        prefixlen = 6;
      } else {
        prefixlen = 4;
      }

      rfin = 0;
      rv = hd_inflate_read_len(inflater, &rfin, in, last, prefixlen,
                               get_max_index(&inflater->ctx));
      if (rv < 0) {
        goto fail;
      }

      in += rv;

      if (!rfin) {
        goto almost_ok;
      }

      if (inflater->left == 0) {
        rv = NGHTTP2_ERR_HEADER_COMP;
        goto fail;
      }

      DEBUGF("inflatehd: index=%zu\n", inflater->left);
      if (inflater->opcode == NGHTTP2_HD_OPCODE_INDEXED) {
        inflater->index = inflater->left;
        --inflater->index;

        hd_inflate_commit_indexed(inflater, nv_out);

        inflater->state = NGHTTP2_HD_STATE_OPCODE;
        *inflate_flags |= NGHTTP2_HD_INFLATE_EMIT;
        return (nghttp2_ssize)(in - first);
      } else {
        inflater->index = inflater->left;
        --inflater->index;

        inflater->state = NGHTTP2_HD_STATE_CHECK_VALUELEN;
      }
      break;
    }
```

`READ_TABLE_SIZE` 以 5 位前缀读取新表容量，上限取 `min(min_hd_table_bufsize_max, settings_hd_table_bufsize_max)`，输入不足则跳`almost_ok` 等待更多数据；读完后把 `min_hd_table_bufsize_max` 重置为 `UINT32_MAX`，把解出的值写入 `ctx.hd_table_bufsize_max` 并收缩动态表，状态回到 `INFLATE_START` 以接受块内后续表示。`READ_INDEX` 按来源选择前缀长度：索引表示 7 位、带增量索引的带索引名称6 位、不索引/永不索引的带索引名称 4 位；上限为 `get_max_index(&inflater->ctx)`。若线格式索引解出 0 则返回 `HEADER_COMP`，因为HPACK 规定索引 0 非法；随后把 1 基索引减 1 存入 `inflater->index`。索引表示立即调用 `hd_inflate_commit_indexed` 输出，置状态为 `OPCODE`、标志或上 `EMIT` 并返回本次消耗字节数；带索引名称则转入 `CHECK_VALUELEN` 继续读取值。

### 10. 名称长度与名称字节读取

原文件 `lib/nghttp2_hd.c` L2072-2156：
```c
    case NGHTTP2_HD_STATE_NEWNAME_CHECK_NAMELEN:
      hd_inflate_set_huffman_encoded(inflater, in);
      inflater->state = NGHTTP2_HD_STATE_NEWNAME_READ_NAMELEN;
      inflater->left = 0;
      inflater->shift = 0;
      DEBUGF("inflatehd: huffman encoded=%d\n", inflater->huffman_encoded != 0);
    /* Fall through */
    case NGHTTP2_HD_STATE_NEWNAME_READ_NAMELEN:
      rfin = 0;
      rv = hd_inflate_read_len(inflater, &rfin, in, last, 7, NGHTTP2_HD_MAX_NV);
      if (rv < 0) {
        goto fail;
      }
      in += rv;
      if (!rfin) {
        DEBUGF("inflatehd: integer not fully decoded. current=%zu\n",
               inflater->left);

        goto almost_ok;
      }

      if (inflater->huffman_encoded) {
        nghttp2_hd_huff_decode_context_init(&inflater->huff_decode_ctx);

        inflater->state = NGHTTP2_HD_STATE_NEWNAME_READ_NAMEHUFF;

        rv = nghttp2_rcbuf_new(
          &inflater->namercbuf,
          nghttp2_huff_estimate_decode_length(inflater->left) + 1, mem);
      } else {
        inflater->state = NGHTTP2_HD_STATE_NEWNAME_READ_NAME;
        rv = nghttp2_rcbuf_new(&inflater->namercbuf, inflater->left + 1, mem);
      }

      if (rv != 0) {
        goto fail;
      }

      nghttp2_buf_wrap_init(&inflater->namebuf, inflater->namercbuf->base,
                            inflater->namercbuf->len);

      break;
    case NGHTTP2_HD_STATE_NEWNAME_READ_NAMEHUFF:
      rv = hd_inflate_read_huff(inflater, &inflater->namebuf, in, last);
      if (rv < 0) {
        goto fail;
      }

      in += rv;

      DEBUGF("inflatehd: %td bytes read\n", rv);

      if (inflater->left) {
        DEBUGF("inflatehd: still %zu bytes to go\n", inflater->left);

        goto almost_ok;
      }

      *inflater->namebuf.last = '\0';
      inflater->namercbuf->len = nghttp2_buf_len(&inflater->namebuf);

      inflater->state = NGHTTP2_HD_STATE_CHECK_VALUELEN;

      break;
    case NGHTTP2_HD_STATE_NEWNAME_READ_NAME:
      rv = hd_inflate_read(inflater, &inflater->namebuf, in, last);
      if (rv < 0) {
        goto fail;
      }

      in += rv;

      DEBUGF("inflatehd: %td bytes read\n", rv);
      if (inflater->left) {
        DEBUGF("inflatehd: still %zu bytes to go\n", inflater->left);

        goto almost_ok;
      }

      *inflater->namebuf.last = '\0';
      inflater->namercbuf->len = nghttp2_buf_len(&inflater->namebuf);

      inflater->state = NGHTTP2_HD_STATE_CHECK_VALUELEN;

      break;
```

`NEWNAME_CHECK_NAMELEN` 读取当前首字节判断名称是否 Huffman 编码，随后转入 `NEWNAME_READ_NAMELEN` 并以 7 位前缀读取名称长度，上限为 `NGHTTP2_HD_MAX_NV`（65536）。长度未读完转 `almost_ok` 等待续传；读完后按是否 Huffman 编码选择不同分支并分配 `rcbuf`：Huffman 分支先用 `nghttp2_huff_estimate_decode_length(left) + 1` 按 `len * 8 / 5` 估算最大解码长度（最短 Huffman 码 5 位，即 8/5 膨胀比）分配缓冲并初始化 Huffman 解码上下文；原始分支按 `left + 1` 分配。随后用 `nghttp2_buf_wrap_init` 把 `namebuf` 包在 `rcbuf` 内存上。`NEWNAME_READ_NAMEHUFF` 与 `NEWNAME_READ_NAME` 分别调用分段 Huffman 读取或直接复制，未读完转 `almost_ok`，读完补空字符、把 `namercbuf->len` 更新为实际长度并进入 `CHECK_VALUELEN`。估算长度是静态上界，实际长度以解码写入的字节数为准。

### 11. 值读取、提交与输出返回

原文件 `lib/nghttp2_hd.c` L2157-2270：
```c
    case NGHTTP2_HD_STATE_CHECK_VALUELEN:
      hd_inflate_set_huffman_encoded(inflater, in);
      inflater->state = NGHTTP2_HD_STATE_READ_VALUELEN;
      inflater->left = 0;
      inflater->shift = 0;
      DEBUGF("inflatehd: huffman encoded=%d\n", inflater->huffman_encoded != 0);
    /* Fall through */
    case NGHTTP2_HD_STATE_READ_VALUELEN:
      rfin = 0;
      rv = hd_inflate_read_len(inflater, &rfin, in, last, 7, NGHTTP2_HD_MAX_NV);
      if (rv < 0) {
        goto fail;
      }

      in += rv;

      if (!rfin) {
        goto almost_ok;
      }

      DEBUGF("inflatehd: valuelen=%zu\n", inflater->left);

      if (inflater->huffman_encoded) {
        nghttp2_hd_huff_decode_context_init(&inflater->huff_decode_ctx);

        inflater->state = NGHTTP2_HD_STATE_READ_VALUEHUFF;

        rv = nghttp2_rcbuf_new(
          &inflater->valuercbuf,
          nghttp2_huff_estimate_decode_length(inflater->left) + 1, mem);
      } else {
        inflater->state = NGHTTP2_HD_STATE_READ_VALUE;

        rv = nghttp2_rcbuf_new(&inflater->valuercbuf, inflater->left + 1, mem);
      }

      if (rv != 0) {
        goto fail;
      }

      nghttp2_buf_wrap_init(&inflater->valuebuf, inflater->valuercbuf->base,
                            inflater->valuercbuf->len);

      busy = 1;

      break;
    case NGHTTP2_HD_STATE_READ_VALUEHUFF:
      rv = hd_inflate_read_huff(inflater, &inflater->valuebuf, in, last);
      if (rv < 0) {
        goto fail;
      }

      in += rv;

      DEBUGF("inflatehd: %td bytes read\n", rv);

      if (inflater->left) {
        DEBUGF("inflatehd: still %zu bytes to go\n", inflater->left);

        goto almost_ok;
      }

      *inflater->valuebuf.last = '\0';
      inflater->valuercbuf->len = nghttp2_buf_len(&inflater->valuebuf);

      if (inflater->opcode == NGHTTP2_HD_OPCODE_NEWNAME) {
        rv = hd_inflate_commit_newname(inflater, nv_out);
      } else {
        rv = hd_inflate_commit_indname(inflater, nv_out);
      }

      if (rv != 0) {
        goto fail;
      }

      inflater->state = NGHTTP2_HD_STATE_OPCODE;
      *inflate_flags |= NGHTTP2_HD_INFLATE_EMIT;

      return (nghttp2_ssize)(in - first);
    case NGHTTP2_HD_STATE_READ_VALUE:
      rv = hd_inflate_read(inflater, &inflater->valuebuf, in, last);
      if (rv < 0) {
        DEBUGF("inflatehd: value read failure %td: %s\n", rv,
               nghttp2_strerror((int)rv));
        goto fail;
      }

      in += rv;

      DEBUGF("inflatehd: %td bytes read\n", rv);

      if (inflater->left) {
        DEBUGF("inflatehd: still %zu bytes to go\n", inflater->left);
        goto almost_ok;
      }

      *inflater->valuebuf.last = '\0';
      inflater->valuercbuf->len = nghttp2_buf_len(&inflater->valuebuf);

      if (inflater->opcode == NGHTTP2_HD_OPCODE_NEWNAME) {
        rv = hd_inflate_commit_newname(inflater, nv_out);
      } else {
        rv = hd_inflate_commit_indname(inflater, nv_out);
      }

      if (rv != 0) {
        goto fail;
      }

      inflater->state = NGHTTP2_HD_STATE_OPCODE;
      *inflate_flags |= NGHTTP2_HD_INFLATE_EMIT;

      return (nghttp2_ssize)(in - first);
    }
```

`CHECK_VALUELEN` 读取首字节的 Huffman 标志并落入 `READ_VALUELEN`，以 7 位前缀读取值长度，上限同样为 65536；读完后按是否 Huffman 分配估算长度或原长的 `rcbuf`，并用 `valuebuf` 包装后置 `busy = 1`，使循环在同一轮内继续处理值字节。`READ_VALUEHUFF` 与 `READ_VALUE` 的结构与名称读取对称：读取、判断 `left` 是否清零、补空字符、更新 `rcbuf->len`，然后按 `opcode` 调用 `hd_inflate_commit_newname` 或 `hd_inflate_commit_indname`；提交失败走 `fail` 置 `ctx.bad = 1`，成功则把状态切回 `OPCODE`、标志或上 `EMIT` 并返回已处理字节数。每次遇到 `EMIT` 都立即返回，因此一次 `nghttp2_hd_inflate_hd_nv` 调用最多输出一个头字段，调用方需要循环调用直到 `FINAL`。

### 12. 输入结束判定、错误粘滞与 `end_headers`

原文件 `lib/nghttp2_hd.c` L2271-2312：
```c
  }

  assert(in == last);

  DEBUGF("inflatehd: all input bytes were processed\n");

  if (in_final) {
    DEBUGF("inflatehd: in_final set\n");

    if (inflater->state != NGHTTP2_HD_STATE_OPCODE &&
        inflater->state != NGHTTP2_HD_STATE_INFLATE_START) {
      DEBUGF("inflatehd: unacceptable state=%d\n", inflater->state);
      rv = NGHTTP2_ERR_HEADER_COMP;

      goto fail;
    }
    *inflate_flags |= NGHTTP2_HD_INFLATE_FINAL;
  }
  return (nghttp2_ssize)(in - first);

almost_ok:
  if (in_final) {
    DEBUGF("inflatehd: input ended prematurely\n");

    rv = NGHTTP2_ERR_HEADER_COMP;

    goto fail;
  }
  return (nghttp2_ssize)(in - first);

fail:
  DEBUGF("inflatehd: error return %td\n", rv);

  inflater->ctx.bad = 1;
  return rv;
}

int nghttp2_hd_inflate_end_headers(nghttp2_hd_inflater *inflater) {
  hd_inflate_keep_free(inflater);
  inflater->state = NGHTTP2_HD_STATE_INFLATE_START;
  return 0;
}
```

当循环因为输入耗尽且不再 `busy` 而退出时，若 `in_final` 为真，函数检查当前状态必须是 `OPCODE` 或 `INFLATE_START`（即没有停在半个表示中间），否则返回 `HEADER_COMP`，通过后把标志或上 `FINAL` 并返回消耗字节数。`almost_ok` 标签用于“表示尚未读完但当前输入已耗尽”：若此时 `in_final` 为真则判定输入提前结束并走 `fail` 返回 `HEADER_COMP`，否则正常返回已处理字节数，等待调用方续传。`fail` 统一执行 `inflater->ctx.bad = 1` 并返回错误码，此后任何调用都会直接返回 `HEADER_COMP`，这与编码器的 `bad` 粘滞对称。`nghttp2_hd_inflate_end_headers` 在现场释放保留引用并把状态重置为 `INFLATE_START`，供调用方在收到 `FINAL` 后进入下一个报头块。

## 四、Huffman 编解码、生成表与示例调用

### 13. Huffman 状态、转移表与长度估算

原文件 `lib/nghttp2_hd_huffman.h` L34-78：
```c
/* FSA accepts this state as the end of huffman encoding sequence. */
#define NGHTTP2_HUFF_ACCEPTED 0x01U
/* This state emits symbol */
#define NGHTTP2_HUFF_SYM 0x02U

typedef struct {
  /* fstate is the current huffman decoding state, which is actually
     the node ID of internal huffman tree.  We have 257 leaf nodes,
     but they are identical to root node other than emitting a symbol,
     so we have 256 internal nodes [1..255], inclusive.  The node ID
     256 is a special node and it is a terminal state that means
     decoding failed. */
  uint16_t fstate;
  /* flags is the bitwise OR of zero or more of NGHTTP2_HUFF_*
     values. */
  uint8_t flags;
  /* symbol if NGHTTP2_HUFF_SYM flag set */
  uint8_t sym;
} nghttp2_huff_decode;

typedef nghttp2_huff_decode huff_decode_table_type[16];

typedef struct {
  /* fstate is the current huffman decoding state. */
  uint16_t fstate;
  uint8_t flags;
} nghttp2_hd_huff_decode_context;

typedef struct {
  /* The number of bits in this code */
  uint32_t nbits;
  /* Huffman code aligned to LSB */
  uint32_t code;
} nghttp2_huff_sym;

extern const nghttp2_huff_sym huff_sym_table[];
extern const nghttp2_huff_decode huff_decode_table[][16];

/*
 * nghttp2_huff_estimate_decode_length returns the estimated decoded
 * length of the huffman encoded string of length |len|.
 */
static inline size_t nghttp2_huff_estimate_decode_length(size_t len) {
  return len * 8 / 5;
}
```

`NGHTTP2_HUFF_ACCEPTED`（0x01）表示当前状态可作为编码序列的合法结尾，`NGHTTP2_HUFF_SYM`（0x02）表示该转移输出了一个符号。`nghttp2_huff_decode` 每项包含下一状态 `fstate`、标志 `flags` 与可选符号 `sym`；结构注释说明内部节点编号为 0～255，编号 256 是表示解码失败的终态；`nghttp2_huff_decode_table[][16]` 按“当前状态 × 输入半字节”索引。上下文 `nghttp2_hd_huff_decode_context` 只保存 `fstate` 与 `flags`，因此可跨输入分片续解。`nghttp2_huff_sym` 保存码长 `nbits` 与 32 位码字 `code`（头文件注释写“aligned to LSB”，但从后文 Huffman 数据表与编码函数的左移用法看，表中数值实际左对齐到 32 位高位）。`nghttp2_huff_estimate_decode_length(len)` 返回 `len * 8 / 5`，用于解码前分配上界缓冲。

### 14. Huffman 编码与计数

原文件 `lib/nghttp2_hd_huffman.c` L34-104：
```c
size_t nghttp2_hd_huff_encode_count(const uint8_t *src, size_t len) {
  size_t i;
  size_t nbits = 0;

  for (i = 0; i < len; ++i) {
    nbits += huff_sym_table[src[i]].nbits;
  }
  /* pad the prefix of EOS (256) */
  return (nbits + 7) / 8;
}

int nghttp2_hd_huff_encode(nghttp2_bufs *bufs, const uint8_t *src,
                           size_t srclen) {
  const nghttp2_huff_sym *sym;
  const uint8_t *end = src + srclen;
  uint64_t code = 0;
  uint32_t x;
  size_t nbits = 0;
  size_t avail;
  int rv;

  avail = nghttp2_bufs_cur_avail(bufs);

  for (; src != end;) {
    sym = &huff_sym_table[*src++];
    code |= (uint64_t)sym->code << (32 - nbits);
    nbits += sym->nbits;
    if (nbits < 32) {
      continue;
    }
    if (avail >= 4) {
      x = htonl((uint32_t)(code >> 32));
      memcpy(bufs->cur->buf.last, &x, 4);
      bufs->cur->buf.last += 4;
      avail -= 4;
      code <<= 32;
      nbits -= 32;
      continue;
    }

    for (; nbits >= 8;) {
      rv = nghttp2_bufs_addb(bufs, (uint8_t)(code >> 56));
      if (rv != 0) {
        return rv;
      }
      code <<= 8;
      nbits -= 8;
    }

    avail = nghttp2_bufs_cur_avail(bufs);
  }

  for (; nbits >= 8;) {
    rv = nghttp2_bufs_addb(bufs, (uint8_t)(code >> 56));
    if (rv != 0) {
      return rv;
    }
    code <<= 8;
    nbits -= 8;
  }

  if (nbits) {
    rv = nghttp2_bufs_addb(
      bufs, (uint8_t)((uint8_t)(code >> 56) | ((1 << (8 - nbits)) - 1)));
    if (rv != 0) {
      return rv;
    }
  }

  return 0;
}
```

`nghttp2_hd_huff_encode_count` 累加每个字节对应的 `nbits`，返回 `(nbits + 7) / 8`，注释写明末尾不足一字节的部分按 EOS 前缀补 1 位。`nghttp2_hd_huff_encode` 用 64 位变量 `code` 累积码字：每读入一个符号执行 `code |= code64 << (32 - nbits)` 并累加 `nbits`；当累计位数达到 32 位时，若当前缓冲剩余至少 4 字节则把高 32 位经 `htonl` 一次性写出并左移 32 位、扣掉 32 位；否则退化为逐字节写出高 8 位直到不足 8 位并刷新可用空间。主循环结束后先写出剩余整字节，若仍有 `nbits` 余位则把最高字节与 `(1 << (8 - nbits)) - 1` 按位或后写出，即用全 1（EOS 前缀）填充。`nghttp2_bufs_addb` 的错误会逐层返回。

### 15. Huffman 解码与失败状态检测

原文件 `lib/nghttp2_hd_huffman.c` L106-147：
```c
void nghttp2_hd_huff_decode_context_init(nghttp2_hd_huff_decode_context *ctx) {
  ctx->fstate = 0;
  ctx->flags = NGHTTP2_HUFF_ACCEPTED;
}

nghttp2_ssize nghttp2_hd_huff_decode(nghttp2_hd_huff_decode_context *ctx,
                                     nghttp2_buf *buf, const uint8_t *src,
                                     size_t srclen, int final) {
  const uint8_t *end = src + srclen;
  nghttp2_huff_decode t = {ctx->fstate, ctx->flags, 0};
  uint8_t c;

  /* We use the decoding algorithm described in
      - http://graphics.ics.uci.edu/pub/Prefix.pdf [!!! NO LONGER VALID !!!]
      - https://ics.uci.edu/~dan/pubs/Prefix.pdf
      - https://github.com/nghttp2/nghttp2/files/15141264/Prefix.pdf */
  for (; src != end;) {
    c = *src++;
    t = huff_decode_table[t.fstate][c >> 4];
    if (t.flags & NGHTTP2_HUFF_SYM) {
      *buf->last++ = t.sym;
    }

    t = huff_decode_table[t.fstate][c & 0xF];
    if (t.flags & NGHTTP2_HUFF_SYM) {
      *buf->last++ = t.sym;
    }
  }

  ctx->fstate = t.fstate;
  ctx->flags = t.flags;

  if (final && !(ctx->flags & NGHTTP2_HUFF_ACCEPTED)) {
    return NGHTTP2_ERR_HEADER_COMP;
  }

  return (nghttp2_ssize)srclen;
}

int nghttp2_hd_huff_decode_failure_state(nghttp2_hd_huff_decode_context *ctx) {
  return ctx->fstate == 0x100;
}
```

`nghttp2_hd_huff_decode_context_init` 把 `fstate` 置 0、`flags` 置为 `ACCEPTED`，表示空串是合法前缀。`nghttp2_hd_huff_decode` 对每个输入字节先查高半字节 `huff_decode_table[t.fstate][c >> 4]`，若结果带 `SYM` 标志就把 `t.sym` 写到 `buf->last` 并后移，再以同样方式查低半字节 `huff_decode_table[t.fstate][c & 0xF]`；处理完后把最终的 `fstate` 与 `flags` 写回上下文。若 `final` 为真且最终标志不含 `ACCEPTED`，返回 `NGHTTP2_ERR_HEADER_COMP`，对应填充位不是全 1 或序列被截断；否则返回已处理字节数。`nghttp2_hd_huff_decode_failure_state` 简单判断 `fstate == 0x100`，即转移进入了全 1 的失败终态节点，供分段读取路径在中途检测失败。

### 16. Huffman 符号表开头（生成数据）

原文件 `lib/nghttp2_hd_huffman_data.c` L27-45：
```c
/* Generated by mkhufftbl.py */

const nghttp2_huff_sym huff_sym_table[] = {
  {13, 0xFFC00000U}, {23, 0xFFFFB000U}, {28, 0xFFFFFE20U}, {28, 0xFFFFFE30U},
  {28, 0xFFFFFE40U}, {28, 0xFFFFFE50U}, {28, 0xFFFFFE60U}, {28, 0xFFFFFE70U},
  {28, 0xFFFFFE80U}, {24, 0xFFFFEA00U}, {30, 0xFFFFFFF0U}, {28, 0xFFFFFE90U},
  {28, 0xFFFFFEA0U}, {30, 0xFFFFFFF4U}, {28, 0xFFFFFEB0U}, {28, 0xFFFFFEC0U},
  {28, 0xFFFFFED0U}, {28, 0xFFFFFEE0U}, {28, 0xFFFFFEF0U}, {28, 0xFFFFFF00U},
  {28, 0xFFFFFF10U}, {28, 0xFFFFFF20U}, {30, 0xFFFFFFF8U}, {28, 0xFFFFFF30U},
  {28, 0xFFFFFF40U}, {28, 0xFFFFFF50U}, {28, 0xFFFFFF60U}, {28, 0xFFFFFF70U},
  {28, 0xFFFFFF80U}, {28, 0xFFFFFF90U}, {28, 0xFFFFFFA0U}, {28, 0xFFFFFFB0U},
  {6, 0x50000000U},  {10, 0xFE000000U}, {10, 0xFE400000U}, {12, 0xFFA00000U},
  {13, 0xFFC80000U}, {6, 0x54000000U},  {8, 0xF8000000U},  {11, 0xFF400000U},
  {10, 0xFE800000U}, {10, 0xFEC00000U}, {8, 0xF9000000U},  {11, 0xFF600000U},
  {8, 0xFA000000U},  {6, 0x58000000U},  {6, 0x5C000000U},  {6, 0x60000000U},
  {5, 0x0U},         {5, 0x8000000U},   {5, 0x10000000U},  {6, 0x64000000U},
  {6, 0x68000000U},  {6, 0x6C000000U},  {6, 0x70000000U},  {6, 0x74000000U},
  {6, 0x78000000U},  {6, 0x7C000000U},  {7, 0xB8000000U},  {8, 0xFB000000U},
  {15, 0xFFF80000U}, {6, 0x80000000U},  {12, 0xFFB00000U}, {10, 0xFF000000U},
```

数据文件顶部标明 `Generated by mkhufftbl.py`，`huff_sym_table` 按字节值 0～255 排列（末尾另有 EOS 条目）。开头 0～31 号控制字节对应较长的码字：例如 0 号为 13 位、码字 `0xFFC00000`（左对齐到 32 位）；32 号空格为 6 位、码字 `0x50000000`；48 号字符 '0' 为 5 位、码字 `0x0`，是表中最短的码长之一。码长 `nbits` 与左对齐码字 `code` 的二元组正是 `nghttp2_hd_huff_encode` 逐符号累加所用的输入；由于所有表值都由脚本按 RFC 7541 附录生成，这里只摘录起始若干行用于说明数据格式，完整 257 项与 257×16 转移表以归档原文为准。

### 17. Huffman 解码转移表首节点

原文件 `lib/nghttp2_hd_huffman_data.c` L96-115：
```c
const nghttp2_huff_decode huff_decode_table[][16] = {
  /* 0 */
  {
    {0x04, 0x00, 0x00},
    {0x05, 0x00, 0x00},
    {0x07, 0x00, 0x00},
    {0x08, 0x00, 0x00},
    {0x0B, 0x00, 0x00},
    {0x0C, 0x00, 0x00},
    {0x10, 0x00, 0x00},
    {0x13, 0x00, 0x00},
    {0x19, 0x00, 0x00},
    {0x1C, 0x00, 0x00},
    {0x20, 0x00, 0x00},
    {0x23, 0x00, 0x00},
    {0x2A, 0x00, 0x00},
    {0x31, 0x00, 0x00},
    {0x39, 0x00, 0x00},
    {0x40, 0x01, 0x00},
  },
```

`huff_decode_table[][16]` 的每一行对应一个状态，每行 16 个元素对应输入半字节 0x0～0xF。状态 0 的前 15 项分别转移到状态 4、5、7、8、0x0B、0x0C、0x10、0x13、0x19、0x1C、0x20、0x23、0x2A、0x31、0x39，均未输出符号；第 16 项（半字节 0xF）转移到状态 0x40 并带 `0x01`（`ACCEPTED`）标志，未输出符号。这种“状态 × 半字节”的扁平转移表把逐位前缀树查表压缩为每字节两次数组访问，是 `nghttp2_hd_huff_decode` 性能与状态跨分片保持的实现基础。静态阅读只展示表首节点的结构，未逐一核对全部 257 行数据与 RFC 表的一致性。

### 18. Huffman 转移表失败终态节点

原文件 `lib/nghttp2_hd_huffman_data.c` L4961-4980：
```c
  /* 256 */
  {
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
    {0x100, 0x00, 0x00},
  },
};
```

表尾 `/* 256 */` 行对应状态编号 256，16 个半字节转移全部写为 `{0x100, 0x00, 0x00}`，即任何输入都停留在 0x100 且不输出符号、不置接受标志。解码函数在每段输入结束后把 `fstate` 写回上下文，`nghttp2_hd_huff_decode_failure_state` 据此判断是否已进入该终态；分段 Huffman 读取 `hd_inflate_read_huff` 在 `nghttp2_hd_huff_decode` 返回后立即检查失败状态，即使还没到最后一个分段也能提前返回 `HEADER_COMP`。这个全吸收节点保证非法码字或错误填充不会被误判为有效符号序列。

### 19. Huffman 表生成脚本主流程

原文件 `mkhufftbl.py` L399-455：
```python
if __name__ == '__main__':
    ctx = Context()
    symbol_tbl = [(None, 0) for i in range(257)]

    for line in StringIO(HUFFMAN_CODE_TABLE):
        m = re.match(
            r'.*\(\s*(\d+)\)\s+([|01]+)\s+(\S+)\s+\[\s*(\d+)\].*', line)
        if m:
            sym = int(m.group(1))
            bits = re.sub(r'\|', '', m.group(2))
            code = m.group(3)
            nbits = int(m.group(4))
            if len(code) > 8:
                raise Error('Code is more than 4 bytes long')
            assert(len(bits) == nbits)
            symbol_tbl[sym] = (nbits, code)
            huffman_tree_add(ctx, sym, bits)

    huffman_tree_set_node_id(ctx)
    huffman_tree_build_transition_table(ctx)

    print('''\
typedef struct {
  uint32_t nbits;
  uint32_t code;
} nghttp2_huff_sym;
''')

    print('''\
const nghttp2_huff_sym huff_sym_table[] = {''')
    for i in range(257):
        nbits = symbol_tbl[i][0]
        k = int(symbol_tbl[i][1], 16)
        k = k << (32 - nbits)
        print('''\
  {{ {}, 0x{}U }}{}\
'''.format(symbol_tbl[i][0], hex(k)[2:].upper(), ',' if i < 256 else ''))
    print('};')
    print()

    print('''\
#define NGHTTP2_HUFF_ACCEPTED 0x{:02X}U
#define NGHTTP2_HUFF_SYM 0x{:02X}U
'''.format(NGHTTP2_HUFF_ACCEPTED, NGHTTP2_HUFF_SYM))

    print('''\
typedef struct {
  uint16_t fstate;
  uint8_t flags;
  uint8_t sym;
} nghttp2_huff_decode;
''')

    print('''\
const nghttp2_huff_decode huff_decode_table[][16] = {''')
    huffman_tree_print_transition_table(ctx)
    print('};')
```

脚本在 `__main__` 中构造 `Context` 与长度 257 的符号表，逐行用正则解析内嵌的 `HUFFMAN_CODE_TABLE`（来自 RFC 7541）：提取符号编号、去掉分隔竖线的比特串、十六进制码字与码长，断言码字不超过 8 个十六进制位且比特串长度等于码长，然后登记符号表并把码字插入 Huffman 树。之后执行 `huffman_tree_set_node_id` 与 `huffman_tree_build_transition_table`，再依次打印 `nghttp2_huff_sym` 结构、`huff_sym_table` （码字左移 `32 - nbits` 位）、`NGHTTP2_HUFF_ACCEPTED`/`SYM` 宏、`nghttp2_huff_decode` 结构与 `huff_decode_table` 主体，最后打印表尾分号。`_print_transition_table` 对每个内部节点输出 16 个转移：空目标写状态 256，叶节点写状态 0 并置 `ACCEPTED`，有符号时置 `SYM`；`huffman_tree_print_transition_table` 额外输出 256 号全失败行。这解释了归档数据文件每个字节的来源，但本专题未运行该脚本。

### 20. 静态表生成脚本

原文件 `mkstatichdtbl.py` L1-36：
```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# This scripts reads static table entries [1] and generates
# nghttp2_hd_static_entry table.  This table is used in
# lib/nghttp2_hd.c.
#
# [1] https://httpwg.org/specs/rfc7541.html

import re, sys

def hd_map_hash(name):
  h = 2166136261

  # FNV hash variant: http://isthe.com/chongo/tech/comp/fnv/
  for c in name:
    h ^= ord(c)
    h *= 16777619
    h &= 0xffffffff

  return h

entries = []
for line in sys.stdin:
    m = re.match(r'(\d+)\s+(\S+)\s+(\S.*)?', line)
    val = m.group(3).strip() if m.group(3) else ''
    entries.append((int(m.group(1)), m.group(2), val))

print('static nghttp2_hd_entry static_table[] = {')
idx = 0
for i, ent in enumerate(entries):
    if entries[idx][1] != ent[1]:
        idx = i
    print('MAKE_STATIC_ENT("{}", "{}", {}, {}u),'\
        .format(ent[1], ent[2], entries[idx][0] - 1, hd_map_hash(ent[1])))
print('};')
```

该脚本从标准输入读取形如“编号 名称 值”的静态表条目，用正则拆分为编号、名称与可选值；按行序追踪同一名称的起始行，输出 C 数组 `static nghttp2_hd_entry static_table[]` 的 `MAKE_STATIC_ENT(name, value, token, hash)` 项。其中 `token` 取该名称首个条目的编号减 1（如 `:authority` 在静态表编号 1 得 token 0、`:method` 起始编号 2 得 token 1、`:path` 起始编号 4 得 token 3），这正是 `lib/nghttp2_hd.h` 中 `nghttp2_token` 枚举值与 `search_static_table` 以 token 为起点扫描同名条目的前提；哈希函数 `hd_map_hash` 用 `h ^= ord(c); h *= 16777619; h &= 0xffffffff` 的 FNV-1a 变体，与 C 代码中位移加法形式的 `name_hash` 数学等价。脚本只负责生成表，本专题未执行它。

### 21. 示例中的解码循环 `inflate_header_block`

原文件 `examples/deflate.c` L168-208：
```c
int inflate_header_block(nghttp2_hd_inflater *inflater, uint8_t *in,
                         size_t inlen, int final) {
  nghttp2_ssize rv;

  for (;;) {
    nghttp2_nv nv;
    int inflate_flags = 0;
    size_t proclen;

    rv =
      nghttp2_hd_inflate_hd3(inflater, &nv, &inflate_flags, in, inlen, final);

    if (rv < 0) {
      fprintf(stderr, "inflate failed with error code %td", rv);
      return -1;
    }

    proclen = (size_t)rv;

    in += proclen;
    inlen -= proclen;

    if (inflate_flags & NGHTTP2_HD_INFLATE_EMIT) {
      fwrite(nv.name, 1, nv.namelen, stderr);
      fprintf(stderr, ": ");
      fwrite(nv.value, 1, nv.valuelen, stderr);
      fprintf(stderr, "\n");
    }

    if (inflate_flags & NGHTTP2_HD_INFLATE_FINAL) {
      nghttp2_hd_inflate_end_headers(inflater);
      break;
    }

    if ((inflate_flags & NGHTTP2_HD_INFLATE_EMIT) == 0 && inlen == 0) {
      break;
    }
  }

  return 0;
}
```

示例函数展示了 `nghttp2_hd_inflate_hd3` 的典型调用形态：循环调用并把 `final` 原样传入；`rv < 0` 时向 stderr 打印错误并返回 -1；成功时按 `proclen` 前移输入指针、减少剩余长度；若标志含 `NGHTTP2_HD_INFLATE_EMIT` 则把 `nv.name` 与 `nv.value` 写出到 stderr；若含 `NGHTTP2_HD_INFLATE_FINAL` 则调用 `nghttp2_hd_inflate_end_headers` 并跳出循环；若既没有 `EMIT` 且 `inlen == 0` 也跳出。该示例在 `deflate()` 中把整块压缩数据（`final = 1`）传入，因此正常情况下循环会在耗尽输入时收到 `FINAL`；循环末尾的兜底条件也提示调用方必须同时处理“无 EMIT 且输入用完”的状态。文档 `doc/sources/tutorial-hpack.rst` 对 `EMIT`、`FINAL` 与 `end_headers` 的说明与此一致，本专题只静态阅读该示例，未编译运行。

## 静态观察与未执行声明

本组节选展示了 nghttp2 HPACK 解码器的完整边界：`nghttp2_hd_inflate_hd_nv` 是跨输入块续跑的状态机，表尺寸更新（0x20 前缀）只能出现在报头块开头，且在 `nghttp2_hd_inflate_change_table_size` 发现新上限严格小于当前值时会强制要求编码器先发更新；索引 0、越界索引、超过 65536 的名称或值长度以及非法整数位移都会返回 `NGHTTP2_ERR_HEADER_COMP` 并把 `ctx.bad` 置 1；Huffman 解码使用 257 状态（含 0x100 失败终态）的半字节转移表，最后一段必须处于 `ACCEPTED` 状态，编码器则只在 Huffman 更短时使用并在末尾用全 1 填充；字符串缓冲按 `len * 8 / 5` 估算上界分配。以上全部为固定提交源码、生成脚本与示例文本的静态阅读结论，未安装、未编译、未启动或执行 nghttp2、Python 生成脚本或任何测试，未运行任何解码验证，结论未执行、未实测。
