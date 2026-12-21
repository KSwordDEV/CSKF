# YARA 规则结构与字符串修饰符

依据 YARA 官方文档 `writingrules.rst` 整理。原文见 [YARA 规则编写文档](原文/YARA官方文档/docs/writingrules.rst)，版本取自 `VirusTotal/yara` 仓库固定提交 `4d25502506a3681f85ca7f281324878654512484`（2026-12-05T19:00:35Z），文档许可为 BSD-3-Clause（见 [COPYING](原文/YARA官方文档/COPYING)）。本文为中文拆解，示例取自原文；未编译或运行任何 YARA 规则，也未扫描样本。

## 规则骨架与词法

YARA 的语法接近 C。最少只需要 `rule`、标识符和一个 `condition`：

```yara
rule dummy
{
    condition:
        false
}
```

规则一般由 `meta`、`strings`、`condition` 三段组成：`strings` 在没有字符串的规则里可以省略，`condition` 始终必需。完整形态还包含：

- `rule 名字 : 标签1 标签2 { ... }`：冒号后是标签；
- `global rule`：全局规则，所有普通规则只在全部全局规则满足后才求值；
- `private rule`：私有规则，命中后不输出；
- `import "模块名"`：模块导入，必须写在任何规则之外。

词法约定（原文开头的 YARA keywords 表与说明）：

- 标识符由字母、数字、下划线组成，不能以数字开头，区分大小写，不超过 128 个字符；
- `all`、`and`、`any`、`ascii`、`at`、`base64`、`base64wide`、`condition`、`contains`、`endswith`、`entrypoint`、`false`、`filesize`、`for`、`fullword`、`global`、`import`、`in`、`include`、`int16`、`int32`、`int8`、`matches`、`meta`、`nocase`、`none`、`not`、`of`、`or`、`private`、`rule`、`startswith`、`strings`、`them`、`true`、`uint16`、`uint32`、`uint8`、`wide`、`xor`、`defined`、`icontains`、`iendswith`、`iequals`、`istartswith` 等是保留字，不能用作规则名；
- 支持 `//` 单行注释与 `/* */` 多行注释。

## 三类字符串

### 十六进制字符串

用花括号包住十六进制字节，可连续写或空格分隔，不允许十进制数。原文给出四种结构：

```yara
$hex_string = { E2 34 ?? C8 A? FB }         // 通配符，按半字节（nibble）匹配
$hex_string = { F4 23 ~00 62 B4 }           // 4.3.0 起：~ 表示该字节不是这个值
$hex_string = { F4 23 [4-6] 62 B4 }         // 跳转：[m-n] 表示中间任意 m~n 字节
$hex_string = { F4 23 ( 62 B4 | 56 ) 45 }   // 多选一
```

- 通配符 `?` 是半字节级的：`A?` 只固定高 4 位，`??` 是整字节通配。
- 取反 `~` 自 4.3.0 起可用，也可以配合半字节通配（原文例 `~?0`）。
- 跳转 `[X-Y]` 必须满足 `0 <= X <= Y`；自 2.0 起 X、Y 无 255 上限。`[6]` 等价于 `[6-6]` 也等价于六个 `??`。
- 无界跳转：`[10-]` 表示 10 字节到无限，`[-]` 表示 0 字节到无限。
- 多选一用圆括号与 `|`，分支数不限，分支内可含通配符。

### 文本字符串

用双引号包住，默认按 ASCII、区分大小写匹配。支持的转义序列只有 `\"`、`\\`、`\r`、`\t`、`\n`、`\xdd`。4.1.0 起，字符串里的非 ASCII 字符会给出警告；该限制只针对字符串，不针对 `meta` 与注释。

文本字符串后可跟修饰符（见下节），例如 `"foobar" nocase`、`"Borland" wide ascii`。

### 正则表达式

用斜杠包住，例如 `$re1 = /md5: [0-9a-fA-F]{32}/`。正则可以加 `nocase`、`ascii`、`wide`、`fullword`；斜杠后还可直接写 `i`（不区分大小写）与 `s`（`.` 匹配换行）。

