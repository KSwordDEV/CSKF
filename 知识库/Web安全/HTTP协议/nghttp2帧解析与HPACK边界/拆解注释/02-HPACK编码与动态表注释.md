# 拆解注释 02：HPACK 编码、动态表与静态表边界

本篇围绕 nghttp2 `v1.72.0` 的 HPACK 编码器 `lib/nghttp2_hd.c` 与 `lib/nghttp2_hd.h`，节选 20 处上游源码并逐段说明：动态表尺寸常量、HPACK 校验标志缓存、`nghttp2_hd_context`/deflater 结构、哈希桶与环形缓冲、前缀整数编码、表尺寸更新与索引表示、字符串 Huffman 选择、静态/动态表查找与驱逐、编码索引策略、`deflate_nv` 与批量编码入口、以及输出上界 `nghttp2_hd_deflate_bound`。所有行号对应固定提交 `f3ba7e87e1c7fa901030199c88bb519ce8f56151`（标签 `v1.72.0`，提交日期 2026-12-21）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 nghttp2 及其依赖，未运行任何 HPACK 编码或测试，结论未执行、未实测。

## 一、HPACK 常量、校验标志与上下文结构

### 1. 动态表尺寸与条目开销常量

原文件 `lib/nghttp2_hd.h` L39-53：
```c
#define NGHTTP2_HD_DEFAULT_MAX_BUFFER_SIZE NGHTTP2_DEFAULT_HEADER_TABLE_SIZE
#define NGHTTP2_HD_ENTRY_OVERHEAD 32

/* The maximum length of one name/value pair.  This is the sum of the
   length of name and value.  This is not specified by the spec. We
   just chose the arbitrary size */
#define NGHTTP2_HD_MAX_NV 65536

/* Default size of maximum table buffer size for encoder. Even if
   remote decoder notifies larger buffer size for its decoding,
   encoder only uses the memory up to this value. */
#define NGHTTP2_HD_DEFAULT_MAX_DEFLATE_BUFFER_SIZE (1 << 12)

/* Exported for unit test */
#define NGHTTP2_STATIC_TABLE_LENGTH 61
```

`NGHTTP2_HD_DEFAULT_MAX_BUFFER_SIZE` 直接复用公共常量 `NGHTTP2_DEFAULT_HEADER_TABLE_SIZE`（4096）；`NGHTTP2_HD_ENTRY_OVERHEAD` 为 32，对应 HPACK 中每条动态表条目额外计入的 32 字节开销；`NGHTTP2_HD_MAX_NV` 为 65,536，注释说明这是 name 与 value 长度之和的上限，并非协议规定而是库自行选定的任意值（用于解码时的长度上限）。`NGHTTP2_HD_DEFAULT_MAX_DEFLATE_BUFFER_SIZE` 为 `1 << 12`（4096），注释强调即便对端通告更大的解码表容量，编码器也只用到这里设置的上限；`NGHTTP2_STATIC_TABLE_LENGTH` 为 61，是 RFC 7541 静态表条目数，供索引换算与单元测试使用。

### 2. HPACK 名称/值校验结果标志

原文件 `lib/nghttp2_hd.h` L57-83：
```c
/* NGHTTP2_HPACK_NAME_FLAG_VALIDATED is set when the validation is
   performed for the field name.  If the field name passes the
   validation, NGHTTP2_HPACK_NAME_FLAG_OK is set. */
#define NGHTTP2_HPACK_NAME_FLAG_VALIDATED 0x01U
/* NGHTTP2_HPACK_NAME_FLAG_OK is set when the field name passes the
   validation.  If this flag is missing, the validation has failed. */
#define NGHTTP2_HPACK_NAME_FLAG_OK 0x02U
/* NGHTTP2_HPACK_NAME_FLAG_UPCASE is set when the field name contains
   upper case letter found during validation. */
#define NGHTTP2_HPACK_NAME_FLAG_UPCASE 0x04U

/* NGHTTP2_HPACK_VALUE_FLAG_VALIDATED is set when the validation is
   performed for the field value.  If the field value passes the
   validation, NGHTTP2_HPACK_VALUE_FLAG_OK is set. */
#define NGHTTP2_HPACK_VALUE_FLAG_VALIDATED 0x01U
/* NGHTTP2_HPACK_VALUE_FLAG_OK is set when the field value passed the
   validation.  If this flag is missing, the validation has failed. */
#define NGHTTP2_HPACK_VALUE_FLAG_OK 0x02U
/* NGHTTP2_HPACK_VALUE_FLAG_SPECIFIC_VALIDATED is set when the field
   specific validation is performed for the field value.  If the field
   value passes the validation, NGHTTP2_HPACK_VALUE_FLAG_SPECIFIC_OK
   is set. */
#define NGHTTP2_HPACK_VALUE_FLAG_SPECIFIC_VALIDATED 0x04U
/* NGHTTP2_HPACK_VALUE_FLAG_SPECIFIC_OK is set when the field value
   passed the field specific validation.  If this flag is missing, the
   validation has failed. */
#define NGHTTP2_HPACK_VALUE_FLAG_SPECIFIC_OK 0x08U
```

这组宏复用 `nghttp2_rcbuf` 的 `flags` 位域缓存校验结果。名称侧：`VALIDATED`（0x01）表示已校验，`OK`（0x02）表示通过，`UPCASE`（0x04）表示校验时发现大写字母；值侧除 `VALIDATED` 与 `OK` 外另有 `SPECIFIC_VALIDATED`（0x04）与 `SPECIFIC_OK`（0x08），用于缓存字段特定校验的结果。静态阅读 `lib/nghttp2_http.c` 的 `check_nonempty_header_name` 可见：仅当 `nghttp2_rcbuf_is_static(name)` 为假时才把结果写回 `name->flags`，静态表中的共享 `rcbuf` 不会被修改；同一名称在动态表或字面量中被重复使用时即可复用缓存结果，避免重复扫描字符表。

### 3. `nghttp2_hd_nv` 与动态表条目结构

原文件 `lib/nghttp2_hd.h` L151-178：
```c
typedef struct {
  /* The buffer containing header field name.  NULL-termination is
     guaranteed. */
  nghttp2_rcbuf *name;
  /* The buffer containing header field value.  NULL-termination is
     guaranteed. */
  nghttp2_rcbuf *value;
  /* nghttp2_token value for name.  It could be -1 if we have no token
     for that header field name. */
  int32_t token;
  /* Bitwise OR of one or more of nghttp2_nv_flag. */
  uint8_t flags;
} nghttp2_hd_nv;

struct nghttp2_hd_entry {
  /* The header field name/value pair */
  nghttp2_hd_nv nv;
  /* This is solely for nghttp2_hd_{deflate,inflate}_get_table_entry
     APIs to keep backward compatibility. */
  nghttp2_nv cnv;
  /* The next entry which shares same bucket in hash table. */
  nghttp2_hd_entry *next;
  /* The sequence number.  We will increment it by one whenever we
     store nghttp2_hd_entry to dynamic header table. */
  uint32_t seq;
  /* The hash value for header name (nv.name). */
  uint32_t hash;
};
```

