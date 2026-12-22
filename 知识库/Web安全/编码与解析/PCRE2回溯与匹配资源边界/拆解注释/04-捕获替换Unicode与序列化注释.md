# 拆解注释 04：捕获、替换、Unicode 与序列化

本篇围绕 PCRE2 标签 `pcre2-10.50`（解引用提交 `0553d50c83f3862d5100518110f83ff7f7fe3e49`，提交日期 2026-12-14）在主匹配之外的边界接口：捕获子串位于 `src/pcre2_substring.c`，后续匹配推进在 `src/pcre2_match_next.c`，模式信息在 `src/pcre2_pattern_info.c`，替换在 `src/pcre2_substitute.c`，POSIX/glob 转换在 `src/pcre2_convert.c`，UTF 校验与编码在 `src/pcre2_valid_utf.c`、`src/pcre2_ord2utf.c`，Unicode 辅助在 `src/pcre2_script_run.c`、`src/pcre2_extuni.c`、`src/pcre2_ucptables_inc.h`，换行与字符表在 `src/pcre2_newline.c`、`src/pcre2_maketables.c`，受检乘法在 `src/pcre2_chkdint.c`，序列化在 `src/pcre2_serialize.c`，堆测试文本在 `testdata/testinputheap` 与 `testdata/testoutputheap-8`。节选 24 处上游源码与测试文本并逐段说明。所有路径相对归档目录 `上游原文/pcre2-10.50/`，代码块由构建脚本按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 PCRE2、CMake、Meson、Autoconf、编译器或任何依赖，未运行任何编译、匹配或测试，结论未执行、未实测。

## 一、捕获子串、下一起点与模式信息

### 1. `pcre2_substring_copy_byname()` 先检查参数非…

原文件 `src/pcre2_substring.c` L46-107：
```
/*************************************************
*   Copy named captured string to given buffer   *
*************************************************/

/* This function copies a single captured substring into a given buffer,
identifying it by name. If the regex permits duplicate names, the first
substring that is set is chosen.

Arguments:
  match_data     points to the match data
  stringname     the name of the required substring
  buffer         where to put the substring
  sizeptr        the size of the buffer, updated to the size of the substring

Returns:         if successful: zero
                 if not successful, a negative error code:
                   (1) an error from nametable_scan()
                   (2) an error from copy_bynumber()
                   (3) PCRE2_ERROR_UNAVAILABLE: no group is in ovector
                   (4) PCRE2_ERROR_UNSET: all named groups in ovector are unset
*/

PCRE2_EXP_DEFN int PCRE2_CALL_CONVENTION
pcre2_substring_copy_byname(pcre2_match_data *match_data, PCRE2_SPTR stringname,
                            PCRE2_UCHAR *buffer, PCRE2_SIZE *sizeptr)
{
  /* Preconditions on argument values */

  PCRE2_ASSERT(match_data != NULL);
  PCRE2_ASSERT(stringname != NULL);
  PCRE2_ASSERT(sizeptr != NULL);
  PCRE2_ASSERT(*sizeptr == 0 || buffer != NULL);

  /* Preconditions on argument state */

  PCRE2_ASSERT(match_data->rc < 0 || match_data->code != NULL);

  if (match_data->matchedby == PCRE2_MATCHEDBY_DFA_INTERPRETER)
    return PCRE2_ERROR_DFA_UFUNC;

  if (match_data->rc < 0)
    return match_data->rc;

  PCRE2_SPTR first, last;
  int entrysize = pcre2_substring_nametable_scan(match_data->code, stringname, &first, &last);
  if (entrysize < 0)
    return entrysize;

  int failrc = PCRE2_ERROR_UNAVAILABLE;
  for (PCRE2_SPTR entry = first; entry <= last; entry += entrysize)
  {
    uint32_t n = GET2(entry, 0);
    if (n < match_data->oveccount)
    {
      if (match_data->ovector[n * 2] != PCRE2_UNSET)
        return pcre2_substring_copy_bynumber(match_data, n, buffer, sizeptr);
      failrc = PCRE2_ERROR_UNSET;
    }
  }

  return failrc;
}
```

`pcre2_substring_copy_byname()` 先检查参数非空，若匹配数据来自 DFA 解释器则返回 `PCRE2_ERROR_DFA_UFUNC`，若上次匹配失败则原样返回 `match_data->rc`；随后调用 `pcre2_substring_nametable_scan()` 找同名条目范围，逐个读取两位组号，只在组号小于 `oveccount` 且 `ovector[2n] != PCRE2_UNSET` 时复制。若名字存在但全部未设置返回 `PCRE2_ERROR_UNSET`，没有任何条目落入 ovector 则返回 `PCRE2_ERROR_UNAVAILABLE`。

### 2. `pcre2_next_match()` 从上次 `match_data`…

原文件 `src/pcre2_match_next.c` L95-139：
```
PCRE2_EXP_DEFN int PCRE2_CALL_CONVENTION
pcre2_next_match(pcre2_match_data *match_data, PCRE2_SIZE *pstart_offset, uint32_t *poptions)
{
  /* Preconditions on argument values */

  PCRE2_ASSERT(match_data != NULL);
  PCRE2_ASSERT(pstart_offset != NULL);
  PCRE2_ASSERT(poptions != NULL);

  /* Preconditions on argument state */

  PCRE2_ASSERT(match_data->rc < 0 || match_data->code != NULL);

  PCRE2_SIZE start_offset = match_data->start_offset;
  PCRE2_SIZE *ovector = match_data->ovector;

  /* Match error, or no match: no further iteration possible. In previous versions
  of PCRE2, we recommended that clients use a strategy which involved retrying in
  certain cases after PCRE2_ERROR_NOMATCH, but this is no longer required. */

  if (match_data->rc < 0)
    return FALSE;

  /* Match succeeded: get the start offset for the next match */

  /* Although \K can affect the position of ovector[0], there are no ways to do
  anything surprising with ovector[1], which must always be >= start_offset. */

  PCRE2_ASSERT(ovector[1] >= start_offset);

  /* Special handling for patterns which contain \K in a lookaround, which enables
  the match start to be pushed back to before the starting search offset
  (ovector[0] < start_offset) or after the match ends (ovector[0] > ovector[1]).
  This is not a problem if ovector[1] > start_offset, because in this case, we can
  just attempt the next match at ovector[1]: we are making progress, which is all
  that we require.

  However, if we have ovector[1] == start_offset, then we have a very rare case
  which must be handled specially, because it's a non-empty match which
  nonetheless fails to make progress through the subject. */

  if (ovector[0] != start_offset && ovector[1] == start_offset)
  {
    /* If the match end is at the end of the subject, we are done. */

```

`pcre2_next_match()` 从上次 `match_data` 计算下一次匹配的起始偏移与选项：若 `rc < 0` 直接返回 FALSE；成功后断言 `ovector[1] >= start_offset`，并专门处理 `\K` 出现在环视中导致 `ovector[0] < start_offset` 或 `ovector[0] > ovector[1]` 的情形；若匹配终点等于起始偏移且起点不同，则属于“非空匹配却未前进”的罕见情况，需要特殊推进。`do_bumpalong()` 负责在 UTF 模式前进整个字符、在 CRLF 换行约定下把 CRLF 当原子单位跨过。

