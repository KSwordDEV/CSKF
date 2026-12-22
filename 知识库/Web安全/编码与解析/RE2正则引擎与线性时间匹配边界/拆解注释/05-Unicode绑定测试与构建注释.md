拆解注释 05：Unicode 编码、Python 绑定与构建测试边界

本篇围绕 RE2 标签 `2026-12-08` 的 Unicode 工具 `util/utf.h`、`util/rune.cc`、`re2/unicode_casefold.h`、`re2/unicode_groups.h`，Python 包装 `python/re2.py`、`python/_re2.cc`、`python/re2_test.py`、`python/setup.py`，以及 `README.md`、`doc/syntax.txt`、`re2/testing/parse_test.cc`、`re2/testing/re2_test.cc`、`Makefile`、`LICENSE`，节选 24 处上游文本并逐段说明。所有行号均对应固定提交 `bacc11854a14cb9dc628f95a489c611a15268431`（标签 `2026-12-08`，提交日期 2026-12-07）的仓库相对路径，代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符。全部内容为静态阅读，未安装、未编译、未启动或执行 RE2、pybind11、Abseil、CMake、Bazel、Python 或其任何依赖，未运行任何编译、导入或测试，结论未执行、未实测。

## 一、Unicode 编码与字符表接口

### 1. Rune 与 UTF-8 常量

原文件 `util/utf.h` L25-34：
```cpp
typedef signed int Rune;	/* Code-point values in Unicode 4.0 are 21 bits wide.*/

enum
{
  UTFmax	= 4,		/* maximum bytes per rune */
  Runesync	= 0x80,		/* cannot represent part of a UTF sequence (<) */
  Runeself	= 0x80,		/* rune and UTF sequences are the same (<) */
  Runeerror	= 0xFFFD,	/* decoding error in UTF */
  Runemax	= 0x10FFFF,	/* maximum rune value */
};
```

`util/utf.h` 把 `Rune` 定义为有符号 `int`，注释称 Unicode 4.0 的码点值为 21 位宽；枚举列出 `UTFmax = 4` 表示每个 rune 最多 4 字节，`Runesync = 0x80` 与 `Runeself = 0x80` 表示单字节与多字节的分界（`<` 该值时为 ASCII 自身），`Runeerror = 0xFFFD` 表示解码错误替换符，`Runemax = 0x10FFFF` 为允许的最大码点。解析器、`StringViewToRune`、`GlobalReplace` 和 `runetochar` 都引用这些常量做边界判断，其中 `Runemax` 同时是编译期字符类裁剪的上界来源。

### 2. chartorune 的单字节与双字节解码

原文件 `util/rune.cc` L50-82：
```cpp
int
chartorune(Rune *rune, const char *str)
{
	int c, c1, c2, c3;
	Rune l;

	/*
	 * one character sequence
	 *	00000-0007F => T1
	 */
	c = *(unsigned char*)str;
	if(c < Tx) {
		*rune = c;
		return 1;
	}

	/*
	 * two character sequence
	 *	0080-07FF => T2 Tx
	 */
	c1 = *(unsigned char*)(str+1) ^ Tx;
	if(c1 & Testx)
		goto bad;
	if(c < T3) {
		if(c < T2)
			goto bad;
		l = ((c << Bitx) | c1) & Rune2;
		if(l <= Rune1)
			goto bad;
		*rune = l;
		return 2;
	}

```

`chartorune` 读取首字节 `c`，小于 `Tx` 时直接写入 `*rune` 并返回 1；否则读取第二字节与 `Tx` 异或并检查 `Testx` 掩码，若不满足续字节形式跳到 `bad`。双字节分支要求首字节不小于 `T2` 且小于 `T3`，把首字节与第二字节按位拼接后与 `Rune1` 比较，拒绝过长编码（overlong），合法时返回 2。源码中的 `T2`、`T3`、`Bitx`、`Maskx` 等表驱动常量把每类字节的合法范围压缩为几个比较，任何一个条件不满足都会落在函数末尾的 `bad:`，把结果置为 `Bad`（`Runeerror`）并只消耗 1 字节。

### 3. runetochar 的编码与超界替换

原文件 `util/rune.cc` L130-181：
```cpp
	unsigned int c;

	/*
	 * one character sequence
	 *	00000-0007F => 00-7F
	 */
	c = *rune;
	if(c <= Rune1) {
		str[0] = static_cast<char>(c);
		return 1;
	}

	/*
	 * two character sequence
	 *	0080-07FF => T2 Tx
	 */
	if(c <= Rune2) {
		str[0] = T2 | static_cast<char>(c >> 1*Bitx);
		str[1] = Tx | (c & Maskx);
		return 2;
	}

	/*
	 * If the Rune is out of range, convert it to the error rune.
	 * Do this test here because the error rune encodes to three bytes.
	 * Doing it earlier would duplicate work, since an out of range
	 * Rune wouldn't have fit in one or two bytes.
	 */
	if (c > Runemax)
		c = Runeerror;

	/*
	 * three character sequence
	 *	0800-FFFF => T3 Tx Tx
	 */
	if (c <= Rune3) {
		str[0] = T3 | static_cast<char>(c >> 2*Bitx);
		str[1] = Tx | ((c >> 1*Bitx) & Maskx);
		str[2] = Tx | (c & Maskx);
		return 3;
	}

	/*
	 * four character sequence (21-bit value)
	 *     10000-1FFFFF => T4 Tx Tx Tx
	 */
	str[0] = T4 | static_cast<char>(c >> 3*Bitx);
	str[1] = Tx | ((c >> 2*Bitx) & Maskx);
	str[2] = Tx | ((c >> 1*Bitx) & Maskx);
	str[3] = Tx | (c & Maskx);
	return 4;
}
```

`runetochar` 按码点大小逐级判断：不大于 `Rune1` 时写 1 字节，不大于 `Rune2` 时写 2 字节；随后在进入三字节分支前检查 `c > Runemax`，若超出范围就改写为 `Runeerror`，注释解释这个检查放在这里是因为错误码点按三字节编码，提前检查会多一次重复工作。接着 `c <= Rune3` 走三字节分支，否则按四字节写入 `T4` 前导字节和三个续字节。函数不会因为超过 `0x10FFFF` 而写四字节越界值，而是统一折叠到 `0xFFFD`，这与 `chartorune` 拒绝 `(10FFFF, 1FFFFF]` 的编码相互对应。

### 4. 折叠表的分组编码说明

