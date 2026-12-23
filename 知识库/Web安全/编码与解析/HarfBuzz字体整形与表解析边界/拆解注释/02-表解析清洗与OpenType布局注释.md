# 拆解注释 02：表解析、清洗与 OpenType 布局

本篇围绕 HarfBuzz 标签 `15.2.0`（annotated tag 对象 `c2bc661cece7bfa8196d0e6e82902379e3ce321f`，解引用提交 `ed51d202cfd0c29372d3ee056eb0dc715688a410`，提交日期 2026-11-19）的清洗器 `src/hb-sanitize.hh`、OpenType 基础类型 `src/hb-open-type.hh`、容器解析 `src/hb-open-file.hh`、字符映射 `src/hb-ot-cmap-table.hh`、布局公共结构 `src/hb-ot-layout-common.hh`、GSUB/GPOS 应用上下文与加速器 `src/hb-ot-layout-gsubgpos.hh`、`src/OT/Layout/GSUB/GSUB.hh`、`src/OT/Layout/GPOS/GPOS.hh`、字形轮廓 `src/OT/glyf/glyf.hh`、度量 `src/hb-ot-hmtx-table.hh`、字距 `src/hb-ot-kern-table.hh`、数学表 `src/hb-ot-math-table.hh`、布局入口 `src/hb-ot-layout.cc`、GSUB/GPOS 递归分派包装与名字表包装，节选 26 处上游源码并逐段说明。所有路径相对归档目录 `上游原文/harfbuzz-15.2.0/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 HarfBuzz、Meson、CMake、编译器、FreeType、Graphite2、ICU、GLib、Cairo 或任何依赖，未运行任何整形、子集化、测试或模糊命令，结论未执行、未实测。

## 一、清洗预算、偏移解引用与数组尺寸

### 1. 清洗操作预算与子表计数上限

原文件 `src/hb-sanitize.hh` L106-117：
```
#ifndef HB_SANITIZE_MAX_OPS_FACTOR
#define HB_SANITIZE_MAX_OPS_FACTOR 64
#endif
#ifndef HB_SANITIZE_MAX_OPS_MIN
#define HB_SANITIZE_MAX_OPS_MIN 16384
#endif
#ifndef HB_SANITIZE_MAX_OPS_MAX
#define HB_SANITIZE_MAX_OPS_MAX 0x3FFFFFFF
#endif
#ifndef HB_SANITIZE_MAX_SUBTABLES
#define HB_SANITIZE_MAX_SUBTABLES 0x4000
#endif
```

清洗器定义 `HB_SANITIZE_MAX_OPS_FACTOR` 为 64、最小值 `HB_SANITIZE_MAX_OPS_MIN` 为 16384、最大值 `0x3FFFFFFF`，并设子表数量上限 `HB_SANITIZE_MAX_SUBTABLES` 为 `0x4000`（16384）。这些宏在编译期可被覆盖，默认策略是把单次清洗的工作预算与输入表长度线性挂钩并设最低额度，避免极小表耗尽预算或超大表获得无界额度；子表总数限制则防止以极小记录描述海量子表造成遍历成本爆炸。

### 2. 清洗开始：重置对象与按表长生成操作预算

原文件 `src/hb-sanitize.hh` L221-243：
```
  void start_processing (const char *start_ = nullptr, const char *end_ = nullptr)
  {
    if (start_)
    {
      this->start = start_;
      this->end = end_;
    }
    reset_object ();
    unsigned m;
    if (unlikely (hb_unsigned_mul_overflows (this->end - this->start, HB_SANITIZE_MAX_OPS_FACTOR, &m)))
      this->max_ops = HB_SANITIZE_MAX_OPS_MAX;
    else
      this->max_ops = hb_clamp (m,
				(unsigned) HB_SANITIZE_MAX_OPS_MIN,
				(unsigned) HB_SANITIZE_MAX_OPS_MAX);
    this->debug_depth = 0;
    this->recursion_depth = 0;

    DEBUG_MSG_LEVEL (SANITIZE, start, 0, +1,
		     "start [%p..%p] (%lu bytes)",
		     this->start, this->end,
		     (unsigned long) (this->end - this->start));
  }
```

`start_processing()` 在提供起止指针时更新清洗范围，随后 `reset_object()` 归零当前对象状态；接着以 `end - start` 乘以 64 计算预算，若乘法溢出直接把 `max_ops` 设为最大值，否则夹在最小值 16384 与最大值 0x3FFFFFFF 之间；同时把调试深度与递归深度置零并输出调试日志。这解释了为什么同一个清洗上下文既可清洗整字体 blob，也可清洗单张表或子 blob：预算总是按本次 `start..end` 的字节数重算。

### 3. 操作扣减与范围检查的防下溢实现

原文件 `src/hb-sanitize.hh` L257-288：
```
  bool check_ops(unsigned count)
  {
    /* Avoid underflow */
    if (unlikely (this->max_ops < 0 || count >= (unsigned) this->max_ops))
    {
      this->max_ops = -1;
      return false;
    }
    this->max_ops -= (int) count;
    return true;
  }

#ifndef HB_OPTIMIZE_SIZE
  HB_ALWAYS_INLINE
#endif
  bool check_range (const void *base,
		    unsigned int len) const
  {
    const char *p = (const char *) base;
    bool ok = (uintptr_t) (p - this->start) <= this->length &&
	      (unsigned int) (this->end - p) >= len &&
	      ((this->max_ops -= len) > 0);

    DEBUG_MSG_LEVEL (SANITIZE, p, this->debug_depth+1, 0,
		     "check_range [%p..%p]"
		     " (%u bytes) in [%p..%p] -> %s",
		     p, p + len, len,
		     this->start, this->end,
		     ok ? "OK" : "OUT-OF-RANGE");

    return likely (ok);
  }
```

`check_ops(count)` 在 `max_ops < 0` 或 `count >= max_ops` 时把 `max_ops` 置为 -1 并返回 false，否则扣减 `count`；用 `>=` 与先判负避免有符号下溢。`check_range(base, len)` 先确认 `base` 指针相对起点的无符号距离不超过范围总长，再确认从 `base` 到终点至少容纳 `len` 字节，并在同一表达式中从 `max_ops` 扣减 `len` 且要求仍大于 0；调试输出只有在开启清洗跟踪时打印。所有表结构、数组与偏移目标最终都落到这两类检查上，因此预算耗尽与越界访问都会被统一拒绝。

### 4. 整 Blob 清洗结果：通过则冻结，失败则返回空 Blob

原文件 `src/hb-sanitize.hh` L400-434：
```
  template <typename Type>
  hb_blob_t *sanitize_blob (hb_blob_t *blob)
  {
    bool sane;

    init (blob);

    DEBUG_MSG_FUNC (SANITIZE, start, "start");

    start_processing ();

    if (unlikely (!start))
    {
      end_processing ();
      return blob;
    }

    Type *t = reinterpret_cast<Type *> (const_cast<char *> (start));

    sane = t->sanitize (this);

    end_processing ();

    DEBUG_MSG_FUNC (SANITIZE, start, sane ? "PASSED" : "FAILED");
    if (sane)
    {
      hb_blob_make_immutable (blob);
      return blob;
    }
    else
    {
      hb_blob_destroy (blob);
      return hb_blob_get_empty ();
    }
  }