### 3. `pcre2_pattern_info()` 当 `where == NUL…

原文件 `src/pcre2_pattern_info.c` L61-100：
```
PCRE2_EXP_DEFN int PCRE2_CALL_CONVENTION
pcre2_pattern_info(const pcre2_code *code, uint32_t what, void *where)
{
  if (where == NULL) // Requests field length
  {
    switch (what)
    {
    default:
      return PCRE2_ERROR_BADOPTION;

    case PCRE2_INFO_ALLOPTIONS:
    case PCRE2_INFO_ARGOPTIONS:
    case PCRE2_INFO_BACKREFMAX:
    case PCRE2_INFO_BSR:
    case PCRE2_INFO_CAPTURECOUNT:
    case PCRE2_INFO_DEPTHLIMIT:
    case PCRE2_INFO_EXTRAOPTIONS:
    case PCRE2_INFO_FIRSTCODETYPE:
    case PCRE2_INFO_FIRSTCODEUNIT:
    case PCRE2_INFO_HASBACKSLASHC:
    case PCRE2_INFO_HASCRORLF:
    case PCRE2_INFO_HEAPLIMIT:
    case PCRE2_INFO_JCHANGED:
    case PCRE2_INFO_LASTCODETYPE:
    case PCRE2_INFO_LASTCODEUNIT:
    case PCRE2_INFO_MATCHEMPTY:
    case PCRE2_INFO_MATCHLIMIT:
    case PCRE2_INFO_MAXLOOKBEHIND:
    case PCRE2_INFO_MINLENGTH:
    case PCRE2_INFO_NAMEENTRYSIZE:
    case PCRE2_INFO_NAMECOUNT:
    case PCRE2_INFO_NEWLINE:
      return sizeof(uint32_t);

    case PCRE2_INFO_FIRSTBITMAP:
      return sizeof(const uint8_t *);

    case PCRE2_INFO_JITSIZE:
    case PCRE2_INFO_SIZE:
    case PCRE2_INFO_FRAMESIZE:
```

`pcre2_pattern_info()` 当 `where == NULL` 时按请求返回字段长度：大多数编译信息（选项、组数、限制、首末代码单元、最小长度、名称计数、换行等）都是 `sizeof(uint32_t)`，起始位图返回指针大小，`JITSIZE`、`SIZE`、`FRAMESIZE` 等返回 `PCRE2_SIZE` 或 size_t 大小。该接口让调用方在不接触内部结构的前提下读取 `pcre2_real_code` 的优化与限额字段，也是观测模式限制的一手公开入口。

## 二、替换与模式转换

### 4. `pcre2_substitute.c` 定义 `PTR_STACK_SIZ…

原文件 `src/pcre2_substitute.c` L46-52：
```
#define PTR_STACK_SIZE 20

#define SUBSTITUTE_OPTIONS                                                          \
  (PCRE2_SUBSTITUTE_EXTENDED | PCRE2_SUBSTITUTE_GLOBAL | PCRE2_SUBSTITUTE_LITERAL | \
   PCRE2_SUBSTITUTE_MATCHED | PCRE2_SUBSTITUTE_OVERFLOW_LENGTH |                    \
   PCRE2_SUBSTITUTE_REPLACEMENT_ONLY | PCRE2_SUBSTITUTE_UNKNOWN_UNSET |             \
   PCRE2_SUBSTITUTE_UNSET_EMPTY)
```

`pcre2_substitute.c` 定义 `PTR_STACK_SIZE=20` 作为替换文本解析指针栈深度，并以 `SUBSTITUTE_OPTIONS` 列出允许的公开选项：扩展替换、全局、字面、复用上次匹配、溢出仅计算长度、只返回替换文本、忽略未知名字、未设置组按空串处理。所有其他选项位都会在 `pcre2_substitute()` 入口被拒绝，这个掩码界定了替换 API 的能力边界。

### 5. `find_text_end()` 扫描扩展替换中的 `${...}` 语法…

原文件 `src/pcre2_substitute.c` L76-115：
```
static int
find_text_end(const pcre2_code *code, PCRE2_SPTR *ptrptr, PCRE2_SPTR ptrend, BOOL last)
{
  int rc = 0;
  uint32_t nestlevel = 0;
  BOOL literal = FALSE;
  PCRE2_SPTR ptr = *ptrptr;

  for (; ptr < ptrend; ptr++)
  {
    if (literal)
    {
      if (ptr[0] == CHAR_BACKSLASH && ptr < ptrend - 1 && ptr[1] == CHAR_E)
      {
        literal = FALSE;
        ptr += 1;
      }
    }

    else if (*ptr == CHAR_RIGHT_CURLY_BRACKET)
    {
      if (nestlevel == 0)
        goto EXIT;
      nestlevel--;
    }

    else if (*ptr == CHAR_COLON && !last && nestlevel == 0)
    {
      goto EXIT;
    }

    else if (*ptr == CHAR_DOLLAR_SIGN)
    {
      if (ptr < ptrend - 1 && ptr[1] == CHAR_LEFT_CURLY_BRACKET)
      {
        nestlevel++;
        ptr += 1;
      }
    }

```

`find_text_end()` 扫描扩展替换中的 `${...}` 语法（如 `${name:+set:unset}`）：维护 `nestlevel` 处理嵌套 `${`，在顶层遇到 `}` 或（非最后段时）`:` 结束；`literal` 状态由 `\Q` 进入并在 `\E` 退出，此时不把 `${` 当嵌套；反斜杠后跟 L/l/U/u 等跳过转义字符。若扫描到文本末尾仍未闭合，返回 `PCRE2_ERROR_REPMISSINGBRACE`。这种宽松扫描只用于让替换解析找到匹配，不完整验证内部语法。

### 6. `read_name_subst()` 读取替换中的捕获组名

原文件 `src/pcre2_substitute.c` L204-250：
```
static BOOL
read_name_subst(PCRE2_SPTR *ptrptr, PCRE2_SPTR ptrend, BOOL utf, const uint8_t *ctypes)
{
  PCRE2_SPTR ptr = *ptrptr;
  PCRE2_SPTR nameptr = ptr;

  if (ptr >= ptrend) // No characters in name
    goto FAILED;

  /* We do not need to check whether the name starts with a non-digit.
  We are simply referencing names here, not defining them. */

  /* See read_name in the pcre2_compile.c for the corresponding logic
  restricting group names inside the pattern itself. */

#ifdef SUPPORT_UNICODE
  if (utf)
  {
    while (ptr < ptrend)
    {
      uint32_t c;
      GETCHAR(c, ptr);
      uint32_t type = UCD_CHARTYPE(c);
      if (type != ucp_Nd && PRIV(ucp_gentype)[type] != ucp_L && c != CHAR_UNDERSCORE)
        break;
      ptr++;
      FORWARDCHARTEST(ptr, ptrend);
    }
  }
  else
#else
  (void)utf; // Avoid compiler warning
#endif /* SUPPORT_UNICODE */

  /* Handle group names in non-UTF modes. */

  {
    while (ptr < ptrend && MAX_255(*ptr) && (ctypes[*ptr] & ctype_word) != 0)
    {
      ptr++;
    }
  }

  /* Check name length */

  if (ptr - nameptr > MAX_NAME_SIZE)
    goto FAILED;
```