原文件 `re2/unicode_casefold.h` L10-40：
```cpp
// The Unicode case folding tables encode the mapping from one Unicode point
// to the next largest Unicode point with equivalent folding.  The largest
// point wraps back to the first.  For example, the tables map:
//
//     'A' -> 'a'
//     'a' -> 'A'
//
//     'K' -> 'k'
//     'k' -> 'K'  (Kelvin symbol)
//     'K' -> 'K'
//
// Like everything Unicode, these tables are big.  If we represent the table
// as a sorted list of uint32_t pairs, it has 2049 entries and is 16 kB.
// Most table entries look like the ones around them:
// 'A' maps to 'A'+32, 'B' maps to 'B'+32, etc.
// Instead of listing all the pairs explicitly, we make a list of ranges
// and deltas, so that the table entries for 'A' through 'Z' can be represented
// as a single entry { 'A', 'Z', +32 }.
//
// In addition to blocks that map to each other (A-Z mapping to a-z)
// there are blocks of pairs that individually map to each other
// (for example, 0100<->0101, 0102<->0103, 0104<->0105, ...).
// For those, the special delta value EvenOdd marks even/odd pairs
// (if even, add 1; if odd, subtract 1), and OddEven marks odd/even pairs.
//
// In this form, the table has 274 entries, about 3kB.  If we were to split
// the table into one for 16-bit codes and an overflow table for larger ones,
// we could get it down to about 1.5kB, but that's not worth the complexity.
//
// The grouped form also allows for efficient fold range calculations
// rather than looping one character at a time.
```

头文件长注释说明 Unicode 大小写折叠表原本是一张按码点映射到下一个折叠等价码点的有序 `uint32_t` 对表，共 2049 项、约 16 kB；因为大量相邻项具有相同差值（如 `A`～`Z` 都加 32），改为用“范围加 delta”的分组表示，例如 `{ 'A', 'Z', +32 }`。对于逐对映射的块（`0100` 与 `0101` 交替），用特殊 delta `EvenOdd` 表示偶数加 1、奇数减 1，`OddEven` 方向相反；分组后表降到 274 项、约 3 kB。注释还说明分组形式便于高效计算整个范围的折叠结果，而不必逐字符循环。

### 5. CaseFold 结构与表接口

原文件 `re2/unicode_casefold.h` L48-73：
```cpp
enum {
  EvenOdd = 1,
  OddEven = -1,
  EvenOddSkip = 1<<30,
  OddEvenSkip,
};

struct CaseFold {
  Rune lo;
  Rune hi;
  int32_t delta;
};

extern const CaseFold unicode_casefold[];
extern const int num_unicode_casefold;

extern const CaseFold unicode_tolower[];
extern const int num_unicode_tolower;

// Returns the CaseFold* in the tables that contains rune.
// If rune is not in the tables, returns the first CaseFold* after rune.
// If rune is larger than any value in the tables, returns NULL.
extern const CaseFold* LookupCaseFold(const CaseFold*, int, Rune rune);

// Returns the result of applying the fold f to the rune r.
extern Rune ApplyFold(const CaseFold *f, Rune r);
```

枚举定义 `EvenOdd = 1`、`OddEven = -1`、`EvenOddSkip = 1<<30`、`OddEvenSkip` 四个特殊 delta；`struct CaseFold` 只有 `lo`、`hi` 与 `delta` 三个字段。头文件声明 `unicode_casefold`、`num_unicode_casefold` 以及用于小写表 `unicode_tolower`、`num_unicode_tolower`。`LookupCaseFold` 的注释说明：若 `rune` 落在某个区间则返回该区间指针，否则返回第一个起点更大的区间，若比所有区间都大则返回 `NULL`。`ApplyFold` 按给定 `CaseFold` 计算折叠结果。注意具体表数组实现在未归档的 `unicode_casefold.cc` 中，本专题只能核对接口与生成脚本的声明，不能从归档文本直接读出每个区间的内容。

### 6. UGroup 结构与三张字符组表

原文件 `re2/unicode_groups.h` L27-62：
```cpp
struct URange16
{
  uint16_t lo;
  uint16_t hi;
};

struct URange32
{
  Rune lo;
  Rune hi;
};

struct UGroup
{
  const char *name;
  int sign;  // +1 for [abc], -1 for [^abc]
  const URange16 *r16;
  int nr16;
  const URange32 *r32;
  int nr32;
};

// Named by property or script name (e.g., "Nd", "N", "Han").
// Negated groups are not included.
extern const UGroup unicode_groups[];
extern const int num_unicode_groups;

// Named by POSIX name (e.g., "[:alpha:]", "[:^lower:]").
// Negated groups are included.
extern const UGroup posix_groups[];
extern const int num_posix_groups;

// Named by Perl name (e.g., "\\d", "\\D").
// Negated groups are included.
extern const UGroup perl_groups[];
extern const int num_perl_groups;
```

头文件定义 `URange16` 与 `URange32` 两种区间结构，分别用 16 位与 `Rune` 保存上下界；`UGroup` 包含组名、`sign`（+1 表示正组、-1 表示取反）、以及 16 位区间数组和计数、32 位区间数组和计数。代码声明三组外部表：按 Unicode 属性或脚本名命名的 `unicode_groups`（注释说明其中不含取反组）、按 POSIX 名字命名的 `posix_groups`（含取反形式如 `[:^lower:]`）、按 Perl 名字命名的 `perl_groups`（含 `\d` 与 `\D` 等），每组都配一个数量变量。具体表实现位于未归档的 `unicode_groups.cc` 与 `perl_groups.cc`，归档只保留声明、解析器调用点和生成脚本。

## 二、Python 包装与绑定

### 7. Python 模块的自述与缓存上限

原文件 `python/re2.py` L1-27：
```python
# Copyright 2019 The RE2 Authors.  All Rights Reserved.
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.
r"""A drop-in replacement for the re module.

It uses RE2 under the hood, of course, so various PCRE features
(e.g. backreferences, look-around assertions) are not supported.
See https://github.com/google/re2/wiki/Syntax for the canonical
reference, but known syntactic "gotchas" relative to Python are:

  * PCRE supports \Z and \z; RE2 supports \z; Python supports \z,
    but calls it \Z. You must rewrite \Z to \z in pattern strings.

Known differences between this module's API and the re module's API:

  * The error class does not provide any error information as attributes.
  * The Options class replaces the re module's flags with RE2's options as
    gettable/settable properties. Please see re2.h for their documentation.
  * The pattern string and the input string do not have to be the same type.
    Any str will be encoded to UTF-8.
  * The pattern string cannot be str if the options specify Latin-1 encoding.

This module's LRU cache contains a maximum of 128 regular expression objects.
Each regular expression object's underlying RE2 object uses a maximum of 8MiB
of memory (by default). Hence, this module's LRU cache uses a maximum of 1GiB
of memory (by default), but in most cases, it should use much less than that.
"""
```