`nghttp2_hd_nv` 由引用计数字符串 `name`、`value`，整数 `token`（无对应 token 时为 -1）和 `flags` 组成；`name` 与 `value` 均保证以空字符结尾。`nghttp2_hd_entry` 在其上增加 `cnv`（仅供 `nghttp2_hd_*_get_table_entry` 兼容 API 使用）、`next`（同一哈希桶链上的下一个条目）、`seq`（每次存入动态表时按 `next_seq` 递增）与 `hash`（名称的 FNV-1a 哈希）。`seq` 是动态表索引换算的关键：最新条目的 `seq` 最大，对应离静态表最近的索引 62；条目被驱逐后 `seq` 不回收，索引计算依赖 `next_seq - 1 - ent->seq` 的差值。

### 4. 解码状态、索引模式与 `nghttp2_hd_context`

原文件 `lib/nghttp2_hd.h` L203-242：
```c
typedef enum {
  NGHTTP2_HD_STATE_EXPECT_TABLE_SIZE,
  NGHTTP2_HD_STATE_INFLATE_START,
  NGHTTP2_HD_STATE_OPCODE,
  NGHTTP2_HD_STATE_READ_TABLE_SIZE,
  NGHTTP2_HD_STATE_READ_INDEX,
  NGHTTP2_HD_STATE_NEWNAME_CHECK_NAMELEN,
  NGHTTP2_HD_STATE_NEWNAME_READ_NAMELEN,
  NGHTTP2_HD_STATE_NEWNAME_READ_NAMEHUFF,
  NGHTTP2_HD_STATE_NEWNAME_READ_NAME,
  NGHTTP2_HD_STATE_CHECK_VALUELEN,
  NGHTTP2_HD_STATE_READ_VALUELEN,
  NGHTTP2_HD_STATE_READ_VALUEHUFF,
  NGHTTP2_HD_STATE_READ_VALUE
} nghttp2_hd_inflate_state;

typedef enum {
  NGHTTP2_HD_WITH_INDEXING,
  NGHTTP2_HD_WITHOUT_INDEXING,
  NGHTTP2_HD_NEVER_INDEXING
} nghttp2_hd_indexing_mode;

typedef struct {
  /* dynamic header table */
  nghttp2_hd_ringbuf hd_table;
  /* Memory allocator */
  nghttp2_mem *mem;
  /* Abstract buffer size of hd_table as described in the spec. This
     is the sum of length of name/value in hd_table +
     NGHTTP2_HD_ENTRY_OVERHEAD bytes overhead per each entry. */
  size_t hd_table_bufsize;
  /* The effective header table size. */
  size_t hd_table_bufsize_max;
  /* Next sequence number for nghttp2_hd_entry */
  uint32_t next_seq;
  /* If inflate/deflate error occurred, this value is set to 1 and
     further invocation of inflate/deflate will fail with
     NGHTTP2_ERR_HEADER_COMP. */
  uint8_t bad;
} nghttp2_hd_context;
```

`nghttp2_hd_inflate_state` 列出解码器全部状态：`EXPECT_TABLE_SIZE`、`INFLATE_START`、`OPCODE`、`READ_TABLE_SIZE`、`READ_INDEX`、`NEWNAME_CHECK_NAMELEN`、`NEWNAME_READ_NAMELEN`、`NEWNAME_READ_NAMEHUFF`、`NEWNAME_READ_NAME`、`CHECK_VALUELEN`、`READ_VALUELEN`、`READ_VALUEHUFF`、`READ_VALUE`，这是一个可跨多次输入调用续跑的状态机。`nghttp2_hd_indexing_mode` 区分 `WITH_INDEXING`、`WITHOUT_INDEXING` 与 `NEVER_INDEXING` 三种编码策略。`nghttp2_hd_context` 保存动态表环形缓冲、`hd_table_bufsize`（各条目 name+value+32 字节之和）、`hd_table_bufsize_max`（当前生效的上限）、`next_seq` 与 `bad` 粘滞错误标志；注释明确一旦 `bad` 置 1，后续 inflate/deflate 调用都会返回 `NGHTTP2_ERR_HEADER_COMP`。

### 5. 哈希桶表与 `nghttp2_hd_deflater` 结构

原文件 `lib/nghttp2_hd.h` L244-260：
```c
#define HD_MAP_SIZE 128

typedef struct {
  nghttp2_hd_entry *table[HD_MAP_SIZE];
} nghttp2_hd_map;

struct nghttp2_hd_deflater {
  nghttp2_hd_context ctx;
  nghttp2_hd_map map;
  /* The upper limit of the header table size the deflater accepts. */
  size_t deflate_hd_table_bufsize_max;
  /* Minimum header table size notified in the next context update */
  size_t min_hd_table_bufsize_max;
  /* If nonzero, send header table size using encoding context update
     in the next deflate process */
  uint8_t notify_table_size_change;
};
```

`HD_MAP_SIZE` 为 128，`nghttp2_hd_map` 就是一个含 128 个条目指针的桶数组，用于名称查找加速（编码器持有，解码器不建表）。`nghttp2_hd_deflater` 组合了 `ctx`、`map` 与三个编码侧字段：`deflate_hd_table_bufsize_max` 是编码器愿意使用的动态表上限（来自`nghttp2_hd_deflate_new2` 的参数或选项，默认 4096）；`min_hd_table_bufsize_max` 记录下一个报头块开头必须通知的最小表容量，初值 `UINT32_MAX`；`notify_table_size_change` 为 0/1 标志，表示下次编码前是否要先发出动态表尺寸更新。由于编码器可同时受对端 SETTINGS 与本地选项约束，`hd_table_bufsize_max` 取两者较小值，而 `deflate_hd_table_bufsize_max` 保留本地上限。

## 二、动态表、哈希映射、环形缓冲与初始化

### 6. 名称哈希、桶插入/查找/删除