```

`sanitize_blob<Type>(blob)` 先 `init(blob)` 并 `start_processing()`；若数据起点为空则直接结束并返回原 blob；否则把起点重解释为 `Type *` 并调用 `t->sanitize(this)`。清洗结束后若通过，调用 `hb_blob_make_immutable(blob)` 冻结共享字节并返回；失败则销毁传入引用并返回空 blob 单例。由此可知清洗失败不会把“部分合法”的数据交给后续调用方，而清洗成功会永久把该 blob 标为不可变，除非先复制出可写副本。

### 5. 偏移字段的浅清洗与回绕检查

原文件 `src/hb-open-type.hh` L522-543：
```
  bool sanitize_shallow (hb_sanitize_context_t *c, const BaseType *base) const
  {
    TRACE_SANITIZE (this);
    if (unlikely (!c->check_struct (this))) return_trace (false);
    hb_barrier ();
    //if (unlikely (this->is_null ())) return_trace (true);
    if (unlikely ((const char *) base + (unsigned) *this < (const char *) base)) return_trace (false);
    return_trace (true);
  }

  template <typename ...Ts>
#ifndef HB_OPTIMIZE_SIZE
  HB_ALWAYS_INLINE
#endif
  bool sanitize (hb_sanitize_context_t *c, const BaseType *base, Ts&&... ds) const
  {
    TRACE_SANITIZE (this);
    return_trace (sanitize_shallow (c, base) &&
		  hb_barrier () &&
		  (this->is_null () ||
		   c->dispatch (StructAtOffset<Type> (base, *this), std::forward<Ts> (ds)...)));
  }
```

`OffsetTo::sanitize_shallow()` 先用 `check_struct(this)` 验证偏移字段本身在缓冲区内，插入 `hb_barrier()` 防止编译器重排读取，再检查 `(const char *) base + (unsigned) *this < (const char *) base` 以捕获 64 位或 32 位地址空间中的加法回绕。完整 `sanitize()` 在浅检查通过后，若偏移为空（0）则接受，否则用 `c->dispatch(StructAtOffset<Type>(base, *this), ...)` 递归清洗目标结构。偏移解引用因此同时受字段可读、地址不回绕与目标结构清洗三层保护。

### 6. 无尺寸数组的饱和乘法尺寸

原文件 `src/hb-open-type.hh` L562-580：
```
template <typename Type>
struct UnsizedArrayOf
{
  typedef Type item_t;
  static constexpr unsigned item_size = hb_static_size (Type);

  HB_DELETE_CREATE_COPY_ASSIGN (UnsizedArrayOf);

  const Type& operator [] (unsigned int i) const
  {
    return arrayZ[i];
  }
  Type& operator [] (unsigned int i)
  {
    return arrayZ[i];
  }

  static size_t get_size (unsigned int len)
  { return hb_unsigned_mul_saturate (len, Type::static_size); }
```

`UnsizedArrayOf<Type>` 的 `get_size(len)` 用 `hb_unsigned_mul_saturate(len, Type::static_size)` 计算数组字节数，乘法溢出时饱和而不是回绕；`operator[]` 直接按索引返回数组元素，本身不做边界检查，边界由上层 `check_array`/`check_range` 在清洗或应用前完成。该类型通常嵌在变长表中，其 `len` 来自表字段或调用上下文，因此尺寸计算必须饱和，否则后续 `sanitize` 的范围检查可能基于回绕的小值通过。

## 二、sfnt/TTC 容器解析与目录遍历

### 7. 表目录枚举与小字体排序容忍

原文件 `src/hb-open-file.hh` L80-111：
```
typedef struct OpenTypeOffsetTable
{
  friend struct OpenTypeFontFile;

  unsigned int get_table_count () const { return tables.len; }
  const TableRecord& get_table (unsigned int i) const
  { return tables[i]; }
  unsigned int get_table_tags (unsigned int  start_offset,
			       unsigned int *table_count, /* IN/OUT */
			       hb_tag_t     *table_tags /* OUT */) const
  {
    if (table_count && table_tags)
    {
      + tables.as_array ().sub_array (start_offset, table_count)
      | hb_map (&TableRecord::tag)
      | hb_sink (hb_array (table_tags, *table_count))
      ;
    }
    return tables.len;
  }
  bool find_table_index (hb_tag_t tag, unsigned int *table_index) const
  {
    Tag t;
    t = tag;
    /* Use lfind for small fonts; there are fonts that have unsorted table entries;
     * those tend to work in other tools, so tolerate them.
     * https://github.com/harfbuzz/harfbuzz/issues/3065 */
    if (tables.len < 16)
      return tables.lfind (t, table_index, HB_NOT_FOUND_STORE, Index::NOT_FOUND_INDEX);
    else
      return tables.bfind (t, table_index, HB_NOT_FOUND_STORE, Index::NOT_FOUND_INDEX);
  }
```

`OpenTypeOffsetTable` 的 `get_table_tags()` 在调用方同时提供计数与输出数组时，用 `sub_array(start_offset, table_count)` 截取表记录、映射 `TableRecord::tag` 并写入输出，返回总记录数；`find_table_index()` 把标签转成 `Tag` 后，对记录数少于 16 的小字体使用线性 `lfind()`，否则使用二分 `bfind()`。注释说明部分真实字体的表目录未按规定排序，但其它工具仍能工作，因此 HarfBuzz 为小字体保留线性容错；大字体仍假定排序以换取查找速度。

### 8. sfnt 序列化、表校验和与 head 魔数修正

原文件 `src/hb-open-file.hh` L160-204：
```
      if (likely (len))
	hb_memcpy (start, blob->data, len);

      /* 4-byte alignment. */
      c->align (4);
      const char *end = (const char *) c->head;

      if (entry.first == HB_OT_TAG_head &&
	  (unsigned) (end - start) >= head::static_size)
      {
	head *h = (head *) start;
	checksum_adjustment = &h->checkSumAdjustment;
	*checksum_adjustment = 0;
      }

      rec.checkSum.set_for_data (start, end - start);
      i++;
    }

    tables.qsort ();

    if (checksum_adjustment)
    {
      CheckSum checksum;

      /* The following line is a slower version of the following block. */
      //checksum.set_for_data (this, (const char *) c->head - (const char *) this);
      checksum.set_for_data (this, dir_end - (const char *) this);
      for (unsigned int i = 0; i < num_items; i++)
      {
	TableRecord &rec = tables.arrayZ[i];
	checksum = checksum + rec.checkSum;
      }

      *checksum_adjustment = 0xB1B0AFBAu - checksum;
    }

    return_trace (true);
  }

  bool sanitize (hb_sanitize_context_t *c) const
  {
    TRACE_SANITIZE (this);
    return_trace (c->check_struct (this) && tables.sanitize (c));
  }