模块 docstring 声明它是 `re` 模块的替代品，但不支持 PCRE 的回溯引用与环视断言；特别指出 `\Z` 与 `\z` 的差异：RE2 支持 `\z`，Python 的 `\z` 叫 `\Z`，因此模式里必须把 `\Z` 改写成 `\z`。API 差异包括错误类不提供属性、用 `Options` 替代 `flags`、模式串与输入串不必同类型（任意 `str` 会编码为 UTF-8）、当选项指定 Latin-1 时模式不能是 `str`。docstring 末尾给出缓存规模：LRU 最多保存 128 个正则对象，每个底层 RE2 默认最多使用 8 MiB，因此缓存最坏约 1 GiB。

### 8. _Regexp 缓存键、构造与 pickle

原文件 `python/re2.py` L132-166：
```python
class _Regexp(object):

  __slots__ = ('_pattern', '_regexp')

  @classmethod
  @functools.lru_cache(typed=True)
  def _make(cls, pattern, values):
    options = Options()
    for name, value in zip(Options.NAMES, values):
      setattr(options, name, value)
    return cls(pattern, options)

  def __init__(self, pattern, options):
    self._pattern = pattern
    if isinstance(self._pattern, str):
      if options.encoding == Options.Encoding.LATIN1:
        raise error('string type of pattern is str, but '
                    'encoding specified in options is LATIN1')
      encoded_pattern = _encode(self._pattern)
      self._regexp = _re2.RE2(encoded_pattern, options)
    else:
      self._regexp = _re2.RE2(self._pattern, options)
    if not self._regexp.ok():
      raise error(self._regexp.error())

  def __getstate__(self):
    options = {name: getattr(self.options, name) for name in Options.NAMES}
    return self._pattern, options

  def __setstate__(self, state):
    pattern, options = state
    values = tuple(options[name] for name in Options.NAMES)
    other = _Regexp._make(pattern, values)
    self._pattern = other._pattern
    self._regexp = other._regexp
```

`_Regexp` 用 `__slots__` 限制属性，只保存 `_pattern` 与 `_regexp`。类方法 `_make` 同时被 `classmethod` 与 `functools.lru_cache(typed=True)` 装饰，缓存键是模式与 13 项选项值组成的元组；构造时按 `Options.NAMES` 把值逐个设置到新建 `Options` 上再调用构造函数。`__init__` 保存模式；若模式是 `str` 且编码为 `LATIN1` 就抛出 `error`，否则把 `str` 编码为 UTF-8 后交给 `_re2.RE2`，`bytes` 直接传入；底层 `!ok()` 时以底层错误文本抛出 `error`。`__getstate__` 返回模式与选项字典，`__setstate__` 重新通过 `_make` 取得共享对象，因此反序列化也走同一缓存。

### 9. str 路径的字节偏移换算与空匹配前进

原文件 `python/re2.py` L168-221：
```python
  def _match(self, anchor, text, pos=None, endpos=None):
    pos = 0 if pos is None else max(0, min(pos, len(text)))
    endpos = len(text) if endpos is None else max(0, min(endpos, len(text)))
    if pos > endpos:
      return
    if isinstance(text, str):
      encoded_text = _encode(text)
      encoded_pos = _re2.CharLenToBytes(encoded_text, 0, pos)
      if endpos == len(text):
        # This is the common case.
        encoded_endpos = len(encoded_text)
      else:
        encoded_endpos = encoded_pos + _re2.CharLenToBytes(
            encoded_text, encoded_pos, endpos - pos)
      decoded_offsets = {0: 0}
      last_offset = 0
      while True:
        spans = self._regexp.Match(anchor, encoded_text, encoded_pos,
                                   encoded_endpos)
        if spans[0] == _NULL_SPAN:
          break

        # This algorithm is linear in the length of encoded_text. Specifically,
        # no matter how many groups there are for a given regular expression or
        # how many iterations through the loop there are for a given generator,
        # this algorithm uses a single, straightforward pass over encoded_text.
        offsets = sorted(set(itertools.chain(*spans)))
        if offsets[0] == -1:
          offsets = offsets[1:]
        # Discard the rest of the items because they are useless now - and we
        # could accumulate one item per str offset in the pathological case!
        decoded_offsets = {last_offset: decoded_offsets[last_offset]}
        for offset in offsets:
          decoded_offsets[offset] = (
              decoded_offsets[last_offset] +
              _re2.BytesToCharLen(encoded_text, last_offset, offset))
          last_offset = offset

        def decode(span):
          if span == _NULL_SPAN:
            return span
          return decoded_offsets[span[0]], decoded_offsets[span[1]]

        decoded_spans = [decode(span) for span in spans]
        yield _Match(self, text, pos, endpos, decoded_spans)
        if encoded_pos == encoded_endpos:
          break
        elif encoded_pos == spans[0][1]:
          # We matched the empty string at encoded_pos and would be stuck, so
          # in order to make forward progress, increment the str offset.
          encoded_pos += _re2.CharLenToBytes(encoded_text, encoded_pos, 1)
        else:
          encoded_pos = spans[0][1]
    else:
```

`_match` 先把 `pos`/`endpos` 夹到 `[0, len(text)]`，若 `pos > endpos` 直接返回。对 `str` 输入先把文本编码为 UTF-8，用 `_re2.CharLenToBytes` 把字符偏移换算为字节偏移，末尾偏移为 `len(text)` 时直接取字节长度；然后循环调用底层 `Match(anchor, encoded_text, encoded_pos, encoded_endpos)`，以 `_NULL_SPAN` 结束。注释强调偏移换算算法对编码文本线性：每次只处理本轮返回的 span 端点集合，把已处理的 `decoded_offsets` 剪到只剩 `last_offset` 一项并向前推进，避免在病态情况下按每个字符累计。空匹配时 `encoded_pos` 只前进一个字符的 UTF-8 字节长度；否则前进到 `spans[0][1]`。`bytes` 分支直接把 `pos`/`endpos` 交给底层，空匹配时 `pos += 1`。

### 10. Set 包装器的锚点工厂与异常