原文件 `lib/nghttp2_hd.c` L542-615：
```c
static uint32_t name_hash(const nghttp2_nv *nv) {
  /* 32 bit FNV-1a: http://isthe.com/chongo/tech/comp/fnv/ */
  uint32_t h = 2166136261u;
  size_t i;

  for (i = 0; i < nv->namelen; ++i) {
    h ^= nv->name[i];
    h += (h << 1) + (h << 4) + (h << 7) + (h << 8) + (h << 24);
  }

  return h;
}

static void hd_map_init(nghttp2_hd_map *map) { *map = (nghttp2_hd_map){0}; }

static void hd_map_insert(nghttp2_hd_map *map, nghttp2_hd_entry *ent) {
  nghttp2_hd_entry **bucket;

  bucket = &map->table[ent->hash & (HD_MAP_SIZE - 1)];

  if (*bucket == NULL) {
    *bucket = ent;
    return;
  }

  /* lower index is linked near the root */
  ent->next = *bucket;
  *bucket = ent;
}

static nghttp2_hd_entry *hd_map_find(nghttp2_hd_map *map, int *exact_match,
                                     const nghttp2_nv *nv, int32_t token,
                                     uint32_t hash, int name_only) {
  nghttp2_hd_entry *p;
  nghttp2_hd_entry *res = NULL;

  *exact_match = 0;

  for (p = map->table[hash & (HD_MAP_SIZE - 1)]; p; p = p->next) {
    if (token != p->nv.token ||
        (token == -1 && (hash != p->hash || !name_eq(&p->nv, nv)))) {
      continue;
    }
    if (!res) {
      res = p;
      if (name_only) {
        break;
      }
    }
    if (value_eq(&p->nv, nv)) {
      res = p;
      *exact_match = 1;
      break;
    }
  }

  return res;
}

static void hd_map_remove(nghttp2_hd_map *map, nghttp2_hd_entry *ent) {
  nghttp2_hd_entry **dst;

  dst = &map->table[ent->hash & (HD_MAP_SIZE - 1)];

  for (; *dst; dst = &(*dst)->next) {
    if (*dst != ent) {
      continue;
    }

    *dst = ent->next;
    ent->next = NULL;
    return;
  }
}
```

`name_hash` 以 32 位 FNV-1a 计算名称哈希（初值 2166136261，逐字节异或后乘以 16777619 的展开写法）。`hd_map_insert` 按 `hash & (HD_MAP_SIZE - 1)` 定位桶，新条目插到链首，注释写明“lower index is linked near the root”，使较新（索引较小）的条目更早被遍历到。`hd_map_find` 遍历桶：若 `token != p->nv.token` 则跳过；当 `token == -1` 时同时要求哈希相等且名称字节相等才继续；首个名字匹配项记为候选（`name_only` 为真时立即返回），若值也相等则置 `exact_match = 1` 并停止。`hd_map_remove` 在链表中摘除指定条目并清空 `next`。这套表只保存名称到条目的映射，精确匹配仍需逐字节比较值。

### 7. 动态表环形缓冲的分配、扩容与进出

原文件 `lib/nghttp2_hd.c` L617-707：
```c
static int hd_ringbuf_init(nghttp2_hd_ringbuf *ringbuf, size_t bufsize,
                           nghttp2_mem *mem) {
  size_t size;
  const size_t max_size = SIZE_MAX / sizeof(nghttp2_hd_entry *);

  if (bufsize > max_size) {
    return NGHTTP2_ERR_NOMEM;
  }

  for (size = 1; size < bufsize; size <<= 1)
    ;

  if (size > max_size) {
    return NGHTTP2_ERR_NOMEM;
  }

  ringbuf->buffer = nghttp2_mem_malloc(mem, sizeof(nghttp2_hd_entry *) * size);
  if (ringbuf->buffer == NULL) {
    return NGHTTP2_ERR_NOMEM;
  }
  ringbuf->mask = size - 1;
  ringbuf->first = 0;
  ringbuf->len = 0;
  return 0;
}

static nghttp2_hd_entry *hd_ringbuf_get(nghttp2_hd_ringbuf *ringbuf,
                                        size_t idx) {
  assert(idx < ringbuf->len);
  return ringbuf->buffer[(ringbuf->first + idx) & ringbuf->mask];
}

static int hd_ringbuf_reserve(nghttp2_hd_ringbuf *ringbuf, size_t bufsize,
                              nghttp2_mem *mem) {
  size_t i;
  size_t size;
  nghttp2_hd_entry **buffer;

  if (ringbuf->mask + 1 >= bufsize) {
    return 0;
  }
  for (size = 1; size < bufsize; size <<= 1)
    ;
  buffer = nghttp2_mem_malloc(mem, sizeof(nghttp2_hd_entry *) * size);
  if (buffer == NULL) {
    return NGHTTP2_ERR_NOMEM;
  }
  for (i = 0; i < ringbuf->len; ++i) {
    buffer[i] = hd_ringbuf_get(ringbuf, i);
  }
  nghttp2_mem_free(mem, ringbuf->buffer);
  ringbuf->buffer = buffer;
  ringbuf->mask = size - 1;
  ringbuf->first = 0;
  return 0;
}

static void hd_ringbuf_free(nghttp2_hd_ringbuf *ringbuf, nghttp2_mem *mem) {
  size_t i;
  if (ringbuf == NULL) {
    return;
  }
  for (i = 0; i < ringbuf->len; ++i) {
    nghttp2_hd_entry *ent = hd_ringbuf_get(ringbuf, i);

    nghttp2_hd_entry_free(ent);
    nghttp2_mem_free(mem, ent);
  }
  nghttp2_mem_free(mem, ringbuf->buffer);
}

static int hd_ringbuf_push_front(nghttp2_hd_ringbuf *ringbuf,
                                 nghttp2_hd_entry *ent, nghttp2_mem *mem) {
  int rv;

  rv = hd_ringbuf_reserve(ringbuf, ringbuf->len + 1, mem);

  if (rv != 0) {
    return rv;
  }

  ringbuf->buffer[--ringbuf->first & ringbuf->mask] = ent;
  ++ringbuf->len;

  return 0;
}

static void hd_ringbuf_pop_back(nghttp2_hd_ringbuf *ringbuf) {
  assert(ringbuf->len > 0);
  --ringbuf->len;
}
```

环形缓冲容量取不小于请求值的 2 的幂，保存 `mask`、`first`（队首物理下标）与 `len`。`hd_ringbuf_get` 以 `(first + idx) & mask` 取第 `idx` 个逻辑元素；`hd_ringbuf_reserve` 在现有容量不足时重新分配并把旧元素按逻辑顺序拷贝到新缓冲首部；`hd_ringbuf_free` 逐项释放条目与底层数组；`hd_ringbuf_push_front` 先扩容，再把 `first` 前移一格写入新条目并令 `len` 加一；`hd_ringbuf_pop_back` 只把 `len` 减一，并不释放条目，释放由调用方完成。逻辑下标 0 对应最新加入的条目，下标增大表示更早的条目，驱逐时总是从尾部（`len - 1`）弹出最旧条目。

### 8. 上下文、编码器与解码器初始化

