# 拆解注释 03：回溯匹配、DFA 与 JIT 边界

本篇围绕 PCRE2 标签 `pcre2-10.50`（解引用提交 `0553d50c83f3862d5100518110f83ff7f7fe3e49`，提交日期 2026-12-14）的两个解释匹配器与一个 JIT 路径：回溯式 `pcre2_match()` 位于 `src/pcre2_match.c`，帧结构在 `src/pcre2_intmodedep.h`，匹配数据在 `src/pcre2_match_data.c`，替代型 `pcre2_dfa_match()` 位于 `src/pcre2_dfa_match.c`，JIT 编译与匹配位于 `src/pcre2_jit_compile.c`、`src/pcre2_jit_match_inc.h`、`src/pcre2_jit_misc_inc.h`。节选 28 处上游源码并逐段说明。所有路径相对归档目录 `上游原文/pcre2-10.50/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 PCRE2、CMake、Meson、Autoconf、编译器或任何依赖，未运行任何编译、匹配或测试，结论未执行、未实测。

## 一、回溯匹配入口与返回约定

### 1. `pcre2_match.c` 定义内部非错误返回 `MATCH_MATCH…

原文件 `src/pcre2_match.c` L70-103：
```
/* Non-error returns from and within the match() function. Error returns are
externally defined PCRE2_ERROR_xxx codes, which are all negative. */

#define MATCH_MATCH   1
#define MATCH_NOMATCH 0

/* Special internal returns used in the match() function. Make them
sufficiently negative to avoid the external error codes. */

#define MATCH_ACCEPT  (-999)
#define MATCH_KETRPOS (-998)
/* The next 5 must be kept together and in sequence so that a test that checks
for any one of them can use a range. */
#define MATCH_COMMIT        (-997)
#define MATCH_PRUNE         (-996)
#define MATCH_SKIP          (-995)
#define MATCH_SKIP_ARG      (-994)
#define MATCH_THEN          (-993)
#define MATCH_BACKTRACK_MAX MATCH_THEN
#define MATCH_BACKTRACK_MIN MATCH_COMMIT

STATIC_ASSERT(PCRE2_ERROR_CALLOUT_MAX < MATCH_ACCEPT, callout_max_less_than_match_accept);

/* Group frame type values. Zero means the frame is not a group frame. The
lower 16 bits are used for data (e.g. the capture number). Group frames are
used for most groups so that information about the start is easily available at
the end without having to scan back through intermediate frames (backtrack
points). */

#define GF_CAPTURE    0x00010000u
#define GF_NOCAPTURE  0x00020000u
#define GF_CONDASSERT 0x00030000u
#define GF_RECURSE    0x00040000u
#define GF_ASSERT     0x00050000u
```

`pcre2_match.c` 定义内部非错误返回 `MATCH_MATCH=1`/`MATCH_NOMATCH=0`，并用 -999..-993 表示 `MATCH_ACCEPT`、`MATCH_KETRPOS`、`MATCH_COMMIT`、`MATCH_PRUNE`、`MATCH_SKIP`、`MATCH_SKIP_ARG`、`MATCH_THEN` 等回溯控制；`STATIC_ASSERT` 要求 `PCRE2_ERROR_CALLOUT_MAX < MATCH_ACCEPT` 以免与外部负错误码冲突。`GF_CAPTURE` 等五种组帧类型放在高 16 位，低 16 位保存组号，注释说明组帧让分组结束时无需扫描中间回溯点。

### 2. `pcre2_match()` 入口签名与局部变量显示普通匹配器的输入：编译…

原文件 `src/pcre2_match.c` L7800-7828：
```
PCRE2_EXP_DEFN int PCRE2_CALL_CONVENTION
pcre2_match(const pcre2_code *code, PCRE2_SPTR subject, PCRE2_SIZE length, PCRE2_SIZE start_offset,
            uint32_t options, pcre2_match_data *match_data, pcre2_match_context *mcontext)
{
  int rc;
  const uint8_t *start_bits = NULL;
  const pcre2_real_code *re = (const pcre2_real_code *)code;
  uint32_t original_options = options;

  BOOL anchored;
  BOOL firstline;
  BOOL has_first_cu = FALSE;
  BOOL has_req_cu = FALSE;
  BOOL startline;

#if PCRE2_CODE_UNIT_WIDTH == 8
  PCRE2_SPTR memchr_found_first_cu;
  PCRE2_SPTR memchr_found_first_cu2;
#endif

  PCRE2_UCHAR first_cu = 0;
  PCRE2_UCHAR first_cu2 = 0;
  PCRE2_UCHAR req_cu = 0;
  PCRE2_UCHAR req_cu2 = 0;

  PCRE2_UCHAR null_str[1] = { 0xcd };
  PCRE2_SPTR original_subject = subject;
  PCRE2_SPTR bumpalong_limit;
  PCRE2_SPTR end_subject;
```

`pcre2_match()` 入口签名与局部变量显示普通匹配器的输入：编译代码、主题指针与长度、起始偏移、选项、匹配数据与可空匹配上下文；局部维护 `start_bits`/`first_cu`/`req_cu` 用于起始优化，`start_match`/`end_subject`/`true_end_subject` 等指针处理部分匹配、`\K` 与 offset limit，`frame_size`/`heapframes_size` 为回溯帧向量准备。注释说明若有 JIT 可执行码会在后续分流。

### 3. 入口的合理性检查依次处理 `subject == NULL && lengt…

原文件 `src/pcre2_match.c` L7861-7893：
```
  /* Plausibility checks */

  if (match_data == NULL)
    return PCRE2_ERROR_NULL;
  if (code == NULL || subject == NULL)
    return match_data->rc = PCRE2_ERROR_NULL;
  if ((options & ~PUBLIC_MATCH_OPTIONS) != 0)
    return match_data->rc = PCRE2_ERROR_BADOPTION;

  start_match = subject + start_offset;
  req_cu_ptr = start_match - 1;
  if (length == PCRE2_ZERO_TERMINATED)
  {
    length = PRIV(strlen)(subject);
  }

  true_end_subject = end_subject = subject + length;

  if (start_offset > length)
    return match_data->rc = PCRE2_ERROR_BADOFFSET;
  if (mcontext != NULL && mcontext->offset_limit != PCRE2_UNSET &&
      mcontext->offset_limit > length)
    return match_data->rc = PCRE2_ERROR_BADOFFSETLIMITVALUE;

  /* Check that the first field in the block is the magic number. */

  if (re->magic_number != MAGIC_NUMBER)
    return match_data->rc = PCRE2_ERROR_BADMAGIC;

  /* Check the code unit width. */

  if ((re->flags & PCRE2_MODE_MASK) != PCRE2_CODE_UNIT_WIDTH / 8)
    return match_data->rc = PCRE2_ERROR_BADMODE;
```

入口的合理性检查依次处理 `subject == NULL && length == 0` 的空串特例、空指针、非法选项位（BADOPTION）、`PCRE2_ZERO_TERMINATED` 长度、`start_offset > length`（BADOFFSET）、offset limit 大于长度（BADOFFSETLIMITVALUE）；随后校验 `magic_number`（BADMAGIC）与代码单元宽度（BADMODE）。失败时把错误码同时写入 `match_data->rc` 并返回，保证调用方可通过匹配数据读取最近一次结果。

### 4. 部分匹配选项与 `PCRE2_ENDANCHORED` 同时出现返回 BAD…