原文件 `python/re2.py` L500-541：
```python
class Set(object):
  """A Pythonic wrapper around RE2::Set."""

  __slots__ = ('_set')

  def __init__(self, anchor, options=None):
    options = options or Options()
    self._set = _re2.Set(anchor, options)

  @classmethod
  def SearchSet(cls, options=None):
    return cls(_Anchor.UNANCHORED, options=options)

  @classmethod
  def MatchSet(cls, options=None):
    return cls(_Anchor.ANCHOR_START, options=options)

  @classmethod
  def FullMatchSet(cls, options=None):
    return cls(_Anchor.ANCHOR_BOTH, options=options)

  def Add(self, pattern):
    if isinstance(pattern, str):
      encoded_pattern = _encode(pattern)
      index = self._set.Add(encoded_pattern)
    else:
      index = self._set.Add(pattern)
    if index == -1:
      raise error('failed to add %r to Set' % pattern)
    return index

  def Compile(self):
    if not self._set.Compile():
      raise error('failed to compile Set')

  def Match(self, text):
    if isinstance(text, str):
      encoded_text = _encode(text)
      matches = self._set.Match(encoded_text)
    else:
      matches = self._set.Match(text)
    return matches or None
```

`Set` 是对 `RE2::Set` 的 Python 包装，构造时接收 `anchor` 与可选 `options`，内部创建 `_re2.Set`。三个类方法分别对应三种锚定方式：`SearchSet` 用 `UNANCHORED`，`MatchSet` 用 `ANCHOR_START`，`FullMatchSet` 用 `ANCHOR_BOTH`。`Add` 对 `str` 模式先做 UTF-8 编码，底层返回 -1 时抛出 `error('failed to add %r to Set')`，否则返回递增下标；`Compile` 在底层返回 false 时抛出 `error('failed to compile Set')`；`Match` 对 `str` 文本先编码，把底层结果空列表用 `or None` 归一化为 `None`，否则返回匹配下标列表。`Add` 失败不会消耗下标，这与 C++ 侧约定一致。

### 11. Filter 包装器与 re(index) 代理

原文件 `python/re2.py` L544-583：
```python
class Filter(object):
  """A Pythonic wrapper around FilteredRE2."""

  __slots__ = ('_filter', '_patterns')

  def __init__(self):
    self._filter = _re2.Filter()
    self._patterns = []

  def Add(self, pattern, options=None):
    options = options or Options()
    if isinstance(pattern, str):
      encoded_pattern = _encode(pattern)
      index = self._filter.Add(encoded_pattern, options)
    else:
      index = self._filter.Add(pattern, options)
    if index == -1:
      raise error('failed to add %r to Filter' % pattern)
    self._patterns.append(pattern)
    return index

  def Compile(self):
    if not self._filter.Compile():
      raise error('failed to compile Filter')

  def Match(self, text, potential=False):
    if isinstance(text, str):
      encoded_text = _encode(text)
      matches = self._filter.Match(encoded_text, potential)
    else:
      matches = self._filter.Match(text, potential)
    return matches or None

  def re(self, index):
    if not 0 <= index < len(self._patterns):
      raise IndexError('bad index')
    proxy = object.__new__(_Regexp)
    proxy._pattern = self._patterns[index]
    proxy._regexp = self._filter.GetRE2(index)
    return proxy
```

`Filter` 包装 `FilteredRE2`，`__init__` 保存 `_filter` 与一个模式列表 `_patterns`。`Add` 先对 `str` 模式编码、调用底层 `_filter.Add`，返回 -1 时抛出 `error`，成功则把原始模式追加到 `_patterns` 并返回下标；`Compile` 在底层失败时抛错。`Match(text, potential=False)` 把 `potential` 原样传给底层：为 true 时只返回通过预过滤的潜在集合，为 false 时返回真正匹配的下标，空结果归一化为 `None`。`re(index)` 检查下标落在 `[0, len(_patterns))` 内，否则抛 `IndexError`，然后用 `object.__new__(_Regexp)` 绕过构造函数并把 `_pattern` 与底层 `GetRE2(index)` 对象塞入代理，返回一个可调用方法和属性的正则对象。

### 12. FromBytes 与偏移换算的字节分类

原文件 `python/_re2.cc` L40-77：
```cpp
static inline absl::string_view FromBytes(const py::buffer_info& bytes) {
  char* data = reinterpret_cast<char*>(bytes.ptr);
  ssize_t size = bytes.size;
  return absl::string_view(data, size);
}

static inline int OneCharLen(const char* ptr) {
  return "\1\1\1\1\1\1\1\1\1\1\1\1\2\2\3\4"[(*ptr & 0xFF) >> 4];
}

// Helper function for when Python encodes str to bytes and then needs to
// convert str offsets to bytes offsets. Assumes that text is valid UTF-8.
ssize_t CharLenToBytes(py::buffer buffer, ssize_t pos, ssize_t len) {
  auto bytes = buffer.request();
  auto text = FromBytes(bytes);
  auto ptr = text.data() + pos;
  auto end = text.data() + text.size();
  while (ptr < end && len > 0) {
    ptr += OneCharLen(ptr);
    --len;
  }
  return ptr - (text.data() + pos);
}

// Helper function for when Python decodes bytes to str and then needs to
// convert bytes offsets to str offsets. Assumes that text is valid UTF-8.
ssize_t BytesToCharLen(py::buffer buffer, ssize_t pos, ssize_t endpos) {
  auto bytes = buffer.request();
  auto text = FromBytes(bytes);
  auto ptr = text.data() + pos;
  auto end = text.data() + endpos;
  ssize_t len = 0;
  while (ptr < end) {
    ptr += OneCharLen(ptr);
    ++len;
  }
  return len;
}
```

`FromBytes` 从 `py::buffer_info` 取出指针与字节数并构造 `absl::string_view`，注释提醒 `buffer_info` 持有对 Python 缓冲区的引用且必须在 GIL 持有期间析构。`OneCharLen` 用首字节高 4 位查表 `\1\1\1\1\1\1\1\1\1\1\1\1\2\2\3\4`，直接由前导字节判断 UTF-8 字符长度，因此不做续字节校验。`CharLenToBytes` 从 `pos` 开始按字符数前进到 `end` 之前的字节数；`BytesToCharLen` 从 `pos` 按字节走到 `endpos` 统计字符数。两者注释都写明“假设 text 是有效 UTF-8”，所以遇到非法序列时换算结果只是依据前导字节的近似值，并不保证对应 Python 码点边界。

### 13. Match 的 GIL 释放与失败时清空 spans