`read_name_subst()` 读取替换中的捕获组名：UTF 模式下用 UCD 判断字母/数字/下划线，非 UTF 模式用 `ctypes` 的 `ctype_word`，随后检查长度超过 `MAX_NAME_SIZE` 即失败；注释强调这里只引用已存在名字，不要求首字符非数字（定义组名时才会检查）。名字最终由 `pcre2_substring_nametable_scan()` 解析，重复名字按“第一个已设置组”选取。

### 7. `pcre2_convert.c` 用 `POSIX_START_REGEX…

原文件 `src/pcre2_convert.c` L67-89：
```
/* States for POSIX processing */

enum {
  POSIX_START_REGEX,
  POSIX_ANCHORED,
  POSIX_NOT_BRACKET,
  POSIX_CLASS_NOT_STARTED,
  POSIX_CLASS_STARTING,
  POSIX_CLASS_STARTED
};

/* Macro to add a character string to the output buffer, checking for overflow. */

#define PUTCHARS(string)                       \
  do                                           \
  {                                            \
    for (const char *s = string; *s != 0; s++) \
    {                                          \
      if (p >= endp)                           \
        return PCRE2_ERROR_NOMEMORY;           \
      *p++ = *s;                               \
    }                                          \
  } while (0)
```

`pcre2_convert.c` 用 `POSIX_START_REGEX` 到 `POSIX_CLASS_STARTED` 六个状态处理 POSIX 基础正则转换，确保 `^`、`$`、括号与字符类状态正确；`PUTCHARS(string)` 宏逐字符写入输出缓冲区，每次先检查 `p >= endp`，溢出立即返回 `PCRE2_ERROR_NOMEMORY`。因为 `pcre2_pattern_convert()` 接收用户提供的输出缓冲区，宏让每个字面片段都受同一上界保护，不会写出边界。

### 8. 这里列出转换需要的静态表

原文件 `src/pcre2_convert.c` L101-138：
```
/* Literals that must be escaped: \ ? * + | . ^ $ { } [ ] ( ) */

// clang-format off
static const char *pcre2_escaped_literals =
  STR_BACKSLASH STR_QUESTION_MARK STR_ASTERISK STR_PLUS
  STR_VERTICAL_LINE STR_DOT STR_CIRCUMFLEX_ACCENT STR_DOLLAR_SIGN
  STR_LEFT_CURLY_BRACKET STR_RIGHT_CURLY_BRACKET
  STR_LEFT_SQUARE_BRACKET STR_RIGHT_SQUARE_BRACKET
  STR_LEFT_PARENTHESIS STR_RIGHT_PARENTHESIS;
// clang-format on

/* Recognized escaped metacharacters in POSIX basic patterns. */

// clang-format off
static const char *posix_meta_escapes =
  STR_LEFT_PARENTHESIS STR_RIGHT_PARENTHESIS
  STR_LEFT_CURLY_BRACKET STR_RIGHT_CURLY_BRACKET
  STR_1 STR_2 STR_3 STR_4 STR_5 STR_6 STR_7 STR_8 STR_9;
// clang-format on

/* Recognized POSIX classes, colon-separated. */

// clang-format off
static const char *posix_classes =
  STR_a STR_l STR_p STR_h STR_a STR_COLON
  STR_l STR_o STR_w STR_e STR_r STR_COLON
  STR_u STR_p STR_p STR_e STR_r STR_COLON
  STR_a STR_l STR_n STR_u STR_m STR_COLON
  STR_a STR_s STR_c STR_i STR_i STR_COLON
  STR_b STR_l STR_a STR_n STR_k STR_COLON
  STR_c STR_n STR_t STR_r STR_l STR_COLON
  STR_d STR_i STR_g STR_i STR_t STR_COLON
  STR_g STR_r STR_a STR_p STR_h STR_COLON
  STR_p STR_r STR_i STR_n STR_t STR_COLON
  STR_p STR_u STR_n STR_c STR_t STR_COLON
  STR_s STR_p STR_a STR_c STR_e STR_COLON
  STR_w STR_o STR_r STR_d STR_COLON
  STR_x STR_d STR_i STR_g STR_i STR_t STR_COLON;
```

这里列出转换需要的静态表：`pcre2_escaped_literals` 是必须转义的元字符集合 `\ ? * + | . ^ $ { } [ ] ( )`；`posix_meta_escapes` 是 POSIX 基础模式中被转义后有特殊含义的元字符（括号、花括号、数字）；`posix_classes` 列出 `alnum`、`alpha`、`ascii`、`blank`、`cntrl`、`digit`、`graph`、`print`、`punct`、`space`、`word`、`xdigit` 等可以识别的 POSIX 类名。转换器按这些表做 glob/POSIX 到 PCRE2 语法的映射。

## 三、UTF 校验、脚本与 Unicode 辅助

### 9. `PRIV(valid_utf)()` 的注释说明它可在编译或匹配开始时选择…

原文件 `src/pcre2_valid_utf.c` L92-130：
```
int
PRIV(valid_utf)(PCRE2_SPTR string, PCRE2_SIZE length, PCRE2_SIZE *erroroffset)
{
  /* ----------------- Check a UTF-8 string ----------------- */

#if PCRE2_CODE_UNIT_WIDTH == 8

  /* PCRE2 uses RFC 3629, which limits UTF-8 to encode characters between 0 and
  0x0010ffff, with no over-long encodings, and the subrange 0xd800 to 0xdfff is
  excluded. This means that valid UTF-8 characters are limited to 4 bytes.

  Long ago, PCRE versions earlier than 7.3 checked according to RFC 2279,
  allowing for values in the range 0 to 0x7fffffff, up to 6 bytes long. PCRE2
  has never accepted these forms.

  Error returns are as follows:

  PCRE2_ERROR_UTF8_ERR1   Missing 1 byte at the end of the string
  PCRE2_ERROR_UTF8_ERR2   Missing 2 bytes at the end of the string
  PCRE2_ERROR_UTF8_ERR3   Missing 3 bytes at the end of the string
  PCRE2_ERROR_UTF8_ERR4   Missing 4 bytes at the end of the string (unused)
  PCRE2_ERROR_UTF8_ERR5   Missing 5 bytes at the end of the string (unused)
  PCRE2_ERROR_UTF8_ERR6   2nd-byte's two top bits are not 0x80
  PCRE2_ERROR_UTF8_ERR7   3rd-byte's two top bits are not 0x80
  PCRE2_ERROR_UTF8_ERR8   4th-byte's two top bits are not 0x80
  PCRE2_ERROR_UTF8_ERR9   5th-byte's two top bits are not 0x80 (unused)
  PCRE2_ERROR_UTF8_ERR10  6th-byte's two top bits are not 0x80 (unused)
  PCRE2_ERROR_UTF8_ERR11  5-byte character is not permitted by RFC 3629
  PCRE2_ERROR_UTF8_ERR12  6-byte character is not permitted by RFC 3629
  PCRE2_ERROR_UTF8_ERR13  4-byte character with value > 0x10ffff is not permitted
  PCRE2_ERROR_UTF8_ERR14  3-byte character with value 0xd800-0xdfff is not permitted
  PCRE2_ERROR_UTF8_ERR15  Overlong 2-byte sequence
  PCRE2_ERROR_UTF8_ERR16  Overlong 3-byte sequence
  PCRE2_ERROR_UTF8_ERR17  Overlong 4-byte sequence
  PCRE2_ERROR_UTF8_ERR18  Overlong 5-byte sequence (unused)
  PCRE2_ERROR_UTF8_ERR19  Overlong 6-byte sequence (unused)
  PCRE2_ERROR_UTF8_ERR20  Isolated 0x80 byte (not within UTF-8 character)
  PCRE2_ERROR_UTF8_ERR21  Byte with the illegal value 0xfe or 0xff
  */
```