原文件 `src/pcre2_match.c` L7927-7955：
```
  /* Partial matching and PCRE2_ENDANCHORED are currently not allowed at the same
  time. */

  if (mb->partial != 0 && ((re->overall_options | options) & PCRE2_ENDANCHORED) != 0)
    return match_data->rc = PCRE2_ERROR_BADOPTION;

  /* It is an error to set an offset limit without setting the flag at compile
  time. */

  if (mcontext != NULL && mcontext->offset_limit != PCRE2_UNSET &&
      (re->overall_options & PCRE2_USE_OFFSET_LIMIT) == 0)
    return match_data->rc = PCRE2_ERROR_BADOFFSETLIMIT;

  /* If the match data block was previously used with PCRE2_COPY_MATCHED_SUBJECT,
  free the memory that was obtained. Set the field to NULL for match error
  cases. */

  if ((match_data->flags & PCRE2_MD_COPIED_SUBJECT) != 0)
  {
    match_data->memctl.free((void *)match_data->subject, match_data->memctl.memory_data);
    match_data->flags &= ~PCRE2_MD_COPIED_SUBJECT;
  }

  match_data->subject = NULL;
  match_data->subject_length = 0;

  /* Zero the error offset in case the first code unit is invalid UTF. */

  match_data->startchar = 0;
```

部分匹配选项与 `PCRE2_ENDANCHORED` 同时出现返回 BADOPTION；设置 offset limit 但编译模式未启用 `PCRE2_USE_OFFSET_LIMIT` 返回 BADOFFSETLIMIT。随后若 `match_data` 先前用 `PCRE2_COPY_MATCHED_SUBJECT` 保存过主题，先释放旧副本并清标志，再把 `subject`/`subject_length` 置空、`startchar` 置 0；这些清理保证 JIT 或解释器失败返回时不会留下旧主题指针。

### 5. 匹配器在 `SUPPORT_JIT` 下先判断 `re->executabl…

原文件 `src/pcre2_match.c` L7964-8040：
```
#ifdef SUPPORT_JIT
  if (re->executable_jit != NULL &&
      (options & ~(PUBLIC_JIT_MATCH_OPTIONS | PCRE2_COPY_MATCHED_SUBJECT)) == 0 &&
      PRIV(jit_check_exec)(re->executable_jit, options))
  {
    /* Prepare for JIT matching. Check a UTF string for validity unless no check
    is requested or invalid UTF can be handled. We check only the portion of the
    subject that might be be inspected during matching - from the offset minus
    the maximum lookbehind to the given length. This saves time when a small part
    of a large subject is being matched by the use of a starting offset. Note that
    the maximum lookbehind is a number of characters, not code units. */

#ifdef SUPPORT_UNICODE
    if (utf && (options & PCRE2_NO_UTF_CHECK) == 0 && !allow_invalid)
    {
      /* For 8-bit and 16-bit UTF, check that the first code unit is a valid
      character start. */

#if PCRE2_CODE_UNIT_WIDTH != 32
      if (start_match < end_subject && NOT_FIRSTCU(*start_match))
      {
        if (start_offset > 0)
          return match_data->rc = PCRE2_ERROR_BADUTFOFFSET;
#if PCRE2_CODE_UNIT_WIDTH == 8
        return match_data->rc = PCRE2_ERROR_UTF8_ERR20; // Isolated 0x80 byte
#else
        return match_data->rc = PCRE2_ERROR_UTF16_ERR3; // Isolated low surrogate
#endif
      }
#endif /* WIDTH != 32 */

      /* Move back by the maximum lookbehind, just in case it happens at the very
      start of matching. */

#if PCRE2_CODE_UNIT_WIDTH != 32
      for (unsigned int i = re->max_lookbehind; i > 0 && start_match > subject; i--)
      {
        start_match--;
        while (start_match > subject &&
#if PCRE2_CODE_UNIT_WIDTH == 8
               (*start_match & 0xc0) == 0x80)
#else /* 16-bit */
               (*start_match & 0xfc00) == 0xdc00)
#endif
          start_match--;
      }
#else  /* PCRE2_CODE_UNIT_WIDTH != 32 */

      /* In the 32-bit library, one code unit equals one character. However,
      we cannot just subtract the lookbehind and then compare pointers, because
      a very large lookbehind could create an invalid pointer. */

      if (start_offset >= re->max_lookbehind)
        start_match -= re->max_lookbehind;
      else
        start_match = subject;
#endif /* PCRE2_CODE_UNIT_WIDTH != 32 */

      /* Validate the relevant portion of the subject. Adjust the offset of an
      invalid code point to be an absolute offset in the whole string. */

      rc = PRIV(valid_utf)(start_match, length - (start_match - subject), &(match_data->startchar));
      if (rc != 0)
      {
        match_data->startchar += start_match - subject;
        return match_data->rc = rc;
      }
    }
#endif /* SUPPORT_UNICODE */

    options &= ~PCRE2_COPY_MATCHED_SUBJECT;

    rc = pcre2_jit_match(code, subject, length, start_offset, options, match_data, mcontext);
    /* JIT must be able to perform the match. */
    PCRE2_ASSERT(rc != PCRE2_ERROR_JIT_BADOPTION);

    match_data->options = original_options;
```

匹配器在 `SUPPORT_JIT` 下先判断 `re->executable_jit != NULL`、选项都在 `PUBLIC_JIT_MATCH_OPTIONS | PCRE2_COPY_MATCHED_SUBJECT` 内且 `jit_check_exec()` 对应当前部分模式有可执行函数；满足则做 UTF 预检（从起始偏移减 `max_lookbehind` 到末尾，遇到非首代码单元返回 UTF 错误或 BADUTFOFFSET），再调用 `pcre2_jit_match()`。返回后按需复制主题并恢复原始选项；不满足 JIT 条件则落入解释器路径。

## 二、回溯帧向量与资源限制

### 6. 解释器用“上下文与模式内限制取较小值”合并三项限制

原文件 `src/pcre2_match.c` L8322-8345：
```
  mb->heap_limit =
      ((mcontext->heap_limit < re->limit_heap) ? mcontext->heap_limit : re->limit_heap);

  mb->match_limit =
      (mcontext->match_limit < re->limit_match) ? mcontext->match_limit : re->limit_match;

  mb->match_limit_depth =
      (mcontext->depth_limit < re->limit_depth) ? mcontext->depth_limit : re->limit_depth;

  /* If a pattern has very many capturing parentheses, the frame size may be very
  large. Set the initial frame vector size to ensure that there are at least 10
  available frames, but enforce a minimum of START_FRAMES_SIZE. If this is
  greater than the heap limit, get as large a vector as possible. */

  heapframes_size = frame_size * START_FRAMES_COUNT;
  if (heapframes_size < START_FRAMES_SIZE)
    heapframes_size = START_FRAMES_SIZE;
  if (heapframes_size / 1024 > mb->heap_limit)
  {
    PCRE2_SIZE max_size = 1024 * mb->heap_limit;
    if (max_size < frame_size)
      return match_data->rc = PCRE2_ERROR_HEAPLIMIT;
    heapframes_size = max_size;
  }
```

解释器用“上下文与模式内限制取较小值”合并三项限制：`heap_limit`、`match_limit`、`match_limit_depth`；随后按 `offsetof(heapframe, ovector) + top_bracket*2*sizeof(PCRE2_SIZE)` 计算对齐后的 `frame_size`，初始向量大小至少 `START_FRAMES_SIZE`（20480 字节）或 10 个帧。若初始大小已超过堆上限（KiB），尝试截到 `1024*heap_limit`，连一个帧都放不下则直接返回 `PCRE2_ERROR_HEAPLIMIT`。

### 7. 若 `match_data` 中已有帧向量不够大

原文件 `src/pcre2_match.c` L8347-8368：
```
  /* If an existing frame vector in the match_data block is large enough, we can
  use it. Otherwise, free any pre-existing vector and get a new one. */

  if (match_data->heapframes_size < heapframes_size)
  {
    match_data->memctl.free(match_data->heapframes, match_data->memctl.memory_data);
    match_data->heapframes =
        match_data->memctl.malloc(heapframes_size, match_data->memctl.memory_data);
    if (match_data->heapframes == NULL)
    {
      match_data->heapframes_size = 0;
      return match_data->rc = PCRE2_ERROR_NOMEMORY;
    }

    match_data->heapframes_size = heapframes_size;
  }

  /* Write to the ovector within the first frame to mark every capture unset and
  to avoid uninitialized memory read errors when it is copied to a new frame. */

  memset((char *)(match_data->heapframes) + offsetof(heapframe, ovector), 0xff,
         frame_size - offsetof(heapframe, ovector));
```