```

序列化每个表时先复制表字节到输出、按 4 字节对齐；若表标签是 `head` 且长度足够，就把 `checkSumAdjustment` 指针留在 `head` 表中并先清零；随后对每个表用 `rec.checkSum.set_for_data()` 计算表校验和。所有表记录之后调用 `tables.qsort()` 按标签排序，若存在 `head` 调整字段，则累加整个目录（从对象头到目录末尾）与各表记录的校验和，最后写入 `0xB1B0AFBAu - checksum`。末尾 `sanitize()` 只检查目录结构本身与 `tables` 数组，表数据的延迟解析由表级清洗负责。

### 9. TrueType/OpenType 集合头第 1 与第 2 版兼容

原文件 `src/hb-open-file.hh` L271-315：
```
struct TTCHeader
{
  friend struct OpenTypeFontFile;

  private:

  unsigned int get_face_count () const
  {
    switch (u.header.version.major) {
    case 2: /* version 2 is compatible with version 1 */
    case 1: hb_barrier (); return u.version1.get_face_count ();
    default:return 0;
    }
  }
  const OpenTypeFontFace& get_face (unsigned int i) const
  {
    switch (u.header.version.major) {
    case 2: /* version 2 is compatible with version 1 */
    case 1: hb_barrier (); return u.version1.get_face (i);
    default:return Null (OpenTypeFontFace);
    }
  }

  bool sanitize (hb_sanitize_context_t *c) const
  {
    TRACE_SANITIZE (this);
    if (unlikely (!u.header.version.sanitize (c))) return_trace (false);
    hb_barrier ();
    switch (u.header.version.major) {
    case 2: /* version 2 is compatible with version 1 */
    case 1: hb_barrier (); return_trace (u.version1.sanitize (c));
    default:return_trace (true);
    }
  }