`PRIV(valid_utf)()` 的注释说明它可在编译或匹配开始时选择调用，提前校验后后续代码可假定字符串合法；禁用校验时遇上非法 UTF 后果未定义。8 位模式按 RFC 3629 限制为 0..0x10ffff、不含过长编码与 0xd800..0xdfff，列出 `PCRE2_ERROR_UTF8_ERR1`..`ERR21` 的语义（缺字节、续字节高位不对、5/6 字节前缀、超范围、代理区、过长、孤立 0x80、0xfe/0xff）。

### 10. 8 位校验循环逐字节读取：`c < 128` 直接跳过 ASCII

原文件 `src/pcre2_valid_utf.c` L132-156：
```
  for (PCRE2_SPTR p = string; length > 0; p++)
  {
    uint32_t c = *p;
    length--;

    if (c < 128)
      continue; // ASCII character

    if (c < 0xc0) // Isolated 10xx xxxx byte
    {
      *erroroffset = (PCRE2_SIZE)(p - string);
      return PCRE2_ERROR_UTF8_ERR20;
    }

    if (c >= 0xfe) // Invalid 0xfe or 0xff bytes
    {
      *erroroffset = (PCRE2_SIZE)(p - string);
      return PCRE2_ERROR_UTF8_ERR21;
    }

    if (c >= 0xf8) // Obsolete 5- or 6-byte prefix
    {
      *erroroffset = (PCRE2_SIZE)(p - string);
      return (c < 0xfc) ? PCRE2_ERROR_UTF8_ERR11 : PCRE2_ERROR_UTF8_ERR12;
    }
```

8 位校验循环逐字节读取：`c < 128` 直接跳过 ASCII；`0xc0 > c >= 0x80` 的孤立续字节返回 ERR20，并把 `erroroffset` 设为该字节位置；`c >= 0xfe` 返回 ERR21；`0xf8..0xfd` 是已废弃的 5/6 字节前缀，返回 ERR11 或 ERR12。然后用 `utf8_table4[c & 0x3f]` 查后续字节数 `ab`，若剩余长度不足按缺 1/2/3 字节返回 ERR1/2/3。

### 11. 校验完第二字节的高位为 10 后，按 `ab` 分支

原文件 `src/pcre2_valid_utf.c` L175-224：
```
    /* Check top bits in the second byte */

    uint32_t d = *(++p);
    if ((d & 0xc0) != 0x80)
    {
      *erroroffset = (PCRE2_SIZE)(p - string) - 1;
      return PCRE2_ERROR_UTF8_ERR6;
    }

    /* For each length, check that the remaining bytes start with the 0x80 bit
    set and not the 0x40 bit. Then check for an overlong sequence, and for the
    excluded range 0xd800 to 0xdfff. */

    switch (ab)
    {
      /* 2-byte character. No further bytes to check for 0x80. Check first byte
      for for xx00 000x (overlong sequence). */

    case 1:
      if ((c & 0x3e) == 0)
      {
        *erroroffset = (PCRE2_SIZE)(p - string) - 1;
        return PCRE2_ERROR_UTF8_ERR15;
      }

      break;

      /* 3-byte character. Check third byte for 0x80. Then check first 2 bytes
        for 1110 0000, xx0x xxxx (overlong sequence) or
            1110 1101, 1010 xxxx (0xd800 - 0xdfff) */

    case 2:
      if ((*(++p) & 0xc0) != 0x80) // Third byte
      {
        *erroroffset = (PCRE2_SIZE)(p - string) - 2;
        return PCRE2_ERROR_UTF8_ERR7;
      }

      if (c == 0xe0 && (d & 0x20) == 0)
      {
        *erroroffset = (PCRE2_SIZE)(p - string) - 2;
        return PCRE2_ERROR_UTF8_ERR16;
      }

      if (c == 0xed && d >= 0xa0)
      {
        *erroroffset = (PCRE2_SIZE)(p - string) - 2;
        return PCRE2_ERROR_UTF8_ERR14;
      }

```

校验完第二字节的高位为 10 后，按 `ab` 分支：2 字节时检查 `(c & 0x3e) == 0` 判过长（ERR15）；3 字节时检查第三字节高位（ERR7），`c == 0xe0 && (d & 0x20) == 0` 判过长（ERR16），`c == 0xed && d >= 0xa0` 判代理区（ERR14）；4 字节分支继续检查第三、四字节与上界 `0x10ffff`。每个错误都把 `erroroffset` 指向出错序列起始字节，供 `pcre2_compile()`/`pcre2_match()` 返回给调用方。

### 12. `(*script_run:...)` 的检查状态定义 `SCRIPT_UN…

原文件 `src/pcre2_script_run.c` L70-104：
```
/* These are states in the checking process. */

enum {
  SCRIPT_UNSET,       // Requirement as yet unknown
  SCRIPT_MAP,         // Bitmap contains acceptable scripts
  SCRIPT_HANPENDING,  // Have had only Han characters
  SCRIPT_HANHIRAKATA, // Expect Han or Hirikata
  SCRIPT_HANBOPOMOFO, // Expect Han or Bopomofo
  SCRIPT_HANHANGUL    // Expect Han or Hangul
};

#define UCD_MAPSIZE  (ucp_Unknown / 32 + 1)
#define FULL_MAPSIZE (ucp_Script_Count / 32 + 1)

BOOL
PRIV(script_run)(PCRE2_SPTR ptr, PCRE2_SPTR endptr, BOOL utf)
{
#ifdef SUPPORT_UNICODE
  uint32_t require_state = SCRIPT_UNSET;
  uint32_t require_map[FULL_MAPSIZE];
  uint32_t map[FULL_MAPSIZE];
  uint32_t require_digitset = 0;
  uint32_t c;

#if PCRE2_CODE_UNIT_WIDTH == 32
  (void)utf; // Avoid compiler warning
#endif

  /* Any string containing fewer than 2 characters is a valid script run. */

  if (ptr >= endptr)
    return TRUE;
  GETCHARINCTEST(c, ptr);
  if (ptr >= endptr)
    return TRUE;
```