若 `match_data` 中已有帧向量不够大，先释放旧块再按新大小 `malloc`，失败返回 `PCRE2_ERROR_NOMEMORY` 并把 `heapframes_size` 置 0；成功则记录新大小。随后把第一帧 `ovector` 起始到帧尾的区域全部填 0xff，表示所有捕获未设置，也避免未初始化内存被复制到新帧时触发读取告警。这里把匹配数据对象同时当作帧缓存复用，减少重复匹配时的分配。

### 8. `MATCH_RECURSE` 处为新的回溯点分配帧

原文件 `src/pcre2_match.c` L790-847：
```
MATCH_RECURSE:

  /* Set up a new backtracking frame. If the vector is full, get a new one,
  doubling the size, but constrained by the heap limit (which is in KiB). */

  N = (heapframe *)((char *)F + frame_size);
  if ((heapframe *)((char *)N + frame_size) >= frames_top)
  {
    heapframe *new;
    PCRE2_SIZE newsize;
    PCRE2_SIZE usedsize = (char *)N - (char *)(match_data->heapframes);

    if (match_data->heapframes_size >= PCRE2_SIZE_MAX / 2)
    {
      if (match_data->heapframes_size == PCRE2_SIZE_MAX - 1)
        return PCRE2_ERROR_NOMEMORY;
      newsize = PCRE2_SIZE_MAX - 1;
    }
    else
    {
      newsize = match_data->heapframes_size * 2;
    }

    if (newsize / 1024 >= mb->heap_limit)
    {
      PCRE2_SIZE old_size = match_data->heapframes_size / 1024;
      if (mb->heap_limit <= old_size)
      {
        return PCRE2_ERROR_HEAPLIMIT;
      }
      else
      {
        PCRE2_SIZE max_delta = 1024 * (mb->heap_limit - old_size);
        int over_bytes = match_data->heapframes_size % 1024;
        if (over_bytes)
          max_delta -= (1024 - over_bytes);
        newsize = match_data->heapframes_size + max_delta;
      }
    }

    /* With a heap limit set, the permitted additional size may not be enough for
    another frame, so do a final check. */

    if (newsize - usedsize < frame_size)
      return PCRE2_ERROR_HEAPLIMIT;
    new = match_data->memctl.malloc(newsize, match_data->memctl.memory_data);
    if (new == NULL)
      return PCRE2_ERROR_NOMEMORY;
    memcpy(new, match_data->heapframes, usedsize);

    N = (heapframe *)((char *)new + usedsize);
    F = (heapframe *)((char *)N - frame_size);

    match_data->memctl.free(match_data->heapframes, match_data->memctl.memory_data);
    match_data->heapframes = new;
    match_data->heapframes_size = newsize;
    frames_top = (heapframe *)((char *)new + newsize);
  }
```

`MATCH_RECURSE` 处为新的回溯点分配帧：`N = F + frame_size`，若再放一帧会越过 `frames_top`，则计算新大小（通常翻倍，最大到 `PCRE2_SIZE_MAX-1`），并在 `newsize/1024 >= heap_limit` 时改为只增加到堆上限，仍不够一帧则返回 `PCRE2_ERROR_HEAPLIMIT`；随后 `malloc`（失败 NOMEMORY）、复制已用部分、释放旧向量并更新指针与 `frames_top`。

### 9. 主循环开头先执行 `mb->match_call_count++ >= mb…

原文件 `src/pcre2_match.c` L915-924：
```
  /* ========================================================================= */
  /* This is the main processing loop. First check that we haven't recorded too
  many backtracks (search tree is too large), or that we haven't exceeded the
  recursive depth limit (used too many backtracking frames). If not, process the
  opcodes. */

  if (mb->match_call_count++ >= mb->match_limit)
    return PCRE2_ERROR_MATCHLIMIT;
  if (Frdepth >= mb->match_limit_depth)
    return PCRE2_ERROR_DEPTHLIMIT;
```

主循环开头先执行 `mb->match_call_count++ >= mb->match_limit`，命中返回 `PCRE2_ERROR_MATCHLIMIT`（-47）；再检查 `Frdepth >= mb->match_limit_depth`，命中返回 `PCRE2_ERROR_DEPTHLIMIT`（-53）。`match_call_count` 每进入一帧递增，近似限制回溯步数；`Frdepth` 是当前帧深度。两项检查位于所有操作码分派之前，因此对递归、重复和分支都生效。

### 10. `heapframe` 开头是需在 `RMATCH()` 间保存但不复制到新…

原文件 `src/pcre2_intmodedep.h` L916-945：
```
/* Structure for "stack" frames that are used for remembering backtracking
positions during matching. As these are used in a vector, with the ovector item
being extended, the size of the structure must be a multiple of PCRE2_SIZE. The
only way to check this at compile time is to force an error by generating an
array with a negative size. By putting this in a typedef (which is never used),
we don't generate any code when all is well. */

typedef struct heapframe {

  /* The first set of fields are variables that have to be preserved over calls
  to RMATCH(), but which do not need to be copied to new frames. */

  PCRE2_SPTR ecode;          // The current position in the pattern
  PCRE2_SIZE back_frame;     // Amount to subtract on RRETURN
  uint32_t rdepth;           // Function "recursion" depth within pcre2_match()
  uint32_t group_frame_type; // Type information for group frames
  uint8_t return_id;         // Where to go on in internal "return"
  uint8_t op;                // Processing opcode
  uint8_t byte1;             // A temporary byte to store anything
  uint8_t byte2;             // A temporary byte to store anything

  /* At this point, the structure is 32-bit aligned. On most architectures
  the alignment requirement for a pointer will ensure that the eptr field below
  is 32-bit or 64-bit aligned. However, on m68k it is fine to have a pointer
  that is 16-bit aligned, so all uint8_t members above are required for a 32
  bit alignment. */

  union {
    /* Fields for storing localized data, which
    is preserved by RMATCH() calls. */
```

`heapframe` 开头是需在 `RMATCH()` 间保存但不复制到新帧的字段：当前字节码指针 `ecode`、回退帧大小 `back_frame`、递归深度 `rdepth`、组帧类型、返回编号、当前操作码与两个临时字节；注释解释这些 uint8_t 成员用于在 m68k 等平台保证后面的指针 32 位对齐。`heapframe` 总大小必须是 `PCRE2_SIZE` 的整数倍，后面的静态断言会检查这一点。

### 11. `heapframe` 后半部分才是新帧必须从旧帧复制的状态

原文件 `src/pcre2_intmodedep.h` L1046-1067：
```
  /* The rest have to be copied from the previous frame whenever a new frame
  becomes current. The final field is specified as a large vector so that
  runtime array bound checks don't catch references to it. However, for any
  specific call to pcre2_match() the memory allocated for each frame structure
  allows for exactly the right size ovector for the number of capturing
  parentheses. (See also the comment for pcre2_real_match_data above.) */

  PCRE2_SPTR eptr;              // MUST BE FIRST
  PCRE2_SPTR start_match;       // Can be adjusted by \K
  PCRE2_SPTR mark;              // Most recent mark on the success path
  PCRE2_SPTR recurse_last_used; // Last character used at time of pattern recursion
  uint32_t current_recurse;     // Group number of current (deepest) pattern recursion
  uint32_t capture_last;        // Most recent capture
  PCRE2_SIZE last_group_offset; // Saved offset to most recent group frame
  PCRE2_SIZE offset_top;        // Offset after highest capture
  PCRE2_SIZE ovector[131072];   // Must be last in the structure
} heapframe;

/* Assert that the size of the heapframe structure is a multiple of PCRE2_SIZE.
See various comments above. */

STATIC_ASSERT((sizeof(heapframe) % sizeof(PCRE2_SIZE)) == 0, heapframe_size);
```

