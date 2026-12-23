# 拆解注释 03：整形管线、复杂文字与 AAT

本篇围绕 HarfBuzz 标签 `15.2.0`（annotated tag 对象 `c2bc661cece7bfa8196d0e6e82902379e3ce321f`，解引用提交 `ed51d202cfd0c29372d3ee056eb0dc715688a410`，提交日期 2026-11-19）的整形入口 `src/hb-shape.cc`、计划构造 `src/hb-shape-plan.cc`、OpenType 整形主管线 `src/hb-ot-shape.cc`、归一化 `src/hb-ot-shape-normalize.cc`、特性映射 `src/hb-ot-map.cc`、阿拉伯/印度/高棉/缅甸/USE/希伯来/谚文/音节整形器、AAT 替换与 morx 链 `src/hb-aat-layout.cc`、`src/hb-aat-layout-morx-table.hh`、`src/hb-aat-layout-common.hh`、Graphite2 桥接 `src/hb-graphite2.cc`、可变字体公共逻辑 `src/hb-ot-var-common.hh`、COLR 绘制上下文 `src/OT/Color/COLR/COLR.hh`、FreeType 桥接 `src/hb-ft.cc` 与回退标记定位 `src/hb-ot-shape-fallback.cc`，节选 28 处上游源码并逐段说明。所有路径相对归档目录 `上游原文/harfbuzz-15.2.0/`，代码块按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 HarfBuzz、Meson、CMake、编译器、FreeType、Graphite2、ICU、GLib、Cairo 或任何依赖，未运行任何整形、子集化、测试或模糊命令，结论未执行、未实测。

## 一、整形入口、Shape Plan 与特性映射

### 1. hb_shape_full 的计划缓存与 VERIFY 伴随缓冲

原文件 `src/hb-shape.cc` L127-152：
```
hb_shape_full (hb_font_t          *font,
	       hb_buffer_t        *buffer,
	       const hb_feature_t *features,
	       unsigned int        num_features,
	       const char * const *shaper_list)
{
  if (unlikely (!buffer->len))
    return true;

  hb_buffer_t *text_buffer = nullptr;
  if (buffer->flags & HB_BUFFER_FLAG_VERIFY)
  {
    text_buffer = hb_buffer_create ();
    hb_buffer_append (text_buffer, buffer, 0, -1);
  }

  hb_shape_plan_t *uncached_plan;
  hb_shape_plan_t *shape_plan = _hb_shape_plan_get_cached (font->face, &buffer->props,
                                                           features, num_features,
                                                           font->coords, font->has_nonzero_coords ? font->num_coords : 0,
                                                           shaper_list, &uncached_plan);

  hb_bool_t res = hb_shape_plan_execute (shape_plan, font, buffer, features, num_features);

  if (unlikely (uncached_plan))
    hb_shape_plan_destroy (uncached_plan);
```

`hb_shape_full()` 对空缓冲直接返回真；若缓冲区带 `HB_BUFFER_FLAG_VERIFY`，先创建 `text_buffer` 并用 `hb_buffer_append()` 复制整形前内容，用于后续验证。随后调用 `_hb_shape_plan_get_cached()`，按 face、缓冲属性、用户特性、字体变体坐标以及 shaper 列表查找或构造计划；若计划无法缓存，通过 `uncached_plan` 返回临时计划。接着执行 `hb_shape_plan_execute(shape_plan, font, buffer, features, num_features)`，并在若为临时计划则销毁它。可缓存计划挂在 face 上，因此计划键必须包含影响整形分支的全部输入。

### 2. shape plan 创建、键初始化与失败清理

原文件 `src/hb-shape-plan.cc` L250-303：
```
hb_shape_plan_t *
hb_shape_plan_create2 (hb_face_t                     *face,
		       const hb_segment_properties_t *props,
		       const hb_feature_t            *user_features,
		       unsigned int                   num_user_features,
		       const int                     *coords,
		       unsigned int                   num_coords,
		       const char * const            *shaper_list)
{
  DEBUG_MSG_FUNC (SHAPE_PLAN, nullptr,
		  "face=%p num_features=%u num_coords=%u shaper_list=%p",
		  face,
		  num_user_features,
		  num_coords,
		  shaper_list);

  if (unlikely (!props || !HB_DIRECTION_IS_VALID (props->direction)))
    return hb_shape_plan_get_empty ();

  hb_shape_plan_t *shape_plan;

  if (!(shape_plan = hb_object_create<hb_shape_plan_t> ()))
    goto bail;

  if (unlikely (!face))
    face = hb_face_get_empty ();
  hb_face_make_immutable (face);
  shape_plan->face_unsafe = face;

  if (unlikely (!shape_plan->key.init (true,
				       face,
				       props,
				       user_features,
				       num_user_features,
				       coords,
				       num_coords,
				       shaper_list)))
    goto bail2;
#ifndef HB_NO_OT_SHAPE
  if (unlikely (!shape_plan->ot.init0 (face, &shape_plan->key)))
    goto bail3;
#endif

  return shape_plan;

#ifndef HB_NO_OT_SHAPE
bail3:
#endif
  shape_plan->key.fini ();
bail2:
  hb_free (shape_plan);
bail:
  return hb_shape_plan_get_empty ();
}
```

`hb_shape_plan_create2()` 先校验 `props` 与方向合法，非法时返回空计划；分配 `hb_shape_plan_t` 对象后，把空 face 规范为空单例并对其调用 `hb_face_make_immutable()`，把 face 指针存入 `face_unsafe`（依赖 face 不可变故可安全裸存）。然后调用 `key.init(true, face, props, user_features, num_user_features, coords, num_coords, shaper_list)` 生成计划键，失败跳转清理；未禁用 OpenType 整形时再调用 `ot.init0(face, &key)` 初始化 OpenType 计划，失败则释放 key 并释放计划对象返回空计划。每个失败分支都保持对象不泄漏，计划总是绑定不可变 face 与完整键。

### 3. 整形方案：GSUB/GPOS、morx/kerx/kern 与回退选择

原文件 `src/hb-ot-shape.cc` L134-183：
```
  bool has_gpos_kern = plan.map.get_feature_index (1, kern_tag) != HB_OT_LAYOUT_NO_FEATURE_INDEX;
  bool disable_gpos = plan.shaper->gpos_tag &&
		      plan.shaper->gpos_tag != plan.map.chosen_script[1];

  /*
   * Decide who provides glyph classes. GDEF or Unicode.
   */

  if (!hb_ot_layout_has_glyph_classes (face))
    plan.fallback_glyph_classes = true;

  /*
   * Decide who does substitutions. GSUB, morx, or fallback.
   */

#ifndef HB_NO_AAT_SHAPE
  plan.apply_morx = apply_morx;
#endif

  /*
   * Decide who does positioning. GPOS, kerx, kern, or fallback.
   */

#ifndef HB_NO_AAT_SHAPE
  bool has_kerx = hb_aat_layout_has_positioning (face);
  bool has_gsub = !apply_morx && hb_ot_layout_has_substitution (face);
#endif
  bool has_gpos = !disable_gpos && hb_ot_layout_has_positioning (face);
  plan.apply_gpos = has_gpos;
#ifndef HB_NO_AAT_SHAPE
  /* Prefer GPOS over kerx if GSUB is present;
   * https://github.com/harfbuzz/harfbuzz/issues/3008 */
  if (has_kerx && !(has_gsub && has_gpos))
  {
    plan.apply_kerx = true;
    plan.apply_gpos = false;
  }
#endif

  bool needs_kerning HB_UNUSED = !has_gpos_kern || !plan.apply_gpos;
#ifndef HB_NO_AAT_SHAPE
  if (needs_kerning && has_kerx)
    plan.apply_kerx = true;
#endif
#ifndef HB_NO_OT_KERN
  if (needs_kerning && !plan.apply_kerx && hb_ot_layout_has_kerning (face))
    plan.apply_kern = script_fallback_position; // Not all shapers apply legacy `kern`
#endif

  plan.apply_fallback_kern = script_fallback_position && !(plan.apply_gpos || plan.apply_kerx || plan.apply_kern);
```