原文件 `python/_re2.cc` L121-149：
```cpp
std::vector<std::pair<ssize_t, ssize_t>> RE2MatchShim(const RE2& self,
                                                      RE2::Anchor anchor,
                                                      py::buffer buffer,
                                                      ssize_t pos,
                                                      ssize_t endpos) {
  auto bytes = buffer.request();
  auto text = FromBytes(bytes);
  const int num_groups = self.NumberOfCapturingGroups() + 1;  // need $0
  std::vector<absl::string_view> groups;
  groups.resize(num_groups);
  py::gil_scoped_release release_gil;
  if (!self.Match(text, pos, endpos, anchor, groups.data(), groups.size())) {
    // Ensure that groups are null before converting to spans!
    for (auto& it : groups) {
      it = absl::string_view();
    }
  }
  std::vector<std::pair<ssize_t, ssize_t>> spans;
  spans.reserve(num_groups);
  for (const auto& it : groups) {
    if (it.data() == NULL) {
      spans.emplace_back(-1, -1);
    } else {
      spans.emplace_back(it.data() - text.data(),
                         it.data() - text.data() + it.size());
    }
  }
  return spans;
}
```

`RE2MatchShim` 取得缓冲区视图与 `text`，按 `NumberOfCapturingGroups()+1` 分配 `absl::string_view` 数组以容纳 `$0` 及各捕获组。随后构造 `py::gil_scoped_release`，在释放 GIL 的状态下调用 `RE2::Match`；如果返回 false，就把所有捕获组视图显式置为空，注释强调必须在转换为 span 之前清空，避免残留未初始化视图。结果转换时，数据指针为空的组写成 `(-1,-1)`，其余按相对 `text.data()` 的偏移与长度生成 `(start,end)`，返回给 Python 侧做字节到字符偏移的二次换算。

### 14. 模块注册、异常与枚举

原文件 `python/_re2.cc` L256-282：
```cpp
PYBIND11_MODULE(_re2, module) {
  // Translate exceptions thrown by py::pybind11_fail() into Python.
  py::register_local_exception<std::runtime_error>(module, "Error");

  module.def("CharLenToBytes", &CharLenToBytes);
  module.def("BytesToCharLen", &BytesToCharLen);

  // CLASSES
  //     class RE2
  //         enum Anchor
  //         class Options
  //             enum Encoding
  //     class Set
  //     class Filter
  py::class_<RE2> re2(module, "RE2");
  py::enum_<RE2::Anchor> anchor(re2, "Anchor");
  py::class_<RE2::Options> options(re2, "Options");
  py::enum_<RE2::Options::Encoding> encoding(options, "Encoding");
  py::class_<Set> set(module, "Set");
  py::class_<Filter> filter(module, "Filter");

  anchor.value("UNANCHORED", RE2::Anchor::UNANCHORED);
  anchor.value("ANCHOR_START", RE2::Anchor::ANCHOR_START);
  anchor.value("ANCHOR_BOTH", RE2::Anchor::ANCHOR_BOTH);

  encoding.value("UTF8", RE2::Options::Encoding::EncodingUTF8);
  encoding.value("LATIN1", RE2::Options::Encoding::EncodingLatin1);
```

`PYBIND11_MODULE(_re2, module)` 开头用 `py::register_local_exception<std::runtime_error>` 注册名为 `Error` 的 Python 异常类型，使 C++ 运行期错误和 pybind11 自身失败统一转换为 `re2.error`；随后导出 `CharLenToBytes` 与 `BytesToCharLen` 两个辅助函数。类型注册部分创建 `RE2` 类、嵌套枚举 `Anchor`、嵌套类 `Options` 与枚举 `Encoding`，以及顶层的 `Set`、`Filter`；枚举值注册 `UNANCHORED`、`ANCHOR_START`、`ANCHOR_BOTH` 与 `UTF8`、`LATIN1`。这解释了 `python/re2.py` 中 `_re2.RE2.Options`、`Options.Encoding.LATIN1` 与 `_re2.Error` 的名字来源。

### 15. RE2、Set、Filter 的方法绑定

原文件 `python/_re2.cc` L325-349：
```cpp
  re2.def(py::init(&RE2InitShim))
      .def("ok", &RE2::ok)
      .def("error", &RE2ErrorShim)
      .def("options", &RE2::options)
      .def("NumberOfCapturingGroups", &RE2::NumberOfCapturingGroups)
      .def("NamedCapturingGroups", &RE2NamedCapturingGroupsShim)
      .def("ProgramSize", &RE2::ProgramSize)
      .def("ReverseProgramSize", &RE2::ReverseProgramSize)
      .def("ProgramFanout", &RE2ProgramFanoutShim)
      .def("ReverseProgramFanout", &RE2ReverseProgramFanoutShim)
      .def("PossibleMatchRange", &RE2PossibleMatchRangeShim)
      .def("Match", &RE2MatchShim)
      .def_static("QuoteMeta", &RE2QuoteMetaShim);

  set.def(py::init<RE2::Anchor, const RE2::Options&>())
      .def("Add", &Set::Add)
      .def("Compile", &Set::Compile)
      .def("Match", &Set::Match);

  filter.def(py::init<>())
      .def("Add", &Filter::Add)
      .def("Compile", &Filter::Compile)
      .def("Match", &Filter::Match)
      .def("GetRE2", &Filter::GetRE2,
           py::return_value_policy::reference_internal);
```

这一段注册 `RE2` 构造函数与全部公开方法：`ok`、错误包装 `error`、`options`、捕获组数量与命名组、正反向程序大小与 fanout、`PossibleMatchRange`、`Match` 与静态 `QuoteMeta`。接着为 `Set` 绑定 `Add`、`Compile`、`Match`，为 `Filter` 绑定同名方法以及 `GetRE2`，其中 `GetRE2` 使用 `return_value_policy::reference_internal`，表示返回的引用生命周期绑定到 `Filter` 对象，Python 侧 `Filter.re(index)` 的代理 `_Regexp` 因此需要由 `_filter` 持有底层对象。绑定层不做额外参数校验，下标越界、重复 `Compile` 等约束由 C++ 侧断言与 Python 包装器共同处理。

### 16. Latin-1、UTF-8 偏移与缓存清理测试