`heapframe` 后半部分才是新帧必须从旧帧复制的状态：`eptr` 必须是首字段，随后是 `start_match`、`mark`、`recurse_last_used`、当前递归组号、`capture_last`、`last_group_offset`、`offset_top`，末尾 `ovector[131072]` 同样只是给边界检查器的占位；实际每帧的 ovector 长度由 `top_bracket` 决定，紧挨结构后按 `frame_size` 分配。`STATIC_ASSERT` 检查结构大小为 `PCRE2_SIZE` 的倍数。

### 12. `pcre2_match_data_create()` 把 `oveccou…

原文件 `src/pcre2_match_data.c` L50-83：
```
/* A minimum of 1 is imposed on the number of ovector pairs. A maximum is also
imposed because the oveccount field in a match data block is uint16_t. */

PCRE2_EXP_DEFN pcre2_match_data *PCRE2_CALL_CONVENTION
pcre2_match_data_create(uint32_t oveccount, pcre2_general_context *gcontext)
{
  if (oveccount < 1)
    oveccount = 1;
  if (oveccount > MAX_OVECTOR_COUNT)
    oveccount = MAX_OVECTOR_COUNT;

  pcre2_match_data *yield =
      PRIV(memctl_malloc)(offsetof(pcre2_match_data, ovector) + 2 * oveccount * sizeof(PCRE2_SIZE),
                          (pcre2_memctl *)gcontext);
  if (yield == NULL)
    return NULL;

  yield->code = NULL;
  yield->subject = NULL;
  yield->mark = NULL;
  yield->heapframes = NULL;
  yield->heapframes_size = 0;
  yield->subject_length = 0;
  yield->start_offset = 0;
  yield->leftchar = 0;
  yield->rightchar = 0;
  yield->startchar = 0;
  yield->matchedby = 0;
  yield->flags = 0;
  yield->oveccount = oveccount;
  yield->options = 0;
  yield->rc = PCRE2_ERROR_FRESHMATCHDATA;
  return yield;
}
```

`pcre2_match_data_create()` 把 `oveccount` 夹在 1 到 `MAX_OVECTOR_COUNT`（65535）之间，按 `offsetof(pcre2_match_data, ovector) + 2*oveccount*sizeof(PCRE2_SIZE)` 计算分配大小；初始化 `code`/`subject`/`heapframes` 等为 NULL、`matchedby=0`、`rc=PCRE2_ERROR_FRESHMATCHDATA`（尚未被任何匹配使用）。`pcre2_match_data_create_from_pattern()` 用模式 `top_bracket+1` 作为请求对数，保证能容纳整体匹配与所有捕获组。

## 三、DFA 匹配与工作空间

### 13. 模块注释明确 `pcre2_dfa_match()` 使用“一种类似 DFA…

原文件 `src/pcre2_dfa_match.c` L42-72：
```
/* This module contains the external function pcre2_dfa_match(), which is an
alternative matching function that uses a sort of DFA algorithm (not a true
FSM). This is NOT Perl-compatible, but it has advantages in certain
applications. */


/* NOTE ABOUT PERFORMANCE: A user of this function sent some code that improved
the performance of his patterns greatly. I could not use it as it stood, as it
was not thread safe, and made assumptions about pattern sizes. Also, it caused
test 7 to loop, and test 9 to crash with a segfault.

The issue is the check for duplicate states, which is done by a simple linear
search up the state list. (Grep for "duplicate" below to find the code.) For
many patterns, there will never be many states active at one time, so a simple
linear search is fine. In patterns that have many active states, it might be a
bottleneck. The suggested code used an indexing scheme to remember which states
had previously been used for each character, and avoided the linear search when
it knew there was no chance of a duplicate. This was implemented when adding
states to the state lists.

I wrote some thread-safe, not-limited code to try something similar at the time
of checking for duplicates (instead of when adding states), using index vectors
on the stack. It did give a 13% improvement with one specially constructed
pattern for certain subject strings, but on other strings and on many of the
simpler patterns in the test suite it did worse. The major problem, I think,
was the extra time to initialize the index. This had to be done for each call
of internal_dfa_match(). (The supplied patch used a static vector, initialized
only once - I suspect this was the cause of the problems with the tests.)

Overall, I concluded that the gains in some cases did not outweigh the losses
in others, so I abandoned this code. */
```

模块注释明确 `pcre2_dfa_match()` 使用“一种类似 DFA 的算法（不是真正 FSM）”，不追求 Perl 兼容，只在特定场景有优势；作者记录了某用户提交的状态去重优化尝试，因非线程安全、假设模式大小并导致测试 7 循环、测试 9 段错误而放弃。最终实现保留按状态列表线性查重的做法，这段注释说明 DFA 状态数量与去重成本之间的权衡。

### 14. DFA 允许的公开选项比 `pcre2_match()` 少

原文件 `src/pcre2_dfa_match.c` L84-98：
```
#define PUBLIC_DFA_MATCH_OPTIONS                                                           \
  (PCRE2_ANCHORED | PCRE2_ENDANCHORED | PCRE2_NOTBOL | PCRE2_NOTEOL | PCRE2_NOTEMPTY |     \
   PCRE2_NOTEMPTY_ATSTART | PCRE2_NO_UTF_CHECK | PCRE2_PARTIAL_HARD | PCRE2_PARTIAL_SOFT | \
   PCRE2_DFA_SHORTEST | PCRE2_DFA_RESTART | PCRE2_COPY_MATCHED_SUBJECT)

/* Special internal return from internal_dfa_match(), meaning that this
(sub)pattern did not match at the current position. It is distinct from
PCRE2_ERROR_NOMATCH, so that every negative external code (including a
callout's PCRE2_ERROR_NOMATCH) can be passed straight back to the caller. Make
it sufficiently negative to avoid the external error codes; CALLOUT_RESULT()
never returns it. */

#define DFA_NOMATCH (-999)

STATIC_ASSERT(PCRE2_ERROR_CALLOUT_MAX < DFA_NOMATCH, callout_max_less_than_dfa_nomatch);
```

DFA 允许的公开选项比 `pcre2_match()` 少：含 `ANCHORED`、`ENDANCHORED`、`NOTBOL`、`NOTEOL`、`NOTEMPTY`、`NOTEMPTY_ATSTART`、`NO_UTF_CHECK`、部分匹配、`DFA_SHORTEST`、`DFA_RESTART`、`COPY_MATCHED_SUBJECT`，不含 JIT/换行相关；内部用 `DFA_NOMATCH=-999` 表示当前子模式未匹配，与外部 `PCRE2_ERROR_NOMATCH` 区分，并静态断言 callout 下限小于它。

### 15. 注释说明 10.32 前 DFA 递归调用的工作区与输出向量都在栈上

原文件 `src/pcre2_dfa_match.c` L331-360：
```
/* Before version 10.32 the recursive calls of internal_dfa_match() were passed
local working space and output vectors that were created on the stack. This has
caused issues for some patterns, especially in small-stack environments such as
Windows. A new scheme is now in use which sets up a vector on the stack, but if
this is too small, heap memory is used, up to the heap_limit. The main
parameters are all numbers of ints because the workspace is a vector of ints.

The size of the starting stack vector, DFA_START_RWS_SIZE, is in bytes, and is
defined in pcre2_internal.h so as to be available to pcre2test when it is
finding the minimum heap requirement for a match. */

#define OVEC_UNIT (sizeof(PCRE2_SIZE) / sizeof(int))

#define DFA_RECURSE_OVECTOR 1000
#define DFA_WORKSPACE_MIN   20

#define RWS_BASE_SIZE  (DFA_START_RWS_SIZE / sizeof(int)) /* Stack vector */
#define RWS_RSIZE      1000                               /* Work size for recursion */
#define RWS_OVEC_RSIZE (DFA_RECURSE_OVECTOR * OVEC_UNIT)  /* Ovector for recursion */
#define RWS_OVEC_OSIZE (2 * OVEC_UNIT)                    /* Ovector in other cases */

/* This structure is at the start of each workspace block. */

typedef struct RWS_anchor {
  struct RWS_anchor *next;
  uint32_t size; // Number of ints
  uint32_t free; // Number of ints
} RWS_anchor;

#define RWS_ANCHOR_SIZE (sizeof(RWS_anchor) / sizeof(int))
```