`(*script_run:...)` 的检查状态定义 `SCRIPT_UNSET`、`SCRIPT_MAP`、`SCRIPT_HANPENDING`、`SCRIPT_HANHIRAKATA`、`SCRIPT_HANBOPOMOFO`、`SCRIPT_HANHANGUL`；少于两个字符的字符串直接返回 TRUE，随后初始化脚本位图 `require_map`。函数逐字符取 UCD 记录与脚本扩展位图，维护允许的脚本集合 `map`，并特殊处理可组合的汉字/平假名/片假名/注音/谚文以及数字集合。

### 13. 注释说明脚本组合规则

原文件 `src/pcre2_script_run.c` L114-130：
```
  /* Scan strings of two or more characters, checking the Unicode characteristics
  of each code point. There is special code for scripts that can be combined with
  characters from the Han Chinese script. This may be used in conjunction with
  four other scripts in these combinations:

  . Han with Hiragana and Katakana is allowed (for Japanese).
  . Han with Bopomofo is allowed (for Taiwanese Mandarin).
  . Han with Hangul is allowed (for Korean).

  If the first significant character's script is one of the four, the required
  script type is immediately known. However, if the first significant
  character's script is Han, we have to keep checking for a non-Han character.
  Hence the SCRIPT_HANPENDING state. */

  for (;;)
  {
    const ucd_record *ucd = GET_UCD(c);
```

注释说明脚本组合规则：Han 与 Hiragana/Katakana 允许（日语）、Han 与 Bopomofo 允许（台湾普通话）、Han 与 Hangul 允许（韩语）；若首个有效字符是这四者之一，所需脚本类型立即可知，但若首字符是 Han，则需保留 `SCRIPT_HANPENDING` 继续看后面出现的非 Han 字符。该函数只在 Unicode 支持构建中存在，否则编译阶段遇到 `(*script_run)` 会报错。

### 14. `PRIV(extuni)()` 匹配 Unicode 扩展字素序列 `\X…

原文件 `src/pcre2_extuni.c` L75-150：
```
/* NOTE: The logic contained in this function is replicated in three special-
purpose functions in the pcre2_jit_compile.c module. If the logic below is
changed, they must be kept in step so that the interpreter and the JIT have the
same behaviour.

Arguments:
  c              the first character
  eptr           pointer to next character
  check_subject  pointer to start of validated subject
  end_subject    pointer to end of subject
  utf            TRUE if in UTF mode
  xcount         pointer to count of additional characters,
                   or NULL if count not needed

Returns:         pointer after the end of the sequence
*/

PCRE2_SPTR
PRIV(extuni)(uint32_t c, PCRE2_SPTR eptr, PCRE2_SPTR check_subject, PCRE2_SPTR end_subject,
             BOOL utf, int *xcount)
{
  BOOL was_ep_ZWJ = FALSE;
  int lgb = UCD_GRAPHBREAK(c);

  while (eptr < end_subject)
  {
    int len = 1;
    if (!utf)
    {
      c = *eptr;
    }
    else
    {
      GETCHARLEN(c, eptr, len);
    }

    int rgb = UCD_GRAPHBREAK(c);
    if ((PRIV(ucp_gbtable)[lgb] & (1u << rgb)) == 0)
      break;

    /* ZWJ followed by Extended Pictographic is allowed only if the ZWJ was
    preceded by Extended Pictographic. */

    if (lgb == ucp_gbZWJ && rgb == ucp_gbExtended_Pictographic && !was_ep_ZWJ)
      break;

    /* Not breaking between Regional Indicators is allowed only if there
    are an even number of preceding RIs. */

    if (lgb == ucp_gbRegional_Indicator && rgb == ucp_gbRegional_Indicator)
    {
      int ricount = 0;
      PCRE2_SPTR bptr = eptr - 1;
      if (utf)
        BACKCHAR(bptr);

      /* bptr is pointing to the left-hand character */

      while (bptr > check_subject)
      {
        bptr--;
        if (utf)
        {
          BACKCHAR(bptr);
          GETCHAR(c, bptr);
        }
        else
        {
          c = *bptr;
        }

        if (UCD_GRAPHBREAK(c) != ucp_gbRegional_Indicator)
          break;
        ricount++;
      }

```

`PRIV(extuni)()` 匹配 Unicode 扩展字素序列 `\X`，注释强调其逻辑在 `pcre2_jit_compile.c` 有三份专用副本，修改时必须同步以免解释器与 JIT 行为不一致。循环取下一个字符的 `UCD_GRAPHBREAK` 与当前 `lgb`，查 `ucp_gbtable` 判断是否可连接；ZWJ 后只允许在 `was_ep_ZWJ` 为真时接 Extended Pictographic，Regional Indicator 之间仅在前置数量为偶数时不断开。参数 `xcount` 可返回消耗的额外字符数。

### 15. `PRIV(is_newline)()` 只在换行类型为 ANY 或 ANY…

原文件 `src/pcre2_newline.c` L59-100：
```
/* This function is called only via the IS_NEWLINE macro, which does so only
when the newline type is NLTYPE_ANY or NLTYPE_ANYCRLF. The case of a fixed
newline (NLTYPE_FIXED) is handled inline. It is guaranteed that the code unit
pointed to by ptr is less than the end of the string.

Arguments:
  ptr          pointer to possible newline
  type         the newline type
  endptr       pointer to the end of the string
  lenptr       where to return the length
  utf          TRUE if in utf mode

Returns:       TRUE or FALSE
*/

BOOL
PRIV(is_newline)(PCRE2_SPTR ptr, uint32_t type, PCRE2_SPTR endptr, uint32_t *lenptr, BOOL utf)
{
  uint32_t c;
#ifdef SUPPORT_UNICODE
  if (utf)
  {
    GETCHAR(c, ptr);
  }
  else
  {
    c = *ptr;
  }
#else
  (void)utf;
  c = *ptr;
#endif /* SUPPORT_UNICODE */

  if (type == NLTYPE_ANYCRLF)
  {
    switch (c)
    {
    case CHAR_LF:
      *lenptr = 1;
      return TRUE;

    case CHAR_CR:
```

`PRIV(is_newline)()` 只在换行类型为 ANY 或 ANYCRLF 时经 `IS_NEWLINE` 宏调用，固定换行在调用点内联处理；函数保证 `ptr` 小于串尾，UTF 模式用 `GETCHAR` 取完整字符，非 UTF 直接读字节。NLTYPE_ANYCRLF 分支只认 CR、LF（并处理 CRLF 长度为 2），其余任何字符都返回 FALSE；后续 NLTYPE_ANY 还会识别 Unicode 换行字符（NEL、LS、PS 等）。`lenptr` 返回换行序列的代码单元长度。

### 16. `PRIV(ord2utf)()` 把 Unicode 码点编码为当前宽度的…