`hb_ot_shape_planner_t::compile()` 先判断 GPOS 是否有 `kern` 特性、以及 shaper 指定的 `gpos_tag` 与所选 GPOS 脚本不一致时禁用 GPOS。若 face 无 GDEF 字形类别则标记 `fallback_glyph_classes`；按前置条件设置 `apply_morx`。定位路径上，`has_kerx` 查 AAT 定位表，`has_gsub = !apply_morx && GSUB 存在`，`has_gpos = !disable_gpos && GPOS 存在`；若 `has_kerx` 且不是同时存在 GSUB 与 GPOS，则启用 `apply_kerx` 并关闭 `apply_gpos`（注释引用 issue 3008，说明优先 GPOS over kerx 的条件）。若需要字距且无 GPOS，则优先 kerx，再在 shaper 允许时用旧式 `kern`，都没有则启用回退字距。该段决定复杂字体中多套表能力的优先级。

### 4. 特性映射编译：全局位、必需特性与去重合并

原文件 `src/hb-ot-map.cc` L200-245：
```
hb_ot_map_builder_t::compile (hb_ot_map_t                  &m,
			      const hb_ot_shape_plan_key_t &key)
{
  unsigned int global_bit_shift = 8 * sizeof (hb_mask_t) - 1;
  unsigned int global_bit_mask = 1u << global_bit_shift;

  m.global_mask = global_bit_mask;

  unsigned int required_feature_index[2];
  hb_tag_t required_feature_tag[2];
  /* We default to applying required feature in stage 0.  If the required
   * feature has a tag that is known to the shaper, we apply required feature
   * in the stage for that tag.
   */
  unsigned int required_feature_stage[2] = {0, 0};

  for (unsigned int table_index = 0; table_index < 2; table_index++)
  {
    m.chosen_script[table_index] = chosen_script[table_index];
    m.found_script[table_index] = found_script[table_index];

    hb_ot_layout_language_get_required_feature (face,
						table_tags[table_index],
						script_index[table_index],
						language_index[table_index],
						&required_feature_index[table_index],
						&required_feature_tag[table_index]);
  }

  /* Sort features and merge duplicates */
  if (feature_infos.length)
  {
    if (!is_simple)
      feature_infos.qsort ();
    auto *f = feature_infos.arrayZ;
    unsigned int j = 0;
    unsigned count = feature_infos.length;
    for (unsigned int i = 1; i < count; i++)
      if (f[i].tag != f[j].tag)
	f[++j] = f[i];
      else {
	if (f[i].flags & F_GLOBAL) {
	  f[j].flags |= F_GLOBAL;
	  f[j].max_value = f[i].max_value;
	  f[j].default_value = f[i].default_value;
	} else {
```

`hb_ot_map_builder_t::compile()` 取最高位作为全局掩码位，先向 GSUB/GPOS 两张表分别查询所选脚本/语言下的必需特性；然后在 `is_simple` 为假时按标签排序 `feature_infos`，线性合并同标签特性，合并时若后项带 `F_GLOBAL` 则把全局标志与最大/默认值传播到合并项，否则继续保留范围信息。该数组最终转成按阶段排列的特性映射表，每个阶段记录起止 lookup 与掩码位。排序与去重保证同一标签的多次用户请求按确定性规则归并，避免映射位重复分配。

## 二、主管线、归一化与位置阶段

### 5. substitute_default：旋转、归一化、掩码与映射字形

原文件 `src/hb-ot-shape.cc` L884-903：
```
hb_ot_substitute_default (const hb_ot_shape_context_t *c)
{
  hb_buffer_t *buffer = c->buffer;

  hb_ot_rotate_chars (c);

  HB_BUFFER_ALLOCATE_VAR (buffer, normalizer_glyph_index);

  _hb_ot_shape_normalize (c->plan, buffer, c->font);

  hb_ot_shape_setup_masks (c);

  /* This is unfortunate to go here, but necessary... */
  if (c->plan->fallback_mark_positioning)
    _hb_ot_shape_fallback_mark_position_recategorize_marks (c->plan, c->font, buffer);

  hb_ot_map_glyphs_fast (buffer);

  HB_BUFFER_DEALLOCATE_VAR (buffer, normalizer_glyph_index);
}
```

`hb_ot_substitute_default()` 按固定顺序做默认替换前准备：`hb_ot_rotate_chars()` 处理垂直方向的字符旋转；分配 `normalizer_glyph_index` 缓冲临时变量；调用 `_hb_ot_shape_normalize()` 按整形器偏好分解/重组 Unicode；`hb_ot_shape_setup_masks()` 依据特性映射给每个字形写回 mask；若计划标记回退标记定位，则调用 `_hb_ot_shape_fallback_mark_position_recategorize_marks()` 重新分类标记；随后 `hb_ot_map_glyphs_fast()` 按字符映射把码点换成字形号；最后释放临时变量。该阶段把“Unicode 码点”转成“带 mask 的字形序列”。

### 6. substitute_plan：morx 分支与 GSUB 分支

原文件 `src/hb-ot-shape.cc` L906-935：
```
hb_ot_substitute_plan (const hb_ot_shape_context_t *c)
{
  hb_buffer_t *buffer = c->buffer;

#ifndef HB_NO_AAT_SHAPE
  if (unlikely (c->plan->apply_morx))
  {
    hb_ot_layout_substitute_start (c->font, buffer);

    if (c->plan->fallback_glyph_classes)
      hb_synthesize_glyph_classes (buffer);

    hb_aat_layout_substitute (c->plan, c->font, c->buffer,
			      c->user_features, c->num_user_features);
    /* The buffer digest is only used by the OT lookup-apply loop;
     * without GPOS ahead, nothing consumes it. */
    if (c->plan->apply_gpos)
      c->buffer->update_digest ();
  }
  else
#endif
  {
    hb_ot_layout_substitute_start_with_digest (c->font, buffer);

    if (c->plan->fallback_glyph_classes)
      hb_synthesize_glyph_classes (buffer);

    c->plan->substitute (c->font, buffer);
  }
}
```

`hb_ot_substitute_plan()` 在未禁用 AAT 且 `plan->apply_morx` 为真时走 AAT 分支：先 `hb_ot_layout_substitute_start()` 启动布局替换、在需要时合成字形类别，再调用 `hb_aat_layout_substitute()` 传入计划、字体、缓冲区与用户特性，并仅在后续有 GPOS 定位时更新摘要（注释说明没有 GPOS 时摘要无消费者）。否则走 OpenType 分支：`hb_ot_layout_substitute_start_with_digest()` 初始化并计算摘要，必要时合成类别，再调用 `plan->substitute()` 执行 GSUB 替换。两条路径互斥，决定替换表来源。

### 7. position_plan：原点转换与标记零宽处理时机

原文件 `src/hb-ot-shape.cc` L1031-1075：
```
hb_ot_position_plan (const hb_ot_shape_context_t *c)
{
  /* If the font has no GPOS and direction is forward, then when
   * zeroing mark widths, we shift the mark with it, such that the
   * mark is positioned hanging over the previous glyph.  When
   * direction is backward we don't shift and it will end up
   * hanging over the next glyph after the final reordering.
   *
   * Note: If fallback positioning happens, we don't care about
   * this as it will be overridden.
   */
  bool adjust_offsets_when_zeroing = c->plan->adjust_mark_positioning_when_zeroing &&
				     HB_DIRECTION_IS_FORWARD (c->buffer->props.direction);

  /* We change glyph origin to what GPOS expects (horizontal), apply GPOS, change it back. */

  // h_origin defaults to zero; only apply it if the font has it.
  if (c->font->has_glyph_h_origin_func () || c->font->has_glyph_h_origins_func ())
    c->font->add_glyph_h_origins (c->buffer);

  hb_ot_layout_position_start (c->font, c->buffer);

  if (c->plan->zero_marks)
    switch (c->plan->shaper->zero_width_marks)
    {
      case HB_OT_SHAPE_ZERO_WIDTH_MARKS_BY_GDEF_EARLY:
	zero_mark_widths_by_gdef (c->buffer, adjust_offsets_when_zeroing);
	break;

      default:
      case HB_OT_SHAPE_ZERO_WIDTH_MARKS_NONE:
      case HB_OT_SHAPE_ZERO_WIDTH_MARKS_BY_GDEF_LATE:
	break;
    }

  c->plan->position (c->font, c->buffer);

  if (c->plan->zero_marks)
    switch (c->plan->shaper->zero_width_marks)
    {
      case HB_OT_SHAPE_ZERO_WIDTH_MARKS_BY_GDEF_LATE:
	zero_mark_widths_by_gdef (c->buffer, adjust_offsets_when_zeroing);
	break;

      default:
```