注释说明 10.32 前 DFA 递归调用的工作区与输出向量都在栈上，Windows 等小栈环境出过问题；新方案先给定 `DFA_START_RWS_SIZE` 字节的栈上向量，不够时按堆上限向堆申请。常量定义 `OVEC_UNIT`、`DFA_RECURSE_OVECTOR=1000`、`DFA_WORKSPACE_MIN=20`、`RWS_BASE_SIZE`、`RWS_RSIZE=1000` 与递归输出向量大小；`RWS_anchor` 是每个工作区块头，记录 `next`、`size`、`free`。

### 16. `more_workspace()` 在递归需要更多工作区时被调用

原文件 `src/pcre2_dfa_match.c` L452-514：
```
static int
more_workspace(RWS_anchor **rwsptr, unsigned int ovecsize, dfa_match_block *mb)
{
  RWS_anchor *rws = *rwsptr;
  RWS_anchor *new;
  uint32_t requested;

  PCRE2_ASSERT(ovecsize <= UINT32_MAX - RWS_RSIZE - RWS_ANCHOR_SIZE);
  requested = RWS_RSIZE + ovecsize + RWS_ANCHOR_SIZE;

  if (rws->next != NULL)
  {
    /* Although the initial block is large, and subsequent ones try to double, the
    heap limit may cause the last one to be smaller; in this case, we have already
    hit the heap limit and allocating a larger block will not be possible. */
    if (rws->next->size < requested)
      return PCRE2_ERROR_HEAPLIMIT;
    new = rws->next;
  }

  /* Sizes in the RWS_anchor blocks are in units of sizeof(int), but
  mb->heap_limit and mb->heap_used are in kibibytes. Play carefully, to avoid
  overflow. */

  else
  {
    uint32_t newsize =
        (rws->size >= (UINT32_MAX / sizeof(int)) / 2) ? UINT32_MAX / sizeof(int) : rws->size * 2;
    uint32_t newsizeK = newsize / (1024 / sizeof(int));

    /* Clamp the allocation to the remaining heap allowance with care for overflows */

    if (mb->heap_used >= mb->heap_limit)
    {
      newsize = 0;
      newsizeK = 0;
    }
    else
    {
      PCRE2_SIZE availableK = mb->heap_limit - mb->heap_used;
      /* newsize always capped at UINT32_MAX/sizeof(int), so newsizeK also capped;
      and - if availableK is smaller - then multiplication to form newsize is safe */
      if (newsizeK > availableK)
      {
        newsize = (uint32_t)(availableK * (1024 / sizeof(int)));
        newsizeK = availableK;
      }
    }

    if (newsize < requested)
      return PCRE2_ERROR_HEAPLIMIT;
    new = mb->memctl.malloc(newsize * sizeof(int), mb->memctl.memory_data);
    if (new == NULL)
      return PCRE2_ERROR_NOMEMORY;
    mb->heap_used += newsizeK;
    new->next = NULL;
    new->size = newsize;
    rws->next = new;
  }

  new->free = new->size - RWS_ANCHOR_SIZE;
  *rwsptr = new;
  return 0;
```

`more_workspace()` 在递归需要更多工作区时被调用：若已有下一块且其 `size < requested` 说明此前已触到堆上限，返回 `PCRE2_ERROR_HEAPLIMIT`；否则新块大小翻倍并受 `UINT32_MAX/sizeof(int)` 约束，还要按 KiB 换算与 `mb->heap_limit`/`heap_used` 比较，不足返回 HEAPLIMIT，`malloc` 失败返回 NOMEMORY，成功则累加 `heap_used` 并链到 `rws->next`。所有 size 以 int 为单位，换算时特意写了防溢出逻辑。

### 17. `ADD_ACTIVE`/`ADD_ACTIVE_DATA`/`ADD_NE…

原文件 `src/pcre2_dfa_match.c` L549-589：
```
#define ADD_ACTIVE(x, y)             \
  if (active_count++ < wscount)      \
  {                                  \
    next_active_state->offset = (x); \
    next_active_state->count = (y);  \
    next_active_state++;             \
  }                                  \
  else                               \
    return PCRE2_ERROR_DFA_WSSIZE

#define ADD_ACTIVE_DATA(x, y, z)     \
  if (active_count++ < wscount)      \
  {                                  \
    next_active_state->offset = (x); \
    next_active_state->count = (y);  \
    next_active_state->data = (z);   \
    next_active_state++;             \
  }                                  \
  else                               \
    return PCRE2_ERROR_DFA_WSSIZE

#define ADD_NEW(x, y)             \
  if (new_count++ < wscount)      \
  {                               \
    next_new_state->offset = (x); \
    next_new_state->count = (y);  \
    next_new_state++;             \
  }                               \
  else                            \
    return PCRE2_ERROR_DFA_WSSIZE

#define ADD_NEW_DATA(x, y, z)     \
  if (new_count++ < wscount)      \
  {                               \
    next_new_state->offset = (x); \
    next_new_state->count = (y);  \
    next_new_state->data = (z);   \
    next_new_state++;             \
  }                               \
  else                            \
    return PCRE2_ERROR_DFA_WSSIZE
```

`ADD_ACTIVE`/`ADD_ACTIVE_DATA`/`ADD_NEW`/`ADD_NEW_DATA` 四个宏向当前或下一状态列表追加 `stateblock`，每次先检查 `active_count++ < wscount` 或 `new_count++ < wscount`，不满足立即返回 `PCRE2_ERROR_DFA_WSSIZE`。这里的 `wscount` 已按每状态所需 int 数折算成列表容量；宏不检查 `malloc`，只依赖调用方提供足够工作区，因此工作区不足会直接被映射为错误码而不是扩容。

### 18. `internal_dfa_match()` 入口先做 `match_cal…

原文件 `src/pcre2_dfa_match.c` L622-645：
```
  if (mb->match_call_count++ >= mb->match_limit)
    return PCRE2_ERROR_MATCHLIMIT;
  if (rlevel++ > mb->match_limit_depth)
    return PCRE2_ERROR_DEPTHLIMIT;
  offsetcount &= (uint32_t)(-2); // Round down

  BOOL shortest = rlevel == 1 && (mb->moptions & PCRE2_DFA_SHORTEST) != 0;
  BOOL endanchored = rlevel == 1 && ((mb->moptions | mb->poptions) & PCRE2_ENDANCHORED) != 0;
  BOOL notempty = rlevel == 1 &&
                  ((mb->moptions & PCRE2_NOTEMPTY) != 0 ||
                   ((mb->moptions & PCRE2_NOTEMPTY_ATSTART) != 0 &&
                    current_subject <= start_subject + mb->start_offset));

  wscount -= 2;
  wscount = (wscount - (wscount % (INTS_PER_STATEBLOCK * 2))) / (2 * INTS_PER_STATEBLOCK);

  ctypes = mb->tables + ctypes_offset;
  lcc = mb->tables + lcc_offset;
  fcc = mb->tables + fcc_offset;

  match_count = DFA_NOMATCH; // A negative number

  active_states = (stateblock *)(workspace + 2);
  next_new_state = new_states = active_states + wscount;
```

`internal_dfa_match()` 入口先做 `match_call_count++ >= match_limit`（返回 MATCHLIMIT）与 `++rlevel > match_limit_depth`（返回 DEPTHLIMIT），再取整 `offsetcount` 为偶数；随后把 `wscount` 减去 2 并折算为每个状态列表的条目数，`active_states = workspace + 2`，`new_states = active_states + wscount`，`new_count=0`。`workspace[0..1]` 用来保存重启信息，其余空间按当前/下一状态两半划分。