原文件 `python/re2_test.py` L293-323：
```python
  def test_compile_with_latin1_encoding(self):
    options = re2.Options()
    options.encoding = re2.Options.Encoding.LATIN1
    with self.assertRaisesRegex(re2.error,
                                ('string type of pattern is str, but '
                                 'encoding specified in options is LATIN1')):
      re2.compile(u'.?', options=options)

    # ... whereas this is fine, of course.
    re2.compile(b'.?', options=options)

  @parameterized.parameters(
      (u'\\p{Lo}', u'\u0ca0_\u0ca0', [(0, 1), (2, 3)]),
      (b'\\p{Lo}', b'\xe0\xb2\xa0_\xe0\xb2\xa0', [(0, 3), (4, 7)]),
  )
  def test_finditer_with_utf8(self, pattern, text, expected_matches):
    matches = [match.span() for match in self.MODULE.finditer(pattern, text)]
    self.assertListEqual(expected_matches, matches)

  def test_purge(self):
    re2.compile('Goodbye, world.')
    self.assertGreater(re2._Regexp._make.cache_info().currsize, 0)
    re2.purge()
    self.assertEqual(re2._Regexp._make.cache_info().currsize, 0)

  def test_options(self):
    opt = re2.Options()
    opt.case_sensitive = False
    r = re2.compile('test', opt)
    self.assertIsNotNone(r.search('TEST'))
    self.assertIsNotNone(re2.search(r, 'TEST'))
```

测试 `test_compile_with_latin1_encoding` 先把选项编码设为 `LATIN1`，断言用 `str` 模式编译会抛出包含 `string type of pattern is str, but encoding specified in options is LATIN1` 的 `re2.error`，而 `b'.?'` 字节模式可以编译。参数化测试 `test_finditer_with_utf8` 对 `str` 模式与 `bytes` 模式分别使用 `\\p{Lo}`，期望 `finditer` 返回的 `span()` 列表：字符串路径返回字符偏移 `[(0,1),(2,3)]`，字节路径返回字节偏移 `[(0,3),(4,7)]`，直接展示偏移换算在两种输入类型上的差异。`test_purge` 先确认 `_Regexp._make.cache_info().currsize` 大于 0，再调用 `re2.purge()` 断言清到 0；`test_options` 展示 `case_sensitive=False` 使 `search('TEST')` 命中，并可把已编译对象再次传入 `search`。

### 17. Set 与 Filter 的行为回归测试

原文件 `python/re2_test.py` L436-491：
```python
class SetTest(absltest.TestCase):

  def test_search(self):
    s = re2.Set.SearchSet()
    self.assertEqual(0, s.Add('\\d+'))
    self.assertEqual(1, s.Add('\\s+'))
    self.assertEqual(2, s.Add('\\w+'))
    self.assertRaises(re2.error, s.Add, '(MEEP')
    s.Compile()
    self.assertItemsEqual([1, 2], s.Match('Hello, world.'))

  def test_match(self):
    s = re2.Set.MatchSet()
    self.assertEqual(0, s.Add('\\d+'))
    self.assertEqual(1, s.Add('\\s+'))
    self.assertEqual(2, s.Add('\\w+'))
    self.assertRaises(re2.error, s.Add, '(MEEP')
    s.Compile()
    self.assertItemsEqual([2], s.Match('Hello, world.'))

  def test_fullmatch(self):
    s = re2.Set.FullMatchSet()
    self.assertEqual(0, s.Add('\\d+'))
    self.assertEqual(1, s.Add('\\s+'))
    self.assertEqual(2, s.Add('\\w+'))
    self.assertRaises(re2.error, s.Add, '(MEEP')
    s.Compile()
    self.assertIsNone(s.Match('Hello, world.'))


class FilterTest(absltest.TestCase):

  def test_match(self):
    f = re2.Filter()
    self.assertEqual(0, f.Add('Hello, \\w+\\.'))
    self.assertEqual(1, f.Add('\\w+, world\\.'))
    self.assertEqual(2, f.Add('Goodbye, \\w+\\.'))
    self.assertRaises(re2.error, f.Add, '(MEEP')
    f.Compile()
    self.assertItemsEqual([0, 1], f.Match('Hello, world.', potential=True))
    self.assertItemsEqual([0, 1], f.Match('HELLO, WORLD.', potential=True))
    self.assertItemsEqual([0, 1], f.Match('Hello, world.'))
    self.assertIsNone(f.Match('HELLO, WORLD.'))

    self.assertRaises(IndexError, f.re, -1)
    self.assertRaises(IndexError, f.re, 3)
    self.assertEqual('Goodbye, \\w+\\.', f.re(2).pattern)
    # Verify whether the underlying RE2 object is usable.
    self.assertEqual(0, f.re(2).groups)

  def test_issue_484(self):
    # Previously, the shim would dereference a null pointer and crash.
    f = re2.Filter()
    with self.assertRaisesRegex(re2.error,
                                r'Match\(\) called before compiling'):
      f.Match('')
```

`SetTest` 的三个用例分别构造 `SearchSet`、`MatchSet`、`FullMatchSet`，都加入 `\\d+`、`\\s+`、`\\w+`，并断言 `(MEEP` 触发 `re2.error` 且不占下标。`SearchSet` 对 `'Hello, world.'` 返回 `[1,2]`；`MatchSet` 只返回锚定在起点的 `[2]`；`FullMatchSet` 返回 `None`。`FilterTest` 加入三个模式并先验证 `potential=True` 时大小写文本都返回 `[0,1]`，而普通 `Match` 对小写文本返回 `[0,1]`、对大写文本返回 `None`，对比展示预过滤只做大小写不敏感筛选，真正正则匹配仍区分大小写。随后验证 `f.re(-1)` 与 `f.re(3)` 抛 `IndexError`，`f.re(2).pattern` 与 `.groups` 可用；`test_issue_484` 验证未 `Compile` 就调 `Match('')` 会抛包含 `Match() called before compiling` 的 `re2.error`，而不是让底层空指针崩溃。

### 18. setup.py 的模块说明与构建前置条件

原文件 `python/setup.py` L11-42：
```python
long_description = r"""A drop-in replacement for the re module.

It uses RE2 under the hood, of course, so various PCRE features
(e.g. backreferences, look-around assertions) are not supported.
See https://github.com/google/re2/wiki/Syntax for the canonical
reference, but known syntactic "gotchas" relative to Python are:

  * PCRE supports \Z and \z; RE2 supports \z; Python supports \z,
    but calls it \Z. You must rewrite \Z to \z in pattern strings.

Known differences between this module's API and the re module's API:

  * The error class does not provide any error information as attributes.
  * The Options class replaces the re module's flags with RE2's options as
    gettable/settable properties. Please see re2.h for their documentation.
  * The pattern string and the input string do not have to be the same type.
    Any str will be encoded to UTF-8.
  * The pattern string cannot be str if the options specify Latin-1 encoding.

Known issues with regard to building the C++ extension:

  * Building requires RE2 to be installed on your system.
    On Debian, for example, install the libre2-dev package.
  * Building requires pybind11 to be installed on your system OR venv.
    On Debian, for example, install the pybind11-dev package.
    For a venv, install the pybind11 package from PyPI.
  * Building on macOS is known to work, but has been known to fail.
    For example, the system Python may not know which compiler flags
    to set when building bindings for software installed by Homebrew;
    see https://docs.brew.sh/Homebrew-and-Python#brewed-python-modules.
  * Building on Windows has not been tested yet and will probably fail.
"""
```