原文件 `src/pcre2_ord2utf.c` L65-99：
```
/*************************************************
*          Convert code point to UTF             *
*************************************************/

/*
Arguments:
  cvalue     a Unicode code point, no greater than 0x10ffff
  buffer     pointer to buffer for result (at least 4, 2, or 1 code units
             for UTF-8, UTF-16, or UTF-32 respectively)

Returns:     number of code units placed in the buffer
*/

unsigned int
PRIV(ord2utf)(uint32_t cvalue, PCRE2_UCHAR *buffer)
{
  /* Convert to UTF-8 */

#if PCRE2_CODE_UNIT_WIDTH == 8
  PCRE2_ASSERT(cvalue <= MAX_UTF_CODE_POINT);

  unsigned int i;

  for (i = 0; i < 3; i++)
    if (cvalue <= (uint32_t)PRIV(utf8_table1)[i])
      break;
  buffer += i;
  for (unsigned int j = i; j != 0; j--)
  {
    *buffer-- = 0x80 | (cvalue & 0x3f);
    cvalue >>= 6;
  }

  *buffer = (PCRE2_UCHAR)(PRIV(utf8_table2)[i] | (int)cvalue);
  return i + 1;
```

`PRIV(ord2utf)()` 把 Unicode 码点编码为当前宽度的代码单元，输入要求不大于 `0x10ffff` 且缓冲区至少 4/2/1 个单元。8 位分支用 `utf8_table1` 找到长度等级 `i`，从后向前写入 `0x80 | (cvalue & 0x3f)` 的续字节，再把 `cvalue` 右移 6 位，最后写入 `utf8_table2[i] | cvalue` 首字节并返回写入长度 `i+1`；UTF-16/32 分支在后面实现。

### 17. `pcre2_ucptables_inc.h` 由 `GenerateUcp…

原文件 `src/pcre2_ucptables_inc.h` L46-70：
```
#ifdef SUPPORT_UNICODE

/* The PRIV(utt)[] table below translates Unicode property names into type and
code values. It is searched by binary chop, so must be in collating sequence of
name. Originally, the table contained pointers to the name strings in the first
field of each entry. However, that leads to a large number of relocations when
a shared library is dynamically loaded. A significant reduction is made by
putting all the names into a single, large string and using offsets instead.
All letters are lower cased, and underscores are removed, in accordance with
the "loose matching" rules that Unicode advises and Perl uses. */

// clang-format off
#define STRING_adlam0 STR_a STR_d STR_l STR_a STR_m "\0"
#define STRING_adlm0 STR_a STR_d STR_l STR_m "\0"
#define STRING_aghb0 STR_a STR_g STR_h STR_b "\0"
#define STRING_ahex0 STR_a STR_h STR_e STR_x "\0"
#define STRING_ahom0 STR_a STR_h STR_o STR_m "\0"
#define STRING_alpha0 STR_a STR_l STR_p STR_h STR_a "\0"
#define STRING_alphabetic0 STR_a STR_l STR_p STR_h STR_a STR_b STR_e STR_t STR_i STR_c "\0"
#define STRING_anatolianhieroglyphs0 STR_a STR_n STR_a STR_t STR_o STR_l STR_i STR_a STR_n STR_h STR_i STR_e STR_r STR_o STR_g STR_l STR_y STR_p STR_h STR_s "\0"
#define STRING_any0 STR_a STR_n STR_y "\0"
#define STRING_arab0 STR_a STR_r STR_a STR_b "\0"
#define STRING_arabic0 STR_a STR_r STR_a STR_b STR_i STR_c "\0"
#define STRING_armenian0 STR_a STR_r STR_m STR_e STR_n STR_i STR_a STR_n "\0"
#define STRING_armi0 STR_a STR_r STR_m STR_i "\0"
```

`pcre2_ucptables_inc.h` 由 `GenerateUcpTables.py` 自动生成，`PRIV(utt)` 表把 Unicode 属性名映射为类型与代码，按名字排序供二分查找；为减少共享库重定位，名字被拼成一个长字符串并用偏移引用，全部小写并去掉下划线，符合 Unicode 与 Perl 的 loose matching 规则。这里列出 `adlam`、`adlm`、`aghb`、`ahex`、`ahom`、`alpha`、`alphabetic`、`anatolianhieroglyphs`、`any`、`arab`、`arabic`、`armenian` 等字符串宏条目。

## 四、字符表、受检运算与序列化

### 18. `PRIV(ckd_smul)()` 是受 C23 `<stdckdint.…

原文件 `src/pcre2_chkdint.c` L54-95：
```
/*
Arguments:
  r         A pointer to PCRE2_SIZE to store the answer
  a, b      Two integers

Returns:    Bool indicating if the operation overflows

It is modeled after C23's <stdckdint.h> interface
The INT64_OR_DOUBLE type is a 64-bit integer type when available,
otherwise double. */

BOOL
PRIV(ckd_smul)(PCRE2_SIZE *r, int a, int b)
{
#ifdef HAVE_BUILTIN_MUL_OVERFLOW
  PCRE2_SIZE m;

  if (__builtin_mul_overflow(a, b, &m))
    return TRUE;

  *r = m;
#else
  INT64_OR_DOUBLE m;

  PCRE2_ASSERT(a >= 0 && b >= 0);

  m = (INT64_OR_DOUBLE)a * (INT64_OR_DOUBLE)b;

#if defined INT64_MAX || defined int64_t
  if (sizeof(m) > sizeof(*r) && m > (INT64_OR_DOUBLE)PCRE2_SIZE_MAX)
    return TRUE;
  *r = (PCRE2_SIZE)m;
#else
  if (m > PCRE2_SIZE_MAX)
    return TRUE;
  *r = m;
#endif

#endif

  return FALSE;
}
```

`PRIV(ckd_smul)()` 是受 C23 `<stdckdint.h>` 启发的受检乘法：在提供 `__builtin_mul_overflow` 的编译器上直接调用内建函数；否则要求 `a,b >= 0`，用 `INT64_OR_DOUBLE`（有 64 位整数类型时用 64 位整数，否则用 double）相乘，再判断是否超过 `PCRE2_SIZE_MAX`。返回 TRUE 表示溢出且不写输出。它被编译器的字符列表/模式大小计算等位置用于防止分配大小回绕。

### 19. `pcre2_maketables()` 按当前 locale 的 `tol…

原文件 `src/pcre2_maketables.c` L59-110：
```
/* This function builds a set of character tables for use by PCRE2 and returns
a pointer to them. They are build using the ctype functions, and consequently
their contents will depend upon the current locale setting. When compiled as
part of the library, the store is obtained via a general context malloc, if
supplied, but when PCRE2_DFTABLES is defined (when compiling the pcre2_dftables
freestanding auxiliary program) malloc() is used, and the function has a
different name so as not to clash with the prototype in pcre2.h.

Arguments:   pointers to character-transforming functions when PCRE2_DFTABLES is
             defined;
               else a PCRE2 general context or NULL
Returns:     pointer to the contiguous block of data;
               else NULL if memory allocation failed
*/

#ifdef PCRE2_DFTABLES /* Included in freestanding pcre2_dftables program */
static const uint8_t *
maketables(int (*charfn_to)(int), int (*charfn_from)(int))
{
  uint8_t *yield = (uint8_t *)malloc(TABLES_LENGTH);

#else /* Not PCRE2_DFTABLES, that is, compiling the library */
PCRE2_EXP_DEFN const uint8_t *PCRE2_CALL_CONVENTION
pcre2_maketables(pcre2_general_context *gcontext)
{
  uint8_t *yield =
      (uint8_t *)((gcontext != NULL)
                      ? gcontext->memctl.malloc(TABLES_LENGTH, gcontext->memctl.memory_data)
                      : malloc(TABLES_LENGTH));

#define charfn_to(c)   (c)
#define charfn_from(c) (c)
#endif /* PCRE2_DFTABLES */

  if (yield == NULL)
    return NULL;

  uint8_t *p = yield;

  /* First comes the lower casing table */

  for (int i = 0; i < 256; i++)
  {
    int c = charfn_from(tolower(charfn_to(i)));
    /* LCOV_EXCL_START - toupper/tolower are specified to return unsigned-char
    values or EOF in the supported locales. */
    if (c >= 256)
      c = i;
    /* LCOV_EXCL_STOP */
    *p++ = c;
  }

```