`hb_ot_position_plan()` 先计算 `adjust_offsets_when_zeroing`：仅当计划要求在标记零宽时调整位置且方向为前向时为真，注释说明无 GPOS 的前向文本要让标记悬挂在前一字形上。GPOS 按水平原点工作，因此若字体函数提供水平原点回调就先 `add_glyph_h_origins()`。调用 `position_start()` 后，如果计划开启 `zero_marks`，按 shaper 的 `zero_width_marks` 策略在定位前或定位后调用 `zero_mark_widths_by_gdef()`：早处理在 `plan->position()` 之前，晚处理在其之后。该顺序确保 GPOS 计算与零宽策略互相配合。

### 8. hb_ot_shape_internal 的完整流水线顺序

原文件 `src/hb-ot-shape.cc` L1173-1203：
```
hb_ot_shape_internal (hb_ot_shape_context_t *c)
{
  /* Save the original direction, we use it later. */
  c->target_direction = c->buffer->props.direction;

  _hb_buffer_allocate_unicode_vars (c->buffer);

  hb_set_unicode_props (c->buffer, c->plan->map.get_global_mask ());
  hb_insert_dotted_circle (c->buffer, c->font);

  hb_form_clusters (c->buffer);

  hb_ensure_native_direction (c->buffer);

  if (c->plan->shaper->preprocess_text &&
      c->buffer->message(c->font, "start preprocess-text"))
  {
    c->plan->shaper->preprocess_text (c->plan, c->buffer, c->font);
    (void) c->buffer->message(c->font, "end preprocess-text");
  }

  hb_ot_substitute_pre (c);
  hb_ot_position (c);
  hb_ot_substitute_post (c);

  hb_propagate_flags (c->buffer);

  _hb_buffer_deallocate_unicode_vars (c->buffer);

  c->buffer->props.direction = c->target_direction;
}
```

`hb_ot_shape_internal()` 先保存原始方向到 `target_direction`；分配 Unicode 临时变量并设置 Unicode 属性；按需插入虚线圆（dotted circle）；形成簇（`hb_form_clusters()`）；确保字形串为原生方向（`hb_ensure_native_direction()`）；若 shaper 定义 `preprocess_text`，在消息包裹下执行 Hangul 等文本预处理；然后依次调用替换前阶段 `hb_ot_substitute_pre`、定位阶段 `hb_ot_position`、替换后阶段 `hb_ot_substitute_post`；传播 glyph flags；释放 Unicode 变量；最后把方向恢复为调用方原始方向。该函数是理解复杂脚本整形顺序的主干。

### 9. 归一化算法目标：选择性分解与重组

原文件 `src/hb-ot-shape-normalize.cc` L39-73：
```
 * This file exports one main function: _hb_ot_shape_normalize().
 *
 * This function closely reflects the Unicode Normalization Algorithm,
 * yet it's different.
 *
 * Each shaper specifies whether it prefers decomposed (NFD) or composed (NFC).
 * The logic however tries to use whatever the font can support.
 *
 * In general what happens is that: each grapheme is decomposed in a chain
 * of 1:2 decompositions, marks reordered, and then recomposed if desired,
 * so far it's like Unicode Normalization.  However, the decomposition and
 * recomposition only happens if the font supports the resulting characters.
 *
 * The goals are:
 *
 *   - Try to render all canonically equivalent strings similarly.  To really
 *     achieve this we have to always do the full decomposition and then
 *     selectively recompose from there.  It's kinda too expensive though, so
 *     we skip some cases.  For example, if composed is desired, we simply
 *     don't touch 1-character clusters that are supported by the font, even
 *     though their NFC may be different.
 *
 *   - When a font has a precomposed character for a sequence but the 'ccmp'
 *     feature in the font is not adequate, use the precomposed character
 *     which typically has better mark positioning.
 *
 *   - When a font does not support a combining mark, but supports it precomposed
 *     with previous base, use that.  This needs the itemizer to have this
 *     knowledge too.  We need to provide assistance to the itemizer.
 *
 *   - When a font does not support a character but supports its canonical
 *     decomposition, well, use the decomposition.
 *
 *   - The shapers can customize the compose and decompose functions to
 *     offload some of their requirements to the normalizer.  For example, the
```

文件头注释说明 `_hb_ot_shape_normalize()` 虽贴近 Unicode 归一化算法但并非简单实现：每个 shaper 指定偏好分解（NFD）还是组合（NFC），算法尽量使用字体现有支持的形式。通常每个字素按 1:2 分解链展开、重排标记，再按需要逐个重组，但分解与重组仅当字体支持结果字符时才进行。列出的目标包括：尽量让规范等价字符串得到相似渲染；当字体有预组合字符但 `ccmp` 不足时使用预组合以获更好标记定位；字体不支持组合标记但支持与基字预组合时使用预组合；不支持某字符但支持其规范分解时退而用分解；shaper 可自定义 compose/decompose 把脚本需求交给归一化器。

### 10. 归一化模式选择、回调覆盖与短路判定

原文件 `src/hb-ot-shape-normalize.cc` L288-312：
```
  hb_ot_shape_normalization_mode_t mode = plan->shaper->normalization_preference;
  if (mode == HB_OT_SHAPE_NORMALIZATION_MODE_AUTO)
  {
    if (plan->has_gpos_mark)
      // https://github.com/harfbuzz/harfbuzz/issues/653#issuecomment-423905920
      //mode = HB_OT_SHAPE_NORMALIZATION_MODE_DECOMPOSED;
      mode = HB_OT_SHAPE_NORMALIZATION_MODE_COMPOSED_DIACRITICS;
    else
      mode = HB_OT_SHAPE_NORMALIZATION_MODE_COMPOSED_DIACRITICS;
  }

  hb_ot_shape_normalize_context_t c = {
    plan,
    buffer,
    font,
    buffer->unicode,
    plan->shaper->decompose ? plan->shaper->decompose : hb_ot_shape_normalize_context_t::decompose_unicode,
    plan->shaper->compose   ? plan->shaper->compose   : hb_ot_shape_normalize_context_t::compose_unicode
  };
  c.override_decompose_and_compose (plan->shaper->decompose, plan->shaper->compose);

  bool always_short_circuit = mode == HB_OT_SHAPE_NORMALIZATION_MODE_NONE;
  bool might_short_circuit = always_short_circuit ||
			     (mode != HB_OT_SHAPE_NORMALIZATION_MODE_DECOMPOSED &&
			      mode != HB_OT_SHAPE_NORMALIZATION_MODE_COMPOSED_DIACRITICS_NO_SHORT_CIRCUIT);
```

`_hb_ot_shape_normalize()` 从 `plan->shaper->normalization_preference` 读取模式；`AUTO` 分支无论 `has_gpos_mark` 真假都落到 `COMPOSED_DIACRITICS`（源码保留了一行被注释掉的 `DECOMPOSED` 方案及 issue 链接）。随后构造归一化上下文，`decompose` 与 `compose` 字段：若 shaper 提供自定义回调就用 shaper 的，否则用 `decompose_unicode`/`compose_unicode`；第 307 行再次调用 `override_decompose_and_compose()` 安装覆盖。最后计算 `always_short_circuit`（模式为 NONE）与 `might_short_circuit`（非 DECOMPOSED 且非 COMPOSED_DIACRITICS_NO_SHORT_CIRCUIT），决定后续是否可跳过逐字素处理。

## 三、复杂脚本整形器

### 11. 阿拉伯整形特性顺序与 pause 回调