  protected:
  union {
  struct {
  Tag		ttcTag;		/* TrueType Collection ID string: 'ttcf' */
  FixedVersion<>version;	/* Version of the TTC Header (1.0 or 2.0),
				 * 0x00010000u or 0x00020000u */
  }			header;
  TTCHeaderVersion1	version1;
  } u;
};
```

`TTCHeader` 的 `get_face_count()` 与 `get_face(i)` 只接受主版本号 1 或 2，二者都读取 `u.version1` 的 face 记录；其他版本分别返回 0 或空 face。`sanitize()` 先清洗版本字段，对主版本 1 或 2 调用 `u.version1.sanitize()`，其他版本返回真。结构底部用 union 同时映射 `ttcTag`、`FixedVersion` 与 `TTCHeaderVersion1`。也就是说集合文件只按 1/2 版布局解引用内部 face 偏移，未知主版本不会产生 face，后续枚举数量为 0。

## 三、cmap、GDEF/GSUB/GPOS 结构与查找应用

### 10. 分组 cmap 格式的范围收集与字形上界裁剪

原文件 `src/hb-ot-cmap-table.hh` L895-949：
```
  void collect_unicodes (hb_set_t *out, unsigned int num_glyphs) const
  {
    for (unsigned int i = 0; i < this->groups.len; i++)
    {
      hb_codepoint_t start = this->groups[i].startCharCode;
      hb_codepoint_t end = hb_min ((hb_codepoint_t) this->groups[i].endCharCode,
				   (hb_codepoint_t) HB_UNICODE_MAX);
      hb_codepoint_t gid = this->groups[i].glyphID;
      if (!gid)
      {
	/* Intention is: if (hb_is_same (T, CmapSubtableFormat13)) continue; */
	if (! T::group_get_glyph (this->groups[i], end)) continue;
	start++;
	gid++;
      }
      if (unlikely ((unsigned int) gid >= num_glyphs)) continue;
      /* Format 13 maps a whole group to one glyph; only clamp groups whose
       * glyph ids increase, keeping the last one below num_glyphs. */
      if (T::increment && unlikely ((unsigned int) (gid + end - start) >= num_glyphs))
	end = start + (hb_codepoint_t) num_glyphs - gid - 1;

      out->add_range (start, hb_min (end, 0x10FFFFu));
    }
  }

  void collect_mapping (hb_set_t *unicodes, /* OUT */
			hb_map_t *mapping, /* OUT */
			unsigned num_glyphs) const
  {
    hb_codepoint_t last_end = 0;
    unsigned count = this->groups.len;
    for (unsigned i = 0; i < count; i++)
    {
      hb_codepoint_t start = this->groups.arrayZ[i].startCharCode;
      hb_codepoint_t end = hb_min ((hb_codepoint_t) this->groups.arrayZ[i].endCharCode,
				   (hb_codepoint_t) HB_UNICODE_MAX);
      if (unlikely (start > end || start < last_end)) {
        // Range is not in order and is invalid, skip it.
        continue;
      }
      last_end = end;


      hb_codepoint_t gid = this->groups.arrayZ[i].glyphID;
      if (!gid)
      {
        if (T::formatNumber == 13) continue;
	start++;
	gid++;
      }
      if (unlikely ((unsigned int) gid >= num_glyphs)) continue;
      /* Format 13 maps a whole group to one glyph; only clamp groups whose
       * glyph ids increase, keeping the last one below num_glyphs. */
      if (T::increment && unlikely ((unsigned int) (gid + end - start) >= num_glyphs))
	end = start + (hb_codepoint_t) num_glyphs - gid - 1;
```

共享于分组 cmap 子表的 `collect_unicodes()` 遍历每个 group，把结束码点夹到 `HB_UNICODE_MAX`；若起始 `glyphID` 为 0，格式 12 类（增量映射）跳过起始映射，格式 13 类（常量映射）在整组映射到 0 时跳过；若起始 `glyphID >= num_glyphs` 跳过；对字形号递增的组，若 `gid + end - start >= num_glyphs`，把结束码点截断到 `num_glyphs - gid - 1` 对应位置后加入集合。`collect_mapping()` 还检查范围乱序或与前一段重叠（`start > end || start < last_end`）并跳过，更新 `last_end`。这些裁剪防止不可信 cmap 把超出 `maxp` 字数的字形号纳入闭包或在集合中产生倒序区间。

### 11. LookupFlag 位域与 32 位 lookup_props 打包

原文件 `src/hb-ot-layout-common.hh` L1274-1332：
```
struct LookupFlag : HBUINT16
{
  enum Flags {
    RightToLeft		= 0x0001u,
    IgnoreBaseGlyphs	= 0x0002u,
    IgnoreLigatures	= 0x0004u,
    IgnoreMarks		= 0x0008u,
    IgnoreFlags		= 0x000Eu,
    UseMarkFilteringSet	= 0x0010u,
    Reserved		= 0x00E0u,
    MarkAttachmentType	= 0xFF00u
  };
  public:
  DEFINE_SIZE_STATIC (2);
};

} /* namespace OT */
/* This has to be outside the namespace. */
HB_MARK_AS_FLAG_T (OT::LookupFlag::Flags);
namespace OT {

struct Lookup
{
  unsigned int get_subtable_count () const { return subTable.len; }

  template <typename TSubTable>
  const Array16OfOffset16To<TSubTable>& get_subtables () const
  { return reinterpret_cast<const Array16OfOffset16To<TSubTable> &> (subTable); }
  template <typename TSubTable>
  Array16OfOffset16To<TSubTable>& get_subtables ()
  { return reinterpret_cast<Array16OfOffset16To<TSubTable> &> (subTable); }

  template <typename TSubTable>
  const TSubTable& get_subtable (unsigned int i) const
  { return this+get_subtables<TSubTable> ()[i]; }
  template <typename TSubTable>
  TSubTable& get_subtable (unsigned int i)
  { return this+get_subtables<TSubTable> ()[i]; }

  size_t get_size () const
  {
    const HBUINT16 &markFilteringSet = StructAfter<const HBUINT16> (subTable);
    if (lookupFlag & LookupFlag::UseMarkFilteringSet)
      return (const char *) &StructAfter<const char> (markFilteringSet) - (const char *) this;
    return (const char *) &markFilteringSet - (const char *) this;
  }

  unsigned int get_type () const { return lookupType; }

  /* lookup_props is a 32-bit integer where the lower 16-bit is LookupFlag and
   * higher 16-bit is mark-filtering-set if the lookup uses one.
   * Not to be confused with glyph_props which is very similar. */
  uint32_t get_props () const
  {
    unsigned int flag = lookupFlag;
    if (unlikely (flag & LookupFlag::UseMarkFilteringSet))
    {
      const HBUINT16 &markFilteringSet = StructAfter<HBUINT16> (subTable);
      flag += (markFilteringSet << 16);
```

`LookupFlag` 是 16 位标志：`RightToLeft` 0x0001、`IgnoreBaseGlyphs` 0x0002、`IgnoreLigatures` 0x0004、`IgnoreMarks` 0x0008、`IgnoreFlags` 掩码 0x000E、`UseMarkFilteringSet` 0x0010、`Reserved` 0x00E0、`MarkAttachmentType` 0xFF00。`Lookup::get_size()` 仅在 `UseMarkFilteringSet` 置位时把子表后额外 2 字节的 markFilteringSet 计入；`get_props()` 把低 16 位设为 `lookupFlag`，若启用 mark 过滤集则把子表后的 16 位 `markFilteringSet` 左移 16 位相加，形成 32 位 `lookup_props`。后续跳过迭代器与字形类别过滤据此判断忽略哪些字形。

### 12. 查找递归上下文、嵌套计数与操作扣费

原文件 `src/hb-ot-layout-gsubgpos.hh` L1234-1286：
```
  return_t recurse (unsigned int sub_lookup_index)
  {
    assert (recurse_func);
    if (unlikely (nesting_level_left == 0))
    {
      buffer->successful = false;
      return default_return_value ();
    }

    buffer->max_ops--;
    if (unlikely (buffer->max_ops < 0))
    {
      buffer->successful = false;
      return default_return_value ();
    }

    nesting_level_left--;
    bool ret = recurse_func (this, sub_lookup_index);
    nesting_level_left++;
    return ret;
  }

  skipping_iterator_t<hb_ot_apply_context_t> iter_input, iter_context;

  unsigned int table_index; /* GSUB/GPOS */
  hb_font_t *font;
  hb_face_t *face;
  hb_buffer_t *buffer;
  hb_sanitize_context_t sanitizer;
  recurse_func_t recurse_func = nullptr;
  const GDEF &gdef;
  const GDEF::accelerator_t &gdef_accel;
  const ItemVariationStore &var_store;
  hb_scalar_cache_t *var_store_cache;

  hb_direction_t direction;
  hb_mask_t lookup_mask = 1;
  unsigned int lookup_index = (unsigned) -1;
  unsigned int lookup_props = 0;
  unsigned int nesting_level_left = HB_MAX_NESTING_LEVEL;

  bool has_glyph_classes;
  bool auto_zwnj = true;
  bool auto_zwj = true;
  bool per_syllable = false;
  bool random = false;
  unsigned new_syllables = (unsigned) -1;

  signed last_base = -1; // GPOS uses
  unsigned last_base_until = 0; // GPOS uses

  hb_vector_t<uint32_t> match_positions;
  uint32_t stack_match_positions[8];
```

`hb_ot_apply_context_t::recurse()` 断言已安装 `recurse_func`；若 `nesting_level_left == 0`，把 `buffer->successful` 置假并返回默认值；否则先 `buffer->max_ops--`，若扣成负数同样置失败返回；再递减嵌套层级、调用递归回调、递增恢复并返回结果。下方字段列出应用上下文的核心状态：表索引（GSUB/GPOS）、font/face/buffer、内嵌清洗器、递归函数指针、GDEF 与加速器、可变存储及缓存、方向、lookup 掩码/索引/属性、`nesting_level_left` 默认 `HB_MAX_NESTING_LEVEL`、glyph classes 标志、auto ZWJ/ZWNJ、按音节、随机开关、`last_base` 以及匹配位置向量与 8 项栈上缓冲。递归深度与操作预算在这里双重限流。

### 13. would_match_input 与 match_input 的单字形快路径

原文件 `src/hb-ot-layout-gsubgpos.hh` L2032-2075：
```
static inline bool would_match_input (hb_would_apply_context_t *c,
				      unsigned int count, /* Including the first glyph (not matched) */
				      glyph_data_t input, /* Array of input values--start with second glyph */
				      match_func_t match_func,
				      const void *match_data)
{
  if (count != c->len)
    return false;

  for (unsigned int i = 1; i < count; i++)
  {
    hb_glyph_info_t info;
    info.codepoint = c->glyphs[i];
    if (likely (!match_func (info, input[i - 1], match_data)))
      return false;
  }

  return true;
}
#ifndef HB_OPTIMIZE_SIZE
HB_ALWAYS_INLINE
#else
inline
#endif
static bool match_input (hb_ot_apply_context_t *c,
			 unsigned int count, /* Including the first glyph (not matched) */
			 glyph_data_t input, /* Array of input values--start with second glyph */
			 match_func_t match_func,
			 const void *match_data,
			 unsigned int *end_position,
			 unsigned int *p_total_component_count = nullptr)
{
  TRACE_APPLY (nullptr);

  hb_buffer_t *buffer = c->buffer;

  if (count == 1)
  {
    *end_position = buffer->idx + 1;
    c->match_positions[0] = buffer->idx;
    if (p_total_component_count)
      *p_total_component_count = _hb_glyph_info_get_lig_num_comps (&buffer->cur());
    return_trace (true);
  }
```

`would_match_input()` 先比较请求的 `count` 与上下文长度，不一致直接 false；再从第二个字形起逐项调用 `match_func` 比较，任一失败即 false。`match_input()` 对 `count == 1` 设快路径：把结束位置置为 `buffer->idx + 1`，把 `c->match_positions[0]` 置为当前 `idx`，若调用方请求总组件数则从当前字形的连字组件计数元数据取值并返回真。该快路径避免单字形上下文走完整跳过匹配器，同时维护连字组件计数供后续替换使用。

### 14. apply_lookup 的序号越界、失配与预算扣减

原文件 `src/hb-ot-layout-gsubgpos.hh` L2857-2905：
```
static inline void apply_lookup (hb_ot_apply_context_t *c,
				 unsigned int count, /* Including the first glyph */
				 unsigned int lookupCount,
				 const LookupRecord lookupRecord[], /* Array of LookupRecords--in design order */
				 unsigned int match_end)
{
  hb_buffer_t *buffer = c->buffer;
  int end;

  /* All positions are distance from beginning of *output* buffer.
   * Adjust. */
  {
    unsigned int bl = buffer->backtrack_len ();
    end = bl + match_end - buffer->idx;

    int delta = bl - buffer->idx;
    /* Convert positions to new indexing. */
    for (unsigned int j = 0; j < count; j++)
      c->match_positions.arrayZ[j] += delta;
  }

  for (unsigned int i = 0; i < lookupCount && buffer->successful; i++)
  {
    /* A record that recurses is charged by recurse(); the ones skipped
     * here are charged too, as a rule can carry up to 65535 of them. */
    unsigned int idx = lookupRecord[i].sequenceIndex;
    if (idx >= count)
    {
      if (unlikely (--buffer->max_ops < 0)) buffer->successful = false;
      continue;
    }

    unsigned int orig_len = buffer->backtrack_len () + buffer->lookahead_len ();

    /* This can happen if earlier recursed lookups deleted many entries. */
    if (unlikely (c->match_positions.arrayZ[idx] >= orig_len))
    {
      if (unlikely (--buffer->max_ops < 0)) buffer->successful = false;
      continue;
    }

    if (unlikely (!buffer->move_to (c->match_positions.arrayZ[idx])))
      break;

    if (unlikely (buffer->max_ops <= 0))
      break;

    if (HB_BUFFER_MESSAGE_MORE && c->buffer->messaging ())
    {
```

`apply_lookup()` 先把各匹配位置从输入坐标换算为输出缓冲坐标（加 `backtrack_len - idx` 的差值），再按记录顺序遍历 `lookupRecord`，循环条件包含 `buffer->successful`。若记录的 `sequenceIndex >= count`，或目标位置在先前递归查找删除字形后已不小于当前 `backtrack_len + lookahead_len`，代码都会把 `buffer->max_ops` 减一并检查是否小于 0，然后跳过该记录；注释说明即使跳过的规则也扣费，因为单个规则可携带多达 65535 条记录。随后 `move_to()` 失败即跳出，`max_ops <= 0` 也立即停止；这防止畸形成对上下文记录导致无界迭代。

### 15. GSUB/GPOS 加速器的懒加载与独立清洗表

原文件 `src/hb-ot-layout-gsubgpos.hh` L7020-7054：
```

    hb_blob_ptr_t<T> borrow_sanitized_table () const
    { return sanitized_table.get_blob (); }

    hb_ot_layout_lookup_accelerator_t *get_accel (unsigned lookup_index) const
    {
      if (unlikely (lookup_index >= lookup_count)) return nullptr;

    retry:
      auto *accel = accels[lookup_index].get_acquire ();
      if (unlikely (!accel))
      {
	accel = hb_ot_layout_lookup_accelerator_t::create (table->get_lookup (lookup_index));
	if (unlikely (!accel))
	  return nullptr;

	if (unlikely (!accels[lookup_index].cmpexch (nullptr, accel)))
	{
	  accel->fini ();
	  hb_free (accel);
	  goto retry;
	}
      }

      return accel;
    }

    /* Keep full sanitization independent of shaping's lazy sanitization. */
    hb_face_t *face; /* Must be immediately before the lazy loader. */
    hb_table_lazy_loader_t<T, 1> sanitized_table;

    hb_blob_ptr_t<T> table;
    unsigned int lookup_count;
    hb_atomic_t<hb_ot_layout_lookup_accelerator_t *> *accels;
  };
```

`accelerator_t` 的 `get_accel(lookup_index)` 先拒绝索引不小于 `lookup_count`；随后取原子槽 `accels[lookup_index]`，为空时调用 `hb_ot_layout_lookup_accelerator_t::create(table->get_lookup(lookup_index))` 构建，若原子比较交换失败则销毁新建 accel 并重试，成功后返回。注释强调 `sanitized_table` 的完整清洗独立于整形过程中的懒加载；字段顺序上 `face` 紧邻 `hb_table_lazy_loader_t<T,1> sanitized_table`，后面是 `table`、`lookup_count` 与原子 accel 指针数组。这说明 GSUB/GPOS 只为实际用到或完整清洗时加载，并按 lookup 粒度缓存加速器。

## 四、GPOS/GSUB 入口、glyf、hmtx、kern、MATH 与布局应用

### 16. GPOS 表封装与挂接偏移传播声明

原文件 `src/OT/Layout/GPOS/GPOS.hh` L15-51：
```
static void
propagate_attachment_offsets (hb_buffer_t *buffer,
                              hb_glyph_position_t *pos,
                              unsigned int len,
                              unsigned int i,
                              hb_direction_t direction,
                              unsigned nesting_level = HB_MAX_NESTING_LEVEL);

/*
 * GPOS -- Glyph Positioning
 * https://docs.microsoft.com/en-us/typography/opentype/spec/gpos
 */

struct GPOS : GSUBGPOS
{
  static constexpr hb_tag_t tableTag = HB_OT_TAG_GPOS;

  using Lookup = PosLookup;

  const PosLookup& get_lookup (unsigned int i) const
  { return static_cast<const PosLookup &> (GSUBGPOS::get_lookup (i)); }

  static inline void position_start (hb_font_t *font, hb_buffer_t *buffer);
  static inline void position_finish_advances (hb_font_t *font, hb_buffer_t *buffer);
  static inline void position_finish_offsets (hb_font_t *font, hb_buffer_t *buffer);

  bool subset (hb_subset_context_t *c) const
  {
    hb_subset_layout_context_t l (c, tableTag);
    return GSUBGPOS::subset<PosLookup> (&l);
  }

  bool sanitize (hb_sanitize_context_t *c) const
  {
    TRACE_SANITIZE (this);
    return_trace (GSUBGPOS::sanitize<PosLookup> (c));
  }
```

本段先声明 `propagate_attachment_offsets()`，其最后的 `nesting_level` 参数默认 `HB_MAX_NESTING_LEVEL`，用于在字形挂接链上传播 offsets 时限制深度。`GPOS` 结构继承自 `GSUBGPOS`，固定标签 `GPOS`，把 `Lookup` 特化为 `PosLookup` 并向下转型 `get_lookup()`；声明位置阶段入口 `position_start()`、`position_finish_advances()`、`position_finish_offsets()`；`subset()` 构造布局子集上下文并调用 `GSUBGPOS::subset<PosLookup>()`，`sanitize()` 走 `GSUBGPOS::sanitize<PosLookup>()`。这些是 GPOS 复用通用布局框架的接口层。

### 17. GSUB 表封装、闭包与依赖入口

原文件 `src/OT/Layout/GSUB/GSUB.hh` L28-59：
```
  bool subset (hb_subset_context_t *c) const
  {
    hb_subset_layout_context_t l (c, tableTag);
    return GSUBGPOS::subset<SubstLookup> (&l);
  }

  bool sanitize (hb_sanitize_context_t *c) const
  {
    TRACE_SANITIZE (this);
    return_trace (GSUBGPOS::sanitize<SubstLookup> (c));
  }

  void closure_lookups (hb_face_t      *face,
                        const hb_set_t *glyphs,
                        hb_set_t       *lookup_indexes /* IN/OUT */) const
  { GSUBGPOS::closure_lookups<SubstLookup> (face, glyphs, lookup_indexes); }

  typedef GSUBGPOS::accelerator_t<GSUB> accelerator_t;
};


}

struct GSUB_accelerator_t : Layout::GSUB::accelerator_t {
  GSUB_accelerator_t (hb_face_t *face) : Layout::GSUB::accelerator_t (face) {}
  HB_INTERNAL void depend (hb_depend_data_builder_t *builder, hb_face_t *face) const;
};


}

#endif  /* OT_LAYOUT_GSUB_GSUB_HH */
```

`GSUB` 结构以 `GSUBGPOS::subset<SubstLookup>()` 完成子集化、以 `GSUBGPOS::sanitize<SubstLookup>()` 完成清洗，`closure_lookups()` 把字形集合与 lookup 索引集合转交通用闭包逻辑，并把加速器类型别名为 `GSUBGPOS::accelerator_t<GSUB>`。文末的 `GSUB_accelerator_t` 从该加速器派生，并声明 `depend(hb_depend_data_builder_t *, hb_face_t *)` 供依赖图构建器提取 GSUB 依赖。该段说明 GSUB 与 GPOS 共用主体布局算法，但 GSUB 额外暴露闭包与依赖分析入口。

### 18. glyf 加速器的 loca 长度推导与 64K 扩展表分支

原文件 `src/OT/glyf/glyf.hh` L204-260：
```
struct glyf_accelerator_t
{
  glyf_accelerator_t (hb_face_t *face)
  {
    extended = false;
    short_offset = false;
    num_glyphs = 0;
    loca_table = nullptr;
    glyf_table = nullptr;
#ifndef HB_NO_VAR
    gvar = nullptr;
#endif
    hmtx = nullptr;
#ifndef HB_NO_VERTICAL
    vmtx = nullptr;
#endif
    const OT::head &head = *face->table.head;
    if (!glyf::has_valid_glyf_format (face))
      /* Unknown format.  Leave num_glyphs=0, that takes care of disabling us. */
      return;
    short_offset = 0 == head.indexToLocFormat;

#ifndef HB_NO_BEYOND_64K
    hb_blob_ptr_t<glyf> GLYF_table = hb_sanitize_context_t ().reference_table<glyf> (face, HB_OT_TAG_GLYF);
    hb_blob_ptr_t<loca> LOCA_table = hb_sanitize_context_t ().reference_table<loca> (face, HB_OT_TAG_LOCA);
    extended = GLYF_table.get_length () && LOCA_table.get_length ();
    if (extended)
    {
      glyf_table = std::move (GLYF_table);
      loca_table = std::move (LOCA_table);
    }
    else
    {
      GLYF_table.destroy ();
      LOCA_table.destroy ();
    }
#endif
    if (!extended)
    {
      glyf_table = hb_sanitize_context_t ().reference_table<glyf> (face);
      loca_table = hb_sanitize_context_t ().reference_table<loca> (face);
    }
#ifndef HB_NO_VAR
    gvar = face->table.gvar;
#endif
    hmtx = face->table.hmtx;
#ifndef HB_NO_VERTICAL
    vmtx = face->table.vmtx;
#endif

    num_glyphs = hb_max (1u, loca_table.get_length () / (short_offset ? 2 : 4)) - 1;
    num_glyphs = hb_min (num_glyphs, face->get_num_glyphs ());
  }
  ~glyf_accelerator_t ()
  {
    auto *scratch = cached_scratch.get_relaxed ();
    if (scratch)
```

`glyf_accelerator_t` 构造时先清空状态并读取 `head`；若 `glyf::has_valid_glyf_format(face)` 为假直接返回且保持 `num_glyphs = 0`，相当于禁用轮廓访问；否则根据 `head.indexToLocFormat` 是否为 0 选择短偏移（2 字节）或长偏移（4 字节）。在未禁用 64K 扩展时先尝试同时引用 `GLYF`/`LOCA` 扩展表，两张都存在才用扩展布局，否则销毁临时引用回退到普通 `glyf`/`loca`；随后取 `gvar`、`hmtx`、`vmtx`。字形数先按 `max(1, loca 字节长 / 每项字节数) - 1` 计算，再夹到 face 的 `maxp` 字形数以内。loca 长度不足或伪造时不会产出多于 face 声明的字形。

### 19. hmtx/vmtx 度量数组的长度夹取与默认前进量

原文件 `src/hb-ot-hmtx-table.hh` L263-310：
```
  struct accelerator_t
  {
    friend struct hmtxvmtx;

    accelerator_t (hb_face_t *face) :
      accelerator_t (face, T::tableTag, get_num_long_metrics (face))
    {}

    accelerator_t (hb_face_t *face, hb_tag_t tableTag, unsigned num_long_metrics_)
    {
      table = hb_sanitize_context_t ().reference_table<hmtxvmtx> (face, tableTag);
      var_table = hb_sanitize_context_t ().reference_table<V> (face, T::variationsTag);

      default_advance = T::is_horizontal ? hb_face_get_upem (face) / 2 : hb_face_get_upem (face);

      /* Populate count variables and sort them out as we go */

      unsigned int len = table.get_length ();
      if (len & 1)
        len--;

      num_long_metrics = num_long_metrics_;
      if (unlikely (num_long_metrics > len / 4))
	num_long_metrics = len / 4;
      len -= num_long_metrics * 4;

      num_bearings = face->table.maxp->get_num_glyphs ();

      if (unlikely (num_bearings < num_long_metrics))
        num_bearings = num_long_metrics;
      if (unlikely ((num_bearings - num_long_metrics) * 2 > len))
        num_bearings = num_long_metrics + len / 2;
      len -= (num_bearings - num_long_metrics) * 2;

      /* We MUST set num_bearings to zero if num_long_metrics is zero.
       * Our get_advance() depends on that. */
      if (unlikely (!num_long_metrics))
	num_bearings = num_long_metrics = 0;

      num_advances = num_bearings + len / 2;
      num_glyphs = face->get_num_glyphs ();
      if (num_glyphs < num_advances)
        num_glyphs = num_advances;
    }
    ~accelerator_t ()
    {
      table.destroy ();
      var_table.destroy ();
```

`hmtxvmtx::accelerator_t` 构造时引用 `hmtx`/`vmtx` 表与对应变体表 `V`；默认前进量在水平方向取 `upem / 2`、垂直方向取 `upem`。随后以实际表长（先消去奇数字节）推导各段容量：`num_long_metrics` 先不超 `len / 4`，扣除长度量后剩余字节供侧边距使用；`num_bearings` 从 `maxp` 字形数开始，先保证不小于长度量数，再夹到剩余字节能容纳的数量；若长度量为 0 则两者都清零（注释强调 `get_advance()` 依赖这一约定）；`num_advances` 为侧边距数加剩余字节除以 2，字形数取 face 字形数与 `num_advances` 的较大值。该构造完全按不可信表长与 face 字形数互相约束，避免按声明计数越界读取。

### 20. kern 格式 3 的类别索引、应用开关与范围检查

原文件 `src/hb-ot-kern-table.hh` L45-88：
```
template <typename KernSubTableHeader>
struct KernSubTableFormat3
{
  int get_kerning (hb_codepoint_t left, hb_codepoint_t right) const
  {
    hb_array_t<const FWORD> kernValue = kernValueZ.as_array (kernValueCount);
    hb_array_t<const HBUINT8> leftClass = StructAfter<const UnsizedArrayOf<HBUINT8>> (kernValue).as_array (glyphCount);
    hb_array_t<const HBUINT8> rightClass = StructAfter<const UnsizedArrayOf<HBUINT8>> (leftClass).as_array (glyphCount);
    hb_array_t<const HBUINT8> kernIndex = StructAfter<const UnsizedArrayOf<HBUINT8>> (rightClass).as_array (leftClassCount * rightClassCount);

    unsigned int leftC = leftClass[left];
    unsigned int rightC = rightClass[right];
    if (unlikely (leftC >= leftClassCount || rightC >= rightClassCount))
      return 0;
    unsigned int i = leftC * rightClassCount + rightC;
    return kernValue[kernIndex[i]];
  }

  bool apply (AAT::hb_aat_apply_context_t *c) const
  {
    TRACE_APPLY (this);

    if (!c->plan->requested_kerning)
      return false;

    if (header.coverage & header.Backwards)
      return false;

    hb_kern_machine_t<KernSubTableFormat3> machine (*this, header.coverage & header.CrossStream);
    machine.kern (c->font, c->buffer, c->plan->kern_mask);

    return_trace (true);
  }

  bool sanitize (hb_sanitize_context_t *c) const
  {
    TRACE_SANITIZE (this);
    return_trace (c->check_struct (this) &&
		  hb_barrier () &&
		  c->check_range (kernValueZ,
				  kernValueCount * sizeof (FWORD) +
				  glyphCount * 2 +
				  leftClassCount * rightClassCount));
  }
```

`KernSubTableFormat3::get_kerning()` 按计数字段构造 `kernValue`、`leftClass`、`rightClass` 与 `kernIndex` 四个数组视图，读取左右类别后先检查是否小于 `leftClassCount`/`rightClassCount`，越界返回 0；否则用 `leftC * rightClassCount + rightC` 查 `kernIndex` 再查 `kernValue`。`apply()` 仅在 `plan->requested_kerning` 为真、且子表头未标 `Backwards` 时，构造 `hb_kern_machine_t` 按 `kern_mask` 应用，并考虑 `CrossStream` 标志。`sanitize()` 通过一次 `check_range()` 验证 `kernValueCount * sizeof(FWORD) + glyphCount * 2 + leftClassCount * rightClassCount` 字节范围。类别边界与整段数组范围是这张旧式字距表的主要解析防线。

### 21. MATH 值记录数组的逐项清洗

原文件 `src/hb-ot-math-table.hh` L123-140：
```
  bool sanitize_math_value_records (hb_sanitize_context_t *c) const
  {
    TRACE_SANITIZE (this);

    unsigned int count = ARRAY_LENGTH (mathValueRecords);
    for (unsigned int i = 0; i < count; i++)
      if (!mathValueRecords[i].sanitize (c, this))
	return_trace (false);

    return_trace (true);
  }

  bool sanitize (hb_sanitize_context_t *c) const
  {
    TRACE_SANITIZE (this);
    return_trace (c->check_struct (this) && sanitize_math_value_records (c));
  }

```

`sanitize_math_value_records()` 对编译期固定长度的 `mathValueRecords` 数组逐项调用 `mathValueRecords[i].sanitize(c, this)`，任一项失败即返回 false；外层 `sanitize()` 先用 `check_struct(this)` 验证记录容器本身，再调用该循环。由于 MATH 表内部大量使用相对当前结构的偏移与子表（如 device 表、百分比/角度值记录），逐项清洗把每个嵌套引用都纳入同一清洗预算，避免只检查外层定长数组就放行内部越界偏移。

### 22. 布局应用循环：按缓冲长度扣费、前向分离输出与后向就地

原文件 `src/hb-ot-layout.cc` L2030-2075：
```
apply_string (OT::hb_ot_apply_context_t *c,
	      const typename Proxy::Lookup &lookup,
	      const OT::hb_ot_layout_lookup_accelerator_t &accel)
{
  hb_buffer_t *buffer = c->buffer;

  if (unlikely (!buffer->len || !c->lookup_mask))
    return false;

  /* Lookups can share subtables, features can share lookups, each stage
   * applies its lookups anew, and an earlier lookup can grow the buffer far
   * beyond the text the budget was sized for.  Charge each pass for walking
   * the buffer, even if it applies at no glyph.  Skipping a glyph is cheap,
   * hence the division; applying at one is charged only through the buffer
   * operations and nested lookups it does. */
  buffer->max_ops -= buffer->len / 16;
  if (unlikely (buffer->max_ops < 0))
  {
    buffer->successful = false;
    return false;
  }

  bool ret = false;

  c->set_lookup_props (lookup.get_props ());

  if (likely (!lookup.is_reverse ()))
  {
    /* in/out forward substitution/positioning */
    if (!Proxy::always_inplace)
      buffer->clear_output ();

    buffer->idx = 0;
    ret = apply_forward (c, accel);

    if (!Proxy::always_inplace)
      buffer->sync ();
  }
  else
  {
    /* in-place backward substitution/positioning */
    assert (!buffer->have_output);
    buffer->idx = buffer->len - 1;
    ret = apply_backward (c, accel);
  }

```

`apply_string()` 在 buffer 为空或 lookup 掩码为 0 时快速返回；否则先扣减 `buffer->max_ops -= buffer->len / 16`，若变成负数把 `successful` 置假并返回 false。注释说明同一组 lookup 可能被多个 stage/特性共享、早期查找会让缓冲区远超预算设定时的长度，因此即使本 lookup 一个字形都没应用，也要为线性扫描收费（跳过便宜故除以 16，应用成本由缓冲区操作与递归收费覆盖）。随后设置 `lookup_props`；非反向 lookup 清空输出缓冲、从 0 前向应用再 `sync()`，除非代理表明可原地；反向 lookup 则断言无输出缓冲并从末尾后向应用。

### 23. 查找分发、摘要交集与逐 lookup 执行

原文件 `src/hb-ot-layout.cc` L2090-2130：
```

  OT::hb_ot_apply_context_t c (table_index, font, buffer, proxy.accel.get_blob (), var_store_cache);
  c.set_recurse_func (Proxy::Lookup::template dispatch_recurse_func<OT::hb_ot_apply_context_t>);

  for (unsigned int stage_index = 0; stage_index < stages[table_index].length; stage_index++)
  {
    const stage_map_t *stage = &stages[table_index][stage_index];
    for (; i < stage->last_lookup && buffer->successful; i++)
    {
      auto &lookup = lookups[table_index][i];

      unsigned int lookup_index = lookup.index;

      auto *accel = proxy.accel.get_accel (lookup_index);
      if (unlikely (!accel)) continue;

      if (buffer->messaging () &&
	  !buffer->message (font, "start lookup %u feature '%c%c%c%c'", lookup_index, HB_UNTAG (lookup.feature_tag))) continue;

      /* Only try applying the lookup if there is any overlap. */
      if (accel->digest.may_intersect (buffer->digest) &&
	  ((buffer->flags & HB_BUFFER_FLAG_PRODUCE_UNSAFE_TO_CONCAT) ||
	   accel->digest_second.may_intersect (buffer->digest)))
      {
	c.set_lookup_index (lookup_index);
	c.set_lookup_mask (lookup.mask, false);
	c.set_auto_zwj (lookup.auto_zwj, false);
	c.set_auto_zwnj (lookup.auto_zwnj, false);
	c.set_random (lookup.random);
	c.set_per_syllable (lookup.per_syllable, false);
	/* apply_string's set_lookup_props initializes the iterators. */

	apply_string<Proxy> (&c,
			     proxy.accel.table->get_lookup (lookup_index),
			     *accel);
      }
      else if (buffer->messaging ())
	(void) buffer->message (font, "skipped lookup %u feature '%c%c%c%c' because no glyph matches", lookup_index, HB_UNTAG (lookup.feature_tag));

      if (buffer->messaging ())
	(void) buffer->message (font, "end lookup %u feature '%c%c%c%c'", lookup_index, HB_UNTAG (lookup.feature_tag));
```

布局执行入口构造 `hb_ot_apply_context_t`（传入表索引、font、buffer、已清洗的表 blob 与变体缓存），安装 `dispatch_recurse_func`；然后遍历 stages，再遍历该 stage 内 `i < stage->last_lookup` 且 `buffer->successful` 的每个 lookup。取出对应加速器，失败则跳过；开启消息时发送 `start lookup`；仅当加速器摘要与 buffer 摘要可能相交，或在请求 `PRODUCE_UNSAFE_TO_CONCAT` 时第二摘要也相交，才设置 lookup 索引/掩码、auto ZWJ/ZWNJ、random、per_syllable 并调用 `apply_string()`；不相交则发送 skipped 消息，最后发送 end 消息。摘要过滤能在不改结果的前提下跳过不可能匹配的 lookup。

### 24. GSUB 递归分派与闭包覆盖索引标记

原文件 `src/hb-ot-layout-gsub-table.hh` L41-59：
```
#ifndef HB_NO_OT_LAYOUT
/*static*/ inline bool ExtensionSubst::is_reverse () const
{
  return SubstLookup::lookup_type_is_reverse (get_type ());
}
template <typename context_t>
/*static*/ typename context_t::return_t SubstLookup::dispatch_recurse_func (context_t *c, unsigned int lookup_index)
{
  const SubstLookup &l = c->face->table.GSUB.get_relaxed ()->table->get_lookup (lookup_index);
  return l.dispatch (c);
}

/*static*/ typename hb_closure_context_t::return_t SubstLookup::closure_glyphs_recurse_func (hb_closure_context_t *c, unsigned lookup_index, hb_set_t *covered_seq_indices, unsigned seq_index, unsigned end_index)
{
  const SubstLookup &l = c->face->table.GSUB.get_relaxed ()->table->get_lookup (lookup_index);
  if (l.may_have_non_1to1 ())
      hb_set_add_range (covered_seq_indices, seq_index, end_index);
  return l.dispatch (c);
}
```

`SubstLookup::dispatch_recurse_func()` 从当前 face 的 GSUB 表取出目标 lookup 再调用其 `dispatch(c)`，供上下文/链式替换在应用过程中递归执行嵌套 lookup；同模板的 `closure_glyphs_recurse_func()` 同样取得目标 lookup，若该 lookup 存在非 1:1 替换（`may_have_non_1to1()`），先把 `covered_seq_indices` 的 `seq_index..end_index` 标入集合，再执行分派。这样闭包阶段不仅收集替换产生的字形，还记录哪些序列位置可能映射到多个字形，供后续子集化保留必要上下文。

### 25. GPOS 递归分派与闭包查找分派特化

原文件 `src/hb-ot-layout-gpos-table.hh` L41-54：
```
template <typename context_t>
/*static*/ typename context_t::return_t PosLookup::dispatch_recurse_func (context_t *c, unsigned int lookup_index)
{
  const PosLookup &l = c->face->table.GPOS.get_relaxed ()->table->get_lookup (lookup_index);
  return l.dispatch (c);
}

template <>
inline hb_closure_lookups_context_t::return_t
PosLookup::dispatch_recurse_func<hb_closure_lookups_context_t> (hb_closure_lookups_context_t *c, unsigned this_index)
{
  const PosLookup &l = c->face->table.GPOS.get_relaxed ()->table->get_lookup (this_index);
  return l.closure_lookups (c, this_index);
}
```

`PosLookup::dispatch_recurse_func()` 通过 face 的 GPOS 表取得指定 lookup 并派发；针对 `hb_closure_lookups_context_t` 的特化版本改为调用该 lookup 的 `closure_lookups(c, this_index)`，而不是普通 `dispatch`。这使 GPOS 在子集化闭包阶段能够只遍历可空或相关查找索引，而在正常定位应用时仍按通用递归分派执行嵌套 lookup；本段也在归档边界上保留了 GPOS 递归入口的直接证据。

### 26. 名字表头文件的包装包含边界

原文件 `src/hb-ot-name-table.hh` L27-32：
```
#ifndef HB_OT_NAME_TABLE_HH
#define HB_OT_NAME_TABLE_HH

#include "OT/name/name.hh"

#endif /* HB_OT_NAME_TABLE_HH */
```

该文件仅由头文件保护宏和 `#include "OT/name/name.hh"` 构成（整文件 32 行），本身不包含名字表记录解析、编码转换或语言标签实现；真正的 `OT/name/name.hh` 位于未归档的 `src/OT/name/` 路径。这里节选它用于说明归档清单中的“名字表”只是包装入口，主文与检测映射不应据此推断名字表内部字段或编码处理；来源说明第五节也把名字表实现列为已知缺口。