`long_description` 重复了 Python 模块与 `re` 的差异：不支持回溯引用与环视断言、`\Z` 需改为 `\z`、错误类不提供属性、用 `Options` 替代 flags、`str` 自动编码 UTF-8、Latin-1 选项下不能传 `str`。构建说明列出：系统必须已安装 RE2，示例包名为 `libre2-dev`；必须安装 pybind11，示例为 `pybind11-dev` 或 venv 中的 pybind11 包；macOS 构建已知可能因 Python 找不到 Homebrew 编译器参数而失败；Windows 构建尚未测试且“probably fail”。这些文字反映的是上游对该绑定构建环境的声明，专题本身未运行任何安装或构建步骤。

## 三、文档、测试与构建边界

### 19. 安全目标与线性时间声明

原文件 `README.md` L7-28：
```markdown
_**Safety is RE2's primary goal.**_

RE2 was designed and implemented with an explicit goal of being able
to handle regular expressions from untrusted users without risk.
One of its primary guarantees is that the match time is linear in the
length of the input string. It was also written with production concerns in mind:
the parser, the compiler and the execution engines limit their memory usage
by working within a configurable budget—failing gracefully when exhausted—and
they avoid stack overflow by eschewing recursion.

It is not a goal to be faster than all other engines under all circumstances.
Although RE2 guarantees a running time that is asymptotically linear in
the length of the input, more complex expressions may incur larger constant factors;
longer expressions increase the overhead required to handle those expressions safely.
In a sense, RE2 is pessimistic where a backtracking engine is optimistic:
A backtracking engine tests each alternative sequentially, making it fast when the first alternative is common.
By contrast RE2 evaluates all alternatives in parallel, avoiding the performance penalty for the last alternative,
at the cost of some overhead. This pessimism is what makes RE2 secure.

It is also not a goal to implement all of the features offered by Perl, PCRE and other engines.
As a matter of principle, RE2 does not support constructs for which only backtracking solutions are known to exist.
Thus, backreferences and look-around assertions are not supported.
```

README 用粗斜体强调 “Safety is RE2's primary goal.”，说明 RE2 的设计目标是能够处理来自不可信用户的正则而不带来风险，核心保证是匹配时间与输入字符串长度成线性关系；解析器、编译器与执行引擎都在可配置的内存预算内工作，预算耗尽时优雅失败，并通过避免递归来防止栈溢出。README 同时说明它不以“在所有情况下最快”为目标：虽然渐近线性，复杂表达式的常数因子更大；与回溯引擎顺序尝试分支的乐观相比，RE2 并行评估所有分支，这种“悲观”正是其安全性的来源。末尾明确不支持只存在回溯解法的构造，因此回溯引用与环视断言不在支持范围内。

### 20. 计数重复的实现限制

原文件 `doc/syntax.txt` L39-41：
```text
Implementation restriction: The counting forms «x{n,m}», «x{n,}», and «x{n}»
reject forms that create a minimum or maximum repetition count above 1000.
Unlimited repetitions are not subject to this restriction.
```

语法文档在重复操作符一节给出一条实现限制：计数形式 `x{n,m}`、`x{n,}`、`x{n}` 会拒绝任何使最小或最大重复次数超过 1000 的形式，而无上限重复不受这一限制。这段文字与 `parse.cc` 中 `maximum_repeat_count = 1000` 及 `PushRepetition` 的两个 `> maximum_repeat_count` 检查对应；它说明限制只作用于显式写出数字上界的语法形式，`*`、`+` 这类无限重复不因 1000 被拒，但其嵌套组合仍会由 `RepetitionWalker` 的总份数检查拦截。

### 21. 解析器拒绝矩阵

原文件 `re2/testing/parse_test.cc` L462-492：
```cpp
const char* only_posix[] = {
  "a++",
  "a**",
  "a?*",
  "a+*",
  "a{1}*",
};

// Test that parser rejects bad regexps.
TEST(TestParse, InvalidRegexps) {
  for (size_t i = 0; i < ABSL_ARRAYSIZE(badtests); i++) {
    ASSERT_TRUE(Regexp::Parse(badtests[i], Regexp::PerlX, NULL) == NULL)
      << " " << badtests[i];
    ASSERT_TRUE(Regexp::Parse(badtests[i], Regexp::NoParseFlags, NULL) == NULL)
      << " " << badtests[i];
  }
  for (size_t i = 0; i < ABSL_ARRAYSIZE(only_posix); i++) {
    ASSERT_TRUE(Regexp::Parse(only_posix[i], Regexp::PerlX, NULL) == NULL)
      << " " << only_posix[i];
    Regexp* re = Regexp::Parse(only_posix[i], Regexp::NoParseFlags, NULL);
    ASSERT_TRUE(re != NULL) << " " << only_posix[i];
    re->Decref();
  }
  for (size_t i = 0; i < ABSL_ARRAYSIZE(only_perl); i++) {
    ASSERT_TRUE(Regexp::Parse(only_perl[i], Regexp::NoParseFlags, NULL) == NULL)
      << " " << only_perl[i];
    Regexp* re = Regexp::Parse(only_perl[i], Regexp::PerlX, NULL);
    ASSERT_TRUE(re != NULL) << " " << only_perl[i];
    re->Decref();
  }
}
```

测试先定义 `only_posix` 数组包含 `a++`、`a**`、`a?*`、`a+*`、`a{1}*`，然后 `InvalidRegexps` 分三组断言：`badtests` 中的模式在 `Regexp::PerlX` 与 `Regexp::NoParseFlags` 两种标志下都必须解析为 `NULL`；`only_posix` 中的模式在 `PerlX` 下必须失败，但在 `NoParseFlags` 下必须成功；`only_perl` 中的模式相反，在 `NoParseFlags` 下失败、在 `PerlX` 下成功。`only_posix` 的五个例子正是主循环在 `PerlX` 下用 `lastunary` 拒绝的叠加量词，而非 Perl 模式则走 `PushRepeatOp` 的内部压缩。该测试把“哪些语法只在 Perl 扩展下无效”的边界显式固定下来。

### 22. NoCrash 回归的极端模式