原文件 `lib/nghttp2_hd.c` L709-794：
```c
static int hd_context_init(nghttp2_hd_context *context, nghttp2_mem *mem) {
  int rv;
  context->mem = mem;
  context->bad = 0;
  context->hd_table_bufsize_max = NGHTTP2_HD_DEFAULT_MAX_BUFFER_SIZE;
  rv = hd_ringbuf_init(
    &context->hd_table,
    context->hd_table_bufsize_max / NGHTTP2_HD_ENTRY_OVERHEAD, mem);
  if (rv != 0) {
    return rv;
  }

  context->hd_table_bufsize = 0;
  context->next_seq = 0;

  return 0;
}

static void hd_context_free(nghttp2_hd_context *context) {
  hd_ringbuf_free(&context->hd_table, context->mem);
}

int nghttp2_hd_deflate_init(nghttp2_hd_deflater *deflater, nghttp2_mem *mem) {
  return nghttp2_hd_deflate_init2(
    deflater, NGHTTP2_HD_DEFAULT_MAX_DEFLATE_BUFFER_SIZE, mem);
}

int nghttp2_hd_deflate_init2(nghttp2_hd_deflater *deflater,
                             size_t max_deflate_dynamic_table_size,
                             nghttp2_mem *mem) {
  int rv;
  rv = hd_context_init(&deflater->ctx, mem);
  if (rv != 0) {
    return rv;
  }

  hd_map_init(&deflater->map);

  if (max_deflate_dynamic_table_size < NGHTTP2_HD_DEFAULT_MAX_BUFFER_SIZE) {
    deflater->notify_table_size_change = 1;
    deflater->ctx.hd_table_bufsize_max = max_deflate_dynamic_table_size;
  } else {
    deflater->notify_table_size_change = 0;
  }

  deflater->deflate_hd_table_bufsize_max = max_deflate_dynamic_table_size;
  deflater->min_hd_table_bufsize_max = UINT32_MAX;

  return 0;
}

int nghttp2_hd_inflate_init(nghttp2_hd_inflater *inflater, nghttp2_mem *mem) {
  int rv;

  rv = hd_context_init(&inflater->ctx, mem);
  if (rv != 0) {
    goto fail;
  }

  inflater->settings_hd_table_bufsize_max = NGHTTP2_HD_DEFAULT_MAX_BUFFER_SIZE;
  inflater->min_hd_table_bufsize_max = UINT32_MAX;

  inflater->nv_name_keep = NULL;
  inflater->nv_value_keep = NULL;

  inflater->opcode = NGHTTP2_HD_OPCODE_NONE;
  inflater->state = NGHTTP2_HD_STATE_INFLATE_START;

  nghttp2_buf_init(&inflater->namebuf);
  nghttp2_buf_init(&inflater->valuebuf);

  inflater->namercbuf = NULL;
  inflater->valuercbuf = NULL;

  inflater->huffman_encoded = 0;
  inflater->index = 0;
  inflater->left = 0;
  inflater->shift = 0;
  inflater->index_required = 0;
  inflater->no_index = 0;

  return 0;

fail:
  return rv;
}
```

`hd_context_init` 把上限设为 4096 字节，并用 `4096 / 32 = 128` 个槽初始化环形缓冲，`hd_table_bufsize`、`next_seq`、`bad` 归零。`nghttp2_hd_deflate_init` 以默认 4096 调用 `nghttp2_hd_deflate_init2`；后者若传入上限小于 4096，就把 `notify_table_size_change` 置 1 并把生效上限降到传入值，否则保持 0，同时记录 `deflate_hd_table_bufsize_max` 与 `min_hd_table_bufsize_max = UINT32_MAX`。`nghttp2_hd_inflate_init` 把 `settings_hd_table_bufsize_max` 设为 4096、状态设为 `INFLATE_START`、opcode 设为 `NONE`，清空名称/值缓冲与暂存引用计数，并把 `huffman_encoded`、`index`、`left`、`shift`、`index_required`、`no_index` 全部清零。`hd_inflate_keep_free` 释放上一次输出后保留的 `nv_name_keep`/`nv_value_keep` 引用，两个 free 函数释放各自上下文。

### 9. 动态表条目的增量写入与驱逐

原文件 `lib/nghttp2_hd.c` L1136-1199：
```c
static int add_hd_table_incremental(nghttp2_hd_context *context,
                                    nghttp2_hd_nv *nv, nghttp2_hd_map *map,
                                    uint32_t hash) {
  int rv;
  nghttp2_hd_entry *new_ent;
  size_t room;
  nghttp2_mem *mem;

  mem = context->mem;
  room = entry_room(nv->name->len, nv->value->len);

  while (context->hd_table_bufsize + room > context->hd_table_bufsize_max &&
         context->hd_table.len > 0) {
    size_t idx = context->hd_table.len - 1;
    nghttp2_hd_entry *ent = hd_ringbuf_get(&context->hd_table, idx);

    context->hd_table_bufsize -=
      entry_room(ent->nv.name->len, ent->nv.value->len);

    DEBUGF("hpack: remove item from header table: %s: %s\n",
           (char *)ent->nv.name->base, (char *)ent->nv.value->base);

    hd_ringbuf_pop_back(&context->hd_table);
    if (map) {
      hd_map_remove(map, ent);
    }

    nghttp2_hd_entry_free(ent);
    nghttp2_mem_free(mem, ent);
  }

  if (room > context->hd_table_bufsize_max) {
    /* The entry taking more than NGHTTP2_HD_MAX_BUFFER_SIZE is
       immediately evicted.  So we don't allocate memory for it. */
    return 0;
  }

  new_ent = nghttp2_mem_malloc(mem, sizeof(nghttp2_hd_entry));
  if (new_ent == NULL) {
    return NGHTTP2_ERR_NOMEM;
  }

  nghttp2_hd_entry_init(new_ent, nv);

  rv = hd_ringbuf_push_front(&context->hd_table, new_ent, mem);

  if (rv != 0) {
    nghttp2_hd_entry_free(new_ent);
    nghttp2_mem_free(mem, new_ent);

    return rv;
  }

  new_ent->seq = context->next_seq++;
  new_ent->hash = hash;

  if (map) {
    hd_map_insert(map, new_ent);
  }

  context->hd_table_bufsize += room;

  return 0;
}
```

`add_hd_table_incremental` 被编码器（带 `map` 与 `hash`）和解码器（`map` 为 NULL、`hash` 为 0）共用。它先按 `entry_room` 计算新条目大小，然后在 `hd_table_bufsize + room > hd_table_bufsize_max` 且表非空时不断弹出尾部最旧条目、扣除对应大小、从哈希桶删除（若提供`map`）并释放；驱逐循环结束后若 `room` 仍大于表上限，函数直接返回 0 而不分配条目——注释解释该条目会立即被驱逐，所以连内存都不申请，这就是编码器把超大字段按索引模式发送时“表中不存在但表示仍合法”的来源。否则分配并初始化条目、`push_front` 入环形缓冲、把 `seq` 设为 `next_seq` 后递增、记录哈希、按需插入哈希桶，并把 `room` 累加到 `hd_table_bufsize`。

## 三、表尺寸更新、索引表示、前缀整数与静态/动态表查找

### 10. 条目开销、前缀整数长度与编码