原文件 `src/hb-ot-shaper-arabic.cc` L212-236：
```
  map->add_gsub_pause (record_stch);

  map->enable_feature (HB_TAG('c','c','m','p'), F_MANUAL_ZWJ);
  map->enable_feature (HB_TAG('l','o','c','l'), F_MANUAL_ZWJ);

  map->add_gsub_pause (nullptr);

  for (unsigned int i = 0; i < ARABIC_NUM_FEATURES; i++)
  {
    bool has_fallback = plan->props.script == HB_SCRIPT_ARABIC && !FEATURE_IS_SYRIAC (arabic_features[i]);
    map->add_feature (arabic_features[i], F_MANUAL_ZWJ | (has_fallback ? F_HAS_FALLBACK : F_NONE));
    map->add_gsub_pause (nullptr);
  }
   map->add_gsub_pause (deallocate_buffer_var);

  /* Normally, Unicode says a ZWNJ means "don't ligate".  In Arabic script
   * however, it says a ZWJ should also mean "don't ligate".  So we run
   * the main ligating features as MANUAL_ZWJ. */

  map->enable_feature (HB_TAG('r','l','i','g'), F_MANUAL_ZWJ | F_HAS_FALLBACK);

  if (plan->props.script == HB_SCRIPT_ARABIC)
    map->add_gsub_pause (arabic_fallback_shape);

   map->enable_feature (HB_TAG('c','a','l','t'), F_MANUAL_ZWJ);
```

`collect_features_arabic()` 先加入 GSUB pause `record_stch`，启用带 `F_MANUAL_ZWJ` 的 `ccmp` 与 `locl`，再插入一个空 pause；随后按 `arabic_features` 顺序遍历每种形态特性，为阿拉伯脚本且非叙利亚附加特性设置 `F_HAS_FALLBACK`，统一加 `F_MANUAL_ZWJ` 并为每种特性插入 pause；之后插入释放临时变量的 pause。`rlig` 以 `F_MANUAL_ZWJ | F_HAS_FALLBACK` 启用；若脚本为阿拉伯语，再加 `arabic_fallback_shape` pause；最后启用 `calt`（manual ZWJ）。注释说明 Unicode 中 ZWNJ 表示禁止连字，但阿拉伯文里 ZWJ 也用于此意，因此主要连字特性需要手动处理 ZWJ。

### 12. arabic_joining：前后文连接状态机与 tatweel 安全标记

原文件 `src/hb-ot-shaper-arabic.cc` L302-339：
```
arabic_joining (hb_buffer_t *buffer)
{
  unsigned int count = buffer->len;
  hb_glyph_info_t *info = buffer->info;
  unsigned int prev = UINT_MAX, state = 0;

  /* Check pre-context */
  for (unsigned int i = 0; i < buffer->context_len[0]; i++)
  {
    unsigned int this_type = get_joining_type (buffer->context[0][i], buffer->unicode->general_category (buffer->context[0][i]));

    if (unlikely (this_type == JOINING_TYPE_T))
      continue;

    const arabic_state_table_entry *entry = &arabic_state_table[state][this_type];
    state = entry->next_state;
    break;
  }

  for (unsigned int i = 0; i < count; i++)
  {
    unsigned int this_type = get_joining_type (info[i].codepoint, _hb_glyph_info_get_general_category (&info[i]));

    if (unlikely (this_type == JOINING_TYPE_T)) {
      info[i].arabic_shaping_action() = NONE;
      continue;
    }

    const arabic_state_table_entry *entry = &arabic_state_table[state][this_type];

    if (entry->prev_action != NONE && prev != UINT_MAX)
    {
      info[prev].arabic_shaping_action() = entry->prev_action;
      buffer->safe_to_insert_tatweel (prev, i + 1);
    }
    else
    {
      if (prev == UINT_MAX)
```

`arabic_joining()` 用状态表为每个字形赋予阿拉伯整形动作。它先扫描 `context[0]` 前文码点，跳过类型 T（透明标记），按首个非透明类推进初始状态；随后遍历缓冲每个字形，透明类动作置为 `NONE` 并跳过；否则查 `arabic_state_table[state][this_type]`，若条目要求更新上一字形且存在 `prev`，就把动作写入 `info[prev]` 的 arabic shaping 字段并调用 `buffer->safe_to_insert_tatweel(prev, i + 1)` 标记可插入 tatweel 的安全区间；否则处理首字形的初态。状态机把上下文连接关系转成 `isol/init/medi/fina` 等特性的掩码动作。

### 13. 印度系整形在初始重排后的逐音节特性表

原文件 `src/hb-ot-shaper-indic.cc` L174-187：
```
   * These features are applied in order, one at a time, after initial_reordering,
   * constrained to the syllable.
   */
  {HB_TAG('n','u','k','t'), F_GLOBAL_MANUAL_JOINERS | F_PER_SYLLABLE},
  {HB_TAG('a','k','h','n'), F_GLOBAL_MANUAL_JOINERS | F_PER_SYLLABLE},
  {HB_TAG('r','p','h','f'),        F_MANUAL_JOINERS | F_PER_SYLLABLE},
  {HB_TAG('r','k','r','f'), F_GLOBAL_MANUAL_JOINERS | F_PER_SYLLABLE},
  {HB_TAG('p','r','e','f'),        F_MANUAL_JOINERS | F_PER_SYLLABLE},
  {HB_TAG('b','l','w','f'),        F_MANUAL_JOINERS | F_PER_SYLLABLE},
  {HB_TAG('a','b','v','f'),        F_MANUAL_JOINERS | F_PER_SYLLABLE},
  {HB_TAG('h','a','l','f'),        F_MANUAL_JOINERS | F_PER_SYLLABLE},
  {HB_TAG('p','s','t','f'),        F_MANUAL_JOINERS | F_PER_SYLLABLE},
  {HB_TAG('v','a','t','u'), F_GLOBAL_MANUAL_JOINERS | F_PER_SYLLABLE},
  {HB_TAG('c','j','c','t'), F_GLOBAL_MANUAL_JOINERS | F_PER_SYLLABLE},
```

注释说明这些特性在 `initial_reordering` 之后按顺序逐个应用，并约束在音节内；随后列出 11 个带标志的特性标签：`nukt`、`akhn`（全局手工连接符、按音节）、`rphf`、`rkrf`（按音节）、`pref`、`blwf`、`abvf`、`half`、`pstf`（手工连接符、按音节）、`vatu`、`cjct`（全局手工连接符、按音节）。逐音节与逐个特性应用意味着前一步替换结果会被后一步看到，顺序变化会改变连字与半字形组合结果；特性表也显示哪些步骤需要屏蔽 ZWJ/ZWNJ 的自动处理。

### 14. 高棉 Coeng+Ro 前置重排与 cfar 标记

原文件 `src/hb-ot-shaper-khmer.cc` L237-271：
```
     * Subscript Type 2 - The COENG + RO characters are reordered to immediately
     * before the base glyph. Then the COENG + RO characters are assigned to have
     * the 'pref' OpenType feature applied to them.
     * """
     */
    if (info[i].khmer_category() == K_Cat(H) && num_coengs < 2 && i + 1 < end)
    {
      num_coengs++;

      if (info[i + 1].khmer_category() == K_Cat(Ra))
      {
	for (unsigned int j = 0; j < 2; j++)
	  info[i + j].mask |= khmer_plan->mask_array[KHMER_PREF];

	/* Move the Coeng,Ro sequence to the start. */
	buffer->merge_clusters (start, i + 2);
	hb_glyph_info_t t0 = info[i];
	hb_glyph_info_t t1 = info[i + 1];
	memmove (&info[start + 2], &info[start], (i - start) * sizeof (info[0]));
	info[start] = t0;
	info[start + 1] = t1;

	/* Mark the subsequent stuff with 'cfar'.  Used in Khmer.
	 * Read the feature spec.
	 * This allows distinguishing the following cases with MS Khmer fonts:
	 * U+1784,U+17D2,U+179A,U+17D2,U+1782
	 * U+1784,U+17D2,U+1782,U+17D2,U+179A
	 */
	if (khmer_plan->mask_array[KHMER_CFAR])
	  for (unsigned int j = i + 2; j < end; j++)
	    info[j].mask |= khmer_plan->mask_array[KHMER_CFAR];

	num_coengs = 2; /* Done. */
      }
    }
```