```yara
$re1 = /foo/i     // 等价于 /foo/ nocase
$re2 = /bar./s
$re3 = /baz./is
```

原文明确两点：

- 自 2.0 起使用 YARA 自带的正则引擎，不完整兼容 PCRE：不支持捕获组、POSIX 字符类（如 `[[:isalpha:]]`）、反向引用；
- 正则扫描受 `YR_RE_SCAN_LIMIT` 限制，默认 4096 字节。`/foo.*bar/` 在 `foo` 与 `bar` 相隔超过 4096 字节时不会命中且不报错，大重复或通配写法容易出现这种情况。

## 字符串修饰符

原文给出“String Modifier Summary”表，列出每种修饰符可用的字符串类型与限制：

| 修饰符 | 适用类型 | 作用 | 限制 |
| --- | --- | --- | --- |
| `nocase` | 文本、正则 | 不区分大小写 | 不能与 `xor`、`base64`、`base64wide` 同用 |
| `wide` | 文本、正则 | 每个字符间插 `0x00`，模拟 UTF-16 写法 | 无 |
| `ascii` | 文本、正则 | 同时匹配 ASCII 形式，仅在同时写了 `wide` 时需要 | 无 |
| `xor` | 文本 | 单字节 XOR；`xor(N-M)` 指定范围（自 3.11） | 不能与 `nocase`、`base64`、`base64wide` 同用 |
| `base64` | 文本 | 生成 3 种 Base64 排列 | 不能与 `nocase`、`xor`、`fullword` 同用 |
| `base64wide` | 文本 | 先 Base64，再在字符间插 `0x00` | 同上 |
| `fullword` | 文本、正则 | 匹配串前后不能紧邻字母数字 | 不能与 `base64`、`base64wide` 同用 |
| `private` | 十六进制、文本、正则 | 命中时不输出这个字符串 | 无 |

组合规则（原文细节）：

- `wide` 与 `ascii` 先应用，之后才应用 `base64` / `base64wide`；注意 `base64` 的搜索不包含明文本身。
- `xor` 在其它修饰符之后应用：`xor wide` 是先做 wide 插入 0x00 再 XOR。
- `base64` / `base64wide` 只支持文本字符串，用于十六进制字符串或正则会导致编译错误；`xor`、`fullword`、`nocase` 与 `base64` 组合也会编译报错。
- `base64` 和 `base64wide` 可传自定义 64 字节字母表，例如 `base64("!@#$...")`。
- 正则后写 `i`/`s` 等价于用 `nocase` 加 `/.../s` 的效果；原文建议写 `nocase`。
- `xor` 的结果是“文本 + 单字节 XOR 的所有可能键”，默认覆盖全部 0x00–0xFF；`xor(0x01-0xff)` 用于排除明文键。

### 私有字符串与未引用字符串

- `private` 修饰的字符串照常参与条件判断，但不会出现在 `-s` 输出或 C API 回调里。
- 自 4.5.0 起，以 `_` 开头的字符串标识符（`$_name`）无需在 `condition` 里引用，可配合自定义回调使用；其他字符串必须在条件中出现。
- 匿名字符串 `$ = "..."` 可用于 `of them` / `for..of`；当条件只按集合引用字符串时，不需要给每个串起名。

## condition 语法

### 运算符与优先级

原文列出完整的优先级表（由高到低，这里压缩）：