`pcre2_maketables()` 按当前 locale 的 `tolower`/`toupper` 等 ctype 函数生成 1088 字节字符表；注释说明同一源文件在定义 `PCRE2_DFTABLES` 时被 `pcre2_dftables.c` 当作独立工具编译，使用 `malloc` 且函数名不同以免冲突。开头先按 256 项生成小写映射表（clamp 超过 255 的返回值），之后依次生成翻转大小写、类位图（cbits）与 ctypes 表；表内容依赖 locale，这是构建默认表与运行期 `pcre2_maketables()` 结果可能不同的根源。

### 20. 序列化数据头部用魔数 `SERIALIZED_DATA_MAGIC=0x50…

原文件 `src/pcre2_serialize.c` L50-60：
```
/* Magic number to provide a small check against being handed junk. */

#define SERIALIZED_DATA_MAGIC 0x50523253u

/* Deserialization is limited to the current PCRE version and
character width. */

#define SERIALIZED_DATA_VERSION ((PCRE2_MAJOR) | ((PCRE2_MINOR) << 16))

#define SERIALIZED_DATA_CONFIG \
  (sizeof(PCRE2_UCHAR) | ((sizeof(void *)) << 8) | ((sizeof(PCRE2_SIZE)) << 16))
```

序列化数据头部用魔数 `SERIALIZED_DATA_MAGIC=0x50523253`（ASCII “PR2S”）、版本 `PCRE2_MAJOR | (PCRE2_MINOR << 16)` 与配置 `sizeof(PCRE2_UCHAR) | sizeof(void*)<<8 | sizeof(PCRE2_SIZE)<<16`。三个字段共同限定只能在同一 PCRE2 版本、同一代码单元宽度、同一指针宽度与 `PCRE2_SIZE` 类型的环境中解码；注释说明反序列化限制在“当前 PCRE 版本与字符宽度”，跨环境必须重新编译模式。

### 21. `pcre2_serialize_encode()` 先遍历模式数组

原文件 `src/pcre2_serialize.c` L88-155：
```
  /* Compute total size. */
  PCRE2_SIZE total_size = sizeof(pcre2_serialized_data) + TABLES_LENGTH;
  const uint8_t *tables = NULL;

  for (int32_t i = 0; i < number_of_codes; i++)
  {
    if (codes[i] == NULL)
      return PCRE2_ERROR_NULL;
    const pcre2_code *re = (const pcre2_code *)(codes[i]);
    if (re->magic_number != MAGIC_NUMBER)
      return PCRE2_ERROR_BADMAGIC;
    if (tables == NULL)
      tables = re->tables;
    else if (tables != re->tables)
      return PCRE2_ERROR_MIXEDTABLES;
    if (PCRE2_SIZE_MAX - re->blocksize < total_size)
      return PCRE2_ERROR_NOMEMORY;
    total_size += re->blocksize;
  }

  /* Initialize the byte stream. */
  if (PCRE2_SIZE_MAX - sizeof(pcre2_memctl) < total_size)
    return PCRE2_ERROR_NOMEMORY;

  uint8_t *bytes = memctl->malloc(total_size + sizeof(pcre2_memctl), memctl->memory_data);
  if (bytes == NULL)
    return PCRE2_ERROR_NOMEMORY;

  /* The controller is stored as a hidden parameter. */
  memcpy(bytes, memctl, sizeof(pcre2_memctl));
  bytes += sizeof(pcre2_memctl);

  pcre2_serialized_data *data = (pcre2_serialized_data *)bytes;
  data->magic = SERIALIZED_DATA_MAGIC;
  data->version = SERIALIZED_DATA_VERSION;
  data->config = SERIALIZED_DATA_CONFIG;
  data->number_of_codes = number_of_codes;

  /* Copy all compiled code data. */
  uint8_t *dst_bytes = bytes + sizeof(pcre2_serialized_data);
  memcpy(dst_bytes, tables, TABLES_LENGTH);
  dst_bytes += TABLES_LENGTH;

  for (int32_t i = 0; i < number_of_codes; i++)
  {
    const pcre2_code *re = (const pcre2_code *)(codes[i]);
    (void)memcpy(dst_bytes, (const char *)re, re->blocksize);

    /* Certain fields in the compiled code block are re-set during
    deserialization. In order to ensure that the serialized data stream is always
    the same for the same pattern, set them to zero here. We can't assume the
    copy of the pattern is correctly aligned for accessing the fields as part of
    a structure. Note the use of sizeof(void *) in the second of these, to
    specify the size of a pointer. If sizeof(uint8_t *) is used (tables is a
    pointer to uint8_t), gcc gives a warning because the first argument is also a
    pointer to uint8_t. Casting the first argument to (void *) can stop this, but
    it didn't stop Coverity giving the same complaint. */

    (void)memset(dst_bytes + offsetof(pcre2_real_code, memctl), 0, sizeof(pcre2_memctl));
    (void)memset(dst_bytes + offsetof(pcre2_real_code, tables), 0, sizeof(void *));
    (void)memset(dst_bytes + offsetof(pcre2_real_code, executable_jit), 0, sizeof(void *));

    dst_bytes += re->blocksize;
  }

  *serialized_bytes = bytes;
  *serialized_size = total_size;
  return number_of_codes;
```

`pcre2_serialize_encode()` 先遍历模式数组：任一为 NULL 返回 NULL，魔数不对返回 BADMAGIC，各模式字符表指针必须相同否则 `PCRE2_ERROR_MIXEDTABLES`，并在累加块大小前检查 SIZE_MAX 溢出；总大小还要加上 `sizeof(pcre2_serialized_data)+TABLES_LENGTH`。分配时在数据前隐藏保存 `pcre2_memctl`，写入魔数/版本/配置/模式数，再复制一份字符表和每个模式的 `blocksize` 字节；为让同一模式序列化结果确定，把 `memctl`、`tables`、`executable_jit` 三个指针字段清零后写出。

### 22. `pcre2_serialize_decode()` 检查指针与数量