原文件 `re2/testing/re2_test.cc` L1191-1215：
```cpp
TEST(RE2, NoCrash) {
  // Test that using a bad regexp doesn't crash.
  {
    RE2 re("a\\", RE2::Quiet);
    ASSERT_FALSE(re.ok());
    ASSERT_FALSE(RE2::PartialMatch("a\\b", re));
  }

  // Test that using an enormous regexp doesn't crash
  {
    RE2 re("(((.{100}){100}){100}){100}", RE2::Quiet);
    ASSERT_FALSE(re.ok());
    ASSERT_FALSE(RE2::PartialMatch("aaa", re));
  }

  // Test that a crazy regexp still compiles and runs.
  {
    RE2 re(".{512}x", RE2::Quiet);
    ASSERT_TRUE(re.ok());
    std::string s;
    s.append(515, 'c');
    s.append("x");
    ASSERT_TRUE(RE2::PartialMatch(s, re));
  }
}
```

`TEST(RE2, NoCrash)` 分三组：第一组用 `a\\` 构造 `RE2`，以 `RE2::Quiet` 关闭日志，断言 `!ok()` 且 `PartialMatch("a\\\\b", re)` 为 false，覆盖尾随反斜杠解析失败后继续调用匹配的路径。第二组用 `(((.{100}){100}){100}){100}` 构造，断言 `!ok()` 且对 `"aaa"` 匹配返回 false，展示四层 100 次重复触发解析/编译限制后不会崩溃。第三组用 `.{512}x`，断言构造成功，并构造 515 个 `'c'` 加 `'x'` 的字符串验证 `PartialMatch` 为 true。注释分别称其为坏正则、巨大正则与“疯狂但仍可编译运行”的正则；这些用例固定了当前实现对解析失败、编译失败和较大计数重复的预期结果。

### 23. Makefile 的 C++17 检测与编译标志

原文件 `Makefile` L42-68：
```makefile
# To build against PCRE for testing and benchmarking,
# uncomment the next two lines:
# CCPCRE=-I/usr/local/include -DUSEPCRE
# LDPCRE=-L/usr/local/lib -lpcre

CXX?=g++
# can override
CXXFLAGS?=-O3 -g
LDFLAGS?=
# RE2 requires C++17 or newer. As with cxx_std_17 in CMakeLists.txt, ask for
# C++17 only when the compiler's default is older. Abseil's installed headers
# depend on the C++ standard it was built with, which is usually the compiler's
# default, so RE2 must not be built with an older one.
CXX_STD_DEFAULT:=$(shell echo __cplusplus | $(CXX) $(CXXFLAGS) -x c++ -E -P - 2>/dev/null | tail -n 1 | tr -d L)
ifeq ($(shell test "$(CXX_STD_DEFAULT)" -ge 201703 2>/dev/null && echo yes),yes)
RE2_CXXSTD=
else
RE2_CXXSTD=-std=c++17
endif
# required
RE2_CXXFLAGS?=$(RE2_CXXSTD) -pthread -Wall -Wextra -Wno-unused-parameter -Wno-missing-field-initializers -I. $(CCABSL) $(CCICU) $(CCGTEST) $(CCBENCHMARK) $(CCPCRE)
RE2_LDFLAGS?=-pthread $(LDABSL) $(LDICU) $(LDGTEST) $(LDBENCHMARK) $(LDPCRE)
AR?=ar
ARFLAGS?=rsc
NM?=nm
NMFLAGS?=-p

```

Makefile 注释先给出交叉构建 PCRE 时需取消注释的 `CCPCRE` 与 `LDPCRE` 示例。编译器默认 `g++`，`CXXFLAGS` 默认 `-O3 -g`；随后通过让编译器预处理 `__cplusplus` 宏并用 `tail -n 1 | tr -d L` 提取默认标准值，若小于 `201703` 就设置 `RE2_CXXSTD=-std=c++17`。注释解释：Abseil 已安装头文件依赖构建它时所用编译器默认标准，因此 RE2 不能以更旧标准编译；这种“仅在默认标准过旧时显式加 C++17”的做法与 `CMakeLists.txt` 的 `cxx_std_17` 思路一致。之后 `RE2_CXXFLAGS` 汇总线程、警告抑制与各依赖的包含/库变量。

### 24. BSD 3-Clause 许可正文

原文件 `LICENSE` L1-27：
```cpp
// Copyright (c) 2009 The RE2 Authors. All rights reserved.
//
// Redistribution and use in source and binary forms, with or without
// modification, are permitted provided that the following conditions are
// met:
//
//    * Redistributions of source code must retain the above copyright
// notice, this list of conditions and the following disclaimer.
//    * Redistributions in binary form must reproduce the above
// copyright notice, this list of conditions and the following disclaimer
// in the documentation and/or other materials provided with the
// distribution.
//    * Neither the name of Google Inc. nor the names of its
// contributors may be used to endorse or promote products derived from
// this software without specific prior written permission.
//
// THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
// "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
// LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
// A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
// OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
// SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
// LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
// DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
// THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
// (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
// OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

`LICENSE` 首行声明 `Copyright (c) 2009 The RE2 Authors. All rights reserved.`，随后是标准 BSD 3-Clause 条款：允许源码与二进制形式再分发，要求保留版权声明与免责声明，禁止未经书面许可使用 Google Inc. 或其贡献者名义背书；最后一段是全大写免责条款，覆盖适销性、特定用途适用性与非侵权担保的排除，以及任何使用导致损失的免责。归档文件保留原文件末尾换行与全部 27 行字节，未做改写；`python/LICENSE` 是另一份独立文件，归档文本为 10 字节且上游原文件不以换行结尾。

## 静态观察与未执行声明

本篇 24 处节选覆盖了 RE2 的 UTF-8 编解码边界、折叠表与字符组表的声明、Python 包装的缓存与偏移换算、`_re2` 绑定的 GIL 与异常注册、Set/Filter 行为测试、构建前置条件、安全定位文档、解析拒绝矩阵与 Makefile 的 C++17 检测。静态文本呈现的边界包括：`chartorune` 会拒绝过长编码，`runetochar` 会把超范围码点折为 `Runeerror`；Python 侧 `CharLenToBytes`/`BytesToCharLen` 只按 UTF-8 前导字节推算长度并假设文本有效；`Options.NAMES` 的 13 个值组成缓存键且 LRU 最多保存 128 项；`Filter` 的 `potential=True` 与普通 `Match` 存在大小写敏感差异；Makefile 与 CMake 都要求在默认标准过旧时显式启用 C++17。以上全部是固定提交源码、文档与测试文本的静态阅读，未安装 RE2、pybind11、Abseil、CMake、Bazel 或 Python 包，未执行任何构建、导入、匹配或测试，所有行为判断未执行、未实测。