| 层级 | 运算符 |
| --- | --- |
| 1–2 | `[]`、成员访问 `.`；一元 `-`、`~` |
| 3–4 | `*`、`\`、`%`；`+`、`-` |
| 5–8 | `<<`、`>>`；`&`；`^`；`\|` |
| 9–10 | `<`、`<=`、`>`、`>=`；`==`、`!=`、`contains`、`icontains`、`startswith`、`istartswith`、`endswith`、`iendswith`、`iequals`、`matches` |
| 11–13 | `not`、`defined`；`and`；`or` |

- 整数一律为 64 位，包括 `uint8`/`uint16`/`uint32` 的返回结果。
- 算术运算符里的除法写作 `\`（原文表中如此）；按位运算有 `&`、`|`、`^`、`~`、`<<`、`>>`。

### 计数、偏移、长度

- `#a`：字符串 `$a` 在文件/进程内存中的出现次数；`#a == 6`。
- 自 4.2.0 起可指定计数区间：`#a in (filesize-500..filesize) == 2` 表示最后 500 字节内恰好出现两次。
- `@a[i]`：第 i 次出现的偏移（文件）或虚拟地址（进程），下标从 1 开始；下标超出出现次数返回 NaN。`@a` 是 `@a[1]` 的简写。
- `!a[i]`：第 i 次匹配的长度，`!a` 是 `!a[1]` 简写。正则 `fo*` 能匹配 `fo`、`foo`，长度不同的情况用得上。
- `$a at 100`：字符串出现在固定偏移；`$a in (0..100)`：出现在区间内；`at` 优先级高于 `and`。

### 文件级与内存读取

- `filesize`：文件大小（字节）；也支持 `200KB`、`2MB` 后缀（仅十进制常量，分别乘 1024 与 2^20）。`filesize` 仅对文件有意义，对进程不匹配。
- `entrypoint`：PE/ELF 文件入口偏移或进程入口虚拟地址；原文已标记为 deprecated，建议改用 `pe.entry_point`（见下节模块），自 3.0 起使用 `entrypoint` 会告警。
- `uint8` / `uint16` / `uint32` 与 `int8` / `int16` / `int32` 从给定偏移读取整数；默认小端，大小端变体后缀 `be`。偏移可以是返回无符号整数的任意表达式：

```yara
rule IsPE
{
    condition:
        uint16(0) == 0x5A4D and
        uint32(uint32(0x3C)) == 0x00004550
}
```

### 字符串集合与 of

`of` 用于表达“集合中至少匹配若干个”：

```yara
2 of ($a,$b,$c)       // 三个中至少两个
2 of ($foo*)          // 所有 $foo 开头的串中至少两个
any of them           // 等价于 any of ($*)
all of them           // 所有字符串都匹配
none of ($b*)         // $b 开头的串一个都不匹配
all of ($a*) in (filesize-500..filesize)  // 4.2.0：只在区间内求值
any of ($a*) at 0     // 4.3.0：只在特定偏移求值
```

原文用警告说明 `0 of them` 的歧义：旧语义下 `0 of them` 等价于“至少有一个匹配”，4.3.0 起改为“恰好 0 个匹配”；规范建议用 `none of them` 代替 `0 of them`。集合计数也可以写成表达式返回值，且 `any`、`all`、`none` 可作关键字使用。

### for..of 与 for..in

`for..of` 对字符串集合逐个求值：

```yara
for any of ($a,$b,$c) : ( $ at pe.entry_point )
for all of them : ( # > 3 )
for all of ($a*) : ( @ > @b )
```

`$` 是占位符，依次代表集合里的每个字符串；`#`、`@`、`!` 同样引用当前串的次数、偏移与长度。`any of (...)` 等价于 `for any of (...) : ( $ )`。

自 4.3.0 起，`for..in` 也能直接迭代文本字符串列表：

```yara
for any s in ("71b36345516e076a0663e0bea97759e4", "1e7f7edeb06de02f2c2a9319de99e033") : ( pe.imphash() == s )
```

`for..in` 的通用形式是 `for <量词> <变量> in <可迭代对象> : ( <条件> )`，量词是 `any`、`all` 或一个整数表达式。自 4.0 起可迭代整数枚举、范围、数组与字典（原文称 Iterators）：

```yara
for any section in pe.sections : ( section.name == ".text" )
for any k,v in some_dict : ( k == "foo" and v == "bar" )
```

### 引用其它规则

规则可以在条件里直接引用前面定义过的规则名（函数调用式写法），也可以自 4.2.0 起用规则集合：

```yara
rule MainRule
{
    strings:
        $a = "dummy2"
    condition:
        any of (Rule*)
}
```

原文强调：规则集合里出现的所有规则必须在引用前定义好，否则编译报错（示例中 `a2` 定义在 `x` 之后会报错）。