本段位于 `initial_reordering_consonant_syllable()` 内。当字形类别为 H（coeng）且已处理 coeng 数小于 2、后面仍有字形，且下一个类别为 `Ra` 时，把该 coeng 与 Ra 的 mask 都或上 `KHMER_PREF`；调用 `merge_clusters(start, i + 2)` 合并簇，再用 `memmove` 把这两个字形移到音节起始位置。随后若存在 `KHMER_CFAR` 掩码，则为原本位于其后的字形加上 cfar 掩码，并把 `num_coengs` 置为 2 表示处理完成（注释解释用于区分后续两种 MS Khmer 字体用例）。否则若当前为 `VPre` 前置元音则进入左元音重排分支。

### 15. 缅甸初始重排：reph 检测与位置分类

原文件 `src/hb-ot-shaper-myanmar.cc` L182-225：
```
initial_reordering_consonant_syllable (hb_buffer_t *buffer,
				       unsigned int start, unsigned int end)
{
  hb_glyph_info_t *info = buffer->info;

  unsigned int base = end;
  bool has_reph = false;

  {
    unsigned int limit = start;
    if (start + 3 <= end &&
	info[start  ].myanmar_category() == M_Cat(Ra) &&
	info[start+1].myanmar_category() == M_Cat(As) &&
	info[start+2].myanmar_category() == M_Cat(H))
    {
      limit += 3;
      base = start;
      has_reph = true;
    }

    {
      if (!has_reph)
	base = limit;

      for (unsigned int i = limit; i < end; i++)
	if (is_consonant_myanmar (info[i]))
	{
	  base = i;
	  break;
	}
    }
  }

  /* Reorder! */
  {
    unsigned int i = start;
    for (; i < start + (has_reph ? 3 : 0); i++)
      info[i].myanmar_position() = POS_AFTER_MAIN;
    for (; i < base; i++)
      info[i].myanmar_position() = POS_PRE_C;
    if (i < end)
    {
      info[i].myanmar_position() = POS_BASE_C;
      i++;
```

`initial_reordering_consonant_syllable()` 先定位基字：若音节前三个字形依次为 `Ra`、`As`、`H`，则把 `limit` 加 3、把 `base` 设为起点并置 `has_reph = true`；否则 `base` 设为 `limit`，并从 `limit` 起找第一个缅甸辅音作为基字。之后第一轮给位置分类：存在 reph 时前三个字形标为 `POS_AFTER_MAIN`；基字前剩余字形标为 `POS_PRE_C`；基字标为 `POS_BASE_C` 并越过它。后续循环继续按类别设置 `POS_PRE_M`、`POS_PRE_C`、`POS_BELOW_C`、`POS_BEFORE_SUB` 等位置，实现缅甸文的视觉顺序。

### 16. USE 的遮罩设置与延迟分类

原文件 `src/hb-ot-shaper-use.cc` L189-210：
```
setup_masks_use (const hb_ot_shape_plan_t *plan,
		 hb_buffer_t              *buffer,
		 hb_font_t                *font HB_UNUSED)
{
  const use_shape_plan_t *use_plan = (const use_shape_plan_t *) plan->data;

  /* Do this before allocating use_category(). */
  if (use_plan->arabic_plan)
  {
    setup_masks_arabic_plan (use_plan->arabic_plan, buffer, plan->props.script);
  }

  HB_BUFFER_ALLOCATE_VAR (buffer, use_category);

  /* We cannot setup masks here.  We save information about characters
   * and setup masks later on in a pause-callback. */

  unsigned int count = buffer->len;
  hb_glyph_info_t *info = buffer->info;
  for (unsigned int i = 0; i < count; i++)
    info[i].use_category() = hb_use_get_category (info[i].codepoint);
}
```

`setup_masks_use()` 若发现 `use_plan->arabic_plan` 非空，先调用 `setup_masks_arabic_plan()` 为使用连接形式的脚本安装阿拉伯连接状态；然后分配 `use_category` 临时变量。注释强调此处不能直接设置全部掩码，先保存字符分类信息，真正的掩码在后续 pause 回调中设置。循环逐字形调用 `hb_use_get_category(codepoint)` 写入 `use_category`。这把“字符分类”和“基于音节上下文的掩码”拆成两阶段，避免在尚未完成重排前错误决定字形形态。

### 17. 希伯来归一化回调与旧字体呈现形式回退

原文件 `src/hb-ot-shaper-hebrew.cc` L35-84：
```
compose_hebrew (const hb_ot_shape_normalize_context_t *c,
		hb_codepoint_t  a,
		hb_codepoint_t  b,
		hb_codepoint_t *ab)
{
  /* Hebrew presentation-form shaping.
   * https://bugzilla.mozilla.org/show_bug.cgi?id=728866
   * Hebrew presentation forms with dagesh, for characters U+05D0..05EA;
   * Note that some letters do not have a dagesh presForm encoded.
   */
  static const hb_codepoint_t sDageshForms[0x05EAu - 0x05D0u + 1] = {
    0xFB30u, /* ALEF */
    0xFB31u, /* BET */
    0xFB32u, /* GIMEL */
    0xFB33u, /* DALET */
    0xFB34u, /* HE */
    0xFB35u, /* VAV */
    0xFB36u, /* ZAYIN */
    0x0000u, /* HET */
    0xFB38u, /* TET */
    0xFB39u, /* YOD */
    0xFB3Au, /* FINAL KAF */
    0xFB3Bu, /* KAF */
    0xFB3Cu, /* LAMED */
    0x0000u, /* FINAL MEM */
    0xFB3Eu, /* MEM */
    0x0000u, /* FINAL NUN */
    0xFB40u, /* NUN */
    0xFB41u, /* SAMEKH */
    0x0000u, /* AYIN */
    0xFB43u, /* FINAL PE */
    0xFB44u, /* PE */
    0x0000u, /* FINAL TSADI */
    0xFB46u, /* TSADI */
    0xFB47u, /* QOF */
    0xFB48u, /* RESH */
    0xFB49u, /* SHIN */
    0xFB4Au /* TAV */
  };

  bool found = (bool) c->unicode->compose (a, b, ab);

#ifdef HB_NO_OT_SHAPER_HEBREW_FALLBACK
  return found;
#endif

  if (!found && (c->plan && !c->plan->has_gpos_mark))
  {
      /* Special-case Hebrew presentation forms that are excluded from
       * standard normalization, but wanted for old fonts. */
```

`compose_hebrew()` 定义一张 `sDageshForms` 表，把 U+05D0..05EA 的希伯来字母映射到带 dagesh 的呈现形式（无对应形式的字母填 0）。函数先调用 `c->unicode->compose(a, b, ab)`；若定义了 `HB_NO_OT_SHAPER_HEBREW_FALLBACK` 直接返回结果；否则当标准组合未找到、计划存在且 `plan->has_gpos_mark` 为假时，进入旧字体呈现形式回退（源码第 81 行起及后续判断）。该回调把标准 Unicode 组合与“只在缺少 GPOS 标记定位时启用”的兼容路径区分开。

### 18. 谚文预处理：LV/LVT 形态与字体能力决策

原文件 `src/hb-ot-shaper-hangul.cc` L144-195：
```
preprocess_text_hangul (const hb_ot_shape_plan_t *plan HB_UNUSED,
			hb_buffer_t              *buffer,
			hb_font_t                *font)
{
  HB_BUFFER_ALLOCATE_VAR (buffer, hangul_shaping_feature);

  /* Hangul syllables come in two shapes: LV, and LVT.  Of those:
   *
   *   - LV can be precomposed, or decomposed.  Lets call those
   *     <LV> and <L,V>,
   *   - LVT can be fully precomposed, partially precomposed, or
   *     fully decomposed.  Ie. <LVT>, <LV,T>, or <L,V,T>.
   *
   * The composition / decomposition is mechanical.  However, not
   * all <L,V> sequences compose, and not all <LV,T> sequences
   * compose.
   *
   * Here are the specifics:
   *
   *   - <L>: U+1100..115F, U+A960..A97F
   *   - <V>: U+1160..11A7, U+D7B0..D7C7
   *   - <T>: U+11A8..11FF, U+D7CB..D7FB
   *
   *   - Only the <L,V> sequences for some of the U+11xx ranges combine.
   *   - Only <LV,T> sequences for some of the Ts in U+11xx range combine.
   *
   * Here is what we want to accomplish in this shaper:
   *
   *   - If the whole syllable can be precomposed, do that,
   *   - Otherwise, fully decompose and apply ljmo/vjmo/tjmo features.
   *   - If a valid syllable is followed by a Hangul tone mark, reorder the tone
   *     mark to precede the whole syllable - unless it is a zero-width glyph, in
   *     which case we leave it untouched, assuming it's designed to overstrike.
   *
   * That is, of the different possible syllables:
   *
   *   <L>
   *   <L,V>
   *   <L,V,T>
   *   <LV>
   *   <LVT>
   *   <LV, T>
   *
   * - <L> needs no work.
   *
   * - <LV> and <LVT> can stay the way they are if the font supports them, otherwise we
   *   should fully decompose them if font supports.
   *
   * - <L,V> and <L,V,T> we should compose if the whole thing can be composed.
   *
   * - <LV,T> we should compose if the whole thing can be composed, otherwise we should
   *   decompose.
```