### 19. 公开 `pcre2_dfa_match()` 入口先做参数检查

原文件 `src/pcre2_dfa_match.c` L3865-3905：
```
  if (length == PCRE2_ZERO_TERMINATED)
  {
    length = PRIV(strlen)(subject);
  }

  if (wscount < DFA_WORKSPACE_MIN)
  {
    rc = PCRE2_ERROR_DFA_WSSIZE;
    goto EXIT;
  }

  if (start_offset > length)
  {
    rc = PCRE2_ERROR_BADOFFSET;
    goto EXIT;
  }

  if (mcontext != NULL && mcontext->offset_limit != PCRE2_UNSET &&
      mcontext->offset_limit > length)
  {
    rc = PCRE2_ERROR_BADOFFSETLIMITVALUE;
    goto EXIT;
  }

  /* Partial matching and PCRE2_ENDANCHORED are currently not allowed at the same
  time. */

  if ((options & (PCRE2_PARTIAL_HARD | PCRE2_PARTIAL_SOFT)) != 0 &&
      ((re->overall_options | options) & PCRE2_ENDANCHORED) != 0)
  {
    rc = PCRE2_ERROR_BADOPTION;
    goto EXIT;
  }

  /* Invalid UTF support is not available for DFA matching. */

  if ((re->overall_options & PCRE2_MATCH_INVALID_UTF) != 0)
  {
    rc = PCRE2_ERROR_DFA_UINVALID_UTF;
    goto EXIT;
  }
```

公开 `pcre2_dfa_match()` 入口先做参数检查：长度为零终止时取 `strlen`；`wscount < DFA_WORKSPACE_MIN`（20）返回 `PCRE2_ERROR_DFA_WSSIZE`；`start_offset > length` 返回 BADOFFSET；offset limit 大于长度返回 BADOFFSETLIMITVALUE；部分匹配与 ENDANCHORED 同用返回 BADOPTION；启用 `PCRE2_MATCH_INVALID_UTF` 直接返回 `PCRE2_ERROR_DFA_UINVALID_UTF`，因为 DFA 不支持无效 UTF 模式；之后才校验魔数与模式宽度。

### 20. 当选项含 `PCRE2_DFA_RESTART` 时

原文件 `src/pcre2_dfa_match.c` L3946-3959：
```
  /* If restarting after a partial match, do some sanity checks on the contents
  of the workspace. The first two ints say which of the two state lists that
  follow is active, and how many states it holds. Each list has room for the
  same number of states, computed as in internal_dfa_match(). */

  if ((options & PCRE2_DFA_RESTART) != 0)
  {
    if ((workspace[0] & (-2)) != 0 || workspace[1] < 1 ||
        workspace[1] > (wscount_int - 2) / (2 * INTS_PER_STATEBLOCK))
    {
      rc = PCRE2_ERROR_DFA_BADRESTART;
      goto EXIT;
    }
  }
```

当选项含 `PCRE2_DFA_RESTART` 时，工作区前两个 int 被当作上一次部分匹配的状态描述：`workspace[0]` 只能是 0 或 1（检查 `(workspace[0] & (-2)) != 0`），`workspace[1]` 必须在 1 到按 `wscount` 折算的最大状态数之间，否则返回 `PCRE2_ERROR_DFA_BADRESTART`。这些检查防止调用方用陈旧或伪造的工作区让 DFA 从越界状态开始扫描，重启前必须原样保留上次工作区。

### 21. DFA 入口从匹配上下文读取 `callout`、`memctl`

原文件 `src/pcre2_dfa_match.c` L3993-4029：
```
  if (mcontext == NULL)
  {
    mb->callout = NULL;
    mb->memctl = re->memctl;
    mb->match_limit = PRIV(default_match_context).match_limit;
    mb->match_limit_depth = PRIV(default_match_context).depth_limit;
    mb->heap_limit = PRIV(default_match_context).heap_limit;
  }
  else
  {
    if (mcontext->offset_limit != PCRE2_UNSET)
    {
      if ((re->overall_options & PCRE2_USE_OFFSET_LIMIT) == 0)
      {
        rc = PCRE2_ERROR_BADOFFSETLIMIT;
        goto EXIT;
      }

      bumpalong_limit = subject + mcontext->offset_limit;
    }

    mb->callout = mcontext->callout;
    mb->callout_data = mcontext->callout_data;
    mb->memctl = mcontext->memctl;
    mb->match_limit = mcontext->match_limit;
    mb->match_limit_depth = mcontext->depth_limit;
    mb->heap_limit = mcontext->heap_limit;
  }

  if (mb->match_limit > re->limit_match)
    mb->match_limit = re->limit_match;

  if (mb->match_limit_depth > re->limit_depth)
    mb->match_limit_depth = re->limit_depth;

  if (mb->heap_limit > re->limit_heap)
    mb->heap_limit = re->limit_heap;
```

DFA 入口从匹配上下文读取 `callout`、`memctl`、`match_limit`、`depth_limit`、`heap_limit`，无上下文时用 `PRIV(default_match_context)` 的值；offset limit 设置了但模式未启用 `PCRE2_USE_OFFSET_LIMIT` 时返回 BADOFFSETLIMIT 并据此调整 `bumpalong_limit`。最后三项限制都按“上下文大于模式内限制则取模式值”的方式收窄，即模式开头的 `(*LIMIT_HEAP=...)` 等只能把限制变小。

## 四、JIT 编译与匹配边界

### 22. JIT 模块把除 `pcre2_jit_match` 等极少数函数外的生成器…

原文件 `src/pcre2_jit_compile.c` L98-165：
```
/* Allocate memory for the regex stack on the real machine stack.
Fast, but limited size. */
#define MACHINE_STACK_SIZE 32768

/* Growth rate for stack allocated by the OS. Should be the multiply
of page size. */
#define STACK_GROWTH_RATE 8192

/* Enable to check that the allocation could destroy temporaries. */
#if defined SLJIT_DEBUG && SLJIT_DEBUG
#define DESTROY_REGISTERS 1
#endif

/*
Short summary about the backtracking mechanism empolyed by the jit code generator:

The code generator follows the recursive nature of the PERL compatible regular
expressions. The basic blocks of regular expressions are condition checkers
whose execute different commands depending on the result of the condition check.
The relationship between the operators can be horizontal (concatenation) and
vertical (sub-expression) (See struct backtrack_common for more details).

  'ab' - 'a' and 'b' regexps are concatenated
  'a+' - 'a' is the sub-expression of the '+' operator

The condition checkers are boolean (true/false) checkers. Machine code is generated
for the checker itself and for the actions depending on the result of the checker.
The 'true' case is called as the matching path (expected path), and the other is called as
the 'backtrack' path. Branch instructions are expesive for all CPUs, so we avoid taken
branches on the matching path.

 Greedy star operator (*) :
   Matching path: match happens.
   Backtrack path: match failed.
 Non-greedy star operator (*?) :
   Matching path: no need to perform a match.
   Backtrack path: match is required.

The following example shows how the code generated for a capturing bracket
with two alternatives. Let A, B, C, D are arbirary regular expressions, and
we have the following regular expression:

   A(B|C)D

The generated code will be the following:

 A matching path
 '(' matching path (pushing arguments to the stack)
 B matching path
 ')' matching path (pushing arguments to the stack)
 D matching path
 return with successful match

 D backtrack path
 ')' backtrack path (If we arrived from "C" jump to the backtrack of "C")
 B backtrack path
 C expected path
 jump to D matching path
 C backtrack path
 A backtrack path

 Notice, that the order of backtrack code paths are the opposite of the fast
 code paths. In this way the topmost value on the stack is always belong
 to the current backtrack code path. The backtrack path must check
 whether there is a next alternative. If so, it needs to jump back to
 the matching path eventually. Otherwise it needs to clear out its own stack
 frame and continue the execution on the backtrack code paths.
*/
```