### 模块、未定义值与外部变量

`import "pe"` 引入模块后，用 `模块名.成员` 访问其变量与函数：

```yara
import "pe"

rule single_section
{
    condition:
        pe.number_of_sections == 1
}
```

模块变量可能未定义（例如非 PE 文件的 `pe.entry_point`）。YARA 的规则：未定义值按 `false` 处理；`and`、`or` 遇到未定义操作数按 `false`；其他运算（包括 `not`）遇到未定义操作数返回未定义。`defined` 一元运算符用于判断是否已定义：

```yara
defined pe.entry_point
```

外部变量在运行时通过命令行 `-d 名字=值` 或 `yara-python` 的 `externals` 注入，可用于整数、字符串和布尔表达式；字符串外部变量支持 `contains`、`icontains`、`startswith`、`istartswith`、`endswith`、`iendswith`、`iequals` 与 `matches`。

`include "路径"` 类似 C 的 `#include`，在编译期把文件内容并入当前文件；相对路径以当前文件所在目录为基准。

## 版本差异速查

原文各节标注的版本节点（按时间顺序整理）：

| 版本 | 变化 |
| --- | --- |
| 2.0 | 跳转 `[X-Y]` 不再有 255 上限；无界跳转 `[n-]`、`[-]`；正则换成自带引擎（不支持捕获组等） |
| 3.0 | `entrypoint` 标记 deprecated，改用 `pe.entry_point` |
| 3.3.0 | 正则支持零宽断言 `\b`、`\B` |
| 3.11 | `xor(min-max)` 范围写法 |
| 4.0 | `for..in` 可迭代数组与字典（Iterators） |
| 4.1.0 | 文本字符串中的非 ASCII 字符发出警告；转义警告相关行为 |
| 4.2.0 | 计数区间 `#a in (…)`、规则集合 `any of (Rule*)`、集合 `of` 的区间求值、命令行 `-z`（skip-larger） |
| 4.3.0 | 十六进制 `~` 取反；`any of ($a*) at 0`；`for any s in ("…","…")`；`0 of them` 语义改为“恰好 0 个” |
| 4.5.0 | 未引用字符串 `_` 前缀；命令行 `--strict-escape` |

（命令行参数见 [YARA 命令行文档](原文/YARA官方文档/docs/commandline.rst)。）

## 常见误解与注意点

| 写法或直觉 | 实际情况 |
| --- | --- |
| `wide` 能匹配任意 UTF-16 文本 | 它只是把 ASCII 字符与 `0x00` 交替；原文明确非英文的 UTF-16 字符不受此修饰符支持 |
| `nocase` 可以随意和 `xor`/`base64` 叠加 | 编译报错，属限制组合 |
| 正则能写捕获组、POSIX 字符类 | YARA 自带引擎不支持；支持集以原文正则一节为准 |
| `/foo.*bar/` 一定匹配中间隔很远的文本 | 受默认 4096 字节 `YR_RE_SCAN_LIMIT` 限制，超出不命中也不报错 |
| 在 `condition` 里用未定义模块字段，整个表达式为 false | 顶层未定义表达式为 false；但 `undefined or true` 为 true、`not undefined` 仍为 undefined |
| `filesize` 对进程也有效 | 只对文件有意义，对进程不匹配 |
| `0 of them` 等价于 none of them | 4.3.0 前语义有过歧义；原文推荐用 `none` 表达 |
| 字符串顺序可以随意 | `for..of`/`for..in` 的 `$`、`#`、`@`、`!` 依次指向当前串；规则集合必须在引用前定义 |

## 来源与许可

- 原文来源：`VirusTotal/yara` 仓库 `docs/` 目录，固定提交 `4d25502506a3681f85ca7f281324878654512484`（2026-12-05T19:00:35Z）。
- 许可：BSD-3-Clause（三段式条款，见 [COPYING](原文/YARA官方文档/COPYING)）。
- 本文为中文拆解，示例取自原文；未编译或运行 YARA，未扫描任何样本或进程。