`preprocess_text_hangul()` 开头注释系统说明谚文音节的两类形态：LV 可预组合或分解为 L,V；LVT 可全预组合、部分预组合或全分解。注释给出 L/V/T 的码位范围，并指出只有部分 U+11xx 范围可机械组合。算法目标是：整体可预组合时优先预组合；否则完全分解并应用 `ljmo/vjmo/tjmo` 特性；有效音节后的谚文声调标记重排到整个音节之前，但若该标记字形为零宽则保持不动以便叠印。最后列举 `<L>`、`<LV>`、`<LVT>`、`<L,V>`、`<L,V,T>`、`<LV,T>` 各种情况的实际处理原则，说明该预处理依赖字体的支持能力而非单纯 Unicode 规范。

### 19. 音节切分记录与簇保持

原文件 `src/hb-ot-shaper-syllabic.cc` L102-124：
```
/* foreach_syllable() cuts syllables longer than HB_MAX_SYLLABLE_LENGTH,
 * but the cut is computed from the current glyph positions and is not
 * recorded, so walks before and after substitutions would see different
 * pieces.  Record the cuts in syllable(), which substituted glyphs inherit:
 * cut the whole syllable starting at start into the same pieces
 * foreach_syllable() would, and give every piece but the last a serial
 * different from its neighbours.  The rest of the walk then sees pieces
 * that are not cut further.  The pieces are not syllables on their own and
 * text must not be broken between them, so also keep them in one cluster. */
void
hb_syllabic_record_cut_slow (hb_buffer_t *buffer,
			     unsigned int start,
			     unsigned int end)
{
  hb_glyph_info_t *info = buffer->info;
  unsigned int count = buffer->len;
  unsigned int syllable = info[start].syllable();
  if (end == count || info[end].syllable() != syllable)
    return; /* Not cut. */

  unsigned int syllable_end = end;
  while (syllable_end < count && info[syllable_end].syllable() == syllable)
    syllable_end++;
```

注释说明 `foreach_syllable()` 会切分超过 `HB_MAX_SYLLABLE_LENGTH` 的音节，但切分由当前字形位置计算且不被记录，导致替换前后遍历会看到不同片段。`hb_syllabic_record_cut_slow()` 把从 `start` 开始的音节按同样规则记录切分，并给除最后一段外每段分配不同于邻段的 `serial`，同时保持所有段在同一簇内（注释警告文本不能在这些片段间断开）；本段先取起始音节值，检查边界处 `info[end]` 是否仍属同一音节，若不属于则说明未切分直接返回，否则扫描同音节真实结尾。该机制稳定替换前后音节边界。

## 四、AAT、Graphite2、可变字体、COLR 与 FreeType 边界

### 20. AAT 替换：优先 morx 再回退 mort

原文件 `src/hb-aat-layout.cc` L285-328：
```
hb_aat_layout_substitute (const hb_ot_shape_plan_t *plan,
			  hb_font_t *font,
			  hb_buffer_t *buffer,
			  const hb_feature_t *features,
			  unsigned num_features)
{
  hb_aat_map_t map;
  if (num_features)
  {
    hb_aat_map_builder_t builder (font->face, plan->props);
    for (unsigned i = 0; i < num_features; i++)
      builder.add_feature (features[i]);
    builder.compile (map);
  }

  {
    auto &accel = *font->face->table.morx;
    const AAT::morx& morx = *accel.table;
    if (morx.has_data ())
    {
      AAT::hb_aat_apply_context_t c (plan, font, buffer, accel.get_blob ());
      if (!buffer->message (font, "start table morx")) return;
      c.buffer_glyph_set = accel.scratch.create_buffer_glyph_set ();
      morx.apply (&c, num_features ? map : plan->aat_map, accel);
      accel.scratch.destroy_buffer_glyph_set (c.buffer_glyph_set);
      c.buffer_glyph_set = nullptr;
      (void) buffer->message (font, "end table morx");
      return;
    }
  }

  {
    auto &accel = *font->face->table.mort;
    const AAT::mort& mort = *accel.table;
    if (mort.has_data ())
    {
      AAT::hb_aat_apply_context_t c (plan, font, buffer, accel.get_blob ());
      if (!buffer->message (font, "start table mort")) return;
      mort.apply (&c, num_features ? map : plan->aat_map, accel);
      (void) buffer->message (font, "end table mort");
      return;
    }
  }
}
```

`hb_aat_layout_substitute()` 若调用方传入用户特性，则建立 `hb_aat_map_builder_t` 逐条添加并编译成 `hb_aat_map_t`；否则使用计划里已编译的 `plan->aat_map`。先取 face 的 `morx` 加速器，若有数据则构造 `hb_aat_apply_context_t`（带 plan、font、buffer 与 accel blob），开启消息后创建 `buffer_glyph_set` 临时集合，调用 `morx.apply()`，销毁临时集合并结束消息返回；若 morx 无数据再尝试 `mort` 同样流程。也就是说同一字体同时带 morx 与 mort 时以 morx 为准，用户特性只影响本次构建的 map。

### 21. morx 链子表遍历与链头长度/数组清洗

原文件 `src/hb-aat-layout-morx-table.hh` L1327-1365：
```
    const ChainSubtable<Types> *subtable = &StructAfter<ChainSubtable<Types>> (featureZ.as_array (featureCount));
    unsigned int count = subtableCount;
    for (unsigned int i = 0; i < count; i++)
    {
      c->i = i;
      subtable->dispatch (c);
      subtable = &StructAfter<ChainSubtable<Types>> (*subtable);
    }
  }

  template <typename context_t, typename ...Ts>
  typename context_t::return_t dispatch (context_t *c, Ts&&... ds) const
  {
    const ChainSubtable<Types> *subtable = &StructAfter<ChainSubtable<Types>> (featureZ.as_array (featureCount));
    unsigned int count = subtableCount;
    for (unsigned int i = 0; i < count; i++)
    {
      typename context_t::return_t ret = subtable->dispatch (c, std::forward<Ts> (ds)...);
      if (c->stop_sublookup_iteration (ret))
	return ret;
      subtable = &StructAfter<ChainSubtable<Types>> (*subtable);
    }
    return c->default_return_value ();
  }

  bool sanitize (hb_sanitize_context_t *c, unsigned int version) const
  {
    TRACE_SANITIZE (this);
    if (!(length.sanitize (c) &&
	  hb_barrier () &&
	  length >= min_size &&
	  c->check_range (this, length)))
      return_trace (false);

    if (!c->check_array (featureZ.arrayZ, featureCount))
      return_trace (false);

    const ChainSubtable<Types> *subtable = &StructAfter<ChainSubtable<Types>> (featureZ.as_array (featureCount));
    unsigned int count = subtableCount;
```

`Chain` 的遍历模板 `dispatch()` 从 `featureZ` 数组之后定位第一个 `ChainSubtable`，按 `subtableCount` 逐个派发；若上下文要求停止子查找迭代（`stop_sublookup_iteration(ret)`）则提前返回，否则用 `StructAfter` 前进到下一个链子表。下方的 `sanitize()` 先验证 `length` 字段、屏障、`length >= min_size` 与 `c->check_range(this, length)`，确保整条链声明长度落在 blob 内；再用 `check_array` 验证 `featureZ` 有 `featureCount` 项，然后开始按 subtableCount 清洗每个子表（后续行）。chain 的声明长度与 feature 数组是 morx 多级派发的边界。

### 22. AAT 应用上下文的状态字段与缓存联合体