JIT 模块把除 `pcre2_jit_match` 等极少数函数外的生成器全部留在单个编译单元内，注释称这种“全合一”做法提高安全性；`MACHINE_STACK_SIZE=32768` 是机器栈上分配的固定栈块，`STACK_GROWTH_RATE=8192` 用于向 OS 申请的可增长 JIT 栈。长注释总结回溯代码生成方式：按正则树的布尔检查器生成“匹配路径”和“回溯路径”，回溯路径顺序与正向路径相反，使栈顶始终属于当前回溯点。

### 23. 生成的回溯代码在 JIT 栈空间不足时跳到 `common->stackal…

原文件 `src/pcre2_jit_compile.c` L15192-15227：
```
  /* Allocating stack, returns with PCRE2_ERROR_JIT_STACKLIMIT if fails. */
  /* This is a (really) rare case. */
  set_jumps(common->stackalloc, LABEL());
  /* RETURN_ADDR is not a saved register. */
  SLJIT_ASSERT(common->locals_size >= 2 * SSIZE_OF(sw));
  sljit_emit_op_dst(compiler, SLJIT_FAST_ENTER, SLJIT_MEM1(SLJIT_SP), LOCAL0);

  SLJIT_ASSERT(TMP1 == SLJIT_R0 && STR_PTR == SLJIT_R1);

  OP1(SLJIT_MOV, SLJIT_MEM1(SLJIT_SP), LOCAL1, STR_PTR, 0);
  OP1(SLJIT_MOV, SLJIT_R0, 0, ARGUMENTS, 0);
  OP1(SLJIT_MOV, STACK_LIMIT, 0, TMP2, 0);
  OP1(SLJIT_MOV, SLJIT_R1, 0, STACK_TOP, 0);
  OP1(SLJIT_MOV, SLJIT_R2, 0, SLJIT_IMM, STACK_GROWTH_RATE);
  OP1(SLJIT_MOV, SLJIT_R0, 0, SLJIT_MEM1(SLJIT_R0), SLJIT_OFFSETOF(jit_arguments, stack));

  sljit_emit_icall(compiler, SLJIT_CALL, SLJIT_ARGS3(W, W, W, W), SLJIT_IMM,
                   SLJIT_FUNC_ADDR(sljit_stack_resize));

  jump = CMP(SLJIT_EQUAL, SLJIT_RETURN_REG, 0, SLJIT_IMM, 0);
  OP1(SLJIT_MOV, TMP2, 0, STACK_LIMIT, 0);
  OP1(SLJIT_MOV, STACK_LIMIT, 0, SLJIT_RETURN_REG, 0);
  OP1(SLJIT_MOV, TMP1, 0, SLJIT_MEM1(SLJIT_SP), LOCAL0);
  OP1(SLJIT_MOV, STR_PTR, 0, SLJIT_MEM1(SLJIT_SP), LOCAL1);
  OP_SRC(SLJIT_FAST_RETURN, TMP1, 0);

  /* Allocation failed. */
  JUMPHERE(jump);
  /* We break the return address cache here, but this is a really rare case. */
  OP1(SLJIT_MOV, SLJIT_RETURN_REG, 0, SLJIT_IMM, PCRE2_ERROR_JIT_STACKLIMIT);
  JUMPTO(SLJIT_JUMP, common->quit_label);

  /* Call limit reached. */
  set_jumps(common->calllimit, LABEL());
  OP1(SLJIT_MOV, SLJIT_RETURN_REG, 0, SLJIT_IMM, PCRE2_ERROR_MATCHLIMIT);
  JUMPTO(SLJIT_JUMP, common->quit_label);
```

生成的回溯代码在 JIT 栈空间不足时跳到 `common->stackalloc` 标签：保存 `STR_PTR`，调用 `sljit_stack_resize()` 按 `STACK_GROWTH_RATE` 增长，返回 0 表示失败，则把返回值设为 `PCRE2_ERROR_JIT_STACKLIMIT` 并跳到 `quit_label`；成功则恢复栈限制与主题指针并快速返回。紧随其后的 `common->calllimit` 标签把达到匹配次数的返回设为 `PCRE2_ERROR_MATCHLIMIT`，说明 JIT 也复用同一个匹配计数上限。

### 24. `pcre2_jit_compile()` 允许的选项只有 `PCRE2_J…

原文件 `src/pcre2_jit_compile.c` L15416-15468：
```
#define PUBLIC_JIT_COMPILE_OPTIONS \
  (PCRE2_JIT_COMPLETE | PCRE2_JIT_PARTIAL_SOFT | PCRE2_JIT_PARTIAL_HARD | PCRE2_JIT_INVALID_UTF)

PCRE2_EXP_DEFN int PCRE2_CALL_CONVENTION
pcre2_jit_compile(pcre2_code *code, uint32_t options)
{
  pcre2_real_code *re = (pcre2_real_code *)code;
#ifdef SUPPORT_JIT
  void *exec_memory;
  executable_functions *functions;
  static int executable_allocator_is_working = -1;

  if (executable_allocator_is_working == -1)
  {
    /* Checks whether the executable allocator is working. This check
       might run multiple times in multi-threaded environments, but the
       result should not be affected by it. */
    exec_memory = SLJIT_MALLOC_EXEC(32, NULL);
    if (exec_memory != NULL)
    {
      SLJIT_FREE_EXEC(((sljit_u8 *)(exec_memory)) + SLJIT_EXEC_OFFSET(exec_memory), NULL);
      executable_allocator_is_working = 1;
    }
    else
    {
      executable_allocator_is_working = 0;
    }
  }
#endif

  if (options & PCRE2_JIT_TEST_ALLOC)
  {
    if (options != PCRE2_JIT_TEST_ALLOC)
      return PCRE2_ERROR_JIT_BADOPTION;

#ifdef SUPPORT_JIT
    return executable_allocator_is_working ? 0 : PCRE2_ERROR_NOMEMORY;
#else
    return PCRE2_ERROR_JIT_UNSUPPORTED;
#endif
  }

  if (code == NULL)
    return PCRE2_ERROR_NULL;

  if (re->magic_number != MAGIC_NUMBER)
    return PCRE2_ERROR_BADMAGIC;

  if ((re->flags & (PCRE2_CODE_UNIT_WIDTH / 8)) == 0)
    return PCRE2_ERROR_BADMODE;

  if ((options & ~PUBLIC_JIT_COMPILE_OPTIONS) != 0)
    return PCRE2_ERROR_JIT_BADOPTION;
```

`pcre2_jit_compile()` 允许的选项只有 `PCRE2_JIT_COMPLETE`、`PARTIAL_SOFT`、`PARTIAL_HARD`、`INVALID_UTF`（另加内部测试项 `PCRE2_JIT_TEST_ALLOC`）；若只传 TEST_ALLOC，则返回 0 表示可执行分配器可用，否则返回 NOMEMORY 或 JIT_UNSUPPORTED。正式调用依次校验空指针、魔数、模式宽度与选项位，然后第一次调用时用 32 字节试探可执行内存分配器是否工作，结果缓存到静态变量。

### 25. `PCRE2_JIT_INVALID_UTF` 会反向把模式的 `overa…

