# 上游原文：VirusTotal/yara v4.6.0

本目录保存本专题引用的 YARA 上游原文、文档与许可文件，供静态复核使用。所有文件取自 `VirusTotal/yara` 标签 `v4.6.0`（提交 `6d47342e825e59f5d8f20874d0778332bcec83a6`），许可 BSD-3-Clause（根目录许可文件名为 `COPYING`），取得日期 2026-12-21。未安装、编译或运行 YARA、`yarac`、C 编译器或任何扫描器；本目录仅作原文归档与校验。

## 固定版本与取得方式

- 仓库：<https://github.com/VirusTotal/yara>，标签 `v4.6.0`，提交 `6d47342e825e59f5d8f20874d0778332bcec83a6`，取得日期 2026-12-21。
- 取得方式：浅稀疏克隆（`git clone --depth 1 --branch v4.6.0 --filter=blob:none --sparse`，稀疏检出 `libyara`、`cli`、`yarac`、`docs`、`tools` 后按清单选取），从工作树逐文件原样复制，未修改原始字节，未使用标签压缩包；未检出历史与其它分支。
- 说明：复制的文件保留 Git 工作树的原始字节。若检出环境启用 `core.autocrlf`，文本文件行尾为 CRLF；本专题 Markdown 中展示的代码块去掉行尾回车符以保持 LF，代码字符未改动。`SHA256SUMS.txt` 按归档文件原始字节计算。

## 选取与排除范围

- 选取：根目录 `COPYING`、`README.md`、`AUTHORS`、`CONTRIBUTORS`、`SECURITY.md` 与两个样例文件（`sample.rules`、`sample.file`，用于说明语法与文档示例）；`libyara/` 核心编译/解析/原子/自动机/正则/扫描/VM/规则/arena/模块装载/内存与哈希辅助/进程与文件映射接口/线程与栈/字符串处理等 `.c` 与头文件；`libyara/include/yara/` 全部头文件；`libyara/modules/` 下 `hash`、`string`、`time`、`math`、`pe`、`pe_utils`、`elf`、`dotnet`、`macho`、`dex`、`magic` 的源码；`cli/` 全部四个文件；`docs/` 的 `writingrules.rst`、`commandline.rst`、`modules.rst`、`capi.rst`。
- 归档中保留了上游同样跟踪的生成文件 `libyara/grammar.c`、`lexer.c`、`re_grammar.c`、`re_lexer.c`、`hex_grammar.c`、`hex_lexer.c`，因为实际参与编译的是这些 `.c`，且本专题注释需要按行号核对。
- 排除（未归档）：语法/词法模板 `grammar.y`、`lexer.l`、`re_grammar.y`、`re_lexer.l`、`hex_grammar.y`、`hex_lexer.l`；`tools/`、`yarac/` 目录；构建脚本与工程文件（`configure.ac`、`Makefile.am`、`CMakeLists.txt`、`vstudio/`、`m4/`、`.github/`、`appveyor.yml` 等）；测试、fuzz、基准与示例数据目录；`libyara/proc/` 平台实现子目录（仅保留 `proc.c`）；`libyara/` 下未列入清单的其它文件（本专题选取的 35 个 `libyara/` 顶层文件、24 个头文件与 11 个模块文件全部列于下方清单）；第三方依赖与子模块。
- 单个文件均小于 5 MB；最大文件为 `YARA-v4.6.0/libyara/grammar.c`（198,205 字节）。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| `根目录` | 7 | 11,666 | 265 |
| `libyara/` | 35 | 1,129,697 | 37,935 |
| `libyara/include/yara/` | 24 | 153,741 | 4,417 |
| `libyara/modules/` | 11 | 504,690 | 16,270 |
| `cli/` | 4 | 64,212 | 2,521 |
| `docs/` | 4 | 106,268 | 3,166 |
| 合计 | 85 | 1,970,274 | 64,574 |

## 校验文件

- `SHA256SUMS.txt`：85 行，8,475 字节，SHA-256 为 `c45e53df147ded74d5d64149e9ad88c1f6988d2f782697cc3505cdb3f58e929a`。路径相对本目录（形如 `YARA-v4.6.0/libyara/parser.c`），两空格分隔，UTF-8 无 BOM、LF，不含 `README.md` 与自身。
- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取每行 `hash  path` 并计算 `hashlib.sha256(open(path,'rb').read()).hexdigest()` 比对。生成后已逐项复算，85/85 一致。