原文件 `src/hb-aat-layout-common.hh` L111-155：
```
struct hb_aat_apply_context_t :
       hb_dispatch_context_t<hb_aat_apply_context_t, bool, HB_DEBUG_APPLY>
{
  const char *get_name () { return "APPLY"; }
  template <typename T, typename ...Ts>
  return_t dispatch (const T &obj, Ts&&... ds)
  { return obj.apply (this, std::forward<Ts> (ds)...); }
  static return_t default_return_value () { return false; }
  bool stop_sublookup_iteration (return_t r) const { return r; }

  const hb_ot_shape_plan_t *plan;
  hb_font_t *font;
  hb_face_t *face;
  hb_buffer_t *buffer;
  hb_sanitize_context_t sanitizer;
  const ankr *ankr_table;
  const OT::GDEF &gdef;
  bool has_glyph_classes;
  const hb_sorted_vector_t<hb_aat_map_t::range_flags_t> *range_flags = nullptr;
  hb_mask_t subtable_flags = 0;
  bool buffer_is_reversed = false;
  // Caches
  bool using_buffer_glyph_set = false;
  hb_bit_set_t *buffer_glyph_set = nullptr;
  const hb_bit_set_t *first_set = nullptr;
  const hb_bit_set_t *second_set = nullptr;
  bool second_set_gates = false;
  union {
    hb_aat_class_cache_t *machine_class_cache = nullptr;
    const kern_pair_filter_t *kern_pair_filter;
  };

  /* Unused. For debug tracing only. */
  unsigned int lookup_index;

  HB_INTERNAL hb_aat_apply_context_t (const hb_ot_shape_plan_t *plan_,
				      hb_font_t *font_,
				      hb_buffer_t *buffer_,
				      hb_blob_t *blob = const_cast<hb_blob_t *> (&Null (hb_blob_t)));

  HB_INTERNAL ~hb_aat_apply_context_t ();

  HB_INTERNAL void set_ankr_table (const AAT::ankr *ankr_table_);

  void set_lookup_index (unsigned int i) { lookup_index = i; }
```

`hb_aat_apply_context_t` 保存计划、font、face、buffer、内嵌清洗器，指向 `ankr` 表与 `OT::GDEF` 的指针、`has_glyph_classes`、`range_flags` 与 `subtable_flags`、是否反向的 `buffer_is_reversed`；缓存区域有 `buffer_glyph_set`/`using_buffer_glyph_set`、`first_set`/`second_set`/`second_set_gates`，以及 `machine_class_cache` 与 `kern_pair_filter` 共用存储的 union。构造与析构、`set_ankr_table()`、`set_lookup_index()` 声明位于后面；字段显示 AAT 应用把状态机类别缓存与字距对缓存压缩在每次应用上下文内，避免跨字体重用。

### 23. Graphite2 面创建：SILF 探测与全量预载

原文件 `src/hb-graphite2.cc` L113-137：
```
hb_graphite2_face_data_t *
_hb_graphite2_shaper_face_data_create (hb_face_t *face)
{
  hb_unique_ptr_t<hb_blob_t> silf_blob (face->reference_table (HB_GRAPHITE2_TAG_SILF));
  /* Umm, we just reference the table to check whether it exists.
   * Maybe add better API for this? */
  if (!hb_blob_get_length (silf_blob))
    return nullptr;

  hb_graphite2_face_data_t *data = (hb_graphite2_face_data_t *) hb_calloc (1, sizeof (hb_graphite2_face_data_t));
  if (unlikely (!data))
    return nullptr;

  data->face = face;
  const gr_face_ops ops = {sizeof(gr_face_ops), &hb_graphite2_get_table, NULL};
  data->grface = gr_make_face_with_ops (data, &ops, gr_face_preloadAll);

  if (unlikely (!data->grface)) {
    /* data->tlist has already been populated by the callback,
     * so everything needs to be destroyed */
    _hb_graphite2_shaper_face_data_destroy (data);
    return nullptr;
  }

  return data;
```

`_hb_graphite2_shaper_face_data_create()` 先引用 `SILF` 表 blob 探测 Graphite 表是否存在，长度为 0 直接返回空；随后分配 `hb_graphite2_face_data_t` 并保存 face，构造 `gr_face_ops` 回调（只设 `hb_graphite2_get_table`，无析构回调），调用 `gr_make_face_with_ops(data, &ops, gr_face_preloadAll)`，把 `gr_face_preloadAll` 传入要求 Graphite2 预载全部所需表；若创建失败，注释说明表列表已由回调填充，需走销毁函数清理后再返回空。该桥接仅在编译期启用 Graphite2 时生效，外部引擎行为未在本地验证。

### 24. 变体元组标量计算：共享元组缓存与轴数越界

原文件 `src/hb-ot-var-common.hh` L113-160：
```
  float calculate_scalar (hb_array_t<const int> coords, unsigned int coord_count,
			   const hb_array_t<const F2DOT14> shared_tuples,
			   hb_scalar_cache_t *shared_tuple_scalar_cache = (hb_scalar_cache_t *) &Null(hb_scalar_cache_t)) const
  {
    unsigned tuple_index = tupleIndex;
    unsigned int index = tuple_index & TupleIndex::TupleIndexMask;

    /* The gvar shared-tuple cache is clamped to the 12-bit tuple-index range.
     * Only PrivatePointNumbers may accompany a cached shared-tuple index; any
     * other flag sets a bit at or above 0x1000, making this range test fail.
     */
    bool plain_shared_tuple = (tuple_index & ~TupleIndex::PrivatePointNumbers) < shared_tuple_scalar_cache->length;
    if (likely (plain_shared_tuple))
    {
      float scalar;
      if (likely (shared_tuple_scalar_cache->get (index, &scalar)))
	return scalar;
    }

    const F2DOT14 *peak_tuple;

    bool has_interm = tuple_index & TupleIndex::IntermediateRegion; // Inlined for performance

    if (unlikely (tuple_index & TupleIndex::EmbeddedPeakTuple)) // Inlined for performance
    {
      peak_tuple = get_peak_tuple (coord_count);
      shared_tuple_scalar_cache = nullptr;
    }
    else
    {
      if (unlikely ((index + 1) * coord_count > shared_tuples.length))
        return 0.f;
      peak_tuple = shared_tuples.arrayZ + (coord_count * index);

    }

    const F2DOT14 *start_tuple = nullptr;
    const F2DOT14 *end_tuple = nullptr;

    if (has_interm)
    {
      /* Intermediate regions belong to this tuple, not the shared peak. */
      shared_tuple_scalar_cache = nullptr;
      start_tuple = get_start_tuple (coord_count);
      end_tuple = get_end_tuple (coord_count);
    }

    float scalar = 1.f;
```

`TupleVariationHeader::calculate_scalar()` 解析 `tupleIndex` 中的索引与标志。若除 `PrivatePointNumbers` 外的高位全为 0，且小于共享标量缓存长度，属于普通共享元组，可先查缓存命中返回；`EmbeddedPeakTuple` 置位时从本记录内读取峰值元组并禁用共享缓存；否则按 `(index + 1) * coord_count <= shared_tuples.length` 检查共享元组范围，越界返回标量 0；`IntermediateRegion` 置位时分别读取 start/end 元组并再次禁用共享缓存。利用受检共享元组偏移与标量缓存，非法 `tupleIndex` 不会越界读取 fvar/gvar 数组，而是退化为 0 影响。

### 25. COLR 绘制上下文的递归深度、边数与预算

原文件 `src/OT/Color/COLR/COLR.hh` L84-113：
```
  hb_decycler_t glyphs_decycler;
  hb_decycler_t layers_decycler;
  int depth_left = HB_MAX_NESTING_LEVEL;
  int edge_count = HB_MAX_GRAPH_EDGE_COUNT;
  int64_t local_budget = HB_BUDGET_GLYPH;
  int64_t *budget;

  hb_paint_context_t (const void *base_,
		      hb_paint_funcs_t *funcs_,
		      void *data_,
                      hb_font_t *font_,
                      unsigned int palette_,
                      hb_color_t foreground_,
		      ItemVarStoreInstancer &instancer_) :
    base (base_),
    funcs (funcs_),
    data (data_),
    font (font_),
    palette (
#ifndef HB_NO_COLOR
	     // https://github.com/harfbuzz/harfbuzz/issues/5116
	     font->face->table.CPAL->get_palette_colors (palette_ < font->face->table.CPAL->get_palette_count () ? palette_ : 0)
#endif
    ),
    foreground (foreground_),
    instancer (instancer_),
    budget (funcs->get_budget_remaining_ptr (data))
  {
    if (!budget)
      budget = &local_budget;
```