原文件 `lib/nghttp2_hd.c` L817-869：
```c
static size_t entry_room(size_t namelen, size_t valuelen) {
  return NGHTTP2_HD_ENTRY_OVERHEAD + namelen + valuelen;
}

static void emit_header(nghttp2_hd_nv *nv_out, nghttp2_hd_nv *nv) {
  DEBUGF("inflatehd: header emission: %s: %s\n", nv->name->base,
         nv->value->base);
  /* ent->ref may be 0. This happens if the encoder emits literal
     block larger than header table capacity with indexing. */
  *nv_out = *nv;
}

static size_t count_encoded_length(size_t n, size_t prefix) {
  size_t k = (size_t)((1 << prefix) - 1);
  size_t len = 0;

  if (n < k) {
    return 1;
  }

  n -= k;
  ++len;

  for (; n >= 128; n >>= 7, ++len)
    ;

  return len + 1;
}

static size_t encode_length(uint8_t *buf, size_t n, size_t prefix) {
  size_t k = (size_t)((1 << prefix) - 1);
  uint8_t *begin = buf;

  *buf = (uint8_t)(*buf & ~k);

  if (n < k) {
    *buf = (uint8_t)(*buf | n);
    return 1;
  }

  *buf = (uint8_t)(*buf | k);
  ++buf;

  n -= k;

  for (; n >= 128; n >>= 7) {
    *buf++ = (uint8_t)((1 << 7) | (n & 0x7F));
  }

  *buf++ = (uint8_t)n;

  return (size_t)(buf - begin);
}
```

`entry_room` 返回 `32 + namelen + valuelen`，与 HPACK 动态表条目大小定义一致；`emit_header` 把 `nv` 结构复制到输出参数，注释提到 `ent->ref` 可能为 0（当编码器把大于表容量的字面量块按索引模式发出时），因此只复制结构不增加引用。`count_encoded_length` 按前缀位数 `prefix` 计算整数编码字节数：阈值 `k = (1 << prefix) - 1`，小于 `k` 时占 1 字节；否则首字节写满`k`，剩余值按 7 位一组续写，最后加 1 字节。`encode_length` 保留首字节中前缀位以外的高位（`*buf &= ~k`），再填入前缀值或 `k`，后续字节最高位置 1 表示继续，末字节最高位为 0。5 位前缀用于表尺寸更新，6 位用于带索引名称的增量索引表示，4 位用于不索引/永不索引的带索引名称表示，7 位用于索引表示与字符串长度。

### 11. 表尺寸更新与索引表示输出

原文件 `lib/nghttp2_hd.c` L953-1005：
```c
static int emit_table_size(nghttp2_bufs *bufs, size_t table_size) {
  int rv;
  uint8_t *bufp;
  size_t blocklen;
  uint8_t sb[16];

  DEBUGF("deflatehd: emit table_size=%zu\n", table_size);

  blocklen = count_encoded_length(table_size, 5);

  if (sizeof(sb) < blocklen) {
    return NGHTTP2_ERR_HEADER_COMP;
  }

  bufp = sb;

  *bufp = 0x20U;

  encode_length(bufp, table_size, 5);

  rv = nghttp2_bufs_add(bufs, sb, blocklen);
  if (rv != 0) {
    return rv;
  }

  return 0;
}

static int emit_indexed_block(nghttp2_bufs *bufs, size_t idx) {
  int rv;
  size_t blocklen;
  uint8_t sb[16];
  uint8_t *bufp;

  blocklen = count_encoded_length(idx + 1, 7);

  DEBUGF("deflatehd: emit indexed index=%zu, %zu bytes\n", idx, blocklen);

  if (sizeof(sb) < blocklen) {
    return NGHTTP2_ERR_HEADER_COMP;
  }

  bufp = sb;
  *bufp = 0x80U;
  encode_length(bufp, idx + 1, 7);

  rv = nghttp2_bufs_add(bufs, sb, blocklen);
  if (rv != 0) {
    return rv;
  }

  return 0;
}
```

`emit_table_size` 以 `0x20`（001xxxxx）为首字节模板、5 位前缀编码新表容量：先用 `count_encoded_length(table_size, 5)` 计算长度，栈上 16 字节缓冲不足时返回 `HEADER_COMP`，调用 `encode_length` 写入后追加到输出缓冲链。`emit_indexed_block` 以 `0x80`（1xxxxxxx）为首字节、7 位前缀编码 `idx + 1`：因为库内部使用 0 基索引，而 HPACK 线格式索引从 1 开始且 0 为非法值，所以处处加一；两处都通过 `nghttp2_bufs_add` 追加并透传其错误。静态表 61 条与动态表条目共用同一索引空间，静态表占 1～61，动态表从 62 开始。

### 12. 字符串输出与 Huffman 选择

原文件 `lib/nghttp2_hd.c` L1007-1066：
```c
static int emit_string(nghttp2_bufs *bufs, const uint8_t *str, size_t len) {
  int rv;
  uint8_t sb[16];
  uint8_t *bufp;
  size_t blocklen;
  size_t enclen;
  int huffman = 0;

  enclen = nghttp2_hd_huff_encode_count(str, len);

  if (enclen < len) {
    huffman = 1;
  } else {
    enclen = len;
  }

  blocklen = count_encoded_length(enclen, 7);

  DEBUGF("deflatehd: emit string str=%.*s, length=%zu, huffman=%d, "
         "encoded_length=%zu\n",
         (int)len, (const char *)str, len, huffman, enclen);

  if (sizeof(sb) < blocklen) {
    return NGHTTP2_ERR_HEADER_COMP;
  }

  bufp = sb;
  *bufp = huffman ? 1 << 7 : 0;
  encode_length(bufp, enclen, 7);

  rv = nghttp2_bufs_add(bufs, sb, blocklen);
  if (rv != 0) {
    return rv;
  }

  if (huffman) {
    rv = nghttp2_hd_huff_encode(bufs, str, len);
  } else {
    assert(enclen == len);
    rv = nghttp2_bufs_add(bufs, str, len);
  }

  return rv;
}

static uint8_t pack_first_byte(int indexing_mode) {
  switch (indexing_mode) {
  case NGHTTP2_HD_WITH_INDEXING:
    return 0x40U;
  case NGHTTP2_HD_WITHOUT_INDEXING:
    return 0;
  case NGHTTP2_HD_NEVER_INDEXING:
    return 0x10U;
  default:
    assert(0);
  }
  /* This is required to compile with android NDK r10d +
     --enable-werror */
  return 0;
}
```

`emit_string` 先调用 `nghttp2_hd_huff_encode_count(str, len)` 计算 Huffman 编码后的字节数，只有当它严格小于原始长度时才使用 Huffman，否则回退为原样字节；随后用 7 位前缀编码最终长度，首字节的最高位在 Huffman 模式下置 1（`1 << 7`），再由 `encode_length` 填入前缀长度并追加，从而保证长度字段的最高位不被覆盖。数据部分按选择调用 `nghttp2_hd_huff_encode` 或直接追加原始字节。这意味着对短字符串或高熵值（Huffman 后不更短）nghttp2 会发送字面字节，静态阅读时不能假定线上字符串一定是 Huffman 编码。`pack_first_byte` 把三种索引模式映射为 `0x40`（增量索引）、`0x00`（不索引）与 `0x10`（永不索引）。

### 13. 带索引名称与带新名称的字面量表示