原文件 `src/pcre2_jit_compile.c` L15496-15564：
```
#ifdef SUPPORT_JIT
  functions = (executable_functions *)re->executable_jit;
#endif

  if ((options & PCRE2_JIT_INVALID_UTF) != 0)
  {
    if ((re->overall_options & PCRE2_MATCH_INVALID_UTF) == 0)
    {
#ifdef SUPPORT_JIT
      if (functions != NULL)
        return PCRE2_ERROR_JIT_BADOPTION;
#endif
      re->overall_options |= PCRE2_MATCH_INVALID_UTF;
    }
  }

  /* The above tests are run with and without JIT support. This means that
  PCRE2_JIT_INVALID_UTF propagates back into the regex options (ensuring
  interpreter support) even in the absence of JIT. But now, if there is no JIT
  support, give an error return. */

#ifndef SUPPORT_JIT
  return PCRE2_ERROR_JIT_BADOPTION;
#else /* SUPPORT_JIT */

  /* There is JIT support. Do the necessary. */

  if ((re->flags & PCRE2_NOJIT) != 0)
    return 0;

  if (!executable_allocator_is_working)
    return PCRE2_ERROR_NOMEMORY;

  if ((re->overall_options & PCRE2_MATCH_INVALID_UTF) != 0)
    options |= PCRE2_JIT_INVALID_UTF;

  /* Do not compile partial matching modes for patterns compiled with PCRE2_ENDANCHORED. */

  if ((re->overall_options & PCRE2_ENDANCHORED) != 0)
    options &= ~(PCRE2_JIT_PARTIAL_SOFT | PCRE2_JIT_PARTIAL_HARD);

  if ((options & PCRE2_JIT_COMPLETE) != 0 &&
      (functions == NULL || functions->executable_funcs[0] == NULL))
  {
    uint32_t excluded_options = (PCRE2_JIT_PARTIAL_SOFT | PCRE2_JIT_PARTIAL_HARD);
    int result = jit_compile(code, options & ~excluded_options);
    if (result != 0)
      return result;
  }

  if ((options & PCRE2_JIT_PARTIAL_SOFT) != 0 &&
      (functions == NULL || functions->executable_funcs[1] == NULL))
  {
    uint32_t excluded_options = (PCRE2_JIT_COMPLETE | PCRE2_JIT_PARTIAL_HARD);
    int result = jit_compile(code, options & ~excluded_options);
    if (result != 0)
      return result;
  }

  if ((options & PCRE2_JIT_PARTIAL_HARD) != 0 &&
      (functions == NULL || functions->executable_funcs[2] == NULL))
  {
    uint32_t excluded_options = (PCRE2_JIT_COMPLETE | PCRE2_JIT_PARTIAL_SOFT);
    int result = jit_compile(code, options & ~excluded_options);
    if (result != 0)
      return result;
  }

  return 0;
```

`PCRE2_JIT_INVALID_UTF` 会反向把模式的 `overall_options` 置上 `PCRE2_MATCH_INVALID_UTF`，使 JIT 失败回退解释器时仍支持无效 UTF；若模式已经编译过不支持无效 UTF 的 JIT 码则返回 JIT_BADOPTION。没有 JIT 支持的构建到此处返回 JIT_BADOPTION。启用 JIT 后遇 `PCRE2_NOJIT` 返回 0；分配器不可用返回 NOMEMORY；`PCRE2_ENDANCHORED` 会删掉部分匹配模式；最后按 COMPLETE、PARTIAL_SOFT、PARTIAL_HARD 分别编译尚未生成的模式。

### 26. `jit_machine_stack_exec()` 在 C 栈上声明 `s…

原文件 `src/pcre2_jit_match_inc.h` L53-65：
```
static SLJIT_NOINLINE int
jit_machine_stack_exec(jit_arguments *arguments, jit_function executable_func)
{
  sljit_u8 local_space[MACHINE_STACK_SIZE];
  struct sljit_stack local_stack;

  local_stack.min_start = local_space;
  local_stack.start = local_space;
  local_stack.end = local_space + MACHINE_STACK_SIZE;
  local_stack.top = local_space + MACHINE_STACK_SIZE;
  arguments->stack = &local_stack;
  return executable_func(arguments);
}
```

`jit_machine_stack_exec()` 在 C 栈上声明 `sljit_u8 local_space[MACHINE_STACK_SIZE]`（32 KiB）并构造 `sljit_stack`：`min_start`/`start` 指向数组首，`end`/`top` 指向末尾，赋给 `arguments->stack` 后调用可执行函数。未显式提供 JIT 栈时匹配走这条路径，栈空间固定且有限，深层回溯需要扩展就会触发 `sljit_stack_resize()` 或失败返回 JIT_STACKLIMIT。

### 27. `pcre2_jit_match()` 填好 `jit_arguments`…

原文件 `src/pcre2_jit_match_inc.h` L169-207：
```
  if (mcontext != NULL)
  {
    arguments.callout = mcontext->callout;
    arguments.callout_data = mcontext->callout_data;
    arguments.offset_limit = mcontext->offset_limit;
    arguments.limit_match =
        (mcontext->match_limit < re->limit_match) ? mcontext->match_limit : re->limit_match;
    if (mcontext->jit_callback != NULL)
      jit_stack = mcontext->jit_callback(mcontext->jit_callback_data);
    else
      jit_stack = (pcre2_jit_stack *)mcontext->jit_callback_data;
  }
  else
  {
    arguments.callout = NULL;
    arguments.callout_data = NULL;
    arguments.offset_limit = PCRE2_UNSET;
    arguments.limit_match = (MATCH_LIMIT < re->limit_match) ? MATCH_LIMIT : re->limit_match;
    jit_stack = NULL;
  }


  max_oveccount = functions->top_bracket;
  if (oveccount > max_oveccount)
    oveccount = max_oveccount;
  arguments.oveccount = oveccount << 1;


  convert_executable_func.executable_func = functions->executable_funcs[index];
  if (jit_stack != NULL)
  {
    arguments.stack = (struct sljit_stack *)(jit_stack->stack);
    rc = convert_executable_func.call_executable_func(&arguments);
  }
  else
  {
    rc = jit_machine_stack_exec(&arguments, convert_executable_func.call_executable_func);
  }

```

`pcre2_jit_match()` 填好 `jit_arguments`：主题起止、匹配数据、起始字符指针、mark、选项、callout、offset_limit，以及 `limit_match = min(context.match_limit, pattern.limit_match)`（无上下文时与 `MATCH_LIMIT` 比较）。若上下文给了 `jit_callback` 就调用它取 JIT 栈，否则用 `jit_callback_data` 强转的栈；`oveccount` 大于函数 `top_bracket` 时被截到该值后左移 1 作为 ovector 槽数，最后按是否有 JIT 栈选择机器栈或外部栈执行。

### 28. `pcre2_jit_stack_create(startsize, max…

原文件 `src/pcre2_jit_misc_inc.h` L139-156：
```
  if (startsize == 0 || maxsize == 0 || maxsize > SIZE_MAX - STACK_GROWTH_RATE)
    return NULL;
  if (startsize > maxsize)
    startsize = maxsize;
  startsize = (startsize + STACK_GROWTH_RATE - 1) & (size_t)(~(STACK_GROWTH_RATE - 1));
  maxsize = (maxsize + STACK_GROWTH_RATE - 1) & (size_t)(~(STACK_GROWTH_RATE - 1));

  jit_stack = PRIV(memctl_malloc)(sizeof(pcre2_real_jit_stack), (pcre2_memctl *)gcontext);
  if (jit_stack == NULL)
    return NULL;
  jit_stack->stack = sljit_allocate_stack(startsize, maxsize, &jit_stack->memctl);
  if (jit_stack->stack == NULL)
  {
    jit_stack->memctl.free(jit_stack, jit_stack->memctl.memory_data);
    return NULL;
  }

  return jit_stack;
```

`pcre2_jit_stack_create(startsize, maxsize, gcontext)` 拒绝 0 大小或 `maxsize > SIZE_MAX - STACK_GROWTH_RATE`，把 `startsize > maxsize` 规整为 `maxsize`，并把两者向上对齐到 `STACK_GROWTH_RATE`（8192）的倍数；随后申请 `pcre2_real_jit_stack` 包结构并调用 `sljit_allocate_stack()` 分配实际栈，任一步失败都会释放已分配部分并返回 NULL。JIT 栈大小由调用方控制，不在这条路径上受 `heap_limit` 约束。