`hb_paint_context_t` 持有两个去环器 `glyphs_decycler`/`layers_decycler`，并以 `HB_MAX_NESTING_LEVEL` 初始化 `depth_left`、以 `HB_MAX_GRAPH_EDGE_COUNT` 初始化 `edge_count`、以 `HB_BUDGET_GLYPH` 初始化本地 `local_budget`；构造函数由 `funcs->get_budget_remaining_ptr(data)` 取得外部剩余预算指针，若为空就指向本地 `local_budget`。调色板参数在 CPAL 可用时按 `palette_ < palette_count ? palette_ : 0` 夹取，避免非法调色板索引越界。该上下文是 COLR v1 渐变与图层递归绘制的限额载体。

### 26. FreeType 字形水平前进量：锁、变换与缓存

原文件 `src/hb-ft.cc` L522-560：
```
hb_ft_get_glyph_h_advances (hb_font_t* font, void* font_data,
			    unsigned count,
			    const hb_codepoint_t *first_glyph,
			    unsigned glyph_stride,
			    hb_position_t *first_advance,
			    unsigned advance_stride,
			    void *user_data HB_UNUSED)
{
  const hb_ft_font_t *ft_font = (const hb_ft_font_t *) font_data;
  _hb_ft_hb_font_check_changed (font, ft_font);

  hb_lock_t lock (ft_font->lock);
  FT_Face ft_face = ft_font->ft_face;
  int load_flags = ft_font->load_flags;
  float x_mult;
#ifdef HAVE_FT_GET_TRANSFORM
  if (ft_font->transform)
  {
    FT_Matrix matrix;
    FT_Get_Transform (ft_face, &matrix, nullptr);
    x_mult = sqrtf ((float)matrix.xx * matrix.xx + (float)matrix.xy * matrix.xy) / 65536.f;
    x_mult *= font->x_scale < 0 ? -1 : +1;
  }
  else
#endif
  {
    x_mult = font->x_scale < 0 ? -1 : +1;
  }

  for (unsigned int i = 0; i < count; i++)
  {
    hb_position_t advance;
    hb_codepoint_t glyph = *first_glyph;

    unsigned int cv;
    if (ft_font->advance_cache.get (glyph, &cv))
      advance = (hb_position_t) cv;
    else
    {
```

`hb_ft_get_glyph_h_advances()` 先调用 `_hb_ft_hb_font_check_changed()` 同步 HarfBuzz 字体与 FreeType face 状态，再获取 `ft_font->lock`；读取 FreeType face 与 `load_flags`。若启用了 `HAVE_FT_GET_TRANSFORM` 且此字体带 transform，则用 `FT_Get_Transform()` 取矩阵并按 `sqrt(xx^2+xy^2)/65536` 计算水平缩放系数，否则取 `font->x_scale` 的符号；循环中先查 `advance_cache` 命中则直接用缓存值，未命中才进入 FreeType 调用（本段在第 560 行截断）。互斥锁、变换缩放与每字形缓存说明 FreeType 路径并非线程无状态。

### 27. 无 GPOS 时的回退标记水平定位

原文件 `src/hb-ot-shape-fallback.cc` L211-254：
```
position_mark (const hb_ot_shape_plan_t *plan HB_UNUSED,
	       hb_font_t *font,
	       hb_buffer_t  *buffer,
	       hb_glyph_extents_t &base_extents,
	       unsigned int i,
	       unsigned int combining_class)
{
  hb_glyph_extents_t mark_extents;
  if (!font->get_glyph_extents (buffer->info[i].codepoint, &mark_extents))
    return;

  hb_position_t y_gap = font->y_scale / 16;

  hb_glyph_position_t &pos = buffer->pos[i];
  pos.x_offset = pos.y_offset = 0;


  /* Classes without dedicated placement are centered horizontally. */

  /* X positioning */
  switch (combining_class)
  {
    case HB_UNICODE_COMBINING_CLASS_DOUBLE_BELOW:
    case HB_UNICODE_COMBINING_CLASS_DOUBLE_ABOVE:
      if (buffer->props.direction == HB_DIRECTION_LTR) {
	pos.x_offset = hb_clamp_to<hb_position_t> ((int64_t) base_extents.x_bearing + base_extents.width -
						    mark_extents.width / 2 - mark_extents.x_bearing);
	break;
      } else if (buffer->props.direction == HB_DIRECTION_RTL) {
	pos.x_offset = hb_clamp_to<hb_position_t> ((int64_t) base_extents.x_bearing -
						    mark_extents.width / 2 - mark_extents.x_bearing);
	break;
      }
      HB_FALLTHROUGH;

    default:
    case HB_UNICODE_COMBINING_CLASS_ATTACHED_BELOW:
    case HB_UNICODE_COMBINING_CLASS_ATTACHED_ABOVE:
    case HB_UNICODE_COMBINING_CLASS_BELOW:
    case HB_UNICODE_COMBINING_CLASS_ABOVE:
      /* Center align. */
      pos.x_offset = hb_clamp_to<hb_position_t> ((int64_t) base_extents.x_bearing +
						((int64_t) base_extents.width - mark_extents.width) / 2 -
						mark_extents.x_bearing);
```

`position_mark()` 先取得标记字形 extents，失败则直接返回；令 `y_gap = font->y_scale / 16` 并清零 offsets。X 定位按组合类别分支：`DOUBLE_BELOW`/`DOUBLE_ABOVE` 在 LTR 下用 `base.x_bearing + base.width - mark.width/2 - mark.x_bearing` 对齐基字右缘，在 RTL 下用 `base.x_bearing - mark.width/2 - mark.x_bearing` 对齐左缘；其他 `ATTACHED_BELOW/ABOVE`、`BELOW/ABOVE` 与默认类别走居中公式 `base.x_bearing + (base.width - mark.width)/2 - mark.x_bearing`。所有结果用 `hb_clamp_to<hb_position_t>` 夹到 32 位范围。这是没有 GPOS 时根据轮廓盒近似摆放组合标记的机制。

### 28. 可变存储实例化时的元组轴预算与分配检查

原文件 `src/hb-ot-var-common.hh` L1142-1164：
```
        if (unlikely (num_tuple_axes > HB_VARSTORE_MAX_TUPLE_AXES)) return false;

        /* In VarData, deltas are organized in rows, convert them into
         * column(region) based tuples, resize deltas_x first */
        tuple_delta_t tuple;
        if (!tuple.deltas_x.resize_dirty  (item_count) ||
            !tuple.indices.resize_dirty  (item_count))
          return false;

        for (unsigned i = 0; i < item_count; i++)
        {
          tuple.indices.arrayZ[i] = true;
          tuple.deltas_x.arrayZ[i] = var_data.get_item_delta_fast (inner_map ? inner_map->backward (i) : i,
                                                                   r, delta_bytes, row_size);
        }

        tuple.axis_tuples = region;

        if (unlikely (!region_tuple_map.set (region_index, tuple_vars.length))) return false;
        tuple_vars.push (std::move (tuple));
      }
      return !tuple_vars.in_error ();
    }
```

在 `ItemVariationStore` 转置为列式元组的过程中，代码先检查 `num_tuple_axes > HB_VARSTORE_MAX_TUPLE_AXES`，超限直接返回 false；随后为 `tuple.deltas_x` 与 `tuple.indices` 各按 `item_count` 分配，失败返回 false；循环 `item_count` 行，把每行的 delta 通过 `var_data.get_item_delta_fast(...)` 读出并写入元组，`indices[i]` 置真；把区域轴复制到 `tuple.axis_tuples`；再用 `region_tuple_map.set(region_index, tuple_vars.length)` 登记映射并移动推入 `tuple_vars`，最后返回容器是否未出错。这是把副表行存储展开为列式元组时的求和上限与内存失败传播。