原文件 `lib/nghttp2_hd.c` L1068-1134：
```c
static int emit_indname_block(nghttp2_bufs *bufs, size_t idx,
                              const nghttp2_nv *nv, int indexing_mode) {
  int rv;
  uint8_t *bufp;
  size_t blocklen;
  uint8_t sb[16];
  size_t prefixlen;

  if (indexing_mode == NGHTTP2_HD_WITH_INDEXING) {
    prefixlen = 6;
  } else {
    prefixlen = 4;
  }

  DEBUGF("deflatehd: emit indname index=%zu, valuelen=%zu, indexing_mode=%d\n",
         idx, nv->valuelen, indexing_mode);

  blocklen = count_encoded_length(idx + 1, prefixlen);

  if (sizeof(sb) < blocklen) {
    return NGHTTP2_ERR_HEADER_COMP;
  }

  bufp = sb;

  *bufp = pack_first_byte(indexing_mode);

  encode_length(bufp, idx + 1, prefixlen);

  rv = nghttp2_bufs_add(bufs, sb, blocklen);
  if (rv != 0) {
    return rv;
  }

  rv = emit_string(bufs, nv->value, nv->valuelen);
  if (rv != 0) {
    return rv;
  }

  return 0;
}

static int emit_newname_block(nghttp2_bufs *bufs, const nghttp2_nv *nv,
                              int indexing_mode) {
  int rv;

  DEBUGF(
    "deflatehd: emit newname namelen=%zu, valuelen=%zu, indexing_mode=%d\n",
    nv->namelen, nv->valuelen, indexing_mode);

  rv = nghttp2_bufs_addb(bufs, pack_first_byte(indexing_mode));
  if (rv != 0) {
    return rv;
  }

  rv = emit_string(bufs, nv->name, nv->namelen);
  if (rv != 0) {
    return rv;
  }

  rv = emit_string(bufs, nv->value, nv->valuelen);
  if (rv != 0) {
    return rv;
  }

  return 0;
}
```

`emit_indname_block` 处理“名称取自索引、值作为字符串”的字面量表示：`WITH_INDEXING` 时前缀为 6 位（首字节 0x40 模板），其余模式前缀为 4 位（首字节 0x00 或 0x10 模板）；先按前缀编码 `idx + 1`，再调用 `emit_string` 写入值。`emit_newname_block` 处理名称与值都是字面量的表示：先写 `pack_first_byte(indexing_mode)`，再依次 `emit_string` 名称与值。三种索引模式的区分是判读压缩侧行为的核心：`authorization`、短于 20 字节的 `cookie` 以及带 `NGHTTP2_NV_FLAG_NO_INDEX` 的字段走 `NEVER_INDEXING`（0x10 前缀），避免敏感值被动态表索引；不索引模式（0x00）则只编码不写入表。

### 14. 静态表与动态表查找

原文件 `lib/nghttp2_hd.c` L1207-1256：
```c
static search_result search_static_table(const nghttp2_nv *nv, int32_t token,
                                         int name_only) {
  search_result res = {token, 0};
  int i;
  const nghttp2_hd_static_entry *ent;

  if (name_only) {
    return res;
  }

  for (i = token;
       i <= NGHTTP2_TOKEN_WWW_AUTHENTICATE && static_table[i].token == token;
       ++i) {
    ent = &static_table[i];
    if (ent->value.len == nv->valuelen &&
        memcmp(ent->value.base, nv->value, nv->valuelen) == 0) {
      res.index = i;
      res.name_value_match = 1;
      return res;
    }
  }
  return res;
}

static search_result search_hd_table(nghttp2_hd_context *context,
                                     const nghttp2_nv *nv, int32_t token,
                                     int indexing_mode, nghttp2_hd_map *map,
                                     uint32_t hash) {
  search_result res = {-1, 0};
  const nghttp2_hd_entry *ent;
  int exact_match;
  int name_only = indexing_mode == NGHTTP2_HD_NEVER_INDEXING;

  exact_match = 0;
  ent = hd_map_find(map, &exact_match, nv, token, hash, name_only);

  if (!exact_match && token >= 0 && token <= NGHTTP2_TOKEN_WWW_AUTHENTICATE) {
    return search_static_table(nv, token, name_only);
  }

  if (ent == NULL) {
    return res;
  }

  res.index = (nghttp2_ssize)(context->next_seq - 1 - ent->seq +
                              NGHTTP2_STATIC_TABLE_LENGTH);
  res.name_value_match = exact_match;

  return res;
}
```

`search_static_table` 在 `name_only` 为真时直接返回 `{token, 0}`——因为对静态表而言 `token` 数值与条目索引相同（如 `:authority` 为 0、`:method` 为 1 等），表示名称匹配；否则从 `token` 起向后扫描所有同名条目并逐一比较值，命中时返回该索引并置 `name_value_match = 1`。`search_hd_table` 先设置 `name_only = (indexing_mode == NEVER_INDEXING)`，调用 `hd_map_find` 查动态表；若没有精确匹配且 `token` 落在静态表 token 范围内，就直接返回静态表查找结果（不回落动态表的名字匹配），否则用 `ent` 计算动态表索引 `next_seq - 1 - ent->seq + NGHTTP2_STATIC_TABLE_LENGTH`（61），并带上精确匹配标志。静态表优先于动态表名字匹配的顺序直接影响索引选择。

### 15. 动态表驱逐与编码器表容量调整

原文件 `lib/nghttp2_hd.c` L1258-1294：
```c
static void hd_context_shrink_table_size(nghttp2_hd_context *context,
                                         nghttp2_hd_map *map) {
  nghttp2_mem *mem;

  mem = context->mem;

  while (context->hd_table_bufsize > context->hd_table_bufsize_max &&
         context->hd_table.len > 0) {
    size_t idx = context->hd_table.len - 1;
    nghttp2_hd_entry *ent = hd_ringbuf_get(&context->hd_table, idx);
    context->hd_table_bufsize -=
      entry_room(ent->nv.name->len, ent->nv.value->len);
    hd_ringbuf_pop_back(&context->hd_table);
    if (map) {
      hd_map_remove(map, ent);
    }

    nghttp2_hd_entry_free(ent);
    nghttp2_mem_free(mem, ent);
  }
}

int nghttp2_hd_deflate_change_table_size(
  nghttp2_hd_deflater *deflater, size_t settings_max_dynamic_table_size) {
  size_t next_bufsize = nghttp2_min_size(
    settings_max_dynamic_table_size, deflater->deflate_hd_table_bufsize_max);

  deflater->ctx.hd_table_bufsize_max = next_bufsize;

  deflater->min_hd_table_bufsize_max =
    nghttp2_min_size(deflater->min_hd_table_bufsize_max, next_bufsize);

  deflater->notify_table_size_change = 1;

  hd_context_shrink_table_size(&deflater->ctx, &deflater->map);
  return 0;
}
```

`hd_context_shrink_table_size` 在 `hd_table_bufsize > hd_table_bufsize_max` 且表非空时循环从尾部弹出最旧条目，扣除该条目的 `entry_room`，若传入 `map` 则从哈希桶删除，再释放条目与结构。`nghttp2_hd_deflate_change_table_size` 计算 `next_bufsize = min(settings_max_dynamic_table_size, deflate_hd_table_bufsize_max)`：对端通告再大的表容量，编码器也不会超过创建时确定的上限；随后写入 `ctx.hd_table_bufsize_max`，用 `min` 更新 `min_hd_table_bufsize_max`（保留两次编码之间出现的最小值），把 `notify_table_size_change` 置 1 并立即按新上限驱逐。因为通知标志非零，下一次编码时会先输出表尺寸更新，若有多个最小值与最终值则可能先发最小值再发最终值。