## 文件清单

| 序号 | 路径（相对 `上游原文/`） | 字节 | 行数 | SHA-256（前 16 位） |
| ---: | --- | ---: | ---: | --- |
| 1 | `YARA-v4.6.0/AUTHORS` | 586 | 17 | `f412b255086a7482` |
| 2 | `YARA-v4.6.0/CONTRIBUTORS` | 1,666 | 40 | `59a42ce125269b2d` |
| 3 | `YARA-v4.6.0/COPYING` | 1,519 | 26 | `1e5a5eae04b378d1` |
| 4 | `YARA-v4.6.0/README.md` | 7,076 | 152 | `d95e398cc60855c2` |
| 5 | `YARA-v4.6.0/SECURITY.md` | 620 | 16 | `ba72bd263eec1f84` |
| 6 | `YARA-v4.6.0/cli/args.c` | 8,400 | 315 | `20a9ee3ca785d3a2` |
| 7 | `YARA-v4.6.0/cli/common.c` | 6,644 | 254 | `a1096b51fc3ddf97` |
| 8 | `YARA-v4.6.0/cli/threading.c` | 5,396 | 187 | `d0c192582591b265` |
| 9 | `YARA-v4.6.0/cli/yara.c` | 43,772 | 1,765 | `744fe24beeff11a5` |
| 10 | `YARA-v4.6.0/docs/capi.rst` | 38,795 | 1,060 | `0fe55efed76d64a5` |
| 11 | `YARA-v4.6.0/docs/commandline.rst` | 5,839 | 210 | `cc34b19a65ac65d4` |
| 12 | `YARA-v4.6.0/docs/modules.rst` | 685 | 27 | `b1aeca2bbe2cf7fd` |
| 13 | `YARA-v4.6.0/docs/writingrules.rst` | 60,949 | 1,869 | `b2346948f3544f86` |
| 14 | `YARA-v4.6.0/libyara/ahocorasick.c` | 26,650 | 863 | `fb7d6ad98a29c0d5` |
| 15 | `YARA-v4.6.0/libyara/arena.c` | 24,443 | 808 | `614d80bbfecce816` |
| 16 | `YARA-v4.6.0/libyara/atoms.c` | 46,411 | 1,563 | `d72439cd2af0cf90` |
| 17 | `YARA-v4.6.0/libyara/base64.c` | 13,750 | 482 | `1bf2d9a0a2abadb0` |
| 18 | `YARA-v4.6.0/libyara/bitmask.c` | 4,213 | 111 | `e84116d77e6f5ee9` |
| 19 | `YARA-v4.6.0/libyara/compiler.c` | 31,681 | 1,109 | `ce587a23643356a6` |
| 20 | `YARA-v4.6.0/libyara/endian.c` | 2,219 | 55 | `6cb973cc0b0cbf91` |
| 21 | `YARA-v4.6.0/libyara/exec.c` | 69,931 | 2,474 | `87e47ed79d001457` |
| 22 | `YARA-v4.6.0/libyara/exefiles.c` | 12,194 | 422 | `e0c311519ef4d5d2` |
| 23 | `YARA-v4.6.0/libyara/filemap.c` | 10,843 | 396 | `596ea23296783339` |
| 24 | `YARA-v4.6.0/libyara/grammar.c` | 198,205 | 5,534 | `fc71958e0d2a4b48` |
| 25 | `YARA-v4.6.0/libyara/hash.c` | 12,863 | 425 | `82c666cf7b557724` |
| 26 | `YARA-v4.6.0/libyara/hex_grammar.c` | 57,276 | 1,789 | `2b518574210807f6` |
| 27 | `YARA-v4.6.0/libyara/hex_lexer.c` | 71,341 | 2,572 | `9eeebfff8e59557c` |
| 28 | `YARA-v4.6.0/libyara/include/yara/ahocorasick.h` | 2,737 | 68 | `1ffc593f710b4e5a` |
| 29 | `YARA-v4.6.0/libyara/include/yara/arena.h` | 10,468 | 271 | `1333e95fea44c32d` |
| 30 | `YARA-v4.6.0/libyara/include/yara/atoms.h` | 3,873 | 135 | `4c6da12f247bc3de` |
| 31 | `YARA-v4.6.0/libyara/include/yara/base64.h` | 1,916 | 51 | `dde4efea21bba674` |
| 32 | `YARA-v4.6.0/libyara/include/yara/bitmask.h` | 3,571 | 95 | `95cf6fb5f5421d8b` |
| 33 | `YARA-v4.6.0/libyara/include/yara/compiler.h` | 14,922 | 440 | `4bac6fb80a3e2d81` |
| 34 | `YARA-v4.6.0/libyara/include/yara/error.h` | 7,247 | 171 | `761cf3f08fdb1f06` |
| 35 | `YARA-v4.6.0/libyara/include/yara/exec.h` | 8,030 | 204 | `9f35bcf3e9e50ee6` |
| 36 | `YARA-v4.6.0/libyara/include/yara/filemap.h` | 2,532 | 81 | `a57c80df0970f443` |
| 37 | `YARA-v4.6.0/libyara/include/yara/hash.h` | 3,983 | 154 | `aa93f71ce381c480` |
| 38 | `YARA-v4.6.0/libyara/include/yara/lexer.h` | 4,108 | 115 | `db9a6cd0aadff861` |
| 39 | `YARA-v4.6.0/libyara/include/yara/libyara.h` | 4,403 | 104 | `dec312289721b328` |
| 40 | `YARA-v4.6.0/libyara/include/yara/limits.h` | 7,005 | 198 | `e813c29027141e3b` |
| 41 | `YARA-v4.6.0/libyara/include/yara/mem.h` | 2,142 | 67 | `d488031f780dea1a` |
| 42 | `YARA-v4.6.0/libyara/include/yara/modules.h` | 14,968 | 327 | `29c429128d39a5fb` |
| 43 | `YARA-v4.6.0/libyara/include/yara/object.h` | 4,549 | 152 | `2cb71b27dac1a16d` |
| 44 | `YARA-v4.6.0/libyara/include/yara/parser.h` | 4,340 | 144 | `c4ee3a10dd5edec7` |
| 45 | `YARA-v4.6.0/libyara/include/yara/proc.h` | 2,241 | 58 | `1acbdb4b4ff5cb16` |
| 46 | `YARA-v4.6.0/libyara/include/yara/re.h` | 5,998 | 177 | `3edf68938d90657b` |
| 47 | `YARA-v4.6.0/libyara/include/yara/rules.h` | 5,250 | 155 | `a5877007616e76b9` |
| 48 | `YARA-v4.6.0/libyara/include/yara/scan.h` | 2,107 | 52 | `a2fb98ee38b22a89` |
| 49 | `YARA-v4.6.0/libyara/include/yara/scanner.h` | 3,404 | 98 | `a707d8e3983c8e4e` |
| 50 | `YARA-v4.6.0/libyara/include/yara/stack.h` | 2,309 | 60 | `c036c5a3954f6904` |
| 51 | `YARA-v4.6.0/libyara/include/yara/types.h` | 31,638 | 1,040 | `be9fb186f8bfcce8` |
| 52 | `YARA-v4.6.0/libyara/lexer.c` | 102,571 | 3,718 | `2350d709284ee0a3` |
| 53 | `YARA-v4.6.0/libyara/libyara.c` | 21,414 | 573 | `b189313cd0a42ded` |
| 54 | `YARA-v4.6.0/libyara/mem.c` | 4,057 | 167 | `d053c9ac734505a1` |
| 55 | `YARA-v4.6.0/libyara/modules.c` | 5,910 | 199 | `481fd58c12bfabb7` |
| 56 | `YARA-v4.6.0/libyara/modules/dex/dex.c` | 47,546 | 1,582 | `4902924e80e65dbd` |
| 57 | `YARA-v4.6.0/libyara/modules/dotnet/dotnet.c` | 102,775 | 3,556 | `a089c05e3708cb25` |
| 58 | `YARA-v4.6.0/libyara/modules/elf/elf.c` | 68,053 | 1,282 | `72ad9a98f69155bc` |
| 59 | `YARA-v4.6.0/libyara/modules/hash/hash.c` | 24,965 | 877 | `d8554669a780ce3c` |
| 60 | `YARA-v4.6.0/libyara/modules/macho/macho.c` | 48,145 | 1,412 | `1b044f1d29b98aeb` |
| 61 | `YARA-v4.6.0/libyara/modules/magic/magic.c` | 5,664 | 215 | `61700d93dde9517d` |
| 62 | `YARA-v4.6.0/libyara/modules/math/math.c` | 20,117 | 838 | `140156ea9949402d` |
| 63 | `YARA-v4.6.0/libyara/modules/pe/pe.c` | 137,818 | 4,480 | `932cfea1bdcb21a3` |
| 64 | `YARA-v4.6.0/libyara/modules/pe/pe_utils.c` | 43,973 | 1,829 | `e2d8d4c08a3112b6` |
| 65 | `YARA-v4.6.0/libyara/modules/string/string.c` | 3,401 | 124 | `323897be2f144cb8` |
| 66 | `YARA-v4.6.0/libyara/modules/time/time.c` | 2,233 | 75 | `0735f0ef366410df` |
| 67 | `YARA-v4.6.0/libyara/notebook.c` | 6,989 | 196 | `aacc5cdf99fa0d0f` |
| 68 | `YARA-v4.6.0/libyara/object.c` | 27,675 | 1,180 | `67167194d49734a9` |
| 69 | `YARA-v4.6.0/libyara/parser.c` | 44,197 | 1,523 | `226d783128dd37af` |
| 70 | `YARA-v4.6.0/libyara/proc.c` | 3,564 | 104 | `6647febf5ca68456` |
| 71 | `YARA-v4.6.0/libyara/re.c` | 79,685 | 2,794 | `1a520f3e7bd07a6f` |
| 72 | `YARA-v4.6.0/libyara/re_grammar.c` | 61,492 | 1,907 | `f748be34eda2714a` |
| 73 | `YARA-v4.6.0/libyara/re_lexer.c` | 80,847 | 2,990 | `2a82749687790c82` |
| 74 | `YARA-v4.6.0/libyara/rules.c` | 19,858 | 721 | `6d6c2d3321962882` |
| 75 | `YARA-v4.6.0/libyara/scan.c` | 31,479 | 1,147 | `7d1c378a6d363c51` |
| 76 | `YARA-v4.6.0/libyara/scanner.c` | 25,368 | 920 | `410562c723b66c36` |
| 77 | `YARA-v4.6.0/libyara/simple_str.c` | 3,899 | 155 | `de19646d0aac9c00` |
| 78 | `YARA-v4.6.0/libyara/sizedstr.c` | 7,262 | 258 | `415e56dd0a4d3af5` |
| 79 | `YARA-v4.6.0/libyara/stack.c` | 4,083 | 121 | `911d3198e5c7a419` |
| 80 | `YARA-v4.6.0/libyara/stopwatch.c` | 4,362 | 133 | `26342e556536015e` |
| 81 | `YARA-v4.6.0/libyara/stream.c` | 1,995 | 53 | `25829c903deba7f0` |
| 82 | `YARA-v4.6.0/libyara/strutils.c` | 6,469 | 282 | `49d019e6465ffb8f` |
| 83 | `YARA-v4.6.0/libyara/threading.c` | 4,501 | 191 | `a45c1a81921f2222` |
| 84 | `YARA-v4.6.0/sample.file` | 7 | 1 | `f83352528a661436` |
| 85 | `YARA-v4.6.0/sample.rules` | 192 | 13 | `4bafeb39218b2875` |

说明：

- 行数按 LF 分行统计；CRLF 文件的 `\r` 不计入字符内容。完整 SHA-256 以 `SHA256SUMS.txt` 为准，表中只列前 16 位便于快速核对。
- 原文版权头与 `COPYING`（BSD-3-Clause）保留原样；`README.md` 顶部声明项目处于维护模式并指向 YARA-X。
- 本目录 `README.md` 由项目自行补写（许可 MIT），不在 `SHA256SUMS.txt` 中。

<!-- kb-navigation:start -->

- [YARA-v4.6.0/](YARA-v4.6.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