原文件 `src/pcre2_serialize.c` L170-242：
```
  /* Sanity checks. */

  if (bytes == NULL || codes == NULL)
    return PCRE2_ERROR_NULL;
  if (number_of_codes <= 0)
    return PCRE2_ERROR_BADDATA;
  pcre2_serialized_data data;
  memcpy(&data, bytes, sizeof(data));
  if (data.number_of_codes <= 0)
    return PCRE2_ERROR_BADSERIALIZEDDATA;
  if (data.magic != SERIALIZED_DATA_MAGIC)
    return PCRE2_ERROR_BADMAGIC;
  if (data.version != SERIALIZED_DATA_VERSION)
    return PCRE2_ERROR_BADMODE;
  if (data.config != SERIALIZED_DATA_CONFIG)
    return PCRE2_ERROR_BADMODE;

  if (number_of_codes > data.number_of_codes)
    number_of_codes = data.number_of_codes;

  const uint8_t *src_bytes = bytes + sizeof(pcre2_serialized_data);

  /* Decode tables. The reference count for the tables is stored immediately
  following them. */

  uint8_t *tables = memctl->malloc(TABLES_LENGTH + sizeof(PCRE2_SIZE), memctl->memory_data);
  if (tables == NULL)
    return PCRE2_ERROR_NOMEMORY;

  memcpy(tables, src_bytes, TABLES_LENGTH);
  *(PCRE2_SIZE *)(tables + TABLES_LENGTH) = number_of_codes;
  src_bytes += TABLES_LENGTH;

  /* Decode the byte stream. We must not try to read the size from the compiled
  code block in the stream, because it might be unaligned, which causes errors on
  hardware such as Sparc-64 that doesn't like unaligned memory accesses. The type
  of the blocksize field is given its own name to ensure that it is the same here
  as in the block. */

  pcre2_real_code *dst_re = NULL;
  int32_t i;
  int32_t error;
  for (i = 0; i < number_of_codes; i++)
  {
    CODE_BLOCKSIZE_TYPE blocksize;
    memcpy(&blocksize, src_bytes + offsetof(pcre2_real_code, blocksize),
           sizeof(CODE_BLOCKSIZE_TYPE));
    if (blocksize <= sizeof(pcre2_real_code))
    {
      error = PCRE2_ERROR_BADSERIALIZEDDATA;
      goto cleanup;
    }

    /* The allocator provided by gcontext replaces the original one. */

    dst_re = (pcre2_real_code *)PRIV(memctl_malloc)(blocksize, (pcre2_memctl *)gcontext);
    if (dst_re == NULL)
    {
      error = PCRE2_ERROR_NOMEMORY;
      goto cleanup;
    }

    /* The new allocator must be preserved. */

    memcpy(((uint8_t *)dst_re) + sizeof(pcre2_memctl), src_bytes + sizeof(pcre2_memctl),
           blocksize - sizeof(pcre2_memctl));
    if (dst_re->magic_number != MAGIC_NUMBER ||
        dst_re->name_entry_size > MAX_NAME_SIZE + IMM2_SIZE + 1 ||
        dst_re->name_count > MAX_NAME_COUNT)
    {
      error = PCRE2_ERROR_BADSERIALIZEDDATA;
      goto cleanup;
    }
```

`pcre2_serialize_decode()` 检查指针与数量，读取头部后依次校验 `number_of_codes`、魔数（BADMAGIC）、版本与配置（BADMODE），若请求数量多于头部记录则截断；随后分配字符表副本并把 `number_of_codes` 写在表后作为引用计数。每个模式首先从流中按 `offsetof(blocksize)` 读出 `blocksize`（注释说明不能直接读未对齐字段），必须大于头部大小，按该大小分配并保留调用方新内存控制；再校验魔数、名称表项大小与名称数上限（`MAX_NAME_SIZE`、`MAX_NAME_COUNT`），重置 `tables` 与 `executable_jit` 后返回。出错时统一释放已分配块。

## 五、堆测试输入与参考输出

### 23. `testdata/testinputheap` 是堆/帧受控测试输入：首行…

原文件 `testdata/testinputheap` L1-36：
```
#pattern framesize, memory

/abcd/
    abcd\=memory
    abcd\=find_limits

/(((((((((((((((((((((((((((((( (^abc|xyz){1,20}$  ))))))))))))))))))))))))))))))/x
    abcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcX\=memory
    abcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcX\=find_limits

/ab(cd)/
    abcd\=memory
    abcd\=memory,ovector=0

/\[(a)]{1000}/expand,framesize
    \[a]{1000}\=ovector=1

# The heapframes_size option gets pcre2test to show the size of the heapframes
# vector that after pcre2_match() has run. Running a match with ovector=0
# causes the match data block to be freed, thus releasing that vector.

/\[(a)]{1000}/expand,framesize
    \[a]{1000}\=ovector=1,heapframes_size
    
/a/heapframes_size,framesize
    a\=ovector=0 
    
/a|(b){200}/g,expand,heapframes_size
    abacus z\[b]{200}z
    a\=ovector=0 

/(a)/replace=>$1<
    cat\=heapframes_size

# End

```

`testdata/testinputheap` 是堆/帧受控测试输入：首行注释“pattern framesize, memory”；用例覆盖普通 `abcd` 的 `memory` 与 `find_limits`、深层括号嵌套模式、带捕获组的 `ovector=0`、`[a]{1000}` 配合 `expand,framesize`、`heapframes_size` 显示帧向量大小，以及替换调用。文件同时是 `pcre2test` 的输入格式示例，展示模式行、主题行与 `\=` 选项如何组合，输出在 `testoutputheap-8` 等参考文件。

### 24. `testdata/testoutputheap-8` 是上述输入的 8 位…

原文件 `testdata/testoutputheap-8` L1-45：
```
#pattern framesize, memory

/abcd/
Memory allocation (code space): 15
Frame size for pcre2_match(): 128
    abcd\=memory
malloc  20480
 0: abcd
    abcd\=find_limits
Minimum heap limit = 1
Minimum match limit = 2
Minimum depth limit = 2
 0: abcd

/(((((((((((((((((((((((((((((( (^abc|xyz){1,20}$  ))))))))))))))))))))))))))))))/x
Memory allocation (code space): 855
Frame size for pcre2_match(): 624
    abcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcX\=memory
malloc  40960
free unremembered block
No match
    abcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcabcX\=find_limits
Minimum heap limit = 22
Minimum match limit = 37
Minimum depth limit = 35
No match

/ab(cd)/
Memory allocation (code space): 23
Frame size for pcre2_match(): 144
    abcd\=memory
 0: abcd
 1: cd
    abcd\=memory,ovector=0
free    40960
free unremembered block
malloc    128
malloc  20480
 0: abcd
 1: cd

/\[(a)]{1000}/expand,framesize
Memory allocation (code space): 10007
Frame size for pcre2_match(): 16128
    \[a]{1000}\=ovector=1
```

`testdata/testoutputheap-8` 是上述输入的 8 位参考输出：`memory` 显示代码空间与 `Frame size for pcre2_match()`（如 128、624、144、16128），并记录 `malloc`/`free` 字节；`find_limits` 给出该用例的最小 heap/match/depth limit（如普通 `abcd` 为 1、2、2，嵌套模式为 22、37、35）；`heapframes_size` 用例显示帧向量在匹配后的大小与释放行为。输出中的帧大小会随捕获组数量增长，直观展示 ovector 对每帧大小的影响。