### 16. 索引合法性、最大索引与条目获取

原文件 `lib/nghttp2_hd.c` L1329-1350：
```c
#define INDEX_RANGE_VALID(context, idx)                                        \
  ((idx) < (context)->hd_table.len + NGHTTP2_STATIC_TABLE_LENGTH)

static size_t get_max_index(nghttp2_hd_context *context) {
  return context->hd_table.len + NGHTTP2_STATIC_TABLE_LENGTH;
}

nghttp2_hd_nv nghttp2_hd_table_get(nghttp2_hd_context *context, size_t idx) {
  assert(INDEX_RANGE_VALID(context, idx));
  if (idx >= NGHTTP2_STATIC_TABLE_LENGTH) {
    return hd_ringbuf_get(&context->hd_table, idx - NGHTTP2_STATIC_TABLE_LENGTH)
      ->nv;
  } else {
    const nghttp2_hd_static_entry *ent = &static_table[idx];
    return (nghttp2_hd_nv){
      .name = (nghttp2_rcbuf *)&ent->name,
      .value = (nghttp2_rcbuf *)&ent->value,
      .token = ent->token,
      .flags = NGHTTP2_NV_FLAG_NONE,
    };
  }
}
```

`INDEX_RANGE_VALID` 检查 0 基索引是否小于 `hd_table.len + 61`；`get_max_index` 返回同一数值，作为解码器读取索引表示时的上限（由 `hd_inflate_read_len` 的 `maxlen` 使用）。`nghttp2_hd_table_get` 在断言合法后按索引取值：大于等于 61 时从环形缓冲取 `idx - 61` 位置的动态条目并返回其 `nv`；小于 61 时从静态表数组取对应条目，把内嵌的 `name`/`value` 强转为 `rcbuf` 指针，token 与索引对应，flags 置为 `NGHTTP2_NV_FLAG_NONE`。`nghttp2_hd_table_get2` 是返回 `nghttp2_nv` 指针的兼容接口。静态表条目地址固定，所以返回的 `rcbuf` 不需要增减引用。

### 17. 索引策略 `hd_deflate_decide_indexing`

原文件 `lib/nghttp2_hd.c` L1364-1377：
```c
static int hd_deflate_decide_indexing(nghttp2_hd_deflater *deflater,
                                      const nghttp2_nv *nv, int32_t token) {
  if (token == NGHTTP2_TOKEN__PATH || token == NGHTTP2_TOKEN_AGE ||
      token == NGHTTP2_TOKEN_CONTENT_LENGTH || token == NGHTTP2_TOKEN_ETAG ||
      token == NGHTTP2_TOKEN_IF_MODIFIED_SINCE ||
      token == NGHTTP2_TOKEN_IF_NONE_MATCH || token == NGHTTP2_TOKEN_LOCATION ||
      token == NGHTTP2_TOKEN_SET_COOKIE ||
      entry_room(nv->namelen, nv->valuelen) >
        deflater->ctx.hd_table_bufsize_max * 3 / 4) {
    return NGHTTP2_HD_WITHOUT_INDEXING;
  }

  return NGHTTP2_HD_WITH_INDEXING;
}
```

该函数决定普通字段是否进入动态表：若 token 属于 `:path`、`age`、`content-length`、`etag`、`if-modified-since`、`if-none-match`、`location`、`set-cookie` 之一，或者单条条目占用 `entry_room` 超过当前编码表上限的 3/4，就返回 `WITHOUT_INDEXING`；其余字段返回 `WITH_INDEXING`。这是一组硬编码的启发式规则：前一类字段通常取值多变或含个性化数据，索引收益低或安全敏感；超过 3/4 上限的条目会挤掉大量已有条目，也不值得索引。静态阅读可见它不影响静态表精确匹配与字面量名称索引，只影响是否把新条目`add_hd_table_incremental` 写入动态表。

## 四、条目编码、批量编码与输出上界

### 18. 单字段编码 `deflate_nv`

原文件 `lib/nghttp2_hd.c` L1379-1473：
```c
static int deflate_nv(nghttp2_hd_deflater *deflater, nghttp2_bufs *bufs,
                      const nghttp2_nv *nv) {
  int rv;
  search_result res;
  nghttp2_ssize idx;
  int indexing_mode;
  int32_t token;
  nghttp2_mem *mem;
  uint32_t hash = 0;

  DEBUGF("deflatehd: deflating %.*s: %.*s\n", (int)nv->namelen, nv->name,
         (int)nv->valuelen, nv->value);

  mem = deflater->ctx.mem;

  token = lookup_token(nv->name, nv->namelen);
  if (token == -1) {
    hash = name_hash(nv);
  } else if (token <= NGHTTP2_TOKEN_WWW_AUTHENTICATE) {
    hash = static_table[token].hash;
  }

  /* Don't index authorization header field since it may contain low
     entropy secret data (e.g., id/password).  Also cookie header
     field with less than 20 bytes value is also never indexed.  This
     is the same criteria used in Firefox codebase. */
  indexing_mode = token == NGHTTP2_TOKEN_AUTHORIZATION ||
                      (token == NGHTTP2_TOKEN_COOKIE && nv->valuelen < 20) ||
                      (nv->flags & NGHTTP2_NV_FLAG_NO_INDEX)
                    ? NGHTTP2_HD_NEVER_INDEXING
                    : hd_deflate_decide_indexing(deflater, nv, token);

  res = search_hd_table(&deflater->ctx, nv, token, indexing_mode,
                        &deflater->map, hash);

  idx = res.index;

  if (res.name_value_match) {
    DEBUGF("deflatehd: name/value match index=%td\n", idx);

    rv = emit_indexed_block(bufs, (size_t)idx);
    if (rv != 0) {
      return rv;
    }

    return 0;
  }

  if (res.index != -1) {
    DEBUGF("deflatehd: name match index=%td\n", res.index);
  }

  if (indexing_mode == NGHTTP2_HD_WITH_INDEXING) {
    nghttp2_hd_nv hd_nv;

    if (idx != -1) {
      hd_nv.name = nghttp2_hd_table_get(&deflater->ctx, (size_t)idx).name;
      nghttp2_rcbuf_incref(hd_nv.name);
    } else {
      rv = nghttp2_rcbuf_new2(&hd_nv.name, nv->name, nv->namelen, mem);
      if (rv != 0) {
        return rv;
      }
    }

    rv = nghttp2_rcbuf_new2(&hd_nv.value, nv->value, nv->valuelen, mem);

    if (rv != 0) {
      nghttp2_rcbuf_decref(hd_nv.name);
      return rv;
    }

    hd_nv.token = token;
    hd_nv.flags = NGHTTP2_NV_FLAG_NONE;

    rv = add_hd_table_incremental(&deflater->ctx, &hd_nv, &deflater->map, hash);

    nghttp2_rcbuf_decref(hd_nv.value);
    nghttp2_rcbuf_decref(hd_nv.name);

    if (rv != 0) {
      return NGHTTP2_ERR_HEADER_COMP;
    }
  }
  if (idx == -1) {
    rv = emit_newname_block(bufs, nv, indexing_mode);
  } else {
    rv = emit_indname_block(bufs, (size_t)idx, nv, indexing_mode);
  }
  if (rv != 0) {
    return rv;
  }

  return 0;
}
```

`deflate_nv` 先调用 `lookup_token` 查名称 token，无 token 时计算 FNV-1a 哈希，有静态表 token 时复用静态表记录的哈希。索引模式判定分两层：`authorization`、值长度小于 20 的 `cookie` 以及带 `NGHTTP2_NV_FLAG_NO_INDEX` 的字段强制 `NEVER_INDEXING`，其余交给 `hd_deflate_decide_indexing`。随后 `search_hd_table` 查找名称或名称+值匹配：若名称与值都精确匹配，直接 `emit_indexed_block` 输出索引表示并返回，不写动态表。否则若模式为 `WITH_INDEXING`，先构造 `hd_nv`（名称可复用表中条目并增加引用计数，否则新建 `rcbuf`，值总新建 `rcbuf`），调用 `add_hd_table_incremental` 写入动态表再减少临时引用，失败返回 `HEADER_COMP`；最后按是否存在名称匹配索引选择 `emit_newname_block` 或 `emit_indname_block`。先入表再输出保证解码端按相同顺序重建动态表。

### 19. 批量编码入口 `nghttp2_hd_deflate_hd_bufs`

原文件 `lib/nghttp2_hd.c` L1475-1523：
```c
int nghttp2_hd_deflate_hd_bufs(nghttp2_hd_deflater *deflater,
                               nghttp2_bufs *bufs, const nghttp2_nv *nv,
                               size_t nvlen) {
  size_t i;
  int rv = 0;

  if (deflater->ctx.bad) {
    return NGHTTP2_ERR_HEADER_COMP;
  }

  if (deflater->notify_table_size_change) {
    size_t min_hd_table_bufsize_max;

    min_hd_table_bufsize_max = deflater->min_hd_table_bufsize_max;

    deflater->notify_table_size_change = 0;
    deflater->min_hd_table_bufsize_max = UINT32_MAX;

    if (deflater->ctx.hd_table_bufsize_max > min_hd_table_bufsize_max) {
      rv = emit_table_size(bufs, min_hd_table_bufsize_max);

      if (rv != 0) {
        goto fail;
      }
    }

    rv = emit_table_size(bufs, deflater->ctx.hd_table_bufsize_max);

    if (rv != 0) {
      goto fail;
    }
  }

  for (i = 0; i < nvlen; ++i) {
    rv = deflate_nv(deflater, bufs, &nv[i]);
    if (rv != 0) {
      goto fail;
    }
  }

  DEBUGF("deflatehd: all input name/value pairs were deflated\n");

  return 0;
fail:
  DEBUGF("deflatehd: error return %d\n", rv);

  deflater->ctx.bad = 1;
  return rv;
}
```

函数开头检查 `deflater->ctx.bad`，已经出错则直接返回 `NGHTTP2_ERR_HEADER_COMP`，错误粘滞是设计约束。若 `notify_table_size_change` 为真，则在本次块首清除标志、把 `min_hd_table_bufsize_max` 重置为 `UINT32_MAX`，并在当前生效上限大于记录的最小值时先输出最小值（`emit_table_size`），再输出当前生效上限；因此当两次编码之间表容量先降后升时，块首会出现两条表尺寸更新。之后逐项调用 `deflate_nv`；任一失败跳到 `fail`，置 `deflater->ctx.bad = 1` 并返回错误码。该函数直接向 `nghttp2_bufs` 缓冲链写出，由帧层按帧缓冲块大小决定是否产生 CONTINUATION。

### 20. 输出上界 `nghttp2_hd_deflate_bound`

原文件 `lib/nghttp2_hd.c` L1602-1627：
```c
size_t nghttp2_hd_deflate_bound(nghttp2_hd_deflater *deflater,
                                const nghttp2_nv *nva, size_t nvlen) {
  size_t n = 0;
  size_t i;
  (void)deflater;

  /* Possible Maximum Header Table Size Change.  Encoding (1u << 31) -
     1 using 4 bit prefix requires 6 bytes.  We may emit this at most
     twice. */
  n += 12;

  /* Use Literal Header Field without indexing - New Name, since it is
     most space consuming format.  Also we choose the less one between
     non-huffman and huffman, so using literal byte count is
     sufficient for upper bound.

     Encoding (1u << 31) - 1 using 7 bit prefix requires 6 bytes.  We
     need 2 of this for |nvlen| header fields. */
  n += 6 * 2 * nvlen;

  for (i = 0; i < nvlen; ++i) {
    n += nva[i].namelen + nva[i].valuelen;
  }

  return n;
}
```

该函数不依赖 `deflater` 当前状态，给出最坏情况上界：固定加 12 字节，注释说明可能发出两次表尺寸更新（最大 2^31-1、4 位前缀，各 6 字节）；每个字段加 `6 * 2` 字节，因为名称与值的长度字段按最坏 7 位前缀各占 6 字节；再加上所有名称与值的原始长度之和，因为只有在 Huffman 更短时才会用 Huffman，否则原样写入，所以原始长度就是编码内容的上界。三部分相加即为函数返回值。调用方按此值分配输出缓冲即可避免`nghttp2_hd_deflate_hd2` 因空间不足失败；由于 `deflate_hd2` 失败会置 `bad` 粘滞，正确使用该上界是保持编码器可用的前提。静态阅读只核对公式，未构造字段验证数值。

## 静态观察与未执行声明

本组节选展示了 nghttp2 HPACK 编码器的主要机制：动态表以环形缓冲保存、最新条目位于逻辑下标 0 并由 `seq` 换算 HPACK 索引；条目大小按 `32 + name + value` 计算，超限时从尾部驱逐；编码器表容量同时受对端 SETTINGS 与创建时上限约束，下降或变更通过 `notify_table_size_change` 在下一个报头块开头输出一条或两条表尺寸更新；查找时先做名称哈希桶匹配并在无精确匹配时回退静态表；索引策略区分增量索引（0x40）、不索引（0x00）与永不索引（0x10），`authorization`、短 `cookie` 与 `NO_INDEX` 字段强制永不索引；字符串仅在 Huffman 严格更短时使用 Huffman；任何编码失败都会把 `ctx.bad` 置 1 使后续调用持续失败，因此需按 `nghttp2_hd_deflate_bound` 分配缓冲。以上全部为固定提交源码的静态阅读结论，未安装、未编译、未启动或执行 nghttp2，未运行任何 HPACK 编码或测试，结论未执行、未实测。
